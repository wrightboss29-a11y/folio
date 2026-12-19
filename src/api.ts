import { withNotificationTimeout } from './notificationTimeout.ts';
import type { MarketQuote } from './types';
export const native = location.protocol === 'tauri:' || location.hostname === 'tauri.localhost';
// Browser storage can be blocked (private windows, strict site settings). Reading or writing it
// must never stop Folio from opening, so every access goes through this guard.
function stored(area: 'localStorage' | 'sessionStorage', key: string, value?: string | null): string {
    try {
        const box = globalThis[area];
        if (value === undefined) return box.getItem(key) || '';
        if (value === null) box.removeItem(key); else box.setItem(key, value);
    } catch { /* blocked: settings are not remembered */ }
    return '';
}
export const storageBlocked = (() => { try { localStorage.setItem('folio-storage-check', '1'); localStorage.removeItem('folio-storage-check'); return false; } catch { return true; } })();
const savedServer = stored('localStorage', 'folio-server');
const savedLocalMonitor = stored('localStorage', 'folio-local-monitor');
const oldLocalDefault = savedServer === 'http://127.0.0.1:8765' || savedServer === 'http://localhost:8765';
if (oldLocalDefault) stored('localStorage', 'folio-server', null);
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
    stored('localStorage', 'folio-local-monitor', base);
    forgetResponses();
}
let token = stored('sessionStorage', 'folio-session');
export function setServer(value: string) {
    const url = new URL(value || location.origin);
    if (url.protocol !== 'https:' && !(url.protocol === 'http:' && ['localhost', '127.0.0.1', '[::1]'].includes(url.hostname)))
        throw Error('Use HTTPS for a remote monitor, or HTTP on localhost.');
    if (url.username || url.password || url.search || url.hash || url.pathname !== '/')
        throw Error('Enter just the server address, without a path or credentials.');
    base = url.origin;
    stored('localStorage', 'folio-server', base);
    token = '';
    stored('sessionStorage', 'folio-session', null);
    forgetResponses();
}
export const REQUEST_TIMEOUT_MS = 25000;
// Waits before retrying a GET that could not reach the monitor (tests shorten these).
export const RETRY_DELAYS_MS = [400, 1200];
type Reply = { status: number; ok: boolean; text: string };
export type ApiActivity = { phase: 'start' | 'end'; id: number; method: string; path: string; status?: number; error?: string; ms?: number; serverDate?: number };
const activityListeners = new Set<(activity: ApiActivity) => void>();
// Lets app-wide notices (offline, slow service, clock check) watch requests without wrapping every caller.
export function onApiActivity(listener: (activity: ApiActivity) => void) { activityListeners.add(listener); return () => { activityListeners.delete(listener); }; }
const emit = (activity: ApiActivity) => activityListeners.forEach(listener => { try { listener(activity); } catch { /* a notice must never break a request */ } });
let activityCount = 0;
const inflight = new Map<string, Promise<Reply>>();
const etags = new Map<string, { etag: string; text: string }>();
function forgetResponses() { inflight.clear(); etags.clear(); }
// The monitor only allows If-None-Match from its own origin (CORS preflight lists Content-Type and Authorization).
const sameOrigin = () => !base || base === globalThis.location?.origin;
export function failureMessage(error: unknown): string {
    const name = (error as { name?: string } | null)?.name;
    if (name === 'TimeoutError' || name === 'AbortError') return `The monitor did not answer within ${REQUEST_TIMEOUT_MS / 1000} seconds.`;
    if (error instanceof TypeError) return 'Folio cannot reach its monitor. Check that it is running, then try again.';
    return error instanceof Error && error.message ? error.message : 'The monitor is unavailable';
}
function parseReply<T>(reply: Reply): T {
    let data: { error?: unknown; problems?: unknown } | null | undefined;
    try { data = reply.text ? JSON.parse(reply.text) : null; } catch { data = undefined; }
    if (!reply.ok)
        throw Object.assign(new Error(typeof data?.error === 'string' && data.error ? data.error : `The monitor is unavailable (HTTP ${reply.status})`), { problems: data?.problems, status: reply.status });
    if (data === undefined) throw Object.assign(new Error('The monitor sent a reply Folio could not read.'), { status: reply.status });
    return data as T;
}
async function send(path: string, method: string, body?: unknown): Promise<Reply> {
    const key = base + path + '\n' + token;
    const cached = method === 'GET' && sameOrigin() ? etags.get(key) : undefined;
    const id = ++activityCount, started = Date.now();
    emit({ phase: 'start', id, method, path });
    try {
        const response = await fetch(base + path, { method, credentials: 'include', headers: { ...(body === undefined ? {} : { 'Content-Type': 'application/json' }), ...(token ? { Authorization: 'Bearer ' + token } : {}), ...(cached ? { 'If-None-Match': cached.etag } : {}) }, body: body === undefined ? undefined : JSON.stringify(body), signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS) });
        const reply = response.status === 304 && cached ? { status: 200, ok: true, text: cached.text } : { status: response.status, ok: response.ok, text: await response.text() };
        const etag = response.headers.get('ETag');
        if (method === 'GET' && response.status === 200 && etag && sameOrigin()) {
            etags.delete(key);
            etags.set(key, { etag, text: reply.text });
            if (etags.size > 40) etags.delete(etags.keys().next().value!);
        }
        const serverDate = Date.parse(response.headers.get('Date') || '');
        emit({ phase: 'end', id, method, path, status: response.status, ms: Date.now() - started, serverDate: Number.isNaN(serverDate) ? undefined : serverDate });
        return reply;
    } catch (error) {
        const message = failureMessage(error);
        emit({ phase: 'end', id, method, path, error: message, ms: Date.now() - started });
        throw Object.assign(new Error(message), { cause: error, network: error instanceof TypeError });
    }
}
// Only GETs are retried: they change nothing, so a second try is safe. 502/504 come from a proxy in front of a restarting monitor.
async function getWithRetry(path: string): Promise<Reply> {
    for (let attempt = 0; ; attempt++) {
        try {
            const reply = await send(path, 'GET');
            if ((reply.status === 502 || reply.status === 504) && attempt < RETRY_DELAYS_MS.length) { await new Promise(r => setTimeout(r, RETRY_DELAYS_MS[attempt])); continue; }
            return reply;
        } catch (error) {
            if (!(error as { network?: boolean }).network || attempt >= RETRY_DELAYS_MS.length) throw error;
            await new Promise(r => setTimeout(r, RETRY_DELAYS_MS[attempt]));
        }
    }
}
export async function request<T = unknown>(path: string, body?: unknown, method?: string): Promise<T> {
    const verb = method || (body === undefined ? 'GET' : 'POST');
    if (verb !== 'GET') {
        // A change makes any GET already on its way stale: later readers must ask again.
        inflight.clear();
        try { return parseReply<T>(await send(path, verb, body)); } finally { inflight.clear(); }
    }
    // Several panels often ask for the same address at once: share one request, parse a fresh copy for each.
    const key = base + path + '\n' + token;
    let pending = inflight.get(key);
    if (!pending) {
        const started: Promise<Reply> = getWithRetry(path).finally(() => { if (inflight.get(key) === started) inflight.delete(key); });
        inflight.set(key, pending = started);
    }
    return parseReply<T>(await pending);
}
export async function requestBlob(path: string): Promise<Blob> {
    let response: Response;
    try { response = await fetch(base + path, { credentials: 'include', headers: token ? { Authorization: 'Bearer ' + token } : {}, signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS) }); }
    catch (error) { throw Object.assign(new Error(failureMessage(error)), { cause: error }); }
    if (!response.ok) parseReply({ status: response.status, ok: false, text: await response.text().catch(() => '') });
    return response.blob();
}
export async function login(key?: string) { const d = await request<{
    token: string;
}>(key ? '/api/login' : '/api/local-session', key ? { key } : {}); token = d.token; stored('sessionStorage', 'folio-session', token); forgetResponses(); }
export async function logout() { await request('/api/logout', {}); token = ''; stored('sessionStorage', 'folio-session', null); forgetResponses(); }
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
