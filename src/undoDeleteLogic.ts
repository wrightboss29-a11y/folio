// What to send back to the service to restore a record the user just deleted. Only fields the service accepts are included.
import type { EventItem, Rule } from './types.ts';

/** The service replaces a rule with the same id, so sending it again restores it as it was. */
export function ruleRestorePayload(rule: Rule) {
  return { id: rule.id, kind: rule.kind, target_type: rule.target_type, target: rule.target, enabled: !!rule.enabled, threshold: rule.threshold };
}

/** Manually added events can be created again (with a new id). Null when the event cannot be recreated faithfully. */
export function eventRestorePayload(event: EventItem | undefined) {
  if (!event || event.source !== 'Manually confirmed' || !event.occurs_at) return null;
  if (event.kind !== 'earnings' && event.kind !== 'company') return null;
  return { symbol: event.symbol, kind: event.kind, title: event.title, url: event.url, occurs_at: event.occurs_at, summary: event.summary || '' };
}
