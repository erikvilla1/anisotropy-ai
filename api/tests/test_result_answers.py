"""A question about a result answered in words (ADR-0102): what the model is shown, the schema it answers in, the guard on its answer,
the Claude writer behind a stand-in client, and the endpoint on the public example coupon's fact sheet with our own theory pages.
Nothing here calls a model."""

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from anisotropy_api.assistant import ANSWER_SYSTEM, ClaudeAssistant, TemplateAssistant, _sentences, model_view_of_facts
from anisotropy_api.main import app
from anisotropy_api.result_answers import (CUT_SHORT, MAX_ANSWER, NOT_WHERE_ASKED, SECTIONS_SHOWN, VALUE_LATE, answer_guard, answer_schema,
                                           answer_view, interfaces, named_interfaces, value_late)
from anisotropy_api.schemas import MAX_MESSAGE
from anisotropy_api.settings import DATABASE_VARIABLE, RECORDING_VARIABLE
from anisotropy_api.theory import Section, find

from conftest import TEST_URL, needs_test_database, instructions

FACTS = json.loads((Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "studio" / "explanation.json").read_text(encoding="utf-8"))["facts"]
SEEN = model_view_of_facts(FACTS)
FAILURE = Section("engine:5-failure", "engine", "Laminate theory", "5. Failure", "Tsai-Hill combines the stresses.\n\n<!-- code: tsai_hill_index -->\n\nThe index reaches one at failure.")
PLIES = Section("fea:6-ply-stresses-in-material-axes", "fea", "Finite element theory", "6. Ply stresses in material axes", "Every ply carries the element's strain.")
FOUND = [FAILURE, PLIES]
QUESTION = "why does ply 4 fail first?"
GOOD = "Ply 4 (90 degrees) fails first because its stress across the fibres, 60.6 MPa, reaches the matrix strength before any fibre does, at 1.032 times the applied loading."


def raw(answer=GOOD, sections=("engine:5-failure",), covered=True):
    return {"answer": answer, "sections": list(sections), "covered": covered}


# --------------------------------------------------------------------------------------------- what the model sees and answers in

def test_the_model_is_shown_the_question_the_fact_sheet_and_the_sections_without_the_codes_markers():
    view = answer_view(QUESTION, SEEN, FOUND)
    assert set(view) == {"question", "facts", "sections"} and view["question"] == QUESTION and view["facts"] == SEEN
    assert "designation" not in view["facts"] and view["facts"]["tsai_hill_factor"] == 1.032  # the record's name stays here (audit fea-run-8)
    assert view["sections"][0] == {"id": "engine:5-failure", "from": "Laminate theory, 5. Failure",
                                   "text": "Tsai-Hill combines the stresses.\n\nThe index reaches one at failure."}
    assert [s["id"] for s in view["sections"]] == ["engine:5-failure", "fea:6-ply-stresses-in-material-axes"]


def test_the_schema_holds_the_answer_whether_it_is_covered_and_sections_from_those_shown():
    schema = answer_schema(["a", "b"])
    assert schema["additionalProperties"] is False and schema["required"] == ["answer", "covered", "sections"]
    assert schema["properties"]["sections"]["items"]["enum"] == ["a", "b"] and schema["properties"]["covered"] == {"type": "boolean"}
    assert "sections" not in answer_schema([])["properties"]  # no section found, none to name


# --------------------------------------------------------------------------------------------- the guard

def test_an_answer_whose_numbers_are_the_results_or_the_questions_stands_with_the_sections_it_names():
    kept = answer_guard(raw(), QUESTION, SEEN, FOUND)
    assert kept.prose == (GOOD,) and kept.sources == (FAILURE,) and kept.covered and not kept.withheld and kept.reason is None
    both = answer_guard(raw(sections=("fea:6-ply-stresses-in-material-axes", "engine:5-failure")), QUESTION, SEEN, FOUND)
    assert both.sources == (FAILURE, PLIES)  # in the order shown
    asked = answer_guard(raw("At 2.5 times the loading the question is a different one."), "what happens at 2.5 times the loading?", SEEN, FOUND)
    assert asked.prose and not asked.withheld  # a number the engineer wrote may be said back


@pytest.mark.parametrize("answer, offending", [
    ("Ply 4 fails first at about 1.03 times the loading, some 3 % above it.", "3"),  # a rounding passes at its precision; a new number does not
    ("The 90 degree ply carries 61 MPa across the fibres, a fifth of 300 MPa.", "300"),
    ("The matrix strength of 73 MPa is reached first.", "73"),
])
def test_an_answer_with_a_number_of_its_own_is_set_aside(answer, offending):
    kept = answer_guard(raw(answer), QUESTION, SEEN, FOUND)
    assert kept.prose == () and kept.withheld and kept.sources == () and offending in kept.reason and "neither the results nor the question" in kept.reason


def test_a_section_that_was_not_shown_is_dropped_and_covered_needs_one_that_was():
    stray = answer_guard(raw(sections=("engine:9-micromechanics",)), QUESTION, SEEN, FOUND)
    assert stray.prose == (GOOD,) and stray.sources == () and stray.covered is False
    uncovered = answer_guard(raw("The results show ply 4 in compression along its fibres. The theory pages do not explain this yet.", covered=False), QUESTION, SEEN, FOUND)
    assert len(uncovered.prose) == 2 and uncovered.covered is False and uncovered.sources == ()  # nothing is cited for a reason not given
    assert answer_guard({"answer": GOOD, "covered": True}, QUESTION, SEEN, []).covered is False  # no section found, none named


@pytest.mark.parametrize("answer, reason", [("", "no text"), ("   ", "no text"), (None, "no text"), ("word " * (MAX_ANSWER // 5 + 1), "longer")])
def test_an_empty_or_overlong_answer_is_no_answer(answer, reason):
    kept = answer_guard(raw(answer), QUESTION, SEEN, FOUND)
    assert kept.prose == () and reason in kept.reason


# ------------------------------------------------------------------- whole, and read where asked (ADR-0102 amendment 10)

# a made-up unsymmetric [0/90/0/0] bending strip whose three interfaces carry different shear (ADR-0102 amendment 9): plies 1 and 2 at
# z -0.1829, 3.437 MPa; plies 2 and 3 at the mid-plane, 3.513 MPa, the largest; plies 3 and 4 under the top ply at z 0.1829, 2.795 MPa
BENT = json.loads((Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "studio-bending-unsymmetric" / "explanation.json").read_text(encoding="utf-8"))["facts"]
UNDER_TOP = "what is the shear at the interface below the top ply, in each shear span?"


def test_the_sheets_interfaces_are_read_by_their_plies_and_the_largest_is_one_of_them():
    faces = interfaces(BENT)
    assert set(faces) == {(1, 2), (2, 3), (3, 4)} and faces[(2, 3)] == {"z": 0.0, "values": {3.513}}  # the largest is the mid-plane's
    assert faces[(1, 2)]["values"] == {3.437} and faces[(3, 4)]["z"] == 0.1829
    assert interfaces(FACTS) == {}  # a tension coupon's sheet names none


@pytest.mark.parametrize("question, face", [
    (UNDER_TOP, (3, 4)),
    ("explain the interlaminar shear stress at the uppermost ply interface, midway from a support to the loading nose", (3, 4)),
    ("what is the shear between the uppermost ply and the one under it?", (3, 4)),
    ("explain the shear stress at the interface just above the bottom ply", (1, 2)),
    ("what is the shear between ply 1 and ply 2?", (1, 2)),
    ("what is the shear between plies 3/4?", (3, 4)),
    ("what is the shear at the mid-plane?", (2, 3)),
    ("what is the shear at z = -0.1829?", (1, 2)),
])
def test_a_question_names_an_interface_in_many_ways(question, face):
    assert named_interfaces(question, interfaces(BENT)) == {face}


@pytest.mark.parametrize("question", ["what is the largest interlaminar shear?", "what is the stress in the top ply?", "why is ply 2 in compression?"])
def test_a_question_that_names_no_one_interface_is_not_held_to_one(question):
    assert named_interfaces(question, interfaces(BENT)) == set()


@pytest.mark.parametrize("answer", ["It is 3.513 MPa magnitude...", "It is 3.513 MPa in size… at the mid-plane.", "Between plies 3 and 4 it is…"])
def test_an_answer_that_trails_off_is_set_aside_to_be_asked_again(answer):
    kept = answer_guard(raw(answer, sections=(), covered=False), UNDER_TOP, BENT, [])
    assert kept.prose == () and kept.withheld and kept.again and kept.reason == CUT_SHORT


@pytest.mark.parametrize("answer, said", [
    ("It is 3.513 MPa in size.", "the answer gives 3.513, the value between plies 2 and 3, and the question asks for the interface between plies 3 and 4"),
    ("It is 3.437 MPa, opposite in sign either side of the load.", "the value between plies 1 and 2"),
    ("Between plies 2 and 3, at the mid-plane, it is 3.513 MPa.", "does not name the interface the question asks for, between plies 3 and 4"),
    ("It is 2.795 MPa in size, either side of the load.", "does not name the interface the question asks for, between plies 3 and 4"),
])
def test_an_answer_with_another_interfaces_value_or_no_interface_is_set_aside_to_be_asked_again(answer, said):
    kept = answer_guard(raw(answer, sections=(), covered=False), UNDER_TOP, BENT, [])
    assert kept.prose == () and kept.withheld and kept.again and kept.reason.startswith(NOT_WHERE_ASKED + ": ") and said in kept.reason


@pytest.mark.parametrize("answer", [
    "It is 2.795 MPa in size. Between ply 3 and the top ply 4, at z 0.1829 mm, it is −2.795 MPa on the left and 2.795 MPa on the right.",
    "Under the top ply (4) it is 2.795 MPa in size, −2.795 MPa on the left and 2.795 MPa on the right.",
    # another interface's value stands in a sentence that names it
    "It is 2.795 MPa in size, between plies 3 and 4 at z 0.1829. The largest, 3.513 MPa, is between plies 2 and 3 at the mid-plane.",
])
def test_an_answer_that_names_the_asked_interface_and_gives_its_value_stands(answer):
    kept = answer_guard(raw(answer, sections=(), covered=False), UNDER_TOP, BENT, [])
    assert kept.prose and not kept.withheld and not kept.again and kept.reason is None


def test_a_value_asked_at_a_place_must_say_where_it_is_read_and_one_asked_nowhere_need_not():
    asked = "what is the stress across the fibres in the 90 degree ply at the gauge section?"
    bare = answer_guard(raw("It is 60.6 MPa.", sections=(), covered=False), asked, SEEN, FOUND)
    assert bare.prose == () and bare.again and bare.reason == f"{NOT_WHERE_ASKED}: the question asks for a value at a place, and the answer does not say where its value is read"
    placed = answer_guard(raw("Ply 4, the 90 degree ply, carries 60.6 MPa across the fibres.", sections=(), covered=False), asked, SEEN, FOUND)
    assert placed.prose and not placed.withheld
    assert answer_guard(raw("It is 60.6 MPa.", sections=(), covered=False), "what is the largest stress across the fibres?", SEEN, FOUND).prose
    assert answer_guard(raw(), QUESTION, SEEN, FOUND).prose  # "why does ply 4 fail first?" asks a reason, and the answer names ply 4 anyway


LARGEST = "what is the largest shear through the thickness in a shear span, and where in the stack is it?"
LATE = "It peaks at the mid-plane, between plies 2 and 3. There it is −3.513 MPa on the left and 3.513 MPa on the right."
FIRST = "It is 3.513 MPa in size, at the mid-plane between plies 2 and 3. It is −3.513 MPa on the left and 3.513 MPa on the right."


def test_an_answer_that_gives_the_asked_value_only_after_its_heading_stands_and_is_asked_once_more():
    """Amendment 11: the page shows the first sentence as the heading and folds the rest, so a value asked for belongs in it."""
    late = answer_guard(raw(LATE, sections=(), covered=False), LARGEST, BENT, [])
    assert late.prose == tuple(_sentences(LATE)) and not late.withheld and late.again and late.reason == VALUE_LATE
    first = answer_guard(raw(FIRST, sections=(), covered=False), LARGEST, BENT, [])
    assert first.prose and not first.again and first.reason is None


@pytest.mark.parametrize("answer, question, late", [
    (LATE, LARGEST, True),
    (LATE, "how large is the shear between the plies, and where?", True),
    (FIRST, LARGEST, False),
    # no value at all: the sheet does not hold it, which the answer says, and asking again would not mend it
    ("The sheet gives no strain at failure. The theory pages do not explain it yet.", "what is the strain at failure?", False),
    # a question that asks no value
    (LATE, "where in the stack is the shear largest?", False),
    (LATE, "why is the shear largest at the mid-plane?", False),
    # ply numbers, coordinates and angles are no value
    ("Ply 1 (0 degrees) at x 6.5, y 30. It carries 597.2 MPa.", "how large is the bottom ply's fibre stress?", True),
])
def test_a_value_is_late_only_when_one_was_asked_and_a_later_sentence_gives_it(answer, question, late):
    assert value_late(answer, question) is late


def test_a_number_the_results_do_not_hold_is_not_asked_again():
    kept = answer_guard(raw("Ply 4 fails first because its 73 MPa matrix strength is reached."), QUESTION, SEEN, FOUND)
    assert kept.withheld and not kept.again


# --------------------------------------------------------------------------------------------- the Claude writer, behind a stand-in

class StubClient:
    """What the Claude writer calls: `client.beta.messages.create(...)`; answers with the text given, or with a stop reason."""

    def __init__(self, text="", stop_reason="end_turn"):
        self.calls = []
        reply = SimpleNamespace(stop_reason=stop_reason, model="claude-stub", content=[SimpleNamespace(type="text", text=text)])
        outer = self

        class Messages:
            def create(self, **kwargs):
                outer.calls.append(kwargs)
                return reply

        self.beta = SimpleNamespace(messages=Messages())


def test_the_claude_writer_asks_in_the_schema_and_returns_its_answer_unjudged():
    stub = StubClient(json.dumps(raw()))
    view, schema = answer_view(QUESTION, SEEN, FOUND), answer_schema([s.id for s in FOUND])
    reading = ClaudeAssistant("claude-opus-5-5", client=stub).answer_question(view, schema)
    assert reading.raw == raw() and reading.writer == "anthropic" and reading.model == "claude-opus-5-5" and reading.reason is None
    [call] = stub.calls
    assert call["output_config"] == {"effort": "low", "format": {"type": "json_schema", "schema": schema}}
    assert instructions(call) == ANSWER_SYSTEM and "give no reason of your own" in instructions(call) and "never mention a language model" in instructions(call)
    assert "at most three short, plain sentences of at most 25 words" in instructions(call) and "The first sentence is the answer on its own in at most nine words" in instructions(call)
    assert "Never trail off" in instructions(call) and "When the view holds 'refused'" in instructions(call)  # ADR-0102 amendment 10
    assert json.loads(call["messages"][0]["content"]) == view


def test_a_model_that_does_not_answer_writes_nothing_and_the_template_writes_nothing():
    declined = ClaudeAssistant("m", client=StubClient("", stop_reason="refusal")).answer_question({}, answer_schema([]))
    assert declined.raw is None and declined.writer == "template" and "declined" in declined.reason
    assert ClaudeAssistant("m", client=StubClient("Ply 4 fails first.")).answer_question({}, answer_schema([])).reason == "the model's answer was not the JSON asked for"
    assert TemplateAssistant().answer_question({}, {}).raw is None


# --------------------------------------------------------------------------------------------- the endpoint, on our own theory pages

client = TestClient(app, headers={"X-Anisotropy-Actor": "studio"})  # no lifespan: nothing recorded
ASKED = {"question": "what is the Tsai-Hill failure index, and why does ply 4 fail first by it?", "facts": FACTS}
PAGES = [section for section, _ in find(ASKED["question"], limit=SECTIONS_SHOWN)]


def test_the_question_finds_the_failure_section_of_our_own_pages_and_a_reason():
    cited = {section.id: section.cited() for section in PAGES}  # which of the three is first moves as the pages are edited
    assert len(PAGES) == SECTIONS_SHOWN and cited["engine:5-failure"] == "Laminate theory, 5. Failure"
    assert "Reasons behind a result, Why the failure criteria give different factors" in cited.values()


def test_with_no_model_no_answer_is_written_and_the_sections_found_are_named(monkeypatch):
    monkeypatch.setattr(app.state, "assistant", TemplateAssistant(), raising=False)
    body = client.post("/v1/workspace/result-answers", json=ASKED).json()
    assert body["writer"] == "template" and body["model"] is None and body["prose"] == [] and body["covered"] is False
    assert body["withheld"] is False and body["reason"] is None and body["run_id"] is None
    assert {"id": "engine:5-failure", "document": "Laminate theory", "title": "5. Failure"} in body["sources"]
    assert [s["id"] for s in body["sources"]] == [s.id for s in PAGES]


def test_the_endpoint_returns_the_answer_the_guard_keeps_with_its_sections_and_the_model_saw_no_name(monkeypatch):
    stub = StubClient(json.dumps(raw(sections=("engine:5-failure",))))
    monkeypatch.setattr(app.state, "assistant", ClaudeAssistant("claude-opus-5-5", client=stub), raising=False)
    body = client.post("/v1/workspace/result-answers", json=ASKED).json()
    assert body["writer"] == "anthropic" and body["model"] == "claude-opus-5-5" and body["prose"] == [GOOD] and body["covered"] is True
    assert body["sources"] == [{"id": "engine:5-failure", "document": "Laminate theory", "title": "5. Failure"}] and body["withheld"] is False
    seen = json.loads(stub.calls[0]["messages"][0]["content"])
    assert seen == answer_view(ASKED["question"], SEEN, PAGES) and "IM7-UNT-L1" not in stub.calls[0]["messages"][0]["content"]
    assert "<!-- code:" not in stub.calls[0]["messages"][0]["content"]
    assert stub.calls[0]["output_config"]["format"]["schema"]["properties"]["sections"]["items"]["enum"] == [s.id for s in PAGES]


def test_an_answer_the_guard_sets_aside_comes_back_as_no_answer_with_the_sections_found(monkeypatch):
    stub = StubClient(json.dumps(raw("Ply 4 fails first because its 73 MPa matrix strength is reached.")))
    monkeypatch.setattr(app.state, "assistant", ClaudeAssistant("m", client=stub), raising=False)
    body = client.post("/v1/workspace/result-answers", json=ASKED).json()
    assert body["prose"] == [] and body["withheld"] is True and "73" in body["reason"] and body["writer"] == "template" and body["model"] is None
    assert [s["id"] for s in body["sources"]] == [s.id for s in PAGES] and body["covered"] is False
    monkeypatch.setattr(app.state, "assistant", ClaudeAssistant("m", client=StubClient("", stop_reason="refusal")), raising=False)
    declined = client.post("/v1/workspace/result-answers", json=ASKED).json()
    assert declined["prose"] == [] and declined["withheld"] is False and "declined" in declined["reason"]


class SequenceClient(StubClient):
    """A stand-in that answers each call with the next of the texts given, the last one again once they run out."""

    def __init__(self, *texts):
        super().__init__()
        replies = [SimpleNamespace(stop_reason="end_turn", model="claude-stub", content=[SimpleNamespace(type="text", text=t)]) for t in texts]
        outer = self

        class Messages:
            def create(self, **kwargs):
                outer.calls.append(kwargs)
                return replies[min(len(outer.calls), len(replies)) - 1]

        self.beta = SimpleNamespace(messages=Messages())


BENT_ASKED = {"question": UNDER_TOP, "facts": BENT}
RIGHT = "It is 2.795 MPa in size. Between plies 3 and 4, at z 0.1829, it is −2.795 MPa on the left and 2.795 MPa on the right."


@pytest.mark.parametrize("first", ["It is 3.513 MPa magnitude...", "It is 3.513 MPa in size."])
def test_an_answer_cut_short_or_read_elsewhere_is_asked_for_once_more_with_why(first, monkeypatch):
    stub = SequenceClient(json.dumps({"answer": first, "covered": False, "sections": []}), json.dumps({"answer": RIGHT, "covered": False, "sections": []}))
    monkeypatch.setattr(app.state, "assistant", ClaudeAssistant("m", client=stub), raising=False)
    body = client.post("/v1/workspace/result-answers", json=BENT_ASKED).json()
    assert body["prose"] == list(_sentences(RIGHT)) and body["withheld"] is False and body["writer"] == "anthropic" and body["reason"] is None
    first_view, second_view = (json.loads(c["messages"][0]["content"]) for c in stub.calls)
    assert "refused" not in first_view and second_view["refused"]["answer"] == first
    assert second_view["refused"]["reason"] in (CUT_SHORT, answer_guard({"answer": first}, UNDER_TOP, model_view_of_facts(BENT), []).reason)
    assert {k: v for k, v in second_view.items() if k != "refused"} == first_view


def test_an_answer_set_aside_twice_is_no_answer_and_the_model_is_asked_only_twice(monkeypatch):
    stub = SequenceClient(json.dumps({"answer": "It is 3.513 MPa magnitude...", "covered": False, "sections": []}))
    monkeypatch.setattr(app.state, "assistant", ClaudeAssistant("m", client=stub), raising=False)
    body = client.post("/v1/workspace/result-answers", json=BENT_ASKED).json()
    assert len(stub.calls) == 2 and body["prose"] == [] and body["withheld"] is True and body["reason"] == CUT_SHORT and body["writer"] == "template"
    stub = SequenceClient(json.dumps(raw("Ply 4 fails first because its 73 MPa matrix strength is reached.")))
    monkeypatch.setattr(app.state, "assistant", ClaudeAssistant("m", client=stub), raising=False)
    assert client.post("/v1/workspace/result-answers", json=ASKED).json()["withheld"] is True and len(stub.calls) == 1  # a number is not asked again


def test_an_answer_with_its_value_late_gives_way_only_to_one_with_nothing_to_mend(monkeypatch):
    asked = {"question": LARGEST, "facts": BENT}
    stub = SequenceClient(json.dumps({"answer": LATE, "covered": False, "sections": []}), json.dumps({"answer": FIRST, "covered": False, "sections": []}))
    monkeypatch.setattr(app.state, "assistant", ClaudeAssistant("m", client=stub), raising=False)
    body = client.post("/v1/workspace/result-answers", json=asked).json()
    assert body["prose"] == list(_sentences(FIRST)) and body["withheld"] is False and body["reason"] is None and len(stub.calls) == 2
    assert json.loads(stub.calls[1]["messages"][0]["content"])["refused"] == {"answer": LATE, "reason": VALUE_LATE}
    for second in (LATE, "It is 3.513 MPa magnitude...", "It is 9.999 MPa."):  # late again, cut short, or a number of its own: the first stands
        stub = SequenceClient(json.dumps({"answer": LATE, "covered": False, "sections": []}), json.dumps({"answer": second, "covered": False, "sections": []}))
        monkeypatch.setattr(app.state, "assistant", ClaudeAssistant("m", client=stub), raising=False)
        body = client.post("/v1/workspace/result-answers", json=asked).json()
        assert body["prose"] == list(_sentences(LATE)) and body["withheld"] is False and body["reason"] is None and len(stub.calls) == 2


def test_a_question_no_page_holds_a_word_of_is_answered_from_the_sheet_alone(monkeypatch):
    stub = StubClient(json.dumps({"answer": "This is not about the result. Ask why a ply is loaded as it is.", "covered": False}))
    monkeypatch.setattr(app.state, "assistant", ClaudeAssistant("m", client=stub), raising=False)
    body = client.post("/v1/workspace/result-answers", json={**ASKED, "question": "zzz qqq?"}).json()
    assert len(body["prose"]) == 2 and body["sources"] == [] and body["covered"] is False
    assert "sections" not in stub.calls[0]["output_config"]["format"]["schema"]["properties"]


@pytest.mark.parametrize("change, where", [
    ({"question": ""}, "question"),
    ({"question": "x" * (MAX_MESSAGE + 1)}, "question"),
    ({"facts": {}}, "facts"),
    ({"facts": {"nested": {"a": 1}}}, "facts"),
    ({"facts": {"notes": "x" * 50_000}}, "longer than"),
    ({"job_id": "0f3a2c9e-6b1d-4d2a-9c1e-7a5b3d2f1e00"}, "job_id"),
])
def test_a_malformed_request_is_refused(change, where, monkeypatch):
    monkeypatch.setattr(app.state, "assistant", TemplateAssistant(), raising=False)
    refused = client.post("/v1/workspace/result-answers", json={**ASKED, **change})
    assert refused.status_code == 422 and where in json.dumps(refused.json())
    assert TestClient(app).post("/v1/workspace/result-answers", json=ASKED).status_code == 422  # the actor is required


@pytest.fixture
def recording(empty_runs, monkeypatch):
    monkeypatch.setenv(RECORDING_VARIABLE, "on")
    monkeypatch.setenv(DATABASE_VARIABLE, TEST_URL)
    with TestClient(app, headers={"X-Anisotropy-Actor": "studio"}) as recorded:
        yield recorded


@needs_test_database
def test_an_answer_is_recorded_with_the_question_the_facts_digest_the_sections_and_the_model(recording, monkeypatch):
    stub = StubClient(json.dumps(raw()))
    monkeypatch.setattr(app.state, "assistant", ClaudeAssistant("claude-opus-5-5", client=stub), raising=False)
    body = recording.post("/v1/workspace/result-answers", json=ASKED).json()
    run = recording.get(f"/v1/runs/{body['run_id']}").json()
    digest = hashlib.sha256(json.dumps(SEEN, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
    assert run["endpoint"] == "/v1/workspace/result-answers"
    assert run["inputs"] == {"question": ASKED["question"], "facts_sha256": digest, "sections": [s.id for s in PAGES]}
    assert run["llm_provider"] == "anthropic" and run["llm_model_version"] == "claude-opus-5-5" and run["response"]["prose"] == [GOOD]


# --------------------------------------------------------------------------- the sections themselves, for a reader whose own model writes

def test_a_question_is_handed_the_sections_it_finds_with_their_text_and_no_code_marker():
    body = client.post("/v1/workspace/theory-sections", json={"question": ASKED["question"]}).json()
    assert [s["id"] for s in body["sections"]] == [s.id for s in PAGES] and body["run_id"] is None
    failure = next(s for s in body["sections"] if s["id"] == "engine:5-failure")
    assert failure["document"] == "Laminate theory" and failure["title"] == "5. Failure"
    assert failure["text"] == next(s for s in PAGES if s.id == "engine:5-failure").shown and "Tsai-Hill" in failure["text"]
    assert all("<!-- code:" not in s["text"] for s in body["sections"])
    one = client.post("/v1/workspace/theory-sections", json={"question": ASKED["question"], "limit": 1}).json()
    assert [s["id"] for s in one["sections"]] == [PAGES[0].id]
    assert client.post("/v1/workspace/theory-sections", json={"question": "zzz qqq?"}).json()["sections"] == []


def test_a_parts_question_searches_the_parts_shelf_and_a_coupons_does_not():
    # ADR-0127 amendment 1: `about="part"` is the part's chat's search (and the MCP server's part tool's): the part's theory, the page
    # "Thin-walled parts" and the wing's and the repair's reference pages; a coupon's question never finds the page
    asked = "is the joint between the spar and the skin modelled"
    part = client.post("/v1/workspace/theory-sections", json={"question": asked, "about": "part", "limit": 3}).json()["sections"]
    assert part[0]["id"] == "parts:joints-between-walls" and part[0]["document"] == "Thin-walled parts" and "<!-- also" not in part[0]["text"]
    assert part[1]["id"] == "rules:spar-caps-and-webs"  # a reference page of the wing's, searched with it
    coupon = client.post("/v1/workspace/theory-sections", json={"question": asked}).json()["sections"]
    assert not any(s["id"].startswith(("parts:", "rules:", "fea:15-", "fea:16-", "fea:17-")) for s in coupon)


def test_any_projects_question_can_search_the_one_shelf_of_pages_materials_and_worked_examples():
    # ADR-0211: `about="all"` is the one search every agent calls (the MCP server's search_references): every page of every subject, the
    # library's materials in words only and our own worked examples, each with its source; no other search finds a material or an example
    asked = "which library material is a glass fabric with a paste adhesive"
    shelf = client.post("/v1/workspace/theory-sections", json={"question": asked, "about": "all", "limit": 4}).json()["sections"]
    assert shelf[0]["id"] == "materials:7781-ea9396" and shelf[0]["document"] == "Material library" and "Source: " in shelf[0]["text"]
    example = client.post("/v1/workspace/theory-sections", json={"question": "is there a worked example of a sandwich wing", "about": "all"}).json()
    assert example["sections"][0]["id"] == "examples:constructed-straight-sandwich-wing" and example["sections"][0]["document"] == "Worked examples"
    repaired = client.post("/v1/workspace/theory-sections", json={"question": "how was a skin with its hat stiffener cut through repaired", "about": "all", "limit": 4}).json()
    published = [s for s in repaired["sections"] if s["id"].startswith("worked-repairs:")]  # after the shelf's four, in places of their own (ADR-0242)
    assert repaired["sections"][4:] == published and published[0]["id"] == "worked-repairs:hat-stiffened-panel-splice"
    for about in ("coupon", "wing", "repair", "part"):
        found = client.post("/v1/workspace/theory-sections", json={"question": asked, "about": about, "limit": 5}).json()["sections"]
        assert not any(s["id"].startswith(("materials:", "examples:")) for s in found), about
    assert client.post("/v1/workspace/theory-sections", json={"question": asked, "about": "every"}).status_code == 422


@pytest.mark.parametrize("change, where", [({"question": ""}, "question"), ({"question": "x" * 2001}, "question"), ({"limit": 0}, "limit"),
                                           ({"limit": 6}, "limit"), ({"facts": {"a": 1}}, "facts")])
def test_a_malformed_request_for_sections_is_refused(change, where):
    refused = client.post("/v1/workspace/theory-sections", json={"question": ASKED["question"], **change})
    assert refused.status_code == 422 and where in json.dumps(refused.json())
    assert TestClient(app).post("/v1/workspace/theory-sections", json={"question": ASKED["question"]}).status_code == 422  # the actor is required


@needs_test_database
def test_the_sections_found_are_recorded_by_their_ids_and_never_their_text(recording):
    body = recording.post("/v1/workspace/theory-sections", json={"question": ASKED["question"]}, headers={"X-Anisotropy-Actor": "assistant"})
    run = recording.get(f"/v1/runs/{body.json()['run_id']}").json()
    assert body.headers["X-Anisotropy-Run-Id"] == body.json()["run_id"] and run["actor"] == "assistant"
    assert run["endpoint"] == "/v1/workspace/theory-sections" and run["inputs"] == {"question": ASKED["question"]}
    assert run["response"] == {"sections": [s.id for s in PAGES]}


def test_the_way_the_supports_push_is_named_for_them_in_a_result_solved_before_too():
    """ADR-0099 amendment 17: under its old name, `sense`, an answer gave the supports' push as the load's."""
    old = {"applied": 6.0, "applied_direction": "along z", "sense": "pushing the plate up", "reaction_set": "the supports"}
    seen = model_view_of_facts(old)
    assert seen == {"applied": 6.0, "applied_direction": "along z", "reaction_sense": "pushing the plate up", "reaction_set": "the supports"}
    assert model_view_of_facts(seen) == seen
