import datetime as dt
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from backend.providers import Collector
from backend.store import Store, UTC

class CalendarHistoryTests(unittest.TestCase):
 def test_successful_refresh_preserves_past_and_removes_missing_future(self):
  with tempfile.TemporaryDirectory() as folder:
   s=Store(Path(folder)/'test.sqlite3');c=Collector(s);now=dt.datetime.now(UTC)
   for id,delta in [('past',-3),('future',3)]:
    event={'id':id,'symbol':'AVGO','kind':'earnings','title':id,'url':'https://investors.broadcom.com/call','published_at':now.isoformat(),'occurs_at':(now+dt.timedelta(days=delta)).isoformat(),'source':'Broadcom Investor Relations Event Calendar','summary':'Scheduled source date'}
    s.ingest_event(event,notify=False)
   with patch('backend.providers.fetch',return_value=b'<rss><channel/></rss>'),patch('backend.providers.bea_schedule_events',return_value=[]),patch('backend.providers.fomc_schedule_events',return_value=[]),patch('backend.providers.bloom_energy_calendar_events',return_value=[]),patch('backend.providers.Collector.load_amd_calendar_events',return_value=[]),patch('backend.providers.bls_schedule_events',return_value=[]):c.poll_economic_calendar()
   self.assertEqual({r['id'] for r in s.rows("SELECT id FROM events WHERE symbol='AVGO'")},{'past'})
   self.assertEqual(s.rows("SELECT status FROM sources WHERE id='calendar:avgo'")[0]['status'],'ok')
if __name__=='__main__':unittest.main()
