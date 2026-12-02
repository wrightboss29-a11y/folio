"""Calendar definitions. All wall times use the monitor's configured timezone."""
import datetime as dt
from zoneinfo import ZoneInfo

def definition(id,title,times,days=None,months=None,day=None,needs=(),description='',enabled=True):
    return dict(id=id,title=title,times=times,days=days,months=months,day=day,needs=list(needs),description=description,enabled=enabled)

SCHEDULES=[
 definition('earnings','Daily earnings report',['07:00'],[0,1,2,3,4],needs=['earnings'],description='Due and reported earnings across your names; expectations only when sourced.'),
 definition('briefing','Market & AI briefing',['11:00'],needs=['news','macro'],description='Cross-source review of markets and AI compute, semiconductors, cloud, optical networking, power and infrastructure across the user’s tracked universe. Distinguish reported holdings from watchlists; separate source facts from possible sector spillovers, downside and uncertainty. Minimal sports. Facts and reasoning only; no buy or sell calls.'),
 definition('tracker','After-close stock tracker',['17:00'],[0,1,2,3,4],needs=['prices'],description='Daily technical readings for holdings and the expanded AI universe. Closing-data dates always shown.'),
 definition('notable','Notable stock alerts',['18:30'],[0,1,2,3,4],needs=['news','prices','options','analysts'],description='5% moves, 52-week extremes, company news, verified analyst changes and unusual options with strike/expiry. No unsupported causal claims.'),
 definition('ahead','Week ahead',['18:00'],[6],needs=['earnings','macro'],description='Next week’s earnings, macro releases and confirmed events.'),
 definition('recap','Weekly stock recap',['10:00'],[5],needs=['news','prices'],description='The past week across your companies, with dated evidence.'),
 definition('politics','Politics to markets',['18:00'],[4],needs=['policy'],description='Policy developments and market implications, distinguishing facts from inference.'),
 definition('geopolitics','Geopolitical report',['18:00'],[3],needs=['geopolitics'],description='Geopolitical developments and market implications with original sources.'),
 definition('trends','Google Trends alerts',['18:00'],[2],needs=['trends'],description='Only sourced search-interest spikes/collapses, with comparison window and geography.'),
 definition('sec','Insider & SEC radar',['19:00'],[1,4],needs=['filings'],description='Entered holdings and reported core snapshot: Form 4, 8-K, 13D and 13G, including amendments. Filing metadata is not a full-document analysis.'),
 definition('season','Earnings season recap',[],months=[1,4,7,10],needs=['earnings','expectations','history'],description='Results vs expectations, guidance/reaction, 1–2 year context, diary thesis changes, cross-tier patterns and next dates. Partial inputs are labeled.',enabled=False),
 definition('ownership','Institutional ownership review',['19:30'],months=[2,5,8,11],day=16,needs=['13f'],description='Runs on the 16th in reporting months. 19:30 is an editable provisional time. Confirm applicable 13F deadline and completeness; 13F is delayed, not current ownership.'),
 definition('diary','Investment diary review',['10:00'],day=1,needs=['diary'],description='Monthly logging nudge and review of your entries.'),
 definition('xscan','X Following timeline scan',['10:00','14:00','18:00'],needs=['x_live'],description='Background only. Following timeline, maximum 20-hour lookback, no videos or For You. Requires a permitted live connection.'),
 definition('xdigest','X daily market digest',['20:00'],needs=['x'],description='Source-handle and post-linked economic, political-economic and company roundup, followed by full-day reasoning. Manual imports are explicitly identified.'),
 definition('sentiment','Weekly sentiment tracker',[],[5],needs=['x','news'],description='Separate X and media sentiment, combined view and short analysis; observations are not population estimates.',enabled=False),
]

def slots(schedule,moment,timezone,activated):
    """Catch up only today's slots after activation; persistent slot keys survive DST/restarts."""
    local=moment.astimezone(ZoneInfo(timezone));date=local.date()
    if not schedule['enabled']:return []
    if schedule.get('days') is not None and date.weekday() not in schedule['days']:return []
    if schedule.get('months') is not None and date.month not in schedule['months']:return []
    if schedule.get('day') is not None and date.day!=schedule['day']:return []
    out=[]
    for clock in schedule['times']:
        h,m=map(int,clock.split(':'));due=dt.datetime.combine(date,dt.time(h,m),ZoneInfo(timezone))
        if activated<=due.astimezone(dt.timezone.utc)<=moment:
            out.append(f'{date.isoformat()}T{clock}')
    return out
