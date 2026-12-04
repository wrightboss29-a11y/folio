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
        item = {'title': 'Zed earnings', 'summary': 'Zed will report on January 20, 2027 at 8:75 a.m. ET.',
                'published_at': '2026-12-01T12:00:00+00:00'}
        event = announced_earnings_event(item)
        if event:
            self.assertIn('(date only)', event['source'])

    def test_news_events_survive_null_fields(self):
        self.assertEqual(news_events({'results': None}, 'AAA'), [])
        self.assertEqual(news_events({'results': [{'tickers': None}, 'x', {'tickers': ['AAA'], 'article_url': ''}]}, 'AAA'), [])


if __name__ == '__main__':
    unittest.main()
