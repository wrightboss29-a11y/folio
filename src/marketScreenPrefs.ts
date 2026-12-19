// Saved view and wall-display helpers for the Market screen. Storage is optional and always validated.
export const SCREEN_VIEWS = ['overview', 'movers', 'news', 'all'] as const;
export type ScreenView = typeof SCREEN_VIEWS[number];
export const VIEW_LABEL: Record<ScreenView, string> = { overview: 'Overview', movers: 'Movers', news: 'News', all: 'All panels' };
export const VIEW_KEY = 'folio-market-screen-view-v1';

/** Priority order for each preset; "all" keeps the user's own arranged layout. */
export const VIEW_PANELS: Record<Exclude<ScreenView, 'all'>, readonly string[]> = {
  overview: ['breakdown', 'winners', 'losers', 'news', 'alerts', 'events'],
  movers: ['winners', 'losers', 'active', 'hourly', 'volume', 'cap', 'heatmap'],
  news: ['news', 'alerts', 'events'],
};

/** Panels drawn across the full width in each preset; the rest sit two to a row. */
export const VIEW_FULL: Record<Exclude<ScreenView, 'all'>, readonly string[]> = { overview: ['breakdown', 'events'], movers: ['volume', 'cap', 'heatmap'], news: ['events'] };

type ReadStorage = Pick<Storage, 'getItem'>;
const browserStorage = (): ReadStorage | null => { try { return typeof localStorage === 'undefined' ? null : localStorage; } catch { return null; } };

export function readView(storage: ReadStorage | null = browserStorage()): ScreenView {
  try {
    const saved = storage?.getItem(VIEW_KEY);
    return (SCREEN_VIEWS as readonly string[]).includes(saved ?? '') ? saved as ScreenView : 'overview';
  } catch { return 'overview'; }
}

/** Keyboard 1-4 pick a view; anything else is ignored. */
export const viewForKey = (key: string): ScreenView | null => SCREEN_VIEWS[Number(key) - 1] ?? null;

export const WALL_ROTATE_MS = 20_000;
const WALL_PAGES: readonly (readonly string[])[] = [['breakdown'], ['winners', 'losers'], ['active', 'hourly'], ['volume'], ['cap'], ['news'], ['alerts', 'events'], ['heatmap']];

/** Wall display pages, each a set of panels; panels with nothing to show are skipped so the rotation never lingers on an empty page. */
export function wallPages(has: Record<string, boolean>): string[][] {
  const pages = WALL_PAGES.map(page => page.filter(id => has[id])).filter(page => page.length);
  return pages.length ? pages : [['breakdown']];
}

export const wallRequested = (search: string) => new URLSearchParams(search).get('wall') === '1';

/** Next page index, wrapping; a changed page list can never leave the index out of range. */
export const nextWallPage = (index: number, count: number, step = 1) => count > 0 ? (((index + step) % count) + count) % count : 0;
