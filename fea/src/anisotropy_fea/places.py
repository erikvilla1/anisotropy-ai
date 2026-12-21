"""A stored result's value at a place named in words (ADR-0181): a point of the model, a height through the laminate, points along a
line or out from a hole, the edge of a hole, and the concentration factor at a hole.

It reads a coupon's or a plate's result as `fields.field_data` writes it and solves nothing again, so the page, the API, the planner and
the MCP server give the same digits from one rule. Every value says how it was read: the element or elements, the centroid and how far
it lies from the point asked for, the ply and face, the axes, and the method.

A point is placed as a part's probe is placed during its solve: the element whose mid-surface holds it, its natural coordinates found by
Newton's method, and the distance off said when no element holds it. A point on an edge or a node that several elements share takes the
mean of their element values, and lists each. A value at a hole's edge is extrapolated to the edge from the element centroids out along
the radius (a quadratic through the three nearest), because an element value is the value at its centroid, half an element in.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Callable

import numpy as np

INSIDE = 1e-7  # natural coordinates past 1 by this much are still inside: a point on a shared edge is held by both elements
NEWTON_STEPS = 30
EDGE_POINTS = 3  # centroids out along the radius that the value at a hole's edge is extrapolated from


class PlaceError(ValueError):
    """A place or a quantity this result cannot answer, with the reason in words a customer reads."""


# ------------------------------------------------------------------------------------------------ quantities

@dataclass(frozen=True)
class Quantity:
    """A quantity a place can be asked for: where the result holds it and what it is called."""
    name: str
    words: str
    unit: str  # a key of the result's `labels` (stress, length, force_per_length, moment, strain), or "" for none
    source: str  # "nodal" (interpolated at the point), "element" (the element's value), "ply" (per ply, and per face on a shell)
    path: tuple[str, ...]  # where it sits under `element` (or `nodal`)
    component: int | None  # the component of the last axis, None for a scalar
    axes: str = ""  # "model (x, y)", "fibre (1, 2)" or ""


def _q(name, words, unit, source, path, component, axes=""):
    return Quantity(name, words, unit, source, tuple(path), component, axes)


MODEL, FIBRE = "the model's axes (x, y)", "the ply's fibre axes (1 along the fibres, 2 across them)"
QUANTITIES: dict[str, Quantity] = {q.name: q for q in (
    _q("U1", "displacement along x", "length", "nodal", ("displacement",), 0, MODEL),
    _q("U2", "displacement along y", "length", "nodal", ("displacement",), 1, MODEL),
    _q("U3", "displacement out of the plane (z)", "length", "nodal", ("displacement",), 2, MODEL),
    _q("U", "displacement magnitude", "length", "nodal", ("magnitude",), None),
    _q("laminate_sigma_x", "laminate stress along x (the mean through the thickness)", "stress", "element", ("laminate_stress",), 0, MODEL),
    _q("laminate_sigma_y", "laminate stress along y (the mean through the thickness)", "stress", "element", ("laminate_stress",), 1, MODEL),
    _q("laminate_tau_xy", "laminate in-plane shear stress (the mean through the thickness)", "stress", "element", ("laminate_stress",), 2, MODEL),
    _q("N_x", "section force along x, per length", "force_per_length", "element", ("section_force",), 0, MODEL),
    _q("N_y", "section force along y, per length", "force_per_length", "element", ("section_force",), 1, MODEL),
    _q("N_xy", "in-plane shear force, per length", "force_per_length", "element", ("section_force",), 2, MODEL),
    _q("M_x", "bending moment about y that bends along x, per length", "moment", "element", ("moment",), 0, MODEL),
    _q("M_y", "bending moment that bends along y, per length", "moment", "element", ("moment",), 1, MODEL),
    _q("M_xy", "twisting moment, per length", "moment", "element", ("moment",), 2, MODEL),
    _q("Q_x", "transverse shear force on a face normal to x, per length", "force_per_length", "element", ("shear_force",), 0, MODEL),
    _q("Q_y", "transverse shear force on a face normal to y, per length", "force_per_length", "element", ("shear_force",), 1, MODEL),
    _q("sigma_x", "ply stress along x", "stress", "ply", ("ply", "stress_xy"), 0, MODEL),
    _q("sigma_y", "ply stress along y", "stress", "ply", ("ply", "stress_xy"), 1, MODEL),
    _q("tau_xy", "ply in-plane shear stress", "stress", "ply", ("ply", "stress_xy"), 2, MODEL),
    _q("S11", "ply stress along the fibres", "stress", "ply", ("ply", "stress_12"), 0, FIBRE),
    _q("S22", "ply stress across the fibres", "stress", "ply", ("ply", "stress_12"), 1, FIBRE),
    _q("S12", "ply in-plane shear stress", "stress", "ply", ("ply", "stress_12"), 2, FIBRE),
    _q("E11", "ply strain along the fibres", "strain", "ply", ("ply", "strain_12"), 0, FIBRE),
    _q("E22", "ply strain across the fibres", "strain", "ply", ("ply", "strain_12"), 1, FIBRE),
    _q("E12", "ply engineering shear strain", "strain", "ply", ("ply", "strain_12"), 2, FIBRE),
    _q("S13", "ply transverse shear stress, fibre direction and thickness", "stress", "ply", ("ply", "transverse_shear_12"), 0, FIBRE),
    _q("S23", "ply transverse shear stress, across the fibres and thickness", "stress", "ply", ("ply", "transverse_shear_12"), 1, FIBRE),
    _q("tau_xz", "ply transverse shear stress on a face normal to x", "stress", "ply", ("ply", "transverse_shear_xy"), 0, MODEL),
    _q("tau_yz", "ply transverse shear stress on a face normal to y", "stress", "ply", ("ply", "transverse_shear_xy"), 1, MODEL),
)}
HOOP = "tangential"  # the stress along a hole's edge, from the laminate stress (or a ply's stress in the model's axes) turned to the edge
# The laminate's stress named by the load's direction (ADR-0181 amendment 1): along the pull and across it, read as the model's own x or y
# by the axis the plate is pulled along, so a question in an engineer's words ("the stress along the load") needs no axis.
BY_LOAD = {"laminate_sigma_load": ("laminate_sigma_x", "laminate_sigma_y"), "laminate_sigma_across_load": ("laminate_sigma_y", "laminate_sigma_x")}


def by_load(fields: dict[str, Any], quantity: str) -> str:
    """The quantity's own name: one named by the load's direction is the model's x or y component along or across the pull."""
    return BY_LOAD[quantity][load_axis(fields)] if quantity in BY_LOAD else quantity


# ------------------------------------------------------------------------------------------------ the mesh and a point on it

@dataclass(frozen=True)
class Placed:
    """Where a point falls: the elements holding it (indices from 0; several on a shared edge or node), its natural coordinates in each,
    and, when no element holds it, the nearest element by its centroid and the distance from the point to that centroid."""
    point: tuple[float, float]
    elements: tuple[int, ...]
    natural: tuple[tuple[float, float], ...]
    off_mm: float = 0.0  # 0 when an element holds the point


def shape(xi: float, eta: float) -> np.ndarray:
    """The four-node element's shape functions at (xi, eta), corners counter-clockwise from (-1, -1)."""
    return 0.25 * np.array([(1 - xi) * (1 - eta), (1 + xi) * (1 - eta), (1 + xi) * (1 + eta), (1 - xi) * (1 + eta)])


def _natural(corners: np.ndarray, point: np.ndarray) -> tuple[float, float] | None:
    """The natural coordinates of `point` in the element of these corners, by Newton's method from its middle; None when it does not settle."""
    xi = np.zeros(2)
    for _ in range(NEWTON_STEPS):
        a, b = xi
        n = shape(a, b)
        dn = 0.25 * np.array([[-(1 - b), (1 - b), (1 + b), -(1 + b)], [-(1 - a), -(1 + a), (1 + a), (1 - a)]])
        miss = n @ corners - point
        jac = dn @ corners  # rows d/dxi, d/deta; columns x, y
        try:
            step = np.linalg.solve(jac.T, miss)
        except np.linalg.LinAlgError:
            return None
        xi = xi - step
        if not np.all(np.isfinite(xi)) or np.abs(xi).max() > 50:
            return None
        if np.abs(step).max() < 1e-12:
            break
    return float(xi[0]), float(xi[1])


class Grid:
    """A result's mesh, ready to place points on: nodes and corners in the result's length unit, element centroids, the sets, the plies."""

    def __init__(self, fields: dict[str, Any]):
        mesh = fields["mesh"]
        self.fields = fields
        self.nodes = np.asarray(mesh["nodes"], dtype=float)[:, :2]
        self.quads = np.asarray(mesh["quads"], dtype=int)
        self.centroids = np.asarray(fields["element"]["centroids"], dtype=float)[:, :2]
        corners = self.nodes[self.quads]
        self.low, self.high = corners.min(axis=1), corners.max(axis=1)
        self.span = float(np.linalg.norm(self.nodes.max(axis=0) - self.nodes.min(axis=0)))
        self.element_labels = list(mesh.get("element_labels") or [str(k + 1) for k in range(len(self.quads))])
        self.node_labels = list(mesh.get("node_labels") or [str(k + 1) for k in range(len(self.nodes))])
        self.node_sets = {k: list(v) for k, v in (mesh.get("node_sets") or {}).items()}
        self.element_sets = {k: list(v) for k, v in (mesh.get("element_sets") or {}).items()}
        self.plies = int(mesh.get("plies") or 0)
        self.angles = list(mesh.get("angles") or [])
        self.faces = list(mesh.get("faces") or []) or None
        thickness = mesh.get("ply_thickness")
        self.ply_thickness = [float(t) for t in thickness] if thickness else None
        self.length_unit = (fields.get("labels") or {}).get("length", "mm")

    def place(self, x: float, y: float) -> Placed:
        point = np.array([float(x), float(y)])
        pad = 1e-9 * max(self.span, 1.0)
        near = np.flatnonzero(np.all((self.low - pad <= point) & (point <= self.high + pad), axis=1))
        holding, natural = [], []
        for e in near:
            xi = _natural(self.nodes[self.quads[e]], point)
            if xi is not None and max(abs(xi[0]), abs(xi[1])) <= 1 + INSIDE:
                holding.append(int(e))
                natural.append(xi)
        if holding:
            return Placed((float(x), float(y)), tuple(holding), tuple(natural))
        nearest = int(np.argmin(np.hypot(*(self.centroids - point).T)))
        return Placed((float(x), float(y)), (nearest,), ((0.0, 0.0),), float(np.hypot(*(self.centroids[nearest] - point))))

    def centre(self) -> tuple[float, float]:
        """The middle of the model's extent in its plane."""
        low, high = self.nodes.min(axis=0), self.nodes.max(axis=0)
        return float((low[0] + high[0]) / 2), float((low[1] + high[1]) / 2)


# ------------------------------------------------------------------------------------------------ reading a quantity

def _lookup(fields: dict[str, Any], quantity: Quantity) -> np.ndarray:
    where = fields["nodal"] if quantity.source == "nodal" else fields["element"]
    for key in quantity.path:
        where = where.get(key) if isinstance(where, dict) else None
        if where is None:
            raise PlaceError(_missing(fields, quantity))
    values = np.asarray(where, dtype=float)
    if quantity.component is not None and values.shape[-1] <= quantity.component:
        raise PlaceError(_missing(fields, quantity))
    return values


def _missing(fields: dict[str, Any], quantity: Quantity) -> str:
    membrane = fields.get("kernel") == "membrane"
    if quantity.name in ("U3", "M_x", "M_y", "M_xy", "Q_x", "Q_y", "S13", "S23", "tau_xz", "tau_yz") and membrane:
        return f"this result is a membrane solve, loaded in its plane, so it holds no {quantity.words}"
    return f"this result does not hold the {quantity.words}; a result solved before it was offered is solved again to hold it"


@dataclass
class Through:
    """A height through the laminate, resolved to plies and faces: each entry (ply from 1, face or None, weight)."""
    words: str
    picks: list[tuple[int, str | None, float]] = field(default_factory=list)


def ply_edges(grid: Grid) -> list[float]:
    """The heights of the ply faces from the mid-plane, bottom first, in the result's length unit."""
    if not grid.ply_thickness:
        raise PlaceError("this result does not say its plies' thicknesses, so a height through the laminate cannot be placed; name the ply "
                         "and its face instead, or solve again")
    total = sum(grid.ply_thickness)
    edges = [-total / 2]
    for t in grid.ply_thickness:
        edges.append(edges[-1] + t)
    return edges


def through(grid: Grid, spec: dict[str, Any] | None) -> Through | None:
    """The plies and faces a height names: {"ply": n, "face": "top"|"bottom"}, or {"z": "top"|"bottom"|"mid"|height from the mid-plane,
    "side": "below"|"above"} (side picks the ply below or above a height on an interface; without it both are given), or {"fraction": f,
    "side": ...}, the height f times the laminate's whole thickness from the mid-plane, as an engineer writes z = h/4 (ADR-0181
    amendment 2). A ply named with a height ({"ply": n, "z": ...} or {"ply": n, "fraction": f}) is that ply at that height, which must lie
    in it: a height on its face is that face, a height inside it is between its faces."""
    if not spec:
        return None
    shell = grid.faces is not None
    ply = None
    if "ply" in spec:
        ply = int(spec["ply"])
        if not 1 <= ply <= grid.plies:
            raise PlaceError(f"the laminate has {grid.plies} plies, counted from 1 at the bottom; there is no ply {ply}")
    z, named = spec.get("z"), None
    if "fraction" in spec:
        fraction = float(spec["fraction"])
        if not -0.5 <= fraction <= 0.5:
            raise PlaceError(f"a height of {fraction:g} times the thickness is outside the laminate, which runs from -0.5 to 0.5 times its "
                             "thickness about its mid-plane")
        z = fraction * (ply_edges(grid)[-1] - ply_edges(grid)[0])  # ply_edges refuses in words when the result has no thicknesses
        named = f"{fraction:g} of the thickness h"
    if ply is not None and z is None:
        face = spec.get("face")
        if face not in (None, "top", "bottom"):
            raise PlaceError(f"a ply's face is its top or its bottom, not {face!r}")
        if face and not shell:
            return Through(f"ply {ply} (a membrane ply holds one value through its thickness, so top and bottom are the same)", [(ply, None, 1.0)])
        if not face and shell:
            return Through(f"ply {ply}, both faces", [(ply, "bottom", 1.0), (ply, "top", 1.0)])
        return Through(f"ply {ply}" + (f", {face} face" if face else ""), [(ply, face, 1.0)])
    if z is None:
        raise PlaceError("a height through the laminate is a ply and its face, z from the mid-plane, or a share of the thickness")
    edges = ply_edges(grid) if not (z in ("top", "bottom") and not grid.ply_thickness) else None
    if ply is None and z == "top":
        return Through(f"the top surface (ply {grid.plies}, top face)", [(grid.plies, "top" if shell else None, 1.0)])
    if ply is None and z == "bottom":
        return Through("the bottom surface (ply 1, bottom face)", [(1, "bottom" if shell else None, 1.0)])
    assert edges is not None
    height = {"mid": 0.0, "top": edges[-1], "bottom": edges[0]}[z] if isinstance(z, str) else float(z)
    at = f"z = {height:g} {grid.length_unit}" + (f" ({named})" if named else "")
    tol = 1e-9 * max(abs(edges[0]), 1e-12)
    if height < edges[0] - tol or height > edges[-1] + tol:
        raise PlaceError(f"a height of {height:g} {grid.length_unit} is outside the laminate, which runs from {edges[0]:g} to {edges[-1]:g} "
                         f"{grid.length_unit} about its mid-plane")
    if ply is not None:  # the ply named, at a height that must lie in it
        low, high = edges[ply - 1], edges[ply]
        if height < low - tol or height > high + tol:
            raise PlaceError(f"{at} is not in ply {ply}, which runs from z = {low:g} to {high:g} {grid.length_unit}")
        if not shell:
            return Through(f"{at}, in ply {ply}", [(ply, None, 1.0)])
        if abs(height - low) <= tol:
            return Through(f"{at}: ply {ply}, bottom face", [(ply, "bottom", 1.0)])
        if abs(height - high) <= tol:
            return Through(f"{at}: ply {ply}, top face", [(ply, "top", 1.0)])
        share = (height - low) / (high - low)
        return Through(f"{at}, inside ply {ply}, between its faces by their straight line", [(ply, "bottom", 1.0 - share), (ply, "top", share)])
    if abs(height - edges[-1]) <= tol:  # h/2 is the top surface, -h/2 the bottom
        return Through(f"{at}: the top surface (ply {grid.plies}, top face)", [(grid.plies, "top" if shell else None, 1.0)])
    if abs(height - edges[0]) <= tol:
        return Through(f"{at}: the bottom surface (ply 1, bottom face)", [(1, "bottom" if shell else None, 1.0)])
    side = spec.get("side")
    for k in range(1, len(edges) - 1):
        if abs(height - edges[k]) <= tol:  # on the interface between ply k and ply k + 1
            below = (k, "top" if shell else None, 1.0)
            above = (k + 1, "bottom" if shell else None, 1.0)
            words = f"{at}, the interface between ply {k} and ply {k + 1}"
            if side == "below":
                return Through(words + f": ply {k}, top face", [below])
            if side == "above":
                return Through(words + f": ply {k + 1}, bottom face", [above])
            return Through(words + ": both faces", [below, above])
    k = next(k for k in range(1, len(edges)) if height <= edges[k] + tol)
    if not shell:
        return Through(f"{at}, inside ply {k}", [(k, None, 1.0)])
    share = (height - edges[k - 1]) / (edges[k] - edges[k - 1])  # a shell ply's stress varies linearly between its faces
    return Through(f"{at}, inside ply {k}, between its faces by their straight line",
                   [(k, "bottom", 1.0 - share), (k, "top", share)])


def _ply_value(values: np.ndarray, element: int, pick: tuple[int, str | None, float], component: int | None, faces: list[str] | None) -> float:
    ply, face, _ = pick
    v = values[element, ply - 1]
    if faces is not None:
        v = v[faces.index(face or "bottom")]
    return float(v if component is None else v[component])


# ------------------------------------------------------------------------------------------------ answers

@dataclass
class Answer:
    quantity: str
    words: str
    value: float | None
    unit: str
    place: str
    elements: list[dict[str, Any]] = field(default_factory=list)
    off: float | None = None
    ply: str | None = None
    axes: str = ""
    method: str = ""
    values: list[float] | None = None  # each element's or face's own value, when the answer is their mean

    def to_dict(self) -> dict[str, Any]:
        out = {"quantity": self.quantity, "words": self.words, "value": self.value, "unit": self.unit, "place": self.place,
               "elements": self.elements, "method": self.method}
        for key in ("off", "ply", "axes", "values"):
            if getattr(self, key) not in (None, ""):
                out[key] = getattr(self, key)
        return out


def _unit(fields: dict[str, Any], quantity: Quantity) -> str:
    return (fields.get("labels") or {}).get(quantity.unit, "") if quantity.unit else ""


def _element_info(grid: Grid, element: int, point: tuple[float, float] | None) -> dict[str, Any]:
    c = grid.centroids[element]
    info = {"element": grid.element_labels[element], "centroid": [round(float(c[0]), 6), round(float(c[1]), 6)]}
    if point is not None:
        info["centroid_from_point"] = round(float(np.hypot(c[0] - point[0], c[1] - point[1])), 6)
    return info


def value_at_point(grid: Grid, quantity: Quantity, placed: Placed, place_words: str, height: Through | None = None) -> Answer:
    """`quantity` at a placed point: a nodal quantity interpolated with the element's shape functions, an element quantity the element's
    own (the mean of the elements that share the point, each listed), a ply quantity at the ply and face `height` names."""
    fields = grid.fields
    values = _lookup(fields, quantity)
    unit = _unit(fields, quantity)
    answer = Answer(quantity.name, quantity.words, None, unit, place_words, axes=quantity.axes)
    if placed.off_mm:
        answer.off = round(placed.off_mm, 6)
    if quantity.source == "nodal":
        e, (xi, eta) = placed.elements[0], placed.natural[0]
        corner_values = values[grid.quads[e]]
        if quantity.component is not None:
            corner_values = corner_values[:, quantity.component]
        answer.value = float(shape(xi, eta) @ corner_values) if not placed.off_mm else float(corner_values.mean())
        answer.elements = [_element_info(grid, e, placed.point)]
        answer.method = ("interpolated at the point from the element's corner nodes with its shape functions" if not placed.off_mm else
                         f"no element holds the point; the mean of the nearest element's corner nodes, its centroid {placed.off_mm:.4g} "
                         f"{grid.length_unit} from the point")
        return answer
    if quantity.source == "ply" and height is None:
        raise PlaceError(f"the {quantity.words} is a ply's: name the ply (and its face), or a height through the laminate")
    if quantity.source != "ply" and height is not None:
        raise PlaceError(f"the {quantity.words} is the whole laminate's, one value through the thickness: it takes no ply or height")
    picks = height.picks if height else [(0, None, 1.0)]
    interpolating = height is not None and len(picks) == 2 and picks[0][0] == picks[1][0]
    # the shear through the thickness is a parabola inside a ply: read on it, through the ply's faces and its middle, where the result
    # holds the middle (ADR-0181 amendment 6); an older result's faces alone give only their straight line, and the answer says so
    middles = _middles(fields, quantity) if interpolating else None
    per_element = []
    for e in placed.elements:
        if quantity.source == "ply":
            parts = [_ply_value(values, e, pick, quantity.component, grid.faces) for pick in picks]
            if interpolating and middles is not None:
                s = picks[1][2]
                mid = middles[e, picks[0][0] - 1]
                mid = float(mid if quantity.component is None else mid[quantity.component])
                per_element.append([parts[0] * (1 - s) * (1 - 2 * s) + mid * 4 * s * (1 - s) + parts[1] * s * (2 * s - 1)])
            elif interpolating:
                per_element.append([sum(pick[2] * v for pick, v in zip(picks, parts))])
            else:
                per_element.append(parts)
        else:
            v = values[e]
            per_element.append([float(v if quantity.component is None else v[quantity.component])])
    answer.elements = [_element_info(grid, e, placed.point) for e in placed.elements]
    if height:
        answer.ply = height.words if middles is None else height.words.replace(STRAIGHT, PARABOLA)
    columns = list(zip(*per_element))  # one column per face picked, one row per element
    means = [float(np.mean(col)) for col in columns]
    shared = len(placed.elements) > 1
    if len(means) == 1:
        answer.value = means[0]
        if shared:
            answer.values = [row[0] for row in per_element]
    else:  # a height on an interface: both faces given, in the order of `height.picks`
        answer.value = None
        answer.values = means
    where = (f"the mean of {len(placed.elements)} elements that share the point (each listed)" if shared else
             f"the element holding the point, read at its centroid {answer.elements[0]['centroid_from_point']:.4g} {grid.length_unit} away"
             if not placed.off_mm else f"no element holds the point; the nearest element's value, its centroid {placed.off_mm:.4g} "
                                       f"{grid.length_unit} from the point")
    answer.method = where + (" (an element value is its centroid's)" if not shared else "")
    if interpolating:
        answer.method += ("; inside the ply, between its faces' values by their straight line" if middles is None else
                          "; inside the ply, on the parabola through its faces' and its middle's values that the plies' equilibrium gives")
    return answer


STRAIGHT = "between its faces by their straight line"
PARABOLA = "on the parabola through its faces and its middle"


def _middles(fields: dict[str, Any], quantity: Quantity) -> np.ndarray | None:
    """Each ply's mid-height value of a shear through the thickness, element -> (plies, 2), where the result holds it; None for any
    other quantity, whose ply values are straight between the faces, and for a result written before the middles were kept."""
    if quantity.source != "ply" or len(quantity.path) != 2 or quantity.path[1] not in ("transverse_shear_xy", "transverse_shear_12"):
        return None
    held = (fields.get("element") or {}).get("ply", {}).get(quantity.path[1] + "_mid")
    return None if held is None else np.asarray(held, dtype=float)


# ------------------------------------------------------------------------------------------------ holes

@dataclass(frozen=True)
class Hole:
    centre: tuple[float, float]
    radius: float
    edge_nodes: tuple[int, ...]
    name: str


def find_hole(grid: Grid, spec: Any) -> Hole:
    """A hole named by its node set (e.g. "Hole"), by {"centre": [x, y], "diameter": d}, or left out when the model has one hole set."""
    if spec in (None, "", "the hole"):
        sets = [k for k in grid.node_sets if k.lower().startswith("hole")]
        if len(sets) != 1:
            raise PlaceError("name the hole: by its centre and diameter" + (f", or by one of {', '.join(sets)}" if sets else
                             "; this model's sets name no hole"))
        spec = sets[0]
    if isinstance(spec, str):
        if spec not in grid.node_sets:
            raise PlaceError(f"there is no node set {spec!r}; this model's sets are {', '.join(sorted(grid.node_sets)) or 'none'}")
        nodes = np.asarray(grid.node_sets[spec], dtype=int)
        xy = grid.nodes[nodes]
        # the circle through the edge's nodes, by least squares (x^2 + y^2 + D x + E y + F = 0)
        a = np.column_stack([xy[:, 0], xy[:, 1], np.ones(len(xy))])
        d, e, f = np.linalg.lstsq(a, -(xy ** 2).sum(axis=1), rcond=None)[0]
        centre = (-d / 2, -e / 2)
        radius = float(np.sqrt(centre[0] ** 2 + centre[1] ** 2 - f))
        cx, cy = float(centre[0]), float(centre[1])
        return Hole((cx, cy), radius, tuple(int(n) for n in nodes),
                    f"the {round(2 * radius, 6):g} {grid.length_unit} hole at ({round(cx, 6):g}, {round(cy, 6):g})")
    centre = tuple(float(v) for v in spec["centre"])
    radius = float(spec["diameter"]) / 2
    dist = np.hypot(grid.nodes[:, 0] - centre[0], grid.nodes[:, 1] - centre[1])
    nodes = np.flatnonzero(np.abs(dist - radius) <= 1e-6 * max(radius, 1e-12) + 1e-9)
    if len(nodes) < 8:
        raise PlaceError(f"no hole of {2 * radius:g} {grid.length_unit} at ({centre[0]:g}, {centre[1]:g}) is meshed in this model")
    return Hole(centre, radius, tuple(int(n) for n in nodes), f"the {2 * radius:g} {grid.length_unit} hole at ({centre[0]:g}, {centre[1]:g})")


def load_axis(fields: dict[str, Any]) -> int:
    """The axis a plate is pulled along (0 for x, 1 for y), from its applied load; refused when it is not one pull in its plane."""
    applied = (fields.get("summary") or {}).get("applied") or {}
    dof = applied.get("dof")
    if applied.get("control") not in ("force", "displacement") or dof not in (1, 2):
        raise PlaceError("angles from the load direction need a plate pulled along x or y in its plane; name the axis the angles count from")
    return int(dof) - 1


def _zero(fields: dict[str, Any], zero: str | None) -> tuple[int, str]:
    if zero in (None, "load"):
        axis = load_axis(fields)
        return axis, f"the load direction ({'xy'[axis]})"
    if zero in ("x", "y"):
        return "xy".index(zero), f"the {zero} axis"
    raise PlaceError(f"angles count from the load direction, x or y, not {zero!r}")


def direction(axis: int, degrees: float) -> np.ndarray:
    """A unit vector at `degrees` from the axis, turned towards the other in-plane axis (from y towards x, or from x towards y)."""
    a = math.radians(degrees)
    v = np.zeros(2)
    v[axis], v[1 - axis] = math.cos(a), math.sin(a)
    return v


def _column(grid: Grid, hole: Hole, start: int, steps: int = EDGE_POINTS) -> list[int]:
    """The elements out from the hole's edge along the radius through `start`'s centroid, nearest first."""
    cx, cy = hole.centre
    c = grid.centroids[start]
    out = np.array([c[0] - cx, c[1] - cy])
    out /= np.linalg.norm(out)
    found, r = [start], float(np.hypot(c[0] - cx, c[1] - cy))
    size = float(np.linalg.norm(grid.high[start] - grid.low[start]))
    for _ in range(400):
        if len(found) == steps:
            break
        r += 0.1 * size
        placed = grid.place(cx + r * out[0], cy + r * out[1])
        e = placed.elements[0]
        if placed.off_mm:
            break
        if e not in found:
            found.append(e)
            size = float(np.linalg.norm(grid.high[e] - grid.low[e]))
    return found


def _tangential(stress: np.ndarray, phi: float) -> float:
    """The stress along a circle's tangent at polar angle `phi` (from x), from (sigma_x, sigma_y, tau_xy)."""
    s, c = math.sin(phi), math.cos(phi)
    return float(stress[0] * s * s + stress[1] * c * c - 2 * stress[2] * s * c)


@dataclass
class EdgeColumn:
    angle: float  # degrees from the zero axis, towards the other axis, in (-180, 180]
    elements: list[int]
    radii: list[float]
    value: float


def edge_columns(grid: Grid, hole: Hole, read: Callable[[int, float], float], axis: int) -> list[EdgeColumn]:
    """For every element on the hole's edge, the value `read(element, polar angle)` extrapolated to the edge from the centroids out along
    the radius through its centroid (a quadratic through `EDGE_POINTS` of them), with the column's angle from the zero axis."""
    on_edge = set(hole.edge_nodes)
    first = [e for e, quad in enumerate(grid.quads) if len(on_edge.intersection(quad.tolist())) >= 2]
    if not first:
        raise PlaceError(f"no element lies on the edge of {hole.name}")
    cx, cy = hole.centre
    columns = []
    for e in first:
        col = _column(grid, hole, e)
        if len(col) < EDGE_POINTS:
            continue
        c = grid.centroids[col]
        dx, dy = c[:, 0] - cx, c[:, 1] - cy
        radii = np.hypot(dx, dy)
        vals = [read(k, math.atan2(dy[i], dx[i])) for i, k in enumerate(col)]
        value = float(np.polyfit(radii - hole.radius, vals, len(col) - 1)[-1])
        d0 = np.array([dx[0], dy[0]])
        angle = math.degrees(math.atan2(d0[1 - axis], d0[axis]))
        columns.append(EdgeColumn(angle, [int(k) for k in col], [float(v) for v in radii], value))
    columns.sort(key=lambda col: col.angle)
    return columns


def _at_angle(columns: list[EdgeColumn], degrees: float) -> tuple[float, list[EdgeColumn], float]:
    """The edge value at `degrees`, linear in angle between the two columns either side (around the circle), and the share of the second."""
    target = (degrees + 180.0) % 360.0 - 180.0
    angles = [col.angle for col in columns]
    for i in range(len(columns)):
        a, b = columns[i], columns[(i + 1) % len(columns)]
        lo, hi = a.angle, b.angle + (360.0 if i == len(columns) - 1 else 0.0)
        t = target + (360.0 if target < lo else 0.0)
        if lo - 1e-9 <= t <= hi + 1e-9:
            share = 0.0 if hi == lo else (t - lo) / (hi - lo)
            return (1 - share) * a.value + share * b.value, [a, b], share
    raise PlaceError(f"no edge reading brackets {degrees:g} degrees (columns at {angles[:3]}...)")


def _hole_reader(grid: Grid, quantity: str, height: Through | None) -> tuple[Callable[[int, float], float], str, str]:
    """What is read on a hole's edge: the tangential stress (from the laminate stress, or a ply's stress in the model's axes), or any
    element quantity by name."""
    fields = grid.fields
    if quantity == HOOP:
        if height is None:
            stress = _lookup(fields, QUANTITIES["laminate_sigma_x"])
            return (lambda e, phi: _tangential(stress[e], phi)), "the laminate's tangential stress (the mean through the thickness)", MODEL
        if len(height.picks) != 1:
            raise PlaceError("name one ply and face for a ply's tangential stress")
        values = _lookup(fields, QUANTITIES["sigma_x"])
        pick = height.picks[0]
        return ((lambda e, phi: _tangential(np.array([_ply_value(values, e, pick, i, grid.faces) for i in range(3)]), phi)),
                f"the tangential stress in {height.words}", MODEL)
    q = QUANTITIES.get(quantity)
    if q is None or q.source == "nodal":
        raise PlaceError(f"{quantity!r} is not a stress or force read on a hole's edge; ask for the tangential stress, or by name: "
                         + ", ".join([*(k for k, v in QUANTITIES.items() if v.source != "nodal"), *BY_LOAD]))
    values = _lookup(fields, q)
    if q.source == "ply":
        if height is None or len(height.picks) != 1:
            raise PlaceError(f"the {q.words} is a ply's: name one ply and face")
        pick = height.picks[0]
        return (lambda e, phi: _ply_value(values, e, pick, q.component, grid.faces)), f"the {q.words} in {height.words}", q.axes
    return (lambda e, phi: float(values[e] if q.component is None else values[e][q.component])), f"the {q.words}", q.axes


def far_field(grid: Grid) -> tuple[float, str]:
    """The far-field stress of a plate pulled in its plane: the force it carries over its gross section, width across the pull times thickness."""
    fields = grid.fields
    axis = load_axis(fields)
    reaction = abs(float(((fields.get("summary") or {}).get("reaction") or {}).get("value") or 0.0))
    if not reaction:
        raise PlaceError("this result states no reaction, so its far-field stress is not known")
    width = float(grid.nodes[:, 1 - axis].max() - grid.nodes[:, 1 - axis].min())
    if grid.ply_thickness:
        h, how = sum(grid.ply_thickness), "the plies' thicknesses"
    else:
        n = _lookup(fields, QUANTITIES["N_x"])[:, axis]
        s = _lookup(fields, QUANTITIES["laminate_sigma_x"])[:, axis]
        big = np.abs(s) > 0.5 * np.abs(s).max()
        h, how = float(np.median(n[big] / s[big])), "the section force over the laminate stress"
    stress = reaction / (width * h)
    unit = (fields.get("labels") or {}).get("stress", "")
    return stress, (f"the force the plate carries, {reaction:.6g} {(fields.get('labels') or {}).get('force', '')}, over its gross section, "
                    f"{width:g} {grid.length_unit} across the pull times {h:.6g} {grid.length_unit} thick ({how}): {stress:.6g} {unit}")


# ------------------------------------------------------------------------------------------------ the entry point

def _point(grid: Grid, spec: Any) -> tuple[tuple[float, float], str]:
    """A point: [x, y], "centre", {"node": label}, {"element": label} (its centroid), {"middle_of": node set}, {"edge_middle": {"x": a}}
    or {"edge_middle": {"y": b}} (halfway along the model's straight edge at that x or y, ADR-0181 amendment 4), or a node set of one
    node."""
    if isinstance(spec, (list, tuple)) and len(spec) == 2:
        return (float(spec[0]), float(spec[1])), f"({float(spec[0]):g}, {float(spec[1]):g}) {grid.length_unit}"
    if spec == "centre" or spec == "center":
        c = grid.centre()
        return c, f"the middle of the model, ({c[0]:g}, {c[1]:g}) {grid.length_unit}"
    if isinstance(spec, dict):
        if "node" in spec:
            label = str(spec["node"])
            k = _label_index(grid.node_labels, label, "node")
            return (float(grid.nodes[k, 0]), float(grid.nodes[k, 1])), f"node {grid.node_labels[k]}"
        if "element" in spec:
            label = str(spec["element"])
            k = _label_index(grid.element_labels, label, "element")
            c = grid.centroids[k]
            return (float(c[0]), float(c[1])), f"the centroid of element {grid.element_labels[k]}"
        if "edge_middle" in spec:
            return _edge_middle(grid, spec["edge_middle"])
        if "middle_of" in spec or "set" in spec:
            name = spec.get("middle_of") or spec.get("set")
            if name in grid.node_sets:
                xy = grid.nodes[np.asarray(grid.node_sets[name], dtype=int)]
            elif name in grid.element_sets:
                xy = grid.centroids[np.asarray(grid.element_sets[name], dtype=int)]
            else:
                raise PlaceError(f"there is no set {name!r}; this model's sets are "
                                 + (", ".join(sorted({*grid.node_sets, *grid.element_sets})) or "none"))
            if len(xy) == 1:
                return (float(xy[0, 0]), float(xy[0, 1])), f"{name}"
            low, high = xy.min(axis=0), xy.max(axis=0)
            mid = (float((low[0] + high[0]) / 2), float((low[1] + high[1]) / 2))
            return mid, f"the middle of {name}, ({mid[0]:g}, {mid[1]:g}) {grid.length_unit}"
    raise PlaceError(f"a point is [x, y], \"centre\", a node, an element or the middle of a set, not {spec!r}")


def _edge_middle(grid: Grid, edge: Any) -> tuple[tuple[float, float], str]:
    """The middle of the model's straight edge at x = a or y = b: the edge is the model's extent at that side, its middle halfway along
    the nodes that lie on it. A coordinate that is no side of the model is refused with the model's extent."""
    if not isinstance(edge, dict) or len(edge) != 1 or next(iter(edge)) not in ("x", "y"):
        raise PlaceError("an edge is named by the one coordinate it lies at, x or y")
    axis = 0 if "x" in edge else 1
    name = "xy"[axis]
    at = float(edge[name])
    low, high = grid.nodes.min(axis=0), grid.nodes.max(axis=0)
    pad = 1e-6 * max(grid.span, 1.0)
    if not (abs(at - low[axis]) <= pad or abs(at - high[axis]) <= pad):
        raise PlaceError(f"{name} = {at:g} {grid.length_unit} is no edge of this model, whose {name} runs from {low[axis]:g} to "
                         f"{high[axis]:g} {grid.length_unit}")
    on = grid.nodes[np.abs(grid.nodes[:, axis] - at) <= pad]
    along = on[:, 1 - axis]
    middle = float((along.min() + along.max()) / 2)
    point = (at, middle) if axis == 0 else (middle, at)
    return point, f"halfway along the edge at {name} = {at:g} {grid.length_unit}, ({point[0]:g}, {point[1]:g}) {grid.length_unit}"


def _label_index(labels: list[str], label: str, what: str) -> int:
    if label in labels:
        return labels.index(label)
    tails = [i for i, name in enumerate(labels) if name.rsplit(".", 1)[-1] == label]
    if len(tails) == 1:
        return tails[0]
    raise PlaceError(f"there is no {what} {label} in this model")


def frame(grid: Grid) -> str:
    """Where x and y are: the model's own coordinates, its extent, and the axis ply angles count from (ADR-0065)."""
    low, high = grid.nodes.min(axis=0), grid.nodes.max(axis=0)
    u = grid.length_unit
    return (f"x and y are the model's own coordinates in {u}: x from {low[0]:g} to {high[0]:g}, y from {low[1]:g} to {high[1]:g}; "
            "ply angles count from y")


def value_at(fields: dict[str, Any], place: dict[str, Any], quantity: str) -> list[dict[str, Any]]:
    """`quantity` at `place` (see `_value_at`), each answer with the frame its x and y are in."""
    answers = _value_at(fields, place, quantity)
    words = frame(Grid(fields)) if answers else ""
    return [{**a, "frame": words} for a in answers]


LENGTH_MM = {"mm": 1.0, "cm": 10.0, "m": 1000.0, "in": 25.4}  # a place's length unit in millimetres (ADR-0181 amendment 8)


def in_model_units(grid: Grid, place: dict[str, Any]) -> dict[str, Any]:
    """A place whose lengths the question wrote in a unit (`"unit"`: mm, cm, m or in) with its coordinates, distances along a line and a
    height through the laminate in the model's own length unit; a place with no unit is in the model's unit already. Radii (multiples of
    a hole's radius) and angles have no length unit and are kept."""
    unit = place.get("unit")
    if unit is None:
        return place
    if unit not in LENGTH_MM or grid.length_unit not in LENGTH_MM:
        raise PlaceError(f"a place in {unit!r} cannot be read on a model in {grid.length_unit!r}: the lengths are mm, cm, m or in")
    k = LENGTH_MM[unit] / LENGTH_MM[grid.length_unit]

    def point(p: Any) -> Any:
        if isinstance(p, (list, tuple)) and len(p) == 2:
            return [float(p[0]) * k, float(p[1]) * k]
        if isinstance(p, dict) and isinstance(p.get("edge_middle"), dict):
            return {"edge_middle": {axis: float(v) * k for axis, v in p["edge_middle"].items()}}
        return p

    out = {key: value for key, value in place.items() if key != "unit"}
    if "point" in out:
        out["point"] = point(out["point"])
    if "line" in out:
        out["line"] = {**out["line"], "from": point(out["line"].get("from")), "to": point(out["line"].get("to"))}
        out["at"] = [float(d) * k for d in out.get("at") or []]
    height = out.get("through")
    if isinstance(height, dict) and isinstance(height.get("z"), (int, float)) and not isinstance(height.get("z"), bool):
        out["through"] = {**height, "z": float(height["z"]) * k}
    return out


def _value_at(fields: dict[str, Any], place: dict[str, Any], quantity: str) -> list[dict[str, Any]]:
    """`quantity` at `place`, as answers a customer reads: each with its value, unit, place, elements, method (see the module's docstring).

    place: {"point": P, "through": T}; {"line": {"from": P, "to": P}, "at": [distances from "from"], "through": T};
    {"from_hole": {"hole": H, "angle_deg": a, "zero": Z}, "radii": [multiples of the hole's radius from its centre], "through": T};
    {"hole_edge": {"hole": H, "zero": Z}, "angles_deg": [...], "through": T}; {"concentration": {"hole": H}}.
    P a point (see `_point`), T a height (see `through`), H a hole (see `find_hole`), Z "load", "x" or "y"."""
    grid = Grid(fields)
    place = in_model_units(grid, place)
    height = through(grid, place.get("through"))
    quantity = by_load(fields, quantity)
    if "point" in place:
        q = _quantity(quantity)
        point, words = _point(grid, place["point"])
        return [value_at_point(grid, q, grid.place(*point), words, height).to_dict()]
    if "line" in place:
        q = _quantity(quantity)
        (a, wa), (b, wb) = _point(grid, place["line"]["from"]), _point(grid, place["line"]["to"])
        a, b = np.array(a), np.array(b)
        length = float(np.linalg.norm(b - a))
        if not length:
            raise PlaceError("a line's two ends are the same point")
        along = (b - a) / length
        out = []
        for d in place.get("at") or []:
            p = a + float(d) * along
            out.append(value_at_point(grid, q, grid.place(*p), f"{float(d):g} {grid.length_unit} along the line from {wa} towards {wb}, "
                                                               f"({p[0]:g}, {p[1]:g})", height).to_dict())
        return out
    if "from_hole" in place:
        spec = place["from_hole"]
        hole = find_hole(grid, spec.get("hole"))
        axis, zero_words = _zero(fields, spec.get("zero"))
        degrees = float(spec.get("angle_deg", 90.0))
        d = direction(axis, degrees)
        out = []
        for m in place.get("radii") or []:
            m = float(m)
            words = (f"{m:g} hole radii from the centre of {hole.name}, {degrees:g} degrees from {zero_words}")
            if abs(m - 1.0) <= 1e-9:
                out.append(_edge_answers(grid, hole, quantity, height, axis, zero_words, [degrees], words)[0])
                continue
            if m < 1.0:
                raise PlaceError(f"{m:g} hole radii from the centre is inside the hole")
            p = np.array(hole.centre) + m * hole.radius * d
            out.append(value_at_point(grid, _quantity(quantity), grid.place(*p), words + f", ({p[0]:g}, {p[1]:g})", height).to_dict())
        return out
    if "hole_edge" in place:
        spec = place["hole_edge"]
        hole = find_hole(grid, spec.get("hole"))
        axis, zero_words = _zero(fields, spec.get("zero"))
        return _edge_answers(grid, hole, quantity, height, axis, zero_words, [float(a) for a in place.get("angles_deg") or []], None)
    if "concentration" in place:
        spec = place["concentration"] or {}
        hole = find_hole(grid, spec.get("hole"))
        axis, zero_words = _zero(fields, "load")
        read, words, _ = _hole_reader(grid, HOOP, height)
        columns = edge_columns(grid, hole, read, axis)
        peak = max(columns, key=lambda col: col.value)
        far, far_words = far_field(grid)
        k = peak.value / far
        return [Answer("Kt", "stress concentration factor: the largest tangential stress on the hole's edge over the far-field stress", k, "",
                       f"the edge of {hole.name}", [_element_info(grid, e, None) for e in peak.elements],
                       method=(f"{words} extrapolated to the edge from {EDGE_POINTS} centroids out along the radius, at each of "
                               f"{len(columns)} elements on the edge; the largest, {peak.value:.6g} "
                               f"{(fields.get('labels') or {}).get('stress', '')}, is {peak.angle:.4g} degrees from {zero_words}; "
                               f"the far-field stress is {far_words}")).to_dict()]
    raise PlaceError("a place is a point, a line, a distance out from a hole, a hole's edge, or the concentration at a hole")


def _quantity(name: str) -> Quantity:
    q = QUANTITIES.get(name)
    if q is None:
        raise PlaceError(f"{name!r} is not a quantity a place is read for; these are: {', '.join([*QUANTITIES, *BY_LOAD])}, and on a hole's "
                         f"edge, {HOOP}")
    return q


def _edge_answers(grid: Grid, hole: Hole, quantity: str, height: Through | None, axis: int, zero_words: str, angles: list[float],
                  words: str | None) -> list[dict[str, Any]]:
    read, read_words, axes = _hole_reader(grid, quantity, height)
    columns = edge_columns(grid, hole, read, axis)
    unit = (grid.fields.get("labels") or {}).get("stress" if quantity == HOOP or QUANTITIES[quantity].unit == "stress" else
                                                  QUANTITIES[quantity].unit, "")
    out = []
    for a in angles:
        value, pair, share = _at_angle(columns, a)
        elements = [_element_info(grid, e, None) for col in pair for e in col.elements]
        method = (f"{read_words}, extrapolated to the edge (radius {hole.radius:g} {grid.length_unit}) from {EDGE_POINTS} element centroids "
                  f"out along the radius (a quadratic), on the two columns of elements either side, at {pair[0].angle:.4g} and "
                  f"{pair[1].angle:.4g} degrees, taken in proportion to the angle")
        out.append(Answer(quantity if quantity != HOOP else "tangential", read_words, value, unit,
                          words or f"the edge of {hole.name}, {a:g} degrees from {zero_words}", elements,
                          ply=height.words if height else None, axes=axes, method=method).to_dict())
    return out


def read_fields(path: str) -> dict[str, Any]:
    """A result's fields file, as the job wrote it or gzipped."""
    import gzip
    import json
    opener = gzip.open if str(path).endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8") as handle:
        return json.load(handle)


def answer(fields: dict[str, Any], place: Any, quantity: str) -> dict[str, Any]:
    """`value_at` as the API and the studio tool hand it on: {"answers": [...]}, or {"refused": reason} for a place or a quantity this
    result cannot answer, or a place not written as `_value_at` reads one."""
    if not isinstance(place, dict):
        return {"refused": "a place is an object: a point, a line, a distance out from a hole, a hole's edge, or the concentration at a hole"}
    try:
        return {"answers": value_at(fields, place, quantity)}
    except PlaceError as exc:
        return {"refused": str(exc)}
    except (KeyError, TypeError, ValueError, IndexError) as exc:
        return {"refused": f"this place is not written as a place is read here ({type(exc).__name__}: {exc})"}


def main(argv: list[str] | None = None) -> int:
    """`python -m anisotropy_fea.places FIELDS --place JSON --quantity NAME`: the answers as JSON on stdout, {"answers": [...]}, or
    {"refused": reason} for a place or quantity this result cannot answer (exit 0 both ways; a file that cannot be read exits 2)."""
    import argparse
    import json
    import sys
    parser = argparse.ArgumentParser(description=main.__doc__.split("\n")[0])
    parser.add_argument("fields")
    parser.add_argument("--place", required=True, help="the place, as JSON (see value_at)")
    parser.add_argument("--quantity", required=True, help=f"one of {', '.join(QUANTITIES)}, or {HOOP}")
    args = parser.parse_args(argv)
    try:
        fields = read_fields(args.fields)
        place = json.loads(args.place)
    except (OSError, ValueError) as exc:
        print(f"cannot read the place or the result: {exc}", file=sys.stderr)
        return 2
    json.dump(answer(fields, place, args.quantity), sys.stdout, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
