"""
rate_limiter.py — a token bucket rate limiter.

WHY TOKEN BUCKET SPECIFICALLY (for your notes):
A naive rate limiter ("max N requests per minute, reset every minute") has
a burst problem: all N requests can land in the first second, then the
service is silent for 59 seconds. A token bucket refills continuously
(a fraction of a token every millisecond), so it smooths bursts out while
still enforcing an average rate — this is what real gateways (and cloud
APIs like AWS) use.
"""

import time
import threading


class TokenBucket:
    def __init__(self, capacity: int, refill_rate_per_sec: float):
        self.capacity = capacity
        self.tokens = capacity
        self.refill_rate = refill_rate_per_sec
        self.last_refill = time.time()
        self._lock = threading.Lock()

    def _refill(self):
        now = time.time()
        elapsed = now - self.last_refill
        self.tokens = min(self.capacity, self.tokens + elapsed * self.refill_rate)
        self.last_refill = now

    def try_consume(self, tokens: int = 1) -> bool:
        """Returns True if the request is allowed, False if it should be rejected."""
        with self._lock:
            self._refill()
            if self.tokens >= tokens:
                self.tokens -= tokens
                return True
            return False


class RateLimiterRegistry:
    """
    Keeps one bucket per client/API-key, so one noisy caller can't starve
    another — this is the multi-tenant concern a real gateway has to solve.
    """
    def __init__(self, capacity: int = 5, refill_rate_per_sec: float = 1.0):
        self.capacity = capacity
        self.refill_rate = refill_rate_per_sec
        self._buckets: dict[str, TokenBucket] = {}
        self._lock = threading.Lock()

    def check(self, client_id: str) -> bool:
        with self._lock:
            if client_id not in self._buckets:
                self._buckets[client_id] = TokenBucket(self.capacity, self.refill_rate)
        return self._buckets[client_id].try_consume()
