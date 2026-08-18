# LLM Gateway

A unified gateway for calling multiple LLM providers — with rate limiting,
automatic failover via circuit breakers, and per-client cost tracking.
Built from first principles (no FastAPI/Redis) to demonstrate the
underlying patterns real production gateways (LiteLLM, Kong, Envoy) use.

## Why this exists

Calling LLM providers directly from application code creates real
production problems: one provider outage breaks the whole app, one noisy
client can exhaust everyone's quota, and nobody has visibility into what's
actually being spent. A gateway sits in front of providers and solves all
three — this project implements a working, testable version of that.

## Request flow

```
request(client_id, prompt)
        │
        ▼
  rate limiter check ──reject──► RateLimitExceeded
        │ allow
        ▼
  for each provider in fallback order:
        │
        ▼
    circuit breaker open? ──yes──► skip to next provider
        │ no
        ▼
    call provider ──fails──► record failure, try next provider
        │ succeeds
        ▼
    record cost, return response

  (all providers exhausted) ──► AllProvidersUnavailable
```

## Components

- **`app/providers.py`** — unified interface over providers via the
  adapter pattern. Two mock providers: one cheap-but-flaky (35% simulated
  failure rate, to demonstrate failover), one expensive-but-reliable.
- **`app/rate_limiter.py`** — token bucket algorithm, one bucket per
  client so no single caller can starve others.
- **`app/circuit_breaker.py`** — the CLOSED → OPEN → HALF_OPEN state
  machine (same pattern as Netflix's Hystrix) that stops hammering a
  provider that's clearly down.
- **`app/cost_tracker.py`** — logs cost per request, aggregatable by
  client or provider.
- **`app/gateway.py`** — orchestrates all of the above in a specific
  order: rate limit first (so over-quota clients never even reach a
  provider), then circuit-breaker-aware routing with fallback.

## Try it yourself

```bash
pip install -r requirements.txt
python run_gateway.py       # simulated traffic burst — demonstrates
                             # fallback, rate limiting, and cost tracking
pytest tests/ -v             # deterministic tests for each mechanism
```

No API keys needed — providers are deterministic mocks so the whole
system runs for free and its failure/fallback behavior is demonstrable
on demand rather than waiting for a real outage.

## Example output

```
[1] OK  provider=provider_b   latency=87ms   -> ...
    (provider_a failed first, gateway fell back automatically)
[6] RATE LIMITED: Client 'demo_client' exceeded their rate limit.

=== Cost Summary ===
Total requests: 5
Total cost: $0.0456
  provider_b: $0.0290
  provider_a: $0.0166
```

## Design decisions worth discussing in an interview

- **Why token bucket over fixed-window rate limiting?** Fixed windows let
  all N requests burst in the first second then go silent — token bucket
  refills continuously and smooths that out.
- **Why per-client buckets instead of one global limit?** Multi-tenant
  isolation — one noisy caller shouldn't be able to degrade service for
  everyone else.
- **Why check the circuit breaker before calling the provider, not just
  catch the exception after?** Proactively skipping a known-bad provider
  avoids paying the latency (and sometimes cost) of a call that's very
  likely to fail anyway.
- **Why does rate limiting happen before provider selection?** An
  over-quota client should be rejected before consuming any gateway
  resources, let alone reaching a (potentially billable) provider call.
- **Why no FastAPI/Redis?** To keep the implementation runnable anywhere
  with zero external dependencies while still faithfully implementing the
  same algorithms production systems use — swapping the in-memory stores
  for Redis-backed ones is a contained change, not a redesign.

## Project structure
```
app/            providers, rate limiter, circuit breaker, cost tracker, gateway
tests/          deterministic tests for each safety mechanism
.github/        CI that runs tests on every push
```
