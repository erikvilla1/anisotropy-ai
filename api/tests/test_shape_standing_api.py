"""The CAD agent's shape checks (ADR-0208 amendment 1): every situation they name has a skill, each a short rule ending with what to
say; a part's map and a part stated in sizes are answered with the skills of their situations, and a part the reader cannot judge is
read all the same; the exam's answers are what the API gives now."""

import json
from pathlib import Path

from anisotropy_api import part_start, specialists
from anisotropy_api.main import _shape_standing
from anisotropy_engine.shape_standing import SITUATIONS, map_standing

ROOT = Path(__file__).resolve().parents[2]
EXAM = ROOT / "tests" / "fixtures" / "cad" / "exam"
CAD_SKILLS = ("edge-distance", "hole-spacing", "hole-width", "unit-slip")


def test_the_cad_agent_has_a_skill_for_every_situation_its_shape_checks_name_each_ending_with_what_to_say():
    assert specialists.agent("cad").skills == CAD_SKILLS
    loaded = [specialists.skill("cad", name) for name in CAD_SKILLS]
    assert {situation for found in loaded for situation in found.on} == set(SITUATIONS)
    for found in loaded:
        assert found.loads_when and set(found.on) <= set(SITUATIONS), found.name
        assert "Say: \"" in found.says and found.says.endswith(("\"", "?\"")), found.name
        assert len(found.says.split()) <= 110, f"{found.name}: a skill is a short note, {len(found.says.split())} words"
    # the skills are no planner's words: what the part-start planner gives the model is unchanged by them
    assert "Say:" not in specialists.load("part-start").instructions


def test_a_part_stated_in_sizes_carries_its_shape_with_the_skills_of_its_situations():
    near = {"schema": "anisotropy.drawn-part.v1", "panel": {"length_mm": 300, "width_mm": 60}, "holes": [{"diameter_mm": 10, "at_mm": [30, 15]}]}
    shape = part_start.shape_of(near)
    assert shape["situations"] == ["hole-near-edge"] and [s["name"] for s in shape["skills"]] == ["edge-distance"]


def test_a_map_the_checks_cannot_follow_is_read_with_no_shape():
    broken = {"walls": [{"id": "W1", "holes": [{"id": "H1", "is": "round", "diameter_mm": "ten", "centre_mm": [0, 0, 0]}]}]}
    assert _shape_standing(map_standing, broken) is None
    assert _shape_standing(map_standing, {"walls": [{"id": "W1"}]})["situations"] == []  # a map with little in it is judged as far as it goes


def test_each_case_of_the_cad_exam_is_answered_as_its_fixture_holds():
    """tests/fixtures/cad/exam/<case>-read.json is the API's answer now; write them again with
    `uv run --project api python scripts/make-cad-exam-fixtures.py` when a check or a skill changes."""
    cases = sorted(EXAM.glob("*-read.json"))
    assert len(cases) == 4
    found = set()
    for case in cases:
        kept = json.loads(case.read_text(encoding="utf-8"))
        assert _shape_standing(map_standing, kept["map"]) == kept["shape"], case.stem
        assert kept["shape"]["situations"] and kept["shape"]["skills"], case.stem
        found.update(kept["shape"]["situations"])
    assert found == set(SITUATIONS)
