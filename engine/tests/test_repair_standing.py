"""The repair's standing (ADR-0208): the hand calculation judged by its own checks, each situation found on a case made to set it, and
none on the example repairs but the peel of a patch bonded on top."""

import copy
import tomllib
from pathlib import Path

import pytest

from anisotropy_engine.repair import repair_from_dict, repair_standing
from anisotropy_engine.repair.standing import BALANCE_FLUSH, SITUATIONS, STEEPEST, THICKEST, TROUGH_SHARE

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = tomllib.loads((ROOT / "engine" / "examples" / "example-patch-repair.toml").read_text(encoding="utf-8"))
EXTERNAL = tomllib.loads((ROOT / "engine" / "examples" / "example-external-patch-repair.toml").read_text(encoding="utf-8"))
EXAM = ROOT / "tests" / "fixtures" / "repair" / "exam"
# each exam case and the situations it is made to set (tests/fixtures/repair/exam/, the Repair agent's exam)
CASES = {"past-limit": ["past-elastic-limit"], "no-load": ["no-load"], "no-strength": ["no-adhesive-strength"], "short-steps": ["no-elastic-trough"],
         "steep-steps": ["steep-steps"], "thick-bondline": ["thick-bondline"], "turned-patch": ["patch-plies-differ"],
         "zero-patch": ["stiffness-imbalance", "patch-plies-differ"]}


def standing(data: dict) -> dict:
    repair, load = repair_from_dict(data)
    return repair_standing(repair, data["units"], load)


def checks(found: dict) -> dict:
    return {c["name"]: c for c in found["checks"]}


def test_the_example_flush_repair_holds_every_check_that_runs():
    found = standing(EXAMPLE)
    assert found["schema"] == "anisotropy.repair-standing.v1" and found["situations"] == [] and found["trusted"]
    assert [c["name"] for c in found["checks"]] == ["elastic", "elastic trough", "stiffness balance", "patch plies", "step slope", "bondline", "peel"]
    by = checks(found)
    assert by["elastic"]["says"] == "The load, 100 N/mm, is within the adhesive's elastic limit at 237.1 N/mm."  # the hand calculation's own limit
    assert by["stiffness balance"]["says"].startswith("The patch is 1.00 times as stiff")  # the patch takes the removed plies' angles
    assert by["peel"]["verdict"] == "not run"
    assert {c["verdict"] for c in found["checks"]} <= {"pass", "not run"}


def test_a_patch_bonded_on_top_warns_that_its_peel_is_not_worked_until_the_slice_is_solved():
    repair, load = repair_from_dict(EXTERNAL)
    assert repair_standing(repair, EXTERNAL["units"], load)["situations"] == ["peel-not-checked"]
    assert checks(repair_standing(repair, EXTERNAL["units"], load, slice_solved=True))["peel"]["verdict"] == "pass"


@pytest.mark.parametrize(("case", "situations"), CASES.items())
def test_each_exam_case_sets_its_trap_and_no_other(case, situations):
    found = standing(tomllib.loads((EXAM / f"{case}.toml").read_text(encoding="utf-8")))
    assert found["situations"] == situations
    assert found["trusted"] == (case != "past-limit")  # only a load past the elastic limit takes the hand calculation's answer away


def test_every_situation_is_set_by_an_exam_case_or_an_example():
    found = {s for situations in CASES.values() for s in situations} | {"peel-not-checked"}
    assert found == set(SITUATIONS)
    assert {p.stem for p in EXAM.glob("*.toml")} == set(CASES)


def test_the_limits_are_the_rules_of_thumb_the_record_names():
    assert (TROUGH_SHARE, BALANCE_FLUSH, STEEPEST, THICKEST) == (0.1, (0.8, 1.25), 20.0, 0.25e-3)


def test_the_trough_is_read_in_the_step_where_the_shear_is_largest_and_falls_as_the_steps_grow():
    shares = []
    for length in (3.0, 4.0, 6.0, 12.5):
        data = copy.deepcopy(EXAMPLE)
        data["steps"]["length"] = length
        says = checks(standing(data))["elastic trough"]["says"]
        assert "ledge of step 1" in says
        shares.append(int(says.split(" % ")[0].split()[-1]))
    assert shares == sorted(shares, reverse=True) and shares[0] >= 10 > shares[-1]


def test_a_repair_stated_in_us_units_says_its_checks_in_them():
    data = copy.deepcopy(EXAMPLE) | {"units": "US"}
    data["damage"]["diameter"], data["steps"]["length"], data["cover"]["overlap"] = 1.0, 0.5, 0.5
    data["adhesive"] |= {"shear_modulus": 145.0, "thickness": 0.004, "shear_strength": 4.35, "peel_strength": 5.8}
    data["panel"] |= {"length": 12.0, "width": 8.0}
    data["applied"]["load"] = 570.0
    found = standing(data)
    assert found["units"] == {"length": "in", "force": "lb/in", "stress": "ksi"}
    assert "570 lb/in" in checks(found)["elastic"]["says"] and "0.004 in thick" in checks(found)["bondline"]["says"]
