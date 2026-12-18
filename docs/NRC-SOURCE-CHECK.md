# NRC news source check

Checked December 7, 2026. The Nuclear Regulatory Commission lists a news-release RSS feed at <https://www.nrc.gov/rss-feeds>, and describes its feeds as public developer resources at <https://www.nrc.gov/about-nrc/for-developers>. The available page fetch did not expose a verified working feed URL. An independent source survey also reported unsuccessful feed discovery: <https://www.fapd.info/sources/nrc-news.html>.

No NRC endpoint has been added to Folio. Before enabling one, obtain the actual feed URL from the publisher, confirm that Folio's own fetch receives parseable, dated article links, and check source health after the monitor loads it. A news-release index that only links to year archives must not be treated as a dated release feed.
