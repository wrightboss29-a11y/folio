// Plain words for a source's saved status, matching the Settings "Source health" list.
const LABELS: Record<string, string> = { ok: 'Connected', setup: 'Needs setup', partial: 'Partly available', error: 'Unavailable', paused: 'Paused', resolved: 'Resolved' };
export const sourceStatusLabel = (status: unknown): string => typeof status === 'string' && status ? LABELS[status] ?? status : '—';
