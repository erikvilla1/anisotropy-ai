"""A sandwich core as a layer of a part's layup (ADR-0169 amendment 14): a library core or the setup's own, taken as the wing's model
takes one (its modulus in every direction, its shear modulus in every plane, every Poisson ratio zero), anywhere in the stack.

Proved on a made-up part, a 60 x 20 mm strip of two unidirectional plies each side of a 10 mm core soft in shear, clamped at one end
and pulled down at the other. On our shell its tip moves as sandwich beam theory says, the bending of the faces plus the shear of the
core, P L / (G b d^2 / c), which is most of it; and the core's transverse shear is V / D times the faces' and the core's first
moments, as beam theory gives it, with its ratio to the core's strength. As solid plies the strip bends the same way away from its
clamped end, where a wall the core is held to stiffens it over a short length, and its core's shear is the same. The other shell,
whose brick adds the layers' shear side by side, is refused, and its twin check is not run. The core counts in the layup's mass and
in its weight; the plies' criterion leaves it out; the setup's check says why a core is stated wrongly."""

from __future__ import annotations

import copy
from pathlib import Path

import pytest
from test_part_probes import MATERIAL, PLY_MM, edge_at
from test_part_solve import nearest, needs_gmsh
from test_plate_step import Drawn

from anisotropy_engine.lamina import Lamina
from anisotropy_engine.library import library_core, library_material
from anisotropy_engine.response import abd_compliance
from anisotropy_fea import part_solve
from anisotropy_fea.calculix import find_ccx
from anisotropy_fea.mesher import gmsh_available
from anisotropy_fea.part_as_plate import plate_of
from anisotropy_fea.part_cases import governing
from anisotropy_fea.part_job import headline
from anisotropy_fea.part_map import read_part_map
from anisotropy_fea.part_setup import PartSetupRefused, check_part_setup, engine_plies
from anisotropy_fea.part_shell import second_solver_check

LENGTH, WIDTH, CORE_MM = 60.0, 20.0, 10.0
P = 10.0  # N, down at the tip
G_CORE, E_CORE, STRENGTH, DENSITY = 1.0, 5.0, 0.2, 40.0  # MPa, MPa, MPa, kg/m^3: a foam soft in shear, made up
CORE = {"id": "M1", "is": "core", "name": "soft foam", "modulus_mpa": E_CORE, "shear_modulus_mpa": G_CORE,
        "shear_strength_mpa": STRENGTH, "density_kg_m3": DENSITY}
FACE = [{"material": MATERIAL, "angle_degrees": 0, "thickness_mm": PLY_MM}] * 2


@pytest.fixture(scope="module")
def strip(tmp_path_factory) -> tuple[Path, dict]:
    if gmsh_available() is None:
        pytest.skip("Gmsh is not available")
    path = Drawn(tmp_path_factory.mktemp("core")).write(lambda occ: occ.addRectangle(0, 0, 0, LENGTH, WIDTH), "strip.step")
    return path, read_part_map(path)


def sandwich(mapped: dict, core: dict | None = None, loads: list[dict] | None = None, **more) -> dict:
    layer = core or {"core": "M1", "thickness_mm": CORE_MM}
    return {"schema": "anisotropy.part-setup.v1", "materials": [CORE],
            "regions": [{"id": "R1", "walls": ["W1"], "zero_degrees": [1, 0, 0], "plies": FACE + [layer] + FACE}],
            "supports": [{"id": "S1", "on": [{"wall": "W1", "edge": edge_at(mapped, 0.0)["id"]}], "holds": "clamped"}],
            "loads": loads if loads is not None else
            [{"id": "L1", "is": "edge force", "on": [{"wall": "W1", "edge": edge_at(mapped, LENGTH)["id"]}], "force_N": [0, 0, -P]}],
            **more}


def beam() -> dict:
    """Sandwich beam theory for the strip: d11 of its stack (the faces' bending, a free width), the core's shear stiffness per width
    G d^2 / c (thin faces), and the core's shear at its middle, V / D (E_f t_f d / 2 + E_c c^2 / 8) per width, D = 1 / d11."""
    face = library_material(MATERIAL).lamina
    core = Lamina(E1=E_CORE * 1e6, E2=E_CORE * 1e6, G12=G_CORE * 1e6, nu12=0.0)
    stack = [(face, 0, PLY_MM)] * 2 + [(core, 0, CORE_MM)] + [(face, 0, PLY_MM)] * 2
    d11 = float(abd_compliance(engine_plies(stack))[2][0, 0])
    c, t_f = CORE_MM * 1e-3, 2 * PLY_MM * 1e-3
    d = c + t_f
    shear = G_CORE * 1e6 * d**2 / c  # N/m
    tau = P / (WIDTH * 1e-3) * d11 * (face.E1 * t_f * d / 2 + E_CORE * 1e6 * c**2 / 8)
    return {"d11": d11, "shear": shear, "tau_Pa": tau}


def deflection(x_m: float, theory: dict) -> float:
    """The strip's deflection at x by sandwich beam theory: bending P (L x^2 / 2 - x^3 / 6) d11 / b and shear P x / (S b)."""
    b, L = WIDTH * 1e-3, LENGTH * 1e-3
    return P * (L * x_m**2 / 2 - x_m**3 / 6) * theory["d11"] / b + P * x_m / (theory["shear"] * b)


# ----------------------------------------------------------------------------------------------------------------------- the solve

@needs_gmsh
def test_on_our_shell_the_strip_bends_as_a_sandwich_beam_and_its_core_shear_is_beam_theorys_with_its_ratio(strip):
    path, mapped = strip
    solved = part_solve.solve(path, mapped, sandwich(mapped), element_size_mm=2.5, shell="ours")
    theory = beam()
    tip = solved.displacements[nearest(solved, (LENGTH, WIDTH / 2, 0))][2]
    assert abs(tip) == pytest.approx(deflection(LENGTH * 1e-3, theory), rel=0.005)
    assert P * LENGTH * 1e-3 / (theory["shear"] * WIDTH * 1e-3) > 0.9 * abs(tip)  # the core's shear is most of it
    [row] = solved.answer["core_shear"]
    assert row | {"largest_shear_MPa": None, "at_mm": None, "strength_ratio": None, "largest_away": None} == {
        "wall": "W1", "region": "R1", "ply": 3, "core": "M1", "largest_shear_MPa": None, "at_mm": None, "shear_strength_MPa": STRENGTH,
        "strength_ratio": None, "largest_away": None}
    assert row["largest_shear_MPa"] == pytest.approx(theory["tau_Pa"] / 1e6, rel=0.005)
    # away from the clamp the shear force is the same, so the core's shear is too: read on elements that touch no held node
    away = row["largest_away"]
    assert away["ply"] == 3 and away["at_mm"][0] > 2.5 and away["largest_shear_MPa"] == pytest.approx(theory["tau_Pa"] / 1e6, rel=0.005)
    assert away["strength_ratio"] == pytest.approx(STRENGTH / away["largest_shear_MPa"], rel=1e-5)
    assert row["strength_ratio"] == pytest.approx(STRENGTH / row["largest_shear_MPa"], rel=1e-5)
    # the faces are rated by the criterion and the core is not: no ply lacks a strength
    assert solved.answer["strength_ratios_missing"] is None
    assert solved.answer["walls"][0]["ply"] in (1, 2, 4, 5)
    assert headline(solved.answer).endswith(f"; the core's lowest shear strength ratio is {row['strength_ratio']:.4g} on wall W1")


@needs_gmsh
def test_as_solid_plies_the_strip_bends_the_same_way_away_from_its_clamp_and_its_core_shear_is_the_same(strip):
    if find_ccx() is None:
        pytest.skip("CalculiX not found")
    path, mapped = strip
    solved = part_solve.solve(path, mapped, sandwich(mapped, elements="solid"), element_size_mm=2.5)
    theory = beam()
    at = {x: solved.displacements[nearest(solved, (x, WIDTH / 2, 0))][2] for x in (45.0, LENGTH)}
    # the end held whole holds the core too, which stiffens it over a length about the core's depth: compared past it
    assert abs(at[LENGTH] - at[45.0]) == pytest.approx(deflection(LENGTH * 1e-3, theory) - deflection(0.045, theory), rel=0.02)
    [row] = solved.answer["core_shear"]
    assert row["ply"] == 3 and row["largest_shear_MPa"] == pytest.approx(theory["tau_Pa"] / 1e6, rel=0.02)
    assert row["largest_away"]["largest_shear_MPa"] == pytest.approx(theory["tau_Pa"] / 1e6, rel=0.02)
    assert solved.answer["strength_ratios_missing"] is None


@needs_gmsh
def test_the_shell_whose_brick_adds_the_layers_shear_side_by_side_is_refused_and_its_twin_check_is_not_run(strip):
    path, mapped = strip
    with pytest.raises(part_solve.PartSolveRefused, match="solved on our shell or as solid plies"):
        part_solve.solve(path, mapped, sandwich(mapped), element_size_mm=10.0, shell="calculix")
    ours = part_solve.solve(path, mapped, sandwich(mapped), element_size_mm=10.0, shell="ours")
    check = second_solver_check(ours, path, mapped, sandwich(mapped))
    assert check["run"] is False and "sandwich core" in check["why"]


@needs_gmsh
def test_the_core_counts_in_the_layups_mass_and_its_weight_and_a_library_core_is_read_with_its_strength(strip):
    path, mapped = strip
    h45 = library_core("divinycell-h45")
    made = sandwich(mapped, {"core": "divinycell-h45", "thickness_mm": CORE_MM},
                    [{"id": "L1", "is": "acceleration", "on": ["W1"], "acceleration_m_s2": [0.0, 0.0, -9.81]}])
    region = check_part_setup(copy.deepcopy(mapped), made)["regions"][0]
    faces = 4 * PLY_MM * 1e-3 * library_material(MATERIAL).density_kg_per_m3
    assert region["areal_mass_kg_per_m2"] == pytest.approx(faces + h45.density_kg_m3 * CORE_MM * 1e-3, rel=1e-9)
    solved = part_solve.solve(path, mapped, made, element_size_mm=10.0, shell="ours")
    weight = region["areal_mass_kg_per_m2"] * LENGTH * WIDTH * 1e-6 * 9.81
    assert solved.answer["supports"][0]["force_N"][2] == pytest.approx(weight, rel=1e-5)  # the answer keeps six figures
    [row] = solved.answer["core_shear"]
    assert row["core"] == "divinycell-h45" and row["shear_strength_MPa"] == pytest.approx(h45.shear_strength_Pa / 1e6)
    # a core stating no strength has its shear and no ratio, and says why
    weak = {key: value for key, value in CORE.items() if key != "shear_strength_mpa"}
    unrated = part_solve.solve(path, mapped, {**sandwich(mapped), "materials": [weak]}, element_size_mm=10.0, shell="ours")
    [row] = unrated.answer["core_shear"]
    assert row["strength_ratio"] is None and row["why"] == "M1 states no shear strength, so its shear has no ratio"


# ----------------------------------------------------------------------------------------------------------------------- the check

@needs_gmsh
def test_the_setups_check_says_why_a_core_is_stated_wrongly(strip):
    _, mapped = strip

    def problems(layer=None, materials=None, **more) -> list[str]:
        made = sandwich(mapped, layer, **more)
        if materials is not None:
            made["materials"] = materials
        return [p["says"] for p in check_part_setup(copy.deepcopy(mapped), made)["problems"]]

    assert problems() == []
    assert problems({"core": "divinycell-h45", "thickness_mm": 25.4}) == []
    assert problems({"core": "M1", "thickness_mm": 400}) == ["R1 ply 3: a core layer is more than 0 and at most 300 mm thick, not 400 mm"]
    assert problems({"material": "M1", "angle_degrees": 0, "thickness_mm": 1}) == [
        'R1 ply 3: M1 is a core: state it as a core layer, {"core": "M1", "thickness_mm": ...}']
    assert problems({"material": "divinycell-h45", "angle_degrees": 0, "thickness_mm": 1}) == [
        'R1 ply 3: divinycell-h45 is a sandwich core: state it as a core layer, {"core": "divinycell-h45", "thickness_mm": ...}']
    assert problems({"core": MATERIAL, "thickness_mm": 10}) == [
        f"R1 ply 3: {MATERIAL} is a ply material, not a sandwich core: state it as a ply"]
    honeycomb = problems({"core": "nomex-aramid", "thickness_mm": 10})
    assert len(honeycomb) == 1 and "the library cannot make a core layer of nomex-aramid" in honeycomb[0]
    assert honeycomb[0].endswith('state its values as a core of the setup\'s own ("is": "core")')
    assert problems({"core": "M2", "thickness_mm": 10}) == [
        'R1 ply 3: M2 is not a material of the setup\'s own: state it in materials, with "is": "core"']
    assert problems(analysis="progressive") == [
        "R1 has a sandwich core layer, and a progressive failure analysis follows plies only for now: solve it as a static analysis, "
        "which checks the core's shear"]
    with pytest.raises(PartSetupRefused, match="angle_degrees"):
        check_part_setup(copy.deepcopy(mapped), sandwich(mapped, {"core": "M1", "thickness_mm": 10, "angle_degrees": 0}))
    # a plate's plies are of one ply material
    assert "a sandwich core layer" in plate_of(copy.deepcopy(mapped), sandwich(mapped)).reasons[-1]


def test_the_governing_load_case_is_the_lowest_ratio_of_a_ply_or_a_core():
    rows = [{"lowest_strength_ratio": 3.0, "lowest_core_shear_ratio": 1.2, "largest_displacement_mm": 1.0},
            {"lowest_strength_ratio": 2.0, "lowest_core_shear_ratio": 4.0, "largest_displacement_mm": 2.0},
            {"lowest_strength_ratio": None, "largest_displacement_mm": 9.0}]
    assert governing(rows) == 0
    rows[0]["lowest_core_shear_ratio"] = None
    assert governing(rows) == 1

