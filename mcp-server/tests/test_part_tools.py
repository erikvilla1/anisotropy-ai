"""The part agent's tools as an MCP client calls them (ADR-0177): one tool per entry of the list the API defines
(`lib/part-tool-list.json`), registered with the entry's words and input exactly, tried in process on the public parts against a
stand-in that answers as the API answered them (`conftest.py`), and once, when a running API is named, against the real API."""

from __future__ import annotations

import asyncio
import base64
import copy
import json
import os
import re
import shutil
import subprocess
import time
import uuid
from pathlib import Path

import httpx
import pytest
from mcp import Client
from mcp.server.mcpserver.tools import Tool

from anisotropy_mcp import part_tools
from anisotropy_mcp.api import ACTOR, ACTOR_HEADER, Api
from anisotropy_mcp.server import INSTRUCTIONS, build
from conftest import FIXTURES, PANEL_DESIGN, PART_PAGE, STEP_FILES, Refused, parts

LISTED = part_tools.tool_list()
ENTRIES = {entry["name"]: entry for entry in LISTED["tools"]}
MACHINERY = re.compile(r"calculix|\bccx\b|gmsh|abaqus|ansys|prepomax|nastran|\bkernel\b", re.IGNORECASE)
REPO = Path(__file__).resolve().parents[2]
FEA = REPO / "fea"
LIVE_API = os.environ.get("ANISOTROPY_MCP_TEST_API", "").strip()
WRITE = "ANISOTROPY_WRITE_MCP_FIXTURES"
ANSWERS = FIXTURES / "part-answers.json"
WRITE_PANEL = (  # the fea test library's public skin panel written as a STEP file, as its own tests write it (never a customer's part)
    "import sys; from pathlib import Path; sys.path[:0] = [str(Path('tests').resolve())]; from part_library import LIBRARY; "
    "from test_part_map import written; from test_plate_step import Drawn; "
    "print(written(Drawn(Path(sys.argv[1])), next(p for p in LIBRARY if p.name == 'skin-panel-surface')))")
needs_api = pytest.mark.skipif(not LIVE_API, reason="no running API is named: set ANISOTROPY_MCP_TEST_API to one, such as "
                                                    "http://127.0.0.1:8784, to try the part tools on the real API")


def untitled(schema):
    """A JSON schema without the titles pydantic adds and without `additionalProperties: true`, JSON Schema's own default."""
    if isinstance(schema, dict):
        return {key: untitled(value) for key, value in schema.items() if key != "title" and (key, value) != ("additionalProperties", True)}
    if isinstance(schema, list):
        return [untitled(value) for value in schema]
    return schema


def tools_of(server) -> list:
    async def listed():
        async with Client(server) as client:
            return (await client.list_tools()).tools
    return asyncio.run(listed())


def step(tmp_path: Path, name: str = "skin-panel-surface", file: str = "") -> str:
    """The stand-in's file of a public part, written where an engineer's file would be."""
    path = tmp_path / (file or f"{name}.step")
    path.write_bytes(STEP_FILES[name])
    return str(path)


def bare(setup: dict) -> dict:
    return {**setup, "loads": []}


def followed(call, kind: str, job_id: str, most: int = 10) -> list[dict]:
    """part_job asked until the run ends, as the instructions tell the client to."""
    polls = []
    for _ in range(most):
        polls.append(call(("part_job", {"kind": kind, "job_id": job_id}))[0])
        if polls[-1]["state"] not in ("queued", "running"):
            return polls
    raise AssertionError(f"the {kind} did not end in {most} polls")


# ---------------------------------------------------------------------------------------------------------------- the list, registered

def test_each_tool_of_the_list_is_registered_with_its_words_and_its_input_exactly_and_listing_asks_the_api_nothing(fake):
    tools = {tool.name: tool for tool in tools_of(build(Api("http://127.0.0.1:8000", transport=httpx.MockTransport(fake))))}
    assert list(ENTRIES) == ["read_part", "check_part_setup", "read_part_model", "solve_part", "study_part_mesh", "design_part_layup", "repair_part_wall", "part_job",
                             "search_part_references"]
    for name, entry in ENTRIES.items():
        tool = tools[name]
        assert tool.description == entry["words"] and tool.input_schema == entry["input"], name
        assert tool.annotations.read_only_hint is (entry["kind"] != "starts_run"), name  # a run of minutes is asked of the user first
        assert tool.annotations.open_world_hint is False
        if entry["kind"] == "starts_run":
            assert tool.annotations.destructive_hint is False and tool.annotations.idempotent_hint is False
        assert not MACHINERY.search(entry["words"] + json.dumps(entry["input"])), name
    assert fake.calls == []


def test_the_schema_the_sdk_validates_a_call_with_is_the_lists_own_titles_aside():
    """The SDK validates a call by its function's signature (`Tool.from_function`), so each wrapper's own schema must be the list's."""
    for entry in LISTED["tools"]:
        made = Tool.from_function(part_tools.wrapper(entry, lambda arguments: ""), name=entry["name"], structured_output=False)
        assert untitled(made.parameters) == entry["input"], entry["name"]
        assert made.fn_metadata.arg_model.model_json_schema()["required"] == entry["input"]["required"]


def test_a_tool_added_to_the_list_is_a_tool_of_the_server_with_no_code_and_a_list_it_cannot_type_stops_it(fake, tmp_path):
    grown = copy.deepcopy(LISTED)
    grown["tools"].append({**copy.deepcopy(ENTRIES["part_job"]), "name": "part_job_again", "words": "The same as part_job, under a new name."})
    path = tmp_path / "list.json"
    path.write_text(json.dumps(grown), encoding="utf-8")
    names = [tool.name for tool in tools_of(build(Api("http://127.0.0.1:8000", transport=httpx.MockTransport(fake)), tools_path=path))]
    assert names[:len(ENTRIES) + 1] == [*ENTRIES, "part_job_again"]
    grown["tools"][-1]["input"]["properties"]["job_id"]["format"] = "uuid"
    path.write_text(json.dumps(grown), encoding="utf-8")
    with pytest.raises(ValueError, match="format"):
        build(Api("http://127.0.0.1:8000", transport=httpx.MockTransport(fake)), tools_path=path)
    with pytest.raises(RuntimeError, match="export-part-tools.py"):
        build(Api("http://127.0.0.1:8000", transport=httpx.MockTransport(fake)), tools_path=tmp_path / "none.json")


def test_the_instructions_tell_the_clients_model_how_a_part_is_read_checked_run_and_followed():
    for rule in ("Read a part with read_part before anything else on it", "Check a setup with check_part_setup before any run",
                 "follow it with part_job by its kind and job_id", "use search_part_references", "Never choose a layup, a support, a load"):
        assert rule in INSTRUCTIONS
    assert not MACHINERY.search(INSTRUCTIONS)


# ------------------------------------------------------------------------------------------------------------------- reading a part

def test_a_part_is_read_from_its_step_file_sent_as_base64_and_held_and_neither_its_path_nor_its_bytes_are_said_back(call, fake, tmp_path):
    path = step(tmp_path)
    read, = call(("read_part", {"step_path": path}))
    assert read["part_id"] == "p1" and read["state"] == "read" and read["map"] == parts()["skin-panel-surface"]["read"]["map"]
    assert "walls" in read["note"] and "part_id" in read["note"]
    (method, route, body, headers), = fake.calls
    assert (method, route, body) == ("POST", "/v1/part-maps", {"file_base64": base64.b64encode(STEP_FILES["skin-panel-surface"]).decode()})
    assert headers[ACTOR_HEADER.lower()] == ACTOR
    said = json.dumps(read)
    assert str(tmp_path) not in said and "ISO-10303-21" not in said and body["file_base64"] not in said


def test_a_file_that_is_not_a_step_file_or_cannot_be_read_is_refused_before_the_api_and_one_the_reader_refuses_in_its_words(call, fake, tmp_path):
    (tmp_path / "empty.step").write_bytes(b"")
    with open(tmp_path / "large.stp", "wb") as large:
        large.truncate(part_tools.tool_list()["tools"][0]["body"]["file_base64"]["most_bytes"] + 1)
    (tmp_path / "drawing.step").write_bytes(b"a drawing, not a STEP file\n")
    wrong, missing, empty, too_large, nothing = call(
        ("read_part", {"step_path": step(tmp_path, file="panel.txt")}), ("read_part", {"step_path": str(tmp_path / "none.step")}),
        ("read_part", {"step_path": str(tmp_path / "empty.step")}), ("read_part", {"step_path": str(tmp_path / "large.stp")}),
        ("read_part", {"step_path": ""}))
    assert isinstance(wrong, Refused) and "STEP file (.step or .stp)" in wrong
    assert isinstance(missing, Refused) and "No file could be read at that path" in missing and str(tmp_path) not in missing
    assert isinstance(empty, Refused) and "empty" in empty
    assert isinstance(too_large, Refused) and "at most 5000000 bytes" in too_large
    assert isinstance(nothing, Refused) and fake.calls == []  # an empty path is not one: the list's minLength
    refused, = call(("read_part", {"step_path": str(tmp_path / "drawing.step")}))
    assert refused == {"state": "refused", "problem": "This is not a STEP file: a STEP file begins with ISO-10303-21;.",
                       "note": refused["note"]} and "Nothing was read" in refused["note"] and "part_id" not in refused


def test_a_part_not_held_is_refused_with_the_ids_held_and_the_oldest_of_five_goes(call, fake, tmp_path):
    path = step(tmp_path)
    setup = parts()["skin-panel-surface"]["setup"]
    none_yet, = call(("check_part_setup", {"part_id": "p1", "setup": setup}))
    assert isinstance(none_yet, Refused) and "It holds none yet" in none_yet and "read_part first" in none_yet and fake.calls == []
    read = call(*[("read_part", {"step_path": path})] * 5)
    assert [r["part_id"] for r in read] == ["p1", "p2", "p3", "p4", "p5"]
    gone, kept = call(("check_part_setup", {"part_id": "p1", "setup": setup}), ("check_part_setup", {"part_id": "p5", "setup": setup}))
    assert isinstance(gone, Refused) and "It holds: p2, p3, p4, p5" in gone and kept["state"] == "ready"
    odd, = call(("check_part_setup", {"part_id": "../part-maps", "setup": setup}))
    assert isinstance(odd, Refused) and len(fake.calls) == 6  # an id that is not one is the list's pattern's to refuse


# --------------------------------------------------------------------------------------------------------- checking, running, following

def test_a_parts_whole_model_is_read_with_its_held_map_and_the_reading_passed_on_as_the_api_answered_it(call, fake, tmp_path):
    """read_part_model (ADR-0186) is generated from the list with no code of its own: the held map and the setup go to the route, and
    the reading comes back as the API answered it."""
    panel = parts()["skin-panel-surface"]
    read, = call(("read_part", {"step_path": step(tmp_path)}))
    reading, = call(("read_part_model", {"part_id": read["part_id"], "setup": panel["setup"]}))
    sent = {route: body for _, route, body, _ in fake.calls}
    assert sent["/v1/part-readings"] == {"part_map": panel["read"]["map"], "setup": panel["setup"]}
    assert reading["state"] == "read" and reading["reading"]["says"].startswith("The part is a flat panel")
    assert not MACHINERY.search(json.dumps(reading))


def test_a_panel_is_checked_solved_and_followed_to_its_result_with_no_program_named(call, fake, tmp_path):
    panel = parts()["skin-panel-surface"]
    read, = call(("read_part", {"step_path": step(tmp_path)}))
    incomplete, ready, started = call(("check_part_setup", {"part_id": read["part_id"], "setup": bare(panel["setup"])}),
                                      ("check_part_setup", {"part_id": read["part_id"], "setup": panel["setup"]}),
                                      ("solve_part", {"part_id": read["part_id"], "setup": panel["setup"]}))
    assert incomplete["state"] == "incomplete" and incomplete["check"]["problems"] == [
        {"where": "loads", "says": "The setup loads the part nowhere: state at least one load"}] and "only the engineer" in incomplete["note"]
    assert ready["state"] == "ready" and ready["check"]["regions"][0]["thickness_mm"] == 1.46304 and "run_id" not in ready
    sent = {route: body for _, route, body, _ in fake.calls}
    assert sent["/v1/part-setups"] == {"part_map": panel["read"]["map"], "setup": panel["setup"]}
    assert sent["/v1/part-solves"] == {"file_base64": base64.b64encode(STEP_FILES["skin-panel-surface"]).decode(),
                                       "part_map": panel["read"]["map"], "setup": panel["setup"]}
    assert started["started"] is True and started["kind"] == "solve" and started["state"] == "running" and "part_job" in started["note"]
    polls = followed(call, "solve", started["job_id"])
    done = polls[-1]
    assert [poll["state"] for poll in polls] == ["running", "running", "done"] and "strength ratio" in done["note"]
    assert done["result"]["walls"] == panel["solve"][-1]["result"]["walls"]  # the API's numbers, as it answered them
    assert "solver" not in done["result"] and "run_id" not in done
    said = json.dumps([read, incomplete, ready, started, *polls])
    assert not MACHINERY.search(said) and "the solver prints seven digits" in said  # the check's sentence, its program unnamed
    assert ("GET", f"/v1/part-solves/{started['job_id']}") in {(method, route) for method, route, _, _ in fake.calls}


def test_a_run_of_a_setup_that_is_not_ready_is_not_started_and_says_each_problem_where_it_is(call, fake, tmp_path):
    panel = parts()["skin-panel-surface"]
    read, = call(("read_part", {"step_path": step(tmp_path)}))
    refused, = call(("solve_part", {"part_id": read["part_id"], "setup": bare(panel["setup"])}))
    assert refused["started"] is False and refused["state"] == "incomplete"
    assert refused["problem"] == "The setup is not ready to solve: its check lists 1 problem"
    assert refused["problems"] == [{"where": "loads", "says": "The setup loads the part nowhere: state at least one load"}]
    assert "never choose a layup" in refused["note"] and "job_id" not in refused


def test_a_panels_layup_is_designed_as_a_job_and_a_design_the_reader_refuses_is_said_in_its_words(call, fake, tmp_path):
    panel = parts()["skin-panel-surface"]
    read, = call(("read_part", {"step_path": step(tmp_path)}))
    refused, started = call(("design_part_layup", {"part_id": read["part_id"], "setup": panel["setup"], "design": {**PANEL_DESIGN, "most_plies": 99}}),
                            ("design_part_layup", {"part_id": read["part_id"], "setup": panel["setup"], "design": PANEL_DESIGN}))
    assert refused["started"] is False and refused["state"] == "design refused"
    assert refused["problem"] == "The design's most_plies is a whole number from 2 to 64, the thickest stack a region may have."
    assert fake.calls[-1][2]["design"] == PANEL_DESIGN and started["started"] is True and started["kind"] == "design"
    done = followed(call, "design", started["job_id"])[-1]
    assert done["state"] == "done" and [r["chosen"]["stack"] for r in done["result"]["regions"]] == ["[45/-45/0/0/90/0]s"]


def test_a_wings_wall_is_repaired_as_a_job_followed_to_its_end(call, fake, tmp_path):
    wing = parts()["product-wing"]
    read, = call(("read_part", {"step_path": step(tmp_path, "product-wing")}))
    assert read["map"] == wing["read"]["map"]
    ready, started = call(("check_part_setup", {"part_id": read["part_id"], "setup": wing["setup"]}),
                          ("repair_part_wall", {"part_id": read["part_id"], "setup": wing["setup"], "repair": wing["repair_asked"]}))
    assert ready["state"] == "ready" and started["started"] is True and started["kind"] == "repair"
    assert fake.calls[-1][1:3] == ("/v1/part-repairs", {"file_base64": base64.b64encode(STEP_FILES["product-wing"]).decode(),
                                                        "part_map": wing["read"]["map"], "setup": wing["setup"], "repair": wing["repair_asked"]})
    polls = followed(call, "repair", started["job_id"])
    assert polls[-1]["state"] == "done" and polls[-1]["result"] == part_tools.plain(wing["repair"][-1]["result"])
    assert not MACHINERY.search(json.dumps(polls))


def test_a_job_that_is_not_one_never_reaches_the_api_and_one_the_api_no_longer_holds_is_said_in_its_words(call, fake):
    odd_id, odd_kind, unknown = call(("part_job", {"kind": "solve", "job_id": "../part-maps"}),
                                     ("part_job", {"kind": "plan", "job_id": str(uuid.UUID(int=1))}),
                                     ("part_job", {"kind": "design", "job_id": str(uuid.UUID(int=2))}))
    assert isinstance(odd_id, Refused) and isinstance(odd_kind, Refused)
    assert isinstance(unknown, Refused) and "no longer available" in unknown
    assert [(method, route) for method, route, _, _ in fake.calls] == [("GET", f"/v1/part-designs/{uuid.UUID(int=2)}")]


# --------------------------------------------------------------------------------------------------------------------------- the why

def test_a_parts_question_searches_the_parts_pages_for_three_sections_and_never_a_number_from_them(call, fake):
    found, empty = call(("search_part_references", {"question": "Why does a thin wall fail first across its fibres?"}),
                        ("search_part_references", {"question": ""}))
    assert fake.calls[0][1:3] == ("/v1/workspace/theory-sections",
                                  {"question": "Why does a thin wall fail first across its fibres?", "about": "part", "limit": 3})
    assert found["sections"] and all(set(section) == {"id", "from", "text"} for section in found["sections"])
    assert "name the one you rest on" in found["how_to_answer"] and "never from a section" in found["how_to_answer"]
    assert isinstance(empty, Refused) and len(fake.calls) == 1


def test_a_refusal_of_a_read_or_a_check_is_the_apis_sentence(call, fake, tmp_path):
    read, = call(("read_part", {"step_path": step(tmp_path)}))
    fake.refuse = (503, "The live solver could not start: uv was not found")
    refused, = call(("check_part_setup", {"part_id": read["part_id"], "setup": {}}))
    assert isinstance(refused, Refused) and refused.endswith(": The live solver could not start: uv was not found")


# --------------------------------------------------------------------------------------------------------------------- the real API

@pytest.fixture(scope="module")
def panel_file(tmp_path_factory) -> Path:
    """The fea test library's public skin panel, written as a STEP file by the fea package's own test code."""
    uv = shutil.which("uv")
    if uv is None or not list((FEA / ".venv").glob("lib/python*/site-packages/gmsh*")):
        pytest.skip("the fea environment that writes the public panel's STEP file is not installed (uv sync --extra mesh in fea/)")
    folder = tmp_path_factory.mktemp("panel")
    drawn = subprocess.run([uv, "run", "--project", str(FEA), "--no-sync", "python", "-c", WRITE_PANEL, str(folder)], cwd=FEA,
                           capture_output=True, text=True, timeout=180)
    assert drawn.returncode == 0, drawn.stderr
    return Path(drawn.stdout.strip().splitlines()[-1])


def without_seconds(value):
    if isinstance(value, dict):
        return {key: without_seconds(item) for key, item in value.items() if key != "seconds"}
    if isinstance(value, list):
        return [without_seconds(item) for item in value]
    return value


@needs_api
def test_the_answers_the_stand_in_holds_for_the_panel_are_the_real_apis(panel_file):
    """`fixtures/part-answers.json` is what a running API answers for the public panel: written again with ANISOTROPY_WRITE_MCP_FIXTURES=1,
    otherwise compared, its seconds aside."""
    panel = json.loads((PART_PAGE / "skin-panel-surface.json").read_text(encoding="utf-8"))
    encoded = base64.b64encode(panel_file.read_bytes()).decode("ascii")
    with httpx.Client(base_url=LIVE_API, headers={ACTOR_HEADER: ACTOR}, timeout=180, trust_env=False) as api:
        assert api.post("/v1/part-maps", json={"file_base64": encoded}).json()["map"] == panel["read"]["map"]
        answers = {
            "read_not_step": api.post("/v1/part-maps", json={"file_base64": base64.b64encode(b"a drawing, not a STEP file\n").decode()}),
            "check_bare": api.post("/v1/part-setups", json={"part_map": panel["read"]["map"], "setup": bare(panel["setup"])}),
            "check_ready": api.post("/v1/part-setups", json={"part_map": panel["read"]["map"], "setup": panel["setup"]}),
            "solve_bare": api.post("/v1/part-solves", json={"file_base64": encoded, "part_map": panel["read"]["map"], "setup": bare(panel["setup"])}),
            "design_refused": api.post("/v1/part-designs", json={"file_base64": encoded, "part_map": panel["read"]["map"],
                                                                 "setup": panel["setup"], "design": {**PANEL_DESIGN, "most_plies": 99}}),
            "no_such_job": api.get(f"/v1/part-solves/{uuid.UUID(int=0)}"),
        }
    statuses = {name: answer.status_code for name, answer in answers.items()}
    assert statuses == {"read_not_step": 200, "check_bare": 200, "check_ready": 200, "solve_bare": 422, "design_refused": 422, "no_such_job": 404}
    ours = {"about": "What the API answered for the fea test library's public skin panel (tests/fixtures/part-page/skin-panel-surface.json), "
                     "as the stand-in of conftest.py answers it: written by tests/test_part_tools.py with ANISOTROPY_MCP_TEST_API set to a "
                     "running API and ANISOTROPY_WRITE_MCP_FIXTURES=1. A 422 or a 404 is its whole body.",
            **{name: answer.json() for name, answer in answers.items()}}
    if os.environ.get(WRITE) == "1":
        ANSWERS.write_text(json.dumps(ours, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    assert without_seconds(json.loads(ANSWERS.read_text(encoding="utf-8"))) == without_seconds(ours)


@needs_api
def test_a_public_panel_is_read_checked_and_solved_through_the_server_by_the_real_api(panel_file):
    """The whole of a part's run as a client makes it: read, checked without a load and refused a run, checked ready, solved, followed by
    part_job to its end. The result's walls are those the part page's fixture holds (written by the API's own test of the solve)."""
    panel = json.loads((PART_PAGE / "skin-panel-surface.json").read_text(encoding="utf-8"))
    api = Api(LIVE_API)
    server = build(api)

    async def session():
        async with Client(server) as client:
            async def ask(name, arguments):
                result = await client.call_tool(name, arguments)
                assert not result.is_error, result.content[0].text
                return json.loads(result.content[0].text)
            read = await ask("read_part", {"step_path": str(panel_file)})
            assert read["map"] == panel["read"]["map"]
            incomplete = await ask("check_part_setup", {"part_id": read["part_id"], "setup": bare(panel["setup"])})
            refused = await ask("solve_part", {"part_id": read["part_id"], "setup": bare(panel["setup"])})
            ready = await ask("check_part_setup", {"part_id": read["part_id"], "setup": panel["setup"]})
            started = await ask("solve_part", {"part_id": read["part_id"], "setup": panel["setup"]})
            assert started["started"] is True, started
            polls, deadline = [], time.monotonic() + 300
            while not polls or polls[-1]["state"] in ("queued", "running"):
                assert time.monotonic() < deadline, polls[-1]
                await asyncio.sleep(0.5)
                polls.append(await ask("part_job", {"kind": "solve", "job_id": started["job_id"]}))
            return incomplete, refused, ready, polls

    try:
        incomplete, refused, ready, polls = asyncio.run(session())
        listed = api.get("/v1/part-tools")
    finally:
        api.close()
    assert incomplete["state"] == "incomplete" and refused["started"] is False and refused["problems"] == incomplete["check"]["problems"]
    assert ready["state"] == "ready" and polls[-1]["state"] == "done", polls[-1]
    walls = [{key: wall[key] for key in ("id", "region", "ply", "mode")} for wall in polls[-1]["result"]["walls"]]
    assert walls == [{key: wall[key] for key in ("id", "region", "ply", "mode")} for wall in panel["polls"][-1]["result"]["walls"]]
    ratio, kept = polls[-1]["result"]["walls"][0]["lowest_strength_ratio"], panel["polls"][-1]["result"]["walls"][0]["lowest_strength_ratio"]
    assert abs(ratio - kept) <= 1e-3 * kept
    assert not MACHINERY.search(json.dumps(polls)) and listed == LISTED  # the API serves the list the server registered


@needs_api
def test_a_parts_question_finds_the_parts_pages_on_the_real_api():
    """Skipped while the API's theory search refuses about "part" (slice 7a adds it); then a part's question finds the part's pages."""
    with httpx.Client(base_url=LIVE_API, headers={ACTOR_HEADER: ACTOR}, timeout=60, trust_env=False) as plain_api:
        tried = plain_api.post("/v1/workspace/theory-sections", json={"question": "Why does a thin wall buckle?", "about": "part", "limit": 3})
    if tried.status_code == 422 and "about" in tried.text:
        pytest.skip('the theory search does not take about "part" yet: slice 7a adds it to POST /v1/workspace/theory-sections')
    api = Api(LIVE_API)

    async def session():
        async with Client(build(api)) as client:
            return json.loads((await client.call_tool("search_part_references", {"question": "Why does a thin wall buckle?"})).content[0].text)

    try:
        found = asyncio.run(session())
    finally:
        api.close()
    assert found["sections"] and all(section["text"] for section in found["sections"])


def test_a_file_entry_that_names_no_suffixes_or_no_size_reads_nothing(tmp_path):
    """The merge desk's read of PR 350: without both bounds an entry would read any file of this machine."""
    import pytest
    from mcp.server.mcpserver.exceptions import ToolError

    from anisotropy_mcp import part_tools

    kept = tmp_path / "notes.step"
    kept.write_text("ISO-10303-21;")
    for how in ({}, {"suffixes": [".step"]}, {"most_bytes": 100}, {"suffixes": [], "most_bytes": 100}, {"suffixes": [".step"], "most_bytes": 0}):
        with pytest.raises(ToolError, match="names no file type or no largest size"):
            part_tools.step_file(str(kept), how)
    assert part_tools.step_file(str(kept), {"suffixes": [".step"], "most_bytes": 100}) == b"ISO-10303-21;"


def test_a_done_solve_whose_result_has_a_standing_is_told_to_open_with_it_and_one_without_is_told_nothing_new():
    """The part-result's standing (ADR-0186 amendment 1) reads the answer's own checks: the client's model opens with it, and says first
    what is not to be trusted. A result with no standing (a design's or a repair's, or one written before it) keeps its note as it was."""
    standing = {"schema": "anisotropy.part-standing.v1", "trusted": False, "governing": {"wall": "W1", "ratio": 2.4},
                "checks": [{"name": "singular point", "verdict": "warn", "says": "W1's lowest strength ratio lies at the point force L1",
                            "walls": ["W1"]}],
                "opening": "Lowest strength ratio 2.4 on W1, ply 3. Not to be trusted yet: W1's lowest strength ratio lies at the point force L1."}
    found = {"job_id": "j", "state": "done", "result": {"schema": "anisotropy.part-result.v1", "walls": [], "standing": standing}}
    told = part_tools.job_answer(found, "part_job")
    assert told["result"]["standing"] == standing
    assert "your first sentences are its opening, word for word" in told["note"] and "not to be trusted yet" in told["note"]
    bare = part_tools.job_answer({**found, "result": {"schema": "anisotropy.part-result.v1", "walls": []}}, "part_job")
    assert "standing" not in bare["note"] and bare["note"] == told["note"].split(" The result's standing")[0]


def test_a_reading_or_a_standing_that_carries_skills_tells_the_model_to_follow_them_and_one_without_is_passed_on_as_it_came():
    """ADR-0186 amendment 2: the API adds the FEA agent's skills for the situations a reading or a standing names."""
    skill = {"name": "enough-support", "when": "the supports leave the part free to move", "says": "... Say: \"As set up ...\""}
    reading = {"state": "read", "reading": {"schema": "anisotropy.part-reading.v1", "situations": ["free-to-move"], "skills": [skill]}}
    told = part_tools.reading_answer(reading)
    assert told["reading"]["skills"] == [skill] and "follow each" in told["note"]
    calm = {"state": "read", "reading": {"schema": "anisotropy.part-reading.v1", "situations": [], "skills": []}}
    assert part_tools.reading_answer(calm) == part_tools.plain(calm)
    standing = {"schema": "anisotropy.part-standing.v1", "trusted": False, "opening": "...", "checks": [], "skills": [skill]}
    found = {"job_id": "j", "state": "done", "result": {"schema": "anisotropy.part-result.v1", "walls": [], "standing": standing}}
    assert part_tools.job_answer(found, "part_job")["note"].endswith(part_tools.SKILLS_NOTE)
    found["result"]["standing"]["skills"] = []
    assert part_tools.SKILLS_NOTE not in part_tools.job_answer(found, "part_job")["note"]


def test_find_designs_sends_the_words_and_a_held_parts_map_and_never_the_file(call, fake, tmp_path):
    """The design library's find (ADR-0214): the words alone, or with a part read in this session, whose map is sent and never its file;
    none found tells the client's model to say so and build the part from its own description."""
    path = step(tmp_path)
    read, = call(("read_part", {"step_path": path}))
    rib, held, none, missing = call(("find_designs", {"words": "Make me a rib for my wing."}),
                                    ("find_designs", {"words": "what is this part, is it like anything in the library?", "part_id": read["part_id"]}),
                                    ("find_designs", {"words": "do you have a design for a drone motor arm?"}),
                                    ("find_designs", {"words": "x", "part_id": "p99"}))
    assert rib["designs"][0]["design"] == "flat-wing-rib" and "marked as proposed" in rib["how_to_answer"]
    assert "No design is close" not in rib["how_to_answer"]
    assert held["designs"][0]["design"] == "lightened-plate" and held["designs"][0]["kind"] == "plate"
    sent = [body for _, route, body, _ in fake.calls if route == "/v1/designs/find"]
    assert sent[0] == {"words": "Make me a rib for my wing."}
    assert sent[1] == {"words": "what is this part, is it like anything in the library?", "part_map": read["map"]}
    assert len(sent) == 3  # a part not held is refused here, before the API
    assert none["designs"] == [] and "No design is close" in none["how_to_answer"]
    assert "No part 'p99' is held" in missing


def test_find_past_jobs_sends_the_words_and_a_held_parts_map_and_answers_no_value_of_a_past_result(call, fake, tmp_path):
    """The find of the engineer's own closed jobs (ADR-0222 amendment 3): the words alone, or with a part read in this session, whose map
    is sent and never its file; each job found says who closed it and when, and comes as a starting point with no value of its result;
    none found tells the client's model to say so and set the part up from its own description."""
    path = step(tmp_path)
    read, = call(("read_part", {"step_path": path}))
    plate, held, none, missing = call(("find_past_jobs", {"words": "Have I solved a web plate with lightening holes before?"}),
                                      ("find_past_jobs", {"words": "have I closed a job on a part like this one?", "part_id": read["part_id"]}),
                                      ("find_past_jobs", {"words": "Is there a past job like a gearbox housing casting for a lathe?"}),
                                      ("find_past_jobs", {"words": "x", "part_id": "p99"}))
    first = plate["jobs"][0]
    assert first["name"] == "Floor web plate" and first["came_from"]["closed_by"] and first["came_from"]["closed_at"]
    assert first["start"]["supports"][0]["holds"] == "clamped" and first["governed"]["mode"] == "in-plane shear"
    assert "marked as proposed" in plate["how_to_answer"] and "never stated or estimated" in plate["how_to_answer"]
    assert "No past job of yours is close" not in plate["how_to_answer"]
    # gate 2: what limited the past part comes in words; no value of its result comes at all
    told = json.dumps([plate, held])
    assert not any(f'"{key}"' in json.dumps([job["governed"] for job in plate["jobs"] + held["jobs"]]) for key in ("lowest_strength_ratio", "at_mm"))
    assert '"lowest_strength_ratio"' not in told and '"largest_mm"' not in told and '"displacement":' not in told
    assert [job["name"] for job in held["jobs"]] == ["Floor web plate", "Long doubler strip"] and held["jobs"][0]["part"]["kind"] == "plate"
    sent = [body for _, route, body, _ in fake.calls if route == "/v1/past-jobs/find"]
    assert sent[0] == {"words": "Have I solved a web plate with lightening holes before?"}
    assert sent[1] == {"words": "have I closed a job on a part like this one?", "part_map": read["map"]}
    assert len(sent) == 3  # a part not held is refused here, before the API
    assert none["jobs"] == [] and "No past job of yours is close" in none["how_to_answer"]
    assert "No part 'p99' is held" in missing


def test_the_stand_in_answers_a_find_asked_with_the_parts_words_alone_as_it_answers_the_whole_sentence(call):
    """A client may send the part's words alone where the bank holds the engineer's whole sentence (the real-model check of 2026-12-13
    sent "web plate with lightening holes"): the stand-in answers with the sentence's own answer, and words of no sentence it holds
    are still not in it."""
    whole, short, none, other = call(("find_past_jobs", {"words": "Have I solved a web plate with lightening holes before?"}),
                                     ("find_past_jobs", {"words": "web plate with lightening holes"}),
                                     ("find_past_jobs", {"words": "gearbox housing casting for a lathe"}),
                                     ("find_past_jobs", {"words": "a keel bulb fairing"}))
    assert short == whole and whole["jobs"][0]["name"] == "Floor web plate"
    assert none["jobs"] == [] and "No past job of yours is close" in none["how_to_answer"]
    assert "not in this stand-in" in json.dumps(other)
