import assert from 'node:assert/strict';
import test from 'node:test';

test('alert sound follows successful notification delivery and quiet hours', async () => {
 const keys=['window','Notification','localStorage','AudioContext','isTauri'];
 const previous=Object.fromEntries(keys.map(key=>[key,globalThis[key]]));
 const storage=new Map([['folio.desktop-notifications.enabled','true'],['folio.desktop-notifications.sound','true']]);
 let sounds=0;
 class AudioContext {
  currentTime=0;
  state="running";
  destination={};
  async resume() {}
  createOscillator(){return {frequency:{value:0},connect(){},start(){sounds++},stop(){}}}
  createGain(){return {gain:{setValueAtTime(){},exponentialRampToValueAtTime(){}},connect(){}}}
 }
 function Notification() {}
 Notification.permission='granted';
 globalThis.localStorage={getItem:key=>storage.get(key)??null,setItem:(key,value)=>storage.set(key,String(value))};
 globalThis.window={location:{protocol:'http:',hostname:'localhost'},Notification};
 globalThis.Notification=Notification;globalThis.AudioContext=AudioContext;globalThis.isTauri=false;
 try {
  const {deliverDesktopAlerts}=await import('../src/desktopNotifications.ts');
  const alert={id:'new',symbol:'NVDA',title:'Price alert',body:'',created_at:new Date(Date.now()-1000).toISOString(),read_at:null,snoozed_until:null};
  const settings={quiet_enabled:false,timezone:'UTC',quiet_start:'00:00',quiet_end:'00:00'};
  deliverDesktopAlerts([alert],settings);
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(sounds,0);
  storage.set('folio.desktop-notifications.cursor',String(Date.now()-5000));
  const quietStart=new Date(Date.now()-3600000).toISOString().slice(11,16);
  const quietEnd=new Date(Date.now()+3600000).toISOString().slice(11,16);
  deliverDesktopAlerts([{...alert,id:'fresh'}],{...settings,quiet_enabled:true,quiet_start:quietStart,quiet_end:quietEnd});
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(sounds,0);
  deliverDesktopAlerts([{...alert,id:'fresh'}],settings);
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(sounds,1);
  deliverDesktopAlerts([{...alert,id:'fresh'}],settings);
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(sounds,1);
 } finally {
  for(const key of keys)if(previous[key]===undefined)delete globalThis[key];else globalThis[key]=previous[key];
 }
});
