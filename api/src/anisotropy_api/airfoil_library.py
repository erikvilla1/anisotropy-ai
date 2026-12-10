"""The airfoil shelf (ADR-0214 amendment 2): named airfoil outlines the agents find by name ("NACA 2412", "naca-2412", "2412") or by
the one search, each a reviewed file in `library/airfoils/` (`anisotropy.airfoil.v1`).

An airfoil is an outline, not a design: a design (a flat wing rib, a wing) names one. An entry is either NACA four-digit `naca`
digits, drawn by our own code from the series' formulas (NACA Report 460; the engine's `naca4`), or `points` {upper, lower}, each
surface's [x, z] in fractions of the chord from one nose point at x 0 to the trailing edge at x 1, as a public table states them. Either
way it resolves to points before a sheet's outline is written, so the part description's contract does not change.

Every entry is proved before it is served (`proof`): x increases on both surfaces from one nose point, the surfaces never cross, the
largest thickness and camber are the ones the name gives within 0.1 % of the chord, the open trailing edge is the one stated, and the
surfaces are smooth past 5 % of the chord (each point on the cubic through its four neighbours), so a mistyped ordinate fails a test rather than draws a wrong part. Public reference data,
so there is no table for it: the files are the shelf. A customer's own airfoil stays with their model and never comes here.
"""

from __future__ import annotations

import json
import math
import re
from functools import cache
from pathlib import Path
from typing import Any

from anisotropy_engine.wing import naca4

SCHEMA = "anisotropy.airfoil.v1"
REPO = Path(__file__).resolve().parents[3]
SHELF = REPO / "library" / "airfoils"
FAMILIES = ("naca4", "naca5", "naca6", "other")
RIGHTS = ("Public domain", "Open publisher data")  # ADR-0018's classes a shelf entry may have: a copy of each is ours to hold
KEYS = ("schema", "id", "name", "words", "family", "naca", "points", "thickness", "camber", "trailing_edge", "means", "source", "rights",
        "check")
SOURCE_KEYS = ("report", "table", "page", "ntrs", "drawn_by")
ID = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
WORD = re.compile(r"[a-z0-9]+([ -][a-z0-9]+)*")
NACA4 = re.compile(r"\d{4}")
STATIONS = 81  # points on each surface when an entry is drawn from its formula: cosine spaced, close at the nose and the tail
NAME_TOLERANCE = 0.001  # the largest thickness and camber, as fractions of the chord, against what the name says
PLACE_TOLERANCE = 0.01  # where the largest thickness or camber sits, as a fraction of the chord
KINK = 0.002  # past 5 % of the chord, no point lies further than this from the cubic through its two neighbours on each side
SMOOTH_FROM = 0.05
MOST_POINTS = 400


class AirfoilRefused(ValueError):
    """An entry that is not a true airfoil of the shelf's form, or not the airfoil its name says: why, in words."""


def _keys(found: Any, what: str, keys: tuple[str, ...]) -> dict[str, Any]:
    if not isinstance(found, dict) or set(found) != set(keys):
        missing = sorted(set(keys) - set(found)) if isinstance(found, dict) else list(keys)
        extra = sorted(set(found) - set(keys)) if isinstance(found, dict) else []
        raise AirfoilRefused(f"{what} holds {', '.join(keys)}" + (f"; missing {', '.join(missing)}" if missing else "")
                             + (f"; not {', '.join(extra)}" if extra else ""))
    return found


def _ratio(found: Any, what: str, *, empty: bool = False) -> float | None:
    if found is None and empty:
        return None
    if isinstance(found, bool) or not isinstance(found, (int, float)) or not math.isfinite(found) or not 0 <= found < 1:
        raise AirfoilRefused(f"{what} is not a fraction of the chord from 0 to 1")
    return float(found)


def _surface(found: Any, label: str) -> list[tuple[float, float]]:
    if not isinstance(found, list) or not 3 <= len(found) <= MOST_POINTS:
        raise AirfoilRefused(f"the {label} surface is not 3 to {MOST_POINTS} points")
    points = []
    for point in found:
        if not isinstance(point, list) or len(point) != 2 or not all(
                isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in point):
            raise AirfoilRefused(f"a point of the {label} surface is not [x, z] as two numbers")
        points.append((float(point[0]), float(point[1])))
    return points


def read_airfoil(found: Any) -> dict[str, Any]:
    """An entry as its file states it, read strictly (not yet proved: `proof` does that); refused with an `AirfoilRefused` that says why."""
    entry = _keys(found, "the airfoil", KEYS)
    if entry["schema"] != SCHEMA:
        raise AirfoilRefused(f"the airfoil is {entry['schema']!r}, not {SCHEMA}")
    if not isinstance(entry["id"], str) or not ID.fullmatch(entry["id"]) or len(entry["id"]) > 60:
        raise AirfoilRefused(f"the airfoil's id {entry['id']!r} is not lower-case words and digits joined by hyphens")
    for key, most in (("name", 80), ("means", 400), ("check", 800)):
        if not isinstance(entry[key], str) or not entry[key].strip() or len(entry[key]) > most:
            raise AirfoilRefused(f"the airfoil's {key} is not text of at most {most} characters")
    words = entry["words"]
    if not isinstance(words, list) or not 1 <= len(words) <= 16 or not all(isinstance(w, str) and WORD.fullmatch(w) for w in words) \
            or len(set(words)) != len(words):
        raise AirfoilRefused("the airfoil's words are not 1 to 16 different names in lower-case words and digits")
    if entry["family"] not in FAMILIES:
        raise AirfoilRefused(f"the airfoil's family {entry['family']!r} is not one of {', '.join(FAMILIES)}")
    if entry["rights"] not in RIGHTS:
        raise AirfoilRefused(f"the airfoil's rights {entry['rights']!r} is not one of {', '.join(RIGHTS)}: no other class goes on the shelf")
    source = _keys(entry["source"], "the airfoil's source", SOURCE_KEYS)
    if not isinstance(source["report"], str) or not source["report"].strip():
        raise AirfoilRefused("the airfoil's source names no report")
    if (entry["naca"] is None) == (entry["points"] is None):
        raise AirfoilRefused("an airfoil is drawn from its NACA four-digit `naca` or from its `points`, one of the two")
    if entry["naca"] is not None:
        digits = entry["naca"]
        if entry["family"] != "naca4" or not isinstance(digits, str) or not NACA4.fullmatch(digits) or digits[2:] == "00" \
                or (digits[0] == "0") != (digits[1] == "0"):
            raise AirfoilRefused(f"`naca` is the four digits of a NACA four-digit airfoil our formula draws, not {digits!r}")
        if source["drawn_by"] is None:
            raise AirfoilRefused("an airfoil drawn from its digits says what draws it")
    else:
        points = _keys(entry["points"], "the airfoil's points", ("upper", "lower"))
        _surface(points["upper"], "upper"), _surface(points["lower"], "lower")
        if source["table"] is None or source["page"] is None:
            raise AirfoilRefused("an airfoil given by its points names the table and the page they were taken from")
    thickness = _keys(entry["thickness"], "the airfoil's thickness", ("ratio", "at"))
    camber = _keys(entry["camber"], "the airfoil's camber", ("ratio", "at"))
    if not _ratio(thickness["ratio"], "the thickness") or _ratio(thickness["at"], "the thickness's place") is None:
        raise AirfoilRefused("the airfoil's largest thickness and its place are not given")
    if _ratio(camber["ratio"], "the camber") and _ratio(camber["at"], "the camber's place", empty=True) is None:
        raise AirfoilRefused("a cambered airfoil says where its largest camber is")
    if not camber["ratio"] and camber["at"] is not None:
        raise AirfoilRefused("a symmetric airfoil has no place of largest camber")
    _ratio(entry["trailing_edge"], "the trailing edge's thickness")
    return entry


def points(entry: dict[str, Any]) -> dict[str, list[list[float]]]:
    """The entry's outline as points {upper, lower}, each [x, z] in fractions of the chord from the nose point (0, z0) to x 1: as stored,
    or drawn from its NACA digits at `STATIONS` cosine-spaced places on each surface."""
    if entry["points"] is not None:
        return {"upper": [list(p) for p in entry["points"]["upper"]], "lower": [list(p) for p in entry["points"]["lower"]]}
    airfoil = naca4(entry["naca"])
    places = [(1 - math.cos(math.pi * i / (STATIONS - 1))) / 2 for i in range(STATIONS)]
    heights = [airfoil.surface_heights(x) for x in places]
    return {"upper": [[x, upper] for x, (upper, _) in zip(places, heights)],
            "lower": [[x, lower] for x, (_, lower) in zip(places, heights)]}


def _cubic(through: list[list[float]], x: float) -> float:
    """The height at x of the cubic through four points (Lagrange): where a smooth surface's point should lie, from two neighbours on
    each side, so a coarse but smooth table passes and a mistyped ordinate does not."""
    total = 0.0
    for j, (xj, zj) in enumerate(through):
        term = zj
        for k, (xk, _) in enumerate(through):
            if k != j:
                term *= (x - xk) / (xj - xk)
        total += term
    return total


def _at(surface: list[list[float]], x: float) -> float:
    for (x0, z0), (x1, z1) in zip(surface, surface[1:]):
        if x0 <= x <= x1:
            return z0 if x1 == x0 else z0 + (z1 - z0) * (x - x0) / (x1 - x0)
    raise AirfoilRefused(f"x {x} is outside the surface")


def measured(outline: dict[str, list[list[float]]], samples: int = 2000) -> dict[str, Any]:
    """What an outline is, measured on it: its largest thickness and camber (half the sum of the two surfaces' heights) and their places,
    the camber where the entry says it is largest, and its open trailing edge, as fractions of the chord."""
    xs = [i / samples for i in range(samples + 1)]
    pairs = [(_at(outline["upper"], x), _at(outline["lower"], x)) for x in xs]
    thick = [u - l for u, l in pairs]
    mid = [(u + l) / 2 for u, l in pairs]
    i = max(range(len(xs)), key=lambda k: thick[k])
    j = max(range(len(xs)), key=lambda k: abs(mid[k]))
    return {"thickness": thick[i], "thickness_at": xs[i], "camber": abs(mid[j]), "camber_at": xs[j], "trailing_edge": thick[-1],
            "mid": lambda x: (_at(outline["upper"], x) + _at(outline["lower"], x)) / 2}


def proof(entry: dict[str, Any]) -> dict[str, Any]:
    """The entry proved the airfoil its name says, or refused: x increasing on each surface from one nose point to x 1, no crossing,
    thickness and camber as the entry states them (within `NAME_TOLERANCE` of the chord, their places within `PLACE_TOLERANCE`), the
    trailing edge as stated, smooth past `SMOOTH_FROM`. Answers what was measured."""
    outline = points(entry)
    upper, lower = outline["upper"], outline["lower"]
    for label, surface in (("upper", upper), ("lower", lower)):
        xs = [x for x, _ in surface]
        if any(b <= a for a, b in zip(xs, xs[1:])):
            raise AirfoilRefused(f"{entry['id']}: the {label} surface's x does not increase from the nose to the tail")
        if xs[0] != 0 or xs[-1] != 1:
            raise AirfoilRefused(f"{entry['id']}: the {label} surface does not run from x 0 to x 1")
        for i in range(2, len(surface) - 2):
            x, z = surface[i]
            if x >= SMOOTH_FROM and abs(z - _cubic(surface[i - 2:i] + surface[i + 1:i + 3], x)) > KINK:
                raise AirfoilRefused(f"{entry['id']}: the {label} surface kinks at x {x:g}: a point off the curve through its neighbours")
    if upper[0] != lower[0]:
        raise AirfoilRefused(f"{entry['id']}: the two surfaces do not start from one nose point")
    seen = measured(outline)
    xs = sorted({x for x, _ in upper} | {x for x, _ in lower})
    if any(_at(upper, x) < _at(lower, x) for x in xs if 0 < x <= 1):
        raise AirfoilRefused(f"{entry['id']}: the surfaces cross")
    stated_t, stated_c = entry["thickness"], entry["camber"]
    if abs(seen["thickness"] - stated_t["ratio"]) > NAME_TOLERANCE or abs(seen["thickness_at"] - stated_t["at"]) > PLACE_TOLERANCE:
        raise AirfoilRefused(f"{entry['id']}: largest thickness {seen['thickness']:.4f} at {seen['thickness_at']:.3f}, "
                             f"not {stated_t['ratio']:g} at {stated_t['at']:g}")
    if abs(seen["camber"] - stated_c["ratio"]) > NAME_TOLERANCE:
        raise AirfoilRefused(f"{entry['id']}: largest camber {seen['camber']:.4f}, not {stated_c['ratio']:g}")
    # the camber at its stated place, not where the mean line peaks: on a flat-topped mean line that place is not defined to 1 %
    if stated_c["at"] is not None and abs(seen["mid"](stated_c["at"]) - stated_c["ratio"]) > NAME_TOLERANCE:
        raise AirfoilRefused(f"{entry['id']}: the camber at {stated_c['at']:g} of the chord is {seen['mid'](stated_c['at']):.4f}, "
                             f"not {stated_c['ratio']:g}")
    if abs(seen["trailing_edge"] - entry["trailing_edge"]) > NAME_TOLERANCE / 10:
        raise AirfoilRefused(f"{entry['id']}: trailing edge {seen['trailing_edge']:.5f} thick, not {entry['trailing_edge']:g}")
    if entry["naca"] is not None:
        m, p, t = int(entry["naca"][0]) / 100, int(entry["naca"][1]) / 10, int(entry["naca"][2:]) / 100
        if (stated_t["ratio"], stated_c["ratio"], stated_c["at"] or 0) != (t, m, p):
            raise AirfoilRefused(f"{entry['id']}: the thickness and camber stated are not the ones its digits {entry['naca']} give")
    return {key: value for key, value in seen.items() if key != "mid"}


@cache
def shelf() -> tuple[dict[str, Any], ...]:
    """Every entry of the shelf, read and proved once per process, in its files' order; a file's name is its entry's id."""
    found = []
    for path in sorted(SHELF.glob("*.json")):
        try:
            entry = read_airfoil(json.loads(path.read_text(encoding="utf-8")))
            proof(entry)
        except AirfoilRefused as exc:
            raise AirfoilRefused(f"library/airfoils/{path.name}: {exc}") from exc
        if path.stem != entry["id"]:
            raise AirfoilRefused(f"library/airfoils/{path.name} holds the airfoil {entry['id']}; a file is named for its entry")
        found.append(entry)
    return tuple(found)


def _plain(text: str) -> str:
    return re.sub(r"[\s_-]+", " ", text.strip().lower())


def by_name(name: str) -> dict[str, Any] | None:
    """The entry an airfoil's name says ("NACA 2412", "naca-2412", "naca2412", "2412"), or None when the shelf does not hold it: then the
    agent says so and asks for the coordinates, never draws a guess."""
    if not isinstance(name, str):
        return None
    asked = _plain(name)
    squeezed = asked.replace(" ", "")
    for entry in shelf():
        names = {_plain(entry["id"]), _plain(entry["name"]), *(_plain(word) for word in entry["words"])}
        if asked in names or squeezed in {n.replace(" ", "") for n in names}:
            return entry
    return None
