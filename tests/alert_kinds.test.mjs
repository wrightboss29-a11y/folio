import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { ALERT_KIND_LABELS } from '../src/alertsHealthLogic.ts';

test('every backend alert rule kind has exactly one label in the shared map', () => {
  const store = readFileSync(new URL('../backend/store.py', import.meta.url), 'utf8');
  const company = readFileSync(new URL('../backend/company_alerts.py', import.meta.url), 'utf8');
  const listed = store.match(/^RULE_KINDS=\[(.*)\]/m)[1].match(/'([a-z0-9_]+)'/g).map(k => k.slice(1, -1));
  const companyKinds = company.match(/COMPANY_ALERT_LABELS = \{([\s\S]*?)\}/)[1].match(/'([a-z_]+)'\s*:/g).map(k => k.split("'")[1]);
  assert.ok(store.includes('*COMPANY_ALERT_LABELS]'), 'RULE_KINDS still spreads the company labels');
  const kinds = [...listed, ...companyKinds];
  assert.ok(kinds.length > 20);
  for (const kind of kinds) assert.ok(ALERT_KIND_LABELS[kind]?.trim(), `missing label for ${kind}`);
  assert.deepEqual(Object.keys(ALERT_KIND_LABELS).sort(), [...new Set(kinds)].sort(), 'no labels for kinds the service does not know');
});
