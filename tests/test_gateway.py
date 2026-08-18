"""
test_gateway.py — tests each safety mechanism in isolation, since the demo
run is probabilistic (mock providers fail randomly) and isn't reliable
enough on its own to prove behavior in CI.
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.rate_limiter import TokenBucket, RateLimiterRegistry
from app.circuit_breaker import CircuitBreaker, CircuitState
from app.cost_tracker import CostTracker
from app.providers import MockProviderA


def test_token_bucket_allows_up_to_capacity():
    bucket = TokenBucket(capacity=3, refill_rate_per_sec=0)
    assert bucket.try_consume() is True
    assert bucket.try_consume() is True
    assert bucket.try_consume() is True
    assert bucket.try_consume() is False  # 4th request, no refill -> rejected


def test_rate_limiter_isolates_clients():
    """One client's usage must not affect another client's quota."""
    registry = RateLimiterRegistry(capacity=1, refill_rate_per_sec=0)
    assert registry.check("client_a") is True
    assert registry.check("client_a") is False  # client_a is now over quota
    assert registry.check("client_b") is True   # client_b is unaffected


def test_circuit_breaker_opens_after_threshold_failures():
    breaker = CircuitBreaker(failure_threshold=3, cooldown_seconds=100)
    assert breaker.state == CircuitState.CLOSED
    breaker.record_failure()
    breaker.record_failure()
    assert breaker.state == CircuitState.CLOSED  # not yet at threshold
    breaker.record_failure()
    assert breaker.state == CircuitState.OPEN
    assert breaker.allow_request() is False  # still in cooldown


def test_circuit_breaker_recovers_after_cooldown():
    breaker = CircuitBreaker(failure_threshold=1, cooldown_seconds=0)  # instant cooldown for the test
    breaker.record_failure()
    assert breaker.state == CircuitState.OPEN
    assert breaker.allow_request() is True  # cooldown elapsed -> half-open probe allowed
    assert breaker.state == CircuitState.HALF_OPEN
    breaker.record_success()
    assert breaker.state == CircuitState.CLOSED


def test_cost_tracker_computes_correct_cost():
    tracker = CostTracker()
    provider = MockProviderA()  # cost_per_1k_input=0.15, cost_per_1k_output=0.60
    cost = tracker.record("client_x", provider, input_tokens=1000, output_tokens=1000)
    assert abs(cost - 0.75) < 1e-9  # 0.15 + 0.60
    assert abs(tracker.total_cost("client_x") - 0.75) < 1e-9
    assert tracker.total_cost("nonexistent_client") == 0


if __name__ == "__main__":
    test_token_bucket_allows_up_to_capacity()
    test_rate_limiter_isolates_clients()
    test_circuit_breaker_opens_after_threshold_failures()
    test_circuit_breaker_recovers_after_cooldown()
    test_cost_tracker_computes_correct_cost()
    print("All tests passed.")
