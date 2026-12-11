import datetime as dt
import tempfile
import unittest
from pathlib import Path

from backend import b5_market
from backend.store import Store

LAST = dt.date(2026, 3, 9)  # fixed: everything is relative to the newest saved bar, not today


def day(i, last=LAST, n=0):
    return (last - dt.timedelta(days=n - 1 - i)).isoformat()


class B5MarketCase(unittest.TestCase):
    """Hand-built TEST bars, not market data."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.s = Store(Path(self.tmp.name) / 'folio.sqlite3')

    def add(self, symbol, closes, watch=True, ranges=True):
        if watch:
            self.s.save_instrument({'symbol': symbol, 'name': symbol + ' Inc', 'groups': [], 'status': 'watching', 'verified': True})
        n = len(closes)
        self.s.put_bars(symbol, [{'date': day(i, n=n), 'close': c, 'open': c, 'high': c * 1.01 if ranges else c, 'low': c * 0.99 if ranges else c, 'volume': 1}
                                 for i, c in enumerate(closes)])

    def test_helpers(self):
        bars = [{'date': day(i, n=30), 'open': 100, 'high': 102, 'low': 98, 'close': 100} for i in range(30)]
        self.assertAlmostEqual(b5_market.atr_pct(bars), 4.0)
        bars[-1] = {**bars[-1], 'high': 100, 'low': 100, 'open': 100}  # no recorded range: ATR is not guessed
        self.assertIsNone(b5_market.atr_pct(bars))
        self.assertEqual(b5_market.day_shape([{'open': 10, 'high': 12, 'low': 8, 'close': 11}, {'open': 10, 'high': 11, 'low': 9, 'close': 10.5}]), (75.0, 'inside'))
        self.assertEqual(b5_market.month_labels('2026-02-27', 3), ['2025-12', '2026-01', '2026-02'])
        m = b5_market.monthly([{'date': '2026-01-30', 'close': 100}, {'date': '2026-02-27', 'close': 110}], ['2026-01', '2026-02'])
        self.assertIsNone(m['2026-01'])  # no December close saved
        self.assertAlmostEqual(m['2026-02'], 10.0)

    def test_gap_fill(self):
        b = lambda d, o, h, lo, c: {'date': d, 'open': o, 'high': h, 'low': lo, 'close': c}
        bars = [b('2026-03-02', 100, 101, 99, 100), b('2026-03-03', 103, 105, 102, 104), b('2026-03-04', 104, 104.5, 99.5, 101), b('2026-03-05', 101, 102, 100, 101)]
        gaps = b5_market.gaps(bars)
        self.assertEqual([(g['date'], g['filled_on']) for g in gaps], [('2026-03-03', '2026-03-04')])
        self.assertIsNone(b5_market.gaps(bars[:2])[0]['filled_on'])

    def test_ma_cross(self):
        closes = [100.0] * 200 + [90.0] * 5 + [130.0] * 5
        dates = [day(i, n=len(closes)) for i in range(len(closes))]
        cross = b5_market.ma_cross(closes, dates)
        self.assertEqual(cross['direction'], 'above')
        self.assertIsNone(b5_market.ma_cross(closes[:150], dates[:150]))

    def test_market_route(self):
        self.add('SPY', [100 + i * 0.1 + (i % 3) for i in range(260)], watch=False)
        self.add('UP', [50 + i * 0.3 + (i % 3) * 2 for i in range(260)])
        self.add('NEW', [10, 11, 12])
        self.add('XLK', [100 + i for i in range(30)], watch=False)
        out = b5_market.get_market(self.s, '')
        self.assertEqual(out['as_of'], LAST.isoformat())
        rows = {r['symbol']: r for r in out['rows']}
        self.assertEqual(set(rows), {'UP', 'NEW'})  # the benchmark is read but not listed unless watched
        up, new = rows['UP'], rows['NEW']
        self.assertGreater(up['rs63'], 0)
        self.assertGreater(up['vs_sma200'], 0)
        self.assertGreater(up['corr60'], 0.5)
        self.assertIsNotNone(up['beta60'])
        self.assertTrue(0 <= up['range_pos'] <= 100)
        for key in ('rs21', 'vs_sma20', 'range_pos', 'atr_pct', 'corr60', 'up_days'):
            self.assertIsNone(new[key], key)  # three saved bars: nothing is filled in
        xlk = next(s for s in out['sectors'] if s['symbol'] == 'XLK')
        self.assertAlmostEqual(xlk['r5'], (129 / 124 - 1) * 100)
        self.assertIsNone(xlk['r63'])
        self.assertIsNone(next(s for s in out['sectors'] if s['symbol'] == 'XLE')['date'])
        self.assertEqual(len(out['months']), 6)
        with self.assertRaises(ValueError):
            b5_market.get_market(self.s, 'x=1')

    def test_empty_and_vwap(self):
        self.assertEqual(b5_market.get_market(self.s, '')['rows'], [])
        self.add('AAA', [10, 11])
        self.assertEqual(b5_market.get_vwap(self.s, '')['rows'], [])  # no minute bars saved: explicit empty list
        with self.s.db() as c:  # 14:30Z and 14:31Z on a March date are 9:30 and 9:31 in New York (EST); 13:00Z is pre-market
            for stamp, h, lo, cl, v in (('2026-03-06T13:00:00+00:00', 50, 40, 45, 1000), ('2026-03-06T14:30:00+00:00', 11, 9, 10, 100), ('2026-03-06T14:31:00+00:00', 13, 11, 12, 300)):
                c.execute('INSERT INTO intraday_bars(symbol,timestamp,open,high,low,close,volume,feed) VALUES(?,?,?,?,?,?,?,?)', ('AAA', stamp, cl, h, lo, cl, v, 'iex'))
        row = b5_market.get_vwap(self.s, '')['rows'][0]
        self.assertEqual((row['session'], row['bars'], row['last']), ('2026-03-06', 2, 12))
        self.assertAlmostEqual(row['vwap'], 11.5)


if __name__ == '__main__':
    unittest.main()
