"""The two lists of a wing's plan (ADR-0251): what the run takes of the wing beside the message, and what the message says that it does not."""

import copy
import tomllib
from pathlib import Path

import pytest

from anisotropy_api import planner, planner_kinds as kinds, wing_run_lists
from anisotropy_api.example_wing import EXAMPLE
from test_planner_kinds import plan, wing_step

EXAMPLE_FILE = tomllib.loads((Path(__file__).parents[2] / "engine/examples/example-wing.toml").read_text())


def lists(ask: str, *steps, wing: dict | None = None, unread=()) -> planner.Planned:
    wing = copy.deepcopy(wing or EXAMPLE_FILE)
    checked = kinds.check_wing_plan(plan(*steps, unread=unread), ask, wing)
    assert checked.ok, checked.reasons
    made = planner.Planned("proposed", steps=checked.steps, unread=checked.unread)
    held, before = copy.deepcopy(wing), copy.deepcopy(checked.steps)
    said = kinds.with_wing_lists(made, ask, wing)
    assert (wing, said.steps) == (held, before)  # nothing of the wing or of the plan moves (VR-101)
    return said


def added(quote: str, count: str = "2", part: str = "skin", **given) -> dict:
    return wing_step("add_plies", quote, part=part, angle="0", count=count, **given)


def test_the_example_is_the_engines_file():
    assert EXAMPLE == {k: v for k, v in EXAMPLE_FILE.items() if k not in ("title", "source")}


@pytest.mark.parametrize("place", ["near the root", "in the inner half", "outboard", "close to the tip"])
def test_a_place_with_no_number_is_said_as_a_stand_in_beside_a_change_of_the_whole_span(place):
    said = lists(f"Add 2 0 degree plies to the skin {place} and run the check", added(f"Add 2 0 degree plies to the skin {place}"),
                 wing_step("check", "run the check"))
    assert said.not_used == []  # words with no number, no named choice: the stand-in carries them
    stand_in = [u["says"] for u in said.also_uses if u["how"] == "stand-in"]
    assert stand_in == [f"2 plies over the whole half span of the skin: the plan took no stretch from “{place}”"]


@pytest.mark.parametrize("words,given", [("from the root to 40% span", {"from": "root", "to": "40"}), ("over the outer 30%", {"from": "30", "to": "tip"}),
                                         ("from the root to 0.5 m from the tip", {"from": "root", "to": "0.5"}), ("from 500 mm to the tip", {"from": "500", "to": "tip"}),
                                         ("along the whole span", {})])
def test_a_place_the_change_took_is_not_listed_however_it_is_written(words, given):
    said = lists(f"add 2 0-degree plies to the skin {words} and run the check", added(f"add 2 0-degree plies to the skin {words}", **given),
                 wing_step("check", "run the check"))
    assert said.not_used == [] and not [u for u in said.also_uses if u["how"] == "stand-in"]


@pytest.mark.parametrize("extra,listed", [("with a gross weight of 3000 N", "gross weight of 3000 N"), ("at a load factor of 6", "load factor of 6"),
                                          ("wet at 82 °C", "82 °C"), ("with a safety factor of 2", "safety factor of 2"), ("in the wet", "wet")])
def test_a_condition_the_wing_does_not_take_is_listed_though_the_run_quotes_it(extra, listed):
    said = lists(f"add 2 0-degree plies to the skin and run the check {extra}", added("add 2 0-degree plies to the skin"),
                 wing_step("check", f"run the check {extra}"))
    assert any(listed in words for words in said.not_used), said.not_used


def test_a_condition_the_wing_already_has_is_not_listed_and_a_changes_aim_is_no_condition():
    said = lists("reduce the skin stress by adding 2 0-degree plies to the skin and run the check at a gross weight of 2700 N",
                 added("reduce the skin stress by adding 2 0-degree plies to the skin"), wing_step("check", "run the check at a gross weight of 2700 N"))
    assert said.not_used == []


@pytest.mark.parametrize("held", ["with a 1.5 ultimate factor", "with a safety factor of 1.5", "at 70 m/s dive speed", "with IM7/8552", "at a load factor of 3.8", "at 3.8 g", "at 3000 m"])
def test_a_value_the_wing_holds_is_not_listed_however_it_is_named(held):
    assert lists(f"run the check {held}", wing_step("check", f"run the check {held}")).not_used == []


def test_a_change_asked_in_words_alone_is_not_listed():
    """What the rule gives up (ADR-0251 amendment 1): no number and no named choice. The card's fixed line stands for it."""
    ask = "add 2 0-degree plies to the skin increase the gross weight and run the check"
    said = lists(ask, added("add 2 0-degree plies to the skin increase the gross weight"), wing_step("check", "run the check"))
    assert said.not_used == []


def test_a_count_no_step_took_is_never_covered_by_half_of_another():
    said = lists("Add 4 0 degree plies to the skin and 2 plies to the web and run the check", added("Add 4 0 degree plies to the skin and 2 plies to the web", "4"),
                 wing_step("check", "run the check"))
    assert any("2" in words for words in said.not_used)


def test_the_wings_own_values_say_whether_they_are_the_examples_or_kept():
    wing = copy.deepcopy(EXAMPLE_FILE)
    wing["envelope"]["gross_weight"] = 3000.0
    wing["material"]["strengths"] = "mean"
    said = lists("work it by hand", wing_step("analyze", "work it by hand"), wing=wing)
    how = {u["says"]: u["how"] for u in said.also_uses}
    flight = next(says for says in how if says.startswith("Flight loads"))
    assert "gross weight 3000 N, load factors 3.8 and −1.52" in flight and how[flight] == "kept"
    assert how["Spar webs: [45/-45/0/0]s, the example's"] == "example"
    assert any("its mean test strengths, which are not design values, kept from before" in says for says in how)
    assert any("the hand calculation puts no load on them" in says for says in how)
    assert not any("mesh" in says for says in how)  # the hand calculation has none


def test_a_changed_parts_new_stack_is_on_its_step_and_the_rest_of_it_is_listed():
    said = lists("add 2 0-degree plies to the spar webs from the root to 40% and run the check",
                 added("add 2 0-degree plies to the spar webs from the root to 40%", part="spar", **{"from": "root", "to": "40"}), wing_step("check", "run the check"))
    webs = [u["says"] for u in said.also_uses if u["says"].startswith("Spar webs")]
    assert webs == ["Spar webs: [45/-45/0/0]s from 40 % to 100 % of the half span, the example's"]


def test_a_plan_that_runs_nothing_has_no_list_of_what_a_run_uses():
    assert lists("add 2 0-degree plies to the skin", added("add 2 0-degree plies to the skin")).also_uses == []


def test_a_wing_in_us_units_with_its_own_material_ribs_and_gust_factors_is_said_whole():
    wing = copy.deepcopy(EXAMPLE_FILE)
    wing["geometry"].pop("rib_spacing")
    wing["geometry"]["ribs"] = [0, 0.3, 1]
    wing["units"] = "US"
    wing["material"] = {"name": "House ply", "E1": 20.0, "E2": 1.3, "G12": 0.7, "nu12": 0.3, "F1t": 300, "F1c": 200, "F2t": 8, "F2c": 30, "F6": 12,
                        "ply_thickness": 0.0055, "density": 0.057}
    wing.pop("rib")
    says = " | ".join(line for line, _ in __import__("anisotropy_api.wing_run_lists", fromlist=["held_by"]).held_by(wing, []))
    assert "half span 2 in" in says and "ribs at 0, 30 and 100 % of the half span" in says and "House ply as typed: E1 20" in says
    assert "example" not in says


def test_every_value_the_software_sets_on_a_wing_is_written_with_its_number():
    source = (Path(__file__).parents[2] / "fea/src/anisotropy_fea/wing_check.py").read_text(encoding="utf-8")
    assert f"ELEMENT_SIZE_MM = {wing_run_lists.ELEMENT_SIZE_MM}" in source
    said = lists("run the check", wing_step("check", "run the check"))
    folded = [u["says"] for u in said.also_uses if u["how"] in ("library", "standard")]
    assert folded and all(any(c.isdigit() for c in line) for line in folded)
    ply = next(line for line in folded if line.startswith("IM7 / 8552"))
    assert "E1 158.5 GPa" in ply and "F1t 2228 MPa" in ply and "B-basis" in ply and "0.18288 mm a ply" in ply  # the example's strengths are B-basis
    assert "An element size of 40 mm in the finite element model, which the software sets" in folded
