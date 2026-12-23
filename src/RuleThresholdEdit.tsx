import { useState } from 'react';
import { parseThreshold } from './ruleEditLogic';
import type { Rule } from './types';
import './rule-edit.css';

/** Inline threshold editor for one alert rule row: change the number without deleting and re-creating the rule. */
export default function RuleThresholdEdit({ rule, onSave }: { rule: Rule; onSave: (rule: Rule, threshold: number) => Promise<boolean> }) {
  const [open, setOpen] = useState(false), [text, setText] = useState(''), [error, setError] = useState(''), [busy, setBusy] = useState(false);
  if (!open) return <button type="button" className="rule-edit-open" aria-label={`Change the threshold of this ${rule.kind} rule`} onClick={() => { setText(String(rule.threshold ?? '')); setError(''); setOpen(true); }}>Edit</button>;
  const submit = async () => {
    const parsed = parseThreshold(rule.kind, text);
    if ('error' in parsed) { setError(parsed.error); return; }
    if (parsed.value === rule.threshold) { setOpen(false); return; }
    setBusy(true);
    const ok = await onSave(rule, parsed.value);
    setBusy(false);
    if (ok) setOpen(false);
  };
  return <form className="rule-edit-form" onSubmit={e => { e.preventDefault(); void submit(); }}>
    <input type="number" step="any" inputMode="decimal" autoFocus value={text} aria-label="New threshold" aria-invalid={!!error} onChange={e => { setText(e.target.value); setError(''); }} onKeyDown={e => { if (e.key === 'Escape') { e.stopPropagation(); setOpen(false); } }} />
    <button type="submit" className="button secondary" disabled={busy}>Save</button>
    <button type="button" className="button secondary" onClick={() => setOpen(false)}>Cancel</button>
    {error && <small role="alert" className="rule-edit-error">{error}</small>}
  </form>;
}
