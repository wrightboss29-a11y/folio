import test from 'node:test';
import assert from 'node:assert/strict';
import { sourceFreshness, sourceStatusMessage } from '../src/sourceStatus.ts';

test('BLS source health explains the verified access gap when the service has a generic error', () => {
  assert.match(sourceStatusMessage({ id:'calendar:bls', status:'error', message:'Source unavailable. Folio will retry on the next source cycle.' }), /HTTP 403/);
  assert.match(sourceStatusMessage({ id:'calendar:bls', status:'error', message:'Source unavailable. Folio will retry on the next source cycle.' }), /BLS release dates are unavailable/);
});

test('source health preserves specific server messages and other source errors', () => {
  const specific='The official BLS calendar returned HTTP 403.';
  assert.equal(sourceStatusMessage({ id:'calendar:bls', status:'error', message:specific }), specific);
  assert.equal(sourceStatusMessage({ id:'calendar:bea', status:'error', message:'Timeout' }), 'Timeout');
});

test('per-issuer SEC checks become stale after the two-hour refresh window', () => {
  const now=Date.parse('2026-11-08T16:00:00Z');
  assert.equal(sourceFreshness({id:'sec:NVDA',status:'ok',last_success:'2026-11-08T14:30:00Z'},now),'fresh');
  assert.equal(sourceFreshness({id:'sec:NVDA',status:'ok',last_success:'2026-11-08T13:45:00Z'},now),'stale');
});

test('recently failing SEC and research feeds remain labeled retrying, not fresh', () => {
  const now=Date.parse('2026-11-08T16:00:00Z');
  assert.equal(sourceFreshness({id:'sec:NVDA',status:'error',last_success:'2026-11-08T15:40:00Z'},now),'retrying');
  assert.equal(sourceFreshness({id:'researchfeed:markets',status:'ok',last_success:'2026-11-08T15:40:00Z'},now),'fresh');
});

test('paused and partial sources stay distinct from failures and recent successes', () => {
  const now=Date.parse('2026-11-08T16:00:00Z');
  assert.equal(sourceFreshness({id:'feed:issuer',status:'paused',last_success:'2026-11-08T15:40:00Z'},now),'paused');
  assert.equal(sourceFreshness({id:'calendar:be',status:'partial',last_success:'2026-11-08T15:40:00Z'},now),'partial');
  assert.equal(sourceFreshness({id:'sec:NVDA',status:'partial',last_success:'2026-11-08T13:45:00Z'},now),'stale');
  assert.equal(sourceFreshness({id:'sec:NVDA',status:'partial',last_success:null},now),'partial');
});
