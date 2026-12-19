"""Batch 5 backend: hot-path indexes, bulk alert marking, bounded reads for movers and the dated calendars. All rows are TEST data."""
import datetime as dt
import tempfile
import unittest
from pathlib import Path

from backend import rounds2, rounds3
from backend.store import Store, UTC


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='folio-b5-')
        self.store = Store(Path(self.tmp.name) / 'folio.sqlite3')
        for sym in ('TSTA', 'TSTB'):
            self.store.save_instrument({'symbol': sym, 'name': 'TEST ' + sym, 'groups': ['TEST'], 'status': 'watching', 'verified': True})

    def tearDown(self):
        self.tmp.cleanup()

    def plan(self, sql, args=()):
        with self.store.db() as c:
            return ' '.join(r[3] for r in c.execute('EXPLAIN QUERY PLAN ' + sql, args))


class Indexes(Base):
    def test_prunes_and_unread_count_use_an_index(self):
        self.assertIn('intraday_bars_timestamp_idx', self.plan('DELETE FROM intraday_bars WHERE timestamp<?', ('x',)))
        self.assertIn('idx_iex_trade_checks_checked', self.plan('DELETE FROM iex_trade_checks WHERE checked_at<?', ('x',)))
        self.assertIn('alerts_unread_idx', self.plan('SELECT COUNT(*) FROM alerts WHERE read_at IS NULL AND (snoozed_until IS NULL OR snoozed_until<=?)', ('x',)))


class BulkAlerts(Base):
    def test_mark_alerts_one_transaction(self):
        for n in range(3):
            self.store.create_alert(f'TEST{n}', None, 'TSTA', 'daily_move', 'TEST', 'TEST', '/')
        with self.store.db() as c:
            c.execute("INSERT INTO push_deliveries VALUES('TEST1','https://push.test/x','2026-01-01T00:00:00+00:00')")
        self.assertEqual(self.store.mark_alerts(['TEST0', 'TEST1', 'missing'], 'read'), 2)
        self.assertEqual(self.store.rows("SELECT COUNT(*) n FROM alerts WHERE read_at IS NOT NULL")[0]['n'], 2)
        self.assertEqual(self.store.mark_alerts(['TEST1'], 'snooze', 2), 1)
        self.assertEqual(self.store.rows("SELECT COUNT(*) n FROM push_deliveries")[0]['n'], 0)
        self.assertEqual(self.store.mark_alerts(['missing'], 'unread'), 0)
        with self.assertRaises(ValueError):
            self.store.mark_alerts(['TEST0'], 'snooze', 10_000)
        with self.assertRaises(ValueError):
            self.store.mark_alerts(['TEST0'], 'delete')


class Movers(Base):
    def test_window_movers_read_recent_closes_once(self):
        start = dt.date(2026, 1, 5)
        bars = [{'date': (start + dt.timedelta(days=n)).isoformat(), 'close': 100 + n, 'volume': 0} for n in range(40)]
        self.store.put_bars('TSTA', bars)
        self.store.put_bars('TSTB', [{**b, 'close': 200 - b['close'] / 10} for b in bars])
        self.store.bars = lambda *a, **k: self.fail('movers must not read every bar per ticker')
        out = rounds2.movers(self.store, '5d')
        self.assertEqual(out['gainers'][0]['symbol'], 'TSTA')
        self.assertAlmostEqual(out['gainers'][0]['change_pct'], (139 / 134 - 1) * 100)
        self.assertEqual(out['losers'][0]['symbol'], 'TSTB')


class DatedEvents(Base):
    def add(self, id, symbol, occurs):
        with self.store.db() as c:
            c.execute('INSERT INTO events(id,symbol,kind,title,url,published_at,occurs_at,source) VALUES(?,?,?,?,?,?,?,?)',
                      (id, symbol, 'earnings', 'TEST ' + id, 'https://example.test/' + id, '2026-01-01T00:00:00+00:00', occurs, 'TEST'))

    def test_week_and_upcoming_keep_edge_offsets_and_skip_old_events(self):
        self.add('old', 'TSTA', '2020-01-01T15:00:00+00:00')
        self.add('edge', 'TSTA', '2026-03-09T21:00:00-14:00')  # 2026-03-10 11:00 UTC: inside the week in New York
        self.add('late', 'TSTA', '2026-03-16T22:30:00-05:00')  # 23:30 EDT on the last day of the week
        self.add('after', 'TSTA', '2026-03-17T12:00:00+00:00')
        self.add('other', 'TSTB', '2026-03-11T12:00:00+00:00')
        week = rounds2.calendar_week(self.store, dt.date(2026, 3, 10))
        titles = [e['title'] for d in week['days'] for e in d['events']]
        self.assertEqual(titles, ['TEST edge', 'TEST other', 'TEST late'])
        self.store.save_position({'symbol': 'TSTA', 'quantity': 1, 'avg_cost': 1})
        up = rounds3.upcoming(self.store, 7, dt.date(2026, 3, 10))
        self.assertEqual([i['title'] for i in up['items']], ['TEST edge', 'TEST late'])
        self.assertEqual(rounds3.dated_events(self.store, dt.date(2026, 3, 10), dt.date(2026, 3, 16), []), [])


if __name__ == '__main__':
    unittest.main()
