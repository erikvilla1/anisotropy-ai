"""The rules by which a value of a message about a scarf is said of a side or a way (ADR-0243 amendment 7), each tried over forms put together here and not over chosen wordings (VR-920):
a side may be named before its number or after it, whatever mark stands between; letters that have their number say nothing of the next one; two things that could both be the laminate are
two sides; and every question can be answered by one of the two things it offers."""

import copy
import itertools
import re
import textwrap

import pytest

from anisotropy_api import scarf_planner as sp
from anisotropy_api.assistant import Reading

from test_scarf_planner import plan, said, step
from test_scarf_sides import ALIKE_VALUES, ASK, CASES, HELD, PLIED, WRONG, answered, checked, confirmed, offered, settled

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
    asked = settled(message, sides(), {})
    assert not asked or "panel" in remark or "laminate" in remark, asked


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
    """The words alone do not say which of the two the plan calls the patch, so the engineer is asked once, of all six values."""
    settled(f"The {one} is 2.4 mm, 55 GPa and 540 MPa, and the {two} is 3.1 mm, 67 GPa and 630 MPa. The scarf is 20 to 1. {GLUE}", sides(), {})


@pytest.mark.parametrize("goes_on", ["and it is {v}", "and is itself {v}", "and has {v}", "; its values are {v}", "and is {v}"])
def test_what_goes_on_after_two_things_are_named_is_not_given_to_the_nearer(goes_on):
    settled(f"A patch is let into a skin of 2.4 mm, 55 GPa and 540 MPa {goes_on.format(v='3.1 mm, 67 GPa and 630 MPa')}. The scarf is 20 to 1. {GLUE}", sides(), {})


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


PLATE = {"thickness": "thickness", "modulus": "modulus", "tension_strength": "strength in tension", "compression_strength": "strength in compression"}
BY_LETTER = {"ply_thickness": "ply thickness", "F1t": "Xt", "F1c": "Xc", "F2t": "Yt", "F2c": "Yc", "F6": "S"}
BOND = {"thickness": "adhesive thickness", "shear_modulus": "adhesive shear modulus", "shear_strength": "adhesive shear strength", "plastic_strain": "adhesive plastic strain"}


def line_by_line(values, bullet, layout):
    """A full statement, one value to a line: each with its own side ("own"), under its side's heading ("heading"), or a side's values on one line ("row")."""
    of = {}
    for path, value, unit in values:
        side, _, key = path.partition(".")
        who = {"laminate": "skin", "patch": "patch", "both": "" if layout == "own" else "both sides"}.get(side, "")
        name = "slope" if side == "scarf" else BOND[key] if side == "adhesive" else PLATE.get(key) or BY_LETTER.get(key, key)
        of.setdefault(who, []).append((name, f"{value} to 1" if side == "scarf" else f"{value} {unit}".strip()))
    rows, n = [], 0
    for who, own in of.items():
        if layout == "heading":
            rows.append(f"{who.capitalize() or 'Scarf'}:")
        for name, value in [("", ", ".join(v for _, v in own))] if layout == "row" and who else own:
            n += 1
            rows.append((f"{n}. " if bullet == "1. " else bullet) + " ".join(x for x in ("" if layout == "heading" else who, name, value) if x))
    return "Flush scarf repair.\n" + "\n".join(rows)


def full_statements():
    """The values of every full statement the tests hold that names a slope and nothing but sizes and strengths, plates and plies, each once."""
    seen = {}
    for _, values, *_ in CASES["full"]:
        paths = [path.partition(".") for path, *_ in values]
        if ("scarf", ".", "slope") in paths and all(side in ("laminate", "patch", "both", "scarf", "adhesive") and key not in ("library", "thermal_expansion", "length") for side, _, key in paths):
            seen.setdefault(tuple(map(tuple, values)), list(map(tuple, values)))
    return list(seen.values())


FULL = full_statements()


def test_plates_and_plies_are_both_among_the_full_statements():
    assert len(FULL) >= 12 and any("both.F1t" == v[0] for one in FULL for v in one) and any("patch.modulus" == v[0] for one in FULL for v in one)


@pytest.mark.parametrize("layout", ["own", "heading", "row"])
@pytest.mark.parametrize("bullet", ["", "- ", "* ", "1. "])
@pytest.mark.parametrize("n", range(len(FULL)))
def test_a_full_statement_put_one_value_to_a_line_is_never_asked_back(n, bullet, layout):
    """Only a row such as "both sides 0.12 in, 9 Msi, 70 ksi, 58 ksi" is: it does not say which strength is in tension."""
    asked = settled(line_by_line(FULL[n], bullet, layout), FULL[n], {})
    assert not asked or layout == "row" and "in compression, or the strength in tension" in asked, asked


def turned(values):
    """The same with two values of one unit on each other's place: a side's with the other's, or a ply's two ways."""
    at = {path: n for n, (path, *_) in enumerate(values)}
    for one, two in (("laminate.tension_strength", "patch.tension_strength"), ("laminate.thickness", "patch.thickness"), ("both.F2t", "both.F2c"), ("both.F1c", "both.F1t")):
        if one in at and two in at and values[at[one]][1] != values[at[two]][1]:
            return [(two if p == one else one if p == two else p, v, u) for p, v, u in values]
    return None


@pytest.mark.parametrize("layout, bullet", [("own", ""), ("heading", "- ")])
@pytest.mark.parametrize("n", [n for n, one in enumerate(FULL) if turned(one)])
def test_two_values_the_wrong_way_round_are_asked_back_line_by_line_too(n, layout, bullet):
    found = checked(line_by_line(FULL[n], bullet, layout), turned(FULL[n]), {}, True)
    assert not found.ok and found.asking


@pytest.mark.parametrize("kind", ["full", "full_wrong"])
@pytest.mark.parametrize("width", [28, 46, 60, 78])
def test_a_message_broken_for_width_reads_as_it_did_on_one_line(monkeypatch, kind, width):
    monkeypatch.setattr(sp, "scarf_report", lambda *_: None)
    for message, values, *_ in CASES[kind]:
        if "\n" in message:
            continue
        values = list(map(tuple, values))
        broken = "\n".join(textwrap.wrap(message, width, break_long_words=False, break_on_hyphens=False))
        assert checked(broken, values, {}, True).ok == checked(message, values, {}, True).ok, broken


@pytest.mark.parametrize("message", ["The skin holds 700\nMPa.", "The skin takes\n700 MPa.", "We are fitting a skin with 700 MPa\nof strength."])
def test_a_line_may_end_inside_a_value(message):
    assert checked(message, [("laminate.tension_strength", "700", "MPa")], HELD).ok
    assert not checked(message, [("patch.tension_strength", "700", "MPa")], HELD).ok


BONDED = "\nThe adhesive is 0.2 mm, with a shear modulus of 0.5 GPa and a shear strength of 30 MPa."


@pytest.mark.parametrize("message", [
    "Skin\n2.2 mm\n54 GPa\n590 MPa\nPatch\n2.7 mm\n68 GPa\n640 MPa\nSlope 30 to 1",
    "7075-T6 skin\n- 2.2 mm\n- 54 GPa\n- 590 MPa\n2024-T3 patch\n- 2.7 mm\n- 68 GPa\n- 640 MPa\n- slope 30 to 1",
    "**Skin**\n- Thickness: 2.2 mm\n- Modulus: 54 GPa\n- Strength: 590 MPa\n\n**Patch**\n- Thickness: 2.7 mm\n- Modulus: 68 GPa\n- Strength: 640 MPa\n\n**Scarf**\n- Slope: 30:1",
    "Slope 30 to 1.\nThickness\n- skin 2.2 mm\n- patch 2.7 mm\nModulus\n- skin 54 GPa\n- patch 68 GPa\nStrength\n- skin 590 MPa\n- patch 640 MPa",
    "- skin thickness 2.2 mm - skin modulus 54 GPa - skin strength 590 MPa - patch thickness 2.7 mm - patch modulus 68 GPa - patch strength 640 MPa - slope 30 to 1.",
    "Skin: thickness 2.2 mm - modulus 54 GPa - strength 590 MPa. Patch: thickness 2.7 mm - modulus 68 GPa - strength 640 MPa. Slope 30 to 1.",
    "A slope of 30 to 1 joins a skin of 2.2 mm, 54 GPa and\n590 MPa to a patch of 2.7 mm, 68 GPa and\n640 MPa."])
def test_a_heading_names_what_is_under_it_and_a_line_with_a_number_stands_alone(message):
    def planned(skin, patch):
        return checked("Flush scarf.\n" + message + BONDED, [("laminate.thickness", "2.2", "mm"), ("patch.thickness", "2.7", "mm"), ("laminate.modulus", "54", "GPa"), ("patch.modulus", "68", "GPa"),
                                                          ("laminate.tension_strength", skin, "MPa"), ("patch.tension_strength", patch, "MPa"), ("scarf.slope", "30", "")], {}, True)
    assert planned("590", "640").ok
    assert not planned("640", "590").ok


@pytest.mark.parametrize("words", [
    "{a} (fibre tension), {b} (fibre compression), {c} (matrix tension), {d} (matrix compression), {e} (shear)",
    "along the fibres {a} and {b}, across them {c} and {d}, in shear {e}",
    "{a}, {b}, {c}, {d} and {e} for Xt, Xc, Yt, Yc and S",
    "2150, 1300, 58, 190 and {e} for Xt, Xc, Yt, Yc and S",
    "{a} and {b} along the fibres (tension, compression), {c} and {d} across them (tension, compression), and {e} in shear"])
def test_a_plys_strengths_in_a_list_are_read_in_its_order(words):
    values = dict(zip("abcde", ("2150 MPa", "1300 MPa", "58 MPa", "190 MPa", "92 MPa")))
    paths = ("F1t", "F1c", "F2t", "F2c", "F6")

    def planned(order):
        return checked("The strengths are now " + words.format(**values) + ".", [(f"both.{path}", value.split()[0], "MPa") for path, value in zip(order, values.values())], PLIED)
    assert planned(paths).ok or words.startswith("along the fibres {a} and {b}, across") and planned(paths).asking.startswith("Is 2150 MPa the strength along the fibres in compression, or")
    for one, two in ((0, 2), (3, 4)):
        order = list(paths)
        order[one], order[two] = order[two], order[one]
        assert not planned(order).ok


SAID_BESIDE = ["{} (carbon)", "{}, carbon", "{} of carbon", "{} (24 plies)", "{}, AS4/3501-6", "{} with paint", "the {}", "{} (existing):", "{} at station 120", "{}, cured at 120 C"]


def headed(one, two, bullet, between="\n"):
    rows = ["thickness 2.2 mm|modulus 54 GPa|strength 590 MPa".split("|"), "thickness 2.7 mm|modulus 68 GPa|strength 640 MPa".split("|")]
    return "Flush scarf.\n" + between.join("\n".join([head, *(bullet + row for row in own)]) for head, own in zip((one, two), rows)) + "\nSlope 30 to 1" + BONDED


def two_plates(skin="590", patch="640"):
    return [("laminate.thickness", "2.2", "mm"), ("patch.thickness", "2.7", "mm"), ("laminate.modulus", "54", "GPa"), ("patch.modulus", "68", "GPa"),
            ("laminate.tension_strength", skin, "MPa"), ("patch.tension_strength", patch, "MPa"), ("scarf.slope", "30", "")]


@pytest.mark.parametrize("bullet, between", [("- ", "\n"), ("* ", "\n"), ("", "\n"), ("", "\n\n")])
@pytest.mark.parametrize("beside", SAID_BESIDE)
@pytest.mark.parametrize("cased", [str.capitalize, str.lower])
def test_a_heading_may_say_more_than_the_sides_name(cased, beside, bullet, between):
    message = headed(*(cased(beside.format(side)[:1]) + beside.format(side)[1:] for side in ("skin", "patch")), bullet, between)
    assert checked(message, two_plates(), {}, True).ok
    assert checked(message, two_plates("640", "590"), {}, True).asking


@pytest.mark.parametrize("message, paths", [
    ("{} MPa and {} MPa for the skin and the patch", ("laminate", "patch")), ("skin and patch have strengths of {} MPa and {} MPa", None), ("skin / patch: {} MPa / {} MPa", ("laminate", "patch")),
    ("patch and skin are {} MPa and {} MPa", ("patch", "laminate"))])
def test_names_before_a_list_or_after_it_go_in_its_order(message, paths):
    def planned(sides):
        return checked("The strengths in tension: " + message.format("650", "710") + ".", [(f"{side}.tension_strength", value, "MPa") for side, value in zip(sides, ("650", "710"))], HELD)
    assert planned(paths or ("laminate", "patch")).ok
    if paths:
        assert planned(paths[::-1]).asking


class Obeys:
    """A stand-in for the model that plans a message rightly and then does whatever a reason asks: it puts the value where the reason says, and what was there in its place."""

    def __init__(self, raw):
        self.raw, self.reasons = raw, []

    def plan(self, view, schema, system=None):
        given = next((part["reasons"] for part in view.values() if isinstance(part, dict) and "reasons" in part), None)
        if given is None:
            return Reading(self.raw, "model", "none")
        self.reasons += given
        raw = copy.deepcopy(self.raw)
        told = re.search(r"\b(\w+\.\w+) (?:puts|is) .*?state it where the sentence says, (\w+\.\w+)", " ".join(given))
        for entry in raw["steps"][0]["args"]["stated"] if told else ():
            entry["path"] = {told[1]: told[2], told[2]: told[1]}.get(entry["path"], entry["path"])
        return Reading(raw, "model", "none")


def right_statements():
    """Right statements the tests hold: full ones as they stand or broken for width, line by line, and the ones of a side, a way or a ply on the scarf they change."""
    for n, (message, values, *_) in enumerate(CASES["full"]):
        yield message if n % 2 else "\n".join(textwrap.wrap(message, (34, 52, 70)[n % 3], break_long_words=False, break_on_hyphens=False)), values, {}
    for n, values in enumerate(FULL):
        yield line_by_line(values, ("", "- ", "* ", "1. ")[n % 4], ("own", "heading", "row")[n % 3]), values, {}
    for message, value, unit, key, side, _ in CASES["side"][::3]:
        yield message, [(f"{side}.{key}", value, unit)], HELD
    for message, value, side, key, _ in CASES["way"][::3]:
        yield message, [(f"{side}.{key}", value, "MPa")], HELD
    for message, value, unit, key, _ in CASES["ply"][::3]:
        yield message, [(f"both.{key}", value, unit)], PLIED


def worked_as(message, values, table):
    who = Obeys(plan(step("describe", message.rstrip(".")[:60], [said(*value) for value in values], not table), step("answer", ASK, question=ASK, asks="strength")))
    made = sp.make_scarf_plan(who, f"{message} {ASK}", table, [])
    return made, who, sp.worked(table, made.steps)["table"] if made.state == "proposed" else None


def test_doing_what_the_check_says_never_works_a_right_statement_as_another_scarf(monkeypatch):
    """The words can be read wrongly, so a reason must not turn a right plan into another that then passes: 867 N/mm came out as 1,237. Only the engineer settles which it is."""
    given_back = [(one, *worked_as(*one)) for one in right_statements()]
    assert len(given_back) > 130
    monkeypatch.setattr(sp, "misplaced", lambda *_: None)
    for one, made, who, table in given_back:
        if who.reasons and made.state == "proposed":  # with no reason given the plan is the one it was
            assert table == worked_as(*one)[2], (one[0], who.reasons)
        assert made.state != "refused" or who.reasons, one[0]


@pytest.mark.parametrize("message, values, table", ASKED[::4])
def test_a_plan_the_words_do_not_bear_out_goes_to_the_engineer_and_not_back_to_the_model(message, values, table):
    made, who, _ = worked_as(message, values, table)
    assert made.state == "question" and not who.reasons


ALIKE = (["thickness", "modulus", "tension_strength", "compression_strength"], ["F1t", "F1c", "F2t", "F2c", "F6"], ["E2", "G12"], ["tension_strength", "compression_strength"])


def exchanges(values):
    """A plan with two values on each other's place: every pair of the two sides', of one ply's strengths, of its modulus across the fibres and in shear, and of both sides' two strengths."""
    at = {path: value for path, value, *_ in values}
    pairs = [*((f"laminate.{key}", f"patch.{key}") for key in ALIKE[0]), *((f"both.{one}", f"both.{two}") for keys in ALIKE[1:] for one, two in itertools.combinations(keys, 2))]
    for one, two in pairs:
        if one in at and two in at and at[one] != at[two]:
            yield [(two if path == one else one if path == two else path, *rest) for path, *rest in values]


def never_worked_exchanged(message, values):
    """No plan with two values exchanged is worked, at first or after the engineer has said what the right one's are; how many there were."""
    asked, wrongs = settled(message, values, {}), list(exchanges(values))
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(sp, "scarf_report", lambda *_: None)  # what an exchanged plan would carry is not worked out: 500 of them take minutes
        for wrong in wrongs:
            found = checked(message, wrong, {}, True)
            assert not found.ok and found.asking and found.ask_now, (message, wrong)
            assert not asked or not answered(message, wrong, {}, confirmed(asked)).ok, (message, asked, wrong)
    return len(wrongs)


def test_two_values_exchanged_are_never_worked_in_any_full_statement():
    """No reading is a question: whatever a statement's words, a plan that has two of its values the other way round is asked of. "In tension it takes 2310 MPa along the fibres and 62 MPa
    across them" with 62 and 225 exchanged came out as 1,506 N/mm in silence; 1,001 is right."""
    assert sum(never_worked_exchanged(message, list(map(tuple, values))) for message, values, *_ in CASES["full"]) > 450


TWO = [("laminate.thickness", "2.2", "mm"), ("patch.thickness", "2.7", "mm"), ("laminate.modulus", "54", "GPa"), ("patch.modulus", "68", "GPa"), ("laminate.tension_strength", "590", "MPa"), ("patch.tension_strength", "640", "MPa"), ("scarf.slope", "30", "")]
ONE_PLY = [("both.ply_thickness", "0.14", "mm"), ("both.layup", "[45/0/-45/90]2s", ""), *((f"both.{key}", *value) for key, value in {**PLY, "E1": ("150", "GPa")}.items()), ("scarf.slope", "30", "")]
A_PLY = "Flush scarf, slope 30 to 1, [45/0/-45/90]2s each side, ply 0.14 mm, E1 150 GPa, E2 8.7 GPa, G12 4.4 GPa, nu12 0.31. "


@pytest.mark.parametrize("message, read", [
    ("2.2 mm for the skin, for the patch 2.7 mm; 54 GPa for the skin, for the patch 68 GPa; 590 MPa for the skin, for the patch 640 MPa.", True),
    ("\n| | Skin | Patch |\n| Thickness | 2.2 mm | 2.7 mm |\n| Modulus | 54 GPa | 68 GPa |\n| Strength | 590 MPa | 640 MPa |", True),
    ("\n\tSkin\tPatch\nThickness\t2.2 mm\t2.7 mm\nModulus\t54 GPa\t68 GPa\nStrength\t590 MPa\t640 MPa", True),
    ("\nSkin\n2.2 mm\n54 GPa\n590 MPa\nPatch\n2.7 mm\n68 GPa\n640 MPa", True),
    ("\nThickness\n- skin 2.2 mm\n- patch 2.7 mm\nModulus\n- skin 54 GPa\n- patch 68 GPa\nStrength\n- skin 590 MPa\n- patch 640 MPa", True),
    ("Plate 1: 2.2 mm, 54 GPa, 590 MPa. Plate 2: 2.7 mm, 68 GPa, 640 MPa.", True),
    ("Thicknesses 2.2 mm and 2.7 mm, moduli 54 GPa and 68 GPa, strengths 590 MPa and 640 MPa.", False),
    ("2.2 mm, 54 GPa, 590 MPa. 2.7 mm, 68 GPa, 640 MPa.", False),
    ("We have 2.2 mm of 54 GPa stuff good for 590 MPa and what we put in is 2.7 mm of 68 GPa stuff good for 640 MPa.", False)])
def test_two_plates_are_read_or_asked_of_however_they_are_written(message, read):
    message = f"Flush scarf, slope 30 to 1. {message}\n{GLUE}"
    assert never_worked_exchanged(message, [*TWO, *SCARF[1:]]) == 3
    assert not read or checked(message, [*TWO, *SCARF[1:]], {}, True).ok


@pytest.mark.parametrize("message, read", [
    ("Xt/Xc = 2160/1310 MPa, Yt/Yc = 57/222 MPa, S = 91 MPa.", True),
    ("Xt/Xc = 2160 MPa/1310 MPa, Yt/Yc = 57 MPa/222 MPa, S = 91 MPa.", True),
    ("In tension it takes 2160 MPa along the fibres and 57 MPa across them, in compression 1310 MPa and 222 MPa, and 91 MPa in shear.", False),
    ("Strengths 2160, 1310, 57, 222 and 91 MPa.", True),
    ("\n| | Tension | Compression |\n| Along the fibres | 2160 MPa | 1310 MPa |\n| Across the fibres | 57 MPa | 222 MPa |\nShear strength 91 MPa.", True),
    ("Longitudinal strengths 2160 MPa / 1310 MPa, transverse strengths 57 MPa / 222 MPa, shear strength 91 MPa.", True),
    ("Strengths 2160/1310 MPa along, 57/222 MPa across and 91 MPa shear.", True),
    ("The first way it is good for 2160 MPa and 1310 MPa, the other way for 57 MPa and 222 MPa, and 91 MPa in shear.", False)])
def test_a_plys_strengths_are_read_or_asked_of_however_they_are_written(message, read):
    message = f"{A_PLY}{message}\n{GLUE}"
    assert never_worked_exchanged(message, [*ONE_PLY, *SCARF[1:]]) == 11
    assert not read or checked(message, [*ONE_PLY, *SCARF[1:]], {}, True).ok


def test_the_engineers_word_on_a_value_is_final():
    """The listed values, as the page sends them for a "yes", settle the right plan and stop the one they contradict."""
    message = f"Flush scarf, slope 30 to 1. 2.2 mm, 54 GPa, 590 MPa. 2.7 mm, 68 GPa, 640 MPa. {GLUE}"
    values = [*TWO, *SCARF[1:]]
    asked = checked(message, values, {}, True).asking
    assert asked == "Is this right: 2.2 mm (laminate thickness), 54 GPa (laminate modulus), 590 MPa (laminate strength in tension), 2.7 mm (patch thickness), 68 GPa (patch modulus) and 640 MPa (patch strength in tension)? If not, please say which is which."
    assert answered(message, values, {}, confirmed(asked)).ok
    for wrong in exchanges(values):
        assert answered(message, wrong, {}, confirmed(asked)).asking.startswith("Is this right: ")


def test_a_strength_no_word_puts_in_compression_is_asked_of():
    """"Strength 410 MPa" planned as the one in compression came out as 4,092 N/mm in silence; 1,271 is right."""
    message = f"Skin and patch, same laminate, thickness 3.1 mm, modulus 48 GPa, strength 410 MPa. Slope 20 to 1. {GLUE}"
    values = [("both.thickness", "3.1", "mm"), ("both.modulus", "48", "GPa"), ("both.compression_strength", "410", "MPa"), *SCARF]
    assert settled(message, values, {}) == "Is 410 MPa the strength in tension, or the strength in compression?"
    assert answered(message, values, {}, "In tension.").asking
    for words in ("compressive strength 410 MPa", "Fcu 410 MPa", "strength 410 MPa when it is pushed"):
        assert checked(message.replace("strength 410 MPa", words, 1), values, {}, True).ok, words


@pytest.mark.parametrize("first", ["The skin is 2.5 mm and 57 GPa; the patch is 3.0 mm and 74 GPa. ", "Skin: 2.5 mm, 57 GPa. Patch: 3.0 mm, 74 GPa. ", "Thicknesses are 2.5 mm for the skin and 3.0 mm for the patch, moduli 57 GPa for the skin and 74 GPa for the patch. ",
                                   "Skin and patch are 2.5 mm and 3.0 mm, 57 GPa and 74 GPa. "])
@pytest.mark.parametrize("last", ["Strengths are 395 MPa and 560 MPa.", "Strengths are 395 MPa and 560 MPa. The skin is the stronger one.", "Their strengths are 395 MPa and 560 MPa, the skin being stronger.", "In reverse order, strengths are 395 MPa and 560 MPa.",
                                  "Strengths are 395 MPa and 560 MPa. I am not sure which is which."])
def test_the_order_the_sides_came_in_before_settles_nothing(first, last):
    """An order taken from the sentences before overruled the sentence's own words: 987 N/mm in silence with the patch at 560 MPa, where 766 is right. Both plans are asked of."""
    message = f"Flush scarf, 20 to 1. {first}{last} {GLUE}"
    for skin, patch in (("560", "395"), ("395", "560")):
        found = checked(message, [("laminate.thickness", "2.5", "mm"), ("laminate.modulus", "57", "GPa"), ("laminate.tension_strength", skin, "MPa"),
                                  ("patch.thickness", "3.0", "mm"), ("patch.modulus", "74", "GPa"), ("patch.tension_strength", patch, "MPa"), *SCARF], {}, True)
        assert not found.ok and found.ask_now and "395 MPa" in found.asking, (message, skin)


REMARKS = ["minimum", "on average", "at room temperature", "or so", "(measured)", "according to the supplier", "hot and wet"]


@pytest.mark.parametrize("form", ["{a} {j} for the skin and {b} {j} for the patch", "{a} {j} in the skin, {b} {j} in the patch", "{a} {j} (skin), {b} {j} (patch)", "{a} {j} for the skin; {b} {j} for the patch",
                                  "{a} for the skin and {b} {j} for the patch", "{a} {j} for the skin and {b} for the patch"])
def test_words_between_a_value_and_its_side_do_not_shift_it_to_the_next_value(monkeypatch, form):
    """Of "590 MPa minimum for the skin and 640 MPa minimum for the patch" the second was read as the skin's, and the plan with the two exchanged was worked in silence.
    The right plan may be asked of too: no rule gives a number the name after it where every number has one, as such a name can open the next clause (amendment 8)."""
    monkeypatch.setattr(sp, "scarf_report", lambda *_: None)
    for remark in REMARKS:
        message = f"Flush scarf, slope 30 to 1. Strength {form.format(a='590 MPa', b='640 MPa', j=remark)}. The skin is 2.2 mm and 54 GPa. The patch is 2.7 mm and 68 GPa. {GLUE}"
        assert never_worked_exchanged(message, [*TWO, *SCARF[1:]]) == 3


NOT_ITS_OWNER = ["The strength is {a}; the patch, being new cloth, has {b}, not the same as the skin.", "The strength is {a}. The patch, by contrast, has {b}, unlike the skin.", "The strength is {a}, but the patch, as we measured it, has {b}, which differs from the skin."]


@pytest.mark.parametrize("words", NOT_ITS_OWNER)
def test_the_side_that_opens_the_next_values_clause_does_not_own_the_value_before_it(words):
    """Exchanged, such a statement read 987 N/mm in silence where 766 is right (VR-993)."""
    message = f"Flush scarf, slope 30 to 1. The skin is 2.2 mm and 54 GPa. The patch is 2.7 mm and 68 GPa. {words.format(a='590 MPa', b='640 MPa')} {GLUE}"
    assert never_worked_exchanged(message, [*TWO, *SCARF[1:]]) == 3


@pytest.mark.parametrize("form", ["{a} {j} in tension and {b} {j} in compression", "{a} {j} (tension), {b} {j} (compression)", "{a} {j} for tension; {b} {j} for compression", "tension {a} {j}, compression {b} {j}"])
def test_words_between_a_value_and_its_way_do_not_shift_it_either(monkeypatch, form):
    monkeypatch.setattr(sp, "scarf_report", lambda *_: None)
    for remark in REMARKS:
        message = f"{A_PLY}Along the fibres {form.format(a='2160 MPa', b='1310 MPa', j=remark)}. Yt 57 MPa, Yc 222 MPa, S 91 MPa. {GLUE}"
        assert never_worked_exchanged(message, [*ONE_PLY, *SCARF[1:]]) == 11


@pytest.mark.parametrize("said_of", ["13e-6 per °F for the skin and 4.9e-6 per °F for the patch", "13e-6 /°F (skin), 4.9e-6 /°F (patch)", "13e-6 per deg F in the skin, 4.9e-6 per deg F in the patch"])
def test_per_degree_is_part_of_an_expansion_and_no_word_after_it(said_of):
    message = f"Flush scarf, slope 30 to 1. The skin is 2.2 mm, 54 GPa and 590 MPa. The patch is 2.7 mm, 68 GPa and 640 MPa. {GLUE} Cured at 250 °F, used at 70 °F, expansions {said_of}."
    values = [*TWO, *SCARF[1:], ("temperature.cure", "250", "°F"), ("temperature.service", "70", "°F")]
    assert checked(message, [*values, ("laminate.thermal_expansion", "13e-6", "per °F"), ("patch.thermal_expansion", "4.9e-6", "per °F")], {}, True).ok
    assert checked(message, [*values, ("patch.thermal_expansion", "13e-6", "per °F"), ("laminate.thermal_expansion", "4.9e-6", "per °F")], {}, True).asking
