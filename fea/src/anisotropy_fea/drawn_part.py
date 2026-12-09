"""A part stated in sizes, drawn as the file the part flow reads (ADR-0206).

A customer who brings no file states the shape in words: a panel so long and so wide, a hole of this diameter there. Such a part enters
the product as any other does: as a STEP file read into a part map (`part_map.read_part`, ADR-0167). This module is the one way from
the sizes to that file, so a part from words and a part from a file are one kind of thing afterwards: the same map, the same setup
(`part_setup`), the same solve. Nothing here knows a test, a standard or a kind of analysis.

The description (`SCHEMA`) holds sizes alone, in millimetres:

    {"schema": "anisotropy.drawn-part.v1",
     "panel": {"length_mm": 300, "width_mm": 60},
     "holes": [{"diameter_mm": 10, "at_mm": [30, 150]}]}

- `panel`: a flat rectangle. Axes as the product's plate (`coupon_shape`): x across the width from 0, y along the length from 0, and
  the surface at z = 0. It is drawn as a shell model is, one surface at the wall's mid-thickness with no thickness: the layup gives
  one (ADR-0167 amendment 1), and plies, material, supports and loads are the setup's.
- `holes`: none, or up to `MOST_HOLES` round holes, each by its diameter and its centre `at_mm`, [across the width, along the length]
  from the corner at the origin. A hole lies wholly inside the panel and apart from every other hole, by `SMALLEST_MM` at least: one
  that reaches an edge is a notch and two that meet are a slot, and neither is a round hole.

Nothing is defaulted (ADR-0003): a hole states where it is, and what reads "at the centre" in an engineer's sentence is worked out by
whoever reads the sentence, never here. A description is read strictly (`read_drawn_part`): a key this version does not know, a number
that is not finite, a size under `SMALLEST_MM` or past `LARGEST_MM` is refused with a `DrawnPartRefused` that says which, in plain
words with the sizes in millimetres and never a path, a module or the kernel's own message.

The shape is built in Gmsh's OpenCASCADE kernel (`draw_part`), the kernel that reads it back, and is checked before any file is
written: one surface, in the panel's box, of the panel's area less its holes'. The checks are the kernel's arithmetic against the
description's, so a description the kernel builds as another shape writes no file.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .wing_shape import ShapeError, _gmsh, _quiet

SCHEMA = "anisotropy.drawn-part.v1"
SMALLEST_MM = 1e-3  # a size under a micrometre is not drawn, as `coupon_shape.SMALLEST_MM`
LARGEST_MM = 1e6  # a kilometre: past any part, and far inside what the kernel's tolerances hold
MOST_HOLES = 64
BOX_TOLERANCE_MM = 1e-6
AREA_SHARE = 1e-9  # the built surface's area agrees with the description's to this share of the panel's


class DrawnPartRefused(ShapeError):
    """The description cannot be drawn: what it states is missing, is not a size, or is not a shape this version draws."""


@dataclass(frozen=True)
class Hole:
    diameter_mm: float
    x_mm: float  # across the width
    y_mm: float  # along the length


@dataclass(frozen=True)
class DrawnPart:
    """A description read and found drawable: a flat panel and its round holes, in millimetres."""

    length_mm: float
    width_mm: float
    holes: tuple[Hole, ...] = ()

    @property
    def area_mm2(self) -> float:
        return self.length_mm * self.width_mm - sum(math.pi * hole.diameter_mm**2 / 4 for hole in self.holes)

    def stated(self) -> dict[str, Any]:
        """The description as it is kept: every size as read, in the schema's own keys."""
        return {"schema": SCHEMA, "panel": {"length_mm": self.length_mm, "width_mm": self.width_mm},
                "holes": [{"diameter_mm": hole.diameter_mm, "at_mm": [hole.x_mm, hole.y_mm]} for hole in self.holes]}


def _mm(value: float) -> str:
    return f"{value:.6g} mm"


def _keys(found: Any, what: str, required: tuple[str, ...], optional: tuple[str, ...] = ()) -> dict[str, Any]:
    if not isinstance(found, dict):
        raise DrawnPartRefused(f"{what} is not stated as its sizes by name")
    unknown = sorted(str(key) for key in found if key not in required + optional)
    if unknown:
        raise DrawnPartRefused(f"{what} states {', '.join(unknown)}, which a drawn part does not have")
    missing = [key for key in required if key not in found]
    if missing:
        raise DrawnPartRefused(f"{what} does not state {', '.join(missing)}")
    return found


def _number(value: Any, what: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise DrawnPartRefused(f"{what} is not a number")
    return float(value)


def _size(value: Any, what: str) -> float:
    size = _number(value, what)
    if size < SMALLEST_MM:
        raise DrawnPartRefused(f"{what} is {_mm(size)}; the smallest size drawn is {_mm(SMALLEST_MM)}")
    if size > LARGEST_MM:
        raise DrawnPartRefused(f"{what} is {_mm(size)}; the largest size drawn is {_mm(LARGEST_MM)}")
    return size


def read_drawn_part(description: Any) -> DrawnPart:
    """The description read strictly into a part that can be drawn; `DrawnPartRefused` says the first thing that stops it."""
    found = _keys(description, "The part", ("schema", "panel"), ("holes",))
    if found["schema"] != SCHEMA:
        raise DrawnPartRefused(f"The part is not stated as {SCHEMA}")
    panel = _keys(found["panel"], "The panel", ("length_mm", "width_mm"))
    length = _size(panel["length_mm"], "The panel's length")
    width = _size(panel["width_mm"], "The panel's width")
    listed = found.get("holes", [])
    if not isinstance(listed, list):
        raise DrawnPartRefused("The holes are not stated as a list")
    if len(listed) > MOST_HOLES:
        raise DrawnPartRefused(f"The part states {len(listed)} holes; at most {MOST_HOLES} are drawn")
    holes: list[Hole] = []
    for n, entry in enumerate(listed, start=1):
        name = "The hole" if len(listed) == 1 else f"Hole {n}"
        hole = _keys(entry, name, ("diameter_mm", "at_mm"))
        diameter = _size(hole["diameter_mm"], f"{name}'s diameter")
        at = hole["at_mm"]
        if not isinstance(at, list) or len(at) != 2:
            raise DrawnPartRefused(f"{name}'s centre is not stated as two distances: across the width and along the length")
        x, y = _number(at[0], f"{name}'s place across the width"), _number(at[1], f"{name}'s place along the length")
        clear = min(x, width - x, y, length - y) - diameter / 2
        if clear < SMALLEST_MM:
            raise DrawnPartRefused(
                f"{name}, {_mm(diameter)} across at {_mm(x)} across the width and {_mm(y)} along the length, does not lie inside the "
                f"panel, {_mm(width)} wide and {_mm(length)} long: a round hole is drawn clear of every edge")
        for m, other in enumerate(holes, start=1):
            if math.hypot(x - other.x_mm, y - other.y_mm) - (diameter + other.diameter_mm) / 2 < SMALLEST_MM:
                raise DrawnPartRefused(f"Holes {m} and {n} meet: round holes are drawn apart from each other")
        holes.append(Hole(diameter, x, y))
    return DrawnPart(length, width, tuple(holes))


def draw_part(part: DrawnPart, step_path: Path | str) -> Path:
    """The part's surface written as a STEP file in millimetres at `step_path`. The built surface is checked against the description
    first; a shape the kernel cannot build, or builds as another, raises `ShapeError` and leaves no file."""
    step_path = Path(step_path)
    if step_path.suffix.lower() not in (".step", ".stp"):
        raise ShapeError("A STEP file's name ends in .step or .stp")
    gmsh = _gmsh()
    owned = not gmsh.isInitialized()
    if owned:
        gmsh.initialize()
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.option.setNumber("General.Verbosity", 0)
        gmsh.model.add("drawn part")
        occ = gmsh.model.occ
        try:
            panel = occ.addRectangle(0.0, 0.0, 0.0, part.width_mm, part.length_mm)
            if part.holes:
                disks = [(2, occ.addDisk(hole.x_mm, hole.y_mm, 0.0, hole.diameter_mm / 2, hole.diameter_mm / 2)) for hole in part.holes]
                occ.cut([(2, panel)], disks)
            occ.synchronize()
            surfaces = gmsh.model.getEntities(2)
            if len(surfaces) != 1:
                raise ShapeError("The part was not built as one surface")
            tag = surfaces[0][1]
            box = occ.getBoundingBox(2, tag)
            area = occ.getMass(2, tag)
        except ShapeError:
            raise
        except Exception as exc:  # the kernel's own failure (its message names its internals): a plain refusal, the cause chained for the log
            raise ShapeError("The part cannot be drawn from these sizes: the geometry kernel could not build it") from exc
        expected = (0.0, 0.0, 0.0, part.width_mm, part.length_mm, 0.0)
        if any(abs(a - b) > BOX_TOLERANCE_MM + 1e-9 * max(part.length_mm, part.width_mm) for a, b in zip(box, expected)):
            raise ShapeError("The surface built does not have the panel's length and width")
        if abs(area - part.area_mm2) > AREA_SHARE * part.length_mm * part.width_mm:
            raise ShapeError("The surface built does not have the area of the panel less its holes")
        try:
            with _quiet():  # OpenCASCADE's STEP writer prints its transfer statistics to the terminal
                gmsh.write(str(step_path))
        except Exception as exc:
            step_path.unlink(missing_ok=True)
            raise ShapeError("The part was built, and its STEP file could not be written") from exc
    finally:
        if owned:
            gmsh.finalize()
        else:
            gmsh.model.remove()
    return step_path
