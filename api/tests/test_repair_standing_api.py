"""The Repair agent's self-checks and skills (ADR-0208): every situation the repair's standing names has a skill, each skill a short rule
ending with what to say, the analyze route carries the standing with the skills of its situations, and the exam's answers are what the
API gives now."""

import json
from pathlib import Path

from fastapi.testclient import TestClient

from anisotropy_api import specialists
from anisotropy_api.main import REPAIRS, app
from anisotropy_engine.repair.standing import SITUATIONS

client = TestClient(app, headers={"X-Anisotropy-Actor": "test"})
ROOT = Path(__file__).resolve().parents[2]
EXAM = ROOT / "tests" / "fixtures" / "repair" / "exam"
REPAIR_SKILLS = ("past-the-elastic-limit", "state-the-load", "elastic-trough", "stiffness-balance", "ply-for-ply", "step-slope", "thick-bondline",
                 "peel-at-the-edge")


def test_the_repair_agent_has_a_skill_for_every_situation_its_standing_names_each_ending_with_what_to_say():
    assert specialists.agent("repair").skills == REPAIR_SKILLS
    loaded = [specialists.skill("repair", name) for name in REPAIR_SKILLS]
    assert {situation for found in loaded for situation in found.on} == set(SITUATIONS)
    for found in loaded:
        assert found.loads_when and set(found.on) <= set(SITUATIONS), found.name
        assert "Say: \"" in found.says and found.says.endswith(("\"", "?\"")), found.name
        assert len(found.says.split()) <= 110, f"{found.name}: a skill is a short note, {len(found.says.split())} words"
        assert "strong enough" not in found.says.replace("never call the repair failed or strong enough", ""), found.name  # no verdict
    # the skills are no planner's words: what the repair planner gives the model is unchanged by them
    assert "Say:" not in specialists.load("repair").instructions


def test_the_analyze_route_carries_the_standing_with_the_skills_of_its_situations():
    for path in (ROOT / "engine" / "examples" / "example-patch-repair.toml", ROOT / "engine" / "examples" / "example-external-patch-repair.toml"):
        standing = client.post(REPAIRS, json={"toml": path.read_text(encoding="utf-8")}).json()["standing"]
        assert standing["skills"] == specialists.skills_for("repair", standing["situations"]), path.name
    external = client.post(REPAIRS, json={"toml": (ROOT / "engine" / "examples" / "example-external-patch-repair.toml").read_text(encoding="utf-8")}).json()
    assert [s["name"] for s in external["standing"]["skills"]] == ["peel-at-the-edge"]


def test_each_case_of_the_repair_exam_is_answered_as_its_fixture_holds():
    """tests/fixtures/repair/exam/<case>-answer.json is the API's answer now; write them again with
    `uv run --project api python scripts/make-repair-exam-fixtures.py` when a check or a skill changes."""
    cases = sorted(EXAM.glob("*.toml"))
    assert len(cases) == 8
    for case in cases:
        kept = json.loads((EXAM / f"{case.stem}-answer.json").read_text(encoding="utf-8"))
        sent = client.post(REPAIRS, json={"toml": case.read_text(encoding="utf-8")}).json()
        assert sent["standing"] == kept["standing"] and sent["report"] == kept["report"], case.stem
        assert kept["standing"]["situations"] and kept["standing"]["skills"], case.stem  # each case sets a trap a skill answers
