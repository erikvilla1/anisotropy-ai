"""A damaged part: the load it can still carry, a step patch over the damage, and the load with the patch (ADR-0237).

A part read from its STEP file and set up (its layup, its supports and its loads) is given one place of damage on a flat wall: a round
place of a stated diameter, through the wall or some plies deep. Three states of the part are solved under the same loads, and one
answer states them side by side: undamaged, damaged with nothing done about it, and repaired with a step patch.

**The damage.** Plies that are damaged carry nothing. Damage through the wall is a round hole; damage some plies deep leaves the plies
under it, whose middle then lies off the wall's drawn surface, so the load through them bends the wall there.

**The patch.** The damaged plies are cut out in round steps, the deepest as wide as the damage and each one above wider by the step
length all round; each cut is filled with new plies in the angles of those cut, bonded on the ledges through an adhesive, and cover
plies may be laid over all. Every number of it can be stated, and each one that is not is suggested, with the reason (`suggested_patch`).

**The solve.** The wall round the place is meshed as the part's is; the place itself has circles of elements of its own (`site_mesh`):
the wall's plies left under each step on one layer, the patch's on another, glued through the adhesive. So the patch is solved round, as
it is, in the part, under the part's own loads, and load that goes round the repair is in the answer. Each state is solved as any part
is, then again with the pull of the walls' own loads as they deflect (`facet_modes.assemble_geometric`, w alone), because a thin wall
pulled in its plane straightens and does not bend as a linear solve says, and one pushed bends more. The pull is that of the load the
state carries, which the solve itself gives, so the two are brought together (`load_carried`). Where the walls buckle before their
fibres break, the buckling load is what the state carries.

**Two loads for each state**, each a factor on every load of the setup:

- where the first damage starts: the first ply to reach the setup's criterion, or the adhesive to reach its shear strength, its elastic
  limit;
- what it carries: the first fibres to break. A ply's stress along its fibres reaches its strength in tension or compression. Beside a
  hole's edge, where the stress has a sharp peak a laminate does not fail at, the fibres are read a set distance from the edge
  (`POINT_DISTANCE_MM`), Whitney and Nuismer's point stress rule on each ply's fibres, as Camanho, Maimi and Davila state it (NASA,
  NTRS 20070035071): 0.75 mm, the distance they measured on one hole size of an IM7/8552 laminate. Mikulas and Sumpter used 1.016 mm
  (0.04 in) for graphite and epoxy laminates (NTRS 19990062673), which gives a higher load. It is an assumption, stated and
  changeable, and no value here is fitted to a test of a part.

A laminate whose load no fibres hold once its matrix has cracked (`held_by_matrix`) carries its first failure and no more. What a
repaired part carries lies between two loads: where the adhesive reaches its elastic limit and, if the bond holds past that, where the
fibres break. Nothing here states the load the bond lets go at.

A load across the wall, a pressure on it, is worked while the wall stays within half its thickness of its plane at the load it carries
(`part_standing.LINEAR_SHARE`); past that a wall held at its edges carries by stretching, which no state here follows, and the part is
refused with why.

Not worked: damage at an edge or under a support or a load, damage on a curved wall, two places at once, fatigue, moisture, what the
adhesive takes past its elastic limit, and plies that part from each other round the damage.

Millimetres, newtons, megapascals, N/mm and degrees at the boundary; SI inside (ADR-0002).
"""

from __future__ import annotations

import json
import math
import time
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from anisotropy_engine.lamina import Lamina
from anisotropy_engine.laminate import Ply as EnginePly
from anisotropy_engine.laminate import abd_matrices
from anisotropy_engine.repair.patch_lap import shared_stiffnesses
from anisotropy_engine.repair.step_lap import Adhesive as LapAdhesive
from anisotropy_engine.repair.step_lap import Step, elastic_limit_load, step_lap
from anisotropy_engine.response import ply_surface_arrays
from anisotropy_engine.units import PSI

from .damaged_files import PATCH_FILE, DamagedFilesError, Posed, patch_plies, write_model_files, write_patch_step
from .facet_modes import assemble_geometric, buckling_modes
from .facet_shell import at_middle, facet_ply_faces, facet_pressure_loads, facet_strength_ratios, glue_stresses, solve_facet
from .mesh import KernelError
from .part_repair import nearest_line, nearest_map_edge, point_tolerance_mm, principal_loads, site_on_wall
from .part_shell import hole_edge_faces, our_holds, our_loads, our_shell, solve_refusal
from .part_solve import (
    MM,
    PartModel,
    PartSolveRefused,
    Ply,
    Refine,
    Setup,
    Site,
    _mm_point,
    _round,
    build_model,
    default_element_size,
    expected_elements,
    held_nodes,
    most_elements_for,
    read_setup,
    ring_edge,
    setup_ready,
    singular_places,
    size_within_ceiling,
    surface_walls,
)
from .part_standing import LINEAR_SHARE
from .site_mesh import PATCH, Glue, Ring, SiteMesh, Stack, graded, lay

SCHEMA = "anisotropy.damaged-part.v1"
STATES = ("undamaged", "damaged", "repaired")
SIDES = ("side_a", "side_b")
DAMAGE_KEYS = ("wall", "at_mm", "diameter_mm", "depth")
PATCH_KEYS = ("cut_from", "steps", "plies_per_step", "step_length_mm", "across_mm", "adhesive", "cover")
ADHESIVE_KEYS = ("name", "shear_modulus_MPa", "shear_strength_MPa", "thickness_mm", "poisson")

POINT_DISTANCE_MM = 0.75  # how far from a hole's edge the fibres are read (NTRS 20070035071; see the module and ADR-0237)
POINT_DISTANCE_RANGE = (0.1, 10.0)
# The film adhesives a patch may name, their shear strength (ksi) and shear modulus (Msi) at room temperature, dry, as DOT/FAA/AR-02/97
# Table 2 prints them; the product's library holds the same rows (lib/adhesive-shear-data.json; fea/tests/test_damaged_part.py compares).
FILMS = {"af-126": ("AF 126", 6.5269, 0.1241), "ea-9628": ("EA 9628", 6.2105, 0.1037), "ea-9695": ("EA 9695", 6.4816, 0.1416),
         "ea-9696": ("EA 9696", 6.7582, 0.1179), "fm-300": ("FM 300", 6.8042, 0.1150), "fm-73": ("FM 73", 4.9333, 0.0878)}
FILM_SOURCE = "DOT/FAA/AR-02/97, Table 2, room temperature, dry"
SUGGESTED_FILM = "fm-300"
SUGGESTED_BONDLINE_MM = 0.2  # a film's cured bond line; never suggested past 0.25 mm
ADHESIVE_POISSON = 0.35  # the adhesive's Poisson's ratio where none is stated: an epoxy's, for its stiffness across the bond alone
STEP_LENGTHS_MM = (6.0, 8.0, 10.0, 12.5, 15.0, 20.0, 25.0)  # the step lengths a suggestion tries, shortest first
ENOUGH = 0.95  # a step is long enough when the hand calculation's elastic limit is this share of the longest step's that fits
MOST_STEPS = 20  # steps of a suggested patch: thicker damage is cut two plies or more to a step
PATCH_ROOM = 0.9  # a suggested patch reaches this share of the way to the nearest edge, hole or joint at most

SWALLOWED_MM = 1e-3  # a hole drawn at the damage's own size is the damage: its size in the file is a rounded one
MOST_ELEMENTS = 30_000  # the part's own mesh, a hosted solve's ceiling for 8 plies (`part_job.MOST_ELEMENTS`)
AROUND = {"undamaged": 32, "damaged": 64, "repaired": 32}  # elements round the place (64 against 32 moves the adhesive's peak 0.2 %)
FIRST_ROW_MM = 0.4  # the first row of elements at each end of a step at most, where the adhesive's shear peaks
END_SHARE = 1 / 20  # and at most this share of the length a stack's bending dies away in from there (`end_length`), where its plies' stress peaks
STEP_ROWS = "by the plies that end there"
SETTLED = 0.03  # a load that moves less than this when every first row at a step's end is half as long has settled (`settle_check`)
ROOM_ROUND = 1.08  # the place's own mesh reaches past the repair by this, or part of the way to the nearest line where that is closer
AWAY_SHARE = 0.1  # within this share of a wall's narrowest span of a support or a load, what a solve reads belongs to how they are drawn
BY_A_HOLE = 0.25  # an element this share of a hole's width from its edge is beside it, for a reader
WOVEN_SHARE = 0.5  # a ply whose stiffness across its first direction is more than this share of that along it has fibres both ways
CRACKED = 0.01  # a cracked matrix's share of a ply's stiffness across its fibres and in shear (`held_by_matrix`)
MATRIX_HELD = 2.0  # a laminate that gives more than this many times as much once its matrix has cracked is held by its matrix
MATRIX_FIBRES = 1.25  # and so is one whose fibres then carry more than this many times the stress
SAME_LOAD = 0.02  # the load a state carries and the load its walls' pull is taken at agree within this share
MOST_TURNS = 6  # solves of a state at most, its first linear one aside
NEAR_BUCKLING = 0.95  # a state that still carries more than its load at this share of its buckling load buckles first
MOSTLY_BENDING = 0.05  # a wall whose in-plane load is less than this share of what its bending puts in its faces is bent, not pulled


class DamagedPartRefused(PartSolveRefused):
    """A damage or a patch that cannot be stated or worked as asked; the message says why, in plain words."""


# ------------------------------------------------------------------------------------------------------------------------- the request

@dataclass(frozen=True)
class Damage:
    """The damage as read: its wall, middle, diameter, how many plies it goes through counted from `side`, and whether it is through
    the wall; with the wall's plies from side A to side B."""

    wall: str
    wall_name: str | None
    region: str
    at_mm: tuple[float, float, float]
    diameter_mm: float
    side: str
    lost: int
    plies: tuple[Ply, ...]

    @property
    def through(self) -> bool:
        return self.lost == len(self.plies)

    def said(self) -> dict:
        thickness = sum(p.thickness_m for p in self.from_side()[: self.lost]) / MM
        return {"wall": self.wall, "wall_name": self.wall_name, "region": self.region, "at_mm": list(self.at_mm), "diameter_mm": self.diameter_mm,
                "through": self.through, "from": None if self.through else self.side, "plies_lost": self.lost, "plies": len(self.plies),
                "depth_mm": _round(thickness), "wall_thickness_mm": _round(sum(p.thickness_m for p in self.plies) / MM)}

    def from_side(self) -> tuple[Ply, ...]:
        return self.plies if self.side == "side_a" else self.plies[::-1]


@dataclass(frozen=True)
class Patch:
    """A step patch: the side it is cut from, the plies each step takes out counted from that side in (the widest step first), the
    length of a step, the adhesive, the cover plies' angles from the wall up and how far they reach past the widest cut, and, by its name in the request,
    why each value that was not stated was suggested."""

    cut_from: str
    groups: tuple[int, ...]
    step_length_mm: float
    adhesive: dict
    cover_angles: tuple[float, ...]
    cover_overlap_mm: float
    why: dict[str, str] = field(default_factory=dict)

    @property
    def steps(self) -> int:
        return len(self.groups)

    def cut_radius_mm(self, step: int, damage: Damage) -> float:
        """The outer radius of a step's cut, step 1 the widest."""
        return damage.diameter_mm / 2 + (self.steps - step) * self.step_length_mm

    def reach_mm(self, damage: Damage) -> float:
        return self.cut_radius_mm(1, damage) + (self.cover_overlap_mm if self.cover_angles else 0.0)


def _object(value, what: str, required: tuple[str, ...], optional: tuple[str, ...] = ()) -> dict:
    if not isinstance(value, dict):
        raise DamagedPartRefused(f"{what} is an object of {', '.join(required + optional)}")
    value = {key: item for key, item in value.items() if not (key in optional and item is None)}
    for key in value:
        if key not in required and key not in optional:
            raise DamagedPartRefused(f"{what} has {str(key)[:40]!r}, which it does not take: it takes {', '.join(required + optional)}")
    for key in required:
        if key not in value:
            raise DamagedPartRefused(f"{what} has no {key}")
    return value


def _number(value, what: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise DamagedPartRefused(f"{what} is not a number")
    return float(value)


def _positive(value, what: str) -> float:
    number = _number(value, what)
    if number <= 0:
        raise DamagedPartRefused(f"{what} is more than 0")
    return number


def _whole(value, what: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise DamagedPartRefused(f"{what} is a whole number, 1 or more")
    return value


def _shown(value: float) -> str:
    return f"{float(value):.4g}"


def read_damage(damage, setup: dict, part_map: dict) -> Damage:
    """The request's `damage`, refused in a plain sentence unless it is one, without meshing anything: `wall`, a flat wall of the map in
    a region of the setup; `at_mm`, its middle in the part's own frame; `diameter_mm`; and `depth`, "through" or {"plies": n, "from":
    "side_a" or "side_b"}."""
    asked = _object(damage, "The damage", DAMAGE_KEYS)
    try:
        walls = surface_walls(part_map)
        stated = read_setup(part_map, setup)
    except PartSolveRefused as refused:
        raise DamagedPartRefused(str(refused)) from None
    wall = walls.get(asked["wall"]) if isinstance(asked["wall"], str) else None
    if wall is None:
        raise DamagedPartRefused(f"The damage's wall {str(asked['wall'])[:20]} is not a wall of the part map")
    named = _wall_words(wall)
    if wall.get("normal") is None:
        raise DamagedPartRefused(f"{named} is curved, and damage is worked on a flat wall only for now")
    region = next((r for r in stated.regions if wall["id"] in r.walls), None)
    if region is None:
        raise DamagedPartRefused(f"{named} is in no region of the setup, so it has no layup to be damaged")
    if any(ply.core for ply in region.plies):
        raise DamagedPartRefused(f"{named} has a sandwich core, and damage is worked in a laminate without a core only for now")
    if any(ply.lamina.strengths is None for r in stated.regions for ply in r.plies if not ply.core):
        unrated = sorted({ply.material for r in stated.regions for ply in r.plies if not ply.core and ply.lamina.strengths is None})
        raise DamagedPartRefused(f"{' and '.join(unrated)} states no strengths, and a load the part carries is read from its plies' strengths: "
                                 "state them, or choose a material that has them")
    if region.offset_m:
        raise DamagedPartRefused(f"{named}'s layup is not drawn at its middle, and damage is worked on a wall drawn at its middle only for now")
    if stated.analysis != "static" or stated.elements != "shell":
        raise DamagedPartRefused("What a damaged part carries is worked from a static solve of its walls as shells: set the setup so")
    if setup.get("cases"):
        raise DamagedPartRefused("The setup has load cases, and what a damaged part carries is worked for one set of loads: state the case")
    if not stated.loads:
        raise DamagedPartRefused("The setup has no load, so there is none to say how much of the part still carries")
    at = asked["at_mm"]
    if not isinstance(at, list) or len(at) != 3:
        raise DamagedPartRefused("The damage's at_mm is three numbers, x, y and z in millimetres in the part's own frame")
    at = tuple(_number(v, "A coordinate of the damage's at_mm") for v in at)
    diameter = _positive(asked["diameter_mm"], "The damage's diameter_mm")
    narrowest = float(wall["size_mm"][1])
    if diameter >= narrowest:
        raise DamagedPartRefused(f"The damage is {_shown(diameter)} mm across, and {_wall_words(wall, lower=True)} is {_shown(narrowest)} mm "
                                 "across at its narrowest: it cannot lie on that wall")
    plies = region.plies
    if asked["depth"] == "through":
        side, lost = "side_a", len(plies)
    else:
        depth = _object(asked["depth"], "The damage's depth is \"through\", or it", ("plies", "from"))
        lost, side = _whole(depth["plies"], "The damage's depth in plies"), depth["from"]
        if side not in SIDES:
            raise DamagedPartRefused("The damage's depth is counted from side_a or side_b")
        if lost > len(plies):
            raise DamagedPartRefused(f"The damage is {lost} plies deep, and {_wall_words(wall, lower=True)} has {len(plies)}")
    return Damage(wall["id"], wall.get("name"), region.id, at, diameter, side, lost, plies)


def read_patch(patch, damage: Damage, load_direction: float, room_mm: float) -> Patch:
    """The request's `patch`, each value it does not state suggested (`suggested_patch`): `cut_from`, `steps`, `plies_per_step`,
    `step_length_mm` or `across_mm`, how wide the widest cut is, `adhesive` (its `name`, one of `FILMS`, or its values) and `cover`
    ({"angles_degrees", "overlap_mm"}). `load_direction` is the direction of the largest running load at the damage, degrees from the
    wall's 0 direction, and `room_mm` how far the nearest line of the wall is from the damage's middle."""
    asked = _object({} if patch is None else patch, "The patch", (), PATCH_KEYS)
    side = asked.get("cut_from")
    if side is not None and side not in SIDES:
        raise DamagedPartRefused("The patch's cut_from is side_a or side_b: the side the steps are cut from")
    if side is not None and not damage.through and side != damage.side:
        raise DamagedPartRefused(f"The damage is on {_side_words(damage.side)}, so its steps are cut from there: a cut from {_side_words(side)} "
                                 "would take out the sound plies under it")
    lost = damage.lost
    steps = None if "steps" not in asked else _whole(asked["steps"], "The patch's steps")
    per = None if "plies_per_step" not in asked else _whole(asked["plies_per_step"], "The patch's plies_per_step")
    if steps is not None and steps > lost:
        raise DamagedPartRefused(f"{steps} steps cannot be cut in {lost} {'ply' if lost == 1 else 'plies'}: a step takes out one ply at least")
    if per is not None and per > lost:
        raise DamagedPartRefused(f"A step of {per} plies is deeper than the damage, {lost} {'ply' if lost == 1 else 'plies'}")
    if steps is not None and per is not None and math.ceil(lost / per) != steps:
        raise DamagedPartRefused(f"{lost} plies cut {per} to a step make {math.ceil(lost / per)} steps, not {steps}: state one of the two")
    if damage.through and (steps == 1 or per == lost):
        raise DamagedPartRefused("One step through every ply leaves no ledge to bond to: give more steps")
    length = None if "step_length_mm" not in asked else _positive(asked["step_length_mm"], "The patch's step_length_mm")
    across = None if "across_mm" not in asked else _positive(asked["across_mm"], "The patch's across_mm")
    if length is not None and across is not None:
        raise DamagedPartRefused("The patch gives its step length and how wide it is, and each follows from the other: state one of the two")
    if across is not None and across <= damage.diameter_mm:
        raise DamagedPartRefused(f"The patch is {_shown(across)} mm across and the damage {_shown(damage.diameter_mm)} mm: the patch must be wider")
    adhesive, why_glue = read_adhesive(asked.get("adhesive"))
    cover_angles, overlap = (), 0.0
    if "cover" in asked:
        cover = _object(asked["cover"], "The patch's cover", ("angles_degrees", "overlap_mm"))
        if not isinstance(cover["angles_degrees"], list) or not cover["angles_degrees"]:
            raise DamagedPartRefused("The cover's angles_degrees is a list of ply angles in degrees, in the wall's own axes")
        cover_angles = tuple(_number(a, "An angle of the cover") for a in cover["angles_degrees"])
        if any(not -90 <= a <= 90 for a in cover_angles):
            raise DamagedPartRefused("The cover's angles are from -90 to 90 degrees, from the region's 0 degree direction")
        overlap = _positive(cover["overlap_mm"], "The cover's overlap_mm")
    given = Patch(side or (damage.side if not damage.through else "side_a"), (), 0.0, adhesive, cover_angles, overlap, why_glue)
    if side is None:
        given.why["cut_from"] = (f"the damage is on {_side_words(damage.side)}" if not damage.through
                                 else "the damage goes through the wall, so either side will do: say which side can be reached")
    return suggested_patch(given, damage, steps, per, length, across, load_direction, room_mm)


def read_asked(asked, setup: dict, part_map: dict) -> tuple[Damage, Patch | None]:
    """What is asked of a damaged part, {"damage", "patch"?, "repaired"?}, read without meshing or solving anything, as the job reads
    it: the damage and, unless `repaired` is false, the patch with what is stated of it (its suggested values stand on the load at the
    damage and on the room round it, which only the solve finds, so they are not the job's own yet)."""
    asked = _object(asked, "What is asked of a damaged part", ("damage",), ("patch", "repaired"))
    repaired = asked.get("repaired", True)
    if not isinstance(repaired, bool):
        raise DamagedPartRefused("repaired is true or false: whether the part is worked with a patch too")
    if not repaired and "patch" in asked:
        raise DamagedPartRefused("The request states a patch and asks for no repair: leave one of them out")
    damage = read_damage(asked["damage"], setup, part_map)
    return damage, read_patch(asked.get("patch"), damage, 0.0, math.inf) if repaired else None


def read_adhesive(value) -> tuple[dict, dict[str, str]]:
    """The patch's adhesive with every value it needs, and why each one not stated was chosen: a film of `FILMS` by its `name` gives its
    shear modulus and strength; without a name or values of its own, `SUGGESTED_FILM`; the bond line `SUGGESTED_BONDLINE_MM`."""
    asked = _object({} if value is None else value, "The patch's adhesive", (), ADHESIVE_KEYS)
    why = {}
    name = asked.get("name")
    known = None
    if name is not None:
        if not isinstance(name, str) or not name.strip() or len(name) > 120:
            raise DamagedPartRefused("The adhesive's name is its name in words")
        plain = "".join(c for c in name.lower() if c.isalnum())
        known = next((key for key, film in FILMS.items() if plain == "".join(c for c in film[0].lower() if c.isalnum()) or name == key), None)
    stated = [key for key in ("shear_modulus_MPa", "shear_strength_MPa") if key in asked]
    if known is None and len(stated) == 1:
        raise DamagedPartRefused("The adhesive needs both its shear modulus and its shear strength: one of the two is stated")
    if known is None and name is not None and not stated:
        raise DamagedPartRefused(f"{name} is not one of the film adhesives held here ({', '.join(film[0] for film in FILMS.values())}): state "
                                 "its shear modulus and its shear strength")
    if known is None and not stated:
        known = SUGGESTED_FILM
        why["adhesive"] = f"{FILMS[known][0]} film, the strongest in shear of the films held here, its values from {FILM_SOURCE}"
    values = {"name": name}
    if known is not None:
        film, strength, modulus = FILMS[known]
        values = {"name": film, "shear_modulus_MPa": _round(modulus * PSI), "shear_strength_MPa": _round(strength * PSI / 1e3),
                  "source": FILM_SOURCE}
        if stated:
            values["source"] = "the request's, over the library's"
    for key, words in (("shear_modulus_MPa", "shear modulus"), ("shear_strength_MPa", "shear strength")):
        if key in asked:
            values[key] = _positive(asked[key], f"The adhesive's {words}")
    if "thickness_mm" in asked:
        values["thickness_mm"] = _positive(asked["thickness_mm"], "The adhesive's thickness")
        if values["thickness_mm"] > 2.0:
            raise DamagedPartRefused("The adhesive's thickness is more than 2 mm: a bond line is a few tenths of a millimetre")
    else:
        values["thickness_mm"] = SUGGESTED_BONDLINE_MM
        why["bondline"] = f"a film's usual bond line, {_shown(SUGGESTED_BONDLINE_MM)} mm"
    values["poisson"] = _number(asked.get("poisson", ADHESIVE_POISSON), "The adhesive's Poisson's ratio")
    if not 0 <= values["poisson"] < 0.5:
        raise DamagedPartRefused("The adhesive's Poisson's ratio is from 0 to 0.5")
    return values, why


# ---------------------------------------------------------------------------------------------------------------------------- the patch

def even_groups(plies: int, steps: int) -> tuple[int, ...]:
    """The plies each of `steps` steps takes out, the widest step first: as even as they go, the deeper steps the thicker."""
    least, more = divmod(plies, steps)
    return tuple([least] * (steps - more) + [least + 1] * more)


def suggested_patch(given: Patch, damage: Damage, steps: int | None, per: int | None, length: float | None, across: float | None,
                    direction: float, room_mm: float) -> Patch:
    """The patch with the steps, the plies a step and the step length that were not stated. One ply to a step, the shape that puts the
    least load on each ledge, unless the damage is deeper than `MOST_STEPS` plies. The step length is the shortest of `STEP_LENGTHS_MM`
    at which the hand calculation of the slice along the load gives `ENOUGH` of the elastic limit of the longest that fits the wall; a
    longer step adds width and little load. Where the wall has no room, more plies go to a step."""
    why = dict(given.why)
    lost, radius = damage.lost, damage.diameter_mm / 2
    extra = given.cover_overlap_mm if given.cover_angles else 0.0
    if steps is None and per is None:
        per = max(1, math.ceil(lost / MOST_STEPS))
        if damage.through:
            per = min(per, max(1, lost - 1))
        why["steps"] = ("one ply to a step, which puts the least load on each ledge" if per == 1 else
                        f"{per} plies to a step, so that {lost} plies take no more than {MOST_STEPS} steps")
        free = True
    else:
        free = False
    groups = even_groups(lost, steps if steps is not None else math.ceil(lost / per))
    if across is not None:
        ledges = len(groups) - 1
        if not ledges:
            raise DamagedPartRefused("One step has no ledge, so how wide the patch is does not set a step length: give more steps")
        length = (across - damage.diameter_mm) / 2 / ledges
    limit = lambda size, of: hand_limit(replace(given, groups=of, step_length_mm=size), damage, direction)  # noqa: E731
    if length is None:
        room = PATCH_ROOM * room_mm - extra - radius
        while True:
            ledges = max(1, len(groups) - 1)
            fits = [size for size in STEP_LENGTHS_MM if ledges * size <= room]
            if fits or not free or len(groups) <= 2:
                break
            per += 1
            groups = even_groups(lost, math.ceil(lost / per))
            why["steps"] = f"{per} plies to a step, because the nearest edge of the wall leaves no room for more steps"
        if not fits:
            raise DamagedPartRefused(f"A patch of {len(groups)} steps does not fit: the nearest edge, hole or joint of the wall is "
                                     f"{_shown(room_mm)} mm from the damage's middle. State a shorter step length, or fewer steps with more "
                                     "plies each")
        if len(groups) == 1:
            length = fits[0]
            why["step_length"] = "the patch has one step, so the length is not used"
        else:
            limits = {size: limit(size, groups) for size in fits}
            best = max(limits.values())
            length = next(size for size in fits if limits[size] >= ENOUGH * best)
            if len(fits) < len(STEP_LENGTHS_MM) and length == fits[-1]:
                why["step_length"] = f"the longest that fits: the nearest edge of the wall is {_shown(room_mm)} mm from the damage's middle"
            else:
                why["step_length"] = (f"the shortest that gives {round(100 * ENOUGH)} % of what a longer step's adhesive carries by hand "
                                      f"({_shown(limits[length] / 1e3)} of {_shown(best / 1e3)} N/mm at {_shown(fits[-1])} mm)")
    patch = replace(given, groups=groups, step_length_mm=float(length), why=why)
    reach = patch.reach_mm(damage)
    if reach >= room_mm:
        raise DamagedPartRefused(f"The patch reaches {_shown(reach)} mm from the damage's middle, and the nearest edge, hole or joint of the "
                                 f"wall is {_shown(room_mm)} mm from it: it does not fit. A shorter step or fewer steps would")
    return patch


def _stiffness(plies, turn: float) -> np.ndarray:
    return np.asarray(abd_matrices([EnginePly(material=p.lamina, angle_deg=float(p.angle_deg - turn), thickness_m=p.thickness_m) for p in plies])[0])


def cover_plies(patch: Patch, damage: Damage) -> tuple[Ply, ...]:
    """The cover plies, from the wall up: of the outermost damaged ply's material and thickness."""
    outer = damage.from_side()[0] if patch.cut_from == damage.side or not damage.through else damage.plies[-1]
    return tuple(replace(outer, angle_deg=angle) for angle in patch.cover_angles)


def from_cut(patch: Patch, damage: Damage) -> tuple[Ply, ...]:
    """The wall's plies in turn from the side the steps are cut from."""
    return damage.plies if patch.cut_from == "side_a" else damage.plies[::-1]


def lap_of(patch: Patch, damage: Damage, direction: float) -> tuple[list[Step], LapAdhesive, bool]:
    """The slice through the repair's middle along `direction` as the engine's stepped lap (ADR-0130): each ledge's patch and wall by
    their share of the bonded section's stiffness, as a repair's own lap is taken (`patch_lap.lap_steps`), for plies of any material and
    thickness; and whether the wall carries on under the patch, the damage not being through it."""
    wall = from_cut(patch, damage)
    cover = cover_plies(patch, damage)
    steps = []

    def add(length_mm: float, cut: int) -> None:
        over, under = (*wall[:cut], *cover), wall[cut:]
        outer, inner = shared_stiffnesses(_stiffness(over, direction), _stiffness(under, direction))
        t_over, t_under = sum(p.thickness_m for p in over), sum(p.thickness_m for p in under)
        steps.append(Step(length_mm * MM, t_over, outer / t_over, t_under, inner / t_under))

    if cover:
        add(patch.cover_overlap_mm, 0)
    done = 0
    for plies in patch.groups[:-1]:
        done += plies
        add(patch.step_length_mm, done)
    if not damage.through:
        add(damage.diameter_mm / 2, damage.lost)
    glue = patch.adhesive
    return steps, LapAdhesive(glue["shear_modulus_MPa"] * 1e6, glue["thickness_mm"] * MM, glue["shear_strength_MPa"] * 1e6), not damage.through


def hand_limit(patch: Patch, damage: Damage, direction: float) -> float:
    """The slice's elastic limit load by hand, N/m: the wall held flat, no load going round the repair."""
    steps, adhesive, continues = lap_of(patch, damage, direction)
    return float(elastic_limit_load(step_lap(steps, adhesive, 1.0, inner_continues=continues)))


# ------------------------------------------------------------------------------------------------------------------- the place's rings

def _stack(plies_from_a: tuple[Ply, ...], bottom_of_top_m: float) -> Stack:
    """Plies from side A to side B whose face toward side A lies at `bottom_of_top_m` along the normal out of side A."""
    return Stack(plies_from_a, bottom_of_top_m - sum(p.thickness_m for p in plies_from_a) / 2)


def end_length(plies: tuple[Ply, ...], peel: float | None) -> float:
    """How far from a step's end a stack's bending there reaches (m). The load steps from one mid-surface to another where a step ends, so
    the plies left under it, or laid over it, bend, and the adhesive that holds them to the rest straightens them again within the length
    of a beam on an elastic foundation, (4 D / k)^(1/4): D the stack's bending stiffness in its softest direction, k the adhesive's
    stiffness across the bond, `peel` (Pa/m). Never more than the stack's own thickness, over which its shear turns, nor where no
    adhesive holds it."""
    thickness = sum(p.thickness_m for p in plies)
    if peel is None:
        return thickness
    A, B, D = (np.asarray(m) for m in abd_matrices([EnginePly(material=p.lamina, angle_deg=float(p.angle_deg), thickness_m=p.thickness_m) for p in plies]))
    bending = D - B @ np.linalg.solve(A, B)  # free to stretch as it bends
    turns = np.radians(np.arange(0.0, 180.0, 5.0))
    along = np.column_stack([np.cos(turns) ** 2, np.sin(turns) ** 2, 2 * np.sin(turns) * np.cos(turns)])
    softest = float(np.einsum("ki,ij,kj->k", along, bending, along).min())
    return min(thickness, (4 * softest / peel) ** 0.25)


def rings_of(state: str, damage: Damage, patch: Patch | None, radius_mm: float, d0_mm: float, finer: float = 1.0) -> tuple[list[Ring], float]:
    """A state's rings, from the damage's middle out to the place's circle (`site_mesh`), and where the patch's surface is drawn. Each
    ring's rows start `END_SHARE` of its thinnest stack's `end_length` deep where a step ends; `finer` divides them, for a mesh study."""
    thickness = sum(p.thickness_m for p in damage.plies)
    top = thickness / 2
    half, radius = damage.diameter_mm / 2 * MM, radius_mm * MM
    whole = Stack(damage.plies, 0.0)
    coarse = max(radius / 12, 2 * FIRST_ROW_MM * MM)

    def first_row(most_m: float, *stacks: tuple[tuple[Ply, ...], float | None]) -> float:
        """The first row's depth where a step ends beside these stacks, each its plies and the adhesive's stiffness that holds them."""
        return min(FIRST_ROW_MM * MM, most_m, *(END_SHARE * end_length(plies, peel) for plies, peel in stacks if plies)) / finer

    if state == "undamaged":
        return [Ring(0.0, half, whole, None, None, (0.0, half), "where the damage is"),
                Ring(half, radius, whole, None, None, graded(half, radius, coarse / 2, coarse, coarse), "round the damage")], 0.0
    if state == "damaged":
        if damage.through:  # rows whose middles lie a sixth of the point distance from the edge, then half of it, then on it
            d0 = d0_mm * MM
            near = [half, half + d0 / 3, half + 2 * d0 / 3, half + 4 * d0 / 3]
            rest = graded(near[-1], radius, d0, coarse, coarse)
            return [Ring(half, radius, whole, None, None, (*near, *rest[1:]), "round the damage")], 0.0
        left = damage.plies[damage.lost:] if damage.side == "side_a" else damage.plies[: len(damage.plies) - damage.lost]
        lost_m = thickness - sum(p.thickness_m for p in left)
        under = _stack(left, top - lost_m if damage.side == "side_a" else top)
        near = first_row(half / 4, (tuple(left), None))
        inner = 0.6 * half
        return [Ring(0.0, half, under, None, None, (0.0, *graded(inner, half, coarse, near, coarse)), "the plies left under the damage"),
                Ring(half, radius, whole, None, None, graded(half, radius, near, coarse, coarse), "round the damage")], 0.0
    # Repaired. Heights run from the side the steps are cut from inward: z = side * (top - depth), side +1 for side A.
    side = 1.0 if patch.cut_from == "side_a" else -1.0
    glue_m = patch.adhesive["thickness_mm"] * MM
    shear = patch.adhesive["shear_modulus_MPa"] * 1e6
    young = 2 * shear * (1 + patch.adhesive["poisson"])
    stiff = {"shear": shear / glue_m, "peel": young / glue_m}
    wall, cover = from_cut(patch, damage), cover_plies(patch, damage)
    drawn = side * (top + glue_m)
    in_order = lambda plies: tuple(plies) if side > 0 else tuple(plies[::-1])  # noqa: E731  from side A to side B

    def middle(plies, depth_m: float) -> float:
        """The middle of plies whose first, from the side cut from, lies `depth_m` under that side's face (above it, negative)."""
        return side * (top - depth_m - sum(p.thickness_m for p in plies) / 2)

    def over(cut: int) -> Stack:
        """The patch's plies on a ledge `cut` plies deep, and the cover's over them, all lifted by the adhesive under them."""
        plies = (*cover[::-1], *wall[:cut])
        depth = -glue_m - sum(p.thickness_m for p in cover)
        return Stack(in_order(plies), middle(plies, depth))

    def beneath(cut: int) -> Stack:
        plies = wall[cut:]
        return Stack(in_order(plies), middle(plies, sum(p.thickness_m for p in wall[:cut])))

    def bond(cut: int) -> Glue:
        return Glue(side * (top - sum(p.thickness_m for p in wall[:cut]) + glue_m / 2), **stiff)

    longest = patch.step_length_mm * MM / 6
    first = min(FIRST_ROW_MM * MM, longest)
    most = max(4 * first, longest)

    def beside(cut: int, glued: bool = True) -> float:
        """The first row where the wall left under a cut `cut` plies deep and the patch over it end: the thinner of the two sets it."""
        peel = stiff["peel"] if glued else None
        return first_row(longest, (tuple(wall[cut:]) if glued else (), peel), ((*cover[::-1], *wall[:cut]), peel))

    rings = []
    inner_rows = (0.0, *graded(0.6 * half, half, min(coarse, half / 6), min(beside(damage.lost), half / 12), min(coarse, half / 6)))
    if damage.through:
        rings.append(Ring(0.0, half, None, over(damage.lost), None, inner_rows, "over the hole"))
    else:
        rings.append(Ring(0.0, half, beneath(damage.lost), over(damage.lost), bond(damage.lost), inner_rows, f"step {patch.steps}"))
    cut = damage.lost
    for step in range(patch.steps - 1, 0, -1):
        cut -= patch.groups[step]
        r0, r1 = patch.cut_radius_mm(step + 1, damage) * MM, patch.cut_radius_mm(step, damage) * MM
        rings.append(Ring(r0, r1, beneath(cut), over(cut), bond(cut), graded(r0, r1, beside(cut), beside(cut), most, 2.0), f"step {step}"))
    edge = patch.cut_radius_mm(1, damage) * MM
    if cover:
        end = edge + patch.cover_overlap_mm * MM
        rings.append(Ring(edge, end, whole, over(0), bond(0), graded(edge, end, beside(0), beside(0), max(most, (end - edge) / 8)), "the cover's overlap"))
        edge = end
    round_it = first_row(longest, (tuple(damage.plies), None))
    rings.append(Ring(edge, radius, whole, None, None, graded(edge, radius, round_it, coarse, coarse), "round the patch"))
    return rings, drawn


# --------------------------------------------------------------------------------------------------------------------------- a state

@dataclass
class State:
    """A state of the part solved: its mesh, the solution read (`facet_shell.FacetSolution`), the loads at their stated size, each
    limit found and what the page draws."""

    name: str
    site: SiteMesh
    solution: object
    ours: object
    starts: dict
    carries: dict
    glue: dict | None
    near: dict | None
    lowest: Lowest
    buckles: float | None  # the buckling factor, where the walls buckle before the fibres break
    moves_m: float = 0.0  # how far the damaged wall leaves its own plane at the load the state carries
    pushed_across: bool = False  # whether the loads push the damaged wall across its plane, not only along it
    posed: Posed | None = None  # what the solve was given, for the model files
    glue_used: np.ndarray | None = None  # each element of the patch, the most the adhesive under it uses, percent of its shear strength; NaN elsewhere
    linear: dict = field(default_factory=dict)  # `starts`, `carries` and `glue` as its linear solve reads them, for `settle_check`
    first: np.ndarray | None = None  # its linear solve's displacements at the loads as stated, for the model files


@dataclass(frozen=True)
class Lowest:
    """Each element's lowest strength ratio at the loads as stated, by the setup's criterion, with the ply it is in, counted from side A
    from 1, that ply's angle and whether the face lies toward side A."""

    ratio: np.ndarray
    ply: np.ndarray
    angle: np.ndarray
    toward_side_a: np.ndarray


def point_loaded_nodes(model: PartModel, setup: Setup) -> np.ndarray:
    """The nodes a support holds or an edge or point load is put on, corner nodes and middles alike."""
    found = [np.array(sorted(held_nodes(model, setup)[1]), dtype=np.int64)]
    for load in setup.loads:
        if load.kind in ("edge force", "edge moment"):
            found += [model.edge_lines[pair].ravel() for pair in load.on]
        elif load.kind == "point force":
            found.append(np.array([int(np.argmin(np.linalg.norm(model.mesh.nodes - load.at_m, axis=1)))]))
    return np.unique(np.concatenate(found)) if found else np.zeros(0, dtype=np.int64)


def trusted(site: SiteMesh, setup: Setup, part_map: dict) -> np.ndarray:
    """The elements whose stress belongs to the part and not to how its supports and loads are drawn: the place's own, and every other
    farther than `AWAY_SHARE` of its wall's narrowest span from a held or loaded node and from each singular place of the model."""
    model = site.model
    middle = model.mesh.nodes[model.mesh.elements[:, :4]].mean(axis=1)
    span = {wall["id"]: float(wall["size_mm"][1]) * MM for wall in part_map["walls"]}
    reach = np.array([AWAY_SHARE * span.get(str(wall), 0.0) for wall in model.wall_of])
    places = [model.mesh.nodes[point_loaded_nodes(model, setup)], singular_places(model, setup, part_map)[0]]
    places = np.vstack([p for p in places if len(p)]) if any(len(p) for p in places) else np.zeros((0, 3))
    out = np.ones(len(middle), dtype=bool)
    if len(places):
        out = cKDTree(places).query(middle)[0] > reach
    return out | (site.ring_of >= 0)


@dataclass(frozen=True)
class BesideHoles:
    """The elements beside a hole's edge, the damage's own among them: `inside`, those whose middle lies nearer than the point distance,
    where the fibres are not read, and `on`, those from it to twice as far, with each one's direction along the edge."""

    inside: np.ndarray
    on: np.ndarray
    along: np.ndarray


def beside_holes(site: SiteMesh, d0_m: float, damage_edge_m: float | None, centre: np.ndarray, normal: np.ndarray) -> BesideHoles:
    """The part's elements beside its holes' edges (`BesideHoles`); `damage_edge_m` is the radius of a damage that is a hole."""
    model = site.model
    count = len(model.wall_of)
    distance, along = np.full(count, np.inf), np.zeros((count, 3))
    middle = model.mesh.nodes[model.mesh.elements[:, :4]].mean(axis=1)
    if damage_edge_m is not None:
        mine = site.ring_of >= 0
        distance[mine] = site.radius_m[mine] - damage_edge_m
        around = np.cross(normal, middle[mine] - centre)
        along[mine] = around / np.linalg.norm(around, axis=1)[:, None]
    for hole in model.holes:
        on = np.zeros(model.mesh.nodes.shape[0], dtype=bool)
        on[hole["nodes"]] = True
        mine = np.flatnonzero(model.wall_of == hole["wall"])
        quads = model.mesh.elements[mine][:, :4]
        sides = np.stack([quads, np.roll(quads, -1, axis=1)], axis=2).reshape(-1, 2)
        sides = sides[on[sides].all(axis=1)]
        if not len(sides):
            continue
        a, b = model.mesh.nodes[sides[:, 0]], model.mesh.nodes[sides[:, 1]]
        share = np.linspace(0, 1, 9)[None, :, None]
        edge = (a[:, None] * (1 - share) + b[:, None] * share).reshape(-1, 3)
        far, at = cKDTree(edge).query(middle[mine])
        nearer = far < distance[mine]
        distance[mine[nearer]] = far[nearer]
        side = ((b - a) / np.linalg.norm(b - a, axis=1)[:, None])[at // 9]
        along[mine[nearer]] = side[nearer]
    inside = distance < d0_m * (1 - 0.02)  # a row laid at the point distance counts as on it
    return BesideHoles(inside, ~inside & (distance <= 2 * d0_m), along)


def fibres_along_edge(solution, ours, elements: np.ndarray, along: np.ndarray) -> np.ndarray:
    """The factor each of `elements` breaks its first fibres at by the point stress rule as it was published (NTRS 20070035071, eq. 12):
    the laminate's load along the hole's edge there, N_tt with its moment M_tt, put on the laminate by itself, without the load across
    the edge, which the rule leaves out and which would lower the fibres' stretch."""
    direction = along[elements]
    local = np.einsum("kij,kj->ki", solution.frames.rotation[elements], direction)
    c, s = local[:, 0], local[:, 1]
    onto, back = np.column_stack([c * c, s * s, 2 * c * s]), np.column_stack([c * c, s * s, c * s])
    force = (solution.section_force[elements] * onto).sum(axis=1)[:, None] * back
    moment = (solution.moment[elements] * onto).sum(axis=1)[:, None] * back
    out = np.full(len(elements), np.inf)
    section_of = np.asarray(solution.shell.section_of)[elements]
    for k, section in enumerate(solution.shell.sections):
        rows = np.flatnonzero(section_of == k)
        if not rows.size:
            continue
        compliance = np.linalg.inv(np.block([[section.A, section.B], [section.B, section.D]]))
        state = np.hstack([force[rows], moment[rows]]) @ compliance.T
        _, _, _, stress = ply_surface_arrays(list(ours.plies[k]), at_middle(state[:, :3], state[:, 3:], section.offset), state[:, 3:])
        for j, ply in enumerate(ours.plies[k]):
            if ply.material.strengths is not None:
                for face in range(2):
                    out[rows] = np.minimum(out[rows], _fibre_ratio(ply.material, stress[:, j, face])[0])
    return out


def _fibre_ratio(material: Lamina, stress: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """How many times the stress [sigma1, sigma2, tau12] may grow before a ply's fibres reach their strength, and whether it is the
    second direction's of a woven ply that reach it."""
    s = material.strengths
    one = np.where(stress[:, 0] >= 0, s.F1t, s.F1c) / np.maximum(np.abs(stress[:, 0]), 1e-9)
    if material.E2 <= WOVEN_SHARE * material.E1:
        return one, np.zeros(len(one), dtype=bool)
    two = np.where(stress[:, 1] >= 0, s.F2t, s.F2c) / np.maximum(np.abs(stress[:, 1]), 1e-9)
    return np.minimum(one, two), two < one


def _cracked(material: Lamina) -> Lamina:
    """The ply with its matrix cracked through: its fibres' stiffness kept, `CRACKED` of the rest."""
    woven = material.E2 > WOVEN_SHARE * material.E1
    E2 = material.E2 if woven else CRACKED * material.E2
    return material.model_copy(update={"E2": E2, "G12": CRACKED * material.G12, "nu12": material.nu12 if woven else material.nu12 * 0.0})


def held_by_matrix(plies: tuple[Ply, ...], force: np.ndarray) -> bool:
    """Whether a laminate's in-plane load (N/m, in its own axes) is held by its matrix: with every ply's matrix cracked it gives more
    than `MATRIX_HELD` times as much under that load, or its fibres take more than `MATRIX_FIBRES` times the stress."""
    engine = [EnginePly(material=p.lamina, angle_deg=p.angle_deg, thickness_m=p.thickness_m) for p in reversed(plies)]
    broken = [EnginePly(material=_cracked(p.material), angle_deg=p.angle_deg, thickness_m=p.thickness_m) for p in engine]
    stretch, worst = [], []
    for stack, strengths in ((engine, engine), (broken, engine)):
        A = np.asarray(abd_matrices(stack)[0])
        strain = np.linalg.solve(A, force)
        stretch.append(float(force @ strain))
        _, _, _, stress = ply_surface_arrays(stack, strain[None], np.zeros((1, 3)))
        stress = stress.reshape(-1, 3)
        ratio = [float(_fibre_ratio(ply.material, stress[2 * k:2 * k + 1])[0][0]) for k, ply in enumerate(strengths)]
        worst.append(min(ratio))
    return stretch[1] > MATRIX_HELD * stretch[0] or worst[0] > MATRIX_FIBRES * worst[1]


def solve_state(name: str, model: PartModel, stated: Setup, part_map: dict, damage: Damage, patch: Patch | None, centre_m: np.ndarray, normal: np.ndarray,
                radius_mm: float, d0_mm: float, matrix: bool | None, finer: float = 1.0, once: bool = False) -> State:
    """One state of the part, solved and read (see the module). `matrix`: whether the wall's laminate is held by its matrix there.
    `finer` as `rings_of` takes it. With `once` the state is read from its linear solve alone, without the walls' own pull."""
    rings, drawn = rings_of(name, damage, patch, radius_mm, d0_mm, finer)
    site = lay(model, stated, damage.wall, centre_m, normal, rings, drawn)
    over_hole = np.zeros(len(site.patch), dtype=bool)
    for k, ring in enumerate(rings):
        if ring.base is None:
            over_hole |= site.ring_of == k
    loaded = replace(site.model, wall_of=np.where(over_hole, damage.wall, site.model.wall_of))  # a pressure over the hole pushes the patch
    hole = None
    if name == "damaged" and damage.through:
        round_it = np.unique(site.model.mesh.elements[(site.ring_of == 0)][:, :4])
        far = np.linalg.norm(site.model.mesh.nodes[round_it] - centre_m, axis=1)
        hole = {"wall": damage.wall, "hole": "damage", "is": "round", "across_mm": damage.diameter_mm, "half_mm": damage.diameter_mm / 2,
                "centre_mm": centre_m / MM, "nodes": round_it[far < damage.diameter_mm / 2 * MM * (1 + 1e-6)]}
    ours = our_shell(site.model, site.setup)
    loads = our_loads(loaded, site.setup, ours)
    owned, held, axes = our_holds(site.model, site.setup, ours)
    forces = loads.forces + facet_pressure_loads(ours.shell, loads.pressure)

    def solved(added=None):
        return solve_facet(ours.shell, held, forces, ties=site.model.ties, glued=site.model.glued, axes=axes, added=added)

    keep = trusted(site, stated, part_map)
    edge = damage.diameter_mm / 2 * MM if hole is not None else None
    beside = beside_holes(site, d0_mm * MM, edge, centre_m, normal)
    acted = np.flatnonzero(np.abs(loads.forces).sum(axis=1) > 0)
    acted = np.union1d(acted, np.array([node for node, _ in held], dtype=np.int64))
    reading = replace(site.model, holes=[*site.model.holes, *([hole] if hole else [])])
    try:
        first = solved()
    except KernelError as exc:
        raise solve_refusal(exc) from exc
    pull = assemble_geometric(ours.shell, first.section_force, across_only=True)

    def at(factor: float | None) -> tuple[object, dict]:
        """The solve with the walls' pull at `factor` times the loads (None: without it), read."""
        solution = first if factor is None else solved(factor * pull)
        return solution, _limits(solution, ours, reading, site, stated, rings, keep, beside, acted, patch, damage, normal, centre_m,
                                 matrix)

    def buckling() -> float | None:
        modes = buckling_modes(first, list(held), count=1, ties=site.model.ties, glued=site.model.glued, axes=axes)
        return float(modes.factors[0]) if modes.factors.size else None

    linear = at(None)
    solution, found, buckles = (*linear, None) if once else load_carried(lambda factor: linear if factor is None else at(factor), buckling)
    read_first = {name: dict(linear[1][name] or {}) for name in ("starts", "carries", "glue")}
    if buckles is not None:
        found["carries"] = {"factor": buckles, "is": "buckling", "in": "the part's walls", "at_mm": None}
    mine = np.unique(site.model.mesh.elements[loaded.wall_of == damage.wall][:, :4])
    across = float(np.abs(forces[mine, :3] @ normal).sum())
    pushed = across > 1e-6 * float(np.abs(forces[:, :3]).sum())
    carried = found["carries"].get("factor") or 0.0
    moves = 0.0 if buckles is not None or not math.isfinite(carried) else carried * out_of_plane(site.model.mesh.nodes[mine], solution.displacement[mine, :3], normal)
    return State(name, site, solution, ours, found["starts"], found["carries"], found["glue"], found["near"], found["lowest"], buckles,
                 moves, pushed, Posed(owned, held, axes, forces), found["glue_used"], linear=read_first, first=first.displacement)


def settle_check(state: State, again: Callable[[], State]) -> dict | None:
    """Whether a state's loads have settled at the ends of its steps: `again()` solves it once more with every first row there half as long.
    The two are compared by their linear solves, which a finer mesh moves as it does the last one's, so one more solve is enough. Answers how far the first ply's crack, the fibres' break and the adhesive's limit
    move, the most of them (`moves`, a share, and `load`, which it is) and whether that is within `SETTLED`. A load the walls buckle at
    has nothing to do with a step's end and is not compared. None where the state has no such load."""
    if not any(found.get("factor") for found in state.linear.values()):
        return None
    finer = again().linear
    names = {"starts": "starts", "glue": "adhesive", **({"carries": "carries"} if state.buckles is None else {})}
    moved = [(abs(state.linear[name]["factor"] / finer[name]["factor"] - 1), said) for name, said in names.items()
             if state.linear[name].get("factor") and finer[name].get("factor")]
    if not moved:
        return None
    moves, load = max(moved)
    return {"moves": _round(moves), "load": load, "settled": moves <= SETTLED}


def out_of_plane(nodes: np.ndarray, displacement: np.ndarray, normal: np.ndarray) -> float:
    """How far a flat wall leaves a plane as it moves: the range of its nodes' movement along its normal, the wall's own shift and tilt
    taken out."""
    moved = displacement @ normal
    flat = np.column_stack([np.ones(len(nodes)), nodes - nodes.mean(axis=0)])
    fitted, *_ = np.linalg.lstsq(flat, moved, rcond=None)
    return float(np.ptp(moved - flat @ fitted))


def load_carried(at: Callable[[float | None], tuple[object, dict]], buckling: Callable[[], float | None]) -> tuple[object, dict, float | None]:
    """The load a state carries, as the one its walls' pull is taken at: `at(factor)` solves with the pull at that factor and reads the
    factor the fibres break at, so the two are the same at the load carried. Starting from the linear solve's, each solve's answer is the
    next one's pull; where that would leave what the solves have bracketed, the middle of the bracket is. A pull that leaves the shell no
    stiffness is past its buckling load, `buckling()`; where the fibres still hold at `NEAR_BUCKLING` of it, the walls buckle first.
    Answers the last solve, what was read from it and the buckling factor, or None where the fibres break first."""
    solution, found = at(None)
    aim = found["carries"]["factor"]
    low, high, limit = 0.0, math.inf, None
    for _ in range(MOST_TURNS):
        if aim is None or not math.isfinite(aim) or aim <= 0:
            break
        try:
            solution, found = at(aim)
        except KernelError:
            if limit is None:
                limit = buckling()
            high = min(high, aim)
            if limit is None or limit >= aim:  # not the walls' pull: the solve itself failed
                raise
            aim = NEAR_BUCKLING * limit
            continue
        breaks = found["carries"]["factor"]
        if breaks is None:
            break
        if abs(breaks - aim) <= SAME_LOAD * aim:
            return solution, found, None
        if limit is not None and aim >= NEAR_BUCKLING * limit * (1 - 1e-9) and breaks > aim:
            return solution, found, limit
        if breaks > aim:
            low = max(low, aim)
        else:
            high = min(high, aim)
        aim = breaks if low < breaks < high else ((low + high) / 2 if math.isfinite(high) else 2 * low)
    return solution, found, None


def _plies_before(have: int, ring: int, patched: bool, damage: Damage, patch: Patch | None) -> tuple[int, int]:
    """How many of the wall's plies lie on side A's side of a stack of `have` plies at the place, and how many the numbers count: a ply
    left in a cut wall, or laid in its place, keeps the number it has in the whole wall. A patch with cover plies counts its own."""
    whole = len(damage.plies)
    if ring < 0 or have >= whole or (patched and patch is not None and patch.cover_angles):
        return 0, have
    cut_from_a = (patch.cut_from if patch is not None else damage.side) == "side_a"
    return (whole - have if cut_from_a != patched else 0), whole


def beside_step(site: SiteMesh, rings: list[Ring], element: int) -> bool:
    """Whether an element of the place lies within its own stack's thickness of where a step of the patch ends. There a ply's stress turns
    within the plies' thickness, which a plate cannot follow, so what is read is an estimate (`basis_words`)."""
    if not any(ring.patch is not None for ring in rings):
        return False
    ring = rings[int(site.ring_of[element])]
    stack = ring.patch if site.patch[element] else ring.base
    thickness = sum(p.thickness_m for p in stack.plies)
    return min(abs(site.radius_m[element] - other.outer_m) for other in rings[:-1]) <= thickness


def _limits(solution, ours, reading: PartModel, site: SiteMesh, stated: Setup, rings: list[Ring], keep: np.ndarray, beside: BesideHoles,
            acted: np.ndarray, patch: Patch | None, damage: Damage, normal: np.ndarray, centre: np.ndarray, matrix: bool | None) -> dict:
    """The loads a state's first damage starts at and it carries, as factors, from one solution (see the module)."""
    setup, model = site.setup, site.model
    faces = facet_ply_faces(solution, ours.plies, points=((0.0, 0.0),))
    ratio = facet_strength_ratios(faces, solution, ours.plies, stated.criterion, stated.f12_star)
    fibre = np.full(len(ratio), np.inf)
    second = np.zeros(len(ratio), dtype=bool)
    region = model.region_of[faces.element]
    for s, stack in enumerate(ours.plies):
        rows = np.flatnonzero(region == s)
        for k, ply in enumerate(stack):
            mine = rows[faces.ply[rows] == k]
            if mine.size and ply.material.strengths is not None:
                fibre[mine], second[mine] = _fibre_ratio(ply.material, faces.stress_12[mine])
    count = len(model.wall_of)
    read = [(faces, ratio)]

    def place(rows, k: int, kind: str) -> dict:
        element = int(rows.element[k])
        s = int(model.region_of[element])
        side_a = len(ours.plies[s]) - 1 - int(rows.ply[k])
        ring = int(site.ring_of[element])
        patched = bool(site.patch[element])
        before, counted = _plies_before(len(ours.plies[s]), ring, patched, damage, patch)
        return {"factor": None, "is": kind, "wall": str(model.wall_of[element]), "in": _where_words(site, rings, element, damage, patch),
                "ply": before + side_a + 1, "plies": counted, "angle_degrees": float(setup.regions[s].plies[side_a].angle_deg),
                "at_mm": _mm_point(rows.place[k]), "in_patch": patched, "in_place": ring >= 0,
                "from_middle_mm": _round(site.radius_m[element] / MM) if ring >= 0 else None,
                **({"beside_step": True} if ring >= 0 and beside_step(site, rings, element) else {})}

    def least(rows, values, among) -> tuple[float, int] | None:
        chosen = np.flatnonzero(among & np.isfinite(values))
        if not chosen.size:
            return None
        k = int(chosen[np.argmin(values[chosen])])
        return float(values[k]), k

    # First damage: every ply face at the elements' middles, and at the holes' edges the sides along them.
    start = least(faces, ratio, keep[faces.element])
    starts = {"factor": None, "is": "none"} if start is None else {**place(faces, start[1], "ply"), "factor": start[0]}
    if reading.holes:
        sided, _ = hole_edge_faces(reading, solution, ours.plies, acted)
        if sided.element.size:
            edge_ratio = facet_strength_ratios(sided, solution, ours.plies, stated.criterion, stated.f12_star)
            read.append((sided, edge_ratio))
            best = least(sided, edge_ratio, keep[sided.element])
            if best is not None and (starts["factor"] is None or best[0] < starts["factor"]):
                starts = {**place(sided, best[1], "ply"), "factor": best[0]}

    # Fibres: each ply's own stress and, beside a hole, the laminate's load along its edge by itself. A wall or a place held by its
    # matrix carries its first failure and no more.
    values = fibre.copy()
    if beside.on.any():
        chosen = np.flatnonzero(beside.on)
        whole = np.full(len(beside.on), np.inf)
        whole[chosen] = fibres_along_edge(solution, ours, chosen, beside.along)
        lowest_row = np.full(len(beside.on), np.inf)
        np.minimum.at(lowest_row, faces.element, fibre)
        worst = beside.on[faces.element] & (fibre == lowest_row[faces.element])  # the ply its own stress is worst in stands for it
        values[worst] = np.minimum(values[worst], whole[faces.element[worst]])
    if matrix:
        values = np.minimum(values, ratio)
    allowed = keep[faces.element] & ~beside.inside[faces.element]
    found = least(faces, values, allowed)
    carries = {"factor": None, "is": "none"}
    if found is not None:
        k = found[1]
        in_compression = bool(faces.stress_12[k, 1 if second[k] else 0] < 0)
        carries = {**place(faces, k, "matrix" if matrix and ratio[k] <= fibre[k] else "fibres"), "factor": found[0], "compression": in_compression}
    near = least(faces, values, ~keep[faces.element] & ~beside.inside[faces.element])
    near_out = None
    if near is not None and (carries["factor"] is None or near[0] < carries["factor"]):
        near_out = {**place(faces, near[1], "fibres"), "factor": near[0]}

    glue, glue_used = None, None
    if model.glued and site.glue_of:
        mine = model.glued[min(s.start for s in site.glue_of.values()):]
        stress = glue_stresses(solution.displacement, mine)
        across = stress @ normal
        shear = np.linalg.norm(stress - across[:, None] * normal, axis=1)
        offset = min(s.start for s in site.glue_of.values())
        k = int(np.argmax(shear))
        ring = next(i for i, s in site.glue_of.items() if s.start - offset <= k < s.stop - offset)
        at = model.mesh.nodes[mine[k].node]
        strength = patch.adhesive["shear_strength_MPa"] * 1e6
        arm = at - centre
        away = float(np.linalg.norm(arm - (arm @ normal) * normal))
        glue = {"factor": strength / float(shear[k]), "is": "adhesive", "in": f"the adhesive under {rings[ring].name}", "at_mm": _mm_point(at),
                "from_middle_mm": _round(away / MM), "peak_shear_MPa": _round(shear[k] / 1e6), "peak_peel_MPa": _round(float(np.abs(across).max()) / 1e6),
                "step": rings[ring].name,
                "by_step": [{"step": rings[i].name, "used_percent": _round(100 * float(shear[s.start - offset: s.stop - offset].max()) / strength)}
                            for i, s in sorted(site.glue_of.items(), reverse=True)]}
        # Under each element of the patch, the most its own step's adhesive carries at its nodes, so the largest drawn is the answer's.
        glue_used = np.full(count, np.nan)
        for i, s in site.glue_of.items():
            on_node = np.zeros(model.mesh.nodes.shape[0])
            np.maximum.at(on_node, [g.node for g in mine[s.start - offset: s.stop - offset]], shear[s.start - offset: s.stop - offset])
            over = (site.ring_of == i) & site.patch
            glue_used[over] = 100.0 * on_node[model.mesh.elements[over]].max(axis=1) / strength
        if starts["factor"] is None or glue["factor"] < starts["factor"]:
            starts = {**glue}
    return {"starts": starts, "carries": carries, "glue": glue, "near": near_out, "lowest": _lowest(read, count, ours, setup, site, damage, patch),
            "glue_used": glue_used}


def _lowest(read: list, count: int, ours, setup: Setup, site: SiteMesh, damage: Damage, patch: Patch | None) -> Lowest:
    """Each element's lowest ratio over every ply face read of it (`Lowest`), its ply numbered as the answer numbers it."""
    model = site.model
    element = np.concatenate([faces.element for faces, _ in read]).astype(np.int64)
    ratio = np.concatenate([np.asarray(values, dtype=float) for _, values in read])
    ply = np.concatenate([faces.ply for faces, _ in read]).astype(np.int64)
    face = np.concatenate([faces.face for faces, _ in read]).astype(np.int64)
    order = np.lexsort((ratio, element))
    first = order[np.r_[True, np.diff(element[order]) != 0]]
    lowest, number, angle, toward = np.full(count, np.inf), np.zeros(count, dtype=np.int64), np.full(count, np.nan), np.zeros(count, dtype=np.int64)
    at = element[first]
    lowest[at], toward[at] = ratio[first], face[first]  # an element's normal points out of side A: a ply's top face lies toward it
    region = model.region_of[at]
    deep = np.array([len(stack) for stack in ours.plies])
    number[at] = deep[region] - ply[first]
    angle[at] = [setup.regions[s].plies[k - 1].angle_deg for s, k in zip(region.tolist(), number[at].tolist(), strict=True)]
    stacks = {(r, int(k), bool(on)) for r, k, on in zip(region.tolist(), site.ring_of[at].tolist(), site.patch[at].tolist(), strict=True)}
    before = {key: _plies_before(len(ours.plies[key[0]]), key[1], key[2], damage, patch)[0] for key in stacks}
    number[at] += [before[r, int(k), bool(on)] for r, k, on in zip(region.tolist(), site.ring_of[at].tolist(), site.patch[at].tolist(), strict=True)]
    return Lowest(lowest, number, angle, toward)


def _where_words(site: SiteMesh, rings: list[Ring], element: int, damage: Damage, patch: Patch | None) -> str:
    """Where an element lies, in words an engineer reads."""
    ring = int(site.ring_of[element])
    wall = damage.wall_name or f"wall {damage.wall}"
    if ring < 0:
        owner = str(site.model.wall_of[element])
        mine = wall if owner == damage.wall else f"wall {owner}"
        middle = site.model.mesh.nodes[site.model.mesh.elements[element, :4]].mean(axis=0)
        for hole in site.model.holes:
            far = np.linalg.norm(site.model.mesh.nodes[hole["nodes"]] - middle, axis=1).min()
            if hole["wall"] == owner and far <= BY_A_HOLE * float(hole["across_mm"]) * MM:
                return f"{mine}, beside hole {hole['hole']}"
        return f"{mine}, away from the damage" if owner == damage.wall else mine
    name = rings[ring].name
    far = site.radius_m[element] / MM - damage.diameter_mm / 2
    if site.patch[element]:
        return f"the patch, {name}" if name.startswith(("over", "the")) else f"the patch over {name}"
    if name == "round the damage":
        return f"{wall}, {_shown(max(far, 0.0))} mm from the damage's edge" if far < damage.diameter_mm else f"{wall}, away from the damage"
    if name == "round the patch":
        return f"{wall}, beside the patch's edge"
    if name in ("the plies left under the damage", "where the damage is"):
        return name if name.startswith("the plies") else f"{wall}, where the damage is"
    return f"{wall} under {name}"


# ------------------------------------------------------------------------------------------------------------------------- the answer

def _wall_words(wall: dict, lower: bool = False) -> str:
    name = wall.get("name")
    return f"{'wall' if lower else 'Wall'} {wall['id']}" + (f" ({name})" if name else "")


def _side_words(side: str) -> str:
    return "side A" if side == "side_a" else "side B"


def _site_refusal(line, damage: Damage, names: dict) -> str:
    what = {"edge": "an edge", "hole": "a hole", "joint": "where another wall meets it"}[line.is_]
    return (f"The damage reaches {_shown(damage.diameter_mm / 2)} mm from its middle, and {what} of {_wall_words(names[damage.wall], lower=True)} is "
            f"{_shown(line.distance_m / MM)} mm away: damage at an edge, a hole or a joint is not worked yet")


def _stretch_refusal(moves_m: float, thickness_m: float, damage: Damage, names: dict) -> str:
    return (f"The loads push {_wall_words(names[damage.wall], lower=True)} across its plane, and before its fibres break it would move about {_shown(float(f'{moves_m / MM:.2g}'))} mm, "
            f"{_shown(float(f'{moves_m / thickness_m:.2g}'))} times its thickness. Past about half its thickness a wall stiffens as it stretches, which is not worked "
            "here yet, so no load can be given. Loads along the wall, a pull, a push or a shear on its edges, are worked")


def work_damage(step_path: Path | str, part_map: dict, setup: dict, damage: dict, patch: dict | None = None, repaired: bool = True,
                point_distance_mm: float | None = None, element_size_mm: float | None = None,
                on_stage: Callable[[str, str | None], None] | None = None) -> tuple[dict, dict[str, State]]:
    """The damaged part's answer (`anisotropy.damaged-part.v1`, see the module) and its states as solved, for what the page draws.
    `patch` holds what the engineer states of the patch, the rest suggested; with `repaired` False only the undamaged and the damaged
    part are worked, and where no patch can be cut there the answer holds them with `no_patch`, the sentence that says why. `on_stage` is told each stage (`check`, `mesh`, `undamaged`, `damaged`, `patch`, `repaired`) as it begins. Raises
    `DamagedPartRefused` (a `part_solve.PartSolveRefused`) in a plain sentence."""
    began = time.monotonic()
    tell = on_stage or (lambda _stage, _step: None)
    tell("check", None)
    step_path = Path(step_path)
    surface_walls(part_map)
    setup_ready(part_map, setup)
    read, _ = read_asked({"damage": damage, "repaired": repaired, **({} if patch is None else {"patch": patch})}, setup, part_map)
    d0 = POINT_DISTANCE_MM if point_distance_mm is None else _positive(point_distance_mm, "The distance from a hole's edge")
    if not POINT_DISTANCE_RANGE[0] <= d0 <= POINT_DISTANCE_RANGE[1]:
        raise DamagedPartRefused(f"The distance from a hole's edge the fibres are read at is from {POINT_DISTANCE_RANGE[0]:g} to "
                                 f"{POINT_DISTANCE_RANGE[1]:g} mm")
    stated = read_setup(part_map, setup)
    walls = {wall["id"]: wall for wall in part_map["walls"]}
    wall = walls[read.wall]
    normal = np.asarray(wall["normal"], dtype=float)
    normal /= np.linalg.norm(normal)
    # Holes the damage swallows are gone with it; every other line of the wall must lie clear of it.
    swallowed = tuple(h["id"] for h in wall.get("holes") or []
                      if np.linalg.norm(np.subtract(h["centre_mm"], read.at_mm)) + _hole_reach(h) <= read.diameter_mm / 2 + SWALLOWED_MM)
    used = {ident for support in stated.supports for w, ident in support.on if w == read.wall}
    used |= {ident for load in stated.loads if load.kind in ("edge force", "edge moment") for w, ident in load.on if w == read.wall}
    if set(swallowed) & used:
        raise DamagedPartRefused(f"The damage takes in hole {sorted(set(swallowed) & used)[0]}, which a support or a load is on: say where "
                                 "that support or load goes once the hole is damaged")
    if swallowed and not read.through:
        raise DamagedPartRefused("The damage takes in a hole of the wall and goes only part of the way through it: damage round a hole is worked "
                                 "through the wall only for now")

    size, rule = (element_size_mm, None) if element_size_mm is not None else default_element_size(part_map)
    plies = [next(len(r.plies) for r in stated.regions if w["id"] in r.walls) for w in part_map["walls"]]
    most = most_elements_for(MOST_ELEMENTS, plies, [float(w["area_mm2"]) for w in part_map["walls"]])
    if element_size_mm is None:
        size, rule = size_within_ceiling(part_map, most, plies if most < MOST_ELEMENTS else None)
    # A hole whose own elements are longer than twice the point distance is laid finer, so a row's middle lies on that distance.
    finer = [Refine(f"point-{w['id']}-{h['id']}", w["id"], None, h["id"], None, 2 * d0) for w in part_map["walls"] for h in w.get("holes") or []
             if min(ring_edge(h), size) > 2 * d0 and not (w["id"] == read.wall and h["id"] in swallowed)]
    if finer and expected_elements(part_map, size) + sum(1.2e3 * _hole_reach(_hole(walls, r)) / 25 for r in finer) <= most:
        stated = replace(stated, refine=(*stated.refine, *finer))
    else:
        finer = []

    tell("mesh", None)
    at = np.asarray(read.at_mm) * MM
    plain = build_model(step_path, part_map, stated, float(size), rule)
    spot, off = site_on_wall(plain.mesh, plain.wall_of, read.wall, at) if not swallowed else (at - ((at - _centre(wall)) @ normal) * normal, 0.0)
    tolerance = max(point_tolerance_mm(0.0), sum(p.thickness_m for p in read.plies) / MM)
    if off / MM > tolerance:
        raise DamagedPartRefused(f"The damage's middle is {_shown(off / MM)} mm from {_wall_words(wall, lower=True)}: its nearest point there is "
                                 f"({', '.join(_shown(v / MM) for v in spot)}) mm")
    lines = [line for line in (nearest_map_edge(step_path, part_map, read.wall, spot, swallowed) or nearest_line(plain.mesh, plain.wall_of, read.wall, spot, ("edge",)),
                               nearest_line(plain.mesh, plain.wall_of, read.wall, spot, ("joint",))) if line is not None]
    line = min(lines, key=lambda found: found.distance_m)
    room = line.distance_m / MM
    if room <= read.diameter_mm / 2 * 1.02:
        raise DamagedPartRefused(_site_refusal(line, read, walls))

    def circle(reach_mm: float, state: str) -> tuple[PartModel, float]:
        """The part's mesh with a place reaching past `reach_mm` left out of it."""
        radius = min(ROOM_ROUND * reach_mm, reach_mm + 0.5 * (room - reach_mm))
        return build_model(step_path, part_map, stated, float(size), rule, site=Site(read.wall, tuple(spot / MM), radius, AROUND[state])), radius

    states: dict[str, State] = {}
    tell("undamaged", None)
    edge = read.diameter_mm / 2
    beside = min(max(1.6 * edge, edge + 4 * d0), edge + 0.7 * (room - edge)) / ROOM_ROUND
    if ROOM_ROUND * beside < edge + 1.5 * d0:
        raise DamagedPartRefused(f"The damage's edge is {_shown(room - edge)} mm from the nearest edge, hole or joint of the wall, and the fibres "
                                 f"beside it are read {_shown(d0)} mm away: damage that close to an edge is not worked yet")
    model, radius = circle(beside, "undamaged")
    region = next(r for r in stated.regions if r.id == read.region)
    states["undamaged"] = solve_state("undamaged", model, stated, part_map, read, None, spot, normal, radius, d0, None)
    thickness_m = sum(p.thickness_m for p in read.plies)
    if states["undamaged"].pushed_across and states["undamaged"].moves_m > LINEAR_SHARE * thickness_m:
        raise DamagedPartRefused(_stretch_refusal(states["undamaged"].moves_m, thickness_m, read, walls))
    there = load_there(states["undamaged"], region.plies)
    matrix = held_by_matrix(region.plies, there.force)
    if matrix:
        states["undamaged"] = solve_state("undamaged", model, stated, part_map, read, None, spot, normal, radius, d0, True)
    tell("damaged", None)
    model, radius = circle(beside, "damaged")
    states["damaged"] = solve_state("damaged", model, stated, part_map, read, None, spot, normal, radius, d0, matrix)
    settles: dict[str, dict | None] = {}
    if not read.through:  # beside a hole the fibres are read a stated distance from its edge, on rows laid for it
        settles["damaged"] = settle_check(states["damaged"], lambda model=model, radius=radius: solve_state(
            "damaged", model, stated, part_map, read, None, spot, normal, radius, d0, matrix, finer=2.0, once=True))
    chosen, no_patch = None, None
    if repaired:
        tell("patch", None)
        try:
            chosen = read_patch(patch, read, there.direction, room)
        except DamagedPartRefused as refused:  # what the damaged part carries stands on its own, whatever patch fits
            no_patch = str(refused)
    if chosen is not None:
        model, radius = circle(chosen.reach_mm(read), "repaired")
        tell("repaired", None)
        states["repaired"] = solve_state("repaired", model, stated, part_map, read, chosen, spot, normal, radius, d0, matrix)
        settles["repaired"] = settle_check(states["repaired"], lambda: solve_state(
            "repaired", model, stated, part_map, read, chosen, spot, normal, radius, d0, matrix, finer=2.0, once=True))
    answer = answer_of(states, read, chosen, stated, spot, there, matrix, d0, room, settles)
    if no_patch is not None:
        answer["no_patch"] = no_patch
    answer["seconds"] = round(time.monotonic() - began, 1)
    return answer, states


@dataclass(frozen=True)
class LoadThere:
    """What the undamaged part carries where the damage is: the principal running load of larger size (N/m, signed), its direction
    (degrees from the wall's 0 direction) and the strain along it at the wall's middle; or, where the wall is bent rather than pulled
    there (`MOSTLY_BENDING`), the same of its bending moment (N), with the strain at the face that is stretched. `force` is the wall's
    in-plane load, or for a wall bent the load that puts as much in its faces (N/m, its own axes)."""

    size: float
    direction: float
    strain: float
    bending: bool
    force: np.ndarray


def load_there(state: State, plies: tuple[Ply, ...]) -> LoadThere:
    """The load at the damage's place in the undamaged part (`LoadThere`), the mean over the place."""
    inside = np.flatnonzero(state.site.ring_of == 0)
    solution = state.solution
    N, M = solution.section_force[inside].mean(axis=0), solution.moment[inside].mean(axis=0)
    strain, curvature = solution.strain[inside].mean(axis=0), solution.curvature[inside].mean(axis=0)
    thickness = sum(p.thickness_m for p in plies)
    pulled, bent = float(principal_loads(N[None])[0][0]), float(principal_loads(M[None])[0][0])
    if pulled == 0 and bent == 0:
        raise DamagedPartRefused("The loads put no load where the damage is, so there is none to carry past it")
    bending = abs(pulled) < MOSTLY_BENDING * 6 * abs(bent) / thickness
    size, _, direction = principal_loads((M if bending else N)[None])
    theta = float(direction[0])
    c, s = math.cos(math.radians(theta)), math.sin(math.radians(theta))
    turn = np.array([c * c, s * s, c * s])
    along = abs(float(curvature @ turn)) * thickness / 2 if bending else float(strain @ turn)
    return LoadThere(float(size[0]), theta, along, bending, M * 6 / thickness if bending else N)


def _centre(wall: dict) -> np.ndarray:
    return np.asarray(wall["centre_mm"], dtype=float) * MM


def _hole(walls: dict, refine: Refine) -> dict:
    return next(h for h in walls[refine.wall]["holes"] if h["id"] == refine.hole)


def _hole_reach(hole: dict) -> float:
    return float(hole["diameter_mm"]) / 2 if hole.get("is") == "round" else float(np.linalg.norm(hole["size_mm"])) / 2


def loads_at(stated: Setup, factor: float) -> list[dict]:
    """The setup's loads at `factor` times their size, as a part's first ply failure states its own (`part_solve.first_ply_failure`)."""
    return [{"id": load.id, "is": load.kind,
             **({"force_N": [_round(v * factor) for v in load.force_N]} if load.force_N is not None else {}),
             **({"moment_N_mm": [_round(v / MM * factor) for v in load.moment_Nm]} if load.moment_Nm is not None else {}),
             **({"pressure_kPa": _round(load.pressure_Pa / 1e3 * factor)} if load.pressure_Pa is not None else {}),
             **({"acceleration_m_s2": [_round(v * factor) for v in load.acceleration]} if load.acceleration is not None else {})}
            for load in stated.loads]


def materials_said(plies: tuple[Ply, ...]) -> list[dict]:
    """The plies' materials the answer rests on: each id, for one of the library's its name (the setup's own has none), and the values
    every state was solved and judged with, MPa and Poisson's ratio: the elastic constants, G13 and G23 as the solve took them (`assumed`
    names those no one stated and no record gives, `out_of_plane`), and the strengths, compressive ones as positive sizes. A library
    material also says its `source` and what each strength is there (`strength_basis`: a mean, an allowable, and for a shear strength
    read at a strain, that strain)."""
    from anisotropy_engine.library import library_material

    from .part_setup import MATERIAL_ID
    from .part_solve import out_of_plane as shear_across

    out = []
    for ident, ply in sorted({p.material: p for p in plies}.items()):
        mine, strong = ply.lamina, ply.lamina.strengths
        G13, G23 = shear_across(ply)
        values = {"E1": mine.E1, "E2": mine.E2, "G12": mine.G12, "G13": G13, "G23": G23,
                  **({} if strong is None else {key: getattr(strong, key) for key in ("F1t", "F1c", "F2t", "F2c", "F6")})}
        held = None if MATERIAL_ID.fullmatch(ident) else library_material(*ident.split("/", 1))
        bases = [] if held is None or strong is None else [v for v in held.values if v.role in ("F1t", "F1c", "F2t", "F2c", "F6")]
        read_at = {"F12-5pct": ", at 5 % strain", "F12-max": ", the largest before 5 % strain"}
        out.append({"id": ident, "name": None if held is None else held.name, "source": None if held is None else held.citation,
                    "nu12": _round(mine.nu12), "values_MPa": {key: _round(value / 1e6) for key, value in values.items()},
                    "assumed": [key for key, own in zip(("G13", "G23"), ply.shear_moduli, strict=True) if own is None],
                    "strength_basis": {v.role: f"{v.basis}{read_at.get(v.key, '')}" for v in bases if v.basis}})
    return out


def answer_of(states: dict[str, State], damage: Damage, patch: Patch | None, stated: Setup, spot: np.ndarray, there: LoadThere, matrix: bool,
              d0_mm: float, room_mm: float, settles: dict[str, dict | None] | None = None) -> dict:
    """The one answer: the states side by side, the patch, what the numbers rest on and what is not in them."""
    loads = loads_at(stated, 1.0)
    unit = "moment_N" if there.bending else "running_N_per_mm"  # a moment per width, N mm / mm
    size = abs(there.size) if there.bending else abs(there.size) / 1e3

    def limit(found: dict) -> dict:
        factor = found.get("factor")
        if factor is None or not math.isfinite(factor):
            return {**found, "factor": None}
        return {**found, "factor": _round(factor), unit: _round(size * factor), "strain": _round(abs(there.strain) * factor),
                "loads": loads_at(stated, factor)}

    rows = []
    for name in STATES:
        state = states.get(name)
        if state is None:
            continue
        row = {"is": name, "starts": limit(state.starts), "carries": limit(state.carries), "elements": int(len(state.site.model.wall_of)),
               "moves_out_of_plane_mm": _round(state.moves_m / MM)}
        if state.near is not None:
            row["near_supports"] = limit(state.near)
        if state.glue is not None:
            row["adhesive"] = limit(state.glue)
        if (settles or {}).get(name) is not None:
            row["settle"] = settles[name]
        rows.append(row)
    whole = states["undamaged"].carries.get("factor")
    for row in rows:
        carried = states[row["is"]].carries.get("factor")
        if whole and carried and math.isfinite(whole) and math.isfinite(carried):
            row["of_undamaged"] = _round(carried / whole)
    # `step_rows` tells an answer whose rows at a step's end follow the plies there from one worked before they did, whose loads read high
    out = {"schema": SCHEMA, "state": "worked", "step_rows": STEP_ROWS, "damage": {**damage.said(), "at_mm": _mm_point(spot), "nearest_line_mm": _round(room_mm)},
           "loads": loads, "at_damage": {unit: _round(size), "sense": "bending" if there.bending else "tension" if there.size > 0 else "compression",
                                         "direction_degrees": _round(there.direction), "strain": _round(abs(there.strain))},
           "states": rows, "criterion": stated.criterion, "held_by_matrix": matrix, "point_distance_mm": d0_mm,
           "materials": materials_said(damage.plies)}
    if patch is not None:
        out["patch"] = patch_answer(patch, damage)
        if patch.steps > 1 or not damage.through:
            hand = hand_limit(patch, damage, there.direction)
            out["patch"]["hand"] = {"elastic_limit_N_per_mm": _round(hand / 1e3), "factor": None if there.bending else _round(hand / abs(there.size))}
    out["basis"] = basis_words(out, patch is not None)
    out["not_worked"] = NOT_WORKED[: None if patch is not None else 3]
    return out


NOT_WORKED = ["Fatigue, moisture and temperature.",
              "Plies parting from each other round the damage, and how the damage grows before the part fails.",
              "How the damage was found: the size and depth are the ones stated.",
              "What the adhesive takes past its elastic limit, and so the load the bond lets go at.",
              "How well the cut and the bond are made."]


def basis_words(answer: dict, patched: bool) -> list[str]:
    damage, d0 = answer["damage"], answer["point_distance_mm"]
    out = ["The damaged plies carry nothing: " + ("the damage is a round hole through the wall."
                                                  if damage["through"] else f"the {damage['plies'] - damage['plies_lost']} plies under it carry on."),
           "Each load is a factor on every load of the setup, read away from the supports and the loaded edges, where the stress belongs to how "
           "they are drawn."]
    if answer["held_by_matrix"]:
        out.append("No fibres hold this load once the plies' matrix has cracked, so what the part carries is its first ply failure.")
    else:
        out.append(f"What a state carries is the load its first fibres break at. Beside a hole the fibres are read {d0:g} mm from its edge, "
                   "a distance measured on one carbon and epoxy laminate (NASA, NTRS 20070035071): an assumption you can change.")
    if answer["at_damage"]["sense"] == "compression":
        out.append("The load is compression: the same distance is used, and it has not been checked against a compression test here.")
    stretched = [row for row in answer["states"] if row["moves_out_of_plane_mm"] > LINEAR_SHARE * damage["wall_thickness_mm"]]
    if stretched:
        most = max(stretched, key=lambda row: row["moves_out_of_plane_mm"])
        out.append(f"At its load the wall leaves its plane by {_shown(most['moves_out_of_plane_mm'])} mm, more than half its thickness: past that a "
                   "wall stiffens as it stretches, which is not in these loads.")
    moving = max((row["settle"] for row in answer["states"] if "settle" in row and not row["settle"]["settled"]), key=lambda s: s["moves"], default=None)
    if moving is not None:
        out.append(f"A load where a step of the patch or the damage ends has not settled: it still moves by {_shown(100 * moving['moves'])} % when the elements there are "
                   "made half as long, so it may read too high.")
    if any(row["is"] == "repaired" and (row["starts"].get("beside_step") or row["carries"].get("beside_step")) for row in answer["states"]):
        out.append("Beside the end of a step a ply's stress turns within the plies' own thickness, which the walls worked as plates cannot follow. A "
                   "load read there is an estimate: against solid models of nine joints the first crack came at a load down to about half of it, "
                   "and at less than half where a step is four plies thick, and the fibres' break at up to about a sixth lower. Either may be lower still.")
    if not damage["through"] and any(row["is"] == "damaged" and row["starts"]["factor"] is not None for row in answer["states"]):
        carried = " So is the load the part carries, which is that crack's." if answer["held_by_matrix"] else ""
        out.append("Where damage ends part of the way through the wall, the plies cut there pass their load to those under them within the plies' own "
                   "thickness, which a wall worked as a plate cannot follow. The load the first ply cracks at with the damage and no patch is an "
                   "estimate: against solid models of ten flat walls in tension the crack came at a load down to about two thirds of it, and it may "
                   f"be lower still.{carried}")
    if patched:
        out.append("The patch is solved round, in the part, under the part's own loads. The adhesive is elastic up to its shear strength.")
    return out


def patch_answer(patch: Patch, damage: Damage) -> dict:
    """The patch as the answer states it and a page draws it: its sizes, each step from the widest in with its radii, its plies and
    their depth from the side cut from, the adhesive, the cover plies and why each suggested value was chosen."""
    wall = from_cut(patch, damage)
    steps, done, depth = [], 0, 0.0
    for k, count in enumerate(patch.groups, 1):
        plies = wall[done: done + count]
        thick = sum(p.thickness_m for p in plies) / MM
        steps.append({"step": k, "outer_radius_mm": _round(patch.cut_radius_mm(k, damage)), "from_mm": _round(depth), "to_mm": _round(depth + thick),
                      "plies": [{"ply": (done + j + 1) if patch.cut_from == "side_a" else len(wall) - done - j, "angle_degrees": p.angle_deg,
                                 "material": p.material, "thickness_mm": _round(p.thickness_m / MM)} for j, p in enumerate(plies)]})
        done, depth = done + count, depth + thick
    per = sorted(set(patch.groups))
    return {"cut_from": patch.cut_from, "steps": patch.steps, "plies_per_step": per[0] if len(per) == 1 else list(patch.groups),
            "step_length_mm": _round(patch.step_length_mm), "across_mm": _round(2 * patch.cut_radius_mm(1, damage)),
            "with_cover_mm": _round(2 * patch.reach_mm(damage)), "plies": sum(patch.groups), "depth_mm": _round(depth), "adhesive": patch.adhesive,
            "cover": None if not patch.cover_angles else {"angles_degrees": list(patch.cover_angles), "overlap_mm": patch.cover_overlap_mm,
                                                                "ply_thickness_mm": _round(cover_plies(patch, damage)[0].thickness_m / MM),
                                                                "material": cover_plies(patch, damage)[0].material},
            "each_step": steps, "suggested": patch.why, "taper": _round(patch.step_length_mm * max(patch.steps - 1, 1) / depth)}


# ------------------------------------------------------------------------------------------------------- what a page draws of each state

def field_load(answer: dict) -> float:
    """The factor on the setup's loads every state's field is drawn at: what the damaged part carries, so the three pictures are of one
    load and can be compared. Loads stated as 1, or as a guess, would leave the colours near nothing or far past the strength."""
    factor = next(row for row in answer["states"] if row["is"] == "damaged")["carries"]["factor"]
    return factor if factor is not None and math.isfinite(factor) and factor > 0 else 1.0


def state_field(state: State, part_map: dict, criterion: str, factor: float = 1.0) -> dict:
    """A state's values element by element on the mesh it was solved on, as a part's own result field holds them (`part_field`,
    `anisotropy.part-field.v1`), at `factor` times the setup's loads: each element's strength used, its ply and angle, and the
    displacement; its `shows` names the state and the factor. The values go with the load: the solve is linear, its walls' pull being
    that of the load the state carries. The patch's elements lie on the patch's own surface and carry the wall `patch`; `adhesive_used`
    gives, on them, the most the adhesive under each uses of its shear strength (percent), and where that is largest."""
    from .part_field import SCHEMA as FIELD_SCHEMA
    from .part_field import array

    model = state.site.model
    corners = int(model.mesh.elements[:, :4].max()) + 1
    walls = [str(wall["id"]) for wall in part_map["walls"]] + ([PATCH] if state.site.patch.any() else [])
    index = {wall: k for k, wall in enumerate(walls)}
    lowest = state.lowest
    with np.errstate(divide="ignore"):
        percent = np.where(np.isfinite(lowest.ratio), 100.0 * factor / lowest.ratio, 0.0)
    at = int(np.argmax(percent))
    moved = factor * np.asarray(state.solution.displacement[:corners, :3], dtype=float) / MM
    size = np.linalg.norm(moved, axis=1)
    edges = np.linalg.norm(np.diff(model.mesh.nodes[model.mesh.elements[:, [0, 1, 2, 3, 0]]], axis=1), axis=2)
    out = {
        "schema": FIELD_SCHEMA, "analysis": "static", "shows": {"state": state.name, "factor": _round(factor)},
        "mesh": {"nodes_mm": array(model.mesh.nodes[:corners] / MM, "float32"), "elements": array(model.mesh.elements[:, :4], "uint32"),
                 "wall_of": array([index[str(wall)] for wall in model.wall_of], "uint16"), "walls": walls, "element": "S4",
                 "element_size_mm": _round(float(np.median(edges[state.site.ring_of < 0])) / MM)},
        "strength_used": {"percent": array(percent, "float32"), "ply": array(lowest.ply, "uint16"),
                          "toward_side_a": array(lowest.toward_side_a, "uint8"), "angle_degrees": array(lowest.angle, "float32"),
                          "criterion": criterion, "lowest_ratio": float(lowest.ratio[at] / factor), "largest_percent": float(percent[at]), "element": at,
                          "wall": str(model.wall_of[at])},
        "displacement": {"mm": array(moved, "float32"), "largest_mm": float(size.max()), "node": int(np.argmax(size))},
        "mode": None, "left_out": []}
    if state.glue_used is not None:
        glue = factor * np.asarray(state.glue_used, dtype=float)
        most = int(np.nanargmax(glue))
        out["adhesive_used"] = {"percent": array(glue, "float32"), "largest_percent": float(glue[most]), "element": most}
    return out


# --------------------------------------------------------------------------------------------------------------------------- the job

STAGES = ("check", "mesh", "undamaged", "damaged", "patch", "repaired")
REPORT = "damaged-part.json"
OUTPUT_KEY = "part_damage"  # the key the job lists its answer under; each state's field is under `field_undamaged` and so on
FIELD_KEY = "field_{state}"
MODEL_KEY = "{program}_{state}"  # a state's model file: `abaqus_damaged`, `ansys_repaired` and so on (`damaged_files`)
PATCH_KEY = "patch_step"  # the patch as a STEP file


def files_of(answer: dict, states: dict[str, State], part_map: dict, folder: Path) -> dict[str, str]:
    """Each state's model files and the patch's STEP file (`damaged_files`), by output key. One that cannot be written is left out with
    its cause on the console: the answer stands without it, and where the part is one these files cannot state, says so (`no_files`)."""
    folder.mkdir(parents=True, exist_ok=True)  # the job's first writer: nothing has made its folder yet
    out: dict[str, str] = {}
    for name, state in states.items():
        try:
            out |= {MODEL_KEY.format(program=program, state=name): str(path.resolve()) for program, path in write_model_files(state, folder).items()}
        except DamagedFilesError as refused:
            answer["no_files"] = str(refused)
        except Exception as error:
            print(f"no model files of the {name} part: {error}", flush=True)
    if "repaired" in states:
        wall = next(w for w in part_map["walls"] if w["id"] == answer["damage"]["wall"])
        try:
            plies = patch_plies(answer["patch"], answer["damage"]["wall_thickness_mm"])
            out[PATCH_KEY] = str(write_patch_step(plies, answer["damage"]["at_mm"], wall["normal"], folder / PATCH_FILE).resolve())
        except Exception as error:
            print(f"no STEP file of the patch: {error}", flush=True)
    return out


def read_request(path: Path) -> dict:
    """The request with its STEP file's path in place of its name: {step, part_map, setup, damage, patch?, repaired?, point_distance_mm?,
    element_size_mm?}, refused in a plain sentence as a repair's own is (`part_repair.read_request`)."""
    try:
        request = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        raise DamagedPartRefused("The request is not a JSON file") from None
    if not isinstance(request, dict) or not {"step", "part_map", "setup", "damage"} <= set(request) or not isinstance(request["step"], str):
        raise DamagedPartRefused("The request names the STEP file (step), its part map (part_map), the setup (setup) and the damage (damage)")
    if Path(request["step"]).name != request["step"] or request["step"] in ("", ".", ".."):
        raise DamagedPartRefused("The request names its STEP file by the file's name alone, in the request's own folder")
    step = path.parent / request["step"]
    if not step.is_file():
        raise DamagedPartRefused("The request's STEP file is not there")
    if not isinstance(request.get("repaired", True), bool):
        raise DamagedPartRefused("repaired is true or false: whether the part is worked with a patch too")
    return {**request, "step": step}


def main(argv: list[str] | None = None) -> int:
    """`python -m anisotropy_fea.damaged_part request.json --out DIR --result outcome.json --progress progress.json`: a damaged part as a
    job, as a repair on a wall runs (`part_repair.main`): the request as `read_request` reads it. DIR/damaged-part.json is the answer and
    DIR/<state>-field.json each state's field, beside them each state's model files and the patch's STEP file (`files_of`); the progress is written after every stage and the outcome at the end: `done` with the
    files, `refused` with the reader's or the solve's own sentence, or `stopped` when this machine could not run it."""
    import argparse
    import traceback

    from .part_job import _write
    from .wing_shape import ShapeError

    parser = argparse.ArgumentParser(prog="python -m anisotropy_fea.damaged_part",
                                     description="The load a damaged part carries, a step patch, and its load with the patch, as a job (ADR-0237).")
    parser.add_argument("request", type=Path, help="request.json: {step, part_map, setup, damage, patch?, ...}, the STEP file beside it")
    parser.add_argument("--out", type=Path, required=True, help="folder for damaged-part.json and the states' fields")
    parser.add_argument("--result", type=Path, required=True, help="the outcome, written at the end")
    parser.add_argument("--progress", type=Path, required=True, help="the stage, rewritten after every step")
    args = parser.parse_args(argv)
    began = time.monotonic()
    done: list[str] = []
    timings: dict[str, float] = {}
    clock: dict = {"stage": None, "at": began}
    stages = list(STAGES)

    def progress(stage: str | None, step: str | None = None) -> None:
        now = time.monotonic()
        if stage != clock["stage"]:
            if clock["stage"] is not None:
                done.append(clock["stage"])
                timings[f"{clock['stage']}_s"] = round(now - clock["at"], 1)
            clock.update(stage=stage, at=now)
        _write(args.progress, {"stage": stage, "step": step, "done": list(done), "stages": stages, "outputs": {}, "coupon": None,
                               "attempt": None, "timings": dict(timings)})

    def end(status: str, message: str, outputs: dict | None = None, summary: dict | None = None) -> int:
        progress(None)
        _write(args.result, {"status": status, "message": message, "result": message if status == "done" else None, "coupon": None,
                             "attempt": None, "outputs": outputs or {}, "documents": None, "seconds": round(time.monotonic() - began, 1),
                             "summary": summary})
        print(f"{status}: {message}", flush=True)
        return 0 if status == "done" else 2

    progress(None)
    try:
        asked = read_request(args.request)
        if not asked.get("repaired", True):
            stages[:] = STAGES[:4]
        answer, states = work_damage(asked["step"], asked["part_map"], asked["setup"], asked["damage"], asked.get("patch"),
                                     asked.get("repaired", True), asked.get("point_distance_mm"), asked.get("element_size_mm"), progress)
    except PartSolveRefused as error:
        return end("refused", str(error))
    except ShapeError as error:
        print(f"Gmsh could not be run: {error}", flush=True)
        return end("stopped", "The part could not be meshed here: Gmsh is not installed where this job ran")
    except Exception as error:  # a fault of ours or the machine's: the cause goes to the console, the outcome names no folder
        traceback.print_exc()
        return end("stopped", f"The damaged part could not be worked: it stopped on a fault of its own ({type(error).__name__})")
    files = files_of(answer, states, asked["part_map"], args.out)
    report = args.out / REPORT
    _write(report, answer)
    outputs = {OUTPUT_KEY: str(report.resolve()), **files}
    shown_at = field_load(answer)
    for name, state in states.items():
        path = args.out / f"{name}-field.json"
        path.write_text(json.dumps(state_field(state, asked["part_map"], answer["criterion"], shown_at), separators=(",", ":"), allow_nan=False),
                        encoding="utf-8")
        outputs[FIELD_KEY.format(state=name)] = str(path.resolve())
    summary = {"state": answer["state"], "patched": "repaired" in states, "elements": max(row["elements"] for row in answer["states"]),
               "seconds": answer["seconds"]}
    return end("done", "The damaged part is worked", outputs, summary)


if __name__ == "__main__":
    raise SystemExit(main())
