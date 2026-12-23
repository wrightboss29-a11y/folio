import base64
import datetime as dt
import json
import os
import re
from pathlib import Path
import threading
from .store import in_quiet, now, UTC

def push_test_report(settings,available,subscriptions,moment=None):
    """What a test alert can honestly promise: it is queued, never confirmed delivered."""
    blockers=[]
    if not available:blockers.append('The optional push dependency is not installed on the service.')
    if not settings.get('push_enabled'):blockers.append('Push notifications are turned off in Settings.')
    if not subscriptions:blockers.append('No device is registered for push yet.')
    if settings.get('push_enabled') and in_quiet(settings,moment):blockers.append('Quiet hours are active, so the push waits until they end.')
    return {'queued':True,'delivered':False,'blockers':blockers}
class PushService:
    def __init__(self,store,directory):
        from .worker_heartbeat import WorkerHeartbeat
        self.heartbeat=WorkerHeartbeat()
        self.store=store;self.directory=Path(directory);self.available=False;self.reason='The optional pywebpush package is not installed (pip install -r requirements.txt).';self.public_key=None;self.private=None;self.stop=threading.Event()
        try:
            from pywebpush import webpush
            from cryptography.hazmat.primitives.asymmetric import ec
            from cryptography.hazmat.primitives import serialization
            path=self.directory/'vapid-private.pem'
            if not path.exists():
                key=ec.generate_private_key(ec.SECP256R1());path.write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()));path.chmod(0o600)
            key=serialization.load_pem_private_key(path.read_bytes(),password=None)
            public=key.public_key().public_bytes(serialization.Encoding.X962,serialization.PublicFormat.UncompressedPoint)
            self.public_key=base64.urlsafe_b64encode(public).rstrip(b'=').decode();self.private=str(path);self.webpush=webpush;self.available=True;self.reason=None
        except ImportError:pass
        except Exception as e:self.reason=f'Web Push could not start ({type(e).__name__}); check the push key file in the data folder.' # a broken key file must not stop the whole service
    def start(self):
        self.thread=threading.Thread(target=self.run,daemon=True,name='folio-push');self.thread.start()
    def run(self):
        while not self.stop.wait(15):
            self.heartbeat.start();success=False
            try:self.deliver();success=True
            except Exception:self.store.source('push','Push notifications','error','Delivery failed; retrying automatically.')
            finally:self.heartbeat.finish(success)
    def deliver(self):
        settings=self.store.settings()
        if not self.available:
            self.store.source('push','Push notifications','setup','Install requirements.txt to enable Web Push.');return
        if not settings['push_enabled']:
            self.store.source('push','Push notifications','paused','Enable push notifications in Settings.');return
        if in_quiet(settings):
            self.store.source('push','Push notifications','paused','Quiet hours; unread notifications wait until the next allowed period.');return
        email=re.search(r'[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}',settings.get('sec_user_agent',''))
        subject=os.environ.get('VAPID_SUBJECT') or ('mailto:'+email.group() if email else '')
        if not subject.startswith(('mailto:','https://')) or subject in ['https://localhost','mailto:']:
            self.store.source('push','Push notifications','setup','Set VAPID_SUBJECT to a real mailto contact, or add your SEC contact email.');return
        subscriptions=self.store.rows('SELECT * FROM push_subscriptions')
        for sub in subscriptions:
            # Filter delivered rows in SQL: baselined old alerts must not fill the 100 slots and hide new ones.
            pending=self.store.rows('SELECT * FROM alerts WHERE read_at IS NULL AND (snoozed_until IS NULL OR snoozed_until<=?) AND id NOT IN (SELECT alert_id FROM push_deliveries WHERE endpoint=?) ORDER BY created_at LIMIT 100',(now(),sub['endpoint']))
            for a in pending:
                try:
                    self.webpush(subscription_info=json.loads(sub['subscription']),data=json.dumps({'id':a['id'],'title':a['title'],'body':a['body'][:160],'url':'/?view=alerts'}),vapid_private_key=self.private,vapid_claims={'sub':subject},ttl=3600,timeout=10)
                    with self.store.db() as c:c.execute('INSERT OR IGNORE INTO push_deliveries VALUES(?,?,?)',(a['id'],sub['endpoint'],now()))
                except Exception as e:
                    status=getattr(getattr(e,'response',None),'status_code',None)
                    if status in (404,410):
                        with self.store.db() as c:c.execute('DELETE FROM push_subscriptions WHERE endpoint=?',(sub['endpoint'],))
                    self.store.source('push','Push notifications','error','Some push deliveries failed. Check this device’s notification permission.');return
        self.store.source('push','Push notifications','ok',f'{len(subscriptions)} registered device(s).',True)
