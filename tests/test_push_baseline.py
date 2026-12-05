import tempfile
import unittest
from pathlib import Path
from backend.store import Store

class PushBaselineTests(unittest.TestCase):
 def test_new_device_baselines_old_alerts_but_not_future_alerts(self):
  with tempfile.TemporaryDirectory() as folder:
   s=Store(Path(folder)/'folio.sqlite3')
   s.create_alert('old',None,'NVDA','filing','Old','Old','https://example.com')
   sub={'endpoint':'https://fcm.googleapis.com/fcm/send/test','keys':{'p256dh':'test','auth':'test'}}
   s.register_push_subscription(sub['endpoint'],sub)
   self.assertEqual([r['alert_id'] for r in s.rows('SELECT * FROM push_deliveries')],['old'])
   s.create_alert('new',None,'NVDA','filing','New','New','https://example.com')
   s.register_push_subscription(sub['endpoint'],sub)
   self.assertEqual([r['alert_id'] for r in s.rows('SELECT * FROM push_deliveries')],['old'])
   self.assertEqual(len(s.rows('SELECT * FROM alerts WHERE read_at IS NULL')),2)
 def test_new_alert_is_sent_even_when_over_100_baselined_unread_alerts(self):
  from backend.push import PushService
  with tempfile.TemporaryDirectory() as folder:
   s=Store(Path(folder)/'folio.sqlite3')
   for n in range(105):s.create_alert(f'old{n}',None,'NVDA','filing','Old','Old','https://example.com')
   sub={'endpoint':'https://fcm.googleapis.com/fcm/send/test','keys':{'p256dh':'test','auth':'test'}}
   s.register_push_subscription(sub['endpoint'],sub)
   s.create_alert('newest',None,'NVDA','filing','New','New','https://example.com')
   sent=[]
   service=PushService.__new__(PushService);service.store=s;service.available=True;service.private='k'
   service.webpush=lambda **kw:sent.append(kw['data'])
   s.update_settings({'push_enabled':True,'quiet_enabled':False,'sec_user_agent':'Folio test@example.com'})
   service.deliver()
   self.assertEqual(len(sent),1);self.assertIn('"newest"',sent[0])
if __name__=='__main__':unittest.main()
