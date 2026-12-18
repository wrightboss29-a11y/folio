import {test} from 'node:test';
import assert from 'node:assert/strict';
import {geopoliticsTopics,policyDate} from '../src/geopoliticsUtils.ts';

test('export privilege and entity-list notices are discoverable as trade policy',()=>{
 const trade=geopoliticsTopics.find(item=>item.label==='Trade and export controls');
 assert.ok(trade.pattern.test('Order renewing temporary denial of export privileges'));
 assert.ok(trade.pattern.test('Additions to the Entity List'));
});

test('date-only regulatory notices do not show an invented local publication time',()=>{
 assert.equal(policyDate('2026-12-07T05:00:00Z','day','America/New_York'),'Dec 7, 2026 · date only');
 assert.equal(policyDate('invalid','day','America/New_York'),'Date unavailable');
});
