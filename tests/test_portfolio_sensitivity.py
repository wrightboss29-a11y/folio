import datetime as dt
import tempfile
import unittest
from pathlib import Path

from backend import portfolio_sensitivity
from backend.store import Store

LAST = dt.date(2026, 3, 9)  # fixed: the window is relative to SPY's newest saved bar, not today


def returns(n):
    """Hand-built test returns, not market data: a repeating pattern so SPY's variance is not zero."""
    return [0.01 * ((i % 5) - 2) for i in range(n)]


def closes(rets, start=100.0):
    out = [start]
    for r in rets:
        out.append(out[-1] * (1 + r))
    return out


class SensitivityCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.s = Store(Path(self.tmp.name) / 'folio.sqlite3')

    def hold(self, symbol, values, step=1, last=LAST):
        """One close per `step` calendar days, oldest first, ending on `last`. Hand-built test data, not prices."""
        self.s.save_instrument({'symbol': symbol, 'name': symbol + ' Inc', 'groups': [], 'status': 'watching', 'verified': True})
        if symbol != 'SPY':
            self.s.save_position({'symbol': symbol, 'quantity': 1, 'avg_cost': 1})
        self.bars(symbol, values, step, last)

    def bars(self, symbol, values, step=1, last=LAST):
        n = len(values)
        self.s.put_bars(symbol, [{'date': (last - dt.timedelta(days=step * (n - 1 - i))).isoformat(), 'close': v, 'volume': 1} for i, v in enumerate(values)])

    def get(self, query=''):
        return portfolio_sensitivity.get_sensitivity(self.s, query)

    def test_pairs_skip_a_missing_session(self):
        h = {'2026-03-02': 100, '2026-03-04': 110}
        spy = {'2026-03-02': 400, '2026-03-04': 404}
        self.assertEqual(len(portfolio_sensitivity.pairs(h, spy)), 1)
        self.assertEqual(portfolio_sensitivity.pairs(h, spy, ['2026-03-02', '2026-03-03', '2026-03-04']), [])  # 03-03 was a session for someone

    def test_twice_spys_returns_gives_beta_two_and_correlation_one(self):
        rets = returns(80)
        self.bars('SPY', closes(rets))
        self.hold('TWO', closes([2 * r for r in rets]))
        r = self.get()
        self.assertEqual((r['benchmark'], r['days'], r['as_of']), ('SPY', 365, LAST.isoformat()))
        row = r['rows'][0]
        self.assertEqual(row['pairs'], 80)
        self.assertAlmostEqual(row['beta'], 2.0)
        self.assertAlmostEqual(row['correlation'], 1.0)
        self.assertEqual(row['last_date'], LAST.isoformat())
        self.assertIn('not a forecast', r['note'])

    def test_fewer_than_60_pairs_is_listed_with_nulls_and_sorts_last(self):
        rets = returns(80)
        self.bars('SPY', closes(rets))
        self.hold('AAA', closes(rets))
        self.hold('FEW', closes(rets[-59:]))
        rows = self.get()['rows']
        self.assertEqual([x['symbol'] for x in rows], ['AAA', 'FEW'])
        self.assertEqual((rows[1]['pairs'], rows[1]['beta'], rows[1]['correlation']), (59, None, None))

    def test_pairs_more_than_four_days_apart_or_with_a_gap_on_one_side_are_skipped(self):
        spy = {'2026-03-01': 100, '2026-03-02': 101, '2026-03-03': 102, '2026-03-08': 103, '2026-03-09': 104}
        held = {'2026-03-01': 10, '2026-03-03': 11, '2026-03-08': 12, '2026-03-09': 13}
        # 03-03: holding steps from 03-01, SPY from 03-02 -> skipped. 03-08: 5 days back -> skipped. 03-09: kept.
        self.assertEqual(portfolio_sensitivity.pairs(held, spy), [(13 / 12 - 1, 104 / 103 - 1)])

    def test_window_counts_back_from_spys_newest_bar(self):
        rets = returns(100)
        self.bars('SPY', closes(rets))
        self.hold('AAA', closes(rets))
        self.assertEqual(self.get('days=60')['rows'][0]['pairs'], 60)

    def test_reasons(self):
        self.assertEqual(self.get()['reason'], 'no_holdings')
        self.hold('AAA', closes(returns(10)))
        r = self.get()
        self.assertEqual((r['reason'], r['rows']), ('no_benchmark', []))

    def test_days_must_be_60_to_730_and_no_other_options(self):
        for bad in ('days=59', 'days=731', 'days=x', 'limit=5', 'days=90&days=91'):
            with self.assertRaises(ValueError):
                self.get(bad)

    def test_route(self):
        self.assertIs(portfolio_sensitivity.GET_ROUTES['/api/portfolio/sensitivity'], portfolio_sensitivity.get_sensitivity)


if __name__ == '__main__':
    unittest.main()
