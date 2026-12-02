import test from 'node:test';
import assert from 'node:assert/strict';
import { createSessionChartCache } from '../src/sessionChartCache.ts';

// Test-only bars standing in for the service response; they are not market data.
const bar = (date, close) => ({ date, close, volume: 1, source: 'test fixture', updated_at: date });
function harness(overrides = {}) {
  const calls = [];
  let clock = 1_000_000;
  const respond = overrides.respond ?? (symbols => ({ feed: 'iex', bars: Object.fromEntries(symbols.map(symbol => [symbol, [bar('2026-12-02T14:30:00Z', 10), bar('2026-12-02T14:31:00Z', 11)]])) }));
  const cache = createSessionChartCache({
    fetcher: async symbols => { calls.push(symbols); return respond(symbols, calls.length); },
    now: () => clock, batchDelayMs: 2, ttlMs: 45_000, failureBackoffMs: 10_000, ...overrides.options,
  });
  return { cache, calls, advance: ms => { clock += ms; } };
}

test('requests made together are merged into one call and de-duplicated', async () => {
  const { cache, calls } = harness();
  await Promise.all([cache.request(['AAA', 'bbb']), cache.request(['AAA', 'CCC']), cache.request(['ccc', 'AAA'])]);
  assert.equal(calls.length, 1);
  assert.deepEqual(calls[0], ['AAA', 'BBB', 'CCC']);
  assert.equal(cache.status('AAA'), 'ready');
  assert.equal(cache.read('bbb').bars.length, 2);
});

test('a second ask inside the freshness window is served from memory', async () => {
  const { cache, calls, advance } = harness();
  await cache.request(['AAA']);
  advance(30_000);
  await cache.request(['AAA']);
  assert.equal(calls.length, 1);
  advance(20_000);
  await cache.request(['AAA']);
  assert.equal(calls.length, 2);
  assert.ok(cache.stats().reused >= 1);
});

test('an in-flight ticker is shared, not requested again', async () => {
  let release;
  const gate = new Promise(resolve => { release = resolve; });
  const calls = [];
  const slow = createSessionChartCache({ fetcher: async symbols => { calls.push(symbols); await gate; return { feed: 'iex', bars: { AAA: [] } }; }, batchDelayMs: 1 });
  const first = slow.request(['AAA']);
  await new Promise(resolve => setTimeout(resolve, 10));
  const second = slow.request(['AAA']);
  assert.equal(slow.status('AAA'), 'loading');
  release();
  await Promise.all([first, second]);
  assert.equal(calls.length, 1);
  assert.equal(slow.status('AAA'), 'ready');
});

test('more than 25 tickers are split into batches of at most 25', async () => {
  const { cache, calls } = harness();
  const symbols = Array.from({ length: 60 }, (_, index) => `T${String(index).padStart(2, '0')}`);
  await cache.request(symbols);
  assert.deepEqual(calls.map(call => call.length).sort((a, b) => b - a), [25, 25, 10]);
  assert.equal(new Set(calls.flat()).size, 60);
});

test('invalid tickers are never sent', async () => {
  const { cache, calls } = harness();
  await cache.request(['', ' ', 'bad symbol', '../etc', 'A,B', 'OK']);
  assert.deepEqual(calls, [['OK']]);
});

test('a ticker answered with no bars is ready and empty, which is different from a failed load', async () => {
  const { cache } = harness({ respond: symbols => ({ feed: 'iex', bars: Object.fromEntries(symbols.map(symbol => [symbol, []])) }) });
  assert.equal(cache.status('AAA'), 'idle');
  const pending = cache.request(['AAA']);
  assert.equal(cache.status('AAA'), 'loading');
  await pending;
  assert.equal(cache.status('AAA'), 'ready');
  assert.deepEqual(cache.read('AAA').bars, []);
});

test('a failure with nothing saved reports error, backs off, and can be forced', async () => {
  let fail = true;
  const { cache, calls, advance } = harness({ respond: symbols => { if (fail) throw new Error('down'); return { feed: 'iex', bars: { [symbols[0]]: [bar('2026-12-02T14:30:00Z', 5)] } }; } });
  await cache.request(['AAA']);
  assert.equal(cache.status('AAA'), 'error');
  await cache.request(['AAA']);
  assert.equal(calls.length, 1, 'no immediate retry storm');
  advance(11_000);
  fail = false;
  await cache.request(['AAA']);
  assert.equal(calls.length, 2);
  assert.equal(cache.status('AAA'), 'ready');
});

test('a failed refresh keeps the last good bars', async () => {
  let fail = false;
  const { cache, advance } = harness({ respond: symbols => { if (fail) throw new Error('down'); return { feed: 'iex', bars: { [symbols[0]]: [bar('2026-12-02T14:30:00Z', 5)] } }; } });
  await cache.request(['AAA']);
  advance(60_000);
  fail = true;
  await cache.request(['AAA']);
  assert.equal(cache.status('AAA'), 'stale', 'old bars are kept but marked as not refreshed');
  assert.equal(cache.read('AAA').bars.length, 1);
  fail = false;
  advance(11_000);
  await cache.request(['AAA']);
  assert.equal(cache.status('AAA'), 'ready', 'a later good refresh clears the marker');
});

test('bars saved for another price feed are never returned for the expected feed', async () => {
  const { cache } = harness({ respond: symbols => ({ feed: 'sip', bars: { [symbols[0]]: [bar('2026-12-02T14:30:00Z', 5)] } }) });
  await cache.request(['AAA'], { feed: 'iex' });
  assert.equal(cache.read('AAA', 'iex'), undefined);
  assert.equal(cache.read('AAA', 'sip').bars.length, 1);
  assert.equal(cache.read('AAA').feed, 'sip');
});

test('subscribers hear about loading and loaded changes', async () => {
  const { cache } = harness();
  let heard = 0;
  const stop = cache.subscribe(() => { heard += 1; });
  const before = cache.getVersion();
  await cache.request(['AAA']);
  assert.ok(cache.getVersion() >= before + 2);
  assert.ok(heard >= 2);
  stop();
  const afterStop = heard;
  await cache.request(['ZZZ']);
  assert.equal(heard, afterStop);
});
