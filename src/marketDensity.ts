// Market screen density: "comfortable" is the normal spacing, "compact" fits more rows on a screen.
export type Density = 'comfortable' | 'compact';
export const DENSITY_KEY = 'folio-market-density-v1';
export const DENSITY_LABEL: Record<Density, string> = { comfortable: 'Comfortable', compact: 'Compact' };

type ReadStorage = Pick<Storage, 'getItem'>;
const browserStorage = (): ReadStorage | null => { try { return typeof localStorage === 'undefined' ? null : localStorage; } catch { return null; } };

export function readDensity(storage: ReadStorage | null = browserStorage()): Density {
  try { return storage?.getItem(DENSITY_KEY) === 'compact' ? 'compact' : 'comfortable'; } catch { return 'comfortable'; }
}

export const otherDensity = (density: Density): Density => density === 'compact' ? 'comfortable' : 'compact';
