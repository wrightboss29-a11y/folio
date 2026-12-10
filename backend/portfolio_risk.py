"""Historical price-only risk summary for current, confirmed portfolio holdings."""
from __future__ import annotations

import datetime as dt
import math
import statistics

EXPECTED_SESSIONS = 252
MINIMUM_INTERVALS = 20
TAIL_FRACTION = 0.05


def summarize_portfolio_risk(positions, bars_by_symbol, session_dates, calendar_verified):
    clean_positions = []
    for row in positions:
        symbol = str(row.get('symbol') or '').strip().upper()
        try:
            quantity = float(row.get('quantity'))
        except (TypeError, ValueError, OverflowError):
            continue
        if symbol and math.isfinite(quantity) and quantity > 0:
            clean_positions.append({'symbol': symbol, 'quantity': quantity})
    clean_positions.sort(key=lambda item: item['symbol'])

    coverage = []
    series = {}
    missing_symbols = []
    for position in clean_positions:
        symbol = position['symbol']
        prices = {}
        for row in bars_by_symbol.get(symbol, []):
            try:
                date = dt.date.fromisoformat(str(row['date']))
                close = float(row['close'])
            except (KeyError, TypeError, ValueError, OverflowError):
                continue
            if date.isoformat() == str(row['date']) and math.isfinite(close) and close > 0:
                prices[date.isoformat()] = close
        dates = sorted(prices)
        series[symbol] = prices
        if len(dates) < 2:
            missing_symbols.append(symbol)
        coverage.append({
            'symbol': symbol,
            'bar_count': len(prices),
            'latest_bar_date': dates[-1] if dates else None,
            'sources': sorted({str(row.get('source') or '').strip() for row in bars_by_symbol.get(symbol, []) if str(row.get('source') or '').strip()}),
        })

    result = {
        'status': 'no_positions' if not clean_positions else 'incomplete_coverage',
        'confidence_level_pct': 95,
        'lookback_sessions': EXPECTED_SESSIONS,
        'minimum_intervals': MINIMUM_INTERVALS,
        'holding_count': len(clean_positions),
        'covered_holding_count': len(clean_positions) - len(missing_symbols),
        'missing_symbols': missing_symbols,
        'coverage': coverage,
        'observations': 0,
        'coverage_pct': 0.0,
        'first_interval_from': None,
        'last_interval_to': None,
        'common_as_of': None,
        'latest_common_value': None,
        'var_1d_pct': None,
        'var_1d_value': None,
        'expected_shortfall_pct': None,
        'expected_shortfall_value': None,
        'annualized_volatility_pct': None,
        'worst_day_pct': None,
        'worst_day_from': None,
        'worst_day_to': None,
        'worst_day_contributors': [],
        'max_drawdown_pct': None,
        'low_sample': False,
    }
    if not clean_positions or missing_symbols:
        return result
    if not calendar_verified:
        result['status'] = 'calendar_unavailable'
        return result

    shared_dates = set.intersection(*(set(series[item['symbol']]) for item in clean_positions))
    valid_sessions = set(session_dates)
    dates = sorted(shared_dates & valid_sessions)
    if not dates:
        return result

    session_index = {day: index for index, day in enumerate(session_dates)}
    values = []
    for day in dates:
        value = sum(item['quantity'] * series[item['symbol']][day] for item in clean_positions)
        if math.isfinite(value) and value > 0:
            values.append((day, value))
    if not values:
        return result

    result['common_as_of'] = values[-1][0]
    result['latest_common_value'] = values[-1][1]
    returns = []
    for (previous_day, previous_value), (current_day, current_value) in zip(values, values[1:]):
        if session_index.get(current_day) != session_index.get(previous_day, -2) + 1:
            continue
        change = current_value / previous_value - 1
        if math.isfinite(change):
            returns.append({'from': previous_day, 'to': current_day, 'return': change})
    result['observations'] = len(returns)
    result['coverage_pct'] = round(min(100.0, len(returns) / EXPECTED_SESSIONS * 100), 1)
    result['first_interval_from'] = returns[0]['from'] if returns else None
    result['last_interval_to'] = returns[-1]['to'] if returns else None
    if len(returns) < MINIMUM_INTERVALS:
        result['status'] = 'insufficient_history'
        return result

    ordered = sorted(returns, key=lambda item: item['return'])
    tail_count = max(1, math.ceil(len(ordered) * TAIL_FRACTION))
    tail = ordered[:tail_count]
    threshold = tail[-1]['return']
    var_pct = max(0.0, -threshold * 100)
    expected_shortfall_pct = max(0.0, -statistics.mean(item['return'] for item in tail) * 100)
    return_values = [item['return'] for item in returns]
    annualized_volatility_pct = statistics.stdev(return_values) * math.sqrt(EXPECTED_SESSIONS) * 100

    peak = 0.0
    max_drawdown = 0.0
    for _, value in values:
        peak = max(peak, value)
        if peak > 0:
            max_drawdown = min(max_drawdown, value / peak - 1)
    worst = ordered[0]
    start_value = next(value for day, value in values if day == worst['from'])
    contributors = []
    for item in clean_positions:
        symbol = item['symbol']
        before, after = series[symbol][worst['from']], series[symbol][worst['to']]
        change_value = item['quantity'] * (after - before)
        contribution_pct = change_value / start_value * 100
        if math.isfinite(change_value) and math.isfinite(contribution_pct):
            contributors.append({'symbol': symbol, 'change_value': change_value,
                                 'contribution_pct': contribution_pct})
    contributors.sort(key=lambda item: (item['contribution_pct'], item['symbol']))
    current_value = result['latest_common_value']
    result.update({
        'status': 'ready',
        'var_1d_pct': var_pct,
        'var_1d_value': current_value * var_pct / 100,
        'expected_shortfall_pct': expected_shortfall_pct,
        'expected_shortfall_value': current_value * expected_shortfall_pct / 100,
        'annualized_volatility_pct': annualized_volatility_pct,
        'worst_day_pct': worst['return'] * 100,
        'worst_day_from': worst['from'],
        'worst_day_to': worst['to'],
        'worst_day_contributors': contributors,
        'max_drawdown_pct': max_drawdown * 100,
        'low_sample': len(returns) < 60,
    })
    return result
