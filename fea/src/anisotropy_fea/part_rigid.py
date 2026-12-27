"""A part its supports leave free to move as a whole in a way no load pushes it, held there at the fewest points (ADR-0169
amendment 10).

A panel simply supported on its two long edges and free on the short ones is held out of its plane and along those edges, so nothing
stops it sliding across them in its plane: its stiffness is singular, and a solve of it would be refused as moving without bound. Yet
under a pressure, or any load that does no work in that slide, the slide is no part of the answer: the panel is in equilibrium in that
direction with no support, and holding it there at one point changes no stress and carries no force. That is how an analyst holds a
part resting on beams, or hinged on one edge and latched on the other: the least restraint that stops each motion of the whole part,
placed where it carries nothing, and said.

The motions of the whole part are its six rigid ones: a translation t and a turn w about the part's centre c, written as
q = (t, w L) with L the part's size so that both halves are lengths. A node at x held along a unit direction a stops the part's motion
by a . (t + w x (x - c)), the row [a, ((x - c) / L) x a] times q; held in its turning about a, by a . w, the row [0, a / L] times q.
The rows of every held freedom (`part_solve.held_nodes`) leave free the motions in their null space. Each load's work in a free
motion is its resultant force's along t and its resultant moment about c's along w (`load_resultant`). Where the loads do no work in
every free motion, within `NO_WORK` of the loads' own size, each free motion is held at a corner node along one of the part's axes,
chosen in turn as the hold that stops most of what is still free (a turn is stopped furthest from the centre), a node already held by
a support first among equals; the holds are then a statically determinate set, so the loads put no force on them. Where a load does
work in a free motion, nothing is added: the part does move without bound under that load, and the solve says so as before.

A static solve, plies followed to failure and buckling (ADR-0169 amendment 18). A panel simply supported free in its plane on every
edge, or held only out of its plane, is free to slide and turn in its plane, and its buckling factors are found with those motions
held at the fewest points, as an analyst holds them: the loads that buckle it balance one another and put no force on the holds, and
since a flat panel's buckle moves it out of its plane, where it is held in its plane does not change the factor. A motion of the whole
part out of the plane of its loads (a panel held on one edge alone) is held at a point too, and its factor then depends on where, which
the answer's check names; a part held nowhere is not buckled (`part_setup.FREE_ANALYSES`). A part's natural modes are found with its
supports as stated: a part free in its plane has modes of no stiffness there.

A part pulled by a support that moves, with no load on it (ADR-0169 amendment 20). A moved support pushes the part only in the
freedoms it holds, and a free motion is one no held freedom stops: so every free motion is held, with no test of work. A coupon whose
grips hold each end along the pull alone, free to narrow at both, is held across the pull at one corner and out of its plane at
three. Where the part can follow its moves as a whole (`carried_whole`: moved at one end and held nowhere else, or moved alike at
both ends) the moves strain nothing, and the solve refuses it in words.

A free turn the moves act on (ADR-0169 amendment 21). A turn of the whole part by a small angle moves a point, beyond the turn's own
first share that no held freedom stops, by half the angle's square times w x (w x r): the part's ends come nearer along the line
between them. Held points cannot follow that, so the part strains by it, on top of the strain of the moves. Where the turn's change
at the held freedoms is the moves' own straining part reversed (a pull: turning would stretch the part more) the turn costs energy
and the part stays, so holding the turn changes nothing. Where it is the moves' straining part itself (a push: turning relieves the
squeeze) the part swings away at no load, a strut on two hinges, and it is refused in words. Where the change is neither a multiple
of the moves' straining part nor nothing, which way the energy goes hangs on the part's stiffness, which is not known before the
solve, and it is refused too. A buckling factor is found only where no free turn changes anything at the held freedoms: a turn the
moves act on either way is part of the buckle, and holding it at a point would make the factor that point's (`turned_by_moves`).

Where the held freedoms and the moves cannot tell, the solved supports' forces do (ADR-0169 amendment 22). The energy a turn w of the
whole part releases is the work the forces on the part do in the turn's second-order motion, the angle's square times
sum f . (1/2) w x (w x r) over the supports' forces f at r: no stiffness is guessed. A solve on our shell holds such a part, solves
it, and reads that work from its reactions (`turned_by_forces`): where a free turn releases energy the part is refused as swinging
away, and where none does its answer stands; a pull followed to failure is read again at every step up to its largest force. A solve
that does not read its reactions so refuses the part as before. With a load on the part beside the move, the load's forces are
counted with the supports', each kept in its direction as the part turns; a pressure, which follows the wall, and an edge moment
are not, and such a part is refused."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

ANALYSES = ("static", "progressive", "buckling")  # the analyses whose part may be held at the fewest points
NO_WORK = 1e-6  # a load does no work in a free motion when its work is within this share of the loads' own size
FREE = 1e-8  # a motion is free when the held rows stop it by less than this share of the largest
CARRIED = 1e-9  # a part goes with its supports' moves as a whole when one motion meets them within this share of the moves' size
FLAT = 1e-9  # elements lie in one plane when their unit normals differ by less than this; a turn axis this short is no turn
TURN = 1e-8  # a turn changes nothing at the held freedoms, or only as the moves do, within this share of the change's own size
AXIS_NAMES = ("x", "y", "z")
CARRIED_SAYS = ("The supports let the part follow the moves set on it as a whole, so the moves strain nothing and there is no force to "
                "answer: hold the part against the move, at its other end or along another edge")

SWINGS_SAYS = ("The supports leave the part free to turn as a whole, and the moves set on it push it into that turn: it swings away "
               "from the push and carries no load. Hold the part across the push, at an end or along another edge")
LATER_SAYS = ("As its plies fail, the forces of the supports come to push the part into a turn of the whole part that the supports leave "
              "free, before its largest force: hold the part against that turn, across the move at an end or along another edge")
UNSURE_SAYS = ("The supports leave the part free to turn as a whole in a way that changes how the moves set on it strain it, and "
               "whether it stays where it is cannot be told before it is solved: hold the part against that turn, across the move at "
               "an end or along another edge")
BUCKLE_SAYS = ("The supports leave the part free to turn as a whole in a way the moves set on it act on, so its buckling factor would "
               "be that of wherever the turn was stopped: hold the part against that turn, across the move at an end or along another "
               "edge")


@dataclass(frozen=True)
class Added:
    """A node held along one of the part's axes (0 to 2) to stop a motion of the whole part, and where it is, mm."""
    node: int
    axis: int
    at_mm: tuple[float, float, float]


def scale(nodes: np.ndarray) -> tuple[np.ndarray, float]:
    """The part's centre and size: the middle of its nodes' box and the box's diagonal, m."""
    low, high = nodes.min(axis=0), nodes.max(axis=0)
    return (low + high) / 2, float(np.linalg.norm(high - low)) or 1.0


def flat_normals(model, nodes: list[int]) -> dict[int, np.ndarray]:
    """Each of `nodes` at which every element lies in one plane, a flat wall's inside or its outline away from any other wall, with
    that plane's unit normal (ADR-0169 amendment 19). A node where walls meet at an angle, or on a curved wall, is not among them: there
    a turn about one element's normal is another's bending."""
    if not nodes:
        return {}
    elements = model.mesh.elements
    rows = np.repeat(np.arange(elements.shape[0]), elements.shape[1])
    at = elements.ravel()
    keep = np.isin(at, nodes)
    normals = np.asarray(model.normals, dtype=float)
    normals = normals / np.linalg.norm(normals, axis=1)[:, None]
    seen: dict[int, list[int]] = {}
    for node, element in zip(at[keep].tolist(), rows[keep].tolist()):
        seen.setdefault(node, []).append(element)
    out = {}
    for node, around in seen.items():
        n = normals[around]
        if np.all(np.abs(n @ n[0]) >= 1 - FLAT):
            out[node] = n[0]
    return out


def _held(nodes: np.ndarray, holds: dict, centre: np.ndarray, size: float, flat: dict[int, np.ndarray] | None = None):
    """Each held freedom of `holds` that stops a motion of the whole part: its node, its freedom (1 to 6) and its row (`held_rows`)."""
    flat = flat or {}
    for node, hold in holds.items():
        axes = np.eye(3) if hold.axes is None else np.asarray(hold.axes, dtype=float)
        arm = (nodes[node] - centre) / size
        normal = flat.get(node)
        for freedom in hold.freedoms:
            if freedom <= 3:
                a = axes[freedom - 1]
                yield node, freedom, np.concatenate([a, np.cross(arm, a)])
            else:
                a = axes[freedom - 4]
                if normal is not None:
                    a = a - float(a @ normal) * normal
                    if np.linalg.norm(a) <= FLAT:
                        continue
                yield node, freedom, np.concatenate([np.zeros(3), a / size])


def held_rows(nodes: np.ndarray, holds: dict, centre: np.ndarray, size: float,
              flat: dict[int, np.ndarray] | None = None) -> np.ndarray:
    """The rows, (k, 6), each held freedom of `holds` (node -> `part_solve.Hold`) stops the part's motion q by. A turn held at a node
    of `flat` (`flat_normals`) stops only its part across the plane's normal (ADR-0169 amendment 19): a thin wall has no turn of its
    own about its normal, the drilling turn (`facet_shell.DRILLING`), only a penalty that ties it to the wall's own in-plane turning,
    so holding it along an edge does not hold the wall from turning in its plane; counted as held, a panel free to slide in its plane
    whose edges hold that turn is left turning in its plane against that penalty alone, which buckles at a factor of the penalty's."""
    rows = [row for _, _, row in _held(nodes, holds, centre, size, flat)]
    return np.array(rows) if rows else np.zeros((0, 6))


def carried_whole(nodes: np.ndarray, holds: dict, moves: dict[int, np.ndarray], centre: np.ndarray, size: float,
                  flat: dict[int, np.ndarray] | None = None) -> bool:
    """Whether the part can follow its supports' moves as a whole (ADR-0169 amendment 20): `moves` gives each moved node's set
    translations along the part's axes, m (a held translation it does not name, and every held turn, is set to zero). A motion q of
    the whole part meets every held freedom's row r at r . q; where one q meets them all at the values set, within `CARRIED` of the
    moves' own size, the part goes with its supports unstrained, and a pull of it has no force to answer."""
    held = list(_held(nodes, holds, centre, size, flat))
    if not held:
        return True
    rows = np.array([row for _, _, row in held])
    values = np.array([float(moves[node][freedom - 1]) if node in moves and freedom <= 3 else 0.0 for node, freedom, _ in held])
    if not np.any(values):
        return False
    motion = np.linalg.lstsq(rows, values, rcond=FREE)[0]  # by the motions the rows stop: one they stop by less is free (`free_motions`)
    return float(np.linalg.norm(rows @ motion - values)) <= CARRIED * float(np.linalg.norm(values))


def turning(free: np.ndarray) -> np.ndarray | None:
    """The turning halves (3, k) of the `free` motions (`free_motions`, each of size one), or None where none of them turns: a part
    free only to slide has turning halves of rounding's size, far under `FREE`, the share within which a motion is free at all, and
    a slide changes nothing at the held freedoms and releases no energy."""
    turns = free[3:]
    return turns if turns.size and float(np.abs(turns).max()) > FREE else None


def turned_by_moves(nodes: np.ndarray, holds: dict, moves: dict[int, np.ndarray], free: np.ndarray, centre: np.ndarray, size: float,
                    flat: dict[int, np.ndarray] | None = None, buckling: bool = False) -> str | None:
    """Why a part with no load, strained by its supports' moves, may not have its `free` motions (`free_motions`) held, in words, or
    None where it may (ADR-0169 amendment 21; see the module). A turn w of the whole part by a small angle changes the held freedom
    along a at r, beyond its first share, by the angle's square times (1/2) a . (w x (w x r)), a quadratic form in the free motions;
    b[j, k] is its change for the pair of free motions j and k. Only what no motion of the whole part can give back strains the
    part: the changes and the set moves are each taken with their best fit by a motion removed. Strained by moves m and a change g,
    the part's energy is that of m - angle^2 g, which falls with the turn where m and g strain it alike."""
    held = list(_held(nodes, holds, centre, size, flat))
    turns = turning(free)
    if not held or turns is None:
        return None
    rows = np.array([row for _, _, row in held])

    def straining(values: np.ndarray) -> np.ndarray:
        return values - rows @ np.linalg.lstsq(rows, values, rcond=FREE)[0]

    values = np.array([float(moves[node][freedom - 1]) if node in moves and freedom <= 3 else 0.0 for node, freedom, _ in held])
    pull = straining(values)
    if float(np.linalg.norm(pull)) <= CARRIED * float(np.linalg.norm(values)):
        return None  # the moves strain nothing: no move pushes the part into a turn
    along = rows[:, :3]  # a held translation's direction; a held turn's is nothing here, and a turn about one axis changes no turn
    arms = np.array([(nodes[node] - centre) / size for node, _, _ in held])
    reach, lean = arms @ turns, along @ turns
    change = (0.25 * (reach[:, :, None] * lean[:, None, :] + reach[:, None, :] * lean[:, :, None])
              - 0.5 * np.einsum("ij,ij->i", along, arms)[:, None, None] * (turns.T @ turns)[None, :, :])
    count = turns.shape[1]
    change = change.reshape(len(held), count * count)
    scale = float(np.linalg.norm(change, axis=0).max())
    if scale == 0.0:
        return None
    change = straining(change)
    if float(np.linalg.norm(change, axis=0).max()) <= TURN * scale:
        return None  # every free turn leaves the held freedoms where a motion of the whole part can put them
    if buckling:
        return BUCKLE_SAYS
    pull = pull / float(np.linalg.norm(pull))
    shares = pull @ change
    if float(np.linalg.norm(change - np.outer(pull, shares), axis=0).max()) > TURN * scale:
        return UNSURE_SAYS
    if float(np.linalg.eigvalsh(shares.reshape(count, count)).max()) > TURN * scale:
        return SWINGS_SAYS
    return None


def turned_by_forces(arms: np.ndarray, forces: np.ndarray, free: np.ndarray) -> bool:
    """Whether a `free` motion of the whole part releases energy under the `forces` (n, 3) on it, each at its arm (n, 3) from one
    point, m (ADR-0169 amendment 22): the supports' forces of a solve, which balance one another. A turn w by a small angle moves a
    point at r, beyond its first share, by the angle's square times (1/2) w x (w x r), and the forces' work in that is
    w . M w with M = (1/2) sum [sym(f r) - (f . r) I]: positive in some free turn beyond `NO_WORK` of the forces' own size, the turn
    releases energy and the part does not stay."""
    turns = turning(free)
    if turns is None:
        return False
    size = float((np.linalg.norm(forces, axis=1) * np.linalg.norm(arms, axis=1)).sum())
    if size == 0.0:
        return False
    couple = forces.T @ arms
    form = 0.5 * (0.5 * (couple + couple.T) - np.trace(couple) * np.eye(3))
    return float(np.linalg.eigvalsh(turns.T @ form @ turns).max()) > NO_WORK * size


def turns_key(setup) -> str:
    """What a part's free turns and their energy hang on in a setup: its plies, its supports and their moves, and its loads."""
    return repr((setup.regions, setup.supports, setup.loads))


def turns_to_check(model, setup) -> tuple[np.ndarray, np.ndarray] | None:
    """The free motions of a part whose supports' moves act on a free turn in a way the held freedoms cannot tell (`UNSURE_SAYS`),
    with the part's centre, for a solve that reads the forces on the part to decide (`turned_by_forces`); None for any other part.
    With a load on the part too, its forces are counted with the supports' as they stand (the solve's to pass)."""
    from .part_solve import held_nodes

    if setup.analysis not in ("static", "progressive") or not any(s.moves_m is not None for s in setup.supports):
        return None
    owned, holds = held_nodes(model, setup, whole=False)
    moves = set_moves(setup, owned)
    nodes = model.mesh.nodes
    centre, size = scale(nodes[np.unique(model.mesh.elements[:, :4])])
    flat = flat_normals(model, [n for n, h in holds.items() if max(h.freedoms) > 3])
    if not setup.loads and carried_whole(nodes, holds, moves, centre, size, flat):
        return None
    free = free_motions(held_rows(nodes, holds, centre, size, flat))
    if free.shape[1] == 0 or turned_by_moves(nodes, holds, moves, free, centre, size, flat) != UNSURE_SAYS:
        return None
    return free, centre


def free_motions(rows: np.ndarray) -> np.ndarray:
    """An orthonormal basis, its columns (6, k), of the motions the rows do not stop."""
    if rows.shape[0] == 0:
        return np.eye(6)
    # six or more rows: the six right vectors are all of them, and the rows' own square of left vectors, as many as the held
    # freedoms squared (thousands on a fine mesh's clamped edges), is never read, so it is not formed
    _, values, vt = np.linalg.svd(rows, full_matrices=rows.shape[0] < 6)
    rank = int((values > FREE * values[0]).sum())
    return vt[rank:].T


def load_resultant(model, setup, centre: np.ndarray, size: float) -> tuple[np.ndarray, float]:
    """The loads' resultant as the work they do per unit of q, (6,): the total force and the total moment about the centre over L; and
    the loads' own size, the sum of each one's force and moment over L, against which a work is small."""
    from .part_solve import acceleration_traction, pressed, pressure_shape
    from .part_shell import element_means

    nodes = model.mesh.nodes
    corners = nodes[model.mesh.elements[:, :4]]
    area = np.cross(corners[:, 2] - corners[:, 0], corners[:, 3] - corners[:, 1]) / 2
    area = area * np.sign(np.einsum("ij,ij->i", area, model.normals))[:, None]  # along the normal, out of side A
    middle = corners.mean(axis=1)
    total = np.zeros(6)
    size_of_loads = 0.0
    for load in setup.loads:
        force, moment = np.zeros(3), np.zeros(3)
        if load.kind == "point force":
            force = np.asarray(load.force_N, dtype=float)
            moment = np.cross(np.asarray(load.at_m, dtype=float) - centre, force)
        elif load.kind in ("edge force", "edge moment"):
            segments = np.vstack([model.edge_lines[pair] for pair in load.on])[:, [0, 2]]
            ends = nodes[segments]
            lengths = np.linalg.norm(ends[:, 1] - ends[:, 0], axis=1)
            share = lengths / lengths.sum()
            if load.kind == "edge force":
                force = np.asarray(load.force_N, dtype=float)
                moment = np.cross((share[:, None] * (ends.mean(axis=1) - centre)).sum(axis=0), force)
            else:
                moment = np.asarray(load.moment_Nm, dtype=float)
        elif load.kind == "acceleration":
            on = np.isin(model.wall_of, list(load.on))
            pieces = acceleration_traction(model, setup, load)[on] * np.linalg.norm(area[on], axis=1)[:, None]
            force = pieces.sum(axis=0)
            moment = np.cross(middle[on] - centre, pieces).sum(axis=0)
        else:  # a pressure, positive pushing on side A, toward side B: against the normal
            mask = pressed(model, load)
            on = np.flatnonzero(mask)
            shape = pressure_shape(model.mesh, load, mask)  # a sine or a line: each element carries its mean over it
            means = np.ones(on.size) if shape is None else element_means(corners[on], shape)
            if load.acts is not None:  # along its direction, per the area seen along it (ADR-0169 amendment 12)
                pieces = (load.pressure_Pa * means * np.abs(area[on] @ load.acts))[:, None] * load.acts[None, :]
            else:
                signed = (load.pressure_Pa if load.pushes_on == "side_a" else -load.pressure_Pa) * means
                pieces = -signed[:, None] * area[on]
            force = pieces.sum(axis=0)
            moment = np.cross(middle[on] - centre, pieces).sum(axis=0)
        total += np.concatenate([force, moment / size])
        size_of_loads += float(np.linalg.norm(force)) + float(np.linalg.norm(moment)) / size
    return total, size_of_loads


def set_moves(setup, owned: dict) -> dict[int, np.ndarray]:
    """Each moved node's set translations along the part's axes, m: the moves of the support that owns it (`part_solve.held_nodes`)."""
    return {int(node): support.moves_m for support in setup.supports if support.moves_m is not None for node in owned[support.id]}


class CarriedWhole(Exception):
    """With no load on it, the part goes with its supports' moves as a whole: the moves strain nothing (`carried_whole`)."""


class TurnedByMoves(Exception):
    """With no load on it, the part is free to turn as a whole in a way its supports' moves act on: its sentence (`turned_by_moves`)."""


def rigid_holds(model, setup, holds: dict, moves: dict[int, np.ndarray] | None = None) -> list[Added]:
    """The holds that stop the part's free motions where no load does work in them (see the module), or [] where the supports stop
    every motion, the analysis is not one of `ANALYSES`, or a load does work in a free motion. With no load and a support that
    moves (`moves`: each moved node's set translations, m), every free motion is held, since a move pushes the part only in what
    its support holds; `CarriedWhole` where the part can follow the moves as a whole. `TurnedByMoves`
    where a free turn of the part is one the moves act on and it is not known to stay (`turned_by_moves`)."""
    moved = any(support.moves_m is not None for support in setup.supports)
    if setup.analysis not in ANALYSES or not (setup.loads or moved):
        return []
    corner_nodes = np.unique(model.mesh.elements[:, :4])
    nodes = model.mesh.nodes
    centre, size = scale(nodes[corner_nodes])
    flat = flat_normals(model, [n for n, h in holds.items() if max(h.freedoms) > 3])
    if not setup.loads and carried_whole(nodes, holds, moves or {}, centre, size, flat):
        raise CarriedWhole
    free = free_motions(held_rows(nodes, holds, centre, size, flat))
    if free.shape[1] == 0:
        return []
    if moved:  # with a load on the part too: a move that pushes it into a free turn does so beside any load
        why = turned_by_moves(nodes, holds, moves or {}, free, centre, size, flat, setup.analysis == "buckling")
        if why == UNSURE_SAYS and (getattr(model, "turns_stay", None) or (None,))[0] == turns_key(setup):
            why = None  # the solve of this very setup reads its supports' forces to decide (`turned_by_forces`)
        if why is not None:
            raise TurnedByMoves(why)
    if setup.loads:  # with no load, a support that moves pushes the part only in what it holds, which no free motion is
        resultant, size_of_loads = load_resultant(model, setup, centre, size)
        if size_of_loads == 0.0 or np.abs(resultant @ free).max() > NO_WORK * size_of_loads:
            return []
    candidates = np.array([n for n in corner_nodes.tolist() if n not in holds or holds[n].axes is None], dtype=np.int64)
    return [Added(node=node, axis=axis, at_mm=tuple(float(v) for v in np.round(nodes[node] * 1e3, 6)))
            for node, axis in fewest_points(nodes, candidates, holds, free, centre, size) or []]


def fewest_points(nodes: np.ndarray, candidates: np.ndarray, holds: dict, free: np.ndarray, centre: np.ndarray, size: float
                  ) -> list[tuple[int, int]] | None:
    """The fewest holds along the part's axes, each a node of `candidates` and an axis, that stop its free motions (`free_motions`): each
    the one that stops the most of what is still free, a node already held before another. None where no hold there stops them."""
    if candidates.size == 0:
        return None
    arms = (nodes[candidates] - centre) / size
    held = np.isin(candidates, list(holds))
    added: list[tuple[int, int]] = []
    while free.shape[1]:
        scores = np.array([np.linalg.norm(np.hstack([np.broadcast_to(a, arms.shape), np.cross(arms, a)]) @ free, axis=1)
                           for a in np.eye(3)])  # (3, candidates): how much of what is still free each hold stops
        top = float(scores.max())
        if top <= FREE:
            return None
        near = scores >= top * (1 - 1e-9)
        if (near & held[None, :]).any():
            near &= held[None, :]
        axis, pick = (int(v) for v in np.argwhere(near)[0])
        a = np.eye(3)[axis]
        row = np.concatenate([a, np.cross(arms[pick], a)])
        added.append((int(candidates[pick]), axis))
        _, _, vt = np.linalg.svd((row @ free)[None, :])
        free = free @ vt[1:].T
    return added


def held_whole(model, setup, holds: dict, moves: dict[int, np.ndarray] | None = None) -> dict:
    """`holds` with `rigid_holds`'s added to them, each a node held along one of the part's axes (a `part_solve.Hold` without axes).
    Refused where, with no load, the part can follow its supports' moves as a whole."""
    from .part_solve import Hold, PartSolveRefused

    try:
        added = rigid_holds(model, setup, holds, moves)
    except CarriedWhole:
        raise PartSolveRefused(CARRIED_SAYS) from None
    except TurnedByMoves as turned:
        raise PartSolveRefused(str(turned)) from None
    if not added:
        return holds
    out = dict(holds)
    for hold in added:
        before = out.get(hold.node)
        freedoms = set(before.freedoms) if before is not None else set()
        out[hold.node] = Hold(tuple(sorted(freedoms | {hold.axis + 1})))
    return out


def held_check(model, setup, holds: dict, moves: dict[int, np.ndarray] | None = None) -> dict | None:
    """The answer's check that says where the part was held as a whole, or None where it was not."""
    try:
        added = rigid_holds(model, setup, holds, moves)
    except (CarriedWhole, TurnedByMoves):
        return None
    if not added:
        return None
    where = "; ".join(f"along {AXIS_NAMES[a.axis]} at ({', '.join(f'{v:.4g}' for v in a.at_mm)}) mm" for a in added)
    pushes = "no load pushes it" if setup.loads else "its supports' moves do not push it"
    says = (f"The supports leave the part free to move as a whole in {_count(len(added))} {pushes}, so it is held at "
            f"{'that point' if len(added) == 1 else 'those points'} to stop {'it' if len(added) == 1 else 'them'}, where the "
            f"{'hold carries' if len(added) == 1 else 'holds carry'} no force and no stress changes: {where}")
    return {"name": "held as a whole", "passed": True, "says": says,
            "holds": [{"node": a.node + 1, "along": AXIS_NAMES[a.axis], "at_mm": list(a.at_mm)} for a in added]}


def _count(k: int) -> str:
    return {1: "one way", 2: "two ways", 3: "three ways"}.get(k, f"{k} ways")
