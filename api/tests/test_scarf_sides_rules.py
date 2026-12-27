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
    found = checked(line_by_line(FULL[n], bullet, layout), FULL[n], {}, True)
    assert found.ok, found.asking or found.reasons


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
@pytest.mark.parametrize("width", [28, 60])
def test_a_message_broken_for_width_reads_as_it_did_on_one_line(kind, width):
    for message, values, *_ in CASES[kind][width == 60::4]:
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
    assert planned(paths).ok, planned(paths).asking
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
