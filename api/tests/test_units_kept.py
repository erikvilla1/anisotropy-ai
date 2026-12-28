"""A number a plan takes from the message keeps the message's unit (units_kept.py): read by what a unit measures, never from a list of whole units."""

from decimal import Decimal

import pytest

from anisotropy_api.units_kept import asked_as, places, read_unit, unit_question, unit_reason


def why(value, unit, sentence, **more):
    return unit_reason(Decimal(value), unit, sentence, **more)


@pytest.mark.parametrize(("one", "other"), [
    ("N/mm2", "MPa"), ("N/mm²", "N per square mm"), ("lbf/in^2", "psi"), ("kip/in2", "ksi"), ("kN/mm", "MN/m"), ("N/mm", "kN/m"), ("kN.cm^-1", "kN per cm"),
    ("kN·cm⁻¹", "kN a cm"), ("pli", "lbf/in"), ("plf", "lb per foot"), ("klf", "kip/ft"), ("klbf/ft", "kips per linear foot"), ("µm", "microns"),
    ("thou", "mil"), ('"', "inches"), ("'", "feet"), ("yd", "yards"), ("kPa", "kilopascals"), ("mpa", "MPa"), ("KN", "kilonewtons"), ("pounds-force", "lbf"),
    ("kg-force", "kgf"), ("lb/sq in", "psi"), ("pounds per square inch", "psi"), ("kJ/m2", "N/mm"), ("ft-lb", "foot pounds"), ("N m", "Nm"), ("N/mm of width", "N/mm"),
    ("lb/in.", "lb/in"), ("μm", "um"),
])
def test_one_unit_written_two_ways_is_one_unit(one, other):
    a, b = read_unit(one), read_unit(other)
    assert a and b and a.same(b), (a, b)


@pytest.mark.parametrize(("one", "other"), [
    ("MN", "mN"), ("mPa", "MPa"), ("mN/m", "MN/m"), ("kgf", "kg"), ("t", "tonnes"), ("ton", "tonne"), ("k", "kN"), ("kN", "kN/cm"), ("Nm", "nm"), ("ksi", "psi"),
    ("bar", "MPa"), ("ft", "in"), ("mil", "mm"), ("lb/ft", "lb/in"), ("daN/mm", "N/mm"), ("dyn/cm", "N/cm"), ("kN/foo", "kN"), ("mn", "MN"),
])
def test_units_that_differ_are_not_one(one, other):
    a, b = read_unit(one), read_unit(other)
    assert a and b and not a.same(b), (a, b)


def test_sizes_by_definition():
    def size(unit, base):
        a, b = read_unit(unit), read_unit(base)
        assert a.dims == b.dims
        return a.size / b.size
    for unit, base, by in [("daN/mm", "N/mm", 10), ("kgf/mm", "N/mm", 9.80665), ("dyn/cm", "N/m", 1e-3), ("bar", "MPa", 0.1), ("ft", "mm", 304.8), ("yd", "mm", 914.4),
                           ("thou", "mm", 0.0254), ("klbf/ft", "lb/in", 1000 / 12), ("atm", "kPa", 101.325), ("kPa", "MPa", 1e-3), ("lb/ft", "N/m", 14.593902937206)]:
        assert size(unit, base) == pytest.approx(by, rel=1e-9), unit


# as the message writes it, the number, and what a plan may cut it to
CASES = [
    ("2 kN/cm", "2", ["kN"], "N"), ("3 kN.cm^-1", "3", ["kN"], "N"), ("0.3 MN/m", "0.3", ["N/m", "MN"], "N"), ("30 kgf/mm", "30", ["kgf", "N/mm"], "N"),
    ("5 daN/mm", "5", ["N/mm"], "N"), ("120 N per metre", "120", ["N", "N/mm"], "N"), ("2 kN a cm", "2", ["kN"], "N"), ("4 klbf/ft", "4", ["klbf", "lb/in"], "N"),
    ("700 plf", "700", ["lb/in"], "N"), ("900 dyn/cm", "900", ["N/mm"], "N"), ("3 t", "3", ["kN"], "force"), ("20 tonnes", "20", ["kN"], "force"), ("2 klbs", "2", ["lb"], "force"),
    ("30k", "30", ["N"], "force"), ("20 kN", "20", ["N/mm"], "N"), ("800 kgf", "800", ["kg", "N"], "force"), ("3 million psi", "3", ["psi"], "modulus"),
    ("1.5 ft", "1.5", ["mm", "in"], "length"), ("2'", "2", ["mm"], "length"), ('20"', "20", ["mm"], "length"), ("3/8 in", "3", ["in"], "length"), ("3/8 in", "8", ["in"], "length"),
    ("500 thou", "500", ["mm"], "length"), ("0.13 millimetres", "0.13", ["m"], "length"), ("1 yd", "1", ["mm"], "length"), ("250 µm", "250", ["m"], "length"),
    ("10 mil", "10", ["mm"], "length"), ("2-mm", "2", ["m"], "length"), ("2 feet 6 in", "2", ["feet"], "length"), ("2 feet 6 in", "6", ["feet"], "length"), ("two mm", "2", [], "count"),
    ("450 mPa", "450", ["MPa"], "stress"), ("65 kip/in2", "65", ["kip"], "stress"), ("4.5 t/cm2", "4.5", ["MPa", "t"], "stress"), ("0.45 kN/mm2", "0.45", ["kN"], "stress"),
    ("7000 bar", "7000", ["MPa"], "modulus"), ("700000 kPa", "700000", ["MPa"], "modulus"),
]


@pytest.mark.parametrize(("written", "number", "cuts", "takes"), CASES)
def test_a_unit_dropped_or_changed_is_refused(written, number, cuts, takes):
    sentence = f"Take {written} for it and tell me what happens."
    words = {"two": 2} if takes == "count" else None
    for unit in [None, *cuts]:
        for kind in {takes, None} if words is None else {takes}:
            reason = why(number, unit, sentence, takes=kind, words=words)
            assert reason and written.split()[-1].strip("\"'") in reason, (unit, kind, reason)
            assert unit_question([f"applied.load: {reason}"]).endswith("?")


@pytest.mark.parametrize(("written", "number", "unit"), [
    ("2 kN/cm", "2", "kN/cm"), ("2 kN per cm of width", "2", "kN/cm"), ("0.3 MN/m", "0.3", "kN/mm"), ("30 kgf/mm", "30", "kgf/mm"), ("20\"", "20", "in"), ("1,200 N", "1200", "N"),
    ("350 bar", "350", "bar"), ("35 N/mm²", "35", "MPa"), ("20 kN/bolt", "20", "kN"), ("20 kN per bolt", "20", "kN"), ("8 mm (0.315 in)", "8", "mm"), ("8 mm (0.315 in)", "0.315", "in"),
    ("2'", "2", "ft"), ("2 in.", "2", "in"), ("-40 kN", "40", "kN"), ("5000 pounds", "5000", "lb"), ("0.13mm", "0.13", "mm"),
])
def test_a_unit_kept_is_taken(written, number, unit):
    assert why(number, unit, f"Take {written}, please.") is None


@pytest.mark.parametrize("sentence", ["Set the load to 450 and run it", "2 in the middle", "450 in tension", "a load of 450 in the fibre direction", "2 each side", "450 a bolt", "450 static", "450 max", "450 and 2 specimens", "2 more",
                                      "He said 'set it to 2' and '450'", 'type "2" or "450"', "450/2", "at 450 in-plane", "2 at 450"])
def test_a_message_with_no_unit_is_as_before(sentence):
    for number in ("2", "450"):
        for kind in (None, "N", "length", "stress"):
            assert why(number, None, sentence, takes=kind) is None


@pytest.mark.parametrize("sentence, number", [("a load of 6 foo", "6"), ("a load of 6 te", "6"), ("a load of 6 kpF", "6")])
def test_a_word_not_known_here_right_after_a_load_is_asked_about_and_after_a_length_is_as_before(sentence, number):
    assert "with no unit" in (why(number, None, sentence, takes="N") or "") and why(number, None, sentence, takes="length") is None


LIST = "Overlap (mm): 25\nt1 (mm): 2\nGlue thickness (mm): 0.15\nG (MPa): 1100\nShear strength (MPa): 40\nN (N/mm): 250"


@pytest.mark.parametrize("number, unit, wrong", [("25", "mm", "in"), ("2", "mm", "cm"), ("0.15", "mm", "in"), ("1100", "MPa", "psi"), ("40", "MPa", "ksi"), ("250", "N/mm", "lb/in")])
@pytest.mark.parametrize("between", ["\n", "\r\n", "\n\n", "\n- "])
def test_a_line_ends_a_numbers_unit_and_a_heading_gives_it(number, unit, wrong, between):
    said = LIST.replace("\n", between)
    assert why(number, unit, said) is None
    assert why(number, wrong, said) == f"the sentence writes {number} {unit}, and the step gives it in {wrong}"


def test_a_table_gives_the_unit_in_its_cell_its_row_or_its_columns_head():
    for table in ("Glue\tmm\t0.15\nG\tMPa\t1100", "Glue\t0.15\tmm\nG\t1100\tMPa", "| Glue | 0.15 | mm |\n| G | 1100 | MPa |", "Glue (mm)\tG (MPa)\n0.15\t1100", "Glue (mm)\t0.15\nG (MPa)\t1100"):
        assert why("0.15", "mm", table) is None and why("1100", "MPa", table) is None, table
        assert why("0.15", "in", table) and why("1100", "psi", table), table


@pytest.mark.parametrize("said", ["t / mm: 0.15\nG / MPa: 1100", "t/mm = 0.15\nG/MPa = 1100", "t / mm\t0.15\nG / MPa\t1100", "1. t (mm): 0.15; 2. G (MPa): 1100", "t (mm): 0.15 G (MPa): 1100",
                                  "Glue / mm: 0.15\nN/mm: 250\nG / MPa: 1100"])
def test_the_head_of_the_next_value_is_no_unit_of_the_number_before(said):
    assert why("0.15", "mm", said, takes="length") is None and why("1100", "MPa", said, takes="modulus") is None
    assert why("0.15", "in", said, takes="length") and why("1100", "psi", said, takes="modulus")


@pytest.mark.parametrize("sentence, number", [("glue 0.15 (G = 1100, strength 40)", "0.15"), ("plate (t = 9), strap (t = 5)", "9"), ("9 - d = 11", "9"), ("width = 21\nt = 2.2", "21"), ("0.15\nt2 3", "0.15"),
                                              ("Plate 2 (mm) = 3", "2"), ("0.15 G = 1100", "0.15")])
def test_a_letter_with_a_value_of_its_own_is_a_name(sentence, number):
    assert [place.unit for place in places(Decimal(number), sentence)] == [None]


def test_a_load_said_twice_and_a_unit_on_the_next_line_stay():
    assert why("100", "N", "100 N = 22.5 lbf") is None and why("100", None, "100 N = 22.5 lbf", takes="force")
    assert why("2", None, "a load of 2\nkN/cm in tension", takes="N") and why("2", "kN/cm", "a load of 2 kN\nper cm") is None
    assert why("6", None, "a glue line of 6, cm", takes="length") and why("30", None, "a width of 30, in the middle", takes="length") is None


@pytest.mark.parametrize("written, number, cut", [("6 hundredths of an inch", "6", "inch"), ("6 tenths of a mm", "6", "mm"), ("1 1/2 in", "1", "in"), ("1½ in", "1", "in"), ("6½ kN/cm", "6", "kN/cm"), ("6×10³ psi", "6", "psi"), ("1-1/4 in", "1", "in"), ("1 1/4 in. The plate", "1", "in"),
                                                  ("6 and a half kN/cm", "6", "kN/cm"), ("6 metric tonnes per cm", "6", None), ("6 te/m", "6", None), ("6 #/in", "6", None), ("6 giga pascals", "6", "pascals"),
                                                  ("6 TPa", "6", None), ("6 Mpsi", "6", None), ("6 kilobar", "6", None), ("6 centi-metres", "6", None), ("6 ins", "6", None)])
def test_a_multiplier_a_fraction_or_a_unit_by_its_form_belongs_to_the_number(written, number, cut):
    takes = "N" if "/" in written and "/2 in" not in written and "/4 in" not in written or "per" in written else "stress" if written.endswith(("Pa", "psi", "bar", "pascals")) else "length"
    assert why(number, cut, f"Take {written}, please.", takes=takes) and why(number, None, f"Take {written}, please.", takes=takes)


def test_a_number_in_a_list_or_a_size_has_the_unit_after_the_last():
    assert "0.3 MN/m" in why("0.3", None, "loads of 0.3 and 0.4 MN/m")
    assert "0.3 MN/m" in why("0.3", "N/m", "loads of 0.3, 0.35 or 0.4 MN/m")
    assert why("0.3", "kN/mm", "loads of 0.3 and 0.4 MN/m") is None
    assert "25 cm" in why("25", None, "a plate of 25 x 300 cm")
    assert why("9", None, "from 9 to 23 mm", takes="length") is None and "0.1 in" in why("0.1", None, "plates of 0.1 and 0.2 in", takes="length")
    assert why("25", "mm", "a plate of 25 x 300 x 4 mm") is None
    assert why("10", "mm", "from 10 to 20 mm") is None
    assert "10 ft" in why("10", "mm", "between 10-20 ft")
    assert why("5", None, "a load of 5, 30 mm wide", takes="N") is None and why("0.3", None, "moduli 70 GPa and 0.3, 25 mm wide", takes="modulus") is None
    assert why("45", None, "plies at 0, 45 and 90, 0.13 mm thick") is None


def test_what_a_heading_says_counts():
    assert "kN/cm" in why("2", None, "load (kN/cm): 2", takes="N")
    assert "kN/cm" in why("2", "kN", "the load in kN/cm is 2", takes="N")
    assert why("2", "kN/cm", "load (kN/cm): 2", takes="N") is None
    assert "GPa" in why("161", None, "E11 (GPa) | 161 | E22 (GPa) | 11", takes="modulus")
    assert why("120", "N/mm", "in N/mm: 120 and 150") is None
    assert why("150", "N/mm", "in N/mm: 120 and 150") is None
    assert why("20", "mm", "all lengths in mm. Overlap 20, width 25, bolt 2 in") is None


def test_a_count_a_name_and_a_factor_are_no_place_of_a_load():
    assert "2 kN/cm" in why("2", None, "2 rows of bolts at 2 kN/cm", takes="N")
    assert "2 kN/cm" in why("2", "kN", "on step 2 put 2 kN/cm")
    assert "3 kN/cm" in why("3", None, "3 kN/cm with a factor of 3", takes="N")
    assert "3 kN/cm" in why("3", None, "3 kN/cm on the 3 specimens", takes="N")
    assert why("3", None, "3 kN/cm on the 3 specimens") is None  # what the value is was not said: today's checks


def test_the_steps_own_words_say_which_place_and_the_unit_is_read_past_them():
    sentence = "clamp 2 in the jaws, then pull it with 2 kN/cm"
    assert "2 kN/cm" in why("2", "kN", sentence, quote="pull it with 2 kN")
    assert "2 kN/cm" in why("2", None, sentence, quote="pull it with 2")
    assert why("2", None, sentence, quote="clamp 2 in the jaws") is None


def test_a_count_takes_no_unit():
    words = {"two": 2, "an": 1}
    assert "2 mm" in why("2", None, "add 2 mm of 0-degree plies", takes="count", words=words)
    assert "2 mm" in why("2", None, "add 2 mm of 0-degree plies to 2 spars", takes="count", words=words)
    assert "two mm" in why("2", None, "add two mm of plies", takes="count", words=words)
    assert "an inch" in why("1", None, "add an inch of plies", takes="count", words=words)
    for sentence in ("add 2 0-degree plies out to 2 m", "add two plies out to 2 m", "add 2 plies", "add 2 x 0.13 mm plies", "add 2 more", "add 2 plies to the first 2 m of the span"):
        assert why("2", None, sentence, takes="count", words=words) is None, sentence


def test_a_share_an_angle_or_a_temperature_is_left_to_its_own_check_and_is_never_a_length():
    for written in ("30%", "30 percent", "30 deg", "30°", "30 °C", "30 F", "30 diameters", "30D"):
        assert why("30", None, f"take {written}") is None, written
        assert why("30", "mm", f"take {written} and 5 mm"), written


@pytest.mark.parametrize(("written", "number", "takes"), [("45 t/cm2", "45", "modulus"), ("45 million psi", "45", "modulus"), ("45 t", "45", "force"), ("45 kg", "45", "force"),
                                                           ("45k", "45", "force"), ("45 kN/foo", "45", "N")])
def test_the_number_standing_bare_elsewhere_hides_no_unit(written, number, takes):
    sentence = f"a [45/0/-45/90]2s laminate; take {written} for it"
    for unit in (None, {"modulus": "MPa", "force": "kN", "N": "N/mm"}[takes]):
        assert written in why(number, unit, sentence, takes=takes), unit
    assert why("45", None, "a [45/0/-45/90]2s laminate 45 ft long", takes="modulus") is None


def test_a_length_in_inches_each_is_in_inches():
    for sentence in ("make the steps 2 in each", "make the steps 2 in each and run it", "2 in each, please", "the sides are 2 in both, then run it"):
        assert "2 in" in why("2", "mm", sentence, takes="length"), sentence
    assert why("450", None, "450 in each direction") is None and why("450", None, "450 in both directions") is None


def test_a_force_beside_a_place_is_no_load_per_width():
    assert why("2", "kN", "put 2 kN a metre from the end") is None
    assert why("2", "kN/m", "put 2 kN a metre on it") is None


def test_a_force_over_a_stated_width_is_its_force_only_where_the_width_is_kept():
    assert "30 kN per 100 mm" in why("30", "kN", "it carries 30 kN per 100 mm", takes="N")
    assert why("30", "kN", "it carries 30 kN per 100 mm", takes="N", strips=True) is None
    assert why("30", "N", "it carries 30 kN per 100 mm", takes="N", strips=True)


def test_an_in_that_is_no_inch():
    assert why("5", "kN", "5 kN each in the first row") is None and why("5", "kN", "5 kN an inch")
    assert why("5", "in", "5 in-lb") and why("5", None, "5 in-plane") is None


@pytest.mark.parametrize("after", ["opposite directions", "tension", "the first row", "2 rows", "pure shear", "x", "turn", "directions along the plate", "both load cases", "line with the holes",
                                   "a fixture", "steps", "equal and opposite directions", "whatever way you like"])
def test_each_in_goes_on_to_what_the_load_is_in_and_is_no_inch(after):
    for each in ("each", "on each", "for each"):
        sentence = f"pull the two straps with 2 kN {each} in {after}, then run it"
        assert why("2", "kN", sentence, takes="force") is None, sentence
        assert "2 kN" in why("2", None, sentence, takes="force"), sentence
        assert why("2", "kN/in", sentence, takes="force"), sentence


@pytest.mark.parametrize("written", ["2 kN each in", "2 kN each in.", "2 kN each in of width", "2 kN each in, in tension", "2 kN each in along the edge", "2 kN for each in of overlap", "2 kN every in",
                                     "2 kN an in", "2 kN per each in", "2 kN each inch in tension", "2 kN/in tension", "2 kN per in in tension", "2 kN/in in opposite directions", "2 kN per in total",
                                     "2 kN each in width"])
def test_an_inch_a_load_is_given_for_stays(written):
    assert why("2", "kN/in", f"pull it with {written}", takes="N") is None
    assert "2 kN" in why("2", "kN", f"pull it with {written}", takes="N")


@pytest.mark.parametrize("after", ["opposite directions", "both in-plane directions", "the warp direction", "fibre direction", "pure tension", "axial compression", "equal parts", "x-y plane", "+x"])
def test_a_bare_number_in_a_direction_is_no_length(after):
    assert why("450", None, f"set the load to 450 in {after}", takes="force") is None


@pytest.mark.parametrize("after", ["overlap", "lap shear specimen", "wide", "wide in the x direction", "bolts", "long axis", "from the edge in the x direction", "single lap", "thick plate", ""])
def test_an_inch_before_what_it_measures_stays(after):
    assert "2 in" in why("2", None, f"take 2 in {after}", takes="length")


def test_an_unknown_unit_a_nought_and_a_number_not_written_say_nothing():
    assert why("5", "furlongs", "5 furlongs") is None
    assert why("0", None, "0 kN") is None
    assert why("7", None, "8 kN") is None
    assert [place.unit for place in places(Decimal(8), "8 and 8 kN")][0] is not None  # a list


def test_the_question_names_the_value_and_is_asked_only_where_the_unit_is_all_that_is_wrong():
    reason = why("2", "kN", "a load of 2 kN/cm")
    assert unit_question([reason]) == "Your message writes “2 kN/cm”, and its unit was not kept in the plan. What is the value in N/mm or in lb/in?"
    assert unit_question([asked_as(why("2", None, "2 mm of plies", takes="count"), "How many plies is that?")]) == "Your message writes “2 mm”. How many plies is that?"
    assert unit_question([f"step 1: {reason}", "step 2: " + why("10", None, "10 mil")]).startswith("Your message writes “2 kN/cm” and “10 mil”, and these units")
    assert unit_question([reason, "it names no part"]) is None and unit_question([]) is None


_VALUES = [("Glue thickness", "0.15", "mm", "in", "length"), ("Glue modulus", "1100", "MPa", "ksi", "modulus"), ("Line load", "340", "N/mm", "lb/in", "N"), ("t2", "3.2", "mm", "cm", "length"),
           ("E1", "70000", "MPa", "GPa", "modulus"), ("Shear strength", "57", "MPa", "psi", "strength")]
_LINES = ["{n} ({u}): {v}", "{n} ({u}) = {v}", "{n} [{u}] {v}", "{n}({u})={v}", "{n} (in {u}): {v}", "{n}, {u}: {v}", "{n}, in {u}: {v}", "{n} / {u}: {v}", "{n}/{u} = {v}", "{n} / {u} {v}", "{n} / ({u}): {v}",
          "{n} / {u} - {v}", "{n} / {u}\t{v}", "{n} ({u})\t{v}", "{n} in {u}: {v}", "{n} in {u} is {v}", "{n} {u}: {v}", "{n} {u} = {v}", "{n} ({u}) -> {v}", "{n} ({u}) ... {v}", "{n}: {v} {u}", "{n} = {v}{u}", "{n}: {v} ({u})",
          "{n}: {v}, {u}", "{n}: {v} in {u}", "{v} {u} {n}", "{n}\t{v}\t{u}", "{n}\t{u}\t{v}", "| {n} | {u} | {v} |", "| {n} | {v} | {u} |", "| {n} / {u} | {v} |", "| {n}, {u} | {v} |", "{n},{u},{v}", "{n};{v};{u}", "{n} ({u})\n{v}",
          "{n} / {u}\n{v}", "{n}\n{v} {u}", "{n}\n{v}\n{u}", "**{n} ({u}):** {v}", "**{n} / {u}:** {v}", "({u}) {n}: {v}", "{n}: {v}  # {u}", "{n} {{{u}}}: {v}"]
_TABLES = ["{n} ({u})", "{n} [{u}]", "{n} / {u}", "{n} in {u}", "{n} {u}"]


def _kept(said, values):
    for name, value, unit, other, takes in values:
        assert why(value, unit, said, takes=takes) is None, (name, said)
        assert why(value, other, said, takes=takes), (name, said)


@pytest.mark.parametrize("lead", ["", "- ", "{i}. ", "{i}) "])
@pytest.mark.parametrize("line", _LINES)
def test_a_list_of_values_gives_each_its_own_unit_however_it_is_written(line, lead):
    for values in (_VALUES, _VALUES[::-1], [(name, value, other, unit, takes) for name, value, unit, other, takes in _VALUES]):
        for between in ("\n", "\r\n\n", ";\n", "; ") if "," not in line and ";" not in line and "\n" not in line else ("\n", "\n\n"):
            _kept("Two plates are bonded.\n" + between.join(lead.format(i=i) + line.format(n=n, u=u, v=v) for i, (n, v, u, _, _) in enumerate(values, 1)) + "\nWhat is the peak shear stress?", values)


@pytest.mark.parametrize("mark", [" | ", "\t", ",", ";"])
@pytest.mark.parametrize("head", _TABLES)
def test_a_table_gives_each_value_the_unit_of_its_own_column(head, mark):
    for first in ([], ["Case"]):
        for values in (_VALUES, [(name, value, other, unit, takes) for name, value, unit, other, takes in _VALUES]):
            numbers, label = [v for _, v, *_ in values], ["A"] * len(first)
            _kept("\n".join(mark.join(row) for row in (first + [head.format(n=n, u=u) for n, _, u, _, _ in values], label + numbers)), values)
            _kept("\n".join(mark.join(row) for row in (first + [n for n, *_ in values], [""] * len(first) + [u for _, _, u, _, _ in values], label + numbers)), values)


@pytest.mark.parametrize("said", ["2 te/m: 3 bolts", "2 kN/cm on the joint: 5 bolts", "2 kN/cm = 11.4 kip/in", "25 m glue (mm): 5", "2 kN/cm - 3 kN/cm", "6 times 100 N/mm"])
def test_what_follows_a_number_with_a_unit_of_its_own_is_no_head(said):
    assert why(said.split()[0], None, said, takes="N" if "/" in said else "length"), said


@pytest.mark.parametrize("said", ["2 kN /\ncm", "2 kN per\ncm", "2 kN\n/cm", "**2** kN/cm", "$2\\,$kN/cm", "2 kN for each cm in compression", "2 kN for each in in compression", "2 kN each in to the left edge"])
def test_a_width_across_a_line_or_before_another_word_stays_with_the_load(said):
    assert why("2", "kN", f"pull the edge with {said}", takes="N"), said
    assert why("2", "kN/cm" if "cm" in said else "kN/in", f"pull the edge with {said}", takes="N") is None, said


@pytest.mark.parametrize("after", [", {n} = 2 mm", " ({n} = 2 mm)", ". {n} = 2 mm", "; {n} = 2 mm", ", {n}: 2 mm", " and {n} = 2 mm"])
@pytest.mark.parametrize("name", ["t", "T", "G", "K", "k", "m", "M", "g", "n", "N", "w", "t1"])
def test_a_force_before_the_letter_of_the_next_value_keeps_its_own_unit(name, after):
    for unit, other in (("N", "kN"), ("kN", "N"), ("lbf", "N")):
        said = f"P = 4500 {unit}" + after.format(n=name)
        assert why("4500", unit, said, takes="force") is None, said
        assert why("4500", other, said, takes="force"), said


@pytest.mark.parametrize("said, number, unit, other, takes", [
    ('the bondline is 0.008". N = 2500 lb/in', "0.008", "in", "mm", "length"), ("The joint carries 4.5 kN - in tension", "4.5", "kN", "N", "force"), ("The joint carries 4.5 kN – in tension", "4.5", "kN", "N", "force"),
    ("t = 6 mm - N = 250 N/mm", "6", "mm", "in", "length")])
def test_a_stop_or_a_dash_with_a_space_at_it_joins_no_two_units(said, number, unit, other, takes):
    assert why(number, unit, said, takes=takes) is None and why(number, other, said, takes=takes)


@pytest.mark.parametrize("sentence", ["The middle plate is 5 mm / D 2.", "The middle plate is 5 mm/D2.", "5 mm / D-2 plate", "t = 5 mm / S355", "5 mm / Q 235", "5 mm / AL 7075"])
def test_a_materials_code_after_a_thickness_is_no_part_of_its_unit(sentence):
    assert why("5", "mm", sentence, takes="length") is None
    assert why("5", "in", sentence, takes="length") and why("5", None, sentence, takes="length")


def test_a_length_over_a_diameter_is_still_no_length():
    assert why("5", "mm", "a pitch of 5 mm / D", takes="length") and why("5", "mm", "5 mm / m 2", takes="length")


@pytest.mark.parametrize("said, number, unit, other, takes", [("The middle plate is 8 mm / steel.", "8", "mm", "in", "length"), ("8 mm/steel", "8", "mm", "in", "length"),
    ("t = 8 mm / titanium", "8", "mm", "in", "length"), ("8 mm / Al", "8", "mm", "in", "length"), ("E = 70 GPa / aluminium", "70", "GPa", "MPa", "modulus")])
def test_a_material_in_words_after_a_slash_is_no_part_of_a_lengths_or_a_moduluss_unit(said, number, unit, other, takes):
    assert why(number, unit, said, takes=takes) is None
    assert why(number, other, said, takes=takes) and why(number, None, said, takes=takes)


@pytest.mark.parametrize("said, number, unit, takes", [("5 kN/foo", "5", "kN", "N"), ("900 MPa/mm", "900", "MPa", "stress")])
def test_a_load_over_an_unknown_word_and_a_stress_over_a_length_are_still_asked_about(said, number, unit, takes):
    assert why(number, unit, said, takes=takes)
