// Pure logic behind NotificationSetup.tsx: no DOM, no Tauri, so it can be unit tested.

/** Where Folio is running, as far as notifications are concerned. */
export type NotificationRuntime = 'tauri' | 'claude' | 'browser' | 'none';
export type Platform = 'mac' | 'windows' | 'other';

/** What a test notification can honestly claim. Only 'shown' means the API confirmed it appeared. */
export type NotificationTestStatus = 'shown' | 'sent' | 'denied' | 'unsupported' | 'error';
export type NotificationTestResult = { status: NotificationTestStatus; message: string };

export type QuietHours = { quiet_enabled: boolean; quiet_start: string; quiet_end: string; timezone: string };

export function detectPlatform(userAgent: string): Platform {
  if (/Mac|iPhone|iPad/i.test(userAgent)) return 'mac';
  if (/Windows/i.test(userAgent)) return 'windows';
  return 'other';
}

export function runtimeLabel(runtime: NotificationRuntime, platform: Platform): string {
  const os = platform === 'mac' ? 'macOS' : platform === 'windows' ? 'Windows' : 'this computer';
  if (runtime === 'tauri') return `Folio desktop app on ${os}`;
  if (runtime === 'claude') return `Folio in the Claude desktop app on ${os}`;
  if (runtime === 'browser') return 'Web browser';
  return 'This window';
}

export type PermissionView = { state: 'granted' | 'denied' | 'default' | 'unknown' | 'unavailable'; text: string; canRequest: boolean };

/** `raw` is Notification.permission, or 'granted' from the Tauri plugin, or undefined when unreadable. */
export function permissionView(runtime: NotificationRuntime, raw: string | undefined, platform: Platform): PermissionView {
  const os = platform === 'mac' ? 'macOS' : platform === 'windows' ? 'Windows' : 'your computer';
  if (runtime === 'none') return { state: 'unavailable', text: 'Notifications are not available in this window.', canRequest: false };
  if (runtime === 'claude') return { state: 'unknown', text: `Sent through ${os} by the Claude desktop app. ${os} does not let Folio read that switch, so use the test.`, canRequest: true };
  if (runtime === 'tauri') {
    return raw === 'denied'
      ? { state: 'denied', text: `Folio is blocked from sending notifications. Allow it in ${os} settings (see Troubleshooting).`, canRequest: false }
      // The plugin always reports "granted" on desktop: the real switch lives in the OS and cannot be read.
      : { state: 'unknown', text: `Folio is allowed to ask ${os} for notifications. ${os} does not let apps read its own notification switch, so use the test.`, canRequest: true };
  }
  if (raw === 'granted') return { state: 'granted', text: 'The browser allows notifications for this site.', canRequest: true };
  if (raw === 'denied') return { state: 'denied', text: 'The browser blocks notifications for this site. Allow them in the address-bar site settings, then reload.', canRequest: false };
  return { state: 'default', text: 'Not asked yet. Press "Turn on desktop notifications" and answer the browser prompt.', canRequest: true };
}

export function quietHoursSummary(q: QuietHours | null | undefined): string {
  if (!q) return 'Quiet hours: unknown (Folio could not load your settings).';
  if (!q.quiet_enabled) return 'Quiet hours are off. Alerts can notify at any time.';
  if (q.quiet_start === q.quiet_end) return 'Quiet hours are on, but the start and end are the same, so nothing is silenced.';
  return `Quiet hours ${q.quiet_start} to ${q.quiet_end} (${q.timezone}). Alerts that arrive then wait and notify afterwards.`;
}

export type ResultView = { tone: 'ok' | 'warn' | 'bad'; headline: string };

export function testResultView(result: NotificationTestResult): ResultView {
  switch (result.status) {
    case 'shown': return { tone: 'ok', headline: 'The system confirmed the notification was shown.' };
    case 'sent': return { tone: 'warn', headline: 'Handed to the system. Folio cannot see the screen, so check whether it appeared.' };
    case 'denied': return { tone: 'bad', headline: 'Permission is not granted, so nothing was sent.' };
    case 'unsupported': return { tone: 'bad', headline: 'Notifications are not supported in this window.' };
    default: return { tone: 'bad', headline: 'The notification could not be sent.' };
  }
}

export type TroubleshootingGroup = { title: string; steps: string[] };

export function troubleshooting(platform: Platform): TroubleshootingGroup[] {
  const mac: TroubleshootingGroup = {
    title: 'macOS',
    steps: [
      'Open System Settings > Notifications, find Folio in the list and turn on Allow Notifications. In the Claude app window the alert comes from Script Editor, so allow Script Editor there.',
      'Choose Banners or Alerts (not None) and make sure Notification Centre is ticked.',
      'Check Focus: Control Centre > Focus. Do Not Disturb or a custom Focus hides notifications unless Folio is allowed in that Focus.',
      'Run the Folio app from the Applications folder, not from the disk image. Unsigned apps may only appear in the list after the first launch.',
    ],
  };
  const windows: TroubleshootingGroup = {
    title: 'Windows',
    steps: [
      'Open Settings > System > Notifications. Turn on Notifications, then turn on Folio in the app list (in the Claude app window the toast is listed as Windows PowerShell).',
      'Check Focus (Do Not Disturb) is off, or that Folio is allowed in your priority list. Older Windows calls this Focus assist.',
      'Install Folio with its installer. A copy run straight from a build folder is shown as Windows PowerShell, or is not shown at all.',
      'If banners were dismissed, open the notification centre (Win + N); alerts may be waiting there.',
    ],
  };
  const browser: TroubleshootingGroup = {
    title: 'Web browser',
    steps: [
      'Click the lock or tune icon in the address bar, set Notifications to Allow for this site, then reload.',
      'Chrome and Edge also need the system switch above (macOS or Windows) to be on for the browser itself.',
    ],
  };
  const ordered = platform === 'windows' ? [windows, mac] : [mac, windows];
  return [...ordered, browser];
}
