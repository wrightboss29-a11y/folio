import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend import daily_snapshot
from backend.store import Store

UTC = dt.timezone.utc
MOMENT = dt.datetime(2026, 3, 9, 22, 0, tzinfo=UTC)  # Monday 18:00 New York, after the close
SESSION = '2026-03-09'


class SnapshotCase(unittest.TestCase):
    """Hand-built test closes, not market data."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.data = self.root / 'data'
        self.out = self.root / 'drive' / 'folio'
        self.s = Store(self.data / 'test.sqlite3')

    def add(self, symbol, closes, last=dt.date(2026, 3, 9), status='watching', volume=None, held=False):
        self.s.save_instrument({'symbol': symbol, 'name': symbol + ' Inc', 'groups': ['Tier 1'], 'status': status, 'verified': True})
        n = len(closes)
        self.s.put_bars(symbol, [{'date': (last - dt.timedelta(days=n - 1 - i)).isoformat(), 'close': c, 'volume': volume(i) if volume else 1000}
                                 for i, c in enumerate(closes)], source='sample (test data)')
        if held:
            self.s.save_position({'symbol': symbol, 'quantity': 5, 'avg_cost': 10})

    def test_row_move_volume_high_and_stale_flag(self):
        self.add('UP', [100 + i for i in range(30)], volume=lambda i: 5000 if i == 29 else 1000, held=True)
        self.add('OLD', [50] * 30, last=dt.date(2026, 3, 6))
        self.add('SOLD', [10] * 30, status='sold')
        self.add('NONE', [])
        snap = daily_snapshot.build(self.s, MOMENT, SESSION)
        rows = {r['symbol']: r for r in snap['rows']}
        self.assertEqual(set(rows), {'UP', 'OLD'})  # sold is left out; a name with no bars is listed apart
        self.assertEqual(snap['no_close'], ['NONE'])
        up = rows['UP']
        self.assertEqual((up['close'], up['previous_close'], up['change_pct']), (129, 128, round(1 / 128 * 100, 2)))
        self.assertEqual((up['volume_vs_avg'], up['held'], up['behind_session']), (5.0, True, False))
        self.assertEqual(up['new_high_low'], {'kind': 'high', 'sessions': 20})
        self.assertEqual(up['source'], 'sample (test data)')
        self.assertTrue(rows['OLD']['behind_session'])
        self.assertIsNone(rows['OLD']['new_high_low'])
        self.assertEqual(snap['counts'], {'watched': 3, 'priced': 2, 'behind_session': 1, 'no_close': 1})

    def test_change_is_not_computed_across_a_missing_week(self):
        self.s.save_instrument({'symbol': 'GAP', 'name': 'Gap', 'groups': [], 'status': 'watching', 'verified': True})
        self.s.put_bars('GAP', [{'date': '2026-02-20', 'close': 10, 'volume': 1}, {'date': '2026-03-09', 'close': 20, 'volume': 1}])
        row = daily_snapshot.build(self.s, MOMENT, SESSION)['rows'][0]
        self.assertIsNone(row['change_pct'])
        self.assertIsNone(row['volume_vs_avg'])  # fewer than 10 earlier volumes

    def test_events_and_filings_windows_and_insider_forms_left_out(self):
        self.add('AAA', [10] * 3)

        def ev(id, kind, title, pub, occ=None):
            self.s.ingest_event({'id': id, 'symbol': 'AAA', 'kind': kind, 'title': title, 'url': 'https://example.com/' + id,
                                 'published_at': pub, 'occurs_at': occ, 'source': 'test'})
        ev('e1', 'earnings', 'Earnings', '2026-03-01', '2026-03-12T21:00:00+00:00')
        ev('e2', 'earnings', 'Too far', '2026-03-01', '2026-04-30T21:00:00+00:00')
        ev('e3', 'earnings', 'Past', '2026-03-01', '2026-03-01T21:00:00+00:00')
        ev('f1', 'filing', 'AAA filed 10-Q', '2026-03-08')
        ev('f2', 'filing', 'AAA filed 4', '2026-03-08')
        ev('f3', 'filing', 'AAA filed 8-K', '2026-02-01')
        snap = daily_snapshot.build(self.s, MOMENT, SESSION)
        self.assertEqual([e['title'] for e in snap['upcoming_events']], ['Earnings'])
        self.assertEqual([f['form'] for f in snap['new_filings']], ['10-Q'])
        self.assertIn('Next 14 days', daily_snapshot.to_markdown(snap))

    def test_write_makes_dated_and_latest_copies_and_refuses_the_data_folder(self):
        self.add('UP', [100 + i for i in range(30)])
        names = daily_snapshot.write(self.s, str(self.out), self.data, MOMENT, SESSION)
        self.assertEqual(names, ['folio-snapshot-2026-03-09.json', 'folio-snapshot-2026-03-09.md'])
        self.assertEqual(sorted(p.name for p in self.out.iterdir()), sorted(names + ['folio-snapshot-latest.json', 'folio-snapshot-latest.md']))
        data = json.loads((self.out / names[0]).read_text())
        self.assertEqual((data['schema'], data['session_date'], data['rows'][0]['symbol']), (daily_snapshot.SCHEMA, SESSION, 'UP'))
        self.assertIn('# Folio snapshot, session 2026-03-09', (self.out / names[1]).read_text())
        for bad in (str(self.data), str(self.data / 'sub'), 'relative/path', '', '   '):
            with self.assertRaises(ValueError, msg=bad):
                daily_snapshot.write(self.s, bad, self.data, MOMENT, SESSION)

    def test_automatic_write_is_off_by_default_and_once_per_session(self):
        self.add('UP', [100 + i for i in range(30)])
        with patch.object(daily_snapshot, 'last_closed_session', return_value=SESSION):
            self.assertFalse(daily_snapshot.maybe_write(self.s, self.data, MOMENT))
            self.assertFalse(self.out.exists())
            self.s.update_settings({'daily_snapshot_enabled': True, 'daily_snapshot_folder': str(self.out)})
            self.assertTrue(daily_snapshot.maybe_write(self.s, self.data, MOMENT))
            (self.out / 'folio-snapshot-latest.md').write_text('marker')
            self.assertFalse(daily_snapshot.maybe_write(self.s, self.data, MOMENT))  # the dated file exists: not rewritten
            self.assertEqual((self.out / 'folio-snapshot-latest.md').read_text(), 'marker')
        last = daily_snapshot.status(self.s, self.data, MOMENT)['last']
        self.assertEqual(last['status'], 'ok')
        self.assertIn('folio-snapshot-2026-03-09.json', last['message'])

    def test_unwritable_folder_is_reported_not_raised(self):
        self.add('UP', [100 + i for i in range(30)])
        blocker = self.root / 'file'
        blocker.write_text('x')
        self.s.update_settings({'daily_snapshot_enabled': True, 'daily_snapshot_folder': str(blocker / 'sub')})
        with patch.object(daily_snapshot, 'last_closed_session', return_value=SESSION):
            self.assertFalse(daily_snapshot.maybe_write(self.s, self.data, MOMENT))
            self.assertEqual(daily_snapshot.status(self.s, self.data, MOMENT)['last']['status'], 'error')
            with self.assertRaises(ValueError):
                daily_snapshot.run_now(self.s, self.data, MOMENT)

    def test_settings_validation_and_older_installs_without_the_keys(self):
        for bad in ({'daily_snapshot_enabled': 'yes'}, {'daily_snapshot_enabled': True}, {'daily_snapshot_folder': str(self.data)}, {'daily_snapshot_folder': 'relative'}):
            with self.assertRaises(ValueError, msg=bad):
                self.s.update_settings(bad)
        with self.s.db() as c:  # an install that predates the keys
            c.execute("DELETE FROM settings WHERE key LIKE 'daily_snapshot_%'")
        self.assertNotIn('daily_snapshot_enabled', self.s.settings())
        self.assertEqual(daily_snapshot.status(self.s, self.data, MOMENT)['enabled'], False)
        self.s.update_settings({'timezone': 'America/Chicago'})  # saving anything else must still work
        self.assertEqual(self.s.settings()['timezone'], 'America/Chicago')
        self.assertEqual(self.s.settings()['daily_snapshot_enabled'], False)

    def test_last_closed_session_waits_for_the_close_and_skips_weekends(self):
        def at(*a):
            return dt.datetime(*a, tzinfo=UTC)
        self.assertEqual(daily_snapshot.last_closed_session(at(2026, 3, 9, 19, 30)), '2026-03-06')  # 15:30 New York: still open
        self.assertEqual(daily_snapshot.last_closed_session(at(2026, 3, 9, 20, 30)), '2026-03-06')  # closed at 20:00 UTC, settle not over
        self.assertEqual(daily_snapshot.last_closed_session(at(2026, 3, 9, 20, 30), dt.timedelta(0)), '2026-03-09')
        self.assertEqual(daily_snapshot.last_closed_session(at(2026, 3, 9, 21, 0)), '2026-03-09')
        self.assertEqual(daily_snapshot.last_closed_session(at(2026, 3, 14, 15, 0)), '2026-03-13')  # Saturday


if __name__ == '__main__':
    unittest.main()
