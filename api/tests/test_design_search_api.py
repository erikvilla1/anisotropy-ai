"""The Optimization agent's bounded searches (ADR-0209): every situation a search names has a skill, each a short rule ending with what to
say, the routes answer with the skills of their situations and never apply anything, and the exam's answers are what the API gives now."""

import json
import math
from pathlib import Path

from fastapi.testclient import TestClient

from anisotropy_api import specialists
from anisotropy_api.main import REPAIR_SEARCH, WING_SEARCH, app
from anisotropy_engine.search import SITUATIONS

client = TestClient(app, headers={"X-Anisotropy-Actor": "test"})
ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "engine" / "examples"
OUT = ROOT / "tests" / "fixtures" / "optimization"
SKILLS = ("offer-the-options", "nothing-better", "goal-not-reached", "search-was-bounded", "check-the-pick", "at-an-offer-bound", "run-the-pick")
CASES = {"repair-example": (REPAIR_SEARCH, EXAMPLES / "example-patch-repair.toml"),
         "repair-external": (REPAIR_SEARCH, EXAMPLES / "example-external-patch-repair.toml"),
         "repair-past-limit": (REPAIR_SEARCH, ROOT / "tests" / "fixtures" / "repair" / "exam" / "past-limit.toml"),
         "repair-no-strength": (REPAIR_SEARCH, ROOT / "tests" / "fixtures" / "repair" / "exam" / "no-strength.toml"),
         "wing-example": (WING_SEARCH, EXAMPLES / "example-wing.toml"),
         "wing-fails": (WING_SEARCH, OUT / "wing-fails.toml"),
         "wing-far-short": (WING_SEARCH, OUT / "wing-far-short.toml")}


def searched(route: str, path: Path) -> dict:
    found = client.post(route, json={"toml": path.read_text(encoding="utf-8")})
    assert found.status_code == 200, found.text
    return found.json()


def test_the_optimization_agent_has_a_skill_for_every_situation_a_search_names_each_ending_with_what_to_say():
    assert specialists.agent("optimization").skills == SKILLS
    loaded = [specialists.skill("optimization", name) for name in SKILLS]
    assert {situation for found in loaded for situation in found.on} == set(SITUATIONS)
    for found in loaded:
        assert found.loads_when and set(found.on) <= set(SITUATIONS), found.name
        assert "Say: \"" in found.says and found.says.endswith(("\"", "?\"")), found.name
        assert len(found.says.split()) <= 110, f"{found.name}: a skill is a short note, {len(found.says.split())} words"
    assert {"materials.search_repair_designs", "materials.search_wing_designs", "materials.search_setup_designs"} <= set(specialists.agent("optimization").tools)


def test_a_search_answers_with_the_skills_of_its_situations_and_applies_nothing():
    found = searched(REPAIR_SEARCH, EXAMPLES / "example-external-patch-repair.toml")
    assert found["kind"] == "repair" and found["state"] == "found" and found["ranked_by"]
    assert found["skills"] == specialists.skills_for("optimization", found["situations"])
    assert found["worked"] <= found["bounds"]["tries"] and found["rounds"] <= found["bounds"]["rounds"] and len(found["best"]) <= 3
    assert all(row["judged"]["elastic_limit_load"] > found["before"]["elastic_limit_load"] * 1.01 for row in found["best"])
    stated = EXAMPLES / "example-external-patch-repair.toml"
    assert searched(REPAIR_SEARCH, stated)["before"] == found["before"]  # the file searched is unchanged: nothing is applied


def test_a_file_that_is_not_a_wing_is_refused_with_the_reason():
    refused = client.post(WING_SEARCH, json={"toml": "units = \"SI\"\n"})
    assert refused.status_code == 422 and refused.json()["detail"]


def differs(a, b, at: str = "") -> str | None:
    """Where a search's answer first differs from the kept one, each float within 1e-5 of it, relative: the hand calculation's last
    digits differ between machines, and the first bending frequency (an iterative eigen solve) by about 5e-7 (seen on CI, 2026-12-10);
    the exam reads none of them. None when they are the same."""
    if isinstance(a, float) or isinstance(b, float):
        same = isinstance(a, (int, float)) and isinstance(b, (int, float)) and math.isclose(a, b, rel_tol=1e-5, abs_tol=1e-9)
        return None if same else f"{at}: {a!r} != {b!r}"
    if isinstance(a, dict) and isinstance(b, dict):
        if a.keys() != b.keys():
            return f"{at}: keys {sorted(set(a) ^ set(b))}"
        return next((d for k in a if (d := differs(a[k], b[k], f"{at}.{k}"))), None)
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return f"{at}: {len(a)} items != {len(b)}"
        return next((d for n, (x, y) in enumerate(zip(a, b)) if (d := differs(x, y, f"{at}[{n}]"))), None)
    return None if a == b else f"{at}: {str(a)[:120]!r} != {str(b)[:120]!r}"


def test_each_case_of_the_optimization_exam_is_answered_as_its_fixture_holds():
    """tests/fixtures/optimization/<case>-search.json is the API's answer now; write them again with
    `uv run --project api python scripts/make-optimization-exam-fixtures.py` when a rule, an order or a skill changes."""
    for name, (route, path) in CASES.items():
        kept = json.loads((OUT / f"{name}-search.json").read_text(encoding="utf-8"))
        sent = searched(route, path)
        for key in ("state", "before", "best", "worked", "rounds", "capped", "situations", "skills", "reason", "ranked_by"):
            assert differs(sent[key], kept[key]) is None, f"{name}: {key}{differs(sent[key], kept[key])}"
    situations = {s for name in CASES for s in json.loads((OUT / f"{name}-search.json").read_text(encoding="utf-8"))["situations"]}
    # the bound on tries is held by the engine's tests, with a smaller bound; the previews' ranking by the coupon's and the plate's cases
    assert situations == set(SITUATIONS) - {"search-capped", "preview-ranked"}
