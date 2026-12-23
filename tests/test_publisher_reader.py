import importlib.util
import json
import unittest
from unittest.mock import Mock, patch

from backend.providers import public_url
from backend.publisher_reader import MAX_ARTICLE_CHARS, Page, RobotsPolicyCache, extract_article, read_public_article, read_roundup_article, _roundup_story_target, fetch_page, _PinnedHTTPSConnection, _trafilatura_article_text


def sample_story():
    paragraphs=''.join('<p>The company described update '+str(index)+' with dates, operating milestones, customer context, and next steps for the program. '+('Additional company details support the reported operational change. ' * 2)+'</p>' for index in range(5))
    return ('<!doctype html><html><head><title>Company update</title></head><body>'
            '<nav><p>Navigation must not be included in the article text.</p></nav>'
            '<main><article><h1>Company update</h1><div class="article-body">' + paragraphs +
            '</div><div class="related-stories"><p>Related story teaser must be omitted.</p></div></article></main>'
            '<footer><p>Footer text must be omitted.</p></footer></body></html>').encode()


class PublisherReaderTests(unittest.TestCase):
    def test_roundup_matches_only_the_saved_headline_card(self):
        headline='DNI Jay Clayton says Americans should prepare for bumps in the road as systems are upgraded for the AI age'
        page=('''<div id="9i1"><a href="https://www.cnbc.com/2026/11/22/jay-clayton.html">'''
              +headline+'''</a><a href="https://www.bloomberg.com/news/other">More coverage from Bloomberg</a></div>
              <div id="10i1"><a href="https://www.nytimes.com/2026/11/22/technology/ai.html">Jensen Huang says the AI buildout is only beginning</a></div>''').encode()
        result=_roundup_story_target('https://www.techmeme.com/261122/p11#a261122p11',page,headline)
        self.assertEqual(result['url'],'https://www.cnbc.com/2026/11/22/jay-clayton.html')
        self.assertEqual(result['publisher'],'cnbc.com')

    def test_roundup_fails_closed_when_two_publishers_match_the_headline(self):
        headline='DNI Jay Clayton warns Americans to prepare for changes during the AI age'
        page=(f'<div id="9i1"><a href="https://www.cnbc.com/story">{headline}</a></div>'
              f'<div id="10i1"><a href="https://www.reuters.com/story">{headline}</a></div>').encode()
        self.assertIsNone(_roundup_story_target('https://www.techmeme.com/261122/p11',page,headline))

    def test_roundup_reader_checks_source_rules_then_reads_exact_public_link(self):
        headline='DNI Jay Clayton says Americans should prepare for bumps in the road as systems are upgraded for the AI age'
        article=sample_story()
        calls=[]
        def fetcher(url):
            calls.append(url)
            if url=='https://www.techmeme.com/robots.txt':return Page(200,'text/plain',url,b'User-agent: *\\nAllow: /\\n')
            if url=='https://www.techmeme.com/261122/p11':
                body=f'<div id="9i1"><a href="https://www.cnbc.com/story">{headline}</a></div>'.encode()
                return Page(200,'text/html',url,body)
            if url=='https://www.cnbc.com/robots.txt':return Page(200,'text/plain',url,b'User-agent: *\\nAllow: /\\n')
            if url=='https://www.cnbc.com/story':return Page(200,'text/html',url,article)
            raise AssertionError(f'unexpected request: {url}')
        cache=RobotsPolicyCache()
        with patch('backend.publisher_reader.resolve_public',side_effect=public_url):
            result=read_roundup_article('https://www.techmeme.com/261122/p11',headline,fetcher=fetcher,robots_cache=cache)
        self.assertEqual(result['status'],'available')
        self.assertEqual(result['resolved_source'],'cnbc.com')
        self.assertEqual(result['url'],'https://www.cnbc.com/story')
        self.assertIn('operating milestones',result['text'])
        self.assertIn('https://www.cnbc.com/robots.txt',calls)
        self.assertIn('https://www.cnbc.com/story',calls)

    def test_private_dns_answer_is_rejected_before_connection(self):
        addresses=[(2,1,6,'',('93.184.216.34',443)),(2,1,6,'',('127.0.0.1',443))]
        with patch('backend.publisher_reader.socket.getaddrinfo',return_value=addresses),patch('backend.publisher_reader._PinnedHTTPSConnection') as connection:
            with self.assertRaises(ValueError):fetch_page('https://example.com/story')
            connection.assert_not_called()

    def test_fetch_uses_checked_ip_and_original_host(self):
        response=Mock(status=200);response.getheaders.return_value=[('Content-Type','text/html')];response.getheader.return_value='text/html';response.read.return_value=b'<html>ok</html>'
        client=Mock();client.getresponse.return_value=response
        with patch('backend.publisher_reader._public_ip',return_value='93.184.216.34'),patch('backend.publisher_reader._PinnedHTTPSConnection',return_value=client) as connection:
            result=fetch_page('https://example.com/story?id=1')
        self.assertEqual(connection.call_args.args[:2],('example.com','93.184.216.34'))
        self.assertEqual(client.request.call_args.args[:2],('GET','/story?id=1'))
        self.assertEqual(result.status,200);client.close.assert_called_once()

    def test_tls_verifies_the_original_host_on_the_checked_socket(self):
        context=Mock();raw=Mock()
        with patch('backend.publisher_reader.socket.create_connection',return_value=raw) as connect:
            connection=_PinnedHTTPSConnection('example.com','93.184.216.34',context);connection.connect()
        connect.assert_called_once_with(('93.184.216.34',443),3.2)
        context.wrap_socket.assert_called_once_with(raw,server_hostname='example.com')
    def test_extracts_article_text_and_skips_navigation_related_items_and_footer(self):
        page=Page(200,'text/html','https://news.example/story',sample_story())
        result=extract_article(page,'Company update')
        self.assertEqual(result['status'],'available')
        self.assertIn('operating milestones',result['text'])
        self.assertNotIn('Navigation must not',result['text'])
        self.assertNotIn('Related story teaser',result['text'])
        self.assertNotIn('Footer text',result['text'])

    def test_skips_compound_publisher_related_modules_and_keeps_later_article_paragraphs(self):
        opening = 'The article reports the first verified detail about the company announcement. ' * 8
        continuation = 'The reporter then explains the project timeline and the company response. ' * 8
        raw = (f'<article><div class="RegularArticle-ArticleBody-5"><p>{opening}</p>'
               '<div class="RegularArticle-RelatedQuotes"><p>In this article: MSFT stock quote widget.</p></div>'
               '<div class="RegularArticle-RelatedContent-1"><h3>Read more related coverage</h3>'
               '<ul><li>Recommendation headline about an unrelated company.</li>'
               '<li>Another story card unrelated to the article.</li></ul></div>'
               f'<p>{continuation}</p></div></article>').encode()
        result = extract_article(Page(200, 'text/html', 'https://news.example/story', raw))
        self.assertEqual(result['status'], 'available')
        self.assertIn(opening.strip(), result['text'])
        self.assertIn(continuation.strip(), result['text'])
        self.assertNotIn('MSFT stock quote widget', result['text'])
        self.assertNotIn('Recommendation headline', result['text'])
        self.assertNotIn('Another story card', result['text'])

    @unittest.skipUnless(importlib.util.find_spec('trafilatura'), 'optional trafilatura extractor is not installed')
    def test_optional_extractor_receives_related_module_pruning_rule(self):
        with patch('trafilatura.extract', return_value='Readable article text.') as extractor:
            self.assertEqual(_trafilatura_article_text('<article><p>Readable article text.</p></article>'),
                             'Readable article text.')
        prune_xpath = extractor.call_args.kwargs['prune_xpath']
        self.assertIn('relatedcontent', prune_xpath)
        self.assertIn('relatedquote', prune_xpath)
        self.assertIn('recommendation', prune_xpath)

    def test_refuses_article_when_robots_disallows_it(self):
        calls=[]
        def fetcher(url):
            calls.append(url)
            if url.endswith('/robots.txt'):
                return Page(200,'text/plain',url,b'User-agent: FolioPersonalMonitor\nDisallow: /story\n')
            return Page(200,'text/html',url,sample_story())
        with patch('backend.publisher_reader.resolve_public',side_effect=public_url):
            result=read_public_article('https://news.example/story','Company update',fetcher)
        self.assertEqual(result['status'],'blocked')
        self.assertEqual(calls,['https://news.example/robots.txt'])

    def test_checks_robots_at_redirect_destination_before_fetching_that_page(self):
        calls=[]
        def fetcher(url):
            calls.append(url)
            if url=='https://news.example/robots.txt':return Page(200,'text/plain',url,b'User-agent: *\nAllow: /\n')
            if url=='https://news.example/story':return Page(301,'text/html',url,b'',{'Location':'https://publisher.example/story'})
            if url=='https://publisher.example/robots.txt':return Page(200,'text/plain',url,b'User-agent: FolioPersonalMonitor\nDisallow: /story\n')
            return Page(200,'text/html',url,sample_story())
        with patch('backend.publisher_reader.resolve_public',side_effect=public_url):
            result=read_public_article('https://news.example/story','Company update',fetcher)
        self.assertEqual(result['status'],'blocked')
        self.assertNotIn('https://publisher.example/story',calls)

    def test_prefers_article_body_over_longer_surrounding_content(self):
        body = 'The publisher reported a substantive company update. ' * 10
        surrounding = 'Promotional material unrelated to this article. ' * 25
        raw = f'<main><p>{surrounding}</p><article><div class="article-body"><p>{body}</p></div></article></main>'.encode()
        result = extract_article(Page(200, 'text/html', 'https://news.example/story', raw))
        self.assertEqual(result['text'], body.strip())

    def test_reads_all_body_sections_within_the_same_article(self):
        first = 'The first section reports the original announcement. ' * 9
        second = 'The second section reports responses from suppliers. ' * 9
        raw = (f'<main><article><div class="post-content"><p>{first}</p></div>'
               f'<div class="post-content"><p>{second}</p></div></article>'
               '<article><p>Unrelated story.</p></article></main>').encode()
        result = extract_article(Page(200, 'text/html', 'https://news.example/story', raw))
        self.assertEqual(result['text'], f'{first.strip()}\n\n{second.strip()}')

    def test_reads_wordpress_body_without_unmarked_navigation(self):
        body = 'The article reports a new development in semiconductor manufacturing. ' * 8
        raw = f'<ul><li>Home</li><li>Knowledge Center</li></ul><div class="post_cnt post_cnt_first_letter"><p>{body}</p></div>'.encode()
        result = extract_article(Page(200, 'text/html', 'https://news.example/story', raw))
        self.assertEqual(result['text'], body.strip())

    def test_optional_extractor_adds_missing_article_text_when_it_preserves_the_saved_body(self):
        from unittest.mock import patch
        first = 'The company announced a new manufacturing site and explained the investment schedule. ' * 8
        additional = 'The article also describes suppliers, hiring, and the construction milestones. ' * 8
        raw = f'<article><div class="article-body"><p>{first}</p></div></article>'.encode()
        alternate = f'{first.strip()}\n\n{additional.strip()}'
        with patch('backend.publisher_reader._trafilatura_article_text', return_value=alternate):
            result = extract_article(Page(200, 'text/html', 'https://news.example/story', raw))
        self.assertEqual(result['status'], 'available')
        self.assertIn(additional.strip(), result['text'])

    def test_optional_extractor_does_not_replace_article_with_unrelated_long_text(self):
        first = 'The company announced a new manufacturing site and explained the investment schedule. ' * 8
        unrelated = 'Weather updates and sports schedules appear on the homepage. ' * 20
        raw = f'<article><div class="article-body"><p>{first}</p></div></article>'.encode()
        with patch('backend.publisher_reader._trafilatura_article_text', return_value=unrelated):
            result = extract_article(Page(200, 'text/html', 'https://news.example/story', raw))
        self.assertEqual(result['text'], first.strip())

    def test_cnbc_article_body_layout_omits_widgets_and_keeps_later_paragraphs(self):
        opening = 'The article explains the service outage, its stated cause, and the affected systems. ' * 5
        continuation = 'A later paragraph describes the investigation, technical impact, and recovery plan. ' * 5
        raw = (f'<div id="RegularArticle-ArticleBody-5" class="ArticleBody-articleBody">'
               '<div class="RelatedQuotes-relatedQuotes"><p>In this article</p><li>MSFT</li></div>'
               f'<div class="group"><p>{opening}</p></div>'
               '<div class="group"><div id="RegularArticle-RelatedContent-1" '
               'class="RelatedContent-relatedContent"><h2>Read more coverage</h2>'
               '<ul><li>Unrelated company story one</li><li>Unrelated company story two</li></ul>'
               '</div></div>'
               f'<div class="group"><p>{continuation}</p></div></div>').encode()
        with patch('backend.publisher_reader._trafilatura_article_text', return_value=''):
            result = extract_article(Page(200, 'text/html', 'https://news.example/story', raw))
        self.assertEqual(result['status'], 'available')
        self.assertIn(opening.strip(), result['text'])
        self.assertIn(continuation.strip(), result['text'])
        self.assertNotIn('In this article', result['text'])
        self.assertNotIn('Unrelated company story', result['text'])

    def test_reads_legacy_charset_from_header_or_meta(self):
        paragraph = 'The company’s Paris office announced a €5 million investment. ' * 8
        cases = (
            ('<meta charset="utf-8">', {'content-type': 'text/html; charset=ISO-8859-1'}),
            ('<meta charset="windows-1252">', {}),
        )
        for meta, headers in cases:
            with self.subTest(headers=headers):
                raw = f'{meta}<article><p>{paragraph}</p></article>'.encode('cp1252')
                result = extract_article(Page(200, 'text/html', 'https://news.example/story', raw, headers))
                self.assertEqual(result['text'], paragraph.strip())

    def test_preserves_paragraphs_from_structured_article_text(self):
        opening = 'The company announced a new factory and described its schedule. ' * 5
        closing = 'The article explains which suppliers will participate. ' * 5
        data = {'@type': 'NewsArticle', 'isAccessibleForFree': True,
                'articleBody': f'<p>{opening}</p>\n<p>{closing}</p>'}
        raw = f'<script type="application/ld+json">{json.dumps(data)}</script>'.encode()
        result = extract_article(Page(200, 'text/html', 'https://news.example/story', raw))
        self.assertEqual(result['text'], f'{opening.strip()}\n\n{closing.strip()}')

    def test_uses_matching_public_structured_body_to_fill_missing_visible_paragraphs(self):
        visible = 'The company announced a new factory and described its schedule. ' * 8
        additional = 'The story also details supplier commitments, hiring plans, and construction milestones. ' * 8
        data = {'@type': 'NewsArticle', 'isAccessibleForFree': True,
                'articleBody': f'<p>{visible}</p><p>{additional}</p>'}
        raw = (f'<article><div class="article-body"><p>{visible}</p></div></article>'
               f'<script type="application/ld+json">{json.dumps(data)}</script>').encode()
        with patch('backend.publisher_reader._trafilatura_article_text', return_value=''):
            result = extract_article(Page(200, 'text/html', 'https://news.example/story', raw))
        self.assertEqual(result['status'], 'available')
        self.assertIn(visible.strip(), result['text'])
        self.assertIn(additional.strip(), result['text'])

    def test_does_not_replace_visible_story_with_unrelated_structured_article(self):
        visible = 'The company announced a new factory and described its schedule. ' * 8
        unrelated = 'A separate sports report covers the weekend championship and its leading teams. ' * 12
        data = {'@type': 'NewsArticle', 'isAccessibleForFree': True,
                'articleBody': f'<p>{unrelated}</p>'}
        raw = (f'<article><div class="article-body"><p>{visible}</p></div></article>'
               f'<script type="application/ld+json">{json.dumps(data)}</script>').encode()
        with patch('backend.publisher_reader._trafilatura_article_text', return_value=''):
            result = extract_article(Page(200, 'text/html', 'https://news.example/story', raw))
        self.assertEqual(result['text'], visible.strip())
        self.assertNotIn('weekend championship', result['text'])

    def test_refuses_structured_article_marked_not_free(self):
        raw=('''<html><body><script type="application/ld+json">{"@type":"NewsArticle","isAccessibleForFree":false,"articleBody":"'''
             +('Subscriber article body. '*60)+'''"}</script><article><h1>Company update</h1><p>Subscribe to continue reading the full article.</p></article></body></html>''').encode()
        result=extract_article(Page(200,'text/html','https://news.example/story',raw))
        self.assertEqual(result['status'],'blocked')
        self.assertNotIn('text',result)

    def test_distinguishes_access_restrictions_from_temporary_errors(self):
        for code, expected in ((401, 'blocked'), (403, 'blocked'), (429, 'unavailable'), (503, 'unavailable')):
            with self.subTest(code=code):
                result = extract_article(Page(code, 'text/plain', 'https://news.example/story', b''))
                self.assertEqual(result['status'], expected)
                self.assertNotIn('text', result)

    def test_unreadable_formats_and_short_excerpts_fall_back_to_publisher(self):
        pdf=extract_article(Page(200,'application/pdf','https://news.example/story',b'%PDF-'))
        short=extract_article(Page(200,'text/html','https://news.example/story',b'<html><body><article><p>Only a short teaser.</p></article></body></html>'))
        self.assertEqual(pdf['status'],'unavailable')
        self.assertEqual(short['status'],'unavailable')

    def test_rejects_non_https_before_requesting_any_page(self):
        calls=[]
        result=read_public_article('http://news.example/story','Company update',lambda url:calls.append(url))
        self.assertEqual(result['status'],'blocked')
        self.assertEqual(calls,[])

    def test_reader_marks_long_article_text_as_truncated(self):
        for paragraphs, truncated in ((350, False), (1000, True)):
            with self.subTest(paragraphs=paragraphs):
                body = ''.join(f'<p>Paragraph {index}: The publisher reported new details about the company. '
                               + 'The article explains what changed and when. ' * 2 + '</p>'
                               for index in range(paragraphs))
                raw = f'<article><div class="article-body">{body}</div></article>'.encode()
                result = extract_article(Page(200, 'text/html', 'https://news.example/story', raw))
                self.assertEqual(result['status'], 'available')
                self.assertEqual(result['truncated'], truncated)
                if truncated:
                    self.assertEqual(len(result['text']), MAX_ARTICLE_CHARS)
                else:
                    self.assertGreater(len(result['text']), 32_000)
                    self.assertIn('Paragraph 349:', result['text'])


if __name__=='__main__':unittest.main()
