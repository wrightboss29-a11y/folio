import tempfile
import unittest
from pathlib import Path

from backend.financials import normalize_companyfacts
from backend.financials_annual import annual_history, get_annual
from backend.store import Store

# Hand-built test facts, not filings.


def fact(metric, end, value, filed=None, form='10-K'):
    return {'metric': metric, 'period_end': end, 'period_type': 'annual', 'value': value, 'filed': filed or end[:4] + '-12-31', 'form': form, 'source_url': 'https://www.sec.gov/x'}


def year(end, **values):
    return [fact(m, end, v) for m, v in values.items()]


class AnnualCase(unittest.TestCase):
    def test_ratios_use_the_same_year_and_growth_uses_the_year_before(self):
        facts = (year('2023-12-31', revenue=100, gross_profit=60, operating_income=20, operating_cash_flow=30, capital_expenditures=10, stock_based_compensation=5, diluted_shares=1000, net_income=15)
                 + year('2024-12-31', revenue=150, gross_profit=90, operating_income=45, operating_cash_flow=60, capital_expenditures=15, stock_based_compensation=9, diluted_shares=1020, net_income=30))
        rows = annual_history(facts, years=1)
        self.assertEqual([r['period_end'] for r in rows], ['2024-12-31'])  # the 2023 year only feeds growth and share change
        d = rows[0]['derived']
        self.assertEqual((d['revenue_growth_pct'], d['gross_margin_pct'], d['operating_margin_pct']), (50.0, 60.0, 30.0))
        self.assertEqual((d['free_cash_flow'], d['fcf_margin_pct'], d['capex_pct_revenue'], d['stock_comp_pct_revenue']), (45, 30.0, 10.0, 6.0))
        self.assertEqual((d['share_change_pct'], d['share_change_check_split']), (2.0, False))
        self.assertEqual(rows[0]['missing'], [])

    def test_missing_tag_is_none_and_listed_never_derived_from_others(self):
        rows = annual_history(year('2023-12-31', revenue=100, operating_income=20) + year('2024-12-31', revenue=110, operating_income=22, operating_cash_flow=30), years=5)
        d = rows[-1]['derived']
        self.assertIsNone(d['gross_margin_pct'])  # no gross_profit reported: not computed as revenue minus anything
        self.assertIsNone(d['free_cash_flow'])  # no capex
        self.assertIsNone(d['share_change_pct'])
        self.assertIn('gross_profit', rows[-1]['missing'])
        self.assertEqual(rows[0]['derived']['revenue_growth_pct'], None)  # first year has no prior
        self.assertEqual(rows[-1]['derived']['revenue_growth_pct'], 10.0)

    def test_skipped_fiscal_year_breaks_growth_and_split_sized_change_is_flagged(self):
        rows = annual_history(year('2021-12-31', revenue=100, diluted_shares=100) + year('2023-12-31', revenue=200, diluted_shares=1000), years=5)
        self.assertIsNone(rows[-1]['derived']['revenue_growth_pct'])
        rows = annual_history(year('2023-12-31', diluted_shares=100) + year('2024-12-31', diluted_shares=1000), years=5)
        self.assertEqual((rows[-1]['derived']['share_change_pct'], rows[-1]['derived']['share_change_check_split']), (900.0, True))

    def test_later_filing_wins_for_a_restated_year_and_only_five_years_shown(self):
        facts = [fact('revenue', f'{y}-12-31', 100 + y - 2018) for y in range(2018, 2026)] + [fact('revenue', '2025-12-31', 999, filed='2027-02-01', form='10-K/A')]
        rows = annual_history(facts)
        self.assertEqual([r['period_end'][:4] for r in rows], ['2021', '2022', '2023', '2024', '2025'])
        self.assertEqual(rows[-1]['values']['revenue'], 999)
        self.assertEqual(rows[-1]['form'], '10-K/A')
        self.assertEqual(annual_history([]), [])
        self.assertEqual(annual_history(None), [])
        self.assertEqual(annual_history([fact('revenue', '2024-12-31', float('nan')), {**fact('revenue', '2024-12-31', 5), 'period_type': 'quarter'}]), [])

    def test_new_tags_are_read_from_companyfacts_and_saved(self):
        def e(val, accn='0000000000-25-000001'):
            return {'val': val, 'start': '2024-01-01', 'end': '2024-12-31', 'form': '10-K', 'filed': '2025-02-01', 'accn': accn}
        payload = {'facts': {'us-gaap': {'GrossProfit': {'units': {'USD': [e(60)]}}, 'ShareBasedCompensation': {'units': {'USD': [e(5)]}},
                                         'WeightedAverageNumberOfDilutedSharesOutstanding': {'units': {'shares': [e(1000)]}}}}}
        facts = normalize_companyfacts('AAA', '1', payload)
        self.assertEqual({f['metric'] for f in facts}, {'gross_profit', 'stock_based_compensation', 'diluted_shares'})
        with tempfile.TemporaryDirectory() as tmp:
            s = Store(Path(tmp) / 'test.sqlite3')
            s.save_instrument({'symbol': 'AAA', 'name': 'AAA Inc', 'groups': [], 'status': 'watching', 'verified': True})
            s.put_financial_facts('AAA', facts)
            out = get_annual(s, 'symbol=aaa')
            self.assertEqual(out['years'][0]['values']['gross_profit'], 60)
            self.assertEqual(out['years'][0]['values']['diluted_shares'], 1000)
            for bad in ('', 'symbol=ZZZ', 'symbol=AAA&x=1'):
                with self.assertRaises(ValueError, msg=bad):
                    get_annual(s, bad)


if __name__ == '__main__':
    unittest.main()
