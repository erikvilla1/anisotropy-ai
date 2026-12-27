"""The averages of a bonded lap whose moduli the message does not give (ADR-0248, direct_bare.py)."""

import pytest

from anisotropy_api.direct import Answer, Direct
from anisotropy_api.direct_bare import bonds_said

LAP = "A single lap bonded joint carries 200 N/mm of width over an overlap of 25 mm. The plate the load comes in through is 2 mm thick and the plate it leaves through is 3 mm. "
DOUBLE = "A double lap bonded joint: the middle plate, 4 mm thick, passes 200 N/mm of width into two outer plates of 3 mm each over an overlap of 25 mm. "
AVERAGE = "What is the average shear stress in the adhesive?"
ENTRIES = [("applied.load", "200", "N/mm"), ("steps.1.length", "25", "mm")]


def solved(message: str, entries) -> tuple[Direct, dict]:
    direct = Direct(message)
    return direct, direct.solve("bonded_joint", [{"path": path, "value": value, "unit": unit or None} for path, value, unit in entries])


def values(found: dict) -> dict:
    return {row["id"]: row["value"] for row in found.get("rows", [])}


def test_the_averages_of_a_single_lap():
    direct, found = solved(LAP + AVERAGE, [*ENTRIES, ("steps.1.load_in_thickness", "2", "mm"), ("steps.1.load_out_thickness", "3", "mm")])
    rows = values(found)
    assert rows["s1.average_shear"] == pytest.approx(200 / 25) and rows["s1.stress_load_in"] == pytest.approx(100) and rows["s1.stress_load_out"] == pytest.approx(200 / 3)
    answer = direct.reply([{"quote": AVERAGE, "rows": ["s1.average_shear"]}])
    assert isinstance(answer, Answer) and "the shear stress at its ends is higher and is not worked: 8 MPa" in answer.text
    assert answer.table is None  # no joint is handed on that the solver could not work


def test_a_double_lap_shares_the_load_between_its_two_bonds():
    entries = [*ENTRIES, ("steps.1.load_in_thickness", "4", "mm"), ("steps.1.load_out_thickness", "3", "mm")]
    rows = values(solved(DOUBLE + AVERAGE, [*entries, ("middle", "load_in", "")])[1])
    assert rows["s1.average_shear"] == pytest.approx(4) and rows["s1.stress_load_in"] == pytest.approx(50) and rows["s1.stress_load_out"] == pytest.approx(200 / 2 / 3)
    assert not values(solved(DOUBLE + AVERAGE, entries)[1])  # one bond, where the message says two
    assert not values(solved(DOUBLE.replace("into two outer plates", "into each of two outer plates") + AVERAGE, [*entries, ("middle", "load_in", "")])[1])
    assert not values(solved(LAP + AVERAGE, [*ENTRIES, ("middle", "load_in", "")])[1])


def test_other_units():
    message = "A single lap bonded joint 2 in wide carries 1200 lb over an overlap of 0.5 in. " + AVERAGE
    rows = solved(message, [("applied.force", "1200", "lb"), ("applied.width", "2", "in"), ("steps.1.length", "0.5", "in")])[1]["rows"]
    row = next(row for row in rows if row["id"] == "s1.average_shear")
    assert row["value"] * {"psi": 1, "ksi": 1000}[row["unit"]] == pytest.approx(1200)


@pytest.mark.parametrize("asks", ["What is the shear stress in the adhesive?", "What is the largest shear stress in the adhesive?", "What stress is in the glue?", "What is the margin of safety?"])
def test_an_average_answers_only_a_question_for_one(asks):
    direct, found = solved(LAP.split(" The plate")[0] + " " + asks, ENTRIES)
    assert all("refused" in direct.reply([{"quote": asks, "rows": [row]}]) for row in ("s1.average_shear",) if row in values(found))
    assert "Still needed" in direct.reply([{"quote": asks, "needs": "s1"}]).text


def test_no_strength_is_set_against_an_average_unless_it_is_for_one():
    message = LAP + "The adhesive's shear strength is 30 MPa. What is the margin of safety?"
    direct, _ = solved(message, ENTRIES)
    assert "average" in direct.step("margin", {"strength": "30 MPa", "stress": "s1.average_shear"})["refused"][0]
    direct, _ = solved(message.replace("shear strength is", "allowable average shear stress is"), ENTRIES)
    assert direct.step("margin", {"strength": "30 MPa", "stress": "s1.average_shear"})["rows"]


@pytest.mark.parametrize("change", [("single lap", "scarf"), ("single lap", "stepped"), ("over an overlap", "on a patch over an overlap"), ("200 N/mm of width", "200 N/mm of width on each side")])
def test_a_joint_that_is_no_plain_lap_gets_no_average(change):
    assert not values(solved(LAP.replace(*change) + AVERAGE, ENTRIES)[1])


@pytest.mark.parametrize("words, bonds", [("a single lap", 1), ("a double-lap joint", 2), ("two plates bonded", None), ("a single lap and a double lap", None), ("bonded on both faces", 2), ("a scarf joint", 0)])
def test_how_many_bonds_the_words_say(words, bonds):
    assert bonds_said(words) == bonds


@pytest.mark.parametrize("words, bonds", [
    ("a lap joint of two symmetric laminates", None), ("a lap joint, both faces grit blasted", None), ("a lap joint with a fillet at both sides", None), ("a lap joint between two sandwich skins", None), ("a lap joint, not a double lap", None),
    ("a lap joint rather than a double lap", None), ("if it were a double lap", None), ("a lap joint whose strength was measured on double lap specimens", None), ("a lap joint with a double-lap shear strength of 10 MPa", None), ("a lap joint, not a single lap", None),
    ("the adhesive is sandwiched between the two sheets", None), ("a strap bonded on each side of the gap", None), ("a lap joint; the peel ply is taken off", None), ("a film laid in two adhesive layers", None), ("a lap joint with a single-lap shear strength of 24 MPa", None),
    ("a double lap specimen", 2), ("a single lap of symmetric laminates", 1), ("a double lap, both faces grit blasted", 2), ("a double strap joint", 2), ("two bond lines", 2), ("two outer plates", 2), ("both of the steel cover plates", 2), ("glued to both faces of the middle plate", 2),
    ("a strap on each side", 2), ("the middle plate is sandwiched between two plates", 2), ("this is a double lap, not a single lap", None), ("this is a single lap, not a double lap", None), ("a single or double lap", None), ("a lap joint loaded in peel", 0)])
def test_only_words_of_the_joint_say_how_many_bonds(words, bonds):
    assert bonds_said(words) == bonds


@pytest.mark.parametrize("words", ["Both faces are grit blasted. ", "The laminates are symmetric. ", "It is not a single lap. ", "It is not a double lap. "])
def test_no_average_where_the_words_may_mean_two_bonds_and_do_not_say_it(words):
    message = "Two plates are bonded with an overlap of 25 mm and carry 200 N/mm of width. "
    for more in ("", "The adhesive's single-lap shear strength is 24 MPa. "):  # nothing says how many bonds, so it is asked, and that alone
        assert "rows" not in solved(message + more + AVERAGE, ENTRIES)[1] and solved(message + more + AVERAGE, ENTRIES)[1]["needs"].startswith("whether one bond")
        assert values(solved(message.replace("bonded", "bonded in a single lap") + more + AVERAGE, ENTRIES)[1])
    assert not values(solved(message + words + AVERAGE, ENTRIES)[1])
    assert not values(solved(message + words + AVERAGE, [*ENTRIES, ("middle", "load_in", "")])[1])
