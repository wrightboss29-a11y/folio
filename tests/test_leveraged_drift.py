import datetime as dt
import tempfile
import unittest
from pathlib import Path

from backend import leveraged_drift
from backend.store import Store

LAST = dt.date(2026, 3, 9)  # a Monday; test series run on consecutive calendar days, which is fine for these checks


class DriftMath(unittest.TestCase):
    def test_multiple_comes_from_the_official_name_only(self):
        self.assertEqual([leveraged_drift.leverage_of(s) for s in ('AMZU', 'MULL', 'GGLL', 'SGOV', 'BNKU', 'NOPE')], [2, 2, 2, None, None, None])

    def test_hand_computed_path_effect(self):
        stock = {'2026-03-02': 100, '2026-03-03': 110, '2026-03-04': 99}
        fund = {'2026-03-02': 100, '2026-03-03': 120, '2026-03-04': 94}
        r = leveraged_drift.drift(2, fund, stock, '2026-03-02', '2026-03-04')
        self.assertAlmostEqual(r['stock_pct'], -1.0)
        self.assertAlmostEqual(r['simple_pct'], -2.0)
        self.assertAlmostEqual(r['model_pct'], -4.0)  # 1.2 * 0.8 - 1
        self.assertAlmostEqual(r['fund_pct'], -6.0)
        self.assertAlmostEqual(r['gap_pts'], -4.0)  # fund minus 2 x stock
        self.assertEqual(r['sessions'], 3)

    def test_skips_with_a_reason_instead_of_guessing(self):
        base = {'2026-03-02': 100, '2026-03-03': 101, '2026-03-04': 102}
        self.assertEqual(leveraged_drift.drift(2, {**base}, {'2026-03-02': 100, '2026-03-04': 102}, '2026-03-02', '2026-03-04')['reason'], 'mismatched_sessions')
        self.assertEqual(leveraged_drift.drift(2, {'2026-03-02': 1, '2026-03-04': 1}, {'2026-03-02': 1, '2026-03-04': 1}, '2026-03-02', '2026-03-04')['reason'], 'too_few_sessions')
        wide = {'2026-03-02': 1, '2026-03-03': 1, '2026-03-20': 1}
        self.assertEqual(leveraged_drift.drift(2, wide, wide, '2026-03-02', '2026-03-20')['reason'], 'gap_between_sessions')


class DriftRoute(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.s = Store(Path(self.tmp.name) / 'test.sqlite3')

    def add(self, symbol, closes, status='watching', verified=True):
        self.s.save_instrument({'symbol': symbol, 'name': symbol + ' fund', 'groups': [], 'status': status, 'verified': verified})
        if closes:
            n = len(closes)
            self.s.put_bars(symbol, [{'date': (LAST - dt.timedelta(days=n - 1 - i)).isoformat(), 'close': c, 'volume': 1} for i, c in enumerate(closes)])

    def test_rows_windows_and_reasons(self):
        stock = [100 + (i % 3) for i in range(100)]
        self.add('MU', stock)
        self.add('MULL', [100 + 2 * (i % 3) for i in range(100)])  # 2x fund of MU, watched
        self.add('AMZU', [10] * 100)  # stock AMZN has no saved prices
        self.add('GGLL', [10] * 100, verified=False)  # unverified: left out
        self.add('SGOV', [100] * 100)  # not a leveraged fund
        out = leveraged_drift.get_drift(self.s, '')
        self.assertEqual([r['symbol'] for r in out['rows']], ['AMZU', 'MULL'])
        amzu, mull = out['rows']
        self.assertEqual(amzu['windows']['1M']['reason'], 'no_stock_prices')
        self.assertEqual((mull['underlying'], mull['multiple']), ('MU', 2))
        w = mull['windows']
        self.assertEqual((w['1M']['end'], w['1M']['sessions']), ('2026-03-09', 31))
        self.assertEqual(w['3M']['sessions'], 92)  # 100 days saved reach back 91 days
        self.assertEqual(w['1Y']['reason'], 'not_enough_history')
        self.assertAlmostEqual(w['1M']['fund_pct'], (stock_close(w['1M']['end'], 2) / stock_close(w['1M']['start'], 2) - 1) * 100)

    def test_bad_query_and_empty(self):
        self.assertEqual(leveraged_drift.get_drift(self.s, '')['rows'], [])
        with self.assertRaises(ValueError):
            leveraged_drift.get_drift(self.s, 'x=1')


def stock_close(date, k):
    i = 99 - (LAST - dt.date.fromisoformat(date)).days
    return 100 + k * (i % 3)


if __name__ == '__main__':
    unittest.main()
