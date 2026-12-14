// App-wide notices mounted once from main.tsx: offline / unreachable monitor, slow requests, update available,
// clock check, blocked storage, page-error log with copyable support details, and section history (Back/Forward,
// window title, copy link). Works only from what the browser and the monitor already report.
import { useCallback, useEffect, useRef, useState } from 'react';
import { native, onApiActivity, request, storageBlocked } from './api';
import { copyText } from './clipboard';
import { clockSkewText, entryScript, ignoredError, pathOnly, pushEntry, reasonText, supportText, viewSlug, type LogEntry } from './b5-platform-logic';
import './b5-platform.css';

type Health = { version?: string; api_revision?: number; article_reader_version?: number };
const SLOW_MS = 800;
const UPDATE_CHECK_MS = 10 * 60 * 1000;
const navButtons = () => [...document.querySelectorAll<HTMLButtonElement>('nav[aria-label="Main navigation"] button')];
const currentSection = () => document.querySelector('nav[aria-label="Main navigation"] button[aria-current="page"] span')?.textContent?.trim() || null;
const loadedEntry = () => document.querySelector<HTMLScriptElement>('script[type="module"][src]')?.getAttribute('src') ?? null;
const healthKey = (h: Health) => `${h.version}|${h.api_revision}|${h.article_reader_version}`;

// Page errors are collected from the first moment main.tsx imports this file, before React mounts.
let pageErrors: LogEntry[] = [];
const errorListeners = new Set<() => void>();
function recordPageError(text: string) {
  if (!text || ignoredError(text)) return;
  pageErrors = pushEntry(pageErrors, { at: Date.now(), text });
  errorListeners.forEach(listener => listener());
}
if (typeof window !== 'undefined') {
  window.addEventListener('error', event => recordPageError(event.message || reasonText(event.error)));
  window.addEventListener('unhandledrejection', event => recordPageError('Unhandled: ' + reasonText(event.reason)));
}
let failedRequests: LogEntry[] = [];
let clockNote: string | null = null;

export default function PlatformLayer() {
  const [online, setOnline] = useState(() => navigator.onLine !== false);
  const [unreachable, setUnreachable] = useState(false);
  const [slow, setSlow] = useState(false);
  const [update, setUpdate] = useState<string | null>(null);
  const [clock, setClock] = useState<string | null>(null);
  const [errors, setErrors] = useState(pageErrors);
  const [hidden, setHidden] = useState<Record<string, boolean>>({});
  const [panel, setPanel] = useState(false);
  const [copied, setCopied] = useState('');
  const monitorVersion = useRef('not checked');
  const dismiss = (key: string) => setHidden(h => ({ ...h, [key]: true }));

  useEffect(() => {
    const sync = () => setErrors(pageErrors);
    errorListeners.add(sync); sync();
    const on = () => setOnline(true), off = () => setOnline(false);
    window.addEventListener('online', on); window.addEventListener('offline', off);
    return () => { errorListeners.delete(sync); window.removeEventListener('online', on); window.removeEventListener('offline', off); };
  }, []);

  // Request activity: slow bar, unreachable monitor, failed-request log, clock check.
  useEffect(() => {
    const started = new Map<number, number>();
    let misses = 0;
    const tick = window.setInterval(() => { const now = Date.now(); setSlow([...started.values()].some(at => now - at > SLOW_MS)); }, 250);
    const off = onApiActivity(a => {
      if (a.phase === 'start') { started.set(a.id, Date.now()); return; }
      started.delete(a.id);
      if (a.error) {
        failedRequests = pushEntry(failedRequests, { at: Date.now(), text: `${a.method} ${pathOnly(a.path)}: ${a.error}` });
        if (/cannot reach/.test(a.error) && ++misses >= 2) setUnreachable(true);
        return;
      }
      misses = 0; setUnreachable(false);
      if (a.status && a.status >= 500) failedRequests = pushEntry(failedRequests, { at: Date.now(), text: `${a.method} ${pathOnly(a.path)}: HTTP ${a.status}` });
      if (a.serverDate) { clockNote = clockSkewText(Date.now() - a.serverDate); setClock(clockNote); }
    });
    return () => { off(); window.clearInterval(tick); };
  }, []);

  // Update check: a changed monitor version, or a newer screen build on the server, means this page is out of date.
  useEffect(() => {
    let first: string | null = null, active = true;
    const entry = loadedEntry();
    const check = async () => {
      if (!active || document.visibilityState !== 'visible') return;
      try {
        const health = await request<Health>('/api/health');
        monitorVersion.current = `${health.version ?? '?'} (API revision ${health.api_revision ?? '?'})`;
        const key = healthKey(health);
        if (first === null) first = key;
        else if (key !== first && active) { setUpdate('Folio’s monitor was updated or restarted with a new version.'); return; }
      } catch { return; }
      if (native || !entry) return; // in development the entry is /src/main.tsx on both sides, so no false notice
      try {
        const html = await (await fetch(location.pathname, { cache: 'no-store' })).text();
        const latest = entryScript(html);
        if (active && latest && latest !== entry) setUpdate('A newer version of Folio’s screens is available.');
      } catch { /* offline: the offline notice covers it */ }
    };
    void check();
    const timer = window.setInterval(check, UPDATE_CHECK_MS);
    const onVisible = () => { if (document.visibilityState === 'visible') void check(); };
    document.addEventListener('visibilitychange', onVisible);
    return () => { active = false; window.clearInterval(timer); document.removeEventListener('visibilitychange', onVisible); };
  }, []);

  // Section history: each section the sidebar marks as current gets its own ?view= entry and window title,
  // so the browser's Back and Forward buttons move between sections.
  useEffect(() => {
    if (new URLSearchParams(location.search).get('view') === 'screen') return;
    const baseTitle = document.title;
    let shown: string | null = null;
    const follow = () => {
      const name = currentSection();
      if (!name || name === shown) return;
      document.title = `${name} · ${baseTitle}`;
      const url = new URL(location.href);
      const slug = viewSlug(name);
      if (url.searchParams.get('view') !== slug) {
        url.searchParams.set('view', slug);
        if (shown === null) history.replaceState(history.state, '', url); else history.pushState({ folioView: slug }, '', url);
      }
      shown = name;
    };
    const back = () => {
      const slug = new URLSearchParams(location.search).get('view');
      if (slug) navButtons().find(b => viewSlug(b.querySelector('span')?.textContent || '') === slug)?.click();
    };
    const observer = new MutationObserver(follow);
    observer.observe(document.body, { subtree: true, attributes: true, attributeFilter: ['aria-current'], childList: true });
    window.addEventListener('popstate', back);
    follow();
    return () => { observer.disconnect(); window.removeEventListener('popstate', back); document.title = baseTitle; };
  }, []);

  // Alt+Shift+D opens the support details from anywhere; Esc closes them.
  const lastFocus = useRef<Element | null>(null);
  const panelRef = useRef<HTMLElement>(null);
  const openPanel = useCallback(() => { lastFocus.current = document.activeElement; setCopied(''); setPanel(true); }, []);
  const closePanel = useCallback(() => { setPanel(false); (lastFocus.current as HTMLElement | null)?.focus?.(); }, []);
  useEffect(() => {
    const keys = (e: KeyboardEvent) => {
      if (e.altKey && e.shiftKey && e.code === 'KeyD') { e.preventDefault(); if (panel) closePanel(); else openPanel(); }
      else if (e.key === 'Escape' && panel) closePanel();
    };
    window.addEventListener('keydown', keys);
    return () => window.removeEventListener('keydown', keys);
  }, [panel, openPanel, closePanel]);
  useEffect(() => { if (panel) panelRef.current?.focus(); }, [panel]);

  const copySupport = async () => {
    const text = supportText({
      now: Date.now(), section: currentSection(), online: navigator.onLine !== false, storageBlocked, userAgent: navigator.userAgent,
      screen: `${window.innerWidth}×${window.innerHeight}`, theme: document.documentElement.dataset.theme || 'dark',
      monitor: monitorVersion.current, build: loadedEntry(), clock: clockNote, errors: pageErrors, failedRequests,
    });
    setCopied(await copyText(text) ? 'Support details copied.' : 'Copy failed. Select the text in the box below instead.');
  };
  const copyLink = async () => {
    const name = currentSection();
    const url = new URL(location.origin + location.pathname);
    if (name) url.searchParams.set('view', viewSlug(name));
    setCopied(await copyText(url.toString()) ? `Link to ${name || 'Folio'} copied.` : 'Copy failed.');
  };

  const notices: { key: string; text: string; action?: [string, () => void] }[] = [];
  if (!online) notices.push({ key: 'offline', text: 'You are offline. Prices, news and alerts will not update until the connection returns.' });
  else if (unreachable) notices.push({ key: 'unreachable', text: 'Folio cannot reach its monitor. What you see may be out of date.', action: ['Try again', () => { void request('/api/health').catch(() => {}); }] });
  if (update) notices.push({ key: 'update', text: `${update} Reload to use it.`, action: ['Reload', () => location.reload()] });
  if (clock) notices.push({ key: 'clock', text: `${clock} Market times and “updated … ago” labels may look wrong; check the computer’s date and time settings.` });
  if (storageBlocked) notices.push({ key: 'storage', text: 'This browser blocks storage for Folio, so your theme, last section and sign-in are not remembered after a reload.' });
  const visible = notices.filter(n => n.key === 'offline' || n.key === 'unreachable' || !hidden[n.key]);

  return <>
    {slow && <div className="b5p-slow-bar" title="Waiting for the monitor…" aria-hidden="true"/>}
    {visible.length > 0 && <div className="b5p-notices" role="status">{visible.map(n => <p key={n.key} className={`b5p-notice b5p-${n.key}`}>
      <span>{n.text}</span>
      {n.action && <button type="button" className="b5p-button" onClick={n.action[1]}>{n.action[0]}</button>}
      {n.key !== 'offline' && n.key !== 'unreachable' && <button type="button" className="b5p-button b5p-quiet" aria-label="Dismiss this notice" onClick={() => dismiss(n.key)}>Dismiss</button>}
    </p>)}</div>}
    {errors.length > 0 && !panel && <button type="button" className="b5p-error-chip" onClick={openPanel} title="Show page errors (Alt+Shift+D)">{errors.length === 1 ? '1 page error' : `${errors.length} page errors`}</button>}
    {panel && <section ref={panelRef} tabIndex={-1} className="b5p-panel" role="dialog" aria-modal="false" aria-labelledby="b5p-panel-title">
      <h2 id="b5p-panel-title">Support details</h2>
      <p className="b5p-muted">For reporting a problem. Holdings, keys and saved data are never included. Shortcut: Alt+Shift+D.</p>
      <h3>Page errors</h3>
      {errors.length ? <ol className="b5p-log">{errors.map(e => <li key={e.at + e.text}><time>{new Date(e.at).toLocaleTimeString()}</time> {e.text}</li>)}</ol> : <p className="b5p-muted">No page errors since Folio opened.</p>}
      <h3>Failed requests</h3>
      {failedRequests.length ? <ol className="b5p-log">{failedRequests.map(e => <li key={e.at + e.text}><time>{new Date(e.at).toLocaleTimeString()}</time> {e.text}</li>)}</ol> : <p className="b5p-muted">None since Folio opened.</p>}
      <div className="b5p-actions">
        <button type="button" className="b5p-button" onClick={copySupport}>Copy support details</button>
        <button type="button" className="b5p-button" onClick={copyLink}>Copy link to this section</button>
        {errors.length > 0 && <button type="button" className="b5p-button b5p-quiet" onClick={() => { pageErrors = []; failedRequests = []; setErrors([]); }}>Clear</button>}
        <button type="button" className="b5p-button b5p-quiet" onClick={closePanel}>Close</button>
      </div>
      {copied && <p className="b5p-muted" role="status">{copied}</p>}
    </section>}
  </>;
}
