"""Every number a statement writes is placed or listed (ADR-0206 amendment 3): `account.not_placed` finds, from quotes alone, the
numbers a request's stages and their plans hold nowhere. Statements here are made up."""

import json
from decimal import Decimal
from pathlib import Path

import pytest

from anisotropy_api import account

ROOT = Path(__file__).resolve().parents[2]
PANEL_MAP = json.loads((ROOT / "tests" / "fixtures" / "part-page" / "skin-panel-surface.json").read_text(encoding="utf-8"))["read"]["map"]
STATEMENT = ("A flat panel 200 mm long and 80 mm wide with a 10 mm diameter hole, layup [45/0/-45/90]2s of IM7/8552 plies 0.125 mm thick, "
             "clamped at one end and pulled with 12 kN at the other. Then the same with [0/90]4s. Is the margin above 1.5?")


def test_a_number_no_quote_holds_is_listed_as_written_in_order_and_once():
    assert account.not_placed("pull it 1,200 N, then 1,200 N again and 50% more, 3 in from the edge", []) == ["1200 N", "50%", "3 in"]
    assert account.not_placed("pull it 12 kN at 30 degrees", ["pull it 12 kN"]) == ["30"]
    assert account.not_placed("pull it 12 kN", ["Pull it  12 kN"]) == [], "compared as the quote guard compares: case and spaces aside"


def test_a_number_written_with_its_power_of_ten_is_one_number_and_a_step_that_states_it_places_it():
    from decimal import Decimal
    said = "Brass 9.7e10 Pa, the strip 2.4E6 psi, the film 1e-4 m thick"
    assert account.not_placed(said, []) == ["9.7e10 Pa", "2.4e6 psi", "1e-4 m"], "listed whole, never as 9.7, 2.4 and 1"
    assert account.not_placed(said, [], [], [Decimal("97000000000"), Decimal("2400000"), Decimal("0.0001")]) == []
    assert account.not_placed("an e6 bolt and 3 enamel coats", []) == ["3"], "a letter e that writes no power is no part of a number"


def test_a_designations_digits_are_no_quantity_and_a_bracketed_layup_is_listed_whole():
    assert account.not_placed("IM7/8552 and AS4/3501-6 to ASTM D3039/D3039M-17, [0/45/-45/90]2s and [0/90]s", ["[0/90]s"]) == ["[0/45/-45/90]2s"]
    assert account.not_placed("T300 plies, 8 of them", []) == ["8"]


def test_a_length_that_is_a_size_of_the_part_is_the_parts_own_in_any_unit_of_length():
    sizes = account.part_lengths(PANEL_MAP)
    assert {Decimal("200.0"), Decimal("80.0"), Decimal("10.0")} <= set(sizes)
    left = account.not_placed(STATEMENT, [], sizes)
    assert left == ["[45/0/-45/90]2s", "0.125 mm", "12 kN", "[0/90]4s", "1.5"], "the panel's 200, 80 and 10 mm are the part's"
    assert account.not_placed("a panel 20 cm by 0.08 m, 7.874 in long, pulled 200 N", [], sizes) == ["200 N"], "by the unit: 200 N is no 200 mm"
    assert account.not_placed("a panel 200 long", [], sizes) == ["200"], "a number with no unit of length is no size"
    assert account.not_placed("a hole of 10 mm", []) == ["10 mm"], "with no part, nothing is the part's"


def test_a_request_holds_what_its_plans_steps_quote_and_list_and_what_waits_in_a_stage_not_planned_yet():
    planned = {"words": ["layup [45/0/-45/90]2s of IM7/8552 plies 0.125 mm thick", "pulled with 12 kN at the other"],
               "plan": {"state": "proposed", "steps": [{"quote": "layup [45/0/-45/90]2s of IM7/8552"}, {"quote": None}], "unread": [{"quote": "pulled with 12 kN"}]}}
    waiting = {"words": ["Is the margin above 1.5?"], "plan": None}
    spans = account.request_spans([planned, waiting])
    assert account.not_placed(STATEMENT, spans, account.part_lengths(PANEL_MAP)) == ["0.125 mm", "[0/90]4s"], (
        "the ply thickness the stage carried and no step took, and the second layup no stage carried")
    asking = {**planned, "plan": {"state": "question", "steps": [], "unread": []}}
    assert account.not_placed(STATEMENT, account.request_spans([asking, waiting]), account.part_lengths(PANEL_MAP)) == ["[0/90]4s"], (
        "while a plan asks, its stage's words wait for the answer")
    refused = {**planned, "plan": {"state": "refused", "steps": [], "unread": []}}
    assert account.not_placed(STATEMENT, account.request_spans([refused, waiting]), account.part_lengths(PANEL_MAP)) == ["[0/90]4s"], (
        "a refused plan says why beside the request; its stage's numbers are not 'used by no step' (ADR-0206 amendment 28)")


@pytest.mark.parametrize("statement, left", [
    ("Please report:\n1. the stress at the hole;\n2. the deflection at 3 mm;\n3. the margin.", ["3 mm"]),
    ("Please report: 1. the stress; 2. the deflection", []),
    ("1) make it 3 mm thick\n2) run it", ["3 mm"]),
    ("set the load: 5. Then run it", ["5"]),  # no list counts up from 5: a value
    ("Report:\n2. the stress", ["2"]),
])
def test_a_lists_markers_are_no_numbers_written(statement, left):
    """ADR-0206 amendment 28: the markers of a numbered request ("1.", "2)") count up from 1 and are no quantity; any other number is
    still listed when no step places it."""
    assert account.not_placed(statement, []) == left


def test_a_steps_quote_that_runs_over_two_of_its_stages_quotes_still_holds_both():
    spans = account.request_spans([{"words": ["pulled with 12 kN", "held at 3 edges"],
                                    "plan": {"state": "proposed", "steps": [{"quote": "pulled with 12 kN. held at 3 edges."}], "unread": []}}])
    assert account.not_placed("It is pulled with 12 kN and, as drawn, held at 3 edges.", spans) == []


def test_a_value_a_step_states_is_placed_though_no_quote_holds_it_as_written_or_in_another_unit_of_its_quantity():
    said = "A strap 0.04 in thick over three steps 0.4 in long. Steel 29 Msi. The load is 2500 lb/in, then 3 kN at 20 degrees."
    steps = [{"quote": "A strap 0.04 in thick over three steps 0.4 in long", "question": None,
              "line": "State the joint anew: the strap 29 Msi; steps 0.4 in long", "change": {"load": {"value": "2500", "unit": "lb/in"}, "force_N": 3000.0}}]
    values = account.step_values(steps)
    spans = account.request_spans([{"words": [said], "plan": {"state": "proposed", "steps": steps, "unread": []}}])
    assert account.not_placed(said, spans, (), values) == ["20"], "29 Msi in the line, 2500 in the change, 3 kN as 3000 N; 20 degrees nowhere"
    assert account.not_placed(said, [], (), values) == ["0.04 in", "20"], "0.4 in is in the line; 0.04 in was held by the quote alone"
    assert account.not_placed("pull it 12 kN", [], (), account.step_values([{"line": "Force: 12.5 kN", "change": None, "question": None}])) == ["12 kN"]
    assert account.request_values([{"words": [], "plan": None}]) == []


def test_a_number_written_as_approximate_is_placed_by_a_steps_value_of_its_quantity_within_a_tenth():
    """ADR-0206 amendment 3, as amended: a total thickness asked back as a layup, whose plies sum near it."""
    said = "The panel is about 6 mm thick and carries 2 kPa. 32 plies of 0.18 mm"
    layup = {"quote": "32 plies of 0.18 mm", "line": "Lay up", "change": {"action": "layup", "thickness_mm": 0.18, "angles": [0.0] * 32}}
    load = {"quote": "carries 2 kPa", "line": "A pressure", "change": {}}
    spans = [layup["quote"], load["quote"]]
    assert account.not_placed(said, spans, values=account.step_values([layup, load])) == []
    assert account.not_placed(said.replace("about ", ""), spans, values=account.step_values([layup, load])) == ["6 mm"], "an exact number is not"
    thin = {**layup, "change": {**layup["change"], "angles": [0.0] * 20}}
    assert account.not_placed(said, spans, values=account.step_values([thin, load])) == ["6 mm"], "3.6 mm is not about 6 mm"
    assert account.not_placed("roughly 0.25 in thick. 32 plies of 0.18 mm", [layup["quote"]], values=account.step_values([layup])) == [], "in any unit"
