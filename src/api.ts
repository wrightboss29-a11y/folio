import { withNotificationTimeout } from './notificationTimeout.ts';
import type { MarketQuote } from './types';
export const native = location.protocol === 'tauri:' || location.hostname === 'tauri.localhost';
const savedServer = localStorage.getItem('folio-server') || '';
const savedLocalMonitor = localStorage.getItem('folio-local-monitor') || '';
const oldLocalDefault = savedServer === 'http://127.0.0.1:8765' || savedServer === 'http://localhost:8765';
if (oldLocalDefault) localStorage.removeItem('folio-server');
const localMonitorPorts = ['8766', '8767', '8768', '18766'];
export function isLocalMonitorAddress(value: string) {
    try {
        const url = new URL(value);
        return url.protocol === 'http:' && ['127.0.0.1', 'localhost', '[::1]'].includes(url.hostname) && localMonitorPorts.includes(url.port) && url.pathname === '/' && !url.search && !url.hash;
    } catch { return false; }
}
export let base = (oldLocalDefault ? '' : savedServer) || (native && isLocalMonitorAddress(savedLocalMonitor) ? savedLocalMonitor : native ? 'http://127.0.0.1:8766' : '');
export function setLocalMonitorAddress(value: string) {
    if (!isLocalMonitorAddress(value)) throw Error('Folio returned an invalid local monitor address.');
    base = new URL(value).origin;
    localStorage.setItem('folio-local-monitor', base);
}
let token = sessionStorage.getItem('folio-session') || '';
export function setServer(value: string) {
    const url = new URL(value || location.origin);
    if (url.protocol !== 'https:' && !(url.protocol === 'http:' && ['localhost', '127.0.0.1', '[::1]'].includes(url.hostname)))
        throw Error('Use HTTPS for a remote monitor, or HTTP on localhost.');
    if (url.username || url.password || url.search || url.hash || url.pathname !== '/')
        throw Error('Enter just the server address, without a path or credentials.');
    base = url.origin;
    localStorage.setItem('folio-server', base);
    token = '';
    sessionStorage.removeItem('folio-session');
}
export async function request<T = unknown>(path: string, body?: unknown, method?: string): Promise<T> {
    const response = await fetch(base + path, { method: method || (body === undefined ? 'GET' : 'POST'), credentials: 'include', headers: { ...(body === undefined ? {} : { 'Content-Type': 'application/json' }), ...(token ? { Authorization: 'Bearer ' + token } : {}) }, body: body === undefined ? undefined : JSON.stringify(body), signal: AbortSignal.timeout(25000) });
    const data = await response.json();
    if (!response.ok)
        throw Object.assign(new Error(data.error || 'The monitor is unavailable'), { problems: data.problems });
    return data;
}
export async function requestBlob(path: string): Promise<Blob> {
    const response = await fetch(base + path, { credentials: 'include', headers: token ? { Authorization: 'Bearer ' + token } : {}, signal: AbortSignal.timeout(25000) });
    if (!response.ok)
        throw new Error('The monitor is unavailable');
    return response.blob();
}
export async function login(key?: string) { const d = await request<{
    token: string;
}>(key ? '/api/login' : '/api/local-session', key ? { key } : {}); token = d.token; sessionStorage.setItem('folio-session', token); }
export async function logout() { await request('/api/logout', {}); token = ''; sessionStorage.removeItem('folio-session'); }
export async function streamLiveQuotes(onQuotes: (quotes: Record<string, MarketQuote>) => void, signal: AbortSignal, onConnected: () => void) {
    const response = await fetch(base + '/api/live-updates', {
        method: 'GET',
        credentials: 'include',
        cache: 'no-store',
        headers: { Accept: 'text/event-stream', ...(token ? { Authorization: 'Bearer ' + token } : {}) },
        signal,
    });
    if (!response.ok) {
        let message = 'Live price updates are unavailable';
        try {
            const body = await response.json() as { error?: string };
            if (typeof body.error === 'string') message = body.error;
        } catch { /* Keep the standard connection message for non-JSON errors. */ }
        throw new Error(message);
    }
    if (!response.headers.get('content-type')?.toLowerCase().startsWith('text/event-stream'))
        throw new Error('The monitor did not open a live price stream');
    if (!response.body) throw new Error('The browser cannot read live price updates');
    onConnected();
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    let event = 'message';
    let data: string[] = [];
    const dispatch = () => {
        if (event === 'quotes' && data.length) {
            try {
                const payload = JSON.parse(data.join('\n')) as { quotes?: unknown };
                if (payload.quotes && typeof payload.quotes === 'object' && !Array.isArray(payload.quotes))
                    onQuotes(payload.quotes as Record<string, MarketQuote>);
            } catch { /* Ignore one malformed event and keep the stream alive. */ }
        }
        event = 'message';
        data = [];
    };
    const consumeLine = (line: string) => {
        if (line === '') { dispatch(); return; }
        if (line.startsWith(':')) return;
        const separator = line.indexOf(':');
        const field = separator < 0 ? line : line.slice(0, separator);
        let value = separator < 0 ? '' : line.slice(separator + 1);
        if (value.startsWith(' ')) value = value.slice(1);
        if (field === 'event') event = value;
        else if (field === 'data') data.push(value);
    };
    try {
        while (!signal.aborted) {
            const { done, value } = await reader.read();
            if (done) break;
            buffer += decoder.decode(value, { stream: true });
            if (buffer.length > 1_000_000) throw new Error('The live price event exceeded the size limit');
            let newline = buffer.indexOf('\n');
            while (newline >= 0) {
                consumeLine(buffer.slice(0, newline).replace(/\r$/, ''));
                buffer = buffer.slice(newline + 1);
                newline = buffer.indexOf('\n');
            }
        }
    } finally {
        reader.releaseLock();
    }
    if (!signal.aborted) throw new Error('The live price connection ended');
}
export async function subscribePush(publicKey: string) {
    if (!('serviceWorker' in navigator) || !('PushManager' in window))
        throw Error('Use a supported browser. On iPhone, add Folio to the Home Screen and open it there.');
    if (typeof Notification === 'undefined')
        throw Error('This browser does not expose notification permission. Open Folio in a browser that supports notifications.');
    const permission = Notification.permission === 'granted' ? 'granted' : await withNotificationTimeout(Notification.requestPermission(), 20000, 'Notification permission is still waiting. Check the browser prompt or site settings, then try again.');
    if (permission !== 'granted')
        throw Error('Allow notifications in your device settings first.');
    let timeout = 0;
    const registration = await Promise.race([
        navigator.serviceWorker.ready,
        new Promise<never>((_, reject) => {
            timeout = window.setTimeout(() => reject(Error('Folio’s background service did not start. Reload Folio and try again.')), 10000);
        }),
    ]).finally(() => window.clearTimeout(timeout));
    if (!registration.pushManager)
        throw Error('This browser’s background service does not support Web Push. In-app alerts will still work.');
    const padding = '='.repeat((4 - publicKey.length % 4) % 4);
    const raw = atob((publicKey + padding).replace(/-/g, '+').replace(/_/g, '/'));
    const applicationServerKey = Uint8Array.from(raw, c => c.charCodeAt(0));
    const subscription = await withNotificationTimeout(registration.pushManager.getSubscription().then(existing => existing || registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey })), 20000, 'The browser push service did not respond. Check its notification settings and try again.');
    await request('/api/push/subscribe', { subscription: subscription.toJSON() });
}
