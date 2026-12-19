import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path

from backend import b5_research as b5
from backend.store import Store

NOW = dt.datetime(2026, 6, 30, 16, 0, tzinfo=dt.timezone.utc)


def event(id, symbol, kind, published_at, title=None, occurs_at=None, summary=''):
    return {'id': id, 'symbol': symbol, 'kind': kind, 'title': title or id, 'url': 'https://example.com/' + id,
            'published_at': published_at, 'occurs_at': occurs_at, 'source': 'TEST fixture', 'summary': summary}


class B5Research(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name) / 'folio.sqlite3')
        with self.store.db() as c:
            c.execute('DELETE FROM instruments')
        for symbol, groups in [('AAA', ['Chips']), ('BBB', ['Chips', 'Cloud']), ('CCC', [])]:
            self.store.save_instrument({'symbol': symbol, 'name': symbol + ' Inc', 'status': 'watching', 'verified': True, 'groups': groups})
        with self.store.db() as c:
            c.execute("INSERT INTO positions VALUES('BBB',10,5,'2026-01-01')")
        for e in [event('n1', 'AAA', 'news', '2026-06-30T03:00:00+00:00', 'AAA wins contract, partner $ZZZ'),  # June 29 in New York
                  event('n2', 'AAA', 'news', '2026-06-30', 'AAA date-only (NYSE: QQQX) note'),
                  event('n3', 'BBB', 'company', '2026-06-20T15:00:00Z', 'BBB update mentions $AAA'),
                  event('n4', 'BBB', 'news', '2026-04-01T15:00:00Z', 'old $OLDX item'),
                  event('f1', 'AAA', 'filing', '2026-06-10', 'AAA filed 8-K'),
                  event('f2', 'BBB', 'filing', '2026-06-11', 'BBB filed 4'),
                  event('f3', 'AAA', 'filing', '2026-06-12', 'AAA filed 8-K'),
                  event('e1', 'BBB', 'earnings', '2026-06-01', 'BBB earnings', '2026-07-20T20:00:00+00:00'),
                  event('e2', 'BBB', 'earnings', '2026-03-01', 'BBB earnings Q1', '2026-04-20T20:00:00+00:00'),
                  event('e3', 'AAA', 'earnings', '2026-06-01', 'AAA earnings today', '2026-06-30')]:
            self.store.ingest_event(e, notify=False)

    def tearDown(self):
        self.tmp.cleanup()

    def test_news_daily_buckets_in_reader_zone(self):
        r = b5.get_news_daily(self.store, 'days=7&tz=America/New_York', now=NOW)
        self.assertEqual((r['start'], r['end']), ('2026-06-24', '2026-06-30'))
        aaa = next(s for s in r['symbols'] if s['symbol'] == 'AAA')
        self.assertEqual(aaa['counts'][-2:], [1, 1])  # timestamp on the 29th locally, date-only on the 30th
        self.assertNotIn('BBB', [s['symbol'] for s in r['symbols']])  # 20 June is outside 7 days
        with self.assertRaises(ValueError):
            b5.get_news_daily(self.store, 'tz=Not/AZone', now=NOW)

    def test_news_hours_counts_date_only_apart(self):
        r = b5.get_news_hours(self.store, 'days=30&tz=America/New_York', now=NOW)
        self.assertEqual(r['date_only'], 1)
        self.assertEqual(r['hours'][23], 1)  # 03:00 UTC is 23:00 in New York
        self.assertEqual(r['hours'][11], 1)

    def test_headlines_and_validation(self):
        r = b5.get_headlines(self.store, 'q=contract', now=NOW)
        self.assertEqual([i['id'] for i in r['items']], ['n1'])
        with self.assertRaises(ValueError):
            b5.get_headlines(self.store, 'q=a', now=NOW)

    def test_filings_forms(self):
        r = b5.get_filings(self.store, 'days=90', now=NOW)
        self.assertEqual(r['forms'], [{'form': '8-K', 'count': 2}, {'form': '4', 'count': 1}])

    def test_untracked_tickers(self):
        r = b5.get_untracked_tickers(self.store, 'days=14', now=NOW)
        self.assertEqual([t['symbol'] for t in r['tickers']], ['QQQX', 'ZZZ'])  # AAA is tracked, OLDX too old

    def test_groups_notes_coverage_and_earnings(self):
        g = b5.get_groups(self.store, '')
        self.assertEqual(g['groups'][0], {'name': 'Chips', 'symbols': ['AAA', 'BBB']})
        self.assertEqual(g['ungrouped'], ['CCC'])
        cov = b5.get_notes_coverage(self.store, '')
        self.assertEqual(cov['missing'][0]['symbol'], 'BBB')  # held first
        e = b5.get_earnings(self.store, '', now=NOW)
        by = {c['symbol']: c for c in e['companies']}
        self.assertEqual(by['BBB']['next']['id'], 'e1')
        self.assertEqual([p['id'] for p in by['BBB']['past']], ['e2'])
        self.assertEqual(by['AAA']['next']['id'], 'e3')  # date-only today is still upcoming
        up = b5.get_upcoming(self.store, 'days=30', now=NOW)
        self.assertEqual([x['id'] for x in up['events']], ['e3', 'e1'])
        self.assertTrue(up['events'][1]['held'])

    def test_report_diff(self):
        older = {'evidence': [{'id': 'x', 'title': 'X'}, {'id': 'y', 'title': 'Y'}], 'observations': ['a', 'b'], 'gaps': ['g']}
        newer = {'evidence': [{'id': 'y', 'title': 'Y'}, {'id': 'z', 'title': 'Z'}], 'observations': ['b', 'c'], 'gaps': ['g']}
        d = b5.diff_runs(older, newer)
        self.assertEqual([s['id'] for s in d['added_sources']], ['z'])
        self.assertEqual([s['id'] for s in d['removed_sources']], ['x'])
        self.assertEqual(d['kept_sources'], 1)
        self.assertEqual(d['observations'], {'added': ['c'], 'removed': ['a']})
        self.assertEqual(d['gaps'], {'added': [], 'removed': []})
        with self.store.db() as c:
            c.execute('CREATE TABLE IF NOT EXISTS report_runs(id TEXT PRIMARY KEY,schedule_id TEXT NOT NULL,slot TEXT NOT NULL,created_at TEXT NOT NULL,status TEXT NOT NULL,body TEXT NOT NULL,UNIQUE(schedule_id,slot))')
            c.execute("INSERT INTO report_runs VALUES('r2','daily','s2','2026-06-02','ready',?)", (json.dumps(newer),))
            c.execute("INSERT INTO report_runs VALUES('r1','daily','s1','2026-06-01','ready',?)", (json.dumps(older),))
        r = b5.get_report_diff(self.store, 'a=r2&b=r1')
        self.assertEqual((r['older']['id'], r['newer']['id']), ('r1', 'r2'))
        self.assertEqual(len(b5.get_report_runs(self.store, '')['runs']), 2)
        for bad in ('a=r1&b=r1', 'a=r1&b=missing', 'a=r1'):
            with self.assertRaises(ValueError, msg=bad):
                b5.get_report_diff(self.store, bad)

    def test_routes_are_registered_in_module(self):
        self.assertTrue(all(path.startswith('/api/b5/') for path in b5.GET_ROUTES))


if __name__ == '__main__':
    unittest.main()
