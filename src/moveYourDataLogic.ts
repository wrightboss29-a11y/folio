export type ImportResult = { dry_run: boolean; applied: Record<string, number>; skipped: { section?: string; symbol?: string; reason?: string }[]; warnings: string[] };
export const MAX_IMPORT_BYTES = 20 * 1024 * 1024;
const LABELS: Record<string, string> = { instruments: 'tickers', positions: 'holdings', rules: 'rules', feeds: 'feeds', settings: 'settings', ui_presets: 'interface presets', alert_mutes: 'muted companies' };

export function exportFileName(now = new Date()) { return `folio-export-${now.toISOString().slice(0, 10)}.json`; }

/** Checks a chosen file's text before anything is sent. Returns the parsed export or an error sentence. */
export function parseExportFile(size: number, text: string): { ok: true; data: Record<string, unknown> } | { ok: false; error: string } {
  if (size > MAX_IMPORT_BYTES) return { ok: false, error: 'That file is larger than 20 MB, so it is probably not a Folio export.' };
  let data: unknown;
  try { data = JSON.parse(text); } catch { return { ok: false, error: 'That file is not valid JSON. Choose the folio-export.json you downloaded.' }; }
  if (!data || typeof data !== 'object' || Array.isArray(data)) return { ok: false, error: 'That file is not a Folio export (expected a JSON object).' };
  return { ok: true, data: data as Record<string, unknown> };
}

export const fileImportBody = (exportData: unknown, dryRun: boolean, overwritePositions: boolean) => ({ export: exportData, dry_run: dryRun, overwrite_positions: overwritePositions });
export const databaseImportBody = (path: string, dryRun: boolean, overwritePositions: boolean) => ({ path: path.trim(), dry_run: dryRun, overwrite_positions: overwritePositions });
export const validDatabasePath = (path: string) => path.trim().length > 0 && path.length <= 1024 && !/[\0\r\n]/.test(path);

export function summariseResult(r: ImportResult): string[] {
  const lines = [r.dry_run ? 'Preview only, nothing has been changed yet.' : 'Import finished.'];
  const verb = r.dry_run ? 'would add or update' : 'added or updated';
  const parts = Object.entries(r.applied || {}).filter(([, n]) => n > 0).map(([k, n]) => `${n} ${LABELS[k] || k}`);
  lines.push(parts.length ? `Folio ${verb} ${parts.join(', ')}.` : 'There is nothing new to import.');
  const skipped = r.skipped || [];
  if (skipped.length) lines.push(`${skipped.length} item${skipped.length === 1 ? ' was' : 's were'} skipped.`);
  return lines;
}
export const skippedLine = (s: { section?: string; symbol?: string; reason?: string }) => [s.section, s.symbol].filter(Boolean).join(' ') + (s.reason ? `: ${s.reason}` : '');
// The service answers a refused import with `problems`; show the first few so the cause is visible.
export const importMessage = (e: unknown) => {
  const problems = ((e as { problems?: { section?: string; symbol?: string; message?: string }[] })?.problems || []).slice(0, 5);
  const lines = problems.map(p => [p.section, p.symbol].filter(Boolean).join(' ') + (p.message ? `: ${p.message}` : ''));
  return [String((e as Error)?.message || e), ...lines].join('\n');
};
export const isMissingEndpoint = (e: unknown) => /^not found$|^404\b/i.test(String((e as Error)?.message || e));
