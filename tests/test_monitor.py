import datetime as dt
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
import urllib.error
import urllib.request
from zoneinfo import ZoneInfo
from http.server import ThreadingHTTPServer
from backend.indicators import calculate, calculate_intraday, position, rsi
from backend.providers import BLS_CALENDAR_URL, Collector, FORM4_LEGACY_FAILURE_MESSAGE, bea_schedule_events, bls_schedule_events, fomc_schedule_events, feed_events, public_url, resolve_public
from backend.server import App, Handler, FolioHTTPServer, main
from backend.publisher_reader import ARTICLE_TEXT_VERSION
from backend.store import Store, in_quiet, UTC, now
from backend.push import PushService

class ServerLifecycleCase(unittest.TestCase):
    def test_client_disconnect_does_not_attempt_another_response(self):
        handler=Handler.__new__(Handler)
        handler.send_response=Mock();handler.headers_common=Mock();handler.send_header=Mock()
        handler.end_headers=Mock(side_effect=ConnectionAbortedError('client closed'))
        handler.wfile=Mock();handler.close_connection=False
        handler.send(200,{'ok':True})
        self.assertTrue(handler.close_connection)
        handler.wfile.write.assert_not_called()
    def test_only_one_folio_server_can_bind_the_same_port(self):
        server=FolioHTTPServer(('127.0.0.1',0),Handler)
        try:
            with self.assertRaises(OSError):FolioHTTPServer(server.server_address,Handler)
        finally:server.server_close()
    def test_bind_failure_does_not_start_database_or_workers(self):
        with patch('sys.argv',['folio']),patch('backend.server.FolioHTTPServer',side_effect=OSError('already in use')),patch('backend.server.App') as app:
            with self.assertRaises(OSError):main()
            app.assert_not_called()

class StoreCase(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'test.sqlite3';self.s=Store(self.path)
        self.confirm('NVDA')
    def tearDown(self):self.tmp.cleanup()
    def confirm(self,symbol):
        i=self.s.instrument(symbol);i['verified']=True;i['status']='watching';self.s.save_instrument(i)
    def event(self,id='one'):
        return {'id':id,'symbol':'NVDA','kind':'filing','title':'NVDA filed 8-K','url':'https://www.sec.gov/Archives/example.htm','published_at':now(),'occurs_at':None,'source':'SEC EDGAR','summary':'Original filing'}
    def test_bls_icalendar_parses_timed_and_date_only_releases(self):
        body=b'''BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\nUID:cpi-2026\r\nDTSTART;TZID=America/New_York:20261106T083000\r\nSUMMARY:Employment Situation\r\nURL:https://www.bls.gov/news.release/empsit.htm\r\nDESCRIPTION:Monthly employment release\\, official \r\n details continued\r\nEND:VEVENT\r\nBEGIN:VEVENT\r\nUID:survey-day\r\nDTSTART;VALUE=DATE:20261020\r\nSUMMARY:Special release day\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n'''
        events=bls_schedule_events(body,moment=dt.datetime(2026,10,19,12,tzinfo=UTC))
        self.assertEqual(len(events),2)
        timed=next(e for e in events if e['title']=='Employment Situation')
        self.assertEqual(timed['occurs_at'],'2026-11-06T13:30:00+00:00')
        self.assertEqual(timed['url'],'https://www.bls.gov/news.release/empsit.htm')
        self.assertIn('official details continued',timed['summary'])
        date_only=next(e for e in events if e['title']=='Special release day')
        self.assertTrue(date_only['source'].endswith('(date only)'))
        self.assertEqual(date_only['occurs_at'],'2026-10-20T04:00:00+00:00')
        self.s.ingest_event(date_only,notify=False)
        self.s.reminders(dt.datetime(2026,10,20,12,tzinfo=UTC))
        alert=self.s.rows("SELECT body FROM alerts WHERE event_id=?",(date_only['id'],))[0]
        self.assertIn('Scheduled release date is today',alert['body'])
    def test_bls_release_date_reminder_fires_from_official_calendar(self):
        body=b'''BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\nUID:employment-situation\r\nDTSTART;TZID=America/New_York:20261020T083000\r\nSUMMARY:Employment Situation\r\nURL:https://www.bls.gov/news.release/empsit.htm\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n'''
        with (
            patch('backend.providers.fetch',side_effect=lambda url: body if url.endswith('/bls.ics') else b'<rss/>'),
            patch('backend.providers.bls_schedule_events',side_effect=lambda doc: bls_schedule_events(doc,moment=dt.datetime(2026,10,19,12,tzinfo=UTC))),
            patch('backend.providers.bea_schedule_events',return_value=[]),
            patch('backend.providers.fomc_schedule_events',return_value=[]),
            patch('backend.providers.bloom_energy_calendar_events',return_value=[]),
            patch('backend.providers.Collector.load_amd_calendar_events',return_value=[]),
        ):
            Collector(self.s).poll_economic_calendar()
        saved=self.s.rows("SELECT * FROM events WHERE source='BLS Economic Release Calendar'")
        self.assertEqual(len(saved),1);self.assertEqual(saved[0]['kind'],'macro')
        status=self.s.rows("SELECT status FROM sources WHERE id='calendar:bls'")[0]
        self.assertEqual(status['status'],'ok')
        self.s.reminders(dt.datetime(2026,10,20,12,tzinfo=UTC))
        alerts=self.s.rows("SELECT * FROM alerts WHERE title='Employment Situation'")
        self.assertEqual(len(alerts),1);self.assertIn('within',alerts[0]['body'].lower())
    def test_bls_http_403_is_reported_as_a_specific_calendar_gap(self):
        error=urllib.error.HTTPError('https://www.bls.gov/schedule/news_release/bls.ics',403,'Forbidden',None,None)
        Collector(self.s).error('calendar:bls','BLS economic release calendar',error)
        status=self.s.rows("SELECT status,message FROM sources WHERE id='calendar:bls'")[0]
        self.assertEqual(status['status'],'paused')
        self.assertIn('HTTP 403',status['message'])
        self.assertIn('BLS release dates are not available',status['message'])
    def test_paused_calendar_waits_until_an_explicit_refresh(self):
        c=Collector(self.s);c.error('calendar:bls','BLS economic release calendar',urllib.error.HTTPError(BLS_CALENDAR_URL,403,'Forbidden',None,None))
        with patch('backend.providers.fetch',return_value=b'') as fetcher,patch('backend.providers.bls_schedule_events',return_value=[]),patch('backend.providers.bea_schedule_events',return_value=[]),patch('backend.providers.fomc_schedule_events',return_value=[]),patch('backend.providers.bloom_energy_calendar_events',return_value=[]),patch('backend.providers.Collector.load_amd_calendar_events',return_value=[]):
            c.poll_economic_calendar()
            self.assertNotIn(BLS_CALENDAR_URL,[call.args[0] for call in fetcher.call_args_list])
            self.assertTrue(c.request_refresh())
            c.poll_economic_calendar()
            self.assertIn(BLS_CALENDAR_URL,[call.args[0] for call in fetcher.call_args_list])
    def test_bea_schedule_parses_eastern_releases_and_ignores_old_items(self):
        body=b'''<table><th>Year 2026</th><tr><td><div class="release-date">October 20</div><small>8:30 AM</small></td><td class="release-title">Employment Cost Index</td></tr><tr><td><div class="release-date">January 1</div><small>8:30 AM</small></td><td class="release-title">Old release</td></tr></table>'''
        fixed=dt.datetime(2026,10,19,12,tzinfo=UTC);events=bea_schedule_events(body,moment=fixed)
        self.assertEqual(len(events),1);self.assertEqual(events[0]['symbol'],'MACRO');self.assertEqual(events[0]['kind'],'macro')
        self.assertEqual(events[0]['occurs_at'],'2026-10-20T12:30:00+00:00')
        self.assertIn('not a market forecast',events[0]['summary'])
    def test_bea_calendar_poll_saves_releases_without_company_alerts(self):
        current=b'''<table><th>Year 2026</th><tr><td><div class="release-date">October 20</div><small>8:30 AM</small></td><td class="release-title">Employment Cost Index</td></tr></table>'''
        next_year=b'''<table><th>Year 2027</th><tr><td><div class="release-date">January 7</div><small>8:30 AM</small></td><td class="release-title">International Trade</td></tr></table>'''
        fomc=b'''<a id="2026">2026 FOMC Meetings</a><div class="row fomc-meeting"><div class="fomc-meeting__month">October</div><div class="fomc-meeting__date">27-28</div></div>'''
        fixed=dt.datetime(2026,10,19,12,tzinfo=UTC)
        def fake_fetch(url):
            if url.endswith('/schedule/next-year'):return next_year
            if url.endswith('/news/schedule/'):return current
            if 'fomccalendars' in url:return fomc
            return b'<rss/>'
        with (patch('backend.providers.fetch',side_effect=fake_fetch),
              patch('backend.providers.bea_schedule_events',side_effect=lambda doc: bea_schedule_events(doc,moment=fixed)),
              patch('backend.providers.fomc_schedule_events',side_effect=lambda doc: fomc_schedule_events(doc,moment=fixed)),
              patch('backend.providers.Collector.load_amd_calendar_events',return_value=[])):
            Collector(self.s).poll_economic_calendar()
        events=self.s.rows("SELECT * FROM events WHERE source='BEA Release Schedule'")
        self.assertEqual(len(events),2);self.assertTrue(all(e['symbol']=='MACRO' and e['kind']=='macro' for e in events))
        self.assertEqual(len(self.s.rows("SELECT * FROM events WHERE source='Federal Reserve FOMC Calendar'")),1)
        self.assertEqual(self.s.rows("SELECT status FROM sources WHERE id='calendar:fomc'")[0]['status'],'ok')
        self.assertFalse(self.s.snapshot()['alerts']);self.assertEqual(self.s.rows("SELECT status FROM sources WHERE id='calendar:bea'")[0]['status'],'ok')
    def test_bea_partial_schedule_preserves_existing_future_dates(self):
        def event(id,title,when):
            return dict(id=id,symbol='MACRO',kind='macro',title=title,url='https://www.bea.gov/news/schedule/',published_at=now(),occurs_at=when,source='BEA Release Schedule',summary='Scheduled release')
        old=event('bea-old','Previously saved','2099-02-01T13:30:00+00:00')
        current=event('bea-current','Available date','2099-01-01T13:30:00+00:00')
        self.s.ingest_event(old,notify=False)
        def fake_fetch(url):
            if url.endswith('/schedule/next-year'):raise TimeoutError('temporary')
            return b'<rss/>'
        collector=Collector(self.s)
        with patch('backend.providers.fetch',side_effect=fake_fetch), patch('backend.providers.bea_schedule_events',return_value=[current]), patch('backend.providers.Collector.load_amd_calendar_events',return_value=[]):
            collector.poll_economic_calendar()
        ids={row['id'] for row in self.s.rows("SELECT id FROM events WHERE source='BEA Release Schedule'")}
        self.assertEqual(ids,{'bea-old','bea-current'})
        self.assertEqual(self.s.rows("SELECT status FROM sources WHERE id='calendar:bea'")[0]['status'],'partial')
        self.assertEqual(collector.calendar_interval,900)
        self.assertFalse(self.s.snapshot()['alerts'])

    def test_calendar_upsert_updates_existing_event_identity(self):
        item=dict(id='macro-repeat',symbol='MACRO',kind='macro',title='Release',url='https://www.bea.gov/old',published_at=now(),occurs_at='2099-01-01T13:30:00+00:00',source='BEA Release Schedule',summary='Scheduled')
        self.s.ingest_event(item,notify=False)
        with self.s.db() as c:
            c.execute('''INSERT INTO events VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET url=excluded.url,title=excluded.title''',
                      (item['id'],item['symbol'],item['kind'],'Updated','https://www.bea.gov/new',item['published_at'],item['occurs_at'],item['source'],item['summary']))
        identity=self.s.rows('SELECT identity FROM event_url_identities WHERE event_id=?',(item['id'],))[0]['identity']
        self.assertEqual(identity,'https://bea.gov/new')
        self.assertEqual(self.s.rows('SELECT title FROM events WHERE id=?',(item['id'],))[0]['title'],'Updated')

    def test_old_identity_triggers_are_migrated(self):
        with self.s.db() as c:
            c.execute("DELETE FROM schema_migrations WHERE version='source_url_identity_upsert_v2'")
            c.execute('DROP TRIGGER event_url_identity_update')
            c.execute('''CREATE TRIGGER event_url_identity_update AFTER UPDATE OF url ON events BEGIN
                         INSERT OR REPLACE INTO event_url_identities(event_id,identity,needs_normalization) VALUES(NEW.id,NEW.url,1); END''')
        self.s=Store(self.s.path)
        self.test_calendar_upsert_updates_existing_event_identity()

    def test_bea_access_denial_still_pauses_automatic_checks(self):
        def fake_fetch(url):
            if url.endswith('/schedule/next-year'):raise urllib.error.HTTPError(url,403,'Forbidden',None,None)
            return b'<rss/>'
        with patch('backend.providers.fetch',side_effect=fake_fetch), patch('backend.providers.bea_schedule_events',return_value=[]), patch('backend.providers.Collector.load_amd_calendar_events',return_value=[]):
            Collector(self.s).poll_economic_calendar()
        self.assertEqual(self.s.rows("SELECT status FROM sources WHERE id='calendar:bea'")[0]['status'],'paused')

    def test_fomc_schedule_parses_two_day_meetings_as_date_only(self):
        body=b'''<div class="panel panel-default"><h4><a id="x">2026 FOMC Meetings</a></h4><div class="row fomc-meeting"><div class="fomc-meeting__month"><strong>October</strong></div><div class="fomc-meeting__date">27-28</div></div></div><div class="panel panel-default"><h4><a id="y">2027 FOMC Meetings</a></h4><div class="row fomc-meeting"><div class="fomc-meeting__month"><strong>January</strong></div><div class="fomc-meeting__date">26-27*</div></div></div>'''
        events=fomc_schedule_events(body,moment=dt.datetime(2026,10,19,12,tzinfo=UTC))
        self.assertEqual(len(events),2);self.assertIn('October 27–28, 2026',events[0]['title'])
        self.assertEqual(events[0]['occurs_at'],'2026-10-27T04:00:00+00:00')
        self.assertIn('does not specify',events[0]['summary']);self.assertEqual(events[0]['kind'],'macro')
    def test_fomc_meeting_date_alerts_once_without_fabricated_time(self):
        event={'id':'macro:fomc:test','symbol':'MACRO','kind':'macro','title':'FOMC meeting · October 27–28, 2026','url':'https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm','published_at':now(),'occurs_at':'2026-10-27T04:00:00+00:00','source':'Federal Reserve FOMC Calendar','summary':'Meeting date'}
        with self.s.db() as c:c.execute('INSERT INTO events VALUES(?,?,?,?,?,?,?,?,?)',tuple(event[k] for k in ['id','symbol','kind','title','url','published_at','occurs_at','source','summary']))
        moment=dt.datetime(2026,10,27,9,tzinfo=UTC);self.s.reminders(moment);self.s.reminders(moment+dt.timedelta(hours=2))
        alerts=self.s.snapshot()['alerts'];self.assertEqual(len(alerts),1);self.assertIn('does not specify',alerts[0]['body'])
    def test_seed_has_no_assumed_holdings(self):self.assertEqual(self.s.snapshot()['portfolio']['positions'],0)
    def test_seed_unique_and_groups_preserved(self):
        a=self.s.instruments();self.assertEqual(len(a),len({x['symbol'] for x in a}));self.assertIn('Nuclear focus',self.s.instrument('OKLO')['groups'])
    def test_sold_and_unresolved_status(self):
        self.assertEqual(self.s.instrument('INTW')['status'],'sold');self.assertFalse(self.s.instrument('VCX')['verified'])
    def test_position_math(self):
        m=position(12.5,80,100,96)
        self.assertEqual(m,{'value':1250,'unrealized':250,'unrealized_pct':25,'day_change':50})
    def test_missing_quote_not_zero(self):self.assertIsNone(position(10,100,None)['value'])
    def test_missing_cost_pct_not_infinite(self):self.assertIsNone(position(10,0,100)['unrealized_pct'])
    def test_bad_numeric_inputs(self):
        for q in [float('nan'),float('inf'),-1,True,'nonsense']:
            with self.assertRaises(ValueError):self.s.save_position({'symbol':'NVDA','quantity':q,'avg_cost':1})
    def test_unconfirmed_position_rejected(self):
        with self.assertRaises(ValueError):self.s.save_position({'symbol':'MU','quantity':1,'avg_cost':1})
    def test_remove_position(self):
        self.s.save_position({'symbol':'NVDA','quantity':2,'avg_cost':80});self.s.save_position({'symbol':'NVDA','quantity':0,'avg_cost':0});self.assertEqual(self.s.snapshot()['portfolio']['positions'],0)
    def test_reject_sold_while_held(self):
        self.s.save_position({'symbol':'NVDA','quantity':2,'avg_cost':80});i=self.s.instrument('NVDA');i['status']='sold'
        with self.assertRaises(ValueError):self.s.save_instrument(i)
    def test_partial_totals_and_weights(self):
        self.confirm('MU')
        for symbol in ['MU','NVDA']:self.s.save_position({'symbol':symbol,'quantity':2,'avg_cost':80})
        self.s.put_bars('NVDA',[{'date':'2026-10-15','close':90,'volume':10},{'date':'2026-10-16','close':100,'volume':10}])
        p=self.s.snapshot()['portfolio'];self.assertEqual(p['value'],200);self.assertEqual(p['unrealized'],40);self.assertEqual(p['day_change'],20);self.assertFalse(p['complete']);self.assertEqual(p['priced'],1)
    def test_live_quote_updates_portfolio_and_intraday_history(self):
        self.s.save_position({'symbol':'NVDA','quantity':2,'avg_cost':80})
        stamp=dt.datetime.now(UTC).replace(second=0,microsecond=0).isoformat()
        quote={'timestamp':stamp,'close':105,'previous_close':100,'open':101,'high':106,'low':99,'volume':5000}
        minute={'timestamp':stamp,'open':104,'high':106,'low':103,'close':105,'volume':250}
        self.assertTrue(self.s.put_live_snapshot('NVDA',quote,minute))
        snap=self.s.snapshot();stock=next(x for x in snap['instruments'] if x['symbol']=='NVDA')
        self.assertEqual(stock['quote']['close'],105);self.assertAlmostEqual(stock['indicators']['daily_pct'],5)
        local_day=dt.datetime.fromisoformat(stamp).astimezone(__import__('zoneinfo').ZoneInfo(self.s.settings()['timezone'])).date().isoformat()
        history=[{'date':(dt.date.fromisoformat(local_day)-dt.timedelta(days=19-n)).isoformat(),'close':100+n,'volume':100,'high':101+n,'low':99+n} for n in range(20)]
        self.s.put_bars('NVDA',history)
        current=self.s.snapshot()['instruments']
        technical=next(x for x in current if x['symbol']=='NVDA')['indicators']
        expected=sum(100+n for n in range(19))/20+105/20
        self.assertAlmostEqual(technical['sma20'],expected)
        self.assertAlmostEqual(technical['daily_pct'],5)
        self.assertEqual(snap['portfolio']['value'],210);self.assertEqual(snap['portfolio']['day_change'],10)
        self.assertEqual(self.s.intraday_bars('NVDA')[-1]['close'],105)
        older={**quote,'timestamp':(dt.datetime.fromisoformat(stamp)-dt.timedelta(minutes=1)).isoformat(),'close':90}
        self.assertFalse(self.s.put_live_snapshot('NVDA',older));self.assertEqual(self.s.live_quotes()['NVDA']['close'],105)
    def test_live_quote_rejects_invalid_price(self):
        with self.assertRaises(ValueError):self.s.put_live_snapshot('NVDA',{'timestamp':now(),'close':float('nan')})
        self.assertFalse(self.s.live_quotes())
    def test_live_price_rule_alerts_once_on_threshold_crossing(self):
        self.s.save_rule({'id':'nvda-live-above','kind':'price_above','target_type':'symbol','target':'NVDA','threshold':101,'enabled':True})
        stamp=(dt.datetime.now(UTC)-dt.timedelta(minutes=5)).replace(second=0,microsecond=0)
        self.s.put_live_snapshot('NVDA',{'timestamp':stamp.isoformat(),'close':100,'previous_close':99})
        self.s.put_live_snapshot('NVDA',{'timestamp':(stamp+dt.timedelta(minutes=1)).isoformat(),'close':102,'previous_close':99})
        self.s.put_live_snapshot('NVDA',{'timestamp':(stamp+dt.timedelta(minutes=2)).isoformat(),'close':103,'previous_close':99})
        alerts=self.s.rows("SELECT * FROM alerts WHERE kind='price_above'")
        self.assertEqual(len(alerts),1);self.assertIn('crossed above $101.00',alerts[0]['title']);self.assertIn('IEX',alerts[0]['body']);self.assertIn('one exchange',alerts[0]['body'])
        self.assertEqual(self.s.alerts_page()['alerts'][0]['rule_text'],'price above 101 · NVDA')  # the alert says which rule raised it
    def test_live_daily_move_rule_alerts_once_and_labels_intraday_scope(self):
        self.s.save_rule({'id':'nvda-daily-move','kind':'daily_move','target_type':'symbol','target':'NVDA','threshold':5,'enabled':True})
        stamp=dt.datetime.now(UTC).replace(second=0,microsecond=0)
        quote={'timestamp':stamp.isoformat(),'close':106,'previous_close':100}
        self.s.put_live_snapshot('NVDA',quote)
        self.s.put_live_snapshot('NVDA',{**quote,'timestamp':(stamp+dt.timedelta(minutes=1)).isoformat()})
        alerts=self.s.rows("SELECT * FROM alerts WHERE kind='daily_move'")
        self.assertEqual(len(alerts),1);self.assertIn('intraday reading',alerts[0]['body']);self.assertIn('IEX',alerts[0]['body'])
        self.assertEqual([r['rule_id'] for r in self.s.rows('SELECT rule_id FROM alert_sources WHERE alert_id=?',(alerts[0]['id'],))],['nvda-daily-move'])  # one rule matched: the alert is linked to it
    def test_duplicate_ingestion_and_restart(self):
        self.assertTrue(self.s.ingest_event(self.event()));self.assertFalse(self.s.ingest_event(self.event()));s2=Store(self.path)
        self.assertFalse(s2.ingest_event(self.event()));self.assertEqual(len(s2.snapshot()['alerts']),1)
    def test_concurrent_duplicate_ingestion(self):
        threads=[threading.Thread(target=lambda:self.s.ingest_event(self.event())) for _ in range(6)]
        for t in threads:t.start()
        for t in threads:t.join()
        self.assertEqual(len(self.s.snapshot()['alerts']),1)
    def test_baseline_quiet(self):self.s.ingest_event(self.event(),notify=False);self.assertEqual(len(self.s.snapshot()['events']),1);self.assertEqual(self.s.snapshot()['alerts'],[])
    def test_unverified_never_notifies(self):
        e=self.event();e['symbol']='MU';self.s.ingest_event(e);self.assertEqual(self.s.snapshot()['alerts'],[])
    def test_rule_disable(self):
        r=self.s.rows("SELECT * FROM rules WHERE id='filing'")[0];r['enabled']=False;self.s.save_rule(r);self.s.ingest_event(self.event());self.assertFalse(self.s.snapshot()['alerts'])
    def test_per_group_rule(self):
        self.s.save_rule({'id':'filing','kind':'filing','target_type':'group','target':'Nuclear focus','enabled':True});self.assertFalse(self.s.rule_matches('NVDA','filing'));self.confirm('OKLO');self.assertTrue(self.s.rule_matches('OKLO','filing'))
    def test_mark_read_and_snooze_survive_restart(self):
        self.s.ingest_event(self.event());self.s.mark_alert('event:one','snooze');self.assertIsNotNone(Store(self.path).snapshot()['alerts'][0]['snoozed_until']);self.s.mark_alert('event:one','read');a=Store(self.path).snapshot()['alerts'][0];self.assertIsNotNone(a['read_at']);self.assertIsNone(a['snoozed_until'])
    def test_snooze_rearms_push(self):
        self.s.ingest_event(self.event())
        with self.s.db() as c:c.execute('INSERT INTO push_deliveries VALUES(?,?,?)',('event:one','endpoint',now()))
        self.s.mark_alert('event:one','snooze');self.assertFalse(self.s.rows('SELECT * FROM push_deliveries'))
    def test_event_requires_timezone(self):
        with self.assertRaises(ValueError):self.s.save_event({'symbol':'NVDA','title':'Earnings','url':'https://example.com/event','occurs_at':'2026-10-25T16:00:00'})
    def test_reminders_do_not_duplicate_after_restart(self):
        event=self.event('date');event['occurs_at']='2026-10-20T20:00:00+00:00';event['kind']='earnings';self.s.ingest_event(event)
        moment=dt.datetime(2026,10,19,21,tzinfo=UTC);self.s.reminders(moment);Store(self.path).reminders(moment)
        self.assertEqual(len(self.s.snapshot()['alerts']),1)
        self.s.reminders(dt.datetime(2026,10,20,19,30,tzinfo=UTC));self.assertEqual(len(self.s.snapshot()['alerts']),2)
    def test_late_reminder_does_not_send_two_missed_leads(self):
        event=self.event('date');event['occurs_at']='2026-10-20T20:00:00+00:00';event['kind']='earnings';self.s.ingest_event(event);self.s.reminders(dt.datetime(2026,10,20,19,30,tzinfo=UTC));self.assertEqual(len(self.s.snapshot()['alerts']),1)
    def test_settings_validation(self):
        for value in [{'quiet_start':'no'},{'timezone':'Mars'},{'reminder_hours':[0]},{'quiet_enabled':'yes'},{'sec_user_agent':'a\nb'}]:
            with self.assertRaises((ValueError,KeyError)):self.s.update_settings(value)
    def test_backup_restorable(self):
        self.s.ingest_event(self.event());target=Path(self.tmp.name)/'backup.sqlite3';self.s.backup(target);self.assertEqual(len(Store(target).snapshot()['alerts']),1)
    def test_session_expiry_and_invalid_session(self):
        token=self.s.session();self.assertTrue(self.s.valid_session(token));self.assertFalse(self.s.valid_session('x'))
        with self.s.db() as c:c.execute("UPDATE sessions SET expires_at='2000-01-01'")
        self.assertFalse(self.s.valid_session(token))
    def test_source_success_timestamps_equal(self):self.s.source('x','test','ok',success=True);r=self.s.rows('SELECT * FROM sources WHERE id=?',('x',))[0];self.assertEqual(r['last_success'],r['last_attempt'])
    def test_technical_cross_once(self):
        self.s.save_rule({'kind':'price_above','target_type':'symbol','target':'NVDA','threshold':100,'enabled':True})
        self.s.put_bars('NVDA',[{'date':'2026-10-15','close':90,'volume':10},{'date':'2026-10-16','close':110,'volume':10}]);self.s.technical_alerts('NVDA');self.s.technical_alerts('NVDA');self.assertEqual(len(self.s.snapshot()['alerts']),1)
    def test_multiple_thresholds_do_not_mask_later_crossing(self):
        for threshold in [100,200]:self.s.save_rule({'kind':'price_above','target_type':'symbol','target':'NVDA','threshold':threshold,'enabled':True})
        self.s.put_bars('NVDA',[{'date':'2026-10-15','close':150,'volume':10},{'date':'2026-10-16','close':210,'volume':10}]);self.s.technical_alerts('NVDA');self.assertEqual(len(self.s.snapshot()['alerts']),1)
    def test_feed_reading_rss_atom_and_reject_entities(self):
        xml=b'<rss><channel><item><title>New release</title><link>https://example.com/new</link><pubDate>Sat, 17 Oct 2026 10:00:00 GMT</pubDate><description>A release</description></item></channel></rss>'
        a=feed_events(xml,'NVDA','IR');self.assertEqual(len(a),1);self.assertEqual(a[0]['kind'],'company')
        atom=b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Atom</title><link href="https://example.com/atom"/><updated>2026-10-17T10:00:00Z</updated></entry></feed>'
        self.assertEqual(len(feed_events(atom,'NVDA','IR')),1)
        with self.assertRaises(ValueError):feed_events(b'<!DOCTYPE a><rss/>','NVDA','IR')
        with self.assertRaises(ValueError):feed_events(b'<!DOCTYPE a [<!ENTITY x "unsafe">]><rss/>','NVDA','IR')
        # A declaration must still be rejected if comment text imitates the
        # delimiters a naive CDATA-stripping check might otherwise remove.
        hidden_doctype=b'<!-- <![CDATA[ --><!DOCTYPE rss [<!ENTITY x "unsafe">]><!-- ]]> --><rss><channel/></rss>'
        with self.assertRaises(ValueError):feed_events(hidden_doctype,'NVDA','IR')
        html_in_cdata=b'<rss><channel><item><title>Update</title><link>https://example.com/update</link><pubDate>Mon, 19 Oct 2026 12:00:00 GMT</pubDate><description><![CDATA[<!DOCTYPE html><p>Public source detail.</p>]]></description></item></channel></rss>'
        self.assertIn('Public source detail',feed_events(html_in_cdata,'NVDA','IR')[0]['summary'])

    def test_feed_prefers_full_encoded_excerpt_and_removes_active_markup(self):
        xml=b'''<rss xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel><item><title>Quarterly update</title><link>https://example.com/update</link><pubDate>Sat, 17 Oct 2026 10:00:00 GMT</pubDate><description>Short description</description><content:encoded>&lt;p&gt;The company reported that revenue grew 28 percent from a year ago as demand increased across its data center business.&lt;/p&gt;&lt;script&gt;do not include executable text&lt;/script&gt;</content:encoded></item></channel></rss>'''
        event=feed_events(xml,'NVDA','IR')[0]
        self.assertIn('revenue grew 28 percent',event['summary'])
        self.assertNotIn('Short description',event['summary'])
        self.assertNotIn('executable text',event['summary'])

    def test_atom_html_content_is_available_as_plain_source_excerpt(self):
        atom=b'''<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Quarterly update</title><link href="https://example.com/update"/><updated>2026-10-17T10:00:00Z</updated><content type="html">&lt;p&gt;The company announced a new manufacturing agreement and expects delivery to begin next quarter.&lt;/p&gt;</content></entry></feed>'''
        event=feed_events(atom,'NVDA','IR')[0]
        self.assertIn('manufacturing agreement',event['summary'])
    def test_atom_prefers_public_html_alternate_over_self_and_enclosure(self):
        atom=b'''<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Release</title><link rel="self" type="application/atom+xml" href="https://example.com/feed/item"/><link rel="enclosure" href="https://example.com/audio.mp3"/><link rel="alternate" type="application/pdf" href="https://example.com/release.pdf"/><link rel="alternate" type="text/html" href="https://example.com/news"/><updated>2026-10-17T10:00:00Z</updated></entry></feed>'''
        self.assertEqual(feed_events(atom,'NVDA','IR')[0]['url'],'https://example.com/news')
    def test_atom_does_not_use_an_unsafe_alternate_or_fall_back_to_self(self):
        atom=b'''<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Release</title><link rel="self" href="https://example.com/feed"/><link rel="alternate" href="https://127.0.0.1/private"/><updated>2026-10-17T10:00:00Z</updated></entry></feed>'''
        self.assertEqual(feed_events(atom,'NVDA','IR'),[])
    def test_private_source_rejected(self):
        for u in ['http://example.com','https://localhost/x','https://127.0.0.1/x','https://192.168.1.1','https://[::1]','https://user:pass@example.com','https://pc.ts.net','https://127.1/','https://2130706433/','https://0x7f.0.0.1/','https://localhost./']:
            with self.assertRaises(ValueError,msg=u):public_url(u)
    def test_dns_private_rejected(self):
        with patch('socket.getaddrinfo',return_value=[(2,1,6,'',('127.0.0.1',443))]):
            with self.assertRaises(ValueError):resolve_public('https://example.com')
    def test_dns_failure_is_a_bad_request_not_a_crash(self):
        import socket
        with patch('socket.getaddrinfo',side_effect=socket.gaierror(-2,'unknown')):
            with self.assertRaises(ValueError):resolve_public('https://example.com')

class IndicatorsCase(unittest.TestCase):
    def test_rsi_reference(self):
        closes=[44.34,44.09,44.15,43.61,44.33,44.83,45.10,45.42,45.84,46.08,45.89,46.03,45.61,46.28,46.28]
        self.assertAlmostEqual(rsi(closes),70.464135,places=5)
    def test_rsi_extremes(self):self.assertEqual(rsi(list(range(20))),100);self.assertEqual(rsi(list(range(20,0,-1))),0);self.assertEqual(rsi([10]*20),50)
    def test_insufficient_history(self):self.assertIsNone(rsi([1,2]));self.assertIsNone(calculate([])['sma50'])
    def test_macd_requires_34_closes_and_returns_line_signal_histogram(self):
        from backend.indicators import macd
        line,signal,histogram=macd(list(range(33)))
        self.assertIsNotNone(line);self.assertIsNone(signal);self.assertIsNone(histogram)
        line,signal,histogram=macd([100+i for i in range(60)])
        self.assertIsNotNone(line);self.assertIsNotNone(signal)
        self.assertAlmostEqual(histogram,line-signal,places=10)
        self.assertGreater(line,0)
    def test_average_and_volume_uses_prior_days(self):
        bars=[{'date':f'2026-09-{i:02d}','close':i,'volume':100 if i<21 else 200} for i in range(1,22)]
        result=calculate(bars);self.assertEqual(result['sma20'],11.5);self.assertEqual(result['volume_ratio'],2);self.assertEqual(result['daily_change'],1)
    def test_multi_horizon_returns_volatility_and_atr(self):
        bars=[]
        for n in range(70):
            close=100+n
            bars.append({'date':(dt.date(2026,1,1)+dt.timedelta(days=n)).isoformat(),'close':close,'open':close-1,'high':close+2,'low':close-2,'volume':100})
        result=calculate(bars)
        self.assertAlmostEqual(result['return21_pct'],(169/148-1)*100)
        self.assertAlmostEqual(result['return63_pct'],(169/106-1)*100)
        self.assertGreater(result['volatility20_pct'],0)
        self.assertAlmostEqual(result['atr14_pct'],4/169*100)
    def test_short_history_marks_horizons_unavailable(self):
        result=calculate([{'date':'2026-01-01','close':10,'high':11,'low':9,'volume':100}])
        self.assertIsNone(result['return21_pct']);self.assertIsNone(result['return63_pct'])
        self.assertIsNone(result['volatility20_pct']);self.assertIsNone(result['atr14_pct'])
    def test_52_week_average_and_range_need_252_sessions(self):
        bars=[{'date':(dt.date(2025,1,1)+dt.timedelta(days=n)).isoformat(),'close':100,'high':102,'low':98,'volume':100} for n in range(251)]
        self.assertIsNone(calculate(bars)['sma252'])
        bars.append({'date':'2026-10-17','close':110,'high':111,'low':99,'volume':100})
        result=calculate(bars)
        self.assertEqual(result['sma252'],(251*100+110)/252)
        self.assertGreater(result['vs_sma252_pct'],0)
        self.assertEqual(result['high52'],111)
        self.assertEqual(result['low52'],98)
        self.assertAlmostEqual(result['range52_pct'],12/13*100)
    def test_quiet_hours_overnight_and_dst(self):
        settings={'quiet_enabled':True,'timezone':'America/New_York','quiet_start':'22:00','quiet_end':'07:00'}
        for value,wanted in [('2026-10-18T03:00:00+00:00',True),('2026-10-18T16:00:00+00:00',False),('2026-11-01T06:30:00+00:00',True)]:self.assertEqual(in_quiet(settings,dt.datetime.fromisoformat(value)),wanted)
    def test_same_start_end_disables_window(self):self.assertFalse(in_quiet({'quiet_enabled':True,'timezone':'UTC','quiet_start':'00:00','quiet_end':'00:00'}))

class PushCase(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.s=Store(Path(self.tmp.name)/'test.sqlite3');self.push=PushService(self.s,self.tmp.name)
        if not self.push.available:self.skipTest('Optional Web Push dependency is not installed')
        self.s.update_settings({'push_enabled':True,'quiet_enabled':False,'sec_user_agent':'Folio Test test@example.com'})
        self.endpoint='https://web.push.apple.com/example'
        with self.s.db() as c:c.execute('INSERT INTO push_subscriptions VALUES(?,?,?)',(self.endpoint,json.dumps({'endpoint':self.endpoint,'keys':{'auth':'test','p256dh':'test'}}),now()))
        self.s.create_alert('test',None,'NVDA','filing','Test','Fixture','https://www.sec.gov/')
        self.calls=[];self.push.webpush=lambda **kwargs:self.calls.append(kwargs)
    def tearDown(self):self.tmp.cleanup()
    def test_delivered_once_and_valid_contact(self):
        self.push.deliver();self.push.deliver();self.assertEqual(len(self.calls),1);self.assertEqual(self.calls[0]['vapid_claims']['sub'],'mailto:test@example.com')
    def test_read_alert_is_not_sent(self):self.s.mark_alert('test','read');self.push.deliver();self.assertEqual(self.calls,[])
    def test_snoozed_alert_waits(self):
        self.s.mark_alert('test','snooze');self.push.deliver();self.assertEqual(self.calls,[])
        with self.s.db() as c:c.execute("UPDATE alerts SET snoozed_until='2000-01-01'")
        self.push.deliver();self.assertEqual(len(self.calls),1)
    def test_quiet_hours_defer_delivery(self):
        with patch('backend.push.in_quiet',return_value=True):self.push.deliver()
        self.assertEqual(self.calls,[]);self.push.deliver();self.assertEqual(len(self.calls),1)
    def test_failure_is_retried(self):
        def fail(**kwargs):raise RuntimeError('Fixture failure')
        self.push.webpush=fail;self.push.deliver();self.assertEqual(self.s.rows('SELECT * FROM push_deliveries'),[])
        self.push.webpush=lambda **kwargs:self.calls.append(kwargs);self.push.deliver();self.assertEqual(len(self.calls),1)
    def test_key_survives_restart(self):self.assertEqual(PushService(self.s,self.tmp.name).public_key,self.push.public_key)

class ProviderCase(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.s=Store(Path(self.tmp.name)/'test.sqlite3');i=self.s.instrument('NVDA');i['verified']=True;self.s.save_instrument(i);self.s.update_settings({'sec_user_agent':'Test test@example.com'});self.c=Collector(self.s)
    def tearDown(self):self.tmp.cleanup()
    def test_refresh_requested_during_cycle_queues_one_follow_up(self):
        self.c.key='';self.c.alpaca_key='';self.c.alpaca_secret=''
        def during_cycle():
            self.assertFalse(self.c.request_refresh())
            self.assertFalse(self.c.request_refresh())
        with patch.object(self.c,'poll_economic_calendar',side_effect=during_cycle),patch.object(self.c,'poll_treasury_yields'),patch.object(self.c,'sec'),patch.object(self.c,'poll_feed'),patch.object(self.c,'poll_research_feed'):
            self.c.tick()
        self.assertFalse(self.c.source_cycle_active)
        self.assertFalse(self.c.source_refresh_pending)
        self.assertTrue(self.c.wake.is_set())
        self.assertEqual((self.c.last_sec,self.c.last_feeds,self.c.last_calendar,self.c.last_treasury),(0,0,0,0))
    def test_sec_baseline_then_new_filing_once(self):
        index={'0':{'ticker':'NVDA','cik_str':1045810,'title':'NVIDIA CORP'}}
        filing=lambda n:{'name':'NVIDIA CORP','filings':{'recent':{'accessionNumber':[f'0001045810-26-{n:06d}'],'form':['8-K'],'acceptanceDateTime':['2026-10-17T20:00:00Z'],'filingDate':['2026-10-17'],'primaryDocument':['xslF345X06/report.htm']}}}
        with patch('backend.providers.get_json',side_effect=[index,filing(1)]):self.c.sec(self.s.settings())
        self.assertEqual(len(self.s.snapshot()['events']),1);self.assertFalse(self.s.snapshot()['alerts']);self.assertEqual(self.s.instrument('NVDA')['cik'],'0001045810')
        with patch('backend.providers.get_json',return_value=filing(2)):
            self.c.sec(self.s.settings());self.c.sec(self.s.settings())
        self.assertEqual(len(self.s.snapshot()['alerts']),1);self.assertIn('/1045810/000104581026000002/xslF345X06/report.htm',self.s.snapshot()['alerts'][0]['url'])
    def test_sec_transient_issuer_failure_reports_retry_not_identity_mismatch(self):
        index={'0':{'ticker':'NVDA','cik_str':1045810,'title':'NVIDIA CORP'}}
        timeout=urllib.error.URLError(TimeoutError('fixture timeout'))
        with patch('backend.providers.get_json',side_effect=[index,timeout,timeout]):self.c.sec(self.s.settings())
        global_status=self.s.rows("SELECT message FROM sources WHERE id='sec'")[0]['message']
        issuer_status=self.s.rows("SELECT message FROM sources WHERE id='sec:NVDA'")[0]['message']
        self.assertIn('1 unavailable',global_status);self.assertIn('retry on the next cycle',global_status)
        self.assertNotIn('Confirm instrument identities',global_status);self.assertIn('timed out',issuer_status)
    def test_recent_form4_enriches_its_event_and_unread_alert_from_sec_xml(self):
        event={'id':'sec:NVDA:fixture-form4','symbol':'NVDA','kind':'filing','title':'NVDA filed 4','url':'https://www.sec.gov/Archives/edgar/data/1045810/000104581026000001/xslF345X06/primarydocument.xml','published_at':now(),'occurs_at':None,'source':'SEC EDGAR','summary':'NVIDIA CORP · Form 4. Open the original filing to read its contents.'}
        self.s.ingest_event(event,notify=False);self.s.create_alert('event:'+event['id'],event['id'],'NVDA','filing',event['title'],event['summary'],event['url'])
        xml=b'''<ownershipDocument xmlns="http://www.sec.gov/edgar/ownership"><periodOfReport>2026-10-19</periodOfReport><reportingOwner><reportingOwnerId><rptOwnerName>Alex Example</rptOwnerName></reportingOwnerId><reportingOwnerRelationship><isDirector>1</isDirector></reportingOwnerRelationship></reportingOwner><nonDerivativeTable><nonDerivativeTransaction><securityTitle><value>Common Stock</value></securityTitle><transactionDate><value>2026-10-19</value></transactionDate><transactionCoding><transactionCode>P</transactionCode></transactionCoding><transactionAmounts><transactionShares><value>100</value></transactionShares><transactionPricePerShare><value>120.50</value></transactionPricePerShare><transactionAcquiredDisposedCode><value>A</value></transactionAcquiredDisposedCode></transactionAmounts><postTransactionAmounts><sharesOwnedFollowingTransaction><value>500</value></sharesOwnedFollowingTransaction></postTransactionAmounts><ownershipNature><directOrIndirectOwnership><value>D</value></directOrIndirectOwnership></ownershipNature></nonDerivativeTransaction></nonDerivativeTable></ownershipDocument>'''
        with patch('backend.providers.fetch',return_value=xml) as fetcher:self.c.enrich_one_form4('Test test@example.com')
        self.assertEqual(fetcher.call_args.args[0],'https://www.sec.gov/Archives/edgar/data/1045810/000104581026000001/primarydocument.xml')
        summary=self.s.rows('SELECT summary FROM events WHERE id=?',(event['id'],))[0]['summary']
        alert=self.s.rows('SELECT body FROM alerts WHERE event_id=?',(event['id'],))[0]['body']
        self.assertIn('Open-market or private purchase',summary);self.assertIn('reported shares following 500',summary)
        self.assertEqual(alert,summary);self.assertEqual(fetcher.call_args.args[0],'https://www.sec.gov/Archives/edgar/data/1045810/000104581026000001/primarydocument.xml')
    def test_failed_form4_xml_fetch_is_retried_after_cooldown_not_every_cycle(self):
        event={'id':'sec:NVDA:fixture-form4','symbol':'NVDA','kind':'filing','title':'NVDA filed 4','url':'https://www.sec.gov/Archives/edgar/data/1045810/000104581026000001/primarydocument.xml','published_at':now(),'occurs_at':None,'source':'SEC EDGAR','summary':'NVIDIA CORP · Form 4. Open the original filing to read its contents.'}
        self.s.ingest_event(event,notify=False)
        with patch('backend.providers.fetch',side_effect=OSError('fixture unavailable')) as fetcher:
            self.c.enrich_one_form4('Test test@example.com');self.c.enrich_one_form4('Test test@example.com')
        self.assertEqual(fetcher.call_count,1)
        status=self.s.rows("SELECT status,message FROM sources WHERE id LIKE 'insider-form4:%'")[0]
        self.assertEqual(status['status'],'error');self.assertIn('retry after an hour',status['message'])
    def test_form4_http_denial_is_specific_and_never_bypassed(self):
        event={'id':'sec:NVDA:fixture-form4-denied','symbol':'NVDA','kind':'filing','title':'NVDA filed 4','url':'https://www.sec.gov/Archives/edgar/data/1045810/000104581026000001/primarydocument.xml','published_at':now(),'occurs_at':None,'source':'SEC EDGAR','summary':'NVIDIA CORP · Form 4. Open the original filing to read its contents.'}
        self.s.ingest_event(event,notify=False)
        denied=urllib.error.HTTPError(event['url'],403,'Forbidden',{},None)
        with patch('backend.providers.fetch',side_effect=denied):self.c.enrich_one_form4('Test test@example.com')
        status=self.s.rows("SELECT status,message FROM sources WHERE id LIKE 'insider-form4:%'")[0]
        self.assertEqual(status['status'],'error')
        self.assertIn('HTTP 403',status['message']);self.assertIn('will not bypass the denial',status['message'])
        self.assertIn('original filing link remains',status['message'])
    def test_old_legacy_form4_error_is_diagnosed_once_after_cooldown(self):
        import hashlib
        event={'id':'sec:NVDA:legacy-form4','symbol':'NVDA','kind':'filing','title':'NVDA filed 4','url':'https://www.sec.gov/Archives/edgar/data/1045810/000104581026000001/primarydocument.xml','published_at':(dt.datetime.now(UTC)-dt.timedelta(days=3)).isoformat(),'occurs_at':None,'source':'SEC EDGAR','summary':'NVIDIA CORP · Form 4. Open the original filing to read its contents.'}
        self.s.ingest_event(event,notify=False)
        source_id='insider-form4:'+hashlib.sha256(event['id'].encode()).hexdigest()[:24]
        self.s.source(source_id,'NVDA Form 4 details','error',FORM4_LEGACY_FAILURE_MESSAGE)
        with self.s.db() as c:c.execute('UPDATE sources SET last_attempt=? WHERE id=?',((dt.datetime.now(UTC)-dt.timedelta(hours=2)).isoformat(),source_id))
        denied=urllib.error.HTTPError(event['url'],403,'Forbidden',{},None)
        with patch('backend.providers.fetch',side_effect=denied) as fetcher:
            self.c.enrich_one_form4('Test test@example.com')
            status=self.s.rows('SELECT status,message FROM sources WHERE id=?',(source_id,))[0]
            self.assertEqual(status['status'],'error');self.assertIn('HTTP 403',status['message'])
            self.c.enrich_one_form4('Test test@example.com')
            self.assertEqual(fetcher.call_count,1)
    def test_legacy_form4_retries_advance_alongside_new_filings(self):
        import hashlib
        recent={'id':'sec:NVDA:recent-form4','symbol':'NVDA','kind':'filing','title':'NVDA filed 4','url':'https://www.sec.gov/Archives/edgar/data/1045810/000104581026000001/primarydocument.xml','published_at':now(),'occurs_at':None,'source':'SEC EDGAR','summary':'NVIDIA CORP · Form 4. Open the original filing to read its contents.'}
        older={'id':'sec:NVDA:older-form4','symbol':'NVDA','kind':'filing','title':'NVDA filed 4','url':'https://www.sec.gov/Archives/edgar/data/1045810/000104581026000002/primarydocument.xml','published_at':(dt.datetime.now(UTC)-dt.timedelta(days=3)).isoformat(),'occurs_at':None,'source':'SEC EDGAR','summary':'NVIDIA CORP · Form 4. Open the original filing to read its contents.'}
        self.s.ingest_event(recent,notify=False);self.s.ingest_event(older,notify=False)
        old_source='insider-form4:'+hashlib.sha256(older['id'].encode()).hexdigest()[:24]
        self.s.source(old_source,'NVDA Form 4 details','error',FORM4_LEGACY_FAILURE_MESSAGE)
        with self.s.db() as c:c.execute('UPDATE sources SET last_attempt=? WHERE id=?',((dt.datetime.now(UTC)-dt.timedelta(hours=2)).isoformat(),old_source))
        denied=urllib.error.HTTPError(recent['url'],403,'Forbidden',{},None)
        with patch('backend.providers.fetch',side_effect=denied) as fetcher:self.c.enrich_one_form4('Test test@example.com')
        self.assertEqual(fetcher.call_count,2)
        self.assertNotEqual(self.s.rows('SELECT message FROM sources WHERE id=?',(old_source,))[0]['message'],FORM4_LEGACY_FAILURE_MESSAGE)
    def test_form425_is_not_selected_for_insider_enrichment(self):
        event={'id':'sec:NVDA:fixture-425','symbol':'NVDA','kind':'filing','title':'NVDA filed 425','url':'https://www.sec.gov/Archives/edgar/data/1045810/000104581026000001/filing.htm','published_at':now(),'occurs_at':None,'source':'SEC EDGAR','summary':'Prospectus filing'}
        self.s.ingest_event(event,notify=False)
        with patch('backend.providers.fetch') as fetcher:self.c.enrich_one_form4('Test test@example.com')
        fetcher.assert_not_called()
    def test_old_non_form4_false_errors_are_resolved_on_open(self):
        import hashlib
        events=[]
        for form in ('425','424B2','424B5','424B7'):
            event={'id':'sec:NVDA:old-'+form,'symbol':'NVDA','kind':'filing','title':'NVDA filed '+form,'url':'https://www.sec.gov/Archives/edgar/data/1045810/1/filing.htm','published_at':now(),'occurs_at':None,'source':'SEC EDGAR','summary':'Other SEC filing'}
            self.s.ingest_event(event,notify=False);events.append(event)
            source_id='insider-form4:'+hashlib.sha256(event['id'].encode()).hexdigest()[:24]
            self.s.source(source_id,'NVDA Form 4 details','error','Old false error')
            with self.s.db() as c:c.execute('UPDATE sources SET last_attempt=? WHERE id=?',(now(),source_id))
        valid={'id':'sec:NVDA:valid-form4','symbol':'NVDA','kind':'filing','title':'NVDA filed 4','url':'https://www.sec.gov/Archives/edgar/data/1045810/1/primarydocument.xml','published_at':now(),'occurs_at':None,'source':'SEC EDGAR','summary':'Form 4 filing'}
        self.s.ingest_event(valid,notify=False)
        valid_source='insider-form4:'+hashlib.sha256(valid['id'].encode()).hexdigest()[:24]
        self.s.source(valid_source,'NVDA Form 4 details','error','Real Form 4 detail fetch failed')
        before={}
        for event in events:
            source_id='insider-form4:'+hashlib.sha256(event['id'].encode()).hexdigest()[:24]
            before[source_id]=self.s.rows('SELECT last_attempt FROM sources WHERE id=?',(source_id,))[0]['last_attempt']
        reopened=Store(self.s.path)
        for event in events:
            source_id='insider-form4:'+hashlib.sha256(event['id'].encode()).hexdigest()[:24]
            status=reopened.rows('SELECT status,message,last_attempt FROM sources WHERE id=?',(source_id,))[0]
            self.assertEqual(status['status'],'resolved')
            self.assertIn('not Form 4 or Form 4/A',status['message'])
            self.assertEqual(status['last_attempt'],before[source_id])
            self.assertEqual(reopened.rows('SELECT title FROM events WHERE id=?',(event['id'],))[0]['title'],event['title'])
        valid_status=reopened.rows('SELECT status,message FROM sources WHERE id=?',(valid_source,))[0]
        self.assertEqual(valid_status['status'],'error')
        self.assertEqual(valid_status['message'],'Real Form 4 detail fetch failed')
    def test_alpaca_live_snapshot_saves_iex_quote_and_minute_bar(self):
        stamp=now();self.c.alpaca_key='fixture-key-id';self.c.alpaca_secret='fixture-secret'
        payload={'NVDA':{'latestTrade':{'p':105,'t':stamp},'minuteBar':{'t':stamp,'o':104,'h':106,'l':103,'c':105,'v':250},'dailyBar':{'o':101,'h':106,'l':99,'v':5000},'prevDailyBar':{'c':100}}}
        with patch('backend.providers.get_json',return_value=payload) as call:self.c.live_one()
        url,headers=call.call_args.args
        self.assertIn('feed=iex',url);self.assertIn('NVDA',url);self.assertEqual(headers['APCA-API-KEY-ID'],'fixture-key-id')
        self.assertEqual(self.s.live_quotes()['NVDA']['close'],105);self.assertEqual(self.s.intraday_bars('NVDA')[-1]['close'],105)
        self.assertIn('one exchange',self.s.rows("SELECT message FROM sources WHERE id='alpaca'")[0]['message'])
    def test_alpaca_minute_backfill_paginates_preserves_snapshots_and_does_not_create_alerts(self):
        actual_datetime=dt.datetime
        moment=actual_datetime(2026,11,30,18,0,tzinfo=UTC)
        first=(moment-dt.timedelta(hours=1)).isoformat()
        second=(moment-dt.timedelta(hours=2)).isoformat()
        payload=lambda stamp: {'t':stamp,'o':103,'h':106,'l':102,'c':105,'v':250}
        class Clock(actual_datetime):
            @classmethod
            def now(cls,tz=None):return moment.astimezone(tz) if tz else moment.replace(tzinfo=None)
        with self.s.db() as c:
            c.execute('INSERT INTO intraday_bars VALUES(?,?,?,?,?,?,?,?)',('NVDA',first,101,104,100,102,120,'iex'))
        responses=[{'bars':{'NVDA':[payload(first)]},'next_page_token':'second'},
                   {'bars':{'NVDA':[payload(second)]}}]
        def page(url,headers):
            return responses.pop(0) if responses else {'bars':{}}
        with patch('backend.providers.dt.datetime',Clock),patch('backend.providers.get_json',side_effect=page) as api:
            self.c.backfill_market_minutes('iex')
            count=api.call_count
            self.c.backfill_market_minutes('iex')
        self.assertEqual(api.call_count,count)
        self.assertIn('page_token=second',api.call_args_list[1].args[0])
        self.assertEqual([item['close'] for item in self.s.intraday_bars('NVDA',feed='iex')],[105,102])
        self.assertEqual(self.s.live_quotes(),{})
        self.assertEqual(self.s.rows('SELECT id FROM alerts'),[])
    def test_alpaca_daily_history_populates_chart_and_technical_bars_without_massive(self):
        self.c.alpaca_key='fixture-key-id';self.c.alpaca_secret='fixture-secret'
        ny=ZoneInfo('America/New_York');today=dt.datetime.now(UTC).astimezone(ny).date();yesterday=today-dt.timedelta(days=1)
        previous_stamp=dt.datetime.combine(yesterday,dt.time.min,tzinfo=ny).astimezone(UTC).isoformat()
        today_stamp=dt.datetime.combine(today,dt.time(12),tzinfo=ny).astimezone(UTC).isoformat()
        payload={'bars':[{'t':today_stamp,'c':110,'o':109,'h':112,'l':108,'v':1000},{'t':previous_stamp,'c':100,'o':99,'h':102,'l':98,'v':25000}]}
        with patch('backend.providers.get_json',return_value=payload) as call:self.c.price_one()
        url,headers=call.call_args.args
        self.assertIn('/v2/stocks/NVDA/bars?',url);self.assertIn('timeframe=1Day',url);self.assertIn('feed=sip',url);self.assertIn('end='+yesterday.isoformat(),url)
        self.assertEqual(headers['APCA-API-KEY-ID'],'fixture-key-id')
        bars=self.s.bars('NVDA');self.assertEqual(len(bars),1);bar=bars[0];self.assertEqual(bar['date'],yesterday.isoformat());self.assertEqual(bar['close'],100);self.assertEqual(bar['source'],'Alpaca SIP · daily')
        self.assertEqual(self.s.rows("SELECT status FROM sources WHERE id='alpaca-daily'")[0]['status'],'ok')
    def test_alpaca_history_is_scheduled_without_a_massive_key(self):
        self.c.alpaca_key='fixture-key-id';self.c.alpaca_secret='fixture-secret'
        self.c.last_calendar=time.monotonic();self.c.last_treasury=time.monotonic();self.c.last_sec=time.monotonic();self.c.last_feeds=time.monotonic();self.c.last_live=time.monotonic()
        with patch.object(self.c,'price_one') as price:self.c.tick()
        price.assert_called_once_with()
    def test_massive_daily_response_and_missing_data(self):
        self.c.key='fixture-key';stamp=int(dt.datetime(2026,1,5,5,tzinfo=UTC).timestamp()*1000)
        with patch('backend.providers.get_json',return_value={'results':[{'t':stamp,'c':100,'o':99,'h':102,'l':98,'v':10000}]}):self.c.price_one()
        self.assertEqual(self.s.bars('NVDA')[0]['close'],100)
        self.assertEqual(self.s.bars('NVDA')[0]['date'],'2026-01-05')
    def test_empty_market_data_does_not_create_zero_quote(self):
        self.c.key='fixture-key'
        with patch('backend.providers.get_json',return_value={'results':[]}):
            with self.assertRaises(ValueError):self.c.price_one()
        self.assertFalse(self.s.bars('NVDA'));self.assertEqual(self.s.rows("SELECT status FROM sources WHERE id='price:NVDA'")[0]['status'],'error')
    def test_forbidden_company_feed_is_paused(self):
        with self.s.db() as c:c.execute("INSERT INTO feeds(id,symbol,url,label,enabled) VALUES('AVGO','AVGO','https://example.test/feed','Broadcom',1)")
        error=urllib.error.HTTPError('https://example.test/feed',403,'Forbidden',{},None)
        self.c.error('feed:AVGO','Broadcom',error)
        self.assertEqual(self.s.rows("SELECT enabled FROM feeds WHERE id='AVGO'")[0]['enabled'],0)
        status=self.s.rows("SELECT status,message FROM sources WHERE id='feed:AVGO'")[0]
        self.assertEqual(status['status'],'paused');self.assertIn('HTTP 403',status['message'])
    def test_wrapped_forbidden_company_feed_is_paused(self):
        with self.s.db() as c:c.execute("INSERT INTO feeds(id,symbol,url,label,enabled) VALUES('AVGO','AVGO','https://example.test/feed','Broadcom',1)")
        denied=urllib.error.HTTPError('https://example.test/feed',403,'Forbidden',{},None)
        self.c.error('feed:AVGO','Broadcom',urllib.error.URLError(denied))
        self.assertEqual(self.s.rows("SELECT enabled FROM feeds WHERE id='AVGO'")[0]['enabled'],0)
    def test_company_feed_429_is_paused(self):
        with self.s.db() as c:c.execute("INSERT INTO feeds(id,symbol,url,label,enabled) VALUES('META','META','https://example.test/feed','Meta',1)")
        error=urllib.error.HTTPError('https://example.test/feed',429,'Rate limited',{},None)
        self.c.error('feed:META','Meta',error)
        self.assertEqual(self.s.rows("SELECT enabled FROM feeds WHERE id='META'")[0]['enabled'],0)
        self.assertEqual(self.s.rows("SELECT status FROM sources WHERE id='feed:META'")[0]['status'],'paused')
    def test_research_feed_403_is_paused(self):
        with self.s.db() as c:
            c.execute('CREATE TABLE research_feeds(id TEXT PRIMARY KEY,label TEXT NOT NULL,kind TEXT NOT NULL,url TEXT UNIQUE NOT NULL,enabled INTEGER NOT NULL)')
            c.execute("INSERT INTO research_feeds VALUES('macro-feed','Macro feed','macro','https://example.test/macro.xml',1)")
        denied=urllib.error.HTTPError('https://example.test/macro.xml',403,'Forbidden',{},None)
        self.c.error('researchfeed:macro-feed','Macro feed',denied)
        self.assertEqual(self.s.rows("SELECT enabled FROM research_feeds WHERE id='macro-feed'")[0]['enabled'],0)
        self.assertEqual(self.s.rows("SELECT status FROM sources WHERE id='researchfeed:macro-feed'")[0]['status'],'paused')
    def test_disabled_feeds_reconcile_to_paused_without_faking_a_check(self):
        with self.s.db() as c:
            c.execute("INSERT INTO feeds(id,symbol,url,label,enabled) VALUES('AVGO','AVGO','https://example.test/feed','Broadcom',0)")
            c.execute('CREATE TABLE research_feeds(id TEXT PRIMARY KEY,label TEXT NOT NULL,kind TEXT NOT NULL,url TEXT UNIQUE NOT NULL,enabled INTEGER NOT NULL)')
            c.execute("INSERT INTO research_feeds VALUES('topic','UN News','geopolitics','https://example.test/topic.xml',0)")
        self.s.source('feed:AVGO','Broadcom','ok','Last successful check.',True)
        self.s.source('feed:AVGO','Broadcom','error','Earlier 403 denial.')
        self.s.source('researchfeed:topic','UN News','error','Earlier timeout.')
        before={row['id']:row for row in self.s.rows("SELECT id,status,message,last_success,last_attempt FROM sources WHERE id IN ('feed:AVGO','researchfeed:topic')")}

        self.c.reconcile_disabled_feeds()
        after={row['id']:row for row in self.s.rows("SELECT id,status,message,last_success,last_attempt FROM sources WHERE id IN ('feed:AVGO','researchfeed:topic')")}

        for source_id,old in before.items():
            self.assertEqual(after[source_id]['status'],'paused')
            self.assertIn('This feed is disabled',after[source_id]['message'])
            self.assertIn(old['message'],after[source_id]['message'])
            self.assertEqual(after[source_id]['last_attempt'],old['last_attempt'])
            self.assertEqual(after[source_id]['last_success'],old['last_success'])

class ApiCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.app=App(cls.tmp.name,network=False);cls.server=ThreadingHTTPServer(('127.0.0.1',0),Handler);cls.server.app=cls.app
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start();cls.base=f'http://127.0.0.1:{cls.server.server_port}'
    @classmethod
    def tearDownClass(cls):cls.server.shutdown();cls.app.close();cls.server.server_close();cls.tmp.cleanup()
    def call(self,path,body=None,token=None,origin=None,method=None):
        h={}
        if body is not None:h['Content-Type']='application/json'
        if token:h['Authorization']='Bearer '+token
        if origin:h['Origin']=origin
        req=urllib.request.Request(self.base+path,data=json.dumps(body).encode() if body is not None else None,headers=h,method=method)
        try:
            with urllib.request.urlopen(req,timeout=5) as r:return r.status,json.load(r)
        except urllib.error.HTTPError as e:return e.code,json.load(e)
    def test_unauthenticated_state_rejected(self):self.assertEqual(self.call('/api/state')[0],401)
    def test_public_health_exposes_reader_version_for_launcher_update_checks(self):
        handler=Handler.__new__(Handler)
        handler.path='/api/health'
        handler.server=SimpleNamespace(app=SimpleNamespace(network=False))
        response={}
        handler.send=lambda code,payload:response.update(code=code,payload=payload)
        Handler.do_GET(handler)
        self.assertEqual(response['code'],200)
        health=response['payload']
        self.assertTrue(health['ok'])
        self.assertEqual(health['version'],'0.3.0')
        self.assertEqual(health['api_revision'],2)
        self.assertEqual(health['article_reader_version'],ARTICLE_TEXT_VERSION)
    def test_local_session_and_state(self):
        code,d=self.call('/api/local-session',{});self.assertEqual(code,200);code,s=self.call('/api/state',token=d['token']);self.assertEqual(code,200);self.assertIn('instruments',s)
    def test_untrusted_origin_rejected(self):self.assertEqual(self.call('/api/local-session',{},origin='https://evil.example')[0],403)
    def test_bad_login_and_logout(self):
        self.assertEqual(self.call('/api/login',{'key':'bad'})[0],401)
        token=self.call('/api/login',{'key':self.app.secret})[1]['token'];self.assertEqual(self.call('/api/logout',{},token=token)[0],200);self.assertEqual(self.call('/api/state',token=token)[0],401)
    def test_export_has_no_sessions_or_keys(self):
        token=self.call('/api/local-session',{})[1]['token'];code,s=self.call('/api/export',token=token);self.assertEqual(code,200);self.assertNotIn(self.app.secret,json.dumps(s));self.assertNotIn('sessions',s)
    def test_bad_rule_is_400(self):
        token=self.call('/api/local-session',{})[1]['token'];code,_=self.call('/api/rules',{'kind':'bad'},token);self.assertEqual(code,400)

if __name__=='__main__':unittest.main()

class ResearchApiCase(unittest.TestCase):
    setUpClass=classmethod(ApiCase.setUpClass.__func__)
    tearDownClass=classmethod(ApiCase.tearDownClass.__func__)
    call=ApiCase.call
    def test_research_requires_auth(self):
        self.assertEqual(self.call('/api/research')[0],401)
        self.assertEqual(self.call('/api/research/run',{'id':'briefing'})[0],401)
    def test_saved_lead_search_is_authenticated_and_validated(self):
        path='/api/research/discovery/archive-search'
        self.assertEqual(self.call(path+'?q=NVDA')[0],401)
        token=self.call('/api/local-session',{})[1]['token']
        self.assertEqual(self.call(path,token=token)[0],400)
        self.assertEqual(self.call(path+'?q=one&q=two',token=token)[0],400)
        code,result=self.call(path+'?q=NVDA',token=token)
        self.assertEqual(code,200)
        self.assertEqual(result['query'],'NVDA')
        self.assertIn('items',result)
    def test_news_reading_api_requires_auth_and_filters_saved_state(self):
        event={'id':'reading-api-test','symbol':'NVDA','kind':'news','title':'Reading API fixture','summary':'An issuer excerpt.','url':'https://example.com/story','published_at':now(),'occurs_at':None,'source':'Fixture'}
        self.app.store.ingest_event(event,notify=False)
        self.assertEqual(self.call('/api/research/news/reading',{'id':event['id'],'action':'unread'})[0],401)
        token=self.call('/api/local-session',{})[1]['token']
        code,archive=self.call('/api/research/news?q=Reading%20API%20fixture',token=token)
        self.assertEqual(code,200);item=archive['items'][0]
        code,result=self.call('/api/research/news/reading',{'id':event['id'],'action':'read','read_version':item['read_version']},token)
        self.assertEqual(code,200);self.assertTrue(result['result']['read_at'])
        code,read=self.call('/api/research/news?reading=read&q=Reading%20API%20fixture',token=token)
        self.assertEqual((code,read['total']),(200,1))
        with self.app.store.db() as c:
            c.execute('INSERT INTO publisher_article_access VALUES(?,?,?,?,?,?)',('company',event['id'],event['url'],'blocked','Publisher restricted access',now()))
        code,blocked=self.call('/api/research/news?page_access=blocked&q=Reading%20API%20fixture',token=token)
        self.assertEqual((code,blocked['total']),(200,1))
        self.assertEqual(blocked['items'][0]['publisher_page_status'],'blocked')
        self.assertEqual(blocked['items'][0]['publisher_page_message'],'Publisher restricted access')
        self.assertEqual(self.call('/api/research/news/reading',{'id':event['id'],'action':'unread'},token)[0],200)
    def test_article_reader_requires_auth_and_uses_saved_source(self):
        event={'id':'reader-api-test','symbol':'NVDA','kind':'news','title':'Reader API fixture','summary':'Saved excerpt','url':'https://example.com/reader','published_at':now(),'occurs_at':None,'source':'Fixture'}
        self.app.store.ingest_event(event,notify=False)
        payload={'id':event['id'],'origin':'company','url':'https://unrelated.example/'}
        self.assertEqual(self.call('/api/research/article/read',payload)[0],401)
        self.assertEqual(self.call('/api/research/article/job',payload)[0],401)
        token=self.call('/api/local-session',{})[1]['token']
        with patch('backend.research.engine.read_public_article',return_value={'status':'available','text':'Public source text','url':event['url']}) as reader:
            code,result=self.call('/api/research/article/read',payload,token)
        self.assertEqual(code,200);self.assertEqual(result['result']['text'],'Public source text');self.assertEqual(reader.call_args.args[0],event['url'])
        code,result=self.call('/api/research/article/job',payload,token)
        self.assertEqual(code,200);self.assertIsNone(result['result']['job'])
    def test_reflexio_bridge_is_read_only_and_requires_folio_session(self):
        with patch('backend.server.reflexio_bridge.status', return_value={'state':'ready','worker_available':True,'runs':[]}):
            self.assertEqual(self.call('/api/integrations/reflexio')[0],401)
            token=self.call('/api/local-session',{})[1]['token']
            code,result=self.call('/api/integrations/reflexio',token=token)
            self.assertEqual(code,200);self.assertEqual(result['state'],'ready')
    def test_reflexio_report_identifier_is_validated_before_fetch(self):
        from backend.reflexio_bridge import report
        with patch('backend.reflexio_bridge._get_json') as get_json:
            with self.assertRaises(ValueError):report('../../v1/runs')
            get_json.assert_not_called()
    def test_research_report_round_trip(self):
        token=self.call('/api/local-session',{})[1]['token'];code,s=self.call('/api/research',token=token);self.assertEqual(code,200);self.assertEqual(len(s['schedules']),16)
        code,r=self.call('/api/research/run',{'id':'briefing'},token);self.assertEqual(code,200)
        code,md=self.call('/api/research/report/'+r['result'],token=token);self.assertEqual(code,200);self.assertIn('Coverage gaps',md['markdown']);self.assertIn('does not establish',md['markdown'])
    def test_bad_pdf_no_document_created(self):
        token=self.call('/api/local-session',{})[1]['token'];self.assertEqual(self.call('/api/research/document/pdf',{'title':'bad','content':'not base64'},token)[0],400)
    def test_pdf_blank_rejected(self):
        import base64,io
        from pypdf import PdfWriter
        writer=PdfWriter();writer.add_blank_page(width=100,height=100);output=io.BytesIO();writer.write(output)
        token=self.call('/api/local-session',{})[1]['token'];self.assertEqual(self.call('/api/research/document/pdf',{'title':'blank','content':base64.b64encode(output.getvalue()).decode()},token)[0],400)
    def test_pdf_text_saved_with_source(self):
        import base64,io
        from pypdf import PdfWriter
        from pypdf.generic import DictionaryObject,NameObject,DecodedStreamObject
        writer=PdfWriter();page=writer.add_blank_page(width=300,height=300)
        font=DictionaryObject({NameObject('/Type'):NameObject('/Font'),NameObject('/Subtype'):NameObject('/Type1'),NameObject('/BaseFont'):NameObject('/Helvetica')})
        page[NameObject('/Resources')]=DictionaryObject({NameObject('/Font'):DictionaryObject({NameObject('/F1'):writer._add_object(font)})})
        stream=DecodedStreamObject();stream.set_data(b'BT /F1 12 Tf 20 250 Td (TEST FIXTURE: Revenue rose 10 percent. Guidance unchanged.) Tj ET');page[NameObject('/Contents')]=writer._add_object(stream)
        output=io.BytesIO();writer.write(output);token=self.call('/api/local-session',{})[1]['token']
        code,r=self.call('/api/research/document/pdf',{'title':'PDF fixture','url':'https://example.com/source','content':base64.b64encode(output.getvalue()).decode()},token);self.assertEqual(code,200)
        saved=self.app.store.rows('SELECT body,url FROM research_documents WHERE id=?',(r['result'],))[0];self.assertIn('Revenue rose',saved['body']);self.assertEqual(saved['url'],'https://example.com/source')

class RefreshRouteCase(unittest.TestCase):
    def test_refresh_reports_whether_source_check_was_requested(self):
        collector=Collector(object());collector.last_sec=collector.last_feeds=collector.last_calendar=1
        handler=Handler.__new__(Handler)
        handler.server=SimpleNamespace(app=SimpleNamespace(store=object(),collector=collector))
        handler.headers={};handler.path='/api/refresh'
        handler.origin_allowed=Mock(return_value=True);handler.authorized=Mock(return_value=True)
        handler.body=Mock(return_value={});handler.send=Mock()
        Handler.do_POST(handler)
        self.assertEqual((collector.last_sec,collector.last_feeds,collector.last_calendar),(0,0,0))
        self.assertTrue(collector.wake.is_set())
        handler.send.assert_called_once_with(200,{'ok':True,'result':True})
        handler.send.reset_mock();collector.source_cycle_active=True
        Handler.do_POST(handler)
        handler.send.assert_called_once_with(200,{'ok':True,'result':False})

class ResearchEventJobsRouteCase(unittest.TestCase):
    def test_calendar_event_jobs_route_is_authenticated_and_compact(self):
        research=SimpleNamespace(event_jobs=Mock(return_value={'jobs':[{'id':'earnings-event:fixture','result':{'evidence':[{'id':'source','url':'https://example.com'}]}}]}))
        handler=Handler.__new__(Handler)
        handler.server=SimpleNamespace(app=SimpleNamespace(store=object(),research=research))
        handler.headers={};handler.path='/api/research/event-jobs'
        handler.origin_allowed=Mock(return_value=True);handler.authorized=Mock(return_value=True);handler.send=Mock()
        Handler.do_GET(handler)
        handler.origin_allowed.assert_called_once();handler.authorized.assert_called_once()
        research.event_jobs.assert_called_once_with()
        handler.send.assert_called_once_with(200,{'jobs':[{'id':'earnings-event:fixture','result':{'evidence':[{'id':'source','url':'https://example.com'}]}}]})

class StartupBriefingRouteCase(unittest.TestCase):
    def test_startup_briefing_route_is_authenticated_and_returns_refresh_status(self):
        result={'created':True,'reason':'new-source-evidence','run_id':'briefing-fixture'}
        research=SimpleNamespace(post=Mock(return_value=result))
        handler=Handler.__new__(Handler)
        handler.server=SimpleNamespace(app=SimpleNamespace(store=object(),research=research,collector=SimpleNamespace(wake=SimpleNamespace(set=Mock()))))
        handler.headers={};handler.path='/api/research/startup-briefing'
        handler.origin_allowed=Mock(return_value=True);handler.authorized=Mock(return_value=True)
        handler.body=Mock(return_value={});handler.send=Mock()
        Handler.do_POST(handler)
        handler.origin_allowed.assert_called_once();handler.authorized.assert_called_once()
        research.post.assert_called_once_with('startup-briefing',{})
        handler.send.assert_called_once_with(200,{'ok':True,'result':result})

class ProviderKeyApiCase(unittest.TestCase):
    setUpClass=classmethod(ApiCase.setUpClass.__func__)
    tearDownClass=classmethod(ApiCase.tearDownClass.__func__)
    call=ApiCase.call
    def test_key_requires_authentication(self):
        self.assertEqual(self.call('/api/connections/market',{'key':'fixture-provider-key-123'})[0],401)
    def test_key_never_returned_in_state_export_or_research(self):
        secret='fixture-provider-key-123';token=self.call('/api/local-session',{})[1]['token']
        code,result=self.call('/api/connections/market',{'key':secret},token);self.assertEqual(code,200);self.assertNotIn(secret,json.dumps(result));self.assertEqual(self.app.collector.key,secret)
        for path in ['/api/state','/api/research','/api/export']:
            code,result=self.call(path,token=token);self.assertEqual(code,200);self.assertNotIn(secret,json.dumps(result))
        self.assertTrue(self.call('/api/state',token=token)[1]['connections']['market_key_configured'])
    def test_alpaca_key_schedules_live_quotes_and_daily_history(self):
        token=self.call('/api/local-session',{})[1]['token'];self.app.collector.next_price=123;self.app.collector.last_live=123
        code,result=self.call('/api/connections/alpaca',{'key_id':'fixture-key-id','secret_key':'fixture-secret-key'},token)
        self.assertEqual(code,200);self.assertNotIn('fixture-secret-key',json.dumps(result));self.assertEqual(self.app.collector.next_price,0);self.assertEqual(self.app.collector.last_live,0);self.assertTrue(self.app.collector.wake.is_set())
