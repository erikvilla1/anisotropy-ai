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
supports as stated: a part free in its plane has modes of no stiffness there."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

ANALYSES = ("static", "progressive", "buckling")  # the analyses whose part may be held at the fewest points
NO_WORK = 1e-6  # a load does no work in a free motion when its work is within this share of the loads' own size
FREE = 1e-8  # a motion is free when the held rows stop it by less than this share of the largest
FLAT = 1e-9  # elements lie in one plane when their unit normals differ by less than this; a turn axis this short is no turn
AXIS_NAMES = ("x", "y", "z")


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


def held_rows(nodes: np.ndarray, holds: dict, centre: np.ndarray, size: float,
              flat: dict[int, np.ndarray] | None = None) -> np.ndarray:
    """The rows, (k, 6), each held freedom of `holds` (node -> `part_solve.Hold`) stops the part's motion q by. A turn held at a node
    of `flat` (`flat_normals`) stops only its part across the plane's normal (ADR-0169 amendment 19): a thin wall has no turn of its
    own about its normal, the drilling turn (`facet_shell.DRILLING`), only a penalty that ties it to the wall's own in-plane turning,
    so holding it along an edge does not hold the wall from turning in its plane; counted as held, a panel free to slide in its plane
    whose edges hold that turn is left turning in its plane against that penalty alone, which buckles at a factor of the penalty's."""
    rows = []
    flat = flat or {}
    for node, hold in holds.items():
        axes = np.eye(3) if hold.axes is None else np.asarray(hold.axes, dtype=float)
        arm = (nodes[node] - centre) / size
        normal = flat.get(node)
        for freedom in hold.freedoms:
            if freedom <= 3:
                a = axes[freedom - 1]
                rows.append(np.concatenate([a, np.cross(arm, a)]))
            else:
                a = axes[freedom - 4]
                if normal is not None:
                    a = a - float(a @ normal) * normal
                    if np.linalg.norm(a) <= FLAT:
                        continue
                rows.append(np.concatenate([np.zeros(3), a / size]))
    return np.array(rows) if rows else np.zeros((0, 6))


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


def rigid_holds(model, setup, holds: dict) -> list[Added]:
    """The holds that stop the part's free motions where no load does work in them (see the module), or [] where the supports stop
    every motion, the analysis is not one of `ANALYSES`, or a load does work in a free motion."""
    if setup.analysis not in ANALYSES or not setup.loads:
        return []
    corner_nodes = np.unique(model.mesh.elements[:, :4])
    nodes = model.mesh.nodes
    centre, size = scale(nodes[corner_nodes])
    free = free_motions(held_rows(nodes, holds, centre, size, flat_normals(model, [n for n, h in holds.items() if max(h.freedoms) > 3])))
    if free.shape[1] == 0:
        return []
    resultant, size_of_loads = load_resultant(model, setup, centre, size)
    if size_of_loads == 0.0 or np.abs(resultant @ free).max() > NO_WORK * size_of_loads:
        return []
    candidates = np.array([n for n in corner_nodes.tolist() if n not in holds or holds[n].axes is None], dtype=np.int64)
    if candidates.size == 0:
        return []
    arms = (nodes[candidates] - centre) / size
    held = np.isin(candidates, list(holds))
    added: list[Added] = []
    while free.shape[1]:
        scores = np.array([np.linalg.norm(np.hstack([np.broadcast_to(a, arms.shape), np.cross(arms, a)]) @ free, axis=1)
                           for a in np.eye(3)])  # (3, candidates): how much of what is still free each hold stops
        top = float(scores.max())
        if top <= FREE:
            return []
        near = scores >= top * (1 - 1e-9)
        if (near & held[None, :]).any():
            near &= held[None, :]
        axis, pick = (int(v) for v in np.argwhere(near)[0])
        a = np.eye(3)[axis]
        row = np.concatenate([a, np.cross(arms[pick], a)])
        node = int(candidates[pick])
        added.append(Added(node=node, axis=axis, at_mm=tuple(float(v) for v in np.round(nodes[node] * 1e3, 6))))
        _, _, vt = np.linalg.svd((row @ free)[None, :])
        free = free @ vt[1:].T
    return added


def held_whole(model, setup, holds: dict) -> dict:
    """`holds` with `rigid_holds`'s added to them, each a node held along one of the part's axes (a `part_solve.Hold` without axes)."""
    from .part_solve import Hold

    added = rigid_holds(model, setup, holds)
    if not added:
        return holds
    out = dict(holds)
    for hold in added:
        before = out.get(hold.node)
        freedoms = set(before.freedoms) if before is not None else set()
        out[hold.node] = Hold(tuple(sorted(freedoms | {hold.axis + 1})))
    return out


def held_check(model, setup, holds: dict) -> dict | None:
    """The answer's check that says where the part was held as a whole, or None where it was not."""
    added = rigid_holds(model, setup, holds)
    if not added:
        return None
    where = "; ".join(f"along {AXIS_NAMES[a.axis]} at ({', '.join(f'{v:.4g}' for v in a.at_mm)}) mm" for a in added)
    says = (f"The supports leave the part free to move as a whole in {_count(len(added))} no load pushes it, so it is held at "
            f"{'that point' if len(added) == 1 else 'those points'} to stop {'it' if len(added) == 1 else 'them'}, where the "
            f"{'hold carries' if len(added) == 1 else 'holds carry'} no force and no stress changes: {where}")
    return {"name": "held as a whole", "passed": True, "says": says,
            "holds": [{"node": a.node + 1, "along": AXIS_NAMES[a.axis], "at_mm": list(a.at_mm)} for a in added]}


def _count(k: int) -> str:
    return {1: "one way", 2: "two ways", 3: "three ways"}.get(k, f"{k} ways")
