"""The EI a solved strip's deflection implies (ADR-0198 amendment 6): the beam's own closed forms given back for every support and load
a strip may have, None for a part no one EI describes, and a solved strip's EI beside its laminate's own bending stiffness. Made-up
strips throughout."""

from __future__ import annotations

import copy

import numpy as np
import pytest
from test_part_solve import CROSS_PLY, clamped, needs_gmsh, part, parts, pulled, setup  # noqa: F401  parts is the fixture

from anisotropy_engine.laminate import Ply, abd_matrices
from anisotropy_engine.library import library_material
from anisotropy_fea.part_beam import implied_stiffness
from anisotropy_fea.part_settle import settle

L, B, EI = 150.0, 30.0, 4.2e6  # mm, mm, N mm^2


def strip(turned: bool = False, holes=()) -> dict:
    """A 150 by 30 mm wall in z = 0, its long way along x, or along y when turned."""
    corners = [[0, 0, 0], [L, 0, 0], [L, B, 0], [0, B, 0]]
    if turned:
        corners = [[0, 0, 0], [B, 0, 0], [B, L, 0], [0, L, 0]]
    pieces = [{"is": "line", "edge": f"E{k + 1}", "from_mm": corners[k], "to_mm": corners[(k + 1) % 4]} for k in range(4)]
    return {"walls": [{"id": "W1", "shape": {"is": "flat"}, "normal": [0, 0, 1], "holes": list(holes), "loops": [{"is": "outline", "pieces": pieces}]}]}


LEFT, RIGHT, SIDE = "E4", "E2", "E1"


def held(*supports) -> list[dict]:
    return [{"id": f"S{k + 1}", "holds": holds, "on": [{"wall": "W1", "edge": edge}], **more} for k, (edge, holds, more) in enumerate(supports)]


def answered(w: float, at, *forces, probe=True) -> dict:
    out = {"displacement": {"largest_mm": abs(w), "at_mm": list(at), "wall": "W1", "vector_mm": [0, 0, w]}, "probes": [],
           "loads": [{"id": f"L{k + 1}", "force_N": list(f)} for k, f in enumerate(forces)]}
    if probe:
        out["probes"] = [{"id": "P1", "name": None, "wall": "W1", "at_mm": list(at), "off_mm": 0, "displacement_mm": [0, 0, w]}]
    return out


def on(edge: str) -> list[dict]:
    return [{"wall": "W1", "edge": edge}]


END_FORCE = {"id": "L1", "is": "edge force", "on": on(RIGHT), "force_N": [0, 0, -7.0]}
PRESSED = {"id": "L1", "is": "pressure", "on": ["W1"], "pressure_kPa": 2.0, "pushes_on": "side_a"}
MIDDLE = {"id": "L1", "is": "point force", "wall": "W1", "at_mm": [L / 2, B / 2, 0], "force_N": [0, 0, -7.0]}
TURNED = {"id": "L1", "is": "edge moment", "on": on(RIGHT), "moment_N_mm": [0, 400.0, 0]}
WEIGHT = {"id": "L1", "is": "acceleration", "on": ["W1"], "acceleration_m_s2": [0, 0, -9.81]}
SIDE_FORCE = {"id": "L1", "is": "edge force", "on": on(SIDE), "force_N": [0, 0, -7.0]}
CLAMPED, SIMPLE = (LEFT, "clamped", {}), (LEFT, "simply supported", {})
TIP, CENTRE = [L, B / 2, 0], [L / 2, B / 2, 0]


@pytest.mark.parametrize(("supports", "load", "total", "at", "w", "formula"), [
    (held(CLAMPED), END_FORCE, -7.0, TIP, -7 * L**3 / 3, "F L^3 / (3 delta)"),
    (held(CLAMPED), END_FORCE, -7.0, CENTRE, -7 * L**3 * 5 / 48, None),  # x^2 (3 L - x) / 6 at the middle
    (held(CLAMPED), PRESSED, -9.0, TIP, -9 * L**3 / 8, "F L^3 / (8 delta)"),
    (held(CLAMPED), WEIGHT, -0.4, TIP, -0.4 * L**3 / 8, "F L^3 / (8 delta)"),
    (held(CLAMPED), SIDE_FORCE, -7.0, TIP, -7 * L**3 / 8, "F L^3 / (8 delta)"),
    (held(CLAMPED), TURNED, 0.0, TIP, -400 * L**2 / 2, "M L^2 / (2 delta)"),  # a turn about +y lowers the end at +x
    (held(SIMPLE, (RIGHT, "simply supported, free in plane", {})), PRESSED, -9.0, CENTRE, -5 * 9 * L**3 / 384, "5 F L^3 / (384 delta)"),
    (held(SIMPLE, (RIGHT, "pinned", {})), MIDDLE, -7.0, CENTRE, -7 * L**3 / 48, "F L^3 / (48 delta)"),
    (held(CLAMPED, (RIGHT, "clamped", {})), MIDDLE, -7.0, CENTRE, -7 * L**3 / 192, "F L^3 / (192 delta)"),
    (held(CLAMPED, (RIGHT, "clamped", {})), PRESSED, -9.0, CENTRE, -9 * L**3 / 384, "F L^3 / (384 delta)"),
    (held(CLAMPED, (RIGHT, "simply supported", {})), PRESSED, -9.0, CENTRE, -9 * L**3 / 192, None),  # a propped cantilever's middle
    (held(CLAMPED, (RIGHT, "symmetry", {"normal": "x"})), PRESSED, -9.0, TIP, -9 * L**3 / 24, None),  # half of a beam built in at both ends
    (held(SIMPLE, (RIGHT, "held", {"freedoms": ["z", "ry"]})), PRESSED, -9.0, CENTRE, -9 * L**3 / 192, None),
])
def test_the_beams_own_closed_forms_give_the_stiffness_back(supports, load, total, at, w, formula):
    force = [0, 0, total]
    out = implied_stiffness(answered(w / EI, at, force), strip(), {"supports": supports, "loads": [load]})
    assert out["EI_N_mm2"] == pytest.approx(EI, rel=1e-5) and out["EI_N_m2"] == pytest.approx(EI * 1e-6, rel=1e-5)
    assert out["formula"] == formula and out["probe"] == "P1" and (out["length_mm"], out["width_mm"]) == (L, B)
    assert out["deflection_mm"] == pytest.approx(abs(w) / EI, rel=1e-5) and out["force_N"] == abs(total)


def test_two_loads_add_and_a_strip_along_y_reads_the_same():
    wall = strip(turned=True)
    tip = {"id": "L1", "is": "edge force", "on": on("E3"), "force_N": [0, 0, 3.0]}
    w = (3 * L**3 / 3 + 2 * L**3 / 8) / EI
    stated = {"supports": [{"id": "S1", "holds": "clamped", "on": on("E1")}], "loads": [tip, {**PRESSED, "id": "L2"}]}
    out = implied_stiffness(answered(w, [B / 2, L, 0], [0, 0, 3.0], [0, 0, 2.0], probe=False), wall, stated)
    assert out["EI_N_mm2"] == pytest.approx(EI, rel=1e-5) and out["formula"] is None and out["probe"] is None


def refused(change=None, wall=None, w=-1.0, force=(0, 0, -7.0), **more):
    stated = {"supports": held(CLAMPED), "loads": [copy.deepcopy(END_FORCE)], **more}
    if change:
        stated["loads"][0].update(change)
    return implied_stiffness(answered(w, TIP, list(force)), wall or strip(), stated)


def test_a_part_no_one_stiffness_describes_has_none():
    assert refused() is not None
    assert refused(wall=strip(holes=[{"id": "H1"}])) is None
    assert refused(wall={"walls": strip()["walls"] * 2}) is None
    assert refused(supports=held(CLAMPED, (SIDE, "simply supported", {}))) is None, "held along a side: a plate"
    assert refused(supports=held(SIMPLE)) is None, "free to turn: no beam stands so"
    assert refused(supports=held((LEFT, "clamped", {"moves_mm": [0, 0, 1.0]}))) is None
    assert refused(supports=[{"id": "S1", "holds": "clamped", "on": [{"piece": "C1"}]}]) is None
    assert refused(force=(5.0, 0, -7.0)) is None, "a pull with the bending"
    assert refused(w=1.0) is None, "moved against its load"
    assert refused(analysis="frequencies") is None
    assert implied_stiffness(answered(-1.0, TIP, [0, 0, -7.0]), strip(),
                             {"supports": held(CLAMPED), "loads": [{**MIDDLE, "at_mm": [L, 0, 0]}]}) is None, "a force at a corner twists it"
    assert implied_stiffness(answered(-1.0, TIP, [0, 0, -7.0]), strip(),
                             {"supports": held(CLAMPED), "loads": [{**PRESSED, "distribution": "sine"}]}) is None


@needs_gmsh
def test_a_solved_strips_stiffness_lies_by_its_laminates_own(parts):  # noqa: F811  the fixture, by name
    path, mapped = part(parts, "strip")
    stated = setup(["W1"], CROSS_PLY, clamped(("W1", "E4")), pulled((0, 0, 1), ("W1", "E2")))
    answer = settle(path, mapped, stated, None).answer
    out = implied_stiffness(answer, mapped, stated)
    tape = library_material(stated["regions"][0]["plies"][0]["material"]).lamina
    plies = [Ply(material=tape, angle_deg=ply["angle_degrees"], thickness_m=ply["thickness_mm"] * 1e-3) for ply in stated["regions"][0]["plies"]]
    a, b, d = abd_matrices(plies)
    bending = np.linalg.inv(np.block([[a, b], [b, d]]))[3, 3]  # 1 / (N m), a narrow strip free to curve across its width
    assert out["formula"] == "F L^3 / (3 delta)"
    assert out["EI_N_m2"] == pytest.approx(out["width_mm"] * 1e-3 / bending, rel=0.02)
