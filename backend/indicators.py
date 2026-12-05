"""Deterministic daily indicators. No fabricated fills or investment recommendations."""
import math
import re

def finite(value, name, minimum=None):
    if isinstance(value,bool):
        raise ValueError(f'{name} must be a number')
    if isinstance(value,str) and not re.fullmatch(r'\s*[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?\s*',value):  # float() also takes Unicode digits and 1_0
        raise ValueError(f'{name} must be a number')
    try: n=float(value)
    except (ValueError,TypeError): raise ValueError(f'{name} must be a number')
    if not math.isfinite(n) or (minimum is not None and n<minimum):
        raise ValueError(f'{name} is outside the allowed range')
    return n

def rsi(closes, period=14):
    if len(closes)<period+1: return None
    changes=[b-a for a,b in zip(closes,closes[1:])]
    gain=sum(max(x,0) for x in changes[:period])/period
    loss=sum(max(-x,0) for x in changes[:period])/period
    for x in changes[period:]:
        gain=(gain*(period-1)+max(x,0))/period
        loss=(loss*(period-1)+max(-x,0))/period
    if gain==loss==0:return 50.0
    return 100.0 if loss==0 else 100-100/(1+gain/loss)

def ema_series(values, period):
    """EMA seeded with an initial-period SMA; earlier values are unavailable."""
    if len(values)<period:return [None]*len(values)
    result=[None]*len(values)
    average=sum(values[:period])/period
    result[period-1]=average
    alpha=2/(period+1)
    for index in range(period,len(values)):
        average=values[index]*alpha+average*(1-alpha)
        result[index]=average
    return result

def macd(closes):
    """Standard 12/26 MACD with a 9-period EMA signal and histogram."""
    fast=ema_series(closes,12);slow=ema_series(closes,26)
    line=[a-b if a is not None and b is not None else None for a,b in zip(fast,slow)]
    start=next((index for index,value in enumerate(line) if value is not None),len(line))
    signal_values=ema_series([value for value in line[start:] if value is not None],9)
    signal=[None]*start+signal_values
    value=line[-1] if line else None
    signal_value=signal[-1] if signal else None
    return value,signal_value,value-signal_value if value is not None and signal_value is not None else None

def adx(highs,lows,closes,period=14):
    """Wilder ADX and directional indicators, returned as (ADX, +DI, -DI)."""
    if len(closes)<2*period or len(highs)!=len(closes) or len(lows)!=len(closes):return None,None,None
    true_ranges=[];plus_dm=[];minus_dm=[]
    for index in range(1,len(closes)):
        high=float(highs[index]);low=float(lows[index]);previous_high=float(highs[index-1]);previous_low=float(lows[index-1]);previous_close=float(closes[index-1])
        up=high-previous_high;down=previous_low-low
        true_ranges.append(max(high-low,abs(high-previous_close),abs(low-previous_close)))
        plus_dm.append(up if up>down and up>0 else 0.0)
        minus_dm.append(down if down>up and down>0 else 0.0)
    if len(true_ranges)<2*period-1:return None,None,None
    smooth_tr=sum(true_ranges[:period]);smooth_plus=sum(plus_dm[:period]);smooth_minus=sum(minus_dm[:period])
    def directional_values():
        if smooth_tr<=0:return 0.0,0.0,0.0
        plus=100*smooth_plus/smooth_tr;minus=100*smooth_minus/smooth_tr;total=plus+minus
        return plus,minus,100*abs(plus-minus)/total if total else 0.0
    plus,minus,first_dx=directional_values();dx_values=[first_dx]
    for index in range(period,len(true_ranges)):
        smooth_tr=smooth_tr-smooth_tr/period+true_ranges[index]
        smooth_plus=smooth_plus-smooth_plus/period+plus_dm[index]
        smooth_minus=smooth_minus-smooth_minus/period+minus_dm[index]
        plus,minus,dx=directional_values();dx_values.append(dx)
    if len(dx_values)<period:return None,plus,minus
    value=sum(dx_values[:period])/period
    for dx in dx_values[period:]:value=(value*(period-1)+dx)/period
    return value,plus,minus

def calculate(bars):
    bars=sorted(bars,key=lambda x:x['date'])
    c=[float(x['close']) for x in bars]
    if not c:return {'rsi14':None,'macd':None,'macd_signal':None,'macd_histogram':None,'sma20':None,'sma50':None,'sma252':None,'vs_sma252_pct':None,'high52':None,'low52':None,'range52_pct':None,'volume_ratio':None,'drawdown20':None,'daily_change':None,'daily_pct':None,'return5_pct':None,'return21_pct':None,'return63_pct':None,'volatility20_pct':None,'atr14_pct':None,'bb_upper20':None,'bb_middle20':None,'bb_lower20':None,'bb_pct_b20':None,'bb_width20_pct':None,'adx14':None,'di_plus14':None,'di_minus14':None}
    prev=c[-2] if len(c)>1 else None
    prior=bars[-21:-1]
    avgvol=sum(x['volume'] for x in prior)/len(prior) if len(prior)==20 else None
    window=bars[-252:] if len(bars)>=252 else []
    sma252=sum(c[-252:])/252 if window else None
    high52=max(x.get('high',x['close']) for x in window) if window else None
    low52=min(x.get('low',x['close']) for x in window) if window else None
    sma20=sum(c[-20:])/20 if len(c)>=20 else None
    sma50=sum(c[-50:])/50 if len(c)>=50 else None
    bb_middle=sma20
    bb_deviation=math.sqrt(sum((value-bb_middle)**2 for value in c[-20:])/20) if bb_middle is not None else None
    bb_upper=bb_middle+2*bb_deviation if bb_middle is not None and bb_deviation is not None else None
    bb_lower=bb_middle-2*bb_deviation if bb_middle is not None and bb_deviation is not None else None
    bb_width=bb_upper-bb_lower if bb_upper is not None and bb_lower is not None else None
    bb_pct=(c[-1]-bb_lower)/bb_width if bb_width else (0.5 if bb_width==0 else None)
    highs=[float(bar.get('high') or c[index]) for index,bar in enumerate(bars)]
    lows=[float(bar.get('low') or c[index]) for index,bar in enumerate(bars)]
    adx14,di_plus14,di_minus14=adx(highs,lows,c,14)
    returns=[math.log(b/a) for a,b in zip(c[-21:-1],c[-20:]) if a>0 and b>0] if len(c)>=21 else []
    volatility20=math.sqrt(sum((x-sum(returns)/len(returns))**2 for x in returns)/(len(returns)-1))*math.sqrt(252)*100 if len(returns)==20 else None
    true_ranges=[]
    for index in range(max(1,len(bars)-14),len(bars)):
        bar=bars[index];previous=c[index-1]
        true_ranges.append(max(float(bar.get('high',c[index]))-float(bar.get('low',c[index])),abs(float(bar.get('high',c[index]))-previous),abs(float(bar.get('low',c[index]))-previous)))
    atr14=sum(true_ranges)/len(true_ranges) if len(true_ranges)==14 else None
    macd_value,macd_signal,macd_histogram=macd(c)
    return {'rsi14':rsi(c),'macd':macd_value,'macd_signal':macd_signal,'macd_histogram':macd_histogram,'sma20':sma20,
            'sma50':sma50,'sma252':sma252,
            'vs_sma252_pct':(c[-1]/sma252-1)*100 if sma252 else None,'high52':high52,'low52':low52,
            'range52_pct':(c[-1]-low52)/(high52-low52)*100 if window and high52!=low52 else (50.0 if window else None),
            'volume_ratio':bars[-1]['volume']/avgvol if avgvol else None,
            'drawdown20':(c[-1]/max(c[-20:])-1)*100 if len(c)>=20 else None,
            'daily_change':c[-1]-prev if prev else None,'daily_pct':(c[-1]/prev-1)*100 if prev else None,
            'return5_pct':(c[-1]/c[-6]-1)*100 if len(c)>=6 and c[-6] else None,
            'return21_pct':(c[-1]/c[-22]-1)*100 if len(c)>=22 and c[-22] else None,
            'return63_pct':(c[-1]/c[-64]-1)*100 if len(c)>=64 and c[-64] else None,
            'volatility20_pct':volatility20,'atr14_pct':atr14/c[-1]*100 if atr14 is not None and c[-1] else None,
            'bb_upper20':bb_upper,'bb_middle20':bb_middle,'bb_lower20':bb_lower,'bb_pct_b20':bb_pct*100 if bb_pct is not None else None,
            'bb_width20_pct':bb_width/bb_middle*100 if bb_width is not None and bb_middle else None,
            'adx14':adx14,'di_plus14':di_plus14,'di_minus14':di_minus14}

def calculate_intraday(bars, quote, session_date):
    """Recompute close-based indicators with the latest snapshot as today's provisional bar."""
    if not quote or not quote.get('close'):
        return calculate(bars)
    session=dict(date=session_date,close=float(quote['close']),volume=float(quote.get('volume') or 0),
                 high=float(quote.get('high') or quote['close']),low=float(quote.get('low') or quote['close']))
    updated=[dict(bar) for bar in bars]
    same_day=next((index for index,bar in enumerate(updated) if bar['date']==session_date),None)
    if same_day is None:
        updated.append(session)
    else:
        updated[same_day].update(session)
    result=calculate(updated)
    previous=float(quote.get('previous_close') or 0)
    result['daily_change']=session['close']-previous if previous else None
    result['daily_pct']=(session['close']/previous-1)*100 if previous else None
    return result

def position(quantity,avg_cost,close,previous=None):
    q=finite(quantity,'quantity',0);cost=finite(avg_cost,'average cost',0)
    if close is None:return {'value':None,'unrealized':None,'unrealized_pct':None,'day_change':None}
    return {'value':q*close,'unrealized':q*(close-cost),'unrealized_pct':(close/cost-1)*100 if cost else None,
            'day_change':q*(close-previous) if previous is not None else None}
