import tempfile
import unittest
from pathlib import Path

from backend import real_return as rr
from backend.store import Store


class Math(unittest.TestCase):
    def test_twr_ignores_the_deposit_and_mwr_weights_it(self):
        # 100 grows 10% to 110, 100 is added (210), then 10% more to 231.
        values = [('2025-01-01', 100.0), ('2026-01-01', 210.0), ('2027-01-01', 231.0)]
        flows = {'2026-01-01': 100.0}
        self.assertAlmostEqual(rr.twr_pct(values, flows), 21.0)
        # -100 at t0, -100 at one year, +231 at two years has a yearly rate of exactly 10%, so 21% over the span.
        self.assertAlmostEqual(rr.mwr_period_pct(values, flows), 21.0, places=4)

    def test_a_flow_on_a_skipped_date_lands_in_the_next_valued_date(self):
        values = [('2026-01-01', 100.0), ('2026-01-03', 220.0)]
        self.assertAlmostEqual(rr.twr_pct(values, {'2026-01-02': 100.0}), 20.0)

    def test_mwr_is_none_without_a_sign_change(self):
        self.assertIsNone(rr.mwr_period_pct([('2026-01-01', 100.0), ('2026-01-01', 100.0)], {}))


class Route(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.s = Store(Path(self.tmp.name) / 'test.sqlite3')
        self.s.save_instrument({'symbol': 'AAA', 'name': 'AAA Inc', 'groups': [], 'status': 'watching', 'verified': True})
        self.s.put_bars('AAA', [{'date': d, 'close': c, 'volume': 1} for d, c in (('2026-01-02', 100), ('2026-01-05', 110), ('2026-01-06', 121))])
        self.s.put_bars('SPY', [{'date': d, 'close': c, 'volume': 1} for d, c in (('2026-01-02', 400), ('2026-01-05', 404), ('2026-01-06', 408))])
        with self.s.db() as c:
            c.execute("INSERT OR REPLACE INTO portfolio_activity_state VALUES(1,'2026-01-01T00:00:00+00:00')")
            c.execute("INSERT OR REPLACE INTO portfolio_cash_state VALUES(1,'2026-01-01T00:00:00+00:00')")

    def act(self, id, action, qty, after, day):
        with self.s.db() as c:
            c.execute("INSERT INTO portfolio_activity(id,symbol,action,quantity,unit_price,fees,before_quantity,before_avg_cost,after_quantity,after_avg_cost,occurred_at,recorded_at,source)"
                      " VALUES(?,?,?,?,100,0,0,0,?,100,?,'t','test')", (id, 'AAA', action, qty, after, day + 'T15:00:00+00:00'))

    def cash(self, id, kind, amount, balance, day, related=None):
        with self.s.db() as c:
            c.execute("INSERT INTO portfolio_cash_activity(id,kind,amount,balance_after,related_activity_id,occurred_at,recorded_at) VALUES(?,?,?,?,?,?,'t')",
                      (id, kind, amount, balance, related, day + 'T14:00:00+00:00'))

    def build(self):
        self.cash('d1', 'deposit', 1000, 1000, '2026-01-02')
        self.act('b1', 'buy', 10, 10, '2026-01-02')
        self.cash('t1', 'trade_buy', -1000, 0, '2026-01-02', related='b1')
        self.cash('d2', 'deposit', 1100, 1100, '2026-01-05')

    def test_hand_computed_twr_with_a_mid_period_deposit(self):
        self.build()
        out = rr.get_real_return(self.s, '')
        self.assertNotIn('reason', out)
        # 1000 -> 1100 (+10%) before the 1100 deposit, then 2200 -> 2310 (+5%): 1.1 * 1.05 - 1 = 15.5%
        self.assertAlmostEqual(out['twr_pct'], 15.5)
        self.assertAlmostEqual(out['spy_pct'], 2.0)
        self.assertEqual((out['start'], out['end'], out['sessions'], out['deposits']), ('2026-01-02', '2026-01-06', 3, 2100.0))
        self.assertIsNotNone(out['mwr_pct'])

    def test_a_missing_close_skips_that_date_instead_of_filling_it(self):
        self.build()
        with self.s.db() as c:
            c.execute("DELETE FROM bars WHERE symbol='AAA' AND date='2026-01-05'")
        out = rr.get_real_return(self.s, '')
        self.assertEqual((out['sessions'], out['skipped_dates']), (2, 1))
        self.assertAlmostEqual(out['twr_pct'], 21.0)  # (2310 - 1100 deposit) / 1000 - 1

    def test_a_reversed_deposit_is_neither_money_in_nor_a_loss(self):
        self.build()
        self.cash('d3', 'deposit', 10000, 11100, '2026-01-05')
        self.cash('r3', 'adjustment', -10000, 1100, '2026-01-06')
        with self.s.db() as c:
            c.execute("INSERT INTO portfolio_cash_reversals VALUES('d3','r3','t')")
        self.assertAlmostEqual(rr.get_real_return(self.s, '')['twr_pct'], 15.5)

    def test_backdated_entries_count_from_their_own_date(self):
        self.build()
        self.cash('d4', 'deposit', 500, 2600, '2026-01-02')  # entered last, dated first
        out = rr.get_real_return(self.s, '')
        self.assertAlmostEqual(out['twr_pct'], ((1600 / 1500) * ((2810 - 0) / 2700) - 1) * 100)

    def test_no_return_when_a_deposit_is_missing(self):
        self.act('b1', 'buy', 10, 10, '2026-01-02')
        self.cash('t1', 'trade_buy', -1000, -1000, '2026-01-02', related='b1')
        self.assertEqual(rr.get_real_return(self.s, '')['reason'], 'negative_cash')

    def test_refuses_when_the_records_cannot_be_trusted(self):
        self.assertEqual(rr.get_real_return(self.s, '')['reason'], 'no_trades')
        self.cash('d1', 'deposit', 1000, 1000, '2026-01-02')
        self.act('b1', 'buy', 10, 10, '2026-01-02')
        self.assertEqual(rr.get_real_return(self.s, '')['reason'], 'trade_without_cash')
        self.cash('t1', 'trade_buy', -1000, 0, '2026-01-02', related='b1')
        self.act('a1', 'adjustment', 1, 11, '2026-01-05')
        self.assertEqual(rr.get_real_return(self.s, '')['reason'], 'adjustment_in_window')

    def test_no_ledger_and_bad_query(self):
        with self.s.db() as c:
            c.execute('DELETE FROM portfolio_cash_state')
        self.assertEqual(rr.get_real_return(self.s, '')['reason'], 'no_ledger')
        with self.assertRaises(ValueError):
            rr.get_real_return(self.s, 'x=1')


if __name__ == '__main__':
    unittest.main()
