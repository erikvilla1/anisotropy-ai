"""A bolted joint or a bolted patch, stated by the engineer and worked by hand (ADR-0236): the load each bolt carries, the load each
way of failing needs, which comes first, and the layout beside the published design rules. Tension only, one side of a splice at a time.

    units = "mm-MPa"                 # or "SI", "US", "psi": the systems of units.py
    shear = "single"                 # or "double": the bolts pass through one outer plate, or through two with the inner one between them
    kind = "patch" (optional)        # the inner member is a skin with a hole in it and the outer one the patch over the hole; "joint" if left out
    [members.inner]  thickness, and optional: modulus, tension_strength, bearing_strength, shear_strength, concentration, material, name
    [members.outer]  the same; in double shear these are each outer plate's, and there are two of them
                     # the load comes in through the inner member and leaves through the outer; `concentration` is a net-section stress
                     # concentration of the engineer's own for that member; material "metal" or "composite" picks the design rules' limits
    [bolt]    diameter, and optional: hole_diameter, modulus, shear_strength, stiffness (one bolt's, load per slip), name, and, once another
              bolt is put in place of the first, holes ("kept" | "new" | "open") and hole_other, the hole not taken (`_holes`)
                     # and `edge_distance`, from its own last holes' centres to its own end, where the plates' differ; the layout's holds for both
    [layout]  pitch       # hole centre to hole centre across the load
              width       # the joint's whole width, which a total force acts on
              edge_distance, side_distance  # a hole's centre to the plate's end along the load, and to its side; both optional
    [patch]   hole_diameter (optional)  # the hole a patch covers: it sets the patch's length and its drawing, not its strength
              # a metal whose bearing strength is not stated bears at its tension strength, which is on the safe side, and the answer says so
    [[rows]]  spacing (to the next row, along the load), bolts (how many across the width); the first row is the one the load reaches first
              # in the inner member. A patch's rows are those on one side of its hole; the other side is its mirror image
    [applied] load        # per unit width of the whole joint, tension
              force       # or a total force, which stays as it is when the joint is given another width
              strip       # the width that force was given with, where nobody has said whether that is the joint's or a strip of it (`force_unclear`)
              on          # "half" where the engineer counts loads on one half of a symmetric joint in double shear: the answer then leads with them
    [safety]  factor      # 1 or more: the factor of safety the joint must keep on its load. The load and every stress stay those of the load as it is
              # stated; the margin with the factor, and whether it is kept, are given beside the margin without it (amendment 7)
    worked_from   # how a strength or the width was worked, by its path, where the message gives another number; change_said: true where the message
                  # speaks of a change of strength. The answer names both (amendment 14); no number turns on them
    [stiffness]     method: whole_joint (when not stated) or half_joint (when not stated and the loads are counted on half); constants: bolted_metal, riveted_metal, bolted_composite
                    held: the point the stiffness matrix is reduced by, last_outer (when not stated) or first_inner
    [concentration] method: end_distance (when not stated) or width_only; relief: 0 to 1, a composite's share of the elastic excess that stays

The load. A strip of the joint is worked: the whole width where the bolts across it are counted, one pitch otherwise. In one row the
bolts share the load equally. In several, every bolt is a spring and each member is a bar between the rows, so the shares follow from
the members' and the bolts' stiffness: E t B / spacing for a member, and for a bolt Huth's formula

    C = ((ti + to) / 2d)^a (b/n) (1/(ti Ei) + 1/(n to Eo) + 1/(2 ti Eb) + 1/(2 n to Eb)),   n planes of shear, K = 1/C

on the whole joint, with the inner plate's whole thickness, which is the reading that agrees with the bolt loads NACA measured
(TN 1051). In double shear the half-joint method, the same formula on half the inner plate and one outer plate, is worked beside it.

The same springs and bars written as a matrix over every plate at every row, with one of its points held, are `stiffness_matrix`.

Failing. The load per width at which each check reaches its strength, at every row: a bolt's shear over its planes, a hole's bearing on
the bolt's diameter, the net section between the holes with the elastic stress concentration Kte on the whole force the member carries
there, and, where a member's in-plane shear strength is stated, the shear-out of the material behind the hole. The lowest is the
joint's: the first bolt or hole to fail is taken as the end of it, and no load is moved to the other bolts by yielding.

    Kte = 2 + (w/d - 1) - 1.5 (w/d - 1)/(w/d + 1) T,   T = 1.5 - 0.5 w/e below e = w, 1 from there      NASA CR-144899, eqs. (1), (2)
    Kte = w/d + d/w                                                                                  the width alone
    Ktc = 1 + C (Kte - 1)                                                                            a composite's, C as `relief`

with the hole's diameter for d. A strength that is not stated is never assumed: its check is left out and named in `not_checked`, and in `unchecked` with
the strength under which it comes first. The failure load is then the most the joint can carry, not what it carries (`at_most`), unless
what is left out is shear-out at a layout that keeps it from coming first (`_shear_out_kept`).
"""

import copy
import math

import numpy as np

from .another_material import left_behind
from .bolted_across import Across, settle
from .joint import FORCE_UNITS, MissingValues, _name, _number, _table, _tidy
from .units import INCH, UNIT_SYSTEMS, to_si, units_of

SHEARS = ("single", "double")
KINDS = ("joint", "patch")
SIDES = ("inner", "outer")
MATERIALS = ("metal", "composite")
METHODS = ("whole_joint", "half_joint")  # the first is the one that leads where none is stated
EQUAL = "equal"  # every bolt taken to carry the same, where the engineer says so: no stiffness is then needed
METHOD_WORDS = {"whole_joint": "Huth's formula on the whole joint", "half_joint": "the half-joint method"}
HUTH = {"bolted_metal": (2 / 3, 3.0), "riveted_metal": (2 / 5, 2.2), "bolted_composite": (2 / 3, 4.2)}  # a and b of Huth's formula
CONSTANT_WORDS = {"bolted_metal": "bolted metal plates", "riveted_metal": "riveted metal plates", "bolted_composite": "bolted carbon/epoxy plates"}
HELD = ("last_outer", "first_inner")  # the point the joint's stiffness matrix is reduced by: where the load leaves, or where it comes in
HALVES = ("whole", "half")
WIDTH_IS = ("joint", "strip", "unclear")  # what the width a force is given with is: the whole joint's, or that of each strip of it
MATRIX_ROWS = 8  # the matrix is written out up to so many rows of bolts
CONCENTRATIONS = ("end_distance", "width_only")
AVERAGE = "none"  # the net section at its average stress, with no concentration, where the engineer asks for that
CONCENTRATION_WORDS = {"end_distance": "NASA CR-144899's formula, from the hole's diameter, the width for each bolt and the distance to the plate's end",
                       "width_only": "W/d + d/W"}

HOLES = ("kept", "new", "open")  # another bolt in a joint that has its holes: in those holes, in new ones with the same clearance, or not said which

MEMBER_KEYS = {"thickness": "length", "modulus": "modulus", "tension_strength": "stress", "bearing_strength": "stress", "shear_strength": "stress",
               "concentration": "ratio", "edge_distance": "length", "material": MATERIALS, "name": None}
BOLT_KEYS = {"diameter": "length", "hole_diameter": "length", "modulus": "modulus", "shear_strength": "stress", "stiffness": "N", "name": None, "holes": HOLES, "hole_other": "length"}
LAYOUT_KEYS = {"pitch": "length", "width": "length", "edge_distance": "length", "side_distance": "length"}
WIDTH_FROM = ("kept", "spacing")  # a width nobody stated, held where the bolts changed (`_width_held`): the one the joint had, or one spacing for its one bolt
STRENGTHS = ("tension_strength", "bearing_strength", "shear_strength")
# `worked_from`: how a strength or the width was worked where no number of the message is it, by its path, in words; `change_said`: the message speaks of
# a change of strength (ADR-0236 amendment 14). Neither moves a number: the answer names what it stands on.
PATCH_KEYS = {"hole_diameter": "length"}
ROW_KEYS = {"spacing": "length", "bolts": "count", "share": "share", "bolt_load": "force"}  # the row's share of the load, or the load on each of its bolts, where it is known
STIFFNESS_KEYS = {"method": (*METHODS, EQUAL), "constants": tuple(HUTH), "held": HELD}
CONCENTRATION_KEYS = {"method": (*CONCENTRATIONS, AVERAGE), "relief": "share"}
TOP_KEYS = {"units", "shear", "kind", "members", "bolt", "layout", "patch", "rows", "applied", "safety", "stiffness", "concentration", "worked_from", "change_said"}
SAFETY_KEYS = {"factor": "ratio"}
KEPT_CLOSE = 1e-8  # a size is given to ten digits, and carries the load it was found for
MOST_FACTOR = 20.0  # above any factor of safety in use: one stated above it is a percentage, or another number
MAX_ROWS = 20
FORCES = {"N/m": (1.0, "N"), "N/mm": (1.0, "N"), "lb/in": (FORCE_UNITS["lb"], "lb")}  # the force beside each unit of load, in N
SUM_CLOSE = 0.02  # how near one the shares of the rows are to add up, as numbers rounded by hand
MAX_ACROSS = 200


def _choice(value: object, name: str, allowed: tuple[str, ...]) -> str:
    if value not in allowed:
        raise ValueError(f"{name} is one of {', '.join(allowed)}, got {value!r}")
    return value


def _count(value: object, name: str, most: int) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != int(value) or not 1 <= value <= most:
        raise ValueError(f"{name} is a whole number from 1 to {most}, got {value!r}")
    return int(value)


def _factor(value: object) -> float:
    number = _number(value, "The factor of safety")
    if number < 1:
        raise ValueError(f"A factor of safety is 1 or more, got {number:g}")
    if number > MOST_FACTOR:
        raise MissingValues(f"A factor of safety of {number:g} is not usable", [f"the factor of safety as a number ({number:g} is not one in use: 150 % is 1.5)"])
    return number


def keeps(ratio: float, factor: float = 1.0) -> bool:
    """Whether a failure load that is `ratio` times the load stated keeps the factor of safety: one kept exactly is."""
    return ratio >= factor * (1 - KEPT_CLOSE)


def huth_stiffness(inner: float, outer: float, diameter: float, inner_modulus: float, outer_modulus: float, bolt_modulus: float, planes: int, constants: str) -> float:
    """One bolt's stiffness, the load it carries for each unit the two members slip, by Huth's formula: thicknesses in m, moduli in Pa."""
    a, b = HUTH[constants]
    flexibility = ((inner + outer) / (2 * diameter)) ** a * (b / planes) * (
        1 / (inner * inner_modulus) + 1 / (planes * outer * outer_modulus) + 1 / (2 * inner * bolt_modulus) + 1 / (2 * planes * outer * bolt_modulus))
    return 1 / flexibility


def loaded_hole_concentration(width: float, hole: float, end: float | None, method: str = CONCENTRATIONS[0]) -> float:
    """The elastic stress concentration on the net section of a strip loaded by a bolt in its hole: the peak over the average on width - hole."""
    ratio = width / hole
    if method == "width_only":
        return ratio + 1 / ratio
    if end is None:
        raise ValueError("The stress concentration needs the distance from the hole's centre to the plate's end")
    theta = 1.0 if end >= width else 1.5 - 0.5 * width / end
    return 2 + (ratio - 1) - 1.5 * (ratio - 1) / (ratio + 1) * theta


def spring_loads(inner: list[float], outer: list[float], bolts: list[float]) -> tuple[list[float], list[float], list[float]]:
    """The share of a unit load each row carries, and each member's movement along the pull at each row: the inner member is pulled at the
    first row, the outer one held at the last. `inner` and `outer` are the members' stiffness between the rows, `bolts` each row's.

    Between two rows the inner member stretches by the force still in it and the outer one by the force already passed to it, so
    slip(r) - slip(r+1) = left/inner - passed/outer, with slip = share/bolt. Those lines and the shares' sum, which is 1, give them."""
    count = len(bolts)
    lines, totals = np.zeros((count, count)), np.zeros(count)
    for row in range(count - 1):
        lines[row, : row + 1] = 1 / inner[row] + 1 / outer[row]
        lines[row, row] += 1 / bolts[row]
        lines[row, row + 1] -= 1 / bolts[row + 1]
        totals[row] = 1 / inner[row]
        scale = np.abs(lines[row]).max()
        lines[row] /= scale
        totals[row] /= scale
    lines[-1], totals[-1] = 1.0, 1.0
    shares = [float(share) for share in np.linalg.solve(lines, totals)]
    moved = [0.0] * count
    for row in range(count - 2, -1, -1):
        moved[row] = moved[row + 1] + sum(shares[: row + 1]) / outer[row]
    return shares, [at + share / bolt for at, share, bolt in zip(moved, shares, bolts)], moved


def stiffness_matrix(inner: list[float], outer: list[float], bolts: list[float], held: str = HELD[0]) -> tuple[list[tuple[str, int]], np.ndarray, list[float]]:
    """The joint as springs and bars over its points, the inner and the outer member at every row: the points that are free to move, in order
    along the load, the stiffness matrix on them with the `held` point's row and column taken out, and their movements along the load for a
    unit load that comes in at the inner member's first row and leaves at the outer member's last. Movements are positive the way the joint
    stretches, away from the held point."""
    count = len(bolts)
    places = {(side, row): 2 * row + (side == "outer") for row in range(count) for side in SIDES}
    whole = np.zeros((2 * count, 2 * count))

    def spring(one: tuple[str, int], other: tuple[str, int], stiffness: float) -> None:
        a, b = places[one], places[other]
        whole[a, a] += stiffness
        whole[b, b] += stiffness
        whole[a, b] -= stiffness
        whole[b, a] -= stiffness

    for row in range(count - 1):
        spring(("inner", row), ("inner", row + 1), inner[row])
        spring(("outer", row), ("outer", row + 1), outer[row])
    for row in range(count):
        spring(("inner", row), ("outer", row), bolts[row])
    fixed, pulled = (("inner", 0), ("outer", count - 1)) if held == "first_inner" else (("outer", count - 1), ("inner", 0))
    free = [place for place in places if place != fixed]
    kept = [places[place] for place in free]
    reduced = whole[np.ix_(kept, kept)]
    load = np.array([1.0 if place == pulled else 0.0 for place in free])
    return [(side, row + 1) for side, row in free], reduced, [float(value) for value in np.linalg.solve(reduced, load)]


class Bolted:
    """A bolted joint or patch read from its table, in SI. A ValueError says what is wrong with it; `MissingValues` what it lacks."""

    def __init__(self, data: dict):
        self.data = data
        _table(data, "The bolted joint", TOP_KEYS, {"units"})
        if data["units"] not in UNIT_SYSTEMS:
            raise ValueError(f"The units are one of {', '.join(UNIT_SYSTEMS)}, got {data['units']!r}")
        missing = bolted_missing(data)
        self.settled = Across() if missing else _across(data)
        data = data if missing else across_filled(data)
        if missing:
            raise MissingValues(f"The {'patch' if data.get('kind') == 'patch' else 'joint'} is missing: {'; '.join(missing)}", missing)
        self.units = data["units"]
        self.system = UNIT_SYSTEMS[self.units]
        self.kind = _choice(data.get("kind", KINDS[0]), "The kind", KINDS)
        self.shear_stated = "shear" in data  # nothing worked turns on it where it is not (`bolted_missing`)
        self.shear = _choice(data.get("shear", SHEARS[0]), "The bolts' shear", SHEARS)
        self.planes = 2 if self.shear == "double" else 1
        self.members = {side: self._member((data.get("members") or {}).get(side) or {}, side) for side in SIDES}
        self.sides = tuple(side for side in SIDES if "thickness" in self.members[side])  # the plates that are worked: one alone may be stated
        self.bolt = self._row(data["bolt"], "The bolt", BOLT_KEYS)
        self.hole = self.bolt.get("hole_diameter", self.bolt["diameter"])
        if self.hole < self.bolt["diameter"]:
            raise ValueError("The bolt's hole is smaller than the bolt")
        self.layout = self._row(_layout_taken(data), "The layout", LAYOUT_KEYS | {"width_from": WIDTH_FROM})
        covers = self._row(data.get("patch") or {}, "The patch", PATCH_KEYS)
        if covers and self.kind != "patch":
            raise ValueError("The hole a patch covers is stated for a patch, not for a joint")
        self.covers = covers.get("hole_diameter")
        if self.covers is not None and self.layout.get("width", math.inf) <= self.covers:
            raise ValueError("The patch is no wider than the hole it covers")
        self._rows(data["rows"])
        self.factor = _factor(_table(data.get("safety") or {}, "The factor of safety", set(SAFETY_KEYS), set()).get("factor", 1.0))
        applied = _table(data.get("applied") or {}, "The load", {"load", "force", "strip", "on"}, set())
        self.half = _choice(applied.get("on", HALVES[0]), "What the loads are counted on", HALVES) == "half"
        if self.half and self.planes == 1:
            raise ValueError("Only a joint in double shear has two halves for the load to be on")
        self.load = None if applied.get("load") is None else self._load(applied["load"])
        on_strip = applied.get("strip") is not None and applied.get("force") is not None and self.load is None
        if on_strip and not self.open:  # the same per unit width whichever way it is read, as `force_unclear` found nothing
            self.load = _number(applied["force"], "The load") * self.force_unit / (_number(applied["strip"], "The width the load is on") * self.system["length"][0])
        if self.load is None and applied.get("force") is not None:
            # kept as the force it is stated as, so that another width or spacing leaves it as it is; with no width and no bolts counted it is on one line of bolts
            self.load = _number(applied["force"], "The load") * self.force_unit / (1.0 if self.open else self.width or self.strip)
        self.on_strip = on_strip and not self.open
        if self.on_strip and "width" not in (data.get("layout") or {}):
            self.width = None  # no total is told: on a wider joint it may be more than the force
        self.force_stated = applied.get("force") is not None and applied.get("load") is None and not self.on_strip
        self.one_line = self.force_stated and not self.open and self.width is None
        stiffness = self._row(data.get("stiffness") or {}, "The bolts' stiffness", STIFFNESS_KEYS)
        self.method = stiffness.get("method", METHODS[1] if self.half else METHODS[0])  # one who counts loads on half of the joint works it by halves
        materials = {self.members[side].get("material") for side in SIDES}
        self.constants = stiffness.get("constants", "bolted_composite" if "composite" in materials else "bolted_metal")
        self.constants_stated = "constants" in stiffness
        self.held = stiffness.get("held", HELD[0])
        self.known = self._known_shares()
        if self.method == "half_joint" and self.planes == 1:
            raise ValueError("The half-joint method is for bolts in double shear")
        # a metal bears at no less than its strength in tension: where its bearing strength is not stated it is taken as that, and said to be
        self.bearing_taken = [side for side, member in self.members.items() if member.get("material") == "metal" and "tension_strength" in member and "bearing_strength" not in member]
        for side in self.bearing_taken:
            self.members[side]["bearing_strength"] = self.members[side]["tension_strength"]
        concentration = self._row(data.get("concentration") or {}, "The stress concentration", CONCENTRATION_KEYS)
        self.concentration_method = concentration.get("method", CONCENTRATIONS[0])
        self.relief = concentration.get("relief")
        if self.relief is not None and self.relief > 1:
            raise ValueError("The relief of a composite's stress concentration is a share from 0 to 1")

    # -- reading

    def _row(self, row: object, name: str, keys: dict) -> dict:
        out = {}
        for key, value in _table(row, name, set(keys), set()).items():
            kind, words = keys[key], f"{name}'s {key.replace('_', ' ')}"
            if isinstance(kind, tuple):
                out[key] = _choice(value, words, kind)
            elif kind is None:
                if value is not None:
                    out[key] = _name(value, name)
            elif kind == "count":
                out[key] = _count(value, words, MAX_ACROSS)
            else:
                out[key] = _number(value, words, positive=kind != "share") * (1.0 if kind in ("ratio", "share") else self.force_unit if kind == "force" else self.system[kind][0])
                if kind == "share" and not 0 <= out[key] <= 1:
                    raise ValueError(f"{words} is a share, from 0 to 1")
        return out

    @property
    def force_unit(self) -> float:
        return FORCES[self.system["N"][1]][0]

    def _member(self, row: object, side: str) -> dict:
        member = self._row(row, f"The {side} member", MEMBER_KEYS)
        if member.get("concentration", 1.0) < 1:
            raise ValueError(f"The {side} member's stress concentration is 1 or more: the peak stress over the net section's average")
        return member

    def _load(self, value: object) -> float:
        load = _number(value, "The load", positive=False)
        if load <= 0:
            raise ValueError("The load is in tension, above 0: a bolted joint in compression is not worked here")
        return load * self.system["N"][0]

    def _rows(self, rows: list) -> None:
        if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_ROWS:
            raise ValueError(f"The joint has 1 to {MAX_ROWS} rows of bolts")
        self.rows = [self._row(row, f"Row {number}", ROW_KEYS) for number, row in enumerate(rows, 1)]
        self.gaps = [row.get("spacing") for row in self.rows[:-1]]  # none needed where the shares are known
        self.spacings = [gap for gap in self.gaps if gap is not None]
        counts = [row.get("bolts") for row in self.rows]
        self.counted = all(count is not None for count in counts) and ("width" in self.layout or len(set(counts)) == 1)
        width, pitch = self.layout.get("width"), self.layout.get("pitch")
        if any(self.edge(side) is not None and self.edge(side) <= self.hole / 2 for side in SIDES):
            raise ValueError("The holes run out of the plate: the distance to its end is no more than half a hole's diameter")
        if self.layout.get("side_distance", math.inf) <= self.hole / 2:
            raise ValueError("The holes run out of the plate: the distance to its side is no more than half a hole's diameter")
        self.open = pitch is None and not (self.counted and width is not None)  # no width is stated and none is needed: every load is then a force, not one per unit width
        self.width_taken = self.width_kept = self.width_each = None
        if self.open:
            self.strip, self.across, self.width = 1.0, [count or 1 for count in counts], None
            return
        if self.counted and width is not None:
            self.strip, self.across = width, counts
        else:  # one pitch of rows that are all alike
            self.strip, self.across = pitch, [1] * len(self.rows)
        self.width = width if width is not None else pitch * counts[0] if self.counted else None
        self.width_kept = self.width if self.layout.get("width_from") == "kept" else None
        self.width_taken = self.width if width is None and self.counted and counts[0] > 1 or self.layout.get("width_from") == "spacing" else None  # one spacing for each bolt, as nothing says how far the outer ones are from the sides
        self.width_each = self.width if width is None and self.counted and counts[0] == 1 else None  # the bolt's own spacing
        for number, count in enumerate(self.across, 1):
            if self.strip / count <= self.hole:
                raise ValueError(f"The holes of row {number} are wider than the width each bolt has: {self._length(self.strip / count)} for a hole of {self._length(self.hole)}")
        if pitch is not None and pitch <= self.hole:
            raise ValueError("The holes run into each other: the spacing across the load is no more than a hole's diameter")
        if self.counted and pitch is not None and width is not None and (max(counts) - 1) * pitch + self.hole >= width * (1 + 1e-9):
            raise ValueError(f"{max(counts)} bolts spaced {self._length(pitch)} apart do not fit in a width of {self._length(width)}")
        for number, spacing in enumerate(self.gaps, 1):
            if spacing is not None and spacing <= self.hole and self.across[number - 1] == self.across[number]:
                raise ValueError(f"Rows {number} and {number + 1} run into each other: their spacing is no more than a hole's diameter")

    def _length(self, value: float) -> str:
        return f"{value / self.system['length'][0]:.6g} {self.system['length'][1]}"

    def edge(self, side: str) -> float | None:
        """From the member's last holes to its own end: its own distance, or the one stated for both."""
        return self.members[side].get("edge_distance", self.layout.get("edge_distance"))

    # -- the words of its parts

    def called(self, side: str) -> str:
        """A member in an engineer's words: its own name, or what it is in this joint."""
        name = self.members[side].get("name")
        if name:
            return name if name.lower().startswith(("the ", "each ")) else f"the {name}"
        return self.place(side)

    def place(self, side: str) -> str:
        """What a member is in this joint, whatever it is called."""
        if self.kind == "patch":
            return "the skin" if side == "inner" else "the patch" if self.planes == 1 else "each patch"
        if self.planes == 2:
            return "the middle plate" if side == "inner" else "each outer plate"
        if tuple(self.sides) == ("inner",):  # one plate alone is stated
            return "the plate" if side == "inner" else "the other plate"
        return "the plate the load comes in through" if side == "inner" else "the plate the load leaves through"

    # -- the bolts' loads

    def _known_shares(self) -> list[float] | None:
        """Each row's share of the load where the engineer gives it: as a share, as the load on each of the row's bolts, or as the same on every
        bolt; None where the bolts' stiffness decides it. Rows with none stated take what is left, equally. Bolts that take less than the
        whole load leave the rest in the inner plate, past the last row. The load is the bolts' own sum where it is not stated."""
        loads, shares, bolts = [row.get("bolt_load") for row in self.rows], [row.get("share") for row in self.rows], sum(self.across)
        if self.method == EQUAL or len(self.rows) == 1 and loads == [None] and shares == [None]:
            return [count / bolts for count in self.across]
        if any(load is not None for load in loads):
            if any(share is not None for share in shares):
                raise ValueError("The rows' part of the load is stated one way: as a share, or as the load on each bolt")
            taken = [None if load is None else load * count for load, count in zip(loads, self.across)]  # N on the strip
            if self.load is None:
                if None in taken:
                    raise MissingValues("The load on every row's bolts is needed, or the whole load", ["the load on the other rows' bolts, or the whole load"])
                self.load = sum(taken) / self.strip
            shares = [None if load is None else load / (self.load * self.strip) for load in taken]
        if all(share is None for share in shares):
            return None
        said = sum(share for share in shares if share is not None)
        if said > 1 + SUM_CLOSE:
            raise ValueError(f"The rows' parts add up to {said * 100:.3g} % of the load, which is more than all of it")
        if None in shares:
            left, across = max(1 - said, 0.0), sum(count for share, count in zip(shares, self.across) if share is None)
            return [left * count / across if share is None else share for share, count in zip(shares, self.across)]
        return [share / said for share in shares] if said > 1 - SUM_CLOSE else shares

    @property
    def springs(self) -> bool:
        """Whether the bolts' and the plates' stiffness decide the shares, so that they move by a known amount."""
        return self.known is None

    def plates(self, side: str) -> int:
        """How many of the member there are: the outer plates of a joint in double shear are two."""
        return self.planes if side == "outer" else 1

    def bolt_stiffness(self, method: str | None = None) -> float:
        """One whole bolt's stiffness in N/m: stated, or by Huth's formula on the whole joint or on half of it."""
        if "stiffness" in self.bolt:
            return self.bolt["stiffness"]
        inner, outer = self.members["inner"], self.members["outer"]
        if (method or self.method) == "half_joint":  # half the inner plate and one outer plate, the two halves working side by side
            return 2 * huth_stiffness(inner["thickness"] / 2, outer["thickness"], self.bolt["diameter"], inner["modulus"], outer["modulus"], self.bolt["modulus"], 2, self.constants)
        return huth_stiffness(inner["thickness"], outer["thickness"], self.bolt["diameter"], inner["modulus"], outer["modulus"], self.bolt["modulus"], self.planes, self.constants)

    def member_stiffness(self, side: str) -> list[float]:
        """The member's stiffness between each two rows, over the strip worked."""
        member = self.members[side]
        return [member["modulus"] * member["thickness"] * self.plates(side) * self.strip / spacing for spacing in self.spacings]

    def shares(self, method: str | None = None) -> tuple[list[float], list[float], list[float]]:
        """Each row's share of the load, and each member's movement at each row for a load of 1 N on the strip."""
        if self.known is not None:
            return self.known, [], []
        stiffness = self.bolt_stiffness(method)
        return spring_loads(self.member_stiffness("inner"), self.member_stiffness("outer"), [stiffness * count for count in self.across])

    def matrix(self) -> tuple[list[tuple[str, int]], np.ndarray, list[float]]:
        """`stiffness_matrix` of the strip worked, with the whole joint's stiffness."""
        stiffness = self.bolt_stiffness()
        return stiffness_matrix(self.member_stiffness("inner"), self.member_stiffness("outer"), [stiffness * count for count in self.across], self.held)

    # -- the checks

    def carried(self, side: str, shares: list[float]) -> list[float]:
        """The share of the load the member carries through its section at each row: what it brings to the row in the inner member, what it
        takes from it in the outer."""
        total, out = 0.0, []
        for share in shares:
            out.append(1 - total if side == "inner" else total + share)
            total += share
        return out

    def ends(self, side: str) -> list[float | None]:
        """How far each row's holes are from the member's own end, along the load: the inner member ends past the last row, the outer
        one before the first."""
        edge = self.edge(side)
        if edge is None:
            return [None] * len(self.rows)
        total, out = edge, [edge]
        for spacing in (reversed(self.gaps) if side == "inner" else self.gaps):
            total += spacing or 0.0  # where no spacing is stated, the nearest, which is on the safe side
            out.append(total)
        return out[::-1] if side == "inner" else out

    def behind(self, side: str) -> list[float | None]:
        """The length of material each hole can shear out: from its centre, less half its diameter, to the member's end or to the next hole
        on the way there. A row nearer than a hole's diameter is staggered, so none of its holes is behind another, and the row after it is looked at."""
        edge, gaps, out = self.edge(side), [row.get("spacing") for row in self.rows[:-1]], []
        for row in range(len(self.rows)):
            length, known = 0.0, True
            for gap in gaps[row:] if side == "inner" else gaps[:row][::-1]:
                known = known and gap is not None
                length += gap or 0.0
                if not known or length > self.hole * (1 + _CLOSE):
                    out.append(length - self.hole if known else None)
                    break
            else:
                out.append(None if edge is None else length + edge - self.hole / 2)
        return out

    def relieved(self, side: str) -> bool:
        """Whether the relief stated is this member's: a composite's, or, where none is said to be one, that of a member not said to be metal."""
        materials = [self.members[one].get("material") for one in self.sides]
        return self.relief is not None and (self.members[side].get("material") == "composite" if "composite" in materials else self.members[side].get("material") != "metal")

    def concentrations(self, side: str) -> tuple[list[float | None], str]:
        """The stress concentration at each row on the member's net section, and where it comes from: "stated" or the formula's name."""
        stated, relief = self.members[side].get("concentration"), self.relief if self.relieved(side) else None
        if stated is not None:
            return [stated if relief is None else 1 + relief * (stated - 1)] * len(self.rows), "stated"
        if self.concentration_method == AVERAGE:
            return [1.0] * len(self.rows), "average"
        if self.open:
            return [None] * len(self.rows), self.concentration_method
        if self.members[side].get("material") == "metal" and self.edge(side) is None and self.concentration_method != "width_only":
            return [1.0] * len(self.rows), "yielded"  # its formula needs the distance to the plate's end, and a metal evens the stress out by yielding
        out = []
        for count, end in zip(self.across, self.ends(side)):
            if end is None and self.concentration_method != "width_only":
                out.append(None)
                continue
            elastic = loaded_hole_concentration(self.strip / count, self.hole, end, self.concentration_method)
            out.append(elastic if relief is None else 1 + relief * (elastic - 1))
        return out, self.concentration_method

    def checks(self, shares: list[float]) -> list[dict]:
        """Every check at every row: the load per unit width of the joint at which it reaches its strength, in N/m, None where the strength
        is not stated, with its stress for a load of 1 N/m."""
        diameter, out = self.bolt["diameter"], []
        per_bolt = [self.strip * share / count for share, count in zip(shares, self.across)]  # N on a bolt for each N/m on the joint

        def add(mode: str, side: str | None, row: int, stress: float | None, strength: float | None, **more) -> None:
            out.append({"mode": mode, "member": side, "row": row, "stress": stress, "strength": strength,
                        "load": None if strength is None or stress is None else strength / stress if stress else math.inf, **more})  # a row that carries nothing never fails

        for row, load in enumerate(per_bolt, 1):
            add("bolt_shear", None, row, load / (self.planes * math.pi * diameter**2 / 4), self.bolt.get("shear_strength"))
        for side in self.sides:
            member, plates = self.members[side], self.plates(side)
            thickness = member["thickness"] * plates
            factors, _source = self.concentrations(side)
            for row, (load, carried, count, factor, behind) in enumerate(zip(per_bolt, self.carried(side, shares), self.across, factors, self.behind(side)), 1):
                add("bearing", side, row, load / (diameter * thickness), member.get("bearing_strength"))
                average = None if self.open else self.strip * carried / (thickness * (self.strip - count * self.hole))
                add("net_section", side, row, None if factor is None or average is None else factor * average, member.get("tension_strength"), concentration=factor, average=average)
                add("shear_out", side, row, None if behind is None else load / (2 * thickness * behind), member.get("shear_strength"), pull=load)
        return out


MODE_WORDS = {"bolt_shear": "the bolts shear", "bearing": "bearing at the holes", "net_section": "tension across the holes", "shear_out": "shear-out behind the holes"}


def _across(table: dict) -> Across:
    """What the layout and the bolts of a table settle of its width (`bolted_across.settle`); nothing where a value is not a number, which is refused elsewhere."""
    layout, rows = table.get("layout") or {}, table.get("rows") or []
    if not isinstance(layout, dict) or not isinstance(rows, list) or not rows:
        return Across()
    pitch, width, side = (layout.get(key) for key in ("pitch", "width", "side_distance"))
    counts = [row.get("bolts") if isinstance(row, dict) else None for row in rows]
    if any(value is not None and (isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 < value < math.inf) for value in (pitch, width, side, *counts)):
        return Across()
    return settle(pitch, width, side, counts[0] if len(set(counts)) == 1 else None, None not in counts)


def side_settles(table: dict) -> bool:
    """Whether the joint's width, or its number of bolts, comes from the distance to the sides."""
    found = _across(table)
    return found.width is not None or found.bolts is not None


def across_filled(table: dict) -> dict:
    """The table with the width, or the bolts of each row, that its other values settle."""
    found = _across(table)
    if found.width is not None:
        return table | {"layout": table["layout"] | {"width": _tidy(found.width)}}
    return table if found.bolts is None else table | {"rows": [row | {"bolts": found.bolts} for row in table["rows"]]}


def _too_many(table: dict) -> bool:
    """Whether the bolts no longer fit in a width that was kept from before they changed, and that nobody stated."""
    layout, counts = table.get("layout") or {}, [value.get("bolts") for value in table.get("rows") or []]
    if not isinstance(layout, dict) or layout.get("width_from") != "kept" or "pitch" not in layout or not counts or None in counts:
        return False
    bolt = table.get("bolt") or {}
    return (max(counts) - 1) * layout["pitch"] + (bolt.get("hole_diameter") or bolt.get("diameter") or 0.0) >= layout["width"] * (1 - _CLOSE)


def _width_held(data: dict, table: dict, told: set[str]) -> None:
    """The width a joint had stays where its bolts or their spacing change and no width or distance to the sides is told with it (ADR-0236 amendment 14): taking a bolt out
    cuts no plate. `width_from` says that nobody stated it, so that every answer does. One bolt left of a row whose sides nobody told has one spacing, the least that is known of it.
    `told`: the keys of the layout the message states."""
    layout, before = table.get("layout"), data.get("layout") or {}
    if not isinstance(layout, dict):
        return
    origin = layout.get("width_from")
    if "width" in told:
        layout.pop("width_from", None)
        return
    if "side_distance" in told:
        if layout.pop("width_from", None):
            layout.pop("width", None)
        return
    counts, was = ({row.get("bolts") for row in one.get("rows") or [] if isinstance(row, dict)} for one in (table, data))
    if counts == was and layout.get("pitch") == before.get("pitch"):
        return
    if origin == "spacing" and "pitch" in layout:
        layout.pop("width", None)
        layout.pop("width_from")
    elif origin is not None:
        return
    held = _across(data).width
    if held is not None:
        layout |= {"width": _tidy(held), "width_from": "kept"}
        layout.pop("side_distance", None)
    elif counts == {1} and was != {1} and None not in was and "pitch" in layout and "width" not in layout and "side_distance" not in layout:
        layout |= {"width": layout["pitch"], "width_from": "spacing"}


def _came_from(table: dict, stated: dict[tuple, dict]) -> None:
    """How the strengths and the width stated here were worked (`worked` of an entry), kept with the joint until the engineer states them again. A value that code
    states again, or gives to another part, brings the working it had (`from`): it is not one that the engineer wrote."""
    told = dict(table.get("worked_from") or {})
    for (name, index, key), entry in sorted(stated.items(), key=lambda one: one[0][1] != "all"):
        if key in STRENGTHS or (name, key) == ("layout", "width"):
            for path in [f"members.{side}.{key}" for side in (SIDES if index == "all" else (index,))] if name == "members" else [f"{name}.{key}"]:
                told.pop(path, None)
                if work := entry.get("worked") or entry.get("from"):
                    told[path] = str(work).split(" = ")[0]
    if "width" not in (table.get("layout") or {}) or "width_from" in table["layout"]:
        told.pop("layout.width", None)
    if told:
        table["worked_from"] = told
    else:
        table.pop("worked_from", None)


def bolts_open(table: dict) -> bool:
    """Whether the joint has a width and a spacing that do not settle how many bolts are across it, and the answer turns on that: a load per unit width is carried by
    the bolts of each spacing, however many there are."""
    applied = table.get("applied") or {}
    return _across(table).asks_bolts and "load" not in applied and "strip" not in applied


def _layout_taken(table: dict) -> dict:
    """The layout with the width a force was given with as the joint's, where the joint has no width of its own nor a spacing: the bolts counted are
    those in it, whichever of the two it is."""
    layout, applied = table.get("layout") or {}, table.get("applied") or {}
    if not isinstance(layout, dict) or not isinstance(applied, dict) or not {"force", "strip"} <= set(applied) or "load" in applied or {"width", "pitch"} & set(layout):
        return layout
    return layout | {"width": applied["strip"]}


def force_unclear(table: dict) -> str | None:
    """What has to be asked where a force was given with a width and nobody has said whether that is the whole joint's or each strip's, and the joint is
    now of another width: "30 kN on 100 mm" is then two loads. None while the two are the same."""
    table = across_filled(table)
    layout, applied = _layout_taken(table), table.get("applied") or {}
    if not isinstance(applied, dict) or not {"force", "strip"} <= set(applied) or "load" in applied:
        return None
    strip, whole, pitch = applied["strip"], layout.get("width"), layout.get("pitch")
    counts = [row.get("bolts") if isinstance(row, dict) else None for row in table.get("rows") or []]
    widths = [whole] if whole is not None else [pitch * count for count in counts] if pitch is not None and counts and None not in counts else []
    if all(abs(width - strip) <= 1e-6 * strip for width in widths):
        return None
    system = UNIT_SYSTEMS[table["units"]]
    force, unit = applied["force"] / (2 if applied.get("on") == "half" else 1), FORCES[system["N"][1]][1]
    if unit == "N" and force >= 1000:
        force, unit = force / 1000, "kN"
    return f"whether the {force:.6g} {unit} is on the whole joint or on each {strip:.6g} {system['length'][1]} of its width"


def bolted_missing(table: dict) -> list[str]:
    """What a bolted joint's table still needs before it can be worked, each in an engineer's words; none for a table that states enough. Only what
    the answer turns on is here (ADR-0236 amendment 3): the rows' spacing and the moduli where the bolts' stiffness decides who carries what, and not
    where the engineer gives each row's part or says the bolts share alike; whether they are in single or double shear where a strength or a
    stiffness needs it; a width where a load per unit width or a net section does. One plate alone may be stated. A strength is never here: a joint is
    worked without one, and the check it is for is left out and named."""
    row = lambda value: value if isinstance(value, dict) else {}  # noqa: E731
    members, bolt, layout, applied = row(table.get("members")), row(table.get("bolt")), row(_layout_taken(table)), row(table.get("applied"))
    sides = {side: row(members.get(side)) for side in SIDES}
    patch, double = table.get("kind") == "patch", table.get("shear") == "double"
    rows = [row(value) for value in table.get("rows") or []]
    names = {"inner": "the skin", "outer": "the patch"} if patch else {"inner": "the middle plate", "outer": "each outer plate"} if double else \
        {"inner": "the plate the load comes in through", "outer": "the plate the load leaves through"}
    strengths = {side: [key for key in ("tension_strength", "bearing_strength", "shear_strength") if key in sides[side]] for side in SIDES}
    loaded = applied.get("load") is not None or applied.get("force") is not None or any("bolt_load" in value for value in rows)
    shared = len(rows) == 1 or row(table.get("stiffness")).get("method") == EQUAL or any("bolt_load" in value or "share" in value for value in rows)
    springs = bool(rows) and not shared
    thick = [side for side in SIDES if "thickness" in sides[side]]
    works = bool(thick) or "shear_strength" in bolt or loaded and "shear" in table and shared  # something can be worked with no more plates
    out = []
    if table.get("shear") not in SHEARS and (not works or springs or "shear_strength" in bolt or strengths["outer"]):
        out.append("whether the patch is on one side of the skin or on both" if patch else "whether the bolts are in single shear (one plate on another) or double shear (one plate between two)")

    def each(key: str, words: str, needed: tuple[str, ...] = SIDES) -> None:
        lacks = [side for side in needed if key not in sides[side]]
        if len(lacks) == 2:
            out.append(f"each plate's {words}" if not patch else f"the skin's {words} and the patch's")
        elif lacks:
            out.append(f"the {words} of {names[lacks[0]]}")

    each("thickness", "thickness", SIDES if not works or springs and ("stiffness" not in bolt or len(thick) < 2) else tuple(side for side in SIDES if strengths[side]))
    if "diameter" not in bolt:
        out.append("the bolts' diameter")
    if not rows:
        out.append("how many rows of bolts there are" + (" on each side of the hole" if patch else ""))
    counts = [value.get("bolts") for value in rows]
    uneven = len(set(counts)) > 1
    if uneven and None in counts:
        out.append("how many bolts each row has")
    by_bolt = any("bolt_load" in value for value in rows)
    if "pitch" not in layout and not ("width" in layout and rows and None not in counts):
        net = any("tension_strength" in sides[side] for side in SIDES) and not by_bolt
        if not works or not rows or springs or net or applied.get("load") is not None:
            out.append("how many bolts each row has across the width" if "width" in layout and rows else "the spacing of the bolts across the load, or the joint's width and the bolts in each row")
        elif None in counts and not by_bolt and not uneven:
            out.append("how many bolts there are" if len(rows) == 1 else "how many bolts each row has")
    elif uneven and "width" not in layout:
        out.append("the joint's width")
    if len(rows) > 1 and springs:
        if any("spacing" not in value for value in rows[:-1]):
            out.append("the spacing between the rows")
        each("modulus", "modulus")
        if "modulus" not in bolt and "stiffness" not in bolt:
            out.append("the bolts' modulus")
    formula = row(table.get("concentration")).get("method", CONCENTRATIONS[0]) == "end_distance"
    endless = [side for side in SIDES if "edge_distance" not in sides[side] and "tension_strength" in sides[side] and "concentration" not in sides[side] and sides[side].get("material") != "metal"]
    if formula and "edge_distance" not in layout and not by_bolt and endless:
        of = f"the end of {names[endless[0]]}" if "edge_distance" in sides["outer" if endless[0] == "inner" else "inner"] else "the plate's end"
        out.append(f"the distance from the last holes to {of}, or the stress concentration Kte to use")
    if "shear_strength" not in bolt and not any(strengths.values()) and len(rows) <= 1 and not loaded:
        out.append("the strengths, to find the load it fails at (each plate's in tension and in bearing, the bolts' in shear), or the load it carries")
    if _too_many(table):
        length, at = UNIT_SYSTEMS[table["units"]]["length"][1], table["layout"]
        out.append(f"the joint's width with {max(counts)} bolts {at['pitch']:.6g} {length} apart, as they do not fit in the {at['width']:.6g} {length} it had")
    if (fits := _across(table).fits) is not None:
        length, at = UNIT_SYSTEMS[table["units"]]["length"][1], table["layout"]
        many = f"{counts[0]} bolts{f' {at["pitch"]:.6g} {length} apart' if 'pitch' in at else ''} with {at['side_distance']:.6g} {length} to each side take" if counts[0] > 1 else f"1 bolt with {at['side_distance']:.6g} {length} to each side takes"
        out.append(f"whether the width is {at.get('width', at.get('pitch')):.6g} {length} or the {fits:.6g} {length} that {many}")
    if unclear := force_unclear(table):
        out.append(unclear)
    return out


# ------------------------------------------------------------------------------------------------------------------------ the answer

# The published design rules a layout is set beside: MIL-HDBK-17-3F volume 3, 8.3.4.3.4 and 12.3.1.2 rule C-23, and NASA CR-3710.
RULE_SOURCES = {"layout": "MIL-HDBK-17-3F, volume 3, 12.3.1.2 (C-23) and 8.3.4.3.4", "holes": "MIL-HDBK-17-3F, volume 3, 8.3.4.3.4", "bolt": "NASA CR-3710"}
_CLOSE = 1e-9


# In bolt diameters, what each rule asks of a composite and of a metal; the distance to a composite's side is 0.06 in more.
RULE_LEAST = {"end": {"composite": 3.0, "metal": 2.0}, "side": {"composite": 2.5, "metal": 2.0}, "hole": {"composite": 4.0, "metal": 4.0}}
SIDE_MORE = 0.06 * INCH  # m


def rule_distances(diameter: float, materials: set, length: float = 1.0) -> dict[str, float]:
    """The least distances the published rules ask for bolts of a diameter, in its unit, which is `length` metres: to the plate's `end` and `side`,
    and from bolt to bolt across the load (`pitch`) and along it (`row`). A plate of no stated material is given a composite's, the larger."""
    asked = [material or "composite" for material in materials] or ["composite"]
    most = lambda rule: max(RULE_LEAST[rule][material] for material in asked) * diameter  # noqa: E731
    side = max(RULE_LEAST["side"][material] * diameter + (SIDE_MORE / length if material == "composite" else 0.0) for material in asked)
    return {"end": most("end"), "side": side, "pitch": most("hole"), "row": most("hole")}


def _rules(joint: Bolted) -> list[dict]:
    """The layout beside the published design rules, each in bolt diameters: what it is, what the rule asks and whether it is met; None
    where the rule turns on a material nobody stated."""
    diameter, out = joint.bolt["diameter"], []
    materials = {joint.members[side].get("material") for side in joint.sides or SIDES}

    def add(rule: str, words: str, value: float, limits: dict[str, float], source: str) -> None:
        asked = sorted({limits[material] for material in materials if material}) if None not in materials else sorted(set(limits.values()))
        meets = True if value >= max(asked) - _CLOSE else False if value < min(asked) - _CLOSE or None not in materials else None
        limit = f"at least {asked[-1]:.3g} D" if len(asked) == 1 or None not in materials else f"at least {limits['composite']:.3g} D in a composite, {limits['metal']:.3g} D in metal"
        out.append({"rule": rule, "words": words, "value": value, "limit": limit, "meets": meets, "source": source})

    layout, every = joint.layout, materials
    edges = {side: joint.edge(side) for side in joint.sides or SIDES}
    if len(set(edges.values())) == 1 and None not in edges.values():
        add("end_distance", "holes to the plate's end, along the load", next(iter(edges.values())) / diameter, RULE_LEAST["end"], RULE_SOURCES["layout"])
    else:  # each plate's own, beside the rule for what it is made of
        for side, edge in edges.items():
            if edge is not None:
                materials = {joint.members[side].get("material")}
                add("end_distance", f"holes to the end of {joint.called(side)}, along the load", edge / diameter, RULE_LEAST["end"], RULE_SOURCES["layout"])
        materials = every
    side = layout.get("side_distance")
    if side is None and joint.counted and "width" in layout and "pitch" in layout:
        side = (layout["width"] - (max(joint.across) - 1) * layout["pitch"]) / 2
    if side is not None:
        add("side_distance", "holes to the plate's side", side / diameter, RULE_LEAST["side"] | {"composite": RULE_LEAST["side"]["composite"] + SIDE_MORE / diameter}, RULE_SOURCES["layout"])
    across = layout.get("pitch") or (joint.strip / max(joint.across) if max(joint.across) > 1 and not joint.open else None)
    holes = RULE_LEAST["hole"]
    if across is not None:
        add("spacing_across", "bolt to bolt, across the load", across / diameter, holes, RULE_SOURCES["holes"])
    if joint.spacings:
        add("spacing_along", "row to row, along the load", min(joint.spacings) / diameter, holes, RULE_SOURCES["holes"])
    if "composite" in materials and len(joint.sides) == 2:
        inner, outer = (joint.members[side]["thickness"] for side in SIDES)
        need = max(inner, outer) if joint.planes == 2 else inner + outer
        words = "the thicker of the middle plate and an outer one" if joint.planes == 2 else "the two plates' thicknesses together"
        out.append({"rule": "bolt_diameter", "words": f"the bolt's diameter beside {words}", "value": need / diameter, "limit": f"a diameter {'no less than' if joint.planes == 2 else 'close to'} it",
                    "meets": need <= diameter * (1 + _CLOSE) if joint.planes == 2 else need <= 1.25 * diameter, "source": RULE_SOURCES["bolt"]})
    return out


def _assumptions(joint: Bolted) -> list[str]:
    """What the answer takes for granted, in an engineer's words."""
    skin = joint.kind == "patch"
    out = []
    if skin:
        out.append("The strip through the middle of the hole is worked: the skin is cut there, so its whole load passes through the bolts into the patch and back. "
                   "The load the skin carries around the hole is left out, which is on the safe side for the patch.")
        out.append("This part has not been checked against a published test of a bolted patch.")
    if not joint.shear_stated and len(joint.sides) == 2:
        out.append("The bolts are taken as in single shear, one plate on the other, as nothing says that one plate is between two.")
    if joint.planes == 1 and joint.shear_stated:
        out.append(f"The plates are held flat: the bending from {'a patch on one side' if skin else 'the offset between the two plates'} is left out, and it lowers the real strength.")
    if joint.one_line:
        out.append("Neither a width nor how many bolts are across it is stated, so the whole force is put on one line of bolts along the load.")
    if joint.open:
        out.append(f"{'It is not stated how many bolts each row has' if joint.layout.get('width') is not None else 'No width is stated'}, so every load is a total force and the net section is not worked.")
        if any("bolt_load" in row and "bolts" not in row for row in joint.rows):
            out.append("Each row is taken to have one bolt, as no number is stated.")
    if (len(joint.rows) > 1 or any(part in joint.rows[0] for part in PARTS)) and not joint.springs:
        taken = sum(joint.known)
        out.append("Every bolt is taken to carry the same load, as you say." if joint.method == EQUAL else "Each row's part of the load is as you state it"
                   f"{', and the rows with none stated share what is left equally' if any('share' not in row and 'bolt_load' not in row for row in joint.rows) else ''}.")
        if taken < 1 - SUM_CLOSE:
            out.append(f"The bolts take {taken * 100:.3g} % of the load, and the rest stays in {joint.called('inner')} past the last row.")
    if len(joint.rows) > 1:
        out.append("The first bolt or hole to fail is taken as the end of the joint. Metal plates that yield can pass some load on to the other bolts; that is not counted.")
        if joint.springs and "stiffness" not in joint.bolt:
            chosen = f"Each bolt's stiffness is by {METHOD_WORDS[joint.method]}, with its constants for {CONSTANT_WORDS[joint.constants]}"
            out.append(f"{chosen}{'' if joint.constants_stated else ', chosen here from the plates' if any('material' in m for m in joint.members.values()) else ', chosen here as no material is stated'}.")
        out.append("The net section at each row carries all the load in the plate there at the concentration of a loaded hole, which is on the safe side where most of it passes the bolt by.")
    if max(joint.across) > 1 or (joint.width and joint.width > joint.strip):
        out.append("The bolts in one row share its load equally.")
    if joint.settled.width is not None or joint.settled.bolts is not None:
        out.append(f"{'No width is stated: it' if joint.settled.width is not None else 'The number of bolts is not stated: it'} is worked from the bolts' spacing, {'their number' if joint.settled.width is not None else 'the width'} and the distance to the sides.")
    if "hole_diameter" not in joint.bolt:
        out.append("The holes are taken at the bolts' own diameter, as no hole diameter is stated.")
    if joint.bearing_taken:
        out.append(f"No bearing strength is stated for {' and '.join(joint.called(side) for side in joint.bearing_taken)}, so it is taken as the metal's strength in tension. "
                   "A metal bears at more than that, so bearing is on the safe side.")
    evened = [side for side in joint.sides if joint.concentrations(side)[1] == "yielded" and "tension_strength" in joint.members[side]]
    if evened:
        out.append(f"No distance to the plate's end is stated, so the net section of {' and '.join(joint.called(side) for side in evened)} is worked at its average stress: a metal evens the stress out by yielding at the hole.")
    if joint.concentration_method == AVERAGE:
        out.append("The net section is worked at its average stress, with no stress concentration, as you ask.")
    formula = [side for side in joint.sides if joint.concentrations(side)[1] in CONCENTRATIONS and joint.concentrations(side)[0][0] is not None]
    if formula:
        full = [side for side in formula if not joint.relieved(side)]
        out.append(f"The stress concentration is by {CONCENTRATION_WORDS[joint.concentration_method]}"
                   f"{'' if not full else f', the elastic value in full{chr(32) + 'in ' + joint.called(full[0]) if len(full) < len(formula) else ''}: a composite relieves part of it and a metal yields at the hole first, so the net section is on the safe side'}.")
    if joint.relief is not None:
        took = [side for side in joint.sides if joint.relieved(side) and joint.concentrations(side)[1] in (*CONCENTRATIONS, "stated")]
        left = [side for side in joint.sides if joint.members[side].get("material") == "metal"]
        if took:
            out.append(f"Of the elastic stress concentration's excess over 1, {joint.relief:.3g} is kept in {_both([joint.called(side) for side in took])}, as you state.")
        whole = [side for side in left if joint.concentrations(side)[1] in (*CONCENTRATIONS, "stated")]  # a metal worked at its average stress has none counted
        if left:
            said = [f"the whole concentration stays in {_both([joint.called(side) for side in whole])}"] if whole else []
            said += [f"none is counted in {_both([joint.called(side) for side in none])}"] if (none := [side for side in left if side not in whole]) else []
            out.append(f"That relief is a composite's: {', and '.join(said)}.")
    return out


def _both(names: list[str]) -> str:
    """Two plates of one lap as one, else each by its name."""
    return "both plates" if names == ["the plate the load comes in through", "the plate the load leaves through"] else " and ".join(names)


METAL_SHEAR_LEAST = 0.5  # of a metal's strength in tension: the least its strength in shear can be counted on. It decides what is said, never a load
COMPOSITE_SHEAR_LEAST = 5e7  # Pa: below the in-plane shear strength of a structural carbon or glass ply, the least a laminate of them has. The same


def _shear_out_kept(joint: Bolted, side: str, needed: float | None) -> bool:
    """Whether shear-out that cannot be checked is kept from coming first by the layout: every hole has at least as much of the plate behind it as
    one at the design rule's distance to the end (a composite's, the larger, where no material is stated), and the strength in shear it would
    `needed` have to be under is one that no metal of its strength in tension, or no structural laminate, is as weak as."""
    member = joint.members[side]
    least = RULE_LEAST["end"][member.get("material") or "composite"] * joint.bolt["diameter"] - joint.hole / 2
    if any(length is None or length < least * (1 - _CLOSE) for length in joint.behind(side)):
        return False
    if needed is None or member.get("material") == "metal" and "tension_strength" not in member:
        return True
    return needed <= (METAL_SHEAR_LEAST * member["tension_strength"] if member.get("material") == "metal" else COMPOSITE_SHEAR_LEAST)


def _unchecked(joint: Bolted, checks: list[dict], first: float | None) -> list[dict]:
    """Every way of failing that a value left out keeps from being checked, in SI: its `mode` and `member`, what it `wants`, and whether the layout
    keeps it from coming first (`kept`). `below` is the strength under which it comes before `first`, the lowest load found, and `needed` the least
    strength that carries the load stated, with its factor of safety; `end` and `end_needed` the same of the distance to the plate's end, where that is what is not known."""
    out: list[dict] = [{"mode": "plate", "member": side, "wants": ["plate"], "kept": False} for side in SIDES if side not in joint.sides]  # nothing is said of it
    groups: dict[tuple, list[dict]] = {}
    for check in checks:
        groups.setdefault((check["mode"], check["member"]), []).append(check)
    loads = lambda end: [(key, load) for key, load in (("end" if end else "below", first), ("end_needed" if end else "needed", None if joint.load is None else joint.load * joint.factor)) if load is not None]  # noqa: E731
    for (mode, side), found in groups.items():
        if all(check["load"] is not None for check in found):
            continue
        entry: dict = {"mode": mode, "member": side, "wants": [], "kept": False}
        stresses, strength = [check["stress"] for check in found], found[0]["strength"]
        if strength is None:
            entry["wants"].append("strength")
            if None not in stresses:
                entry |= {key: max(stresses) * load for key, load in loads(False)}
        if None in stresses and mode == "net_section" and strength is not None:
            entry["wants"].append("pitch" if joint.open else "end")
        elif None in stresses and mode == "shear_out":
            last = found[-1 if side == "inner" else 0]
            if last["stress"] is None:
                entry["wants"].append("end")
                if strength is not None:
                    entry |= {key: joint.hole / 2 + last["pull"] * load / (2 * joint.members[side]["thickness"] * joint.plates(side) * strength) for key, load in loads(True)}
            if any(check["stress"] is None for check in found if check is not last):
                entry["wants"].append("spacing")
        if mode == "shear_out" and strength is None:
            entry["kept"] = _shear_out_kept(joint, side, entry.get("below"))
        out.append(entry)
    for rule in _rules(joint):
        # beside the outer hole there is less plate than half of what the net section counts for each bolt: no strength settles that, only more plate does
        if rule["rule"] == "side_distance" and rule["meets"] is False and rule["value"] * joint.bolt["diameter"] < joint.strip / max(joint.across) / 2 * (1 - _CLOSE):
            out.append({"mode": "side", "member": None, "wants": [], "kept": False})
    return out


def _not_checked(joint: Bolted, unchecked: list[dict]) -> tuple[list[str], list[str]]:
    """What is left out for want of a value, in words, and the values to ask for: none for shear-out that the layout keeps from coming first."""
    out, asks, later = [], [], []
    called = lambda found: _both([joint.called(entry["member"]) for entry in found])  # noqa: E731
    words = {"bearing": ("bearing in", "bearing strength"), "net_section": ("tension across the holes in", "tension strength"), "shear_out": ("shear-out behind the holes of", "shear strength")}
    for mode in ("bolt_shear", "plate", "bearing", "net_section", "shear_out", "side"):
        found = [entry for entry in unchecked if entry["mode"] == mode]
        if mode == "bolt_shear" and found:
            out.append("the bolts in shear")
            asks.append("the bolts' shear strength")
        elif mode == "side" and found:
            out.append("the plate breaking out at its side")
        elif mode == "plate":
            out += [joint.called(entry["member"]) for entry in found]
            asks += [f"the thickness and strengths of {joint.called(entry['member'])}" for entry in found]
        elif found:
            out.append(f"{words[mode][0]} {called(found)}")
            need = [entry for entry in found if not entry["kept"]]
            if bare := [entry for entry in need if "strength" in entry["wants"]]:
                asks.append(f"the {words[mode][1]} of {called(bare)}")
            for want, said in (("pitch", "the spacing of the bolts across the load"), ("spacing", "the spacing between the rows")):
                later += [said] if any(want in entry["wants"] for entry in need) else []
            if endless := [entry for entry in need if "end" in entry["wants"]]:
                one = len(endless) == 1 and joint.edge("outer" if endless[0]["member"] == "inner" else "inner") is not None
                later.append(f"the distance from the last holes to {f'the end of {called(endless)}' if one else chr(39).join(('the plate', 's end'))}")
    return out, list(dict.fromkeys(asks + later))


def bolted_report(joint: Bolted) -> dict:
    """The joint's answer (`_worked`). Where another bolt was put in and nothing says whether the holes stay (`_holes`), it is worked in the holes there
    are and in new ones, and the weaker of the two is the answer. `holes` says which hole was used, and the load in the other. A strength or a distance the
    answer names for what is not checked is the one that does for both holes. Where both fail at one load, or no strength is stated, every stress and every other way of failing is the worse of the two as well (`worst`)."""
    held, report, length = joint.bolt.get("holes"), _worked(joint), joint.system["length"][0]
    if held is None:
        return report
    out = {"hole": joint.hole / length, "is": "kept" if held == "kept" else "new", "said": held != "open"}
    if held == "open":
        bolt = {key: value for key, value in joint.data["bolt"].items() if key not in ("holes", "hole_other")} | {"hole_diameter": joint.data["bolt"]["hole_other"]}
        try:
            other = _worked(Bolted(joint.data | {"bolt": bolt}))
        except ValueError:  # the holes there are do not fit this layout, so they are not the ones it has
            return report | {"holes": out | {"said": True}}
        mine, its = _severity(report), _severity(other)
        alike = report["failure"] is None or abs(mine - its) <= _CLOSE * abs(mine)
        weaker = its < mine and not (alike and report["failure"] is not None)
        joints = (Bolted(joint.data | {"bolt": bolt}), joint) if weaker else (joint, Bolted(joint.data | {"bolt": bolt}))
        first, second = (other, report) if weaker else (report, other)
        # the other hole under the load of the answer: what is left unchecked there may come below it
        level = _lowest(joints[0])
        beside = second if level is None else _worked(joints[1], level)
        first = _for_both(joints[0], first, beside, alike)
        out = {"hole": bolt["hole_diameter"] if weaker else out["hole"], "is": "kept" if weaker else "new", "said": False, "other": out["hole"] if weaker else bolt["hole_diameter"],
               "other_load": None if second["failure"] is None else second["failure"]["load"], **({"worst": True} if alike else {})}
        report = first
    return report | {"holes": out}


def _lowest(joint: Bolted) -> float | None:
    """The load the joint fails at, in SI."""
    return min((check["load"] for check in joint.checks(joint.shares()[0]) if check["load"] is not None), default=None)


def _for_both(joint: Bolted, first: dict, second: dict, alike: bool) -> dict:
    """An answer that stands for two joints alike in all but their holes: for what is not checked the strength or the distance that does for both and,
    where one load is both's (`alike`), the higher of each stress and the lower load of each way of failing."""
    out = dict(first)
    if first.get("unchecked") or second.get("unchecked"):
        merged = {(entry["mode"], entry["member"]): dict(entry) for entry in first.get("unchecked", [])}
        for entry in second.get("unchecked", []):
            held = merged.setdefault((entry["mode"], entry["member"]), dict(entry))
            held |= {key: max(held.get(key, 0.0), entry[key]) for key in ("below", "needed", "end", "end_needed") if key in entry}
            held["kept"] = held["kept"] and entry["kept"]
        out |= {"unchecked": list(merged.values()), "at_most": any(not entry["kept"] for entry in merged.values())}
        out |= dict(zip(("not_checked", "asks"), _not_checked(joint, out["unchecked"])))
    if not alike:
        return out
    checks: dict[tuple, dict] = {}
    for check in (*first["checks"], *second["checks"]):
        key = (check["mode"], check["member"])
        if key not in checks or check["load"] < checks[key]["load"]:
            checks[key] = check
    out["checks"] = sorted(checks.values(), key=lambda check: check["load"])
    out["rows"] = [dict(row) for row in first["rows"]]
    for mine, its in zip(out["rows"], second["rows"]):
        for side in SIDES:
            if side in mine and side in its:
                mine[side] = dict(mine[side])
                if its[side].get("average", 0.0) > mine[side].get("average", 0.0):
                    mine[side]["average"] = its[side]["average"]
                if its[side].get("peak", 0.0) > mine[side].get("peak", 0.0):
                    mine[side] |= {key: its[side][key] for key in ("concentration", "peak")}
    if "yielded" in first and "yielded" not in second:
        out.pop("yielded")
    elif "yielded" in first and second["yielded"]["load"] < first["yielded"]["load"]:
        out["yielded"] = second["yielded"]
    return out


def _severity(report: dict) -> float:
    """How strong a joint is, to set two against each other: the load it fails at, or, with no strength stated, the less the higher its largest stress on a net section."""
    if report["failure"] is not None:
        return report["failure"]["load"]
    return -max((row[side].get("peak", row[side].get("average", 0.0)) for row in report["rows"] for side in SIDES if side in row), default=0.0)


def _width_came(joint: Bolted, settled: dict) -> dict:
    """`settled` with what else the width, or the bolts across it, hangs on where nobody stated it: the distance to the sides, how it was worked, or a lone bolt's spacing.
    Only the working of the joint's own width is said to be the width's: the strip a load is given on says nothing of how wide the joint is."""
    length = joint.system["length"][0]
    work = (joint.data.get("worked_from") or {}).get("layout.width")
    worked = {} if work is None or joint.width is None else {"worked": _tidy(joint.width / length), "from": work}
    if joint.settled.width is not None or joint.settled.bolts is not None:
        return settled | {"side": _tidy(joint.layout["side_distance"] / length)} | (worked if joint.settled.width is None else {})
    if settled or joint.width is None:
        return settled
    if worked:
        return worked
    return {} if joint.width_each is None else {"each": _tidy(joint.width_each / length)}


def _wide(joint: Bolted) -> dict:
    """What every yes says it stands on (ADR-0236 amendment 14), whoever gave it and whatever became of the joint since: the width with the bolts in each row across it, or, where
    the joint is worked on one spacing and not on a width of its own, that spacing with the bolts on it. No `width` and no `each`: the joint is worked on none."""
    length, counts = joint.system["length"][0], [row.get("bolts") for row in joint.rows]
    width = next((value for value in (joint.width, joint.width_kept, joint.width_taken) if value is not None), None)
    if joint.open:
        return {"bolts": list(joint.across)}
    if width is None or joint.width_each is not None or None in counts:
        return {"each": _tidy(joint.strip / length), "bolts": list(joint.across)}
    return {"width": _tidy(width / length), "bolts": counts}


def _strengths_used(joint: Bolted) -> list[dict]:
    """Every strength the joint is worked with, whoever gave it, and how it was worked where the message does not give it (ADR-0236 amendment 16). `taken`: a metal's strength in
    tension that is its strength in bearing too, as none was stated."""
    told, stress = joint.data.get("worked_from") or {}, joint.system["stress"][0]
    held = [(side, f"members.{side}.{key}", key, joint.members[side].get(key)) for side in joint.sides for key in STRENGTHS if not (key == "bearing_strength" and side in joint.bearing_taken)]
    held += [("bolt", "bolt.shear_strength", "shear_strength", joint.bolt.get("shear_strength"))]
    return [{"of": of, "kind": key.removesuffix("_strength"), "value": value / stress} | ({"from": told[path]} if path in told else {})
            | ({"taken": True} if key == "tension_strength" and of in joint.bearing_taken else {}) for of, path, key, value in held if value is not None]


def _parts(joint: Bolted) -> dict:
    """What each part is in the joint, with the name and the kind of material the plan holds for it, which stand beside its strengths."""
    rows = [(side, joint.place(side), joint.members[side]) for side in joint.sides] + [("bolt", "the bolts", joint.bolt)]
    return {of: {"is": place, **{key: row[key] for key in ("name", "material") if row.get(key)}} for of, place, row in rows}


def _worked(joint: Bolted, level: float | None = None) -> dict:
    """The joint's answer in its own units: the load it fails at and what fails first, every check's load, each row's bolt load and stresses
    under the load stated (or at the failure load where none is), all on half of the joint where its loads are counted so (`half`), the layout beside the design rules, and what was assumed or left out. `level`: another failure load, in SI, to set what is not checked against and to
    work the stresses at where no load is stated."""
    system = joint.system
    stress, length, unit = system["stress"][0], system["length"][0], system["N"][0]
    force, force_unit = FORCES[system["N"][1]]
    if joint.open:  # with no width every load is a force
        unit = force
    if joint.half:  # every load below is then on half of the joint: half of the whole's
        unit, force = 2 * unit, 2 * force
    shares, inner_moved, outer_moved = joint.shares()
    checks = joint.checks(shares)

    def worst(found: list[dict]) -> dict | None:
        found = [check for check in found if check["load"] is not None]
        return min(found, key=lambda check: check["load"]) if found else None

    def words(check: dict) -> str:
        if check["mode"] == "bolt_shear":
            return "shear of the bolts"
        return f"{ {'bearing': 'bearing', 'net_section': 'tension across the holes', 'shear_out': 'shear-out behind the holes'}[check['mode']]} in {joint.called(check['member'])}"

    first = worst(checks)
    at = joint.load if joint.load is not None else level if level is not None else first["load"] if first else None
    several = len(joint.rows) > 1
    halves = joint.planes == 2 and joint.kind == "joint"

    def shown(check: dict) -> dict:
        out = {"mode": check["mode"], "member": check["member"], "row": check["row"], "words": words(check), "load": check["load"] / unit, "strength": check["strength"] / stress}
        if joint.width is not None:
            out["force"] = check["load"] * joint.width / force
        if joint.half:
            out["on_whole"] = 2 * check["load"] / unit
        elif halves:
            out["on_half"] = check["load"] / 2 / unit  # what an engineer who works half of a symmetric joint calls its load
        if check.get("concentration") is not None and joint.concentrations(check["member"])[1] not in ("average", "yielded"):
            out["concentration"] = check["concentration"]
        if joint.load is not None:
            out |= {"stress": check["stress"] * joint.load / stress, "margin": check["load"] / joint.load - 1}
        return out

    lowest = {}
    for check in checks:
        key = (check["mode"], check["member"])
        if check["load"] is not None and (key not in lowest or check["load"] < lowest[key]["load"]):
            lowest[key] = check
    order = [shown(check) for check in sorted(lowest.values(), key=lambda check: check["load"])]

    def row(number: int) -> dict:
        share, count = shares[number - 1], joint.across[number - 1]
        out = {"row": number, "bolts": count, "share": share}
        if at is None:
            return out
        out["bolt_load"] = at * joint.strip * share / count / force
        if joint.shear_stated:
            out["bolt_shear"] = at * joint.strip * share / count / (joint.planes * math.pi * joint.bolt["diameter"]**2 / 4) / stress
        for side in joint.sides:
            mine = {check["mode"]: check for check in checks if check["row"] == number and check["member"] == side}
            net = mine["net_section"]
            out[side] = {"load": at * joint.carried(side, shares)[number - 1] / unit, "bearing": mine["bearing"]["stress"] * at / stress}
            if net["average"] is not None:
                out[side]["average"] = net["average"] * at / stress
            if net["concentration"] is not None and net["stress"] is not None and joint.concentrations(side)[1] not in ("average", "yielded"):
                out[side] |= {"concentration": net["concentration"], "peak": net["stress"] * at / stress}
        return out

    unchecked = _unchecked(joint, checks, level if level is not None else None if first is None else first["load"])
    left_out, asks = _not_checked(joint, unchecked)
    report = {
        "kind": joint.kind, "shear": joint.shear, "names": {side: joint.called(side) for side in SIDES},
        "units": {"length": system["length"][1], "stress": system["stress"][1], "load": force_unit if joint.open else system["N"][1], "force": force_unit},
        "strip": {"width": None if joint.open else joint.strip / length, "across": joint.across, "whole": joint.strip == joint.layout.get("width") and joint.counted},
        "failure": None if first is None else shown(first),
        "checks": order, "not_checked": left_out, "asks": asks,
        "at": None if at is None else {"load": at / unit, "what": "applied" if joint.load is not None else "failure"} | ({} if joint.width is None else {"force": at * joint.width / force})
        | ({} if joint.open else {"strip_force": at * joint.strip / force}) | ({"stated": "force"} if joint.force_stated else {}),
        "rows": [row(number) for number in range(1, len(joint.rows) + 1)],
        "rules": _rules(joint), "assumptions": _assumptions(joint),
    }
    if unchecked:
        report["unchecked"] = [{key: value / (stress if key in ("below", "needed") else length) if isinstance(value, float) else value for key, value in entry.items()} for entry in unchecked]
        report["at_most"] = any(not entry["kept"] for entry in unchecked)  # the failure load is then the most it can carry: one of these may come first
    if joint.factor > 1:
        report["safety"] = {"factor": joint.factor}
        if first is not None:
            report["safety"]["allows"] = first["load"] / joint.factor / unit
            if joint.load is not None:
                ratio = first["load"] / joint.load / joint.factor
                report["safety"] |= {"margin": 0.0 if abs(ratio - 1) < KEPT_CLOSE else ratio - 1, "kept": keeps(ratio)}
    if joint.bearing_taken:
        report["bearing_taken"] = [joint.called(side) for side in joint.bearing_taken]
    lowered = [side for side in joint.sides if joint.relieved(side) and joint.concentrations(side)[1] == "stated" and joint.concentrations(side)[0][0] < joint.members[side]["concentration"]]
    if lowered:  # an engineer's own stress concentration that is not worked with as it stands
        report["relieved"] = [{"member": joint.called(side), "side": side, "stated": joint.members[side]["concentration"], "used": joint.concentrations(side)[0][0]} for side in lowered]
    if joint.half:
        report["half"] = True
    if joint.one_line:
        report["one_line"] = True
    if joint.width_kept is not None:
        report["settled"] = {"kept": joint.width_kept / length}
    elif joint.width_taken is not None or joint.settled.width is not None or joint.settled.bolts is not None:
        report["settled"] = {"taken": joint.width_taken / length} if joint.width_taken is not None else {"width": _tidy(joint.settled.width)} if joint.settled.width is not None else {"bolts": joint.settled.bolts}
    if came := _width_came(joint, report.get("settled", {})):
        report["settled"] = came
    report["wide"] = _wide(joint)
    report |= {"strengths": _strengths_used(joint), "parts": _parts(joint), "change_said": joint.data.get("change_said") is True}
    evened = [check | {"load": check["load"] * (check["concentration"] if check["mode"] == "net_section" and joint.members[check["member"]].get("material") == "metal"
                                                and joint.concentrations(check["member"])[1] in CONCENTRATIONS else 1.0)} for check in checks if check["load"] is not None]
    if first is not None and worst(evened)["load"] > first["load"] * (1 + _CLOSE):
        report["yielded"] = {"load": worst(evened)["load"] / unit, "words": words(worst(evened))}  # with the stress evened out at a metal's holes
    if joint.width is not None:
        report["width"] = joint.width / length
    if several:
        report["spread"] = max(share / count for share, count in zip(shares, joint.across)) * sum(joint.across)
        report["shared"] = EQUAL if joint.method == EQUAL else "stiffness" if joint.springs else "stated"
    if several and joint.springs:
        report["stiffness"] = {"method": "stated" if "stiffness" in joint.bolt else joint.method, "bolt": joint.bolt_stiffness() / unit,
                               "words": "as stated" if "stiffness" in joint.bolt else METHOD_WORDS[joint.method],
                               "inner": [value / unit for value in joint.member_stiffness("inner")], "outer": [value / unit for value in joint.member_stiffness("outer")]}
        if at is not None:
            scale = at * joint.strip / length
            report["movement"] = {"inner": [value * scale for value in inner_moved], "outer": [value * scale for value in outer_moved]}
        if len(joint.rows) <= MATRIX_ROWS:
            report["matrix"] = _matrix(joint, at, force)
        if joint.planes == 2 and "stiffness" not in joint.bolt:
            other = METHODS[1 - METHODS.index(joint.method)]
            shares2 = joint.shares(other)[0]
            second = worst(joint.checks(shares2))
            report["other"] = {"method": other, "words": METHOD_WORDS[other], "bolt": joint.bolt_stiffness(other) / unit, "shares": shares2,
                               **({} if at is None else {"bolt_loads": [at * joint.strip * share / count / force for share, count in zip(shares2, joint.across)]}),
                               **({} if second is None else {"failure": shown(second)})}
    if joint.kind == "patch":
        ends = [joint.edge(side) for side in SIDES]
        report["patch"] = {"rows_each_side": len(joint.rows)}
        if joint.covers is not None:
            report["patch"]["hole"] = joint.covers / length
            if None not in ends and len(joint.spacings) == len(joint.rows) - 1:  # the skin's own end is the edge of the hole
                report["patch"]["length"] = (joint.covers + 2 * (sum(ends) + sum(joint.spacings))) / length
        if joint.counted:
            report["patch"]["bolts"] = 2 * sum(row["bolts"] for row in joint.rows)
        skin = joint.members["inner"].get("tension_strength")
        if skin is not None and first is not None and not joint.open and "inner" in joint.sides:
            report["patch"]["of_whole_skin"] = first["load"] / (skin * joint.members["inner"]["thickness"])
    report["drawing"] = None if joint.open or len(joint.sides) < 2 or len(joint.spacings) < len(joint.rows) - 1 else _drawing(joint)
    return report


def _matrix(joint: Bolted, at: float | None, force: float) -> dict:
    """The joint's stiffness matrix with one point held, and the movement of every point that is free, in the joint's units: on half of the
    joint where the engineer counts its loads so, which halves every stiffness and leaves the movements as they are."""
    points, matrix, moved = joint.matrix()
    length = joint.system["length"][0]
    scale = force / length  # `force` is twice its unit where the loads are on half
    unit_of = lambda value: float(value) / scale  # noqa: E731
    out = {"held": joint.held, "half": joint.half, "points": [{"member": side, "row": row} for side, row in points], "rows": [[unit_of(value) for value in line] for line in matrix],
           "bolt": [unit_of(joint.bolt_stiffness() * count) for count in joint.across],
           **{side: [unit_of(value) for value in joint.member_stiffness(side)] for side in SIDES}}
    if at is not None:
        out |= {"force": at * joint.strip / force, "movement": [value * at * joint.strip / length for value in moved]}
    return out


def _drawing(joint: Bolted) -> dict:
    """What the drawing needs, in the joint's length unit: thicknesses, the rows' places along the load from the first, the holes across."""
    length = joint.system["length"][0]
    along, places = 0.0, [0.0]
    for spacing in joint.spacings:
        along += spacing
        places.append(along)
    pitch = joint.layout.get("pitch")
    return {"inner_thickness": joint.members["inner"]["thickness"] / length, "outer_thickness": joint.members["outer"]["thickness"] / length, "bolt": joint.bolt["diameter"] / length,
            "hole": joint.hole / length, "rows": [place / length for place in places], "strip": joint.strip / length, "across": joint.across,
            "pitch": None if pitch is None else pitch / length, "end": None if joint.edge("inner") is None else joint.edge("inner") / length,
            "covers": None if joint.covers is None else joint.covers / length,
            **({} if joint.edge("outer") == joint.edge("inner") else {"outer_end": None if joint.edge("outer") is None else joint.edge("outer") / length})}


# --------------------------------------------------------------------------------------------------------------- a joint stated in values

_GROUPS = {"members": {**MEMBER_KEYS, "half_thickness": "length"}, "bolt": BOLT_KEYS, "layout": LAYOUT_KEYS, "patch": PATCH_KEYS, "rows": ROW_KEYS,
           "applied": {"load": "N", "force": "force", "width": "length", "width_is": WIDTH_IS, "on": HALVES}, "safety": SAFETY_KEYS, "stiffness": STIFFNESS_KEYS, "concentration": CONCENTRATION_KEYS}
DIAMETERS = "D"  # a length stated as so many bolt diameters: W = 5d is 5 D


def bolted_path(path: object) -> tuple[str, object, str] | None:
    """A path a description states, read: ("units" | "shear" | "kind", None, itself), ("members", "inner" | "outer" | "all", key),
    ("rows", None, "count"), ("rows", n from 1 | "all", key), or (table, None, key) for the other tables; None for any other."""
    parts = path.split(".") if isinstance(path, str) else []
    if parts in (["units"], ["shear"], ["kind"]):
        return parts[0], None, parts[0]
    if parts == ["rows", "count"]:
        return "rows", None, "count"
    if len(parts) == 3 and parts[0] == "members" and parts[1] in (*SIDES, "all") and parts[2] in _GROUPS["members"]:
        return "members", parts[1], parts[2]
    if len(parts) == 3 and parts[0] == "rows" and parts[2] in ROW_KEYS and (parts[1] == "all" or parts[1].isdigit() and 1 <= int(parts[1]) <= MAX_ROWS):
        return "rows", "all" if parts[1] == "all" else int(parts[1]), parts[2]
    if len(parts) == 2 and parts[0] in ("bolt", "layout", "patch", "applied", "safety", "stiffness", "concentration") and parts[1] in _GROUPS[parts[0]]:
        return parts[0], None, parts[1]
    return None


def bolted_kind(path: object) -> object:
    """What a path's value is: a quantity of units.py, "force", "count", "ratio", "share", a tuple of its allowed words, or None for a name."""
    table, _index, key = bolted_path(path)
    return {"units": tuple(UNIT_SYSTEMS), "shear": SHEARS, "kind": KINDS}[table] if table == key else "count" if key == "count" else _GROUPS[table][key]


def _in_units(data: dict, units: str) -> dict:
    """The table in another unit system, stating the same joint."""
    old, new, out = UNIT_SYSTEMS[data["units"]], UNIT_SYSTEMS[units], copy.deepcopy(data)
    out["units"] = units

    def convert(row: object, keys: dict) -> None:
        for key, kind in keys.items():
            if isinstance(row, dict) and isinstance(kind, str) and kind in old and isinstance(row.get(key), (int, float)):
                row[key] = _tidy(row[key] * old[kind][0] / new[kind][0])

    for row in (out.get("members") or {}).values():
        convert(row, MEMBER_KEYS)
    for row in out.get("rows") or []:
        convert(row, ROW_KEYS)
        if "bolt_load" in row:
            row["bolt_load"] = _tidy(row["bolt_load"] * FORCES[old["N"][1]][0] / FORCES[new["N"][1]][0])
    for name in ("bolt", "layout", "patch"):
        convert(out.get(name), _GROUPS[name])
    convert(out.get("applied"), {"load": "N"})
    if "force" in (out.get("applied") or {}):
        out["applied"]["force"] = _tidy(out["applied"]["force"] * FORCES[old["N"][1]][0] / FORCES[new["N"][1]][0])
    if "strip" in (out.get("applied") or {}):
        out["applied"]["strip"] = _tidy(out["applied"]["strip"] * old["length"][0] / new["length"][0])
    return out


MOST_STRENGTH = 1e10  # Pa: above the strength of any material, a carbon fibre's included. One stated above it is in the wrong unit
MOST_METAL = 2.8e9  # Pa: above the strength in tension of any plate of metal, a maraging steel's included
MODULUS_RANGE = (1e8, 1.5e12)  # Pa: below it is a foam or a rubber, or a value in the wrong unit, and above it nothing


def _part(name: str, index: object, key: str) -> str:
    """The material value a path states, in words."""
    of = "the bolts'" if name == "bolt" else {"inner": "the inner plate's", "outer": "the outer plate's"}.get(index, "the plates'")
    return f"{of} {({'tension_strength': 'strength in tension', 'bearing_strength': 'strength in bearing', 'shear_strength': 'shear strength'}).get(key, key)}"


def _credible(kind: str, value: float, what: str, said: str) -> None:
    """Refuse a strength or a modulus that no material has: its unit was mistaken, and it is asked for again rather than worked with."""
    if kind == "stress" and value > MOST_STRENGTH or kind == "modulus" and not MODULUS_RANGE[0] <= value <= MODULUS_RANGE[1]:
        words = f"{said} is far {"below a metal's or a composite's" if kind == 'modulus' and value < MODULUS_RANGE[0] else "above any material's"}"
        raise MissingValues(f"{what[0].upper()}{what[1:]} is not usable: {words}", [f"{what} ({words})"])


def _holes(bolt: dict, before: dict, said: str | None, unit: str) -> None:
    """The hole another bolt goes in, written into `bolt`, with `before` the bolt as it was. The holes there are can stay ("kept") or be drilled anew with
    the clearance the bolt before had ("new"); where nothing says which ("open") both are kept, the one not used as `hole_other`, and `bolted_report`
    takes the weaker. A bolt that does not go in the holes there are has new ones. Holes said to stay do so for the next bolt too."""
    changed = bolt["diameter"] != before["diameter"]
    if (said is None and not changed) or (said in (None, "new") and "hole_diameter" not in before):  # with no hole stated each bolt is taken in a hole of its own size
        return
    if not changed and "holes" not in before:
        return
    held, hole = before.get("holes"), before.get("hole_diameter", before["diameter"])
    there, drilled = (hole, before["hole_other"]) if held == "kept" else (before["hole_other"], hole) if held == "open" else (hole, hole)
    if held == "new" and not changed:
        there = before["hole_other"]
    said, new = said or ("kept" if held == "kept" else "open"), max(_tidy(drilled + bolt["diameter"] - before["diameter"]), bolt["diameter"])
    for key in ("holes", "hole_other"):
        bolt.pop(key, None)
    fits = there >= bolt["diameter"] * (1 - 1e-9)
    if said == "kept" and not fits:
        raise ValueError(f"A bolt of {bolt['diameter']:.6g} {unit} does not go in a hole of {there:.6g} {unit}")
    if abs(there - new) <= 1e-9 * there:
        bolt["hole_diameter"] = there
    elif said == "kept":
        bolt |= {"hole_diameter": there, "holes": "kept", "hole_other": new}
    else:
        bolt |= {"hole_diameter": new, "holes": said if fits else "new", "hole_other": there}


PARTS = ("share", "bolt_load")  # what is stated of how the rows share the load


def _pattern(table: dict) -> tuple:
    """What the bolts' parts of the load hang on: the rows, the bolts in each, and the width each has."""
    table = across_filled(table)
    layout = table.get("layout") or {}
    return tuple(row.get("bolts") for row in table.get("rows") or []), layout.get("pitch"), layout.get("width")


def as_shares(data: dict) -> dict:
    """The table with the load on each bolt kept as the row's share of the load, and with that load stated: what "9, 6 and 5 kN on the rows" is
    once the joint is another. The same table where no bolt's load is stated, or where one is missing and the whole load is too."""
    known = across_filled(data)
    rows, layout, applied = known.get("rows") or [], known.get("layout") or {}, data.get("applied") or {}
    if not any("bolt_load" in row for row in rows):
        return data
    counts = [row.get("bolts") for row in rows]
    counted = None not in counts and ("width" in layout or len(set(counts)) == 1)
    system = UNIT_SYSTEMS[data["units"]]
    strip = layout["width"] if counted and "width" in layout else layout.get("pitch")  # as `Bolted._rows`
    across = [count or 1 for count in counts] if strip is None or counted and "width" in layout else [1] * len(rows)
    taken = [None if "bolt_load" not in row else row["bolt_load"] * count for row, count in zip(rows, across)]
    out = copy.deepcopy(data)
    if applied.get("load") is None and applied.get("force") is None:
        if None in taken:
            return data
        # the kN on the bolts add up to a force where the whole joint is known, by its width or by two bolts or more across it: that force stays
        # on a narrower joint. Of a spacing alone only one line of a longer pattern is known, and what stays is its load per unit width
        across_all = 1 if strip is None else layout["width"] / strip if "width" in layout else counts[0] if counted and counts[0] > 1 else None
        out["applied"] = applied | ({"force": _tidy(sum(taken) * across_all)} if across_all else {"load": _tidy(sum(taken) * FORCES[system["N"][1]][0] / (strip * system["length"][0]) / system["N"][0])})
        total = sum(taken)
    elif applied.get("load") is not None:
        if strip is None:
            return data
        total = applied["load"] * system["N"][0] * strip * system["length"][0] / FORCES[system["N"][1]][0]
    else:
        whole = applied.get("strip") or layout.get("width") or (layout["pitch"] * counts[0] if "pitch" in layout and counted else strip)
        total = applied["force"] if strip is None else applied["force"] * strip / whole
    for row, load in zip(out["rows"], taken):
        if row.pop("bolt_load", None) is not None:
            row["share"] = _tidy(load / total)
    return out


OF_A_PLATE = ("name", "material", "modulus", "tension_strength", "bearing_strength", "shear_strength", "concentration")
OF_A_BOLT = ("name", "modulus", "shear_strength", "stiffness")


def bolted_left_behind(data: dict | None, table: dict, entries: list[dict], whole: bool = False) -> dict[tuple[str, str | None], dict[str, object]]:
    """What each plate and the bolts held of the material they had before `entries` made `table` of `data`, by part, in the table's units
    (`another_material.left_behind`): these values are not the new material's, and are not used."""
    if whole or not data or data.get("units") not in UNIT_SYSTEMS:
        return {}
    before, paths = _in_units(data, table["units"]), [bolted_path(entry["path"]) for entry in entries]
    lacks = " ".join(bolted_missing(data))
    out = {}
    for part, held, now, belongs in (*((("members", side), (before.get("members") or {}).get(side) or {}, (table.get("members") or {}).get(side) or {}, OF_A_PLATE) for side in SIDES),
                                     (("bolt", None), before.get("bolt") or {}, table.get("bolt") or {}, OF_A_BOLT)):
        stated = {key for name, index, key in paths if name == part[0] and index in (part[1], "all")}
        left = left_behind(held, now, stated, belongs, kinds=("material",), lacked="modul" in lacks)
        if left:
            out[part] = {key: held[key] for key in left}
    return out


def describe_bolted(data: dict | None, entries: list[dict], whole: bool = False, keep: bool = False) -> dict:
    """The bolted joint a description gives (`_worked_out`). A plate or a bolt of another material leaves what was given for the one before
    (`bolted_left_behind`): a strength is one material's, and without one its check is left out and named. `keep` holds those values, for one input
    varied on purpose while the rest stands still."""
    table = _worked_out(data, entries, whole)
    for (name, side), left in ({} if keep else bolted_left_behind(data, table, entries, whole)).items():
        row = table[name] if side is None else table[name][side]
        for key in left:
            row.pop(key, None)
    return table


def _worked_out(data: dict | None, entries: list[dict], whole: bool = False) -> dict:
    """The bolted joint a description gives (`_described`). The parts of the load that were stated for its rows are those of the joint they were
    stated of (ADR-0236 amendment 3): where the rows, the bolts in them or the width each has change and the parts are not stated anew, the
    load stays as it was, each row keeps its share of it, and with another number of rows, or of bolts in one row alone, the shares are no longer
    known: the bolts' and the plates' stiffness decides them, or one row takes it all."""
    table = _described(data, entries, whole)
    before = (data or {}).get("rows") or []
    if whole or not any(part in row for row in before for part in PARTS):
        return table
    told = {path[1] for path in (bolted_path(entry["path"]) for entry in entries) if path[0] == "rows" and path[2] in PARTS}
    old = _pattern(_in_units(data, table["units"]))
    new = _pattern(table)
    changed = len(old[0]) != len(new[0]) or any(a is not None and a != b for a, b in zip((*old[0], *old[1:]), (*new[0], *new[1:])))
    if not changed or "all" in told:
        return table
    if not told:
        table = _described(as_shares(data), entries, whole)
    grown = {None if a is None or b is None else b / a for a, b in zip(old[0], new[0])}
    if len(old[0]) != len(new[0]) or len(grown) > 1:
        for number, row in enumerate(table["rows"], 1):
            for part in PARTS if number not in told else ():
                row.pop(part, None)
    return table


def _described(data: dict | None, entries: list[dict], whole: bool = False) -> dict:
    """The bolted joint a description gives, as a new table: each entry a path (`bolted_path`), a value and the unit it was written in
    (None: the table's own). `whole` starts from no joint, keeping only the units; otherwise what is not stated is kept. A length may be
    stated in bolt diameters (the unit "D"), a plate by half its thickness, a load as a force on a width, or on one half of a joint in
    double shear: each is worked out here, never by whoever reads the sentence. A load of 0 takes the load off, and a factor of safety of 1 the factor. A bolt
    of another diameter goes in the holes there are or in new ones (`_holes`), unless the hole is stated with it."""
    stated: dict[tuple, dict] = {}
    for entry in entries:
        path = bolted_path(entry.get("path"))
        if path is None:
            raise ValueError(f"{entry.get('path')!r} is not a value of a bolted joint")
        if path in stated and (entry["value"], entry.get("unit")) != (stated[path]["value"], stated[path].get("unit")):
            raise ValueError(f"{entry['path']} is stated twice, as {stated[path]['value']} and as {entry['value']}")
        stated[path] = entry
    units = stated.pop(("units", None, "units"), {}).get("value") or (data or {}).get("units")
    if units not in UNIT_SYSTEMS:
        raise ValueError(f"The units are one of {', '.join(UNIT_SYSTEMS)}, got {units!r}")
    table = {"units": units} if whole or not data else _in_units(data, units)
    system = UNIT_SYSTEMS[units]

    def value_of(path: tuple, entry: dict) -> object:
        name, _index, key = path
        kind, value, unit = bolted_kind(entry["path"]), entry["value"], entry.get("unit")
        where = f"The {'' if name == key else name.rstrip('s') + ' '}{key.replace('_', ' ')}"
        if kind is None or isinstance(kind, tuple) or kind in ("count", "ratio"):
            if unit is not None:
                raise ValueError(f"{where} is written with no unit")
            return _name(value, where) if kind is None else _choice(value, where, kind) if isinstance(kind, tuple) else _count(value, where, MAX_ACROSS if key == "bolts" else MAX_ROWS) \
                if kind == "count" else _number(value, where)
        number = _number(value, where, positive=kind not in ("N", "force", "share") or key in ("stiffness", "bolt_load"))
        if kind == "share":
            if unit not in (None, "%", "percent"):
                raise ValueError(f"{where} is a share, as a ratio or a percentage, not in {unit!r}")
            return number if unit is None else _tidy(number / 100)
        if kind == "force":
            if unit not in FORCE_UNITS:
                raise ValueError(f"{where} is stated with its unit: {', '.join(FORCE_UNITS)}")
            return number * FORCE_UNITS[unit] if key != "bolt_load" else _tidy(number * FORCE_UNITS[unit] / FORCES[system["N"][1]][0])
        if kind == "length" and unit == DIAMETERS:
            diameter = (table.get("bolt") or {}).get("diameter")
            if path == ("bolt", None, "diameter") or diameter is None:
                raise MissingValues("A length is stated in bolt diameters, so the bolts' diameter is needed", ["the bolts' diameter"])
            return _tidy(number * diameter)
        if unit is None:
            _credible(kind, number * system[kind][0], _part(name, _index, key), f"{number:g} {system[kind][1]}")
            return number
        if unit not in units_of(kind):
            raise ValueError(f"{where} is in {unit!r}, which is not one of its units: {', '.join(units_of(kind))}")
        _credible(kind, to_si(number, unit, kind), _part(name, _index, key), f"{number:g} {unit}")
        return _tidy(to_si(number, unit, kind) / system[kind][0])

    diameter, before = stated.get(("bolt", None, "diameter")), dict(table.get("bolt") or {})
    if diameter is not None:  # first, as other lengths may be stated in it
        table["bolt"] = (table.get("bolt") or {}) | {"diameter": value_of(("bolt", None, "diameter"), diameter)}
    holes = stated.pop(("bolt", None, "holes"), None)
    if ("bolt", None, "hole_diameter") in stated:  # a hole that is stated stands
        for key in ("holes", "hole_other"):
            (table.get("bolt") or {}).pop(key, None)
    elif before.get("diameter") is not None and "bolt" in table:
        _holes(table["bolt"], before, None if holes is None else value_of(("bolt", None, "holes"), holes), system["length"][1])
    count = stated.pop(("rows", None, "count"), None)
    if count is not None:
        wanted, rows = value_of(("rows", None, "count"), count), table.get("rows") or []
        alike = rows[0] if rows else {}  # a row added is like the first, and the row that was last is as far from it as the first two are
        table["rows"] = [alike | rows[number] if number < len(rows) else dict(alike) for number in range(wanted)]
    loads: dict[str, object] = {}
    said_on = stated.get(("applied", None, "on"))
    on_half = (said_on["value"] if said_on else (table.get("applied") or {}).get("on")) == "half" and (stated.get(("shear", None, "shear")) or {"value": table.get("shear")})["value"] == "double"
    for path in sorted(stated, key=lambda path: path[1] != "all"):  # what is said of all of them first, then of one
        (name, index, key), value = path, value_of(path, stated[path])
        if name == key:
            table[key] = value
            if key == "kind" and value != "patch":
                table.pop("patch", None)
        elif name == "applied":
            loads[key] = value
        elif name == "safety":
            table["safety"] = {"factor": _factor(value)}
            if value == 1:
                table.pop("safety")
        elif name == "members":
            for side in SIDES if index == "all" else (index,):
                member = table.setdefault("members", {}).setdefault(side, {})
                member["thickness" if key == "half_thickness" else key] = _tidy(2 * value) if key == "half_thickness" else value
        elif name == "rows":
            rows = table.setdefault("rows", [])
            if not rows and index == "all":
                raise MissingValues("The number of rows is needed", ["how many rows of bolts there are"])
            if index != "all" and index > len(rows):
                rows.extend({} for _ in range(index - len(rows)))
            for row in rows if index == "all" else (rows[index - 1],):
                row[key] = _tidy(2 * value) if key == "bolt_load" and on_half else value  # a bolt's load on half of the joint is half of the bolt's
        else:
            table.setdefault(name, {})[key] = value
    for side in SIDES:  # a strength in the wrong unit that some fibre has, and no metal
        member, entry = (table.get("members") or {}).get(side) or {}, stated.get(("members", side, "tension_strength")) or stated.get(("members", "all", "tension_strength"))
        if entry and member.get("material") == "metal" and member["tension_strength"] * system["stress"][0] > MOST_METAL:
            what, words = _part("members", side if ("members", side, "tension_strength") in stated else "all", "tension_strength"), f"{entry['value']:g} {entry.get('unit') or system['stress'][1]} is far above any metal's"
            raise MissingValues(f"{what[0].upper()}{what[1:]} is not usable: {words}", [f"{what} ({words})"])
    if ("layout", None, "edge_distance") in stated:  # said of the plates alike: a plate's own from before is not kept beside it
        for side in SIDES:
            if ("members", side, "edge_distance") not in stated and ("members", "all", "edge_distance") not in stated:
                ((table.get("members") or {}).get(side) or {}).pop("edge_distance", None)
    if not whole and data:
        _width_held(_in_units(data, units), table, {key for name, _index, key in stated if name == "layout"} | ({"width"} if loads.get("width_is") == "joint" and "width" in loads else set()))
    told_across = any(name == "layout" and key in ("width", "pitch") or name == "rows" and key == "bolts" for name, _index, key in stated)  # else what does not agree is still to be asked about
    never_counted = "width" not in (table.get("layout") or {}) and (None in [row.get("bolts") for row in (data or {}).get("rows") or [{}]] or {row.get("bolts") for row in table.get("rows") or []} == {1})
    # the sides were told of whatever number there is, and one bolt has no other to be spaced from: both hold until they are told anew
    if not whole and "side_distance" in (table.get("layout") or {}) and ("layout", None, "side_distance") not in stated and told_across and not never_counted and _across(table)[2:] != (None, False):
        table["layout"].pop("side_distance")  # another width, spacing or number of bolts than it was stated with: it is no longer known
    _came_from(table, stated)
    if table.get("rows"):
        table["rows"][-1].pop("spacing", None)  # nothing follows the last row
    if ("bolt", None, "stiffness") in stated:
        table.pop("stiffness", None)
    elif any(name == "stiffness" for name, _index, _key in stated):
        (table.get("bolt") or {}).pop("stiffness", None)
    for side in SIDES if any(name == "concentration" and key == "method" for name, _index, key in stated) else ():
        if (("members", side, "concentration") not in stated) and (("members", "all", "concentration") not in stated):
            ((table.get("members") or {}).get(side) or {}).pop("concentration", None)
    if table.get("shear") != "double" and "on" in (table.get("applied") or {}) and "on" not in loads:
        table["applied"].pop("on")
    if loads:
        _applied(table, loads, system)
        told = {(name, key) for name, _index, key in stated}
        carried = [row.get("bolt_load", 0.0) * (row.get("bolts") or 1) for row in table.get("rows") or []]
        if {"load", "force"} & set(loads) and ("rows", "bolt_load") not in told and sum(carried) > 0:  # another load: the bolts keep their parts of it
            for row, taken in zip(table["rows"], carried):
                if row.pop("bolt_load", None) is not None:
                    row["share"] = _tidy(taken / sum(carried))
    if not table.get("applied", True):
        table.pop("applied")
    return table


def _applied(table: dict, loads: dict, system: dict) -> None:
    """The load a description states, as the table keeps it: per unit width of the whole joint, or as the total force it is stated as, which is
    then the same whatever width, spacing or number of bolts the joint is given afterwards. A force given with a width is one or the other by what
    that width is (`width_is`): the joint's, or each strip's. Where that is not said the width is kept beside the force as `strip`, both readings being the same until the
    joint's width is another (`force_unclear`); a width beside another that the joint has is a strip's."""
    if "load" in loads and "force" in loads:
        raise ValueError("The load is stated once: per unit width, or as a total force")
    twice = loads.get("on", (table.get("applied") or {}).get("on")) == "half"  # once counted on half, the next load is too, until the sentence says otherwise
    if twice and table.get("shear") != "double":
        raise ValueError("Only a joint in double shear has two halves for the load to be on")
    held, whole, key = {"on": "half"} if twice else {}, (table.get("layout") or {}).get("width"), "load"
    before, says = table.get("applied") or {}, loads.get("width_is")
    open_still = "force" in before and "strip" in before and "load" not in before
    on_width = loads.get("width", before.get("strip") if open_still else None)
    if "force" not in loads and "load" not in loads and open_still and (says in WIDTH_IS[:2] or "width" in loads and abs(loads["width"] - before["strip"]) <= 1e-6 * before["strip"] and says != "unclear"):
        # what was asked is answered, by a word or by the strip's width said again: the force that is held is one or the other
        if says == "joint":
            table["applied"] = {"force": before["force"]} | held
            if whole is None:
                table.setdefault("layout", {})["width"] = before["strip"]
        else:
            table["applied"] = {"load": _tidy(before["force"] * FORCES[system["N"][1]][0] / (before["strip"] * system["length"][0]) / system["N"][0])} | held
        return
    if "force" in loads and says == "strip" and on_width is None:
        raise MissingValues("The force is on each strip of the joint's width, and how wide a strip is is not stated", ["the width of each strip the force is on"], table)
    if "load" in loads:
        load = loads["load"]
    elif "force" in loads and on_width is not None and (says == "strip" or says is None and whole is not None and abs(on_width - whole) > 1e-9 * whole and "width" in loads):  # "30 kN on every 100 mm"
        load = _tidy(loads["force"] / (on_width * system["length"][0]) / system["N"][0])
    elif "force" in loads:
        key, load = "force", _tidy(loads["force"] / FORCES[system["N"][1]][0])
        if on_width is not None and (says == "unclear" or says is None and (whole is None or "width" not in loads)):
            held = held | {"strip": on_width}
        elif on_width is not None and says == "joint" and whole is None:
            table.setdefault("layout", {})["width"] = on_width
    else:
        if twice:
            table["applied"] = (table.get("applied") or {}) | held
        elif "on" in loads:
            (table.get("applied") or {}).pop("on", None)
        return
    if load:
        table["applied"] = {key: _tidy(2 * load) if twice else load} | held
    elif twice:
        table["applied"] = {"on": "half"}
    else:
        table.pop("applied", None)


def _hole_words(bolt: dict, unit: str) -> list[str]:
    """Which holes another bolt goes in, for the step that puts it in: "in the 9 mm holes there are"."""
    hole, other, held = bolt.get("hole_diameter"), bolt.get("hole_other"), bolt.get("holes")
    if held is None:
        return [] if hole is None or hole == bolt["diameter"] else [f"in holes of {hole:.6g} {unit}"]
    return [f"in the {hole:.6g} {unit} holes there are" if held == "kept" else f"in new holes of {hole:.6g} {unit}, the clearance as before" if held == "new" else
            f"in the {other:.6g} {unit} holes there are or in new ones of {hole:.6g} {unit}, whichever is weaker, as it is not clear whether the holes stay"]


def _sides_said(table: dict) -> dict[str, str]:
    """What each plate of a joint is called."""
    if table.get("kind") == "patch":
        return {"inner": "the skin", "outer": "the patch"}
    return {"inner": "the middle plate", "outer": "each outer plate"} if table.get("shear") == "double" else {"inner": "the plate the load comes in through", "outer": "the plate the load leaves through"}


def bolted_left_words(table: dict, left: dict[tuple[str, str | None], dict[str, object]]) -> list[tuple[str, str]]:
    """What `bolted_left_behind` found, for each value the part and the value in words, as ("the middle plate", "tension strength of 450 MPa"): the
    values themselves, without the name or the kind of material they were of."""
    system, sides = UNIT_SYSTEMS[table["units"]], _sides_said(table)
    said = {"concentration": "stress concentration factor"}
    return [(sides[side] if side else "the bolts", f"{said.get(key, key.replace('_', ' '))} of {value:.6g} {system[kind][1] if (kind := (MEMBER_KEYS if side else BOLT_KEYS)[key]) in system else ''}".strip())
            for (_, side), values in left.items() for key, value in values.items() if key not in ("name", "material")]


def bolted_words(table: dict, entries: list[dict]) -> list[str]:
    """What a description stated, in words, a part for each thing it is about, each value as the table holds it in its units, with what was
    typed beside it where that was another unit: "the bolts: diameter 0.25 in, shear strength 95 ksi"."""
    system = UNIT_SYSTEMS[table["units"]]
    patch, double, sides = table.get("kind") == "patch", table.get("shear") == "double", _sides_said(table)
    parts: dict[str, list[str]] = {}

    def held(path: tuple, entry: dict) -> str:
        kind, unit = bolted_kind(entry["path"]), entry.get("unit")
        name, index, key = path
        if not isinstance(kind, str) or kind not in system:
            value = str(entry["value"]).replace("_", " ")
            return value if unit is None else f"{value} {unit}"
        if name == "members":
            value = table["members"][index if index != "all" else "inner"]["thickness" if key == "half_thickness" else key]
        elif name == "rows":
            value = next((row[key] for row in (table["rows"] if index == "all" else table["rows"][index - 1:]) if key in row), None)
        else:
            value = table[name][key] if key in (table.get(name) or {}) else None
        if value is None:
            return f"{entry['value']} {unit or ''}".strip()
        shown = f"{value:.6g} {system[kind][1]}"
        if unit is None or unit == system[kind][1]:
            return shown
        return f"{entry['value']} {'bolt diameters' if unit == DIAMETERS else unit} ({shown})"

    for entry in entries:
        path = bolted_path(entry["path"])
        name, index, key = path
        if key == "holes":
            continue  # said with the bolt
        said = held(path, entry)
        if name == "units":
            parts["units"] = [f"in {table['units']}"]
        elif name == "shear":
            parts["shear"] = ["the bolts in double shear, through one plate between two" if double and not patch else "the bolts in double shear, a patch on each side" if double else "the bolts in single shear"]
        elif name == "kind":
            parts["kind"] = ["a bolted patch over a hole" if patch else "a bolted joint"]
        elif name == "safety":
            parts["safety"] = [f"a factor of safety of {table['safety']['factor']:.6g} on the load" if table.get("safety") else "no factor of safety"]
        elif name == "applied":
            if key == "width_is":
                loads = table.get("applied") or {}
                parts.setdefault("applied", [f"the load: {loads['force']:.6g} {FORCES[system['N'][1]][1]} in all" if "force" in loads and "strip" not in loads else f"the load: {loads['load']:.6g} {system['N'][1]} on the whole joint"]
                                 if "load" in loads or "force" in loads and "strip" not in loads else [])
            elif key not in ("load", "force"):
                parts.setdefault("applied", ["loads counted on half of the joint"] if key == "on" and entry["value"] == "half" and "load" not in table["applied"] else [])  # else said with the load itself
            elif "force" in (table.get("applied") or {}):
                strip = table["applied"].get("strip")
                parts["applied"] = [f"the load: {entry['value']} {entry.get('unit')} {'in all' if strip is None else f'on {strip:.6g} {system["length"][1]} of width'}{', on half of it' if table['applied'].get('on') == 'half' else ''}"]
            elif "load" not in (table.get("applied") or {}):
                parts["applied"] = ["no load"]
            else:
                worked, half = f"{table['applied']['load']:.6g} {system['N'][1]} on the whole joint", any(bolted_path(e["path"])[2] == "on" and e["value"] == "half" for e in entries)
                same = key == "load" and entry.get("unit") in (None, system["N"][1]) and not half
                strip = next((e for e in entries if key == "force" and e["path"] == "applied.width"), None)
                on = "" if strip is None else f" on each {strip['value']:g} {strip.get('unit') or system['length'][1]} of width"
                if key == "force" and strip is None and any(e["path"] == "applied.width_is" and e["value"] == "strip" for e in entries):  # the strip is the one the joint's force had
                    wide = float(entry["value"]) * FORCE_UNITS[entry.get("unit") or FORCES[system["N"][1]][1]] / (table["applied"]["load"] * (0.5 if half else 1) * system["N"][0]) / system["length"][0]
                    on = f" on each {wide:.6g} {system['length'][1]} of width"
                parts["applied"] = [f"the load: {worked}" if same else f"the load: {entry['value']} {entry.get('unit') or system['N'][1]}{on}{' on half of it' if half else ''} ({worked})"]
        elif key == "count":
            parts["count"] = [f"{len(table['rows'])} {'row' if len(table['rows']) == 1 else 'rows'} of bolts{' on each side of the hole' if patch else ''}"]
        else:
            title = {"members": "both plates" if index == "all" else sides.get(index, ""), "bolt": "the bolts", "layout": "the layout", "patch": "the hole it covers",
                     "rows": "every row" if index == "all" else f"row {index}", "stiffness": "the bolts' stiffness", "concentration": "the stress concentration"}[name]
            label = {"pitch": "spacing across the load", "edge_distance": "distance to the plate's end", "side_distance": "distance to the plate's side", "half_thickness": "thickness, from its half",
                     "spacing": "spacing to the next row", "bolts": "bolts across", "share": "share of the load", "bolt_load": "load on each bolt", "concentration": "Kte", "hole_diameter": "hole diameter" if name == "bolt" else "diameter"}.get(key, key.replace("_", " "))
            parts.setdefault(title, []).append(f"{label} {said}")
            if (name, key) == ("bolt", "diameter") and all(entry["path"] != "bolt.hole_diameter" for entry in entries):
                parts[title] += _hole_words(table["bolt"], system["length"][1])
    if any(entry["path"] == "bolt.holes" for entry in entries) and all(entry["path"] != "bolt.diameter" for entry in entries):
        parts.setdefault("the bolts", []).extend(_hole_words(table.get("bolt") or {}, system["length"][1]) or ["in the holes there are"])
    return [", ".join(values) if title in ("units", "shear", "kind", "applied", "safety", "count") else f"{title}: {', '.join(values)}" for title, values in parts.items() if values]


COMPARED = 12


def in_all(data: dict, report: dict) -> tuple[float, str]:
    """The load a joint fails at with its unit, as its own load is told: a total force where that is one, so that joints of different widths or
    spacings can be set beside each other, and else a load per unit width."""
    total = (data.get("applied") or {}).get("force")
    if total is None or {"load", "strip"} & set(data["applied"]):
        return report["failure"]["load"], report["units"]["load"]
    return (report["failure"]["margin"] + 1) * total / (2 if report.get("half") else 1), report["units"]["force"]


def spread(data: dict) -> dict:
    """The joint whose number of bolts is looked for, where its width was worked from the bolts there were or kept from them: that width stays, and the bolts are spread over it."""
    layout, held = data.get("layout") or {}, _across(data).width
    if held is None and layout.get("width_from") != "kept":
        return data
    return data | {"layout": {key: value for key, value in layout.items() if key not in ("pitch", "side_distance")} | {"width": layout.get("width") if held is None else _tidy(held), "width_from": "kept"}}


def one_alone(data: dict, path: str, value: object) -> list[dict]:
    """What goes with one bolt where a number of bolts is looked for and only the spacing and the sides are told: it has no other to be spaced from, so the two sides are its width."""
    layout = data.get("layout") or {}
    if path != "rows.all.bolts" or value != 1 or "width" in layout or not {"pitch", "side_distance"} <= set(layout):
        return []
    return [{"path": "layout.width", "value": _tidy(2 * layout["side_distance"]), "unit": None}]


def width_unsaid(report: dict) -> float | None:
    """The width an answer stands on where nobody stated one."""
    settled = report.get("settled", {})
    return next((settled[key] for key in ("kept", "taken", "width", "worked", "each") if key in settled), None)


def compare_bolted(data: dict, path: str, values: list, unit: str | None = None, beside: list[dict] | None = None, keep: bool = True) -> dict:
    """The same joint at several values of one input: the load it fails at, what fails first and how unevenly the bolts share the load at
    each, worked one by one; `not_checked` where a way of failing left out may come before it, and `in_all` the same load as a total force where the
    joint's own is told as one. A value the joint cannot take is kept with the reason. `beside`: entries that go with every value, as where a sentence says
    that the holes stay. A modulus is varied on its own, with the strengths there are, unless `keep` is false: then each value is another material's,
    which has none of them. `holes` in a row is the hole its bolt was worked in, and `clearance` the room each bolt has in a new one."""
    if not isinstance(values, list) or not 2 <= len(values) <= COMPARED:
        raise ValueError(f"2 to {COMPARED} values are compared, one input at a time")
    if bolted_path(path) is None or bolted_path(path)[0] in ("units", "applied"):
        raise ValueError(f"{path!r} is not an input that can be compared")
    rows = []
    if path == "rows.all.bolts":
        data = spread(data)
    for value in values:
        try:
            alone = one_alone(data, path, value)
            table = describe_bolted(data, [{"path": path, "value": value, "unit": unit}, *(beside or []), *alone], keep=keep and path.rpartition(".")[2] == "modulus")
            report = bolted_report(Bolted(table))
        except MissingValues as asked:
            if "strip" in (data.get("applied") or {}):  # a force of two readings, set beside itself on other widths
                raise
            rows.append({"value": value, "refused": str(asked)})
            continue
        except ValueError as refused:
            rows.append({"value": value, "refused": str(refused)})
            continue
        rows.append({"value": value, "strengths": report["strengths"], "failure": report["failure"], "shares": [row["share"] for row in report["rows"]],
                     "highest_bolt": max(row["share"] / row["bolts"] for row in report["rows"]), "rules_missed": [rule["words"] for rule in report["rules"] if rule["meets"] is False],
                     **({"holes": report["holes"]} if "holes" in report else {"holes": {"hole": table["bolt"]["hole_diameter"], "is": "kept", "said": True}} if path == "bolt.diameter" and "hole_diameter" in table["bolt"] else {}),
                     **({"in_all": in_all(data, report)[0]} if report["failure"] and "force" in (applied := data.get("applied") or {}) and "strip" not in applied else {}),
                     **({"not_checked": report["not_checked"], "asks": report["asks"]} if report.get("at_most") else {}), **({"width": wide} if (wide := width_unsaid(report) or (alone[0]["value"] if alone else None)) else {})})
    if all("refused" in row for row in rows):
        raise ValueError(rows[0]["refused"])
    bolt = data.get("bolt") or {}
    return {"path": path, "unit": unit, "rows": rows, **({"clearance": _tidy(bolt["hole_diameter"] - bolt["diameter"])} if any(row.get("holes", {}).get("is") == "new" for row in rows) and bolt.get("holes") != "kept" else {})}
