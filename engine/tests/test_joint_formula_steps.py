"""The equations of a joint of several steps in letters (ADR-0238), checked by putting values in the very entries the engineer reads: the matrix the
solver solves, its loads, and the shear stress the same on both sides of every place where two steps meet."""

import itertools
import math

import numpy as np
import pytest

from anisotropy_engine.joint_formula import symbol
from anisotropy_engine.joint_formula_steps import stepped_formula
from anisotropy_engine.repair.step_lap import Adhesive, Step, boundary_equations, boundary_forces, with_doubler

E_IN, E_OUT, G, ETA, LOAD = 70e9, 130e9, 0.8e9, 0.2e-3, 2.0e5
THICK = ((4e-3, 1e-3, 9e-3), (3e-3, 2e-3, 14e-3), (1.5e-3, 3.5e-3, 11e-3), (0.7e-3, 4e-3, 8e-3), (0.5e-3, 5e-3, 7e-3), (0.4e-3, 6e-3, 12e-3), (0.3e-3, 7e-3, 10e-3))
LETTERS = {"load": "Nx", "load_in.modulus": "Ei", "load_out.modulus": "Eo", "load_in.thickness": "tik", "load_out.thickness": "tok", "half_length": "ck", "adhesive.shear_modulus": "Ga", "adhesive.thickness": "ta"}


def values(count: int) -> dict[str, float]:
    given = {"N_{x}": LOAD, "E_{i}": E_IN, "E_{o}": E_OUT, "G_{a}": G, "t_{a}": ETA}
    for k, (inner, outer, half) in enumerate(THICK[:count], 1):
        given |= {f"t_{{i{k}}}": inner, f"t_{{o{k}}}": outer, f"c_{{{k}}}": half}
    return given


def worked(found: dict, given: dict[str, float], long: bool = False) -> tuple[np.ndarray, np.ndarray]:
    """The matrix and the right side the formula writes, at those values."""
    trees, given = found["trees"], dict(given)
    for letters, formulas, root in ((trees["lambda"], trees["lambda_squared"], True), (trees["far"], trees["long_load"], False)):
        for letter, formula in zip(letters, formulas, strict=True):
            worth = formula.value(given)
            given[letter.tex] = math.sqrt(worth) if root else worth
    size = len(trees["right"])
    if long:
        return np.diag([entry.value(given) for entry in trees["matrix_long"]]), np.array([known.value(given) for known in trees["right_long"]])
    matrix = np.array([[0.0 if entry is None else entry.value(given) for entry in line] for line in trees["matrix"]]).reshape(size, size)
    return matrix, np.array([known.value(given) for known in trees["right"]])


def laid(count: int, half_inner: bool = False) -> list[Step]:
    """The solver's steps; `half_inner` is one bond of a joint with the inner adherend between two outer ones."""
    return [Step(2 * half, outer, E_OUT, inner / (2 if half_inner else 1), E_IN) for inner, outer, half in THICK[:count]]


@pytest.mark.parametrize("count", [2, 3, 4, 5, 7])
def test_a_laps_equations_are_the_ones_the_solver_solves(count):
    found, adhesive = stepped_formula(count, symbols=LETTERS), Adhesive(G, ETA, 1.0)
    matrix, right = worked(found, values(count))
    solver_matrix, solver_right = boundary_equations(laid(count), adhesive, LOAD)
    assert matrix == pytest.approx(np.asarray(solver_matrix), rel=1e-12, abs=1e-6) and right == pytest.approx(np.asarray(solver_right), rel=1e-12)
    assert np.linalg.solve(matrix, right) == pytest.approx(np.asarray(boundary_forces(laid(count), adhesive, LOAD))[1:-1], rel=1e-9)


def test_a_doublers_and_a_double_laps_equations_are_the_solvers_too():
    adhesive = Adhesive(G, ETA, 1.0)
    matrix, right = worked(stepped_formula(4, ends="doubler", symbols=LETTERS), values(4))
    solver_matrix, solver_right = boundary_equations(with_doubler(laid(4)), adhesive, LOAD)
    assert matrix == pytest.approx(np.asarray(solver_matrix), rel=1e-12, abs=1e-6) and right == pytest.approx(np.asarray(solver_right), rel=1e-12)
    # one bond of a double lap: half the middle adherend, and half the load
    matrix, right = worked(stepped_formula(3, middle="load_in", symbols=LETTERS), values(3))
    solver_matrix, solver_right = boundary_equations(laid(3, half_inner=True), adhesive, LOAD / 2)
    assert matrix == pytest.approx(np.asarray(solver_matrix), rel=1e-12, abs=1e-6) and right == pytest.approx(np.asarray(solver_right), rel=1e-12)


@pytest.mark.parametrize(("carry", "load_at"), list(itertools.product(("load_out", "load_in"), ("start", "end"))))
def test_the_loads_of_either_adherend_from_either_end_keep_the_shear_stress_even_where_steps_meet(carry, load_at):
    """Worked with no solver at all: the loads the equations give are put in the solution of each step, and its slope is compared across the places."""
    count, letters = 4, LETTERS | {f"{carry}.force": "Fk"}
    found = stepped_formula(count, symbols=letters, load_at=load_at)
    given, trees = values(count), found["trees"]
    matrix, right = worked(found, given)
    ends = [edge.value(given) for edge in trees["ends"]]
    assert ends == ([0, LOAD] if (carry == "load_out") == (load_at == "start") else [LOAD, 0]) and trees["carry"] == carry
    forces = [ends[0], *np.linalg.solve(matrix, right), ends[1]]
    before = None
    for k, (inner, outer, half) in enumerate(THICK[:count]):
        own, other = (E_OUT * outer, E_IN * inner) if carry == "load_out" else (E_IN * inner, E_OUT * outer)
        lam, far = math.sqrt(G / ETA * (1 / own + 1 / other)), LOAD * own / (own + other)
        a, b, length = forces[k] - far, forces[k + 1] - far, 2 * half
        start, end = lam * (b - a * math.cosh(lam * length)) / math.sinh(lam * length), lam * (b * math.cosh(lam * length) - a) / math.sinh(lam * length)
        assert before is None or start == pytest.approx(before, rel=1e-9)
        before = end
    assert found["trees"]["unknowns"][0].tex == "F_{2}" and all("Fk" not in line for line in found["results"][0]["latex"])


def test_long_steps_leave_each_row_its_own_load():
    given = values(3) | {f"c_{{{k}}}": 60e-3 for k in (1, 2, 3)}
    exact, right = worked(stepped_formula(3, symbols=LETTERS), given)
    simple, simple_right = worked(stepped_formula(3, symbols=LETTERS), given, long=True)
    assert np.linalg.solve(simple, simple_right) == pytest.approx(np.linalg.solve(exact, right), rel=1e-6)


def test_the_answer_says_what_the_ends_set_and_what_each_row_means_at_the_statements_own_places():
    found = stepped_formula(3, ("P", "Q", "S", "T"), symbols=LETTERS | {"load_out.force": "No1"}, names={"load_in": "the titanium lug", "load_out": "the skin"})
    assert found["lead"].startswith("The skin carries nothing at P and the whole load at T; each row says the adhesive's shear stress does not jump where two steps meet")
    assert found["results"][0]["latex"] == [r"N_{o1} = 0\ \text{at P}, \qquad N_{o4} = N_{x}\ \text{at T}"] and "come in at P through the titanium lug" in found["results"][0]["text"]
    rows = {part["label"]: part for part in found["results"]}
    second = rows["Row 2, at S, where steps 2 and 3 meet"]
    assert "neither adherend's displacement jumps at S" in second["text"] and second["latex"][0] == r"M_{21} = -\frac{\lambda_{2}}{\sinh{2\lambda_{2} c_{2}}}"
    simple = next(part for label, part in rows.items() if "long" in label)
    assert simple["latex"][1] == r"M_{21} = 0, \qquad M_{22} = \lambda_{2} + \lambda_{3}, \qquad R_{2} = \lambda_{2}\,C_{o2} + \lambda_{3}\,C_{o3}"
    assert {row["latex"] for row in found["given"] if row["ours"]} == {r"\tau_{a}", r"\lambda_{k}", "C_{ok}"}


def test_a_letter_with_no_steps_number_is_the_same_in_every_step():
    plate = stepped_formula(3, symbols={"load": "P", "load_in.thickness": "ts", "load_out.thickness": "t1", "load_in.modulus": "Es", "load_out.modulus": "Ep", "length": "Lk"}, names={"load_in": "skin", "load_out": "patch"})
    assert plate["trees"]["lambda_squared"][1].latex() == r"\frac{G_{a}}{t_{a}}\,\left(\frac{1}{E_{p}\,t_{2}} + \frac{1}{E_{s}\,t_{s}}\right)"
    assert plate["trees"]["matrix"][0][1].latex() == r"-\frac{\lambda_{2}}{\sinh{\lambda_{2} L_{2}}}" and plate["trees"]["unknowns"][1].tex == "N_{p3}"
    # two adherends told apart by a number, neither with a step's: both thicknesses are one in every step, and the answer says so
    pair = stepped_formula(2, symbols={"load_in.thickness": "t1", "load_out.thickness": "t2", "load_in.modulus": "E1", "load_out.modulus": "E2"})
    assert pair["trees"]["long_load"][1].latex() == r"\frac{N_{x}\,E_{2}\,t_{2,2}}{E_{2}\,t_{2,2} + E_{1}\,t_{1,2}}" and any("no step's number" in note for note in pair["notes"])
    same = stepped_formula(3, alike="modulus", symbols={"load_in.modulus": "E"})
    assert same["trees"]["long_load"][0].latex() == r"\frac{N_{x}\,t_{o1}}{t_{o1} + t_{i1}}"


@pytest.mark.parametrize(("count", "more", "says"), [
    (1, {}, "2 to"), (3, {"places": ("A", "B")}, "4 ends"), (3, {"ends": "anchor"}, "written for one step"), (3, {"symbols": {"temperature_change": "ΔT"}}, "temperature change"),
    (3, {"symbols": {"load": "tok", "load_out.thickness": "tok"}}, "stated as two things")])
def test_what_is_not_written_for_several_steps_is_refused(count, more, says):
    with pytest.raises(ValueError, match=says):
        stepped_formula(count, **more)


def test_every_letter_written_is_one_symbol():
    found = stepped_formula(3, symbols=LETTERS)
    assert all(symbol(row["latex"].replace("\\", "")) for row in found["given"] if "," not in row["latex"])
