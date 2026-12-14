"""The two libraries that factor a stiffness matrix give one answer, and the switch never stops a solve (ADR-0073 amendment 3)."""

import numpy as np
import pytest
from scipy.sparse import diags, eye, kron

from anisotropy_fea import factoring
from anisotropy_fea.factoring import CHOLMOD, SUPERLU, SWITCH, CholeskyFactor, LUFactor, chosen, factor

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
