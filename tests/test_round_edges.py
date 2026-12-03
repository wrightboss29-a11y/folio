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


if __name__ == '__main__':
    unittest.main()
