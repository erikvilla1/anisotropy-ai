"""Every number of a message about a scarf is found in a value its plan uses, or is named (ADR-0243 amendment 6): a strength the message lowers and the plan does
not reads high, whatever words lower it. The model is played by plans written here: nothing calls one."""

import copy
import json
import re
from pathlib import Path

import pytest

from anisotropy_api import scarf_planner as sp
from anisotropy_api.assistant import Reading
from anisotropy_api.scarf_unused import _kind, only_lowers

from test_scarf_planner import ALIKE, ALIKE_VALUES, PLY, PLY_SAID, plan, said, step

ASK = "What load does it carry?"
SCARF = ALIKE.replace("10 to 1", "20 to 1")
LAMINATE, ADHESIVE = "both.tension_strength", "adhesive.shear_strength"


def planned(words: str, instead: dict[str, str] | None = None, *more: dict, scarf: str = SCARF, values: list[dict] | None = None):
    """The scarf and `words`, planned with its values, those of `instead` written another way."""
    stated = [said(e["path"], (instead or {})[e["path"]]) if e["path"] in (instead or {}) else said("scarf.slope", "20") if e["path"] == "scarf.slope" and values is None else e for e in values or ALIKE_VALUES]
    checked = sp.check_scarf_plan(plan(step("describe", scarf.partition(",")[0], [*stated, *more], True), step("answer", ASK, question=ASK, asks="strength")), f"{scarf} {words} {ASK}", {})
    assert checked.ok, checked.reasons
    return checked


def named(checked) -> list[str]:
    return [part["quote"] for part in checked.unread]


LOWERED = [("The laminate's strength is factored by 0.8 for hot and wet.", "= 500 MPa * 0.8"), ("The laminate's strength is knocked down to 80 % for hot and wet.", "= 500 MPa * 80 %"),
           ("A knock-down factor of 0.8 applies to the laminate's strength.", "= 500 MPa * 0.8"), ("The laminate's strength is reduced by 20 % for hot and wet.", "= 500 MPa * (1 - 20 %)"),
           ("Only 80 % of the laminate's strength is left when it is hot and wet.", "= 500 MPa * 80 %"), ("Hot and wet, the laminate has lost 20 % of its strength.", "= 500 MPa * (1 - 20 %)"),
           ("Take 0.8 of the laminate's strength.", "= 500 MPa * 0.8"), ("Divide the laminate's strength by 1.25.", "= 500 MPa / 1.25"), ("The laminate's strength is multiplied by 4/5.", "= 500 MPa * 4/5"),
           ("The strength of the plate is a fifth lower in the heat.", "= 500 MPa * (1 - 1/5)"), ("Derate the plate's allowable by 20 percent.", "= 500 MPa * (1 - 20 %)")]


@pytest.mark.parametrize("words, working", LOWERED)
def test_a_lowered_strength_is_named_where_the_plan_uses_it_as_it_stood(words, working):
    without = planned(words)
    assert sp.worked({}, without.steps)["report"]["strength"]["load"] == pytest.approx(1500, rel=1e-3)
    assert [part["reason"] for part in without.unread] == ["not_used"] and without.unread[0]["quote"] in words


@pytest.mark.parametrize("words, working", LOWERED)
def test_a_lowered_strength_is_not_named_where_the_plan_works_it_in(words, working):
    counted = planned(words, {LAMINATE: working})
    assert sp.worked({}, counted.steps)["report"]["strength"]["load"] == pytest.approx(1200, rel=1e-3)
    assert not counted.unread


@pytest.mark.parametrize("words, wrong", [("The laminate's strength is reduced by 20 %.", "= 500 MPa * (1 + 20 %)"), ("The laminate's strength is divided by 1.25.", "= 500 MPa * 1.25"),
                                          ("The adhesive's strength is factored by 0.8.", "= 500 MPa * 0.8")])
def test_a_number_worked_in_the_wrong_way_or_into_another_strength_is_named(words, wrong):
    assert named(planned(words, {LAMINATE: wrong})) == [words.rstrip(".")]


def test_two_numbers_alike_need_two_workings():
    one, two = "The laminate's strength is factored by 0.8 for hot and wet", "the adhesive's strength is factored by 0.8 too"
    words = f"{one}, and {two}."
    lowered = {LAMINATE: "= 500 MPa * 0.8", ADHESIVE: "= 35 MPa * 0.8"}
    assert not named(planned(words, lowered))
    assert len(named(planned(words))) == 2
    assert [("adhesive" in quote, "laminate" in quote) for quote in named(planned(words, {LAMINATE: lowered[LAMINATE]}))] == [(True, False)]
    assert [("adhesive" in quote, "laminate" in quote) for quote in named(planned(words, {ADHESIVE: lowered[ADHESIVE]}))] == [(False, True)]


def test_two_numbers_put_on_one_strength_are_both_worked_in():
    words = "The laminate's strength is factored by 0.9 for moisture and by 0.8 for heat."
    assert not named(planned(words, {LAMINATE: "= 500 MPa * 0.9 * 0.8"}))
    assert named(planned(words, {LAMINATE: "= 500 MPa * 0.9"})) and named(planned(words, {LAMINATE: "= 500 MPa * 0.8"}))
    assert named(planned("The laminate's strength is factored by 0.8 for moisture and by 0.8 for heat.", {LAMINATE: "= 500 MPa * 0.8"}))


def test_strengths_named_together_are_all_lowered():
    words = "All strengths are factored by 0.8 for hot and wet."
    assert named(planned(words, {LAMINATE: "= 500 MPa * 0.8"})) and named(planned(words, {ADHESIVE: "= 35 MPa * 0.8"}))
    assert not named(planned(words, {LAMINATE: "= 500 MPa * 0.8", ADHESIVE: "= 35 MPa * 0.8"}))


def test_a_number_that_equals_another_value_of_the_scarf_is_not_taken_for_it():
    values = [said("adhesive.thickness", "0.2", "mm") if e["path"] == "adhesive.thickness" else said("adhesive.plastic_strain", "0.2") if e["path"] == "adhesive.plastic_strain" else said("scarf.slope", "20") if e["path"] == "scarf.slope" else e
              for e in ALIKE_VALUES]
    scarf = SCARF.replace("0.15 mm", "0.2 mm").replace("strain of 0.4", "strain of 0.2")
    assert named(planned("The laminate's strength is factored by 0.2.", scarf=scarf, values=values)) == ["The laminate's strength is factored by 0.2"]
    assert not named(planned("", scarf=scarf, values=values))


def test_a_strength_already_written_out_lowered_is_used():
    words = "The laminate's strength of 500 MPa is factored by 0.8, which gives 400 MPa."
    checked = planned(words, {}, values=[said(LAMINATE, "400", "MPa") if e["path"] == LAMINATE else said("scarf.slope", "20") if e["path"] == "scarf.slope" else e for e in ALIKE_VALUES])
    assert not checked.unread


def test_a_plys_strengths_are_lowered_all_or_the_one_that_is_named():
    scarf = f"A [45/0/-45/90]2s skin is repaired with a flush scarf of 25 to 1, the same plies put back. {PLY_SAID}"
    values = [said("laminate.layup", "[45/0/-45/90]2s"), said("scarf.slope", "25"), *PLY]
    strengths = {f"both.{key}": f"= {n} MPa * 0.9" for key, n in (("F1t", 2300), ("F1c", 1400), ("F2t", 62), ("F2c", 240), ("F6", 88))}
    every, one = "The ply's strengths are factored by 0.9.", "The ply's shear strength is factored by 0.9."
    assert not named(planned("", scarf=scarf, values=values))
    assert not named(planned(every, strengths, scarf=scarf, values=values)) and not named(planned(one, {"both.F6": strengths["both.F6"]}, scarf=scarf, values=values))
    assert named(planned(every, {"both.F1t": strengths["both.F1t"]}, scarf=scarf, values=values)) and named(planned(one, scarf=scarf, values=values))


@pytest.mark.parametrize("words", ["The laminate is 200 mm wide.", "The hole is 25 mm across.", "The service temperature is 80 °C."])
def test_a_value_with_a_unit_that_the_plan_leaves_out_is_named(words):
    assert [part["reason"] for part in planned(words).unread] == ["not_used"]


BANK = {q["ask"][:24]: q["ask"] for q in json.loads((Path(__file__).parents[2] / "tests/assistant-questions/scarf.json").read_text())["questions"]}


def _bank(start: str) -> str:
    return sp.read_sentence(next(ask for key, ask in BANK.items() if ask.startswith(start)))


def _side(side: str, *values: tuple[str, str, str]) -> list[dict]:
    return [said(f"{side}.{key}", value, unit) for key, value, unit in values]


@pytest.mark.parametrize("start, asks, values", [
    ("Our 2.2 mm skin", "strength", [said("laminate.layup", "[45/0/-45/0/90/0/-45/0/45/90/0]s"), said("scarf.slope", "30"), *_side("both", ("ply_thickness", "0.1", "mm"), ("E1", "142", "GPa"), ("E2", "8.6", "GPa"), ("G12", "4.4", "GPa"),
        ("nu12", "0.3", ""), ("F1t", "2050", "MPa"), ("F1c", "1250", "MPa"), ("F2t", "58", "MPa"), ("F2c", "210", "MPa"), ("F6", "84", "MPa")),
        *_side("adhesive", ("thickness", "0.15", "mm"), ("shear_modulus", "620", "MPa"), ("shear_strength", "31", "MPa"), ("plastic_strain", "25", "%"))]),
    ("How long does the scarf", "length", [said("scarf.find", "length"), said("applied.load", "6500", "lb/in"), *_side("both", ("thickness", "0.16", "in"), ("modulus", "9.4", "Msi"), ("tension_strength", "71", "ksi")),
        *_side("adhesive", ("thickness", "0.007", "in"), ("shear_modulus", "75", "ksi"), ("shear_strength", "4.8", "ksi"), ("plastic_strain", "0.4", ""))]),
    ("Titanium to carbon", "bond", [said("scarf.slope", "1/25"), *_side("laminate", ("name", "Ti", ""), ("thickness", "3", "mm"), ("modulus", "112", "GPa"), ("tension_strength", "900", "MPa"), ("thermal_expansion", "8.8e-6", "per °C")),
        *_side("patch", ("name", "carbon", ""), ("thickness", "3", "mm"), ("modulus", "61", "GPa"), ("tension_strength", "640", "MPa"), ("thermal_expansion", "2.4e-6", "per °C")),
        *_side("adhesive", ("thickness", "0.2", "mm"), ("shear_modulus", "850", "MPa"), ("shear_strength", "38", "MPa"), ("plastic_strain", "0", "")), said("temperature.cure", "175", "°C"), said("temperature.service", "20", "°C")]),
    ("A 2.4 mm skin", "strength", [said("scarf.slope", "18"), said("safety.factor", "2"), *_side("both", ("thickness", "2.4", "mm"), ("modulus", "58", "GPa"), ("tension_strength", "460", "MPa")),
        *_side("adhesive", ("thickness", "0.13", "mm"), ("shear_modulus", "650", "MPa"), ("shear_strength", "38", "MPa"), ("plastic_strain", "0.35", ""))]),
    ("Will a 1 in 22", "strength", [said("scarf.slope", "22"), said("safety.factor", "1.5"), said("applied.load", "720", "N/mm"), *_side("both", ("thickness", "3.6", "mm"), ("modulus", "64", "GPa"), ("tension_strength", "520", "MPa")),
        *_side("adhesive", ("thickness", "0.18", "mm"), ("shear_modulus", "720", "MPa"), ("shear_strength", "33", "MPa"), ("plastic_strain", "0.45", ""))])])
def test_nothing_is_named_of_a_message_whose_every_value_is_used(start, asks, values):
    ask = _bank(start)
    question = ask.rpartition(". ")[2] if start != "How long does the scarf" and start != "Will a 1 in 22" else ask.partition("? ")[0] + "?"
    raw = plan(step("describe", ask[:40], values, True), step("answer", question, question=question, asks=asks))
    checked = sp.check_scarf_plan(raw, ask, {})
    if start == "Titanium to carbon":  # "expansions 8.8e-6 and 2.4e-6 per °C" does not say whose is whose
        assert checked.asking == "Is 8.8e-06 1/degC the thermal expansion of the patch, or of the laminate?"
        checked = sp.check_scarf_plan(raw, f"{ask} Of the laminate.", {})
    assert checked.ok, checked.reasons
    assert not [part for part in checked.unread if part["reason"] != "factor_stated" or not part["factor"]["at"]]


def needs(checked) -> list:
    return [part.get("needs") for part in checked.unread]


@pytest.mark.parametrize("words, working", LOWERED)
def test_what_is_left_out_comes_with_what_the_strength_has_to_be_for_it_to_be_used(words, working):
    (need,) = needs(planned(words))
    assert list(need) == ["laminate.tension_strength"] and any(n == pytest.approx(400) for n in need["laminate.tension_strength"]) and 500 not in need["laminate.tension_strength"]


def test_two_numbers_left_out_need_each_its_own_strength_or_both_on_one():
    assert needs(planned("The laminate's strength is factored by 0.8, and the adhesive's strength is factored by 0.9.")) == [{"laminate.tension_strength": [400]}, {"adhesive.shear_strength": [31.5]}]
    assert needs(planned("The laminate's strength is factored by 0.9 for moisture and by 0.8 for heat.")) == [{"laminate.tension_strength": [360]}] * 2
    assert needs(planned("All strengths are factored by 0.8.")) == [{"laminate.tension_strength": [400], "adhesive.shear_strength": [28]}]


def test_nothing_is_needed_where_the_words_or_the_values_leave_more_than_one_reading():
    assert needs(planned("The strength is factored by 0.8.")) == [None]  # the laminate's or the adhesive's
    assert needs(planned("Factored by 0.8.")) == [None]
    assert needs(planned("The laminate's strength is divided by 1.25.", {LAMINATE: "= 500 MPa * 1.25"})) == [None]  # worked the wrong way round: 625 is no base
    assert needs(planned("The tensile and compressive strengths are factored by 0.8.")) == [None]  # one of them is not stated


def test_a_plys_strengths_need_all_or_the_one_that_is_named():
    scarf = f"A [45/0/-45/90]2s skin is repaired with a flush scarf of 25 to 1, the same plies put back. {PLY_SAID}"
    values = [said("laminate.layup", "[45/0/-45/90]2s"), said("scarf.slope", "25"), *PLY]
    def keys(words): return {path.partition(".")[2]: do for path, do in needs(planned(words, scarf=scarf, values=values))[0].items()}  # noqa: E704
    assert keys("The ply's strengths are factored by 0.9.") == {"F1t": [2070], "F1c": [1260], "F2t": [55.8], "F2c": [216], "F6": [79.2]}
    assert keys("The ply's shear strength is factored by 0.9.") == {"F6": [79.2]}
    assert keys("The tensile strength across the fibres is factored by 0.9.") == {"F2t": [55.8]}


@pytest.mark.parametrize("words, need", [("The adhesive's strength is 28 MPa when hot.", {"adhesive.shear_strength": [28]}), ("It has to take 700 N/mm.", {"applied.load": [700]}), ("The plastic strain is 0.3 hot.", {"adhesive.plastic_strain": [0.3]}),
                                         ("The slope is 1 in 30 elsewhere.", {"scarf.slope": [30]}), ("We want 1.5 on it.", None), ("The laminate is 200 mm wide.", None)])
def test_a_value_left_out_needs_itself(words, need):
    checked = planned(words)
    assert needs(checked) == [need] and [part["reason"] for part in checked.unread] == ["not_used"]


def test_a_lowered_strength_in_american_units_needs_it_in_the_scarfs_own():
    values = [said("both.thickness", "0.12", "in"), said("both.modulus", "9", "Msi"), said(LAMINATE, "70", "ksi"), said("scarf.slope", "20"), said("adhesive.thickness", "0.006", "in"), said("adhesive.shear_modulus", "110", "ksi"),
              said(ADHESIVE, "5", "ksi"), said("adhesive.plastic_strain", "0.4")]
    scarf = "A 0.12 in plate of 9 Msi and 70 ksi is repaired with a flush scarf of 20 to 1, the same plate put back. The adhesive is 0.006 in thick, 110 ksi in shear modulus, 5 ksi in shear strength, with a plastic strain of 0.4."
    checked = planned("The laminate's strength is factored by 0.8.", scarf=scarf, values=values)
    assert sp.worked({}, checked.steps)["table"]["units"] == "US" and needs(checked) == [{"laminate.tension_strength": [56]}]


@pytest.mark.parametrize("words, need", [("And with the adhesive 20 % weaker?", 28), ("And with the adhesive's strength reduced by 20 %?", 28)])
def test_a_change_of_the_scarf_that_stands_left_out_of_the_plan_needs_its_value(words, need):
    held = sp.worked({}, planned("").steps)["table"]
    checked = sp.check_scarf_plan(plan(step("answer", ASK, question=ASK, asks="strength")), f"{words} {ASK}", held)
    assert checked.ok, checked.reasons
    assert any(n == pytest.approx(need) for n in needs(checked)[0]["adhesive.shear_strength"])


def test_a_number_the_scarf_has_already_needs_nothing():
    held = sp.worked({}, planned("").steps)["table"]
    checked = sp.check_scarf_plan(plan(step("answer", ASK, question=ASK, asks="strength")), f"It is 3 mm. {ASK}", held)
    assert checked.ok and all(need == {} for need in needs(checked))


def test_the_pages_list_of_loads_and_strengths_is_the_engines():
    """The page ends the engineer's "it is in a strength already" when any strength is stated anew, so its list of them (`KINDS` in lib/scarf-factors.ts) is held to
    the engine's by one file: here to the engine, in tests/scarf.test.ts to the page. A value the engine gains is one this file has to say of."""
    from anisotropy_engine.scarf import PLY_STRENGTHS, STRENGTHS
    from anisotropy_engine.scarf_description import _TABLES

    kinds = json.loads((Path(__file__).parents[2] / "tests" / "fixtures" / "scarf-kinds.json").read_text(encoding="utf-8"))
    paths = {f"{'side' if name in ('laminate', 'patch', 'both') else name}.{key}" for name, table in _TABLES.items() for key in table} | {"units"}
    said = [path for of in ("load", "strengths", "neither") for path in kinds[of]]
    assert sorted(said) == sorted(paths)
    assert set(PLY_STRENGTHS) < set(STRENGTHS)
    brings = {"side.library", "side.dataset", "side.name", "adhesive.name"}  # a material, which has its strengths with it
    assert set(kinds["strengths"]) == {f"side.{key}" for key in STRENGTHS} | {"adhesive.shear_strength"} | brings
    assert {path for path in said if _kind(path) == "strength"} == set(kinds["strengths"]) - brings
    assert {path for path in said if _kind(path) == "load"} == set(kinds["load"])


HOLDS = {"units": "mm-MPa", "laminate": {"thickness": 3.0, "modulus": 60000.0, "tension_strength": 500.0}, "both": ["modulus", "tension_strength", "thickness"], "scarf": {"slope": 20.0},
         "adhesive": {"thickness": 0.15, "shear_modulus": 800.0, "shear_strength": 35.0, "plastic_strain": 0.4}}


COMPRESSED = {**HOLDS, "laminate": {**HOLDS["laminate"], "compression_strength": 350.0}, "both": sorted([*HOLDS["both"], "compression_strength"])}
LOADED, STRESSED = {**HOLDS, "applied": {"load": 1200.0}}, {**HOLDS, "applied": {"stress": 400.0}}
PLIED = {"units": "mm-MPa", "laminate": {"layup": "[0/45/-45/90]2s", "ply_thickness": 0.13, "E1": 150000.0, "E2": 9200.0, "G12": 4800.0, "nu12": 0.31, "F1t": 2300.0, "F1c": 1400.0, "F2t": 62.0, "F2c": 240.0, "F6": 88.0},
         "scarf": {"slope": 60.0}, "adhesive": {"thickness": 0.2, "shear_modulus": 700.0, "shear_strength": 34.0, "plastic_strain": 0.3}}
SLOPE_25 = ("scarf.slope", "25", None)


def left(words: str, *stated: tuple, held: dict = HOLDS, compare: list | None = None) -> list[str]:
    """What a message to a scarf that is held leaves out, with a plan that states these values and no other."""
    ask, quote = f"{words} {ASK}", words.rstrip(".?")
    checked = sp.check_scarf_plan(plan(*([step("describe", quote, [said(*value) for value in stated])] if stated else []),
                                       step("compare", quote, compare, question=quote) if compare else step("answer", ASK, question=ASK, asks="strength")), ask, held)
    if not checked.ok:  # with nothing stated the model is asked once for the words it left out, and says that it did not read them
        raw = plan(step("answer", ASK, question=ASK, asks="strength"))
        raw["unread"] = [{"quote": quote, "reason": "not_read"}]
        checked = sp.check_scarf_plan(raw, ask, held)
    assert checked.ok, checked.reasons
    return [part["quote"] for part in checked.unread if part["reason"] in ("not_used", "held_already")]


@pytest.mark.parametrize("words, held", [
    ("Hot and wet, the laminate only holds 135 MPa.", HOLDS), ("Hot and wet, the laminate only holds 235 MPa.", HOLDS),  # the adhesive's 35 is no part of it
    ("Hot and wet, the laminate only holds 35 MPa.", HOLDS), ("The laminate's strength drops to 35 MPa when wet.", HOLDS), ("The strength drops to 35 MPa when wet.", HOLDS),  # the adhesive's number, and not its strength
    ("The coupons only reached 35 MPa.", HOLDS), ("The composite holds 35 MPa.", HOLDS), ("Hot, 35 MPa.", HOLDS), ("The composite only carries 400 MPa hot.", STRESSED),  # of neither a side nor a kind
    ("The plate's tension strength is 350 MPa.", COMPRESSED), ("The laminate only holds 350 MPa in tension.", COMPRESSED), ("The plate's strength is 350 MPa.", COMPRESSED),  # the one in compression
    ("The matrix only holds 34 MPa.", PLIED), ("The ply tension strength is 1400 MPa.", PLIED), ("The ply shear strength is 62 MPa.", PLIED), ("The fibres only hold 62 MPa.", PLIED),
    ("The plate is 0.15 mm thick.", HOLDS), ("The film is 3 mm thick.", HOLDS)])
def test_a_number_that_a_plan_leaves_out_is_named_whole_whatever_value_of_the_scarf_it_is_like(words, held):
    """Every held value was taken out of the message as a name with a number in it is, so 135 MPa beside a held 35 MPa was a 1, and passed over; then one of
    another strength with the same number was taken for the value said again (VR-703, VR-747)."""
    number = re.search(r"[\d.]+ (?:MPa|mm)", words)[0]
    assert len(quotes := left(words, held=held)) == 1 and number in quotes[0], quotes


STRENGTH, FILM = "both.tension_strength", ("adhesive.shear_strength", "45", "MPa")


@pytest.mark.parametrize("words, stated, held", [
    ("With the 3 mm plate, make the slope 25 to 1.", [SLOPE_25], HOLDS), ("With the 3 mm plate of 500 MPa, make the slope 25 to 1.", [SLOPE_25], HOLDS), ("Keep the 35 MPa adhesive and make the slope 25 to 1.", [SLOPE_25], HOLDS),
    ("The strength is still 500 MPa. Make the slope 25 to 1.", [SLOPE_25], HOLDS), ("Same 60 GPa plate, slope 25 to 1.", [SLOPE_25], HOLDS), ("Keep 0.13 mm plies and make the slope 25 to 1.", [SLOPE_25], PLIED),
    ("Can a slope of 25 to 1 carry 1200 N/mm?", [SLOPE_25], LOADED), ("Can a slope of 25 to 1 carry 400 MPa?", [SLOPE_25], STRESSED), ("How long must the scarf be to carry 1200 N/mm?", [("scarf.find", "length", None)], LOADED),
    ("Change the adhesive strength from 35 MPa to 45 MPa.", [FILM], HOLDS), ("Raise the strength from 500 MPa to 700 MPa.", [(STRENGTH, "700", "MPa")], HOLDS), ("The strength is 700 MPa, not 500 MPa.", [(STRENGTH, "700", "MPa")], HOLDS),
    ("Make the plate 4 mm instead of 3 mm.", [("both.thickness", "4", "mm")], HOLDS), ("The 3 mm plate becomes 4 mm thick.", [("both.thickness", "4", "mm")], HOLDS), ("Increase the 35 MPa of the adhesive to 45 MPa.", [FILM], HOLDS),
    ("The load goes from 1200 N/mm to 1100 N/mm.", [("applied.load", "1100", "N/mm")], LOADED), ("Change F2t from 62 MPa to 90 MPa.", [("both.F2t", "90", "MPa")], PLIED),
    ("The patch is 700 MPa, not the 500 MPa of the laminate.", [("patch.tension_strength", "700", "MPa")], HOLDS)])
def test_a_value_said_again_of_the_thing_that_has_it_and_an_old_value_being_changed_are_not_left_out(words, stated, held):
    assert left(words, *stated, held=held) == []


def test_values_compared_beside_one_said_again_leave_nothing_out():
    assert left("Compare slopes of 20 and 30 for the 3 mm plate.", compare=[said("scarf.slope", "20"), said("scarf.slope", "30")]) == []


@pytest.mark.parametrize("words, stated, quote", [
    ("Use 45 MPa for the adhesive; hot, it holds 35 MPa.", FILM, "35 MPa"), ("The adhesive strength is 45 MPa. Hot it was 35 MPa.", FILM, "35 MPa"),  # stated anew, and not said to be old
    ("Raise the strength from 35 MPa to 45 MPa.", (STRENGTH, "45", "MPa"), "35 MPa")])  # said to be old, and of another value than the plan states
def test_an_old_value_is_one_only_where_its_words_say_so_and_the_plan_states_that_very_thing(words, stated, quote):
    assert any(quote in one for one in left(words, stated))


PLATE_700, F2T_90, PLATE_4 = (STRENGTH, "700", "MPa"), ("both.F2t", "90", "MPa"), ("both.thickness", "4", "mm")


@pytest.mark.parametrize("words, stated, held", [
    # the solver reviewer's five, and the same said another way
    ("The laminate's strength ranges from 500 MPa to 700 MPa.", PLATE_700, HOLDS), ("The plate's strength is 500 MPa to 700 MPa.", PLATE_700, HOLDS),
    ("The plate's strength is 700 MPa on average, the weakest was 500 MPa.", PLATE_700, HOLDS), ("F2t ranges from 62 MPa to 90 MPa.", F2T_90, PLIED), ("The adhesive goes from 35 MPa hot to 45 MPa cold.", FILM, HOLDS),
    ("The strength of the plate varies from 500 MPa to 700 MPa.", PLATE_700, HOLDS), ("The adhesive scatters from 35 MPa to 45 MPa.", FILM, HOLDS), ("The plate's strength is anywhere from 500 MPa to 700 MPa.", PLATE_700, HOLDS),
    ("The plate is 700 MPa, though one batch was 500 MPa.", PLATE_700, HOLDS), ("The adhesive strength is 45 MPa, and the lowest was 35 MPa.", FILM, HOLDS), ("The B-basis was 500 MPa and the mean is 700 MPa for the plate.", PLATE_700, HOLDS),
    ("The adhesive is 45 MPa, but not 35 MPa when it is hot.", FILM, HOLDS), ("The adhesive goes from 35 MPa to 45 MPa.", FILM, HOLDS),
    # ranges, limits and tolerances
    ("The plate's strength is between 500 and 700 MPa.", PLATE_700, HOLDS), ("The plate's strength is 500 to 700 MPa.", PLATE_700, HOLDS), ("The plate's strength is 700 MPa, at least 500 MPa.", PLATE_700, HOLDS),
    ("The plate's strength is 700 MPa, down to 500 MPa at the edge.", PLATE_700, HOLDS), ("Take 500 MPa to 700 MPa for the plate's strength.", PLATE_700, HOLDS), ("Take the strength 500 MPa to 700 MPa.", PLATE_700, HOLDS),
    ("Set the plate's strength to 500 MPa to 700 MPa.", PLATE_700, HOLDS), ("Change the plate's strength to 500 MPa to 700 MPa.", PLATE_700, HOLDS), ("Change the plate's strength to anything from 500 MPa to 700 MPa.", PLATE_700, HOLDS),
    # a value that is another one at another place, in another state or of another part
    ("The strengths change from 500 MPa to 700 MPa along the plate.", PLATE_700, HOLDS), ("The plate's strength increases from 500 MPa to 700 MPa away from the edge.", PLATE_700, HOLDS), ("Increase in strength of the plate from 500 MPa to 700 MPa.", PLATE_700, HOLDS),
    ("The plate's strength is increased from 500 MPa to 700 MPa at the edges.", PLATE_700, HOLDS), ("The 500 MPa of the plate becomes 700 MPa in the thick region.", PLATE_700, HOLDS), ("We go from 500 MPa at one end to 700 MPa at the other.", PLATE_700, HOLDS),
    ("The plate's strength is 700 MPa, not 500 MPa near the hole.", PLATE_700, HOLDS), ("Change the adhesive from 35 MPa hot to 45 MPa cold.", FILM, HOLDS),
    ("The left half was 500 MPa, use 700 MPa.", PLATE_700, HOLDS), ("The plate was 500 MPa near the hole, now 700 MPa.", PLATE_700, HOLDS), ("The plate tapers from 3 mm to 4 mm.", PLATE_4, HOLDS),
    ("The plate's strength is 700 MPa instead of 500 MPa with the grain.", PLATE_700, HOLDS), ("The strength is 700 MPa, not 500 MPa, except at the edge.", PLATE_700, HOLDS), ("You go from 500 MPa to 700 MPa across the plate.", PLATE_700, HOLDS),
    ("The plate's strength is 700 MPa instead of 500 MPa where it is thick.", PLATE_700, HOLDS), ("The plate's strength is 700 MPa rather than 500 MPa as delivered.", PLATE_700, HOLDS), ("We take from 500 MPa to 700 MPa.", PLATE_700, HOLDS),
    ("The plate's strength is 700 MPa, not 500 MPa, unless it is worn.", PLATE_700, HOLDS), ("The rim was 500 MPa, the rest is now 700 MPa.", PLATE_700, HOLDS), ("The patch was 500 MPa and the plate is now 700 MPa.", ("laminate.tension_strength", "700", "MPa"), HOLDS),
    ("Reduce the load where the plate changes from 500 MPa to 700 MPa.", PLATE_700, HOLDS), ("Raise the strength, which runs from 500 MPa to 700 MPa.", PLATE_700, HOLDS), ("Update the plate: 500 MPa to 700 MPa.", PLATE_700, HOLDS),
    # the same told before the numbers
    ("At the pad-up the plate is 4 mm instead of 3 mm.", PLATE_4, HOLDS), ("At high strain rates the strength is increased from 500 MPa to 700 MPa.", PLATE_700, HOLDS), ("Next to the bolt the plate is 700 MPa, not 500 MPa.", PLATE_700, HOLDS),
    ("In thin plies F2t is 90 MPa instead of 62 MPa.", F2T_90, PLIED), ("Across the width the load drops from 1200 N/mm to 1100 N/mm.", ("applied.load", "1100", "N/mm"), LOADED),
    ("By the patch the plate is 4 mm instead of 3 mm.", PLATE_4, HOLDS), ("By the doubler the plate is 4 mm instead of 3 mm.", PLATE_4, HOLDS), ("For thick plates the strength is 700 MPa instead of 500 MPa.", PLATE_700, HOLDS), ("If the load is lowered the strength is 700 MPa instead of 500 MPa.", PLATE_700, HOLDS),
    ("The plate's strength is 700 MPa, not 500 MPa, which is at the rim.", PLATE_700, HOLDS), ("The plate is 700 MPa, not 500 MPa, but use the lower.", PLATE_700, HOLDS), ("Yesterday the plate was 500 MPa, now it is 700 MPa.", PLATE_700, HOLDS),
    ("Do not raise the plate's strength from 500 MPa to 700 MPa.", PLATE_700, HOLDS)])
def test_the_lower_end_of_a_range_and_a_result_of_one_place_or_state_are_no_old_value(words, stated, held):
    """The held value came back as one end of a range, or as the weakest result, was taken for the value being replaced and passed over in silence, and the load read up to 45 % high (VR-784)."""
    lower = next(number for number in ("500", "35 MPa", "62", "3 mm", "1200") if number in words)
    assert any(lower in quote for quote in left(words, stated, held=held))


@pytest.mark.parametrize("words, stated, held", [
    ("What happens when I raise the strength from 500 MPa to 700 MPa?", PLATE_700, HOLDS), ("I want to increase the strength from 500 MPa to 700 MPa.", PLATE_700, HOLDS), ("Would raising the strength from 500 MPa to 700 MPa help?", PLATE_700, HOLDS),
    ("Go from 500 MPa to 700 MPa.", PLATE_700, HOLDS), ("Go up to 45 MPa adhesive from 35 MPa.", FILM, HOLDS), ("The strength was raised from 500 MPa to 700 MPa.", PLATE_700, HOLDS), ("I mean 700 MPa, not 500 MPa.", PLATE_700, HOLDS),
    ("Use 700 MPa instead of 500 MPa for the plate.", PLATE_700, HOLDS), ("The plate was 500 MPa. Make it 700 MPa.", PLATE_700, HOLDS), ("The plate was 500 MPa, now it is 700 MPa.", PLATE_700, HOLDS),
    ("Please change the ply's F2t from 62 MPa to 90 MPa.", F2T_90, PLIED), ("Take F2t as 90 MPa instead of 62 MPa.", F2T_90, PLIED), ("Use a 45 MPa adhesive instead of the 35 MPa one.", FILM, HOLDS),
    ("The adhesive is now 45 MPa, it was 35 MPa.", FILM, HOLDS), ("Replace the 3 mm plate with a 4 mm one.", PLATE_4, HOLDS), ("Lower the load from 1200 N/mm to 1100 N/mm.", ("applied.load", "1100", "N/mm"), LOADED)])
def test_an_old_value_that_the_words_change_into_the_new_one_is_not_named(words, stated, held):
    assert left(words, stated, held=held) == []


@pytest.mark.parametrize("words, old", [("Raise the strength from 500_MPa to 700_MPa.", "500 MPa"), ("The strength is 700_MPa, not 500_MPa.", "500 MPa"), ("The plate was 500_MPa, now it is 700_MPa.", "500 MPa")])
def test_a_word_that_is_no_part_of_the_change_names_the_old_number_wherever_it_stands(words, old):
    """The rule itself, and not one more wording: a word nobody listed is put in every gap of a sentence whose old number is passed over, and the number is named each time."""
    assert left(words.replace("_", " "), PLATE_700) == []
    pieces = words.rstrip(".").split(" ")
    for gap in range(len(pieces) + 1):
        said_so = " ".join([*pieces[:gap], "fribbled", *pieces[gap:]]).replace("_", " ") + "."
        assert any(old in quote for quote in left(said_so, PLATE_700)), said_so


class Tries:
    """A model that answers with the next of the plans given, None for no answer, and keeps the reasons it is given back."""

    def __init__(self, *raws):
        self.raws, self.reasons = list(raws), []

    def plan(self, view, schema, system=None):
        self.reasons.append(next((part["reasons"] for part in view.values() if isinstance(part, dict) and "reasons" in part), None))
        return Reading(self.raws.pop(0), "model", "none")


def raw_of(value: str | None, words: str) -> dict:
    stated = [said(e["path"], value or e["value"], e["unit"] if not value else "") if e["path"] == LAMINATE else said("scarf.slope", "20") if e["path"] == "scarf.slope" else e for e in ALIKE_VALUES]
    return plan(step("describe", SCARF.partition(",")[0], stated, True), step("answer", ASK, question=ASK, asks="strength"))


def tried(words: str, *values, table: dict | None = None):
    who = Tries(*[raw if raw is None or isinstance(raw, dict) else raw_of(raw or None, words) for raw in values])
    return sp.make_scarf_plan(who, f"{SCARF} {words} {ASK}", table or {}, []), who.reasons


@pytest.mark.parametrize("words, working", [one for one in LOWERED if not one[0].startswith("Divide")])
def test_a_plan_that_leaves_a_lowered_strength_as_it_was_is_asked_for_once_more(words, working):
    made, reasons = tried(words, "", working)
    assert made.state == "proposed" and not made.unread and len(reasons) == 2 and "worked in" in reasons[1][0] and not re.search(r"400|1200", reasons[1][0])
    assert sp.worked({}, made.steps)["report"]["strength"]["load"] == pytest.approx(1200, rel=1e-3)


@pytest.mark.parametrize("second", ["", None, plan(), plan(step("answer", "no words of it", question=ASK, asks="strength"))])
def test_where_the_second_plan_is_no_better_the_first_stands_with_the_words_named(second):
    words = LOWERED[1][0]
    made, reasons = tried(words, "", second)
    assert made.state == "proposed" and len(reasons) == 2 and len(made.unread) == 1 and made.unread[0]["quote"] in words
    assert sp.worked({}, made.steps)["report"]["strength"]["load"] == pytest.approx(1500, rel=1e-3)


@pytest.mark.parametrize("words", ["The laminate's strength is 20 % higher when it is cold.", "The laminate's modulus is reduced by 20 %.",
                                   "Divide the laminate's strength by 1.25.", "A strength of 80 MPa was found on another film."])
def test_only_a_strength_said_to_be_lower_is_asked_for_again(words):
    """Were the words read wrongly, a plan that raised a strength as it was told to would read the load too high."""
    made, reasons = tried(words, "")
    assert made.state == "proposed" and reasons == [None] and made.unread


def test_a_plan_with_the_lowered_strength_in_it_is_asked_for_once():
    made, reasons = tried(*LOWERED[3])
    assert made.state == "proposed" and reasons == [None] and not made.unread


TWO = "A 2.5 mm skin of 57 GPa and 560 MPa has a patch of 3 mm, 74 GPa and 395 MPa, a flush scarf of 45 to 1. The adhesive is 0.21 mm thick, with a shear modulus of 610 MPa, 37 MPa in shear and a plastic strain of 0.4."


def two(strength: str = "395", unit: str = "MPa", **others: str) -> dict:
    stated = {"laminate.thickness": ("2.5", "mm"), "laminate.modulus": ("57", "GPa"), "laminate.tension_strength": ("560", "MPa"), "patch.thickness": ("3", "mm"), "patch.modulus": ("74", "GPa"),
              "patch.tension_strength": (strength, unit), "scarf.slope": ("45", ""), "adhesive.thickness": ("0.21", "mm"), "adhesive.shear_modulus": ("610", "MPa"),
              "adhesive.shear_strength": ("37", "MPa"), "adhesive.plastic_strain": ("0.4", "")} | {path.replace("__", "."): (value, "") for path, value in others.items()}
    return plan(step("describe", TWO.partition(",")[0], [said(path, value, u) for path, (value, u) in stated.items()], True), step("answer", ASK, question=ASK, asks="strength"))


def second_of(words: str, raw: dict):
    who = Tries(two(), raw)
    made = sp.make_scarf_plan(who, f"{TWO} {words} {ASK}", {}, [])
    assert made.state == "proposed" and len(who.reasons) == 2, who.reasons
    return sp.worked({}, made.steps)["report"]["strength"]["load"], named(made)


BY_15 = "Reduce the patch's strength by 15 % for hot and wet."


@pytest.mark.parametrize("words, raw", [
    (BY_15, two("= 395 MPa / (1 - 15 %)", "")), (BY_15, two("= 395 MPa * (1 + 15 %)", "")), ("Knock the patch's strength down to 85 %.", two("= 560 MPa * 85 %", "")),
    (BY_15, two(laminate__tension_strength="= 560 MPa * (1 - 15 %)")), (BY_15, two("= 395 MPa * (1 - 15 %)", "", scarf__slope="= 45 * (1 - 15 %)")),
    (BY_15, plan(question="Is the patch's strength 395 MPa or lower?"))])
def test_a_second_plan_that_does_more_or_other_than_lower_that_strength_is_not_taken(words, raw):
    """Each stood on its own before, and the first three read 901, 880 and 923 N/mm where the first plan has 766 and 651 is right (the reviewer's cases, VR-1101)."""
    load, left = second_of(words, raw)
    assert load == pytest.approx(second_of(words, two())[0]) and len(left) == 1 and left[0] in words


@pytest.mark.parametrize("words, working", [(BY_15, "= 395 MPa * (1 - 15 %)"), ("Knock the patch's strength down to 85 %.", "= 395 MPa * 85 %")])
def test_a_second_plan_that_lowers_that_strength_and_nothing_else_is_taken(words, working):
    load, left = second_of(words, two(working, ""))
    assert load == pytest.approx(second_of(words, two())[0] * .85) and not left


def test_what_goes_back_leaves_it_open_whether_the_strength_is_lowered_already():
    who = Tries(two(), two())
    made = sp.make_scarf_plan(who, f"{TWO} The patch's strength is already knocked down to 85 %. {ASK}", {}, [])
    assert "Where it says that is done already" in who.reasons[1][0] and made.state == "proposed" and len(named(made)) == 1


@pytest.mark.parametrize("words, raw, right", [
    ("The adhesive's shear strength drops by 40 % when wet.", two(adhesive__shear_strength="= 37 MPa * (1 - 40 %)"), None),
    ("The patch's strength is reduced by 60 MPa.", two("= 395 MPa - 60 MPa", ""), 335 / 395)])
def test_a_lowered_adhesive_and_an_amount_taken_off_are_taken(words, raw, right):
    """Two kinds of right second plan the reviewer's second look found refused, or not asked for."""
    load, left = second_of(words, raw)
    assert not left and load == pytest.approx(second_of(words, two())[0] * (right or 1))


def test_an_amount_taken_off_is_not_the_strength():
    words = "The patch's strength is reduced by 60 MPa."
    load, left = second_of(words, two("60", "MPa"))
    assert load == pytest.approx(second_of(words, two())[0]) and left == [words.rstrip(".")]


EACH = two("= 395 MPa * (1 - 15 %)", "", laminate__tension_strength="= 560 MPa * (1 - 15 %)")


@pytest.mark.parametrize("sides", ["Both laminates lose", "The laminates lose", "The skins lose", "Both plates lose", "The adherends lose", "Both parts lose"])
def test_a_lowering_of_both_sides_worked_into_one_is_named(sides):
    words, one = f"{sides} 15 % of their strength.", two(laminate__tension_strength="= 560 MPa * (1 - 15 %)")
    checked = sp.check_scarf_plan(one, f"{TWO} {words} {ASK}", {}, shows=True)
    assert checked.ok and named(checked) == [words.rstrip(".")]
    assert second_of(words, one)[1] == [words.rstrip(".")]
    load, left = second_of(words, EACH)
    assert not left and load == pytest.approx(.85 * second_of(words, two())[0])


def test_a_patch_lowered_beside_values_stated_for_both_sides_is_taken():
    """The values said of both sides become the patch's own, equal ones, and are no change."""
    given = "The laminate is 2.5 mm thick, 57 GPa and 560 MPa in tension, and the patch is the same. The scarf is 45 to 1. The adhesive is 0.21 mm thick, with a shear modulus of 610 MPa and a shear strength of 37 MPa."
    words = "Reduce the patch's strength by 15 %."
    sentence = f"{given} {words} {ASK}"
    both = [said("both.thickness", "2.5", "mm"), said("both.modulus", "57", "GPa"), said("both.tension_strength", "560", "MPa"), said("scarf.slope", "45"), said("adhesive.thickness", "0.21", "mm"),
            said("adhesive.shear_modulus", "610", "MPa"), said("adhesive.shear_strength", "37", "MPa")]
    first = plan(step("describe", given.partition(",")[0], both, True), step("answer", ASK, question=ASK, asks="strength"))
    second = copy.deepcopy(first)
    second["steps"][0]["args"]["stated"].append(said("patch.tension_strength", "= 560 MPa * (1 - 15 %)"))
    model = Tries(first, second)
    made = sp.make_scarf_plan(model, sentence, {}, [])
    assert made.state == "proposed" and len(model.reasons) == 2
    assert sp.worked({}, made.steps)["report"]["strength"]["load"] == pytest.approx(0.85 * 1400, rel=1e-3)


def test_a_thickness_of_the_patchs_own_is_told_from_the_cuts():
    whole = {"units": "mm-MPa", "laminate": {"thickness": 6.0, "modulus": 57000.0, "tension_strength": 560.0}, "scarf": {"slope": 45.0, "depth": 2.0}}
    own = {**whole, "patch": {"thickness": 6.0, "modulus": 57000.0, "tension_strength": 476.0}}
    needs = {"patch.tension_strength": [476.0]}
    assert only_lowers(whole, {**own, "both": ["thickness"]}, needs) and not only_lowers(whole, own, needs)


SWAPPED = two("= 560 MPa * (1 - 15 %)", "", laminate__tension_strength="= 395 MPa * (1 - 15 %)")
UNTOLD = TWO.replace("57 GPa and 560 MPa has", "57 GPa has").replace("74 GPa and 395 MPa", "74 GPa") + " The strengths are 560 MPa and 395 MPa."


@pytest.mark.parametrize("given, words, raw", [
    (TWO, "Both laminates lose 15 % of their strength.", SWAPPED),  # the wrong way round
    (UNTOLD, "Both laminates lose 15 % of their strength.", EACH),  # nothing says which is which, lowered or not
])
def test_two_strengths_lowered_by_one_number_are_still_asked_of(given, words, raw):
    raw = copy.deepcopy(raw)
    raw["steps"][0]["quote"] = given.partition(",")[0]
    checked = sp.check_scarf_plan(raw, f"{given} {words} {ASK}", {}, shows=True)
    assert not checked.ok and checked.asking


@pytest.mark.parametrize("words", ["The patch's strength falls by 60 MPa.", "The patch's strength fell 60 MPa.", "The patch's strength is 60 MPa lower when wet.", "Take 60 MPa off the patch's strength.", "The patch's strength loses 60 MPa.",
                                   "The patch loses 60 MPa of its strength."])
def test_an_amount_taken_off_is_read_in_other_words(words):
    load, left = second_of(words, two("= 395 MPa - 60 MPa", ""))
    assert not left and load == pytest.approx(335 / 395 * second_of(words, two())[0])
    assert second_of(words, two("60", "MPa"))[1] == [words.rstrip(".")]


@pytest.mark.parametrize("words", ["The patch's strength falls 20 % when wet.", "The patch's strength dropped 20 %."])
def test_a_fall_of_a_share_is_never_a_fall_to_it(words):
    checked = sp.check_scarf_plan(two("= 395 MPa * 20 %", ""), f"{TWO} {words} {ASK}", {}, shows=True)
    assert not checked.ok or named(checked)
    load, left = second_of(words, two("= 395 MPa * (1 - 20 %)", ""))
    assert not left and load == pytest.approx(.8 * second_of(words, two())[0])


@pytest.mark.parametrize("words", ["After the drop 300 MPa of the patch's strength is left.", "When the temperature drops 300 MPa of the patch's strength is left.", "Once it has dropped 300 MPa is the patch's strength."])
def test_what_is_left_after_a_fall_is_no_amount_taken_off(words):
    who = Tries(two(), two("= 395 MPa - 300 MPa", ""))
    made = sp.make_scarf_plan(who, f"{TWO} {words} {ASK}", {}, [])
    assert len(who.reasons) == 1 and named(made) == [words.rstrip(".")]


@pytest.mark.parametrize("words", ["Both laminates' strengths are 10 % better at lower temperature.", "Both laminates' strengths improve by 10 % once the moisture drops."])
def test_a_rise_of_both_sides_beside_a_word_that_lowers_still_stands(words):
    each = two("= 395 MPa * (1 + 10 %)", "", laminate__tension_strength="= 560 MPa * (1 + 10 %)")
    assert sp.check_scarf_plan(each, f"{TWO} {words} {ASK}", {}, shows=True).ok
