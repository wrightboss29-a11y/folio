import { useEffect, useState } from 'react';
import { request } from './api';

/** Fetch a read-only JSON endpoint once; any failure becomes data=null so panels can fail soft. */
export function useFolioJson<T>(path: string | null): { data: T | null; loading: boolean } {
  const [state, setState] = useState<{ path: string | null; data: T | null }>({ path: null, data: null });
  useEffect(() => {
    if (!path) return;
    let live = true;
    request<T>(path).then(data => live && setState({ path, data }), () => live && setState({ path, data: null }));
    return () => { live = false; };
  }, [path]);
  return { data: state.path === path ? state.data : null, loading: !!path && state.path !== path };
}
