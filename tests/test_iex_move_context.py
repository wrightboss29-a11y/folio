import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path

from backend.research.engine import Research
from backend.store import Store

UTC = dt.timezone.utc


class IexMoveContextCase(unittest.TestCase):
    """The IEX move-context endpoints once raised ImportError (a missing helper) for every valid request."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(Path(self.tmp.name) / 't.sqlite3')
        self.research = Research(self.store)
        self.store.save_instrument({'symbol': 'NVDA', 'name': 'NVIDIA', 'status': 'watching', 'verified': True, 'groups': []})
        # Times are relative to the real clock because the service only accepts recent windows.
        base = dt.datetime.now(UTC).replace(microsecond=0)
        self.first_trade, self.second_trade = base - dt.timedelta(minutes=15), base - dt.timedelta(minutes=5)
        self.first_check, self.second_check = base - dt.timedelta(minutes=14), base - dt.timedelta(minutes=4)
        self.store.record_iex_trade_checks({'NVDA': {'price': 100.0, 'traded_at': self.first_trade.isoformat()}}, self.first_check.isoformat())
        self.store.record_iex_trade_checks({'NVDA': {'price': 102.0, 'traded_at': self.second_trade.isoformat()}}, self.second_check.isoformat())
        story = {'id': 'story-1', 'title': 'NVIDIA announces a new data center product', 'text': 'Details.', 'url': 'https://example.com/story',
                 'source': 'Fixture', 'published_at': (base - dt.timedelta(minutes=10)).isoformat(), 'symbol': ''}
        with self.store.db() as c:
            c.execute('INSERT INTO research_evidence VALUES(?,?,?,?)', (story['id'], 'news', json.dumps(story), base.isoformat()))

    def request(self):
        return {'symbol': 'NVDA', 'from_at': self.first_trade.isoformat(), 'to_at': self.second_trade.isoformat(),
                'from_checked_at': self.first_check.isoformat(), 'to_checked_at': self.second_check.isoformat()}

    def test_contexts_match_saved_news_by_tracked_company_name(self):
        item = self.research.iex_move_contexts({'items': [self.request()]})['items'][0]
        self.assertNotIn('error', item)
        self.assertIsNotNone(item['price_window'])
        self.assertEqual([s['id'] for s in item['sources']], ['story-1'])
        self.assertEqual(item['sources'][0]['relevance_note'], 'tracked company/ticker match')
        self.assertTrue(item['cause_unconfirmed'])

    def test_a_story_outside_the_two_trades_is_not_listed(self):
        with self.store.db() as c:
            c.execute("UPDATE research_evidence SET body=json_set(body,'$.published_at',?) WHERE id='story-1'", ((self.first_trade - dt.timedelta(hours=1)).isoformat(),))
        item = self.research.iex_move_contexts({'items': [self.request()]})['items'][0]
        self.assertEqual(item['sources'], [])

    def test_analyze_without_a_matching_story_is_a_clear_refusal_not_a_crash(self):
        with self.store.db() as c:
            c.execute("DELETE FROM research_evidence")
        with self.assertRaisesRegex(ValueError, 'No saved company or industry news matched'):
            self.research.analyze_iex_move(self.request())


if __name__ == '__main__':
    unittest.main()
