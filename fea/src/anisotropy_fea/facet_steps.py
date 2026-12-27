"""One shell solved many times over while its laminates change a few elements at a time (ADR-0205 amendment 6).

A part followed to failure (`facet_softening`) is solved once for every step its plies soften by, hundreds of times, and a step
changes the laminates of the few elements a crack runs through. `solve_facet` forms and factors the whole stiffness each time. Here
the stiffness is kept: a step forms again only the elements whose laminate changed and adds what they changed by, and the equations
are solved with the last factors and that change (Woodbury's formula). With K0 the stiffness factored, S the freedoms of the elements
changed since, D what they changed by there and G the share of K0's inverse at S, the solution of (K0 + D) x = r is

    x = K0^-1 (r - D y),    (1 + G D) y = (K0^-1 r) at S,

one substitution with the factors a step, and one for each freedom the first time an element beside it changes, for its column of G.
The answer is put back into the equations and corrected until the residual is `CLOSE` of the loads', about what the factors themselves
leave, so it is the direct solve's and not an estimate of it. Where the changes since the factors were taken have grown so many that a
new factorisation pays, or the corrections do not come, the stiffness is factored again. The first solve is `solve_facet`'s own, with
every refusal it makes.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

import numpy as np
from scipy.linalg import lu_factor, lu_solve
from scipy.sparse import csr_matrix

from .facet_shell import (
    DOFS, ELEMENT_DOFS, GAUSS_POINTS, INCOMPATIBLE, PICK, SINGULAR_PIVOT_RATIO, FacetShell, FacetSolution, Glued, Tie, assemble_glue,
    element_bends, element_frames, element_stiffness_facet, facet_dofs, facet_links, facet_pressure_loads, facet_sections, fold_elements,
    incompatible_rows_all, incompatible_stiffness, jacobians_all, own_axes_transform, shell_rows_all, solve_facet, tied_space)
from .mesh import KernelError
from .shell import factor_stiffness

CLOSE = 1e-12  # the residual a solve is corrected to, over the loads', each freedom scaled by its own stiffness
MOST_CORRECTIONS = 6  # past this many the stiffness is factored again
FACTOR_WORTH = 40.0  # a factorisation's time over one substitution's, about what a plate of 5,000 elements takes
COLUMN = 0.5  # a column of G's time over one substitution's, many of them taken at once
DENSE = 1000.0  # the freedoms at S whose equations take as long as one substitution
AT_ONCE = 64  # columns of G worked out at a time


class SteppedShell:
    """The shell `solve_facet` solves with these holds, loads and ties, solved again for each laminate it is given."""

    def __init__(self, held: Mapping[tuple[int, int], float], forces: np.ndarray | None = None, pressure: np.ndarray | None = None,
                 ties: Sequence[Tie] = (), glued: Sequence[Glued] = (), axes: Mapping[int, np.ndarray] | None = None):
        self.held, self.forces, self.pressure, self.ties, self.glued, self.axes = dict(held), forces, pressure, ties, glued, axes
        self.factored = self.iterations = 0  # how often the stiffness was factored, and the corrections in all
        self.spent: list[float] = []  # what each solve since the last factorisation cost, in substitutions, its new columns of G left out
        self.K: csr_matrix | None = None

    def solve(self, shell: FacetShell) -> FacetSolution:
        """The solution of this shell: the same nodes, elements and reference as the first, its sections as they are now."""
        if self.K is None:
            first = solve_facet(shell, dict(self.held), self.forces, pressure=self.pressure, ties=self.ties, glued=self.glued, axes=self.axes)
            self._keep(shell, first)
            return first
        everyone = np.arange(shell.element_count)
        now = facet_sections(shell, everyone)
        changed = np.flatnonzero(np.any([(a != b).reshape(len(everyone), -1).any(axis=1) for a, b in zip(now, self.sections)], axis=0))
        self.sections = now
        if changed.size:
            k = self._stiffness(shell, changed)
            by = k - self.k[changed]
            np.add.at(self.K.data, self.where[changed].ravel(), by.ravel())
            self.k[changed] = k
            self.rows[changed] = self._state_rows(shell, changed)
        u = self.u.copy()
        if self.free.size:
            if changed.size:
                self._change(changed, by)
            u = self._correct(u)
            if u is None:  # slow, or lost: factored again as the stiffness stands, summed afresh so no rounding is carried on
                self._factor()
                u = self._correct(self.u.copy())
                if u is None:
                    raise KernelError("the solve produced displacements that do not settle; the stiffness matrix is singular or badly scaled")
        self.u = u
        return self._solution(shell, u)

    # ------------------------------------------------------------------------------------------------------------ what is kept

    def _keep(self, shell: FacetShell, first: FacetSolution) -> None:
        n, ne = shell.node_count, shell.element_count
        everyone, size = np.arange(ne), DOFS * n
        self.frames = first.frames
        self.folds, self.bends = fold_elements(shell), element_bends(shell)
        self.sections = facet_sections(shell, everyone)
        self.k = self._stiffness(shell, everyone)
        self.rows = self._state_rows(shell, everyone)
        dofs = facet_dofs(np.asarray(shell.elements))
        rows, cols = np.repeat(dofs, ELEMENT_DOFS, axis=1).ravel(), np.tile(dofs, (1, ELEMENT_DOFS)).ravel()
        glue = assemble_glue(n, self.glued).tocoo() if self.glued else None
        places = rows.astype(np.int64) * size + cols
        if glue is not None:
            places = np.r_[places, glue.row.astype(np.int64) * size + glue.col]
        held_in, at = np.unique(places, return_inverse=True)
        self.where = at[:rows.size].reshape(ne, -1)
        self.glue = None if glue is None else (at[rows.size:], glue.data)
        starts = np.searchsorted(held_in // size, np.arange(size + 1))
        self.K = csr_matrix((np.zeros(held_in.size), held_in % size, starts), shape=(size, size))
        self.dofs = dofs
        held_dofs = np.array(sorted(DOFS * node + dof for node, dof in self.held), dtype=int)
        self.T, self.kept, self.fixed = tied_space(n, held_dofs, self.ties, self.axes)
        self.free = np.setdiff1d(np.arange(self.kept.size), self.fixed)
        self.P = None if self.T is None else self.T[:, self.free].tocsr()  # the free freedoms' part of every node's
        self.place = np.full(size, -1)  # each freedom's place among the free ones, where none is tied or turned
        if self.T is None:
            self.place[self.free] = np.arange(self.free.size)
        load = np.zeros((n, DOFS)) if self.forces is None else np.array(self.forces, dtype=float).reshape(n, DOFS)
        if self.pressure is not None:
            load = load + facet_pressure_loads(shell, self.pressure)
        self.load = self.T.T @ load.ravel() if self.T is not None else load.ravel()
        self.u = np.zeros(self.kept.size)
        self.u[self.fixed] = [self.held[(int(self.kept[r]) // DOFS, int(self.kept[r]) % DOFS)] for r in self.fixed]
        self._factor()
        if self.free.size:
            self.u = self._correct(self.u)
            if self.u is None:
                raise KernelError("the solve produced displacements that do not settle; the stiffness matrix is singular or badly scaled")

    def _stiffness(self, shell: FacetShell, elements: np.ndarray) -> np.ndarray:
        return element_stiffness_facet(shell, elements, element_frames(shell, elements), self.folds[elements], self.bends).reshape(len(elements), -1)

    @staticmethod
    def _state_rows(shell: FacetShell, elements: np.ndarray) -> np.ndarray:
        """(k, 8, 24): the membrane strain, curvature and transverse shear strain at each element's centroid from its nodes' dofs in the
        global axes, as `facet_states` takes them, the incompatible modes' share with them."""
        frames = element_frames(shell, elements)
        middle, gauss = [(0.0, 0.0)], [(float(xi), float(eta)) for xi, eta in GAUSS_POINTS]
        J, det = jacobians_all(frames.xy, middle)
        Bm, Bb, Bs = (rows[0] for rows in shell_rows_all(frames.xy, middle, J))
        if INCOMPATIBLE and len(elements):
            J_g, det_g = jacobians_all(frames.xy, gauss)
            Bm_g, Bb_g, _ = shell_rows_all(frames.xy, gauss, J_g)
            A, B, _, _ = facet_sections(shell, elements)
            k_aa, k_au = incompatible_stiffness(frames.xy, J_g, det_g, A, B, Bm_g, Bb_g)
            Bm = Bm - incompatible_rows_all(frames.xy, middle, J, det)[0] @ np.linalg.solve(k_aa, k_au)
        return np.concatenate([Bm, Bb, Bs], axis=1) @ (PICK @ facet_links(frames))

    # --------------------------------------------------------------------------------------------------------------- the solve

    def _factor(self) -> None:
        """The stiffness summed afresh from its elements and factored, each freedom scaled by its own stiffness as `solve_facet` does."""
        self.K.data[:] = np.bincount(self.where.ravel(), weights=self.k.ravel(), minlength=self.K.data.size)
        if self.glue is not None:
            np.add.at(self.K.data, *self.glue)
        if not self.free.size:
            return
        K = (self.T.T @ self.K @ self.T).tocsr() if self.T is not None else self.K
        K_ff = K[self.free][:, self.free].tocsc()
        diagonal = K_ff.diagonal()
        if (diagonal <= 0.0).any():
            raise KernelError("a freedom has no stiffness; a wall can move as a rigid body. Hold it somewhere")
        self.scale = 1.0 / np.sqrt(diagonal)
        try:
            self.factors = factor_stiffness((K_ff.multiply(self.scale[:, None]).multiply(self.scale[None, :])).tocsc())
        except RuntimeError as exc:
            raise KernelError(f"the stiffness matrix is singular ({exc}); a wall can move as a rigid body. Hold it somewhere") from None
        pivots = self.factors.pivots
        if pivots.min() <= SINGULAR_PIVOT_RATIO * pivots.max():
            raise KernelError(f"the stiffness matrix is singular to working precision (smallest scaled pivot {pivots.min():.2g} against "
                              f"{pivots.max():.2g}); a wall can move as a rigid body. Hold it somewhere")
        self.factored += 1
        self.spent = []
        self.S = np.zeros(0, dtype=int)  # the free freedoms changed since, `at` each one's place among them, and D and G there
        self.at = np.full(self.free.size, -1)
        self.D, self.G = np.zeros((0, 0)), np.zeros((0, 0))
        self.dense = None

    def _times(self, u: np.ndarray) -> np.ndarray:
        return self.T.T @ (self.K @ (self.T @ u)) if self.T is not None else self.K @ u

    def _change(self, changed: np.ndarray, by: np.ndarray) -> None:
        """D and G with these elements' stiffness changed `by` this; the stiffness factored again where that costs less."""
        dofs, where = np.unique(self.dofs[changed], return_inverse=True)
        where = where.reshape(len(changed), -1)
        D = np.zeros((dofs.size, dofs.size))
        np.add.at(D, (np.repeat(where, ELEMENT_DOFS, axis=1).ravel(), np.tile(where, (1, ELEMENT_DOFS)).ravel()), by.ravel())
        if self.P is None:
            free = self.place[dofs]
            D, free = D[np.ix_(free >= 0, free >= 0)], free[free >= 0]
        else:
            P = self.P[dofs]
            free = np.unique(P.indices)
            P = P[:, free].toarray()
            D = P.T @ D @ P
        new = free[self.at[free] < 0]
        before, count = self.S.size, self.S.size + new.size
        cost = 1.0 + (count / DENSE) ** 3
        if COLUMN * new.size > FACTOR_WORTH or cost * len(self.spent) > FACTOR_WORTH + sum(self.spent):  # the new columns alone cost more
            self._factor()  # than the factors, or a solve now costs more than one costs on average since they were taken, their own cost
            return  # among them
        self.spent.append(cost)
        if new.size:
            self.S = np.r_[self.S, new]
            self.at[new] = np.arange(before, count)
            G, wider = np.zeros((count, count)), np.zeros((count, count))
            G[:before, :before], wider[:before, :before] = self.G, self.D
            for k in range(0, new.size, AT_ONCE):
                some = new[k:k + AT_ONCE]
                unit = np.zeros((self.free.size, some.size))
                unit[some, np.arange(some.size)] = 1.0
                G[:, before + k:before + k + some.size] = self._substitute(unit)[self.S]
            G[before:, :before] = G[:before, before:].T
            self.G, self.D = G, wider
        at = self.at[free]
        self.D[np.ix_(at, at)] += D
        self.dense = lu_factor(np.eye(count) + self.G @ self.D, check_finite=False)

    def _substitute(self, r: np.ndarray) -> np.ndarray:
        """K0^-1 r, one vector or a column each."""
        scale = self.scale if r.ndim == 1 else self.scale[:, None]
        return scale * self.factors.solve(scale * r)

    def _correct(self, u: np.ndarray) -> np.ndarray | None:
        """The displacements from `u` that hold the equations to `CLOSE`; None where `MOST_CORRECTIONS` do not bring them there."""
        free, scale, S = self.free, self.scale, self.S
        load, moved = self.load[free], np.zeros_like(u)
        moved[self.fixed] = u[self.fixed]
        rhs = float(np.linalg.norm(scale * (load - self._times(moved)[free] if moved.any() else load)))
        if rhs == 0.0:
            u[free] = 0.0
            return u
        r = load - self._times(u)[free]
        for turn in range(MOST_CORRECTIONS + 1):
            if float(np.linalg.norm(scale * r)) <= CLOSE * rhs:
                return u
            if turn == MOST_CORRECTIONS:
                break
            x = r
            if S.size:  # the last solve held the equations, so what is left first lies at S, but for rounding the next turn takes
                there = self.G @ r[S] if turn == 0 else self._substitute(r)[S]
                x = r.copy()
                x[S] -= self.D @ lu_solve(self.dense, there, check_finite=False)
            x = self._substitute(x)
            if not np.isfinite(x).all():
                break
            moved[:] = 0.0
            moved[free] = x
            u[free] += x
            r = r - self._times(moved)[free]
            self.iterations += 1
        return None

    def _solution(self, shell: FacetShell, u: np.ndarray) -> FacetSolution:
        n, size = shell.node_count, DOFS * shell.node_count
        residual = self._times(u) - self.load
        reaction = np.zeros(size)
        if self.T is not None:
            reaction[self.kept[self.fixed]] = residual[self.fixed]
            if self.axes:
                reaction[self.kept] = own_axes_transform(n, self.axes)[self.kept][:, self.kept] @ reaction[self.kept]
            u = self.T @ u
        else:
            reaction[self.fixed] = residual[self.fixed]
        state = (self.rows @ u[self.dofs][:, :, None])[:, :, 0]
        strain, curvature, shear = state[:, :3], state[:, 3:6], state[:, 6:]
        A, B, D, H = self.sections
        on = lambda stiffness, values: (stiffness @ values[:, :, None])[:, :, 0]  # noqa: E731
        return FacetSolution(shell=shell, frames=self.frames, displacement=u.reshape(n, DOFS), reaction=reaction.reshape(n, DOFS),
                             strain=strain, curvature=curvature, shear_strain=shear, section_force=on(A, strain) + on(B, curvature),
                             moment=on(B, strain) + on(D, curvature), shear_force=on(H, shear),
                             free_residual=float(np.abs(residual[self.free]).max()) if self.free.size else 0.0)
