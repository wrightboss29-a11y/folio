import datetime as dt
import tempfile
import unittest
from pathlib import Path

from backend import price_extremes
from backend.store import Store

LAST = dt.date(2026, 3, 9)  # fixed: the window is relative to the newest saved bar, not today


class ExtremesCase(unittest.TestCase):
    """Hand-built test closes, not market data."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.s = Store(Path(self.tmp.name) / 'folio.sqlite3')

    def add(self, symbol, closes, last=LAST, status='watching'):
        self.s.save_instrument({'symbol': symbol, 'name': symbol + ' Inc', 'groups': [], 'status': status, 'verified': True})
        n = len(closes)
        self.s.put_bars(symbol, [{'date': (last - dt.timedelta(days=n - 1 - i)).isoformat(), 'close': c, 'volume': 1} for i, c in enumerate(closes)])

    def test_extreme_picks_the_longest_window_and_needs_a_strict_break(self):
        d = lambda i: '2026-01-01' if i == 0 else (dt.date(2026, 1, 1) + dt.timedelta(days=i)).isoformat()
        rising = [(d(i), 100 + i) for i in range(70)]
        self.assertEqual(price_extremes.extreme(rising)[:2], ('high', 60))
        tie = [(d(i), 100) for i in range(30)]
        self.assertIsNone(price_extremes.extreme(tie))
        dip = [(d(i), 100 + (i % 2)) for i in range(25)] + [(d(25), 99)]
        self.assertEqual(price_extremes.extreme(dip), ('low', 20, 100, d(24)))

    def test_rows_highs_first_and_stale_short_or_unwatched_left_out(self):
        self.add('UP', [100 + i for i in range(260)])  # highest of the last 250
        self.add('DN', [200 - (i % 50) * 0.5 if i < 259 else 50 for i in range(260)])
        self.add('MID', [100 + (i % 7) for i in range(260)])
        self.add('NEW', [100 + i for i in range(10)])
        self.add('OLD', [100 + i for i in range(260)], last=LAST - dt.timedelta(days=10))
        self.add('SLD', [100 + i for i in range(260)], status='sold')
        out = price_extremes.get_extremes(self.s, '')
        self.assertEqual(out['as_of'], LAST.isoformat())
        self.assertEqual([(r['symbol'], r['kind'], r['sessions']) for r in out['rows']], [('UP', 'high', 250), ('DN', 'low', 250)])
        up = out['rows'][0]
        self.assertEqual((up['close'], up['prev_extreme'], up['prev_date']), (359, 358, (LAST - dt.timedelta(days=1)).isoformat()))
        self.assertEqual([r['symbol'] for r in price_extremes.get_extremes(self.s, 'limit=1')['rows']], ['UP', 'DN'])  # limit applies to highs and lows separately
        self.assertEqual(up['first_date'], (LAST - dt.timedelta(days=249)).isoformat())


if __name__ == '__main__':
    unittest.main()
