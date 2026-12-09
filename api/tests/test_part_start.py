"""The start of a part stated in words (ADR-0206 amendment 1): a whole problem with no file read by one call to the model for its
shape alone, a flat panel and its round holes; the checks that keep the steps or refuse them; and the route, which keeps the plan with
the plans, with no project, and holds it to a part the fea package can draw. A scripted client plays the model, as
api/tests/test_planner.py does; nothing here calls one. The statements are made up."""

import json
import os
from pathlib import Path

import pytest
from sqlalchemy import text

from anisotropy_api import part_start, specialists, tool_list
from anisotropy_api.main import PART_NOT_DRAWN, PART_STARTS, app

from conftest import needs_test_database
from test_planner import calls, planning, scripted  # noqa: F401  (the fixture)

PANEL = ("A flat laminate panel 320 mm long and 48 mm wide with a 8 mm diameter hole at its centre, layup [45/0/-45/90]s of IM7/8552 "
         "plies 0.125 mm thick, clamped at one end and pulled with 12 kN at the other. Report the peak stress at the hole.")
INCHES = "a plate 12 in by 3 in with a 0.25 in hole 1.5 in across the width and 4 in along the length, [0/90]4s, pull it with 2000 lbf"
WING = "a 5 m wing with a carbon skin, check it at 4 g"


FIXTURES = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "planner"


def contract(name: str, body: dict) -> None:
    """The contract with the page (`tests/fixtures/planner/part-start-*.json`, read by tests/part-start.test.ts and the browser's test):
    the answer carries the fixture's keys and its steps' tools and changes; ANISOTROPY_WRITE_PLANNER_FIXTURES=1 writes it from the answer."""
    path = FIXTURES / f"{name}.json"
    if os.environ.get("ANISOTROPY_WRITE_PLANNER_FIXTURES") == "1":
        path.write_text(json.dumps(body, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    kept = json.loads(path.read_text(encoding="utf-8"))
    assert set(kept) == set(body)
    assert (kept["kind"], kept["state"], kept["ask"], kept["question"]) == (body["kind"], body["state"], body["ask"], body["question"])
    assert [(s["tool"], s["line"], s["change"]) for s in kept["steps"]] == [(s["tool"], s["line"], s["change"]) for s in body["steps"]]


def args(**given):
    """A step's arguments as the schema has the model write them: every one, null where the tool takes none."""
    return {name: given.get(name) for name in part_start.ARGS}


def step(tool: str, quote: str, **given):
    return {"tool": tool, "args": args(**given), "quote": quote}


def started(*steps, question=None, unread=()):
    return {"steps": list(steps), "question": question, "unread": list(unread)}


PANEL_GOOD = started(step("panel", "panel 320 mm long and 48 mm wide", length="320", length_unit="mm", width="48", width_unit="mm"),
                     step("hole", "8 mm diameter hole at its centre", diameter="8", diameter_unit="mm", centred=True))
INCHES_GOOD = started(step("panel", "a plate 12 in by 3 in", length="12", length_unit="in", width="3", width_unit="in"),
                      step("hole", "0.25 in hole 1.5 in across the width and 4 in along the length", diameter="0.25", diameter_unit="in",
                           centred=False, across="1.5", across_unit="in", along="4", along_unit="in"))


def test_the_planner_is_a_file_with_its_own_door_and_the_cad_agents_two_steps():
    spec = part_start.SPECIALIST
    assert (spec.name, spec.door, spec.kinds, spec.agents, spec.tools) == ("part-start", "start", ("part",), ("cad",), ("panel", "hole"))
    assert part_start.TOOLS == ("panel", "hole") and spec.owners() == {"panel": "cad", "hole": "cad"}
    assert [t.id for t in tool_list.offered("start")] == ["start.panel", "start.hole"]
    assert all(t.fits == ("part",) and t.kind == "changes" and t.route is None for t in tool_list.offered("start"))
    words = spec.instructions
    assert "template" not in words.lower() and "never choose a size or a place" in words
    assert "part-start" in specialists.names()


def test_the_model_sees_the_statement_whole_the_two_tools_and_no_kind_of_project():
    view = part_start.start_view(PANEL)
    assert view["statement"] == PANEL and list(view["tools"]) == ["panel", "hole"] and set(view) == {"statement", "tools", "after"}
    assert "coupon" not in json.dumps(view["tools"]).lower().replace("coupon or laminate", "")
    schema = part_start.start_schema()
    assert schema["properties"]["steps"]["items"]["properties"]["tool"]["enum"] == ["panel", "hole"]
    assert set(schema["properties"]["steps"]["items"]["properties"]["args"]["required"]) == set(part_start.ARGS)
    again = part_start.start_view(PANEL, {"plan": PANEL_GOOD, "reasons": ["a reason"]})
    assert again["refused"] == {"steps": PANEL_GOOD, "reasons": ["a reason"]}


def test_a_panel_with_a_hole_at_its_centre_is_one_description_and_the_statement_goes_on_whole():
    checked = part_start.check_start(PANEL_GOOD, PANEL)
    assert checked.ok and checked.question is None
    panel, hole, carry = checked.steps
    description = panel["change"]["description"]
    assert description == {"schema": "anisotropy.drawn-part.v1", "panel": {"length_mm": 320, "width_mm": 48},
                           "holes": [{"diameter_mm": 8, "at_mm": [24, 160]}]}, "the centre is half the width and half the length, by code"
    assert panel["change"]["sha256"] == part_start.description_digest(description)
    assert (panel["tool"], panel["role"], panel["line"]) == ("panel", "Geometry", "Draw a flat panel 320 mm long and 48 mm wide")
    assert hole["line"] == "With a round hole 8 mm across, at its centre" and hole["change"] == {"hole": description["holes"][0], "centred": True}
    assert carry["tool"] == "carry" and carry["role"] == "Setup" and carry["change"]["words"] == PANEL, "nothing of the statement is dropped"
    assert carry["change"]["placed"] == ["panel 320 mm long and 48 mm wide", "8 mm diameter hole at its centre"]


def test_inches_become_millimetres_exactly_by_the_table_and_a_stated_place_is_kept():
    checked = part_start.check_start(INCHES_GOOD, INCHES)
    assert checked.ok, checked.reasons
    description = checked.steps[0]["change"]["description"]
    assert description["panel"] == {"length_mm": 304.8, "width_mm": 76.2}
    assert description["holes"] == [{"diameter_mm": 6.35, "at_mm": [38.1, 101.6]}]
    assert checked.steps[0]["line"] == "Draw a flat panel 12 in (304.8 mm) long and 3 in (76.2 mm) wide", "as written, with the size drawn beside it"
    assert checked.steps[1]["line"] == ("With a round hole 0.25 in (6.35 mm) across, 1.5 in (38.1 mm) across the width and 4 in (101.6 mm) "
                                        "along the length")


def test_a_hole_with_no_place_is_asked_back_by_the_server_and_never_placed():
    no_place = started(PANEL_GOOD["steps"][0], step("hole", "8 mm diameter hole", diameter="8", diameter_unit="mm", centred=False))
    checked = part_start.check_start(no_place, PANEL)
    assert checked.ok and not checked.steps
    assert checked.question == ("Where is the hole of “8 mm diameter hole”: at the centre of the panel, or how far across the width "
                                "and along the length?")
    half = started(PANEL_GOOD["steps"][0], step("hole", "8 mm diameter hole", diameter="8", diameter_unit="mm", centred=False, along="48", along_unit="mm"))
    assert part_start.check_start(half, PANEL).question is not None, "one distance alone is no place"


@pytest.mark.parametrize("raw, says", [
    (started(step("panel", "panel 320 mm long and 48 mm wide", length="325", length_unit="mm", width="48", width_unit="mm")), "325 is not a number the sentence writes"),
    (started(step("panel", "panel 320 mm long and 48 mm wide", length="320", width="48", width_unit="mm")), "has no unit of length written beside it"),
    (started(step("panel", "panel 320 mm long and 48 mm wide", length="320", length_unit="kN", width="48", width_unit="mm")), "has no unit of length"),
    (started(step("panel", "panel 320 mm long and 48 mm wide", length="320", length_unit="in", width="48", width_unit="mm")), "the unit 'in' of its length is not written in its quote"),
    (started(step("panel", "panel 320", length="320", length_unit="mm", width="48", width_unit="mm")), "is not written in its quote"),
    (started(step("panel", "a panel of 320 by 48", length="320", length_unit="mm", width="48", width_unit="mm")), "quote is not words of the sentence"),
    (started(step("panel", "panel 320 mm long and 48 mm wide", length="320 48", length_unit="mm", width="48", width_unit="mm")), "is not one number"),
    (started(step("hole", "8 mm diameter hole at its centre", diameter="8", diameter_unit="mm", centred=True)), "no panel for it to be in"),
    (started(PANEL_GOOD["steps"][0], PANEL_GOOD["steps"][0]), "more than one panel"),
    (started(PANEL_GOOD["steps"][0], step("hole", "8 mm diameter hole at its centre", diameter="8", diameter_unit="mm", centred=True, across="48",
                                          across_unit="mm")), "centred and gives a place as well"),
    (started(), "the plan has no step and asks no question"),
    (started({"tool": "wing", "args": args(), "quote": "panel"}), "not a tool on offer"),
    (started(question="Is the panel 400 mm long?"), "400"),
])
def test_steps_that_are_not_the_statements_own_are_refused_with_the_reason(raw, says):
    checked = part_start.check_start(raw, PANEL)
    assert not checked.ok and not checked.steps and any(says in reason for reason in checked.reasons), checked.reasons


def test_a_shape_that_is_no_flat_panel_is_listed_as_not_read_and_no_part_is_stated():
    raw = started(unread=[{"quote": "a 5 m wing", "reason": "not_offered"}])
    checked = part_start.check_start(raw, WING)
    assert not checked.ok and checked.reasons == ["no step on offer does what the sentence asks"]
    assert checked.unread == [{"quote": "a 5 m wing", "reason": "not_offered"}]


def test_a_question_the_model_asks_stands_alone_and_writes_no_number_of_its_own():
    asked = started(PANEL_GOOD["steps"][0], question="Is 320 mm the length or the width?")
    checked = part_start.check_start(asked, PANEL)
    assert checked.ok and checked.question == "Is 320 mm the length or the width?" and not checked.steps


def test_what_the_fea_package_cannot_draw_is_a_reason_in_its_words():
    seen = []

    def draw(description):
        seen.append(description)
        return "The hole, 8 mm across at 24 mm across the width and 160 mm along the length, does not lie inside the panel."

    checked = part_start.check_start(PANEL_GOOD, PANEL, draw)
    assert seen == [{"schema": "anisotropy.drawn-part.v1", "panel": {"length_mm": 320, "width_mm": 48}, "holes": [{"diameter_mm": 8, "at_mm": [24, 160]}]}]
    assert checked.reasons == ["the part cannot be drawn: The hole, 8 mm across at 24 mm across the width and 160 mm along the length, "
                               "does not lie inside the panel"] and not checked.steps
    assert part_start.check_start(PANEL_GOOD, PANEL, lambda description: None).ok


# ------------------------------------------------------------------------------------------------- the route

def drawer(monkeypatch, answer=None, seen=None):
    def make(request):
        def draw(description):
            if seen is not None:
                seen.append(description)
            return answer
        return draw
    monkeypatch.setattr("anisotropy_api.main._part_drawer", make)


@needs_test_database
def test_a_start_is_proposed_kept_as_a_draft_with_no_project_drawn_once_and_its_call_kept(planning, monkeypatch):
    model = scripted(monkeypatch, PANEL_GOOD)
    seen = []
    drawer(monkeypatch, seen=seen)
    asked = planning.client.post(PART_STARTS, json={"ask": PANEL})
    assert asked.status_code == 200, asked.text
    body = asked.json()
    assert (body["kind"], body["state"], body["project"]) == ("draft", "proposed", None) and body["base"] == part_start.base_digest()
    assert [s["tool"] for s in body["steps"]] == ["panel", "hole", "carry"] and body["steps"][2]["change"]["words"] == PANEL
    assert seen == [body["steps"][0]["change"]["description"]], "held to a part that can be drawn, once"
    contract("part-start-proposed", body)
    (asked,) = model.asked
    system = asked["system"][0]["text"] if isinstance(asked["system"], list) else asked["system"]
    assert system == part_start.SPECIALIST.instructions
    assert [c.feature for c in calls(planning.engine)] == ["plan_steps"]
    with planning.engine.connect() as connection:
        row = connection.execute(text("SELECT kind, project_id, state, planner, planner_version, agents FROM agent_plans")).one()
    assert tuple(row) == ("draft", None, "proposed", *part_start.SPECIALIST.record().values())


@needs_test_database
def test_a_part_that_cannot_be_drawn_twice_is_refused_in_the_drawers_words_and_a_wing_is_not_stated(planning, monkeypatch):
    scripted(monkeypatch, PANEL_GOOD, PANEL_GOOD)
    drawer(monkeypatch, answer="The hole does not lie inside the panel.")
    body = planning.client.post(PART_STARTS, json={"ask": PANEL}).json()
    assert body["state"] == "refused" and "the part cannot be drawn: The hole does not lie inside the panel" in body["reason"]
    scripted(monkeypatch, started(unread=[{"quote": "a 5 m wing", "reason": "not_offered"}]), started(unread=[{"quote": "a 5 m wing", "reason": "not_offered"}]))
    body = planning.client.post(PART_STARTS, json={"ask": WING}).json()
    assert body["state"] == "refused" and body["unread"] == [{"quote": "a 5 m wing", "reason": "not_offered"}] and not body["steps"]


@needs_test_database
def test_with_no_way_to_draw_here_the_route_says_so_and_keeps_no_plan(planning, monkeypatch):
    from fastapi import HTTPException

    scripted(monkeypatch, PANEL_GOOD)

    def make(request):
        def draw(description):
            raise HTTPException(status_code=503, detail=PART_NOT_DRAWN)
        return draw
    monkeypatch.setattr("anisotropy_api.main._part_drawer", make)
    asked = planning.client.post(PART_STARTS, json={"ask": PANEL})
    assert asked.status_code == 503 and asked.json()["detail"] == PART_NOT_DRAWN
    assert app.url_path_for("start_a_part") == PART_STARTS
