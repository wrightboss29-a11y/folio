import unittest

from backend.financials import normalize_companyfacts, trailing_four_quarter_totals, summarize_financial_fact_coverage
from backend.store import Store
import tempfile


def entry(val, start, end, filed='2026-05-01', form='10-Q', accn='0001045810-26-000001'):
    out={'val':val,'end':end,'filed':filed,'form':form,'accn':accn}
    if start:out['start']=start
    return out


class FinancialFactsTests(unittest.TestCase):
    def test_coverage_counts_zero_and_collapses_amendments(self):
        row={'metric':'revenue','period_type':'quarter','period_end':'2026-03-31','filed':'2026-05-01','value':0,'form':'10-Q'}
        result=summarize_financial_fact_coverage([row,{**row,'filed':'2026-05-20','form':'10-Q/A'},{**row,'period_end':'2026-06-30','value':float('nan')}])
        revenue=result['quarter']['items'][0]
        self.assertEqual(revenue['period_count'],1);self.assertEqual(revenue['latest_form'],'10-Q/A')
        self.assertEqual(result['quarter']['metrics_with_data'],1)
        self.assertEqual(result['instant']['items'][0]['status'],'no_standard_tag_data')

    def test_trailing_totals_require_four_contiguous_same_unit_quarters(self):
        periods=[('2025-01-01','2025-03-31'),('2025-04-01','2025-06-30'),('2025-07-01','2025-09-30'),('2025-10-01','2025-12-31')]
        rows=[{'metric':'revenue','period_type':'quarter','period_start':start,'period_end':end,'filed':'2026-02-01','accession':str(i),'unit':'USD','value':100+i,'source_url':'https://www.sec.gov/'} for i,(start,end) in enumerate(periods)]
        result=trailing_four_quarter_totals(rows)[0]
        self.assertEqual(result['status'],'available');self.assertEqual(result['total'],406);self.assertEqual(len(result['quarters']),4)
        amended={**rows[-1],'filed':'2026-03-01','value':200}
        self.assertEqual(trailing_four_quarter_totals(rows+[amended])[0]['total'],503)
        self.assertEqual(trailing_four_quarter_totals(rows[:-1])[0]['status'],'insufficient_history')
        self.assertEqual(trailing_four_quarter_totals(rows[:-1]+[{**rows[-1],'unit':'EUR'}])[0]['status'],'unit_mismatch')
        self.assertEqual(trailing_four_quarter_totals(rows[:-1]+[{**rows[-1],'period_start':'2025-10-20'}])[0]['status'],'period_gap')

    def test_normalizes_quarters_annuals_and_instant_facts(self):
        payload={'facts':{'us-gaap':{
            'RevenueFromContractWithCustomerExcludingAssessedTax':{'units':{'USD':[
                entry(100,'2026-01-01','2026-03-31'),
                entry(220,'2026-01-01','2026-06-30'),
                entry(400,'2025-01-01','2025-12-31',form='10-K',accn='0001045810-26-000010'),
            ]}},
            'OperatingIncomeLoss':{'units':{'USD':[entry(-12,'2026-01-01','2026-03-31')]}},
            'CashAndCashEquivalentsAtCarryingValue':{'units':{'USD':[entry(900,None,'2026-03-31')]}},
        }}}
        result=normalize_companyfacts('NVDA','0001045810',payload)
        by=(lambda metric,kind:[f for f in result if f['metric']==metric and f['period_type']==kind])
        self.assertEqual([f['value'] for f in by('revenue','quarter')],[100])
        self.assertEqual([f['value'] for f in by('revenue','annual')],[400])
        self.assertEqual(by('cash_and_equivalents','instant')[0]['value'],900)
        self.assertEqual(by('operating_income','quarter')[0]['value'],-12)
        self.assertTrue(by('revenue','quarter')[0]['source_url'].endswith('/000104581026000001/0001045810-26-000001.txt'))

    def test_latest_amendment_wins_and_rejects_custom_or_wrong_units(self):
        payload={'facts':{'us-gaap':{'NetIncomeLoss':{'units':{'USD':[
            entry(50,'2026-01-01','2026-03-31',filed='2026-05-01'),
            entry(47,'2026-01-01','2026-03-31',filed='2026-05-20',form='10-Q/A',accn='0001045810-26-000099'),
        ]},'shares':[entry(200,'2026-01-01','2026-03-31')] }},
            'custom':{'NetIncomeLoss':{'units':{'USD':[entry(900,'2026-01-01','2026-03-31')]}}}}}
        result=normalize_companyfacts('NVDA','0001045810',payload)
        self.assertEqual(len(result),1)
        self.assertEqual(result[0]['value'],47)
        self.assertEqual(result[0]['form'],'10-Q/A')

    def test_newest_filing_wins_regardless_of_input_order(self):
        older=entry(50,'2026-01-01','2026-03-31',filed='2026-05-01')
        newer=entry(47,'2026-01-01','2026-03-31',filed='2026-05-20',form='10-Q/A',accn='0001045810-26-000099')
        for rows in ([older,newer],[newer,older]):
            payload={'facts':{'us-gaap':{'NetIncomeLoss':{'units':{'USD':rows}}}}}
            result=normalize_companyfacts('NVDA','0001045810',payload)
            self.assertEqual(result[0]['value'],47)
            self.assertEqual(result[0]['filed'],'2026-05-20')

    def test_store_upserts_facts_by_period_and_returns_fresh_value(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(tmp+'/facts.sqlite3')
            store.save_instrument({'symbol':'NVDA','name':'NVIDIA','groups':[],'verified':True,'status':'watching'})
            fact={'symbol':'NVDA','metric':'revenue','period_end':'2026-03-31','period_type':'quarter','period_start':'2026-01-01','filed':'2026-05-01','form':'10-Q','value':100,'unit':'USD','tag':'Revenue','accession':'0001045810-26-000001','source_url':'https://www.sec.gov/'}
            store.put_financial_facts('NVDA',[fact])
            store.put_financial_facts('NVDA',[{**fact,'value':105,'filed':'2026-05-20','form':'10-Q/A'}])
            rows=store.financial_facts('NVDA')
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]['value'],105)
            self.assertEqual(rows[0]['form'],'10-Q/A')


if __name__=='__main__':
    unittest.main()
