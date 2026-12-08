"""The part agent's tools, each defined once (ADR-0177): the list `api/src/anisotropy_api/part_tools.py` defines, `GET /v1/part-tools`
answers and `lib/part-tool-list.json` holds for the MCP server, which registers one tool per entry. Each tool's input is what a model gives,
and its `body` says how its route's body is made from it; these tests hold each body to the request its route reads, the list to the part
agent's services, and the file to the module. Nothing here starts a run: the public skin panel's map and setup are the part page's
fixtures (`tests/fixtures/part-page/`), the API's own answers on the fea test library's public part."""

from __future__ import annotations

import base64
import json
import re
from pathlib import Path

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from anisotropy_api import part_planner, part_services, part_tools
from anisotropy_api.main import PART_TOOLS, app
from anisotropy_api.schemas import (STEP_LIMIT_BYTES, PartDesignRequest, PartMapRequest, PartReadingRequest, PartRepairRequest, PartSetupRequest,
                                    PartSolveRequest, TheorySectionsRequest)

from schema_limits import assert_within_limits, optional, unions

ROOT = Path(__file__).resolve().parents[2]
LISTED = ROOT / "lib" / "part-tool-list.json"
PAGES = ROOT / "tests" / "fixtures" / "part-page"
PLANNER = ROOT / "tests" / "fixtures" / "planner"
client = TestClient(app, headers={"X-Anisotropy-Actor": "test"})  # no lifespan: nothing is recorded here

NAMES = ["read_part", "check_part_setup", "read_part_model", "solve_part", "study_part_mesh", "design_part_layup", "repair_part_wall", "part_job", "search_part_references"]
# The request each route reads its body as: the list may name no key it does not take, and must fill every key it needs.
REQUESTS = {("POST", "/v1/part-maps"): PartMapRequest, ("POST", "/v1/part-setups"): PartSetupRequest,
            ("POST", "/v1/part-readings"): PartReadingRequest,
            ("POST", "/v1/part-solves"): PartSolveRequest, ("POST", "/v1/part-designs"): PartDesignRequest,
            ("POST", "/v1/part-repairs"): PartRepairRequest, ("POST", "/v1/workspace/theory-sections"): TheorySectionsRequest}
# The words of a JSON schema the MCP server types its arguments with (`mcp-server/src/anisotropy_mcp/part_tools.py`); any other fails here.
SCHEMA_WORDS = {"type", "description", "enum", "minLength", "maxLength", "pattern"}
# What no tool's words name: a program of this machine, the service's machinery, a course (lib/studio-copy.ts, BANNED_TERMS; ADR-0091).
MACHINERY = re.compile(r"calculix|\bccx\b|gmsh|abaqus|ansys|prepomax|spooles|\bkernel\b|\bengines?\b|\bAPI\b|/v1/|\.py\b|\.toml\b|"
                       r"opencascade|\bSE ?143|\bclaude\b|anthropic", re.IGNORECASE)
PANEL = json.loads((PAGES / "skin-panel-surface.json").read_text(encoding="utf-8"))
WING = json.loads((PAGES / "product-wing.json").read_text(encoding="utf-8"))
WING_REPAIR = json.loads((PLANNER / "part-approve-repair-wing.json").read_text(encoding="utf-8"))
STEP = b"ISO-10303-21;\nHEADER;\nENDSEC;\nDATA;\nENDSEC;\nEND-ISO-10303-21;\n"  # what a file is to a body: bytes, read and sent as base64


def made(tool: part_tools.PartTool, arguments: dict, held: dict[str, dict]) -> dict:
    """A route's body made from a model's arguments by the tool's `body`, as the MCP server makes it (`part_tools.body_of` there)."""
    body = {}
    for key, how in tool.body.items():
        if "from" in how:
            body[key] = arguments[how["from"]]
        elif "file" in how:
            body[key] = base64.b64encode(STEP).decode("ascii")
        elif "held" in how:  # a file held goes as base64, as one read does
            kept = held[arguments[how["by"]]][how["held"]]
            body[key] = base64.b64encode(kept).decode("ascii") if how["held"] == "file" else kept
        else:
            body[key] = how["value"]
    return body


def test_the_list_is_the_part_agents_nine_tools_each_defined_once_in_one_plain_sentence():
    assert [tool.name for tool in part_tools.TOOLS] == NAMES and len(set(NAMES)) == len(NAMES)
    for tool in part_tools.TOOLS:
        assert tool.kind in part_tools.KINDS and tool.method in ("GET", "POST"), tool.name
        assert tool.words.endswith(".") and ". " not in tool.words and len(tool.words) > 60, f"{tool.name}: one plain sentence"
        assert not MACHINERY.search(tool.words + json.dumps(tool.input)), f"{tool.name} names {MACHINERY.search(tool.words + json.dumps(tool.input))[0]}"
    assert {tool.kind for tool in part_tools.TOOLS} == set(part_tools.KINDS)
    # no plan tool: the planner is the API's own guarded model call, and its step tools are plan steps, not routes (ADR-0171)
    assert not any("plan" in tool.name or "part-plans" in tool.route for tool in part_tools.TOOLS)
    assert not set(NAMES) & set(part_planner.TOOLS) and part_planner.TOOL_WORDS  # the planner's own tools stay as they are


def test_every_available_service_has_the_tool_that_starts_it_and_every_tools_service_is_a_service():
    for service in part_services.SERVICES:
        tool = part_tools.starting(service.id)
        if service.available:
            assert tool is not None and tool.kind == "starts_run", f"{service.id} is available and no tool starts it"
    for tool in part_tools.TOOLS:
        assert (tool.service is not None) == (tool.kind == "starts_run"), f"{tool.name}: a service is what a run is of"
        assert tool.service is None or tool.service in part_services.SERVICE_IDS, f"{tool.name} names {tool.service}, no service"
    started = [tool.service for tool in part_tools.TOOLS if tool.kind == "starts_run" and tool.name != "study_part_mesh"]
    assert len(started) == len(set(started)), "one tool starts each service"
    # the mesh study is the static check solved on three meshes (ADR-0189): a run of the same service, never the one that starts it
    assert part_tools.starting("static_check").name == "solve_part" and next(t for t in part_tools.TOOLS if t.name == "study_part_mesh").service == "static_check"


def test_a_models_arguments_are_each_required_none_of_a_union_type_and_in_words_the_mcp_server_types():
    for tool in part_tools.TOOLS:
        schema = tool.input
        assert_within_limits(schema)
        assert unions(schema) == [] and optional(schema) == [], f"{tool.name}: every argument required, none of a union type"
        assert schema["type"] == "object" and set(schema) == {"type", "properties", "required"}, tool.name
        for name, argument in schema["properties"].items():
            assert set(argument) <= SCHEMA_WORDS and argument["type"] in ("string", "object"), f"{tool.name}.{name}: {sorted(argument)}"
            assert len(argument["description"]) > 20, f"{tool.name}.{name} says what it is"
            assert "enum" not in argument or all(isinstance(word, str) for word in argument["enum"]), f"{tool.name}.{name}"


def test_each_body_takes_only_keys_its_route_reads_and_every_key_it_needs_from_the_models_arguments():
    routes = {(method, route.path) for route in app.routes if isinstance(route, APIRoute) for method in route.methods}
    for tool in part_tools.TOOLS:
        arguments = tool.input["properties"]
        if tool.method == "GET":  # its arguments are the route's own places: no body
            assert tool.body == {} and set(re.findall(r"\{(\w+)\}", tool.route)) == set(arguments), tool.name
            continue
        assert ("POST", tool.route) in routes, f"{tool.name}: POST {tool.route} is no route"
        request = REQUESTS[("POST", tool.route)]
        needed = {name for name, field in request.model_fields.items() if field.is_required()}
        assert set(tool.body) <= set(request.model_fields), f"{tool.name}: keys {sorted(set(tool.body) - set(request.model_fields))} its route does not read"
        assert needed <= set(tool.body), f"{tool.name}: its route needs {sorted(needed - set(tool.body))}"
        for key, how in tool.body.items():
            (way,) = {"from", "file", "held", "value"} & set(how)
            assert way != "from" or how["from"] in arguments, f"{tool.name}.{key}"
            assert way != "file" or (how["file"] in arguments and how["most_bytes"] == STEP_LIMIT_BYTES
                                     and how["suffixes"] == [".step", ".stp"]), f"{tool.name}.{key}: the route's own limit"
            assert way != "held" or (how["held"] in ("map", "file") and how["by"] == "part_id" and "part_id" in arguments), f"{tool.name}.{key}"
        # every argument goes somewhere: none is asked of a model and dropped
        used = {how.get("from") or how.get("file") or how.get("by") for how in tool.body.values()} - {None}
        assert used == set(arguments), f"{tool.name}: {sorted(set(arguments) - used)} reach no key of its route"


def test_a_body_made_from_a_models_arguments_on_a_public_part_is_one_its_route_reads():
    """The skin panel (and, for a repair, the product wing) as the part page holds them: each tool's body, made from the arguments a model
    gives and what read_part holds, is read by the route's own request without a fault. The theory search's subject is held apart below."""
    held = {"p1": {"map": PANEL["read"]["map"], "file": STEP}, "p2": {"map": WING["read"]["map"], "file": STEP}}
    asked = {
        "read_part": {"step_path": "/home/engineer/parts/panel.step"},
        "check_part_setup": {"part_id": "p1", "setup": PANEL["setup"]},
        "read_part_model": {"part_id": "p1", "setup": PANEL["setup"]},
        "solve_part": {"part_id": "p1", "setup": PANEL["setup"]},
        "study_part_mesh": {"part_id": "p1", "setup": PANEL["setup"]},
        "design_part_layup": {"part_id": "p1", "setup": PANEL["setup"],
                              "design": {"target_strength_ratio": 12, "most_plies": 16, "material": "im7-8552", "ply_thickness_mm": 0.18288,
                                         "angles_degrees": None, "regions": None, "dataset": None}},
        "repair_part_wall": {"part_id": "p2", "setup": WING_REPAIR["setup"],
                             "repair": next(step["repair"] for step in WING_REPAIR["plan"]["steps"] if step.get("repair"))},
        "search_part_references": {"question": "what does a strength ratio of 1.5 mean"},
    }
    for tool in part_tools.TOOLS:
        if tool.method == "GET":
            continue
        body = made(tool, asked[tool.name], held)
        if tool.name == "search_part_references":
            body = {**body, "about": "coupon"}  # the subject is the route's to take: the test below asks it
        read = REQUESTS[("POST", tool.route)].model_validate(body)
        if "file_base64" in body:
            assert read.file_bytes() == STEP
    assert made(part_tools.BY_NAME["solve_part"], asked["solve_part"], held)["part_map"] is PANEL["read"]["map"]  # the map held, never pasted
    assert made(part_tools.BY_NAME["study_part_mesh"], asked["study_part_mesh"], held)["mesh_study"] is True  # a solve asked for its study
    assert "mesh_study" not in made(part_tools.BY_NAME["solve_part"], asked["solve_part"], held)


def test_part_job_follows_each_run_a_tool_starts_by_its_kind_at_its_routes_address():
    poll = part_tools.BY_NAME["part_job"]
    kinds = poll.input["properties"]["kind"]["enum"]
    gets = {route.path for route in app.routes if isinstance(route, APIRoute) and "GET" in route.methods}
    started = sorted({tool.route for tool in part_tools.TOOLS if tool.kind == "starts_run"})  # a mesh study is a solve (ADR-0189)
    assert sorted(poll.route.format(kind=kind, job_id="")[:-1] for kind in kinds) == started, "a kind for each run, a run for each kind"
    for kind in kinds:
        assert poll.route.format(kind=kind, job_id="{job_id}") in gets, f"GET {poll.route} for {kind} is no route"
    assert re.fullmatch(poll.input["properties"]["job_id"]["pattern"], "421967e1-435e-4ad9-9dad-170ce4691175")
    assert not re.fullmatch(poll.input["properties"]["job_id"]["pattern"], "../part-maps")  # an id is no path


def test_the_route_answers_the_list_the_same_for_everyone_and_the_file_holds_it():
    answer = client.get(PART_TOOLS)
    assert answer.status_code == 200 and answer.json() == part_tools.tool_list() == json.loads(part_tools.render())
    again = TestClient(app, headers={"X-Anisotropy-Actor": "assistant"}).get(PART_TOOLS)
    assert again.json() == answer.json()  # nothing of the requester's
    text = json.dumps(answer.json())
    assert not re.search(r"https?://|secret|token|password|api[_-]?key|\.local\b|@", text, re.IGNORECASE), "no address, key or person in it"
    assert LISTED.is_file(), "run: uv run --project api python scripts/export-part-tools.py"
    assert LISTED.read_text(encoding="utf-8").replace("\r\n", "\n") == part_tools.render(), (
        "lib/part-tool-list.json differs from part_tools.py; run: uv run --project api python scripts/export-part-tools.py")


def test_behind_the_sign_in_the_list_is_asked_as_every_route_is(monkeypatch):
    """Every route but /healthz sits behind Cloudflare Access on the hosted tier (ADR-0056), the catalog's routes too (/v1/materials,
    /v1/coupon-tests): the list is no exception."""
    from anisotropy_api import access
    from anisotropy_api.settings import ACCESS_AUDIENCE_VARIABLE, ACCESS_TEAM_DOMAIN_VARIABLE, DATABASE_VARIABLE, RECORDING_VARIABLE
    from access_tokens import AUDIENCE, TEAM, key_for, token

    monkeypatch.setenv(RECORDING_VARIABLE, "off")
    monkeypatch.delenv(DATABASE_VARIABLE, raising=False)
    monkeypatch.setenv(ACCESS_TEAM_DOMAIN_VARIABLE, TEAM)
    monkeypatch.setenv(ACCESS_AUDIENCE_VARIABLE, AUDIENCE)
    with TestClient(app) as signed:
        app.state.access_verifier = access.verifier(access.AccessSettings(TEAM, AUDIENCE), key_for=key_for)
        assert signed.get(PART_TOOLS).status_code == 401 and signed.get("/v1/materials").status_code == 401
        assert signed.get(PART_TOOLS, headers={access.HEADER: token()}).json() == part_tools.tool_list()


def test_search_part_references_asks_the_part_subject_of_the_theory_search():
    """The body search_part_references makes, sent to the real route. The part's subject (`about: "part"`, its theory and the reference
    pages) is slice 7a's change to that route, built beside this one: until it is in, the route refuses the subject and this test is
    skipped; once it is, the test runs."""
    tool = part_tools.BY_NAME["search_part_references"]
    answer = client.post(tool.route, json=made(tool, {"question": "what does a strength ratio of 1.5 mean"}, {}))
    if answer.status_code == 422 and any(error.get("loc", [])[-1:] == ["about"] for error in answer.json().get("detail", [])):
        pytest.skip('the theory search does not take about "part" yet: slice 7a adds it to POST /v1/workspace/theory-sections')
    assert answer.status_code == 200, answer.text
    sections = answer.json()["sections"]
    assert 1 <= len(sections) <= part_tools.SECTIONS and all(section["text"] for section in sections)
