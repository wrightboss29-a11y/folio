import datetime as dt
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo
from backend.providers import Collector
from backend.store import Store,UTC

class MassiveHistoryWindowTests(unittest.TestCase):
 def test_free_history_excludes_current_new_york_date(self):
  with tempfile.TemporaryDirectory() as folder:
   s=Store(Path(folder)/'test.sqlite3');i=s.instrument('NVDA');i['verified']=True;i['status']='watching';s.save_instrument(i)
   collector=Collector(s);collector.key='fixture-key'
   today=dt.datetime.now(UTC).astimezone(ZoneInfo('America/New_York')).date();yesterday=today-dt.timedelta(days=1)
   stamp=int(dt.datetime.combine(yesterday,dt.time(12),ZoneInfo('America/New_York')).timestamp()*1000)
   with patch('backend.providers.get_json',return_value={'results':[{'t':stamp,'c':100,'o':99,'h':102,'l':98,'v':1000}]}) as fetch:collector.price_one()
   self.assertIn('/'+yesterday.isoformat()+'?',fetch.call_args.args[0]);self.assertEqual(s.bars('NVDA')[0]['date'],yesterday.isoformat())
 def test_idle_alpaca_queue_does_not_claim_massive_success(self):
  with tempfile.TemporaryDirectory() as folder:
   s=Store(Path(folder)/'test.sqlite3');collector=Collector(s);collector.alpaca_key='fixture';collector.alpaca_secret='fixture';collector.price_one()
   self.assertFalse(s.rows("SELECT * FROM sources WHERE id='massive'"))
if __name__=='__main__':unittest.main()
