// Overview "Your watchlist" panel: tabs and order come from the user's own groups and pins, never from seed names.
export const ALL_GROUPS = 'All groups';

/** "All companies" plus the first few of the user's groups; the active group is kept visible even if it is further down the list. */
export function overviewTabs(groups: string[], active: string, max = 4): { value: string; label: string }[] {
  const shown = groups.slice(0, max);
  if (active !== ALL_GROUPS && groups.includes(active) && !shown.includes(active)) shown.push(active);
  return [{ value: ALL_GROUPS, label: 'All companies' }, ...shown.map(value => ({ value, label: value.split(' · ').pop() || value }))];
}

/** Held positions first, then pinned companies in pin order, then everything else in the order given. */
export function overviewOrder<T extends { symbol: string; position?: unknown }>(items: T[], pinned: string[]): T[] {
  const rank = (i: T) => i.position ? -1000 : pinned.includes(i.symbol) ? pinned.indexOf(i.symbol) : 1000;
  return items.map((item, n) => ({ item, n })).sort((a, b) => rank(a.item) - rank(b.item) || a.n - b.n).map(x => x.item);
}
