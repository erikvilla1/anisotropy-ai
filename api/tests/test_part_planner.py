"""The part agent's planner (ADR-0171, `part_planner.py`) and its services (`part_services.py`), without the routes: the edge groups the
server makes from a part map, what the model is shown (never a name the sentence does not write, R-11), the services and the server's
words for one not available yet, every reason a plan is refused, the change made on a copy of the setup, the layup's reader, the units'
tables and the root asked back. The setup's own check runs here as the routes run it (`part_check.py`), on the maps of public parts
(`tests/fixtures/part-agent/`): the product's example wing, a plate, a solid tee, a surface panel and a surface stiffened skin. No
model is called: each plan is what a model might answer, written here."""

from __future__ import annotations

import copy
import dataclasses
import json
import re
from decimal import Decimal
from types import SimpleNamespace

import pytest

from anisotropy_api import account
from anisotropy_api import part_planner as pp
from anisotropy_api import part_services
from anisotropy_api.planner import MAX_STEPS

from part_check import checker, empty, page_setup, part_map
from schema_limits import MOST_UNIONS, assert_within_limits, unions

WING_ASK = ("Put IM7/8552 [45/-45/0/90]s on every wall, clamp the root at y = 0, put 0.5 kPa on the lower skin pushing on its outer "
            "side and run the static check")
WING_NAMES = ("Example straight wing", "Upper skin", "Lower skin", "Front spar", "Rear spar", "Rib 1", "Rib 2", "Rib 3", "Rib 4", "Rib 5")
PANEL_ASK = "Lay up IM7/8552 [0/90]2s on all walls, clamp the end at x = 0, pull the end at x = 200 with 2 kN and solve"


def offer(name: str, setup: dict | None = None) -> pp.Offer:
    return pp.read_offer(part_map(name), empty() if setup is None else setup)


def step(tool: str, quote: str, **given) -> dict:
    """A step as the schema has the model write it: every argument, null where the tool takes none (empty for `pp.EMPTY_ARGS`)."""
    return {"tool": tool, "args": {name: given.get(name, pp.EMPTY_ARGS.get(name)) for name in pp.ARGS}, "quote": quote}


def plan(*steps, service: str | None = "static_check", question: str | None = None, unread=()) -> dict:
    return {"service": service, "steps": list(steps), "question": question, "unread": list(unread)}


WING_PLAN = plan(step("layup", "Put IM7/8552 [45/-45/0/90]s on every wall", walls=["all"], material="im7-8552", layup="[45/-45/0/90]s"),
                 step("hold", "clamp the root at y = 0", edges=["end-y-low"], holds="clamped"),
                 step("pressure", "put 0.5 kPa on the lower skin pushing on its outer side", walls=["W2"], value="0.5", unit="kPa",
                      side="side_a"),
                 step("solve", "run the static check"))
PANEL_PLAN = plan(step("layup", "Lay up IM7/8552 [0/90]2s on all walls", walls=["all"], material="im7-8552", layup="[0/90]2s"),
                  step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped"),
                  step("force", "pull the end at x = 200 with 2 kN", edges=["end-x-high"], value="2", unit="kN", direction="+x"),
                  step("solve", "solve"))


def checked(raw: dict, sentence: str, name: str = "skin-panel-surface", setup: dict | None = None):
    return pp.check_part_plan(raw, sentence, offer(name, setup), checker)


def with_args(raw: dict, n: int, **changed) -> dict:
    """The plan with step n's arguments changed (n from 1)."""
    copied = copy.deepcopy(raw)
    copied["steps"][n - 1]["args"].update(changed)
    return copied


# ----------------------------------------------------------------------------------------------------------- the edge groups

def groups_of(name: str, sentence: str = "clamp it") -> dict[str, dict]:
    return {group["id"]: group for group in pp.part_view(sentence, offer(name))["edge_groups"]}


def test_the_wings_edge_groups_are_its_ends_and_two_walls_edges_along_one_seam_are_one_edge():
    groups = groups_of("product-wing")
    assert list(groups) == ["end-x-low", "end-x-high", "end-y-low", "end-y-high"], "every edge meets another wall: no free edge"
    assert groups["end-y-low"] == {"id": "end-y-low", "is": "the end at y = 0 mm, an end of the span", "walls": ["W1", "W2", "W3", "W4", "W5"],
                                   "edges": 4, "length_mm": 935.5, "lying_in_it": ["W5"]}
    assert groups["end-y-high"]["is"] == "the end at y = 2000 mm, an end of the span" and groups["end-y-high"]["lying_in_it"] == ["W9"]
    assert groups["end-x-low"] == {"id": "end-x-low", "is": "the end at x = 3.7 mm", "walls": ["W1", "W2"], "edges": 1, "length_mm": 2000.0}, \
        "the nose is the two skins' one seam"
    wing = offer("product-wing")
    assert [edge.key for edge in wing.groups["end-y-low"].edges] == [("W1", "E4"), ("W2", "E4"), ("W3", "E4"), ("W4", "E4"), ("W5", "E1"),
                                                                     ("W5", "E2")]
    assert wing.canonical[("W5", "E1")] == ("W1", "E4") and wing.canonical[("W5", "E2")] == ("W2", "E4"), "the root rib's edges are the skins'"


def test_a_plates_edge_groups_are_its_four_ends_its_free_edges_and_each_holes_bore():
    groups = groups_of("plate-two-holes")
    assert [(g["id"], g["is"], g["edges"], g["length_mm"]) for g in groups.values()] == [
        ("end-x-low", "the end at x = 0 mm", 1, 80.0), ("end-x-high", "the end at x = 200 mm", 1, 80.0),
        ("end-y-low", "the end at y = 0 mm", 1, 200.0), ("end-y-high", "the end at y = 80 mm", 1, 200.0),
        ("free-W1", "every edge of W1, none meeting another wall", 4, 560.0),
        ("hole-W1-H1", "the bore of hole H1 of W1 (round, 10 mm across, its centre at (50, 40, 3) mm)", 1, 31.4),
        ("hole-W1-H2", "the bore of hole H2 of W1 (round, 16 mm across, its centre at (150, 40, 3) mm)", 1, 50.3)]
    # each of its four edges is an end alone, so none is offered again by its own id (ADR-0171 amendment 20)
    assert "end-z-low" not in groups, "a plate 3 mm thick has no ends across its thickness: its edges' middles lie at mid-thickness"


def test_a_tees_stiffener_top_is_an_end_and_a_solids_two_walls_keep_their_own_edges():
    groups = groups_of("t-joint")
    assert list(groups) == ["end-x-low", "end-x-high", "end-y-low", "end-y-high", "end-z-high", "free-W1", "free-W2",
                            "edge-W1-E2", "edge-W1-E3", "edge-W2-E1", "edge-W2-E2"], "an edge sharing an end with another wall's is its own too"
    assert (groups["end-z-high"]["is"], groups["end-z-high"]["walls"], groups["end-z-high"]["edges"]) == ("the end at z = 44 mm", ["W2"], 1)
    assert (groups["end-y-low"]["walls"], groups["end-y-low"]["edges"]) == (["W1", "W2"], 2), "a solid's walls each have their part of a face"
    tee = offer("t-joint")
    assert all(tee.canonical[key] == key for key in tee.canonical)


def test_a_surface_stiffeners_edge_on_the_skin_is_not_free_and_the_skins_plane_is_an_end_it_lies_in():
    groups = groups_of("stiffened-skin-surfaces")
    assert groups["free-W2"] == {"id": "free-W2", "is": "the free edges of W2, meeting no other wall", "walls": ["W2"], "edges": 3, "length_mm": 260.0}
    assert groups["end-z-low"]["lying_in_it"] == ["W1"] and groups["end-z-high"]["walls"] == ["W2"]


# ----------------------------------------------------------------------------------------------------------- what the model sees

def test_the_model_never_sees_a_name_the_sentence_does_not_write():
    wing = offer("product-wing")
    sentence = "clamp the end at y = 0 and put 2 kPa on W2"
    blob = json.dumps(pp.part_view(sentence, wing)).lower()
    assert not [name for name in WING_NAMES if name.lower() in blob]
    assert pp.part_view(sentence, wing)["named"] == []
    assert all("name" not in wall for wall in pp.part_view(sentence, wing)["walls"])
    nameless = wing.nameless_map
    assert nameless["name"] is None and all(w["name"] is None for w in nameless["walls"]) and all(b["name"] is None for b in nameless["bodies"])
    assert part_map("product-wing")["walls"][0]["name"] == "Upper skin", "the map given is never changed"
    stiffened = pp.part_view("clamp it", offer("stiffened-skin-surfaces"))
    assert stiffened["part"]["says"] is None, "the shape's words are dropped when a name found its way into them"
    assert all("name" not in wall for wall in stiffened["walls"])


def test_a_name_the_sentence_writes_is_matched_by_the_server_and_only_its_words_reach_the_view():
    wing = offer("product-wing")
    view = pp.part_view(WING_ASK, wing)
    assert view["named"] == [{"words": "lower skin", "walls": ["W2"]}]
    blob = json.dumps(view).lower()
    assert [name for name in WING_NAMES if name.lower() in blob] == ["Lower skin"], "the sentence's own words, and no other name"
    assert pp.names_in("the Lower-Skin and RIB 5", wing) == [{"words": "lower-skin", "walls": ["W2"]}, {"words": "rib 5", "walls": ["W9"]}]
    assert pp.names_in("the skin and the spar", wing) == [], "a name is matched whole, never a word of it"
    assert pp.names_in("rib 50", wing) == [] and pp.names_in("upper skins", wing) == [], "whole words only"


def test_a_name_too_short_or_shaped_like_an_id_names_nothing():
    stated = part_map("plate-two-holes")
    stated["walls"][0]["name"] = "W3"
    assert pp.names_in("put 2 kPa on W3", pp.read_offer(stated, empty())) == []
    stated["walls"][0]["name"] = "AB"
    assert pp.names_in("put 2 kPa on ab", pp.read_offer(stated, empty())) == []
    stated["walls"][0]["name"] = "Cover plate"
    assert pp.names_in("put 2 kPa on the cover plate", pp.read_offer(stated, empty())) == [{"words": "cover plate", "walls": ["W1"]}]


def test_the_view_holds_the_part_its_walls_the_directions_the_materials_and_the_setup_by_ids_and_numbers():
    view = pp.part_view(WING_ASK, offer("product-wing"))
    assert view["sentence"] == WING_ASK and view["services"] == part_services.catalog()
    assert [tool["name"] for tool in view["tools"]] == [t for t in pp.TOOLS if t not in ("coupon", "change_damaged")] and "check" not in pp.TOOLS, "the check is the server's"
    assert view["part"]["is"] == "wing" and view["part"]["root"] == "the sentence puts it at the end at y = 0 mm, an end of the span (end-y-low)"
    assert view["walls"][0] == {"id": "W1", "role": "skin", "shape": "curved one way", "drawn": "at its mid-surface", "thickness_mm": None,
                                "size_mm": [2000.0, 422.7], "centre_mm": [212.1, 1000.0, 21.9], "runs_along": "+y", "side_a": "the outer side"}
    assert view["walls"][4]["side_a"] == "faces +y" and view["walls"][4]["role"] == "rib"
    directions = {d["id"]: d["is"] for d in view["directions"]}
    assert directions["axis-1"] == "along the part's first axis, the span, 2000 mm (y)"
    assert directions["axis-2"] == "along the part's second axis, the chord, 422.7 mm (x)" and "along-W5" in directions
    materials = {m["id"]: m for m in view["materials"]}
    assert materials["im7-8552"]["ply_mm"] == 0.18288 and all("core" not in m["name"].lower() for m in materials.values())
    panel = {d["id"]: d["is"] for d in pp.part_view("clamp it", offer("skin-panel-surface"))["directions"]}
    assert panel["axis-3"] == "along the part's third axis, the thickness (z)", "a surface's thickness is its layup's: no size of 0"
    stated = empty()
    stated["regions"] = [{"id": "R1", "name": "Customer's own region name", "walls": ["W1"], "plies": [], "zero_degrees": [1, 0, 0]}]
    shown = pp.part_view("clamp it", offer("skin-panel-surface", stated))
    assert shown["setup"]["regions"] == [{"id": "R1", "walls": ["W1"], "plies": 0, "materials": [], "zero_degrees": [1, 0, 0]}]
    assert "Customer" not in json.dumps(shown)
    weighed = {**stated, "loads": [{"id": "L1", "is": "acceleration", "on": ["W1"], "acceleration_m_s2": [0, 0, -9.81]}]}
    loads = pp.part_view("is the clamp enough", offer("skin-panel-surface", weighed))["setup"]["loads"]
    assert loads == [{"id": "L1", "is": "acceleration", "walls": ["W1"], "acceleration_m_s2": [0, 0, -9.81]}], "never an edge force"
    edge = part_map("skin-panel-surface")["walls"][0]["edges"][0]["id"]
    bent = {**stated, "loads": [{"id": "L2", "is": "edge moment", "on": [{"wall": "W1", "edge": edge}], "moment_N_mm": [0, 5000, 0]}]}
    loads = pp.part_view("is the clamp enough", offer("skin-panel-surface", bent))["setup"]["loads"]
    assert loads == [{"id": "L2", "is": "edge moment", "edges": 1, "moment_N_mm": [0, 5000, 0], "walls": ["W1"]}], "never an edge force"


FORM = ("changes", "plies", "plies_words")


def test_the_answers_schema_offers_only_the_parts_ids_and_asks_for_the_service():
    wing = offer("product-wing")
    schema = pp.part_schema(wing)
    assert "service" in schema["required"]
    assert schema["properties"]["service"]["anyOf"][0]["enum"] == list(part_services.SERVICE_IDS)
    args = schema["properties"]["steps"]["items"]["properties"]["args"]
    assert args["required"] == [arg for arg in pp.ARGS if arg not in FORM], "the damaged part's form only beside one"
    assert args["properties"]["walls"]["anyOf"][0]["items"]["enum"] == [f"W{n}" for n in range(1, 10)] + ["all"]
    assert args["properties"]["edges"]["anyOf"][0]["items"]["enum"] == list(wing.groups)
    assert schema["properties"]["steps"]["items"]["properties"]["tool"]["enum"] == [t for t in pp.TOOLS if t not in ("coupon", "change_damaged")], "a wing is no panel, and no damaged part is shown"
    assert args["properties"]["quantities"] == {"type": "array", "items": {
        "type": "object", "properties": {"what": {"type": "string", "enum": list(pp.QUANTITIES)}, "text": {"type": "string"}},
        "required": ["what", "text"], "additionalProperties": False}}, "a repair's and a material's values: one plain array, every key required"
    assert args["properties"]["material"]["anyOf"][0]["enum"][-1] == "stated", "the material the sentence states by its constants"


def complexity(schema: dict) -> tuple[int, int]:
    """What the structured outputs limit in a schema: its union-typed parameters (anyOf, or a list of types) and its optional parameters
    (a property its object does not require), summed over the whole schema."""
    unions = optional = 0

    def walk(node) -> None:
        nonlocal unions, optional
        if isinstance(node, dict):
            unions += "anyOf" in node or isinstance(node.get("type"), list)
            if isinstance(node.get("properties"), dict):
                optional += len(set(node["properties"]) - set(node.get("required", [])))
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(schema)
    return unions, optional


def test_the_repair_adds_no_union_and_no_optional_parameter_to_the_answers_schema():
    """The structured outputs take at most 16 union-typed parameters and 24 optional ones over a schema: the repair's values are one
    plain array of objects whose keys are each required, and it reuses the walls and the side, so it adds neither (ADR-0176)."""
    for name in ("product-wing", "skin-panel-surface"):
        schema = pp.part_schema(offer(name))
        unions, optional = complexity(schema)
        args = schema["properties"]["steps"]["items"]["properties"]["args"]
        assert complexity(args["properties"]["quantities"]) == (0, 0)
        without = copy.deepcopy(schema)
        del without["properties"]["steps"]["items"]["properties"]["args"]["properties"]["quantities"]
        without["properties"]["steps"]["items"]["properties"]["args"]["required"].remove("quantities")
        assert complexity(without) == (unions, optional), "the repair adds no union and no optional parameter"
        assert optional == 0 and optional <= 24


@pytest.mark.parametrize("name", ["product-wing", "skin-panel-surface", "open-hole-panel-surface"])
def test_the_answers_schema_stays_within_what_the_api_compiles_so_no_request_is_refused_for_it(name):
    """Every request to the planner carries this schema, and the API refuses all of them past 16 parameters of a union type or 24
    optional ones: the first Assistant check of the layup design (PR #344) had 17 and every request came back errored. The design's
    arguments are never null for that reason: an empty string or list stands for none."""
    schema = pp.part_schema(offer(name))
    assert_within_limits(schema)
    args = schema["properties"]["steps"]["items"]["properties"]["args"]["properties"]
    assert pp.MOST_UNIONS == MOST_UNIONS
    assert [arg for arg in pp.EMPTY_ARGS if arg not in FORM and "anyOf" in args[arg]] == [], "never null, so no union"
    assert len(unions(schema)) <= 14, "two to spare, so that a later service has room for one more choice"


# ----------------------------------------------------------------------------------------------------------- the services

@pytest.fixture
def repair_not_yet(monkeypatch):
    """The catalog as it stood before the repair (ADR-0171): every service is available now (ADR-0176), and the words for one that is
    not, with the plan settled in them, stay for the next service the build order adds."""
    waiting = dataclasses.replace(part_services.BY_ID["repair"], available=False, comes="slice 6")
    monkeypatch.setattr(part_services, "SERVICES", tuple(waiting if s.id == "repair" else s for s in part_services.SERVICES))
    monkeypatch.setitem(part_services.BY_ID, "repair", waiting)


def test_the_services_are_the_founders_build_order_and_each_is_available_now():
    assert [s["id"] for s in part_services.catalog()] == ["static_check", "layup_design", "repair"]
    assert [s.id for s in part_services.available_now()] == ["static_check", "layup_design", "repair"]
    assert [(s.comes, s.available) for s in part_services.SERVICES] == [(None, True), (None, True), (None, True)]
    repair = part_services.catalog()[2]
    assert repair == {"id": "repair", "name": "Repair", "answers": part_services.BY_ID["repair"].answers, "available": True,
                      "needs": ["the static check's setup", "the wall the damage is in, where it is and its diameter",
                                "the repair's steps and each step's length", "the adhesive's shear modulus, thickness and shear strength"]}
    assert part_services.BY_ID["repair"].gives == ("the wall's largest in-plane load at a repair and the adhesive's elastic limit load "
                                                   "there, worked by hand")
    assert repair["answers"].endswith("Not the repair's strength: the adhesive yields before it fails.")
    said = " ".join([repair["answers"], part_services.BY_ID["repair"].gives, *repair["needs"]]).lower()
    assert not re.search(r"\bcarr|strong enough|margin|safety factor|reserve factor|\bpass|\bfail(?!s\.)|(?<!elastic )limit load", said), said


def test_a_sentence_asking_for_a_service_not_available_is_answered_in_the_catalogs_words_and_settled(repair_not_yet):
    assert part_services.unavailable_words("repair") == (
        "Repair is not available for a part yet. Available now: the static check, which gives the largest displacement, each wall's "
        "lowest strength ratio and the supports' reactions under the loads stated on the part, and, when asked, the lowest factors on "
        "them that buckle it or the load it carries at most as its plies fail; the layup design, which gives the "
        "lightest layup of each region that reaches a stated lowest strength ratio, checked by a last solve.")
    out = checked(plan(step("layup", "repair the panel", walls=["all"]), service="repair"), "repair the panel")
    assert (out.ok, out.final, out.steps) == (False, True, [])
    assert out.said == part_services.unavailable_words("repair") and out.reasons == [out.said]
    out = checked(plan(service="beam_check"), "check the beam")
    assert out.reasons == ["beam_check is not a service on offer; they are static_check, layup_design, repair"] and not out.final


# ----------------------------------------------------------------------------------------------------------- a plan kept

def test_a_part_problem_stated_whole_is_seen_and_checked_whole():
    from test_planner import whole
    long = whole(WING_ASK)
    assert pp.part_view(long, offer("product-wing"))["sentence"] == long
    out = checked(WING_PLAN, long, "product-wing")
    assert out.ok and [s["line"] for s in out.steps] == [s["line"] for s in checked(WING_PLAN, WING_ASK, "product-wing").steps]


def test_the_wing_sentence_is_a_layup_a_clamped_root_a_pressure_the_check_and_the_solve():
    out = checked(WING_PLAN, WING_ASK, "product-wing")
    assert out.ok and out.question is None, out.reasons
    assert [(s["n"], s["role"], s["tool"]) for s in out.steps] == [(1, "Setup", "layup"), (2, "Setup", "hold"), (3, "Setup", "pressure"),
                                                                   (4, "Solver", "check"), (5, "Solver", "solve")]
    assert [s["line"] for s in out.steps] == [
        "Lay up all 9 walls (W1 to W9) with IM7 / 8552 [45/-45/0/90]s: 8 plies of 0.18288 mm (the library's ply) from side A, 0 degrees "
        "along the span (y); "
        "W5 to W9 stand across it, so each takes its own length",
        "Clamp the end at y = 0 mm, an end of the span: 4 edges of W1 to W4",
        "A pressure of 0.5 kPa on the lower skin (W2), pushing on its side A (the outer side) toward side B",
        "Check the setup before the solve",
        "Solve the part: the largest displacement, each wall's lowest strength ratio and the supports' reactions. Checked by the maximum "
        "stress criterion at the first ply to fail, not the part's ultimate strength. Static and linear only: no buckling, large "
        "displacement or mesh study"]
    layup, hold, pressure = (s["change"] for s in out.steps[:3])
    assert layup["angles"] == [45.0, -45.0, 0.0, 90.0, 90.0, 0.0, -45.0, 45.0] and layup["thickness_mm"] == 0.18288
    assert [r["walls"] for r in layup["regions"]] == [["W1", "W2", "W3", "W4"], ["W5", "W6", "W7", "W8", "W9"]]
    assert layup["regions"][0]["zero_degrees"] == [0.0, 1.0, 0.0] and layup["regions"][1]["zero_degrees"][0] > 0.9999, "a rib's own length"
    assert hold == {"action": "hold", "on": [{"wall": f"W{n}", "edge": "E4"} for n in range(1, 5)], "holds": "clamped",
                    "effect": {"made": ["S1"], "emptied": [], "changed": []}}, "one edge per seam"
    assert pressure == {"action": "pressure", "on": ["W2"], "pressure_kPa": 0.5, "pushes_on": "side_a",
                        "effect": {"made": ["L1"], "emptied": [], "changed": []}}
    assert layup["effect"] == {"made": ["R1", "R2"], "emptied": [], "changed": []}, "the setup's ids stay in the step's change"
    assert "effect" not in pp.changes_of(out.steps)[0], "the approval makes the ids again"
    assert out.steps[0]["regions"] == [f"W{n}" for n in range(1, 10)] and out.steps[2]["regions"] == ["W2"]
    setup, _ = pp.change_part_setup(empty(), pp.changes_of(out.steps))
    assert checker(pp.nameless(part_map("product-wing")), setup)["state"] == "ready"


def test_a_panel_pulled_at_one_end_and_clamped_at_the_other_is_ready_and_a_force_is_converted_by_the_table():
    out = checked(PANEL_PLAN, PANEL_ASK)
    assert out.ok and out.question is None, out.reasons
    assert out.steps[2]["line"] == "A force of 2 kN (2000 N) pulling (+x) on the end at x = 200 mm: 1 edge of W1, spread evenly along it"
    assert out.steps[2]["change"] == {"action": "force", "on": [{"wall": "W1", "edge": "E2"}], "force_N": [2000.0, 0.0, 0.0],
                                      "effect": {"made": ["L1"], "emptied": [], "changed": []}}


def test_the_solve_says_its_basis_by_the_criterion_the_setup_is_checked_by():
    ask = "use Tsai-Hill and solve it again"
    out = checked(plan(step("criterion", "use Tsai-Hill", criterion="tsai_hill"), step("solve", "solve it again")), ask, "product-wing",
                  page_setup("product-wing"))
    assert out.ok, out.reasons
    assert out.steps[-1]["line"] == (
        "Solve the part: the largest displacement, each wall's lowest strength ratio and the supports' reactions. Checked by the Tsai-Hill "
        "criterion at the first ply to fail, not the part's ultimate strength. Static and linear only: no buckling, large displacement or "
        "mesh study"), "a plan that changes the setup solves the part as changed"
    strength = "first ply to fail, not the part's ultimate strength"
    assert pp.solve_line({"criterion": "max_strain"}).split(". ")[1] == f"Checked by the maximum strain criterion at the {strength}", \
        "a criterion the setup holds"
    assert pp.solve_line({}).split(". ")[1] == f"Checked by the maximum stress criterion at the {strength}", "the engine's default"
    out = checked(plan(step("solve", "solve it")), "solve it", "skin-panel-surface", page_setup("skin-panel-surface"))
    assert out.ok, out.reasons
    assert [s["tool"] for s in out.steps] == ["check", "solve"]
    assert out.steps[-1]["line"].startswith("Solve the part as it is set up, changing nothing: the largest displacement"), \
        "a plan that changes nothing says the setup is solved as it stands"


def test_a_lines_walls_sides_and_sense_are_said_in_the_sentences_words_beside_the_ids():
    """ADR-0171 amendment 1, after the rerun of the real-model check: the engineer reads which wall, which face and which way."""
    ask = "clamp the root at y = 0 and push the tip up with 1 kN"
    out = checked(plan(step("hold", "clamp the root at y = 0", edges=["end-y-low"], holds="clamped"),
                       step("force", "push the tip up with 1 kN", edges=["end-y-high"], value="1", unit="kN", direction="+z")),
                  ask, "product-wing")
    assert out.ok, out.reasons
    assert out.steps[1]["line"].startswith("A force of 1 kN (1000 N) up (+z) on the end at y = 2000 mm"), "up, said beside its axis"
    ask = "put 10 kPa on all walls pushing on side B"
    out = checked(plan(step("pressure", ask, walls=["all"], value="10", unit="kPa", side="side_b")), ask)
    assert out.steps[0]["line"] == "A pressure of 10 kPa on W1, pushing on its side B (facing -z) toward side A", "a flat wall's face"
    ask = "put -0.5 kPa on the upper skin on its outer side"
    out = checked(plan(step("pressure", ask, walls=["W1"], value="-0.5", unit="kPa", side="side_a")), ask, "product-wing")
    assert out.steps[0]["line"] == "A pressure of 0.5 kPa on the upper skin (W1), pushing on its side B (the inner side) toward side A", \
        "a suction on the outer side is a pressure pushing on the inner one"
    ask = "Lay up IM7/8552 [0/90]2s on the upper skin and W2"
    out = checked(plan(step("layup", ask, walls=["W1", "W2"], material="im7-8552", layup="[0/90]2s")), ask, "product-wing")
    assert out.steps[0]["line"].startswith("Lay up W1 and W2 with"), "a name that is not every wall of the step leaves the ids alone"
    ask = "put 1 kPa on W1 and W5"
    out = checked(plan(step("pressure", ask, walls=["W1", "W5"], value="1", unit="kPa", side="side_a")), ask, "product-wing")
    assert out.steps[0]["line"] == "A pressure of 1 kPa on W1 and W5, pushing on each one's side A toward side B", "faces said unlike"
    shown = " ".join(s["line"] for s in checked(WING_PLAN, WING_ASK, "product-wing").steps)
    assert [name for name in WING_NAMES if name.lower() in shown.lower()] == ["Lower skin"], "only the name the sentence writes"


def test_an_incomplete_setup_is_kept_for_a_plan_that_only_adds_to_it():
    ask = "Lay up IM7/8552 [0/90]2s on all walls"
    out = checked(plan(PANEL_PLAN["steps"][0]), ask)
    assert out.ok and [s["tool"] for s in out.steps] == ["layup"]
    setup, _ = pp.change_part_setup(empty(), pp.changes_of(out.steps))
    assert checker(offer("skin-panel-surface").nameless_map, setup)["state"] == "incomplete"


def test_a_solve_on_a_setup_not_ready_is_asked_back_in_the_checks_words():
    ask = "Lay up IM7/8552 [0/90]2s on all walls and solve"
    out = checked(plan(PANEL_PLAN["steps"][0], step("solve", "solve")), ask)
    assert out.ok and [s["tool"] for s in out.steps] == ["layup", "check", "solve"], "the steps read stay beside the question"
    assert out.steps[0]["line"].startswith("Lay up W1 with IM7 / 8552 [0/90]2s") and all(s["state"] == "planned" for s in out.steps)
    assert out.question == ("The setup is not ready to solve: the setup holds the part nowhere: state at least one support on an edge; the "
                            "setup loads the part nowhere: state at least one load, or a support that moves its edges. What should be added "
                            "before the solve?")
    many = {"problems": [{"where": f"W{n}", "says": f"W{n} is in no region, so it has no layup yet."} for n in range(1, 6)]}
    assert pp.not_ready_question(many) == ("The setup is not ready to solve: W1 is in no region, so it has no layup yet; W2 is in no region, so "
                                           "it has no layup yet; W3 is in no region, so it has no layup yet; and 2 more. What should be "
                                           "added before the solve?")


def test_answers_come_after_the_solve_and_ask_the_engineers_question():
    ask = PANEL_ASK + " and tell me which wall has the lowest strength ratio"
    raw = plan(*PANEL_PLAN["steps"], step("answer", "tell me which wall has the lowest strength ratio",
                                          question="Which wall has the lowest strength ratio?"))
    out = checked(raw, ask)
    assert out.ok, out.reasons
    assert [(s["role"], s["tool"]) for s in out.steps][-3:] == [("Solver", "check"), ("Solver", "solve"), ("Report", "answer")]
    assert out.steps[-1]["question"] == "Which wall has the lowest strength ratio?"


POINT_ASK = ("Lay up IM7/8552 [0/90]2s on all walls, clamp the end at x = 0, push the corner at x = 200 mm, y = 80 mm, z = 0 up with "
             "50 N, tell me how far the point (200, 0, 0) mm moves and solve")
POINT_PLAN = plan(step("layup", "Lay up IM7/8552 [0/90]2s on all walls", walls=["all"], material="im7-8552", layup="[0/90]2s"),
                  step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped"),
                  step("point_force", "push the corner at x = 200 mm, y = 80 mm, z = 0 up with 50 N", walls=["W1"],
                       at=["200 mm", "80 mm", "0"], value="50", unit="N", direction="+z"),
                  step("probe", "tell me how far the point (200, 0, 0) mm moves", walls=["W1"], at=["200 mm", "0 mm", "0 mm"]),
                  step("solve", "solve"))


def test_a_force_at_a_point_and_a_point_read_are_each_the_sentences_and_the_solve_says_it_gives_how_far_the_point_moves():
    """A point force and a probe (ADR-0171 amendment 3): one wall, a point whose three coordinates the sentence writes with a unit of
    length (beside each number, or after the brackets of a point), the force read as an edge force's is."""
    out = checked(POINT_PLAN, POINT_ASK)
    assert out.ok and out.question is None, out.reasons
    tools = [s["tool"] for s in out.steps]
    assert tools == ["layup", "hold", "point_force", "probe", "check", "solve"]
    force, probe = out.steps[2], out.steps[3]
    assert force["line"] == "A force of 50 N up (+z) at the point x = 200 mm, y = 80 mm, z = 0 of W1"
    assert force["change"] == {"action": "point force", "wall": "W1", "at_mm": [200.0, 80.0, 0.0], "force_N": [0.0, 0.0, 50.0],
                               "effect": {"made": ["L1"], "emptied": [], "changed": []}}
    assert probe["line"] == "Read the point x = 200 mm, y = 0, z = 0 of W1: how far it moves and every ply's stress through the thickness there"
    assert probe["change"] == {"action": "probe", "wall": "W1", "at_mm": [200.0, 0.0, 0.0],
                               "effect": {"made": ["P1"], "emptied": [], "changed": []}}
    assert out.steps[-1]["line"].startswith("Solve the part: how far each point read moves and its plies' stresses, then the largest displacement, each")
    setup, _ = pp.change_part_setup(empty(), pp.changes_of(out.steps))
    assert setup["loads"] == [{"id": "L1", "is": "point force", "wall": "W1", "at_mm": [200.0, 80.0, 0.0], "force_N": [0.0, 0.0, 50.0]}]
    assert setup["probes"] == [{"id": "P1", "wall": "W1", "at_mm": [200.0, 0.0, 0.0]}]
    view = pp.part_view("solve it again", offer("skin-panel-surface", setup))["setup"]
    assert view["loads"] == [{"id": "L1", "is": "point force", "walls": ["W1"], "at_mm": [200.0, 80.0, 0.0], "force_N": [0.0, 0.0, 50.0]}]
    assert view["probes"] == [{"id": "P1", "wall": "W1", "at_mm": [200.0, 0.0, 0.0]}]


def test_a_point_read_takes_the_heights_the_sentence_asks_the_stresses_at_by_fixed_patterns():
    """ADR-0198 amendment 4: a probe's heights are copied from the sentence and read by fixed patterns, the part's z turned to the wall's
    side A by its normal; a second step at the same point adds its heights to the point already read."""
    ask = ("clamp the end at x = 0, then give the normal stress at the point (100, 40, 0) mm on the top face (z = +h/2), at z = +h/4, "
           "at z = -0.25 mm and on the mid-plane, and solve")
    raw = plan(step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped"),
               step("probe", "the normal stress at the point (100, 40, 0) mm", walls=["W1"], at=["100 mm", "40 mm", "0"],
                    quantities=[{"what": "height", "text": "the top face (z = +h/2)"}, {"what": "height", "text": "z = +h/4"}]),
               step("probe", "at z = -0.25 mm and on the mid-plane", walls=["W1"], at=["100 mm", "40 mm", "0"],
                    quantities=[{"what": "height", "text": "z = -0.25 mm"}, {"what": "height", "text": "mid-plane"}]),
               step("solve", "solve"))
    out = checked(raw, ask)
    assert out.ok, out.reasons
    normal_z = offer("skin-panel-surface").walls["W1"].normal[2]
    up = 1 if normal_z > 0 else -1
    first = out.steps[1]
    assert first["change"]["heights"] == [{"of_thickness": 0.5 * up}, {"of_thickness": 0.25 * up}]
    assert first["line"].endswith("and the stresses at the top face (z = +h/2) (side A's face) and z = +h/4 (0.25 of the thickness "
                                  "toward side A)") if up > 0 else "side B" in first["line"]
    setup, _ = pp.change_part_setup(empty(), pp.changes_of(out.steps))
    assert setup["probes"] == [{"id": "P1", "wall": "W1", "at_mm": [100.0, 40.0, 0.0],
                                "heights": [{"of_thickness": 0.5 * up}, {"of_thickness": 0.25 * up}, {"mm": -0.25 * up},
                                            {"of_thickness": 0.0}]}]


@pytest.mark.parametrize(("text", "reason"), [
    ("z = +3h/4", "z = +3h/4 lies outside the laminate"),
    ("x = +h/4", "x = +h/4 is a height along x, and W1's thickness does not lie along x"),
    ("somewhere inside", "somewhere inside is not a height the reader reads"),
])
def test_a_height_the_reader_cannot_place_is_refused_in_words(text, reason):
    ask = f"read the stress at the point (100, 40, 0) mm at {text}"
    raw = plan(step("probe", ask, walls=["W1"], at=["100 mm", "40 mm", "0"], quantities=[{"what": "height", "text": text}]))
    out = checked(raw, ask)
    assert not out.ok and any(reason in r for r in out.reasons), out.reasons


def test_how_far_the_values_can_be_trusted_is_a_study_in_place_of_the_solve_carried_as_the_solve_on_three_meshes():
    """ADR-0189 amendment 2: a study stands in place of the solve; its step is the page's solve with `mesh_study`, its line says the
    three meshes and that each value read is judged; the plan holds no solve beside it."""
    ask = PANEL_ASK.replace(" and solve", ", solve and tell me how far the values can be trusted")
    raw = plan(*PANEL_PLAN["steps"][:-1], step("study", "solve and tell me how far the values can be trusted"),
               step("answer", "tell me how far the values can be trusted", question="How far can I trust the values?"))
    out = checked(raw, ask)
    assert out.ok and out.question is None, out.reasons
    solve = next(s for s in out.steps if s["tool"] == "solve")
    assert solve["mesh_study"] is True and solve["line"].startswith("Solve the part on three meshes, each finer everywhere by 1.5")
    assert [s["tool"] for s in out.steps][-3:] == ["check", "solve", "answer"]
    assert not any("mesh_study" in s for s in out.steps if s is not solve)
    both = plan(*PANEL_PLAN["steps"], step("study", "tell me how far the values can be trusted"))
    refused = checked(both, ask)
    assert not refused.ok and any("a study solves the part on three meshes, so the plan holds no solve beside it" in r for r in refused.reasons)


def test_a_study_planned_with_no_answer_still_answers_how_far_the_values_can_be_trusted():
    """ADR-0189 amendment 5: a sentence that asks how far its values can be trusted, planned as a study with no answer step, gets the
    answer in the server's words after the study; a plan that asks its own question keeps only its own; a study asked for by name, with
    no such question, gets none."""
    ask = PANEL_ASK.replace(" and solve", ", solve and say how reliable the numbers are")
    out = checked(plan(*PANEL_PLAN["steps"][:-1], step("study", "solve and say how reliable the numbers are")), ask)
    assert out.ok and [s["tool"] for s in out.steps][-3:] == ["check", "solve", "answer"], out.reasons
    assert out.steps[-1]["question"] == "How far can I trust the values?" and out.steps[-1]["quote"] == "solve and say how reliable the numbers are"
    own = checked(plan(*PANEL_PLAN["steps"][:-1], step("study", "solve and say how reliable the numbers are"),
                       step("answer", "say how reliable the numbers are", question="How reliable are the numbers?")), ask)
    assert own.ok and [s.get("question") for s in own.steps if s["tool"] == "answer"] == ["How reliable are the numbers?"], own.reasons
    named = checked(plan(*PANEL_PLAN["steps"][:-1], step("study", "run a mesh study")), PANEL_ASK.replace(" and solve", " and run a mesh study"))
    assert named.ok and [s["tool"] for s in named.steps][-2:] == ["check", "solve"], "a study asked for by name asks no question"


def test_listed_total_thicknesses_are_cases_carried_as_the_solve_with_its_sweep():
    """ADR-0171 amendment 7: the same part at several listed total thicknesses is one cases step in place of the solve; the page's
    solve carries the sweep (the walls, each thickness in mm), its line lists the cases as written; each case's setup is checked."""
    ask = PANEL_ASK.replace(" and solve", " and solve it at total thicknesses of 1, 2 and 4 mm")
    raw = plan(*PANEL_PLAN["steps"][:-1], step("cases", "solve it at total thicknesses of 1, 2 and 4 mm", walls=["all"],
                                               quantities=[{"what": "total_thickness", "text": "total thicknesses of 1, 2 and 4 mm"}]))
    out = checked(raw, ask)
    assert out.ok and out.question is None, out.reasons
    solve = next(s for s in out.steps if s["tool"] == "solve")
    assert solve["sweep"]["what"] == "total_thickness" and solve["sweep"]["values"] == [1.0, 2.0, 4.0]
    assert set(solve["sweep"]["walls"]) == set(offer("skin-panel-surface").walls)
    assert solve["line"].startswith("Solve the part once for each total thickness of ") and "1 mm, 2 mm and 4 mm (3 cases)" in solve["line"]
    assert not any("sweep" in s for s in out.steps if s is not solve)


def test_listed_force_sizes_are_cases_of_the_one_force_the_plan_makes():
    ask = PANEL_ASK.replace(" with 2 kN and solve", " and solve it at 1, 2 and 5 kN")
    raw = plan(*PANEL_PLAN["steps"][:2],
               step("force", "pull the end at x = 200", edges=["end-x-high"], value="5", unit="kN", direction="+x"),
               step("cases", "solve it at 1, 2 and 5 kN", quantities=[{"what": "load_size", "text": "1, 2 and 5 kN"}]))
    out = checked(raw, ask)
    assert out.ok, out.reasons
    solve = next(s for s in out.steps if s["tool"] == "solve")
    made = next(s for s in out.steps if s["tool"] == "force")["change"]["effect"]["made"][0]
    assert solve["sweep"] == {"what": "load", "load": made, "values": [1000.0, 2000.0, 5000.0]}
    assert "size of the force: 1 kN (1000 N), 2 kN (2000 N) and 5 kN (5000 N) (3 cases)" in solve["line"]


@pytest.mark.parametrize(("text", "walls", "quote", "reason"), [
    ("1, 2 and 4", ["all"], "solve it at total thicknesses of 1, 2 and 4 mm", "is not values with their unit"),
    ("4 mm", ["all"], "solve it at total thicknesses of 1, 2 and 4 mm", "lists from 2 to 8 values; 1 was read"),
    ("1, 2 and 4 mm", None, "solve it at total thicknesses of 1, 2 and 4 mm", "names the walls whose layup it makes thicker or thinner"),
    ("1, 2 and 4 mm", ["all"], "1, 2 and 4 mm", "are not said to be thicknesses"),
])
def test_cases_that_are_not_the_sentences_list_are_refused(text, walls, quote, reason):
    ask = PANEL_ASK.replace(" and solve", " and solve it at total thicknesses of 1, 2 and 4 mm")
    raw = plan(*PANEL_PLAN["steps"][:-1], step("cases", quote, walls=walls, quantities=[{"what": "total_thickness", "text": text}]))
    out = checked(raw, ask)
    assert not out.ok and any(reason in r for r in out.reasons), out.reasons


def test_cases_beside_a_solve_and_a_thickness_past_the_thickest_ply_are_refused():
    ask = PANEL_ASK.replace(" and solve", " and solve it at total thicknesses of 1 and 40 mm")
    cases = step("cases", "solve it at total thicknesses of 1 and 40 mm", walls=["all"],
                 quantities=[{"what": "total_thickness", "text": "total thicknesses of 1 and 40 mm"}])
    both = checked(plan(*PANEL_PLAN["steps"], cases), ask)
    assert any("cases solve the part once for each value, so the plan holds no other solve" in r for r in both.reasons), both.reasons
    thick = checked(plan(*PANEL_PLAN["steps"][:-1], cases), ask)
    assert not thick.ok and any("the case at 40 mm is not one the solve takes" in r for r in thick.reasons), thick.reasons


def test_thicknesses_listed_as_ratios_of_a_stated_size_are_worked_out_by_code_and_shown_per_case():
    """ADR-0171 amendment 8 with ADR-0207: "a/h = 50, 100 and 200 with a = 200 mm" lists three total thicknesses; each is worked out by
    the shared code from the ratio's words with one value and the size, and the cases line shows each working."""
    ask = PANEL_ASK.replace(" and solve", " and solve it for a/h = 50, 100 and 200, where a = 200 mm and h is the total thickness")
    raw = plan(*PANEL_PLAN["steps"][:-1],
               step("cases", "solve it for a/h = 50, 100 and 200, where a = 200 mm and h is the total thickness", walls=["all"],
                    quantities=[{"what": "total_thickness", "text": "a/h = 50, 100 and 200"}, {"what": "ratio_size", "text": "a = 200 mm"}]))
    out = checked(raw, ask)
    assert out.ok, out.reasons
    solve = next(s for s in out.steps if s["tool"] == "solve")
    assert solve["sweep"]["values"] == pytest.approx([4.0, 2.0, 1.0])
    assert "h = 200 mm / 50 = 4 mm, h = 200 mm / 100 = 2 mm and h = 200 mm / 200 = 1 mm (3 cases)" in solve["line"]


def test_ratio_cases_ask_which_size_a_ratio_divides_and_refuse_a_size_that_is_the_thickness():
    ask = PANEL_ASK.replace(" and solve", " and solve it for total thicknesses at a/h = 50 and 100, where b = 200 mm and the total is 2 mm thick")
    cases = step("cases", "solve it for total thicknesses at a/h = 50 and 100", walls=["all"],
                 quantities=[{"what": "total_thickness", "text": "a/h = 50 and 100"}, {"what": "ratio_size", "text": "b = 200 mm"}])
    out = checked(plan(*PANEL_PLAN["steps"][:-1], cases), ask)
    assert not out.ok and any("the words do not say whether 200 mm is a or h of a/h = 50: say which" in r for r in out.reasons), out.reasons
    thick = with_args(plan(*PANEL_PLAN["steps"][:-1], cases), 4, quantities=[
        {"what": "total_thickness", "text": "a/h = 50 and 100"}, {"what": "ratio_size", "text": "the total is 2 mm thick"}])
    out = checked(thick, ask)
    assert not out.ok and any("its size for the listed ratios is a thickness" in r for r in out.reasons), out.reasons


def test_a_list_reads_one_unit_after_the_last_value_or_each_values_own():
    assert pp.read_listed("2, 4 and 8 mm", pp.LENGTH_UNITS) == ([(Decimal(2), "mm"), (Decimal(4), "mm"), (Decimal(8), "mm")], None)
    assert pp.read_listed("1 kN, 2000 N", pp.FORCE_UNITS) == ([(Decimal(1), "kN"), (Decimal(2000), "N")], None)
    assert pp.read_listed("2 mm, 4 and 8", pp.LENGTH_UNITS)[1] is not None


def test_a_point_in_inches_is_converted_by_the_table_and_said_in_millimetres_beside():
    ask = "clamp the end at x = 0 and read how far the point x = 7.874 in, y = 1.5 in, z = 0 moves"
    out = checked(plan(step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped"),
                       step("probe", "read how far the point x = 7.874 in, y = 1.5 in, z = 0 moves", walls=["W1"],
                            at=["7.874 in", "1.5 in", "0"])), ask)
    assert out.ok, out.reasons
    assert out.steps[1]["line"] == ("Read the point x = 7.874 in, y = 1.5 in, z = 0 (200, 38.1, 0 mm) of W1: how far it moves and every ply's "
                                    "stress through the thickness there")
    assert out.steps[1]["change"]["at_mm"] == pytest.approx([199.9996, 38.1, 0.0])


@pytest.mark.parametrize(("what", "changed", "reason"), [
    ("a coordinate the sentence does not write", {"at": ["210 mm", "80 mm", "0"]},
     "step 3: x: 210 is not a number the sentence writes; a value is copied as written and the tools convert it"),
    ("a coordinate in another unit than the sentence's", {"at": ["200 in", "80 mm", "0"]},
     "step 3: x: the sentence writes 200 in mm, and the step gives it in in"),
    ("a coordinate with no unit", {"at": ["200", "80 mm", "0"]},
     "step 3: x: the coordinate 200 has no unit of length (mm, cm, m, in); a coordinate is taken only with the unit the sentence writes"),
    ("two values only", {"at": ["200 mm", "80 mm"]}, "step 3: a point force gives its point as three values, x, y and z, each with its unit"),
    ("no wall", {"walls": None}, "step 3: a point force names the one wall its point is on"),
    ("a force with no direction", {"direction": None}, "step 3: a force names the direction it acts along: +x, -x, +y, -y, +z or -z"),
    ("a direction the sentence contradicts", {"direction": "-z"}, "step 3: the sentence says up, and the step's force points along -z"),
])
def test_a_point_or_a_force_that_is_not_the_sentences_is_refused(what, changed, reason):
    out = checked(with_args(POINT_PLAN, 3, **changed), POINT_ASK)
    assert not out.ok, what
    if reason is not None:
        assert reason in out.reasons, (what, out.reasons)


def test_a_point_off_its_walls_plane_is_refused_in_the_checks_words_on_its_step():
    ask = POINT_ASK.replace("z = 0 up", "z = 5 mm up")
    raw = with_args(POINT_PLAN, 3, at=["200 mm", "80 mm", "5 mm"])
    raw["steps"][2]["quote"] = raw["steps"][2]["quote"].replace("z = 0 up", "z = 5 mm up")
    out = checked(raw, ask)
    assert not out.ok
    assert out.reasons == ["step 3: L1's point (200, 80, 5) mm lies 5 mm off the plane of W1: a point of a wall lies on its mid-surface, "
                           "or within half its layup's thickness (0.7315 mm) of it"]


MATERIAL_ASK = ("Lay up all walls with [0/90]2s of our tape, E1 = 150 GPa, E2 = 9 GPa, G12 = 5 GPa, nu12 = 0.3, 1.2 mm thick in total; "
                "clamp the end at x = 0, push the corner at x = 200 mm, y = 80 mm, z = 0 up with 50 N and solve")
TAPE = [{"what": "name", "text": "our tape"}, {"what": "E1", "text": "E1 = 150 GPa"}, {"what": "E2", "text": "E2 = 9 GPa"},
        {"what": "G12", "text": "G12 = 5 GPa"}, {"what": "nu12", "text": "nu12 = 0.3"}]
MATERIAL_PLAN = plan(step("material", "of our tape, E1 = 150 GPa, E2 = 9 GPa, G12 = 5 GPa, nu12 = 0.3", quantities=TAPE),
                     step("layup", "Lay up all walls with [0/90]2s of our tape", walls=["all"], material="stated", layup="[0/90]2s",
                          quantities=[{"what": "total_thickness", "text": "1.2 mm thick in total"}]),
                     step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped"),
                     step("point_force", "push the corner at x = 200 mm, y = 80 mm, z = 0 up with 50 N", walls=["W1"],
                          at=["200 mm", "80 mm", "0"], value="50", unit="N", direction="+z"),
                     step("solve", "solve"))


def test_a_ply_material_the_sentence_states_by_its_constants_is_its_own_and_its_layup_takes_it_with_the_total_thickness():
    """A material step (ADR-0171 amendment 4): each constant copied with its label and unit, converted by the server's table; a layup of
    the stated material after it, its plies the total thickness over their count. Without strengths the line says no strength ratio."""
    out = checked(MATERIAL_PLAN, MATERIAL_ASK)
    assert out.ok and out.question is None, out.reasons
    assert [s["tool"] for s in out.steps] == ["material", "layup", "hold", "point_force", "check", "solve"]
    material, layup = out.steps[0], out.steps[1]
    assert material["line"] == ("The ply material the sentence states, our tape: E1 = 150 GPa (150000 MPa), E2 = 9 GPa (9000 MPa), "
                                "G12 = 5 GPa (5000 MPa), nu12 = 0.3; no strengths, so its plies get no strength ratio. Taken as written, "
                                "not checked against a library; through the thickness the solve takes E3 = E2, G13 = G12, G23 = E2 / 3 "
                                "and nu13 = nu23 = 0")
    assert material["change"] == {"action": "material", "material": {"name": "our tape", "E1_MPa": 150000.0, "E2_MPa": 9000.0,
                                                                      "G12_MPa": 5000.0, "nu12": 0.3},
                                  "effect": {"made": ["M1"], "emptied": [], "changed": []}}
    assert layup["line"].startswith("Lay up W1 with the stated material, our tape, [0/90]2s: 8 plies of 0.15 mm (1.2 mm in total over 8 "
                                    "plies) from side A")
    setup, _ = pp.change_part_setup(empty(), pp.changes_of(out.steps))
    assert setup["materials"] == [{"id": "M1", "name": "our tape", "E1_MPa": 150000.0, "E2_MPa": 9000.0, "G12_MPa": 5000.0, "nu12": 0.3}]
    assert {(p["material"], p["thickness_mm"]) for p in setup["regions"][0]["plies"]} == {("M1", 0.15)}
    assert pp.part_view("solve it again", offer("skin-panel-surface", setup))["setup"]["materials"] == [{"id": "M1", "strengths": False}]


def test_a_sentence_written_with_decimal_commas_is_shown_and_read_with_points():
    """ADR-0139 amendment 6: the planner's model is shown each decimal comma as a point and the checks read the same words, so the
    plan a model writes with points is kept and no question about the commas is needed."""
    ask = MATERIAL_ASK.replace("nu12 = 0.3", "nu12 = 0,3").replace("1.2 mm", "1,2 mm")
    assert ask != MATERIAL_ASK

    class Model:
        seen: list = []

        def plan(self, view, schema, system=None):
            self.seen.append(view)
            return SimpleNamespace(raw=copy.deepcopy(MATERIAL_PLAN), reason=None, writer="model", model="stand-in", call=None)

    made = pp.make_part_plan(Model(), ask, offer("skin-panel-surface"), checker, [])
    assert made.state == "proposed", (made.reason, made.question)
    assert len(Model.seen) == 1 and "nu12 = 0.3, 1.2 mm thick" in json.dumps(Model.seen[0]) and "0,3" not in json.dumps(Model.seen[0])
    assert made.steps[0]["change"]["material"]["nu12"] == 0.3 and made.steps[1]["change"]["thickness_mm"] == pytest.approx(0.15)
    # the account of the request reads the statement the same way: a quote written with a point holds its place
    spans = [s["quote"] for s in made.steps if s.get("quote")]
    assert account.not_placed(ask, spans) == account.not_placed(MATERIAL_ASK, spans) == ["1.2 mm"]


def test_a_material_in_msi_with_its_strengths_and_density_is_converted_by_the_tables():
    ask = ("our tape: E11 = 22 Msi, E22 = 1.3 Msi, G12 = 0.7 Msi, nu12 = 0.28, F1t = 300 ksi, F1c = 200 ksi, F2t = 9 ksi, F2c = 30 ksi, "
           "F6 = 14 ksi, density 0.057 lb/in^3")
    quantities = [{"what": "name", "text": "our tape"}, {"what": "E1", "text": "E11 = 22 Msi"}, {"what": "E2", "text": "E22 = 1.3 Msi"},
                  {"what": "G12", "text": "G12 = 0.7 Msi"}, {"what": "nu12", "text": "nu12 = 0.28"},
                  *({"what": key, "text": f"{key} = {value} ksi"} for key, value in
                    (("F1t", 300), ("F1c", 200), ("F2t", 9), ("F2c", 30), ("F6", 14))),
                  {"what": "density", "text": "density 0.057 lb/in^3"}]
    out = checked(plan(step("material", ask, quantities=quantities), service=None), ask)
    assert out.ok, out.reasons
    stated = out.steps[0]["change"]["material"]
    assert stated["E1_MPa"] == pytest.approx(22 * 6894.757293168, rel=1e-12) and stated["nu12"] == 0.28
    assert stated["strengths_MPa"]["F6"] == pytest.approx(14 * 6.894757293168, rel=1e-12)
    assert stated["density_kg_m3"] == pytest.approx(0.057 * 27679.9047102, rel=1e-9)
    assert out.steps[0]["line"].startswith("The ply material the sentence states, our tape: E1 = 22 Msi (151685 MPa), E2 = 1.3 Msi")
    assert "no strength ratio" not in out.steps[0]["line"]


LISTED = ("ply data: E1 140 GPa, E2 10 GPa, G12 5 GPa, v12 0.3, Xt 1900, Xc 1200, Yt 50, Yc 200, S 80 MPa; E1 135, E2 8.5, G12 4.5 GPa "
          "for the other tape")


@pytest.mark.parametrize(("copies", "strengths", "moduli"), [
    ({"F1t": "Xt 1900", "F1c": "Xc 1200", "F2t": "Yt 50", "F2c": "Yc 200", "F6": "S 80 MPa"},
     {"F1t": 1900.0, "F1c": 1200.0, "F2t": 50.0, "F2c": 200.0, "F6": 80.0}, None),
    ({"E1": "E1 135", "E2": "E2 8.5", "G12": "G12 4.5 GPa"}, None, (135000.0, 8500.0, 4500.0)),
], ids=["strengths with one unit after the last", "moduli with one unit after the last"])
def test_a_list_of_values_of_one_kind_that_writes_one_unit_after_its_last_gives_each_that_unit(copies, strengths, moduli):
    quantities = [{"what": "name", "text": "ply data"}, {"what": "E1", "text": "E1 140 GPa"}, {"what": "E2", "text": "E2 10 GPa"},
                  {"what": "G12", "text": "G12 5 GPa"}, {"what": "nu12", "text": "v12 0.3"}]
    quantities = [q for q in quantities if q["what"] not in copies] + [{"what": k, "text": v} for k, v in copies.items()]
    out = checked(plan(step("material", LISTED, quantities=quantities), service=None), LISTED)
    assert out.ok, out.reasons
    stated = out.steps[0]["change"]["material"]
    if strengths:
        assert stated["strengths_MPa"] == strengths
        assert "F1t = 1900 MPa, F1c = 1200 MPa" in out.steps[0]["line"]
    else:
        assert (stated["E1_MPa"], stated["E2_MPa"], stated["G12_MPa"]) == moduli


@pytest.mark.parametrize(("sentence", "what", "number", "unit"), [
    ("Xt 1900, Xc 1200 and S 80 MPa", "F1t", "1900", "MPa"),
    ("Xt 1900, Xc 1200, S 80", "F1t", "1900", ""),  # no unit anywhere
    ("Xt 1900, nu12 0.3, S 80 MPa", "F1t", "1900", ""),  # the list holds a value of another kind
    ("Xt 1900, E2 9 GPa", "F1t", "1900", ""),  # a modulus is not a strength
    ("Xt 1900 in the fibre direction, S 80 MPa", "F1t", "1900", ""),
    ("Xt 1900, S 80 MPa; also Xt 1900, S 80 ksi", "F1t", "1900", ""),  # two lists, two units
    ("Xt 1900 MPa, Xc 1200 MPa", "F1t", "1900", "MPa"),  # its own unit
    ("nu12 0.3, S 80 MPa", "nu12", "0.3", ""),  # nu12 takes no unit
])
def test_the_unit_after_a_lists_last_value_is_read_only_for_a_run_of_one_kind(sentence, what, number, unit):
    assert pp._list_unit(what, Decimal(number), sentence) == unit


@pytest.mark.parametrize(("what", "n", "changed", "reason"), [
    ("a modulus with no label", 1, {"quantities": [*TAPE[:1], {"what": "E1", "text": "150 GPa"}, *TAPE[2:]]},
     "step 1: its copy of E1 has no label that says it is E1: a constant is copied with its label, as the sentence writes it"),
    ("one constant given as another", 1, {"quantities": [*TAPE[:2], {"what": "E2", "text": "E1 = 150 GPa"}, *TAPE[3:]]},
     "step 1: its copy of E2 has no label that says it is E2: a constant is copied with its label, as the sentence writes it"),
    ("a value not in the sentence", 1, {"quantities": [*TAPE[:1], {"what": "E1", "text": "E1 = 160 GPa"}, *TAPE[2:]]},
     "step 1: its copy of E1 is not words of the sentence: a value is copied as the sentence writes it"),
    ("no nu12", 1, {"quantities": TAPE[:4]},
     "step 1: a ply material stated by its constants gives E1, E2, G12 and nu12 as the sentence writes them, and the step gives no nu12"),
    ("two values in one copy", 1, {"quantities": [*TAPE[:1], {"what": "E1", "text": "E1 = 150 GPa, E2 = 9 GPa"}, *TAPE[2:]]},
     "step 1: its copy of E1 holds more than one value: copy one label and its value"),
    ("a layup of the stated material before it is stated", 2, {"material": "stated", "quantities": []}, None),
    ("a total thickness and a ply thickness", 2, {"value": "1.2", "unit": "mm"},
     "step 2: a layup gives its ply thickness or its total thickness, not both"),
    ("a total thickness the words do not call a total", 2, {"quantities": [{"what": "total_thickness", "text": "1.2 mm"}]},
     "step 2: its copy of the layup's total thickness does not say it is the total (thick, total or overall)"),
    ("the stated material with no thickness", 2, {"quantities": []},
     "step 2: the sentence gives no ply thickness for the stated material, which has none of its own: it is set only as the sentence "
     "writes it, a ply's thickness or the layup's total"),
])
def test_a_material_or_its_layup_that_is_not_the_sentences_is_refused(what, n, changed, reason):
    raw = with_args(MATERIAL_PLAN, n, **changed)
    if what.startswith("a layup of the stated material before"):
        raw["steps"] = raw["steps"][1:]
        reason = "step 1: a layup of the stated material comes after the material step that states it"
    out = checked(raw, MATERIAL_ASK)
    assert not out.ok, what
    assert reason in out.reasons, (what, out.reasons)


SOME_CONSTANTS = "use a tape with E1 = 150 GPa and E2 = 9 GPa on all the walls"


@pytest.mark.parametrize("raw", [
    plan(question="What layup should the tape with E1 = 150 GPa and E2 = 9 GPa have?", service=None),
    plan(step("material", SOME_CONSTANTS, quantities=TAPE[:3]), service=None),
    plan(step("layup", "use a tape on all the walls", walls=["all"], material="im7-8552", layup="[0/90]2s"), service=None),
], ids=["a model's narrower question", "a material step short of two constants", "a library material in its place"])
def test_a_material_stated_by_some_of_its_constants_is_asked_back_for_every_one_missing_at_once_whatever_was_planned(raw):
    """ADR-0171 amendment 5: the sentence gives E1 and E2 and no layup or thickness. One question in the server's words asks for the two
    constants missing, the layup and the thickness, and names what was read; no step is kept, so nothing is set from a library."""
    out = checked(raw, SOME_CONSTANTS)
    assert out.steps == [] and out.reasons == []
    assert out.question == ("The sentence gives the ply material's E1 and E2, and a solve needs all four of E1, E2, G12 and nu12: what "
                            "are its G12 and nu12, the layup it is laid up in, and its ply thickness (or the layup's total thickness)?")


@pytest.mark.parametrize(("sentence", "question"), [
    ("lay up [0/90]2s of a tape with E11 = 22 Msi, G12 = 0.7 Msi, 0.005 in thick plies",
     "The sentence gives the ply material's E1 and G12, and a solve needs all four of E1, E2, G12 and nu12: what are its E2 and nu12?"),
    ("design the skin's layup in a tape with E1 = 150 GPa and nu12 = 0.3",
     "The sentence gives the ply material's E1 and nu12, and a solve needs all four of E1, E2, G12 and nu12: what are its E2 and G12, "
     "and its ply thickness (or the layup's total thickness)?"),
    (MATERIAL_ASK, None),  # all four stated: planned as before
    ("what is the shear modulus of the skin?", None),  # a label with no value is no constant stated
    ("repair the dent on the skin with an adhesive of shear modulus 1 GPa", None),  # an adhesive's, not a ply's
    ("push the corner at x = 200 mm, y = 80 mm, z = 0 up with 50 N and solve", None),
], ids=["a layup and thickness written", "a design chooses the layup", "all four", "a label alone", "an adhesive", "no material"])
def test_the_material_question_asks_only_what_the_sentence_leaves_out_and_nothing_where_it_states_none_or_all(sentence, question):
    assert pp.material_question(sentence, offer("skin-panel-surface")) == question


def test_a_setup_that_holds_a_material_of_its_own_is_not_asked_back_for_it():
    """The sentence may be changing the setup's own material: the material step's own check says what it lacks."""
    owned = {**empty(), "materials": [{"id": "M1", "name": "our tape", "E1_MPa": 150000.0, "E2_MPa": 9000.0, "G12_MPa": 5000.0, "nu12": 0.3}]}
    assert pp.material_question(SOME_CONSTANTS, offer("skin-panel-surface", owned)) is None


def test_a_material_of_the_same_name_replaces_the_setups_and_a_layup_of_the_stated_material_takes_the_setups_only_one():
    first = {"action": "material", "material": {"name": "our tape", "E1_MPa": 150000.0, "E2_MPa": 9000.0, "G12_MPa": 5000.0, "nu12": 0.3}}
    again = {"action": "material", "material": {**first["material"], "E2_MPa": 9500.0}}
    setup, effects = pp.change_part_setup(empty(), [first])
    setup, effects = pp.change_part_setup(setup, [again])
    assert setup["materials"] == [{"id": "M1", **again["material"]}] and effects[0] == {"made": [], "emptied": [], "changed": ["M1"]}
    layup = {"action": "layup", "material": "stated", "thickness_mm": 0.15, "angles": [0.0, 90.0],
             "regions": [{"walls": ["W1"], "zero_degrees": [1, 0, 0]}]}
    laid, _ = pp.change_part_setup(setup, [layup])
    assert {p["material"] for p in laid["regions"][0]["plies"]} == {"M1"}
    with pytest.raises(pp.ChangeRefused, match="comes after the material step"):
        pp.change_part_setup(empty(), [layup])


def test_a_point_force_replaces_one_at_the_same_point_a_probe_is_kept_once_and_an_unload_of_its_wall_takes_the_force_off():
    first = {"action": "point force", "wall": "W1", "at_mm": [200.0, 80.0, 0.0], "force_N": [0.0, 0.0, 50.0]}
    again = {**first, "force_N": [0.0, 0.0, -20.0]}
    elsewhere = {**first, "at_mm": [100.0, 80.0, 0.0]}
    probe = {"action": "probe", "wall": "W1", "at_mm": [200.0, 0.0, 0.0]}
    setup, effects = pp.change_part_setup(empty(), [first, probe, again, elsewhere, probe])
    assert [(load["id"], load["at_mm"], load["force_N"][2]) for load in setup["loads"]] == [("L2", [200.0, 80.0, 0.0], -20.0),
                                                                                            ("L3", [100.0, 80.0, 0.0], 50.0)]
    assert effects[2] == {"made": ["L2"], "emptied": ["L1"], "changed": []}
    assert setup["probes"] == [{"id": "P1", "wall": "W1", "at_mm": [200.0, 0.0, 0.0]}] and effects[4]["made"] == []
    unloaded, effects = pp.change_part_setup(setup, [{"action": "unload", "on": [], "walls": ["W1"]}])
    assert unloaded["loads"] == [] and effects[0]["emptied"] == ["L2", "L3"]
    assert unloaded["probes"] == setup["probes"]


def test_a_change_on_a_setup_that_holds_one_says_it_replaces_it_in_plain_words_and_keeps_the_ids_in_its_change():
    ask = "lay up the upper skin with IM7/8552 [0/90]2s"
    held = page_setup("product-wing")
    out = checked(plan(step("layup", ask, walls=["W1"], material="im7-8552", layup="[0/90]2s")), ask, "product-wing", held)
    assert out.ok, out.reasons
    assert out.steps[0]["line"] == ("Lay up the upper skin (W1) with IM7 / 8552 [0/90]2s: 8 plies of 0.18288 mm (the library's ply) from side A, "
                                    "0 degrees along the span (y); it replaces the layup there before")
    assert out.steps[0]["change"]["effect"] == {"made": ["R3"], "emptied": [], "changed": ["R1"]}
    assert not re.search(r"\b[RSL]\d+\b", out.steps[0]["line"]), "no setup id in the line the engineer reads"


def test_a_layup_with_its_ply_thickness_in_inches_and_a_named_zero_degrees():
    ask = "Lay up IM7/8552 [0/90]2s with 0.005 in plies on all walls, 0 degrees along y"
    out = checked(plan(step("layup", ask, walls=["all"], material="im7-8552", layup="[0/90]2s", value="0.005", unit="in", zero_degrees="y")), ask)
    assert out.ok, out.reasons
    assert out.steps[0]["line"] == "Lay up W1 with IM7 / 8552 [0/90]2s: 8 plies of 0.005 in (0.127 mm) from side A, 0 degrees along y"
    assert out.steps[0]["change"]["thickness_mm"] == pytest.approx(0.127) and out.steps[0]["change"]["regions"][0]["zero_degrees"] == [0.0, 1.0, 0.0]


def test_a_library_material_asked_on_a_strength_basis_takes_the_librarys_dataset_on_it_and_the_words_are_read():
    """ADR-0171 amendment 25: "with B-basis allowables" picks the library's B-basis dataset, named in the line, set on every ply, and
    the words are no longer left unread; a material the library holds no such dataset for says whose values its plies take."""
    ask = "Lay up IM7/8552 [0/90]2s on all walls with B-basis allowables please"
    raw = plan(step("layup", ask, walls=["all"], material="im7-8552", layup="[0/90]2s"),
               unread=[{"quote": "with B-basis allowables", "reason": "not_offered"}])
    out = checked(raw, ask)
    assert out.ok, out.reasons
    change = out.steps[0]["change"]
    assert change["dataset"] == "ncamp-im7-8552-2019-rtd-bbasis-v2" and change["basis"] == "B-basis"
    assert "with IM7 / 8552 on its B-basis strengths (NCAMP 2019 · B-basis) [0/90]2s" in out.steps[0]["line"]
    assert out.unread == [], "the basis words were read by the layup step"
    new, _ = pp.change_part_setup(page_setup("skin-panel-surface"), [change])
    assert {ply.get("dataset") for ply in new["regions"][-1]["plies"]} == {"ncamp-im7-8552-2019-rtd-bbasis-v2"}
    plain = "Lay up IM7/8552 [0/90]2s on all walls"
    mean = checked(plan(step("layup", plain, walls=["all"], material="im7-8552", layup="[0/90]2s")), plain)
    assert mean.ok and "dataset" not in mean.steps[0]["change"], "no basis asked: the library's own dataset, as before"
    none = "Lay up T650/5320-1 [0/90]2s on all walls, B basis values"
    without = checked(plan(step("layup", none, walls=["all"], material="t650-5320-1", layup="[0/90]2s"),
                           unread=[{"quote": "B basis values", "reason": "not_offered"}]), none)
    assert without.ok, without.reasons
    assert "dataset" not in without.steps[0]["change"]
    assert without.steps[0]["line"].endswith("the library holds no B-basis strengths for it, so its values are the library's NCAMP 2017 · measured means")
    assert [u["quote"] for u in without.unread] == ["B basis values"], "words the library cannot take stay unread"
    assert pp.basis_asked("on an A-basis") == "A-basis" and pp.basis_asked("A-basis or B-basis") is None and pp.basis_asked("the basis of design") is None


def test_the_wings_ribs_take_their_own_length_unless_the_sentence_names_a_direction_the_check_then_holds_to_the_walls():
    ask = "Put IM7/8552 [45/-45/0/90]s on the skins with 0 degrees along the chord"
    raw = plan(step("layup", ask, walls=["W1", "W2"], material="im7-8552", layup="[45/-45/0/90]s", zero_degrees="axis-2"))
    out = checked(raw, ask, "product-wing")
    assert out.ok, out.reasons
    assert out.steps[0]["line"] == ("Lay up W1 and W2 with IM7 / 8552 [45/-45/0/90]s: 8 plies of 0.18288 mm (the library's ply) from side A, "
                                    "0 degrees along the chord (x)")
    every = "Put IM7/8552 [45/-45/0/90]s on every wall with 0 degrees along the chord"
    across = checked(with_args(plan(step("layup", every)), 1, walls=["all"], material="im7-8552", layup="[45/-45/0/90]s", zero_degrees="axis-2"),
                     every, "product-wing")
    assert not across.ok and across.reasons[0].startswith("step 1: W3 is flat and R1's zero_degrees stands on it"), "the chord stands on a spar"
    mine = "Put IM7/8552 [45/-45/0/90]s on every wall, 0 degrees along each wall's own length"
    own = checked(with_args(plan(step("layup", mine)), 1, walls=["all"], material="im7-8552", layup="[45/-45/0/90]s", zero_degrees="own"),
                  mine, "product-wing")
    assert own.ok, own.reasons
    assert [r["walls"] for r in own.steps[0]["change"]["regions"]] == [["W1", "W2", "W3", "W4"], ["W5", "W6", "W7", "W8", "W9"]]


# ----------------------------------------------------------------------------------------------------------- the layup design

DESIGN_ASK = "design the skins and spars to a strength ratio of at least 1.5 with at most 32 plies"
DESIGN_ARGS = {"walls": ["W1", "W2", "W3", "W4"], "target": "1.5", "most_plies": "32"}
DESIGN_BASIS = ("Checked by the maximum stress criterion at the first ply to fail, not the part's ultimate strength. Static and linear "
                "only: no buckling, large displacement or mesh study; a region made thinner is not checked for buckling")


def wing_held(raw: dict, sentence: str):
    """The plan on the example wing as the part page holds it set up (R1 the skins and spars, R2 the ribs, IM7/8552)."""
    return checked(raw, sentence, "product-wing", page_setup("product-wing"))


def test_a_design_of_the_wings_skins_and_spars_is_checked_then_designed_on_their_region_with_every_value_the_sentences():
    out = wing_held(plan(step("design", DESIGN_ASK, **DESIGN_ARGS), service="layup_design"), DESIGN_ASK)
    assert out.ok and out.question is None, out.reasons
    check, design = out.steps
    assert (check["role"], check["tool"], check["line"]) == ("Solver", "check", "Check the setup before the design")
    assert (design["n"], design["role"], design["tool"], design["regions"], design["change"], design["quote"]) == (
        2, "Solver", "design", ["W1", "W2", "W3", "W4"], None, DESIGN_ASK)
    assert design["line"] == (
        "Design the layup of W1 to W4 to a lowest strength ratio of 1.5: IM7 / 8552, the layup's material now, plies of 0.18288 mm (the "
        "library's ply) at 0, ±45 and 90 (all four, as the sentence names no angle), at most 32 plies, symmetric and balanced; solved "
        "again until it settles, and the last solve checks it. " + DESIGN_BASIS)
    assert design["design"] == {"target_strength_ratio": 1.5, "material": "im7-8552", "dataset": None, "ply_thickness_mm": 0.18288,
                                "most_plies": 32, "angles_degrees": None, "regions": ["R1"]}
    assert "design" not in check, "only the design's step holds the key"


def test_a_design_of_no_wall_named_designs_every_region_said_so_the_angles_named_and_an_answer_read_after_it():
    ask = ("design the layup to a strength ratio of 2 with no more than 24 plies using only 0 and 45 degree plies, then tell me which "
           "region got thicker")
    raw = plan(step("design", "design the layup to a strength ratio of 2 with no more than 24 plies using only 0 and 45 degree plies",
                    target="2", most_plies="24", angles=["0", "45"]),
               step("answer", "tell me which region got thicker", question="Which region got thicker?"), service="layup_design")
    out = wing_held(raw, ask)
    assert out.ok and out.question is None, out.reasons
    assert [(s["role"], s["tool"]) for s in out.steps] == [("Solver", "check"), ("Solver", "design"), ("Report", "answer")]
    assert out.steps[1]["line"].startswith(
        "Design the layup of every wall (W1 to W9; the sentence names none) to a lowest strength ratio of 2, one stack for W1 to W4 and one "
        "for W5 to W9: IM7 / 8552, the layup's material now, plies of 0.18288 mm (the library's ply) at 0 and ±45, at most 24 plies,")
    assert out.steps[1]["regions"] == [f"W{n}" for n in range(1, 10)]
    assert out.steps[1]["design"]["regions"] is None and out.steps[1]["design"]["angles_degrees"] == [0.0, 45.0, -45.0]
    every = wing_held(plan(step("design", "design every wall for a lowest strength ratio 2 and at most 24 plies", walls=["all"], target="2",
                                most_plies="24")), "design every wall for a lowest strength ratio 2 and at most 24 plies")
    assert every.steps[1]["design"]["regions"] == ["R1", "R2"], "every wall named is every region, by id"


def test_a_material_and_a_ply_the_sentence_writes_are_the_designs_and_a_ply_in_inches_is_converted_by_the_table():
    ask = DESIGN_ASK + " in T650/5320-1 with 0.005 in plies"
    out = wing_held(plan(step("design", ask, **DESIGN_ARGS, material="t650-5320-1", value="0.005", unit="in")), ask)
    assert out.ok and out.question is None, out.reasons
    assert out.steps[1]["line"].startswith("Design the layup of W1 to W4 to a lowest strength ratio of 1.5: T650 / 5320-1, plies of "
                                           "0.005 in (0.127 mm) at 0, ±45 and 90")
    assert (out.steps[1]["design"]["material"], out.steps[1]["design"]["ply_thickness_mm"]) == ("t650-5320-1", 0.127)
    held = page_setup("product-wing")
    for region in held["regions"]:
        region["plies"] = [{**p, "material": "as4-8552"} for p in region["plies"]]
    asked = checked(plan(step("design", DESIGN_ASK, **DESIGN_ARGS)), DESIGN_ASK, "product-wing", held)
    assert asked.question == ("The sentence gives no ply thickness, and the library states none for AS4 / 8552: what ply thickness should "
                              "the design use?") and [s["tool"] for s in asked.steps] == []


@pytest.mark.parametrize(("words", "named"), [("a safety factor of 1.5", "safety factor"), ("a factor of safety of 1.5", "safety factor"),
                                               ("FoS 1.5", "safety factor"), ("SF 1.5", "safety factor"),
                                               ("a margin of safety of 0.5", "margin of safety"),
                                               ("a reserve factor of 1.5", "reserve factor"), ("an RF of 1.5", "reserve factor")])
def test_a_safety_factor_a_margin_or_a_reserve_factor_is_never_taken_as_a_strength_ratio_and_is_asked_back(words, named):
    ask = f"design the skins and spars for {words} with at most 32 plies"
    number = "0.5" if "0.5" in words else "1.5"
    out = wing_held(plan(step("design", ask, **{**DESIGN_ARGS, "target": number}), service="layup_design"), ask)
    assert out.ok and out.steps == [] and not out.final
    assert out.question == (f"A design reaches a lowest strength ratio, the factor on the stated loads at which the first ply fails, and a "
                            f"{named} is not the same number: what lowest strength ratio should every designed region reach, with at most "
                            "32 plies as the sentence writes?"), "the ply limit read stays in the question (Assistant check 47278753792)"


def test_a_design_with_no_target_no_most_plies_or_two_targets_is_asked_back_once_in_the_servers_words():
    cases = [
        ("make it as light as possible", {}, "A design reaches a lowest strength ratio, the factor on the stated loads at which the first ply "
         "fails: what lowest strength ratio should every designed region reach, and at most how many plies may a region have?"),
        ("design every wall for a lowest strength ratio 2", {"target": "2"},
         "The most plies is the thickest stack the design may choose, and it sets the mesh: at most how many plies may a region have?"),
        ("design the layup with at most 32 plies", {"most_plies": "32"}, "A design reaches a lowest strength ratio, the factor on the "
         "stated loads at which the first ply fails: what lowest strength ratio should every designed region reach, with at most 32 plies "
         "as the sentence writes?"),
        ("design the layup with at most 24 plies, only 0 and 45 degree plies", {"most_plies": "24", "angles": ["0", "45"]}, "A design "
         "reaches a lowest strength ratio, the factor on the stated loads at which the first ply fails: what lowest strength ratio should "
         "every designed region reach, with 0 and ±45 plies, at most 24 of them as the sentence writes?"),
        ("design the layup to a strength ratio of 1.5 or a strength ratio of 2 with at most 32 plies", {"target": "2", "most_plies": "32"},
         "The sentence gives more than one strength ratio, and a design reaches one on every region it designs: is it 1.5 or 2?"),
        ("design the layup to a strength ratio of 2 with at most 6 plies", {"target": "2", "most_plies": "6"},
         "A symmetric, balanced stack at 0, ±45 and 90 (all four, as the sentence names no angle) has at least 8 plies, one of each angle "
         "on each side of its middle, and the sentence allows at most 6: should a region have more plies, or fewer angles?"),
        ("design the layup to a strength ratio of 2 with at most 2 plies of 0 and 90", {"target": "2", "most_plies": "2", "angles": ["0", "90"]},
         "A symmetric, balanced stack at 0 and 90 has at least 4 plies, one of each angle on each side of its middle, and the sentence "
         "allows at most 2: should a region have more plies, or fewer angles?"),
        ("design the layup to a strength ratio of 2 with 40 plies", {"target": "2", "most_plies": "40"},
         "The most plies is the thickest stack the design may choose, and it sets the mesh: at most how many plies may a region have?"),
    ]
    for ask, given, question in cases:
        out = wing_held(plan(step("design", ask, walls=["all"], **given), service="layup_design"), ask)
        assert (out.ok, out.steps, out.question) == (True, [], question), ask


def test_a_wall_sharing_its_region_with_one_not_named_is_asked_back_naming_both_and_two_materials_ask_which():
    ask = "design the skins to a strength ratio of at least 1.5 with at most 32 plies"
    out = wing_held(plan(step("design", ask, walls=["W1", "W2"], target="1.5", most_plies="32")), ask)
    assert out.question == ("W1 and W2 share a layup region with W3 and W4, which the sentence does not name, and a design gives each "
                            "region one layup: should W1 to W4 be designed together?") and out.steps == []
    ask = "Lay up the ribs with T650/5320-1 [0/90]2s and design every wall to a strength ratio of 2 with at most 24 plies"
    raw = plan(step("layup", "Lay up the ribs with T650/5320-1 [0/90]2s", walls=["W5", "W6", "W7", "W8", "W9"], material="t650-5320-1",
                    layup="[0/90]2s"),
               step("design", "design every wall to a strength ratio of 2 with at most 24 plies", walls=["all"], target="2", most_plies="24"))
    out = wing_held(raw, ask)
    assert out.question == "The walls to design hold IM7 / 8552 and T650 / 5320-1 now: which material of the library should the design use?"
    assert [s["tool"] for s in out.steps] == ["layup"], "the setup's steps read stay beside the question"


def test_a_design_on_a_setup_not_ready_is_asked_back_and_one_set_up_in_the_same_sentence_is_designed():
    ask = "design it to a strength ratio of 12 with at most 16 plies"
    design = step("design", ask, target="12", most_plies="16")
    out = checked(plan(design), ask)
    assert out.question.startswith("The setup is not ready to design its layup: W1 is in no region, so it has no layup yet") and out.steps == []
    assert out.question.endswith("What should be added before the design?")
    whole = f"{PANEL_ASK.removesuffix(' and solve')} and {ask}"
    out = checked(plan(*PANEL_PLAN["steps"][:3], design), whole)
    assert out.ok and out.question is None, out.reasons
    assert [s["tool"] for s in out.steps] == ["layup", "hold", "force", "check", "design"]
    assert out.steps[-1]["line"].startswith("Design the layup of the part's one wall (W1) to a lowest strength ratio of 12: IM7 / 8552, the "
                                            "layup's material now")
    assert out.steps[-1]["design"] == {"target_strength_ratio": 12.0, "material": "im7-8552", "dataset": None, "ply_thickness_mm": 0.18288,
                                       "most_plies": 16, "angles_degrees": None, "regions": None}


def test_the_sentences_strength_ratios_and_ply_limits_are_read_only_where_the_words_tie_them():
    assert pp.stated_ratios("a strength ratio of at least 1.5.") == [Decimal("1.5")]
    assert pp.stated_ratios("lowest strength ratio 2, 40 plies") == [Decimal("2")]
    assert pp.stated_ratios("2 strength ratio") == [Decimal("2")]
    assert pp.stated_ratios("a safety factor of 1.5") == [] and pp.stated_ratios("a strength ratio") == []
    assert pp.stated_ratios("the strength ratio over 300 mm of span") == [], "a number with a unit is no ratio"
    assert pp.stated_most_plies("at most 32 plies") == [32] and pp.stated_most_plies("no more than 24 plies") == [24]
    assert pp.stated_most_plies("up to 16 plies") == [16] and pp.stated_most_plies("a maximum of 20 plies") == [20]
    assert pp.stated_most_plies("40 plies") == [] and pp.stated_most_plies("at least 8 plies") == []
    assert [pp.safety_words(w) for w in ("SF 1.5", "a margin of safety of 0.2", "RF 2", "a ratio of 2")] == [
        "safety factor", "margin of safety", "reserve factor", None]


# ----------------------------------------------------------------------------------------------------------- the repair (ADR-0176)

REPAIR_ASK = ("repair a 25 mm hole in the lower skin at x = 200 mm, y = 250 mm, z = -10 mm with a flush repair of 4 steps 12.5 mm long, "
              "bonded with an adhesive of shear modulus 1000 MPa, 0.1 mm thick, with a shear strength of 30 MPa")
WING_REPAIR_ASK = ("Put IM7/8552 [45/-45/0/90]s on every wall, clamp the root at y = 0, put 0.5 kPa on the lower skin pushing on its "
                   "outer side, and " + REPAIR_ASK)
REPAIR_VALUES = [{"what": "damage", "text": "25 mm"}, {"what": "at", "text": "x = 200 mm, y = 250 mm, z = -10 mm"},
                 {"what": "steps", "text": "4"}, {"what": "step_length", "text": "12.5 mm"}, {"what": "shear_modulus", "text": "1000 MPa"},
                 {"what": "adhesive_thickness", "text": "0.1 mm"}, {"what": "shear_strength", "text": "30 MPa"}]
ADHESIVE_WORDS = "bonded with an adhesive of shear modulus 1000 MPa, 0.1 mm thick, with a shear strength of 30 MPa"
REPAIR_BASIS = ("Worked by hand, elastic, at the wall's largest in-plane load at the repair from a static, linear solve of the part as "
                "set up. Not the repair's strength: the adhesive yields before it fails.")
VERDICT = "It cannot say whether the repair is strong enough: the check gives the adhesive's elastic limit load beside the wall's load at the repair, not a strength or a margin."
REPAIRED = {"wall": "W2", "at": {"point_mm": [200.0, 250.0, -10.0]}, "damage_diameter_mm": 25.0, "kind": "flush", "cut_from": "side_a",
            "steps": 4, "step_length_mm": 12.5, "plies_per_step": 1, "cover": None, "patch": None,
            "adhesive": {"shear_modulus_MPa": 1000.0, "thickness_mm": 0.1, "shear_strength_MPa": 30.0}}
NEVER_SAID = re.compile(r"\bcarr|strong enough|safety factor|reserve factor|\bpass|\bfails?\b(?<!before it fails)|(?<!elastic )limit load")


def repaired(sentence: str, quote: str | None = None, values=(), **args):
    """A repair step on the example wing as the part page holds it set up (R1 the skins and spars, R2 the ribs, IM7/8552)."""
    return wing_held(plan(step("repair", quote or sentence, **{"walls": ["W2"], "quantities": list(values), **args}), service="repair"),
                     sentence)


def said_of_the_repair(line: str) -> str:
    """A line with the server's two fixed sentences taken out, which may say what a repair is not."""
    return line.replace(VERDICT, "").replace(REPAIR_BASIS, "")


def test_the_wing_set_up_and_repaired_in_one_sentence_is_its_changes_the_check_and_the_repair_every_value_the_sentences():
    raw = plan(*WING_PLAN["steps"][:3], step("repair", REPAIR_ASK, walls=["W2"], quantities=REPAIR_VALUES), service="repair")
    out = checked(raw, WING_REPAIR_ASK, "product-wing")
    assert out.ok and out.question is None, out.reasons
    assert [(s["n"], s["role"], s["tool"]) for s in out.steps] == [(1, "Setup", "layup"), (2, "Setup", "hold"), (3, "Setup", "pressure"),
                                                                   (4, "Solver", "check"), (5, "Solver", "repair")]
    check, repair = out.steps[3:]
    assert check["line"] == "Check the setup before the repair" and "repair" not in check
    assert (repair["regions"], repair["change"], repair["quote"]) == (["W2"], None, REPAIR_ASK)
    assert repair["line"] == (
        "Repair the lower skin (W2): a 25 mm hole at x = 200 mm, y = 250 mm, z = -10 mm, a flush repair in 4 steps of 12.5 mm. Filled with "
        "the wall's own IM7 / 8552 plies; " + ADHESIVE_WORDS + ". The software's choices, as the sentence gives neither: cut from side A "
        "(the outer side) and 1 ply a step. " + REPAIR_BASIS), "short first, then the details, then what the software chose"
    assert repair["repair"] == REPAIRED
    assert [s for s in out.steps if "repair" in s] == [repair], "only the repair's step holds the key"
    assert not NEVER_SAID.search(said_of_the_repair(repair["line"]).lower())


def test_the_servers_reading_fills_a_value_the_step_leaves_out_and_the_pressures_outer_side_is_not_the_repairs():
    raw = plan(*WING_PLAN["steps"][:3], step("repair", "repair a 25 mm hole in the lower skin", walls=["W2"]), service="repair")
    out = checked(raw, WING_REPAIR_ASK, "product-wing")
    assert out.ok and out.steps[-1]["repair"] == REPAIRED, "the step's words are the repair's own; the rest of the sentence is read too"
    assert out.steps[-1]["repair"]["cut_from"] == "side_a" and "as the sentence gives neither: cut from side A" in out.steps[-1]["line"]
    assert pp.repair_text(WING_REPAIR_ASK, REPAIR_ASK, [s["quote"] for s in WING_PLAN["steps"][:3]]).startswith(", , , and repair a 25 mm")


@pytest.mark.parametrize(("words", "side", "said"), [
    ("from the inside", "side_b", "side B (the inner side)"),
    ("from the inner side", "side_b", "side B (the inner side)"),
    ("from the outside", "side_a", "side A (the outer side)"),
    ("from side B", "side_b", "side B (the inner side)"),
    ("from side A", "side_a", "side A (the outer side)"),
])
def test_the_side_is_the_sentences_by_its_letter_or_by_the_outer_or_inner_side_the_map_says_side_a_is(words, side, said):
    sentence = REPAIR_ASK.replace("with a flush repair", f"{words} with a flush repair")
    out = repaired(sentence, side=side)
    assert out.ok and out.question is None, out.reasons
    assert out.steps[1]["repair"]["cut_from"] == side
    assert f"a flush repair in 4 steps of 12.5 mm. Cut from {said}, filled with the wall's own" in out.steps[1]["line"]
    assert "The software's choice, as the sentence gives none: 1 ply a step." in out.steps[1]["line"], "stated: no word that it is the software's"
    refused = repaired(sentence, side="side_a" if side == "side_b" else "side_b")
    assert refused.reasons == [f"step 1: the sentence makes the repair from {said.split(' (')[0]}, and the step gives "
                               f"{'side A' if side == 'side_b' else 'side B'}"]


def test_a_side_the_wall_has_no_face_for_or_both_sides_are_asked_back_by_the_faces_the_wall_has():
    spar = ("repair a 25 mm hole in the front spar at x = 112.5 mm, y = 250 mm, z = 5 mm from the outer side with 4 steps 12.5 mm long, "
            + ADHESIVE_WORDS)
    out = wing_held(plan(step("repair", spar, walls=["W3"]), service="repair"), spar)
    assert out.ok and out.question == "Which side is the repair made from: side A (facing +x) or side B (facing -x)?" and out.steps == []
    both = REPAIR_ASK.replace("with a flush repair", "from side A and side B with a flush repair")
    assert repaired(both).question == "Which side is the repair made from: side A (the outer side) or side B (the inner side)?"
    for words in ("from the top", "from the underside", "on its bottom face"):
        other = REPAIR_ASK.replace("with a flush repair", f"{words} with a flush repair")
        assert repaired(other).question == "Which side is the repair made from: side A (the outer side) or side B (the inner side)?", words
    assert repaired(REPAIR_ASK, side="side_b").reasons == [
        "step 1: the sentence does not say which side the repair is made from: the side is null, and side A is said so"]


def test_the_wall_is_the_one_the_sentence_names_and_none_named_is_asked_back():
    assert repaired(REPAIR_ASK, walls=["W1"]).reasons == [
        "step 1: the sentence does not name W1: a repair is on the wall the sentence names, by its id or its name"]
    assert repaired(REPAIR_ASK, walls=None).reasons == ["step 1: the sentence names the lower skin, and the repair step names no wall"]
    assert repaired(REPAIR_ASK, walls=["W1", "W2"]).reasons == ["step 1: a repair is worked on one wall: the step names more than one"]
    by_id = REPAIR_ASK.replace("the lower skin", "W2")
    assert repaired(by_id).ok and repaired(by_id).steps[1]["line"].startswith("Repair W2: a 25 mm hole at x = 200 mm"), "no name: its id"
    nowhere = REPAIR_ASK.replace(" in the lower skin", "")
    asked = repaired(nowhere, walls=None)
    assert asked.question == ("A repair is worked only from values the sentence writes, and it does not give the wall the damage is in: "
                              "what is it?")
    panel = "repair a 10 mm hole at x = 100 mm, y = 40 mm, z = 0 mm with 2 steps 10 mm long, " + ADHESIVE_WORDS
    alone = checked(plan(step("repair", panel), service="repair"), panel, "skin-panel-surface", page_setup("skin-panel-surface"))
    assert alone.ok and alone.steps[1]["repair"]["wall"] == "W1", "a part of one wall: that wall"


def test_a_name_that_fits_more_than_one_wall_is_asked_back_naming_the_walls_it_fits():
    shared = copy.deepcopy(part_map("product-wing"))
    for wall in shared["walls"]:
        if wall["id"] in ("W1", "W2"):
            wall["name"] = "Wing skin"
    wing = pp.read_offer(shared, page_setup("product-wing"))
    sentence = REPAIR_ASK.replace("the lower skin", "the wing skin")
    out = pp.check_part_plan(plan(step("repair", sentence, walls=["W2"])), sentence, wing, checker)
    assert out.question == "A repair is worked on one wall, and the sentence's words fit W1 and W2: which one is the damage in?"


def test_everything_the_sentence_leaves_out_is_asked_back_once_in_the_servers_words_keeping_the_steps_read():
    raw = plan(*WING_PLAN["steps"][:3], step("repair", "repair a 25 mm hole in the lower skin at x = 200 mm, y = 250 mm, z = -10 mm",
                                             walls=["W2"]), service="repair")
    sentence = WING_REPAIR_ASK.split(" with a flush repair")[0]
    out = checked(raw, sentence, "product-wing")
    assert out.ok and [s["tool"] for s in out.steps] == ["layup", "hold", "pressure"], "the steps read stay beside the question"
    assert out.question == ("A repair is worked only from values the sentence writes, and it does not give how many steps it has, each "
                            "step's length with its unit and the adhesive's shear modulus, thickness and shear strength: what are they?")
    glue = repaired(REPAIR_ASK.split(", bonded")[0])
    assert glue.question == ("A repair is worked only from values the sentence writes, and it does not give the adhesive's shear modulus, "
                             "thickness and shear strength: what are they?") and glue.steps == []
    dent = "can it repair a dent in the upper skin"
    asked = wing_held(plan(step("repair", dent, walls=["W1"]), service="repair"), dent)
    assert asked.question == (
        "Yes, a repair can be worked on the upper skin (W1): the damage is cut out as a hole and repaired in steps. "
        "A repair is worked only from values the sentence writes, and it does not give the damage's diameter with its unit, where the "
        "damage is (a point x, y and z with its unit, or the wall's weakest place), how many steps it has, each step's length with its "
        "unit and the adhesive's shear modulus, thickness and shear strength: what are they?")
    one = repaired(REPAIR_ASK.replace(", 0.1 mm thick", ""))
    assert one.question == "A repair is worked only from values the sentence writes, and it does not give the adhesive's thickness: what is it?"


def test_the_verdict_asked_again_in_other_words_leaves_no_answer_step_and_a_can_question_opens_with_the_yes():
    """The real-model check of PR 349: "is the repair strong enough, and what is its margin?" came back as two answer steps asking how
    the wall's load stands to the adhesive's elastic limit load, which the repair's own line gives side by side; and "can it repair a
    dent" was asked back with no plain yes first."""
    asked = REPAIR_ASK + "; is the repair strong enough, and what is its margin?"
    reworded = ["How does the skin's largest in-plane load at the repair compare with the adhesive's elastic limit load?",
                "How far is the skin's load at the repair below the adhesive's elastic limit load?", "Does the adhesive yield?",
                "Is the adhesive still elastic there?"]
    raw = plan(step("repair", REPAIR_ASK, walls=["W2"]),
               *(step("answer", "is the repair strong enough, and what is its margin?", question=q) for q in reworded), service="repair")
    out = wing_held(raw, asked)
    assert out.ok and [s["tool"] for s in out.steps] == ["check", "repair"], out.reasons
    assert VERDICT in out.steps[1]["line"]
    kept = wing_held(plan(step("repair", REPAIR_ASK, walls=["W2"]), step("answer", "which way the load at the repair points",
                                                                         question="Which way does the load at the repair point?")),
                     REPAIR_ASK + " and tell me which way the load at the repair points")
    assert [s["tool"] for s in kept.steps] == ["check", "repair", "answer"], "an answer that asks no verdict is kept"
    for words in ("could you repair a 25 mm hole in the lower skin?", "is it possible to repair the lower skin?"):
        assert repaired(words).question.startswith("Yes, a repair can be worked on the lower skin (W2): "), words
    assert not repaired(REPAIR_ASK.split(", bonded")[0]).question.startswith("Yes"), "only a sentence that asks whether it can"


def test_a_number_no_word_ties_to_what_it_is_is_not_taken_and_is_asked_back():
    untied = REPAIR_ASK.replace("0.1 mm thick", "0.1 mm")
    assert repaired(untied).question.endswith("does not give the adhesive's thickness: what is it?")
    assert repaired(untied, values=[{"what": "adhesive_thickness", "text": "0.1 mm"}]).question.endswith(
        "does not give the adhesive's thickness: what is it?"), "a copy the words do not tie is not taken either"
    unitless = REPAIR_ASK.replace("x = 200 mm, y = 250 mm, z = -10 mm", "x = 200, y = 250, z = -10")
    assert repaired(unitless).question == ("A repair is worked only from values the sentence writes, and it does not give where the damage "
                                           "is (a point x, y and z with its unit, or the wall's weakest place): what is it?")
    steps_no_length = REPAIR_ASK.replace("4 steps 12.5 mm long", "4 steps")
    assert repaired(steps_no_length).question.endswith("does not give each step's length with its unit: what is it?"), (
        "the point's -10 mm is no step's length, near as it is")


def test_the_steps_copy_of_a_value_must_be_the_sentences_and_a_value_given_twice_is_refused():
    assert repaired(REPAIR_ASK, values=[{"what": "shear_strength", "text": "1000 MPa"}]).reasons == [
        "step 1: the sentence gives the adhesive's shear strength as 30 MPa, not 1000 MPa"]
    assert repaired(REPAIR_ASK, values=[{"what": "damage", "text": "26 mm"}]).reasons == [
        "step 1: its copy of the damage's diameter is not words of the sentence: a value is copied as the sentence writes it"]
    assert repaired(REPAIR_ASK, values=[{"what": "steps", "text": "12.5"}]).reasons == ["step 1: the sentence gives the steps as 4, not 12.5"]
    assert repaired(REPAIR_ASK, values=[{"what": "at", "text": "z = -10 mm"}]).reasons == [
        "step 1: its copy of where the damage is is not the place the sentence writes, x = 200 mm, y = 250 mm, z = -10 mm"]
    assert repaired(REPAIR_ASK, values=[{"what": "damage", "text": "25 mm"}, {"what": "damage", "text": "25 mm"}]).reasons == [
        "step 1: it gives the damage's diameter twice"]
    assert repaired(REPAIR_ASK, values=[{"what": "strength_ratio", "text": "30 MPa"}]).reasons == [
        "step 1: strength_ratio is not a value a repair takes; they are " + ", ".join(pp.REPAIR_QUANTITIES)]
    twice = REPAIR_ASK.replace("a 25 mm hole", "a 25 mm hole and a 30 mm hole")
    assert repaired(twice).reasons == ["step 1: the sentence gives the damage's diameter more than once: 25 mm and 30 mm"]


def test_a_verdict_is_answered_in_the_servers_words_never_read_as_a_number_and_no_step_asks_it():
    asked = REPAIR_ASK + ", and is the repair strong enough? what is its margin?"
    raw = plan(step("repair", REPAIR_ASK, walls=["W2"]), step("answer", "is the repair strong enough?", question="Is the repair strong enough?"),
               step("answer", "what is its margin?", question="What is its margin?"), service="repair")
    out = wing_held(raw, asked)
    assert out.ok and [s["tool"] for s in out.steps] == ["check", "repair"], "no answer step asks for a verdict"
    assert out.steps[1]["line"].endswith(f"{ADHESIVE_WORDS}. The software's choices, as the sentence gives neither: cut from side A (the "
                                         f"outer side) and 1 ply a step. {VERDICT} {REPAIR_BASIS}")
    assert out.steps[1]["repair"] == REPAIRED, "no number is read from the verdict's words"
    kept = wing_held(plan(step("repair", REPAIR_ASK, walls=["W2"]), step("answer", "where is the load at the repair largest",
                                                                         question="Where is the load at the repair largest?")),
                     REPAIR_ASK + " and tell me where is the load at the repair largest")
    assert [s["tool"] for s in kept.steps] == ["check", "repair", "answer"] and VERDICT not in kept.steps[1]["line"]
    for words in ("what is its safety factor", "the reserve factor", "will it hold", "is it safe"):
        missing = wing_held(plan(step("repair", REPAIR_ASK.split(", bonded")[0], walls=["W2"])),
                            REPAIR_ASK.split(", bonded")[0] + f"; {words}?")
        assert missing.question.startswith(VERDICT + " A repair is worked only from values the sentence writes"), words


def test_the_weakest_place_is_the_walls_lowest_strength_ratio_in_the_solve():
    weakest = ("repair a 25 mm hole at the lower skin's weakest place with a flush repair of 4 steps 12.5 mm long, " + ADHESIVE_WORDS)
    out = repaired(weakest, values=[{"what": "at", "text": "the lower skin's weakest place"}])
    assert out.ok and out.steps[1]["repair"]["at"] == {"lowest_strength_ratio": True}
    assert out.steps[1]["line"].startswith("Repair the lower skin (W2): a 25 mm hole at its weakest place, where its strength ratio is lowest "
                                           "in the solve, a flush repair in 4 steps of 12.5 mm.")
    lowest = weakest.replace("at the lower skin's weakest place", "in the lower skin where its strength ratio is lowest")
    assert repaired(lowest).steps[1]["repair"]["at"] == {"lowest_strength_ratio": True}
    both = REPAIR_ASK.replace("z = -10 mm", "z = -10 mm, its weakest place,")
    assert repaired(both).question.endswith("does not give where the damage is (a point x, y and z with its unit, or the wall's weakest "
                                            "place): what is it?")


def test_a_point_in_inches_and_an_adhesive_in_ksi_are_converted_by_the_fixed_tables_and_said_as_written():
    sentence = ("repair a 1 in hole in the lower skin at (8, 10, -0.4) in with 4 steps 0.5 in long, bonded with an adhesive of shear "
                "modulus 145 ksi, 0.004 in thick, with a shear strength of 4.35 ksi")
    out = repaired(sentence)
    assert out.ok, out.reasons
    repair = out.steps[1]["repair"]
    assert repair["at"] == {"point_mm": [203.2, 254.0, -10.16]} and repair["damage_diameter_mm"] == 25.4
    assert repair["step_length_mm"] == 12.7 and repair["adhesive"]["thickness_mm"] == pytest.approx(0.1016, rel=1e-12)
    assert repair["adhesive"]["shear_modulus_MPa"] == pytest.approx(999.7398, rel=1e-6)
    assert repair["adhesive"]["shear_strength_MPa"] == pytest.approx(29.99219, rel=1e-6)
    assert out.steps[1]["line"].startswith("Repair the lower skin (W2): a 1 in (25.4 mm) hole at x = 8 in, y = 10 in, z = -0.4 in (203.2, "
                                           "254, -10.16 mm), a flush repair in 4 steps of 0.5 in (12.7 mm).")
    assert "4 steps of 0.5 in (12.7 mm)" in out.steps[1]["line"] and "shear modulus 145 ksi (999.74 MPa)" in out.steps[1]["line"]


@pytest.mark.parametrize(("words", "kind", "stated"), [
    ("with a flush repair of", "flush", True), ("with a scarf repair of", "flush", True), ("with a stepped repair of", "flush", True),
    ("with", "flush", False),
])
def test_the_kind_is_the_sentences_and_flush_said_so_when_it_names_none(words, kind, stated):
    out = repaired(REPAIR_ASK.replace("with a flush repair of", words))
    assert out.ok and out.steps[1]["repair"]["kind"] == kind
    assert ("as the sentence gives none of them: flush, cut from side A (the outer side) and 1 ply a step." in out.steps[1]["line"]) is not stated
    assert ("as the sentence gives neither: cut from side A (the outer side) and 1 ply a step." in out.steps[1]["line"]) is stated


def test_an_external_patch_takes_its_layup_its_overlap_and_its_shape_as_written_else_asks_for_them():
    sentence = ("repair a 25 mm hole in the lower skin at x = 200 mm, y = 250 mm, z = -10 mm with an external patch [0/45/-45/90] "
                "overlapping 20 mm past the hole, round, with 4 steps 12.5 mm long, " + ADHESIVE_WORDS)
    out = repaired(sentence, values=[{"what": "patch_layup", "text": "[0/45/-45/90]"}, {"what": "patch_overlap", "text": "20 mm"}])
    assert out.ok, out.reasons
    assert out.steps[1]["repair"]["kind"] == "external" and out.steps[1]["repair"]["cover"] is None
    assert out.steps[1]["repair"]["patch"] == {"angles_degrees": [0.0, 45.0, -45.0, 90.0], "overlap_mm": 20.0, "shape": "round"}
    assert out.steps[1]["repair"]["damage_diameter_mm"] == 25.0, "the hole the overlap is past is not the damage's diameter again"
    assert ", an external patch in 4 steps of 12.5 mm. The patch of the wall's own IM7 / 8552 plies, [0/45/-45/90] from the wall up, round, " \
           "overlapping 20 mm past the hole; bonded with" in out.steps[1]["line"]
    assert "The software's choices, as the sentence gives neither: on side A (the outer side) and 1 ply a step." in out.steps[1]["line"]
    doubler = sentence.replace("an external patch", "a doubler").replace(", round,", ", as a strip,")
    assert repaired(doubler).steps[1]["repair"]["patch"]["shape"] == "strip"
    bare = sentence.replace(" [0/45/-45/90] overlapping 20 mm past the hole, round,", "")
    assert repaired(bare).question == ("A repair is worked only from values the sentence writes, and it does not give the patch's layup, "
                                       "overlap past the hole and shape (round, or a strip across the wall): what are they?")
    both = REPAIR_ASK.replace("a flush repair", "a flush repair or an external patch")
    assert repaired(both).question.endswith("does not give whether it is a flush repair or an external patch: what is it?")
    assert repaired(REPAIR_ASK, values=[{"what": "patch_layup", "text": "[45/-45/0/90]s"}]).reasons[0].startswith(
        "step 1: its copy of the patch's layup is not words of the sentence")


def test_an_external_patchs_layup_keeps_its_repeat_and_symmetry():
    # the layup is read by setup_tools' notation, not by the ask-back's bracket with a number in it, which would drop "2s"
    sentence = ("repair a 25 mm hole in the lower skin at x = 200 mm, y = 250 mm, z = -10 mm with an external patch [0/45/-45/90]2s "
                "overlapping 20 mm past the hole, round, with 4 steps 12.5 mm long, " + ADHESIVE_WORDS)
    out = repaired(sentence, values=[{"what": "patch_layup", "text": "[0/45/-45/90]2s"}, {"what": "patch_overlap", "text": "20 mm"}])
    assert out.ok, out.reasons
    assert len(out.steps[1]["repair"]["patch"]["angles_degrees"]) == 16


def test_a_flush_repairs_cover_plies_are_taken_only_as_written():
    sentence = REPAIR_ASK.replace("12.5 mm long,", "12.5 mm long with cover plies [45] overlapping 12.5 mm past the widest cut,")
    out = repaired(sentence)
    assert out.ok, out.reasons
    assert out.steps[1]["repair"]["cover"] == {"angles_degrees": [45.0], "overlap_mm": 12.5}
    assert "Filled with the wall's own IM7 / 8552 plies, with cover plies [45] of the wall's own IM7 / 8552 overlapping 12.5 mm" in (
        out.steps[1]["line"])
    bare = REPAIR_ASK.replace("12.5 mm long,", "12.5 mm long with cover plies,")
    assert repaired(bare).question.endswith("does not give the cover plies' layup and overlap past the widest cut: what are they?")


def test_plies_a_step_are_the_sentences_and_a_flush_cut_past_the_walls_plies_is_asked_back():
    two = repaired(REPAIR_ASK.replace("12.5 mm long", "12.5 mm long, two plies a step"))
    assert two.ok and two.steps[1]["repair"]["plies_per_step"] == 2 and "2 plies a step;" not in two.steps[1]["line"]
    assert "4 steps of 12.5 mm. 2 plies a step, filled with the wall's own" in two.steps[1]["line"], "stated: no word that it is the software's"
    assert "The software's choice, as the sentence gives none: cut from side A (the outer side)." in two.steps[1]["line"]
    deep = repaired(REPAIR_ASK.replace("4 steps 12.5 mm long", "6 steps 12.5 mm long, 2 plies per step"))
    assert deep.question == "A flush repair of 6 steps of 2 plies cuts 12 plies, and W2 has 8: how many steps should it have?"


def test_a_wall_of_two_ply_materials_is_refused_in_the_servers_words_and_settled():
    setup = page_setup("product-wing")
    setup["regions"][0]["plies"][0]["material"] = "t650-5320-1"
    out = checked(plan(step("repair", REPAIR_ASK, walls=["W2"]), service="repair"), REPAIR_ASK, "product-wing", setup)
    assert out.final and out.steps == [] and out.said == out.reasons[0]
    assert out.said == ("The lower skin (W2) is laid up with plies of T650 / 5320-1 and IM7 / 8552, and a repair is cut from a wall of one "
                        "ply material and one ply thickness and filled with its plies.")


def test_a_repair_on_a_setup_not_ready_is_asked_back_and_one_set_up_in_the_same_sentence_is_repaired():
    out = checked(plan(step("repair", REPAIR_ASK, walls=["W2"]), service="repair"), REPAIR_ASK, "product-wing")
    assert out.question.startswith("The setup is not ready to work the repair: W1 is in no region, so it has no layup yet")
    assert out.question.endswith("What should be added before the repair?") and out.steps == []


def test_the_repairs_values_are_read_only_where_the_words_tie_them():
    tied = pp.tied_measures(pp._plain(REPAIR_ASK), pp.read_point(pp._plain(REPAIR_ASK)).span)
    assert tied["damage"] == [(Decimal("25"), "mm")] and tied["step_length"] == [(Decimal("12.5"), "mm")]
    assert tied["shear_modulus"] == [(Decimal("1000"), "MPa")] and tied["adhesive_thickness"] == [(Decimal("0.1"), "mm")]
    assert tied["shear_strength"] == [(Decimal("30"), "MPa")] and tied["overlap"] == []
    point = pp.read_point("at x = 120 mm, y = 600 mm and z = -10 mm")
    assert point.mm == [Decimal(120), Decimal(600), Decimal(-10)] and point.words == "x = 120 mm, y = 600 mm, z = -10 mm"
    assert pp.read_point("x = 1, y = 2, z = 3 mm").mm == [Decimal(1), Decimal(2), Decimal(3)], "one unit after the last is each one's"
    assert pp.read_point("x = 1 mm, y = 2, z = 3").why == "no unit" and pp.read_point("the hole").why == "none"
    assert pp.read_point("x = 1, y = 2, z = 3 in the lower skin").why == "no unit", "in the lower skin is no unit"
    assert pp.tied_measures("a 25 mm hole")["step_length"] == [] and pp.tied_measures("shear strength 30 mpa")["shear_modulus"] == []
    assert pp.tied_measures("the strength ratio is lowest at 30 mpa")["shear_strength"] == [], "a strength ratio is no adhesive's strength"
    shared = pp.tied_measures("a hole of 25 mm and 4 steps")
    assert shared["damage"] == [(Decimal("25"), "mm")] and shared["step_length"] == [], "a number two words reach goes to the nearer"


# ----------------------------------------------------------------------------------------------------------- every refusal

REFUSALS = [
    # (what, plan, sentence, part, the reasons)
    ("a tool not on offer", plan(step("check", "check it")), "check it", "skin-panel-surface",
     ["step 1: check is not a tool on offer here; the tools are material, layup, add_plies, change_material, hold, move, force, point_force, moment, pressure, acceleration, criterion, free, unload, probe, bond_walls, solve, study, "
      "cases, buckling, progressive, design, repair, damage, answer"]),
    ("a quote the sentence does not hold", plan(step("solve", "run it twice")), "solve it", "skin-panel-surface", None),
    ("two solves", plan(*PANEL_PLAN["steps"], step("solve", "solve")), PANEL_ASK, "skin-panel-surface", ["step 5: the plan solves the part once"]),
    ("an answer before the solve", plan(step("answer", "tell me if it holds", question="Does it hold?"), step("solve", "solve")),
     "tell me if it holds and solve", "skin-panel-surface",
     ["step 1: an answer reads the result of the solve, so it comes after the solve (or the design or the repair, which each solve the "
      "part)"]),
    ("a change after the solve", plan(step("solve", "solve"), PANEL_PLAN["steps"][1]), "solve, clamp the end at x = 0", "skin-panel-surface",
     ["step 2: a change after the solve would not be in it: the changes come before the solve"]),
    ("a wall the part does not have", with_args(plan(PANEL_PLAN["steps"][0]), 1, walls=["W7"]), "Lay up IM7/8552 [0/90]2s on all walls",
     "skin-panel-surface", ["step 1: W7 is not a wall of this part; it has W1"]),
    ("an edge group the part does not have", with_args(plan(PANEL_PLAN["steps"][1]), 1, edges=["end-z-low"]), "clamp the end at x = 0",
     "skin-panel-surface", ["step 1: end-z-low is not an edge group of this part"]),
    ("a material not in the library", with_args(plan(PANEL_PLAN["steps"][0]), 1, material="unobtainium"),
     "Lay up IM7/8552 [0/90]2s on all walls", "skin-panel-surface",
     ["step 1: unobtainium is not a material of the library; the materials are given by id"]),
    ("a material the sentence does not name", with_args(plan(PANEL_PLAN["steps"][0]), 1, material="t650-5320-1"),
     "Lay up IM7/8552 [0/90]2s on all walls", "skin-panel-surface", None),
    ("a layup the sentence does not write", with_args(plan(PANEL_PLAN["steps"][0]), 1, layup="[0/90]4s"), "Lay up IM7/8552 [0/90]2s on all walls",
     "skin-panel-surface", ["step 1: its layup is not written in the sentence"]),
    ("a layup the reader does not read", with_args(plan(step("layup", "Lay up IM7/8552 quasi-isotropic on all walls")), 1, walls=["all"],
                                                   material="im7-8552", layup="quasi-isotropic"),
     "Lay up IM7/8552 quasi-isotropic on all walls", "skin-panel-surface",
     ["step 1: quasi-isotropic is not a layup the reader reads: plies between brackets, such as [45/-45/0/90]s, or a count of plies at one angle, such as 10 plies at 0, at most 500"]),
    ("no ply the library states and none written", with_args(plan(step("layup", "Lay up AS4/8552 [0/90]2s on all walls")), 1, walls=["all"],
                                                             material="as4-8552", layup="[0/90]2s"),
     "Lay up AS4/8552 [0/90]2s on all walls", "skin-panel-surface",
     ["step 1: the sentence gives no ply thickness, and the library states none for AS4 / 8552: it is set only as the sentence writes it, "
      "as 0.125 mm plies"]),
    ("a ply thickness the sentence does not write", with_args(plan(PANEL_PLAN["steps"][0]), 1, value="0.125", unit="mm"),
     "Lay up IM7/8552 [0/90]2s on all walls", "skin-panel-surface", None),
    ("a support whose kind the sentence does not say", with_args(plan(PANEL_PLAN["steps"][1]), 1, holds="pinned"), "clamp the end at x = 0",
     "skin-panel-surface", ["step 1: the sentence does not say the edges are pinned; a support is set only as the sentence names it"]),
    ("a simple support read as a pin", plan(step("hold", "simply support the end at x = 0", edges=["end-x-low"], holds="pinned")),
     "simply support the end at x = 0",
     "skin-panel-surface", ["step 1: the sentence does not say the edges are pinned; a support is set only as the sentence names it"]),
    ("a sine the sentence does not say", plan(step("pressure", "press W1 with 2 kPa on side A", walls=["W1"], value="2", unit="kPa",
                                                   side="side_a", distribution="sine")), "press W1 with 2 kPa on side A", "skin-panel-surface",
     ["step 1: the sentence does not say the pressure varies as a sine; a pressure is uniform unless the sentence says so"]),
    ("a support of no kind", with_args(plan(PANEL_PLAN["steps"][1]), 1, holds=None), "clamp the end at x = 0", "skin-panel-surface",
     ["step 1: a support is clamped, pinned, simply supported or held in chosen freedoms, and this one names none of them"]),
    ("a support on no edge", with_args(plan(PANEL_PLAN["steps"][1]), 1, edges=None), "clamp the end at x = 0", "skin-panel-surface",
     ["step 1: a support names the edge groups it goes on"]),
    ("a force with no unit", with_args(plan(PANEL_PLAN["steps"][2]), 1, unit=None), "pull the end at x = 200 with 2 kN", "skin-panel-surface",
     ["step 1: the sentence writes 2 kN, and the step gives it with no unit"]),
    ("a force the sentence writes with no unit", plan(PANEL_PLAN["steps"][2]), "pull the end at x = 200 with 2 kN".replace(" kN", ""),
     "skin-panel-surface", None),
    ("a force in a unit not beside it", with_args(plan(PANEL_PLAN["steps"][2]), 1, unit="N"), "pull the end at x = 200 with 2 kN, not 3 N",
     "skin-panel-surface", ["step 1: the sentence writes 2 kN, and the step gives it in N"]),
    ("a force in a unit of pressure", with_args(plan(step("force", "pull the end at x = 200 with 2 kPa")), 1, edges=["end-x-high"], value="2",
                                                unit="kPa", direction="+x"),
     "pull the end at x = 200 with 2 kPa", "skin-panel-surface",
     ["step 1: kPa is not a unit of a force; a force is taken in N, kN, lbf, kip, kgf, MN"]),
    ("a force number the sentence does not write", with_args(plan(PANEL_PLAN["steps"][2]), 1, value="2000", unit="N"),
     "pull the end at x = 200 with 2 kN", "skin-panel-surface", None),
    ("a force with no direction", with_args(plan(PANEL_PLAN["steps"][2]), 1, direction=None), "pull the end at x = 200 with 2 kN",
     "skin-panel-surface", ["step 1: a force names the direction it acts along: +x, -x, +y, -y, +z or -z"]),
    ("a direction the sentence does not say", with_args(plan(step("force", "load the end at x = 200 with 2 kN")), 1, edges=["end-x-high"],
                                                        value="2", unit="kN", direction="+y"),
     "load the end at x = 200 with 2 kN", "skin-panel-surface",
     ["step 1: the sentence does not say which way the force acts; a force acts only along a direction the sentence names (x, y or z, up "
      "or down, or a pull or a push on an end)"]),
    ("a pull that points inward", with_args(plan(PANEL_PLAN["steps"][2]), 1, direction="-x"), "pull the end at x = 200 with 2 kN",
     "skin-panel-surface", ["step 1: the sentence pulls on the end, and the step's force points along -x"]),
    ("a force down that points up", with_args(plan(step("force", "push the end at x = 200 down with 2 kN")), 1, edges=["end-x-high"],
                                              value="2", unit="kN", direction="+z"),
     "push the end at x = 200 down with 2 kN", "skin-panel-surface",
     ["step 1: the sentence says down, and the step's force points along +z"]),
    ("a pressure on no side", with_args(plan(step("pressure", "put 20 kPa on W1")), 1, walls=["W1"], value="20", unit="kPa"),
     "put 20 kPa on W1", "skin-panel-surface", ["step 1: a pressure names the side it pushes on: side_a or side_b"]),
    ("a pressure on no wall", with_args(plan(step("pressure", "put 20 kPa on it")), 1, value="20", unit="kPa", side="side_a"),
     "put 20 kPa on it", "skin-panel-surface", ["step 1: a pressure names the walls it goes on"]),
    ("a criterion the sentence does not name", plan(step("criterion", "use the strictest criterion", criterion="tsai_hill")),
     "use the strictest criterion", "skin-panel-surface",
     ["step 1: the sentence does not name Tsai-Hill; a criterion is set only when the sentence names it"]),
    ("a criterion not on offer", plan(step("criterion", "use maximum strain", criterion="max_strain")), "use maximum strain",
     "skin-panel-surface", ["step 1: max_strain is not a criterion on offer; they are max_stress, tsai_hill and tsai_wu"]),
    ("a 0 degree direction the sentence does not name", with_args(plan(PANEL_PLAN["steps"][0]), 1, zero_degrees="y"),
     "Lay up IM7/8552 [0/90]2s on all walls", "skin-panel-surface",
     ["step 1: the sentence does not say 0 degrees points along y; leave it null for the part's own rule"]),
    ("a support to free where none is", plan(step("free", "free the end at x = 0", edges=["end-x-low"])), "free the end at x = 0",
     "skin-panel-surface", ["step 1: no support holds those edges, so there is nothing to free"]),
    ("a load to take off where none is", plan(step("unload", "take the loads off W1", walls=["W1"])), "take the loads off W1",
     "skin-panel-surface", ["step 1: no load acts there, so there is nothing to take off"]),
    ("a root the step's edges are not at", with_args(WING_PLAN, 2, edges=["end-y-high"]), WING_ASK, "product-wing",
     ["step 2: the sentence puts the root at the end at y = 0 mm, an end of the span, and the step's edges are not there"]),
    ("a layup the solid walls are not as thick as", plan(step("layup", "Put IM7/8552 [45/-45/0/90]s on every wall", walls=["all"],
                                                              material="im7-8552", layup="[45/-45/0/90]s")),
     "Put IM7/8552 [45/-45/0/90]s on every wall", "t-joint",
     ["step 1: W1 is drawn 4 mm thick, and R1's layup is 1.46304 mm thick: a layup agrees with a wall drawn solid within 1 % of its thickness",
      "step 1: W2 is drawn 4 mm thick, and R2's layup is 1.46304 mm thick: a layup agrees with a wall drawn solid within 1 % of its thickness"]),
    ("an answer that states a verdict", plan(*PANEL_PLAN["steps"], step("answer", "tell me it holds", question="It holds, doesn't it?")),
     PANEL_ASK + " and tell me it holds", "skin-panel-surface", None),
    ("a solve that leaves out a change asked for", plan(step("solve", "solve"), unread=[{"quote": "make the walls thicker", "reason": "no_value"}]),
     "make the walls thicker and solve", "skin-panel-surface",
     ["the sentence asks for a change the plan leaves out (“make the walls thicker”): ask for it rather than run without it"]),
    ("a question back that writes a number the sentence does not", plan(question="Which end: the end at x = 0 mm or the end at x = 175 mm?"),
     "clamp one end and solve", "skin-panel-surface", ["the question back writes 175, which the sentence does not"]),
    # the layup design (ADR-0174)
    ("a design and a solve", plan(step("design", DESIGN_ASK, **DESIGN_ARGS), step("solve", "solve")), DESIGN_ASK + " and solve", "product-wing",
     ["step 2: a design ends with its own solve, which checks it, so the plan holds no solve beside it"]),
    ("two designs", plan(step("design", DESIGN_ASK, **DESIGN_ARGS), step("design", DESIGN_ASK, **DESIGN_ARGS)), DESIGN_ASK, "product-wing",
     ["step 2: the plan designs the layup once"]),
    ("a change after the design", plan(step("design", DESIGN_ASK, **DESIGN_ARGS), WING_PLAN["steps"][1]), DESIGN_ASK + ", clamp the root at y = 0",
     "product-wing", ["step 2: a change after the solve would not be in it: the changes come before the solve"]),
    ("a target the sentence states otherwise", plan(step("design", DESIGN_ASK, **{**DESIGN_ARGS, "target": "32"})), DESIGN_ASK, "product-wing",
     ["step 1: the sentence's strength ratio is 1.5, not 32"]),
    ("a target the sentence states and the step leaves out", plan(step("design", DESIGN_ASK, **{**DESIGN_ARGS, "target": None})), DESIGN_ASK,
     "product-wing", ["step 1: the sentence states a strength ratio of 1.5, and the design step gives none"]),
    ("a target past 100", plan(step("design", "design W1 to a strength ratio of 150 with at most 32 plies", walls=["W1"], target="150",
                                    most_plies="32")),
     "design W1 to a strength ratio of 150 with at most 32 plies", "skin-panel-surface",
     ["step 1: a design reaches a lowest strength ratio from 1 to 100, and the sentence gives 150"]),
    ("a target below 1", plan(step("design", "design W1 to a strength ratio of 0.8 with at most 32 plies", walls=["W1"], target="0.8",
                                   most_plies="32")),
     "design W1 to a strength ratio of 0.8 with at most 32 plies", "skin-panel-surface",
     ["step 1: a design reaches a lowest strength ratio from 1 to 100, and the sentence gives 0.8"]),
    ("most plies the sentence allows otherwise", plan(step("design", DESIGN_ASK, **{**DESIGN_ARGS, "most_plies": "1.5"})), DESIGN_ASK,
     "product-wing", ["step 1: the sentence allows at most 32 plies, not 1.5"]),
    ("most plies past 64", plan(step("design", "design W1 to a strength ratio of 2 with at most 80 plies", walls=["W1"], target="2",
                                     most_plies="80")),
     "design W1 to a strength ratio of 2 with at most 80 plies", "skin-panel-surface",
     ["step 1: a design allows a region from 2 to 64 plies, and the sentence allows 80"]),
    ("an angle the sentence does not write", plan(step("design", DESIGN_ASK, **{**DESIGN_ARGS, "angles": ["0", "90"]})), DESIGN_ASK,
     "product-wing", ["step 1: the sentence does not write 0 degrees; a design's angles are only the ones the sentence names"]),
    ("an angle a design does not take", plan(step("design", DESIGN_ASK + " with 30 degree plies", **{**DESIGN_ARGS, "angles": ["30"]})),
     DESIGN_ASK + " with 30 degree plies", "product-wing",
     ["step 1: 30 is not an angle a design takes; they are 0, 45 (as ±45) and 90"]),
    ("a material with no strengths", plan(step("design", DESIGN_ASK + " in AS4 PW/8552S", **{**DESIGN_ARGS, "material": "as4-8552s-pw"})),
     DESIGN_ASK + " in AS4 PW/8552S", "product-wing",
     ["step 1: the library gives AS4 PW / 8552S no strengths, so no stack of it has a strength ratio"]),
    ("a ply thicker than 2 mm", plan(step("design", DESIGN_ASK + " with 3 mm plies", **{**DESIGN_ARGS, "value": "3", "unit": "mm"})),
     DESIGN_ASK + " with 3 mm plies", "product-wing", ["step 1: a design's ply is more than 0 and at most 2 mm thick"]),
    ("a design whose words name a wall and whose step names none",
     plan(step("design", "design the lower skin to a strength ratio of 1.5 with at most 32 plies", target="1.5", most_plies="32")),
     "design the lower skin to a strength ratio of 1.5 with at most 32 plies", "product-wing",
     ["step 1: the step's words name lower skin, and the design step names no wall, which would design every one"]),
    # the repair (ADR-0176)
    ("a repair and a solve", plan(step("repair", REPAIR_ASK, walls=["W2"]), step("solve", "solve")), REPAIR_ASK + " and solve", "product-wing",
     ["step 2: a repair begins with its own solve of the part as set up, so the plan holds no solve or design beside it"]),
    ("a design and a repair", plan(step("design", DESIGN_ASK, **DESIGN_ARGS), step("repair", REPAIR_ASK, walls=["W2"])),
     DESIGN_ASK + " and " + REPAIR_ASK, "product-wing",
     ["step 2: a repair begins with its own solve of the part as set up, so the plan holds no solve or design beside it"]),
    ("two repairs", plan(step("repair", REPAIR_ASK, walls=["W2"]), step("repair", REPAIR_ASK, walls=["W2"])), REPAIR_ASK, "product-wing",
     ["step 2: the plan works one repair; another is asked in a sentence of its own"]),
    ("a change after the repair", plan(step("repair", REPAIR_ASK, walls=["W2"]), WING_PLAN["steps"][1]), REPAIR_ASK + ", clamp the root at y = 0",
     "product-wing", ["step 2: a change after the solve would not be in it: the changes come before the solve"]),
    ("a damage of no size", plan(step("repair", REPAIR_ASK.replace("a 25 mm hole", "a 0 mm hole"), walls=["W2"])),
     REPAIR_ASK.replace("a 25 mm hole", "a 0 mm hole"), "product-wing", ["step 1: the damage's diameter is more than 0, and the sentence gives 0 mm"]),
    ("a patch's layup on a flush repair", plan(step("repair", REPAIR_ASK + " [0/90]", walls=["W2"],
                                                    quantities=[{"what": "patch_layup", "text": "[0/90]"}])),
     REPAIR_ASK + " [0/90]", "product-wing",
     ["step 1: a flush repair is filled with the wall's own plies in the angles cut out: a patch's layup is an external repair's"]),
]


@pytest.mark.parametrize(("what", "raw", "sentence", "name", "reasons"), REFUSALS, ids=[case[0] for case in REFUSALS])
def test_every_reason_a_plan_is_refused(what, raw, sentence, name, reasons):
    out = checked(raw, sentence, name)
    assert not out.ok and out.steps == [] and out.reasons, what
    assert out.question is None and not out.final
    if reasons is not None:
        assert out.reasons == reasons
    else:
        assert all(reason.startswith("step ") or reason.startswith("the sentence asks") or reason.startswith("the plan")
                   for reason in out.reasons), out.reasons


def test_a_simple_support_is_its_own_hold_never_a_pin():
    out = checked(plan(step("hold", "simply support the end at x = 0", edges=["end-x-low"], holds="simply supported")),
                  "simply support the end at x = 0")
    assert out.ok, out.reasons
    assert out.steps[0]["line"].startswith("Simply support the end at x = 0")
    assert out.steps[0]["change"]["holds"] == "simply supported"
    setup, _ = pp.change_part_setup(empty(), pp.changes_of(out.steps))
    assert setup["supports"] == [{"id": "S1", "on": out.steps[0]["change"]["on"], "holds": "simply supported"}]


def test_a_sine_pressure_is_set_only_as_the_sentence_says_and_its_line_says_how_it_falls():
    sentence = "press W1 with 2 kPa at its middle, varying as sin(pi x/a) sin(pi y/b), on side A"
    out = checked(plan(step("pressure", sentence, walls=["W1"], value="2", unit="kPa", side="side_a", distribution="sine")), sentence)
    assert out.ok, out.reasons
    assert out.steps[0]["line"].startswith("A pressure of 2 kPa at the middle of ")
    assert ", falling as a double half-sine to nothing on its sides, pushing on its side A" in out.steps[0]["line"]
    assert out.steps[0]["change"]["distribution"] == "sine"
    setup, _ = pp.change_part_setup(empty(), pp.changes_of(out.steps))
    assert setup["loads"] == [{"id": "L1", "is": "pressure", "on": ["W1"], "pressure_kPa": 2.0, "pushes_on": "side_a", "distribution": "sine"}]
    uniform = checked(plan(step("pressure", "press W1 with 2 kPa on side A", walls=["W1"], value="2", unit="kPa", side="side_a")),
                      "press W1 with 2 kPa on side A")
    assert uniform.ok and "distribution" not in uniform.steps[0]["change"], "a uniform pressure's change is as it was"
    assert ", pushing on its side A" in uniform.steps[0]["line"] and "sine" not in uniform.steps[0]["line"]
    assert pp.part_view("x", offer("skin-panel-surface", setup))["setup"]["loads"][0]["distribution"] == "sine"


def test_the_reasons_of_the_refusals_written_by_the_planners_own_words():
    """The refusals above whose words are the planner's shared ones, held here to the words themselves."""
    quoted = checked(plan(step("solve", "run it twice")), "solve it")
    assert quoted.reasons == ["step 1: its quote is not words of the sentence"]
    material = checked(with_args(plan(PANEL_PLAN["steps"][0]), 1, material="t650-5320-1"), "Lay up IM7/8552 [0/90]2s on all walls")
    assert material.reasons == ["step 1: the sentence does not name T650 / 5320-1; a material is set only when the sentence names it"]


def test_a_plan_of_more_steps_than_a_plan_holds_is_refused():
    clamps = [step("hold", f"clamp the end at x = 0 #{n}", edges=["end-x-low"], holds="clamped") for n in range(MAX_STEPS)]
    sentence = " ".join(s["quote"] for s in clamps) + " and solve"
    out = checked(plan(*clamps, step("solve", "solve")), sentence)
    assert out.reasons == [f"the plan has {MAX_STEPS + 2} steps with the check the software adds; a plan has at most {MAX_STEPS}"]


def test_a_question_asked_back_stands_alone_and_decides_nothing():
    asked = checked(plan(question="Which end should be clamped: the end along x or the end along y?"), "clamp one end and solve")
    assert asked.ok and asked.question == "Which end should be clamped: the end along x or the end along y?" and asked.steps == []
    bad = checked(plan(question="Clamp the end at x = 0 mm."), "clamp one end and solve")
    assert not bad.ok and bad.question is None


# ----------------------------------------------------------------------------------------------------------- the change, a pure function

def stated_setup() -> dict:
    """A setup as a page might hold it: two regions, two supports, a force and a pressure."""
    return {"schema": "anisotropy.part-setup.v1",
            "regions": [{"id": "R1", "walls": ["W1", "W2"], "plies": [{"material": "im7-8552", "angle_degrees": 0, "thickness_mm": 0.2}],
                         "zero_degrees": [1, 0, 0]},
                        {"id": "R3", "walls": ["W3"], "plies": [{"material": "im7-8552", "angle_degrees": 0, "thickness_mm": 0.2}],
                         "zero_degrees": [1, 0, 0]}],
            "supports": [{"id": "S1", "on": [{"wall": "W1", "edge": "E1"}, {"wall": "W1", "edge": "E2"}], "holds": "clamped"},
                         {"id": "S2", "on": [{"wall": "W2", "edge": "E1"}], "holds": "pinned"}],
            "loads": [{"id": "L1", "is": "edge force", "on": [{"wall": "W1", "edge": "E3"}], "force_N": [100.0, 0.0, 0.0]},
                      {"id": "L2", "is": "pressure", "on": ["W1", "W2"], "pressure_kPa": 2.0, "pushes_on": "side_a"}],
            "criterion": "max_stress"}


def test_the_change_is_made_on_a_copy_and_each_says_what_it_made_emptied_and_took_a_part_of():
    given = stated_setup()
    before = copy.deepcopy(given)
    changes = [
        {"action": "layup", "material": "im7-8552", "thickness_mm": 0.18288, "angles": [0.0, 90.0],
         "regions": [{"walls": ["W2", "W3"], "zero_degrees": [0.0, 1.0, 0.0]}]},
        {"action": "hold", "on": [{"wall": "W1", "edge": "E2"}, {"wall": "W2", "edge": "E1"}], "holds": "pinned"},
        {"action": "force", "on": [{"wall": "W1", "edge": "E3"}], "force_N": [-250.0, 0.0, 0.0]},
        {"action": "pressure", "on": ["W2"], "pressure_kPa": 5.0, "pushes_on": "side_b"},
        {"action": "criterion", "criterion": "tsai_hill"},
    ]
    new, effects = pp.change_part_setup(given, changes)
    assert given == before, "the setup given is never changed"
    assert effects == [{"made": ["R4"], "emptied": ["R3"], "changed": ["R1"]},
                       {"made": ["S3"], "emptied": ["S2"], "changed": ["S1"]},
                       {"made": ["L3"], "emptied": ["L1"], "changed": []},
                       {"made": ["L4"], "emptied": [], "changed": ["L2"]},
                       {"made": [], "emptied": [], "changed": []}]
    assert [(r["id"], r["walls"]) for r in new["regions"]] == [("R1", ["W1"]), ("R4", ["W2", "W3"])]
    assert new["regions"][1]["plies"] == [{"material": "im7-8552", "angle_degrees": 0.0, "thickness_mm": 0.18288},
                                          {"material": "im7-8552", "angle_degrees": 90.0, "thickness_mm": 0.18288}]
    assert [(s["id"], s["on"], s["holds"]) for s in new["supports"]] == [
        ("S1", [{"wall": "W1", "edge": "E1"}], "clamped"), ("S3", [{"wall": "W1", "edge": "E2"}, {"wall": "W2", "edge": "E1"}], "pinned")]
    assert [(load["id"], load["on"]) for load in new["loads"]] == [("L2", ["W1"]), ("L3", [{"wall": "W1", "edge": "E3"}]), ("L4", ["W2"])]
    assert new["criterion"] == "tsai_hill"
    assert [pp._replaced_words(c["action"], e) for c, e in zip(changes, effects, strict=True)] == [
        "; it replaces the layup there before", "; it replaces the support there before", "; it replaces the force there before",
        "; it replaces the pressure there before", ""], "the ids stay out of the line the engineer reads"


def test_a_force_along_another_axis_on_the_same_edges_is_kept_beside_the_new_one():
    new, effects = pp.change_part_setup(stated_setup(), [{"action": "force", "on": [{"wall": "W1", "edge": "E3"}], "force_N": [0.0, 0.0, -50.0]}])
    assert [load["id"] for load in new["loads"]] == ["L1", "L2", "L3"] and effects == [{"made": ["L3"], "emptied": [], "changed": []}]


def test_free_and_unload_take_off_what_is_there_and_are_refused_when_nothing_is():
    new, effects = pp.change_part_setup(stated_setup(), [{"action": "free", "on": [{"wall": "W1", "edge": "E1"}, {"wall": "W2", "edge": "E1"}]},
                                                         {"action": "unload", "on": [], "walls": ["W1"]}])
    assert [s["id"] for s in new["supports"]] == ["S1"] and new["supports"][0]["on"] == [{"wall": "W1", "edge": "E2"}]
    assert effects == [{"made": [], "emptied": ["S2"], "changed": ["S1"]}, {"made": [], "emptied": ["L1"], "changed": ["L2"]}]
    assert [(load["id"], load["on"]) for load in new["loads"]] == [("L2", ["W2"])]
    with pytest.raises(pp.ChangeRefused) as refused:
        pp.change_part_setup(stated_setup(), [{"action": "criterion", "criterion": "tsai_hill"},
                                              {"action": "free", "on": [{"wall": "W3", "edge": "E1"}]}])
    assert (refused.value.index, refused.value.reason) == (2, "no support holds those edges, so there is nothing to free")
    with pytest.raises(pp.ChangeRefused):
        pp.change_part_setup(stated_setup(), [{"action": "unload", "on": [{"wall": "W3", "edge": "E1"}], "walls": []}])
    with pytest.raises(pp.ChangeRefused):
        pp.change_part_setup(stated_setup(), [{"action": "apply"}])


def test_a_new_id_is_one_past_the_highest_so_no_id_is_used_again():
    stated = stated_setup()
    stated["regions"][1]["id"] = "R9"
    new, effects = pp.change_part_setup(stated, [
        {"action": "layup", "material": "im7-8552", "thickness_mm": 0.2, "angles": [0.0],
         "regions": [{"walls": ["W1"], "zero_degrees": [1.0, 0.0, 0.0]}, {"walls": ["W2"], "zero_degrees": [0.0, 1.0, 0.0]}]},
        {"action": "layup", "material": "im7-8552", "thickness_mm": 0.2, "angles": [0.0], "regions": [{"walls": ["W3"], "zero_degrees": [1.0, 0.0, 0.0]}]}])
    assert [e["made"] for e in effects] == [["R10", "R11"], ["R12"]]
    assert effects[0]["emptied"] == ["R1"] and effects[1]["emptied"] == ["R9"]


# ----------------------------------------------------------------------------------------------------------- the fixed readers

@pytest.mark.parametrize(("written", "angles"), [
    ("[45/-45/0/90]s", [45, -45, 0, 90, 90, 0, -45, 45]),
    ("[0/±45/90]s", [0, 45, -45, 90, 90, -45, 45, 0]),
    ("[0/+-45/90]", [0, 45, -45, 90]),
    ("[∓30]", [-30, 30]),
    ("[0_2/90]", [0, 0, 90]),
    ("[0₂/90]", [0, 0, 90]),
    ("[45/0]2", [45, 0, 45, 0]),
    ("[0/90]2s", [0, 90, 0, 90, 90, 0, 90, 0]),
    ("[0, 90, 45]", [0, 90, 45]),
    ("0/90", [0, 90]),
    ("[22.5/-22.5]", [22.5, -22.5]),
])
def test_a_layup_is_read_by_the_fixed_reader(written, angles):
    assert pp.read_layup(written) == [float(a) for a in angles]


@pytest.mark.parametrize("written", ["[45/x]", "[]", "[45/-45]s and more", "quasi-isotropic", "[0]501", "[0_300/90_300]", "45/-45]"])
def test_text_that_is_not_one_whole_layup_is_not_read(written):
    assert pp.read_layup(written) is None


@pytest.mark.parametrize(("value", "unit", "sentence", "table", "base", "words"), [
    ("2", "kN", "pull with 2 kN", pp.FORCE_UNITS, Decimal(2000), "2 kN (2000 N)"),
    ("450", "lbf", "pull with 450 lbf", pp.FORCE_UNITS, Decimal("2001.7"), "450 lbf (2001.7 N)"),
    ("120", "N", "pull with 120 N", pp.FORCE_UNITS, Decimal(120), "120 N"),
    ("500", "Pa", "press with 500 Pa", pp.PRESSURE_UNITS, Decimal("0.5"), "500 Pa (0.5 kPa)"),
    ("0.2", "MPa", "press with 0.2 MPa", pp.PRESSURE_UNITS, Decimal(200), "0.2 MPa (200 kPa)"),
    ("3", "psi", "press with 3 psi", pp.PRESSURE_UNITS, Decimal("20.6843"), "3 psi (20.6843 kPa)"),
    ("0.005", "in", "plies of 0.005 in", pp.THICKNESS_UNITS, Decimal("0.127"), "0.005 in (0.127 mm)"),
])
def test_a_value_is_converted_by_the_fixed_table_from_the_unit_written_beside_it(value, unit, sentence, table, base, words):
    number, converted, said, reasons = pp._measure(value, unit, sentence, table, "value")
    assert reasons == [] and said == words
    assert abs(converted - base) <= Decimal("1e-4") * max(Decimal(1), abs(base))


# ----------------------------------------------------------------------------------------------------------- the root asked back

def test_the_root_of_a_wing_whose_map_leaves_it_open_is_asked_back_in_the_servers_words_with_no_model():
    wing = offer("product-wing")
    assert wing.root_open and wing.span == 1
    assert pp.root_of("clamp the root and put 2 kPa on W2", wing) == ("open", None)
    assert pp.root_of(WING_ASK, wing) == ("named", "end-y-low")
    assert pp.root_of("clamp the root, where W9 is", wing) == ("named", "end-y-high")
    assert pp.root_of("clamp the root at rib 5", wing) == ("named", "end-y-high")
    assert pp.root_of("load the tip at y = 0", wing) == ("named", "end-y-high"), "the tip is the other end"
    assert pp.root_of("clamp the end at y = 0", wing) is None, "no root or tip, no question"
    assert pp.root_of("clamp the root", offer("plate-two-holes")) is None, "a plate has no span"
    assert pp.root_question(wing) == ("Which end of the span is the root: the end at y = 0 mm, where W5 lies, or the end at y = 2000 mm, "
                                      "where W9 lies?")

    class NoModel:
        def __getattr__(self, name):
            raise AssertionError("no model is asked")

    calls: list = []
    asked = pp.make_part_plan(NoModel(), "clamp the root and put 2 kPa on W2", wing, checker, calls)
    assert (asked.state, asked.question, asked.writer, calls) == ("question", pp.root_question(wing), "template", [])


def test_a_digest_is_the_same_map_and_setup_through_the_browsers_json():
    stated = part_map("plate-two-holes")
    browsers = json.loads(json.dumps(stated))
    browsers["walls"][0]["thickness_mm"] = float(browsers["walls"][0]["thickness_mm"])
    assert pp.part_digest(stated, empty()) == pp.part_digest(browsers, empty())
    changed = copy.deepcopy(stated)
    changed["walls"][0]["edges"][0]["length_mm"] += 1
    assert pp.part_digest(changed, empty()) != pp.part_digest(stated, empty())


def test_a_map_with_no_wall_or_too_many_is_not_planned():
    with pytest.raises(pp.PartPlanRefused, match="holds no wall"):
        pp.read_offer({"schema": pp.MAP_SCHEMA, "walls": [], "bodies": []}, empty())
    many = part_map("plate-two-holes")
    many["walls"] = [dict(many["walls"][0], id=f"W{n}") for n in range(1, pp.MOST_WALLS + 2)]
    with pytest.raises(pp.PartPlanRefused, match=f"at most {pp.MOST_WALLS}"):
        pp.read_offer(many, empty())


def test_a_question_back_may_name_the_ends_on_offer_by_where_the_file_puts_them():
    """ADR-0171 amendment 2: the ends' coordinates are the file's, read by the server and offered; a question that asks which end is meant
    names them. On the live site "200 N down on the other end" was asked back with the far end's coordinate and refused for it."""
    ends = [g.words for g in offer("skin-panel-surface").groups.values() if g.end is not None and g.end[0] == 0]
    assert len(ends) == 2
    question = f"Which end should be clamped: {ends[0]} or {ends[1]}?"
    out = checked(plan(question=question), "clamp one end and solve")
    assert out.ok and out.question == question and out.steps == []


# ----------------------------------------------------------------------------------------------------------- the open-hole coupon

COUPON_ASK = "Pull the panel along its length to 50 MPa and give me the stress concentration factor at the hole"
COUPON_PLAN = plan(step("coupon", "Pull the panel along its length"), service=None,
                   unread=[{"quote": "give me the stress concentration factor at the hole", "reason": "not_offered"}])


def test_a_flat_panel_with_one_round_hole_at_its_middle_is_offered_as_the_open_hole_coupon_with_its_sizes():
    """ADR-0171 amendment 6: the part map alone says it, and the model is shown the panel's sizes, never a name."""
    panel = offer("open-hole-panel-surface").panel
    assert panel == pp.Panel("W1", (((1.0, 0.0, 0.0), 300.0), ((0.0, 1.0, 0.0), 60.0)), 10.0)
    assert "coupon" in pp.part_schema(offer("open-hole-panel-surface"))["properties"]["steps"]["items"]["properties"]["tool"]["enum"]
    assert "coupon" not in pp.part_schema(offer("skin-panel-surface"))["properties"]["steps"]["items"]["properties"]["tool"]["enum"]
    assert pp.part_view(COUPON_ASK, offer("open-hole-panel-surface"))["part"]["open_hole_coupon"] == (
        "this panel, 300 x 60 mm with one 10 mm hole at its middle, can be worked as an open-hole tension coupon pulled along one of its sides")
    for name in ("skin-panel-surface", "plate-two-holes", "product-wing", "t-joint", "stiffened-skin-surfaces"):  # two holes, a solid, no hole
        assert offer(name).panel is None and "open_hole_coupon" not in pp.part_view("pull it", offer(name))["part"], name


def _moved_hole(m: dict) -> None:
    m["walls"][0]["holes"][0]["centre_mm"][0] += 20.0


def _second_hole(m: dict) -> None:
    m["walls"][0]["holes"].append({**m["walls"][0]["holes"][0], "id": "H2", "centre_mm": [60.0, 30.0, 0.0]})


def _notched(m: dict) -> None:
    m["walls"][0]["area_mm2"] -= 50.0  # an outline that is not the rectangle less the hole


def _curved(m: dict) -> None:
    m["walls"][0]["shape"] = {"is": "curved one way"}


def _square_hole(m: dict) -> None:
    m["walls"][0]["holes"][0]["is"] = "other"


@pytest.mark.parametrize("change", [_moved_hole, _second_hole, _notched, _curved, _square_hole])
def test_a_panel_whose_hole_is_off_its_middle_or_whose_outline_is_not_a_rectangle_is_not_the_coupon(change):
    changed = part_map("open-hole-panel-surface")
    change(changed)
    assert pp.open_hole_panel(changed) is None


def test_the_coupon_step_opens_the_panel_pulled_along_its_length_and_leaves_the_rest_of_the_words_to_the_coupons_assistant():
    out = checked(COUPON_PLAN, COUPON_ASK, "open-hole-panel-surface")
    assert out.ok and out.question is None and out.unread == [], out.reasons
    (only,) = out.steps
    assert (only["n"], only["role"], only["tool"], only["quote"], only["regions"]) == (1, "Setup", "coupon", "Pull the panel along its length", ["W1"])
    assert only["line"] == ("Open the panel as an open-hole tension coupon on the FEA page: 300 mm long along the pull, 60 mm wide, with its 10 mm "
                            "hole at the centre. The coupon's assistant reads the rest of your message there")
    assert only["change"] == {"action": "coupon", "test": "open-hole tension", "length_mm": 300.0, "width_mm": 60.0, "hole_diameter_mm": 10.0,
                              "says": "An open-hole tension coupon 300 mm long and 60 mm wide, with a 10 mm diameter hole at its centre, pulled "
                                      "along its length, with no tabs and no test standard"}
    assert pp.changes_of(out.steps) == [], "the part's setup is not changed: the coupon is worked on the FEA page"


def test_a_pull_along_the_panels_shorter_side_makes_that_side_the_coupons_length():
    ask = "Pull it along y and read the stress round the hole"
    out = checked(plan(step("coupon", "Pull it along y", direction="+y"), service=None), ask, "open-hole-panel-surface")
    assert out.ok and "60 mm long along the pull, 300 mm wide" in out.steps[0]["line"]


@pytest.mark.parametrize(("raw", "sentence", "name", "reason"), [
    (plan(step("coupon", "Pull it along z", direction="+z"), service=None), "Pull it along z, stress at the hole", "open-hole-panel-surface",
     "step 1: the pull along z is not along a side of the panel"),
    (plan(step("layup", "Lay up IM7/8552 [0/90]2s", walls=["all"], material="im7-8552", layup="[0/90]2s"), step("coupon", "pull it"),
          service=None), "Lay up IM7/8552 [0/90]2s and pull it", "open-hole-panel-surface", "the coupon step is the plan's only step"),
    (plan(step("coupon", "pull it"), service=None), "pull it and read the stress at the holes", "skin-panel-surface",
     "step 1: coupon is not a tool on offer here; the tools are material, layup, add_plies, change_material, hold, move, force, point_force, moment, pressure, acceleration, criterion, free, unload, "
     "probe, bond_walls, solve, study, cases, buckling, progressive, design, repair, damage, answer"),
    (plan(step("coupon", "pull it hard"), service=None), "pull it and read the stress at the hole", "open-hole-panel-surface",
     "step 1: "),
])
def test_a_coupon_step_on_another_part_beside_other_steps_or_off_the_panels_sides_is_refused_with_its_reason(raw, sentence, name, reason):
    out = checked(raw, sentence, name)
    assert not out.ok and out.steps == [] and out.reasons[0].startswith(reason), out.reasons


def test_a_material_that_writes_its_transverse_shear_moduli_states_them_and_the_line_names_only_the_rule_left():
    """G13 and G23, when the sentence writes them (ADR-0168 amendment 3), are the material's own; the line names the out-of-plane rule
    only for what the sentence leaves out."""
    ask = "a ply of E1 = 138 GPa, E2 = 9.0 GPa, G12 = 5.5 GPa, G13 = 5.2 GPa, G23 = 3.2 GPa, nu12 = 0.3"
    quantities = [{"what": "E1", "text": "E1 = 138 GPa"}, {"what": "E2", "text": "E2 = 9.0 GPa"}, {"what": "G12", "text": "G12 = 5.5 GPa"},
                  {"what": "G13", "text": "G13 = 5.2 GPa"}, {"what": "G23", "text": "G23 = 3.2 GPa"}, {"what": "nu12", "text": "nu12 = 0.3"}]
    out = checked(plan(step("material", ask, quantities=quantities), service=None), ask)
    assert out.ok, out.reasons
    stated = out.steps[0]["change"]["material"]
    assert (stated["G13_MPa"], stated["G23_MPa"]) == (pytest.approx(5200.0), pytest.approx(3200.0))
    assert out.steps[0]["line"].endswith("G13 = 5.2 GPa (5200 MPa), G23 = 3.2 GPa (3200 MPa); no strengths, so its plies get no strength "
                                         "ratio. Taken as written, not checked against a library; through the thickness the solve takes "
                                         "E3 = E2 and nu13 = nu23 = 0")
    only = [q for q in quantities if q["what"] != "G13"]
    out = checked(plan(step("material", ask, quantities=only), service=None), ask)
    assert "G13_MPa" not in out.steps[0]["change"]["material"]
    assert out.steps[0]["line"].endswith("the solve takes E3 = E2, G13 = G12 and nu13 = nu23 = 0")
    wrong = [*only, {"what": "G13", "text": "G12 = 5.5 GPa"}]
    out = checked(plan(step("material", ask, quantities=wrong), service=None), ask)
    assert not out.ok and any("G13" in reason for reason in out.reasons), out.reasons


def test_a_stage_planned_by_its_agents_alone_is_offered_their_tools_only_and_a_step_of_anothers_is_refused():
    """ADR-0206 amendment 11: the schema, the view and the check of a stage of some of the planner's agents hold those agents' tools and
    the frame's own; with every agent, or none named, nothing differs from the part's own plan."""
    import dataclasses

    wing = offer("product-wing")
    whole = pp.tools_on_offer(wing)
    owners = pp.SPECIALIST.owners()
    assert pp.stage_specialist(None) is pp.SPECIALIST and pp.stage_specialist(["composite", "fea", "layup", "repair"]) is pp.SPECIALIST
    assert pp.stage_specialist(["report"]) is pp.SPECIALIST, "an agent that is not the planner's narrows nothing"
    layup = pp.stage_specialist(["layup"])
    staged = dataclasses.replace(wing, stage_tools=layup.tools_offered("part"))
    mine = [t for t in whole if owners[t] in (None, "layup")]
    assert pp.tools_on_offer(staged) == mine and "hold" not in mine and "layup" in mine
    assert "material" not in mine, "a ply material stated by its constants is the Composite agent's step (ADR-0210 amendment 2)"
    assert pp.part_schema(staged)["properties"]["steps"]["items"]["properties"]["tool"]["enum"] == mine
    assert [t["name"] for t in pp.part_view(WING_ASK, staged)["tools"]] == mine
    assert pp.part_schema(wing)["properties"]["steps"]["items"]["properties"]["tool"]["enum"] == whole
    # the layup's own step stands; the support, the load and the solve are another stage's, and are refused with the tools that are here
    first = plan(WING_PLAN["steps"][0])
    kept = pp.check_part_plan(first, WING_PLAN["steps"][0]["quote"], staged, checker)
    assert not kept.reasons and [s["tool"] for s in kept.steps] == ["layup"], kept.reasons
    refused = pp.check_part_plan(WING_PLAN, WING_ASK, staged, checker)
    assert refused.reasons and all("is not a tool on offer here" in r for r in refused.reasons), refused.reasons
    assert f"the tools are {', '.join(mine)}" in refused.reasons[0]
    # a coupon step on a part that is one is the FEA agent's: a stage without it is not opened as a coupon
    hole = offer("open-hole-panel-surface")
    assert "coupon" in pp.tools_on_offer(hole) and "coupon" not in pp.tools_on_offer(dataclasses.replace(hole, stage_tools=layup.tools_offered("part")))


# --------------------------------------------------------------------------------------------------- two walls bonded (amendment 9)

DOUBLER = "doubler-on-plate-surfaces"  # a base 200 x 80 and a doubler 80 x 80 over it, their mid-surfaces 1.3 mm apart
BOND_LAYUPS = (step("layup", "Lay up IM7/8552 [0/90]2s on the base", walls=["W1"], material="im7-8552", layup="[0/90]2s"),
               step("layup", "[0/90]s on the doubler", walls=["W2"], material="im7-8552", layup="[0/90]s"))
BOND_SAYS = ("Lay up IM7/8552 [0/90]2s on the base and [0/90]s on the doubler, bond the doubler to the base with FM 300 adhesive 0.2 mm "
             "thick, shear modulus 800 MPa, Poisson's ratio 0.35")
BOND_QUOTE = "bond the doubler to the base with FM 300 adhesive 0.2 mm thick, shear modulus 800 MPa, Poisson's ratio 0.35"
BOND_VALUES = [{"what": "adhesive_name", "text": "FM 300"}, {"what": "adhesive_thickness", "text": "0.2 mm thick"},
               {"what": "shear_modulus", "text": "shear modulus 800 MPa"}, {"what": "poisson_ratio", "text": "Poisson's ratio 0.35"}]


def bonded(*steps, sentence: str = BOND_SAYS, setup: dict | None = None):
    return checked(plan(*steps, service=None), sentence, DOUBLER, setup)


def test_a_bond_is_the_setups_own_connection_the_wall_bonded_to_first_through_the_layer_the_sentence_gives():
    """The step writes the setup's connection as the solve and the joint reader take it (ADR-0204 amendment 1), every value the
    sentence's own, the name as written; its line says which wall is bonded on which, and the check finds the walls where a bond needs
    them (the drawing's 1.3 mm: half the two layups and the 0.2 mm layer)."""
    out = bonded(*BOND_LAYUPS, step("bond_walls", BOND_QUOTE, walls=["W1", "W2"], quantities=BOND_VALUES))
    assert not out.reasons and out.question is None, (out.reasons, out.question)
    bond = out.steps[-1]
    assert bond["tool"] == "bond_walls" and bond["regions"] == ["W1", "W2"]
    assert bond["change"] == {"action": "bond", "walls": ["W1", "W2"], "effect": {"made": ["J1"], "emptied": [], "changed": []},
                              "adhesive": {"name": "FM 300", "thickness_mm": 0.2, "shear_modulus_mpa": 800.0, "poisson_ratio": 0.35}}
    assert bond["line"] == ("Bond the doubler (W2) on the base (W1) face to face through an adhesive layer (FM 300) 0.2 mm thick, shear "
                            "modulus 800 MPa and Poisson's ratio 0.35")
    setup, _ = pp.change_part_setup(empty(), pp.changes_of(out.steps))
    assert setup["connections"] == [{"id": "J1", "is": "bonded", "walls": ["W1", "W2"],
                                     "adhesive": {"name": "FM 300", "thickness_mm": 0.2, "shear_modulus_mpa": 800.0, "poisson_ratio": 0.35}}]
    assert not [p for p in checker(part_map(DOUBLER), setup)["problems"] if str(p.get("where", "")).startswith("J")]


def test_a_bond_takes_the_place_of_a_bond_of_the_same_two_walls_in_either_order():
    first = {"action": "bond", "walls": ["W1", "W2"], "adhesive": {"thickness_mm": 0.2, "shear_modulus_mpa": 800.0, "poisson_ratio": 0.35}}
    setup, _ = pp.change_part_setup(empty(), [first])
    again, effects = pp.change_part_setup(setup, [{"action": "bond", "walls": ["W2", "W1"]}])
    assert again["connections"] == [{"id": "J2", "is": "bonded", "walls": ["W2", "W1"]}]
    assert effects == [{"made": ["J2"], "emptied": ["J1"], "changed": []}]
    assert "connections" not in empty() and setup["connections"][0]["id"] == "J1", "the setup given is never changed"


@pytest.mark.parametrize(("what", "bond", "sentence", "reason"), [
    ("one wall", step("bond_walls", "bond the doubler to the base", walls=["W2"]), "bond the doubler to the base",
     "a bond names its two walls by id: the wall bonded to, then the wall bonded on it"),
    ("every wall", step("bond_walls", "bond the doubler to the base", walls=["all"]), "bond the doubler to the base",
     "a bond names its two walls by id"),
    ("a wall on itself", step("bond_walls", "bond the doubler to the base", walls=["W2", "W2"]), "bond the doubler to the base",
     "a bond names its two walls by id"),
    ("a copy that is not the sentence's", step("bond_walls", "bond the doubler to the base with an adhesive 0.2 mm thick", walls=["W1", "W2"],
                                                quantities=[{"what": "adhesive_thickness", "text": "0.25 mm thick"}]),
     "bond the doubler to the base with an adhesive 0.2 mm thick", "its copy of the adhesive's thickness is not words of the sentence"),
    ("a copy that is another value", step("bond_walls", "bond the doubler to the base, adhesive 0.2 mm thick, shear modulus 800 MPa",
                                          walls=["W1", "W2"], quantities=[{"what": "shear_modulus", "text": "0.2 mm"}]),
     "bond the doubler to the base, adhesive 0.2 mm thick, shear modulus 800 MPa",
     "its copy of the adhesive's shear modulus is not one number with its unit"),
    ("a Poisson's ratio past a half", step("bond_walls", "bond the doubler with an adhesive 0.2 mm thick, G = 800 MPa, nu = 0.6",
                                           walls=["W1", "W2"]),
     "bond the doubler with an adhesive 0.2 mm thick, G = 800 MPa, nu = 0.6", "an adhesive's Poisson's ratio is from 0 to 0.49"),
    ("a value a bond does not take", step("bond_walls", "bond the doubler", walls=["W1", "W2"], quantities=[{"what": "damage", "text": "doubler"}]),
     "bond the doubler", "damage is not a value a bond takes"),
])
def test_a_bond_the_sentence_does_not_state_is_refused_with_its_reason(what, bond, sentence, reason):
    out = bonded(bond, sentence=sentence)
    assert any(reason in r for r in out.reasons), (what, out.reasons)


def test_a_layups_thickness_in_its_own_words_is_no_adhesives_and_a_bond_with_no_layer_is_tied_directly():
    """The bond is read without the other steps' quotes: a layup "1.4 mm thick in total" names no adhesive layer, so the walls are tied
    directly, and the check asks back, in its words, why they do not lie where tied walls lie (half the layups, 1.066 mm, not 1.3)."""
    sentence = ("Lay up IM7/8552 [0/90]2s on the base 1.4 mm thick in total and [0/90]s on the doubler, then bond the doubler to the "
                "base, clamp the end at x = 0, pull the end at x = 200 with 2 kN and solve")
    out = bonded(step("layup", "Lay up IM7/8552 [0/90]2s on the base 1.4 mm thick in total", walls=["W1"], material="im7-8552",
                      layup="[0/90]2s", quantities=[{"what": "total_thickness", "text": "1.4 mm thick in total"}]),
                 BOND_LAYUPS[1], step("bond_walls", "bond the doubler to the base", walls=["W1", "W2"]),
                 step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped"),
                 step("force", "pull the end at x = 200 with 2 kN", edges=["end-x-high"], value="2", unit="kN", direction="+x"),
                 step("solve", "solve"), sentence=sentence)
    assert not out.reasons, out.reasons
    bond = next(s for s in out.steps if s["tool"] == "bond_walls")
    assert "adhesive" not in bond["change"] and bond["line"].endswith("tied directly with no adhesive layer between them")
    assert out.question.startswith("The setup is not ready to solve") and "W2's mid-surface lies 1.3 mm from W1's" in out.question
    assert "1.066 mm" in out.question, out.question


def test_a_support_on_the_wall_bonded_on_is_refused_in_the_checks_words():
    """The wall bonded on moves with the wall under it (ADR-0204): a support on it is the hold step's fault, refused as the check says."""
    sentence = f"{BOND_SAYS}, clamp the doubler's edges"
    out = bonded(*BOND_LAYUPS, step("bond_walls", BOND_QUOTE, walls=["W1", "W2"], quantities=BOND_VALUES),
                 step("hold", "clamp the doubler's edges", edges=["end-z-high"], walls=["W2"], holds="clamped"), sentence=sentence)
    assert any("bonded on in J1" in r and r.startswith("step 4") for r in out.reasons), out.reasons


# ------------------------------------------------- a library material that gives some strengths and not all (ADR-0171 amendment 17)

PARTLY = "as4-8552s-pw"  # the library's own record: four strengths, and its shear strength only at 0.2 % offset
PARTLY_SAYS = "Lay [0/90]2s of AS4 PW / 8552S on every wall, clamp the end at x = 0, pull the end at x = 200 with 2 kN and solve"


def partly(sentence: str, *more):
    return checked(partly_plan(*more), sentence)


def partly_plan(*more, after=()):
    return plan(step("layup", "Lay [0/90]2s of AS4 PW / 8552S on every wall", walls=["all"], material=PARTLY, layup="[0/90]2s"),
                step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped"),
                step("force", "pull the end at x = 200 with 2 kN", edges=["end-x-high"], value="2", unit="kN", direction="+x"),
                *more, step("solve", "solve"), *after)


@pytest.mark.parametrize("asks", ["What is the maximum stress?", "Where is the max stress in the 0 plies?", "Give the max stress at the hole."])
def test_a_largest_stress_asked_of_it_asks_for_no_strength(asks):
    assert pp.STRENGTH_ASKED.search(asks.lower()) is None
    out = checked(partly_plan(after=(step("answer", asks, question=asks if asks.endswith("?") else "What is the largest stress at the hole?"),)),
                  f"{PARTLY_SAYS}. {asks}")
    assert out.ok and out.question is None and out.steps[0]["line"].endswith("so its plies get no strength ratio")


def test_the_library_says_which_strengths_a_material_gives_when_not_all_and_what_its_source_reports_near_the_missing_one():
    held, near = pp.library_partial(PARTLY)
    assert sorted(held) == ["F1c", "F1t", "F2c", "F2t"] and all(value > 100 for value in held.values()), "in MPa"
    assert list(near) == ["F6"] and "0.2% offset" in near["F6"][0] and "ksi" in near["F6"][0]
    assert pp.library_partial("im7-8552") is None, "a material with all five is the library's ply as it is"


def test_a_layup_of_it_with_no_strength_asked_is_laid_up_and_its_line_says_its_plies_get_no_ratio():
    out = partly(PARTLY_SAYS + ".")
    assert out.ok and out.question is None
    assert out.steps[0]["change"]["material"] == PARTLY and out.steps[0]["line"].endswith("the library gives it no F6, so its plies get no strength ratio")


@pytest.mark.parametrize("asks", ["Does any ply fail?", "What is the lowest strength ratio?", "What is the margin of safety?",
                                  "Is it OK by max stress?", "Run a maximum-stress check.", "Judge it against maximum strain.", "Will it break?"])
def test_a_strength_answer_asked_of_it_is_asked_back_for_the_missing_strength_in_the_servers_words(asks):
    out = checked(partly_plan(after=(step("answer", asks, question=asks if asks.endswith("?") else "What is the largest stress at the hole?"),)),
                  f"{PARTLY_SAYS}. {asks}")
    assert out.ok and out.steps == [] or all(s["tool"] != "layup" for s in out.steps)
    assert out.question.startswith("The library gives AS4 PW / 8552S F1t, F1c, F2t and F2c and no in-plane shear strength F6")
    assert "0.2% offset" in out.question and out.question.endswith("?")


@pytest.mark.parametrize("stated, mpa", [("F6 = 12 ksi", 82.737088), ("Its in-plane shear strength is 80 MPa", 80.0)])
def test_the_missing_strength_stated_completes_the_librarys_set_as_a_material_of_the_setups_own_and_the_setup_is_ready(stated, mpa):
    # (a material step that copies the strength alone, as a model may write one, is no fault: the layup reads it from the sentence)
    alone = step("material", stated, quantities=[{"what": "F6", "text": stated}])
    for more in ((), (alone,)):
        out = partly(f"{PARTLY_SAYS}. Does any ply fail? {stated}", *more)
        assert out.ok and out.question is None, (out.reasons, out.question)
        change = out.steps[0]["change"]
        own = change["completed"]
        assert change["material"] == pp.STATED and own["strengths_MPa"]["F6"] == pytest.approx(mpa, rel=1e-6)
        assert own["strengths_MPa"]["F1t"] == pytest.approx(pp.library_partial(PARTLY)[0]["F1t"]) and own["name"] == "AS4 PW / 8552S with F6 as stated"
        assert PARTLY in own["source"] and "as the sentence states" in out.steps[0]["line"]
        setup, effects = pp.change_part_setup(empty(), pp.changes_of(out.steps))
        assert [m["name"] for m in setup["materials"]] == [own["name"]] and effects[0]["made"][0] == "M1"
        assert {p["material"] for p in setup["regions"][0]["plies"]} == {"M1"}
        assert checker(part_map("skin-panel-surface"), setup)["state"] == "ready"
        again, _ = pp.change_part_setup(setup, pp.changes_of(out.steps))
        assert len(again["materials"]) == 1, "stated again, it takes the place of the one of the same name"


def test_an_adhesives_shear_strength_is_not_the_plys_and_a_strength_given_twice_is_refused():
    assert pp.stated_strengths("The adhesive shear strength is 30 MPa", ["F6"]) == ({}, [])
    found, why = pp.stated_strengths("F6 = 80 MPa, and later the shear strength is 90 MPa", ["F6"])
    assert found == {} and why == ["the sentence gives F6 more than once: 80 MPa and 90 MPa"]
    assert pp.stated_strengths("the shear strength matters here", ["F6"]) == ({}, [])
    # the value before its label, as an answer to the question is often written (ADR-0171 amendment 23)
    assert pp.stated_strengths("Use 70 MPa for the in-plane shear strength (at 5 % strain); keep the library's other strengths.",
                               ["F6"]) == ({"F6": (Decimal("70"), "MPa")}, [])
    assert pp.stated_strengths("take 1.9 GPa as its longitudinal tensile strength", ["F1t"]) == ({"F1t": (Decimal("1.9"), "GPa")}, [])
    assert pp.stated_strengths("12 plies for the in-plane shear strength test", ["F6"]) == ({}, []), "no stress unit"
    assert pp.stated_strengths("30 MPa for the adhesive shear strength", ["F6"]) == ({}, []), "the adhesive's"
