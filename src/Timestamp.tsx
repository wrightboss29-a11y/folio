import type { ReactNode } from 'react';
import { absoluteTime, describeAge, freshnessOf } from './timeFormat';
import './ux.css';

const STATE_LABEL = { fresh: 'Fresh', aging: 'Aging', stale: 'Stale', unknown: '' } as const;

// <time> with a machine-readable value; hover, focus or long-press shows the relative age, absolute time and source.
export function Timestamp({ value, children, source, now = Date.now(), timeZone }: {
  value: string | null | undefined; children: ReactNode; source?: string; now?: number; timeZone?: string;
}) {
  const absolute = absoluteTime(value, timeZone);
  if (!absolute) return <time>{children}</time>;
  const parts = [describeAge(value, now), absolute, source ? `Source: ${source}` : null].filter(Boolean);
  const detail = parts.join(' · ');
  // Focusable so keyboard and touch users get the same detail as hover: shown on focus, read out by screen readers.
  return <time className="ux-time" tabIndex={0} dateTime={new Date(value as string).toISOString()} title={detail} data-detail={detail}>{children}<span className="sr-only"> ({detail})</span></time>;
}

// "Checked 4 min ago · Fresh". The state is written out, never colour alone. Missing time reads as missing.
export function FreshnessChip({ value, label = 'Checked', freshMs, staleMs = freshMs, source, now = Date.now(), timeZone, missing = 'Not checked yet' }: {
  value: string | null | undefined; label?: string; freshMs: number; staleMs?: number; source?: string; now?: number; timeZone?: string; missing?: string;
}) {
  const state = freshnessOf(value, now, freshMs, staleMs);
  const age = describeAge(value, now);
  if (state === 'unknown' || !age) return <span className="ux-fresh ux-fresh-unknown">{missing}</span>;
  const title = [absoluteTime(value, timeZone), source ? `Source: ${source}` : null].filter(Boolean).join(' · ');
  return <span className={`ux-fresh ux-fresh-${state}`} title={title}>
    <time dateTime={new Date(value as string).toISOString()}>{label} {age}</time> · {STATE_LABEL[state]}
  </span>;
}
