import test from 'node:test';
import assert from 'node:assert/strict';
import {recentMaterialAlerts} from '../src/materialAlerts.ts';
const now=Date.parse('2026-10-29T12:00:00Z');
const a=(id,kind,more={})=>({id,kind,created_at:'2026-10-29T11:00:00Z',read_at:null,...more});
test('shows focused issuer news and scheduled company reminders without generic noise',()=>{
 const alerts=[a('event:one','company',{headline_topics:['company_results']}),a('reminder:two','company'),a('event:three','company'),a('event:four','company_deals'),a('event:five','earnings')];
 assert.deepEqual(recentMaterialAlerts(alerts,now).map(x=>x.id),['event:one','reminder:two','event:four','event:five']);
});
test('excludes read, old, future and invalid alert dates',()=>{
 const alerts=[a('read','filing',{read_at:'2026-10-29T11:30:00Z'}),a('old','macro',{created_at:'2026-10-20T00:00:00Z'}),a('future','earnings',{created_at:'2026-10-30T00:00:00Z'}),a('bad','earnings',{created_at:'bad'})];
 assert.equal(recentMaterialAlerts(alerts,now).length,0);
});
