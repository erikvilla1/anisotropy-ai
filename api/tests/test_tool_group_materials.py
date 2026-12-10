"""The tool list's `materials` group (ADR-0183 amendment 1): the material library's tools, laminate theory's, the suggestions and the first
draft's steps, each defined once in `api/src/anisotropy_api/tool_groups/materials.py`. These tests hold the group to what each door showed
before the move (the first draft's tools and schema as main 189683c showed them, `tests/fixtures/tool-list/materials-draft-before.json`),
each laminate tool's input to its route's request, and each draft step to the change it is carried as. The list's own rules (one id,
routes that exist, bodies the route reads) are `test_tool_list.py`'s; the MCP server's descriptions are held by its own test."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from anisotropy_api import draft, tool_list
from anisotropy_api.schemas import AnalysisRequest, LaminateProblem, PrescribedCurvatureRequest, RepairRequest, WingRequest
from anisotropy_api.tool_groups import materials

ROOT = Path(__file__).resolve().parents[2]
BEFORE = json.loads((ROOT / "tests" / "fixtures" / "tool-list" / "materials-draft-before.json").read_text(encoding="utf-8"))

NAMES = ["list_materials", "material_values", "search_references", "laminate_response", "solve_laminate", "laminate_moments_for_curvature", "suggest_change",
         "suggest_wing_change", "suggest_repair_change", "search_repair_designs", "search_wing_designs", "search_setup_designs", "set", "scale", "add", "feature", "add_rib", "remove_rib", "move_rib"]
REQUESTS = {"laminate_response": AnalysisRequest, "solve_laminate": LaminateProblem, "laminate_moments_for_curvature": PrescribedCurvatureRequest,
            "suggest_wing_change": WingRequest, "suggest_repair_change": RepairRequest}
# Who shows each tool today: the MCP server (by hand), the first draft, or no door yet (a route only a page calls).
DOORS = {"list_materials": ("mcp",), "material_values": ("mcp",), "search_references": ("mcp",), "suggest_change": ("mcp",), "laminate_response": (), "solve_laminate": ("mcp",),
         "laminate_moments_for_curvature": (), "suggest_wing_change": (), "suggest_repair_change": (), "search_repair_designs": ("mcp",),
         "search_wing_designs": ("mcp",), "search_setup_designs": ("mcp",)}
# The kinds of project a draft's template is (`draft.PAGES`: the two repairs are both a repair).
TEMPLATE_KIND = {"coupon": "coupon", "plate": "plate", "wing": "wing", "repair": "repair", "repair_on_top": "repair"}


def test_the_group_holds_its_tools_once_in_its_order_and_the_list_collects_them():
    assert [t.name for t in materials.TOOLS] == NAMES
    assert all(t.group == "materials" for t in materials.TOOLS)
    assert [t for t in tool_list.every() if t.group == "materials"] == list(materials.TOOLS)
    for t in materials.TOOLS:
        assert t.doors == DOORS.get(t.name, ("draft",)), t.id
        assert not t.generated and not t.service, f"{t.id}: no tool of the group is generated or starts a service's run"


@pytest.mark.parametrize("name", list(REQUESTS))
def test_a_tool_no_door_offers_yet_names_every_key_its_route_reads_and_marks_the_ones_it_needs(name):
    t = tool_list.tool(f"materials.{name}")
    model = REQUESTS[name]
    fields = {key: f for key, f in model.model_fields.items() if key != "toml"}  # a wing or a repair goes as its file's object; its text is the page's
    assert list(t.input["properties"]) == list(fields), f"{t.id}: the keys of {model.__name__}, in its order"
    needed = {key for key, f in fields.items() if f.is_required()}
    assert set(t.input["required"]) == (needed or set(fields)), f"{t.id}: what its route needs, or its one way to give a wing or a repair"
    assert t.route.body == {key: {"from": key} for key in t.input["properties"]}, f"{t.id}: each argument sent as given"
    for key, argument in t.input["properties"].items():
        assert argument.get("type") and argument.get("description", "").strip(), f"{t.id}.{key}: a type and words"
        if "enum" in argument:  # the choices are the request's own
            annotation = model.model_fields[key].annotation
            assert set(argument["enum"]) == set(getattr(annotation, "__args__", ())), f"{t.id}.{key}"


def test_the_first_drafts_tools_are_the_lists_words_exactly_as_main_showed_them():
    shown = {t.name: t.words_at("draft") for t in tool_list.offered("draft")}
    assert shown == BEFORE["tools"], "the draft's tools, its steps and the repair's step changes, in the words main showed"
    assert {t.name for t in materials.DRAFT_STEPS} == {name for name in BEFORE["tools"] if not name.endswith(("steps", "regroup"))}
    names = [t.name for t in tool_list.offered("draft")]
    assert len(names) == len(set(names)), "the draft shows each step once, by its name"
    assert draft.TOOL_WORDS == BEFORE["tools"] and set(draft.TOOL_WORDS) == set(draft.TOOLS), "the draft's words are the list's, as main showed"
    assert draft.draft_view("x", draft.starts(True), True)["tools"] == BEFORE["tools"]
    assert draft.draft_schema(draft.starts(True)) == BEFORE["schema"]["plates"]
    assert draft.draft_schema(draft.starts(False)) == BEFORE["schema"]["no_plates"]


def test_each_draft_step_fits_the_kinds_whose_templates_take_it_and_is_carried_as_that_action():
    for t in materials.DRAFT_STEPS:
        templates = [template for template, actions in draft.ACTIONS.items() if t.name in actions]
        assert t.fits == tuple(dict.fromkeys(TEMPLATE_KIND[template] for template in templates)), t.id
        assert t.kind == "changes" and t.carries == t.name and t.route is None and t.takes == {}, t.id
    # carried as that action: the change the draft makes of the step is the template's own change of that name
    change, reasons = draft.change_of("coupon", "set", {"size": "length", "value": "250", "unit": "mm"}, "make it 250 mm long")
    assert reasons == [] and change["action"] == tool_list.tool("materials.set").carries


def test_the_library_tools_and_the_coupons_suggestion_are_the_mcp_servers_hand_written_tools_with_the_arguments_it_takes():
    assert tool_list.tool("materials.list_materials").input["properties"] == {}
    values = tool_list.tool("materials.material_values")
    assert values.input["required"] == ["material_id"] and set(values.input["properties"]) == {"material_id", "dataset"}
    assert values.route.path == "/v1/materials/{material_id}" and values.route.body is None  # the server makes the query
    suggestion = tool_list.tool("materials.suggest_change")
    assert suggestion.fits == ("coupon", "plate") and list(suggestion.input["properties"]) == ["setup"]
    assert suggestion.route.body is None  # the server sends the setup as the workspace keeps it, under content


def test_the_one_search_fits_every_kind_reads_the_shelf_and_says_a_material_is_never_valued_by_it():
    # ADR-0211: one search every agent calls, on any project, the bonded joint's too; Composite owns it, read-only
    t = tool_list.tool("materials.search_references")
    assert t.kind == "reads" and t.fits == tool_list.PROJECT_KINDS and t.route.path == "/v1/workspace/theory-sections" and t.route.body is None
    assert list(t.input["properties"]) == ["question"] and t.input["required"] == ["question"]
    assert "never valued" in t.words and "material_values" in t.words and "never the project's" in t.words


def test_the_laminate_loads_name_each_resultants_units_from_the_engines_table():
    """A model sent zero moments in "N" and was refused twice (merge desk, 2026-12-10): the argument names the units each kind takes."""
    from anisotropy_engine.units import units_of

    words = tool_list.tool("materials.solve_laminate").input["properties"]["loads"]["description"]
    forces, moments = words.split("Mx, My and Mxy are")
    assert all(unit in forces for unit in units_of("N")) and all(unit in moments for unit in units_of("M"))
    assert "N*mm/mm" in moments and "a zero moment too" in moments
