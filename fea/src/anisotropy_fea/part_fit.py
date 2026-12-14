"""The named sizes of a design, fitted to a part read from a file (ADR-0215).

A library design is a description of a part with named sizes (`anisotropy.drawn-part.v2`): every number of a move is a plain number
or a reference to sizes, value = sum of times x size + plus, which is linear in the sizes. A customer's STEP file is the same kind of
part at other sizes, in any position. This module finds the sizes at which the description would be that part: it reads what the
part map measures (a hole's centre and diameter, an edge's centre, a wall's two spans), pairs each with the number of the description
it is, and solves for the sizes and for the motion that lays the file in the description's own axes.

A design of one flat sheet and its cutouts is fitted by that algebra (`fit_sizes`). A design built with any other moves is fitted
by drawing it (`fit_drawn`, ADR-0215 amendment 1).

It decides nothing about the part. What it answers is a proposal: whether the sizes can be changed is decided by drawing the
description at the fitted sizes and comparing that drawing's map with the file's (`part_recipe.same_part`), which the caller does.
A size the map does not measure (an angle, a flange's height) is left at the design's own value and named in `kept`.

No number here is a tolerance on a result: `TOLERANCE_MM` is how far a measured place may lie from where the fitted description puts
it before the fit is said not to hold.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy.optimize import linear_sum_assignment

SCHEMA = "anisotropy.drawn-part.v2"
TOLERANCE_MM = 0.05  # a measured place against the fitted description's: the map states its places to a micrometre
PRIOR = 1e-4  # the weight of "as the design has it": it decides only what the file's shape leaves open
ROUNDS = 8  # pairings tried from one starting turn: a pairing that no longer changes ends them sooner
DIGITS = 4  # a fitted size is stated to a tenth of a micrometre

ANCHORS = 3  # times a part's place is taken again from a drawing's wall centre, which moves a little with the sizes
MOST_DRAWINGS = 10  # drawings made for one design before the best said so far is the answer
SAME_PART_MM = 0.01  # how near the description redrawn at the fitted sizes must lie to the file for its sizes to be changeable
STEP_MM = 1.0  # how far one size is moved (1 mm, 1 degree) to see what of the drawn part moves with it
LINEARISED = 6  # times a design is drawn at each size moved: once is exact unless a size is an angle, which is closed in on
FORETOLD_MM = 0.001  # how near the design drawn at the sizes found must lie to what the sums foretold for the sizes to stand

__all__ = ["SAME_PART_MM", "TOLERANCE_MM", "Fit", "fit_all", "fit_drawn", "fit_sizes", "form_of", "match_design", "value_of"]

Form = tuple[dict[str, float], float]


class _NoFit(Exception):
    """Why the sizes cannot be fitted, as one sentence."""


@dataclass(frozen=True)
class Fit:
    """A design's sizes fitted to a read part. `sizes` holds every named size of the design, or is None with `reasons` saying why
    none could be fitted. `measured` names the sizes the file's shape gave, `kept` those left at the design's value. `motion` lays
    a place of the file in the description's axes: place = rotation x (place in the file) + shift_mm. `misfit_mm` is the farthest a
    measured place or size lies from the fitted description's."""

    sizes: dict[str, float] | None
    measured: tuple[str, ...] = ()
    kept: tuple[str, ...] = ()
    motion: dict[str, Any] | None = None
    misfit_mm: float | None = None
    reasons: tuple[str, ...] = ()


def form_of(value: Any, sizes: dict[str, Any]) -> Form:
    """A number of a move as its linear form in the named sizes: ({size: times}, plus). A reference's `plus` may be a number or
    another reference, to any depth. A reference to a size the description does not hold is refused."""
    if isinstance(value, bool):
        raise _NoFit("a number of the design is stated as true or false")
    if isinstance(value, (int, float)):
        if not math.isfinite(value):
            raise _NoFit("a number of the design is not finite")
        return {}, float(value)
    if not isinstance(value, dict) or not isinstance(value.get("size"), str):
        raise _NoFit("a number of the design is neither a number nor a reference to a named size")
    name = value["size"]
    if name not in sizes:
        raise _NoFit(f"the design refers to a size it does not hold, {name}")
    times = value.get("times", 1)
    if isinstance(times, bool) or not isinstance(times, (int, float)) or not math.isfinite(times):
        raise _NoFit(f"the design's reference to {name} has a `times` that is no number")
    terms, plus = form_of(value.get("plus", 0), sizes)
    terms = dict(terms)
    terms[name] = terms.get(name, 0.0) + float(times)
    return terms, plus


def value_of(form: Form, sizes: dict[str, float]) -> float:
    """A linear form's value at the given sizes."""
    return form[1] + sum(times * float(sizes[name]) for name, times in form[0].items())


def _plus(a: Form, b: Form, times: float = 1.0) -> Form:
    terms = dict(a[0])
    for name, k in b[0].items():
        terms[name] = terms.get(name, 0.0) + times * k
    return {name: k for name, k in terms.items() if k}, a[1] + times * b[1]


def _half(a: Form, b: Form) -> Form:
    terms, plus = _plus(a, b)
    return {name: k / 2 for name, k in terms.items()}, plus / 2


def _pair(value: Any, sizes: dict[str, Any], what: str) -> tuple[Form, Form]:
    if not isinstance(value, list) or len(value) != 2:
        raise _NoFit(f"{what} is not stated as two distances")
    return form_of(value[0], sizes), form_of(value[1], sizes)


@dataclass(frozen=True)
class _Described:
    """What a description says that a map measures: each hole's centre and (round) diameter or (slot) two spans as forms, the
    outline's edge centres when its edges are straight, and its two spans along x and y when it states them."""

    holes: tuple[dict[str, Any], ...]
    edges: tuple[tuple[Form, Form], ...]
    spans: tuple[Form | None, Form | None]


def _described(description: dict[str, Any], sizes: dict[str, float], holes_of: set[str] | None) -> _Described:
    moves = description.get("moves")
    if not isinstance(moves, list) or not moves:
        raise _NoFit("the design states no moves")
    sheets = [m for m in moves if isinstance(m, dict) and m.get("move") == "sheet"]
    others = sorted({str(m.get("move")) for m in moves if not isinstance(m, dict) or m.get("move") not in ("sheet", "cutout")})
    if others or len(sheets) != 1:
        raise _NoFit("sizes are fitted to a design of one flat sheet and its cutouts; this design is built with "
                     + (", ".join(others) if others else f"{len(sheets)} sheets"))
    sheet = sheets[0]
    outline = sheet.get("outline") if isinstance(sheet.get("outline"), dict) else {}
    edges: list[tuple[Form, Form]] = []
    spans: tuple[Form | None, Form | None] = (None, None)
    zero: Form = ({}, 0.0)
    if outline.get("is") == "rectangle":
        width, length = form_of(outline.get("width_mm"), sizes), form_of(outline.get("length_mm"), sizes)
        corners = [(zero, zero), (width, zero), (width, length), (zero, length)]
        spans = (width, length)
    elif outline.get("is") == "polygon":
        listed = outline.get("points_mm")
        if not isinstance(listed, list) or len(listed) < 3:
            raise _NoFit("the design's polygon states fewer than three points")
        corners = [_pair(point, sizes, "a point of the design's polygon") for point in listed]
    elif outline.get("is") == "circle":
        corners = []
        spans = (form_of(outline.get("diameter_mm"), sizes),) * 2
    elif outline.get("is") == "airfoil":
        corners = []
        spans = (form_of(outline.get("chord_mm"), sizes), None)
    else:
        raise _NoFit("the design's sheet has an outline that is no rectangle, circle, polygon or airfoil")
    for n, (x, y) in enumerate(corners):
        nx, ny = corners[(n + 1) % len(corners)]
        edges.append((_half(x, nx), _half(y, ny)))
    holes: list[dict[str, Any]] = []
    for move in moves:
        if move.get("move") != "cutout":
            continue
        name = str(move.get("id"))
        if holes_of is not None and name not in holes_of and not any(h.startswith(name + ".") for h in holes_of):
            continue  # a cutout that crosses the outline is a notch: the map lists no hole for it
        x, y = _pair(move.get("at_mm"), sizes, f"the place of {name}")
        if _off_the_sums(move, outline, sizes):
            from .part_recipe import LINES

            raise _NoFit(f"the place of {name} is measured from its airfoil's {LINES[move['from']]}, which no sum of the sizes gives")
        shape = move.get("shape") if isinstance(move.get("shape"), dict) else {}
        described: dict[str, Any] = {"is": shape.get("is")}
        if shape.get("is") == "round":
            described["diameter"] = form_of(shape.get("diameter_mm"), sizes)
        elif shape.get("is") == "slot":
            described["spans"] = (form_of(shape.get("length_mm"), sizes), form_of(shape.get("width_mm"), sizes))
        repeat = move.get("repeat")
        if repeat is None:
            holes.append({"id": name, "x": x, "y": y, **described})
            continue
        if not isinstance(repeat, dict):
            raise _NoFit(f"the repeat of {name} is not stated as a count and a step")
        count = value_of(form_of(repeat.get("count"), sizes), sizes)
        if count != int(count) or count < 1:
            raise _NoFit(f"the repeat of {name} states {count:g} copies")
        dx, dy = _pair(repeat.get("step_mm"), sizes, f"the step of {name}")
        for k in range(int(count)):
            holes.append({"id": f"{name}.{k + 1}", "x": _plus(x, dx, k), "y": _plus(y, dy, k), **described})
    return _Described(tuple(holes), tuple(edges), spans)


def _off_the_sums(move: dict[str, Any], outline: dict[str, Any], sizes: dict[str, float]) -> bool:
    """Whether a cutout's place is measured from a line of its airfoil (ADR-0213 amendment 5) that is not its chord at these sizes:
    a surface, or the camber line of a cambered airfoil. Its height then follows the airfoil's formula, which no sum of the sizes
    gives; the camber line of an airfoil with no camber is its chord, so a place measured from it is the sum stated."""
    if "from" not in move:
        return False
    if move["from"] not in ("camber", "upper", "lower"):
        raise _NoFit(f"the cutout {move.get('id')} is placed from {str(move['from'])[:64]}, no line of an airfoil")
    if move["from"] != "camber":
        return True
    naca = outline.get("naca")
    if isinstance(naca, str):
        return not naca.startswith("0")
    if isinstance(naca, dict):
        return value_of(form_of(naca.get("camber_percent"), sizes), sizes) != 0
    return True  # an airfoil of points: its camber line is halfway between its surfaces


def _holes_off_the_sums(description: dict[str, Any], features: dict[str, Any] | None) -> bool:
    """Whether a cutout of the description that is a hole when drawn (all of them, before a drawing has said which) is placed off the
    sums of its sizes (`_off_the_sums`), at the description's own sizes."""
    moves = [move for move in description.get("moves") or [] if isinstance(move, dict)]
    sheet = next((move for move in moves if move.get("move") == "sheet"), {})
    outline = sheet.get("outline") if isinstance(sheet.get("outline"), dict) else {}
    sizes = {str(name): float(value) for name, value in (description.get("sizes") or {}).items()}
    holes = None if features is None else {name for name, feature in features.items() if isinstance(feature, dict) and feature.get("is") == "hole"}
    for move in moves:
        name = str(move.get("id"))
        if move.get("move") == "cutout" and (holes is None or name in holes or any(h.startswith(name + ".") for h in holes)):
            if _off_the_sums(move, outline, sizes):
                return True
    return False


def _counts(description: dict[str, Any], sizes: dict[str, float], holes_of: set[str] | None, found: int) -> dict[str, float]:
    """The sizes with the one count that gives the part's number of holes, when the design's own counts do not."""
    if len(_described(description, sizes, holes_of).holes) == found:
        return sizes
    counted = sorted({name for move in description["moves"] if isinstance(move, dict) and isinstance(move.get("repeat"), dict)
                      for name in form_of(move["repeat"].get("count"), sizes)[0]})
    if len(counted) == 1:
        for n in range(1, found + 1):
            tried = {**sizes, counted[0]: float(n)}
            try:
                if len(_described(description, tried, holes_of).holes) == found:
                    return tried
            except _NoFit:
                continue
    raise _NoFit(f"the part has {found} hole{'' if found == 1 else 's'}, and the design has "
                 f"{len(_described(description, sizes, holes_of).holes)} that no one count of it changes to that")


def _matched(wanted: np.ndarray, found: np.ndarray, penalty: np.ndarray | None = None) -> list[int]:
    """For each wanted place, the found place it is paired with: the pairing of least summed distance."""
    cost = np.linalg.norm(wanted[:, None, :] - found[None, :, :], axis=2)
    if penalty is not None:
        cost = cost + penalty
    rows, columns = linear_sum_assignment(cost)
    return [int(columns[list(rows).index(n)]) for n in range(len(wanted))]


def fit_sizes(description: Any, part_map: Any, *, features: dict[str, Any] | None = None, anchor: Any = None,
              tolerance_mm: float = TOLERANCE_MM) -> Fit:
    """The design's named sizes at which its description is the read part, with the motion that lays the file in the description's
    axes; or no sizes and the reason. `features` is what drawing the description at its own sizes answered for each move: with it a
    cutout that became a notch is not looked for among the part's holes. `anchor` is a place of the file, [x, y, z], and where it
    lies in the description's axes, [x, y], when a drawing has said so: it places a part whose holes and edges leave its place open."""
    return fit_all(description, part_map, features=features, anchor=anchor, tolerance_mm=tolerance_mm)[0]


def fit_all(description: Any, part_map: Any, *, features: dict[str, Any] | None = None, anchor: Any = None,
            tolerance_mm: float = TOLERANCE_MM) -> list[Fit]:
    """`fit_sizes`, with every way round the part fits, the one nearest the design's own sizes first: a part's holes and edges can
    fit a description turned or mirrored as well, and only a drawing says which of them is the part. One answer when none fits."""
    try:
        return _fit(description, part_map, features, anchor, tolerance_mm)
    except _NoFit as stopped:
        return [Fit(None, reasons=(str(stopped),))]


def _fit(description: Any, part_map: Any, features: dict[str, Any] | None, anchor: Any, tolerance_mm: float) -> list[Fit]:
    if not isinstance(description, dict) or description.get("schema") != SCHEMA or not isinstance(description.get("sizes"), dict):
        raise _NoFit(f"the design is not stated as {SCHEMA} with named sizes")
    design = {}
    for name, value in description["sizes"].items():
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise _NoFit(f"the design's size {name} is no number")
        design[str(name)] = float(value)
    walls = part_map.get("walls") if isinstance(part_map, dict) else None
    if not isinstance(walls, list) or len(walls) != 1 or walls[0].get("shape", {}).get("is") != "flat":
        raise _NoFit("sizes are fitted to a part that is one flat wall; this part is "
                     + (f"{len(walls)} walls" if isinstance(walls, list) and len(walls) != 1 else "not flat"))
    wall = walls[0]
    holes_of = None if features is None else {name for name, feature in features.items() if isinstance(feature, dict) and feature.get("is") == "hole"}
    read_holes = wall.get("holes", [])
    sizes = _counts(description, design, holes_of, len(read_holes))
    counts = {name for name in sizes if name.endswith("_count")}
    described = _described(description, sizes, holes_of)

    # the file's places in the wall's own plane: u along the way the wall runs, v across it
    centre, normal, along = (np.asarray(wall[key], dtype=float) for key in ("centre_mm", "normal", "along"))
    across = np.cross(normal, along)
    flat = lambda place: np.asarray([(np.asarray(place, dtype=float) - centre) @ along, (np.asarray(place, dtype=float) - centre) @ across])  # noqa: E731
    hole_places = np.asarray([flat(h["centre_mm"]) for h in read_holes]).reshape(-1, 2)
    read_edges = wall.get("edges", [])
    use_edges = bool(described.edges) and len(read_edges) == len(described.edges)
    edge_places = np.asarray([flat(e["centre_mm"]) for e in read_edges]).reshape(-1, 2) if use_edges else np.zeros((0, 2))
    if not len(hole_places) and not use_edges and described.spans == (None, None):
        raise _NoFit("the part shows no hole, straight edge or span that the design states")
    kind = np.asarray([[0.0 if (d["is"] == "round") == (h.get("is") == "round") else 1e6 for h in read_holes] for d in described.holes]).reshape(len(described.holes), len(read_holes))

    names = sorted(name for name in sizes if name not in counts)
    column = {name: n for n, name in enumerate(names)}
    unknowns = len(names) + 2  # the sizes, then the shift in x and in y

    def row(form: Form, shift: int | None) -> tuple[np.ndarray, float]:
        """`form - shift = target` as a row of the sizes and the shift; the form's fixed part goes to the right side."""
        line = np.zeros(unknowns)
        fixed = form[1]
        for name, times in form[0].items():
            if name in column:
                line[column[name]] += times
            else:
                fixed += times * sizes[name]
        if shift is not None:
            line[len(names) + shift] = 1.0  # place in the description = turned place in the file + shift
        return line, fixed

    ways: list[tuple[float, float, dict[str, float], np.ndarray, np.ndarray, set[str]]] = []
    for quarter in range(4):
        for mirror in (1.0, -1.0):
            angle = quarter * math.pi / 2
            turn = np.asarray([[math.cos(angle), -math.sin(angle)], [math.sin(angle), math.cos(angle)]]) @ np.diag([1.0, mirror])
            now = dict(sizes)
            pairing: tuple[list[int], list[int]] | None = None
            shift = None
            for _ in range(ROUNDS):
                want_holes = np.asarray([[value_of(h["x"], now), value_of(h["y"], now)] for h in described.holes]).reshape(-1, 2)
                want_edges = np.asarray([[value_of(x, now), value_of(y, now)] for x, y in described.edges]).reshape(-1, 2) if use_edges else np.zeros((0, 2))
                turned_holes, turned_edges = hole_places @ turn.T, edge_places @ turn.T
                if shift is None:  # the two sets laid centre on centre to start
                    wanted, turned = np.vstack([want_holes, want_edges]), np.vstack([turned_holes, turned_edges])
                    shift = wanted.mean(axis=0) - turned.mean(axis=0) if len(wanted) else np.zeros(2)
                paired = (_matched(want_holes, turned_holes + shift, kind) if len(want_holes) else [],
                          _matched(want_edges, turned_edges + shift) if len(want_edges) else [])
                if paired == pairing:
                    break
                pairing = paired
                lines, targets, weights, seen = [], [], [], set()

                def add(form: Form, target: float, axis: int | None = None, weight: float = 1.0, *,
                        lines: list = lines, targets: list = targets, weights: list = weights, seen: set = seen) -> None:
                    line, fixed = row(form, None)
                    if axis is not None:
                        line[len(names) + axis] = -1.0
                    lines.append(line * weight)
                    targets.append((target - fixed) * weight)
                    weights.append(weight)
                    if weight == 1.0:
                        seen.update(name for name in form[0] if name in column)

                for n, hole in enumerate(described.holes):
                    found = read_holes[paired[0][n]]
                    place = turned_holes[paired[0][n]]
                    add(hole["x"], place[0], 0)
                    add(hole["y"], place[1], 1)
                    if "diameter" in hole and found.get("is") == "round":
                        add(hole["diameter"], float(found["diameter_mm"]))
                    if "spans" in hole and found.get("is") != "round" and isinstance(found.get("size_mm"), list):
                        add(hole["spans"][0], float(max(found["size_mm"])))
                        add(hole["spans"][1], float(min(found["size_mm"])))
                for n, (x, y) in enumerate(described.edges if use_edges else ()):
                    place = turned_edges[paired[1][n]]
                    add(x, place[0], 0)
                    add(y, place[1], 1)
                if not use_edges:  # an outline of curves: its spans along the description's x and y, as the wall's two spans
                    spans = [float(s) for s in wall["size_mm"]]
                    for axis, form in enumerate(described.spans):
                        if form is not None:
                            add(form, spans[(axis + quarter) % 2])
                if anchor is not None:  # a place of the file lies where a drawing put it
                    held = turn @ flat(anchor[0])
                    for axis in (0, 1):
                        add(({}, float(anchor[1][axis])), float(held[axis]), axis)
                for name in names:  # what the shape leaves open stays as the design has it
                    add(({name: 1.0}, 0.0), sizes[name], weight=PRIOR)
                for axis in (0, 1):
                    line = np.zeros(unknowns)
                    line[len(names) + axis] = -PRIOR
                    lines.append(line)
                    targets.append(-PRIOR * float(shift[axis]))
                    weights.append(PRIOR)
                matrix, right = np.asarray(lines), np.asarray(targets)
                solved, *_ = np.linalg.lstsq(matrix, right, rcond=None)
                now = {**sizes, **{name: float(solved[column[name]]) for name in names}}
                shift = solved[len(names):]
                real = np.asarray(weights) == 1.0
                misfit = float(np.max(np.abs(matrix[real] @ solved - right[real]))) if real.any() else 0.0
                measured = seen
            far = sum(((now[name] - sizes[name]) / (abs(sizes[name]) or 1.0)) ** 2 for name in names)
            ways.append((misfit, far, now, turn, np.asarray(shift, dtype=float), set(measured)))

    fits = sorted((entry for entry in ways if entry[0] <= tolerance_mm), key=lambda entry: (entry[1], entry[0]))
    if not fits:
        raise _NoFit(f"no sizes of the design lay its holes and edges on the part's: the nearest is {min(e[0] for e in ways):.3g} mm away")
    answers: list[Fit] = []
    for misfit, _, fitted, turn, shift, measured in fits:
        stated = {name: (float(int(value)) if name in counts else round(value, DIGITS) + 0.0) for name, value in fitted.items()}
        moved = set(measured) | {name for name in counts if stated[name] != design[name]}
        rotation = np.vstack([turn[0, 0] * along + turn[0, 1] * across, turn[1, 0] * along + turn[1, 1] * across, float(np.linalg.det(turn)) * normal])
        place = np.asarray([shift[0], shift[1], 0.0]) - rotation @ centre
        fit = Fit(stated, measured=tuple(sorted(moved)), kept=tuple(sorted(set(stated) - moved)),
                  motion={"rotation": [[round(float(v), 9) + 0.0 for v in line] for line in rotation], "shift_mm": [round(float(v), 6) + 0.0 for v in place]},
                  misfit_mm=round(misfit, 6))
        if not any(other.sizes == fit.sizes and np.allclose(other.motion["rotation"], fit.motion["rotation"], atol=1e-6)
                   and np.allclose(other.motion["shift_mm"], fit.motion["shift_mm"], atol=1e-3) for other in answers):
            answers.append(fit)
    return answers


# --- a design of any moves, fitted by drawing it ---------------------------------------------------------------------------------
#
# A design built with more than a sheet and its cutouts (a profile, a tube, a flange) is fitted without a rule for any move: the
# description is drawn at its own sizes, then once more with each size moved by `STEP_MM`, and what the part reader measures of each
# drawing (every wall's centre, every edge's and hole's centre, a hole's diameter, a curved wall's radius) says how each measured
# number moves with each size. The file's own measurements, laid in the description's axes, are then solved for the sizes as the
# flat fit solves them. Places are linear in lengths, so one round is exact; an angle is not, so the description is drawn again at
# the sizes found and solved again, at most `LINEARISED` times.


def _is_flat(wall: dict[str, Any]) -> bool:
    return (wall.get("shape") or {}).get("is") == "flat" and wall.get("normal") is not None


def _radii(wall: dict[str, Any]) -> list[float]:
    radius = (wall.get("shape") or {}).get("radius_mm")
    return [float(r) for r in radius] if isinstance(radius, list) and all(isinstance(r, (int, float)) for r in radius) else []


def _measures(walls: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """What a map measures of each wall, in the walls' order: its centre (a flat wall's with its round holes filled, which the
    outline alone moves), its edges' and holes' centres, its round holes' diameters (None for a hole that is not round) and its
    radii when it is curved."""
    return [{"flat": _is_flat(wall), "centre": _outline_centre(wall)[0] if _is_flat(wall) else np.asarray(wall["centre_mm"], dtype=float),
             "edges": np.asarray([e["centre_mm"] for e in wall.get("edges") or []], dtype=float).reshape(-1, 3),
             "holes": np.asarray([h["centre_mm"] for h in wall.get("holes") or []], dtype=float).reshape(-1, 3),
             "diameters": [float(h["diameter_mm"]) if h.get("is") == "round" else None for h in wall.get("holes") or []],
             "radii": _radii(wall)} for wall in walls]


def _recounted(measured: list[dict[str, Any]], walls: list[dict[str, Any]], features: dict[str, Any], move: str, count: int) -> list[dict[str, Any]] | None:
    """A drawing's measurements with the copies of one repeated cutout counted again: a repeat is copies one step apart, so the
    drawing's first two say where any number of them lie. For a count the description cannot be drawn with at the sizes it has
    (the copies would leave the sheet) while the part's own sizes are not yet known. None when the drawing does not show two copies
    as round holes of one wall."""
    copies = {}
    for name, feature in features.items():
        head, _, number = name.rpartition(".")
        if head == move and number.isdigit() and isinstance(feature, dict) and feature.get("is") == "hole":
            copies[int(number)] = feature
    if len(copies) == count:
        return measured
    if len(copies) < 2 or 1 not in copies or 2 not in copies or len({c["wall"] for c in copies.values()}) != 1:
        return None
    at = next((n for n, wall in enumerate(walls) if wall["id"] == copies[1]["wall"]), None)
    if at is None:
        return None
    ids = [hole["id"] for hole in walls[at].get("holes") or []]
    if any(c["hole"] not in ids for c in copies.values()):
        return None
    wall = measured[at]
    first, second = (wall["holes"][ids.index(copies[k]["hole"])] for k in (1, 2))
    diameter = wall["diameters"][ids.index(copies[1]["hole"])]
    if diameter is None:
        return None
    others = [k for k, name in enumerate(ids) if name not in {c["hole"] for c in copies.values()}]
    holes = [wall["holes"][k] for k in others] + [first + (second - first) * k for k in range(count)]
    out = list(measured)
    out[at] = {**wall, "holes": np.asarray(holes, dtype=float).reshape(-1, 3), "diameters": [wall["diameters"][k] for k in others] + [diameter] * count}
    return out


def _same_shape(one: list[dict[str, Any]], two: list[dict[str, Any]]) -> bool:
    """Whether two drawings of one description measure the same things, so the second can be laid on the first number for number."""
    return len(one) == len(two) and all(a["flat"] == b["flat"] and len(a["edges"]) == len(b["edges"]) and len(a["holes"]) == len(b["holes"])
                                        and [d is None for d in a["diameters"]] == [d is None for d in b["diameters"]]
                                        and len(a["radii"]) == len(b["radii"]) for a, b in zip(one, two, strict=True))


def _laid_on(base: list[dict[str, Any]], other: list[dict[str, Any]]) -> list[dict[str, Any]] | None:
    """`other`, a drawing of the same description with one size moved a little, in `base`'s order: wall for wall, edge for edge and
    hole for hole, each paired with the nearest. None when it does not measure the same things."""
    if len(base) != len(other):
        return None
    order = _matched(np.asarray([w["centre"] for w in base]), np.asarray([w["centre"] for w in other]),
                     np.asarray([[0.0 if a["flat"] == b["flat"] else 1e6 for b in other] for a in base]))
    laid = []
    for wall, n in zip(base, order, strict=True):
        theirs = other[n]
        if len(wall["edges"]) != len(theirs["edges"]) or len(wall["holes"]) != len(theirs["holes"]):
            return None
        edges = _matched(wall["edges"], theirs["edges"]) if len(wall["edges"]) else []
        holes = _matched(wall["holes"], theirs["holes"]) if len(wall["holes"]) else []
        laid.append({**theirs, "edges": theirs["edges"][edges].reshape(-1, 3), "holes": theirs["holes"][holes].reshape(-1, 3),
                     "diameters": [theirs["diameters"][k] for k in holes]})
    return laid if _same_shape(base, laid) else None


def _numbers(measured: list[dict[str, Any]]) -> np.ndarray:
    """A drawing's measurements as one list of numbers, in a fixed order."""
    out: list[float] = []
    for wall in measured:
        out += [*wall["centre"], *wall["edges"].ravel(), *wall["holes"].ravel(), *(d for d in wall["diameters"] if d is not None), *wall["radii"]]
    return np.asarray(out, dtype=float)


def _frames(described: list[dict[str, Any]], read: list[dict[str, Any]]) -> list[np.ndarray]:
    """The turns that could lay the file in the description's axes: its largest flat wall laid on each flat wall of the file, each of
    the eight ways round; for a part with no flat wall, its first wall's run laid along the file's, both ways."""
    def frame(wall: dict[str, Any]) -> np.ndarray:
        normal, along = np.asarray(wall["normal"], dtype=float), np.asarray(wall["along"], dtype=float)
        return np.column_stack([along, np.cross(normal, along), normal])

    flat = [w for w in described if _is_flat(w)]
    if flat:
        ours = frame(max(flat, key=lambda w: float(w.get("area_mm2") or 0.0)))
        turns = []
        for wall in read:
            if not _is_flat(wall):
                continue
            theirs = frame(wall)
            for quarter in range(4):
                c, s = round(math.cos(quarter * math.pi / 2)), round(math.sin(quarter * math.pi / 2))
                for over in (np.eye(3), np.diag([1.0, -1.0, -1.0])):
                    turns.append(ours @ np.asarray([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]]) @ over @ theirs.T)
        return turns
    turns = []
    a = np.asarray(described[0]["along"], dtype=float)
    for sign in (1.0, -1.0):
        b = sign * np.asarray(read[0]["along"], dtype=float)
        axis, cos = np.cross(b, a), float(b @ a)
        if np.linalg.norm(axis) < 1e-12:
            if cos > 0:
                turns.append(np.eye(3))
            else:  # half a turn about any line square to the run
                square = np.cross(a, [1.0, 0.0, 0.0] if abs(a[0]) < 0.9 else [0.0, 1.0, 0.0])
                square /= np.linalg.norm(square)
                turns.append(2 * np.outer(square, square) - np.eye(3))
            continue
        k = np.asarray([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
        turns.append(np.eye(3) + k + k @ k / (1 + cos))
    return turns


def fit_drawn(description: Any, part_map: Any, step_path: Any, *, tolerance_mm: float = TOLERANCE_MM) -> list[Fit]:
    """`fit_all` for a design built with any moves, by drawing it (see above): every way round the read part is this description at
    some sizes, the one nearest the design's own sizes first, or one answer with no sizes and the reason. The drawings are written
    at `step_path`, each over the last. A count is found by drawing the values that would give the part's number of holes."""
    try:
        return _fit_drawn(description, part_map, step_path, tolerance_mm)
    except _NoFit as stopped:
        return [Fit(None, reasons=(str(stopped),))]


def _fit_drawn(description: Any, part_map: Any, step_path: Any, tolerance_mm: float) -> list[Fit]:
    from .part_map import PartMapRefused
    from .part_recipe import RecipeRefused, draw_recipe, read_recipe, with_sizes
    from .wing_shape import ShapeError

    try:
        recipe = read_recipe(description)
    except RecipeRefused as refused:
        raise _NoFit(str(refused)) from refused
    read_walls = part_map.get("walls") if isinstance(part_map, dict) else None
    if not isinstance(read_walls, list) or not read_walls:
        raise _NoFit("the part shows no wall")
    theirs = _measures(read_walls)
    design = {str(name): float(value) for name, value in recipe.sizes.items()}
    counts = sorted(name for name in design if name.endswith("_count"))
    names = sorted(name for name in design if name not in counts)

    found_holes = sum(len(w["holes"]) for w in theirs)
    recount: tuple[str, int] | None = None  # a repeated cutout and the count its copies are counted to, when no drawing has it

    def drawn_at(sizes: dict[str, float]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]] | None:
        """The description drawn at these sizes: its walls and what they measure. None when it cannot be drawn."""
        try:
            changed = {name: (int(value) if name in counts else value) for name, value in sizes.items() if value != design[name]}
            drawn = draw_recipe(with_sizes(recipe, changed) if changed else recipe, step_path)
        except (ShapeError, PartMapRefused):  # a `RecipeRefused` is a `ShapeError`
            return None
        walls = drawn.part_map["walls"]
        measured: list[dict[str, Any]] | None = _measures(walls)
        if recount is not None and sum(len(w.get("holes") or []) for w in walls) != found_holes:
            measured = _recounted(measured, walls, drawn.features, *recount)
        return None if measured is None else (walls, measured)

    first = drawn_at(design)
    if first is None:
        raise _NoFit("the design cannot be drawn at its own sizes")
    walls, ours = first
    if len(walls) != len(read_walls) or sorted(_is_flat(w) for w in walls) != sorted(_is_flat(w) for w in read_walls):
        raise _NoFit(f"the design draws {len(walls)} wall{'' if len(walls) == 1 else 's'}, {sum(_is_flat(w) for w in walls)} of them flat, and the part "
                     f"has {len(read_walls)}, {sum(_is_flat(w) for w in read_walls)} flat")
    now = dict(design)
    have = sum(len(w.get("holes") or []) for w in walls)
    if have != found_holes:
        # the one count that gives the part's number of holes, a hole a copy: drawn where the design's other sizes allow it, and
        # otherwise counted from the first two copies of the drawing there is
        repeats = [str(move.get("id")) for move in recipe.stated()["moves"] if isinstance(move.get("repeat"), dict)
                   and len(counts) == 1 and counts[0] in form_of(move["repeat"].get("count"), design)[0]]
        count = design[counts[0]] + found_holes - have if len(counts) == 1 else 0
        if len(repeats) != 1 or count < 1:
            raise _NoFit(f"the part has {found_holes} hole{'' if found_holes == 1 else 's'}, and the design has {have} that no one count of it changes to that")
        now = {**design, counts[0]: float(count)}
        again = drawn_at(now)
        if again is None:
            recount = (repeats[0], int(count))
            again = drawn_at(design)
        if again is None or sum(len(w["holes"]) for w in again[1]) != found_holes:
            raise _NoFit(f"the part has {found_holes} holes, and the design's {repeats[0]} does not draw that many with {count:g} copies")
        walls, ours = again
    start = dict(now)  # the design's own sizes, with the count the part's holes give
    drawn_sizes = dict(design) if recount is not None else dict(now)  # the sizes the drawing in hand was made at

    best: list[tuple[float, float, dict[str, float], np.ndarray, np.ndarray, set[str]]] = []
    nearest = math.inf
    for _ in range(LINEARISED):
        turned_walls = _frames(walls, read_walls)
        if not turned_walls:
            raise _NoFit("the part shows no flat wall to lay on the design's")
        base = _numbers(ours)
        moves = np.zeros((len(base), len(names)))
        for k, name in enumerate(names):
            for step in (STEP_MM, -STEP_MM):
                other = drawn_at({**drawn_sizes, name: drawn_sizes[name] + step})
                laid = None if other is None else _laid_on(ours, other[1])
                if laid is not None:
                    moves[:, k] = (_numbers(laid) - base) / step
                    break
        ways = [_solved(ours, base, moves, theirs, turn, names, now, start) for turn in turned_walls]
        ways = [way for way in ways if way is not None]
        if not ways:
            break
        nearest = min(nearest, min(way[0] for way in ways))
        fits = sorted((way for way in ways if way[0] <= tolerance_mm), key=lambda way: (way[1], way[0]))
        # what each size moves was read off drawings a step apart, which is exact while places are sums of sizes; an angle bends
        # it. So the design is drawn at the sizes found: where that drawing is not what the sums foretold, the sizes are solved
        # again from it
        closest = (fits[0] if fits else min(ways, key=lambda way: way[0]))[2]
        again = drawn_at(closest)
        if again is None:
            best = fits  # the caller's own drawing says why these sizes cannot be drawn
            break
        foretold = base + moves @ np.asarray([closest[name] - now[name] for name in names])
        laid = _laid_on(_as_measured(ours, foretold), again[1])
        if fits and laid is not None and float(np.max(np.abs(_numbers(laid) - foretold), initial=0.0)) <= FORETOLD_MM:
            best = fits
            break
        if closest == now:
            break
        now, drawn_sizes = closest, dict(closest)
        walls, ours = again
    if not best:
        raise _NoFit("no sizes of the design lay its walls, edges and holes on the part's"
                     + (f": the nearest is {nearest:.3g} mm away" if math.isfinite(nearest) else ""))
    answers: list[Fit] = []
    for misfit, _, fitted, turn, shift, measured in sorted(best, key=lambda way: (way[1], way[0])):
        stated = {name: (float(int(value)) if name in counts else round(value, DIGITS) + 0.0) for name, value in fitted.items()}
        moved = set(measured) | {name for name in counts if stated[name] != design[name]}
        fit = Fit(stated, measured=tuple(sorted(moved)), kept=tuple(sorted(set(stated) - moved)),
                  motion={"rotation": [[round(float(v), 9) + 0.0 for v in line] for line in turn], "shift_mm": [round(float(v), 6) + 0.0 for v in shift]},
                  misfit_mm=round(misfit, 6))
        if not any(other.sizes == fit.sizes and np.allclose(other.motion["rotation"], fit.motion["rotation"], atol=1e-6)
                   and np.allclose(other.motion["shift_mm"], fit.motion["shift_mm"], atol=1e-3) for other in answers):
            answers.append(fit)
    return answers


def _solved(ours: list[dict[str, Any]], base: np.ndarray, moves: np.ndarray, theirs: list[dict[str, Any]], turn: np.ndarray,
            names: list[str], now: dict[str, float], design: dict[str, float]
            ) -> tuple[float, float, dict[str, float], np.ndarray, np.ndarray, set[str]] | None:
    """The sizes and the shift at which the file, turned by `turn`, is the description: `ours` are the description's measurements at
    the sizes `now`, `base` those as numbers and `moves` how each moves with each size. Answers the misfit, how far the sizes are
    from the design's, the sizes, the turn, the shift and the sizes the file's shape gave; None when the file's walls cannot be paired
    with the description's (other counts of edges or holes)."""
    place = lambda points: points @ turn.T  # noqa: E731
    their_centres = place(np.asarray([w["centre"] for w in theirs]))
    # a wall is paired only with one that measures the same things
    kind = np.asarray([[0.0 if a["flat"] == b["flat"] and len(a["edges"]) == len(b["edges"]) and len(a["holes"]) == len(b["holes"])
                        and len(a["radii"]) == len(b["radii"]) else 1e6 for b in theirs] for a in ours])
    unknowns = len(names) + 3  # a step of each size from `now`, then the shift
    shift = np.asarray([w["centre"] for w in ours]).mean(axis=0) - their_centres.mean(axis=0)
    step = np.zeros(len(names))
    pairing: list[Any] | None = None
    misfit, measured = math.inf, set()
    for _ in range(ROUNDS):
        wanted = base + moves @ step  # the description's measurements at the sizes so far
        lines: list[np.ndarray] = []
        targets: list[float] = []

        def held(index: int, target: float, axis: int | None, *, lines: list = lines, targets: list = targets) -> None:
            """The description's number `index`, moved by the sizes, is `target` (a place: less the shift along `axis`)."""
            line = np.zeros(unknowns)
            line[:len(names)] = moves[index]
            if axis is not None:
                line[len(names) + axis] = -1.0
            lines.append(line)
            targets.append(target - base[index])

        order = _matched(np.asarray(_centres(ours, wanted)), their_centres + shift, kind)
        paired: list[Any] = [order]
        at = 0
        for wall, n in zip(ours, order, strict=True):
            other = theirs[n]
            if kind[len(paired) - 1][n] > 0:
                return None
            for axis in range(3):
                held(at + axis, float(their_centres[n][axis]), axis)
            at += 3
            pairs_of: dict[str, list[int]] = {"edges": [], "holes": []}
            for key in ("edges", "holes"):
                count = len(wall[key])
                if count:
                    found = place(other[key])
                    pairs_of[key] = _matched(wanted[at:at + 3 * count].reshape(-1, 3), found + shift)
                    for k, m in enumerate(pairs_of[key]):
                        for axis in range(3):
                            held(at + 3 * k + axis, float(found[m][axis]), axis)
                at += 3 * count
            for k, diameter in enumerate(wall["diameters"]):
                if diameter is None:
                    continue
                read_diameter = other["diameters"][pairs_of["holes"][k]]
                if read_diameter is None:
                    return None  # a round hole of the design lies on a hole of the part that is not round
                held(at, read_diameter, None)
                at += 1
            ranked = sorted(range(len(wall["radii"])), key=lambda j: wall["radii"][j])
            for k in range(len(wall["radii"])):  # the smaller radius with the smaller
                held(at, sorted(other["radii"])[ranked.index(k)], None)
                at += 1
            paired.append((n, pairs_of["edges"], pairs_of["holes"]))
        if paired == pairing:
            break
        pairing = paired
        real = len(lines)
        for k, name in enumerate(names):  # what the shape leaves open stays as the design has it
            line = np.zeros(unknowns)
            line[k] = PRIOR
            lines.append(line)
            targets.append(PRIOR * (design[name] - now[name]))
        for axis in range(3):
            line = np.zeros(unknowns)
            line[len(names) + axis] = PRIOR
            lines.append(line)
            targets.append(PRIOR * float(shift[axis]))
        matrix, right = np.asarray(lines), np.asarray(targets)
        solved, *_ = np.linalg.lstsq(matrix, right, rcond=None)
        step, shift = solved[:len(names)], solved[len(names):]
        misfit = float(np.max(np.abs(matrix[:real] @ solved - right[:real]))) if real else 0.0
        measured = {name for k, name in enumerate(names) if np.any(np.abs(matrix[:real, k]) > 1e-9)}
    fitted = {**now, **{name: now[name] + float(step[k]) for k, name in enumerate(names)}}
    far = sum(((fitted[name] - design[name]) / (abs(design[name]) or 1.0)) ** 2 for name in names)
    return misfit, far, fitted, turn, np.asarray(shift, dtype=float), measured


def _as_measured(measured: list[dict[str, Any]], numbers: np.ndarray) -> list[dict[str, Any]]:
    """A drawing's numbers (`_numbers`' order) as measurements of the same walls, edges and holes."""
    out, at = [], 0
    for wall in measured:
        edges, holes = len(wall["edges"]), len(wall["holes"])
        centre = numbers[at:at + 3]
        at += 3
        edge_places = numbers[at:at + 3 * edges].reshape(-1, 3)
        at += 3 * edges
        hole_places = numbers[at:at + 3 * holes].reshape(-1, 3)
        at += 3 * holes
        diameters: list[float | None] = []
        for diameter in wall["diameters"]:
            diameters.append(None if diameter is None else float(numbers[at]))
            at += diameter is not None
        radii = [float(v) for v in numbers[at:at + len(wall["radii"])]]
        at += len(wall["radii"])
        out.append({"flat": wall["flat"], "centre": centre, "edges": edge_places, "holes": hole_places, "diameters": diameters, "radii": radii})
    return out


def _centres(measured: list[dict[str, Any]], numbers: np.ndarray) -> list[np.ndarray]:
    """Each wall's centre out of a drawing's numbers (`_numbers`' order)."""
    out, at = [], 0
    for wall in measured:
        out.append(numbers[at:at + 3])
        at += 3 + 3 * len(wall["edges"]) + 3 * len(wall["holes"]) + sum(d is not None for d in wall["diameters"]) + len(wall["radii"])
    return out


def _outline_centre(wall: dict[str, Any]) -> tuple[np.ndarray, bool]:
    """The centre of a flat wall's outline with its holes filled, from the wall's own centre and area and each hole's: a place that
    moves with the outline alone, wherever the holes are. Exact while every hole is round (a hole of another shape states no area):
    the second answer says so, and without it the wall's own centre is answered."""
    centre, area = np.asarray(wall["centre_mm"], dtype=float), float(wall["area_mm2"])
    holes = wall.get("holes") or []
    if any(hole.get("is") != "round" for hole in holes):
        return centre, False
    areas = [math.pi * float(hole["diameter_mm"]) ** 2 / 4 for hole in holes]
    moment = area * centre + sum((a * np.asarray(hole["centre_mm"], dtype=float) for a, hole in zip(areas, holes, strict=True)), np.zeros(3))
    return moment / (area + sum(areas)), True


def _edges_agree(drawn: dict[str, Any], read: dict[str, Any], motion: dict[str, Any], tolerance_mm: float) -> list[str]:
    """What differs between the edges of the drawn wall and the read wall laid in the drawing's axes: each edge's centre and length.
    Two outlines of one area and one size can still be two shapes (an airfoil turned end for end); their edges' centres say so."""
    rotation, shift = np.asarray(motion["rotation"], dtype=float), np.asarray(motion["shift_mm"], dtype=float)
    ours, theirs = drawn["walls"][0].get("edges") or [], read["walls"][0].get("edges") or []
    if len(ours) != len(theirs) or not ours:
        return []  # a count that differs is `same_part`'s to say
    here = np.asarray([edge["centre_mm"] for edge in ours], dtype=float)
    there = np.asarray([rotation @ np.asarray(edge["centre_mm"], dtype=float) + shift for edge in theirs])
    said = []
    for n, m in enumerate(_matched(here, there)):
        apart = float(np.linalg.norm(here[n] - there[m]))
        if apart > tolerance_mm:
            said.append(f"the edge {ours[n]['id']} has its centre {apart:.6g} mm from the part's nearest edge")
        elif abs(float(ours[n]["length_mm"]) - float(theirs[m]["length_mm"])) > tolerance_mm:
            said.append(f"the edge {ours[n]['id']} is {float(ours[n]['length_mm']):.6g} mm long against {float(theirs[m]['length_mm']):.6g} mm")
    return said


def match_design(description: Any, part_map: Any, step_path: Any, *, tolerance_mm: float = SAME_PART_MM) -> dict[str, Any]:
    """Whether a read part is this design at some sizes, and whether those sizes can be changed (ADR-0215). The sizes are fitted
    (`fit_sizes`); the description is then drawn at them as `step_path` and that drawing's map compared with the part's
    (`part_recipe.same_part`), the file laid in the description's axes by the fitted motion. Answered: `fits`, and with it `sizes`,
    `measured`, `kept` and `motion`; `changeable`, true only when the redrawn part is the same part, with the `description` at the
    fitted sizes that draws it; and `why_not`, the sentences that say why it does not fit or cannot be changed."""
    from .part_map import PartMapRefused
    from .part_recipe import RecipeRefused, as_mid_surface, draw_recipe, read_recipe, same_part, with_sizes
    from .wing_shape import ShapeError

    if isinstance(part_map, dict):  # a solid file's flat walls are read at their mid-surface, where a description draws its sheets
        part_map = as_mid_surface(part_map)
    none = {"fits": False, "sizes": None, "measured": [], "kept": [], "motion": None, "changeable": False, "description": None}
    try:
        recipe = read_recipe(description)
    except RecipeRefused as refused:
        return {**none, "why_not": [str(refused)]}
    stated = recipe.stated()
    moves = [move.get("move") for move in stated["moves"]]

    def by_drawing() -> dict[str, Any]:
        ways = fit_drawn(stated, part_map, step_path)
        if ways[0].sizes is None:
            return {**none, "why_not": list(ways[0].reasons)}
        told: dict[str, Any] | None = None
        for fit in ways[:MOST_DRAWINGS]:
            found = {"fits": True, "sizes": fit.sizes, "measured": list(fit.measured), "kept": list(fit.kept), "motion": fit.motion}
            try:
                fitted = with_sizes(recipe, {name: (int(value) if name.endswith("_count") else value) for name, value in fit.sizes.items()})
                drawn = draw_recipe(fitted, step_path)
            except (ShapeError, PartMapRefused) as refused:
                told = told or {**found, "changeable": False, "description": None, "why_not": [f"The design cannot be drawn at these sizes: {refused}"]}
                continue
            same, differences = same_part(drawn.part_map, part_map, tolerance_mm, motion=fit.motion)
            if same:
                return {**found, "changeable": True, "description": fitted.stated(), "why_not": []}
            told = told or {**found, "changeable": False, "description": None, "why_not": differences}
        assert told is not None
        return told

    if set(moves) - {"sheet", "cutout"} or moves.count("sheet") != 1:
        # a design built with other moves than one sheet and its cutouts (a profile, a tube, a flange; a sheet laid on another,
        # ADR-0213 amendment 4) is fitted by drawing it (`fit_drawn`)
        return by_drawing()
    features = None
    if fit_sizes(stated, part_map).sizes is None:  # a cutout that is a notch is no hole of the part: a drawing says which are
        try:
            features = draw_recipe(recipe, step_path).features
        except (ShapeError, PartMapRefused) as refused:
            return {**none, "why_not": [*fit_sizes(stated, part_map).reasons, str(refused)]}
    first = fit_sizes(stated, part_map, features=features)
    if first.sizes is None and _holes_off_the_sums(stated, features):
        # a hole placed from a surface or a cambered airfoil's camber line (ADR-0213 amendment 5) follows the airfoil's formula, which
        # no sum of the sizes gives: the design is fitted by drawing it, as one built with other moves
        return by_drawing()
    if first.sizes is None:
        return {**none, "why_not": list(first.reasons)}
    wall = part_map["walls"][0]
    said: dict[str, Any] | None = None
    drawings = 0
    for way in fit_all(stated, part_map, features=features):
        fit = way
        for _ in range(ANCHORS + 1):
            if fit.sizes is None or drawings == MOST_DRAWINGS:
                break
            found = {"fits": True, "sizes": fit.sizes, "measured": list(fit.measured), "kept": list(fit.kept), "motion": fit.motion}
            drawings += 1
            try:
                fitted = with_sizes(recipe, {name: (int(value) if name.endswith("_count") else value) for name, value in fit.sizes.items()})
                drawn = draw_recipe(fitted, step_path)
            except (ShapeError, PartMapRefused) as refused:
                said = said or {**found, "changeable": False, "description": None, "why_not": [f"The design cannot be drawn at these sizes: {refused}"]}
                break
            same, differences = same_part(drawn.part_map, part_map, tolerance_mm, motion=fit.motion)
            if same:
                differences = _edges_agree(drawn.part_map, part_map, fit.motion, tolerance_mm)
                same = not differences
            if same:
                return {**found, "changeable": True, "description": fitted.stated(), "why_not": []}
            said = said or {**found, "changeable": False, "description": None, "why_not": differences}
            # the holes and edges may leave the part's place open (every place a size): the drawing says where its outline's centre
            # lies, and the file's own outline centre is laid there; with a hole of no stated area the walls' centres stand in, which
            # move a little with the holes, so the place is taken again from the next drawing
            if len(drawn.part_map.get("walls") or []) != 1:
                break
            ours, _ = _outline_centre(drawn.part_map["walls"][0])
            theirs, _ = _outline_centre(wall)
            turned = [f for f in fit_all(stated, part_map, features=features, anchor=(theirs, ours[:2]))
                      if f.sizes is not None and np.allclose(f.motion["rotation"], way.motion["rotation"], atol=1e-6)]
            if not turned or (turned[0].sizes == fit.sizes and np.allclose(turned[0].motion["shift_mm"], fit.motion["shift_mm"], atol=1e-4)):
                break
            fit = turned[0]
    assert said is not None
    return said
