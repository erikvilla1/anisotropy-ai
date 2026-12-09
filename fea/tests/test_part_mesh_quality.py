"""How well a part's elements are shaped (ADR-0190, slice F2c of the FEA agent): corner angles and side ratios measured on elements of
known shape, the limits that flag one, which wall's lowest strength ratio lies beside a flagged one, and the sentence. The real
solves' measures are held in `test_part_standing.py` (the strip) and here (the skin panel with its rings)."""

from __future__ import annotations

import math

import numpy as np
import pytest


from anisotropy_fea.calculix import find_ccx
from anisotropy_fea.part_mesh_quality import ASPECT_RATIO_MOST, CORNER_ANGLE_LEAST, CORNER_ANGLE_MOST, measures, mesh_quality
from anisotropy_fea.mesher import gmsh_available


def quads(*corner_sets) -> tuple[np.ndarray, np.ndarray]:
    """Nodes and eight-node elements (S8R order) from each element's four corners, its midsides at the middle of its sides."""
    nodes, elements = [], []
    for corners in corner_sets:
        c = [np.asarray(p, dtype=float) for p in corners]
        start = len(nodes)
        nodes.extend(c + [(c[k] + c[(k + 1) % 4]) / 2 for k in range(4)])
        elements.append(list(range(start, start + 8)))
    return np.array(nodes), np.array(elements)


SQUARE = ((0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0))


def test_a_square_has_right_corners_and_equal_sides_and_a_long_strip_or_a_flattened_rhombus_is_flagged():
    a = math.radians(8.0)
    nodes, elements = quads(SQUARE, ((0, 0, 0), (20, 0, 0), (20, 1, 0), (0, 1, 0)),
                            ((0, 0, 0), (1, 0, 0), (1 + math.cos(a), math.sin(a), 0), (math.cos(a), math.sin(a), 0)))
    m = measures(nodes, elements)
    assert m["least_angle"] == pytest.approx([90, 90, 8]) and m["most_angle"] == pytest.approx([90, 90, 172])
    assert m["aspect"] == pytest.approx([1, 20, 1]) and m["longest"] == pytest.approx([1, 20, 1])
    q = mesh_quality(nodes, elements, np.array(["W1", "W1", "W2"], dtype=object), {"W1": None, "W2": None})
    assert q["poor"] == 2 and q["poor_on"] == {"W1": 1, "W2": 1} and q["beside_lowest"] == []
    assert q["corner_angle_degrees"] == {"least": 8.0, "least_wall": "W2", "most": 172.0, "most_wall": "W2"}
    assert q["aspect_ratio"] == {"most": 20.0, "wall": "W1", "at_mm": [10.0, 0.5, 0.0]}
    assert (ASPECT_RATIO_MOST, CORNER_ANGLE_LEAST, CORNER_ANGLE_MOST) == (10.0, 10.0, 160.0)


def test_an_element_is_measured_as_it_lies_turned_or_folded_out_of_its_plane():
    """The angles are taken in three dimensions: a square turned anywhere stays square, and one with a corner lifted out of its plane
    (a shell's element on a curved wall) has that corner measured along its sides as they lie: the sides from the lifted corner meet
    at 90 degrees, the corner across from it closes to acos(0.25 / 1.25)."""
    turn = np.array([[0.36, 0.48, -0.8], [-0.8, 0.6, 0.0], [0.48, 0.64, 0.6]])  # a rotation
    nodes, elements = quads(SQUARE)
    turned = measures(nodes @ turn.T, elements)
    assert turned["least_angle"] == pytest.approx([90]) and turned["most_angle"] == pytest.approx([90])
    folded = measures(*quads(((0, 0, 0), (1, 0, 0), (1, 1, 0.5), (0, 1, 0))))
    assert folded["least_angle"][0] == pytest.approx(math.degrees(math.acos(0.2))) and folded["most_angle"][0] == pytest.approx(90)
    assert folded["aspect"][0] == pytest.approx(math.sqrt(1.25))


def test_a_wall_whose_lowest_strength_ratio_lies_in_or_beside_a_flagged_element_is_named_and_one_further_off_is_not():
    nodes, elements = quads(((0, 0, 0), (20, 0, 0), (20, 1, 0), (0, 1, 0)))
    walls = np.array(["W1"], dtype=object)
    assert mesh_quality(nodes, elements, walls, {"W1": [10.0, 0.5, 0.0]})["beside_lowest"] == ["W1"]
    assert mesh_quality(nodes, elements, walls, {"W1": [10.0, 25.0, 0.0]})["beside_lowest"] == ["W1"]  # within 1.5 longest sides
    assert mesh_quality(nodes, elements, walls, {"W1": [10.0, 40.0, 0.0]})["beside_lowest"] == []


def test_the_sentence_says_a_well_shaped_mesh_in_one_line_and_a_flagged_one_with_where():
    nodes, elements = quads(SQUARE)
    assert mesh_quality(nodes, elements, np.array(["W1"], dtype=object), {})["says"] == (
        "All 1 elements are well shaped: corners between 90 and 90 degrees, sides at most 1 to 1")
    nodes, elements = quads(SQUARE, ((0, 0, 0), (20, 0, 0), (20, 1, 0), (0, 1, 0)))
    q = mesh_quality(nodes, elements, np.array(["W1", "W2"], dtype=object), {"W2": [10.0, 0.5, 0.0]})
    assert q["says"] == ("1 of the 2 elements is badly shaped (a corner under 10 or over 160 degrees, or sides past 10 to 1): 1 on W2; "
                         "one lies beside the lowest strength ratio of W2; the worst have corners between 90 and 90 degrees, sides at "
                         "most 20 to 1")


@pytest.mark.skipif(gmsh_available() is None or find_ccx() is None, reason="needs Gmsh and CalculiX")
def test_the_skin_panels_mesh_with_its_rings_is_well_shaped_and_its_result_says_so(tmp_path):
    """The skin panel, clamped at x = 0 and pulled 2000 N, on the solve's own 2.8 mm with 64 elements round each hole: the rings and
    the grading round them bend the quadrilaterals to between about 49 and 135 degrees and stretch them to under 3 to 1, inside every
    limit, and the part-result carries the measure for all its elements."""
    from part_library import skin_panel_surface
    from test_plate_step import Drawn

    from anisotropy_fea.part_map import read_part_map
    from anisotropy_fea.part_solve import solve_part

    path = Drawn(tmp_path).write(skin_panel_surface, "panel.step")
    mapped = read_part_map(path)
    edges = sorted(mapped["walls"][0]["edges"], key=lambda edge: edge["centre_mm"][0])
    stated = {"schema": "anisotropy.part-setup.v1",
              "regions": [{"id": "R1", "walls": ["W1"], "zero_degrees": [1, 0, 0],
                           "plies": [{"material": "im7-8552", "angle_degrees": a, "thickness_mm": 0.18288} for a in [0, 90, 0, 90, 90, 0, 90, 0]]}],
              "supports": [{"id": "S1", "on": [{"wall": "W1", "edge": edges[0]["id"]}], "holds": "clamped"}],
              "loads": [{"id": "L1", "is": "edge force", "on": [{"wall": "W1", "edge": edges[-1]["id"]}], "force_N": [2000.0, 0.0, 0.0]}]}
    answer = solve_part(path, mapped, stated, workdir=tmp_path / "run")
    q = answer["mesh"]["quality"]
    assert q["elements"] == answer["mesh"]["elements"] and q["poor"] == 0 and q["beside_lowest"] == []
    assert 40 < q["corner_angle_degrees"]["least"] < 60 and 120 < q["corner_angle_degrees"]["most"] < 140 and q["aspect_ratio"]["most"] < 3
    assert q["says"].startswith(f"All {q['elements']:,} elements are well shaped: corners between")
