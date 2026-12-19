// Matching for the actions listed in quick search ("Add a holding", "Switch theme", ...).
export type QuickActionInfo = { id: string; title: string; detail: string; keywords?: string };

export const normalizeSearch = (value: string) => value.normalize('NFD').replace(/[̀-ͯ]/g, '').toLocaleLowerCase();

/** Every word the user typed must appear in the title, detail or keywords. An empty term keeps all actions. */
export function matchActions<T extends QuickActionInfo>(actions: readonly T[], term: string): T[] {
  const words = normalizeSearch(term).split(/\s+/).filter(Boolean);
  if (!words.length) return [...actions];
  return actions.filter(action => {
    const haystack = normalizeSearch(`${action.title} ${action.detail} ${action.keywords ?? ''}`);
    return words.every(word => haystack.includes(word));
  });
}
