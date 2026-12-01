"""The plate kind (ADR-0054): supports and loads over named regions. A plate stated as the unnotched coupon reproduces it exactly; the
pressure plate reproduces the Navier case; the spec refuses what it must by name; the values file carries the lists; the checklist judges
the rigid-body motions."""

import json
import math

import numpy as np
import pytest

from anisotropy_fea import paths
from anisotropy_fea.abaqus_reader import read_deck
from anisotropy_fea.cases import load_case
from anisotropy_fea.explain import explanation
from anisotropy_fea.fields import run_answer
from anisotropy_fea.checks import rigid_modes_left, setup_checklist
from anisotropy_fea.femodel import build_model, consistent_area_loads
from anisotropy_fea.intake import FORM_VERSION, IntakeError, check_form, read_values, spec_from_values, values_of_spec
from anisotropy_fea.intake import designation_for
from anisotropy_fea.kernel import solve_deck
from anisotropy_fea.membrane import solve_membrane
from anisotropy_fea.mesher import structured_rectangle
from anisotropy_fea.results import ShellSolution
from anisotropy_fea.spec import SpecError, load_spec, parse_spec, plate_regions, to_si
from anisotropy_fea.write_abaqus import write_abaqus
from anisotropy_fea.write_calculix import write_calculix

UNT = (paths.CHECKS / "unnotched-im7-8552" / "unnotched-im7-8552-nodal.toml").read_text(encoding="utf-8")
PRESSURE = paths.CHECKS / "plate-pressure-isotropic" / "plate-pressure-isotropic.toml"
PLATE_VALUES = paths.ROOT / "tests" / "fixtures" / "studio-plate" / "values.json"


def unt_as_plate() -> str:
    text = UNT.replace('kind = "unnotched_tension"', 'kind = "plate"').replace('designation = "IM7-UNT-L1"', 'designation = "IM7-PLT-L1"')
    text = text.replace("IM7-UNT-L1, unnotched tension:", "IM7-PLT-L1, plate:")
    text = text.replace('[grips]\nkind = "nodal"\nregion = "tabs"     # the whole tab is gripped, as in the team\'s decks\n', "")
    return text.replace('[loading]\ncontrol = "displacement"\nvalue = 1.0\n',
                        '[[supports]]\nregion = "Tab-Bottom"\ndofs = [1, 2, 3, 4, 5, 6]\n[[supports]]\nregion = "Tab-Top"\ndofs = [1, 3, 4, 5, 6]\n'
                        '[[supports]]\nregion = "Tab-Top"\ndofs = [2]\nvalue = 1.0\n')


def test_the_unnotched_coupon_stated_as_a_plate_reproduces_it_exactly(tmp_path):
    spec = to_si(parse_spec(unt_as_plate(), "plate-unt.toml"))
    model = build_model(spec)
    assert model.plate and not model.bending and model.support_sets == ("Tab-Bottom", "Tab-Top") and not model.loads and not model.pressures
    assert {b.target for b in model.boundaries} == {"Tab-Bottom", "Tab-Top"} and any(b.value == pytest.approx(1e-3) and b.dof_first == 2 for b in model.boundaries)
    deck_path = tmp_path / "plate.inp"
    deck_path.write_text(write_abaqus(model), encoding="utf-8")
    ours = solve_deck(read_deck(deck_path, spec.units))
    reference_deck = read_deck(paths.CHECKS / "unnotched-im7-8552" / "decks" / "unnotched-im7-8552-nodal-abaqus.inp", "mm-MPa")
    reference = solve_membrane(reference_deck)
    assert not isinstance(ours, ShellSolution)  # nothing acts out of the plane: the membrane kernel, as for the coupon
    assert ours.displacement == pytest.approx(reference.displacement, rel=1e-12, abs=1e-15)
    assert ours.section_force == pytest.approx(reference.section_force, rel=1e-12, abs=1e-6)
    assert ours.reaction_of(read_deck(deck_path, spec.units).nsets["Tab-Top"]) == pytest.approx(reference.reaction_of(reference_deck.nsets["Grip-Top"]), rel=1e-12)
    # the CalculiX twin writes without couplings to replace
    twin = build_model(spec.model_copy(update={"mesh": spec.mesh.model_copy(update={"element_order": 2})}))
    assert "*NODE PRINT, NSET=Tab-Top, TOTALS=YES" in write_calculix(twin)


def test_the_pressure_plate_reproduces_the_navier_case_and_both_decks_state_the_pressure_along_the_normal(tmp_path):
    spec = load_spec(PRESSURE)
    model = build_model(spec)
    assert model.plate and model.bending and model.pressures[0].elset == "Face" and model.pressures[0].value == pytest.approx(-0.01e6)
    assert set(model.node_sets) >= {"Edge-Bottom", "Edge-Top", "Edge-Left", "Edge-Right", "Corner-Origin", "Corner-X", "Face"}
    assert model.node_sets["Corner-Origin"].size == 1 and model.element_sets["Corner-Origin"].size == 0  # a corner box holds one node and no centroid
    assert model.element_sets["Face"].size == 256 and model.node_sets["Face"].size == 289
    deck_text = write_abaqus(model)
    assert "*Dload\nFace, P, 0.01" in deck_text  # the spec's -0.01 MPa, toward +z: Abaqus's P on a shell element is positive along the normal (ADR-0053 amendment 1)
    deck_path = tmp_path / "plate.inp"
    deck_path.write_text(deck_text, encoding="utf-8")
    deck = read_deck(deck_path, spec.units)
    solution = solve_deck(deck)
    assert isinstance(solution, ShellSolution)
    case = load_case(paths.CASES / "plate-ss-isotropic-uniform-pressure-navier.toml")
    centre = model.probe_nodes["centre"]
    assert solution.displacement[centre, 2] * 1e3 == pytest.approx(0.633254568, rel=1e-6)  # the case's own kernel value on this mesh
    assert solution.displacement[centre, 2] * 1e3 == pytest.approx(case["expected"]["w"]["Plate-1.145"][0], rel=case["expected"]["tolerance"])
    assert solution.total_reaction[2] == pytest.approx(-100.0, rel=1e-10)  # the 100 N of pressure toward +z are carried by the supports
    ccx = write_calculix(build_model(spec.model_copy(update={"mesh": spec.mesh.model_copy(update={"element_order": 2})})))
    assert "*DLOAD\nFace, P, 0.01" in ccx and "with the opposite sign" in ccx  # the CalculiX pressure pushes along the normal too (the conventions file)


def test_consistent_area_loads_sum_to_the_total_and_follow_the_area():
    mesh = structured_rectangle(10.0, 20.0, 2, 4)
    loads = consistent_area_loads(mesh, np.arange(mesh.element_count), 3, 80.0, instance="I")
    assert sum(load.value for load in loads) == pytest.approx(80.0)
    by_node = {load.target: load.value for load in loads}
    assert by_node["I.1"] == pytest.approx(80.0 / 32) and by_node["I.8"] == pytest.approx(80.0 / 8)  # a corner node: one quarter; an interior node: four quarters
    eight = structured_rectangle(10.0, 20.0, 2, 4, order=2)
    loads8 = consistent_area_loads(eight, np.arange(eight.element_count), 3, 80.0, instance="I")
    assert sum(load.value for load in loads8) == pytest.approx(80.0) and any(load.value < 0 for load in loads8)  # serendipity corners pull


@pytest.mark.parametrize("old, new, message", [
    ('region = "Edge-Left"\ndofs = [3, 4]', 'region = "Edge-Nowhere"\ndofs = [3, 4]', "region 'Edge-Nowhere' is not one of"),
    ('region = "Face"\npressure = -0.01', 'region = "Edge-Left"\npressure = -0.01', "a pressure acts on an area region"),
    ('region = "Face"\npressure = -0.01', 'region = "Face"\npressure = -0.01\ndof = 3\ntotal = 5.0', "not both and not neither"),
    ('dofs = [1, 2]', 'dofs = [1, 2]\nvalue = 0.5', "a nonzero value needs exactly one dof"),
    ('name = "Corner-X"', 'name = "Edge-Top"', "not a name a region may take"),
    ("[[loads]]\n", "[loading]\ncontrol = \"force\"\nvalue = 1.0\n[[loads]]\n", "takes no \\[grips\\] or \\[loading\\] table"),
    ('x1 = 0.1\ny0 = 0.0\ny1 = 0.1\n[[regions]]', 'x1 = 0.1\ny0 = 0.0\ny1 = 0.1\n[[regions]]\nname = "Corner-Origin"\nx0 = 1.0\nx1 = 2.0\ny0 = 1.0\ny1 = 2.0\n[[regions]]', "every name must be unique"),
])
def test_a_plate_is_refused_by_name(old, new, message):
    text = PRESSURE.read_text(encoding="utf-8")
    assert old in text
    with pytest.raises(SpecError, match=message):
        parse_spec(text.replace(old, new, 1))


def plate_with_a_hole(tab_length: str = "") -> str:
    """The pressure plate, 100 by 100 mm, with a 20 mm hole at its middle whose ringed square reaches 20 mm from the centre, so it begins
    at y = 30. The workspace states a plate with no tab length; `tab_length` adds the line a spec file may carry."""
    text = PRESSURE.read_text(encoding="utf-8")
    geometry, mesh = "width = 100.0\n", 'mesher = "structured"\nelement_order = 1\nnx = 16\nny = 16\n'
    assert geometry in text and mesh in text
    text = text.replace(geometry, geometry + "hole_diameter = 20.0\n" + tab_length, 1)
    return text.replace(mesh, 'mesher = "gmsh"\nelement_order = 1\nelement_size = 5.0\n\n[mesh.hole]\ncircumferential = 32\nradial_layers = 4\n'
                              'ring_ratio = 2.0\ngrowth = 1.2\n', 1)


def test_a_plate_with_a_hole_and_no_tab_length_passes_the_check_and_tabs_that_reach_the_hole_are_refused_in_the_same_words():
    """The refusal's sentence prints the tab length, and it was built before the condition was judged: a plate that states none, as
    every plate set up in the workspace does, stopped on the formatting (a TypeError) and never reached the check."""
    spec = parse_spec(plate_with_a_hole())
    assert spec.geometry.tab_length is None and spec.geometry.hole_diameter == 20.0 and "Hole" in plate_regions(spec)
    assert parse_spec(plate_with_a_hole("tab_length = 0.0\n")).geometry.tab_length == 0.0  # no tabs, stated: as before
    assert parse_spec(plate_with_a_hole("tab_length = 25.0\n")).geometry.tab_length == 25.0  # tabs that end before the square: as before
    # where the refusal applies it reads as it did, on a plate and on the open-hole coupon
    with pytest.raises(SpecError) as plate:
        parse_spec(plate_with_a_hole("tab_length = 35.0\n"))
    assert str(plate.value).endswith("the tabs (tab_length 35) must end before the inner square around the hole begins at y = 30")
    open_hole = paths.spec_path("open-hole-im7-8552").read_text(encoding="utf-8")
    assert "tab_length = 50.0" in open_hole
    with pytest.raises(SpecError) as coupon:
        parse_spec(open_hole.replace("tab_length = 50.0", "tab_length = 145.0", 1))
    assert str(coupon.value).endswith("the tabs (tab_length 145) must end before the inner square around the hole begins at y = 144")


def test_a_coupon_kind_refuses_the_plate_lists_and_a_plate_names_its_regions():
    with pytest.raises(SpecError, match="belong to the plate kind only"):
        parse_spec(UNT.replace("[probes]", '[[supports]]\nregion = "Edge-Left"\ndofs = [1]\n[probes]', 1))
    spec = parse_spec(PRESSURE.read_text(encoding="utf-8"))
    assert plate_regions(spec) == ("Edge-Bottom", "Edge-Top", "Edge-Left", "Edge-Right", "Face", "Corner-Origin", "Corner-X")
    tabs = parse_spec(unt_as_plate())
    assert "Tab-Bottom" in plate_regions(tabs) and "Hole" not in plate_regions(tabs)


def test_the_checklist_judges_the_rigid_body_motions_of_a_plate(tmp_path):
    form = read_values(PLATE_VALUES)
    checklist, model, _ = setup_checklist(form, tmp_path / "root", ccx=lambda: None, tectonic=lambda: None)
    items = {item.id: item for item in checklist.items}
    assert items["constraints"].state == "pass" and "no rigid-body motion is left" in items["constraints"].message
    assert items["load"].state == "pass" and "pressure of -0.01 MPa on Face" in items["load"].message
    assert items["laminate"].state == "pass" and items["laminate"].message.endswith("symmetric, so stretching and bending do not couple")
    assert "kernel" not in items["laminate"].message  # the machinery stays out of the words (ADR-0091 amendment 2)
    assert rigid_modes_left(model) == ("", "")
    # drop the corner pins: the plate can slide and turn in its plane
    data = json.loads(PLATE_VALUES.read_text(encoding="utf-8"))
    data["supports"] = [s for s in data["supports"] if not s["region"].startswith("Corner")]
    loose = tmp_path / "loose.json"
    loose.write_text(json.dumps(data), encoding="utf-8")
    checklist, _, _ = setup_checklist(read_values(loose), tmp_path / "root", ccx=lambda: None, tectonic=lambda: None)
    items = {item.id: item for item in checklist.items}
    assert items["constraints"].state == "fail" and "translate along x, translate along y, turn about z" in items["constraints"].message
    assert items["constraints"].rows == ("Supports",)
    # hold only one edge against z: the plate can still tilt about the other axis
    data["supports"] = [{"region": "Edge-Left", "dofs": [1, 2, 3]}]
    loose.write_text(json.dumps(data), encoding="utf-8")
    checklist, _, _ = setup_checklist(read_values(loose), tmp_path / "root", ccx=lambda: None, tectonic=lambda: None)
    items = {item.id: item for item in checklist.items}
    assert items["constraints"].state == "fail" and "out of its plane" in items["constraints"].message and "tilt about y" in items["constraints"].message


def test_the_values_file_carries_the_lists_and_reads_back(tmp_path):
    form = read_values(PLATE_VALUES)
    assert set(form.lists) == {"supports", "loads", "regions"} and len(form.lists["supports"]) == 6
    values = check_form(form)
    assert values.kind == "plate" and values.control == "" and values.value is None and len(values.supports) == 6 and values.loads == [{"region": "Face", "pressure": -0.01}]
    spec = spec_from_values(values, designation_for(values, tmp_path / "none"), "values.json")
    assert spec.kind == "plate" and len(spec.supports) == 6 and spec.loads[0].pressure == pytest.approx(-0.01e6) and spec.loading is None
    back = values_of_spec(spec)
    assert back["supports"][0] == {"region": "Edge-Left", "dofs": [3, 4], "value": 0.0} and back["loads"] == [{"region": "Face", "pressure": -0.01}]
    assert back["regions"][1] == {"name": "Corner-X", "x0": 99.9, "x1": 100.0, "y0": 0.0, "y1": 0.1} and "control" not in back


@pytest.mark.parametrize("change, message", [
    ({"supports": []}, "Supports: required for a plate"),
    ({"supports": [{"region": "Edge-Nowhere", "dofs": [3]}]}, "Supports: entry 1 names region 'Edge-Nowhere'"),
    ({"supports": [{"region": "Edge-Left", "dofs": [0]}]}, "needs dofs as a list of distinct numbers from 1 to 6"),
    ({"supports": [{"region": "Edge-Left", "dofs": [1, 2], "value": 0.5}]}, "moves, so it needs exactly one dof"),
    ({"loads": [{"region": "Face", "pressure": "ten"}]}, "has a pressure that is not a number"),
    ({"loads": [{"region": "Edge-Left", "dof": 7, "total": 5.0}]}, "needs dof from 1 to 5"),
    ({"loads": [], "supports": [{"region": "Edge-Left", "dofs": [1, 2, 3]}]}, "Loads: a plate needs a load, or a support that moves"),
    ({"regions": [{"name": "B", "x0": 0.0}]}, "Regions: entry 1 needs name, x0, x1, y0, y1"),
    ({"test": "unnotched tension", "tab_length": 0.0, "control": "displacement", "value": 1.0}, "Supports, Loads and Regions: belong to a plate only"),
])
def test_the_plate_lists_are_refused_by_name(tmp_path, change, message):
    data = {**json.loads(PLATE_VALUES.read_text(encoding="utf-8")), **change}
    path = tmp_path / "values.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(IntakeError, match=message):
        check_form(read_values(path))


def test_a_values_file_without_lists_is_still_the_form(tmp_path):
    data = json.loads(PLATE_VALUES.read_text(encoding="utf-8"))
    data["supports"] = "Edge-Left"
    path = tmp_path / "values.json"
    path.write_text(json.dumps({**data, "form_version": FORM_VERSION}), encoding="utf-8")
    with pytest.raises(IntakeError, match="supports must be a list of objects"):
        read_values(path)


# ---------------------------------------------------------------------------------- a plate read away from its held corners (ADR-0108 amendment 2)

PULLED_PLATE = {"form_version": FORM_VERSION, "test": "plate", "library": "im7-8552", "angles": [45, 0, -45, 90], "symmetric": "yes", "length": 250,
                "width": 25, "units": "mm-MPa", "filled_by": "a test", "date": "2026-11-26", "size_from": "a test", "element_size": 4.2, "G13": 4688.43,
                "G23": 2987.73, "criteria": "all", "supports": [{"region": "Edge-Bottom", "dofs": [1, 2, 3, 4, 5, 6]}],
                "loads": [{"region": "Edge-Top", "dof": 2, "total": 10000}]}


def plate_deck(tmp_path, **changes):
    """The pulled strip's values with `changes`, as a deck and its linear solve."""
    path = tmp_path / "values.json"
    path.write_text(json.dumps({**PULLED_PLATE, **changes}), encoding="utf-8")
    values = check_form(read_values(path))
    spec = spec_from_values(values, designation_for(values, tmp_path / "none"), "values.json")
    deck_path = tmp_path / "plate.inp"
    deck_path.write_text(write_abaqus(build_model(spec)), encoding="utf-8")
    deck = read_deck(deck_path, spec.units)
    return deck, solve_deck(deck)


def solved_plate(tmp_path, **changes):
    from anisotropy_fea.fields import field_data, held_corners
    deck, solution = plate_deck(tmp_path, **changes)
    return held_corners(deck, solution), field_data(deck, solution, "mm-MPa")


def test_a_plate_clamped_at_one_end_is_read_away_from_the_two_corners_where_the_clamp_meets_a_free_edge(tmp_path):
    corners, data = solved_plate(tmp_path)
    assert sorted(map(tuple, corners["points"])) == [(0.0, 0.0), (0.025, 0.0)]  # SI: the clamped end's two corners, not the loaded end's
    assert corners["stand_off"] == pytest.approx(0.25 * 0.025) and corners["of"] == "width"
    s = data["summary"]
    assert s["gauge_reading"] is None and s["held_corners"]["corners"] == [[0.0, 0.0], [25.0, 0.0]] and s["held_corners"]["stand_off"] == pytest.approx(6.25)
    assert s["held_corners"]["elements"] + s["held_corners"]["left_out"] == data["mesh"]["element_count"]
    verdict = s["verdict"]
    assert verdict["basis"] == "away" and verdict["earliest"] == s["earliest_away"] and verdict["factor"] == s["fpf_away"][verdict["earliest"]]["factor"]
    # the whole model's earliest failure is at a clamped corner, earlier than the answer, and reported apart
    whole = s["fpf"][s["earliest"]]
    assert whole["near_corner"] and whole["factor"] < verdict["factor"]
    assert verdict["outside_earlier"]["near_corner"] and verdict["outside_earlier"]["factor"] == whole["factor"]
    assert all(not f["near_corner"] for f in s["fpf_away"].values()) and s["ply_extremes"]["basis"] == "away"
    assert all(min(math.dist(f["xy"], c) for c in s["held_corners"]["corners"]) >= 6.25 for f in s["fpf_away"].values())
    assert s["working"]["basis"] == "away"
    sentences = explanation(s, {"designation": "IM7-PLT-L1", "test": "plate"}, "mm-MPa", data["labels"])["sentences"]
    assert any("in the plate away from its held corners" in t for t in sentences)
    assert any("beside a held corner, where a held edge meets a free one" in t for t in sentences)
    assert any(t.startswith("The plate is read at least 6.25 mm from each held corner, a quarter of its width") for t in sentences)
    assert run_answer(s)["basis"] == "away" and run_answer(s)["factor"] == verdict["factor"]


def test_two_held_edges_that_meet_hold_their_corner_together_and_a_plate_held_all_round_is_read_whole(tmp_path):
    meeting = [{"region": "Edge-Bottom", "dofs": [1, 2, 3, 4, 5, 6]}, {"region": "Edge-Left", "dofs": [1, 2, 3, 4, 5, 6]}]
    assert ends_of(tmp_path, supports=meeting) == [(0.0, 250.0), (25.0, 0.0)]  # the left edge's top end and the bottom edge's right end
    # the pull runs along the clamped left edge, so this plate is read whole (ADR-0108 amendment 4): no corner is set apart
    assert solved_plate(tmp_path, supports=meeting)[0] is None
    # held the same way on all four edges, a plate has no end to a held run: read whole, as before
    none, data = solved_plate(tmp_path, supports=[{"region": edge, "dofs": [1, 2, 3]} for edge in ("Edge-Bottom", "Edge-Top", "Edge-Left", "Edge-Right")],
                              loads=[{"region": "Face", "pressure": 0.01}])
    assert none is None and data["summary"]["held_corners"] is None and data["summary"]["fpf_away"] == {}
    assert data["summary"]["verdict"]["basis"] == "whole" and data["summary"]["verdict"]["outside_earlier"] is None
    # nor has a plate held in its plane at single points only, to stop it sliding (the public plate under pressure)
    values = check_form(read_values(PLATE_VALUES))
    spec = spec_from_values(values, designation_for(values, tmp_path / "none"), "values.json")
    deck_path = tmp_path / "points.inp"
    deck_path.write_text(write_abaqus(build_model(spec)), encoding="utf-8")
    deck = read_deck(deck_path, spec.units)
    from anisotropy_fea.fields import held_corners
    assert held_corners(deck, solve_deck(deck)) is None


def test_a_plate_with_a_gauge_section_keeps_the_gauge_rule(tmp_path):
    spec = to_si(parse_spec(unt_as_plate(), "plate-unt.toml"))
    deck_path = tmp_path / "plate.inp"
    deck_path.write_text(write_abaqus(build_model(spec)), encoding="utf-8")
    deck = read_deck(deck_path, spec.units)
    from anisotropy_fea.fields import field_data, held_corners
    solution = solve_deck(deck)
    assert held_corners(deck, solution) is None  # its tabs bound a gauge section, read a quarter width from the tabs (ADR-0108)
    summary = field_data(deck, solution, "mm-MPa")["summary"]
    assert summary["held_corners"] is None and summary["verdict"]["basis"] == "gauge"


# ---------------------------------------------------------------------------------- a symmetry plane is no held corner (ADR-0108 amendment 4)

CLAMPED = [1, 2, 3, 4, 5, 6]
X_SYMMETRY, Y_SYMMETRY = [1, 5, 6], [2, 4, 6]  # the plane x = 0 and the plane y = 0, as a finite element program names XSYMM and YSYMM


def test_a_quarter_model_cut_at_two_symmetry_planes_gives_the_full_plates_answer(tmp_path):
    """A 200 mm square [0/90]s plate clamped all round under 0.03 MPa, and its quarter with a symmetry plane on its left and bottom edges:
    one plate, one answer. A clamped edge that meets a symmetry plane goes on clamped across it, and two symmetry planes that meet are
    the plate's middle: neither is a point where the stress has no finite value, so neither is set apart."""
    square = {"length": 200, "width": 200, "angles": [0, 90], "loads": [{"region": "Face", "pressure": 0.03}]}
    _, full = solved_plate(tmp_path, **square, element_size=12.5, supports=[{"region": f"Edge-{side}", "dofs": CLAMPED} for side in ("Bottom", "Top", "Left", "Right")])
    cut_at_two_planes = {**square, "length": 100, "width": 100, "element_size": 12.5,
                         "supports": [{"region": "Edge-Right", "dofs": CLAMPED}, {"region": "Edge-Top", "dofs": CLAMPED},
                                      {"region": "Edge-Left", "dofs": X_SYMMETRY}, {"region": "Edge-Bottom", "dofs": Y_SYMMETRY}]}
    # no held run ends anywhere on the quarter, whatever loads it: the pressure alone would keep the corner rule away from this plate
    assert ends_of(tmp_path, **cut_at_two_planes) == []
    corners, quarter = solved_plate(tmp_path, **cut_at_two_planes)
    whole, cut = full["summary"], quarter["summary"]
    assert corners is None and cut["held_corners"] is None and cut["fpf_away"] == {}
    assert whole["verdict"]["basis"] == cut["verdict"]["basis"] == "whole" and cut["verdict"]["outside_earlier"] is None
    assert cut["verdict"]["earliest"] == whole["verdict"]["earliest"]
    assert cut["verdict"]["factor"] == pytest.approx(whole["verdict"]["factor"], rel=1e-9)  # 0.8143 on this mesh, at the middle of a clamped edge
    for criterion, entry in whole["fpf"].items():
        assert cut["fpf"][criterion]["factor"] == pytest.approx(entry["factor"], rel=1e-9) and (cut["fpf"][criterion]["ply"], cut["fpf"][criterion]["face"]) == (entry["ply"], entry["face"])


def test_a_strip_cut_at_its_symmetry_plane_has_one_held_corner_where_the_clamp_meets_the_free_edge(tmp_path):
    """The pulled strip's right half, a symmetry plane on its left edge: the clamped end ends at the free right edge only. The corner on
    the symmetry plane is the middle of the whole strip's clamped end, and the plane's own far end is held across the plane alone."""
    corners, data = solved_plate(tmp_path, width=12.5, angles=[0, 90], element_size=1.25, loads=[{"region": "Edge-Top", "dof": 2, "total": 5000}],
                                 supports=[{"region": "Edge-Bottom", "dofs": CLAMPED}, {"region": "Edge-Left", "dofs": X_SYMMETRY}])
    assert [tuple(point) for point in corners["points"]] == [(0.0125, 0.0)]
    assert data["summary"]["held_corners"]["corners"] == [[12.5, 0.0]] and data["summary"]["verdict"]["basis"] == "away"
    whole = data["summary"]["fpf"][data["summary"]["earliest"]]
    assert whole["near_corner"] and math.dist(whole["xy"], [12.5, 0.0]) < 1.25  # the whole model's first failure is in the element at that corner


# ------------------------------------------- the corner rule is for a plate pulled in its plane, square to its clamped edge (ADR-0108 amendment 4)

TWO_ENDS = [{"region": "Edge-Bottom", "dofs": CLAMPED}, {"region": "Edge-Top", "dofs": CLAMPED}]
BOTTOM = {"region": "Edge-Bottom", "dofs": CLAMPED}
SQUARE = {"length": 200, "width": 200, "element_size": 12.5}
LEAVES_ITS_PLANE = {
    "a pressure on a plate clamped along two opposite edges": {**SQUARE, "supports": TWO_ENDS, "loads": [{"region": "Face", "pressure": 0.03}]},
    "a pressure on a plate clamped along one edge": {**SQUARE, "supports": [{"region": "Edge-Left", "dofs": CLAMPED}], "loads": [{"region": "Face", "pressure": 0.003}]},
    "a force along z": {"loads": [{"region": "Edge-Top", "dof": 3, "total": 2}]},
    "a support moved along z": {"supports": [BOTTOM, {"region": "Edge-Top", "dofs": [3], "value": 5.0}], "loads": []},
    "a moment": {"loads": [{"region": "Edge-Top", "dof": 4, "total": 100}]},
    "a set rotation": {"supports": [BOTTOM, {"region": "Edge-Top", "dofs": [4], "value": 0.05}], "loads": []},
    "a pull on a layup that is not symmetric, which bends as it stretches": {"angles": [0, 90, 0, 90], "symmetric": "no"},
}
NOT_A_SQUARE_PULL = {
    "pushed along its clamped edge": {"loads": [{"region": "Edge-Top", "dof": 1, "total": 200}]},
    "its far edge moved along its clamped edge": {"supports": [BOTTOM, {"region": "Edge-Top", "dofs": [1], "value": 0.5}], "loads": []},
    "pulled and pushed at once": {"loads": [{"region": "Edge-Top", "dof": 2, "total": 10000}, {"region": "Edge-Top", "dof": 1, "total": 200}]},
    "pulled along one side, off its middle": {"loads": [{"region": "Edge-Right", "dof": 2, "total": 10000}]},
    "pulled over half its far edge": {"regions": [{"name": "Half", "x0": 0.0, "x1": 12.5, "y0": 245.0, "y1": 250.0}], "loads": [{"region": "Half", "dof": 2, "total": 5000}]},
    "clamped along two edges that meet, the pull along one of them": {"supports": [BOTTOM, {"region": "Edge-Left", "dofs": CLAMPED}]},
}


def ends_of(tmp_path, **changes):
    """Where the plate's held runs end, as (x, y) in mm, whatever loads it."""
    from anisotropy_fea.fields import held_runs
    path = tmp_path / "ends.json"
    path.write_text(json.dumps({**PULLED_PLATE, **changes}), encoding="utf-8")
    values = check_form(read_values(path))
    spec = spec_from_values(values, designation_for(values, tmp_path / "none"), "values.json")
    deck_path = tmp_path / "ends.inp"
    deck_path.write_text(write_abaqus(build_model(spec)), encoding="utf-8")
    deck = read_deck(deck_path, spec.units)
    mesh = solve_deck(deck).mesh
    return sorted((round(float(mesh.xy[node, 0]) * 1e3, 9), round(float(mesh.xy[node, 1]) * 1e3, 9)) for node, _ in held_runs(deck, mesh)[1])


@pytest.mark.parametrize("case", [*LEAVES_ITS_PLANE, *NOT_A_SQUARE_PULL])
def test_a_plate_that_bends_or_is_not_pulled_square_to_its_clamped_edge_keeps_the_whole_model_reading(tmp_path, case):
    """Each plate has a clamped edge that ends at a free one, and each keeps the reading it had before the corner rule: over the whole
    model, the element at the clamped edge in it. Where a plate bends, the largest stress is on the clamped edge and settles with the
    mesh; where it is pushed along the clamped edge or pulled off its middle, the largest stress of the plate is at the corner the rule
    would set apart. Nothing is reported apart, and nothing is said to grow with the mesh. The first failure, in an element with a node
    on the clamped edge, is said to be at a held edge, where the stress changes as the mesh is refined (amendment 5): true of a value
    that settles and of one that does not."""
    changes = {**LEAVES_ITS_PLANE, **NOT_A_SQUARE_PULL}[case]
    corners, data = solved_plate(tmp_path, **changes)
    assert ends_of(tmp_path, **changes)  # a clamped edge does end at a free one here: it is the loading that keeps the rule away
    s = data["summary"]
    assert corners is None and s["held_corners"] is None and s["fpf_away"] == {} and s["earliest_away"] is None and data["mesh"]["away_elements"] is None
    assert s["verdict"]["basis"] == "whole" and s["verdict"]["outside_earlier"] is None
    assert s["verdict"]["factor"] == min(f["factor"] for f in s["fpf"].values()) and not any(f["near_corner"] for f in s["fpf"].values())
    assert s["ply_extremes"]["basis"] == s["working"]["basis"] == "whole" and run_answer(s)["basis"] == "whole"
    words = " ".join(explanation(s, {"designation": "IM7-PLT-L1", "test": "plate"}, "mm-MPa", data["labels"])["sentences"])
    assert "in the whole model" in words and "held corner" not in words and "reported apart" not in words
    assert "grow" not in words and "grip" not in words and "tab line" not in words
    first = s["fpf"][s["earliest"]]
    assert first["touches_held"] is True and first["place"] == "at a held edge"
    assert words.count("mesh is refined") == words.count(HELD_EDGE_SENTENCE) == sum(f["touches_held"] for f in s["fpf"].values())


def test_the_plate_clamped_along_two_opposite_edges_under_pressure_reads_the_element_on_its_clamped_edge(tmp_path):
    """The review's plate: the whole model's first failure is on the clamped edge, some way in from the free edge and not in the corner
    element, and it is the answer. The reading away from the corners, which this plate had for a while, was about a quarter under it."""
    _, data = solved_plate(tmp_path, **LEAVES_ITS_PLANE["a pressure on a plate clamped along two opposite edges"])
    s = data["summary"]
    first = s["fpf"]["tsai_hill"]
    assert s["verdict"]["earliest"] == "tsai_hill" and s["verdict"]["factor"] == first["factor"]
    assert first["index"] == pytest.approx(0.4085, abs=5e-5)  # 16 elements a side; 0.3256, 0.4085, 0.4864, 0.5226, 0.5416, 0.5511 on 8 to 200
    x, y = first["xy"]
    assert min(y, 200 - y) == pytest.approx(6.25) and min(x, 200 - x) == pytest.approx(18.75)  # the row on a clamped edge, the second element in


@pytest.mark.parametrize("case, corners", [
    ("pulled by a force", [[0.0, 0.0], [25.0, 0.0]]),
    ("pulled by its far edge, moved along the pull and free across it", [[0.0, 0.0], [25.0, 0.0]]),
    ("pulled by its far edge, moved along the pull and held across it", [[0.0, 0.0], [25.0, 0.0], [0.0, 250.0], [25.0, 250.0]]),
])
def test_a_plate_pulled_square_to_its_clamped_edge_and_through_its_middle_is_read_away_from_its_held_corners(tmp_path, case, corners):
    """The rule's own plate, three ways. A far edge moved along the pull and free across it ends at the free edges as a symmetry plane
    does, and is no held corner; held across the pull as well, it is a clamped edge, and its two ends are."""
    moved = {"region": "Edge-Top", "dofs": [2], "value": 0.5}
    changes = {"pulled by a force": {}, "pulled by its far edge, moved along the pull and free across it": {"supports": [BOTTOM, moved], "loads": []},
               "pulled by its far edge, moved along the pull and held across it": {"supports": [BOTTOM, moved, {"region": "Edge-Top", "dofs": [1, 3, 4, 5, 6]}], "loads": []}}[case]
    found, data = solved_plate(tmp_path, **changes)
    s = data["summary"]
    assert s["held_corners"]["corners"] == corners and s["verdict"]["basis"] == "away"
    assert [list(point) for point in ends_of(tmp_path, **changes)] == sorted(corners)
    assert all(not f["near_corner"] and min(math.dist(f["xy"], c) for c in corners) >= 6.25 for f in s["fpf_away"].values())
    outside = s["verdict"]["outside_earlier"]
    assert outside["near_corner"] and outside["factor"] < s["verdict"]["factor"]


# ------------------------------------------------------------------ a plate with tab regions and no grips is still a plate (ADR-0108 amendment 4)

def test_a_plate_with_tab_regions_that_is_clamped_along_one_edge_is_read_away_from_its_held_corners(tmp_path):
    """A tab length gives a plate two tab regions and a `Gauge` element set between them. Held along its bottom edge and pulled at its
    top, it has no grips and so no gauge section to read: it is the pulled strip, and is read as the pulled strip is. Before, the
    `Gauge` set alone kept the corner rule away, and the answer was the clamped corner's and fell with every finer mesh."""
    read = []
    for size in (5, 2.5):
        corners, data = solved_plate(tmp_path, tab_length=50, element_size=size)
        s = data["summary"]
        assert "Gauge" in data["mesh"]["element_sets"] and s["gauge_reading"] is None and s["fpf_gauge"] == {} and data["mesh"]["gauge_elements"] is None
        assert s["held_corners"]["corners"] == [[0.0, 0.0], [25.0, 0.0]] and s["verdict"]["basis"] == "away"
        assert s["verdict"]["outside_earlier"]["near_corner"] and corners["stand_off"] == pytest.approx(0.00625)
        read.append((s["verdict"]["factor"], s["fpf"][s["earliest"]]["factor"]))
    (away, whole), (away_finer, whole_finer) = read
    assert away == pytest.approx(1.6738, abs=5e-5) and abs(away_finer / away - 1) < 0.002  # settled: 1.6738, 1.6755, 1.6751 on 5, 2.5 and 1.25 mm
    assert whole_finer < 0.93 * whole  # the clamped corner's own, 1.644 and 1.502 here, 1.324 on 1.25 mm


def test_a_plate_held_over_one_tab_region_keeps_the_whole_model_reading(tmp_path):
    """Held over the whole of one tab region, the held region ends on the plate's two sides, along the pull, where the rule is not shown
    (a tab line of a plate with one grip): it is read whole. A known limit of the rule, pinned here so that it is changed on purpose."""
    corners, data = solved_plate(tmp_path, tab_length=50, element_size=5, supports=[{"region": "Tab-Bottom", "dofs": CLAMPED}])
    assert ends_of(tmp_path, tab_length=50, element_size=5, supports=[{"region": "Tab-Bottom", "dofs": CLAMPED}]) == [(0.0, 50.0), (25.0, 50.0)]
    assert corners is None and data["summary"]["verdict"]["basis"] == "whole" and data["summary"]["gauge_reading"] is None


# ---------------------------------------------------------------------------- a plate with no grips is not described with grips (ADR-0108 amendment 4)

GRIP_WORDS = ("grip", "tab line", "gripped tab")


TAB_PLATE_HELD_AT_ITS_EDGES = {"tab_length": 50, "element_size": 2.5}  # tab regions and a Gauge set, held along its end edges, not over its tabs


@pytest.mark.parametrize("case", ["clamped along two opposite edges under pressure", "clamped at one end, the far edge moved along the pull",
                                  "a quarter model with two symmetry planes", "with tab regions, clamped along its end edges, the far one moved along the pull",
                                  "with tab regions, clamped along its end edges, under pressure"])
def test_a_plate_held_along_its_edges_has_no_grips_in_its_result_or_its_sentences(tmp_path, case):
    """A plate held in y along its bottom and its top edge was taken for a coupon between two grips: its first failure was "at the edge
    of a gripped tab", to be read "as first damage at the grip", its reaction was "at the top grip" and a place was so many mm "from
    the nearer tab line". A plate has grips only where it has a gauge section between two held tab regions. A plate with tab regions
    held along its end edges, not over its tabs, has none either (ADR-0108 amendment 5): it was read in a gauge section between two
    "grips" that were its end edges, said "the top grip carries" its reaction, and under pressure called the whole model's first
    failure on its clamped edge "the clamped edge of a grip, where the stress grows as the mesh is refined"."""
    moved_far_edge = [BOTTOM, {"region": "Edge-Top", "dofs": [2], "value": 0.5}]
    changes = {"clamped along two opposite edges under pressure": LEAVES_ITS_PLANE["a pressure on a plate clamped along two opposite edges"],
               "clamped at one end, the far edge moved along the pull": {"supports": moved_far_edge, "loads": []},
               "a quarter model with two symmetry planes": {"length": 100, "width": 100, "element_size": 6.25, "angles": [0, 90], "loads": [{"region": "Face", "pressure": 0.02}],
                                                            "supports": [{"region": "Edge-Right", "dofs": CLAMPED}, {"region": "Edge-Top", "dofs": CLAMPED},
                                                                         {"region": "Edge-Left", "dofs": X_SYMMETRY}, {"region": "Edge-Bottom", "dofs": Y_SYMMETRY}]},
               "with tab regions, clamped along its end edges, the far one moved along the pull": {
                   **TAB_PLATE_HELD_AT_ITS_EDGES, "supports": [*moved_far_edge, {"region": "Edge-Top", "dofs": [1, 3, 4, 5, 6]}], "loads": []},
               "with tab regions, clamped along its end edges, under pressure": {
                   **TAB_PLATE_HELD_AT_ITS_EDGES, "supports": TWO_ENDS, "loads": [{"region": "Face", "pressure": 0.01}]}}[case]
    _, data = solved_plate(tmp_path, **changes)
    s = data["summary"]
    assert s["gauge_reading"] is None and s["fpf_gauge"] == {} and data["mesh"]["gauge_elements"] is None and s["verdict"]["basis"] != "gauge"
    for table in (s["fpf"], s["fpf_away"]):
        assert all(not f["touches_grip"] and not f["near_tab"] and not any(word in f["place"] for word in GRIP_WORDS) for f in table.values())
    assert not any(peak[name]["touches_grip"] for peak in s["ply_peaks"] for name in ("S11", "S22", "S12")) and data["mesh"]["held_elements"] == []
    assert s["reaction"]["set"] in ("the supports", "the moved region") and s["clt"] is None
    outside = s["verdict"]["outside_earlier"]
    assert outside is None or (outside["near_corner"] and not outside["touches_grip"])
    told = explanation(s, {"designation": "IM7-PLT-L1", "test": "plate"}, "mm-MPa", data["labels"])
    words = " ".join(told["sentences"])
    assert not any(word in words for word in GRIP_WORDS), words
    if s["verdict"]["basis"] == "whole":  # nothing is set apart on a plate that bends; a first failure at a held edge is said so, as a held edge's
        assert "held corner" not in words
        assert words.count("mesh is refined") == sum(bool(f["touches_held"]) for f in s["fpf"].values())
        assert words.count("mesh is refined") == words.count(HELD_EDGE_SENTENCE)
    else:  # the pulled strip: the corner, and only the corner, is said so
        assert words.count("mesh is refined") == 1 and "beside a held corner, where a held edge meets a free one and the stress grows as the mesh is refined" in words


def test_a_plate_with_a_gauge_section_between_two_held_tab_regions_keeps_its_grips(tmp_path):
    """The other side of the line: tab regions held at both ends are grips, with a gauge section between them (ADR-0108)."""
    spec = to_si(parse_spec(unt_as_plate(), "plate-unt.toml"))
    deck_path = tmp_path / "plate.inp"
    deck_path.write_text(write_abaqus(build_model(spec)), encoding="utf-8")
    deck = read_deck(deck_path, spec.units)
    from anisotropy_fea.fields import field_data
    data = field_data(deck, solve_deck(deck), "mm-MPa")
    s = data["summary"]
    assert s["verdict"]["basis"] == "gauge" and s["reaction"]["set"] == "the top grip" and data["mesh"]["held_elements"]
    assert s["fpf"][s["earliest"]]["touches_grip"] and s["fpf"][s["earliest"]]["place"] == "at the edge of a gripped tab"
    # a coupon with grips is marked at its grips alone, as before: no held edge of a plate (ADR-0108 amendment 5)
    assert not any("touches_held" in entry for table in (s["fpf"], s["fpf_gauge"]) for entry in table.values())
    assert not any("touches_held" in peak[name] for peak in s["ply_peaks"] for name in ("S11", "S22", "S12"))


# ------------------------------------------------- a plate's first failure at a held edge is said so, never as a grip's (ADR-0108 amendment 5)

CLAMPED_ALL_ROUND = {"length": 200, "width": 200, "loads": [{"region": "Face", "pressure": 0.03}],
                     "supports": [{"region": f"Edge-{side}", "dofs": CLAMPED} for side in ("Bottom", "Top", "Left", "Right")]}
HELD_EDGE_SENTENCE = ("That element touches a held edge, where the stress changes as the mesh is refined: solve again with a smaller element size "
                      "before relying on it.")


def on_an_edge(xy, size, length=200.0, width=200.0):
    """Whether an element of a structured mesh of `size` with its centroid at `xy` (mm) has a node on the plate's outline."""
    return min(xy[0], width - xy[0], xy[1], length - xy[1]) < size


def test_a_plates_first_failure_at_a_held_edge_is_marked_and_said_so(tmp_path):
    """The review's 200 mm square [45/0/-45/90]s plate clamped all round under 0.03 MPa. On 12.5 mm elements its first failure is in an
    element on a clamped edge, away from the corners: main called it "at the edge of a gripped tab" and its QA warned, the corner rule's
    branch called it "in the coupon" and marked nothing, and the warning was lost. The stress there is finite but the element reads it
    half an element in, so the Tsai-Hill factor falls as the mesh is refined: 3.8691, 3.2575, 2.9826 and 2.8449 on 12.5, 6.25, 3.125 and
    1.5625 mm, each step about half the one before. It is marked `touches_held`, its place is "at a held edge", never a grip's, and its
    sentence says the stress there changes as the mesh is refined. Each ply peak is marked where its element touches the clamped edge."""
    _, data = solved_plate(tmp_path, **CLAMPED_ALL_ROUND, element_size=12.5)
    s = data["summary"]
    first = s["fpf"][s["earliest"]]
    assert s["verdict"]["basis"] == "whole" and s["verdict"]["factor"] == pytest.approx(3.8691, abs=1e-4)
    assert first["touches_held"] is True and first["touches_grip"] is False and first["place"] == "at a held edge"
    assert on_an_edge(first["xy"], 12.5) and min(math.dist(first["xy"], corner) for corner in ([0, 0], [200, 0], [0, 200], [200, 200])) > 50
    assert all(entry["touches_held"] == on_an_edge(entry["xy"], 12.5) for entry in s["fpf"].values())
    assert all(peak[name]["touches_held"] == on_an_edge(peak[name]["xy"], 12.5) for peak in s["ply_peaks"] for name in ("S11", "S22", "S12"))
    told = explanation(s, {"designation": "IM7-PLT-L1", "test": "plate"}, "mm-MPa", data["labels"])
    words = " ".join(told["sentences"])
    assert words.count(HELD_EDGE_SENTENCE) == len(s["fpf"]) and "at a held edge" in words, words
    assert not any(word in words for word in GRIP_WORDS) and "without limit" not in words, words
    # on 25 mm elements the first failure is at the plate's middle (5.2905), which touches no held node: no mark, and nothing said
    _, coarse = solved_plate(tmp_path, **CLAMPED_ALL_ROUND, element_size=25)
    c = coarse["summary"]
    assert c["fpf"][c["earliest"]]["touches_held"] is False and c["fpf"][c["earliest"]]["place"] == "in the coupon"
    words = " ".join(explanation(c, {"designation": "IM7-PLT-L1", "test": "plate"}, "mm-MPa", coarse["labels"])["sentences"])
    assert "mesh is refined" not in words and "held edge" not in words


def test_a_symmetry_plane_is_no_held_edge(tmp_path):
    """The quarter of a [0/90]s square clamped all round under pressure, cut at two symmetry planes: an element on a symmetry plane, or at
    the corner where the two meet (the plate's middle, held in x by one plane and in y by the other), touches no held edge. Only the
    clamped edges, on the right and at the top, mark their elements."""
    quarter = {"length": 100, "width": 100, "element_size": 12.5, "angles": [0, 90], "loads": [{"region": "Face", "pressure": 0.03}],
               "supports": [{"region": "Edge-Right", "dofs": CLAMPED}, {"region": "Edge-Top", "dofs": CLAMPED},
                            {"region": "Edge-Left", "dofs": X_SYMMETRY}, {"region": "Edge-Bottom", "dofs": Y_SYMMETRY}]}
    _, data = solved_plate(tmp_path, **quarter)
    s = data["summary"]
    clamped = lambda xy: max(xy) > 100 - 12.5  # noqa: E731  a node on x = 100 or y = 100
    marked = [(peak[name]["touches_held"], clamped(peak[name]["xy"])) for peak in s["ply_peaks"] for name in ("S11", "S22", "S12")]
    assert all(held == on_clamp for held, on_clamp in marked) and (True, True) in marked and (False, False) in marked
    assert all(entry["touches_held"] == clamped(entry["xy"]) for entry in s["fpf"].values())


def test_a_plate_read_away_from_its_held_corners_marks_its_whole_models_corner_and_not_its_answer(tmp_path):
    """The pulled strip (25 by 250 mm, clamped at one end) on 6.25 mm elements: the whole model's first failure is in the element at a
    clamped corner, marked `near_corner` and `touches_held`, reported apart; the answer is read past the stand-off, in a table that
    carries no such mark, and its element touches no held node."""
    _, data = solved_plate(tmp_path, element_size=6.25)
    s = data["summary"]
    assert s["verdict"]["basis"] == "away" and s["verdict"]["outside_earlier"]["near_corner"]
    corner = s["fpf"][s["verdict"]["outside_earlier"]["criterion"]]
    assert corner["touches_held"] is True and corner["near_corner"] is True and corner["place"] == "at a held edge"
    for entry in s["fpf_away"].values():
        assert "touches_held" not in entry and entry["place"] == "in the coupon" and entry["xy"][1] > 6.25


# ----------------------------------------------------------------- the answer on three meshes, and where the rule ends (ADR-0108 amendment 4)

def test_the_pulled_strips_answer_settles_on_three_meshes_while_its_clamped_corners_keeps_falling(tmp_path):
    """The strip the rule was made for (25 by 250 mm, clamped at one end, 10 kN on the other), each element split in two and in four.
    Read away from its two held corners the Tsai-Hill factor is 1.6812, 1.6759, 1.6751: the last refinement moves it by a twentieth
    of a percent. The whole model's, in the element at a clamped corner, is 1.6781, 1.5531, 1.3833 and still falling by a tenth."""
    away, whole = [], []
    for size in (6.25, 3.125, 1.5625):
        corners, data = solved_plate(tmp_path, element_size=size)
        s = data["summary"]
        assert s["verdict"]["basis"] == "away" and s["held_corners"]["corners"] == [[0.0, 0.0], [25.0, 0.0]] and s["held_corners"]["stand_off"] == pytest.approx(6.25)
        assert s["fpf"]["tsai_hill"]["near_corner"] and math.dist(s["fpf"]["tsai_hill"]["xy"], [0.0, 0.0]) < size
        nearest = min(math.dist(s["fpf_away"]["tsai_hill"]["xy"], corner) for corner in s["held_corners"]["corners"])
        assert nearest >= s["held_corners"]["stand_off"] + size  # inside the plate, past the first ring beyond the stand-off from either corner
        away.append(s["fpf_away"]["tsai_hill"]["factor"])
        whole.append(s["fpf"]["tsai_hill"]["factor"])
    assert away == pytest.approx([1.6812, 1.6759, 1.6751], abs=5e-5) and whole == pytest.approx([1.6781, 1.5531, 1.3833], abs=5e-5)
    assert abs(away[2] / away[1] - 1.0) < 1e-3 and abs(away[1] / away[0] - 1.0) < 5e-3  # settled
    assert whole[1] < 0.93 * whole[0] and whole[2] < 0.90 * whole[1]  # falling faster on each finer mesh


STRETCH = {"length": 200, "width": 100, "regions": [{"name": "Held", "x0": 25, "x1": 75, "y0": 0, "y1": 0.1}],  # the nodes of the bottom edge from x = 25 to 75 mm
           "supports": [{"region": "Held", "dofs": CLAMPED}], "loads": [{"region": "Edge-Top", "dof": 2, "total": 40000}]}


def test_a_held_stretch_in_the_middle_of_an_edge_is_read_over_the_whole_model_since_the_stand_off_would_set_its_answer(tmp_path):
    """A plate held over the middle half of one edge and pulled square to it: the held stretch ends twice in the middle of that edge.
    Read a quarter of the width from those ends, the Tsai-Hill factor on 12.5, 6.25 and 3.125 mm elements was 1.2541, 1.2127, 1.1898,
    each time in the first element past the stand-off, and three eighths of the width away 1.3874, 1.2782, 1.2300: the stand-off chose
    the number, so the plate keeps the whole model's answer (ADR-0108 amendment 5), main's own on each mesh: 1.0541, 0.8048, 0.5487, in
    the element at an end of the stretch. That answer falls with the mesh, as amendment 4's first known limit says of every plate the
    rule leaves whole; it is not said to."""
    assert ends_of(tmp_path, **STRETCH, element_size=12.5) == [(25.0, 0.0), (75.0, 0.0)]
    whole = []
    for size in (12.5, 6.25, 3.125):
        corners, data = solved_plate(tmp_path, **STRETCH, element_size=size)
        s = data["summary"]
        assert corners is None and s["held_corners"] is None and s["fpf_away"] == {} and data["mesh"]["away_elements"] is None
        assert s["verdict"]["basis"] == "whole" and s["verdict"]["outside_earlier"] is None
        assert s["verdict"]["factor"] == min(f["factor"] for f in s["fpf"].values()) and not any(f["near_corner"] for f in s["fpf"].values())
        assert min(math.dist(s["fpf"]["tsai_hill"]["xy"], end) for end in ([25.0, 0.0], [75.0, 0.0])) < size  # at an end of the stretch
        whole.append(s["fpf"]["tsai_hill"]["factor"])
    assert whole == pytest.approx([1.0541, 0.8048, 0.5487], abs=5e-5)  # main's answer on each mesh, by main's own code


WIDE_PULL = {"region": "Edge-Top", "dof": 2, "total": 80000}
SET_BY_THE_STAND_OFF = {  # each pulled in its plane, square to its clamped edge and through its middle: inside the founder's chosen reach
    # case: (the plate, main's Tsai-Hill factor on this mesh, and the answer read a quarter and three eighths of the smaller side away)
    "200 mm wide and 50 mm long, clamped along a long edge": ({"length": 50, "width": 200, "element_size": 6.25, "loads": [WIDE_PULL]}, 1.2224, (1.4885, 1.6016)),
    "200 mm wide and 100 mm long, clamped along a long edge": ({"length": 100, "width": 200, "element_size": 6.25, "loads": [WIDE_PULL]}, 1.1865, (1.5950, 1.6514)),
    "the strip clamped along its long side and pulled across": ({"supports": [{"region": "Edge-Left", "dofs": CLAMPED}],
                                                                "loads": [{"region": "Edge-Right", "dof": 1, "total": 10000}]}, 12.7246, (15.0070, 15.9604)),
    "the half of a pulled square, a symmetry plane on its left": ({"length": 200, "width": 100, "element_size": 12.5, "loads": [{**WIDE_PULL, "total": 40000}],
                                                                  "supports": [BOTTOM, {"region": "Edge-Left", "dofs": X_SYMMETRY}]}, 1.3833, (1.6166, 1.6799)),
}


@pytest.mark.parametrize("case", SET_BY_THE_STAND_OFF)
def test_a_pulled_plate_whose_answer_away_from_its_corners_moves_with_the_stand_off_is_read_over_the_whole_model(tmp_path, case):
    """The second review's plates (ADR-0108 amendment 5). Each is pulled square to a clamped edge that ends at a free one, but its
    answer away from the corners lies on the rim of whatever stand-off is chosen: the plate's own field rises toward the corner over a
    distance the stand-off cuts into. Read a quarter and three eighths of the smaller side away, the answer differs by 3.5 to 7.6 %
    here, where the strip and the square read the same to the last figure. The plate is read whole, as before the corner rule, so a
    plate that fails on main (200 by 50 mm on 1.5625 mm elements, 0.8879) is not said to hold (1.49 read away)."""
    changes, main, (near, far) = SET_BY_THE_STAND_OFF[case]
    from anisotropy_fea.fields import field_data, held_corners, held_runs, pulled_square
    deck, solution = plate_deck(tmp_path, **changes)
    runs, ends = held_runs(deck, solution.mesh)
    assert ends and pulled_square(deck, solution.mesh, runs, ends)  # loaded as the rule asks: only the stand-off's test keeps it away
    data = field_data(deck, solution, "mm-MPa")
    s = data["summary"]
    assert held_corners(deck, solution) is None and s["held_corners"] is None and s["fpf_away"] == {} and data["mesh"]["away_elements"] is None
    assert s["verdict"]["basis"] == "whole" and s["verdict"]["outside_earlier"] is None and s["ply_extremes"]["basis"] == "whole"
    assert s["verdict"]["factor"] == min(f["factor"] for f in s["fpf"].values()) and run_answer(s)["basis"] == "whole"
    assert s["fpf"]["tsai_hill"]["factor"] == pytest.approx(main, abs=5e-5)  # main's answer on this mesh, by main's own code
    words = " ".join(explanation(s, {"designation": "IM7-PLT-L1", "test": "plate"}, "mm-MPa", data["labels"])["sentences"])
    assert "in the whole model" in words and "held corner" not in words and "reported apart" not in words
    # why: the answer read at the two stand-offs, as `held_corners` reads it
    from anisotropy_fea.fields import CORNER_AGREEMENT, CORNER_CHECK, CORNER_STAND_OFF, corner_reading, failures_of, gauge_failures
    from anisotropy_fea.recovery import element_ply_states
    failures = failures_of(deck, solution, element_ply_states(solution))
    read = [gauge_failures(deck, solution, failures, False, corner_reading(deck, solution, f))["tsai_hill"].factor for f in (CORNER_STAND_OFF, CORNER_CHECK)]
    assert read == pytest.approx([near, far], abs=5e-5) and read[1] > (1 + CORNER_AGREEMENT) * read[0]


@pytest.mark.parametrize("pull", ["along y", "along x"])
def test_a_square_pulled_square_to_its_clamped_edge_reads_the_same_answer_a_quarter_and_three_eighths_of_its_side_from_the_corners(tmp_path, pull):
    """The 200 mm square clamped along one edge and pulled square to it by 80 kN, along y and turned along x: its answer away from the
    corners is inside the plate, 1.6799 on 12.5 mm elements either way, the same read a quarter and three eighths of the side away, so
    it is read away from its two held corners (ADR-0108 amendment 5); the corner's own, 1.3833, is reported apart."""
    changes = {**SQUARE, "loads": [WIDE_PULL]} if pull == "along y" else \
        {**SQUARE, "supports": [{"region": "Edge-Left", "dofs": CLAMPED}], "loads": [{"region": "Edge-Right", "dof": 1, "total": 80000}]}
    corners, data = solved_plate(tmp_path, **changes)
    s = data["summary"]
    assert s["verdict"]["basis"] == "away" and s["held_corners"]["corners"] == ([[0.0, 0.0], [200.0, 0.0]] if pull == "along y" else [[0.0, 0.0], [0.0, 200.0]])
    assert s["fpf_away"]["tsai_hill"]["factor"] == pytest.approx(1.6799, abs=5e-5) and s["fpf"]["tsai_hill"]["factor"] == pytest.approx(1.3833, abs=5e-5)
    assert min(math.dist(s["fpf_away"]["tsai_hill"]["xy"], c) for c in s["held_corners"]["corners"]) > s["held_corners"]["stand_off"] + 12.5  # not on the rim
    assert corners["check"]["stand_off"] == pytest.approx(0.375 * 0.2) and s["verdict"]["outside_earlier"]["near_corner"]


HOLED = {"length": 200, "width": 100, "element_size": 5, "hole_diameter": 20, "hole_circumferential": 32, "hole_radial": 6,
         "loads": [{"region": "Edge-Top", "dof": 2, "total": 40000}]}


def test_a_pulled_plate_with_a_hole_is_answered_at_the_hole_whether_or_not_its_corners_are_set_apart(tmp_path):
    """A 100 by 200 mm plate with a 20 mm hole, clamped at one end and pulled at the other: its first failure is at the edge of the
    hole, far from the two held corners, so the answer read away from them is the whole model's own and nothing is reported apart. The
    hole is the plate's own stress concentration, with a finite value its ring of elements resolves, and it is never left out."""
    corners, data = solved_plate(tmp_path, **HOLED)
    s = data["summary"]
    assert s["verdict"]["basis"] == "away" and s["held_corners"]["corners"] == [[0.0, 0.0], [100.0, 0.0]] and s["held_corners"]["stand_off"] == pytest.approx(25.0)
    answer, whole = s["fpf_away"]["tsai_hill"], s["fpf"]["tsai_hill"]
    assert answer["factor"] == whole["factor"] == pytest.approx(0.6239, abs=5e-5) and answer["element"] == whole["element"]
    assert 10.0 < math.dist(answer["xy"], [50.0, 100.0]) < 11.0 and not whole["near_corner"]  # in the first ring of elements round the hole
    assert s["verdict"]["outside_earlier"] is None
    words = " ".join(explanation(s, {"designation": "IM7-PLT-L1", "test": "plate"}, "mm-MPa", data["labels"])["sentences"])
    assert "mesh is refined" not in words and "grip" not in words
    # held round its hole and pulled, a plate has no held run on an edge: read whole
    none, held = solved_plate(tmp_path, **{**HOLED, "supports": [{"region": "Hole", "dofs": CLAMPED}]})
    assert none is None and held["summary"]["verdict"]["basis"] == "whole" and held["summary"]["held_corners"] is None


def test_a_strip_on_rollers_stretched_by_a_moved_edge_has_no_held_corner_and_one_factor_on_every_mesh(tmp_path):
    """A roller edge and an edge moved along the pull alone end at the free edges as a symmetry plane does: the stress there is finite,
    so neither end is a held corner (the theory said it had no finite value there, and amendment 2 set these four ends apart). The
    strip stretches evenly, and the whole model's Tsai-Hill factor is 3.8383 on 5 mm elements and on 2.5 mm."""
    rollers = {"regions": [{"name": "Pin", "x0": 0, "x1": 0.1, "y0": 0, "y1": 0.1}], "loads": [],
               "supports": [{"region": "Edge-Bottom", "dofs": [2]}, {"region": "Pin", "dofs": [1]}, {"region": "Edge-Top", "dofs": [2], "value": 0.5}]}
    assert ends_of(tmp_path, **rollers) == []
    for size in (5, 2.5):
        corners, data = solved_plate(tmp_path, **rollers, element_size=size)
        s = data["summary"]
        assert corners is None and s["held_corners"] is None and s["verdict"]["basis"] == "whole" and s["verdict"]["outside_earlier"] is None
        assert s["fpf"]["tsai_hill"]["factor"] == pytest.approx(3.8383, abs=5e-5)
