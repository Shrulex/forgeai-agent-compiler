"""Unit tests for M0 LLM routing, retry behavior, and pacing."""

from __future__ import annotations

import httpx
import pytest

from src.llm_client import (
    LLMAPIError,
    LLMClient,
    LLMConfig,
    LLMError,
    ProviderSettings,
    TokenBucketPacer,
)


def make_config(
    provider: str = "groq",
    fallback_provider: str | None = None,
    max_retries: int = 1,
) -> LLMConfig:
    return LLMConfig(
        provider=provider,
        fallback_provider=fallback_provider,
        max_retries=max_retries,
        providers={
            "ollama": ProviderSettings("http://localhost:11434/v1", "ollama", "qwen3:8b"),
            "groq": ProviderSettings(
                "https://api.groq.com/openai/v1", "test-groq-key", "openai/gpt-oss-20b"
            ),
            "openrouter": ProviderSettings(
                "https://openrouter.ai/api/v1", "test-router-key", "openrouter/free"
            ),
        },
    )


def ok_payload(model: str = "test-model") -> dict:
    return {
        "model": model,
        "choices": [{"message": {"role": "assistant", "content": "Grounded answer."}}],
        "usage": {"prompt_tokens": 17, "completion_tokens": 9, "total_tokens": 26},
    }


def test_retries_429_using_retry_after_and_records_usage() -> None:
    responses = iter(
        [
            httpx.Response(429, headers={"Retry-After": "1"}),
            httpx.Response(200, json=ok_payload()),
        ]
    )
    client = httpx.Client(transport=httpx.MockTransport(lambda request: next(responses)))
    waits: list[float] = []

    with LLMClient(
        make_config(),
        clients={"groq": client},
        sleep=waits.append,
        monotonic=lambda: 10.0,
    ) as llm:
        result = llm.generate([{"role": "user", "content": "Summarize this policy."}])

    assert result.content == "Grounded answer."
    assert result.provider == "groq"
    assert result.total_tokens == 26
    assert waits == [1.0]
    assert llm.usage == {
        "requests": 2,
        "prompt_tokens": 17,
        "completion_tokens": 9,
        "total_tokens": 26,
    }
    client.close()


def test_daily_token_quota_error_is_reported_without_retries() -> None:
    calls = 0

    def daily_quota(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            429,
            json={
                "error": {
                    "message": "Rate limit reached for tokens per day (TPD): limit 200000."
                }
            },
            headers={
                "x-ratelimit-remaining-tokens": "0",
                "x-ratelimit-reset-requests": "17h",
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(daily_quota))
    with LLMClient(
        make_config(max_retries=3),
        clients={"groq": client},
        sleep=lambda _seconds: None,
        monotonic=lambda: 10.0,
    ) as llm:
        with pytest.raises(LLMError, match="tokens per day"):
            llm.generate([{"role": "user", "content": "Check one fact."}])

    assert calls == 1
    client.close()


def test_falls_back_after_rate_limit_retries_are_exhausted() -> None:
    primary = httpx.Client(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(429, headers={"Retry-After": "0"})
        )
    )
    fallback = httpx.Client(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json=ok_payload("router-model"))
        )
    )
    with LLMClient(
        make_config(fallback_provider="openrouter"),
        clients={"groq": primary, "openrouter": fallback},
        sleep=lambda _seconds: None,
        monotonic=lambda: 10.0,
    ) as llm:
        result = llm.generate([{"role": "user", "content": "Check the facts."}])

    assert result.provider == "openrouter"
    assert result.model == "router-model"
    assert llm.usage["requests"] == 3
    primary.close()
    fallback.close()


def test_authentication_error_is_not_retried_or_hidden_by_fallback() -> None:
    calls = 0

    def unauthorized(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(401, text="invalid key")

    primary = httpx.Client(transport=httpx.MockTransport(unauthorized))
    fallback = httpx.Client(
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json=ok_payload()))
    )
    llm = LLMClient(
        make_config(fallback_provider="openrouter"),
        clients={"groq": primary, "openrouter": fallback},
        sleep=lambda _seconds: None,
        monotonic=lambda: 10.0,
    )

    with pytest.raises(LLMAPIError, match="HTTP 401"):
        llm.generate([{"role": "user", "content": "Hello"}])

    assert calls == 1
    assert llm.usage["requests"] == 1
    primary.close()
    fallback.close()


def test_missing_remote_key_is_reported_without_network_call() -> None:
    providers = dict(make_config().providers)
    providers["groq"] = ProviderSettings("https://api.groq.com/openai/v1", "", "openai/gpt-oss-20b")
    llm = LLMClient(
        LLMConfig(provider="groq", providers=providers),
        sleep=lambda _seconds: None,
        monotonic=lambda: 1.0,
    )

    with pytest.raises(LLMError, match="API key is not configured"):
        llm.generate([{"role": "user", "content": "Hello"}])

    assert llm.usage["requests"] == 0


def test_token_bucket_enforces_minimum_request_interval() -> None:
    class FakeClock:
        def __init__(self) -> None:
            self.now = 0.0
            self.waits: list[float] = []

        def sleep(self, seconds: float) -> None:
            self.waits.append(seconds)
            self.now += seconds

        def monotonic(self) -> float:
            return self.now

    clock = FakeClock()
    pacer = TokenBucketPacer(
        capacity=8_000,
        refill_per_second=8_000 / 60,
        min_interval_seconds=7.5,
        sleep=clock.sleep,
        monotonic=clock.monotonic,
    )
    pacer.acquire(1_000)
    pacer.acquire(1_000)

    assert clock.waits == [7.5]
    assert clock.now == 7.5


def test_from_env_loads_local_dotenv_file(monkeypatch, tmp_path) -> None:
    (tmp_path / ".env").write_text(
        "PROVIDER=groq\nGROQ_API_KEY=local-test-token\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("PROVIDER", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)

    config = LLMConfig.from_env()

    assert config.provider == "groq"
    assert config.providers["groq"].api_key == "local-test-token"


def test_from_env_uses_default_model_when_environment_variable_is_empty(monkeypatch) -> None:
    from src import llm_client

    monkeypatch.setenv("PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "test-groq-key")
    monkeypatch.setenv("GROQ_MODEL", "")
    monkeypatch.setattr(llm_client, "_load_streamlit_secrets", lambda: {})

    config = LLMConfig.from_env()

    assert config.providers["groq"].model == "openai/gpt-oss-20b"


def test_from_env_reads_streamlit_cloud_secrets(monkeypatch) -> None:
    from src import llm_client

    monkeypatch.delenv("PROVIDER", raising=False)
    monkeypatch.delenv("LLM_FALLBACK_PROVIDER", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_MODEL", raising=False)
    monkeypatch.setattr(
        llm_client,
        "_load_streamlit_secrets",
        lambda: {
            "PROVIDER": "groq",
            "GROQ_API_KEY": "streamlit-secret-token",
            "GROQ_MODEL": "openai/gpt-oss-20b",
            "LLM_FALLBACK_PROVIDER": "openrouter",
            "OPENROUTER_API_KEY": "router-secret-token",
        },
    )

    config = LLMConfig.from_env()

    assert config.provider == "groq"
    assert config.providers["groq"].api_key == "streamlit-secret-token"
    assert config.providers["openrouter"].api_key == "router-secret-token"
    assert config.fallback_provider == "openrouter"
