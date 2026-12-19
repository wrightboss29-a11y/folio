import { withNotificationTimeout } from './notificationTimeout.ts';
import type { Alert, Settings } from './types';
import { invoke, isTauri } from '@tauri-apps/api/core';
import type { NotificationRuntime, NotificationTestResult } from './notificationSetupLogic.ts';
import { isPermissionGranted, requestPermission, sendNotification } from '@tauri-apps/plugin-notification';

const ENABLED_KEY = 'folio.desktop-notifications.enabled';
const CURSOR_KEY = 'folio.desktop-notifications.cursor';
const SEEN_KEY = 'folio.desktop-notifications.seen';
let nativePermissionCheckPending = false;

const SOUND_KEY = 'folio.desktop-notifications.sound';
let audioContext: AudioContext | null = null;

export function alertSoundEnabled() { return localStorage.getItem(SOUND_KEY) === 'true'; }
export function setAlertSoundEnabled(enabled: boolean) { localStorage.setItem(SOUND_KEY, String(enabled)); }
export async function playAlertSound() {
  if (!audioContext) audioContext = new AudioContext();
  await withNotificationTimeout(audioContext.resume(), 5000, 'Audio playback did not start. Check your browser and sound settings.');
  if (audioContext.state !== 'running') throw new Error('Audio playback is blocked in this window.');
  const oscillator = audioContext.createOscillator();
  const gain = audioContext.createGain();
  oscillator.type = 'sine';
  oscillator.frequency.value = 659.25;
  gain.gain.setValueAtTime(0.0001, audioContext.currentTime);
  gain.gain.exponentialRampToValueAtTime(0.12, audioContext.currentTime + 0.02);
  gain.gain.exponentialRampToValueAtTime(0.0001, audioContext.currentTime + 0.4);
  oscillator.connect(gain);
  gain.connect(audioContext.destination);
  oscillator.start();
  oscillator.stop(audioContext.currentTime + 0.4);
}


function isNativeNotificationRuntime() {
  if (typeof window === 'undefined' || !isTauri()) return false;
  return window.location.protocol === 'tauri:' || window.location.hostname === 'tauri.localhost';
}

type ClaudeNotify = (title: string, body: string) => Promise<{ ok: boolean; message?: string }>;

/** The Claude desktop-app window may not allow the Notification API; its shell (claude-desktop/folio-claude.js) offers an OS bridge instead. */
function claudeNotify(): ClaudeNotify | null {
  const fn = typeof window === 'undefined' ? undefined : (window as Window & { __FOLIO_CLAUDE_NOTIFY__?: ClaudeNotify }).__FOLIO_CLAUDE_NOTIFY__;
  return typeof fn === 'function' ? fn : null;
}

export function desktopNotificationsSupported() {
  if (typeof window === 'undefined') return false;
  if (isNativeNotificationRuntime()) {
    const bridge = (window as Window & { __TAURI_INTERNALS__?: { invoke?: unknown } }).__TAURI_INTERNALS__;
    return typeof bridge?.invoke === 'function';
  }
  if (claudeNotify()) return true;
  return typeof window.Notification === 'function';
}

export function notificationRuntime(): NotificationRuntime {
  if (!desktopNotificationsSupported()) return 'none';
  if (isNativeNotificationRuntime()) return 'tauri';
  return claudeNotify() ? 'claude' : 'browser';
}

export function desktopNotificationsEnabled() {
  return localStorage.getItem(ENABLED_KEY) === 'true';
}

export function browserNotificationPermission() {
  if (isNativeNotificationRuntime() || claudeNotify() || !desktopNotificationsSupported()) return 'unavailable';
  return Notification.permission;
}

export function setDesktopNotificationsEnabled(enabled: boolean) {
  localStorage.setItem(ENABLED_KEY, String(enabled));
}

/** Enable a newly installed view when the browser has already granted permission. */
export function enablePreviouslyGrantedNotifications() {
  if (localStorage.getItem(ENABLED_KEY) !== null || isNativeNotificationRuntime() || claudeNotify()) return;
  if (desktopNotificationsSupported() && Notification.permission === 'granted') {
    setDesktopNotificationsEnabled(true);
  }
}

function readSeen(): string[] {
  try {
    const parsed: unknown = JSON.parse(localStorage.getItem(SEEN_KEY) || '[]');
    return Array.isArray(parsed) ? parsed.filter((x): x is string => typeof x === 'string') : [];
  } catch { return []; }
}

function inQuietHours(settings: Settings, now: Date) {
  if (!settings.quiet_enabled) return false;
  try {
    const parts = new Intl.DateTimeFormat('en-US', {
      timeZone: settings.timezone, hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
    }).formatToParts(now);
    const current = Number(parts.find(p => p.type === 'hour')?.value) * 60 + Number(parts.find(p => p.type === 'minute')?.value);
    const parse = (value: string) => { const [h, m] = value.split(':').map(Number); return h * 60 + m; };
    const start = parse(settings.quiet_start), end = parse(settings.quiet_end);
    return start === end ? false : start < end ? current >= start && current < end : current >= start || current < end;
  } catch { return false; }
}

export async function enableDesktopNotifications() {
  if (isNativeNotificationRuntime()) {
    let granted = await isPermissionGranted();
    if (!granted) granted = (await requestPermission()) === 'granted';
    if (!granted) throw new Error('Notification permission was not granted. Check your computer’s notification settings.');
  } else if (claudeNotify()) {
    // No permission API here: enable only once the operating system accepted a real notification.
    const result = await claudeNotify()!('Folio notifications are on', 'New eligible company alerts will appear here while Folio is running.');
    if (!result.ok) throw new Error(result.message || 'The system did not accept the notification.');
  } else {
    if (!desktopNotificationsSupported()) throw new Error('System notifications are not available in this app window.');
    const permission = Notification.permission === 'granted' ? 'granted' : await withNotificationTimeout(Notification.requestPermission(), 20000, 'Notification permission is still waiting. Check the browser prompt or site settings, then try again.');
    if (permission !== 'granted') throw new Error('Notification permission was not granted. Check your computer’s notification settings.');
  }
  setDesktopNotificationsEnabled(true);
}

export function disableDesktopNotifications() { setDesktopNotificationsEnabled(false); }

/** Sends one test notification and reports exactly what the API confirmed. Never throws. */
export async function runNotificationTest(): Promise<NotificationTestResult> {
  const runtime = notificationRuntime();
  const hint = 'If nothing appeared, check Focus or Do Not Disturb and the notification settings listed below.';
  try {
    if (runtime === 'none') return { status: 'unsupported', message: 'This window cannot show system notifications. Open Folio in the desktop app, or in Chrome, Edge, Firefox or Safari, and try again.' };
    if (runtime === 'tauri') {
      if (!(await isPermissionGranted())) return { status: 'denied', message: 'Folio is not allowed to send notifications. Allow Folio in your computer’s notification settings, then try again.' };
      await invoke('send_test_notification');
      return { status: 'sent', message: `Folio handed a test notification to your computer. ${hint}` };
    }
    if (runtime === 'claude') {
      const result = await claudeNotify()!('Folio test notification', 'If you can read this, Folio can show notifications on this computer.');
      return result.ok ? { status: 'sent', message: `The system accepted the command to show a notification. ${hint}` } : { status: 'error', message: result.message || 'The system did not accept the notification.' };
    }
    if (Notification.permission !== 'granted') return { status: 'denied', message: Notification.permission === 'denied' ? 'The browser blocks notifications for this site. Allow them in the site settings, then reload.' : 'Notifications are not turned on yet. Press “Turn on desktop notifications” first.' };
    return await new Promise<NotificationTestResult>(resolve => {
      const note = new Notification('Folio test notification', { body: 'If you can read this, Folio can show notifications on this computer.' });
      const timer = setTimeout(() => resolve({ status: 'sent', message: `The browser accepted the notification but did not confirm it was shown. ${hint}` }), 4000);
      note.onshow = () => { clearTimeout(timer); resolve({ status: 'shown', message: 'The browser reports the notification was shown.' }); };
      note.onerror = () => { clearTimeout(timer); resolve({ status: 'error', message: 'The browser could not show the notification.' }); };
    });
  } catch (error) {
    return { status: 'error', message: `The notification could not be sent: ${error instanceof Error ? error.message : String(error)}` };
  }
}

export async function sendDesktopTest() {
  const result = await runNotificationTest();
  if (result.status !== 'shown' && result.status !== 'sent') throw new Error(result.message);
}

/**
 * Establishes a quiet first-run baseline, then emits each eligible alert at most once per device.
 * The timestamp cursor lets a previously enabled device catch up after Folio was closed.
 */
let lastTrayCount = -1;
/** The tray or menu-bar icon of the desktop app shows how many loaded alerts are unread. */
function updateTrayUnread(alerts: Alert[]) {
  if (!isNativeNotificationRuntime()) return;
  const now = Date.now();
  const count = alerts.filter(a => !a.read_at && !(a.snoozed_until && new Date(a.snoozed_until).getTime() > now)).length;
  if (count === lastTrayCount) return;
  lastTrayCount = count;
  void invoke('set_tray_unread', { count }).catch(() => { lastTrayCount = -1; });
}

const claudeRetry = new Map<string, Alert>();
export function deliverDesktopAlerts(alerts: Alert[], settings: Settings) {
  updateTrayUnread(alerts);
  if (!desktopNotificationsEnabled() || !desktopNotificationsSupported()) return;
  const claude = claudeNotify();
  if (claude && !isNativeNotificationRuntime()) {
    // The OS command runs after the alert is marked delivered, so a failed one is retried once on the next refresh, if still unread.
    const send = (alert: Alert, retried: boolean) => {
      const failed = () => { if (!retried) claudeRetry.set(alert.id, alert); };
      void claude(`${alert.symbol} · ${alert.title}`, (alert.body || 'A new Folio alert is ready to review.').slice(0, 240)).then(r => { if (!r.ok) failed(); }, failed);
    };
    for (const [id, saved] of [...claudeRetry]) {
      claudeRetry.delete(id);
      if (alerts.some(a => a.id === id && !a.read_at)) send(saved, true);
    }
    deliverEligible(alerts, settings, (alert) => send(alert, false));
    return;
  }
  if (isNativeNotificationRuntime()) {
    if (nativePermissionCheckPending) return;
    nativePermissionCheckPending = true;
    void isPermissionGranted().then(granted => {
      if (granted) deliverEligible(alerts, settings, sendNativeNotification);
    }).catch(() => { /* Keep alerts in Folio if the OS permission check fails. */ })
      .finally(() => { nativePermissionCheckPending = false; });
    return;
  }
  if (Notification.permission !== 'granted') return;
  deliverWithBrowserPermission(alerts, settings);
}

function sendNativeNotification(alert: Alert) {
  sendNotification({
    title: `${alert.symbol} · ${alert.title}`,
    body: (alert.body || 'A new Folio alert is ready to review.').slice(0, 240),
    group: 'folio-alerts',
  });
}

function deliverWithBrowserPermission(alerts: Alert[], settings: Settings) {
  deliverEligible(alerts, settings, (alert) => new Notification(`${alert.symbol} · ${alert.title}`, { body: alert.body || 'A new Folio alert is ready to review.' }));
}

function deliverEligible(alerts: Alert[], settings: Settings, notify: (alert: Alert) => void) {
  const now = new Date();
  const savedCursor = localStorage.getItem(CURSOR_KEY);
  const priorCursor = savedCursor === null || savedCursor.trim() === '' ? NaN : Number(savedCursor);
  const seen = new Set(readSeen());
  if (!Number.isFinite(priorCursor)) {
    localStorage.setItem(CURSOR_KEY, String(now.getTime()));
    localStorage.setItem(SEEN_KEY, JSON.stringify(alerts.map(a => a.id).slice(0, 500)));
    return;
  }
  const cursor = Math.min(priorCursor, now.getTime());
  const quiet = inQuietHours(settings, now);
  const delivered: string[] = [];
  let deliveryFailed = false;
  for (const alert of alerts) {
    if (seen.has(alert.id) || alert.read_at || (alert.snoozed_until && new Date(alert.snoozed_until) > now)) continue;
    const created = new Date(alert.created_at).getTime();
    if (!Number.isFinite(created) || (created <= cursor && !alert.snoozed_until)) continue;
    if (!quiet) {
      try { notify(alert); delivered.push(alert.id); }
      catch { deliveryFailed = true; /* Retry later while preserving the alert in Folio. */ }
    }
  }
  if (delivered.length && alertSoundEnabled()) void playAlertSound().catch(() => {});
  if (delivered.length) localStorage.setItem(SEEN_KEY, JSON.stringify([...seen, ...delivered].slice(-500)));
  // During quiet hours, leave the cursor untouched so eligible unread alerts can arrive afterwards.
  if (!quiet && !deliveryFailed) localStorage.setItem(CURSOR_KEY, String(now.getTime()));
}
