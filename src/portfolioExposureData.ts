import type { Instrument } from './types';

export type ExposurePosition = { symbol: string; value: number; weight: number; groups: string[] };
export type GroupExposure = { group: string; value: number; weight: number; positions: number };
export type PortfolioExposure = {
  pricedPositions: number;
  totalPositions: number;
  pricedValue: number;
  largest: ExposurePosition | null;
  topThreeWeight: number | null;
  effectivePositions: number | null;
  positions: ExposurePosition[];
  groups: GroupExposure[];
};

export function calculatePortfolioExposure(instruments: Instrument[]): PortfolioExposure {
  const held = instruments.filter(item => item.position && item.position.quantity > 0);
  const priced = held.flatMap(item => {
    const value = item.metrics?.value;
    return value != null && Number.isFinite(value) && value > 0 ? [{ symbol: item.symbol, value, groups: item.groups }] : [];
  });
  const pricedValue = priced.reduce((sum, item) => sum + item.value, 0);
  const positions = priced.map(item => ({ ...item, weight: pricedValue ? item.value / pricedValue * 100 : 0 }))
    .sort((a, b) => b.value - a.value);
  const concentration = positions.reduce((sum, item) => sum + (item.weight / 100) ** 2, 0);
  const groups = new Map<string, { value: number; positions: number }>();
  for (const item of positions) for (const group of item.groups) {
    const current = groups.get(group) || { value: 0, positions: 0 };
    current.value += item.value;
    current.positions += 1;
    groups.set(group, current);
  }
  return {
    pricedPositions: positions.length,
    totalPositions: held.length,
    pricedValue,
    largest: positions[0] || null,
    topThreeWeight: positions.length ? positions.slice(0, 3).reduce((sum, item) => sum + item.weight, 0) : null,
    effectivePositions: concentration > 0 ? 1 / concentration : null,
    positions,
    groups: [...groups.entries()].map(([group, exposure]) => ({ group, ...exposure, weight: pricedValue ? exposure.value / pricedValue * 100 : 0 }))
      .sort((a, b) => b.weight - a.weight),
  };
}
