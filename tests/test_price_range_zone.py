import datetime as dt
import tempfile
import unittest
from pathlib import Path

from backend import rounds
from backend.store import Store


class PriceRangeCutoffCase(unittest.TestCase):
    def test_window_is_365_days_back_from_the_given_market_date(self):
        with tempfile.TemporaryDirectory() as root:
            s = Store(Path(root) / 'folio.sqlite3')
            s.save_instrument({'symbol': 'ZZZ', 'name': 'Zed', 'groups': [], 'status': 'watching', 'verified': True})
            today = dt.date(2026, 6, 30)
            days = [today - dt.timedelta(days=n) for n in range(400, 0, -1)]
            s.put_bars('ZZZ', [{'date': d.isoformat(), 'close': 10, 'volume': 1} for d in days])
            out = rounds.price_range(s, 'ZZZ', today=today)
            # cutoff 2025-06-30 is inclusive: 365 days back through yesterday = 365 bars
            self.assertEqual(out['bars'], 365)
            self.assertEqual(out['as_of'], '2026-06-29')


if __name__ == '__main__':
    unittest.main()
