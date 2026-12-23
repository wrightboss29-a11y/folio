import datetime as dt
import tempfile
import unittest
from pathlib import Path

from backend import price_volatility
from backend.store import Store

LAST = dt.date(2026, 3, 9)  # fixed: the window is relative to the newest saved bar, not today


def closes(n, swing):
    """Hand-built test closes, not market data: alternating moves whose size is set per position by swing(i)."""
    out = [100.0]
    for i in range(1, n):
        out.append(out[-1] * (1 + swing(i) * (1 if i % 2 else -1)))
    return out


class VolatilityCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.s = Store(Path(self.tmp.name) / 'folio.sqlite3')

    def add(self, symbol, values, last=LAST, watching=True):
        self.s.save_instrument({'symbol': symbol, 'name': symbol + ' Inc', 'groups': [], 'status': 'watching' if watching else 'archived', 'verified': True})
        n = len(values)
        self.s.put_bars(symbol, [{'date': (last - dt.timedelta(days=n - 1 - i)).isoformat(), 'close': v, 'volume': 1} for i, v in enumerate(values)])

    def test_readings_skip_long_gaps(self):
        series = [('2026-01-0%d' % (i + 1), 100 + i) for i in range(5)] + [('2026-01-20', 200)]
        self.assertEqual(price_volatility.readings(series), [])  # 4 valid changes, fewer than a window
        self.assertEqual(len(price_volatility.readings([('2026-01-%02d' % (i + 1), 100 + i % 3) for i in range(25)])), 5)  # 24 changes, windows of 20

    def test_window_restarts_after_a_gap_and_a_missing_session(self):
        s = [('2026-01-%02d' % (i + 1), 100 + i % 3) for i in range(15)] + [('2026-07-%02d' % (i + 1), 100 + i % 3) for i in range(10)]
        self.assertEqual(price_volatility.readings(s), [])  # 14 changes, then 9: no unbroken window of 20
        full = [('2026-01-%02d' % (i + 1), 100 + i % 3) for i in range(25)]
        gap = full[:10] + full[11:]  # another symbol has a close on the missing date
        self.assertEqual(price_volatility.readings(gap, [d for d, _ in full]), [])

    def test_jumpy_now_ranks_first_and_short_history_is_left_out(self):
        self.add('CALM', closes(300, lambda i: 0.02 if i < 200 else 0.005))
        self.add('JUMP', closes(300, lambda i: 0.005 if i < 280 else 0.03))
        self.add('NEW', closes(60, lambda i: 0.01))
        self.add('OLD', closes(300, lambda i: 0.01), watching=False)
        out = price_volatility.get_volatility(self.s, '')
        self.assertEqual(out['as_of'], LAST.isoformat())
        self.assertEqual([r['symbol'] for r in out['rows']], ['JUMP', 'CALM'])
        jump, calm = out['rows']
        self.assertEqual(jump['rank_pct'], (jump['readings'] - 1) / jump['readings'] * 100)  # highest reading of the year
        self.assertAlmostEqual(jump['now_pct'], jump['high_pct'])
        self.assertLess(calm['rank_pct'], 50)
        self.assertLessEqual(calm['low_pct'], calm['median_pct'])

    def test_stale_series_is_left_out(self):
        self.add('AAA', closes(300, lambda i: 0.01))
        self.add('BBB', closes(300, lambda i: 0.01), last=LAST - dt.timedelta(days=10))
        self.assertEqual([r['symbol'] for r in price_volatility.get_volatility(self.s, '')['rows']], ['AAA'])


if __name__ == '__main__':
    unittest.main()
