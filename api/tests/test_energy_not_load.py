"""A fracture energy a plan states as the load, on the pages of the bonded and the bolted joint (ADR-0184 amendment 63, ADR-0236 amendment 22). The plans are written by hand, as a
model wrongly could write them: 0.3 N/mm is also a load's unit. The rule itself is held by `test_fracture_energy.py`, the scarf page by `test_scarf_unused.py`."""

from __future__ import annotations

import json
from typing import Any

import pytest
import test_bolted_planner as bolted
import test_joint_planner as bonded

from anisotropy_api import bolted_planner, energy_not_load, joint_planner
from anisotropy_api.fracture_energy import without_energies, words_of_energies
from anisotropy_api.planner import Checked, decimal_points

LAP: dict[str, Any] = {
    "units": "mm-MPa",
    "adherends": {"load_in": {"name": "skin", "modulus": 70000, "tension_strength": 300}, "load_out": {"name": "doubler", "modulus": 70000, "tension_strength": 300}},
    "steps": [{"length": 25, "load_in_thickness": 2.0, "load_out_thickness": 2.0}],
    "adhesives": [{"name": "film", "shear_modulus": 800, "thickness": 0.2, "shear_strength": 35, "plastic_strain": 0.4}], "applied": {"load": 300}}
ROW = (lambda made: made.get("table", made))(bolted_planner.worked({}, bolted_planner.check_bolted_plan(bolted.ROW_PLAN, decimal_points(bolted.ROW_ASK), {}).steps))
PAGES = {"bonded": (bonded, joint_planner.check_joint_plan, LAP), "bolted": (bolted, bolted_planner.check_bolted_plan, ROW)}
BOTH = pytest.mark.parametrize("page", ["bonded", "bolted"])


def checked(page: str, message: str, *steps: dict[str, Any], **more: Any) -> Checked:
    made, check, table = PAGES[page]
    return check(made.plan(*steps, **more), decimal_points(message), table)


def load(page: str, value: str, unit: str = "N/mm", path: str = "applied.load") -> dict[str, Any]:
    return PAGES[page][0].said(path, value, unit)


def describes(page: str, message: str, *stated: dict[str, Any]) -> dict[str, Any]:
    return PAGES[page][0].step("describe", decimal_points(message), stated=list(stated), whole=False)


def asks(page: str, message: str, question: str = "Does it hold?") -> dict[str, Any]:
    return PAGES[page][0].step("answer", decimal_points(message), question=question, asks="failure")


ENERGIES = [
    ("The film's GIc is 0.9 N/mm.", "0.9", "N/mm"),
    ("Mode I toughness of the adhesive 2.4 N/mm, mode II 5.1 N/mm.", "5.1", "N/mm"),
    ("Data sheet: G1c = 0.95 N/mm, G2c = 2.8 N/mm.", "2.8", "N/mm"),
    ("Its toughness is 1200 N/m.", "1200", "N/m"),
    ("The bond's peel toughness is 6.5 lb/in.", "6.5", "lb/in"),
    ("Fracture energies in N/mm: mode I 0.3, mode II 1.2.", "1.2", "N/mm"),
    ("Mode I 268 and mode II 780 J/m2.", "268", "N/mm"),
]


@pytest.mark.parametrize(("words", "value", "unit"), ENERGIES)
@BOTH
def test_an_energy_is_not_taken_as_the_load_of_a_joint_that_is_set_up(page: str, words: str, value: str, unit: str) -> None:
    out = checked(page, f"{words} Does it hold?", describes(page, words, load(page, value, unit)), asks(page, "Does it hold?"))
    assert not out.steps and out.reasons
    assert out.asking is None or "fracture energ" in out.asking  # never which unit "the load" is in


@pytest.mark.parametrize(("words", "value", "unit"), ENERGIES)
def test_an_energy_is_not_taken_as_the_load_of_a_joint_told_whole(words: str, value: str, unit: str) -> None:
    lap = bonded.with_entry(bonded.GOOD, len(bonded.WHOLE), value=value, unit=unit)
    row = json.loads(json.dumps(bolted.ROW_PLAN))
    row["steps"][0]["args"]["stated"].append(bolted.said("applied.load", value, unit))
    for out in (joint_planner.check_joint_plan(lap, decimal_points(bonded.WHOLE_ASK.replace("The load is 2500 lb/in.", words)), {}),
                bolted_planner.check_bolted_plan(row, decimal_points(bolted.ROW_ASK.replace(" What load", f" {words} What load")), {})):
        assert not out.steps and out.reasons
        assert out.asking is None or "fracture energ" in out.asking


@BOTH
def test_the_planner_is_told_that_the_figure_is_an_energys(page: str) -> None:
    out = checked(page, "The toughness is 1.2 N/mm. The load is 400 N/mm.", describes(page, "The toughness is 1.2 N/mm.", load(page, "1.2")))
    assert out.reasons and "gives 1.2 N/mm to a fracture energy" in out.reasons[0] and out.asking is None


@BOTH
def test_the_load_beside_an_energy_is_taken_and_the_energy_is_listed(page: str) -> None:
    words = "The toughness is 1.2 N/mm. Set the load to 400 N/mm."
    out = checked(page, words, describes(page, "Set the load to 400 N/mm.", load(page, "400")))
    assert out.ok and len(out.steps) == 1 and "400" in out.steps[0]["line"]
    assert [(part["quote"], part["reason"]) for part in out.unread] == [("The toughness is 1.2 N/mm", "fracture_energy")]


@BOTH
def test_a_number_the_words_leave_open_is_asked_about_at_once(page: str) -> None:
    words = "Fracture energies of 268 and 780 J/m2 at 90 N/mm"
    out = checked(page, words, describes(page, words, load(page, "90")))
    assert not out.steps and out.ask_now and out.asking == "Is 90 N/mm the load, or a fracture energy?"


@BOTH
@pytest.mark.parametrize(("answer", "taken"), [("90 N/mm is the load.", True), ("90 N/mm is a fracture energy.", False)])
def test_the_answer_to_it_settles_the_number(page: str, answer: str, taken: bool) -> None:
    words = f"Fracture energies of 268 and 780 J/m2 at 90 N/mm. {answer}"
    out = checked(page, words, describes(page, words, load(page, "90")))
    assert bool(out.steps) is taken
    assert taken or out.asking is None and "to a fracture energy" in out.reasons[0]


@BOTH
def test_energies_to_compare_or_as_cases_are_no_loads(page: str) -> None:
    made = PAGES[page][0]
    words = "Compare fracture energies of 0.3, 0.6 and 1.2 N/mm."
    loads = [load(page, value) for value in ("0.3", "0.6", "1.2")]
    assert not checked(page, words, made.step("compare", words, stated=loads, question=words)).steps
    cases = [{"name": f"case {n}", "stated": [one]} for n, one in enumerate(loads)]
    out = checked(page, words, made.step("compare", words, stated=[], question=words) | {"cases": cases})
    assert not out.steps


@pytest.mark.parametrize("path", ["design.load", "design.shear", "design.force", "held.end.force", "held.end.shear_force", "applied.shear", "applied.stress", "applied.force", "rows.1.bolt_load"])
def test_every_place_a_plan_writes_a_load_in_is_looked_at(path: str) -> None:
    reasons, question = energy_not_load.asked_of([{"path": path, "value": "0.3", "unit": "N/mm"}], "GIc is 0.3 N/mm.")
    assert "gives 0.3 N/mm to a fracture energy" in reasons[0] and question is None


@pytest.mark.parametrize("path", ["steps.1.length", "adhesives.1.thickness", "safety.factor", "adherends.load_in.modulus"])
def test_what_is_no_load_is_not_looked_at(path: str) -> None:
    assert energy_not_load.asked_of([{"path": path, "value": "0.3", "unit": "N/mm"}], "GIc is 0.3 N/mm.") == ([], None)


@BOTH
def test_a_later_step_that_states_the_energy_as_the_load_is_looked_at_too(page: str) -> None:
    words = "Set the load to 400 N/mm. The toughness is 1.2 N/mm."
    out = checked(page, words, describes(page, "Set the load to 400 N/mm.", load(page, "400")), describes(page, "The toughness is 1.2 N/mm.", load(page, "1.2")))
    assert not out.steps and "gives 1.2 N/mm to a fracture energy" in out.reasons[0]


@BOTH
def test_a_question_that_names_the_energy_is_asked_about_too(page: str) -> None:
    """The page works a question at the load it names, and "Its GIc comes to 0.4 N/mm, does it hold?" is no form it knows an energy by."""
    words = "Its GIc comes to 0.4 N/mm, does it hold?"
    out = checked(page, words, asks(page, words, words))
    assert not out.steps and out.asking == "Is 0.4 N/mm the load, or a fracture energy?"
    answered = f"{words} 0.4 N/mm is a fracture energy."
    out = checked(page, answered, asks(page, words, words))
    assert out.ok and [energy_not_load.figures(step["question"]) for step in out.steps] == [[]]


@BOTH
def test_a_message_of_an_energy_alone_changes_nothing_and_says_so(page: str) -> None:
    out = checked(page, "Set the peel fracture energy to 0.3 N/mm.")
    assert not out.steps and out.said and "No fracture energy or toughness is used in this calculation, so “Set the peel fracture energy to 0.3 N/mm” changes nothing." in out.said
    assert page == "bolted" or "The load is still 300 N/mm." in out.said
    assert [part["reason"] for part in out.unread] == ["fracture_energy"]


@BOTH
def test_a_message_with_no_word_of_a_crack_is_checked_as_before(page: str) -> None:
    for words, value in (("Set the load to 0.3 N/mm.", "0.3"), ("The load is 90 N/mm.", "90"), ("The load is now 500 N/mm.", "500")):
        assert checked(page, words, describes(page, words, load(page, value))).ok


# ------------------------------------------------------------------------------------- an energy alone is of no other material

@BOTH
@pytest.mark.parametrize("words", ["GIc = 0.3 N/mm.", "The adhesive has a toughness of 268 J/m2.", "Mode I 268 and mode II 780 J/m2.", "The plates' interlaminar toughness is 268 J/m2."])
def test_an_energy_alone_does_not_ask_whether_the_material_changed(page: str, words: str) -> None:
    out = checked(page, f"{words} Does it hold?", asks(page, "Does it hold?"))
    assert out.ok and out.question is None and out.asking is None
    assert "fracture_energy" in {part["reason"] for part in out.unread}


@BOTH
@pytest.mark.parametrize("words", ["The film is now FM 300 with GIc 1.3 N/mm.", "The skin is titanium with a toughness of 80 N/mm.", "GIc = 0.3 N/mm for the new epoxy paste."])
def test_a_new_material_beside_an_energy_is_still_asked_about(page: str, words: str) -> None:
    out = checked(page, f"{words} Does it hold?", asks(page, f"{words} Does it hold?"))
    assert not out.steps or out.question


@pytest.mark.parametrize(("text", "left"), [
    ("GIc = 0.3 N/mm. Does it hold?", "Does it hold?"),
    ("The load is 300 N/mm and the film has a toughness of 268 J/m2.", "The load is 300 N/mm and the film has a"),
    ("G = 700 MPa for the adhesive", "G = 700 MPa for the adhesive"),
    ("The load is 300 N/mm.", "The load is 300 N/mm."),
])
def test_the_words_of_an_energy_are_blanked_where_they_stand(text: str, left: str) -> None:
    blanked = without_energies(text)
    assert len(blanked) == len(text) and " ".join(blanked.split()).strip(" .").removesuffix(" of") == left.strip(" .")
    assert all(blanked[a:b].strip(" .,;") == "" for a, b in words_of_energies(text))
