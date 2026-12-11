"""Optional Alpaca stock WebSocket stream with bounded writes and snapshot fallback."""

import datetime as dt
from collections import deque
import math
import re
import threading
import time
from zoneinfo import ZoneInfo
from .indicators import rsi


SOURCE_ID = 'alpaca-stream'
SOURCE_LABEL = 'Alpaca live price stream'
IEX_SYMBOL_LIMIT = 30
PERSIST_INTERVAL_SECONDS = 1.0


def _field(message, *names):
    for name in names:
        if isinstance(message, dict) and name in message:
            return message[name]
        value = getattr(message, name, None)
        if value is not None:
            return value
    return None


def _number(value, *, positive=False):
    try:
        number = float(value)
        if math.isfinite(number) and (number > 0 if positive else number >= 0):
            return number
    except (TypeError, ValueError, OverflowError):
        pass
    return None


def _timestamp(value):
    try:
        if isinstance(value, dt.datetime):
            parsed = value
        else:
            parsed = dt.datetime.fromisoformat(str(value).replace('Z', '+00:00'))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed.astimezone(dt.timezone.utc).isoformat()
    except (TypeError, ValueError, OverflowError):
        return None


class AlpacaStreamWorker:
    """Stream recent prices while leaving the existing REST snapshots in place."""

    def __init__(self, store, parent_stop, credentials, selected_feed):
        self.store = store
        self.parent_stop = parent_stop
        self.credentials = credentials
        self.selected_feed = selected_feed
        self._stop = threading.Event()
        self._restart = threading.Event()
        self._flush_wake = threading.Event()
        self._stream_lock = threading.Lock()
        self._pending_lock = threading.Lock()
        self._pending = {}
        self._trade_history_lock = threading.Lock()
        self._trade_history = {}
        self._last_write = {}
        self._stream = None
        self._symbols = set()
        self._stream_feed = 'iex'
        self._stream_error = None
        self._acknowledged = None
        self._feed_limits = {'iex': IEX_SYMBOL_LIMIT, 'sip': None}
        self._limit_retry = False
        self._source_write_at = 0.0
        self._source_message = ''
        self._next_membership_check = 0.0
        self.on_quote_update = None
        self.thread = None
        self.flush_thread = None

    def start(self):
        if self.thread and self.thread.is_alive():
            return
        self._stop.clear()
        self.thread = threading.Thread(target=self._run, daemon=True, name='folio-alpaca-stream')
        self.flush_thread = threading.Thread(target=self._flush_loop, daemon=True, name='folio-alpaca-stream-flush')
        self.flush_thread.start()
        self.thread.start()

    def reset(self):
        """Reconnect with current credentials, feed, and tracked symbols."""
        self._restart.set()
        self._flush_wake.set()
        with self._stream_lock:
            stream = self._stream
        if stream is not None:
            try:
                stream.stop()
            except Exception:
                pass

    def close(self):
        self._stop.set()
        self._restart.set()
        self._flush_wake.set()
        with self._stream_lock:
            stream = self._stream
        if stream is not None:
            try:
                stream.stop()
            except Exception:
                pass

    def _stopping(self):
        return self._stop.is_set() or self.parent_stop.is_set()

    def _wait(self, seconds):
        if self._stopping():
            return False
        restarted = self._restart.wait(seconds)
        if restarted:
            self._restart.clear()
        return restarted

    def _active_symbols(self, limit=None):
        held = {row['symbol'] for row in self.store.rows('SELECT symbol FROM positions WHERE quantity<>0')}
        candidates = []
        for item in self.store.instruments():
            symbol = item.get('symbol', '')
            if (not item.get('verified') or item.get('status') != 'watching'
                    or not re.fullmatch(r'[A-Z0-9.-]{1,20}', symbol)):
                continue
            groups = item.get('groups') if isinstance(item.get('groups'), list) else []
            tiers = []
            for group in groups:
                match = re.match(r'Tier\s+(\d+)', str(group))
                if match:
                    tiers.append(int(match.group(1)))
            candidates.append((0 if symbol in held else 1, min(tiers, default=99), symbol))
        symbols = [symbol for _, _, symbol in sorted(candidates)]
        return symbols[:limit] if limit else symbols

    @staticmethod
    def _error_message(error):
        code = getattr(error, 'status_code', None) or getattr(error, 'code', None)
        if code == 406:
            return 'Alpaca allows one live data connection for this account; another app may be using it. Folio keeps snapshot polling and will retry.'
        if code == 405:
            return 'Alpaca rejected the stream symbol limit. Folio keeps snapshot polling and will retry with its Basic-plan coverage.'
        if code in (401, 403):
            return 'Alpaca rejected the live stream credentials or feed access. Folio keeps snapshot polling; check Market data settings.'
        return 'The live stream disconnected. Folio keeps snapshot polling and will retry automatically.'

    def _set_source(self, status, message, success=False, force=False):
        with self._stream_lock:
            if status in ('ok', 'partial') and self._stream_error:
                status, message, success = 'error', self._stream_error, False
            current = time.monotonic()
            if not force and message == self._source_message and current - self._source_write_at < 30:
                return
            self._source_message = message
            self._source_write_at = current
            self.store.source(SOURCE_ID, SOURCE_LABEL, status, message, success)

    def _stream_control(self, message):
        """Track provider control messages that alpaca-py otherwise only logs."""
        if message.get('T') == 'error':
            code = message.get('code')
            with self._stream_lock:
                count = len(self._symbols)
                retry = code == 405 and count > 1 and not self._limit_retry
                if retry:
                    self._feed_limits[self._stream_feed] = max(1, count // 2)
                    self._limit_retry = True
                detail = (f'Alpaca rejected the stream subscription (error 405: symbol limit). '
                          + (f'Folio will retry with {self._feed_limits[self._stream_feed]} prioritized symbols. ' if retry else '')
                          + 'Other prices continue on snapshots.' if code == 405 else
                          f'Alpaca reported a stream error ({code if isinstance(code, int) else "unknown"}). '
                          'Live stream coverage may be incomplete; snapshot polling remains available.')
                self._stream_error = detail
            self._set_source('error', detail, force=True)
            return retry
        elif message.get('T') == 'subscription':
            with self._stream_lock:
                requested = set(self._symbols)
                channels = ('trades', 'quotes', 'bars')
                if not all(isinstance(message.get(channel), list) for channel in channels):
                    return False
                acknowledged = {channel: requested.intersection(value for value in message[channel] if isinstance(value, str))
                                for channel in channels}
                self._acknowledged = acknowledged
                complete = bool(requested) and all(requested.issubset(acknowledged[channel]) for channel in channels)
                if complete:
                    self._stream_error = None
                feed_label = self._stream_feed.upper()
                counts = {channel: len(acknowledged[channel]) for channel in channels}
                requested_count = len(requested)
            self._set_source('partial',
                f'Alpaca {feed_label} acknowledged {counts["trades"]} trade, {counts["quotes"]} quote, '
                f'and {counts["bars"]} minute-bar subscriptions out of {requested_count} requested symbols. '
                'Waiting for price updates; acknowledgment alone does not confirm individual data. '
                'Other prices continue on snapshots.', force=True)
        return False

    def _queue(self, kind, event):
        symbol = _field(event, 'symbol', 'S')
        if not isinstance(symbol, str):
            return
        symbol = symbol.upper()
        if symbol not in self._symbols:
            return
        if kind == 'trade':
            item = {'timestamp': _timestamp(_field(event, 'timestamp', 't')),
                    'price': _number(_field(event, 'price', 'p'), positive=True)}
        elif kind == 'quote':
            item = {'timestamp': _timestamp(_field(event, 'timestamp', 't')),
                    'bid': _number(_field(event, 'bid_price', 'bp')),
                    'ask': _number(_field(event, 'ask_price', 'ap')),
                    'bid_size': _number(_field(event, 'bid_size', 'bs')),
                    'ask_size': _number(_field(event, 'ask_size', 'as')),
                    'bid_exchange': _field(event, 'bid_exchange', 'bx'),
                    'ask_exchange': _field(event, 'ask_exchange', 'ax')}
        else:
            item = {'timestamp': _timestamp(_field(event, 'timestamp', 't')),
                    'open': _number(_field(event, 'open', 'o'), positive=True),
                    'high': _number(_field(event, 'high', 'h'), positive=True),
                    'low': _number(_field(event, 'low', 'l'), positive=True),
                    'close': _number(_field(event, 'close', 'c'), positive=True),
                    'volume': _number(_field(event, 'volume', 'v'))}
        if not item.get('timestamp') or kind == 'trade' and item.get('price') is None:
            return
        if kind == 'bar' and item.get('close') is None:
            return
        if kind == 'trade':
            observed = dt.datetime.fromisoformat(item['timestamp'])
            current = dt.datetime.now(dt.timezone.utc)
            # Old, future, and out-of-order messages must not make a live
            # indicator look fresh or contaminate the current session.
            if -5 <= (current - observed).total_seconds() <= 120:
                with self._stream_lock:
                    if symbol in self._symbols and self._stream is not None:
                        with self._trade_history_lock:
                            history = self._trade_history.setdefault(symbol, deque(maxlen=512))
                            previous = dt.datetime.fromisoformat(history[-1]['timestamp']) if history else None
                            if previous and observed >= previous and observed.astimezone(ZoneInfo('America/New_York')).date() != previous.astimezone(ZoneInfo('America/New_York')).date():
                                history.clear()
                            if previous is None or observed >= previous:
                                history.append(item)
        with self._pending_lock:
            self._pending.setdefault(symbol, {})[kind] = item
        self._flush_wake.set()

    def tick_rsi(self, symbol):
        """Return an explicitly trade-sampled RSI from this process's bounded stream buffer."""
        with self._stream_lock:
            subscribed = symbol in self._symbols and self._stream is not None
            feed = self._stream_feed if subscribed else None
            with self._trade_history_lock:
                samples = list(self._trade_history.get(symbol, ())) if subscribed else []
        timestamp = samples[-1]['timestamp'] if samples else None
        age_seconds = None
        if timestamp:
            try:
                observed = dt.datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
                age_seconds = max(0.0, (dt.datetime.now(dt.timezone.utc) - observed).total_seconds())
            except (TypeError, ValueError, OverflowError):
                timestamp = None
        value = rsi([sample['price'] for sample in samples], period=14) if samples else None
        if not subscribed:
            status = 'unavailable'
        elif samples and (age_seconds is None or age_seconds > 120):
            status = 'stale'
        elif value is None:
            status = 'warming' if samples else 'unavailable'
        else:
            status = 'fresh'
        if not subscribed:
            note = 'This ticker is not in the current Alpaca stream subscription.'
        elif not samples:
            note = 'Waiting for the first Alpaca trade print.'
        elif status == 'stale':
            note = 'The latest trade print is more than 2 minutes old; this value may be stale.'
        elif value is None:
            note = f'Warming up: {len(samples)} of 15 trade prints captured.'
        else:
            note = 'RSI(14) from individual trade prints; this is not a time-bar RSI.'
        return {'symbol': symbol, 'value': value, 'sample_count': len(samples), 'timestamp': timestamp,
                'age_seconds': age_seconds, 'feed': feed, 'status': status, 'note': note}

    def _flush_loop(self):
        while not self._stopping():
            current = time.monotonic()
            if current >= self._next_membership_check:
                self._next_membership_check = current + 60
                self._refresh_subscription()
            self._flush_wake.wait(0.25)
            self._flush_wake.clear()
            if not self._stopping():
                self._flush_pending()

    def _refresh_subscription(self):
        """Reconnect when plan, feed, or prioritized tracked symbols change."""
        with self._stream_lock:
            stream = self._stream
        if stream is None:
            return
        try:
            feed = str(self.selected_feed() or 'iex')
            with self._stream_lock:
                limit = self._feed_limits.get(feed)
            symbols = set(self._active_symbols(limit)) if feed in ('iex', 'sip') else set()
        except Exception:
            return
        if feed != self._stream_feed or symbols != self._symbols:
            self.reset()

    def _flush_pending(self):
        current = time.monotonic()
        with self._pending_lock:
            ready = {symbol: updates for symbol, updates in self._pending.items()
                     if current - self._last_write.get(symbol, 0.0) >= PERSIST_INTERVAL_SECONDS}
            for symbol in ready:
                self._pending.pop(symbol, None)
                self._last_write[symbol] = current
        if not ready:
            return
        previous_quotes = self.store.live_quotes()
        saved = 0
        saved_symbols = set()
        for symbol, updates in ready.items():
            previous = previous_quotes.get(symbol) or {}
            trade = updates.get('trade') or {}
            bar = updates.get('bar') or {}
            quote_event = updates.get('quote') or {}
            stamp = trade.get('timestamp') or bar.get('timestamp') or previous.get('timestamp')
            close = trade.get('price') or bar.get('close') or previous.get('close')
            if not stamp or close is None:
                continue
            try:
                market_day = dt.datetime.fromisoformat(stamp.replace('Z', '+00:00')).astimezone(
                    ZoneInfo('America/New_York')).date()
                prior_stamp = previous.get('timestamp')
                same_session = bool(prior_stamp and dt.datetime.fromisoformat(
                    prior_stamp.replace('Z', '+00:00')).astimezone(ZoneInfo('America/New_York')).date() == market_day)
            except (TypeError, ValueError, OverflowError):
                same_session = False
            old_high = previous.get('high') if same_session else None
            old_low = previous.get('low') if same_session else None
            high_values = [value for value in (old_high, bar.get('high'), close) if value is not None]
            low_values = [value for value in (old_low, bar.get('low'), close) if value is not None]
            quote_stamp = quote_event.get('timestamp') or previous.get('quote_timestamp')
            live = {
                'timestamp': stamp,
                'close': close,
                'previous_close': previous.get('previous_close') if same_session else None,  # a new session never inherits an older print; Store.snapshot falls back to the daily close
                'open': previous.get('open') if same_session else None,
                'high': max(high_values) if high_values else None,
                'low': min(low_values) if low_values else None,
                'volume': previous.get('volume') if same_session else None,
                'feed': self._stream_feed,
                'bid': quote_event.get('bid') if quote_event.get('bid') is not None else previous.get('bid'),
                'ask': quote_event.get('ask') if quote_event.get('ask') is not None else previous.get('ask'),
                'bid_size': quote_event.get('bid_size') if quote_event.get('bid_size') is not None else previous.get('bid_size'),
                'ask_size': quote_event.get('ask_size') if quote_event.get('ask_size') is not None else previous.get('ask_size'),
                'quote_timestamp': quote_stamp,
                'bid_exchange': quote_event.get('bid_exchange') or previous.get('bid_exchange'),
                'ask_exchange': quote_event.get('ask_exchange') or previous.get('ask_exchange'),
            }
            minute = ({'timestamp': bar.get('timestamp'), 'open': bar.get('open'), 'high': bar.get('high'),
                       'low': bar.get('low'), 'close': bar.get('close'), 'volume': bar.get('volume')}
                      if bar else None)
            try:
                if self.store.put_live_snapshot(symbol, live, minute):
                    saved += 1
                    saved_symbols.add(symbol)
            except (TypeError, ValueError, OverflowError):
                continue
        if saved:
            feed_label = 'IEX' if self._stream_feed == 'iex' else 'SIP'
            with self._stream_lock:
                stream_error = self._stream_error
                requested_count = len(self._symbols)
                acknowledged = self._acknowledged
            if stream_error:
                self._set_source('error', stream_error)
            elif acknowledged is None:
                self._set_source('setup', f'Alpaca {feed_label} sent price data; waiting for the subscription acknowledgment. Snapshot polling remains available.')
            else:
                counts = {channel: len(acknowledged[channel]) for channel in ('trades', 'quotes', 'bars')}
                complete = requested_count > 0 and all(count == requested_count for count in counts.values())
                status = 'ok' if complete else 'partial'
                self._set_source(status, f'Alpaca {feed_label} acknowledged {counts["trades"]} trade, {counts["quotes"]} quote, and {counts["bars"]} minute-bar subscriptions out of {requested_count} requested symbols. Individual updates depend on market activity. Other symbols continue on provider snapshots.', True)
            if saved_symbols and callable(self.on_quote_update):
                try:
                    latest=self.store.live_quotes()
                    self.on_quote_update({symbol:latest[symbol] for symbol in saved_symbols if symbol in latest})
                except Exception:
                    # UI delivery is optional; a disconnected viewer must not stop price persistence.
                    pass

    def _run(self):
        try:
            from alpaca.data.enums import DataFeed
            from alpaca.data.live import StockDataStream
        except ImportError:
            self._set_source('setup', 'Install the official alpaca-py SDK to enable live WebSocket prices. Snapshot polling remains available.', force=True)
            while not self._stopping():
                self._wait(60)
            return
        worker = self

        class ObservedStockDataStream(StockDataStream):
            # alpaca-py 0.45.0 logs control errors without exposing a public
            # error callback. Preserve its dispatch behavior while observing
            # its pinned-version control messages for truthful health status.
            async def _start_ws(self):
                try:
                    return await super()._start_ws()
                except Exception as error:
                    if not worker._stopping() and not worker._restart.is_set():
                        worker._set_source('error', worker._error_message(error), force=True)
                    raise

            async def _dispatch(self, message):
                if message.get('T') in ('error', 'subscription'):
                    retry = worker._stream_control(message)
                    if retry:
                        self.stop()
                await super()._dispatch(message)

        backoff = 5
        while not self._stopping():
            self._restart.clear()
            feed = str(self.selected_feed() or 'iex')
            if feed not in ('iex', 'sip'):
                self._set_source('setup', 'The selected provider uses snapshot pricing; choose Alpaca IEX or SIP to enable its live stream.', force=True)
                self._wait(60)
                continue
            key, secret = self.credentials()
            if not key or not secret:
                self._set_source('setup', 'Connect Alpaca in Settings → Market data to enable live WebSocket prices. Snapshot polling remains available.', force=True)
                self._wait(60)
                continue
            with self._stream_lock:
                limit = self._feed_limits[feed]
                self._limit_retry = False
            symbols = self._active_symbols(limit)
            if not symbols:
                self._set_source('setup', 'Confirm active tracked companies before enabling the live stream.', force=True)
                self._wait(60)
                continue
            with self._stream_lock:
                self._symbols = set(symbols)
                self._stream_feed = feed
                self._acknowledged = None
                with self._trade_history_lock:
                    self._trade_history.clear()
            note = (f'Connecting to Alpaca {feed.upper()} for {len(symbols)} prioritized tracked symbols. '
                    'Other companies continue on snapshots. Subscription coverage is not confirmed until Alpaca accepts it.')
            self._set_source('setup', note, force=True)
            stream = None
            try:
                selected_feed = DataFeed.IEX if feed == 'iex' else DataFeed.SIP
                stream = ObservedStockDataStream(key, secret, feed=selected_feed, raw_data=True)

                async def on_trade(event):
                    self._queue('trade', event)

                async def on_quote(event):
                    self._queue('quote', event)

                async def on_bar(event):
                    self._queue('bar', event)

                stream.subscribe_trades(on_trade, *symbols)
                stream.subscribe_quotes(on_quote, *symbols)
                stream.subscribe_bars(on_bar, *symbols)
                with self._stream_lock:
                    self._stream = stream
                # A reset or shutdown can race stream construction. Avoid
                # starting a connection with stale settings or after close().
                if self._stopping() or self._restart.is_set():
                    stream.stop()
                else:
                    stream.run()
                if not self._stopping() and not self._restart.is_set() and not self._limit_retry:
                    self._set_source('error', 'The Alpaca stream ended. Snapshot polling remains active; Folio will reconnect.', force=True)
            except Exception as error:
                if not self._stopping() and not self._restart.is_set():
                    self._set_source('error', self._error_message(error), force=True)
            finally:
                with self._stream_lock:
                    self._stream = None
                    self._symbols.clear()
                    self._acknowledged = None
                    with self._trade_history_lock:
                        self._trade_history.clear()
            if self._stopping():
                break
            if self._restart.is_set():
                self._restart.clear()
                backoff = 5
                continue
            self._wait(backoff)
            backoff = min(120, backoff * 2)

