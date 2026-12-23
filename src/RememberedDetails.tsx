import { useEffect, useState, type ReactNode } from 'react';

const KEY = 'folio-sidebar-open-v1';
export const readOpenState = (id: string): boolean | null => {
  try { const v = (JSON.parse(localStorage.getItem(KEY) || '{}') as Record<string, unknown>)[id]; return typeof v === 'boolean' ? v : null; } catch { return null; }
};
const writeOpenState = (id: string, open: boolean) => {
  try { localStorage.setItem(KEY, JSON.stringify({ ...JSON.parse(localStorage.getItem(KEY) || '{}'), [id]: open })); } catch { /* remembering is optional */ }
};

/** A <details> whose open/closed choice is remembered on this device; `forceOpen` opens it (e.g. the current page is inside). */
export default function RememberedDetails({ id, forceOpen, className, summary, children }: { id: string; forceOpen?: boolean; className?: string; summary: ReactNode; children: ReactNode }) {
  const [open, setOpen] = useState(() => readOpenState(id) ?? !!forceOpen);
  useEffect(() => { if (forceOpen) setOpen(true); }, [forceOpen]);
  return <details className={className} open={open} onToggle={event => { const next = event.currentTarget.open; if (next !== open) { setOpen(next); writeOpenState(id, next); } }}>
    <summary>{summary}</summary>{children}
  </details>;
}
