import datetime as dt
import tempfile
import unittest
from pathlib import Path

from backend import price_gaps
from backend.store import Store

LAST = dt.date(2026, 3, 10)  # a Tuesday


def day(n):
    return (LAST - dt.timedelta(days=n)).isoformat()


def bar(date, close, open_, high=None, low=None):
    """Hand-built test data, not prices."""
    return {'date': date, 'close': close, 'open': open_, 'high': high if high is not None else max(close, open_) + 1,
            'low': low if low is not None else min(close, open_) - 1, 'volume': 1000}


class GapCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.s = Store(Path(self.tmp.name) / 'folio.sqlite3')

    def seed(self, symbol, bars, status='watching'):
        self.s.save_instrument({'symbol': symbol, 'name': symbol + ' Inc', 'groups': [], 'status': status, 'verified': True})
        self.s.put_bars(symbol, bars, source='test data')

    def rows(self, query=''):
        return price_gaps.get_gaps(self.s, query)['rows']

    def test_missing_session_is_not_an_opening_gap(self):
        self.seed('AAA', [bar(day(2), 100, 99), bar(day(0), 120, 118)])  # no saved bar on day 1
        self.seed('BBB', [bar(day(2), 100, 99), bar(day(1), 100, 99), bar(day(0), 101, 100.5)])  # day 1 was a session
        self.assertEqual([r['symbol'] for r in self.rows()], ['BBB'])

    def test_ordered_by_size_of_the_gap_either_way(self):
        self.seed('UP', [bar(day(1), 100, 99), bar(day(0), 110, 105)])  # +5% at the open, then +4.76%
        self.seed('DN', [bar(day(1), 100, 99), bar(day(0), 85, 90)])  # -10% at the open
        self.seed('FLAT', [bar(day(1), 100, 99), bar(day(0), 101, 100.5)])
        self.seed('SLD', [bar(day(1), 100, 99), bar(day(0), 150, 150)], status='sold')
        rows = self.rows()
        self.assertEqual([r['symbol'] for r in rows], ['DN', 'UP', 'FLAT'])
        self.assertAlmostEqual(rows[0]['gap_pct'], -10.0)
        self.assertAlmostEqual(rows[1]['close_pct'], (110 / 105 - 1) * 100)
        self.assertEqual((rows[1]['prev_date'], rows[1]['prev_close'], rows[1]['date'], rows[1]['open']), (day(1), 100, day(0), 105))
        self.assertEqual(rows[1]['source'], 'test data')  # both bars saved with the same source

    def test_missing_or_bad_opens_are_skipped_not_filled_in(self):
        self.seed('NOOPEN', [bar(day(1), 100, 99), {'date': day(0), 'close': 120, 'volume': 1}])  # put_bars stores open=high=low=close
        self.seed('NULL', [bar(day(1), 100, 99)])
        self.seed('ZERO', [bar(day(1), 100, 99)])
        with self.s.db() as c:
            c.execute('INSERT INTO bars(symbol,date,close,open) VALUES(?,?,?,?)', ('NULL', day(0), 120, None))
            c.execute('INSERT INTO bars(symbol,date,close,open) VALUES(?,?,?,?)', ('ZERO', day(0), 120, 0))
        self.seed('OK', [bar(day(1), 100, 99), bar(day(0), 102, 101)])
        self.assertEqual([r['symbol'] for r in self.rows()], ['OK'])

    def test_stale_series_and_gaps_across_missing_sessions_are_left_out(self):
        self.seed('NEW', [bar(day(1), 100, 99), bar(day(0), 103, 102)])
        self.seed('LAG', [bar(day(5), 100, 99), bar(day(4), 103, 102)])  # 4 days behind: still listed
        self.seed('OLD', [bar(day(6), 100, 99), bar(day(5), 103, 102)])
        self.seed('WIDE', [bar(day(6), 100, 99), bar(day(0), 103, 102)])
        self.seed('ONE', [bar(day(0), 103, 102)])
        self.assertEqual(sorted(r['symbol'] for r in self.rows()), ['LAG', 'NEW'])

    def test_limit_validation_and_route(self):
        for bad in ('limit=0', 'limit=51', 'limit=x', 'other=1'):
            with self.assertRaises(ValueError, msg=bad):
                price_gaps.get_gaps(self.s, bad)
        for i in range(3):
            self.seed(f'S{i}', [bar(day(1), 100, 99), bar(day(0), 100 + i, 101 + i)])
        self.assertEqual(len(self.rows('limit=2')), 2)
        self.assertIs(price_gaps.GET_ROUTES['/api/gaps'], price_gaps.get_gaps)
        self.assertEqual(price_gaps.get_gaps(Store(Path(self.tmp.name) / 'empty.sqlite3'), ''), {'as_of': None, 'rows': []})


if __name__ == '__main__':
    unittest.main()
