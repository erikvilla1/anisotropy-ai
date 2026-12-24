"""The bending stiffness EI a solved strip's own deflection implies (ADR-0198 amendment 6).

An engineer checks a strip, a coupon or a narrow panel by beam theory: from the deflection measured or solved, the EI a beam of the same
length, supports and loads needs to deflect as much (EI = F L^3 / (3 delta) at the tip of a cantilever). `implied_stiffness` answers it
for a part this can be said of: one flat rectangular wall with no hole, held along whole edges at one end or both (clamped, pinned,
simply supported, in chosen freedoms or as a symmetry plane), its two long sides free, loaded normal to itself by forces on its edges, a
uniform pressure, its own weight under an acceleration, a force at a point near its middle line, or a moment about its width on an end.
Any other part answers None: no one EI describes it.

The beam is solved for a stiffness of 1 by two-node cubic elements with a node at every force and at the place read, exact there for a
uniform beam (Cook, Malkus, Plesha and Witt, Concepts and Applications of Finite Element Analysis, 4th ed., Sections 2.3 and 2.5); its deflection there over
the part's own is EI. The deflection is the part's at the point the setup reads (the one that moves most, of several), or the largest
where it reads none. All of it is counted as bending: what transverse shear adds makes the EI read lower than the laminate's own.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from .part_setup import ACCELERATION, EDGE_FORCE, EDGE_MOMENT, POINT_FORCE, PRESSURE, held_freedoms

SAME = 1e-6  # lengths and directions of a rectangle's sides agree within this share
OFF_LINE = 0.1  # a force at a point stands within this share of the width from the middle line, or it twists the strip
ACROSS = 1e-6  # a load's part in the wall's plane, as a share of the load: past it the strip is not in bending alone
# The textbook deflections (Gere and Goodno, Mechanics of Materials, 8th ed., Appendix H), as EI times the deflection there: by how each
# end is held, the one load, where it acts and where the deflection is read (shares of the length from the held end)
FORMULAS = {
    ("clamped", "free", "force", 1.0, 1.0): "F L^3 / (3 delta)",
    ("clamped", "free", "moment", 1.0, 1.0): "M L^2 / (2 delta)",
    ("clamped", "free", "spread", None, 1.0): "F L^3 / (8 delta)",
    ("supported", "supported", "force", 0.5, 0.5): "F L^3 / (48 delta)",
    ("supported", "supported", "spread", None, 0.5): "5 F L^3 / (384 delta)",
    ("clamped", "clamped", "force", 0.5, 0.5): "F L^3 / (192 delta)",
    ("clamped", "clamped", "spread", None, 0.5): "F L^3 / (384 delta)",
}


def implied_stiffness(answer: dict[str, Any], part_map: dict[str, Any], setup: dict[str, Any]) -> dict[str, Any] | None:
    """The EI the solved part's deflection implies for a beam of its length, supports and loads, or None where the part is no strip in
    bending (see the module). In N mm^2 and N m^2, with the deflection it is worked from and where, the length and the width, the loads
    summed, and the textbook formula where the strip is one of its cases."""
    if setup.get("analysis", "static") not in ("static", "buckling") or answer.get("cases") or setup.get("connections"):
        return None
    walls = part_map.get("walls") or []
    strip = _strip(walls[0], setup.get("supports") or []) if len(walls) == 1 else None
    if strip is None:
        return None
    start, along, normal, length, width, ends = strip
    held = _held(setup.get("supports") or [], ends, along, normal)
    loads = None if held is None else _loads(setup.get("loads") or [], answer.get("loads") or [], strip)
    read = _read(answer, normal)
    if held is None or loads is None or read is None:
        return None
    station = float(np.dot(np.asarray(read["at_mm"], float) - start, along))
    if not -SAME * length <= station <= length * (1 + SAME):
        return None
    station = min(max(station, 0.0), length)
    unit = _unit_deflection(length, held, loads, station)
    if unit is None:
        return None
    stiffness = unit / read["deflection_mm"]  # N mm^2
    if not math.isfinite(stiffness) or stiffness <= 0:
        return None
    force = sum(value for kind, _, value in loads if kind != "moment")
    moment = sum(value for kind, _, value in loads if kind == "moment")
    return {"EI_N_mm2": _round(stiffness), "EI_N_m2": _round(stiffness * 1e-6), "deflection_mm": _round(abs(read["deflection_mm"])),
            "at_mm": [_round(v) for v in read["at_mm"]], "probe": read["probe"], "length_mm": _round(length), "width_mm": _round(width),
            "force_N": _round(abs(force)), "moment_N_mm": _round(abs(moment)), "formula": _formula(length, held, loads, station)}


def _round(value: float) -> float:
    return float(f"{value:.6g}")


def _strip(wall: dict[str, Any], supports: list[dict[str, Any]]):
    """The strip a flat rectangular wall is, held at its ends: its start (mm), the unit vector along it, its unit normal, its length and
    width, and which end (0 or 1) each of its end edges is; None where the wall is no such rectangle, or is held along a side."""
    if (wall.get("shape") or {}).get("is") != "flat" or wall.get("holes") or wall.get("normal") is None:
        return None
    outline = [loop for loop in wall.get("loops") or [] if loop.get("is") == "outline"]
    if len(wall.get("loops") or []) != 1 or len(outline) != 1:
        return None
    sides = outline[0]["pieces"]
    if len(sides) != 4 or any(side.get("is") != "line" or side.get("edge") is None for side in sides):
        return None
    ends = [(np.asarray(side["from_mm"], float), np.asarray(side["to_mm"], float)) for side in sides]
    runs = [b - a for a, b in ends]
    lengths = [float(np.linalg.norm(run)) for run in runs]
    if min(lengths) <= 0 or any(abs(lengths[k] - lengths[k + 2]) > SAME * lengths[k] for k in (0, 1)):
        return None
    if abs(float(np.dot(runs[0], runs[1]))) > SAME * lengths[0] * lengths[1]:
        return None
    held = {pair.get("edge") for support in supports for pair in support.get("on") or []}
    if not held or None in held or any("piece" in pair for support in supports for pair in support["on"]):
        return None
    across = [k for k in range(4) if sides[k]["edge"] in held]
    if not across or any(k % 2 != across[0] % 2 for k in across):  # held along sides that meet: a plate, not a strip
        return None
    first, last = across[0], (across[0] + 2) % 4
    middles = [(a + b) / 2 for a, b in ends]
    axis = middles[last] - middles[first]
    length = float(np.linalg.norm(axis))
    normal = np.asarray(wall["normal"], float)
    return (middles[first], axis / length, normal / np.linalg.norm(normal), length, lengths[first],
            {sides[first]["edge"]: 0, sides[last]["edge"]: 1})


def _held(supports: list[dict[str, Any]], ends: dict[str, int], along: np.ndarray, normal: np.ndarray) -> list[tuple[bool, bool]] | None:
    """Whether each end's deflection and slope are held; None where a support moves its edges, or holds freedoms of the part's axes the
    strip does not lie along."""
    out = [[False, False], [False, False]]
    turn = np.cross(along, normal)
    for support in supports:
        if any(support.get("moves_mm") or []):
            return None
        kind = support["holds"]
        if kind.startswith("simply supported"):
            holds = (True, False)
        elif kind in ("clamped", "pinned"):
            holds = (True, kind == "clamped")
        else:
            axes = [int(np.argmax(np.abs(v))) for v in (normal, turn)]
            if any(abs(abs(float(v[k])) - 1) > SAME for v, k in zip((normal, turn), axes, strict=True)):
                return None
            named = held_freedoms(support)
            holds = (axes[0] in named, axes[1] + 3 in named)
        for pair in support["on"]:
            end = out[ends[pair["edge"]]]
            end[0], end[1] = end[0] or holds[0], end[1] or holds[1]
    return [tuple(end) for end in out]


def _loads(stated: list[dict[str, Any]], solved: list[dict[str, Any]], strip) -> list[tuple[str, float | None, float]] | None:
    """The loads on the beam, each ("force", its place from the start in mm, N), ("moment", its place, N mm) or ("spread", None, N in
    all), along the normal and about the strip's turn; None where one is not a beam's."""
    start, along, normal, length, width, ends = strip
    turn = np.cross(along, normal)
    applied = {load["id"]: load for load in solved}
    out: list[tuple[str, float | None, float]] = []
    for load in stated:
        done = applied.get(load["id"])
        if done is None:
            return None
        kind = load["is"]
        force = np.asarray(done["force_N"], float)
        across = float(np.dot(force, normal))
        if kind != EDGE_MOMENT and np.linalg.norm(force - across * normal) > ACROSS * max(np.linalg.norm(force), 1e-300):
            return None
        if kind in (EDGE_FORCE, EDGE_MOMENT):
            on = load.get("on") or []
            if not on or any("edge" not in pair for pair in on):
                return None
            lengths = [width if pair["edge"] in ends else length for pair in on]
            if kind == EDGE_MOMENT:
                moment = np.asarray(load["moment_N_mm"], float)
                about = float(np.dot(moment, turn))
                if (any(pair["edge"] not in ends for pair in on)
                        or np.linalg.norm(moment - about * turn) > ACROSS * max(np.linalg.norm(moment), 1e-300)):
                    return None
            for pair, share in zip(on, lengths, strict=True):
                if kind == EDGE_MOMENT:
                    out.append(("moment", ends[pair["edge"]] * length, about * share / sum(lengths)))
                elif pair["edge"] in ends:
                    out.append(("force", ends[pair["edge"]] * length, across * share / sum(lengths)))
                else:
                    out.append(("spread", None, across * share / sum(lengths)))
        elif kind == POINT_FORCE:
            place = np.asarray(done.get("at_mm") or load["at_mm"], float) - start
            station = float(np.dot(place, along))
            if abs(float(np.dot(place, turn))) > OFF_LINE * width:
                return None
            out.append(("force", min(max(station, 0.0), length), across))
        elif kind == ACCELERATION or (kind == PRESSURE and load.get("distribution", "uniform") == "uniform"
                                      and not load.get("varies") and all(isinstance(on, str) for on in load.get("on") or [])):
            out.append(("spread", None, across))
        else:
            return None
    return out if any(value for _, _, value in out) else None


def _read(answer: dict[str, Any], normal: np.ndarray) -> dict[str, Any] | None:
    """The deflection worked from: along the normal, at the point the setup reads that moves most, else at the part's largest."""
    places = [{"probe": probe["id"], "at_mm": probe["at_mm"], "deflection_mm": float(np.dot(probe["displacement_mm"], normal))}
              for probe in answer.get("probes") or []]
    if not places:
        largest = answer.get("displacement") or {}
        if not largest.get("vector_mm"):
            return None
        places = [{"probe": None, "at_mm": largest["at_mm"], "deflection_mm": float(np.dot(largest["vector_mm"], normal))}]
    best = max(places, key=lambda place: abs(place["deflection_mm"]))
    return best if best["deflection_mm"] else None


def _unit_deflection(length: float, held: list[tuple[bool, bool]], loads, station: float) -> float | None:
    """The deflection (mm) at `station` of a beam of EI = 1 N mm^2 under the loads; None where its supports do not hold it still."""
    places = sorted({0.0, length, station, *(at for _, at, _ in loads if at is not None)})
    nodes = [places[0]]
    for place in places[1:]:
        if place - nodes[-1] > 1e-9 * length:
            nodes.append(place)

    def near(at: float) -> int:  # the node a place was merged into
        return int(np.argmin([abs(node - at) for node in nodes]))

    size = 2 * len(nodes)
    stiffness, force = np.zeros((size, size)), np.zeros(size)
    scale = length  # slopes times the length, so the matrix's entries are of one size
    for k, (a, b) in enumerate(zip(nodes, nodes[1:], strict=False)):
        h = b - a
        g = h / scale
        element = np.array([[12, 6 * g, -12, 6 * g], [6 * g, 4 * g * g, -6 * g, 2 * g * g],
                            [-12, -6 * g, 12, -6 * g], [6 * g, 2 * g * g, -6 * g, 4 * g * g]]) / (h / length) ** 3
        rows = slice(2 * k, 2 * k + 4)
        stiffness[rows, rows] += element
        for kind, _, value in loads:
            if kind == "spread":
                force[rows] += value * h / length * np.array([0.5, g / 12, 0.5, -g / 12])
    for kind, at, value in loads:
        if kind == "force":
            force[2 * near(at)] += value
        elif kind == "moment":
            force[2 * near(at) + 1] += value / scale
    fixed = [2 * node + freedom for node, end in ((0, held[0]), (len(nodes) - 1, held[1])) for freedom in (0, 1) if end[freedom]]
    free = [k for k in range(size) if k not in fixed]
    kept = stiffness[np.ix_(free, free)]
    if np.linalg.matrix_rank(kept) < len(free):
        return None
    moved = np.zeros(size)
    moved[free] = np.linalg.solve(kept, force[free])
    return float(moved[2 * near(station)]) * length ** 3


def _formula(length: float, held: list[tuple[bool, bool]], loads, station: float) -> str | None:
    """The textbook's words for EI where the strip is one of its cases (`FORMULAS`), F the load in all, M the moment, L the length."""
    names = {(True, True): "clamped", (True, False): "supported", (False, False): "free"}
    kinds = {kind for kind, _, _ in loads}
    places = {round(at / length, 6) for _, at, _ in loads if at is not None}
    if len(kinds) != 1 or len(places) > 1 or any(end not in names for end in held):
        return None
    return FORMULAS.get((names[held[0]], names[held[1]], kinds.pop(), places.pop() if places else None, round(station / length, 6)))
