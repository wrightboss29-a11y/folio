import datetime as dt
import tempfile
import unittest
from pathlib import Path

from backend import portfolio_up_down
from backend.store import Store

LAST = dt.date(2026, 3, 9)


class UpDownCase(unittest.TestCase):
    """Hand-built test closes, not market data."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.s = Store(Path(self.tmp.name) / 'folio.sqlite3')

    def add(self, symbol, by_offset, held=True):
        self.s.save_instrument({'symbol': symbol, 'name': symbol + ' Inc', 'groups': [], 'status': 'watching', 'verified': True})
        if held:
            self.s.save_position({'symbol': symbol, 'quantity': 1, 'avg_cost': 1})
        self.s.put_bars(symbol, [{'date': (LAST - dt.timedelta(days=o)).isoformat(), 'close': c, 'volume': 1} for o, c in by_offset.items()])

    def test_no_holdings(self):
        self.assertEqual(portfolio_up_down.get_up_down(self.s, '')['reason'], 'no_holdings')

    def test_counts_skip_missing_sessions(self):
        self.add('AAA', {5: 100, 4: 110, 3: 110, 1: 99, 0: 108.9})  # day 2 missing for AAA: 3 -> 1 is skipped
        self.add('SPY', {5: 1, 4: 1, 3: 1, 2: 1, 1: 1, 0: 1}, held=False)
        row = portfolio_up_down.get_up_down(self.s, '')['rows'][0]
        self.assertEqual((row['up'], row['down'], row['flat']), (2, 0, 1))
        self.assertAlmostEqual(row['avg_up_pct'], 10)
        self.assertIsNone(row['avg_down_pct'])
        self.assertEqual(row['worst_pct'], 0)
        self.assertEqual(row['last_date'], LAST.isoformat())
        self.assertEqual(row['best_date'], (LAST - dt.timedelta(days=4)).isoformat())  # ties: the earlier date stays best

    def test_holding_without_closes_reads_zero(self):
        self.add('AAA', {1: 100, 0: 101})
        self.s.save_instrument({'symbol': 'ZZZ', 'name': 'ZZZ Inc', 'groups': [], 'status': 'watching', 'verified': True})
        self.s.save_position({'symbol': 'ZZZ', 'quantity': 1, 'avg_cost': 1})
        rows = portfolio_up_down.get_up_down(self.s, '')['rows']
        self.assertEqual([(r['symbol'], r['up'], r['best_pct']) for r in rows][1], ('ZZZ', 0, None))


if __name__ == '__main__':
    unittest.main()
