import datetime as dt
import tempfile
import unittest
from pathlib import Path

from backend import portfolio_big_days
from backend.store import Store


class BigDaysCase(unittest.TestCase):
    """Hand-built test closes, not market data. Dates are relative to today because portfolio_history's window is."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.s = Store(Path(self.tmp.name) / 'folio.sqlite3')
        self.today = dt.date.today()

    def bars(self, symbol, by_offset, held=True):
        self.s.save_instrument({'symbol': symbol, 'name': symbol, 'groups': [], 'status': 'watching', 'verified': True})
        if held:
            self.s.save_position({'symbol': symbol, 'quantity': 2, 'avg_cost': 1})
        self.s.put_bars(symbol, [{'date': (self.today - dt.timedelta(days=o)).isoformat(), 'close': c, 'volume': 1} for o, c in by_offset.items()])

    def test_no_holdings(self):
        out = portfolio_big_days.get_big_days(self.s, '')
        self.assertEqual(out['reason'], 'no_holdings')
        self.assertEqual(out['rises'], [])

    def test_ranks_moves_and_skips_gaps_and_missing_closes(self):
        self.bars('AAA', {10: 100, 9: 110, 8: 99, 7: 100, 1: 150, 0: 140})
        self.bars('BBB', {10: 100, 9: 110, 8: 99, 6: 50, 1: 150, 0: 140})  # day 7 missing for BBB: day 7 is a gap
        self.bars('SPY', {10: 400, 9: 404}, held=False)
        out = portfolio_big_days.get_big_days(self.s, 'days=30')
        pairs = [(m['from'], m['date']) for m in out['rises'] + out['falls']]
        d = lambda o: (self.today - dt.timedelta(days=o)).isoformat()
        # 8->7 and 7->6 touch the gap; 6->1 is 5 days apart: none of them count
        self.assertEqual(sorted(pairs), sorted([(d(10), d(9)), (d(9), d(8)), (d(1), d(0))]))
        self.assertEqual(out['sessions'], 3)
        self.assertAlmostEqual(out['rises'][0]['pct'], 10)
        self.assertAlmostEqual(out['rises'][0]['spy_pct'], 1)
        self.assertAlmostEqual(out['falls'][0]['pct'], -10)
        self.assertIsNone(out['falls'][0]['spy_pct'])
        self.assertEqual([m['date'] for m in out['falls']], [d(8), d(0)])

    def test_missing_session_is_not_one_day(self):
        self.bars('AAA', {2: 100, 0: 90})
        self.bars('SPY', {2: 400, 1: 410, 0: 420}, held=False)  # SPY's close on day 1 shows it was a session
        out = portfolio_big_days.get_big_days(self.s, 'days=30')
        self.assertEqual((out['falls'], out['reason']), ([], 'too_few_dates'))

    def test_bad_days_argument(self):
        with self.assertRaises(ValueError):
            portfolio_big_days.get_big_days(self.s, 'days=5')


if __name__ == '__main__':
    unittest.main()
