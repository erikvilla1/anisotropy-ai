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
from anisotropy_fea.part_as_plate import coupon_as_plate, part_of, plate_of, setup_of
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
@pytest.mark.parametrize("case", ["clamped and pulled", "simply supported and pressed", "held at its hole", "moved", "gripped", "pad pressed", "bent"])
def test_the_parts_own_solve_and_the_plate_engine_move_the_panel_the_same_way(panels, tmp_path, side_a_up, case):
    path, mapped = part(panels, "holed" if case == "held at its hole" else "panel", side_a_up)
    more = {}
    if case == "held at its hole":  # the rim of the hole held out of plane and one side pinned; lifted and pulled at the far corners' edge
        more = {"pieces": [{"id": "C1", "wall": "W1", "hole": mapped["walls"][0]["holes"][0]["id"]}]}
        supports = clamped(edge(mapped, "left"), holds="pinned") + [{"id": "S2", "on": [{"piece": "C1"}], "holds": "held", "freedoms": ["z"]}]
        loads = pulled((200, 0, 4), edge(mapped, "right"))
        points = [(WIDTH, LENGTH), (WIDTH, 0.0), (0.0, LENGTH)]
    elif case == "moved":  # one side clamped; the other pinned, pulled out and lifted by stated amounts, its y held where it is
        supports = clamped(edge(mapped, "left")) + [{"id": "S2", "on": [dict(zip(("wall", "edge"), edge(mapped, "right")))], "holds": "pinned",
                                                     "moves_mm": [0.05, 0.0, 3.0]}]
        loads = pulled((0, 40, 0), edge(mapped, "top"))
        points = [(WIDTH, LENGTH / 2), (WIDTH / 2, LENGTH), (WIDTH / 2, LENGTH / 2), (WIDTH / 2, 0.0)]
    elif case == "gripped":  # a band at each end clamped, the top one moved along the panel, across it and out of it: two pieces of the area
        more = {"pieces": [{"id": "C1", "wall": "W1", "within_mm": [[-1, -1, 0], [WIDTH + 1, 40, 0]]},
                           {"id": "C2", "wall": "W1", "within_mm": [[-1, LENGTH - 40, 0], [WIDTH + 1, LENGTH + 1, 0]]}]}
        supports = [{"id": "S1", "on": [{"piece": "C1"}], "holds": "clamped"},
                    {"id": "S2", "on": [{"piece": "C2"}], "holds": "clamped", "moves_mm": [0.1, 0.2, 2.5]}]
        loads = []
        points = [(WIDTH / 2, LENGTH / 2), (30.0, 100.0), (90.0, 140.0), (WIDTH, 60.0)]
    elif case == "pad pressed":  # one side clamped, a corner pad held down, a box away from the edges pressed on side A
        more = {"pieces": [{"id": "C1", "name": "Pad", "wall": "W1", "within_mm": [[80, 0, 0], [WIDTH, 40, 0]]},
                           {"id": "C2", "name": "Patch", "wall": "W1", "within_mm": [[40, 120, 0], [80, 180, 0]]}]}
        supports = clamped(edge(mapped, "left")) + [{"id": "S2", "on": [{"piece": "C1"}], "holds": "held", "freedoms": ["z"]}]
        loads = [{"id": "L1", "is": "pressure", "on": [{"piece": "C2"}], "pressure_kPa": 60.0, "pushes_on": "side_a"}]
        points = [(WIDTH, LENGTH), (80.0, 40.0), (40.0, 120.0), (80.0, 180.0)]  # the panel's corner and corners of the boxes: nodes of both meshes
    elif case == "bent":  # one side clamped, the other bent about its own line and twisted about the panel's width by moments
        supports = clamped(edge(mapped, "left"))
        loads = [{"id": "L1", "is": "edge moment", "on": [dict(zip(("wall", "edge"), edge(mapped, "right")))], "moment_N_mm": [900.0, -1500.0, 0.0]}]
        points = [(WIDTH, LENGTH / 2), (WIDTH, LENGTH), (WIDTH / 2, LENGTH / 2), (WIDTH, 0.0)]
    elif case == "clamped and pulled":  # held along one side; pulled, sheared and lifted on the other, and pressed on side A
        supports = clamped(edge(mapped, "left"))
        loads = pulled((300, -200, 5), edge(mapped, "right")) + [pressed(2.0, "side_a")]
        points = [(WIDTH, LENGTH / 2), (WIDTH, LENGTH), (WIDTH / 2, LENGTH / 2), (WIDTH, 0.0)]
    else:
        supports = clamped(*(edge(mapped, name) for name in ("left", "right", "bottom", "top")), holds="simply supported")
        loads = [pressed(4.0, "side_b", distribution="sine")]
        points = [(WIDTH / 2, LENGTH / 2), (30.0, 50.0), (90.0, 150.0)]
    stated = setup(["W1"], EVERY, supports, loads, zero=ALONG_X, **more)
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


# ------------------------------------------------------------------------------------------- a plate, stated on the one model

def typed(**more) -> dict:
    """A plate as the plate page sends it: the panel's size and the rows every case here shares."""
    return {"form_version": FORM_VERSION, "input": "plate", "test": "plate", "length": LENGTH, "width": WIDTH, "regions": [], **more}


PLATES = {
    # the lower half and a mirror of a library tape, every edge clamped, a pressure on the top face
    "clamped and pressed": (typed(angles=[45, -45, 0, 90], symmetric="yes", ply_thickness=PLY_MM, library=MATERIAL, criteria="maximum stress",
                                  element_size=10.0, supports=[{"region": name, "dofs": [1, 2, 3, 4, 5, 6]}
                                                               for name in ("Edge-Left", "Edge-Right", "Edge-Bottom", "Edge-Top")],
                                  loads=[{"region": "Face", "pressure": 0.005}]), "panel"),
    # every coupling awake: a hole, freedoms held one by one, forces along three axes on two edges, a sine pressure from below
    "held, holed and pulled": (typed(hole_diameter=20.0, angles=[0, 45, 90, -60], symmetric="no", ply_thickness=PLY_MM, library=MATERIAL,
                                     criteria="tsai-hill", element_size=5.0,
                                     supports=[{"region": "Edge-Left", "dofs": [1, 2, 3]}, {"region": "Edge-Bottom", "dofs": [2, 4, 6]},
                                               {"region": "Hole", "dofs": [3]}],
                                     loads=[{"region": "Edge-Right", "dof": 1, "total": 187.5}, {"region": "Edge-Right", "dof": 3, "total": -3.125},
                                            {"region": "Edge-Top", "dof": 2, "total": 40.0},
                                            {"region": "Face", "pressure": -0.002, "distribution": "sine"}]), "holed"),
    # an edge moved by stated amounts along two axes while its third stays held
    "moved": (typed(angles=[0, 90, 45], symmetric="yes", ply_thickness=PLY_MM, library=MATERIAL, criteria="maximum stress", element_size=10.0,
                    supports=[{"region": "Edge-Left", "dofs": [1, 2, 3, 4, 5, 6]}, {"region": "Edge-Right", "dofs": [2]},
                              {"region": "Edge-Right", "dofs": [1], "value": 0.05}, {"region": "Edge-Right", "dofs": [3], "value": -2.0}],
                    loads=[{"region": "Edge-Top", "dof": 1, "total": 30.0}]), "panel"),
    # gripped over a band at each end, the top band moved along and out of the panel: the bands are tabs, each a piece of the wall's area
    "gripped": (typed(tab_length=40.0, angles=[0, 45, -45, 90], symmetric="yes", ply_thickness=PLY_MM, library=MATERIAL, criteria="maximum stress",
                      element_size=10.0, supports=[{"region": "Tab-Bottom", "dofs": [1, 2, 3, 4, 5, 6]}, {"region": "Tab-Top", "dofs": [1, 4, 5, 6]},
                                                   {"region": "Tab-Top", "dofs": [2], "value": 0.2}, {"region": "Tab-Top", "dofs": [3], "value": 1.5}],
                      loads=[]), "panel"),
    # boxes of the plate's own: one held down, one pressed; and the whole face kept from turning in its plane
    "pad and patch": (typed(angles=[30, -30, 0], symmetric="yes", ply_thickness=PLY_MM, library=MATERIAL, criteria="tsai-hill", element_size=10.0,
                            regions=[{"name": "Pad", "x0": 80.0, "x1": 120.0, "y0": 0.0, "y1": 40.0},
                                     {"name": "Patch", "x0": 40.0, "x1": 80.0, "y0": 120.0, "y1": 180.0}],
                            supports=[{"region": "Edge-Left", "dofs": [1, 2, 3, 4, 5, 6]}, {"region": "Pad", "dofs": [3]}, {"region": "Face", "dofs": [6]}],
                            loads=[{"region": "Patch", "pressure": 0.02}, {"region": "Face", "pressure": -0.001}]), "panel"),
    # an edge bent and twisted by moments about two axes, in N mm, beside a force on it
    "bent": (typed(angles=[0, 45, 90], symmetric="yes", ply_thickness=PLY_MM, library=MATERIAL, criteria="maximum stress", element_size=10.0,
                   supports=[{"region": "Edge-Bottom", "dofs": [1, 2, 3, 4, 5, 6]}],
                   loads=[{"region": "Edge-Top", "dof": 3, "total": 2.0}, {"region": "Edge-Top", "dof": 4, "total": 400.0},
                          {"region": "Edge-Top", "dof": 5, "total": -250.0}]), "panel"),
    # a material by its own numbers with its own shear moduli, plies of unequal thickness, no strengths
    "own material": (typed(angles=[90, 0, 30], symmetric="no", ply_thickness=[0.125, 0.2, 0.15], own_name="Shop-prepreg", own_E1=140000.0,
                           own_E2=9000.0, own_G12=5000.0, own_nu12=0.3, own_source="the shop's datasheet", G13=4800.0, G23=3300.0,
                           criteria="none", element_size=10.0, supports=[{"region": "Edge-Bottom", "dofs": [1, 2, 3, 4, 5, 6]}],
                           loads=[{"region": "Edge-Top", "dof": 2, "total": 100.0}]), "panel"),
}


@needs_gmsh
@pytest.mark.parametrize("side_a_up", [True, False], ids=["side A up", "side A turned over"])
@pytest.mark.parametrize("name", list(PLATES))
def test_a_plate_stated_on_the_one_model_and_read_back_is_the_plate_it_was_byte_for_byte(panels, tmp_path, name, side_a_up):
    """The plate page's values, made the panel to draw and the setup on its map (`part_of`, `setup_of`), and that model read as a
    plate again (`plate_of`): the two write one deck for our kernel and one for CalculiX, whichever side of the drawn wall is side A."""
    values, panel = PLATES[name]
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    spec = spec_of(values, tmp_path / "a")
    found = part_of(spec)
    assert found.reasons == () and found.left_out == () and found.element_size_mm == values["element_size"]
    assert found.drawn == read_drawn_part(found.drawn).stated()  # the CAD agent's drawing takes it as it stands
    _, mapped = part(panels, panel, side_a_up)
    assert found.drawn["panel"] == {"length_mm": LENGTH, "width_mm": WIDTH} and len(found.drawn["holes"]) == len(mapped["walls"][0]["holes"])
    stated = setup_of(spec, mapped)
    back = plate_of(mapped, stated, element_size_mm=found.element_size_mm)
    assert back.reasons == ()
    again = spec_of(back.values, tmp_path / "b")
    assert write_abaqus(build_model(spec)) == write_abaqus(build_model(again))
    second = {"mesh": spec.mesh.model_copy(update={"element_order": 2})}
    assert write_calculix(build_model(spec.model_copy(update=second))) == write_calculix(build_model(again.model_copy(update=second)))


@needs_gmsh
def test_a_plates_supports_and_loads_are_stated_in_the_parts_own_words(panels, tmp_path):
    values, _ = PLATES["held, holed and pulled"]
    _, mapped = part(panels, "holed")
    stated = setup_of(spec_of(values, tmp_path), mapped)
    hole = mapped["walls"][0]["holes"][0]["id"]
    assert stated["regions"][0]["zero_degrees"] == [0.0, 1.0, 0.0] and stated["criterion"] == "tsai-hill" and "materials" not in stated
    assert [ply["angle_degrees"] for ply in stated["regions"][0]["plies"]] == [-60.0, 90.0, 45.0, 0.0]  # from side A, the top
    assert stated["supports"] == [
        {"id": "S1", "on": [{"wall": "W1", "edge": edge(mapped, "left")[1]}], "holds": "pinned"},
        {"id": "S2", "on": [{"wall": "W1", "edge": edge(mapped, "bottom")[1]}], "holds": "held", "freedoms": ["y", "rx", "rz"]},
        {"id": "S3", "on": [{"piece": "C1"}], "holds": "held", "freedoms": ["z"]}]
    assert stated["pieces"] == [{"id": "C1", "wall": "W1", "hole": hole}]
    assert stated["loads"] == [
        {"id": "L1", "is": "edge force", "on": [{"wall": "W1", "edge": edge(mapped, "right")[1]}], "force_N": [187.5, 0.0, -3.125]},
        {"id": "L2", "is": "edge force", "on": [{"wall": "W1", "edge": edge(mapped, "top")[1]}], "force_N": [0.0, 40.0, 0.0]},
        {"id": "L3", "is": "pressure", "on": ["W1"], "pressure_kPa": 2.0, "pushes_on": "side_b", "distribution": "sine"}]
    own = setup_of(spec_of(PLATES["own material"][0], tmp_path, "own.json"), part(panels, "panel")[1])
    assert own["materials"] == [{"id": "M1", "name": "Shop-prepreg", "E1_MPa": 140000.0, "E2_MPa": 9000.0, "G12_MPa": 5000.0,
                                 "nu12": 0.3, "G13_MPa": 4800.0, "G23_MPa": 3300.0, "source": "the shop's datasheet"}]
    assert "criterion" not in own and [ply["thickness_mm"] for ply in own["regions"][0]["plies"]] == [0.15, 0.2, 0.125]
    with pytest.raises(ValueError, match="not the map of this plate's panel"):
        setup_of(spec_of(PLATES["own material"][0], tmp_path, "own.json"), mapped)  # the holed panel's map


def test_what_the_one_model_cannot_state_of_a_plate_is_said_in_a_sentence_each(tmp_path):
    """The gaps between the plate page and the one model, each a general ability the one model lacks; a plate with one of them stays
    on the plate page until the one model has it."""
    base = PLATES["clamped and pressed"][0]

    def reasons(name: str, **changed) -> tuple[str, ...]:
        found = part_of(spec_of(base | changed, tmp_path, f"{name}.json"))
        assert found.drawn is None
        return found.reasons

    box = [{"name": "Patch", "x0": 40.0, "x1": 80.0, "y0": 80.0, "y1": 120.0}]
    assert reasons("turned", supports=[{"region": "Edge-Bottom", "dofs": [1, 2, 3, 4, 5, 6]}, {"region": "Edge-Top", "dofs": [4], "value": 0.01}],
                   loads=[]) == ("Support 2 turns Edge-Top by a stated angle, and a part's supports move translations only",)
    assert reasons("box", regions=box, loads=[{"region": "Patch", "pressure": 0.01, "distribution": "sine"}, {"region": "Patch", "dof": 3, "total": -50.0}]) == (
        "Load 1 is a sine pressure on Patch, part of the face, and a part's pressure on a piece of a wall is not a sine",
        "Load 2 is a force spread over Patch, a box of the plate's own, and a part's forces are along edges or at points")
    assert reasons("face", supports=base["supports"] + [{"region": "Face", "dofs": [6]}], loads=[{"region": "Face", "dof": 3, "total": -50.0}]) == (
        "Load 1 is a force spread over the whole face, and a part's forces are along edges or at points",)
    assert reasons("tab", tab_length=30.0, loads=[{"region": "Tab-Top", "dof": 2, "total": 50.0}]) == (
        "Load 1 is a force spread over Tab-Top, a band of the plate, and a part's forces are along edges or at points",)
    lined = part_of(spec_of(base | {"tab_length": 30.0}, tmp_path, "lined.json"))
    assert lined.drawn is not None and lined.element_size_mm == 10.0 and lined.left_out == (
        "its tab lines, which nothing is held or pressed on: a part's mesh is cut only where a piece is stated",)
    assert reasons("moment", supports=[{"region": "Edge-Bottom", "dofs": [1, 2, 3, 4, 5, 6]}],
                   loads=[{"region": "Face", "dof": 4, "total": 2.0}]) == (
        "Load 1 is a moment spread over the whole face, and a part's moments are along edges",)
    assert reasons("followed", nonlinear_geometry=True) == (
        "Its shape is followed as the load rises (large displacements), which a part's setup has no word for",)
    every = part_of(spec_of(base | {"criteria": "all"}, tmp_path, "all.json"))
    assert every.drawn is not None and every.left_out == (
        "its criteria but the first the part's own check judges: a part's setup states one, maximum stress or Tsai-Hill",)


# ------------------------------------------------------------------------------------------- a coupon, stated as a plate

TAPE = {"form_version": FORM_VERSION, "input": "tension", "angles": [45, 0, -45, 90], "symmetric": "yes", "library": MATERIAL}
COUPONS = {
    "the tension coupon as the screen sets it up": {},  # gripped on its whole tabs, the top tab moved
    "gripped on its end rows": {"region": "line"},
    "pulled by a force spread along its end row": {"region": "line", "control": "force", "value": 5000.0},
    "open hole": {"test": "open-hole tension", "standard": "none", "length": 200.0, "width": 36.0, "tab_length": 40.0, "hole_diameter": 6.0},
    "pushed": {"test": "unnotched compression", "standard": "none", "length": 140.0, "width": 13.0, "tab_length": 63.5, "strain_length": 5.0},
}


@pytest.mark.parametrize("name", list(COUPONS))
def test_a_coupon_stated_as_a_plate_is_the_same_problem_to_the_last_digit(tmp_path, name):
    """The coupon and the plate `coupon_as_plate` states are one mesh held and loaded at the same nodes: our kernel moves every node
    of the two by the same amount, not closely but exactly."""
    if "hole_diameter" in COUPONS[name] and gmsh_available() is None:
        pytest.skip("Gmsh is not available")
    coupon = spec_of(TAPE | COUPONS[name], tmp_path)
    if coupon.loading.control == "force":  # the screen ties a forced grip to one point; a force spread along the row is the spec's other way
        coupon = coupon.model_copy(update={"loading": coupon.loading.model_copy(update={"rigid_grip": False})})
    plate, reasons = coupon_as_plate(coupon)
    assert reasons == () and plate.kind == "plate" and plate.grips is None and plate.loading is None
    held = "Tab" if coupon.grips.region == "tabs" else "Edge"
    assert [(s.region, s.dofs) for s in plate.supports[:2]] == [(f"{held}-Bottom", [1, 2, 3, 4, 5, 6]), (f"{held}-Top", [1, 3, 4, 5, 6])]
    if coupon.loading.control == "displacement":
        assert (plate.supports[2].region, plate.supports[2].dofs, plate.supports[2].value) == (f"{held}-Top", [2], coupon.loading.value)
        assert plate.loads == []
    else:
        assert [(ld.region, ld.dof, ld.total) for ld in plate.loads] == [("Edge-Top", 2, 5000.0)] and len(plate.supports) == 2
    _, _, as_coupon = convergence.solve(coupon)
    _, _, as_plate = convergence.solve(plate)
    assert np.array_equal(as_coupon.displacement, as_plate.displacement) and float(np.abs(as_coupon.displacement).max()) > 0.0


def test_what_a_plate_cannot_state_of_a_coupon_and_the_one_model_of_that_plate_is_said(tmp_path):
    """The chain a coupon takes to the one model: what stops it at the plate, and what stops its plate at the part's setup."""
    rigid = coupon_as_plate(spec_of(TAPE | {"control": "force", "value": 5000.0}, tmp_path, "rigid.json"))
    assert rigid == (None, ("Its top grip moves as one body, tied to one point that is moved or carries the force, and a plate's supports hold "
                            "each node by itself",))
    forced = spec_of(TAPE | {"control": "force", "value": 5000.0}, tmp_path, "spread.json")
    spread = coupon_as_plate(forced.model_copy(update={"loading": forced.loading.model_copy(update={"rigid_grip": False})}))
    assert spread == (None, ("Its force is spread along the rows of the whole top tab, and a plate spreads a force on a band over its area",))
    bent = coupon_as_plate(spec_of(TAPE | {"test": "three-point bending", "standard": "none", "length": 100.0, "width": 13.0, "span": 80.0,
                                           "overhang": 10.0}, tmp_path, "bent.json"))
    assert bent[0] is None and bent[1][0].startswith("It is a bending coupon: ")
    plate, _ = coupon_as_plate(spec_of(TAPE, tmp_path, "screen.json"))
    # the screen's own tension coupon, gripped over its tabs and pulled by a stated movement, is a part the one model states whole:
    # each grip a piece of the wall's area (ADR-0187 amendment 2), the top one moved (ADR-0193 amendment 2)
    found = part_of(plate)
    assert found.reasons == () and found.drawn is not None
    if gmsh_available() is None:
        return
    mapped = read_part_map(draw_part(read_drawn_part(found.drawn), tmp_path / "coupon.step"))
    stated = setup_of(plate, mapped)
    assert [(p["name"], "within_mm" in p) for p in stated["pieces"]] == [("Tab-Bottom", True), ("Tab-Top", True)]
    assert [(s["on"], s["holds"], s.get("moves_mm")) for s in stated["supports"]] == [
        ([{"piece": "C1"}], "clamped", None), ([{"piece": "C2"}], "clamped", [0.0, pytest.approx(plate.supports[2].value * 1e3), 0.0])]
    back = plate_of(mapped, stated, element_size_mm=found.element_size_mm)
    assert back.reasons == ()
    # read back as a plate it is the coupon's own problem but for its mesh, whose rows at the gauge one element size does not state
    again = spec_of(back.values, tmp_path, "back.json")
    assert found.left_out[-1] == "its mesh, which is seeded in a way one element size does not state"
    assert [(s.region, s.dofs, s.value) for s in again.supports] == [("Tab-Bottom", [1, 2, 3, 4, 5, 6], 0.0), ("Tab-Top", [1, 3, 4, 5, 6], 0.0),
                                                                    ("Tab-Top", [2], pytest.approx(plate.supports[2].value))]
    assert (again.geometry.length, again.geometry.width, again.geometry.tab_length) == pytest.approx(
        (plate.geometry.length, plate.geometry.width, plate.geometry.tab_length))
    assert (again.layup.angles, again.layup.symmetric, again.loads) == (plate.layup.angles, plate.layup.symmetric, [])
