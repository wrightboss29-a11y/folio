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
if __name__=='__main__':unittest.main()
