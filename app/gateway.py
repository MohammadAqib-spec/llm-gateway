"""
gateway.py — the orchestrator. Every request flows through this order:

    rate limit check -> pick provider (respecting circuit breaker state)
    -> try provider -> on failure, record + fall back to next provider
    -> on success, record cost -> return response

WHY THIS ORDER SPECIFICALLY (for your notes):
Rate limiting happens FIRST, before any provider is even considered — an
over-quota client shouldn't consume gateway resources at all, let alone
trigger a real (billable) provider call. Circuit breaker state is checked
per-provider at routing time, not after a failure, so a known-bad provider
is skipped proactively rather than reactively on every single request.
"""

from app.providers import PROVIDER_REGISTRY, LLMResponse
from app.rate_limiter import RateLimiterRegistry
from app.circuit_breaker import CircuitBreaker
from app.cost_tracker import CostTracker


class RateLimitExceeded(Exception):
    pass


class AllProvidersUnavailable(Exception):
    pass


class LLMGateway:
    def __init__(self, provider_order: list[str] = None, rate_limit_capacity: int = 5, rate_limit_refill: float = 1.0):
        self.provider_order = provider_order or list(PROVIDER_REGISTRY.keys())
        self.rate_limiter = RateLimiterRegistry(capacity=rate_limit_capacity, refill_rate_per_sec=rate_limit_refill)
        self.circuit_breakers = {name: CircuitBreaker() for name in PROVIDER_REGISTRY}
        self.cost_tracker = CostTracker()
        self.request_log: list[dict] = []

    def request(self, client_id: str, prompt: str) -> LLMResponse:
        if not self.rate_limiter.check(client_id):
            self.request_log.append({"client_id": client_id, "prompt": prompt[:40], "result": "rate_limited"})
            raise RateLimitExceeded(f"Client '{client_id}' exceeded their rate limit.")

        last_error = None
        for provider_name in self.provider_order:
            breaker = self.circuit_breakers[provider_name]
            if not breaker.allow_request():
                self.request_log.append({
                    "client_id": client_id, "prompt": prompt[:40],
                    "result": "skipped_circuit_open", "provider": provider_name,
                })
                continue  # this provider's circuit is open, try the next one

            provider = PROVIDER_REGISTRY[provider_name]
            try:
                response = provider.generate(prompt)
                breaker.record_success()
                cost = self.cost_tracker.record(client_id, provider, response.input_tokens, response.output_tokens)
                self.request_log.append({
                    "client_id": client_id, "prompt": prompt[:40],
                    "result": "success", "provider": provider_name, "cost_usd": round(cost, 6),
                })
                return response
            except ConnectionError as e:
                breaker.record_failure()
                last_error = e
                self.request_log.append({
                    "client_id": client_id, "prompt": prompt[:40],
                    "result": "failed_falling_back", "provider": provider_name, "error": str(e),
                })
                continue  # fall back to the next provider in the chain

        self.request_log.append({"client_id": client_id, "prompt": prompt[:40], "result": "all_unavailable"})
        raise AllProvidersUnavailable(f"No available provider could serve this request. Last error: {last_error}")
