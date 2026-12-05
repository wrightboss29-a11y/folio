import type { Instrument } from './types';

export type VolumeRow = { symbol: string; name: string; ratio: number | null };

const finite = (value: unknown): number | null => typeof value === 'number' && Number.isFinite(value) ? value : null;

// Missing ratios always sort last, in either direction; ties break by symbol.
export function rankVolumeRatios(instruments: Instrument[], lowestFirst = false): VolumeRow[] {
  const rows = instruments.map(item => ({ symbol: item.symbol, name: item.name, ratio: finite(item.daily_indicators?.volume_ratio) }));
  return rows.sort((a, b) => {
    if (a.ratio === null || b.ratio === null) return a.ratio === b.ratio ? a.symbol.localeCompare(b.symbol) : a.ratio === null ? 1 : -1;
    const diff = lowestFirst ? a.ratio - b.ratio : b.ratio - a.ratio;
    return diff || a.symbol.localeCompare(b.symbol);
  });
}

export const formatVolumeRatio = (ratio: number | null) => ratio === null ? '—' : `${ratio.toFixed(1)}×`;
