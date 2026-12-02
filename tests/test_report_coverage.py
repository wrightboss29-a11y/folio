import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from backend.store import Store,UTC
from backend.research.engine import Research

class ReportCoverageTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.s=Store(Path(self.temp.name)/'x.sqlite3');self.r=Research(self.s)
  for sym in ('NVDA','AMD'):
   i=self.s.instrument(sym);i['verified']=True;i['status']='watching';self.s.save_instrument(i)
 def test_week_ahead_includes_company_and_macro_dates_even_if_published_long_ago(self):
  moment=dt.datetime(2026,10,27,23,tzinfo=UTC)
  for id,symbol,kind,source,stamp in [('company','NVDA','company','Company (date only)','2026-10-28T16:00:00+00:00'),('fed','MACRO','macro','Federal Reserve FOMC Calendar','2026-10-28T04:00:00+00:00'),('fed-two','MACRO','macro','Federal Reserve FOMC Calendar','2026-10-29T04:00:00+00:00'),('past','AMD','company','Issuer','2026-10-27T12:00:00+00:00')]:
   self.s.ingest_event({'id':id,'symbol':symbol,'kind':kind,'title':id,'url':'https://example.com/calendar' if symbol=='MACRO' else 'https://example.com/'+id,'published_at':'2026-01-01T00:00:00+00:00','occurs_at':stamp,'source':source,'summary':''},notify=False)
  run=self.r.make_report('ahead','test',moment);body=json.loads(self.s.rows('SELECT body FROM report_runs WHERE id=?',(run,))[0]['body']);ids={e['id'] for e in body['evidence']}
  self.assertIn('company',ids);self.assertIn('fed',ids);self.assertIn('fed-two',ids);self.assertNotIn('past',ids)
  self.assertTrue(all('Manually confirmed event time' not in e['text'] for e in body['evidence']))
 def test_price_reports_keep_all_tickers_and_actual_source(self):
  for sym in ('NVDA','AMD'):
   self.s.put_bars(sym,[{'date':'2026-10-25','close':100,'volume':100},{'date':'2026-10-26','close':110,'volume':100}],source='Alpaca IEX · daily')
  run=self.r.make_report('tracker','test',dt.datetime(2026,10,26,22,tzinfo=UTC));body=json.loads(self.s.rows('SELECT body FROM report_runs WHERE id=?',(run,))[0]['body']);prices=[e for e in body['evidence'] if e['id'].startswith('price:')]
  self.assertEqual({e['symbol'] for e in prices},{'NVDA','AMD'});self.assertTrue(all(e['source']=='Alpaca IEX · daily' for e in prices))
 def test_multi_company_news_is_kept_when_a_tracked_symbol_matches(self):
  moment=dt.datetime(2026,10,26,22,tzinfo=UTC)
  for id,symbol in [('matching','NVDA, AMD'),('untracked','OTHER, NONE'),('broad','')]:
   item={'id':id,'title':id,'text':'Source excerpt','url':'https://example.com/'+id,'source':'Publisher','published_at':moment.isoformat(),'symbol':symbol}
   with self.s.db() as c:c.execute('INSERT INTO research_evidence VALUES(?,?,?,?)',(id,'news',json.dumps(item),moment.isoformat()))
  run=self.r.make_report('briefing','multi',moment);body=json.loads(self.s.rows('SELECT body FROM report_runs WHERE id=?',(run,))[0]['body']);ids={e['id'] for e in body['evidence']}
  self.assertTrue({'matching','broad'} <= ids);self.assertNotIn('untracked',ids)
 def test_imported_social_posts_expire_after_twenty_hours_in_each_report(self):
  moment=dt.datetime(2026,10,26,22,tzinfo=UTC)
  for id,age in [('recent',19),('boundary',20),('old',21)]:
   item={'id':id,'title':id,'text':'Post excerpt','url':'https://example.com/'+id,'source':'Account','published_at':(moment-dt.timedelta(hours=age)).isoformat(),'symbol':'NVDA'}
   with self.s.db() as c:c.execute('INSERT INTO research_evidence VALUES(?,?,?,?)',(id,'x',json.dumps(item),moment.isoformat()))
  for report in ('xdigest','sentiment'):
   run=self.r.make_report(report,'social-'+report,moment);body=json.loads(self.s.rows('SELECT body FROM report_runs WHERE id=?',(run,))[0]['body']);ids={e['id'] for e in body['evidence']}
   self.assertTrue({'recent','boundary'} <= ids);self.assertNotIn('old',ids)
if __name__=='__main__':unittest.main()

