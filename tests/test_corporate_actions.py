import datetime as dt
import tempfile
import unittest
from pathlib import Path

from backend import corporate_actions as ca
from backend.store import Store

TODAY = dt.date.today()


def day(n):
    return (TODAY + dt.timedelta(days=n)).isoformat()


class Parse(unittest.TestCase):
    def test_drops_rows_without_a_valid_date_or_amount(self):
        data = {'results': [{'ex_dividend_date': '2026-03-02', 'cash_amount': 0.25, 'pay_date': '2026-03-20', 'frequency': 4},
                            {'ex_dividend_date': 'bad', 'cash_amount': 1}, {'ex_dividend_date': '2026-03-02', 'cash_amount': 0}, 'x']}
        rows = ca.parse('dividend', data)
        self.assertEqual([(r['event_date'], r['amount'], r['pay_date'], r['frequency']) for r in rows], [('2026-03-02', 0.25, '2026-03-20', 4)])
        self.assertEqual(ca.parse('split', {'results': [{'execution_date': '2026-03-02', 'split_from': 1, 'split_to': 10}, {'execution_date': '2026-03-03'}]}),
                         [{'event_date': '2026-03-02', 'split_from': 1.0, 'split_to': 10.0}])
        self.assertEqual(ca.parse('dividend', None), [])


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.s = Store(Path(self.tmp.name) / 'test.sqlite3')

    def hold(self, symbol, qty):
        self.s.save_instrument({'symbol': symbol, 'name': symbol + ' Inc', 'groups': [], 'status': 'watching', 'verified': True})
        self.s.save_position({'symbol': symbol, 'quantity': qty, 'avg_cost': 10})

    def bars(self, symbol, pairs):
        self.s.put_bars(symbol, [{'date': d, 'close': c, 'volume': 1} for d, c in pairs])


class Fetch(Base):
    def test_one_request_per_call_and_no_key_means_none(self):
        self.hold('AAA', 10)
        calls = []

        def fake(url, headers=None):
            calls.append((url, headers))
            return {'results': [{'ex_dividend_date': day(5), 'cash_amount': 0.5, 'pay_date': day(20)}]} if 'dividends' in url else {'results': []}
        self.assertFalse(ca.fetch_one(self.s, '', fake))
        self.assertEqual(calls, [])
        self.assertTrue(ca.fetch_one(self.s, 'K', fake))
        self.assertEqual(len(calls), 1)
        self.assertIn('/stocks/v1/dividends?ticker=AAA', calls[0][0])
        self.assertIn('sort=ex_dividend_date.desc', calls[0][0])
        self.assertNotIn('order=', calls[0][0])
        self.assertEqual(calls[0][1], {'Authorization': 'Bearer K'})
        self.assertTrue(ca.fetch_one(self.s, 'K', fake))
        self.assertIn('/stocks/v1/splits?', calls[1][0])
        self.assertIn('sort=execution_date.desc', calls[1][0])
        self.assertFalse(ca.fetch_one(self.s, 'K', fake))  # both fresh; nothing due
        self.assertEqual(len(calls), 2)

    def test_failure_is_recorded_and_not_retried_at_once(self):
        self.hold('AAA', 10)

        def boom(url, headers=None):
            raise OSError('offline')
        self.assertTrue(ca.fetch_one(self.s, 'K', boom))
        self.assertEqual(self.s.rows("SELECT status FROM sources WHERE id='corp-dividend:AAA'")[0]['status'], 'error')
        self.assertTrue(ca.fetch_one(self.s, 'K', boom))  # moves on to the splits request
        self.assertFalse(ca.fetch_one(self.s, 'K', boom))  # both failed within the hour


class Calendar(Base):
    def put(self, **r):
        ca.ensure_table(self.s)
        with self.s.db() as c:
            c.execute("INSERT INTO corporate_actions(kind,symbol,event_date,amount,pay_date,split_from,split_to,fetched_at) VALUES(?,?,?,?,?,?,?,'t')",
                      (r['kind'], r['symbol'], r['date'], r.get('amount'), r.get('pay'), r.get('f'), r.get('t')))

    def test_expected_amount_uses_today_shares_and_only_held_names(self):
        self.hold('AAA', 40)
        self.put(kind='dividend', symbol='AAA', date=day(10), amount=0.25, pay=day(25))
        self.put(kind='dividend', symbol='ZZZ', date=day(10), amount=1, pay=day(25))  # not held
        out = ca.get_calendar(self.s, '')
        self.assertEqual([(u['symbol'], u['expected'], u['shares']) for u in out['upcoming']], [('AAA', 10.0, 40)])

    def test_recent_dividend_matches_recorded_cash_only_when_present(self):
        self.hold('AAA', 40)
        self.put(kind='dividend', symbol='AAA', date=day(-30), amount=0.25, pay=day(-15))
        self.put(kind='dividend', symbol='AAA', date=day(-60), amount=0.25, pay=day(-45))
        with self.s.db() as c:  # the API refuses dates before the ledger began, so insert one dated row for the match test
            c.execute("INSERT INTO portfolio_cash_activity(id,kind,amount,balance_after,symbol,occurred_at,recorded_at,note) VALUES('c1','dividend',10,10,'AAA',?,'t','')", (day(-14) + 'T12:00:00+00:00',))
        before = self.s.rows('SELECT COUNT(*) n FROM portfolio_cash_activity')[0]['n']
        out = ca.get_calendar(self.s, '')
        self.assertEqual([(r['ex_date'], r['recorded'], r['recorded_amount']) for r in out['recent']], [(day(-30), True, 10), (day(-60), False, None)])
        self.assertEqual(self.s.rows('SELECT COUNT(*) n FROM portfolio_cash_activity')[0]['n'], before)

    def test_split_check_flags_an_unadjusted_drop(self):
        self.hold('AAA', 1)
        self.hold('BBB', 1)
        self.hold('CCC', 1)
        self.put(kind='split', symbol='AAA', date=day(-10), f=1, t=10)
        self.put(kind='split', symbol='BBB', date=day(-10), f=1, t=10)
        self.put(kind='split', symbol='CCC', date=day(-10), f=1, t=10)
        self.bars('AAA', [(day(-11), 1000), (day(-10), 100)])  # raw prices fell tenfold
        self.bars('BBB', [(day(-11), 100), (day(-10), 101)])  # adjusted history
        self.bars('CCC', [(day(-30), 100)])  # nothing near the split
        got = {s['symbol']: s['status'] for s in ca.get_calendar(self.s, '')['splits']}
        self.assertEqual(got, {'AAA': 'unadjusted', 'BBB': 'ok', 'CCC': 'no_prices'})

    def test_stock_dividend_ratio_near_one_is_not_flagged(self):
        self.hold('AAA', 1)
        self.put(kind='split', symbol='AAA', date=day(-10), f=1, t=1.027)
        self.bars('AAA', [(day(-11), 100), (day(-10), 97.4)])  # an ordinary down day that happens to match 1/1.027
        self.assertEqual(ca.get_calendar(self.s, '')['splits'][0]['status'], 'too_small')

    def test_empty_and_bad_query(self):
        self.assertEqual(ca.get_calendar(self.s, '')['reason'], 'no_positions')
        self.hold('AAA', 1)
        self.assertEqual(ca.get_calendar(self.s, '')['reason'], 'nothing_saved')
        with self.assertRaises(ValueError):
            ca.get_calendar(self.s, 'x=1')


if __name__ == '__main__':
    unittest.main()
