"""A pressure that varies over a plate's region (ADR-0054 amendment 2): a double half-sine laid over the region's rectangle, each element
carrying the sine's mean over it. The plate stated with it reproduces the cross-ply Navier case's own deck and number; the total force is
the sine's integral; the three deck writers give every element its own line; the values file and the spec take the distribution and
refuse what they must by name."""

import json
import math
from pathlib import Path

import numpy as np
import pytest

from anisotropy_fea import paths
from anisotropy_fea.abaqus_reader import parse_deck, read_deck
from anisotropy_fea.cases import load_case
from anisotropy_fea.checks import setup_checklist
from anisotropy_fea.femodel import build_model, element_means
from anisotropy_fea.fields import applied_loading
from anisotropy_fea.intake import FormInput, plate_lists, read_values, values_of_spec
from anisotropy_fea.kernel import solve_deck
from anisotropy_fea.model import to_si as deck_to_si
from anisotropy_fea.preview import preview_data
from anisotropy_fea.spec import SpecError, parse_spec, region_bounds, to_si
from anisotropy_fea.write_abaqus import write_abaqus
from anisotropy_fea.write_ansys import write_ansys
from anisotropy_fea.write_calculix import write_calculix

CASE = paths.CASES / "plate-ss-cross-ply-sinusoidal-navier.toml"
PLATE_VALUES = paths.ROOT / "tests" / "fixtures" / "studio-plate" / "values.json"

# the cross-ply Navier case (fea/tools/plate_closed_forms.py) stated as a plate: 100 mm square IM7/8552 fixture plies [0/90]s with 0 along
# x, 32 x 32 elements, w and the rotation about the edge's normal held on every edge, the in-plane rigid motions pinned at two corners, and
# q0 = 0.01 MPa toward +z as a double half-sine. The plate counts its angles from its length axis y, so the case's 0 (along x) is 90 here.
PLATE = """
title = "TST-PLT-L1, plate: the cross-ply Navier case under a sine pressure"
kind = "plate"
units = "mm-MPa"
[coupon]
designation = "TST-PLT-L1"
standard = "none"
size_from = "the validation case plate-ss-cross-ply-sinusoidal-navier"
team_model = "not built yet"
test_data = "none"
[geometry]
length = 100.0
width = 100.0
[mesh]
mesher = "structured"
element_order = 1
nx = 32
ny = 32
[layup]
angles = [90, 0]
angles_from = "length"
symmetric = true
ply_thickness = 0.18288
[material]
E1 = 162095.74
E2 = 8963.18
G12 = 4688.43
nu12 = 0.316
[material.transverse]
G13 = 4688.43
G23 = 3000.0
plane_stress = true
transverse_isotropy = true
[[supports]]
region = "Edge-Left"
dofs = [3, 4]
[[supports]]
region = "Edge-Right"
dofs = [3, 4]
[[supports]]
region = "Edge-Bottom"
dofs = [3, 5]
[[supports]]
region = "Edge-Top"
dofs = [3, 5]
[[supports]]
region = "Corner-Origin"
dofs = [1, 2]
[[supports]]
region = "Corner-X"
dofs = [2]
[[loads]]
region = "Face"
pressure = -0.01
distribution = "sine"
[[regions]]
name = "Corner-Origin"
x0 = 0.0
x1 = 0.1
y0 = 0.0
y1 = 0.1
[[regions]]
name = "Corner-X"
x0 = 99.9
x1 = 100.0
y0 = 0.0
y1 = 0.1
[probes]
nodes = { centre = [50.0, 50.0] }
[output]
fpf_criteria = []
abaqus = { field_preselect = true, node_print = true, el_print = true }
calculix = { node_print = true, el_print = true, frd = true, el_print_global = true }
"""


def plate(text: str = PLATE):
    return to_si(parse_spec(text, "sine-plate.toml"))


def test_each_element_carries_the_sines_mean_so_the_total_force_is_its_integral():
    spec = plate()
    model = build_model(spec)
    (pressure,) = model.pressures
    assert pressure.varies and pressure.distribution == "sine" and pressure.value == pytest.approx(-0.01e6)
    assert len(pressure.elements) == model.mesh.element_count == 1024
    a = 0.1
    alpha = math.pi / a
    # the mean of the sine over each square element, in closed form, as the case's deck writes it
    xy = model.mesh.xy[model.mesh.corners[list(pressure.elements)]]
    x0, x1, y0, y1 = xy[:, :, 0].min(axis=1), xy[:, :, 0].max(axis=1), xy[:, :, 1].min(axis=1), xy[:, :, 1].max(axis=1)
    exact = -0.01e6 * (np.cos(alpha * x0) - np.cos(alpha * x1)) / (alpha * (x1 - x0)) * (np.cos(alpha * y0) - np.cos(alpha * y1)) / (alpha * (y1 - y0))
    assert np.array(pressure.values) == pytest.approx(exact, rel=1e-9)
    total = sum(v * (a / 32) ** 2 for v in pressure.values)
    assert total == pytest.approx(-0.01e6 * 4 * a * a / math.pi ** 2, rel=1e-9)  # the integral of the sine over the plate
    assert region_bounds(spec, "Face") == pytest.approx((0.0, 0.1, 0.0, 0.1))
    assert region_bounds(spec, "Corner-X") == pytest.approx((0.0999, 0.1, 0.0, 0.0001))
    # a constant comes back as itself on any quadrilateral
    assert element_means(model.mesh, np.arange(4), lambda x, y: np.full_like(x, 3.0)) == pytest.approx([3.0] * 4)


def test_the_sine_plate_reproduces_the_cross_ply_navier_case(tmp_path):
    spec = plate()
    model = build_model(spec)
    deck_text = write_abaqus(model)
    assert deck_text.count(", P, ") == 1024 and f"{model.instance}.1, P, " in deck_text  # one line per element, by its label
    path = tmp_path / "plate.inp"
    path.write_text(deck_text, encoding="utf-8")
    ours = solve_deck(read_deck(path, spec.units))
    case = load_case(CASE)
    fixture = solve_deck(read_deck(paths.CASES / case["mesh"]["deck"], case["units"]))
    centre = model.probe_nodes["centre"]
    w = ours.displacement[centre, 2] * 1e3
    w_case = float(case["expected"]["w"]["Plate-1.545"][0])
    assert w > 0  # a negative pressure pushes toward +z, as the case's load
    assert w == pytest.approx(w_case, rel=case["expected"]["tolerance"])  # the Navier solution with transverse shear deformation
    assert w == pytest.approx(fixture.displacement[:, 2].max() * 1e3, rel=1e-8)  # the case's own deck on the same mesh: the same loads
    assert ours.total_reaction[2] == pytest.approx(-0.01e6 * 4 * 0.1 ** 2 / math.pi ** 2, rel=1e-8)  # the supports hold back the whole sine
    applied = applied_loading(read_deck(path, spec.units), ours)
    assert applied["control"] == "pressure" and applied.get("varies") and abs(applied["value"]) < 0.01e6
    assert abs(applied["value"]) == pytest.approx(0.01e6, rel=4e-3)  # the largest element mean, an element beside the middle node


def test_the_three_writers_give_every_element_its_own_pressure_in_their_own_sign():
    model = build_model(plate())
    (pressure,) = model.pressures
    first, value = pressure.elements[0] + 1, pressure.values[0] * 1e-6  # MPa
    abaqus = write_abaqus(model)
    assert f"{model.instance}.{first}, P, " in abaqus and "a sine pressure" in abaqus
    back = deck_to_si(parse_deck(abaqus), "mm-MPa")
    loads = back.steps[0].dloads
    assert len(loads) == 1024 and loads[0].value == pytest.approx(value * 1e6, rel=1e-9)  # the reader's sign is the spec's
    calculix = write_calculix(build_model(plate().model_copy(update={"mesh": plate().mesh.model_copy(update={"element_order": 2})})))
    lines = calculix.split("*DLOAD\n", 1)[1].splitlines()
    assert lines[0].split(", ")[1] == "P" and float(lines[0].split(", ")[2]) == pytest.approx(-value, rel=1e-9)  # positive along the normal
    ansys = write_ansys(model)
    sfe = [line for line in ansys.splitlines() if line.startswith("SFE,")]
    assert len(sfe) == 1024 and sfe[0].startswith(f"SFE,{first},2,PRES,,") and float(sfe[0].rsplit(",", 1)[1]) == pytest.approx(value, rel=1e-9)


def test_the_check_preview_and_values_file_say_and_keep_the_distribution(tmp_path):
    data = json.loads(PLATE_VALUES.read_text(encoding="utf-8"))
    data["loads"] = [{"region": "Face", "pressure": -0.01, "distribution": "sine"}]
    path = tmp_path / "sine.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    checklist, model, _ = setup_checklist(read_values(path), tmp_path / "root", ccx=lambda: None, tectonic=lambda: None)
    items = {item.id: item for item in checklist.items}
    assert items["load"].state == "pass" and "pressure of -0.01 MPa on Face at its middle, falling as a double half-sine" in items["load"].message
    assert model.pressures[0].varies and len(model.pressures[0].values) == model.mesh.element_count
    preview = preview_data(model)
    assert [ld["distribution"] for ld in preview["loads"]] == ["sine"]
    values = values_of_spec(plate())
    assert values["loads"] == [{"region": "Face", "pressure": pytest.approx(-0.01), "distribution": "sine"}]


def test_a_distribution_is_refused_on_a_force_and_by_name_when_unknown():
    force = PLATE.replace('pressure = -0.01\ndistribution = "sine"', 'dof = 3\ntotal = 10.0\ndistribution = "sine"')
    with pytest.raises(SpecError, match="a distribution belongs to a pressure"):
        plate(force)
    with pytest.raises(Exception, match="distribution"):
        plate(PLATE.replace('distribution = "sine"', 'distribution = "triangle"'))
    problems: list[str] = []
    form = FormInput(path=Path("values.json"), version="0.9", cells={}, lists={"supports": [{"region": "Edge-Left", "dofs": [3]}],
                     "loads": [{"region": "Face", "pressure": 1.0, "distribution": "sine"}, {"region": "Face", "pressure": 1.0, "distribution": "triangle"}]})
    supports, loads, regions = plate_lists(form, problems, None, None)
    assert loads == [{"region": "Face", "pressure": 1.0, "distribution": "sine"}]
    assert any("Loads: entry 2 (Face) has a distribution 'triangle', not one of uniform, sine" in p for p in problems)
