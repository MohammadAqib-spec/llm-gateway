"""
providers.py — a unified interface over multiple LLM providers.

WHY THIS EXISTS (for your notes):
A gateway's entire value proposition is: the caller doesn't need to know or
care which provider actually serves a request. Every provider implements
the same `generate(prompt)` contract and reports its own cost-per-token, so
the router can swap between them without the caller's code changing at all.
This is the adapter pattern — each provider "adapts" a different real API
(OpenAI, Anthropic, a local model) to one common shape.
"""

import random
import time
from dataclasses import dataclass


@dataclass
class LLMResponse:
    text: str
    provider: str
    input_tokens: int
    output_tokens: int
    latency_ms: float


class BaseProvider:
    name: str = "base"
    cost_per_1k_input: float = 0.0
    cost_per_1k_output: float = 0.0
    # simulated reliability, used only in mock mode to demonstrate failover
    failure_rate: float = 0.0

    def generate(self, prompt: str) -> LLMResponse:
        raise NotImplementedError


class MockProviderA(BaseProvider):
    """Stands in for a primary provider, e.g. OpenAI — cheap but occasionally flaky."""
    name = "provider_a"
    cost_per_1k_input = 0.15
    cost_per_1k_output = 0.60
    failure_rate = 0.35  # intentionally high, to demonstrate the circuit breaker

    def generate(self, prompt: str) -> LLMResponse:
        start = time.time()
        if random.random() < self.failure_rate:
            raise ConnectionError(f"{self.name}: simulated provider outage")
        # deterministic mock "generation" so this runs with zero API keys/cost
        text = f"[{self.name}] response to: {prompt[:40]}"
        latency = (time.time() - start) * 1000 + random.uniform(50, 150)
        return LLMResponse(
            text=text,
            provider=self.name,
            input_tokens=len(prompt.split()),
            output_tokens=len(text.split()),
            latency_ms=latency,
        )


class MockProviderB(BaseProvider):
    """Stands in for a fallback provider — more expensive but reliable."""
    name = "provider_b"
    cost_per_1k_input = 0.50
    cost_per_1k_output = 1.50
    failure_rate = 0.02

    def generate(self, prompt: str) -> LLMResponse:
        start = time.time()
        if random.random() < self.failure_rate:
            raise ConnectionError(f"{self.name}: simulated provider outage")
        text = f"[{self.name}] response to: {prompt[:40]}"
        latency = (time.time() - start) * 1000 + random.uniform(80, 200)
        return LLMResponse(
            text=text,
            provider=self.name,
            input_tokens=len(prompt.split()),
            output_tokens=len(text.split()),
            latency_ms=latency,
        )


PROVIDER_REGISTRY = {
    "provider_a": MockProviderA(),
    "provider_b": MockProviderB(),
}
