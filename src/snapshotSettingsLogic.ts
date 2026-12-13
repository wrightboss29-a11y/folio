export type SnapshotView = { enabled: boolean; folder: string; session: string | null; ok: boolean | null; message: string; lastAttempt: string | null };

const date = (v: unknown): v is string => typeof v === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(v);

/** GET /api/daily-snapshot -> what the Settings panel shows. A bad shape (older service) means no panel. */
export function snapshotView(data: unknown): SnapshotView | null {
  const d = data as { enabled?: unknown; folder?: unknown; last_closed_session?: unknown; last?: { status?: unknown; message?: unknown; last_attempt?: unknown } | null } | null;
  if (!d || typeof d !== 'object' || typeof d.enabled !== 'boolean' || typeof d.folder !== 'string') return null;
  const last = d.last && typeof d.last === 'object' ? d.last : null;
  return { enabled: d.enabled, folder: d.folder, session: date(d.last_closed_session) ? d.last_closed_session : null,
    ok: last ? last.status === 'ok' : null, message: last && typeof last.message === 'string' ? last.message : '',
    lastAttempt: last && typeof last.last_attempt === 'string' ? last.last_attempt : null };
}

/** One line for Service status: the last write, an error, or why nothing was written. */
export function snapshotStatusLine(v: SnapshotView): string {
  if (v.ok === false) return v.message || 'The last snapshot could not be written.';
  if (v.ok) return v.message;
  if (!v.folder) return 'Choose a folder to turn this on.';
  return v.enabled ? 'Waiting for the next close.' : 'Off. Nothing is written until you switch it on.';
}
