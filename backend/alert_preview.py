"""Read-only preview of alert-rule conditions against saved evidence."""
from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo

from .indicators import calculate
from .market_calendar import completed_sessions_since
from .store import UTC

TECHNICAL = {
    "rsi_below", "rsi_above", "daily_move", "high52", "low52", "price_above",
    "price_below", "volume", "drawdown", "sma20_cross", "sma50_cross", "sma252_cross",
}
REQUIRED = {"rsi_below": 15, "rsi_above": 15, "daily_move": 2, "high52": 252,
    "low52": 252, "price_above": 2, "price_below": 2, "volume": 21, "drawdown": 20,
    "sma20_cross": 21, "sma50_cross": 51, "sma252_cross": 252}


def _targets(rule, instrument):
    return (rule["target_type"] == "all" or
            rule["target_type"] == "symbol" and rule["target"] == instrument["symbol"] or
            rule["target_type"] == "group" and rule["target"] in instrument["groups"])


def _condition(store, rule, bars):
    kind = rule["kind"]
    required = REQUIRED.get(kind, 2)
    if len(bars) < required:
        return None, None, "insufficient_history"
    current = calculate(bars)
    previous = calculate(bars[:-1])
    close = float(bars[-1]["close"])
    prior_close = float(bars[-2]["close"])
    if kind == "daily_move":
        value = current.get("daily_pct")
        return value, None, "condition_matches" if value is not None and store.rule_value(rule, abs(value)) else "condition_clear"
    if kind in ("high52", "low52"):
        field = "high" if kind == "high52" else "low"
        preceding = [float(row[field]) for row in bars[-252:-1] if row.get(field) is not None]
        if len(preceding) < 251 or bars[-1].get(field) is None:
            return None, None, "insufficient_history"
        boundary = max(preceding) if kind == "high52" else min(preceding)
        observed = float(bars[-1][field])
        matches = observed > boundary if kind == "high52" else observed < boundary
        return observed, boundary, "condition_matches" if matches else "condition_clear"
    if kind in ("sma20_cross", "sma50_cross", "sma252_cross"):
        period = int(kind.removeprefix("sma").removesuffix("_cross"))
        average = current.get(f"sma{period}"); prior_average = previous.get(f"sma{period}")
        if average is None or prior_average is None:
            return None, None, "insufficient_history"
        crossed = (prior_close <= prior_average and close > average) or (prior_close >= prior_average and close < average)
        return average, prior_average, "condition_matches" if crossed else "condition_clear"
    current_values = {"rsi_below": current.get("rsi14"), "rsi_above": current.get("rsi14"),
        "price_above": close, "price_below": close, "volume": current.get("volume_ratio"), "drawdown": current.get("drawdown20")}
    prior_values = {"rsi_below": previous.get("rsi14"), "rsi_above": previous.get("rsi14"),
        "price_above": prior_close, "price_below": prior_close, "volume": previous.get("volume_ratio"), "drawdown": previous.get("drawdown20")}
    value = current_values.get(kind); old = prior_values.get(kind)
    if value is None:
        return None, old, "insufficient_history"
    matched = store.rule_value(rule, value) and (old is None or not store.rule_value(rule, old))
    return value, old, "condition_matches" if matched else "condition_clear"


def _price_freshness(bars, local_today, moment):
    if not bars:
        return 'missing', None, None, 'unavailable'
    try:
        price_date = dt.date.fromisoformat(bars[-1]['date'])
    except (KeyError, TypeError, ValueError):
        return 'unknown', None, None, 'unavailable'
    age = (local_today - price_date).days
    if age < 0:
        return 'future', age, None, 'calendar_fallback'
    sessions, basis = completed_sessions_since(price_date.isoformat(), moment)
    if basis == 'XNYS' and sessions is not None:
        return ('stale' if sessions > 5 else 'current'), age, sessions, basis
    return ('stale' if age > 7 else 'current'), age, None, 'calendar_fallback'


def preview(store, symbol="", limit=250, moment=None):
    symbol = str(symbol or "").strip().upper()
    if symbol and not store.instrument(symbol):
        raise ValueError("Choose a saved ticker")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
        raise ValueError("Choose between 1 and 500 alert-rule previews")
    instruments = [item for item in store.instruments()
        if item["verified"] and item["status"] == "watching" and (not symbol or item["symbol"] == symbol)]
    now = moment or dt.datetime.now(UTC)
    if now.tzinfo is None:
        raise ValueError('Include a timezone when checking alert preview freshness')
    local_today = now.astimezone(ZoneInfo(store.settings()['timezone'])).date()
    rules = store.rows("SELECT * FROM rules WHERE enabled=1 ORDER BY kind,target_type,target,id")
    items = []
    freshness_counts = {key: 0 for key in ('current', 'stale', 'future', 'missing', 'unknown', 'not_applicable')}
    for instrument in instruments:
        matched = [rule for rule in rules if _targets(rule, instrument)]
        if not matched:
            continue
        bars = store.bars(instrument["symbol"])
        for rule in matched:
            kind = rule["kind"]
            freshness, age, session_age, freshness_basis = _price_freshness(bars, local_today, now) if kind in TECHNICAL else ('not_applicable', None, None, 'not_applicable')
            if kind in ("filing", "company", "earnings"):
                value = old = None; status = "incoming_event_rule"
            elif kind == "iex_interval_move":
                value = old = None; status = "iex_sample_rule"
            elif kind == "intraday_volume_pace":
                value = old = None; status = "intraday_only_rule"
            elif kind in TECHNICAL:
                try:value, old, status = _condition(store, rule, bars)
                except (TypeError, ValueError, OverflowError, KeyError, ZeroDivisionError):
                    value = old = None; status = "invalid_history"
            else:
                value = old = None; status = "not_supported"
            freshness_counts[freshness] += 1
            items.append({"rule_id": rule["id"], "symbol": instrument["symbol"], "name": instrument["name"],
                "kind": kind, "threshold": rule["threshold"], "value": round(value, 4) if value is not None else None,
                "previous_value": round(old, 4) if old is not None else None,
                "price_date": bars[-1]["date"] if bars else None, "status": status,
                "price_freshness": freshness, "price_age_calendar_days": age,
                "price_age_market_sessions": session_age, "price_freshness_basis": freshness_basis})
            if len(items) >= limit:
                break
        if len(items) >= limit:
            break
    counts = {}
    for item in items:
        counts[item["status"]] = counts.get(item["status"], 0) + 1
    return {"symbol": symbol or None, "items": items, "returned": len(items), "limit": limit,
        "truncated": len(items) >= limit, "status_counts": counts, "freshness_counts": freshness_counts,
        "note": "Read-only preview from saved daily bars and rules. Intraday volume pace needs fresh same-feed minute bars and completed 15-minute buckets, so it is labeled as intraday-only here and is not evaluated against daily bars. When the XNYS calendar is available, price freshness counts completed exchange sessions and marks a close stale after five; otherwise it falls back to the portfolio's seven-calendar-day threshold. A matching condition on stale or future-dated data is not a current alert. Unsupported rule types are listed but not evaluated. The preview creates no alerts, polls no sources, and cannot predict incoming company events or IEX samples. Device delivery, quiet hours, and same-day deduplication are separate."}
