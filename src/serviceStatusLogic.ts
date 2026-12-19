export type MarketSession = {
  phase?: string; open_at?: string | null; close_at?: string | null; next_open_at?: string | null;
  early_close?: boolean | null; extended_hours_note?: string | null;
};
export type Feature = { available: boolean; reason: string | null };
export type Capabilities = {
  version?: string; network?: boolean; features?: Record<string, Feature>;
  auto_backup?: { enabled: boolean; keep: number; reason: string | null };
};

const ET = 'America/New_York';
const timeFmt = new Intl.DateTimeFormat('en-US', { timeZone: ET, hour: 'numeric', minute: '2-digit' });
const dayFmt = new Intl.DateTimeFormat('en-US', { timeZone: ET, weekday: 'short' });

/** "4:00 PM ET", or with weekday "Mon 9:30 AM ET"; null when the timestamp is missing or bad. */
export function etTime(iso?: string | null, withDay = false): string | null {
  const d = iso ? new Date(iso) : null;
  if (!d || isNaN(d.getTime())) return null;
  return `${withDay ? dayFmt.format(d) + ' ' : ''}${timeFmt.format(d)} ET`;
}

const UNAVAILABLE = 'Session hours unavailable';

/** Short chip label plus the full sentence for title/aria-label. A null session (request failed) is unavailable. */
export function sessionLabel(s: MarketSession | null): { phase: string; label: string; title: string } {
  const phase = s?.phase || 'unavailable';
  const opens = etTime(s?.next_open_at || s?.open_at, true);
  let label: string, title: string;
  if (phase === 'open') {
    const close = etTime(s?.close_at);
    label = title = close ? `Market open · ${s?.early_close ? 'early close' : 'closes'} ${close}` : 'Market open';
  } else if (phase === 'pre_market') {
    const open = etTime(s?.open_at);
    label = title = open ? `Pre-market · opens ${open}` : 'Pre-market';
  } else if (phase === 'after_hours') {
    label = 'After hours';
    title = (s?.early_close ? 'After hours (early close today)' : 'After hours') + (opens ? ` · opens ${opens}` : '');
  } else if (phase === 'closed') {
    label = title = opens ? `Closed · opens ${opens}` : 'Closed';
  } else return { phase: 'unavailable', label: UNAVAILABLE, title: UNAVAILABLE };
  if (s?.extended_hours_note) title += `. ${s.extended_hours_note}`;
  return { phase, label, title };
}

const FEATURE_NAMES: Record<string, string> = {
  push: 'Push notifications',
  article_extraction: 'Full-article text extraction',
  pdf_text: 'PDF report text',
  market_calendar: 'Market holiday calendar',
  local_ai: 'Local AI',
};

export type CapabilityRow = { id: string; name: string; available: boolean; detail: string | null };

/** Flatten /api/capabilities into display rows; unknown feature keys still show, with a readable name. */
export function capabilityRows(c: Capabilities | null): CapabilityRow[] {
  if (!c) return [];
  const rows: CapabilityRow[] = [];
  if (typeof c.network === 'boolean') rows.push({ id: 'network', name: 'Background network checks', available: c.network,
    detail: c.network ? null : 'The service was started without network access (local preview).' });
  for (const [id, f] of Object.entries(c.features || {})) {
    rows.push({ id, name: FEATURE_NAMES[id] || id.replace(/_/g, ' ').replace(/^./, ch => ch.toUpperCase()),
      available: !!f?.available, detail: f?.available ? null : f?.reason || 'No reason given.' });
  }
  if (c.auto_backup) rows.push({ id: 'auto_backup', name: 'Automatic daily backups', available: !!c.auto_backup.enabled,
    detail: c.auto_backup.reason || (c.auto_backup.enabled ? `Keeping ${c.auto_backup.keep} daily backups.` : 'Off.') });
  return rows;
}
