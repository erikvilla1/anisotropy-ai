"""The two libraries that factor a stiffness matrix give one answer, and the switch never stops a solve (ADR-0073 amendment 3)."""

import numpy as np
import pytest
from scipy.sparse import diags, eye, kron

from anisotropy_fea import factoring
from anisotropy_fea.factoring import CHOLMOD, REPAIR_SWITCH, SUPERLU, SWITCH, CholeskyFactor, LUFactor, SamePlaces, chosen, factor

installed = pytest.mark.skipif(factoring.cholmod_module() is None, reason="the fast extra (scikit-sparse) is not installed")


def grid_stiffness(n: int = 30):
    """A made-up symmetric positive definite matrix with a stiffness's pattern: the five-point grid of n by n nodes, held at its rim."""
    line = diags([-1.0, 2.0, -1.0], [-1, 0, 1], shape=(n, n))
    return (kron(eye(n), line) + kron(line, eye(n))).tocsc()


def test_superlu_is_the_default_and_the_switch_is_read_each_time(monkeypatch):
    monkeypatch.delenv(SWITCH, raising=False)
    assert chosen() == SUPERLU and isinstance(factor(grid_stiffness(6)), LUFactor)
    monkeypatch.setenv(SWITCH, "something else")
    assert chosen() == SUPERLU


def test_asked_for_and_not_installed_superlu_answers(monkeypatch):
    monkeypatch.setenv(SWITCH, CHOLMOD)
    monkeypatch.setattr(factoring, "cholmod_module", lambda: None)
    K = grid_stiffness(6)
    made = factor(K)
    assert chosen() == SUPERLU and made.library == SUPERLU
    assert np.allclose(K @ made.solve(np.ones(K.shape[0])), 1.0)


@installed
def test_the_two_libraries_give_one_solution_and_one_measure_of_the_pivots(monkeypatch):
    monkeypatch.setenv(SWITCH, CHOLMOD)
    K = grid_stiffness()
    rhs = np.random.default_rng(3).normal(size=K.shape[0])
    fast, slow = factor(K), LUFactor(K)
    assert fast.library == CHOLMOD and isinstance(fast, CholeskyFactor)
    u, reference = fast.solve(rhs), slow.solve(rhs)
    assert u.shape == reference.shape
    assert np.abs(u - reference).max() <= 1e-11 * np.abs(reference).max()
    assert np.abs(K @ u - rhs).max() <= 1e-11 * np.abs(rhs).max()
    # K = L D L' has one D whatever the library, up to the order the unknowns are taken in: its product is K's determinant
    assert np.isclose(np.log(fast.pivots).sum(), np.log(slow.pivots).sum(), rtol=1e-10)
    assert fast.pivots.min() > 0.0


@installed
def test_a_matrix_that_is_not_positive_definite_is_refused_as_superlu_refuses(monkeypatch):
    monkeypatch.setenv(SWITCH, CHOLMOD)
    K = grid_stiffness(6).tolil()
    K[5, 5] = -4.0  # a negative pivot: no real Cholesky factor
    with pytest.raises(RuntimeError, match="not positive definite"):
        factor(K.tocsc())


@installed
def test_a_free_body_shows_in_the_pivots(monkeypatch):
    """A grid held nowhere (each row sums to zero) has one rigid motion: either library's pivots fall to round-off or the factor is refused."""
    monkeypatch.setenv(SWITCH, CHOLMOD)
    n = 12
    line = diags([-1.0, 2.0, -1.0], [-1, 0, 1], shape=(n, n)).tolil()
    line[0, 0] = line[n - 1, n - 1] = 1.0
    K = (kron(eye(n), line) + kron(line, eye(n))).tocsc()
    try:
        pivots = factor(K).pivots
    except RuntimeError:
        return
    assert pivots.min() <= 1e-9 * pivots.max()


def test_a_repairs_runs_have_a_switch_of_their_own(monkeypatch):
    """`ANISOTROPY_REPAIR_FACTOR` names the library of a repair's runs alone (ADR-0141 amendment 9); unset, they follow the other."""
    monkeypatch.setattr(factoring, "cholmod_module", lambda: object())
    monkeypatch.delenv(SWITCH, raising=False)
    monkeypatch.setenv(REPAIR_SWITCH, CHOLMOD)
    assert chosen(repairs=True) == CHOLMOD and chosen() == SUPERLU
    monkeypatch.setenv(REPAIR_SWITCH, SUPERLU)
    monkeypatch.setenv(SWITCH, CHOLMOD)
    assert chosen(repairs=True) == SUPERLU and chosen() == CHOLMOD
    assert factor(grid_stiffness(3), repairs=True).library == SUPERLU
    monkeypatch.delenv(REPAIR_SWITCH)
    assert chosen(repairs=True) == CHOLMOD


@pytest.mark.parametrize("library", [SUPERLU, pytest.param(CHOLMOD, marks=installed)])
def test_matrices_of_the_same_places_are_solved_one_after_another(monkeypatch, library):
    """Each turn's answer is that turn's own, whatever came before: new numbers in the same places, then a matrix of other places."""
    monkeypatch.setenv(REPAIR_SWITCH, library)
    solver, rng = SamePlaces(), np.random.default_rng(5)
    for n in (20, 20, 20, 12, 20):
        K = grid_stiffness(n)
        scale = diags(rng.uniform(0.01, 1.0, K.shape[0]))
        K = (scale @ K @ scale).tocsc()  # symmetric and positive definite still
        rhs = rng.normal(size=K.shape[0])
        reference = LUFactor(K).solve(rhs)
        assert np.abs(solver.solve(K, rhs) - reference).max() <= 1e-9 * np.abs(reference).max()
    assert solver.library == library and solver.by_superlu == (0 if library == CHOLMOD else 5)


@installed
def test_superlu_answers_the_turn_whose_matrix_is_not_positive_definite_and_cholmod_the_next(monkeypatch):
    monkeypatch.setenv(REPAIR_SWITCH, CHOLMOD)
    solver, K = SamePlaces(), grid_stiffness(8)
    pressed = K.copy()
    pressed.data = np.where(np.isclose(pressed.data, 4.0), 1.0, pressed.data)  # the same places, some of its directions pressed past rest
    rhs = np.arange(1.0, K.shape[0] + 1)
    for matrix, by_superlu in ((K, 0), (pressed, 1), (K, 1)):
        assert np.abs(matrix @ solver.solve(matrix, rhs) - rhs).max() <= 1e-9 * rhs.max()
        assert solver.by_superlu == by_superlu


@installed
def test_an_answer_that_does_not_hold_in_the_equations_is_not_kept(monkeypatch):
    monkeypatch.setenv(REPAIR_SWITCH, CHOLMOD)
    monkeypatch.setattr(factoring, "RESIDUAL_ALLOWED", 0.0)
    solver, K = SamePlaces(), grid_stiffness(8)
    rhs = np.random.default_rng(1).normal(size=K.shape[0])
    assert np.allclose(K @ solver.solve(K, rhs), rhs) and solver.by_superlu == 1
