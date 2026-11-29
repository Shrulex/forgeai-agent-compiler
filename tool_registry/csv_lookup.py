"""Safe CSV lookup tool with optional document-root path confinement."""

from __future__ import annotations

import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pandas as pd

SUPPORTED_OPERATORS = {"eq", "ne", "gt", "gte", "lt", "lte", "contains", "in"}


def csv_lookup(
    file_path: str | Path,
    *,
    query: str = "",
    filters: Mapping[str, Any] | None = None,
    columns: list[str] | None = None,
    limit: int = 20,
    allowed_root: str | Path | None = None,
) -> dict[str, Any]:
    """Search a CSV and return matching rows as JSON-safe dictionaries.

    A filter may be a scalar equality match, or an object such as
    {"operator": "gt", "value": 10}. When allowed_root is provided, absolute
    paths and traversal outside that directory are rejected after resolution.
    """

    if limit < 1 or limit > 500:
        raise ValueError("limit must be between 1 and 500")

    candidate = Path(file_path).expanduser()
    if allowed_root is not None:
        root = Path(allowed_root).expanduser().resolve()
        if not candidate.is_absolute():
            candidate = root / candidate
        path = candidate.resolve()
        try:
            path.relative_to(root)
        except ValueError as exc:
            raise ValueError("CSV path must be inside the configured documents folder") from exc
    else:
        path = candidate.resolve()

    if not path.is_file():
        raise FileNotFoundError(f"CSV file not found: {path}")
    frame = pd.read_csv(path)
    original_columns = [str(column) for column in frame.columns]

    if columns:
        missing = set(columns) - set(original_columns)
        if missing:
            raise ValueError(f"Unknown CSV columns: {sorted(missing)}")
        frame = frame[columns]

    if query:
        query_mask = (
            frame.astype("string")
            .apply(lambda series: series.str.contains(re.escape(query), case=False, na=False))
            .any(axis=1)
        )
        frame = frame.loc[query_mask]

    for column, specification in (filters or {}).items():
        if column not in frame.columns:
            raise ValueError(f"Unknown CSV filter column: {column}")
        if isinstance(specification, Mapping):
            operator_name = str(specification.get("operator", "eq")).lower()
            value = specification.get("value")
        else:
            operator_name = "eq"
            value = specification
        if operator_name not in SUPPORTED_OPERATORS:
            raise ValueError(f"Unsupported filter operator: {operator_name}")
        series = frame[column]
        if operator_name == "eq":
            frame = frame.loc[series == value]
        elif operator_name == "ne":
            frame = frame.loc[series != value]
        elif operator_name == "gt":
            frame = frame.loc[series > value]
        elif operator_name == "gte":
            frame = frame.loc[series >= value]
        elif operator_name == "lt":
            frame = frame.loc[series < value]
        elif operator_name == "lte":
            frame = frame.loc[series <= value]
        elif operator_name == "contains":
            frame = frame.loc[
                series.astype("string").str.contains(re.escape(str(value)), case=False, na=False)
            ]
        elif operator_name == "in":
            if not isinstance(value, list):
                raise ValueError("The 'in' operator requires a list value")
            frame = frame.loc[series.isin(value)]

    total_matches = len(frame.index)
    limited = frame.head(limit).astype(object).where(pd.notna(frame.head(limit)), None)
    rows = limited.to_dict(orient="records")
    return {
        "file_name": path.name,
        "columns": [str(column) for column in frame.columns],
        "total_matches": total_matches,
        "returned_rows": len(rows),
        "truncated": total_matches > len(rows),
        "rows": rows,
    }
