import datetime as dt
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from backend.store import Store,UTC,parse_time
from backend.market_price_feeds import price_feed
from backend.providers import news_events,Collector
from backend.research.engine import Research,x_posts,has_substantive_excerpt,bound_model_evidence,document_sections,MODEL_EVIDENCE_MAX_CHARS
from backend.research.schedules import SCHEDULES,slots
from backend.research.ai import validate,validated_partial,PARTIAL_REVIEW_NOTICE,nodes,analyze

M=dt.datetime(2026,10,19,23,tzinfo=UTC)
class ResearchTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.store=Store(Path(self.temp.name)/'test.sqlite3');self.r=Research(self.store)
 def test_existing_database_migration(self):
  self.assertEqual(len(Research(self.store).schedules()),16);self.assertFalse(self.r.config()['enabled']);self.assertFalse(self.r.config()['auto_analyze'])
 def test_calendar_event_job_feed_is_compact_and_excludes_other_research(self):
  result={'facts':[{'quote':'Revenue 10.','source_id':'sec-fact:X:revenue:2026-06-30'}],
          'reasoning':[{'text':'Possible inference.','source_ids':['sec-fact:X:revenue:2026-06-30']}],
          'uncertainties':['Coverage is partial.'],'scope_note':'Bounded review.',
          'evidence':[{'id':'sec-fact:X:revenue:2026-06-30','title':'Revenue','url':'https://www.sec.gov/example','source':'SEC CompanyFacts','text':'A long source body that the calendar does not need.'}]}
  with self.store.db() as c:
   c.execute('INSERT INTO research_jobs VALUES(?,?,?,?,?,?,?,?)',('earnings-event:event-x','Event brief','ready','{}',json.dumps(result),None,M.isoformat(),M.isoformat()))
   c.execute('INSERT INTO research_jobs VALUES(?,?,?,?,?,?,?,?)',('auto-move:X:2026-10-19','Move brief','ready','{}',json.dumps(result),None,M.isoformat(),M.isoformat()))
  state=self.r.event_jobs()
  self.assertEqual([job['id'] for job in state['jobs']],['earnings-event:event-x'])
  self.assertNotIn('text',state['jobs'][0]['result']['evidence'][0])
  self.assertEqual(state['jobs'][0]['result']['facts'],result['facts'])
 def test_quarterly_review_feed_preserves_reported_facts_for_failed_and_pending_jobs(self):
  evidence={'id':'sec-fact:NVDA:revenue:2026-06-30','title':'Revenue','text':'Revenue = 100 USD; quarterly reporting period from 2026-04-01 to 2026-06-30','url':'https://www.sec.gov/Archives/edgar/data/1/2','source':'SEC CompanyFacts (10-Q)','published_at':M.isoformat(),'symbol':'NVDA'}
  payload={'evidence':[evidence,{'id':'other','text':'not a reported fact'}],'task':'internal task'}
  with self.store.db() as c:
   c.execute('INSERT INTO research_jobs VALUES(?,?,?,?,?,?,?,?)',('earnings-facts:NVDA:2026-06-30:2026-10-19','Quarterly review','error',json.dumps(payload),None,'Review failed',M.isoformat(),M.isoformat()))
   c.execute('INSERT INTO research_jobs VALUES(?,?,?,?,?,?,?,?)',('earnings-facts:NVDA:2026-06-30:2026-10-18','Quarterly review','queued',json.dumps(payload),None,None,M.isoformat(),M.isoformat()))
   c.execute('INSERT INTO research_jobs VALUES(?,?,?,?,?,?,?,?)',('auto-move:NVDA:2026-10-19','Move','queued',json.dumps(payload),None,None,M.isoformat(),M.isoformat()))
  state=self.r.earnings_jobs()
  self.assertEqual(len(state['jobs']),2)
  self.assertEqual({job['status'] for job in state['jobs']},{'error','queued'})
  for job in state['jobs']:
   self.assertEqual(job['reported_evidence'],[evidence])
   self.assertNotIn('payload',job)
 def test_quarterly_comparisons_use_available_facts_as_of_filing(self):
  rows=[]
  for end,filed,value in [('2026-06-30','2026-08-20',120),('2026-03-31','2026-05-01',100),('2025-06-30','2025-08-01',80),('2026-09-30','2026-10-20',130)]:
   rows.append({'symbol':'NVDA','metric':'revenue','period_end':end,'period_type':'quarter','period_start':'','filed':filed,'form':'10-Q','value':value,'unit':'USD','tag':'Revenue','accession':'1','source_url':'https://www.sec.gov/Archives/edgar/data/1/2'})
  rows.append(dict(rows[1],metric='net_income',filed='2026-09-01'))
  self.store.put_financial_facts('NVDA',rows)
  with self.store.db() as c:
   c.execute('INSERT INTO research_jobs VALUES(?,?,?,?,?,?,?,?)',('earnings-facts:NVDA:2026-06-30:2026-08-20','Quarterly review','queued','{}',None,None,M.isoformat(),M.isoformat()))
  job=self.r.earnings_jobs()['jobs'][0]
  self.assertEqual({e['id'] for e in job['comparison_evidence']},{f'sec-fact:NVDA:revenue:{date}' for date in ('2026-06-30','2026-03-31','2025-06-30')})
  self.assertEqual(job['reported_evidence'],[])
  self.assertTrue(all(e['url']=='https://www.sec.gov/Archives/edgar/data/1/2' for e in job['comparison_evidence']))
 def test_review_queue_includes_jobs_older_than_recent_history(self):
  with self.store.db() as c:
   c.execute('INSERT INTO research_jobs VALUES(?,?,?,?,?,?,?,?)',('old-queued','Old pending','queued','{}',None,None,'2025-01-01','2025-01-01'))
   for n in range(101):
    c.execute('INSERT INTO research_jobs VALUES(?,?,?,?,?,?,?,?)',(f'ready-{n}','Done','ready','{}',None,None,f'2026-01-01T00:00:{n:03d}',M.isoformat()))
  state=self.r.state()
  self.assertNotIn('old-queued',[job['id'] for job in state['jobs']])
  self.assertEqual(state['review_queue']['queued'],1)
  self.assertEqual(state['review_queue']['items'][0]['id'],'old-queued')
  self.assertNotIn('payload',state['review_queue']['items'][0])
 def test_queue_exposes_story_identity_without_private_payload(self):
  evidence={'id':'rss:news:old','title':'Story','text':'Story\nSource text','url':'https://example.com/story','source':'Fixture','published_at':M.isoformat(),'symbol':'NVDA'}
  with self.store.db() as c:
   payload={'task':'news','evidence':[evidence],'private':'do not expose'}
   c.execute('INSERT INTO research_jobs VALUES(?,?,?,?,?,?,?,?)',('old-news','News','queued',json.dumps(payload),None,None,M.isoformat(),M.isoformat()))
  item=self.r.state()['review_queue']['items'][0]
  self.assertEqual(item['story_evidence_id'],'rss:news:old')
  self.assertTrue(item['story_key'])
  self.assertNotIn('payload',item)
  self.assertNotIn('private',json.dumps(item))
 def test_review_queue_does_not_hide_failures_behind_waiting_work(self):
  with self.store.db() as c:
   for n in range(105):
    c.execute('INSERT INTO research_jobs VALUES(?,?,?,?,?,?,?,?)',(f'waiting-{n}','Waiting','queued','{}',None,None,M.isoformat(),M.isoformat()))
   c.execute('INSERT INTO research_jobs VALUES(?,?,?,?,?,?,?,?)',('failed','Failed','error','{}',None,'Review failed',M.isoformat(),M.isoformat()))
  queue=self.r.state()['review_queue']
  self.assertEqual(queue['queued'],105)
  self.assertEqual(queue['error'],1)
  self.assertIn('failed',[item['id'] for item in queue['items']])
 def test_recent_market_evidence_not_displaced_by_later_import_of_old_items(self):
  with self.store.db() as c:
   recent={'id':'recent','title':'Recent','text':'Recent source excerpt','url':'https://example.com/recent','source':'Fixture','published_at':'2026-10-30T12:00:00+00:00','symbol':''}
   c.execute('INSERT INTO research_evidence VALUES(?,?,?,?)',('recent','news',json.dumps(recent),'2026-10-30T12:00:00+00:00'))
   for n in range(501):
    old={**recent,'id':f'old-{n}','url':f'https://example.com/{n}','published_at':'2025-01-01T12:00:00+00:00'}
    c.execute('INSERT INTO research_evidence VALUES(?,?,?,?)',(old['id'],'news',json.dumps(old),'2026-10-31T12:00:00+00:00'))
  saved=self.r.state()['market_evidence']
  self.assertEqual(len(saved),500)
  self.assertEqual(saved[0]['id'],'recent')
 def test_future_dated_market_items_do_not_displace_current_news(self):
  recent={'id':'valid-now','title':'Recent','text':'Recent source','url':'https://example.com/recent','source':'Fixture','published_at':'2026-10-30T12:00:00+00:00','symbol':''}
  with self.store.db() as c:
   c.execute('INSERT INTO research_evidence VALUES(?,?,?,?)',(recent['id'],'news',json.dumps(recent),M.isoformat()))
   for n in range(501):
    future={**recent,'id':f'future-{n}','published_at':'2099-01-01T12:00:00+00:00'}
    c.execute('INSERT INTO research_evidence VALUES(?,?,?,?)',(future['id'],'news',json.dumps(future),M.isoformat()))
  self.assertEqual([item['id'] for item in self.r.state()['market_evidence']],['valid-now'])
 def test_briefing_guidance_migration_preserves_saved_schedule_controls(self):
  with self.store.db() as c:
   row=c.execute('SELECT body FROM report_schedules WHERE id=?',('briefing',)).fetchone();saved=json.loads(row['body']);saved.update(description='Old guidance',times=['12:15'],enabled=False);c.execute('UPDATE report_schedules SET body=? WHERE id=?',(json.dumps(saved),'briefing'))
  migrated=Research(self.store);brief=next(x for x in migrated.schedules() if x['id']=='briefing')
  self.assertIn('optical networking',brief['description']);self.assertEqual(brief['times'],['12:15']);self.assertFalse(brief['enabled'])
 def test_default_schedule_times(self):
  d={s['id']:s for s in self.r.schedules()};self.assertEqual(d['xscan']['times'],['10:00','14:00','18:00']);self.assertFalse(d['sentiment']['enabled']);self.assertFalse(d['season']['enabled']);self.assertEqual(d['ownership']['months'],[2,5,8,11])
 def test_unspecified_time_cannot_enable(self):
  with self.assertRaises(ValueError):self.r.update_schedule({'id':'sentiment','enabled':True})
  with self.assertRaises(ValueError):self.r.update_schedule({'id':'season','enabled':True,'times':['19:00']})
 def test_invalid_time_and_day(self):
  for p in [{'id':'diary','times':['24:00']},{'id':'diary','day':31},{'id':'diary','enabled':'yes'}]:
   with self.assertRaises(ValueError):self.r.update_schedule(p)
 def test_weekday_gate(self):
  s=next(x for x in SCHEDULES if x['id']=='earnings');a=M-dt.timedelta(days=30)
  self.assertEqual(slots(s,M,'America/New_York',a),['2026-10-19T07:00']);self.assertEqual(slots(s,M-dt.timedelta(days=1),'America/New_York',a),[])
 def test_month_and_ownership_gate(self):
  s=next(x for x in SCHEDULES if x['id']=='ownership');a=M-dt.timedelta(days=100)
  self.assertEqual(slots(s,dt.datetime(2026,10,16,23,59,tzinfo=UTC),'America/New_York',a),[])
  self.assertEqual(slots(s,dt.datetime(2026,11,16,23,59,tzinfo=UTC),'America/New_York',a),[])
  self.assertEqual(slots(s,dt.datetime(2026,11,17,1,tzinfo=UTC),'America/New_York',a),['2026-11-16T19:30'])
 def test_activation_no_backfill(self):
  s=next(x for x in SCHEDULES if x['id']=='earnings');self.assertEqual(slots(s,M,'America/New_York',M-dt.timedelta(hours=1)),[])
 def test_dst_slot_identity(self):
  s=dict(id='test',enabled=True,times=['01:30'],days=None,months=None,day=None);a=M-dt.timedelta(days=30)
  one=slots(s,dt.datetime(2026,11,1,5,45,tzinfo=UTC),'America/New_York',a);two=slots(s,dt.datetime(2026,11,1,6,45,tzinfo=UTC),'America/New_York',a);self.assertEqual(one,two)
 def test_restart_report_deduplication(self):
  a=self.r.make_report('briefing','2026-10-19T11:00',M);b=Research(self.store).make_report('briefing','2026-10-19T11:00',M)
  self.assertEqual(a,b);self.assertEqual(len(self.store.rows('SELECT * FROM report_runs')),1);self.assertEqual(len(self.store.rows('SELECT * FROM report_outbox')),1)
 def test_scheduled_report_remains_available_without_noise_inbox_alert(self):
  self.r.save_config({'enabled':True,'delivery':'both','model':'llama3.2:3b'})
  run_id=self.r.make_report('briefing','scheduled',M)
  self.assertEqual(len(self.store.rows('SELECT * FROM report_runs WHERE id=?',(run_id,))),1)
  self.assertEqual(len(self.store.rows('SELECT * FROM report_outbox WHERE run_id=?',(run_id,))),1)
  self.assertFalse(self.store.rows("SELECT * FROM alerts WHERE id LIKE 'report:%'"))
 def test_startup_briefing_runs_once_when_report_is_stale_and_new_evidence_exists(self):
  self.r.save_config({'enabled':True,'auto_analyze':True,'model':'llama3.2:3b'})
  self.r.make_report('briefing','scheduled-old',M-dt.timedelta(hours=8))
  self.r.import_evidence({'kind':'macro','items':[{'title':'Supply chain outlook','text':'Supply chain outlook\nManufacturers reported longer lead times across advanced packaging, networking equipment, and high voltage power systems this week. Several suppliers described elevated orders and continued construction activity.','url':'https://example.com/market-bulletin','source':'Market bulletin','published_at':(M-dt.timedelta(minutes=30)).isoformat()}]},M)
  first=self.r.startup_briefing(M);second=self.r.startup_briefing(M)
  self.assertTrue(first['created']);self.assertEqual(first['reason'],'new-source-evidence');self.assertFalse(second['created']);self.assertEqual(second['reason'],'briefing-fresh')
  runs=self.store.rows("SELECT * FROM report_runs WHERE schedule_id='briefing'");self.assertEqual(len(runs),2)
  body=json.loads(next(r['body'] for r in runs if r['id']==first['run_id']));self.assertTrue(body['analysis_job']);self.assertEqual(self.store.rows('SELECT status FROM research_jobs WHERE id=?',(body['analysis_job'],))[0]['status'],'queued')
 def test_startup_briefing_finds_recent_evidence_behind_old_backfill(self):
  self.r.save_config({'enabled':True,'auto_analyze':True,'model':'llama3.2:3b'})
  self.r.make_report('briefing','scheduled-old-backfill',M-dt.timedelta(hours=8))
  recent={'id':'recent-startup','title':'Recent supply update','text':'Recent supply update\nManufacturers reported longer lead times across advanced packaging and networking equipment while demand for power systems increased this week.','url':'https://example.com/recent-startup','source':'Fixture','published_at':(M-dt.timedelta(minutes=10)).isoformat(),'symbol':''}
  with self.store.db() as c:
   c.execute('INSERT INTO research_evidence VALUES(?,?,?,?)',(recent['id'],'news',json.dumps(recent),(M-dt.timedelta(minutes=5)).isoformat()))
   for n in range(501):
    old={**recent,'id':f'archive-{n}','published_at':(M-dt.timedelta(days=365)).isoformat()}
    c.execute('INSERT INTO research_evidence VALUES(?,?,?,?)',(old['id'],'news',json.dumps(old),M.isoformat()))
  result=self.r.startup_briefing(M)
  self.assertTrue(result['created'])
 def test_startup_briefing_waits_for_fresh_report_or_new_source_evidence(self):
  self.r.save_config({'enabled':True,'auto_analyze':True,'model':'llama3.2:3b'})
  fresh=self.r.make_report('briefing','scheduled-fresh',M-dt.timedelta(hours=2))
  result=self.r.startup_briefing(M);self.assertFalse(result['created']);self.assertEqual(result['reason'],'briefing-fresh');self.assertEqual(result['run_id'],fresh)
  stale_store=Store(Path(self.temp.name)/'stale.sqlite3');stale_research=Research(stale_store);stale_research.save_config({'enabled':True,'auto_analyze':True,'model':'llama3.2:3b'})
  stale=stale_research.make_report('briefing','scheduled-stale',M-dt.timedelta(hours=8))
  result=stale_research.startup_briefing(M);self.assertFalse(result['created']);self.assertEqual(result['reason'],'no-new-source-evidence');self.assertEqual(result['run_id'],stale)
 def test_scheduler_persists_slots(self):
  with self.store.db() as c:c.execute('UPDATE report_schedules SET activated_at=?',( (M-dt.timedelta(days=3)).isoformat(),))
  self.r.tick(M,process=False);n=len(self.store.rows('SELECT * FROM report_runs'));self.r.tick(M,process=False);self.assertEqual(len(self.store.rows('SELECT * FROM report_runs')),n)
 def test_missing_data_does_not_claim_no_notable_events(self):
  id=self.r.make_report('notable',moment=M);body=json.loads(self.store.rows('SELECT body FROM report_runs WHERE id=?',(id,))[0]['body']);self.assertTrue(body['gaps']);self.assertIn('does not establish',body['observations'][0]);self.assertIsNone(body['analysis_job'])
 def test_sec_radar_keeps_metadata_source_only(self):
  self.r.save_config({'enabled':True,'model':'llama3.2:3b'})
  self.store.ingest_event({'id':'filing:nvda-form4','symbol':'NVDA','kind':'filing','title':'NVDA filed 4','summary':'metadata only','url':'https://www.sec.gov/Archives/edgar/data/1/2/form4.htm','source':'SEC EDGAR','published_at':(M-dt.timedelta(hours=1)).isoformat()},notify=False)
  id=self.r.make_report('sec','weekly-sec',M)
  body=json.loads(self.store.rows('SELECT body FROM report_runs WHERE id=?',(id,))[0]['body'])
  self.assertIsNone(body['analysis_job'])
  self.assertIn('metadata',body['analysis_note'])
  self.assertEqual(self.store.rows('SELECT COUNT(*) n FROM research_jobs')[0]['n'],0)
 def test_xscan_never_notifies_or_enters_chat_outbox(self):
  self.r.make_report('xscan','slot',M);self.assertFalse(self.store.rows('SELECT * FROM alerts'));self.assertFalse(self.store.rows('SELECT * FROM report_outbox'));self.assertEqual(self.store.rows('SELECT status FROM report_runs')[0]['status'],'blocked')
 def test_copy_is_not_delivery(self):
  id=self.r.make_report('diary',moment=M);self.r.post('outbox/copied',{'id':id});self.assertEqual(self.store.rows('SELECT status FROM report_outbox')[0]['status'],'copied_unconfirmed')
 def test_diary_report(self):
  self.r.add_diary({'symbol':'NVDA','body':'Watch the source evidence.'});id=self.r.make_report('diary');self.assertIn('Watch the source evidence.',self.r.markdown(id))
 def test_no_ai_without_enable(self):
  with self.assertRaises(ValueError):self.r.enqueue('x',[{'id':'a','text':'data'}],'test')
 def test_document_section_reviews_are_available_by_source(self):
  self.r.save_config({'enabled':True,'model':'local-test'})
  document=self.r.add_document({'title':'Company update','text':'Source text for an update.','symbol':'NVDA'})
  jobs=self.r.analyze_document(document)
  self.assertEqual({row['job_id'] for row in self.store.rows('SELECT job_id FROM research_priority')},set(jobs))
  sections=self.r.document_jobs()['jobs']
  self.assertEqual([item['id'] for item in sections],jobs)
  self.assertEqual(sections[0]['document_id'],document)
  self.assertEqual(sections[0]['status'],'queued')
  filing=self.r.enqueue('SEC filing',[{'id':'filing:one','text':'Filing metadata'}],'test',job_id='filing-review')
  result={'facts':[],'reasoning':[],'uncertainties':[],'evidence':[{'id':'sec-document:'+document,'text':'Source text'}]}
  with self.store.db() as c:c.execute("UPDATE research_jobs SET status='ready',result=? WHERE id=?",(json.dumps(result),filing))
  sections=self.r.document_jobs()['jobs']
  self.assertEqual({item['document_id'] for item in sections},{document})
  self.assertEqual({item['id'] for item in sections},set(jobs+[filing]))
 def test_automatic_news_waits_for_queue_capacity_and_resumes(self):
  self.r.save_config({'enabled':True,'model':'local-test','auto_analyze':True,'auto_filings':False,'auto_events':False,'auto_moves':False,'auto_technicals':False})
  with self.store.db() as c:
   for n in range(100):c.execute('INSERT INTO research_jobs VALUES(?,?,?,?,?,?,?,?)',(f'backlog-{n}','Saved','queued',json.dumps({'evidence':[]}),None,None,M.isoformat(),M.isoformat()))
  with patch.object(self.r,'schedules',return_value=[]),patch.object(self.r,'auto_analyze_market_evidence') as market:
   self.r.tick(M,process=False);market.assert_not_called()
   self.assertIn('wait for queue capacity',self.store.rows("SELECT message FROM sources WHERE id='research'")[0]['message'])
   with self.store.db() as c:c.execute("UPDATE research_jobs SET status='ready' WHERE id='backlog-0'")
   self.r.tick(M,process=False);market.assert_called_once_with(M,limit=1)
  self.assertTrue(self.r.enqueue('Manual request',[{'id':'manual','text':'Source fact'}],'test'))
 def test_recent_move_follows_explicit_request_before_old_backlog(self):
  self.r.save_config({'enabled':True,'model':'local-test'})
  for job in ('old-job','auto-move:NVDA:today','manual-job'):
   self.r.enqueue(job,[{'id':job,'text':f'Fact for {job}.'}],'test',job_id=job)
  with self.store.db() as c:
   c.execute("UPDATE research_jobs SET created_at=datetime('now','-2 days') WHERE id='old-job'")
   c.execute("INSERT INTO research_priority VALUES(?,datetime('now'))",('manual-job',))
  answer={'facts':[],'reasoning':[],'uncertainties':[]}
  with patch('backend.research.engine.ai.model_names',return_value=['local-test']),patch('backend.research.engine.ai.analyze',return_value=answer):
   self.r.process_one();self.r.process_one()
  statuses={r['id']:r['status'] for r in self.store.rows('SELECT id,status FROM research_jobs')}
  self.assertEqual(statuses['manual-job'],'ready');self.assertEqual(statuses['auto-move:NVDA:today'],'ready');self.assertEqual(statuses['old-job'],'queued')
 def test_local_ai_input_is_bounded_and_reports_partial_source_coverage(self):
  self.r.save_config({'enabled':True,'model':'llama3.2:3b'})
  evidence=[{'id':f'news-{n}','title':f'News item {n}','text':('Source details and attributed facts. '*80),'url':f'https://example.com/{n}','source':'Publisher','published_at':M.isoformat(),'symbol':'NVDA'} for n in range(24)]
  job=self.r.enqueue('Bounded briefing',evidence,'Summarize the supplied evidence and explain possible market context.')
  payload=json.loads(self.store.rows('SELECT payload FROM research_jobs WHERE id=?',(job,))[0]['payload'])
  self.assertLessEqual(len(json.dumps(payload['evidence'],ensure_ascii=False)),MODEL_EVIDENCE_MAX_CHARS)
  self.assertLess(len(payload['evidence']),len(evidence))
  self.assertIn(f"{len(payload['evidence'])} of 24 supplied sources",payload['scope_note'])
  single,note=bound_model_evidence([{'id':'filing','text':'x'*20000}])
  self.assertLessEqual(len(single[0]['text']),8000);self.assertIn('1 of 1 supplied sources',note)
 def test_legacy_queued_prompt_is_bounded_before_local_inference(self):
  self.r.save_config({'enabled':True,'model':'llama3.2:3b'})
  job='legacy-overbudget';payload={'model':'llama3.2:3b','node':'local','evidence':[{'id':'filing','title':'Long filing','text':'Exact source sentence. '*1000,'url':'https://example.com/filing','source':'SEC','published_at':M.isoformat(),'symbol':'NVDA'}],'task':'Analyze this filing.'}
  with self.store.db() as c:c.execute('INSERT INTO research_jobs VALUES(?,?,?,?,?,?,?,?)',(job,'Legacy filing','queued',json.dumps(payload),None,None,M.isoformat(),M.isoformat()))
  answer={'facts':[],'reasoning':[],'uncertainties':[]}
  with patch('backend.research.engine.ai.model_names',return_value=['llama3.2:3b']),patch('backend.research.engine.ai.analyze',return_value=answer) as model:
   self.r.process_one()
  sent=model.call_args.args[1]
  self.assertLessEqual(len(json.dumps(sent,ensure_ascii=False)),MODEL_EVIDENCE_MAX_CHARS)
  row=self.store.rows('SELECT status,result,payload FROM research_jobs WHERE id=?',(job,))[0]
  self.assertEqual(row['status'],'ready');scope=json.loads(row['result'])['scope_note'];self.assertIn('bounded excerpts',scope);self.assertEqual(scope.count('bounded excerpts'),1)
 def test_pending_job_follows_selected_model_and_records_original(self):
  self.r.save_config({'enabled':True,'model':'old-model'})
  job=self.r.enqueue('Switch test',[{'id':'a','text':'A source fact.'}],'test')
  self.r.save_config({'model':'new-model'})
  answer={'facts':[{'quote':'A source fact.','source_id':'a'}],'reasoning':[],'uncertainties':[]}
  with patch('backend.research.engine.ai.model_names',return_value=['new-model']),patch('backend.research.ai.analyze',return_value=answer) as model:
   self.r.process_one()
  self.assertEqual(model.call_args.args[0],'new-model')
  result=json.loads(self.store.rows('SELECT result FROM research_jobs WHERE id=?',(job,))[0]['result'])
  self.assertEqual(result['model'],'new-model');self.assertEqual(result['queued_model'],'old-model')
 def test_partial_quarterly_review_discloses_omitted_points_in_scope(self):
  self.r.save_config({'enabled':True,'model':'local-test'})
  job=self.r.enqueue('NVDA ? SEC quarterly earnings facts',[{'id':'a','text':'Revenue rose 10%.'}],'test',job_id='earnings-facts:NVDA:2026-06-30:2026-10-19')
  answer={'facts':[{'quote':'Revenue rose 10%.','source_id':'a'}],'reasoning':[],'uncertainties':[PARTIAL_REVIEW_NOTICE]}
  with patch('backend.research.engine.ai.model_names',return_value=['local-test']),patch('backend.research.ai.analyze',return_value=answer) as model:self.r.process_one()
  self.assertTrue(model.call_args.kwargs['allow_partial'])
  row=self.store.rows('SELECT status,result FROM research_jobs WHERE id=?',(job,))[0]
  self.assertEqual(row['status'],'ready');self.assertIn(PARTIAL_REVIEW_NOTICE,json.loads(row['result'])['scope_note'])
 def test_regular_review_discloses_verified_partial_output(self):
  self.r.save_config({'enabled':True,'model':'local-test'})
  job=self.r.enqueue('NVDA news review',[{'id':'source','text':'The company announced a new facility.'}],'Summarize only this excerpt.')
  answer={'facts':[{'quote':'The company announced a new facility.','source_id':'source'}],'reasoning':[],'uncertainties':[PARTIAL_REVIEW_NOTICE]}
  with patch('backend.research.engine.ai.model_names',return_value=['local-test']),patch('backend.research.ai.analyze',return_value=answer) as model:self.r.process_one()
  self.assertTrue(model.call_args.kwargs['allow_partial'])
  row=self.store.rows('SELECT status,result FROM research_jobs WHERE id=?',(job,))[0]
  result=json.loads(row['result'])
  self.assertEqual(row['status'],'ready');self.assertEqual(result['facts'],answer['facts'])
  self.assertIn(PARTIAL_REVIEW_NOTICE,result['uncertainties']);self.assertIn(PARTIAL_REVIEW_NOTICE,result['scope_note'])
 def test_retry_puts_failed_job_at_front_of_queue(self):
  self.r.save_config({'enabled':True,'model':'local-test'})
  job=self.r.enqueue('Failed saved-evidence review',[{'id':'source','text':'Source fact.'}],'Review this saved source.')
  with self.store.db() as c:c.execute("UPDATE research_jobs SET status='error',error='Earlier validation failure' WHERE id=?",(job,))
  self.assertTrue(self.r.post('retry',{'id':job}))
  row=self.store.rows('SELECT status,error FROM research_jobs WHERE id=?',(job,))[0]
  self.assertEqual((row['status'],row['error']),('queued',None))
  self.assertEqual(self.store.rows('SELECT job_id FROM research_priority WHERE job_id=?',(job,))[0]['job_id'],job)
  self.assertTrue(self.r.wake.is_set())
  self.assertFalse(self.r.post('retry',{'id':'missing'}))
 def test_offline_worker_keeps_job_queued_until_model_is_available(self):
  self.r.save_config({'enabled':True,'model':'qwen3:4b','node':'local'})
  job=self.r.enqueue('Offline test',[{'id':'a','text':'A source fact.'}],'test')
  with patch('backend.research.engine.ai.model_names',side_effect=OSError('worker offline')):
   self.r.process_one()
  row=self.store.rows('SELECT status,error FROM research_jobs WHERE id=?',(job,))[0]
  self.assertEqual(row['status'],'queued');self.assertIsNone(row['error']);self.assertEqual(self.r.model_status['status'],'offline')
 def test_transient_worker_failures_are_requeued_after_restart(self):
  self.r.save_config({'enabled':True,'model':'qwen3:4b','node':'local'})
  jobs=[self.r.enqueue('Retry after restart '+error,[{'id':error,'text':'A source fact.'}],'test') for error in ['URLError','TimeoutError','ConnectionResetError','ConnectionAbortedError','BrokenPipeError']]
  with self.store.db() as c:
   for job,error in zip(jobs,['URLError','TimeoutError','ConnectionResetError','ConnectionAbortedError','BrokenPipeError']):c.execute("UPDATE research_jobs SET status='error',error=? WHERE id=?",(f'Local analysis failed: {error}. No unverified output was published. Check the worker/model, then retry.',job))
  Research(self.store)
  rows=self.store.rows('SELECT status,error FROM research_jobs')
  self.assertEqual(len(rows),5);self.assertTrue(all(row['status']=='queued' and row['error'] is None for row in rows))
 def test_worker_disconnect_during_review_waits_and_resumes(self):
  self.r.save_config({'enabled':True,'model':'local-test','node':'local'})
  job=self.r.enqueue('Interrupted review',[{'id':'a','text':'A source fact.'}],'test')
  with patch('backend.research.engine.ai.model_names',side_effect=[['local-test'],OSError('offline')]),patch('backend.research.ai.analyze',side_effect=ConnectionResetError('disconnected')):
   self.r.process_one()
  row=self.store.rows('SELECT status,error FROM research_jobs WHERE id=?',(job,))[0]
  self.assertEqual(row['status'],'queued');self.assertIn('waiting to retry',row['error'])
  answer={'facts':[{'quote':'A source fact.','source_id':'a'}],'reasoning':[],'uncertainties':[]}
  self.r._last_model_probe=0
  with patch('backend.research.engine.ai.model_names',return_value=['local-test']),patch('backend.research.ai.analyze',return_value=answer):self.r.process_one()
  self.assertEqual(self.store.rows('SELECT status FROM research_jobs WHERE id=?',(job,))[0]['status'],'ready')
 def test_oversized_context_http_failure_is_bounded_and_requeued_once(self):
  evidence=[{'id':f'source-{n}','title':f'Source {n}','text':'Source detail. '*120,'url':f'https://example.com/{n}','source':'Publisher','published_at':M.isoformat(),'symbol':''} for n in range(24)]
  payload={'model':'llama3.2:3b','node':'local','evidence':evidence,'task':'Analyze source excerpts.'};job='over-context-http'
  with self.store.db() as c:c.execute('INSERT INTO research_jobs VALUES(?,?,?,?,?,?,?,?)',(job,'Over-context report','error',json.dumps(payload),None,'Local analysis failed: HTTPError. No unverified output was published.',M.isoformat(),M.isoformat()))
  Research(self.store)
  row=self.store.rows('SELECT status,error,payload FROM research_jobs WHERE id=?',(job,))[0];saved=json.loads(row['payload'])
  self.assertEqual(row['status'],'queued');self.assertIsNone(row['error']);self.assertLessEqual(len(json.dumps(saved['evidence'],ensure_ascii=False)),MODEL_EVIDENCE_MAX_CHARS)
  with self.store.db() as c:c.execute("UPDATE research_jobs SET status='error',error=? WHERE id=?",('Local analysis failed: HTTPError. No unverified output was published.',job))
  Research(self.store)
  self.assertEqual(self.store.rows('SELECT status FROM research_jobs WHERE id=?',(job,))[0]['status'],'error')
 def test_earnings_fact_analysis_uses_linked_sec_periods(self):
  self.store.save_instrument({'symbol':'NVDA','name':'NVIDIA Corporation','groups':['AI'],'status':'watching','verified':True,'cik':'1045810'})
  self.r.save_config({'enabled':True,'model':'qwen3:4b','node':'local'})
  rows=[]
  for year,amount in [(2023,10),(2024,14),(2025,18),(2026,25)]:
   end=f'{year}-07-31';filed=f'{year}-08-20';accession=f'0001045810-{str(year)[2:]}-000001'
   for metric,value,tag in [('revenue',amount*1_000_000_000,'RevenueFromContractWithCustomerExcludingAssessedTax'),('net_income',amount*100_000_000,'NetIncomeLoss')]:
    rows.append({'symbol':'NVDA','metric':metric,'period_end':end,'period_type':'quarter','period_start':f'{year}-05-01','filed':filed,'form':'10-Q','value':value,'unit':'USD','tag':tag,'accession':accession,'source_url':f'https://www.sec.gov/Archives/edgar/data/1045810/{accession.replace("-","")}/{accession}.txt'})
  self.store.put_financial_facts('NVDA',rows)
  job_id=self.r.analyze_earnings_facts('NVDA')
  job=self.store.rows('SELECT payload FROM research_jobs WHERE id=?',(job_id,))[0];payload=json.loads(job['payload'])
  self.assertEqual(len(payload['evidence']),8)
  self.assertEqual({e['published_at'][:4] for e in payload['evidence']},{'2023','2024','2025','2026'})
  self.assertTrue(all(e['url'].startswith('https://www.sec.gov/Archives/edgar/data/') for e in payload['evidence']))
  self.assertIn('Do not claim that these facts caused a stock move',payload['task'])
  self.assertIn('distinguish sequential from year-over-year comparisons',payload['task'])
  self.assertIn('A single reported value is a fact, not an implication',payload['task'])
  self.assertIn('not a consensus estimate',payload['evidence'][0]['text'])
 def test_earnings_analysis_rejects_non_sec_instrument(self):
  self.store.save_instrument({'symbol':'ETF1','name':'Leveraged ETF','groups':['Tactical'],'status':'watching','verified':True,'cik':'9999999'})
  with self.store.db() as c:c.execute('INSERT INTO instrument_profiles VALUES(?,?)',('ETF1',json.dumps({'sec_eligible':False})))
  with self.assertRaisesRegex(ValueError,'SEC-mapped public company'):self.r.analyze_earnings_facts('ETF1')
 def test_jobs_cache_and_recover(self):
  self.r.save_config({'enabled':True,'model':'local-test'});a=self.r.enqueue('a',[{'id':'a','text':'data'}],'test');b=self.r.enqueue('b',[{'id':'a','text':'data'}],'test');self.assertEqual(a,b)
  with self.store.db() as c:c.execute("UPDATE research_jobs SET status='running'")
  Research(self.store);self.assertEqual(self.store.rows('SELECT status FROM research_jobs')[0]['status'],'queued')
 def test_invalid_ai_publishes_no_result(self):
  self.r.save_config({'enabled':True,'model':'local-test'});self.r.enqueue('a',[{'id':'a','text':'data'}],'test')
  with patch('backend.research.engine.ai.model_names',return_value=['local-test']),patch('backend.research.ai.analyze',side_effect=ValueError('secret model response')):self.r.process_one()
  j=self.store.rows('SELECT * FROM research_jobs')[0];self.assertEqual(j['status'],'error');self.assertIsNone(j['result']);self.assertNotIn('secret',j['error'])
 def test_document_sections_cover_all_text(self):
  self.r.save_config({'enabled':True,'model':'local-test'});id=self.r.add_document({'title':'Report','text':'a'*13000});jobs=self.r.analyze_document(id);self.assertEqual(len(jobs),3)
  text=''.join(json.loads(r['payload'])['evidence'][0]['text'] for r in self.store.rows('SELECT payload FROM research_jobs ORDER BY created_at'));self.assertEqual(len(text),13000)
 def test_document_sections_prefer_paragraph_boundaries_without_losing_text(self):
  source='A'*3500+'\n\n'+'B'*3500+'\n\n'+'C'*3500
  sections=document_sections(source)
  self.assertEqual(''.join(sections),source)
  self.assertTrue(all(len(section)<=6000 for section in sections))
  self.assertTrue(sections[0].endswith('\n\n'))
 def test_document_size_limit(self):
  with self.assertRaises(ValueError):self.r.add_document({'title':'Report','text':'a'*120001})
 def test_research_state_has_no_secrets(self):
  serialized=json.dumps(self.r.state());self.assertNotIn('token_env',serialized);self.assertEqual(self.r.state()['delivery']['status'],'pending_bridge')
 def test_import_requires_context(self):
  item={'title':'Activity','text':'Report','url':'https://example.com/report','published_at':(M-dt.timedelta(hours=1)).isoformat()}
  for kind in ['trends','options','13f','analysts','expectations']:
   with self.assertRaises(ValueError):self.r.import_evidence({'kind':kind,'items':[item]},M)
 def test_evidence_deduplicates(self):
  p={'kind':'macro','items':[{'title':'Release','text':'Data','url':'https://example.com/release','published_at':(M-dt.timedelta(hours=1)).isoformat()}]};self.assertEqual(self.r.import_evidence(p,M)['added'],1);self.assertEqual(self.r.import_evidence(p,M)['added'],0)
 def test_13f_requires_true_deadline_confirmation(self):
  p={'kind':'13f','items':[{'title':'13F','text':'Data','url':'https://example.com/13f','published_at':(M-dt.timedelta(hours=1)).isoformat(),'period':'Q3','deadline_confirmed':'yes','coverage':'partial'}]}
  with self.assertRaises(ValueError):self.r.import_evidence(p,M)

class ProvenanceTests(unittest.TestCase):
 def setUp(self):self.e=[{'id':'a','text':'Revenue rose 10%.','title':'Report'}];self.good={'facts':[{'quote':'Revenue rose 10%.','source_id':'a'}],'reasoning':[{'text':'This may imply expansion; comparison context is missing.','source_ids':['a']}],'uncertainties':['The excerpt does not specify whether the revenue increase is recurring.']}
 def test_valid_output(self):self.assertEqual(validate(self.good,self.e),self.good)
 def test_reasoning_rejects_new_numerals_without_calculator_evidence(self):
  self.good['reasoning'][0]['text']='Revenue could reach 90 percent.'
  with self.assertRaisesRegex(ValueError,'number absent'):validate(self.good,self.e)
 def test_numeral_must_exist_in_cited_source_not_unrelated_source(self):
  self.e.append({'id':'b','text':'Unrelated context contains 90.'})
  self.good['reasoning'][0]['text']='Revenue may reach 90 percent.'
  with self.assertRaisesRegex(ValueError,'number absent'):validate(self.good,self.e)
 def test_numeral_presence_normalizes_decimal_formatting(self):
  self.good['reasoning'][0]['text']='The 10.0 percent increase may be relevant, but comparison context is missing.'
  self.assertEqual(validate(self.good,self.e),self.good)
 def test_fabricated_quote_rejected(self):
  self.good['facts'][0]['quote']='Revenue rose 90%.'
  with self.assertRaises(ValueError):validate(self.good,self.e)
 def test_fabricated_citation_rejected(self):
  self.good['reasoning'][0]['source_ids']=['invented']
  with self.assertRaises(ValueError):validate(self.good,self.e)
 def test_trade_call_rejected(self):
  self.good['reasoning'][0]['text']='You should buy now.'
  with self.assertRaises(ValueError):validate(self.good,self.e)
 def test_generated_link_rejected(self):
  self.good['reasoning'][0]['text']='See https://fake.example'
  with self.assertRaises(ValueError):validate(self.good,self.e)
 def test_repeated_quotes_are_rejected_even_with_whitespace_differences(self):
  self.good['facts'].append({'quote':'Revenue  rose 10%.','source_id':'a'})
  with self.assertRaisesRegex(ValueError,'repeated a source quote'):validate(self.good,self.e)
 def test_repeated_reasoning_is_rejected_case_insensitively(self):
  self.good['reasoning'].append({'text':'this may imply expansion; comparison context is missing.','source_ids':['a']})
  with self.assertRaisesRegex(ValueError,'repeated a reasoning point'):validate(self.good,self.e)
 def test_reasoning_that_paraphrases_a_cited_fact_is_rejected(self):
  evidence=[{'id':'sec','text':'We operate in one reportable segment as a single, integrated enterprise.'}]
  result={'facts':[{'quote':'We operate in one reportable segment as a single, integrated enterprise.','source_id':'sec'}],
          'reasoning':[{'text':'Lumentum Holdings Inc. operates in one reportable segment as a single, integrated enterprise.','source_ids':['sec']}],
          'uncertainties':[]}
  with self.assertRaisesRegex(ValueError,'repeated a reported fact'):validate(result,evidence)
 def test_partial_review_omits_a_fact_restatement_but_keeps_the_quote(self):
  evidence=[{'id':'sec','text':'We operate in one reportable segment as a single, integrated enterprise.'}]
  result={'facts':[{'quote':'We operate in one reportable segment as a single, integrated enterprise.','source_id':'sec'}],
          'reasoning':[{'text':'Lumentum Holdings Inc. operates in one reportable segment as a single, integrated enterprise.','source_ids':['sec']}],
          'uncertainties':[]}
  partial=validated_partial(result,evidence)
  self.assertEqual(partial['facts'],result['facts']);self.assertEqual(partial['reasoning'],[])
  self.assertIn(PARTIAL_REVIEW_NOTICE,partial['uncertainties'])
 def test_reasoning_that_paraphrases_another_source_sentence_is_rejected(self):
  evidence=[{'id':'sec','text':'We operate in one reportable segment as a single, integrated enterprise. Our business and operating results depend significantly on general market and economic conditions.'}]
  result={'facts':[{'quote':'We operate in one reportable segment as a single, integrated enterprise.','source_id':'sec'}],
          'reasoning':[{'text':"The company's business and operating results depend significantly on general market and economic conditions.",'source_ids':['sec']}],
          'uncertainties':[]}
  with self.assertRaisesRegex(ValueError,'repeated a reported fact'):validate(result,evidence)
 def test_reasoning_summary_without_a_distinct_inference_is_rejected(self):
  evidence=[{'id':'ibm','text':'Here we demonstrate four L-couplers operating between two 120-qubit IBM Nighthawk R1 superconducting qubit processors.'}]
  result={'facts':[{'quote':evidence[0]['text'],'source_id':'ibm'}],
          'reasoning':[{'text':'The article demonstrates the connection of two 120-qubit processors using meter-scale quantum interconnects.','source_ids':['ibm']}],
          'uncertainties':[]}
  with self.assertRaisesRegex(ValueError,'distinct possible inference'):validate(result,evidence)
 def test_generic_hypothetical_uncertainty_is_rejected(self):
  evidence=[{'id':'ibm','text':'Here we demonstrate four L-couplers operating between two 120-qubit IBM Nighthawk R1 superconducting qubit processors.'}]
  result={'facts':[{'quote':evidence[0]['text'],'source_id':'ibm'}],'reasoning':[],
          'uncertainties':['The researchers may have used different materials or techniques for the quantum interconnects.']}
  with self.assertRaisesRegex(ValueError,'source-specific evidence gap'):validate(result,evidence)
  partial=validated_partial(result,evidence)
  self.assertEqual(partial['uncertainties'],[PARTIAL_REVIEW_NOTICE])
 def test_uncertainty_cannot_be_only_a_restatement_of_a_source_fact(self):
  evidence=[{'id':'sec','text':'The company fiscal year 2027 is a 53-week year ending July 3, 2027.'}]
  result={'facts':[],'reasoning':[],
          'uncertainties':['The company fiscal year 2027 is a 53-week year ending July 3, 2027.']}
  with self.assertRaisesRegex(ValueError,'without identifying a specific open question'):validate(result,evidence)
 def test_specific_source_uncertainty_is_not_removed_as_a_fact_restatement(self):
  evidence=[{'id':'sec','text':'The impact of tariffs will depend on customer negotiations and mitigation actions.'}]
  result={'facts':[{'quote':'The impact of tariffs will depend on customer negotiations and mitigation actions.','source_id':'sec'}],
          'reasoning':[],
          'uncertainties':['The ultimate tariff impact remains unclear because it depends on customer negotiations and mitigation actions.']}
  self.assertEqual(validate(result,evidence),result)
 def test_partial_sec_review_drops_fact_like_reasoning_and_plain_fact_uncertainties(self):
  evidence=[{'id':'sec','text':'We operate in one reportable segment as a single, integrated enterprise. Our business and operating results depend significantly on general market and economic conditions. The company fiscal year 2027 is a 53-week year ending July 3, 2027.'}]
  result={'facts':[{'quote':'We operate in one reportable segment as a single, integrated enterprise.','source_id':'sec'}],
          'reasoning':[{'text':"The company's business and operating results depend significantly on general market and economic conditions.",'source_ids':['sec']}],
          'uncertainties':['The company fiscal year 2027 is a 53-week year ending July 3, 2027.']}
  partial=validated_partial(result,evidence)
  self.assertEqual(partial['facts'],result['facts']);self.assertEqual(partial['reasoning'],[])
  self.assertEqual(partial['uncertainties'],[PARTIAL_REVIEW_NOTICE])
 def test_repeated_uncertainties_are_rejected_after_normalization(self):
  self.good['uncertainties']=['The excerpt does not specify whether the revenue change is recurring.','THE EXCERPT DOES NOT SPECIFY WHETHER THE REVENUE CHANGE IS RECURRING!']
  with self.assertRaisesRegex(ValueError,'repeated an uncertainty'):validate(self.good,self.e)
 def test_partial_review_keeps_only_verified_points_and_discloses_omissions(self):
  self.good['reasoning'][0]['text']='Revenue may reach 90 percent.'
  result=validated_partial(self.good,self.e)
  self.assertEqual(result['facts'],self.good['facts']);self.assertEqual(result['reasoning'],[])
  self.assertIn(PARTIAL_REVIEW_NOTICE,result['uncertainties']);self.assertEqual(validate(result,self.e),result)
 def test_partial_review_requires_a_verified_source_fact(self):
  self.good['facts'][0]['quote']='Revenue rose 90%.'
  with self.assertRaisesRegex(ValueError,'No verified partial'):validated_partial(self.good,self.e)
 def test_partial_salvage_requires_explicit_opt_in_after_repair(self):
  self.good['reasoning'][0]['text']='Revenue may reach 90 percent.'
  answer={'choices':[{'message':{'content':json.dumps(self.good)}}]}
  with patch.dict(os.environ,{'FOLIO_LOCAL_ENGINE':'llamacpp'}),patch('backend.research.ai.model_names',return_value=['local-test']),patch('backend.research.ai.call',side_effect=[answer,answer]):
   with self.assertRaisesRegex(ValueError,'number absent'):analyze('local-test',self.e)
  with patch.dict(os.environ,{'FOLIO_LOCAL_ENGINE':'llamacpp'}),patch('backend.research.ai.model_names',return_value=['local-test']),patch('backend.research.ai.call',side_effect=[answer,answer]):
   result=analyze('local-test',self.e,allow_partial=True)
  self.assertEqual(result['reasoning'],[]);self.assertIn(PARTIAL_REVIEW_NOTICE,result['uncertainties'])
 def test_remote_node_requires_private_https_and_secret(self):
  for address in ['http://192.168.1.1','https://public.example','https://abc.ts.net/path']:
   with patch.dict(os.environ,{'FOLIO_AI_NODES':json.dumps([{'id':'mac','url':address,'token_env':'TEST_TOKEN'}]),'TEST_TOKEN':'test'}):
    with self.assertRaises(ValueError):nodes()
 def test_node_does_not_leak_token_in_public_id(self):
  with patch.dict(os.environ,{'FOLIO_AI_NODES':json.dumps([{'id':'mac','url':'https://mac.private.ts.net','token_env':'TEST_TOKEN'}]),'TEST_TOKEN':'secret'}):self.assertEqual(nodes()['mac']['name'],'mac')
 def test_cloud_model_rejected(self):
  with patch('backend.research.ai.model_names',return_value=['test:cloud']):
   with self.assertRaises(ValueError):analyze('test:cloud',self.e)

class XTests(unittest.TestCase):
 def post(self,**changes):return {'handle':'example','url':'https://x.com/example/status/123','published_at':(M-dt.timedelta(hours=1)).isoformat(),'text':'Economic release','media_types':[],**changes}
 def test_following_only(self):
  with self.assertRaises(ValueError):x_posts({'timeline':'for_you','posts':[self.post()]},M)
 def test_lookback_and_video_filters(self):
  posts=[self.post(),self.post(published_at=(M-dt.timedelta(hours=21)).isoformat()),self.post(media_types=['video']),self.post(published_at=(M+dt.timedelta(minutes=1)).isoformat())];self.assertEqual(len(x_posts({'timeline':'following','posts':posts},M)),1)
 def test_exact_twenty_hours_allowed(self):self.assertEqual(len(x_posts({'timeline':'following','posts':[self.post(published_at=(M-dt.timedelta(hours=20)).isoformat())]},M)),1)
 def test_attribution_mismatch_rejected(self):
  with self.assertRaises(ValueError):x_posts({'timeline':'following','posts':[self.post(handle='other')]},M)
 def test_unrelated_url_rejected(self):
  with self.assertRaises(ValueError):x_posts({'timeline':'following','posts':[self.post(url='https://example.com/report')]},M)

class NewsTests(unittest.TestCase):
 def test_original_source_and_symbol_filter(self):
  p={'results':[{'tickers':['NVDA'],'title':'News','article_url':'https://example.com/news','published_utc':'2026-01-01T12:00:00Z','description':'Excerpt','publisher':{'name':'Publisher'}}]};self.assertEqual(news_events(p,'NVDA')[0]['source'],'Publisher');self.assertEqual(news_events(p,'AMD'),[])
 def test_invalid_link_rejected(self):
  p={'results':[{'tickers':['NVDA'],'title':'News','article_url':'http://localhost/private','published_utc':'2026-01-01T12:00:00Z'}]};self.assertEqual(news_events(p,'NVDA'),[])
 def test_news_and_prices_share_rate_gate(self):
  with tempfile.TemporaryDirectory() as t:
   s=Store(Path(t)/'x.sqlite3');c=Collector(s);c.key='test';c.last_sec=100;c.last_feeds=100
   with patch('backend.providers.time.monotonic',return_value=101),patch.object(c,'price_one') as prices,patch.object(c,'news_one') as news:
    c.tick();c.tick();self.assertEqual(news.call_count,1);self.assertEqual(prices.call_count,0)

class CoverageBehaviorTests(unittest.TestCase):
 setUp=ResearchTests.setUp
 def test_one_click_news_synthesis_uses_recent_stories_and_investor_profile(self):
  self.r.save_config({'enabled':True,'model':'local-test'})
  published=dt.datetime.now(UTC).isoformat()
  with self.store.db() as c:
   c.execute("UPDATE instruments SET verified=1,status='watching' WHERE symbol='NVDA'")
   c.execute('INSERT INTO instrument_profiles VALUES(?,?)',('NVDA',json.dumps({'role':'reported_core'})))
   for row in [('n1','NVDA','NVIDIA supply update','https://example.com/nvda','Issuer','Source excerpt one'),('n2','AMD','AI accelerator release','https://example.com/amd','Issuer','Source excerpt two')]:
    c.execute('INSERT INTO events VALUES(?,?,?,?,?,?,?,?,?)',(row[0],row[1],'news',row[2],row[3],published,None,row[4],row[5]))
  result=self.r.post('news/analyze',{'ids':['n1','n2','n1']})
  self.assertEqual(result['count'],2)
  payloads=[json.loads(row['payload']) for row in self.store.rows('SELECT payload FROM research_jobs ORDER BY label')]
  by_source={p['evidence'][0]['id']:p for p in payloads}
  self.assertEqual(set(by_source),{'n1','n2'})
  self.assertIn('reported holding',by_source['n1']['task']);self.assertIn('AI compute',by_source['n1']['task']);self.assertIn('No buy, sell, hold',by_source['n1']['task'])
 def test_one_click_news_synthesis_rejects_oversized_batches(self):
  self.r.save_config({'enabled':True,'model':'local-test'})
  with self.assertRaises(ValueError):self.r.post('news/analyze',{'ids':['x']*13})
 def test_market_briefing_synthesizes_recent_company_and_macro_sources_for_investor_profile(self):
  self.r.save_config({'enabled':True,'model':'local-test'})
  moment=dt.datetime.now(UTC);published=moment.isoformat()
  with self.store.db() as c:
   for symbol in ['NVDA','MSFT']:
    c.execute('UPDATE instruments SET verified=1,status=? WHERE symbol=?',('watching',symbol))
   for row in [('nvda-news','NVDA','AI compute supply update','https://example.com/nvda','Issuer','NVIDIA source excerpt'),('msft-news','MSFT','Cloud data-center power investment','https://example.com/msft','Issuer','Microsoft source excerpt')]:
    c.execute('INSERT INTO events VALUES(?,?,?,?,?,?,?,?,?)',(row[0],row[1],'news',row[2],row[3],published,None,row[4],row[5]))
   item={'id':'macro-release','title':'Power and investment release','text':'Official macro source excerpt','url':'https://example.com/macro','source':'Official source','published_at':published,'symbol':''}
   c.execute('INSERT INTO research_evidence VALUES(?,?,?,?)',('macro-release','macro',json.dumps(item),published))
  report_id=self.r.make_report('briefing',moment=moment)
  body=json.loads(self.store.rows('SELECT body FROM report_runs WHERE id=?',(report_id,))[0]['body'])
  self.assertEqual({item['id'] for item in body['evidence']},{'nvda-news','msft-news','macro-release'})
  self.assertIsNotNone(body['analysis_job'])
  payload=json.loads(self.store.rows('SELECT payload FROM research_jobs WHERE id=?',(body['analysis_job'],))[0]['payload'])
  self.assertIn('AI compute',payload['task']);self.assertIn('optical networking',payload['task']);self.assertIn('possible sector spillovers',payload['task']);self.assertIn('no buy or sell calls',payload['task'].lower())
 def test_market_briefing_includes_treasury_data_for_seven_days(self):
  moment=dt.datetime(2026,10,20,18,tzinfo=UTC)
  with self.store.db() as c:
   for age in [2,8]:
    date=(moment-dt.timedelta(days=age)).date().isoformat()
    item={'id':f'treasury:yield-curve:{date}','title':'U.S. Treasury daily par-yield curve','text':f'Reporting date {date}; 10-year 5.12%.','url':'https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_yield_curve&field_tdr_date_value_month=202610','source':'U.S. Treasury','published_at':dt.datetime.combine(dt.date.fromisoformat(date),dt.time(),UTC).isoformat(),'symbol':''}
    c.execute('INSERT INTO research_evidence VALUES(?,?,?,?)',(item['id'],'macro',json.dumps(item),moment.isoformat()))
  report_id=self.r.make_report('briefing',moment=moment)
  body=json.loads(self.store.rows('SELECT body FROM report_runs WHERE id=?',(report_id,))[0]['body'])
  included={item['id'] for item in body['evidence']}
  self.assertIn('treasury:yield-curve:2026-10-18',included)
  self.assertNotIn('treasury:yield-curve:2026-10-12',included)
 def test_disabled_analysis_keeps_queue_paused(self):
  self.r.save_config({'enabled':True,'model':'test'});self.r.enqueue('Job',[{'id':'a','text':'data'}],'test');self.r.save_config({'enabled':False})
  with patch('backend.research.ai.analyze') as model:self.r.process_one();model.assert_not_called()
  self.assertEqual(self.store.rows('SELECT status FROM research_jobs')[0]['status'],'queued')
 def test_trends_only_notable_and_no_empty_notification(self):
  item={'title':'Search interest','text':'Relative indices','url':'https://example.com/trends','published_at':(M-dt.timedelta(hours=1)).isoformat(),'geography':'US','window':'same query/window','comparison':'prior period','current':55,'previous':50}
  self.assertEqual(self.r.import_evidence({'kind':'trends','items':[item]},M)['added'],0)
  self.r.make_report('trends','scheduled',M);self.assertFalse(self.store.rows('SELECT * FROM alerts'))
  item['current']=90;self.assertEqual(self.r.import_evidence({'kind':'trends','items':[item]},M)['added'],1)
 def test_topic_feed_ingestion_is_deduplicated(self):
  id=self.r.post('feed',{'kind':'macro','label':'Official source','url':'https://example.com/feed.xml'})
  f=self.store.rows('SELECT * FROM research_feeds WHERE id=?',(id,))[0]
  xml=b'<rss><channel><item><title>Release</title><link>https://example.com/release</link><pubDate>Mon, 19 Oct 2026 12:00:00 GMT</pubDate><description>Source excerpt</description></item></channel></rss>'
  with patch('backend.providers.fetch',return_value=xml):Collector(self.store).poll_research_feed(f);Collector(self.store).poll_research_feed(f)
  self.assertEqual(len(self.store.rows('SELECT * FROM research_evidence')),1);self.assertEqual(self.r.capabilities()['macro']['status'],'partial')
 def test_paused_topic_feed_can_resume_without_fabricating_a_check(self):
  feed_id=self.r.post('feed',{'kind':'macro','label':'Official source','url':'https://example.com/feed.xml'})
  source_id='researchfeed:'+feed_id
  self.store.source(source_id,'Official source','ok','Prior check',True)
  self.r.post('feed/pause',{'id':feed_id})
  self.store.source(source_id,'Official source','paused','HTTP 403')
  before=self.store.rows('SELECT last_success,last_attempt FROM sources WHERE id=?',(source_id,))[0]
  self.assertTrue(self.r.post('feed/resume',{'id':feed_id}))
  self.assertEqual(self.store.rows('SELECT enabled FROM research_feeds WHERE id=?',(feed_id,))[0]['enabled'],1)
  after=self.store.rows('SELECT status,last_success,last_attempt FROM sources WHERE id=?',(source_id,))[0]
  self.assertEqual(after['status'],'pending')
  self.assertEqual((after['last_success'],after['last_attempt']),(before['last_success'],before['last_attempt']))
  self.assertFalse(self.r.post('feed/resume',{'id':'missing'}))
 def test_unknown_video_metadata_is_excluded(self):
  p={'timeline':'following','posts':[XTests().post(media_types=['VIDEO']),XTests().post(media_types=['unknown']),{k:v for k,v in XTests().post().items() if k!='media_types'}]};self.assertEqual(x_posts(p,M),[])
 def test_single_ticker_trade_call_rejected(self):
  data={'facts':[],'reasoning':[{'text':'Buy NVDA.','source_ids':['a']}],'uncertainties':[]}
  with self.assertRaises(ValueError):validate(data,[{'id':'a','text':'Revenue rose.'}])
 def test_auto_analysis_advances_past_first_twelve(self):
  i=self.store.instrument('NVDA');self.store.save_instrument({**i,'verified':True});self.r.save_config({'enabled':True,'model':'test','auto_analyze':True})
  for n in range(13):self.store.ingest_event({'id':'auto:'+str(n),'symbol':'NVDA','kind':'news','title':'News '+str(n),'summary':'Company executives reported new production capacity, customer demand, and supply commitments in a detailed update.','url':'https://example.com/'+str(n),'source':'Fixture','published_at':(M-dt.timedelta(minutes=1)).isoformat()},notify=False)
  with patch.object(self.r,'schedules',return_value=[]):
   self.r.tick(M,process=False);self.assertEqual(len(self.store.rows('SELECT * FROM research_jobs')),12)
   self.r.tick(M,process=False);self.assertEqual(len(self.store.rows('SELECT * FROM research_jobs')),13)
  self.r.save_config({'model':'replacement-model'})
  with patch.object(self.r,'schedules',return_value=[]):self.r.tick(M,process=False)
  self.assertEqual(len(self.store.rows('SELECT * FROM research_jobs')),13)
 def test_automatic_news_analysis_skips_title_only_rss(self):
  self.store.save_instrument({'symbol':'NVDA','name':'NVIDIA','status':'watching','verified':True})
  self.r.save_config({'enabled':True,'model':'test','auto_analyze':True})
  past=(dt.datetime.now(UTC)-dt.timedelta(minutes=1)).isoformat()
  title='NVIDIA announces new accelerator platform'
  self.store.ingest_event({'id':'headline-only','symbol':'NVDA','kind':'news','title':title,'summary':title+' · Publisher','url':'https://example.com/headline','source':'Publisher','published_at':past},notify=False)
  self.store.ingest_event({'id':'has-excerpt','symbol':'NVDA','kind':'news','title':title,'summary':'Company executives said production capacity will increase as several customers expand deployments and supplier commitments improve delivery timing.','url':'https://example.com/story','source':'Publisher','published_at':past},notify=False)
  self.assertFalse(has_substantive_excerpt(self.r.event_evidence(self.store.rows("SELECT * FROM events WHERE id='headline-only'")[0])))
  self.assertTrue(has_substantive_excerpt(self.r.event_evidence(self.store.rows("SELECT * FROM events WHERE id='has-excerpt'")[0])))
  result=self.r.post('news/visible',{'ids':['headline-only','has-excerpt']})
  self.assertEqual(result['count'],1)
  payload=json.loads(self.store.rows('SELECT payload FROM research_jobs')[0]['payload'])
  self.assertEqual(payload['evidence'][0]['id'],'has-excerpt')
  self.assertFalse(self.store.rows('SELECT job_id FROM research_priority WHERE job_id=?',(result['jobs'][0],)))
  self.r.post('news/analyze',{'ids':['has-excerpt']})
  self.assertTrue(self.store.rows('SELECT job_id FROM research_priority WHERE job_id=?',(result['jobs'][0],)))
 def test_automatic_startup_analysis_skips_headline_only_rss(self):
  self.store.save_instrument({'symbol':'NVDA','name':'NVIDIA','status':'watching','verified':True})
  self.r.save_config({'enabled':True,'model':'test','auto_analyze':True})
  self.store.ingest_event({'id':'headline-only','symbol':'NVDA','kind':'news','title':'NVIDIA announces new accelerator platform','summary':'NVIDIA announces new accelerator platform · Publisher','url':'https://example.com/headline','source':'Publisher','published_at':(M-dt.timedelta(minutes=1)).isoformat()},notify=False)
  with patch.object(self.r,'schedules',return_value=[]):self.r.tick(M,process=False)
  self.assertEqual(self.store.rows('SELECT * FROM research_jobs'),[])
 def test_market_startup_analysis_is_recent_substantive_and_deduplicated(self):
  self.r.save_config({'enabled':True,'model':'test','auto_analyze':True})
  good={'id':'rss:macro:good','title':'Federal Reserve signals a policy change','text':'Federal Reserve signals a policy change\nOfficials said the committee will review borrowing costs as inflation data, employment readings, and credit conditions evolve over coming months.','url':'https://example.com/good','source':'Publisher','published_at':(M-dt.timedelta(hours=2)).isoformat(),'symbol':''}
  thin={'id':'rss:macro:thin','title':'Economic update released','text':'Economic update released\nEconomic update released · Publisher','url':'https://example.com/thin','source':'Publisher','published_at':(M-dt.timedelta(hours=1)).isoformat(),'symbol':''}
  old={**good,'id':'rss:macro:old','published_at':(M-dt.timedelta(hours=49)).isoformat(),'url':'https://example.com/old'}
  with self.store.db() as c:
   for item in [good,thin,old]:c.execute('INSERT INTO research_evidence VALUES(?,?,?,?)',(item['id'],'macro',json.dumps(item),M.isoformat()))
  with patch.object(self.r,'schedules',return_value=[]):
   self.r.tick(M,process=False);self.r.tick(M,process=False)
  rows=self.store.rows('SELECT id,payload FROM research_jobs')
  self.assertEqual([row['id'] for row in rows],['auto-market:rss:macro:good'])
  payload=json.loads(rows[0]['payload']);self.assertIn('Do not claim this item explains a stock or market move',payload['task'])
 def test_market_visible_analysis_checks_config_age_excerpt_and_is_idempotent(self):
  self.r.save_config({'enabled':True,'model':'test','auto_analyze':True})
  now=dt.datetime.now(UTC)
  good={'id':'rss:news:visible','title':'Power company expands grid capacity','text':'Power company expands grid capacity\nThe operator said construction will add transmission capacity near several data centers and follow approval from regional utilities this quarter.','url':'https://example.com/visible','source':'Publisher','published_at':(now-dt.timedelta(minutes=15)).isoformat(),'symbol':''}
  thin={**good,'id':'rss:news:thin','title':'Company issues update','text':'Company issues update\nCompany issues update · publisher','url':'https://example.com/thin'}
  old={**good,'id':'rss:news:old','published_at':(now-dt.timedelta(hours=49)).isoformat(),'url':'https://example.com/old'}
  with self.store.db() as c:
   for item in [good,thin,old]:c.execute('INSERT INTO research_evidence VALUES(?,?,?,?)',(item['id'],'news',json.dumps(item),now.isoformat()))
  result=self.r.post('market/visible',{'ids':[good['id'],thin['id'],old['id']]})
  self.assertEqual(result['count'],1);self.assertEqual(result['queued'],1)
  repeated=self.r.post('market/visible',{'ids':[good['id']]})
  self.assertEqual(repeated['jobs'],result['jobs']);self.assertEqual(repeated['queued'],0)
  self.assertFalse(self.store.rows('SELECT job_id FROM research_priority WHERE job_id=?',(result['jobs'][0],)))
  self.r.post('market/analyze',{'ids':[good['id']]})
  self.assertTrue(self.store.rows('SELECT job_id FROM research_priority WHERE job_id=?',(result['jobs'][0],)))
  self.r.save_config({'auto_analyze':False})
  with self.assertRaisesRegex(ValueError,'paused'):self.r.post('market/visible',{'ids':[good['id']]})
 def test_rule_triggered_daily_move_queues_cited_company_and_market_context_once(self):
  self.store.save_instrument({'symbol':'NVDA','name':'NVIDIA','status':'watching','verified':True,'groups':['Tier 1']})
  self.store.put_bars('NVDA',[{'date':'2026-10-16','close':100,'volume':1},{'date':'2026-10-19','close':110,'volume':2}])
  self.store.create_alert('technical:NVDA:daily_move:2026-10-19',None,'NVDA','daily_move','NVDA daily move +10%','Completed daily close; cause is not established.','https://www.nasdaq.com/market-activity/stocks/nvda')
  self.store.ingest_event({'id':'news:nvda','symbol':'NVDA','kind':'news','title':'NVIDIA supplier announcement','summary':'A dated source excerpt.','url':'https://example.com/nvda','published_at':'2026-10-19T19:00:00+00:00','source':'Issuer news','occurs_at':None})
  market={'id':'macro:rates','title':'Interest rate release','text':'A source-reported rates update.','url':'https://example.com/rates','source':'Official macro feed','published_at':'2026-10-19T19:15:00+00:00','symbol':''}
  publisher_items=[
   {'id':'publisher:nvda:detail','kind':'news','body':{'id':'publisher:nvda:detail','title':'NVIDIA expands production capacity','text':'NVIDIA expands production capacity\nThe company said its manufacturing partners will increase accelerator output next quarter after new packaging equipment enters service. Several customers confirmed expanded delivery schedules and the company expects shipments to begin in December.','url':'https://example.com/nvda-capacity','source':'Publisher news','published_at':'2026-10-19T19:30:00+00:00','symbol':'NVDA'}},
   {'id':'publisher:nvda:headline','kind':'news','body':{'id':'publisher:nvda:headline','title':'NVIDIA shares move','text':'NVIDIA shares move\nNVIDIA shares move · publisher','url':'https://example.com/nvda-headline','source':'Publisher news','published_at':'2026-10-19T19:35:00+00:00','symbol':'NVDA'}},
   {'id':'publisher:amd:detail','kind':'news','body':{'id':'publisher:amd:detail','title':'AMD product update','text':'AMD product update\nThe company announced manufacturing plans, customer schedules and expected shipments for the next product launch in December.','url':'https://example.com/amd','source':'Publisher news','published_at':'2026-10-19T19:35:00+00:00','symbol':'AMD'}},
  ]
  with self.store.db() as c:
   c.execute('INSERT INTO research_evidence VALUES(?,?,?,?)',('macro:rates','macro',json.dumps(market),M.isoformat()))
   for item in publisher_items:c.execute('INSERT INTO research_evidence VALUES(?,?,?,?)',(item['id'],item['kind'],json.dumps(item['body']),M.isoformat()))
  self.r.save_config({'enabled':True,'model':'test','auto_analyze':False,'auto_moves':True})
  with patch.object(self.r,'schedules',return_value=[]):
   self.r.tick(M,process=False);self.r.tick(M,process=False)
  row=self.store.rows("SELECT id,payload FROM research_jobs WHERE id='auto-move:NVDA:2026-10-19'")[0]
  payload=json.loads(row['payload']);self.assertEqual(len(self.store.rows("SELECT id FROM research_jobs WHERE id='auto-move:NVDA:2026-10-19'")),1)
  self.assertEqual({e['id'] for e in payload['evidence']},{'price:NVDA:2026-10-19','news:nvda','publisher:nvda:detail','macro:rates'})
  self.assertIn('does not establish causation',payload['task'])
  self.assertIn('Broad-market source context',next(e['text'] for e in payload['evidence'] if e['id']=='macro:rates'))
 def test_significant_daily_move_is_analyzed_without_an_alert_rule(self):
  self.store.save_instrument({'symbol':'NVDA','name':'NVIDIA','status':'watching','verified':True,'groups':['Tier 1']})
  self.store.put_bars('NVDA',[{'date':'2026-10-16','close':100,'volume':10},{'date':'2026-10-19','close':106,'volume':20}])
  self.r.save_config({'enabled':True,'model':'test','auto_moves':True})
  self.assertEqual(self.r.analyze_recent_moves(M),1)
  row=self.store.rows("SELECT id,payload FROM research_jobs WHERE id='auto-move:NVDA:2026-10-19'")[0]
  payload=json.loads(row['payload'])
  self.assertIn('Automatic significant-move review using the 5% threshold',payload['evidence'][0]['text'])
  self.assertIn('do not claim that news caused the move',payload['task'])
 def test_leveraged_fund_move_includes_labeled_underlying_publisher_news(self):
  self.store.save_instrument({'symbol':'MULL','name':'Micron leveraged fund','status':'watching','verified':True,'groups':['Tactical']})
  self.store.put_bars('MULL',[{'date':'2026-10-16','close':100,'volume':10},{'date':'2026-10-19','close':106,'volume':20}])
  item={'id':'publisher:mu','title':'Micron update','text':'Micron update\nThe company described expanded manufacturing capacity and a delivery schedule for several customers during the next quarter.','url':'https://example.com/mu','source':'Publisher news','published_at':'2026-10-19T19:00:00+00:00','symbol':'MU'}
  with self.store.db() as c:
   c.execute('INSERT INTO instrument_profiles VALUES(?,?)',('MULL',json.dumps({'underlying':'MU'})))
   c.execute('INSERT INTO research_evidence VALUES(?,?,?,?)',(item['id'],'news',json.dumps(item),M.isoformat()))
  self.r.save_config({'enabled':True,'model':'test','auto_moves':True})
  self.assertEqual(self.r.analyze_recent_moves(M),1)
  payload=json.loads(self.store.rows("SELECT payload FROM research_jobs WHERE id='auto-move:MULL:2026-10-19'")[0]['payload'])
  context=next(e for e in payload['evidence'] if e['id']=='publisher:mu')
  self.assertIn('not a fund-specific announcement',context['text']);self.assertEqual(context['symbol'],'MU')
 def test_daily_move_evidence_spans_previous_close_but_excludes_after_close(self):
  self.store.update_settings({'timezone':'America/Los_Angeles'})
  self.store.save_instrument({'symbol':'NVDA','name':'NVIDIA','status':'watching','verified':True,'groups':['Tier 1']})
  self.store.put_bars('NVDA',[{'date':'2026-10-16','close':100,'volume':10},{'date':'2026-10-19','close':106,'volume':20}])
  for ident,published in [('before_prior_close','2026-10-16T19:00:00+00:00'),('friday_after_close','2026-10-16T21:00:00+00:00'),('weekend','2026-10-18T14:00:00+00:00'),('monday_before_close','2026-10-19T19:00:00+00:00'),('monday_after_close','2026-10-19T21:00:00+00:00')]:
   self.store.ingest_event({'id':ident,'symbol':'NVDA','kind':'news','title':ident,'summary':'Source excerpt','url':'https://example.com/'+ident,'published_at':published,'source':'Issuer','occurs_at':None})
  self.r.save_config({'enabled':True,'model':'test','auto_moves':True})
  self.assertEqual(self.r.analyze_recent_moves(M),1)
  payload=json.loads(self.store.rows("SELECT payload FROM research_jobs WHERE id='auto-move:NVDA:2026-10-19'")[0]['payload'])
  ids={e['id'] for e in payload['evidence']}
  self.assertTrue({'friday_after_close','weekend','monday_before_close'} <= ids)
  self.assertFalse({'before_prior_close','monday_after_close'} & ids)
 def test_requested_move_targets_the_selected_company_and_refreshes_saved_evidence(self):
  for symbol,name,close in [('NVDA','NVIDIA',102),('AVGO','Broadcom',115)]:
   self.store.save_instrument({'symbol':symbol,'name':name,'status':'watching','verified':True,'groups':['Tier 1']})
   self.store.put_bars(symbol,[{'date':'2026-10-16','close':100,'volume':10},{'date':'2026-10-19','close':close,'volume':20}])
  self.r.save_config({'enabled':True,'model':'test','auto_moves':True})
  first=self.r.analyze_move_now('NVDA',moment=M)['job_id']
  self.assertEqual(first,'auto-move:NVDA:2026-10-19')
  self.assertFalse(self.store.rows("SELECT id FROM research_jobs WHERE id LIKE 'auto-move:AVGO:%'"))
  first_payload=json.loads(self.store.rows('SELECT payload FROM research_jobs WHERE id=?',(first,))[0]['payload'])
  self.assertIn('User-requested move review',first_payload['evidence'][0]['text'])
  with self.store.db() as c:c.execute("UPDATE research_jobs SET status='ready' WHERE id=?",(first,))
  self.store.put_bars('NVDA',[{'date':'2026-10-19','close':103,'volume':22}])
  self.store.ingest_event({'id':'news:new-nvda','symbol':'NVDA','kind':'news','title':'NVIDIA update','summary':'A new company announcement about its operations.','url':'https://example.com/new-nvda','published_at':(M-dt.timedelta(hours=4)).isoformat(),'source':'Issuer news','occurs_at':None},notify=False)
  refreshed=self.r.analyze_move_now('NVDA',refresh=True,moment=M)['job_id']
  self.assertTrue(refreshed.startswith(first+':refresh:'))
  self.assertTrue(self.store.rows('SELECT job_id FROM research_priority WHERE job_id=?',(refreshed,)))
  payload=json.loads(self.store.rows('SELECT payload FROM research_jobs WHERE id=?',(refreshed,))[0]['payload'])
  self.assertIn('103.0000',payload['evidence'][0]['text'])
  self.assertIn('news:new-nvda',{item['id'] for item in payload['evidence']})
  self.assertEqual(self.r.analyze_move_now('NVDA',refresh=True,moment=M)['job_id'],refreshed)
  self.assertEqual(len(self.store.rows('SELECT id FROM research_jobs WHERE id=?',(first,))),1)
 def test_requested_move_uses_current_session_when_prior_close_moved_more(self):
  self.store.save_instrument({'symbol':'NVDA','name':'NVIDIA','status':'watching','verified':True,'groups':['Tier 1']})
  self.store.put_bars('NVDA',[{'date':'2026-10-15','close':100,'volume':10},{'date':'2026-10-16','close':115,'volume':20}])
  self.store.put_live_snapshot('NVDA',{'timestamp':(M-dt.timedelta(minutes=5)).isoformat(),'close':117,'previous_close':115})
  self.r.save_config({'enabled':True,'model':'test','auto_moves':True})
  job_id=self.r.analyze_move_now('NVDA',moment=M)['job_id']
  self.assertEqual(job_id,'auto-move:NVDA:2026-10-19')
  payload=json.loads(self.store.rows('SELECT payload FROM research_jobs WHERE id=?',(job_id,))[0]['payload'])
  self.assertIn('price:NVDA:2026-10-19:live',{item['id'] for item in payload['evidence']})
  self.assertFalse(self.store.rows("SELECT id FROM research_jobs WHERE id='auto-move:NVDA:2026-10-16'"))
 def test_significant_live_move_refreshes_after_material_price_change_without_duplicate_queue(self):
  self.store.save_instrument({'symbol':'NVDA','name':'NVIDIA','status':'watching','verified':True,'groups':['Tier 1']})
  self.r.save_config({'enabled':True,'model':'test','auto_moves':True})
  self.store.put_live_snapshot('NVDA',{'timestamp':(M-dt.timedelta(minutes=10)).isoformat(),'close':106,'previous_close':100})
  self.assertEqual(self.r.analyze_recent_moves(M),1)
  base='auto-move:NVDA:2026-10-19'
  with self.store.db() as c:c.execute("UPDATE research_jobs SET status='ready',created_at=? WHERE id=?",((M-dt.timedelta(hours=1)).isoformat(),base))
  self.store.put_live_snapshot('NVDA',{'timestamp':(M-dt.timedelta(minutes=5)).isoformat(),'close':109,'previous_close':100})
  self.assertEqual(self.r.auto_refresh_significant_moves(M),0)
  with self.store.db() as c:c.execute("UPDATE research_jobs SET created_at=? WHERE id=?",((M-dt.timedelta(hours=5)).isoformat(),base))
  with self.store.db() as c:
   for index in range(4):c.execute('INSERT INTO research_jobs VALUES(?,?,?,?,?,?,?,?)',(f'auto-move:TEST{index}:2026-10-19','Pending','queued','{}',None,None,M.isoformat(),M.isoformat()))
  self.assertEqual(self.r.auto_refresh_significant_moves(M),0)
  with self.store.db() as c:c.execute("DELETE FROM research_jobs WHERE id LIKE 'auto-move:TEST%'")
  self.assertEqual(self.r.auto_refresh_significant_moves(M),1)
  self.assertEqual(self.r.auto_refresh_significant_moves(M),0)
  rows=self.store.rows('SELECT id,payload FROM research_jobs WHERE id<>? AND id LIKE ?',(base,base+':refresh:%'))
  self.assertEqual(len(rows),1)
  self.assertIn('changed by at least two percentage points',json.loads(rows[0]['payload'])['evidence'][0]['text'])
 def test_stale_live_snapshot_is_not_used_for_move_review(self):
  self.store.save_instrument({'symbol':'NVDA','name':'NVIDIA','status':'watching','verified':True,'groups':['Tier 1']})
  self.r.save_config({'enabled':True,'model':'test','auto_moves':True})
  self.store.put_live_snapshot('NVDA',{'timestamp':(M-dt.timedelta(minutes=16)).isoformat(),'close':110,'previous_close':100})
  self.assertEqual(self.r.analyze_recent_moves(M),0)
  with self.assertRaisesRegex(ValueError,'No current price reading'):self.r.analyze_move_now('NVDA',moment=M)
 def test_significant_move_refreshes_for_new_multi_company_publisher_evidence(self):
  self.store.save_instrument({'symbol':'NVDA','name':'NVIDIA','status':'watching','verified':True,'groups':['Tier 1']})
  self.r.save_config({'enabled':True,'model':'test','auto_moves':True})
  self.store.put_live_snapshot('NVDA',{'timestamp':(M-dt.timedelta(minutes=10)).isoformat(),'close':106,'previous_close':100})
  self.r.analyze_recent_moves(M)
  base='auto-move:NVDA:2026-10-19'
  with self.store.db() as c:c.execute("UPDATE research_jobs SET status='ready',created_at=? WHERE id=?",((M-dt.timedelta(hours=5)).isoformat(),base))
  self.store.put_live_snapshot('NVDA',{'timestamp':(M-dt.timedelta(minutes=5)).isoformat(),'close':106,'previous_close':100})
  item={'id':'publisher:multi','title':'Chip suppliers expand output','text':'Chip suppliers expand output\nNVIDIA and AMD suppliers described additional production capacity and updated delivery schedules for several customers during the next quarter. The companies said new equipment is entering service at manufacturing sites.','url':'https://example.com/multi','source':'Publisher news','published_at':(M-dt.timedelta(hours=1)).isoformat(),'symbol':'NVDA, AMD'}
  with self.store.db() as c:c.execute('INSERT INTO research_evidence VALUES(?,?,?,?)',(item['id'],'news',json.dumps(item),(M-dt.timedelta(minutes=30)).isoformat()))
  self.assertEqual(self.r.auto_refresh_significant_moves(M),1)
  row=self.store.rows('SELECT payload FROM research_jobs WHERE id LIKE ?',(base+':refresh:%',))[0]
  self.assertIn(item['id'],{e['id'] for e in json.loads(row['payload'])['evidence']})
 def test_confirmed_upcoming_earnings_date_gets_one_pre_event_brief(self):
  self.store.save_instrument({'symbol':'NVDA','name':'NVIDIA','status':'watching','verified':True,'groups':['Tier 1']})
  event={'id':'event:nvda:earnings','symbol':'NVDA','kind':'earnings','title':'NVIDIA quarterly earnings call','url':'https://example.com/nvda-earnings','published_at':M.isoformat(),'occurs_at':(M+dt.timedelta(days=2)).isoformat(),'source':'Company investor relations','summary':'Confirmed event date'}
  self.store.ingest_event(event,notify=False)
  self.r.save_config({'enabled':True,'model':'test','auto_events':True})
  self.assertEqual(self.r.auto_analyze_upcoming_earnings(M),1)
  self.assertEqual(self.r.auto_analyze_upcoming_earnings(M),0)
  row=self.store.rows("SELECT id,payload FROM research_jobs WHERE id='earnings-event:event:nvda:earnings'")[0]
  payload=json.loads(row['payload']);self.assertEqual(payload['evidence'][0]['id'],event['id'])
  self.assertIn('confirmed earnings date',payload['task']);self.assertIn('Do not predict the result',payload['task'])
  self.assertIn('at least two explicitly dated reporting periods',payload['task'])
  self.assertIn('A single reported value is a fact, not an implication',payload['task'])
 def test_earnings_prebrief_selects_comparable_sec_periods(self):
  self.store.save_instrument({'symbol':'NVDA','name':'NVIDIA','status':'watching','verified':True,'groups':['Tier 1']})
  rows=[]
  for year,amount in [(2023,10),(2024,14),(2025,18),(2026,25)]:
   end=f'{year}-07-31';filed=f'{year}-08-20';accession=f'0001045810-{str(year)[2:]}-000001'
   rows.append({'symbol':'NVDA','metric':'revenue','period_end':end,'period_type':'quarter','period_start':f'{year}-05-01','filed':filed,'form':'10-Q','value':amount*1_000_000_000,'unit':'USD','tag':'RevenueFromContractWithCustomerExcludingAssessedTax','accession':accession,'source_url':f'https://www.sec.gov/Archives/edgar/data/1045810/{accession.replace("-","")}/{accession}.txt'})
  # A single-period fact must not be framed as a trend, and non-SEC links are excluded.
  rows.append({'symbol':'NVDA','metric':'diluted_eps','period_end':'2026-07-31','period_type':'quarter','period_start':'2026-05-01','filed':'2026-08-20','form':'10-Q','value':1.2,'unit':'USD/shares','tag':'EarningsPerShareDiluted','accession':'0001045810-26-000001','source_url':'https://example.com/not-a-filing'})
  self.store.put_financial_facts('NVDA',rows)
  event={'id':'event:nvda:earnings','symbol':'NVDA','kind':'earnings','title':'NVIDIA quarterly earnings','url':'https://example.com/earnings','published_at':M.isoformat(),'occurs_at':(M+dt.timedelta(days=2)).isoformat(),'source':'Company investor relations','summary':'Confirmed date'}
  self.store.ingest_event(event,notify=False);self.r.save_config({'enabled':True,'model':'test'})
  self.assertEqual(self.r.auto_analyze_upcoming_events(M),1)
  payload=json.loads(self.store.rows("SELECT payload FROM research_jobs WHERE id='earnings-event:event:nvda:earnings'")[0]['payload'])
  facts=[e for e in payload['evidence'] if e['id'].startswith('sec-fact:')]
  self.assertEqual(len(facts),4)
  self.assertEqual({e['id'].split(':')[2] for e in facts},{'revenue'})
  self.assertEqual({e['published_at'][:4] for e in facts},{'2023','2024','2025','2026'})
  self.assertTrue(all(e['url'].startswith('https://www.sec.gov/Archives/edgar/data/') for e in facts))
 def test_event_brief_includes_recent_matching_publisher_context(self):
  self.store.save_instrument({'symbol':'NVDA','name':'NVIDIA','status':'watching','verified':True,'groups':['Tier 1']})
  event={'id':'event:nvda:earnings','symbol':'NVDA','kind':'earnings','title':'NVIDIA quarterly earnings','url':'https://example.com/earnings','published_at':M.isoformat(),'occurs_at':(M+dt.timedelta(days=2)).isoformat(),'source':'Company investor relations','summary':'Confirmed date'}
  self.store.ingest_event(event,notify=False)
  for ident,symbol,age in [('recent','NVDA',1),('unrelated','AMD',1),('old','NVDA',20)]:
   item={'id':ident,'title':'Publisher reports company update','text':'Publisher reports company update\nThe company described expanded manufacturing capacity and a delivery schedule for several customers during the next quarter.','url':'https://example.com/'+ident,'source':'Publisher news','published_at':(M-dt.timedelta(days=age)).isoformat(),'symbol':symbol}
   with self.store.db() as c:c.execute('INSERT INTO research_evidence VALUES(?,?,?,?)',(ident,'news',json.dumps(item),M.isoformat()))
  self.r.save_config({'enabled':True,'model':'test'})
  self.assertEqual(self.r.auto_analyze_upcoming_events(M),1)
  payload=json.loads(self.store.rows("SELECT payload FROM research_jobs WHERE id='earnings-event:event:nvda:earnings'")[0]['payload'])
  self.assertEqual([e['id'] for e in payload['evidence']],[event['id'],'recent'])
 def test_publisher_context_orders_by_publication_and_deduplicates_links(self):
  for ident,hours,imported,url in [('old',5,0,'old'),('new',1,5,'shared'),('duplicate',2,1,'shared'),('middle',3,2,'middle')]:
   item={'id':ident,'title':'Company update','text':'Company update\nThe company described expanded manufacturing capacity and a delivery schedule for several customers during the next quarter.','url':'https://example.com/'+url,'source':'Publisher news','published_at':(M-dt.timedelta(hours=hours)).isoformat(),'symbol':'NVDA'}
   with self.store.db() as c:c.execute('INSERT INTO research_evidence VALUES(?,?,?,?)',(ident,'news',json.dumps(item),(M-dt.timedelta(hours=imported)).isoformat()))
  context=self.r.nearby_publisher_news('NVDA',M-dt.timedelta(days=1),M,limit=2)
  self.assertEqual([e['id'] for e in context],['new','middle'])
 def test_upcoming_company_event_gets_one_event_specific_brief(self):
  self.store.save_instrument({'symbol':'NVDA','name':'NVIDIA','status':'watching','verified':True,'groups':['Tier 1']})
  event={'id':'event:nvda:investor-day','symbol':'NVDA','kind':'company','title':'NVIDIA investor day','url':'https://example.com/investor-day','published_at':M.isoformat(),'occurs_at':(M+dt.timedelta(days=3)).isoformat(),'source':'Company investor relations','summary':'Confirmed investor event date'}
  self.store.ingest_event(event,notify=False)
  self.r.save_config({'enabled':True,'model':'test','auto_events':True})
  self.assertEqual(self.r.auto_analyze_upcoming_events(M),1)
  self.assertEqual(self.r.auto_analyze_upcoming_events(M),0)
  row=self.store.rows("SELECT id,payload FROM research_jobs WHERE id='company-event:event:nvda:investor-day'")[0]
  payload=json.loads(row['payload']);self.assertEqual(payload['evidence'][0]['id'],event['id'])
  self.assertIn('confirmed company event',payload['task']);self.assertIn('confirmed scope',payload['task'])
  self.assertNotIn('earnings-event:',row['id'])
 def test_live_daily_move_queues_intraday_labeled_research_once(self):
  self.store.save_instrument({'symbol':'NVDA','name':'NVIDIA','status':'watching','verified':True,'groups':['Tier 1']})
  stamp=M-dt.timedelta(minutes=5)
  self.store.save_rule({'id':'nvda-daily-move','kind':'daily_move','target_type':'symbol','target':'NVDA','threshold':5,'enabled':True})
  self.store.put_live_snapshot('NVDA',{'timestamp':stamp.isoformat(),'close':110,'previous_close':100})
  self.r.save_config({'enabled':True,'model':'test','auto_analyze':False,'auto_moves':True})
  with patch.object(self.r,'schedules',return_value=[]),patch('backend.research.engine.calculate_intraday',return_value={'rsi14':55.0,'volume_ratio':0.2}):self.r.tick(M,process=False);self.r.tick(M,process=False)
  payload=json.loads(self.store.rows("SELECT payload FROM research_jobs WHERE id='auto-move:NVDA:2026-10-19'")[0]['payload'])
  price=next(e for e in payload['evidence'] if e['id']=='price:NVDA:2026-10-19:live')
  self.assertIn(price_feed('iex')['description']+' snapshot',price['text']);self.assertIn('intraday reading',price['text'])
  self.assertIn('can change before the close',payload['task'])
  technical=next(e for e in payload['evidence'] if e['id']=='technicals:NVDA:2026-10-19:live')
  self.assertIn('rsi14',technical['text']);self.assertNotIn('volume_ratio',technical['text'])
  self.assertEqual(len(self.store.rows("SELECT id FROM research_jobs WHERE id='auto-move:NVDA:2026-10-19'")),1)
 def test_technical_alerts_get_automatic_source_context_briefs_once(self):
  self.store.save_instrument({'symbol':'NVDA','name':'NVIDIA','status':'watching','verified':True,'groups':['Tier 1']})
  self.store.create_alert('technical:NVDA:macd_bullish_cross:2026-10-19',None,'NVDA','macd_bullish_cross','NVDA MACD bullish crossover','Daily close signal: MACD 0.2500 crossed its 9-period signal 0.2100 on 2026-10-19. Technical context only.','https://example.com/nvda')
  with self.store.db() as c:c.execute('UPDATE alerts SET created_at=? WHERE id=?',(M.isoformat(),'technical:NVDA:macd_bullish_cross:2026-10-19'))
  self.store.ingest_event({'id':'news:nvda','symbol':'NVDA','kind':'news','title':'NVIDIA company news','summary':'A dated source excerpt about recent company operations and new products.','url':'https://example.com/news','published_at':(M-dt.timedelta(hours=1)).isoformat(),'source':'Issuer news','occurs_at':None})
  self.r.save_config({'enabled':True,'model':'test','auto_technicals':True})
  with patch.object(self.r,'schedules',return_value=[]):self.r.tick(M,process=False);self.r.tick(M,process=False)
  row=self.store.rows("SELECT id,payload FROM research_jobs WHERE id='auto-technical:technical:NVDA:macd_bullish_cross:2026-10-19'")[0]
  payload=json.loads(row['payload'])
  self.assertEqual(len(self.store.rows("SELECT id FROM research_jobs WHERE id=?",(row['id'],))),1)
  self.assertEqual({e['id'] for e in payload['evidence']},{'indicator:technical:NVDA:macd_bullish_cross:2026-10-19','news:nvda'})
  self.assertIn('what that reading can and cannot establish',payload['task'])
 def test_automatic_technical_analysis_can_be_disabled(self):
  self.store.save_instrument({'symbol':'NVDA','name':'NVIDIA','status':'watching','verified':True})
  self.store.create_alert('technical:NVDA:rsi_above:2026-10-19',None,'NVDA','rsi_above','NVDA RSI above threshold','RSI 74.0 on 2026-10-19.','https://example.com/nvda')
  with self.store.db() as c:c.execute('UPDATE alerts SET created_at=? WHERE id=?',(M.isoformat(),'technical:NVDA:rsi_above:2026-10-19'))
  self.r.save_config({'enabled':True,'model':'test','auto_technicals':False})
  with patch.object(self.r,'schedules',return_value=[]):self.r.tick(M,process=False)
  self.assertFalse(self.store.rows("SELECT * FROM research_jobs WHERE id LIKE 'auto-technical:%'"))
 def test_daily_move_analysis_can_be_disabled_without_affecting_news_setting(self):
  self.store.save_instrument({'symbol':'NVDA','name':'NVIDIA','status':'watching','verified':True})
  self.store.put_bars('NVDA',[{'date':'2026-10-16','close':100,'volume':10},{'date':'2026-10-19','close':110,'volume':20}])
  self.store.create_alert('technical:NVDA:daily_move:2026-10-19',None,'NVDA','daily_move','NVDA daily move +10%','Observed.','https://example.com/nvda')
  self.r.save_config({'enabled':True,'model':'test','auto_moves':False})
  with patch.object(self.r,'schedules',return_value=[]):self.r.tick(M,process=False)
  self.assertFalse(self.store.rows('SELECT * FROM research_jobs'))
 def test_ownership_waits_for_evidenced_deadline(self):
  id=self.r.make_report('ownership','scheduled',M);self.assertEqual(self.store.rows('SELECT status FROM report_runs WHERE id=?',(id,))[0]['status'],'blocked');self.assertFalse(self.store.rows('SELECT * FROM alerts'));self.assertFalse(self.store.rows('SELECT * FROM report_outbox'))
