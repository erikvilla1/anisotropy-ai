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
