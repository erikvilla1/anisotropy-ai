"""What the software chooses for a coupon or a plate where its setup leaves a row blank, worked out as the run will choose it, so that a
plan's card gives each with its number (ADR-0251 amendment 1). The run's own choices are made in the fea package
(`tension_input.complete_tension`, `complete_plate`), whose packages are not the server's: the rules are written again here, and
`tests/test_run_lists_coupon.py` holds every number to that module's.

    chosen({"test": "plate", "length": "250", "width": "25", ...})   # {"element_size": 2.1, "G13": 4688.43, "G23": 2987.73}

Pure: it reads the form's rows and the library, and changes nothing."""

from __future__ import annotations

import math
import re
from typing import Any

from anisotropy_engine.library import library_material

from . import planner, setup_tools

D3039 = "ASTM D3039/D3039M-17"
# ASTM D3039 Table 2 by the laminate's class: its words, and the width, length and tab length in mm and in inches (None: the table gives none)
CLASSES = {"0-ud": ("0° unidirectional", (15.0, 250.0, 56.0), (0.5, 10.0, 2.25)),
           "90-ud": ("90° unidirectional", (25.0, 175.0, 25.0), (1.0, 7.0, 1.0)),
           "balanced": ("balanced and symmetric", (25.0, 250.0, None), (1.0, 10.0, None))}
SIZE_ROWS = ("width", "length", "tab_length")
GRIP_MM, TRAVEL_MM, GAUGE_MM, ELEMENT_MM = 56.0, 1.0, 25.0, 2.0
ROWS_ACROSS, ROWS_ALONG = 8, 30  # a bending coupon's elements across its width and along its span, at least
ROUND_THE_HOLE, RINGS = 32, 6  # the mesh round an open hole, where the coupon's screen sends none
PLATE_LONG, PLATE_SHORT, PLATE_MOST = 50, 12, 20_000  # a plate's elements along its longer side, across its shorter, and at most
STRENGTHS = ("own_F1t", "own_F1c", "own_F2t", "own_F2c", "own_F6")
CRITERIA = ("maximum stress", "Tsai-Hill")  # what "all" judges; Tsai-Wu joins them where its interaction term is given


def _number(value: Any) -> float | None:
    try:
        number = float(str(value).replace(",", "."))
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) and number > 0 else None


def length_in(mm: float, units: str) -> float:
    """A length chosen in mm, in the setup's units: to six figures in another system."""
    if units == "mm-MPa":
        return mm
    return float(f"{mm / (25.4 if units.startswith('in') else 1000):.6g}")


def _stress_in(mpa: float, units: str) -> float:
    if units == "mm-MPa":
        return mpa
    pascals = mpa * 1e6
    return float(f"{pascals / {'m-Pa': 1.0, 'in-psi': 6894.757293168361, 'in-ksi': 6894757.293168361}[units]:.6g}")


def material_of(form: dict[str, str]) -> Any:
    """The library material of a setup, or None for the engineer's own ply or a name the check will refuse."""
    try:
        return library_material(form["library"]) if form.get("library") else None
    except (ValueError, KeyError):
        return None


def angles_of(form: dict[str, str]) -> list[float] | None:
    """Every ply's angle, bottom first, both halves of a symmetric stack, each in (-90, 90]; None where a row is no number."""
    try:
        angles = [float(form[key]) for key in setup_tools._ply_keys() if key in form]
    except ValueError:
        return None
    angles += angles[::-1] if form.get("symmetric", "").lower() in ("yes", "true") else []
    return [90.0 - (90.0 - a) % 180.0 for a in angles]


def d3039_class(form: dict[str, str]) -> str | None:
    """The Table 2 class of a setup's laminate, or None where it is in none of them."""
    angles, material = angles_of(form), material_of(form)
    if not angles:
        return None
    if material is None or (material.architecture or "").lower().startswith("unidirectional"):
        if all(abs(a) < 1e-9 for a in angles):
            return "0-ud"
        if all(abs(a - 90.0) < 1e-9 for a in angles):
            return "90-ud"
    off_axis = [round(a, 9) for a in angles if abs(a) > 1e-9 and abs(a - 90.0) > 1e-9]
    alike = all(abs(a - b) < 1e-9 for a, b in zip(angles, reversed(angles)))
    return "balanced" if alike and all(off_axis.count(a) == off_axis.count(-a) for a in off_axis) else None


def _plate_element(length: float | None, width: float | None) -> float | None:
    if length is None or width is None:
        return None
    long, short = max(length, width), min(length, width)
    return float(f"{max(min(long / PLATE_LONG, short / PLATE_SHORT), math.sqrt(long * short / PLATE_MOST)):.2g}")


def chosen(form: dict[str, str]) -> dict[str, Any]:
    """The rows the run chooses of a setup sent as the coupon and plate workspace sends it (never one with every test offered, which must state
    each row), in the setup's own units: only rows that say how the part is made, loaded, meshed or judged. A row the setup gives is not in it."""
    units = setup_tools.units_of(form)
    test = form.get("test") or setup_tools.DOGBONE_TEST
    plate, bending = test == setup_tools.plate_test(), test == planner.BENDING_TEST
    length, width, span = (_number(form.get(key)) for key in ("length", "width", "span"))
    out: dict[str, Any] = {}
    if not plate and not bending:
        if test == setup_tools.DOGBONE_TEST:
            out["standard"] = D3039
            if (form.get("standard") or D3039).lower() == D3039.lower() and (named := d3039_class(form)):
                sizes = CLASSES[named][2 if units.startswith("in") else 1]
                for key, size in zip(SIZE_ROWS, sizes):
                    out[key] = length_in(GRIP_MM, units) if size is None else size if units.startswith("in") else length_in(size, units)
        out["strain_length"] = length_in(GAUGE_MM, units)
    if not plate:
        if "value" not in form:
            out["value"] = length_in(TRAVEL_MM, units)
        if bending:
            if length and span and length >= span:
                out["overhang"] = float(f"{(length - span) / 2:.6g}")
            most = [length_in(ELEMENT_MM, units), *([width / ROWS_ACROSS] if width else []), *([span / ROWS_ALONG] if span else [])]
            out["element_size"] = float(f"{min(most):.3g}")
        else:
            out["element_size"] = length_in(ELEMENT_MM, units)
    elif (size := _plate_element(length, width)) is not None:
        out["element_size"] = size
    material = material_of(form)
    if material is not None:
        tape = (material.architecture or "").lower().startswith("unidirectional")
        g12, g23 = material.lamina.G12 / 1e6, (material.lamina.E2 / 3 if tape else material.lamina.G12) / 1e6
        out |= {"G13": _stress_in(round(g12, 2), units), "G23": _stress_in(round(g23, 2), units)}
    elif own := _number(form.get("own_G12")):
        out |= {"G13": own, "G23": own}
    given = {key for key, text in form.items() if text and not left_to_the_run(key, text, plate, units)}
    return {key: value for key, value in out.items() if key not in given}


def left_to_the_run(key: str, text: str, plate: bool, units: str) -> bool:
    """Whether the workspace leaves a row it holds to the run: a coupon's element size and overhang while they are the blank form's."""
    if plate or key not in planner.LEFT_AT_DEFAULT:
        return False
    f = setup_tools._field(key) or {}
    default = (f.get("defaults") or {}).get(units, f.get("default"))
    return default is not None and re.fullmatch(r"[-+\d.eE]+", text) is not None and float(text) == float(default)


def criteria_of(form: dict[str, str], plate: bool) -> list[str]:
    """The failure criteria a run judges a setup by, in words; none where the ply comes without all five strengths."""
    material = material_of(form)
    if material is None and not all(form.get(key) for key in STRENGTHS) or material is not None and material.lamina.strengths is None:
        return []
    picked = form.get("criteria", "all").lower() if plate else "all"  # the coupon's screen sends no criterion
    if picked == "none":
        return []
    if picked != "all":
        return [next((c for c in (*CRITERIA, "Tsai-Wu") if c.lower() == picked), picked)]
    return [*CRITERIA, *(["Tsai-Wu"] if plate and form.get("f12_star") else [])]
