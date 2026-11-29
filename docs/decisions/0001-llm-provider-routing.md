# ADR 0001: Provider-neutral LLM gateway

- **Status:** Accepted for M0
- **Decision date:** 2026-11-29

## Context

ForgeAI must support local unattended development and a hosted inference option without allowing an LLM provider to control compiler orchestration. The engineering plan identifies Ollama, Groq and OpenRouter as provider options and calls out rate limits as a major reliability risk.

## Decision

Use one HTTPX-based gateway around the OpenAI-compatible chat-completions contract:

- Ollama: http://localhost:11434/v1
- Groq: https://api.groq.com/openai/v1
- OpenRouter: https://openrouter.ai/api/v1

Provider endpoints, keys and model IDs are environment-driven. Ollama uses a local placeholder bearer value; it is not a secret. Remote provider keys are never stored in source.

The gateway:
- Honors Retry-After for HTTP 429 and retries retryable server/network errors with bounded backoff.
- Supports an explicitly configured fallback provider after the primary provider's retry budget is exhausted.
- Does not hide authentication or malformed-request errors by switching providers.
- Tracks request count and reported prompt/completion/total token usage.
- Applies conservative Groq token-bucket and inter-request pacing.
- Allows HTTP clients, sleep and monotonic clock to be injected for deterministic tests.

## Current provider-limit assumptions

The initial Groq defaults use 8,000 TPM and 7.5 seconds minimum spacing for approximately 1,000-token calls. Groq documents limits per organization and exact values can differ by account/model; deployments must check the account's current Limits page.

OpenRouter free-model usage is a fallback only. Its free tier has a much lower daily request ceiling than a complete 24-case evaluation loop, so unattended evaluation should prefer local Ollama or a provider plan with sufficient quota.

## Consequences

- The compiler remains provider-neutral and can be tested without external API keys.
- Local tests can simulate 429, 401, transport failure and successful usage payloads.
- Tool calling, strict JSON output, token-cost accounting and richer telemetry will be added as later milestones require them.
