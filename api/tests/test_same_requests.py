"""The requests the MCP server's stand-in and the real-model check's grader count as one (`mcp-server/tests/same_request.py`, ADR-0121)
are one to the API too: each change the stand-in holds, with its numbers written as text or with the file's own unit named, is made by the
API's own code into the same answer, so a client's model that writes "0.8" or "200 mm" is answered as the API would answer it, never
"not in this stand-in". A repair's number written as text is the exception: the repair's API refuses it, and the MCP server's own types
turn it into the number first (`mcp-server/tests/test_same_request.py`). Nothing here needs a solver: the changes are made, not judged."""

import copy
import dataclasses
import importlib.util
import json
import sys
import tomllib
from pathlib import Path

import pytest

from anisotropy_engine.repair import RepairChange, preview_change
from anisotropy_engine.wing.shape_changes import change_wing_shape
from anisotropy_api import repair_shape_tools, shape_tools

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "mcp-server" / "tests" / "fixtures"
REPAIRS = {"example": ROOT / "engine" / "examples" / "example-patch-repair.toml",
           "example-external": ROOT / "engine" / "examples" / "example-external-patch-repair.toml"}


def _rules():
    """same_request.py, loaded by its path (the standard library only): the MCP server's tests are not a package of this project."""
    spec = importlib.util.spec_from_file_location("same_request", ROOT / "mcp-server" / "tests" / "same_request.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


rules = _rules()


def held(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def as_text(change: dict) -> dict:
    """The change with every number written as text, as a client's model may send it ("0.8", "95")."""
    text = lambda value: str(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else value  # noqa: E731
    out = {key: text(value) if key in rules.NUMBERED else value for key, value in change.items()}
    if isinstance(out.get("sizes"), dict):
        out["sizes"] = {key: text(value) for key, value in out["sizes"].items()}
    return out


def with_own_unit(change: dict, unit: str) -> dict | None:
    """The change with the file's own unit named, where it carries a length and names no unit; None where it carries none (a factor, a
    count, a name, a rib by its number, a spar's place as a share of the chord)."""
    if "unit" in change or change.get("size") in rules.SHARES or change.get("size") == "airfoil":
        return None
    lengths = (change.get("action") in ("set", "add") and isinstance(change.get("value"), (int, float))) or "at" in change or "by" in change \
        or isinstance(change.get("sizes"), dict)
    return {**change, "unit": unit} if lengths else None


def variants(changes: list[dict], tool: str, text: bool = True) -> list[list[dict]]:
    """Each way a client may write the same changes: numbers as text, the file's own unit named, or both."""
    named = [with_own_unit(change, rules.OWN_UNIT[tool]) or change for change in changes]
    found = [named] + ([[as_text(change) for change in changes], [as_text(change) for change in named]] if text else [])
    return [v for v in found if v != changes]


def outcome(changed) -> str:
    """What a change made, as the API passes it on: every field of its answer."""
    return json.dumps(dataclasses.asdict(changed) if dataclasses.is_dataclass(changed) else vars(changed), sort_keys=True, default=str)


WING = tomllib.loads((ROOT / "engine" / "examples" / "example-wing.toml").read_text(encoding="utf-8"))
WING_CHANGES = [p["changes"] for p in held("wing-shape.json")["previews"] if p["wing"] == "example"]


@pytest.mark.parametrize("changes", WING_CHANGES, ids=lambda c: json.dumps(c))
def test_a_wing_change_written_another_way_is_the_same_change(changes):
    tool = "preview_wing_shape_change"
    asked = outcome(change_wing_shape(copy.deepcopy(WING), changes))
    for variant in variants(changes, tool):
        assert rules.plain_changes(variant, tool) == rules.plain_changes(changes, tool), variant
        assert outcome(change_wing_shape(copy.deepcopy(WING), variant)) == asked, variant


def test_a_spars_place_with_a_length_unit_is_another_place_and_the_stand_in_keeps_them_apart():
    share = [{"action": "set", "size": "rear_spar", "value": 0.3}]
    length = [{"action": "set", "size": "rear_spar", "value": 0.3, "unit": "m"}]
    assert outcome(change_wing_shape(copy.deepcopy(WING), share)) != outcome(change_wing_shape(copy.deepcopy(WING), length))
    tool = "preview_wing_shape_change"
    assert rules.plain_changes(share, tool) != rules.plain_changes(length, tool)


SHAPE = held("shape-setup.json")
COUPON_CHANGES = [SHAPE["changes"], SHAPE["failing_changes"], SHAPE["refused_changes"]]


@pytest.mark.parametrize("changes", COUPON_CHANGES, ids=lambda c: json.dumps(c))
def test_a_coupon_change_written_another_way_is_the_same_change(changes):
    tool = "preview_shape_change"
    asked = outcome(shape_tools.change_shape(copy.deepcopy(SHAPE["setup"]), changes))
    for variant in variants(changes, tool):
        assert rules.plain_changes(variant, tool) == rules.plain_changes(changes, tool), variant
        assert outcome(shape_tools.change_shape(copy.deepcopy(SHAPE["setup"]), variant)) == asked, variant


def repair(name: str) -> dict:
    return tomllib.loads(REPAIRS[name].read_text(encoding="utf-8"))


REPAIR = held("repair-shape.json")


@pytest.mark.parametrize("preview", REPAIR["previews"], ids=lambda p: f"{p['repair']} {json.dumps(p['changes'])}")
def test_a_repair_shape_change_with_its_files_own_unit_named_is_the_same_change(preview):
    tool = "preview_repair_shape_change"
    asked = outcome(repair_shape_tools.change_repair_shape(repair(preview["repair"]), preview["changes"]))
    for variant in variants(preview["changes"], tool, text=False):
        assert rules.plain_changes(variant, tool) == rules.plain_changes(preview["changes"], tool), variant
        assert outcome(repair_shape_tools.change_repair_shape(repair(preview["repair"]), variant)) == asked, variant


def previewed(name: str, change: dict) -> str:
    """The preview as the MCP tool passes it on (its words and the numbers before and after; the API's echo of the change is not)."""
    try:
        found = preview_change(repair(name), RepairChange(**change))
        return json.dumps({key: found[key] for key in ("words", "before", "after", "units", "repair")}, sort_keys=True, default=str)
    except ValueError as exc:  # the engine's refusal, which the API answers 422 with
        return f"refused: {exc}"


@pytest.mark.parametrize("held_change", REPAIR["changes"] + [{"repair": "example", "change": {"action": "set", "quantity": "step_length", "value": 15}}],
                         ids=lambda c: f"{c['repair']} {json.dumps(c['change'])}")
def test_a_repair_change_with_its_files_own_unit_named_or_left_out_is_the_same_change(held_change):
    tool, change = "preview_repair_change", held_change["change"]
    other = {key: value for key, value in change.items() if key != "unit"} if change.get("unit") == "mm" else with_own_unit(change, "mm")
    if other is None:
        pytest.skip("the change carries no length")
    assert rules.plain_change(other, tool) == rules.plain_change(change, tool)
    assert previewed(held_change["repair"], other) == previewed(held_change["repair"], change)


def test_a_repairs_number_written_as_text_is_refused_by_the_api_so_the_stand_in_rests_on_the_servers_types():
    out = repair_shape_tools.change_repair_shape(repair("example"), [{"action": "set", "size": "step_length", "value": "40"}])
    assert out.refused and "is not a number" in out.refused[0]["reason"]
