import tempfile
import unittest
from pathlib import Path

from backend import rounds2
from backend.store import Store


def bars(start_day, count):
    import datetime as dt
    d0 = dt.date.fromisoformat(start_day)
    return [{'date': (d0 + dt.timedelta(n)).isoformat(), 'close': 100 + n, 'volume': 1} for n in range(count)]


class StaleMoverCase(unittest.TestCase):
    def test_a_ticker_whose_history_stopped_earlier_is_not_a_current_mover(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = Store(Path(tmp) / 'folio.sqlite3')
            for sym in ('AAA', 'BBB'):
                s.save_instrument({'symbol': sym, 'name': sym, 'groups': [], 'status': 'watching', 'verified': True})
            s.put_bars('AAA', bars('2026-11-01', 23))  # ends 2026-11-23
            before = rounds2.movers(s, '5d')['unpriced']  # the store also holds seeded names with no bars
            s.put_bars('BBB', bars('2026-06-01', 23))  # ends 2026-06-23: months stale
            for window in ('5d', '1m'):
                out = rounds2.movers(s, window)
                symbols = [r['symbol'] for r in out['gainers'] + out['losers']]
                self.assertEqual(symbols, ['AAA'], window)
                self.assertEqual((out['as_of'], out['unpriced']), ('2026-11-23', before), window)  # BBB moves from "mover" to unpriced


class HeldCompanyCase(unittest.TestCase):
    def test_a_company_with_shares_cannot_be_left_unverified(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = Store(Path(tmp) / 'folio.sqlite3')
            s.save_instrument({'symbol': 'HELD', 'name': 'Held', 'groups': [], 'status': 'watching', 'verified': True})
            s.save_position({'symbol': 'HELD', 'quantity': 2, 'avg_cost': 10})
            for change in ({'verified': False}, {'status': 'unverified'}):
                with self.assertRaises(ValueError):
                    s.save_instrument({'symbol': 'HELD', 'name': 'Held', 'groups': [], 'status': 'watching', 'verified': True, **change})
            self.assertTrue(s.instrument('HELD')['verified'])


if __name__ == '__main__':
    unittest.main()
