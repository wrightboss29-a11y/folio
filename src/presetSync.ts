import { request } from './api.ts';
const KEY_RE = /^folio-[A-Za-z0-9:_.-]{1,80}$/;
// Same rule as the service: secrets and anything that decides where requests go (folio-server) are never synced.
const SECRET_RE = /token|key|secret|password|credential|auth|session|server|url|origin|host/i;
// Same list as the service: the UI promises these stay on this device (private notes, pins, mutes, limit, recents).
const PRIVATE_RE = /^folio-(ticker-notes|market-pinned|market-muted-publishers|concentration-limit|quick-search-recent|presets-restored)-v\d+$/;
const RESTORED = 'folio-presets-restored-v1';
const syncable = (k: string) => KEY_RE.test(k) && !SECRET_RE.test(k) && !PRIVATE_RE.test(k);

/** Local folio-* settings that may be copied to the server (never secrets, bounded size and count). */
export function collectPresets(store: { length: number; key(i: number): string | null; getItem(k: string): string | null }): Record<string, string> {
  const out: Record<string, string> = {};
  for (let i = 0; i < store.length && Object.keys(out).length < 100; i++) {
    const k = store.key(i);
    if (!k || !syncable(k)) continue;
    const v = store.getItem(k);
    if (v !== null && v.length <= 20000) out[k] = v;
  }
  return out;
}
export const presetHash = (p: Record<string, string>) => JSON.stringify(Object.keys(p).sort().map(k => [k, p[k]]));
/** Keys from the server that are not set locally; local choices always win. Only once per device, so a setting cleared here stays cleared. */
export function missingLocally(remote: unknown, store: { getItem(k: string): string | null }): Record<string, string> {
  const out: Record<string, string> = {};
  if (!remote || typeof remote !== 'object' || store.getItem(RESTORED) !== null) return out;
  for (const [k, v] of Object.entries(remote as Record<string, unknown>))
    if (typeof v === 'string' && syncable(k) && v.length <= 20000 && store.getItem(k) === null) out[k] = v;
  return out;
}

export function startPresetSync(onRestored: (changedKeys: string[]) => void) {
  let stopped = false, last = '';
  const missing = (e: unknown) => /not found|404/i.test(String((e as Error)?.message || e));
  const push = async () => {
    if (stopped) return;
    try {
      const presets = collectPresets(localStorage), h = presetHash(presets);
      if (h === last) return;
      await request('/api/ui-presets', { presets }, 'PUT');
      last = h;
    } catch (e) { if (missing(e)) stopped = true; }
  };
  void (async () => {
    try {
      const { presets } = await request<{ presets: Record<string, string> }>('/api/ui-presets');
      const add = missingLocally(presets, localStorage);
      for (const [k, v] of Object.entries(add)) localStorage.setItem(k, v);
      localStorage.setItem(RESTORED, new Date().toISOString());
      if (Object.keys(add).length) onRestored(Object.keys(add));
      last = presetHash(collectPresets(localStorage));
    } catch (e) { if (missing(e)) stopped = true; }
  })();
  const hide = () => { if (document.visibilityState === 'hidden') void push(); };
  document.addEventListener('visibilitychange', hide);
  window.addEventListener('pagehide', push);
  const timer = window.setInterval(push, 60000);
  return () => { stopped = true; clearInterval(timer); document.removeEventListener('visibilitychange', hide); window.removeEventListener('pagehide', push); };
}
