import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from backend.providers import Collector
from backend.store import Store, now

class LiveSourceCoverageTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.s=Store(Path(self.tmp.name)/'test.sqlite3')
  for symbol in ('NVDA','AMD'):
   i=self.s.instrument(symbol);i['verified']=True;i['status']='watching';self.s.save_instrument(i)
  self.c=Collector(self.s);self.c.alpaca_key='test-key';self.c.alpaca_secret='test-secret'
 def test_empty_response_is_partial_and_does_not_claim_success(self):
  with patch('backend.providers.get_json',return_value={}):self.c.live_one()
  source=self.s.rows("SELECT * FROM sources WHERE id='alpaca'")[0]
  self.assertEqual(source['status'],'partial');self.assertIsNone(source['last_success']);self.assertIn('No usable quotes',source['message'])
 def test_incomplete_response_records_partial_coverage(self):
  with patch('backend.providers.get_json',return_value={'NVDA':{'latestTrade':{'p':100,'t':now()}}}):self.c.live_one()
  source=self.s.rows("SELECT * FROM sources WHERE id='alpaca'")[0]
  self.assertEqual(source['status'],'partial');self.assertIsNotNone(source['last_success']);self.assertIn('1 of 2',source['message'])
 def test_all_requested_snapshots_are_marked_ok(self):
  payload={symbol:{'latestTrade':{'p':100,'t':now()}} for symbol in ('NVDA','AMD')}
  with patch('backend.providers.get_json',return_value=payload):self.c.live_one()
  self.assertEqual(self.s.rows("SELECT status FROM sources WHERE id='alpaca'")[0]['status'],'ok')
if __name__=='__main__':unittest.main()
