import { useCallback, useEffect, useState } from 'react';
import { Bell } from 'lucide-react';
import { invoke } from '@tauri-apps/api/core';
import { isPermissionGranted } from '@tauri-apps/plugin-notification';
import './notification-setup.css';
import { request } from './api';
import { markNotificationTested } from './firstRunChecklistLogic';
import { deviceStorage } from './deviceStorage';
import {
  alertSoundEnabled, desktopNotificationsEnabled, disableDesktopNotifications, enableDesktopNotifications,
  notificationRuntime, runNotificationTest, setAlertSoundEnabled,
} from './desktopNotifications';
import {
  detectPlatform, permissionView, quietHoursSummary, runtimeLabel, testResultView, troubleshooting,
  type NotificationTestResult, type QuietHours,
} from './notificationSetupLogic';

type DesktopInfo = Record<string, string>;

/** Self-contained notification setup: environment, real permission state, enable, test, sound, quiet hours, help. */
export default function NotificationSetup({ quiet }: { quiet?: QuietHours }) {
  const runtime = notificationRuntime();
  const platform = detectPlatform(navigator.userAgent);
  const [raw, setRaw] = useState<string | undefined>(undefined);
  const [enabled, setEnabled] = useState(desktopNotificationsEnabled());
  const [sound, setSound] = useState(alertSoundEnabled());
  const [busy, setBusy] = useState<'' | 'enable' | 'test'>('');
  const [error, setError] = useState('');
  const [result, setResult] = useState<NotificationTestResult | null>(null);
  const [quietLoaded, setQuietLoaded] = useState<QuietHours | null | undefined>(quiet);
  const [info, setInfo] = useState<DesktopInfo | null>(null);

  const readPermission = useCallback(async () => {
    if (runtime === 'tauri') {
      try { setRaw((await isPermissionGranted()) ? 'granted' : 'denied'); } catch { setRaw(undefined); }
    } else if (runtime === 'browser') setRaw(Notification.permission);
    else setRaw(undefined);
  }, [runtime]);

  useEffect(() => { void readPermission(); }, [readPermission]);
  useEffect(() => {
    if (runtime === 'tauri') void invoke<DesktopInfo>('desktop_info').then(setInfo).catch(() => setInfo(null));
  }, [runtime]);
  useEffect(() => {
    if (quiet) { setQuietLoaded(quiet); return; }
    let active = true;
    request<{ settings: QuietHours }>('/api/state').then(s => { if (active) setQuietLoaded(s.settings); }).catch(() => { if (active) setQuietLoaded(null); });
    return () => { active = false; };
  }, [quiet]);

  const view = permissionView(runtime, raw, platform);
  const turnOn = async () => {
    setBusy('enable'); setError('');
    try { await enableDesktopNotifications(); setEnabled(true); } catch (e) { setError((e as Error).message); }
    await readPermission();
    setBusy('');
  };
  const turnOff = () => { disableDesktopNotifications(); setEnabled(false); };
  const test = async () => { setBusy('test'); setResult(null); const tested = await runNotificationTest(); setResult(tested); if (tested.status === 'shown' || tested.status === 'sent') markNotificationTested(deviceStorage()); setBusy(''); };
  const outcome = result ? testResultView(result) : null;
  const on = enabled && runtime !== 'none';

  return <section className="panel settings-panel ns-setup" aria-labelledby="ns-title">
    <div className="panel-heading"><div><h2 id="ns-title"><Bell size={18} />Desktop notifications</h2><p>{runtimeLabel(runtime, platform)}</p></div>
      <span className={'tag ' + (on ? 'green' : 'amber')}>{on ? 'On in Folio' : 'Off'}</span></div>
    <div className="settings-body">
      <p><strong>Permission:</strong> {view.text}</p>
      {info?.dev_build === 'true' && <p className="ns-note">This is a development build. On Windows, notifications from it are labelled Windows PowerShell.</p>}
      <div className="ns-actions">
        {enabled
          ? <button type="button" className="button secondary" onClick={turnOff}>Turn off desktop notifications</button>
          : <button type="button" className="button primary" onClick={() => void turnOn()} disabled={busy !== '' || runtime === 'none'}>{busy === 'enable' ? 'Turning on…' : 'Turn on desktop notifications'}</button>}
        <button type="button" className="button secondary" onClick={() => void test()} disabled={busy !== '' || runtime === 'none'}>{busy === 'test' ? 'Sending…' : 'Send test notification'}</button>
      </div>
      {error && <p className="ns-result bad" role="alert">{error}</p>}
      <div aria-live="polite">{outcome && result && <p className={'ns-result ' + outcome.tone}><strong>{outcome.headline}</strong> {result.message}</p>}</div>
      <label className="ns-row"><input type="checkbox" checked={sound} onChange={e => { setAlertSoundEnabled(e.target.checked); setSound(e.target.checked); }} /> Play a short sound with each notification</label>
      <p>{quietHoursSummary(quietLoaded)}</p>
      {info?.log_dir && <p className="ns-note">Desktop app logs and crash reports: <code>{info.log_dir}</code></p>}
      <details className="ns-help"><summary>Troubleshooting</summary>
        {troubleshooting(platform).map(group => <div key={group.title}><h3>{group.title}</h3><ul>{group.steps.map(step => <li key={step}>{step}</li>)}</ul></div>)}
      </details>
    </div>
  </section>;
}
