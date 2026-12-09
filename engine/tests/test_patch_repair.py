"""A stepped patch repair from its description (ADR-0131, and its amendment 1 for a patch bonded on top): every case in validation/patch_repair_cases against the engine, its
expected numbers against the closed form worked without the engine in validation/closed_forms.py (ADR-0007, ADR-0042), the
slice's rectangles against the level-by-level rule and against sums written out here, and what the description refuses."""

import dataclasses
import importlib.util
import itertools
import math
import re
import tomllib
from pathlib import Path

import numpy as np
import pytest

from anisotropy_engine.lamina import Lamina
from anisotropy_engine.laminate import Ply, abd_matrices
from anisotropy_engine.repair import (
    Adhesive, Delamination, PocketResin, Repair, RepairError, RepairMaterial, Step, areas, bond_lengths, check_regions, lap_steps, region_at, regions, repair_from_dict,
    interfaces, repair_lap, repair_report, resin_stiffness, shared_stiffnesses, step_lap, stretching_matrix, unrepaired_regions, volumes,
)
from anisotropy_engine.repair.description import DELAMINATION_PENALTY
from anisotropy_engine.units import UNIT_SYSTEMS

ENGINE = Path(__file__).parents[1]
VALIDATION = ENGINE / "validation"
CASES = sorted((VALIDATION / "patch_repair_cases").glob("*.toml"))
# A real repair of the team's or a course's, with its answers, stays outside the repository (ADR-0042): same format, run when present.
LOCAL = sorted((ENGINE.parent / ".local" / "repair" / "patch-cases").glob("*.toml"))
EXAMPLE = ENGINE / "examples" / "example-patch-repair.toml"
WITH_COVER = VALIDATION / "patch_repair_cases" / "constructed-cross-ply-patch-with-a-cover-ply.toml"

PLY = RepairMaterial("Test ply", Lamina(E1=150e9, E2=9e9, G12=5e9, nu12=0.3), 0.15e-3)
FILM = Adhesive(shear_modulus_pa=900e6, thickness_m=0.1e-3, shear_strength_pa=30e6)
QUASI = (45, 0, -45, 90, 90, -45, 0, 45)
SHEET = RepairMaterial("Test sheet", Lamina(E1=70e9, E2=70e9, G12=27e9, nu12=0.3), 0.08e-3)  # equally stiff both ways, thinner than a ply


def repair(**changes) -> Repair:
    """Four steps of one ply into an eight-ply laminate, 25 mm of damage, 12 mm steps, in a 400 mm by 300 mm panel."""
    values = dict(parent_material=PLY, parent_angles=QUASI, damage_diameter_m=25e-3, steps=4, step_length_m=12e-3, adhesive=FILM,
                  panel_length_m=0.4, panel_width_m=0.3)
    return Repair(**{**values, **changes})


FAMILY = {
    "four steps": {},
    "four steps and a cover ply": dict(cover_angles=(45,), cover_overlap_m=10e-3),
    "eight steps through, two cover plies": dict(steps=8, cover_angles=(45, -45), cover_overlap_m=10e-3),
    "eight steps through": dict(steps=8),
    "two steps of two plies": dict(steps=2, plies_per_step=2),
    "four steps of two plies, through": dict(steps=4, plies_per_step=2),
    "one step through under cover plies": dict(steps=1, plies_per_step=8, cover_angles=(0, 90), cover_overlap_m=20e-3),
    "one step of one ply": dict(steps=1),
    "a patch of other angles": dict(steps=3, patch_angles=(0, 0, 45)),
    "steps of their own lengths": dict(step_length_m=8e-3, step_lengths_m=(15e-3, 8e-3, 11e-3)),
    "steps of their own lengths, through, under a thinner sheet": dict(steps=8, step_length_m=6e-3, step_lengths_m=(9e-3, 6e-3, 6e-3, 7e-3, 7e-3, 7e-3, 7e-3),
                                                                     cover_angles=(0,), cover_overlap_m=9e-3, cover_material=SHEET),
}


def closed_forms():
    spec = importlib.util.spec_from_file_location("closed_forms", VALIDATION / "closed_forms.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load(path: Path) -> dict:
    return tomllib.loads(path.read_text(encoding="utf-8"))


def flat(value) -> list[float]:
    return [float(v) for v in np.ravel(value)]


def answers(case: dict) -> dict:
    """What the engine says of a case, under the keys an `[expected]` table uses."""
    made, load_ = repair_from_dict({key: value for key, value in case.items() if key != "expected"})
    report = repair_report(made, case["units"], load_)
    lap = report["lap"]
    kinds = ("parent", "adhesive", "patch", "cover") + (("resin",) if "resin" in report["areas"] else ())  # a pocket's resin (ADR-0199)
    bond = report["bond_lengths"]
    got = {
        "cut_radii": report["sizes"]["cut_radii"],
        "areas": [report["areas"][kind] for kind in kinds],
        "volumes": [report["volumes"][kind] for kind in kinds],
        "bond_on_laminate": [sum(value for name, value in bond.items() if name != "cut_faces"), report["sizes"]["depth"]],
        "step_stiffnesses": [[step["patch_modulus"] * step["patch_thickness"], step["laminate_modulus"] * step["laminate_thickness"]]
                             for step in lap["steps"]],
    }
    if "answer" in lap:
        got.update({key: lap["answer"][key] for key in ("boundary_forces", "shear_at_ends", "elastic_limit_load") if key in lap["answer"]})
        got["peak_shear"] = lap["answer"]["peak_shear"]["value"]
    return got


# ------------------------------------------------------------------------------------------------- the cases

def test_there_are_cases_and_each_has_its_closed_form():
    assert len(CASES) >= 4 and sum(load(path).get("kind") == "external" for path in CASES) >= 2
    assert {path.stem for path in CASES} == set(closed_forms().PATCH_REPAIR_CASES)


@pytest.mark.parametrize("path", CASES, ids=[path.stem for path in CASES])
def test_every_expected_value_is_the_closed_form(path):
    case = load(path)
    reference = closed_forms().PATCH_REPAIR_CASES[path.stem](case)
    expected = {key: value for key, value in case["expected"].items() if key != "tolerance"}
    assert set(expected) == set(reference)
    for key, value in expected.items():
        assert flat(value) == pytest.approx(flat(reference[key]), rel=1e-9, abs=1e-12), f"{path.stem}: {key}"


@pytest.mark.parametrize("path", CASES + LOCAL, ids=[path.stem for path in CASES + LOCAL])
def test_the_engine_reproduces_the_case(path):
    case = load(path)
    for field in ("title", "source", "units"):
        assert field in case
    got = answers(case)
    tolerance = case["expected"]["tolerance"]
    count = 0
    for key, value in case["expected"].items():
        if key == "tolerance":
            continue
        assert flat(got[key]) == pytest.approx(flat(value), rel=tolerance, abs=1e-9), f"{path.stem}: {key}"
        count += len(flat(value))
    assert count >= (2 if path in LOCAL else 20)


# ------------------------------------------------------------------------------------------------- the description

def test_steps_are_counted_from_the_top_and_the_deepest_has_the_damages_diameter():
    made = repair()
    assert [made.cut_radius_m(step) for step in (1, 2, 3, 4)] == pytest.approx([48.5e-3, 36.5e-3, 24.5e-3, 12.5e-3])
    assert made.patch_radius_m == pytest.approx(48.5e-3) and made.cover_radius_m == made.patch_radius_m
    assert made.thickness_m == pytest.approx(1.2e-3) and made.depth_m == pytest.approx(0.6e-3) and not made.through
    assert [made.parent_ply_step(ply) for ply in range(1, 9)] == [None, None, None, None, 4, 3, 2, 1]
    # unless said, the patch is the laminate's own material in the angles of the plies removed, deepest first
    assert made.patch_material is PLY and made.patch_angles == (90.0, -45.0, 0.0, 45.0)
    assert [made.patch_group(step) for step in (1, 4)] == [(45.0,), (90.0,)]
    pairs = repair(steps=2, plies_per_step=2)
    assert pairs.patch_group(1) == (0.0, 45.0) and pairs.patch_group(2) == (90.0, -45.0)
    assert [pairs.parent_ply_step(ply) for ply in (4, 5, 6, 7, 8)] == [None, 2, 2, 1, 1]
    assert repair(steps=8).through and repair(steps=4, plies_per_step=2).through


@pytest.mark.parametrize("changes, words", [
    (dict(steps=9), "remove 9 plies, and the laminate has 8"),
    (dict(steps=0), "The number of steps must be a whole number"),
    (dict(steps=2.0), "The number of steps must be a whole number"),
    (dict(parent_angles=()), "at least one ply"),
    (dict(parent_angles=(0, 120)), "from -90 to 90 degrees"),
    (dict(parent_angles="0/90"), "must be a list of ply angles"),
    (dict(damage_diameter_m=0), "The damage's diameter must be a positive"),
    (dict(step_length_m=float("nan")), "The step length must be a positive"),
    (dict(patch_angles=(0, 90)), "The patch needs 4 plies"),
    (dict(patch_material=RepairMaterial("Thicker ply", PLY.lamina, 0.2e-3)), "must be as thick as the laminate's"),
    (dict(cover_overlap_m=5e-3), "no cover ply is listed"),
    (dict(cover_angles=(45,)), "The cover plies' overlap must be a positive"),
    (dict(adhesive=Adhesive(900e6, 0.15e-3)), "must be thinner than the plies of one step"),
    (dict(steps=1, plies_per_step=8), "leaves no ledge to bond to"),
    (dict(panel_width_m=0.09), "so the panel must be longer and wider"),
    (dict(adhesive=None), "needs its adhesive"),
    (dict(parent_material=None), "needs its ply material"),
])
def test_what_is_not_a_repair_is_refused_in_words(changes, words):
    with pytest.raises(RepairError, match=words):
        repair(**changes)


def test_steps_of_their_own_lengths_are_cut_from_the_widest_inward_and_the_shortest_is_the_step_length():
    made = repair(step_length_m=8e-3, step_lengths_m=(15e-3, 8e-3, 11e-3))
    assert [made.cut_radius_m(step) for step in (1, 2, 3, 4)] == pytest.approx([46.5e-3, 31.5e-3, 23.5e-3, 12.5e-3])
    assert made.ledge_lengths_m == pytest.approx((15e-3, 8e-3, 11e-3)) and repair().ledge_lengths_m == pytest.approx((12e-3,) * 3)
    assert [step.length_m for step in lap_steps(made)[0]] == pytest.approx([15e-3, 8e-3, 11e-3, 12.5e-3])  # the ledges, then the floor


@pytest.mark.parametrize("changes, words", [
    (dict(step_lengths_m=(12e-3, 12e-3)), "4 steps have 3 ledges between them, so the list holds 3 step lengths, one for each ledge from the widest step inward; it holds 2"),
    (dict(steps=2, step_lengths_m=(12e-3, 12e-3)), "2 steps have 1 ledge between them, so the list holds 1 step length, for the ledge; it holds 2"),
    (dict(steps=1, step_lengths_m=(12e-3,)), "One step has no ledge between steps"),
    (dict(step_lengths_m=(15e-3, 13e-3, 14e-3)), "the step length is the shortest of them"),
    (dict(step_lengths_m=(15e-3, -12e-3, 13e-3)), "The length of step 2 must be a positive"),
    (dict(step_lengths_m=12e-3), "must be a list of lengths"),
    (dict(cover_material=SHEET), "A material is given for cover plies, and no cover ply is listed"),
    (dict(cover_angles=(0,), cover_overlap_m=5e-3, cover_material="Test sheet"), "The cover plies' material must be a ply material"),
])
def test_what_is_not_a_list_of_step_lengths_or_a_cover_material_is_refused_in_words(changes, words):
    with pytest.raises(RepairError, match=re.escape(words)):
        repair(**changes)


def test_a_cover_of_its_own_material_is_its_own_thickness_and_stiffness_in_the_lap():
    made = repair(cover_angles=(0, 0), cover_overlap_m=10e-3, cover_material=SHEET)
    assert made.material("cover") is SHEET and made.material("patch") is PLY and repair(cover_angles=(0,), cover_overlap_m=5e-3).material("cover") is PLY
    assert made.cover_ply_thickness_m == SHEET.ply_thickness_m and made.cover_thickness_m == pytest.approx(0.16e-3)
    covers = [part for part in regions(made) if part.kind == "cover"]
    assert [part.z1 - part.z0 for part in covers] == pytest.approx([0.08e-3, 0.08e-3])
    over_the_laminate = lap_steps(made)[0][0]  # the cover's overlap: the sheet's two plies alone over the whole laminate
    sheet, laminate = stretching_matrix(SHEET, (0, 0)), stretching_matrix(PLY, QUASI)
    assert over_the_laminate.outer_thickness_m == pytest.approx(0.16e-3)
    assert (over_the_laminate.outer_modulus_pa * over_the_laminate.outer_thickness_m,
            over_the_laminate.inner_modulus_pa * over_the_laminate.inner_thickness_m) == pytest.approx(shared_stiffnesses(sheet, laminate), rel=1e-12)
    with pytest.raises(RepairError, match="A ply's part is the laminate, the patch or a cover ply"):
        made.material("adhesive")


def test_the_bondline_must_fit_in_a_step_and_in_the_damage():
    thick = RepairMaterial("Thick ply", PLY.lamina, 0.5e-3)
    with pytest.raises(RepairError, match="thinner than a step is long"):
        repair(parent_material=thick, step_length_m=0.3e-3, adhesive=Adhesive(900e6, 0.4e-3))
    with pytest.raises(RepairError, match="thinner than a step is long"):
        repair(parent_material=thick, damage_diameter_m=0.6e-3, adhesive=Adhesive(900e6, 0.4e-3))


# ------------------------------------------------------------------------------------------------- the slice

@pytest.mark.parametrize("name", FAMILY)
def test_the_rectangles_do_not_overlap_and_agree_with_the_level_by_level_rule(name):
    made = repair(**FAMILY[name])
    parts = regions(made)
    for a, b in itertools.combinations(parts, 2):
        assert not (min(a.r1, b.r1) - max(a.r0, b.r0) > 1e-12 and min(a.z1, b.z1) - max(a.z0, b.z0) > 1e-12), f"{a.name} overlaps {b.name}"
    check_regions(made)
    for part in parts:
        assert part.r1 > part.r0 >= 0 and part.z1 > part.z0 >= 0
    assert [part.name for part in parts if part.kind == "parent"] == [f"Laminate ply {k} ({angle:g}°)" for k, angle in enumerate(QUASI, 1)]
    assert len([part for part in parts if part.kind == "patch"]) == made.plies_removed
    # and the other way about: a grid of points over the whole slice, each one in a rectangle of the kind its level gives, or in none
    edge, top = made.panel_length_m / 2, made.thickness_m + FILM.thickness_m + made.cover_thickness_m
    for r in np.linspace(0, edge, 173)[1:-1]:
        for z in np.linspace(0, top * 1.05, 61)[1:-1]:
            holders = [part.kind for part in parts if part.r0 < r < part.r1 and part.z0 < z < part.z1]
            on_an_edge = any(min(abs(r - part.r0), abs(r - part.r1)) < 1e-9 or min(abs(z - part.z0), abs(z - part.z1)) < 1e-9 for part in parts)
            if not on_an_edge:
                assert holders == ([region_at(made, r, z)] if region_at(made, r, z) else []), f"r = {r}, z = {z}"


@pytest.mark.parametrize("name", FAMILY)
def test_the_areas_and_volumes_are_the_sums_written_out_from_the_description(name):
    made = repair(**FAMILY[name])
    eta, g, h = FILM.thickness_m, made.group_thickness_m, made.thickness_m
    changes = FAMILY[name]
    t = changes.get("cover_material", PLY).ply_thickness_m  # a cover ply's own thickness
    ledges = changes.get("step_lengths_m", (made.step_length_m,) * (made.steps - 1))
    radius = [made.damage_diameter_m / 2 + math.fsum(ledges[j - 1:]) for j in range(1, made.steps + 1)]
    reach = radius[0] + made.cover_overlap_m
    cover = len(made.cover_angles)
    cavity, patch = sum(r * g for r in radius), sum((r - eta) * g for r in radius)
    proud = eta * (radius[0] - eta)  # the patch stands one bondline above the top face
    above = eta * (reach - radius[0] + eta) if cover else 0.0
    empty = eta * (radius[-1] - eta) if made.through else 0.0
    got = areas(made)
    assert got["parent"] == pytest.approx(made.panel_length_m / 2 * h - cavity, rel=1e-12)
    assert got["patch"] == pytest.approx(patch, rel=1e-12)
    assert got["adhesive"] == pytest.approx(cavity + proud + above - patch - empty, rel=1e-10)
    assert got["cover"] == pytest.approx(reach * cover * t, abs=1e-18)
    disc = lambda r, height: math.pi * r**2 * height  # noqa: E731
    swept = volumes(made)
    assert swept["parent"] == pytest.approx(made.panel_length_m * made.panel_width_m * h - sum(disc(r, g) for r in radius), rel=1e-12)
    assert swept["patch"] == pytest.approx(sum(disc(r - eta, g) for r in radius), rel=1e-12)
    assert swept["cover"] == pytest.approx(disc(reach, cover * t), abs=1e-18)
    expected = (sum(disc(r, g) for r in radius) + disc(radius[0] - eta, eta) - swept["patch"]
                + ((disc(reach, eta) - disc(radius[0] - eta, eta)) if cover else 0.0) - (disc(radius[-1] - eta, eta) if made.through else 0.0))
    assert swept["adhesive"] == pytest.approx(expected, rel=1e-10)
    bond = bond_lengths(made)
    assert bond["ledges"] == pytest.approx(math.fsum(ledges))
    assert bond["floor"] == (0.0 if made.through else pytest.approx(radius[-1]))
    assert bond["cover"] == pytest.approx(made.cover_overlap_m)
    faces = [part for part in regions(made) if part.name.startswith("Adhesive on the cut face")]
    assert bond["cut_faces"] == pytest.approx(sum(part.z1 - part.z0 for part in faces), rel=1e-12) and len(faces) == made.steps


def test_the_patch_stands_one_bondline_proud_and_a_through_cut_leaves_one_empty_under_it():
    made = repair(steps=8)
    eta, h = FILM.thickness_m, made.thickness_m
    assert region_at(made, 5e-3, h + eta / 2) == "patch" and region_at(made, 5e-3, h + 1.5 * eta) is None
    assert region_at(made, 5e-3, eta / 2) is None and region_at(made, 5e-3, 1.5 * eta) == "patch"
    assert region_at(made, made.cut_radius_m(8) - eta / 2, eta / 2) == "adhesive"  # the cut face's adhesive runs to the bottom face
    partial = repair()
    floor = h - partial.depth_m
    assert region_at(partial, 5e-3, floor + eta / 2) == "adhesive" and region_at(partial, 5e-3, floor - eta / 2) == "parent"
    assert region_at(partial, 0.3, 1e-4) is None and region_at(partial, 5e-3, -1e-6) is None  # outside the half slice


# ------------------------------------------------------------------------------------------------- the lap

def test_two_bonded_stacks_share_the_sections_stiffness():
    """Each stack's E t is its share of the bonded section's: the two add up to 1 / a11 of the section, and the shares are
    the forces the stacks carry when the section is strained by a load along x (worked here from the plies themselves)."""
    over, under = (45.0, 0.0), (45.0, 0.0, -45.0, 90.0, 90.0, -45.0)
    outer, inner = stretching_matrix(PLY, over), stretching_matrix(PLY, under)
    so, si = shared_stiffnesses(outer, inner)
    stack = [Ply(material=PLY.lamina, angle_deg=angle, thickness_m=PLY.ply_thickness_m) for angle in under + over]
    whole, _, _ = abd_matrices(stack)
    strain = np.linalg.solve(whole, [1.0, 0.0, 0.0])  # per unit load along x, free to contract and to shear
    assert so + si == pytest.approx(1 / strain[0], rel=1e-12)
    assert so * strain[0] == pytest.approx((outer @ strain)[0], rel=1e-12) and si * strain[0] == pytest.approx((inner @ strain)[0], rel=1e-12)
    # plies all at 0 degrees share by thickness, each at the ply's own modulus
    zeros = shared_stiffnesses(stretching_matrix(PLY, (0, 0)), stretching_matrix(PLY, (0, 0, 0)))
    assert zeros == pytest.approx((150e9 * 0.3e-3, 150e9 * 0.45e-3), rel=1e-12)
    with pytest.raises(RepairError, match="at least one ply"):
        stretching_matrix(PLY, ())


def test_a_patch_in_the_laminates_own_angles_restores_the_laminates_stiffness_on_every_ledge():
    made = repair()
    steps, names, continues = lap_steps(made)
    assert names == ["Ledge of step 1", "Ledge of step 2", "Ledge of step 3", "Floor"] and continues
    assert [step.length_m for step in steps] == pytest.approx([12e-3, 12e-3, 12e-3, 12.5e-3])
    laminate, _, _ = abd_matrices([Ply(material=PLY.lamina, angle_deg=angle, thickness_m=PLY.ply_thickness_m) for angle in QUASI])
    whole = 1 / np.linalg.inv(laminate)[0, 0]
    for k, step in enumerate(steps, 1):
        assert step.outer_thickness_m == pytest.approx(k * 0.15e-3) and step.inner_thickness_m == pytest.approx((8 - k) * 0.15e-3)
        assert step.outer_modulus_pa * step.outer_thickness_m + step.inner_modulus_pa * step.inner_thickness_m == pytest.approx(whole, rel=1e-12)
    covered, names, _ = lap_steps(repair(cover_angles=(45, -45), cover_overlap_m=10e-3))
    assert names[0] == "Cover overlap" and covered[0].length_m == pytest.approx(10e-3)
    assert covered[0].outer_thickness_m == pytest.approx(0.3e-3) and covered[0].inner_thickness_m == pytest.approx(1.2e-3)
    through, names, continues = lap_steps(repair(steps=8))
    assert names == [f"Ledge of step {k}" for k in range(1, 8)] and not continues
    assert through[-1].inner_thickness_m == pytest.approx(0.15e-3)  # one ply of the laminate is left under the last ledge


def test_a_lap_that_ends_at_a_plane_of_symmetry_has_no_shear_stress_there():
    """One step between uniform adherends, both crossing the plane of symmetry at its end: with P the force the outer one
    carries when the two strain alike, N(L) = P (1 - 1 / cosh(lam L)) and tau(0) = P lam tanh(lam L)."""
    step = Step(15e-3, 1.0e-3, 48e9, 2.0e-3, 55e9)
    load = 200e3
    lap = step_lap([step], FILM, load, inner_continues=True)
    so, si = 48e9 * 1.0e-3, 55e9 * 2.0e-3
    lam = math.sqrt(FILM.shear_modulus_pa / FILM.thickness_m * (1 / so + 1 / si))
    shared = load * so / (so + si)
    assert lap.forces[0] == 0 and lap.forces[1] == pytest.approx(shared * (1 - 1 / math.cosh(lam * 15e-3)), rel=1e-12)
    assert lap.shear_at_ends[0, 0] == pytest.approx(shared * lam * math.tanh(lam * 15e-3), rel=1e-12)
    assert lap.shear_at_ends[0, 1] == pytest.approx(0.0, abs=1e-6)
    # cutting the step in pieces changes nothing, and a long one hands the patch its whole share
    pieces = step_lap([Step(5e-3, 1.0e-3, 48e9, 2.0e-3, 55e9)] * 3, FILM, load, inner_continues=True)
    assert pieces.forces[-1] == pytest.approx(lap.forces[1], rel=1e-12) and pieces.shear_at_ends[0, 0] == pytest.approx(lap.shear_at_ends[0, 0], rel=1e-12)
    long = step_lap([Step(0.5, 1.0e-3, 48e9, 2.0e-3, 55e9)], FILM, load, inner_continues=True)
    assert long.forces[1] == pytest.approx(shared, rel=1e-9)
    # the patch never takes more than the load, and the laminate under it keeps the rest
    assert 0 < lap.forces[1] < shared < load


def test_the_repairs_lap_is_the_stepped_lap_of_its_steps():
    made = repair(cover_angles=(45,), cover_overlap_m=10e-3)
    steps, _, continues = lap_steps(made)
    lap, direct = repair_lap(made, 150e3), step_lap(steps, FILM, 150e3, inner_continues=continues)
    assert flat(lap.forces) == pytest.approx(flat(direct.forces), rel=1e-12)
    assert lap.shear_at_ends[-1, 1] == pytest.approx(0.0, abs=1e-6) and 0 < lap.forces[-1] < 150e3
    x, tau, force = lap.distribution(4001)
    assert np.trapezoid(tau, x) == pytest.approx(lap.forces[-1], rel=1e-6)  # the adhesive hands the patch what it carries at the middle
    through = repair_lap(repair(steps=8), 150e3)
    assert through.forces[-1] == pytest.approx(150e3, rel=1e-12)  # where the laminate ends the patch carries everything


# ------------------------------------------------------------------------------------------------- the file

def test_the_example_reads_and_reports_in_its_own_units():
    case = load(EXAMPLE)
    made, load_ = repair_from_dict(case)
    assert made.steps == 4 and made.cover_angles == (45.0,) and load_ == pytest.approx(100e3)
    assert made.parent_material.name == "IM7 / 8552" and made.patch_angles == (90.0, -45.0, 0.0, 45.0)
    report = repair_report(made, "mm-MPa", load_)
    assert report["sizes"]["cut_radii"] == pytest.approx([50.0, 37.5, 25.0, 12.5]) and report["sizes"]["repair_diameter"] == pytest.approx(125.0)
    assert report["sizes"]["plies_left"] == 4 and not report["sizes"]["through"]
    assert [step["name"] for step in report["lap"]["steps"]] == ["Cover overlap", "Ledge of step 1", "Ledge of step 2", "Ledge of step 3", "Floor"]
    assert len(report["regions"]) == len(regions(made)) == 22
    answer = report["lap"]["answer"]
    assert answer["boundary_forces"][0] == 0 and 0 < answer["boundary_forces"][-1] < 100.0
    assert answer["elastic_limit_load"] == pytest.approx(100.0 * 30.0 / answer["peak_shear"]["value"], rel=1e-12)
    # the same repair reported in inches and psi is the same repair
    us = repair_report(made, "psi", load_)
    inch, psi, lb_in = (UNIT_SYSTEMS["psi"][key][0] for key in ("length", "stress", "N"))
    assert us["sizes"]["patch_diameter"] * inch == pytest.approx(0.1) and us["areas"]["patch"] * inch**2 == pytest.approx(areas(made)["patch"])
    assert us["lap"]["answer"]["peak_shear"]["value"] * psi == pytest.approx(answer["peak_shear"]["value"] * 1e6, rel=1e-12)
    assert us["lap"]["answer"]["elastic_limit_load"] * lb_in == pytest.approx(answer["elastic_limit_load"] * 1e3, rel=1e-12)
    assert "answer" not in repair_report(made, "mm-MPa")["lap"]  # no load, no answer


def test_a_file_states_its_materials_by_the_library_or_in_full_and_a_patch_by_its_angles_alone():
    case = load(WITH_COVER)
    case.pop("expected")
    typed, _ = repair_from_dict(case)
    assert typed.parent_material.name == "Constructed ply" and typed.parent_material.ply_thickness_m == pytest.approx(0.2e-3)
    other = {**case, "patch": {"layup": [0, 0, 90]}}
    made = repair_from_dict(other)[0]
    assert made.patch_angles == (0.0, 0.0, 90.0) and made.patch_material is made.parent_material
    library = {**case, "parent": {"library": "im7-8552", "ply_thickness": 0.2, "layup": case["parent"]["layup"]},
               "patch": {"library": "im7-8552", "ply_thickness": 0.2}}
    made, _ = repair_from_dict(library)
    assert made.patch_material.name == "IM7 / 8552" and made.patch_angles == (0.0, 90.0, 0.0)
    assert "applied" not in case or repair_from_dict({key: value for key, value in case.items() if key != "applied"})[1] is None


def test_a_file_states_a_flush_strip_by_its_patchs_shape_alone_or_beside_its_material_and_angles():
    """ADR-0131 amendment 4: `shape = "strip"` in [patch] cuts every step straight across the panel; with no other key the
    patch is still the laminate's material in the angles of the plies removed."""
    case = load(WITH_COVER)
    case.pop("expected")
    case["panel"] = {**case["panel"], "width": 10.0}  # far narrower than the repair is long
    alone = repair_from_dict({**case, "patch": {"shape": "strip"}})[0]
    assert alone.patch_shape == "strip" and alone.patch_material is alone.parent_material
    assert alone.patch_angles == repair_from_dict({key: value for key, value in case.items() if key != "patch"} | {"panel": {**case["panel"], "width": 500.0}})[0].patch_angles
    angles = repair_from_dict({**case, "patch": {"shape": "strip", "layup": [0, 0, 90]}})[0]
    assert angles.patch_shape == "strip" and angles.patch_angles == (0.0, 0.0, 90.0)
    with pytest.raises(RepairError, match=r"\[patch\]: shape must be one of round, strip"):
        repair_from_dict({**case, "patch": {"shape": "oval"}})
    with pytest.raises(RepairError, match="so the panel must be longer and wider"):
        repair_from_dict({**case, "patch": {"shape": "round"}})


def test_a_strip_is_gripped_at_its_ends_and_free_to_bend_and_a_round_repair_is_not():
    """ADR-0195: `[panel] held = "ends"` grips a strip at its two ends; a round repair's panel would bend in three dimensions,
    so it is refused in words. Held flat unless said, and the report says which."""
    case = load(WITH_COVER)
    case.pop("expected")
    strip = {**case, "patch": {"shape": "strip"}, "panel": {**case["panel"], "width": 25.0}}
    assert repair_from_dict(strip)[0].panel_held == "flat"
    gripped = repair_from_dict({**strip, "panel": {**strip["panel"], "held": "ends"}})[0]
    assert gripped.panel_held == "ends" and repair_report(gripped, "mm-MPa")["panel_held"] == "ends"
    with pytest.raises(RepairError, match="Only a strip can be gripped at its ends"):
        repair_from_dict({**case, "panel": {**case["panel"], "held": "ends"}})
    with pytest.raises(RepairError, match="The panel is held one of flat, ends, got 'clamped'"):
        repair_from_dict({**strip, "panel": {**strip["panel"], "held": "clamped"}})


def test_a_gripped_strip_states_a_gauge_shorter_than_its_free_length_on_one_of_its_faces():
    """ADR-0196: `[panel] gauge` and `gauge_face` state a gauge centred on the repair, as a coupon's test reads it: only on a strip
    gripped at its ends, shorter than the length free between the grips, on the back face unless said."""
    case = load(WITH_COVER)
    case.pop("expected")
    gripped = {**case, "patch": {"shape": "strip"}, "panel": {**case["panel"], "width": 25.0, "held": "ends"}}
    repair = repair_from_dict({**gripped, "panel": {**gripped["panel"], "gauge": 50.0}})[0]
    assert repair.gauge_length_m == pytest.approx(0.05) and repair.gauge_face == "back"
    assert repair_report(repair, "mm-MPa")["gauge"] == {"length": pytest.approx(50.0), "face": "back"}
    front = repair_from_dict({**gripped, "panel": {**gripped["panel"], "gauge": 50.0, "gauge_face": "front"}})[0]
    assert front.gauge_face == "front" and repair_report(repair_from_dict(gripped)[0], "mm-MPa")["gauge"] is None
    with pytest.raises(RepairError, match="A gauge reads a strip gripped at its ends"):
        repair_from_dict({**gripped, "panel": {**gripped["panel"], "held": "flat", "gauge": 50.0}})
    with pytest.raises(RepairError, match="The gauge must be shorter than the length free between the grips"):
        repair_from_dict({**gripped, "panel": {**gripped["panel"], "gauge": gripped["panel"]["length"]}})
    with pytest.raises(RepairError, match="gauge_face says which face a gauge reads, and no gauge length is stated"):
        repair_from_dict({**gripped, "panel": {**gripped["panel"], "gauge_face": "front"}})
    with pytest.raises(RepairError, match="The gauge is on one of the faces back, front, got 'side'"):
        repair_from_dict({**gripped, "panel": {**gripped["panel"], "gauge": 50.0, "gauge_face": "side"}})
    with pytest.raises(RepairError, match="The gauge's length must be"):
        repair_from_dict({**gripped, "panel": {**gripped["panel"], "gauge": -5.0}})


@pytest.mark.parametrize("change, words", [
    (lambda case: case.update(units="cgs"), "units must be one of"),
    (lambda case: case.pop("damage"), r"needs \[damage\]"),
    (lambda case: case["steps"].pop("length"), r"\[steps\] is missing: length"),
    (lambda case: case["steps"].update(taper=3), r"\[steps\] has values a repair does not read: taper"),
    (lambda case: case.update(backing={"layup": [0]}), "tables it does not read: backing"),
    (lambda case: case["parent"].update(library="im7-8552"), r"\[parent\] has values a repair does not read"),
    (lambda case: case["parent"].pop("E2"), r"\[parent\] is missing: E2"),
    (lambda case: case["parent"].update(E1=-1.0), r"\[parent\]: the ply constants"),
    (lambda case: case.update(parent={"library": "no-such-ply", "layup": [0, 90, 45, -45, -45, 45, 90, 0]}), "unknown library material"),
    (lambda case: case["cover"].pop("overlap"), r"\[cover\] is missing: overlap"),
    (lambda case: case["adhesive"].update(thickness="thin"), "must be a number"),
    (lambda case: case["adhesive"].update(shear_modulus=0.0), r"\[adhesive\]: The adhesive's shear modulus"),
    (lambda case: case["steps"].update(count=7), "remove 7 plies"),
    (lambda case: case["applied"].update(moment=1.0), r"\[applied\] has values a repair does not read"),
])
def test_a_file_that_does_not_state_a_repair_is_refused_in_words(change, words):
    case = load(WITH_COVER)
    case.pop("expected")
    change(case)
    with pytest.raises(RepairError, match=words):
        repair_from_dict(case)
    with pytest.raises(RepairError, match="units must be one of"):
        repair_report(repair(), "cgs")


# ------------------------------------------------------------------------------------------------- a patch bonded on top

FABRIC = RepairMaterial("Test fabric", Lamina(E1=24e9, E2=24e9, G12=5e9, nu12=0.15), 0.22e-3)
STRIP_CASE = VALIDATION / "patch_repair_cases" / "constructed-external-strip-patch-of-another-material.toml"


def external(**changes) -> Repair:
    """Three steps of two fabric plies bonded on the eight-ply laminate over a 25 mm hole: 12 mm ledges, the shortest plies
    20 mm past the hole's edge, a strip across a panel 400 mm by 80 mm."""
    values = dict(parent_material=PLY, parent_angles=QUASI, damage_diameter_m=25e-3, steps=3, step_length_m=12e-3, adhesive=FILM,
                  panel_length_m=0.4, panel_width_m=0.08, plies_per_step=2, kind="external", patch_material=FABRIC,
                  patch_angles=(0, 45, 0, 45, 0, 0), patch_overlap_m=20e-3, patch_shape="strip")
    return Repair(**{**values, **changes})


EXTERNAL_FAMILY = {
    "a strip of three steps of two plies": {},
    "a round patch": dict(patch_shape="round", panel_width_m=0.3),
    "one step, a plain doubler": dict(steps=1, patch_angles=(0, 90)),
    "the laminate's own ply, one to a step": dict(patch_material=None, plies_per_step=1, steps=4, patch_angles=(0, 45, -45, 0)),
}


def test_an_external_patch_is_counted_from_the_laminate_up_and_cuts_no_step():
    made = external()
    assert [made.cut_radius_m(step) for step in (1, 2, 3)] == pytest.approx([56.5e-3, 44.5e-3, 32.5e-3])  # 12.5 + 20 + (3 - j) 12
    assert made.patch_radius_m == pytest.approx(56.5e-3) == made.cover_radius_m
    assert made.external and made.through and made.depth_m == 0 and made.plies_removed == 0 and made.patch_plies == 6
    assert made.group_thickness_m == pytest.approx(0.44e-3) and made.patch_thickness_m == pytest.approx(1.32e-3)
    assert [made.parent_ply_step(ply) for ply in range(1, 9)] == [None] * 8
    assert [made.patch_group(step) for step in (1, 2, 3)] == [(0.0, 45.0), (0.0, 45.0), (0.0, 0.0)]  # step 1 lies on the laminate
    assert external(patch_material=None).patch_material is PLY
    assert not repair().external and repair().patch_plies == 4


@pytest.mark.parametrize("changes, words", [
    (dict(kind="scarf"), "The kind of repair is one of flush, external"),
    (dict(patch_shape="square"), "The patch's shape is one of round, strip"),
    (dict(patch_angles=None), "needs its plies listed, from the one on the laminate upward"),
    (dict(patch_angles=(0, 0, 0)), "make a patch of 6 plies, and 3 are listed"),
    (dict(cover_angles=(45,), cover_overlap_m=5e-3), "has no cover plies"),
    (dict(patch_overlap_m=0.0), "The patch's overlap past the damage's edge must be a positive"),
    (dict(patch_overlap_m=0.05e-3), "thinner than a step is long and than the patch's overlap"),
    (dict(panel_length_m=0.1), "needs a panel longer than the patch and wider than the hole"),
    (dict(damage_diameter_m=90e-3), "needs a panel longer than the patch and wider than the hole"),
    (dict(patch_shape="round"), "so the panel must be longer and wider"),
])
def test_what_is_not_an_external_repair_is_refused_in_words(changes, words):
    with pytest.raises(RepairError, match=words):
        external(**changes)


def test_a_flush_repair_takes_no_patch_overlap():
    with pytest.raises(RepairError, match="a patch overlap belongs to an external repair"):
        repair(patch_overlap_m=5e-3)


@pytest.mark.parametrize("name", ["four steps", "four steps and a cover ply", "eight steps through, two cover plies"])
def test_a_flush_strip_is_the_round_repairs_slice_cut_straight_across_a_panel_of_any_width(name):
    """ADR-0131 amendment 4. The slice through a strip's middle is the round repair's, rectangle for rectangle; in the panel
    each is a band across the whole width with its middle cut straight across. The laminate's volume is worked here ply by
    ply from the cuts alone: the panel's ply less the band each step cuts out of it."""
    width = 26e-3  # far narrower than the repair is long
    round_, strip = repair(**FAMILY[name]), repair(**FAMILY[name], patch_shape="strip", panel_width_m=width)
    assert regions(strip) == tuple(dataclasses.replace(region, round=False, cut_across=True) for region in regions(round_))
    check_regions(strip)
    laminate = math.fsum((strip.panel_length_m - (2 * strip.cut_radius_m(step) if (step := strip.parent_ply_step(ply)) else 0.0))
                         * width * strip.ply_thickness_m for ply in range(1, strip.plies + 1))
    assert volumes(strip)["parent"] == pytest.approx(laminate, rel=1e-12)
    patch = math.fsum(2 * (strip.cut_radius_m(step) - strip.adhesive.thickness_m) * width * strip.group_thickness_m
                      for step in range(1, strip.steps + 1))
    assert volumes(strip)["patch"] == pytest.approx(patch, rel=1e-12)
    assert volumes(strip)["cover"] == pytest.approx(2 * strip.cover_radius_m * width * strip.cover_thickness_m, rel=1e-12)


def test_a_flush_strip_needs_a_panel_longer_than_itself_and_a_round_repair_one_wider_too():
    reach = 2 * repair().cover_radius_m
    with pytest.raises(RepairError, match="long along the load, so the panel must be longer than that"):
        repair(patch_shape="strip", panel_length_m=reach)
    with pytest.raises(RepairError, match="so the panel must be longer and wider than that"):
        repair(panel_width_m=reach)
    assert repair(patch_shape="strip", panel_width_m=reach / 10).panel_width_m == reach / 10


@pytest.mark.parametrize("name", EXTERNAL_FAMILY)
def test_an_external_patchs_rectangles_do_not_overlap_and_agree_with_the_level_by_level_rule(name):
    made = external(**EXTERNAL_FAMILY[name])
    parts = regions(made)
    check_regions(made)
    for a, b in itertools.combinations(parts, 2):
        assert min(a.r1, b.r1) - max(a.r0, b.r0) <= 1e-15 or min(a.z1, b.z1) - max(a.z0, b.z0) <= 1e-15, (a.name, b.name)
    assert [part.kind for part in parts] == ["parent"] * made.plies + ["adhesive"] + ["patch"] * made.patch_plies
    hole, h, eta = made.damage_diameter_m / 2, made.thickness_m, made.adhesive.thickness_m
    assert all(part.r0 == hole and part.r1 == made.panel_length_m / 2 and not part.round for part in parts[:made.plies])
    glue = parts[made.plies]
    assert (glue.r0, glue.r1, glue.z0, glue.z1) == pytest.approx((hole, made.patch_radius_m, h, h + eta))
    assert all(part.round == (made.patch_shape == "round") for part in parts[made.plies:])
    # the hole is empty under the patch, the patch lies over it, and beyond each step's edge there is nothing at its level
    assert region_at(made, hole / 2, h / 2) is None and region_at(made, hole / 2, h + eta / 2) is None
    assert region_at(made, hole / 2, h + eta + made.patch_thickness_m * 0.99) == "patch"
    assert region_at(made, made.cut_radius_m(made.steps) + 1e-6, h + eta + made.patch_thickness_m * 0.99) is None
    assert region_at(made, made.patch_radius_m - 1e-6, h + eta + 1e-7) == "patch" and region_at(made, made.patch_radius_m + 1e-6, h + eta / 2) is None
    assert region_at(made, made.patch_radius_m + 1e-6, h / 2) == "parent"
    top = max(part.z1 for part in parts)
    assert top == pytest.approx(h + eta + made.patch_thickness_m) and region_at(made, 0.0, top + 1e-9) is None


@pytest.mark.parametrize("name", EXTERNAL_FAMILY)
def test_an_external_patchs_areas_and_volumes_are_the_sums_written_out_from_the_description(name):
    made = external(**EXTERNAL_FAMILY[name])
    hole, h, eta, g, n = made.damage_diameter_m / 2, made.thickness_m, made.adhesive.thickness_m, made.group_thickness_m, made.steps
    radius = [hole + made.patch_overlap_m + (n - j) * made.step_length_m for j in range(1, n + 1)]
    area, volume = areas(made), volumes(made)
    assert area["parent"] == pytest.approx((made.panel_length_m / 2 - hole) * h)
    assert area["adhesive"] == pytest.approx((radius[0] - hole) * eta)
    assert area["patch"] == pytest.approx(sum(r * g for r in radius)) and area["cover"] == 0
    panel, width, disc = made.panel_length_m * made.panel_width_m, made.panel_width_m, math.pi * hole**2
    assert volume["parent"] == pytest.approx((panel - disc) * h) and volume["cover"] == 0
    if made.patch_shape == "strip":
        assert volume["adhesive"] == pytest.approx((2 * radius[0] * width - disc) * eta)
        assert volume["patch"] == pytest.approx(sum(2 * r * width * g for r in radius))
    else:
        assert volume["adhesive"] == pytest.approx(math.pi * (radius[0] ** 2 - hole**2) * eta)
        assert volume["patch"] == pytest.approx(sum(math.pi * r**2 * g for r in radius))
    assert bond_lengths(made) == {"top_face": pytest.approx(made.patch_overlap_m + (n - 1) * made.step_length_m)}


def test_an_external_patchs_lap_runs_from_its_edge_to_the_hole_and_ends_there():
    made = external()
    steps, names, continues = lap_steps(made)
    assert names == ["Ledge of step 1", "Ledge of step 2", "The whole patch"] and not continues
    assert [step.length_m for step in steps] == pytest.approx([12e-3, 12e-3, 20e-3])
    assert [step.outer_thickness_m for step in steps] == pytest.approx([0.44e-3, 0.88e-3, 1.32e-3])
    assert all(step.inner_thickness_m == pytest.approx(made.thickness_m) for step in steps)
    whole = stretching_matrix(PLY, QUASI)
    for groups, step in enumerate(steps, 1):  # each step's two stiffnesses are the shares of its own bonded section
        outer, inner = shared_stiffnesses(stretching_matrix(FABRIC, made.patch_angles[:2 * groups]), whole)
        assert step.outer_modulus_pa * step.outer_thickness_m == pytest.approx(outer)
        assert step.inner_modulus_pa * step.inner_thickness_m == pytest.approx(inner)
    solved = repair_lap(made, 2e5)
    direct = step_lap(steps, made.adhesive, 2e5)
    assert solved.forces == pytest.approx(direct.forces) and solved.forces[0] == 0 and solved.forces[-1] == pytest.approx(2e5)
    assert not solved.inner_continues


def test_two_stacks_of_one_poissons_ratio_share_by_their_own_e_t():
    # A fabric patch on a sheet of the same Poisson's ratio, both at 0: the bonded section's contraction is each one's own,
    # so the shares are the plain E t of each, the stiffnesses a lap worked by hand with moduli and thicknesses uses.
    sheet = RepairMaterial("Sheet", Lamina(E1=29e9, E2=29e9, G12=5e9, nu12=0.15), 1.6e-3)
    made = external(parent_material=sheet, parent_angles=(0,), patch_angles=(0,) * 6, adhesive=Adhesive(900e6, 0.1e-3, 30e6))
    for groups, step in enumerate(lap_steps(made)[0], 1):
        assert step.outer_modulus_pa == pytest.approx(24e9) and step.inner_modulus_pa == pytest.approx(29e9)
        assert step.outer_thickness_m == pytest.approx(groups * 0.44e-3)


def test_an_external_repair_reads_from_a_file_and_reports_in_its_units():
    case = load(STRIP_CASE)
    case.pop("expected")
    made, load_ = repair_from_dict(case)
    assert made.external and made.patch_shape == "strip" and made.patch_material.name == "Constructed patch ply"
    assert made.patch_overlap_m == pytest.approx(25e-3) and made.patch_material.ply_thickness_m == pytest.approx(0.2e-3)
    report = repair_report(made, "mm-MPa", load_)
    assert report["kind"] == "external" and report["patch_shape"] == "strip"
    assert report["sizes"]["patch_thickness"] == pytest.approx(1.2) and report["sizes"]["plies_removed"] == 0
    assert report["bond_lengths"] == {"top_face": pytest.approx(45.0)}
    assert [step["name"] for step in report["lap"]["steps"]] == ["Ledge of step 1", "Ledge of step 2", "The whole patch"]
    assert not report["lap"]["ends_at_the_middle"]
    own = dict(case, patch={"layup": [0, 90, 0, 0, 90, 0], "overlap": 25.0, "shape": "round"}, panel={"length": 240.0, "width": 200.0})
    assert repair_from_dict(own)[0].patch_material.name == "Constructed ply"  # no material said: the laminate's
    assert repair_report(repair(), "mm-MPa")["kind"] == "flush"


@pytest.mark.parametrize("change, words", [
    (lambda case: case.update(kind="scarf"), "kind must be one of flush, external"),
    (lambda case: case.pop("patch"), r"An external repair needs \[patch\]"),
    (lambda case: case["patch"].pop("overlap"), r"\[patch\] is missing: overlap"),
    (lambda case: case["patch"].pop("shape"), r"\[patch\] is missing: shape"),
    (lambda case: case["patch"].update(shape="square"), r"\[patch\]: shape must be one of round, strip"),
    (lambda case: case["patch"].pop("E2"), r"\[patch\] is missing: E2"),
    (lambda case: case["patch"].update(taper=2.0), r"\[patch\] has values a repair does not read: taper"),
    (lambda case: case.update(cover={"layup": [0], "overlap": 5.0}), r"An external patch has no \[cover\]"),
    (lambda case: case["patch"].update(layup=[0, 90]), "make a patch of 6 plies, and 2 are listed"),
    (lambda case: case["patch"].update(overlap="long"), "must be a number"),
])
def test_a_file_that_does_not_state_an_external_repair_is_refused_in_words(change, words):
    case = load(STRIP_CASE)
    case.pop("expected")
    change(case)
    with pytest.raises(RepairError, match=words):
        repair_from_dict(case)


def test_a_refusal_states_its_lengths_in_the_files_unit():
    """ADR-0131 amendment 2: the repair's checks work in SI; an engineer who wrote millimetres or inches reads the refusal in them."""
    def refusal(path: Path, change) -> str:
        case = load(path)
        case.pop("expected", None)
        change(case)
        with pytest.raises(RepairError) as refused:
            repair_from_dict(case)
        return str(refused.value)

    def in_inches(case: dict) -> None:
        case["units"] = "psi"
        for table, key in (("damage", "diameter"), ("steps", "length"), ("cover", "overlap"), ("panel", "length"), ("panel", "width"), ("adhesive", "thickness")):
            case[table][key] /= 25.4
        case["panel"]["length"] = 2.0

    assert refusal(EXAMPLE, lambda case: case["panel"].update(length=60.0)) == (
        "The repair is 125 mm across, so the panel must be longer and wider than that (it is 60 mm by 200 mm)")
    assert refusal(EXAMPLE, lambda case: case["adhesive"].update(thickness=0.5)) == (
        "The bondline (0.5 mm) must be thinner than the plies of one step (0.1829 mm)")
    assert refusal(EXAMPLE, in_inches) == "The repair is 4.921 in across, so the panel must be longer and wider than that (it is 2 in by 7.874 in)"
    assert refusal(EXTERNAL_EXAMPLE, lambda case: case["panel"].update(width=80.0)) == (
        "The patch is 105 mm across, so the panel must be longer and wider than that (it is 300 mm by 80 mm)")
    assert refusal(EXTERNAL_EXAMPLE, lambda case: (case["patch"].update(shape="strip"), case["panel"].update(length=90.0))) == (
        "A strip patch 105 mm long over a hole of 25 mm needs a panel longer than the patch and wider than the hole (it is 90 mm by 200 mm)")


def test_a_flush_file_takes_no_patch_overlap_or_shape():
    case = load(WITH_COVER)
    case.pop("expected")
    case["patch"] = {"layup": [0, 90, 0], "overlap": 5.0}
    with pytest.raises(RepairError, match=r"\[patch\]"):
        repair_from_dict(case)


# ---- what a page draws of a repair, and what a solve of its slice still needs (ADR-0135)

EXTERNAL_EXAMPLE = ENGINE / "examples" / "example-external-patch-repair.toml"


@pytest.mark.parametrize("path", [EXAMPLE, EXTERNAL_EXAMPLE], ids=lambda path: path.stem)
def test_the_curve_a_page_draws_is_the_laps_own_and_ends_on_the_values_the_report_gives(path):
    from anisotropy_engine.repair import repair_views

    data = tomllib.loads(path.read_text(encoding="utf-8"))
    stated, load = repair_from_dict(data)
    report, views = repair_report(stated, data["units"], load), repair_views(stated, data["units"], load, points_per_step=5)
    length = UNIT_SYSTEMS[data["units"]]["length"][0]
    outer = (stated.patch_radius_m if stated.external else stated.cover_radius_m) / length
    assert views["half_length"] == pytest.approx(stated.panel_length_m / 2 / length) and views["outer"] == pytest.approx(outer)
    names = [step["name"] for step in report["lap"]["steps"]]
    assert [b["name"] for b in views["boundaries"]] == ["Edge of the repair", *names]
    reach = np.cumsum([step["length"] for step in report["lap"]["steps"]])
    assert [b["r"] for b in views["boundaries"]] == pytest.approx([outer, *(outer - reach)], abs=1e-9)
    # the lap ends at the hole's edge under a patch bonded on top, and at the repair's middle in a cut that leaves plies under the patch
    assert views["boundaries"][-1]["r"] == pytest.approx(stated.damage_diameter_m / 2 / length if stated.external else 0.0, abs=1e-9)
    lap, answer = views["lap"], report["lap"]["answer"]
    assert len(lap["r"]) == len(lap["shear"]) == len(lap["patch_force"]) == 5 * len(names)
    assert lap["r"][0] == pytest.approx(outer) and all(a >= b - 1e-12 for a, b in zip(lap["r"], lap["r"][1:])), "from the repair's edge inward"
    for k, (start, end) in enumerate(answer["shear_at_ends"]):  # each step's first and last point are the report's two ends
        assert lap["shear"][5 * k] == pytest.approx(start) and lap["shear"][5 * k + 4] == pytest.approx(end)
        assert lap["patch_force"][5 * k] == pytest.approx(answer["boundary_forces"][k], abs=1e-9)
        assert lap["patch_force"][5 * k + 4] == pytest.approx(answer["boundary_forces"][k + 1])
    assert max(abs(value) for value in lap["shear"]) == pytest.approx(abs(answer["peak_shear"]["value"]))


def test_a_repair_with_no_load_is_drawn_without_a_curve_and_an_unknown_unit_system_is_refused():
    from anisotropy_engine.repair import repair_views

    views = repair_views(repair(), "mm-MPa")
    assert "lap" not in views and views["outer"] == pytest.approx(25 / 2 + 3 * 12) and views["half_length"] == pytest.approx(200.0)
    with pytest.raises(RepairError, match="units must be one of"):
        repair_views(repair(), "furlongs")


def test_what_a_solve_still_needs_names_each_missing_value_and_where_it_is_stated():
    from anisotropy_engine.repair import solve_needs, tape_through_thickness

    assert [need["path"] for need in solve_needs(repair())] == ["parent.nu23", "adhesive.poisson", "applied.load"]
    assert [need["path"] for need in solve_needs(repair(), 0.0)][-1] == "applied.load"
    assert solve_needs(repair(), 1e5)[0]["words"].startswith("the laminate ply's constants through the thickness: nu23")
    through = RepairMaterial(PLY.name, PLY.lamina, PLY.ply_thickness_m, tape_through_thickness(PLY.lamina, 0.4))
    film = Adhesive(shear_modulus_pa=900e6, thickness_m=0.1e-3, shear_strength_pa=30e6, poisson_ratio=0.35)
    assert solve_needs(repair(parent_material=through, adhesive=film), 1e5) == []
    # a patch of its own material is asked for its own constants; a patch of the laminate's is not asked twice
    other = RepairMaterial("Other ply", PLY.lamina, PLY.ply_thickness_m)
    needs = solve_needs(repair(parent_material=through, adhesive=film, patch_material=other, patch_angles=(90, -45, 0, 45)), 1e5)
    assert [need["path"] for need in needs] == ["patch.nu23"] and needs[0]["words"].startswith("the patch ply's")
    for path in (EXAMPLE, EXTERNAL_EXAMPLE):  # the two examples a page opens with can be solved as they stand
        assert solve_needs(*repair_from_dict(tomllib.loads(path.read_text(encoding="utf-8")))) == []


def test_a_file_lists_its_ledges_and_gives_the_cover_plies_a_material_of_their_own():
    from anisotropy_engine.repair import solve_needs

    data = tomllib.loads(EXAMPLE.read_text(encoding="utf-8"))
    data["steps"]["length"] = [15.0, 11.0, 13.0]
    data["cover"].update(name="Typed sheet", E1=70000.0, E2=70000.0, G12=27000.0, nu12=0.3, ply_thickness=0.1)
    made, _ = repair_from_dict(data)
    assert made.ledge_lengths_m == pytest.approx((15e-3, 11e-3, 13e-3)) and made.step_length_m == pytest.approx(11e-3)
    assert made.cover_material.name == "Typed sheet" and made.cover_ply_thickness_m == pytest.approx(0.1e-3)
    assert [need["path"] for need in solve_needs(made, 1e5)] == ["cover.nu23"]  # the example's own two materials state theirs
    thin = tomllib.loads(EXAMPLE.read_text(encoding="utf-8"))
    thin["cover"]["ply_thickness"] = 0.1  # a thickness alone is not a material
    with pytest.raises(RepairError, match=r"\[cover\]"):
        repair_from_dict(thin)
    for wrong, words in (([], "give one length, or a list of one length for each ledge"), ([15.0, "11"], "A step length must be a number"),
                         ([15.0, 11.0], "4 steps have 3 ledges between them")):
        bad = tomllib.loads(EXAMPLE.read_text(encoding="utf-8"))
        bad["steps"]["length"] = wrong
        with pytest.raises(RepairError, match=re.escape(words)):
            repair_from_dict(bad)


# A woven ply of round numbers (ADR-0197), typed in full in the example's units: its weft's strengths are F2t and F2c.
WOVEN = {"name": "A woven ply", "weave": "woven", "E1": 60000.0, "E2": 60000.0, "G12": 4000.0, "nu12": 0.05, "ply_thickness": 0.2,
         "F1t": 600.0, "F1c": 500.0, "F2t": 600.0, "F2c": 500.0, "F6": 90.0,
         "E3": 9000.0, "G13": 3500.0, "G23": 3500.0, "nu13": 0.3, "nu23": 0.3,
         "fibre_tension_energy": 60.0, "fibre_compression_energy": 50.0, "weft_tension_energy": 60.0, "weft_compression_energy": 50.0,
         "matrix_shear_energy": 1.5}


def woven_example(**parent) -> dict:
    data = load(EXAMPLE)
    data["parent"] = {**WOVEN, "layup": data["parent"]["layup"], **parent}
    return data


def test_a_woven_ply_is_typed_with_its_weft_and_its_five_energies_and_a_library_fabric_is_woven_by_its_record():
    """A woven ply (ADR-0197) states all five constants through the thickness and its warp's, weft's and shear crack's
    energies; it has no matrix crack pulled open. A library fabric is woven because its record says so, a tape is not."""
    from anisotropy_engine.repair.repair_file import ply_needs, solve_needs

    repair, _ = repair_from_dict(woven_example())
    material = repair.parent_material
    assert material.woven and material.weave == "woven" and material.through.E3 == pytest.approx(9000e6)
    energies = material.energies
    assert (energies.weft_tension, energies.weft_compression, energies.matrix_tension) == (pytest.approx(60e3), pytest.approx(50e3), None)
    assert repair.patch_material.woven  # the patch is the laminate's own ply unless said
    assert not [need for need in ply_needs(repair) if need["path"].startswith("parent.")]
    library = repair_from_dict({**load(EXAMPLE), "parent": {"library": "as4-8552s-pw", "layup": [0, 90, 45, -45, -45, 45, 90, 0]}})[0]
    assert library.parent_material.woven and not repair_from_dict(load(EXAMPLE))[0].parent_material.woven
    bare = {key: value for key, value in WOVEN.items() if key not in ("E3", "G13", "G23", "nu13", "nu23") and not key.endswith("_energy")}
    needs = {need["path"]: need["words"] for need in ply_needs(repair_from_dict(woven_example() | {"parent": {**bare, "layup": [0, 90, 45, -45, -45, 45, 90, 0]}})[0])}
    assert "all of E3, G13, G23, nu13, nu23 for a woven ply" in needs["parent.E3"]
    assert "weft_tension_energy" in needs["parent.fibre_tension_energy"] and "matrix_tension_energy" not in needs["parent.fibre_tension_energy"]
    assert solve_needs(repair_from_dict(woven_example() | {"parent": {**bare, "layup": [0, 90, 45, -45, -45, 45, 90, 0]}})[0])[0]["path"] == "parent.E3"


@pytest.mark.parametrize(("change", "refusal"), [
    ({"weave": "knitted"}, r"weave is one of tape, woven"),
    ({"E3": None}, r"a woven ply's constants through the thickness do not follow from its plane's"),
    ({"matrix_tension_energy": 0.3}, r"matrix_tension_energy is a unidirectional ply's"),
    ({"weft_tension_energy": None}, r"give all of the ply's fracture energies fibre_tension_energy, .*weft_tension_energy"),
])
def test_a_woven_ply_stated_as_a_tape_would_be_is_refused(change, refusal):
    parent = {key: value for key, value in {**WOVEN, **change}.items() if value is not None}
    if change.get("E3", 1) is None:
        parent = {key: value for key, value in parent.items() if key not in ("G13", "G23", "nu13")}  # nu23 alone, as a tape's
    with pytest.raises(RepairError, match=refusal):
        repair_from_dict(woven_example() | {"parent": {**parent, "layup": [0, 90, 45, -45, -45, 45, 90, 0]}})


def test_a_tape_with_a_weft_and_a_library_record_said_otherwise_are_refused():
    tape = load(EXAMPLE)
    with pytest.raises(RepairError, match=r"weft_tension_energy is a woven ply's"):
        repair_from_dict({**tape, "parent": {**tape["parent"], "weft_tension_energy": 60.0}})
    with pytest.raises(RepairError, match=r"its weave is 'tape', not 'woven'"):
        repair_from_dict({**tape, "parent": {**tape["parent"], "weave": "woven"}})
    with pytest.raises(RepairError, match=r"is Woven .*so its weave is 'woven', not 'tape'"):
        repair_from_dict({**tape, "parent": {"library": "as4-8552s-pw", "layup": [0, 90, 45, -45, -45, 45, 90, 0], "weave": "tape"}})


# ------------------------------------------------------------------------------------------------- a pocket filled with resin

RESIN = PocketResin(3.5e9, 0.35, "Test resin")


def test_a_pocket_filled_with_resin_is_cast_against_the_deepest_cut_and_the_patch_fills_the_steps_above_it():
    """ADR-0199: the deepest step's cut is cast full of resin up to the ledge above it, with no adhesive on its floor or up
    its cut face; the ledge's adhesive runs on over the resin from the middle, and the patch has one group fewer, in the
    angles of the plies removed above the pocket."""
    made, plain = repair(pocket=RESIN), repair()
    t, g, eta, h = PLY.ply_thickness_m, made.group_thickness_m, FILM.thickness_m, made.thickness_m
    assert made.plies_removed == plain.plies_removed == 4 and made.patch_groups == 3 and made.patch_plies == 3
    assert made.patch_angles == (-45.0, 0.0, 45.0)  # the 90 degree ply the deepest step removed is the resin's
    assert made.patch_group(4) == () and [made.patch_group(step) for step in (3, 2, 1)] == [(-45.0,), (0.0,), (45.0,)]
    assert made.patch_over(4) == made.patch_over(3) == (-45.0, 0.0, 45.0) and made.patch_over(1) == (45.0,)
    assert made.patch_thickness_m == pytest.approx(3 * t) and made.depth_m == plain.depth_m
    check_regions(made)
    floor, (r4, r3) = h - made.depth_m, (made.cut_radius_m(4), made.cut_radius_m(3))
    by_name = {part.name: part for part in regions(made)}
    assert "Adhesive on the floor" not in by_name and "Adhesive on the cut face of step 4" not in by_name
    resin, over, ledge = by_name["Resin in the pocket"], by_name["Adhesive over the resin"], by_name["Adhesive on the ledge of step 3"]
    face = by_name["Resin against the cut face of step 4"]  # one bondline wide, so the slice may leave the butt joint open
    assert (resin.kind, resin.r0, resin.r1, resin.z0, resin.z1) == ("resin", 0.0, pytest.approx(r4 - eta), floor, pytest.approx(floor + g))
    assert (face.kind, face.r0, face.r1, face.z0, face.z1) == ("resin", pytest.approx(r4 - eta), r4, floor, pytest.approx(floor + g))
    assert (over.r0, over.r1, over.z0, over.z1) == (0.0, r4, pytest.approx(floor + g), pytest.approx(floor + g + eta))
    assert (ledge.r0, ledge.r1, ledge.z0) == (r4, r3, pytest.approx(floor + g))
    assert region_at(made, 5e-3, floor + g / 2) == "resin" and region_at(made, r4 - eta / 2, floor + g / 2) == "resin"  # up to the cut
    assert region_at(made, 5e-3, floor + g + eta / 2) == "adhesive" and region_at(made, 5e-3, floor + g + 1.5 * eta) == "patch"
    assert region_at(made, 5e-3, floor - t / 2) == "parent"
    # the same envelope, filled: the resin takes the place of the deepest group and of the adhesive around it
    got, before = areas(made), areas(plain)
    assert set(got) == set(before) | {"resin"} and "resin" not in before
    assert got["resin"] == pytest.approx(r4 * g, rel=1e-12) and got["parent"] == pytest.approx(before["parent"], rel=1e-12)
    assert got["patch"] == pytest.approx(sum((made.cut_radius_m(step) - eta) * g for step in (1, 2, 3)), rel=1e-12)
    assert sum(got.values()) == pytest.approx(sum(before.values()), rel=1e-12)
    assert volumes(made)["resin"] == pytest.approx(math.pi * r4**2 * g, rel=1e-12)
    assert sum(volumes(made).values()) == pytest.approx(sum(volumes(plain).values()), rel=1e-12)
    bond = bond_lengths(made)
    assert bond["floor"] == 0.0 and bond["resin"] == pytest.approx(r4) and "resin" not in bond_lengths(plain)
    assert bond["cut_faces"] == pytest.approx(3 * (g - eta)) and bond["ledges"] == pytest.approx(bond_lengths(plain)["ledges"])


@pytest.mark.parametrize("changes, words", [
    (dict(steps=1), r"needs at least two steps"),
    (dict(steps=8), r"a cut through every ply leaves none"),
    (dict(patch_angles=(90, -45, 0, 45)), r"The patch needs 3 plies, one for each ply removed above the pocket's resin, and 4 are listed"),
    (dict(pocket="epoxy"), r"must be stated as a resin"),
])
def test_a_pocket_needs_a_step_above_it_and_plies_under_it(changes, words):
    with pytest.raises(RepairError, match=words):
        repair(**{"pocket": RESIN, **changes})


@pytest.mark.parametrize("values, words", [
    ((-3e9, 0.35), r"Young's modulus"),
    ((3e9, 0.5), r"Poisson's ratio must be above -1 and below 0\.5"),
    ((3e9, True), r"Poisson's ratio"),
    ((3e9, 0.35, " "), r"needs a name"),
])
def test_a_pocket_resin_is_stated_by_its_modulus_and_poissons_ratio(values, words):
    with pytest.raises(RepairError, match=words):
        PocketResin(*values)
    assert RESIN.shear_modulus_pa == pytest.approx(3.5e9 / 2.7)
    stiffness = resin_stiffness(RESIN)
    compliance = np.linalg.inv(stiffness)
    assert 1 / compliance[0, 0] == pytest.approx(3.5e9, rel=1e-12) and -compliance[0, 1] / compliance[0, 0] == pytest.approx(0.35, rel=1e-12)
    assert stiffness[3, 3] == stiffness[5, 5] == pytest.approx(RESIN.shear_modulus_pa, rel=1e-12)


def test_over_the_resin_the_lap_shears_the_resin_in_series_with_the_adhesive():
    """The lap's last stretch runs over the pocket: the patch over the plies left under it, with the resin's thickness over its
    shear modulus added to the adhesive's. A layer in series is a thicker bondline of the same adhesive, to the last digit."""
    made = repair(pocket=RESIN)
    steps, names, continues = lap_steps(made)
    assert names == ["Ledge of step 1", "Ledge of step 2", "Ledge of step 3", "Over the resin"] and continues
    last, layer = steps[-1], made.group_thickness_m / RESIN.shear_modulus_pa
    assert last.layer_m_per_pa == pytest.approx(layer, rel=1e-12) and all(step.layer_m_per_pa == 0 for step in steps[:-1])
    assert last.length_m == pytest.approx(made.cut_radius_m(4)) and last.outer_thickness_m == pytest.approx(3 * PLY.ply_thickness_m)
    assert last.inner_thickness_m == pytest.approx(4 * PLY.ply_thickness_m)  # the plies left under the pocket
    thicker = Adhesive(shear_modulus_pa=FILM.shear_modulus_pa, thickness_m=FILM.thickness_m + layer * FILM.shear_modulus_pa)
    bare = dataclasses.replace(last, layer_m_per_pa=0.0)
    with_layer, as_bondline = step_lap([last], FILM, 150e3, inner_continues=True), step_lap([bare], thicker, 150e3, inner_continues=True)
    assert with_layer.forces[-1] == pytest.approx(as_bondline.forces[-1], rel=1e-12)
    assert with_layer.shear_at_ends[0, 0] == pytest.approx(as_bondline.shear_at_ends[0, 0], rel=1e-12)
    with pytest.raises(ValueError, match="layer in series"):
        Step(1e-3, 1e-3, 50e9, 1e-3, 50e9, -1.0)


def test_a_file_fills_the_deepest_step_with_a_stated_resin_or_with_patch_plies():
    case = load(EXAMPLE)
    resin = {"fill": "resin", "E": 3500.0, "nu": 0.35, "name": "A resin"}
    made, load_ = repair_from_dict({**case, "pocket": resin})
    assert made.pocket == PocketResin(3.5e9, 0.35, "A resin") and made.patch_angles == (-45.0, 0.0, 45.0)
    report = repair_report(made, "mm-MPa", load_)
    assert report["pocket"] == {"fill": "resin", "name": "A resin", "E": pytest.approx(3500.0), "nu": 0.35}
    assert report["areas"]["resin"] > 0 and report["bond_lengths"]["resin"] == pytest.approx(12.5)
    assert report["sizes"]["patch_thickness"] == pytest.approx(3 * report["sizes"]["thickness"] / 8)
    assert [step["name"] for step in report["lap"]["steps"]][-1] == "Over the resin"
    unnamed, _ = repair_from_dict({**case, "pocket": {"fill": "resin", "E": 3500.0, "nu": 0.35}})
    assert unnamed.pocket.name == "Resin"
    plain = repair_report(*repair_from_dict(case)[:1], "mm-MPa")
    assert repair_report(*repair_from_dict({**case, "pocket": {"fill": "patch"}})[:1], "mm-MPa") == plain and plain["pocket"] is None
    for table, words in (({}, r"say what fills the deepest step"), ({"fill": "glue"}, r"fill must be one of patch, resin"),
                         ({"fill": "patch", "E": 3500.0}, r"\[pocket\] has values a repair does not read: E"),
                         ({"fill": "resin", "E": 3500.0}, r"\[pocket\] is missing: nu"),
                         ({"fill": "resin", "E": 3500.0, "nu": 0.6}, r"\[pocket\]: The pocket resin's Poisson's ratio")):
        with pytest.raises(RepairError, match=words):
            repair_from_dict({**case, "pocket": table})
    with pytest.raises(RepairError, match=r"no stepped cut to fill"):
        repair_from_dict({**load(EXTERNAL_EXAMPLE), "pocket": resin})



# ------------------------------------------------------------------------------------------------- the patch's plies parting

PARTING = Delamination("plies", 1e15, 1e15, 60e6, 90e6, 300.0, 1000.0)


def test_where_the_patchs_plies_may_part_is_every_length_where_one_lies_on_another_or_only_where_groups_meet():
    """ADR-0200: with `between = "plies"` every length where a ply of the patch or a cover ply lies on another, from the
    middle out to the shorter one's edge; with "groups" only where one step's plies lie on another's or the cover plies on
    the patch. Without a delamination stated there is none."""
    assert interfaces(repair(steps=2, plies_per_step=2, cover_angles=(45, -45), cover_overlap_m=10e-3)) == ()
    made = repair(steps=2, plies_per_step=2, cover_angles=(45, -45), cover_overlap_m=10e-3, delamination=PARTING)
    t, eta, h = PLY.ply_thickness_m, FILM.thickness_m, made.thickness_m
    found = interfaces(made)
    names = [one.name for one in found]
    assert names == ["Between patch plies 1 and 2", "Between patch plies 2 and 3", "Between patch plies 3 and 4", "Between patch ply 4 and cover ply 1",
                     "Between cover plies 1 and 2"]
    r2, r1 = made.cut_radius_m(2) - eta, made.cut_radius_m(1) - eta  # each group's edge, inside the adhesive up its cut face
    assert [(one.r0, one.r1) for one in found] == [(0.0, pytest.approx(r2)), (0.0, pytest.approx(r2)), (0.0, pytest.approx(r1)),
                                                   (0.0, pytest.approx(r1)), (0.0, pytest.approx(made.cover_radius_m))]
    assert [one.z for one in found] == pytest.approx([h - 4 * t + eta + t * k for k in (1, 2, 3, 4)] + [h + eta + t])
    for one in found:  # each lies on the top of the ply under it and under the bottom of the ply over it
        assert one.lower.z1 == pytest.approx(one.z) and one.upper.z0 == pytest.approx(one.z) and one.length == one.r1 - one.r0 > 0
    groups = interfaces(dataclasses.replace(made, delamination=dataclasses.replace(PARTING, between="groups")))
    assert [one.name for one in groups] == ["Between patch plies 2 and 3", "Between patch ply 4 and cover ply 1"]
    with_pocket = interfaces(repair(pocket=RESIN, delamination=PARTING))  # the resin is not a ply: the patch's three plies part
    assert [one.name for one in with_pocket] == ["Between patch plies 1 and 2", "Between patch plies 2 and 3"]


def test_on_an_external_patch_the_plies_part_up_its_stack_out_to_each_shorter_ply():
    case = load(EXTERNAL_EXAMPLE)
    made, _ = repair_from_dict({**case, "delamination": {"between": "plies", "peel_stiffness": 1e6, "shear_stiffness": 1e6, "peel_strength": 60.0,
                                                         "shear_strength": 90.0, "peel_energy": 0.3, "shear_energy": 1.0}})
    found = interfaces(made)
    assert len(found) == made.patch_plies - 1
    for one in found:
        assert one.lower.kind == one.upper.kind == "patch" and one.upper.ply == one.lower.ply + 1
        assert one.r0 == 0.0 and one.r1 == pytest.approx(min(one.lower.r1, one.upper.r1))


@pytest.mark.parametrize("changes, words", [
    (dict(steps=1), r"one ply and no cover ply, so no two of its plies could part"),
    (dict(steps=1, plies_per_step=2, delamination=dataclasses.replace(PARTING, between="groups")), r"one group of plies with no cover plies.*between = \"plies\""),
    (dict(delamination="weak"), r"stated with the law between them"),
])
def test_plies_that_may_part_need_two_plies_to_part(changes, words):
    with pytest.raises(RepairError, match=words):
        repair(**{"delamination": PARTING, **changes})
    assert repair(steps=1, cover_angles=(0,), cover_overlap_m=10e-3, delamination=PARTING).delamination == PARTING  # a ply and a cover ply


@pytest.mark.parametrize("values, words", [
    (("layers", 1e15, 1e15, 60e6, 90e6, 300.0, 1000.0), r"part between one of plies, groups"),
    (("plies", 0.0, 1e15, 60e6, 90e6, 300.0, 1000.0), r"stiffness in peel between them must be a positive"),
    (("plies", 1e15, 1e15, 60e6, True, 300.0, 1000.0), r"strength in shear between them must be a positive"),
    (("plies", 1e12, 1e15, 60e6, 90e6, 1.0, 1000.0), r"fracture energy in peel between them is under the energy they hold.*above 1800 J/m\^2"),
])
def test_the_law_between_the_plies_is_the_bonds_six_numbers_with_energy_above_what_it_holds_at_its_strength(values, words):
    with pytest.raises(RepairError, match=words):
        Delamination(*values)
    assert PARTING.least_energy_j_m2("shear") == pytest.approx(90e6**2 / 2e15)


def test_a_file_states_where_the_plies_may_part_and_the_law_between_them_in_its_own_units():
    case = load(EXAMPLE)
    table = {"between": "plies", "peel_stiffness": 1e6, "shear_stiffness": 5e5, "peel_strength": 60.0, "shear_strength": 90.0,
             "peel_energy": 0.3, "shear_energy": 1.0}
    made, load_ = repair_from_dict({**case, "delamination": table})
    assert made.delamination == Delamination("plies", 1e15, 5e14, 60e6, 90e6, 300.0, 1000.0)
    report = repair_report(made, "mm-MPa", load_)["delamination"]
    assert report["units"] == {"stiffness": "MPa/mm", "strength": "MPa", "energy": "N/mm", "length": "mm"}
    assert all(report[key] == (table[key] if key == "between" else pytest.approx(table[key])) for key in table)
    assert [one["name"] for one in report["interfaces"]][-1] == "Between patch ply 4 and cover ply 1"
    assert report["interfaces"][0]["r1"] == pytest.approx(12.5 - 0.1) and report["interfaces"][-1]["z"] == pytest.approx(8 * 0.18288 + 0.1)
    plain = repair_report(*repair_from_dict(case)[:1], "mm-MPa")
    assert plain["delamination"] is None
    for change, words in (({"between": "layers"}, r"between must be one of plies, groups"), ({"peel_energy": 0.001}, r"\[delamination\]: peel_energy is under.*above 0\.0018 N/mm"),
                          ({"shear_strength": -1.0}, r"shear_strength must be a positive number")):
        with pytest.raises(RepairError, match=words):
            repair_from_dict({**case, "delamination": {**table, **change}})
    with pytest.raises(RepairError, match=r"\[delamination\] is missing: shear_energy"):
        repair_from_dict({**case, "delamination": {key: value for key, value in table.items() if key != "shear_energy"}})


@pytest.mark.parametrize("between", ["plies", "groups"])
def test_left_out_the_stiffness_between_the_plies_is_set_from_the_plies_beside_the_line(between):
    """ADR-0200 amendment 1: with both stiffnesses left out, the repair sets them as Turon et al. set a cohesive line's
    stiffness, 50 E3 / t in peel and 50 G13 / t in shear, E3 and G13 of the patch's and cover plies' material and t the
    thinnest of what lies beside a line: a ply, or a group (a step's plies, the cover plies). The report says it set them."""
    case = load(EXAMPLE)
    table = {"between": between, "peel_strength": 60.0, "shear_strength": 90.0, "peel_energy": 0.3, "shear_energy": 1.0}
    made, load_ = repair_from_dict({**case, "delamination": table})
    through = made.patch_material.through
    t = made.patch_material.ply_thickness_m if between == "plies" else min(made.group_thickness_m, made.cover_thickness_m)
    assert made.delamination.stated_stiffness is False
    assert made.delamination_stiffness() == (pytest.approx(DELAMINATION_PENALTY * through.E3 / t), pytest.approx(DELAMINATION_PENALTY * through.G13 / t))
    report = repair_report(made, "mm-MPa", load_)["delamination"]
    assert report["stiffness_set"] is True and report["peel_stiffness"] == pytest.approx(DELAMINATION_PENALTY * through.E3 / t / 1e9)
    with pytest.raises(RepairError, match=r"give both peel_stiffness and shear_stiffness, or leave both out"):
        repair_from_dict({**case, "delamination": {**table, "peel_stiffness": 1e6}})
    assert repair_report(repair_from_dict({**case, "delamination": {**table, "peel_stiffness": 1e6, "shear_stiffness": 5e5}})[0], "mm-MPa")["delamination"]["stiffness_set"] is False


def test_the_stiffness_between_the_plies_cannot_be_set_from_plies_with_no_constants_through_their_thickness():
    made = repair(steps=2, plies_per_step=2, cover_angles=(45,), cover_overlap_m=10e-3)
    assert made.patch_material.through is None
    with pytest.raises(RepairError, match=r"needs its constants through the thickness \(E3 and G13\); or state peel_stiffness and shear_stiffness"):
        dataclasses.replace(made, delamination=Delamination("plies", None, None, 60e6, 90e6, 300.0, 1000.0))
    with pytest.raises(RepairError, match=r"in peel and in shear, or leave both out"):
        Delamination("plies", 1e15, None, 60e6, 90e6, 300.0, 1000.0)


# How a ply's shear yields and softens (ADR-0203), round numbers in the example's units.
SHEARS = {"shear_yield": 40.0, "shear_hardening": 1000.0, "shear_hardening_power": 0.5, "shear_damage_onset": 30.0, "shear_damage_rate": 0.3,
          "shear_damage_most": 0.6}


def test_a_ply_may_state_how_its_shear_yields_and_softens_in_the_files_units():
    """All six numbers, on a library material or one typed in full; the stresses in the file's units, the rest as numbers.
    Without them the ply stays linear, as before."""
    data = load(EXAMPLE)
    repair, _ = repair_from_dict({**data, "parent": {**data["parent"], **SHEARS}})
    law = repair.parent_material.shear
    assert (law.yield_pa, law.hardening_pa, law.power, law.onset_pa, law.rate, law.most) == (
        pytest.approx(40e6), pytest.approx(1000e6), 0.5, pytest.approx(30e6), 0.3, 0.6)
    assert repair.patch_material.shear == law  # the patch is the laminate's own ply unless said
    assert repair_from_dict(data)[0].parent_material.shear is None
    typed = repair_from_dict(woven_example(**SHEARS))[0].parent_material
    assert typed.woven and typed.shear.onset_pa == pytest.approx(30e6)


@pytest.mark.parametrize(("change", "refusal"), [
    ({"shear_damage_rate": None}, r"give all of shear_damage_onset, shear_damage_rate, shear_damage_most for a ply whose shear softens, or none"),
    ({"shear_hardening": None}, r"give all of shear_yield, shear_hardening, shear_hardening_power for a ply whose shear yields, or none"),
    ({"shear_damage_most": 1.2}, r"The largest shear damage is at most 1"),
    ({"shear_hardening_power": 0.0}, r"The shear hardening power must be a positive"),
    ({"shear_yield": -5.0}, r"The shear yield stress must be a positive"),
])
def test_a_shear_law_short_of_a_number_or_out_of_its_range_is_refused(change, refusal):
    """Each group of three is stated whole or left out; a number out of its range is refused."""
    data = load(EXAMPLE)
    parent = {key: value for key, value in {**data["parent"], **SHEARS, **change}.items() if value is not None}
    with pytest.raises(RepairError, match=refusal):
        repair_from_dict({**data, "parent": parent})


@pytest.mark.parametrize("group", [("shear_yield", "shear_hardening", "shear_hardening_power"),
                                   ("shear_damage_onset", "shear_damage_rate", "shear_damage_most")])
def test_a_ply_may_state_only_how_its_shear_yields_or_only_how_it_softens(group):
    """A ply measured for one half of the law states that half: with the yield alone it yields and never softens, with the
    damage alone it softens and never yields (ADR-0203 amendment 1)."""
    data = load(EXAMPLE)
    law = repair_from_dict({**data, "parent": {**data["parent"], **{key: SHEARS[key] for key in group}}})[0].parent_material.shear
    assert law.yields == ("shear_yield" in group) and law.softens == ("shear_damage_onset" in group)
    assert (law.yield_pa is None) == (law.power is None) and (law.onset_pa is None) == (law.most is None)


@pytest.mark.parametrize("path", [EXAMPLE, ENGINE / "examples" / "example-external-patch-repair.toml"], ids=["flush", "external"])
def test_the_panel_without_its_repair_is_the_laminates_plies_whole_from_the_middle_to_the_panels_end(path):
    """ADR-0141 amendment 3: one rectangle a laminate ply, none cut, nothing bonded on, the plies one on the other through the
    laminate's thickness and as the repair's own laminate plies are named and angled."""
    repair, _ = repair_from_dict(tomllib.loads(path.read_text(encoding="utf-8")))
    whole, cut = unrepaired_regions(repair), [part for part in regions(repair) if part.kind == "parent"]
    assert [(part.kind, part.name, part.angle_deg, part.ply, part.z0, part.z1) for part in whole] == [
        (part.kind, part.name, part.angle_deg, part.ply, part.z0, part.z1) for part in cut]
    assert all(part.r0 == 0.0 and part.r1 == repair.panel_length_m / 2 and not part.round for part in whole)
    assert whole[-1].z1 == pytest.approx(repair.thickness_m) and any(part.r0 > 0 for part in cut)
