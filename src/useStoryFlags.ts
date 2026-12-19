import { useCallback, useEffect, useRef, useState } from 'react';
import { request } from './api';
import { chunk, parseFlags, withFlag, type StoryFlag } from './storyList';

export type StoryFlagsState = {
  /** 'unavailable' when the monitor does not offer the endpoints or the request failed; marks are then hidden, never faked. */
  status: 'loading' | 'ready' | 'unavailable';
  flags: Map<string, StoryFlag>;
  available: boolean;
  error: string;
  set: (id: string, patch: Partial<StoryFlag>) => void;
  markRead: (ids: string[]) => Promise<number>;
};

/** Server-side read/saved marks for stories. Changes apply at once and are rolled back if the service refuses them. */
export function useStoryFlags(): StoryFlagsState {
  const [status, setStatus] = useState<StoryFlagsState['status']>('loading');
  const [flags, setFlags] = useState<Map<string, StoryFlag>>(new Map());
  const [error, setError] = useState('');
  const live = useRef(flags);
  live.current = flags;
  useEffect(() => {
    let current = true;
    request<unknown>('/api/stories/flags').then(data => { if (current) { setFlags(parseFlags(data)); setStatus('ready'); } })
      .catch(() => { if (current) setStatus('unavailable'); });
    return () => { current = false; };
  }, []);
  const set = useCallback((id: string, patch: Partial<StoryFlag>) => {
    const before = live.current.get(id);
    setFlags(current => withFlag(current, id, patch)); setError('');
    request('/api/stories/flag', { story_id: id, ...patch }).catch(reason => {
      setFlags(current => before ? withFlag(withFlag(current, id, { read: false, saved: false }), id, before) : withFlag(current, id, { read: false, saved: false }));
      setError(reason instanceof Error ? reason.message : 'The monitor did not save that change.');
    });
  }, []);
  const markRead = useCallback(async (ids: string[]) => {
    const unique = [...new Set(ids)]; let done = 0; setError('');
    for (const part of chunk(unique)) {
      try { await request('/api/stories/flags/read-many', { story_ids: part }); done += part.length; setFlags(current => part.reduce((map, id) => withFlag(map, id, { read: true }), current)); }
      catch (reason) { setError(reason instanceof Error ? reason.message : 'The monitor did not save that change.'); break; }
    }
    return done;
  }, []);
  return { status, flags, available: status === 'ready', error, set, markRead };
}
