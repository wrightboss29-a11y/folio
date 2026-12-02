import datetime as dt
import tempfile
import unittest
from pathlib import Path
from backend.store import Store

class InitialSignalTests(unittest.TestCase):
 def test_first_rsi_reading_does_not_claim_crossing(self):
  with tempfile.TemporaryDirectory() as folder:
   store=Store(Path(folder)/'x.sqlite3');item=store.instrument('NVDA');item['verified']=True;item['status']='watching';store.save_instrument(item)
   store.save_rule({'kind':'rsi_above','target_type':'symbol','target':'NVDA','threshold':70,'enabled':True})
   bars=[{'date':(dt.date(2026,1,1)+dt.timedelta(days=n)).isoformat(),'open':100+n,'high':101+n,'low':99+n,'close':100+n,'volume':100} for n in range(15)]
   store.put_bars('NVDA',bars);store.technical_alerts('NVDA')
   alert=store.rows("SELECT * FROM alerts WHERE kind='rsi_above'")[0]
   self.assertIn('Initial available reading meets',alert['body']);self.assertNotIn('Crossed',alert['body'])
if __name__=='__main__':unittest.main()
