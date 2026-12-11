"""A wing stated on the wing's page, stated on the one model (ADR-0206 amendment 20): its shape is already a part (the STEP file
`wing_shape.build_wing_shape` writes, read by `part_map`), and this states the setup on that part's map, as far as the one model
can state a wing today, and names the rest.

The wing's page holds one description (`anisotropy_engine.wing.description.Wing` and its flight envelope): a straight wing's
planform and airfoil, the layups of its skins, spar webs and ribs, and the flight cases its loads come from. Its finite element model
(`wing_model`, ADR-0117) puts each layup on its part's shells and solves four load patterns whose sums are the flight cases. The one
model states a part: walls, a layup for each (`regions`), supports and loads on edges and walls.

`part_of_wing` reads a wing and answers what the one model states of it. It changes nothing and solves nothing, and nothing the
product's AI is shown reads it.

What is carried, and how:

- the shape: the file the wing's own shape writes; its walls are named as the wing's parts are (Upper skin, Lower skin, Front spar,
  Rear spar, Rib 1, ...), and a wall is given its layup by that name;
- the material: the wing's ply material as a material of the setup's own (`materials`, M1), by the constants, the five strengths,
  the density and the cured ply thickness the wing itself uses, whatever dataset or basis its strengths came from;
- a sandwich core (ADR-0206 amendment 24): a core of the setup's own (`materials`, M2, by the wing's core's modulus through the
  thickness, shear modulus, shear strength and density, ADR-0169 amendment 14), one layer between the half stack and its mirror;
- the layups: a wing's layup is its half stack and its mirror, so it reads the same from both faces; the skins' and the webs' 0
  degree direction is the span (+y) and the ribs' the chord (+x), as `wing_model.reference_axis`; a positive angle turns about the
  normal out of side A in the setup and, in the wing's model, about the outward normal on a skin, the aft one on a web and the one
  toward the root on a rib. Side A of a skin is its outer side and of a web its aft side, so their angles are the wing's; side A of
  a rib faces the tip, so a rib's angles change sign (`RIB_TURNS`). fea/tests/test_wing_as_part.py holds every ply's fibre in the
  part's mesh against the wing's own model's, wall by wall;
- the root: every edge of a skin, a web and the root rib that lies at the root clamped, as the wing's model clamps every node there.

- the flight loads, when the wing's flight envelope is given (ADR-0206 amendment 22): the wing's model puts its airload on as
  load patterns, each a vertical load per plan area, half on each skin, a shape along the span times a line along the chord
  (`wing_model.load_patterns`). Each is one pressure on the two skins that acts along +z per projected area and varies along the
  span and the chord (ADR-0169 amendment 12): the lift of 1 N on one side (Schrenk's shape by `SPAN_POINTS` points, closer toward
  the tip where it falls fastest, times the chord line whose resultant lies at the aerodynamic centre), the pitching moment of
  1 N m per metre of span (a chord line with no resultant), and the aileron's lift and moment of 1 N and 1 N m per metre over its
  span (a step at each end of it). A flight case is the patterns times its factors (`wing_model.case_factors`), so
  `setup_on(part_map, case)` states one case: each pattern's pressure times the case's factor. fea/tests/test_wing_as_part.py
  holds each pattern's force and its moments about the root and the aerodynamic centre on the part's mesh against the wing's own
  model's.

- the flight cases together (ADR-0206 amendment 23): `setup_on(part_map, ALL_CASES)` states every pattern once
  (L1, L2, ..., each at the largest size any case takes it at, so the factors lie from -1 to 1), a pattern of the setup for each (LP1 "lift", ...), and a load case for every flight case (LC1, ...) that sums the
  patterns by the case's factors (ADR-0169 amendment 13), a pattern a case has none of left out of its sum.

What the one model cannot state of a wing yet is said in a sentence each. `reasons` are what stops the layups being stated at all
(no setup is answered): a sandwich core with no stiffness given, a part of another ply material, a stretch thinner than half
the thickest root stack, a rib with no layup. Spar caps and zones along the span are regions of their own, each drawn where the
wing's reference surface lies in its stack (ADR-0206 amendment 25). `not_stated` is what a setup is
answered without: the wing's own checks (its section by hand, buckling of each bay, divergence, reversal and flutter) and the
root zone its results are read outside of; and, with no flight envelope given, the flight loads.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from anisotropy_engine.wing.description import FlightEnvelope, Layup, Wing
from anisotropy_engine.wing.loads import LoadCase, flight_cases

from .wing_model import PATTERNS, case_factors, load_extent, schrenk_lift
from .wing_shape import _span_label, layup_thickness, mid_surface_section, reference_depth

SETUP_SCHEMA = "anisotropy.part-setup.v1"
MM, MPA = 1e-3, 1e6  # m and Pa
ROOT_TOLERANCE_MM = 1e-3  # an edge lies at the root when its middle is this near y = 0
RIB_TURNS = -1.0  # side A of a rib faces the tip, and the wing's model turns a rib's plies about the normal toward the root
RIB = re.compile(r"Rib \d+")
KINDS = {"Upper skin": "skin", "Lower skin": "skin", "Front spar": "spar", "Rear spar": "spar"}
ZERO = {"skin": [0.0, 1.0, 0.0], "cap": [0.0, 1.0, 0.0], "spar": [0.0, 1.0, 0.0], "rib": [1.0, 0.0, 0.0]}
REGION = {"skin": "Skins", "cap": "Spar caps", "spar": "Spar webs", "rib": "Ribs"}  # a region's name by its kind, in the regions' order
AIRLOAD_ON = ("skin", "cap")  # the faces the airload goes on, as `wing_model.SKIN_KINDS`
SPAN_POINTS = 51  # points of the lift's line along the span, the most a pressure's line takes
STEP_MM = 1e-3  # the two points of a step in a line lie this far apart
UP = [0.0, 0.0, 1.0]
NO_LOADS = "The flight loads: they come from the wing's flight envelope, and none was given with the wing"
ALL_CASES = "all"  # `setup_on`'s case for every flight case as a load case of one setup
NOT_STATED = (
    "The wing's own checks: its section worked by hand, the buckling of each bay, divergence, aileron reversal and flutter",
    "The root zone: the wing's results are read outside one web height of the clamped root, and a part's results are read everywhere",
)


@dataclass(frozen=True)
class WingAsPart:
    """A wing as the one model states it. `reasons`: what stops its layups being stated, one sentence each (then no setup is
    answered); `not_stated`: what a setup is answered without; `material` and `layups`: the setup's own material and each kind's
    plies from side A. `setup_on` states the setup on the map of the wing's own shape."""

    reasons: tuple[str, ...] = ()
    not_stated: tuple[str, ...] = (NO_LOADS, *NOT_STATED)
    material: dict[str, Any] | None = None
    cores: tuple[dict[str, Any], ...] = ()  # each sandwich core the wing names, a material of the setup's own
    layups: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    # every face of the wing's shape but its ribs, by the name the shape gives it: its kind, its plies from side A over its stretch of
    # the span, the stretch's words where its part has several, and where its drawn surface lies when that is not its middle
    faces: dict[str, dict[str, Any]] = field(default_factory=dict)
    patterns: dict[str, dict[str, Any]] = field(default_factory=dict)  # each load pattern at its unit size, as a pressure with no `on`
    cases: dict[str, dict[str, float]] = field(default_factory=dict)  # each flight case's name: how much of each pattern it is

    def setup_on(self, part_map: dict, case: str | None = None) -> dict[str, Any]:
        """The setup on the map of the wing's shape: the material, a region for the skins, the webs and the ribs, the root clamped
        and, with a flight case named (`cases`; `ALL_CASES` for every case as a load case of the one setup), that case's loads at limit load: each pattern's pressure on the two skins times the
        case's factor (downward, along -z, where the factor is below zero), a pattern the case has none of left out. With no case it states no load, so the setup's check answers it
        incomplete for that alone."""
        if self.reasons or self.material is None:
            raise ValueError("This wing is not stated on the one model: read its reasons")
        if case == ALL_CASES and self.cases:
            case = None
            every = True
        else:
            every = False
        if case is not None and case not in self.cases:
            raise ValueError(f"The wing has no flight case named {case}: its cases are {', '.join(self.cases) or 'none, for no flight envelope was given'}")
        grouped: dict[tuple, dict[str, Any]] = {}  # a region for every layup of a kind, with where it is drawn, in the map's order
        root: list[dict[str, str]] = []
        for wall in part_map["walls"]:
            name = wall.get("name") or ""
            face = self.faces.get(name) or ({"kind": "rib", "plies": self.layups["rib"]} if RIB.fullmatch(name) and "rib" in self.layups else None)
            if face is None:
                raise ValueError(f"The map is not the wing's shape: wall {wall['id']} is named {name or 'nothing'}")
            key = (face["kind"], face.get("stretch"), json.dumps([face["plies"], face.get("drawn_at")], sort_keys=True))
            grouped.setdefault(key, {"face": face, "walls": []})["walls"].append(wall["id"])
            root.extend({"wall": wall["id"], "edge": edge["id"]} for edge in wall["edges"] if abs(edge["centre_mm"][1]) < ROOT_TOLERANCE_MM)
        walls = {kind: [wall for group in grouped.values() if group["face"]["kind"] == kind for wall in group["walls"]] for kind in REGION}
        if not root or not walls["skin"] or not walls["spar"]:
            raise ValueError("The map is not the wing's shape: it has no skin, no spar web or no edge at the root")
        regions = []
        for kind in REGION:
            for group in (group for group in grouped.values() if group["face"]["kind"] == kind):
                face = group["face"]
                region = {"id": f"R{len(regions) + 1}", "name": REGION[kind] + (f", {face['stretch']}" if face.get("stretch") else ""),
                          "walls": group["walls"], "zero_degrees": ZERO[kind], "plies": face["plies"]}
                if face.get("drawn_at") is not None:
                    region["drawn_at"] = face["drawn_at"]
                regions.append(region)
        airload_on = walls["skin"] + walls["cap"]
        loads = []
        if case is not None:
            for name, pattern in self.patterns.items():
                factor = self.cases[case][name]
                if factor:
                    # a pressure is above zero, so a pattern a case takes downward acts along -z
                    acts = {**pattern["acts"], "along": [0.0, 0.0, 1.0 if factor > 0 else -1.0]}
                    loads.append({"id": f"L{len(loads) + 1}", "is": "pressure", "on": airload_on, **pattern, "acts": acts,
                                  "pressure_kPa": _plain(pattern["pressure_kPa"] * abs(factor))})
        setup = {"schema": SETUP_SCHEMA, "materials": [self.material, *self.cores], "regions": regions,
                 "supports": [{"id": "S1", "holds": "clamped", "on": root}], "loads": loads}
        if every:  # every pattern once, and each flight case a sum of them by its factors (ADR-0169 amendment 13)
            # a pattern is stated at the largest size any case takes it at, so a case's factor is its share of that, from -1 to 1
            most = {name: max(abs(factors[name]) for factors in self.cases.values()) for name in self.patterns}
            names = [name for name in self.patterns if most[name]]
            setup["loads"] = [{"id": f"L{n}", "is": "pressure", "on": airload_on, **self.patterns[name],
                               "pressure_kPa": _plain(self.patterns[name]["pressure_kPa"] * most[name])} for n, name in enumerate(names, start=1)]
            setup["patterns"] = [{"id": f"LP{n}", "name": name, "loads": [f"L{n}"]} for n, name in enumerate(names, start=1)]
            setup["cases"] = [{"id": f"LC{k}", "name": title,
                               "sum": [{"pattern": f"LP{n}", "factor": _plain(factors[name] / most[name])} for n, name in enumerate(names, start=1) if factors[name]]}
                              for k, (title, factors) in enumerate(self.cases.items(), start=1)]
        return setup


def _plain(value: float) -> float:
    """A number converted between units without the last-digit noise the conversion leaves."""
    return float(f"{value:.12g}") + 0.0


def _plies(layup: Layup, turns: float = 1.0, core: str | None = None) -> list[dict[str, Any]]:
    """A wing's layup from side A: its half stack, outside ply first, its core where it has one, and the half's mirror; each angle
    turned as side A's normal turns it."""
    half = [float(angle) * turns + 0.0 for angle in layup.half_stack_deg]
    thickness = _plain(layup.material.ply_thickness_m / MM)
    faces = [{"material": "M1", "angle_degrees": angle, "thickness_mm": thickness} for angle in half]
    middle = [{"core": core, "thickness_mm": _plain(layup.core_thickness_m / MM)}] if core else []
    return faces + middle + faces[::-1]


def _line(along: list[float], points: list[tuple[float, float]]) -> dict[str, Any]:
    return {"along": along, "points": [[_plain(place), _plain(factor)] for place, factor in points]}


def flight_patterns(wing: Wing, envelope: FlightEnvelope) -> dict[str, dict[str, Any]]:
    """The wing's load patterns (`wing_model.PATTERNS`) as pressures on the skins, each at the pattern's unit size and with no `on`:
    along +z per projected area, half on each skin, the airload spread round the whole airfoil as the wing's model spreads it. The
    lift is 1 / (L w) Pa times Schrenk's shape along the span (its mean 1) times the chord line 1 + 12 (x_ac - x_mid)(x - x_mid) / w^2;
    a moment of 1 N m per metre is 6 / w^2 Pa times the chord line from 1 at the nose to -1 at the tail; the aileron's are the same
    two chord lines per metre of span, stepped to nothing outside its span."""
    L, c = wing.geometry.half_span_m, wing.geometry.chord_m
    x_from, x_to = load_extent(wing, mid_surface_section(wing))
    width, middle = x_to - x_from, (x_from + x_to) / 2
    arm = wing.aerodynamics.aerodynamic_center * c - middle
    chord_lift = _line([1.0, 0.0, 0.0], [(x / MM, 1 + 12 * arm * (x - middle) / width**2) for x in (x_from, x_to)])
    chord_moment = _line([1.0, 0.0, 0.0], [(x_from / MM, 1.0), (x_to / MM, -1.0)])
    stations = L * np.sin(np.linspace(0.0, math.pi / 2, SPAN_POINTS))
    schrenk = _line([0.0, 1.0, 0.0], [(y / MM, f * L) for y, f in zip(stations, schrenk_lift(stations, L))])
    acts = {"along": UP, "per": "projected area"}
    out = {"lift": {"pressure_kPa": 0.5 / (L * width) / 1e3, "acts": acts, "varies": [schrenk, chord_lift]},
           "moment": {"pressure_kPa": 0.5 * 6 / width**2 / 1e3, "acts": acts, "varies": [chord_moment]}}
    aileron = envelope.aileron
    if aileron is not None:
        start, end = aileron.span_start_m / MM, aileron.span_end_m / MM
        step = ([(start - STEP_MM, 0.0)] if start > 0 else []) + [(start, 1.0), (end, 1.0)] + ([(end + STEP_MM, 0.0)] if end < L / MM else [])
        on = _line([0.0, 1.0, 0.0], step)
        out["aileron lift"] = {"pressure_kPa": 0.5 / width / 1e3, "acts": acts, "varies": [on, chord_lift]}
        out["aileron moment"] = {"pressure_kPa": 0.5 * 6 / width**2 / 1e3, "acts": acts, "varies": [on, chord_moment]}
    return {name: out[name] for name in PATTERNS if name in out}


def case_name(case: LoadCase) -> str:
    """A flight case's name among the wing's: its number, its label and its altitude."""
    return f"{case.number} {case.label} at {case.altitude_m:g} m"


def part_of_wing(wing: Wing, envelope: FlightEnvelope | None = None) -> WingAsPart:
    """What the one model states of a wing (see the module): its material and layups, with its flight envelope its load patterns and
    flight cases too, or the reasons its layups cannot be stated yet."""
    reasons: list[str] = []
    for name, layup in (("skins", wing.skin), ("spar webs", wing.spar), ("ribs", wing.rib)):
        if layup is None:
            continue
        if layup.core_thickness_m > 0 and layup.core is None:
            reasons.append(f"Its {name} are a sandwich whose core has a density and no stiffness, and a core in a region's layup is stated "
                           "by its modulus and its shear modulus: name a library core or give both")
        if layup.material != wing.skin.material:
            reasons.append(f"Its {name} are of another ply material than its skins, which this reading does not carry yet")
    if wing.spar_caps is not None and wing.spar_caps.layup.material != wing.skin.material:
        reasons.append("Its spar caps are of another ply material than its skins, which this reading does not carry yet")
    depth = reference_depth(wing)
    outer = [("skins", wing.skin)] + ([("spar caps", wing.spar_caps.layup)] if wing.spar_caps is not None else [])
    for name, layup in outer:
        for start, end, stack in layup.stretches():
            if layup_thickness(stack) < depth * (1 - 1e-9):
                reasons.append(f"Its {name} from {_span_label(start, end)} are thinner than half the thickest stack at the root, so the surface "
                               "the wing is drawn on lies inside the wing past their inner face, and a region is drawn within its own stack")
    if wing.geometry.rib_stations_m and wing.rib is None:
        reasons.append("Its ribs have no layup, and every wall of a part takes one")
    if reasons:
        return WingAsPart(tuple(reasons))
    material, lamina = wing.skin.material, wing.skin.material.lamina
    strengths = lamina.strengths
    own = {"id": "M1", "name": material.name, "E1_MPa": _plain(lamina.E1 / MPA), "E2_MPa": _plain(lamina.E2 / MPA),
           "G12_MPa": _plain(lamina.G12 / MPA), "nu12": lamina.nu12,
           "strengths_MPa": {key: _plain(getattr(strengths, key) / MPA) for key in ("F1t", "F1c", "F2t", "F2c", "F6")},
           "density_kg_m3": material.density_kg_m3,
           "source": "The wing's own ply material" + (f", strengths: {material.strength_dataset}" if material.strength_dataset else "")}
    # a sandwich's core is a material of the setup's own (ADR-0169 amendment 14), one for each core the wing names
    cores: list[dict[str, Any]] = []
    layups: dict[str, list[dict[str, Any]]] = {}
    cores_of: dict[str, str | None] = {}
    for kind, layup, turns in (("skin", wing.skin, 1.0), ("spar", wing.spar, 1.0), ("rib", wing.rib, RIB_TURNS)):
        if layup is None:
            continue
        ident = None
        if layup.core_thickness_m > 0:
            stated = {"is": "core", "name": layup.core.name, "modulus_mpa": _plain(layup.core.modulus_Pa / MPA),
                      "shear_modulus_mpa": _plain(layup.core.shear_modulus_Pa / MPA), "density_kg_m3": layup.core_density_kg_m3}
            if layup.core.shear_strength_Pa is not None:
                stated["shear_strength_mpa"] = _plain(layup.core.shear_strength_Pa / MPA)
            ident = next((core["id"] for core in cores if {**core, "id": None} == {**stated, "id": None}), None)
            if ident is None:
                ident = f"M{len(cores) + 2}"
                cores.append({"id": ident, **stated})
        cores_of[kind] = ident
        layups[kind] = _plies(layup.stretches()[0][2], turns, ident)
    faces = _faces(wing, cores_of, depth)
    if envelope is None:
        return WingAsPart((), (NO_LOADS, *NOT_STATED), own, tuple(cores), layups, faces)
    cases = {case_name(case): case_factors(case, wing, envelope) for case in flight_cases(envelope, wing.geometry.chord_m)[0]}
    return WingAsPart((), NOT_STATED, own, tuple(cores), layups, faces, flight_patterns(wing, envelope), cases)


def _faces(wing: Wing, cores_of: dict[str, str | None], depth: float) -> dict[str, dict[str, Any]]:
    """Every face of the wing's shape but its ribs, named as `wing_shape` names it (a skin with caps is cut at the caps' edges; a
    skin, a cap or a web is cut where its own stack changes along the span): its kind, its plies over its stretch, and for a skin or
    a cap where its drawn surface lies. The shape is drawn `depth` inside the airfoil and every skin and cap keeps its outer face,
    side A, on the airfoil, so its drawn surface lies `depth` from side A's face: stated where that is not its own middle."""
    caps = wing.spar_caps
    chord: list[tuple[str, str, Layup]] = []
    for side in ("Upper", "Lower"):
        if caps is None:
            chord.append((f"{side} skin", "skin", wing.skin))
        else:
            chord += [(f"{side} skin, nose", "skin", wing.skin), (f"{side} front spar cap", "cap", caps.layup),
                      (f"{side} skin, between the caps", "skin", wing.skin), (f"{side} rear spar cap", "cap", caps.layup),
                      (f"{side} skin, aft", "skin", wing.skin)]
    chord += [("Trailing edge strip", "skin", wing.skin), ("Front spar", "spar", wing.spar), ("Rear spar", "spar", wing.spar)]
    out: dict[str, dict[str, Any]] = {}
    for label, kind, layup in chord:
        stretches = layup.stretches()
        for start, end, stack in stretches:
            face: dict[str, Any] = {"kind": kind, "plies": _plies(stack, 1.0, cores_of.get("skin" if kind == "skin" else kind))}
            if len(stretches) > 1:
                face["stretch"] = _span_label(start, end)
            if kind in AIRLOAD_ON and abs(layup_thickness(stack) / 2 - depth) > 1e-12:
                face["drawn_at"] = {"from_side_a_mm": _plain(min(depth, layup_thickness(stack)) / MM)}
            out[label if len(stretches) == 1 else f"{label}, {_span_label(start, end)}"] = face
    return out
