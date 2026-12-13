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


# ------------------------------------------ a plate is answered over its whole model, main's number on every mesh (ADR-0108 amendment 6)

PULLED_PLATE = {"form_version": FORM_VERSION, "test": "plate", "library": "im7-8552", "angles": [45, 0, -45, 90], "symmetric": "yes", "length": 250,
                "width": 25, "units": "mm-MPa", "filled_by": "a test", "date": "2026-11-26", "size_from": "a test", "element_size": 4.2, "G13": 4688.43,
                "G23": 2987.73, "criteria": "all", "supports": [{"region": "Edge-Bottom", "dofs": [1, 2, 3, 4, 5, 6]}],
                "loads": [{"region": "Edge-Top", "dof": 2, "total": 10000}]}
CLAMPED = [1, 2, 3, 4, 5, 6]
X_SYMMETRY, Y_SYMMETRY = [1, 5, 6], [2, 4, 6]  # the plane x = 0 and the plane y = 0, as a finite element program names XSYMM and YSYMM
GRIP_WORDS = ("grip", "tab line", "gripped tab")
CORNER_SENTENCE = ("That element is where a held edge meets a free one: the stress there has no single value and keeps changing with the mesh, "
                   "so this number depends on the mesh and the real support decides.")
HELD_EDGE_SENTENCE = ("That element is at a held edge, where the stress changes as the mesh is refined: solve again with a smaller element size "
                      "before relying on it.")
WITHDRAWN = ("fpf_away", "earliest_away", "held_corners")  # the summary's keys of the reading away from the held corners (ADR-0108 amendments 2 to 5)


REVIEWS_DATASET = "ncamp-im7-8552-2019-rtd-measured-v1"  # the IM7/8552 dataset the reviews' plates, and main's numbers, were solved with


def on_the_reviews_dataset(spec):
    """The spec on the dataset main's numbers were made with: the form names IM7/8552 alone, which since ADR-0164 takes the normalized
    means, and these tests hold the plate's marks and words against main's numbers on the measured ones."""
    return spec.model_copy(update={"material": spec.material.model_copy(update={"dataset": REVIEWS_DATASET})})


def plate_deck(tmp_path, **changes):
    """The pulled strip's values with `changes`, as a deck and its linear solve."""
    path = tmp_path / "values.json"
    path.write_text(json.dumps({**PULLED_PLATE, **changes}), encoding="utf-8")
    values = check_form(read_values(path))
    spec = on_the_reviews_dataset(spec_from_values(values, designation_for(values, tmp_path / "none"), "values.json"))
    deck_path = tmp_path / "plate.inp"
    deck_path.write_text(write_abaqus(build_model(spec)), encoding="utf-8")
    deck = read_deck(deck_path, spec.units)
    return deck, solve_deck(deck)


def solved_plate(tmp_path, **changes):
    """The plate's fields, as the page reads them."""
    from anisotropy_fea.fields import field_data
    deck, solution = plate_deck(tmp_path, **changes)
    return field_data(deck, solution, "mm-MPa")


def ends_of(tmp_path, **changes):
    """Where a held edge of the plate meets a free one (`held_runs`), as (x, y) in mm, whatever loads it."""
    from anisotropy_fea.fields import held_runs
    deck, solution = plate_deck(tmp_path, **changes)
    mesh = solution.mesh
    return sorted((round(float(mesh.xy[node, 0]) * 1e3, 9), round(float(mesh.xy[node, 1]) * 1e3, 9)) for node, _ in held_runs(deck, mesh)[1])


def answered_whole(data) -> dict:
    """The plate's summary, once its answer is checked to be the whole model's, as main gives it: the smallest factor of every criterion,
    nothing reported apart, and nothing left of the reading away from its held corners."""
    s = data["summary"]
    assert s["verdict"]["basis"] == "whole" and s["verdict"]["outside_earlier"] is None and s["verdict"]["earliest"] == s["earliest"]
    assert s["verdict"]["factor"] == min(f["factor"] for f in s["fpf"].values())
    assert not any(key in s for key in WITHDRAWN) and "away_elements" not in data["mesh"]
    assert s["ply_extremes"]["basis"] == s["working"]["basis"] == run_answer(s)["basis"] == "whole"
    return s


def said_as_marked(data) -> str:
    """The plate's explanation, once it is checked to say each first failure at a held edge or where a held edge meets a free one as the
    package marked it, once each, and nothing of grips or of a stress that grows."""
    s = data["summary"]
    words = " ".join(explanation(s, {"designation": "IM7-PLT-L1", "test": "plate"}, "mm-MPa", data["labels"])["sentences"])
    assert words.count(CORNER_SENTENCE) == sum(f["at_held_corner"] for f in s["fpf"].values()), words
    assert words.count(HELD_EDGE_SENTENCE) == sum(f["touches_held"] and not f["at_held_corner"] for f in s["fpf"].values()), words
    assert "grow" not in words and "held corner" not in words and not any(word in words for word in GRIP_WORDS), words
    assert ("the supports carry " in words) == (s["reaction"]["set"] == "the supports") and "the supports carries" not in words, words
    return words


def marked(s) -> list[dict]:
    """Every entry the package marks at a held edge: each criterion's first failure and each ply's peaks."""
    return [*s["fpf"].values(), *(peak[name] for peak in s["ply_peaks"] for name in ("S11", "S22", "S12"))]


FLIP = {"width": 200, "length": 179, "loads": [{"region": "Edge-Top", "dof": 2, "total": 110000}]}


def test_the_third_reviews_plate_is_answered_with_mains_number_on_either_mesh_and_said_to_depend_on_the_mesh(tmp_path):
    """200 mm wide and 179 mm long, clamped along its bottom, 110 kN on its top (third review, M1). Read away from its held corners it held
    at 1.224 on 2.5 mm elements and failed at 0.6688 on 2 mm, the check that chose the reading passing on the one mesh and not the other.
    Its answer is the whole model's on both (ADR-0108 amendment 6), main's number by main's code: Tsai-Hill 0.7056 and 0.6688, in the
    element at a clamped corner, which is marked where a held edge meets a free one and said so: the number depends on the mesh."""
    for size, main in ((2.5, 0.7056), (2.0, 0.6688)):
        data = solved_plate(tmp_path, **FLIP, element_size=size)
        s = answered_whole(data)
        first = s["fpf"]["tsai_hill"]
        assert s["verdict"]["earliest"] == "tsai_hill" and s["verdict"]["factor"] == pytest.approx(main, abs=5e-5) and s["verdict"]["fails"]
        assert min(math.dist(first["xy"], corner) for corner in ([0, 0], [200, 0])) < size
        assert first["touches_held"] and first["at_held_corner"] and not first["touches_grip"] and first["place"] == "at a held edge"
        assert CORNER_SENTENCE in said_as_marked(data)


PAD = {"length": 200, "width": 200, "regions": [{"name": "Pad", "x0": 90, "x1": 110, "y0": 140, "y1": 160}],
       "supports": [{"region": "Edge-Bottom", "dofs": CLAMPED}, {"region": "Pad", "dofs": CLAMPED}], "loads": [{"region": "Edge-Top", "dof": 2, "total": 80000}]}
HELD_RING = {"length": 200, "width": 200, "hole_diameter": 20, "supports": [{"region": "Edge-Bottom", "dofs": CLAMPED}, {"region": "Hole", "dofs": CLAMPED}],
             "loads": [{"region": "Edge-Top", "dof": 2, "total": 80000}]}


@pytest.mark.parametrize("case, size, main", [("pad", 10, 0.9392), ("pad", 5, 0.7653), ("held hole ring", 5, 0.5968)])
def test_a_first_failure_beside_a_region_held_inside_the_plate_is_marked_and_said_to_be_at_a_held_edge(tmp_path, case, size, main):
    """Third review, M3: a 200 mm square clamped along its bottom and held over a 20 mm pad (or round a 20 mm hole), pulled by 80 kN. Its
    first failure is beside the held region, main's number by main's code (0.9392 and 0.7653 by the pad on 10 and 5 mm elements, 0.6147 by
    the ring, 0.5968 since every hole is meshed with at least 64 nodes and 12 rings, ADR-0030 amendment 10). Main called it "at the edge of a gripped tab"; read away from the bottom corners it was unmarked and passed the QA. It is
    marked and said so. The pad's is at a corner of the pad, where the plate is clamped on both sides of a wedge of three quarters of a
    turn and the number keeps falling with the mesh (0.6105 on 2.5 mm, fourth review S1): where a held edge meets a free one, with no
    single value. The ring's is along a smooth held rim, where the stress settles: at a held edge, never without a single value."""
    data = solved_plate(tmp_path, **{"pad": PAD, "held hole ring": HELD_RING}[case], element_size=size)
    s = answered_whole(data)
    first = s["fpf"][s["earliest"]]
    assert s["verdict"]["factor"] == pytest.approx(main, abs=5e-5)
    assert first["touches_held"] and first["at_held_corner"] == (case == "pad") and not first["touches_grip"] and first["place"] == "at a held edge"
    assert math.dist(first["xy"], [100.0, 150.0] if case == "pad" else [100.0, 100.0]) < 15.0 + size  # beside the held region, not the clamped bottom
    words = said_as_marked(data)
    assert (CORNER_SENTENCE in words) == (case == "pad") and (HELD_EDGE_SENTENCE in words) == (case != "pad")
    assert ("no single value" in words) == (case == "pad")
    # the package writes which elements touch what the supports hold, so no reader takes the plate's Grip- node sets for grips (fourth review, M3)
    assert set(data["mesh"]["at_held_corners"]) <= set(data["mesh"]["touching_held"]) and first["element"] in data["mesh"]["touching_held"]
    assert (first["element"] in data["mesh"]["at_held_corners"]) == (case == "pad")


REVIEWS_PLATES = {  # the third review's other plates, each on the mesh it named: (the plate, the element size, main's Tsai-Hill factor by main's code)
    "200 by 180 mm": ({"width": 200, "length": 180, "loads": [{"region": "Edge-Top", "dof": 2, "total": 110000}]}, 4, 0.7886),
    "the strip in [0/45/-45/0]s": ({"angles": [0, 45, -45, 0]}, 4.2, 2.8093),
    "the strip in [0]s": ({"angles": [0]}, 6.25, 2.1183),
    "the square in [0]s": ({"width": 200, "length": 200, "angles": [0], "loads": [{"region": "Edge-Top", "dof": 2, "total": 80000}]}, 12.5, 1.8991),
    "200 by 50 mm": ({"width": 200, "length": 50, "loads": [{"region": "Edge-Top", "dof": 2, "total": 80000}]}, 12.5, 1.4028),
    "the strip clamped along its long side": ({"supports": [{"region": "Edge-Left", "dofs": CLAMPED}], "loads": [{"region": "Edge-Right", "dof": 1, "total": 10000}]}, 6.25, 13.7959),
    "a held stretch of 100 by 200 mm": ({"length": 200, "width": 100, "regions": [{"name": "Held", "x0": 25, "x1": 75, "y0": 0, "y1": 0.1}],
                                         "supports": [{"region": "Held", "dofs": CLAMPED}], "loads": [{"region": "Edge-Top", "dof": 2, "total": 40000}]}, 25, 1.3019),
}


@pytest.mark.parametrize("case", REVIEWS_PLATES)
def test_the_third_reviews_plates_are_answered_with_mains_number_and_marked_where_they_fail(tmp_path, case):
    """Each of these was read away from its held corners on some mesh, by a check that passed by chance where both readings left out the
    same elements (third review, M1 and M2). Each is answered over its whole model, main's number by main's code, and its first failure is
    said where it is: where a held edge meets a free one, or at a held edge further in, as the strip in [0]s whose first failure on 6.25 mm
    elements is the second element along its clamped end (third review, S1)."""
    changes, size, main = REVIEWS_PLATES[case]
    data = solved_plate(tmp_path, **changes, element_size=size)
    s = answered_whole(data)
    assert s["verdict"]["earliest"] == "tsai_hill" and s["verdict"]["factor"] == pytest.approx(main, abs=5e-5)
    assert s["fpf"]["tsai_hill"]["touches_held"]
    said_as_marked(data)


PAD_ALONG_Y = {**PAD, "supports": [{"region": "Edge-Bottom", "dofs": CLAMPED}, {"region": "Pad", "dofs": [2]}]}
PADS_X_AND_Y = {"length": 200, "width": 200, "regions": [{"name": "PadA", "x0": 90, "x1": 110, "y0": 140, "y1": 160},
                                                         {"name": "PadB", "x0": 100, "x1": 120, "y0": 150, "y1": 170}],
                "supports": [{"region": "Edge-Bottom", "dofs": CLAMPED}, {"region": "PadA", "dofs": [1]}, {"region": "PadB", "dofs": [2]}],
                "loads": [{"region": "Edge-Top", "dof": 2, "total": 80000}]}


@pytest.mark.parametrize("case, corner, mains", [
    ("a pad held along y alone", (90.0, 160.0), (0.7565, 0.6080, 0.4843)),
    ("a pad held along x and one over it along y", (100.0, 170.0), (0.8016, 0.6339, 0.4997)),
])
def test_a_region_held_inside_the_plate_in_one_direction_alone_is_held_and_its_corner_said_to_depend_on_the_mesh(tmp_path, case, corner, mains):
    """Fifth review, M1: the 200 mm square clamped along its bottom and pulled by 80 kN, with a 20 mm pad held along y alone, or a pad held
    along x and a second, overlapping it, along y. Its first failure is beside a corner of what is held, main's number by main's code,
    falling by a fifth on each halving of the elements: 0.7565, 0.6080, 0.4843 and 0.8016, 0.6339, 0.4997 on 5, 2.5 and 1.25 mm. Main
    called it "at the edge of a gripped tab"; counted held only where both directions are held, it was said to be away from what the
    supports hold. No symmetry plane lies inside a plate, so a node off its edges held in one direction is held, and the corner of such a
    region is where a held edge meets a free one: the number depends on the mesh."""
    for size, main in zip((5.0, 2.5, 1.25), mains):
        data = solved_plate(tmp_path, **{"a pad held along y alone": PAD_ALONG_Y, "a pad held along x and one over it along y": PADS_X_AND_Y}[case],
                            element_size=size)
        s = answered_whole(data)
        first = s["fpf"][s["earliest"]]
        assert s["earliest"] == "tsai_hill" and s["verdict"]["factor"] == pytest.approx(main, abs=5e-5)
        assert first["touches_held"] and first["at_held_corner"] and not first["touches_grip"] and first["place"] == "at a held edge"
        assert math.dist(first["xy"], corner) < size  # in an element with that corner of the held region as a node
        assert first["element"] in data["mesh"]["at_held_corners"] and CORNER_SENTENCE in said_as_marked(data)


def test_a_pad_held_in_one_direction_alone_has_the_four_convex_corners_of_what_is_held(tmp_path):
    """A region held inside the plate along x or y alone ends at its corners as one held in both does (`fields.held_region_corners`): the
    pad held along y has the four corners of the pad; the two pads held one along x and one along y have the six convex corners of the
    outline they hold together, and neither the two corners where one pad's side crosses the other's nor any node inside."""
    from anisotropy_fea.fields import held_region_corners
    for changes, corners in ((PAD_ALONG_Y, [(90.0, 140.0), (90.0, 160.0), (110.0, 140.0), (110.0, 160.0)]),
                             (PADS_X_AND_Y, [(90.0, 140.0), (90.0, 160.0), (100.0, 170.0), (110.0, 140.0), (120.0, 150.0), (120.0, 170.0)])):
        deck, solution = plate_deck(tmp_path, **changes, element_size=5)
        mesh = solution.mesh
        assert sorted((round(float(mesh.xy[i, 0]) * 1e3, 6), round(float(mesh.xy[i, 1]) * 1e3, 6)) for i in held_region_corners(deck, mesh)) == corners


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
}
IN_ITS_PLANE = {
    "pushed along its clamped edge": {"loads": [{"region": "Edge-Top", "dof": 1, "total": 200}]},
    "its far edge moved along its clamped edge": {"supports": [BOTTOM, {"region": "Edge-Top", "dofs": [1], "value": 0.5}], "loads": []},
    "pulled and pushed at once": {"loads": [{"region": "Edge-Top", "dof": 2, "total": 10000}, {"region": "Edge-Top", "dof": 1, "total": 200}]},
    "pulled along one side, off its middle": {"loads": [{"region": "Edge-Right", "dof": 2, "total": 10000}]},
    "pulled over half its far edge": {"regions": [{"name": "Half", "x0": 0.0, "x1": 12.5, "y0": 245.0, "y1": 250.0}], "loads": [{"region": "Half", "dof": 2, "total": 5000}]},
    "clamped along two edges that meet, the pull along one of them": {"supports": [BOTTOM, {"region": "Edge-Left", "dofs": CLAMPED}]},
    "its far edge moved along the pull and held across it": {"supports": [BOTTOM, {"region": "Edge-Top", "dofs": [2], "value": 0.5},
                                                                          {"region": "Edge-Top", "dofs": [1, 3, 4, 5, 6]}], "loads": []},
}


@pytest.mark.parametrize("case", LEAVES_ITS_PLANE)
def test_a_plate_loaded_out_of_its_plane_alone_is_never_said_to_have_no_single_value_at_its_held_edge(tmp_path, case):
    """Each plate has a clamped edge that ends at a free one, but nothing loads it in its plane: the stress at that point is finite, and no
    element is marked where a held edge meets a free one (a layup that bends as it is pulled is loaded in its plane, fifth review S1). Its first failure, in an element on the clamped edge, is said to be at a held edge, where the
    stress changes as the mesh is refined: true of a value that settles, as on the middle of a clamped edge, never "no single value"."""
    changes = LEAVES_ITS_PLANE[case]
    assert ends_of(tmp_path, **changes)  # a held edge does meet a free one here: it is the bending that keeps the mark away
    data = solved_plate(tmp_path, **changes)
    s = answered_whole(data)
    assert not any(entry["at_held_corner"] for entry in marked(s))
    first = s["fpf"][s["earliest"]]
    assert first["touches_held"] is True and first["place"] == "at a held edge"
    words = said_as_marked(data)
    assert HELD_EDGE_SENTENCE in words and "no single value" not in words


@pytest.mark.parametrize("case", IN_ITS_PLANE)
def test_a_plate_loaded_in_its_plane_is_marked_where_a_held_edge_meets_a_free_one_and_nowhere_else(tmp_path, case):
    """Each plate stays in its plane: an element with a node where a held edge meets a free one, and only such an element, is marked so,
    whatever pulls or pushes the plate, and its first failure there is said to have no single value."""
    changes = IN_ITS_PLANE[case]
    ends = ends_of(tmp_path, **changes)
    assert ends
    data = solved_plate(tmp_path, **changes)
    s = answered_whole(data)
    for entry in marked(s):  # 4.17 mm elements: a centroid within one element of the point is in an element with it as a node
        assert entry["at_held_corner"] == (min(math.dist(entry["xy"], end) for end in ends) < 4.2) and (entry["touches_held"] or not entry["at_held_corner"])
    said_as_marked(data)


def test_the_pulled_strips_answer_is_mains_on_three_meshes_and_said_to_depend_on_the_mesh(tmp_path):
    """The strip the reading away from the corners was made for (25 by 250 mm, clamped at one end, 10 kN on the other). Its answer is the
    whole model's, main's, in the element at a clamped corner: Tsai-Hill 1.6781, 1.5531 and 1.3833 on 6.25, 3.125 and 1.5625 mm elements,
    falling faster on each finer mesh as a stress without a single value does, and each is said to depend on the mesh."""
    whole = []
    for size in (6.25, 3.125, 1.5625):
        data = solved_plate(tmp_path, element_size=size)
        s = answered_whole(data)
        first = s["fpf"]["tsai_hill"]
        assert first["at_held_corner"] and min(math.dist(first["xy"], corner) for corner in ([0, 0], [25, 0])) < size
        assert CORNER_SENTENCE in said_as_marked(data)
        whole.append(first["factor"])
    assert whole == pytest.approx([1.6781, 1.5531, 1.3833], abs=5e-5)
    assert whole[1] < 0.93 * whole[0] and whole[2] < 0.90 * whole[1]


# ------------------------------------------------ where a held edge meets a free one, and where it does not (ADR-0108 amendments 4 and 6)

MOVED_FAR_EDGE = {"region": "Edge-Top", "dofs": [2], "value": 0.5}


@pytest.mark.parametrize("changes, ends", [
    ({}, [(0.0, 0.0), (25.0, 0.0)]),  # clamped at one end: the clamped end's two corners, not the loaded end's
    ({"supports": [BOTTOM, {"region": "Edge-Left", "dofs": CLAMPED}]}, [(0.0, 250.0), (25.0, 0.0)]),  # two held edges that meet hold their corner together
    ({"supports": [{"region": edge, "dofs": [1, 2, 3]} for edge in ("Edge-Bottom", "Edge-Top", "Edge-Left", "Edge-Right")],
      "loads": [{"region": "Face", "pressure": 0.01}]}, []),  # held all round
    ({"supports": [BOTTOM, MOVED_FAR_EDGE], "loads": []}, [(0.0, 0.0), (25.0, 0.0)]),  # a far edge moved along the pull alone ends as a symmetry plane does
    ({"supports": [BOTTOM, MOVED_FAR_EDGE, {"region": "Edge-Top", "dofs": [1, 3, 4, 5, 6]}], "loads": []},
     [(0.0, 0.0), (0.0, 250.0), (25.0, 0.0), (25.0, 250.0)]),  # held across the pull as well, it is a clamped edge
    ({"supports": [BOTTOM, {"region": "Edge-Left", "dofs": X_SYMMETRY}]}, [(25.0, 0.0)]),  # a clamped edge goes on clamped across a symmetry plane
    ({"regions": [{"name": "Pin", "x0": 0, "x1": 0.1, "y0": 0, "y1": 0.1}], "loads": [],
      "supports": [{"region": "Edge-Bottom", "dofs": [2]}, {"region": "Pin", "dofs": [1]}, MOVED_FAR_EDGE]}, []),  # on rollers
    ({"tab_length": 50, "element_size": 5, "supports": [{"region": "Tab-Bottom", "dofs": CLAMPED}]}, [(0.0, 50.0), (25.0, 50.0)]),  # held over one tab region
])
def test_a_held_edge_meets_a_free_one_only_where_a_clamped_edge_ends_at_a_free_edge_or_a_held_stretch_stops(tmp_path, changes, ends):
    assert ends_of(tmp_path, **changes) == ends


def test_a_plate_held_in_its_plane_at_points_alone_has_no_point_where_a_held_edge_meets_a_free_one(tmp_path):
    """The public plate under pressure: held in its plane at single points, to stop it sliding."""
    from anisotropy_fea.fields import elements_at_held_corners, held_runs
    values = check_form(read_values(PLATE_VALUES))
    spec = spec_from_values(values, designation_for(values, tmp_path / "none"), "values.json")
    deck_path = tmp_path / "points.inp"
    deck_path.write_text(write_abaqus(build_model(spec)), encoding="utf-8")
    deck = read_deck(deck_path, spec.units)
    solution = solve_deck(deck)
    assert held_runs(deck, solution.mesh)[1] == [] and elements_at_held_corners(deck, solution) == set()


def test_a_plate_with_a_gauge_section_between_two_held_tab_regions_keeps_its_grips(tmp_path):
    """The unnotched coupon stated as a plate: tab regions held at both ends are grips, with a gauge section between them (ADR-0108). It is
    read in its gauge section and marked at its grips alone, as before: no held edge and no held corner of a plate, so a coupon with grips
    keeps every value, word and mark it had."""
    spec = to_si(parse_spec(unt_as_plate(), "plate-unt.toml"))
    deck_path = tmp_path / "plate.inp"
    deck_path.write_text(write_abaqus(build_model(spec)), encoding="utf-8")
    deck = read_deck(deck_path, spec.units)
    from anisotropy_fea.fields import elements_at_held_corners, elements_touching_held, field_data
    solution = solve_deck(deck)
    assert elements_touching_held(deck, solution) is None and elements_at_held_corners(deck, solution) == set()
    data = field_data(deck, solution, "mm-MPa")
    s = data["summary"]
    assert s["verdict"]["basis"] == "gauge" and s["reaction"]["set"] == "the top grip" and data["mesh"]["held_elements"]
    assert s["fpf"][s["earliest"]]["touches_grip"] and s["fpf"][s["earliest"]]["place"] == "at the edge of a gripped tab"
    assert not any(key in entry for table in (s["fpf"], s["fpf_gauge"]) for entry in table.values() for key in ("touches_held", "at_held_corner"))
    assert not any(key in peak[name] for peak in s["ply_peaks"] for name in ("S11", "S22", "S12") for key in ("touches_held", "at_held_corner"))
    assert not any(key in s for key in WITHDRAWN) and "away_elements" not in data["mesh"]
    assert "touching_held" not in data["mesh"] and "at_held_corners" not in data["mesh"]  # its grips are its Grip- node sets, as on main


def test_a_strip_pulled_in_its_plane_under_a_stray_load_across_it_is_still_marked_where_its_clamped_edge_meets_a_free_one(tmp_path):
    """Fourth review, S2: the pulled strip with a hundredth of a newton across its top edge besides its 10 kN pull is solved as a shell,
    yet its clamped corner has a stress with no single value as the strip without that load does. Whether a plate is loaded in its plane
    is read from its loads and supports (`fields.loaded_in_plane`, fifth review S1): a force along its plane is there whatever acts across
    it, so its first failure is marked and said to depend on the mesh, 1.6118 on 4.2 mm elements."""
    data = solved_plate(tmp_path, loads=[{"region": "Edge-Top", "dof": 2, "total": 10000}, {"region": "Edge-Top", "dof": 3, "total": 0.01}])
    s = answered_whole(data)
    first = s["fpf"][s["earliest"]]
    assert data["kernel"] == "shell" and s["verdict"]["factor"] == pytest.approx(1.6118, abs=5e-5)
    assert first["at_held_corner"] and CORNER_SENTENCE in said_as_marked(data)


@pytest.mark.parametrize("across, mains", [
    (0.11, (1.6084, 1.4552, 1.2742, 1.0932)),
    (0.3, (1.6020, 1.4502, 1.2701, 1.0896)),
])
def test_a_strip_pulled_under_a_stray_load_across_it_is_said_to_depend_on_the_mesh_on_every_mesh(tmp_path, across, mains):
    """Fifth review, S1: the pulled strip with 0.11 N or 0.3 N across its top edge besides its 10 kN pull. Its first failure is at a
    clamped corner on every mesh and keeps falling, main's numbers by main's code on 4.2, 2.1, 1.05 and 0.525 mm elements, no halving
    taking less off than the one before, where a number that settles takes less each time. Read from how much it bends against how much it stretches at that corner, the share crossed 1 %
    as the mesh changed: 0.11 N was said to be at a held edge on 4.2 mm and to have no single value on 1.05 mm, and 0.3 N lost the
    sentence on every mesh. Read from its loads, a force along its plane, it has no single value on every mesh, as it does."""
    whole = []
    for size, main in zip((4.2, 2.1, 1.05, 0.525), mains):
        data = solved_plate(tmp_path, element_size=size, loads=[{"region": "Edge-Top", "dof": 2, "total": 10000}, {"region": "Edge-Top", "dof": 3, "total": across}])
        s = answered_whole(data)
        first = s["fpf"][s["earliest"]]
        assert data["kernel"] == "shell" and s["earliest"] == "tsai_hill" and s["verdict"]["factor"] == pytest.approx(main, abs=5e-5)
        assert min(math.dist(first["xy"], corner) for corner in ([0, 0], [25, 0])) < size
        assert first["at_held_corner"] and first["element"] in data["mesh"]["at_held_corners"] and CORNER_SENTENCE in said_as_marked(data)
        whole.append(first["factor"])
    assert whole[0] - whole[1] < whole[1] - whole[2] < whole[2] - whole[3]  # the steps never shrink: it does not settle


SETTLES = {  # plates loaded only out of their plane, each on three meshes, with their Tsai-Hill factors read at the clamped edge itself
    # (ADR-0108 amendment 7; read at the centroids, half an element in, they were 2.4512, 2.0735, 1.9317; 1.4409, 1.3387, 1.2822; and
    # 49.6327, 47.9540, 46.5804)
    "a pressure on a plate clamped along two opposite edges": ({**SQUARE, "supports": TWO_ENDS, "loads": [{"region": "Face", "pressure": 0.03}]},
                                                               (12.5, 6.25, 3.125), (2.0446, 1.8052, 1.7764)),
    "a pressure on a plate clamped along one edge": ({**SQUARE, "supports": [{"region": "Edge-Left", "dofs": CLAMPED}], "loads": [{"region": "Face", "pressure": 0.003}]},
                                                     (12.5, 6.25, 3.125), (1.2061, 1.1745, 1.1877)),
    "a moment": ({"loads": [{"region": "Edge-Top", "dof": 4, "total": 100}]}, (4.2, 2.1, 1.05), (45.9397, 45.3074, 44.9594)),
}


@pytest.mark.parametrize("case", SETTLES)
def test_a_plate_loaded_only_out_of_its_plane_settles_and_is_never_said_to_have_no_single_value_on_three_meshes(tmp_path, case):
    """Fifth review, S1: each plate has a clamped edge that ends at a free one and carries no load in its plane, so its stress there is
    finite: its factor settles, each halving moving it less than the one before (read at the edge, a peak some way in from the free edge
    may be passed by one mesh and met by the next, so the steps need not keep one sign), and on no mesh is anything marked where a held
    edge meets a free one; its first failure is said to be at a held edge on every mesh."""
    changes, sizes, mains = SETTLES[case]
    whole = []
    for size, main in zip(sizes, mains):
        data = solved_plate(tmp_path, **{**changes, "element_size": size})
        s = answered_whole(data)
        assert s["fpf"]["tsai_hill"]["factor"] == pytest.approx(main, abs=5e-5) and not data["mesh"]["at_held_corners"]
        assert not any(entry["at_held_corner"] for entry in marked(s)) and s["fpf"][s["earliest"]]["touches_held"]
        words = said_as_marked(data)
        assert HELD_EDGE_SENTENCE in words and "no single value" not in words
        whole.append(s["fpf"]["tsai_hill"]["factor"])
    assert abs(whole[0] - whole[1]) > abs(whole[1] - whole[2]) > 0.0


def test_an_unsymmetric_layup_pulled_in_its_plane_is_said_to_depend_on_the_mesh_as_it_bends(tmp_path):
    """Fifth review, S1: a [0/90/0/90] strip, a layup that bends as it stretches, clamped at one end and pulled by 10 kN in its plane. Its
    first failure is at a clamped corner, main's numbers by main's code: 0.5692, 0.5678, 0.5647 and 0.5591 on 4.2, 2.1, 1.05 and 0.525
    mm elements. The steps are small, but each halving takes about twice what the one before took, as a stress without a single value
    does, where a value that settles takes less each time: the force along its plane is there however the layup bends, and the answer
    says the number depends on the mesh, the same rule as for a symmetric layup."""
    whole = []
    for size, main in zip((4.2, 2.1, 1.05, 0.525), (0.5692, 0.5678, 0.5647, 0.5591)):
        data = solved_plate(tmp_path, angles=[0, 90, 0, 90], symmetric="no", element_size=size)
        s = answered_whole(data)
        first = s["fpf"][s["earliest"]]
        assert data["kernel"] == "shell" and s["earliest"] == "tsai_hill" and s["verdict"]["factor"] == pytest.approx(main, abs=5e-5)
        assert first["at_held_corner"] and min(math.dist(first["xy"], corner) for corner in ([0, 0], [25, 0])) < size
        assert CORNER_SENTENCE in said_as_marked(data)
        whole.append(first["factor"])
    assert 0.0 < whole[0] - whole[1] < whole[1] - whole[2] < whole[2] - whole[3]


def test_whether_a_plate_is_loaded_in_its_plane_is_read_from_its_loads_and_supports_alone(tmp_path):
    """`fields.loaded_in_plane`: a force along x or y, or a support moved along x or y, loads a plate in its plane, whatever else acts on
    it; a pressure, a force along z, a moment, a move along z or a set rotation does not. The same deck gives the same answer on any mesh,
    since nothing of the solve is read."""
    from anisotropy_fea.fields import loaded_in_plane
    for changes, expected in [({}, True), ({"loads": [{"region": "Edge-Top", "dof": 2, "total": 10000}, {"region": "Edge-Top", "dof": 3, "total": 0.3}]}, True),
                              ({"loads": [{"region": "Edge-Top", "dof": 1, "total": 200}]}, True),
                              ({"supports": [BOTTOM, {"region": "Edge-Top", "dofs": [1], "value": 0.5}], "loads": []}, True),
                              ({"angles": [0, 90, 0, 90], "symmetric": "no"}, True),
                              ({"loads": [{"region": "Face", "pressure": 0.01}]}, False), ({"loads": [{"region": "Edge-Top", "dof": 3, "total": 2}]}, False),
                              ({"loads": [{"region": "Edge-Top", "dof": 4, "total": 100}]}, False),
                              ({"supports": [BOTTOM, {"region": "Edge-Top", "dofs": [3], "value": 5.0}], "loads": []}, False),
                              ({"supports": [BOTTOM, {"region": "Edge-Top", "dofs": [4], "value": 0.05}], "loads": []}, False)]:
        for size in (4.2, 2.1):
            deck, _ = plate_deck(tmp_path, **changes, element_size=size)
            assert loaded_in_plane(deck) is expected, changes


def test_an_edge_held_along_it_by_one_support_and_across_it_by_another_is_a_held_edge(tmp_path):
    """Fourth review, minor: the [0]s strip clamped along its bottom as two supports, one holding y and every rotation and one holding x
    over the same row, is held in both directions there as the strip clamped by one support is, and reads the same answer, 2.1183 on 6.25
    mm elements, in the second element along its clamped end: marked at a held edge, where it was left unmarked when only a support that
    holds both directions by itself counted."""
    split = solved_plate(tmp_path, angles=[0], element_size=6.25, regions=[{"name": "Row", "x0": 0, "x1": 25, "y0": 0, "y1": 0.1}],
                         supports=[{"region": "Edge-Bottom", "dofs": [2, 3, 4, 5, 6]}, {"region": "Row", "dofs": [1]}])
    s = answered_whole(split)
    first = s["fpf"][s["earliest"]]
    assert s["verdict"]["factor"] == pytest.approx(2.1183, abs=5e-5)
    assert first["touches_held"] and first["place"] == "at a held edge" and HELD_EDGE_SENTENCE in said_as_marked(split)


def test_a_held_pad_has_four_convex_corners_and_a_held_hole_none(tmp_path):
    """A region held inside the plate ends at its corners as a held edge ends at a free one (`fields.held_region_corners`): the four
    corners of the 20 mm pad, and no node along its sides or inside it. The rim of a held hole is smooth, with nothing held inside it."""
    from anisotropy_fea.fields import held_region_corners
    deck, solution = plate_deck(tmp_path, **PAD, element_size=5)
    xy = sorted((round(float(solution.mesh.xy[i, 0]) * 1e3, 6), round(float(solution.mesh.xy[i, 1]) * 1e3, 6)) for i in held_region_corners(deck, solution.mesh))
    assert xy == [(90.0, 140.0), (90.0, 160.0), (110.0, 140.0), (110.0, 160.0)]
    deck, solution = plate_deck(tmp_path, **HELD_RING, element_size=5)
    assert held_region_corners(deck, solution.mesh) == set()


def test_a_quarter_model_cut_at_two_symmetry_planes_gives_the_full_plates_answer(tmp_path):
    """A 200 mm square [0/90]s plate clamped all round under 0.03 MPa, and its quarter with a symmetry plane on its left and bottom edges:
    one plate, one answer. A clamped edge that meets a symmetry plane goes on clamped across it, and two symmetry planes that meet are
    the plate's middle: neither is where a held edge meets a free one."""
    square = {"length": 200, "width": 200, "angles": [0, 90], "loads": [{"region": "Face", "pressure": 0.03}]}
    full = solved_plate(tmp_path, **square, element_size=12.5, supports=[{"region": f"Edge-{side}", "dofs": CLAMPED} for side in ("Bottom", "Top", "Left", "Right")])
    cut_at_two_planes = {**square, "length": 100, "width": 100, "element_size": 12.5,
                         "supports": [{"region": "Edge-Right", "dofs": CLAMPED}, {"region": "Edge-Top", "dofs": CLAMPED},
                                      {"region": "Edge-Left", "dofs": X_SYMMETRY}, {"region": "Edge-Bottom", "dofs": Y_SYMMETRY}]}
    assert ends_of(tmp_path, **cut_at_two_planes) == []
    quarter = solved_plate(tmp_path, **cut_at_two_planes)
    whole, cut = answered_whole(full), answered_whole(quarter)
    assert cut["verdict"]["earliest"] == whole["verdict"]["earliest"]
    assert cut["verdict"]["factor"] == pytest.approx(whole["verdict"]["factor"], rel=1e-9)  # 0.8143 on this mesh, at the middle of a clamped edge
    for criterion, entry in whole["fpf"].items():
        assert cut["fpf"][criterion]["factor"] == pytest.approx(entry["factor"], rel=1e-9) and (cut["fpf"][criterion]["ply"], cut["fpf"][criterion]["face"]) == (entry["ply"], entry["face"])


def test_the_plate_clamped_along_two_opposite_edges_under_pressure_reads_the_element_on_its_clamped_edge(tmp_path):
    """The second review's plate: the whole model's first failure is on the clamped edge, some way in from the free edge and not in the
    corner element, read at the edge itself (ADR-0108 amendment 7), and it is the answer."""
    s = answered_whole(solved_plate(tmp_path, **LEAVES_ITS_PLANE["a pressure on a plate clamped along two opposite edges"]))
    first = s["fpf"]["tsai_hill"]
    assert s["verdict"]["earliest"] == "tsai_hill" and s["verdict"]["factor"] == first["factor"]
    assert first["index"] == pytest.approx(0.4891, abs=5e-5)  # 16 elements a side; 0.4165, 0.4891, 0.5539, 0.5629 on 8 to 64 (at the
    # centroids, half an element in: 0.3252, 0.4080, 0.4823, 0.5177, 0.5354, 0.5441 on 8 to 200)
    x, y = first["xy"]
    assert min(y, 200 - y) == pytest.approx(0.0, abs=1e-9) and min(x, 200 - x) == pytest.approx(18.75)  # on a clamped edge, the second element in


STRETCH = {"length": 200, "width": 100, "regions": [{"name": "Held", "x0": 25, "x1": 75, "y0": 0, "y1": 0.1}],  # the nodes of the bottom edge from x = 25 to 75 mm
           "supports": [{"region": "Held", "dofs": CLAMPED}], "loads": [{"region": "Edge-Top", "dof": 2, "total": 40000}]}


def test_a_held_stretch_in_the_middle_of_an_edge_ends_twice_and_its_answer_there_is_said_to_depend_on_the_mesh(tmp_path):
    """A plate held over the middle half of one edge and pulled square to it: the held stretch ends twice in the middle of that edge, and
    the first failure is in the element at an end, main's number on each mesh, 1.0541, 0.8048 and 0.5487 on 12.5, 6.25 and 3.125 mm."""
    assert ends_of(tmp_path, **STRETCH, element_size=12.5) == [(25.0, 0.0), (75.0, 0.0)]
    whole = []
    for size in (12.5, 6.25, 3.125):
        data = solved_plate(tmp_path, **STRETCH, element_size=size)
        s = answered_whole(data)
        first = s["fpf"]["tsai_hill"]
        assert min(math.dist(first["xy"], end) for end in ([25.0, 0.0], [75.0, 0.0])) < size and first["at_held_corner"]
        assert CORNER_SENTENCE in said_as_marked(data)
        whole.append(first["factor"])
    assert whole == pytest.approx([1.0541, 0.8048, 0.5487], abs=5e-5)  # main's answer on each mesh, by main's own code


def test_a_strip_on_rollers_stretched_by_a_moved_edge_has_no_held_edge_and_one_factor_on_every_mesh(tmp_path):
    """A roller edge and an edge moved along the pull alone end at the free edges as a symmetry plane does: the stress there is finite, and
    nothing is marked. The strip stretches evenly, and the whole model's Tsai-Hill factor is 3.8383 on 5 mm elements and on 2.5 mm."""
    rollers = {"regions": [{"name": "Pin", "x0": 0, "x1": 0.1, "y0": 0, "y1": 0.1}], "loads": [],
               "supports": [{"region": "Edge-Bottom", "dofs": [2]}, {"region": "Pin", "dofs": [1]}, MOVED_FAR_EDGE]}
    for size in (5, 2.5):
        data = solved_plate(tmp_path, **rollers, element_size=size)
        s = answered_whole(data)
        assert s["fpf"]["tsai_hill"]["factor"] == pytest.approx(3.8383, abs=5e-5)
        assert not any(entry["touches_held"] or entry["at_held_corner"] for entry in marked(s))
        words = said_as_marked(data)
        assert "held edge" not in words and "single value" not in words


HOLED = {"length": 200, "width": 100, "element_size": 5, "hole_diameter": 20, "hole_circumferential": 32, "hole_radial": 6,
         "loads": [{"region": "Edge-Top", "dof": 2, "total": 40000}]}


def test_a_pulled_plate_with_a_hole_is_answered_at_the_hole_with_nothing_said_of_its_held_edge(tmp_path):
    """A 100 by 200 mm plate with a 20 mm hole, clamped at one end and pulled at the other: its first failure is at the edge of the hole,
    the plate's own stress concentration with a finite value its ring of elements resolves, far from the clamped end: no mark, nothing said.
    0.6239 with the 32 nodes and 6 rings stated, 0.5757 since the hole gets the 64 and 12 that resolve it (ADR-0030 amendment 10), both
    read at the centroids of the first ring; 0.5436 read at the hole's edge itself, the strain carried there from the centroids behind it
    (ADR-0085 amendment 2)."""
    data = solved_plate(tmp_path, **HOLED)
    s = answered_whole(data)
    first = s["fpf"]["tsai_hill"]
    assert first["factor"] == pytest.approx(0.5436, abs=5e-5) and first["edge_point"] is not None
    assert 9.98 < math.dist(first["xy"], [50.0, 100.0]) <= 10.0  # the middle of an element side on the hole's edge
    assert not first["touches_held"] and not first["at_held_corner"]
    said_as_marked(data)


# ---------------------------------------------------------------------------- a plate with no grips is not described with grips (ADR-0108 amendment 4)

TAB_PLATE_HELD_AT_ITS_EDGES = {"tab_length": 50, "element_size": 2.5}  # tab regions and a Gauge set, held along its end edges, not over its tabs


@pytest.mark.parametrize("case", ["clamped along two opposite edges under pressure", "clamped at one end, the far edge moved along the pull",
                                  "a quarter model with two symmetry planes", "with tab regions, clamped along its end edges, the far one moved along the pull",
                                  "with tab regions, clamped along its end edges, under pressure", "with tab regions, clamped along one edge and pulled"])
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
                   **TAB_PLATE_HELD_AT_ITS_EDGES, "supports": TWO_ENDS, "loads": [{"region": "Face", "pressure": 0.01}]},
               "with tab regions, clamped along one edge and pulled": {"tab_length": 50, "element_size": 5}}[case]  # the pulled strip
    data = solved_plate(tmp_path, **changes)
    s = answered_whole(data)
    assert s["gauge_reading"] is None and s["fpf_gauge"] == {} and data["mesh"]["gauge_elements"] is None
    assert all(not f["touches_grip"] and not f["near_tab"] and not any(word in f["place"] for word in GRIP_WORDS) for f in s["fpf"].values())
    assert not any(peak[name]["touches_grip"] for peak in s["ply_peaks"] for name in ("S11", "S22", "S12")) and data["mesh"]["held_elements"] == []
    assert s["reaction"]["set"] in ("the supports", "the moved region") and s["clt"] is None
    said_as_marked(data)


# ------------------------------------------------- a plate's first failure at a held edge is said so, never as a grip's (ADR-0108 amendment 5)

CLAMPED_ALL_ROUND = {"length": 200, "width": 200, "loads": [{"region": "Face", "pressure": 0.03}],
                     "supports": [{"region": f"Edge-{side}", "dofs": CLAMPED} for side in ("Bottom", "Top", "Left", "Right")]}


def on_an_edge(xy, size, length=200.0, width=200.0):
    """Whether an element of a structured mesh of `size` with its centroid at `xy` (mm) has a node on the plate's outline."""
    return min(xy[0], width - xy[0], xy[1], length - xy[1]) < size


def test_a_plates_first_failure_at_a_held_edge_is_marked_and_said_so(tmp_path):
    """The second review's 200 mm square [45/0/-45/90]s plate clamped all round under 0.03 MPa. On 12.5 mm elements its first failure is in
    an element on a clamped edge, away from the corners: main called it "at the edge of a gripped tab". The stress there is finite and is
    read at the edge itself (ADR-0108 amendment 7): the Tsai-Hill factor is 2.8017, 2.7379, 2.7296, 2.7120 and 2.6959 on 25, 12.5, 6.25,
    3.125 and 1.5625 mm. Read half an element in, at the centroids, it was 3.8646, 3.2520, 2.9768 and 2.8394 on 12.5 to 1.5625 mm, and
    on 25 mm the first failure was the plate's middle at 5.2878, nothing said. It is marked `touches_held`, its place is "at a held edge",
    never a grip's, and its sentence says the stress there changes as the mesh is refined. Each ply peak is marked where its element
    touches the clamped edge. No edge meets a free one, so nothing is said to have no single value."""
    data = solved_plate(tmp_path, **CLAMPED_ALL_ROUND, element_size=12.5)
    s = answered_whole(data)
    first = s["fpf"][s["earliest"]]
    assert s["verdict"]["factor"] == pytest.approx(2.7379, abs=1e-4)
    assert first["touches_held"] is True and first["touches_grip"] is False and first["place"] == "at a held edge"
    assert on_an_edge(first["xy"], 12.5) and min(math.dist(first["xy"], corner) for corner in ([0, 0], [200, 0], [0, 200], [200, 200])) > 50
    assert all(entry["touches_held"] == on_an_edge(entry["xy"], 12.5) and not entry["at_held_corner"] for entry in marked(s))
    words = said_as_marked(data)
    assert words.count(HELD_EDGE_SENTENCE) == len(s["fpf"]) and "at a held edge" in words and "no single value" not in words, words
    # on 25 mm elements, the workspace's default, the first failure is at the clamped edge too (2.8017), marked and said so: read at
    # the centroids it was the plate's middle (5.2878), which touches no held node, with nothing said
    coarse = solved_plate(tmp_path, **CLAMPED_ALL_ROUND, element_size=25)
    c = answered_whole(coarse)
    assert c["verdict"]["factor"] == pytest.approx(2.8017, abs=1e-4)
    assert c["fpf"][c["earliest"]]["touches_held"] is True and c["fpf"][c["earliest"]]["place"] == "at a held edge"
    assert HELD_EDGE_SENTENCE in said_as_marked(coarse)


def test_a_symmetry_plane_is_no_held_edge(tmp_path):
    """The quarter of a [0/90]s square clamped all round under pressure, cut at two symmetry planes: an element on a symmetry plane, or at
    the corner where the two meet (the plate's middle, held in x by one plane and in y by the other), touches no held edge. Only the
    clamped edges, on the right and at the top, mark their elements."""
    quarter = {"length": 100, "width": 100, "element_size": 12.5, "angles": [0, 90], "loads": [{"region": "Face", "pressure": 0.03}],
               "supports": [{"region": "Edge-Right", "dofs": CLAMPED}, {"region": "Edge-Top", "dofs": CLAMPED},
                            {"region": "Edge-Left", "dofs": X_SYMMETRY}, {"region": "Edge-Bottom", "dofs": Y_SYMMETRY}]}
    s = solved_plate(tmp_path, **quarter)["summary"]
    clamped = lambda xy: max(xy) > 100 - 12.5  # noqa: E731  a node on x = 100 or y = 100
    pairs = [(entry["touches_held"], clamped(entry["xy"])) for entry in marked(s)]
    assert all(held == on_clamp for held, on_clamp in pairs) and (True, True) in pairs and (False, False) in pairs
    assert not any(entry["at_held_corner"] for entry in marked(s))


def test_a_moment_typed_in_newton_millimetres_is_that_many_newton_millimetres_on_the_plate(tmp_path):
    """A total on a turn (dof 4 to 6) is a moment, so it changes units as force times length (it changed as a force alone, so 2000
    N mm typed in mm-MPa became 2000 N m). A strip 25 mm wide clamped at y = 0 with 2000 N mm about x on its far edge carries the same
    moment all along it: M_y per unit width is 2 N m over 0.025 m, 80 N, at every element away from its ends, and the clamp's turning
    reactions add up to the 2 N m."""
    deck, solution = plate_deck(tmp_path, loads=[{"region": "Edge-Top", "dof": 4, "total": 2000}])
    centres = solution.mesh.xy[solution.mesh.connectivity].mean(axis=1)
    middle = (centres[:, 1] > 0.05) & (centres[:, 1] < 0.2)
    assert np.abs(solution.moment[middle, 1]) == pytest.approx(np.full(middle.sum(), 80.0), rel=0.02)
    held = np.abs(solution.mesh.xy[:, 1]) < 1e-9
    assert abs(solution.reaction[held, 3].sum()) == pytest.approx(2.0, rel=1e-6)
