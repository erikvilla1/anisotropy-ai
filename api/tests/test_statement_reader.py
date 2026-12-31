"""The reading of a plate or laminate problem (ADR-0232): the layup code's grammar, a number and a unit as printed, and what code makes of
the fields a model fills: what stands, what is assumed, what is missing, and what is sent back because the statement does not write it.
A scripted client plays the model; nothing here calls one."""

from __future__ import annotations

from decimal import Decimal

import pytest
from schema_limits import assert_within_limits
from statement_readings import COPIED, FULL, ask, copied, full, layup, load, material, place, ply, reading, size, support

from anisotropy_api import reading_setup, specialists, statement_reader
from anisotropy_api.layup_code import NotACode, expanded, same_code
from anisotropy_api.statement_reader import FIELDS, judge
from anisotropy_api.statement_words import number, says, unit, writes


def codes(field: dict) -> set[str]:
    return {f["code"] for f in field["flags"]}


# ---- the layup code


@pytest.mark.parametrize(("code", "count", "first"), [
    ("[0_4/90_4]_s", 16, [0, 0, 0, 0, 90]), ("[(90_2/0)_2]_s", 12, [90, 90, 0, 90, 90, 0]), ("[0/90]_5s", 20, [0, 90, 0]),
    ("[45/90/-45/0]3S", 24, [45, 90, -45, 0, 45]), ("[010]s", 20, [0] * 10 + [0]), ("[9012]s", 24, [90] * 12), ("[02/±30]s", 8, [0, 0, 30, -30, -30]),
    ("(0/ -45/45/90/90/45/-45/0)", 8, [0, -45, 45]), ("[0,+45]T", 2, [0, 45]), ("[0₂/±30]s", 8, [0, 0, 30, -30]), ("[+/-45]2s", 8, [45, -45, 45, -45, -45]),
    ("[∓45/0]", 3, [-45, 45, 0]), ("[22.5/-22.5]s", 4, [22.5, -22.5]), ("[0 90 0]", 3, [0, 90, 0]), ("(0/90)_2/45", 5, [0, 90, 0, 90, 45]),
])
def test_a_layup_code_is_expanded_by_its_structure(code, count, first):
    stack = expanded(code)
    assert len(stack.plies) == count and list(stack.plies[: len(first)]) == first


def test_a_mark_that_is_no_ply_is_kept_apart_and_what_is_no_code_says_why():
    stack = expanded("[(0_2/90_2)_2/T/0_2]")
    assert stack.marks == (("T", 8),) and len(stack.plies) == 10
    for text, why in (("[0/90", "not closed"), ("quasi-isotropic", "lists no ply|not read"), ("[45_n/90_n]_s", "a letter"), ("[0/120]s", "no angle"), ("[0/T/90]_s", "mirrored")):
        with pytest.raises(NotACode, match=why):
            expanded(text)


def test_marking_the_counts_is_the_only_change_a_code_may_have():
    assert same_code("[02/±30]s", "[0_2/±30]_s") and same_code("[45,-45]", "[45/-45]")
    assert not same_code("[0/90]s", "[0/90]_2s") and not same_code("[+45/0]s", "[±45/0]_s")


# ---- numbers and units as printed


@pytest.mark.parametrize(("text", "value"), [("18.5 x 10^6", "18500000"), ("2.77E+07", "27700000"), ("3/16", "0.1875"), ("1-1/2", "1.5"), ("1,200", "1200"),
                                            ("21,47", "21.47"), ("0,125", "0.125"), ("four", "4"), ("-0.5x10^-6", "-0.0000005"), ("− 4", "-4"), (".5", "0.5")])
def test_a_number_is_read_as_printed(text, value):
    assert number(text) == Decimal(value)


def test_a_number_and_a_quote_are_found_however_their_marks_were_copied():
    assert writes(COPIED, "18.5 x 10^6") and writes(COPIED, "0.005") and not writes(COPIED, "0.05") and not writes(COPIED, "18")
    assert says("a load N_xx of 5", "N xx of 5") and not says("a load of 5", "a load of 6")
    assert writes("eight plies", "8") and not writes("80 plies", "8")


@pytest.mark.parametrize(("text", "measures", "si"), [
    ("in-lbf/in", "moment_per_length", 4.448221615), ("N·m/m", "moment_per_length", 1), ("lb/in", "force_per_length", 175.126835), ("kips/in", "force_per_length", 175126.835),
    ("lb/in^2", "pressure", 6894.757), ("N/mm²", "pressure", 1e6), ("Msi", "pressure", 6.894757e9), ("in.", "length", 0.0254), ("μm", "length", 1e-6), ("mil", "length", 2.54e-5),
    ("ft-lbs", "moment", 1.355818), ("°F", "temperature", 5 / 9), ("mPa", "pressure", 1e-3)])
def test_a_unit_is_read_by_its_parts(text, measures, si):
    found = unit(text)
    assert found is not None and found.measures == measures and float(found.si) == pytest.approx(si, rel=1e-5)


def test_what_is_no_unit_is_none():
    assert unit("plies") is None and unit("") is None


def test_a_share_is_a_unit_and_not_a_length():
    assert (unit("%").measures, float(unit("%").si)) == ("share", 0.01) and float(unit("με").si) == 1e-6


@pytest.mark.parametrize("printed", ["0.34107", "3.1012", "-0.7103", "1105", "210.35", "0.0105"])
def test_a_one_and_a_zero_inside_a_number_are_no_power_of_ten(printed):
    assert number(printed) == Decimal(printed)
    assert number("7.1 x 105") == 710000 == number("7.1 10^5"), "a power whose mark is lost keeps the sign of its product"
    assert number("2 x 1000") is None


@pytest.mark.parametrize(("code", "plies", "of"), [
    ("[45_g/0_c]_s", "45/0/0/45", "g/c/c/g"), ("[0C_2/45G]", "0/0/45", "C/C/G"), ("[(0/90)_c/45_g]", "0/90/45", "c/c/g"),
    ("[0_{AS4}/90]_2", "0/90/0/90", "AS4//AS4/"), ("[0_2^c/90^g]", "0/0/90", "c/c/g")])
def test_a_letter_beside_an_angle_names_the_plys_material(code, plies, of):
    stack = expanded(code)
    assert ("/".join(f"{a:g}" for a in stack.plies), "/".join(stack.of)) == (plies, of)


def test_a_letter_that_may_be_a_count_is_not_settled():
    for code in ("[0_n/90_n]_s", "[0/90_S2]"):  # a family of laminates; two plies of S, or S2 glass
        with pytest.raises(NotACode):
            expanded(code)
    assert not expanded("[0_c/90_g/0_g]").symmetric


# ---- a reading judged


def test_a_statement_that_says_everything_is_read_with_nothing_to_look_at():
    shown, reasons = judge(full(), FULL)
    assert reasons == [] and shown["open"] == []
    assert {name: shown["fields"][name]["state"] for name in FIELDS} == dict.fromkeys(FIELDS, "read")
    assert shown["setup"]["x"] == {"text": "400 mm", "si": "0.400"} and shown["setup"]["zero"] == "x"
    assert shown["setup"]["layup"]["plies"] == ["0", "45", "-45", "90", "90", "-45", "45", "0"]


def test_a_copied_report_keeps_its_exponents_and_its_glued_counts_and_says_what_it_leaves_out():
    shown, reasons = judge(copied(), COPIED)
    assert reasons == []
    fields = shown["fields"]
    assert [m["plies"].count("0") for m in shown["setup"]["layups"]] == [20, 10, 0]
    assert codes(fields["layup"]) == {"several"} and codes(fields["zero"]) == {"zero_assumed"}
    assert codes(fields["supports"]) == {"fixture", "in_plane_not_said"} and codes(fields["loads"]) == {"load_to_find"}
    assert codes(fields["material"]) == {"shear_assumed"} and codes(fields["asks"]) == {"nothing_asked"}


def test_a_choice_settles_its_flag_with_no_call_to_a_model():
    shown, _ = judge(copied(), COPIED, {"layup": "1", "zero": "y", "in_plane": "free"})
    assert shown["setup"]["layup"]["name"] == "[(0/90)5]s" and shown["setup"]["zero"] == "y"
    assert codes(shown["fields"]["supports"]) == {"fixture"} and not codes(shown["fields"]["zero"]) and not codes(shown["fields"]["layup"])
    assert all(s["normal"] == "free" for s in shown["setup"]["supports"])


def test_words_and_numbers_the_statement_does_not_write_are_sent_back():
    raw = full()
    raw["sizes"][0]["value"] = "410"
    raw["loads"][0]["quote"] = "a pressure of 2 kPa on it"
    raw["layups"][0]["code"] = "[0/45/-45/90]_2s"
    _, reasons = judge(raw, FULL)
    assert len(reasons) == 3 and "410" in reasons[0] and "counts marked" in reasons[1] and "does not write" in reasons[2]
    shown, reasons = judge(raw, FULL, last=True)  # no try left: marked for the engineer
    assert reasons == [] and "not_found" in codes(shown["fields"]["size"]) & codes(shown["fields"]["loads"]) and shown["open"] == ["size", "layup", "loads"]


def judged(statement: str, **fields) -> dict:
    shown, reasons = judge(reading(**fields), statement)
    assert reasons == [], reasons
    return shown


def test_a_ply_list_is_read_in_its_order_with_an_axis_for_an_angle_and_its_thickness_summed():
    statement = ("A sheet 1.2 mm thick, from the bottom: ply 1, 0.2 mm, fibres along x; ply 2, 0.2 mm, fibres along y; plies 3 and 4 at 45, 0.4 mm each. "
                 "0 is along x.")
    entry = layup("", form="list", plies=[ply("x", "0.2", "mm"), ply("y", "0.2", "mm"), ply("45", "0.4", "mm"), ply("45", "0.4", "mm")], first="bottom",
                  first_quote="from the bottom")
    shown = judged(statement, sizes=[size("thickness", "1.2", "mm", "1.2 mm thick")], layups=[entry])
    assert shown["setup"]["layup"]["plies"] == ["0", "90", "45", "45"] and shown["setup"]["ply_thicknesses"] == ["0.0002", "0.0002", "0.0004", "0.0004"]
    assert codes(shown["fields"]["layup"]) == {"unbalanced"} and "thickness_differs" not in codes(shown["fields"]["size"])


def test_a_side_given_in_its_own_right_and_as_a_multiple_is_one_size_when_the_two_agree():
    def sides(length: str) -> dict:
        words = f"{length} mm long, 40 times the thickness, 200 mm wide and 5 mm thick"
        return judged(words, sizes=[size("length", "40", "", words, times_of="thickness"), size("length", length, "mm", words),
                                    size("width", "200", "mm", words), size("thickness", "5", "mm", words)])
    agree, differ = sides("200"), sides("260")
    assert "several" not in codes(agree["fields"]["size"]) and agree["setup"]["x"] == {"text": "200 mm", "si": "0.200"}
    assert "several" in codes(differ["fields"]["size"])


def test_a_place_says_its_face_with_or_without_a_ply():
    words = "Report it at A on the lower face and at B in ply 2"
    shown = judged(words, places=[place("at A on the lower face", x="center", y="center", face="bottom"), place("at B in ply 2", ply="2", face="top")])
    lines = [line["text"] for line in shown["fields"]["places"]["lines"]]
    assert "at A on the lower face: x = center, y = center, bottom face" in lines and "at B in ply 2: top of ply 2" in lines


def test_a_percentage_of_another_size_is_said_as_one():
    words = "a core of 60 % of the thickness in a panel 10 mm thick"
    shown = judged(words, sizes=[size("thickness", "60", "%", words, of="core", times_of="thickness"), size("thickness", "10", "mm", words)])
    lines = " ".join(line["text"] for line in shown["fields"]["size"]["lines"])
    assert "60 % of the thickness" in lines and "times" not in lines
    assert Decimal(shown["setup"]["sandwich"]["core"]["si"]) == Decimal("0.006")


def test_an_unsymmetric_list_with_no_face_named_is_shown_as_assumed_and_turns_with_a_click():
    raw = reading(layups=[layup("[0/90]")])
    shown, _ = judge(raw, "a [0/90] laminate")
    assert shown["fields"]["layup"]["state"] == "assumed" and codes(shown["fields"]["layup"]) == {"face_assumed"}
    assert judge(raw, "a [0/90] laminate", {"first": "top"})[0]["setup"]["layup"]["plies"] == ["90", "0"]


def test_a_class_of_layup_has_no_order_and_a_count_that_differs_is_shown():
    named = judged("a 16-ply quasi-isotropic panel", layups=[layup("quasi-isotropic", "", form="class", count="16", count_quote="16-ply")])
    assert named["fields"]["layup"]["state"] == "missing" and codes(named["fields"]["layup"]) == {"class_only"}
    short = judged("a 16-ply panel, [0/90]s", layups=[layup("[0/90]s", count="16", count_quote="16-ply")])
    assert codes(short["fields"]["layup"]) == {"count_differs"}


def test_the_0_direction_is_resolved_by_a_side_or_asked_for():
    sides = [size("length", "300", "mm", "300 mm"), size("width", "500", "mm", "500 mm")]
    long = {"along": "long_side", "positive": "not_said", "quote": "0 along the long side"}
    shown = judged("300 mm by 500 mm, 0 along the long side", sizes=sides, zero=long)
    assert shown["setup"]["zero"] == "y" and shown["fields"]["zero"]["state"] == "read"
    silent = judged("300 mm by 500 mm", sizes=sides)["fields"]["zero"]
    assert silent["state"] == "assumed" and [o["value"] for o in silent["flags"][0]["choice"]["options"]] == ["x", "y"]


def test_two_printings_of_a_value_a_slipped_unit_and_a_lost_exponent_are_shown():
    apart = judged("0.001 m (0.045 in.) thick", sizes=[size("thickness", "0.001", "m", "0.001 m (0.045 in.) thick", also_value="0.045", also_unit="in.")])
    assert codes(apart["fields"]["units"]) == {"two_printings_apart"}
    slip = judged("each ply 0.05 μm", sizes=[size("ply_thickness", "0.05", "μm", "each ply 0.05 μm")])
    assert "ply_thickness_odd" in codes(slip["fields"]["units"]) & codes(slip["fields"]["size"])
    lost = judged("E1 = 20.5 psi", material=[material("", "words", ("E1", "20.5", "psi"), quote="E1 = 20.5 psi")])
    assert "property_odd" in codes(lost["fields"]["units"])


def test_a_cooling_is_a_temperature_change_worked_out_by_code_and_a_moment_printed_as_a_force_is_said():
    cooled = judged("cured at 180 °C and cooled to 25 °C", kind="laminate",
                    loads=[load("temperature", "180", "°C", "cured at 180 °C", role="start", on="body"), load("temperature", "25", "°C", "cooled to 25 °C", role="end", on="body")])
    assert [(k["quantity"], k["value"]) for k in cooled["setup"]["loads"]] == [("temperature_change", "-155")]
    bent = judged("Mx = 0.4 N", kind="laminate", loads=[load("moment_per_length", "0.4", "N", "Mx = 0.4 N", component="x")])
    assert codes(bent["fields"]["loads"]) == {"unit_does_not_fit"} and "moment per width" in bent["fields"]["units"]["flags"][0]["words"]


def test_loads_named_twice_counted_once_and_loads_that_are_not_static_are_listed_and_left_out():
    statement = "The plate carries a uniform pressure. The pressure is 3 psi. It was struck by a 2 kg mass."
    shown = judged(statement, loads=[load("pressure", "", "", "a uniform pressure"), load("pressure", "3", "psi", "The pressure is 3 psi")], not_static=["struck by a 2 kg mass"])
    assert len(shown["setup"]["loads"]) == 1 and codes(shown["fields"]["loads"]) == {"not_static"}
    empty = judged("a uniform pressure", loads=[load("pressure", "", "", "a uniform pressure")])
    assert empty["fields"]["loads"]["state"] == "missing" and codes(empty["fields"]["loads"]) == {"load_missing"}


def test_supports_say_each_part_apart_a_point_is_no_edge_and_a_laminate_has_none():
    held = judged("fixed at A", supports=[support("point", "fixed at A", rotation="held")])["fields"]["supports"]
    assert "drifting" in held["lines"][0]["text"] and held["state"] == "read"
    assert judged("a plate")["fields"]["supports"]["state"] == "missing"
    assert judged("a laminate", kind="laminate")["fields"]["supports"]["state"] == "read"


def test_places_a_range_a_number_with_no_unit_and_what_is_left_to_a_figure():
    shown = judged("Find the stress at C and at x = 3. Its size is in Figure 2. Its width runs from 3 to 9 in.",
                   sizes=[size("width", "3", "in", "from 3 to 9 in", to="9")], places=[place("at C", known="figure"), place("at x = 3", x="3")],
                   asks=[ask("stress", "Find the stress at C", place="at C")], elsewhere=[{"field": "size", "what": "the length", "quote": "Its size is in Figure 2"}])
    assert codes(shown["fields"]["places"]) == {"place_in_figure", "origin_assumed"} and "no_unit" in codes(shown["fields"]["units"])
    assert {"several", "elsewhere"} <= codes(shown["fields"]["size"])


def test_movement_in_the_plane_is_asked_only_where_it_changes_the_answer():
    statement = "clamped all round, [0/90]s, 3 kPa on top"
    parts = {"supports": [support("all_edges", "clamped all round", rotation="held")], "loads": [load("pressure", "3", "kPa", "3 kPa on top")]}
    bent = judged(statement, layups=[layup("[0/90]s")], **parts)["fields"]["supports"]
    assert bent["state"] == "assumed" and codes(bent) == {"in_plane_not_said"} and "changes nothing" in bent["flags"][0]["words"]
    coupled = judged(statement.replace("]s", "]"), layups=[layup("[0/90]")], **parts)["fields"]["supports"]
    assert coupled["state"] == "check" and codes(coupled) == {"in_plane_not_said"}


def test_a_simple_support_that_may_slide_along_itself_is_asked_about_unless_the_answer_hardly_moves():
    def seen(thick: str, what: tuple[str, str], choices: dict | None = None) -> dict:
        statement = f"400 mm by 300 mm, {thick} mm thick, [0/90]s, simply supported all round, 3 kPa on top. Find it"
        raw = reading(sizes=[size("length", "400", "mm", "400 mm by 300 mm"), size("width", "300", "mm", "400 mm by 300 mm"),
                             size("thickness", thick, "mm", f"{thick} mm thick")], layups=[layup("[0/90]s")], loads=[load("pressure", "3", "kPa", "3 kPa on top")],
                      supports=[support("all_edges", "simply supported all round")], asks=[ask(what[0], "Find it", component=what[1])])
        shown, reasons = judge(raw, statement, choices)
        assert reasons == []
        return shown
    assert seen("2", ("deflection", "not_said"))["fields"]["supports"]["state"] == "assumed"
    for thick, what in (("20", ("deflection", "not_said")), ("2", ("stress", "xz")), ("2", ("reaction", "not_said"))):
        shown = seen(thick, what)["fields"]["supports"]
        assert shown["state"] == "check" and shown["flags"][0]["choice"]["key"] == "slides" and "nothing" not in shown["flags"][0]["words"]
    held = seen("20", ("stress", "xz"), {"slides": "held"})
    assert held["fields"]["supports"]["state"] == "assumed" and {k: held["setup"]["supports"][0][k] for k in ("along", "through")} == {"along": "held", "through": "yes"}
    assert seen("20", ("stress", "xz"), {"slides": "free"})["setup"]["supports"][0]["along"] == "free"


def test_an_edge_held_along_itself_is_held_through_the_thickness_unless_told_otherwise():
    statement = "every edge kept from deflecting and from sliding along itself"
    raw = reading(supports=[support("all_edges", statement, normal="free", along="held")])
    shown, _ = judge(raw, statement)
    assert codes(shown["fields"]["supports"]) == {"through_assumed"} and shown["fields"]["supports"]["state"] == "assumed"
    assert judge(raw, statement, {"through": "no"})[0]["setup"]["supports"][0]["through"] == "no"


def test_where_a_place_is_measured_from_is_read_or_shown_as_assumed():
    statement = "the stress at x = -20 mm, at z = 0.1 mm, with the origin at mid-plane in the center"
    at = place("at x = -20 mm, at z = 0.1 mm", x="-20", z="0.1", unit="mm")
    silent = judged(statement, places=[at])
    assert codes(silent["fields"]["places"]) == {"origin_assumed", "height_assumed"} and silent["setup"]["origin"] == {"along": "center", "height": "middle"}
    said = judged(statement, places=[at], origin={"along": "center", "height": "middle", "quote": "the origin at mid-plane in the center"})
    assert said["fields"]["places"]["state"] == "read"


def test_a_material_by_name_is_the_librarys_a_choice_or_asked_for():
    known = judged("made of IM7/8552", material=[material("IM7/8552")])
    assert known["setup"]["material"][0]["library"] == "im7-8552" and codes(known["fields"]["material"]) == {"material_by_name"} and known["fields"]["material"]["state"] == "assumed"
    assert judged("made of Zorblax 77", material=[material("Zorblax 77")])["fields"]["material"]["state"] == "missing"
    partly = judged("E1 = 140 GPa", material=[material("", "words", ("E1", "140", "GPa"), quote="E1 = 140 GPa")])
    assert "property_missing" in codes(partly["fields"]["material"])


@pytest.mark.parametrize(("name", "quote", "took"), [
    ("AS4/8552", "", "as4-8552"), ("AS4/8552 PW", "", "as4-8552s-pw"), ("AS4/8552", "woven AS4/8552 fabric", "as4-8552s-pw"),
    ("T650/5320-1 five-harness satin", "", "t650-5320-1-pw"), ("T650/5320-1 unitape", "", "t650-5320-1"), ("X840/Z60", "", "x840-z60-pw")])
def test_a_woven_material_is_never_taken_for_the_tape_of_its_name(name, quote, took):
    said = judged(f"made of {quote or name}", material=[material(name, quote=quote or name)])
    assert said["setup"]["material"][0]["library"] == took


def test_a_name_that_may_be_the_tape_or_the_fabric_is_asked_about_and_one_the_library_lacks_says_so():
    either = judged("made of T650/5320-1", material=[material("T650/5320-1")])["fields"]["material"]["flags"][0]
    assert either["code"] == "material_which" and [o["value"] for o in either["choice"]["options"]] == ["t650-5320-1", "t650-5320-1-pw"]
    elsewhere = judged("made of AS4/8552. Every ply is a plain weave.", material=[material("AS4/8552")])["fields"]["material"]["flags"][0]
    assert elsewhere["code"] == "material_which", "a weave said apart from the name leaves it open"
    lacks = judged("made of IM7/8552 twill", material=[material("IM7/8552 twill")])["fields"]["material"]
    assert lacks["state"] == "missing" and "holds that name only as a tape" in lacks["flags"][0]["words"]


# ---- the call


class Scripted:
    """An assistant whose readings are given: the views it is shown are kept."""

    def __init__(self, *readings):
        self.readings, self.views, self.systems = list(readings), [], []

    def read_statement(self, view, schema, system):
        from anisotropy_api.assistant import Reading
        self.views.append(view)
        self.systems.append(system)
        return Reading(self.readings.pop(0), "claude", "a-model")


def test_the_reader_is_an_agent_with_a_call_for_each_form_and_no_tool():
    spec = specialists.agent("reader")
    assert spec.tools == () and list(spec.words) == ["statement", "repair"] == list(specialists.AGENT_CALLS["reader"])
    assert statement_reader.WORDS.record()["agents"] == {"reader": spec.version}
    assert_within_limits(statement_reader.schema())


def test_one_call_reads_a_statement_and_a_refused_reading_gets_one_more_try():
    wrong = full()
    wrong["sizes"][0]["value"] = "410"
    assistant = Scripted(wrong, full())
    made = statement_reader.make_reading(assistant, FULL, [])
    assert made.state == "proposed" and made.steps[0]["change"]["reading"]["open"] == [] and assistant.systems == [statement_reader.SYSTEM] * 2
    assert assistant.views[1]["refused"]["reasons"] == ["length: the statement does not write the number 410"]
    again = statement_reader.make_reading(Scripted(wrong, wrong), FULL, [])  # still wrong: shown, and marked
    assert again.state == "proposed" and again.steps[0]["change"]["reading"]["open"] == ["size"]


def test_a_statement_of_no_plate_is_answered_so_with_one_call():
    assistant = Scripted(reading(kind="other"))
    made = statement_reader.make_reading(assistant, "a wing of 5 m", [])
    assert made.state == "refused" and made.reason == statement_reader.NOT_A_PLATE and len(assistant.views) == 1


def test_what_the_first_real_reading_left_unsaid():
    """Three gaps the first run with a real model showed: a statement whose only condition is no static load still has no load; a layup
    named by its class alone leaves the thickness open; and a density in a unit not known stops nothing static."""
    raw = full()
    raw["loads"], raw["not_static"] = [], ["A uniform pressure of 2 kPa"]
    assert [f["code"] for f in judge(raw, FULL)[0]["fields"]["loads"]["flags"]] == ["not_static", "loads_missing"]
    raw = full()
    raw["sizes"] = raw["sizes"][:2]
    raw["layups"] = [layup("eight plies", "", form="class")]
    assert "thickness_missing" in [f["code"] for f in judge(raw, FULL)[0]["fields"]["size"]["flags"]]
    raw = full()
    raw["material"] = [material("", "words", ("E1", "140", "GPa"), ("E2", "10", "GPa"), ("G12", "5", "GPa"), ("nu12", "0.3", ""),
                                ("density", "2", "kPa s2/m2"), quote="E1 = 140 GPa")]
    shown = judge(raw, FULL)[0]
    assert shown["fields"]["units"]["state"] == "read" and reading_setup.built(shown).ready


@pytest.mark.parametrize(("text", "si"), [("1/F", "1.8"), ("per °C", "1"), ("in/in/°F", "1.8"), ("10^-6/K", "0.000001"), ("°C^-1", "1"), ("με/°C", "0.000001")])
def test_a_thermal_expansions_unit_is_a_strain_for_each_degree(text, si):
    known = unit(text)
    assert known is not None and (known.measures, known.si) == ("per_temperature", Decimal(si))


def test_edges_with_nothing_said_are_settled_by_one_pick():
    raw = full()
    raw["supports"] = []
    flag = judge(raw, FULL)[0]["fields"]["supports"]["flags"][0]
    assert flag["code"] == "supports_missing" and [o["value"] for o in flag["choice"]["options"]] == ["simple", "clamped"]
    shown, reasons = judge(raw, FULL, {"supports": "clamped"})
    assert reasons == [] and shown["setup"]["supports"][0]["rotation"] == "held" and reading_setup.built(shown).ready


# ---- a sandwich, plies of two materials, one load told twice, a test that asks nothing

SANDWICH = ("A sandwich panel 500 mm by 300 mm has face sheets of [0/90]s, each face sheet 0.8 mm thick, on a core 12.5 mm thick, under 2 kPa. E1 = 140 GPa, "
            "E2 = 10 GPa, G12 = 5 GPa, v12 = 0.3; the core shear modulus is 0.05 GPa.")


def sandwich(**more):
    return dict(
        sizes=[size("length", "500", "mm", "500 mm by 300 mm"), size("width", "300", "mm", "500 mm by 300 mm"),
               size("thickness", "0.8", "mm", "each face sheet 0.8 mm thick", of="face_sheet"), size("thickness", "12.5", "mm", "a core 12.5 mm thick", of="core")],
        layups=[layup("[0/90]s", "[0/90]_s")], loads=[load("pressure", "2", "kPa", "under 2 kPa", component="z")],
        material=[material("", "words", ("E1", "140", "GPa"), ("E2", "10", "GPa"), ("G12", "5", "GPa"), ("nu12", "0.3", ""), quote="E1 = 140 GPa"),
                  material("", "words", ("G13", "0.05", "GPa"), quote="the core shear modulus is 0.05 GPa", of="core")], **more)


def test_a_sandwichs_layers_keep_their_own_thickness_and_its_core_is_no_ply():
    shown = judged(SANDWICH, **sandwich())
    assert shown["setup"]["sandwich"] == {"face_sheet": {"text": "0.8 mm", "si": "0.0008"}, "core": {"text": "12.5 mm", "si": "0.0125"}}
    assert "thickness" not in shown["setup"] and shown["setup"]["ply_thickness"] == []
    assert codes(shown["fields"]["size"]) == {"x_assumed"} and not codes(shown["fields"]["units"])
    assert codes(shown["fields"]["material"]) == {"shear_assumed"}, "a soft core is not an odd ply, and no E1 is asked of it"
    made = reading_setup.built(shown)
    assert not made.ready and any("sandwich" in line for line in made.cannot)


def test_a_sandwich_whose_layers_do_not_make_the_stated_whole_is_to_look_at():
    raw = sandwich()
    raw["sizes"].append(size("thickness", "20", "mm", "20 mm in all"))
    assert "thickness_differs" in codes(judged(SANDWICH + " It is 20 mm in all.", **raw)["fields"]["size"])


def test_plies_of_two_materials_are_named_and_not_set_up_as_one():
    statement = "A plate 200 mm x 100 mm, [0c/90g]s with 0.2 mm plies of carbon c and glass g, under 1 kPa."
    raw = dict(sizes=[size("length", "200", "mm", "200 mm x 100 mm"), size("width", "100", "mm", "200 mm x 100 mm"), size("ply_thickness", "0.2", "mm", "0.2 mm plies")],
               loads=[load("pressure", "1", "kPa", "under 1 kPa", component="z")])
    shown = judged(statement, layups=[layup("[0c/90g]s", "[0_c/90_g]_s")], **raw)
    assert (shown["setup"]["layup"]["plies"], shown["setup"]["layup"]["of"]) == (["0", "90", "90", "0"], ["c", "g", "g", "c"])
    assert any("more than one" in line for line in reading_setup.built(shown).cannot)
    listed = judged(statement + " Ply 1 carbon at 0, ply 2 glass at 90.", layups=[layup("", form="list", first="top", first_quote="Ply 1", plies=[
        ply("0", material="carbon"), ply("90", material="glass")])], **raw)
    assert (listed["setup"]["layup"]["plies"], listed["setup"]["layup"]["of"]) == (["90", "0"], ["glass", "carbon"]), "bottom ply first"


@pytest.mark.parametrize(("again", "kept"), [
    ({"quantity": "force", "sense": "compression"}, 1), ({"quantity": "stress"}, 1),
    ({"quantity": "force", "sense": "tension"}, 2), ({"quantity": "force", "component": "y"}, 2), ({"quantity": "force_per_length", "component": "xy"}, 2),
    ({"quantity": "force", "sense": "shear"}, 2), ({"quantity": "pressure", "component": "z"}, 2), ({"quantity": "force", "sense": "compression", "case": "Case 2"}, 2)])
def test_one_load_named_again_without_its_number_is_one_load(again, kept):
    statement = "A plate 300 mm x 200 mm is loaded on its ends. Nx = 80 N/mm in compression. Case 2 is another."
    more = {"on": "edges", **again}
    shown = judged(statement, loads=[load(more.pop("quantity"), "", "", "is loaded on its ends", **more),
                                     load("force_per_length", "80", "N/mm", "Nx = 80 N/mm in compression", component="x", on="edges", sense="compression")])
    assert len(shown["setup"]["loads"]) == kept and ("load_missing" in codes(shown["fields"]["loads"])) == (kept == 2)


def test_a_test_that_asks_nothing_is_offered_what_it_measured():
    statement = "The plate, 300 mm x 200 mm with 1.1 % moisture, was pressed at 2 kPa and its center deflection was recorded."
    raw = dict(sizes=[size("length", "300", "mm", "300 mm x 200 mm"), size("width", "200", "mm", "300 mm x 200 mm")],
               loads=[load("pressure", "2", "kPa", "pressed at 2 kPa", component="z"), load("other", "1.1", "%", "1.1 % moisture", on="body")])
    shown = judged(statement, measured=[{"quantity": "deflection", "component": "not_said", "quote": "its center deflection was recorded"}], **raw)
    assert codes(shown["fields"]["asks"]) == {"nothing_asked"} and "deflection" in shown["fields"]["asks"]["flags"][0]["words"]
    assert shown["setup"]["asks"] == [] and [m["quantity"] for m in shown["setup"]["measured"]] == ["deflection"]
    assert "unit_not_known" not in codes(shown["fields"]["units"])


def test_a_decimal_that_holds_a_ten_is_set_up_as_it_is_shown():
    shown = judged("A plate 0.41023 m x 0.2107 m.", sizes=[size("length", "0.41023", "m", "0.41023 m x 0.2107 m"), size("width", "0.2107", "m", "0.41023 m x 0.2107 m")])
    assert (shown["setup"]["x"]["si"], shown["setup"]["y"]["si"]) == ("0.41023", "0.2107")
