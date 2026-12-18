"""Process-local worker cycle timings; never stores errors or private data."""
import threading
import time


class WorkerHeartbeat:
    def __init__(self):
        self.lock = threading.Lock()
        self.started = None
        self.completed = None
        self.duration = None
        self.failures = 0

    def start(self):
        with self.lock:
            self.started = time.monotonic()

    def finish(self, success):
        with self.lock:
            finished = time.monotonic()
            self.duration = max(0, finished - self.started) if self.started is not None else None
            self.started = None
            self.completed = finished
            self.failures = 0 if success else self.failures + 1

    def snapshot(self, stale_after):
        with self.lock:
            moment = time.monotonic()
            active_age = max(0, moment - self.started) if self.started is not None else None
            completion_age = max(0, moment - self.completed) if self.completed is not None else None
            stalled = (active_age is not None and active_age > stale_after) or (active_age is None and completion_age is not None and completion_age > stale_after)
            return {'active_seconds': active_age, 'since_completion_seconds': completion_age,
                    'last_duration_seconds': self.duration, 'consecutive_failures': self.failures, 'stalled': stalled}
