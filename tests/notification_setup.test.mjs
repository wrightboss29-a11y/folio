import assert from 'node:assert/strict';
import test from 'node:test';
import {
  detectPlatform, permissionView, quietHoursSummary, runtimeLabel, testResultView, troubleshooting,
} from '../src/notificationSetupLogic.ts';

test('platform and permission wording never overclaim', () => {
  assert.equal(detectPlatform('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)'), 'mac');
  assert.equal(detectPlatform('Mozilla/5.0 (Windows NT 10.0; Win64; x64)'), 'windows');
  assert.equal(detectPlatform('X11; Linux x86_64'), 'other');
  assert.match(runtimeLabel('tauri', 'windows'), /desktop app on Windows/);
  // The desktop plugin always says "granted"; the OS switch cannot be read, so the view must say so.
  const native = permissionView('tauri', 'granted', 'mac');
  assert.equal(native.state, 'unknown');
  assert.match(native.text, /does not let apps read/);
  assert.equal(permissionView('tauri', 'denied', 'mac').state, 'denied');
  assert.equal(permissionView('browser', 'denied', 'windows').canRequest, false);
  assert.equal(permissionView('browser', 'default', 'windows').canRequest, true);
  assert.equal(permissionView('browser', 'granted', 'mac').state, 'granted');
  assert.equal(permissionView('none', undefined, 'mac').state, 'unavailable');
});

test('only a confirmed show is described as shown', () => {
  assert.equal(testResultView({ status: 'shown', message: '' }).tone, 'ok');
  for (const status of ['sent']) {
    const view = testResultView({ status, message: '' });
    assert.equal(view.tone, 'warn');
    assert.doesNotMatch(view.headline, /confirmed|was shown/i);
  }
  for (const status of ['denied', 'unsupported', 'error']) assert.equal(testResultView({ status, message: '' }).tone, 'bad');
});

test('quiet hours summary and troubleshooting order', () => {
  assert.match(quietHoursSummary(null), /unknown/);
  assert.match(quietHoursSummary({ quiet_enabled: false, quiet_start: '22:00', quiet_end: '07:00', timezone: 'America/New_York' }), /off/);
  assert.match(quietHoursSummary({ quiet_enabled: true, quiet_start: '22:00', quiet_end: '07:00', timezone: 'America/New_York' }), /22:00 to 07:00 \(America\/New_York\)/);
  assert.match(quietHoursSummary({ quiet_enabled: true, quiet_start: '08:00', quiet_end: '08:00', timezone: 'UTC' }), /nothing is silenced/);
  assert.equal(troubleshooting('windows')[0].title, 'Windows');
  assert.equal(troubleshooting('mac')[0].title, 'macOS');
  const all = troubleshooting('other').flatMap(g => g.steps).join(' ');
  assert.match(all, /System Settings > Notifications/);
  assert.match(all, /Settings > System > Notifications/);
  assert.match(all, /Focus/);
});

test('the Claude window uses the OS bridge and reports only what it returned', async () => {
  const previous = { window: globalThis.window, localStorage: globalThis.localStorage, isTauri: globalThis.isTauri };
  const calls = [];
  let reply = { ok: true };
  globalThis.isTauri = false;
  globalThis.localStorage = { getItem: () => null, setItem() {} };
  globalThis.window = { location: { protocol: 'https:', hostname: 'claude.ai' }, __FOLIO_CLAUDE_NOTIFY__: async (t, b) => { calls.push([t, b]); return reply; } };
  try {
    const dn = await import('../src/desktopNotifications.ts');
    assert.equal(dn.notificationRuntime(), 'claude');
    assert.equal(dn.browserNotificationPermission(), 'unavailable');
    const sent = await dn.runNotificationTest();
    assert.equal(sent.status, 'sent', 'a command that exited 0 is "sent", never "shown"');
    assert.equal(calls.length, 1);
    reply = { ok: false, message: 'osascript failed' };
    const failed = await dn.runNotificationTest();
    assert.deepEqual([failed.status, failed.message], ['error', 'osascript failed']);
    await assert.rejects(dn.enableDesktopNotifications(), /osascript failed/);
    reply = { ok: true };
    await dn.enableDesktopNotifications();
    assert.equal(dn.desktopNotificationsEnabled(), false, 'this storage stub does not persist; enabling must not throw');
  } finally {
    for (const [key, value] of Object.entries(previous)) { if (value === undefined) delete globalThis[key]; else globalThis[key] = value; }
  }
});

test('browser test reports denied, then shown only after the show event', async () => {
  const previous = { window: globalThis.window, Notification: globalThis.Notification, isTauri: globalThis.isTauri };
  function Notification() { setTimeout(() => this.onshow?.(), 0); }
  Notification.permission = 'denied';
  globalThis.isTauri = false;
  globalThis.Notification = Notification;
  globalThis.window = { location: { protocol: 'http:', hostname: 'localhost' }, Notification };
  try {
    const dn = await import('../src/desktopNotifications.ts');
    assert.equal(dn.notificationRuntime(), 'browser');
    assert.equal((await dn.runNotificationTest()).status, 'denied');
    Notification.permission = 'default';
    assert.equal((await dn.runNotificationTest()).status, 'denied');
    Notification.permission = 'granted';
    assert.equal((await dn.runNotificationTest()).status, 'shown');
    delete globalThis.window.Notification;
    assert.equal((await dn.runNotificationTest()).status, 'unsupported');
  } finally {
    for (const [key, value] of Object.entries(previous)) { if (value === undefined) delete globalThis[key]; else globalThis[key] = value; }
  }
});
