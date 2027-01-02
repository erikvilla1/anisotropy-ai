"""One tool list for every API (ADR-0183): the rules every tool of `api/src/anisotropy_api/tool_list.py` keeps, whatever group defines
it. Each group's own test holds its tools to the planner's view, the module's actions and the MCP server's tools as they were before the
move; this one holds the list's shape, that no door shows two tools by one name on one kind of project, that every route a tool names is a
route of the API that reads the body the tool makes, that a tool the MCP server registers with no code keeps the schema rules it types
arguments with, and that `GET /v1/tools` and `lib/tool-list.json` answer the list the module collects."""

from __future__ import annotations

import inspect
import json
import re
import typing
from pathlib import Path

from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from pydantic import BaseModel

from anisotropy_api import part_tools, planner, tool_list
from anisotropy_api.main import TOOLS, app

from schema_limits import assert_within_limits, optional, unions

ROOT = Path(__file__).resolve().parents[2]
LISTED = ROOT / "lib" / "tool-list.json"
client = TestClient(app, headers={"X-Anisotropy-Actor": "test"})  # no lifespan: nothing is recorded here

ID = re.compile(r"^[a-z][a-z_]*\.[a-z][a-z0-9_]*$")
NAME = re.compile(r"^[a-z][a-z0-9_]*$")
PLACE = re.compile(r"\{(\w+)\}")


def _routes() -> dict[tuple[str, str], APIRoute]:
    return {(method, route.path): route for route in app.routes if isinstance(route, APIRoute) for method in route.methods}


def _body_model(route: APIRoute) -> type[BaseModel] | None:
    """The request model a route reads its JSON body as: the one parameter of its endpoint typed by a pydantic model (directly, or
    read by a dependency as `Annotated[Model, Depends(...)]`)."""
    found = []
    for parameter in inspect.signature(route.endpoint).parameters.values():
        annotation = parameter.annotation
        if typing.get_origin(annotation) is typing.Annotated:
            annotation = typing.get_args(annotation)[0]
        if isinstance(annotation, type) and issubclass(annotation, BaseModel):
            found.append(annotation)
    assert len(found) <= 1, f"{route.path} reads {found}"
    return found[0] if found else None


def _paths(tool: tool_list.Tool) -> list[str]:
    """The route's path, or, where a place is one of a few words the input lists (the part job's kind), the path for each word."""
    path = tool.route.path
    words = {}
    for place in PLACE.findall(path):
        argument = (tool.input or {}).get("properties", {}).get(place, {})
        if "enum" in argument:
            words[place] = argument["enum"]
    paths = [path]
    for place, choices in words.items():
        paths = [p.replace("{" + place + "}", choice) for p in paths for choice in choices]
    return paths


def test_every_tool_has_one_id_a_kind_the_projects_it_fits_and_who_shows_it():
    tools = tool_list.every()
    assert tools, "the list holds the part agent's tools at least"
    ids = [t.id for t in tools]
    assert len(ids) == len(set(ids)), f"an id twice: {sorted({i for i in ids if ids.count(i) > 1})}"
    for t in tools:
        assert ID.match(t.id) and NAME.match(t.name), t.id
        assert t.group in tool_list.GROUPS and t.kind in tool_list.KINDS, t.id
        assert t.fits and len(set(t.fits)) == len(t.fits) and set(t.fits) <= set(tool_list.PROJECT_KINDS), f"{t.id} fits {t.fits}"
        assert len(set(t.doors)) == len(t.doors) and set(t.doors) <= set(tool_list.DOORS), f"{t.id} shown by {t.doors}"
        # a tool no door offers yet (a route only a page calls) is listed so an agent's file can name it: it calls its route
        assert t.doors or (t.route is not None and not t.words_for and not t.takes_for and not t.generated), f"{t.id}: offered by no door"
        assert t.words.strip() and t.words == t.words.strip(), f"{t.id}: its words"
        assert set(t.words_for) <= set(t.doors) and set(t.takes_for) <= set(t.doors), f"{t.id}: words for a door that does not show it"
        assert all(words.strip() and words != t.words for words in t.words_for.values()), f"{t.id}: a door's own words differ from the tool's"
        assert t.takes_for.get("mcp") is None, f"{t.id}: an MCP tool's arguments are its input"


def test_the_project_kinds_are_the_planners_own():
    assert tool_list.PROJECT_KINDS == planner.KINDS
    assert set(tool_list.PLANNER_DOORS) | {"mcp"} == set(tool_list.DOORS)


def test_every_step_a_planner_may_keep_is_one_a_plans_answer_reads():
    """A plan is kept, then answered as `PlanOutput`, whose steps name their tool from a fixed list: a planner's step the list leaves
    out is kept and then answered 500, after the model was paid (a part's stated material, point force and point read did so from
    2026-12-04, a repair's gauge and weave from 2026-12-10). So every tool a planner offers is a step the answer reads."""
    from anisotropy_api.schemas import PlanStep
    read = set(typing.get_args(PlanStep.model_fields["tool"].annotation))
    for door in tool_list.PLANNER_DOORS:
        missing = sorted({t.name for t in tool_list.offered(door)} - read - {"change_damaged"})  # kept as the steps it makes (`damage_form`), never by its own name
        assert not missing, f"{door} offers {missing}, which a plan's answer cannot name (schemas.PlanStep.tool)"


def test_no_door_shows_two_tools_by_one_name_on_one_kind_of_project():
    seen: dict[tuple[str, str, str], str] = {}
    for t in tool_list.every():
        for door in t.doors:
            for kind in t.fits:
                key = (door, kind, t.name)
                assert key not in seen, f"{door} shows {t.name} twice on a {kind}: {seen[key]} and {t.id}"
                seen[key] = t.id


def test_a_planners_step_says_what_it_takes_and_an_mcp_tool_its_input():
    for t in tool_list.every():
        for door in t.doors:
            if door == "mcp":
                assert t.input is not None and t.input.get("type") == "object" and isinstance(t.input.get("properties"), dict), t.id
            else:
                takes = t.takes_at(door)
                assert all(isinstance(k, str) and isinstance(v, str) and v.strip() for k, v in takes.items()), f"{t.id} at {door}"
        assert t.carries is None or t.route is None, f"{t.id}: a step carried by its plan's approval calls no route of its own"


def test_every_route_a_tool_names_is_a_route_and_a_body_it_makes_is_one_its_route_reads():
    routes = _routes()
    for t in tool_list.every():
        if t.route is None:
            continue
        assert t.route.method in tool_list.METHODS, t.id
        for path in _paths(t):
            assert (t.route.method, path) in routes, f"{t.id}: {t.route.method} {path} is no route"
        if t.route.body is None:  # the door's own code makes the body
            continue
        arguments = set((t.input or {}).get("properties", {}))
        if t.route.method == "GET":  # its arguments are the route's own places: no body
            assert t.route.body == {} and set(PLACE.findall(t.route.path)) == arguments, t.id
            continue
        model = _body_model(routes[(t.route.method, t.route.path)])
        assert model is not None, f"{t.id}: {t.route.path} reads no body"
        needed = {name for name, f in model.model_fields.items() if f.is_required()}
        assert set(t.route.body) <= set(model.model_fields), f"{t.id}: keys {sorted(set(t.route.body) - set(model.model_fields))} its route does not read"
        assert needed <= set(t.route.body), f"{t.id}: its route needs {sorted(needed - set(t.route.body))}"
        for key, how in t.route.body.items():
            ways = set(tool_list.BODY_WAYS) & set(how)
            assert len(ways) == 1, f"{t.id}.{key}: one way to make it, of {tool_list.BODY_WAYS}"
            (way,) = ways
            assert way not in ("from", "file") or how[way] in arguments, f"{t.id}.{key}: no argument {how[way]}"
            assert way != "held" or how["by"] in arguments, f"{t.id}.{key}: held by no argument"


def test_a_tool_the_mcp_server_registers_with_no_code_keeps_the_rules_it_types_arguments_with():
    for t in tool_list.every():
        if not t.generated:
            continue
        assert t.doors == ("mcp",) and t.route is not None and t.route.body is not None, f"{t.id}: generated tools call a route the list says how to"
        schema = t.input
        assert_within_limits(schema)
        assert unions(schema) == [] and optional(schema) == [], f"{t.id}: every argument required, none of a union type"
        assert set(schema) == {"type", "properties", "required"}, t.id
        for name, argument in schema["properties"].items():
            assert set(argument) <= tool_list.MCP_SCHEMA_WORDS, f"{t.id}.{name}: {sorted(argument)}"


def test_the_part_agents_tools_are_in_the_list_as_part_tools_defines_them():
    listed = tool_list.offered("mcp", group="part")
    assert [t.name for t in listed] == [t.name for t in part_tools.TOOLS]
    for t, p in zip(listed, part_tools.TOOLS, strict=True):
        assert (t.kind, t.words, t.input, t.route.method, t.route.path, t.route.body, t.service) == (
            p.kind, p.words, p.input, p.method, p.route, p.body, p.service), t.id
        assert t.fits == ("part",) and t.generated


def test_step_words_gives_a_planners_steps_in_its_order_and_refuses_a_step_it_does_not_offer():
    first = tool_list.offered("mcp", "part")[0]
    try:
        tool_list.step_words("planner", ("no_such_step",), "coupon")
    except KeyError as exc:
        assert "no_such_step" in str(exc)
    else:
        raise AssertionError("a step the list does not offer is refused")
    assert tool_list.tool(first.id) is first


def test_the_route_answers_the_list_the_same_for_everyone_and_the_file_holds_it():
    answer = client.get(TOOLS)
    assert answer.status_code == 200 and answer.json() == tool_list.tool_list() == json.loads(tool_list.render())
    again = TestClient(app, headers={"X-Anisotropy-Actor": "assistant"}).get(TOOLS)
    assert again.json() == answer.json()  # nothing of the requester's
    text = json.dumps(answer.json())
    assert not re.search(r"https?://|secret|token|password|api[_-]?key|\.local\b|@", text, re.IGNORECASE), "no address, key or person in it"
    assert LISTED.is_file(), "run: uv run --project api python scripts/export-tool-list.py"
    assert LISTED.read_text(encoding="utf-8").replace("\r\n", "\n") == tool_list.render(), (
        "lib/tool-list.json differs from tool_list.py; run: uv run --project api python scripts/export-tool-list.py")


def test_behind_the_sign_in_the_list_is_asked_as_every_route_is(monkeypatch):
    """Every route but /healthz sits behind Cloudflare Access on the hosted tier (ADR-0056): the list is no exception."""
    from anisotropy_api import access
    from anisotropy_api.settings import ACCESS_AUDIENCE_VARIABLE, ACCESS_TEAM_DOMAIN_VARIABLE, DATABASE_VARIABLE, RECORDING_VARIABLE
    from access_tokens import AUDIENCE, TEAM, key_for, token

    monkeypatch.setenv(RECORDING_VARIABLE, "off")
    monkeypatch.delenv(DATABASE_VARIABLE, raising=False)
    monkeypatch.setenv(ACCESS_TEAM_DOMAIN_VARIABLE, TEAM)
    monkeypatch.setenv(ACCESS_AUDIENCE_VARIABLE, AUDIENCE)
    with TestClient(app) as signed:
        app.state.access_verifier = access.verifier(access.AccessSettings(TEAM, AUDIENCE), key_for=key_for)
        assert signed.get(TOOLS).status_code == 401
        assert signed.get(TOOLS, headers={access.HEADER: token()}).json() == tool_list.tool_list()


def test_a_groups_module_imports_no_planner_since_the_planners_make_their_words_from_the_list():
    """A planner reads its words from the list when it is imported (`tool_list.step_words`), which imports every group's module: a group
    that imported a planner would import it half made. So a group's module imports the list and modules of constants and tools only."""
    import subprocess
    import sys

    doors = ["planner", "planner_kinds", "part_planner", "draft", "main", "assistant"]
    script = ("import sys; from anisotropy_api import tool_list; tool_list.every(); "
              f"print([m for m in {doors!r} if 'anisotropy_api.' + m in sys.modules])")
    found = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, check=True).stdout.strip()
    assert found == "[]", f"a group's module imports {found}"
