"""Bounded in-process fan-out for authenticated live price updates."""

import re
import threading


MAX_SUBSCRIBERS = 8
MAX_PENDING_SYMBOLS = 500
SYMBOL = re.compile(r"[A-Z0-9.\-]{1,20}\Z")
QUOTE_FIELDS = (
    "symbol", "close", "previous_close", "open", "high", "low", "volume",
    "timestamp", "feed", "updated_at", "bid", "ask", "bid_size", "ask_size",
    "quote_timestamp", "bid_exchange", "ask_exchange",
)


class LiveUpdateSubscription:
    """Coalesce queued changes by ticker so slow clients stay memory-bounded."""

    def __init__(self):
        self._condition = threading.Condition()
        self._pending = {}
        self._revision = 0
        self._closed = False

    def publish(self, revision, quotes):
        with self._condition:
            if self._closed:
                return
            for symbol, quote in quotes.items():
                if symbol not in self._pending and len(self._pending) >= MAX_PENDING_SYMBOLS:
                    self._pending.pop(next(iter(self._pending)))
                self._pending[symbol] = quote
            self._revision = revision
            self._condition.notify()

    def wait(self, timeout):
        with self._condition:
            if not self._pending and not self._closed:
                self._condition.wait(timeout)
            if self._closed:
                return None
            quotes, self._pending = self._pending, {}
            return self._revision, quotes

    def close(self):
        with self._condition:
            self._closed = True
            self._pending.clear()
            self._condition.notify_all()


class LiveUpdateHub:
    """Small bounded broker for local browser clients; no external service."""

    def __init__(self, max_subscribers=MAX_SUBSCRIBERS):
        self._lock = threading.Lock()
        self._subscriptions = set()
        self._revision = 0
        self._closed = False
        self._max_subscribers = max(1, int(max_subscribers))

    def subscribe(self):
        with self._lock:
            if self._closed or len(self._subscriptions) >= self._max_subscribers:
                return None
            subscription = LiveUpdateSubscription()
            self._subscriptions.add(subscription)
            return subscription

    def unsubscribe(self, subscription):
        with self._lock:
            self._subscriptions.discard(subscription)
        subscription.close()

    def publish(self, quotes):
        if not isinstance(quotes, dict) or not quotes:
            return
        safe_quotes = {}
        for symbol, quote in quotes.items():
            if not isinstance(symbol, str) or not SYMBOL.fullmatch(symbol) or not isinstance(quote, dict):
                continue
            safe_quotes[symbol] = {key: quote[key] for key in QUOTE_FIELDS if key in quote}
        if not safe_quotes:
            return
        with self._lock:
            if self._closed:
                return
            self._revision += 1
            revision = self._revision
            subscriptions = tuple(self._subscriptions)
        for subscription in subscriptions:
            subscription.publish(revision, safe_quotes)

    def close(self):
        with self._lock:
            self._closed = True
            subscriptions = tuple(self._subscriptions)
            self._subscriptions.clear()
        for subscription in subscriptions:
            subscription.close()
