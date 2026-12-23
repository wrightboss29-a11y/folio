import assert from 'node:assert/strict';
import test from 'node:test';

test('desktop alert support follows the actual browser or native Folio runtime', async () => {
  const previousWindow = globalThis.window;
  const previousIsTauri = globalThis.isTauri;
  const { desktopNotificationsSupported } = await import('../src/desktopNotifications.ts');

  try {
    globalThis.isTauri = true;
    globalThis.window = {
      location: { protocol: 'http:', hostname: '127.0.0.1' },
      __TAURI_INTERNALS__: { invoke() {} },
      Notification: undefined,
    };
    assert.equal(desktopNotificationsSupported(), false, 'a browser-origin page must not be mistaken for the native app');

    globalThis.isTauri = false;
    globalThis.window = {
      location: { protocol: 'http:', hostname: 'localhost' },
      Notification: function Notification() {},
    };
    assert.equal(desktopNotificationsSupported(), true, 'a browser with the Notification API supports desktop alerts');

    globalThis.window.Notification = {};
    assert.equal(desktopNotificationsSupported(), false, 'a placeholder property is not a usable Notification API');

    globalThis.isTauri = true;
    globalThis.window = {
      location: { protocol: 'http:', hostname: 'tauri.localhost' },
      __TAURI_INTERNALS__: { invoke() {} },
    };
    assert.equal(desktopNotificationsSupported(), true, 'the native app origin with an invoke bridge supports native alerts');
  } finally {
    if (previousWindow === undefined) delete globalThis.window;
    else globalThis.window = previousWindow;
    if (previousIsTauri === undefined) delete globalThis.isTauri;
    else globalThis.isTauri = previousIsTauri;
  }
});

test('desktop notifications start quietly, retry a failed delivery, and honor disabled quiet hours', async () => {
 const previous={window:globalThis.window,Notification:globalThis.Notification,localStorage:globalThis.localStorage,isTauri:globalThis.isTauri};
 const entries=new Map([['folio.desktop-notifications.enabled','true']]);
 const delivered=[];let fail=false;
 function Notification(title){if(fail)throw Error('blocked');delivered.push(title);}
 Notification.permission='granted';
 globalThis.localStorage={getItem:k=>entries.has(k)?entries.get(k):null,setItem:(k,v)=>entries.set(k,String(v))};
 globalThis.window={location:{protocol:'http:',hostname:'localhost'},Notification};globalThis.Notification=Notification;globalThis.isTauri=false;
 try {
  const {deliverDesktopAlerts}=await import('../src/desktopNotifications.ts');
  const settings={quiet_enabled:true,timezone:'UTC',quiet_start:'00:00',quiet_end:'00:00'};
  const old={id:'old',symbol:'NVDA',title:'Old',body:'',created_at:new Date(Date.now()-60000).toISOString(),read_at:null,snoozed_until:null};
  deliverDesktopAlerts([old],settings);assert.deepEqual(delivered,[]);
  entries.set('folio.desktop-notifications.cursor',String(Date.now()-10000));
  const fresh={...old,id:'fresh',title:'Fresh',created_at:new Date(Date.now()-1000).toISOString()};
  fail=true;deliverDesktopAlerts([old,fresh],settings);assert.deepEqual(delivered,[]);
  fail=false;deliverDesktopAlerts([old,fresh],settings);assert.deepEqual(delivered,['NVDA · Fresh']);
  deliverDesktopAlerts([old,fresh],settings);assert.deepEqual(delivered,['NVDA · Fresh']);
 } finally {
  for(const [key,value] of Object.entries(previous))if(value===undefined)delete globalThis[key];else globalThis[key]=value;
 }
});

test('a failed Claude-window notification is retried once on the next refresh, then dropped', async () => {
  const previous = { window: globalThis.window, localStorage: globalThis.localStorage, isTauri: globalThis.isTauri };
  const entries = new Map([['folio.desktop-notifications.enabled', 'true'], ['folio.desktop-notifications.cursor', String(Date.now() - 10000)]]);
  const calls = []; let ok = false;
  globalThis.localStorage = { getItem: k => entries.has(k) ? entries.get(k) : null, setItem: (k, v) => entries.set(k, String(v)) };
  globalThis.window = { location: { protocol: 'https:', hostname: 'x.example' }, __FOLIO_CLAUDE_NOTIFY__: async title => { calls.push(title); return { ok }; } };
  globalThis.isTauri = false;
  try {
    const { deliverDesktopAlerts } = await import('../src/desktopNotifications.ts');
    const settings = { quiet_enabled: false, timezone: 'UTC', quiet_start: '00:00', quiet_end: '00:00' };
    const fresh = { id: 'r1', symbol: 'NVDA', title: 'Fresh', body: '', created_at: new Date(Date.now() - 1000).toISOString(), read_at: null, snoozed_until: null };
    const tick = () => new Promise(r => setTimeout(r, 5));
    deliverDesktopAlerts([fresh], settings); await tick();
    assert.equal(calls.length, 1);
    deliverDesktopAlerts([fresh], settings); await tick();
    assert.equal(calls.length, 2, 'the failed one is retried');
    deliverDesktopAlerts([fresh], settings); await tick();
    assert.equal(calls.length, 2, 'only once');
  } finally {
    for (const [key, value] of Object.entries(previous)) if (value === undefined) delete globalThis[key]; else globalThis[key] = value;
  }
});
