"""A part held nowhere under loads that balance one another (ADR-0169 amendment 17): a tie, a link or a strap pulled from both ends by
its fittings. It is held only against moving as a whole, at the fewest points, where the holds carry no force (`part_rigid`, amendment
10), so its stresses are those of the loads alone. On a made-up strip 250 by 40 mm, never on a practice problem: pulled from both ends
it carries the pull evenly over its section, its strength ratio laminate theory's and its stretch that of the same strip pinned at one
end and pulled at the other; loads that do not balance, a
pressure, a buckling analysis or load cases still need a support."""

from __future__ import annotations

import numpy as np
import pytest
from test_plate_step import Drawn

from anisotropy_engine.laminate import Ply
from anisotropy_engine.library import library_material
from anisotropy_engine.response import Loads
from anisotropy_engine.summary import first_ply_failure_summary
from anisotropy_fea import part_solve
from anisotropy_fea.mesher import gmsh_available
from anisotropy_fea.part_map import read_part_map
from anisotropy_fea.calculix import find_ccx
from anisotropy_fea.part_setup import FREE_SAYS, check_part_setup
from anisotropy_fea.part_shell import second_solver_check
from anisotropy_fea.part_standing import WHOLE_SAYS, standing_of

LENGTH, WIDTH, PULL = 250.0, 40.0, 4000.0
PLY_MM = 0.18288
LAYUP = [0, 45, -45, 90, 90, -45, 45, 0]


@pytest.fixture(scope="module")
def strip(tmp_path_factory):
    if gmsh_available() is None:
        pytest.skip("Gmsh is not available")
    path = Drawn(tmp_path_factory.mktemp("free")).write(lambda occ: occ.addRectangle(0, 0, 0, LENGTH, WIDTH), "strip.step")
    return path, read_part_map(path)


def end(mapped: dict, x: float) -> str:
    return next(e["id"] for e in mapped["walls"][0]["edges"] if abs(e["centre_mm"][0] - x) < 1e-6)


def setup(mapped: dict, supports=(), loads=None, **more) -> dict:
    pulls = [{"id": "L1", "is": "edge force", "on": [{"wall": "W1", "edge": end(mapped, 0.0)}], "force_N": [-PULL, 0, 0]},
             {"id": "L2", "is": "edge force", "on": [{"wall": "W1", "edge": end(mapped, LENGTH)}], "force_N": [PULL, 0, 0]}]
    return {"schema": "anisotropy.part-setup.v1",
            "regions": [{"id": "R1", "walls": ["W1"], "zero_degrees": [1, 0, 0],
                         "plies": [{"material": "im7-8552", "angle_degrees": a, "thickness_mm": PLY_MM} for a in LAYUP]}],
            "supports": list(supports), "loads": pulls if loads is None else loads, **more}


def test_a_strip_pulled_from_both_ends_and_held_nowhere_is_ready_and_carries_the_pull_as_one_held_at_an_end(strip):
    path, mapped = strip
    checked = check_part_setup(mapped, setup(mapped))
    assert checked["state"] == "ready", checked["problems"]
    assert {"where": "supports", "says": FREE_SAYS} in checked["notes"]
    free = part_solve.solve(path, mapped, setup(mapped), element_size_mm=10.0)
    held = part_solve.solve(path, mapped, setup(mapped, [{"id": "S1", "on": [{"wall": "W1", "edge": end(mapped, 0.0)}], "holds": "pinned"}],
                                                 [setup(mapped)["loads"][1]]), element_size_mm=10.0)
    whole = next(c for c in free.answer["checks"] if c["name"] == "held as a whole")
    assert len(whole["holds"]) == 6, "a free shell has six motions as a whole, each stopped once"
    assert free.answer["supports"] == []
    nodes = free.model.mesh.nodes * 1e3
    stretch = free.displacements[np.argmax(nodes[:, 0]), 0] - free.displacements[np.argmin(nodes[:, 0]), 0]
    held_stretch = held.displacements[np.argmax(nodes[:, 0]), 0] - held.displacements[np.argmin(nodes[:, 0]), 0]
    assert stretch == pytest.approx(held_stretch, rel=0.02), "the stretch end to end is the pull's alone"
    # held nowhere, the strip carries the pull evenly, as laminate theory has it for 100 N/mm along its 0 degrees; held at one end, the
    # end's corners raise it
    plies = [Ply(material=library_material("im7-8552").lamina, angle_deg=a, thickness_m=PLY_MM * 1e-3) for a in LAYUP]
    theory = next(r.strength_ratio for r in first_ply_failure_summary(plies, Loads(Nx=PULL / (WIDTH * 1e-3))).results
                  if r.criterion == "max_stress")
    ratio = {name: min(w["lowest_strength_ratio"] for w in solved.answer["walls"]) for name, solved in (("free", free), ("held", held))}
    assert ratio["free"] == pytest.approx(theory, rel=1e-3) and ratio["held"] < ratio["free"], (ratio, theory)
    assert np.abs(free.displacements[:, 2]).max() <= 1e-9 * abs(stretch), "an in-plane pull of a balanced laminate bends nothing"


@pytest.mark.parametrize("why", ["unbalanced", "pressure", "buckling", "turning"])
def test_a_part_held_nowhere_needs_a_support_where_its_loads_do_not_balance_or_cannot_be_summed(strip, why):
    _, mapped = strip
    loads = setup(mapped)["loads"]
    more = {}
    if why == "unbalanced":
        loads[1]["force_N"] = [PULL * 1.01, 0, 0]
    elif why == "pressure":
        loads = [{"id": "L1", "is": "pressure", "on": ["W1"], "pressure_kPa": 2.0, "pushes_on": "side_a"}]
    elif why == "buckling":
        loads[0]["force_N"], loads[1]["force_N"] = [PULL, 0, 0], [-PULL, 0, 0]
        more = {"analysis": "buckling"}
    else:  # equal and opposite forces along y at the two ends: a couple, which turns the part
        loads[0]["force_N"], loads[1]["force_N"] = [0, -PULL, 0], [0, PULL, 0]
    checked = check_part_setup(mapped, setup(mapped, loads=loads, **more))
    assert checked["state"] == "incomplete"
    assert any(p["where"] == "supports" and "holds the part nowhere" in p["says"] for p in checked["problems"])


def test_a_strip_held_nowhere_stands_as_held_and_its_twin_solves_it_too(strip):
    """The answer's standing reads the holds the solve added as holding it (ADR-0186 amendment 6), never as a part the solver held by
    its numbers alone, and a second solver solves the same strip held at the same points (part_solve's reactions with no support)."""
    path, mapped = strip
    stated = setup(mapped)
    free = part_solve.solve(path, mapped, stated, element_size_mm=10.0)
    standing = standing_of(free.answer, mapped, stated)
    held = next(c for c in standing["checks"] if c["name"] == "held")
    assert (held["verdict"], held["says"]) == ("pass", WHOLE_SAYS)
    assert standing["trusted"], standing["opening"]
    if find_ccx() is None:
        pytest.skip("CalculiX not found")
    twin = second_solver_check(free, path, mapped, stated)
    assert twin["passed"], twin["says"]

