"""A flat rectangular panel on the one model is stated as the plate the plate page holds (`part_as_plate`, ADR-0206 amendment 12).

Three things are held. The mapping's own rules, on panels the CAD agent's drawing makes (`drawn_part`), with side A up and turned
over. The solver input: the values mapped from the one model and the same plate typed as the plate page types it are checked, built
and written as one deck, byte for byte, for our kernel and for CalculiX. And the physics, which a deck compared with itself cannot
hold: the part's own solve of the model and the plate engine's solve of the mapped values move the same points the same way, on an
unsymmetric, unbalanced laminate whose every coupling is awake, so a wrong sign of an angle, a stack counted from the wrong side, a
pressure on the wrong face or a force along the wrong axis shows.

The plate kind is offered here as in every test (`conftest.every_test_offered`). Skips with a reason when Gmsh is not installed.
"""

from __future__ import annotations

import copy
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent))
from test_part_solve import MATERIAL, PLY_MM, STUDIO, clamped, needs_gmsh, part, pulled, setup  # noqa: E402

from anisotropy_engine.library import library_material
from anisotropy_fea import convergence
from anisotropy_fea.drawn_part import SCHEMA as DRAWN, draw_part, read_drawn_part
from anisotropy_fea.femodel import build_model
from anisotropy_fea.intake import FORM_VERSION, check_form, designation_for, read_values, spec_from_values
from anisotropy_fea.mesher import gmsh_available
from anisotropy_fea.part_as_plate import plate_of
from anisotropy_fea.part_map import read_part_map
from anisotropy_fea.part_shell import solve_on_our_shell
from anisotropy_fea.spec import to_si
from anisotropy_fea.write_abaqus import write_abaqus
from anisotropy_fea.write_calculix import write_calculix

WIDTH, LENGTH = 120.0, 200.0  # the panel: across x and along y, mm
EVERY = [30, 0, -45, 90]  # from side A: unsymmetric and unbalanced, so stretching, bending and twisting all couple
ALONG_X = (1, 0, 0)


@pytest.fixture(scope="module")
def panels(tmp_path_factory) -> dict[str, tuple[Path, dict]]:
    """The panel, the panel with a hole at its middle and the panel with a hole off its middle, drawn once as the CAD agent draws."""
    if gmsh_available() is None:
        pytest.skip("Gmsh is not available")
    folder = tmp_path_factory.mktemp("panels")

    def drawn(name: str, holes: list) -> tuple[Path, dict]:
        stated = {"schema": DRAWN, "panel": {"length_mm": LENGTH, "width_mm": WIDTH}, "holes": [{"diameter_mm": d, "at_mm": at} for d, at in holes]}
        path = draw_part(read_drawn_part(stated), folder / f"{name}.step")
        return path, read_part_map(path)

    return {"panel": drawn("panel", []), "holed": drawn("holed", [(20.0, [WIDTH / 2, LENGTH / 2])]),
            "off": drawn("off", [(20.0, [40.0, 60.0])])}


def edge(mapped: dict, name: str) -> tuple[str, str]:
    """The panel's edge by the side it lies on: left and right at the least and the greatest x, bottom and top at those of y."""
    x, y = {"left": (0.0, LENGTH / 2), "right": (WIDTH, LENGTH / 2), "bottom": (WIDTH / 2, 0.0), "top": (WIDTH / 2, LENGTH)}[name]
    (found,) = [e["id"] for e in mapped["walls"][0]["edges"] if abs(e["centre_mm"][0] - x) < 1e-6 and abs(e["centre_mm"][1] - y) < 1e-6]
    return "W1", found


def pressed(kpa: float, side: str, **more) -> dict:
    return {"id": "L9", "is": "pressure", "on": ["W1"], "pressure_kPa": kpa, "pushes_on": side, **more}


def spec_of(values: dict, folder: Path, name: str = "values.json"):
    """The values checked and made a spec, as a run does."""
    path = folder / name
    path.write_text(json.dumps(values), encoding="utf-8")
    checked = check_form(read_values(path))
    return to_si(spec_from_values(checked, designation_for(checked, folder), name))


@needs_gmsh
@pytest.mark.parametrize("side_a_up", [True, False], ids=["side A up", "side A turned over"])
def test_a_panel_is_stated_in_the_plates_own_words(panels, side_a_up):
    _, mapped = part(panels, "holed", side_a_up)
    stated = setup(["W1"], EVERY, clamped(edge(mapped, "left")) + [
        {"id": "S2", "on": [{"wall": "W1", "edge": edge(mapped, "top")[1]}], "holds": "simply supported"},
        {"id": "S3", "on": [{"wall": "W1", "edge": edge(mapped, "right")[1]}], "holds": "held", "freedoms": ["rz", "x"]},
        {"id": "S4", "on": [{"wall": "W1", "edge": edge(mapped, "bottom")[1]}], "holds": "symmetry", "normal": "y"}],
        pulled((300, 0, -5), edge(mapped, "right"), edge(mapped, "top")) + [pressed(2.0, "side_a", distribution="sine")],
        zero=ALONG_X, criterion="tsai-hill", probes=[{"id": "P1", "wall": "W1", "at_mm": [10, 10, 0]}])
    found = plate_of(mapped, stated, element_size_mm=5.0)
    assert found.reasons == () and found.left_out == ("its probes, the points where the part's solve reads a displacement",)
    assert found.values == {
        "form_version": FORM_VERSION, "input": "plate", "test": "plate", "length": LENGTH, "width": WIDTH, "hole_diameter": 20.0,
        # a plate lists from the bottom and counts from y: side A up, the stack is turned over and every angle is 90 degrees less;
        # side A down, the stack stands and each angle's turn is the other way seen from above
        "angles": [0.0, 45.0, 90.0, -60.0] if side_a_up else [60.0, 90.0, -45.0, 0.0],
        "symmetric": "no", "ply_thickness": PLY_MM, "library": MATERIAL,
        "criteria": "tsai-hill", "element_size": 5.0,
        "supports": [{"region": "Edge-Left", "dofs": [1, 2, 3, 4, 5, 6]}, {"region": "Edge-Top", "dofs": [1, 3, 5]},
                     {"region": "Edge-Right", "dofs": [1, 6]}, {"region": "Edge-Bottom", "dofs": [2, 4, 6]}],
        # the total is shared by the edges' lengths, 200 mm on the right and 120 mm on the top
        "loads": [{"region": "Edge-Right", "dof": 1, "total": 187.5}, {"region": "Edge-Right", "dof": 3, "total": -3.125},
                  {"region": "Edge-Top", "dof": 1, "total": 112.5}, {"region": "Edge-Top", "dof": 3, "total": -1.875},
                  {"region": "Face", "pressure": 0.002 if side_a_up else -0.002, "distribution": "sine"}],
        "regions": []}


@needs_gmsh
def test_a_material_of_the_setups_own_and_a_stack_of_unequal_plies_are_stated_by_their_numbers(panels):
    _, mapped = part(panels, "panel")
    stated = setup(["W1"], [0, 90], clamped(edge(mapped, "bottom"), holds="pinned"), pulled((0, 100, 0), edge(mapped, "top")), zero=(0, 1, 0),
                   materials=[{"id": "M1", "name": "Shop prepreg", "E1_MPa": 140000.0, "E2_MPa": 9000.0, "G12_MPa": 5000.0, "nu12": 0.3,
                               "G23_MPa": 3300.0, "source": "the shop's datasheet"}])
    stated["regions"][0]["plies"] = [{"material": "M1", "angle_degrees": 0, "thickness_mm": 0.2},
                                     {"material": "M1", "angle_degrees": 90, "thickness_mm": 0.125}]
    values = plate_of(mapped, stated).values
    assert values["angles"] == [90.0, 0.0] and values["ply_thickness"] == [0.125, 0.2] and "element_size" not in values
    assert {key: values[key] for key in values if key.startswith("own_") or key in ("G13", "G23", "criteria")} == {
        "own_name": "Shop-prepreg", "own_E1": 140000.0, "own_E2": 9000.0, "own_G12": 5000.0, "own_nu12": 0.3,
        "own_source": "the shop's datasheet", "G13": 5000.0, "G23": 3300.0, "criteria": "none"}
    assert "library" not in values and values["supports"] == [{"region": "Edge-Bottom", "dofs": [1, 2, 3]}]
    spec_of(values, Path(panels["panel"][0]).parent, "own.json")  # the plate's own check takes it
    # a library dataset the plate page does not read is stated by its own constants, and the one it reads by the material's id
    other = "ncamp-im7-8552-2019-rtd-measured-v1"
    for ply in stated["regions"][0]["plies"]:
        ply.update(material=MATERIAL, dataset=other)
    values = plate_of(mapped, stated).values
    lamina = library_material(MATERIAL, other).lamina
    assert "library" not in values and values["own_name"] == f"{MATERIAL}-{other}" and values["own_F1t"] == lamina.strengths.F1t / 1e6
    assert (values["own_E1"], values["G13"], values["G23"]) == (lamina.E1 / 1e6, lamina.G12 / 1e6, lamina.E2 / 3e6)
    assert values["criteria"] == "maximum stress"
    spec_of(values, Path(panels["panel"][0]).parent, "dataset.json")
    for ply in stated["regions"][0]["plies"]:
        ply.update(dataset=library_material(MATERIAL).dataset_id)
    assert plate_of(mapped, stated).values["library"] == MATERIAL


@needs_gmsh
def test_what_makes_a_model_no_plate_is_said_in_a_sentence(panels):
    _, mapped = part(panels, "panel")
    left, right = edge(mapped, "left"), edge(mapped, "right")
    good = setup(["W1"], EVERY, clamped(left), pulled((100, 0, 0), right))
    assert plate_of(mapped, good).values is not None

    def reasons(changed: dict, on: dict = mapped) -> tuple[str, ...]:
        found = plate_of(on, changed)
        assert found.values is None
        return found.reasons

    assert reasons(good | {"loads": []})[0].startswith("The setup is not ready: ")
    point = good | {"loads": [{"id": "L1", "is": "point force", "wall": "W1", "at_mm": [60, 100, 0], "force_N": [0, 0, 5]}]}
    assert reasons(point) == ("L1 is a force at a point, and a plate's forces are on edges",)
    piece = good | {"pieces": [{"id": "C1", "wall": "W1", "edge": right[1], "within_mm": [[100, 50, -1], [130, 150, 1]]}],
                    "loads": pulled((100, 0, 0)) and [{"id": "L1", "is": "edge force", "on": [{"piece": "C1"}], "force_N": [100, 0, 0]}]}
    assert reasons(piece) == ("L1 is on a piece of an edge, and a plate's supports and loads are on whole edges",)
    mixed = copy.deepcopy(good)
    mixed["regions"][0]["plies"][0]["material"] = "as4-8552"
    assert reasons(mixed) == ("Its plies are of more than one material, and a plate's plies are of one",)
    many = setup(["W1"], [0, 90] * 11, clamped(left), pulled((100, 0, 0), right))
    assert reasons(many) == (
        "Its layup has 22 plies and is not a mirrored stack, and a plate lists at most 20 plies or 20 and a mirror",)
    _, off = part(panels, "off")
    assert reasons(setup(["W1"], EVERY, clamped(edge(off, "left")), pulled((100, 0, 0), edge(off, "right"))), off) == (
        "Its holes are not one round hole at the middle, the one hole a plate has",)
    leaning = copy.deepcopy(mapped)
    leaning["walls"][0]["edges"][0]["centre_mm"][0] += 5.0
    assert reasons(good, leaning) == ("W1 is not a rectangle whose sides run along x and y",)
    standing = copy.deepcopy(mapped)
    standing["walls"][0]["normal"] = [1.0, 0.0, 0.0]
    assert reasons(setup(["W1"], EVERY, clamped(left), pulled((0, 100, 0), right), zero=(0, 1, 0)), standing) == (
        "W1 does not lie in the part's x-y plane, where a plate lies",)


@needs_gmsh
def test_the_mapped_values_and_the_plate_typed_on_the_plate_page_are_one_solver_input_byte_for_byte(panels, tmp_path):
    """A quasi-isotropic panel simply supported all round under a pressure on its upper side: stated on the one model, and typed as the
    plate page types it (the lower half and a mirror, the plate's own regions and freedoms, G13 and G23 left to the page's rule)."""
    _, mapped = part(panels, "panel")
    half = [45, -45, 0, 90]
    sides = [edge(mapped, name) for name in ("left", "right", "bottom", "top")]
    on_model = setup(["W1"], half + half[::-1], clamped(*sides, holds="simply supported"), [pressed(5.0, "side_a")], zero=(0, 1, 0))
    found = plate_of(mapped, on_model, element_size_mm=10.0)
    typed = {"form_version": FORM_VERSION, "input": "plate", "test": "plate", "length": LENGTH, "width": WIDTH, "angles": half, "symmetric": "yes",
             "ply_thickness": PLY_MM, "library": MATERIAL, "criteria": "maximum stress", "element_size": 10.0,
             "supports": [{"region": "Edge-Left", "dofs": [2, 3, 4]}, {"region": "Edge-Right", "dofs": [2, 3, 4]},
                          {"region": "Edge-Bottom", "dofs": [1, 3, 5]}, {"region": "Edge-Top", "dofs": [1, 3, 5]}],
             "loads": [{"region": "Face", "pressure": 0.005}], "regions": []}
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    ours, theirs = spec_of(found.values, tmp_path / "a"), spec_of(typed, tmp_path / "b")
    assert write_abaqus(build_model(ours)) == write_abaqus(build_model(theirs))
    second = {"mesh": ours.mesh.model_copy(update={"element_order": 2})}
    assert write_calculix(build_model(ours.model_copy(update=second))) == write_calculix(build_model(theirs.model_copy(update=second)))


def moved(nodes_m: np.ndarray, displacements: np.ndarray, at_mm: tuple[float, float]) -> np.ndarray:
    """u, v and w, mm, of the node nearest a point of the panel."""
    node = int(np.argmin(np.linalg.norm(nodes_m[:, :2] - np.asarray(at_mm) * 1e-3, axis=1)))
    assert np.linalg.norm(nodes_m[node, :2] * 1e3 - np.asarray(at_mm)) < 1e-6  # both meshes have a node there
    return displacements[node][:3] * 1e3


@needs_gmsh
@pytest.mark.parametrize("side_a_up", [True, False], ids=["side A up", "side A turned over"])
@pytest.mark.parametrize("case", ["clamped and pulled", "simply supported and pressed"])
def test_the_parts_own_solve_and_the_plate_engine_move_the_panel_the_same_way(panels, tmp_path, side_a_up, case):
    path, mapped = part(panels, "panel", side_a_up)
    if case == "clamped and pulled":  # held along one side; pulled, sheared and lifted on the other, and pressed on side A
        supports = clamped(edge(mapped, "left"))
        loads = pulled((300, -200, 5), edge(mapped, "right")) + [pressed(2.0, "side_a")]
        points = [(WIDTH, LENGTH / 2), (WIDTH, LENGTH), (WIDTH / 2, LENGTH / 2), (WIDTH, 0.0)]
    else:
        supports = clamped(*(edge(mapped, name) for name in ("left", "right", "bottom", "top")), holds="simply supported")
        loads = [pressed(4.0, "side_b", distribution="sine")]
        points = [(WIDTH / 2, LENGTH / 2), (30.0, 50.0), (90.0, 150.0)]
    stated = setup(["W1"], EVERY, supports, loads, zero=ALONG_X)
    found = plate_of(mapped, stated, element_size_mm=5.0)
    part_solved = solve_on_our_shell(path, mapped, stated, element_size_mm=5.0)
    model, _, plate_solved = convergence.solve(spec_of(found.values, tmp_path))
    largest = max(float(np.abs(moved(part_solved.model.mesh.nodes, part_solved.displacements, at)).max()) for at in points)
    for at in points:
        ours = moved(part_solved.model.mesh.nodes, part_solved.displacements, at)
        plates = moved(model.mesh.xy, plate_solved.displacement, at)
        # two meshes and two shell elements of one problem: within 0.2 % of the largest movement, where a wrong sign is 200 %
        assert ours == pytest.approx(plates, rel=2e-3, abs=2e-3 * largest), (at, ours, plates)
    assert largest > 1.0  # the panel moves by millimetres, so the comparison is of something


@needs_gmsh
def test_the_setups_check_answers_a_ready_panel_with_the_plates_values(panels, tmp_path):
    """The studio tool's check of a setup (`part-setup`) holds the plate beside the check for a ready setup, and none for one that is
    not ready or is asked with a design."""
    _, mapped = part(panels, "panel")
    ready = setup(["W1"], EVERY, clamped(edge(mapped, "left")), pulled((100, 0, 0), edge(mapped, "right")))
    request, out = tmp_path / "request.json", tmp_path / "out"

    def asked(stated: dict, **more) -> dict:
        request.write_text(json.dumps({"part_map": mapped, "setup": stated, **more}), encoding="utf-8")
        done = subprocess.run([sys.executable, str(STUDIO), "part-setup", str(request), "--out", str(out)], capture_output=True, text=True,
                              encoding="utf-8", timeout=180)
        assert done.returncode == 0, done.stdout + done.stderr
        return json.loads((out / "part-setup.json").read_text(encoding="utf-8"))

    answer = asked(ready)
    assert answer["state"] == "ready" and answer["plate"] == {"is": True, "values": plate_of(mapped, ready).values, "left_out": []}
    assert "plate" not in asked(ready | {"loads": []})
    design = {"target_strength_ratio": 1.5, "material": MATERIAL, "dataset": None, "ply_thickness_mm": PLY_MM, "most_plies": 16,
              "angles_degrees": None, "regions": ["R1"]}
    assert "plate" not in asked(ready, design=design)
