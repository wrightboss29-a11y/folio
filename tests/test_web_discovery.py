import datetime as dt
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from backend.store import Store,UTC
from backend.web_discovery import LocalWebDiscovery,_ResultParser,_canonical_url


class WebDiscoveryTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
  self.store=Store(Path(self.temp.name)/'folio.sqlite3')
  instrument=self.store.instrument('NVDA');instrument['verified']=True;instrument['status']='watching';self.store.save_instrument(instrument)
  self.discovery=LocalWebDiscovery(self.store)
 def item(self,url='https://publisher.example/story?utm_source=test',**extra):
  return {'url':url,'canonical_url':_canonical_url(url),'title':'Company release','snippet':'A short search excerpt.','site':'publisher.example','engines':'engine one','published_at':'','published_label':'',**extra}
 def test_parser_keeps_public_links_and_explicit_source_metadata(self):
  document='''<article class="result"><h3><a href="https://publisher.example/story">Issuer <span>release</span></a></h3><p class="content">A short <b>search excerpt</b>.</p><time datetime="2026-11-08T12:00:00Z">Nov 8</time><div class="engines"><span>engine one</span></div></article><article class="result"><h3><a href="http://127.0.0.1/admin">Internal</a></h3></article>'''
  parser=_ResultParser();parser.feed(document)
  self.assertEqual(len(parser.results),1);self.assertEqual(parser.results[0]['title'],'Issuer release')
  self.assertEqual(parser.results[0]['published_at'],'2026-11-08T12:00:00+00:00')
  self.assertEqual(parser.results[0]['engines'],['engine one'])
 def test_canonical_url_removes_tracking_and_preserves_original_result_url(self):
  original='https://publisher.example/story?utm_source=search&id=7#section'
  self.assertEqual(_canonical_url(original),'https://publisher.example/story?id=7')
  self.assertEqual(self.item(original)['url'],original)
 def test_storage_revalidates_links_and_derives_identity_from_actual_url(self):
  legitimate=self.item('https://publisher.example/story')
  conflicting=self.item('https://different.example/other',canonical_url=legitimate['canonical_url'])
  invalid={'url':'http://127.0.0.1/admin','canonical_url':legitimate['canonical_url'],'title':'Unsafe'}
  count=self.discovery._save_leads({'items':[legitimate,invalid,conflicting]},{'query':'NVDA','symbol':'NVDA','theme':''},'2026-11-08T17:00:00+00:00')
  self.assertEqual(count,2)
  leads=self.discovery.state()['items']
  self.assertEqual(len(leads),2)
  self.assertEqual({item['original_urls'][0] for item in leads},{legitimate['url'],conflicting['url']})
 def test_malformed_metadata_does_not_abort_or_overwrite_valid_batch(self):
  target={'query':'NVDA news','symbol':'NVDA','theme':''}
  now=dt.datetime.now(UTC).isoformat()
  self.discovery._save_leads({'items':[self.item(title='Original title')]},target,now)
  bad=self.item(title={'unexpected':'object'},snippet=None,site=4,published_at=['bad'],published_label=None)
  good=self.item('https://publisher.example/second',title='Valid second story')
  self.assertEqual(self.discovery._save_leads({'items':[bad,good]},target,now),2)
  items={item['title']:item for item in self.discovery.state()['items']}
  self.assertIn('Original title',items)
  self.assertIn('Valid second story',items)
  self.assertEqual(items['Original title']['snippet'],'A short search excerpt.')
  self.assertIsNone(items['Original title']['published_at'])
 def test_background_query_saves_a_bounded_search_lead_not_news_evidence(self):
  found=self.item()
  self.discovery.search=Mock(return_value={'available':True,'checked_at':'2026-11-08T17:00:00+00:00','items':[found]})
  self.assertTrue(self.discovery.poll_background(dt.datetime(2026,11,8,17,tzinfo=UTC)))
  state=self.discovery.state()
  self.assertEqual(state['count'],1);self.assertEqual(state['items'][0]['source_type'],'search_result')
  self.assertEqual(state['items'][0]['original_urls'],[found['url']])
  self.assertEqual(state['items'][0]['symbols'],['NVDA']);self.assertIsNone(state['items'][0]['published_at'])
  self.assertEqual(len(self.store.rows('SELECT * FROM events')),0)
  self.assertEqual(len(self.store.rows('SELECT * FROM alerts')),0)
 def test_duplicate_search_result_preserves_links_and_query_context(self):
  first=self.item();self.discovery._save_leads({'items':[first]},{'query':'NVDA Nvidia news','symbol':'NVDA','theme':''},'2026-11-08T17:00:00+00:00')
  alternate=self.item('https://publisher.example/story?ref=homepage',title='Updated title',engines='engine two')
  self.discovery._save_leads({'items':[alternate]},{'query':'NVIDIA supply updates','symbol':'','theme':'AI chips'},'2026-11-08T17:15:00+00:00')
  lead=self.discovery.state()['items'][0]
  self.assertEqual(len(lead['original_urls']),2);self.assertEqual(lead['queries'],['NVDA Nvidia news','NVIDIA supply updates'])
  self.assertEqual(lead['symbols'],['NVDA']);self.assertEqual(lead['themes'],['AI chips'])
 def test_sparse_search_result_keeps_existing_lead_description(self):
  self.discovery._save_leads({'items':[self.item()]},{'query':'NVDA news','symbol':'NVDA','theme':''},'2026-11-08T17:00:00+00:00')
  sparse=self.item(title='',snippet='',site='',engines='engine two')
  self.discovery._save_leads({'items':[sparse]},{'query':'NVDA updates','symbol':'NVDA','theme':''},'2026-11-08T17:15:00+00:00')
  lead=self.discovery.state()['items'][0]
  self.assertEqual((lead['title'],lead['snippet'],lead['site']),('Company release','A short search excerpt.','publisher.example'))
  self.assertIn('engine two',lead['engines'])
 def test_older_result_does_not_replace_newer_preview_or_move_it_back(self):
  target={'query':'NVDA news','symbol':'NVDA','theme':''}
  self.discovery._save_leads({'items':[self.item(title='Newer title')]},target,'2026-11-08T17:15:00+00:00')
  self.discovery._save_leads({'items':[self.item(title='Older title',engines='another source')]},target,'2026-11-08T17:00:00+00:00')
  lead=self.discovery.state()['items'][0]
  self.assertEqual(lead['title'],'Newer title')
  self.assertEqual(lead['last_seen_at'],'2026-11-08T17:15:00+00:00')
  self.assertIn('another source',lead['engines'])
 def test_forbidden_search_pauses_the_background_schedule(self):
  self.discovery.search=Mock(return_value={'available':False,'error_code':403,'items':[],'message':'HTTP 403; no bypass.'})
  now=dt.datetime(2026,11,8,17,tzinfo=UTC)
  self.assertFalse(self.discovery.poll_background(now))
  state=self.discovery.state();self.assertEqual(state['source']['status'],'paused')
  next_run=dt.datetime.fromisoformat(state['state']['next_run_at'])
  self.assertGreaterEqual(next_run,now+dt.timedelta(hours=24))
  self.assertFalse(self.discovery.poll_background(now+dt.timedelta(hours=1)))
  self.assertEqual(self.discovery.search.call_count,1)

 def test_general_refresh_preserves_each_provider_failure_backoff(self):
  future='2099-01-01T00:00:00+00:00'
  with self.store.db() as connection:
   connection.execute('UPDATE web_discovery_state SET next_run_at=?,failures=1 WHERE id=1',(future,))
   connection.execute('UPDATE gdelt_discovery_state SET next_run_at=?,failures=2 WHERE id=1',(future,))
   connection.execute('UPDATE google_news_discovery_state SET next_run_at=?,failures=0 WHERE id=1',(future,))
  self.assertTrue(self.discovery.request_background_refresh())
  state=self.discovery.state()
  self.assertEqual(state['state']['next_run_at'],future)
  self.assertEqual(state['gdelt_state']['next_run_at'],future)
  self.assertLess(dt.datetime.fromisoformat(state['google_state']['next_run_at']),dt.datetime.fromisoformat(future))
  self.discovery.search=Mock()
  self.assertFalse(self.discovery.poll_background())
  self.discovery.search.assert_not_called()

 def test_gdelt_timeout_rotates_queries_without_changing_google_schedule(self):
  now=dt.datetime(2026,11,8,17,tzinfo=UTC)
  with self.store.db() as connection:
   connection.execute('UPDATE google_news_discovery_state SET cursor=7,next_run_at=? WHERE id=1',((now+dt.timedelta(minutes=10)).isoformat(),))
  self.discovery._request_gdelt_search=Mock(return_value={'available':False,'message':'Timed out'})
  self.assertFalse(self.discovery.poll_gdelt_background(now))
  state=self.discovery.state()
  self.assertEqual(state['gdelt_state']['cursor'],1)
  self.assertEqual(state['gdelt_state']['failures'],1)
  self.assertGreaterEqual(dt.datetime.fromisoformat(state['gdelt_state']['next_run_at']),now+dt.timedelta(minutes=15))
  self.assertEqual(state['google_state']['cursor'],7)
  self.assertFalse(self.discovery.poll_gdelt_background(now+dt.timedelta(minutes=1)))
  self.discovery._request_gdelt_search.assert_called_once()

 def test_gdelt_rate_limit_keeps_query_and_obeys_backoff(self):
  now=dt.datetime(2026,11,8,17,tzinfo=UTC)
  self.discovery._request_gdelt_search=Mock(return_value={'available':False,'error_code':429,'message':'Rate limited'})
  self.assertFalse(self.discovery.poll_gdelt_background(now))
  state=self.discovery.state()['gdelt_state']
  self.assertEqual(state['cursor'],0)
  self.assertGreaterEqual(dt.datetime.fromisoformat(state['next_run_at']),now+dt.timedelta(hours=1))
  self.assertFalse(self.discovery.poll_gdelt_background(now+dt.timedelta(minutes=30)))
  self.discovery._request_gdelt_search.assert_called_once()

 def test_lead_reviews_survive_paging_and_clear_without_creating_evidence(self):
  for index in range(2):
   item=self.item(f'https://publisher.example/story{index}',engines=['engine one','engine two'])
   self.discovery._save_leads({'items':[item]},{'query':'NVDA news','symbol':'NVDA','theme':''},f'2026-11-08T17:0{index}:00+00:00')
  first=self.discovery.state(limit=1)
  lead=first['items'][0]
  rating=self.discovery.review_lead({'lead_id':lead['id'],'status':'useful'})
  self.assertEqual(rating['article_read_status'],'queued')
  self.assertTrue(rating['article_read_message'])
  cursor=(lead['last_seen_at'],lead['id'])
  second=self.discovery.state(limit=1,before_seen=cursor[0],before_id=cursor[1])
  other=second['items'][0]
  self.discovery.review_lead({'lead_id':other['id'],'status':'duplicate'})
  second=self.discovery.state(limit=1,before_seen=cursor[0],before_id=cursor[1])
  self.assertEqual(second['items'][0]['review_status'],'duplicate')
  summary=second['review_summary'];self.assertEqual(summary['reviewed'],2);self.assertEqual(summary['useful_share_pct'],50)
  self.assertEqual({row['engine'] for row in summary['engines']},{'engine one','engine two'})
  self.discovery.review_lead({'lead_id':lead['id'],'status':'unreviewed'})
  self.assertEqual(self.discovery.state()['review_summary']['reviewed'],1)
  self.assertEqual(len(self.store.rows('SELECT * FROM events')),0)
  self.assertEqual(len(self.store.rows('SELECT * FROM alerts')),0)

 def test_search_saved_scans_archive_without_contacting_a_provider(self):
  self.discovery._save_leads({'items':[self.item(title='Chip supply report')]},{'query':'NVDA news','symbol':'NVDA','theme':'AI chips'},'2026-11-08T17:00:00+00:00')
  self.discovery._save_leads({'items':[self.item('https://publisher.example/other',title='Energy report')]},{'query':'Energy news','symbol':'','theme':'power'},'2026-11-08T17:01:00+00:00')
  self.discovery.search=Mock()
  for term in ('nvda','CHIP SUPPLY','ai chips','engine one'):
   result=self.discovery.search_saved(term)
   self.assertGreaterEqual(result['count'],1)
   self.assertTrue(any(item['title']=='Chip supply report' for item in result['items']))
  self.assertEqual(self.discovery.search_saved("' OR 1=1 --")['count'],0)
  self.discovery._save_leads({'items':[self.item('https://publisher.example/orsted',title='Ørsted offshore wind update')]},{'query':'wind','symbol':'','theme':'wind'},'2026-11-08T17:02:00+00:00')
  self.assertEqual(self.discovery.search_saved('ørsted')['count'],1)  # SQLite lower() is ASCII-only; non-ASCII names must still match
  self.assertEqual(self.discovery.search_saved('ØRSTED')['count'],1)
  with self.store.db() as connection:
   connection.execute("UPDATE web_discovery_leads SET original_urls=? WHERE title=?", ('[\"https://127.0.0.1/admin\",\"https://publisher.example/story\"]','Chip supply report'))
  self.assertEqual(self.discovery.search_saved('chip supply')['items'][0]['original_urls'],['https://publisher.example/story'])
  for invalid in ('', ' '*4, 'x'*121):
   with self.assertRaises(ValueError):self.discovery.search_saved(invalid)
  self.discovery.search.assert_not_called()
  self.assertEqual(len(self.store.rows('SELECT * FROM alerts')),0)

 def test_search_saved_filters_review_status_before_pagination(self):
  target={'query':'NVDA news','symbol':'NVDA','theme':''}
  self.discovery._save_leads({'items':[self.item('https://publisher.example/useful',title='Chip report'),self.item('https://publisher.example/unrated',title='Chip update')]},target,dt.datetime.now(UTC).isoformat())
  ids={item['title']:item['id'] for item in self.discovery.state()['items']}
  self.discovery.review_lead({'lead_id':ids['Chip report'],'status':'useful'})
  useful=self.discovery.search_saved('Chip',review='useful')
  self.assertEqual((useful['count'],useful['items'][0]['id'],useful['items'][0]['review_status']),(1,ids['Chip report'],'useful'))
  unrated=self.discovery.search_saved('Chip',review='unreviewed')
  self.assertEqual((unrated['count'],unrated['items'][0]['id']),(1,ids['Chip update']))
  with self.assertRaises(ValueError):self.discovery.search_saved('Chip',review='invalid')

 def test_saved_search_filters_exact_discovery_ticker(self):
  now=dt.datetime.now(UTC).isoformat()
  self.discovery._save_leads({'items':[self.item('https://publisher.example/ai',title='Infrastructure news')]},{'query':'AI news','symbol':'AI','theme':''},now)
  self.discovery._save_leads({'items':[self.item('https://publisher.example/other',title='AI appears in this unrelated title')]},{'query':'AIA news','symbol':'AIA','theme':''},now)
  found=self.discovery.search_saved('',symbol='ai')
  self.assertEqual((found['count'],found['symbol'],found['items'][0]['title']),(1,'AI','Infrastructure news'))
  self.assertEqual(self.discovery.search_saved('Infrastructure',symbol='AIA')['count'],0)
  with self.assertRaises(ValueError):self.discovery.search_saved('',symbol='bad ticker')

 def test_cleanup_preserves_old_useful_lead_and_expires_other_old_leads(self):
  target={'query':'NVDA news','symbol':'NVDA','theme':''}
  now=dt.datetime.now(UTC)
  self.discovery._save_leads({'items':[self.item('https://publisher.example/keep',title='Keep'),self.item('https://publisher.example/expire',title='Expire')]},target,now.isoformat())
  ids={item['title']:item['id'] for item in self.discovery.state()['items']}
  self.discovery.review_lead({'lead_id':ids['Keep'],'status':'useful'})
  with self.store.db() as connection:connection.execute('UPDATE web_discovery_leads SET last_seen_at=?',((now-dt.timedelta(days=100)).isoformat(),))
  self.discovery._save_leads({'items':[]},target,now.isoformat())
  self.assertEqual([item['id'] for item in self.discovery.useful_leads()['items']],[ids['Keep']])
  self.assertEqual({row['id'] for row in self.store.rows('SELECT id FROM web_discovery_leads')},{ids['Keep']})

 def test_saved_search_pages_same_timestamp_without_repeats(self):
  items=[self.item(f'https://publisher.example/paging-{i}',title='Paging fixture') for i in range(101)]
  self.discovery._save_leads({'items':items},{'query':'fixture','symbol':'NVDA','theme':''},'2026-11-08T17:00:00+00:00')
  first=self.discovery.search_saved('Paging fixture')
  self.assertEqual((first['count'],len(first['items']),first['has_more']),(101,100,True))
  last=first['items'][-1]
  second=self.discovery.search_saved('Paging fixture',last['last_seen_at'],last['id'])
  self.assertEqual((len(second['items']),second['has_more']),(1,False))
  self.assertNotIn(second['items'][0]['id'],{item['id'] for item in first['items']})
  with self.assertRaises(ValueError):self.discovery.search_saved('fixture','bad','bad')

 def test_review_validation_and_retention_do_not_leave_orphan_ratings(self):
  self.discovery._save_leads({'items':[self.item()]},{'query':'NVDA news','symbol':'NVDA','theme':''},'2026-11-08T17:00:00+00:00')
  lead=self.discovery.state()['items'][0]
  for payload in ({'lead_id':lead['id'],'status':'verified'}, {'lead_id':'bad','status':'useful'}, {'lead_id':lead['id'],'status':'useful','extra':True}):
   with self.assertRaises(ValueError):self.discovery.review_lead(payload)
  self.assertEqual(self.discovery.review_summary()['reviewed'],0)
  self.discovery.review_lead({'lead_id':lead['id'],'status':'stale'})
  with self.store.db() as connection:connection.execute('DELETE FROM web_discovery_leads WHERE id=?',(lead['id'],))
  self.assertEqual(len(self.store.rows('SELECT * FROM web_discovery_lead_reviews')),0)
  self.assertEqual(self.discovery.review_summary()['reviewed'],0)


if __name__=='__main__':unittest.main()
