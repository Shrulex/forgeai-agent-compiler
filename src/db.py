"""SQLite persistence for ForgeAI runs, evaluation results, diffs, and chat logs."""

from __future__ import annotations

import json
import sqlite3
import uuid
from pathlib import Path
from typing import Any, Iterable, Mapping


DEFAULT_DB_PATH = Path("data/forgeai.db")


class Database:
    """Small SQLite repository with foreign keys enabled on every connection."""

    def __init__(self, path: str | Path = DEFAULT_DB_PATH) -> None:
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(self.path, check_same_thread=False)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys = ON")
        self._initialize()

    def __enter__(self) -> Database:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        self.connection.close()

    def _initialize(self) -> None:
        self.connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS runs (
                run_id TEXT PRIMARY KEY,
                domain_name TEXT NOT NULL,
                brief TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'created',
                best_score REAL,
                best_version TEXT,
                total_tokens INTEGER NOT NULL DEFAULT 0 CHECK(total_tokens >= 0),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS test_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id TEXT NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
                iter_num INTEGER NOT NULL CHECK(iter_num >= 0),
                case_id TEXT NOT NULL,
                passed INTEGER NOT NULL CHECK(passed IN (0, 1)),
                failure_type TEXT,
                latency_ms REAL NOT NULL DEFAULT 0 CHECK(latency_ms >= 0),
                details_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(run_id, iter_num, case_id)
            );

            CREATE TABLE IF NOT EXISTS iteration_diffs (
                diff_id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id TEXT NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
                iter_num INTEGER NOT NULL CHECK(iter_num > 0),
                failure_type TEXT NOT NULL,
                patch_text TEXT NOT NULL,
                rationale TEXT NOT NULL DEFAULT '',
                accepted INTEGER NOT NULL DEFAULT 0 CHECK(accepted IN (0, 1)),
                score_before REAL,
                score_after REAL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS chat_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id TEXT NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
                agent_version TEXT NOT NULL,
                user_msg TEXT NOT NULL,
                response_json TEXT NOT NULL,
                latency_ms REAL NOT NULL DEFAULT 0 CHECK(latency_ms >= 0),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS documents (
                run_id TEXT NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
                doc_id TEXT NOT NULL,
                source_path TEXT NOT NULL,
                file_name TEXT NOT NULL,
                file_type TEXT NOT NULL,
                status TEXT NOT NULL,
                page_count INTEGER NOT NULL DEFAULT 0,
                row_count INTEGER NOT NULL DEFAULT 0,
                chunk_count INTEGER NOT NULL DEFAULT 0,
                columns_json TEXT NOT NULL DEFAULT '{}',
                warnings_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY(run_id, doc_id)
            );

            CREATE INDEX IF NOT EXISTS idx_test_results_run_iteration
                ON test_results(run_id, iter_num);
            CREATE INDEX IF NOT EXISTS idx_chat_logs_run_created
                ON chat_logs(run_id, created_at);
            CREATE INDEX IF NOT EXISTS idx_documents_run
                ON documents(run_id);
            """
        )
        self.connection.commit()

    def create_run(
        self,
        domain_name: str,
        brief: str = "",
        *,
        run_id: str | None = None,
        status: str = "created",
    ) -> str:
        """Create a run and return its ID."""

        selected_id = run_id or str(uuid.uuid4())
        with self.connection:
            self.connection.execute(
                """
                INSERT INTO runs(run_id, domain_name, brief, status)
                VALUES (?, ?, ?, ?)
                """,
                (selected_id, domain_name, brief, status),
            )
        return selected_id

    def update_run(
        self,
        run_id: str,
        *,
        status: str | None = None,
        best_score: float | None = None,
        best_version: str | None = None,
        total_tokens: int | None = None,
    ) -> None:
        """Update only the supplied run fields."""

        allowed = {
            "status": status,
            "best_score": best_score,
            "best_version": best_version,
            "total_tokens": total_tokens,
        }
        updates = {key: value for key, value in allowed.items() if value is not None}
        if not updates:
            return
        assignments = ", ".join(f"{column} = ?" for column in updates)
        values = [*updates.values(), run_id]
        with self.connection:
            cursor = self.connection.execute(
                f"UPDATE runs SET {assignments}, updated_at = CURRENT_TIMESTAMP WHERE run_id = ?",
                values,
            )
            if cursor.rowcount != 1:
                raise KeyError(f"Unknown run_id: {run_id}")

    def add_test_result(
        self,
        run_id: str,
        iter_num: int,
        case_id: str,
        passed: bool,
        *,
        failure_type: str | None = None,
        latency_ms: float = 0.0,
        details: Mapping[str, Any] | None = None,
    ) -> int:
        """Persist one test result. Duplicate case IDs within an iteration are rejected."""

        with self.connection:
            cursor = self.connection.execute(
                """
                INSERT INTO test_results(
                    run_id, iter_num, case_id, passed, failure_type, latency_ms, details_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    iter_num,
                    case_id,
                    int(passed),
                    failure_type,
                    latency_ms,
                    _json_dumps(details or {}),
                ),
            )
        return int(cursor.lastrowid)

    def add_test_results(
        self, run_id: str, iter_num: int, results: Iterable[Mapping[str, Any]]
    ) -> int:
        """Insert a batch of result dictionaries in one transaction."""

        values = []
        for result in results:
            passed = bool(result["passed"])
            values.append(
                (
                    run_id,
                    iter_num,
                    str(result["case_id"]),
                    int(passed),
                    None if passed else result.get("failure_type"),
                    float(result.get("latency_ms", 0.0)),
                    _json_dumps(result.get("details", {})),
                )
            )
        with self.connection:
            self.connection.executemany(
                """
                INSERT INTO test_results(
                    run_id, iter_num, case_id, passed, failure_type, latency_ms, details_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                values,
            )
        return len(values)

    def add_iteration_diff(
        self,
        run_id: str,
        iter_num: int,
        failure_type: str,
        patch_text: str,
        *,
        rationale: str = "",
        accepted: bool = False,
        score_before: float | None = None,
        score_after: float | None = None,
    ) -> int:
        with self.connection:
            cursor = self.connection.execute(
                """
                INSERT INTO iteration_diffs(
                    run_id, iter_num, failure_type, patch_text, rationale,
                    accepted, score_before, score_after
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    iter_num,
                    failure_type,
                    patch_text,
                    rationale,
                    int(accepted),
                    score_before,
                    score_after,
                ),
            )
        return int(cursor.lastrowid)

    def add_chat_log(
        self,
        run_id: str,
        agent_version: str,
        user_msg: str,
        response: Mapping[str, Any],
        *,
        latency_ms: float = 0.0,
    ) -> int:
        with self.connection:
            cursor = self.connection.execute(
                """
                INSERT INTO chat_logs(run_id, agent_version, user_msg, response_json, latency_ms)
                VALUES (?, ?, ?, ?, ?)
                """,
                (run_id, agent_version, user_msg, _json_dumps(response), latency_ms),
            )
        return int(cursor.lastrowid)

    def add_document(
        self,
        run_id: str,
        document: Mapping[str, Any],
    ) -> None:
        """Record an ingested document and its counts/schema for a run."""

        with self.connection:
            self.connection.execute(
                """
                INSERT INTO documents(
                    run_id, doc_id, source_path, file_name, file_type, status,
                    page_count, row_count, chunk_count, columns_json, warnings_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(run_id, doc_id) DO UPDATE SET
                    source_path=excluded.source_path,
                    file_name=excluded.file_name,
                    file_type=excluded.file_type,
                    status=excluded.status,
                    page_count=excluded.page_count,
                    row_count=excluded.row_count,
                    chunk_count=excluded.chunk_count,
                    columns_json=excluded.columns_json,
                    warnings_json=excluded.warnings_json
                """,
                (
                    run_id,
                    document["doc_id"],
                    document["source_path"],
                    document["file_name"],
                    document["file_type"],
                    document["status"],
                    int(document.get("page_count", 0)),
                    int(document.get("row_count", 0)),
                    int(document.get("chunk_count", 0)),
                    _json_dumps(document.get("columns", {})),
                    _json_dumps(document.get("warnings", [])),
                ),
            )

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        row = self.connection.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
        return dict(row) if row else None

    def get_iteration_summary(self, run_id: str) -> list[dict[str, Any]]:
        """Return pass-rate and failure-type aggregates for every iteration."""

        rows = self.connection.execute(
            """
            SELECT iter_num,
                   COUNT(*) AS test_count,
                   SUM(passed) AS passed_count,
                   SUM(1 - passed) AS failed_count
            FROM test_results
            WHERE run_id = ?
            GROUP BY iter_num
            ORDER BY iter_num
            """,
            (run_id,),
        ).fetchall()
        summaries: list[dict[str, Any]] = []
        for row in rows:
            iter_num = int(row["iter_num"])
            test_count = int(row["test_count"])
            passed_count = int(row["passed_count"] or 0)
            failures = self.connection.execute(
                """
                SELECT COALESCE(failure_type, 'unspecified') AS failure_type, COUNT(*) AS count
                FROM test_results
                WHERE run_id = ? AND iter_num = ? AND passed = 0
                GROUP BY failure_type
                ORDER BY failure_type
                """,
                (run_id, iter_num),
            ).fetchall()
            summaries.append(
                {
                    "iter_num": iter_num,
                    "test_count": test_count,
                    "passed_count": passed_count,
                    "failed_count": int(row["failed_count"] or 0),
                    "pass_rate": passed_count / test_count if test_count else 0.0,
                    "failure_counts": {
                        item["failure_type"]: int(item["count"]) for item in failures
                    },
                }
            )
        return summaries

    def get_iteration_diffs(self, run_id: str) -> list[dict[str, Any]]:
        rows = self.connection.execute(
            "SELECT * FROM iteration_diffs WHERE run_id = ? ORDER BY iter_num, diff_id",
            (run_id,),
        ).fetchall()
        return [dict(row) for row in rows]

    def get_chat_logs(self, run_id: str) -> list[dict[str, Any]]:
        rows = self.connection.execute(
            "SELECT * FROM chat_logs WHERE run_id = ? ORDER BY id",
            (run_id,),
        ).fetchall()
        return [
            {**dict(row), "response": json.loads(row["response_json"])}
            for row in rows
        ]

    def get_document_summary(self, run_id: str) -> dict[str, int]:
        row = self.connection.execute(
            """
            SELECT COUNT(*) AS document_count,
                   COALESCE(SUM(page_count), 0) AS page_count,
                   COALESCE(SUM(row_count), 0) AS row_count,
                   COALESCE(SUM(chunk_count), 0) AS chunk_count
            FROM documents
            WHERE run_id = ?
            """,
            (run_id,),
        ).fetchone()
        return {key: int(row[key]) for key in row.keys()}


def _json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)
