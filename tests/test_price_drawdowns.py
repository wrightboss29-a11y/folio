import datetime as dt
import tempfile
import unittest
from pathlib import Path

from backend import insights, price_drawdowns
from backend.store import Store

LAST = dt.date(2026, 3, 9)


def seed(s, symbol, closes, status='watching', verified=True, last=LAST):
    """closes are oldest first, one per consecutive date, ending on `last`. Hand-built test data, not prices."""
    s.save_instrument({'symbol': symbol, 'name': symbol + ' Inc', 'groups': [], 'status': status, 'verified': verified})
    with s.db() as c:
        for i, close in enumerate(closes):
            day = last - dt.timedelta(days=len(closes) - 1 - i)
            c.execute('INSERT INTO bars(symbol,date,close) VALUES(?,?,?)', (symbol, day.isoformat(), close))


def flat(n, v=100):
    return [v] * n


class DrawdownCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.s = Store(Path(self.tmp.name) / 'folio.sqlite3')

    def rows(self, query=''):
        return price_drawdowns.get_drawdowns(self.s, query)['rows']

    def test_deepest_fall_and_distance_from_the_high(self):
        seed(self.s, 'AAA', flat(30) + [200] + flat(10, 100) + [120] * 29)  # 200 -> 100 is -50%, ends 40% under the high
        r = self.rows()[0]
        self.assertAlmostEqual(r['max_pct'], -50.0)
        self.assertEqual((r['peak_close'], r['trough_close']), (200, 100))
        self.assertAlmostEqual(r['from_high_pct'], -40.0)
        self.assertEqual(r['bars'], 70)

    def test_a_rise_only_series_has_no_fall_and_sorts_after_real_falls(self):
        seed(self.s, 'UP', list(range(100, 170)))
        seed(self.s, 'DN', flat(35) + [80] * 35)
        self.assertEqual([x['symbol'] for x in self.rows()], ['DN', 'UP'])
        self.assertEqual(self.rows()[1]['max_pct'], 0)

    def test_short_stale_and_unwatched_series_are_left_out(self):
        seed(self.s, 'SHORT', flat(59))
        seed(self.s, 'OLD', flat(70), last=LAST - dt.timedelta(days=5))
        seed(self.s, 'SLD', flat(70), status='sold')
        seed(self.s, 'OK', flat(70))
        self.assertEqual([x['symbol'] for x in self.rows()], ['OK'])

    def test_a_series_one_session_behind_is_listed_with_its_own_dates(self):
        seed(self.s, 'NEW', flat(70))
        seed(self.s, 'LAG', flat(70, 90), last=LAST - dt.timedelta(days=1))
        by = {x['symbol']: x for x in self.rows()}
        self.assertEqual(set(by), {'NEW', 'LAG'})
        self.assertEqual(by['LAG']['last_date'], (LAST - dt.timedelta(days=1)).isoformat())
        self.assertEqual(by['NEW']['first_date'], (LAST - dt.timedelta(days=69)).isoformat())

    def test_bad_closes_are_dropped_not_filled_in(self):
        seed(self.s, 'BAD', flat(40) + [None, 0, -5] + flat(30))
        self.assertEqual(self.rows()[0]['bars'], 70)

    def test_limit_validation_and_the_registered_route(self):
        for bad in ('limit=0', 'limit=51', 'limit=x', 'other=1'):
            with self.assertRaises(ValueError, msg=bad):
                price_drawdowns.get_drawdowns(self.s, bad)
        self.assertEqual(insights.GET_ROUTES['/api/drawdowns'](self.s, 'limit=5'), {'as_of': None, 'rows': []})


if __name__ == '__main__':
    unittest.main()
