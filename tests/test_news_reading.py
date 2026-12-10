import datetime as dt
import tempfile
import unittest
from pathlib import Path

from backend.store import Store, UTC
from backend.research.engine import Research
from backend.publisher_reader import ARTICLE_TEXT_VERSION


class NewsReadingTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
  self.store=Store(Path(self.tmp.name)/'folio.sqlite3');self.research=Research(self.store)
  self.store.ingest_event({'id':'saved-story','symbol':'NVDA','kind':'company','title':'A release','summary':'Original excerpt','url':'https://example.com/story','published_at':dt.datetime.now(UTC).isoformat(),'occurs_at':None,'source':'Issuer'},notify=False)

 def test_search_matches_current_cached_publisher_text(self):
  with self.store.db() as c:
   c.execute('INSERT INTO publisher_article_reads (origin,source_id,source_url,final_url,article_text,fetched_at,truncated,extractor_version) VALUES(?,?,?,?,?,?,?,?)',(
    'company','saved-story','https://example.com/story','https://example.com/story',
    'Publisher reported a 50% increase',dt.datetime.now(UTC).isoformat(),0,ARTICLE_TEXT_VERSION))
  self.assertEqual(self.research.news_archive(query='50% increase',text_scope='page')['total'],1)
  self.assertEqual(self.research.news_archive(query='50_ increase')['total'],0)
  with self.store.db() as c:
   c.execute("UPDATE publisher_article_reads SET fetched_at='2000-01-01'")
  self.assertEqual(self.research.news_archive(query='50% increase')['total'],0)

 def test_grouped_article_retains_tickers_and_shares_read_state(self):
  for symbol in ('NVDA','AMD','INTC'):
   self.store.save_instrument({**self.store.instrument(symbol),'verified':True,'status':'watching'})
  for symbol,href in [('AMD','https://www.example.com/story?utm_source=feed'),('INTC','https://example.com/independent')]:
   self.store.ingest_event({'id':symbol,'symbol':symbol,'kind':'news','title':'A release','summary':'Follow-up excerpt',
     'url':href,'published_at':dt.datetime.now(UTC).isoformat(),'occurs_at':None,'source':'Publisher'},notify=False)
  grouped=self.research.news_archive(unique=True)
  self.assertEqual(grouped['total'],2)
  article=next(item for item in grouped['items'] if item['same_source_count']==2)
  self.assertEqual({article['symbol'],*[item['symbol'] for item in article['shared_tickers']]},{'NVDA','AMD'})
  mark={'id':article['id'],'read_version':article['read_version'],'grouped':True}
  self.research.mark_news_reading({**mark,'action':'read'})
  self.assertEqual(self.research.news_archive(reading='read')['total'],2)
  self.assertEqual(self.research.news_archive(reading='unread',unique=True)['total'],1)
  self.research.mark_news_reading({**mark,'action':'unread'})
  self.assertEqual(self.research.news_archive(reading='read')['total'],0)

 def test_same_url_records_each_show_the_other_company(self):
  for symbol in ('NVDA','AMD'):
   self.store.save_instrument({**self.store.instrument(symbol),'verified':True,'status':'watching'})
  self.store.ingest_event({'id':'amd-same-url','symbol':'AMD','kind':'news','title':'A release','summary':'Follow-up',
    'url':'https://example.com/story','published_at':dt.datetime.now(UTC).isoformat(),'occurs_at':None,'source':'Publisher'},notify=False)
  items=self.research.news_archive(unique=False)['items']
  by_symbol={item['symbol']:item for item in items}
  self.assertEqual([item['symbol'] for item in by_symbol['NVDA']['shared_tickers']],['AMD'])
  self.assertEqual([item['symbol'] for item in by_symbol['AMD']['shared_tickers']],['NVDA'])

 def test_news_page_filters_ignore_text_from_an_older_extractor(self):
  with self.store.db() as c:
   c.execute('INSERT INTO publisher_article_reads (origin,source_id,source_url,final_url,article_text,fetched_at,truncated) VALUES(?,?,?,?,?,?,?)',
    ('company','saved-story','https://example.com/story','https://example.com/story','Older article extraction',dt.datetime.now(UTC).isoformat(),0))
  self.assertEqual(self.research.news_archive(page_access='saved')['total'],0)
  self.assertEqual(self.research.news_archive(text_scope='page')['total'],0)
  self.assertEqual(self.research.news_archive(page_access='unchecked')['items'][0]['publisher_page_status'],'unchecked')

 def test_publisher_page_access_filters_and_recent_outcomes(self):
  now=dt.datetime.now(UTC)
  self.store.ingest_event({'id':'blocked-story','symbol':'NVDA','kind':'news','title':'Publisher restricted article','summary':'Saved excerpt','url':'https://blocked.example/story','published_at':now.isoformat(),'occurs_at':None,'source':'Publisher'},notify=False)
  self.store.ingest_event({'id':'unavailable-story','symbol':'NVDA','kind':'news','title':'Publisher timeout article','summary':'Saved excerpt','url':'https://slow.example/story','published_at':now.isoformat(),'occurs_at':None,'source':'Publisher'},notify=False)
  self.store.ingest_event({'id':'expired-story','symbol':'NVDA','kind':'news','title':'Previously read article','summary':'Saved excerpt','url':'https://old.example/story','published_at':now.isoformat(),'occurs_at':None,'source':'Publisher'},notify=False)
  with self.store.db() as c:
   c.executemany('INSERT INTO publisher_article_access VALUES(?,?,?,?,?,?)',[
    ('company','blocked-story','https://blocked.example/story','blocked','Publisher restricted access',now.isoformat()),
    ('company','unavailable-story','https://slow.example/story','unavailable','Publisher timed out',now.isoformat()),
    ('company','expired-story','https://old.example/story','available','Readable text was saved', (now-dt.timedelta(days=10)).isoformat()),
    ('company','changed-url','https://stale.example/story','blocked','Old URL was blocked',now.isoformat()),
   ])
   c.execute('INSERT INTO publisher_article_reads (origin,source_id,source_url,final_url,article_text,fetched_at,truncated,extractor_version) VALUES(?,?,?,?,?,?,?,?)',('company','cached-story','https://cached.example/story','https://cached.example/story','Cached public article text',now.isoformat(),0,ARTICLE_TEXT_VERSION))
   c.execute("INSERT INTO events(id,symbol,kind,title,summary,url,published_at,occurs_at,source) VALUES(?,?,?,?,?,?,?,?,?)",('cached-story','NVDA','news','Cached article','Saved excerpt','https://cached.example/story',now.isoformat(),None,'Publisher'))
  blocked=self.research.news_archive(page_access='blocked')
  temporary=self.research.news_archive(page_access='unavailable')
  expired=self.research.news_archive(page_access='expired')
  unchecked=self.research.news_archive(page_access='unchecked')
  saved=self.research.news_archive(page_access='saved')
  self.assertEqual([item['id'] for item in blocked['items']],['blocked-story'])
  self.assertEqual(blocked['items'][0]['publisher_page_message'],'Publisher restricted access')
  self.assertEqual([item['id'] for item in temporary['items']],['unavailable-story'])
  self.assertEqual([item['id'] for item in expired['items']],['expired-story'])
  self.assertEqual([item['id'] for item in saved['items']],['cached-story'])
  self.assertIn('saved-story',{item['id'] for item in unchecked['items']})
  self.assertNotIn('blocked-story',{item['id'] for item in unchecked['items']})
  self.assertEqual(self.research.news_archive(page_access='all')['total'],5)
  with self.assertRaisesRegex(ValueError,'publisher page status'):
   self.research.news_archive(page_access='unknown')

 def test_read_status_persists_and_updated_excerpt_requires_new_review(self):
  item=self.research.news_archive()['items'][0];old_version=item['read_version']
  result=self.research.post('news/reading',{'id':item['id'],'action':'read','read_version':old_version})
  self.assertTrue(result['read_at'])
  restored=Research(self.store).news_archive()['items'][0]
  self.assertTrue(restored['read_at']);self.assertFalse(restored['updated_since_read'])
  self.assertEqual(self.research.news_archive(reading='read')['total'],1)
  self.assertEqual(self.research.news_archive(reading='unread')['total'],0)
  with self.store.db() as c:c.execute('UPDATE events SET summary=? WHERE id=?',('Updated excerpt','saved-story'))
  changed=self.research.news_archive()['items'][0]
  self.assertTrue(changed['updated_since_read']);self.assertNotEqual(changed['read_version'],old_version)
  self.assertEqual(self.research.news_archive(reading='updated')['total'],1)
  self.assertEqual(self.research.news_archive(reading='unread')['total'],1)
  self.assertEqual(self.research.news_archive(reading='read')['total'],0)
  with self.assertRaisesRegex(ValueError,'changed'):self.research.post('news/reading',{'id':'saved-story','action':'read','read_version':old_version})
  self.research.post('news/reading',{'id':'saved-story','action':'read','read_version':changed['read_version']})
  self.assertFalse(self.research.news_archive()['items'][0]['updated_since_read'])
  self.research.post('news/reading',{'id':'saved-story','action':'unread'})
  self.assertIsNone(self.research.news_archive()['items'][0]['read_at'])
  self.assertEqual(len(self.store.rows('SELECT * FROM events WHERE id=?',('saved-story',))),1)

 def test_invalid_read_action_does_not_save_state(self):
  for payload in ({'id':'missing','action':'read','read_version':'x'},{'id':'saved-story','action':'read'},{'id':'saved-story','action':'save'}):
   with self.assertRaises(ValueError):self.research.post('news/reading',payload)
  self.assertFalse(self.store.rows('SELECT * FROM news_reading'))

 def test_reading_filters_compose_with_search_and_pagination(self):
  for index,symbol in enumerate(('AMD','AMD','NVDA')):
   self.store.ingest_event({'id':f'item-{index}','symbol':symbol,'kind':'news','title':f'Chip update {index}','summary':'Source excerpt','url':f'https://example.com/{index}','published_at':(dt.datetime.now(UTC)-dt.timedelta(minutes=index)).isoformat(),'occurs_at':None,'source':'Issuer'},notify=False)
  first=self.research.news_archive(query='Chip',symbols=['AMD'],restrict_symbols=True,reading='unread',limit=1)
  self.assertEqual(first['total'],2);self.assertTrue(first['has_more']);self.assertEqual(first['items'][0]['id'],'item-0')
  item=first['items'][0];self.research.post('news/reading',{'id':item['id'],'action':'read','read_version':item['read_version']})
  unread=self.research.news_archive(query='Chip',symbols=['AMD'],restrict_symbols=True,reading='unread',limit=1)
  read=self.research.news_archive(query='Chip',symbols=['AMD'],restrict_symbols=True,reading='read',limit=1)
  self.assertEqual((unread['total'],unread['items'][0]['id'],unread['has_more']),(1,'item-1',False))
  self.assertEqual((read['total'],read['items'][0]['id']),(1,'item-0'))

 def test_date_source_kind_and_text_filters_across_pages(self):
  start=dt.datetime.now(UTC)-dt.timedelta(minutes=1)
  for identifier,label,age,summary in (
    ('recent-a','Daily Publisher',0,'Detailed excerpt'),
    ('recent-b','Daily Publisher',1,'Another excerpt'),
    ('headline','Daily Publisher',2,'Market update'),
    ('other','Other publication',3,'Additional reporting'),
    ('old','Daily Publisher',10080,'Older excerpt'),
  ):
   self.store.ingest_event({'id':identifier,'symbol':'NVDA','kind':'news','title':'Market update','summary':summary,
    'url':f'https://example.com/{identifier}','published_at':(start-dt.timedelta(minutes=age)).isoformat(),
    'occurs_at':None,'source':label},notify=False)
  filters=dict(kind='publisher',days=7,source_label='Daily Publisher',text_scope='saved',limit=1)
  first=self.research.news_archive(**filters)
  self.assertEqual((first['total'],first['items'][0]['id'],first['has_more']),(2,'recent-a',True))
  self.assertEqual(first['available_sources'],['Daily Publisher','Other publication'])
  second=self.research.news_archive(**filters,offset=1,snapshot=first['snapshot'],as_of=first['as_of'])
  self.assertEqual((second['total'],second['items'][0]['id'],second['has_more']),(2,'recent-b',False))
  self.assertEqual(self.research.news_archive(kind='publisher',days=7,text_scope='headline')['items'][0]['id'],'headline')
  self.assertEqual(self.research.news_archive(kind='issuer')['items'][0]['id'],'saved-story')
  self.assertEqual(self.research.news_archive(text_scope='full')['total'],0)
  for invalid in ({'days':12},{'text_scope':'missing'},{'source_label':'a'*241}):
   with self.assertRaises(ValueError):self.research.news_archive(**invalid)


if __name__=='__main__':unittest.main()
