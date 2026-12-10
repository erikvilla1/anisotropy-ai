"""An airfoil's coordinate file read into the points a sheet's airfoil outline takes (ADR-0213 amendment 3).

A customer brings an airfoil we do not hold as the coordinate file the airfoil collections publish, a `.dat` file of x and y as
fractions of the chord, in one of its two layouts:

- the Selig layout: a name line, then the points from the trailing edge over one surface to the nose and back over the other to the
  trailing edge;
- the Lednicer layout: a name line, a line of the two surfaces' point counts (often written `66.  66.`), then the upper surface and
  the lower surface, each from the nose to the trailing edge, as two blocks.

`read_airfoil_file` answers {"name", "upper", "lower", "measured"}: the surfaces from the nose to the trailing edge as [x, y], the
upper one the higher, ready for `{"is": "airfoil", "chord_mm": ..., "points": {"upper": ..., "lower": ...}}`, and what they measure
(`airfoil_measures`): the largest thickness and camber and where along the chord, and the trailing edge's gap, all fractions of the
chord, so an airfoil of the shelf and a customer's file are measured the same way. Nothing is moved, scaled, smoothed or
thinned: a file whose surfaces do not share one nose at x = 0 or do not end at x = 1, or that holds more points than a surface may,
is refused (`AirfoilFileRefused`) with the line it is about, since a shape changed to fit is no longer the customer's airfoil. The
points answered are checked as the outline reads them (`part_recipe.read_recipe`), so what is answered draws.
"""

from __future__ import annotations

import math

import numpy as np

from .part_recipe import MOST_POINTS, SCHEMA, RecipeRefused, read_recipe

MOST_BYTES = 256 * 1024  # a coordinate file of 2 x 200 points is about 10 kB; past this it is not one
MOST_NAME = 120  # characters of the name line kept


class AirfoilFileRefused(ValueError):
    """An airfoil file this reader cannot read as one airfoil, said in a sentence that names the line."""


def _numbers(line: str) -> list[float] | None:
    try:
        values = [float(v) for v in line.replace(",", " ").split()]
    except ValueError:
        return None
    return values if all(math.isfinite(v) for v in values) else None


def read_airfoil_file(text: str | bytes) -> dict:
    """The airfoil a Selig or Lednicer coordinate file states (see the module)."""
    if isinstance(text, bytes):
        if len(text) > MOST_BYTES:
            raise AirfoilFileRefused(f"The file is larger than {MOST_BYTES // 1024} kB, more than an airfoil's coordinates")
        try:
            text = text.decode("utf-8")
        except UnicodeDecodeError:
            text = text.decode("latin-1")
    if len(text) > MOST_BYTES:
        raise AirfoilFileRefused(f"The file is larger than {MOST_BYTES // 1024} kB, more than an airfoil's coordinates")
    lines = [(n, line.strip()) for n, line in enumerate(text.splitlines(), start=1)]
    lines = [(n, line) for n, line in lines if line]
    if not lines:
        raise AirfoilFileRefused("The file is empty")
    first_n, first = lines[0]
    name = "" if _numbers(first) else first[:MOST_NAME]
    rows = lines[1:] if name else lines
    if not rows:
        raise AirfoilFileRefused(f"The file has a name on line {first_n} and no points")
    points: list[tuple[int, float, float]] = []
    counts: tuple[int, int] | None = None
    for k, (n, line) in enumerate(rows):
        values = _numbers(line)
        if values is None or len(values) != 2:
            raise AirfoilFileRefused(f"Line {n} is not two numbers x and y: {line[:60]!r}")
        x, y = values
        if k == 0 and (x > 1.5 or y > 1.5):  # Lednicer's counts: whole numbers of points, past the chord's 0 to 1
            if x != int(x) or y != int(y) or x < 2 or y < 2:
                raise AirfoilFileRefused(f"Line {n} is not two points counts nor a point of the chord: {line[:60]!r}")
            counts = (int(x), int(y))
            continue
        points.append((n, x, y))
    if counts is not None:
        return _checked(name, *_lednicer(points, counts))
    return _checked(name, *_selig(points))


def _lednicer(points: list[tuple[int, float, float]], counts: tuple[int, int]) -> tuple[list, list, int]:
    top, bottom = counts
    if len(points) != top + bottom:
        raise AirfoilFileRefused(f"The file states {top} and {bottom} points for its two surfaces and holds {len(points)}")
    upper, lower = points[:top], points[top:]
    if (upper[0][1], upper[0][2]) != (lower[0][1], lower[0][2]):
        raise AirfoilFileRefused(f"The surfaces start from two noses, line {upper[0][0]} and line {lower[0][0]}: each starts at the nose")
    return upper, lower, upper[0][0]


def _selig(points: list[tuple[int, float, float]]) -> tuple[list, list, int]:
    if len(points) < 3:
        raise AirfoilFileRefused("The file holds fewer than three points, not an airfoil")
    nose = min(range(len(points)), key=lambda k: points[k][1])
    least = [p[0] for p in points if p[1] == points[nose][1]]
    if len(least) > 1:
        raise AirfoilFileRefused(f"Lines {' and '.join(map(str, least[:2]))} both lie at the least x, {points[nose][1]:g}, so the file has no "
                                 "one nose point the two surfaces start from: with one of them left out it reads")
    first, second = points[: nose + 1][::-1], points[nose:]
    if len(first) < 2 or len(second) < 2:
        raise AirfoilFileRefused(f"The points run from the nose on line {points[nose][0]} one way only: a Selig file runs from the trailing "
                                 "edge over one surface to the nose and back over the other")
    mean = lambda side: sum(p[2] for p in side) / len(side)  # noqa: E731
    upper, lower = (first, second) if mean(first) >= mean(second) else (second, first)
    return upper, lower, points[nose][0]


def _checked(name: str, upper: list, lower: list, nose_line: int) -> dict:
    for label, side in (("upper", upper), ("lower", lower)):
        if len(side) > MOST_POINTS:
            raise AirfoilFileRefused(f"The {label} surface holds {len(side)} points; a surface is drawn through at most {MOST_POINTS}")
        if side[0][1] != 0:
            raise AirfoilFileRefused(f"The nose on line {side[0][0]} is at x = {side[0][1]:g}, {abs(side[0][1]):.2g} off x = 0: the points "
                                     "are read as fractions of the chord from the nose, so with the nose at x = 0 the file reads")
        end = side[-1]
        if end[1] != 1:
            raise AirfoilFileRefused(f"The {label} surface ends on line {end[0]} at x = {end[1]:.6g}, {abs(end[1] - 1):.2g} "
                                     f"{'past' if end[1] > 1 else 'short of'} the trailing edge x = 1: with its last point at x = 1 the "
                                     "surface reads")
        for (n0, x0, _), (n1, x1, _) in zip(side, side[1:]):
            if x1 <= x0:
                lines = sorted((n0, n1))
                raise AirfoilFileRefused(f"The {label} surface turns back between lines {lines[0]} and {lines[1]}: x runs from the nose "
                                         "to the trailing edge one way")
    found = {"name": name, "upper": [[x, y] for _, x, y in upper], "lower": [[x, y] for _, x, y in lower]}
    sheet = {"id": "airfoil", "move": "sheet", "outline": {"is": "airfoil", "chord_mm": 100,
                                                          "points": {"upper": found["upper"], "lower": found["lower"]}}}
    try:
        read_recipe({"schema": SCHEMA, "moves": [sheet]})
    except RecipeRefused as exc:
        said = str(exc).removeprefix("The outline of airfoil: ").removeprefix("The outline of airfoil")
        raise AirfoilFileRefused(f"The airfoil read from the file cannot be drawn: {said.strip()}") from exc
    found["measured"] = airfoil_measures(found["upper"], found["lower"])
    return found


def airfoil_measures(upper: list[list[float]], lower: list[list[float]]) -> dict:
    """What an airfoil's points measure, as fractions of the chord, read between the points as straight lines and at one x for both
    surfaces, as the points are stated (a curve drawn through them can lie a little outside, and a camber line drawn square to the
    surfaces lies a little apart from this mean line where they slope): `thickness` and `thickness_at`, the largest distance from the lower
    surface up to the upper at one x and where; `camber` and `camber_at`, the mean line's largest height from the chord line and where
    (0 at 0 for a symmetric airfoil); `trailing_gap`, the upper's height above the lower's at x = 1. Rounded to six digits."""
    up, down = np.asarray(upper, dtype=float), np.asarray(lower, dtype=float)
    x = np.union1d(up[:, 0], down[:, 0])
    top, bottom = np.interp(x, up[:, 0], up[:, 1]), np.interp(x, down[:, 0], down[:, 1])
    thick, mean = top - bottom, (top + bottom) / 2
    t, c = int(np.argmax(thick)), int(np.argmax(np.abs(mean)))
    camber = float(mean[c]) if abs(float(mean[c])) > 1e-9 else 0.0
    return {"thickness": round(float(thick[t]), 6), "thickness_at": round(float(x[t]), 6), "camber": round(camber, 6),
            "camber_at": round(float(x[c]), 6) if camber else 0.0, "trailing_gap": round(float(top[-1] - bottom[-1]), 6)}
