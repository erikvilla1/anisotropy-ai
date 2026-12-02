"""The answer read at a free edge (ADR-0085 amendment 2): the strain at the middle of each element side on a free edge is carried from
the centroids of the column of elements behind it, so a stress that rises toward a hole is read at the hole's edge, a held, loaded or
gripped edge is read at the centroids as before, and a model whose edges carry what their centroids carry keeps its answer to the digit."""

from __future__ import annotations

import json
import math

import numpy as np
import pytest

from anisotropy_fea import fields, paths
from anisotropy_fea.abaqus_reader import read_deck
from anisotropy_fea.explain import printed
from anisotropy_fea.femodel import build_model
from anisotropy_fea.free_edges import EdgeStates, acted_on, carried_weights, sides_of
from anisotropy_fea.intake import FORM_VERSION, check_form, designation_for, read_values, spec_from_values
from anisotropy_fea.kernel import solve_deck
from anisotropy_fea.recovery import FACES, strength_ratios
from anisotropy_fea.working import given
from anisotropy_fea.write_abaqus import write_abaqus

UNITS = "mm-MPa"


def no_edges(deck, solution) -> EdgeStates:
    """No free-edge point: the answer as it was read before amendment 2, at the element centroids alone."""
    return EdgeStates(element=np.zeros(0, dtype=int), xy=np.zeros((0, 2)), strain=np.zeros((0, 3)), curvature=None, strain_12=[], stress_12=[])


def plate(tmp_path, values: dict):
    """A plate set up as the workspace sets one up, as a deck and its solve."""
    path = tmp_path / "values.json"
    path.write_text(json.dumps(values), encoding="utf-8")
    checked = check_form(read_values(path))
    spec = spec_from_values(checked, designation_for(checked, tmp_path / "none"), "values.json")
    deck_path = tmp_path / "plate.inp"
    deck_path.write_text(write_abaqus(build_model(spec)), encoding="utf-8")
    deck = read_deck(deck_path, spec.units)
    return deck, solve_deck(deck)


# ---------------------------------------------------------------------------------------------------------------- the carried value

@pytest.mark.parametrize("depths", [[0.5, 1.5, 2.5], [0.3, 1.1, 2.6], [1.0, 2.0]])
def test_the_weights_carry_a_polynomial_of_one_degree_less_than_their_number_to_the_side_exactly(depths):
    """A constant is carried unchanged, a straight line to its value at the side, and through three depths a parabola too."""
    d = np.asarray(depths)
    w = carried_weights(d)
    assert w.sum() == pytest.approx(1.0, abs=1e-12)
    assert w @ (2.0 - 3.0 * d) == pytest.approx(2.0, abs=1e-12)
    if len(d) == 3:
        assert w @ (2.0 - 3.0 * d + 0.5 * d**2) == pytest.approx(2.0, abs=1e-12)


@pytest.mark.parametrize("depths", [[0.0, 1.0, 2.0], [1.0, 1.0, 2.0], [2.0, 1.0, 3.0], [-0.5, 1.0], [1.0]])
def test_depths_that_do_not_rise_from_above_zero_carry_nothing(depths):
    assert carried_weights(np.asarray(depths)) is None


def test_each_side_is_named_once_with_the_elements_that_hold_it():
    """Four quadrilaterals in a square: the four inner sides are held by two elements, the eight outer ones by one."""
    quads = np.array([[0, 1, 4, 3], [1, 2, 5, 4], [3, 4, 7, 6], [4, 5, 8, 7]])
    sides = sides_of(quads)
    assert len(sides) == 12
    assert sorted(len(pairs) for pairs in sides.values()) == [1] * 8 + [2] * 4
    assert sides[(1, 4)] == [(0, 1), (1, 3)] and sides[(0, 1)] == [(0, 0)]


# ---------------------------------------------------------------------------------------------------------------- a hole: Kirsch's plate

KIRSCH = {"form_version": FORM_VERSION, "units": "mm-MPa", "filled_by": "a test", "date": "2026-12-02", "test": "plate", "material_code": "AL",
          "layup_code": "L1", "size_from": "a test", "standard": "none", "length": 360.0, "width": 120.0, "hole_diameter": 6.0, "tab_length": 0.0,
          "angles": [0], "symmetric": "no", "ply_thickness": 2.0, "own_name": "Aluminium", "own_E1": 70000.0, "own_E2": 70000.0,
          "own_G12": 26315.7895, "own_nu12": 0.33, "own_source": "a handbook", "G13": 26315.7895, "G23": 26315.7895,
          "own_F1t": 400.0, "own_F1c": 400.0, "own_F2t": 400.0, "own_F2c": 400.0, "own_F6": 230.0, "criteria": "maximum stress",
          "supports": [{"region": "Edge-Bottom", "dofs": [1, 2, 3], "value": 0.0}],
          "loads": [{"region": "Edge-Top", "dof": 2, "total": 100.0 * 120.0 * 2.0}], "regions": [], "element_size": 2.0}
KIRSCH_R = 400.0 / (3.0 * 100.0)  # the strength over Kirsch's 3 S at the hole's edge, beside the hole across the pull


def test_kirschs_plate_is_answered_at_the_holes_edge_within_one_percent_of_the_closed_form(tmp_path):
    """The public plate of ADR-0030 amendment 10 (120 by 360 mm, a 6 mm hole, one isotropic ply, 100 MPa far off, maximum stress with a
    strength of 400 MPa) on the product's default 2 mm elements and its own hole rows. Read at the centroids alone its R was 1.4159, 6.2 %
    past Kirsch's 1.3333 and so unconservative, at the first ring's centroid 2.3 % of the radius in from the edge. Read at the hole's
    edge, from the strain carried there, it is 1.3431, 0.7 % past it."""
    deck, solution = plate(tmp_path, KIRSCH)
    centroids = strength_ratios(solution, "max_stress")
    assert centroids.factor == pytest.approx(1.4159, abs=5e-5)
    first = fields.field_data(deck, solution, UNITS)["summary"]["fpf"]["max_stress"]
    assert first["factor"] == pytest.approx(1.3431, abs=5e-5) and abs(first["factor"] / KIRSCH_R - 1.0) < 0.01
    assert first["edge_point"] is not None and not first["touches_held"] and not first["at_held_corner"]
    r = math.dist(first["xy"], [60.0, 180.0])
    assert 2.99 < r <= 3.0  # the middle of an element side on the hole's edge, a chord's sag inside the circle
    assert math.degrees(math.asin(abs(first["xy"][1] - 180.0) / r)) < 5.0  # beside the hole, within 5 degrees of the diameter across the pull


# ---------------------------------------------------------------------------------------------------------------- no hole: unchanged

@pytest.fixture(scope="module", params=["d3039-im7-8552", "compression-im7-8552"])
def coupon(request):
    """A public coupon with no hole, between two grips, from its committed deck."""
    deck = read_deck(paths.deck_path(paths.spec_path(request.param), "abaqus"), UNITS)
    return deck, solve_deck(deck)


def answer(summary: dict) -> dict:
    return {key: summary.get(key) for key in ("fpf", "fpf_gauge", "earliest", "earliest_gauge", "verdict", "working")}


def test_a_coupon_without_a_hole_keeps_its_answer_to_the_digit(coupon, monkeypatch):
    """Its free edges carry what their centroids carry, so the first ply to fail, the factor, the place and the working are the ones the
    centroids gave, over the gauge section and over the whole model, the clamped edge of a grip and the corner where a tab line meets a
    free edge included."""
    deck, solution = coupon
    assert fields.answer_edges(deck, solution).count > 0  # it has free-edge points: the reading is made, and it changes nothing
    after = answer(fields.field_data(deck, solution, UNITS)["summary"])
    monkeypatch.setattr(fields, "answer_edges", no_edges)
    before = answer(fields.field_data(deck, solution, UNITS)["summary"])
    for table in ("fpf", "fpf_gauge"):
        for entry in after[table].values():
            assert entry.pop("edge_point") is None
        for entry in before[table].values():
            entry.pop("edge_point")
    assert after == before


def test_no_point_is_read_beside_a_support_a_load_or_a_grip(coupon):
    """Where a held or loaded edge meets a free one the stress has no finite value: no point is read on an element that has a node a
    support, load or coupling acts on, or that shares a node with such an element, nor on or beside an element clamped inside a grip."""
    deck, solution = coupon
    edges = fields.answer_edges(deck, solution)
    corners = np.asarray(solution.mesh.connectivity)[:, :4]
    held = acted_on(deck, solution)
    gripped = fields.held_in_grips(deck, solution)
    beside = {n for quad in corners.tolist() if held & set(quad) for n in quad}
    beside |= {n for e in np.flatnonzero(gripped).tolist() for n in corners[e].tolist()}
    assert held and gripped.any()
    for e in edges.element.tolist():
        assert not gripped[e] and not beside & set(corners[e].tolist())


# ---------------------------------------------------------------------------------------------------------------- the working

HOLED = {"form_version": FORM_VERSION, "test": "plate", "library": "im7-8552",
         "angles": [45, 0, -45, 90], "symmetric": "yes", "length": 200, "width": 100, "hole_diameter": 20, "units": "mm-MPa",
         "filled_by": "a test", "date": "2026-12-02", "size_from": "a test", "element_size": 5, "G13": 4688.43, "G23": 2987.73,
         "criteria": "all", "supports": [{"region": "Edge-Bottom", "dofs": [1, 2, 3, 4, 5, 6]}],
         "loads": [{"region": "Edge-Top", "dof": 2, "total": 40000}]}


def test_the_working_of_an_answer_at_a_hole_starts_from_the_strain_carried_to_its_edge(tmp_path):
    """The working (ADR-0103) of a first failure read at a free edge starts from the strain carried there, says so, and the stress it
    gives is the edge point's own: the chain closes on the factor the answer gives."""
    deck, solution = plate(tmp_path, HOLED)
    summary = fields.field_data(deck, solution, UNITS)["summary"]
    edges = fields.answer_edges(deck, solution)
    worked = summary["working"]["criteria"]
    assert worked
    for criterion, chain in worked.items():
        entry = summary["fpf"][criterion]
        point, k = entry["edge_point"], entry["ply"] - 1
        assert point is not None and edges.element[point] == entry["element"]
        strain, stress = np.asarray(edges.strain_12[point][k]), np.asarray(edges.stress_12[point][k])
        if entry["face"] is not None:
            strain, stress = strain[FACES.index(entry["face"])], stress[FACES.index(entry["face"])]
        first = chain["steps"][0]
        assert "carried to the free edge" in first["text"] and "probe table" not in first["text"]
        assert [row["value"] for row in first["given"]] == [given(strain[0]), given(strain[1]), given(strain[2])]
        results = {e["result"]["symbol"]: e["result"]["value"] for e in chain["steps"][1]["equations"] if e["result"]}
        assert results[r"\sigma_1"] == printed(stress[0] / 1e6) and results[r"\sigma_2"] == printed(stress[1] / 1e6)  # MPa
        assert chain["factor"] == printed(entry["factor"])
