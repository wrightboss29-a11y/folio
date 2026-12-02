import tempfile
import unittest
from pathlib import Path
from backend.store import Store

class HistoricalTopics(unittest.TestCase):
 def test_derived_tags_preserve_saved_alert_and_exclude_nonissuer_news(self):
  with tempfile.TemporaryDirectory() as folder:
   s=Store(Path(folder)/'x.sqlite3');item=s.instrument('INTC');item['verified']=True;item['status']='watching';s.save_instrument(item)
   event={'id':'test','symbol':'INTC','kind':'company','title':'Intel to acquire a technology company','url':'https://example.com','published_at':'2026-10-26T12:00:00+00:00','occurs_at':None,'source':'Issuer','summary':''}
   s.ingest_event(event);before=s.rows('SELECT * FROM alerts')[0]
   a=s.snapshot()['alerts'][0];self.assertIn('company_deals',a['headline_topics']);self.assertEqual(a['kind'],'company');self.assertEqual(s.rows('SELECT * FROM alerts')[0],before)
   with s.db() as c:c.execute("UPDATE events SET kind='news' WHERE id='test'")
   self.assertEqual(s.snapshot()['alerts'][0]['headline_topics'],[])
if __name__=='__main__':unittest.main()
