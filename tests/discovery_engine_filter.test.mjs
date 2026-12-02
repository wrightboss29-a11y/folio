import test from 'node:test';
import assert from 'node:assert/strict';
import { discoveryEngines, matchesDiscoveryEngine } from '../src/discoveryEngineFilter.ts';

test('discovery filters include a lead for every engine that found it', () => {
 const leads = [{engines:['SearXNG','GDELT']},{engines:['GDELT']},{engines:[]}];
 assert.deepEqual(discoveryEngines(leads), ['GDELT','SearXNG']);
 assert.equal(leads.filter(lead=>matchesDiscoveryEngine(lead,'GDELT')).length,2);
 assert.equal(leads.filter(lead=>matchesDiscoveryEngine(lead,'SearXNG')).length,1);
 assert.equal(leads.filter(lead=>matchesDiscoveryEngine(lead,'')).length,3);
});

test('an engine literally named all remains selectable', () => {
 assert.equal(matchesDiscoveryEngine({engines:['other']},'all'),false);
 assert.equal(matchesDiscoveryEngine({engines:['all']},'all'),true);
});
