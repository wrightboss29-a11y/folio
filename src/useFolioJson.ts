import { useEffect, useState } from 'react';
import { request } from './api';

/** Fetch a read-only JSON endpoint once; any failure becomes data=null so panels can fail soft. */
// Bump `revision` to fetch the same path again after a change; the old answer stays shown until the new one arrives.
export function useFolioJson<T>(path: string | null, revision = 0): { data: T | null; loading: boolean } {
  const [state, setState] = useState<{ path: string | null; data: T | null }>({ path: null, data: null });
  useEffect(() => {
    if (!path) return;
    let live = true;
    request<T>(path).then(data => live && setState({ path, data }), () => live && setState({ path, data: null }));
    return () => { live = false; };
  }, [path, revision]);
  return { data: state.path === path ? state.data : null, loading: !!path && state.path !== path };
}
