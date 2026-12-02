import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.store import Store, UTC
from backend.research.engine import Research
from backend.publisher_reader import ARTICLE_TEXT_VERSION
from backend.research import ai


class ArticleIntegrationTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
  self.store=Store(Path(self.tmp.name)/'folio.sqlite3');self.research=Research(self.store)
  for index in (1,2):
   self.store.ingest_event({'id':f'story-{index}','symbol':'NVDA','kind':'news','title':f'Article {index}','summary':'Feed excerpt','url':f'https://example.com/{index}','published_at':dt.datetime.now(UTC).isoformat(),'occurs_at':None,'source':'Publisher'},notify=False)

 def test_only_saved_story_can_be_read_and_repeat_uses_cache(self):
  with patch('backend.research.engine.read_public_article',return_value={'status':'available','text':'Published text','url':'https://example.com/1','truncated':False}) as fetch:
   result=self.research.post('article/read',{'id':'story-1','origin':'company'})
   again=self.research.post('article/read',{'id':'story-1','origin':'company'})
   with self.assertRaises(ValueError):self.research.post('article/read',{'id':'missing','origin':'company'})
   self.assertEqual(fetch.call_count,1);self.assertEqual(result['text'],'Published text');self.assertEqual(again['text'],'Published text')

 def test_same_publisher_is_rate_limited_and_blocked_text_is_not_saved(self):
  with patch('backend.research.engine.read_public_article',return_value={'status':'blocked','message':'Publisher denied access'}) as fetch:
   result=self.research.post('article/read',{'id':'story-1','origin':'company'})
   limited=self.research.post('article/read',{'id':'story-2','origin':'company'})
  self.assertEqual(result['status'],'blocked');self.assertEqual(limited['status'],'unavailable');self.assertEqual(fetch.call_count,1)
  self.assertFalse(self.store.rows('SELECT * FROM publisher_article_reads'))
  access=self.store.rows("SELECT status,message FROM publisher_article_access WHERE origin='company' AND source_id='story-1'")
  self.assertEqual(access[0]['status'],'blocked');self.assertEqual(access[0]['message'],'Publisher denied access')
  self.assertFalse(self.store.rows("SELECT * FROM publisher_article_access WHERE source_id='story-2'"))

 def test_blocked_page_falls_back_to_publisher_supplied_feed_text(self):
  feed_text='Publisher supplied article text from its RSS feed.'
  with self.store.db() as c:c.execute('INSERT INTO event_article_content(event_id,article_text,updated_at) VALUES(?,?,?)',('story-1',feed_text,dt.datetime.now(UTC).isoformat()))
  with patch('backend.research.engine.read_public_article',return_value={'status':'blocked','message':'Publisher denied access'}) as fetch:
   result=self.research.post('article/read',{'id':'story-1','origin':'company','text_source':'publisher_page'})
  fetch.assert_called_once()
  self.assertEqual((result['status'],result['source'],result['page_status']),('available','publisher_feed','blocked'))
  self.assertEqual(result['text'],feed_text)
  self.assertIn('may be an excerpt',result['message'])
  self.assertEqual(self.store.rows("SELECT status FROM publisher_article_access WHERE source_id='story-1'")[0]['status'],'blocked')

 def test_market_source_uses_saved_url_and_never_accepts_a_request_url(self):
  item={'id':'market-1','title':'Market update','url':'https://publisher.example/news','text':'Saved excerpt'}
  with self.store.db() as c:c.execute('INSERT INTO research_evidence VALUES(?,?,?,?)',(item['id'],'news',json.dumps(item),dt.datetime.now(UTC).isoformat()))
  with patch('backend.research.engine.read_public_article',return_value={'status':'unavailable'}) as fetch:
   self.research.post('article/read',{'id':'market-1','origin':'market','url':'https://evil.example/'})
  self.assertEqual(fetch.call_args.args[0],item['url'])

 def test_techmeme_saved_story_resolves_its_headline_to_a_publisher(self):
  headline='DNI Jay Clayton says Americans should prepare for changes as systems adapt to the AI age'
  roundup='https://www.techmeme.com/261122/p11#a261122p11'
  self.store.ingest_event({'id':'roundup-story','symbol':'NVDA','kind':'news','title':headline,'summary':'The matching story card links to CNBC.','url':roundup,'published_at':dt.datetime.now(UTC).isoformat(),'occurs_at':None,'source':'Techmeme'},notify=False)
  with patch('backend.research.engine.read_roundup_article',return_value={'status':'available','text':'Publisher article text','url':'https://www.cnbc.com/story','resolved_source':'cnbc.com','resolved_title':headline}) as fetch, patch('backend.research.engine.read_public_article') as direct:
   result=self.research.post('article/read',{'id':'roundup-story','origin':'company','text_source':'publisher_page'})
  fetch.assert_called_once_with(roundup,headline,'The matching story card links to CNBC.',robots_cache=self.research.article_robots_cache)
  direct.assert_not_called()
  self.assertEqual(result['url'],'https://www.cnbc.com/story')
  self.assertEqual(result['resolved_source'],'cnbc.com')
  saved=self.store.rows("SELECT final_url,article_text FROM publisher_article_reads WHERE source_id='roundup-story'")[0]
  self.assertEqual(saved['final_url'],'https://www.cnbc.com/story')
  self.assertEqual(saved['article_text'],'Publisher article text')
  access=self.store.rows("SELECT status,source_url FROM publisher_article_access WHERE source_id='roundup-story'")[0]
  self.assertEqual((access['status'],access['source_url']),('available',roundup))

 def test_article_cache_retains_recent_entries_and_evicts_the_oldest(self):
  from backend.research.engine import PUBLISHER_ARTICLE_CACHE_LIMIT
  with self.store.db() as c:
   stamp=dt.datetime.now(UTC)-dt.timedelta(hours=1)
   c.executemany('INSERT INTO publisher_article_reads (origin,source_id,source_url,final_url,article_text,fetched_at,truncated,extractor_version) VALUES(?,?,?,?,?,?,?,?)',[
    ('company',f'cached-{n}',f'https://example.com/cached-{n}',f'https://example.com/cached-{n}',
     'Cached article', (stamp+dt.timedelta(seconds=n)).isoformat(),0,ARTICLE_TEXT_VERSION)
    for n in range(PUBLISHER_ARTICLE_CACHE_LIMIT)])
  with patch('backend.research.engine.read_public_article',return_value={'status':'available','text':'New article'}):
   self.research.post('article/read',{'id':'story-1','origin':'company'})
  ids={row['source_id'] for row in self.store.rows('SELECT source_id FROM publisher_article_reads')}
  self.assertEqual(len(ids),PUBLISHER_ARTICLE_CACHE_LIMIT)
  self.assertIn('story-1',ids)
  self.assertIn('cached-1',ids)
  self.assertNotIn('cached-0',ids)

 def test_old_extraction_cache_is_refetched_after_reader_upgrade(self):
  with self.store.db() as c:
   c.execute('INSERT INTO publisher_article_reads (origin,source_id,source_url,final_url,article_text,fetched_at,truncated) VALUES(?,?,?,?,?,?,?)',
    ('company','story-1','https://example.com/1','https://example.com/1','Old extraction with related recommendations',dt.datetime.now(UTC).isoformat(),0))
  with patch('backend.research.engine.read_public_article',return_value={'status':'available','text':'Clean article body only','url':'https://example.com/1'}) as fetch:
   result=self.research.post('article/read',{'id':'story-1','origin':'company','text_source':'publisher_page'})
  fetch.assert_called_once()
  self.assertEqual(result['text'],'Clean article body only')
  saved=self.store.rows('SELECT extractor_version FROM publisher_article_reads WHERE source_id=?',('story-1',))[0]
  self.assertEqual(saved['extractor_version'],ARTICLE_TEXT_VERSION)

 def test_existing_article_cache_schema_migrates_without_losing_saved_text(self):
  legacy_store=Store(Path(self.tmp.name)/'legacy.sqlite3')
  legacy_store.ingest_event({'id':'legacy-story','symbol':'NVDA','kind':'news','title':'Legacy article','summary':'Feed excerpt','url':'https://example.com/legacy','published_at':dt.datetime.now(UTC).isoformat(),'occurs_at':None,'source':'Publisher'},notify=False)
  old_text='Preserved text from the previous reader version'
  with legacy_store.db() as c:
   c.execute('CREATE TABLE publisher_article_reads(origin TEXT NOT NULL,source_id TEXT NOT NULL,source_url TEXT NOT NULL,final_url TEXT NOT NULL,article_text TEXT NOT NULL,fetched_at TEXT NOT NULL,truncated INTEGER NOT NULL,PRIMARY KEY(origin,source_id))')
   c.execute('INSERT INTO publisher_article_reads VALUES(?,?,?,?,?,?,?)',('company','legacy-story','https://example.com/legacy','https://example.com/legacy',old_text,dt.datetime.now(UTC).isoformat(),0))
  migrated=Research(legacy_store)
  row=legacy_store.rows('SELECT article_text,extractor_version FROM publisher_article_reads WHERE source_id=?',('legacy-story',))[0]
  self.assertEqual(row['article_text'],old_text)
  self.assertEqual(row['extractor_version'],0)
  with patch('backend.research.engine.read_public_article',return_value={'status':'available','text':'Freshly extracted article','url':'https://example.com/legacy'}) as fetch:
   result=migrated.post('article/read',{'id':'legacy-story','origin':'company','text_source':'publisher_page'})
  fetch.assert_called_once()
  self.assertEqual(result['text'],'Freshly extracted article')

 def test_explicit_refresh_upgrades_truncated_cache_and_keeps_it_on_failure(self):
  payload={'id':'story-1','origin':'company','text_source':'publisher_page'}
  with patch('backend.research.engine.read_public_article',return_value={'status':'available','text':'Old text','truncated':True}):
   self.research.post('article/read',payload)
  self.assertTrue(self.research.post('article/read',payload)['can_refresh'])
  self.research.article_last.clear()
  with patch('backend.research.engine.read_public_article',return_value={'status':'blocked'}):
   self.assertEqual(self.research.post('article/read',{**payload,'refresh_truncated':True})['status'],'blocked')
  self.assertEqual(self.research.post('article/read',payload)['text'],'Old text')
  self.research.article_last.clear()
  with patch('backend.research.engine.read_public_article',return_value={'status':'available','text':'Preview'}):
   result=self.research.post('article/read',{**payload,'refresh_truncated':True})
  self.assertEqual(result['status'],'unavailable')
  self.assertEqual(self.research.post('article/read',payload)['text'],'Old text')
  self.research.article_last.clear()
  with patch('backend.research.engine.read_public_article',return_value={'status':'available','text':'Longer text'}):
   self.research.post('article/read',{**payload,'refresh_truncated':True})
  current=self.research.post('article/read',payload)
  self.assertEqual(current['text'],'Longer text')
  self.assertFalse(current['can_refresh'])

 def test_explicit_refresh_reloads_nontruncated_publisher_page(self):
  payload={'id':'story-1','origin':'company','text_source':'publisher_page'}
  with patch('backend.research.engine.read_public_article',side_effect=[
   {'status':'available','text':'Saved page text with an outdated related-story module.','url':'https://example.com/1'},
   {'status':'available','text':'Fresh page text with the related-story module removed.','url':'https://example.com/1'},
  ]) as fetch:
   self.research.post('article/read',payload)
   self.research.article_last.clear()
   stamp=dt.datetime.now(UTC)-dt.timedelta(seconds=5)
   with patch('backend.research.engine.now',side_effect=[stamp.isoformat(),(stamp+dt.timedelta(seconds=1)).isoformat()]):
    result=self.research.post('article/read',{**payload,'refresh_page':True})
  self.assertEqual(fetch.call_count,2)
  self.assertEqual(result['status'],'available')
  self.assertEqual(self.research.post('article/read',payload)['text'],'Fresh page text with the related-story module removed.')

 def test_failed_nontruncated_refresh_preserves_saved_page_and_does_not_show_feed_excerpt(self):
  payload={'id':'story-1','origin':'company','text_source':'publisher_page'}
  old_text='Saved readable publisher page text.'
  with self.store.db() as c:
   c.execute('INSERT INTO event_article_content(event_id,article_text,updated_at) VALUES(?,?,?)',('story-1','Short publisher feed excerpt.',dt.datetime.now(UTC).isoformat()))
  with patch('backend.research.engine.read_public_article',side_effect=[{'status':'available','text':old_text,'url':'https://example.com/1'},{'status':'blocked','message':'Publisher restricted access'}]):
   self.research.post('article/read',payload)
   self.research.article_last.clear()
   failed=self.research.post('article/read',{**payload,'refresh_page':True})
  self.assertEqual(failed['status'],'blocked')
  self.assertEqual(self.research.post('article/read',payload)['text'],old_text)

 def test_cached_text_is_not_reused_after_saved_source_url_changes(self):
  with patch('backend.research.engine.read_public_article',side_effect=[{'status':'available','text':'First text','url':'https://example.com/1'},{'status':'available','text':'New text','url':'https://example.com/changed'}]) as fetch:
   self.research.post('article/read',{'id':'story-1','origin':'company'})
   with self.store.db() as c:c.execute('UPDATE events SET url=? WHERE id=?',('https://example.com/changed','story-1'))
   self.research.article_last.clear()
   result=self.research.post('article/read',{'id':'story-1','origin':'company'})
  self.assertEqual(fetch.call_count,2);self.assertEqual(result['text'],'New text')

 def test_reader_limits_concurrent_requests(self):
  self.assertTrue(self.research.article_gate.acquire(blocking=False));self.assertTrue(self.research.article_gate.acquire(blocking=False))
  try:
   with patch('backend.research.engine.read_public_article') as fetch:
    result=self.research.post('article/read',{'id':'story-1','origin':'company'})
   self.assertEqual(result['status'],'unavailable');fetch.assert_not_called()
  finally:
   self.research.article_gate.release();self.research.article_gate.release()

 def test_public_page_analysis_uses_bounded_saved_text_and_preserves_attribution(self):
  self.research.save_config({'enabled':True,'model':'local-test'})
  with self.assertRaisesRegex(ValueError,'Load public text'):self.research.post('article/analyze',{'id':'story-1','origin':'company'})
  with patch('backend.research.engine.read_public_article',return_value={'status':'available','text':'Public source text. '*600,'url':'https://example.com/1'}):
   page=self.research.post('article/read',{'id':'story-1','origin':'company'})
  with patch('backend.research.engine.read_public_article') as fetch:
   job_id=self.research.post('article/analyze',{'id':'story-1','origin':'company'})['job_id']
  fetch.assert_not_called()
  row=self.store.rows('SELECT status,payload FROM research_jobs WHERE id=?',(job_id,))[0];evidence=json.loads(row['payload'])['evidence'][0]
  self.assertEqual(row['status'],'queued');self.assertLessEqual(len(evidence['text']),6000)
  self.assertEqual(evidence['url'],'https://example.com/1');self.assertEqual(evidence['source'],'Publisher page · example.com')
  job=next(item for item in self.research.state()['jobs'] if item['id']==job_id)
  self.assertEqual((job['article_origin'],job['article_source_id'],job['article_captured_at']),('company','story-1',page['fetched_at']))

 def test_article_review_withholds_model_inferences_and_migrates_old_results(self):
  self.research.save_config({'enabled':True,'model':'local-test'})
  with patch('backend.research.engine.read_public_article',return_value={'status':'available','text':'A source quotation.','url':'https://example.com/1'}):
   self.research.post('article/read',{'id':'story-1','origin':'company'})
  job_id=self.research.post('article/analyze',{'id':'story-1','origin':'company'})['job_id']
  unsafe={'facts':[{'quote':'A source quotation.','source_id':'source'}],'reasoning':[{'text':'An unsupported implication.','source_ids':['source']}],'uncertainties':['An invented uncertainty.',ai.PARTIAL_REVIEW_NOTICE]}
  with patch('backend.research.engine.ai.model_names',return_value=['local-test']),patch('backend.research.ai.analyze',return_value=unsafe):self.research.process_one()
  saved=json.loads(self.store.rows('SELECT result FROM research_jobs WHERE id=?',(job_id,))[0]['result'])
  self.assertEqual(saved['reasoning'],[]);self.assertEqual(saved['uncertainties'],[ai.PARTIAL_REVIEW_NOTICE]);self.assertEqual(len(saved['facts']),1)
  saved.update(reasoning=unsafe['reasoning'],uncertainties=unsafe['uncertainties'],scope_note='Legacy review')
  with self.store.db() as c:c.execute('UPDATE research_jobs SET result=? WHERE id=?',(json.dumps(saved),job_id))
  Research(self.store)
  corrected=json.loads(self.store.rows('SELECT result FROM research_jobs WHERE id=?',(job_id,))[0]['result'])
  self.assertEqual(corrected['reasoning'],[]);self.assertEqual(corrected['uncertainties'],[ai.PARTIAL_REVIEW_NOTICE]);self.assertEqual(corrected['facts'],saved['facts'])

 def test_article_job_is_retrieved_for_current_cached_page_only(self):
  self.research.save_config({'enabled':True,'model':'local-test'})
  with patch('backend.research.engine.read_public_article',return_value={'status':'available','text':'A source quotation.','url':'https://example.com/1'}):
   self.research.post('article/read',{'id':'story-1','origin':'company'})
  job_id=self.research.post('article/analyze',{'id':'story-1','origin':'company'})['job_id']
  with self.store.db() as c:
   c.execute("UPDATE research_jobs SET status='ready',result=? WHERE id=?",(json.dumps({'facts':[],'reasoning':[{'text':'Unsupported'}],'uncertainties':['Unsupported']}),job_id))
   for n in range(101):c.execute('INSERT INTO research_jobs VALUES(?,?,?,?,?,?,?,?)',(f'new-{n}','Recent','ready','{}',None,None,'9999','9999'))
  self.assertNotIn(job_id,[item['id'] for item in self.research.state()['jobs']])
  job=self.research.post('article/job',{'id':'story-1','origin':'company'})['job']
  self.assertEqual(job['id'],job_id);self.assertEqual(job['result']['reasoning'],[])
  with self.store.db() as c:c.execute("UPDATE publisher_article_reads SET fetched_at='2026-01-01' WHERE source_id='story-1'")
  self.assertIsNone(self.research.post('article/job',{'id':'story-1','origin':'company'})['job'])

 def test_reused_review_is_filtered_before_saving_article_result(self):
  self.research.save_config({'enabled':True,'model':'local-test'})
  with patch('backend.research.engine.read_public_article',return_value={'status':'available','text':'A source quotation.','url':'https://example.com/1'}):
   self.research.post('article/read',{'id':'story-1','origin':'company'})
  job_id=self.research.post('article/analyze',{'id':'story-1','origin':'company'})['job_id']
  payload=json.loads(self.store.rows('SELECT payload FROM research_jobs WHERE id=?',(job_id,))[0]['payload'])
  payload['task']='news';payload['evidence'][0].pop('article_origin');payload['evidence'][0].pop('article_source_id');payload['evidence'][0].pop('article_captured_at')
  unsafe={'facts':[],'reasoning':[{'text':'Unsupported'}],'uncertainties':['Unsupported']}
  with self.store.db() as c:c.execute('INSERT INTO research_jobs VALUES(?,?,?,?,?,?,?,?)',('existing','Existing','ready',json.dumps(payload),json.dumps(unsafe),None,'2020','2020'))
  with patch('backend.research.engine.ai.model_names',return_value=['local-test']):self.research.process_one()
  row=self.store.rows('SELECT status,result FROM research_jobs WHERE id=?',(job_id,))[0]
  self.assertEqual(row['status'],'ready');self.assertEqual(json.loads(row['result'])['reasoning'],[]);self.assertEqual(json.loads(row['result'])['uncertainties'],[])


if __name__=='__main__':unittest.main()
