/*
 * Squarify layout adapted from d3-hierarchy's treemap implementation:
 * https://github.com/d3/d3-hierarchy/blob/main/src/treemap/squarify.js
 * Copyright 2010–2026 Mike Bostock. Distributed under the ISC license.
 * See THIRD-PARTY-NOTICES.md. This is a small local adaptation; no package is added.
 */

export type TreemapValue = { symbol: string; value: number };
export type TreemapRect = { symbol: string; x: number; y: number; width: number; height: number };

const PHI = (1 + Math.sqrt(5)) / 2;

/** Lay out positive values in a 1000 × 560 canvas with D3's golden-ratio squarify rule. */
export function squarifyMarketCaps(items: TreemapValue[], width = 1000, height = 560): TreemapRect[] {
  const nodes = items
    .filter(item => Number.isFinite(item.value) && item.value > 0)
    .slice()
    .sort((a, b) => b.value - a.value || a.symbol.localeCompare(b.symbol));
  if (!nodes.length || !Number.isFinite(width) || !Number.isFinite(height) || width <= 0 || height <= 0) return [];

  const total = nodes.reduce((sum, item) => sum + item.value, 0);
  if (!Number.isFinite(total) || total <= 0) return [];

  const rects: TreemapRect[] = [];
  let x0 = 0, y0 = 0, x1 = width, y1 = height, remaining = total, index = 0;
  while (index < nodes.length && remaining > 0) {
    const dx = x1 - x0, dy = y1 - y0;
    if (dx <= 0 || dy <= 0) break;
    let end = index + 1;
    let sum = nodes[index].value;
    let min = sum, max = sum;
    const alpha = Math.max(dy / dx, dx / dy) / (remaining * PHI);
    let beta = sum * sum * alpha;
    let best = Math.max(max / beta, beta / min);
    for (; end < nodes.length; end++) {
      const value = nodes[end].value;
      const nextSum = sum + value;
      const nextMin = Math.min(min, value);
      const nextMax = Math.max(max, value);
      const nextBeta = nextSum * nextSum * alpha;
      const nextBest = Math.max(nextMax / nextBeta, nextBeta / nextMin);
      if (nextBest > best) break;
      sum = nextSum; min = nextMin; max = nextMax; beta = nextBeta; best = nextBest;
    }

    const row = nodes.slice(index, end);
    const rowValue = row.reduce((value, item) => value + item.value, 0);
    if (dx < dy) {
      const rowHeight = dy * rowValue / remaining;
      let x = x0;
      for (const item of row) {
        const itemWidth = dx * item.value / rowValue;
        rects.push({ symbol: item.symbol, x, y: y0, width: itemWidth, height: rowHeight });
        x += itemWidth;
      }
      y0 += rowHeight;
    } else {
      const rowWidth = dx * rowValue / remaining;
      let y = y0;
      for (const item of row) {
        const itemHeight = dy * item.value / rowValue;
        rects.push({ symbol: item.symbol, x: x0, y, width: rowWidth, height: itemHeight });
        y += itemHeight;
      }
      x0 += rowWidth;
    }
    remaining -= rowValue;
    index = end;
  }

  return rects;
}
