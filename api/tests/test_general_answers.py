"""A question asked in the FEA section before anything is set up (ADR-0124): what the model is shown, the schema it answers in, the guard
on its answer and on the kind of work it names, the Claude writer behind a stand-in client, and the endpoint on our own theory pages.
Nothing here calls a model."""

import json

import pytest
from fastapi.testclient import TestClient

from anisotropy_api.assistant import GENERAL_SYSTEM, ClaudeAssistant, TemplateAssistant
from anisotropy_api import part_start
from anisotropy_api.general_answers import LIBRARY_DESIGNS_RULE, NONE, general_guard, general_schema, general_view
from anisotropy_api.main import app
from anisotropy_api.result_answers import MAX_ANSWER, SECTIONS_SHOWN
from anisotropy_api.schemas import MAX_MESSAGE
from anisotropy_api.settings import DATABASE_VARIABLE, RECORDING_VARIABLE
from anisotropy_api.theory import Section, find

from conftest import TEST_URL, needs_test_database, instructions
from test_result_answers import StubClient

SHELL = Section("fea:8-shell", "fea", "Finite element theory", "8. The flat shell", "A shell element carries bending.\n\n<!-- code: shell_stiffness -->\n\nIt has four nodes.")
FAILURE = Section("engine:5-failure", "engine", "Laminate theory", "5. Failure", "Tsai-Hill combines the stresses.")
FOUND = [SHELL, FAILURE]
QUESTION = "what is a shell element?"
GOOD = "A shell element is a flat piece of the model that carries bending as well as stretching, with its stiffness from the laminate."


def raw(answer=GOOD, sections=("fea:8-shell",), covered=True, start=NONE):
    return {"answer": answer, "sections": list(sections), "covered": covered, "start": start}


# --------------------------------------------------------------------------------------------- what the model sees and answers in

def test_the_model_is_shown_the_question_the_sections_and_the_kinds_offered_and_nothing_else():
    view = general_view(QUESTION, FOUND, ["coupon"])
    assert set(view) == {"question", "sections", "kinds"} and view["question"] == QUESTION
    assert view["sections"][0] == {"id": "fea:8-shell", "from": "Finite element theory, 8. The flat shell",
                                   "text": "A shell element carries bending.\n\nIt has four nodes."}  # no code marker
    assert [k["id"] for k in view["kinds"]] == ["coupon"] and "coupon" in view["kinds"][0]["is"]


def test_the_schema_holds_the_answer_the_sections_shown_and_a_kind_offered_or_none():
    schema = general_schema(["a", "b"], ["coupon"])
    assert schema["additionalProperties"] is False and schema["required"] == ["answer", "covered", "sections", "start"]
    assert schema["properties"]["sections"]["items"]["enum"] == ["a", "b"] and schema["properties"]["start"]["enum"] == ["coupon", NONE]
    bare = general_schema([], [])
    assert "sections" not in bare["properties"] and "start" not in bare["properties"]  # nothing found, nothing offered: neither is named


# --------------------------------------------------------------------------------------------- the guard

def test_an_answer_with_no_number_of_its_own_stands_with_the_sections_it_names():
    kept = general_guard(raw(), QUESTION, FOUND, ["coupon"])
    assert kept.prose == (GOOD,) and kept.sources == (SHELL,) and kept.covered and not kept.withheld and kept.start is None
    asked = general_guard(raw("A mesh of 4 elements across is coarse for a hole."), "is 4 elements across enough?", FOUND, [])
    assert asked.prose and not asked.withheld  # a number the engineer wrote may be said back


@pytest.mark.parametrize("answer", [
    "In a tension coupon the 90-degree ply usually cracks first, across its fibres.",
    "The 0° plies carry most of the load and the ±45° plies the shear.",
    "A -45 degree ply mirrors a 45 degree one.",
])
def test_a_ply_named_by_its_angle_stands_in_an_answer_with_no_result(answer):
    # "explain first ply failure" was set aside on the fourth real run (2026-11-20) for naming the 90-degree ply: no value, a kind of ply
    kept = general_guard(raw(answer), "explain first ply failure", FOUND, [])
    assert kept.prose and not kept.withheld


@pytest.mark.parametrize("answer, offending", [
    ("A shell element has 4 nodes and 5 degrees of freedom at each.", "4"),  # a number of the theory pages is said in words, never copied
    ("Refine until the answer moves by less than 2 %.", "2"),
    ("The 90-degree ply fails at 60 MPa across its fibres.", "60"),  # the ply's angle is read past, a value is not
    ("Turn the fibres 37 degrees off the load.", "37"),  # only the angles a layup is written in
])
def test_an_answer_with_a_number_not_in_the_question_is_set_aside(answer, offending):
    kept = general_guard(raw(answer), QUESTION, FOUND, ["coupon"])
    assert kept.prose == () and kept.withheld and kept.sources == () and offending in kept.reason and "not in the question" in kept.reason


def test_the_kind_named_stands_only_when_offered_and_whatever_becomes_of_the_text():
    assert general_guard(raw(start="coupon"), "how do I test a coupon?", FOUND, ["coupon"]).start == "coupon"
    assert general_guard(raw(start="wing"), "start a wing", FOUND, ["coupon"]).start is None  # not offered
    assert general_guard(raw(start=NONE), QUESTION, FOUND, ["coupon"]).start is None
    withheld = general_guard(raw("Test 3 coupons at 2 mm/min.", start="coupon"), "how do I test a coupon?", FOUND, ["coupon"])
    assert withheld.withheld and withheld.prose == () and withheld.start == "coupon"


def test_a_section_not_shown_is_dropped_and_covered_needs_one_that_was():
    stray = general_guard(raw(sections=("engine:9-micromechanics",)), QUESTION, FOUND, [])
    assert stray.prose == (GOOD,) and stray.sources == () and stray.covered is False
    assert general_guard({"answer": GOOD, "covered": True}, QUESTION, [], []).covered is False  # no section found, none named


@pytest.mark.parametrize("answer, reason", [("", "no text"), (None, "no text"), ("word " * (MAX_ANSWER // 5 + 1), "longer")])
def test_an_empty_or_overlong_answer_is_no_answer(answer, reason):
    kept = general_guard(raw(answer), QUESTION, FOUND, [])
    assert kept.prose == () and reason in kept.reason


# --------------------------------------------------------------------------------------------- the Claude writer, behind a stand-in

def test_the_claude_writer_asks_in_the_schema_with_its_own_instructions_and_returns_the_answer_unjudged():
    stub = StubClient(json.dumps(raw()))
    view, schema = general_view(QUESTION, FOUND, ["coupon"]), general_schema([s.id for s in FOUND], ["coupon"])
    reading = ClaudeAssistant("claude-opus-5-5", client=stub).answer_general(view, schema)
    assert reading.raw == raw() and reading.writer == "anthropic" and reading.model == "claude-opus-5-5"
    [call] = stub.calls
    assert call["output_config"] == {"effort": "low", "format": {"type": "json_schema", "schema": schema}}
    assert instructions(call) == GENERAL_SYSTEM and "before any model is set up" in instructions(call) and "never mention a language model" in instructions(call)
    assert json.loads(call["messages"][0]["content"]) == view
    assert reading.call is None or reading.call.feature == "answer_question"  # billed as the one feature of questions from the theory pages


def test_the_template_writes_no_answer():
    assert TemplateAssistant().answer_general({}, {}).raw is None


# --------------------------------------------------------------------------------------------- the endpoint, on our own theory pages

client = TestClient(app, headers={"X-Anisotropy-Actor": "studio"})  # no lifespan: nothing recorded
ASKED = {"question": "what is a shell element?", "kinds": ["coupon"]}
PAGES = [section for section, _ in find(ASKED["question"], limit=SECTIONS_SHOWN)]


def test_the_question_finds_the_shell_sections_of_our_own_pages():
    assert len(PAGES) == SECTIONS_SHOWN and all(section.id.startswith("fea:8-") for section in PAGES)


def test_with_no_model_no_answer_is_written_and_the_sections_found_are_named(monkeypatch):
    monkeypatch.setattr(app.state, "assistant", TemplateAssistant(), raising=False)
    body = client.post("/v1/workspace/questions", json=ASKED).json()
    assert body["writer"] == "template" and body["model"] is None and body["prose"] == [] and body["covered"] is False and body["start"] is None
    assert [s["id"] for s in body["sources"]] == [s.id for s in PAGES] and body["run_id"] is None


def test_the_endpoint_returns_the_answer_the_guard_keeps_and_the_kind_named(monkeypatch):
    first = PAGES[0].id
    stub = StubClient(json.dumps(raw(sections=(first,), start="coupon")))
    monkeypatch.setattr(app.state, "assistant", ClaudeAssistant("claude-opus-5-5", client=stub), raising=False)
    body = client.post("/v1/workspace/questions", json={**ASKED, "kinds": ["coupon", "coupon"]}).json()
    assert body["writer"] == "anthropic" and body["prose"] == [GOOD] and body["covered"] is True and body["start"] == "coupon"
    assert [s["id"] for s in body["sources"]] == [first]
    # each kind once; the library holds no design close to a shell element, and the model is told so (ADR-0214 amendment 7)
    assert json.loads(stub.calls[0]["messages"][0]["content"]) == general_view(ASKED["question"], PAGES, ["coupon"], [])
    assert stub.calls[0]["output_config"]["format"]["schema"]["properties"]["start"]["enum"] == ["coupon", NONE]


def test_an_answer_the_guard_sets_aside_comes_back_as_the_sections_found(monkeypatch):
    stub = StubClient(json.dumps(raw("A shell has 4 nodes.", start="coupon")))
    monkeypatch.setattr(app.state, "assistant", ClaudeAssistant("m", client=stub), raising=False)
    body = client.post("/v1/workspace/questions", json=ASKED).json()
    assert body["prose"] == [] and body["withheld"] is True and body["writer"] == "template" and body["start"] == "coupon"
    assert [s["id"] for s in body["sources"]] == [s.id for s in PAGES]


@pytest.mark.parametrize("change, where", [
    ({"question": ""}, "question"),
    ({"question": "x" * (MAX_MESSAGE + 1)}, "question"),
    ({"kinds": ["laminate"]}, "kinds"),
    ({"facts": {"a": 1}}, "facts"),
])
def test_a_malformed_request_is_refused(change, where, monkeypatch):
    monkeypatch.setattr(app.state, "assistant", TemplateAssistant(), raising=False)
    refused = client.post("/v1/workspace/questions", json={**ASKED, **change})
    assert refused.status_code == 422 and where in json.dumps(refused.json())
    assert TestClient(app).post("/v1/workspace/questions", json=ASKED).status_code == 422  # the actor is required


@pytest.fixture
def recording(empty_runs, monkeypatch):
    monkeypatch.setenv(RECORDING_VARIABLE, "on")
    monkeypatch.setenv(DATABASE_VARIABLE, TEST_URL)
    with TestClient(app, headers={"X-Anisotropy-Actor": "studio"}) as recorded:
        yield recorded


@needs_test_database
def test_a_question_is_recorded_with_the_kinds_offered_and_the_model(recording, monkeypatch):
    stub = StubClient(json.dumps(raw(sections=(PAGES[0].id,))))
    monkeypatch.setattr(app.state, "assistant", ClaudeAssistant("claude-opus-5-5", client=stub), raising=False)
    body = recording.post("/v1/workspace/questions", json=ASKED).json()
    run = recording.get(f"/v1/runs/{body['run_id']}").json()
    assert run["endpoint"] == "/v1/workspace/questions" and run["inputs"] == ASKED
    assert run["llm_provider"] == "anthropic" and run["llm_model_version"] == "claude-opus-5-5" and run["response"]["prose"] == [GOOD]


# --------------------------------------------------------------------------------------------- the design library (ADR-0214 amendment 7)
# The answer checker's design-library bank (2026-12-18): every question asked on the start page of what the library holds was answered
# "The theory pages do not cover that yet", because the model was shown the theory pages alone.

CHANNEL_ASKED = "do we have a C-channel in the design library?"
CHANNEL = part_start.shown_designs(part_start.library_for(CHANNEL_ASKED)[0])
CHANNEL_ANSWER = ("Yes, the library has a C-channel. It is a flat web with two equal flanges turned the same way, drawn 400 mm long "
                  "with a 60 mm web and 30 mm flanges, each yours to change.")


def designs_raw(answer=CHANNEL_ANSWER, designs=("c-channel",), covered=True):
    return {"answer": answer, "sections": [], "designs": list(designs), "covered": covered, "start": NONE}


def test_the_library_finds_the_channel_the_question_names():
    assert [d["design"] for d in CHANNEL] == ["c-channel"]
    assert {size["name"]: size["value"] for size in CHANNEL[0]["sizes"]} == {"length_mm": 400.0, "web_mm": 60.0, "flange_mm": 30.0}


def test_the_model_is_shown_the_designs_found_by_name_what_each_is_and_its_named_sizes_under_their_rule():
    view = general_view(CHANNEL_ASKED, [], [], CHANNEL)
    assert view["library_designs"]["rule"] == LIBRARY_DESIGNS_RULE
    [shown] = view["library_designs"]["designs"]
    assert shown["id"] == "c-channel" and shown["name"] == "C-channel" and "web" in shown["is"]
    assert shown["sizes"][1] == {"name": "web_mm", "is": CHANNEL[0]["sizes"][1]["is"], "value": 60.0, "unit": "mm"}
    assert general_view(CHANNEL_ASKED, [], [], [])["library_designs"]["designs"] == []  # none close is said, so no design is invented
    assert "library_designs" not in general_view(CHANNEL_ASKED, [], [])  # the library unread: nothing of it
    schema = general_schema([], [], ["c-channel"])
    assert schema["properties"]["designs"]["items"]["enum"] == ["c-channel"] and "designs" in schema["required"]
    assert "designs" not in general_schema([], [], [])["properties"]


def test_an_answer_from_a_design_stands_with_its_named_sizes_and_is_covered_by_it():
    kept = general_guard(designs_raw(), CHANNEL_ASKED, [], [], CHANNEL)
    assert kept.prose and not kept.withheld and kept.covered and kept.designs == ("c-channel",) and kept.sources == ()


def test_a_size_the_design_does_not_have_is_still_set_aside_and_a_design_not_shown_is_dropped():
    made_up = general_guard(designs_raw(CHANNEL_ANSWER.replace("60 mm", "75 mm")), CHANNEL_ASKED, [], [], CHANNEL)
    assert made_up.prose == () and made_up.withheld and "75" in made_up.reason and "designs' sizes" in made_up.reason
    other = general_guard(designs_raw("Yes, there is a hat stringer.", designs=("hat-stringer",)), CHANNEL_ASKED, [], [], CHANNEL)
    assert other.designs == () and not other.covered  # named nothing shown: no design covers it
    unshown = general_guard(designs_raw(), CHANNEL_ASKED, [], [])  # the same answer with no design shown: its sizes are its own
    assert unshown.withheld and "400" in unshown.reason


def test_the_endpoint_shows_the_model_the_library_and_keeps_an_answer_from_a_design(monkeypatch):
    stub = StubClient(json.dumps(designs_raw()))
    monkeypatch.setattr(app.state, "assistant", ClaudeAssistant("m", client=stub), raising=False)
    body = client.post("/v1/workspace/questions", json={"question": CHANNEL_ASKED, "kinds": ["coupon"]}).json()
    assert body["prose"] and body["covered"] is True and body["withheld"] is False and body["writer"] == "anthropic"
    shown = json.loads(stub.calls[0]["messages"][0]["content"])
    assert [d["id"] for d in shown["library_designs"]["designs"]] == ["c-channel"]
    assert stub.calls[0]["output_config"]["format"]["schema"]["properties"]["designs"]["items"]["enum"] == ["c-channel"]
    assert "library_designs" in instructions(stub.calls[0])  # the system prompt names the rule's place


def test_a_question_is_answered_from_the_theory_pages_alone_when_the_library_cannot_be_read(monkeypatch):
    def unread(*args, **kwargs):
        raise ValueError("no library")
    monkeypatch.setattr(part_start, "library_for", unread)
    stub = StubClient(json.dumps(raw(sections=(PAGES[0].id,))))
    monkeypatch.setattr(app.state, "assistant", ClaudeAssistant("m", client=stub), raising=False)
    body = client.post("/v1/workspace/questions", json=ASKED).json()
    assert body["prose"] == [GOOD] and "library_designs" not in json.loads(stub.calls[0]["messages"][0]["content"])
