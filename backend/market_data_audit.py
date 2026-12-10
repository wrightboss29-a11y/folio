"""Read-only quality summary for saved daily price history."""
import datetime as dt
import math
from zoneinfo import ZoneInfo
from .market_calendar import sessions_between


def audit_daily_price_history(instruments,bars_by_symbol,timezone,moment=None,*,max_calendar_gap=7,minimum_history=20):
    zone=ZoneInfo(timezone);at=moment or dt.datetime.now(dt.timezone.utc)
    if not isinstance(at,dt.datetime) or at.tzinfo is None:raise ValueError('Include a timezone when auditing saved price history')
    local_date=at.astimezone(zone).date();items=[];total_missing_sessions=0;calendar_basis='unavailable'
    for instrument in instruments:
        symbol=instrument.get('symbol')
        bars=list(bars_by_symbol.get(symbol,[]))
        bars.sort(key=lambda row:str(row.get('date') or ''))
        valid_dates=[];invalid_rows=0;duplicate_dates=0;seen=set();accepted_dates=set();sources=set();weekend_dates=[]
        for bar in bars:
            raw_date=bar.get('date')
            try:bar_date=dt.date.fromisoformat(raw_date)
            except (TypeError,ValueError):invalid_rows+=1;continue
            if raw_date!=bar_date.isoformat():invalid_rows+=1;continue
            if raw_date in seen:duplicate_dates+=1
            seen.add(raw_date)
            try:
                close=float(bar.get('close'));opening=float(bar.get('open'));high=float(bar.get('high'));low=float(bar.get('low'));volume=float(bar.get('volume'))
                valid=all(math.isfinite(value) for value in (close,opening,high,low,volume)) and min(close,opening,high,low)>0 and volume>=0 and low<=min(opening,close) and high>=max(opening,close) and low<=high
            except (TypeError,ValueError,OverflowError):valid=False
            if not valid:invalid_rows+=1;continue
            if raw_date in accepted_dates:continue
            accepted_dates.add(raw_date);valid_dates.append(bar_date)
            if bar_date.weekday()>=5:weekend_dates.append(bar_date.isoformat())
            source=str(bar.get('source') or '').strip()
            if source:sources.add(source)
        sorted_dates=sorted(set(valid_dates));gaps=[];missing_session_dates=[];symbol_calendar_basis='unavailable'
        for prior,current in zip(sorted_dates,sorted_dates[1:]):
            length=(current-prior).days
            if length>max_calendar_gap:gaps.append({'from_date':prior.isoformat(),'to_date':current.isoformat(),'calendar_days':length})
        if len(sorted_dates)>1:
            expected,symbol_calendar_basis,verified=sessions_between(sorted_dates[0].isoformat(),sorted_dates[-1].isoformat())
            if verified:
                observed={day.isoformat() for day in sorted_dates}
                missing_session_dates=sorted(set(expected)-observed)
                total_missing_sessions+=len(missing_session_dates)
                calendar_basis='XNYS'
            elif calendar_basis=='unavailable':calendar_basis='unavailable'
        latest=sorted_dates[-1] if sorted_dates else None
        age=(local_date-latest).days if latest else None
        flags=[]
        if not bars:flags.append('no_history')
        if age is not None and age<0:flags.append('future_date')
        elif age is not None and age>7:flags.append('stale_close')
        if len(bars)<minimum_history and bars:flags.append('short_history')
        if gaps:flags.append('long_calendar_gap')
        if missing_session_dates:flags.append('missing_market_sessions')
        if weekend_dates:flags.append('weekend_date')
        if invalid_rows or duplicate_dates:flags.append('invalid_rows')
        if len(sources)>1:flags.append('mixed_sources')
        stored_count=max([len(bars),*(int(bar.get('_stored_count') or 0) for bar in bars)])
        items.append({'symbol':symbol,'name':instrument.get('name'),'bar_count':stored_count,'bars_inspected':len(bars),'latest_date':latest.isoformat() if latest else None,
            'age_calendar_days':age,'sources':sorted(sources),'source_count':len(sources),'longest_gap_days':max((gap['calendar_days'] for gap in gaps),default=None),
            'long_gap_count':len(gaps),'gaps':gaps[-3:],'invalid_rows':invalid_rows,'duplicate_dates':duplicate_dates,
            'weekend_date_count':len(weekend_dates),'weekend_dates':weekend_dates[-10:],
            'calendar_basis':symbol_calendar_basis,'missing_session_count':len(missing_session_dates),'missing_session_dates':missing_session_dates[-10:],
            'flags':flags,'status':'review' if flags else 'clear'})
    items.sort(key=lambda item:(not bool(item['flags']),item['symbol']))
    counts={'names_checked':len(items),'names_with_history':sum(item['bar_count']>0 for item in items),
        'no_history':sum('no_history' in item['flags'] for item in items),'stale_close':sum('stale_close' in item['flags'] for item in items),
        'long_calendar_gap':sum('long_calendar_gap' in item['flags'] for item in items),'invalid_rows':sum('invalid_rows' in item['flags'] for item in items),
        'short_history':sum('short_history' in item['flags'] for item in items),'mixed_sources':sum('mixed_sources' in item['flags'] for item in items),
        'weekend_date':sum('weekend_date' in item['flags'] for item in items),'weekend_rows':sum(item['weekend_date_count'] for item in items),
        'missing_market_sessions':sum('missing_market_sessions' in item['flags'] for item in items),'missing_session_rows':total_missing_sessions,
        'needs_review':sum(bool(item['flags']) for item in items),'bars_scanned':sum(item['bars_inspected'] for item in items)}
    return {'checked_at':at.astimezone(dt.timezone.utc).isoformat(),'timezone':timezone,'calendar_basis':calendar_basis,
        'thresholds':{'stale_after_calendar_days':7,'long_gap_over_calendar_days':max_calendar_gap,'short_history_under_bars':minimum_history},
        'summary':counts,'items':items,'note':'This check examines saved daily rows only (up to the most recent 1,000 per ticker). With a verified XNYS calendar it identifies expected sessions with no saved row; these remain review candidates because a halt, suspension, or non-trading instrument can explain a gap. Weekend-dated rows remain review candidates and are never changed. If the calendar is unavailable or out of range, missing sessions are not guessed; the audit does not verify holidays. It makes no price request and does not alter stored bars.'}


def audit_price_jumps(bars_by_symbol, threshold_pct=40, bars_per_symbol=90, limit=50):
    """Flag large adjacent saved-close changes; no split adjustment is assumed.

    Adapted from the side-build price_discontinuities audit. Invalid rows
    break the sequence so a finding never silently bridges a damaged bar.
    """
    findings=[];invalid_pairs=0
    for symbol,bars in bars_by_symbol.items():
        previous=None
        for row in sorted(bars,key=lambda item:str(item.get('date') or ''))[-bars_per_symbol:]:
            try:
                day=dt.date.fromisoformat(row['date']);close=float(row['close'])
                if day.isoformat()!=row['date'] or not math.isfinite(close) or close<=0:raise ValueError
            except (KeyError,TypeError,ValueError,OverflowError):
                previous=None;continue
            if previous:
                old_day,old_close=previous
                try:change=math.expm1(math.log(close)-math.log(old_close))*100
                except (OverflowError,ValueError):change=None
                if change is None or not math.isfinite(change):invalid_pairs+=1
                elif abs(change)>=threshold_pct:
                    findings.append({'symbol':symbol,'previous_date':old_day.isoformat(),'date':day.isoformat(),
                        'previous_close':old_close,'close':close,'change_pct':round(change,2),
                        'calendar_gap_days':(day-old_day).days})
            previous=(day,close)
    findings.sort(key=lambda item:(abs(item['change_pct']),item['date'],item['symbol']),reverse=True)
    return {'threshold_pct':threshold_pct,'items':findings[:limit],'total':len(findings),
            'bars_per_symbol_limit':bars_per_symbol,'invalid_change_pairs':invalid_pairs,
            'note':'Adjacent saved closes; a large change can be real, a split, or a data issue. Prices may already be adjusted. Folio does not determine the cause.'}
