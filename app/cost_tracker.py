"""
cost_tracker.py — tracks token usage and cost across providers/clients.

WHY THIS EXISTS (for your notes):
LLM costs vary wildly by provider and can spiral without visibility. A real
gateway logs cost per request, per client, and per provider so a business
can see where money is going and catch a runaway client before the bill
does. This is one of the most commonly cited real-world reasons companies
build an internal LLM gateway instead of calling providers directly.
"""

import threading
from dataclasses import dataclass, field


@dataclass
class CostRecord:
    client_id: str
    provider: str
    input_tokens: int
    output_tokens: int
    cost_usd: float


class CostTracker:
    def __init__(self):
        self._records: list[CostRecord] = []
        self._lock = threading.Lock()

    def record(self, client_id: str, provider, input_tokens: int, output_tokens: int):
        cost = (
            (input_tokens / 1000) * provider.cost_per_1k_input
            + (output_tokens / 1000) * provider.cost_per_1k_output
        )
        with self._lock:
            self._records.append(CostRecord(
                client_id=client_id,
                provider=provider.name,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cost_usd=cost,
            ))
        return cost

    def total_cost(self, client_id: str | None = None) -> float:
        with self._lock:
            records = self._records if client_id is None else [r for r in self._records if r.client_id == client_id]
            return sum(r.cost_usd for r in records)

    def cost_by_provider(self) -> dict:
        with self._lock:
            totals = {}
            for r in self._records:
                totals[r.provider] = totals.get(r.provider, 0) + r.cost_usd
            return totals

    def summary(self) -> str:
        with self._lock:
            n = len(self._records)
        total = self.total_cost()
        by_provider = self.cost_by_provider()
        lines = [f"Total requests: {n}", f"Total cost: ${total:.4f}"]
        for provider, cost in by_provider.items():
            lines.append(f"  {provider}: ${cost:.4f}")
        return "\n".join(lines)
