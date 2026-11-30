"""Cross-domain preparation tests for the three demonstration corpora."""

import json

import pytest

from scripts.prepare_demos import DEMO_CONFIGS, prepare_demo


@pytest.mark.parametrize("demo_id", sorted(DEMO_CONFIGS))
def test_demo_builds_profile_guard_24_cases_and_agent_spec(demo_id: str, tmp_path) -> None:
    manifest = prepare_demo(demo_id, tmp_path)
    output = tmp_path / demo_id

    assert manifest["evaluation_case_count"] == 24
    assert sum(manifest["evaluation_categories"].values()) == 24
    assert manifest["evaluation_runtime_status"] == "not_run"
    assert (output / "corpus_profile.json").is_file()
    profile = json.loads((output / "corpus_profile.json").read_text(encoding="utf-8"))
    assert profile["root"] == DEMO_CONFIGS[demo_id][0]
    assert not profile["root"].startswith("/")
    assert (output / "requirements.json").is_file()
    assert (output / "groundability.json").is_file()
    assert (output / "eval_set.json").is_file()
    assert (output / "agent_v0.json").is_file()

    evaluation = json.loads((output / "eval_set.json").read_text(encoding="utf-8"))
    specification = json.loads((output / "agent_v0.json").read_text(encoding="utf-8"))
    assert len(evaluation["cases"]) == 24
    assert specification["compiled_after_evaluation"] is True
    assert specification["eval_case_count"] == 24
