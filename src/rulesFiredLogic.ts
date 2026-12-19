import { dayInZone } from './alertsByCompanyLogic.ts';

export type RulesFiredData = { days: number; rules: { rule_id: string; rule_text: string; count: number; latest_at: string }[] };
export type RuleFiredRow = { ruleId: string; text: string; count: number; latest: string | null };

/** Rows in server order (count desc); null when the data is missing or not the expected shape, so the panel hides against an older service. */
export function rulesFiredRows(data: unknown, timezone: string): RuleFiredRow[] | null {
  const rules = (data as Partial<RulesFiredData> | null | undefined)?.rules;
  if (!Array.isArray(rules)) return null;
  const rows: RuleFiredRow[] = [];
  for (const r of rules) {
    if (!r || typeof r.rule_id !== 'string' || !r.rule_id || typeof r.rule_text !== 'string' || !r.rule_text.trim()) continue;
    if (typeof r.count !== 'number' || !Number.isFinite(r.count) || r.count < 1) continue;
    rows.push({ ruleId: r.rule_id, text: r.rule_text, count: r.count, latest: typeof r.latest_at === 'string' ? dayInZone(r.latest_at, timezone) : null });
  }
  return rows;
}

export function summary(data: { days?: number; rules: unknown[] }): string {
  const n = rulesFiredRows(data, 'UTC')?.length ?? 0;
  const days = typeof data.days === 'number' && Number.isFinite(data.days) ? data.days : 30;
  const span = `${days} ${days === 1 ? 'day' : 'days'}`;
  return n ? `${n} ${n === 1 ? 'rule' : 'rules'} raised alerts in the last ${span}` : `No alerts in the last ${span} are linked to a single rule`;
}
