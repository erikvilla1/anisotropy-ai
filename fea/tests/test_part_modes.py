"""A part's natural frequencies (ADR-0202, slice F6a of the FEA agent): a setup's `"analysis": "frequencies"` finds the lowest modes of
the part with its supports held and no load on it, on our shell. A cantilever strip of the cross-ply laminate vibrates first as a
beam, 1.8751^2 sqrt(EI / (m L^4)) / (2 pi) with EI = b / d11 and m its mass per length, moving most across the wall at its tip; that
mode carries 61.3 % of its mass when its root is shaken across it; the modes move the whole of the walls' mass; and the check refuses a
frequencies setup with a load, a moving support, probes or a ply of unknown density."""

from __future__ import annotations

import math

from pathlib import Path

import pytest
from test_part_loads import AREAL_MASS, CROSS_PLY, LENGTH, MATERIAL, PLY_MM, WIDTH, setup
from test_plate_step import Drawn

from anisotropy_fea import part_solve
from anisotropy_fea.mesher import gmsh_available
from anisotropy_fea.part_map import read_part_map
from anisotropy_fea.part_setup import check_part_setup
from anisotropy_fea.part_standing import part_standing


@pytest.fixture(scope="module")
def strip(tmp_path_factory) -> tuple[Path, dict]:
    if gmsh_available() is None:
        pytest.skip("Gmsh is not available")
    path = Drawn(tmp_path_factory.mktemp("modes")).write(lambda occ: occ.addRectangle(0, 0, 0, LENGTH, WIDTH), "strip.step")
    return path, read_part_map(path)


def frequencies(made: dict, modes: int | None = None) -> dict:
    made["analysis"] = "frequencies"
    if modes is not None:
        made["modes"] = modes
    return made


def d11() -> float:
    from anisotropy_engine.laminate import Ply
    from anisotropy_engine.library import library_material
    from anisotropy_engine.response import abd_compliance

    lamina = library_material(MATERIAL).lamina
    plies = [Ply(material=lamina, angle_deg=a, thickness_m=PLY_MM * 1e-3) for a in reversed(CROSS_PLY)]
    return float(abd_compliance(plies)[2][0, 0])


def test_a_cantilever_strip_vibrates_first_as_a_beam_and_carries_61_percent_of_its_mass_across_it(strip):
    path, mapped = strip
    solved = part_solve.solve(path, mapped, frequencies(setup(mapped, []), modes=4), element_size_mm=2.5)
    answer = solved.answer
    assert answer["analysis"] == "frequencies" and [m["mode"] for m in answer["modes"]] == [1, 2, 3, 4]
    EI, per_length = WIDTH * 1e-3 / d11(), AREAL_MASS * WIDTH * 1e-3
    beam = 1.8751**2 * math.sqrt(EI / (per_length * (LENGTH * 1e-3) ** 4)) / (2 * math.pi)
    first = answer["modes"][0]
    assert first["hz"] == pytest.approx(beam, rel=0.01)
    assert first["moves_most"]["how"] == "across the wall" and first["moves_most"]["at_mm"][0] == pytest.approx(LENGTH)
    assert first["effective_mass_share"]["z"] == pytest.approx(0.613, abs=0.01)
    # its second bending mode, 4.694^2 over 1.875^2 times the first, among the next ones (a twist and a bend in the plane lie between)
    assert any(m["hz"] == pytest.approx(beam * (4.6941 / 1.8751) ** 2, rel=0.02) for m in answer["modes"][1:])
    assert answer["mass_g"] == pytest.approx(AREAL_MASS * LENGTH * WIDTH * 1e-6 * 1e3, rel=1e-5)
    checks = {c["name"]: c for c in answer["checks"]}
    assert checks["mass"]["passed"]
    standing = part_standing(answer, mapped, frequencies(setup(mapped, []), modes=4))
    verdicts = {c["name"]: c["verdict"] for c in standing["checks"]}
    assert verdicts["mass"] == "pass" and "singular point" not in verdicts and "linear" not in verdicts and "balance" not in verdicts
    assert standing["opening"].startswith(f"Lowest natural frequency {first['hz']:.4g} Hz (mode 1; it moves most on W1, across the wall)")


def test_what_a_frequencies_setup_does_not_take_is_said_by_name(strip):
    _, mapped = strip
    pushed = setup(mapped, [{"id": "L1", "is": "edge force", "on": [{"wall": "W1", "edge": mapped["walls"][0]["edges"][1]["id"]}],
                             "force_N": [0, 0, -1]}])
    checked = check_part_setup(mapped, frequencies(pushed))
    assert checked["state"] == "incomplete" and any("L1 is a load" in p["says"] for p in checked["problems"])
    ready = check_part_setup(mapped, frequencies(setup(mapped, []), modes=3))
    assert ready["state"] == "ready", ready["problems"]
    assert ready["analysis"] == "frequencies" and ready["modes"] == 3
    unknown = setup(mapped, [], material="M1", materials=[{"id": "M1", "name": "Stated ply", "E1_MPa": 160000, "E2_MPa": 9000,
                                                            "G12_MPa": 5000, "nu12": 0.3}])
    words = " ".join(p["says"] for p in check_part_setup(mapped, frequencies(unknown))["problems"])
    assert "W1's mass is not known" in words and "natural frequencies" in words
    with pytest.raises(part_solve.PartSolveRefused, match="modes are a frequencies or a buckling analysis's"):
        part_solve.setup_ready(mapped, {**setup(mapped, []), "modes": 3})
    with pytest.raises(part_solve.PartSolveRefused, match="whole number from 1 to 20"):
        part_solve.setup_ready(mapped, frequencies(setup(mapped, []), modes=21))


DAT = """
                    E I G E N V A L U E   O U T P U T

 MODE NO    EIGENVALUE                       FREQUENCY
                                     REAL PART            IMAGINARY PART
                           (RAD/TIME)      (CYCLES/TIME     (RAD/TIME)

      1   0.9787889E+05   0.3128560E+03   0.4979258E+02   0.0000000E+00
      2   0.3829717E+07   0.1956966E+04   0.3114608E+03   0.0000000E+00

     P A R T I C I P A T I O N   F A C T O R S

MODE NO.   X-COMPONENT     Y-COMPONENT     Z-COMPONENT     X-ROTATION      Y-ROTATION      Z-ROTATION

      1  -0.1319300E-16   0.2656830E-14   0.2381120E-02   0.2381120E-01  -0.3459463E+00   0.3850564E-12
"""


def test_calculixs_frequencies_and_buckling_factors_are_read_as_it_prints_them():
    from anisotropy_fea.part_modes import read_buckling_factors, read_frequencies

    assert read_frequencies(DAT) == [49.79258, 311.4608]
    assert read_buckling_factors(" B U C K L I N G   F A C T O R   O U T P U T\n\n MODE NO       BUCKLING\n                FACTOR\n\n"
                                 "      1   0.3613526E+01\n      2  -0.3243462E+02\n") == [3.613526, -32.43462]
    assert read_frequencies("no output") == [] and read_buckling_factors("") == []


def test_the_second_solver_finds_the_strips_frequencies_mode_by_mode(strip):
    from anisotropy_fea.calculix import find_ccx
    from anisotropy_fea.part_modes import TWIN_MODES, modes_twin_check

    if find_ccx() is None:
        pytest.skip("CalculiX is not available")
    path, mapped = strip
    solved = part_solve.solve(path, mapped, frequencies(setup(mapped, []), modes=4), element_size_mm=5.0)
    checked = modes_twin_check(solved)
    assert checked["name"] == "twin" and checked["run"] and checked["passed"], checked
    assert checked["compared"] == 4 and checked["difference"] <= TWIN_MODES
    assert checked["theirs"][0] == pytest.approx(solved.answer["modes"][0]["hz"], rel=0.002)  # the first bend, 0.1 % apart
    standing = part_standing({**solved.answer, "checks": [*solved.answer["checks"], checked]}, mapped,
                             frequencies(setup(mapped, []), modes=4))
    line = next(c for c in standing["checks"] if c["name"] == "second solver")
    assert line["verdict"] == "pass" and line["says"].startswith("a second solver, on the same mesh, finds the natural frequencies")
