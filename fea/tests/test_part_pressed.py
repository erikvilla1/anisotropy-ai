"""An answer on a wall its loads push says beside itself that its buckling was not checked (ADR-0202 amendment 5): a static answer and
plies followed to failure, on every shell that answers a part and in every load case; a pull, a pull beside a hole and a wall that
only bends say nothing of it, and no number of any answer changes."""

from __future__ import annotations

import dataclasses
import shutil

import numpy as np
import pytest
from test_part_loads import CROSS_PLY, GRAVITY, LENGTH, MATERIAL, PLY_MM, SHELLS, setup, strip, tip  # noqa: F401
from test_part_progressive import pulled_by_its_end
from test_plate_step import Drawn

from anisotropy_fea import part_solve
from anisotropy_fea.mesher import gmsh_available
from anisotropy_fea.part_cases import solve_load_cases
from anisotropy_fea.part_map import read_part_map
from anisotropy_fea.part_pressed import membrane_forces, not_checked, pressed_walls
from anisotropy_fea.part_standing import part_standing


def along(mapped: dict, force: list[float]) -> dict:
    return setup(mapped, [{"id": "L1", "is": "edge force", "on": [{"wall": "W1", "edge": tip(mapped)["id"]}], "force_N": force}])


def said(answer: dict) -> dict | None:
    return next((c for c in answer["checks"] if c["name"] == "buckling"), None)


@pytest.mark.parametrize("shell", SHELLS)
def test_a_pushed_strip_says_its_buckling_was_not_checked_and_a_pulled_or_bent_one_does_not(strip, shell):  # noqa: F811
    path, mapped = strip
    pushed = part_solve.solve(path, mapped, along(mapped, [-100.0, 0, 0]), element_size_mm=5.0, shell=shell)
    check = said(pushed.answer)
    assert check["run"] is False and check["passed"] is False and check["walls"] == ["W1"]
    assert check["says"] == not_checked(["W1"], "static")["says"] and "ask for the load it buckles at" in check["says"]
    N = membrane_forces(pushed.model, pushed.setup, pushed.points)
    assert N[len(N) // 2, 0] == pytest.approx(-100.0 / 20e-3, rel=0.02)  # the push over the width, N/m, by equilibrium
    standing = part_standing(pushed.answer, mapped, along(mapped, [-100.0, 0, 0]))
    assert next(c["verdict"] for c in standing["checks"] if c["name"] == "buckling") == "warn"
    assert "was not checked" in standing["opening"]
    for load in ([100.0, 0, 0], [0, 0, 1.0]):
        assert said(part_solve.solve(path, mapped, along(mapped, load), element_size_mm=5.0, shell=shell).answer) is None
    sheared = part_solve.solve(path, mapped, along(mapped, [0, 100.0, 0]), element_size_mm=5.0, shell=shell)
    assert said(sheared.answer)["walls"] == ["W1"]  # shear pushes along a diagonal, and the strip's one side is pushed as it bends


def test_solid_plies_say_it_too_and_a_buckling_solve_keeps_its_own_check(strip):  # noqa: F811
    path, mapped = strip
    made = along(mapped, [-10.0, 0, 0])
    if shutil.which("ccx"):
        assert said(part_solve.solve(path, mapped, {**made, "elements": "solid"}, element_size_mm=5.0).answer)["run"] is False
    found = [c for c in part_solve.solve(path, mapped, {**made, "analysis": "buckling"}, element_size_mm=5.0).answer["checks"] if c["name"] == "buckling"]
    assert len(found) == 1 and "run" not in found[0]


def test_a_strip_pushed_to_failure_is_not_to_be_trusted_until_its_buckling_is_checked(strip):  # noqa: F811
    path, mapped = strip
    for move, pushed in ((-4.0, True), (4.0, False)):
        made = pulled_by_its_end(mapped, move)
        answer = part_solve.solve(path, mapped, made, element_size_mm=10.0).answer
        standing = part_standing(answer, mapped, made)
        assert (said(answer) is not None) is pushed
        if pushed:
            assert "before its plies fail" in said(answer)["says"] and not standing["trusted"]


@pytest.mark.parametrize("hole_mm", (6, 24))
def test_a_coupon_pulled_past_a_hole_says_nothing_of_buckling(tmp_path, hole_mm):
    """The hole's own push beside it, along the pull, is not the loads' push: up to a hole two thirds as wide as its coupon."""
    if gmsh_available() is None:
        pytest.skip("Gmsh is not available")
    path = Drawn(tmp_path).write(lambda occ: occ.cut([(2, occ.addRectangle(0, 0, 0, LENGTH, 36))], [(2, occ.addDisk(100, 18, 0, hole_mm / 2, hole_mm / 2))])[0][0][1],
                                 "hole.step")
    mapped = read_part_map(path)
    assert said(part_solve.solve(path, mapped, along(mapped, [1000.0, 0, 0]), element_size_mm=4.0).answer) is None
    assert said(part_solve.solve(path, mapped, along(mapped, [-1000.0, 0, 0]), element_size_mm=4.0).answer) is not None


def test_a_wall_pushed_in_any_load_case_is_named_beside_the_answer_for_them_all(strip):  # noqa: F811
    path, mapped = strip
    made = along(mapped, [100.0, 0, 0])
    made["patterns"] = [{"id": "LP1", "name": "pull", "loads": ["L1"]}]
    made["cases"] = [{"id": "LC1", "name": "pull", "sum": [{"pattern": "LP1", "factor": 3.0}]},
                     {"id": "LC2", "name": "push", "sum": [{"pattern": "LP1", "factor": -0.5}]}]
    solved, _, _ = solve_load_cases(path, mapped, made, element_size_mm=5.0)
    assert solved.answer["governing_case"] == "LC1" and said(solved.answer)["walls"] == ["W1"]
    made["cases"] = made["cases"][:1]
    assert said(solve_load_cases(path, mapped, made, element_size_mm=5.0)[0].answer) is None


def test_the_forces_are_the_plies_stresses_through_the_thickness_whatever_their_angle(strip):  # noqa: F811
    path, mapped = strip
    made = along(mapped, [-100.0, 0, 0])
    made["regions"][0]["plies"] = [{"material": MATERIAL, "angle_degrees": a, "thickness_mm": PLY_MM} for a in (30, -45, 60, 0)]
    solved = part_solve.solve(path, mapped, made, element_size_mm=5.0)
    N = membrane_forces(solved.model, solved.setup, solved.points)
    at = solved.model.mesh.nodes[solved.model.mesh.elements].mean(axis=1)[:, 0]
    middle = (at > 0.08) & (at < 0.12)
    assert np.allclose(N[middle].mean(axis=0), [-5000.0, 0, 0], atol=60)


def test_a_wall_pulled_one_way_and_pushed_a_little_across_is_named(strip):  # noqa: F811
    """A push of a fifth of the pull over the whole wall counts, where the same push beside a hole does not."""
    path, mapped = strip
    made = along(mapped, [100.0, 0, 0])
    solved = part_solve.solve(path, mapped, made, element_size_mm=5.0)
    assert pressed_walls(solved.model, solved.setup, solved.points) == []
    across = solved.points.stress_12.copy()
    pull = float(np.abs(across[:, 0]).max())
    turned = np.isclose(solved.points.stress_12[:, 0], solved.points.stress_12[:, 0].min(), rtol=0.5)
    across[turned, 0] -= 0.4 * pull  # the plies at 90 degrees pushed along their fibres: across the strip
    assert pressed_walls(solved.model, solved.setup, dataclasses.replace(solved.points, stress_12=across)) == ["W1"]
