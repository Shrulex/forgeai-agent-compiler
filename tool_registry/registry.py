"""Metadata registry for the four selectable ForgeAI tools."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from tool_registry.calculator import safe_calculate
from tool_registry.csv_lookup import csv_lookup
from tool_registry.current_date import get_current_date
from tool_registry.weather_api import get_weather


@dataclass(frozen=True)
class ToolSpec:
    """Declarative metadata and handler for one tool."""

    name: str
    description: str
    parameters: dict[str, Any]
    handler: Callable[..., Any]


TOOL_REGISTRY: dict[str, ToolSpec] = {
    "csv_lookup": ToolSpec(
        name="csv_lookup",
        description=(
            "Search rows and apply filters to a CSV file supplied with the agent's documents."
        ),
        parameters={
            "type": "object",
            "properties": {
                "file_path": {"type": "string"},
                "query": {"type": "string"},
                "filters": {"type": "object"},
                "columns": {"type": "array", "items": {"type": "string"}},
                "limit": {"type": "integer", "minimum": 1, "maximum": 500},
            },
            "required": ["file_path"],
            "additionalProperties": False,
        },
        handler=csv_lookup,
    ),
    "calculator": ToolSpec(
        name="calculator",
        description="Evaluate a bounded arithmetic expression without executing Python code.",
        parameters={
            "type": "object",
            "properties": {"expression": {"type": "string"}},
            "required": ["expression"],
            "additionalProperties": False,
        },
        handler=safe_calculate,
    ),
    "open_meteo_weather": ToolSpec(
        name="open_meteo_weather",
        description="Retrieve current weather from the public, keyless Open-Meteo API.",
        parameters={
            "type": "object",
            "properties": {
                "latitude": {"type": "number", "minimum": -90, "maximum": 90},
                "longitude": {"type": "number", "minimum": -180, "maximum": 180},
                "timezone_name": {"type": "string", "default": "auto"},
            },
            "required": ["latitude", "longitude"],
            "additionalProperties": False,
        },
        handler=get_weather,
    ),
    "current_date": ToolSpec(
        name="current_date",
        description="Return the current date and time in a specified IANA timezone.",
        parameters={
            "type": "object",
            "properties": {"timezone_name": {"type": "string", "default": "UTC"}},
            "additionalProperties": False,
        },
        handler=get_current_date,
    ),
}


def get_tool_registry() -> dict[str, dict[str, Any]]:
    """Return model-facing schemas without exposing Python callables."""

    return {
        name: {
            "name": spec.name,
            "description": spec.description,
            "parameters": spec.parameters,
        }
        for name, spec in TOOL_REGISTRY.items()
    }


def execute_tool(
    name: str,
    arguments: Mapping[str, Any],
    *,
    context: Mapping[str, Any] | None = None,
) -> Any:
    """Execute a registered tool after applying runtime-level path confinement."""

    try:
        spec = TOOL_REGISTRY[name]
    except KeyError as exc:
        raise ValueError(f"Tool is not registered: {name}") from exc

    kwargs = dict(arguments)
    if name == "csv_lookup" and context and context.get("documents_root"):
        kwargs["allowed_root"] = context["documents_root"]
    return spec.handler(**kwargs)
