"""
circuit_breaker.py — stops sending requests to a provider that's clearly down.

WHY THIS EXISTS (for your notes):
Without a circuit breaker, a gateway keeps hammering a failing provider on
every request — wasting time (each attempt still pays the timeout cost)
and money. A circuit breaker "opens" after N consecutive failures and
short-circuits future calls immediately for a cooldown period, then tries
one test request ("half-open") to see if the provider recovered. This is
the same pattern used in Netflix's Hystrix and most production API gateways.

States: CLOSED (normal) -> OPEN (blocking calls) -> HALF_OPEN (testing) -> CLOSED or OPEN
"""

import time
import threading
from enum import Enum


class CircuitState(Enum):
    CLOSED = "closed"        # normal operation
    OPEN = "open"             # blocking all calls
    HALF_OPEN = "half_open"   # allowing one test call


class CircuitBreaker:
    def __init__(self, failure_threshold: int = 3, cooldown_seconds: float = 5.0):
        self.failure_threshold = failure_threshold
        self.cooldown_seconds = cooldown_seconds
        self.state = CircuitState.CLOSED
        self.consecutive_failures = 0
        self.opened_at: float | None = None
        self._lock = threading.Lock()

    def allow_request(self) -> bool:
        with self._lock:
            if self.state == CircuitState.CLOSED:
                return True
            if self.state == CircuitState.OPEN:
                if time.time() - self.opened_at >= self.cooldown_seconds:
                    self.state = CircuitState.HALF_OPEN
                    return True  # allow exactly one probe request
                return False
            if self.state == CircuitState.HALF_OPEN:
                # only let the probe request through; block anything else
                # that arrives while we're waiting on that probe's result
                return True
            return False

    def record_success(self):
        with self._lock:
            self.consecutive_failures = 0
            self.state = CircuitState.CLOSED

    def record_failure(self):
        with self._lock:
            self.consecutive_failures += 1
            if self.state == CircuitState.HALF_OPEN:
                # the probe failed -> go straight back to OPEN
                self.state = CircuitState.OPEN
                self.opened_at = time.time()
            elif self.consecutive_failures >= self.failure_threshold:
                self.state = CircuitState.OPEN
                self.opened_at = time.time()
