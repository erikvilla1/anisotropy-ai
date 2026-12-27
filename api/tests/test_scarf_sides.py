"""A value of a message about a scarf goes to the side and the way its words name (ADR-0243 amendment 7, VR-829): "The patch is 4 mm thick" put on both sides read 2,000 N/mm where
1,500 is right, with nothing said. The model is played by plans written here: nothing calls one. `fixtures/scarf-sides.json`: messages with the side or the way they name, the ones
a plan could take instead, and changes and full statements that are never asked back."""

import json
import re
from pathlib import Path

import pytest

from anisotropy_api import scarf_planner as sp

from test_scarf_planner import LAYUP, PLY, SLOPE_ASK, plan, said, step
from test_scarf_unused import ALIKE_VALUES, ASK, SCARF

CASES = json.loads((Path(__file__).parent / "fixtures" / "scarf-sides.json").read_text(encoding="utf-8"))
STRENGTH = "tension_strength"


def checked(message: str, values: list, table: dict, whole: bool = False, ask: str = ASK):
    return sp.check_scarf_plan(plan(step("describe", message.rstrip(".")[:60], [said(*value) for value in values], whole), step("answer", ask, question=ask, asks="strength")), sp.read_sentence(f"{message} {ask}"), table)


def answered(message, values, table, answer):
    """The message planned as before, with the engineer's answer after it, as the page sends it."""
    raw = plan(step("describe", message.rstrip(".")[:60], [said(*value) for value in values], not table), step("answer", ASK, question=ASK, asks="strength"))
    return sp.check_scarf_plan(raw, sp.read_sentence(f"{message} {ASK} {answer}"), table)


def offered(asking: str) -> tuple[str, str]:
    """The two things a question offers, in its own words, the plan's own last: "Is 4 mm the thickness of the patch alone, or of both the laminate and the patch?"."""
    m = re.fullmatch(r"(?:Is|Are) .+? (?=(?:the|for)\b)(.+), or (.+)\?", asking)
    assert m, asking
    return m[1], m[2]


def confirmed(asking: str) -> str:
    """What the page sends for the engineer's "yes" to "Is this right: ...?", and the plan's own value of the two a question offers."""
    listed = re.fullmatch(r"Is this right: (.+)\? If not, please say which is which\.", asking)
    said_ = listed[1] if listed else offered(asking)[1]
    return f"{said_[0].upper()}{said_[1:]}."


def settled(message, values, table):
    """A right plan is worked, or is asked of once: "yes" settles the whole statement. The question it took, or None."""
    found = checked(message, values, table, not table)
    if found.ok:
        return None
    assert found.ask_now and found.asking, (message, found.reasons)
    after = answered(message, values, table, confirmed(found.asking))
    assert after.ok, (message, found.asking, after.asking or after.reasons)
    return found.asking


def load(found, table: dict) -> float:
    assert found.ok, found.reasons
    return sp.worked(table, found.steps)["report"]["strength"]["load"]


def table_of(message: str, values: list) -> dict:
    found = checked(message, [(e["path"], e["value"], e["unit"]) for e in values], {}, True)
    assert found.ok, found.reasons
    return sp.worked({}, found.steps)["table"]


HELD = table_of(SCARF, [said("scarf.slope", "20") if e["path"] == "scarf.slope" else e for e in ALIKE_VALUES])  # two alike sides of 3 mm and 500 MPa: 1,500 N/mm
PLIED = table_of(SLOPE_ASK.partition(" What load")[0], [LAYUP, said("scarf.slope", "25"), *PLY])
WRONG = [(m, f"{o}.{key}", value, unit) for m, value, unit, key, _, others in CASES["side"] for o in others] + [(m, f"{side}.{o}", value, "MPa") for m, value, side, _, others in CASES["way"] for o in others]
RIGHT = [(m, f"{side}.{key}", value, unit) for m, value, unit, key, side, _ in CASES["side"]] + [(m, f"{side}.{key}", value, "MPa") for m, value, side, key, _ in CASES["way"]]


@pytest.mark.parametrize("message, path, value, unit", WRONG)
def test_a_value_on_a_side_or_in_a_way_its_words_do_not_name_is_asked_back(message, path, value, unit):
    found = checked(message, [(path, value, unit)], HELD)
    assert not found.ok and found.asking and value in found.asking and found.asking.endswith("?"), found.reasons
    assert not re.search(r"_|\w\.[a-zA-Z]", found.asking)  # no name of the code in it


@pytest.mark.parametrize("message, path, value, unit", RIGHT)
def test_the_same_words_planned_as_they_say_are_never_asked_back(message, path, value, unit):
    side, _, key = path.partition(".")
    held = sp.worked(HELD, checked(message, [(path, value, unit)], HELD).steps)["table"]
    sizes = {"both": ("laminate",)}.get(side, (side,))
    assert all(held[one][key] == pytest.approx(float(value) * {"GPa": 1000, "in": 25.4}.get(unit, 1)) for one in sizes)


@pytest.mark.parametrize("message, value, unit, key, wrong", CASES["ply"])
def test_a_plys_values_go_to_the_ones_the_words_name(message, value, unit, key, wrong):
    assert checked(message, [(f"both.{key}", value, unit)], PLIED).ok
    found = checked(message, [(f"both.{wrong}", value, unit)], PLIED)
    assert not found.ok and found.asking


@pytest.mark.parametrize("message, values", CASES["change"])
def test_an_ordinary_change_is_never_asked_back(message, values):
    assert checked(message, values, HELD).ok


# the statements that leave a value's side to the order the sides came in before, or say it once for several lists: an order the words do not give each list settles nothing
IN_NO_ORDER = ("when it measures", "the skin first and the patch second", "strength 480 MPa and 600 MPa in that order", "The skin and patch thicknesses are 3 mm and 3.5 mm, the moduli",
               "Strengths 470 MPa and 590 MPa in that order", "Skin/patch thickness 3.4 mm and 3.8 mm, modulus", "Skin and patch are 2.6 mm and 3.2 mm thick, with moduli", "and their strengths 430 MPa and 560 MPa, in that order")


@pytest.mark.parametrize("message, values, carries", CASES["full"])
def test_a_full_statement_is_worked_or_asked_of_once_and_keeps_its_answer(message, values, carries):
    found = checked(message, values, {}, True)
    if not found.ok:  # its words leave open which value is which, and one "yes" settles them all
        assert any(words in message for words in IN_NO_ORDER)
        found = answered(message, values, {}, confirmed(found.asking))
    assert load(found, {}) == pytest.approx(carries, rel=1e-3)


@pytest.mark.parametrize("message, values", CASES["full_wrong"])
def test_a_full_statement_with_two_values_the_wrong_way_round_is_asked_back(message, values):
    found = checked(message, values, {}, True)
    assert not found.ok and found.asking


def test_the_reviewers_three_read_too_strong_before():
    """2,000 and 2,100 N/mm in silence; 1,500 is right for each."""
    for message, wrong, right, asked in [("The patch is 4 mm thick.", ("both.thickness", "4", "mm"), ("patch.thickness", "4", "mm"), "Is 4 mm the thickness of the patch alone, or of both the laminate and the patch?"),
                                         ("The patch strength is 700 MPa.", ("both.tension_strength", "700", "MPa"), ("patch.tension_strength", "700", "MPa"), "Is 700 MPa the strength in tension of the patch alone, or of both the laminate and the patch?"),
                                         ("The compression strength is 700 MPa.", ("both.tension_strength", "700", "MPa"), ("both.compression_strength", "700", "MPa"), "Is 700 MPa the strength in compression, or the strength in tension?")]:
        assert checked(message, [wrong], HELD).asking == asked
        assert load(checked(message, [right], HELD), HELD) == pytest.approx(1500, rel=1e-3)


@pytest.mark.parametrize("message, path, value, unit, to", [("The patch is 4 mm thick.", "both.thickness", "4", "mm", "patch.thickness"), ("The compression strength is 700 MPa.", "both.tension_strength", "700", "MPa", "both.compression_strength")])
def test_the_model_is_told_where_the_sentence_puts_it(message, path, value, unit, to):
    assert to in checked(message, [(path, value, unit)], HELD).reasons[0]


@pytest.mark.parametrize("answer, path", [("Both", "both.thickness"), ("Both of them.", "both.thickness"), ("both sides", "both.thickness"), ("The laminate too.", "both.thickness"), ("The patch only", "patch.thickness"), ("Just the patch.", "patch.thickness")])
def test_the_engineers_answer_settles_the_question(answer, path):
    """The page sends the message again with the answer after it."""
    message = f"The patch is 4 mm thick. {ASK} {answer}"
    raw = plan(step("describe", "The patch is 4 mm thick", [said(path, "4", "mm")], False), step("answer", ASK, question=ASK, asks="strength"))
    assert sp.check_scarf_plan(raw, message, HELD).ok
    if path != "both.thickness":
        raw["steps"][0]["args"]["stated"] = [said("both.thickness", "4", "mm")]
        assert not sp.check_scarf_plan(raw, message, HELD).ok


def test_the_way_is_settled_by_an_answer_too():
    raw = plan(step("describe", "The compression strength is 700 MPa", [said("both.tension_strength", "700", "MPa")], False), step("answer", ASK, question=ASK, asks="strength"))
    assert not sp.check_scarf_plan(raw, f"The compression strength is 700 MPa. {ASK}", HELD).ok
    assert sp.check_scarf_plan(raw, f"The compression strength is 700 MPa. {ASK} In tension.", HELD).ok


@pytest.mark.parametrize("paths, asked", [("patch.tension_strength", False), ("both.tension_strength", True), ("laminate.tension_strength", True)])
def test_a_comparison_is_held_to_its_words_too(paths, asked):
    quote = "Compare patch strengths of 550 MPa and 700 MPa"
    found = sp.check_scarf_plan(plan(step("compare", quote, [said(paths, "550", "MPa"), said(paths, "700", "MPa")], question="Which is better?")), f"{quote}.", HELD)
    assert found.ok is not asked
    if asked:
        assert found.asking == "Are 550 MPa and 700 MPa for the patch alone, or for both the laminate and the patch?" if paths.startswith("both") else found.asking


@pytest.mark.parametrize("message, path", [("The patch is stronger than the laminate, 700 MPa.", "patch.tension_strength"), ("The patch is weaker than the laminate, which is 700 MPa.", "laminate.tension_strength"),
                                           ("The patch is weaker than the laminate (700 MPa).", "laminate.tension_strength"), ("The patch, not the laminate, is 700 MPa.", "patch.tension_strength")])
def test_a_side_named_to_be_compared_with_is_told_from_the_one_the_number_is_of(message, path):
    assert checked(message, [(path, "700", "MPa")], HELD).ok
    assert checked(message, [("both.tension_strength", "700", "MPa")], HELD).asking


def test_a_layup_goes_to_the_side_its_words_name():
    message = "The patch is laid up [0/45/-45/90]2s."
    assert checked(message, [("patch.layup", "[0/45/-45/90]2s", "")], PLIED).ok
    assert checked(message, [("both.layup", "[0/45/-45/90]2s", "")], PLIED).asking


def test_a_statement_of_one_plate_put_back_is_one_scarf_however_it_is_planned():
    """"A 3 mm laminate" beside "the same laminate put back" names the laminate and means both: no other scarf comes of it, so nothing is asked."""
    message = SCARF.replace("plate", "laminate")
    alike = [(e["path"], "20" if e["path"] == "scarf.slope" else e["value"], e["unit"]) for e in ALIKE_VALUES]
    both, one = checked(message, alike, {}, True), checked(message, [(path.replace("both.", "laminate."), *rest) for path, *rest in alike], {}, True)
    assert load(both, {}) == pytest.approx(load(one, {})) == pytest.approx(1500, rel=1e-3)


def test_a_value_the_message_gives_the_patch_alone_is_not_the_laminates_too():
    """The laminate's strength is not stated, and the patch's never stands in for it."""
    message = "A 3 mm laminate of 60 GPa has a 3 mm patch of 60 GPa and 500 MPa in a scarf of 20 to 1. The adhesive is 0.15 mm thick, 800 MPa in shear modulus, 35 MPa in shear strength, with a plastic strain of 0.4."
    values = [("both.thickness", "3", "mm"), ("both.modulus", "60", "GPa"), ("scarf.slope", "20", ""), *((e["path"], e["value"], e["unit"]) for e in ALIKE_VALUES if e["path"].startswith("adhesive"))]
    assert checked(message, [*values, ("both.tension_strength", "500", "MPa")], {}, True).asking
    assert checked(message, [*values, ("patch.tension_strength", "500", "MPa")], {}, True).ok


@pytest.mark.parametrize("word", ["zorbly", "presumably", "finally", "Tuesday", "re-measured", "apparently"])
def test_a_word_nobody_listed_does_not_hide_the_side(word):
    """The side is read from where the number stands, so an unlisted word in any gap changes nothing."""
    words = "The patch is 4 mm thick".split()
    for at in range(len(words) + 1):
        if at == 4:  # inside "4 mm"
            continue
        message = " ".join([*words[:at], word, *words[at:]]) + "."
        assert checked(message, [("both.thickness", "4", "mm")], HELD).asking, message


def test_a_name_the_scarf_has_stands_for_its_side_in_a_later_message():
    message = "Two plates meet in a scarf of 20 to 1. The titanium is 3 mm, 110 GPa and 900 MPa and the carbon is 3 mm, 60 GPa and 600 MPa. The adhesive is 0.15 mm thick, 800 MPa in shear modulus, 35 MPa in shear strength, with a plastic strain of 0.4."
    joint = [("laminate.name", "titanium", ""), ("patch.name", "carbon", ""), ("laminate.thickness", "3", "mm"), ("laminate.modulus", "110", "GPa"), ("laminate.tension_strength", "900", "MPa"), ("patch.thickness", "3", "mm"),
             ("patch.modulus", "60", "GPa"), ("patch.tension_strength", "600", "MPa"), ("scarf.slope", "20", ""), *((e["path"], e["value"], e["unit"]) for e in ALIKE_VALUES if e["path"].startswith("adhesive"))]
    table = sp.worked({}, checked(message, joint, {}, True).steps)["table"]
    for words in ("The carbon is now 700 MPa.", "The carbon plate is now 700 MPa."):
        assert checked(words, [("patch.tension_strength", "700", "MPa")], table).ok
        assert checked(words, [("laminate.tension_strength", "700", "MPa")], table).asking and checked(words, [("both.tension_strength", "700", "MPa")], table).asking
