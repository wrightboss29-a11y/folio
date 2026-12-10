import type { KeyboardEvent } from 'react';

/** Index of the tab that an arrow/Home/End key moves to, or null for other keys. Wraps at both ends. */
export function nextTabIndex(key: string, current: number, count: number): number | null {
  if (count < 1 || current < 0) return null;
  if (key === 'ArrowRight' || key === 'ArrowDown') return (current + 1) % count;
  if (key === 'ArrowLeft' || key === 'ArrowUp') return (current - 1 + count) % count;
  if (key === 'Home') return 0;
  if (key === 'End') return count - 1;
  return null;
}

/** onKeyDown for a role="tablist": arrow keys, Home and End move to and select another tab (WAI-ARIA tabs pattern). */
export function tablistKeys(event: KeyboardEvent<HTMLElement>) {
  const tabs = [...event.currentTarget.querySelectorAll<HTMLElement>('[role="tab"]')];
  const next = nextTabIndex(event.key, tabs.indexOf(event.target as HTMLElement), tabs.length);
  if (next === null) return;
  event.preventDefault();
  tabs[next].focus();
  tabs[next].click();
}
