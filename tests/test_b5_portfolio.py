import datetime as dt
import tempfile
import unittest
from unittest import mock
from pathlib import Path

from backend import b5_portfolio
from backend.store import Store, UTC

# TEST data only: hand-built rows, not market prices.


class B5Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.s = Store(Path(self.tmp.name) / 'folio.sqlite3')
        for sym in ('AAA', 'BBB'):
            self.s.save_instrument({'symbol': sym, 'name': sym + ' TEST', 'groups': [], 'status': 'watching', 'verified': True})

    def act(self, id, symbol, action, before, after, at, realized=None, fees=0.0):
        with self.s.db() as c:
            c.execute("INSERT INTO portfolio_activity(id,symbol,action,quantity,unit_price,fees,realized_pl,before_quantity,before_avg_cost,after_quantity,after_avg_cost,occurred_at,recorded_at,source)"
                      " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (id, symbol, action, abs(after - before), 1, fees, realized, before, 1, after, 1, at, at, 'test'))

    def test_empty_portfolio_is_empty_not_zero(self):
        r = b5_portfolio.get_portfolio(self.s, '')
        self.assertEqual(r['holdings'], [])
        self.assertIsNone(r['totals']['value'])
        self.assertIsNone(r['cash'])
        self.assertEqual(r['drift']['from'], None)

    def test_realized_fees_holding_start_month_change_and_drift(self):
        with self.s.db() as c:  # direct rows: save_position would also record an opening entry dated now
            c.execute("INSERT INTO positions VALUES('AAA',3,0.1,'2026-03-02'),('BBB',1,10,'2026-03-04')")
        self.act('1', 'AAA', 'buy', 0, 5, '2026-01-02T15:00:00+00:00', 0.0, 1.0)
        self.act('2', 'AAA', 'sell', 5, 0, '2026-02-02T15:00:00+00:00', 2.5, 0.5)
        self.act('3', 'AAA', 'buy', 0, 3, '2026-03-02T15:00:00+00:00', 0.0, 0.25)
        self.act('4', 'BBB', 'sell', 2, 1, '2026-03-03T15:00:00+00:00', -1.1, 0.0)
        self.act('5', 'BBB', 'adjustment', 1, 2, '2026-03-04T15:00:00+00:00', 1.1)  # reversal of trade 4
        with self.s.db() as c:
            c.execute("INSERT INTO trade_reversals VALUES('4','5','2026-03-04T15:00:00+00:00','')")
        self.s.put_bars('AAA', [{'date': '2026-02-27', 'close': 10, 'volume': 1}, {'date': '2026-03-10', 'close': 12, 'volume': 1}, {'date': '2026-03-20', 'close': 11, 'volume': 1}])
        self.s.put_bars('BBB', [{'date': '2026-02-27', 'close': 30, 'volume': 1}, {'date': '2026-03-20', 'close': 33, 'volume': 1}])
        with mock.patch('backend.insights.market_today', return_value=dt.date(2026, 3, 25)):
            r = b5_portfolio.get_portfolio(self.s, '')
        with mock.patch('backend.insights.market_today', return_value=dt.date(2026, 4, 1)):  # no April close yet: no 'this month' figure
            self.assertIsNone(b5_portfolio.get_portfolio(self.s, '')['holdings'][0]['month_change'])
        a, b = r['holdings']
        self.assertEqual((a['symbol'], a['realized'], a['fees'], a['buys'], a['sells']), ('AAA', 2.5, 1.75, 2, 1))
        self.assertEqual(a['first_held_at'], '2026-03-02T15:00:00+00:00')  # the current run, not the first buy
        self.assertEqual((a['cost'], a['value'], a['unrealized']), (0.3, 33.0, 32.7))
        self.assertEqual((a['month_start_date'], a['month_change']), ('2026-02-27', 3.0))
        self.assertEqual((b['realized'], b['sells'], b['fees']), (0.0, 0, 0.0))  # the reversed sell nets out
        self.assertEqual((r['drift']['from'], r['drift']['to']), ('2026-02-27', '2026-03-20'))
        self.assertAlmostEqual(a['weight_then'], 50.0)
        self.assertAlmostEqual(a['weight_now'], 50.0)
        self.assertEqual(r['totals']['realized'], 2.5)

    def test_unpriced_holding_stays_null(self):
        self.s.save_position({'symbol': 'AAA', 'quantity': 1, 'avg_cost': 5})
        r = b5_portfolio.get_portfolio(self.s, '')
        self.assertIsNone(r['holdings'][0]['value'])
        self.assertIsNone(r['totals']['unrealized'])
        with self.assertRaises(ValueError):
            b5_portfolio.get_portfolio(self.s, 'x=1')

    def test_alert_summary(self):
        now = dt.datetime.now(UTC)
        stamp = lambda h: (now - dt.timedelta(hours=h)).isoformat()
        with self.s.db() as c:
            for i in range(3):
                c.execute('INSERT INTO alerts(id,symbol,kind,title,body,url,created_at,read_at) VALUES(?,?,?,?,?,?,?,?)',
                          (f'a{i}', 'AAA', 'daily_move', 't', '', '', stamp(10 + i), stamp(10 + i - 1) if i else None))
            c.execute("INSERT INTO rules(id,kind,target_type,target,enabled,threshold) VALUES('r1','daily_move','all','',1,5),('r2','price_above','symbol','AAA',1,10)")
            c.execute("INSERT INTO alert_sources VALUES('a1','r1','daily move 5 · all companies')")
        r = b5_portfolio.get_alerts(self.s, '')
        self.assertEqual(len(r['created']), 3)
        self.assertEqual(r['repeats'][0]['count'], 3)
        self.assertEqual(r['unread']['count'], 1)
        self.assertEqual(r['read_minutes'], {'count': 2, 'median': 60.0})
        ids = [q['id'] for q in r['quiet_rules']]
        self.assertIn('r2', ids)
        self.assertNotIn('r1', ids)

    def test_quiet_rules_unknown_without_any_links(self):
        self.assertIsNone(b5_portfolio.get_alerts(self.s, '')['quiet_rules'])


if __name__ == '__main__':
    unittest.main()
