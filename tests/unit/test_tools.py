"""Safety and behavior tests for the four registered tools."""

from __future__ import annotations

from pathlib import Path

import httpx
import pandas as pd
import pytest

from tool_registry.calculator import safe_calculate
from tool_registry.csv_lookup import csv_lookup
from tool_registry.current_date import get_current_date
from tool_registry.registry import TOOL_REGISTRY, execute_tool
from tool_registry.weather_api import OPEN_METEO_URL, get_weather


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        ("(12 * 3) + 4", 40),
        ("100 / 4", 25),
        ("2 ** 5", 32),
        ("-3 + 5", 2),
    ],
)
def test_calculator_handles_basic_arithmetic(expression: str, expected: int) -> None:
    assert safe_calculate(expression) == expected


@pytest.mark.parametrize(
    "expression",
    [
        "__import__('os').system('echo unsafe')",
        "open('/etc/passwd').read()",
        "x + 1",
        "2 ** 1000",
        "10 / 0",
    ],
)
def test_calculator_rejects_unsafe_or_unbounded_expressions(expression: str) -> None:
    with pytest.raises(ValueError):
        safe_calculate(expression)


def test_csv_lookup_filters_rows_and_confines_paths(tmp_path: Path) -> None:
    documents = tmp_path / "documents"
    documents.mkdir()
    pd.DataFrame(
        [
            {"part_id": "P-100", "quantity": 12, "status": "available"},
            {"part_id": "P-200", "quantity": 3, "status": "backorder"},
            {"part_id": "P-300", "quantity": 30, "status": "available"},
        ]
    ).to_csv(documents / "parts.csv", index=False)

    result = csv_lookup(
        "parts.csv",
        query="P-",
        filters={"quantity": {"operator": "gte", "value": 10}},
        allowed_root=documents,
    )
    assert result["total_matches"] == 2
    assert {row["part_id"] for row in result["rows"]} == {"P-100", "P-300"}

    with pytest.raises(ValueError, match="inside"):
        csv_lookup("../outside.csv", allowed_root=documents)


def test_current_date_timezone_is_validated() -> None:
    result = get_current_date("Asia/Kolkata")
    assert len(result["date"]) == 10
    assert result["timezone"] == "Asia/Kolkata"
    assert result["utc_offset"]


def test_weather_tool_uses_keyless_open_meteo_endpoint() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "api.open-meteo.com"
        assert request.url.path == "/v1/forecast"
        assert request.url.params["current"].startswith("temperature_2m")
        return httpx.Response(
            200,
            json={
                "latitude": 13.08,
                "longitude": 80.27,
                "timezone": "Asia/Kolkata",
                "current": {"temperature_2m": 31.5, "weather_code": 1},
                "current_units": {"temperature_2m": "°C"},
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    result = get_weather(13.08, 80.27, timezone_name="Asia/Kolkata", client=client)
    client.close()

    assert result["current"]["temperature_2m"] == 31.5
    assert result["source"] == "Open-Meteo"


def test_registry_exposes_exactly_four_named_tools_and_enforces_allowlist(tmp_path) -> None:
    assert set(TOOL_REGISTRY) == {
        "csv_lookup",
        "calculator",
        "open_meteo_weather",
        "current_date",
    }
    assert execute_tool("calculator", {"expression": "6 * 7"}) == 42
    with pytest.raises(ValueError, match="not registered"):
        execute_tool("domain_specific_tool", {})
