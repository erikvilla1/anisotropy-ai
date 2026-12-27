"""The rules by which a value of a message about a scarf is said of a side or a way (ADR-0243 amendment 7), each tried over forms put together here and not over chosen wordings (VR-920):
a side may be named before its number or after it, whatever mark stands between; letters that have their number say nothing of the next one; two things that could both be the laminate are
two sides; and every question can be answered by one of the two things it offers."""

import itertools
import re

import pytest

from anisotropy_api import scarf_planner as sp

from test_scarf_planner import plan, said, step
from test_scarf_sides import ALIKE_VALUES, ASK, CASES, HELD, PLIED, WRONG, checked

NUMBERS = {"thickness": ("2.4 mm", "3.1 mm"), "modulus": ("55 GPa", "67 GPa"), "tension_strength": ("540 MPa", "630 MPa")}
WORDS = {"thickness": "Thickness", "modulus": "Modulus", "tension_strength": "Strength"}
GLUE = "The adhesive is 0.15 mm thick, 800 MPa in shear modulus, 35 MPa in shear strength, with a plastic strain of 0.4."
SCARF = [("scarf.slope", "20", ""), *((e["path"], e["value"], e["unit"]) for e in ALIKE_VALUES if e["path"].startswith("adhesive"))]


def sides(first="laminate", second="patch", keys=tuple(NUMBERS)):
    return [(f"{side}.{key}", *NUMBERS[key][n].split()) for n, side in enumerate((first, second)) for key in keys] + SCARF


AFTER = ["{v} ({n})", "{v} [{n}]", "{v} (the {n})", "{v} (for the {n})", "{v} for the {n}", "{v} in the {n}", "{v} {n}", "{v} - {n}", "{v}, {n}", "{v} / {n}", "{v} ({n}, measured)"]
BEFORE = ["{n} {v}", "{n}: {v}", "{n} = {v}", "the {n} is {v}", "{n} ({v})", "for the {n} {v}"]
JOINS = [", ", " and ", "; ", ", and "]


@pytest.mark.parametrize("one, two", [("skin", "patch"), ("parent", "plug")])
@pytest.mark.parametrize("form", AFTER + BEFORE)
def test_a_side_may_be_named_before_its_number_or_after_it(form, one, two):
    for join in JOINS:
        if join.strip() == "," and ", " in form and "(" not in form:
            continue  # "2.4 mm, skin, 3.1 mm, patch": covered by the joins that do not repeat its own mark
        lists = " ".join(f"{WORDS[key]}: {join.join((form.format(v=values[0], n=one), form.format(v=values[1], n=two)))}." for key, values in NUMBERS.items())
        found = checked(f"A flush scarf of 20 to 1. {lists} {GLUE}", sides(), {}, True)
        assert found.ok, (lists, found.asking or found.reasons)


@pytest.mark.parametrize("form", [*AFTER[:7], *BEFORE])
def test_two_values_the_wrong_way_round_are_asked_back_in_each_of_those_forms(form):
    values = NUMBERS["tension_strength"]
    said_ = " and ".join((form.format(v=values[0], n="skin"), form.format(v=values[1], n="patch")))
    wrong = [("patch.tension_strength", *values[0].split()), ("laminate.tension_strength", *values[1].split())]
    assert checked(f"Strengths are now {said_}.", wrong, HELD).asking, said_


@pytest.mark.parametrize("remark", ["measured", "data sheet", "from the panel tests", "test", "as the laminate supplier says"])
def test_a_remark_beside_a_number_names_no_side(remark):
    message = f"A flush scarf of 20 to 1. The skin is 2.4 mm ({remark}), 55 GPa ({remark}) and 540 MPa. The patch is 3.1 mm ({remark}), 67 GPa ({remark}) and 630 MPa ({remark}). {GLUE}"
    found = checked(message, sides(), {}, True)
    assert found.ok, found.asking


LETTERS = {"E1": ("E1", "E11", "E_1"), "E2": ("E2", "E22", "E_2"), "G12": ("G12", "G12", "G_12"), "nu12": ("nu12", "v12", "Poisson's ratio"), "F1t": ("F1t", "Xt", "X_t"), "F1c": ("F1c", "Xc", "X_c"), "F2t": ("F2t", "Yt", "Y_t"), "F2c": ("F2c", "Yc", "Y_c"), "F6": ("F6", "S", "S12")}
PLY = {"E1": ("142", "GPa"), "E2": ("8.7", "GPa"), "G12": ("4.4", "GPa"), "nu12": ("0.31", ""), "F1t": ("2160", "MPa"), "F1c": ("1310", "MPa"), "F2t": ("57", "MPa"), "F2c": ("222", "MPa"), "F6": ("91", "MPa")}


@pytest.mark.parametrize("style", range(3))
@pytest.mark.parametrize("turn", range(9))
def test_a_plys_values_by_their_letters_are_never_asked_of_in_any_order(style, turn):
    """The value after "nu12 0.31" is not nu12: a value's letters are the ones written for it."""
    keys = list(PLY)[turn:] + list(PLY)[:turn]
    for form, join in ((" ", ", "), (" = ", ", "), (" of ", " and ")):
        message = f"The ply now has {join.join(f'{LETTERS[key][style]}{form}{' '.join(PLY[key]).strip()}' for key in keys)}."
        found = checked(message, [(f"both.{key}", *PLY[key]) for key in keys], PLIED)
        assert found.ok, (message, found.asking or found.reasons)


@pytest.mark.parametrize("words", ["F1t {a}, F1c {b}", "Xt = {a} and Xc = {b}", "{a} (Xt), {b} (Xc)", "Xt, Xc = {a}, {b}"])
def test_two_letters_the_wrong_way_round_are_asked_back_where_each_has_its_own_number(words):
    message = f"The ply now has {words.format(a='2160 MPa', b='1310 MPa')}."
    assert checked(message, [("both.F1t", "2160", "MPa"), ("both.F1c", "1310", "MPa")], PLIED).ok
    if "Xt, Xc" not in words:  # of a list whose letters all come first, only that the letters are among them is read
        assert checked(message, [("both.F1c", "2160", "MPa"), ("both.F1t", "1310", "MPa")], PLIED).asking


@pytest.mark.parametrize("one, two", itertools.permutations(["skin", "laminate", "parent laminate", "laminate we lay up", "skin panel", "substrate"], 2))
def test_two_things_that_could_both_be_the_laminate_are_two_sides(one, two):
    found = checked(f"The {one} is 2.4 mm, 55 GPa and 540 MPa, and the {two} is 3.1 mm, 67 GPa and 630 MPa. The scarf is 20 to 1. {GLUE}", sides(), {}, True)
    assert found.ok, found.asking


@pytest.mark.parametrize("goes_on", ["and it is {v}", "and is itself {v}", "and has {v}", "; its values are {v}", "and is {v}"])
def test_what_goes_on_after_two_things_are_named_is_not_given_to_the_nearer(goes_on):
    message = f"A patch is let into a skin of 2.4 mm, 55 GPa and 540 MPa {goes_on.format(v='3.1 mm, 67 GPa and 630 MPa')}. The scarf is 20 to 1. {GLUE}"
    found = checked(message, sides(), {}, True)
    assert found.ok, found.asking


@pytest.mark.parametrize("words, first", [("{a} for the patch; {b} for the skin", "patch"), ("{a} for the skin, {b} for the patch", "laminate"), ("{a} (patch), {b} (skin)", "patch")])
def test_a_side_after_a_list_is_of_the_whole_list(words, first):
    lists = [f"{NUMBERS['thickness'][n]}, {NUMBERS['modulus'][n]} and {NUMBERS['tension_strength'][n]}" for n in (0, 1)]
    message = f"A flush scarf of 20 to 1. {words.format(a=lists[0], b=lists[1])}. {GLUE}"
    second = "laminate" if first == "patch" else "patch"
    assert checked(message, sides(first, second), {}, True).ok
    assert checked(message, sides(second, first), {}, True).asking


def test_of_two_values_in_one_unit_a_side_after_them_may_be_the_lasts_alone():
    assert checked("The strengths are 540 MPa and 630 MPa for the patch.", [("laminate.tension_strength", "540", "MPa"), ("patch.tension_strength", "630", "MPa")], HELD).ok


@pytest.mark.parametrize("where", ["Under the patch", "Next to the patch", "Outside the patch", "Around the plug"])
def test_a_place_is_not_the_thing_a_number_is_of(where):
    assert checked(f"{where}, the skin is 4 mm.", [("laminate.thickness", "4", "mm")], HELD).ok
    assert checked(f"{where}, the skin is 4 mm.", [("patch.thickness", "4", "mm")], HELD).asking


@pytest.mark.parametrize("tail", ["and the patch goes with it", "and the patch follows it", "and the patch gets that too", ", and the patch does the same", ", on both sides of the bond", ", use it for both sides"])
def test_words_after_a_value_that_give_it_to_the_other_side_too(tail):
    assert checked(f"The skin is now 4 mm {tail}.".replace(" ,", ","), [("both.thickness", "4", "mm")], HELD).ok


# ------------------------------------------------------------------------------------------- every question is settled by one of the two things it offers
def answered(message, values, table, answer):
    """The message planned as before, with the engineer's answer after it, as the page sends it."""
    raw = plan(step("describe", message.rstrip(".")[:60], [said(*value) for value in values], False), step("answer", ASK, question=ASK, asks="strength"))
    return sp.check_scarf_plan(raw, sp.read_sentence(f"{message} {ASK} {answer}"), table)


def offered(asking: str) -> tuple[str, str]:
    """The two things a question offers, in its own words: "Is 4 mm the thickness of the patch alone, or of both the laminate and the patch?"."""
    m = re.fullmatch(r"(?:Is|Are) .+? (?=(?:the|for)\b)(.+), or (.+)\?", asking)
    assert m, asking
    return m[1], m[2]


ASKED = [(m, [(path, value, unit)], HELD) for m, path, value, unit in WRONG] + [(m, [(f"both.{wrong}", value, unit)], PLIED) for m, value, unit, _, wrong in CASES["ply"]]


@pytest.mark.parametrize("n, message, values, table", [(n, *asked) for n, asked in enumerate(ASKED)])
def test_an_answer_that_picks_what_the_plan_did_settles_the_question(n, message, values, table):
    """The page sends the message again with the answer after it. Every kind of question this check writes is among these."""
    _, second = offered(checked(message, values, table).asking)
    answer = (f"{second[0].upper()}{second[1:]}.", second, f"It is {second}.", f"I mean {second}.")[n % 4]
    found = answered(message, values, table, answer)
    assert found.ok, (message, answer, found.asking or found.reasons)


@pytest.mark.parametrize("message, values, table", ASKED[::2])
def test_an_answer_that_picks_the_other_does_not_let_the_plan_through(message, values, table):
    first, _ = offered(checked(message, values, table).asking)
    assert answered(message, values, table, f"{first[0].upper()}{first[1:]}.").asking


@pytest.mark.parametrize("answer, path", [("F1t", "F1t"), ("Xt.", "F1t"), ("Along the fibres, in tension", "F1t"), ("The transverse tension strength.", "F2t"), ("in compression along the fibres", "F1c"), ("Y_c", "F2c")])
def test_a_plys_value_is_settled_by_its_letters_or_by_its_ways(answer, path):
    wrong = "The F2c of the ply is 1500 MPa." if path != "F2c" else "The F1c of the ply is 1500 MPa."
    assert checked(wrong, [(f"both.{path}", "1500", "MPa")], PLIED).asking
    assert answered(wrong, [(f"both.{path}", "1500", "MPa")], PLIED, answer).ok
