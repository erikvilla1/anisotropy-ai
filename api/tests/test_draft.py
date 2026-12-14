"""The first draft from one sentence (ADR-0163): a sentence that describes a part read by one call to the model into the template it starts
from, its typed shape changes and the spans of the sentence that are FEA's; the checks that keep a draft or refuse it; and the route,
which keeps a draft with the plans, with no project, counted with the day's planned requests. The contract with the page is
`tests/fixtures/planner/draft-*.json`, written from these tests' answers with ANISOTROPY_WRITE_PLANNER_FIXTURES=1. A scripted client plays
the model, as api/tests/test_planner.py does; nothing here calls one."""

import dataclasses
import json
import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from anisotropy_api import access, draft
from anisotropy_api.main import app

from access_tokens import service_token
from conftest import needs_test_database
from test_planner import calls, planning, scripted  # noqa: F401  (the fixture)
from test_planner_kinds import contract

WING = "a 5 m wing, carbon skin, check it at 4 g"  # the plan's own example (the plan doc, "How the AI will feel inside"), at 5 m
COUPON = "a coupon 300 mm long and 30 mm wide, IM7/8552 [0/90]2s, pull it 1 mm and tell me if it holds"
REPAIR = "a flush repair of a 30 mm hole with 5 steps, then follow the bond at 300 N/mm"
OFFERED = draft.starts(plates=True)


def args(**given):
    """A step's arguments as the schema has the model write them: every one, null where the tool takes none."""
    return {name: given.get(name) for name in draft.ARGS}


def step(tool: str, quote: str, **given):
    return {"tool": tool, "args": args(**given), "quote": quote}


def drafted(template, *steps, fea=(), question=None, unread=()):
    return {"template": template, "steps": list(steps), "fea": list(fea), "question": question, "unread": list(unread)}


WING_GOOD = drafted("wing", step("set", "a 5 m wing", size="span", value="5", unit="m"), fea=["carbon skin", "check it at 4 g"])
COUPON_GOOD = drafted("coupon", step("set", "300 mm long", size="length", value="300", unit="mm"),
                      step("set", "30 mm wide", size="width", value="30", unit="mm"),
                      fea=["IM7/8552 [0/90]2s", "pull it 1 mm", "tell me if it holds"])
REPAIR_GOOD = drafted("repair", step("set", "a 30 mm hole", size="damage", value="30", unit="mm"),
                      step("set_steps", "with 5 steps", count="5"), fea=["follow the bond at 300 N/mm"])


def check(raw, sentence):
    return draft.check_draft(raw, sentence, OFFERED, every=True)


# ------------------------------------------------------------------------------------------------- what the model is shown

def test_a_problem_stated_whole_is_seen_and_drafted_whole():
    from test_planner import whole
    long = whole(WING)
    assert draft.draft_view(long, OFFERED, every=True)["sentence"] == long
    assert check(WING_GOOD, long).steps == check(WING_GOOD, WING).steps != []


def test_the_model_sees_each_template_as_the_cad_page_starts_it_and_every_tool():
    view = draft.draft_view(WING, OFFERED, every=True)
    assert view["sentence"] == WING
    by_id = {t["id"]: t for t in view["templates"]}
    assert list(by_id) == ["coupon", "plate", "wing", "repair", "repair_on_top"]
    assert {s["key"]: s["value"] for s in by_id["wing"]["sizes"]}["half_span"] == 2.0  # the example wing the page holds
    assert {s["key"] for s in by_id["coupon"]["sizes"]} >= {"length", "width", "tab_length"}
    assert all(s["value"] is None for s in by_id["coupon"]["sizes"])  # a blank coupon, as CAD starts one: no size chosen here
    assert [c["key"] for c in by_id["repair"]["counts"]] == ["steps", "plies_per_step"]
    assert set(view["tools"]) == set(draft.TOOLS)
    assert "plate" not in {t["id"] for t in draft.draft_view(WING, draft.starts(plates=False), every=True)["templates"]}
    schema = draft.draft_schema(OFFERED)
    assert schema["properties"]["template"]["anyOf"][0]["enum"] == list(OFFERED)
    assert "never choose a value for the engineer" in draft.SPECIALIST.instructions and "never convert, compute" in draft.SPECIALIST.instructions


def test_the_coupon_starts_blank_with_its_test_as_the_page_starts_it():
    coupon = draft.blank_content("unnotched tension")
    assert coupon["form"]["test"] == "unnotched tension" and coupon["form"]["units"] == "mm-MPa"
    assert coupon["form"]["length"] == "" and coupon["plate"] == {}


# ------------------------------------------------------------------------------------------------- the checks

def test_the_plans_wing_sentence_is_the_wing_its_span_and_the_words_for_fea():
    out = check(WING_GOOD, WING)
    assert out.ok, out.reasons
    assert [(s["role"], s["tool"]) for s in out.steps] == [("Geometry", "template"), ("Geometry", "set"), ("Setup", "fea")]
    assert out.steps[0]["change"] == {"template": "wing", "page": "wing"}
    assert out.steps[1]["change"] == {"action": "set", "size": "span", "value": "5", "unit": "m"}
    assert out.steps[1]["line"] == "Span, tip to tip (m): 4 → 5, so the half span is 2.5 m"  # the engine's own line
    assert out.steps[2]["change"] == {"words": "carbon skin, check it at 4 g"}


def test_the_plans_own_2_m_wing_is_refused_in_the_engines_words_and_a_size_as_it_is_needs_no_change():
    # the plan's sentence word for word: a span of 2 m leaves the example's aileron past the tip, which the engine refuses
    two = check(drafted("wing", step("set", "a 2 m wing", size="span", value="2", unit="m"), fea=["carbon skin", "check it at 4 g"]),
                "a 2 m wing, carbon skin, check it at 4 g")
    assert two.reasons == ["the wing it makes: The aileron must lie between the root and the tip"]
    same = check(drafted("wing", step("set", "a 2 m half span", size="half_span", value="2", unit="m")), "a wing with a 2 m half span")
    assert same.ok, same.reasons
    assert (same.steps[1]["line"], same.steps[1]["change"]) == ("Half span: 2 m, as the template has it", None)


def test_a_coupon_sentence_is_its_sizes_and_fea_gets_the_rest_in_the_sentences_order():
    out = check({**COUPON_GOOD, "fea": ["tell me if it holds", "IM7/8552 [0/90]2s", "pull it 1 mm"]}, COUPON)
    assert out.ok, out.reasons
    assert [s["change"] for s in out.steps[1:3]] == [{"action": "set", "size": "length", "value": "300", "unit": "mm"},
                                                     {"action": "set", "size": "width", "value": "30", "unit": "mm"}]
    assert out.steps[-1]["change"]["words"] == "IM7/8552 [0/90]2s, pull it 1 mm and tell me if it holds"  # as written (amendment 4)


def test_a_repair_sentence_is_the_engines_own_changes_with_numbers_as_numbers():
    out = check(REPAIR_GOOD, REPAIR)
    assert out.ok, out.reasons
    assert out.steps[1]["change"] == {"action": "set", "size": "damage", "value": 30, "unit": "mm"}
    assert out.steps[2]["change"] == {"action": "set_steps", "count": 5}
    assert out.steps[2]["line"].startswith("Steps: 4 → 5")


def test_a_coupon_in_inches_starts_the_blank_coupon_in_inches_and_converts_nothing():
    # the real-model check, 2026-12-02: "a 10 in coupon, 1 in wide" was refused on the coupon in mm, and the model's second try dropped
    # the sizes; a blank coupon now starts in the units its sizes are written in, as the engineer sets the Units row first (ADR-0163 am. 1)
    sentence = "a 10 in coupon, 1 in wide, pull it 0.04 in"
    out = check(drafted("coupon", step("set", "a 10 in coupon", size="length", value="10", unit="in"),
                        step("set", "1 in wide", size="width", value="1", unit="in"), fea=["pull it 0.04 in"]), sentence)
    assert out.ok, out.reasons
    assert out.steps[0]["change"] == {"template": "coupon", "page": "coupon", "units": "in-psi"}
    assert out.steps[0]["line"] == "Start from the coupon template, stated in in, psi and lbf"
    assert [s["change"] for s in out.steps[1:3]] == [{"action": "set", "size": "length", "value": "10", "unit": "in"},
                                                     {"action": "set", "size": "width", "value": "1", "unit": "in"}]
    assert out.steps[1]["line"].startswith("Length (in)")
    assert draft.blank_units("coupon", [{"action": "set", "size": "length", "value": "10", "unit": "in"}], "pull it 10 ksi") == "in-ksi"
    mixed = [{"action": "set", "size": "length", "value": "10", "unit": "in"}, {"action": "set", "size": "width", "value": "25", "unit": "mm"}]
    assert draft.blank_units("coupon", mixed, "") is None  # mixed: the template's own units, where the engine refuses the inches in words
    assert draft.blank_units("wing", mixed[:1], "") is None  # only a blank coupon or plate takes the sentence's units
    view = {t["id"]: t for t in draft.draft_view(sentence, OFFERED, every=True)["templates"]}
    assert "inches" in view["coupon"]["units"] and "inches" not in (view["wing"].get("units") or {})


def test_a_share_of_a_size_the_template_leaves_blank_is_asked_back_never_chosen():
    sentence = "the coupon template but 20% wider, IM7/8552 [0]8, pull it 1 mm"
    out = check(drafted("coupon", step("scale", "20% wider", size="width", percent="20", grow=True), fea=["IM7/8552 [0]8", "pull it 1 mm"]),
                sentence)
    assert out.question == "The coupon template has no width yet, so “20% wider” has nothing to start from. What width should it have?"
    assert out.steps == [] and out.reasons == []
    answered = sentence + ". 25 mm wide"  # the answer goes with the sentence: set first, then the share of it
    then = check(drafted("coupon", step("set", "25 mm wide", size="width", value="25", unit="mm"),
                         step("scale", "20% wider", size="width", percent="20", grow=True), fea=["IM7/8552 [0]8", "pull it 1 mm"]), answered)
    assert then.ok, then.reasons
    assert then.question is None and [s["tool"] for s in then.steps] == ["template", "set", "scale", "fea"]


def test_a_number_the_sentence_writes_is_never_dropped_from_a_draft_without_a_word():
    sentence = "a 10 in coupon, 1 in wide, pull it 0.04 in"
    dropped = check(drafted("coupon", fea=["pull it 0.04 in"]), sentence)
    assert dropped.reasons == ["“10 in” is in no step and in none of FEA's words: a size the sentence gives is drafted, or asked about",
                               "“1 in” is in no step and in none of FEA's words: a size the sentence gives is drafted, or asked about"]
    assert draft.left_out("IM7/8552 [0/90]2s, a coupon 300 mm long", ["IM7/8552 [0/90]2s", "300 mm long"]) == []  # the 7 of IM7 is no number
    assert draft.left_out("a coupon 300 mm long", []) == ["300 mm"]


def test_a_template_alone_is_a_draft_and_a_part_on_top_is_the_other_repair():
    alone = check(drafted("wing", fea=["check it at 4 g"]), "a wing, check it at 4 g")
    assert alone.ok and [s["tool"] for s in alone.steps] == ["template", "fea"]
    on_top = check(drafted("repair_on_top", step("set", "a 20 mm hole", size="damage", value="20", unit="mm")), "a patch on top over a 20 mm hole")
    assert on_top.ok, on_top.reasons
    assert on_top.steps[0]["change"] == {"template": "repair_on_top", "page": "repair"}


def test_a_percentage_and_a_multiple_become_a_factor_by_the_table():
    longer = check(drafted("wing", step("scale", "20 % longer", size="half_span", percent="20", grow=True)), "the example wing but 20 % longer")
    assert longer.ok and longer.steps[1]["change"] == {"action": "scale", "size": "half_span", "factor": "1.2"}
    twice = check(drafted("wing", step("scale", "twice the chord", size="chord", times="twice")), "a wing with twice the chord")
    assert twice.ok and twice.steps[1]["change"]["factor"] == "2"
    narrower = check(drafted("repair", step("scale", "steps 10% shorter", size="step_length", percent="10", grow=False)),
                     "a flush repair with steps 10% shorter")
    assert narrower.ok and narrower.steps[1]["change"]["factor"] == 0.9


def test_a_number_or_a_unit_the_sentence_does_not_write_is_refused():
    made_up = check(drafted("wing", step("set", "a 5 m wing", size="half_span", value="1", unit="m")), WING)
    assert not made_up.ok and "1 is not a number the sentence writes" in made_up.reasons[0]
    wrong_unit = check(drafted("coupon", step("set", "300 mm long", size="length", value="300", unit="m")), COUPON)
    assert not wrong_unit.ok and "300 mm" in wrong_unit.reasons[0]
    no_unit = check(drafted("coupon", step("set", "300 mm long", size="length", value="300")), COUPON)
    assert not no_unit.ok and "with no unit" in no_unit.reasons[0]
    computed = check(drafted("wing", step("scale", "20 % longer", size="half_span", times="1.2")), "the wing 20 % longer")
    assert not computed.ok and "1.2 is not a number the sentence writes" in computed.reasons[0]


def test_a_tool_the_template_does_not_take_and_a_change_its_part_refuses_are_refused():
    rib = check(drafted("coupon", step("add_rib", "a rib at 0.5 m", at="0.5", unit="m")), "a coupon with a rib at 0.5 m")
    assert not rib.ok and rib.reasons == ["the add_rib step: add_rib is not a tool of the coupon template"]
    spar = check(drafted("wing", step("set", "the rear spar at 10%", size="rear_spar", value="10", unit="%")), "a wing with the rear spar at 10%")
    assert not spar.ok and spar.reasons[0].startswith("the wing it makes: ")  # the engine's own refusal: the rear spar ahead of the front one


def test_words_that_are_not_the_sentences_own_are_refused():
    quote = check(drafted("wing", step("set", "a five metre wing", size="span", value="5", unit="m")), WING)
    assert not quote.ok and quote.reasons[0].startswith("the set step's quote ")
    fea = check(drafted("wing", fea=["check it at 5 g"]), WING)
    assert not fea.ok and fea.reasons[0] == "words given to FEA are not words of the sentence"


def test_feas_words_are_carried_as_the_sentence_writes_them_marks_and_all_and_of_any_length():
    """A long statement in a list with emphasis (amendment 2): the model copies FEA's words without the marks, or as one span longer than a
    card's quote. Both are the sentence's own words, and are carried as the sentence writes them; words it does not write are refused."""
    sentence = ("**A coupon.** 200 mm long and 20 mm wide.\n\n- Plies, bottom first: 0, 90, 90, 0\n- Pulled with 5 kN\n\n"
                "Please report:\n1. the largest stress\n2. which ply fails first, " + "and why, " * 60 + "in words.")
    from anisotropy_api.draft import _fea_words, own_span
    assert own_span("Plies, bottom first: 0, 90, 90, 0 Pulled with 5 kN", sentence) == "Plies, bottom first: 0, 90, 90, 0\n- Pulled with 5 kN"
    assert own_span("the largest stress which ply fails first", sentence) == "the largest stress\n2. which ply fails first"
    assert own_span("A coupon.", sentence) == "A coupon."
    spans, reasons = _fea_words(["Please report: the largest stress", sentence.split("Please report:")[1]], sentence)
    assert reasons == [] and spans[0] == "Please report:\n1. the largest stress" and len(spans[1]) > 400
    assert _fea_words(["the largest strain"], sentence) == ([], ["words given to FEA are not words of the sentence"])


def test_no_template_names_why_and_a_question_back_stands_alone():
    none = check(drafted(None, unread=[{"quote": "a pressure vessel", "reason": "not_offered"}]), "a pressure vessel at 10 bar")
    assert not none.ok and none.unread == [{"quote": "a pressure vessel", "reason": "not_offered"}]
    asked = check(drafted(None, question="Do you mean the span tip to tip or the half span?"), "a 2 m wing")
    assert asked.ok and asked.question == "Do you mean the span tip to tip or the half span?" and asked.steps == []


# ------------------------------------------------------------------------------------------------- the route

DRAFTS = "/v1/workspace/drafts"


def a_draft(client, ask: str = WING, **headers):
    asked = client.post(DRAFTS, json={"ask": ask}, headers=headers)
    assert asked.status_code == 200, asked.text
    return asked


@needs_test_database
def test_a_draft_is_proposed_kept_with_no_project_and_its_call_kept(planning, monkeypatch):
    model = scripted(monkeypatch, WING_GOOD)
    body = a_draft(planning.client).json()
    assert (body["kind"], body["state"], body["project"]) == ("draft", "proposed", None)
    assert [s["tool"] for s in body["steps"]] == ["template", "set", "fea"]
    assert body["base"] == draft.starts_digest(draft.starts(plates=True))
    asked = model.asked[0]
    assert asked["system"][0]["text"] == draft.SPECIALIST.instructions if isinstance(asked["system"], list) else asked["system"] == draft.SPECIALIST.instructions
    assert json.loads(asked["messages"][0]["content"])["sentence"] == WING if isinstance(asked["messages"][0]["content"], str) else True
    assert [c.feature for c in calls(planning.engine)] == ["plan_steps"]
    with planning.engine.connect() as connection:
        row = connection.execute(text("SELECT kind, project_id, state, planner, planner_version, agents FROM agent_plans")).one()
    assert tuple(row) == ("draft", None, "proposed", *draft.SPECIALIST.record().values())  # ADR-0185 amendment 4
    contract("draft-proposed.json", body)


@needs_test_database
def test_a_draft_refused_twice_says_why_and_a_question_is_the_contracts(planning, monkeypatch):
    made_up = drafted("wing", step("set", "a 5 m wing", size="half_span", value="1", unit="m"))
    scripted(monkeypatch, made_up, made_up)
    refused = a_draft(planning.client).json()
    assert refused["state"] == "refused" and "1 is not a number the sentence writes" in refused["reason"] and refused["steps"] == []
    scripted(monkeypatch, drafted(None, question="Do you mean the span tip to tip or the half span?"))
    asked = a_draft(planning.client, "a 2 m wing").json()
    assert (asked["state"], asked["question"]) == ("question", "Do you mean the span tip to tip or the half span?")
    contract("draft-question.json", asked)


@needs_test_database
def test_drafts_are_counted_with_the_days_planned_requests_and_none_past_the_cap(planning, monkeypatch):
    monkeypatch.setattr(app.state, "settings", dataclasses.replace(app.state.settings, agent_requests_per_user_per_day=1))
    model = scripted(monkeypatch, WING_GOOD, WING_GOOD)
    first = a_draft(planning.client).json()
    assert (first["state"], first["requests_left"]) == ("proposed", 0)
    capped = a_draft(planning.client).json()
    assert (capped["state"], capped["kind"], capped["steps"]) == ("capped", "draft", [])
    assert len(model.asked) == 1, "past the cap no model is called"


@needs_test_database
def test_with_no_model_a_draft_is_unavailable_and_a_service_tokens_is_not_counted(planning, monkeypatch):
    none = a_draft(planning.client).json()
    assert none["state"] == "unavailable" and none["steps"] == []
    scripted(monkeypatch, WING_GOOD)
    service = planning.client.post(DRAFTS, json={"ask": WING}, headers={access.HEADER: service_token()}).json()
    assert service["state"] == "proposed" and service["requests_left"] is None


@needs_test_database
def test_a_draft_names_no_project_and_the_older_kinds_keep_their_rule(planning):
    insert = text("INSERT INTO agent_plans (id, kind, project_id, actor, ask, state, steps, base, unread, writer, created_at, updated_at) "
                  "VALUES (:id, :kind, :project, 'browser', 'a wing', 'proposed', '[]', :base, '[]', 'template', now(), now())")
    with planning.engine.begin() as connection:
        connection.execute(insert, {"id": str(uuid.uuid4()), "kind": "draft", "project": None, "base": "0" * 64})
    for kind, project in (("draft", str(uuid.uuid4())), ("coupon", None), ("beam", None)):
        with pytest.raises(IntegrityError) as refused, planning.engine.begin() as connection:
            connection.execute(insert, {"id": str(uuid.uuid4()), "kind": kind, "project": project, "base": "0" * 64})
        assert "agent_plans_project_by_kind" in str(refused.value) or "agent_plans_kind_known" in str(refused.value)


# ------------------------------------------------------------------------------------------------- what is no size (amendment 3)

STATED = """I have a flat rectangular plate, 300 mm by 200 mm, simply supported on all four edges.

**Layup.** Six plies, listed bottom to top (a [0/45/90/90/45/0] stack, 0 parallel to the 300 mm edge), each 0.15 mm thick.

**Ply material** (direction 1 is the fibre, direction 2 is transverse): E1 = 140 GPa, E2 = 9 GPa, G12 = 5 GPa, nu12 = 0.3.

**Load.** A uniform pressure of 20 kPa on the top face.

Please report:
1. the largest deflection at x = 150 mm;
2. the largest stress in the fibre direction."""
STATED_SIZES = (step("set", "300 mm by 200 mm", size="length", value="300", unit="mm"),
                step("set", "300 mm by 200 mm", size="width", value="200", unit="mm"))
STATED_FEA = ["simply supported on all four edges", "each 0.15 mm thick", "E1 = 140 GPa, E2 = 9 GPa, G12 = 5 GPa, nu12 = 0.3",
              "A uniform pressure of 20 kPa on the top face", "the largest deflection", "the largest stress in the fibre direction"]


def test_a_number_that_is_no_size_goes_to_fea_in_the_sentences_own_words_and_the_draft_is_kept():
    """A made-up problem stated as engineers write it: a layup in brackets with its zero direction, the ply axes named by number, the
    same size written twice and a numbered list of what to report. The model's spans of FEA's leave out the layup's sentence and the
    axes; the code carries each piece as the sentence writes it, so nothing is dropped and the draft is not refused (ADR-0163
    amendment 3)."""
    out = check(drafted("plate", *STATED_SIZES, fea=STATED_FEA), STATED)
    assert out.ok, out.reasons
    words = out.steps[-1]["change"]["words"]
    assert "(a [0/45/90/90/45/0] stack, 0 parallel to the 300 mm edge)" in words and "(direction 1 is the fibre, direction 2 is transverse)" in words
    assert words.count("each 0.15 mm thick") == 1  # the model's span inside a carried piece is said once
    assert "x = 150 mm" in words  # a place on the plate, not a size of it
    assert words.index("simply supported") < words.index("[0/45/90/90/45/0]") < words.index("E1 = 140 GPa")  # in the sentence's order
    assert [s["tool"] for s in out.steps] == ["template", "set", "set", "fea"]


def test_a_lists_markers_are_no_numbers_and_a_size_no_step_drafts_is_still_asked_for():
    assert draft.left_out("Please report:\n1. the deflection;\n2. the stress.", ["the deflection", "the stress"]) == []
    assert draft.left_out("set the load: 5. Then run it", ["Then run it"]) == ["5"]  # a list counts up from 1
    # a length no step drafts is a size: drafted or asked about, never carried to FEA in its place (amendment 1)
    out = check(drafted("plate", step("set", "300 mm", size="length", value="300", unit="mm"), fea=STATED_FEA), STATED)
    assert out.reasons == ["“200 mm” is in no step and in none of FEA's words: a size the sentence gives is drafted, or asked about"]
    assert draft.carried_to_fea("a coupon 300 mm long, [0/90]s", [], ["300 mm long"]) == ([], ["a coupon 300 mm long, [0/90]s"])


LISTED = """I have a rectangular lid, 400 mm by 250 mm.

**Stack.** Eight plies, each the same thickness: [0/45/-45/90]s.

**Supports.** Clamped on the two long edges, free on the others.

**Load.** A uniform pressure of 3 kPa on the top face.

**For each of the two total thicknesses, 2 mm and 4 mm, give me:**
1. the largest deflection;
2. the largest fibre stress."""
LISTED_FEA = ["Eight plies, each the same thickness: [0/45/-45/90]s", "Clamped on the two long edges, free on the others",
              "A uniform pressure of 3 kPa on the top face", "the two total thicknesses, 2 mm and 4 mm", "the largest deflection",
              "the largest fibre stress"]


def test_feas_words_are_the_engineers_own_text_from_its_first_span_to_its_last():
    """A made-up statement in paragraphs with a list (amendment 4): FEA is handed the text from its first span to its last as written,
    the headings, line breaks, list markers and the lead-in that says the list is asked for each thickness, never the spans glued with
    commas; the shape's sentence before them stays the CAD page's."""
    out = check(drafted("plate", step("set", "400 mm by 250 mm", size="length", value="400", unit="mm"),
                        step("set", "400 mm by 250 mm", size="width", value="250", unit="mm"), fea=LISTED_FEA), LISTED)
    assert out.ok, out.reasons
    words = out.steps[-1]["change"]["words"]
    assert words == LISTED[LISTED.index("Eight plies"):].rstrip(".")
    assert "**For each of the two total thicknesses, 2 mm and 4 mm, give me:**\n1. the largest deflection;" in words
    assert "400 mm by 250 mm" not in words
    assert draft.fea_message(["b c", "x y"]) == "b c, x y"  # no sentence: the spans in order, as a list
