"""A size the engineer writes as a fraction and the AI gives back as one (ADR-0248, direct_fractions.py)."""

import math

import pytest

from anisotropy_api.direct import Answer, Direct, as_read
from anisotropy_api.direct_fractions import in_decimals, inch_fractions

ASKED = "What is the shear stress in the bolts?"


def said(size: str, plate: str = "0.19 in") -> str:
    return f"Single shear lap joint, one row of 4 bolts, {size} diameter. The joint carries 6000 lb and the bolts share the load equally. Plates {plate} and 0.16 in thick. {ASKED}"


def solved(message: str, size: str, unit: str | None = "in", plate: str = "0.19") -> tuple[Direct, dict]:
    direct = Direct(message)
    values = [("shear", "single", None), ("rows.count", "1", None), ("rows.1.bolts", "4", None), ("bolt.diameter", size, unit), ("members.inner.thickness", plate, "in"),
              ("members.outer.thickness", "0.16", "in"), ("stiffness.method", "equal", None), ("applied.force", "6000", "lb")]
    return direct, direct.solve("bolted_joint", [{"path": path, "value": value, "unit": own} for path, value, own in values])


@pytest.mark.parametrize("message, value, unit, read", [
    ("5/16 in", "5/16", "in", "0.3125"), ("5/16 in", "5/16 in", None, "0.3125 in"), ('5/16"', '5/16"', None, '0.3125"'), ("5⁄16 in", "5/16 inches", None, "0.3125 inches"),
    ("½ in", "1/2 in", None, "0.5 in"), ("1½ in", "1 1/2 in", None, "1.5 in"), ("1-1/8 in", "1 1/8", "in", "1.125"), ("4 1/4 in bolts", "1/4", "in", "0.25"),
    ("1 1/8 in and 5/16 in thick", "=1 1/8 in - 5/16 in", "in", "=1.125 in - 0.3125 in"), ("5/16 in", "=5/16 in", None, "0.3125 in"), ("5/16-24 bolts", "5/16", "in", "0.3125"),
])
def test_a_fraction_the_message_writes_is_read(message, value, unit, read):
    assert in_decimals(value, unit, inch_fractions(message, as_read)) == read


@pytest.mark.parametrize("message, value, unit", [
    ("0.3125 in", "5/16", "in"), ("1 5/16 in", "5/16", "in"), ("5/16 in", "1 5/16", "in"), ("4 1/4 in bolts", "4 1/4", "in"), ("5/16 in", "5/16", "mm"), ("5/16 in", "5/16 mm", None),
    ("5/16 in", "5/16", None), ("5/16 in", "=6/(5/16)", "lb"), ("[0/90] and 5/16 in", "0/90", None), ("1/3 in", "1/3", "in"),
])
def test_any_other_fraction_stays_as_it_is(message, value, unit):
    assert in_decimals(value, unit, inch_fractions(message, as_read)) == value


@pytest.mark.parametrize("size, inches", [("5/16", 5 / 16), ("3/8", 3 / 8), ("1 1/8", 1.125)])
def test_the_result_and_the_heading_keep_the_engineers_words(size, inches):
    direct, found = solved(said(f"{size} in"), size)
    stress = next(row for row in found["rows"] if row["id"] == "s1.bolt_shear")
    assert stress["value"] == pytest.approx(6 / 4 / (math.pi * inches**2 / 4))
    answer = direct.reply([{"quote": f"one row of 4 bolts, {size} in diameter. The joint carries 6000 lb and the bolts share the load equally. Plates 0.19 in and 0.16 in thick. {ASKED}", "rows": ["s1.bolt_shear"]}])
    assert isinstance(answer, Answer) and f"{size} in diameter" in answer.text.split("\n")[0]


def test_a_step_reads_the_fraction_too():
    direct = Direct("A single lap joint 1 1/8 in wide carries a total load of 900 lb. What is the load for each inch of width?")
    assert direct.step("per_width", {"total": "900 lb", "width": "1 1/8 in"})["rows"][0]["value"] == pytest.approx(800)
    assert "refused" in direct.step("per_width", {"total": "900 lb", "width": "1/8 in"})


def test_a_quote_that_is_not_the_messages_is_still_refused():
    direct, _ = solved(said("5/16 in"), "5/16")
    assert "not words of the message" in direct.reply([{"quote": "4 bolts, 3/16 in diameter", "rows": ["s1.bolt_shear"]}])["refused"][0]


def test_a_plates_fraction_is_not_the_bolts():
    _, found = solved(said("3/8 in", "3/16 in"), "3/16", plate="3/16")
    assert "as the diameter" in found["refused"][0]
    _, found = solved(said("0.375 in", "0.1875 in"), "0.1875", plate="0.1875")
    assert "as the diameter" in found["refused"][0]


def test_a_bolt_as_thick_as_a_plate_is_still_answered():
    _, found = solved(said("3/16 in", "3/16 in"), "3/16", plate="3/16")
    assert found["rows"]
