"""The question banks of the assistant (ADR-0121), as the API meets them: the theory sections a question of why finds, what a model's
reading of a question may name, and that every route the chat's readers reach is asked about. The banks are the JSON files in
`tests/assistant-questions/`; the page's side is `tests/assistant-questions.test.ts`, the MCP server's `mcp-server/tests/test_questions.py`.
Nothing here calls a model."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from anisotropy_api.main import app
from anisotropy_api.result_answers import SECTIONS_SHOWN
from anisotropy_api.result_questions import KINDS, QUANTITIES, SENSES
from anisotropy_api.theory import find, part_sections, repair_entry_sections, repair_sections, sections, wing_sections

BANKS = Path(__file__).resolve().parents[2] / "tests" / "assistant-questions"
ALL = [json.loads(path.read_text(encoding="utf-8")) for path in sorted(BANKS.glob("*.json"))]
LIVE = [bank for bank in ALL if not bank.get("waiting")]
QUESTIONS = [(bank["feature"], q) for bank in LIVE for q in bank["questions"]]

# The orchestrator's bank waits for the page's harness and is graded by its own (`scripts/orchestrator_bank.py`, ADR-0191 amendment 1):
# a repair's request routes are reached by its questions on the repair's page.
STAGED_REPAIR = any(q["page"] == "repair" and q["route"] in ("stages", "next") for bank in ALL if bank["feature"] == "orchestrator"
                    for q in bank["questions"])
STAGED_JOINT = any(q["page"] == "joint" and q["route"] in ("stages", "next") for bank in ALL if bank["feature"] == "orchestrator"
                   for q in bank["questions"])

# The bank of the start of a part from words waits for the start box to send a statement there (ADR-0206 amendment 1); it is graded by
# its own (`scripts/part_start_bank.py`), and its questions reach the route.
STARTED = any(q["route"] == "start" for bank in ALL if bank["feature"] == "part-start" for q in bank["questions"])

# The Reader's bank is graded field by field by its own (`scripts/plate_reading_bank.py`, ADR-0232); its questions reach the routes a
# reading is made, settled and confirmed on (ADR-0233).
READ = any(q["route"] == "read" for bank in ALL if bank["feature"] == "plate-reading" for q in bank["questions"])
REPAIRS_READ = any(q["route"] == "read" for bank in ALL if bank["feature"] == "repair-reading" for q in bank["questions"])

# Every route under /v1/workspace/ and the questions that reach it. A new route fails the last test below until a bank asks something
# that reaches it and a line here says which.
REACHED_BY = {
    "/v1/workspace/assistant": lambda q: True,  # the page asks once whether a model reads; every question meets it
    "/v1/workspace/proposals": lambda q: bool(q.get("live", {}).get("proposals") or q.get("live", {}).get("plate")),
    "/v1/workspace/result-questions": lambda q: bool(q.get("live", {}).get("request")),
    "/v1/workspace/result-answers": lambda q: q["route"] == "why",
    "/v1/workspace/theory-sections": lambda q: bool(q.get("sections")),
    "/v1/workspace/questions": lambda q: q["route"] == "general",  # the FEA assistant of a blank project (ADR-0124)
    "/v1/workspace/setup": lambda q: q.get("mcp", {}).get("tool") == "read_plate",  # the tools over a setup (ADR-0143): the MCP server's today
    "/v1/workspace/setup-changes": lambda q: q.get("mcp", {}).get("tool") == "preview_plate_change",
    "/v1/workspace/shape": lambda q: q.get("mcp", {}).get("tool") == "read_shape",  # a shape as CAD reads and changes it (ADR-0148)
    "/v1/workspace/shape-changes": lambda q: q.get("mcp", {}).get("tool") == "preview_shape_change",
    # a repair's plan (ADR-0144, step 5): on the repair's page, with a model reading, a sentence of a change or a sweep with a solve, the
    # bond or an answer is planned with the repair the page holds; its card reads the plan again (after a 409), approves it and reports
    # each answer step
    "/v1/workspace/repair-requests": lambda q: STAGED_REPAIR,  # a repair's sentence worked as stages (ADR-0191 amendment 10)
    "/v1/workspace/repair-requests/{request_id}": lambda q: STAGED_REPAIR,
    "/v1/workspace/repair-requests/{request_id}/advance": lambda q: STAGED_REPAIR,
    "/v1/workspace/repair-requests/{request_id}/stages/{n}/change": lambda q: STAGED_REPAIR,
    "/v1/workspace/joint-requests": lambda q: STAGED_JOINT,  # a joint's sentence worked as stages (ADR-0191 amendment 11)
    "/v1/workspace/joint-requests/{request_id}": lambda q: STAGED_JOINT,
    "/v1/workspace/joint-requests/{request_id}/advance": lambda q: STAGED_JOINT,
    "/v1/workspace/joint-requests/{request_id}/stages/{n}/change": lambda q: STAGED_JOINT,
    "/v1/workspace/repair-plans": lambda q: q["route"] == "repair-plan",
    "/v1/workspace/repair-plans/{plan_id}": lambda q: q["route"] == "repair-plan",
    "/v1/workspace/repair-plans/{plan_id}/approve": lambda q: q["route"] == "repair-plan",
    "/v1/workspace/repair-plans/{plan_id}/steps/{n}": lambda q: q["route"] == "repair-plan",
    # a bonded joint's plan (ADR-0184 amendment 2): on the joint's page, with a model reading, a sentence that states or changes the joint
    # is planned with the joint the page holds; its card reads the plan again (after a 409), approves it and reports each answer step
    "/v1/workspace/joint-plans": lambda q: q["route"] == "joint-plan",
    "/v1/workspace/joint-plans/{plan_id}": lambda q: q["route"] == "joint-plan",
    "/v1/workspace/joint-plans/{plan_id}/approve": lambda q: q["route"] == "joint-plan",
    "/v1/workspace/joint-plans/{plan_id}/steps/{n}": lambda q: q["route"] == "joint-plan",
    # a bolted joint's or patch's plan (ADR-0236): worked by the server at its approval, so its card reports no step
    "/v1/workspace/bolted-plans": lambda q: q["route"] == "bolted-plan",
    "/v1/workspace/bolted-plans/{plan_id}/approve": lambda q: q["route"] == "bolted-plan",
    # a flush scarf's plan (ADR-0243 amendment 2), the same
    "/v1/workspace/scarf-plans": lambda q: q["route"] == "scarf-plan",
    "/v1/workspace/scarf-plans/{plan_id}/approve": lambda q: q["route"] == "scarf-plan",
    # a first draft of a part from one sentence (ADR-0163): the start box, with a model reading, sends a part a template makes and more
    "/v1/workspace/drafts": lambda q: q["route"] == "draft",
    "/v1/workspace/part-starts": lambda q: STARTED,  # a whole problem with no file, read for the shape of its part
    "/v1/workspace/readings": lambda q: READ,  # a stated plate problem read into fields and shown to confirm
    "/v1/workspace/readings/{reading_id}/choices": lambda q: READ,
    "/v1/workspace/readings/{reading_id}/confirm": lambda q: READ,
    # a whole bonded repair read once, shown to confirm and answered (ADR-0254 amendment 1), behind a switch that is off
    "/v1/workspace/repair-readings": lambda q: REPAIRS_READ,
    "/v1/workspace/repair-readings/{reading_id}/choices": lambda q: REPAIRS_READ,
    "/v1/workspace/repair-readings/{reading_id}/confirm": lambda q: REPAIRS_READ,
    # one change to try after a result (ADR-0152): the card after each run, asked for in the chat, or the MCP server's tool
    "/v1/workspace/suggestion": lambda q: q["route"] == "suggest" or q.get("mcp", {}).get("tool") == "suggest_change",
    # a coupon's or a plate's search (ADR-0209 amendment 2): started, then asked for until done, by the MCP server's tool
    "/v1/workspace/searches": lambda q: q.get("mcp", {}).get("tool") == "search_setup_designs",
    "/v1/workspace/searches/{search_id}": lambda q: q.get("mcp", {}).get("tool") == "search_setup_designs",
}


def search_gap(question: dict) -> bool:
    return str(question.get("gap", "")).startswith("search:")


def test_the_banks_are_there_and_the_theory_pages_hold_every_section_a_bank_names():
    assert len(LIVE) >= 10 and len(QUESTIONS) >= 150
    ids = {section.id for section in sections() + repair_entry_sections()}  # the pages and the repair and joint entries (ADR-0217)
    named = {s for _, q in QUESTIONS for s in q.get("sections", [])}
    assert named and named <= ids, f"sections no theory page or entry holds: {sorted(named - ids)}"


@pytest.mark.parametrize(("feature", "question"), [(f, q) for f, q in QUESTIONS if q.get("sections")], ids=lambda v: v["ask"] if isinstance(v, dict) else v)
def test_a_question_of_why_finds_the_section_that_holds_its_reason_among_those_a_model_is_shown(feature, question):
    # the wing's chat searches its theory and the reference pages (ADR-0127, ADR-0128); the repair's its own theory and its page (ADR-0136);
    # the part's its own theory, its page and both (ADR-0127 amendment 1); the repair's also the repair and joint entries (ADR-0217)
    repair = feature in ("repair", "repairs-joints")
    among = part_sections() if question["page"] == "part" else wing_sections() if feature == "wing" else repair_sections() if repair else None
    found = [section.id for section, _ in find(question["ask"], among=among, limit=SECTIONS_SHOWN)]
    missing = [s for s in question["sections"] if s not in found]
    if search_gap(question):
        assert missing, f"{feature}: “{question['ask']}”: the gap “{question['gap']}” is closed; take the mark off"
    else:
        assert not missing, f"{feature}: “{question['ask']}” finds {found}, not {missing}"


def test_what_a_bank_expects_a_model_to_read_is_inside_what_the_page_offers_it():
    for feature, question in QUESTIONS:
        request = question.get("live", {}).get("request")
        if not request:
            continue
        where = f"{feature}: “{question['ask']}”"
        assert request["kind"] in KINDS, where
        assert set(request.get("quantities", [])) <= set(QUANTITIES), where
        assert request.get("sense") in (None, *SENSES), where
        assert all(isinstance(p, int) and p >= 1 for p in request.get("plies", [])), where


def test_every_route_the_chats_readers_reach_is_asked_about():
    routes = sorted({route.path for route in app.routes if getattr(route, "path", "").startswith("/v1/workspace/")})
    unmapped = [path for path in routes if path not in REACHED_BY]
    assert not unmapped, f"workspace routes with no questions: {unmapped}; add questions that reach them and a line in REACHED_BY"
    unasked = [path for path, reaches in REACHED_BY.items() if path in routes and not any(reaches(q) for _, q in QUESTIONS)]
    assert not unasked, f"routes no question reaches: {unasked}"
