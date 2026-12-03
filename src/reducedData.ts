// Reduced-data mode: refresh the Market screen less often. "auto" follows the browser's Save-Data hint when it has one.
export type DataMode = 'auto' | 'on' | 'off';
export const DATA_MODE_KEY = 'folio-reduced-data-v1';
export const DATA_MODES: readonly DataMode[] = ['auto', 'on', 'off'];
export const DATA_MODE_LABEL: Record<DataMode, string> = { auto: 'Automatic', on: 'Reduced', off: 'Normal' };

type ReadStorage = Pick<Storage, 'getItem'>;
const browserStorage = (): ReadStorage | null => { try { return typeof localStorage === 'undefined' ? null : localStorage; } catch { return null; } };

export function readDataMode(storage: ReadStorage | null = browserStorage()): DataMode {
  try {
    const saved = storage?.getItem(DATA_MODE_KEY) ?? '';
    return (DATA_MODES as readonly string[]).includes(saved) ? saved as DataMode : 'auto';
  } catch { return 'auto'; }
}

/** The browser's own "save data" request (Chromium only); false when it says nothing. */
export const browserSaveData = (): boolean => {
  try { return (globalThis.navigator as Navigator & { connection?: { saveData?: boolean } } | undefined)?.connection?.saveData === true; } catch { return false; }
};

export const reducedDataActive = (mode: DataMode, saveData: boolean): boolean => mode === 'on' || (mode === 'auto' && saveData);

export const nextDataMode = (mode: DataMode): DataMode => DATA_MODES[(DATA_MODES.indexOf(mode) + 1) % DATA_MODES.length];

/** Refresh interval in milliseconds: three times longer in reduced-data mode. */
export const refreshEvery = (baseMs: number, reduced: boolean): number => reduced ? baseMs * 3 : baseMs;
