import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from backend.research.news_clusters import cluster_headlines
from backend.research.engine import Research
from backend.store import Store, UTC
from backend.server import Handler


BASE = dt.datetime(2026, 11, 24, 15, tzinfo=dt.timezone.utc)


def story(id, title, *, hours=0, symbol='', theme='AI infrastructure, data centers & power', domain='one.example', source='Publisher'):
    return {
        'id': id,
        'title': title,
        'text': 'The companies described new accelerator servers and data center capacity investments.',
        'url': f'https://{domain}/{id}',
        'source': source,
        'published_at': (BASE - dt.timedelta(hours=hours)).isoformat(),
        'activity_at': (BASE - dt.timedelta(hours=hours)).isoformat(),
        'symbol': symbol,
        'industry_themes': [theme],
    }


class NewsClusterTests(unittest.TestCase):
    def test_groups_cross_publisher_coverage_and_keeps_ticker_theme_and_caveat(self):
        items = [
            story('a', 'AI data center accelerator server capacity investment expands', symbol='NVDA'),
            story('b', 'Accelerator server capacity investment expands at AI data centers', hours=4, symbol='NVDA', domain='two.example', source='Research feed'),
        ]
        clusters = cluster_headlines(items)
        self.assertEqual(len(clusters), 1)
        cluster = clusters[0]
        self.assertEqual(cluster['story_count'], 2)
        self.assertEqual(cluster['publisher_domains'], ['one.example', 'two.example'])
        self.assertEqual(cluster['symbols'], ['NVDA'])
        self.assertIn('does not establish independent reporting', cluster['coverage_note'])

    def test_exact_canonical_url_is_not_counted_as_two_articles(self):
        items = [
            {**story('a', 'First saved headline', symbol='AMD'), 'url': 'https://one.example/story?id=9&utm_source=folio#top'},
            {**story('b', 'Updated saved headline', hours=100, symbol='AMD'), 'url': 'https://www.one.example/story?utm_medium=email&id=9'},
        ]
        self.assertEqual(cluster_headlines(items), [], 'One canonical article must not inflate the article count')

    def test_duplicate_article_keeps_all_tickers_in_cross_source_group(self):
        items = [
            {**story('a', 'AI data center accelerator server capacity investment expands', symbol='NVDA'), 'url':'https://one.example/article'},
            {**story('b', 'AI data center accelerator server capacity investment expands', symbol='MSFT'), 'url':'https://www.one.example/article?utm_source=test'},
            story('c', 'Accelerator server capacity investment expands at AI data centers', symbol='NVDA', domain='two.example'),
        ]
        group = cluster_headlines(items)[0]
        self.assertEqual(group['story_count'], 2)
        self.assertEqual(group['symbols'], ['MSFT','NVDA'])
        self.assertEqual(items[0]['symbol'], 'NVDA')

    def test_storyline_search_finds_a_duplicate_record_source_label(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Store(Path(directory) / 'folio.sqlite3')
            research = Research(store)
            stamp = dt.datetime.now(UTC).isoformat()
            with store.db() as connection:
                for ident, symbol, source, url in (
                    ('a', 'NVDA', 'Primary label', 'https://one.example/story'),
                    ('b', 'MSFT', 'Second label', 'https://one.example/story?utm_source=copy'),
                    ('c', 'NVDA', 'Other publisher', 'https://two.example/story'),
                ):
                    connection.execute('INSERT INTO events VALUES(?,?,?,?,?,?,?,?,?)',
                        (ident,symbol,'news','Accelerator server capacity investment expands at AI data centers',
                         url,stamp,None,source,'The accelerator server capacity investment expands at AI data centers.'))
            result = research.saved_storylines(days=7,query='Primary label')
            self.assertEqual(len(result['items']),1)
            self.assertEqual(result['items'][0]['story_count'],2)
            self.assertEqual(result['items'][0]['symbols'],['MSFT','NVDA'])
            self.assertIn('Primary label',result['items'][0]['source_labels'])
            self.assertNotIn('Primary label',[item['source'] for item in result['items'][0]['items']])

    def test_does_not_group_unrelated_company_events_from_a_shared_broad_theme(self):
        items = [
            story('a', 'Company announces data center financing for an expansion project', symbol='NVDA'),
            story('b', 'Company reports equipment delivery schedule changes after inspection', hours=1, symbol='AMD', domain='two.example'),
        ]
        self.assertEqual(cluster_headlines(items), [])

    def test_distinct_groups_with_same_common_words_get_distinct_ids(self):
        common='alpha bravo charlie delta echo foxtrot golf hotel'
        a=common+' indigo juniper kestrel lemon mango nectarine orange papaya'
        b=common+' quartz river sapphire topaz umber violet willow xenon'
        clusters=cluster_headlines([
            story('a',a,symbol='NVDA',domain='one.example'),
            story('b',a,symbol='NVDA',domain='two.example'),
            story('c',b,symbol='NVDA',domain='three.example'),
            story('d',b,symbol='NVDA',domain='four.example'),
        ])
        self.assertEqual(len(clusters),2)
        self.assertEqual(len({group['id'] for group in clusters}),2)

    def test_rejects_text_matches_outside_the_72_hour_window(self):
        items = [
            story('a', 'Accelerator server capacity investment expands at AI data centers', symbol='NVDA'),
            story('b', 'AI data center accelerator server capacity investment expands', hours=80, symbol='NVDA', domain='two.example'),
        ]
        self.assertEqual(cluster_headlines(items), [])

    def test_component_cannot_grow_through_a_chain_past_the_72_hour_window(self):
        items = [
            story('a', 'Accelerator server capacity investment expands at AI data centers', hours=0, symbol='NVDA', domain='one.example'),
            story('b', 'Accelerator server capacity investment expands at AI data centers', hours=60, symbol='NVDA', domain='two.example'),
            story('c', 'Accelerator server capacity investment expands at AI data centers', hours=120, symbol='NVDA', domain='three.example'),
        ]
        clusters = cluster_headlines(items)
        self.assertEqual([cluster['story_count'] for cluster in clusters], [2])

    def test_marks_wire_attribution_as_a_signal_not_independent_confirmation(self):
        items = [
            story('a', 'AI data center accelerator server capacity investment expands', symbol='NVDA', source='Reuters'),
            story('b', 'Accelerator server capacity investment expands at AI data centers', hours=4, symbol='NVDA', domain='two.example'),
        ]
        cluster = cluster_headlines(items)[0]
        self.assertIn('Reuters', cluster['syndication_services'])
        self.assertIn('Check original attribution', cluster['coverage_note'])

    def test_single_source_items_are_left_in_the_regular_headline_list(self):
        self.assertEqual(cluster_headlines([story('a', 'One story about AI compute and data center capacity')]), [])

    def test_current_archive_groups_company_and_market_records(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Store(Path(directory) / 'folio.sqlite3')
            research = Research(store)
            stamp = dt.datetime.now(UTC).isoformat()
            with store.db() as c:
                c.execute('INSERT INTO events VALUES(?,?,?,?,?,?,?,?,?)',
                    ('company:1','NVDA','news','AI data center accelerator server capacity investment expands',
                     'https://one.example/story',stamp,None,'Publisher A',
                     'The companies described new accelerator servers and data center capacity investments.'))
                body={'title':'Accelerator server capacity investment expands at AI data centers',
                      'text':'The companies described new accelerator servers and data center capacity investments.',
                      'url':'https://two.example/story','source':'Publisher B','symbol':'','published_at':stamp}
                c.execute('INSERT INTO research_evidence VALUES(?,?,?,?)',('rss:market','news',json.dumps(body),stamp))
                c.execute('INSERT INTO events VALUES(?,?,?,?,?,?,?,?,?)',
                    ('bad:date','NVDA','news','Undated accelerator news','https://bad.example/story',
                     stamp[:19],None,'Publisher C','No timezone was recorded.'))
            result=research.saved_storylines(days=7,query='accelerator')
            self.assertEqual(result['scanned'],2)
            self.assertEqual(result['invalid_dates'],1)
            self.assertEqual(len(result['items']),1)
            self.assertEqual({item['origin'] for item in result['items'][0]['items']},{'company','market'})
            source_search=research.saved_storylines(days=7,query='Publisher A')
            self.assertEqual(len(source_search['items']),1)
            self.assertEqual({item['source'] for item in source_search['items'][0]['items']},{'Publisher A','Publisher B'})
            self.assertFalse(result['truncated'])
            selected=research.saved_storylines(days=7,symbol='NVDA')
            self.assertEqual(len(selected['items']),1)
            self.assertEqual({item['origin'] for item in selected['items'][0]['items']},{'company','market'})
            self.assertEqual(research.saved_storylines(days=7,scope='market')['scanned'],1)
            self.assertEqual(research.saved_storylines(days=7,scope='company')['scanned'],1)
            self.assertEqual(research.saved_storylines(days=7,symbol='AMD')['items'],[])
            with self.assertRaises(ValueError):research.saved_storylines(scope='invalid')
            with self.assertRaises(ValueError):research.saved_storylines(symbol='NVDA%')

    def test_company_filter_can_find_explicit_name_in_unsymbolized_stories(self):
        with tempfile.TemporaryDirectory() as directory:
            store=Store(Path(directory)/'folio.sqlite3');research=Research(store)
            store.save_instrument({'symbol':'EXMP','name':'Example Therapeutics','verified':True,'groups':[]})
            stamp=dt.datetime.now(UTC).isoformat()
            with store.db() as c:
                for index in range(2):
                    body={'title':'Example Therapeutics reports expanded data center accelerator capacity',
                          'text':'Example Therapeutics describes the accelerator capacity expansion.',
                          'url':f'https://source{index}.example/story','source':f'Source {index}',
                          'symbol':'','published_at':stamp}
                    c.execute('INSERT INTO research_evidence VALUES(?,?,?,?)',(f'rss:{index}','news',json.dumps(body),stamp))
            found=research.saved_storylines(days=7,symbol='EXMP')
            self.assertEqual(len(found['items']),1)
            self.assertTrue(found['items'][0]['matched_by_text'])
            self.assertEqual(store.rows('SELECT COUNT(*) AS n FROM events')[0]['n'],0)

    def test_individual_market_mentions_find_names_without_archive_writes(self):
        with tempfile.TemporaryDirectory() as directory:
            store=Store(Path(directory)/'folio.sqlite3');research=Research(store)
            store.save_instrument({'symbol':'EXMP','name':'Example Therapeutics','verified':True,'groups':[]})
            stamp=dt.datetime.now(UTC).isoformat()
            body={'id':'rss:test','title':'Example Therapeutics releases update','text':'A public report.',
                  'url':'https://one.example/story','source':'Publisher','symbol':'','published_at':stamp}
            with store.db() as c:c.execute('INSERT INTO research_evidence VALUES(?,?,?,?)',('rss:test','news',json.dumps(body),stamp))
            result=research.saved_market_mentions('EXMP')
            self.assertEqual(result['matches'],1)
            self.assertEqual(result['items'][0]['id'],'rss:test')
            self.assertEqual(store.rows('SELECT COUNT(*) AS n FROM events')[0]['n'],0)
            with self.assertRaises(ValueError):research.saved_market_mentions('NOT-TRACKED')


if __name__ == '__main__':
    unittest.main()
