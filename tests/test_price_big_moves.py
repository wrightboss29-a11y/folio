import datetime as dt
import tempfile
import unittest
from pathlib import Path

from backend import price_big_moves
from backend.store import Store

START = dt.date(2026, 3, 2)


def day(i):
    return (START + dt.timedelta(days=i)).isoformat()


def seed(s, symbol, closes, status='watching', verified=True, step=1):
    """closes are oldest first, `step` days apart from START. Hand-built test data, not prices."""
    s.save_instrument({'symbol': symbol, 'name': symbol + ' Inc', 'groups': [], 'status': status, 'verified': verified})
    s.put_bars(symbol, [{'date': day(i * step), 'close': c, 'volume': 0} for i, c in enumerate(closes)])


class BigMovesCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.s = Store(Path(self.tmp.name) / 'folio.sqlite3')

    def get(self, query=''):
        return price_big_moves.get_big_moves(self.s, query)

    def test_rises_and_falls_are_ordered_with_ties_by_symbol_then_date(self):
        seed(self.s, 'BBB', [100, 110, 99, 108.9])  # +10, -10, +10
        seed(self.s, 'AAA', [100, 110, 88])  # +10, -20
        d = self.get()
        self.assertEqual(d['as_of'], day(3))
        self.assertEqual([(m['symbol'], m['date']) for m in d['up']], [('AAA', day(1)), ('BBB', day(1)), ('BBB', day(3))])
        self.assertEqual([m['symbol'] for m in d['down']], ['AAA', 'BBB'])
        first = d['down'][0]
        self.assertAlmostEqual(first['pct'], -20.0)
        self.assertEqual((first['prev_date'], first['prev_close'], first['close'], first['name']), (day(1), 110, 88, 'AAA Inc'))
        self.assertEqual(len(self.get('limit=1')['up']), 1)

    def test_pairs_more_than_four_days_apart_are_skipped(self):
        seed(self.s, 'GAP', [100, 150], step=5)
        seed(self.s, 'WKD', [100, 150], step=4)
        self.assertEqual([m['symbol'] for m in self.get()['up']], ['WKD'])

    def test_bad_closes_are_dropped_not_filled_in(self):
        seed(self.s, 'BAD', [100, 100])
        with self.s.db() as c:
            for i, close in ((2, None), (3, 0), (4, -5)):
                c.execute('INSERT INTO bars(symbol,date,close) VALUES(?,?,?)', ('BAD', day(i), close))
        self.s.put_bars('BAD', [{'date': day(5), 'close': 120, 'volume': 0}])
        d = self.get()
        # the bad closes are dropped, and days 2 to 4 were still sessions: day 1 to day 5 is not one session's move
        self.assertEqual((d['up'], d['down']), ([], []))

    def test_missing_session_is_not_one_move(self):
        seed(self.s, 'AAA', [100, 100])
        self.s.put_bars('AAA', [{'date': day(3), 'close': 130, 'volume': 0}])
        seed(self.s, 'SPY', [400, 401, 402, 403], verified=False)  # its day 2 close shows day 2 was a session
        self.assertEqual(self.get()['up'], [])

    def test_unwatched_and_unverified_companies_are_left_out(self):
        seed(self.s, 'SLD', [100, 200], status='sold')
        seed(self.s, 'UNV', [100, 200], verified=False)
        seed(self.s, 'OK', [100, 101])
        self.assertEqual([m['symbol'] for m in self.get()['up']], ['OK'])

    def test_limit_validation_and_the_route_table(self):
        for bad in ('limit=0', 'limit=51', 'limit=x', 'other=1'):
            with self.assertRaises(ValueError, msg=bad):
                self.get(bad)
        self.assertEqual(price_big_moves.GET_ROUTES['/api/big-moves'](self.s, 'limit=5'), {'as_of': None, 'up': [], 'down': []})


if __name__ == '__main__':
    unittest.main()
