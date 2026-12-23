import datetime as dt
import tempfile
import unittest
from pathlib import Path

from backend.coverage_gaps import GET_ROUTES, get_quiet
from backend.store import Store

NOW = dt.datetime(2026, 6, 30, 12, 0, tzinfo=dt.timezone.utc)


def event(id, symbol, kind, published_at, occurs_at=None):
    return {'id': id, 'symbol': symbol, 'kind': kind, 'title': id, 'url': 'https://example.com/' + id,
            'published_at': published_at, 'occurs_at': occurs_at, 'source': 'Test fixture', 'summary': ''}


class CoverageGaps(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name) / 'folio.sqlite3')
        with self.store.db() as c:
            c.execute('DELETE FROM instruments')
        for symbol, status, verified in [('AAA', 'watching', True), ('BBB', 'watching', True), ('CCC', 'watching', True),
                                         ('DDD', 'watching', True), ('EEE', 'watching', True), ('SLD', 'sold', True),
                                         ('ARC', 'archived', True), ('UNV', 'watching', False)]:
            self.store.save_instrument({'symbol': symbol, 'name': symbol + ' Inc', 'status': status, 'verified': verified})
        for e in [event('a1', 'AAA', 'news', '2026-06-29T10:00:00+00:00'),                  # fresh
                  event('b1', 'BBB', 'filing', '2026-06-01'),                                # date only, 29 days old
                  event('b2', 'BBB', 'company', '2026-06-10T08:00:00Z'),                     # newest for BBB, 20 days
                  event('c1', 'CCC', 'earnings', '2026-06-29T10:00:00+00:00', '2026-07-20T00:00:00+00:00'),  # calendar only
                  event('d1', 'DDD', 'news', '2026-04-01T00:00:00+00:00'),                   # oldest
                  event('e1', 'EEE', 'company', '2026-06-29T00:00:00+00:00', '2026-07-01T00:00:00+00:00'),  # scheduled, not news
                  event('s1', 'SLD', 'news', '2026-01-01T00:00:00+00:00')]:
            self.store.ingest_event(e, notify=False)

    def tearDown(self):
        self.tmp.cleanup()

    def test_none_first_then_oldest_then_symbol(self):
        result = get_quiet(self.store, 'days=14', now=NOW)
        self.assertEqual(result['days'], 14)
        self.assertEqual([c['symbol'] for c in result['companies']], ['CCC', 'EEE', 'DDD', 'BBB'])
        by = {c['symbol']: c for c in result['companies']}
        self.assertEqual((by['CCC']['last_at'], by['CCC']['days_since']), (None, None))
        self.assertEqual(by['BBB']['days_since'], 20)
        self.assertEqual(by['BBB']['last_at'], '2026-06-10T08:00:00+00:00')
        self.assertEqual(by['DDD']['days_since'], 90)

    def test_window_and_inactive_instruments(self):
        symbols = [c['symbol'] for c in get_quiet(self.store, 'days=30', now=NOW)['companies']]
        self.assertEqual(symbols, ['CCC', 'EEE', 'DDD'])
        self.assertNotIn('AAA', symbols)
        for hidden in ('SLD', 'ARC', 'UNV'):
            self.assertNotIn(hidden, symbols)

    def test_days_validation_and_route(self):
        for bad in ('days=0', 'days=366', 'days=x', 'days=1.5', 'days=-3', 'days=7&days=14', 'other=1'):
            with self.assertRaises(ValueError, msg=bad):
                get_quiet(self.store, bad, now=NOW)
        self.assertEqual(get_quiet(self.store, '', now=NOW)['days'], 14)
        self.assertIs(GET_ROUTES['/api/coverage/quiet'], get_quiet)

    def test_registered_route_takes_the_raw_query_string_the_server_passes(self):
        from backend import insights
        # the server hands routes the unparsed query string; a dict-shaped parser here once made every ?days=N a 500
        self.assertEqual(insights.GET_ROUTES['/api/coverage/quiet'](self.store, 'days=30')['days'], 30)


if __name__ == '__main__':
    unittest.main()
