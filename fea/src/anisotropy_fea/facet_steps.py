"""One shell solved many times over while its laminates change a few elements at a time (ADR-0205 amendment 6).

A part followed to failure (`facet_softening`) is solved once for every step its plies soften by, hundreds of times, and a step
changes the laminates of the few elements a crack runs through. `solve_facet` forms and factors the whole stiffness each time. Here
the stiffness is kept: a step forms again only the elements whose laminate changed and adds what they changed by, and the equations
are solved with the last factors and that change (Woodbury's formula). With K0 the stiffness factored, S the freedoms of the elements
changed since that a load has reached, D what the stiffness changed by there and G the share of K0's inverse at S, the solution of
(K0 + D) x = r is

    x = K0^-1 (r - D y),    (1 + G D) y = (K0^-1 r) at S,

one substitution with the factors a step, and one for each freedom the first time it is met, for its column of G. A flat part loaded in
its plane meets only half of its freedoms, the others at rest. The answer is put back into the equations and corrected until the residual
is `CLOSE` of the loads', about what the factors themselves leave, so it is the direct solve's and not an estimate of it. The freedoms
that no load reaches, as those a flat part with the same plies on both its sides would bend by, stay at rest and are not factored: their
equations are held to the same residual, and factored with the others from where they no longer hold. Where the
changes since the factors were taken have grown so many that a new factorisation pays, or the corrections do not come, the stiffness is
factored again. The first solve is `solve_facet`'s own, with every refusal it makes.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

import numpy as np
from scipy.linalg import lu_factor, lu_solve
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components

from .facet_shell import (
    DOFS, ELEMENT_DOFS, GAUSS_POINTS, INCOMPATIBLE, PICK, SINGULAR_PIVOT_RATIO, FacetShell, FacetSolution, Glued, Tie, assemble_glue,
    element_bends, element_frames, element_stiffness_facet, facet_dofs, facet_links, facet_pressure_loads, facet_sections, fold_elements,
    incompatible_rows_all, incompatible_stiffness, jacobians_all, own_axes_transform, shell_rows_all, solve_facet, tied_space)
from .factoring import factor
from .mesh import KernelError

CLOSE = 1e-12  # the residual a solve is corrected to, over the loads', each freedom scaled by its own stiffness
MOST_CORRECTIONS = 6  # past this many the stiffness is factored again
FACTOR_WORTH = 40.0  # a factorisation's time over one substitution's, about what a plate of 5,000 elements takes
COLUMN = 0.25  # a column of G's time over one substitution's, many of them taken at once
DENSE = 1000.0  # the freedoms at S whose equations take as long as one substitution
LINKED = 1e-13  # two freedoms, each scaled by its own stiffness, whose stiffness together is under this do not move each other
AT_ONCE = 64  # columns of G worked out at a time
# The work of a run, counted and never timed, so that it is the same however busy the machine is (ADR-0205 amendment 14). One unit is about what one
# processor of the machine the shares were measured on did in a second with nothing beside it, and in 1.4 to 1.7 s with two such runs beside it.
# Fitted to 13 runs of plates of 3,120 to 22,400 elements, 8 and 16 plies, in rows and in rings: the first solve, for each element; a solve, for each element; a ply read, its strain, stress and next tooth in one element; a substitution, a column of G and a
# factorisation, for each freedom factored; and the equations at S, for a thousand freedoms there, by their cube
FIRST, SOLVED, READ, SUBSTITUTED, COLUMN_OF, FACTORED, EQUATIONS = 1.5e-3, 4.5e-6, 0.4e-6, 0.1e-6, 0.12e-6, 50e-6, 0.14


class TooMuchWork(Exception):
    """A run of solves took more work than it was given (`SteppedShell.work`): `work`, what it had taken when it was stopped."""

    def __init__(self, work: float):
        super().__init__(f"stopped at {work:.4g} units of work")
        self.work = work


class SteppedShell:
    """The shell `solve_facet` solves with these holds, loads and ties, solved again for each laminate it is given."""

    def __init__(self, held: Mapping[tuple[int, int], float], forces: np.ndarray | None = None, pressure: np.ndarray | None = None,
                 ties: Sequence[Tie] = (), glued: Sequence[Glued] = (), axes: Mapping[int, np.ndarray] | None = None):
        self.held, self.forces, self.pressure, self.ties, self.glued, self.axes = dict(held), forces, pressure, ties, glued, axes
        self.factored = self.iterations = 0  # how often the stiffness was factored, and the corrections in all
        self.work = 0.0  # what the solves so far took, counted and not timed (`SOLVED`)
        self.spent: list[float] = []  # what each solve since the last factorisation cost, in substitutions, the columns of G left out
        self.K: csr_matrix | None = None

    def solve(self, shell: FacetShell) -> FacetSolution:
        """The solution of this shell: the same nodes, elements and reference as the first, its sections as they are now."""
        if self.K is None:
            first = solve_facet(shell, dict(self.held), self.forces, pressure=self.pressure, ties=self.ties, glued=self.glued, axes=self.axes)
            self._keep(shell, first)
            self.work += FIRST * shell.element_count
            return first
        self.work += SOLVED * shell.element_count
        everyone = np.arange(shell.element_count)
        now = facet_sections(shell, everyone)
        changed = np.flatnonzero(np.any([(a != b).reshape(len(everyone), -1).any(axis=1) for a, b in zip(now, self.sections)], axis=0))
        self.sections = now
        if changed.size:
            k = self._stiffness(shell, changed)
            np.add.at(self.K.data, self.where[changed].ravel(), (k - self.k[changed]).ravel())
            self.k[changed] = k
            self.rows[changed] = self._state_rows(shell, changed)
        u = self.u.copy()
        if self.free.size:
            self.changed[self._free_of(self.dofs[changed])] = True
            cost = 1.0 + (self.S.size / DENSE) ** 3
            if cost * len(self.spent) > FACTOR_WORTH + sum(self.spent):  # a solve now costs more than one costs on average since the
                self._factor()  # factorisation, its own cost among them: a new one pays
            self.spent.append(cost)
            u = self._correct(u)
            if u is None:  # slow, or lost: factored again as the stiffness stands, summed afresh so no rounding is carried on
                self._factor()
                u = self._correct(self.u.copy())
                if u is None and not self.moving.all():
                    self._factor(whole=True)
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
        self.is_fixed = np.isin(np.arange(self.kept.size), self.fixed)
        # what each free freedom moves of every node's (one where none is tied or turned)
        self.P = csr_matrix((np.ones(self.free.size), (self.free, np.arange(self.free.size))), shape=(size, self.free.size)) if self.T is None \
            else self.T[:, self.free].tocsr()
        load = np.zeros((n, DOFS)) if self.forces is None else np.array(self.forces, dtype=float).reshape(n, DOFS)
        if self.pressure is not None:
            load = load + facet_pressure_loads(shell, self.pressure)
        self.load = self.T.T @ load.ravel() if self.T is not None else load.ravel()
        self.u = np.zeros(self.kept.size)
        self.u[self.fixed] = [self.held[(int(self.kept[r]) // DOFS, int(self.kept[r]) % DOFS)] for r in self.fixed]
        self._factor()
        if self.free.size:
            start, self.u = self.u, self._correct(self.u.copy())
            if self.u is None and not self.moving.all():
                self._factor(whole=True)
                self.u = self._correct(start.copy())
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

    def _factor(self, whole: bool = False) -> None:
        """The stiffness summed afresh from its elements and factored, each freedom scaled by its own stiffness as `solve_facet` does: of the
        freedoms that a load reaches, or of all of them where `whole`."""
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
        scaled = K_ff.multiply(self.scale[:, None]).multiply(self.scale[None, :]).tocsc()
        self.moving = np.ones(self.free.size, dtype=bool)
        if not whole:
            linked = scaled.copy()
            linked.data = (np.abs(linked.data) > LINKED).astype(float)
            linked.eliminate_zeros()
            group = connected_components(linked, directed=False)[1]
            pushed = np.abs(self.scale * (self.load[self.free] - self._times(np.where(self.is_fixed, self.u, 0.0))[self.free]))
            reached = np.unique(group[(pushed > LINKED * pushed.max()) | (self.u[self.free] != 0.0)])
            self.moving = np.isin(group, reached)
        try:
            self.factors = factor(scaled if self.moving.all() else scaled[self.moving][:, self.moving], repairs=True)
        except RuntimeError as exc:
            raise KernelError(f"the stiffness matrix is singular ({exc}); a wall can move as a rigid body. Hold it somewhere") from None
        pivots = self.factors.pivots
        if pivots.min() <= SINGULAR_PIVOT_RATIO * pivots.max():
            raise KernelError(f"the stiffness matrix is singular to working precision (smallest scaled pivot {pivots.min():.2g} against "
                              f"{pivots.max():.2g}); a wall can move as a rigid body. Hold it somewhere")
        self.factored += 1
        self.work += FACTORED * np.count_nonzero(self.moving)
        self.spent = []
        self.K0 = self.K.data.copy()
        self.changed = np.zeros(self.free.size, dtype=bool)  # the free freedoms whose stiffness changed since, and S, those of them met
        self.S, self.G = np.zeros(0, dtype=int), np.zeros((0, 0))

    def _free_of(self, dofs: np.ndarray) -> np.ndarray:
        """The free freedoms that move any of these of the nodes'."""
        return np.unique(self.P[np.unique(dofs)].indices)

    def _times(self, u: np.ndarray) -> np.ndarray:
        return self.T.T @ (self.K @ (self.T @ u)) if self.T is not None else self.K @ u

    def _meet(self, new: np.ndarray) -> None:
        """G with these freedoms' columns too."""
        before = self.S.size
        self.S = np.r_[self.S, new]
        self.work += COLUMN_OF * new.size * np.count_nonzero(self.moving)
        G = np.zeros((self.S.size, self.S.size))
        G[:before, :before] = self.G
        for k in range(0, new.size, AT_ONCE):
            some = new[k:k + AT_ONCE]
            unit = np.zeros((self.free.size, some.size))
            unit[some, np.arange(some.size)] = 1.0
            G[:, before + k:before + k + some.size] = self._substitute(unit)[self.S]
        G[before:, :before] = G[:before, before:].T
        self.G = G

    def _change(self) -> np.ndarray:
        """D: what the stiffness at S changed by since it was factored."""
        P = self.P[:, self.S].tocsc()
        rows = np.unique(P.indices)
        P, starts = P[rows], self.K.indptr
        at = np.concatenate([np.arange(starts[row], starts[row + 1]) for row in rows])
        by = csr_matrix((self.K.data[at] - self.K0[at], self.K.indices[at], np.r_[0, np.cumsum(starts[rows + 1] - starts[rows])]),
                        shape=(rows.size, self.K.shape[1]))
        return (P.T @ by[:, rows] @ P).toarray()

    def _substitute(self, r: np.ndarray) -> np.ndarray:
        """K0^-1 r, one vector or a column each."""
        scale = (self.scale if r.ndim == 1 else self.scale[:, None])[self.moving]
        x = np.zeros_like(r)
        x[self.moving] = scale * self.factors.solve(scale * r[self.moving])
        return x

    def _correct(self, u: np.ndarray) -> np.ndarray | None:
        """The displacements from `u` that hold the equations to `CLOSE`; None where `MOST_CORRECTIONS` do not bring them there."""
        free, scale = self.free, self.scale
        load, moved = self.load[free], np.zeros_like(u)
        moved[self.fixed] = u[self.fixed]
        rhs = float(np.linalg.norm(scale * (load - self._times(moved)[free] if moved.any() else load)))
        if rhs == 0.0:
            u[free] = 0.0
            self.pushes = self._times(u)
            return u
        self.pushes = self._times(u)  # K u, kept in step with u: `_solution` reads the reactions from it
        r = load - self.pushes[free]
        for turn in range(MOST_CORRECTIONS + 1):
            left = scale * r
            if float(np.linalg.norm(left)) <= CLOSE * rhs:
                return u
            if turn == MOST_CORRECTIONS:
                break
            reached = np.abs(left) > CLOSE * rhs / np.sqrt(free.size)
            if (reached & ~self.moving).any():  # a freedom at rest until now
                break
            waiting = self.changed.copy()
            waiting[self.S] = False
            new = np.flatnonzero(waiting & reached)
            if COLUMN * new.size > FACTOR_WORTH:  # their columns cost more than new factors
                break
            if new.size:
                self._meet(new)
            x = r
            if self.S.size:
                if new.size or turn == 0:
                    D = self._change()
                    self.work += EQUATIONS * (1e-3 * self.S.size) ** 3
                    dense = lu_factor(np.eye(self.S.size) + self.G @ D, check_finite=False)
                # the last solve held the equations, so what is left lies at S, but for rounding the next turn takes
                x = r.copy()
                x[self.S] -= D @ lu_solve(dense, self.G @ r[self.S], check_finite=False)
            self.work += SUBSTITUTED * np.count_nonzero(self.moving)
            x = self._substitute(x)
            if not np.isfinite(x).all():
                break
            moved[:] = 0.0
            moved[free] = x
            u[free] += x
            more = self._times(moved)
            self.pushes += more
            r = r - more[free]
            self.iterations += 1
        return None

    def _solution(self, shell: FacetShell, u: np.ndarray) -> FacetSolution:
        n, size = shell.node_count, DOFS * shell.node_count
        residual = (self.pushes if self.free.size else self._times(u)) - self.load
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
