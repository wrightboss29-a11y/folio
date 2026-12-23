import datetime as dt
import tempfile
import unittest
from pathlib import Path

from backend import rounds, rounds3
from backend.server import App


class Bars:
    """Stub store with saved daily bars only (test data)."""
    def __init__(self, bars):self._bars = bars
    def bars(self, symbol):return self._bars


class RoundEdges(unittest.TestCase):
    def test_leftover_corrupt_tmp_does_not_block_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = App(tmp, network=False)
            try:
                day = dt.date.today() + dt.timedelta(days=1)
                Path(tmp, 'backups', f'folio-{day:%Y%m%d}.sqlite3.tmp').write_bytes(b'not a database' * 50)
                rounds.daily_backup(tmp, app.store, today=day)
                self.assertIn(f'folio-{day:%Y%m%d}.sqlite3', [b['name'] for b in rounds.list_backups(tmp)])
                self.assertFalse(Path(tmp, 'backups', f'folio-{day:%Y%m%d}.sqlite3.tmp').exists())
            finally:app.close()

    def test_ytd_needs_a_close_from_the_previous_year(self):
        out = rounds3.returns(Bars([{'date': '2024-06-03', 'close': 50.0}, {'date': '2026-11-30', 'close': 100.0}]), 'X')
        self.assertIsNone(out['returns']['ytd'])

    def test_gap_in_history_is_not_enough_history(self):
        bars = [{'date': f'2026-03-{d:02d}', 'close': 50.0} for d in range(2, 8)] + [{'date': f'2026-11-{d:02d}', 'close': 100.0} for d in range(23, 28)]
        self.assertIsNone(rounds3.returns(Bars(bars), 'X')['returns']['1w'])
        self.assertIsNone(rounds3.base_close(bars, 5))
        # Thanksgiving week: 5 bars back spans 10 calendar days and still counts.
        week = [{'date': d, 'close': 10.0} for d in ('2026-11-20', '2026-11-23', '2026-11-24', '2026-11-25', '2026-11-27', '2026-11-30')]
        self.assertEqual(rounds3.base_close(week, 5), 10.0)

    def test_ytd_ignores_a_mid_year_base(self):
        out = rounds3.returns(Bars([{'date': '2025-03-07', 'close': 50.0}, {'date': '2026-03-02', 'close': 80.0}, {'date': '2026-11-30', 'close': 100.0}]), 'X')
        self.assertIsNone(out['returns']['ytd'])
        out = rounds3.returns(Bars([{'date': '2025-12-31', 'close': 50.0}, {'date': '2026-11-30', 'close': 100.0}]), 'X')
        self.assertAlmostEqual(out['returns']['ytd'], 100.0)

    def test_stale_quote_is_not_a_move_today(self):
        """Test data: XYZ's last bar is two weeks old, so its +6% is not today's move."""
        items = [{'symbol': 'XYZ', 'quote': {'date': '2026-11-20T21:00:00Z'}, 'indicators': {'daily_pct': 6.0}},
                 {'symbol': 'ABC', 'quote': {'date': '2026-12-03T21:00:00Z'}, 'indicators': {'daily_pct': 1.0}}]
        day = rounds._latest_day(items)
        self.assertEqual([rounds.day_pct(i, day) for i in items], [None, 1.0])
        self.assertEqual(rounds._as_of(items, oldest=True), '2026-11-20T21:00:00Z')

    def test_restore_keeps_older_archive_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = App(tmp, network=False)
            try:
                s = app.store
                s.save_instrument({'symbol': 'ZZARC', 'name': 'Archive test', 'groups': [], 'status': 'watching', 'verified': True})
                with s.db() as c:c.execute("INSERT INTO position_archive(symbol,quantity,avg_cost,removed_at) VALUES('ZZARC',10,150,'2026-01-01T00:00:00Z')")
                s.save_position({'symbol': 'ZZARC', 'quantity': 5, 'avg_cost': 100})
                s.save_position({'symbol': 'ZZARC', 'quantity': 0, 'avg_cost': 0})
                s.restore_position('ZZARC')
                self.assertEqual([(r['quantity'], r['avg_cost']) for r in s.rows("SELECT quantity,avg_cost FROM position_archive WHERE symbol='ZZARC'")], [(10, 150)])
            finally:app.close()

    def test_dated_auto_backups_are_listed(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, 'backups').mkdir()
            for name in ('folio-20261201.sqlite3', 'folio-2026-12-02.sqlite3', 'notes.txt'):Path(tmp, 'backups', name).write_bytes(b'x')
            self.assertEqual([b['name'] for b in rounds.list_backups(tmp)], ['folio-2026-12-02.sqlite3', 'folio-20261201.sqlite3'])


if __name__ == '__main__':
    unittest.main()
