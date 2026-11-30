"""OpenAI-compatible LLM gateway with retry, fallback, and conservative pacing."""

from __future__ import annotations

import math
import os
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv


class LLMError(RuntimeError):
    """Base exception for gateway errors."""


class LLMConfigurationError(LLMError):
    """Raised when provider configuration is incomplete or invalid."""


class LLMAPIError(LLMError):
    """Raised for non-retryable provider API errors."""


class _RetryableProviderError(LLMError):
    """Internal exception used to move to the configured fallback provider."""


@dataclass(frozen=True)
class ProviderSettings:
    """Settings for one OpenAI-compatible provider."""

    base_url: str
    api_key: str
    model: str


@dataclass(frozen=True)
class LLMConfig:
    """Runtime settings for primary and optional fallback providers."""

    provider: str
    providers: Mapping[str, ProviderSettings]
    fallback_provider: str | None = None
    max_retries: int = 2
    timeout_seconds: float = 60.0
    groq_tokens_per_minute: int = 8_000
    groq_min_interval_seconds: float = 7.5

    def __post_init__(self) -> None:
        allowed = {"ollama", "groq", "openrouter"}
        if self.provider not in allowed:
            raise LLMConfigurationError(f"Unsupported provider: {self.provider}")
        if self.fallback_provider and self.fallback_provider not in allowed:
            raise LLMConfigurationError(f"Unsupported fallback: {self.fallback_provider}")
        if self.fallback_provider == self.provider:
            raise LLMConfigurationError("Primary and fallback providers must differ")
        if self.max_retries < 0 or self.timeout_seconds <= 0:
            raise LLMConfigurationError("Retry count and timeout must be non-negative/positive")
        if self.groq_tokens_per_minute <= 0:
            raise LLMConfigurationError("groq_tokens_per_minute must be positive")

    @classmethod
    def from_env(cls) -> LLMConfig:
        """Load provider settings from environment variables and a local .env file."""

        load_dotenv(dotenv_path=Path.cwd() / ".env")
        providers = {
            "ollama": ProviderSettings(
                _setting("OLLAMA_BASE_URL", "http://localhost:11434/v1").rstrip("/"),
                _setting("OLLAMA_API_KEY", "ollama"),
                _setting("OLLAMA_MODEL", "qwen3:8b"),
            ),
            "groq": ProviderSettings(
                _setting("GROQ_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/"),
                _setting("GROQ_API_KEY", ""),
                _setting("GROQ_MODEL", "openai/gpt-oss-20b"),
            ),
            "openrouter": ProviderSettings(
                _setting("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1").rstrip("/"),
                _setting("OPENROUTER_API_KEY", ""),
                _setting("OPENROUTER_MODEL", "openrouter/free"),
            ),
        }
        return cls(
            provider=_setting("PROVIDER", "ollama").strip().lower(),
            providers=providers,
            fallback_provider=_setting("LLM_FALLBACK_PROVIDER", "").strip().lower() or None,
            max_retries=_int_env("LLM_MAX_RETRIES", 2),
            timeout_seconds=_float_env("LLM_TIMEOUT_SECONDS", 60.0),
            groq_tokens_per_minute=_int_env("GROQ_TPM", 8_000),
            groq_min_interval_seconds=_float_env("GROQ_MIN_INTERVAL_SECONDS", 7.5),
        )


@dataclass(frozen=True)
class LLMResponse:
    """Normalized response independent of provider wire format."""

    content: str
    provider: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    latency_ms: float


class TokenBucketPacer:
    """Conservative token bucket with a minimum interval between requests."""

    def __init__(
        self,
        capacity: int,
        refill_per_second: float,
        min_interval_seconds: float,
        sleep: Callable[[float], None] = time.sleep,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        if capacity <= 0 or refill_per_second <= 0:
            raise ValueError("Token bucket capacity and refill rate must be positive")
        if min_interval_seconds < 0:
            raise ValueError("Minimum interval cannot be negative")
        self.capacity = capacity
        self.refill_per_second = refill_per_second
        self.min_interval_seconds = min_interval_seconds
        self._sleep = sleep
        self._monotonic = monotonic
        self._tokens = float(capacity)
        self._last_refill = monotonic()
        self._last_request: float | None = None

    def acquire(self, reserved_tokens: int) -> None:
        """Wait until both the token budget and minimum interval allow a call."""

        reserved_tokens = max(1, reserved_tokens)
        if reserved_tokens > self.capacity:
            raise ValueError(
                f"Estimated request ({reserved_tokens}) exceeds minute budget "
                f"({self.capacity}); reduce the prompt or output cap"
            )
        while True:
            now = self._monotonic()
            elapsed = max(0.0, now - self._last_refill)
            self._tokens = min(
                float(self.capacity),
                self._tokens + elapsed * self.refill_per_second,
            )
            self._last_refill = now
            interval_wait = 0.0
            if self._last_request is not None:
                interval_wait = max(0.0, self.min_interval_seconds - (now - self._last_request))
            token_wait = max(0.0, (reserved_tokens - self._tokens) / self.refill_per_second)
            wait_seconds = max(interval_wait, token_wait)
            if wait_seconds <= 0:
                break
            self._sleep(wait_seconds)
        self._tokens -= reserved_tokens
        self._last_request = self._monotonic()


class LLMClient:
    """Provider-neutral chat client with injectable HTTP clients and clock."""

    _RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}

    def __init__(
        self,
        config: LLMConfig,
        clients: Mapping[str, httpx.Client] | None = None,
        sleep: Callable[[float], None] = time.sleep,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self.config = config
        self._clients = dict(clients or {})
        self._owned_clients: set[str] = set()
        self._sleep = sleep
        self._monotonic = monotonic
        self._request_count = 0
        self._prompt_tokens = 0
        self._completion_tokens = 0
        self._total_tokens = 0
        self._pacer = TokenBucketPacer(
            config.groq_tokens_per_minute,
            config.groq_tokens_per_minute / 60.0,
            config.groq_min_interval_seconds,
            sleep=sleep,
            monotonic=monotonic,
        )

    def __enter__(self) -> LLMClient:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        """Close only HTTP clients created internally by this gateway."""

        for provider in self._owned_clients:
            self._clients[provider].close()
        self._owned_clients.clear()

    @property
    def usage(self) -> dict[str, int]:
        """Return aggregate token and request counters."""

        return {
            "requests": self._request_count,
            "prompt_tokens": self._prompt_tokens,
            "completion_tokens": self._completion_tokens,
            "total_tokens": self._total_tokens,
        }

    def generate(
        self,
        messages: Sequence[Mapping[str, Any]],
        model: str | None = None,
        temperature: float = 0.2,
        max_tokens: int = 512,
    ) -> LLMResponse:
        """Generate a completion using primary and optional fallback providers."""

        if not messages:
            raise ValueError("messages must contain at least one message")
        if max_tokens <= 0:
            raise ValueError("max_tokens must be positive")
        providers = [self.config.provider]
        if self.config.fallback_provider:
            providers.append(self.config.fallback_provider)
        errors: list[str] = []

        for provider in providers:
            settings = self._settings(provider)
            if provider != "ollama" and not settings.api_key.strip():
                errors.append(f"{provider}: API key is not configured")
                continue
            selected_model = model if provider == self.config.provider and model else settings.model
            if provider == "groq":
                self._pacer.acquire(_estimate_tokens(messages, max_tokens))
            try:
                return self._request_with_retries(
                    provider, settings, selected_model, messages, temperature, max_tokens
                )
            except _RetryableProviderError as exc:
                errors.append(f"{provider}: {exc}")
        raise LLMError("No configured provider completed the request. " + " | ".join(errors))

    def _settings(self, provider: str) -> ProviderSettings:
        try:
            return self.config.providers[provider]
        except KeyError as exc:
            raise LLMConfigurationError(f"Missing settings for provider {provider}") from exc

    def _http_client(self, provider: str) -> httpx.Client:
        if provider not in self._clients:
            self._clients[provider] = httpx.Client(
                timeout=httpx.Timeout(self.config.timeout_seconds)
            )
            self._owned_clients.add(provider)
        return self._clients[provider]

    def _request_with_retries(
        self,
        provider: str,
        settings: ProviderSettings,
        model: str,
        messages: Sequence[Mapping[str, Any]],
        temperature: float,
        max_tokens: int,
    ) -> LLMResponse:
        url = f"{settings.base_url.rstrip('/')}/chat/completions"
        headers = {"Authorization": f"Bearer {settings.api_key}"}
        started = self._monotonic()

        for attempt in range(self.config.max_retries + 1):
            self._request_count += 1
            try:
                response = self._http_client(provider).post(
                    url,
                    headers=headers,
                    json={
                        "model": model,
                        "messages": list(messages),
                        "temperature": temperature,
                        "max_tokens": max_tokens,
                    },
                )
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                if attempt < self.config.max_retries:
                    self._sleep(min(0.5 * (2**attempt), 8.0))
                    continue
                raise _RetryableProviderError(
                    f"network error after {attempt + 1} attempt(s): {type(exc).__name__}"
                ) from exc

            if response.status_code in self._RETRYABLE_STATUS_CODES:
                detail = _provider_error_detail(response)
                if response.status_code == 429 and _is_daily_quota_exhausted(response):
                    raise _RetryableProviderError(
                        f"HTTP 429 daily quota exhausted: {detail}"
                    )
                if attempt < self.config.max_retries:
                    self._sleep(_retry_delay(response, attempt))
                    continue
                raise _RetryableProviderError(
                    f"HTTP {response.status_code} after {attempt + 1} attempt(s): {detail}"
                )
            if response.is_error:
                raise LLMAPIError(
                    f"{provider} returned HTTP {response.status_code}; "
                    "check the provider request and credentials"
                )
            try:
                payload = response.json()
                content = payload["choices"][0]["message"]["content"]
            except (ValueError, KeyError, IndexError, TypeError) as exc:
                raise LLMAPIError(
                    f"{provider} returned an invalid chat-completion response"
                ) from exc
            if not isinstance(content, str):
                raise LLMAPIError(
                    f"{provider} returned non-text content; the M0 gateway expects text"
                )

            usage = payload.get("usage") or {}
            prompt_tokens = _nonnegative_int(usage.get("prompt_tokens"))
            completion_tokens = _nonnegative_int(usage.get("completion_tokens"))
            total_tokens = _nonnegative_int(
                usage.get("total_tokens"), prompt_tokens + completion_tokens
            )
            self._prompt_tokens += prompt_tokens
            self._completion_tokens += completion_tokens
            self._total_tokens += total_tokens
            return LLMResponse(
                content=content,
                provider=provider,
                model=str(payload.get("model") or model),
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
                latency_ms=max(0.0, (self._monotonic() - started) * 1000.0),
            )
        raise _RetryableProviderError("request exhausted retry budget")


def _provider_error_detail(response: httpx.Response) -> str:
    """Return safe provider diagnostics without exposing request credentials."""

    try:
        payload = response.json()
        error = payload.get("error", {})
        detail = error.get("message") if isinstance(error, Mapping) else None
    except ValueError:
        detail = None
    detail = str(detail or response.text or "no provider error message")
    headers = (
        "retry-after",
        "x-ratelimit-remaining-requests",
        "x-ratelimit-reset-requests",
        "x-ratelimit-remaining-tokens",
        "x-ratelimit-reset-tokens",
    )
    summary = ", ".join(
        f"{name}={response.headers[name]}"
        for name in headers
        if name in response.headers
    )
    return f"{detail[:500]}" + (f" ({summary})" if summary else "")


def _is_daily_quota_exhausted(response: httpx.Response) -> bool:
    detail = response.text.casefold()
    return any(
        marker in detail
        for marker in (
            "tokens per day",
            "requests per day",
            "daily token limit",
            "daily request limit",
            "(tpd)",
            "(rpd)",
        )
    )


def _retry_delay(response: httpx.Response, attempt: int) -> float:
    """Parse Retry-After seconds or HTTP-date; otherwise use bounded backoff."""

    value = response.headers.get("Retry-After", "").strip()
    if value:
        try:
            return min(60.0, max(0.0, float(value)))
        except ValueError:
            try:
                retry_at = parsedate_to_datetime(value)
                if retry_at.tzinfo is None:
                    retry_at = retry_at.replace(tzinfo=UTC)
                delay = (retry_at - datetime.now(UTC)).total_seconds()
                return min(60.0, max(0.0, delay))
            except (TypeError, ValueError, OverflowError):
                pass
    if response.status_code == 429:
        return min(15.0 * (2**attempt), 120.0)
    return min(0.5 * (2**attempt), 8.0)


def _estimate_tokens(messages: Sequence[Mapping[str, Any]], max_output_tokens: int) -> int:
    """Estimate a safe reservation without downloading a tokenizer."""

    text = "\n".join(str(message.get("content", "")) for message in messages)
    estimated_input = math.ceil(len(text.encode("utf-8")) / 3.5)
    return max(1, estimated_input + max_output_tokens)


def _nonnegative_int(value: Any, default: int = 0) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return default
    return max(0, parsed)


def _load_streamlit_secrets() -> Mapping[str, Any]:
    """Read Streamlit Cloud secrets when running under Streamlit, without leaking errors."""

    try:
        import streamlit as st

        # Streamlit raises while parsing the secrets mapping when no secrets file
        # exists. Materialize it inside the guard so local/CI runs stay optional.
        return dict(st.secrets)
    except Exception:
        return {}


def _setting(name: str, default: str) -> str:
    """Give non-empty environment variables precedence over secrets and defaults."""

    value = os.getenv(name)
    if value is not None and value.strip():
        return value
    secret_value = _load_streamlit_secrets().get(name, default)
    if secret_value is not None and str(secret_value).strip():
        return str(secret_value)
    return default


def _int_env(name: str, default: int) -> int:
    try:
        return int(_setting(name, str(default)))
    except ValueError:
        return default


def _float_env(name: str, default: float) -> float:
    try:
        return float(_setting(name, str(default)))
    except ValueError:
        return default
