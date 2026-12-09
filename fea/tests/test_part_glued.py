"""Walls bonded through an adhesive layer in the part flow (ADR-0204 amendment 1): a doubler drawn over a skin half their layups'
thicknesses and the layer's apart, stated as a connection with its `adhesive`. The solve meshes the doubler node over node with the
skin under it, as a rigid bond, and holds each of its nodes to the skin's by the layer's springs (`part_solve.adhesive_layers`,
`facet_shell.Glued`), and answers the layer's largest shear, peel and press, whether the mesh is fine enough to hold each peak, and
where its strengths are stated, the factor on the loads at which it reaches one.

The proof of the springs themselves is fea/tests/test_facet_glue.py (Volkersen's shear lag, Hetenyi's beam on a foundation); here,
that the part flow lays them where the doubler lies and answers what they carry."""

from __future__ import annotations

import copy

import pytest
from test_part_bonded import LENGTH, LOWER, T_LOWER, T_UPPER, UPPER, WIDTH, edge_at, region, tip_load
from test_part_solve import needs_ccx, needs_gmsh
from test_plate_step import Drawn

from anisotropy_fea import part_solve
from anisotropy_fea.part_map import read_part_map
from anisotropy_fea.part_setup import check_part_setup

pytestmark = needs_gmsh

LAYER = 0.2  # mm
GLUE = {"name": "a film adhesive", "thickness_mm": LAYER, "shear_modulus_mpa": 800.0, "poisson_ratio": 0.35}
GAP = (T_LOWER + T_UPPER) / 2 + LAYER


@pytest.fixture(scope="module")
def drawn(tmp_path_factory):
    drawing = Drawn(tmp_path_factory.mktemp("glued"))
    path = drawing.write(lambda occ: (occ.addRectangle(0, 0, 0, LENGTH, WIDTH), occ.addRectangle(50, 0, GAP, 100, WIDTH)), "middle.step")
    return path, read_part_map(path)


def glued_setup(mapped: dict, loads: list[dict], adhesive: dict | None = None, **more) -> dict:
    return {"schema": "anisotropy.part-setup.v1", "regions": [region("R1", "W1", LOWER), region("R2", "W2", UPPER)],
            "supports": [{"id": "S1", "holds": "clamped", "on": [edge_at(mapped, "W1", 0.0)]}], "loads": loads,
            "connections": [{"id": "J1", "is": "bonded", "walls": ["W1", "W2"], "adhesive": adhesive or GLUE}], **more}


PROBES = [{"id": "P1", "wall": "W1", "at_mm": [25.0, 10.0, 0.0]}, {"id": "P2", "wall": "W1", "at_mm": [100.0, 10.0, 0.0]},
          {"id": "P3", "wall": "W2", "at_mm": [100.0, 10.0, GAP]}]


def doubler_share(solved) -> float:
    nx = {probe["id"]: probe["resultants"]["N_N_per_mm"][0] for probe in solved.answer["probes"]}
    assert nx["P1"] == pytest.approx(1000.0 / WIDTH, rel=0.02)
    assert nx["P2"] + nx["P3"] == pytest.approx(1000.0 / WIDTH, rel=0.02)
    return nx["P3"] / (nx["P2"] + nx["P3"])


def test_the_layer_carries_the_pull_into_the_doubler_from_its_ends_and_the_answer_says_how_much(drawn):
    """Pulled, the layer's shear and peel are largest at the doubler's ends; the doubler carries the same share over its middle as
    rigidly bonded (it is long against the layer's transfer length), and the answer says the 5 mm elements are too coarse to hold
    the peaks and how fine would."""
    path, mapped = drawn
    solved = part_solve.solve(path, mapped, glued_setup(mapped, tip_load(mapped, [1000.0, 0.0, 0.0]), probes=PROBES), element_size_mm=5.0)
    (bond,) = solved.answer["connections"]
    assert bond["through"] == "adhesive" and bond["meshed_alike"] and bond["bonded_mm2"] == pytest.approx(2000.0)
    assert "through a film adhesive, 0.2 mm thick" in bond["says"]
    layer = bond["layer"]
    for key in ("largest_shear", "largest_peel"):
        assert layer[key]["at_mm"][0] in (pytest.approx(50.0), pytest.approx(150.0)) and layer[key]["mpa"] > 0
        assert layer[key]["peak_known"] is False
    assert layer["element_needed_mm"]["peel"] < layer["element_needed_mm"]["shear"] < 1.0
    assert "Neither peak is known from these elements: the shear's needs elements of" in layer["says"]
    _, names = part_solve.singular_places(solved.model, solved.setup, mapped)
    assert not any("bond J1" in name for name in names)  # the layer spreads the load: no stress without a value where it ends
    assert 0.1 < doubler_share(solved) < 0.2


def test_a_thin_stiff_layer_carries_as_the_rigid_bond_does(drawn):
    """A layer of 0.01 mm at the stiffest shear modulus read: the doubler's share over its middle within 1.5 % of the rigid bond's.
    Each is drawn at its own gap, and the layer's thickness moves the doubler off the skin: pulled at the skin's mid-surface, the
    one-sided pair bends about the stack's middle, and its share moves about 1 % for each 0.01 mm here (a fifth less through 0.2 mm)."""
    path, _ = drawn
    shares = []
    for layer, adhesive in ((0.0, None), (0.01, dict(GLUE, thickness_mm=0.01, shear_modulus_mpa=20000.0))):
        gap = GAP - LAYER + layer
        drawn_at = Drawn(path.parent).write(lambda occ, g=gap: (occ.addRectangle(0, 0, 0, LENGTH, WIDTH), occ.addRectangle(50, 0, g, 100, WIDTH)),
                                            f"gap{layer}.step")
        mapped = read_part_map(drawn_at)
        setup = glued_setup(mapped, tip_load(mapped, [1000.0, 0.0, 0.0]), adhesive,
                            probes=[*PROBES[:2], dict(PROBES[2], at_mm=[100.0, 10.0, gap])])
        if adhesive is None:
            del setup["connections"][0]["adhesive"]
        shares.append(doubler_share(part_solve.solve(drawn_at, mapped, setup, element_size_mm=5.0)))
    assert shares[1] == pytest.approx(shares[0], rel=1.5e-2)


def test_where_its_strengths_are_stated_the_answer_gives_the_factor_on_the_loads_that_reaches_one(drawn):
    path, mapped = drawn
    strong = dict(GLUE, shear_strength_mpa=40.0, peel_strength_mpa=30.0)
    solved = part_solve.solve(path, mapped, glued_setup(mapped, tip_load(mapped, [1000.0, 0.0, 0.0]), strong), element_size_mm=5.0)
    layer = solved.answer["connections"][0]["layer"]
    first = layer["first_reaches_strength"]
    factors = {"shear": 40.0 / layer["largest_shear"]["mpa"], "peel": 30.0 / layer["largest_peel"]["mpa"]}
    by = min(factors, key=factors.get)
    assert first["by"] == by and first["factor"] == pytest.approx(factors[by], rel=1e-3)


def test_the_check_takes_the_layer_into_the_gap_and_reads_the_adhesive(drawn):
    _, mapped = drawn
    fine = glued_setup(mapped, tip_load(mapped, [1000.0, 0.0, 0.0]))
    checked = check_part_setup(mapped, fine)
    assert not checked["problems"]
    (connection,) = checked["connections"]
    assert connection["bonded_gap_mm"] == pytest.approx(GAP) and connection["adhesive"]["thickness_mm"] == LAYER
    rigid = copy.deepcopy(fine)
    del rigid["connections"][0]["adhesive"]
    says = {p["where"]: p["says"] for p in check_part_setup(mapped, rigid)["problems"]}
    assert "lie half their layups' thicknesses apart" in says["J1"]
    thick = copy.deepcopy(fine)
    thick["connections"][0]["adhesive"]["thickness_mm"] = 0.5
    says = {p["where"]: p["says"] for p in check_part_setup(mapped, thick)["problems"]}
    assert "the adhesive's 0.5 mm" in says["J1"]
    wrong = copy.deepcopy(fine)
    wrong["connections"][0]["adhesive"]["poisson_ratio"] = 0.5
    with pytest.raises(part_solve.PartSolveRefused, match="poisson_ratio is 0.5, and it is read from 0 to 0.49"):
        part_solve.read_setup(mapped, wrong)


def test_a_glued_doubler_vibrates_and_buckles_on_its_layer(drawn):
    """The layer's springs in the frequencies and the buckling solves: a stiff layer as near the rigid bond as the static pull is."""
    path, mapped = drawn
    shaken = part_solve.solve(path, mapped, glued_setup(mapped, [], analysis="frequencies", modes=3), element_size_mm=5.0)
    assert shaken.answer["connections"][0]["through"] == "adhesive" and len(shaken.answer["modes"]) == 3
    pressed = part_solve.solve(path, mapped, glued_setup(mapped, tip_load(mapped, [-100.0, 0.0, 0.0]), analysis="buckling", modes=2),
                               element_size_mm=5.0)
    assert pressed.answer["buckling"]["lowest_factor"] > 0


@needs_ccx
def test_the_second_solver_solves_the_layer_as_bricks_between_the_faces_and_agrees(drawn):
    """CalculiX's twin of a glued part (`part_solve.adhesive_brick_lines`): a twenty-node brick through the layer under each element
    of the doubler, tied to both shells' faces, on the same mesh: it moves within 1 % of ours at 2.5 mm (0.5 % measured; 1.1 % at
    5 mm) and its plies' stresses away from the bond's ends agree within the twin's. Eight-node bricks were 4.5 % apart at 2.5 mm and
    1.4 % at 1.25 mm: linear faces tied to the shells' quadratic ones hold the layer too stiff."""
    from anisotropy_fea.part_shell import TWIN_BONDED_MOVED, second_solver_check

    path, mapped = drawn
    setup = glued_setup(mapped, tip_load(mapped, [1000.0, 0.0, 0.0]))
    ours = part_solve.solve(path, mapped, setup, element_size_mm=2.5, shell="ours")
    twin = second_solver_check(ours, path, mapped, setup)
    assert twin["passed"], twin["says"]
    assert twin["displacement"] <= 0.01 < TWIN_BONDED_MOVED and "bricks between the walls' faces" in twin["says"]


@needs_ccx
def test_the_second_solver_finds_a_glued_parts_frequencies_and_buckling_factors_within_the_twins_three_percent(drawn):
    """The bricks written for CalculiX's frequency and buckle steps as for its static one (1.6 % and 0.85 % measured at 5 mm)."""
    from anisotropy_fea.part_modes import modes_twin_check

    path, mapped = drawn
    shaken = part_solve.solve(path, mapped, glued_setup(mapped, [], analysis="frequencies", modes=3), element_size_mm=5.0)
    pressed = part_solve.solve(path, mapped, glued_setup(mapped, tip_load(mapped, [-100.0, 0.0, 0.0]), analysis="buckling", modes=2),
                               element_size_mm=5.0)
    for solved in (shaken, pressed):
        twin = modes_twin_check(solved)
        assert twin["run"] and twin["passed"], twin["says"]
