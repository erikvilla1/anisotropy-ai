"""A strip gripped at its ends and free to bend between them (ADR-0195): our own plane elements stiffened by the pull, held to a
closed form and to CalculiX's large-rotation solve of the same model.

- The stiffening alone: a cantilever pulled along its length and pushed across it at its tip bends as the tie rod's closed
  form says (Timoshenko and Gere's beam-column in tension), worked here without the package.
- The gripped slice of the example repair made a strip: ours against CalculiX following the strip's turns, its forces adding
  up to the load, its three limit loads where their stresses reach their strengths.
- The bond followed to failure and the plies carried to failure hold the strip the same way.
- The rules: only a strip is gripped, only pulled, and solved as the repair says it is held."""

import json
import math
import tomllib
from pathlib import Path

import numpy as np
import pytest
import scipy.sparse as sp

from anisotropy_engine.repair import RepairError, repair_from_dict
from anisotropy_fea.bond_solver import rectangle, simpson_weights, solid_stiffness, stress_stiffness, turning_stiffness
from anisotropy_fea.calculix import find_ccx
from anisotropy_fea.ply_damage import Holder
from anisotropy_fea.repair_bond import build_bond_model, run_bond
from anisotropy_fea.repair_files import abaqus_file, ansys_file
from anisotropy_fea.repair_files import main as files_main
from anisotropy_fea.repair_grips import gripped_answer, gripped_slice, twin_differences
from anisotropy_fea.repair_plies import build_plies_model
from anisotropy_fea.repair_model import SliceModelError, build_slice_model, grip_nodes, main, run_slice_model, slice_answer, slice_report

ROOT = Path(__file__).parents[2]
EXAMPLE = ROOT / "engine" / "examples" / "example-patch-repair.toml"
needs_ccx = pytest.mark.skipif(find_ccx() is None, reason="CalculiX not found: set ANISOTROPY_CCX or put ccx on PATH (docs/installation-fea-tools.md)")


def strip(held: str = "ends", load: float | None = 100.0) -> dict:
    """The example repair made a strip 26 mm wide, as a coupon is, held as said."""
    data = tomllib.loads(EXAMPLE.read_text(encoding="utf-8"))
    data["patch"] = {"shape": "strip"}
    data["panel"] = {**data["panel"], "width": 26.0, "held": held}
    if load is not None:
        data["applied"] = {**data["applied"], "load": load}
    return data


@pytest.fixture(scope="module")
def gripped():
    repair, load = repair_from_dict(strip())
    model = build_slice_model(repair, load)
    answer, solved = gripped_answer(model)
    return model, answer, solved


# ---------------------------------------------------------------- the stiffening, against a closed form

@pytest.mark.parametrize("stiffening", [stress_stiffness, turning_stiffness], ids=["whole", "turning alone"])
@pytest.mark.parametrize("k_l", [0.0, 1.5, 3.0])
def test_a_pulled_cantilever_bends_at_its_tip_as_the_tie_rods_closed_form(k_l, stiffening):
    """A cantilever of length L and bending stiffness EI, pulled by P and pushed across at its tip by Q, bends at the tip by

        Q / (P k) (k L - tanh k L),  k = sqrt(P / EI),

    and by Q L^3 / (3 EI) unpulled (the beam-column in tension; Timoshenko and Gere, Theory of Elastic Stability, the beam
    under a lateral load and an axial force). The plane elements carry the pull as a stress along the strip in every element,
    the initial-stress matrix of `stress_stiffness` or its turning part alone (`turning_stiffness`, ADR-0195 amendment 1);
    within 1 %, the rest being shear through the strip's thickness."""
    modulus, length, thick, push = 70e9, 0.2, 0.004, 10.0
    bending = modulus * thick**3 / 12
    pull = (k_l / length) ** 2 * bending
    nodes, elements, ids = rectangle(np.linspace(0.0, length, 81), np.linspace(0.0, thick, 5))
    plane = np.tile(np.diag([modulus, modulus, modulus / 2]), (len(elements), 1, 1))  # Poisson's ratio 0: plane strain is plane stress
    matrix = solid_stiffness(nodes, elements, plane)
    if pull:
        matrix = matrix + stiffening(nodes, elements, [np.tile([pull / thick, 0.0, 0.0], (len(elements), 1))] * 4)
    held = ids[0][ids[0] >= 0]
    tip = ids[-1][ids[-1] >= 0]
    load = np.zeros(2 * len(nodes))
    load[2 * tip + 1] = push * simpson_weights(np.diff(np.linspace(0.0, thick, 5))) / thick
    free = np.setdiff1d(np.arange(2 * len(nodes)), np.concatenate([2 * held, 2 * held + 1]))
    import scipy.sparse.linalg as spla

    moved = np.zeros(2 * len(nodes))
    moved[free] = spla.spsolve(matrix[free][:, free].tocsc(), load[free])
    ours = float(moved[2 * tip + 1].mean())
    want = push * length**3 / (3 * bending) if not pull else push / (pull * k_l / length) * (k_l - math.tanh(k_l))
    assert ours == pytest.approx(want, rel=0.01)


def test_the_turning_part_resists_a_turn_as_the_whole_does_and_puts_no_force_along_the_pull():
    """ADR-0195 amendment 1: turned a little as one, a pulled strip is resisted alike by the initial-stress matrix and by its
    turning part, in the forces across it. Stretched, the whole matrix answers with a force along the pull, the pull's own
    times the stretch: a stiffness the plies never had, which a broken ply would keep. The turning part answers with none."""
    nodes, elements, _ = rectangle(np.linspace(0.0, 0.05, 21), np.linspace(0.0, 0.004, 5))
    stress = [np.tile([80e6, 0.0, 0.0], (len(elements), 1))] * 4
    whole, turning = stress_stiffness(nodes, elements, stress), turning_stiffness(nodes, elements, stress)
    turned, stretched = np.zeros(2 * len(nodes)), np.zeros(2 * len(nodes))
    turned[1::2] = 1e-3 * nodes[:, 0]
    stretched[0::2] = 1e-3 * nodes[:, 0]
    assert np.allclose(turning @ turned, whole @ turned, rtol=1e-12, atol=1e-9)
    end = nodes[:, 0] > 0.05 - 1e-9
    assert float((turning @ turned)[1::2][end].sum()) == pytest.approx(80e6 * 0.004 * 1e-3, rel=1e-9)  # the pull times the turn
    assert float((whole @ stretched)[0::2][end].sum()) == pytest.approx(80e6 * 0.004 * 1e-3, rel=1e-9)
    assert np.abs(turning @ stretched).max() == 0.0 and abs(turning - turning.T).max() < 1e-6 * abs(turning).max()


# ---------------------------------------------------------------- the gripped slice

@needs_ccx
def test_the_gripped_example_is_calculixs_large_rotation_solve_within_a_quarter_of_a_percent(gripped, tmp_path):
    """ADR-0195's evidence: the largest bondline shear, the largest peel and the middle's movement within 0.25 % of CalculiX's
    solve following the strip's turns, its Cauchy stress turned back by the printed movements; both answers' forces add up to
    the load at every station, read with the stress turned with the element."""
    model, ours, _ = gripped
    twin = slice_answer(model, run_slice_model(model, tmp_path))
    apart = twin_differences(ours, twin)
    assert max(apart.values()) < 0.0025, apart
    assert ours.equilibrium_error < 1e-9 and twin.equilibrium_error < 1e-6
    assert ours.far_field_error < 1e-3 and twin.far_field_error < 1e-3
    assert ours.deflection_m == pytest.approx(-0.0975e-3, rel=0.01)  # away from the cover plies' side
    deck = (tmp_path / "repair-slice.inp").read_text(encoding="utf-8")
    assert "*STEP, NLGEOM" in deck and "*EQUATION" in deck and "*CLOAD" in deck and "BOTTOM" not in deck


def test_gripped_the_strip_bends_a_tenth_of_what_a_linear_solve_says_and_its_shear_is_a_little_above_the_flat_ones(gripped):
    """Without the stiffening the strip bends some ten times further (0.93 mm against 0.098 mm); held flat it does not bend, and its bondline is a few
    percent less sheared on the example (11.61 MPa in CalculiX's flat slice, ADR-0195)."""
    model, answer, solved = gripped
    linear = solved.spread @ __import__("scipy.sparse.linalg", fromlist=["spsolve"]).spsolve(solved.matrix, solved.unit)
    middle = np.flatnonzero(model.nodes_m[:, 0] < 1e-12)
    bottom = middle[np.argmin(model.nodes_m[middle, 1])]
    assert abs(linear[2 * bottom + 1]) > 8 * abs(answer.deflection_m)
    assert 11.8e6 < abs(answer.peak_shear.value_pa) < 12.1e6


def test_each_limit_load_is_where_its_stress_reaches_its_strength(gripped):
    """The answer does not grow with the load, so each limit load is found by solving again: there the stress is its strength
    within 1e-4; scaled from the stated load it would be off by a few tenths of a percent."""
    model, answer, solved = gripped
    adhesive = model.repair.adhesive
    at = slice_answer(*solved.results(answer.elastic_limit_load))
    assert abs(at.peak_shear.value_pa) == pytest.approx(adhesive.shear_strength_pa, rel=1e-4)
    at = slice_answer(*solved.results(answer.peel_limit_load))
    assert at.peak_peel.value_pa == pytest.approx(adhesive.peel_strength_pa, rel=1e-4)
    at = slice_answer(*solved.results(answer.first_ply_load))
    assert min(ply.ratio for ply in at.plies if ply.ratio is not None) == pytest.approx(1.0, abs=1e-4)
    scaled = model.load_n_per_m * adhesive.shear_strength_pa / abs(answer.peak_shear.value_pa)
    assert 1e-3 < abs(scaled / answer.elastic_limit_load - 1) < 0.05
    assert answer.first == ("adhesive", answer.elastic_limit_load)


def test_the_report_says_the_strip_is_gripped_and_how_far_it_bends(gripped):
    model, answer, _ = gripped
    report = slice_report(answer, "mm-MPa")
    assert report["model"]["hold"] == "ends" and report["model"]["solver"].startswith("anisotropy_fea")
    assert report["deflection"] == pytest.approx(answer.deflection_m * 1e3)
    assert "twin" not in report
    flat = slice_report(answer, "mm-MPa", {"peak_shear": 0.001, "peak_peel": 0.002, "deflection": 0.001, "solver": "CalculiX", "seconds": 1.0})
    assert flat["twin"]["peak_peel"] == 0.002


@needs_ccx
def test_the_command_solves_a_gripped_strip_with_its_twin_and_keeps_the_report(tmp_path, capsys):
    stated = tmp_path / "strip.json"
    stated.write_text(json.dumps(strip()), encoding="utf-8")
    assert main([str(stated), "--out", str(tmp_path / "out"), "--twin"]) == 0
    printed = capsys.readouterr().out
    assert "Gripped at its ends and free to bend between them" in printed and "following the turns" in printed
    report = json.loads((tmp_path / "out" / "repair-solve.json").read_text(encoding="utf-8"))
    assert max(report["twin"][key] for key in ("peak_shear", "peak_peel", "deflection")) < 0.0025
    assert "gripped at its ends, it bends" in report["headline"]
    assert (tmp_path / "out" / "repair-slice.inp").exists()


def test_only_a_strip_pulled_is_gripped_and_it_is_solved_as_the_repair_says():
    data = strip()
    data["patch"] = {}
    with pytest.raises(RepairError, match="Only a strip can be gripped"):
        repair_from_dict(data)
    repair, load = repair_from_dict(strip())
    with pytest.raises(SliceModelError, match="pulled, not pressed"):
        build_slice_model(repair, -load)
    with pytest.raises(SliceModelError, match="the hold must be the repair's own"):
        build_slice_model(repair, load, hold="bottom")
    flat, _ = repair_from_dict(strip("flat"))
    with pytest.raises(SliceModelError, match="the hold must be the repair's own"):
        build_slice_model(flat, load, hold="ends")
    with pytest.raises(SliceModelError, match="Only a strip gripped"):
        gripped_slice(build_slice_model(flat, load))
    assert build_slice_model(flat, load).hold == "bottom"


def test_the_grip_is_the_panels_end_bottom_first():
    repair, load = repair_from_dict(strip())
    model = build_slice_model(repair, load)
    grip = grip_nodes(model.nodes_m)
    assert np.allclose(model.nodes_m[grip, 0], model.nodes_m[:, 0].max()) and np.all(np.diff(model.nodes_m[grip, 1]) > 0)


# ---------------------------------------------------------------- the files

def test_the_abaqus_and_ansys_files_grip_the_strip_and_follow_its_turns(tmp_path, capsys):
    repair, load = repair_from_dict(strip())
    model = build_slice_model(repair, load)
    abaqus, ansys = abaqus_file(model), ansys_file(model)
    assert "nlgeom=YES" in abaqus and "*Equation" in abaqus and "*Cload" in abaqus and "*Dload" not in abaqus
    assert "NLGEOM,ON" in ansys and "CP,1,UX,ALL" in ansys and "D,N_GRIP,UY,0." in ansys and "SFE," not in ansys
    path = tmp_path / "strip.toml"
    text = EXAMPLE.read_text(encoding="utf-8").replace("width = 200.0", 'width = 26.0\nheld = "ends"') + '\n[patch]\nshape = "strip"\n'
    path.write_text(text, encoding="utf-8")
    run = tmp_path / "run.dat"
    run.write_text("", encoding="utf-8")
    assert files_main([str(path), "--abaqus", str(run)]) == 2
    assert "Reading a gripped strip's Abaqus or Ansys run back is not built yet" in capsys.readouterr().out


# ---------------------------------------------------------------- the bond and the plies

def test_the_bond_of_a_gripped_strip_is_followed_with_the_grips_and_the_stiffening():
    """The bond's model holds the strip as the slice does: the grip's movements tied, the bottom free, the solids stiffened by
    the held-flat stress of the unit load. Its forces add up to the load where the bond lets go, read with the stress turned
    with the element."""
    repair, _ = repair_from_dict(strip())
    built = build_bond_model(repair)
    assert built.hold == "ends" and built.model.stiffening is not None and len(built.model.tied) == len(grip_nodes(built.model.nodes))
    answer = run_bond(repair)
    assert answer.ended == "let_go" and answer.equilibrium_error < 1e-6 and answer.far_field_error < 1e-3
    flat = run_bond(repair_from_dict(strip("flat"))[0])
    assert answer.onset.load == pytest.approx(198.0e3, rel=0.01) and flat.onset.load == pytest.approx(207.8e3, rel=0.01)
    assert answer.let_go.load > flat.let_go.load


def test_a_bondline_turned_without_straining_slips_nothing():
    """The bond's pairs stand a bondline's thickness apart. Turned as a whole, the laminate's node under and the patch's over
    move apart along the bondline by the turn times the thickness: without the bondline's slope in the slip that is a slide
    and a shear the adhesive never feels. With it a pair turned without straining slips nothing and carries nothing."""
    built = build_bond_model(repair_from_dict(strip())[0])
    model = built.model
    turn = 1e-3
    moved = np.zeros(model.size)
    moved[0::2], moved[1::2] = -turn * model.nodes[:, 1], turn * model.nodes[:, 0]
    opening, slip = model.jumps(moved)
    thickness = model.nodes[model.over, 1] - model.nodes[model.under, 1]
    assert np.allclose(thickness, built.repair.adhesive.thickness_m, rtol=1e-9)
    assert np.allclose(moved[2 * model.over] - moved[2 * model.under], -turn * thickness, rtol=1e-9)  # the slide without the slope
    assert np.abs(slip).max() < 1e-9 * turn * thickness.max() and np.abs(opening).max() < 1e-12
    forces = model.bond_forces(moved, np.zeros(len(model.weight)))[0]
    assert np.abs(forces).max() < 1e-9 * model.law.shear_stiffness * turn * thickness.max() * model.weight.max()


def test_the_bonds_model_bends_the_gripped_strip_as_far_as_the_slice_does(gripped):
    """The bond's model, its bond whole, bends the gripped strip within 1.5 % of the slice (whose adhesive is solid elements,
    CalculiX's twin within 0.2 %); its pairs slipping as they turned, it bent it about 0.6 times as far."""
    model, answer, solved = gripped
    built = build_bond_model(model.repair)
    bond = built.model
    free, position, spread = bond.reduction()
    matrix = spread.T @ (bond.matrix + bond.bond_forces(np.zeros(bond.size), np.zeros(len(bond.weight)))[1] + model.load_n_per_m * bond.stiffening) @ spread
    moved = spread @ __import__("scipy.sparse.linalg", fromlist=["spsolve"]).spsolve(matrix.tocsc(), spread.T @ (model.load_n_per_m * bond.unit_load))
    middle = np.flatnonzero(bond.nodes[:, 0] < 1e-12)
    bottom = middle[np.argmin(bond.nodes[middle, 1])]
    assert moved[2 * bottom + 1] == pytest.approx(answer.deflection_m, rel=0.015)


def test_the_plies_model_holds_the_gripped_strip_bent_as_far_as_the_slice_at_the_load_it_holds(gripped):
    """The plies' run stiffens each solve at the load it holds and carries the bondline's turn in its pairs' slip: at the
    slice's load, nothing yet damaged, its strip bends within 1.5 % of the slice's, and the bend is not the load's share of a
    bend at another load."""
    model, answer, solved = gripped
    built = build_plies_model(model.repair)
    holder = Holder(built.model, tied=built.end)
    middle = np.flatnonzero(built.model.nodes[:, 0] < 1e-12)
    bottom = middle[np.argmin(built.model.nodes[middle, 1])]
    bends = {}
    for load in (0.5 * model.load_n_per_m, model.load_n_per_m):
        held = holder.hold(load, holder.begin(), solves=5)
        assert held.held
        bends[load] = held.displacement[2 * bottom + 1]
    assert bends[model.load_n_per_m] == pytest.approx(answer.deflection_m, rel=0.015)
    assert abs(bends[0.5 * model.load_n_per_m]) > 0.7 * abs(bends[model.load_n_per_m])  # half the load bends it far more than half as far


def test_the_plies_runs_matrix_holds_the_bondlines_turn_and_the_pulls_stiffening_in_the_same_places():
    """The plies' run finds every entry's place once (ADR-0141 amendment 9). Its matrix at a load is, term by term, what the
    parts give put together: the solids, the bond at each pair's slip with the bondline's turn, and the load times the
    stiffening; and its places are the same at no load."""
    data = strip()
    data["parent"].update(fibre_tension_energy=400.0, fibre_compression_energy=400.0, matrix_tension_energy=3.0, matrix_shear_energy=8.0)
    model = build_plies_model(repair_from_dict(data)[0], element_size_m=4e-3).model
    assert model.turn is not None and model.stiffening is not None
    holder = Holder(model)
    seen = []
    holder._factors.solve = lambda K, rhs: (seen.append((K.copy(), rhs.copy())), np.zeros(len(rhs)))[1]
    rng = np.random.default_rng(2)
    damage = holder.begin()
    damage = type(damage)(rng.uniform(0.0, 0.9, len(model.weight)), damage.plies, damage.onsets)
    level = 2e4
    holder._answer(damage, 0.0)
    holder._answer(damage, level)
    (unloaded, _), (matrix, _) = seen
    assert np.array_equal(unloaded.indices, matrix.indices) and np.array_equal(unloaded.indptr, matrix.indptr)

    size, law = model.size, model.law
    pairs = np.arange(len(model.weight))
    slip = sp.csr_matrix((np.repeat([1.0, -1.0], len(pairs)), (np.tile(pairs, 2), np.concatenate([2 * model.over, 2 * model.under]))), shape=(len(pairs), size))
    peel = sp.csr_matrix((np.repeat([1.0, -1.0], len(pairs)), (np.tile(pairs, 2), np.concatenate([2 * model.over + 1, 2 * model.under + 1]))), shape=(len(pairs), size))
    turned = slip + model.turn
    shear = sp.diags(model.weight * (1 - damage.bond) * law.shear_stiffness)
    normal = sp.diags(model.weight * np.where(holder._open, 1 - damage.bond, 1.0) * law.peel_stiffness)
    plane = holder.plies.stiffness(damage.plies, holder._pulled)[:, [0, 2, 4]][:, :, [0, 2, 4]]
    whole = solid_stiffness(model.nodes, model.elements, plane) + turned.T @ shear @ turned + peel.T @ normal @ peel + level * model.stiffening
    position, moving = holder._position, holder.moving
    keep = sp.csr_matrix((np.ones(len(moving)), (moving, position)), shape=(size, len(holder.free)))
    expected = (keep.T @ whole @ keep).tocsc()
    assert abs(matrix - expected).max() <= 1e-9 * abs(expected).max()
