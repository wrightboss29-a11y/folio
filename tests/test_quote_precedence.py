import tempfile
import unittest
from pathlib import Path
from backend.store import Store

class QuotePrecedenceTests(unittest.TestCase):
 def test_older_live_quote_cannot_replace_newer_completed_close(self):
  with tempfile.TemporaryDirectory() as folder:
   store=Store(Path(folder)/'test.sqlite3');instrument=store.instrument('NVDA');instrument['verified']=True;instrument['status']='watching';store.save_instrument(instrument)
   store.save_position({'symbol':'NVDA','quantity':2,'avg_cost':80})
   store.put_bars('NVDA',[{'date':'2026-10-22','close':100,'open':100,'high':100,'low':100,'volume':100},{'date':'2026-10-23','close':110,'open':110,'high':110,'low':110,'volume':100}])
   store.put_live_snapshot('NVDA',{'timestamp':'2026-10-22T20:00:00+00:00','close':90,'previous_close':95,'open':90,'high':90,'low':90,'volume':100})
   item=next(i for i in store.snapshot()['instruments'] if i['symbol']=='NVDA')
   self.assertIsNone(item['market_quote']);self.assertEqual(item['quote']['close'],110)
   self.assertAlmostEqual(item['indicators']['daily_pct'],10);self.assertEqual(item['metrics']['value'],220)
   self.assertEqual(store.live_quotes()['NVDA']['close'],90)
 def test_same_session_snapshot_is_still_used(self):
  with tempfile.TemporaryDirectory() as folder:
   store=Store(Path(folder)/'test.sqlite3');instrument=store.instrument('NVDA');instrument['verified']=True;instrument['status']='watching';store.save_instrument(instrument)
   store.put_bars('NVDA',[{'date':'2026-10-22','close':100,'open':100,'high':100,'low':100,'volume':100}])
   store.put_live_snapshot('NVDA',{'timestamp':'2026-10-22T20:00:00+00:00','close':105,'previous_close':100,'open':100,'high':105,'low':100,'volume':100})
   item=next(i for i in store.snapshot()['instruments'] if i['symbol']=='NVDA')
   self.assertEqual(item['market_quote']['close'],105);self.assertEqual(item['quote']['close'],105)
 def test_completed_indicators_remain_separate_from_live_snapshot(self):
  with tempfile.TemporaryDirectory() as folder:
   store=Store(Path(folder)/'test.sqlite3');instrument=store.instrument('NVDA');instrument['verified']=True;instrument['status']='watching';store.save_instrument(instrument)
   store.put_bars('NVDA',[{'date':'2026-10-21','close':80,'open':80,'high':80,'low':80,'volume':100},{'date':'2026-10-22','close':100,'open':100,'high':100,'low':100,'volume':100}])
   store.put_live_snapshot('NVDA',{'timestamp':'2026-10-23T16:00:00+00:00','close':110,'previous_close':100,'open':100,'high':110,'low':100,'volume':100})
   item=next(i for i in store.snapshot()['instruments'] if i['symbol']=='NVDA')
   self.assertEqual(item['daily_quote']['date'],'2026-10-22');self.assertEqual(item['daily_quote']['close'],100)
   self.assertAlmostEqual(item['daily_indicators']['daily_pct'],25);self.assertAlmostEqual(item['indicators']['daily_pct'],10)
if __name__=='__main__':unittest.main()
