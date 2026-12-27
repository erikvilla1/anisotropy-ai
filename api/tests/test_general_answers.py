"""A question asked in the FEA section before anything is set up (ADR-0124): what the model is shown, the schema it answers in, the guard
on its answer and on the kind of work it names, the Claude writer behind a stand-in client, and the endpoint on our own theory pages.
Nothing here calls a model."""

import importlib.util
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from anisotropy_api.assistant import GENERAL_SYSTEM, ClaudeAssistant, TemplateAssistant
from anisotropy_api.general_answers import NONE, general_guard, general_schema, general_view
from anisotropy_api.main import app
from anisotropy_api.missed import OTHER, TOPICS, topic_of
from anisotropy_api.result_answers import MAX_ANSWER, SECTIONS_SHOWN
from anisotropy_api.schemas import MAX_MESSAGE
from anisotropy_api.settings import DATABASE_VARIABLE, RECORDING_VARIABLE
from anisotropy_api.theory import GAPS, PART_BESIDE, Section, find, find_at_start, find_for_chat, material_sections, shelf_sections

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
SHOWN = [section for section, _ in find_for_chat(ASKED["question"], limit=SECTIONS_SHOWN)]  # those pages, then the shelf's (ADR-0242)


def test_the_question_finds_the_shell_sections_of_our_own_pages():
    assert len(PAGES) == SECTIONS_SHOWN and all(section.id.startswith("fea:8-") for section in PAGES)


FOLLOWED = "fea:20-a-part-s-walls-solved-on-our-own-shell-20-18-a-part-s-plies-followed-to-failure"
SOFTENED = "fea:20-a-part-s-walls-solved-on-our-own-shell-20-19-a-part-s-plies-softened-by-their-fracture-energies"


@pytest.mark.parametrize(("question", "first"), [
    ("How do I find what load my panel finally carries after its first ply fails, and which plies fail on the way?", FOLLOWED),
    ("The ultimate load my panel carries at its hole changes as I refine the mesh. How do I get one that settles, and which fracture "
     "energies does it use?", SOFTENED),
])
def test_a_gap_is_said_only_after_the_parts_own_theory_was_looked_in(question, first):
    """The pages of no one subject find their list of what is not modeled for these; the part's theory holds the answer, so its
    sections lead, and everything the plain pages found stays behind them (ADR-0124 amendment 5)."""
    plain = [section for section, _ in find(question, limit=SECTIONS_SHOWN)]
    assert plain[0].title == GAPS
    found = [section for section, _ in find_at_start(question, limit=SECTIONS_SHOWN)]
    assert found[0].id == first and found[PART_BESIDE:] == plain and len(found) == PART_BESIDE + SECTIONS_SHOWN
    assert all(section.subject in ("part", "our-shell") for section in found[:PART_BESIDE])


def test_a_question_of_what_is_not_modeled_still_reads_every_list_it_found():
    """Both pages' lists hold what a repair leaves out in hot and wet conditions; the part's sections are placed beside them and
    take the place of neither."""
    question = "can the repair model hot wet conditions or fatigue"
    plain = [section for section, _ in find(question, limit=SECTIONS_SHOWN)]
    assert {section.id for section in plain} >= {"fea:not-modeled-yet", "engine:not-modeled-yet"}
    found = [section for section, _ in find_at_start(question, limit=SECTIONS_SHOWN)]
    assert found[-len(plain):] == plain


def test_a_question_the_pages_answer_finds_what_it_found_before():
    assert [section for section, _ in find_at_start(ASKED["question"], limit=SECTIONS_SHOWN)] == PAGES
    assert find_at_start("zzzz qqqq", limit=SECTIONS_SHOWN) == []


def test_the_endpoint_shows_the_parts_theory_ahead_of_the_list_of_gaps(monkeypatch):
    monkeypatch.setattr(app.state, "assistant", TemplateAssistant(), raising=False)
    body = client.post("/v1/workspace/questions", json={"question": "How do I find what load my panel finally carries after its first ply fails?",
                                                        "kinds": ["coupon"]}).json()
    assert body["sources"][0]["id"] == FOLLOWED and GAPS in [source["title"] for source in body["sources"]]


def test_the_list_of_gaps_no_longer_says_a_ply_cannot_soften_or_a_pull_has_no_mesh_study():
    gaps = next(section for section in find("plies followed to failure not modeled", limit=40) if section[0].id == "fea:not-modeled-yet")[0]
    line = next(line for line in gaps.text.splitlines() if line.startswith("- For plies followed to failure"))
    assert "20.19" in line and "solved on three meshes" in line and "a ply that softens over a fracture energy (the discount is at once)" not in line


def test_with_no_model_no_answer_is_written_and_the_sections_found_are_named(monkeypatch):
    monkeypatch.setattr(app.state, "assistant", TemplateAssistant(), raising=False)
    body = client.post("/v1/workspace/questions", json=ASKED).json()
    assert body["writer"] == "template" and body["model"] is None and body["prose"] == [] and body["covered"] is False and body["start"] is None
    assert [s["id"] for s in body["sources"]][:len(PAGES)] == [s.id for s in PAGES] and body["run_id"] is None


def test_the_endpoint_returns_the_answer_the_guard_keeps_and_the_kind_named(monkeypatch):
    first = PAGES[0].id
    stub = StubClient(json.dumps(raw(sections=(first,), start="coupon")))
    monkeypatch.setattr(app.state, "assistant", ClaudeAssistant("claude-opus-5-5", client=stub), raising=False)
    body = client.post("/v1/workspace/questions", json={**ASKED, "kinds": ["coupon", "coupon"]}).json()
    assert body["writer"] == "anthropic" and body["prose"] == [GOOD] and body["covered"] is True and body["start"] == "coupon"
    assert [s["id"] for s in body["sources"]] == [first]
    assert json.loads(stub.calls[0]["messages"][0]["content"]) == general_view(ASKED["question"], SHOWN, ["coupon"])  # each kind once
    assert stub.calls[0]["output_config"]["format"]["schema"]["properties"]["start"]["enum"] == ["coupon", NONE]


def test_an_answer_the_guard_sets_aside_comes_back_as_the_sections_found(monkeypatch):
    stub = StubClient(json.dumps(raw("A shell has 4 nodes.", start="coupon")))
    monkeypatch.setattr(app.state, "assistant", ClaudeAssistant("m", client=stub), raising=False)
    body = client.post("/v1/workspace/questions", json=ASKED).json()
    assert body["prose"] == [] and body["withheld"] is True and body["writer"] == "template" and body["start"] == "coupon"
    assert [s["id"] for s in body["sources"]] == [s.id for s in SHOWN]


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


def test_a_bolted_joints_question_is_answered_from_its_own_theory_and_any_other_as_before(monkeypatch):
    # ADR-0236: a page names its subject, whose sections stay out of a search that names none
    monkeypatch.setattr(app.state, "assistant", TemplateAssistant(), raising=False)
    first = lambda question, **about: [s["id"] for s in client.post("/v1/workspace/questions", json={"question": question, **about}).json()["sources"]][:1]  # noqa: E731
    for question in ("Why do the end bolts carry more than the middle ones?", "what is bearing?", "What does net section mean?", "what is the half-joint method?"):
        assert first(question, about="repair") == ["engine:19-bolted-joint"] != first(question), question
    assert first("what is a first ply failure envelope?", about="repair")  # what its own pages do not hold, every page is asked
    assert client.post("/v1/workspace/questions", json={"question": "why?", "about": "wing"}).status_code == 422


# --------------------------------------------------------------------------------------------- the whole library beside the pages (ADR-0242)

def test_a_published_repair_is_shown_after_the_pages_and_comes_back_with_its_report_page_and_link(monkeypatch):
    question, told = "how do people repair a cracked carbon spar cap with bolts?", "worked-repairs:bolted-spar-cap-splice"
    answer = "It is a published example: metal splice plates were bolted over the cap, and the joint was then tested."
    stub = StubClient(json.dumps(raw(answer, sections=(told,))))
    monkeypatch.setattr(app.state, "assistant", ClaudeAssistant("m", client=stub), raising=False)
    body = client.post("/v1/workspace/questions", json={"question": question, "kinds": ["coupon"]}).json()
    shown = json.loads(stub.calls[0]["messages"][0]["content"])["sections"]
    pages = [section.id for section, _ in find_at_start(question, limit=SECTIONS_SHOWN)]
    assert [s["id"] for s in shown][:len(pages)] == pages and told in [s["id"] for s in shown]
    [source] = body["sources"]
    assert body["prose"] and source["id"] == told and "printed page" in source["cited"] and source["url"].startswith("https://")


def test_a_number_a_model_copies_from_anywhere_in_the_library_sets_the_answer_aside():
    found = [section for section, _ in find_for_chat("how do people repair a cracked carbon spar cap with bolts?", limit=SECTIONS_SHOWN)]
    kept = general_guard(raw("The spliced cap reached 95 % of its strength.", sections=("worked-repairs:bolted-spar-cap-splice",)), "how strong was it?", found, [])
    assert kept.prose == () and kept.withheld


@pytest.mark.parametrize("answer, stands", [
    ("EA 9396 is a paste adhesive, tested hot and wet too.", True),  # the name of a material shown is no value
    ("EA9396 on a 7781/EA 9396 fabric is a paste adhesive.", True),  # however it is spaced
    ("EA 9396 carries 9396 psi.", False),  # its figures as a value are one
    ("EA 9360 is a paste adhesive.", False),  # a material it was not shown
])
def test_a_materials_name_is_read_past_and_its_figures_as_a_value_are_not(answer, stands):
    found = [section for section in material_sections() if section.id in ("materials:ea-9396", "materials:7781-ea9396")]
    assert len(found) == 2
    assert bool(general_guard(raw(answer, sections=("materials:ea-9396",)), "tell me about that adhesive", found, []).prose) is stands


def shown(*ids):
    return [section for section in shelf_sections() if section.id in ids]


@pytest.mark.parametrize("sections, answer, stands", [
    # a figure of a name shown is a designation, and with a unit it is a value
    (("materials:aluminum-core",), "One is a 5052 aluminium honeycomb.", True),
    (("materials:aluminum-core",), "It carries 5052 psi.", False),
    (("materials:aluminum-core",), "It is 3.1 lb per cubic foot.", False),
    # a library material named in the text of an example shown
    (("examples:constructed-straight-sandwich-wing",), "Yes, one with AS4/3501-6 skins.", True),
    (("examples:constructed-straight-sandwich-wing",), "Yes, one of 1.8 m half span.", False),
    # the temperature a dataset shown was tested at, with its unit, and no other
    (("materials:im7-8552",), "Use the hot and wet set, tested at 250 °F.", True),
    (("materials:im7-8552",), "The cold set was tested at −65 °F.", True),
    (("materials:im7-8552",), "Use the hot and wet set, tested at 180 °F.", False),
    (("materials:im7-8552",), "Its strength is 250 MPa.", False),
    (("materials:im7-8552",), "The panels were soaked at 160 °F.", False),
    # what an airfoil's name says of its shape
    (("airfoils:naca-2412",), "Its camber is 2 % at 40 percent of the chord, and it is 12% thick.", True),
    (("airfoils:naca-2412",), "It is 15 % thick.", False),
    (("airfoils:naca-2412",), "Its lift coefficient is 12.", False),
    # the year and the document number that name a source shown, and no number of the source
    (("materials:im7-8552",), "Use the NCAMP 2019 measured means of the hot and wet set.", True),
    (("materials:im7-8552",), "They are in NCP-RP-2009-028.", True),
    (("materials:im7-8552",), "Use the NCAMP 2018 measured means.", False),
    (("materials:im7-8552",), "Its strength is 2019 MPa.", False),
    (("materials:im7-8552",), "Its modulus is 28.", False),
    (("airfoils:naca-2412",), "It is drawn from NACA Report 460 of 1933.", True),
    (("airfoils:naca-2412",), "Its lift is 460.", False),
])
def test_a_name_and_a_condition_are_read_past_and_a_value_is_not(sections, answer, stands):
    found = shown(*sections)
    assert len(found) == len(sections)
    assert bool(general_guard(raw(answer, sections=sections), "tell me about that", found, []).prose) is stands


def test_every_material_is_found_by_its_whole_name_among_the_first_two():
    shelf = shelf_sections()
    for section in material_sections():
        for name in (section.title, section.title.replace(" / ", "/")):
            assert section.id in [s.id for s, _ in find(f"what is {name}?", among=shelf, limit=2)], name


def test_the_chat_is_shown_the_right_section_for_most_questions_and_never_loses_one_its_pages_found():
    from reference_questions import entries

    right = 0
    questions = entries()[::3]
    for entry in questions:
        pages = [section.id for section, _ in find_at_start(entry["question"], limit=SECTIONS_SHOWN)]
        shown = [section.id for section, _ in find_for_chat(entry["question"], limit=SECTIONS_SHOWN)]
        assert shown[:len(pages)] == pages and len(set(shown)) == len(shown), entry["question"]
        right += entry["section"] in shown
    assert right >= 0.8 * len(questions), (right, len(questions))  # 239 of all 280, where the pages alone find 47


# --------------------------------------------------------------------------------------------- the missed list (ADR-0242)

def test_a_missed_question_is_kept_as_a_topic_of_ours_and_nothing_a_person_wrote():
    assert topic_of("How do I prep the surface, sand it or use plasma?") == "surface preparation"
    assert topic_of("zzqx for Jane Doe, part 4471-B") == OTHER
    assert {topic_of(question) for question in ("my flap 1234 has a dent", "does Acme's bolt slip", "")} <= {*TOPICS, OTHER}
    listed = json.loads((Path(__file__).resolve().parents[2] / "library" / "missed-topics.json").read_text(encoding="utf-8"))
    assert listed["missed"] and all(set(row) == {"topic", "questions"} and row["topic"] in {*TOPICS, OTHER} for row in listed["missed"])


@needs_test_database
def test_an_answer_our_library_did_not_cover_is_recorded_with_its_topic_and_one_it_covered_without(recording, monkeypatch):
    kept = []
    for covered in (False, True):
        stub = StubClient(json.dumps(raw(covered=covered, sections=(PAGES[0].id,))))
        monkeypatch.setattr(app.state, "assistant", ClaudeAssistant("m", client=stub), raising=False)
        body = recording.post("/v1/workspace/questions", json=ASKED).json()
        assert "missed" not in body  # the list's, not the page's
        kept.append(recording.get(f"/v1/runs/{body['run_id']}").json()["response"].get("missed"))
    assert kept == [topic_of(ASKED["question"]), None]
    script = Path(__file__).resolve().parents[2] / "scripts" / "missed-topics.py"  # the list reads the topic back, and counts it
    spec = importlib.util.spec_from_file_location("missed_topics_under_test", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert dict(module.live(TEST_URL)) == {topic_of(ASKED["question"]): 1}
