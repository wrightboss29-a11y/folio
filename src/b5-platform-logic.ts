// Pure helpers for the app-wide notices in b5-platform-layer.tsx (tested in tests/b5_platform_logic.test.mjs).

export type LogEntry = { at: number; text: string };

// Section name as shown in the sidebar -> the ?view= value App.tsx reads on load ('Options Lab' -> 'options-lab').
export const viewSlug = (name: string) => name.trim().toLowerCase().replace(/\s+/g, '-');

// The module script a built index.html starts from; a different one on the server means a newer build.
export function entryScript(html: string): string | null {
  return /<script[^>]*type="module"[^>]*src="([^"]+)"/.exec(html)?.[1] ?? null;
}

// Only differences above two minutes matter; the Date header itself is rounded to the second.
export function clockSkewText(localMinusServerMs: number): string | null {
  const minutes = Math.round(Math.abs(localMinusServerMs) / 60000);
  if (Math.abs(localMinusServerMs) < 120000) return null;
  const amount = minutes >= 120 ? `${Math.round(minutes / 60)} hours` : `${minutes} minutes`;
  return `This computer's clock is about ${amount} ${localMinusServerMs > 0 ? 'ahead of' : 'behind'} the monitor's.`;
}

export function reasonText(reason: unknown): string {
  if (reason instanceof Error) return reason.message || reason.name || 'Unknown error';
  if (typeof reason === 'string') return reason;
  try { return JSON.stringify(reason) ?? String(reason); } catch { return String(reason); }
}

// Browser noise that is not a Folio fault and would only alarm.
export const ignoredError = (text: string) => /ResizeObserver loop|^Script error\.?$/i.test(text);

// Keeps the newest `limit` entries, newest last; a repeat of the last entry is not added twice.
export function pushEntry(list: LogEntry[], entry: LogEntry, limit = 20): LogEntry[] {
  if (list.length && list[list.length - 1].text === entry.text) return list;
  return [...list, entry].slice(-limit);
}

// Request addresses can carry tickers or search words in the query: keep only the path.
export const pathOnly = (path: string) => path.split(/[?#]/)[0];

export type SupportInfo = {
  now: number; section: string | null; online: boolean; storageBlocked: boolean; userAgent: string;
  screen: string; theme: string; monitor: string; build: string | null; clock: string | null;
  errors: LogEntry[]; failedRequests: LogEntry[];
};

export function supportText(info: SupportInfo): string {
  const time = (at: number) => new Date(at).toISOString();
  const list = (items: LogEntry[]) => items.length ? items.map(e => `- ${time(e.at)} ${e.text}`).join('\n') : '- none';
  return [
    'Folio support details (no holdings, keys or saved data are included)',
    `Copied: ${time(info.now)}`,
    `Section: ${info.section || 'unknown'}`,
    `Monitor: ${info.monitor}`,
    `Screen build: ${info.build || 'unknown'}`,
    `Online: ${info.online ? 'yes' : 'no'} · Browser storage: ${info.storageBlocked ? 'blocked' : 'available'}`,
    `Clock: ${info.clock || 'matches the monitor (or not checked)'}`,
    `Window: ${info.screen} · Theme: ${info.theme}`,
    `Browser: ${info.userAgent}`,
    'Page errors:', list(info.errors),
    'Failed requests:', list(info.failedRequests),
  ].join('\n');
}
