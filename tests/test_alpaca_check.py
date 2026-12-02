import io
import json
import unittest
import urllib.error

from backend import extras


class FakeResponse(io.BytesIO):
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class AlpacaCheckTests(unittest.TestCase):
    def test_empty_keys_ask_for_keys_without_calling_out(self):
        def boom(*a, **k):
            raise AssertionError('must not call the network')
        result = extras.alpaca_check('', '', opener=boom)
        self.assertFalse(result['ok'])
        self.assertIn('No Alpaca keys', result['message'])

    def test_accepted_keys_with_a_price(self):
        body = json.dumps({'SPY': {'latestTrade': {'p': 500.0}}}).encode()
        result = extras.alpaca_check('KEYID12345', 'SECRET12345', opener=lambda request, timeout: FakeResponse(body))
        self.assertTrue(result['ok'])
        self.assertIn('live SPY price', result['message'])

    def test_accepted_keys_without_a_price_are_not_reported_as_a_price(self):
        result = extras.alpaca_check('KEYID12345', 'SECRET12345', opener=lambda request, timeout: FakeResponse(b'{}'))
        self.assertTrue(result['ok'])
        self.assertIn('no SPY price', result['message'])

    def test_rejected_keys_say_so_and_never_echo_the_keys(self):
        def reject(request, timeout):
            raise urllib.error.HTTPError(request.full_url, 401, 'Unauthorized', {}, None)
        result = extras.alpaca_check('KEYID12345', 'SECRET12345', opener=reject)
        self.assertEqual((result['ok'], result['status']), (False, 401))
        self.assertNotIn('KEYID12345', json.dumps(result))
        self.assertNotIn('SECRET12345', json.dumps(result))

    def test_unreachable_network_is_explained(self):
        def down(request, timeout):
            raise OSError('no route')
        result = extras.alpaca_check('KEYID12345', 'SECRET12345', opener=down)
        self.assertFalse(result['ok'])
        self.assertIn('Could not reach Alpaca', result['message'])
