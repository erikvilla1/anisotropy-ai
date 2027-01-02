"""A coupon's and a plate's plan card (ADR-0251 amendment 2): what the plan changes with the value before it, the test, load, supports, criterion and ply the
run is worked at, and everything else it is sent, with what it does not take said so. No row may move in what a run is sent without the card moving too,
and every number the card gives for a blank row is held to the module that chooses it for the run."""

import copy
import json
import re
import sys
from pathlib import Path

import pytest

from anisotropy_api import coupon_chosen, coupon_run_card, planner, run_card, run_rows, setup_tools
from anisotropy_engine.library import library_material
from test_planner import COUPON, PLATE, PULLED

RUN = {"tool": "run", "change": None}
WOVEN = "agp370-3501-6s"
OWN = dict(library=None, own_E1="150000", own_E2="9000", own_G12="5000", own_nu12="0.3", ply_thickness="0.13")
STRONG = dict(own_F1t="2000", own_F1c="1200", own_F2t="60", own_F2c="200", own_F6="90")
ALL_BLANK = dict(length=None, width=None, value=None, control=None)
BENT = {"test": "three-point bending", "span": "72", "length": "96", "width": "13"}
HOLE = {"test": "open-hole tension", "hole_diameter": "6"}


def of(content: dict, **rows) -> dict:
    return {**copy.deepcopy(content), "form": {k: v for k, v in {**content["form"], **rows}.items() if v is not None}}


def loaded(**lists) -> dict:
    return {**copy.deepcopy(PLATE), "plate": {"supports": [], "loads": [], "regions": [], **lists}}


def card(content: dict, *changes: dict, every: bool = False, run: bool = True) -> dict:
    held = copy.deepcopy(content)
    made = coupon_run_card.of(content, [*({"tool": "set", "change": c} for c in changes), *([RUN] if run else [])], every)
    assert content == held  # nothing of the setup moves
    return made


def row(key: str, value: str) -> dict:
    return {"action": "row", "key": key, "value": value}


def values(made: dict, *parts: str) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for part in parts or ("worked_at", "rest"):
        for held in made[part]:
            out.setdefault(held["what"], []).extend(held["values"])
    return out


SETUPS = {"coupon": COUPON, "pulled": PULLED, "own": of(COUPON, **OWN), "own with strengths": of(COUPON, **OWN, **STRONG), "bent": of(COUPON, **BENT), "holed": of(COUPON, **HOLE),
          "inches": of(COUPON, units="in-ksi", length="10", width="1", value="2", control="force"), "judged": of(PULLED, criteria="Tsai-Wu", f12_star="-0.5"),
          "boxed": loaded(supports=[{"region": "Edge-Bottom", "dofs": [1, 2, 3], "value": ""}, {"region": "Patch", "dofs": [3], "value": "0.5"}],
                          loads=[{"region": "Edge-Top", "kind": "force", "dof": 2, "total": "2000"}, {"region": "Patch", "kind": "pressure", "pressure": "0.1", "distribution": "sine"}],
                          regions=[{"name": "Patch", "x0": "1", "x1": "6", "y0": "2", "y1": "7"}])}


@pytest.mark.parametrize("every", [False, True])
@pytest.mark.parametrize("name", SETUPS)
def test_no_row_of_a_run_moves_without_its_card_moving(name, every):
    """Each row of the form is given another value in turn: where what the run is sent moves, the card of the same setup must move, and the card of
    a plan that made the change must say it among its changes."""
    content = SETUPS[name]
    before, form, moved = card(content, every=every), content["form"], []
    for f in setup_tools._fields():
        key = f["key"]
        if key in run_rows.SAYS_ONLY or key.startswith("name_") or key == "units":
            continue
        options = [str(o) for o in f.get("words") or [] if str(o) != form.get(key, "")]
        for other in (options[:3] if options else ["7", "8.5"] if f["kind"] in ("number", "whole", "angle") else ["other"]):
            if other == form.get(key, "all" if key == "criteria" else None) or key == "test" and "plate" in (other, form.get("test")):
                continue
            after = of(content, **{key: other})
            if planner.run_values(after, every) == planner.run_values(content, every):
                continue
            moved.append(key)
            assert card(after, every=every) != before, f"{key} = {other} moved what the run is sent and not the card"
            said, was = coupon_run_card.said_of(after, every), coupon_run_card.said_of(content, every)
            assert run_card.card_of(was, said, [])["changes"], f"{key} = {other} is no change on the card"
    assert len(moved) >= 8, moved


@pytest.mark.parametrize("every", [False, True])
@pytest.mark.parametrize("name", SETUPS)
def test_every_number_a_run_is_sent_is_on_its_card(name, every):
    content = SETUPS[name]
    sent = planner.run_values(content, every)
    printed = " ; ".join(v for held in values(card(content, every=every)).values() for v in held).replace("−", "-")
    numbers = {float(n) for n in re.findall(r"(?<![\w.])-?\d+(?:\.\d+)?(?:e-?\d+)?", printed)}
    plate = [v for kind in ("supports", "loads", "regions") for entry in sent.get(kind, []) for k, v in entry.items() if isinstance(v, (int, float)) and k != "dof"]
    flat = [v for key, v in sent.items() if isinstance(v, (int, float)) and key != "form_version"] + plate
    assert len(flat) > 3 and not [v for v in flat if not any(abs(v - n) <= 1e-5 * abs(v) for n in numbers)]


def test_each_support_and_load_of_a_plate_stays_in_sight_old_and_new():
    """A load left on from before is the unsafe case: it is said open beside the plan's own."""
    made = card(PULLED, {"action": "force", "region": "Edge-Left", "dof": 1, "value": "500"})
    assert made["changes"] == [{"what": "Loads", "now": "Edge-Left: force of 500 N along x, on the whole left edge (250 mm)", "was": None}]
    assert values(made, "worked_at")["Loads"] == ["Edge-Top: force of 2000 N along y, on the whole top edge (25 mm)"]
    assert values(made, "worked_at")["Supports"] == ["Edge-Bottom: fixed (encastre), on the whole bottom edge (25 mm)"]
    assert values(card(PLATE), "worked_at")["Loads"] == values(card(PLATE), "worked_at")["Supports"] == ["None"]


def test_two_loads_on_one_region_along_one_direction_are_both_said():
    twice = loaded(loads=[{"region": "Edge-Top", "kind": "force", "dof": 2, "total": t} for t in ("2000", "300")])
    assert [v.split(" N")[0] for v in values(card(twice), "worked_at")["Loads"]] == ["Edge-Top: force of 2000", "Edge-Top: force of 300"]


def test_what_a_plan_changes_is_said_with_the_value_before_it():
    made = card(COUPON, row("width", "12"), row("value", "2000"), row("control", "force"), {"action": "layup", "value": "[45/-45]s"})
    assert {c["what"]: (c["now"], c["was"]) for c in made["changes"]} == {
        "Size": ("Width 12 mm", "Width 25 mm"), "Load": ("A force of 2000 N in total", "A movement of 1 mm"),
        "Laminate": ("[45/−45]s, 4 plies, from the bottom up", "[0/90]s, 4 plies, from the bottom up")}
    assert values(made)["Size"] == ["Length 250 mm"] and "Load" not in values(made)


def test_a_plan_that_runs_nothing_says_what_it_changes_alone():
    made = card(COUPON, row("width", "12"), run=False)
    assert made["changes"] and not made["worked_at"] and not made["rest"] and made["stops"] is None


def test_a_material_change_says_the_strengths_and_the_state_it_was_tested_in():
    made = card(COUPON, row("library", WOVEN))
    change, = (c for c in made["changes"] if c["what"] == "Ply material")
    assert "test condition: " in change["now"] and "test condition: " in change["was"]
    for material, words in ((WOVEN, change["now"]), ("im7-8552", change["was"])):
        held = library_material(material).lamina.strengths
        for key in coupon_run_card.STRENGTHS:
            said = float(re.search(rf"\b{key} ([\d.]+) MPa", words).group(1))
            assert said == pytest.approx(getattr(held, key) / 1e6, rel=1e-4), (material, key)


@pytest.mark.parametrize("rows,said", [({"own_F1t": "1800"}, "F1t 1800 MPa"), ({"criteria": "Tsai-Wu"}, "Failure criterion Tsai-Wu")])
def test_a_row_the_run_does_not_take_is_said_so(rows, said):
    made = values(card(of(COUPON, **rows)))
    assert [what for what, held in made.items() if said in held] == ["Ply material, not used by this run" if "own_F1t" in rows else "Strength check, not used by this run"]


def test_a_setup_the_workspace_does_not_run_stops_before_any_value():
    other = next(t for t in setup_tools._field("test")["words"] if run_rows.another_case({**COUPON["form"], "test": t}))
    made = card(of(COUPON, test=other))
    assert other in made["stops"] and not made["worked_at"] and not made["rest"]


def test_changes_the_setup_does_not_take_are_never_shown_as_none():
    made = card(COUPON, row("width", "12"), row("width", "wide"))
    assert made["stops"].startswith("The setup does not take this plan's changes: ") and not made["rest"]


def test_an_own_ply_short_of_its_strengths_says_that_nothing_is_judged():
    assert values(card(of(COUPON, **OWN, own_F1t="1800")), "worked_at")["Strength check"] == ["Not judged against any strength"]
    assert values(card(of(COUPON, **OWN, **STRONG)), "worked_at")["Strength check"] == ["Judged by maximum stress and Tsai-Hill"]


CHOSEN = [
    {}, ALL_BLANK, {**ALL_BLANK, "units": "in-ksi"}, {**ALL_BLANK, "units": "m-Pa"}, {**ALL_BLANK, "units": "in-psi", "ply_2": None, "symmetric": "no"},
    {**ALL_BLANK, "ply_1": "90", "ply_2": "-90"}, {**ALL_BLANK, "ply_1": "30"}, {"length": None}, {"width": None, "tab_length": "40"}, {"standard": "none"}, {**ALL_BLANK, "standard": "none"},
    OWN, {**OWN, **STRONG}, {**OWN, **ALL_BLANK, "ply_2": None}, {"library": WOVEN}, {**ALL_BLANK, "library": WOVEN, "ply_2": None}, {"element_size": "2"}, {"element_size": "1.5"},
    HOLE, {**ALL_BLANK, **HOLE}, {**BENT, "value": None, "control": None},
    {"test": "three-point bending", "span": "2.8", "length": "4", "width": "0.5", "units": "in-ksi", "overhang": "0"}, {"test": "three-point bending", "span": "40", "overhang": "8"},
    *({"test": "plate", "value": None, "control": None, "length": a, "width": b} for a, b in (("250", "25"), ("300", "200"), ("2000", "8"), ("1", "1"), (None, "25"))),
    {"test": "plate", "element_size": "2.0"}, {"test": "plate", "units": "in-psi", "length": "12", "width": "8", "library": WOVEN}, {**OWN, "test": "plate"}, {**OWN, **STRONG, "test": "plate"}]


@pytest.mark.parametrize("rows", CHOSEN)
def test_what_the_software_chooses_is_what_the_run_chooses(rows, monkeypatch):
    """Every number a card gives for a blank row, and whether a strength is judged, is held to the module that chooses it for the run."""
    monkeypatch.setattr(sys, "path", [str(Path(__file__).parents[2] / "fea/src"), *sys.path])
    from anisotropy_fea import intake, tension_input
    content = of(COUPON, **rows)
    sent = planner.run_values(content, False)
    complete = tension_input.complete_plate if sent.pop("input") == "plate" else tension_input.complete_tension
    built = {b.row: b.value for b in complete(sent)[1]}
    mine = coupon_chosen.chosen({k: str(v) for k, v in content["form"].items() if str(v or "").strip()})
    said = {"standard", "width", "length", "tab_length", "strain_length", "value", "overhang", "element_size", "G13", "G23"}
    assert (coupon_chosen.ROUND_THE_HOLE, coupon_chosen.RINGS) == (intake.HOLE_DEFAULTS["circumferential"], intake.HOLE_DEFAULTS["radial_layers"])
    assert mine == {k: v for k, v in built.items() if k in said and not (k == "standard" and v == "none")}
    judged = values(card(content), "worked_at")["Strength check"]
    assert judged == (["Not judged against any strength"] if built["criteria"] == "none" else ["Judged by maximum stress and Tsai-Hill"])


def test_the_card_gives_each_value_the_software_chose():
    made = values(card(of(COUPON, **ALL_BLANK)))
    assert made["Load"] == ["A movement of 1 mm, chosen by the software"] and "Load" in values(card(of(COUPON, **ALL_BLANK)), "worked_at")
    assert made["Chosen by the software"] == ["Sized by ASTM D3039/D3039M-17", "width 25 mm", "length 250 mm", "tab length 56 mm", "strain measured over 25 mm", "element size 2 mm",
                                              "G13 4688.43 MPa, worked out from the ply", "G23 2987.73 MPa, worked out from the ply"]


def test_every_plan_of_the_two_pages_carries_its_card():
    from test_planner import ASK, GOOD, FakeWriter
    made = planner.make_plan(FakeWriter(GOOD), ASK, PLATE, [])
    assert made.run_card == coupon_run_card.of(PLATE, made.steps, False) and made.run_card["changes"]
    assert json.loads(json.dumps(made.run_card)) == made.run_card
    assert planner.make_plan(FakeWriter(None, None), ASK, PLATE, []).run_card is None
