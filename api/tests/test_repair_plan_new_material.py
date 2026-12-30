"""A repair whose ply gets another material: the change is made, and no load to failure is worked on strengths nobody stated for it (ADR-0136
amendment 19). Plans written by hand, no model."""

from __future__ import annotations

import copy

import pytest

from anisotropy_api import planner_kinds as kinds

from test_planner_kinds import entry, plan, repair_step
from test_repairs_api import example

PLY = {"name": "carbon epoxy A", "E1": 151000.0, "E2": 8700.0, "G12": 4600.0, "nu12": 0.31, "ply_thickness": 0.19, "nu23": 0.43, "F1t": 2450.0, "F1c": 1380.0, "F2t": 61.0, "F2c": 212.0, "F6": 93.0,
       "fibre_tension_energy": 71.0, "fibre_compression_energy": 64.0, "matrix_tension_energy": 0.27, "matrix_shear_energy": 0.71}
FAILS = "What load does it carry until it fails?"


def held(**without) -> dict:
    out = copy.deepcopy(example())
    out["parent"] = {**PLY, "layup": out["parent"]["layup"]}
    return out


@pytest.mark.parametrize("change, stated", [
    ("Make the laminate a glass epoxy ply: E1 43 GPa, E2 11 GPa, G12 4.2 GPa, nu12 0.27, 0.2 mm thick",
     [("parent.name", "glass epoxy"), ("parent.E1", "43", "GPa"), ("parent.E2", "11", "GPa"), ("parent.G12", "4.2", "GPa"), ("parent.nu12", "0.27"), ("parent.ply_thickness", "0.2", "mm")]),
    ("Change the laminate's E1 to 43 GPa", [("parent.E1", "43", "GPa")])])
def test_the_change_is_made_and_the_run_to_failure_waits_for_the_new_strengths(change, stated):
    steps = [repair_step("describe", change, stated=[entry(*one) for one in stated]), repair_step("plies", FAILS)]
    checked = kinds.check_repair_plan(plan(*steps), f"{change}. {FAILS}", held())
    assert checked.ok and checked.question is None, checked.reasons
    assert [step["tool"] for step in checked.steps] == ["describe"], "no run is planned"
    assert "Not used, as given for the material before: the laminate, " in checked.steps[0]["line"] and "F1t 2,450 MPa" in checked.steps[0]["line"]
    assert checked.unread == [{"quote": FAILS, "reason": kinds.OLD_STRENGTHS}]


def test_a_run_whose_strengths_still_hold_is_planned_as_before():
    ask = f"Make the step length 14 mm. {FAILS}"
    checked = kinds.check_repair_plan(plan(repair_step("set", "Make the step length 14 mm", quantity="step_length", value="14", unit="mm"), repair_step("plies", FAILS)), ask, held())
    assert checked.ok and [step["tool"] for step in checked.steps] == ["set", "plies"] and checked.unread == []


@pytest.mark.parametrize("ask", [FAILS, f"Its F1t is 1000 MPa and its fracture energy 60 N/mm. {FAILS}"])
def test_asked_later_the_page_is_named_as_the_place_for_a_plys_strengths(ask):
    """No message states a ply's strengths, so "What are they?" could not be answered in the conversation."""
    repair = held()
    repair["parent"] = {key: value for key, value in repair["parent"].items() if key[0] != "F" and "energy" not in key}
    checked = kinds.check_repair_plan(plan(repair_step("plies", FAILS)), ask, repair)
    assert checked.ok and checked.question.endswith("State a ply's strengths and fracture energies on the page, under Plies, and say when they are there."), checked.reasons
