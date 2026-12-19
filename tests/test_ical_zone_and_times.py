import datetime as dt
import unittest
from backend.providers import bls_schedule_events, announced_earnings_event, news_events
from backend.store import UTC

ICS = ("BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nUID:a1\r\nSUMMARY:Consumer Price Index\r\n"
       "DTSTART;TZID=US-Eastern:20260612T083000\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n")


class IcalZoneAndTimeTests(unittest.TestCase):
    def test_bls_us_eastern_tzid_is_kept(self):
        events = bls_schedule_events(ICS, dt.datetime(2026, 6, 1, tzinfo=UTC))
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]['occurs_at'][:16], '2026-06-12T12:30')  # 08:30 EDT

    def test_unknown_tzid_is_still_refused(self):
        bad = ICS.replace('US-Eastern', 'Mars/Base')
        self.assertEqual(bls_schedule_events(bad, dt.datetime(2026, 6, 1, tzinfo=UTC)), [])

    def test_bad_minute_means_date_only_not_a_crash(self):
        now = dt.datetime.now(UTC)
        day = (now + dt.timedelta(days=30)).strftime('%B %d, %Y').replace(' 0', ' ')
        item = {'title': 'Zed earnings', 'summary': f'Zed will report on {day} at 8:75 a.m. ET.',
                'published_at': now.isoformat()}
        event = announced_earnings_event(item)
        self.assertIsNotNone(event)
        self.assertIn('(date only)', event['source'])

    def test_news_events_survive_null_fields(self):
        self.assertEqual(news_events({'results': None}, 'AAA'), [])
        self.assertEqual(news_events({'results': [{'tickers': None}, 'x', {'tickers': ['AAA'], 'article_url': ''}]}, 'AAA'), [])


class TreasuryCsvTests(unittest.TestCase):
    CSV = ('Date,"1 Mo","3 Mo","6 Mo","1 Yr","2 Yr","5 Yr","10 Yr","30 Yr"\n'
           '12/03/2026,4.29,4.34,4.52,4.71,4.86,4.92,5.08,5.42\n'
           '12/02/2026,4.29,4.33,4.52,4.72,4.86,4.91,5.07,5.42\n')

    def test_official_csv_is_read_like_the_old_table(self):
        from backend.providers import treasury_yield_curve_rows
        rows = treasury_yield_curve_rows(self.CSV.encode())
        self.assertEqual([r['date'].isoformat() for r in rows], ['2026-12-02', '2026-12-03'])
        self.assertEqual(rows[-1]['rates']['10-year'], 5.08)

    def test_empty_javascript_page_gives_no_rows(self):
        from backend.providers import treasury_yield_curve_rows
        self.assertEqual(treasury_yield_curve_rows('<table><tbody data-dfu-textview-table-body></tbody></table>'), [])


class FomcCrossMonthTests(unittest.TestCase):
    PAGE = ('<a href="#x">2027</a>'
            '<div class="fomc-meeting__month"><strong>January</strong></div><div class="fomc-meeting__date">26-27</div>'
            '<div class="fomc-meeting__month"><strong>Jan/Feb</strong></div><div class="fomc-meeting__date">31-1</div>'
            '<div class="fomc-meeting__month"><strong>Dec</strong></div><div class="fomc-meeting__date">14-15</div>')

    def test_cross_month_meeting_is_kept(self):
        from backend.providers import fomc_schedule_events
        titles = [e['title'] for e in fomc_schedule_events(self.PAGE, dt.datetime(2027, 1, 1, tzinfo=UTC))]
        self.assertIn('FOMC meeting · January 26–27, 2027', titles)
        self.assertIn('FOMC meeting · January 31–February 1, 2027', titles)
        self.assertIn('FOMC meeting · December 14–15, 2027', titles)


class JavascriptShellTests(unittest.TestCase):
    def test_amazon_and_reddit_shells_are_reported_not_treated_as_empty(self):
        from backend.providers import amazon_upcoming_event_links, reddit_calendar_events
        amazon = ('<h1>Upcoming Events:</h1><div class="module_container--content-upcoming"></div>'
                  "<script>$('.module-event-latest').events({apiKey: Q4ApiKey});</script><h1>Past Events:</h1>")
        with self.assertRaisesRegex(ValueError, 'JavaScript'):
            amazon_upcoming_event_links(amazon)
        reddit = ('<h2>Upcoming Events</h2><div class="evergreen-event-content"></div>'
                  '<span>Select year: Loading...</span><h2>Past Events</h2>')
        with self.assertRaisesRegex(ValueError, 'JavaScript'):
            reddit_calendar_events(reddit)
        self.assertEqual(amazon_upcoming_event_links(
            '<h1>Upcoming Events:</h1><a href="/events/event-details/x">x</a><h1>Past Events:</h1>'),
            ['https://ir.aboutamazon.com/events/event-details/x'])


class DcDateFeedTests(unittest.TestCase):
    def test_item_with_only_dc_date_is_kept(self):
        from backend.providers import feed_events
        xml = ('<rss xmlns:dc="http://purl.org/dc/elements/1.1/"><channel><item><title>Hello</title>'
               '<link>https://example.com/a</link><dc:date>2026-06-01T10:00:00Z</dc:date></item></channel></rss>')
        events = feed_events(xml.encode(), 'AAOI', 'Test feed')
        self.assertEqual(len(events), 1)


class FomcYearRolloverTests(unittest.TestCase):
    def test_december_january_meeting_and_malformed_single_month_cell(self):
        from backend.providers import fomc_schedule_events
        cell = lambda month, days: (f'<div class="fomc-meeting__month"><strong>{month}</strong></div>'
                                    f'<div class="fomc-meeting__date">{days}</div>')
        moment = dt.datetime(2027, 12, 1, tzinfo=UTC)
        ok = fomc_schedule_events('<a href="#x">2027</a>' + cell('Dec/Jan', '30-1'), moment)
        self.assertEqual([e['title'] for e in ok], ['FOMC meeting · December 30–January 1, 2028'])
        self.assertEqual(fomc_schedule_events('<a href="#x">2027</a>' + cell('Dec', '30-1'), moment), [])


class TreasuryPartialFetchTests(unittest.TestCase):
    def test_good_csv_is_kept_when_the_prior_year_fetch_fails(self):
        import pathlib, tempfile
        from unittest.mock import patch
        from backend.providers import Collector
        from backend.store import Store
        store = Store(pathlib.Path(tempfile.mkdtemp()) / 't.sqlite3')
        with store.db() as c:
            c.execute('CREATE TABLE research_evidence(id TEXT PRIMARY KEY,kind TEXT NOT NULL,body TEXT NOT NULL,imported_at TEXT NOT NULL)')
        moment = dt.datetime(2027, 1, 4, 15, tzinfo=UTC)
        csv = ('Date,"3 Mo","6 Mo","1 Yr","2 Yr","5 Yr","10 Yr","30 Yr"\n'
               '01/04/2027,4.3,4.5,4.7,4.8,4.9,5.0,5.4\n')
        def fake_fetch(url, *a, **k):
            if '/2027/' in url:
                return csv.encode()
            raise OSError('prior year unavailable')
        with patch('backend.providers.fetch', side_effect=fake_fetch):
            evidence = Collector(store).poll_treasury_yields(moment)
        self.assertEqual(evidence['id'], 'treasury:yield-curve:2027-01-04')


if __name__ == '__main__':
    unittest.main()
