"""The CalculiX runner and .dat parser, and the composite-shell conventions re-detected whenever the solver is present (ADR-0030)."""

import math
import os
from pathlib import Path

import numpy as np
import pytest

from anisotropy_engine.response import ply_surfaces
from anisotropy_engine.rotation import stress_transformation
from anisotropy_fea.abaqus_reader import read_deck
from anisotropy_fea.model import section_plies
from anisotropy_fea.calculix import (AHEAD, ENV_VARIABLE, KNOWN_FATALS, PARDISO_MEMORY, SOLVER_VARIABLE, CalculixError, chosen_solver, diagnose,
                                     discard_ahead, find_ccx, finish_calculix, parse_dat, point_heights, run_calculix, solver_environment,
                                     same_deck, solver_named, start_calculix, twin_memory_gib)
from anisotropy_fea.compare import layer_values, load_conventions, reference_quantities
from anisotropy_fea.femodel import build_model
from anisotropy_fea.membrane import solve_membrane
from anisotropy_fea.recovery import element_ply_states
from anisotropy_fea.spec import load_spec, parse_spec, to_si
from anisotropy_fea.units import deck_units_of, unit_factors
from anisotropy_fea.write_abaqus import write_abaqus
from anisotropy_fea.write_calculix import write_calculix
from anisotropy_fea import paths  # where the files live (ADR-0036)

FIXTURES = Path(__file__).parent / "fixtures"
needs_ccx = pytest.mark.skipif(find_ccx() is None, reason=f"CalculiX not found: set {ENV_VARIABLE} or put ccx on PATH (docs/installation-fea-tools.md)")


def test_find_ccx_precedence(tmp_path, monkeypatch):
    fake = tmp_path / "ccx.exe"
    fake.write_bytes(b"")
    assert find_ccx(fake) == fake
    monkeypatch.setenv(ENV_VARIABLE, str(fake))
    assert find_ccx() == fake
    monkeypatch.setenv(ENV_VARIABLE, str(tmp_path / "missing.exe"))
    with pytest.raises(CalculixError, match="not found"):
        find_ccx()
    monkeypatch.delenv(ENV_VARIABLE)
    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    assert find_ccx() is None


def test_parse_dat_reads_every_block_of_a_real_run():
    dat = parse_dat((FIXTURES / "small-coupon-ccx.dat.txt").read_text(encoding="utf-8"))
    kinds = sorted({(b.quantity, b.set_name) for b in dat.blocks})
    assert ("total force", "GRIP-TOP") in kinds and ("displacements", "PROBE-CENTRE") in kinds and ("global coordinates", "PROBE-CENTRE") in kinds
    forces = dat.forces("Grip-Top")
    assert forces.components == ("fx", "fy", "fz") and forces.ids.shape[1] == 1 and forces.values.shape[1] == 3
    total = dat.total_force("Grip-Top")
    assert total.shape == (3,) and total[1] > 0
    scale = float(np.max(np.abs(total)))
    assert np.allclose(forces.values.sum(axis=0), total, rtol=1e-5, atol=1e-5 * scale)  # the .dat prints seven significant digits
    assert np.allclose(dat.total_force("Grip-Bottom"), -total, rtol=1e-5, atol=1e-5 * scale)
    stresses = dat.stresses("Probe-centre")
    assert stresses.components[:2] == ("elem", "integ.pnt.") and stresses.ids.shape == (64, 2) and stresses.values.shape == (64, 6)
    assert stresses.ids[:, 1].tolist() == list(range(1, 65))
    assert stresses.row(int(stresses.ids[0, 0]), 1).shape == (6,)
    with pytest.raises(KeyError, match="no 'strains' block for set 'Nowhere'"):
        dat.strains("Nowhere")


def test_a_points_height_follows_from_its_number_as_calculix_printed_it():
    """The fixture is a real run (CalculiX 2.22) that printed COORD for its 8 plies: the heights numbered from the bottom, 8 points to a
    layer, 4 at each of its two Gauss levels, are the printed z. So the decks need no COORD, which CalculiX 2.21 cannot print past
    three layers (its table of 27 points) and which stops it with "stack smashing detected" at 14."""
    dat = parse_dat((FIXTURES / "small-coupon-ccx.dat.txt").read_text(encoding="utf-8"))
    printed = dat.coordinates("Probe-centre")
    model = build_model(to_si(parse_spec((FIXTURES / "small-coupon-spec.toml").read_text(encoding="utf-8"), source_path="small-coupon-spec.toml")))
    layers = [p.thickness_m * 1e3 for p in model.section.plies]  # the fixture's deck is in mm
    assert len(layers) == 8 and printed.ids[:, 1].tolist() == list(range(1, 65))
    assert point_heights(printed.ids[:, 1], layers) == pytest.approx(printed.values[:, 2], abs=1e-6 * sum(layers))
    assert point_heights(np.array([1, 4, 5, 8, 9]), [1.0, 2.0]) == pytest.approx([-1.5 + 0.5 - 0.5 / np.sqrt(3.0)] * 2 + [-1.5 + 0.5 + 0.5 / np.sqrt(3.0)] * 2
                                                                                  + [-0.5 + 1.0 - 1.0 / np.sqrt(3.0)])
    with pytest.raises(CalculixError, match="belong to 2 layers"):
        point_heights(np.array([17]), [1.0, 2.0])


def test_parse_dat_refuses_malformed_rows():
    text = " displacements (vx,vy,vz) for set N and time  0.1000000E+01\n\n         1  1.0  x  2.0\n"
    with pytest.raises(CalculixError, match="cannot read"):
        parse_dat(text)
    tagged = parse_dat(" displacements (vx,vy,vz) for set N and time  0.1000000E+01\n\n         1  1.0  2.0  3.0 _shell_0000000001\n")
    assert tagged.blocks[0].tags == ("_shell_0000000001",) and tagged.blocks[0].values.tolist() == [[1.0, 2.0, 3.0]]
    with pytest.raises(CalculixError, match="no printed block"):
        parse_dat("nothing here\n")


def test_a_block_of_plain_rows_is_read_at_once_into_the_block_row_by_row_reading_gives(monkeypatch):
    """A block whose rows are numbers alone is read as one table (`_plain_rows`); the block is the one the rows read one by one give,
    to the last bit, and a block with a tag, a word or rows of different counts is still read row by row, with its own refusals."""
    import anisotropy_fea.calculix as module

    real = (FIXTURES / "small-coupon-ccx.dat.txt").read_text(encoding="utf-8")
    made = (" displacements (vx,vy,vz) for set N and time  0.1000000E+01\n\n"
            "         1  1.000000E-03 -2.5E+00  .5\n         2  +3.  1e-300  -0.0\n        17  6.02214076E+23  4.9E-324  1.7976931348623157E+308\n\n"
            " stresses (elem, integ.pnt.,sxx,syy,szz,sxy,sxz,syz) for set E and time  0.2000000E+01\n\n"
            "         3   1  1.0  2.0  3.0  4.0  5.0  6.0\n         3   2  0.1  0.2  0.3  0.4  0.5  0.6\n\n"
            " total force (fx,fy,fz) for set N and time  0.1000000E+01\n\n        1.5  -2.5  3.5\n")
    for text in (real, made):
        at_once = parse_dat(text)
        monkeypatch.setattr(module, "_plain_rows", lambda rows, id_count: None)
        by_row = parse_dat(text)
        monkeypatch.undo()
        assert len(at_once.blocks) == len(by_row.blocks) > 0
        for a, b in zip(at_once.blocks, by_row.blocks, strict=True):
            assert (a.quantity, a.components, a.set_name, a.time, a.header, a.tags) == (b.quantity, b.components, b.set_name, b.time, b.header, b.tags)
            assert a.ids.dtype == b.ids.dtype and a.ids.shape == b.ids.shape and np.array_equal(a.ids, b.ids)
            assert a.values.dtype == b.values.dtype and a.values.shape == b.values.shape and a.values.tobytes() == b.values.tobytes()
    assert module._plain_rows(["  1  2.0  3.0", "  2  4.0  5.0"], 1).tolist() == [[1.0, 2.0, 3.0], [2.0, 4.0, 5.0]]
    for rows in (["  1  2.0  tag"], ["  1  2.0  nan"], ["  1  2.0  inf"], ["  1  2.0", "  2  3.0  4.0"], ["  1  2.0  1e"], ["  1"], []):
        assert module._plain_rows(rows, 1) is None, rows  # each is the row by row reading's to take or refuse
    with pytest.raises(CalculixError, match="ragged rows"):
        parse_dat(" displacements (vx,vy,vz) for set N and time  0.1000000E+01\n\n         1  1.0  2.0\n         2  1.0  2.0  3.0\n")
    with pytest.raises(CalculixError, match="line 4: too few numbers"):
        parse_dat(" displacements (vx,vy,vz) for set N and time  0.1000000E+01\n\n         1  1.0  2.0\n         2\n")


def test_conventions_file_is_complete_and_what_the_mapper_implements():
    conventions = load_conventions(paths.CONVENTIONS)
    assert conventions["layer_order"] == "first-line-bottom" and conventions["shear_strain"] == "tensor"
    assert conventions["points_per_layer_thickness"] == 2 and conventions["in_plane_points"] == 4
    assert conventions["calculix_version"].startswith("2.")
    assert conventions["pressure_label"] == "P" and conventions["pressure_direction"].startswith("along the element normal")
    assert "under-report" in conventions["shell_set_totals"]


def test_layer_values_groups_points_by_z():
    z = np.repeat(np.array([-0.3, -0.1, 0.1, 0.3]), 4)  # two plies, two levels each, four in-plane points per level
    values = np.arange(16, dtype=float).reshape(16, 1)
    bottom, top = layer_values(values, z, plies=2, points_per_layer=2)
    assert bottom[0] == pytest.approx(np.mean(range(8))) and top[0] == pytest.approx(np.mean(range(8, 16)))
    with pytest.raises(Exception, match="z levels"):
        layer_values(values, z, plies=3, points_per_layer=2)


@needs_ccx
def test_calculix_runs_the_small_coupon_in_equilibrium_and_the_conventions_hold(tmp_path):
    """The detection run, repeated: layer order, points per layer, per-ply orientation, shear convention, against the engine."""
    text = (FIXTURES / "small-coupon-spec.toml").read_text(encoding="utf-8")
    spec = to_si(parse_spec(text, source_path="small-coupon-spec.toml"))
    model = build_model(spec)
    deck = tmp_path / "small.inp"
    deck.write_text(write_calculix(model, el_print_coord=True), encoding="utf-8")
    result = run_calculix(deck, workdir=tmp_path)
    assert result.errors == () and result.returncode == 0 and result.frd_path is not None
    dat = parse_dat(result.dat_text)
    top, bottom = dat.total_force("Grip-Top"), dat.total_force("Grip-Bottom")
    assert top[1] > 0 and np.allclose(top[:2], -bottom[:2], rtol=1e-6, atol=1e-6 * abs(top[1]))
    # the kernel's order-1 twin on the same corner nodes
    twin = build_model(spec.model_copy(update={"mesh": spec.mesh.model_copy(update={"element_order": 1})}), model.mesh.corner_mesh())
    kernel_deck = tmp_path / "twin.inp"
    kernel_deck.write_text(write_abaqus(twin), encoding="utf-8")
    solution = solve_membrane(read_deck(kernel_deck, spec.units))
    ours = solution.reaction_of(read_deck(kernel_deck, spec.units).nsets["Grip-Top"])
    assert top[1] == pytest.approx(ours[1], rel=0.02)
    e = twin.probe_elements["centre"]
    S, E, C = dat.stresses("Probe-centre"), dat.strains("Probe-centre"), dat.coordinates("Probe-centre")
    z = C.values[:, 2]
    plies = model.section.plies
    assert np.unique(np.round(z, 9)).size == 2 * len(plies)  # two integration levels per layer
    assert S.ids[:4, 1].tolist() == [1, 2, 3, 4] and np.allclose(z[:4], z[0])  # points numbered by level, four per level
    unit = unit_factors(deck_units_of(spec.units))["length"]
    assert point_heights(S.ids[:, 1], [p.thickness_m / unit for p in plies]) == pytest.approx(z, abs=1e-6 * sum(p.thickness_m / unit for p in plies))  # what the decks rely on
    # Layer mapping and orientation, isolated from the element difference: push CalculiX's own mean strain through the engine's
    # plies and compare ply by ply with what CalculiX printed at the z levels of each layer.
    mean = E.values[:, [0, 1, 3]].mean(axis=0)
    eps_ccx = np.array([mean[0], mean[1], 2.0 * mean[2]])  # tensor shear to engineering shear
    engine_plies = ply_surfaces(section_plies(read_deck(kernel_deck, spec.units).parts["Coupon"].sections[0], read_deck(kernel_deck, spec.units).materials), eps_ccx, np.zeros(3))[0::2]
    layers = layer_values(S.values[:, [0, 1, 3]], z, len(plies), 2)
    scale = max(np.max(np.abs(p.stress_xy)) for p in engine_plies) / 1e6
    for k, ply in enumerate(plies):
        engine = engine_plies[k].stress_xy / 1e6
        assert layers[k] == pytest.approx(engine, abs=0.03 * scale), f"ply {k + 1} ({ply.angle_deg} deg): first line is the bottom ply and orientations are honoured"
        # global xy to the ply's 1-2 axes by the fibre angle from x, the stated angle plus 90 (ADR-0065)
        assert stress_transformation(ply.fibre_deg) @ layers[k] == pytest.approx(engine_plies[k].stress_12 / 1e6, abs=0.03 * scale)
    # the coarse 2 by 8 mesh with 20 mm tabs: the element types agree on the axial strain within a few percent; the transverse
    # strain, a Poisson effect constrained by the nearby rigid tabs, differs more (12 % seen) and is not a conventions matter
    field = element_ply_states(solution)
    assert mean[1] == pytest.approx(solution.strain[e][1], rel=0.05) and mean[0] == pytest.approx(solution.strain[e][0], rel=0.2)
    assert field.stress_xy[e].shape == (len(plies), 3)


@needs_ccx
@pytest.mark.parametrize("angles", [[45, 0, -45, 90, 45, 0, -45, 90], [45, -45, 0, 45, -45, 90, 45, -45, 45, -45]], ids=["16-plies", "20-plies"])
def test_a_coupon_of_more_than_thirteen_plies_runs_in_calculix_and_maps_every_ply(tmp_path, angles):
    """B02's laminates (NCAMP UNT1 and UNT2, 16 and 20 plies) as the coupon job writes their CalculiX twin: the run ends and every ply
    is read. With COORD in the element print CalculiX 2.21 (the image's) stopped on both with "stack smashing detected" (2026-12-02)."""
    spec = load_spec(paths.FEA / "checks" / "d3039-im7-8552" / "d3039-im7-8552.toml")
    mesh = spec.mesh.model_copy(update={"element_order": 2, "nx": 4, "y_seeds": [4, 4, 2, 4, 4]})
    spec = spec.model_copy(update={"mesh": mesh, "layup": spec.layup.model_copy(update={"angles": angles})})
    model = build_model(spec)
    deck = tmp_path / "twin.inp"
    deck.write_text(write_calculix(model), encoding="utf-8")
    assert "COORD" not in deck.read_text(encoding="utf-8")
    result = run_calculix(deck, workdir=tmp_path)
    assert result.returncode == 0 and result.errors == () and "stack smashing" not in result.stdout
    dat = parse_dat(result.dat_text)
    plies = len(model.section.plies)
    assert plies == 2 * len(angles) and dat.stresses("Probe-centre").ids.shape == (8 * plies, 2)
    expected = reference_quantities(model, dat, load_conventions(paths.CONVENTIONS))
    local = next(iter(expected["ply_stress_local"].values()))
    assert sorted(local, key=int) == [str(k) for k in range(1, plies + 1)]
    for k in range(1, plies + 1):  # a symmetric laminate in a pull: each ply reads as its mirror does
        assert local[str(k)] == pytest.approx(local[str(plies + 1 - k)], rel=1e-4, abs=1e-6 * max(abs(v) for s in local.values() for v in s))


PRESSURE_PLATE = """*HEADING
Pressure sign detection: one S8R plate 20 by 10 mm, 1 mm thick, clamped along x = 0, *DLOAD P = 0.01 on its face
*NODE, NSET=Nall
1, 0., 0., 0.
2, 20., 0., 0.
3, 20., 10., 0.
4, 0., 10., 0.
5, 10., 0., 0.
6, 20., 5., 0.
7, 10., 10., 0.
8, 0., 5., 0.
*ELEMENT, TYPE=S8R, ELSET=All
1, 1, 2, 3, 4, 5, 6, 7, 8
*NSET, NSET=Root
1, 4, 8
*NSET, NSET=Tip
2, 3, 6
*MATERIAL, NAME=Alu
*ELASTIC
70000., 0.3
*SHELL SECTION, ELSET=All, MATERIAL=Alu
1.
*BOUNDARY
Root, 1, 6
*STEP
*STATIC
*DLOAD
All, P, 0.01
*NODE PRINT, NSET=Tip
U
*NODE PRINT, NSET=Root, TOTALS=YES
RF
*END STEP
"""


@needs_ccx
def test_calculix_pushes_a_positive_shell_pressure_along_the_normal(tmp_path):
    """The detection run of 2026-10-28, repeated: a positive P on an S8R plate with counterclockwise nodes deflects it toward +z, the opposite
    of the kernel's own pressure and the same as Abaqus's *Dload P (fea/checks/calculix-conventions.toml); the clamped set's printed total under-reports the load."""
    deck = tmp_path / "pressure.inp"
    deck.write_text(PRESSURE_PLATE, encoding="utf-8")
    result = run_calculix(deck, workdir=tmp_path)
    assert result.errors == () and result.returncode == 0
    dat = parse_dat(result.dat_text)
    tip = dat.displacements("Tip")
    assert tip.row(2)[2] > 0 and tip.row(3)[2] > 0 and tip.row(2)[2] == pytest.approx(2.693197e-02, rel=1e-4)
    total = dat.total_force("Root")
    assert total[2] == pytest.approx(-1.666667, rel=1e-4)  # 2 N applied; the shell set's total holds 5/6 of it
    conventions = load_conventions(paths.CONVENTIONS)
    assert conventions["pressure_direction"].startswith("along the element normal")


@needs_ccx
def test_calculix_prints_tensor_shear_strain(tmp_path):
    """One isotropic S8R shell given the exact field u = 0.01 y: engineering shear 0.01, printed exy must be 0.005."""
    deck = tmp_path / "shear.inp"
    deck.write_text(
        "*HEADING\nshear convention\n*NODE\n1, 0., 0., 0.\n2, 10., 0., 0.\n3, 10., 10., 0.\n4, 0., 10., 0.\n5, 5., 0., 0.\n6, 10., 5., 0.\n7, 5., 10., 0.\n8, 0., 5., 0.\n"
        "*ELEMENT, TYPE=S8R, ELSET=EALL\n1, 1, 2, 3, 4, 5, 6, 7, 8\n*NSET, NSET=NALL\n1, 2, 3, 4, 5, 6, 7, 8\n*NSET, NSET=BOTTOM\n1, 2, 5\n*NSET, NSET=MID\n6, 8\n"
        "*NSET, NSET=TOP\n3, 4, 7\n*MATERIAL, NAME=ALU\n*ELASTIC\n70000., 0.33\n*SHELL SECTION, ELSET=EALL, MATERIAL=ALU\n2.\n*BOUNDARY\nNALL, 2, 6\nBOTTOM, 1, 1\n"
        "*STEP\n*STATIC\n*BOUNDARY\nMID, 1, 1, 0.05\nTOP, 1, 1, 0.1\n*NODE PRINT, NSET=TOP, TOTALS=YES\nRF\n*EL PRINT, ELSET=EALL, GLOBAL=YES\nS, E\n*END STEP\n",
        encoding="utf-8")
    dat = parse_dat(run_calculix(deck, workdir=tmp_path).dat_text)
    G = 70000.0 / (2 * 1.33)
    assert dat.total_force("TOP")[0] == pytest.approx(G * 0.01 * 2 * 10, rel=1e-6)
    strains = dat.strains("EALL").values
    assert strains[:, 3] == pytest.approx(np.full(len(strains), 0.005), abs=1e-9)  # tensor: half the engineering shear
    assert dat.stresses("EALL").values[:, 3] == pytest.approx(np.full(len(strains), G * 0.01), rel=1e-6)


PUBLIC_DECK = paths.FEA / "checks" / "unnotched-im7-8552" / "decks" / "unnotched-im7-8552-nodal-ccx.inp"


def test_the_equation_solver_runs_on_one_thread_whatever_the_assembly_gets(monkeypatch):
    """SPOOLES on several threads answers differently on each run, now and then 1 % off (ADR-0056 amendment 7)."""
    monkeypatch.delenv(SOLVER_VARIABLE, raising=False)
    env = solver_environment(4)
    assert env["OMP_NUM_THREADS"] == "4" and env["CCX_NPROC_EQUATION_SOLVER"] == "1" and "MKL_CBWR" not in env
    assert solver_environment(0)["OMP_NUM_THREADS"] == "1"


def test_a_run_names_the_solver_the_setting_names_and_any_other_name_is_refused(monkeypatch):
    """ADR-0056 amendment 14: the solver is a setting of the machine, none when unset; PARDISO gets the assembly's threads and is
    asked for the same answer on every run; its memory is estimated above SPOOLES'."""
    monkeypatch.delenv(SOLVER_VARIABLE, raising=False)
    assert chosen_solver() is None and solver_named(b"*STATIC\n", None) == b"*STATIC\n"  # unset: the deck runs as written
    plain = twin_memory_gib(20_000, 16)
    monkeypatch.setenv(SOLVER_VARIABLE, " PARDISO ")
    assert chosen_solver() == "pardiso"
    env = solver_environment(4)
    assert env["OMP_NUM_THREADS"] == "4" and env["CCX_NPROC_EQUATION_SOLVER"] == "4" and env["MKL_CBWR"] == "AUTO"
    assert twin_memory_gib(20_000, 16) == pytest.approx(PARDISO_MEMORY * plain)
    monkeypatch.setenv("MKL_CBWR", "COMPATIBLE")  # the machine's own setting is kept
    assert solver_environment(2)["MKL_CBWR"] == "COMPATIBLE"
    monkeypatch.setenv(SOLVER_VARIABLE, "pastix")  # not the same file twice, even on one thread: never run
    with pytest.raises(CalculixError, match="names spooles or pardiso"):
        chosen_solver()


def test_the_solver_is_named_on_every_step_that_names_none_and_nothing_else_changes():
    deck = (b"*NODE\n1, 0., 0., 0.\n*STEP\n*STATIC\n*CLOAD\n1, 1, 2.\n*END STEP\n*STEP, NLGEOM, INC=20\n*Static , DIRECT\r\n0.1, 1.\r\n"
            b"*END STEP\n*STEP\n*BUCKLE, SOLVER=PASTIX\n4\n*END STEP\n*STEP\n*FREQUENCY  \n6\n*END STEP\n** *STATIC in a comment\n")
    named = solver_named(deck, "pardiso")
    assert named == deck.replace(b"*STATIC\n", b"*STATIC, SOLVER=PARDISO\n").replace(b"*Static , DIRECT\r", b"*Static , DIRECT, SOLVER=PARDISO\r") \
        .replace(b"*FREQUENCY  \n", b"*FREQUENCY, SOLVER=PARDISO\n")
    assert solver_named(named, "spooles") == named  # a deck that names its solver keeps it
    assert solver_named(b"*STATICS\n", "spooles") == b"*STATICS\n"


@needs_ccx
def test_a_run_solves_with_the_solver_it_names_and_leaves_the_deck_as_it_was_written(tmp_path, monkeypatch):
    """The name is this run's on this build: the console says SPOOLES solved it, and the deck in the folder, the one a person may be
    given, reads as written, after a run that ended and after one that was stopped."""
    monkeypatch.setenv(SOLVER_VARIABLE, "spooles")
    deck = tmp_path / PUBLIC_DECK.name
    written = PUBLIC_DECK.read_bytes()
    assert b"SOLVER" not in written.upper()
    deck.write_bytes(written)
    result = run_calculix(deck, threads=2)
    assert "spooles solver" in result.stdout and deck.read_bytes() == written
    started = start_calculix(deck, ahead=True)
    assert b"*STATIC, SOLVER=SPOOLES" in deck.read_bytes()
    discard_ahead()
    assert deck.read_bytes() == written
    started = start_calculix(deck, threads=2, ahead=True)
    assert same_deck(deck.read_bytes(), written.decode("utf-8"))  # the step finds its deck as it wrote it and leaves it alone
    monkeypatch.setattr("anisotropy_fea.calculix.start_calculix", lambda *a, **k: pytest.fail("the solver was started a second time"))
    assert run_calculix(deck, threads=2).dat_text == result.dat_text and started.as_written is None and deck.read_bytes() == written


@needs_ccx
def test_calculix_gives_the_same_answer_on_every_run_of_a_deck(tmp_path):
    """The public coupon's CalculiX twin, run three times on four threads: the .dat is the same, byte for byte. With SPOOLES on four
    threads, three runs on a four-core machine gave three different files, one with the reaction 0.7 % low (2026-11-09)."""
    deck = paths.FEA / "checks" / "unnotched-im7-8552" / "decks" / "unnotched-im7-8552-nodal-ccx.inp"
    texts = {run_calculix(deck, workdir=tmp_path / f"run-{k}", threads=4).dat_text for k in range(3)}
    assert len(texts) == 1


@needs_ccx
def test_a_run_started_ahead_is_collected_by_the_run_of_the_same_deck(tmp_path, monkeypatch):
    """ADR-0056 amendment 11: CalculiX started ahead of its step solves beside our engine; the step's `run_calculix` of the same deck,
    reading as it did, collects that run and starts no second one, and what it collects is what a run of its own gives."""
    deck = tmp_path / "ahead" / PUBLIC_DECK.name
    deck.parent.mkdir()
    deck.write_text(PUBLIC_DECK.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
    started = start_calculix(deck, threads=2, ahead=True)
    assert AHEAD == {deck.resolve(): started}
    monkeypatch.setattr("anisotropy_fea.calculix.start_calculix", lambda *a, **k: pytest.fail("the solver was started a second time"))
    result = run_calculix(deck, threads=2)
    assert not AHEAD and result.returncode == 0 and result.errors == () and result.frd_path == deck.with_suffix(".frd")
    assert started.ended is not None and 0 < result.elapsed_s == pytest.approx(started.ended - started.began)  # the solver's own time, not the wait for its step
    assert deck.with_suffix(".log").read_text(encoding="utf-8") == result.stdout and "Job finished" in result.stdout
    monkeypatch.undo()
    assert run_calculix(PUBLIC_DECK, workdir=tmp_path / "alone", threads=2).dat_text == result.dat_text


@needs_ccx
def test_a_run_started_ahead_on_a_deck_that_changed_is_stopped_and_run_again(tmp_path):
    deck = tmp_path / PUBLIC_DECK.name
    text = PUBLIC_DECK.read_text(encoding="utf-8")
    deck.write_text(text, encoding="utf-8", newline="\n")
    started = start_calculix(deck, ahead=True)
    started.process.wait()
    deck.write_text(text.replace("*STEP", "** the step\n*STEP", 1), encoding="utf-8", newline="\n")  # the step wrote another deck than the one that was started
    result = run_calculix(deck)
    assert not AHEAD and result.returncode == 0 and "** the step" in deck.read_text(encoding="utf-8")
    assert result.elapsed_s > 0 and result.dat_text.strip()


@needs_ccx
def test_runs_started_ahead_and_not_collected_are_stopped(tmp_path):
    """A coupon run that stops before its CalculiX step leaves no solver running (`discard_ahead`)."""
    deck = tmp_path / PUBLIC_DECK.name
    deck.write_text(PUBLIC_DECK.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
    started = start_calculix(deck, ahead=True)
    again = start_calculix(deck, ahead=True)  # the same deck started again: the first is stopped, one run is kept
    assert started.process.poll() is not None and AHEAD == {deck.resolve(): again}
    discard_ahead()
    assert not AHEAD and again.process.poll() is not None


@needs_ccx
def test_a_started_run_that_does_not_end_in_time_is_stopped(tmp_path):
    deck = tmp_path / PUBLIC_DECK.name
    deck.write_text(PUBLIC_DECK.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
    started = start_calculix(deck)
    with pytest.raises(CalculixError, match="did not finish"):
        finish_calculix(started, timeout_s=0.0)
    assert started.process.poll() is not None


def test_the_environment_variable_is_documented():
    assert ENV_VARIABLE == "ANISOTROPY_CCX" and "ANISOTROPY_CCX" in (Path(__file__).parents[2] / "docs" / "installation-fea-tools.md").read_text(encoding="utf-8")
    assert os.environ.get(ENV_VARIABLE) is None or find_ccx() is not None


def synthetic_fabric_spec(transverse: str):
    """The small fixture coupon with a [0/45]s layup of a made-up fabric-like material (E1 = E2, nu12 far below nu23): the layup whose
    plies want different thickness contractions. The constants are test inputs, not a material; no source."""
    base = (FIXTURES / "small-coupon-spec.toml").read_text(encoding="utf-8").replace("\r\n", "\n")
    head, rest = base.split("[material]")
    _, tail = rest.split("[grips]")
    head = head.replace("angles = [45, 0, -45, 90]", "angles = [0, 45]").replace('ply_thickness = "library"', "ply_thickness = 0.125")
    tail = tail.replace('fpf_criteria = ["max_stress", "tsai_hill", "tsai_wu"]', "fpf_criteria = []")
    material = "[material]\nE1 = 50000.0\nE2 = 50000.0\nG12 = 5000.0\nnu12 = 0.05\n[material.transverse]\nG13 = 4000.0\nG23 = 4000.0\ntransverse_isotropy = true\n"
    return to_si(parse_spec(head + material + transverse + "\n[grips]" + tail))


@needs_ccx
@pytest.mark.parametrize("transverse, coupled", [("plane_stress = false\nnu23 = 0.4\n", True), ("plane_stress = true\n", False)], ids=["nu23-given", "plane-stress"])
def test_plane_stress_removes_the_through_thickness_coupling_of_calculix_composite_shells(tmp_path, transverse, coupled):
    """CalculiX expands the composite S8R into one brick: with nonzero nu13, nu23 the plies' different thickness contractions are locked
    together and a through-thickness stress appears (12 % of the axial stress seen); with plane_stress = true it vanishes (ADR-0030, amendment 1)."""
    spec = synthetic_fabric_spec(transverse)
    model = build_model(spec)
    deck = tmp_path / "fabric.inp"
    deck.write_text(write_calculix(model, el_print_coord=True), encoding="utf-8")
    dat = parse_dat(run_calculix(deck, workdir=tmp_path).dat_text)
    S = dat.stresses("Probe-centre").values
    szz_ratio = np.abs(S[:, 2]).max() / np.abs(S[:, 1]).max()
    twin = build_model(spec.model_copy(update={"mesh": spec.mesh.model_copy(update={"element_order": 1})}), model.mesh.corner_mesh())
    kernel_deck = tmp_path / "twin.inp"
    kernel_deck.write_text(write_abaqus(twin), encoding="utf-8")
    read = read_deck(kernel_deck, spec.units)
    ours = solve_membrane(read).reaction_of(read.nsets["Grip-Top"])[1]
    top = dat.total_force("Grip-Top")[1]
    if coupled:
        assert szz_ratio > 0.05, "the coupled run must show the through-thickness stress this test exists for"
    else:
        assert szz_ratio < 0.005
        assert top == pytest.approx(ours, rel=0.02)  # 4686 against 4724 N on the coarse 2 by 8 mesh: S8R against Q4


def test_a_known_fatal_text_gets_our_words():
    # SPOOLES's ordering failure prints no *ERROR paragraph; CalculiX 2.21 (the image) and 2.22 (PrePoMax's build) both printed it on
    # 2026-11-08 for a 4000-element, 6-ply coupon (55,733 equations), whatever G13 and G23; PaStiX solved the same deck (ADR-0030 amendment 5)
    console = " Factoring the system of equations using the symmetric spooles solver\n Using up to 1 cpu(s) for spooles.\n\n\n" \
              " fatal error in GPart_makeYCmap(0x5c4f2d4590d0,0x5c4f22420d30)\n bad input\n\n YVmapIV\n IV : integer vector object :  size = 0, maxsize = 0, owned = 0\n"
    words = diagnose(console)
    assert words is not None and words.startswith("the SPOOLES solver stopped while ordering the equations") and "a coarser mesh solves" in words
    assert diagnose(" Job finished\n") is None
    assert [marker for marker, _ in KNOWN_FATALS] == ["GPart_makeYCmap"]


# the second solver's memory (ADR-0064 amendments 5 and 6): fourteen runs of 2026-12-02 on 4 to 32 plies, two of 2026-12-04 on 40, and a
# 10-ply open hole left out of the fit
MEASURED = [(9872, 4, 1.43), (18442, 4, 2.76), (36288, 4, 5.68), (9872, 8, 1.60), (18442, 8, 3.08), (36288, 8, 6.31), (9872, 16, 2.06),
            (18442, 16, 3.95), (36288, 16, 8.09), (9872, 24, 2.80), (18442, 24, 5.19), (36288, 24, 10.47), (9872, 32, 3.76),
            (18442, 32, 7.11), (9872, 40, 5.21), (18442, 40, 9.58), (39952, 10, 7.44)]
# our engine on the same models (examples/build_model.py, the whole process), and the open hole
ENGINE_MEASURED = [(9872, 4, 0.26), (18442, 4, 0.42), (36288, 4, 0.71), (9872, 8, 0.37), (18442, 8, 0.58), (36288, 8, 1.01),
                   (9872, 16, 0.53), (18442, 16, 0.90), (36288, 16, 1.62), (9872, 24, 0.71), (18442, 24, 1.20), (36288, 24, 2.24),
                   (9872, 32, 0.85), (18442, 32, 1.52), (9872, 40, 1.04), (18442, 40, 1.84), (39952, 10, 1.28)]


def test_the_memory_estimates_hold_the_measured_runs():
    from anisotropy_fea.calculix import engine_memory_gib, twin_memory_gib

    assert all(abs(twin_memory_gib(el, plies) / gib - 1) < 0.028 for el, plies, gib in MEASURED[:-1])  # the fitted runs: 2.7 % at most
    el, plies, gib = MEASURED[-1]  # the open hole, left out of the fit: 3.7 % under, inside the 6 % the rule adds (TWIN_MARGIN)
    assert 0 < 1 - twin_memory_gib(el, plies) / gib < 0.04
    assert all(abs(engine_memory_gib(el, plies) / gib - 1) < 0.05 for el, plies, gib in ENGINE_MEASURED)


def test_the_twin_is_bounded_by_what_its_machine_leaves_it_and_a_slip_is_refused(monkeypatch):
    from anisotropy_fea.calculix import (BESIDE_GIB, FITTED_PLIES, MACHINE_MEMORY_VARIABLE, TWIN_MARGIN, CalculixError, elements_within,
                                         engine_memory_gib, machine_memory, twin_memory_gib, twin_too_large)

    monkeypatch.delenv(MACHINE_MEMORY_VARIABLE, raising=False)
    assert machine_memory() is None and twin_too_large(10**6, 24) is None  # no bound on a machine of our own
    monkeypatch.setenv(MACHINE_MEMORY_VARIABLE, "8")
    assert machine_memory() == 8.0 and twin_too_large(36288, 4) is None  # 5.7 GiB beside our engine's 0.7
    need, room = twin_too_large(36288, 24)  # 10.5 GiB measured
    assert need == pytest.approx(twin_memory_gib(36288, 24))
    assert room == pytest.approx((8 - engine_memory_gib(36288, 24) - BESIDE_GIB) / TWIN_MARGIN)
    assert twin_too_large(39952, 10) is not None  # the open hole's 7.4 GiB beside our engine's 1.3 does not fit in 8
    for plies in (4, 8, 16, 24, 32, FITTED_PLIES):
        most = elements_within(8.0, plies)
        total = lambda n, p=plies: TWIN_MARGIN * twin_memory_gib(n, p) + engine_memory_gib(n, p) + BESIDE_GIB  # noqa: E731
        assert total(most) <= 8.0 < total(most + 1)
        assert twin_too_large(most, plies) is None and twin_too_large(most + 1, plies) is not None
    assert twin_too_large(100, FITTED_PLIES + 2)[0] == math.inf  # never measured: not started, however small
    for slip in ("eight", "0", "-2", "nan"):
        monkeypatch.setenv(MACHINE_MEMORY_VARIABLE, slip)
        with pytest.raises(CalculixError, match=MACHINE_MEMORY_VARIABLE):
            machine_memory()
