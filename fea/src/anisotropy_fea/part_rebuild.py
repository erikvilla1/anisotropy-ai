"""Any flat part read from a file, rebuilt as building moves whose numbers are named sizes (ADR-0226).

A customer's STEP file holds a shape and no sizes: no history, no parameters, nothing an engineer can change by name. The design
library (ADR-0214, ADR-0215) gives sizes to a part that is one of its designs. This module gives them to any part of the kind it reads:
it writes the part's own description (`anisotropy.drawn-part.v2`, `part_recipe`) from what the reader traced of it (`part_map`, each
flat wall's `loops`), so that every number of the description is a named size or follows from one, and the description drawn again
is the same part (`prove`).

What it reads today is one flat wall, drawn as a solid of one thickness or as a surface: a sheet whose outline is a rectangle, a
polygon of straight edges, a circle or a NACA four-digit airfoil, its corners sharp or rounded, with holes that are round, slots,
rectangles or polygons, their corners sharp or rounded alike (ADR-0226 amendments 2 and 3). A bent sheet, a part of several walls, an
outline of curves that is no four-digit airfoil or an arc that is not a rounded corner is said not to be read yet, never guessed.

How a description is written (`rebuild`):

- The part's own axes: z is the way its side A faces (`normal`), y the way it runs (`along`), x across it (y x z), so x, y, z turn as
  the right hand does; the origin is the corner of the box round its outline where x and y are least (a circle's centre for a round
  part). `motion` lays a place of the file in these axes: place = rotation x (place in the file) + shift_mm.
- The outline: a rectangle by its `width_mm` (across x) and `length_mm` (along y); a circle by its `diameter_mm`; a polygon by its
  corners, each coordinate the place it shares with other corners: the least x is 0, the largest `width_mm`, every other place across
  x a size of its own (`step_x1_mm`, ...), and the same along y. So one size moves every corner on one line, as an engineer moves an
  edge. A rounded corner is an arc between two sides that runs on from both: its corner is where those sides would meet, as a
  drawing dimensions it, and its radius a size: `corner_radius_mm` for an outside corner, `inside_corner_radius_mm` for an inside one,
  one size for the corners rounded alike (a letter each where corners of one kind are rounded to several radii, `corner_a_radius_mm`,
  in the order met going round from the corner nearest the origin). A rectangle rounded alike at all four corners stays a rectangle.
  An outline of curves is an airfoil (`_airfoil`): the NACA four-digit airfoil whose formula lies within `AIRFOIL_SHARE` of its chord
  of every point traced, by its digits and `chord_mm`; the axes then have their origin at its nose, x along its chord and y toward its
  upper surface, as the description draws an airfoil.
- The holes: those of one shape are one family (round holes of one diameter, slots of one length, width and angle, ...); each family's
  shape is its sizes (`hole_diameter_mm`, `slot_length_mm`, `cutout_width_mm`, `cutout_corner_radius_mm`, ...). A family's holes are placed as a row (equal
  steps along a line: the first one's place, its step, its `count`), a grid (rows of one count and step, the rows equal steps apart: one
  cutout per row, each row's place the first row's plus a whole number of `row_pitch_mm`) or one by one. A place where a hole is
  centred on the part (half its width or length) follows that size; a place another hole family already sizes is that size again;
  a step another row already sizes is that size again.
- Names say what each size is, so that the API can say it in words from the name alone (`rebuilt_part.size_role`, ADR-0226): a kind
  of hole (`hole`, `slot`, `cutout`), a letter when the part has more than one family of that kind, a number when a family is placed
  in more than one row or one by one, then what it is.

Nothing here is a tolerance on a result: `SAME_MM` is how close two places of the file are to be one place, `SAME_PART_MM` how near
the description drawn again must lie to the file for its sizes to be offered (`part_fit.SAME_PART_MM`).
"""

from __future__ import annotations

import copy
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

SCHEMA = "anisotropy.drawn-part.v2"
SAME_MM = 1e-3  # two places, sizes or steps of a part closer than this are one: the map states its places to a nanometre
SAME_DEGREES = 1e-3  # two angles closer than this are one
AIRFOIL_SHARE = 5e-4  # an outline of curves is a NACA four-digit airfoil when every point traced lies this share of its chord from it
SHARP_DEGREES = 30.0  # where an outline of curves turns this much or more between two pieces, it has a corner: a closed trailing edge
TANGENT_DEGREES = 0.1  # an arc between two sides that runs on from each within this is a rounded corner (drawn again, the proof decides)
HALF_TURN = 180.0
DIGITS = 4  # a size is stated to a tenth of a micrometre
SAME_PART_MM = 0.01  # how near the description drawn again must lie to the file for its sizes to be offered (part_fit's)
KIND_ORDER = ("round", "slot", "rectangle", "polygon")
KIND_WORD = {"round": "hole", "slot": "slot", "rectangle": "cutout", "polygon": "cutout"}
PLATE = "plate"

__all__ = ["SAME_PART_MM", "Rebuilt", "prove", "rebuild", "rebuild_part", "size_unit"]


class _NotRead(Exception):
    """Why the part cannot be rebuilt, as one sentence."""


@dataclass(frozen=True)
class Rebuilt:
    """A part rebuilt as building moves: `description` (`anisotropy.drawn-part.v2`) at the part's sizes, `sizes` each named size with
    its value and its unit, `motion` laying the file in the description's axes, and `notes` what the description leaves to the setup
    (a solid's thickness); or no description, with `reasons` saying why."""

    description: dict[str, Any] | None
    sizes: tuple[dict[str, Any], ...] = ()
    motion: dict[str, Any] | None = None
    notes: tuple[str, ...] = ()
    reasons: tuple[str, ...] = ()


# --- reading the part ------------------------------------------------------------------------------------------------------------

def _vector(value: Any, what: str) -> np.ndarray:
    if not isinstance(value, list) or len(value) != 3 or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in value):
        raise _NotRead(f"{what} is not three finite numbers")
    return np.asarray(value, dtype=float)


def _wall(part_map: Any) -> dict[str, Any]:
    """The one flat wall a part is, or why it is not one."""
    if not isinstance(part_map, dict) or not isinstance(part_map.get("walls"), list):
        raise _NotRead("The part map holds no walls")
    walls = part_map["walls"]
    if len(walls) != 1:
        raise _NotRead(f"A part is rebuilt into named sizes from one flat wall today, and this part has {len(walls)} walls")
    for body in part_map.get("bodies") or []:
        if isinstance(body, dict) and body.get("is") not in ("walls", "surfaces"):
            raise _NotRead("Part of the file is not a wall (a block, or faces no wall explains), so the part cannot be rebuilt from its walls")
    wall = walls[0]
    if not isinstance(wall, dict) or (wall.get("shape") or {}).get("is") != "flat":
        raise _NotRead("Its wall is curved, and a part is rebuilt into named sizes from one flat wall today")
    if wall.get("drawn_as") == "solid" and wall.get("constant_thickness") is not True:
        raise _NotRead("Its wall's thickness changes across it, and a part is rebuilt into named sizes from a wall of one thickness")
    if not isinstance(wall.get("loops"), list) or not wall["loops"]:
        raise _NotRead("Its outline could not be traced from the file (read it again: a file read before outlines were traced has none)")
    return wall


@dataclass
class _Frame:
    x: np.ndarray
    y: np.ndarray
    z: np.ndarray
    origin: np.ndarray = field(default_factory=lambda: np.zeros(2))
    depth: float = 0.0

    def flat(self, point: Any) -> np.ndarray:
        p = np.asarray(point, dtype=float)
        return np.asarray([float(p @ self.x), float(p @ self.y)]) - self.origin

    def turn(self, towards: np.ndarray) -> None:
        """Turn x about z to point at `towards` (a place in these axes, from the origin), keeping the origin where it lies."""
        middle = self.origin[0] * self.x + self.origin[1] * self.y
        way = towards / float(np.linalg.norm(towards))
        x = way[0] * self.x + way[1] * self.y
        self.x, self.y = x / float(np.linalg.norm(x)), np.cross(self.z, x) / float(np.linalg.norm(x))
        self.origin = np.asarray([float(middle @ self.x), float(middle @ self.y)])

    def flip(self) -> None:
        """Turn the axes half a turn about x: y and z the other way, the origin where it lies."""
        self.y, self.z = -self.y, -self.z
        self.origin = np.asarray([self.origin[0], -self.origin[1]])
        self.depth = -self.depth

    def motion(self) -> dict[str, Any]:
        rotation = np.vstack([self.x, self.y, self.z])
        shift = -np.asarray([self.origin[0], self.origin[1], self.depth])
        return {"rotation": [[round(float(v), 9) + 0.0 for v in line] for line in rotation], "shift_mm": [_n(v) for v in shift]}


def _frame(wall: dict[str, Any]) -> _Frame:
    z = _vector(wall.get("normal"), "The wall's facing")
    along = _vector(wall.get("along"), "The way the wall runs")
    y = along - float(along @ z) * z
    if float(np.linalg.norm(y)) < 1e-9:
        raise _NotRead("The way the wall runs is not in its plane")
    y /= np.linalg.norm(y)
    x = np.cross(y, z)
    return _Frame(x=x / np.linalg.norm(x), y=y, z=z / np.linalg.norm(z), depth=float(_vector(wall.get("centre_mm"), "The wall's centre") @ z))


@dataclass
class _Piece:
    is_: str
    start: np.ndarray
    end: np.ndarray
    centre: np.ndarray | None = None
    radius: float | None = None
    turn: float | None = None
    points: np.ndarray | None = None

    def samples(self) -> np.ndarray:
        """Points along the piece, ends included, close enough to find the box round it."""
        if self.is_ == "line":
            return np.vstack([self.start, self.end])
        if self.is_ == "arc":
            a0 = math.atan2(*(self.start - self.centre)[::-1])
            n = max(2, int(abs(self.turn)) + 1)
            angles = a0 + np.radians(np.linspace(0.0, self.turn, n))
            return self.centre + self.radius * np.column_stack([np.cos(angles), np.sin(angles)])
        return self.points


def _pieces(loop: Any, frame: _Frame, what: str) -> list[_Piece]:
    pieces = loop.get("pieces") if isinstance(loop, dict) else None
    if not isinstance(pieces, list) or not pieces:
        raise _NotRead(f"{what} is traced as no pieces")
    out = []
    for piece in pieces:
        kind = piece.get("is") if isinstance(piece, dict) else None
        if kind == "line":
            out.append(_Piece("line", frame.flat(piece["from_mm"]), frame.flat(piece["to_mm"])))
        elif kind == "arc":
            # an arc is turned counterclockwise seen from side A; the frame's z is side A, so its turn is the frame's too
            out.append(_Piece("arc", frame.flat(piece["from_mm"]), frame.flat(piece["to_mm"]), centre=frame.flat(piece["centre_mm"]),
                              radius=float(piece["radius_mm"]), turn=float(piece["turn_degrees"])))
        elif kind == "curve":
            points = np.asarray([frame.flat(p) for p in piece["points_mm"]])
            out.append(_Piece("curve", points[0], points[-1], points=points))
        else:
            raise _NotRead(f"{what} holds a piece that is no line, arc or curve")
    return out


# --- writing the description -----------------------------------------------------------------------------------------------------

def _n(value: float) -> float:
    return round(float(value), DIGITS) + 0.0


@dataclass
class _Sizes:
    """The named sizes as they are made, and the places already sized, by axis, so that one place is one size."""

    values: dict[str, float] = field(default_factory=dict)
    places: dict[str, list[tuple[float, str]]] = field(default_factory=lambda: {"x": [], "y": [], "pitch": []})

    def size(self, name: str, value: float) -> dict[str, Any]:
        if name in self.values:
            raise _NotRead(f"Two sizes of the part would both be called {name}")
        self.values[name] = _n(value)
        return {"size": name}

    def place(self, axis: str, value: float, name: str, centred: dict[str, Any] | None = None) -> Any:
        """A hole's place along `axis` ("x", "y") or a row's step ("pitch"): 0 at the origin, half the part's width or length when it
        is there (`centred`), the place already sized, or a new size called `name`. A size is a length, so a place before the origin
        (a round part's, whose origin is its centre) is its size taken back: times -1."""
        if abs(value) <= SAME_MM and axis != "pitch":
            return 0
        if centred is not None and abs(value - 0.5 * centred["value"]) <= SAME_MM:
            return {"size": centred["size"], "times": 0.5}
        sign, length = (-1, -value) if value < 0 else (1, value)
        for known, name_known in self.places[axis]:
            if abs(known - length) <= SAME_MM:
                return {"size": name_known} if sign > 0 else {"size": name_known, "times": -1}
        self.size(name, length)
        self.places[axis].append((length, name))
        return {"size": name} if sign > 0 else {"size": name, "times": -1}


def _levels(values: list[float]) -> list[float]:
    """The distinct places among values, least first, each the mean of those within `SAME_MM` of it."""
    out: list[list[float]] = []
    for value in sorted(values):
        if out and value - out[-1][-1] <= SAME_MM:
            out[-1].append(value)
        else:
            out.append([value])
    return [float(np.mean(group)) for group in out]


def _way(v: np.ndarray) -> np.ndarray:
    return v / float(np.linalg.norm(v))


def _runs_on(one: np.ndarray, two: np.ndarray) -> bool:
    return float(one @ two) >= math.cos(math.radians(TANGENT_DEGREES))


def _corners(pieces: list[_Piece], what: str) -> tuple[np.ndarray, list[float]]:
    """A loop of straight sides as its corners in order round it, each with its radius: 0 where two sides meet; an arc's radius where
    an arc between two sides runs on from both (a rounded corner), the corner then where those sides would meet. Anything else in the
    loop is said, never guessed: a curved edge, or an arc that is not a rounded corner."""
    kinds = {piece.is_ for piece in pieces}
    if "curve" in kinds:
        raise _NotRead(f"{what} has curved edges, and an outline is rebuilt from straight edges, rounded corners and whole circles today")
    corners: list[np.ndarray] = []
    radii: list[float] = []
    for k, piece in enumerate(pieces):
        if piece.is_ != "line":
            continue
        before = pieces[k - 1]
        if before.is_ == "line":
            if not _runs_on(_way(before.end - before.start), _way(piece.end - piece.start)):  # one side cut in two is no corner
                corners.append(piece.start)
                radii.append(0.0)
            continue
        side = pieces[k - 2]
        if side.is_ != "line" or side is piece:
            raise _NotRead(f"{what} has arcs that are not rounded corners between straight sides, which is not rebuilt yet")
        sign = 1.0 if before.turn > 0 else -1.0
        leaves = sign * _way(np.array([-(before.start - before.centre)[1], (before.start - before.centre)[0]]))
        arrives = sign * _way(np.array([-(before.end - before.centre)[1], (before.end - before.centre)[0]]))
        if (abs(before.turn) >= HALF_TURN - TANGENT_DEGREES or not _runs_on(leaves, _way(side.end - side.start))
                or not _runs_on(arrives, _way(piece.end - piece.start))):
            raise _NotRead(f"{what} has an arc that does not run on smoothly from the sides beside it, which is not rebuilt yet")
        d1, d2 = _way(side.end - side.start), _way(piece.end - piece.start)
        along = np.linalg.solve(np.column_stack([d1, -d2]), piece.start - side.end)
        corners.append(side.end + along[0] * d1)
        radii.append(float(before.radius))
    if len(corners) < 3:
        raise _NotRead(f"{what} has arcs that are not rounded corners between straight sides, which is not rebuilt yet")
    return np.asarray(corners), radii


def _corner_radii(corners: np.ndarray, radii: list[float], sizes: _Sizes) -> list[Any]:
    """Each corner's radius as a named size, 0 where it is sharp: an outside corner's `corner_radius_mm`, an inside corner's
    `inside_corner_radius_mm`; where corners of one kind are rounded to several radii, a letter for each radius (`corner_a_radius_mm`,
    `corner_b_radius_mm`, ...), in the order they are met going round the outline (counterclockwise) from its corner nearest the
    origin."""
    n = len(corners)
    start = min(range(n), key=lambda k: (round(float(np.linalg.norm(corners[k])) / SAME_MM), k))
    kinds: dict[int, str] = {}
    met: dict[str, list[float]] = {"corner": [], "inside_corner": []}
    for k in ((start + i) % n for i in range(n)):
        if radii[k] <= 0:
            continue
        into, out = corners[k] - corners[k - 1], corners[(k + 1) % n] - corners[k]
        kinds[k] = "corner" if float(into[0] * out[1] - into[1] * out[0]) > 0 else "inside_corner"  # the loop runs counterclockwise
        if not any(abs(r - radii[k]) <= SAME_MM for r in met[kinds[k]]):
            met[kinds[k]].append(radii[k])
    named: dict[str, list[tuple[float, Any]]] = {}
    for word, values in met.items():
        named[word] = [(r, sizes.size(f"{word}_{letter}_radius_mm" if letter else f"{word}_radius_mm", r))
                       for letter, r in zip(_letters(len(values)), values, strict=True)]
    return [copy.deepcopy(next(ref for r, ref in named[kinds[k]] if abs(r - radii[k]) <= SAME_MM)) if k in kinds else 0
            for k in range(n)]


def _outline(loop: Any, frame: _Frame, sizes: _Sizes) -> tuple[dict[str, Any], dict[str, dict[str, Any] | None]]:
    """The sheet's outline, with the origin set on its box; and the sizes a hole's place may be half of (`width`, `length`)."""
    pieces = _pieces(loop, frame, "The outline")
    if len(pieces) == 1 and pieces[0].is_ == "arc" and abs(abs(pieces[0].turn) - 360.0) <= SAME_DEGREES:
        frame.origin = frame.origin + pieces[0].centre
        return {"is": "circle", "diameter_mm": sizes.size("diameter_mm", 2 * pieces[0].radius)}, {"x": None, "y": None}
    if any(piece.is_ == "curve" for piece in pieces):
        return _airfoil(pieces, frame, sizes), {"x": None, "y": None}
    corners, radii = _corners(pieces, "Its outline")
    low = corners.min(axis=0)
    frame.origin = frame.origin + low
    corners = corners - low
    width, length = (float(v) for v in corners.max(axis=0))
    rectangle = len(corners) == 4 and all(min(abs(a[0] - b[0]), abs(a[1] - b[1])) <= SAME_MM
                                          for a, b in zip(corners, np.roll(corners, -1, axis=0), strict=True))
    w, l = sizes.size("width_mm", width), sizes.size("length_mm", length)
    centred = {"x": {"size": "width_mm", "value": width}, "y": {"size": "length_mm", "value": length}}
    if rectangle and all(r <= 0 for r in radii):
        return {"is": "rectangle", "width_mm": w, "length_mm": l}, centred
    if rectangle and all(abs(r - radii[0]) <= SAME_MM for r in radii):
        return {"is": "rectangle", "width_mm": w, "length_mm": l, "corner_radius_mm": sizes.size("corner_radius_mm", radii[0])}, centred
    named: dict[str, list[tuple[float, Any]]] = {}
    for axis, k, top, reference in (("x", 0, width, w), ("y", 1, length, l)):
        inner = [v for v in _levels([float(c[k]) for c in corners]) if SAME_MM < v < top - SAME_MM]
        named[axis] = [(0.0, 0), (top, reference)] + [(v, sizes.size(f"step_{axis}{n}_mm", v)) for n, v in enumerate(inner, start=1)]

    def at(axis: str, value: float) -> Any:
        return copy.deepcopy(min(named[axis], key=lambda level: abs(level[0] - value))[1])

    outline = {"is": "polygon", "points_mm": [[at("x", float(c[0])), at("y", float(c[1]))] for c in corners]}
    if any(r > 0 for r in radii):
        outline["corner_radii_mm"] = _corner_radii(corners, radii, sizes)
    return outline, centred


def _tangent(piece: _Piece, at_end: bool) -> np.ndarray:
    """The way a piece runs where it starts or ends."""
    if piece.is_ == "line":
        return _way(piece.end - piece.start)
    if piece.is_ == "arc":
        d = (piece.end if at_end else piece.start) - piece.centre
        return (1.0 if piece.turn > 0 else -1.0) * _way(np.array([-d[1], d[0]]))
    points = piece.points
    return _way(points[-1] - points[-2]) if at_end else _way(points[1] - points[0])


def _naca_fit(surfaces: tuple[np.ndarray, np.ndarray]) -> tuple[str, float]:
    """The NACA four-digit airfoil nearest an upper and a lower surface (points as fractions of the chord, the nose at 0, the trailing
    edge at 1), and the farthest any point lies from it, as a share of the chord. Its digits are estimated from the largest thickness
    and camber of the points, then each digit tried one either side: the formula's surfaces, as the engine draws them, decide."""
    from anisotropy_engine.wing.airfoil import Airfoil

    upper, lower = (s[np.argsort(s[:, 0])] for s in surfaces)
    x = np.linspace(0.02, 0.98, 49)
    top, bottom = np.interp(x, upper[:, 0], upper[:, 1]), np.interp(x, lower[:, 0], lower[:, 1])
    thickness, camber = float(np.max(top - bottom)), (top + bottom) / 2
    m, p, t = round(100 * float(np.max(camber))), round(10 * float(x[int(np.argmax(camber))])), round(100 * thickness)
    tried: list[tuple[float, str]] = []
    for mm in sorted({max(0, min(9, m + k)) for k in (-1, 0, 1)}):
        for pp in ([0] if mm == 0 else sorted({max(1, min(9, p + k)) for k in (-1, 0, 1)})):
            for tt in sorted({max(1, min(99, t + k)) for k in (-1, 0, 1)}):
                digits = f"{mm}{pp}{tt:02d}"
                try:
                    foil = Airfoil(name=f"NACA {digits}", naca=digits)
                except ValueError:
                    continue
                far = 0.0
                for side, points in ((0, upper), (1, lower)):
                    for xf, yf in points:
                        far = max(far, abs(float(yf) - foil.surface_heights(min(max(float(xf), 0.0), 1.0))[side]))
                tried.append((far, digits))
    if not tried:
        raise _NotRead("Its outline has curved edges, and an outline is rebuilt from straight edges, rounded corners, whole circles and "
                       "NACA four-digit airfoils today")
    far, digits = min(tried)
    return digits, far


def _airfoil(pieces: list[_Piece], frame: _Frame, sizes: _Sizes) -> dict[str, Any]:
    """An outline of curves read as a NACA four-digit airfoil: its trailing edge the straight piece that closes it (an open trailing
    edge) or the one corner where its pieces meet at an angle (a closed one), its nose the point farthest from that, its chord from the
    nose to the middle of the trailing edge. The axes turn to the description's: the nose the origin, x along the chord, y toward the
    upper surface (the axes turned half a turn about x where the camber lies the other way). Anything else is said, never guessed."""
    curved = ("Its outline has curved edges that are no NACA four-digit airfoil, and an outline is rebuilt from straight edges, rounded "
              "corners, whole circles and NACA four-digit airfoils today")
    lines = [piece for piece in pieces if piece.is_ == "line"]
    if any(piece.is_ == "arc" for piece in pieces) or len(lines) > 1:
        raise _NotRead(curved)
    if lines:
        first = (pieces.index(lines[0]) + 1) % len(pieces)
        tail = (lines[0].start + lines[0].end) / 2
    else:
        sharp = [k for k in range(len(pieces))
                 if math.degrees(math.acos(max(-1.0, min(1.0, float(_tangent(pieces[k - 1], True) @ _tangent(pieces[k], False))))))
                 >= SHARP_DEGREES]
        if len(sharp) != 1:
            raise _NotRead(curved)
        first = sharp[0]
        tail = pieces[first].start
    # the curves in turn from one end of the trailing edge round to the other, the nose the point farthest from its middle
    chain = np.vstack([piece.samples() for piece in pieces[first:] + pieces[:first] if piece.is_ != "line"])
    reach = np.linalg.norm(chain - tail, axis=1)
    at = int(np.argmax(reach))
    nose, reach_mm = chain[at], float(reach[at])

    def surfaces(sign: float, tilt: float) -> tuple[tuple[np.ndarray, np.ndarray], np.ndarray, float]:
        # the chord, from the nose, `tilt` below the middle of the trailing edge on the upper surface's side (sign: which side that is)
        turn = math.atan2(float(tail[1] - nose[1]), float(tail[0] - nose[0])) - sign * tilt
        along = np.array([math.cos(turn), math.sin(turn)])
        across, chord = np.array([-along[1], along[0]]), reach_mm * math.cos(tilt)
        one, two = (np.column_stack([(part - nose) @ along, sign * ((part - nose) @ across)]) / chord
                    for part in (chain[: at + 1], chain[at:]))
        return ((one, two) if float(np.mean(one[:, 1])) > float(np.mean(two[:, 1])) else (two, one)), along, chord

    from anisotropy_engine.wing.airfoil import Airfoil

    best: tuple[float, str, float, np.ndarray, float] | None = None
    for sign in (1.0, -1.0):
        tilt = 0.0
        for _ in range(4):  # the formula's trailing edge need not be halved by its chord: the middle's height tilts the chord
            found, along, chord = surfaces(sign, tilt)
            digits, far = _naca_fit(found)
            upper, lower = Airfoil(name=f"NACA {digits}", naca=digits).surface_heights(1.0)
            if abs(math.atan((upper + lower) / 2) - tilt) < 1e-12:
                break
            tilt = math.atan((upper + lower) / 2)
        if best is None or far < best[0] - 1e-12:
            best = (far, digits, sign, along, chord)
    far, digits, sign, along, chord = best
    if far > AIRFOIL_SHARE:
        raise _NotRead(f"Its outline has curved edges that are no NACA four-digit airfoil (the nearest, NACA {digits}, lies "
                       f"{far * chord:.3g} mm from it), and an outline is rebuilt from straight edges, rounded corners, whole circles and "
                       "NACA four-digit airfoils today")
    frame.origin = frame.origin + nose
    frame.turn(along)
    if sign < 0:
        frame.flip()
    return {"is": "airfoil", "naca": digits, "chord_mm": sizes.size("chord_mm", chord)}


@dataclass
class _Hole:
    ident: str
    kind: str  # round, slot, rectangle, polygon
    dims: tuple[float, ...]  # round (d,), slot (length, width, angle), rectangle (width, height), polygon (offsets flattened)
    centre: np.ndarray
    radius: float = 0.0  # a rectangle's corners rounded alike; a polygon's rounded corners, all to this radius
    rounded: tuple[bool, ...] = ()  # a polygon's corners that are rounded, in the order of its offsets


def _hole(loop: Any, frame: _Frame) -> _Hole:
    ident = str(loop.get("hole") or "a hole")
    pieces = _pieces(loop, frame, f"The hole {ident}")
    kinds = [piece.is_ for piece in pieces]
    if (set(kinds) == {"arc"} and abs(abs(sum(p.turn for p in pieces)) - 360.0) <= SAME_DEGREES
            and all(abs(p.radius - pieces[0].radius) <= SAME_MM and float(np.linalg.norm(p.centre - pieces[0].centre)) <= SAME_MM
                    for p in pieces)):  # a circle, whether the file draws it as one arc or several
        return _Hole(ident, "round", (_n(2 * pieces[0].radius),), pieces[0].centre)
    if sorted(kinds) == ["arc", "arc", "line", "line"] and kinds[0] != kinds[1]:
        arcs = [p for p in pieces if p.is_ == "arc"]
        lines = [p for p in pieces if p.is_ == "line"]
        half = all(abs(abs(a.turn) - HALF_TURN) <= SAME_DEGREES for a in arcs)
        if half and abs(arcs[0].radius - arcs[1].radius) <= SAME_MM and abs(
                float(np.linalg.norm(lines[0].end - lines[0].start)) - float(np.linalg.norm(lines[1].end - lines[1].start))) <= SAME_MM:
            one, two = arcs[0].centre, arcs[1].centre
            between = float(np.linalg.norm(two - one))
            angle = math.degrees(math.atan2(float(two[1] - one[1]), float(two[0] - one[0]))) % 180.0
            if abs(angle - 180.0) <= SAME_DEGREES:
                angle = 0.0
            radius = (arcs[0].radius + arcs[1].radius) / 2
            return _Hole(ident, "slot", (_n(between + 2 * radius), _n(2 * radius), round(angle, 6) + 0.0), (one + two) / 2)
    try:
        corners, radii = _corners(pieces, f"The hole {ident}")
    except _NotRead as stopped:
        raise _NotRead(f"The hole {ident} has an outline that is no circle, slot or polygon of straight edges and rounded corners, "
                       "which is not rebuilt yet") from stopped
    rounded = [r for r in radii if r > 0]
    if any(abs(r - rounded[0]) > SAME_MM for r in rounded):
        raise _NotRead(f"The hole {ident} has corners rounded to different radii, which is not rebuilt yet")
    radius = _n(rounded[0]) if rounded else 0.0
    low, high = corners.min(axis=0), corners.max(axis=0)
    centre = (low + high) / 2
    if len(corners) == 4 and len(rounded) in (0, 4) and all(min(abs(a[0] - b[0]), abs(a[1] - b[1])) <= SAME_MM
                                                            for a, b in zip(corners, np.roll(corners, -1, axis=0), strict=True)):
        return _Hole(ident, "rectangle", (_n(high[0] - low[0]), _n(high[1] - low[1])), centre, radius)
    return _Hole(ident, "polygon", tuple(_n(v) for c in corners - centre for v in c), centre, radius,
                 tuple(r > 0 for r in radii) if rounded else ())


def _same_shape(a: _Hole, b: _Hole) -> bool:
    if a.kind != b.kind or len(a.dims) != len(b.dims) or abs(a.radius - b.radius) > SAME_MM:
        return False
    if a.kind == "polygon":  # the same corners, each rounded or sharp alike, from wherever each loop starts
        def corners(hole: _Hole) -> list[tuple]:
            rounded = hole.rounded or (False,) * (len(hole.dims) // 2)
            return sorted((*point, round_) for point, round_ in zip(map(tuple, np.round(np.asarray(hole.dims).reshape(-1, 2) / SAME_MM)),
                                                                     rounded, strict=True))
        return corners(a) == corners(b)
    return all(abs(x - y) <= (SAME_DEGREES if a.kind == "slot" and n == 2 else SAME_MM) for n, (x, y) in enumerate(zip(a.dims, b.dims, strict=True)))


@dataclass
class _Placed:
    """Holes of one family placed together: one (`first` alone), a row (`count`, `step`) or a grid (`rows`, `row_step` too)."""

    first: np.ndarray
    count: int = 1
    step: np.ndarray | None = None
    rows: int = 1
    row_step: np.ndarray | None = None


def _row(centres: np.ndarray) -> _Placed | None:
    """Centres in a row of equal steps, the first and the step so that the step runs toward +x (or +y across x)."""
    n = len(centres)
    if n < 2:
        return None
    far = max(((i, j) for i in range(n) for j in range(i + 1, n)), key=lambda ij: float(np.linalg.norm(centres[ij[0]] - centres[ij[1]])))
    way = centres[far[1]] - centres[far[0]]
    if way[0] < -SAME_MM or (abs(way[0]) <= SAME_MM and way[1] < 0):
        way = -way
    order = np.argsort(centres @ way, kind="stable")
    ordered = centres[order]
    step = (ordered[-1] - ordered[0]) / (n - 1)
    if all(float(np.linalg.norm(ordered[k] - (ordered[0] + k * step))) <= SAME_MM for k in range(n)):
        return _Placed(first=ordered[0], count=n, step=step)
    return None


def _lines(centres: np.ndarray, axis: int) -> list[np.ndarray]:
    """Centres gathered into lines of one place along `axis` (1: lines across x, at one y), in order of that place."""
    out: list[list[np.ndarray]] = []
    for c in sorted(centres, key=lambda c: (float(c[axis]), float(c[1 - axis]))):
        if out and abs(float(c[axis]) - float(out[-1][0][axis])) <= SAME_MM:
            out[-1].append(c)
        else:
            out.append([c])
    return [np.asarray(line) for line in out]


def _placements(centres: np.ndarray) -> list[_Placed]:
    """A family's holes placed in as few moves as their places allow: one row, one grid (a move for each of its rows, so its rows run
    the way that makes fewer of them), else rows along lines of one place and the rest one by one, along x or along y, whichever takes
    fewer moves."""
    if len(centres) == 1:
        return [_Placed(first=centres[0])]
    row = _row(centres)
    if row is not None:
        return [row]
    tries = []
    for axis in (1, 0):
        lines = _lines(centres, axis)
        rows = [_row(line) if len(line) > 1 else None for line in lines]
        if len(lines) > 1 and all(r is not None for r in rows):
            firsts = np.asarray([r.first for r in rows])
            down = _row(firsts) if len(firsts) > 1 else None
            if (down is not None and len({r.count for r in rows}) == 1
                    and all(float(np.linalg.norm(r.step - rows[0].step)) <= SAME_MM for r in rows)):
                tries.append([_Placed(first=down.first, count=rows[0].count, step=rows[0].step, rows=len(rows), row_step=down.step)])
                continue
        placed = []
        for line, r in zip(lines, rows, strict=True):
            placed += [r] if r is not None else [_Placed(first=c) for c in line]
        tries.append(placed)
    return min(tries, key=lambda placed: sum(p.rows for p in placed))  # a grid is drawn a row a move: the fewer rows, the fewer moves


def _letters(n: int) -> list[str]:
    return [""] if n == 1 else [chr(ord("a") + k) for k in range(n)]


def _cutouts(holes: list[_Hole], sizes: _Sizes, centred: dict[str, dict[str, Any] | None]) -> list[dict[str, Any]]:
    families: list[list[_Hole]] = []
    for hole in holes:
        family = next((f for f in families if _same_shape(f[0], hole)), None)
        if family is None:
            families.append([hole])
        else:
            family.append(hole)
    families.sort(key=lambda f: (KIND_ORDER.index(f[0].kind), -max(f[0].dims[:2] if f[0].kind != "polygon" else (0.0,)),
                                 float(f[0].centre[0]), float(f[0].centre[1])))
    by_word: dict[str, list[list[_Hole]]] = {}
    for family in families:
        by_word.setdefault(KIND_WORD[family[0].kind], []).append(family)
    moves: list[dict[str, Any]] = []
    for word, kin in by_word.items():
        for letter, family in zip(_letters(len(kin)), kin, strict=True):
            stem = word + (f"_{letter}" if letter else "")
            shape = _shape(family[0], stem, sizes)
            placed = _placements(np.asarray([h.centre for h in family]))
            for k, place in enumerate(placed, start=1):
                prefix = stem + (f"_{k}" if len(placed) > 1 else "")
                ident = prefix.replace("_", "-")
                x = sizes.place("x", float(place.first[0]), f"{prefix}_x_mm", centred["x"])
                y = sizes.place("y", float(place.first[1]), f"{prefix}_y_mm", centred["y"])
                repeat = None
                if place.count > 1:
                    count = sizes.size(f"{prefix}_count", place.count)
                    repeat = {"count": count, "step_mm": _step(place.step, prefix, sizes)}
                if place.rows == 1:
                    moves.append({"id": ident, "move": "cutout", "in": PLATE, "shape": copy.deepcopy(shape), "at_mm": [x, y],
                                  **({"repeat": repeat} if repeat else {})})
                    continue
                between = _step(place.row_step, f"{prefix}_row", sizes)
                for r in range(place.rows):
                    at = [_plus(x, between[0], r), _plus(y, between[1], r)]
                    moves.append({"id": f"{ident}-row-{r + 1}", "move": "cutout", "in": PLATE, "shape": copy.deepcopy(shape), "at_mm": at,
                                  **({"repeat": copy.deepcopy(repeat)} if repeat else {})})
    return moves


def _plus(base: Any, step: Any, times: int) -> Any:
    """base + times x step, as a number or a reference: `step` is 0 or a reference to one size."""
    if times == 0 or step == 0:
        return copy.deepcopy(base)
    return {"size": step["size"], "times": times * step.get("times", 1), "plus": copy.deepcopy(base)}


def _step(step: np.ndarray, prefix: str, sizes: _Sizes) -> list[Any]:
    """A row's step: along x or along y, one size (`<prefix>_pitch_mm`); slanting, a size each way."""
    dx, dy = float(step[0]), float(step[1])
    if abs(dy) <= SAME_MM:
        return [sizes.place("pitch", dx, f"{prefix}_pitch_mm"), 0]
    if abs(dx) <= SAME_MM:
        return [0, sizes.place("pitch", dy, f"{prefix}_pitch_mm")]
    return [sizes.place("pitch", dx, f"{prefix}_pitch_x_mm"), sizes.place("pitch", dy, f"{prefix}_pitch_y_mm")]  # either may run back


def _shape(hole: _Hole, stem: str, sizes: _Sizes) -> dict[str, Any]:
    if hole.kind == "round":
        return {"is": "round", "diameter_mm": sizes.size(f"{stem}_diameter_mm", hole.dims[0])}
    if hole.kind == "slot":
        return {"is": "slot", "length_mm": sizes.size(f"{stem}_length_mm", hole.dims[0]), "width_mm": sizes.size(f"{stem}_width_mm", hole.dims[1]),
                "angle_degrees": hole.dims[2]}
    if hole.kind == "rectangle":
        shape = {"is": "rectangle", "width_mm": sizes.size(f"{stem}_width_mm", hole.dims[0]),
                 "height_mm": sizes.size(f"{stem}_height_mm", hole.dims[1])}
        if hole.radius > 0:
            shape["corner_radius_mm"] = sizes.size(f"{stem}_corner_radius_mm", hole.radius)
        return shape
    shape = {"is": "polygon", "points_mm": [[hole.dims[k], hole.dims[k + 1]] for k in range(0, len(hole.dims), 2)]}
    if hole.radius > 0:
        radius = sizes.size(f"{stem}_corner_radius_mm", hole.radius)
        shape["corner_radii_mm"] = [copy.deepcopy(radius) if rounded else 0 for rounded in hole.rounded]
    return shape


def rebuild(part_map: Any) -> Rebuilt:
    """The part as building moves whose numbers are named sizes (see the module), or why it cannot be rebuilt yet. Nothing is drawn: a
    description is offered only once it is drawn again and found to be the same part (`prove`, `rebuild_part`)."""
    from .part_recipe import MOST_SIZES, RecipeRefused, read_recipe

    try:
        wall = _wall(part_map)
        frame = _frame(wall)
        loops = wall["loops"]
        outer = [loop for loop in loops if isinstance(loop, dict) and loop.get("is") == "outline"]
        if len(outer) != 1:
            raise _NotRead("Its outline is not traced as one closed loop")
        sizes = _Sizes()
        outline, centred = _outline(outer[0], frame, sizes)
        holes = [_hole(loop, frame) for loop in loops if isinstance(loop, dict) and loop.get("is") == "hole"]
        off = [hole for hole in holes if float(np.linalg.norm(hole.centre)) > SAME_MM]
        if outline["is"] == "circle" and off:
            # a round part has no way it runs: x points at the hole farthest from its centre (the first of those as far), so a row
            # through the centre runs along x and the description does not depend on how the file was turned
            frame.turn(max(off, key=lambda hole: round(float(np.linalg.norm(hole.centre)) / SAME_MM)).centre)
            holes = [_hole(loop, frame) for loop in loops if isinstance(loop, dict) and loop.get("is") == "hole"]
        moves = [{"id": PLATE, "move": "sheet", "outline": outline}, *_cutouts(holes, sizes, centred)]
        if len(sizes.values) > MOST_SIZES:
            raise _NotRead(f"The part would need {len(sizes.values)} named sizes, and a part is drawn from at most {MOST_SIZES}")
        description = {"schema": SCHEMA, "sizes": {name: (int(v) if name.endswith("_count") else v) for name, v in sizes.values.items()},
                       "moves": moves}
        try:
            read_recipe(description)
        except RecipeRefused as refused:
            raise _NotRead(f"Its description cannot be drawn: {refused}") from refused
    except _NotRead as stopped:
        return Rebuilt(None, reasons=(str(stopped),))
    except (KeyError, TypeError, ValueError, IndexError) as exc:  # a map that is not one: said, never a traceback
        return Rebuilt(None, reasons=(f"The part map could not be read as one ({type(exc).__name__})",))
    notes: tuple[str, ...] = ()
    if outline["is"] == "airfoil":
        notes += (f"Its outline is the NACA {outline['naca']} airfoil, {description['sizes']['chord_mm']:g} mm chord, as the four-digit "
                  "formula draws it.",)
    if wall.get("drawn_as") == "solid" and isinstance(wall.get("thickness_mm"), (int, float)):
        notes += (f"The file's wall is {float(wall['thickness_mm']):g} mm thick. The sizes are its mid-surface's: the layup gives the "
                 "thickness.",)
    listed = tuple({"name": name, "value": value, "unit": size_unit(name)}
                   for name, value in description["sizes"].items())
    return Rebuilt(description, listed, frame.motion(), notes)


# --- proving it ------------------------------------------------------------------------------------------------------------------

def prove(description: dict[str, Any], motion: dict[str, Any], part_map: dict[str, Any], step_path: Path | str,
          tolerance_mm: float = SAME_PART_MM) -> tuple[bool, list[str]]:
    """Whether the description, drawn as `step_path` and read back, is the part: its map compared with the file's at its mid-surface
    (`as_mid_surface`), the file laid in the description's axes by `motion`, every wall, edge, hole and join within `tolerance_mm`
    (`part_recipe.same_part`). Answers whether it is, and the differences in sentences."""
    from .part_map import PartMapRefused
    from .part_recipe import as_mid_surface, draw_recipe, read_recipe, same_part
    from .wing_shape import ShapeError

    try:
        drawn = draw_recipe(read_recipe(description), step_path)
    except (ShapeError, PartMapRefused) as refused:  # a `RecipeRefused` is a `ShapeError`
        return False, [f"The description cannot be drawn: {refused}"]
    return same_part(drawn.part_map, as_mid_surface(part_map), tolerance_mm, motion=motion)


def rebuild_part(part_map: Any, step_path: Path | str) -> dict[str, Any]:
    """`rebuild`, then `prove`: answered `rebuilt` (true only when the description drawn again is the part), `sizes`, `description`,
    `motion`, `notes`, and `why_not`, the sentences that say why the part is not rebuilt."""
    found = rebuild(part_map)
    if found.description is None:
        return {"rebuilt": False, "sizes": [], "description": None, "motion": None, "notes": [], "why_not": list(found.reasons)}
    same, differences = prove(found.description, found.motion, part_map, step_path)
    if not same:
        return {"rebuilt": False, "sizes": [], "description": None, "motion": found.motion, "notes": list(found.notes),
                "why_not": ["Its description drawn again is not the part", *differences]}
    return {"rebuilt": True, "sizes": [dict(s) for s in found.sizes], "description": found.description, "motion": found.motion,
            "notes": list(found.notes), "why_not": []}


# --- each size's unit -------------------------------------------------------------------------------------------------------------

_UNITS = {"_mm": "mm", "_degrees": "degrees", "_count": "count"}


def size_unit(name: str) -> str:
    """A named size's unit, from its name's ending."""
    return next((unit for ending, unit in _UNITS.items() if name.endswith(ending)), "mm")
