import { useCallback, useMemo, useState } from 'react';
import { request } from './api';
import type { Alert } from './types';
import { SNAPSHOT_ALERT_LIMIT, applyLocalAlertAction, mergeOlderAlerts, oldestCursor, olderAlertsPath } from './olderAlerts';

type Page = { alerts: Alert[]; has_more: boolean };

/** Pages of alerts older than the snapshot's 500, fetched on demand from GET /api/alerts. */
export function useOlderAlerts(snapshotAlerts: Alert[]) {
  const [older, setOlder] = useState<Alert[]>([]);
  const [hasMore, setHasMore] = useState<boolean | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const merged = useMemo(() => mergeOlderAlerts(snapshotAlerts, older), [snapshotAlerts, older]);
  const canLoadMore = hasMore ?? snapshotAlerts.length >= SNAPSHOT_ALERT_LIMIT;
  const loadMore = useCallback(async () => {
    const cursor = oldestCursor(merged);
    if (!cursor || loading) return;
    setLoading(true); setError('');
    try {
      const page = await request<Page>(olderAlertsPath(cursor));
      setOlder(current => [...current, ...page.alerts]);
      setHasMore(page.has_more);
    } catch (e) { setError((e as Error).message); }
    finally { setLoading(false); }
  }, [merged, loading]);
  const applyLocal = useCallback((ids: string[], action: string, hours?: number) => {
    const set = new Set(ids);
    setOlder(current => current.map(alert => set.has(alert.id) ? applyLocalAlertAction(alert, action, Date.now(), hours) : alert));
  }, []);
  return { alerts: merged, canLoadMore, loading, error, loadMore, applyLocal, loadedOlder: older.length };
}
