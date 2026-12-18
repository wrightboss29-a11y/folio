// Chart display choices remembered on this device: range, candles or line, moving averages, volume and log scale.
export type ChartRange = '1D' | 5 | 21 | 63 | 126 | 252 | 9999;
export type ChartKind = 'line' | 'candles';
export type ChartPrefs = { range: ChartRange; chartType: ChartKind; sma20: boolean; sma50: boolean; sma200: boolean; volume: boolean; log: boolean };

export const CHART_PREFS_KEY = 'folio-chart-prefs-v1';
export const CHART_RANGES: readonly ChartRange[] = ['1D', 5, 21, 63, 126, 252, 9999];
export const DEFAULT_CHART_PREFS: ChartPrefs = { range: 63, chartType: 'candles', sma20: true, sma50: true, sma200: false, volume: true, log: false };

type ReadStorage = Pick<Storage, 'getItem'>;
type WriteStorage = Pick<Storage, 'setItem'>;
const browserStorage = (): Storage | null => { try { return typeof localStorage === 'undefined' ? null : localStorage; } catch { return null; } };

/** Each field is checked on its own, so one bad value never discards the rest. */
export function cleanChartPrefs(value: unknown): ChartPrefs {
  const raw = (value && typeof value === 'object' ? value : {}) as Record<string, unknown>;
  const flag = (key: keyof ChartPrefs) => typeof raw[key] === 'boolean' ? raw[key] as boolean : DEFAULT_CHART_PREFS[key] as boolean;
  return {
    range: CHART_RANGES.includes(raw.range as ChartRange) ? raw.range as ChartRange : DEFAULT_CHART_PREFS.range,
    chartType: raw.chartType === 'line' || raw.chartType === 'candles' ? raw.chartType : DEFAULT_CHART_PREFS.chartType,
    sma20: flag('sma20'), sma50: flag('sma50'), sma200: flag('sma200'), volume: flag('volume'), log: flag('log'),
  };
}

export function readChartPrefs(storage: ReadStorage | null = browserStorage()): ChartPrefs {
  try { return cleanChartPrefs(JSON.parse(storage?.getItem(CHART_PREFS_KEY) || 'null')); } catch { return { ...DEFAULT_CHART_PREFS }; }
}

/** Returns false when storage is unavailable; the choices then last for this view only. */
export function saveChartPrefs(prefs: ChartPrefs, storage: WriteStorage | null = browserStorage()): boolean {
  try { if (!storage) return false; storage.setItem(CHART_PREFS_KEY, JSON.stringify(prefs)); return true; } catch { return false; }
}

const ZOOM_ORDER: readonly ChartRange[] = [5, 21, 63, 126, 252, 9999];
/** Next shorter ('in') or longer ('out') daily range for keyboard zoom; 1D zooms out to 5 sessions. Stays put at either end. */
export function zoomRange(range: ChartRange, direction: 'in' | 'out'): ChartRange {
  if (range === '1D') return direction === 'out' ? 5 : '1D';
  const at = ZOOM_ORDER.indexOf(range);
  return ZOOM_ORDER[Math.max(0, Math.min(ZOOM_ORDER.length - 1, at + (direction === 'in' ? -1 : 1)))];
}
