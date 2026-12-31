"""Read-only: up to five years of annual SEC figures for one company, from facts Folio already saved (GET /api/financials-annual?symbol=NVDA).

Every figure is a reported annual fact; a missing tag is None and listed under 'missing', never filled in from other tags.
Ratios use only the same fiscal year's own facts (growth and share change use the fiscal year about 12 months earlier)."""
import datetime as dt
import math

INPUTS = ('revenue', 'gross_profit', 'operating_income', 'net_income', 'operating_cash_flow', 'capital_expenditures',
          'stock_based_compensation', 'diluted_shares')
YEARS = 5
SPLIT_CHECK_PCT = 40.0  # a larger share-count change is more often a split than dilution or buybacks


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _pct(a, b):
    """a as a percent of b, or None when b is missing or not positive."""
    return round(a / b * 100, 2) if _num(a) and _num(b) and b > 0 else None


def annual_history(facts, years=YEARS):
    """Years oldest first, each {period_end, form, filed, values, missing, derived}. Facts are store.financial_facts rows."""
    by_end = {}
    for f in facts if isinstance(facts, list) else []:
        if not isinstance(f, dict) or f.get('period_type') != 'annual' or f.get('metric') not in INPUTS or str(f.get('form')).split('/')[0] not in ('10-K', '20-F', '40-F') or not _num(f.get('value')):
            continue
        year = by_end.setdefault(f['period_end'], {})
        old = year.get(f['metric'])
        if old is None or f['filed'] > old['filed']:
            year[f['metric']] = f
    ends = sorted(by_end)[-(years + 1):]  # one extra year at the front, for growth and share change only
    rows = []
    for end in ends:
        year = by_end[end]
        v = {m: (year[m]['value'] if m in year else None) for m in INPUTS}
        rows.append({'period_end': end, 'values': v, 'missing': [m for m in INPUTS if m not in year],
                     'filed': max((x['filed'] for x in year.values()), default=None),
                     'form': next((x['form'] for x in year.values()), None),
                     'source_urls': sorted({x['source_url'] for x in year.values() if x.get('source_url')})[:3]})
    out = []
    for i, row in enumerate(rows):
        if i == 0 and len(rows) > years:
            continue
        v, prev = row['values'], rows[i - 1] if i else None
        if prev and not 330 <= (dt.date.fromisoformat(row['period_end']) - dt.date.fromisoformat(prev['period_end'])).days <= 400:
            prev = None  # a skipped fiscal year: no growth across it
        pv = prev['values'] if prev else {}
        capex = v['capital_expenditures'] if _num(v['capital_expenditures']) and v['capital_expenditures'] >= 0 else None  # reported as a payment (positive)
        fcf = v['operating_cash_flow'] - capex if _num(v['operating_cash_flow']) and capex is not None else None
        change = round((v['diluted_shares'] / pv['diluted_shares'] - 1) * 100, 2) if _num(v['diluted_shares']) and _num(pv.get('diluted_shares')) and pv['diluted_shares'] > 0 else None
        out.append({**row, 'derived': {
            'revenue_growth_pct': round((v['revenue'] / pv['revenue'] - 1) * 100, 2) if _num(v['revenue']) and _num(pv.get('revenue')) and pv['revenue'] > 0 else None,
            'gross_margin_pct': _pct(v['gross_profit'], v['revenue']), 'operating_margin_pct': _pct(v['operating_income'], v['revenue']),
            'free_cash_flow': fcf, 'fcf_margin_pct': _pct(fcf, v['revenue']),
            'capex_pct_revenue': _pct(capex, v['revenue']), 'stock_comp_pct_revenue': _pct(v['stock_based_compensation'], v['revenue']),
            'share_change_pct': change, 'share_change_check_split': change is not None and abs(change) >= SPLIT_CHECK_PCT}})
    return out


def get_annual(store, query):
    from .insights import _args  # imported here: insights imports route modules for its route table
    symbol = _args(query, {'symbol'}).get('symbol', '').strip().upper()
    inst = store.instrument(symbol) if symbol else None
    if not inst:
        raise ValueError('Choose a company that is on your list')
    years = annual_history(store.financial_facts(symbol))
    return {'symbol': symbol, 'name': inst['name'], 'unit': 'USD', 'shares_unit': 'shares', 'years': years,
            'note': 'Reported annual SEC facts only. Free cash flow is operating cash flow minus capital expenditures from the same year. Share count is the weighted-average diluted figure; a change of 40% or more is more often a split than dilution.'}


GET_ROUTES = {'/api/financials-annual': get_annual}
