import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch

from backend.providers import Collector, feed_events
from backend.research.engine import Research
from backend.store import Store


class FdaFeedTests(unittest.TestCase):
    def test_only_official_feed_upgrades_exact_fda_http_links(self):
        xml = b'''<rss><channel>
        <item><title>FDA release</title><link>http://www.fda.gov/news-events/press-announcements/example</link><pubDate>Thu, 03 Dec 2026 11:11:03 EST</pubDate></item>
        <item><title>Other site</title><link>http://other.example/unsafe</link><pubDate>Thu, 03 Dec 2026 11:11:03 EST</pubDate></item>
        <item><title>Fake FDA</title><link>http://www.fda.gov.evil.example/unsafe</link><pubDate>Thu, 03 Dec 2026 11:11:03 EST</pubDate></item>
        </channel></rss>'''
        base = 'https://www.fda.gov/about-fda/contact-fda/stay-informed/rss-feeds/press-releases/rss.xml'
        events = feed_events(xml, 'MARKET', 'FDA press releases', base_url=base)
        self.assertEqual([item['url'] for item in events], ['https://www.fda.gov/news-events/press-announcements/example'])
        self.assertEqual(feed_events(xml, 'MARKET', 'Other feed', base_url='https://other.example/feed'), [])

    def test_nonempty_unusable_feed_reports_partial_and_does_not_cache(self):
        xml=b'<rss><channel><item><title>Unusable</title><link>http://other.example/story</link><pubDate>Thu, 03 Dec 2026 11:11:03 EST</pubDate></item></channel></rss>'
        with tempfile.TemporaryDirectory() as directory:
            store=Store(Path(directory)/'test.sqlite3')
            Research(store)
            collector=Collector(store)
            feed={'id':'fixture','label':'Fixture','kind':'policy','url':'https://other.example/feed'}
            with patch.object(collector,'feed_content',return_value=(xml,{'etag':'fixture-etag'})):
                collector.poll_research_feed(feed)
            status=store.rows('SELECT status,message,last_success FROM sources WHERE id=?',('researchfeed:fixture',))[0]
            self.assertEqual(status['status'],'partial')
            self.assertIn('No entries could be imported',status['message'])
            self.assertIsNone(status['last_success'])
            validators=store.rows('SELECT etag,last_modified FROM feed_polling WHERE source_id=?',('researchfeed:fixture',))[0]
            self.assertIsNone(validators['etag'])

    def test_publisher_story_keeps_more_than_five_confirmed_mentions(self):
        tickers=['ABCD','EFGH','IJKL','MNOP','QRST','UVWX']
        xml=('''<rss><channel><item><title>'''+ ' '.join(tickers)+''' earnings</title><link>https://example.com/story</link><pubDate>Thu, 03 Dec 2026 11:11:03 EST</pubDate></item></channel></rss>''').encode()
        with tempfile.TemporaryDirectory() as directory:
            store=Store(Path(directory)/'test.sqlite3');Research(store)
            for symbol in tickers:store.save_instrument({'symbol':symbol,'name':symbol+' Company','verified':True,'groups':[]})
            collector=Collector(store)
            with patch.object(collector,'feed_content',return_value=(xml,{})):
                collector.poll_research_feed({'id':'fixture','label':'Fixture','kind':'news','url':'https://example.com/feed'})
            rows=store.rows('SELECT symbol FROM events WHERE url=?',('https://example.com/story',))
            self.assertEqual({r['symbol'] for r in rows},set(tickers))
            self.assertEqual(store.rows('SELECT COUNT(*) AS n FROM alerts')[0]['n'],0)

    def test_fda_policy_can_link_confirmed_company_without_alert(self):
        xml=b'<rss><channel><item><title>FDA updates Example Therapeutics guidance</title><link>http://www.fda.gov/news-events/press-announcements/example</link><pubDate>Thu, 03 Dec 2026 11:11:03 EST</pubDate></item></channel></rss>'
        with tempfile.TemporaryDirectory() as directory:
            store=Store(Path(directory)/'test.sqlite3');Research(store)
            store.save_instrument({'symbol':'EXMP','name':'Example Therapeutics','verified':True,'groups':[]})
            collector=Collector(store)
            url='https://www.fda.gov/about-fda/contact-fda/stay-informed/rss-feeds/press-releases/rss.xml'
            with patch.object(collector,'feed_content',return_value=(xml,{})):
                collector.poll_research_feed({'id':'fixture','label':'FDA press releases','kind':'policy','url':url})
            self.assertEqual(store.rows("SELECT symbol FROM events WHERE symbol='EXMP'")[0]['symbol'],'EXMP')
            self.assertEqual(store.rows("SELECT kind FROM research_evidence")[0]['kind'],'policy')
            self.assertEqual(store.rows('SELECT COUNT(*) AS n FROM alerts')[0]['n'],0)


if __name__ == '__main__':
    unittest.main()
