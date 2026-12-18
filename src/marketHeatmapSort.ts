// Heatmap tile order. Tiles without a current reading always go last, in either direction; ties break by ticker so the order never jumps between refreshes.
type Tile = { item: { symbol: string }; date: string; value: number | null };

export function sortHeatmapRows<T extends Tile>(rows: T[], sort: 'ticker' | 'largest' | 'smallest', latest: string): T[] {
  return rows.slice().sort((a, b) => {
    const bySymbol = a.item.symbol.localeCompare(b.item.symbol);
    if (sort === 'ticker') return bySymbol;
    const av = a.date === latest ? a.value : null, bv = b.date === latest ? b.value : null;
    if (av == null || bv == null) return av == null && bv == null ? bySymbol : av == null ? 1 : -1;
    return (sort === 'largest' ? Math.abs(bv) - Math.abs(av) : Math.abs(av) - Math.abs(bv)) || bySymbol;
  });
}
