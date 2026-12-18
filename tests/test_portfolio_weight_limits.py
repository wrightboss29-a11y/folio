import datetime as dt
import tempfile
import threading
import unittest
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from backend.server import Handler
from backend.store import Store


class PortfolioWeightLimitTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.store=Store(Path(self.temp.name)/'folio.sqlite3')
        for symbol in ('NVDA','MSFT'):
            self.store.save_instrument({'symbol':symbol,'name':symbol,'groups':['AI'],'status':'watching','verified':True})
        self.store.save_position({'symbol':'NVDA','quantity':1,'avg_cost':150})
        self.store.save_position({'symbol':'MSFT','quantity':3,'avg_cost':300})
        self.price_date=dt.datetime.now(ZoneInfo(self.store.settings()['timezone'])).date().isoformat()

    def bars(self,symbol,close,date=None):
        date=date or self.price_date
        with self.store.db() as conn:conn.execute('DELETE FROM bars WHERE symbol=?',(symbol,))
        self.store.put_bars(symbol,[{'date':date,'close':close,'open':close,'high':close,'low':close,'volume':100}])

    def test_limits_validate_and_return_configuration(self):
        self.store.save_portfolio_weight_limit({'symbol':'NVDA','max_weight_pct':30,'note':'Keep concentration bounded'})
        result=self.store.portfolio_weight_limits()
        self.assertEqual(result['items'][0]['max_weight_pct'],30)
        self.assertEqual(result['items'][0]['note'],'Keep concentration bounded')
        with self.assertRaisesRegex(ValueError,'confirmed active'):
            self.store.save_portfolio_weight_limit({'symbol':'UNKNOWN','max_weight_pct':25})
        with self.assertRaisesRegex(ValueError,'0.1|allowed range'):
            self.store.save_portfolio_weight_limit({'symbol':'NVDA','max_weight_pct':0})
        with self.assertRaisesRegex(ValueError,'100 percent'):
            self.store.save_portfolio_weight_limit({'symbol':'NVDA','max_weight_pct':101})

    def test_limit_save_rechecks_company_confirmation_in_the_write_transaction(self):
        # Held companies cannot be marked unverified through save_instrument, so simulate a change that lands between checks.
        with self.store.db() as c:c.execute("UPDATE instruments SET status='unverified',verified=0 WHERE symbol='NVDA'")
        with self.assertRaisesRegex(ValueError,'confirmed active'):
            self.store.save_portfolio_weight_limit({'symbol':'NVDA','max_weight_pct':25})
        self.assertEqual(self.store.portfolio_weight_limits()['items'],[])

    def test_complete_aligned_prices_create_one_transition_alert_and_history(self):
        self.store.save_portfolio_weight_limit({'symbol':'NVDA','max_weight_pct':30})
        self.store.save_portfolio_weight_limit({'symbol':'MSFT','max_weight_pct':70})
        self.bars('NVDA',200);self.bars('MSFT',100)
        first=self.store.evaluate_portfolio_weight_limits()
        self.assertEqual(first['status'],'checked')
        weights={item['symbol']:item for item in first['items']}
        self.assertAlmostEqual(weights['NVDA']['weight_pct'],40)
        self.assertTrue(weights['NVDA']['breached']);self.assertFalse(weights['MSFT']['breached'])
        self.store.evaluate_portfolio_weight_limits()
        alerts=self.store.rows("SELECT * FROM alerts WHERE kind='portfolio_weight_limit'")
        self.assertEqual(len(alerts),1)
        self.assertIn('not a trade instruction',alerts[0]['body'])
        breaches=self.store.portfolio_weight_limits()['recent_breaches']
        self.assertEqual([item['symbol'] for item in breaches],['NVDA'])

    def test_missing_unaligned_and_stale_prices_suppress_weight_alerts(self):
        self.store.save_portfolio_weight_limit({'symbol':'NVDA','max_weight_pct':10})
        self.bars('NVDA',100)
        self.assertEqual(self.store.evaluate_portfolio_weight_limits()['status'],'incomplete_prices')
        yesterday=(dt.date.fromisoformat(self.price_date)-dt.timedelta(days=1)).isoformat()
        self.bars('MSFT',100,yesterday)
        self.assertEqual(self.store.evaluate_portfolio_weight_limits()['status'],'unaligned_prices')
        old=(dt.date.fromisoformat(self.price_date)-dt.timedelta(days=7)).isoformat()
        self.bars('NVDA',100,old);self.bars('MSFT',100,old)
        self.assertEqual(self.store.evaluate_portfolio_weight_limits()['status'],'stale_prices')
        self.assertEqual(self.store.rows("SELECT id FROM alerts WHERE kind='portfolio_weight_limit'"),[])

    def test_weight_evaluation_serializes_cross_process_price_updates(self):
        self.store.save_portfolio_weight_limit({'symbol':'NVDA','max_weight_pct':50})
        self.bars('NVDA',200);self.bars('MSFT',100)
        other=Store(self.store.path);started=threading.Event();finished=threading.Event();errors=[]

        def revise_price():
            try:
                started.set()
                other.put_bars('NVDA',[{'date':self.price_date,'close':400,'open':400,'high':400,'low':400,'volume':100}])
            except Exception as error:errors.append(error)
            finally:finished.set()

        class InterleavingConnection:
            def __init__(self,connection):self.connection=connection;self.launched=False
            def execute(self,query,args=()):
                cursor=self.connection.execute(query,args)
                if not self.launched and query.startswith('SELECT * FROM portfolio_weight_limits'):
                    self.launched=True;threading.Thread(target=revise_price,daemon=True).start()
                    if not started.wait(1):raise AssertionError('Concurrent price writer did not start')
                return cursor
            def executemany(self,query,rows):return self.connection.executemany(query,rows)

        class InterleavingStore:
            def __init__(self,store):self.store=store
            @contextmanager
            def db(self):
                with self.store.db() as connection:yield InterleavingConnection(connection)

        result=Store.evaluate_portfolio_weight_limits(InterleavingStore(self.store))
        self.assertTrue(finished.wait(3));self.assertFalse(errors,errors)
        self.assertEqual(result['items'][0]['weight_pct'],40)
        self.assertFalse(result['items'][0]['breached'])
        self.assertEqual(self.store.rows('SELECT close FROM bars WHERE symbol=?',('NVDA',))[0]['close'],400)
        self.assertEqual(self.store.rows("SELECT id FROM alerts WHERE kind='portfolio_weight_limit'"),[])

    def test_risk_limit_http_routes_cover_read_save_and_delete(self):
        output=[];wake=threading.Event()
        handler=object.__new__(Handler)
        handler.server=SimpleNamespace(app=SimpleNamespace(store=self.store,collector=SimpleNamespace(wake=wake)))
        handler.origin_allowed=lambda:True;handler.authorized=lambda:True
        handler.send=lambda status,data=None,headers=None:output.append((status,data))
        handler.path='/api/portfolio/risk-limits';handler.body=lambda:{'symbol':'NVDA','max_weight_pct':25}
        handler.do_POST();self.assertEqual(output[-1][0],200);self.assertEqual(output[-1][1]['result']['status'],'incomplete_prices');self.assertTrue(wake.is_set())
        handler.path='/api/portfolio/risk-limits';handler.do_GET();self.assertEqual(output[-1][1]['items'][0]['max_weight_pct'],25)
        handler.path='/api/portfolio/risk-limits/NVDA';handler.do_DELETE();self.assertEqual(output[-1][0],200)
        self.assertEqual(self.store.portfolio_weight_limits()['items'],[])


if __name__=='__main__':unittest.main()
