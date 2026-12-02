import test from 'node:test';
import assert from 'node:assert/strict';
import { createRequestCache } from '../src/requestCache.ts';

test('simultaneous callers share one request and a recent answer is reused', async () => {
  let clock = 0, loads = 0;
  const cache = createRequestCache(async key => { loads += 1; return `${key}:${loads}`; }, { ttlMs: 1000, now: () => clock });
  const [a, b] = await Promise.all([cache.get('x'), cache.get('x')]);
  assert.equal(a, b);
  assert.equal(loads, 1);
  clock = 500;
  assert.equal(await cache.get('x'), 'x:1');
  clock = 1500;
  assert.equal(await cache.get('x'), 'x:2');
  assert.equal(await cache.get('x', true), 'x:3');
  assert.equal(cache.stats().loads, 3);
});

test('failures are not cached, so a retry asks again', async () => {
  let attempts = 0;
  const cache = createRequestCache(async () => { attempts += 1; if (attempts === 1) throw new Error('down'); return 'ok'; });
  await assert.rejects(cache.get('x'), /down/);
  assert.equal(await cache.get('x'), 'ok');
  assert.equal(attempts, 2);
});

test('keys are independent and the cache is bounded', async () => {
  const cache = createRequestCache(async key => key, { maxEntries: 2 });
  await cache.get('a'); await cache.get('b'); await cache.get('c');
  await cache.get('a');
  assert.equal(cache.stats().loads, 4);
});
