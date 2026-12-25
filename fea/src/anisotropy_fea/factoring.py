"""The factors of a stiffness matrix that is symmetric and positive definite, by one of two libraries (ADR-0073 amendment 3).

A held structure's stiffness K is symmetric (node a pushes on b as b on a) and positive definite (every deformation stores
energy), so K u = f is solved by factoring K once and substituting. Two libraries do it here:

- SuperLU, in SciPy, in its symmetric mode: K = L U with the pivots kept on the diagonal. The default, as before.
- CHOLMOD (SuiteSparse, through scikit-sparse, the `fast` extra): the Cholesky factors K = L L', half the arithmetic of L U,
  taken in dense blocks of columns (supernodes).

`ANISOTROPY_FACTOR=cholmod` asks for CHOLMOD; where the package is not installed SuperLU answers as before, so the switch
never stops a solve. Both give `solve` and `pivots`, the diagonal of the factors on the same scale (U's diagonal for SuperLU,
the squares of L's for Cholesky: the D of K = L D L'), by which a caller judges how near K is to singular. A matrix that is
not positive definite raises RuntimeError from either."""

from __future__ import annotations

import os

import numpy as np
from scipy.sparse.linalg import splu

SWITCH = "ANISOTROPY_FACTOR"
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


def chosen() -> str:
    """The library a factor is taken by now: CHOLMOD only where the switch asks for it and it is installed."""
    asked = os.environ.get(SWITCH, SUPERLU).strip().lower()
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


def factor(K):
    """The factors of K by the chosen library."""
    return CholeskyFactor(K) if chosen() == CHOLMOD else LUFactor(K)
