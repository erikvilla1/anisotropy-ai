"""A model's shape as CAD reads and changes it (ADR-0148): the shape map of a coupon and a plate, typed shape changes made every one or
none and compiled into the setup's own row changes, what the setup check says about the shape, and the routes that read, preview and
apply them. The route tests ask the fea package's own setup check through the live solver (`studio_tool.py`, the check alone), so they
need the fea environment; fea/tests/test_studio_tool.py runs that request on the tool itself."""

import json
import shutil
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from anisotropy_api import setup_tools
from anisotropy_api import shape_tools as tools
from anisotropy_api.coupon_jobs import FEA, studio_command
from anisotropy_api.live import LiveSolver
from anisotropy_api.main import SHAPE_UNCHECKED, app
from anisotropy_api.settings import ALL_TESTS_VARIABLE, DATABASE_VARIABLE, RECORDING_VARIABLE

from conftest import TEST_URL, needs_test_database

# A customer's coupon as the tension screen keeps it: the sizes left to the standard and the software.
COUPON = {"form": {"length": "", "width": "", "tab_length": "", "library": "im7-8552", "ply_1": "0", "ply_2": "90", "symmetric": "yes"},
          "plate": {"supports": [], "loads": [], "regions": []}}
PLATE = {"form": {"test": "plate", "units": "mm-MPa", "length": "250", "width": "25", "library": "im7-8552", "ply_1": "45", "ply_2": "0",
                  "ply_3": "-45", "ply_4": "90", "symmetric": "yes", "element_size": "", "date": "2026-12-01"},
         "plate": {"supports": [], "loads": [], "regions": []}}
HELD_PLATE = setup_tools.change_setup(PLATE, [{"action": "hold", "region": "Edge-Bottom", "dofs": [1, 2, 3, 4, 5, 6]},
                                              {"action": "force", "region": "Edge-Top", "sense": "tension", "value": "10", "unit": "kN"}]).content
STANDARD = "ASTM D3039/D3039M-17"
# What the setup check said of COUPON (the `built` the fea package wrote for it, 2026-12-01): the sizes it chose for the blank rows.
CHOSEN = {"state": "blocked", "items": [], "built": [
    {"row": "standard", "value": STANDARD, "reason": "the test's standard"},
    {"row": "length", "value": 250.0, "reason": f"{STANDARD}, Table 2, balanced and symmetric"},
    {"row": "width", "value": 25.0, "reason": f"{STANDARD}, Table 2, balanced and symmetric"},
    {"row": "tab_length", "value": 56.0, "reason": "gripped through emery cloth, with no tab length given; 56 mm is the software's choice"}]}


def with_form(content: dict, **rows: str) -> dict:
    return {**content, "form": {**content["form"], **rows}}


def sizes_of(reading: dict) -> dict[str, dict]:
    return {s["key"]: s for s in reading["sizes"]}


# ------------------------------------------------------------------------------------------- the shape map

def test_a_customers_coupon_is_read_by_its_three_sizes_with_the_sizes_the_package_chose():
    reading = tools.shape_map(COUPON, checklist=CHOSEN)
    sizes = sizes_of(reading)
    assert reading["template"] == "coupon" and list(sizes) == ["length", "width", "tab_length"]
    assert sizes["length"]["value"] is None and sizes["length"]["chosen"] == {"value": 250.0, "reason": f"{STANDARD}, Table 2, balanced and symmetric"}
    assert sizes["length"]["unit"] == "mm" and sizes["length"]["rule"] == "above 0" and sizes["tab_length"]["rule"] == "at least 0"
    assert sizes["width"]["label"] == "Width (mm)" and "wider" in sizes["width"]["names"]
    # a customer's coupon has no tabs to turn on (ADR-0089); a centre hole makes it the open-hole coupon (amendment 9)
    assert [(f["id"], f["on"], f["fixed"]) for f in reading["features"]] == [("hole", False, None)] and reading["zones"] == ["Laminate"]
    assert reading["standard_sizes"]["standard"] == STANDARD
    assert {c["class"]: c["sizes"] for c in reading["standard_sizes"]["classes"]}["balanced and symmetric"] == {"width": 25.0, "length": 250.0}
    assert reading["digest"] == setup_tools.content_digest(COUPON) and "regions" not in reading
    assert tools.shape_map(COUPON)["sizes"][0]["chosen"] is None and tools.shape_map(COUPON)["standard_sizes"] is None  # no check, no choice


def test_a_written_size_is_read_as_written_and_in_the_models_own_units():
    inches = tools.shape_map(with_form(COUPON, units="in-psi", length="10", width="1"), checklist=CHOSEN)
    sizes = sizes_of(inches)
    assert inches["units"] == {"system": "in-psi", "length": "in"}
    assert sizes["length"]["value"] == "10" and sizes["length"]["chosen"] is None and sizes["length"]["label"] == "Length (in)"


def test_a_plate_has_tabs_and_a_hole_to_turn_on_and_its_regions_follow():
    reading = tools.shape_map(PLATE)
    assert [(s["key"], s["value"], s["feature"]) for s in reading["sizes"]] == [
        ("length", "250", None), ("width", "25", None), ("tab_length", None, "tabs"), ("hole_diameter", None, "hole")]
    assert [(f["id"], f["on"], f["needs"]) for f in reading["features"]] == [("tabs", False, ["tab_length"]), ("hole", False, ["hole_diameter"])]
    assert reading["regions"] == ["Edge-Bottom", "Edge-Top", "Edge-Left", "Edge-Right", "Face"]
    changed = tools.change_shape(PLATE, [{"action": "feature", "feature": "hole", "on": True, "sizes": {"hole_diameter": "6"}},
                                         {"action": "feature", "feature": "tabs", "on": True, "sizes": {"tab_length": 40}}])
    assert changed.ok and changed.done == ["Hole diameter (mm): blank → 6", "Tab length (mm): blank → 40"]
    after = tools.shape_map(changed.content)
    assert [(f["id"], f["on"]) for f in after["features"]] == [("tabs", True), ("hole", True)]
    assert {"Hole", "Tab-Bottom", "Tab-Top"} <= set(after["regions"])
    assert "The hole stays at the centre of the part: it moves with the length and the width." in after["notes"]


def test_every_test_offers_a_coupons_tabs_and_dog_bone_and_an_open_hole_coupon_keeps_its_hole():
    unnotched = with_form(COUPON, test="unnotched tension", length="250", width="25")
    reading = tools.shape_map(unnotched, every=True)
    assert [(f["id"], f["on"]) for f in reading["features"]] == [("tabs", False), ("dog_bone", False)]
    assert "narrow_width" in sizes_of(reading) and sizes_of(reading)["tab_bevel"]["unit"] == "deg"
    tabbed = tools.change_shape(unnotched, [{"action": "feature", "feature": "tabs", "on": True, "sizes": {"tab_thickness": 1.5, "tab_bevel": 7},
                                             "unit": "mm"}], every=True)
    assert tabbed.ok and tabbed.done == ["Tab thickness (mm): blank → 1.5", "Tab bevel angle (deg): blank → 7"]  # the unit is the thickness's
    assert tools.shape_map(tabbed.content, every=True)["zones"] == ["Laminate", *tools.TAB_PART_NAMES]
    untabbed = tools.change_shape(tabbed.content, [{"action": "feature", "feature": "tabs", "on": False}], every=True)
    assert untabbed.ok and [r["key"] for r in untabbed.rows] == ["tab_thickness", "tab_bevel"]
    named = tools.change_shape(with_form(tabbed.content, tab_material="G10"), [{"action": "feature", "feature": "tabs", "on": False}], every=True)
    assert named.refused == [{"change": 1, "reason": "the tabs' material is written on the page: clear Tab material there first, then turn the tabs off"}]
    holed = tools.shape_map(with_form(unnotched, test="open-hole tension"), every=True)
    assert [(f["id"], bool(f["fixed"])) for f in holed["features"]] == [("tabs", False), ("hole", True)]
    off = tools.change_shape(with_form(unnotched, test="open-hole tension", hole_diameter="6"), [{"action": "feature", "feature": "hole", "on": False}],
                             every=True)
    assert off.refused == [{"change": 1, "reason": "an open-hole tension coupon always has its hole: choose another test for a coupon without one"}]


def test_a_bending_strip_is_said_to_rest_on_supports_not_to_be_gripped():
    """A strip on two supports has no grips or tabs (ADR-0089 amendment 10): CAD's note says what holds it, and that the span is FEA's."""
    gripped = "A grip holds one tab length at each end of the coupon; the gauge section is what is left between them."
    for test, noses in (("three-point bending", "the loading nose pushes"), ("four-point bending", "two loading noses push")):
        notes = tools.shape_map(with_form(COUPON, test=test, length="50", width="10"))["notes"]
        assert gripped not in notes
        assert f"The strip rests on two supports a span apart and {noses} it down between them; the span is set in FEA, under Boundary " \
               "conditions." in notes
    assert gripped in tools.shape_map(with_form(COUPON, test="unnotched tension"))["notes"]


def test_a_customers_tension_coupon_becomes_the_open_hole_coupon_with_a_hole_and_the_tension_coupon_again_without_it():
    """Offered since ADR-0089 amendment 9: with the list closed, a centre hole added in CAD makes a tension coupon the open-hole coupon,
    under no standard, its size the one the standard chose written so the part keeps it; the open-hole coupon is read by the tension
    screen's three sizes and its hole, which a set changes; taken off, the hole leaves the tension coupon. The test is no row a change
    sets, so it is switched by the hole alone, and said first."""
    holed = tools.change_shape(COUPON, [{"action": "feature", "feature": "hole", "on": True, "sizes": {"hole_diameter": "6"}, "unit": "mm"}],
                               checklist=CHOSEN)
    assert holed.ok and holed.done == ["Test: unnotched tension → open-hole tension", "Standard: the software's choice → none",
                                       "Length (mm): blank → 250", "Width (mm): blank → 25", "Tab length (mm): blank → 56", "Hole diameter (mm): blank → 6"]
    assert [r["key"] for r in holed.rows][:2] == ["test", "standard"]
    form = holed.content["form"]
    assert [form[k] for k in ("test", "standard", "length", "width", "tab_length", "hole_diameter")] == ["open-hole tension", "none", "250", "25", "56", "6"]
    reading = tools.shape_map(holed.content)
    assert list(sizes_of(reading)) == ["length", "width", "tab_length", "hole_diameter"] and sizes_of(reading)["hole_diameter"]["feature"] == "hole"
    assert [(f["id"], f["on"], f["fixed"]) for f in reading["features"]] == [("hole", True, None)]
    bigger = tools.change_shape(holed.content, [{"action": "set", "size": "hole_diameter", "value": 8, "unit": "mm"}])
    assert bigger.ok and bigger.done == ["Hole diameter (mm): 6 → 8"]
    off = tools.change_shape(holed.content, [{"action": "feature", "feature": "hole", "on": False}])
    assert off.ok and off.done == ["Test: open-hole tension → unnotched tension", "Hole diameter (mm): 6 → blank"]
    assert off.content["form"]["test"] == "unnotched tension" and off.content["form"]["length"] == "250"  # its size stays as written
    assert tools.shape_map(off.content)["features"] == [{"id": "hole", "title": "Hole", "on": False, "sizes": ["hole_diameter"],
                                                          "needs": ["hole_diameter"], "fixed": None}]
    # a founder's view keeps the hole the open-hole test's own: the test is picked on the Test row there
    assert tools.change_shape(COUPON, [{"action": "feature", "feature": "hole", "on": True, "sizes": {"hole_diameter": "6"}}], every=True).refused


# ------------------------------------------------------------------------------------------- changing the shape

def test_a_size_is_set_scaled_or_added_to_with_the_arithmetic_on_its_line():
    changed = tools.change_shape(PLATE, [{"action": "scale", "size": "length", "factor": 1.2}, {"action": "set", "size": "width", "value": "30"},
                                         {"action": "add", "size": "width", "value": -5}, {"action": "add", "size": "length", "value": "0.5"}])
    assert changed.ok, changed.refused
    assert changed.done == ["Length (mm): 250 → 300 (250 × 1.2)", "Width (mm): 25 → 30", "Width (mm): 30 → 25 (30 − 5)",
                            "Length (mm): 300 → 300.5 (300 + 0.5)"]
    assert changed.rows == [{"action": "row", "key": "length", "value": "300"}, {"action": "row", "key": "width", "value": "30"},
                            {"action": "row", "key": "width", "value": "25"}, {"action": "row", "key": "length", "value": "300.5"}]
    assert changed.content["form"]["length"] == "300.5" and changed.content["form"]["width"] == "25"
    assert PLATE["form"]["length"] == "250"  # the setup given is never changed in place
    thirds = tools.change_shape(PLATE, [{"action": "scale", "size": "width", "factor": "0.333333333333333333"}])
    assert thirds.content["form"]["width"] == "8.33333333333"  # twelve significant figures, as the page writes a value


def test_a_relative_change_of_a_blank_row_starts_from_the_size_the_package_chose():
    longer = tools.change_shape(COUPON, [{"action": "scale", "size": "length", "factor": 1.2}], checklist=CHOSEN)
    assert longer.ok and longer.done == ["Length (mm): blank → 300 (the chosen 250 × 1.2)"]
    blind = tools.change_shape(COUPON, [{"action": "add", "size": "length", "value": 10}])
    assert blind.refused == [{"change": 1, "reason": "Length (mm) is not set yet: set it to a number first"}]


def test_units_of_either_system_are_converted_and_a_size_from_the_other_says_what_was_given():
    metres = tools.change_shape(PLATE, [{"action": "add", "size": "length", "value": 0.02, "unit": "m"}])
    assert metres.ok and metres.content["form"]["length"] == "270"
    inches = tools.change_shape(PLATE, [{"action": "set", "size": "width", "value": 1, "unit": "in"}])  # ADR-0061 amendment 2
    assert inches.ok and inches.content["form"]["width"] == "25.4" and inches.done == ["Width (mm): 25 → 25.4 (1 in as given)"]
    bevel = tools.change_shape(with_form(COUPON, test="unnotched tension"), [{"action": "feature", "feature": "tabs", "on": True,
                                                                              "sizes": {"tab_thickness": 1.5, "tab_bevel": 7}, "unit": "rad"}], every=True)
    assert not bevel.ok  # rad is no unit of a thickness in millimetres


def test_a_feature_needs_its_sizes_and_none_is_chosen_for_you():
    bare = tools.change_shape(PLATE, [{"action": "feature", "feature": "hole", "on": True}])
    assert bare.refused == [{"change": 1, "reason": "turning on the hole needs hole_diameter, each with a value; none is chosen for you"}]
    wrong = tools.change_shape(PLATE, [{"action": "feature", "feature": "hole", "on": True, "sizes": {"hole_diameter": "6", "depth": 2}}])
    assert wrong.refused == [{"change": 1, "reason": "depth is not a size of the hole"}]
    again = tools.change_shape(with_form(PLATE, hole_diameter="6"), [{"action": "feature", "feature": "hole", "on": True, "sizes": {"hole_diameter": 8}}])
    assert again.refused == [{"change": 1, "reason": "the hole is already there: change its sizes instead"}]
    holed = with_form(PLATE, hole_diameter="6", hole_ring="8")
    off = tools.change_shape(holed, [{"action": "feature", "feature": "hole", "on": False}])
    assert off.ok and [r["key"] for r in off.rows] == ["hole_diameter", "hole_ring"]  # the hole's mesh row goes with it
    nothing = tools.change_shape(PLATE, [{"action": "feature", "feature": "tabs", "on": True, "sizes": {"tab_length": 0}}])
    assert nothing.refused == [{"change": 1, "reason": "those sizes leave the tabs off"}]
    tabs = tools.change_shape(COUPON, [{"action": "feature", "feature": "tabs", "on": True, "sizes": {"tab_thickness": 1.5}}])
    assert tabs.refused == [{"change": 1, "reason": "tabs is not a feature of this coupon; it has hole"}]  # its centre hole (ADR-0089 am. 9)


@pytest.mark.parametrize(("change", "reason"), [
    ({"action": "set", "size": "width", "value": -3}, "Width (mm) must be above 0; it would be -3"),
    ({"action": "add", "size": "width", "value": -25}, "Width (mm) must be above 0; it would be 0"),
    ({"action": "scale", "size": "length", "factor": 1}, "a scale is a factor above 0 other than 1: 1.2 is 20% larger, 0.5 half"),
    ({"action": "add", "size": "length", "value": 0}, "0 is not an amount to add: a number other than 0, negative to take away"),
    ({"action": "set", "size": "thickness", "value": 2}, "thickness is not a size of this plate; its sizes are length, width, tab_length, hole_diameter"),
    ({"action": "set", "size": "length", "value": "long"}, "long is not a number"),
    ({"action": "stretch", "size": "length"}, "the action must be one of set, scale, add, feature"),
])
def test_a_change_the_shape_cannot_take_is_refused_in_words(change, reason):
    changed = tools.change_shape(PLATE, [{"action": "set", "size": "length", "value": 300}, change])
    assert changed.refused == [{"change": 2, "reason": reason}]
    assert changed.content == PLATE and changed.done == [] and changed.rows == []  # one refused change makes none


def test_no_changes_too_many_or_none_that_changes_anything_are_refused():
    assert tools.change_shape(PLATE, []).refused == [{"change": 0, "reason": "no change was given"}]
    assert "at most 24" in tools.change_shape(PLATE, [{"action": "set", "size": "length", "value": 1}] * 25).refused[0]["reason"]
    assert tools.change_shape(PLATE, [{"action": "feature", "feature": "hole", "on": False}]).refused == [
        {"change": 1, "reason": "the hole is already off"}]


# ------------------------------------------------------------------------------------------- what the check says

def test_the_shape_is_judged_by_the_check_items_that_name_a_size_row():
    geometry = {"id": "geometry", "label": "Geometry defined", "state": "pass", "rows": [], "message": ""}
    material = {"id": "material", "label": "Material defined", "state": "missing", "rows": ["Library material"], "message": "choose a material"}
    long_tabs = {"id": "geometry", "label": "Geometry defined", "state": "fail", "rows": ["Length (mm)", "Tab length (mm)"],
                 "message": "the two tabs, 400 mm, must be shorter than the length, 250 mm"}
    narrow = {"id": "mesh", "label": "Mesh quality acceptable", "state": "warn", "rows": ["Width (mm)"], "message": "a narrow strip"}
    no_ccx = {"id": "solver", "label": "Reference solver ready", "state": "fail", "rows": [], "message": "CalculiX not found"}
    failed = tools.judged({"items": [material, long_tabs, narrow, no_ccx]}, COUPON)
    assert failed["state"] == "fail" and [p["item"] for p in failed["problems"]] == ["Geometry defined", "Mesh quality acceptable"]
    assert failed["waiting_on"] == [{"item": "Material defined", "message": "choose a material"}]  # this machine's CalculiX is not the part's
    assert tools.judged({"items": [geometry, narrow, no_ccx]}, COUPON)["state"] == "warn"
    assert tools.judged({"items": [geometry, no_ccx]}, COUPON) == {"state": "pass", "problems": [], "waiting_on": []}
    pending = tools.judged({"items": [{**geometry, "state": "pending"}, material]}, COUPON)
    assert pending["state"] == "incomplete" and pending["problems"] == []  # nothing wrong with the sizes, but the part was not built yet
    assert tools.judged(None, COUPON) == {"state": "unchecked", "problems": [], "waiting_on": []}


# ------------------------------------------------------------------------------------------- the routes, with the fea package's check

needs_fea = pytest.mark.skipif(shutil.which("uv") is None or not (FEA / ".venv").is_dir(),
                               reason="no fea environment here, which `uv run --project fea` would build")
client = TestClient(app, headers={"X-Anisotropy-Actor": "assistant"})  # no lifespan: nothing is recorded


@pytest.fixture(scope="module")
def warm_check(tmp_path_factory):
    live = LiveSolver(studio_command(), tmp_path_factory.mktemp("shape") / "live", 1, timeout_s=120.0, wait_s=120.0)
    yield live
    live.close()


@pytest.fixture
def checked(warm_check, monkeypatch):
    monkeypatch.setenv(RECORDING_VARIABLE, "off")
    monkeypatch.setattr(app.state, "live", warm_check, raising=False)
    monkeypatch.setattr(app.state, "settings", None, raising=False)
    monkeypatch.delenv(ALL_TESTS_VARIABLE, raising=False)  # a customer: the tension screen's sizes
    return client


@needs_fea
def test_the_shape_is_read_with_the_sizes_the_package_chose(checked):
    read = checked.post("/v1/workspace/shape", json={"content": COUPON})
    assert read.status_code == 200, read.text
    body = read.json()
    sizes = sizes_of(body)
    assert sizes["length"]["chosen"]["value"] == 250.0 and sizes["width"]["chosen"]["value"] == 25.0 and sizes["tab_length"]["chosen"]["value"] > 0
    assert body["standard_sizes"]["standard"] == STANDARD and body["judged"] == {"state": "pass", "problems": [], "waiting_on": []}


@needs_fea
def test_a_change_is_previewed_and_a_part_that_cannot_be_drawn_is_judged_so(checked):
    longer = checked.post("/v1/workspace/shape-changes", json={"content": COUPON, "changes": [{"action": "scale", "size": "length", "factor": 1.2}]})
    body = longer.json()
    assert longer.status_code == 200 and body["ok"] and body["done"] == ["Length (mm): blank → 300 (the chosen 250 × 1.2)"]
    assert body["rows"] == [{"action": "row", "key": "length", "value": "300"}] and body["digest"] == setup_tools.content_digest(COUPON)
    assert sizes_of(body["shape"])["length"]["value"] == "300" and body["judged"]["state"] == "pass" and body["project"] is None
    long_tabs = checked.post("/v1/workspace/shape-changes", json={"content": COUPON, "changes": [{"action": "set", "size": "tab_length", "value": 200}]}).json()
    assert long_tabs["ok"] and long_tabs["judged"]["state"] == "fail"
    assert long_tabs["judged"]["problems"][0]["rows"] == ["Length (mm)", "Tab length (mm)"]
    assert "must be shorter than the length" in long_tabs["judged"]["problems"][0]["message"]
    refused = checked.post("/v1/workspace/shape-changes", json={"content": COUPON, "changes": [{"action": "set", "size": "width", "value": 0}]}).json()
    assert not refused["ok"] and refused["content"] == COUPON and refused["judged"]["state"] == "unchecked"


@needs_fea
def test_a_plate_is_judged_in_full_once_it_is_held_and_loaded(checked):
    """A plate's whole part is built only once it is held and loaded (FEA's rows): until then its shape is incomplete, never a pass."""
    holed = [{"action": "feature", "feature": "hole", "on": True, "sizes": {"hole_diameter": 6}}]
    unheld = checked.post("/v1/workspace/shape-changes", json={"content": PLATE, "changes": holed}).json()
    assert unheld["ok"] and unheld["judged"]["state"] == "incomplete" and unheld["judged"]["problems"] == []
    assert [w["item"] for w in unheld["judged"]["waiting_on"]] == ["Constraints defined"]
    tabbed = checked.post("/v1/workspace/shape-changes", json={"content": HELD_PLATE, "changes": [
        {"action": "feature", "feature": "tabs", "on": True, "sizes": {"tab_length": 40}}]}).json()
    assert tabbed["judged"]["state"] in ("pass", "warn") and {"Tab-Bottom", "Tab-Top"} <= set(tabbed["shape"]["regions"])
    held = checked.post("/v1/workspace/shape-changes", json={"content": HELD_PLATE, "changes": holed}).json()
    # a hole is meshed by Gmsh, which CI's api job does not install: there the plate is built only up to its mesh
    assert held["judged"]["state"] in ("pass", "warn", "incomplete") and held["judged"]["problems"] == [] and "Hole" in held["shape"]["regions"]
    long_tabs = checked.post("/v1/workspace/shape-changes", json={"content": HELD_PLATE, "changes": [
        {"action": "feature", "feature": "tabs", "on": True, "sizes": {"tab_length": 130}}]}).json()
    assert long_tabs["judged"]["state"] == "fail" and long_tabs["judged"]["problems"][0]["rows"] == ["Length (mm)", "Tab length (mm)"]


@needs_fea
def test_the_check_is_asked_of_the_tool_once_without_warm_workers(tmp_path, monkeypatch):
    monkeypatch.setattr(app.state, "live", LiveSolver(studio_command(), tmp_path / "live", 0, timeout_s=120.0, wait_s=120.0), raising=False)
    monkeypatch.setattr(app.state, "settings", None, raising=False)
    body = client.post("/v1/workspace/shape", json={"content": COUPON}).json()
    assert sizes_of(body)["length"]["chosen"]["value"] == 250.0
    assert not any((tmp_path / "live").iterdir()), "each check's folder is removed"


@needs_fea
def test_the_mcp_servers_stand_in_holds_the_apis_own_answers(checked):
    """`mcp-server/tests/fixtures/shape-setup.json` is what the MCP server's tests and its questions are answered with; it must be what the
    API answers, with the fea package's own check."""
    held = json.loads((Path(__file__).resolve().parents[2] / "mcp-server" / "tests" / "fixtures" / "shape-setup.json").read_text(encoding="utf-8"))
    assert checked.post("/v1/workspace/shape", json={"content": held["setup"]}).json() == held["read"]
    for changes, answer in (("changes", "preview"), ("failing_changes", "failing"), ("refused_changes", "refused")):
        assert checked.post("/v1/workspace/shape-changes", json={"content": held["setup"], "changes": held[changes]}).json() == held[answer], changes
    assert checked.post("/v1/workspace/shape", json={"content": held["bending"]["setup"]}).json() == held["bending"]["read"]


def test_without_the_check_a_preview_says_unchecked_and_names_no_folder(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(app.state, "live", LiveSolver(None, tmp_path / "live", 0), raising=False)
    monkeypatch.setattr(app.state, "settings", None, raising=False)
    body = client.post("/v1/workspace/shape-changes", json={"content": PLATE, "changes": [{"action": "set", "size": "width", "value": 30}]}).json()
    assert body["ok"] and body["judged"]["state"] == "unchecked" and body["content"]["form"]["width"] == "30"
    assert "the shape was not checked" in capsys.readouterr().out


def test_the_routes_refuse_a_malformed_change():
    for change in ({"action": "stretch", "size": "length"}, {"action": "set", "size": "x" * 41}, {"action": "set", "sizes": {f"k{i}": 1 for i in range(9)}}):
        assert client.post("/v1/workspace/shape-changes", json={"content": PLATE, "changes": [change]}).status_code == 422
    assert client.post("/v1/workspace/shape-changes", json={"content": PLATE, "changes": []}).status_code == 422
    assert TestClient(app).post("/v1/workspace/shape", json={"content": PLATE}).status_code == 422  # no actor


# ------------------------------------------------------------------------------------------- a kept project

@pytest.fixture
def recording(empty_runs, warm_check, monkeypatch):
    monkeypatch.setenv(RECORDING_VARIABLE, "on")
    monkeypatch.setenv(DATABASE_VARIABLE, TEST_URL)
    with TestClient(app, headers={"X-Anisotropy-Actor": "studio"}) as kept:
        own = app.state.live  # the startup's solver, which the shutdown closes: the module's warm one stays open for the next test
        app.state.live = warm_check
        try:
            yield kept
        finally:
            app.state.live = own


def project(client: TestClient, content: dict, kind: str = "fea") -> str:
    pid = str(uuid.uuid4())
    made = client.put(f"/v1/projects/{pid}", json={"kind": kind, "name": "Coupon from CAD", "content": content})
    assert made.status_code == 201, made.text
    return pid


@needs_fea
@needs_test_database
def test_a_shape_change_is_previewed_then_applied_and_kept_as_a_version(recording):
    pid = project(recording, COUPON)
    changes = [{"action": "scale", "size": "length", "factor": 1.2}]
    preview = recording.post(f"/v1/projects/{pid}/shape-changes", json={"changes": changes})
    assert preview.status_code == 200 and preview.json()["version"] is None
    run = recording.get(f"/v1/runs/{preview.headers['X-Anisotropy-Run-Id']}").json()
    assert run["inputs"] == {"setup_sha256": setup_tools.content_digest(COUPON), "changes": changes} and run["response"]["state"] == "pass"
    assert recording.get(f"/v1/projects/{pid}").json()["content"] == COUPON  # a preview keeps nothing
    applied = recording.post(f"/v1/projects/{pid}/shape-changes", json={"changes": changes, "apply": True, "base": preview.json()["digest"]})
    assert applied.status_code == 200, applied.text
    body = applied.json()
    assert body["project"]["content"]["form"]["length"] == "300"
    assert (body["version"]["n"], body["version"]["by"], body["version"]["why"]) == (1, "assistant", "Shape changed in CAD")
    assert body["version"]["changes"] == ["Length (mm): blank → 300 (the chosen 250 × 1.2)"]
    again = recording.post(f"/v1/projects/{pid}/shape-changes", json={"changes": changes, "apply": True, "base": preview.json()["digest"]})
    assert again.status_code == 409 and "changed since" in again.json()["detail"]


@needs_fea
@needs_test_database
def test_a_part_that_cannot_be_drawn_is_never_kept(recording, tmp_path):
    pid = project(recording, COUPON)
    base = setup_tools.content_digest(COUPON)
    long_tabs = recording.post(f"/v1/projects/{pid}/shape-changes", json={"changes": [{"action": "set", "size": "tab_length", "value": 200}],
                                                                          "apply": True, "base": base})
    assert long_tabs.status_code == 422 and long_tabs.json()["detail"].startswith("the part cannot be drawn as changed: ")
    refused = recording.post(f"/v1/projects/{pid}/shape-changes", json={"changes": [{"action": "set", "size": "width", "value": -1}], "apply": True,
                                                                        "base": base})
    assert refused.status_code == 422 and refused.json()["detail"] == "change 1: Width (mm) must be above 0; it would be -1"
    unbased = recording.post(f"/v1/projects/{pid}/shape-changes", json={"changes": [{"action": "set", "size": "width", "value": 20}], "apply": True})
    assert unbased.status_code == 422 and "base" in unbased.json()["detail"]
    app.state.live = LiveSolver(None, tmp_path / "live", 0)
    unchecked = recording.post(f"/v1/projects/{pid}/shape-changes", json={"changes": [{"action": "set", "size": "width", "value": 20}], "apply": True,
                                                                          "base": base})
    assert unchecked.status_code == 503 and unchecked.json()["detail"] == SHAPE_UNCHECKED
    assert recording.get(f"/v1/projects/{pid}/versions").json() == [] and recording.get(f"/v1/projects/{pid}").json()["content"] == COUPON
    laminate = project(recording, {"draft": {"system": "SI"}}, kind="laminate")
    assert recording.post(f"/v1/projects/{laminate}/shape-changes", json={"changes": [{"action": "set", "size": "width", "value": 20}]}).status_code == 422


def test_the_check_request_is_named_in_the_tools_own_serve_docs():
    """The API asks the warm worker for `"check": true`; the tool must say it takes that request (fea/tools/studio_tool.py)."""
    studio = (Path(__file__).resolve().parents[2] / "fea" / "tools" / "studio_tool.py").read_text(encoding="utf-8")
    assert '"check": true' in studio and 'request.get("check") is True' in studio
