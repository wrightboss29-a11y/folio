import datetime as dt
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from backend.providers import Collector
from backend.store import Store, UTC

class MarvellReleaseTests(unittest.TestCase):
 def test_enriches_official_release_once_without_creating_alerts(self):
  with tempfile.TemporaryDirectory() as folder:
   store=Store(Path(folder)/'test.sqlite3');collector=Collector(store)
   event={'id':'feed:marvell','symbol':'MRVL','kind':'company','title':'Marvell release','url':'https://investor.marvell.com/news-events/press-releases/detail/1039/marvell-update','published_at':dt.datetime.now(UTC).isoformat(),'occurs_at':None,'source':'Marvell Investor Relations','summary':''}
   store.ingest_event(event,notify=False)
   content=b'<article class="full-news-article"><p>Marvell announced detailed connectivity engineering plans for new data center products and customer deployments over the coming years.</p></article>'
   with patch('backend.providers.fetch',return_value=content) as fetch:collector.enrich_issuer_release('MRVL');self.assertEqual(fetch.call_count,1)
   self.assertIn('connectivity engineering',store.rows('SELECT summary FROM events')[0]['summary']);self.assertFalse(store.rows('SELECT * FROM alerts'))
   with patch('backend.providers.fetch') as fetch:collector.enrich_issuer_release('MRVL');fetch.assert_not_called()
 def test_rejects_untrusted_host(self):
  with tempfile.TemporaryDirectory() as folder:
   store=Store(Path(folder)/'test.sqlite3');collector=Collector(store)
   event={'id':'feed:marvell','symbol':'MRVL','kind':'company','title':'Marvell release','url':'https://other.example/news-events/press-releases/detail/1039/marvell-update','published_at':dt.datetime.now(UTC).isoformat(),'occurs_at':None,'source':'Marvell Investor Relations','summary':''}
   store.ingest_event(event,notify=False)
   with patch('backend.providers.fetch') as fetch:collector.enrich_issuer_release('MRVL');fetch.assert_not_called()
if __name__=='__main__':unittest.main()
