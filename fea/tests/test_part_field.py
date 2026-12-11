"""A part's result field (ADR-0223): each element's strength used, each node's displacement and mode 1's shape, written beside the
part-result on the mesh the answer came from. The field's largest values are the answer's own, at the answer's element and node, so the
page's labels (which quote the answer) and its colours (which come from the field) agree; a quantity that would not agree is left out
with its reason. The strip is the one the solve's own tests draw (`test_part_solve.py`); the tests skip when Gmsh is missing.
"""

from __future__ import annotations

import json
from dataclasses import replace

import numpy as np
import pytest
from test_part_buckling import pressed
from test_part_modes import strip  # noqa: F401  (the module's strip, made once)
from test_part_solve import CROSS_PLY, clamped, needs_ccx, needs_gmsh, part, parts, pulled, setup  # noqa: F401  parts is the fixture

from anisotropy_fea import part_solve
from anisotropy_fea.part_field import FILE, SCHEMA, read_array, result_field, shows, write_field


def bent_strip() -> dict:
    return setup(["W1"], CROSS_PLY, clamped(("W1", "E4")), pulled((0, 0, 1), ("W1", "E2")))


@pytest.fixture(scope="module")
def bent(parts):  # noqa: F811  the fixture, by name
    path, mapped = part(parts, "strip")
    return part_solve.solve(path, mapped, bent_strip(), element_size_mm=5.0)


@needs_gmsh
def test_each_elements_strength_used_peaks_at_the_answers_lowest_ratio_in_the_answers_ply_and_face(bent):
    field, answer = result_field(bent), bent.answer
    assert field["schema"] == SCHEMA and field["analysis"] == "static" and field["left_out"] == [] and field["mode"] is None
    mesh = field["mesh"]
    nodes, elements = read_array(mesh["nodes_mm"]), read_array(mesh["elements"])
    assert elements.shape == (answer["mesh"]["elements"], 4) and nodes.shape[1] == 3
    assert mesh["element"] == answer["mesh"]["element"] and mesh["walls"] == ["W1"]
    assert np.array_equal(elements, bent.model.mesh.elements[:, :4])  # element k is element k + 1 of the Abaqus and Ansys files
    wall = answer["walls"][0]
    used = field["strength_used"]
    percent = read_array(used["percent"])
    assert used["lowest_ratio"] == wall["lowest_strength_ratio"] and used["largest_percent"] == pytest.approx(100 / wall["lowest_strength_ratio"])
    assert float(np.nanmax(percent)) == pytest.approx(used["largest_percent"], rel=1e-5)  # the colours' top is the label's number
    at = used["element"]
    assert percent[at] == np.nanmax(percent) and used["wall"] == "W1" and used["criterion"] == wall["criterion"]  # first of any tie
    face = wall["lowest_face"]
    assert int(read_array(used["ply"])[at]) == face["ply"] and float(read_array(used["angle_degrees"])[at]) == face["angle_degrees"]
    assert bool(read_array(used["toward_side_a"])[at]) == (face["face"] == "toward side A")
    corners = nodes[elements[at]]  # the answer's point lies on the element the field names
    assert np.all(corners[:, :2].min(axis=0) - 1e-6 <= np.array(wall["at_mm"][:2]))
    assert np.all(np.array(wall["at_mm"][:2]) <= corners[:, :2].max(axis=0) + 1e-6)
    assert np.all((0 <= percent) & (percent <= used["largest_percent"] * (1 + 1e-6)))


@needs_gmsh
def test_each_nodes_displacement_peaks_at_the_answers_largest_where_the_answer_says(bent):
    field, answer = result_field(bent), bent.answer
    moved = field["displacement"]
    mm = read_array(moved["mm"])
    nodes = read_array(field["mesh"]["nodes_mm"])
    assert mm.shape == nodes.shape and moved["largest_mm"] == answer["displacement"]["largest_mm"]
    size = np.linalg.norm(mm, axis=1)
    assert float(size.max()) == pytest.approx(moved["largest_mm"], rel=1e-5) and size[moved["node"]] == size.max()
    assert nodes[moved["node"]] == pytest.approx(answer["displacement"]["at_mm"], abs=1e-3)
    assert mm[moved["node"]] == pytest.approx(answer["displacement"]["vector_mm"], abs=1e-5)


@needs_gmsh
def test_a_quantity_that_would_not_give_the_answers_number_is_left_out_with_its_reason(bent):
    answer = json.loads(json.dumps(bent.answer))
    answer["walls"][0]["lowest_strength_ratio"] *= 1.01
    answer["displacement"]["largest_mm"] *= 1.01
    field = result_field(replace(bent, answer=answer))
    assert field["strength_used"] is None and field["displacement"] is None
    assert field["left_out"] == ["the elements' strength ratios do not give the answer's lowest, so they are not drawn",
                                 "the corner nodes' displacements do not give the answer's largest, so they are not drawn"]
    assert field["mesh"]["elements"] == result_field(bent)["mesh"]["elements"]  # the part is still drawn


@needs_gmsh
def test_the_field_is_written_whole_as_plain_json_and_reads_back_as_solved(bent, tmp_path):
    path = write_field(bent, tmp_path / "model")
    assert path.name == FILE and not (tmp_path / "model" / (FILE + ".draft")).exists()
    written = json.loads(path.read_text(encoding="utf-8"))
    field = result_field(bent)
    assert written == json.loads(json.dumps(field))
    assert np.array_equal(read_array(written["mesh"]["elements"]), bent.model.mesh.elements[:, :4])
    assert read_array(written["mesh"]["nodes_mm"]).dtype == np.float32


def test_the_field_says_which_case_or_swept_value_it_shows_as_the_answer_does():
    assert shows({"governing_case": "Landing"}) == {"load_case": "Landing"}
    assert shows({"cases": {"what": "thickness", "unit": "mm", "values": [2.0, 2.5]}}) == {"swept": "thickness", "value": 2.0, "unit": "mm"}
    assert shows({"walls": []}) is None


@needs_gmsh
def test_a_buckling_solves_field_holds_mode_1_with_the_answers_factor_largest_where_the_answer_says_it_moves_most(strip):  # noqa: F811
    path, mapped = strip
    solved = part_solve.solve(path, mapped, pressed(mapped, 10.0, modes=2), element_size_mm=5.0)
    field, buckling = result_field(solved), solved.answer["buckling"]
    assert field["analysis"] == "buckling"
    first = field["mode"]
    assert first["kind"] == "buckling" and first["number"] == 1 and first["factor"] == buckling["lowest_factor"] and first["hz"] is None
    shape = read_array(first["shape"])
    nodes = read_array(field["mesh"]["nodes_mm"])
    size = np.linalg.norm(shape, axis=1)
    assert shape.shape == nodes.shape and float(size.max()) == pytest.approx(1.0) and size[first["node"]] == size.max()
    assert nodes[first["node"]][0] == pytest.approx(buckling["modes"][0]["moves_most"]["at_mm"][0])
    assert field["strength_used"] is not None and field["displacement"] is not None  # the static answer the factors are read on


@needs_gmsh
@needs_ccx
def test_on_calculixs_shell_each_quantity_gives_the_answers_number_or_is_left_out_with_its_reason(parts):  # noqa: F811
    path, mapped = part(parts, "strip")
    solved = part_solve.solve(path, mapped, bent_strip(), element_size_mm=5.0, shell="calculix")
    field = result_field(solved)
    used, moved = field["strength_used"], field["displacement"]
    reasons = set(field["left_out"])
    if used is None:
        assert "the elements' strength ratios do not give the answer's lowest, so they are not drawn" in reasons
    else:
        assert float(np.nanmax(read_array(used["percent"]))) == pytest.approx(used["largest_percent"], rel=1e-5)
    if moved is None:  # the answer's largest may lie at a middle node of CalculiX's eight-node shells, which the field does not hold
        assert "the corner nodes' displacements do not give the answer's largest, so they are not drawn" in reasons
    else:
        assert float(np.linalg.norm(read_array(moved["mm"]), axis=1).max()) == pytest.approx(moved["largest_mm"], rel=1e-5)
