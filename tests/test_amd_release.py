import datetime as dt
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from backend.providers import Collector
from backend.store import Store,UTC

class AmdReleaseTests(unittest.TestCase):
 def test_recent_official_amd_release_is_filled_without_creating_alerts(self):
  with tempfile.TemporaryDirectory() as folder:
   store=Store(Path(folder)/'test.sqlite3');collector=Collector(store)
   event={'id':'feed:amd','symbol':'AMD','kind':'company','title':'AMD release','url':'https://ir.amd.com/news-events/press-releases/detail/1301/amd-release','published_at':(dt.datetime.now(UTC)-dt.timedelta(days=14)).isoformat(),'occurs_at':None,'source':'AMD Investor Relations','summary':''}
   store.ingest_event(event,notify=False)
   content=b'<article class="full-news-article"><p>AMD announced detailed engineering plans for a new platform and customer deployments over the coming years.</p></article>'
   with patch('backend.providers.fetch',return_value=content):collector.enrich_issuer_release('AMD')
   self.assertIn('engineering plans',store.rows('SELECT summary FROM events')[0]['summary']);self.assertFalse(store.rows('SELECT * FROM alerts'))
 def test_incorrect_amd_host_is_not_requested(self):
  with tempfile.TemporaryDirectory() as folder:
   store=Store(Path(folder)/'test.sqlite3');collector=Collector(store)
   event={'id':'feed:amd','symbol':'AMD','kind':'company','title':'AMD release','url':'https://www.intc.com/news-events/press-releases/detail/1301/amd-release','published_at':dt.datetime.now(UTC).isoformat(),'occurs_at':None,'source':'AMD Investor Relations','summary':''}
   store.ingest_event(event,notify=False)
   with patch('backend.providers.fetch') as fetch:collector.enrich_issuer_release('AMD');fetch.assert_not_called()
if __name__=='__main__':unittest.main()
