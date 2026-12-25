"""One layer of continuum shell elements read as the shell at its mid-surface (ADR-0105 amendment 3).

A continuum shell (SC8R) looks like a brick and behaves like a shell: its thickness is the distance between its bottom and top
faces, its plies are stacked from the bottom face to the top one, and its nodes have displacements only. Where a part is one such
element through its thickness, flat, with its thickness along z, it is the same plate as the four-node shell on its mid-surface:
each pair of nodes across the thickness becomes one node, which keeps the bottom node's label, and each ply takes its share of the
distance between the faces (the layer lines of a continuum shell are relative thicknesses). Anything else is refused in words: more
than one element through the thickness, a thickness that is not along +z or not the same everywhere, and faces that are not flat.

The faces are numbered as the element lists its nodes (S1 the bottom, 1 to 4; S2 the top, 5 to 8; S3 to S6 the sides 1-2, 2-3, 3-4
and 4-1); `stack direction` 1 or 2 stacks the plies along another of the element's own directions, which turns that numbering.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .model import DeckError

CONTINUUM_SHELL_TYPES = ("SC8R",)
# The bottom and the top face, as positions in the element's eight nodes, for each direction the plies may be stacked along: the
# element's own third direction as it lists its nodes (the default), or its first or second, the nodes then taken in the cyclic
# order that keeps the element right-handed.
STACKS: dict[int, tuple[tuple[int, int, int, int], tuple[int, int, int, int]]] = {
    3: ((0, 1, 2, 3), (4, 5, 6, 7)),
    1: ((0, 3, 7, 4), (1, 2, 6, 5)),
    2: ((0, 4, 5, 1), (3, 7, 6, 2)),
}
FACES: dict[str, tuple[int, int, int, int]] = {
    "S1": (0, 1, 2, 3), "S2": (4, 5, 6, 7), "S3": (0, 1, 5, 4), "S4": (1, 2, 6, 5), "S5": (2, 3, 7, 6), "S6": (3, 0, 4, 7),
}
TOLERANCE = 1e-6  # of the thickness: how far a pair may lean, the faces may be from flat and the thickness from uniform


@dataclass(frozen=True)
class MidSurface:
    """A part of continuum shells as the shell on its mid-surface."""

    labels: list[int]  # the mid-surface's nodes: the bottom face's labels, then any node of no element
    xyz: list[tuple[float, float, float]]  # in the plane z = 0
    connectivity: list[tuple[int, int, int, int]]
    partner: dict[int, int]  # each node of an element -> the node across the thickness from it
    bottom: frozenset[int]  # the nodes of the bottom face, whose labels the mid-surface keeps
    thickness: float
    level: float  # the height (z) the mid-surface stood at in the file
    stack: int  # the element direction the plies are stacked along
    sides: dict[str, str]  # each face S1 to S6 as the shell names it: SNEG, SPOS or an edge E1 to E4

    def kept(self, label: int) -> int:
        """The mid-surface node a node of the part became."""
        return label if label in self.bottom or label not in self.partner else self.partner[label]


def _stack_of(xyz: dict[int, np.ndarray], connectivity: list[tuple[int, ...]], name: str) -> int:
    """The element direction nearest +z, the same in every element: what `stack direction=ORIENTATION` chooses for a plate whose
    orientation has its third axis along +z, the only one read here."""
    found = set()
    for nodes in connectivity:
        best, most = 3, -np.inf
        for stack, (low, high) in STACKS.items():
            across = np.mean([xyz[nodes[h]] - xyz[nodes[b]] for b, h in zip(low, high)], axis=0)
            length = float(np.linalg.norm(across))
            along = across[2] / length if length > 0.0 else -np.inf
            if along > most:
                best, most = stack, along
        found.add(best)
    if len(found) != 1:
        raise DeckError(f"part {name!r}: its continuum shells are not all stacked along the same of their own directions "
                        f"({', '.join(str(s) for s in sorted(found))}); state one with stack direction=1, 2 or 3")
    return found.pop()


def mid_surface(name: str, labels: list[int], coordinates: list[tuple[float, float, float]], connectivity: list[tuple[int, ...]],
                stack: int | None) -> MidSurface:
    """The part's continuum shells as four-node shells on their mid-surface; `stack`, the element direction the plies are stacked
    along (1, 2 or 3), or None for the one nearest +z. A part this cannot be said of is refused with what stands against it."""
    xyz = {label: np.asarray(point, dtype=float) for label, point in zip(labels, coordinates)}
    for nodes in connectivity:
        missing = [n for n in nodes if n not in xyz]
        if missing:
            raise DeckError(f"part {name!r}: an element names node {missing[0]}, which the part does not define")
    chosen = stack if stack is not None else _stack_of(xyz, connectivity, name)
    low, high = STACKS[chosen]
    partner: dict[int, int] = {}
    bottom: set[int] = set()
    top: set[int] = set()
    for nodes in connectivity:
        for b, h in zip(low, high):
            under, over = nodes[b], nodes[h]
            if under in top or over in bottom:
                raise DeckError(f"part {name!r}: more than one continuum shell through the thickness (node {under if under in top else over} "
                                "is on the top of one element and the bottom of another). One layer of them is read as a shell; a stack "
                                "of them is not. Where the plies are stacked along another of the elements' own directions, the section "
                                "states it with stack direction=1 or 2")
            if partner.get(under, over) != over or partner.get(over, under) != under:
                raise DeckError(f"part {name!r}: node {under} lies across the thickness from more than one node; continuum shells are "
                                "read where they stand in one layer, each node over one other")
            partner[under], partner[over] = over, under
            bottom.add(under)
            top.add(over)
    across = np.array([xyz[partner[b]] - xyz[b] for b in sorted(bottom)])
    thickness = float(np.median(across[:, 2]))
    lean = float(np.abs(across[:, :2]).max())
    if thickness <= 0.0 or lean > max(TOLERANCE * abs(thickness), 1e-12):
        direction = "-z" if thickness < 0.0 and lean <= TOLERANCE * abs(thickness) else "a direction other than z"
        raise DeckError(f"part {name!r}: its continuum shells are stacked along {direction}. A plate is read in the x-y plane with its "
                        "plies stacked along +z, from the elements' bottom face to their top face")
    if float(np.abs(across[:, 2] - thickness).max()) > TOLERANCE * thickness:
        raise DeckError(f"part {name!r}: its continuum shells are {across[:, 2].min():g} to {across[:, 2].max():g} thick; a plate of "
                        "one thickness is read")
    level = np.array([xyz[b][2] for b in sorted(bottom)])
    if float(level.max() - level.min()) > TOLERANCE * thickness:
        raise DeckError(f"part {name!r}: the bottom face of its continuum shells is not flat (z from {level.min():g} to "
                        f"{level.max():g}); a flat plate is read")
    kept = [label for label in labels if label in bottom or label not in partner]
    sides: dict[str, str] = {}
    for face, corners in FACES.items():
        if set(corners) == set(low):
            sides[face] = "SNEG"
        elif set(corners) == set(high):
            sides[face] = "SPOS"
        else:
            first, second = sorted(low.index(c) for c in corners if c in low)
            sides[face] = f"E{first + 1}" if second == first + 1 else "E4"
    return MidSurface(
        labels=kept,
        xyz=[(float(xyz[label][0]), float(xyz[label][1]), 0.0 if label in bottom else float(xyz[label][2])) for label in kept],
        connectivity=[(nodes[low[0]], nodes[low[1]], nodes[low[2]], nodes[low[3]]) for nodes in connectivity],
        partner=partner, bottom=frozenset(bottom), thickness=thickness, level=float(np.median(level)) + 0.5 * thickness, stack=chosen,
        sides=sides,
    )
