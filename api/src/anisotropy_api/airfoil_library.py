"""The airfoil shelf (ADR-0218): named airfoil outlines the agents find by name ("NACA 2412", "naca-2412", "2412") or by
the one search, each a reviewed file in `library/airfoils/` (`anisotropy.airfoil.v1`).

An airfoil is an outline, not a design: a design (a flat wing rib, a wing) names one. An entry is either NACA four-digit `naca`
digits, drawn by our own code from the series' formulas (NACA Report 460; the engine's `naca4`), or `points` {upper, lower}, each
surface's [x, z] in fractions of the chord from one nose point at x 0 to the trailing edge at x 1, as a public table states them. Either
way it resolves to points before a sheet's outline is written, so the part description's contract does not change.

Every entry is proved before it is served (`proof`): x increases on both surfaces from one nose point, the surfaces never cross, the
largest thickness and camber are the ones the name gives within 0.1 % of the chord, the open trailing edge is the one stated, and the
surfaces are smooth past 5 % of the chord (each point on the cubic through its four neighbours), so a mistyped ordinate fails a test rather than draws a wrong part.
A file of this public repository is Public domain alone, so the files are the public shelf and there is no table for them. A customer's
own airfoil stays with their model and never comes here.

The private store (ADR-0218 amendment 1, migration 0032): an airfoil whose coordinates a publisher lets anyone download but which we may
not host again ("Open publisher data": the UIUC Airfoil Coordinates Database's NACA and Eppler sections) is kept in the private
repository, loaded into the `airfoils` table by `load` (scripts/load-airfoils.py, run by that repository's own workflow) and read back by
`stored`, every entry proved again as it is read. The agents find a stored entry as they find a shelf file, by its name (`by_name`) or by
the one search (`keep_level` hands the store to `theory`); nothing serves the store whole.
"""

from __future__ import annotations

import datetime as dt
import json
import math
import re
import time
from functools import cache
from pathlib import Path
from typing import Any

from anisotropy_engine.wing import naca4
from sqlalchemy import Engine
from sqlalchemy.exc import SQLAlchemyError

from . import records, theory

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
PUBLIC_RIGHTS = "Public domain"  # the one class a file of this public repository may have: a copy of it is ours to publish
STORE_REFRESH_S = 600  # how often a process asks whether the private store changed (one cheap digest), at most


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
        if entry["rights"] != PUBLIC_RIGHTS:
            raise AirfoilRefused(f"library/airfoils/{path.name} is {entry['rights']}: this public repository holds Public domain airfoils "
                                 "alone, and any other is kept in the private store (ADR-0218 amendment 1)")
        found.append(entry)
    return tuple(found)


def _names(entry: dict[str, Any]) -> set[str]:
    """Every name an entry answers to, squeezed as `by_name` compares them."""
    return {_plain(name).replace(" ", "") for name in (entry["id"], entry["name"], *entry["words"])}


def checked(found: list[Any], *, beside: tuple[dict[str, Any], ...] = ()) -> list[dict[str, Any]]:
    """Entries for the private store, each read and proved, none with the id of an entry `beside` it (the public shelf) and no two
    answering to one name; refused whole with every reason, so a load is all or nothing."""
    faults: list[str] = []
    entries: list[dict[str, Any]] = []
    for item in found:
        label = item.get("id") if isinstance(item, dict) else None
        try:
            entry = read_airfoil(item)
            proof(entry)
            entries.append(entry)
        except AirfoilRefused as exc:
            faults.append(f"{label!r}: {exc}")
    ids = [entry["id"] for entry in entries]
    for airfoil_id in sorted({i for i in ids if ids.count(i) > 1} | (set(ids) & {entry["id"] for entry in beside})):
        faults.append(f"{airfoil_id!r}: the id of another airfoil, here or on the public shelf")
    taken: dict[str, str] = {}
    for entry in (*beside, *entries):
        for name in sorted(_names(entry)):
            if name in taken and taken[name] != entry["id"]:
                faults.append(f"{entry['id']!r}: answers to {name!r}, as {taken[name]} does")
            taken.setdefault(name, entry["id"])
    if faults:
        raise AirfoilRefused(f"{len(faults)} airfoil(s) refused: " + "; ".join(faults))
    return entries


def load(engine: Engine, found: list[Any], now: dt.datetime) -> dict[str, int]:
    """The private store made the entries found (the private repository's files), all proved or none written: a load that found nothing
    is refused, as it can only be a wrong folder. Answers how many were added, changed, the same and removed."""
    if not found:
        raise AirfoilRefused("no airfoils were found to load: the store is left as it is")
    counts = records.write_airfoils(engine, checked(found, beside=shelf()), now)
    _store.update(at=-math.inf)  # this process reads the store again at its next search
    return counts


_store: dict[str, Any] = {"at": -math.inf, "digest": None, "entries": ()}


def stored(engine: Engine | None) -> tuple[dict[str, Any], ...]:
    """The private store's entries, each proved as it is read (one that no longer proves is left out and said in the log), read again
    when the store's digest changed, asked at most every `STORE_REFRESH_S`; none without a database. A database that cannot be read
    keeps what was read before."""
    if engine is None:
        return ()
    now = time.monotonic()
    if now - _store["at"] < STORE_REFRESH_S:
        return _store["entries"]
    _store["at"] = now
    try:
        digest = records.airfoils_digest(engine)
        if digest == _store["digest"]:
            return _store["entries"]
        rows = records.stored_airfoils(engine)
    except SQLAlchemyError as exc:
        print(f"the airfoil store could not be read, so the shelf answers without it: {str(exc).splitlines()[0]}", flush=True)
        return _store["entries"]
    ours = {entry["id"] for entry in shelf()}
    entries = []
    for row in rows:
        try:
            entry = read_airfoil(row)
            proof(entry)
        except AirfoilRefused as exc:
            print(f"the airfoil store's {row.get('id')!r} is not served: {exc}", flush=True)
            continue
        if entry["id"] not in ours:
            entries.append(entry)
    _store.update(digest=digest, entries=tuple(entries))
    return _store["entries"]


def held(engine: Engine | None = None) -> tuple[dict[str, Any], ...]:
    """Every airfoil the agents may draw: the public shelf's, then the private store's."""
    return shelf() + stored(engine)


def keep_level(engine: Engine | None) -> None:
    """The one search holds the private store as it is now (at most `STORE_REFRESH_S` old)."""
    theory.hold_stored_airfoils(stored(engine))


def _plain(text: str) -> str:
    return re.sub(r"[\s_-]+", " ", text.strip().lower())


def by_name(name: str, engine: Engine | None = None) -> dict[str, Any] | None:
    """The entry an airfoil's name says ("NACA 2412", "naca-2412", "naca2412", "2412"), on the public shelf or, with a database, in the
    private store; None when neither holds it: then the agent says so and asks for the coordinates, never draws a guess."""
    if not isinstance(name, str):
        return None
    squeezed = _plain(name).replace(" ", "")
    for entry in held(engine):
        if squeezed in _names(entry):
            return entry
    return None
