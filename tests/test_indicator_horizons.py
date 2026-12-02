import datetime as dt
import math
import statistics
import unittest
from backend.indicators import calculate

def bars(count):
 return [{'date':(dt.date(2026,1,1)+dt.timedelta(days=i)).isoformat(),'close':100+i,'high':101+i,'low':99+i,'volume':100} for i in range(count)]
class HorizonTests(unittest.TestCase):
 def test_return_periods_need_one_more_price_than_returns(self):
  self.assertIsNone(calculate(bars(21))['return21_pct'])
  self.assertAlmostEqual(calculate(bars(22))['return21_pct'],21.0)
  self.assertIsNone(calculate(bars(63))['return63_pct'])
  self.assertAlmostEqual(calculate(bars(64))['return63_pct'],63.0)
 def test_volatility_needs_twenty_actual_daily_returns(self):
  self.assertIsNone(calculate(bars(20))['volatility20_pct'])
  closes=[b['close'] for b in bars(21)]
  expected=statistics.stdev(math.log(b/a) for a,b in zip(closes,closes[1:]))*math.sqrt(252)*100
  self.assertAlmostEqual(calculate(bars(21))['volatility20_pct'],expected)
if __name__=='__main__':unittest.main()
