"""A stepped-lap bonded joint solved in CalculiX as solid bricks (ADR-0231, theory Section 24): the mesh is the joint the table
states, with the adhesive a region of its own and the step faces left open; the deck holds its three materials, supports and
load; a joint that cannot be built is refused in words; and, solved, the held end carries the load, the bond's shear adds up to
it, the shear inside a step is the hand-worked answer's nearly, and peel, which the hand answer leaves out, is there."""

import numpy as np
import pytest

from anisotropy_engine.joint import joint_from_dict
from anisotropy_engine.joint import joint_report as hand_report
from anisotropy_fea.calculix import ENV_VARIABLE, find_ccx
from anisotropy_fea.joint_solid import (AGREES_WITHIN, MOST_ELEMENTS, SolidJointError, build_mesh, graded, hand_check, joint_report, passed_by,
                                        shear_at, solid_joint, solve_joint, write_deck)

needs_ccx = pytest.mark.skipif(find_ccx() is None, reason=f"CalculiX not found: set {ENV_VARIABLE} or put ccx on PATH (docs/installation-fea-tools.md)")

# Test values only: a made-up joint of three steps, not any source's numbers.
LOAD, WIDTH = 250e3, 0.02  # N/m, m
COARSE = {"layers": 1, "end_size_m": 0.3e-3, "across": 2}


def table(**changes) -> dict:
    data = {"units": "mm-MPa", "adherends": {"load_in": {"modulus": 52000}, "load_out": {"modulus": 110000}},
            "steps": [{"length": 9, "load_in_thickness": 2.4, "load_out_thickness": 0.6}, {"length": 12, "load_in_thickness": 1.6, "load_out_thickness": 1.4},
                      {"length": 14, "load_in_thickness": 0.8, "load_out_thickness": 2.2}],
            "adhesives": [{"shear_modulus": 900, "thickness": 0.15}], "applied": {"load": 250}, "stations": {"divisions": 4}}
    data.update(changes)
    return data


def model(data: dict | None = None, **mesh):
    return solid_joint(joint_from_dict(data or table()), 0, LOAD, WIDTH, 0.3, 0.3, 0.35, **{**COARSE, **mesh})


# --- the mesh and the deck --------------------------------------------------------------------------------------------


def test_bricks_are_the_stated_size_at_both_ends_and_grow_between():
    points = graded(0.0, 10.0, 0.1, 2.0, 1.0, both=True)
    sizes = np.diff(points)
    assert points[0] == 0.0 and points[-1] == 10.0
    assert sizes[0] == pytest.approx(0.1) and sizes[-1] == pytest.approx(0.1) and sizes[1] == pytest.approx(0.2)
    assert sizes.max() <= 1.0 + 1e-12
    one_end = np.diff(graded(0.0, 10.0, 0.1, 2.0, 1.0, both=False))
    assert one_end[0] == pytest.approx(0.1) and one_end[-1] > 0.5


def test_the_adhesive_is_a_region_of_its_own_on_every_tread_with_the_stated_bricks_through_it():
    joint = model(layers=3)
    mesh = build_mesh(joint)
    assert mesh.count("adhesive") > 0 and mesh.count("load_in") > 0 and mesh.count("load_out") > 0
    centre = lambda e, axis, points: (points[mesh.cell[e, axis]] + points[mesh.cell[e, axis] + 1]) / 2  # noqa: E731
    out = [0.6e-3, 1.4e-3, 2.2e-3]
    ends = [9e-3, 21e-3, 35e-3]
    for e in np.nonzero(mesh.region == "adhesive")[0]:
        x, z = centre(e, 0, mesh.xs), centre(e, 2, mesh.zs)
        step = next(k for k, end in enumerate(ends) if x < end)
        assert 0 < x < 35e-3 and out[step] < z < out[step] + 0.15e-3
    for step in range(3):
        through = {int(mesh.cell[e, 2]) for e in np.nonzero(mesh.region == "adhesive")[0] if (ends[step - 1] if step else 0) < centre(e, 0, mesh.xs) < ends[step]}
        assert len(through) == 3


def test_a_ply_end_and_its_adhesive_stop_one_bondline_short_of_the_riser_so_the_step_faces_are_open():
    mesh = build_mesh(model())
    column = int(np.searchsorted(mesh.xs, 9e-3)) - 1  # the last column of step 1
    assert mesh.xs[column + 1] - mesh.xs[column] == pytest.approx(0.15e-3)
    inside = {(int(k), r) for (i, _, k), r in zip(mesh.cell, mesh.region) if i == column}
    middles = {k: (mesh.zs[k] + mesh.zs[k + 1]) / 2 for k in range(len(mesh.zs) - 1)}
    gap = [k for k, z in middles.items() if 0.75e-3 < z < 1.55e-3]  # between step 1's bondline and step 2's
    assert gap and all(not any(k == found for found, _ in inside) for k in gap)
    assert any(r == "load_in" for _, r in inside) and not any(r == "adhesive" for _, r in inside)
    narrow = build_mesh(model(gap_m=0.02e-3))
    column = int(np.searchsorted(narrow.xs, 9e-3)) - 1
    assert narrow.xs[column + 1] - narrow.xs[column] == pytest.approx(0.02e-3)


def test_every_node_is_used_and_shared_where_regions_meet():
    mesh = build_mesh(model())
    assert set(np.unique(mesh.bricks)) == set(range(1, len(mesh.nodes) + 1))
    nodes_of = lambda name: set(np.unique(mesh.bricks[mesh.region == name]))  # noqa: E731
    assert nodes_of("adhesive") & nodes_of("load_in") and nodes_of("adhesive") & nodes_of("load_out")


def test_the_deck_holds_three_materials_the_supports_and_the_pull():
    joint = model()
    deck = write_deck(joint)
    for words in ("*MATERIAL, NAME=LOAD_OUT", "*MATERIAL, NAME=ADHESIVE", "*MATERIAL, NAME=LOAD_IN", "N_FACE, 3, 3, 0.", "N_HELD, 1, 1, 0.",
                  "N_LINE, 2, 2, 0.", "TYPE=C3D20R"):
        assert words in deck
    lines = deck.splitlines()
    assert lines[lines.index("*MATERIAL, NAME=ADHESIVE") + 2] == "2430, 0.35"  # E = 2 G (1 + nu), MPa
    assert lines[lines.index("*MATERIAL, NAME=LOAD_IN") + 2] == "52000, 0.3"
    pull = lines[lines.index("*DLOAD") + 1]
    assert float(pull.split(",")[2]) == pytest.approx(-250 / 2.4)  # the load over the load-in adherend's first thickness, pulling
    assert lines[lines.index("*ELSET, ELSET=E_PULLED") + 1].strip()


@pytest.mark.parametrize("change, words", [
    ({"poisson_adhesive": 0.5}, "Poisson's ratio"),
    ({"width_m": 0}, "The width"),
    ({"layers": 0}, "bricks through the adhesive"),
    ({"across": 1}, "bricks across the width"),
    ({"load_n_per_m": 0}, "The load"),
    ({"end_size_m": 1e-6, "largest_m": 2e-6}, "more than the"),
])
def test_a_model_that_cannot_be_built_is_refused_in_words(change, words):
    arguments = {"adhesive": 0, "load_n_per_m": LOAD, "width_m": WIDTH, "poisson_load_in": 0.3, "poisson_load_out": 0.3, "poisson_adhesive": 0.35, **COARSE}
    arguments.update(change)
    with pytest.raises(SolidJointError, match=words):
        build_mesh(solid_joint(joint_from_dict(table()), **arguments))
    assert MOST_ELEMENTS >= 20000


def test_a_joint_the_solid_cannot_shape_yet_is_refused_in_words():
    thinning = table(steps=[{"length": 9, "load_in_thickness": 1.0, "load_out_thickness": 2.0}, {"length": 9, "load_in_thickness": 2.0, "load_out_thickness": 1.0}])
    with pytest.raises(SolidJointError, match="cannot be built as a solid yet"):
        model(thinning)
    own = table(steps=[{"length": 9, "load_in_thickness": 2.0, "load_out_thickness": 1.0}, {"length": 9, "load_in_thickness": 1.0, "load_out_thickness": 2.0, "load_in_modulus": 60000}])
    with pytest.raises(SolidJointError, match="one modulus for each adherend"):
        model(own)
    with pytest.raises(SolidJointError, match="not one of them"):
        solid_joint(joint_from_dict(table()), 1, LOAD, WIDTH, 0.3, 0.3, 0.35)
    with pytest.raises(SolidJointError, match="doubler.*not built as a solid yet"):
        model(table(doubler="load_out"))
    short = table(steps=[{"length": 0.5, "load_in_thickness": 2.0, "load_out_thickness": 1.0}])
    with pytest.raises(SolidJointError, match="too short"):
        model(short)


# --- solved -----------------------------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def solved(tmp_path_factory):
    joint = model()
    return joint, solve_joint(joint, tmp_path_factory.mktemp("joint-solid"))


@needs_ccx
def test_the_held_end_carries_the_load_and_the_bonds_shear_adds_up_to_it(solved):
    joint, result = solved
    assert result.load == pytest.approx(LOAD * WIDTH)
    assert result.reaction[0] == pytest.approx(result.load, rel=1e-6)
    assert abs(result.reaction[1]) < 1e-6 * result.load
    assert result.carried == pytest.approx(result.load, rel=1e-3)  # the step faces are open: all of it crosses the treads
    report = joint_report(joint, result)
    assert report["bond_carries_the_load_within"] < 1e-3
    assert report["model"]["elements"]["adhesive"] == result.elements["adhesive"] and len(report["along"]) == len(result.along)


@needs_ccx
def test_inside_a_step_the_shear_is_nearly_the_hand_worked_answers(solved):
    """The hand answer shears the adhesive alone (ADR-0130); away from a step's ends the solid agrees with it to a few parts in a
    hundred of the largest hand shear. At the ends it does not and should not: there the hand answer has no peel and no end."""
    _, result = solved
    hand = hand_report(joint_from_dict(table()))["adhesives"][0]["at_load"]
    xs = np.array([column.x_m * 1e3 for column in result.along])
    shear = np.array([column.shear / 1e6 for column in result.along])
    largest = max(station["shear"] for station in hand["stations"])
    inside = [station for station in hand["stations"] if 0 < station["fraction"] < 1]
    assert len(inside) == 9
    for station in inside:
        assert float(np.interp(station["x"], xs, shear)) == pytest.approx(station["shear"], abs=0.05 * largest)
    assert shear.min() > 0  # a tension load shears every tread the same way


@needs_ccx
def test_peel_which_the_hand_answer_leaves_out_is_there_and_largest_at_a_steps_end(solved):
    _, result = solved
    value, x = result.largest_peel
    assert value > 1e6
    ends = np.array([0.0, 9e-3, 21e-3, 35e-3])
    assert np.min(np.abs(ends - x)) < 1e-3
    middle = min(result.along, key=lambda column: abs(column.x_m - 15e-3))
    assert abs(middle.peel) < 0.2 * value


@needs_ccx
def test_a_finer_mesh_leaves_the_shear_inside_a_step_where_it_was(tmp_path, solved):
    _, coarse = solved
    fine = solve_joint(model(layers=2, end_size_m=0.15e-3, across=4), tmp_path)
    at = lambda result, x: float(np.interp(x, [c.x_m for c in result.along], [c.shear for c in result.along]))  # noqa: E731
    for x in (4.5e-3, 15e-3, 28e-3):
        assert at(fine, x) == pytest.approx(at(coarse, x), rel=0.03)
    assert sum(fine.elements.values()) > 2 * sum(coarse.elements.values())


# --- the hand model's assumptions (ADR-0231 amendment 1) ----------------------------------------------------------------


def test_under_the_hand_assumptions_the_deck_holds_every_node_and_lets_the_adhesive_only_shear():
    deck = write_deck(model(assumptions="hand")).splitlines()
    assert "NALL, 2, 3, 0." in deck and "N_FACE, 3, 3, 0." not in deck
    adhesive = deck[deck.index("*MATERIAL, NAME=ADHESIVE") + 2].split(",")
    assert float(adhesive[0]) == pytest.approx(900e-6) and float(adhesive[7]) == pytest.approx(900)  # next to nothing along the joint; G in x-z
    assert [float(v) for v in adhesive[3:6]] == [0, 0, 0]
    load_in = deck[deck.index("*MATERIAL, NAME=LOAD_IN") + 2].split(",")
    assert float(load_in[0]) == pytest.approx(52000) and float(load_in[7]) == pytest.approx(52000 * 1000)
    with pytest.raises(SolidJointError, match="assumptions must be one of"):
        model(assumptions="beam")


@needs_ccx
def test_under_the_hand_assumptions_the_solid_is_the_hand_worked_answer(tmp_path):
    check = hand_check(joint_from_dict(table()), 0, tmp_path)
    assert check["agrees"] and check["agrees_within"] == AGREES_WITHIN == 0.01
    assert check["largest_shear_difference"] < 0.005 and check["largest_force_difference"] < 0.002
    assert len(check["stations"]) == 13 and [force["hand"] for force in check["forces"]][0] == 0
    assert check["forces"][-1]["solid"] == pytest.approx(check["load"], rel=1e-3) and check["load"] == LOAD
    ends = [station for station in check["stations"] if min(abs(station["x"] - end) for end in (0.0, 0.009, 0.021, 0.035)) < 1e-9]
    assert len(ends) == 4 and all(abs(station["difference"]) < 0.005 for station in ends)  # read at a step's end, not half a brick inside


@needs_ccx
def test_the_hand_check_holds_for_one_step_and_another_adhesive_at_one_unit_of_load(tmp_path):
    data = table(steps=[{"length": 20, "load_in_thickness": 2.0, "load_out_thickness": 1.5}], adhesives=[{"shear_modulus": 300, "thickness": 0.25, "shear_strength": 30}])
    del data["applied"]
    check = hand_check(joint_from_dict(data), 0, tmp_path)
    assert check["load"] == 1.0 and check["agrees"] and check["largest_shear_difference"] < 0.005
    with pytest.raises(SolidJointError, match="not one of them"):
        hand_check(joint_from_dict(data), 2, tmp_path)


@needs_ccx
def test_with_everything_modeled_the_solid_differs_from_the_hand_answer_at_the_ends_as_it_should(solved, tmp_path):
    """The check's point: the same mesh rule agrees with the hand answer under its assumptions, so where the full model
    differs, at a step's ends, the difference is the physics the hand answer leaves out and not the mesh."""
    _, full = solved
    hand = hand_report(joint_from_dict(table()))["adhesives"][0]["at_load"]
    start = hand["stations"][0]["shear"] * 1e6
    assert abs(shear_at(full, 0.0) - start) > 0.05 * start
    assert passed_by(full, 0.035, WIDTH) == pytest.approx(full.load, rel=1e-3)
    assert passed_by(full, 0.0, WIDTH) == 0
    with pytest.raises(SolidJointError, match="not on the bond"):
        shear_at(full, 0.05)
