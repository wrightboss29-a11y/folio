export type SortDirection = 'asc' | 'desc';
export type SortState<K extends string> = { key: K; direction: SortDirection } | null;
export type SortValue = number | string | null | undefined;

// Click cycle for a column: first direction, then the opposite, then back to the default order.
export function nextSort<K extends string>(current: SortState<K>, key: K, first: SortDirection = 'desc'): SortState<K> {
  if (!current || current.key !== key) return { key, direction: first };
  if (current.direction === first) return { key, direction: first === 'desc' ? 'asc' : 'desc' };
  return null;
}

export const ariaSortFor = <K extends string>(current: SortState<K>, key: K): 'ascending' | 'descending' | 'none' =>
  current?.key !== key ? 'none' : current.direction === 'asc' ? 'ascending' : 'descending';

const missing = (v: SortValue) => v == null || v === '' || (typeof v === 'number' && !Number.isFinite(v));

// Rows with a missing value stay last in both directions, so gaps are never ranked as zero.
export function sortRows<T, K extends string>(rows: readonly T[], sort: SortState<K>, value: (row: T, key: K) => SortValue): T[] {
  if (!sort) return [...rows];
  const sign = sort.direction === 'asc' ? 1 : -1;
  return rows.map((row, index) => ({ row, index, v: value(row, sort.key) })).sort((a, b) => {
    if (missing(a.v) || missing(b.v)) return Number(missing(a.v)) - Number(missing(b.v)) || a.index - b.index;
    const order = typeof a.v === 'number' && typeof b.v === 'number' ? a.v - b.v : String(a.v).localeCompare(String(b.v), undefined, { numeric: true });
    return order * sign || a.index - b.index;
  }).map(item => item.row);
}
