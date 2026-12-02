import datetime as dt
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from backend.providers import Collector,intel_release_excerpt
from backend.store import Store,UTC

class IntelReleaseTests(unittest.TestCase):
 def test_extracts_only_official_article_paragraphs(self):
  body=b'<p>Outside paragraph ignored</p><article class="full-news-article"><h1>Heading ignored</h1><p>Intel announced a detailed agreement to expand the new computing platform with customers and engineering partners over the coming years.<br>More details are available.</p><script>Bad injected text</script></article><p>After article ignored</p>'
  text=intel_release_excerpt(body)
  self.assertIn('detailed agreement',text);self.assertNotIn('Outside',text);self.assertNotIn('injected',text);self.assertNotIn('After',text)
 def test_enriches_only_matching_official_release_without_alert(self):
  with tempfile.TemporaryDirectory() as folder:
   store=Store(Path(folder)/'x.sqlite3');collector=Collector(store)
   event={'id':'feed:test','symbol':'INTC','kind':'company','title':'Intel update','url':'https://www.intc.com/news-events/press-releases/detail/1784/intel-update','published_at':dt.datetime.now(UTC).isoformat(),'occurs_at':None,'source':'Intel Investor Relations','summary':''}
   store.ingest_event(event,notify=False)
   content=b'<article class="full-news-article"><p>Intel announced a detailed agreement to expand the computing platform and support customer deployments over the coming years.</p></article>'
   with patch('backend.providers.fetch',return_value=content) as fetch:collector.enrich_intel_release()
   self.assertEqual(fetch.call_count,1);self.assertIn('detailed agreement',store.rows('SELECT summary FROM events')[0]['summary']);self.assertFalse(store.rows('SELECT * FROM alerts'))
   with patch('backend.providers.fetch') as fetch:collector.enrich_intel_release();fetch.assert_not_called()
 def test_rejects_non_intel_page(self):
  with tempfile.TemporaryDirectory() as folder:
   store=Store(Path(folder)/'x.sqlite3');collector=Collector(store)
   event={'id':'feed:test','symbol':'INTC','kind':'company','title':'Intel update','url':'https://other.example/news','published_at':dt.datetime.now(UTC).isoformat(),'occurs_at':None,'source':'Intel Investor Relations','summary':''}
   store.ingest_event(event,notify=False)
   with patch('backend.providers.fetch') as fetch:collector.enrich_intel_release();fetch.assert_not_called()
if __name__=='__main__':unittest.main()
