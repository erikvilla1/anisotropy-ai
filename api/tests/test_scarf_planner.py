"""The planner on a flush scarf repair or a scarf joint (ADR-0243 amendment 2): an engineer's sentence read by one call to the model into a plan
of the scarf's own tools, the checks that keep it or refuse it (a slope written any way round, plies, angles and lengths kept apart from it),
what is missing asked for by code all at once with what was stated kept, and the approval that works the scarf. The contract with the page is
`tests/fixtures/planner/scarf-*.json`, written from these answers with ANISOTROPY_WRITE_PLANNER_FIXTURES=1. A scripted client plays the
model: nothing here calls one. Every scarf and sentence here is our own."""

import functools
import json
import uuid

import pytest
from sqlalchemy import text

from anisotropy_api import access
from anisotropy_api import scarf_planner as sp
from anisotropy_api.main import RUN_ID_HEADER, SCARF_PLANS
from anisotropy_api.planner import decimal_points
from anisotropy_api.records import STALE_SCARF
from anisotropy_api.scarf_said import COLDER_OR_WARMER, change_sign, pushed
from anisotropy_engine.scarf import Scarf, scarf_report
from anisotropy_engine.scarf_description import scarf_path

from access_tokens import token
from conftest import instructions, needs_test_database
from schema_limits import assert_within_limits
from test_joint_planner import joints_api  # noqa: F401
from test_planner import calls, scripted
from test_planner_kinds import FIXTURES, contract, run_of


def said(path: str, value: str, unit: str = "") -> dict:
    return {"path": path, "value": value, "unit": unit}


def step(tool: str, quote: str, stated=(), whole=None, question=None, asks=None) -> dict:
    return {"tool": tool, "args": {"stated": list(stated), "whole": whole, "question": question, "asks": asks}, "quote": quote}


def plan(*steps, question=None, unread=()) -> dict:
    return {"steps": list(steps), "question": question, "unread": list(unread)}


PLY_SAID = ("Each ply is 0.13 mm: E1 150 GPa, E2 9.2 GPa, G12 4.8 GPa, nu12 0.31, strengths 2300, 1400, 62, 240 and 88 MPa. The film is 0.2 mm thick, "
            "G 700 MPa, 34 MPa in shear, with 30 % plastic strain.")
PLY = [said("both.ply_thickness", "0.13", "mm"), said("both.E1", "150", "GPa"), said("both.E2", "9.2", "GPa"), said("both.G12", "4.8", "GPa"), said("both.nu12", "0.31"),
       *(said(f"both.{key}", value, "MPa") for key, value in (("F1t", "2300"), ("F1c", "1400"), ("F2t", "62"), ("F2c", "240"), ("F6", "88"))),
       said("adhesive.thickness", "0.2", "mm"), said("adhesive.shear_modulus", "700", "MPa"), said("adhesive.shear_strength", "34", "MPa"), said("adhesive.plastic_strain", "30", "%")]
LAYUP = said("laminate.layup", "[45/0/-45/90]2s")

SLOPE_ASK = f"A [45/0/-45/90]2s skin is repaired with a flush scarf of 25 to 1, the same plies put back. {PLY_SAID} What load does it carry in tension, and what fails first?"
SLOPE_PLAN = plan(step("describe", "A [45/0/-45/90]2s skin is repaired with a flush scarf of 25 to 1", [LAYUP, said("laminate.name", "skin"), said("scarf.slope", "25"), *PLY], True),
                  step("answer", "What load does it carry in tension, and what fails first?", question="What load does it carry, and what fails first?", asks="strength"))
LENGTH_ASK = f"How long must a scarf in a [45/0/-45/90]2s laminate be to carry 380 N/mm? {PLY_SAID}"
LENGTH_PLAN = plan(step("describe", "a scarf in a [45/0/-45/90]2s laminate", [LAYUP, said("scarf.find", "length"), said("applied.load", "380", "N/mm"), *PLY], True),
                   step("answer", "How long must a scarf in a [45/0/-45/90]2s laminate be to carry 380 N/mm?", question="How long must the scarf be?", asks="length"))
PLATE_ASK = ("Two 0.12 in plates, aluminium at 10.3 Msi and 66 ksi and titanium at 16 Msi and 130 ksi, meet in a 1:20 scarf joint with 0.008 in of adhesive, 90 ksi shear modulus and "
             "4.5 ksi strength, linear to failure. It cured at 250 °F and is used at 70 °F; the expansions are 13e-6 per °F for the aluminium and 4.9e-6 per °F for the titanium. Where does the bond's stress peak?")
PLATE = [said("laminate.name", "aluminium"), said("patch.name", "titanium"), said("laminate.thickness", "0.12", "in"), said("patch.thickness", "0.12", "in"), said("laminate.modulus", "10.3", "Msi"),
         said("laminate.tension_strength", "66", "ksi"), said("patch.modulus", "16", "Msi"), said("patch.tension_strength", "130", "ksi"), said("scarf.slope", "1:20"),
         said("adhesive.thickness", "0.008", "in"), said("adhesive.shear_modulus", "90", "ksi"), said("adhesive.shear_strength", "4.5", "ksi"), said("adhesive.plastic_strain", "0"),
         said("temperature.cure", "250", "°F"), said("temperature.service", "70", "°F"), said("laminate.thermal_expansion", "13e-6", "per °F"), said("patch.thermal_expansion", "4.9e-6", "per °F")]
PLATE_PLAN = plan(step("describe", "Two 0.12 in plates, aluminium at 10.3 Msi and 66 ksi and titanium at 16 Msi and 130 ksi, meet in a 1:20 scarf joint", PLATE, True),
                  step("answer", "Where does the bond's stress peak?", question="Where does the bond's stress peak?", asks="bond"))
COMPARE_ASK = f"Compare scarfs of 10, 20 and 40 to 1 in a [45/0/-45/90]2s laminate. {PLY_SAID}"
COMPARE_PLAN = plan(step("describe", "a [45/0/-45/90]2s laminate", [LAYUP, *PLY], True),
                    step("compare", "Compare scarfs of 10, 20 and 40 to 1", [said("scarf.slope", n) for n in ("10", "20", "40")], question="How do the three slopes compare?"))
# Two alike plates of 3 mm: by hand the bond carries 35 MPa over 30 mm, 1050 N/mm, and the plate 500 MPa over 3 mm, 1500 N/mm.
ALIKE = ("A 3 mm plate of 60 GPa and 500 MPa is repaired with a flush scarf of 10 to 1, the same plate put back. The adhesive is 0.15 mm thick, 800 MPa in shear modulus, 35 MPa in shear strength, "
         "with a plastic strain of 0.4.")
ALIKE_VALUES = [said("both.thickness", "3", "mm"), said("both.modulus", "60", "GPa"), said("both.tension_strength", "500", "MPa"), said("scarf.slope", "10"), said("adhesive.thickness", "0.15", "mm"),
          said("adhesive.shear_modulus", "800", "MPa"), said("adhesive.shear_strength", "35", "MPa"), said("adhesive.plastic_strain", "0.4")]
FACTOR_ASK = f"{ALIKE} What is the largest load it can carry with a factor of safety of 2?"
FACTOR_PLAN = plan(step("describe", "A 3 mm plate of 60 GPa and 500 MPa is repaired with a flush scarf of 10 to 1", [*ALIKE_VALUES, said("safety.factor", "2")], True),
                   step("answer", "What is the largest load it can carry with a factor of safety of 2?", question="What is the largest load it can carry?", asks="strength"))
FACTOR_HELD_ASK = f"{ALIKE} The load is 600 N/mm. The factor of safety is 2. Will it hold?"
FACTOR_HELD_PLAN = plan(step("describe", "A 3 mm plate of 60 GPa and 500 MPa is repaired with a flush scarf of 10 to 1", [*ALIKE_VALUES, said("applied.load", "600", "N/mm"), said("safety.factor", "2")], True),
                        step("answer", "Will it hold?", question="Will it hold?", asks="strength"))
FACTOR_LENGTH_ASK = f"{ALIKE.replace(' of 10 to 1', '')} How long must the scarf be to carry 600 N/mm with a factor of safety of 1.5?"
FACTOR_LENGTH_PLAN = plan(step("describe", "A 3 mm plate of 60 GPa and 500 MPa is repaired with a flush scarf", [*(v for v in ALIKE_VALUES if v["path"] != "scarf.slope"), said("scarf.find", "length"), said("applied.load", "600", "N/mm"), said("safety.factor", "1.5")], True),
                          step("answer", "How long must the scarf be to carry 600 N/mm with a factor of safety of 1.5?", question="How long must the scarf be?", asks="length"))
FACTOR_COMPARE_ASK = f"{ALIKE.replace(' of 10 to 1', '')} The load is 600 N/mm with a factor of safety of 2. Compare slopes of 8, 10 and 12 to 1."
FACTOR_COMPARE_PLAN = plan(step("describe", "A 3 mm plate of 60 GPa and 500 MPa is repaired with a flush scarf", [*(v for v in ALIKE_VALUES if v["path"] != "scarf.slope"), said("applied.load", "600", "N/mm"), said("safety.factor", "2")], True),
                           step("compare", "Compare slopes of 8, 10 and 12 to 1", [said("scarf.slope", n) for n in ("8", "10", "12")], question="How do the slopes compare?"))


def without(raw: dict, *paths: str) -> dict:
    copied = json.loads(json.dumps(raw))
    copied["steps"][0]["args"]["stated"] = [e for e in copied["steps"][0]["args"]["stated"] if e["path"] not in paths]
    return copied


def with_entry(raw: dict, at: str, value: str, unit: str = "") -> dict:
    copied = without(raw, at)
    copied["steps"][0]["args"]["stated"].append(said(at, value, unit))
    return copied


def worked(raw: dict, ask: str, table: dict | None = None) -> dict:
    checked = sp.check_scarf_plan(raw, decimal_points(ask), table or {})
    assert not checked.reasons, checked.reasons
    return sp.worked(table or {}, checked.steps)


@functools.lru_cache
def the_slope() -> dict:
    return worked(SLOPE_PLAN, SLOPE_ASK)


def change(ask: str, *entries: dict, table: dict | None = None) -> dict:
    """What a sentence that only states values leaves of a scarf."""
    return worked(plan(step("describe", ask, entries, False)), ask, table or the_slope()["table"])


# ------------------------------------------------------------------------------------------- what the model is shown and asked for

def test_the_model_sees_the_scarfs_values_and_never_its_names():
    view = sp.scarf_view("What fails first?", worked(PLATE_PLAN, PLATE_ASK)["table"])
    shown = view["scarf"]
    assert "titanium" not in json.dumps(shown) and shown["laminate"]["modulus"] == "10.3 Msi" and shown["temperature"]["cure"] == "250 degF" and shown["scarf"]["slope"] == 20
    assert [tool["name"] for tool in view["tools"]] == ["describe", "answer", "compare"] == list(sp.SCARF_TOOLS)
    assert sp.scarf_view("x", {})["scarf"] is None and "typical" not in view
    schema = sp.scarf_schema()
    assert_within_limits(schema)
    assert schema["properties"]["steps"]["items"]["properties"]["args"]["required"] == list(sp.SCARF_ARGS)


def test_every_path_the_model_is_shown_is_one_the_engine_takes_and_the_other_way_round():
    from anisotropy_engine.scarf_description import _TABLES
    shown = {path.replace(sp._SIDE, side) for path in sp.PATH_WORDS for side in ("laminate", "patch", "both")}
    assert all(scarf_path(path) for path in shown)
    taken = {f"{table}.{key}" for table, keys in _TABLES.items() for key in keys if key not in ("library", "dataset")} | {"units"}
    assert taken == shown


# ------------------------------------------------------------------------------------------- a slope, written as engineers write one

@pytest.mark.parametrize("words, value", [("20 to 1", "20"), ("20:1", "20:1"), ("1:20", "1:20"), ("1 in 20", "1 in 20"), ("1/20", "1/20"), ("20-to-1", "20"), ("20 : 1", "20 : 1"),
                                          ("20h:1v", "20"), ("twenty to one", "20"), ("1 to 20", "20"), ("20 times the thickness", "20")])
def test_a_slope_is_read_whichever_way_it_is_written(words, value):
    left = change(f"Make the scarf {words} instead", said("scarf.slope", value))["table"]
    assert left["scarf"] == {"slope": 20}


@pytest.mark.parametrize("words, entry, scarf", [
    ("Use a 5 % slope", said("scarf.slope", "=1/5 %"), {"slope": 20}),
    ("Taper it at 3 degrees", said("scarf.angle", "3", "degrees"), {"angle": 3}),
    ("Taper it at 3°", said("scarf.angle", "3", "°"), {"angle": 3}),
    ("Give it 3.2 mm per ply", said("scarf.length_per_ply", "3.2", "mm per ply"), {"length_per_ply": 3.2}),
    ("Give it 3.2 mm/ply", said("scarf.length_per_ply", "3.2", "mm"), {"length_per_ply": 3.2}),
    ("Make the scarf 2 in long", said("scarf.length", "2", "in"), {"length": 50.8}),
    ("The cut is 130 mm across at the surface over a 30 mm hole", said("scarf.length", "=(130 mm - 30 mm)/2"), {"length": 50}),
    ("What about 30?", said("scarf.slope", "30"), {"slope": 30}),
])
def test_each_way_of_giving_the_length_takes_the_place_of_the_slope(words, entry, scarf):
    raw = plan(step("describe", words, [entry], False)) if words != "What about 30?" else \
        plan(step("describe", "30", [entry], False), step("answer", words, question="What does it carry?", asks="strength"))
    assert worked(raw, words, the_slope()["table"])["table"]["scarf"] == pytest.approx(scarf)


@pytest.mark.parametrize("words, entry, reason", [
    ("Remove 20 plies of it", said("scarf.slope", "20"), "does not give 20 as a slope"),
    ("Make the bond 20 mm long", said("scarf.slope", "20"), "does not give 20 as a slope"),
    ("Taper it at 3 degrees", said("scarf.slope", "3"), "does not give 3 as a slope"),
    ("Make the scarf 20 to 1", said("scarf.angle", "20", ""), "as a slope, not as an angle"),
    ("Use a slope of 0.05", said("scarf.slope", "0.05"), "wrong way up"),
    ("Make the scarf 20 to 1", said("scarf.slope", "30"), "not a number the sentence writes"),
    ("Use a film with 30 % plastic strain", said("adhesive.plastic_strain", "30"), "percentage"),
    ("Check it at 200 N/mm", said("applied.direction", "compression"), "does not say that the repair is pushed"),
    ("Make the laminate [0/90]4s", said("laminate.layup", "[0/45]4s"), "not a layup the sentence writes"),
    ("Make the bond line 0.3 mm thick", said("adhesive.thickness", "0.3"), "with no unit"),
    ("Cool it by 150 °C", said("temperature.change", "150", "°C"), "negative"),
])
def test_a_value_that_is_not_the_sentences_is_refused(words, entry, reason):
    checked = sp.check_scarf_plan(plan(step("describe", words, [entry], False)), words, the_slope()["table"])
    assert any(reason in why for why in checked.reasons), checked.reasons


@pytest.mark.parametrize("words, sign", [
    ("It was cured 60 °C above the service temperature.", -1), ("It was cured 60 °C hotter than it is used.", -1), ("The bond was made 60 °C warmer than service.", -1),
    ("Bonded 60 °C below its service temperature.", 1), ("It is used 60 °C below the cure.", -1), ("The temperature falls by 60 °C.", -1), ("It is heated by 60 °C in service.", 1),
    ("It is used 60 °C colder than it was cured.", -1), ("A hot cured film; in service the temperature drops 60 °C.", -1), ("The hot cured film sees a change of 60 °C down.", None),
    ("Cured hot, it is used 60 °C lower.", -1), ("Cured, as usual, 60 °C hotter than service.", -1), ("After curing it cools by 60 °C.", -1), ("It cools 60 °C from the cure.", -1),
    ("The part is 60 °C hotter in service than at cure.", 1), ("The cure temperature is 60 °C higher than the service temperature.", -1),
    ("Does it hold when the temperature rises by 60 °C? The load stays below 200 N/mm.", 1), ("The temperature rises by 60 °C in service. The lower plate is the titanium.", 1),
    ("The temperature change is -60 °C.", -1), ("ΔT = 60 °C", 1), ("Compare drops of 40, 60 and 80 °C.", -1), ("Cool it by 60 °C. It was heated before.", -1),
    # not plain, so asked: no way told, heated to cure, a change from the room's temperature, two that differ
    ("The temperature change is 60 °C.", None), ("It was heated by 60 °C to cure.", None), ("It was cured 60 °C above room temperature.", None), ("The cured joint is used 60 °C below room temperature.", None),
    ("It rises by 60 °C and later falls by 60 °C.", None),
    # the answer to the question asked back, and only a whole one
    ("The temperature change is 60 °C. Colder.", -1), ("The temperature change is 60 °C.\nIt is warmer in use", 1), ("The temperature change is 60 °C. The lower plate is the titanium.", None),
])
def test_a_temperature_changes_sign_is_read_with_what_it_is_said_of_or_asked_about(words, sign):
    assert change_sign(60, words) == sign
    for value in (-60, 60):
        checked = sp.check_scarf_plan(plan(step("describe", words, [said("temperature.change", str(value), "°C")], False)), words, the_slope()["table"])
        assert any(why.startswith("step 1") for why in checked.reasons) is (sign is None or value * sign < 0), (value, checked.reasons)
        assert (checked.asking == COLDER_OR_WARMER) is (sign is None)


@pytest.mark.parametrize("words, is_push", [
    ("Push it with 300 N/mm", True), ("It is loaded in compression, 300 N/mm", True), ("It carries 300 N/mm in compression", True), ("What load does it carry in compression?", True),
    ("The compressive load is 300 N/mm", True), ("How much compression can it take?", True), ("It must hold a push of 300 N/mm", True), ("The clamp pushed with 5 bar in the cure", False),
    ("What does it carry in tension and what in compression?", False), ("The film was compressed to 0.2 mm in the cure", False),
    ("Its strengths are 2300 MPa in tension and 1400 MPa in compression", False), ("The plates were clamped in compression during the cure. What load does it carry?", False), ("It carries 300 N/mm", False)])
def test_a_push_is_not_worked_as_a_pull(words, is_push):
    assert pushed(words) is is_push
    held = the_slope()["table"]
    first = step("answer", words, question=words, asks="strength") if words.endswith("?") else step("describe", words, [said("scarf.slope", "30")], False)
    reasons = sp.check_scarf_plan(plan(first), words + (" with a scarf of 30 to 1" if first["tool"] == "describe" else ""), held).reasons
    assert any(sp.PUSHED in why for why in reasons) is is_push, reasons
    if is_push:
        assert change(words, said("applied.direction", "compression"))["report"]["direction"] == "compression"


def test_a_load_with_no_unit_is_asked_about_and_not_taken_as_the_tables():
    held = change("It carries 30 kN on 100 mm", said("applied.force", "30", "kN"), said("applied.width", "100", "mm"))["table"]
    assert held["applied"]["load"] == pytest.approx(300)
    checked = sp.check_scarf_plan(plan(step("describe", "Raise the load to 45", [said("applied.load", "45")], False)), "Raise the load to 45", held)
    assert checked.asking.startswith("Which unit is the load of 45 in") and not checked.ok


def test_a_part_of_an_inch_in_words_is_read_as_a_number():
    read = {"tapered half an inch per ply": "0.5 inch per ply", "a half-inch per ply": "0.5 inch per ply", "a quarter inch bond": "0.25 inch bond", "three quarters of an inch long": "0.75 inch long",
            "one and a half inch long": "and a half inch", "cut the panel in half, 3 inch each": "in half, 3 inch"}
    for words, digits in read.items():
        assert digits in sp.read_sentence(words), words
    words = sp.read_sentence("Taper it half an inch per ply")
    assert change(words, said("scarf.length_per_ply", "0.5", "inch per ply"))["table"]["scarf"] == {"length_per_ply": 12.7}


# ------------------------------------------------------------------------------------------- plans worked

def test_a_scarf_of_plies_is_read_and_worked_with_the_removed_plies_put_back():
    done = the_slope()
    assert "patch" not in done["table"] and done["table"]["adhesive"]["plastic_strain"] == 0.3
    assert done["report"]["shape"]["slope"] == pytest.approx(25) and done["report"]["strength"]["load"] > 0
    repeated = with_entry(SLOPE_PLAN, "patch.layup", "[45/0/-45/90]2s")
    assert worked(repeated, SLOPE_ASK)["table"] == done["table"], "the patch that repeats the laminate is the plies put back"


def test_the_length_a_load_needs_is_found_and_no_slope_is_asked_for():
    done = worked(LENGTH_PLAN, LENGTH_ASK)
    assert done["missing"] == [] and done["report"]["shape"]["found"] and done["report"]["lengths"]["whole"]["length"] > 0
    assert "length to be found from the load" in sp.check_scarf_plan(LENGTH_PLAN, LENGTH_ASK, {}).steps[0]["line"]


def test_two_plates_with_a_cure_are_read_in_inches_and_pounds():
    done = worked(PLATE_PLAN, PLATE_ASK)
    assert done["table"]["units"] == "US" and done["table"]["temperature"] == {"cure": 250, "service": 70} and done["table"]["adhesive"]["plastic_strain"] == 0
    assert done["table"]["patch"]["thermal_expansion"] == pytest.approx(4.9e-6) and done["report"]["shape"]["length"] == pytest.approx(2.4)


def test_only_what_is_missing_is_asked_for_and_the_answer_completes_it():
    left = worked(without(SLOPE_PLAN, "scarf.slope", "both.G12", "adhesive.thickness"), SLOPE_ASK)
    assert left["report"] is None and left["missing"] == ["the laminate's ply in-plane shear modulus", "the adhesive's thickness", "the scarf's slope, angle or length, or the load it must carry"]
    assert left["question"].endswith("?") and left["table"]["laminate"]["E1"] == 150000
    ask = "4.8 GPa, 0.2 mm and 1 in 25"
    full = worked(plan(step("describe", ask, [said("both.G12", "4.8", "GPa"), said("adhesive.thickness", "0.2", "mm"), said("scarf.slope", "1 in 25")], False)), ask, left["table"])
    assert full["table"] == the_slope()["table"]


def test_the_model_asking_for_a_value_is_told_to_plan_what_is_stated():
    checked = sp.check_scarf_plan(plan(question="What is the slope of the scarf's length?"), SLOPE_ASK, {})
    assert checked.question is None and checked.reasons


def test_a_scarf_of_part_of_the_plies_asks_for_the_damages_length():
    held = the_slope()["table"]
    left = change("Only 8 plies are damaged", said("scarf.plies_removed", "8"), table=held)
    assert left["missing"] == ["the length of the pocket's flat bottom along the load, which is the damage's"]
    done = change("The damage is 25 mm across", said("damage.length", "25", "mm"), table=left["table"])
    assert done["report"]["shape"]["plies_removed"] == 8 and not done["report"]["shape"]["full"]


def test_slopes_compared_with_none_stated_are_the_whole_answer():
    done = worked(COMPARE_PLAN, COMPARE_ASK)
    rows = done["compared"][2]["rows"]
    assert done["report"] is None and done["missing"] == [] and [row["value"] for row in rows] == [10, 20, 40] and "scarf" not in done["table"]
    assert rows[0]["bond"]["failure"] < rows[1]["bond"]["failure"]
    held = worked(plan(COMPARE_PLAN["steps"][1]), COMPARE_ASK, the_slope()["table"])
    assert held["report"]["shape"]["slope"] == pytest.approx(25) and len(held["compared"][1]["rows"]) == 3
    lacking = worked({**COMPARE_PLAN, "steps": [without(COMPARE_PLAN, "both.E2")["steps"][0], COMPARE_PLAN["steps"][1]]}, COMPARE_ASK)
    assert lacking["missing"] == ["the laminate's ply modulus across the fibres"]


def test_typical_values_come_from_the_library_only_where_they_are_asked_for():
    from anisotropy_api import typical_values
    glue = typical_values.shown()["adhesives"][0]["id"]
    ask = f"A 3 mm aluminium skin, 70 GPa and 400 MPa, has a 20 to 1 scarf. Use typical published values for the adhesive {typical_values.shown()['adhesives'][0]['name']}. What does it carry?"
    raw = plan(step("describe", "A 3 mm aluminium skin, 70 GPa and 400 MPa, has a 20 to 1 scarf", [
        said("laminate.thickness", "3", "mm"), said("laminate.modulus", "70", "GPa"), said("laminate.tension_strength", "400", "MPa"), said("scarf.slope", "20"), said("adhesive.library", glue)], True),
        step("answer", "What does it carry?", question="What does it carry?", asks="strength"))
    checked = sp.check_scarf_plan(raw, ask, {})
    assert not checked.reasons, checked.reasons
    assert "Typical published values, not design values" in checked.steps[0]["line"] and sp.worked({}, checked.steps)["table"]["adhesive"]["shear_modulus"] > 0
    plain = ask.replace("Use typical published values for the adhesive", "The adhesive is")
    assert any("does not ask for typical" in why for why in sp.check_scarf_plan(raw, plain, {}).reasons)


def test_values_without_units_are_asked_about():
    ask = "A skin 3 thick, modulus 70000, has a 20 to 1 scarf. What does it carry?"
    checked = sp.check_scarf_plan(plan(step("describe", "A skin 3 thick, modulus 70000, has a 20 to 1 scarf", [said("laminate.thickness", "3"), said("laminate.modulus", "70000"), said("scarf.slope", "20")], True),
                                       step("answer", "What does it carry?", question="What does it carry?", asks="strength")), ask, {})
    assert checked.asking == "Which units are these values in?"


def test_a_plans_line_says_the_scarf_once_and_writes_an_expansion_as_an_engineer_does():
    ask = "make it 1 in 40 instead. What does it carry?"
    table = {"units": "mm-MPa", "laminate": {"thickness": 3, "modulus": 70000}, "scarf": {"slope": 20}, "adhesive": {"thickness": 0.2, "shear_modulus": 700}}
    checked = sp.check_scarf_plan(plan(step("describe", "make it 1 in 40 instead", [said("scarf.slope", "40")], False), step("answer", "What does it carry?", question="What does it carry?", asks="strength")), ask, table)
    assert not checked.reasons, checked.reasons
    assert checked.steps[0]["line"].startswith("Change the scarf: ") and "the scarf: slope" not in checked.steps[0]["line"].removeprefix("Change the scarf: ")
    assert sp._plain("expansion 8.8e-06 1/degC; 5e-05 1/K, 1.2e+06 psi, cure 250 degF, layup [0/90]2s") == "expansion 8.8 × 10⁻⁶ per °C; 5 × 10⁻⁵ per K, 1.2 × 10⁶ psi, cure 250 °F, layup [0/90]2s"


# ------------------------------------------------------------------------------------------- over the API

def a_plan(client, ask: str, table: dict | None = None) -> dict:
    asked = client.post(SCARF_PLANS, json={"ask": ask, "scarf": table or {}})
    assert asked.status_code == 200, asked.text
    return asked.json()


def factors_said(body: dict) -> list[tuple]:
    """Every factor of safety the answer says the message states: the words, the number and the scarf's values it is in."""
    return [(part["quote"], part["factor"]["value"], part["factor"]["at"]) for part in body["unread"] if part["reason"] == "factor_stated"]


# What the four messages that state one say, written from the messages and not from an answer: a message whose factor is not listed looks to the page like one that states none.
FACTOR_SAID = {"factor": ("What is the largest load it can carry with a factor of safety of 2", 2), "factor-held": ("The factor of safety is 2", 2),
               "factor-length": ("with a factor of safety of 1.5", 1.5), "factor-compare": ("with a factor of safety of 2", 2)}


def approve(client, body, table=None, headers=None):
    """A plan approved as the page does it: a new statement's first answer is its values with no result, and the same plan is approved again with the engineer's yes (amendment 8).
    Returns the answer and what was shown for the yes, None where nothing was."""
    at, sent = f"{SCARF_PLANS}/{body['id']}/approve", {"scarf": table or {}, "base": body["base"]}
    done = client.post(at, json=sent)
    assert done.status_code == 200, done.text
    shown = done.json()
    if shown["confirm"] is None:
        return done, None
    assert (shown["report"], shown["compared"], shown["missing"], shown["question"], shown["plan"]["state"]) == (None, {}, [], None, "proposed")
    assert client.post(at, json=sent).json()["confirm"] == shown["confirm"], "asked again, it still waits for the yes"
    done = client.post(at, json=sent | {"confirmed": True})
    assert done.status_code == 200, done.text
    assert done.json()["confirm"] is None and done.json()["scarf"] == shown["scarf"], "the yes works the values that were shown"
    return done, shown


@needs_test_database
@pytest.mark.parametrize("name, raw, ask", [("slope", SLOPE_PLAN, SLOPE_ASK), ("length", LENGTH_PLAN, LENGTH_ASK), ("plates", PLATE_PLAN, PLATE_ASK), ("compare", COMPARE_PLAN, COMPARE_ASK),
                                            ("missing", without(SLOPE_PLAN, "scarf.slope", "adhesive.thickness"), SLOPE_ASK),
                                            ("factor", FACTOR_PLAN, FACTOR_ASK), ("factor-held", FACTOR_HELD_PLAN, FACTOR_HELD_ASK), ("factor-length", FACTOR_LENGTH_PLAN, FACTOR_LENGTH_ASK),
                                            ("factor-compare", FACTOR_COMPARE_PLAN, FACTOR_COMPARE_ASK)])
def test_a_scarf_is_planned_approved_and_worked(joints_api, monkeypatch, name, raw, ask):  # noqa: F811
    model = scripted(monkeypatch, raw)
    client = joints_api.client
    body = a_plan(client, ask)
    assert (body["state"], body["kind"], body["project"], [s["tool"] for s in body["steps"]]) == ("proposed", "scarf", None, [s["tool"] for s in raw["steps"]])
    assert len(model.asked) == 1 and len(calls(joints_api.engine)) == 1 and instructions(model.asked[0]) == sp.SPECIALIST.instructions
    with joints_api.engine.connect() as connection:
        named = connection.execute(text("SELECT planner FROM agent_plans WHERE id = :id"), {"id": body["id"]}).scalar()
    assert named == "scarf"
    at = f"{SCARF_PLANS}/{body['id']}/approve"
    assert client.post(at, json={"scarf": {}, "base": body["base"]}, headers={access.HEADER: token(email="other@example.com")}).status_code == 404
    done, shown = approve(client, body)
    approved = done.json()
    contract(f"scarf-{name}.json", {"proposed": body, **({"shown": shown} if shown else {}), "approved": approved})
    assert (shown is None) is (name == "missing"), "a value still missing is asked for first"
    if name == "length":
        assert shown["confirm"]["shape"].keys() == {"thickness", "patch_thickness", "depth"}, "the length that was searched for is an answer"
    assert factors_said(body) == ([(FACTOR_SAID[name][0], FACTOR_SAID[name][1], ["safety.factor"])] if name in FACTOR_SAID else [])
    assert approved["plan"]["state"] == "done" and {s["state"] for s in approved["plan"]["steps"]} == {"done"}
    if name == "missing":
        assert approved["report"] is None and approved["question"].endswith("?") and approved["scarf"]["laminate"]["E1"] == 150000
    elif name in ("compare", "factor-compare"):
        assert (approved["report"] is None) is (name == "compare") and approved["missing"] == [] and len(approved["compared"]["2"]["rows"]) == 3
    else:
        assert approved["report"] == json.loads(json.dumps(scarf_report(Scarf(approved["scarf"])))) and approved["missing"] == []
    assert client.post(at, json={"scarf": {}, "base": body["base"]}).status_code == 409, "approved once"
    assert run_of(joints_api.engine, done.headers[RUN_ID_HEADER]).endpoint == f"{SCARF_PLANS}/{{plan_id}}/approve"


@needs_test_database
def test_a_lowered_strength_left_out_is_said_with_the_value_it_needs_on_the_first_answer_and_a_factor_stated_next_is_counted_over_the_same_strength(joints_api, monkeypatch):  # noqa: F811
    """The page's browser test plays these two: the number the first plan leaves out has to stay named beside the second answer, which is worked with 500 MPa where the message has 400."""
    lowered, load = "The laminate's strength is factored by 0.8 for hot and wet.", "What is the largest load it can carry?"
    alike = ALIKE.replace("10 to 1", "20 to 1")
    first, second = f"{alike} {lowered} {load}", f"Now with a factor of safety of 1.5. {load}"
    asks = step("answer", load, question=load, asks="strength")
    describe = step("describe", "A 3 mm plate of 60 GPa and 500 MPa is repaired with a flush scarf of 20 to 1", [said(v["path"], "20") if v["path"] == "scarf.slope" else v for v in ALIKE_VALUES], True)
    client, table, loads = joints_api.client, {}, []
    for name, raw, ask in (("left-out", plan(describe, asks), first), ("left-out-factor", plan(step("describe", "with a factor of safety of 1.5", [said("safety.factor", "1.5")], False), asks), second)):
        scripted(monkeypatch, *[raw] * (1 if table else 2))  # the lowered strength is asked for once more, and left out again (amendment 9)
        body = a_plan(client, ask, table)
        done, shown = approve(client, body, table)
        approved = done.json()
        contract(f"scarf-{name}.json", {"proposed": body, **({"shown": shown} if shown else {}), "approved": approved})
        assert (shown is None) is bool(table), "a factor said of a scarf that was said yes to is worked at once"
        assert [(part["reason"], part.get("needs")) for part in body["unread"]] == ([("not_used", {"laminate.tension_strength": [400]})] if name == "left-out" else [("factor_stated", None)])
        assert factors_said(body) == ([] if name == "left-out" else [("Now with a factor of safety of 1.5", 1.5, ["safety.factor"])])
        table = approved["scarf"]
        loads.append((approved["report"]["strength"]["load"], approved["report"]["strength"].get("allows")))
    assert loads[0][0] == pytest.approx(1500) and loads[1] == (pytest.approx(1500), pytest.approx(1000)), "the factor alone: with the lowered strength 1200 and 800"


@needs_test_database
def test_every_factor_of_safety_stated_is_listed_with_the_value_it_is_in_a_second_left_out_is_in_none_and_both_as_one_factor_lower_the_load(joints_api, monkeypatch):  # noqa: F811
    """The page's browser test plays these three: 1.5, then a second 1.5 that the plan leaves out, listed as in no value though the scarf already holds the same number, then both as 2.25 in the words of the page's button."""
    load, alike = "What is the largest load it can carry?", ALIKE.replace("10 to 1", "20 to 1")
    asks = step("answer", load, question=load, asks="strength")
    scarf = [said(v["path"], "20") if v["path"] == "scarf.slope" else v for v in ALIKE_VALUES]
    first = plan(step("describe", "A 3 mm plate of 60 GPa and 500 MPa is repaired with a flush scarf of 20 to 1", [*scarf, said("safety.factor", "1.5")], True), asks)
    client, table, loads = joints_api.client, {}, []
    second, both = "Use a second factor of safety of 1.5 for heat", "Use a factor of safety of 2.25 for all of them"
    for name, raw, ask, listed in (
            ("over-first", first, f"{alike} The factor of safety is 1.5. {load}", ("The factor of safety is 1.5", 1.5, ["safety.factor"])),
            ("over-again", plan(asks), f"{second}. {load}", (second, 1.5, [])),
            ("over-both", plan(step("describe", both, [said("safety.factor", "2.25")], False)), both, (both, 2.25, ["safety.factor"]))):
        scripted(monkeypatch, raw)
        body = a_plan(client, ask, table)
        done, shown = approve(client, body, table)
        approved = done.json()
        contract(f"scarf-{name}.json", {"proposed": body, **({"shown": shown} if shown else {}), "approved": approved})
        assert (shown is None) is bool(table), "a factor said of a scarf that was said yes to is worked at once"
        assert factors_said(body) == [listed] and len(body["unread"]) == 1
        table = approved["scarf"]
        loads.append(approved["report"]["strength"]["allows"])
    assert loads == [pytest.approx(1000), pytest.approx(1000), pytest.approx(1500 / 2.25)]


@needs_test_database
def test_strengths_compared_and_a_slope_changed_beside_a_factor_said_to_be_in_a_strength(joints_api, monkeypatch):  # noqa: F811
    """The page's browser test plays these two after `scarf-over-again.json`: two strengths compared, each stated anew, and a slope changed, which is then undone."""
    client, table = joints_api.client, json.loads((FIXTURES / "scarf-over-again.json").read_text(encoding="utf-8"))["approved"]["scarf"]
    compare, slope, load = "Compare strengths of 500 and 700 MPa", "Make the slope 25 to 1", "What is the largest load it can carry?"
    for name, raw, ask in (
            ("over-compare", plan(step("compare", compare, [said("both.tension_strength", "500", "MPa"), said("both.tension_strength", "700", "MPa")], question=f"{compare}.")), f"{compare}."),
            ("over-slope", plan(step("describe", slope, [said("scarf.slope", "25")], False), step("answer", load, question=load, asks="strength")), f"{slope}. {load}")):
        scripted(monkeypatch, raw)
        body = a_plan(client, ask, table)
        done, shown = approve(client, body, table)
        contract(f"scarf-{name}.json", {"proposed": body, **({"shown": shown} if shown else {}), "approved": done.json()})
        assert (shown is None) is (name == "over-slope"), "strengths compared are the sides' own values"
        assert not body["unread"]
        if name == "over-compare":
            (compared,) = done.json()["compared"].values()
            assert compared["path"] == "both.tension_strength" and [row["value"] for row in compared["rows"]] == [500, 700] and done.json()["scarf"] == table


@needs_test_database
def test_a_scarf_changed_since_its_plan_is_409(joints_api, monkeypatch):  # noqa: F811
    scripted(monkeypatch, SLOPE_PLAN)
    client = joints_api.client
    body = a_plan(client, SLOPE_ASK)
    stale = client.post(f"{SCARF_PLANS}/{body['id']}/approve", json={"scarf": {"units": "US"}, "base": body["base"]})
    assert stale.status_code == 409 and stale.json()["detail"] == STALE_SCARF
    assert client.post(f"{SCARF_PLANS}/{uuid.uuid4()}/approve", json={"scarf": {}, "base": body["base"]}).status_code == 404
