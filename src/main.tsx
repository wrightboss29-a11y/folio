import React, { lazy, Suspense, useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import App from './App';
import './style.css';
import './ui-simplify.css';
import './dark-mode.css';
import './mobile-topbar.css';
import './theme-polish.css';
import './text-wrap.css';
import './alerts-polish.css';
import './print.css';
import './settings-reports-polish.css';
import { base, isLocalMonitorAddress, native, setLocalMonitorAddress } from './api';
import { startPresetSync } from './presetSync';
import { PanelBoundary } from './PanelBoundary';
import PlatformLayer from './b5-platform-layer';
const MarketScreen = lazy(() => import('./MarketScreen'));
// Dark is the default; the choice is remembered. Storage can be blocked (private mode), so never throw.
const readTheme = () => { try { return localStorage.getItem('folio-theme') === 'light' ? 'light' : 'dark'; } catch { return 'dark'; } };
const applyTheme = (theme: string) => {
    document.documentElement.dataset.theme = theme;
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content', theme === 'light' ? '#f6f7f3' : '#101c17');
};
applyTheme(readTheme());
// Printing always uses the light theme (white paper, dark ink), then restores the screen theme.
let themeBeforePrint: string | null = null;
const printLight = () => { if (themeBeforePrint === null) { themeBeforePrint = document.documentElement.dataset.theme || 'dark'; applyTheme('light'); } };
const printDone = () => { if (themeBeforePrint !== null) { applyTheme(themeBeforePrint); themeBeforePrint = null; } };
window.addEventListener('beforeprint', printLight);
window.addEventListener('afterprint', printDone);
window.matchMedia?.('print').addEventListener?.('change', e => (e.matches ? printLight() : printDone()));
const isMarketScreen = new URLSearchParams(location.search).get('view') === 'screen';
if (isMarketScreen) document.documentElement.dataset.screen = 'true';
const desktopLocal = native && isLocalMonitorAddress(base) && !isMarketScreen;
// The Tauri bridge is loaded only inside the desktop app, so browsers never download it.
const startup = desktopLocal ? import('@tauri-apps/api/core').then(({ invoke }) => invoke<string>('start_local_monitor'))
    .then(address => { setLocalMonitorAddress(address); return ''; })
    .catch(error => String(error || 'Could not start the local Folio monitor.')) : null;

// A tab left open across an update asks for chunk files that no longer exist: reload once to get the new build.
// A second failure within a minute is left to the view's error boundary instead of reloading in a loop.
window.addEventListener('vite:preloadError', event => {
    try {
        if (Date.now() - (Number(sessionStorage.getItem('folio-chunk-reload')) || 0) < 60000) return;
        sessionStorage.setItem('folio-chunk-reload', String(Date.now()));
    } catch { return; }
    event.preventDefault();
    location.reload();
});
function FolioRoot() {
    const [restored, setRestored] = useState(false);
    useEffect(() => startPresetSync(() => setRestored(true)), []);
    const [theme, setTheme] = useState(document.documentElement.dataset.theme);
    const [startupMessage, setStartupMessage] = useState<string | null>(startup ? null : '');
    useEffect(() => { void startup?.then(setStartupMessage); }, []);
    // Another window changed the theme: follow it.
    useEffect(() => {
        const follow = (e: StorageEvent) => { if (e.key === 'folio-theme') { const next = readTheme(); applyTheme(next); setTheme(next); } };
        window.addEventListener('storage', follow);
        return () => window.removeEventListener('storage', follow);
    }, []);
    if (startupMessage === null) return <main className="loading-screen" role="status">Starting Folio’s local monitor…</main>;
    if (isMarketScreen) return <><PanelBoundary label="Market screen"><Suspense fallback={<main role="status">Loading market screen…</main>}><MarketScreen/></Suspense></PanelBoundary><PlatformLayer/></>;
    return <>{startupMessage&&<div className="panel research-pad" role="alert"><strong>Folio could not start its local monitor.</strong> {startupMessage} <button className="button secondary" onClick={()=>location.reload()}>Retry</button></div>}<PlatformLayer/><App/>{restored&&<div className="preset-banner" role="status">Preferences restored from your saved copy — reload to apply <button className="button secondary" onClick={()=>location.reload()}>Reload</button></div>}<button type="button" className="folio-theme-switch" onClick={() => {
        const next = theme === 'dark' ? 'light' : 'dark';
        try { localStorage.setItem('folio-theme', next); } catch { /* not remembered, still applied */ }
        applyTheme(next);
        setTheme(next);
    }}>{theme === 'dark' ? 'Light mode' : 'Dark mode'}</button></>;
}
if ('serviceWorker' in navigator && !native)
    window.addEventListener('load', () => { navigator.serviceWorker.register('/sw.js').catch(() => { }); });
createRoot(document.getElementById('root')!).render(<React.StrictMode><FolioRoot /></React.StrictMode>);
if (native)
    document.addEventListener('click', e => { const link = (e.target as Element).closest('a[target="_blank"]') as HTMLAnchorElement | null; if (link && (() => { try { const target = new URL(link.href); return target.protocol === 'https:' || (target.protocol === 'http:' && ['127.0.0.1', 'localhost', '[::1]'].includes(target.hostname) && target.port === '8502'); } catch { return false; } })()) {
        e.preventDefault();
        void import('@tauri-apps/plugin-opener').then(({ openUrl }) => openUrl(link.href)).catch(() => { });
    } });
