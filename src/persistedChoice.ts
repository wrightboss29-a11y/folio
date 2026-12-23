import { useEffect, useState } from 'react';

/** Reads a saved choice; anything missing, corrupt or no longer valid gives the default. */
export function readChoice<T>(storage: Pick<Storage, 'getItem'> | undefined, key: string, valid: (value: unknown) => value is T, fallback: T): T {
  try {
    const raw = storage?.getItem(key);
    if (raw == null) return fallback;
    const value: unknown = JSON.parse(raw);
    return valid(value) ? value : fallback;
  } catch { return fallback; }
}

export const oneOf = <T extends string>(allowed: readonly T[]) => (value: unknown): value is T => typeof value === 'string' && (allowed as readonly string[]).includes(value);

/** useState that remembers its value in localStorage (remembering is optional: failures are ignored). */
export function usePersistedChoice<T>(key: string, valid: (value: unknown) => value is T, fallback: T) {
  const [value, setValue] = useState<T>(() => readChoice(typeof localStorage === 'undefined' ? undefined : localStorage, key, valid, fallback));
  useEffect(() => { try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* Remembering a choice is optional. */ } }, [key, value]);
  return [value, setValue] as const;
}
