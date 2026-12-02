import email.message
import tempfile
import unittest
import urllib.error
from pathlib import Path

from backend.providers import Collector
from backend.store import Store


def http_error(code, retry_after=None):
    headers = email.message.Message()
    if retry_after is not None:
        headers['Retry-After'] = retry_after
    return urllib.error.HTTPError('https://example.invalid/x', code, 'x', headers, None)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(Path(self.tmp.name) / 't.sqlite3')


class SourceMessageTests(Base):
    def message(self, error):
        Collector(self.store).error('src:test', 'Test source', error)
        row = self.store.rows("SELECT status,message FROM sources WHERE id='src:test'")[0]
        self.assertEqual(row['status'], 'error')
        return row['message']

    def test_rate_limit_says_so_and_reports_retry_after(self):
        text = self.message(http_error(429, '120'))
        self.assertIn('rate-limiting', text)
        self.assertIn('120 seconds', text)
        self.assertNotIn('120 seconds', self.message(http_error(429, 'Wed, 21 Oct 2026 07:28:00 GMT')))

    def test_server_error_is_attributed_to_the_source(self):
        self.assertIn('on its side', self.message(http_error(503)))

    def test_unrecognised_status_keeps_generic_message(self):
        self.assertTrue(self.message(http_error(418)).startswith('HTTP 418'))


class EventHistoryTests(Base):
    def setUp(self):
        super().setUp()
        with self.store.db() as c:
            for n in range(5):
                c.execute('INSERT INTO events(id,symbol,kind,title,url,published_at,occurs_at,source) VALUES(?,?,?,?,?,?,?,?)',
                          (f'e{n}', 'NVDA' if n < 4 else 'AMD', 'news', f't{n}', f'https://example.com/{n}', f'2026-01-0{n + 1}T00:00:00+00:00', None, 's'))
            c.execute('INSERT INTO events(id,symbol,kind,title,url,published_at,occurs_at,source) VALUES(?,?,?,?,?,?,?,?)',
                      ('dated', 'NVDA', 'earnings', 'q', 'https://example.com/q', '2026-02-01T00:00:00+00:00', '2026-03-01T00:00:00+00:00', 's'))

    def test_pages_walk_the_whole_undated_history_without_overlap(self):
        first = self.store.events_page(2)
        self.assertEqual([e['id'] for e in first['events']], ['e4', 'e3'])
        second = self.store.events_page(2, **first['next'])
        third = self.store.events_page(2, **second['next'])
        self.assertEqual([e['id'] for e in second['events'] + third['events']], ['e2', 'e1', 'e0'])
        self.assertFalse(third['has_more'])
        self.assertIsNone(third['next'])

    def test_symbol_filter_and_bad_input(self):
        self.assertEqual([e['id'] for e in self.store.events_page(10, symbol='AMD')['events']], ['e4'])
        with self.assertRaises(ValueError):
            self.store.events_page(0)
        with self.assertRaises(ValueError):
            self.store.events_page(5, before_id='e1')
        with self.assertRaises(ValueError):
            self.store.events_page(5, kind="x';--")


if __name__ == '__main__':
    unittest.main()
