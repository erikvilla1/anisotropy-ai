"""The study that refines a flat sheet's rings round its holes until its answer settles (ADR-0169 amendment 6), on stand-ins for the
part's solve: what it solves, when it stops, and what its check says. The solves themselves are `test_part_solve.py`'s."""

from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from anisotropy_fea import hole_study, part_hole_study
from anisotropy_fea.part_solve import HOLE_CHECK, ROUND_A_HOLE, PartSolveRefused, PartTooLarge, expected_elements

PART_MAP = {"walls": [{"id": "W1", "area_mm2": 250.0 * 1500.0 - math.pi * 25.0,
                       "holes": [{"id": "H1", "is": "round", "diameter_mm": 10.0}]}]}
SIZE = 13.0


def stand_in(ratio_at, element="CPS8R", refuse_from=None, plies=8, grows=lambda n: 1.0, refined=None):
    """A solve whose lowest ratio at `n` elements round the hole is `ratio_at(n)`, listing every count it is asked for; with `refined`,
    the setup refines the hole to that many elements round it, which a coarser count keeps (`part_solve.ring_edge` against `refine`)."""
    asked = []

    def solve_at(step, part_map, setup, size=None, workdir=None, ccx=None, most_elements=None, on_stage=None, round_a_hole=None,
                 size_rule=None):
        asked.append(ROUND_A_HOLE if round_a_hole is None else round_a_hole)
        n = max(asked[-1], refined or 0)
        if refuse_from is not None and n >= refuse_from:
            raise PartSolveRefused("The part's surfaces could not be meshed")
        elements = int(expected_elements(PART_MAP, SIZE, n) * grows(n))
        if most_elements is not None and elements > most_elements:
            raise PartTooLarge(f"At 13 mm the part's surfaces take {elements:,} elements", elements)
        model = SimpleNamespace(holes=[{"wall": "W1", "hole": "H1", "elements": n}], element_size_mm=SIZE, size_rule="the rule's",
                                round_a_hole=asked[-1])
        answer = {"mesh": {"element": element, "elements": elements},
                  "walls": [{"id": "W1", "lowest_strength_ratio": ratio_at(n)}],
                  "checks": [{"name": "equilibrium", "passed": True}, {"name": HOLE_CHECK, "passed": False, "walls": ["W1"]}],
                  "seconds": 1.0}
        setup_read = SimpleNamespace(regions=[SimpleNamespace(walls=("W1",), plies=(None,) * plies)], analysis="static")
        return SimpleNamespace(model=model, answer=answer, setup=setup_read)

    return solve_at, asked


def the_check(solved) -> dict:
    (check,) = [c for c in solved.answer["checks"] if c["name"] == HOLE_CHECK]
    return check


def test_a_series_that_closes_on_its_answer_one_way_stops_once_the_error_left_is_under_the_mark():
    """1.2 + 40/n^2: the third mesh's estimate is the factor of safety times the error Richardson's extrapolation leaves, and the study
    stops at the first three that put it under 0.5 %. The answer is that solve's, its check passed with the series and the estimate."""
    solve_at, asked = stand_in(lambda n: 1.2 + 40.0 / n**2)
    solved = part_hole_study.settle("part.step", PART_MAP, {}, solve_at=solve_at)
    check = the_check(solved)
    assert asked == [64, 96, 144]
    assert check["passed"] and check["settled"] and check["walls"] == [] and not check["at_the_limit"]
    assert [e["round"] for e in check["series"]] == asked and solved.model.round_a_hole == 144
    assert check["estimate"]["order"] == pytest.approx(2.0, abs=1e-6) and check["estimate"]["left"] < hole_study.SETTLED
    assert check["says"].startswith("refined round the holes until the answer settled: the lowest strength ratio of W1 read 1.21 at 64, "
                                    "1.204 at 96, 1.202 at 144 elements round each hole, and the error left in the last is estimated at ")
    assert [c["name"] for c in solved.answer["checks"]] == ["equilibrium", HOLE_CHECK], "the one mesh's check is replaced"


def test_a_hole_the_setup_refines_starts_the_series_at_the_count_its_refinement_gives_and_says_the_counts_meshed():
    """A practice problem (2026-12-10) refined its holes past 64 round: the study asked 64 and 96 of a mesh the refinement already
    held at more, solved the same mesh twice and called a series not moving one way not known. It starts at the count the first
    mesh has round its holes, every mesh after finer by `RATIO`, and its words give the counts meshed."""
    solve_at, asked = stand_in(lambda n: 1.2 + 40.0 / n**2, refined=126)
    solved = part_hole_study.settle("part.step", PART_MAP, {}, solve_at=solve_at)
    check = the_check(solved)
    assert asked[0] == ROUND_A_HOLE and asked[1:] == [189, 284][: len(asked) - 1] and len(asked) == 3
    assert [e["round"] for e in check["series"]] == [126, 189, 284] and check["passed"] and check["settled"]
    assert " at 126, " in check["says"] and " at 284 elements round each hole" in check["says"]


def test_a_series_that_swings_up_and_down_stops_there_not_known_with_the_meshes_that_show_it():
    """ADR-0169 amendment 6: an answer that turned back twice in a row moves up and down, so no three in a row move one way and the
    rule cannot estimate it: the study stops there rather than refine to the ceiling, says so in words, and the answer is not known
    from this mesh, the four meshes that swing shown."""
    solve_at, asked = stand_in(lambda n: 1.2 + 40.0 / n**2 + (5e-3 if n == 144 else 0.0))
    check = the_check(part_hole_study.settle("part.step", PART_MAP, {}, solve_at=solve_at))
    assert asked == [64, 96, 144, 216], "down, up, down: two reversals in a row"
    assert check["swung"] and not check["settled"] and not check["passed"] and not check["at_the_limit"] and check["walls"] == ["W1"]
    assert check["says"].startswith("refined round the holes until the answer stopped moving one way: the lowest strength ratio of W1 "
                                    "read 1.21 at 64, 1.204 at 96, 1.207 at 144, 1.201 at 216 elements round each hole, up and down by ")
    assert check["says"].endswith("% at most, so the error left cannot be estimated, and it is not known from this mesh")
    assert not part_hole_study.swinging([{"ratio": r} for r in (1.0, 0.99, 0.995, 0.996)]), "one reversal is not a swing"
    assert not part_hole_study.swinging([{"ratio": r} for r in (1.0, 0.99, 0.99, 0.995)]), "a still step turns nothing"


def test_a_series_that_neither_settles_nor_swings_stops_at_the_most_meshes_the_study_solves_not_known():
    """ADR-0169 amendment 6: an answer that creeps one way with steps that grow, as a mesh's noise can at a part in 10,000, never
    settles and never swings; the study stops at `MOST_MESHES`, well within the ceiling, and the answer is not known from this mesh."""
    solve_at, asked = stand_in(lambda n: 1.2 + 1e-4 * n / 64)
    check = the_check(part_hole_study.settle("part.step", PART_MAP, {}, solve_at=solve_at))
    assert asked == [64, 96, 144, 216, 324, 486] and len(asked) == part_hole_study.MOST_MESHES
    assert check["capped"] and not check["swung"] and not check["settled"] and not check["at_the_limit"] and check["walls"] == ["W1"]
    assert check["says"].startswith("refined round the holes in 6 meshes, the most the study solves, the lowest strength ratio of W1 "
                                    "has not settled: it read 1.2 at 216, 1.201 at 324, 1.201 at 486 elements round each hole, within "
                                    "0.035 % of each other, and the three do not move one way with shrinking steps, so the error left cannot be estimated, ")
    assert check["says"].endswith(", and it is not known from this mesh")


def test_a_series_that_has_not_settled_at_the_ceiling_is_not_known_with_the_three_that_end_at_the_largest_count_that_fits():
    """1.2 + 0.5/sqrt(n) closes too slowly to settle within the ceiling: the study solves the three ending at the largest count that
    fits, and the answer is not known from this mesh. Its check names the wall and lists the three."""
    most = expected_elements(PART_MAP, SIZE, 400)
    solve_at, asked = stand_in(lambda n: 1.2 + 0.5 / math.sqrt(n))
    solved = part_hole_study.settle("part.step", PART_MAP, {}, most_elements=most, solve_at=solve_at)
    check = the_check(solved)
    spare = part_hole_study.GROWN_SPARE
    finest = part_hole_study.largest_fitting(lambda n: expected_elements(PART_MAP, SIZE, n) * spare <= most, 324)
    assert expected_elements(PART_MAP, SIZE, finest) * spare <= most < expected_elements(PART_MAP, SIZE, finest + 1) * spare
    assert not check["passed"] and not check["settled"] and check["at_the_limit"] and check["walls"] == ["W1"]
    assert [e["round"] for e in check["series"]] == [round(finest / 2.25), round(finest / 1.5), finest]
    assert [e["round"] for e in check["solves"]] == [64, 96, 144, 216, 324]
    assert solved.model.round_a_hole == finest
    assert check["says"].startswith(f"refined round the holes as far as {check['most']:,} elements allow, the lowest strength ratio of W1 "
                                    "has not settled: it read ")
    assert check["says"].endswith("so it is not known from this mesh")
    assert not check["fails_all_the_same"]


def test_a_ply_that_fails_on_a_series_falling_at_every_step_fails_all_the_same():
    """Below 1 and lower at every finer mesh: whether the answer settles is not known, but a finer mesh fails the ply all the same."""
    most = expected_elements(PART_MAP, SIZE, 400)
    solve_at, _ = stand_in(lambda n: 0.9 + 0.5 / math.sqrt(n))
    check = the_check(part_hole_study.settle("part.step", PART_MAP, {}, most_elements=most, solve_at=solve_at))
    assert not check["settled"] and check["fails_all_the_same"]
    assert check["says"].endswith("so whether it holds is not known from this mesh, though a ply fails all the same: every finer mesh read it lower")


def test_a_part_that_cannot_be_meshed_finer_ends_its_study_not_known():
    solve_at, asked = stand_in(lambda n: 1.2 + 0.5 / math.sqrt(n), refuse_from=200)
    solved = part_hole_study.settle("part.step", PART_MAP, {}, solve_at=solve_at)
    check = the_check(solved)
    assert asked == [64, 96, 144, 216]
    assert not check["settled"] and solved.model.round_a_hole == 144
    assert check["says"].startswith("refined round the holes until the part could not be meshed finer, the lowest strength ratio of W1 has not settled")


def test_a_ring_whose_mesh_passes_the_ceiling_though_its_estimate_fitted_ends_the_series_at_the_largest_count_below_it():
    """The elements a mesh holds are estimated before it is made: where a finer ring's mesh passes the ceiling all the same, the study
    takes the elements the refused mesh held over its estimate, and solves the three that end at the largest count that then fits."""
    grows = lambda n: 1.0 if n < 300 else 1.3  # noqa: E731  past 300 round, a mesh holds 30 % more than its estimate
    most = int(expected_elements(PART_MAP, SIZE, 324) * 1.2)  # 324 round fits by its estimate and the spare, and not as meshed
    solve_at, asked = stand_in(lambda n: 1.2 + 0.5 / math.sqrt(n), grows=grows)
    check = the_check(part_hole_study.settle("part.step", PART_MAP, {}, most_elements=most, solve_at=solve_at))
    finest = check["series"][-1]["round"]
    assert asked[:5] == [64, 96, 144, 216, 324] and asked.count(324) == 1
    assert check["at_the_limit"] and not check["settled"] and finest < 324  # the overrun is taken for every finer count
    assert expected_elements(PART_MAP, SIZE, finest) * 1.3 <= most < expected_elements(PART_MAP, SIZE, finest + 1) * 1.3
    assert check["says"].startswith(f"refined round the holes as far as {check['most']:,} elements allow")


def test_our_shells_rings_are_refined_as_the_plane_stress_layers_are():
    """ADR-0182 amendment 8: a part with a hole answered by our shell (MITC4) is refined by the same rule as one plane-stress layer."""
    for element in part_hole_study.REFINED:
        solve_at, asked = stand_in(lambda n: 1.2 + 0.2 * (64 / n) ** 2, element=element)
        assert the_check(part_hole_study.settle("part.step", PART_MAP, {}, solve_at=solve_at))["name"] == HOLE_CHECK
        assert asked[:3] == [64, 96, 144], element
    assert part_hole_study.REFINED == ("CPS8R", "MITC4")


def test_a_part_solved_as_shells_or_with_no_hole_is_solved_once():
    """CalculiX's shells read differently on elements much smaller than the laminate's thickness (amendment 5): one solve, its one mesh's
    check."""
    solve_at, asked = stand_in(lambda n: 1.2, element="S8R")
    solved = part_hole_study.settle("part.step", PART_MAP, {}, solve_at=solve_at)
    assert asked == [64] and the_check(solved) == {"name": HOLE_CHECK, "passed": False, "walls": ["W1"]}
    solve_at, asked = stand_in(lambda n: None)
    part_hole_study.settle("part.step", PART_MAP, {}, solve_at=solve_at)
    assert asked == [64], "no ratio beside the holes: nothing to settle"


def test_the_study_tells_the_job_its_stage_once_and_keeps_the_first_solves_size_and_rule():
    seen, stages = [], []

    def solve_at(*args, **kwargs):
        seen.append((args[3], kwargs.get("size_rule"), args[7] is None))
        return inner(*args, **kwargs)

    inner, _ = stand_in(lambda n: 1.2 + 40.0 / n**2)
    part_hole_study.settle("part.step", PART_MAP, {}, on_stage=stages.append, solve_at=solve_at)
    assert stages == ["settle"], "the first solve tells its own stages to the job; the study's solves tell none"
    assert seen == [(None, None, False), (SIZE, "the rule's", True), (SIZE, "the rule's", True)]


def test_a_thick_laminate_s_ceiling_is_lowered_as_its_solve_lowers_it():
    """The study's ceiling is the solve's, lowered for laminates of more than 8 plies (`part_solve.most_elements_for`)."""
    solve_at, _ = stand_in(lambda n: 1.2 + 0.5 / math.sqrt(n), plies=32)
    check = the_check(part_hole_study.settle("part.step", PART_MAP, {}, most_elements=30_000, solve_at=solve_at))
    assert check["most"] < 30_000


@pytest.mark.skipif(__import__("anisotropy_fea.mesher", fromlist=["gmsh_available"]).gmsh_available() is None, reason="Gmsh is not available")
def test_a_made_up_strip_whose_hole_is_refined_is_studied_from_the_refined_mesh_up(tmp_path):
    """A made-up [0/90/0/90]s strip, 200 by 40 mm with an 8 mm hole, clamped at one end and pulled at the other, its hole refined to
    0.3 mm (about 84 elements round): the study's first mesh is the refined one, each after it 1.5 times finer round the hole, and
    its words give the counts meshed. (Whether it settles is the study's own verdict: at 4 mm elsewhere this one turns back and is
    said not known; refined to 0.2 mm with 2.5 mm elsewhere, a run made for this change settled within 0.1 % of the strip
    without the refinement.)"""
    from test_part_solve import CROSS_PLY, setup
    from test_plate_step import Drawn

    from anisotropy_fea.part_map import read_part_map
    from anisotropy_fea.part_settle import settle

    def strip(occ):
        occ.cut([(2, occ.addRectangle(0, 0, 0, 200, 40))], [(2, occ.addDisk(100, 20, 0, 4, 4))])

    path = Drawn(tmp_path).write(strip, "strip.step")
    mapped = read_part_map(path)
    edges = mapped["walls"][0]["edges"]
    end = {round(e["centre_mm"][0]): e["id"] for e in edges if abs(e["centre_mm"][1] - 20) < 1e-6}
    hole = mapped["walls"][0]["holes"][0]["id"]
    stated = setup(["W1"], CROSS_PLY, [{"id": "S1", "on": [{"wall": "W1", "edge": end[0]}], "holds": "clamped"}],
                   [{"id": "L1", "is": "edge force", "on": [{"wall": "W1", "edge": end[200]}], "force_N": [20000.0, 0.0, 0.0]}],
                   refine=[{"id": "F1", "wall": "W1", "hole": hole, "size_mm": 0.3}])
    solved = settle(path, mapped, stated, element_size_mm=4.0)
    check = the_check(solved)
    rounds = [e["elements_round"] for e in check["series"]]
    assert rounds[0] >= 80 and all(b / a == pytest.approx(part_hole_study.RATIO, rel=0.03) for a, b in zip(rounds, rounds[1:]))
    assert rounds[0] < 100 and f" at {rounds[-1]} elements round each hole" in check["says"], check["says"]
