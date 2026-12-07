import datetime as dt
import tempfile
import unittest
from pathlib import Path

from backend import price_ranges
from backend.store import Store

LAST = dt.date(2026, 3, 10)


def day(n):
    return (LAST - dt.timedelta(days=n)).isoformat()


def bar(date, spread, close=100):
    """Hand-built test data, not prices: high and low sit spread/2 either side of close."""
    return {'date': date, 'open': close, 'high': close + spread / 2, 'low': close - spread / 2, 'close': close, 'volume': 1000}


def series(latest_spread, past_spread=2, earlier=20, offset=0):
    """Hand-built test data: `earlier` sessions of past_spread, then one latest session, ending `offset` days before LAST."""
    return [bar(day(offset + earlier - i), past_spread) for i in range(earlier)] + [bar(day(offset), latest_spread)]


class RangeCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.s = Store(Path(self.tmp.name) / 'folio.sqlite3')

    def seed(self, symbol, bars, status='watching'):
        self.s.save_instrument({'symbol': symbol, 'name': symbol + ' Inc', 'groups': [], 'status': status, 'verified': True})
        self.s.put_bars(symbol, bars, source='test data')

    def rows(self, query=''):
        return price_ranges.get_ranges(self.s, query)['rows']

    def test_ordered_by_ratio_to_own_average(self):
        self.seed('WIDE', series(6))  # 3x its average
        self.seed('MID', series(4))  # 2x
        self.seed('CALM', series(1))  # 0.5x
        self.seed('SLD', series(20), status='sold')
        rows = self.rows()
        self.assertEqual([r['symbol'] for r in rows], ['WIDE', 'MID'])  # CALM, narrower than its average, is not listed
        w = rows[0]
        self.assertAlmostEqual(w['range_pct'], 6.0)
        self.assertAlmostEqual(w['avg_range_pct'], 2.0)
        self.assertAlmostEqual(w['ratio'], 3.0)
        self.assertEqual((w['date'], w['sessions'], w['high'], w['low'], w['close'], w['name']), (day(0), 20, 103, 97, 100, 'WIDE Inc'))

    def test_flat_or_bad_bars_are_skipped_not_filled_in(self):
        # 5 earlier bars without a recorded range (put_bars stores open=high=low=close) leave exactly 15 valid ones: still listed
        bars = series(4)
        for b in bars[:5]:
            b.pop('open'), b.pop('high'), b.pop('low')
        self.seed('FIFTEEN', bars)
        # 6 such bars leave 14: too few
        bars = series(4)
        for b in bars[:6]:
            b.pop('open'), b.pop('high'), b.pop('low')
        self.seed('FOURTEEN', bars)
        # latest bar without a recorded range
        bars = series(4)
        bars[-1] = {'date': day(0), 'close': 100, 'volume': 1}
        self.seed('NOLAST', bars)
        # high below low and a zero low are not ranges
        self.seed('BAD', series(4)[:-1])
        with self.s.db() as c:
            c.execute('INSERT INTO bars(symbol,date,open,high,low,close) VALUES(?,?,?,?,?,?)', ('BAD', day(0), 100, 95, 105, 100))
        self.seed('ZERO', series(4)[:-1])
        with self.s.db() as c:
            c.execute('INSERT INTO bars(symbol,date,open,high,low,close) VALUES(?,?,?,?,?,?)', ('ZERO', day(0), 100, 105, 0, 100))
        rows = self.rows()
        self.assertEqual([r['symbol'] for r in rows], ['FIFTEEN'])
        self.assertEqual(rows[0]['sessions'], 15)

    def test_too_few_earlier_sessions_and_stale_series_are_left_out(self):
        self.seed('SHORT', series(4, earlier=14))
        self.seed('NEW', series(4))
        self.seed('LAG', series(4, offset=4))  # 4 days behind: still listed
        self.seed('OLD', series(4, offset=5))
        self.assertEqual(sorted(r['symbol'] for r in self.rows()), ['LAG', 'NEW'])

    def test_zero_average_is_skipped(self):
        bars = series(4, past_spread=0)
        for b in bars[:-1]:
            b['open'] = 99  # a real bar whose high equals low: range 0, not a missing range
        self.seed('ZAVG', bars)
        self.assertEqual(self.rows(), [])

    def test_limit_validation_and_route(self):
        for bad in ('limit=0', 'limit=51', 'limit=x', 'other=1'):
            with self.assertRaises(ValueError, msg=bad):
                price_ranges.get_ranges(self.s, bad)
        for i in range(3):
            self.seed(f'S{i}', series(3 + i))
        self.assertEqual([r['symbol'] for r in self.rows('limit=2')], ['S2', 'S1'])
        self.assertIs(price_ranges.GET_ROUTES['/api/ranges'], price_ranges.get_ranges)
        self.assertEqual(price_ranges.get_ranges(Store(Path(self.tmp.name) / 'empty.sqlite3'), ''), {'as_of': None, 'rows': []})


if __name__ == '__main__':
    unittest.main()
