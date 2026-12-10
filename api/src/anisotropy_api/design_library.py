"""The design library (ADR-0214): kinds of part described so the agents can start from one.

A design says what a part is called (`called`, the names an engineer gives such a part) and what it is (`words`), for the find, the kind our part reader names it (`kind`, a `part_roles` kind), its named sizes
(each with what it sizes, its value, its unit and where the value came from), the recipe that draws it (`anisotropy.drawn-part.v2`, the
one part description every stream builds against, or none), the usual setup (`model`, none until an agent's own words can be cited for
it), the STEP file it was read from when it has one, and what our reader reads from its drawing (`reads_as`: the kind, each wall's two
sizes and the count of holes), which the find compares a customer's part map with.

Two shelves, one shape:

- Ours (and later the public sources'): reviewed files in the repository, `library/designs/<id>.json` (`SCHEMA`), read strictly here once
  per process and written into the `designs` and `design_sizes` tables when the API starts (`write_ours`), so the library can be read
  there as rows. Every signed-in person sees them. Every one is drawn by the recipe's own drawer and read back by our reader in a test.
- A customer's: kept in the table alone, under its owner and the project it came from (ADR-0214 amendment, the private shelf), seen by
  its owner and no one else, consent or not.

Nothing here computes a result, draws a part or reads a file of a customer's. A design is a starting recipe: once used, the model made from
it is an ordinary model (ADR-0206). A description is read strictly (ADR-0003): an unknown key, a size the recipe does not use or names
differently, a reference to a size not named, a number that is not finite or a kind our reader does not name is refused, saying which.
"""

from __future__ import annotations

import json
import math
import re
import uuid
from functools import cache
from pathlib import Path
from typing import Any

from sqlalchemy import Engine

from .records import (CUSTOMER_SOURCE, DESIGN_SOURCES, SIZE_CAME_FROM, DesignRow, DesignSizeRow, fetch_owners_design, owners_designs,
                      write_our_designs)

SCHEMA = "anisotropy.design.v1"
RECIPE_SCHEMA = "anisotropy.drawn-part.v2"
REPO = Path(__file__).resolve().parents[3]
OURS = REPO / "library" / "designs"
# The kinds our part reader names a part (`fea/src/anisotropy_fea/part_roles.py`, `_kind`); `api/tests/test_design_library.py` holds
# the two equal, so a kind the reader cannot name is never a design's.
KINDS = ("angle", "bent strip", "block", "box beam", "closed box", "curved panel", "parts that touch", "pinned joint", "plate", "shell",
         "stepped plate", "stiffened panel", "tube", "walls", "wing")
OUR_SOURCES = tuple(source for source in DESIGN_SOURCES if source != CUSTOMER_SOURCE)
# A size's unit is its name's ending, as the part description reads it (BUILD-BRIEF, contract details of 2026-12-10)
UNIT_OF = {"_mm": "mm", "_count": "count", "_degrees": "degrees"}
OUR_ID = re.compile(r"[a-z][a-z0-9]*(-[a-z0-9]+)*")
SIZE_NAME = re.compile(r"[a-z][a-z0-9_]*_(mm|count|degrees)")
MOST_ID = 80
MOST_SIZES = 64
MOST_WORDS = 2000
MOST_CALLED = 16
CALLED = re.compile(r"[a-z0-9]+([ -][a-z0-9]+)*")
KEYS = ("schema", "id", "name", "called", "kind", "words", "source", "licence", "sizes", "recipe", "model", "step", "reads_as")
SIZE_KEYS = ("name", "role", "value", "unit", "came_from")
REFERENCE_KEYS = ("size", "times", "plus")


class DesignRefused(ValueError):
    """A design that cannot be read: what it states is missing, unknown or not what its recipe uses. Said in plain words."""


def _keys(found: Any, what: str, required: tuple[str, ...]) -> dict[str, Any]:
    if not isinstance(found, dict):
        raise DesignRefused(f"{what} is not an object")
    unknown = sorted(set(found) - set(required))
    missing = [key for key in required if key not in found]
    if unknown:
        raise DesignRefused(f"{what} has keys a design does not hold: {', '.join(unknown)}")
    if missing:
        raise DesignRefused(f"{what} lacks {', '.join(missing)}")
    return found


def _text(value: Any, what: str, most: int) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > most:
        raise DesignRefused(f"{what} is not words of 1 to {most} characters")
    return value


def _finite(value: Any, what: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise DesignRefused(f"{what} is not a finite number")
    return float(value)


def _size(found: Any, n: int) -> dict[str, Any]:
    size = _keys(found, f"size {n + 1}", SIZE_KEYS)
    name = size["name"]
    if not isinstance(name, str) or not SIZE_NAME.fullmatch(name):
        raise DesignRefused(f"size {n + 1}'s name {name!r} is not lower-case words ending in _mm, _count or _degrees")
    unit = next(unit for ending, unit in UNIT_OF.items() if name.endswith(ending))
    if size["unit"] != unit:
        raise DesignRefused(f"{name} is in {unit}, not {size['unit']!r}")
    value = _finite(size["value"], name)
    if unit == "count" and (value != int(value) or value < 1):
        raise DesignRefused(f"{name} is a count, a whole number of 1 or more, not {value:g}")
    if size["came_from"] not in SIZE_CAME_FROM:
        raise DesignRefused(f"{name} came from {size['came_from']!r}, not one of {', '.join(SIZE_CAME_FROM)}")
    return {"name": name, "role": _text(size["role"], f"{name}'s role", 300), "value": int(value) if unit == "count" else value,
            "unit": unit, "came_from": size["came_from"]}


def references(found: Any) -> list[str]:
    """Every size a recipe's moves name, in order, through references {"size", "times", "plus"} nested to any depth."""
    named: list[str] = []
    if isinstance(found, dict):
        if "size" in found:
            unknown = sorted(set(found) - set(REFERENCE_KEYS))
            if unknown or not isinstance(found["size"], str):
                raise DesignRefused(f"a reference to a size holds {', '.join(unknown) or 'a name that is not words'}")
            if "times" in found:
                _finite(found["times"], f"the times of {found['size']}")
            if "plus" in found and not isinstance(found["plus"], dict):
                _finite(found["plus"], f"the plus of {found['size']}")
            named.append(found["size"])
            named.extend(references(found.get("plus")))
            return named
        for value in found.values():
            named.extend(references(value))
    elif isinstance(found, list):
        for value in found:
            named.extend(references(value))
    elif isinstance(found, float) and not math.isfinite(found):
        raise DesignRefused("a recipe's number is not finite")
    return named


def _recipe(found: Any, sizes: list[dict[str, Any]]) -> dict[str, Any]:
    recipe = _keys(found, "the recipe", ("schema", "sizes", "moves"))
    if recipe["schema"] != RECIPE_SCHEMA:
        raise DesignRefused(f"the recipe is {recipe['schema']!r}, not {RECIPE_SCHEMA}")
    stated = {size["name"]: size["value"] for size in sizes}
    if not isinstance(recipe["sizes"], dict) or recipe["sizes"] != stated:
        raise DesignRefused("the recipe's sizes are not the design's named sizes with their values")
    moves = recipe["moves"]
    if not isinstance(moves, list) or not moves or not all(isinstance(move, dict) and isinstance(move.get("id"), str) for move in moves):
        raise DesignRefused("the recipe's moves are not a list of moves, each with its id")
    named = references(moves)
    if unknown := sorted(set(named) - set(stated)):
        raise DesignRefused(f"the recipe uses sizes the design does not name: {', '.join(unknown)}")
    if unused := [name for name in stated if name not in named]:
        raise DesignRefused(f"the design names sizes its recipe never uses: {', '.join(unused)}")
    return recipe


def _reads_as(found: Any, kind: str) -> dict[str, Any]:
    reads = _keys(found, "reads_as", ("kind", "walls", "holes"))
    if reads["kind"] != kind:
        raise DesignRefused(f"the design is a {kind} but its drawing reads as a {reads['kind']}")
    walls = reads["walls"]
    if not isinstance(walls, list) or not walls or not all(isinstance(wall, list) and len(wall) == 2 for wall in walls):
        raise DesignRefused("reads_as walls are not each wall's two sizes")
    sizes = [[_finite(a, "a wall's size"), _finite(b, "a wall's size")] for a, b in walls]
    holes = reads["holes"]
    if isinstance(holes, bool) or not isinstance(holes, int) or holes < 0:
        raise DesignRefused("reads_as holes is not a count of holes")
    return {"kind": kind, "walls": sizes, "holes": holes}


def read_design(found: Any, *, ours: bool = True) -> dict[str, Any]:
    """A design as a file (`SCHEMA`) states it, read strictly; refused with a `DesignRefused` that says why. Our own ids are lower-case
    words and hyphens; a customer's is the id it was kept under."""
    design = _keys(found, "the design", KEYS)
    if design["schema"] != SCHEMA:
        raise DesignRefused(f"the design is {design['schema']!r}, not {SCHEMA}")
    design_id = design["id"]
    if not isinstance(design_id, str) or len(design_id) > MOST_ID or (ours and (not OUR_ID.fullmatch(design_id) or _uuid(design_id))):
        raise DesignRefused(f"the design's id {design_id!r} is not lower-case words joined by hyphens, of at most {MOST_ID} characters")
    if design["kind"] not in KINDS:
        raise DesignRefused(f"the design's kind {design['kind']!r} is not one our part reader names ({', '.join(KINDS)})")
    sources = OUR_SOURCES if ours else (CUSTOMER_SOURCE,)
    if design["source"] not in sources:
        raise DesignRefused(f"the design's source {design['source']!r} is not one of {', '.join(sources)}")
    if not isinstance(design["sizes"], list) or len(design["sizes"]) > MOST_SIZES:
        raise DesignRefused(f"the design's sizes are not a list of at most {MOST_SIZES}")
    sizes = [_size(size, n) for n, size in enumerate(design["sizes"])]
    if len({size["name"] for size in sizes}) != len(sizes):
        raise DesignRefused("the design names one size twice")
    recipe = None if design["recipe"] is None else _recipe(design["recipe"], sizes)
    if recipe is None and sizes:
        raise DesignRefused("a design with no recipe names no sizes: nothing would draw them")
    if design["model"] is not None and not isinstance(design["model"], dict):
        raise DesignRefused("the design's usual setup is not an object")
    if design["step"] is not None and (not isinstance(design["step"], str) or not design["step"].endswith(".step")):
        raise DesignRefused("the design's STEP file is not named as a .step file")
    called = design["called"]
    if not isinstance(called, list) or not 1 <= len(called) <= MOST_CALLED or not all(isinstance(c, str) and CALLED.fullmatch(c) for c in called) \
            or len(set(called)) != len(called):
        raise DesignRefused(f"what the design is called is not 1 to {MOST_CALLED} different names in lower-case words")
    reads_as = None if design["reads_as"] is None else _reads_as(design["reads_as"], design["kind"])
    if recipe is not None and reads_as is None:
        raise DesignRefused("a design with a recipe says what its drawing reads as")
    return {"id": design_id, "name": _text(design["name"], "the design's name", 120), "called": called, "kind": design["kind"],
            "words": _text(design["words"], "the design's words", MOST_WORDS), "source": design["source"],
            "licence": _text(design["licence"], "the design's licence", 300), "sizes": sizes, "recipe": recipe, "model": design["model"],
            "step": design["step"], "reads_as": reads_as}


def _uuid(text: str) -> bool:
    try:
        uuid.UUID(text)
    except ValueError:
        return False
    return True


@cache
def ours() -> tuple[dict[str, Any], ...]:
    """Our designs, read once per process from `library/designs/`, by id; a file's name is its design's id."""
    found = []
    for path in sorted(OURS.glob("*.json")):
        try:
            design = read_design(json.loads(path.read_text(encoding="utf-8")))
        except DesignRefused as exc:
            raise DesignRefused(f"library/designs/{path.name}: {exc}") from exc
        if path.stem != design["id"]:
            raise DesignRefused(f"library/designs/{path.name} holds the design {design['id']}; a file is named for its design")
        found.append(design)
    return tuple(found)


def _ours_by_id() -> dict[str, dict[str, Any]]:
    return {design["id"]: design for design in ours()}


def _from_rows(row: DesignRow, sizes: list[DesignSizeRow]) -> dict[str, Any]:
    return {"id": row.id, "name": row.name, "called": list(row.called), "kind": row.kind, "words": row.words, "source": row.source, "licence": row.licence,
            "sizes": [{"name": s.name, "role": s.role, "value": int(s.value) if s.unit == "count" else s.value, "unit": s.unit,
                       "came_from": s.came_from} for s in sizes],
            "recipe": row.recipe, "model": row.model, "step": row.step, "reads_as": row.reads_as}


def view(design: dict[str, Any], *, yours: bool = False) -> dict[str, Any]:
    """A design as it is answered: every key of its file but the STEP file's path, which is ours to keep (`has_step` says whether there
    is one), and whose it is."""
    shown = {key: design[key] for key in ("id", "name", "called", "kind", "words", "recipe", "sizes", "model", "source", "licence", "reads_as")}
    return {**shown, "has_step": design["step"] is not None, "yours": yours}


def design(design_id: str, *, engine: Engine | None = None, actor: str = "", user_email: str | None = None) -> dict[str, Any] | None:
    """One design by its id as `view` answers it: ours to everyone, a customer's to its owner alone (with `engine`, the run records'
    database); None for an id unknown or not theirs, alike."""
    found = _ours_by_id().get(design_id)
    if found is not None:
        return view(found)
    if engine is None or not isinstance(design_id, str) or not _uuid(design_id):
        return None
    kept = fetch_owners_design(engine, design_id, actor=actor, user_email=user_email)
    return None if kept is None else view(_from_rows(*kept), yours=True)


def designs(*, engine: Engine | None = None, actor: str = "", user_email: str | None = None) -> list[dict[str, Any]]:
    """Every design the requester may see: ours in id order, then their own, the last changed first (with `engine`)."""
    found = [view(design) for design in ours()]
    if engine is not None:
        found.extend(view(_from_rows(row, sizes), yours=True) for row, sizes in owners_designs(engine, actor=actor, user_email=user_email))
    return found


def write_ours(engine: Engine, now) -> tuple[int, int]:
    """Our designs written into the tables as the repository's files state them (`records.write_our_designs`): (written, removed)."""
    return write_our_designs(engine, list(ours()), now)
