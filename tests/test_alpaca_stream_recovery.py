"""Offline checks for subscription control messages and trade RSI freshness."""
import datetime as dt
import threading
import unittest
from unittest.mock import Mock, patch

from backend.alpaca_stream import AlpacaStreamWorker


class AlpacaStreamRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.store = Mock()
        self.worker = AlpacaStreamWorker(self.store, threading.Event(), lambda: ('', ''), lambda: 'iex')
        self.worker._symbols = {'NVDA', 'MSFT', 'AMD', 'META'}
        self.worker._stream = object()

    def test_limit_error_reduces_requested_coverage_once_and_stays_visible(self):
        self.assertTrue(self.worker._stream_control({'T': 'error', 'code': 405}))
        self.assertEqual(self.worker._feed_limits['iex'], 2)
        self.assertFalse(self.worker._stream_control({'T': 'error', 'code': 405}))
        self.worker._set_source('ok', 'incoming price', True, force=True)
        args = self.store.source.call_args.args
        self.assertEqual(args[2], 'error')
        self.assertIn('405', args[3])

    def test_handshake_failure_is_reported_even_if_sdk_retries_internally(self):
        worker = self.worker
        worker.credentials = lambda: ('fixture-key', 'fixture-secret')
        worker._active_symbols = lambda limit=None: ['NVDA']

        class FakeStream:
            def __init__(self, *args, **kwargs): pass
            def subscribe_trades(self, callback, *items): pass
            def subscribe_quotes(self, callback, *items): pass
            def subscribe_bars(self, callback, *items): pass
            async def _start_ws(self): raise OSError('sensitive transport detail')
            def run(self):
                attempt=self._start_ws()
                try: attempt.send(None)
                except OSError: pass  # The SDK catches and retries connection failures.
                finally: attempt.close()
                worker.parent_stop.set()

        with patch('alpaca.data.live.StockDataStream', FakeStream):
            worker._run()
        errors=[call.args[3] for call in self.store.source.call_args_list if call.args[2]=='error']
        self.assertTrue(any('snapshot polling' in message.lower() for message in errors))
        self.assertFalse(any('sensitive transport detail' in message for message in errors))

    def test_incomplete_acknowledgment_does_not_clear_error(self):
        self.worker._stream_control({'T': 'error', 'code': 405})
        self.worker._stream_control({'T': 'subscription', 'trades': ['NVDA'], 'quotes': ['NVDA'], 'bars': ['NVDA']})
        self.assertIsNotNone(self.worker._stream_error)
        self.assertEqual(self.worker._acknowledged['trades'], {'NVDA'})
        self.worker._stream_control({'T': 'subscription', 'trades': list(self.worker._symbols),
                                     'quotes': list(self.worker._symbols), 'bars': list(self.worker._symbols)})
        self.assertIsNone(self.worker._stream_error)
        args=self.store.source.call_args.args
        self.assertEqual(args[2],'partial')
        self.assertIn('Waiting for price updates',args[3])
        self.assertFalse(args[4])

    def test_first_write_of_a_new_session_does_not_borrow_an_older_print_as_previous_close(self):
        self.store.live_quotes.return_value = {'NVDA': {'timestamp': '2026-01-07T20:59:00Z', 'close': 130.0, 'previous_close': 128.0}}
        self.store.put_live_snapshot.return_value = True
        self.worker._queue('trade', {'S': 'NVDA', 'p': 135.0, 't': '2026-01-09T15:00:00Z'})
        self.worker._flush_pending()
        live = self.store.put_live_snapshot.call_args[0][1]
        self.assertEqual(live['close'], 135.0)
        self.assertIsNone(live['previous_close'])  # the saved daily close fills it in, never a stale live print
        self.worker._queue('trade', {'S': 'NVDA', 'p': 136.0, 't': '2026-01-09T15:00:20Z'})
        self.store.live_quotes.return_value = {'NVDA': {**live, 'previous_close': 133.0}}
        self.worker._last_write.clear()
        self.worker._flush_pending()
        self.assertEqual(self.store.put_live_snapshot.call_args[0][1]['previous_close'], 133.0)  # same session keeps its own

    def test_trade_rsi_requires_recent_in_order_prints(self):
        now = dt.datetime.now(dt.timezone.utc)
        for index in range(15):
            self.worker._queue('trade', {'S': 'NVDA', 'p': 100 + index,
                                         't': (now - dt.timedelta(seconds=15-index)).isoformat()})
        result = self.worker.tick_rsi('NVDA')
        self.assertEqual(result['status'], 'fresh')
        self.assertEqual(result['sample_count'], 15)
        self.assertEqual(result['value'], 100)
        self.worker._queue('trade', {'S': 'NVDA', 'p': 1, 't': (now-dt.timedelta(seconds=30)).isoformat()})
        self.worker._queue('trade', {'S': 'NVDA', 'p': 1, 't': (now+dt.timedelta(minutes=1)).isoformat()})
        self.assertEqual(self.worker.tick_rsi('NVDA')['sample_count'], 15)
        self.worker._stream = None
        self.assertEqual(self.worker.tick_rsi('NVDA')['status'], 'unavailable')

    def test_405_reconnects_with_fewer_symbols_and_accepts_full_ack(self):
        worker = self.worker
        worker.credentials = lambda: ('fixture-key', 'fixture-secret')
        symbols = ['AMD', 'META', 'MSFT', 'NVDA']
        worker._active_symbols = lambda limit=None: symbols[:limit] if limit else symbols
        def bounded_wait(seconds):
            if worker._wait.call_count >= 3:
                worker.parent_stop.set()
            return False
        worker._wait = Mock(side_effect=bounded_wait)
        requested = []
        acknowledgments = []

        class FakeStream:
            def __init__(self, *args, **kwargs):
                self.symbols = []
                self.stopped = False
            def subscribe_trades(self, callback, *items): self.symbols = list(items)
            def subscribe_quotes(self, callback, *items): pass
            def subscribe_bars(self, callback, *items): pass
            def stop(self): self.stopped = True
            async def _dispatch(self, message): pass
            def dispatch_immediately(self, message):
                coroutine = self._dispatch(message)
                try:
                    coroutine.send(None)
                except StopIteration:
                    return
                finally:
                    coroutine.close()
                raise AssertionError('Unexpected asynchronous wait in fake stream')
            def run(self):
                requested.append(self.symbols)
                if len(requested) == 1:
                    self.dispatch_immediately({'T': 'error', 'code': 405})
                    if not self.stopped: raise AssertionError('405 did not stop the rejected stream')
                else:
                    self.dispatch_immediately({'T': 'subscription', 'trades': self.symbols,
                                               'quotes': self.symbols, 'bars': self.symbols})
                    acknowledgments.append(worker._stream_error)
                    worker.parent_stop.set()

        with patch('alpaca.data.live.StockDataStream', FakeStream):
            worker._run()
        self.assertEqual(requested, [symbols, symbols[:2]])
        self.assertEqual(acknowledgments, [None])
        worker._wait.assert_called_once_with(5)


if __name__ == '__main__':
    unittest.main()
