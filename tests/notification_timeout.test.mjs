import test from 'node:test';
import assert from 'node:assert/strict';
import {withNotificationTimeout} from '../src/notificationTimeout.ts';
test('notification setup reports a stuck step and allows a later retry',async()=>{
 await assert.rejects(withNotificationTimeout(new Promise(()=>{}),10,'Check browser settings'),/Check browser settings/);
 assert.equal(await withNotificationTimeout(Promise.resolve('granted'),100,'timeout'),'granted');
 await assert.rejects(withNotificationTimeout(Promise.reject(new Error('denied')),100,'timeout'),/denied/);
});
