"""Bounded, read-only review of technical rules on saved price observations.

Adapted from the user's side-build alert replay.
"""
import datetime as dt
import math
from collections import deque
from .alert_preview import TECHNICAL, _condition, _targets

def replay(store,symbol,sessions=60):
    symbol=str(symbol or '').strip().upper()
    instrument=store.instrument(symbol)
    if not instrument or not instrument.get('verified') or instrument.get('status')!='watching':
        raise ValueError('Choose a confirmed active ticker')
    if isinstance(sessions,bool) or not isinstance(sessions,int) or sessions not in (20,60,120):
        raise ValueError('Choose 20, 60, or 120 observations')
    bars=store.bars(symbol)
    if len(bars)>4000:raise ValueError('Saved history exceeds the replay limit; review the price history first')
    for row in bars:
        try:
            day=dt.date.fromisoformat(row['date'])
            if day.isoformat()!=row['date']:raise ValueError
            values=[float(row[k]) for k in ('open','high','low','close','volume')]
            if not all(math.isfinite(v) for v in values) or min(values[:4])<=0 or values[4]<0 or values[2]>min(values[0],values[3]) or values[1]<max(values[0],values[3]):raise ValueError
        except (KeyError,TypeError,ValueError,OverflowError):
            raise ValueError('Saved price history has an invalid row; review it before replaying rules') from None
    rules=[r for r in store.rows('SELECT * FROM rules WHERE enabled=1 ORDER BY id') if r['kind'] in TECHNICAL and _targets(r,instrument)]
    if len(rules)>30:raise ValueError('Narrow the enabled technical rules to 30 before replaying')
    start=max(1,len(bars)-sessions)
    results=[{'rule_id':r['id'],'kind':r['kind'],'threshold':r['threshold'],'evaluated':0,'matches':0,'dates':deque(maxlen=10)} for r in rules]
    for index in range(start,len(bars)):
        history=bars[:index+1]
        for rule,result in zip(rules,results):
            try:value,old,status=_condition(store,rule,history)
            except (TypeError,ValueError,OverflowError,ZeroDivisionError,KeyError):raise ValueError('Could not evaluate saved price history') from None
            if status=='insufficient_history':continue
            result['evaluated']+=1
            if status=='condition_matches':result['matches']+=1;result['dates'].append(bars[index]['date'])
    for result in results:result['dates']=list(reversed(result['dates']))
    return {'symbol':symbol,'start_date':bars[start]['date'] if start<len(bars) else None,'end_date':bars[-1]['date'] if bars else None,
            'observations':max(0,len(bars)-start),'rules':results,
            'note':'Uses current enabled rules and saved daily bars, not the rules or data as they existed at the time. Does not include live intraday rules, notification delivery, provider gaps, or future performance. No alerts are created.'}
