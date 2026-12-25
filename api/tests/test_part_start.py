"""The start of a part stated in words (ADR-0206 amendment 1): a whole problem with no file read by one call to the model for its
shape alone, a flat panel and its round holes; the checks that keep the steps or refuse them; and the route, which keeps the plan with
the plans, with no project, and holds it to a part the fea package can draw. A scripted client plays the model, as
api/tests/test_planner.py does; nothing here calls one. The statements are made up."""

import json
import os
from pathlib import Path

import pytest
from sqlalchemy import text

from anisotropy_api import part_start, rebuilt_part, specialists, tool_list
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
    assert (spec.name, spec.door, spec.kinds, spec.agents, spec.tools) == ("part-start", "start", ("part",), ("cad",), ("panel", "hole", "use_design", "change_size"))
    # the two steps every statement is shown; `use_design` is the third, shown only with designs found (ADR-0215)
    assert part_start.TOOLS == ("panel", "hole") and spec.owners() == {"panel": "cad", "hole": "cad", "use_design": "cad", "change_size": "cad"}
    assert [t.id for t in tool_list.offered("start")] == ["start.panel", "start.hole", "start.use_design", "start.change_size"]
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


# ------------------------------------------------------------------------------------------- a part the library holds a design of (ADR-0215)

from anisotropy_api import design_library  # noqa: E402

RIB = ("Create a composite UAV wing rib with a 450 mm chord, three lightening holes of 1 in diameter and interfaces for two spars, "
       "8 plies of IM7/8552, clamped at the front spar with 200 N on the rear spar.")
RIB_DESIGN = design_library.design("flat-wing-rib")
FOUND = [{"design": RIB_DESIGN["id"], "name": RIB_DESIGN["name"], "kind": RIB_DESIGN["kind"], "words": RIB_DESIGN["words"], "why": ["its words"],
          "score": 0.9, "yours": False, "sizes": [{key: size[key] for key in ("name", "role", "value", "unit")} for size in RIB_DESIGN["sizes"]]}]
SHOWN = part_start.shown_designs(FOUND)
RECIPES = {RIB_DESIGN["id"]: RIB_DESIGN["recipe"]}


def size(name, value, unit, quote):
    return {"name": name, "value": value, "unit": unit, "quote": quote}


def using(*sizes, design="flat-wing-rib", quote="wing rib", more=()):
    return {"steps": [{"tool": "use_design", "args": {**args(), "design": design, "sizes": list(sizes)}, "quote": quote}, *more], "question": None, "unread": []}


RIB_GOOD = using(size("chord_mm", "450", "mm", "450 mm chord"), size("hole_count", "three", None, "three lightening holes of 1 in diameter"),
                 size("hole_d_mm", "1", "in", "three lightening holes of 1 in diameter"))


def test_with_designs_found_the_model_is_shown_them_and_the_step_that_uses_one_and_without_them_what_it_was_shown_before():
    plain = part_start.start_view(RIB)
    assert list(plain["tools"]) == ["panel", "hole"] and set(plain) == {"statement", "tools", "after"}, "no design found: exactly as before designs"
    assert part_start.start_view(RIB, None, []) == plain and part_start.start_schema(False) == part_start.start_schema()
    view = part_start.start_view(RIB, None, SHOWN)
    assert list(view["tools"]) == ["panel", "hole", "use_design"] and set(view) == {"statement", "tools", "after", "designs", "designs_rule"}
    (shown,) = view["designs"]
    assert (shown["design"], shown["name"], shown["is"]) == ("flat-wing-rib", RIB_DESIGN["name"], RIB_DESIGN["words"])
    assert shown["sizes"][0] == {"name": "chord_mm", "is": RIB_DESIGN["sizes"][0]["role"], "value": 450, "unit": "mm"}
    assert "recipe" not in json.dumps(view) and "moves" not in json.dumps(view), "the design's description is code's, never the model's"
    schema = part_start.start_schema(True)["properties"]["steps"]["items"]["properties"]
    assert schema["tool"]["enum"] == ["panel", "hole", "use_design"] and set(schema["args"]["required"]) == {*part_start.ARGS, "design", "sizes"}
    assert len(part_start.shown_designs(FOUND * 5)) == 3


def test_a_design_used_is_its_description_at_the_statements_sizes_with_where_each_size_came_from():
    drawn = []
    checked = part_start.check_start(RIB_GOOD, RIB, lambda description: drawn.append(description), SHOWN, RECIPES)
    assert checked.ok, checked.reasons
    design, carry = checked.steps
    change = design["change"]
    description = change["description"]
    assert drawn == [description] and description["schema"] == "anisotropy.drawn-part.v2" and description["moves"] == RIB_DESIGN["recipe"]["moves"]
    # the sizes the statement gave, an inch to millimetres by the table and a count from its word; the rest as the design has them
    assert description["sizes"] == {**RIB_DESIGN["recipe"]["sizes"], "chord_mm": 450, "hole_count": 3, "hole_d_mm": 25.4}
    assert RIB_DESIGN["recipe"]["sizes"]["hole_d_mm"] == 30, "the library's own description is not changed by a plan"
    assert change["sha256"] == part_start.description_digest(description)
    assert change["design"] == {"id": "flat-wing-rib", "sizes": description["sizes"]}
    assert change["sources"]["chord_mm"] == {"source": "said", "quote": "450 mm chord"}
    assert change["sources"]["hole_d_mm"] == {"source": "said", "quote": "three lightening holes of 1 in diameter"}
    assert change["sources"]["spar_d_mm"] == {"source": "agent", "quote": None}
    assert change["proposed"] == [name for name in description["sizes"] if name not in ("chord_mm", "hole_count", "hole_d_mm")]
    assert design["tool"] == "use_design" and design["role"] == "Geometry" and design["quote"] == "wing rib"
    assert design["line"].startswith(f"Start from the library's {RIB_DESIGN['name']}, with ") and "450 mm" in design["line"] and "25.4 mm" in design["line"]
    assert design["line"].endswith(f"{len(change['proposed'])} of its sizes you did not give stay as the design has them, as proposals")
    assert carry["tool"] == "carry" and carry["change"]["words"] == RIB
    assert carry["change"]["placed"] == ["450 mm chord", "three lightening holes of 1 in diameter", "three lightening holes of 1 in diameter"]


NACA_STATEMENT = "Create a composite UAV wing rib, NACA 2412, with a 450 mm chord and interfaces for two spars."


@pytest.mark.parametrize("shares, sizes", [
    ((("camber_percent", "2"), ("camber_position_percent", "40"), ("thickness_percent", "12")), {"camber_percent": 2, "camber_position_percent": 40, "thickness_percent": 12}),
    ((("camber_percent", "2"), ("camber_position_percent", "40")), {"camber_percent": 2, "camber_position_percent": 40}),  # 12 is the design's own
])
def test_a_naca_airfoil_named_by_its_digits_gives_the_library_ribs_three_shares_of_its_chord(shares, sizes):
    # ADR-0215 amendment 4: the rib's airfoil is three sizes in percent of the chord, and a designation the statement writes gives them
    raw = using(size("chord_mm", "450", "mm", "450 mm chord"), *(size(name, value, None, "NACA 2412") for name, value in shares))
    drawn = []
    checked = part_start.check_start(raw, NACA_STATEMENT, lambda description: drawn.append(description), SHOWN, RECIPES)
    assert checked.ok, checked.reasons
    change = checked.steps[0]["change"]
    assert change["description"]["sizes"] == {**RIB_DESIGN["recipe"]["sizes"], "chord_mm": 450, **sizes} and drawn == [change["description"]]
    assert change["sources"]["camber_percent"] == {"source": "said", "quote": "NACA 2412"}
    assert " 2 %" in checked.steps[0]["line"] and " 40 %" in checked.steps[0]["line"], "a share is said in percent"


@pytest.mark.parametrize("raw, says", [
    (using(size("camber_percent", "4", None, "NACA 2412")), "4 is not a number the sentence writes"),  # not the designation's digit
    (using(size("camber_percent", "2412", None, "NACA 2412")), "the size camber_percent is a share of the chord from 0 to 100 %, not 2412 %"),
    (using(size("chord_mm", "450", "mm", "450 mm chord")), None),  # the designation given to no share is no number of a size: unread, not refused
    (using(size("camber_percent", "2", None, "NACA 2412"), size("thickness_percent", "12", None, "450 mm chord")), "12 is not a number the sentence writes"),
])
def test_a_naca_share_the_designation_does_not_give_is_refused(raw, says):
    checked = part_start.check_start(raw, NACA_STATEMENT, None, SHOWN, RECIPES)
    if says is None:
        assert checked.ok, checked.reasons
    else:
        assert not checked.ok and any(says in reason for reason in checked.reasons), checked.reasons


@pytest.mark.parametrize("raw, says", [
    (using(design="tube-spar"), "the design 'tube-spar' is not one of the designs shown"),
    (using(quote="aircraft rib"), "the use_design step's quote its quote is not words of the sentence"),
    (using(size("span_mm", "450", "mm", "450 mm chord")), "'span_mm' is not a named size of the design"),
    (using(size("chord_mm", "450", "mm", "450 mm chord"), size("chord_mm", "450", "mm", "450 mm chord")), "the size chord_mm is given twice"),
    (using(size("chord_mm", "460", "mm", "450 mm chord")), "460 is not a number the sentence writes"),
    (using(size("chord_mm", "450", "cm", "450 mm chord")), "the unit 'cm' of its chord_mm is not written in its quote"),
    (using(size("chord_mm", "450", None, "450 mm chord")), "has no unit of length written beside it"),
    (using(size("hole_count", "1", None, "three lightening holes of 1 in diameter")), "writes 1 only as a length"),
    (using(size("hole_count", "8", None, "8 plies")), None),  # a number of the statement that is no size of the shape: code cannot know; the drawing or the engineer says
    (using(size("hole_d_mm", "1", "in", "three lightening holes of 1 in diameter"), more=[PANEL_GOOD["steps"][0]]), "use_design stands alone"),
])
def test_a_design_step_that_is_not_the_statements_own_is_refused_with_the_reason(raw, says):
    checked = part_start.check_start(raw, RIB, None, SHOWN, RECIPES)
    if says is None:
        assert checked.ok
    else:
        assert not checked.ok and any(says in reason for reason in checked.reasons), checked.reasons


def test_a_number_a_sizes_quote_writes_is_never_left_out():
    # the quote writes a diameter and the step takes only the count from it: the diameter would be dropped, so the step is refused
    half = using(size("chord_mm", "450", "mm", "450 mm chord"), size("hole_count", "three", None, "three lightening holes of 1 in diameter"))
    checked = part_start.check_start(half, RIB, None, SHOWN, RECIPES)
    assert not checked.ok and "“three lightening holes of 1 in diameter” writes 1, which no size of the design takes" in checked.reasons[0]
    # quoting only the words of the count leaves nothing out
    narrow = using(size("chord_mm", "450", "mm", "450 mm chord"), size("hole_count", "three", None, "three lightening holes"))
    assert part_start.check_start(narrow, RIB, None, SHOWN, RECIPES).ok


def test_a_design_that_cannot_be_drawn_at_the_sizes_given_is_refused_in_the_drawers_words_and_panel_steps_still_work_beside_designs():
    checked = part_start.check_start(RIB_GOOD, RIB, lambda description: "The cutouts front-spar and lightening.1 meet.", SHOWN, RECIPES)
    assert checked.reasons == ["the part cannot be drawn at these sizes: The cutouts front-spar and lightening.1 meet"]
    # designs shown and none used: the shape is stated by its own sizes, as ever
    plain = part_start.check_start(PANEL_GOOD, PANEL, None, SHOWN, RECIPES)
    assert plain.ok and plain.steps[0]["change"]["description"]["schema"] == "anisotropy.drawn-part.v1"
    # a use_design step with no designs shown is no tool on offer
    assert "a step is not a tool on offer" in part_start.check_start(RIB_GOOD, RIB).reasons[0]


@needs_test_database
def test_the_route_shows_the_model_what_the_library_finds_for_the_statement_and_keeps_a_design_step_with_what_the_page_names(planning, monkeypatch):
    model = scripted(monkeypatch, RIB_GOOD)
    seen = []
    drawer(monkeypatch, seen=seen)
    asked = planning.client.post(PART_STARTS, json={"ask": RIB})
    assert asked.status_code == 200, asked.text
    body = asked.json()
    assert body["state"] == "proposed" and [s["tool"] for s in body["steps"]] == ["use_design", "carry"]
    change = body["steps"][0]["change"]
    assert seen == [change["description"]] and change["design"]["id"] == "flat-wing-rib" and change["design"]["sizes"]["hole_d_mm"] == 25.4
    assert change["shown"] == {"name": RIB_DESIGN["name"], "sizes": [{"name": s["name"], "role": s["role"], "unit": s["unit"]} for s in RIB_DESIGN["sizes"]]}
    (sent,) = model.asked
    shown = json.loads(sent["messages"][0]["content"] if isinstance(sent["messages"][0]["content"], str) else sent["messages"][0]["content"][0]["text"])
    assert [d["design"] for d in shown["designs"]][0] == "flat-wing-rib" and "use_design" in shown["tools"], "the library's own find, on the statement's words"
    # a plain panel names no design of the library: the model is shown exactly what it was shown before designs
    model = scripted(monkeypatch, PANEL_GOOD)
    assert planning.client.post(PART_STARTS, json={"ask": PANEL}).json()["state"] == "proposed"
    (sent,) = model.asked
    shown = json.loads(sent["messages"][0]["content"] if isinstance(sent["messages"][0]["content"], str) else sent["messages"][0]["content"][0]["text"])
    assert "designs" not in shown and list(shown["tools"]) == ["panel", "hole"]


@needs_test_database
def test_a_library_that_cannot_be_read_leaves_the_statement_stated_by_its_own_sizes(planning, monkeypatch):
    def broken(**_):
        raise ValueError("no")
    monkeypatch.setattr("anisotropy_api.design_find.find_designs", broken)
    model = scripted(monkeypatch, PANEL_GOOD)
    drawer(monkeypatch)
    assert planning.client.post(PART_STARTS, json={"ask": PANEL}).json()["state"] == "proposed"
    assert "designs" not in str(model.asked[0]["messages"])


def test_where_the_designs_own_lengths_do_not_fit_they_follow_the_largest_length_the_statement_gives_and_stay_proposals():
    statement = "A wing rib with a 300 mm chord and three lightening holes."
    raw = using(size("chord_mm", "300", "mm", "300 mm chord"), size("hole_count", "three", None, "three lightening holes"))
    drawn = []

    def draw(description):
        drawn.append(description["sizes"])
        return "The rear spar hole does not lie inside the rib." if description["sizes"]["rear_spar_at_mm"] > 250 else None

    checked = part_start.check_start(raw, statement, draw, SHOWN, RECIPES)
    assert checked.ok, checked.reasons
    sizes = checked.steps[0]["change"]["description"]["sizes"]
    own = RIB_DESIGN["recipe"]["sizes"]
    assert len(drawn) == 2 and drawn[0]["rear_spar_at_mm"] == own["rear_spar_at_mm"], "the design's own values are tried first"
    # only lengths follow: the airfoil's shares of its chord stay as the design has them (ADR-0215 amendment 4)
    assert sizes == {**own, "chord_mm": 300, "hole_count": 3,
                     **{name: round(own[name] * 300 / 450, 2) for name in own if name.endswith("_mm") and name != "chord_mm"}}
    assert sizes["thickness_percent"] == 12 and sizes["camber_percent"] == 0
    assert sizes["rear_spar_at_mm"] == 195 and sizes["hole_d_mm"] == 20
    change = checked.steps[0]["change"]
    assert change["design"]["sizes"] == sizes and change["sources"]["rear_spar_at_mm"] == {"source": "agent", "quote": None}
    assert "follow the chord, leading edge to trailing edge, along x in proportion" in checked.steps[0]["line"]
    # a statement that does not give the largest length, or a part that does not draw either way, is refused in the drawer's words
    small = using(size("hole_d_mm", "90", "mm", "90 mm holes"))
    refused = part_start.check_start(small, "A wing rib with 90 mm holes.", lambda d: "The holes meet.", SHOWN, RECIPES)
    assert refused.reasons == ["the part cannot be drawn at these sizes: The holes meet"]
    assert part_start.check_start(raw, statement, lambda d: "No.", SHOWN, RECIPES).reasons == ["the part cannot be drawn at these sizes: No"]


def test_the_schema_with_designs_stays_inside_what_structured_outputs_take():
    from anisotropy_api.part_planner import MOST_UNIONS

    def unions(node):
        if isinstance(node, dict):
            return (isinstance(node.get("type"), list) or "anyOf" in node) + sum(unions(v) for v in node.values())
        return sum(unions(v) for v in node) if isinstance(node, list) else 0
    assert unions(part_start.start_schema(True)) <= MOST_UNIONS


# ------------------------------------------------------------------------------------------- a named size of a drawn design changed (ADR-0215)
RIB_PART = part_start.part_shown(RIB_DESIGN, RIB_DESIGN["recipe"]["sizes"])


def resize(*changes):
    return {"steps": [{"tool": "change_size", "args": {"name": name, "value": value, "unit": unit, "how": how}, "quote": quote}
                      for name, value, unit, how, quote in changes], "question": None, "unread": []}


def test_a_size_change_is_shown_the_part_as_its_design_and_one_step_and_never_the_steps_that_state_a_new_shape():
    view = part_start.resize_view("Make the chord 500 mm.", RIB_PART)
    assert set(view) == {"statement", "part", "tools", "part_rule"} and list(view["tools"]) == ["change_size"]
    assert view["part"]["design"] == "flat-wing-rib" and view["part"]["sizes"][0] == {"name": "chord_mm", "is": RIB_DESIGN["sizes"][0]["role"], "value": 450, "unit": "mm"}
    assert part_start.resize_schema()["properties"]["steps"]["items"]["properties"]["tool"]["enum"] == ["change_size"]
    assert "change_size" not in part_start.start_view(RIB, None, SHOWN)["tools"] and "change_size" not in part_start.start_view(RIB)["tools"]


def test_sizes_are_set_grown_and_shrunk_as_the_sentence_writes_them_and_the_sum_is_done_by_code():
    sentence = "Move the rear spar back 20 mm, make it four lightening holes instead of three and the holes 0.25 in smaller."
    drawn = []
    raw = resize(("rear_spar_at_mm", "20", "mm", "more", "Move the rear spar back 20 mm"), ("hole_count", "four", None, "to", "four lightening holes instead of three"),
                 ("hole_d_mm", "0.25", "in", "less", "the holes 0.25 in smaller"))
    checked = part_start.check_resize(raw, sentence, RIB_PART, RIB_DESIGN["recipe"], lambda d: drawn.append(d))
    assert checked.ok, checked.reasons
    sizes = {"rear_spar_at_mm": 312.5, "hole_count": 4, "hole_d_mm": 23.65}
    assert [s["tool"] for s in checked.steps] == ["change_size"] * 3 and [s["role"] for s in checked.steps] == ["Geometry"] * 3
    first = checked.steps[0]["change"]
    assert (first["size"], first["was"], first["becomes"]) == ("rear_spar_at_mm", 292.5, 312.5)
    assert all(s["change"]["sizes"] == sizes for s in checked.steps)
    assert first["from"] == RIB_DESIGN["recipe"] and first["description"]["sizes"] == {**RIB_DESIGN["recipe"]["sizes"], **sizes} and drawn == [first["description"]]
    assert first["design"] == {"id": "flat-wing-rib", "sizes": first["description"]["sizes"]} and first["sha256"] == part_start.description_digest(first["description"])
    assert RIB_DESIGN["recipe"]["sizes"]["hole_count"] == 3, "the description the part was drawn from is not changed by a plan"
    assert checked.steps[0]["line"].startswith("Change the rear spar hole's centre from the leading edge from 292.5 mm to 312.5 mm")  # a size is named up to its first comma
    assert "from 3 to 4" in checked.steps[1]["line"] and checked.steps[1]["quote"] == "four lightening holes instead of three"


@pytest.mark.parametrize("raw, says", [
    (resize(("span_mm", "500", "mm", "to", "chord 500 mm")), "'span_mm' is not a named size of the Flat wing rib"),
    (resize(("chord_mm", "500", "mm", "to", "chord 500 mm"), ("chord_mm", "500", "mm", "to", "chord 500 mm")), "the size chord_mm is changed twice"),
    (resize(("chord_mm", "510", "mm", "to", "chord 500 mm")), "510 is not a number the sentence writes"),
    (resize(("chord_mm", "500", "in", "to", "chord 500 mm")), "the unit 'in' of its chord_mm is not written in its quote"),
    (resize(("chord_mm", "500", "mm", "to", "a longer chord")), "is not words of the sentence"),
    (resize(("chord_mm", "500", "mm", "by", "chord 500 mm")), "how is one of to, more, less"),
    (resize(("chord_mm", "500", "mm", "less", "chord 500 mm")), "the size chord_mm would be -50 mm, not a size"),
    (resize(("hole_count", "500", None, "to", "chord 500 mm")), "writes 500 only as a length"),
    (resize(("hole_count", "three", None, "to", "three holes")), "the size hole_count is 3 already"),
    (resize(("hole_count", "three", None, "less", "three holes")), "the size hole_count would be 0, not a whole number of 1 or more"),
    ({"steps": [], "question": None, "unread": []}, "the plan has no step and asks no question"),
    ({"steps": [{"tool": "panel", "args": {}, "quote": "chord 500 mm"}], "question": None, "unread": []}, "a step is not change_size with its arguments"),
])
def test_a_size_change_that_is_not_the_sentences_own_is_refused_with_the_reason(raw, says):
    checked = part_start.check_resize(raw, "Make the chord 500 mm with three holes.", RIB_PART, RIB_DESIGN["recipe"])
    assert not checked.ok and any(says in reason for reason in checked.reasons), checked.reasons


NACA_SIZES = {"chord_mm": 300.0, "camber_percent": 2.0, "camber_position_percent": 40.0, "thickness_percent": 12.0}
NACA_RIB = {"schema": "anisotropy.drawn-part.v2", "sizes": NACA_SIZES,
            "moves": [{"id": "rib", "move": "sheet", "outline": {"is": "airfoil", "chord_mm": {"size": "chord_mm"},
                                                                  "naca": {k: {"size": k} for k in rebuilt_part.NACA_SHARES}}}]}
NACA_PART = part_start.part_shown(rebuilt_part.rebuilt_design(list(NACA_SIZES)), NACA_SIZES)


@pytest.mark.parametrize("sentence, changes, becomes", [
    # a designation writes the three numbers its digits stand for; only those that differ are changed (ADR-0226 amendment 14)
    ("Make it a NACA 4415.", [("camber_percent", "4", None, "to", "NACA 4415"), ("thickness_percent", "15", None, "to", "NACA 4415")],
     {"camber_percent": 4, "thickness_percent": 15}),
    ("Change the airfoil to naca-0012", [("camber_percent", "0", None, "to", "naca-0012"), ("camber_position_percent", "0", None, "to", "naca-0012")],
     {"camber_percent": 0, "camber_position_percent": 0}),
    ("Make the rib 15 % thick.", [("thickness_percent", "15", None, "to", "15 % thick")], {"thickness_percent": 15}),
    ("Three percent thicker", [("thickness_percent", "3", None, "more", "Three percent thicker")], None),  # no digit written
])
def test_a_ribs_naca_airfoil_is_changed_by_its_digits_or_its_thickness_in_percent(sentence, changes, becomes):
    assert {s["name"]: s["unit"] for s in NACA_PART["sizes"]} == {"chord_mm": "mm", **dict.fromkeys(rebuilt_part.NACA_SHARES, "percent")}
    checked = part_start.check_resize(resize(*changes), sentence, NACA_PART, NACA_RIB)
    if becomes is None:  # a share is copied as the sentence writes it, in digits: asked again, never turned from words
        assert not checked.ok and "3 is not a number the sentence writes" in " ".join(checked.reasons)
        return
    assert checked.ok, checked.reasons
    assert checked.steps[-1]["change"]["sizes"] == becomes
    assert checked.steps[0]["line"].endswith("%; the part is drawn again and its setup carried over")


@pytest.mark.parametrize("sentence, change, says", [
    ("Make it a NACA 4415.", ("camber_position_percent", "40", None, "to", "NACA 4415"), "the size camber_position_percent is 40 already"),
    ("Make it a NACA 4415.", ("camber_percent", "5", None, "to", "NACA 4415"), "5 is not a number the sentence writes"),
    ("Make it a NACA 4415 or NACA 2415.", ("camber_percent", "4", None, "to", "NACA 4415 or NACA 2415"), "4 is not a number the sentence writes"),
    ("Make it 95 % thicker", ("thickness_percent", "95", None, "more", "95 % thicker"), "would be 107 %, not a share from 0 to 100 %"),
])
def test_a_naca_change_the_digits_do_not_give_is_refused(sentence, change, says):
    checked = part_start.check_resize(resize(change), sentence, NACA_PART, NACA_RIB)
    assert not checked.ok and any(says in reason for reason in checked.reasons), checked.reasons


def test_a_part_that_cannot_be_drawn_at_the_new_size_is_refused_in_the_drawers_words_and_a_change_no_size_makes_is_not_offered():
    raw = resize(("hole_d_mm", "90", "mm", "to", "holes 90 mm"))
    checked = part_start.check_resize(raw, "Make the holes 90 mm.", RIB_PART, RIB_DESIGN["recipe"], lambda d: "The cutouts cut the sheet into 3 pieces.")
    assert checked.reasons == ["the part cannot be drawn at these sizes: The cutouts cut the sheet into 3 pieces"]
    other = {"steps": [], "question": None, "unread": [{"quote": "a flange around the edge", "reason": "not_offered"}]}
    refused = part_start.check_resize(other, "Add a flange around the edge.", RIB_PART, RIB_DESIGN["recipe"])
    assert refused.reasons == ["no step on offer does what the sentence asks"] and refused.unread == [{"quote": "a flange around the edge", "reason": "not_offered"}]


# ------------------------------------------------------------------- a size fixed by a relation of values written (ADR-0207 amendment 1)
STRIP = ("A cantilever strip whose length is 30 times its thickness, 25 mm wide, plies [0/90]3s each 0.2 mm, with a hole at its "
         "centre whose diameter is 4 times the thickness. Clamp one end and hang 10 N on the other.")


def worked(name, relation, *inputs):
    return {"name": name, "relation": relation, "inputs": list(inputs)}


THICKNESS = worked("thickness", "whole", "[0/90]3s", "each 0.2 mm")
LENGTH = worked(None, "ratio", "length is 30 times its thickness", "@thickness")
DIAMETER = worked(None, "ratio", "diameter is 4 times the thickness", "@thickness")
STRIP_PANEL = step("panel", "strip whose length is 30 times its thickness, 25 mm wide", length="@length", width="25", width_unit="mm")
STRIP_HOLE = step("hole", "a hole at its centre whose diameter is 4 times the thickness", diameter="@diameter", centred=True)


def strip(*steps, derived=(THICKNESS, LENGTH, DIAMETER)):
    return {**started(*steps), "derived": list(derived)}


def test_a_size_fixed_by_a_relation_is_worked_out_by_code_and_each_step_shows_the_working_of_its_own_sizes():
    checked = part_start.check_start(strip(STRIP_PANEL, STRIP_HOLE), STRIP)
    assert checked.ok and checked.question is None, checked.reasons
    panel, hole, carry = checked.steps
    assert panel["change"]["description"] == {"schema": "anisotropy.drawn-part.v1", "panel": {"length_mm": 72, "width_mm": 25},
                                              "holes": [{"diameter_mm": 9.6, "at_mm": [12.5, 36]}]}
    thickness = "thickness = 12 × 0.2 mm = 2.4 mm, 12 plies counted in [0/90]3s"
    assert panel["line"] == f"Draw a flat panel 72 mm long and 25 mm wide ({thickness}; length = 30 × 2.4 mm = 72 mm)"
    assert hole["line"] == f"With a round hole 9.6 mm across, at its centre ({thickness}; diameter = 4 × 2.4 mm = 9.6 mm)"
    assert panel["derived"] == f"{thickness}; length = 30 × 2.4 mm = 72 mm"
    assert hole["derived"] == f"{thickness}; diameter = 4 × 2.4 mm = 9.6 mm"
    # every quote a worked value was read from is placed with the shape; the force is not
    assert carry["change"]["placed"] == ["strip whose length is 30 times its thickness, 25 mm wide",
                                         "a hole at its centre whose diameter is 4 times the thickness", "[0/90]3s", "each 0.2 mm",
                                         "length is 30 times its thickness", "diameter is 4 times the thickness"]
    plain = part_start.check_start(started(step("panel", "25 mm wide", length="25", length_unit="mm", width="25", width_unit="mm")), STRIP)
    assert plain.ok and "derived" not in plain.steps[0], "a step whose sizes are written takes no working"


@pytest.mark.parametrize("raw, says", [
    (strip(STRIP_PANEL, derived=()), "its length @length names no value worked out under derived"),
    (strip(step("panel", "strip whose length is 30 times its thickness, 25 mm wide", length="@length", length_unit="in", width="25",
                width_unit="mm"), derived=(THICKNESS, LENGTH)), "its length @length is worked out in mm: give its unit as null"),
    (strip(STRIP_PANEL, derived=(THICKNESS, LENGTH, DIAMETER)), "diameter is worked out under derived and no size of the shape takes it"),
    (strip(STRIP_PANEL, derived=(THICKNESS, worked("thickness", "whole", "[0/90]3s", "each 0.2 mm"), LENGTH)),
     "value 2 under derived is named thickness, as an earlier one is"),
    (strip(STRIP_PANEL, derived=(LENGTH, THICKNESS)), "value 1 under derived: the size names @thickness, and no line of that name is shown before it"),
    (strip(STRIP_PANEL, derived=(THICKNESS, worked(None, "ratio", "length is 30 times its thickness", "each 0.2 mm"))),
     "the words do not say whether 0.2 mm is length or thickness of length/thickness = 30: say which: state nothing and ask the engineer"),
    (strip(STRIP_PANEL, derived=(worked("thickness", "whole", "[0/90]3s", "each 0.25 mm"), LENGTH)), "the each's quote is not words of the sentence"),
    (strip(STRIP_PANEL, derived=(worked("thickness", "sum", "[0/90]3s", "each 0.2 mm"), LENGTH)), "'sum' is not a relation the values are derived by"),
    (strip(step("panel", "strip whose length is 30 times its thickness, 25 mm wide", length="@load", width="25", width_unit="mm"),
           derived=(worked("load", "percent", "10 N", "10 N"),)), "the percentage's quote writes 10 with no % after it"),
    ({**strip(STRIP_PANEL), "derived": "thickness = 2.4 mm"}, "derived lists the values worked out"),
])
def test_a_worked_value_that_is_not_the_statements_own_or_that_no_size_takes_is_refused_with_the_reason(raw, says):
    checked = part_start.check_start(raw, STRIP)
    assert not checked.ok and not checked.steps
    assert any(says in reason for reason in checked.reasons), checked.reasons


def test_a_worked_value_of_another_unit_is_no_size_and_a_design_takes_only_written_sizes():
    sentence = "A strip 300 mm long, 5 % of the length wide, loaded with 40 kN, 25 % of it at the tip."
    kn = {**started(step("panel", "A strip 300 mm long, 5 % of the length wide", length="300", length_unit="mm", width="@tip")),
          "derived": [worked("tip", "percent", "25 %", "40 kN")]}
    assert part_start.check_start(kn, sentence).reasons == ["the panel step: its width @tip is worked out in kN, which is no unit of length "
                                                            "(mm, cm, m or in)"]
    rib = {**RIB_GOOD, "derived": [worked("pitch", "share", "450 mm chord", "three lightening holes")]}
    assert part_start.check_start(rib, RIB, None, SHOWN, RECIPES).reasons[0].startswith("a design takes the sizes the statement writes")


def test_the_schema_holds_the_values_worked_out_beside_the_steps_within_what_structured_outputs_take():
    from schema_limits import MOST_OPTIONAL, MOST_UNIONS, optional, unions
    for designs in (False, True):
        schema = part_start.start_schema(designs)
        assert schema["required"] == ["derived", "steps", "question", "unread"]
        item = schema["properties"]["derived"]["items"]
        assert item["properties"]["relation"]["enum"] == ["ratio", "share", "whole", "percent"] and item["required"] == ["name", "relation", "inputs"]
        assert len(unions(schema)) <= MOST_UNIONS and len(optional(schema)) <= MOST_OPTIONAL
    assert "whole: a count of equal parts" in part_start.SPECIALIST.instructions and "'@length'" in part_start.SPECIALIST.instructions


# ------------------------------------------------------- a fraction of an inch, and a hole on the centreline (ADR-0206 amendment 29)
BAR = ("A tension bar 300 mm long and 40 mm wide with three 3/16 in holes on the centreline at 75, 150 and 225 mm from one end, "
       "and a 1-1/2 in hole 12 mm from one long edge at mid-length. Pull it with 4 kN.")
ROW = "three 3/16 in holes on the centreline at 75, 150 and 225 mm from one end"
SIDE = "a 1-1/2 in hole 12 mm from one long edge at mid-length"
BAR_PANEL = step("panel", "A tension bar 300 mm long and 40 mm wide", length="300", length_unit="mm", width="40", width_unit="mm")


def on_line(along):
    return step("hole", ROW, diameter="3/16", diameter_unit="in", centred=False, across="middle", along=along, along_unit="mm")


def test_a_fraction_of_an_inch_is_worked_out_exactly_and_a_hole_on_the_centreline_or_at_mid_length_is_placed_by_code():
    side = step("hole", SIDE, diameter="1-1/2", diameter_unit="in", centred=False, across="12", across_unit="mm", along="middle")
    checked = part_start.check_start(started(BAR_PANEL, on_line("75"), on_line("150"), on_line("225"), side), BAR)
    assert checked.ok, checked.reasons
    assert checked.steps[0]["change"]["description"]["holes"] == [
        {"diameter_mm": 4.7625, "at_mm": [20, 75]}, {"diameter_mm": 4.7625, "at_mm": [20, 150]}, {"diameter_mm": 4.7625, "at_mm": [20, 225]},
        {"diameter_mm": 38.1, "at_mm": [12, 150]}], "3/16 in and 1 1/2 in by the table; the middle is half the width or the length"
    assert checked.steps[1]["line"] == "With a round hole 3/16 in (4.7625 mm) across, at the middle of the width and 75 mm along the length"
    assert checked.steps[4]["line"] == "With a round hole 1-1/2 in (38.1 mm) across, 12 mm across the width and at the middle of the length"
    third = "A plate 100 mm long and 50 mm wide with a 1/3 in hole at its centre."
    hole = step("hole", "a 1/3 in hole at its centre", diameter="1/3", diameter_unit="in", centred=True)
    got = part_start.check_start(started(step("panel", "100 mm long and 50 mm wide", length="100", length_unit="mm", width="50",
                                              width_unit="mm"), hole), third)
    assert got.steps[0]["change"]["description"]["holes"][0]["diameter_mm"] == 8.46666666667, "one that does not end keeps 12 digits"


@pytest.mark.parametrize("raw, says", [
    (started(BAR_PANEL, step("hole", ROW, diameter="5/16", diameter_unit="in", centred=False, across="middle", along="75", along_unit="mm")),
     "its diameter '5/16' is not written so in the sentence"),
    (started(BAR_PANEL, step("hole", ROW, diameter="3/0", diameter_unit="in", centred=False, across="middle", along="75", along_unit="mm")),
     "its diameter '3/0' divides by zero"),
    (started(BAR_PANEL, step("hole", "3/16 in holes", diameter="3/16", diameter_unit="in", centred=False, across="middle", along="75",
                             along_unit="mm")), "its place across is the middle, and its quote says no centre, centreline or middle"),
    (started(BAR_PANEL, step("hole", ROW, diameter="3/16", diameter_unit="in", centred=False, across="middle", along="middle")),
     "a hole in the middle both ways is centred: give centred true"),
    (started(BAR_PANEL, step("hole", ROW, diameter="3/16", diameter_unit="in", centred=True, across="middle")),
     "it says the hole is centred and gives a place as well"),
])
def test_a_fraction_or_a_middle_that_is_not_the_statements_own_is_refused_with_the_reason(raw, says):
    checked = part_start.check_start(raw, BAR)
    assert not checked.ok and any(says in reason for reason in checked.reasons), checked.reasons


def test_the_hole_step_says_how_a_fraction_and_the_middle_are_given():
    words = part_start.TOOL_WORDS["hole"]
    assert "a fraction of an inch as written" in words and "across is middle" in words and "along is middle for one at mid-length" in words


def test_a_plans_line_names_a_size_up_to_its_first_comma_unless_two_sizes_would_then_read_the_same():
    about = {"chord_mm": {"is": "the chord, leading edge to trailing edge, along x"}, "depth_mm": {"is": "the depth of the web"},
             "pad_x_mm": {"is": "the pad's centre, along x"}, "pad_y_mm": {"is": "the pad's centre, along y"}}
    assert part_start.size_short("chord_mm", about) == "the chord" and part_start.size_short("depth_mm", about) == "the depth of the web"
    assert part_start.size_short("pad_x_mm", about) == "the pad's centre, along x", "two sizes would read the same: each keeps its whole role"


@pytest.mark.parametrize("question", [
    "How far does the bolted cover deflect at its centre under the pressure?",
    "How much does it flex in the middle?",
    "What is the largest stress in the panel?",
    "Does it buckle under the load?",
    "How much load does it carry before it comes apart?",
    "What is the largest force it takes?",
])
def test_a_question_back_that_asks_for_a_result_is_the_agents_work_and_is_refused(question):
    # the shape's planner asks only what the shape needs; a result is worked out once the part is drawn (ADR-0206 amendment 37)
    statement = "A flat access cover, 300 x 180 mm, bolted all round, under 3 kPa: how far does it bow at the middle? " + question
    checked = part_start.check_start(started(question=question), statement)
    assert not checked.ok and not checked.question and checked.said is None
    assert checked.reasons and checked.reasons[0].startswith("the question back asks for a result")
    resized = part_start.check_resize({"steps": [], "question": question, "unread": []}, "Make the chord 500 mm. " + question, RIB_PART,
                                      RIB_DESIGN["recipe"])
    assert not resized.ok and resized.reasons[0].startswith("the question back asks for a result")


def test_a_question_back_of_the_shape_stands_where_it_names_no_result():
    for question in ("Is 300 mm the length or the width?", "Is the 6 mm the hole's diameter or its radius?", "What is the bend radius?",
                     "Is the blade twisted along its span?", "Is it safe to read the 40 mm as the hole's spacing?",
                     "Is the 12 mm hole at the loaded end or at the held one?"):
        assert part_start.shape_question_reason(question) is None, question
