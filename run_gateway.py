"""
run_gateway.py — demo entry point. Simulates a burst of requests to show
rate limiting, circuit breaking, fallback, and cost tracking all working
together.

Usage:
    python run_gateway.py
"""

from app.gateway import LLMGateway, RateLimitExceeded, AllProvidersUnavailable


def demo():
    print("=== LLM Gateway Demo ===")
    print("Provider A has a simulated 35% failure rate (to trigger fallback + circuit breaker).")
    print("Provider B is the reliable fallback.\n")

    gateway = LLMGateway(
        provider_order=["provider_a", "provider_b"],
        rate_limit_capacity=5,     # 5 requests burst allowance
        rate_limit_refill=0.5,     # refills at 0.5 tokens/sec (slow, to demo rate limiting)
    )

    prompts = [
        "Summarize this customer complaint",
        "Classify this support ticket",
        "Draft a reply to this email",
        "Extract key entities from this document",
        "Translate this sentence to Urdu",
        "Generate a product description",
        "Answer this FAQ question",
        "Rewrite this paragraph formally",
    ]

    for i, prompt in enumerate(prompts, 1):
        try:
            response = gateway.request(client_id="demo_client", prompt=prompt)
            print(f"[{i}] OK  provider={response.provider:<12} latency={response.latency_ms:.0f}ms  -> {response.text}")
        except RateLimitExceeded as e:
            print(f"[{i}] RATE LIMITED: {e}")
        except AllProvidersUnavailable as e:
            print(f"[{i}] ALL PROVIDERS DOWN: {e}")

    print("\n=== Cost Summary ===")
    print(gateway.cost_tracker.summary())

    print("\n=== Circuit Breaker States ===")
    for name, breaker in gateway.circuit_breakers.items():
        print(f"  {name}: {breaker.state.value} (consecutive_failures={breaker.consecutive_failures})")

    print("\n=== Full Request Log ===")
    for entry in gateway.request_log:
        print(f"  {entry}")


if __name__ == "__main__":
    demo()
