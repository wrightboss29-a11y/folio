"""Normalize a small set of reported SEC XBRL facts without estimating missing values."""
import datetime as dt
import math


METRICS = {
    'revenue': {'tags': ('RevenueFromContractWithCustomerExcludingAssessedTax', 'SalesRevenueNet', 'Revenues', 'Revenue'), 'units': {'USD'}, 'kind': 'duration'},
    'operating_income': {'tags': ('OperatingIncomeLoss', 'ProfitLossFromOperatingActivities'), 'units': {'USD'}, 'kind': 'duration'},
    'net_income': {'tags': ('NetIncomeLoss', 'ProfitLoss'), 'units': {'USD'}, 'kind': 'duration'},
    'diluted_eps': {'tags': ('EarningsPerShareDiluted', 'DilutedEarningsPerShare'), 'units': {'USD/shares', 'USD / shares'}, 'kind': 'duration'},
    'operating_cash_flow': {'tags': ('NetCashProvidedByUsedInOperatingActivities', 'CashFlowsFromUsedInOperatingActivities'), 'units': {'USD'}, 'kind': 'duration'},
    'capital_expenditures': {'tags': ('PaymentsToAcquirePropertyPlantAndEquipment', 'PaymentsToAcquireProductiveAssets', 'PurchaseOfPropertyPlantAndEquipment'), 'units': {'USD'}, 'kind': 'duration'},
    'cash_and_equivalents': {'tags': ('CashAndCashEquivalentsAtCarryingValue', 'CashAndCashEquivalents'), 'units': {'USD'}, 'kind': 'instant'},
    'short_term_debt': {'tags': ('LongTermDebtCurrent', 'ShortTermBorrowings', 'CurrentBorrowings'), 'units': {'USD'}, 'kind': 'instant'},
    'long_term_debt': {'tags': ('LongTermDebtNoncurrent', 'LongTermDebt', 'NoncurrentBorrowings'), 'units': {'USD'}, 'kind': 'instant'},
    'total_assets': {'tags': ('Assets', 'AssetsTotal'), 'units': {'USD'}, 'kind': 'instant'},
    'shareholders_equity': {'tags': ('StockholdersEquity', 'StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest', 'Equity'), 'units': {'USD'}, 'kind': 'instant'},
}
ALLOWED_FORMS = {'10-Q', '10-Q/A', '10-K', '10-K/A', '20-F', '20-F/A', '40-F', '40-F/A', '6-K', '6-K/A'}


def _duration(start, end):
    return (dt.date.fromisoformat(end) - dt.date.fromisoformat(start)).days + 1


def _period(start, end, kind):
    if kind == 'instant':
        return 'instant' if not start else None
    if not start:
        return None
    try:
        days = _duration(start, end)
    except (ValueError, TypeError):
        return None
    if 70 <= days <= 110:
        return 'quarter'
    if 330 <= days <= 400:
        return 'annual'
    return None


def _filing_url(cik, accession):
    if not str(cik).isdigit() or not isinstance(accession, str) or not accession or not accession.replace('-', '').isdigit():
        return ''
    return f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession.replace('-', '')}/{accession}.txt"


def normalize_companyfacts(symbol, cik, payload):
    """Return latest filed, standard-taxonomy facts per metric/period.

    Companyfacts can contain several tags, units, comparative repetitions, and
    year-to-date durations. Select a documented metric's first matching tag,
    require a conventional quarter/year duration, and prefer the latest filing.
    """
    facts = payload.get('facts', {}) if isinstance(payload, dict) else {}
    candidates = {}
    for metric, spec in METRICS.items():
        for priority, tag in enumerate(spec['tags']):
            found = None
            for taxonomy in ('us-gaap', 'ifrs-full'):
                fact = facts.get(taxonomy, {}).get(tag)
                if not isinstance(fact, dict):
                    continue
                for unit, entries in fact.get('units', {}).items():
                    if unit not in spec['units'] or not isinstance(entries, list):
                        continue
                    for entry in entries:
                        if not isinstance(entry, dict) or entry.get('form') not in ALLOWED_FORMS:
                            continue
                        end = entry.get('end')
                        start = entry.get('start')
                        period = _period(start, end, spec['kind']) if isinstance(end, str) else None
                        if not period:
                            continue
                        value = entry.get('val')
                        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                            continue
                        filed = entry.get('filed')
                        accession = entry.get('accn')
                        if not isinstance(filed, str) or not isinstance(accession, str):
                            continue
                        record = {'symbol': symbol, 'metric': metric, 'period_end': end, 'period_type': period,
                                  'period_start': start or '', 'filed': filed, 'form': entry['form'], 'value': float(value),
                                  'unit': unit, 'tag': tag, 'accession': accession,
                                  'source_url': _filing_url(cik, accession)}
                        key = (metric, period, end)
                        rank = (priority, filed, accession)
                        if key not in candidates or rank[0] < candidates[key][0][0] or (rank[0] == candidates[key][0][0] and rank[1:] > candidates[key][0][1:]):
                            candidates[key] = (rank, record)
                        found = True
                if found:
                    break
    return [record for _, record in sorted(candidates.values(), key=lambda pair: (pair[1]['metric'], pair[1]['period_type'], pair[1]['period_end']))]
