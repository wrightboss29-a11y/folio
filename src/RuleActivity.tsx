import type { Alert, Instrument, Rule } from './types';
import { ruleActivityLines } from './ruleActivityLogic';
import './rule-activity.css';

// Two small lines under an alert rule: the latest saved alert of the same type for its target, and why it cannot fire (if so).
export function RuleActivity({ rule, alerts, instruments, timeZone }: { rule: Rule; alerts: Alert[]; instruments: Instrument[]; timeZone?: string }) {
  const [last, skipped] = ruleActivityLines(rule, alerts, instruments, timeZone);
  return <div className="rule-activity"><span>{last}</span>{skipped && <span className="rule-activity-skip">{skipped}</span>}</div>;
}
