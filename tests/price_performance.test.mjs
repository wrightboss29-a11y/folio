import test from 'node:test';
import assert from 'node:assert/strict';
import { pricePerformance } from '../src/pricePerformance.ts';

test('does not invent complete sessions from a short history',()=>{
 const points=Array.from({length:6},(_,i)=>({date:`2026-06-${String(i+1).padStart(2,'0')}`,close:100+i}));
 assert.deepEqual(pricePerformance(points).map(x=>x.label),['5 sessions']);
 assert.equal(pricePerformance(points)[0].value,5.000000000000004);
});
test('YTD uses a previous year close and excludes an incomplete previous year',()=>{
 assert.equal(pricePerformance([{date:'2025-12-31',close:100},{date:'2026-01-02',close:110}])[0].label,'YTD');
 assert.deepEqual(pricePerformance([{date:'2025-10-01',close:100},{date:'2026-01-02',close:110}]),[]);
 assert.deepEqual(pricePerformance([{date:'2026-01-02',close:100},{date:'2026-06-01',close:110}]),[]);
});
