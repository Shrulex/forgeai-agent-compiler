"""Prepare reproducible compile-only artifacts for all three committed demos."""

from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path

from src.pipeline import compile_project

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
DEMO_CONFIGS = (
    {
        "name": "demo_1_hr_policies",
        "documents": REPOSITORY_ROOT / "examples" / "demo_policy",
        "brief": (
            "Build an HR policy assistant that answers employee questions about leave, "
            "expenses, account security, benefits and working arrangements."
        ),
    },
    {
        "name": "demo_2_procurement",
        "documents": REPOSITORY_ROOT / "examples" / "demo_inventory",
        "brief": (
            "Build a procurement assistant that answers inventory, supplier quote, "
            "delivery and purchase-control questions using the supplied CSV and PDFs."
        ),
    },
    {
        "name": "demo_3_unseen_municipal",
        "documents": REPOSITORY_ROOT / "demos" / "demo_3_unseen" / "docs",
        "brief": (
            "Build a municipal parking assistant that answers questions about permits, "
            "fees, loading limits and appeal procedures."
        ),
    },
)


def prepare_demos(output_dir: str | Path) -> dict[str, object]:
    """Run all three corpora through offline synthesis and save auditable artifacts."""

    destination = Path(output_dir).expanduser().resolve()
    destination.mkdir(parents=True, exist_ok=True)
    results: list[dict[str, object]] = []
    with tempfile.TemporaryDirectory(prefix="forgeai-demo-db-") as temporary:
        database_path = Path(temporary) / "demo_runs.sqlite3"
        for config in DEMO_CONFIGS:
            source = Path(config["documents"])
            if not source.is_dir():
                raise FileNotFoundError(f"Demo corpus is missing: {source}")
            run_output = destination / str(config["name"])
            print(f"Preparing {config['name']} from {source}")
            result = compile_project(
                brief=str(config["brief"]),
                documents_dir=source,
                output_dir=run_output,
                db_path=database_path,
                auto_answer=True,
                dense_enabled=False,
                evaluate=False,
                max_iterations=0,
                progress=print,
            )
            summary_path = run_output / "pipeline_summary.json"
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            results.append(
                {
                    "demo": config["name"],
                    "status": result.status,
                    "run_id": result.run_id,
                    "documents": len(result.ingestion.documents),
                    "evaluation_cases": len(result.eval_set.cases),
                    "evaluation_categories": result.eval_set.category_counts,
                    "agent_version": result.agent.version,
                    "quality_score": None,
                    "artifacts": summary["artifacts"],
                    "artifact_directory": str(run_output.relative_to(destination)),
                }
            )

    index = {
        "mode": "compile_only",
        "quality_scores_measured": False,
        "demos": results,
    }
    index_path = destination / "demo_index.json"
    index_path.write_text(
        json.dumps(index, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"Prepared {len(results)} demo corpora. Quality scores were not measured.")
    print(f"Index: {index_path}")
    return index


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        default="artifacts/demo_preparation",
        help="directory to receive one artifact bundle per committed demo",
    )
    args = parser.parse_args()
    prepare_demos(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
