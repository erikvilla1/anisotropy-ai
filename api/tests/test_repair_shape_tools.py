"""A stepped patch repair's shape as CAD reads and changes it (ADR-0151): the shape map of a flush repair and of a patch bonded on top,
typed shape changes made every one or none (the engine's own changes of a quantity and of steps where it has them), what the engine's
reading says of the shape, and the routes that read and preview them. Everything runs in process on the engine: no solver is needed.

`mcp-server/tests/fixtures/repair-shape.json` is what the MCP server's tests and its questions are answered with. It is held here to the
API's own answers; to write it again after a change of the answers, run `uv run python tests/test_repair_shape_tools.py` in `api/`."""

import copy
import json
import tomllib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from anisotropy_engine.repair import RepairChange, change_repair, repair_from_dict, repair_report
from anisotropy_api import repair_shape_tools as tools
from anisotropy_api.main import app
from anisotropy_api.planner_kinds import repair_digest
from anisotropy_api.settings import DATABASE_VARIABLE, RECORDING_VARIABLE

from conftest import TEST_URL, needs_test_database

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = {"example": ROOT / "engine" / "examples" / "example-patch-repair.toml",
            "example-external": ROOT / "engine" / "examples" / "example-external-patch-repair.toml"}
BANK = ROOT / "tests" / "assistant-questions" / "cad-repair-shape.json"
STAND_IN = ROOT / "mcp-server" / "tests" / "fixtures" / "repair-shape.json"
MAP, CHANGES = "/v1/repairs/shape-map", "/v1/repairs/shape-changes"
client = TestClient(app, headers={"X-Anisotropy-Actor": "assistant"})  # no lifespan: nothing is recorded here


def example(name: str = "example") -> dict:
    return tomllib.loads(EXAMPLES[name].read_text(encoding="utf-8"))


FLUSH, EXTERNAL = example(), example("example-external")


def by_key(rows: list[dict]) -> dict[str, dict]:
    return {row["key"]: row for row in rows}


def changed(data: dict, *changes: dict) -> tools.RepairShapeChanged:
    return tools.change_repair_shape(data, list(changes))


# ------------------------------------------------------------------------------------------- the shape map

def test_a_flush_repair_is_read_by_its_sizes_its_counts_and_its_cover_plies():
    reading = tools.repair_shape_map(FLUSH)
    sizes = by_key(reading["sizes"])
    assert reading["template"] == "repair" and reading["kind"] == "flush" and reading["units"] == {"system": "mm-MPa", "length": "mm"}
    assert list(sizes) == ["panel_length", "panel_width", "damage", "step_length", "cover_overlap", "bondline"]
    assert {k: s["value"] for k, s in sizes.items()} == {"panel_length": 300.0, "panel_width": 200.0, "damage": 25.0, "step_length": 12.5,
                                                         "cover_overlap": 12.5, "bondline": 0.1}
    assert sizes["damage"]["label"] == "Deepest cut, diameter" and sizes["cover_overlap"]["feature"] == "cover"
    assert all(s["unit"] == "mm" and s["rule"] == "above 0" for s in sizes.values()) and "bondline" in sizes["bondline"]["names"]
    counts = by_key(reading["counts"])
    assert counts["steps"]["value"] == 4 and counts["steps"]["changed_by"] == ["add_steps", "remove_steps", "set_steps", "regroup_steps"]
    assert counts["plies_per_step"]["value"] is None and counts["plies_per_step"]["chosen"]["value"] == 1  # one unless said
    assert [(f["id"], f["on"]) for f in reading["features"]] == [("cover", True), ("strip", False)]
    # the patch's angles are left out of the file: the engine took those of the plies removed, deepest first
    assert reading["plies"]["patch"]["layup"] is None and reading["plies"]["patch"]["chosen"]["layup"] == [90.0, -45.0, 0.0, 45.0]
    assert reading["plies"]["patch"]["material_chosen"].startswith("the laminate's own material")
    assert reading["judged"] == {"state": "pass", "problems": [], "waiting_on": []} and reading["digest"] == repair_digest(FLUSH)


def test_what_the_sizes_work_out_to_is_the_engines_report():
    reading = tools.repair_shape_map(FLUSH)
    repair, load = repair_from_dict(FLUSH)
    sizes = repair_report(repair, "mm-MPa", load)["sizes"]
    worked = {row["key"]: row["value"] for row in reading["worked_out"]}
    assert set(worked) == {"thickness", "depth", "plies_removed", "plies_left", "through", "patch_diameter", "repair_diameter"}
    assert all(worked[key] == pytest.approx(sizes[key], rel=1e-12) for key in worked)
    assert worked["repair_diameter"] == 125.0 and worked["patch_diameter"] == 100.0 and worked["plies_left"] == 4
    assert [s["radius"] for s in reading["steps"]] == [50.0, 37.5, 25.0, 12.5]  # step 1 the widest cut, at the top face
    assert [s["cuts_laminate_plies"] for s in reading["steps"]] == [[8], [7], [6], [5]] and reading["steps"][3]["patch_plies"] == [90.0]
    assert reading["zones"]["patch"] == ["Patch ply 1 (90°)", "Patch ply 2 (-45°)", "Patch ply 3 (0°)", "Patch ply 4 (45°)"]
    assert len(reading["zones"]["laminate"]) == 8 and reading["zones"]["cover"] == ["Cover ply 1 (45°)"]


def test_a_patch_bonded_on_top_has_its_overlap_and_a_strip_to_turn_on():
    reading = tools.repair_shape_map(EXTERNAL)
    sizes = by_key(reading["sizes"])
    assert list(sizes) == ["panel_length", "panel_width", "damage", "step_length", "patch_overlap", "bondline"]
    assert sizes["damage"]["label"] == "Hole diameter" and sizes["patch_overlap"]["value"] == 15.0
    assert [(f["id"], f["on"]) for f in reading["features"]] == [("strip", False)]
    assert by_key(reading["counts"])["plies_per_step"]["value"] == 2 and by_key(reading["counts"])["plies_per_step"]["label"] == "Patch plies in each step"
    worked = {row["key"]: row["value"] for row in reading["worked_out"]}
    assert worked == {"thickness": 1.46304, "patch_thickness": 1.09728, "patch_diameter": 105.0}
    assert [s["radius"] for s in reading["steps"]] == [52.5, 40.0, 27.5] and reading["steps"][0]["patch_plies"] == [0.0, 45.0]  # step 1 on the bondline
    assert reading["plies"]["patch"]["layup"] == [0, 45, -45, 0, 0, 90] and reading["plies"]["patch"]["chosen"] is None


# ------------------------------------------------------------------------------------------- changing the shape

def test_a_size_is_set_scaled_or_added_to_with_the_arithmetic_on_its_line():
    longer = changed(FLUSH, {"action": "scale", "size": "step_length", "factor": 1.2})
    assert longer.ok and longer.done == ["Step length (mm): 12.5 → 15 (12.5 × 1.2)"] and longer.repair["steps"]["length"] == 15.0
    wider = changed(FLUSH, {"action": "add", "size": "damage", "value": 5, "unit": "mm"}, {"action": "set", "size": "panel_length", "value": 400})
    assert wider.done == ["Deepest cut, diameter (mm): 25 → 30 (25 + 5)", "Panel length (mm): 300 → 400"]
    assert wider.repair["damage"]["diameter"] == 30.0 and wider.repair["panel"]["length"] == 400.0
    narrower = changed(EXTERNAL, {"action": "add", "size": "patch_overlap", "value": -2.5})
    assert narrower.done == ["Overlap past the hole (mm): 15 → 12.5 (15 − 2.5)"]
    assert FLUSH == example() and EXTERNAL == example("example-external"), "the description given is never changed"


def test_a_unit_as_written_is_converted_by_the_engine_and_said():
    inches = changed(FLUSH, {"action": "set", "size": "step_length", "value": 0.5, "unit": "in"}, {"action": "add", "size": "panel_width", "value": 2, "unit": "in"})
    assert inches.done == ["Step length (mm): 12.5 → 12.7 (0.5 in as written)", "Panel width (mm): 200 → 250.8 (200 + 50.8; 2 in as written)"]
    # the step length is the engine's own change, converted as the repair's chat converts it (ADR-0136)
    assert inches.repair["steps"] == change_repair(FLUSH, RepairChange(action="set", quantity="step_length", value=0.5, unit="in"))["steps"]
    wrong = changed(FLUSH, {"action": "set", "size": "step_length", "value": 2, "unit": "N/mm"})
    assert not wrong.ok and wrong.refused[0]["reason"].startswith("The unit as written:")


def test_steps_are_changed_by_the_engines_own_changes():
    added = changed(FLUSH, {"action": "add_steps", "count": 2})
    assert added.done == ["Steps: 4 → 6; the patch takes the angles of the plies the new steps cut"]
    assert added.repair == change_repair(FLUSH, RepairChange(action="add_steps", count=2))
    regrouped = changed(FLUSH, {"action": "regroup", "count": 2})
    assert regrouped.done == ["Steps: 4 → 2; plies in each step: 1 → 2 (the same 4 plies)"] and regrouped.repair["steps"] == {"count": 2, "length": 12.5, "plies": 2}
    on_top = changed(EXTERNAL, {"action": "add_steps", "count": 1, "angles": [0, 45]}, {"action": "remove_steps", "count": 2})
    assert on_top.done == ["Steps: 3 → 4; the new plies [0/45] are the patch's shortest, on top", "Steps: 4 → 2; the patch's plies [0/90/0/45] go with them"]
    assert on_top.repair["patch"]["layup"] == [0, 45, -45, 0]
    no_angles = changed(EXTERNAL, {"action": "add_steps", "count": 1})
    assert no_angles.refused == [{"change": 1, "reason": "One new step needs the angles of 2 plies: the patch's plies are listed, from the laminate upward, "
                                                       "and no angle is guessed"}]


def test_a_feature_is_turned_on_with_what_it_needs_and_none_is_chosen():
    off = changed(FLUSH, {"action": "feature", "feature": "cover", "on": False})
    assert off.done == ["Cover plies: on → off"] and "cover" not in off.repair and tools.judged(off.repair).state == "pass"
    on = changed(off.repair, {"action": "feature", "feature": "cover", "on": True, "angles": [45, -45], "sizes": {"cover_overlap": 10}})
    assert on.done == ["Cover plies: off → on, plies [45/−45], 10 mm past the widest cut"] and on.repair["cover"] == {"layup": [45, -45], "overlap": 10.0}
    assert tools.judged(on.repair).state == "pass"
    for missing, words in (({"angles": [45]}, "needs cover_overlap"), ({"sizes": {"cover_overlap": 10}}, "needs their angles")):
        refused = changed(off.repair, {"action": "feature", "feature": "cover", "on": True, **missing})
        assert not refused.ok and words in refused.refused[0]["reason"] and "none is chosen for you" in refused.refused[0]["reason"]
    strip = changed(EXTERNAL, {"action": "feature", "feature": "strip", "on": True})
    assert strip.done == ["Patch outline: round → strip across the panel's width"] and strip.repair["patch"]["shape"] == "strip"
    assert changed(strip.repair, {"action": "feature", "feature": "strip", "on": False}).repair["patch"]["shape"] == "round"


def test_a_flush_repair_is_made_a_strip_cut_straight_across_the_panel_and_round_again():
    # ADR-0131 amendment 4: a flush repair is round unless its [patch] says strip; the file holds no [patch] when nothing is in it
    strip = changed(FLUSH, {"action": "feature", "feature": "strip", "on": True})
    assert strip.done == ["Outline: round → strip cut straight across the panel's width"] and strip.repair["patch"] == {"shape": "strip"}
    assert tools.judged(strip.repair).state == "pass"
    reading = tools.repair_shape_map(strip.repair)
    assert [(f["id"], f["on"]) for f in reading["features"]] == [("cover", True), ("strip", True)]
    assert "straight across the panel's whole width" in {f["id"]: f for f in reading["features"]}["strip"]["detail"]
    labels = {row["key"]: row["label"] for row in reading["worked_out"]}
    assert labels["patch_diameter"] == "Widest cut, along the load" and labels["repair_diameter"].startswith("Repair, along the load")
    round_again = changed(strip.repair, {"action": "feature", "feature": "strip", "on": False})
    assert round_again.done == ["Outline: strip → round"] and round_again.repair == FLUSH
    held = changed({**FLUSH, "patch": {"layup": [90, -45, 0, 45]}}, {"action": "feature", "feature": "strip", "on": True})
    assert held.repair["patch"] == {"layup": [90, -45, 0, 45], "shape": "strip"}
    assert changed(held.repair, {"action": "feature", "feature": "strip", "on": False}).repair["patch"] == {"layup": [90, -45, 0, 45]}
    assert changed(strip.repair, {"action": "feature", "feature": "strip", "on": True}).refused[0]["reason"] == "the repair is already a strip"


@pytest.mark.parametrize(("data", "change", "reason"), [
    (FLUSH, {"action": "set", "size": "steps", "value": 5}, "Steps is a count: change it with add_steps, remove_steps, set_steps, regroup_steps"),
    (FLUSH, {"action": "scale", "size": "plies_per_step", "factor": 2}, "Plies in each step is a count: change it with regroup"),
    (FLUSH, {"action": "set", "size": "thickness", "value": 2}, "thickness is not a size of this repair; its sizes are panel_length, panel_width, "
                                                                "damage, step_length, cover_overlap, bondline"),
    (FLUSH, {"action": "set", "size": "patch_overlap", "value": 5}, "A patch's overlap belongs to a patch bonded on top: a flush patch fills its cut"),
    (EXTERNAL, {"action": "set", "size": "cover_overlap", "value": 5}, "A patch bonded on top has no cover plies: its longest plies are its first step"),
    (FLUSH, {"action": "scale", "size": "step_length", "factor": 1}, "a scale is a factor above 0 other than 1: 1.2 is 20% larger, 0.5 half"),
    (FLUSH, {"action": "add", "size": "step_length", "value": 0}, "0 is not an amount to add: a number other than 0, negative to take away"),
    (FLUSH, {"action": "add", "size": "panel_width", "value": -200}, "Panel width must be above 0; it would be 0 mm"),
    (FLUSH, {"action": "set", "size": "bondline", "value": -1}, "The bondline's thickness must be more than zero, got −1 mm"),
    (EXTERNAL, {"action": "feature", "feature": "cover", "on": True}, "A patch bonded on top has no cover plies: its longest plies are its first step"),
    (FLUSH, {"action": "feature", "feature": "cover", "on": True}, "the cover plies are already there: change their overlap instead"),
    (FLUSH, {"action": "feature", "feature": "slot", "on": True}, "slot is not a feature of this repair; it has cover, strip"),
    (FLUSH, {"action": "feature", "feature": "strip", "on": False}, "the repair is already round"),
    (FLUSH, {"action": "feature", "feature": "cover"}, "a feature is turned on (true) or off (false)"),
    (FLUSH, {"action": "remove_steps", "count": 4}, "The repair has 4 steps: at least one must stay"),
    (FLUSH, {"action": "regroup", "count": 3}, "4 plies cannot be grouped in steps of 3: steps of 1, 2, 4 divide them"),
    (FLUSH, {"action": "add_steps"}, "A change of steps needs a count"),
    (FLUSH, {"action": "stretch"}, "the action must be one of set, scale, add, feature, add_steps, remove_steps, set_steps, regroup, regroup_steps"),
], ids=lambda value: value if isinstance(value, str) else None)
def test_a_change_the_shape_cannot_take_is_refused_in_words(data, change, reason):
    out = changed(data, change)
    assert not out.ok and out.refused == [{"change": 1, "reason": reason}] and out.repair is data


def test_every_change_or_none_and_each_refusal_by_its_place():
    out = changed(FLUSH, {"action": "set", "size": "panel_length", "value": 400}, {"action": "set", "size": "steps", "value": 5},
                  {"action": "add_steps", "count": 1}, {"action": "feature", "feature": "cover", "on": True})
    assert [r["change"] for r in out.refused] == [2, 4] and out.done == [] and out.repair is FLUSH
    assert changed(FLUSH).refused == [{"change": 0, "reason": "no change was given"}]
    assert changed(FLUSH, *([{"action": "add_steps", "count": 1}] * 25)).refused[0]["reason"] == "at most 24 changes at a time; 25 were given"
    assert changed(["not", "a", "repair"], {"action": "add_steps", "count": 1}).refused == [{"change": 0, "reason": "A repair is a table of values"}]


# ------------------------------------------------------------------------------------------- what the engine says of the shape

def test_a_shape_the_engine_cannot_make_is_judged_fail_in_its_words():
    wide = tools.judged(changed(FLUSH, {"action": "set", "size": "step_length", "value": 40}).repair)
    assert wide.as_dict() == {"state": "fail", "problems": [{"item": "The shape", "state": "fail", "message": "The repair is 290 mm across, so the panel "
                                                             "must be longer and wider than that (it is 300 mm by 200 mm)"}], "waiting_on": []}
    thick = tools.judged(changed(FLUSH, {"action": "set", "size": "bondline", "value": 0.2}).repair)
    assert thick.state == "fail" and thick.problems[0]["message"] == "The bondline (0.2 mm) must be thinner than the plies of one step (0.1829 mm)"
    deep = tools.judged(changed(FLUSH, {"action": "set_steps", "count": 9}).repair)
    assert deep.problems[0]["message"] == "9 steps of 1 plies remove 9 plies, and the laminate has 8"
    assert tools.repair_shape_map(changed(FLUSH, {"action": "set_steps", "count": 9}).repair)["worked_out"] is None  # nothing to work out


def test_a_shape_that_waits_on_a_material_or_the_adhesive_is_incomplete_and_still_worked_out():
    typed = copy.deepcopy(FLUSH)
    typed["parent"] = {"name": "", "layup": FLUSH["parent"]["layup"], "ply_thickness": 0.18288}  # the page's material to be typed in full
    judged = tools.judged(typed)
    assert judged.as_dict() == {"state": "incomplete", "problems": [],
                                "waiting_on": [{"item": "The laminate's material", "message": "[parent] is missing: E1, E2, G12, nu12"}]}
    assert {r["key"]: r["value"] for r in tools.repair_shape_map(typed)["worked_out"]}["repair_diameter"] == 125.0  # the shape is the same
    no_modulus = copy.deepcopy(FLUSH)
    del no_modulus["adhesive"]["shear_modulus"]
    assert tools.judged(no_modulus).waiting_on == [{"item": "The adhesive", "message": "[adhesive] is missing: shear_modulus"}]
    no_thickness = copy.deepcopy(typed)
    del no_thickness["parent"]["ply_thickness"]  # a step's height is unknown: the shape cannot be judged, and nothing is worked out
    assert tools.judged(no_thickness).state == "incomplete" and tools.repair_shape_map(no_thickness)["worked_out"] is None
    both = changed(typed, {"action": "set", "size": "step_length", "value": 40}).repair
    assert tools.judged(both).state == "fail" and tools.judged(both).waiting_on == judged.waiting_on


def test_steps_of_their_own_lengths_and_a_cover_of_its_own_material_are_read_and_judged():
    """ADR-0131 amendment 3: the ledges listed from the widest step inward, and cover plies of a material of their own."""
    own = copy.deepcopy(FLUSH)
    own["steps"]["length"] = [15.0, 11.0, 13.0]
    own["cover"].update(name="Typed sheet", E1=70000.0, E2=70000.0, G12=27000.0, nu12=0.3, ply_thickness=0.1)
    reading = tools.repair_shape_map(own)
    step = by_key(reading["sizes"])["step_length"]
    assert step["value"] is None and step["values"] == [15.0, 11.0, 13.0] and step["rule"].startswith("one length above 0 for each ledge")
    assert reading["judged"]["state"] == "pass" and [s["radius"] for s in reading["steps"]] == [51.5, 36.5, 25.5, 12.5]
    assert not any("different lengths" in line for line in reading["cannot_state"])
    assert any(line.startswith("Steps of different lengths are stated as a list of step lengths") for line in reading["notes"])
    for change in ({"action": "scale", "size": "step_length", "factor": 1.2}, {"action": "add", "size": "step_length", "value": 2}):
        assert changed(own, change).refused == [{"change": 1, "reason": tools.OWN_LENGTHS}]  # changes are counted from 1
    assert changed(own, {"action": "add_steps", "count": 1}).refused[0]["reason"].startswith("The steps have lengths of their own")
    one = changed(own, {"action": "set", "size": "step_length", "value": 12})
    assert one.ok and one.repair["steps"]["length"] == 12 and one.done == ["Step length (mm): 15, 11, 13 → 12"]
    untyped = copy.deepcopy(own)
    for key in ("E1", "E2", "G12", "nu12"):
        del untyped["cover"][key]
    judged = tools.judged(untyped)  # the cover's constants wait to be typed; its ply thickness, a size, is kept
    assert judged.state == "incomplete" and judged.waiting_on[0]["item"] == "The cover plies' material" and judged.report is not None


# ------------------------------------------------------------------------------------------- the routes

def test_the_shape_is_read_from_the_page_s_object_or_a_repair_file_s_text_alike():
    by_text = client.post(MAP, json={"toml": EXAMPLES["example"].read_text(encoding="utf-8")})
    by_object = client.post(MAP, json={"repair": FLUSH})
    assert by_text.status_code == 200 and by_text.json() == by_object.json() == json.loads(json.dumps(tools.repair_shape_map(FLUSH)))
    assert client.post(MAP, json={"toml": "units = "}).status_code == 422
    refused = client.post(MAP, json={"repair": {**FLUSH, "units": "furlongs"}})  # the engine's refusal is judged, not refused
    assert refused.status_code == 200 and refused.json()["judged"]["state"] == "fail"


def test_a_change_is_previewed_on_a_copy_and_judged():
    answer = client.post(CHANGES, json={"repair": FLUSH, "changes": [{"action": "scale", "size": "step_length", "factor": 1.2},
                                                                     {"action": "add_steps", "count": 1}]})
    body = answer.json()
    assert answer.status_code == 200 and body["ok"] and body["judged"]["state"] == "pass" and body["digest"] == repair_digest(FLUSH)
    assert body["done"] == ["Step length (mm): 12.5 → 15 (12.5 × 1.2)", "Steps: 4 → 5; the patch takes the angles of the plies the new steps cut"]
    assert body["repair"]["steps"] == {"count": 5, "length": 15.0} and by_key(body["shape"]["counts"])["steps"]["value"] == 5
    refused = client.post(CHANGES, json={"repair": FLUSH, "changes": [{"action": "set", "size": "steps", "value": 5}]}).json()
    assert not refused["ok"] and refused["repair"] == FLUSH and refused["judged"]["state"] == "pass"


def test_the_routes_refuse_a_malformed_change():
    for change in ({"action": "stretch"}, {"action": "set", "size": "x" * 41}, {"action": "set", "value": "12"}, {"action": "add_steps", "count": 0},
                   {"action": "add_steps", "count": 1.5}, {"action": "feature", "sizes": {f"k{i}": 1 for i in range(5)}}):
        assert client.post(CHANGES, json={"repair": FLUSH, "changes": [change]}).status_code == 422, change
    assert client.post(CHANGES, json={"repair": FLUSH, "changes": []}).status_code == 422
    assert client.post(CHANGES, json={"repair": FLUSH, "toml": "units = 'mm-MPa'", "changes": [{"action": "add_steps", "count": 1}]}).status_code == 422
    assert TestClient(app).post(MAP, json={"repair": FLUSH}).status_code == 422  # no actor


@pytest.fixture
def recording(empty_runs, monkeypatch):
    monkeypatch.setenv(RECORDING_VARIABLE, "on")
    monkeypatch.setenv(DATABASE_VARIABLE, TEST_URL)
    with TestClient(app, headers={"X-Anisotropy-Actor": "assistant"}) as recorded:
        yield recorded


@needs_test_database
def test_a_read_and_a_preview_are_recorded_by_the_changes_and_what_the_engine_said(recording):
    read = recording.post(MAP, json={"repair": FLUSH})
    run = recording.get(f"/v1/runs/{read.headers['X-Anisotropy-Run-Id']}").json()
    assert run["actor"] == "assistant" and run["endpoint"] == MAP and run["inputs"]["repair"] == FLUSH and run["response"] == {"kind": "flush", "state": "pass"}
    previewed = recording.post(CHANGES, json={"repair": FLUSH, "changes": [{"action": "set", "size": "step_length", "value": 40}]})
    run = recording.get(f"/v1/runs/{previewed.headers['X-Anisotropy-Run-Id']}").json()
    assert run["endpoint"] == CHANGES and run["inputs"]["changes"] == [{"action": "set", "size": "step_length", "value": 40}]
    assert run["response"] == {"ok": True, "state": "fail", "done": ["Step length (mm): 12.5 → 40"]}
    malformed = recording.post(MAP, json={"toml": "units = "})
    assert recording.get(f"/v1/runs/{malformed.headers['X-Anisotropy-Run-Id']}").json()["status"] == "rejected"


# ------------------------------------------------------------------------------------------- the MCP server's stand-in

def stand_in() -> dict:
    """What the MCP server's stand-in answers: the API's answer to each example's read, to each preview the bank asks of the MCP server,
    and to each change of `POST /v1/repairs/changes` a question takes as well (its `also`: the repair's tool of ADR-0136 fits a change of
    steps, of the step length and of the bondline too), each without the description after, which the tools do not pass on."""
    bank = json.loads(BANK.read_text(encoding="utf-8"))
    text = {name: path.read_text(encoding="utf-8") for name, path in EXAMPLES.items()}
    reads = {name: client.post(MAP, json={"toml": text[name]}).json() for name in EXAMPLES}
    previews, changes = [], []
    for question in bank["questions"]:
        asked = question.get("mcp")
        if not asked:  # a question of the CAD page's own assistant only (ADR-0157)
            continue
        if asked["tool"] == "preview_repair_shape_change":
            body = client.post(CHANGES, json={"toml": text[asked["args"]["repair"]], "changes": asked["args"]["changes"]}).json()
            previews.append({"repair": asked["args"]["repair"], "changes": asked["args"]["changes"], "answer": {k: v for k, v in body.items() if k != "repair"}})
        for also in asked.get("also", []):
            if also["tool"] != "preview_repair_change":
                continue
            change = {key: value for key, value in also["args"].items() if key != "repair"}
            found = client.post("/v1/repairs/changes", json={"toml": text[also["args"]["repair"]], "change": change})
            body = found.json()
            changes.append({"repair": also["args"]["repair"], "change": change, "status": found.status_code,
                            "answer": {k: v for k, v in body.items() if k != "repair"} if isinstance(body, dict) else body})
    return {"note": "The API's own answers (api/tests/test_repair_shape_tools.py holds them to it): each example's shape, each preview "
                    "the question bank cad-repair-shape asks, and each change of /v1/repairs/changes its questions take as well, without "
                    "the description after.", "read": reads, "previews": previews, "changes": changes}


def test_the_mcp_servers_stand_in_holds_the_apis_own_answers():
    assert json.loads(STAND_IN.read_text(encoding="utf-8")) == stand_in(), "write it again: uv run python tests/test_repair_shape_tools.py"


if __name__ == "__main__":
    STAND_IN.write_text(json.dumps(stand_in(), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
