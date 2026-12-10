import datetime as dt
import tempfile
import unittest
from pathlib import Path

from backend import price_breadth
from backend.store import Store

LAST = dt.date(2026, 3, 10)  # a Tuesday; dates are relative to the newest saved bar, not today


def day(n):
    return (LAST - dt.timedelta(days=n)).isoformat()


def bars(closes, offset=0):
    """Hand-built test closes, not prices: one per calendar day, the last one `offset` days before LAST."""
    n = len(closes)
    return [{'date': day(offset + n - 1 - i), 'close': c, 'volume': 1000} for i, c in enumerate(closes)]


class BreadthCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.s = Store(Path(self.tmp.name) / 'folio.sqlite3')

    def seed(self, symbol, rows, status='watching'):
        self.s.save_instrument({'symbol': symbol, 'name': symbol + ' Inc', 'groups': [], 'status': status, 'verified': True})
        self.s.put_bars(symbol, rows, source='test data')

    def get(self, query=''):
        return price_breadth.get_breadth(self.s, query)

    def test_up_down_unchanged_and_no_back_to_back(self):
        self.seed('UP', bars([100, 101]))
        self.seed('DOWN', bars([100, 99]))
        self.seed('FLAT', bars([100, 100]))
        self.seed('ONE', bars([100]))
        gap = bars([100, 90])
        gap[0]['date'] = day(5)  # 5 calendar days apart: not back-to-back
        self.seed('GAP', gap)
        hole = bars([100, 110])
        hole[0]['date'] = day(2)  # a saved session (day 1, other symbols) in between
        self.seed('HOLE', hole)
        self.seed('SOLD', bars([100, 200]), status='sold')
        out = self.get()
        self.assertEqual(out['as_of'], day(0))
        self.assertEqual(out['counted'], 6)
        self.assertEqual(out['day'], {'up': ['UP'], 'down': ['DOWN'], 'unchanged': ['FLAT'], 'no_back_to_back': ['GAP', 'HOLE', 'ONE']})
        self.assertEqual(out['counts']['day'], {'up': 1, 'down': 1, 'unchanged': 1, 'no_back_to_back': 3})
        self.assertEqual(out['measured']['day'], 3)

    def test_fifty_session_average_needs_fifty_closes(self):
        self.seed('ABOVE', bars([100] * 49 + [150]))
        self.seed('BELOW', bars([100] * 49 + [50]))
        self.seed('EQUAL', bars([100] * 50))  # equal to its average: not above
        self.seed('SHORT', bars([100] * 48 + [500]))
        out = self.get()
        self.assertEqual(out['average'], {'above': ['ABOVE'], 'not_above': ['BELOW', 'EQUAL'], 'not_enough_history': ['SHORT']})
        self.assertEqual(out['measured']['average'], 3)
        # only the last 50 closes count: an old high close beyond them does not lower ABOVE2 below its average
        self.seed('ABOVE2', bars([10000] + [100] * 49 + [101]))
        self.assertIn('ABOVE2', self.get()['average']['above'])

    def test_twenty_session_highs_and_lows(self):
        self.seed('HIGH', bars([100] * 19 + [101]))
        self.seed('LOW', bars([100] * 19 + [99]))
        self.seed('TIE', bars([100] * 18 + [105, 105]))  # equal to an earlier close: not strictly a new high
        self.seed('OLDHI', bars([200] + [100] * 19 + [101]))  # 21 sessions ago is outside the 20
        self.seed('SHORT', bars([100] * 18 + [101]))
        out = self.get()
        self.assertEqual(out['extremes'], {'highs': ['HIGH', 'OLDHI'], 'lows': ['LOW'], 'not_enough_history': ['SHORT']})
        self.assertEqual(out['measured']['extremes'], 4)

    def test_stale_series_left_out_and_route(self):
        self.seed('NEW', bars([100, 101]))
        self.seed('LAG', bars([100, 101], offset=4))  # 4 days behind: still counted
        self.seed('OLD', bars([100, 101], offset=5))
        out = self.get()
        self.assertEqual((out['counted'], out['stale']), (2, ['OLD']))
        self.assertEqual(out['day']['up'], ['LAG', 'NEW'])
        self.assertEqual(list(out['behind']), ['LAG'])  # counted, but with its own older date shown
        with self.assertRaises(ValueError):
            self.get('limit=5')
        self.assertIs(price_breadth.GET_ROUTES['/api/breadth'], price_breadth.get_breadth)
        empty = price_breadth.get_breadth(Store(Path(self.tmp.name) / 'empty.sqlite3'), '')
        self.assertEqual((empty['as_of'], empty['counted'], empty['day']['up']), (None, 0, []))


if __name__ == '__main__':
    unittest.main()
