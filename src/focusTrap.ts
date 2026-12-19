/** Tab-trap helpers for dialogs. Pure, so they can be tested with plain objects. */
export const FOCUSABLE = 'button,input:not([type="hidden"]),select,textarea,a[href]';

type Focusable = { hasAttribute(name: string): boolean; tabIndex: number; closest(selector: string): unknown };

/** Only elements a keyboard user can actually reach: enabled, tabIndex >= 0, not inside a `hidden` panel. */
export function reachable<T extends Focusable>(items: T[]): T[] {
  return items.filter(x => !x.hasAttribute('disabled') && x.tabIndex >= 0 && !x.closest('[hidden]'));
}

/** Element to focus instead of the browser default, or null to let Tab move normally. */
export function wrapTarget<T>(items: T[], active: unknown, shift: boolean): T | null {
  if (!items.length) return null;
  if (shift && active === items[0]) return items[items.length - 1];
  if (!shift && active === items[items.length - 1]) return items[0];
  return null;
}
