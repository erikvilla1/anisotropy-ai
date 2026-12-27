"""A part cut at a symmetry plane, joined to its mirror image and followed to failure whole (ADR-0205 amendment 10).

A break that runs along the cut lies half in the modelled part and half in its mirror image. The crack band
(`facet_softening`) charges a row of elements a crack's whole energy, so the row on the cut and its image pay for one crack twice,
and the part reads too strong. Charging the row half does not mend it: whether one row beside the plane breaks or both is a thing of
the whole part. So the image is joined on, the whole is solved, and what is answered is the modelled part's:

- `cut_of` reads a support's nodes as a cut: one plane across one of the part's axes, with the part on one side of it. `merged` puts
  the supports of one plane together, and refuses two planes across one axis (a part that repeats, not one cut in half).
- `join` makes the whole. Each cut across another axis doubles it. The cut's own nodes are shared between the part and its image; any
  other node on the plane stays two, as an open crack's faces are. An image's element lists its nodes the other way round, so its
  normal goes on through the plane, and it has the same laminate counted from the same direction: the plies run on through the plane.
- What is on the part is on its image: with M the mirror (diagonal, 1 or -1), a displacement or force v is M v there, a turn or
  couple is det(M) M v, and a pressure is the same number. The cut's holds go. The motions of the whole they stopped are stopped at
  the fewest points instead (`part_rigid.fewest_points`), where nothing pushes the part and the holds carry nothing.
- `Joined.fold` reads the whole's `Softening` back: each modelled element with the first onset and the most damage of its copies, and
  the forces, work and energy the modelled part's share of the whole's.

`runs_on` compares the whole with the part held at its cuts before any ply fails. They are the same where the laminate is its own mirror
image in what the loads ask of it; where they are not, the part as cut is not half of a part whose plies run on, and it is refused.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from types import SimpleNamespace

import numpy as np

from .facet_shell import FacetShell, Glued, Tie, facet_pressure_loads, solve_facet
from .facet_softening import Softening
from .mesh import KernelError

AXIS = "xyz"
FLAT = 1e-6  # a node this share of the part's size off a plane lies on it
ALIKE = 0.03  # the whole's work and the cut part's, before any ply fails, may differ by this share: the mark for two meshes of one part
WHOLE = "model the whole part"


class NotHalf(KernelError):
    """The part as cut is not half of a whole that can be made by its mirror image: why, in words for the engineer."""


@dataclass(frozen=True)
class Cut:
    """A plane a part is cut at: its axis (0 to 2) and place (m), the shell nodes the cut holds, and the supports that state it."""

    axis: int
    at: float
    nodes: np.ndarray
    names: tuple[str, ...]


def cut_of(nodes: np.ndarray, on: np.ndarray, axis: int, name: str) -> Cut | str:
    """The cut a support's nodes `on` make across `axis`, or why they make none, in words."""
    size = float(np.linalg.norm(np.ptp(nodes, axis=0)))
    at = float(np.median(nodes[on, axis]))
    if np.abs(nodes[on, axis] - at).max() > FLAT * size:
        return f"{name}'s edges do not lie in one plane across {AXIS[axis]}"
    away = nodes[:, axis] - at
    if away.min() < -FLAT * size and away.max() > FLAT * size:
        return f"the part lies on both sides of {name}'s plane"
    return Cut(axis, at, np.unique(on), (name,))


def merged(nodes: np.ndarray, cuts: Sequence[Cut]) -> list[Cut]:
    """The cuts with those of one plane put together, in the order stated. Two planes across one axis are refused."""
    size = float(np.linalg.norm(np.ptp(nodes, axis=0)))
    out: dict[int, Cut] = {}
    for cut in cuts:
        before = out.get(cut.axis)
        if before is None:
            out[cut.axis] = cut
        elif abs(before.at - cut.at) > FLAT * size:
            raise NotHalf(f"{' and '.join(before.names)} and {' and '.join(cut.names)} are two planes across {AXIS[cut.axis]}, and a part "
                              f"followed to failure is mirrored about one plane across each axis: {WHOLE}")
        else:
            out[cut.axis] = replace(before, nodes=np.union1d(before.nodes, cut.nodes), names=before.names + cut.names)
    return list(out.values())


@dataclass(frozen=True)
class Joined:
    """The whole and what it was made of: `to[c]` is each modelled node's node in copy c, `signs[c]` that copy's mirror, the part
    itself first. Its elements are the part's, copy after copy."""

    shell: FacetShell
    cuts: tuple[Cut, ...]
    to: np.ndarray  # (copies, n)
    signs: np.ndarray  # (copies, 3)

    @property
    def copies(self) -> int:
        return len(self.signs)

    @property
    def six(self) -> np.ndarray:
        """Each copy's signs on a node's six: three along the axes, three about them."""
        return np.hstack([self.signs, self.signs.prod(axis=1)[:, None] * self.signs])

    def forces(self, forces: np.ndarray) -> np.ndarray:
        """Nodal forces and couples on the whole. A cut's node takes each copy's, its own part's and its image's together."""
        out = np.zeros((self.shell.node_count, 6))
        for to, six in zip(self.to, self.six, strict=True):
            np.add.at(out, to, six * np.asarray(forces, dtype=float).reshape(-1, 6))
        return out

    def pressure(self, pressure: np.ndarray) -> np.ndarray:
        return np.tile(pressure, self.copies)

    def held(self, held: Mapping[tuple[int, int], float], axes: Mapping[int, np.ndarray] | None = None
             ) -> tuple[dict[tuple[int, int], float], dict[int, np.ndarray]]:
        """The holds (the cuts' already out) on every copy. A node held in its own axes has them mirrored, turned over where that
        leaves them left-handed, with the values along them."""
        axes = axes or {}
        out: dict[tuple[int, int], float] = {}
        own: dict[int, np.ndarray] = {}
        shared = set(np.concatenate([cut.nodes for cut in self.cuts]).tolist())
        for node in shared & set(axes):  # what its axes hold must be the same seen from both sides
            for kind in (0, 3):
                rows = axes[node][[d for d in range(3) if (node, d + kind) in held]]
                on = rows.T @ rows
                if any(np.abs(s[:, None] * on * s - on).max() > FLAT for s, to in zip(self.signs, self.to, strict=True) if to[node] == node):
                    raise NotHalf(f"an edge held in its own directions meets the cut of {self.named()} at a slant, where its mirror image "
                                      f"is held in others: {WHOLE}")
        for to, signs, six in zip(self.to, self.signs, self.six, strict=True):
            for (node, dof), value in held.items():
                sign = (signs.prod() if dof < 3 else 1.0) if node in axes else six[dof]
                key, value = (int(to[node]), dof), float(sign * value) + 0.0
                if abs(out.setdefault(key, value) - value) > 0.0:
                    raise NotHalf(f"a support moves the cut of {self.named()} across its plane, and a part cut at a symmetry plane "
                                      f"does not move across it: {WHOLE}")
            for node, rows in axes.items():
                own.setdefault(int(to[node]), signs.prod() * np.asarray(rows, dtype=float) * signs)
        return out, own

    def ties(self, ties: Sequence[Tie]) -> tuple[Tie, ...]:
        out: dict[int, Tie] = {}
        for to, signs in zip(self.to, self.signs, strict=True):
            for tie in ties:
                node, masters = int(to[tie.node]), tuple(int(to[m]) for m in tie.masters)
                if node not in out:
                    out[node] = Tie(node, masters, tie.weights, tuple(float(v) for v in signs * np.asarray(tie.offset)))
                elif any(weight > FLAT and master not in out[node].masters for master, weight in zip(masters, tie.weights, strict=True)):
                    raise NotHalf(f"a bonded wall is cut at the plane of {self.named()} and the wall under it is not: {WHOLE}")
        return tuple(out.values())

    def glued(self, glued: Sequence[Glued]) -> tuple[Glued, ...]:
        """Every glued node on every copy: one on a cut is glued twice, each with the half of its area that copy bears."""
        return tuple(replace(g, node=int(to[g.node]), masters=tuple(int(to[m]) for m in g.masters),
                             normal=tuple(float(v) for v in signs * np.asarray(g.normal)))
                     for to, signs in zip(self.to, self.signs, strict=True) for g in glued)

    def named(self) -> str:
        return " and ".join(name for cut in self.cuts for name in cut.names)

    def mean(self, displacement: np.ndarray) -> np.ndarray:
        """The modelled part's displacement (n, 6): its copies' mean, each mirrored back. What the whole does as one that the cuts
        stopped falls out."""
        return np.mean([six * displacement[to] for to, six in zip(self.to, self.six, strict=True)], axis=0)

    def share(self, reaction: np.ndarray) -> np.ndarray:
        """The modelled part's share of the whole's nodal forces (n, 6): the copies' mean, and at a cut's node the part of it that is
        not its image's."""
        times = np.array([(self.to == self.to[0]).sum(axis=0)]).T  # how many copies share the node
        return self.mean(reaction) / times

    def fold(self, found: Softening) -> Softening:
        """The whole's following to failure as the modelled part's (see the module)."""
        def over(value: np.ndarray | None, how) -> np.ndarray | None:
            return None if value is None else how(value.reshape(self.copies, -1, *value.shape[1:]), axis=0)

        never = np.iinfo(int).max
        step = None if found.step is None else over(np.where(found.step < 0, never, found.step), np.min)
        return replace(
            found, curve=[(factor, largest, work / self.copies if not found.pull else work * self.copies) for factor, largest, work in found.curve],
            pull=[pull / self.copies for pull in found.pull], step=None if step is None else np.where(step == never, -1, step),
            at_ultimate=over(found.at_ultimate, np.max), damage=over(found.damage, np.max), onset=over(found.onset, np.min),
            too_long=over(found.too_long, np.any), longest=over(found.longest, np.min), last=None,
            reactions=[self.share(reaction) for reaction in found.reactions], dissipated=found.dissipated / self.copies)


def join(shell: FacetShell, cuts: Sequence[Cut]) -> Joined:
    """The shell joined to its mirror images across the cuts (`merged`), one after another."""
    n, size = shell.node_count, float(np.linalg.norm(np.ptp(shell.nodes, axis=0)))
    for cut in cuts:
        if (np.abs(shell.nodes[shell.elements][:, :, cut.axis] - cut.at) <= FLAT * size).all(axis=1).any():
            raise NotHalf(f"a wall lies in the plane of {' and '.join(cut.names)}, where its mirror image would lie on it: {WHOLE}")
    nodes, to, signs = shell.nodes.copy(), [np.arange(n)], [np.ones(3)]
    for cut in cuts:
        apart = len(to) * n  # past every number given so far, so a node an earlier cut shares stays shared in this cut's images
        on = np.zeros(n, dtype=bool)
        on[cut.nodes] = True
        nodes[cut.nodes, cut.axis] = cut.at
        mirror = np.where(np.arange(3) == cut.axis, -1.0, 1.0)
        for before, sign in zip(list(to), list(signs), strict=True):
            to.append(np.where(on, before, before + apart))  # numbered with gaps, closed up below
            signs.append(sign * mirror)
    to, signs = np.array(to), np.array(signs)
    kept, small = np.unique(to, return_inverse=True)
    small = small.reshape(to.shape)
    places = np.zeros((len(kept), 3))
    centre = np.array([next((cut.at for cut in cuts if cut.axis == a), 0.0) for a in range(3)])
    for own, sign in zip(small[::-1], signs[::-1], strict=True):
        places[own] = centre + sign * (nodes - centre)
    order = [[0, 1, 2, 3] if sign.prod() > 0 else [0, 3, 2, 1] for sign in signs]
    copies = len(signs)
    reference = np.asarray(shell.reference, dtype=float)
    whole = FacetShell(nodes=places, elements=np.concatenate([own[shell.elements][:, way] for own, way in zip(small, order, strict=True)]),
                       section_of=np.tile(np.asarray(shell.section_of, dtype=int), copies), sections=shell.sections,
                       reference=reference if reference.ndim == 1 else np.tile(reference, (copies, 1)), drilling=shell.drilling)
    return Joined(shell=whole, cuts=tuple(cuts), to=small, signs=signs)


def held_whole(joined: Joined, held: dict[tuple[int, int], float], axes: Mapping[int, np.ndarray], ties: Sequence[Tie] = ()
               ) -> dict[tuple[int, int], float]:
    """The whole's holds with the fewest that stop it moving as one body, each at a node no tie carries (`part_rigid.fewest_points`)."""
    from .part_rigid import fewest_points, flat_normals, free_motions, held_rows, scale
    from .part_solve import Hold

    shell = joined.shell
    freedoms: dict[int, list[int]] = {}
    for node, dof in held:
        freedoms.setdefault(node, []).append(dof + 1)
    holds = {node: Hold(tuple(sorted(kept)), axes.get(node)) for node, kept in freedoms.items()}
    corners = shell.nodes[shell.elements]
    walls = SimpleNamespace(mesh=SimpleNamespace(elements=shell.elements),
                            normals=np.cross(corners[:, 2] - corners[:, 0], corners[:, 3] - corners[:, 1]))
    centre, size = scale(shell.nodes)
    free = free_motions(held_rows(shell.nodes, holds, centre, size, flat_normals(walls, [n for n, h in holds.items() if max(h.freedoms) > 3])))
    tied = {tie.node for tie in ties}
    candidates = np.array([n for n in range(shell.node_count) if n not in tied and n not in axes], dtype=np.int64)
    return held | {(node, axis): 0.0 for node, axis in fewest_points(shell.nodes, candidates, holds, free, centre, size) or []}


def runs_on(shell: FacetShell, held: dict[tuple[int, int], float], joined: Joined, whole: dict[tuple[int, int], float],
            forces: np.ndarray | None = None, pressure: np.ndarray | None = None, ties: Sequence[Tie] = (), glued: Sequence[Glued] = (),
            axes: Mapping[int, np.ndarray] | None = None, own: Mapping[int, np.ndarray] | None = None) -> None:
    """Refuses a part whose whole, its plies run on, is not the part as held at its cuts before any ply fails (see the module)."""
    def work(of: FacetShell, holds, force, press, tied, stuck, along) -> float:
        solution = solve_facet(of, holds, force, pressure=press, ties=tied, glued=stuck, axes=along)
        if force is None and press is None:
            return float((solution.reaction * solution.displacement).sum())
        load = np.zeros_like(solution.displacement) if force is None else np.asarray(force, dtype=float).reshape(-1, 6)
        return float(((load + (0.0 if press is None else facet_pressure_loads(of, press))) * solution.displacement).sum())

    cut = work(shell, held, forces, pressure, ties, glued, axes or {})
    both = work(joined.shell, whole, None if forces is None else joined.forces(forces), None if pressure is None else joined.pressure(pressure),
                joined.ties(ties), joined.glued(glued), own or {}) / joined.copies
    if abs(both - cut) > ALIKE * abs(cut):
        raise NotHalf(f"the part cut at {joined.named()} is not half of a whole whose plies run on through the cut: joined to its mirror "
                          f"image it is {100 * abs(both / cut - 1):.2g} % {'softer' if (both > cut) != (forces is None and pressure is None) else 'stiffer'} "
                          f"before any ply fails, as a layup is whose angled plies have no opposite: {WHOLE}")
