"""The study that refines the whole mesh of a part our shell answers, the element size and the rows across its narrow walls together,
until its displacement settles (ADR-0182 amendment 10), on stand-ins for the part's solve: what it solves, when it stops, what it
reads and what its check says. A real part's series is in `test_part_shell.py`."""

from __future__ import annotations

import math
from types import SimpleNamespace

import numpy as np
import pytest

from anisotropy_fea import facet_shell, hole_study, part_settle
from anisotropy_fea.part_job import headline
from anisotropy_fea.part_settle import DISPLACEMENT_CHECK
from anisotropy_fea.part_solve import HOLE_CHECK, MESH_CHECK, ROUND_A_HOLE, PartSolveRefused, PartTooLarge, expected_elements

SIDE = 400.0  # a square wall of our own, mm: 2,000 elements at the 8.9 mm size, the default's count
PART_MAP = {"walls": [{"id": "W1", "area_mm2": SIDE * SIDE, "size_mm": [SIDE, SIDE], "edges": [{}] * 4}]}
SIZE = 8.9
ROWS = 21
TIP = SIDE * 1e-3  # the nodes lie along x, m; the largest displacement at the far end


def stand_in(moved_at, element="MITC4", probes=None, spike_at=None, ratio_at=None, plies=8, joint=0.0, analysis="static", strength=None,
             coarsest=None, factor_at=None, reversed_at=None):
    """A solve whose nodes along a line move `moved_at(size)` mm at the far end, in proportion along it, listing every size and rows
    it is asked for. `probes` maps a probe to its displacement at a size; `spike_at`, a point force's point (m) whose node moves as the
    mesh's own, more as the size shrinks; `ratio_at(round, size)`, the lowest strength ratio beside a hole, for a part with one;
    `strength(size)`, the wall's lowest strength ratio on a part with none; `coarsest`, the largest size the part can be meshed at;
    `factor_at(size)` and `reversed_at(size)`, a buckling answer's lowest factor and its loads reversed' (with `analysis` "buckling"),
    the first raised by `joint` where the corners' check solves it again."""
    asked = []

    def solve_at(step, part_map, setup, size=None, workdir=None, ccx=None, most_elements=None, on_stage=None, round_a_hole=None,
                 size_rule=None, across=None, model=None, drilling=None):
        size = model.element_size_mm if model is not None else SIZE if size is None else size
        n = ROUND_A_HOLE if round_a_hole is None else round_a_hole
        rows = ROWS if across is None else across
        if coarsest is not None and size > coarsest * (1 + 1e-9):
            raise PartSolveRefused(f"The part cannot be meshed at {size:g} mm")
        if drilling is None:  # the corners' check solves the answer's mesh again: no mesh of the series
            asked.append((size, rows, n))
        elements = expected_elements(PART_MAP, size)
        if most_elements is not None and elements > most_elements:
            raise PartTooLarge(f"At {size:g} mm the part's surfaces take {elements:,} elements", elements)
        x = np.linspace(0.0, TIP, 41)
        nodes = np.column_stack([x, np.zeros_like(x), np.zeros_like(x)])
        moved = moved_at(size) * x / TIP * (1.0 if drilling is None else 1.0 - joint)
        points = {}
        if spike_at is not None:
            nodes = np.vstack([nodes, spike_at])
            moved = np.append(moved, moved_at(size) * (1.2 + 0.1 * math.log(SIZE / size)))
            points = {"L1": SimpleNamespace(point=np.asarray(spike_at))}
        displacements = np.column_stack([np.zeros_like(moved), np.zeros_like(moved), moved * 1e-3])
        worst = int(np.argmax(moved))
        model = SimpleNamespace(holes=[{"wall": "W1", "hole": "H1", "elements": n}] if ratio_at else [], element_size_mm=size,
                                size_rule="the rule's", round_a_hole=n, across=rows, laid_across={"W1": rows + rows % 2},
                                mesh=SimpleNamespace(nodes=nodes))
        answer = {"mesh": {"element": element, "elements": elements},
                  "displacement": {"largest_mm": float(moved[worst]), "wall": "W1", "at_mm": list(nodes[worst] * 1e3)},
                  "probes": [{"id": p, "displacement_mm": [0.0, 0.0, at(size)]} for p, at in (probes or {}).items()],
                  "walls": [{"id": "W1", "lowest_strength_ratio": ratio_at(n, size) if ratio_at else strength(size) if strength else 2.0, "criterion": "tsai_wu", "ply": 1}],
                  "checks": [{"name": "equilibrium", "passed": True}] + ([{"name": HOLE_CHECK, "passed": False, "walls": ["W1"]}] if ratio_at else []),
                  "seconds": 1.0}
        if factor_at is not None:
            answer["analysis"] = "buckling"
            lowest = factor_at(size)
            answer["buckling"] = {"lowest_factor": None if lowest is None else lowest * (1.0 if drilling is None else 1.0 + joint), "modes": [],
                                  "reversed_lowest_factor": None if reversed_at is None else reversed_at(size)}
        setup_read = SimpleNamespace(regions=[SimpleNamespace(walls=("W1",), plies=(None,) * plies)], analysis=analysis)
        return SimpleNamespace(model=model, answer=answer, setup=setup_read, displacements=displacements,
                               applied=SimpleNamespace(points=points))

    return solve_at, asked


@pytest.fixture
def read_standing(monkeypatch):
    """A stand-in's answer has no standing to read: one with no singular point, or the one a test gives."""
    def give(checks=()):
        monkeypatch.setattr(part_settle, "standing_of", lambda answer, part_map, setup: {"checks": list(checks)})
    give()
    return give


def the_check(solved) -> dict:
    (check,) = [c for c in solved.answer["checks"] if c["name"] == DISPLACEMENT_CHECK]
    return check


def test_a_displacement_that_closes_at_second_order_settles_on_three_meshes_and_the_answer_is_the_finest():
    """1 - 0.02 (s/8.9)^2 mm: the third mesh's estimate is under 0.5 %, so the study stops there, and the part is answered by that mesh,
    its elements 1.5 and 2.25 times smaller than the first's and its narrow walls in 1.5 and 2.25 times as many rows."""
    solve_at, asked = stand_in(lambda s: 1.0 - 0.02 * (s / SIZE) ** 2)
    solved = part_settle.settle("part.step", PART_MAP, {}, solve_at=solve_at, coarser_first=False)
    check = the_check(solved)
    assert [(round(s, 4), rows) for s, rows, _ in asked] == [(8.9, 21), (5.9333, 32), (3.9556, 47)]
    assert check["passed"] and check["settled"] and not check["at_the_limit"] and not check["rough"]
    assert solved.model.element_size_mm == pytest.approx(SIZE / 2.25, abs=1e-5) and check["left"] < hole_study.SETTLED
    assert [m["size_mm"] for m in check["meshes"]] == [8.9, 5.93333, 3.95556] and check["meshes"][-1]["rows"] == 48
    assert check["says"].startswith("refined whole, the element size and the rows across narrow walls together, until the displacement "
                                    "settled: the largest displacement read 0.98 mm, 0.99111 mm, 0.99605 mm with elements of 8.9, 5.93, "
                                    "3.96 mm, and the error left in the last is estimated at ")
    assert [c["name"] for c in solved.answer["checks"]] == ["equilibrium", DISPLACEMENT_CHECK]
    assert headline(solved.answer).endswith("the largest displacement is 0.996 mm on wall W1"), "a settled displacement adds nothing"


def test_the_study_tries_two_coarser_meshes_first_and_a_part_settled_and_steady_there_is_answered_by_its_first_mesh(read_standing):
    """ADR-0182 amendment 19: the same part as above. The two coarser meshes and the answer's own are the three the rule needs; the
    displacement's estimate is under the mark on them and the wall's strength ratio does not move, so nothing finer is solved and the
    part's answer is the mesh it was first solved on."""
    solve_at, asked = stand_in(lambda s: 1.0 - 0.003 * (s / SIZE) ** 2)
    solved = part_settle.settle("part.step", PART_MAP, {}, solve_at=solve_at)
    check = the_check(solved)
    assert [(round(s, 4), rows) for s, rows, _ in asked] == [(8.9, 21), (13.35, 14), (20.025, 9)]
    assert check["passed"] and check["settled"] and check["coarser"] and not check["at_the_limit"] and not check["capped"]
    assert [m["size_mm"] for m in check["meshes"]] == [20.025, 13.35, 8.9] and solved.model.element_size_mm == 8.9
    assert check["left"] == pytest.approx(1.25 * 0.003 / 0.997, rel=1e-6) and check["order"] == pytest.approx(2.0, abs=1e-6)
    assert check["says"].startswith("solved on two coarser meshes as well, the element size and the rows across narrow walls together, "
                                    "and the displacement had settled: the largest displacement read ")
    assert "refined" not in check["says"]


def test_a_strength_ratio_still_moving_between_the_coarser_meshes_sends_the_study_on_to_the_meshes_it_always_solved(read_standing):
    """The displacement settles on the coarser three, but the wall's lowest strength ratio moves 1 % from the mesh before to the
    answer's, as beside a held joint: the series does not end early. It ends where it always did, on the third mesh from the answer's
    size, judged by the displacement alone, and its check is the one the study gave before the amendment."""
    moved, strength = (lambda s: 1.0 - 0.003 * (s / SIZE) ** 2), (lambda s: 2.0 + 0.06 * s / SIZE)
    solve_at, asked = stand_in(moved, strength=strength)
    check = the_check(solved := part_settle.settle("part.step", PART_MAP, {}, solve_at=solve_at))
    assert [round(s, 4) for s, _, _ in asked] == [8.9, 13.35, 20.025, 5.9333, 3.9556]
    assert not check["coarser"] and check["settled"] and solved.model.element_size_mm == pytest.approx(3.95556)
    before, _ = stand_in(moved, strength=strength)
    old = the_check(part_settle.settle("part.step", PART_MAP, {}, solve_at=before, coarser_first=False))
    drop = ("seconds", "coarser", "solves")  # `solves` lists the coarser two as well

    def kept(given: dict) -> dict:  # without what the clock measured, here and in the joints' check: two runs never take the same time
        return {k: kept(v) if isinstance(v, dict) else v for k, v in given.items() if k not in drop}

    assert kept(check) == kept(old)


def test_steady_asks_the_mesh_check_the_standings_singular_points_and_each_walls_strength_ratio_against_the_mesh_before(read_standing):
    def of(ratio, mesh_passed=True, wall="W1"):
        return SimpleNamespace(answer={"walls": [{"id": wall, "lowest_strength_ratio": ratio}],
                                       "checks": [{"name": MESH_CHECK, "passed": mesh_passed}]})

    def steady(before, last):
        return part_settle.steady(before, last, PART_MAP, {})

    assert steady(of(2.0), of(2.009)) and not steady(of(2.0), of(2.011))
    assert not steady(of(2.0), of(2.0, mesh_passed=False)), "a finer mesh could pass the mesh check where this one does not"
    assert steady(of(None), of(None)) and not steady(of(None), of(2.0)) and not steady(of(2.0), of(None))
    read_standing([{"name": "singular point", "verdict": "warn"}])
    assert not steady(of(2.0), of(2.0)), "a finer mesh could read the lowest ratio clear of the singular point"
    read_standing([{"name": "singular point", "verdict": "pass"}, {"name": "linear", "verdict": "warn"}])
    assert steady(of(2.0), of(2.0)), "a warning no mesh changes does not hold the study"


def test_a_standing_that_cannot_be_read_never_ends_the_study_early():
    solve_at, asked = stand_in(lambda s: 1.0 - 0.003 * (s / SIZE) ** 2)
    check = the_check(part_settle.settle("part.step", PART_MAP, {}, solve_at=solve_at))
    assert [round(s, 4) for s, _, _ in asked] == [8.9, 13.35, 20.025, 5.9333, 3.9556] and not check["coarser"] and check["settled"]


def test_a_displacement_not_settled_on_the_coarser_meshes_is_refined_until_it_is(read_standing):
    """Closing at first order from 0.3 %: not under the mark on the coarser three, nor with one finer mesh; with two it is, at the size
    the study always ended on."""
    solve_at, asked = stand_in(lambda s: 1.0 - 0.003 * (s / SIZE))
    check = the_check(solved := part_settle.settle("part.step", PART_MAP, {}, solve_at=solve_at))
    assert [round(s, 4) for s, _, _ in asked] == [8.9, 13.35, 20.025, 5.9333, 3.9556]
    assert check["settled"] and not check["coarser"] and [m["size_mm"] for m in check["meshes"]] == [8.9, 5.93333, 3.95556]
    assert check["says"].startswith("refined whole, ") and solved.model.element_size_mm == pytest.approx(3.95556)


def test_a_part_that_cannot_be_meshed_coarser_starts_its_series_where_it_can(read_standing):
    solve_at, asked = stand_in(lambda s: 1.0 - 0.003 * (s / SIZE) ** 2, coarsest=14.0)
    check = the_check(part_settle.settle("part.step", PART_MAP, {}, solve_at=solve_at))
    assert [round(s, 4) for s, _, _ in asked] == [8.9, 13.35, 5.9333], "the 20 mm mesh was refused before it was listed"
    assert [m["size_mm"] for m in check["meshes"]] == [13.35, 8.9, 5.93333] and check["settled"] and not check["coarser"]
    solve_at, asked = stand_in(lambda s: 1.0 - 0.003 * (s / SIZE) ** 2, coarsest=SIZE)
    check = the_check(part_settle.settle("part.step", PART_MAP, {}, solve_at=solve_at))
    assert [round(s, 4) for s, _, _ in asked] == [8.9, 5.9333, 3.9556] and [m["size_mm"] for m in check["meshes"]] == [8.9, 5.93333, 3.95556]


def test_the_finest_mesh_is_solved_again_with_its_folds_tied_as_on_the_first_and_a_part_whose_joints_hardly_move_keeps_its_estimate():
    """The corners' check (ADR-0182 amendment 10): the answer's mesh, not a new one, solved once more with the penalty 2.25^2 times
    larger, so each fold is tied as on the first judged mesh; a displacement that moves by 0.1 % keeps the study's word."""
    calls = []
    inner, _ = stand_in(lambda s: 1.0 - 0.02 * (s / SIZE) ** 2, joint=0.001)

    def solve_at(*args, **kwargs):
        calls.append((kwargs.get("drilling"), kwargs.get("model")))
        return inner(*args, **kwargs)

    solved = part_settle.settle("part.step", PART_MAP, {}, solve_at=solve_at, coarser_first=False)
    check = the_check(solved)
    again = [(d, m) for d, m in calls if d is not None]
    assert len(again) == 1 and again[0][1] is solved.model, "once, on the answer's own mesh"
    assert again[0][0] == pytest.approx(facet_shell.DRILLING * 2.25**2, rel=1e-5)
    assert check["passed"] and check["corners"]["passed"] and check["corners"]["moved"] == pytest.approx(0.001, rel=1e-6)
    assert check["corners"]["tighter"] == pytest.approx(2.25**2, rel=1e-5)
    assert check["corners"]["says"] == ("solved again with each joint between walls held as firmly as on the first mesh, its largest "
                                        "displacement moves by 0.1 %, within the 0.5 %")
    assert "joint" not in check["says"], "the study's own words stand"


def test_where_the_tie_holds_nothing_in_the_answer_the_finest_mesh_is_not_solved_again_and_the_check_says_so():
    """ADR-0182 amendment 18: `facet_shell.tie_share` of the answer bounds what a firmer joint could move; at round-off the corners'
    check passes with no solve, and above it the mesh is solved again as before, the share kept beside what the solve moved."""
    made = {"moved": np.array([0.2, 1.0, 0.4]), "nodes": np.zeros((3, 3))}

    def never():
        raise AssertionError("the finest mesh is not solved again where the tie holds nothing")

    at_rest = part_settle.corner_check(made, [], 0.0, 5.0625, never, share=3e-19)
    assert at_rest["passed"] and at_rest["solved_again"] is False and at_rest["moved"] == 0.0 and at_rest["tie_share"] == 3e-19
    assert at_rest["largest_mm"] == at_rest["held_mm"] == 1.0 and at_rest["tighter"] == 5.0625 and at_rest["mark"] == 0.005
    check = {"says": "refined whole", "left": 0.001, "rough": False, "passed": True, "settled": True}
    part_settle.joined(check, at_rest)
    assert check["passed"] and check["says"] == "refined whole" and check["corners"]["says"] == (
        "no joint between walls is held by the tie that loosens as the elements shrink: in this answer the tie carries nothing, so holding "
        "it as firmly as on the first mesh moves no displacement, and the finest mesh was not solved again")
    held = SimpleNamespace(displacements=np.array([[0.0, 0.0, 0.2e-3], [0.0, 0.0, 0.99e-3], [0.0, 0.0, 0.4e-3]]))
    for share in (None, 2 * part_settle.TIE_AT_REST, 3e-3):
        solved = part_settle.corner_check(made, [], 0.0, 5.0625, lambda: held, share=share)
        assert solved["solved_again"] is True and solved["moved"] == pytest.approx(0.01) and not solved["passed"]
        assert solved.get("tie_share") == share
    assert part_settle.tie_share_of(SimpleNamespace(), 5.0625) is None, "a solve that kept no solution of our shell's is solved again"
    assert part_settle.TIE_AT_REST == 1e-9


def test_a_part_whose_joints_move_the_displacement_past_the_mark_is_not_known_to_better_than_its_corners():
    """A closed box in twist (theory Section 20.11): tied as on the first mesh, its finest moves by 2 %, so the series mixed the joints
    with the mesh: no error left is stated, whatever the series estimated, and the line says what is not known."""
    solve_at, _ = stand_in(lambda s: 1.0 - 0.05 * (s / SIZE) ** 0.45, joint=0.02)
    check = the_check(solved := part_settle.settle("part.step", PART_MAP, {}, solve_at=solve_at, coarser_first=False))
    assert not check["passed"] and not check["settled"] and check["left"] is None and not check["rough"]
    assert check["corners"]["left"] > hole_study.SETTLED, "the series' own estimate is kept beside the check"
    assert check["says"].startswith("refined whole: the largest displacement read ") and "estimated" not in check["says"]
    assert "its largest displacement moves by 2 %, past the 0.5 %: where walls meet, our shell's joint loosens" in check["says"]
    assert check["says"].endswith("the displacement is not known to better than how the part's corners are modelled")
    assert headline(solved.answer).endswith("; the displacement is not known to better than how the part's corners are modelled")


def test_a_settled_series_whose_joints_moved_it_is_not_said_to_have_settled():
    solve_at, _ = stand_in(lambda s: 1.0 - 0.02 * (s / SIZE) ** 2, joint=0.01)
    check = the_check(part_settle.settle("part.step", PART_MAP, {}, solve_at=solve_at, coarser_first=False))
    assert not check["passed"] and not check["settled"] and check["corners"]["left"] < hole_study.SETTLED


def test_the_corners_check_reads_the_largest_displacement_away_from_a_point_force():
    solve_at, _ = stand_in(lambda s: 1.0 - 0.02 * (s / SIZE) ** 2, spike_at=[0.2, 0.05, 0.0], joint=0.001)
    check = the_check(part_settle.settle("part.step", PART_MAP, {}, solve_at=solve_at, coarser_first=False))
    assert check["corners"]["largest_mm"] == pytest.approx(0.99605, abs=1e-5) and check["corners"]["passed"]
    solve_at, _ = stand_in(lambda s: 1.0 - 0.02 * (s / SIZE) ** 2, spike_at=[0.2, 0.05, 0.0], joint=0.01)
    check = the_check(part_settle.settle("part.step", PART_MAP, {}, solve_at=solve_at, coarser_first=False))
    assert "is under a point force" in check["says"] and check["says"].index("under a point force") < check["says"].index("; but solved")


def test_a_slowly_closing_displacement_is_estimated_rough_and_said_with_the_error_left_at_the_most_meshes():
    """1 - 0.05 (s/8.9)^0.45 mm, as a closed box clamped at its root closes (theory 20.11): four meshes, the most the study solves,
    and the estimate at the order the series shows, below 1, is past the mark and said to be rough."""
    solve_at, asked = stand_in(lambda s: 1.0 - 0.05 * (s / SIZE) ** 0.45)
    check = the_check(solved := part_settle.settle("part.step", PART_MAP, {}, solve_at=solve_at, coarser_first=False))
    assert len(asked) == part_settle.MOST_MESHES and check["capped"] and not check["passed"]
    assert check["order"] == pytest.approx(0.45, abs=0.01) and check["rough"] and check["left"] > hole_study.SETTLED
    assert [m["size_mm"] for m in check["meshes"]] == [5.93333, 3.95556, 2.63704] and solved.model.element_size_mm == pytest.approx(2.63704)
    assert check["solves"][0]["size_mm"] == 8.9, "the meshes solved before the three judged are kept"
    assert check["says"].startswith("refined whole in 4 meshes, the most the study solves, the displacement has not settled")
    assert check["says"].endswith("past the 0.5 % taken as settled; a rough estimate, since the series closes slowly (at order 0.45, below 1)")
    assert headline(solved.answer).endswith(f"; the displacement has not settled: about {100 * check['left']:.2g} % may remain")


def test_a_displacement_whose_meshes_turn_back_by_more_than_the_mark_allows_is_not_known_from_this_mesh():
    solve_at, _ = stand_in(lambda s: 1.0 + 0.01 * (1 if round(SIZE / s, 3) in (1.5, 3.375) else 0))
    check = the_check(solved := part_settle.settle("part.step", PART_MAP, {}, solve_at=solve_at, coarser_first=False))
    assert not check["passed"] and check["left"] is None
    assert "the error left cannot be estimated" in check["says"] and check["says"].endswith("the displacement is not known from this mesh")
    assert headline(solved.answer).endswith("; the displacement is not known from this mesh")


def test_a_probe_that_barely_moves_is_judged_against_what_the_part_moves_not_against_itself():
    """A probe near the support moving 10^-5 mm, up and down by a part in a hundred of that as the mesh is refined: no estimate of its
    own, but steps far under what could leave half a percent of the part's displacement, so the displacement settles."""
    solve_at, _ = stand_in(lambda s: 1.0 - 0.02 * (s / SIZE) ** 2, probes={"P1": lambda s: 1e-5 * (1.0 + 0.01 * math.cos(s))})
    check = the_check(part_settle.settle("part.step", PART_MAP, {}, solve_at=solve_at, coarser_first=False))
    (probe,) = [q for q in check["quantities"] if q["what"] == "P1"]
    assert check["passed"] and probe["settled"] and probe["left"] < 1e-5
    assert ", and P1 likewise," in check["says"]


def test_the_largest_displacement_is_read_away_from_a_point_force_where_the_shell_moves_without_limit():
    """Under a point force our shell moves as the logarithm of one over the size and never settles; two of the coarsest elements from
    it the series closes, and the check says the part's largest is the mesh's."""
    solve_at, _ = stand_in(lambda s: 1.0 - 0.02 * (s / SIZE) ** 2, spike_at=[0.2, 0.05, 0.0])
    check = the_check(solved := part_settle.settle("part.step", PART_MAP, {}, solve_at=solve_at, coarser_first=False))
    assert check["passed"] and check["clear_mm"] == pytest.approx(2 * SIZE)
    assert check["largest_away_mm"] == pytest.approx(0.99605, abs=1e-5) and check["at_mm"] == pytest.approx([SIDE, 0.0, 0.0])
    assert solved.answer["displacement"]["largest_mm"] > 1.2
    assert "the largest displacement more than 17.8 mm from a point force read" in check["says"]
    assert "is under a point force, where a shell that bends with shear through its thickness moves without limit" in check["says"]


def test_at_the_ceiling_before_three_meshes_the_study_solves_the_three_ending_at_the_finest_that_fits_going_coarser():
    solve_at, asked = stand_in(lambda s: 1.0 - 0.02 * (s / SIZE) ** 2)
    check = the_check(part_settle.settle("part.step", PART_MAP, {}, most_elements=3000, solve_at=solve_at, coarser_first=False))
    finest = math.sqrt(SIDE * SIDE * part_settle.GROWN_SPARE / 3000)
    assert check["at_the_limit"] and [m["size_mm"] for m in check["meshes"]] == pytest.approx([2.25 * finest, 1.5 * finest, finest], rel=2e-3)
    assert [rows for _, rows, _ in asked[1:]] == [round(ROWS * SIZE / m["size_mm"]) for m in check["meshes"]]
    assert all(expected_elements(PART_MAP, s) <= 3000 for s, _, _ in asked)


def test_at_the_ceiling_after_three_meshes_not_settled_the_study_spends_the_room_left_on_the_three_ending_at_the_finest_that_fits():
    """ADR-0182 amendment 17. A practice problem (2026-12-10) stopped at three meshes because the next 1.5 times finer passed the
    ceiling, though a mesh between them fitted, and its three, not yet closing one way, were said not known. Where the three have
    not settled and a finer mesh fits, the study solves the three ending at the finest that fits, in even steps, and judges them."""
    solve_at, asked = stand_in(lambda s: 1.0 - 0.05 * (s / SIZE) ** 0.45)
    check = the_check(part_settle.settle("part.step", PART_MAP, {}, most_elements=12_000, solve_at=solve_at, coarser_first=False))
    finest = math.sqrt(SIDE * SIDE * part_settle.GROWN_SPARE / 12_000)
    assert len(asked) > 3 and check["at_the_limit"] and check["says"].startswith("refined whole as far as 12,000 elements allow")
    assert [m["size_mm"] for m in check["meshes"]] == pytest.approx([2.25 * finest, 1.5 * finest, finest], rel=2e-3)
    assert all(expected_elements(PART_MAP, s) * part_settle.GROWN_SPARE <= 12_000 for s, _, _ in asked)


def test_at_the_ceiling_after_three_meshes_with_no_room_left_the_last_three_are_judged():
    solve_at, asked = stand_in(lambda s: 1.0 - 0.05 * (s / SIZE) ** 0.45)
    most = math.ceil(expected_elements(PART_MAP, SIZE / 2.25) * part_settle.GROWN_SPARE) + 1
    check = the_check(part_settle.settle("part.step", PART_MAP, {}, most_elements=most, solve_at=solve_at, coarser_first=False))
    assert len(asked) == 3 and check["at_the_limit"] and check["says"].startswith(f"refined whole as far as {most:,} elements allow")


def test_a_part_calculix_answers_is_solved_once_with_no_displacement_check():
    solve_at, asked = stand_in(lambda s: 1.0, element="S8R")
    solved = part_settle.settle("part.step", PART_MAP, {}, solve_at=solve_at, coarser_first=False)
    assert len(asked) == 1 and DISPLACEMENT_CHECK not in [c["name"] for c in solved.answer["checks"]]


@pytest.mark.parametrize("analysis", ["frequencies", "progressive"])
def test_a_part_our_shell_answers_with_other_than_a_static_answer_keeps_its_one_mesh(analysis):
    """ADR-0182 amendment 16: a part's natural frequencies and its plies followed to failure keep their one mesh (ADR-0202, ADR-0205);
    neither the displacement's study nor the hole's refines them. A part's buckling does not since ADR-0202 amendment 4 (below)."""
    solve_at, asked = stand_in(lambda s: 1.0 + 0.1 * s, ratio_at=lambda n, s: 5.0 + s, analysis=analysis)
    solved = part_settle.settle("part.step", PART_MAP, {}, solve_at=solve_at, coarser_first=False)
    assert len(asked) == 1 and DISPLACEMENT_CHECK not in [c["name"] for c in solved.answer["checks"]]


def test_the_study_tells_the_job_its_stage_once_and_names_where_the_finer_sizes_came_from():
    stages, rules = [], []

    def solve_at(*args, **kwargs):
        if kwargs.get("drilling") is None:  # the corners' check solves the answer's mesh again, which names no size
            rules.append(kwargs.get("size_rule"))
        return inner(*args, **kwargs)

    inner, _ = stand_in(lambda s: 1.0 - 0.02 * (s / SIZE) ** 2)
    part_settle.settle("part.step", PART_MAP, {}, on_stage=stages.append, solve_at=solve_at, coarser_first=False)
    assert stages == ["refine"]
    assert rules[1:] == ["the answer's 8.9 mm refined 1.5 times a step until the displacement settled"] * 2


@pytest.mark.parametrize("beyond, known", [(0.0, True), (0.004, False)])
def test_a_parts_holes_keep_their_study_on_the_finest_mesh_unless_it_reads_them_apart(beyond, known):
    """The holes' rings are refined first, at the first size (1.2 + 40/n^2 settles at 144 round); the displacement's study keeps 144
    round each hole and refines the rest. A finest mesh that reads the hole's lowest ratio more than 0.5 % from the one the holes'
    study settled on leaves the stress at the holes not known from this mesh."""
    solve_at, asked = stand_in(lambda s: 1.0 - 0.02 * (s / SIZE) ** 2,
                               ratio_at=lambda n, s: 1.2 + 40.0 / n**2 + beyond * (SIZE / s) ** 2)
    solved = part_settle.settle("part.step", PART_MAP, {}, solve_at=solve_at, coarser_first=False)
    (holes,) = [c for c in solved.answer["checks"] if c["name"] == HOLE_CHECK]
    assert [n for _, _, n in asked] == [64, 96, 144, 144, 144] and solved.model.round_a_hole == 144
    assert holes["series"][-1]["round"] == 144 and holes["passed"] is known
    if known:
        assert holes["finest"]["moved"] < hole_study.SETTLED
    else:
        assert holes["walls"] == ["W1"] and holes["says"].endswith("so the stress at the holes is not known from this mesh")


# ------------------------------------------------------------------------------------------- a buckling answer's factor (ADR-0202 am. 4)

def the_factor_check(solved) -> dict:
    (check,) = [c for c in solved.answer["checks"] if c["name"] == part_settle.BUCKLING_CHECK]
    return check


@pytest.fixture
def no_standing(monkeypatch):
    """A buckling answer's series ends on its factor alone: the standing `steady` reads is never asked."""
    def asked(*_):
        raise AssertionError("a buckling answer's series asked whether its static answer was steady")
    monkeypatch.setattr(part_settle, "standing_of", asked)


def test_a_buckling_factor_that_closes_at_second_order_is_refined_until_it_settles_and_the_answer_is_the_finest(no_standing):
    """The lowest factor of a buckling answer, not its displacement, is judged: a factor 1 % high on the answer's mesh, falling as the
    square of the size, has not settled on the coarser three, nor on the three ending one step finer, and settles on the next."""
    solve_at, asked = stand_in(lambda s: 1.0 + 0.003 * (s / SIZE), analysis="buckling", factor_at=lambda s: 2.0 * (1.0 + 0.01 * (s / SIZE) ** 2))
    solved = part_settle.settle("part.step", PART_MAP, {}, solve_at=solve_at)
    check = the_factor_check(solved)
    sizes = [size for size, _, _ in asked]
    assert sizes[:3] == [SIZE, part_settle.sized(SIZE * 1.5), part_settle.sized(SIZE * 1.5**2)]
    assert check["passed"] and check["settled"] and check["left"] < hole_study.SETTLED and check["order"] == pytest.approx(2.0, abs=1e-6)
    assert solved.model.element_size_mm == check["meshes"][-1]["size_mm"] < SIZE
    assert solved.answer["buckling"]["lowest_factor"] == check["meshes"][-1]["factor"]
    assert DISPLACEMENT_CHECK not in [c["name"] for c in solved.answer["checks"]]  # its displacement is not what is judged
    assert check["says"].startswith("refined whole, the element size and the rows across narrow walls together, until the lowest "
                                    "buckling factor settled: the lowest buckling factor read ")
    assert "under the 0.5 % taken as settled" in check["says"]


def test_a_buckling_factor_settled_on_the_coarser_meshes_is_answered_by_its_first_mesh(no_standing):
    solve_at, asked = stand_in(lambda s: 1.0 + 0.1 * (s / SIZE) ** 0.3, analysis="buckling", factor_at=lambda s: 3.0 * (1.0 + 0.001 * (s / SIZE) ** 2))
    solved = part_settle.settle("part.step", PART_MAP, {}, solve_at=solve_at)
    check = the_factor_check(solved)
    assert len(asked) == 3 and check["passed"] and check["coarser"] and solved.model.element_size_mm == SIZE
    assert check["says"].startswith("solved on two coarser meshes as well, the element size and the rows across narrow walls together, "
                                    "and the lowest buckling factor had settled")


def test_a_buckling_factor_that_does_not_settle_says_the_error_left_and_the_job_says_it_may_remain(no_standing):
    solve_at, asked = stand_in(lambda s: 1.0, analysis="buckling", factor_at=lambda s: 1.0 + 0.05 * (s / SIZE) ** 0.45)
    solved = part_settle.settle("part.step", PART_MAP, {}, solve_at=solve_at, coarser_first=False)
    check = the_factor_check(solved)
    assert len(asked) == part_settle.MOST_MESHES and check["capped"] and not check["passed"] and check["rough"]
    assert check["says"].startswith(f"refined whole in {part_settle.MOST_MESHES} meshes, the most the study solves, the lowest buckling "
                                    "factor has not settled")
    solved.answer.update({"walls": [], "displacement": {"largest_mm": 1.0, "wall": "W1"}})
    line = headline(solved.answer)
    assert f"; the lowest buckling factor is {solved.answer['buckling']['lowest_factor']:.4g}; it has not settled: about " in line
    assert line.endswith(" % may remain")


def test_the_loads_reversed_are_judged_where_every_mesh_found_a_factor_for_them(no_standing):
    solve_at, _ = stand_in(lambda s: 1.0, analysis="buckling", factor_at=lambda s: 2.0 * (1.0 + 0.0001 * (s / SIZE) ** 2),
                           reversed_at=lambda s: 5.0 * (1.0 + 0.05 * (s / SIZE) ** 0.45))
    check = the_factor_check(part_settle.settle("part.step", PART_MAP, {}, solve_at=solve_at, coarser_first=False))
    assert [q["what"] for q in check["quantities"]] == ["lowest", "reversed"]
    assert not check["passed"] and ", and with the loads reversed " in check["says"]  # the lowest settled, the reversed did not
    assert all("reversed_factor" in mesh for mesh in check["meshes"])


def test_a_buckling_answer_with_no_factor_keeps_its_one_mesh():
    """Loads that only pull buckle the part at no factor: nothing to settle."""
    solve_at, asked = stand_in(lambda s: 1.0 + 0.1 * s, analysis="buckling", factor_at=lambda s: None)
    solved = part_settle.settle("part.step", PART_MAP, {}, solve_at=solve_at)
    assert len(asked) == 1 and part_settle.BUCKLING_CHECK not in [c["name"] for c in solved.answer["checks"]]


@pytest.mark.parametrize(("joint", "passed"), [(0.001, True), (0.02, False)])
def test_a_buckling_factor_is_solved_again_with_its_joints_held_and_one_they_move_is_not_known_to_better_than_its_corners(joint, passed, no_standing):
    solve_at, asked = stand_in(lambda s: 1.0, analysis="buckling", factor_at=lambda s: 2.0 * (1.0 + 0.01 * (s / SIZE) ** 2), joint=joint)
    solved = part_settle.settle("part.step", PART_MAP, {}, solve_at=solve_at, coarser_first=False)
    check = the_factor_check(solved)
    corners = check["corners"]
    assert corners["solved_again"] and corners["moved"] == pytest.approx(joint) and corners["passed"] is passed
    assert corners["says"].startswith("solved again with each joint between walls held as firmly as on the first mesh, its lowest "
                                      "buckling factor moves by ")
    assert check["passed"] is passed
    if not passed:
        assert check["left"] is None and check["says"].endswith("the lowest buckling factor is not known to better than how the part's "
                                                                "corners are modelled")
        solved.answer.update({"walls": [], "displacement": {"largest_mm": 1.0, "wall": "W1"}})
        assert headline(solved.answer).endswith("; it is not known to better than how the part's corners are modelled")


def test_a_buckling_answers_tie_share_is_the_larger_of_its_solutions_and_its_modes(monkeypatch):
    """A firmer tie stiffens the mode by its share squared at most and moves the membrane forces by the solution's share: nothing is
    solved again only where both are at rest; with no mode kept, the share is not known and the mesh is solved again."""
    shares = {"static": 1e-15, "mode": 3e-4}
    monkeypatch.setattr(part_settle.facet_shell, "tie_share", lambda solution, drilling: shares[solution])
    buckled = SimpleNamespace(facet="static", mode_facet="mode", setup=SimpleNamespace(analysis="buckling"))
    assert part_settle.tie_share_of(buckled, 2.25) == 3e-4
    assert part_settle.tie_share_of(SimpleNamespace(facet="static", mode_facet=None, setup=SimpleNamespace(analysis="buckling")), 2.25) is None
    assert part_settle.tie_share_of(SimpleNamespace(facet="static", setup=SimpleNamespace(analysis="static")), 2.25) == 1e-15

