"""Normalize a small set of reported SEC XBRL facts without estimating missing values."""
import datetime as dt
import math


METRICS = {
    'revenue': {'tags': ('RevenueFromContractWithCustomerExcludingAssessedTax', 'SalesRevenueNet', 'Revenues', 'Revenue'), 'units': {'USD'}, 'kind': 'duration'},
    'gross_profit': {'tags': ('GrossProfit',), 'units': {'USD'}, 'kind': 'duration'},
    'stock_based_compensation': {'tags': ('ShareBasedCompensation', 'AllocatedShareBasedCompensationExpense'), 'units': {'USD'}, 'kind': 'duration'},
    'diluted_shares': {'tags': ('WeightedAverageNumberOfDilutedSharesOutstanding',), 'units': {'shares', 'Shares'}, 'kind': 'duration'},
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
    'shares_outstanding': {'tags': ('EntityCommonStockSharesOutstanding',), 'units': {'shares', 'Shares'}, 'kind': 'instant', 'taxonomies': ('dei',)},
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
            for taxonomy in spec.get('taxonomies', ('us-gaap', 'ifrs-full')):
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


def trailing_four_quarter_totals(facts):
    """Sum the latest four contiguous, same-unit SEC quarterly duration facts."""
    metrics = ('revenue', 'operating_income', 'net_income', 'operating_cash_flow', 'capital_expenditures')
    rows = facts if isinstance(facts, list) else []
    output = []
    for metric in metrics:
        by_period = {}
        for fact in rows:
            if not isinstance(fact, dict) or fact.get('metric') != metric or fact.get('period_type') != 'quarter':
                continue
            try:
                start = dt.date.fromisoformat(fact['period_start'])
                end = dt.date.fromisoformat(fact['period_end'])
                filed = dt.date.fromisoformat(fact['filed'])
                value = fact['value']
                duration = (end - start).days + 1
                if duration < 70 or duration > 110 or isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                    continue
                unit = fact['unit']
                if not isinstance(unit, str) or not unit:
                    continue
            except (KeyError, TypeError, ValueError, OverflowError):
                continue
            prior = by_period.get(end)
            if prior is None or (filed, str(fact.get('accession') or '')) > (prior['filed'], prior['accession']):
                by_period[end] = {'period_start': start, 'period_end': end, 'filed': filed,
                    'accession': str(fact.get('accession') or ''), 'value': float(value), 'unit': unit,
                    'form': str(fact.get('form') or '')[:12], 'source_url': str(fact.get('source_url') or '')}
        selected = sorted(by_period.values(), key=lambda item: item['period_end'])[-4:]
        result = {'metric': metric, 'status': 'insufficient_history', 'total': None, 'unit': None,
            'period_start': None, 'period_end': None, 'quarters': [],
            'note': 'Requires four sequential reported quarters with matching units; EPS is not summed because share counts can change.'}
        if len(selected) == 4:
            units = {item['unit'] for item in selected}
            contiguous = all(0 < (later['period_start'] - earlier['period_end']).days <= 8
                for earlier, later in zip(selected, selected[1:]))
            if len(units) != 1:
                result['status'] = 'unit_mismatch'
            elif not contiguous:
                result['status'] = 'period_gap'
            elif not math.isfinite(sum(item['value'] for item in selected)):
                result['status'] = 'value_out_of_range'
            else:
                result.update(status='available', total=sum(item['value'] for item in selected), unit=selected[0]['unit'],
                    period_start=selected[0]['period_start'].isoformat(), period_end=selected[-1]['period_end'].isoformat(),
                    quarters=[{'period_start': item['period_start'].isoformat(), 'period_end': item['period_end'].isoformat(),
                        'value': item['value'], 'filed': item['filed'].isoformat(), 'form': item['form'], 'source_url': item['source_url']}
                        for item in reversed(selected)])
        output.append(result)
    return output



def summarize_financial_fact_coverage(facts):
    """Report which supported metrics have filed periods without filling gaps."""
    expected = {
        'quarter': ('revenue', 'operating_income', 'net_income', 'diluted_eps', 'operating_cash_flow', 'capital_expenditures'),
        'annual': ('revenue', 'operating_income', 'net_income', 'diluted_eps', 'operating_cash_flow', 'capital_expenditures'),
        'instant': ('cash_and_equivalents', 'short_term_debt', 'long_term_debt', 'total_assets', 'shareholders_equity'),
    }
    rows = facts if isinstance(facts, list) else []
    output = {}
    for kind, metrics in expected.items():
        items = []
        for metric in metrics:
            matches = [fact for fact in rows if isinstance(fact, dict) and fact.get('metric') == metric and fact.get('period_type') == kind]
            by_period = {}
            for fact in matches:
                try:
                    period = dt.date.fromisoformat(fact['period_end']).isoformat()
                    filed = dt.date.fromisoformat(fact['filed']).isoformat()
                    value = fact['value']
                    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                        continue
                except (KeyError, TypeError, ValueError, OverflowError):
                    continue
                prior = by_period.get(period)
                if prior is None or filed > prior['filed']:
                    by_period[period] = {'filed': filed, 'form': str(fact.get('form') or '')[:12]}
            latest = max(by_period) if by_period else None
            latest_info = by_period.get(latest) if latest else None
            items.append({'metric': metric, 'period_count': len(by_period), 'latest_period_end': latest,
                'latest_filed': latest_info['filed'] if latest_info else None,'latest_form': latest_info['form'] if latest_info else None,
                'status': 'available' if by_period else 'no_standard_tag_data'})
        output[kind] = {'metrics_expected': len(metrics), 'metrics_with_data': sum(item['period_count']>0 for item in items),
            'items': items,'note':'Coverage counts supported SEC standard-tag facts saved by Folio. Missing values are unavailable, not zero; filing dates can differ by metric.'}
    return output
