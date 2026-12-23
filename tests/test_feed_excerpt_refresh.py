import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from backend.store import Store
from backend.providers import Collector

class FeedExcerptTests(unittest.TestCase):
 def test_later_excerpt_enriches_saved_story_without_duplicate_alert_or_overwriting_other_fields(self):
  with tempfile.TemporaryDirectory() as folder:
   store=Store(Path(folder)/'test.sqlite3')
   store.save_instrument({'symbol':'NVDA','name':'NVIDIA','status':'watching','verified':True,'groups':['AI']})
   collector=Collector(store);feed={'id':'test','symbol':'NVDA','url':'https://example.com/feed','label':'Official issuer'}
   def feed_body(description):
    return ('<rss><channel><item><title>Issuer launches product</title><link>https://example.com/release</link><pubDate>Mon, 26 Oct 2026 12:00:00 GMT</pubDate><description>'+description+'</description></item></channel></rss>').encode()
   with patch('backend.providers.fetch',return_value=feed_body('')):collector.poll_feed(feed)
   original=store.rows('SELECT * FROM events')[0]
   with patch('backend.providers.fetch',return_value=feed_body('The company provided details about the new product and its expected launch schedule.')):collector.poll_feed(feed)
   updated=store.rows('SELECT * FROM events')[0]
   self.assertIn('provided details',updated['summary'])
   for key in ('id','title','source','url','published_at'):self.assertEqual(original[key],updated[key])
   self.assertFalse(store.rows('SELECT * FROM alerts'))
   with patch('backend.providers.fetch',return_value=feed_body('Different later text')):collector.poll_feed(feed)
   # A revised publisher excerpt replaces the current summary; the earlier text stays in revision history.
   self.assertEqual(store.rows('SELECT summary FROM events')[0]['summary'],'Different later text')
   history=[json.loads(row['body'])['summary'] for row in store.rows('SELECT body FROM event_versions WHERE event_id=? ORDER BY revision',(original['id'],))]
   self.assertIn(updated['summary'],history);self.assertEqual(history[-1],'Different later text')
   self.assertFalse(store.rows('SELECT * FROM alerts'))
 def test_enrichment_rejects_changed_source_and_scheduled_events(self):
  with tempfile.TemporaryDirectory() as folder:
   store=Store(Path(folder)/'test.sqlite3')
   e={'id':'feed:test','symbol':'NVDA','kind':'company','title':'Test','url':'https://example.com','published_at':'2026-10-26T12:00:00+00:00','occurs_at':None,'source':'Issuer','summary':''}
   store.ingest_event(e,notify=False)
   self.assertFalse(store.enrich_feed_excerpt({**e,'source':'Different','summary':'New detail'}))
   self.assertFalse(store.enrich_feed_excerpt({**e,'occurs_at':'2026-10-27T12:00:00+00:00','summary':'New detail'}))
   self.assertEqual(store.rows('SELECT summary FROM events')[0]['summary'],'')
if __name__=='__main__':unittest.main()
