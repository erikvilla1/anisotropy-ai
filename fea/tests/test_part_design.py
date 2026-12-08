"""A layup for each region of a part, sized to carry the loads stated on it (ADR-0173).

The parts are the solve's own (`test_part_solve.py`): a strip 200 x 20 mm drawn with Gmsh's OpenCASCADE, written as a STEP file, mapped
and set up. Each check is held to a closed form or to the engine, never to the design itself: the resultants taken through the plies'
thickness against the beam's moment and the bar's force; the stacks' vectorised strength ratio against the engine's own first-ply
failure, row by row; the strip clamped at one end and bent by a force at the other, designed, against a hand sizing at its root moment
with the engine (the lightest stack of the family that reaches the target, and every stack of fewer plies that does not); the loop's
stop when no layup changes, after its last sizing and at its time; a design that falls short and says why; the designed setup, ready by
the setup's check and solving to the answer's own part-result; the element size, kept for the thickest stack allowed; and the job's
command, its progress and its refusals.

Every test that meshes skips with a reason when Gmsh is not installed (`uv sync --extra mesh`), and every test that solves when CalculiX
is not.
"""

from __future__ import annotations

import copy
import json
import subprocess
import sys

import numpy as np
import pytest
from test_part_solve import (  # noqa: F401  the fixtures, by name
    CROSS_PLY,
    LENGTH,
    PLY_MM,
    WIDTH,
    clamped,
    needs_ccx,
    needs_gmsh,
    open_hole,
    part,
    parts,
    pulled,
    setup,
)

from anisotropy_engine.failure import first_ply_failure
from anisotropy_engine.laminate import Ply
from anisotropy_engine.layup_rules import layup_rules
from anisotropy_engine.library import library_material
from anisotropy_engine.response import Loads
from anisotropy_engine.summary import is_balanced, is_symmetric
from anisotropy_fea import part_design
from anisotropy_fea.calculix import CalculixError
from anisotropy_fea.part_design import (
    FAMILY,
    OUTPUT_KEY,
    REPORT,
    SCHEMA,
    STAGES,
    PartDesignRefused,
    candidate_stacks,
    design_part,
    half_stack,
    main,
    read_design,
    resultants,
    stack_ratios,
    stack_words,
)
from anisotropy_fea.part_setup import check_part_setup, engine_plies
from anisotropy_fea.part_hole_study import SETTLE_STAGE
from anisotropy_fea.part_solve import HOLE_CHECK, ROUND_A_HOLE, PartSolveRefused, solve

MATERIAL = "im7-8552"
TARGET = 1.5
FORCE = 26.0  # N at the strip's tip: its root moment needs 12 plies of the family at a strength ratio of 1.5, and 10 do not reach it


def lamina():
    return library_material(MATERIAL).lamina


def wanted(**more) -> dict:
    return {"target_strength_ratio": TARGET, "material": MATERIAL, "ply_thickness_mm": PLY_MM, "most_plies": 32, **more}


def bent_strip(force: float = FORCE) -> dict:
    """The strip clamped at its end E4 (x = 0) and pushed out of side A at its tip E2 (x = 200 mm), [0/90/0/90]s to start with."""
    return setup(["W1"], CROSS_PLY, clamped(("W1", "E4")), pulled((0, 0, force), ("W1", "E2")))


def hand_sizing(force: float, family) -> tuple[int, dict[int, float]]:
    """The strip sized by hand at its root, where the moment per unit width is largest, F L / b, bending side B into tension: each
    stack of the family by the engine's own first-ply failure, the best ratio at each count of plies, and the fewest plies that reach
    the target."""
    moment = -force * (LENGTH * 1e-3) / (WIDTH * 1e-3)
    best: dict[int, float] = {}
    for stack in family:
        ratio = first_ply_failure(list(stack.plies), Loads(Mx=moment), "max_stress").strength_ratio
        best[stack.count] = max(best.get(stack.count, 0.0), ratio)
    return min(count for count, ratio in best.items() if ratio >= TARGET), best


# --- the resultants -------------------------------------------------------------------------------------------------------------------

@needs_gmsh
@needs_ccx
@pytest.mark.parametrize("shell", ["calculix", "ours"])
def test_a_bent_strips_resultants_are_the_beams_moment_and_a_pulled_strips_the_bars_force(parts, shell):  # noqa: F811  the fixture, by name
    """Taken through each ply's thickness from the stress on its two faces, the resultants of a strip clamped at x = 0 and pushed out of
    side A at its tip by F are M_x = -F (L - x) / b, bending side B into tension, with nothing else beside it away from the clamp; pulled
    along its length by F they are N_x = F / b and no moment, the layup being symmetric. The closed forms hold to half a percent at every
    point between a tenth and nine tenths of the length (0.22 % and 0.012 % measured at 5 mm on CalculiX's shell, 0.28 % and 0.024 % on
    ours, the strip laid in 22 rows across), the width's own variation. Our four-node shell's own curvature is constant along each element of a strip; recovered across
    the elements (theory Section 19.8) it reads the moment at the point, as CalculiX's eight-node shell does."""
    path, mapped = part(parts, "strip")
    force, b, length = 1.0, WIDTH * 1e-3, LENGTH * 1e-3
    bent = resultants(solve(path, mapped, bent_strip(force), element_size_mm=5.0, shell=shell))
    elements = 880 if shell == "ours" else 160  # our shell lays the 20 mm strip in 22 rows across, 40 along (theory Section 20.10)
    assert bent.N.shape == bent.M.shape == (elements * 4, 3)  # every element's four in-plane points
    x = bent.place[:, 0]
    inside = (x > 0.1 * length) & (x < 0.9 * length)
    beam = -force * (length - x) / b
    assert bent.M[inside, 0] / beam[inside] == pytest.approx(np.ones(inside.sum()), abs=0.005)
    scale = force * length / b
    assert np.abs(bent.M[inside, 1:]).max() < 0.005 * scale and np.abs(bent.N).max() < 1e-5 * force / b
    assert bent.place[:, 2] == pytest.approx(np.zeros(len(x)), abs=1e-12)  # on the mid-surface
    pulled_strip = resultants(solve(path, mapped, setup(["W1"], CROSS_PLY, clamped(("W1", "E4")), pulled((1000.0, 0, 0), ("W1", "E2"))),
                                    element_size_mm=5.0, shell=shell))
    x = pulled_strip.place[:, 0]
    inside = (x > 0.1 * length) & (x < 0.9 * length)
    assert pulled_strip.N[inside, 0] / (1000.0 / b) == pytest.approx(np.ones(inside.sum()), abs=0.005)
    assert np.abs(pulled_strip.N[inside, 1:]).max() < 0.005 * 1000.0 / b
    assert np.abs(pulled_strip.M).max() < 1e-9 * 1000.0 / b * PLY_MM * 1e-3


@needs_gmsh
@needs_ccx
def test_the_solved_layups_ratio_on_its_own_resultants_is_the_solves_own_at_every_point(parts):  # noqa: F811  the fixture, by name
    """The engine's laminate theory on a point's resultants gives the solved layup the ratio the solve read on its ply faces there, to a
    part in a hundred thousand, the clamp included: the resultants carry the whole state the solve's plies see (6e-7 measured)."""
    path, mapped = part(parts, "strip")
    solved = solve(path, mapped, bent_strip(), element_size_mm=5.0)
    loads = resultants(solved)
    ratio, _, _ = stack_ratios(engine_plies([(lamina(), a, PLY_MM) for a in CROSS_PLY]), "max_stress", loads.loads)
    faces = solved.points
    key = faces.element * 4 + faces.point
    lowest = np.full(int(key.max()) + 1, np.inf)
    np.minimum.at(lowest, key, faces.ratio)
    assert ratio == pytest.approx(lowest[loads.element * 4 + loads.point], rel=1e-5)


@needs_gmsh
@needs_ccx
def test_our_shells_edge_readings_join_the_resultants_and_carry_the_roots_moment_and_the_answers_ratio(parts):  # noqa: F811  the fixture, by name
    """On our shell the places the answer reads at an edge (`Solved.edges`: a free edge's corners, a hole's sides, a clamped side) are
    rows of the resultants too, after the Gauss points (ADR-0173 amendment 1). At the clamped root of the strip pushed at its tip they
    carry the beam's moment there, -F L / b, where the Gauss points read it a fifth of an element in; laminate theory on each row gives
    the solved layup the solve's own lowest ratio there; and the lowest of every row is the answer's lowest, which a Gauss point alone
    reads higher."""
    path, mapped = part(parts, "strip")
    force, b, length = 1.0, WIDTH * 1e-3, LENGTH * 1e-3
    solved = solve(path, mapped, bent_strip(force), element_size_mm=5.0, shell="ours")
    gauss, every = resultants(solved), resultants(solved, edges=True)
    count = gauss.element.size
    assert np.array_equal(every.element[:count], gauss.element) and np.array_equal(every.M[:count], gauss.M)
    edge = every.point < 0
    assert edge[count:].all() and not edge[:count].any() and edge.sum() > 0
    assert sorted(-1 - every.point[edge]) == list(range(int(edge.sum())))  # each place read at an edge, once
    x = every.place[:, 0]
    root = edge & (x < 1e-9)
    assert root.sum() >= 18  # the root's sides across the strip's width, but beside its corners, where the clamp ends at a free edge
    beam = every.M[root, 0] / (-force * length / b)
    # the beam's moment on the width's mean, to 1 % (0.4 % measured); the clamp holds the plate's curvature across, so a little more
    # is carried in the middle and less beside the free edges (2.1 % and -3.1 % measured)
    assert beam.mean() == pytest.approx(1.0, abs=0.01) and beam.min() > 0.95 and beam.max() < 1.03
    assert gauss.place[:, 0].min() > 0.0  # the Gauss points lie inside the root
    ratio, _, _ = stack_ratios(engine_plies([(lamina(), a, PLY_MM) for a in CROSS_PLY]), "max_stress", every.loads)
    assert ratio == pytest.approx(every.lowest, rel=1e-5)
    (wall,) = solved.answer["walls"]
    assert every.lowest.min() == pytest.approx(wall["lowest_strength_ratio"], rel=1e-4)
    assert gauss.lowest.min() > 1.005 * wall["lowest_strength_ratio"]  # 1.3 % higher measured, a fifth of an element in


# --- the ratio of a stack ------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("criterion", ["max_stress", "tsai_hill"])
def test_a_stacks_vectorised_ratio_is_the_engines_first_ply_failure_row_by_row(criterion):
    """`stack_ratios` gives every row the lowest ratio the engine's own `first_ply_failure` gives that row's loads alone, and the ply and
    face where it lies: on stacks of the family, an unsymmetric one and a stack of two materials, under loads of every kind and sign."""
    generator = np.random.default_rng(173)
    other = library_material("as4-8552").lamina
    stacks = [engine_plies([(lamina(), a, PLY_MM) for a in angles]) for angles in ([45, -45, 0, 90, 90, 0, -45, 45], [0, 30, -60, 90])]
    stacks.append([Ply(material=other, angle_deg=0, thickness_m=0.2e-3), Ply(material=lamina(), angle_deg=45, thickness_m=PLY_MM * 1e-3),
                   Ply(material=lamina(), angle_deg=-45, thickness_m=PLY_MM * 1e-3)])
    loads = generator.normal(size=(40, 6)) * np.array([2e5, 1e5, 5e4, 20.0, 10.0, 5.0])
    loads[0] = [1e5, 0, 0, 0, 0, 0]
    loads[1] = [0, 0, 0, -12.0, 0, 0]
    for plies in stacks:
        ratio, ply, face = stack_ratios(plies, criterion, loads)
        for row, values in enumerate(loads):
            engine = first_ply_failure(plies, Loads(**dict(zip(("Nx", "Ny", "Nxy", "Mx", "My", "Mxy"), values))), criterion)
            assert ratio[row] == pytest.approx(engine.strength_ratio, rel=1e-9)
            at = engine.checks[2 * ply[row] + face[row]]
            assert at.ply_index == ply[row] and at.strength_ratio == pytest.approx(engine.strength_ratio, rel=1e-9)


@pytest.mark.parametrize("target", [0.5, 1.5, 4.0, 1e3])
def test_a_regions_choice_is_the_one_every_stack_tried_at_every_point_gives(target):
    """`size_region` tries most stacks at a screen of a few points only. Its choice is the one found by giving every stack of the family
    every point: the fewest plies that reach the target, the higher ratio among them, or, when none does, the strongest stack."""
    generator = np.random.default_rng(5)
    family = candidate_stacks(read_design(wanted(most_plies=20), {"regions": [{"id": "R1"}]}))
    loads = generator.normal(size=(400, 6)) * np.array([1e5, 5e4, 3e4, 40.0, 20.0, 10.0])
    every = np.array([stack_ratios(stack.plies, "max_stress", loads)[0].min() for stack in family])
    meets = [k for k, ratio in enumerate(every) if ratio >= target]
    if meets:
        fewest = min(family[k].count for k in meets)
        best = max((k for k in meets if family[k].count == fewest), key=lambda k: every[k])
    else:
        best = int(np.argmax(every))
    chosen = part_design.size_region(family, loads, "max_stress", target, np.array([0, 1, 2]))
    assert chosen.candidate == family[best] and chosen.ratio == pytest.approx(every[best], rel=1e-12)
    assert chosen.met == bool(meets) and chosen.everywhere < len(family)


# --- the family ----------------------------------------------------------------------------------------------------------------------

def test_the_stacking_rule_covers_the_outside_with_plus_and_minus_45_and_deals_the_rest_evenly():
    assert half_stack(1, 1, 1) == (45, -45, 0, 90)  # [45/-45/0/90]s, the quasi-isotropic laminate
    assert half_stack(2, 1, 1) == (45, -45, 0, 90, 0)
    assert half_stack(2, 2, 1) == (45, -45, 0, 45, -45, 90, 0)
    assert half_stack(3, 0, 1) == (0, 0, 90, 0)  # 90 behind its quarter only at the third place, the tie at the second to 0
    assert half_stack(0, 2, 0) == (45, -45, 45, -45)
    assert stack_words((45, -45, 0, 90, 90, 0, -45, 45)) == "[45/-45/0/90]s"


def test_every_stack_of_the_family_is_symmetric_balanced_within_the_rules_and_fewest_plies_first():
    """The family a design chooses from: the design's material and ply thickness, symmetric and balanced, every one of the engine's
    design rules met at its default limits, at most the plies allowed, fewest first; the 10 % rule judged over the angles allowed."""
    design = read_design(wanted(most_plies=24), {"regions": [{"id": "R1"}]})
    family = candidate_stacks(design)
    assert [stack.count for stack in family] == sorted(stack.count for stack in family)
    assert family[0].angles == (45, -45, 0, 90, 90, 0, -45, 45) and family[-1].count == 24
    assert len({stack.angles for stack in family}) == len(family)
    for stack in family:
        plies = list(stack.plies)
        assert is_symmetric(plies) and is_balanced(plies) and all(rule.met for rule in layup_rules(plies))
        assert all(p.material == lamina() and p.thickness_m == PLY_MM * 1e-3 for p in plies)
    cross = candidate_stacks(read_design(wanted(most_plies=12, angles_degrees=[0, 90]), {"regions": [{"id": "R1"}]}))
    assert {a for stack in cross for a in stack.angles} == {0, 90} and cross[0].angles == (0, 90, 90, 0)
    with pytest.raises(PartDesignRefused, match="No stack of at most 6 plies at 0, 45, -45 and 90 degrees meets the design rules"):
        candidate_stacks(read_design(wanted(most_plies=6), {"regions": [{"id": "R1"}]}))


@pytest.mark.parametrize("change, said", [
    ({"target_strength_ratio": None}, "The design has no target_strength_ratio: a design is sized to a target the engineer states"),
    ({"target_strength_ratio": 0.8}, "The design's target_strength_ratio is from 1 to 100"),
    ({"target_strength_ratio": True}, "The design's target_strength_ratio is not a number"),
    ({"material": "steel"}, "The library has no steel"),
    ({"ply_thickness_mm": None}, "The design has no ply_thickness_mm"),
    ({"ply_thickness_mm": 3.0}, "more than 0 and at most 2 mm"),
    ({"most_plies": 65}, "The design's most_plies is a whole number from 2 to 64"),
    ({"most_plies": 16.0}, "The design's most_plies is a whole number"),
    ({"angles_degrees": [0, 45]}, "allow +45 and -45 together"),
    ({"angles_degrees": [0, 30, -30]}, "each one of 0, 45, -45 and 90, once"),
    ({"regions": ["R9"]}, "The design's regions name R9, which is not a region of the setup"),
    ({"regions": ["R1", "R1"]}, "name a region twice"),
    ({"cure": "autoclave"}, "The design has 'cure', which it does not take"),
])
def test_a_design_that_is_not_one_is_refused_in_a_plain_sentence(change, said):
    design = {key: value for key, value in {**wanted(), **change}.items() if value is not None}
    with pytest.raises(PartDesignRefused, match=said.replace("(", r"\(").replace(")", r"\)").replace("+", r"\+")):
        read_design(design, {"regions": [{"id": "R1"}]})


def test_what_a_design_may_leave_out_is_said_in_the_answer_it_gives():
    """The angles default to the family and the regions to every region of the setup, and the design says it; the target, the
    material, the ply thickness and the most plies never default."""
    design = read_design(wanted(), {"regions": [{"id": "R1"}, {"id": "R2"}]})
    assert design.angles == FAMILY and not design.angles_stated and design.regions == ("R1", "R2") and not design.regions_stated
    design = read_design(wanted(angles_degrees=[90, 0], regions=["R2"]), {"regions": [{"id": "R1"}, {"id": "R2"}]})
    assert design.angles == (0, 90) and design.angles_stated and design.regions == ("R2",) and design.regions_stated


def test_an_optional_key_given_as_null_is_not_stated_and_a_required_one_is_refused():
    """The plan the page sends writes every key of the design, null where the sentence states none (ADR-0174): null is read as left
    out, so the answer says the angles and the regions were not stated; a required key given as null is refused as one left out."""
    design = read_design(wanted(dataset=None, angles_degrees=None, regions=None), {"regions": [{"id": "R1"}, {"id": "R2"}]})
    assert (design.dataset, design.angles, design.angles_stated, design.regions, design.regions_stated) == (None, FAMILY, False, ("R1", "R2"), False)
    for key in ("target_strength_ratio", "material", "ply_thickness_mm", "most_plies"):
        with pytest.raises(PartDesignRefused):
            read_design(wanted(**{key: None}), {"regions": [{"id": "R1"}]})


# --- the design -------------------------------------------------------------------------------------------------------------------

@needs_gmsh
@needs_ccx
def test_a_clamped_strip_is_designed_to_the_hand_sizing_at_its_root_moment(parts):  # noqa: F811  the fixture, by name
    """The strip pushed at its tip by 26 N carries 260 N m/m at its root. Sized by hand with the engine there, the lightest stack of the
    family that reaches 1.5 has 12 plies, and none of 10 does: both by a fifth or more, so the clamp's restraint and the point a little
    inside the root, which the design sees and the hand sizing does not, cannot change the count. The design chooses 12 plies, the
    verifying solve's own ratio reaches the target, and the layup settles on the second solve, the load in a beam fixed by its ends."""
    path, mapped = part(parts, "strip")
    answer = design_part(path, mapped, bent_strip(), wanted(), element_size_mm=5.0)
    family = candidate_stacks(read_design(wanted(), bent_strip()))
    plies, best = hand_sizing(FORCE, family)
    assert plies == 12 and best[12] >= 1.2 * TARGET and best[10] <= 0.8 * TARGET
    assert answer["schema"] == SCHEMA and answer["state"] == "designed" and answer["short"] == []
    (region,) = answer["regions"]
    assert region["designed"] and region["meets_target"] and region["chosen"]["count"] == plies
    assert region["lowest_strength_ratio"] >= TARGET and region["wall"] == "W1"
    assert region["chosen"]["stack"] == stack_words(region["chosen"]["angles_degrees"])
    assert region["start"]["count"] == 8 and region["start"]["lowest_strength_ratio"] < TARGET
    assert answer["solves"] == 2 and answer["settled"] and [r["round"] for r in answer["rounds"]] == [1, 2]
    assert [r["regions"][0]["changed"] for r in answer["rounds"]] == [True, False]
    # The ratio the sizing gave the chosen stack on the verifying solve's resultants is the solve's own: sized where the answer reads,
    # at the clamped root itself (ADR-0182 amendment 14, ADR-0173 amendment 1); at the Gauss points alone it read 6.6 % higher there
    # (2.1645 against 2.0309), where the clamp holds the stack's bending and twist across
    last = answer["rounds"][-1]["regions"][0]
    assert last["chosen_ratio"] == pytest.approx(region["lowest_strength_ratio"], rel=1e-5)
    assert region["lowest_strength_ratio"] == pytest.approx(2.0309, abs=1e-4)
    assert region["at_mm"][0] == 0.0  # at the root
    # The masses are the setup's check's, of the walls before and after, in proportion to the plies.
    assert answer["mass_g"]["after"] / answer["mass_g"]["before"] == pytest.approx(12 / 8)
    assert answer["says"].startswith("Designed: R1 reaches a strength ratio of 1.5 (max_stress) in the verifying solve; the walls weigh")


@needs_gmsh
@needs_ccx
def test_the_designed_setup_is_ready_and_solves_to_the_answers_own_part_result(parts):  # noqa: F811  the fixture, by name
    """The answer's setup is a setup the check answers ready, the strip's region given the chosen stack from side A in the design's
    material, its supports, loads and 0 degree direction kept; solved again at the same element size it gives the part-result the
    answer holds."""
    path, mapped = part(parts, "strip")
    stated = bent_strip()
    answer = design_part(path, mapped, stated, wanted(), element_size_mm=5.0)
    designed = answer["setup"]
    assert check_part_setup(mapped, designed)["state"] == "ready" == answer["setup_check"]
    (region,) = designed["regions"]
    assert [ply["angle_degrees"] for ply in region["plies"]] == answer["regions"][0]["chosen"]["angles_degrees"]
    assert all(ply == {"material": MATERIAL, "angle_degrees": ply["angle_degrees"], "thickness_mm": PLY_MM} for ply in region["plies"])
    assert {key: value for key, value in designed.items() if key != "regions"} == {key: value for key, value in stated.items() if key != "regions"}
    assert {key: value for key, value in region.items() if key != "plies"} == {key: value for key, value in stated["regions"][0].items() if key != "plies"}
    again = solve(path, mapped, designed, element_size_mm=5.0).answer
    for key in ("walls", "displacement", "supports", "loads", "mesh"):
        assert again[key] == answer["part_result"][key]


@needs_gmsh
def test_a_designs_lowest_beside_a_point_force_is_said_not_known_from_this_model(parts):  # noqa: F811  the fixture, by name
    """The strip pinned at one end, simply supported at the other and pushed at its middle by a point force, its plies at 0 and 90 degrees: the moment peaks under the
    force, where the plate's
    stress has no finite value (ADR-0182 amendment 14). The design sizes and verifies on the answer's own reading there, and says, as the
    solve does, that the region's lowest strength ratio is not known from this model, beside a point force (ADR-0173 amendment 1)."""
    path, mapped = part(parts, "strip")
    ends = [*clamped(("W1", "E4"), holds="pinned"), {**clamped(("W1", "E2"), holds="simply supported")[0], "id": "S2"}]
    stated = setup(["W1"], CROSS_PLY, ends,
                   [{"id": "L1", "is": "point force", "wall": "W1", "at_mm": [LENGTH / 2, WIDTH / 2, 0.0], "force_N": [0.0, 0.0, 4 * FORCE]}])
    answer = design_part(path, mapped, stated, wanted(angles_degrees=[0, 90]), element_size_mm=5.0)
    (region,) = answer["regions"]
    assert region["not_known"] == {"is": "point force", "walls": []}
    assert region["at_mm"][0] == pytest.approx(LENGTH / 2, abs=5.0)
    assert answer["rounds"][-1]["regions"][0]["chosen_ratio"] == pytest.approx(region["lowest_strength_ratio"], rel=1e-5)
    assert answer["says"].endswith("; the lowest strength ratio of R1, on W1, is not known from this model: it lies beside a point force, "
                                   "where the stress has no finite value")


@needs_gmsh
def test_a_parts_verifying_solve_is_refined_round_its_holes_until_it_settles_and_without_the_time_says_so(open_hole):  # noqa: F811
    """ADR-0182 amendment 8. The plate of our own with a hole, pulled at 100 MPa, designed to a strength ratio of 4: its verifying
    solve is refined round the hole as a part's own solve is, and the design is judged on the finest mesh's ratio, the study's check
    in place of the one mesh's (here its series ends within 0.2 % but not settled by the study's rule: the design says the stress at
    the hole is not known). With no time left for the study the one mesh's check stands, and the design says the same when it fails."""
    path, mapped, quasi = open_hole
    stages = []
    answer = design_part(path, mapped, quasi, wanted(target_strength_ratio=4.0, most_plies=16),
                         on_stage=lambda stage, _step: stages.append(stage) if stage not in stages else None)
    result = answer["part_result"]
    check = {c["name"]: c for c in result["checks"]}[HOLE_CHECK]
    assert stages[-1] == SETTLE_STAGE and [entry["round"] for entry in check["series"]][:2] == [ROUND_A_HOLE, 96]
    assert result["walls"][0]["lowest_strength_ratio"] == pytest.approx(check["series"][-1]["ratio"], rel=1e-4)
    assert answer["regions"][0]["lowest_strength_ratio"] == result["walls"][0]["lowest_strength_ratio"]
    assert answer["says"].endswith("; the stress at the holes of wall W1 is not known from this mesh") == (not check["passed"])
    hurried = design_part(path, mapped, quasi, wanted(target_strength_ratio=4.0, most_plies=16), budget_s=0.0)
    one = {c["name"]: c for c in hurried["part_result"]["checks"]}[HOLE_CHECK]
    assert "series" not in one
    assert hurried["says"].endswith("; the stress at the holes of wall W1 is not known from this mesh") == (not one["passed"])


@needs_gmsh
@needs_ccx
def test_a_design_that_cannot_reach_the_target_within_its_plies_falls_short_and_says_why(parts):  # noqa: F811  the fixture, by name
    """Held to 10 plies, the strip's root moment is past every stack: the design takes the strongest, verifies it, and answers that it
    fell short, naming the region, the stack and its ratio, and what would let it reach the target."""
    path, mapped = part(parts, "strip")
    answer = design_part(path, mapped, bent_strip(), wanted(most_plies=10), element_size_mm=5.0)
    assert answer["state"] == "fell short"
    (region,) = answer["regions"]
    assert region["chosen"]["count"] == 10 and not region["meets_target"] and region["lowest_strength_ratio"] < TARGET
    assert answer["short"] == [{"where": "R1", "says": region["short"]}]
    assert region["short"].startswith("R1: no stack of at most 10 plies of im7-8552")
    assert "at 0, 45, -45 and 90 degrees reaches 1.5 on the loads of the last sizing: the strongest, [45/-45/0/90/0]s (10 plies), reaches" in region["short"]
    assert region["short"].endswith("Allow more plies, other angles or a stronger material")
    assert answer["says"].startswith("Fell short: R1 does not reach a strength ratio of 1.5 (max_stress) in the verifying solve")


@needs_gmsh
@needs_ccx
def test_the_loop_stops_after_its_last_sizing_or_at_its_time_and_the_last_solve_verifies_what_it_solved(parts, monkeypatch):  # noqa: F811  the fixture, by name
    """A sizing that changes the layup every round (two stacks taken in turn) is solved again after each of the three sizings, and the
    last choice once more: four solves, the layups not settled, and the fourth verifies the third choice. With a time already spent
    the design starts no third solve: the second verifies the layup it solved. With one sizing allowed, two solves."""
    path, mapped = part(parts, "strip")
    taken = []
    real = part_design.size_region

    def in_turn(candidates, loads, criterion, target, seed):
        chosen = real(candidates, loads, criterion, target, seed)
        other = next(c for c in candidates if c.count == chosen.candidate.count + 2)
        pick = [chosen.candidate, other][len(taken) % 2]
        taken.append(pick)
        return part_design.Sizing(pick, chosen.ratio, chosen.row, True, chosen.screened, chosen.everywhere)

    monkeypatch.setattr(part_design, "size_region", in_turn)
    answer = design_part(path, mapped, bent_strip(), wanted(), element_size_mm=5.0)
    assert answer["solves"] == 4 and not answer["settled"] and len(answer["rounds"]) == 3
    assert answer["stopped"] == "the layups had not settled after 3 sizings, so solve 4 verifies the last of them"
    assert answer["regions"][0]["chosen"]["angles_degrees"] == list(taken[2].angles)
    taken.clear()
    answer = design_part(path, mapped, bent_strip(), wanted(), element_size_mm=5.0, budget_s=0.0)
    assert answer["solves"] == 2 and not answer["settled"] and answer["stopped"].endswith("so solve 2 verifies the layups it solved")
    assert answer["regions"][0]["chosen"]["angles_degrees"] == list(taken[0].angles)
    taken.clear()
    answer = design_part(path, mapped, bent_strip(), wanted(), element_size_mm=5.0, rounds=1)
    assert answer["solves"] == 2 and not answer["settled"] and len(answer["rounds"]) == 1


@needs_gmsh
@needs_ccx
def test_only_the_regions_named_are_designed_and_the_others_keep_their_layup(parts):  # noqa: F811  the fixture, by name
    path, mapped = part(parts, "tee")
    stated = setup(["W1"], CROSS_PLY, clamped(("W1", "E4")), pulled((0, 20.0, 40.0), ("W2", "E3")))
    stated["regions"].append({"id": "R2", "name": "Web", "walls": ["W2"], "zero_degrees": [1, 0, 0],
                              "plies": [{"material": MATERIAL, "angle_degrees": a, "thickness_mm": PLY_MM} for a in CROSS_PLY]})
    answer = design_part(path, mapped, stated, wanted(regions=["R2"], most_plies=16), element_size_mm=10.0)
    skin, web = answer["regions"]
    assert not skin["designed"] and skin["meets_target"] is None and skin["short"] is None and skin["chosen"]["stack"] is None
    assert answer["setup"]["regions"][0] == stated["regions"][0]
    assert web["designed"] and [r["id"] for r in answer["rounds"][0]["regions"]] == ["R2"]


# --- the element size -------------------------------------------------------------------------------------------------------------

@needs_gmsh
def test_the_element_size_suits_the_thickest_stack_allowed(parts):  # noqa: F811  the fixture, by name
    """A hosted solve takes fewer elements of thicker laminates. A design solves its thickest stack allowed on the mesh of its first
    round, so its size is held to that stack's ceiling before anything is meshed: the strip at 5 mm, 160 elements, is within a ceiling
    of 200 for 8 plies and past its 86 for 32."""
    path, mapped = part(parts, "strip")
    with pytest.raises(PartSolveRefused) as caught:
        design_part(path, mapped, bent_strip(), wanted(most_plies=32), element_size_mm=5.0, most_elements=200)
    assert str(caught.value) == ("At 5 mm the part's surfaces would take about 160 elements, and a solve here takes at most 86 elements of "
                                 "32 plies: give a larger element size")
    # With no size asked for, a ceiling too low for the thickest stack's mesh is the solve's sentence, and what the design can change.
    with pytest.raises(PartSolveRefused) as caught:
        design_part(path, mapped, bent_strip(), wanted(most_plies=64), most_elements=150)
    assert str(caught.value).startswith("This part is too large to solve here: within the 24 elements of 64 plies a solve here takes")
    assert str(caught.value).endswith("A design is meshed for the thickest stack it allows, 64 plies here: allow fewer plies")


@needs_gmsh
@needs_ccx
def test_a_default_size_is_made_for_the_thickest_stack_and_kept_through_every_round(parts):  # noqa: F811  the fixture, by name
    """With no size asked for and a ceiling of 1,000 elements of 8 plies, a design allowed 32 plies takes the size the solve's rule
    makes larger for 433 of 32 plies, 3.2 mm, and solves every round on that one mesh."""
    path, mapped = part(parts, "strip")
    answer = design_part(path, mapped, bent_strip(), wanted(most_plies=32), most_elements=1000)
    mesh = answer["part_result"]["mesh"]
    assert mesh["element_size_mm"] == 3.2 and "within the 433 elements of 32 plies a solve here takes, to 3.2 mm" in mesh["element_size_from"]
    assert answer["solves"] >= 2 and answer["state"] == "designed"


# --- the job ------------------------------------------------------------------------------------------------------------------------

def request(tmp_path, drawn: dict, stated: dict, design: dict | None, **more) -> tuple:
    """The job's folder as the API will leave it: the strip's STEP file as `part.step` and request.json beside it."""
    path, mapped = part(drawn, "strip")
    folder = tmp_path / "input"
    folder.mkdir(exist_ok=True)
    (folder / "part.step").write_bytes(path.read_bytes())
    body = {"step": "part.step", "part_map": mapped, "setup": stated, **more}
    if design is not None:
        body["design"] = design
    (folder / "request.json").write_text(json.dumps(body), encoding="utf-8")
    return folder / "request.json", path, mapped


def arguments(tmp_path, file) -> list[str]:
    return [str(file), "--out", str(tmp_path / "model"), "--result", str(tmp_path / "outcome.json"), "--progress", str(tmp_path / "progress.json")]


def read(path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def timeless(answer: dict) -> dict:
    """A part-design without the seconds it took, which no two runs share."""
    out = copy.deepcopy(answer)
    out["seconds"] = None
    out["part_result"]["seconds"] = None
    out["part_result"]["solver"]["seconds"] = None
    for entry in out["rounds"]:
        entry["solve_seconds"] = None
    return out


@needs_gmsh
@needs_ccx
def test_the_job_writes_the_design_and_its_stages_as_they_end(parts, tmp_path):  # noqa: F811  the fixture, by name
    file, path, mapped = request(tmp_path, parts, bent_strip(), wanted(), element_size_mm=5.0)
    done = subprocess.run([sys.executable, "-m", "anisotropy_fea.part_design", *arguments(tmp_path, file)], capture_output=True, text=True,
                          timeout=300)
    assert done.returncode == 0, done.stdout + done.stderr
    outcome = read(tmp_path / "outcome.json")
    assert outcome["status"] == "done" and outcome["coupon"] is None and outcome["attempt"] is None and outcome["documents"] is None
    assert outcome["outputs"] == {OUTPUT_KEY: str((tmp_path / "model" / REPORT).resolve())}
    written = read(tmp_path / "model" / REPORT)
    assert written["schema"] == SCHEMA and timeless(written) == timeless(design_part(path, mapped, bent_strip(), wanted(), 5.0,
                                                                                    most_elements=part_design.MOST_ELEMENTS))
    assert outcome["message"] == outcome["result"] == written["says"]
    assert outcome["summary"] == {"state": "designed", "regions": 1, "solves": 2, "settled": True, "elements": 880, "element_size_mm": 5.0,
                                  "mass_before_g": written["mass_g"]["before"], "mass_after_g": written["mass_g"]["after"],
                                  "seconds": written["seconds"]}
    progress = read(tmp_path / "progress.json")
    assert progress["stage"] is None and progress["step"] is None and progress["stages"] == list(STAGES)
    assert progress["done"] == ["check", "mesh", "solve 1", "size 1", "solve 2", "size 2"]
    assert set(progress["timings"]) == {"check_s", "mesh_s", "solve_1_s", "size_1_s", "solve_2_s", "size_2_s"}


@needs_gmsh
@pytest.mark.parametrize("change, said, done", [
    ({"design": None}, "The request names the STEP file (step), its part map (part_map), the setup (setup) and what to design (design)", []),
    ({"design": {"material": MATERIAL, "ply_thickness_mm": PLY_MM, "most_plies": 16}},
     "The design has no target_strength_ratio: a design is sized to a target the engineer states", ["check"]),
    ({"edge": "E9"}, "The setup is not ready to solve: S1 names edge E9 of W1, which has no such edge: its edges are E1, E2, E3 and E4",
     ["check"]),
    ({"element_size_mm": 0.3}, "At 0.3 mm the part's surfaces would take about 44,445 elements, and a solve here takes at most 12,993 "
     "elements of 32 plies: give a larger element size", ["check"]),
])
def test_a_refusal_is_a_plain_sentence_and_no_design_is_written(parts, tmp_path, change, said, done):  # noqa: F811  the fixture
    stated = bent_strip()
    if "edge" in change:
        stated["supports"][0]["on"] = [{"wall": "W1", "edge": change["edge"]}]
    design = change["design"] if "design" in change else wanted()
    more = {"element_size_mm": change["element_size_mm"]} if "element_size_mm" in change else {}
    file, _, _ = request(tmp_path, parts, stated, design, **more)
    assert main(arguments(tmp_path, file)) == 2
    outcome = read(tmp_path / "outcome.json")
    assert outcome["status"] == "refused" and outcome["outputs"] == {} and outcome["result"] is None and outcome["summary"] is None
    assert outcome["message"] == said
    assert not (tmp_path / "model" / REPORT).exists()
    assert read(tmp_path / "progress.json")["done"] == done


@pytest.mark.parametrize("fault, said", [
    (CalculixError("CalculiX not found: set ANISOTROPY_CCX; looked in /srv/jobs/1234/model"), "CalculiX is not installed where this job ran"),
    (RuntimeError("could not open /srv/jobs/1234/input/part.step"), "the design stopped on a fault of its own (RuntimeError)"),
])
def test_a_run_this_machine_cannot_finish_stops_in_words_that_name_no_folder(tmp_path, monkeypatch, fault, said):
    (tmp_path / "part.step").write_text("ISO-10303-21;", encoding="utf-8")
    file = tmp_path / "request.json"
    file.write_text(json.dumps({"step": "part.step", "part_map": {}, "setup": {}, "design": {}}), encoding="utf-8")

    def stops(*_args, **_kwargs):
        raise fault

    monkeypatch.setattr(part_design, "design_part", stops)
    assert main(arguments(tmp_path, file)) == 2
    outcome = read(tmp_path / "outcome.json")
    assert outcome["status"] == "stopped" and said in outcome["message"] and "/" not in outcome["message"]


def test_the_request_names_its_step_file_by_its_name_alone_in_its_own_folder(tmp_path):
    (tmp_path / "part.step").write_text("ISO-10303-21;", encoding="utf-8")
    file = tmp_path / "request.json"
    for named, said in (("part.step", None), ("../part.step", "by the file's name alone"), ("other.step", "is not there")):
        file.write_text(json.dumps({"step": named, "part_map": {}, "setup": {}, "design": {"x": 1}, "element_size_mm": 4}), encoding="utf-8")
        if said is None:
            assert part_design.read_request(file) == (tmp_path / "part.step", {}, {}, {"x": 1}, 4)
        else:
            with pytest.raises(PartDesignRefused, match=said):
                part_design.read_request(file)
