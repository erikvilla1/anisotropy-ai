"""The engineer's one yes to a new statement's values before a load (ADR-0243 amendment 8): what counts as a new statement, and that what is shown for
it is what would be worked, with an exchanged value under the side the plan gave it and no result beside it. The approval itself is tested in
`test_scarf_planner.py`. Every value here is our own."""

import json

import pytest

from anisotropy_api import scarf_confirm as sc
from anisotropy_api import scarf_planner as sp
from test_scarf_planner import plan, said, step

PLATES = {"units": ("mm-MPa", None), "laminate.name": ("skin", None), "laminate.thickness": (2.5, "mm"), "laminate.modulus": (57, "GPa"), "laminate.tension_strength": (560, "MPa"),
          "patch.thickness": (3.0, "mm"), "patch.modulus": (74, "GPa"), "patch.tension_strength": (395, "MPa"), "scarf.slope": (45, None),
          "adhesive.thickness": (0.21, "mm"), "adhesive.shear_modulus": (610, "MPa"), "adhesive.shear_strength": (37, "MPa")}


def describe(values, whole=False):
    stated = [{"path": path, "value": value, "unit": unit} for path, (value, unit) in values.items()]
    return {"n": 1, "tool": "describe", "change": {"action": "describe", "stated": stated, "whole": whole}}


def compare(path, *values):
    return {"n": 2, "tool": "compare", "change": {"action": "compare", "path": path, "values": [{"value": value, "unit": unit} for value, unit in values]}}


HELD = sp.worked({}, [describe(PLATES, True)])["table"]


@pytest.mark.parametrize("given, waits", [
    ({"patch.thickness": (3.5, "mm")}, True), ({"laminate.tension_strength": (590, "MPa")}, True), ({"scarf.slope": (30, None), "safety.factor": (1.5, None)}, False),
    ({"patch.thickness": (3.5, "mm"), "patch.modulus": (80, "GPa")}, True), ({"both.tension_strength": (500, "MPa")}, True),
    ({"adhesive.shear_modulus": (700, "MPa"), "adhesive.shear_strength": (35, "MPa")}, False), ({"laminate.name": ("skin", None), "patch.name": ("doubler", None)}, False),
    ({"laminate.tension_strength": (395, "MPa"), "patch.tension_strength": (560, "MPa")}, True), ({"laminate.thickness": (2, "mm"), "patch.thickness": (2.6, "mm")}, True),
    ({"patch.tension_strength": (390, "MPa"), "patch.compression_strength": (310, "MPa")}, True), ({"laminate.F1t": (2100, "MPa"), "laminate.F1c": (1400, "MPa")}, True),
    ({"applied.load": (400, "N/mm")}, False), ({"temperature.cure": (120, "degC"), "temperature.service": (20, "degC")}, False), ({"patch.F2c": (260, "MPa")}, True), ({"both.F2t": (50, "MPa"), "both.F2c": (190, "MPa")}, True), ({"laminate.E1": (150, "GPa"), "patch.E2": (9, "GPa")}, True)])
def test_a_change_waits_for_the_yes_where_it_gives_a_value_of_the_laminate_or_of_the_patch(given, waits):
    assert sc.to_confirm(HELD, [describe(given)]) is waits


def test_a_statement_waits_where_no_scarf_is_held_or_it_is_stated_anew_and_a_comparison_only_of_a_sides_value():
    strengths = compare("patch.tension_strength", (395, "MPa"), (640, "MPa"))
    assert sc.to_confirm({}, [describe({"scarf.slope": (45, None)})]) and sc.to_confirm({}, [])
    assert sc.to_confirm(HELD, [describe({"scarf.slope": (45, None)}, True)])
    assert sc.to_confirm(HELD, [strengths]) and not sc.to_confirm(HELD, [compare("scarf.slope", (20, None), (40, None))])
    assert not sc.to_confirm(HELD, [])


@pytest.mark.parametrize("key", ["thickness", "modulus", "tension_strength"])
def test_an_exchanged_value_is_shown_under_the_side_the_plan_gave_it(key):
    swapped = PLATES | {f"laminate.{key}": PLATES[f"patch.{key}"], f"patch.{key}": PLATES[f"laminate.{key}"]}
    right, wrong = (sp.worked({}, [describe(values, True)]) for values in (PLATES, swapped))
    meant, given = sc.shown_first(right), sc.shown_first(wrong)
    assert (right["table"]["laminate"][key], meant["patch"][key]) == (wrong["table"]["patch"][key], wrong["table"]["laminate"][key]) and given["patch"][key] == right["table"]["laminate"][key]
    assert right["report"]["strength"]["load"] != wrong["report"]["strength"]["load"] or key == "modulus"


def test_what_is_shown_has_the_patch_as_it_is_worked_the_way_it_is_loaded_and_no_result():
    same = {path: value for path, value in PLATES.items() if not path.startswith("patch.")}
    found = sp.worked({}, [describe(same | {"laminate.compression_strength": (480, "MPa"), "applied.load": (-300, "N/mm")}, True)])
    shown = sc.shown_first(found)
    assert shown["patch"] == {"modulus": 57000, "tension_strength": 560, "compression_strength": 480} and shown["direction"] == "compression"
    assert shown["shape"].keys() == set(sc.SHAPE) and shown["shape"]["length"] == pytest.approx(112.5)
    own = sc.shown_first(sp.worked({}, [describe(same | {"patch.thickness": (3, "mm")}, True)]))
    assert own["patch"]["modulus"] == 57000 and own["shape"]["patch_thickness"] == 3
    assert shown["shape"]["patch_thickness"] == 2.5 and str(found["report"]["strength"]["load"]) not in json.dumps(shown)


def test_a_length_searched_for_or_a_comparison_alone_shows_no_answer():
    searched = {path: value for path, value in PLATES.items() if path != "scarf.slope"}
    found = sp.worked({}, [describe(searched | {"applied.load": (380, "N/mm")}, True)])
    assert found["report"]["shape"]["found"] and not {"length", "slope", "angle"} & set(sc.shown_first(found)["shape"])
    several = sp.worked({}, [describe(searched, True), compare("scarf.slope", (20, None), (40, None))])
    assert several["report"] is None and sc.shown_first(several) == {"direction": "tension", "patch": {"thickness": 3.0, "modulus": 74000, "tension_strength": 395}, "shape": None}


ONCE = "Skin first and patch second: 2.5 mm and 3.0 mm, 57 GPa and 74 GPa, 560 MPa and 395 MPa. Scarf 45 to 1. The adhesive layer is 0.21 mm, 610 MPa shear modulus and 37 MPa shear strength."


def planned(message, values, table=None, shows=True):
    """`message` with a plan of `values` through the planner's check, as the page asks for it (`shows`) or by the word rules alone."""
    ask = "What load does it carry?"
    written = [said(path, f"{value:g}", unit) for path, (value, unit) in values.items() if path not in ("units", "laminate.name")]
    raw = plan(step("describe", message[:60], written, not table), step("answer", ask, question=ask, asks="strength"))
    return sp.check_scarf_plan(raw, sp.read_sentence(f"{message} {ask}"), table or {}, shows)


def test_a_question_that_would_only_list_the_values_is_not_asked_before_they_are_shown():
    values = PLATES | {"patch.thickness": (3, "mm")}
    alone, shown = planned(ONCE, values, shows=False), planned(ONCE, values)
    assert alone.ask_now and alone.asking.startswith("Is this right: ") and shown.ok, shown.reasons
    assert sc.to_confirm({}, shown.steps), "so that the engineer's one yes is to the values themselves"


def test_a_question_that_names_two_places_for_a_value_is_still_asked_before_the_values_are_shown():
    loose = "A 2.5 mm skin of 57 GPa is scarfed to a 3 mm patch of 74 GPa. Strengths are 560 MPa and 395 MPa. Scarf 45 to 1. The adhesive layer is 0.21 mm, 610 MPa shear modulus and 37 MPa shear strength."
    asked = planned(loose, PLATES)
    assert asked.ask_now and asked.asking.startswith("Is 560 MPa the strength in tension of ")
