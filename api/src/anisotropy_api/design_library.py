"""The design library (ADR-0214): kinds of part described so the agents can start from one.

A design says what a part is called (`called`, the names an engineer gives such a part) and what it is (`words`), for the find, the kind our part reader names it (`kind`, a `part_roles` kind), its named sizes
(each with what it sizes, its value, its unit and where the value came from), the recipe that draws it (`anisotropy.drawn-part.v2`, the
one part description every stream builds against, or none), the usual setup (`model`: none for a design of our own until an agent's own
words can be cited for it; for a design drawn from a published example, `EXAMPLE_SOURCE`, the example's own setup in our form on the
recipe's drawing, the file it is cited from, the example's result and ours beside it, read strictly by `_example_model`), the STEP file it was read from when it has one, and what our reader reads from its drawing (`reads_as`: the kind, each wall's two
sizes and the count of holes), which the find compares a customer's part map with.

Two shelves, one shape:

- Ours (and later the public sources'): reviewed files in the repository, `library/designs/<id>.json` (`SCHEMA`), read strictly here once
  per process and written into the `designs` and `design_sizes` tables when the API starts (`write_ours`), so the library can be read
  there as rows. Every signed-in person sees them. Every one is drawn by the recipe's own drawer and read back by our reader in a test.
- A customer's: kept in the table alone, under its owner and the project it came from (ADR-0214 amendment 1, the private shelf), seen
  by its owner and no one else, consent or not. It is written when an engineer closes the model's job as verified and read only while
  that job stays closed (amendment 2, ADR-0222): a model merely solved is on no shelf.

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

from . import rebuilt_part
from .records import CUSTOMER_SOURCE, DESIGN_SOURCES, SIZE_CAME_FROM, DesignRow, DesignSizeRow, fetch_owners_design, owners_designs, write_our_designs

SCHEMA = "anisotropy.design.v1"
RECIPE_SCHEMA = "anisotropy.drawn-part.v2"
REPO = Path(__file__).resolve().parents[3]
OURS = REPO / "library" / "designs"
# The kinds our part reader names a part (`fea/src/anisotropy_fea/part_roles.py`, `_kind`); `api/tests/test_design_library.py` holds
# the two equal, so a kind the reader cannot name is never a design's.
KINDS = ("I beam", "angle", "bent strip", "bent tube", "block", "box beam", "closed box", "curved panel", "parts that touch", "pinned joint",
         "plate", "shell", "stepped plate", "stiffened panel", "tube", "walls", "wing")
OUR_SOURCES = tuple(source for source in DESIGN_SOURCES if source != CUSTOMER_SOURCE)
# A design drawn from a published example (the CalculiX examples, MIT): its `model` is that example's setup, cited, with the result its
# deck gives and ours, kept in the file as the setup's proof and never answered (`view` answers the setup and where it is cited from).
EXAMPLE_SOURCE = "calculix-examples"
EXAMPLE_MODEL_KEYS = ("setup", "cites", "theirs", "ours")
SETUP_SCHEMA = "anisotropy.part-setup.v1"  # the part's setup (`fea/src/anisotropy_fea/part_setup.py`), checked on the drawing in a test
VALUE_NAME = re.compile(r"[a-z][a-z0-9_]*")
ANSWERED_MODEL_KEYS = ("setup", "cites")  # what `view` answers of an example's model: its proof stays in the file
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


FILL_WITHIN = 0.15  # two flat walls whose outlines fill their bounding rectangles this differently are not one shape at other sizes


def wall_fill(wall: dict[str, Any]) -> float | None:
    """How much of its bounding rectangle a flat wall's outline fills, its holes filled in: 1 for a rectangle, 0.75 for an L of
    `l-shaped-plate`'s proportions, about 0.6 for an airfoil rib. Unchanged when the wall is scaled, so it tells an outline's shape
    whatever its sizes; None for a curved wall, or when the map does not give the wall's area or a hole's diameter."""
    try:
        if (wall.get("shape") or {}).get("is") != "flat":
            return None
        a, b = (float(v) for v in wall["size_mm"])
        holes = wall.get("holes") or []
        area = float(wall["area_mm2"]) + sum(math.pi * float(hole["diameter_mm"]) ** 2 / 4 for hole in holes)
    except (TypeError, KeyError, ValueError, AttributeError):
        return None
    return round(area / (a * b), 2) if a > 0 and b > 0 and math.isfinite(area) else None


def _reads_as(found: Any, kind: str) -> dict[str, Any]:
    if isinstance(found, dict) and "fills" in found:  # each wall's outline fill, as `wall_fill` reads it, in the walls' order
        reads = _keys(found, "reads_as", ("kind", "walls", "holes", "fills"))
    else:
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
    if "fills" not in reads:
        return {"kind": kind, "walls": sizes, "holes": holes}
    fills = reads["fills"]
    if not isinstance(fills, list) or len(fills) != len(sizes) or not all(
            fill is None or (not isinstance(fill, bool) and isinstance(fill, (int, float)) and 0 < fill <= 1.5) for fill in fills):
        raise DesignRefused("reads_as fills are not one outline fill (or null) for each wall")
    return {"kind": kind, "walls": sizes, "holes": holes, "fills": fills}


def _values(found: Any, what: str) -> dict[str, float]:
    if not isinstance(found, dict) or not found:
        raise DesignRefused(f"{what} are not named numbers")
    for name, value in found.items():
        if not isinstance(name, str) or not VALUE_NAME.fullmatch(name):
            raise DesignRefused(f"{what} name a value {name!r} that is not lower-case words joined by underscores")
        _finite(value, f"{what}' {name}")
    return found


def _example_model(found: Any) -> dict[str, Any]:
    """A published example's model (`EXAMPLE_SOURCE`), read strictly: its setup (a part setup, `SETUP_SCHEMA`, whose places are the
    recipe's drawing's: a test checks it with the part's own setup check), the file and step of the example it is cited from, the
    solver and values the example's deck gives (`theirs`), and ours with what solved them."""
    model = _keys(found, "the example's model", EXAMPLE_MODEL_KEYS)
    if not isinstance(model["setup"], dict) or model["setup"].get("schema") != SETUP_SCHEMA:
        raise DesignRefused(f"the example's setup is not a part setup ({SETUP_SCHEMA})")
    _text(model["cites"], "what the example's model cites", 600)
    theirs = _keys(model["theirs"], "the example's own result", ("solver", "values"))
    _text(theirs["solver"], "the solver of the example's own result", 200)
    _values(theirs["values"], "the example's own values")
    mine = _keys(model["ours"], "our result", ("values", "solved_by"))
    _values(mine["values"], "our values")
    _text(mine["solved_by"], "what solved our result", 300)
    if missing := sorted(set(mine["values"]) - set(theirs["values"])):
        raise DesignRefused(f"our values name {', '.join(missing)}, which the example's own values do not")
    return model


def _values(found: Any, what: str) -> dict[str, float]:
    if not isinstance(found, dict) or not found:
        raise DesignRefused(f"{what} are not named numbers")
    for name, value in found.items():
        if not isinstance(name, str) or not VALUE_NAME.fullmatch(name):
            raise DesignRefused(f"{what} name a value {name!r} that is not lower-case words joined by underscores")
        _finite(value, f"{what}' {name}")
    return found


def _example_model(found: Any) -> dict[str, Any]:
    """A published example's model (`EXAMPLE_SOURCE`), read strictly: its setup (a part setup, `SETUP_SCHEMA`, whose places are the
    recipe's drawing's: a test checks it with the part's own setup check), the file and step of the example it is cited from, the
    solver and values the example's deck gives (`theirs`), and ours with what solved them."""
    model = _keys(found, "the example's model", EXAMPLE_MODEL_KEYS)
    if not isinstance(model["setup"], dict) or model["setup"].get("schema") != SETUP_SCHEMA:
        raise DesignRefused(f"the example's setup is not a part setup ({SETUP_SCHEMA})")
    _text(model["cites"], "what the example's model cites", 600)
    theirs = _keys(model["theirs"], "the example's own result", ("solver", "values"))
    _text(theirs["solver"], "the solver of the example's own result", 200)
    _values(theirs["values"], "the example's own values")
    mine = _keys(model["ours"], "our result", ("values", "solved_by"))
    _values(mine["values"], "our values")
    _text(mine["solved_by"], "what solved our result", 300)
    if missing := sorted(set(mine["values"]) - set(theirs["values"])):
        raise DesignRefused(f"our values name {', '.join(missing)}, which the example's own values do not")
    return model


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
    if design["source"] == EXAMPLE_SOURCE:
        _example_model(design["model"])
    if design["step"] is not None and (not isinstance(design["step"], str) or not design["step"].endswith(".step")):
        raise DesignRefused("the design's STEP file is not named as a .step file")
    called = design["called"]
    fewest = 1 if ours else 0  # a customer's design may have no name of its own: it is found by its words and its map
    if not isinstance(called, list) or not fewest <= len(called) <= MOST_CALLED or not all(isinstance(c, str) and CALLED.fullmatch(c) for c in called) \
            or len(set(called)) != len(called):
        raise DesignRefused(f"what the design is called is not {fewest} to {MOST_CALLED} different names in lower-case words")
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
    is one), and whose it is. A published example's model is answered as its setup and what it cites: the example's result and ours are
    its proof in the file, never a number for a page or an agent to give."""
    shown = {key: design[key] for key in ("id", "name", "called", "kind", "words", "recipe", "sizes", "model", "source", "licence", "reads_as")}
    if design["source"] == EXAMPLE_SOURCE and isinstance(design["model"], dict):
        shown["model"] = {key: design["model"][key] for key in ANSWERED_MODEL_KEYS}  # the example's result and ours stay in the file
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


# ----------------------------------------------------------------------------- a customer's closed job kept on their shelf (amendments 1 and 2)

CUSTOMER_LICENCE = "yours: kept for you alone, shared with no one unless you say yes"
MODEL_SOURCES = ("said", "file", "agent", "rule")  # where a model's value came from (schemas.MODEL_SOURCES), as a size's came_from


def _map_kind(part_map: Any) -> str | None:
    if not isinstance(part_map, dict):
        return None
    kind = part_map.get("kind")
    kind = kind.get("is") if isinstance(kind, dict) else kind
    return kind if kind in KINDS else None


def _map_reads(part_map: dict[str, Any], kind: str) -> dict[str, Any] | None:
    walls = part_map.get("walls")
    try:
        sizes = [[float(a), float(b)] for a, b in (wall["size_mm"] for wall in walls)]
        holes = sum(len(wall.get("holes") or []) for wall in walls)
    except (TypeError, KeyError, ValueError):
        return None
    if not sizes or not all(math.isfinite(v) for pair in sizes for v in pair):
        return None
    return {"kind": kind, "walls": sizes, "holes": holes, "fills": [wall_fill(wall) for wall in walls]}


def _started_from(model: dict[str, Any]) -> tuple[dict[str, Any] | None, dict[str, str]]:
    """The design of ours a model was started from (its `design` {id, sizes}, ADR-0215), and where each named size came from, by name,
    as the model's `sources` say it under the size's own name: said, file, agent or rule; a size they do not name is the agent's."""
    stated = model.get("design")
    base = _ours_by_id().get(stated.get("id")) if isinstance(stated, dict) and isinstance(stated.get("id"), str) else None
    sources = model.get("sources") if isinstance(model.get("sources"), dict) else {}
    came = {name: entry["source"] for name, entry in sources.items()
            if isinstance(name, str) and SIZE_NAME.fullmatch(name) and isinstance(entry, dict) and entry.get("source") in MODEL_SOURCES}
    return base, came


def kept_design(project_id: uuid.UUID, name: str, model: Any) -> dict[str, Any] | None:
    """A model project's finished model as a design of its owner's (`SCHEMA`, source `customer-job`), read as strictly as ours: None
    when the model is not finished (no done solve) or its part is not one our reader names. Written onto the shelf only when the
    model's job is closed as verified (`case_records.close`, `records.close_case`), never when it is merely saved. Its id is the project's; its sizes and
    recipe are the description the part was drawn from (`anisotropy.drawn-part.v2`), each size's role from the design of ours it was
    started from and where it came from as the model says (`agent` when it does not say); a part read from a file keeps its map's
    reading alone. The setup and where each value came from go in `model`, with the job it was solved by; the part's map does not."""
    if not isinstance(model, dict) or not isinstance(model.get("solve"), dict) or not isinstance(model["solve"].get("job"), str):
        return None
    kind = _map_kind(model.get("part_map"))
    reads = _map_reads(model["part_map"], kind) if kind is not None else None
    if reads is None:
        return None
    base, came = _started_from(model)
    roles = {size["name"]: size["role"] for size in base["sizes"]} if base is not None else {}
    stated = model.get("design")
    rebuilt = isinstance(stated, dict) and stated.get("id") == rebuilt_part.REBUILT_DESIGN  # its sizes said from their names (ADR-0226)
    drawn = model.get("drawn")
    recipe = drawn if isinstance(drawn, dict) and drawn.get("schema") == RECIPE_SCHEMA and isinstance(drawn.get("sizes"), dict) else None
    sizes = [] if recipe is None else [
        {"name": size, "role": roles.get(size, rebuilt_part.size_role(size, recipe["sizes"]) if rebuilt else size.rsplit("_", 1)[0].replace("_", " ")), "value": value,
         "unit": next((unit for ending, unit in UNIT_OF.items() if isinstance(size, str) and size.endswith(ending)), None),
         "came_from": came.get(size, "agent")} for size, value in recipe["sizes"].items()]
    title = name.strip()[:120] if isinstance(name, str) and name.strip() else f"Your {kind}"
    words = f"{title}: your {kind}, kept from your finished model." + (f" Started from our {base['name'].lower()}." if base is not None else "")
    found = {"schema": SCHEMA, "id": str(project_id), "name": title, "called": list(base["called"]) if base is not None else [], "kind": kind,
             "words": words, "source": CUSTOMER_SOURCE, "licence": CUSTOMER_LICENCE, "sizes": sizes, "recipe": recipe,
             "model": {"setup": model.get("setup"), "sources": model.get("sources") or {}, "solved_by": model["solve"]["job"],
                       "started_from": base["id"] if base is not None else None},
             "step": f"models/{project_id}/part.step" if isinstance(model.get("file"), dict) else None, "reads_as": reads}
    try:
        return read_design(found, ours=False)
    except DesignRefused:  # a description this library cannot hold as a recipe: the model is kept by its map's reading alone
        pass
    try:
        return read_design({**found, "sizes": [], "recipe": None}, ours=False)
    except DesignRefused:
        return None

