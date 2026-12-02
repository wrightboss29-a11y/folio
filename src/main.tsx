import React, { lazy, Suspense, useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { invoke } from '@tauri-apps/api/core';
import App from './App';
import './style.css';
import './ui-simplify.css';
import './dark-mode.css';
import './mobile-topbar.css';
import { base, native } from './api';
const MarketScreen = lazy(() => import('./MarketScreen'));
const storedTheme = localStorage.getItem('folio-theme');
document.documentElement.dataset.theme = storedTheme === 'light' ? 'light' : 'dark';
const inClaude = !!(window as unknown as { __FOLIO_CLAUDE__?: boolean }).__FOLIO_CLAUDE__;
const isMarketScreen = new URLSearchParams(location.search).get('view') === 'screen' || (inClaude && location.hash === '#market-screen');
if (isMarketScreen) document.documentElement.dataset.screen = 'true';
const macLocal = native && location.protocol === 'tauri:' && base === 'http://127.0.0.1:8766' && !isMarketScreen;
const startup = macLocal ? invoke('start_mac_monitor')
    .then(() => '', error => String(error || 'Could not start the local Folio monitor.')) : null;

function FolioRoot() {
    const [theme, setTheme] = useState(document.documentElement.dataset.theme);
    const [startupMessage, setStartupMessage] = useState<string | null>(startup ? null : '');
    useEffect(() => { void startup?.then(setStartupMessage); }, []);
    if (startupMessage === null) return <main className="loading-screen" role="status">Starting Folio on this Mac…</main>;
    if (isMarketScreen) return <Suspense fallback={<main role="status">Loading market screen…</main>}><MarketScreen/></Suspense>;
    return <>{startupMessage&&<div className="panel research-pad" role="alert"><strong>Folio could not start its local monitor.</strong> {startupMessage} <button className="button secondary" onClick={()=>location.reload()}>Retry</button></div>}<App/><button type="button" className="folio-theme-switch" onClick={() => {
        const next = theme === 'dark' ? 'light' : 'dark';
        localStorage.setItem('folio-theme', next);
        document.documentElement.dataset.theme = next;
        setTheme(next);
    }}>{theme === 'dark' ? 'Light mode' : 'Dark mode'}</button></>;
}
if ('serviceWorker' in navigator && !native && !inClaude)
    window.addEventListener('load', () => { navigator.serviceWorker.register('/sw.js').catch(() => { }); });
createRoot(document.getElementById('root')!).render(<React.StrictMode><FolioRoot /></React.StrictMode>);
if (native)
    document.addEventListener('click', e => { const link = (e.target as Element).closest('a[target="_blank"]') as HTMLAnchorElement | null; if (link && (() => { try { const target = new URL(link.href); return target.protocol === 'https:' || (target.protocol === 'http:' && ['127.0.0.1', 'localhost', '[::1]'].includes(target.hostname) && target.port === '8502'); } catch { return false; } })()) {
        e.preventDefault();
        void import('@tauri-apps/plugin-opener').then(({ openUrl }) => openUrl(link.href)).catch(() => { });
    } });
