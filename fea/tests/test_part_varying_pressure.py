"""A part's pressure whose size varies along directions, and a pressure that acts along a fixed direction per the area seen along it
(ADR-0169 amendment 12): a wing's lift, a spanwise shape times a chord line, upward per plan area.

Proved on made-up parts. A cantilever strip under a pressure falling straight from its root to nothing at its tip bends as the beam
under a triangular load does, q0 L^4 / (30 EI) at its tip, on both shells and as solid plies; a square plate's pressure adds up to the
integral of its line (half of it for a triangle, its middle a third of the way along), two directions' factors multiply, a line is
held at its end values past them, and a pressure that turns sign along its line adds up to nothing. Two lines that add up to a uniform
pressure deflect the plate as the uniform one does, and a line mirrored deflects the plate mirrored. A pressure that acts along a
direction puts on p times the area seen along it: on a flat plate square to it the same nodal forces as a pressure pushing on that
side, at a slant the plate's area times the cosine, and on a tube 4 r L along its length. The setup's check refuses a line it cannot
use, and a plate (which takes a uniform pressure or a sine) says why it is not one."""

from __future__ import annotations

import copy
import math

import numpy as np
import pytest
from part_library import LIBRARY
from test_part_map import written
from test_part_probes import CROSS_PLY, LENGTH, MATERIAL, PLY_MM, WIDTH, edge_at
from test_part_solve import SIDE, clamped, needs_gmsh, nearest, setup
from test_plate_step import Drawn

from anisotropy_fea import part_solve
from anisotropy_fea.calculix import find_ccx
from anisotropy_fea.mesher import gmsh_available
from anisotropy_fea.part_as_plate import plate_of
from anisotropy_fea.part_files import abaqus_file
from anisotropy_fea.part_map import read_part_map
from anisotropy_fea.part_reading import read_part_model
from anisotropy_fea.part_rigid import load_resultant
from anisotropy_fea.part_setup import PartSetupRefused, check_part_setup
from anisotropy_fea.part_solve import applied_forces, build_model, read_setup

SHELLS = [pytest.param("calculix", marks=pytest.mark.skipif(find_ccx() is None, reason="CalculiX not found")), "ours"]
X, Y, Z = [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]
KPA = 3.0


@pytest.fixture(scope="module")
def drawn(tmp_path_factory) -> dict[str, tuple]:
    """The 200 mm square plate, the 200 x 20 strip and the tube, each with its map."""
    if gmsh_available() is None:
        pytest.skip("Gmsh is not available")
    drawing = Drawn(tmp_path_factory.mktemp("varying"))
    files = {"plate": drawing.write(lambda occ: occ.addRectangle(0, 0, 0, SIDE, SIDE), "plate.step"),
             "strip": drawing.write(lambda occ: occ.addRectangle(0, 0, 0, LENGTH, WIDTH), "strip.step")}
    for part in LIBRARY:
        if part.name == "tube-surface":
            files[part.name] = written(drawing, part)
    return {name: (path, read_part_map(path)) for name, path in files.items()}


def pressure(kpa: float = KPA, walls=("W1",), **more) -> list[dict]:
    side = {} if "acts" in more else {"pushes_on": more.pop("pushes_on", "side_a")}
    return [{"id": "L1", "is": "pressure", "on": list(walls), "pressure_kPa": kpa, **side, **more}]


def line(along, *points) -> dict:
    return {"along": list(along), "points": [list(p) for p in points]}


def outer_edges(mapped: dict) -> list[tuple[str, str]]:
    return [(w["id"], e["id"]) for w in mapped["walls"] for e in w["edges"] if not e["meets"]]


def plate_setup(mapped: dict, loads: list[dict]) -> dict:
    return setup(["W1"], CROSS_PLY, clamped(*outer_edges(mapped), holds="simply supported"), loads)


def put_on(drawn_part: tuple, loads: list[dict], size: float = 10.0):
    path, mapped = drawn_part
    stated = read_setup(mapped, plate_setup(mapped, loads))
    model = build_model(path, mapped, stated, size)
    return model, stated, applied_forces(model, stated)


def strip_setup(mapped: dict, loads: list[dict]) -> dict:
    return {"schema": "anisotropy.part-setup.v1",
            "regions": [{"id": "R1", "walls": ["W1"], "zero_degrees": [1, 0, 0],
                         "plies": [{"material": MATERIAL, "angle_degrees": a, "thickness_mm": PLY_MM} for a in CROSS_PLY]}],
            "supports": [{"id": "S1", "on": [{"wall": "W1", "edge": edge_at(mapped, 0.0)["id"]}], "holds": "clamped"}], "loads": loads}


def d11() -> float:
    """The strip's laminate's bending compliance d11, 1/(N m), by the engine's laminate theory."""
    from anisotropy_engine.library import library_material
    from anisotropy_engine.response import abd_compliance
    from anisotropy_fea.part_setup import engine_plies

    return float(abd_compliance(engine_plies([(library_material(MATERIAL).lamina, a, PLY_MM) for a in CROSS_PLY]))[2][0, 0])


# ------------------------------------------------------------------------------------------------------------ what it adds up to

@needs_gmsh
def test_a_pressure_falling_straight_to_nothing_adds_up_to_its_triangle_with_its_middle_a_third_along(drawn):
    model, stated, applied = put_on(drawn["plate"], pressure(varies=[line(X, (0, 1), (SIDE, 0))]))
    total = KPA * 1e3 * (SIDE * 1e-3) ** 2 / 2
    assert applied.by_load["L1"] == pytest.approx([0.0, 0.0, -total], rel=1e-9, abs=1e-9)
    nodes, z = model.mesh.nodes, applied.nodal[:, 2]
    assert float(z @ nodes[:, 0] / z.sum()) == pytest.approx(SIDE / 3 * 1e-3, rel=1e-9)  # the triangle's middle, a third along
    assert float(z @ nodes[:, 1] / z.sum()) == pytest.approx(SIDE / 2 * 1e-3, rel=1e-9)
    # the check of a part free to move as a whole reads the same total and moment (`part_rigid`)
    centre = np.array([SIDE / 2, SIDE / 2, 0.0]) * 1e-3
    resultant, _ = load_resultant(model, stated, centre, 1.0)
    assert resultant[:3] == pytest.approx([0.0, 0.0, -total], rel=1e-9, abs=1e-9)
    # about y through the middle, -z at x - c = -a/6: within the elements' middles' rounding, which is all that check needs
    assert resultant[4] == pytest.approx(-total * (SIDE / 6) * 1e-3, rel=0.01)


@needs_gmsh
def test_two_directions_factors_multiply_a_line_is_held_past_its_ends_and_a_sign_turning_line_adds_up_to_nothing(drawn):
    _, _, both = put_on(drawn["plate"], pressure(varies=[line(X, (0, 0), (SIDE, 2)), line(Y, (0, 0), (SIDE, 2))]))
    area = (SIDE * 1e-3) ** 2
    assert both.by_load["L1"][2] == pytest.approx(-KPA * 1e3 * area, rel=1e-9)  # each line's mean is 1, so their product's is 1
    model, _, held = put_on(drawn["plate"], pressure(varies=[line(X, (50, 1), (150, 1))]))
    _, _, uniform = put_on(drawn["plate"], pressure())
    assert held.nodal == pytest.approx(uniform.nodal, rel=1e-12, abs=1e-12)  # 1 before x = 50 and past x = 150 too
    model, _, turning = put_on(drawn["plate"], pressure(varies=[line(X, (0, -1), (SIDE, 1))]))
    assert turning.by_load["L1"] == pytest.approx([0.0, 0.0, 0.0], abs=1e-9 * KPA * 1e3 * area)
    z = turning.nodal[:, 2]
    assert float(z @ model.mesh.nodes[:, 0]) == pytest.approx(-KPA * 1e3 * area * (SIDE * 1e-3) / 6, rel=1e-9)  # still a moment


# ----------------------------------------------------------------------------------------------------------------------- the solve

@needs_gmsh
@pytest.mark.parametrize("shell", SHELLS)
def test_a_cantilever_under_a_pressure_falling_from_its_root_to_nothing_at_its_tip_bends_as_the_beam(drawn, shell):
    path, mapped = drawn["strip"]
    loads = pressure(varies=[line(X, (0, 1), (LENGTH, 0))])
    solved = part_solve.solve(path, mapped, strip_setup(mapped, loads), element_size_mm=5.0, shell=shell)
    q0 = KPA * 1e3 * WIDTH * 1e-3  # N/m at the root
    stiffness = WIDTH * 1e-3 / d11()
    tip = solved.displacements[nearest(solved, (LENGTH, WIDTH / 2, 0))][2]
    assert abs(tip) == pytest.approx(q0 * (LENGTH * 1e-3) ** 4 / (30 * stiffness), rel=0.01)
    total = q0 * LENGTH * 1e-3 / 2
    assert solved.answer["loads"] == [{"id": "L1", "force_N": pytest.approx([0.0, 0.0, -total], rel=1e-6, abs=1e-9)}]
    assert solved.answer["supports"][0]["force_N"] == pytest.approx([0.0, 0.0, total], rel=1e-5, abs=1e-6 * total)


@needs_gmsh
def test_the_same_cantilever_of_solid_plies_bends_as_the_beam_and_a_solid_wall_takes_a_sine_too(drawn):
    if find_ccx() is None:
        pytest.skip("CalculiX not found")
    path, mapped = drawn["strip"]
    made = strip_setup(mapped, pressure(varies=[line(X, (0, 1), (LENGTH, 0))]))
    made["elements"] = "solid"
    solved = part_solve.solve(path, mapped, made, element_size_mm=5.0)
    q0 = KPA * 1e3 * WIDTH * 1e-3
    stiffness = WIDTH * 1e-3 / d11()
    tip = solved.displacements[nearest(solved, (LENGTH, WIDTH / 2, 0))][2]
    assert abs(tip) == pytest.approx(q0 * (LENGTH * 1e-3) ** 4 / (30 * stiffness), rel=0.01)
    assert solved.answer["loads"][0]["force_N"] == pytest.approx([0.0, 0.0, -q0 * LENGTH * 1e-3 / 2], rel=1e-6, abs=1e-9)
    # a sine on solid plies is its integral, 4 p0 a b / pi^2, not the uniform pressure's p0 a b (it was put on as uniform before)
    made["loads"] = pressure(distribution="sine")
    sine = part_solve.solve(path, mapped, made, element_size_mm=5.0)
    assert sine.answer["loads"][0]["force_N"][2] == pytest.approx(-4 * KPA * 1e3 * LENGTH * WIDTH * 1e-6 / math.pi**2, rel=1e-6)


@needs_gmsh
@pytest.mark.parametrize("shell", SHELLS)
def test_two_lines_adding_up_to_a_uniform_pressure_deflect_as_it_does_and_a_line_mirrored_deflects_the_plate_mirrored(drawn, shell):
    path, mapped = drawn["plate"]

    def solved(loads):
        return part_solve.solve(path, mapped, plate_setup(mapped, loads), element_size_mm=20.0, shell=shell)

    rising = solved(pressure(varies=[line(X, (0, 0.25), (SIDE, 0.75))]))
    falling = solved(pressure(varies=[line(X, (0, 0.75), (SIDE, 0.25))]))
    uniform = solved(pressure())
    middle = nearest(uniform, (SIDE / 2, SIDE / 2, 0))
    w = uniform.displacements[middle][2]
    assert rising.displacements[middle][2] + falling.displacements[middle][2] == pytest.approx(w, rel=1e-6)
    nodes = uniform.model.mesh.nodes * 1e3
    left = nearest(uniform, (60, SIDE / 2, 0))
    right = int(np.argmin(np.linalg.norm(nodes - nodes[left] * [-1, 1, 1] - [SIDE, 0, 0], axis=1)))
    if np.linalg.norm(nodes[right] - nodes[left] * [-1, 1, 1] - [SIDE, 0, 0]) < 1e-6:  # a mirrored node: the free mesh may have none
        assert rising.displacements[left][2] == pytest.approx(falling.displacements[right][2], rel=1e-6)
    assert abs(rising.displacements[right][2]) > abs(rising.displacements[left][2])  # it bends more where it is pushed more


# ------------------------------------------------------------------------------------------------------- a pressure along a direction

@needs_gmsh
def test_a_pressure_acting_along_a_direction_is_p_times_the_area_seen_along_it(drawn):
    _, _, square = put_on(drawn["plate"], pressure(acts={"along": [0, 0, -1], "per": "projected area"}))
    _, _, pushed = put_on(drawn["plate"], pressure(pushes_on="side_a"))  # side A's normal is +z: pushed on A, toward -z
    assert square.nodal == pytest.approx(pushed.nodal, rel=1e-12, abs=1e-12)
    _, _, slant = put_on(drawn["plate"], pressure(acts={"along": [0, 0.6, -0.8], "per": "projected area"}))
    total = KPA * 1e3 * (SIDE * 1e-3) ** 2 * 0.8
    assert slant.by_load["L1"] == pytest.approx([0.0, 0.6 * total, -0.8 * total], rel=1e-9, abs=1e-9)
    _, _, both = put_on(drawn["plate"], pressure(acts={"along": Z, "per": "projected area"}, varies=[line(X, (0, 1), (SIDE, 0))]))
    assert both.by_load["L1"] == pytest.approx([0.0, 0.0, KPA * 1e3 * (SIDE * 1e-3) ** 2 / 2], rel=1e-9, abs=1e-9)


@needs_gmsh
@pytest.mark.parametrize("shell", SHELLS)
def test_a_pressure_acting_across_a_tube_puts_on_p_times_four_r_l_on_both_shells(drawn, shell):
    path, mapped = drawn["tube-surface"]
    ends = [(w["id"], e["id"]) for w in mapped["walls"] for e in w["edges"]]
    made = setup(["W1"], CROSS_PLY, clamped(*ends), pressure(acts={"along": [0, 0, -1], "per": "projected area"}), zero=(1, 0, 0))
    solved = part_solve.solve(path, mapped, made, element_size_mm=5.0, shell=shell)
    projected = 4 * 20.0 * 200.0 * 1e-6  # m^2: the tube's 40 mm width seen from above and from below, along its 200 mm
    assert solved.answer["loads"][0]["force_N"] == pytest.approx([0.0, 0.0, -KPA * 1e3 * projected], rel=5e-3, abs=1e-6)
    if shell == "calculix":
        text = abaqus_file(solved.model, solved.setup, solved.applied).splitlines()
        cloads = text[text.index("*Cload") + 1:]
        z = sum(float(row.split(",")[2]) for row in cloads[:next(k for k, row in enumerate(cloads) if row.startswith("*"))]
                if row.split(",")[1].strip() == "3")
        assert z == pytest.approx(solved.applied.by_load["L1"][2], rel=1e-8)  # the export carries the same nodal forces


# ---------------------------------------------------------------------------------------------------- the check, the reading, a plate

@needs_gmsh
def test_the_setups_check_refuses_a_line_it_cannot_use_and_reads_a_good_one(drawn):
    _, mapped = drawn["plate"]

    def problems(**more):
        answer = check_part_setup(copy.deepcopy(mapped), plate_setup(mapped, pressure(**more)))
        return [p["says"] for p in answer["problems"]]

    assert problems(varies=[line(X, (0, 1), (SIDE, 0))]) == []
    assert problems(acts={"along": Z, "per": "projected area"}) == []
    assert problems(varies=[line([0, 0, 0], (0, 1), (SIDE, 0))]) == [
        "L1's varies 1 is along [0, 0, 0]: state the direction its places are measured along, [1, 0, 0] for x"]
    assert problems(varies=[line(X, (0, 1))]) == ["L1's varies 1 has 1 points, and a line has from 2 to 51"]
    assert problems(varies=[line(X, (0, 1), (100, 2), (100, 3))]) == [
        "L1's varies 1's places do not each lie past the one before: list its points with s_mm rising, two a hair apart for a step"]
    assert problems(varies=[line(X, (0, 0), (SIDE, 0))]) == [
        "L1's varies 1's factors are all zero, which puts no load on: state the pressure's size at its points"]
    assert problems(varies=[line(X, (0, 1), (SIDE, 0))], distribution="sine") == [
        "L1 is a sine and varies along a line both: state one way its size varies"]
    assert problems(acts={"along": [0, 0, 0], "per": "projected area"}) == [
        "L1 acts along [0, 0, 0]: state the direction it acts along, [0, 0, 1] for up where z is up"]
    assert problems(varies=[line(X, (0, 1), (SIDE, 5e6))]) == [
        "L1's pressure times its largest factor is past 1e+07 kPa, the most a part is loaded with here"]
    with pytest.raises(PartSetupRefused, match="takes no pushes_on"):
        check_part_setup(copy.deepcopy(mapped), plate_setup(mapped, [{**pressure()[0], "acts": {"along": Z, "per": "projected area"}}]))
    with pytest.raises(PartSetupRefused, match="per \"projected area\""):
        check_part_setup(copy.deepcopy(mapped), plate_setup(mapped, pressure(acts={"along": Z, "per": "area"})))
    with pytest.raises(PartSetupRefused, match="at most 2 are read"):
        check_part_setup(copy.deepcopy(mapped), plate_setup(mapped, pressure(varies=[line(X, (0, 1), (1, 1))] * 3)))
    with pytest.raises(PartSetupRefused, match=r"point 2 is not two numbers, \[s_mm, factor\]"):
        check_part_setup(copy.deepcopy(mapped), plate_setup(mapped, pressure(varies=[{"along": X, "points": [[0, 1], [1]]}])))


@needs_gmsh
def test_the_reading_sums_a_pressure_along_a_direction_on_a_flat_wall_and_leaves_a_varying_one_to_the_mesh_and_a_plate_says_why(drawn):
    _, mapped = drawn["plate"]
    made = plate_setup(mapped, pressure(acts={"along": [0, 0.6, -0.8], "per": "projected area"}))
    loads = read_part_model(copy.deepcopy(mapped), made)["supports_and_loads"]
    total = KPA * (SIDE**2) * 1e-3 * 0.8  # kPa times mm^2 is mN
    assert loads["total_force_N"] == pytest.approx([0.0, 0.6 * total, -0.8 * total], rel=2e-3)
    assert not loads["not_summed"]
    varying = plate_setup(mapped, pressure(varies=[line(X, (0, 1), (SIDE, 0))]))
    assert read_part_model(copy.deepcopy(mapped), varying)["supports_and_loads"]["not_summed"] == ["L1, which varies over its walls"]
    assert plate_of(copy.deepcopy(mapped), varying).reasons == (
        "L1 varies along a line or acts along a direction (ADR-0169 amendment 12), and a plate's pressure is uniform or a sine along "
        "its own normal",)
