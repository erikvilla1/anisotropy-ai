"""The factors of a stiffness matrix that is symmetric and positive definite, by one of two libraries (ADR-0073 amendment 3).

A held structure's stiffness K is symmetric (node a pushes on b as b on a) and positive definite (every deformation stores
energy), so K u = f is solved by factoring K once and substituting. Two libraries do it here:

- SuperLU, in SciPy, in its symmetric mode: K = L U with the pivots kept on the diagonal. The default, as before.
- CHOLMOD (SuiteSparse, through scikit-sparse, the `fast` extra): the Cholesky factors K = L L', half the arithmetic of L U,
  taken in dense blocks of columns (supernodes).

`ANISOTROPY_FACTOR=cholmod` asks for CHOLMOD; where the package is not installed SuperLU answers as before, so the switch
never stops a solve. Both give `solve` and `pivots`, the diagonal of the factors on the same scale (U's diagonal for SuperLU,
the squares of L's for Cholesky: the D of K = L D L'), by which a caller judges how near K is to singular. A matrix that is
not positive definite raises RuntimeError from either.

A repair's run solves one matrix after another whose entries sit in the same places, a turn at a time (`ply_damage.Holder`):
`SamePlaces` solves those, finding CHOLMOD's order of elimination once and only the numbers at each turn (ADR-0141 amendment 9).
`ANISOTROPY_REPAIR_FACTOR` names the library for the runs of hundreds of solves alone, a repair's and a part's plies followed to failure
(`facet_steps.SteppedShell`, ADR-0205 amendment 13); where it is not set, `ANISOTROPY_FACTOR` does."""

from __future__ import annotations

import os
import warnings
from collections.abc import Iterator
from contextlib import contextmanager

import numpy as np
from scipy.sparse.linalg import splu
from threadpoolctl import threadpool_limits

SWITCH = "ANISOTROPY_FACTOR"
REPAIR_SWITCH = "ANISOTROPY_REPAIR_FACTOR"
SUPERLU, CHOLMOD = "superlu", "cholmod"
# How SuperLU factors the stiffness (ADR-0073 amendment 2). The three belong together: the ordering is the one for a symmetric
# pattern, and the pivot stays on the diagonal so that ordering holds. The ordering without the diagonal pivot fills the factor in
# (ten times the entries on a 20 by 20 plate) and is far slower than SuperLU's defaults; `test_shell_solve.py` holds the fill.
SYMMETRIC_FACTOR = {"permc_spec": "MMD_AT_PLUS_A", "diag_pivot_thresh": 0.0, "options": {"SymmetricMode": True}}


def cholmod_module():
    """scikit-sparse's CHOLMOD, or None where the `fast` extra is not installed."""
    try:
        from sksparse import cholmod
    except ImportError:
        return None
    return cholmod


def chosen(repairs: bool = False) -> str:
    """The library a factor is taken by now: CHOLMOD only where the switch asks for it (for `repairs` and the other runs of hundreds of
    solves, their own where it is set) and it is installed."""
    asked = ((os.environ.get(REPAIR_SWITCH) if repairs else None) or os.environ.get(SWITCH) or SUPERLU).strip().lower()
    return CHOLMOD if asked == CHOLMOD and cholmod_module() is not None else SUPERLU


class LUFactor:
    """SuperLU's factors in symmetric mode."""

    library = SUPERLU

    def __init__(self, K):
        self.factor = splu(K, **SYMMETRIC_FACTOR)

    def solve(self, rhs):
        return self.factor.solve(rhs)

    @property
    def pivots(self):
        return np.abs(self.factor.U.diagonal())

    @property
    def negative(self) -> bool:
        """Whether a pivot is negative: K is then not positive definite (its pivots stay on the diagonal, so they carry its signs)."""
        return bool((self.factor.U.diagonal() < 0).any())


class CholeskyFactor:
    """CHOLMOD's Cholesky factors, K = L L' after its own fill-reducing ordering."""

    library = CHOLMOD
    negative = False  # a matrix that is not positive definite is refused as it is factored

    def __init__(self, K):
        cholmod = cholmod_module()
        try:
            self.factor = cholmod.cho_factor(K, lower=True)
        except cholmod.CholmodNotPositiveDefiniteError as exc:
            raise RuntimeError(f"the matrix is not positive definite ({exc})") from None

    def solve(self, rhs):
        return np.asarray(self.factor.solve(np.asarray(rhs, dtype=float))).reshape(np.shape(rhs))

    @property
    def pivots(self):
        return np.asarray(self.factor.L.diagonal(), dtype=float) ** 2


@contextmanager
def one_processor() -> Iterator[None]:
    """The block's matrix arithmetic on one processor. A run of hundreds of solves substitutes with small dense blocks, and SciPy's and
    CHOLMOD's own copies of OpenBLAS, each with a thread for every processor, wait on one another there: a substitution for 43,785 freedoms took
    110 ms on two processors and 15 ms on one. And the sums are then taken in one order however many processors there are, so a run's
    rounding, which decides ties between mirrored elements, does not move with their number; another kind of
    processor may still round another way (ADR-0205 amendment 14)."""
    cholmod_module()  # its library is held to one only once it is loaded
    with threadpool_limits(limits=1, user_api="blas"):
        yield


def factor(K, repairs: bool = False):
    """The factors of K by the chosen library (`chosen`)."""
    return CholeskyFactor(K) if chosen(repairs) == CHOLMOD else LUFactor(K)


def positive_definite(K) -> bool:
    """Whether a symmetric K is positive definite: its pivots, kept on the diagonal, are all above zero. By Sylvester's law of inertia
    there are as many below zero as K has negative eigenvalues, so one of either is found with the other."""
    try:
        found = factor(K)
    except RuntimeError:  # CHOLMOD's refusal, or a pivot that vanished
        return False
    return not found.negative and bool(found.pivots.min() > 0)


# A repair's softened slice may press or slide past what it can rest in, and its matrix is then not positive definite: these are
# SuperLU's settings for it (`bond_solver.FACTOR`), which pivot off the diagonal where they must
GENERAL_FACTOR = {"permc_spec": "MMD_AT_PLUS_A"}
RESIDUAL_ALLOWED = 1e-8  # of the largest load: what CHOLMOD's answer may leave of the equations; past it SuperLU answers instead


class SamePlaces:
    """Solves K x = f for one symmetric K after another whose entries sit in the same places.

    With CHOLMOD the order of elimination and the places of the factor are found once, from the first matrix, and each later one
    has only its numbers worked out, which is half the time or less. Its answer is put back into the equations and kept only where
    they hold (`RESIDUAL_ALLOWED`). Where they do not, or the matrix is not positive definite, or CHOLMOD is not the library
    chosen, SuperLU answers, as it always did."""

    def __init__(self) -> None:
        self.library = chosen(repairs=True)
        self.by_superlu = 0  # how many answers SuperLU gave
        self._factor, self._indptr, self._indices = None, None, None

    def _cholesky(self, K):
        """CHOLMOD's factor of K, in the order found for these places."""
        cholmod = cholmod_module()
        same = self._factor is not None and np.array_equal(K.indptr, self._indptr) and np.array_equal(K.indices, self._indices)
        if not same:
            self._factor, self._indptr, self._indices = cholmod.CholeskyFactor(K, lower=True), K.indptr.copy(), K.indices.copy()
        try:
            self._factor.factorize(K)
        except cholmod.CholmodNotPositiveDefiniteError:
            return None
        return self._factor

    def solve(self, K, rhs: np.ndarray) -> np.ndarray:
        if self.library == CHOLMOD:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")  # "nearly singular": the check below says whether the answer holds
                factor = self._cholesky(K)
                answer = None if factor is None else np.asarray(factor.solve(np.asarray(rhs, dtype=float))).reshape(np.shape(rhs))
            if answer is not None and np.abs(K @ answer - rhs).max() <= RESIDUAL_ALLOWED * np.abs(rhs).max():
                return answer
        self.by_superlu += 1
        return splu(K, **GENERAL_FACTOR).solve(rhs)
