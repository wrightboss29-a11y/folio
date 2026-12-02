import test from 'node:test';
import assert from 'node:assert/strict';
import {nearbyMoverStories} from '../src/moverStories.ts';
const story=(id,symbol,at,extra={})=>({id,symbol,kind:'news',title:id,url:`https://example.com/${id}`,source:'Source',published_at:at,...extra});
test('selects company stories near the move before the observation, newest first',()=>{
 const items=[story('prior','NVDA','2026-10-27T20:00:00Z'),story('same','NVDA','2026-10-28T14:00:00Z'),story('later','NVDA','2026-10-28T18:00:00Z'),story('other','AMD','2026-10-28T14:00:00Z'),story('old','NVDA','2026-10-26T12:00:00Z')];
 assert.deepEqual(nearbyMoverStories(items,'NVDA','2026-10-28','America/New_York',Date.parse('2026-10-28T16:00:00Z')).map(x=>x.id),['same','prior']);
});
test('excludes unsupported links and deduplicates shared stories',()=>{
 const items=[story('a','NVDA','2026-10-28T14:00:00Z',{story_key:'same'}),story('b','NVDA','2026-10-28T13:00:00Z',{story_key:'same'}),story('c','NVDA','2026-10-28T12:00:00Z',{url:'javascript:alert(1)'})];
 assert.deepEqual(nearbyMoverStories(items,'NVDA','2026-10-28','America/New_York',Date.parse('2026-10-28T16:00:00Z')).map(x=>x.id),['a']);
});
test('matches individual ticker tokens in publisher coverage without substring matches',()=>{
 const items=[story('multi','NVDA, AMD','2026-10-28T14:00:00Z'),story('unrelated','NVDAA','2026-10-28T13:00:00Z')];
 assert.deepEqual(nearbyMoverStories(items,'NVDA','2026-10-28','America/New_York',Date.parse('2026-10-28T16:00:00Z')).map(x=>x.id),['multi']);
});
test('Monday context includes Friday and weekend stories, but not earlier or future stories',()=>{
 const items=[story('thursday','NVDA','2026-10-29T20:00:00Z'),story('friday','NVDA','2026-10-30T21:00:00Z'),story('sunday','NVDA','2026-11-01T18:00:00Z'),story('monday','NVDA','2026-11-02T14:00:00Z'),story('future','NVDA','2026-11-02T19:00:00Z')];
 assert.deepEqual(nearbyMoverStories(items,'NVDA','2026-11-02','America/New_York',Date.parse('2026-11-02T16:00:00Z'),5).map(x=>x.id),['monday','sunday','friday']);
});
test('daily context excludes stories after the assumed Eastern close',()=>{
 const items=[story('before','NVDA','2026-11-02T20:59:00Z'),story('after','NVDA','2026-11-02T21:01:00Z')];
 assert.deepEqual(nearbyMoverStories(items,'NVDA','2026-11-02','America/New_York',Date.parse('2026-11-03T00:00:00Z'),3,true).map(x=>x.id),['before']);
});
