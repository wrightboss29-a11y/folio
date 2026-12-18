import test from 'node:test';
import assert from 'node:assert/strict';
import {addAlternateRecord,mergeStorySymbols,isRecentStory,trackedStorySymbols,marketReviewEligibility,matchesMarketSearch,marketStoryIdentity} from '../src/marketStoryUtils.ts';
test('combined cards retain distinct saved records without duplicating a reader',()=>{
 const primary={id:'1',origin:'company',symbol:'NVDA'};
 const alternate={id:'2',origin:'company',symbol:'MSFT'};
 const otherOrigin={id:'1',origin:'market',symbol:'ORCL'};
 let records=addAlternateRecord(primary,[],alternate);
 records=addAlternateRecord(primary,records,alternate);
 records=addAlternateRecord(primary,records,primary);
 records=addAlternateRecord(primary,records,otherOrigin);
 assert.deepEqual(records,[alternate,otherOrigin]);
 assert.equal(mergeStorySymbols(primary.symbol,...records.map(item=>item.symbol)),'MSFT, NVDA, ORCL');
});
test('one article preserves every linked tracked ticker without duplicate labels',()=>{
 const symbols=mergeStorySymbols('NVDA, AMD','AMD, INTC','MARKET');
 assert.equal(symbols,'AMD, INTC, MARKET, NVDA');
 assert.deepEqual(trackedStorySymbols(symbols,new Set(['NVDA','AMD','INTC'])),['AMD','INTC','NVDA']);
});
test('recent coverage excludes invalid, future, and too-old timestamps',()=>{
 const now=Date.parse('2026-10-26T12:00:00Z');
 assert.equal(isRecentStory('2026-10-26T11:00:00Z',now,1),true);
 assert.equal(isRecentStory('2026-10-26T12:01:00Z',now,1),false);
 assert.equal(isRecentStory('2026-10-24T12:00:00Z',now,1),false);
 assert.equal(isRecentStory('bad',now,1),false);
});

test('automatic market review requires a recent substantive source excerpt',()=>{
 const now=Date.parse('2026-10-26T12:00:00Z');
 const item={autoId:'rss:1',title:'NVIDIA announces chips',text:'NVIDIA announces chips\nNVIDIA announces chips Publisher',published_at:'2026-10-26T11:00:00Z'};
 assert.equal(marketReviewEligibility(item,now),'thin');
 item.text='NVIDIA announces chips\nExecutives explained production capacity expanded significantly alongside supplier commitments and customer deployment schedules.';
 assert.equal(marketReviewEligibility(item,now),'eligible');
 item.published_at='2026-10-22T11:00:00Z';assert.equal(marketReviewEligibility(item,now),'old');
});

test('market coverage search matches source, ticker and text literally',()=>{
 const story={title:'Energy outlook',text:'Natural gas production',source:'EIA Today in Energy',symbol:'CEG'};
 assert.equal(matchesMarketSearch(story,'eia today'),true);
 assert.equal(matchesMarketSearch(story,'ceg'),true);
 assert.equal(matchesMarketSearch(story,'[.*]'),false);
});

test('merging requires an exact saved excerpt fingerprint',()=>{
 assert.equal(marketStoryIdentity({id:'a',story_key:'same'}),marketStoryIdentity({id:'b',story_key:'same'}));
 assert.notEqual(marketStoryIdentity({id:'a',story_key:'first'}),marketStoryIdentity({id:'b',story_key:'second'}));
 assert.notEqual(marketStoryIdentity({id:'a'}),marketStoryIdentity({id:'b'}));
});
