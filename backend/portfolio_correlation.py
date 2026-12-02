"""Pairwise daily-close return correlation for selected current portfolio positions."""
from __future__ import annotations

import math


def interval_returns(bars):
    ordered=sorted(bars,key=lambda row:row['date'])
    result={}
    for previous,current in zip(ordered,ordered[1:]):
        try:before=float(previous['close']);after=float(current['close'])
        except (TypeError,ValueError,OverflowError):continue
        if not math.isfinite(before) or not math.isfinite(after) or before<=0 or after<=0:continue
        change=after/before-1
        if math.isfinite(change):result[(previous['date'],current['date'])]=change
    return result


def correlation(left,right,minimum_observations=20,expected_observations=None):
    intervals=[];x=[];y=[]
    for interval in sorted(set(left)&set(right)):
        try:a=float(left[interval]);b=float(right[interval])
        except (TypeError,ValueError,OverflowError):continue
        if not math.isfinite(a) or not math.isfinite(b):continue
        intervals.append(interval);x.append(a);y.append(b)
    count=len(intervals)
    expected=(expected_observations if isinstance(expected_observations,int) and not isinstance(expected_observations,bool) and expected_observations>0 else None)
    coverage_pct=round(min(100.0,count/expected*100),1) if expected else None
    date_range={'first_interval_from':intervals[0][0],'last_interval_to':intervals[-1][1]} if intervals else {'first_interval_from':None,'last_interval_to':None}
    details={'observations':count,'expected_observations':expected,'coverage_pct':coverage_pct,**date_range}
    if count<minimum_observations:return {'value':None,**details}
    scale_x=max(abs(value) for value in x);scale_y=max(abs(value) for value in y)
    if scale_x<=0 or scale_y<=0:return {'value':None,**details}
    x=[value/scale_x for value in x];y=[value/scale_y for value in y]
    mean_x=sum(x)/count;mean_y=sum(y)/count
    variance_x=sum((value-mean_x)**2 for value in x);variance_y=sum((value-mean_y)**2 for value in y)
    if variance_x<=1e-24*max(1.0,count*mean_x*mean_x) or variance_y<=1e-24*max(1.0,count*mean_y*mean_y):return {'value':None,**details}
    covariance=sum((a-mean_x)*(b-mean_y) for a,b in zip(x,y))
    value=max(-1.0,min(1.0,covariance/math.sqrt(variance_x*variance_y)))
    return {'value':value,**details}
