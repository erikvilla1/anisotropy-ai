"""The model proposes, the engineer confirms (ADR-0088): the unit reader, the source guard on each way a proposal can go wrong, the Claude
writer behind a stand-in client (the schema it asks for, what it sees, a refusal, a cut answer, text that is not JSON), and the endpoints.
Nothing here calls a model."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from anisotropy_api.assistant import PROPOSAL_SCHEMA, ClaudeAssistant, TemplateAssistant
from anisotropy_api.main import app
from anisotropy_api.proposals import line_load_unit, model_view_of_form, plies_stated, source_guard, unit_named
from anisotropy_api.schemas import OfferedRow
from anisotropy_api.setup_tools import layup_parts
from anisotropy_api.settings import DATABASE_VARIABLE, RECORDING_VARIABLE

from conftest import TEST_URL, needs_test_database, instructions

WRITTEN_LAYUPS = json.loads((Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "layups" / "written.json").read_text(encoding="utf-8"))["layups"]

COUPON_ROWS = [
    {"key": "test", "label": "Test", "kind": "choice", "choices": [{"value": "unnotched tension", "label": "Unnotched tension"},
                                                                  {"value": "open-hole tension", "label": "Open-hole tension"}]},
    {"key": "layup", "label": "Layup", "kind": "notation"},
    {"key": "length", "label": "Length (mm)", "kind": "number", "unit": "mm"},
    {"key": "width", "label": "Width (mm)", "kind": "number", "unit": "mm"},
    {"key": "force", "label": "Force (N)", "kind": "number", "unit": "N"},
    {"key": "own_E1", "label": "E1 (MPa)", "kind": "number", "unit": "MPa"},
    {"key": "own_nu12", "label": "nu12", "kind": "number"},
]
LAMINATE_ROWS = [
    {"key": "delta_T", "label": "Temperature change", "kind": "number", "dimension": "temperature_change"},
    {"key": "alpha1", "label": "alpha1", "kind": "number", "dimension": "expansion"},
    {"key": "alpha2", "label": "alpha2", "kind": "number", "dimension": "expansion"},
    {"key": "Nx", "label": "Nx", "kind": "number", "dimension": "force_per_length"},
    {"key": "Ny", "label": "Ny", "kind": "number", "dimension": "force_per_length"},
    {"key": "E2", "label": "E2", "kind": "number", "dimension": "pressure"},
]
TEMPERATURE = [{"id": "temperature", "title": "Temperature change", "detail": "a uniform change of temperature"}]


def proposal(key, value, unit, quote):
    return {"key": key, "value": value, "unit": unit, "quote": quote}


def kept(message, proposals, rows=COUPON_ROWS, conditions=(), question=None, offered_conditions=(), unread=()):
    return source_guard({"proposals": list(proposals), "conditions": list(conditions), "question": question, "unread": list(unread)},
                        message, rows, list(offered_conditions))


# --------------------------------------------------------------------------------------------- the unit reader

@pytest.mark.parametrize("typed, unit", [
    ("°C", "degC"), ("deg C", "degC"), ("C", "degC"), ("K", "K"), ("°F", "degF"), ("fahrenheit", "degF"),
    ("/°C", "1/degC"), ("1/K", "1/K"), ("x10^-6 /°C", "1e-6/degC"), ("x 10^-6 per °F", "1e-6/degF"), ("e-6/°C", "1e-6/degC"), ("µ/°C", "1e-6/degC"),
    ("GPa", "GPa"), ("ksi", "ksi"), ("kN", "kN"), ("kips", "kip"), ("lbs", "lbf"), ("inches", "in"), ('"', "in"), ("N/mm", "N/mm"),
    ("lbf/in", "lb/in"), ("N·mm/mm", "N*mm/mm"), ("deg", None), ("furlongs", None), ("", None),
])
def test_a_typed_unit_is_read_as_the_engines_table_names_it(typed, unit):
    assert unit_named(typed) == unit


# --------------------------------------------------------------------------------------------- the source guard

def test_values_the_message_writes_are_kept_and_a_coupons_decimal_units_are_converted_to_its_rows():
    message = "Open-hole tension, 250 x 25 mm, [45/0/-45/90]s, pulled to 10 kN, E1 = 161 GPa, nu12 0.32"
    out = kept(message, [proposal("test", "open-hole tension", None, "Open-hole tension"), proposal("length", "250", "mm", "250 x 25 mm"),
                         proposal("width", "25", "mm", "250 x 25 mm"), proposal("layup", "[45/0/-45/90]s", None, "[45/0/-45/90]s"),
                         proposal("force", "10", "kN", "pulled to 10 kN"), proposal("own_E1", "161", "GPa", "E1 = 161 GPa"),
                         proposal("own_nu12", "0.32", None, "nu12 0.32")])
    assert out.dropped == []
    taken = {p["key"]: (p["value"], p["unit"]) for p in out.proposals}
    assert taken == {"test": ("open-hole tension", None), "length": ("250", "mm"), "width": ("25", "mm"), "layup": ("[45/0/-45/90]s", None),
                     "force": ("10000", "N"), "own_E1": ("161000", "MPa"), "own_nu12": ("0.32", None)}
    force = next(p for p in out.proposals if p["key"] == "force")
    assert (force["written_value"], force["written_unit"], force["quote"], force["label"]) == ("10", "kN", "pulled to 10 kN", "Force (N)")


def test_a_laminate_value_keeps_the_unit_written_and_a_cooling_reads_negative():
    message = "Cooled by 270 °F after cure; alpha1 = -0.9e-6 /°F, α2 27 x10^-6 per °F; Nx = 100 N/mm, everything else zero"
    out = kept(message, [proposal("delta_T", "-270", "°F", "Cooled by 270 °F"), proposal("alpha1", "-0.9e-6", "/°F", "alpha1 = -0.9e-6 /°F"),
                         proposal("alpha2", "27", "x10^-6 per °F", "α2 27 x10^-6 per °F"), proposal("Nx", "100", "N/mm", "Nx = 100 N/mm"),
                         proposal("Ny", "0", None, "everything else zero")],
               rows=LAMINATE_ROWS, conditions=[{"id": "temperature", "quote": "Cooled by 270 °F after cure"}], offered_conditions=TEMPERATURE)
    assert out.dropped == []
    assert [(p["key"], p["value"], p["unit"]) for p in out.proposals] == [
        ("delta_T", "-270", "degF"), ("alpha1", "-0.9e-6", "1/degF"), ("alpha2", "27", "1e-6/degF"), ("Nx", "100", "N/mm"), ("Ny", "0", None)]
    assert out.conditions == [{"id": "temperature", "title": "Temperature change", "quote": "Cooled by 270 °F after cure"}]


@pytest.mark.parametrize("item, reason", [
    (proposal("length", "250", "mm", "a 250 mm strip"), "the quoted words are not in the message"),
    (proposal("length", "260", "mm", "250 mm long"), "260 is not a number the quoted words write"),
    (proposal("length", "9.84", "in", "250 mm long"), "9.84 is not a number the quoted words write"),
    (proposal("hole_diameter", "6", "mm", "6 mm hole"), "not a row on offer"),
    (proposal("length", "250", "cm", "250 mm long"), "the unit 'cm' is not written in the quoted words"),
    (proposal("own_E1", "250", "mm", "250 mm long"), "mm is not a unit of the row, which is stated in MPa"),
    (proposal("own_nu12", "250", "mm", "250 mm long"), "the row is a pure number and carries no unit"),
    (proposal("test", "three-point bending", None, "three-point"), "'three-point bending' is not one of the row's choices"),
    (proposal("layup", "[0/90]2s", None, "250 mm long"), "the notation is not written in the quoted words"),
    (proposal("length", "two hundred", None, "250 mm long"), "'two hundred' is not a number"),
])
def test_a_proposal_the_message_does_not_hold_is_dropped_with_its_reason(item, reason):
    message = "A 250 mm long strip, 1 in wide, three-point, 6 mm hole"
    out = kept(message, [item])
    assert out.proposals == [] and out.dropped == [{"key": item["key"], "reason": reason}]


@pytest.mark.parametrize("layup", WRITTEN_LAYUPS, ids=lambda layup: layup["written"] or "blank")
def test_a_layup_is_kept_only_where_the_setup_reads_it_whole_as_the_pages_do(layup):
    # the shared table the pages read too (tests/proposals.test.ts): a layup kept is one the page applies (amendment 7)
    written, plies = layup["written"], layup["plies"]
    parts = layup_parts(written)
    assert (parts is None) if plies is None else (parts == (plies, layup["symmetric"])), written
    if not written.strip():
        return
    message = f"A strip laid up as {written}, 200 mm long"
    out = kept(message, [proposal("layup", written.strip(), None, f"laid up as {written.strip()}")])
    assert [p["value"] for p in out.proposals] == ([] if plies is None else [written.strip()])
    if plies is None:
        assert out.dropped == [{"key": "layup", "reason": "the notation is not one whole layup: the ply angles bottom first, such as [0/90]2s or 0, 90, 90, 0"}]


SYMMETRIC_ROWS = [*COUPON_ROWS, {"key": "symmetric", "label": "Symmetric", "kind": "choice",
                                 "choices": [{"value": "yes", "label": "Yes"}, {"value": "no", "label": "No"}]}]


def test_symmetric_is_kept_only_where_the_words_say_the_stack_is_mirrored_and_a_layup_must_build_the_plies_the_message_counts():
    listed = "Six plies, bottom first: 0, 60, -60, -60, 60, 0. Find the stiffness."
    out = kept(listed, [proposal("layup", "0, 60, -60, -60, 60, 0", None, "0, 60, -60, -60, 60, 0"),
                        proposal("symmetric", "yes", None, "0, 60, -60, -60, 60, 0")], rows=SYMMETRIC_ROWS)
    assert [p["key"] for p in out.proposals] == ["layup"], "plies listed whole are not mirrored again"
    assert out.dropped == [{"key": "symmetric", "reason": "the quoted words do not say the stack is mirrored: plies listed whole are not mirrored again"}]
    said = "A symmetric layup [0/60/-60]s"
    assert [p["key"] for p in kept(said, [proposal("layup", "[0/60/-60]s", None, "[0/60/-60]s"),
                                          proposal("symmetric", "yes", None, "A symmetric layup")], rows=SYMMETRIC_ROWS).proposals] == ["layup", "symmetric"]
    assert [p["key"] for p in kept(said, [proposal("symmetric", "yes", None, "[0/60/-60]s")], rows=SYMMETRIC_ROWS).proposals] == ["symmetric"]
    # the count the message states is a check on the layup: a half read as the whole, or a whole mirrored, builds another count
    counted = "A six-ply laminate, plies 0/60/-60 mirrored about the middle: [0/60/-60]s"
    assert [p["key"] for p in kept(counted, [proposal("layup", "[0/60/-60]s", None, "[0/60/-60]s")]).proposals] == ["layup"]
    doubled = kept("6 plies: [0/60/-60/-60/60/0]s", [proposal("layup", "[0/60/-60/-60/60/0]s", None, "[0/60/-60/-60/60/0]s")])
    assert doubled.proposals == [] and doubled.dropped == [{"key": "layup", "reason": "the layup builds 12 plies and the message says 6"}]


def test_a_count_of_part_of_the_stack_is_no_check_on_the_layup():
    """Amendment 10: "the outer six plies" counts some of the plies, not the laminate, so it refuses no layup of seven."""
    said = "Plies 0, 45, -45, 90, -45, 45, 0 from the bottom; the outer six plies are 0.2 mm thick, the middle one 0.6 mm."
    out = kept(said, [proposal("layup", "0, 45, -45, 90, -45, 45, 0", None, "Plies 0, 45, -45, 90, -45, 45, 0")])
    assert [p["key"] for p in out.proposals] == ["layup"] and out.dropped == []
    # a count of the whole laminate beside one of a part is still the check
    wrong = kept(f"A laminate of eight plies. {said}", [proposal("layup", "0, 45, -45, 90, -45, 45, 0", None, "Plies 0, 45, -45, 90, -45, 45, 0")])
    assert wrong.dropped == [{"key": "layup", "reason": "the layup builds 7 plies and the message says 8"}]


def test_a_layup_longer_than_the_forms_ply_rows_is_dropped():
    many = ", ".join(["0", "90"] * 15)
    out = kept(f"plies {many}", [proposal("layup", many, None, f"plies {many}")])
    assert out.proposals == [] and out.dropped[0]["key"] == "layup" and "the layup lists 30 plies" in out.dropped[0]["reason"]


@pytest.mark.parametrize("message, count", [
    ("a laminate of seven plies", 7), ("a 16-ply laminate", 16), ("Twelve plies of tape", 12), ("an eight-ply stack", 8),
    ("the 90 degree ply", None), ("a 0.125 mm ply", None), ("4 plies here and 8 plies there", None), ("plies 1 to 4", None),
    ("a twenty-four-ply skin", 24), ("a ply count of 8", None),
    # a count of part of the stack is not the laminate's (amendment 10); a count with each ply's thickness still is
    ("the outer six plies are 0.2 mm each", None), ("a laminate of seven plies; the outer two plies are 0.3 mm thick", 7),
    ("8 plies at 0.125 mm each", 8), ("two plies at 45 degrees and two at 0", None), ("four plies on each face", None),
    ("the remaining 3 plies", None), ("the top two plies", None), ("three plies nearest the core", None), ("ten plies of ±45", None),
])
def test_the_count_of_plies_a_message_states(message, count):
    assert plies_stated(message) == count


FORCE_ROWS = [*COUPON_ROWS, {"key": "displacement", "label": "Displacement (mm)", "kind": "number", "unit": "mm", "positive": True}]


def test_a_force_written_per_unit_of_width_is_kept_as_the_total_across_the_width_given_or_held():
    """Amendment 8: "3 N per mm of width" is a line load. Read as 3 N it was a force the width times too small; it is kept as the total, by
    the unit the model gives or the one the quote writes after the number, with the width it was multiplied by."""
    message = "A strip 40 mm wide, pushed down with 3 N per mm of width"
    quote = "pushed down with 3 N per mm of width"
    for unit in ("N", "N per mm", None):
        out = kept(message, [proposal("force", "3", unit, quote), proposal("width", "40", "mm", "40 mm wide")], rows=FORCE_ROWS)
        force = next(p for p in out.proposals if p["key"] == "force")
        assert (force["value"], force["unit"], force["written_value"], force["written_unit"], force["across"]) == ("120", "N", "3", "N/mm", "40 mm"), unit
    held = source_guard({"proposals": [proposal("force", "3", "N", quote)]}, message, FORCE_ROWS, [], {"width": "25"})
    assert [(p["value"], p["across"]) for p in held.proposals] == [("75", "25 mm")]
    alone = kept(message, [proposal("force", "3", "N", quote)], rows=FORCE_ROWS)
    assert alone.proposals == [] and alone.dropped == [{"key": "force", "reason": "3 N/mm is a load per unit of width: the force is that times the "
                                                                               "width, and no width is stated; give the width, or the total force"}]
    total = kept("pushed with 120 N, 3 N per mm of width", [proposal("force", "120", "N", "pushed with 120 N")], rows=FORCE_ROWS)
    assert [(p["value"], p.get("across")) for p in total.proposals] == [("120", None)], "a total written as a total is kept as it is"


def test_a_load_per_unit_of_width_said_in_words_is_read_as_one():
    """Amendment 11: a load per unit of width said in words ("for each millimetre of width", "every inch") is the same line load as
    "N/mm": the unit the model copies as written is read by what it means, and a unit that is no length after the words is no line load."""
    for unit, line in [("N for each millimetre of its width", ("N", "mm")), ("N every mm", ("N", "mm")), ("lbf for every inch", ("lbf", "in")),
                       ("N a mm of width", ("N", "mm")), ("kN for each metre", ("kN", "m")), ("lbf each in of width", ("lbf", "in")), ("lbf each in.", ("lbf", "in")),
                       ("lbf for each in acting down", ("lbf", "in"))]:
        assert line_load_unit(unit) == line, unit
    for unit in ("N each side", "N and 2 mm", "N an hour", "N, 2 mm", "N for every test", "kN each in the first row", "kN each in two rows"):
        assert line_load_unit(unit) is None, unit
    message = "A strip 40 mm wide, pushed down with 3 N for each millimetre of its width"
    quote = "pushed down with 3 N for each millimetre of its width"
    out = kept(message, [proposal("force", "3", "N for each millimetre of its width", quote), proposal("width", "40", "mm", "40 mm wide")],
               rows=FORCE_ROWS)
    force = next(p for p in out.proposals if p["key"] == "force")
    assert (force["value"], force["unit"], force["written_unit"], force["across"]) == ("120", "N", "N/mm", "40 mm")


def test_a_plys_angle_is_kept_in_degrees_and_anything_else_is_dropped():
    rows = [*COUPON_ROWS, {"key": "ply_3", "label": "Ply 3 angle, counted from the bottom", "kind": "angle"}]
    message = "change ply 3 to 30 degrees, then ply 3 to 95, or ply 3 to 30 mm"
    out = kept(message, [proposal("ply_3", "30", "degrees", "ply 3 to 30 degrees")], rows=rows)
    assert [(p["key"], p["value"], p["unit"]) for p in out.proposals] == [("ply_3", "30", None)]
    for item, reason in [(proposal("ply_3", "95", None, "ply 3 to 95"), "95 is not an angle from -90 to 90 degrees"),
                         (proposal("ply_3", "30", "mm", "ply 3 to 30 mm"), "'mm' is not degrees"),
                         (proposal("ply_3", "45", None, "ply 3 to 30 degrees"), "45 is not a number the quoted words write")]:
        assert kept(message, [item], rows=rows).dropped == [{"key": "ply_3", "reason": reason}]


def test_a_ply_thickness_per_ply_row_is_kept_when_the_quote_writes_each_number_and_converted_item_by_item():
    rows = [*COUPON_ROWS, {"key": "ply_thickness", "label": "Ply thickness (mm)", "kind": "numbers", "unit": "mm", "positive": True,
                           "takes": "one thickness for every ply, or, when the plies differ, one per ply row, bottom first, split by commas"}]
    message = "All plies are 0.125 mm thick except the fifth, which is 0.5 mm."
    quote = "All plies are 0.125 mm thick except the fifth, which is 0.5 mm"
    out = kept(message, [proposal("ply_thickness", "0.125, 0.125, 0.125, 0.125, 0.5, 0.125, 0.125", "mm", quote)], rows=rows)
    assert [(p["key"], p["value"], p["unit"]) for p in out.proposals] == [("ply_thickness", "0.125, 0.125, 0.125, 0.125, 0.5, 0.125, 0.125", "mm")]
    one = kept("plies 0.125 mm thick", [proposal("ply_thickness", "0.125", "mm", "plies 0.125 mm thick")], rows=rows)
    assert [(p["value"], p["unit"]) for p in one.proposals] == [("0.125", "mm")], "one thickness for every ply, as before"
    metres = kept("plies of 0.0001 m and 0.0004 m", [proposal("ply_thickness", "0.0001, 0.0004", "m", "plies of 0.0001 m and 0.0004 m")], rows=rows)
    assert [(p["value"], p["unit"]) for p in metres.proposals] == [("0.1, 0.4", "mm")], "each item converted to the row's unit"
    for value, reason in [("0.125, 0.25, 0.5", "0.25 is not a number the quoted words write"),
                          ("0.125, , 0.5", "'0.125, , 0.5' is not a list of numbers split by commas"), ("0.125; 0.5", "'0.125; 0.5' is not a number")]:
        assert kept(message, [proposal("ply_thickness", value, "mm", quote)], rows=rows).dropped == [{"key": "ply_thickness", "reason": reason}], value


def test_a_positive_row_keeps_the_amount_a_direction_word_gives_and_drops_a_minus_the_words_write():
    """A coupon's force or travel is an amount whose direction the test sets (ADR-0088 amendment 5): "push it down" is no minus sign."""
    rows = [{"key": "force", "label": "Force applied (N)", "kind": "number", "unit": "N", "positive": True},
            {"key": "displacement", "label": "Displacement applied (mm)", "kind": "number", "unit": "mm", "positive": True}]
    pushed = kept("press the nose down with 2 kN", [proposal("force", "-2", "kN", "press the nose down with 2 kN")], rows=rows)
    assert [(p["key"], p["value"], p["unit"]) for p in pushed.proposals] == [("force", "2000", "N")], "the amount, converted"
    lowered = kept("lower the nose by 1.5 mm", [proposal("displacement", "-1.5", "mm", "lower the nose by 1.5 mm")], rows=rows)
    assert [(p["key"], p["value"]) for p in lowered.proposals] == [("displacement", "1.5")]
    written = kept("a force of -2 kN", [proposal("force", "-2", "kN", "a force of -2 kN")], rows=rows)
    assert written.proposals == [] and written.dropped == [
        {"key": "force", "reason": "-2 is negative, and the row takes an amount: the test sets its direction"}]
    signed = kept("cooled by 150 C", [proposal("force", "-150", None, "cooled by 150")], rows=[{**rows[0], "positive": None}])
    assert [p["value"] for p in signed.proposals] == ["-150"], "a row that is not positive keeps the sign the words give, as before"


def test_only_a_number_or_a_list_of_numbers_is_offered_as_positive_and_a_rows_takes_reaches_the_model():
    with pytest.raises(ValidationError, match="only a number or a list of numbers takes a positive amount"):
        OfferedRow(key="test", label="Test", kind="choice", choices=[{"value": "a", "label": "A"}], positive=True)
    row = OfferedRow(key="ply_thickness", label="Ply thickness (mm)", kind="numbers", unit="mm", positive=True, takes="one per ply row")
    assert row.model_dump(mode="json", exclude_none=True) == {"key": "ply_thickness", "label": "Ply thickness (mm)", "kind": "numbers",
                                                               "unit": "mm", "takes": "one per ply row", "positive": True}
    assert "positive" not in OfferedRow(key="width", label="Width (mm)", kind="number", unit="mm").model_dump(mode="json", exclude_none=True)


def test_a_unit_of_another_dimension_is_dropped_on_a_laminate_row():
    out = kept("E2 10.3 mm", [proposal("E2", "10.3", "mm", "E2 10.3 mm")], rows=LAMINATE_ROWS)
    assert out.dropped == [{"key": "E2", "reason": "mm is not a unit of pressure"}]


def test_a_row_proposed_twice_keeps_the_first_that_holds():
    message = "length 250 mm, no wait, 260 mm"
    out = kept(message, [proposal("length", "300", "mm", "length 250 mm"), proposal("length", "250", "mm", "length 250 mm"),
                         proposal("length", "260", "mm", "260 mm")])
    assert [(p["key"], p["value"]) for p in out.proposals] == [("length", "250")]
    assert [d["reason"] for d in out.dropped] == ["300 is not a number the quoted words write", "proposed twice; the first stands"]


def test_a_condition_must_be_offered_and_asked_for_and_a_question_may_hold_only_the_messages_numbers():
    message = "there are residual stresses from the cure at 180 °C"
    out = kept(message, [], rows=LAMINATE_ROWS, offered_conditions=TEMPERATURE,
               conditions=[{"id": "temperature", "quote": "residual stresses from the cure"}, {"id": "moisture", "quote": "the cure"},
                           {"id": "temperature", "quote": "thermal stresses"}],
               question="Is 180 °C the cure temperature, so the change to 20 °C is -160 °C?")
    assert out.conditions == [{"id": "temperature", "title": "Temperature change", "quote": "residual stresses from the cure"}]
    assert out.dropped == [{"key": "moisture", "reason": "not a condition on offer"},
                           {"key": "temperature", "reason": "the quoted words are not in the message"},
                           {"key": "question", "reason": "it holds numbers the message does not: 20, -160"}]
    asked = kept(message, [], rows=LAMINATE_ROWS, question="Is 180 °C the cure temperature or the change?")
    assert asked.question == "Is 180 °C the cure temperature or the change?" and asked.dropped == []


def test_what_the_model_could_not_use_is_kept_as_the_engineers_own_words_and_a_reason_by_name():
    """ADR-0088 amendment 1: the message of 2026-11-16 that the page answered with "Not sure what to change"."""
    message = "same thing but make it compresion and 16 plys"
    out = kept(message, [], unread=[{"quote": "same thing", "reason": "refers_back"}, {"quote": "compresion", "reason": "not_offered"},
                                    {"quote": "16 plys", "reason": "no_value"}])
    assert out.proposals == [] and out.dropped == []
    assert out.unread == [{"quote": "same thing", "reason": "refers_back"}, {"quote": "compresion", "reason": "not_offered"},
                          {"quote": "16 plys", "reason": "no_value"}]


def test_an_unread_part_outside_the_message_or_with_another_reason_is_left_out():
    message = "make it 250 mm long and compresion, like the last one, with a hole, tabs, a notch and a bevel"
    out = kept(message, [proposal("length", "250", "mm", "250 mm long")], unread=[
        {"quote": "compression", "reason": "not_offered"},            # not the engineer's spelling: not in the message
        {"quote": "compresion", "reason": "the workspace is limited"},  # a reason the model phrased
        {"quote": "250 mm long", "reason": "no_value"},               # words a kept proposal took
        {"quote": "", "reason": "not_offered"}, "compresion", {"reason": "not_offered"},
        {"quote": "Compresion", "reason": "not_offered"}, {"quote": "compresion", "reason": "no_value"},  # the same words twice: the first stands
        {"quote": "like the last one", "reason": "refers_back"}, {"quote": "a hole", "reason": "not_offered"}, {"quote": "tabs", "reason": "not_offered"},
        {"quote": "a notch", "reason": "not_offered"}, {"quote": "a bevel", "reason": "not_offered"},
    ])
    assert [p["key"] for p in out.proposals] == ["length"]
    assert out.unread == [{"quote": "Compresion", "reason": "not_offered"}, {"quote": "like the last one", "reason": "refers_back"},
                          {"quote": "a hole", "reason": "not_offered"}, {"quote": "tabs", "reason": "not_offered"},
                          {"quote": "a notch", "reason": "not_offered"}]  # five at most
    assert kept(message, []).unread == [] and source_guard({"proposals": []}, message, COUPON_ROWS, []).unread == []


def test_the_model_sees_no_name_note_or_source():
    form = {"test": "unnotched tension", "length": "250", "filled_by": "A. Engineer", "notes": "for the review", "own_name": "X-Lamina",
            "own_source": "the team's datasheet", "size_from": "the drawing", "team_model": "Job-3.inp", "material_code": "X840", "units": "mm-MPa",
            "width": ""}
    assert model_view_of_form(form) == {"test": "unnotched tension", "length": "250", "units": "mm-MPa"}


# --------------------------------------------------------------------------------------------- the writers

class StubClient:
    """What the Claude writer calls: `client.beta.messages.create(...)`; answers with the text given, or with a stop reason."""

    def __init__(self, text="", stop_reason="end_turn"):
        self.calls = []
        answer = SimpleNamespace(stop_reason=stop_reason, model="claude-stub", content=[SimpleNamespace(type="text", text=text)])
        outer = self

        class Messages:
            def create(self, **kwargs):
                outer.calls.append(kwargs)
                return answer

        self.beta = SimpleNamespace(messages=Messages())


ANSWER = {"proposals": [proposal("length", "250", "mm", "250 mm long")], "conditions": [], "question": None, "unread": []}


def test_the_claude_writer_asks_for_the_schema_and_returns_its_answer_unjudged():
    client = StubClient(json.dumps(ANSWER))
    reading = ClaudeAssistant("claude-opus-5-5", client=client).propose({"message": "a 250 mm long strip", "rows": COUPON_ROWS})
    assert reading.raw == ANSWER and reading.writer == "anthropic" and reading.model == "claude-opus-5-5" and reading.reason is None
    [call] = client.calls
    assert call["output_config"] == {"effort": "low", "format": {"type": "json_schema", "schema": PROPOSAL_SCHEMA}}
    assert call["fallbacks"] == "default" and call["betas"] == ["server-side-fallback-2026-07-01"] and call["max_tokens"] == 8000
    assert "digit for digit" in instructions(call) and "a 250 mm long strip" in call["messages"][0]["content"]
    assert PROPOSAL_SCHEMA["properties"]["unread"]["items"]["properties"]["reason"]["enum"] == ["not_offered", "no_value", "refers_back"]
    assert "unread" in PROPOSAL_SCHEMA["required"] and all(reason in instructions(call) for reason in ("not_offered", "no_value", "refers_back"))
    assert "temperature" not in call and "thinking" not in call


@pytest.mark.parametrize("client, reason", [
    (StubClient("", stop_reason="refusal"), "declined"),
    (StubClient('{"proposals": [', stop_reason="max_tokens"), "cut short"),
    (StubClient("Length: 250 mm"), "not the JSON asked for"),
    (StubClient("[1, 2]"), "not the JSON asked for"),
])
def test_a_model_that_does_not_answer_in_the_schema_proposes_nothing(client, reason):
    reading = ClaudeAssistant("m", client=client).propose({"message": "x"})
    assert reading.raw is None and reading.writer == "template" and reason in reading.reason and "stands" not in reading.reason


def test_the_template_reads_nothing():
    assert TemplateAssistant().propose({"message": "250 mm"}).raw is None


# --------------------------------------------------------------------------------------------- the endpoints

client = TestClient(app, headers={"X-Anisotropy-Actor": "studio"})  # no lifespan: nothing recorded
REQUEST = {"product": "coupon", "message": "A 250 mm long strip, pulled to 10 kN, 1 in wide", "rows": COUPON_ROWS,
           "form": {"units": "mm-MPa", "filled_by": "A. Engineer", "own_source": "the team's datasheet"}}


def test_with_no_model_the_page_is_told_and_a_proposal_request_reads_nothing(monkeypatch):
    monkeypatch.setattr(app.state, "assistant", TemplateAssistant(), raising=False)
    assert client.get("/v1/workspace/assistant").json() == {"proposes": False, "provider": None, "model": None, "checked": None, "stages": False, "plates_on_model": False, "start_on_model": False, "readings": False, "repair_readings": False}
    body = client.post("/v1/workspace/proposals", json=REQUEST).json()
    assert body["writer"] == "template" and body["proposals"] == [] and body["model"] is None and body["reason"] is None


def test_the_endpoint_returns_what_the_guard_keeps_and_the_model_saw_no_name_or_source(monkeypatch):
    answer = {"proposals": [proposal("length", "250", "mm", "250 mm long"), proposal("force", "10", "kN", "pulled to 10 kN"),
                            proposal("width", "1", "in", "1 in wide"), proposal("width", "25", "mm", "25 mm wide")], "conditions": [], "question": None}
    stub = StubClient(json.dumps(answer))
    monkeypatch.setattr(app.state, "assistant", ClaudeAssistant("claude-opus-5-5", client=stub), raising=False)
    assert client.get("/v1/workspace/assistant").json() == {"proposes": True, "provider": "anthropic", "model": "claude-opus-5-5", "checked": True, "stages": False, "plates_on_model": False, "start_on_model": False, "readings": False, "repair_readings": False}
    body = client.post("/v1/workspace/proposals", json=REQUEST).json()
    assert body["writer"] == "anthropic" and body["model"] == "claude-opus-5-5"
    # "1 in wide" on a coupon in mm is converted by the engine's constants (ADR-0061 amendment 2); "25 mm wide" is not in the message
    assert [(p["key"], p["value"], p["unit"]) for p in body["proposals"]] == [("length", "250", "mm"), ("force", "10000", "N"), ("width", "25.4", "mm")]
    assert [d["key"] for d in body["dropped"]] == ["width"] and body["unread"] == []
    said = {**answer, "proposals": [], "unread": [{"quote": "1 in wide", "reason": "not_offered"}, {"quote": "a 2 m span", "reason": "not_offered"}]}
    monkeypatch.setattr(app.state, "assistant", ClaudeAssistant("claude-opus-5-5", client=StubClient(json.dumps(said))), raising=False)
    nothing = client.post("/v1/workspace/proposals", json=REQUEST).json()
    assert nothing["proposals"] == [] and nothing["unread"] == [{"quote": "1 in wide", "reason": "not_offered"}]  # the second is not in the message
    seen = json.loads(stub.calls[0]["messages"][0]["content"])
    assert seen["form"] == {"units": "mm-MPa"} and seen["message"] == REQUEST["message"] and [r["key"] for r in seen["rows"]] == [r["key"] for r in COUPON_ROWS]
    assert "A. Engineer" not in stub.calls[0]["messages"][0]["content"] and "datasheet" not in stub.calls[0]["messages"][0]["content"]


@pytest.mark.parametrize("change, where", [
    ({"rows": [{"key": "length", "label": "Length", "kind": "number", "unit": "furlong"}]}, "unit"),
    ({"rows": [{"key": "test", "label": "Test", "kind": "choice"}]}, "lists its choices"),
    ({"rows": [{"key": "length", "label": "Length", "kind": "number", "unit": "mm", "dimension": "length"}]}, "not both"),
    ({"rows": COUPON_ROWS + [COUPON_ROWS[0]]}, "offered once"),
    ({"message": ""}, "message"),
    ({"product": "plate"}, "product"),
])
def test_a_malformed_offer_is_refused(change, where, monkeypatch):
    monkeypatch.setattr(app.state, "assistant", TemplateAssistant(), raising=False)
    answer = client.post("/v1/workspace/proposals", json={**REQUEST, **change})
    assert answer.status_code == 422 and where in json.dumps(answer.json())
    assert TestClient(app).post("/v1/workspace/proposals", json=REQUEST).status_code == 422  # the actor is required


@pytest.fixture
def recording(empty_runs, monkeypatch):
    monkeypatch.setenv(RECORDING_VARIABLE, "on")
    monkeypatch.setenv(DATABASE_VARIABLE, TEST_URL)
    with TestClient(app, headers={"X-Anisotropy-Actor": "studio"}) as recorded:
        yield recorded


@needs_test_database
def test_a_reading_is_recorded_with_the_model_that_read_it(recording, monkeypatch):
    monkeypatch.setattr(app.state, "assistant", ClaudeAssistant("claude-opus-5-5", client=StubClient(json.dumps(ANSWER))), raising=False)
    body = recording.post("/v1/workspace/proposals", json={**REQUEST, "message": "a 250 mm long strip"}).json()
    run = recording.get(f"/v1/runs/{body['run_id']}").json()
    assert run["endpoint"] == "/v1/workspace/proposals" and run["inputs"]["message"] == "a 250 mm long strip"
    assert run["llm_provider"] == "anthropic" and run["llm_model_version"] == "claude-opus-5-5"
    assert run["response"]["proposals"][0]["value"] == "250"


def test_a_sentence_s_layup_keeps_the_repeat_written_below_the_line():
    from anisotropy_api.written_layup import layup_written, layups_in
    assert layups_in("The skin is [+45/-45]_2s, 0.125 mm plies") == [[45, -45, 45, -45, -45, 45, -45, 45]]
    assert layup_written("[+45/-45]", "The skin is [+45/-45]_2s", "skin.layup") is not None  # a plan that drops the repeat is not the sentence's
    assert layups_in("The skin is [45/-45]^2 and its plies are 0.125 mm") == []
