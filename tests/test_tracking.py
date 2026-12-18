import datetime as dt
import email.utils
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from backend.store import Store,UTC,now
from backend.indicators import calculate
from backend.tracking import setup,UNDERLYINGS,seed_official_feeds,seed_official_research_feeds
from backend.providers import Collector,amd_calendar_ics_links,amd_ical_events,announced_company_event,announced_earnings_event,bloom_energy_calendar_events,broadcom_calendar_events,microsoft_earnings_calendar_events,nvidia_calendar_events,filing_notifiable,material_news_title,treasury_yield_curve_evidence,treasury_yield_curve_rows
from backend.insider import parse_form4_xml,format_form4_summary
from backend.credentials import load,save_market_key,save_alpaca_keys
from backend.documents import sec_text
from backend.research.engine import Research,market_evidence_max_age,market_evidence_task

class Tracking(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.s=Store(Path(self.temp.name)/'db.sqlite3')
 def directories(self):
  stocks=[{'ticker':i['symbol'],'name':i['name'],'cik':1045810 if i['symbol']=='NVDA' else 789019} for i in self.s.instruments() if i['symbol'] not in ['ABB','ATEPILAT-UNRESOLVED','SOLARIS-UNRESOLVED','NOWL','MULL','INTW','FBL']]
  funds=[{'symbol':x,'cik':1689873,'seriesId':'S0001','classId':'C0001'} for x in ['NOWL','MULL','INTW','FBL']]
  return stocks,funds
 def configure(self):return setup(self.s,*self.directories())
 def test_issuer_earnings_announcement_becomes_a_timed_calendar_event(self):
  item={'id':'feed-nvda','symbol':'NVDA','kind':'company','title':'NVIDIA to Announce Third Quarter 2026 Financial Results on October 28, 2026','url':'https://investor.example.com/nvda-results','source':'NVIDIA Investor Relations','published_at':'2026-10-20T12:00:00+00:00','summary':'NVIDIA will host a conference call at 2:00 p.m. PT to discuss results.'}
  event=announced_earnings_event(item,'America/New_York')
  self.assertEqual(event['kind'],'earnings');self.assertEqual(event['symbol'],'NVDA')
  scheduled=dt.datetime.fromisoformat(event['occurs_at']).astimezone(__import__('zoneinfo').ZoneInfo('America/Los_Angeles'))
  self.assertEqual(scheduled,dt.datetime(2026,10,28,14,0,tzinfo=__import__('zoneinfo').ZoneInfo('America/Los_Angeles')))
  self.assertNotIn('(date only)',event['source'])
 def test_issuer_earnings_announcement_without_time_stays_date_only(self):
  item={'symbol':'NVDA','title':'NVIDIA to Announce Third Quarter 2026 Earnings Results on October 28, 2026','url':'https://investor.example.com/nvda-results','source':'NVIDIA Investor Relations','published_at':'2026-10-20T12:00:00+00:00','summary':'Results will be released on October 28, 2026.'}
  repeated_date=announced_earnings_event(item,'America/New_York')
  self.assertIsNotNone(repeated_date)
  self.assertTrue(repeated_date['source'].endswith('(date only)'))
  item['summary']='NVIDIA will host a conference call on October 28, 2026.'
  event=announced_earnings_event(item,'America/New_York')
  self.assertTrue(event['source'].endswith('(date only)'))
  self.assertIn('did not specify an event time',event['summary'])
 def test_explicit_investor_day_schedule_becomes_a_timed_company_event(self):
  item={'symbol':'NVDA','title':'NVIDIA Investor Day scheduled for October 28, 2026','url':'https://investor.example.com/investor-day','source':'NVIDIA Investor Relations','published_at':'2026-10-20T12:00:00+00:00','summary':'The company will host its investor day at 2:00 p.m. PT.'}
  event=announced_company_event(item,'America/New_York')
  self.assertEqual(event['kind'],'company');self.assertEqual(event['symbol'],'NVDA');self.assertEqual(event['url'],item['url'])
  scheduled=dt.datetime.fromisoformat(event['occurs_at']).astimezone(__import__('zoneinfo').ZoneInfo('America/Los_Angeles'))
  self.assertEqual(scheduled,dt.datetime(2026,10,28,14,0,tzinfo=__import__('zoneinfo').ZoneInfo('America/Los_Angeles')))
 def test_company_event_date_requires_explicit_schedule_and_one_future_date(self):
  item={'symbol':'NVDA','title':'NVIDIA discusses its annual developer conference','url':'https://investor.example.com/event','source':'NVIDIA Investor Relations','published_at':'2026-10-20T12:00:00+00:00','summary':'The conference took place on October 18, 2026.'}
  self.assertIsNone(announced_company_event(item))
  item['title']='NVIDIA developer conference scheduled for October 28, 2026'
  item['summary']='The event will be held on November 2, 2026.'
  self.assertIsNone(announced_company_event(item))
 def test_bloom_official_event_feed_creates_future_date_only_calendar_records(self):
  body=b'''<rss><channel><item><title>10/22/2026 : Bloom Energy Q3 2026 Earnings Conference Call</title><link>https://investor.example.com/be-call</link><pubDate>Mon, 19 Oct 2026 17:51:48 GMT</pubDate><description>View the live Webcast</description></item></channel></rss>'''
  events=bloom_energy_calendar_events(body,'America/New_York',dt.datetime(2026,10,20,12,tzinfo=UTC))
  self.assertEqual(len(events),1);self.assertEqual(events[0]['kind'],'earnings');self.assertEqual(events[0]['symbol'],'BE')
  self.assertTrue(events[0]['source'].endswith('(date only)'));self.assertEqual(events[0]['url'],'https://investor.example.com/be-call')
 def test_broadcom_official_calendar_parses_timed_future_earnings_and_company_events(self):
  body=b'''<rss><channel><item><title>January 21, 2027 5:00 PM EST : Q4 2026 Broadcom Earnings Conference Call</title><link>https://investors.example.com/avgo-q4</link><pubDate>Thu, 21 Jan 2027 17:00:00 -0500</pubDate></item><item><title>November 3, 2026 10:00 AM EST : Investor Day</title><link>https://investors.example.com/avgo-investor-day</link><pubDate>Tue, 03 Nov 2026 10:00:00 -0500</pubDate></item><item><title>September 8, 2026 3:25 PM EDT : Old Conference</title><link>https://investors.example.com/old</link><pubDate>Tue, 08 Sep 2026 15:25:00 -0400</pubDate></item></channel></rss>'''
  events=broadcom_calendar_events(body,'America/New_York',dt.datetime(2026,10,20,12,tzinfo=UTC))
  self.assertEqual(len(events),2);earnings=next(event for event in events if event['kind']=='earnings');other=next(event for event in events if event['kind']=='company')
  self.assertEqual(earnings['symbol'],'AVGO');self.assertEqual(earnings['occurs_at'],'2027-01-21T22:00:00+00:00')
  self.assertEqual(earnings['source'],'Broadcom Investor Relations Event Calendar');self.assertIn('5:00 PM ET',earnings['summary'])
  self.assertEqual(other['occurs_at'],'2026-11-03T15:00:00+00:00')
 def test_nvidia_official_calendar_parses_timed_events_and_requires_issuer_links(self):
  body=b'''<rss><channel><item><title>November 18, 2026 2:00 PM PT : NVIDIA Third Quarter FY27 Financial Results</title><link>https://investor.nvidia.com/events-and-presentations/events-and-presentations/event-details/2026/q3-results/default.aspx</link><pubDate>Mon, 26 Oct 2026 16:00:00 GMT</pubDate></item><item><title>November 19, 2026 10:00 AM ET : Investor Conference</title><link>https://example.com/nvidia-event</link><pubDate>Mon, 26 Oct 2026 16:00:00 GMT</pubDate></item></channel></rss>'''
  events=nvidia_calendar_events(body,'America/New_York',dt.datetime(2026,10,26,12,tzinfo=UTC))
  self.assertEqual(len(events),1);event=events[0]
  self.assertEqual((event['symbol'],event['kind'],event['occurs_at']),('NVDA','earnings','2026-11-18T22:00:00+00:00'))
  self.assertEqual(event['source'],'NVIDIA Investor Relations Event Calendar');self.assertIn('2:00 PM PST',event['summary'])
 def test_microsoft_earnings_calendar_requires_upcoming_label_and_preserves_date_only_scope(self):
  page=b'''<html><h2>Upcoming Microsoft FY27 Q1 Earnings</h2><p>October 28, 2026</p><button>GET NOTIFICATION</button></html>'''
  events=microsoft_earnings_calendar_events(page,'America/New_York',dt.datetime(2026,10,24,12,tzinfo=UTC))
  self.assertEqual(len(events),1);event=events[0]
  self.assertEqual((event['symbol'],event['kind'],event['source']),('MSFT','earnings','Microsoft Investor Relations Calendar (date only)'))
  self.assertEqual(dt.datetime.fromisoformat(event['occurs_at']),dt.datetime(2026,10,28,16,tzinfo=UTC))
  self.assertIn('does not provide an event time',event['summary'])
  with self.assertRaisesRegex(ValueError,'labeled upcoming earnings date'):
   microsoft_earnings_calendar_events(b'<html>Microsoft announcements from October 2026</html>','America/New_York',dt.datetime(2026,10,24,12,tzinfo=UTC))
 def test_broadcom_calendar_poller_saves_events_and_reports_empty_schedule_as_healthy(self):
  body=b'''<rss><channel><item><title>January 21, 2027 5:00 PM EST : Q4 2026 Broadcom Earnings Conference Call</title><link>https://investors.example.com/avgo-q4</link><pubDate>Thu, 21 Jan 2027 17:00:00 -0500</pubDate></item></channel></rss>'''
  collector=Collector(self.s)
  with patch('backend.providers.fetch',return_value=body),patch('backend.providers.bea_schedule_events',return_value=[]),patch('backend.providers.fomc_schedule_events',return_value=[]),patch('backend.providers.bloom_energy_calendar_events',return_value=[]),patch('backend.providers.Collector.load_amd_calendar_events',return_value=[]),patch('backend.providers.bls_schedule_events',return_value=[]):collector.poll_economic_calendar()
  event=self.s.rows("SELECT * FROM events WHERE source='Broadcom Investor Relations Event Calendar'")[0]
  self.assertEqual((event['symbol'],event['kind'],event['occurs_at']),('AVGO','earnings','2027-01-21T22:00:00+00:00'))
  self.assertEqual(self.s.rows("SELECT status FROM sources WHERE id='calendar:avgo'")[0]['status'],'ok')
  with patch('backend.providers.fetch',return_value=b'<rss><channel/></rss>'),patch('backend.providers.bea_schedule_events',return_value=[]),patch('backend.providers.fomc_schedule_events',return_value=[]),patch('backend.providers.bloom_energy_calendar_events',return_value=[]),patch('backend.providers.Collector.load_amd_calendar_events',return_value=[]),patch('backend.providers.bls_schedule_events',return_value=[]):collector.poll_economic_calendar()
  self.assertEqual(self.s.rows("SELECT status,message FROM sources WHERE id='calendar:avgo'")[0]['status'],'ok')
  self.assertIn('0 upcoming events',self.s.rows("SELECT message FROM sources WHERE id='calendar:avgo'")[0]['message'])
  self.assertFalse(self.s.rows("SELECT * FROM events WHERE source='Broadcom Investor Relations Event Calendar'"))
 def test_nvidia_official_calendar_poller_saves_events_and_reports_source_health(self):
  from zoneinfo import ZoneInfo
  event_date=dt.datetime.now(UTC).date()+dt.timedelta(days=14)
  title_date=f'{event_date.strftime("%B")} {event_date.day}, {event_date.year}'
  body=f'''<rss><channel><item><title>{title_date} 2:00 PM PT : NVIDIA Financial Results</title><link>https://investor.nvidia.com/events-and-presentations/events-and-presentations/event-details/results/default.aspx</link><pubDate>Mon, 26 Oct 2026 16:00:00 GMT</pubDate></item></channel></rss>'''.encode()
  collector=Collector(self.s)
  # Pin the clock to the feed's publish date so the Nov 18, 2026 fixture stays an upcoming event.
  real_nvidia=nvidia_calendar_events;pinned=lambda document,timezone='America/New_York',moment=None:real_nvidia(document,timezone,moment=dt.datetime(2026,10,26,16,tzinfo=UTC))
  with patch('backend.providers.nvidia_calendar_events',pinned),patch('backend.providers.fetch',return_value=body),patch('backend.providers.bea_schedule_events',return_value=[]),patch('backend.providers.fomc_schedule_events',return_value=[]),patch('backend.providers.bloom_energy_calendar_events',return_value=[]),patch('backend.providers.broadcom_calendar_events',return_value=[]),patch('backend.providers.Collector.load_amd_calendar_events',return_value=[]),patch('backend.providers.bls_schedule_events',return_value=[]):collector.poll_economic_calendar()
  event=self.s.rows("SELECT * FROM events WHERE source='NVIDIA Investor Relations Event Calendar'")[0]
  expected=dt.datetime.combine(event_date,dt.time(14),ZoneInfo('America/Los_Angeles')).astimezone(UTC).isoformat()
  self.assertEqual((event['symbol'],event['kind'],event['occurs_at']),('NVDA','earnings',expected))
  self.assertEqual(self.s.rows("SELECT status FROM sources WHERE id='calendar:nvda'")[0]['status'],'ok')
 def test_issuer_calendar_refresh_updates_existing_event_and_avoids_duplicates(self):
  collector=Collector(self.s)
  event={'id':'issuer-calendar:NVDA:test','symbol':'NVDA','kind':'earnings','title':'Earnings webcast','url':'https://investor.nvidia.com/old','published_at':'2026-10-01T12:00:00+00:00','occurs_at':'2027-11-18T21:00:00+00:00','source':'NVIDIA Investor Relations Event Calendar','summary':'Initial schedule'}
  with patch('backend.providers.fetch',return_value=b''),patch('backend.providers.bea_schedule_events',return_value=[]),patch('backend.providers.fomc_schedule_events',return_value=[]),patch('backend.providers.bloom_energy_calendar_events',return_value=[]),patch('backend.providers.broadcom_calendar_events',return_value=[]),patch('backend.providers.nvidia_calendar_events',return_value=[event]),patch('backend.providers.Collector.load_amd_calendar_events',return_value=[]),patch('backend.providers.microsoft_earnings_calendar_events',return_value=[]),patch('backend.providers.palantir_calendar_events',return_value=[]),patch('backend.providers.bls_schedule_events',return_value=[]):
   collector.poll_economic_calendar()
   event.update(occurs_at='2027-11-18T22:00:00+00:00',url='https://investor.nvidia.com/new',summary='Updated schedule')
   collector.poll_economic_calendar()
  rows=self.s.rows("SELECT * FROM events WHERE id=?",(event['id'],))
  self.assertEqual(len(rows),1)
  self.assertEqual((rows[0]['occurs_at'],rows[0]['url'],rows[0]['summary']),(event['occurs_at'],event['url'],event['summary']))
 def test_microsoft_official_page_poller_saves_date_only_earnings_event(self):
  from zoneinfo import ZoneInfo
  future=dt.datetime.now(UTC).date()+dt.timedelta(days=30)
  page=f'<html><h2>Upcoming Microsoft FY27 Q1 Earnings</h2><p>{future.strftime("%B %d, %Y")}</p><button>GET NOTIFICATION</button></html>'.encode()
  collector=Collector(self.s)
  with patch('backend.providers.fetch',return_value=page),patch('backend.providers.bea_schedule_events',return_value=[]),patch('backend.providers.fomc_schedule_events',return_value=[]),patch('backend.providers.bloom_energy_calendar_events',return_value=[]),patch('backend.providers.broadcom_calendar_events',return_value=[]),patch('backend.providers.nvidia_calendar_events',return_value=[]),patch('backend.providers.Collector.load_amd_calendar_events',return_value=[]),patch('backend.providers.bls_schedule_events',return_value=[]):collector.poll_economic_calendar()
  event=self.s.rows("SELECT * FROM events WHERE source='Microsoft Investor Relations Calendar (date only)'")[0]
  self.assertEqual((event['symbol'],event['kind'],event['occurs_at']),('MSFT','earnings',dt.datetime.combine(future,dt.time(12),ZoneInfo('America/New_York')).astimezone(UTC).isoformat()))
  self.assertEqual(self.s.rows("SELECT status FROM sources WHERE id='calendar:msft'")[0]['status'],'ok')
 def test_amd_issuer_calendar_links_only_its_own_add_to_calendar_items(self):
  page=b'''<html><h2>Upcoming Events</h2><a href="/ical?id=9248">Add to Calendar</a><a href="https://other.example/ical?id=7">Add to Calendar</a><a href="/ical?id=not-a-number">Bad</a></html>'''
  self.assertEqual(amd_calendar_ics_links(page),['https://ir.amd.com/ical?id=9248'])
 def test_amd_issuer_ics_preserves_time_zone_and_date_only_events(self):
  body=b'''BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nUID:amd-q3-2026\r\nDTSTART;TZID=America/Los_Angeles:20261103T140000\r\nSUMMARY:AMD Fiscal Third Quarter 2026 Financial Results\r\nURL:https://ir.amd.com/news-events/ir-calendar/detail/20261103-amd-fiscal-third-quarter-2026-financial-results\r\nDESCRIPTION:Webcast\r\nEND:VEVENT\r\nBEGIN:VEVENT\r\nUID:amd-conference\r\nDTSTART;VALUE=DATE:20261201\r\nSUMMARY:UBS Global Technology and AI Conference\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n'''
  events=amd_ical_events(body,'https://ir.amd.com/ical?id=9248','America/New_York',dt.datetime(2026,10,20,12,tzinfo=UTC))
  self.assertEqual(len(events),2);earnings=events[0];conference=events[1]
  self.assertEqual((earnings['symbol'],earnings['kind'],earnings['occurs_at']),('AMD','earnings','2026-11-03T22:00:00+00:00'))
  self.assertEqual(earnings['url'],'https://ir.amd.com/news-events/ir-calendar/detail/20261103-amd-fiscal-third-quarter-2026-financial-results')
  self.assertEqual(conference['kind'],'company');self.assertEqual(conference['occurs_at'],'2026-12-01T05:00:00+00:00')
  self.assertTrue(conference['source'].endswith('(date only)'))
 def test_amd_calendar_collector_follows_only_the_published_issuer_calendar_link(self):
  page=b'''<h2>Upcoming Events</h2><a href="/ical?id=9248">Add to Calendar</a>'''
  record=b'''BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nUID:amd-q3\r\nDTSTART;TZID=America/Los_Angeles:20261103T140000\r\nSUMMARY:AMD Fiscal Third Quarter 2026 Financial Results\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n'''
  collector=Collector(self.s)
  with patch('backend.providers.fetch',side_effect=[page,record]) as mocked,patch('backend.providers.amd_ical_events',side_effect=lambda doc,url,tz:amd_ical_events(doc,url,tz,dt.datetime(2026,10,20,12,tzinfo=UTC))):
   events=collector.load_amd_calendar_events()
  self.assertEqual([call.args[0] for call in mocked.call_args_list],['https://ir.amd.com/news-events/ir-calendar','https://ir.amd.com/ical?id=9248'])
  self.assertEqual(len(events),1);self.assertEqual(events[0]['kind'],'earnings')
 def test_amd_event_calendar_poller_saves_confirmed_events_without_duplicates(self):
  collector=Collector(self.s);event={'id':'issuer-calendar:AMD:q3','symbol':'AMD','kind':'earnings','title':'AMD · Fiscal Third Quarter 2026 Financial Results','url':'https://ir.amd.com/news-events/ir-calendar/detail/20261103-amd-fiscal-third-quarter-2026-financial-results','published_at':now(),'occurs_at':'2026-11-03T22:00:00+00:00','source':'AMD Investor Relations Event Calendar','summary':'Official issuer event schedule.'}
  with patch.object(collector,'load_amd_calendar_events',return_value=[event]),patch('backend.providers.fetch',return_value=b'<rss><channel/></rss>'),patch('backend.providers.bea_schedule_events',return_value=[]),patch('backend.providers.fomc_schedule_events',return_value=[]),patch('backend.providers.bloom_energy_calendar_events',return_value=[]),patch('backend.providers.broadcom_calendar_events',return_value=[]),patch('backend.providers.bls_schedule_events',return_value=[]):collector.poll_economic_calendar()
  saved=self.s.rows("SELECT * FROM events WHERE source='AMD Investor Relations Event Calendar'")
  self.assertEqual(len(saved),1);self.assertEqual(saved[0]['occurs_at'],event['occurs_at'])
  self.assertEqual(self.s.rows("SELECT status FROM sources WHERE id='calendar:amd'")[0]['status'],'ok')
 def test_bloom_event_calendar_poll_skips_a_date_already_saved_by_the_user(self):
  from zoneinfo import ZoneInfo
  store=self.s;collector=Collector(store)
  future=dt.datetime.now(UTC).date()+dt.timedelta(days=30)
  event_time=dt.datetime.combine(future,dt.time(17),ZoneInfo('America/New_York')).astimezone(UTC).isoformat()
  store.ingest_event({'id':'manual-be-call','symbol':'BE','kind':'earnings','title':'BE Q3 2026 earnings conference call','url':'https://investor.example.com/confirmed','published_at':'2026-10-23T17:00:00+00:00','occurs_at':event_time,'source':'Manually confirmed','summary':'Confirmed event time.'},notify=False)
  body=f'<rss><channel><item><title>{future.strftime("%m/%d/%Y")} : Bloom Energy Q3 2026 Earnings Conference Call</title><link>https://investor.example.com/be-call</link><pubDate>Fri, 23 Oct 2026 17:51:48 GMT</pubDate><description>View the live Webcast</description></item></channel></rss>'.encode()
  macro={'id':'fixture:macro','symbol':'MACRO','kind':'macro','title':'Fixture','url':'https://example.com/macro','published_at':'2026-10-23T17:00:00+00:00','occurs_at':'2026-10-28T12:00:00+00:00','source':'Federal Reserve FOMC Calendar','summary':'Fixture'}
  with patch('backend.providers.fetch',return_value=body),patch('backend.providers.bea_schedule_events',return_value=[macro]),patch('backend.providers.fomc_schedule_events',return_value=[macro]),patch('backend.providers.Collector.load_amd_calendar_events',return_value=[]):collector.poll_economic_calendar()
  self.assertEqual(len(store.rows("SELECT * FROM events WHERE symbol='BE' AND kind='earnings' AND occurs_at IS NOT NULL")),1)
  source=store.rows("SELECT * FROM sources WHERE id='calendar:be'")[0]
  self.assertEqual(source['status'],'ok')
 def test_empty_bloom_event_feed_is_partial_and_preserves_future_dates(self):
  store=self.s;collector=Collector(store)
  future=dt.datetime.now(UTC)+dt.timedelta(days=30)
  store.ingest_event({'id':'saved-bloom-event','symbol':'BE','kind':'earnings','title':'Previously listed Bloom event','url':'https://investor.example.com/be-event','published_at':now(),'occurs_at':future.isoformat(),'source':'Bloom Energy Event Calendar','summary':'Prior official calendar entry.'},notify=False)
  with (patch('backend.providers.fetch',return_value=b'<rss><channel><title>Bloom Energy Events</title></channel></rss>'),
        patch('backend.providers.bea_schedule_events',return_value=[]),patch('backend.providers.fomc_schedule_events',return_value=[]),
        patch('backend.providers.broadcom_calendar_events',return_value=[]),patch('backend.providers.Collector.load_amd_calendar_events',return_value=[]),
        patch('backend.providers.nvidia_calendar_events',return_value=[]),patch('backend.providers.microsoft_earnings_calendar_events',return_value=[]),
        patch('backend.providers.palantir_calendar_events',return_value=[]),patch('backend.providers.nebius_calendar_events',return_value=[]),
        patch('backend.providers.meta_calendar_events',return_value=[]),patch('backend.providers.Collector.load_amazon_calendar_events',return_value=[]),
        patch('backend.providers.reddit_calendar_events',return_value=[]),patch('backend.providers.bls_schedule_events',return_value=[])):
   collector.poll_economic_calendar()
  source=store.rows("SELECT status,message,last_attempt,last_success FROM sources WHERE id='calendar:be'")[0]
  self.assertEqual(source['status'],'partial');self.assertIn('no dated upcoming event entries',source['message'])
  self.assertIn('does not establish that no company events are scheduled',source['message'])
  self.assertTrue(source['last_success']);self.assertEqual(source['last_attempt'],source['last_success'])
  self.assertEqual(len(store.rows("SELECT * FROM events WHERE id='saved-bloom-event'")),1)
 def test_treasury_yield_curve_parser_keeps_exact_values_and_day_over_day_basis_points(self):
  headers=['Date','3 Mo','6 Mo','1 Yr','2 Yr','5 Yr','10 Yr','30 Yr']
  def table(rows):
   return '<table><tr>'+''.join(f'<th>{h}</th>' for h in headers)+'</tr>'+''.join('<tr>'+''.join(f'<td>{v}</td>' for v in row)+'</tr>' for row in rows)+'</table>'
  current=table([['10/20/2026','4.26','4.36','4.51','4.79','4.94','5.12','5.42']])
  previous=table([['09/30/2026','4.27','4.34','4.50','4.77','4.91','5.15','5.48']])
  rows=treasury_yield_curve_rows(current)
  self.assertEqual(rows[0]['rates']['10-year'],5.12)
  source='https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_yield_curve&field_tdr_date_value_month=202610'
  item=treasury_yield_curve_evidence([(source,current),('https://home.treasury.gov/archive',previous)],dt.datetime(2026,10,20,18,tzinfo=UTC))
  self.assertEqual(item['id'],'treasury:yield-curve:2026-10-20')
  self.assertIn('10-year 5.12%',item['text']);self.assertIn('3-month -1.0 bp',item['text']);self.assertIn('30-year -6.0 bp',item['text'])
  self.assertEqual(item['symbol'],'');self.assertEqual(item['url'],source)
  task=market_evidence_task(item)
  self.assertIn('basis-point changes',task);self.assertIn('do not say rates caused any stock move',task)
  self.assertEqual(market_evidence_max_age(item),dt.timedelta(days=7))
 def test_treasury_yield_curve_parser_accepts_standard_doctype_but_rejects_entities(self):
  headers=['Date','3 Mo','6 Mo','1 Yr','2 Yr','5 Yr','10 Yr','30 Yr']
  row=['10/20/2026','4.26','4.36','4.51','4.79','4.94','5.12','5.42']
  table='<!DOCTYPE html><html><body><table><tr>'+''.join(f'<th>{h}</th>' for h in headers)+'</tr><tr>'+''.join(f'<td>{v}</td>' for v in row)+'</tr></table></body></html>'
  self.assertEqual(treasury_yield_curve_rows(table)[0]['rates']['10-year'],5.12)
  with self.assertRaisesRegex(ValueError,'entity declarations'):
   treasury_yield_curve_rows('<!ENTITY rate SYSTEM "file:///secret"><table></table>')
 def test_treasury_yield_curve_poll_saves_fresh_macro_evidence_and_health(self):
  Research(self.s);collector=Collector(self.s);moment=dt.datetime(2026,10,20,18,tzinfo=UTC)
  headers=['Date','3 Mo','6 Mo','1 Yr','2 Yr','5 Yr','10 Yr','30 Yr']
  def table(date,values):return '<table><tr>'+''.join(f'<th>{h}</th>' for h in headers)+'</tr><tr>'+''.join(f'<td>{v}</td>' for v in [date,*values])+'</tr></table>'
  current=table('10/20/2026',['4.26','4.36','4.51','4.79','4.94','5.12','5.42'])
  previous=table('09/30/2026',['4.27','4.34','4.50','4.77','4.91','5.15','5.48'])
  with patch('backend.providers.fetch',side_effect=[current,previous]) as fetch_mock:item=collector.poll_treasury_yields(moment)
  self.assertEqual(fetch_mock.call_count,2)
  saved=self.s.rows("SELECT kind,body FROM research_evidence WHERE id=?",(item['id'],))[0]
  self.assertEqual(saved['kind'],'macro');self.assertIn('10-year 5.12%',json.loads(saved['body'])['text'])
  status=self.s.rows("SELECT status,message FROM sources WHERE id='treasury-yields'")[0]
  self.assertEqual(status['status'],'ok');self.assertIn('2026-10-20',status['message'])
 def test_date_only_issuer_earnings_reminders_use_calendar_days_without_inventing_time(self):
  setup(self.s,*self.directories())
  self.s.save_rule({'id':'nvda-earnings-test','kind':'earnings','target_type':'symbol','target':'NVDA','enabled':True})
  self.s.ingest_event({'id':'earning-day-only','symbol':'NVDA','kind':'earnings','title':'NVDA earnings','url':'https://investor.example.com/nvda-results','published_at':'2026-10-20T12:00:00+00:00','occurs_at':'2026-10-28T16:00:00+00:00','source':'NVIDIA Investor Relations (date only)','summary':'Issuer announced the date.'},notify=False)
  self.s.update_settings({'reminder_hours':[168,24,1]})
  self.s.reminders(dt.datetime(2026,10,21,16,tzinfo=UTC))
  week_ahead=self.s.rows("SELECT * FROM alerts WHERE id='reminder:earning-day-only:date:168'")
  self.assertEqual(len(week_ahead),1);self.assertIn('7 calendar days before',week_ahead[0]['body'])
  self.s.reminders(dt.datetime(2026,10,27,16,tzinfo=UTC))
  ahead=self.s.rows("SELECT * FROM alerts WHERE id='reminder:earning-day-only:date:24'")
  self.assertEqual(len(ahead),1);self.assertIn('1 calendar day before',ahead[0]['body']);self.assertIn('does not specify an event time',ahead[0]['body'])
  self.s.reminders(dt.datetime(2026,10,28,15,30,tzinfo=UTC))
  rows=self.s.rows("SELECT * FROM alerts WHERE id='reminder:earning-day-only:date'")
  self.assertEqual(len(rows),1);self.assertIn('does not specify an event time',rows[0]['body'])
 def test_date_only_event_honors_no_reminders_and_does_not_use_one_hour_as_a_time(self):
  setup(self.s,*self.directories())
  self.s.save_rule({'id':'nvda-earnings-test','kind':'earnings','target_type':'symbol','target':'NVDA','enabled':True})
  self.s.ingest_event({'id':'earning-day-only','symbol':'NVDA','kind':'earnings','title':'NVDA earnings','url':'https://investor.example.com/nvda-results','published_at':'2026-10-20T12:00:00+00:00','occurs_at':'2026-10-28T16:00:00+00:00','source':'NVIDIA Investor Relations (date only)','summary':'Issuer announced the date.'},notify=False)
  self.s.update_settings({'reminder_hours':[1]})
  self.s.reminders(dt.datetime(2026,10,27,16,tzinfo=UTC))
  self.assertFalse(self.s.rows('SELECT * FROM alerts'))
  self.s.update_settings({'reminder_hours':[]})
  self.s.reminders(dt.datetime(2026,10,28,15,30,tzinfo=UTC))
  self.assertFalse(self.s.rows('SELECT * FROM alerts'))
 def test_issuer_feed_poll_creates_a_calendar_earnings_event(self):
  self.configure();collector=Collector(self.s)
  feed={'id':'nvda-ir','symbol':'NVDA','url':'https://investor.example.com/rss.xml','label':'NVIDIA Investor Relations'}
  body=b'''<rss><channel><item><title>NVIDIA to Announce Third Quarter 2026 Financial Results on October 28, 2026</title><link>https://investor.example.com/nvda-results</link><pubDate>Tue, 20 Oct 2026 12:00:00 GMT</pubDate><description>NVIDIA will host a conference call at 2:00 p.m. PT to discuss results.</description></item></channel></rss>'''
  with patch('backend.providers.fetch',return_value=body):collector.poll_feed(feed)
  raw=self.s.rows("SELECT * FROM events WHERE id LIKE 'feed:%' AND symbol='NVDA'")
  scheduled=self.s.rows("SELECT * FROM events WHERE kind='earnings' AND symbol='NVDA'")
  self.assertEqual(len(raw),1);self.assertEqual(len(scheduled),1)
  self.assertEqual(scheduled[0]['url'],'https://investor.example.com/nvda-results')
  self.assertEqual(dt.datetime.fromisoformat(scheduled[0]['occurs_at']).astimezone(__import__('zoneinfo').ZoneInfo('America/Los_Angeles')).hour,14)
 def test_issuer_feed_poll_adds_scheduled_non_earnings_event_to_calendar(self):
  self.configure();collector=Collector(self.s)
  feed={'id':'nvda-ir','symbol':'NVDA','url':'https://investor.example.com/rss.xml','label':'NVIDIA Investor Relations'}
  body=b'''<rss><channel><item><title>NVIDIA Investor Day scheduled for October 28, 2026</title><link>https://investor.example.com/investor-day</link><pubDate>Tue, 20 Oct 2026 12:00:00 GMT</pubDate><description>The company will host its investor day at 2:00 p.m. PT.</description></item></channel></rss>'''
  with patch('backend.providers.fetch',return_value=body):collector.poll_feed(feed)
  scheduled=self.s.rows("SELECT * FROM events WHERE kind='company' AND occurs_at IS NOT NULL AND symbol='NVDA'")
  self.assertEqual(len(scheduled),1);self.assertIn('Investor Day',scheduled[0]['title']);self.assertEqual(scheduled[0]['url'],'https://investor.example.com/investor-day')
 def test_official_macro_feed_is_seeded_once_and_keeps_a_user_pause(self):
  Research(self.s)
  self.assertEqual(seed_official_research_feeds(self.s),12)
  feed=self.s.rows("SELECT * FROM research_feeds WHERE label='Federal Reserve press releases'")[0]
  self.assertEqual(feed['url'],'https://www.federalreserve.gov/feeds/press_all.xml')
  nvidia=self.s.rows("SELECT kind,url,enabled FROM research_feeds WHERE label='Official topic · NVIDIA Developer Blog'")[0]
  self.assertEqual((nvidia['kind'],nvidia['url'],nvidia['enabled']),('news','https://developer.nvidia.com/blog/feed',1))
  canadian=self.s.rows("SELECT kind,url,enabled FROM research_feeds WHERE label='Natural Resources Canada news releases'")[0]
  self.assertEqual((canadian['kind'],canadian['enabled']),('news',1))
  self.assertIn('dept=naturalresourcescanada',canadian['url'])
  bis=self.s.rows("SELECT kind,url,enabled FROM research_feeds WHERE label='Federal Register · Industry and Security Bureau'")[0]
  self.assertEqual((bis['kind'],bis['enabled']),('news',1))
  self.assertIn('industry-and-security-bureau',bis['url'])
  self.assertEqual(seed_official_research_feeds(self.s),0)
  with self.s.db() as c:c.execute('UPDATE research_feeds SET enabled=0 WHERE id=?',(feed['id'],))
  self.assertEqual(seed_official_research_feeds(self.s),0)
  self.assertEqual(self.s.rows('SELECT enabled FROM research_feeds WHERE id=?',(feed['id'],))[0]['enabled'],0)
 def test_federal_register_feed_preserves_publication_day_precision(self):
  from backend.providers import feed_events
  feed='https://www.federalregister.gov/api/v1/documents.rss?conditions%5Bagencies%5D%5B%5D=industry-and-security-bureau'
  body=b'<rss><channel><item><title>Export rule</title><link>https://www.federalregister.gov/documents/2026/12/07/2026-24712/example</link><pubDate>Mon, 07 Dec 2026 05:00:00 GMT</pubDate></item></channel></rss>'
  item=feed_events(body,'MARKET','Federal Register',base_url=feed)[0]
  self.assertEqual(item['source_date_precision'],'day')
  other=feed_events(body,'MARKET','Other',base_url='https://example.com/feed')[0]
  self.assertNotIn('source_date_precision',other)
  Research(self.s)
  collector=Collector(self.s)
  with patch.object(collector,'feed_content',return_value=(body,{})),patch.object(collector,'save_feed_validators'):
   collector.poll_research_feed({'id':'bis-test','kind':'news','label':'Federal Register','url':feed})
  saved=json.loads(self.s.rows("SELECT body FROM research_evidence WHERE kind='news'")[0]['body'])
  self.assertEqual(saved['source_date_precision'],'day')
 def test_snapshot_counts_and_zero_assumed_positions(self):
  self.assertEqual(self.configure(),{'verified':81,'unresolved':3,'sold':2});self.assertEqual(len(self.s.instruments()),86);self.assertFalse(self.s.rows('SELECT * FROM positions'))
 def test_removed_research_feed_stays_removed_and_keeps_evidence_until_reconnected(self):
  research=Research(self.s);seed_official_research_feeds(self.s)
  feed=self.s.rows("SELECT * FROM research_feeds WHERE label='Federal Reserve press releases'")[0]
  with self.s.db() as c:c.execute('INSERT INTO research_evidence VALUES(?,?,?,?)',('saved-story','news',json.dumps({'id':'saved-story'}),now()))
  self.assertTrue(research.post('feed/delete',{'id':feed['id']}))
  Research(self.s);seed_official_research_feeds(self.s)
  self.assertFalse(self.s.rows('SELECT * FROM research_feeds WHERE url=?',(feed['url'],)))
  self.assertTrue(self.s.rows('SELECT * FROM research_evidence WHERE id=?',('saved-story',)))
  self.assertFalse(research.post('feed/delete',{'id':feed['id']}))
  research.post('feed',{'kind':feed['kind'],'label':feed['label'],'url':feed['url']})
  seed_official_research_feeds(self.s)
  self.assertEqual(len(self.s.rows('SELECT * FROM research_feeds WHERE url=? AND enabled=1',(feed['url'],))),1)
  self.assertFalse(self.s.rows('SELECT * FROM research_feed_suppressions WHERE url=?',(feed['url'],)))
 def test_setup_is_idempotent_and_preserves_user_rules(self):
  self.configure();self.s.save_rule({'id':'personal','kind':'price_above','target_type':'symbol','target':'NVDA','threshold':155,'enabled':True});before={r['id'] for r in self.s.rows('SELECT id FROM rules')};setup(self.s,*self.directories());self.assertEqual({r['id'] for r in self.s.rows('SELECT id FROM rules')},before);self.assertIn('personal',before)
 def test_setup_preserves_manual_position(self):
  self.configure();self.s.save_position({'symbol':'NVDA','quantity':4,'avg_cost':120});self.configure();p=self.s.snapshot()['portfolio'];self.assertEqual(p['positions'],1);self.assertIsNone(p['value'])
 def test_official_issuer_feed_seeding_is_verified_and_preserves_user_settings(self):
  self.configure();self.assertEqual(seed_official_feeds(self.s),14);self.assertEqual(seed_official_feeds(self.s),0)
  feeds=self.s.rows('SELECT symbol,label,url,enabled FROM feeds ORDER BY symbol');self.assertEqual({f['symbol'] for f in feeds},{'AMD','AVGO','AXON','GGLL','INTC','LITE','META','MRVL','MSFT','NVDA','NOW','ORCL','SMCI'});self.assertEqual(sum(f['symbol']=='META' for f in feeds),2)
  nvidia=next(f for f in feeds if f['symbol']=='NVDA');self.assertEqual(nvidia['url'],'https://nvidianews.nvidia.com/cats/press_release.xml');self.assertEqual(nvidia['enabled'],1)
  broadcom=next(f for f in feeds if f['symbol']=='AVGO');self.assertEqual(broadcom['url'],'https://investors.broadcom.com/rss/news-releases.xml');self.assertEqual(broadcom['enabled'],1)
  servicenow=next(f for f in feeds if f['symbol']=='NOW');self.assertEqual(servicenow['url'],'https://newsroom.servicenow.com/rss/pressrelease.aspx');self.assertEqual(servicenow['enabled'],1)
  with self.s.db() as c:c.execute('UPDATE feeds SET enabled=0 WHERE id=?',(self.s.rows('SELECT id FROM feeds WHERE symbol=?',('AMD',))[0]['id'],))
  self.assertEqual(seed_official_feeds(self.s),0);self.assertEqual(self.s.rows('SELECT enabled FROM feeds WHERE id=?',(self.s.rows('SELECT id FROM feeds WHERE symbol=?',('AMD',))[0]['id'],))[0]['enabled'],0)
 def test_official_feed_refresh_migrates_old_url_without_reenabling_it(self):
  import hashlib
  self.configure();symbol='MSFT';old='https://news.microsoft.com/feed/';id=hashlib.sha256((symbol+old).encode()).hexdigest()[:20]
  with self.s.db() as c:c.execute('INSERT INTO feeds VALUES(?,?,?,?,?)',(id,symbol,old,'Microsoft Official Newsroom',0))
  self.assertEqual(seed_official_feeds(self.s),14);feed=self.s.rows('SELECT * FROM feeds WHERE symbol=?',(symbol,))[0]
  self.assertEqual(feed['url'],'https://blogs.microsoft.com/feed/');self.assertEqual(feed['enabled'],0);self.assertEqual(seed_official_feeds(self.s),0)
 def test_official_feed_seeding_does_not_duplicate_a_custom_ticker_feed(self):
  self.configure();custom_url='https://example.com/nvda.xml';custom_id=__import__('hashlib').sha256(('NVDA'+custom_url).encode()).hexdigest()[:20]
  with self.s.db() as c:c.execute('INSERT INTO feeds VALUES(?,?,?,?,?)',(custom_id,'NVDA',custom_url,'My NVIDIA source',1))
  self.assertEqual(seed_official_feeds(self.s),13)
  feeds=self.s.rows("SELECT * FROM feeds WHERE symbol='NVDA'")
  self.assertEqual(len(feeds),1);self.assertEqual(feeds[0]['label'],'My NVIDIA source');self.assertEqual(feeds[0]['url'],'https://example.com/nvda.xml')
 def test_underlying_editorial_feed_is_labeled_and_does_not_alert_every_post(self):
  self.configure();collector=Collector(self.s);feed={'id':'google-ai','symbol':'GGLL','url':'https://blog.google/innovation-and-ai/technology/ai/rss/','label':'Google AI Blog · Alphabet underlying'}
  body=f'<rss><channel><item><title>Alphabet shares Gemini update</title><link>https://blog.google/innovation-and-ai/update</link><pubDate>{email.utils.format_datetime(dt.datetime.now(UTC))}</pubDate><description>Google describes a new model update.</description></item></channel></rss>'.encode()
  with patch('backend.providers.fetch',return_value=body):collector.poll_feed(feed)
  event=self.s.rows("SELECT * FROM events WHERE id LIKE 'feed:%'")[0]
  self.assertEqual(event['kind'],'news');self.assertEqual(event['symbol'],'GGLL');self.assertIn('GOOGL',event['summary']);self.assertFalse(self.s.rows('SELECT * FROM alerts'))
 def test_overlaps_are_preserved(self):
  self.configure();self.assertIn('Nuclear focus',self.s.instrument('CEG')['groups']);self.assertIn('Expanded AI',self.s.instrument('CEG')['groups']);self.assertEqual(len([i for i in self.s.instruments() if i['symbol']=='CEG']),1)
 def test_resolved_identity_is_not_ownership_confirmation(self):
  self.configure();i=self.s.instrument('NOWL');self.assertTrue(i['verified']);self.assertEqual(i['tracking']['underlying'],'NOW');self.assertFalse(i['tracking']['current_ownership_confirmed']);self.assertIn('not evidence of execution',' '.join(i['tracking']['notes']))
 def test_corrected_instrument_types(self):
  self.configure();self.assertEqual(self.s.instrument('BNKU')['tracking']['kind'],'etn');self.assertFalse(self.s.instrument('BNKU')['tracking']['sec_eligible']);self.assertEqual(self.s.instrument('VCX')['tracking']['kind'],'closed_end_fund');self.assertIn('https://fundrise.com/investor-update/1385/view',self.s.instrument('VCX')['tracking']['identity_sources'])
 def test_fund_does_not_claim_trust_level_company_filings(self):
  self.configure();self.assertIsNone(self.s.instrument('MULL')['cik']);self.assertFalse(self.s.instrument('MULL')['tracking']['sec_eligible'])
 def test_sold_names_never_match_rules(self):
  self.configure();self.assertFalse(self.s.rule_matches('INTW','daily_move',25));self.assertFalse(self.s.rule_matches('FBL','filing'))
 def test_underlying_news_uses_correct_ticker(self):
  self.configure();collector=Collector(self.s);collector.key='fixture'
  # Make MU the only pending query, with MULL sharing it.
  for i in self.s.instruments():
   if i['symbol'] not in ['MU','MULL']:self.s.source('news:'+i['symbol'],i['symbol'],'ok','checked',True)
  response={'results':[{'tickers':['MU'],'title':'Micron earnings','article_url':'https://example.com/earnings','published_utc':'2026-01-01T12:00:00Z','publisher':{'name':'Source'},'description':'Micron source excerpt'}]}
  with patch('backend.providers.get_json',return_value=response) as fetch:collector.news_one()
  self.assertIn('ticker=MU&',fetch.call_args.args[0]);events=self.s.rows("SELECT * FROM events WHERE kind='news'");self.assertEqual({e['symbol'] for e in events},{'MU','MULL'});self.assertIn('not a fund-specific',next(e for e in events if e['symbol']=='MULL')['summary']);self.assertFalse(self.s.rows('SELECT * FROM alerts'))
 def test_material_news_filter_includes_releases_without_alerting_on_routine_updates(self):
  self.assertTrue(material_news_title('NVIDIA launches a new inference accelerator'))
  self.assertTrue(material_news_title('Company announces commercial availability of its platform'))
  self.assertTrue(material_news_title('Data center opens with expanded production capacity'))
  self.assertTrue(material_news_title('Company awarded a multi-year customer contract'))
  self.assertTrue(material_news_title('Company reports quarterly earnings'))
  for headline in ['Company discloses material weakness in internal controls','Company confirms customer data breach','Company recalls affected product after safety review','Company announces positive Phase 3 trial results','Company agrees to $400 million antitrust settlement','Company authorizes $2 billion share repurchase','Company begins strategic review of business unit','Company announces facility closure and workforce reduction']:
   with self.subTest(headline=headline):self.assertTrue(material_news_title(headline))
  self.assertFalse(material_news_title('Company announces quarterly webcast date'))
  self.assertFalse(material_news_title('Five things investors watched in markets today'))
  self.assertFalse(material_news_title('Company posts weekly blog and community roundup'))
  self.assertFalse(material_news_title('Company publishes quarterly shareholder newsletter'))
 def test_notifiable_form_filter(self):
  self.configure();self.assertTrue(filing_notifiable('4',self.s.instrument('NVDA')));self.assertFalse(filing_notifiable('4',self.s.instrument('AMD')));self.assertFalse(filing_notifiable('S-8',self.s.instrument('NVDA')));self.assertTrue(filing_notifiable('8-K',self.s.instrument('AMD')))
 def test_form4_structured_summary_preserves_transaction_type_and_owner_context(self):
  xml=b'''<ownershipDocument xmlns="http://www.sec.gov/edgar/ownership"><periodOfReport>2026-10-19</periodOfReport><reportingOwner><reportingOwnerId><rptOwnerName>Alex Example</rptOwnerName></reportingOwnerId><reportingOwnerRelationship><isDirector>1</isDirector><isOfficer>1</isOfficer><officerTitle>Chief Example Officer</officerTitle></reportingOwnerRelationship></reportingOwner><nonDerivativeTable><nonDerivativeTransaction><securityTitle><value>Common Stock</value></securityTitle><transactionDate><value>2026-10-19</value></transactionDate><transactionCoding><transactionCode>P</transactionCode></transactionCoding><transactionAmounts><transactionShares><value>100</value></transactionShares><transactionPricePerShare><value>120.50</value></transactionPricePerShare><transactionAcquiredDisposedCode><value>A</value></transactionAcquiredDisposedCode></transactionAmounts><postTransactionAmounts><sharesOwnedFollowingTransaction><value>500</value></sharesOwnedFollowingTransaction></postTransactionAmounts><ownershipNature><directOrIndirectOwnership><value>D</value></directOrIndirectOwnership></ownershipNature></nonDerivativeTransaction></nonDerivativeTable></ownershipDocument>'''
  result=parse_form4_xml(xml);summary=format_form4_summary(result)
  self.assertEqual(result['transactions'][0]['code'],'P');self.assertEqual(result['transactions'][0]['shares_following'],'500')
  self.assertIn('Alex Example (director, officer, Chief Example Officer)',summary);self.assertIn('reported as acquired: 100 shares',summary);self.assertIn('code P — Open-market or private purchase',summary)
  self.assertIn('not current holdings, insider intent',summary)
 def test_form4_parser_rejects_xml_entity_declarations(self):
  with self.assertRaisesRegex(ValueError,'declarations are not supported'):
   parse_form4_xml(b'<!DOCTYPE ownershipDocument [<!ENTITY x "unsafe">]><ownershipDocument/>')
 def test_abs_five_percent_moves_deduplicate_per_day(self):
  self.configure();self.s.put_bars('NVDA',[{'date':'2026-10-15','close':100,'volume':100},{'date':'2026-10-16','close':94,'volume':100}]);self.s.technical_alerts('NVDA');self.s.technical_alerts('NVDA');alerts=self.s.rows("SELECT * FROM alerts WHERE kind='daily_move'");self.assertEqual(len(alerts),1);self.assertIn('-6.00%',alerts[0]['title'])
 def test_52_week_rule_requires_sufficient_history_and_strict_extreme(self):
  self.configure();bars=[{'date':(dt.date(2025,1,1)+dt.timedelta(days=n)).isoformat(),'close':100,'high':102,'low':98,'volume':100} for n in range(251)]
  self.s.put_bars('NVDA',bars);self.s.technical_alerts('NVDA');self.assertFalse(self.s.rows("SELECT * FROM alerts WHERE kind IN ('high52','low52')"))
  bars.append({'date':'2026-10-16','close':110,'high':111,'low':100,'volume':100});self.s.put_bars('NVDA',bars);self.s.technical_alerts('NVDA');self.assertEqual(len(self.s.rows("SELECT * FROM alerts WHERE kind='high52'")),1)
 def test_52_week_average_cross_alert(self):
  self.configure();self.s.save_rule({'id':'sma252','kind':'sma252_cross','target_type':'symbol','target':'NVDA','enabled':True})
  bars=[{'date':(dt.date(2025,1,1)+dt.timedelta(days=n)).isoformat(),'close':101,'high':102,'low':100,'volume':100} for n in range(252)]
  bars.append({'date':'2026-10-17','close':99,'high':101,'low':98,'volume':100})
  self.s.put_bars('NVDA',bars);self.s.technical_alerts('NVDA');self.s.technical_alerts('NVDA')
  alerts=self.s.rows("SELECT * FROM alerts WHERE kind='sma252_cross'");self.assertEqual(len(alerts),1);self.assertIn('below',alerts[0]['title']);self.assertIn('252-session average',alerts[0]['body'])
 def test_macd_signal_crosses_alert_once_in_each_direction(self):
  self.configure()
  self.s.save_rule({'id':'macd-up','kind':'macd_bullish_cross','target_type':'symbol','target':'NVDA','enabled':True})
  self.s.save_rule({'id':'macd-down','kind':'macd_bearish_cross','target_type':'symbol','target':'NVDA','enabled':True})
  bars=[{'date':'2026-10-15','close':100,'volume':100},{'date':'2026-10-16','close':101,'volume':100}]
  self.s.put_bars('NVDA',bars);base=calculate(bars)
  for kind,old_line,new_line in [('macd_bearish_cross',0.6,0.4),('macd_bullish_cross',0.4,0.6)]:
   prior=dict(base,macd=old_line,macd_signal=0.5);current=dict(base,macd=new_line,macd_signal=0.5)
   with patch('backend.store.calculate',side_effect=[current,prior]):self.s.technical_alerts('NVDA')
   with patch('backend.store.calculate',side_effect=[current,prior]):self.s.technical_alerts('NVDA')
  bearish=self.s.rows("SELECT * FROM alerts WHERE kind='macd_bearish_cross'")
  self.assertEqual(len(bearish),1);self.assertIn('9-period signal',bearish[0]['body'])
  bullish=self.s.rows("SELECT * FROM alerts WHERE kind='macd_bullish_cross'")
  self.assertEqual(len(bullish),1);self.assertIn('Technical context only',bullish[0]['body'])
 def test_macd_cross_rules_are_valid_without_thresholds(self):
  for kind in ['macd_bullish_cross','macd_bearish_cross']:
   self.assertTrue(self.s.save_rule({'kind':kind,'target_type':'all','enabled':True}))
 def test_rsi_above_is_validated(self):
  with self.assertRaises(ValueError):self.s.save_rule(dict(kind='rsi_above',threshold=101,target_type='all'))
 def test_core_sec_report_works_without_share_quantities(self):
  self.configure();r=Research(self.s)
  for symbol in ['NVDA','AMD']:self.s.ingest_event({'id':symbol+'-4','symbol':symbol,'kind':'filing','title':symbol+' filed 4','summary':'Original filing metadata','source':'SEC EDGAR','url':'https://www.sec.gov/Archives/edgar/data/1/2/test.xml','published_at':now()},notify=False)
  id=r.make_report('sec');body=json.loads(self.s.rows('SELECT body FROM report_runs WHERE id=?',(id,))[0]['body']);self.assertEqual({x['symbol'] for x in body['evidence']},{'NVDA'});self.assertEqual(body['held_symbols'],[])
 def test_private_key_storage_permissions(self):
  if os.name=='nt':self.skipTest('POSIX permission bits are not represented by Windows file modes')
  save_market_key(self.temp.name,'fixture-key-not-a-real-provider-key');self.assertEqual(load(self.temp.name)['massive_api_key'],'fixture-key-not-a-real-provider-key');self.assertEqual((Path(self.temp.name)/'provider-credentials.json').stat().st_mode&0o777,0o600)
 def test_windows_provider_credentials_are_dpapi_protected(self):
  if os.name!='nt':self.skipTest('Windows DPAPI is unavailable')
  key='fixturekey123';secret='fixture_secret_key_123456789'
  with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]) as directory:
   save_alpaca_keys(directory,key,secret);path=Path(directory)/'provider-credentials.json';raw=path.read_bytes()
   self.assertTrue(raw.startswith(b'FOLIO-DPAPI1\n'));self.assertNotIn(key.encode(),raw);self.assertNotIn(secret.encode(),raw)
   self.assertEqual(load(directory)['alpaca_secret_key'],secret)
 def test_market_key_rejects_invalid_input(self):
  for value in ['short','key with whitespace01234',True]:
   with self.assertRaises(ValueError):save_market_key(self.temp.name,value)
 def test_document_parser_ignores_scripts(self):
  with patch('backend.documents.fetch',return_value=b'<html><script>evil()</script><p>Revenue was 100 million in the reported quarter.</p></html>'):
   text=sec_text('https://www.sec.gov/Archives/edgar/data/1/2/report.htm','Contact example@example.com');self.assertIn('Revenue was 100 million',text);self.assertNotIn('evil',text)
 def test_document_parser_rejects_non_sec_fetch(self):
  with self.assertRaises(ValueError):sec_text('https://example.com/report','Contact example@example.com')
 def test_sec_analysis_has_explicit_excerpt_scope(self):
  r=Research(self.s);r.save_config({'enabled':True,'model':'fixture'});self.s.update_settings({'sec_user_agent':'Test test@example.com'})
  self.s.ingest_event({'id':'filing-doc','symbol':'NVDA','kind':'filing','title':'NVDA filed 8-K','summary':'metadata','source':'SEC EDGAR','url':'https://www.sec.gov/Archives/edgar/data/1/2/report.htm','published_at':now()},notify=False)
  job=r.post('filing/analyze',{'id':'filing-doc'})
  result={'facts':[],'reasoning':[],'uncertainties':['Excerpt only.']}
  with patch('backend.documents.sec_text',return_value=('Revenue reported in the source, with management discussing business changes and uncertainties in several narrative sentences. This paragraph is supplied for a partial filing review.\n\n')*200),patch('backend.research.engine.ai.model_names',return_value=['fixture']),patch('backend.research.ai.analyze',return_value=result) as model:r.process_one()
  self.assertLessEqual(len(model.call_args.args[1][0]['text']),8000);saved=json.loads(self.s.rows('SELECT result FROM research_jobs WHERE id=?',(job,))[0]['result']);self.assertIn('Not a complete filing',saved['scope_note']);self.assertIn('bounded excerpts from 1 of 1 supplied sources',saved['scope_note'])
 def test_filing_excerpt_prefers_narrative_and_excludes_table_rows(self):
  from backend.documents import filing_excerpt
  paragraph='Management stated that demand increased compared with the prior year, while export restrictions and supply availability remain uncertain. This narrative does not establish any future outcome.'
  text='Item 2.\nManagement’s Discussion\n25\n\nNet income 123 456 789\n\nItem 2. Management’s Discussion and Analysis\n\n'+paragraph+'\n\nTotal assets 100 200\n\n'
  excerpt=filing_excerpt(text);self.assertIn(paragraph,excerpt);self.assertNotIn('123',excerpt);self.assertNotIn('Total assets',excerpt)
 def test_hidden_inline_xbrl_does_not_consume_excerpt(self):
  html=b'<html><div style="display: none"><ix:header><ix:hidden>Hidden XBRL duplicate 999</ix:hidden></ix:header></div><p>Visible quarterly revenue was 100 million in this source.</p></html>'
  with patch('backend.documents.fetch',return_value=html):
   text=sec_text('https://www.sec.gov/Archives/edgar/data/1/2/report.htm','Contact example@example.com');self.assertIn('Visible quarterly revenue',text);self.assertNotIn('999',text)
 def test_citation_normalizes_whitespace_but_not_numbers(self):
  from backend.research.ai import validate
  e=[{'id':'x','text':'Revenue\n was 100 million.'}];good={'facts':[{'quote':'Revenue was 100 million.','source_id':'x'}],'reasoning':[],'uncertainties':[]};self.assertEqual(validate(good,e),good)
  good['facts'][0]['quote']='Revenue was 200 million.'
  with self.assertRaises(ValueError):validate(good,e)
 def test_one_bounded_model_repair(self):
  from backend.research.ai import analyze
  e=[{'id':'x','text':'Revenue was 100 million.'}]
  bad={'facts':[{'quote':'Revenue was 200 million.','source_id':'x'}],'reasoning':[],'uncertainties':[]};good={'facts':[{'quote':'Revenue was 100 million.','source_id':'x'}],'reasoning':[],'uncertainties':[]}
  responses=[{'choices':[{'message':{'content':json.dumps(x)}}]} for x in [bad,good]]
  with patch.dict(os.environ,{'FOLIO_LOCAL_ENGINE':'llamacpp'}),patch('backend.research.ai.model_names',return_value=['fixture']),patch('backend.research.ai.call',side_effect=responses) as model:
   result=analyze('fixture',e);self.assertEqual(model.call_count,2);self.assertEqual(result,good)
 def test_partial_review_drops_unverified_trade_advice_and_discloses_omission(self):
  from backend.research.ai import analyze,PARTIAL_REVIEW_NOTICE
  e=[{'id':'x','text':'The company announced a new facility.'}]
  bad={'facts':[{'quote':'The company announced a new facility.','source_id':'x'}],
       'reasoning':[{'text':'You should buy the stock.','source_ids':['x']}],'uncertainties':[]}
  responses=[{'choices':[{'message':{'content':json.dumps(bad)}}]} for _ in range(2)]
  with patch.dict(os.environ,{'FOLIO_LOCAL_ENGINE':'llamacpp'}),patch('backend.research.ai.model_names',return_value=['fixture']),patch('backend.research.ai.call',side_effect=responses) as model:
   result=analyze('fixture',e,allow_partial=True)
  self.assertEqual(model.call_count,2)
  self.assertEqual(result['facts'],bad['facts']);self.assertEqual(result['reasoning'],[])
  self.assertIn(PARTIAL_REVIEW_NOTICE,result['uncertainties'])
  self.assertNotIn('buy',json.dumps(result).lower())
