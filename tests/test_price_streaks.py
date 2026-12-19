import datetime as dt
import tempfile
import unittest
from pathlib import Path

from backend import price_streaks
from backend.store import Store

LAST = dt.date(2026, 3, 9)  # every series ends here unless a test says otherwise


def seed(s, symbol, closes, name=None, status='watching', verified=True, last=LAST):
    """closes are oldest first, one per consecutive date, ending on `last`. Hand-built test data, not prices."""
    s.save_instrument({'symbol': symbol, 'name': name or symbol + ' Inc', 'groups': [], 'status': status, 'verified': verified})
    with s.db() as c:
        for i, close in enumerate(closes):
            day = last - dt.timedelta(days=len(closes) - 1 - i)
            c.execute('INSERT INTO bars(symbol,date,close) VALUES(?,?,?)', (symbol, day.isoformat(), close))


def sides(r):
    return {k: [(x['symbol'], x['length']) for x in r[k]] for k in ('up', 'down')}


class StreaksCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.s = Store(Path(self.tmp.name) / 'folio.sqlite3')

    def test_empty_store(self):
        self.assertEqual(price_streaks.get_streaks(self.s, ''), {'as_of': None, 'up': [], 'down': []})

    def test_up_down_flat_and_short_history(self):
        seed(self.s, 'UPP', [10, 9, 10, 11, 12, 13])  # 4 higher closes since the 9
        seed(self.s, 'DWN', [8, 9, 11, 10, 9, 8])  # 3 lower closes since the 11
        seed(self.s, 'FLT', [10, 11, 12, 13, 14, 14])  # an equal close ends the run
        seed(self.s, 'ONE', [10, 11, 12, 13, 14, 13])  # one lower close is under the minimum of 2
        seed(self.s, 'TWO', [5, 6])  # two closes: one step only
        seed(self.s, 'SOLO', [5])  # a single close
        seed(self.s, 'ALLF', [3, 3, 3, 3])
        r = price_streaks.get_streaks(self.s, '')
        self.assertEqual(r['as_of'], '2026-03-09')
        self.assertEqual(r['up'], [{'symbol': 'UPP', 'name': 'UPP Inc', 'length': 4, 'last_date': '2026-03-09', 'from_close': 9, 'to_close': 13, 'pct': (13 / 9 - 1) * 100}])
        self.assertEqual([(x['symbol'], x['length'], x['from_close'], x['to_close']) for x in r['down']], [('DWN', 3, 11, 8)])

    def test_a_company_one_session_behind_is_listed_with_its_own_end_date(self):
        seed(self.s, 'NEW', [1, 2, 3])
        seed(self.s, 'LAG', [1, 2, 3], last=LAST - dt.timedelta(days=1))
        r = price_streaks.get_streaks(self.s, '')
        self.assertEqual({x['symbol']: x['last_date'] for x in r['up']}, {'NEW': '2026-03-09', 'LAG': '2026-03-08'})

    def test_unsaved_sessions_end_the_run(self):
        seed(self.s, 'GAP', [6, 7, 8])
        with self.s.db() as c:  # an older, lower close ten days before the run: sessions in between were never saved
            c.execute('INSERT INTO bars(symbol,date,close) VALUES(?,?,?)', ('GAP', (LAST - dt.timedelta(days=12)).isoformat(), 1))
        self.assertEqual(sides(price_streaks.get_streaks(self.s, '')), {'up': [('GAP', 2)], 'down': []})

    def test_run_exactly_at_the_minimum(self):
        seed(self.s, 'MIN', [5, 6, 7])
        self.assertEqual(sides(price_streaks.get_streaks(self.s, '')), {'up': [('MIN', 2)], 'down': []})

    def test_sort_and_limit(self):
        seed(self.s, 'BBB', [1, 2, 3, 4])
        seed(self.s, 'AAA', [1, 2, 3, 4])
        seed(self.s, 'CCC', [1, 2, 3, 4, 5, 6])
        seed(self.s, 'EEE', [4, 3, 4, 5, 6])
        self.assertEqual(sides(price_streaks.get_streaks(self.s, ''))['up'], [('CCC', 5), ('AAA', 3), ('BBB', 3), ('EEE', 3)])
        self.assertEqual(sides(price_streaks.get_streaks(self.s, 'limit=2'))['up'], [('CCC', 5), ('AAA', 3)])

    def test_only_current_watched_verified_companies_with_usable_closes(self):
        seed(self.s, 'OFF', [1, 2, 3, 4], status='archived')
        seed(self.s, 'UNV', [1, 2, 3, 4], verified=False)
        seed(self.s, 'OLD', [1, 2, 3, 4], last=LAST - dt.timedelta(days=5))  # newest bar is over a long weekend older than the others: not current
        seed(self.s, 'BAD', [1, 2, 3, 0, 5, 6])  # a zero close ends the run, leaving one step
        seed(self.s, 'NUL', [1, 2, 3, None, 5, 6])
        seed(self.s, 'OK', [1, 2, 3, 4, 5, 6])
        self.assertEqual(sides(price_streaks.get_streaks(self.s, '')), {'up': [('OK', 5)], 'down': []})

    def test_limit_validation(self):
        for bad in ('limit=0', 'limit=51', 'limit=x', 'limit=1.5', 'limit=1&limit=2', 'other=1'):
            with self.assertRaises(ValueError, msg=bad):
                price_streaks.get_streaks(self.s, bad)
        self.assertEqual(price_streaks.get_streaks(self.s, 'limit=50')['up'], [])

    def test_route_table(self):
        self.assertIs(price_streaks.GET_ROUTES['/api/streaks'], price_streaks.get_streaks)


if __name__ == '__main__':
    unittest.main()
