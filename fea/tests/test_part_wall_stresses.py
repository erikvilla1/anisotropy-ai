"""Each wall's largest ply stresses, the ply face at its lowest strength ratio, the loads at first ply failure and Tsai-Wu's f12*
(ADR-0198 amendment 3, slice F8d of the FEA agent). A strip pulled by its end and held so that nothing stops its plies' Poisson
contraction carries N = F / b everywhere, so every ply's stress is laminate theory's under it, on both shells: the largest along and
across the fibres are the 0 and 90 degree plies' own, and the loads at first ply failure are the pull times the laminate's lowest
ratio, at which the failing face reaches its strength. Held at a clamped edge instead, the largest stresses sit at the edge's ends,
where they have no finite value, and say so."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from test_part_probes import CROSS_PLY, LENGTH, MATERIAL, PLY_MM, SHELLS, WIDTH, edge_at, laminate_theory, setup
from test_plate_step import Drawn

from anisotropy_fea import part_solve
from anisotropy_fea.mesher import gmsh_available
from anisotropy_fea.part_map import read_part_map
from anisotropy_fea.part_setup import check_part_setup
from anisotropy_fea.part_solve import PartSolveRefused, first_ply_failure

PULL = 1000.0  # N along x on the strip's end


@pytest.fixture(scope="module")
def strip(tmp_path_factory) -> tuple[Path, dict]:
    if gmsh_available() is None:
        pytest.skip("Gmsh is not available")
    path = Drawn(tmp_path_factory.mktemp("wall-stresses")).write(lambda occ: occ.addRectangle(0, 0, 0, LENGTH, WIDTH), "strip.step")
    return path, read_part_map(path)


def free_to_narrow(mapped: dict, **more) -> dict:
    """The strip pulled along x, its end at x = 0 held along x and z and about y, its edge at y = 0 a symmetry plane: nothing stops it
    narrowing as it stretches, so N = F / b holds all over it."""
    made = setup(mapped, [PULL, 0.0, 0.0])
    lower = next(e for e in mapped["walls"][0]["edges"] if abs(e["centre_mm"][1]) < 1e-6)
    made["supports"] = [{"id": "S1", "on": [{"wall": "W1", "edge": edge_at(mapped, 0.0)["id"]}], "holds": "held",
                         "freedoms": ["x", "z", "ry"]},
                        {"id": "S2", "on": [{"wall": "W1", "edge": lower["id"]}], "holds": "symmetry", "normal": "y"}]
    return made | more


def theory_ratios(criterion: str, expected: np.ndarray, f12_star: float | None = None) -> np.ndarray:
    from anisotropy_engine.failure import scaled_strength_ratios
    from anisotropy_engine.library import library_material

    return scaled_strength_ratios(criterion, library_material(MATERIAL).lamina, expected.reshape(-1, 3), f12_star)[0]


@pytest.mark.parametrize("shell", SHELLS)
def test_a_pulled_strips_largest_ply_stresses_and_first_ply_failure_are_laminate_theorys(strip, shell):
    path, mapped = strip
    solved = part_solve.solve(path, mapped, free_to_narrow(mapped), element_size_mm=5.0, shell=shell)
    wall = solved.answer["walls"][0]
    largest = wall["largest_stress"]
    expected = laminate_theory(N_per_m=(PULL / WIDTH * 1e3, 0.0, 0.0))  # (plies from side A, faces toward A then B, 3), Pa
    zero_plies = [k for k, a in enumerate(CROSS_PLY) if a == 0]
    across_plies = [k for k, a in enumerate(CROSS_PLY) if a == 90]
    assert largest["sigma1_tension"]["MPa"] * 1e6 == pytest.approx(expected[..., 0].max(), rel=1e-3)
    assert largest["sigma1_tension"]["ply"] - 1 in zero_plies and largest["sigma1_tension"]["angle_degrees"] == 0.0
    # A 90 degree ply narrows less than the 0s let it: it is pressed along its fibres and stretched across them, a 0 ply the other way.
    assert largest["sigma1_compression"]["MPa"] * 1e6 == pytest.approx(expected[..., 0].min(), rel=1e-3)
    assert largest["sigma1_compression"]["ply"] - 1 in across_plies
    assert largest["sigma2_tension"]["MPa"] * 1e6 == pytest.approx(expected[..., 1].max(), rel=1e-3)
    assert largest["sigma2_tension"]["ply"] - 1 in across_plies
    assert expected[..., 1].min() > 0 and largest["sigma2_compression"] is None  # no ply is pressed across its fibres
    assert largest["tau12"] is None  # nothing shears the plies: the solve's rounding is no stress
    for entry in (v for v in largest.values() if v is not None):
        assert entry["value_known"] and entry["at_hole_edge"] is None and entry["face"] in ("toward side A", "toward side B")

    low = wall["lowest_face"]
    theory = theory_ratios("max_stress", expected)
    assert low["strength_ratio"] == wall["lowest_strength_ratio"] == pytest.approx(theory.min(), rel=1e-3)
    assert low["ply"] - 1 in across_plies and low["mode"] == "transverse tension"
    top = PLY_MM * (len(CROSS_PLY) / 2 - low["ply"] + 1)  # the ply's face toward side A, side A's ply highest
    assert min(abs(low["height_mm"] - top), abs(low["height_mm"] - (top - PLY_MM))) <= 1e-6
    ply_middle = PLY_MM * (len(CROSS_PLY) / 2 - low["ply"] + 0.5)  # the ply's middle height, side A's ply highest
    assert (low["height_mm"] > ply_middle) == (low["face"] == "toward side A")
    assert np.array(low["stress_MPa"]) * 1e6 == pytest.approx(expected[low["ply"] - 1, 0], rel=1e-3, abs=1e-3 * expected.max())

    first = solved.answer["first_ply_failure"]
    from anisotropy_engine.library import library_material

    strengths = library_material(MATERIAL).lamina.strengths
    assert first["ratio"] == wall["lowest_strength_ratio"] and first["wall"] == "W1" and first["ply"] == wall["ply"]
    assert first["loads"] == [{"id": "L1", "is": "edge force", "force_N": [pytest.approx(PULL * first["ratio"], rel=1e-6), 0.0, 0.0]}]
    assert low["stress_MPa"][1] * 1e6 * first["ratio"] == pytest.approx(strengths.F2t, rel=1e-4)  # the face reaches its strength
    assert first["supports_moved"] == [] and first["says"].endswith("not the part's failure") and first["value_known"]


@pytest.mark.parametrize("shell", SHELLS)
def test_tsai_wu_reads_the_setups_f12_star(strip, shell):
    path, mapped = strip
    expected = laminate_theory(N_per_m=(PULL / WIDTH * 1e3, 0.0, 0.0))
    found = {}
    for f12_star in (-0.5, 0.5):
        solved = part_solve.solve(path, mapped, free_to_narrow(mapped, criterion="tsai-wu", f12_star=f12_star), element_size_mm=5.0,
                                  shell=shell)
        wall = solved.answer["walls"][0]
        assert wall["criterion"] == "tsai_wu" and wall["lowest_face"]["mode"] == "interactive"
        found[f12_star] = wall["lowest_strength_ratio"]
        assert found[f12_star] == pytest.approx(theory_ratios("tsai_wu", expected, f12_star).min(), rel=1e-3)
        assert solved.answer["first_ply_failure"]["ratio"] == found[f12_star]
    # the 90 degree plies are pressed along their fibres and stretched across them: a positive f12* raises the index of such a state
    assert found[0.5] > found[-0.5]


def test_a_setup_states_f12_star_with_tsai_wu_alone_and_strictly_between_minus_one_and_one(strip):
    _, mapped = strip
    made = free_to_narrow(mapped, criterion="tsai-wu")
    said = check_part_setup(mapped, made)
    assert said["state"] == "incomplete" and "f12_star" in said["problems"][0]["says"]
    said = check_part_setup(mapped, made | {"f12_star": -0.5})
    assert said["state"] == "ready" and said["f12_star"] == -0.5 and said["criterion"] == "tsai_wu"
    for wrong, words in (({"f12_star": 1.0}, "strictly between -1 and 1"), ({"f12_star": "half"}, "not a number"),
                         ({"criterion": "max-stress", "f12_star": -0.5}, "Tsai-Wu's interaction term")):
        with pytest.raises(Exception, match=words):
            check_part_setup(mapped, made | wrong)
    with pytest.raises(PartSolveRefused, match="f12_star"):
        part_solve.read_setup(mapped, made)


@pytest.mark.parametrize("shell", SHELLS)
def test_a_clamped_strips_largest_stresses_lie_at_its_edges_ends_and_have_no_known_value(strip, shell):
    path, mapped = strip
    solved = part_solve.solve(path, mapped, setup(mapped, [PULL, 0.0, 0.0]), element_size_mm=5.0, shell=shell)
    largest = solved.answer["walls"][0]["largest_stress"]["sigma2_tension"]
    assert largest["at_mm"][0] <= 1.5 * 5.0 and min(largest["at_mm"][1], WIDTH - largest["at_mm"][1]) <= 1.5 * 5.0
    assert largest["value_known"] is False and "support S1" in largest["why"]
    # its lowest ratio lies there too, so the load at first ply failure is the mesh's, and says so (FEA lesson: name the place)
    low, first = solved.answer["walls"][0]["lowest_face"], solved.answer["first_ply_failure"]
    assert low["value_known"] is False and first["value_known"] is False
    assert "support S1" in first["why"] and first["says"].endswith("so this load is the mesh's, not the part's")


def test_first_ply_failure_scales_every_kind_of_load_and_moving_support_and_is_a_static_answers_alone():
    loads = (part_solve.Load("L1", "pressure", ("W1",), pressure_Pa=2000.0),
             part_solve.Load("L2", "acceleration", ("W1",), acceleration=np.array([0.0, 0.0, -9.81])),
             part_solve.Load("L3", "edge moment", (("W1", "E1"),), moment_Nm=np.array([0.0, 1.5, 0.0])),
             part_solve.Load("L4", "point force", ("W1",), force_N=np.array([10.0, 0.0, 0.0]), at_m=np.zeros(3)))
    supports = (part_solve.Support("S1", (("W1", "E2"),), "clamped", moves_m=np.array([0.0, 0.0, 0.001])),
                part_solve.Support("S2", (("W1", "E3"),), "pinned"))
    walls = [{"id": "W1", "lowest_strength_ratio": 4.0, "ply": 2, "angle_degrees": 45.0, "mode": "shear"},
             {"id": "W2", "lowest_strength_ratio": 2.5, "ply": 1, "angle_degrees": 0.0, "mode": "fibre tension"},
             {"id": "W3", "lowest_strength_ratio": None}]
    stated = SimpleNamespace(analysis="static", loads=loads, supports=supports, criterion="max_stress")
    first = first_ply_failure(stated, walls)
    assert first["ratio"] == 2.5 and first["wall"] == "W2" and first["ply"] == 1 and first["mode"] == "fibre tension"
    assert first["loads"] == [{"id": "L1", "is": "pressure", "pressure_kPa": 5.0},
                              {"id": "L2", "is": "acceleration", "acceleration_m_s2": [0.0, 0.0, -24.525]},
                              {"id": "L3", "is": "edge moment", "moment_N_mm": [0.0, 3750.0, 0.0]},
                              {"id": "L4", "is": "point force", "force_N": [25.0, 0.0, 0.0]}]
    assert first["supports_moved"] == [{"id": "S1", "moves_mm": [0.0, 0.0, 2.5]}]
    assert "support movement times 2.5" in first["says"] and "maximum stress (fibre tension)" in first["says"]
    for analysis in ("frequencies", "buckling"):
        assert first_ply_failure(SimpleNamespace(**{**vars(stated), "analysis": analysis}), walls) is None
    assert first_ply_failure(stated, [walls[2]]) is None
