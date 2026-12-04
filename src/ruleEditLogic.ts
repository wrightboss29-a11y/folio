// Editing an alert rule's threshold and spotting exact duplicates. Ranges mirror Store.save_rule in backend/store.py,
// which stays the authority; this only gives a clear message before the request is sent.
import type { Rule } from './types.ts';

export const THRESHOLD_KINDS = ['rsi_below', 'rsi_above', 'daily_move', 'price_above', 'price_below', 'volume', 'drawdown'];

export const hasThreshold = (kind: string) => THRESHOLD_KINDS.includes(kind);

/** The number to save, or a plain-language reason it cannot be saved. */
export function parseThreshold(kind: string, text: string): { value: number } | { error: string } {
  if (!text.trim()) return { error: 'Enter a number.' };
  const value = Number(text);
  if (!Number.isFinite(value)) return { error: 'Enter a number.' };
  if ((kind === 'rsi_below' || kind === 'rsi_above') && (value < 0 || value > 100)) return { error: 'RSI is between 0 and 100.' };
  if (kind === 'drawdown' && (value < -100 || value > 0)) return { error: 'A drawdown is between -100 and 0.' };
  if (['price_above', 'price_below', 'volume', 'daily_move'].includes(kind) && value <= 0) return { error: 'Use a number above zero.' };
  return { value };
}

type RuleShape = Pick<Rule, 'kind' | 'target_type' | 'target' | 'threshold'> & { id?: string };

/** An existing rule with the same signal, target and threshold (ignoring `candidate` itself). */
export function findDuplicateRule(rules: RuleShape[], candidate: RuleShape): RuleShape | undefined {
  const target = (r: RuleShape) => r.target_type === 'all' || r.kind === 'macro' ? '' : r.target;
  return rules.find(r => r.id !== candidate.id && r.kind === candidate.kind && target(r) === target(candidate)
    && (r.target_type === 'all' || r.kind === 'macro') === (candidate.target_type === 'all' || candidate.kind === 'macro')
    && (r.threshold ?? null) === (candidate.threshold ?? null));
}
