"""A part's lowest buckling factor found beside every answer that judges its plies alone (ADR-0202 amendment 7): a panel mostly pulled that
buckles far below its plies' strength is named, one whose plies fail first is cleared only where coarser meshes show the factor holds,
and the answer, its standing and its line say which comes first. The factors are laminated plate theory's in closed form, or the
buckling solve's own."""

from __future__ import annotations

import dataclasses
import math

import numpy as np
import pytest
from test_part_loads import MATERIAL
from test_plate_step import Drawn

from anisotropy_fea import part_settle, part_solve
from anisotropy_fea.mesher import gmsh_available
from anisotropy_fea.part_beside import carries, lowest_factor, put_beside
from anisotropy_fea.part_cases import solve_load_cases
from anisotropy_fea.part_job import solve_again, headline
from anisotropy_fea.part_map import read_part_map
from anisotropy_fea.part_standing import part_standing

PLY = 0.125
CROSS = (0, 90, 90, 0)


@pytest.fixture(scope="module")
def panel(tmp_path_factory):
    if gmsh_available() is None:
        pytest.skip("Gmsh is not available")
    made = {}

    def of(long: float, wide: float):
        if (long, wide) not in made:
            path = Drawn(tmp_path_factory.mktemp("panel")).write(lambda occ: occ.addRectangle(0, 0, 0, long, wide), "panel.step")
            made[long, wide] = path, read_part_map(path)
        return made[long, wide]

    return of


def edge(mapped: dict, **at) -> dict:
    (axis, value), = at.items()
    k = "xy".index(axis)
    found = next(e for e in mapped["walls"][0]["edges"] if abs(e["centre_mm"][k] - value) < 1e-6 and abs(e["centre_mm"][1 - k]) > 1e-6)
    return {"wall": "W1", "edge": found["id"]}


def loaded(mapped: dict, long: float, wide: float, nx: float, ny: float = 0.0, nxy: float = 0.0, angles=CROSS, **more) -> dict:
    """The panel with its four edges held out of its plane and the running loads nx, ny and nxy, N/mm, on them."""
    left, right, low, high = edge(mapped, x=0), edge(mapped, x=long), edge(mapped, y=0), edge(mapped, y=wide)
    forces = {"L1": (right, [nx * wide, nxy * wide, 0.0]), "L2": (left, [-nx * wide, -nxy * wide, 0.0]),
              "L3": (high, [nxy * long, ny * long, 0.0]), "L4": (low, [-nxy * long, -ny * long, 0.0])}
    return {"schema": "anisotropy.part-setup.v1",
            "regions": [{"id": "R1", "walls": ["W1"], "zero_degrees": [1, 0, 0],
                         "plies": [{"material": MATERIAL, "angle_degrees": a, "thickness_mm": PLY} for a in angles]}],
            "supports": [{"id": "S1", "on": [left, right, low, high], "holds": "held", "freedoms": ["z"]}],
            "loads": [{"id": key, "is": "edge force", "on": [on], "force_N": force} for key, (on, force) in forces.items() if any(force)], **more}


def bending(angles) -> np.ndarray:
    """D of a cross-ply stack, N m, plies in order."""
    from anisotropy_engine.library import library_material

    lamina, z, D = library_material(MATERIAL).lamina, -len(angles) * PLY * 0.5e-3, np.zeros((3, 3))
    share = 1.0 / (1.0 - lamina.nu12**2 * lamina.E2 / lamina.E1)
    for angle in angles:
        q1, q2 = (lamina.E1, lamina.E2) if angle == 0 else (lamina.E2, lamina.E1)
        Q = np.array([[share * q1, share * lamina.nu12 * lamina.E2, 0], [share * lamina.nu12 * lamina.E2, share * q2, 0], [0, 0, lamina.G12]])
        D += Q * ((z + PLY * 1e-3) ** 3 - z**3) / 3
        z += PLY * 1e-3
    return D


def in_closed_form(long: float, wide: float, nx: float, ny: float, angles=CROSS) -> float:
    """The simply supported cross-ply panel's lowest factor on running loads nx and ny, N/mm (laminated plate theory)."""
    D = bending(angles)
    found = []
    for m in range(1, 60):
        for n in range(1, 20):
            a, b = m * math.pi / (long * 1e-3), n * math.pi / (wide * 1e-3)
            pressed = -(nx * a * a + ny * b * b) * 1e3
            if pressed > 0:
                found.append((D[0, 0] * a**4 + 2 * (D[0, 1] + 2 * D[2, 2]) * a * a * b * b + D[1, 1] * b**4) / pressed)
    return min(found)


def answered(made: tuple, stated: dict, size: float | None, settle: bool = False):
    path, mapped = made
    solved = (part_settle.settle if settle else part_solve.solve)(path, mapped, stated, element_size_mm=size, most_elements=8000)
    before = {key: value for key, value in solved.answer.items() if key != "checks"}
    put_beside(solved, solve_again(path, mapped, stated, solved, 8000))
    assert {key: value for key, value in solved.answer.items() if key != "checks"} == before  # no number of the answer moves
    checks = [c for c in solved.answer["checks"] if c["name"] == "buckling"]
    assert len(checks) == 1
    return solved, checks[0], part_standing(solved.answer, mapped, stated)


def test_a_panel_pulled_along_and_pressed_a_little_across_buckles_first_and_the_answer_says_so(panel):
    """The pull is ten times the push, so nothing in the walls' forces told it; its plies carry many times what buckles it."""
    made, load = panel(500, 100), (100.0, -10.0)
    stated = loaded(made[1], 500, 100, *load)
    solved, check, standing = answered(made, stated, 10.0)
    expected = in_closed_form(500, 100, *load)
    assert check["factor"] == pytest.approx(expected, rel=0.03) and expected < 0.2 < 1 < carries(solved.answer)
    assert check["run"] and check["first"] and not check["passed"] and check["walls"] == ["W1"]
    assert "do not follow it there" in check["says"]
    assert not standing["trusted"] and next(c["verdict"] for c in standing["checks"] if c["name"] == "buckling") == "fail"
    assert standing["opening"].startswith(f"It buckles first, at {check['factor']:.3g} times the loads.")
    assert headline(solved.answer).endswith(f"it buckles first, at {check['factor']:.3g} times the loads")


def test_loads_the_panel_carries_but_buckle_it_before_its_plies_fail_give_the_lower_load(panel):
    made, load = panel(500, 100), (4.0, -0.4)
    stated = loaded(made[1], 500, 100, *load)
    solved, check, standing = answered(made, stated, 10.0)
    assert check["factor"] == pytest.approx(in_closed_form(500, 100, *load), rel=0.03)
    assert 1 < check["factor"] < carries(solved.answer) and check["first"] and not check["passed"]
    assert f"past {check['factor']:.3g} it bends out of its shape" in check["says"]
    assert next(c["verdict"] for c in standing["checks"] if c["name"] == "buckling") == "warn"


def test_a_panel_only_pulled_is_cleared_up_to_ten_times_the_load_its_plies_carry(panel):
    made = panel(500, 100)
    solved, check, standing = answered(made, loaded(made[1], 500, 100, 100.0), 10.0)
    assert check["passed"] and check["factor"] is None and not check["first"]
    assert check["searched_to"] == pytest.approx(10 * carries(solved.answer), rel=1e-6)
    assert "buckles first" not in headline(solved.answer) and "buckles first" not in standing["opening"]


def test_a_short_stiff_panel_is_cleared_only_where_coarser_meshes_show_the_factor_holds(panel):
    """20 by 10 mm of 8 plies pressed: it buckles a third above the load that fails its plies."""
    made, plies = panel(20, 10), CROSS + CROSS
    stated = loaded(made[1], 20, 10, -200.0, angles=plies)
    solved, check, _ = answered(made, stated, 1.0)
    assert check["factor"] > carries(solved.answer) and not check["first"]
    assert check["passed"] and 0 < check["left"] < 0.2 and "after its first ply fails" in check["says"]
    alone = part_solve.solve(*made, stated, element_size_mm=1.0)

    def refused(size):
        raise part_solve.PartSolveRefused("too coarse")

    put_beside(alone, refused)
    unknown = next(c for c in alone.answer["checks"] if c["name"] == "buckling")
    assert not unknown["passed"] and not unknown["first"] and unknown["left"] is None and "is not known" in unknown["says"]


def test_a_panel_that_buckles_first_is_named_on_a_coarse_mesh_as_on_a_fine_one(panel):
    """Moved along by its end and across by its sides: the share of its area past the push's limits used to turn the word off at one size."""
    made = panel(800, 400)
    for size in (40.0, 20.0):
        stated = loaded(made[1], 800, 400, 60.0, -9.0, 20.0)
        solved, check, _ = answered(made, stated, size)
        assert check["first"] and check["factor"] < 0.5 < carries(solved.answer), size


def test_the_settled_answer_uses_its_own_coarser_meshes(panel, monkeypatch):
    made = panel(20, 10)
    stated = loaded(made[1], 20, 10, -200.0, angles=CROSS + CROSS)
    path, mapped = made
    solved = part_settle.settle(path, mapped, stated, element_size_mm=1.5, most_elements=8000)
    sizes = [mesh.model.element_size_mm for mesh in solved.coarser]
    assert len(sizes) == 2 and sizes[0] > sizes[1] > solved.model.element_size_mm

    def never(size):
        raise AssertionError("a mesh was solved again")

    put_beside(solved, never)
    assert next(c for c in solved.answer["checks"] if c["name"] == "buckling")["passed"]


def test_the_load_case_that_buckles_is_named_though_another_governs_the_plies(panel):
    made = panel(500, 100)
    path, mapped = made
    stated = loaded(mapped, 500, 100, 100.0, -10.0)
    stated["patterns"] = [{"id": "LP1", "loads": ["L1", "L2"]}, {"id": "LP2", "loads": ["L3", "L4"]}]
    stated["cases"] = [{"id": "LC1", "sum": [{"pattern": "LP1", "factor": 2.0}]}, {"id": "LC2", "sum": [{"pattern": "LP2", "factor": 1.0}]}]
    solved, _, _ = solve_load_cases(path, mapped, stated, 10.0, most_elements=8000)
    assert solved.answer["governing_case"] == "LC1"
    put_beside(solved, solve_again(path, mapped, stated, solved, 8000))
    check = next(c for c in solved.answer["checks"] if c["name"] == "buckling")
    assert check["case"] == "LC2" and check["first"]
    assert check["factor"] == pytest.approx(in_closed_form(500, 100, 0.0, -10.0), rel=0.03)
    assert headline(solved.answer).endswith("times load case LC2")


def test_a_load_case_that_buckles_later_than_another_fails_the_plies_does_not_come_first(panel):
    """LC1 pulls until its plies fail at about half of it; LC2, a small push, buckles the part at more than its size, far under its own plies'
    strength. The part fails at the first of them, so nothing says it buckles first; the case is still named."""
    made = panel(300, 300)
    path, mapped = made
    stated = loaded(mapped, 300, 300, 10.0)
    stated["loads"].append({"id": "L9", "is": "edge force", "on": stated["loads"][0]["on"], "force_N": [-10.0, 0.0, 0.0]})
    stated["loads"].append({"id": "L8", "is": "edge force", "on": stated["loads"][1]["on"], "force_N": [10.0, 0.0, 0.0]})
    stated["patterns"] = [{"id": "LP1", "loads": ["L1", "L2"]}, {"id": "LP2", "loads": ["L8", "L9"]}]
    stated["cases"] = [{"id": "LC1", "sum": [{"pattern": "LP1", "factor": 100.0}]}, {"id": "LC2", "sum": [{"pattern": "LP2", "factor": 1.0}]}]
    solved, _, _ = solve_load_cases(path, mapped, stated, 20.0, most_elements=8000)
    put_beside(solved, solve_again(path, mapped, stated, solved, 8000))
    check = next(c for c in solved.answer["checks"] if c["name"] == "buckling")
    assert carries(solved.answer) < 1 < check["factor"] == pytest.approx(in_closed_form(300, 300, -10.0 / 300, 0.0), rel=0.05)
    assert (check["case"], check["strength_case"]) == ("LC2", "LC1") and check["case_first"] and not check["first"] and check["passed"]
    assert "under load case LC2 alone it buckles before its own first ply fails" in check["says"] and "at" in check["says"]
    assert "buckles first" not in headline(solved.answer)
    assert "buckles first" not in part_standing(solved.answer, mapped, stated)["opening"]


def test_a_mesh_too_coarse_for_the_wave_neither_clears_the_part_nor_gives_a_high_factor(panel):
    """A thin panel pulled and sheared buckles in short waves between its corners. On elements longer than half of one no factor is found,
    or one twice too high (1.85); finer meshes are solved until it shows. The factor is the fine mesh's own."""
    made, plies = panel(300, 300), (0, 0, 0, 0, 0, 0, 0, 0)
    stated = loaded(made[1], 300, 300, 100.0, 0.0, 30.0, angles=plies)
    fine = part_solve.solve(*made, stated, element_size_mm=8.0)
    best = lowest_factor(fine, fine.facet, 100.0)[0]
    assert best < 1 < carries(fine.answer)
    coarse, check, standing = answered(made, stated, 50.0)
    assert coarse.model.element_size_mm > 3 * check["size_mm"]
    assert check["first"] and not check["passed"] and check["factor"] == pytest.approx(best, rel=0.05)
    assert next(c["verdict"] for c in standing["checks"] if c["name"] == "buckling") == "fail"


def test_without_a_finer_mesh_a_coarse_ones_factor_is_the_most_it_can_be_and_none_found_clears_nothing(panel):
    made, plies = panel(300, 300), (0, 0, 0, 0, 0, 0, 0, 0)

    def refused(size):
        raise part_solve.PartSolveRefused("no other mesh")

    seen = {}
    for shear, size in ((30.0, 25.0), (5.0, 50.0)):
        stated = loaded(made[1], 300, 300, 100.0, 0.0, shear, angles=plies)
        solved = part_solve.solve(*made, stated, element_size_mm=size)
        put_beside(solved, refused)
        check = seen[shear] = next(c for c in solved.answer["checks"] if c["name"] == "buckling")
        assert not check["passed"] and not check["settled"]
        standing = part_standing(solved.answer, made[1], stated)
        assert next(c["verdict"] for c in standing["checks"] if c["name"] == "buckling") == "warn"
    assert seen[30.0]["first"] and "at no more than" in seen[30.0]["says"] and "a finer mesh can bring it lower" in seen[30.0]["says"]
    assert seen[5.0]["factor"] is None and "too coarse to show whether" in seen[5.0]["says"]


def test_how_far_a_mesh_holds_every_wave_is_the_walls_own_buckling_load_of_a_wave_two_elements_long(panel):
    """A panel pressed evenly along x: the lowest over the directions t of pi^2 D(t) / (2 h)^2 over the force across that wave, cos(t)^2 of
    it, D(t) laminated plate theory's bending stiffness along t."""
    from anisotropy_fea.facet_modes import reach

    made = panel(200, 100)
    solved = part_solve.solve(*made, loaded(made[1], 200, 100, -2.0), element_size_mm=10.0)
    D, c2 = bending(CROSS), np.cos(np.linspace(0.0, 1.5, 2000)) ** 2
    along = D[0, 0] * c2**2 + 2 * (D[0, 1] + 2 * D[2, 2]) * c2 * (1 - c2) + D[1, 1] * (1 - c2) ** 2
    shell = solved.facet.shell
    dx, dy = np.ptp(shell.nodes[shell.elements[0]], axis=0)[:2]  # every element alike
    wave = 2 * np.sqrt(dx**2 * c2 + dy**2 * (1 - c2))
    assert reach(solved.facet) == pytest.approx(float((along / c2 / wave**2).min()) * math.pi**2 / 2000.0, rel=0.03)
    pulled = part_solve.solve(*made, loaded(made[1], 200, 100, 2.0, 2.0), element_size_mm=10.0)
    assert reach(pulled.facet) == math.inf


def test_a_wall_pulled_hard_and_sheared_a_little_is_not_cleared_by_a_mesh_that_cannot_hold_its_waves(panel, monkeypatch):
    """Pulled 100 N/mm and sheared 4, a wall is pressed only within 2.3 degrees of the direction across the pull. Asked every 5 degrees no
    direction was pressed, no wave too short, and the part was cleared to 72.9 times its loads where a sine series gives 3.84."""
    from anisotropy_fea.facet_modes import reach

    monkeypatch.setattr("test_part_beside.PLY", 0.08)
    made, plies = panel(1000, 1000), (0, 0, 0, 0)
    stated = loaded(made[1], 1000, 1000, 100.0, 0.0, 4.0, angles=plies)
    solved = part_solve.solve(*made, stated)
    t, D = np.radians(np.linspace(80.0, 100.0, 20001)), bending(plies)
    c, s = np.cos(t), np.sin(t)
    pressed = -(100e3 * c**2 + 2 * 4e3 * s * c)
    along = D[0, 0] * c**4 + 2 * (D[0, 1] + 2 * D[2, 2]) * (s * c) ** 2 + D[1, 1] * s**4
    wave = 2 * float(np.ptp(solved.facet.shell.nodes[solved.facet.shell.elements[0]], axis=0)[0])
    at = pressed > 0
    assert reach(solved.facet) == pytest.approx(float((along[at] / pressed[at]).min()) * (math.pi / wave) ** 2, rel=0.04)

    def refused(size):
        raise part_solve.PartSolveRefused("no other mesh")

    put_beside(solved, refused)
    check = next(c for c in solved.answer["checks"] if c["name"] == "buckling")
    assert check["factor"] is None and not check["passed"] and not check["settled"] and "too coarse to show whether" in check["says"]


def test_a_search_started_from_another_meshs_lower_factor_ends_with_this_meshs_own(panel, monkeypatch):
    """The coarse mesh of a pulled panel buckles at 110 times its loads where a finer one does at 8: started under 8, a search among the
    modes nearest it, those of the loads reversed, did not end in a quarter of an hour."""
    monkeypatch.setattr("test_part_beside.PLY", 0.1)
    made = panel(1000, 1000)
    solved = part_solve.solve(*made, loaded(made[1], 1000, 1000, 100.0, 0.0, 4.2, angles=(0, 0, 0, 0)))
    alone = lowest_factor(solved, solved.facet, 174.0)[0]
    assert alone > 80
    assert lowest_factor(solved, solved.facet, 174.0, guess=8.2)[0] == pytest.approx(alone, rel=1e-6)


def test_past_its_time_the_check_asks_no_further_and_says_what_is_not_known(panel, monkeypatch):
    from anisotropy_fea import part_beside

    made = panel(300, 300)
    stated = loaded(made[1], 300, 300, 100.0, 0.0, 30.0, angles=(0,) * 8)
    solved = part_solve.solve(*made, stated, element_size_mm=25.0)
    monkeypatch.setattr(part_beside, "LIMIT_S", -1.0)
    put_beside(solved, lambda size: pytest.fail("a mesh was solved past the check's time"))
    check = next(c for c in solved.answer["checks"] if c["name"] == "buckling")
    assert not check["passed"] and not check["settled"] and check["factor"] is None
    assert check["says"].startswith("the time this check is given ran out before it could show whether the loads stated buckle the part")


def test_a_buckling_analysis_of_a_wall_pulled_and_sheared_a_little_runs_until_every_mode_it_asks_is_closed(panel):
    """Its modes lie close together and take more than the restarts a search beside an answer is given: with that limit put on both, this
    panel was refused though its factors could be found."""
    made = panel(1000, 1000)
    stated = loaded(made[1], 1000, 1000, 200.0, 0.0, 20.0, angles=(0, 45, -45, 90, 90, -45, 45, 0))
    found = part_solve.solve(*made, {**stated, "analysis": "buckling", "modes": 4}, element_size_mm=40.0).answer["buckling"]
    assert len(found["modes"]) == 4 and found["modes"][1]["factor"] < 1.01 * found["modes"][0]["factor"]
    solved = part_solve.solve(*made, stated, element_size_mm=40.0)
    assert lowest_factor(solved, solved.facet, 100.0)[0] == pytest.approx(found["lowest_factor"], rel=1e-4)


def test_a_buckling_solve_that_finds_none_on_a_coarse_mesh_says_none_only_as_far_as_the_mesh_holds_the_waves(panel):
    made = panel(300, 300)
    stated = loaded(made[1], 300, 300, 100.0, 0.0, 15.0, angles=(0, 0, 0, 0, 0, 0, 0, 0), analysis="buckling")
    answer = part_solve.solve(*made, stated, element_size_mm=50.0).answer
    check = next(c for c in answer["checks"] if c["name"] == "buckling")
    if answer["buckling"]["lowest_factor"] is None:
        assert answer["buckling"]["searched_to_factor"] < 1 and not check["passed"] and "too coarse to show" in check["says"]
        assert next(c["verdict"] for c in part_standing(answer, made[1], stated)["checks"] if c["name"] == "buckling") == "warn"
    else:
        pytest.fail("this mesh shows the wave: the case is too fine to test")


def test_a_fault_on_another_mesh_keeps_the_factor_found_on_the_answers_own(panel, monkeypatch):
    from anisotropy_fea import part_beside
    from anisotropy_fea.mesh import KernelError

    made = panel(500, 100)
    stated = loaded(made[1], 500, 100, 100.0, -10.0)
    solved, whole = part_solve.solve(*made, stated, element_size_mm=10.0), part_beside.lowest_factor

    def one_mesh(other, *args):
        if other is not solved:
            raise KernelError("no mode was found")
        return whole(other, *args)

    monkeypatch.setattr(part_beside, "lowest_factor", one_mesh)
    put_beside(solved, solve_again(*made, stated, solved, 8000))
    check = next(c for c in solved.answer["checks"] if c["name"] == "buckling")
    assert check["run"] and check["first"] and not check["settled"] and check["factor"] < 0.2


def test_a_panel_followed_to_failure_says_it_buckles_before_the_largest_load(panel):
    made = panel(200, 100)
    stated = loaded(made[1], 200, 100, -20.0, analysis="progressive")
    solved, check, standing = answered(made, stated, 20.0)
    assert check["factor"] == pytest.approx(in_closed_form(200, 100, -20.0, 0.0), rel=0.06)
    assert check["strength"] == pytest.approx(solved.answer["progressive"]["ultimate_factor"], rel=1e-5) and check["first"]
    assert not standing["trusted"] and standing["opening"].startswith("It buckles first")


def test_a_check_that_cannot_run_says_it_was_not_run(panel):
    from anisotropy_fea.mesh import KernelError
    from anisotropy_fea import part_beside

    made = panel(500, 100)
    solved = part_solve.solve(*made, loaded(made[1], 500, 100, 100.0), element_size_mm=25.0)

    def broken(*_, **__):
        raise KernelError("no modes")

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(part_beside, "buckling_modes", broken)
        put_beside(solved, lambda size: solved)
    check = next(c for c in solved.answer["checks"] if c["name"] == "buckling")
    assert check["run"] is False and "was not checked" in check["says"]
    unheld = dataclasses.replace(solved, facet=None, answer={**solved.answer, "checks": []})  # another solver's answer: nothing to ask
    put_beside(unheld, lambda size: solved)
    assert unheld.answer["checks"] == []
