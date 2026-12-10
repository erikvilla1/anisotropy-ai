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
- the layups: a wing's layup is its half stack and its mirror, so it reads the same from both faces; the skins' and the webs' 0
  degree direction is the span (+y) and the ribs' the chord (+x), as `wing_model.reference_axis`; a positive angle turns about the
  normal out of side A in the setup and, in the wing's model, about the outward normal on a skin, the aft one on a web and the one
  toward the root on a rib. Side A of a skin is its outer side and of a web its aft side, so their angles are the wing's; side A of
  a rib faces the tip, so a rib's angles change sign (`RIB_TURNS`). fea/tests/test_wing_as_part.py holds every ply's fibre in the
  part's mesh against the wing's own model's, wall by wall;
- the root: every edge of a skin, a web and the root rib that lies at the root clamped, as the wing's model clamps every node there.

What the one model cannot state of a wing yet is said in a sentence each. `reasons` are what stops the layups being stated at all
(no setup is answered): a sandwich core, spar caps, zones along the span, a rib with no layup. `not_stated` is what a setup is
answered without: the flight loads (a lift that follows Schrenk's shape along the span and a line along the chord, where a part's
pressure is uniform or a sine), the flight cases as sums of load patterns (a setup has one set of loads), the wing's own checks
(its section by hand, buckling of each bay, divergence, reversal and flutter) and the root zone its results are read outside of.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from anisotropy_engine.wing.description import Layup, Wing

SETUP_SCHEMA = "anisotropy.part-setup.v1"
MM, MPA = 1e-3, 1e6  # m and Pa
ROOT_TOLERANCE_MM = 1e-3  # an edge lies at the root when its middle is this near y = 0
RIB_TURNS = -1.0  # side A of a rib faces the tip, and the wing's model turns a rib's plies about the normal toward the root
RIB = re.compile(r"Rib \d+")
KINDS = {"Upper skin": "skin", "Lower skin": "skin", "Front spar": "spar", "Rear spar": "spar"}
ZERO = {"skin": [0.0, 1.0, 0.0], "spar": [0.0, 1.0, 0.0], "rib": [1.0, 0.0, 0.0]}
REGION = {"skin": ("R1", "Skins"), "spar": ("R2", "Spar webs"), "rib": ("R3", "Ribs")}
NOT_STATED = (
    "The flight loads: the lift follows Schrenk's shape along the span and a line along the chord about the aerodynamic centre, and a "
    "part's pressure is uniform or a sine over its walls",
    "The flight cases: each is a sum of four load patterns with the envelope's factors, and a part's setup has one set of loads",
    "The wing's own checks: its section worked by hand, the buckling of each bay, divergence, aileron reversal and flutter",
    "The root zone: the wing's results are read outside one web height of the clamped root, and a part's results are read everywhere",
)


@dataclass(frozen=True)
class WingAsPart:
    """A wing as the one model states it. `reasons`: what stops its layups being stated, one sentence each (then no setup is
    answered); `not_stated`: what a setup is answered without; `material` and `layups`: the setup's own material and each kind's
    plies from side A. `setup_on` states the setup on the map of the wing's own shape."""

    reasons: tuple[str, ...] = ()
    not_stated: tuple[str, ...] = NOT_STATED
    material: dict[str, Any] | None = None
    layups: dict[str, list[dict[str, Any]]] = field(default_factory=dict)

    def setup_on(self, part_map: dict) -> dict[str, Any]:
        """The setup on the map of the wing's shape: the material, a region for the skins, the webs and the ribs, and the root
        clamped. It states no load (`not_stated`), so the setup's check answers it incomplete for that alone."""
        if self.reasons or self.material is None:
            raise ValueError("This wing is not stated on the one model: read its reasons")
        walls: dict[str, list[str]] = {kind: [] for kind in REGION}
        root: list[dict[str, str]] = []
        for wall in part_map["walls"]:
            name = wall.get("name") or ""
            kind = KINDS.get(name) or ("rib" if RIB.fullmatch(name) else None)
            if kind is None:
                raise ValueError(f"The map is not the wing's shape: wall {wall['id']} is named {name or 'nothing'}")
            walls[kind].append(wall["id"])
            root.extend({"wall": wall["id"], "edge": edge["id"]} for edge in wall["edges"] if abs(edge["centre_mm"][1]) < ROOT_TOLERANCE_MM)
        if not root or not walls["skin"] or not walls["spar"]:
            raise ValueError("The map is not the wing's shape: it has no skin, no spar web or no edge at the root")
        regions = [{"id": REGION[kind][0], "name": REGION[kind][1], "walls": walls[kind], "zero_degrees": ZERO[kind], "plies": self.layups[kind]}
                   for kind in REGION if walls[kind]]
        return {"schema": SETUP_SCHEMA, "materials": [self.material], "regions": regions,
                "supports": [{"id": "S1", "holds": "clamped", "on": root}], "loads": []}


def _plain(value: float) -> float:
    """A number converted between units without the last-digit noise the conversion leaves."""
    return float(f"{value:.12g}") + 0.0


def _plies(layup: Layup, turns: float = 1.0) -> list[dict[str, Any]]:
    """A wing's layup from side A: its half stack, outside ply first, and its mirror; each angle turned as side A's normal turns it."""
    half = [float(angle) * turns + 0.0 for angle in layup.half_stack_deg]
    thickness = _plain(layup.material.ply_thickness_m / MM)
    return [{"material": "M1", "angle_degrees": angle, "thickness_mm": thickness} for angle in half + half[::-1]]


def part_of_wing(wing: Wing) -> WingAsPart:
    """What the one model states of a wing (see the module): its material and layups, or the reasons they cannot be stated yet."""
    reasons: list[str] = []
    for name, layup in (("skins", wing.skin), ("spar webs", wing.spar), ("ribs", wing.rib)):
        if layup is None:
            continue
        if layup.core_thickness_m > 0:
            reasons.append(f"Its {name} are a sandwich, plies on a core, and a core in a region's layup is not offered yet")
        if layup.zones:
            reasons.append(f"Its {name} change layup along the span, in zones whose shells are offset to one surface, which a part's setup "
                           "has no word for")
        if layup.material != wing.skin.material:
            reasons.append(f"Its {name} are of another ply material than its skins, which this reading does not carry yet")
    if wing.spar_caps is not None:
        reasons.append("It has spar caps, strips of a layup of their own whose shells are offset to the skins' surface, which a part's "
                       "setup has no word for")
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
    layups = {"skin": _plies(wing.skin), "spar": _plies(wing.spar)}
    if wing.rib is not None:
        layups["rib"] = _plies(wing.rib, RIB_TURNS)
    return WingAsPart((), NOT_STATED, own, layups)
