export function sourceStatusMessage(source: { id: string; status: string; message: string; last_attempt?: string | null }) {
  if (source.id === 'calendar:bls' && source.status === 'error' && source.message === 'Source unavailable. Folio will retry on the next source cycle.') {
    return 'The official BLS calendar and RSS endpoints returned HTTP 403. Folio will retry; BLS release dates are unavailable until access is restored.';
  }
  if (source.id === 'issuer-page-history' && source.status === 'error' && source.last_attempt) {
    return source.message + ' This status reflects the last attempted eligible issuer page, which may be older than current feed checks.';
  }
  return source.message;
}

export type SourceFreshness = 'fresh' | 'partial' | 'retrying' | 'stale' | 'error' | 'setup' | 'paused' | 'pending';

export function sourceFreshness(source: { id: string; status: string; last_success: string | null }, now = Date.now()): SourceFreshness {
  if (source.status === 'paused') return 'paused';
  if (source.status === 'setup') return 'setup';
  const limit = source.id === 'sec' || source.id.startsWith('sec:') || source.id.startsWith('feed:') || source.id.startsWith('researchfeed:')
    ? 2 * 60 * 60 * 1000
    : source.id.startsWith('price:') || source.id === 'massive'
      ? 4 * 24 * 60 * 60 * 1000
      : null;
  if (source.status !== 'ok' && source.status !== 'partial' && source.status !== 'error') return 'pending';
  if (!source.last_success) return source.status === 'error' ? 'error' : source.status === 'partial' ? 'partial' : 'pending';

  const age = now - Date.parse(source.last_success);
  if (source.status === 'error') {
    return limit !== null && Number.isFinite(age) && age >= -60_000 && age <= limit ? 'retrying' : 'error';
  }
  if (source.status === 'partial') {
    return limit !== null && (!Number.isFinite(age) || age < -60_000 || age > limit) ? 'stale' : 'partial';
  }
  if (limit === null) return 'fresh';

  return !Number.isFinite(age) || age < -60_000 || age > limit ? 'stale' : 'fresh';
}
