import assert from 'node:assert/strict';
import test from 'node:test';

test('sound preview rejects when browser keeps audio suspended', async () => {
 const original=globalThis.AudioContext;
 class SuspendedAudioContext {
  state='suspended';
  async resume() {}
 }
 globalThis.AudioContext=SuspendedAudioContext;
 try {
  const {playAlertSound}=await import('../src/desktopNotifications.ts');
  await assert.rejects(playAlertSound(),/Audio playback is blocked/);
 } finally {
  if(original===undefined)delete globalThis.AudioContext;else globalThis.AudioContext=original;
 }
});
