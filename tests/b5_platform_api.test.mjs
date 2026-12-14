// TEST: src/api.ts request layer (timeouts, dedupe, retry, ETag/304, error text) with a stubbed fetch.
import test from 'node:test';
import assert from 'node:assert/strict';

const box = () => { const m = new Map(); return { getItem: k => m.get(k) ?? null, setItem: (k, v) => m.set(k, String(v)), removeItem: k => m.delete(k) }; };
Object.defineProperty(globalThis, 'location', { value: { protocol: 'http:', hostname: '127.0.0.1', origin: 'http://127.0.0.1:8766' }, configurable: true });
Object.defineProperty(globalThis, 'localStorage', { value: box(), configurable: true });
Object.defineProperty(globalThis, 'sessionStorage', { value: box(), configurable: true });
const api = await import('../src/api.ts');
api.RETRY_DELAYS_MS.splice(0, 2, 0, 0);

const reply = (status, body, headers = {}) => new Response(body, { status, headers });
let calls = [];
const stub = handler => { calls = []; globalThis.fetch = async (url, init) => { calls.push({ url, init }); return handler(calls.length, init); }; };

test('two GETs for the same address share one request and get separate copies', async () => {
  let release; const gate = new Promise(r => { release = r; });
  stub(async () => { await gate; return reply(200, '{"items":[1]}'); });
  const a = api.request('/api/x'), b = api.request('/api/x');
  release();
  const [ra, rb] = await Promise.all([a, b]);
  assert.equal(calls.length, 1);
  assert.deepEqual(ra, rb); assert.notEqual(ra, rb);
});

test('a POST is never shared or retried', async () => {
  stub(() => { throw new TypeError('Failed to fetch'); });
  await assert.rejects(api.request('/api/y', {}), /cannot reach its monitor/);
  assert.equal(calls.length, 1);
});

test('a GET that cannot reach the monitor is retried, then succeeds', async () => {
  stub(n => { if (n < 3) throw new TypeError('Failed to fetch'); return reply(200, '{"ok":true}'); });
  assert.deepEqual(await api.request('/api/retry'), { ok: true });
  assert.equal(calls.length, 3);
});

test('a GET stops after the retries and reports a plain message', async () => {
  stub(() => { throw new TypeError('Failed to fetch'); });
  await assert.rejects(api.request('/api/down'), /cannot reach its monitor/);
  assert.equal(calls.length, 3);
});

test('a deliberate 503 is not retried and keeps the server message', async () => {
  stub(() => reply(503, '{"error":"AI is paused"}'));
  await assert.rejects(api.request('/api/ai'), /AI is paused/);
  assert.equal(calls.length, 1);
});

test('a timeout has a readable message', () => {
  assert.match(api.failureMessage(new DOMException('signal timed out', 'TimeoutError')), /did not answer within 25 seconds/);
});

test('a non-JSON error page gives the HTTP status, not a parse error', async () => {
  stub(() => reply(500, '<html>oops</html>'));
  await assert.rejects(api.request('/api/html'), err => /HTTP 500/.test(err.message) && err.status === 500);
});

test('an unreadable 200 reply says so', async () => {
  stub(() => reply(200, 'not json'));
  await assert.rejects(api.request('/api/bad'), /could not read/);
});

test('ETag: the second GET sends If-None-Match and a 304 returns the saved answer', async () => {
  stub(n => n === 1 ? reply(200, '{"v":1}', { ETag: '"abc"' }) : reply(304, null, { ETag: '"abc"' }));
  assert.deepEqual(await api.request('/api/etag'), { v: 1 });
  assert.deepEqual(await api.request('/api/etag'), { v: 1 });
  assert.equal(calls[1].init.headers['If-None-Match'], '"abc"');
});

test('activity listeners see start and end, and a throwing listener does not break requests', async () => {
  const seen = [];
  const off1 = api.onApiActivity(() => { throw new Error('bad listener'); });
  const off2 = api.onApiActivity(a => seen.push(a.phase + ':' + (a.status ?? a.error)));
  stub(() => reply(200, '{}', { Date: 'Mon, 14 Dec 2026 15:00:00 GMT' }));
  await api.request('/api/watch');
  off1(); off2();
  assert.deepEqual(seen, ['start:undefined', 'end:200']);
});

test('requestBlob reports the server error text', async () => {
  stub(() => reply(404, '{"error":"No such export"}'));
  await assert.rejects(api.requestBlob('/api/file'), /No such export/);
});
