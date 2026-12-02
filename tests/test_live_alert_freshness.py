import datetime as dt
import tempfile
import unittest
from pathlib import Path
from backend.store import Store, UTC

class LiveAlertFreshnessTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.store=Store(Path(self.tmp.name)/'test.sqlite3')
  instrument=self.store.instrument('NVDA');instrument['verified']=True;instrument['status']='watching';self.store.save_instrument(instrument)
  self.store.save_rule({'id':'move','kind':'daily_move','target_type':'symbol','target':'NVDA','threshold':5,'enabled':True})
  self.store.save_rule({'id':'cross','kind':'price_above','target_type':'symbol','target':'NVDA','threshold':101,'enabled':True})
 def test_stale_quote_is_saved_but_cannot_create_live_move_alert(self):
  stamp=dt.datetime.now(UTC)-dt.timedelta(hours=2)
  self.store.put_live_snapshot('NVDA',{'timestamp':stamp.isoformat(),'close':106,'previous_close':100})
  self.assertEqual(self.store.live_quotes()['NVDA']['close'],106);self.assertFalse(self.store.rows('SELECT * FROM alerts'))
 def test_future_quote_is_saved_but_does_not_trigger_live_alert(self):
  stamp=dt.datetime.now(UTC)+dt.timedelta(minutes=1)
  self.store.put_live_snapshot('NVDA',{'timestamp':stamp.isoformat(),'close':106,'previous_close':100})
  self.assertEqual(self.store.live_quotes()['NVDA']['close'],106);self.assertFalse(self.store.rows('SELECT * FROM alerts'))
 def test_old_snapshot_does_not_create_a_false_crossing(self):
  stamp=dt.datetime.now(UTC)
  self.store.put_live_snapshot('NVDA',{'timestamp':(stamp-dt.timedelta(days=1)).isoformat(),'close':100,'previous_close':100})
  self.store.put_live_snapshot('NVDA',{'timestamp':stamp.isoformat(),'close':102,'previous_close':100})
  self.assertFalse(self.store.rows("SELECT * FROM alerts WHERE kind='price_above'"))
 def test_fresh_observed_crossing_still_alerts(self):
  stamp=dt.datetime.now(UTC)-dt.timedelta(minutes=2)
  self.store.put_live_snapshot('NVDA',{'timestamp':stamp.isoformat(),'close':100,'previous_close':100})
  self.store.put_live_snapshot('NVDA',{'timestamp':(stamp+dt.timedelta(minutes=1)).isoformat(),'close':102,'previous_close':100})
  self.assertEqual(len(self.store.rows("SELECT * FROM alerts WHERE kind='price_above'")),1)
if __name__=='__main__':unittest.main()
