import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.market_price_feeds import REFERENCE_SYMBOLS
from backend.providers import Collector
from backend.store import Store


class FreshInstallPricesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(Path(self.tmp.name) / 't.sqlite3')
        self.collector = Collector(self.store)

    def snapshot(self):
        # Test-only reply shaped like Alpaca's snapshots endpoint; not market data.
        item = {'latestTrade': {'p': 500.0, 't': '2026-12-02T15:00:00Z'}, 'prevDailyBar': {'c': 495.0}, 'dailyBar': {'o': 496, 'h': 501, 'l': 495, 'v': 1000}}
        return {symbol: item for symbol in REFERENCE_SYMBOLS}

    def test_references_are_saved_with_keys_and_no_confirmed_company(self):
        self.collector.alpaca_key, self.collector.alpaca_secret = 'KEYID12345', 'SECRET12345'
        self.assertFalse([i for i in self.store.instruments() if i['verified'] and i['status'] == 'watching'])
        with patch('backend.providers.get_json', return_value=self.snapshot()) as call:
            self.collector.live_one()
        requested = call.call_args[0][0]
        self.assertIn('SPY', requested)
        saved = {q['symbol'] for q in self.store.market_benchmark_quotes() if q['close'] is not None}
        self.assertIn('SPY', saved)
        source = next(r for r in self.store.rows('SELECT * FROM sources') if r['id'] == 'alpaca')
        self.assertEqual(source['status'], 'ok')
        self.assertIn('No companies are confirmed yet', source['message'])

    def test_without_keys_nothing_is_requested_and_the_setup_note_stays(self):
        self.collector.alpaca_key = self.collector.alpaca_secret = ''
        with patch('backend.providers.get_json') as call:
            self.collector.live_one()
        call.assert_not_called()
        source = next(r for r in self.store.rows('SELECT * FROM sources') if r['id'] == 'alpaca')
        self.assertEqual(source['status'], 'setup')
