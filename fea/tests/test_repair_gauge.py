"""A gripped strip read as its test reads it (ADR-0196): a gauge centred on the repair, on the back or the front face, the strain
it reads and the chord modulus between two of its strains.

- The gauge's row reads a movement along the slice exactly where the movement is one the element's edge can hold, on both faces,
  and a gauge as long as the length free between the grips reads the grips' own movement.
- The chord modulus is the change of the load over the laminate's thickness between the two loads at which the gauge reads its
  two strains, each load found by solving again; CalculiX's large-rotation solve reads the same strain from its own movements.
- The bond's and the plies' runs read the same gauge at every state they hold."""

import tomllib
from pathlib import Path

import numpy as np
import pytest
import scipy.sparse.linalg as spla

from anisotropy_engine.repair import repair_from_dict
from anisotropy_fea.calculix import find_ccx
from anisotropy_fea.ply_damage import Holder
from anisotropy_fea.repair_bond import bond_report, build_bond_model, run_bond
from anisotropy_fea.repair_grips import GAUGE_CHORD, gripped_answer, twin_differences
from anisotropy_fea.repair_model import (
    build_slice_model, element_kinds, gauge_row, grip_nodes, headline, run_slice_model, slice_answer, slice_report,
)
from anisotropy_fea.repair_plies import build_plies_model

ROOT = Path(__file__).parents[2]
EXAMPLE = ROOT / "engine" / "examples" / "example-patch-repair.toml"
needs_ccx = pytest.mark.skipif(find_ccx() is None, reason="CalculiX not found: set ANISOTROPY_CCX or put ccx on PATH (docs/installation-fea-tools.md)")


def strip(gauge: float = 50.0, face: str = "back") -> dict:
    """The example repair made a strip 26 mm wide, gripped at its ends, under 100 N/mm, with a gauge as said (mm)."""
    data = tomllib.loads(EXAMPLE.read_text(encoding="utf-8"))
    data["patch"] = {"shape": "strip"}
    data["panel"] = {**data["panel"], "width": 26.0, "held": "ends", "gauge": gauge, "gauge_face": face}
    data["applied"] = {**data["applied"], "load": 100.0}
    return data


@pytest.fixture(scope="module")
def gripped():
    repair, load = repair_from_dict(strip())
    model = build_slice_model(repair, load)
    answer, solved = gripped_answer(model)
    return model, answer, solved


@pytest.mark.parametrize("face", ["back", "front"])
def test_the_gauge_reads_a_movement_its_elements_edge_can_hold_exactly(gripped, face):
    """A movement along the slice that grows with r and with r squared is one the quadratic edge holds: the gauge reads twice it
    at half its length, the middle being a plane of symmetry, to rounding."""
    model, _, _ = gripped
    row = gauge_row(model.nodes_m, model.elements, element_kinds(model.mesh), 0.05, face)
    moved = np.zeros(2 * len(model.nodes_m))
    r = model.nodes_m[:, 0]
    moved[0::2] = 1e-3 * r + 0.2 * r**2
    moved[1::2] = 7e-4 * r  # a movement through the thickness the gauge does not read
    assert float(row @ moved) == pytest.approx(2 * (1e-3 * 0.025 + 0.2 * 0.025**2), rel=1e-12)


def test_the_front_gauge_reads_the_top_of_the_repair_and_the_back_one_the_laminates_bottom(gripped):
    """Within the cover plies the front face is a cover ply's top; the back face is always the laminate's bottom."""
    model, _, _ = gripped
    kinds = element_kinds(model.mesh)
    for face, height in (("back", 0.0), ("front", float(model.nodes_m[:, 1].max()))):
        row = gauge_row(model.nodes_m, model.elements, kinds, 0.02, face)
        read = np.flatnonzero(row)[0::1] // 2
        assert np.allclose(model.nodes_m[read, 1], height, atol=1e-12), face


def test_a_gauge_as_long_as_the_free_length_reads_the_grips_movement():
    """The grip's edge moves along the load as one, so a gauge reaching almost to it on either face reads twice the grip's
    movement over its length, less the little stretch of the laminate in the last thousandth."""
    for face in ("back", "front"):
        repair, load = repair_from_dict(strip(gauge=299.7, face=face))
        model = build_slice_model(repair, load)
        answer, _ = gripped_answer(model)
        grip = grip_nodes(model.nodes_m)
        end = float(answer.results.displacement[grip[0], 0])
        assert np.allclose(answer.results.displacement[grip, 0], end, rtol=1e-12)
        assert answer.gauge["strain"] == pytest.approx(2 * end / repair.gauge_length_m, rel=2e-3), face


def test_the_chord_modulus_is_the_stress_over_the_strain_between_the_loads_at_its_two_strains(gripped):
    """Each of the two loads is where the gauge reads its strain within the search's tolerance, found by solving again; the
    modulus is the change of the load over the laminate's thickness over the change of strain. The pull straightens the
    strip, so the strain does not grow in proportion to the load: scaled from the stated load the loads would be off."""
    model, answer, solved = gripped
    gauge, repair = answer.gauge, model.repair
    row = gauge_row(model.nodes_m, model.elements, element_kinds(model.mesh), repair.gauge_length_m, repair.gauge_face)
    for load, strain in zip(gauge["loads"], GAUGE_CHORD):
        assert float(row @ solved.displacement(load)) / repair.gauge_length_m == pytest.approx(strain, rel=2e-5)
        assert abs(model.load_n_per_m * strain / gauge["strain"] / load - 1) > 1e-4
    assert (gauge["from"], gauge["to"]) == GAUGE_CHORD and gauge["thickness"] == pytest.approx(repair.thickness_m)
    assert gauge["modulus"] == pytest.approx((gauge["loads"][1] - gauge["loads"][0]) / repair.thickness_m / (GAUGE_CHORD[1] - GAUGE_CHORD[0]))
    assert float(row @ answer.results.displacement.reshape(-1)) / repair.gauge_length_m == pytest.approx(gauge["strain"], rel=1e-12)


def test_the_report_gives_the_gauge_in_the_files_units(gripped):
    _, answer, _ = gripped
    report = slice_report(answer, "mm-MPa")
    gauge = report["gauge"]
    assert gauge["length"] == pytest.approx(50.0) and gauge["face"] == "back" and gauge["modulus_unit"] == "MPa"
    assert gauge["modulus"] == pytest.approx(answer.gauge["modulus"] / 1e6) and gauge["thickness"] == pytest.approx(answer.gauge["thickness"] * 1e3)
    assert gauge["loads"] == pytest.approx([load / 1e3 for load in answer.gauge["loads"]])
    assert "its 50 mm gauge on the back face reads" in headline(report)
    assert slice_report(answer, "SI")["gauge"]["modulus_unit"] == "GPa"


@needs_ccx
def test_calculixs_large_rotation_solve_reads_the_same_strain_on_the_gauge(gripped, tmp_path):
    model, ours, _ = gripped
    twin = slice_answer(model, run_slice_model(model, tmp_path))
    apart = twin_differences(ours, twin)
    assert apart["gauge"] < 0.0025, apart


def test_the_bonds_model_reads_the_gauge_as_the_slice_does(gripped):
    """The bond whole, the bond's model (its adhesive as pairs) reads the gauge within 1 % of the slice's."""
    model, answer, _ = gripped
    built = build_bond_model(model.repair)
    bond = built.model
    _, _, spread = bond.reduction()
    matrix = spread.T @ (bond.matrix + bond.bond_forces(np.zeros(bond.size), np.zeros(len(bond.weight)))[1] + model.load_n_per_m * bond.stiffening) @ spread
    moved = spread @ spla.spsolve(matrix.tocsc(), spread.T @ (model.load_n_per_m * bond.unit_load))
    assert built.gauge_strain(moved) == pytest.approx(answer.gauge["strain"], rel=0.01)


def test_the_plies_model_reads_the_gauge_at_a_load_it_holds(gripped):
    model, answer, _ = gripped
    built = build_plies_model(model.repair)
    holder = Holder(built.model, tied=built.end)
    held = holder.hold(model.load_n_per_m, holder.begin(), solves=5)
    assert held.held and built.built.gauge_strain(held.displacement) == pytest.approx(answer.gauge["strain"], rel=0.01)


def test_the_bonds_run_reads_the_gauge_at_every_state_and_its_report_gives_the_strip_its_width():
    """Followed until it lets go, the gripped strip's bond gives the gauge's strain at every state of its curve, from no load, and at
    the load it lets go; the report states the gauge and the strip's width, so a page can give the load over the whole strip."""
    repair, _ = repair_from_dict(strip())
    answer = run_bond(repair)
    report = bond_report(answer, "mm-MPa")
    curve = report["curve"]
    assert len(curve["gauge_strain"]) == len(curve["load"]) and curve["gauge_strain"][0] == 0.0
    rising = int(np.argmax(curve["load"]))
    assert np.all(np.diff(curve["gauge_strain"][:rising + 1]) > 0)
    assert report["let_go"]["gauge_strain"] == pytest.approx(answer.let_go.gauge_strain) and answer.let_go.gauge_strain > answer.onset.gauge_strain > 0
    assert report["model"]["gauge"] == {"length": pytest.approx(50.0), "face": "back", "thickness": pytest.approx(repair.thickness_m * 1e3)}
    assert report["model"]["strip_width"] == pytest.approx(26.0)
    plain = strip()
    plain["panel"] = {key: value for key, value in plain["panel"].items() if key not in ("gauge", "gauge_face")}
    assert build_bond_model(repair_from_dict(plain)[0]).gauge is None
