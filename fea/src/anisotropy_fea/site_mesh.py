"""A mesh of its own for a round place on a flat wall of a part: damage, the hole it leaves, or a stepped patch over it (ADR-0237).

A part's walls are meshed freely at one size (`part_solve.build_model`), which is far too coarse for what happens at damage and under a
patch: a fibre's stress is read about 1 mm from a hole's edge, and an adhesive passes its load across in the first few millimetres of
each step. Made that fine everywhere, or round the place freely, the part would hold more elements than a solve takes. So the place is
left out of the part's mesh (`part_solve.Site`), its circle's nodes kept, and this module lays circles of elements inside it, short
along the radius where the stress turns and as long round it as the circle's own:

- the **base** layer lies on the wall's drawn surface and joins the part's mesh node for node on the circle. Each `Ring` of it holds the
  plies left there, or none over a hole;
- the **patch** layer, where a ring has one, lies on a surface of its own beside the wall's, node over node, glued to the base through
  the adhesive (`facet_shell.Glued`), its levers from where the plies really are, so the load's step from one mid-surface to another
  bends the walls as it does in the part;
- a place whose middle holds plies has a core: a square of elements in the innermost circle and rows from it to the circle.

Every element keeps the wall's 0 degree direction and side A, so its plies are the setup's. Lengths in m, SI inside.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace

import numpy as np

from .facet_shell import Glued
from .part_solve import PartModel, PartSolveRefused, Region, Setup
from .wing_model import quadratic
from .wing_shape import ShellMesh

CORE_ROWS = 5  # rows of elements from the core's square to its circle
CORE_SQUARE = 0.45  # the square's half side, of the core's radius
EVEN_ROUND = 1e-6  # the circle's nodes lie evenly round it within this angle, rad: Gmsh lays a circle's nodes so
SAME_RADIUS_M = 1e-9  # two rings meet where their radii agree within this
PATCH = "patch"  # the wall id the patch's elements carry: no wall of a map is called so (they are W1, W2, ...)


@dataclass(frozen=True)
class Stack:
    """Plies as a `part_solve.Region` lists them, from side A to side B, and where their middle lies from the wall's drawn surface along
    the normal out of side A (m)."""

    plies: tuple
    middle_m: float


@dataclass(frozen=True)
class Glue:
    """The adhesive under a ring of the patch: where the layer's middle lies from the wall's drawn surface along the normal out of side A
    (m), and its stiffness per area in shear and in peel (Pa/m)."""

    middle_m: float
    shear: float
    peel: float


@dataclass(frozen=True)
class Ring:
    """One ring of the place, from its inner radius to its outer one (m; an inner radius of 0 is the core): the base's plies, the
    patch's, and the adhesive between them, each None where there is none; the radii its rows of elements end at, inner to outer; and
    what it is, for a reader."""

    inner_m: float
    outer_m: float
    base: Stack | None
    patch: Stack | None
    glue: Glue | None
    rows_m: tuple[float, ...]
    name: str = ""


@dataclass(frozen=True)
class SiteMesh:
    """A part's mesh with the place's own laid in it: the model and the setup (its regions the part's, then one for each ring's base and
    patch), each element's ring (-1 outside the place), whether it is the patch's, its distance from the place's middle (m) and, for
    each ring that has glue, its slice of the model's glued nodes."""

    model: PartModel
    setup: Setup
    ring_of: np.ndarray
    patch: np.ndarray
    radius_m: np.ndarray
    glue_of: dict[int, slice]
    around: int


def graded(inner_m: float, outer_m: float, first_m: float, last_m: float, most_m: float, growth: float = 1.5) -> tuple[float, ...]:
    """The radii rows of elements end at from `inner_m` to `outer_m`: the first row `first_m` deep and the last `last_m`, each next one
    away from its end `growth` times deeper up to `most_m`, all shrunk alike to fill the ring exactly."""
    length = outer_m - inner_m
    front, back = [], []
    a, b = min(first_m, length), min(last_m, length)
    while sum(front) + sum(back) < length * (1 - 1e-9):
        if a <= b:
            front.append(a)
            a = min(a * growth, most_m)
        else:
            back.append(b)
            b = min(b * growth, most_m)
    rows = np.array(front + back[::-1])
    ends = inner_m + np.concatenate([[0.0], np.cumsum(rows * length / rows.sum())])
    ends[-1] = outer_m
    return tuple(float(v) for v in ends)


def _circle(model: PartModel, centre: np.ndarray, normal: np.ndarray, radius: float) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """The part's nodes on the place's circle in turn round it, positive about the normal, from the first: their numbers, their angles
    from it and the two directions in the wall those angles are measured in."""
    nodes = np.asarray(model.site_nodes, dtype=np.int64)
    arms = model.mesh.nodes[nodes] - centre
    e1 = arms[0] / np.linalg.norm(arms[0])
    e2 = np.cross(normal, e1)
    angle = np.arctan2(arms @ e2, arms @ e1) % (2 * np.pi)
    order = np.argsort(np.where(angle > 2 * np.pi - EVEN_ROUND, 0.0, angle))
    nodes, angle = nodes[order], angle[order]
    even = np.arange(nodes.size) * 2 * np.pi / nodes.size
    if (nodes.size % 4 or np.abs((angle - even + np.pi) % (2 * np.pi) - np.pi).max() > EVEN_ROUND
            or np.abs(np.linalg.norm(arms, axis=1) - radius).max() > 1e-6 * radius):
        raise PartSolveRefused("The place on the wall could not be meshed: its circle's nodes do not lie evenly round it")
    return nodes, even, e1, e2


def _core(around: int, radius: float) -> tuple[np.ndarray, np.ndarray]:
    """The core's nodes in the plane (its circle's nodes last, in turn from angle 0) and its elements, counterclockwise: a square of
    `around / 4` elements a side whose corners point at a circle's node each quarter turn, and `CORE_ROWS` rows from it to the circle."""
    side = around // 4
    half = CORE_SQUARE * radius
    turn = np.tan(np.linspace(-np.pi / 4, np.pi / 4, side + 1))  # the square's nodes seen from the middle at the circle's own angles
    x, y = np.meshgrid(half * turn, half * turn, indexing="ij")
    grid = np.column_stack([x.ravel(), y.ravel()])
    quarter = np.pi / 4  # the square's corner (+, +) lies at 45 degrees: turned so that it points at angle 0
    spin = np.array([[np.cos(-quarter), -np.sin(-quarter)], [np.sin(-quarter), np.cos(-quarter)]])
    grid = grid @ spin.T
    at = lambda i, j: i * (side + 1) + j  # noqa: E731
    cells = [[at(i, j), at(i + 1, j), at(i + 1, j + 1), at(i, j + 1)] for i in range(side) for j in range(side)]
    # the square's outline in turn from its corner at angle 0, counterclockwise: along the top (+y) toward -x, down, right, up
    outline = ([at(i, side) for i in range(side, 0, -1)] + [at(0, j) for j in range(side, 0, -1)] + [at(i, 0) for i in range(side)]
               + [at(side, j) for j in range(side)])
    angle = np.arange(around) * 2 * np.pi / around
    circle = radius * np.column_stack([np.cos(angle), np.sin(angle)])
    points, last = [grid], np.array(outline)
    count = len(grid)
    for row in range(1, CORE_ROWS + 1):
        share = row / CORE_ROWS
        points.append((1 - share) * grid[outline] + share * circle)
        now = count + np.arange(around)
        count += around
        nxt = np.roll(np.arange(around), -1)
        cells += np.column_stack([last, now, now[nxt], last[nxt]]).tolist()
        last = now
    return np.vstack(points), np.array(cells, dtype=np.int64)


def lay(model: PartModel, setup: Setup, wall: str, centre_m: np.ndarray, normal: np.ndarray, rings: Sequence[Ring], patch_at_m: float = 0.0
        ) -> SiteMesh:
    """The part's mesh with the place's rings laid in the circle it left out (see the module). `rings` run from the middle out, each
    meeting the next, the last ending at the circle; `patch_at_m` is where the patch's surface is drawn from the wall's along the normal
    out of side A."""
    normal = np.asarray(normal, dtype=float) / np.linalg.norm(normal)
    centre_m = np.asarray(centre_m, dtype=float)
    radius = rings[-1].outer_m
    circle, angle, e1, e2 = _circle(model, centre_m, normal, radius)
    around = circle.size
    corners = int(model.mesh.elements[:, :4].max()) + 1
    nodes = [model.mesh.nodes[:corners]]
    count = corners
    first_region = len(setup.regions)
    zero = next(region for region in setup.regions if wall in region.walls).zero
    regions: list[Region] = list(setup.regions)
    elements = [model.mesh.elements[:, :4]]
    wall_of, region_of = [model.wall_of], [model.region_of]
    ring_of, patched = [np.full(len(model.wall_of), -1)], [np.zeros(len(model.wall_of), dtype=bool)]
    unit = np.column_stack([np.cos(angle), np.sin(angle)])
    to_space = lambda xy, lift: centre_m + xy[:, :1] * e1 + xy[:, 1:] * e2 + lift * normal  # noqa: E731
    of = lambda r: round(r / SAME_RADIUS_M)  # noqa: E731
    circles: dict[tuple[bool, int], np.ndarray] = {(False, of(radius)): circle}
    cores: dict[bool, np.ndarray] = {}
    turned = np.roll(np.arange(around), -1)

    def on_circle(is_patch: bool, r: float) -> np.ndarray:
        nonlocal count
        key = (is_patch, of(r))
        if key not in circles:
            nodes.append(to_space(r * unit, patch_at_m if is_patch else 0.0))
            circles[key] = np.arange(count, count + around)
            count += around
        return circles[key]

    def laid(k: int, ring: Ring, is_patch: bool, stack: Stack) -> None:
        nonlocal count
        regions.append(Region(f"{'patch' if is_patch else wall}, {ring.name or f'ring {k + 1}'}", (), stack.plies, zero,
                              stack.middle_m - (patch_at_m if is_patch else 0.0)))
        cells = []
        rows = ring.rows_m
        if ring.inner_m == 0.0:
            xy, core = _core(around, rows[1])
            inside = len(xy) - around
            nodes.append(to_space(xy[:inside], patch_at_m if is_patch else 0.0))
            number = np.concatenate([np.arange(count, count + inside), np.zeros(around, dtype=np.int64)])
            count += inside
            number[inside:] = on_circle(is_patch, rows[1])
            cores[is_patch] = number[:inside]
            cells.append(number[core])
            rows = rows[1:]
        for r0, r1 in zip(rows[:-1], rows[1:], strict=True):
            a, b = on_circle(is_patch, r0), on_circle(is_patch, r1)
            cells.append(np.column_stack([a, b, b[turned], a[turned]]))
        cells = np.vstack(cells)
        elements.append(cells)
        wall_of.append(np.full(len(cells), PATCH if is_patch else wall, dtype=object))
        region_of.append(np.full(len(cells), len(regions) - 1, dtype=np.int64))
        ring_of.append(np.full(len(cells), k))
        patched.append(np.full(len(cells), is_patch))

    for k, ring in enumerate(rings):
        if ring.base is not None:
            laid(k, ring, False, ring.base)
        if ring.patch is not None:
            laid(k, ring, True, ring.patch)

    nodes_m, quads = np.vstack(nodes), np.vstack(elements)
    wall_of, region_of = np.concatenate(wall_of), np.concatenate(region_of)
    ring_of, patched = np.concatenate(ring_of), np.concatenate(patched)
    used = np.zeros(len(nodes_m), dtype=bool)
    used[quads.ravel()] = True
    if not used[:corners].all() or not used.all():
        raise PartSolveRefused("The place on the wall could not be meshed: its rings do not meet the wall round it")
    X = nodes_m[quads]
    cross = np.cross(X[:, 2] - X[:, 0], X[:, 3] - X[:, 1])
    normals = cross / np.linalg.norm(cross, axis=1)[:, None]
    middle = X.mean(axis=1) - centre_m
    # a row's element is a flat piece of its ring: its middle lies on the chord, so its radius is taken back to the arc's
    from_centre = np.linalg.norm(middle - (middle @ normal)[:, None] * normal, axis=1) / np.where(ring_of >= 0, np.cos(np.pi / around), 1.0)

    glued: list[Glued] = []
    glue_of: dict[int, slice] = {}
    under = {}  # each patch node's number: the base node under it
    for (is_patch, r), numbers in circles.items():
        if is_patch and (False, r) in circles:
            under.update(zip(numbers.tolist(), circles[(False, r)].tolist(), strict=True))
    if True in cores and False in cores:
        under.update(zip(cores[True].tolist(), cores[False].tolist(), strict=True))
    for k, ring in enumerate(rings):
        if ring.glue is None or ring.base is None or ring.patch is None:
            continue
        side = 1.0 if patch_at_m >= 0 else -1.0  # the way from the wall to the patch
        own = np.flatnonzero((ring_of == k) & patched)
        share = np.zeros(len(nodes_m))
        np.add.at(share, quads[own], (np.linalg.norm(cross[own], axis=1) / 8)[:, None])
        start = len(glued)
        for node in np.unique(quads[own]).tolist():
            foot = under[node]
            glued.append(Glued(node, (foot, foot, foot, foot), (1.0, 0.0, 0.0, 0.0), tuple(side * normal), side * ring.glue.middle_m,
                               side * (patch_at_m - ring.glue.middle_m), float(share[node]), ring.glue.shear, ring.glue.peel))
        glue_of[k] = slice(start, len(glued))

    mesh = quadratic(ShellMesh(nodes=nodes_m, elements=quads, element_sets={}))
    halfway = {}
    for element in mesh.elements[: len(model.mesh.elements)]:
        for k in range(4):
            a, b = int(element[k]), int(element[(k + 1) % 4])
            halfway[(min(a, b), max(a, b))] = int(element[4 + k])
    lines = {pair: np.array([(a, halfway[(min(a, b), max(a, b))], b) for a, _, b in old.tolist()], dtype=np.int64)
             for pair, old in model.edge_lines.items()}
    whole = replace(model, mesh=mesh, wall_of=wall_of, region_of=region_of, group_of=np.zeros(len(quads), dtype=np.int64), groups=[],
                    normals=normals, edge_lines=lines, centre=mesh.nodes.mean(axis=0), glued=(*model.glued, *glued), site_nodes=None)
    if model.glued or first_region != len(setup.regions):
        shift = len(model.glued)
        glue_of = {k: slice(s.start + shift, s.stop + shift) for k, s in glue_of.items()}
    return SiteMesh(whole, replace(setup, regions=tuple(regions)), ring_of, patched, from_centre, glue_of, around)

