// Rule activity: what the data already on screen says about an alert rule. Alerts do not record thresholds, so this reports the
// last alert of the same kind for the rule's target, never "the last time the rule fired". Nothing here is advice.
import type { Alert, Instrument, Rule } from './types.ts';
import { kindLabel } from './alertsHealthLogic.ts';

export const ALERT_HISTORY_LIMIT = 500; // the service sends the latest 500 saved alerts
// Mirrors Store.matching_rules in backend/store.py: these instruments never raise alerts.
const SKIPPED = ['sold', 'archived', 'unverified'];

type Inst = Pick<Instrument, 'symbol' | 'name' | 'groups' | 'status' | 'verified'>;

const skipReason = (i: Inst) => SKIPPED.includes(i.status) ? i.status : i.verified ? null : 'unverified';

export function ruleSkipNote(rule: Pick<Rule, 'kind' | 'target_type' | 'target'>, instruments: Inst[]): string | null {
  if (rule.kind === 'macro' && rule.target_type === 'all') return null; // calendar rules do not depend on an instrument
  if (rule.target_type === 'symbol') {
    const i = instruments.find(x => x.symbol === rule.target);
    const why = i && skipReason(i);
    return why ? `Skipped: ${i.name || i.symbol} is ${why}` : null;
  }
  const pool = rule.target_type === 'group' ? instruments.filter(i => i.groups.includes(rule.target)) : rule.target_type === 'all' ? instruments : [];
  return pool.length && pool.every(i => skipReason(i)) ? `Skipped: every company ${rule.target_type === 'group' ? `in ${rule.target} ` : ''}is sold, archived or unverified` : null;
}

export function lastRuleAlert(rule: Pick<Rule, 'kind' | 'target_type' | 'target'>, alerts: Pick<Alert, 'kind' | 'symbol' | 'created_at'>[], instruments: Inst[]): string | null {
  const inGroup = new Set(rule.target_type === 'group' ? instruments.filter(i => i.groups.includes(rule.target)).map(i => i.symbol) : []);
  let best: string | null = null, bestMs = -Infinity;
  for (const a of alerts) {
    if (a.kind !== rule.kind) continue;
    if (rule.target_type === 'symbol' ? a.symbol !== rule.target : rule.target_type === 'group' && !inGroup.has(a.symbol)) continue;
    const ms = Date.parse(a.created_at);
    if (Number.isFinite(ms) && ms > bestMs) { bestMs = ms; best = a.created_at; }
  }
  return best;
}

export function ruleActivityLines(rule: Rule, alerts: Alert[], instruments: Inst[], timeZone?: string): string[] {
  const last = lastRuleAlert(rule, alerts, instruments);
  const target = rule.target_type === 'all' ? 'any company' : rule.target;
  let date = '';
  if (last) { try { date = new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', year: 'numeric', timeZone }).format(Date.parse(last)); } catch { date = new Date(last).toISOString().slice(0, 10); } }
  const lines = [last ? `Last ${kindLabel(rule.kind)} alert for ${target}: ${date}` : `No alert of this type in your latest ${ALERT_HISTORY_LIMIT} saved alerts`];
  const skip = ruleSkipNote(rule, instruments);
  return skip ? [...lines, skip] : lines;
}
