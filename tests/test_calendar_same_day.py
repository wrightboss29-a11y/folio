import datetime as dt
import unittest
from backend.providers import bloom_energy_calendar_events,broadcom_calendar_events,nvidia_calendar_events,microsoft_earnings_calendar_events
from backend.store import UTC

class CalendarSameDayTests(unittest.TestCase):
 def test_official_issuer_calendars_include_today_but_not_yesterday(self):
  moment=dt.datetime(2026,10,28,12,tzinfo=UTC)
  cases=[(bloom_energy_calendar_events,'10/28/2026 : Earnings Call','10/27/2026 : Earnings Call','https://investor.bloomenergy.com/call'),(broadcom_calendar_events,'October 28, 2026 5:00 PM EDT : Earnings Call','October 27, 2026 5:00 PM EDT : Earnings Call','https://investors.broadcom.com/call'),(nvidia_calendar_events,'October 28, 2026 2:00 PM PT : Financial Results','October 27, 2026 2:00 PM PT : Financial Results','https://investor.nvidia.com/call')]
  for parser,today,yesterday,url in cases:
   with self.subTest(parser=parser.__name__):
    for title,expected in [(today,1),(yesterday,0)]:
     body=f'<rss><channel><item><title>{title}</title><link>{url}</link><pubDate>Mon, 26 Oct 2026 12:00:00 GMT</pubDate></item></channel></rss>'.encode()
     self.assertEqual(len(parser(body,'America/New_York',moment)),expected)
 def test_microsoft_today_retains_date_only_precision(self):
  page=b'<h2>Upcoming Microsoft FY27 Q1 Earnings</h2><p>October 28, 2026</p>'
  events=microsoft_earnings_calendar_events(page,'America/New_York',dt.datetime(2026,10,28,12,tzinfo=UTC))
  self.assertEqual(len(events),1);self.assertTrue(events[0]['source'].endswith('(date only)'))
  self.assertFalse(microsoft_earnings_calendar_events(page,'America/New_York',dt.datetime(2026,10,29,12,tzinfo=UTC)))
if __name__=='__main__':unittest.main()
