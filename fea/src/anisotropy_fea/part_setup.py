"""A part's setup checked against its part map: the layup each region gives its walls, where the part is held and loaded, and what the
engine makes of each layup (ADR-0168, slice 2 of the general part agent).

The part map (`part_map.read_part_map`, ADR-0167) says what a STEP file shows: walls, their edges, their side A. It holds no ply and no
material. The setup (`anisotropy.part-setup.v1`) is what the engineer, our consultant or the agent states on that map:

- `materials`, optional: ply materials of the setup's own, each stated by its elastic constants (ADR-0168 amendment 2): `id` (M1,
  M2, ...), `name`, `E1_MPa`, `E2_MPa`, `G12_MPa` and `nu12`, and optionally `G13_MPa` and `G23_MPa`, the transverse shear moduli
  (ADR-0168 amendment 3; each one not stated takes the solve's rule, G13 = G12 and G23 = E2 / 3), `strengths_MPa` (F1t, F1c, F2t, F2c
  and F6, all five or none), `density_kg_m3` and `source`, where the values come from;
- `regions`: each gives its walls one layup. Its plies are listed from side A to side B, each a material of the engine's library
  (with an optional dataset) or of the setup's own `materials` (by its id), an angle and a thickness; `zero_degrees` is a direction in the part's axes whose projection on a wall is
  the wall's 0 degree fibre direction, and a positive angle turns from it about the normal out of side A. A wall is in one region;
- `supports` on edges, `clamped` (every translation and rotation held), `pinned` (the translations held), `simply supported` (the
  displacement out of the wall's plane and along the edge held through the laminate's thickness, the edge free to turn about its own line
  and to slide across it in the wall's plane; ADR-0169 amendment 8), `simply supported, free in plane` (the displacement out of the
  wall's plane held through the laminate's thickness, the edge free to turn about its own line and to move in the wall's plane both
  along and across itself, as a plate's edge in buckling is, on a flat wall; ADR-0169 amendment 18), `held` in the `freedoms` it lists alone, of x, y, z (translations)
  and rx, ry, rz (turns about the part's axes), as an Abaqus boundary condition on chosen degrees of freedom or an Ansys displacement
  on chosen components (a roller, an edge free to slide one way), or `symmetry` across the plane whose `normal` is x, y or z (that
  translation and the turns about the other two axes held, as XSYMM, YSYMM, ZSYMM do; ADR-0193); any of them but a simply supported
  edge of either kind may give `moves_mm` [x, y, z], the held translations set to those values instead of zero, as a displacement boundary condition
  does (ADR-0193 amendment 2; a translation it does not hold must stay 0);
- `loads`: an `edge force`, a total force spread evenly per unit length over edges, a `point force` at a point of one wall, a
  `pressure` on walls, pushing from the side `pushes_on` names toward the other, uniform or, with `"distribution": "sine"`, its value at
  the middle of its walls falling as a double half-sine to nothing on their sides, on flat walls that lie in one plane; a pressure's
  size may vary along one or two directions instead (ADR-0169 amendment 12), `"varies": [{"along": [x, y, z], "points": [[s_mm,
  factor], ...]}]`, s a place's distance along the direction from the part's origin, its factor straight between the points and held
  past the ends, the pressure_kPa times each direction's factor there (a spanwise shape times a chord line), and with `"acts":
  {"along": [x, y, z], "per": "projected area"}` in place of `pushes_on` a pressure acts along that fixed direction, per the walls'
  area seen along it (a lift per plan area), not along their normal; a pressure's `on` may name a piece of a wall's area, {"piece":
  "C1"}, beside or in place of whole walls (ADR-0187 amendment 2), and pushes on that part of the wall alone (not as a sine); or an
  `acceleration` of walls' own mass, `acceleration_m_s2` [x, y, z], gravity [0, 0, -9.81] where z is up (ADR-0193 amendment 1: each
  wall's mass per area times it, so every ply's density must be known);
- `probes`, optional: points of walls, each with its id (P1, P2, ...), where the solve reads the displacement (ADR-0168 amendment 1)
  and every ply's stress through the thickness, and with `heights` the stresses at those heights (ADR-0198 amendment 4);
- `paths`, optional: straight lines on a wall, each with its id (A1, A2, ...), its `wall`, `from_mm` and `to_mm`, an optional `name`
  and `points` (from 2 to 201, 21 without it), where the solve reads the displacement, each point's lowest strength ratio and the
  force and moment per width at that many points evenly along it, as an Abaqus path or an Ansys path does (ADR-0198 amendment 1);
- `connections`, optional: walls bonded face to face (ADR-0204), each with its id (J1, J2, ...), `is` "bonded", an optional `name` and
  its two `walls`, the wall bonded to first, then the wall bonded on it (a doubler on a skin, a flange on a web): each drawn at its
  mid-surface, flat and parallel, their planes half their layups' thicknesses apart, as an Abaqus tie or an Ansys bonded contact
  joins two shells' faces. The wall bonded on moves with the one under it wherever it lies over it, so it is held through it: a
  wall bonded on is bonded on once, bonds nothing on itself and holds no support. With an `adhesive` {"thickness_mm",
  "shear_modulus_mpa", "poisson_ratio", "name"?, "shear_strength_mpa"?, "peel_strength_mpa"?} the walls are bonded through that
  layer (ADR-0204 amendment 1): their planes lie half their thicknesses and the layer's apart, and the solve answers the layer's
  largest shear and peel stress, and its margins where its strengths are stated, as an Abaqus cohesive layer or an Ansys bonded
  contact with its stiffness stated does;
- `patterns` and `cases`, optional, together (ADR-0169 amendment 13): each pattern a named group of the setup's loads, {"id": "LP1",
  "name"?, "loads": ["L1", ...]}, and each case {"id": "LC1", "name"?, "sum": [{"pattern": "LP1", "factor": 1.5}, ...]}, its
  patterns' loads times their factors, summed (a factor may be 0 or below it, and a case may sum some patterns only), as an Abaqus
  load combination or an Ansys load case combination; every load is in some pattern, and each case is solved as its own setup
  (`part_cases.load_case_setups`), a static analysis only for now;
- `analysis`, optional: "static" (the answer to the loads, without it); "frequencies", the part's natural frequencies and mode
  shapes with its supports held and no load on it, the lowest `modes` of them (1 to 20, 6 without it), from every wall's mass
  (ADR-0202); or "buckling", the answer to the loads and the lowest `modes` (1 to 20, 4 without it) factors that the loads times
  each would buckle the part at, with their shapes (ADR-0202 amendment 1); or "progressive", the answer to the loads and then
  the loads raised until the part can carry no more, its plies failing one after another by Hashin's modes and each failed ply
  discounted where it failed: the first ply failure, the ultimate load and the failures between (ADR-0205; shells only, every
  ply's strengths stated); with no load and a support that moves its edges, its moves are raised instead, the plies softened by
  their fracture energies ("law": "crack band"): the part pulled or pushed by its supports until it has broken, with the force on
  each moved support against its move, the stiffness it starts at, the first ply failure and the largest force (amendment 3);
- `pieces`, optional: named pieces of an edge or a hole (ADR-0187), each with its id (C1, C2, ...), its `wall`, the `edge` or the
  `hole` it is cut from, an optional `name`, and `within_mm`, the box [[x0, y0, z0], [x1, y1, z1]] in the part's axes whose part of the
  edge or hole it is; with no box it is the whole edge or hole. A support or an edge force holds or loads a piece as {"piece": "C1"} in
  its `on`, as an Abaqus partition with its set, or an Ansys named selection, holds or loads only that piece: a bolt bearing on half
  its bore, a clamp along part of an edge. The solve splits the part's surfaces where each box's faces cross its edge or hole, so the
  mesh has nodes there. A piece with neither `edge` nor `hole` is a piece of the wall's area (ADR-0187 amendment 2): the part of the
  wall inside its box, or the whole wall with no box, as an Abaqus face partition with its set: a support holds it clamped, pinned or in
  chosen freedoms (a grip's band, a pad, a face held down), and the solve cuts the wall along the box's outline, so the mesh's
  elements lie wholly in it or wholly out of it. It is not simply supported nor a symmetry plane, carries no edge force or moment, and
  is not made finer;
- `refine`, optional: where the mesh is made finer than the solve's one size (ADR-0188), each with its id (F1, F2, ...), `size_mm`,
  the element size there, and the edge or hole of a wall ({"wall": "W1", "edge": "E2"} or {"wall": "W1", "hole": "H1"}) or the piece
  ({"piece": "C1"}) it is made finer along, as an Abaqus local seed or an Ansys edge sizing does; the size grows back to the solve's
  over three of the solve's elements;
- `criterion`, the failure criterion of the strength ratios: optional, and the engine's own default, maximum stress, without one.

An edge is named by its wall and its own id, {"wall": "W3", "edge": "E2"}, because an edge's id is unique only within its wall. Sizes are
in millimetres, forces in newtons, pressures in kilopascals and angles in degrees, as an engineer types them. The engine works in SI:
each value is converted where it enters the engine and where it leaves (ADR-0002), with the engine's own factors (`units`).

`check_part_setup` answers `anisotropy.part-setup-check.v1`. A setup that is not one is refused with a plain sentence
(`PartSetupRefused`): a value of the wrong type, a key no setup has or a key it lacks, a number that is not finite, a list or a word past
its limit, an id not of its form or given twice, strengths that are not all five. A part map that is not one is refused the same way: the map comes from the page, so its
shape is checked as strictly as the setup's, where this reads it (its schema, its walls' ids, kinds, thicknesses, areas and normals,
their edges' ids and lengths, its bodies). A setup that is one but is not right for this part yet is answered `incomplete`, with every
problem found, each with where it is (an id, or `supports`, `loads`, `criterion`) and what it says: a wall in no region, named by its id
and its name; an id the map does not hold; a material the library does not hold, or one that cannot be a ply (a sandwich core); a
material of the setup's own the setup does not state, or one whose constants no ply has (a modulus or a strength not above zero, or
nu12 past what E1 and E2 allow); an
angle or a thickness out of range; a solid wall drawn at a thickness its layup does not have; a flat wall the region's 0 degree
direction stands on; no support, no load, a load that is zero; a point force or a probe off its flat wall's plane by more than half the
wall's layup thickness; a criterion the engine cannot work for these plies. A ply whose material states no strengths
stops nothing: the solve gives its walls displacements and no strength ratio, and a note says so. Nothing is defaulted
but the criterion, as the contract of the slices says, and the answer says when it was (`criterion_stated`). With no problem the setup
is `ready`, for the solve (slice 3).

The numbers are the engine's (ADR-0001): each region's thickness (`summary.laminate_summary`), its in-plane engineering constants by
classical laminate theory, of the laminate free to bend as it stretches (`engineering.engineering_constants`), whether it is symmetric
and balanced, and its mass per area where the library states every ply's density. The engine lists plies from the bottom face up
(ADR-0004), its first ply at z = -h/2, and in a wall's own axes z points out of side A, so a region's plies go to it side B first
(`engine_plies`): the engine's first ply is the setup's last, its x is the 0 degree direction, and the angles are the setup's,
unchanged, since both turn them about that z. None of the numbers answered here depends on that order: reversing a stack changes the
sign of its B matrix alone, and the thickness, the mass and the in-plane constants of the laminate free to bend (the in-plane block of
the inverted ABD) do not change with it; a later number that does (a curvature, a ply's stress through the thickness) is worked on the
plies in that order. A wall's mass is its region's mass per area times the wall's area in the map (at its mid-surface, so where
walls meet the material is counted as a shell model counts it), the part's the walls' together; where the library states no density, or
a wall has no layup yet, the mass is not known (null) and the answer says why.

What this cannot check, the solve does: whether `zero_degrees` stands on a curved wall somewhere (the map gives a curved wall no
normal), whether a point force's or a probe's point lies inside its wall's outline and on a curved wall at all (the map gives no
outline), and whether the file read again gives the map's faces and curves.
"""

from __future__ import annotations

import json
import math
import re
import unicodedata
from dataclasses import dataclass, field

from anisotropy_engine.engineering import engineering_constants
from anisotropy_engine.failure import CRITERIA, check_criterion
from anisotropy_engine.lamina import Lamina, Strengths
from anisotropy_engine.laminate import Ply
from anisotropy_engine.library import LibraryMaterial, find_dataset, library_core, library_material, list_datasets
from anisotropy_engine.summary import laminate_summary
from anisotropy_engine.units import UNIT_SYSTEMS

SCHEMA = "anisotropy.part-setup.v1"
CHECK_SCHEMA = "anisotropy.part-setup-check.v1"
MAP_SCHEMA = "anisotropy.part-map.v1"  # the map this reads (`part_map.SCHEMA`); a later map is refused until this reads it
# The engine's own default (`failure.first_ply_failure`) and the example wing's choice (engine/examples/example-wing.toml).
DEFAULT_CRITERION = "max_stress"
TSAI_WU_NEEDS = ("Tsai-Wu needs the interaction term f12*, measured or assumed: state it as the setup's f12_star, a number strictly "
                 "between -1 and 1 (-0.5 is the value most often assumed when none is measured), or choose max-stress or tsai-hill")
CRITERION_WORDS = {"max_stress": "maximum stress", "max_strain": "maximum strain", "tsai_hill": "Tsai-Hill", "tsai_wu": "Tsai-Wu"}
SIMPLY_FREE = "simply supported, free in plane"  # a simple support that leaves the edge free in the wall's plane (ADR-0169 am. 18)
HOLDS = ("clamped", "pinned", "simply supported", SIMPLY_FREE, "held", "symmetry")
FREEDOMS = ("x", "y", "z", "rx", "ry", "rz")  # a node's six freedoms in the part's axes, as a support names them (ADR-0193)
AXES = ("x", "y", "z")
ELEMENTS = ("shell", "solid")  # how a setup has its walls solved (ADR-0201): shells, or each ply a layer of solid bricks
ANALYSES = ("static", "frequencies", "buckling", "progressive")  # what a solve finds (ADR-0202): the answer to the loads, the part's
# natural frequencies, the answer to the loads and the factors on them that buckle the part (amendment 1), or the loads raised until
# the plies have failed one after another and the part carries no more (ADR-0205)
MOST_MODES = 20  # the most modes a setup asks for (`facet_modes.MOST_MODES`)
DEFAULT_MODES = {"frequencies": 6, "buckling": 4}
FRACTURE_KEYS = ("fibre_tension_kj_m2", "fibre_compression_kj_m2", "matrix_mode_one_kj_m2", "matrix_mode_two_kj_m2")  # ADR-0205 am. 1
FRACTURE_LIMITS_KJ_M2 = (0.01, 1000.0)  # a ply's fracture energy, kJ/m^2: a matrix crack's tenths to a fibre break's hundreds
MOST_FRACTURE = 20  # materials a setup states fracture energies for


def held_freedoms(support: dict) -> tuple[int, ...]:
    """The freedoms a support as stated holds, as indices into `FREEDOMS` (0 to 2 the translations, 3 to 5 the turns): every one
    clamped, the translations pinned, its `freedoms` held, or across a symmetry plane the translation along its `normal` and the turns
    about the other two axes. A simply supported edge of either kind holds directions of its own, the wall's normal and, unless it is
    free in the plane, the edge's line (`part_solve.held_directions`), none of them a freedom in the part's axes by its statement alone:
    it answers (), as a support not read yet does."""
    holds = support.get("holds")
    if holds == "clamped":
        return (0, 1, 2, 3, 4, 5)
    if holds == "pinned":
        return (0, 1, 2)
    if holds == "held":
        return tuple(sorted({FREEDOMS.index(f) for f in support.get("freedoms") or [] if f in FREEDOMS}))
    if holds == "symmetry" and support.get("normal") in AXES:
        k = AXES.index(support["normal"])
        return tuple(sorted({k, *(3 + j for j in range(3) if j != k)}))
    return ()
EDGE_FORCE, POINT_FORCE, PRESSURE, ACCELERATION = "edge force", "point force", "pressure", "acceleration"
EDGE_MOMENT = "edge moment"
DISTRIBUTIONS = ("uniform", "sine")  # how a pressure varies over its walls
MOST_VARIES = 2  # directions a pressure's size varies along, each by its own line, their factors multiplied (ADR-0169 am. 12)
VARY_POINTS = (2, 51)  # the fewest and the most points of one direction's line
PROJECTED = "projected area"  # what a pressure that acts along a direction is per (`acts`)
SAME_PLANE = 1e-6  # a sine pressure's walls lie in one plane: their normals within this sine of each other (`part_solve.SAME_PLANE`)
SAME_PLANE_MM = 1e-3  # and their middles within this of the first wall's plane
LOAD_KINDS = (EDGE_FORCE, POINT_FORCE, PRESSURE, ACCELERATION, EDGE_MOMENT)
SIDES = ("side_a", "side_b")
# A ply's angle, from -90 to 90 degrees: a fibre at 135 degrees is the fibre at -45, and is asked for so.
ANGLE_DEGREES = 90.0
THICKEST_PLY_MM = 2.0  # a heavy woven ply is under 1 mm thick; past 2 mm it is a core or a typing error
THICKEST_CORE_MM = 300.0  # a sandwich core layer (ADR-0169 amendment 14): past 300 mm it is a typing error
# A layup agrees with the thickness a solid wall is drawn at within this share of the larger of the two, as the part map takes two
# thicknesses within it to be one wall's (`part_map.SAME_THICKNESS`), and within a nanometre (`part_map.SIZE_TOLERANCE_MM`).
THICKNESS_SHARE = 0.01
SIZE_TOLERANCE_MM = 1e-6
# A 0 degree direction within this angle of a wall's normal gives the wall no fibre direction: its projection is too short to turn.
STANDING_DEGREES = 10.0
POINT_ROUNDING_MM = 1e-3  # a point typed to a micrometre, as a drawing gives one, may lie this far off a wall's plane and be on it
UNIT_LENGTH = 1e-3  # the setup's unit vectors may be off by this much from 1, the map's being rounded to 9 decimals
LARGEST_ACCELERATION_M_S2 = 1e5  # ten thousand g: past any part's service load, so past it an acceleration is a typing error
LARGEST_MOMENT_N_MM = 1e12  # a thousand meganewton metres: past it a moment is a typing error
LARGEST_FORCE_N = 1e9  # about the weight of a hundred thousand tonnes: past it a force is a typing error
LARGEST_PRESSURE_KPA = 1e7  # 10 GPa, past the strength of any ply
MOST_REGIONS = 500
DEEPEST_NESTING = 32  # a request's lists and objects nest at most this deep: a map and its setup nest 7 deep
MOST_PLIES = 500  # a region's plies: 0.1 mm plies 50 mm thick
MOST_SUPPORTS = 200
MOST_LOADS = 200
MOST_PROBES = 200
MOST_HEIGHTS = 20  # heights a probe may read the plies' stresses at (ADR-0198 amendment 4)
MOST_PATHS = 20  # paths a setup may state (ADR-0198 amendment 1)
MOST_CONNECTIONS = 50  # walls bonded on (ADR-0204)
MOST_PATTERNS = 20  # named groups of loads a setup's load cases sum (ADR-0169 amendment 13)
MOST_LOAD_CASES = 40  # load cases: a wing's flight envelope states 34; on our shell they are summed from one solve per load
EACH_CASE_MOST = 8  # where each case is its own solve (CalculiX, solid plies), within one job's ceiling as a sweep's cases are
LARGEST_FACTOR = 1000.0  # a load case's factor on a pattern: past it a factor is a typing error
ADHESIVE_LIMITS = {"thickness_mm": (0.01, 5.0), "shear_modulus_mpa": (1.0, 20000.0), "poisson_ratio": (0.0, 0.49),
                   "shear_strength_mpa": (0.1, 1000.0), "peel_strength_mpa": (0.1, 1000.0)}  # an adhesive layer's (ADR-0204 am. 1)
BONDED_GAP_SHARE = 0.05  # bonded walls' planes lie half their thicknesses apart within this share of it, as drawn (ADR-0204)
PARALLEL_DEGREES = 1.0  # bonded walls' normals agree within this
PATH_POINTS = 21  # the points read along a path that states none
PATH_POINTS_RANGE = (2, 201)  # the fewest and the most points a path may state
MOST_PIECES = 200
MOST_REFINED = 200
FINEST_MM = 0.01  # an element size below ten micrometres is a typing error, as is one past a metre
COARSEST_MM = 1000.0
MOST_HOLES = 4000  # holes of one wall in the map
PIECE = "piece"  # the first of a pair that names a piece, (PIECE, "C1"), where an edge's is (wall, edge)
MOST_MATERIALS = 50
STRENGTH_KEYS = ("F1t", "F1c", "F2t", "F2c", "F6")
SOURCE_LONGEST = 300  # characters of where a material's values come from: a datasheet's name and date, or a report's
OWN_DATASET = "setup"  # the dataset id a material of the setup's own is answered with: no library record holds it
MOST_LISTED = 4000  # walls of a region, edges or walls of one support or load: no map holds more walls (`part_map.MOST_FACES`)
MOST_WALLS = 4000
MOST_EDGES = 4000  # edges of one wall in the map
MOST_BODIES = 500  # `part_map.MOST_BODIES`
NAME_LONGEST = 120  # characters of a name, as the map keeps them (`part_map.NAME_LONGEST`)
WORD_LONGEST = 200  # characters of a material's or a dataset's id
LISTED_IN_A_SENTENCE = 12  # ids named in one problem; past it, how many more
CORE_FAMILY = "Sandwich cores"  # the library's family of cores (as `standards.profile` names it)
# The engine's units of a report in millimetres and megapascals: a value in SI over the factor is the value in that unit.
MILLIMETRE = UNIT_SYSTEMS["mm-MPa"]["length"][0]
MEGAPASCAL = UNIT_SYSTEMS["mm-MPa"]["modulus"][0]
GRAMS_PER_KG = 1e3
M2_PER_MM2 = MILLIMETRE**2

_REGION_ID = re.compile(r"R[1-9][0-9]{0,5}")
_SUPPORT_ID = re.compile(r"S[1-9][0-9]{0,5}")
_LOAD_ID = re.compile(r"L[1-9][0-9]{0,5}")
_PROBE_ID = re.compile(r"P[1-9][0-9]{0,5}")
_PATH_ID = re.compile(r"A[1-9][0-9]{0,5}")
_CONNECTION_ID = re.compile(r"J[1-9][0-9]{0,5}")
_PIECE_ID = re.compile(r"C[1-9][0-9]{0,5}")
_HOLE_ID = re.compile(r"H[1-9][0-9]{0,5}")
_PATTERN_ID = re.compile(r"LP[1-9][0-9]{0,5}")  # a load pattern's (ADR-0169 amendment 13): P is a probe's and C a piece's
_CASE_ID = re.compile(r"LC[1-9][0-9]{0,5}")  # a load case's
_REFINE_ID = re.compile(r"F[1-9][0-9]{0,5}")
MATERIAL_ID = re.compile(r"M[1-9][0-9]{0,5}")
_WALL_ID = re.compile(r"W[1-9][0-9]{0,5}")
_EDGE_ID = re.compile(r"E[1-9][0-9]{0,5}")
_BODY_ID = re.compile(r"B[1-9][0-9]{0,5}")
_BODY_KINDS = ("walls", "walls and more", "block", "surfaces")  # what `part_map` says a body is


class PartSetupRefused(ValueError):
    """A setup, or a part map, that is not one: the message says what was found, in a plain sentence that names no file."""


@dataclass
class _Wall:
    id: str
    name: str | None
    drawn_as: str  # "solid" or "mid-surface"
    area_mm2: float
    normal: tuple[float, float, float] | None  # out of side A, for a flat wall; None for a curved one
    centre_mm: tuple[float, float, float] | None  # a point of a flat wall's plane, where the map gives one
    thickness_mm: float | None  # a solid wall's one thickness; None for one that tapers, and for a surface
    thickness_range_mm: tuple[float, float] | None  # a solid wall's thinnest and thickest; None for a surface
    edges: dict[str, float]  # each edge's id and length along side A, in mm
    edge_centres: dict[str, tuple[float, float, float]]  # each edge's middle, where the map gives one
    holes: dict[str, tuple[tuple[float, float, float] | None, float]]  # each hole's centre (None when not given) and half its largest span


@dataclass
class _Body:
    id: str
    name: str | None
    kind: str
    faces_not_read: int


@dataclass
class _Ply:
    material: str
    dataset: str | None
    angle_degrees: float
    thickness_mm: float
    core: bool = False  # a sandwich core layer (ADR-0169 amendment 14), its material a library core or the setup's own


@dataclass
class _Region:
    id: str
    name: str | None
    walls: list[str]
    plies: list[_Ply]
    zero_degrees: tuple[float, float, float]
    drawn_at: str | float = "middle"  # where the drawn surface lies in the stack (ADR-0169 amendment 15): a word, or mm from side A


@dataclass
class _Support:
    id: str
    holds: str
    on: list[tuple[str, str]]
    freedoms: tuple[int, ...] = ()
    moves_mm: tuple[float, float, float] | None = None  # held translations set to these values, not zero (ADR-0193 am. 2)


@dataclass
class _Load:
    id: str
    kind: str
    edges: list[tuple[str, str]]  # an edge force's
    walls: list[str]  # a pressure's, or a point force's one wall
    force_N: tuple[float, float, float] | None
    pressure_kPa: float | None
    pushes_on: str | None
    at_mm: tuple[float, float, float] | None = None  # a point force's point
    acceleration_m_s2: tuple[float, float, float] | None = None  # an acceleration's, of its walls' own mass
    moment_N_mm: tuple[float, float, float] | None = None  # an edge moment's total, about the part's axes (ADR-0193 am. 3)
    distribution: str = "uniform"  # a pressure's
    # a pressure's size along directions (ADR-0169 amendment 12): each (along, [(s_mm, factor), ...]), the factors multiplied
    varies: list[tuple[tuple[float, float, float], list[tuple[float, float]]]] = field(default_factory=list)
    acts: tuple[float, float, float] | None = None  # a pressure's fixed direction, per projected area, in place of its walls' normal
    pieces: list[str] = field(default_factory=list)  # a pressure's pieces of a wall's area (ADR-0187 amendment 2)


@dataclass
class _Piece:
    """A named piece of one edge or one hole of a wall (ADR-0187): the part of it inside a box, or the whole of it; with neither edge nor
    hole, a piece of the wall's area (amendment 2)."""

    id: str
    name: str | None
    wall: str
    edge: str | None
    hole: str | None
    within_mm: tuple[tuple[float, float, float], tuple[float, float, float]] | None

    @property
    def area(self) -> bool:
        return self.edge is None and self.hole is None


@dataclass
class _Refine:
    """Where the mesh is made finer (ADR-0188): along an edge or a hole of a wall, or along a piece, at `size_mm`."""

    id: str
    wall: str | None
    edge: str | None
    hole: str | None
    piece: str | None
    size_mm: float


@dataclass
class _Probe:
    id: str
    name: str | None
    wall: str
    at_mm: tuple[float, float, float]
    heights: list[tuple[str, float]] = field(default_factory=list)  # ("mm", v) or ("of_thickness", share), out of side A from the middle


@dataclass
class _Path:
    id: str
    name: str | None
    wall: str
    from_mm: tuple[float, float, float]
    to_mm: tuple[float, float, float]
    points: int


@dataclass(frozen=True)
class Adhesive:
    """The layer two bonded walls are bonded through (ADR-0204 amendment 1): its thickness, shear modulus and Poisson's ratio, and
    the strengths it is checked against where stated."""

    thickness_mm: float
    shear_modulus_mpa: float
    poisson_ratio: float
    name: str | None = None
    shear_strength_mpa: float | None = None
    peel_strength_mpa: float | None = None

    def stiffness_pa_m(self) -> tuple[float, float]:
        """The layer's stiffness per area, Pa/m: in shear G / t, and in peel its modulus kept from spreading sideways by the walls,
        (lam + 2 G) / t with lam = 2 G nu / (1 - 2 nu), as `repair_bond` takes a bondline's."""
        g, nu, t = self.shear_modulus_mpa * 1e6, self.poisson_ratio, self.thickness_mm * 1e-3
        return g / t, (2 * g * nu / (1 - 2 * nu) + 2 * g) / t


@dataclass
class _Connection:
    """Two walls bonded face to face (ADR-0204): `base`, the wall bonded to, and `on`, the wall bonded on it; through `adhesive`
    where one is stated (amendment 1), rigidly otherwise."""

    id: str
    name: str | None
    kind: str  # "bonded"
    base: str
    on: str
    adhesive: Adhesive | None = None


@dataclass
class _Material:
    """A ply material of the setup's own, as stated: moduli and strengths in MPa, density in kg/m^3."""

    id: str
    name: str
    E1_MPa: float
    E2_MPa: float
    G12_MPa: float
    nu12: float
    strengths_MPa: dict[str, float] | None
    density_kg_m3: float | None
    source: str | None
    G13_MPa: float | None = None  # the transverse shear moduli when stated (ADR-0168 amendment 3)
    G23_MPa: float | None = None
    is_core: bool = False  # a sandwich core of the setup's own (ADR-0169 amendment 14)
    core_strength_MPa: float | None = None  # its transverse shear strength


@dataclass
class _Setup:
    regions: list[_Region]
    supports: list[_Support]
    loads: list[_Load]
    criterion: str | None  # the engine's name
    probes: list[_Probe]
    materials: list[_Material]
    pieces: list[_Piece]
    refine: list[_Refine]
    paths: list[_Path] = field(default_factory=list)
    elements: str = "shell"  # how the walls are solved: "shell", or "solid", each ply a layer of bricks (ADR-0201)
    analysis: str = "static"  # what the solve finds: "static", the answer to the loads, "frequencies" or "buckling" (ADR-0202)
    modes: int = 6  # the natural modes a frequencies analysis finds, or the buckling modes a buckling analysis, the lowest first
    f12_star: float | None = None  # Tsai-Wu's interaction term f12 / sqrt(f11 f22), stated with that criterion (ADR-0198 am. 3)
    connections: list[_Connection] = field(default_factory=list)  # walls bonded face to face (ADR-0204)
    fracture: dict[str, tuple[float, float, float, float]] = field(default_factory=dict)  # each material's, J/m^2 (ADR-0205 am. 1)
    law: str = "ply discount"  # how a progressive analysis's failed plies lose their stiffness (ADR-0205 am. 1)
    patterns: list[_Pattern] = field(default_factory=list)  # named groups of loads (ADR-0169 amendment 13)
    cases: list[_Case] = field(default_factory=list)  # load cases, each its patterns' loads times their factors, summed


@dataclass
class _Pattern:
    id: str
    name: str | None
    loads: list[str]


@dataclass
class _Case:
    id: str
    name: str | None
    sum: list[tuple[str, float]]  # (pattern, factor)


@dataclass
class _Layup:
    """A region's plies as the engine takes them (side B first) and what the engine made of them."""

    plies: list[Ply]
    materials: list[LibraryMaterial]  # side A first, as the setup lists them
    answer: dict  # the region's numbers, in the setup's units
    areal_mass_kg_m2: float | None
    cores: tuple[bool, ...] = ()  # side A first: which plies are sandwich core layers (ADR-0169 amendment 14)

    @property
    def rated_plies(self) -> list[Ply]:
        """The plies a criterion rates, in the engine's order: all but the core layers, which a core shear check reads instead."""
        cores = tuple(reversed(self.cores)) or (False,) * len(self.plies)
        return [ply for ply, core in zip(self.plies, cores, strict=True) if not core]

    @property
    def rated_materials(self) -> list[LibraryMaterial]:
        return [m for m, core in zip(self.materials, self.cores or (False,) * len(self.materials), strict=True) if not core]


def read_request(data: bytes) -> tuple[dict, dict]:
    """The part map and the setup of a request to check, `{"part_map": ..., "setup": ...}` as JSON in UTF-8 (the studio tool's
    `part-setup` reads it). Refused with `PartSetupRefused` unless it is that: JSON allows no NaN or infinity, and a key given twice
    in one object, or objects nested past what is read, are refused rather than read one way."""
    top = _object(_read_json(data), "The request", ("part_map", "setup"))
    return top["part_map"], top["setup"]


def read_request_with_design(data: bytes) -> tuple[dict, dict, object]:
    """A request to check that may also carry the layup design asked for, `{"part_map", "setup", "design"?}` (ADR-0174): the map, the
    setup and the design as sent (None when there is none), read as `read_request` reads a request. The design itself is
    `part_design.read_design`'s to judge."""
    top = _object(_read_json(data), "The request", ("part_map", "setup"), ("design",))
    return top["part_map"], top["setup"], top.get("design")


def read_request_with_run(data: bytes) -> tuple[dict, dict, object, object, object]:
    """A request to check that may also carry the run asked for on the setup, `{"part_map", "setup", "design"? or "repair"? or
    "damaged"?}`: a layup design (ADR-0174), a repair on one wall (ADR-0176) or a damaged part and its patch (ADR-0237), one at a time,
    since a plan holds one run. The map, the setup, the design, the repair and the damaged part as sent (None for one not sent), read as
    `read_request` reads a request; each is its own reader's to judge (`part_design.read_design`, `part_repair.read_repair`,
    `damaged_part.read_asked`)."""
    top = _object(_read_json(data), "The request", ("part_map", "setup"), ("design", "repair", "damaged"))
    if "design" in top and "repair" in top:
        raise PartSetupRefused("The request asks for a layup design and a repair together, and one is checked at a time")
    if "damaged" in top and ("design" in top or "repair" in top):
        raise PartSetupRefused("The request asks for a damaged part beside a layup design or a repair, and one is checked at a time")
    return top["part_map"], top["setup"], top.get("design"), top.get("repair"), top.get("damaged")


def _read_json(data: bytes):
    """A request's JSON, strictly: UTF-8, no NaN or infinity, no key twice in one object, nested at most `DEEPEST_NESTING` deep."""
    def constant(word: str):
        raise PartSetupRefused(f"The request holds {word}, which is not a finite number")

    def pairs(items: list) -> dict:
        found: dict = {}
        for key, value in items:
            if key in found:
                raise PartSetupRefused(f"The request gives the key {_quoted(key)} twice in one object")
            found[key] = value
        return found

    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise PartSetupRefused("The request is not text in UTF-8") from None
    if _nesting(text) > DEEPEST_NESTING:  # counted, not left to the parser, whose own limit differs between versions of Python
        raise PartSetupRefused("The request nests its lists and objects deeper than is read")
    try:
        request = json.loads(text, parse_constant=constant, object_pairs_hook=pairs)
    except RecursionError:
        raise PartSetupRefused("The request nests its lists and objects deeper than is read") from None
    except ValueError as exc:
        if isinstance(exc, PartSetupRefused):
            raise
        raise PartSetupRefused("The request is not JSON") from None
    return request


def check_part_setup(part_map: dict, setup: dict) -> dict:
    """The check of a setup against a part map (see the module): `anisotropy.part-setup-check.v1`, with

    - `state`: `ready` when nothing stops the solve, `incomplete` otherwise;
    - `problems`: what stops it, each {`where`, `says`}: `where` is the id of the region, wall, support, load or probe it is about, or
      `supports`, `loads`, `criterion` or `walls` for the setup as a whole; `says` is a plain sentence;
    - `notes`: what the solve leaves out without being stopped by it (a block, faces no wall explains), in the same form;
    - `criterion`: the engine's name of the failure criterion (`max_stress`, `max_strain`, `tsai_hill`, `tsai_wu`), and
      `criterion_stated`: whether the setup stated it, or it is the engine's default; `f12_star` with Tsai-Wu, its interaction term;
    - `regions`: each region's `id`, `name`, the `walls` it gives its layup, its count of `plies`, `thickness_mm`, `symmetric`,
      `balanced`, the in-plane engineering constants `Ex_MPa`, `Ey_MPa`, `Gxy_MPa`, `nu_xy`, `nu_yx` (x along its 0 degree direction,
      y 90 degrees from it about the normal out of side A), `areal_mass_kg_per_m2` with `areal_mass_missing` (why it is null), and
      `mass_g`, its walls' mass; the numbers are null for a region whose plies have a problem;
    - `walls`: each wall of the map, in its order: `id`, `name`, the `region` that gives it its layup (null for none), `area_mm2`
      and `mass_g`;
    - `mass_g`: the walls' mass together, null with `mass_missing` saying why when a wall's is not known.

    Raises `PartSetupRefused` for a setup or a part map that is not one."""
    walls, bodies = _read_map(part_map)
    stated = _read_setup(setup)
    problems: list[dict] = []
    notes: list[dict] = []

    def problem(where: str, says: str) -> None:
        problems.append({"where": where, "says": says})

    if not walls:
        problem("walls", "The part map holds no wall, so there is nothing to give a layup to")
    library = _Library(_own_materials(stated.materials, problem), {m.id for m in stated.materials if m.is_core})
    criterion = stated.criterion or DEFAULT_CRITERION
    region_of: dict[str, str] = {}
    layups: dict[str, _Layup | None] = {}
    answered_regions = []
    for region in stated.regions:
        own = _claim(region, walls, region_of, problem)
        layup = _layup(region, library, problem)
        layups[region.id] = layup
        _standing(region, own, walls, problem)
        if layup is not None:
            _agrees(region, own, walls, layup, problem)
            _drawn_at(region, own, walls, layup, stated, problem)
        answered_regions.append({"id": region.id, "name": region.name, "walls": own, "plies": len(region.plies),
                                 **(layup.answer if layup is not None else _no_numbers(region))})
    for wall in walls.values():
        if wall.id not in region_of:
            problem(wall.id, f"{_named(wall)} is in no region, so it has no layup yet: put it in a region")
    pieces = _pieces(stated.pieces, walls, problem)
    free = not stated.supports and _balanced(stated, walls)
    if free:  # a part its loads balance, held nowhere: held only against moving as a whole (ADR-0169 amendment 17)
        notes.append({"where": "supports", "says": FREE_SAYS})
    else:
        _supports(stated.supports, walls, pieces, problem)
    thickness_of = {wall: layups[region].answer["thickness_mm"] for wall, region in region_of.items() if layups.get(region) is not None}
    mass_of = {wall: (layups[region].areal_mass_kg_m2, layups[region].answer["areal_mass_missing"])
               for wall, region in region_of.items() if layups.get(region) is not None}
    if stated.analysis == "frequencies":
        _frequencies(stated, region_of, mass_of, problem)
    else:
        _loads(stated.loads, walls, pieces, thickness_of, problem, mass_of, stated.supports)
    _connections(stated, walls, thickness_of, problem)
    _load_cases(stated, problem)
    if stated.cases:  # what reads the loads all together (the model's totals before a solve) says so (ADR-0169 amendment 13)
        notes.append({"where": "cases", "says": f"The setup's {len(stated.cases)} load case{'s are' if len(stated.cases) > 1 else ' is'} "
                                                 "each solved as its own setup: a total of all its loads together is no case's"})
    if stated.analysis == "buckling" and stated.elements == "solid":
        problem("elements", "Buckling is found with the walls as shells only for now: solve the part as shells")
    if stated.analysis == "progressive":
        _progressive(stated, layups, problem)
    _probes(stated.probes, walls, thickness_of, problem)
    for path in stated.paths:  # both ends on its wall; points between that fall in a hole are read as off the wall (ADR-0198 am. 1)
        _on_wall(path.id, f"{path.id}'s start", path.wall, path.from_mm, walls, thickness_of, problem)
        _on_wall(path.id, f"{path.id}'s end", path.wall, path.to_mm, walls, thickness_of, problem)
    _refinements(stated.refine, walls, pieces, problem)
    _criterion(criterion, stated.regions, layups, problem, notes, stated.f12_star)
    if stated.elements == "solid":
        _solid(part_map, stated, problem)
    for body in bodies:
        if body.kind == "block":
            notes.append({"where": body.id, "says": f"{_named(body)} is a block, with no wall to give a layup to: no region covers it, and "
                                                    "the walls' mass leaves it out"})
        elif body.faces_not_read:
            count = _count(body.faces_not_read, "face")
            notes.append({"where": body.id, "says": f"{_named(body)} has {count} that no wall explains: no region covers "
                                                    f"{'it' if body.faces_not_read == 1 else 'them'}, and the walls' mass leaves "
                                                    f"{'it' if body.faces_not_read == 1 else 'them'} out"})

    answered_walls = []
    for wall in walls.values():
        region_id = region_of.get(wall.id)
        layup = layups.get(region_id) if region_id is not None else None
        mass = None if layup is None or layup.areal_mass_kg_m2 is None else layup.areal_mass_kg_m2 * wall.area_mm2 * M2_PER_MM2 * GRAMS_PER_KG
        answered_walls.append({"id": wall.id, "name": wall.name, "region": region_id, "area_mm2": wall.area_mm2, "mass_g": mass})
    for answer in answered_regions:
        masses = [w["mass_g"] for w in answered_walls if w["region"] == answer["id"]]
        answer["mass_g"] = sum(masses) if masses and None not in masses else None
    masses = [w["mass_g"] for w in answered_walls]
    missing = _mass_missing(answered_walls, stated.regions, layups)
    return {
        "schema": CHECK_SCHEMA,
        "state": "incomplete" if problems else "ready",
        "problems": problems,
        "notes": notes,
        "criterion": criterion,
        "criterion_stated": stated.criterion is not None,
        **({"f12_star": stated.f12_star} if stated.f12_star is not None else {}),
        "elements": stated.elements,
        "analysis": stated.analysis,
        **({"modes": stated.modes} if stated.analysis != "static" else {}),
        **({"connections": _connections_answer(stated, walls, thickness_of)} if stated.connections else {}),
        "regions": answered_regions,
        "walls": answered_walls,
        "mass_g": sum(masses) if masses and missing is None else None,
        "mass_missing": missing,
    }


# ------------------------------------------------------------------------------------------------------------------------- regions

def _claim(region: _Region, walls: dict[str, _Wall], region_of: dict[str, str], problem) -> list[str]:
    """The walls a region gives its layup to: each it lists that the map holds and no earlier region has. A wall listed twice, one the
    map does not hold and one already in another region are problems."""
    own: list[str] = []
    if not region.walls:
        problem(region.id, f"{region.id} lists no wall: list the walls it gives its layup to")
    for wall_id in region.walls:
        if wall_id in own:
            problem(region.id, f"{region.id} lists {wall_id} twice")
        elif wall_id not in walls:
            problem(region.id, f"{region.id} lists {wall_id}, which is not a wall of the part map")
        elif wall_id in region_of:
            problem(wall_id, f"{_named(walls[wall_id])} is in both {region_of[wall_id]} and {region.id}: a wall takes one region's layup")
        else:
            region_of[wall_id] = region.id
            own.append(wall_id)
    return own


def _layup(region: _Region, library: _Library, problem) -> _Layup | None:
    """The region's plies judged one by one (a material of the library that can be a ply, an angle and a thickness in range), and,
    when every one is, what the engine makes of them. None when a ply has a problem."""
    if not region.plies:
        problem(region.id, f"{region.id} has no plies: list them from side A to side B")
        return None
    materials: list[LibraryMaterial] = []
    good = True
    for n, ply in enumerate(region.plies, start=1):
        found = library.core(ply.material) if ply.core else library.material(ply.material, ply.dataset)
        if isinstance(found, str):
            problem(region.id, f"{region.id} ply {n}: {found}")
            good = False
        else:
            materials.append(found)
        if ply.core:  # a core layer: its axes the region's, and as thick as a core is (ADR-0169 amendment 14)
            if not 0 < ply.thickness_mm <= THICKEST_CORE_MM:
                problem(region.id, f"{region.id} ply {n}: a core layer is more than 0 and at most {THICKEST_CORE_MM:g} mm thick, not "
                                   f"{ply.thickness_mm:g} mm")
                good = False
            continue
        if not -ANGLE_DEGREES <= ply.angle_degrees <= ANGLE_DEGREES:
            same = (ply.angle_degrees + ANGLE_DEGREES) % (2 * ANGLE_DEGREES) - ANGLE_DEGREES
            problem(region.id, f"{region.id} ply {n}: an angle is from -90 to 90 degrees, and {ply.angle_degrees:g} is the fibre "
                               f"direction of {same:g} degrees")
            good = False
        if not 0 < ply.thickness_mm <= THICKEST_PLY_MM:
            problem(region.id, f"{region.id} ply {n}: a ply is more than 0 and at most {THICKEST_PLY_MM:g} mm thick, not "
                               f"{ply.thickness_mm:g} mm")
            good = False
    if not good:
        return None
    plies = engine_plies([(material.lamina, ply.angle_degrees, ply.thickness_mm) for ply, material in zip(region.plies, materials, strict=True)])
    densities = [material.density_kg_per_m3 for material in reversed(materials)]  # in the engine's order, as the plies
    summary = laminate_summary(plies, densities)
    constants = engineering_constants(plies)
    without = sorted({_material_words(m) for m in materials if m.density_kg_per_m3 is None and m.dataset_id != OWN_DATASET})
    unstated = sorted({_material_words(m) for m in materials if m.density_kg_per_m3 is None and m.dataset_id == OWN_DATASET})
    missing = " and ".join(([f"the library states no density for {_and(without)}"] if without else []) +
                           ([f"the setup states no density for {_and(unstated)}"] if unstated else [])) or \
        f"the library states no density for a ply of {region.id}"
    answer = {
        "thickness_mm": summary.total_thickness_m / MILLIMETRE,
        "symmetric": summary.symmetric,
        "balanced": summary.balanced,
        "Ex_MPa": constants.Ex / MEGAPASCAL,
        "Ey_MPa": constants.Ey / MEGAPASCAL,
        "Gxy_MPa": constants.Gxy / MEGAPASCAL,
        "nu_xy": constants.nu_xy,
        "nu_yx": constants.nu_yx,
        "areal_mass_kg_per_m2": summary.areal_mass_kg_per_m2,
        "areal_mass_missing": None if summary.areal_mass_kg_per_m2 is not None else missing,
    }
    return _Layup(plies=plies, materials=materials, answer=answer, areal_mass_kg_m2=summary.areal_mass_kg_per_m2,
                  cores=tuple(ply.core for ply in region.plies))


_STRING = re.compile(r'"(?:[^"\\]|\\.)*"')
_BRACKET = re.compile(r"[\[\]{}]")


def _nesting(text: str) -> int:
    """How deep a JSON text's lists and objects nest, its strings left out."""
    depth = deepest = 0
    for bracket in _BRACKET.findall(_STRING.sub('""', text)):
        depth += 1 if bracket in "[{" else -1
        deepest = max(deepest, depth)
    return deepest


def engine_plies(from_side_a: list[tuple[Lamina, float, float]]) -> list[Ply]:
    """A region's plies as the engine takes them. The setup lists them from side A, each (material, angle in degrees, thickness in
    mm); the engine lists them from the bottom face up, its first ply at z = -h/2 (ADR-0004). In a wall's own axes z points out of
    side A, so side A is the engine's top face: the setup's last ply, on side B, is the engine's first, and the angles are unchanged,
    since the setup and the engine both turn them about that z. Thicknesses go to metres."""
    return [Ply(material=lamina, angle_deg=angle, thickness_m=thickness_mm * MILLIMETRE) for lamina, angle, thickness_mm in reversed(from_side_a)]


def _no_numbers(region: _Region) -> dict:
    return {"thickness_mm": None, "symmetric": None, "balanced": None, "Ex_MPa": None, "Ey_MPa": None, "Gxy_MPa": None, "nu_xy": None,
            "nu_yx": None, "areal_mass_kg_per_m2": None, "areal_mass_missing": f"{region.id}'s plies have a problem"}


def _standing(region: _Region, own: list[str], walls: dict[str, _Wall], problem) -> None:
    """A region's 0 degree direction must lie along each of its walls: its projection on a flat wall at least sin 10 degrees of its
    length. A curved wall has no one normal in the map, and is judged by the solve, point by point."""
    length = math.hypot(*region.zero_degrees)
    if length == 0:
        problem(region.id, f"{region.id}'s zero_degrees is [0, 0, 0], which points nowhere: give the direction of its 0 degree fibres")
        return
    least = math.sin(math.radians(STANDING_DEGREES))
    z = [v / length for v in region.zero_degrees]
    for wall_id in own:
        normal = walls[wall_id].normal
        if normal is None:
            continue
        across = (z[1] * normal[2] - z[2] * normal[1], z[2] * normal[0] - z[0] * normal[2], z[0] * normal[1] - z[1] * normal[0])
        if math.hypot(*across) < least:
            problem(wall_id, f"{_named(walls[wall_id])} is flat and {region.id}'s zero_degrees stands on it, within {STANDING_DEGREES:g} "
                             "degrees of its normal, so it gives the wall no 0 degree fibre direction: give the region a direction "
                             "along the wall, or put the wall in a region of its own")


def _drawn_at(region: _Region, own: list[str], walls: dict[str, _Wall], layup: _Layup, stated: "_Setup", problem) -> None:
    """A drawn surface off the stack's middle (ADR-0169 amendment 15): within the stack, on walls drawn as surfaces, not bonded to
    another wall (a bond's gap is measured from the middles), and solved as a static, frequency or buckling analysis on shells."""
    if region.drawn_at == "middle":
        return
    if stated.analysis == "progressive":
        problem(region.id, f"{region.id} is drawn_at {_drawn_words(region.drawn_at)}, and a progressive failure analysis follows plies about "
                           "their middle only for now: draw it at its middle, or solve it as a static analysis")
    thickness = layup.answer["thickness_mm"]
    if not isinstance(region.drawn_at, str) and not 0 <= region.drawn_at <= thickness:
        problem(region.id, f"{region.id}'s drawn surface lies {region.drawn_at:g} mm from side A, and its stack is {thickness:g} mm thick: "
                           "from_side_a_mm is from 0 (side A's face) to the stack's thickness (side B's face)")
    solid = [wall_id for wall_id in own if walls[wall_id].drawn_as == "solid"]
    if solid:
        problem(region.id, f"{region.id} is drawn_at {_drawn_words(region.drawn_at)}, but {_and(solid)} {'is' if len(solid) == 1 else 'are'} drawn "
                           "solid, whose plies lie where the drawing has them: drawn_at is for walls drawn as surfaces")
    forced = [load.id for load in stated.loads if load.kind in ("edge force", "point force", "edge moment")]
    if stated.elements == "solid" and forced:
        problem(region.id, f"{region.id} is drawn_at {_drawn_words(region.drawn_at)}, and solid plies spread {_and(forced)} through the "
                           "thickness, where shells put it on the drawn surface: solve the part as shells")
    bonded = sorted({w for c in stated.connections for w in (c.base, c.on)} & set(own))
    if bonded:
        problem(region.id, f"{region.id} is drawn_at {_drawn_words(region.drawn_at)}, and {_and(bonded)} {'is' if len(bonded) == 1 else 'are'} "
                           "bonded to another wall, whose gap is measured from the walls' middles: draw a bonded wall at its middle for now")


def _drawn_words(drawn_at: str | float) -> str:
    return drawn_at.replace("_", " ") if isinstance(drawn_at, str) else f"{drawn_at:g} mm from side A"


def _agrees(region: _Region, own: list[str], walls: dict[str, _Wall], layup: _Layup, problem) -> None:
    """A wall drawn solid has its thickness in the file: its layup must have it too, within `THICKNESS_SHARE`, everywhere."""
    thickness = layup.answer["thickness_mm"]
    for wall_id in own:
        wall = walls[wall_id]
        if wall.drawn_as != "solid" or wall.thickness_range_mm is None:
            continue
        low, high = wall.thickness_range_mm
        if wall.thickness_mm is not None:
            if not _same_thickness(wall.thickness_mm, thickness):
                problem(wall_id, f"{_named(wall)} is drawn {wall.thickness_mm:.6g} mm thick, and {region.id}'s layup is {thickness:.6g} mm "
                                 f"thick: a layup agrees with a wall drawn solid within {100 * THICKNESS_SHARE:g} % of its thickness")
        elif not (_same_thickness(low, thickness) and _same_thickness(high, thickness)):
            problem(wall_id, f"{_named(wall)} tapers from {low:.6g} to {high:.6g} mm thick as drawn, and {region.id}'s layup is "
                             f"{thickness:.6g} mm thick throughout: a layup agrees with a wall drawn solid within "
                             f"{100 * THICKNESS_SHARE:g} % of its thickness, and a region states no ply drops yet")


def _same_thickness(drawn: float, layup: float) -> bool:
    return abs(drawn - layup) <= THICKNESS_SHARE * max(drawn, layup) + SIZE_TOLERANCE_MM


# ------------------------------------------------------------------------------------------------------------- supports and loads

def _pieces(pieces: list[_Piece], walls: dict[str, _Wall], problem) -> dict[str, _Piece]:
    """The pieces whose wall, edge or hole the map holds, by id; the others are problems. A box that comes nowhere near its edge or hole
    (farther from the edge's middle than half its length, from the hole's centre than half its span) is one too; whether the box takes
    any of it the solve judges on the file's own curves."""
    found: dict[str, _Piece] = {}
    for piece in pieces:
        wall = walls.get(piece.wall)
        if wall is None:
            problem(piece.id, f"{piece.id} is on {piece.wall}, which is not a wall of the part map")
            continue
        if piece.area:
            _area_box(piece, wall, problem)
            found[piece.id] = piece
            continue
        if piece.edge is not None:
            if piece.edge not in wall.edges:
                problem(piece.id, f"{piece.id} is cut from edge {piece.edge} of {_named(wall)}, which has no such edge: "
                                  + (f"its edges are {_and(list(wall.edges))}" if wall.edges else "it has none"))
                continue
            centre, reach, what = wall.edge_centres.get(piece.edge), wall.edges[piece.edge] / 2, f"edge {piece.edge}"
        else:
            assert piece.hole is not None
            if piece.hole not in wall.holes:
                problem(piece.id, f"{piece.id} is cut from hole {piece.hole} of {_named(wall)}, which has no such hole: "
                                  + (f"its holes are {_and(list(wall.holes))}" if wall.holes else "it has none"))
                continue
            (centre, reach), what = wall.holes[piece.hole], f"hole {piece.hole}"
        if piece.within_mm is not None and centre is not None:
            low, high = piece.within_mm
            gap = math.sqrt(sum(max(lo - c, 0.0, c - hi) ** 2 for c, lo, hi in zip(centre, low, high, strict=True)))
            if gap > reach + POINT_ROUNDING_MM:
                problem(piece.id, f"{piece.id}'s box lies {gap - reach:.4g} mm clear of {what} of {_named(wall)}, so it takes none of it: "
                                  "state a box round the part of it the piece is")
                continue
        found[piece.id] = piece
    return found


def _area_box(piece: _Piece, wall: _Wall, problem) -> None:
    """A piece of a wall's area (ADR-0187 amendment 2): its box must reach the wall, as far as the map tells: a flat wall's plane must pass
    through it, and it must reach the box round its edges (each edge within half its length of its middle). Whether it holds any of the wall's area the
    solve judges on the drawn surface."""
    if piece.within_mm is None:
        return
    low, high = piece.within_mm
    if wall.normal is not None and wall.centre_mm is not None:
        level = sum(n * c for n, c in zip(wall.normal, wall.centre_mm, strict=True))
        corners = [sum(n * (h if n > 0 else lo) for n, lo, h in zip(wall.normal, low, high, strict=True)),
                   sum(n * (lo if n > 0 else h) for n, lo, h in zip(wall.normal, low, high, strict=True))]
        if not min(corners) - SIZE_TOLERANCE_MM <= level <= max(corners) + SIZE_TOLERANCE_MM:
            problem(piece.id, f"{piece.id}'s box lies off the plane of {_named(wall)}, so it holds none of its area: state a box that the "
                              "wall's surface passes through")
            return
    spans = [(centre, wall.edges.get(edge, 0.0) / 2) for edge, centre in wall.edge_centres.items()]  # each edge within half its length
    if spans:
        wall_low = [min(c[k] - reach for c, reach in spans) for k in range(3)]
        wall_high = [max(c[k] + reach for c, reach in spans) for k in range(3)]
        if any(h < wl - SIZE_TOLERANCE_MM or lo > wh + SIZE_TOLERANCE_MM
               for lo, h, wl, wh in zip(low, high, wall_low, wall_high, strict=True)):
            problem(piece.id, f"{piece.id}'s box lies clear of {_named(wall)}, so it holds none of its area: state a box round the part of "
                              "the wall the piece is")


FREE_SAYS = ("No support is stated and the loads balance one another, so the part is held only against moving as a whole, at the "
             "fewest points, where the holds carry no force and change no stress")
FREE_ANALYSES = ("static", "progressive")  # the analyses whose part may be held as a whole alone (part_rigid.ANALYSES)
BALANCE_SHARE = 1e-6  # the loads balance when their total force and moment are within this share of their own size


def _balanced(stated, walls: dict[str, _Wall]) -> bool:
    """Whether a setup's loads balance one another, so a part held nowhere needs only the holds that stop it moving as a whole
    (ADR-0169 amendment 17): a static (or progressive) setup of edge forces, forces at points and edge moments only, with no load cases,
    whose total force is within `BALANCE_SHARE` of the forces' own size and whose total moment about the origin within that share of
    the forces' size times the span of their places plus the moments' own size. An edge force acts at its edges' middle, weighted by
    their lengths, as it is spread evenly along them. A pressure, a weight or any load whose place the map does not give is not summed
    here, so the part needs a support as before."""
    if stated.analysis not in FREE_ANALYSES or not stated.loads or stated.cases:
        return False
    force, moment, places, size, turns = [0.0] * 3, [0.0] * 3, [], 0.0, 0.0
    for load in stated.loads:
        if load.kind == EDGE_MOMENT and load.moment_N_mm is not None:
            moment = [m + v for m, v in zip(moment, load.moment_N_mm, strict=True)]
            turns += math.hypot(*load.moment_N_mm)
            continue
        if load.kind == POINT_FORCE and load.force_N is not None and load.at_mm is not None:
            at = load.at_mm
        elif load.kind == EDGE_FORCE and load.force_N is not None and load.edges:
            lengths = []
            for wall, edge in load.edges:
                if wall not in walls or edge not in walls[wall].edge_centres or edge not in walls[wall].edges:
                    return False
                lengths.append((walls[wall].edges[edge], walls[wall].edge_centres[edge]))
            total = sum(length for length, _ in lengths)
            if total <= 0:
                return False
            at = tuple(sum(length * c[k] for length, c in lengths) / total for k in range(3))
        else:
            return False
        f = load.force_N
        force = [a + b for a, b in zip(force, f, strict=True)]
        moment = [moment[0] + at[1] * f[2] - at[2] * f[1], moment[1] + at[2] * f[0] - at[0] * f[2],
                  moment[2] + at[0] * f[1] - at[1] * f[0]]
        size += math.hypot(*f)
        places.append(at)
    if size == 0.0:
        return False
    span = max((math.dist(a, b) for a in places for b in places), default=0.0)
    return math.hypot(*force) <= BALANCE_SHARE * size and math.hypot(*moment) <= BALANCE_SHARE * (size * max(span, 1.0) + turns)


def _supports(supports: list[_Support], walls: dict[str, _Wall], pieces: dict[str, _Piece], problem) -> None:
    if not supports:
        problem("supports", "The setup holds the part nowhere: state at least one support on an edge")
    held_by: dict[tuple[str, str], str] = {}
    for support in supports:
        if not support.on:
            problem(support.id, f"{support.id} holds no edge: list the edges it holds")
        for pair in _edges(support.id, support.on, walls, pieces, problem):
            if support.holds == SIMPLY_FREE and pair[0] in walls and walls[pair[0]].normal is None:  # ADR-0169 amendment 18
                problem(support.id, f"{support.id} is {SIMPLY_FREE} on {pair[0]}, a curved wall, and is held on flat walls only: an "
                                    "edge along which a wall curves turns as it slides along itself, and the turn this support holds "
                                    "would stop the slide. Simply support it (held along itself too), the curved panel's usual edge")
            if pair[1] in pieces and pieces[pair[1]].area and support.holds in ("simply supported", SIMPLY_FREE, "symmetry"):
                problem(support.id, f"{support.id} is {'a symmetry plane' if support.holds == 'symmetry' else support.holds} on "
                                    f"piece {pair[1]}, a piece of {pair[0]}'s area, and only an edge is held that way: clamp it, pin it or "
                                    "hold it in chosen freedoms")
            if pair in held_by:
                what = f"piece {pair[1]}" if pair[1] in pieces else f"edge {pair[1]} of {pair[0]}"
                problem(support.id, f"{what} is held by both {held_by[pair]} and {support.id}: an edge is held one way")
            else:
                held_by[pair] = support.id


def _loads(loads: list[_Load], walls: dict[str, _Wall], pieces: dict[str, _Piece], thickness_of: dict[str, float], problem,
           mass_of: dict[str, tuple[float | None, str | None]] | None = None, supports: list[_Support] | None = None) -> None:
    if not loads:
        if not any(support.moves_mm for support in supports or []):
            problem("loads", "The setup loads the part nowhere: state at least one load, or a support that moves its edges")
    for load in loads:
        if load.kind in (EDGE_FORCE, POINT_FORCE):
            force = load.force_N
            assert force is not None
            if math.hypot(*force) == 0:
                problem(load.id, f"{load.id}'s force is zero: state it in newtons along x, y and z")
            elif max(abs(v) for v in force) > LARGEST_FORCE_N:
                problem(load.id, f"{load.id}'s force is past {LARGEST_FORCE_N:g} N along an axis, the most a part is loaded with here")
        if load.kind == EDGE_MOMENT:
            moment = load.moment_N_mm
            assert moment is not None
            if math.hypot(*moment) == 0:
                problem(load.id, f"{load.id}'s moment is zero: state it in N mm about x, y and z")
            elif max(abs(v) for v in moment) > LARGEST_MOMENT_N_MM:
                problem(load.id, f"{load.id}'s moment is past {LARGEST_MOMENT_N_MM:g} N mm about an axis, the most a part is loaded with here")
        if load.kind == POINT_FORCE:
            assert load.at_mm is not None
            _on_wall(load.id, f"{load.id}'s point", load.walls[0], load.at_mm, walls, thickness_of, problem)
        elif load.kind in (EDGE_FORCE, EDGE_MOMENT):
            if not load.edges:
                problem(load.id, f"{load.id} acts on no edge: list the edges it is spread over")
            found = _edges(load.id, load.edges, walls, pieces, problem)
            areas = [edge for _, edge in found if edge in pieces and pieces[edge].area]
            if areas:
                problem(load.id, f"{load.id} is spread along edges, and {_and(areas)} {'is a piece' if len(areas) == 1 else 'are pieces'} of a "
                                 "wall's area: name the edges or the pieces of edges it acts on")
                continue
            if found and not any(edge in pieces for _, edge in found) and sum(walls[wall].edges[edge] for wall, edge in found) <= 0:
                problem(load.id, f"{load.id}'s edges have no length to spread its force over")
        elif load.kind == ACCELERATION:
            a = load.acceleration_m_s2
            assert a is not None
            if math.hypot(*a) == 0:
                problem(load.id, f"{load.id}'s acceleration is zero: state it in m/s^2 along x, y and z, gravity as [0, 0, -9.81] where z is up")
            elif max(abs(v) for v in a) > LARGEST_ACCELERATION_M_S2:
                problem(load.id, f"{load.id}'s acceleration is past {LARGEST_ACCELERATION_M_S2:g} m/s^2 along an axis, the most a part is "
                                 "loaded with here")
            if not load.walls:
                problem(load.id, f"{load.id} acts on no wall: list the walls whose mass it accelerates")
            seen_walls: set[str] = set()
            for wall_id in load.walls:
                if wall_id in seen_walls:
                    problem(load.id, f"{load.id} lists {wall_id} twice")
                elif wall_id not in walls:
                    problem(load.id, f"{load.id} acts on {wall_id}, which is not a wall of the part map")
                elif mass_of is not None and wall_id in mass_of and mass_of[wall_id][0] is None:
                    problem(load.id, f"{load.id} needs {wall_id}'s mass, and {mass_of[wall_id][1]}: state the density of its plies")
                seen_walls.add(wall_id)
        else:
            pressure = load.pressure_kPa
            assert pressure is not None
            if pressure <= 0:
                problem(load.id, f"{load.id}'s pressure is {pressure:g} kPa: a pressure is above zero, and pushes from the side "
                                 "pushes_on names, or along the direction acts names; a negative factor in varies turns it")
            elif pressure > LARGEST_PRESSURE_KPA:
                problem(load.id, f"{load.id}'s pressure is past {LARGEST_PRESSURE_KPA:g} kPa, the most a part is loaded with here")
            if not load.walls and not load.pieces:
                problem(load.id, f"{load.id} acts on no wall: list the walls it pushes on")
            seen: set[str] = set()
            for wall_id in load.walls:
                if wall_id in seen:
                    problem(load.id, f"{load.id} lists {wall_id} twice")
                elif wall_id not in walls:
                    problem(load.id, f"{load.id} pushes on {wall_id}, which is not a wall of the part map")
                seen.add(wall_id)
            for piece_id in load.pieces:  # pieces of a wall's area (ADR-0187 amendment 2)
                piece = pieces.get(piece_id)
                if piece_id in seen:
                    problem(load.id, f"{load.id} lists piece {piece_id} twice")
                elif piece is None:
                    problem(load.id, f"{load.id} names piece {piece_id}, which is not a piece the setup states rightly: state it in pieces")
                elif not piece.area:
                    problem(load.id, f"{load.id} pushes on piece {piece_id}, a piece of an edge or a hole: a pressure pushes on walls or on "
                                     "pieces of a wall's area")
                elif piece.wall in load.walls:
                    problem(load.id, f"{load.id} pushes on {piece.wall} and on piece {piece_id} of it both, which would push there twice: "
                                     "name the wall or the piece")
                seen.add(piece_id)
            if load.pieces and load.distribution == "sine":
                problem(load.id, f"{load.id} is a sine over its walls, and a sine is not put on a piece of a wall's area: name whole walls, "
                                 "or make it uniform")
            elif load.distribution == "sine":
                _one_plane(load, walls, problem)
            _varies(load, problem)


def _varies(load: _Load, problem) -> None:
    """A pressure's size along its directions and the direction it acts along (ADR-0169 amendment 12): each direction stated, its line
    two points or more with each place past the one before, its factors not all zero and the largest pressure they make in range; a
    direction it acts along stated; a line and a sine not both."""
    if load.acts is not None and math.hypot(*load.acts) == 0:
        problem(load.id, f"{load.id} acts along [0, 0, 0]: state the direction it acts along, [0, 0, 1] for up where z is up")
    if not load.varies:
        return
    if load.distribution == "sine":
        problem(load.id, f"{load.id} is a sine and varies along a line both: state one way its size varies")
        return
    largest = 1.0
    for k, (along, points) in enumerate(load.varies, start=1):
        what = f"{load.id}'s varies {k}"
        if math.hypot(*along) == 0:
            problem(load.id, f"{what} is along [0, 0, 0]: state the direction its places are measured along, [1, 0, 0] for x")
        if not VARY_POINTS[0] <= len(points) <= VARY_POINTS[1]:
            problem(load.id, f"{what} has {len(points)} points, and a line has from {VARY_POINTS[0]} to {VARY_POINTS[1]}")
            continue
        places = [s for s, _ in points]
        if any(b <= a for a, b in zip(places, places[1:])):
            problem(load.id, f"{what}'s places do not each lie past the one before: list its points with s_mm rising, two a hair apart "
                             "for a step")
        factors = [f for _, f in points]
        if not any(factors):
            problem(load.id, f"{what}'s factors are all zero, which puts no load on: state the pressure's size at its points")
        largest *= max(abs(f) for f in factors)
    if load.pressure_kPa is not None and 0 < load.pressure_kPa and load.pressure_kPa * largest > LARGEST_PRESSURE_KPA:
        problem(load.id, f"{load.id}'s pressure times its largest factor is past {LARGEST_PRESSURE_KPA:g} kPa, the most a part is "
                         "loaded with here")


def _one_plane(load: _Load, walls: dict[str, _Wall], problem) -> None:
    """A sine pressure's walls: flat, drawn at their mid-surface, and in one plane, the surface whose sides the sine falls to nothing on."""
    mapped = [walls[w] for w in dict.fromkeys(load.walls) if w in walls]
    bent = [w.id for w in mapped if w.drawn_as != "mid-surface" or w.normal is None or w.centre_mm is None]
    if bent:
        problem(load.id, f"{load.id}'s sine pressure goes on flat walls drawn at their mid-surface, and {_and(bent)} "
                         f"{'is' if len(bent) == 1 else 'are'} not")
        return
    if not mapped:
        return
    first = mapped[0]
    for wall in mapped[1:]:
        across = [a * b for a, b in zip(first.normal, wall.normal, strict=True)]
        apart = abs(sum((a - c) * n for a, c, n in zip(wall.centre_mm, first.centre_mm, first.normal, strict=True)))
        if (1 - abs(sum(across)) ** 2) ** 0.5 > SAME_PLANE or apart > SAME_PLANE_MM:
            problem(load.id, f"{load.id}'s walls do not lie in one plane ({first.id} and {wall.id}): a sine pressure falls to nothing on the "
                             "sides of one flat surface")
            return


def _refinements(refine: list[_Refine], walls: dict[str, _Wall], pieces: dict[str, _Piece], problem) -> None:
    """Each place the mesh is made finer must be an edge or a hole the map holds, or a piece the setup states rightly, and be named once."""
    seen: dict[tuple, str] = {}
    for item in refine:
        if item.piece is not None:
            if item.piece not in pieces:
                problem(item.id, f"{item.id} names piece {item.piece}, which is not a piece the setup states rightly: state it in pieces")
                continue
            if pieces[item.piece].area:
                problem(item.id, f"{item.id} names piece {item.piece}, a piece of a wall's area, and the mesh is made finer along an edge, a "
                                 "hole or a piece of one")
                continue
            key, what = ("piece", item.piece), f"piece {item.piece}"
        else:
            assert item.wall is not None
            wall = walls.get(item.wall)
            if wall is None:
                problem(item.id, f"{item.id} is on {item.wall}, which is not a wall of the part map")
                continue
            if item.edge is not None and item.edge not in wall.edges:
                problem(item.id, f"{item.id} names edge {item.edge} of {_named(wall)}, which has no such edge: "
                                 + (f"its edges are {_and(list(wall.edges))}" if wall.edges else "it has none"))
                continue
            if item.hole is not None and item.hole not in wall.holes:
                problem(item.id, f"{item.id} names hole {item.hole} of {_named(wall)}, which has no such hole: "
                                 + (f"its holes are {_and(list(wall.holes))}" if wall.holes else "it has none"))
                continue
            key = (item.wall, item.edge, item.hole)
            what = f"edge {item.edge} of {item.wall}" if item.edge is not None else f"hole {item.hole} of {item.wall}"
        if key in seen:
            problem(item.id, f"{what} is made finer by both {seen[key]} and {item.id}: state one size there")
        else:
            seen[key] = item.id


def _probes(probes: list[_Probe], walls: dict[str, _Wall], thickness_of: dict[str, float], problem) -> None:
    for probe in probes:
        _on_wall(probe.id, f"{probe.id}'s point", probe.wall, probe.at_mm, walls, thickness_of, problem)
        thick = thickness_of.get(probe.wall)
        for kind, value in probe.heights:  # a height within the laminate (ADR-0198 amendment 4)
            if kind == "of_thickness" and abs(value) > 0.5 + 1e-9:
                problem(probe.id, f"{probe.id}'s height {value:g} of the thickness lies outside the laminate: a height is from -0.5 (side B's "
                                  "face) to 0.5 (side A's face) of the thickness, 0 the middle")
            elif kind == "mm" and thick is not None and abs(value) > thick / 2 + SIZE_TOLERANCE_MM:
                problem(probe.id, f"{probe.id}'s height {value:g} mm lies outside {probe.wall}'s laminate, {thick:.4g} mm thick: a height is "
                                  f"from {-thick / 2:.4g} mm (side B's face) to {thick / 2:.4g} mm (side A's face), 0 the middle")


def _on_wall(owner: str, what: str, wall_id: str, at_mm: tuple[float, float, float], walls: dict[str, _Wall], thickness_of: dict[str, float],
             problem) -> None:
    """A point stated on a wall (a point force's, a probe's): the wall must be the map's, and a point of a flat wall drawn at its
    mid-surface must lie on its plane, within half the wall's layup thickness, the most a point on the laminate's face is off it. Whether
    it lies inside the wall's outline, and on a curved wall at all, the solve judges on the mesh."""
    if wall_id not in walls:
        problem(owner, f"{owner} is on {wall_id}, which is not a wall of the part map")
        return
    wall = walls[wall_id]
    if wall.drawn_as != "mid-surface" or wall.normal is None or wall.centre_mm is None:
        return
    off = abs(sum((a - c) * n for a, c, n in zip(at_mm, wall.centre_mm, wall.normal, strict=True)))
    allowed = thickness_of.get(wall_id, 0.0) / 2 + SIZE_TOLERANCE_MM + POINT_ROUNDING_MM
    if off > allowed:
        problem(owner, f"{what} ({', '.join(f'{v:.6g}' for v in at_mm)}) mm lies {off:.4g} mm off the plane of {_named(wall)}: a point of "
                       f"a wall lies on its mid-surface, or within half its layup's thickness ({allowed - SIZE_TOLERANCE_MM - POINT_ROUNDING_MM:.4g} mm) of it")


def _edges(owner: str, pairs: list[tuple[str, str]], walls: dict[str, _Wall], pieces: dict[str, _Piece], problem) -> list[tuple[str, str]]:
    """The edges a support or a load lists that the map holds, each once, and the pieces it lists that the setup states rightly, each as
    (its wall, its id); the others are problems."""
    found: list[tuple[str, str]] = []
    for wall_id, edge_id in pairs:
        if wall_id == PIECE:
            piece = pieces.get(edge_id)
            if piece is None:
                problem(owner, f"{owner} names piece {edge_id}, which is not a piece the setup states rightly: state it in pieces")
            elif (piece.wall, piece.id) in found:
                problem(owner, f"{owner} lists piece {edge_id} twice")
            else:
                found.append((piece.wall, piece.id))
        elif (wall_id, edge_id) in found:
            problem(owner, f"{owner} lists edge {edge_id} of {wall_id} twice")
        elif wall_id not in walls:
            problem(owner, f"{owner} names an edge of {wall_id}, which is not a wall of the part map")
        elif edge_id not in walls[wall_id].edges:
            wall = walls[wall_id]
            problem(owner, f"{owner} names edge {edge_id} of {_named(wall)}, which has no such edge: "
                           + (f"its edges are {_and(list(wall.edges))}" if wall.edges else "it has none"))
        else:
            found.append((wall_id, edge_id))
    return found


# ------------------------------------------------------------------------------------------------------------------- solid walls

def _solid(part_map: dict, stated: _Setup, problem) -> None:
    """What walls solved as solid layers do not take yet (ADR-0201): a wall that is not flat, or one that joins another, a moment on
    edges and a simply supported edge. A hold of turns alone is the supports' own problem."""
    for entry in part_map.get("walls") or []:
        ident = entry.get("id")
        if (entry.get("shape") or {}).get("is") != "flat":
            problem(ident, f"{ident} is not flat, and walls are solved as solid layers when flat only for now: solve the part as shells")
        elif entry.get("joins"):
            problem(ident, f"{ident} joins another wall, and solid walls that join need connections a solve does not make yet: solve the "
                           "part as shells")
    for load in stated.loads:
        if load.kind == "edge moment":
            problem(load.id, f"{load.id} is a moment on edges, which a wall solved as solid layers does not take yet: put it on as a "
                             "pair of edge forces, or solve the part as shells")
    for support in stated.supports:
        if support.holds in ("simply supported", SIMPLY_FREE):  # its directions are the wall's normal and the edge's line (ADR-0169
            # amendments 8 and 18)
            problem(support.id, f"{support.id} is {support.holds}, which a wall solved as solid layers does not take yet: hold its "
                                "edges in chosen freedoms, or solve the part as shells")
        if support.holds == "held" and support.freedoms and all(f >= 3 for f in support.freedoms):
            problem(support.id, f"{support.id} holds turns alone, and a solid's nodes do not turn: hold its translations too, or solve "
                                "the part as shells")


# ------------------------------------------------------------------------------------------------------------------- connections

def bonded_gap(base: _Wall, on: _Wall) -> float | None:
    """How far apart two flat walls' planes lie, in mm, measured along the first's normal; None where the map gives either no plane."""
    if base.normal is None or base.centre_mm is None or on.centre_mm is None:
        return None
    return abs(sum((b - a) * n for a, b, n in zip(base.centre_mm, on.centre_mm, base.normal, strict=True)))


def bonded_gap_of(connection: _Connection, thickness_of: dict[str, float]) -> float | None:
    """How far apart a bonded pair's planes should lie, mm: half of each wall's layup thickness, and the adhesive layer's thickness
    where there is one; None where a layup's thickness is not known."""
    if connection.base not in thickness_of or connection.on not in thickness_of:
        return None
    layer = 0.0 if connection.adhesive is None else connection.adhesive.thickness_mm
    return (thickness_of[connection.base] + thickness_of[connection.on]) / 2 + layer


def adhesive_answer(adhesive: Adhesive) -> dict:
    return {"name": adhesive.name, "thickness_mm": adhesive.thickness_mm, "shear_modulus_mpa": adhesive.shear_modulus_mpa,
            "poisson_ratio": adhesive.poisson_ratio, "shear_strength_mpa": adhesive.shear_strength_mpa,
            "peel_strength_mpa": adhesive.peel_strength_mpa}


def _connections_answer(stated: _Setup, walls: dict[str, _Wall], thickness_of: dict[str, float]) -> list[dict]:
    """Each bonded pair as the check read it: its `id`, `name`, `is`, `walls` (bonded to, bonded on), `gap_mm`, how far apart their
    planes lie as drawn, and `bonded_gap_mm`, half their layups' thicknesses, where both are known (null otherwise)."""
    answer = []
    for c in stated.connections:
        known = c.base in walls and c.on in walls and walls[c.base].drawn_as != "solid" and walls[c.on].drawn_as != "solid"
        gap = bonded_gap(walls[c.base], walls[c.on]) if known else None
        should = bonded_gap_of(c, thickness_of)
        layer = {} if c.adhesive is None else {"adhesive": adhesive_answer(c.adhesive)}
        answer.append({"id": c.id, "name": c.name, "is": c.kind, "walls": [c.base, c.on], "gap_mm": gap, "bonded_gap_mm": should, **layer})
    return answer


def _connections(stated: _Setup, walls: dict[str, _Wall], thickness_of: dict[str, float], problem) -> None:
    """Each bonded pair as the solve ties it (ADR-0204): two walls of the map, drawn as surfaces, flat and parallel, their planes half
    their layups' thicknesses apart and the adhesive layer's where there is one (`BONDED_GAP_SHARE`); the wall bonded on bonded on once, bonding nothing on itself and held by no
    support, since its nodes move with the wall under it; and the walls solved as shells."""
    if not stated.connections:
        return
    if stated.elements == "solid":
        problem("connections", "Bonded walls are solved as shells only for now: solve the part as shells")
    bonded_on: dict[str, str] = {}
    for connection in stated.connections:
        ident, pair = connection.id, (connection.base, connection.on)
        if connection.base == connection.on:
            problem(ident, f"{ident} bonds {connection.base} on itself: name the wall bonded to, then the wall bonded on it")
            continue
        missing = [w for w in pair if w not in walls]
        for wall_id in missing:
            problem(ident, f"{ident} names {wall_id}, which is not a wall of the part map")
        if missing:
            continue
        base, on = walls[connection.base], walls[connection.on]
        if connection.on in bonded_on:
            problem(ident, f"{on.id} is bonded on in both {bonded_on[on.id]} and {ident}: a wall is bonded on one wall")
        bonded_on.setdefault(on.id, ident)
        if any(walls[w].drawn_as == "solid" for w in pair):
            problem(ident, f"{ident} bonds walls drawn as solids: bonded walls are drawn at their mid-surfaces")
            continue
        if base.normal is None or on.normal is None:
            curved = base if base.normal is None else on
            problem(ident, f"{_named(curved)} is not flat, and walls are bonded when flat only for now")
            continue
        apart = math.degrees(math.acos(min(1.0, abs(sum(a * b for a, b in zip(base.normal, on.normal, strict=True))))))
        if apart > PARALLEL_DEGREES:
            problem(ident, f"{on.id} lies at {apart:.3g} degrees to {base.id}, and walls bonded face to face are parallel")
            continue
        gap, should = bonded_gap(base, on), bonded_gap_of(connection, thickness_of)
        if gap is None or should is None:
            continue
        if abs(gap - should) > BONDED_GAP_SHARE * should + POINT_ROUNDING_MM:
            layer = "" if connection.adhesive is None else f" and the adhesive's {connection.adhesive.thickness_mm:.4g} mm"
            problem(ident, f"{on.id}'s mid-surface lies {gap:.4g} mm from {base.id}'s, and walls bonded face to face lie half their "
                           f"layups' thicknesses apart{' and the adhesive layer between' if layer else ''}, {should:.4g} mm "
                           f"({thickness_of[connection.base]:.4g} and {thickness_of[connection.on]:.4g} mm thick{layer}): draw each "
                           "wall at its mid-surface, or change the layups")
    for connection in stated.connections:
        if connection.base in bonded_on:
            problem(connection.id, f"{connection.base} is itself bonded on in {bonded_on[connection.base]}: a wall bonded on bonds nothing "
                                   "on itself for now; bond both on the wall under them")
    for support in stated.supports:
        held_on = sorted({wall for wall, _ in support.on if wall in bonded_on})
        if held_on:
            problem(support.id, f"{support.id} holds {held_on[0]}, which is bonded on in {bonded_on[held_on[0]]} and moves with the wall "
                                "under it: hold the wall it is bonded to instead")


# ------------------------------------------------------------------------------------------------------------ natural frequencies

def _frequencies(stated: _Setup, region_of: dict[str, str], mass_of: dict[str, tuple[float | None, str | None]], problem) -> None:
    """What a frequencies analysis needs and does not take yet (ADR-0202): every wall's mass, the walls as shells, no load, no
    support that moves, no probe and no path. Its supports hold the part as they would under loads."""
    for wall, (mass, missing) in mass_of.items():
        if mass is None:
            problem(wall, f"{wall}'s mass is not known, and a part's natural frequencies come from its mass: {missing}")
    if stated.elements == "solid":
        problem("elements", "Natural frequencies are found with the walls as shells only for now: solve the part as shells")
    for load in stated.loads:
        problem(load.id, f"{load.id} is a load, and a part's natural frequencies are found with no load on it (a load that stiffens "
                         "the part is not taken yet): take the loads out of a frequencies setup")
    for support in stated.supports:
        if support.moves_mm:
            problem(support.id, f"{support.id} moves its edges, and a part's natural frequencies are found with its supports held still: "
                                "take moves_mm out of a frequencies setup")
    if stated.probes or stated.paths:
        problem("probes" if stated.probes else "paths", "A frequencies analysis reads no probes or paths yet: each mode states where it "
                                                         "moves most; take them out of a frequencies setup")


# ---------------------------------------------------------------------------------------------------------------- the criterion

def _criterion(criterion: str, regions: list[_Region], layups: dict[str, _Layup | None], problem, notes: list[dict],
               f12_star: float | None = None) -> None:
    """The criterion must be one the engine can work for these plies (`failure.check_criterion`): Tsai-Wu needs an interaction term
    f12*, the setup's `f12_star` (ADR-0198 amendment 3), and maximum strain each ply's strain limits, which a setup has no place for
    yet. The others need each ply's strengths: a region
    whose plies' material states none is solved all the same, its walls given displacements and no strength ratio, and a note says so
    (ADR-0168 amendment 2)."""
    word = CRITERION_WORDS[criterion]
    if criterion == "tsai_wu" and f12_star is None:
        problem("criterion", TSAI_WU_NEEDS)
        return
    refused_by_strain = False
    for region in regions:
        layup = layups.get(region.id)
        if layup is None:
            continue
        try:
            if layup.rated_plies:  # a stack of core alone has no ply to rate
                check_criterion(layup.rated_plies, criterion, f12_star)
        except ValueError:
            if criterion == "max_strain":
                refused_by_strain = True
                continue
            lacking = sorted({_material_words(m) for m in layup.rated_materials if m.lamina.strengths is None})
            notes.append({"where": region.id, "says": f"{region.id}: {_and(lacking) or 'a ply'} {'states' if len(lacking) <= 1 else 'state'} no "
                                                      f"strengths, so {word} gives its plies no strength ratio: the solve gives "
                                                      f"{_its_walls(region)} displacements and no strength ratio"})
    if refused_by_strain:
        problem("criterion", "Maximum strain needs each ply's strain limits, which the library does not state, and a setup has no place "
                             "yet to take them from the strengths: choose max-stress or tsai-hill")


CUT_READS_HIGH = "a break that runs along the cut would read too strong"
SYMMETRY_FREEDOMS = tuple(held_freedoms({"holds": "symmetry", "normal": axis}) for axis in AXES)


def cut_by(support: _Support) -> str | None:
    """What makes a support a cut through a symmetric part, in words, or None where it is none: a symmetry plane, or the same thing
    under another name, an edge held still in exactly the freedoms a symmetry plane holds."""
    if support.holds == "symmetry":
        return "is a symmetry plane"
    if support.holds == "held" and support.moves_mm is None and tuple(sorted(support.freedoms)) in SYMMETRY_FREEDOMS:
        return f"holds its edges in {_and([FREEDOMS[f] for f in sorted(support.freedoms)])}, as a symmetry plane does"
    return None


def _progressive(stated: _Setup, layups: dict[str, _Layup | None], problem) -> None:
    """What a progressive failure analysis needs (ADR-0205): the walls as shells, every ply's strengths (a ply fails by them), and
    what it raises: the loads, or with no load the moves of the supports that move (amendment 3: the crack band alone follows a
    part pulled by its supports, since only a softening ply carries on past its strength at a held move)."""
    if stated.elements == "solid":
        problem("elements", "Plies are followed to failure with the walls as shells only for now: solve the part as shells")
    for region in stated.regions:
        layup = layups.get(region.id)
        if layup is None:
            continue
        if any(layup.cores):
            problem(region.id, f"{region.id} has a sandwich core layer, and a progressive failure analysis follows plies only for now: "
                               "solve it as a static analysis, which checks the core's shear")
            continue
        lacking = sorted({_material_words(m) for m in layup.materials if m.lamina.strengths is None})
        if lacking:
            problem(region.id, f"{_and(lacking)} {'states' if len(lacking) == 1 else 'state'} no strengths, and a progressive failure "
                               "analysis fails each ply by its strengths: state them (strengths_MPa) or choose a material that has them")
    moved = [support for support in stated.supports if support.moves_mm]
    if moved and stated.loads:
        problem("loads", "A progressive failure analysis raises the loads, or the moves of the supports that move, not both together: "
                         "take the loads out to pull the part by its supports, or moves_mm out to raise the loads")
    elif moved and stated.law != "crack band":
        problem(moved[0].id, f"{moved[0].id} moves its edges, and a part pulled to failure by a moving support is followed with its "
                             "plies softened by their fracture energies: state \"law\": \"crack band\", and fracture_energies for a "
                             "material the library has none for")
    elif not moved and not stated.loads:
        problem("loads", "A progressive failure analysis raises the loads until the part fails, or the moves of a support that moves "
                         "its edges: state at least one load, or moves_mm on a support")
    used = {ply.material for region in stated.regions for ply in region.plies}
    if stated.law == "crack band":  # each ply softens by its own material's energies: the setup's, else the library's published ones
        for support in stated.supports:
            if plane := cut_by(support):  # a break along the cut would take twice its energy (ADR-0205 amendment 9)
                problem(support.id, f"{support.id} {plane}, and a breaking load by fracture energies is not answered on part of a "
                                    f"symmetric part yet: {CUT_READS_HIGH}. Model the whole part")
        lacking = sorted({ply.material for region in stated.regions for ply in region.plies if not ply.core
                          and ply.material not in stated.fracture and ply.material.split("/")[0] not in stated.fracture
                          and ply.material.split("/")[0] not in PUBLISHED_ENERGIES})
        if lacking:
            problem("fracture_energies", f"The crack band softens each ply by its fracture energies, and none are known for {_and(lacking)}: "
                                         "state its four fracture energies (fibre tension, fibre compression, matrix mode one and matrix "
                                         "mode two)" + ("" if moved else ", or follow the plies by the ply discount, which needs none"))
    for material in sorted(set(stated.fracture) - used):
        problem("fracture_energies", f"The setup states fracture energies for {material}, which no ply is made of: state them for a "
                                     "material of the plies")


# ------------------------------------------------------------------------------------------------------------------------- mass

def _mass_missing(walls: list[dict], regions: list[_Region], layups: dict[str, _Layup | None]) -> str | None:
    """Why the walls' mass together is not known, or None when it is."""
    reasons = []
    unset = [wall["id"] for wall in walls if wall["region"] is None]
    if unset:
        reasons.append(f"{_and(unset)} {'has' if len(unset) == 1 else 'have'} no layup yet")
    used = {wall["region"] for wall in walls if wall["region"] is not None}
    for region in regions:
        if region.id not in used:
            continue
        layup = layups.get(region.id)
        if layup is None:
            reasons.append(f"{region.id}'s plies have a problem")
        elif layup.areal_mass_kg_m2 is None:
            reasons.append(f"for {region.id}, {layup.answer['areal_mass_missing']}")
    if not walls:
        reasons.append("the part map holds no wall")
    return None if not reasons else "The walls' mass is not known: " + "; ".join(reasons)


# ---------------------------------------------------------------------------------------------------------------------- the library

def _own_materials(materials: list[_Material], problem) -> dict[str, LibraryMaterial | str]:
    """The setup's own materials as the engine's plies (`own_material`), each id's material or, when its constants make no ply, the
    sentence that says why, which is also a problem of the material's own."""
    own: dict[str, LibraryMaterial | str] = {}
    for material in materials:
        made = own_material(material)
        if isinstance(made, str):
            problem(material.id, f"{material.id} ({material.name}): {made}")
        own[material.id] = made
    return own


def own_material(material: _Material) -> LibraryMaterial | str:
    """A material of the setup's own as the library's ply materials are made (`library.LibraryMaterial`): its lamina from the stated
    constants in SI, its strengths when stated, no ply thickness of its own (each ply states one), and the source as its citation; or
    the sentence saying why its constants make no ply."""
    reasons = [f"{key} is {value:g} MPa, and a modulus is above zero" for key, value in
               (("E1", material.E1_MPa), ("E2", material.E2_MPa), ("G12", material.G12_MPa), ("G13", material.G13_MPa),
                ("G23", material.G23_MPa)) if value is not None and not value > 0]
    if material.strengths_MPa is not None:
        reasons += [f"{key} is {value:g} MPa, and a strength is above zero, stated as a positive number"
                    for key, value in material.strengths_MPa.items() if not value > 0]
    if material.density_kg_m3 is not None and not material.density_kg_m3 > 0:
        reasons.append(f"its density is {material.density_kg_m3:g} kg/m^3, and a density is above zero")
    if not reasons and material.nu12 ** 2 >= material.E1_MPa / material.E2_MPa:
        reasons.append(f"nu12 = {material.nu12:g} with E1 = {material.E1_MPa:g} MPa and E2 = {material.E2_MPa:g} MPa gives no ply: "
                       "nu12 squared is below E1 / E2")
    if reasons:
        return "; ".join(reasons)
    strengths = None if material.strengths_MPa is None else Strengths(
        F1t=material.strengths_MPa["F1t"] * MEGAPASCAL, F1c=material.strengths_MPa["F1c"] * MEGAPASCAL,
        F2t=material.strengths_MPa["F2t"] * MEGAPASCAL, F2c=material.strengths_MPa["F2c"] * MEGAPASCAL,
        F6=material.strengths_MPa["F6"] * MEGAPASCAL)
    lamina = Lamina(E1=material.E1_MPa * MEGAPASCAL, E2=material.E2_MPa * MEGAPASCAL, G12=material.G12_MPa * MEGAPASCAL,
                    nu12=material.nu12, strengths=strengths)
    return LibraryMaterial(material_id=material.id, name=material.name, dataset_id=OWN_DATASET, dataset="stated in the setup",
                           record_revision=None, rights="stated by the engineer", citation=material.source or "stated in the setup",
                           lamina=lamina, ply_thickness_m=None, values=(), not_provided=(), density_kg_per_m3=material.density_kg_m3)


class _Library:
    """The engine's library, asked once per material and dataset in a check, and the setup's own materials (`own`: each id's
    material, or a sentence saying why its constants make no ply)."""

    def __init__(self, own: dict[str, LibraryMaterial | str] | None = None, own_cores: set[str] | None = None) -> None:
        self.own = own or {}
        self.own_cores = own_cores or set()  # the setup's own materials that are cores (ADR-0169 amendment 14)
        self.found: dict[tuple[str, str | None], LibraryMaterial | str] = {}
        self.datasets = list_datasets()

    def material(self, material_id: str, dataset_id: str | None) -> LibraryMaterial | str:
        """The library's ply material, or a sentence saying why it is none: the library holds no such material or dataset, it is a
        sandwich core, or the library cannot make a ply of it (its own words). An id of the form M1 is a material of the setup's own."""
        if MATERIAL_ID.fullmatch(material_id):
            if dataset_id is not None:
                return f"{material_id} is a material of the setup's own, which has no dataset: name no dataset with it"
            if material_id not in self.own:
                listed = sorted(self.own, key=lambda ident: int(ident[1:]))
                return (f"{material_id} is not a material of the setup's own; " +
                        (f"its materials are {_and(listed)}" if listed else "the setup states none: state it in materials"))
            found = self.own[material_id]
            if material_id in self.own_cores:
                return f"{material_id} is a core: state it as a core layer, {{\"core\": \"{material_id}\", \"thickness_mm\": ...}}"
            return f"{material_id} cannot be a ply: {found}" if isinstance(found, str) else found
        key = (material_id, dataset_id)
        if key not in self.found:
            self.found[key] = self._material(material_id, dataset_id)
        return self.found[key]

    def _material(self, material_id: str, dataset_id: str | None) -> LibraryMaterial | str:
        own = [d["dataset_id"] for d in self.datasets if d["material_id"] == material_id]
        if not own:
            plies = sorted({d["material_id"] for d in self.datasets if d["elastic_inputs"]})
            return f"{material_id} is not a material of the library; its ply materials are {', '.join(plies)}"
        if dataset_id is not None and dataset_id not in own:
            return f"{material_id} has no dataset {dataset_id} in the library; its datasets are {', '.join(own)}"
        if find_dataset(material_id, dataset_id).get("family") == CORE_FAMILY:
            return f"{material_id} is a sandwich core: state it as a core layer, {{\"core\": \"{material_id}\", \"thickness_mm\": ...}}"
        try:
            return library_material(material_id, dataset_id)
        except ValueError as exc:  # the library's own words: what the dataset lacks
            return f"the library cannot make a ply of {material_id}: {exc}"


    def core(self, core_id: str) -> LibraryMaterial | str:
        """A core layer's material (ADR-0169 amendment 14): the setup's own core, or the library's (`core_material`); or a sentence
        saying why it is none."""
        if MATERIAL_ID.fullmatch(core_id):
            if core_id not in self.own:
                return f"{core_id} is not a material of the setup's own: state it in materials, with \"is\": \"core\""
            if core_id not in self.own_cores:
                return f"{core_id} is a ply material, not a core: state a core with \"is\": \"core\", or the ply as a ply"
            found = self.own[core_id]
            return f"{core_id} cannot be a core: {found}" if isinstance(found, str) else found
        key = (core_id, CORE_FAMILY)
        if key not in self.found:
            self.found[key] = core_material(core_id)
        return self.found[key]


def core_material(core_id: str) -> LibraryMaterial | str:
    """The library's sandwich core as a layer's material (ADR-0169 amendment 14), as the wing's model takes it: its compression
    modulus in every direction, its shear modulus in every plane, every Poisson ratio zero, its density; or why it is none."""
    try:
        record = find_dataset(core_id, None)
    except ValueError:
        return f"{core_id} is not a material of the library"
    if record.get("family") != CORE_FAMILY:
        return f"{core_id} is a ply material, not a sandwich core: state it as a ply"
    try:
        core = library_core(core_id)
    except ValueError as exc:
        return (f"the library cannot make a core layer of {core_id}: {exc}; state its values as a core of the setup's own "
                "(\"is\": \"core\")")
    lamina = Lamina(E1=core.modulus_Pa, E2=core.modulus_Pa, G12=core.shear_modulus_Pa, nu12=0.0)
    return LibraryMaterial(material_id=core.material_id, name=core.name, dataset_id=core.dataset_id, dataset=core.dataset_id,
                           record_revision=None, rights=core.rights, citation=core.citation, lamina=lamina, ply_thickness_m=None,
                           values=core.values, not_provided=(), density_kg_per_m3=core.density_kg_m3)


def _material_words(material: LibraryMaterial) -> str:
    if material.dataset_id == OWN_DATASET:
        return f"{material.material_id} ({material.name})"
    return f"{material.material_id} ({material.dataset})"


def _its_walls(region: _Region) -> str:
    return f"{'its wall' if len(region.walls) == 1 else 'its walls'} {_and(region.walls)}"


# ---------------------------------------------------------------------------------------------------------------- reading the map

def _read_map(part_map) -> tuple[dict[str, _Wall], list[_Body]]:
    """The walls and bodies of a part map, refused unless each value this check reads is of its kind (see the module). The map's other
    keys are not read, so a later field the map gains does not stop it."""
    if not isinstance(part_map, dict):
        raise PartSetupRefused("The part map is not an object")
    if part_map.get("schema") != MAP_SCHEMA:
        raise PartSetupRefused(f"This is not a part map this check reads: its schema is not {MAP_SCHEMA}")
    walls: dict[str, _Wall] = {}
    for n, entry in enumerate(_list(part_map.get("walls"), "The part map's walls", MOST_WALLS), start=1):
        what = f"The part map's wall {n}"
        if not isinstance(entry, dict):
            raise PartSetupRefused(f"{what} is not an object")
        ident = _id(entry.get("id"), _WALL_ID, f"{what}'s id", "W1")
        if ident in walls:
            raise PartSetupRefused(f"The part map holds two walls {ident}")
        what = f"The part map's wall {ident}"
        drawn_as = entry.get("drawn_as")
        if drawn_as not in ("solid", "mid-surface"):
            raise PartSetupRefused(f"{what} is drawn_as neither solid nor mid-surface")
        area = _number(entry.get("area_mm2"), f"{what}'s area_mm2")
        if area < 0:
            raise PartSetupRefused(f"{what}'s area_mm2 is below zero")
        normal = entry.get("normal")
        if normal is not None:
            normal = _vector(normal, f"{what}'s normal")
            if abs(math.hypot(*normal) - 1) > UNIT_LENGTH:
                raise PartSetupRefused(f"{what}'s normal is not a unit vector")
        centre = entry.get("centre_mm")
        centre = None if centre is None else _vector(centre, f"{what}'s centre_mm")
        thickness, spread = _drawn_thickness(entry, drawn_as, what)
        edges: dict[str, float] = {}
        edge_centres: dict[str, tuple[float, float, float]] = {}
        for k, edge in enumerate(_list(entry.get("edges"), f"{what}'s edges", MOST_EDGES), start=1):
            if not isinstance(edge, dict):
                raise PartSetupRefused(f"{what}'s edge {k} is not an object")
            edge_id = _id(edge.get("id"), _EDGE_ID, f"{what}'s edge {k}'s id", "E1")
            if edge_id in edges:
                raise PartSetupRefused(f"{what} has two edges {edge_id}")
            length = _number(edge.get("length_mm"), f"{what}'s edge {edge_id}'s length_mm")
            if length < 0:
                raise PartSetupRefused(f"{what}'s edge {edge_id}'s length_mm is below zero")
            edges[edge_id] = length
            if edge.get("centre_mm") is not None:
                edge_centres[edge_id] = _vector(edge["centre_mm"], f"{what}'s edge {edge_id}'s centre_mm")
        holes: dict[str, tuple[tuple[float, float, float] | None, float]] = {}
        for k, hole in enumerate(_list(entry.get("holes") or [], f"{what}'s holes", MOST_HOLES), start=1):
            if not isinstance(hole, dict):
                raise PartSetupRefused(f"{what}'s hole {k} is not an object")
            hole_id = _id(hole.get("id"), _HOLE_ID, f"{what}'s hole {k}'s id", "H1")
            if hole_id in holes:
                raise PartSetupRefused(f"{what} has two holes {hole_id}")
            spans = [hole["diameter_mm"]] if hole.get("diameter_mm") is not None else hole.get("size_mm") or []
            spans = [_number(v, f"{what}'s hole {hole_id}'s size") for v in (spans if isinstance(spans, list) else [spans])]
            hole_centre = None if hole.get("centre_mm") is None else _vector(hole["centre_mm"], f"{what}'s hole {hole_id}'s centre_mm")
            holes[hole_id] = (hole_centre, max(spans, default=0.0) / 2)
        walls[ident] = _Wall(id=ident, name=_name(entry.get("name"), f"{what}'s name"), drawn_as=drawn_as, area_mm2=area,
                             normal=normal, centre_mm=centre, thickness_mm=thickness, thickness_range_mm=spread, edges=edges,
                             edge_centres=edge_centres, holes=holes)
    bodies: list[_Body] = []
    for n, entry in enumerate(_list(part_map.get("bodies"), "The part map's bodies", MOST_BODIES), start=1):
        what = f"The part map's body {n}"
        if not isinstance(entry, dict):
            raise PartSetupRefused(f"{what} is not an object")
        ident = _id(entry.get("id"), _BODY_ID, f"{what}'s id", "B1")
        if any(body.id == ident for body in bodies):
            raise PartSetupRefused(f"The part map holds two bodies {ident}")
        if entry.get("is") not in _BODY_KINDS:
            raise PartSetupRefused(f"The part map's body {ident} is none of {', '.join(_BODY_KINDS)}")
        not_read = _list(entry.get("faces_not_read"), f"The part map's body {ident}'s faces_not_read", MOST_WALLS)
        bodies.append(_Body(id=ident, name=_name(entry.get("name"), f"The part map's body {ident}'s name"), kind=entry["is"],
                            faces_not_read=len(not_read)))
    return walls, bodies


def _drawn_thickness(entry: dict, drawn_as: str, what: str) -> tuple[float | None, tuple[float, float] | None]:
    """A solid wall's one thickness (None when it tapers) and its range; a surface has neither."""
    if drawn_as == "mid-surface":
        if entry.get("thickness_mm") is not None:
            raise PartSetupRefused(f"{what} is drawn at its mid-surface, and states a thickness all the same")
        return None, None
    spread = entry.get("thickness_range_mm")
    if not isinstance(spread, list) or len(spread) != 2:
        raise PartSetupRefused(f"{what} is drawn solid and its thickness_range_mm is not two numbers")
    low, high = (_number(v, f"{what}'s thickness_range_mm") for v in spread)
    if not 0 < low <= high:
        raise PartSetupRefused(f"{what}'s thickness_range_mm is not a thinnest above zero and a thickest")
    constant = entry.get("constant_thickness")
    if not isinstance(constant, bool):
        raise PartSetupRefused(f"{what} is drawn solid and its constant_thickness is neither true nor false")
    if not constant:
        if entry.get("thickness_mm") is not None:
            raise PartSetupRefused(f"{what} tapers, and states one thickness all the same")
        return None, (low, high)
    thickness = _number(entry.get("thickness_mm"), f"{what}'s thickness_mm")
    if thickness <= 0:
        raise PartSetupRefused(f"{what}'s thickness_mm is not above zero")
    return thickness, (low, high)


# -------------------------------------------------------------------------------------------------------------- reading the setup

def _read_setup(setup) -> _Setup:
    """The setup, refused unless it is one (see the module)."""
    top = _object(setup, "The setup", ("schema", "regions", "supports", "loads"), ("criterion", "probes", "materials", "pieces", "refine", "paths",
                                                                                 "elements", "analysis", "modes", "f12_star", "connections",
                                                                                 "fracture_energies", "law", "patterns", "cases"))
    if top["schema"] != SCHEMA:
        raise PartSetupRefused(f"This is not a part setup this check reads: its schema is not {SCHEMA}")
    regions = [_read_region(entry, n) for n, entry in enumerate(_list(top["regions"], "The setup's regions", MOST_REGIONS), start=1)]
    supports = [_read_support(entry, n) for n, entry in enumerate(_list(top["supports"], "The setup's supports", MOST_SUPPORTS), start=1)]
    loads = [_read_load(entry, n) for n, entry in enumerate(_list(top["loads"], "The setup's loads", MOST_LOADS), start=1)]
    probes = [_read_probe(entry, n) for n, entry in enumerate(_list(top.get("probes", []), "The setup's probes", MOST_PROBES), start=1)]
    materials = [read_material(entry, n) for n, entry in
                 enumerate(_list(top.get("materials", []), "The setup's materials", MOST_MATERIALS), start=1)]
    pieces = [read_piece(entry, n) for n, entry in enumerate(_list(top.get("pieces", []), "The setup's pieces", MOST_PIECES), start=1)]
    refine = [read_refine(entry, n) for n, entry in enumerate(_list(top.get("refine", []), "The setup's refine", MOST_REFINED), start=1)]
    paths = [read_path(entry, n) for n, entry in enumerate(_list(top.get("paths", []), "The setup's paths", MOST_PATHS), start=1)]
    connections = [read_connection(entry, n) for n, entry in
                   enumerate(_list(top.get("connections", []), "The setup's connections", MOST_CONNECTIONS), start=1)]
    patterns = [read_pattern(entry, n) for n, entry in enumerate(_list(top.get("patterns", []), "The setup's patterns", MOST_PATTERNS), start=1)]
    cases = [read_case(entry, n) for n, entry in enumerate(_list(top.get("cases", []), "The setup's cases", MOST_LOAD_CASES), start=1)]
    for kind, items in (("regions", regions), ("supports", supports), ("loads", loads), ("probes", probes), ("materials", materials),
                        ("pieces", pieces), ("refine", refine), ("paths", paths), ("connections", connections), ("patterns", patterns),
                        ("cases", cases)):
        ids = [item.id for item in items]
        twice = sorted({ident for ident in ids if ids.count(ident) > 1})
        if twice:
            raise PartSetupRefused(f"The setup's {kind} use the id {twice[0]} twice: each has its own")
    criterion = None
    if "criterion" in top:
        word = top["criterion"]
        known = {name.replace("_", "-"): name for name in CRITERIA} | {name: name for name in CRITERIA}
        if not isinstance(word, str) or word not in known:
            raise PartSetupRefused(f"The setup's criterion is one of {', '.join(name.replace('_', '-') for name in CRITERIA)}")
        criterion = known[word]
    elements = top.get("elements", ELEMENTS[0])
    if elements not in ELEMENTS:
        raise PartSetupRefused(f"The setup's elements is {' or '.join(_quoted(e) for e in ELEMENTS)}")
    analysis = top.get("analysis", ANALYSES[0])
    if analysis not in ANALYSES:
        raise PartSetupRefused(f"The setup's analysis is {' or '.join(_quoted(a) for a in ANALYSES)}")
    modes = top.get("modes", DEFAULT_MODES.get(analysis, 6))
    if "modes" in top and analysis in ("static", "progressive"):
        raise PartSetupRefused("The setup's modes are a frequencies or a buckling analysis's: state \"analysis\": \"frequencies\" or "
                               "\"buckling\" with them")
    if isinstance(modes, bool) or not isinstance(modes, int) or not 1 <= modes <= MOST_MODES:
        raise PartSetupRefused(f"The setup's modes is a whole number from 1 to {MOST_MODES}")
    f12_star = None
    if "f12_star" in top:
        f12_star = _number(top["f12_star"], "The setup's f12_star")
        if not -1.0 < f12_star < 1.0:
            raise PartSetupRefused("The setup's f12_star is a number strictly between -1 and 1: Tsai-Wu's interaction term f12 / "
                                   "sqrt(f11 f22), -0.5 the value most often assumed when none is measured")
        if criterion != "tsai_wu":
            raise PartSetupRefused("The setup's f12_star is Tsai-Wu's interaction term: state \"criterion\": \"tsai-wu\" with it")
    fracture: dict[str, tuple[float, float, float, float]] = {}
    for n, entry in enumerate(_list(top.get("fracture_energies", []), "The setup's fracture_energies", MOST_FRACTURE), start=1):
        material, energies = read_fracture_energies(entry, n)
        if material in fracture:
            raise PartSetupRefused(f"The setup's fracture_energies state {material} twice: once each")
        fracture[material] = energies
    if fracture and analysis != "progressive":
        raise PartSetupRefused("The setup's fracture_energies soften the plies of a progressive failure analysis: state \"analysis\": "
                               "\"progressive\" with them")
    law = read_law(top.get("law"), analysis, bool(fracture))
    return _Setup(regions=regions, supports=supports, loads=loads, criterion=criterion, probes=probes, materials=materials, pieces=pieces, refine=refine,
                  paths=paths, elements=elements, analysis=analysis, modes=modes, f12_star=f12_star, connections=connections,
                  fracture=fracture, law=law, patterns=patterns, cases=cases)


def read_pattern(entry, n: int) -> _Pattern:
    """A load pattern (ADR-0169 amendment 13): {"id": "LP1", "name"?, "loads": ["L1", ...]}, a named group of the setup's loads."""
    ident = _first_id(entry, f"The setup's pattern {n}", _PATTERN_ID, "LP1")
    pattern = _object(entry, ident, ("id", "loads"), ("name",))
    loads = [_id(load, _LOAD_ID, f"{ident}'s load {k}", "L1") for k, load in enumerate(_list(pattern["loads"], f"{ident}'s loads", MOST_LOADS), start=1)]
    return _Pattern(id=ident, name=_name(pattern.get("name"), f"{ident}'s name"), loads=loads)


def read_case(entry, n: int) -> _Case:
    """A load case (ADR-0169 amendment 13): {"id": "LC1", "name"?, "sum": [{"pattern": "LP1", "factor": 1.5}, ...]}, its patterns'
    loads times their factors, summed."""
    ident = _first_id(entry, f"The setup's case {n}", _CASE_ID, "LC1")
    case = _object(entry, ident, ("id", "sum"), ("name",))
    summed = []
    for k, item in enumerate(_list(case["sum"], f"{ident}'s sum", MOST_PATTERNS), start=1):
        item = _object(item, f"{ident}'s sum {k}", ("pattern", "factor"))
        summed.append((_id(item["pattern"], _PATTERN_ID, f"{ident}'s sum {k}'s pattern", "LP1"),
                       _number(item["factor"], f"{ident}'s sum {k}'s factor")))
    return _Case(id=ident, name=_name(case.get("name"), f"{ident}'s name"), sum=summed)


def _load_cases(stated: _Setup, problem) -> None:
    """The setup's load patterns and cases (ADR-0169 amendment 13): each pattern holds loads of the setup, once each; each case sums
    patterns the setup states, once each, by factors not all zero and none past `LARGEST_FACTOR`; with cases every load is in a pattern,
    so that some case puts it on; patterns only with cases; and a static analysis only, for now."""
    if not stated.patterns and not stated.cases:
        return
    if not stated.cases:
        problem("patterns", "The setup's patterns are summed by load cases, and it states none: state its cases, or leave the patterns out")
        return
    if stated.analysis != "static":
        problem("cases", f"Load cases are solved for a static analysis only for now, and this setup's analysis is {stated.analysis}: "
                         "leave the cases out, or solve it as static")
    loads = {load.id for load in stated.loads}
    grouped: set[str] = set()
    for pattern in stated.patterns:
        if not pattern.loads:
            problem(pattern.id, f"{pattern.id} holds no load: list the loads it groups")
        for load in pattern.loads:
            if load not in loads:
                problem(pattern.id, f"{pattern.id} holds {load}, which is not one of the setup's loads")
        twice = sorted({load for load in pattern.loads if pattern.loads.count(load) > 1})
        if twice:
            problem(pattern.id, f"{pattern.id} lists {twice[0]} twice: once is enough, and its factor in a case sets its size")
        grouped |= set(pattern.loads)
    for load in stated.loads:
        if load.id not in grouped:
            problem(load.id, f"{load.id} is in no pattern, so no load case puts it on: put it in a pattern, or leave it out")
    patterns = {pattern.id for pattern in stated.patterns}
    for case in stated.cases:
        named = [pattern for pattern, _ in case.sum]
        if not case.sum:
            problem(case.id, f"{case.id} sums no pattern: list each pattern it puts on, with its factor")
            continue
        for pattern in named:
            if pattern not in patterns:
                problem(case.id, f"{case.id} sums {pattern}, which is not one of the setup's patterns")
        twice = sorted({pattern for pattern in named if named.count(pattern) > 1})
        if twice:
            problem(case.id, f"{case.id} sums {twice[0]} twice: give it one factor")
        if not any(factor for _, factor in case.sum) and not any(s.moves_mm for s in stated.supports):
            problem(case.id, f"{case.id}'s factors are all zero, so it puts no load on")
        if any(abs(factor) > LARGEST_FACTOR for _, factor in case.sum):
            problem(case.id, f"{case.id} has a factor past {LARGEST_FACTOR:g}, the most a case multiplies a pattern by here")


# Fracture energies a library material's plies take where the setup states none, each with its source (J/m^2: fibre tension and
# compression, matrix mode I and mode II), measured on the material itself.
PUBLISHED_ENERGIES = {
    "im7-8552": ((81.5e3, 106.3e3, 277.4, 787.9),
                 "Camanho, Maimí and Dávila (2007), Prediction of size effects in notched laminates using continuum damage mechanics, "
                 "Composites Science and Technology 67, Tables 3 and 5 (G1+, G1-, G2+ and G6 measured on IM7/8552)"),
}
LAWS = ("ply discount", "crack band")  # a progressive analysis's: failed plies dropped at once, or softened by their fracture energies


def read_law(stated, analysis: str, energies: bool) -> str:
    """A progressive analysis's law (ADR-0205 amendment 1): "crack band" where the setup says so or states fracture energies (a
    library material with published ones takes those), else "ply discount"."""
    if stated is None:
        return "crack band" if energies else "ply discount"
    if stated not in LAWS:
        raise PartSetupRefused("The setup's law is \"ply discount\" (a failed ply drops its stiffness at once) or \"crack band\" (it "
                               "softens by its fracture energies)")
    if analysis != "progressive":
        raise PartSetupRefused("The setup's law is a progressive failure analysis's: state \"analysis\": \"progressive\" with it")
    if stated == "ply discount" and energies:
        raise PartSetupRefused("The setup states fracture energies and the ply discount, which does not use them: state \"law\": "
                               "\"crack band\" or leave the energies out")
    return stated


def read_fracture_energies(entry, n: int) -> tuple[str, tuple[float, float, float, float]]:
    """A ply material's fracture energies (ADR-0205 amendment 1): {"material", "fibre_tension_kj_m2", "fibre_compression_kj_m2",
    "matrix_mode_one_kj_m2", "matrix_mode_two_kj_m2"}, each within `FRACTURE_LIMITS_KJ_M2`; answered in J/m^2."""
    what = f"The setup's fracture_energies {n}"
    values = _object(entry, what, ("material",) + FRACTURE_KEYS)
    material = _word(values["material"], f"{what}'s material", WORD_LONGEST)
    least, most = FRACTURE_LIMITS_KJ_M2
    read = []
    for key in FRACTURE_KEYS:
        value = _number(values[key], f"{material}'s {key}")
        if not least <= value <= most:
            raise PartSetupRefused(f"{material}'s {key} is {value:g}: a ply's fracture energy is from {least:g} to {most:g} kJ/m^2")
        read.append(value * 1e3)
    return material, (read[0], read[1], read[2], read[3])


def _read_region(entry, n: int) -> _Region:
    ident = _first_id(entry, f"The setup's region {n}", _REGION_ID, "R1")
    region = _object(entry, ident, ("id", "walls", "plies", "zero_degrees"), ("name", "drawn_at"))
    walls = [_id(w, _WALL_ID, f"{ident}'s wall {k}", "W1") for k, w in enumerate(_list(region["walls"], f"{ident}'s walls", MOST_LISTED), start=1)]
    plies = []
    for k, ply in enumerate(_list(region["plies"], f"{ident}'s plies", MOST_PLIES), start=1):
        what = f"{ident} ply {k}"
        if isinstance(ply, dict) and "core" in ply:  # a sandwich core layer, its axes the region's (ADR-0169 amendment 14)
            values = _object(ply, what, ("core", "thickness_mm"))
            plies.append(_Ply(material=_word(values["core"], f"{what}'s core", WORD_LONGEST), dataset=None, angle_degrees=0.0,
                              thickness_mm=_number(values["thickness_mm"], f"{what}'s thickness_mm"), core=True))
            continue
        values = _object(ply, what, ("material", "angle_degrees", "thickness_mm"), ("dataset",))
        dataset = values.get("dataset")
        plies.append(_Ply(material=_word(values["material"], f"{what}'s material", WORD_LONGEST),
                          dataset=None if dataset is None else _word(dataset, f"{what}'s dataset", WORD_LONGEST),
                          angle_degrees=_number(values["angle_degrees"], f"{what}'s angle_degrees"),
                          thickness_mm=_number(values["thickness_mm"], f"{what}'s thickness_mm")))
    return _Region(id=ident, name=_name(region.get("name"), f"{ident}'s name"), walls=walls, plies=plies,
                   zero_degrees=_vector(region["zero_degrees"], f"{ident}'s zero_degrees"),
                   drawn_at=read_drawn_at(region.get("drawn_at", "middle"), ident))


DRAWN_AT = ("middle", "side_a", "side_b")


def read_drawn_at(value, ident: str) -> str | float:
    """Where a region's drawn surface lies in its stack (ADR-0169 amendment 15): "middle" (the default), "side_a" or "side_b", its
    face's, or {"from_side_a_mm": d}, d mm from side A's face toward side B. Whether d lies within the stack is the check's."""
    if isinstance(value, str) and value in DRAWN_AT:
        return value
    if isinstance(value, dict):
        stated = _object(value, f"{ident}'s drawn_at", ("from_side_a_mm",))
        return _number(stated["from_side_a_mm"], f"{ident}'s drawn_at from_side_a_mm")
    raise PartSetupRefused(f"{ident}'s drawn_at is \"middle\", \"side_a\", \"side_b\" or {{\"from_side_a_mm\": d}}: where the drawn surface "
                           "lies in the region's stack")


def drawn_offset_mm(drawn_at: str | float, thickness_mm: float) -> float:
    """How far the stack's middle lies from the drawn surface along the normal out of side A, mm (ADR-0169 amendment 15): 0 for
    "middle", minus half the thickness for "side_a" (the stack lies toward side B of it), plus half for "side_b", and d minus half
    for d mm from side A."""
    d = {"middle": thickness_mm / 2, "side_a": 0.0, "side_b": thickness_mm}[drawn_at] if isinstance(drawn_at, str) else float(drawn_at)
    return d - thickness_mm / 2


def _read_support(entry, n: int) -> _Support:
    ident = _first_id(entry, f"The setup's support {n}", _SUPPORT_ID, "S1")
    holds = entry.get("holds") if isinstance(entry, dict) else None
    extra = {"held": ("freedoms",), "symmetry": ("normal",)}.get(holds, ()) if isinstance(holds, str) else ()
    support = _object(entry, ident, ("id", "on", "holds", *extra), ("moves_mm",))
    if support["holds"] not in HOLDS:
        raise PartSetupRefused(f"{ident} holds its edges clamped, pinned, simply supported (with the edge held along itself, or "
                               f"{SIMPLY_FREE}), held in chosen freedoms or as a symmetry plane")
    if holds == "held":
        freedoms = support["freedoms"]
        if (not isinstance(freedoms, list) or not freedoms or any(not isinstance(f, str) or f not in FREEDOMS for f in freedoms)
                or len(set(freedoms)) != len(freedoms)):
            raise PartSetupRefused(f"{ident}'s freedoms are a list of some of x, y, z, rx, ry and rz, each once")
    if holds == "symmetry" and support["normal"] not in AXES:
        raise PartSetupRefused(f"{ident}'s symmetry plane's normal is x, y or z")
    freedoms = held_freedoms(support)
    moves = None
    if "moves_mm" in support:
        moves = _vector(support["moves_mm"], f"{ident}'s moves_mm")
        free = [FREEDOMS[d] for d in range(3) if moves[d] != 0 and d not in freedoms]
        if free:
            raise PartSetupRefused(f"{ident} moves its edges along {' and '.join(free)}, which it does not hold: a support sets only the "
                                   "translations it holds")
        if not any(moves):
            raise PartSetupRefused(f"{ident}'s moves_mm are all zero: leave them out to hold the edges where they are")
    return _Support(id=ident, holds=support["holds"], on=_pairs(support["on"], ident), freedoms=freedoms, moves_mm=moves)


def _read_load(entry, n: int) -> _Load:
    ident = _first_id(entry, f"The setup's load {n}", _LOAD_ID, "L1")
    if not isinstance(entry.get("is"), str) or entry["is"] not in LOAD_KINDS:
        raise PartSetupRefused(f"{ident} is an {EDGE_FORCE}, a {POINT_FORCE}, a {PRESSURE}, an {ACCELERATION} or an {EDGE_MOMENT}")
    if entry["is"] == POINT_FORCE:
        load = _object(entry, ident, ("id", "is", "wall", "at_mm", "force_N"))
        return _Load(id=ident, kind=POINT_FORCE, edges=[], walls=[_id(load["wall"], _WALL_ID, f"{ident}'s wall", "W1")],
                     force_N=_vector(load["force_N"], f"{ident}'s force_N"), pressure_kPa=None, pushes_on=None,
                     at_mm=_vector(load["at_mm"], f"{ident}'s at_mm"))
    if entry["is"] == EDGE_FORCE:
        load = _object(entry, ident, ("id", "is", "on", "force_N"))
        return _Load(id=ident, kind=EDGE_FORCE, edges=_pairs(load["on"], ident), walls=[], force_N=_vector(load["force_N"], f"{ident}'s force_N"),
                     pressure_kPa=None, pushes_on=None)
    if entry["is"] == EDGE_MOMENT:
        load = _object(entry, ident, ("id", "is", "on", "moment_N_mm"))
        return _Load(id=ident, kind=EDGE_MOMENT, edges=_pairs(load["on"], ident), walls=[], force_N=None, pressure_kPa=None, pushes_on=None,
                     moment_N_mm=_vector(load["moment_N_mm"], f"{ident}'s moment_N_mm"))
    if entry["is"] == ACCELERATION:
        load = _object(entry, ident, ("id", "is", "on", "acceleration_m_s2"))
        walls = [_id(w, _WALL_ID, f"{ident}'s wall {k}", "W1") for k, w in enumerate(_list(load["on"], f"{ident}'s on", MOST_LISTED), start=1)]
        return _Load(id=ident, kind=ACCELERATION, edges=[], walls=walls, force_N=None, pressure_kPa=None, pushes_on=None,
                     acceleration_m_s2=_vector(load["acceleration_m_s2"], f"{ident}'s acceleration_m_s2"))
    load = _object(entry, ident, ("id", "is", "on", "pressure_kPa"), ("pushes_on", "distribution", "varies", "acts"))
    acts = None
    if "acts" in load:  # along a fixed direction, per area projected across it (ADR-0169 amendment 12)
        stated = _object(load["acts"], f"{ident}'s acts", ("along", "per"))
        if stated["per"] != PROJECTED:
            raise PartSetupRefused(f"{ident}'s acts is per {_quoted(PROJECTED)}: the pressure times the wall's area seen along its direction")
        acts = _vector(stated["along"], f"{ident}'s acts along")
        if "pushes_on" in load:
            raise PartSetupRefused(f"{ident} acts along the direction it states, so it takes no pushes_on: leave pushes_on out, or leave "
                                   "acts out to push on a side along the walls' normal")
    elif load.get("pushes_on") not in SIDES:
        raise PartSetupRefused(f"{ident} pushes_on side_a or side_b")
    if load.get("distribution", "uniform") not in DISTRIBUTIONS:
        raise PartSetupRefused(f"{ident}'s distribution is uniform or sine")
    varies = []
    if "varies" in load:
        stated = _list(load["varies"], f"{ident}'s varies", MOST_VARIES)
        if not stated:
            raise PartSetupRefused(f"{ident}'s varies lists no direction: leave it out for a uniform pressure")
        for k, item in enumerate(stated, start=1):
            what = f"{ident}'s varies {k}"
            item = _object(item, what, ("along", "points"))
            points = []
            for j, point in enumerate(_list(item["points"], f"{what}'s points", VARY_POINTS[1]), start=1):
                if not isinstance(point, list) or len(point) != 2:
                    raise PartSetupRefused(f"{what}'s point {j} is not two numbers, [s_mm, factor]")
                points.append((_number(point[0], f"{what}'s point {j}"), _number(point[1], f"{what}'s point {j}")))
            varies.append((_vector(item["along"], f"{what}'s along"), points))
    walls, pieces = [], []
    for k, item in enumerate(_list(load["on"], f"{ident}'s on", MOST_LISTED), start=1):
        if isinstance(item, dict):  # a piece of a wall's area (ADR-0187 amendment 2)
            pieces.append(_id(_object(item, f"{ident}'s on {k}", ("piece",))["piece"], _PIECE_ID, f"{ident}'s piece {k}", "C1"))
        else:
            walls.append(_id(item, _WALL_ID, f"{ident}'s wall {k}", "W1"))
    return _Load(id=ident, kind=PRESSURE, edges=[], walls=walls, force_N=None, pressure_kPa=_number(load["pressure_kPa"], f"{ident}'s pressure_kPa"),
                 pushes_on=load.get("pushes_on"), distribution=load.get("distribution", "uniform"), varies=varies, acts=acts, pieces=pieces)


def read_material(entry, n: int) -> _Material:
    """A ply material of the setup's own (ADR-0168 amendment 2): {"id": "M1", "name", "E1_MPa", "E2_MPa", "G12_MPa", "nu12",
    "G13_MPa"?, "G23_MPa"? (amendment 3), "strengths_MPa"?: {"F1t", "F1c", "F2t", "F2c", "F6"}, "density_kg_m3"?, "source"?}. Whether its
    values make a ply is the check's."""
    ident = _first_id(entry, f"The setup's material {n}", MATERIAL_ID, "M1")
    if isinstance(entry, dict) and entry.get("is") == "core":  # a sandwich core of the setup's own (ADR-0169 amendment 14)
        return _read_core(entry, ident)
    material = _object(entry, ident, ("id", "name", "E1_MPa", "E2_MPa", "G12_MPa", "nu12"),
                       ("G13_MPa", "G23_MPa", "strengths_MPa", "density_kg_m3", "source"))
    shear = {key: None if material.get(key) is None else _number(material[key], f"{ident}'s {key}") for key in ("G13_MPa", "G23_MPa")}
    strengths = material.get("strengths_MPa")
    if strengths is not None:
        stated = _object(strengths, f"{ident}'s strengths_MPa", STRENGTH_KEYS)
        strengths = {key: _number(stated[key], f"{ident}'s {key}") for key in STRENGTH_KEYS}
    density = material.get("density_kg_m3")
    source = material.get("source")
    return _Material(id=ident, name=_word(material["name"], f"{ident}'s name", NAME_LONGEST),
                     E1_MPa=_number(material["E1_MPa"], f"{ident}'s E1_MPa"), E2_MPa=_number(material["E2_MPa"], f"{ident}'s E2_MPa"),
                     G12_MPa=_number(material["G12_MPa"], f"{ident}'s G12_MPa"), nu12=_number(material["nu12"], f"{ident}'s nu12"),
                     strengths_MPa=strengths, density_kg_m3=None if density is None else _number(density, f"{ident}'s density_kg_m3"),
                     source=None if source is None else _word(source, f"{ident}'s source", SOURCE_LONGEST), **shear)


def _read_core(entry: dict, ident: str) -> _Material:
    """A sandwich core of the setup's own (ADR-0169 amendment 14): {"id": "M2", "is": "core", "name", "modulus_mpa", "shear_modulus_mpa",
    "shear_strength_mpa"?, "density_kg_m3"?, "source"?}. Taken as the wing's model takes a core: its modulus through the thickness in
    every direction, its shear modulus in every plane (G12 = G13 = G23), every Poisson ratio zero."""
    core = _object(entry, ident, ("id", "is", "name", "modulus_mpa", "shear_modulus_mpa"), ("shear_strength_mpa", "density_kg_m3", "source"))
    modulus = _number(core["modulus_mpa"], f"{ident}'s modulus_mpa")
    shear = _number(core["shear_modulus_mpa"], f"{ident}'s shear_modulus_mpa")
    strength = core.get("shear_strength_mpa")
    density = core.get("density_kg_m3")
    source = core.get("source")
    return _Material(id=ident, name=_word(core["name"], f"{ident}'s name", NAME_LONGEST), E1_MPa=modulus, E2_MPa=modulus, G12_MPa=shear,
                     nu12=0.0, strengths_MPa=None, density_kg_m3=None if density is None else _number(density, f"{ident}'s density_kg_m3"),
                     source=None if source is None else _word(source, f"{ident}'s source", SOURCE_LONGEST), G13_MPa=shear, G23_MPa=shear,
                     is_core=True, core_strength_MPa=None if strength is None else _number(strength, f"{ident}'s shear_strength_mpa"))


def _read_probe(entry, n: int) -> _Probe:
    """A point of a wall where the solve reads the displacement and the plies' stresses: {"id": "P1", "wall": "W2", "at_mm": [x, y, z],
    "name"?, "heights"?: [{"mm": z} or {"of_thickness": share}, ...]}, each height along the normal out of side A from the laminate's
    middle, where the stresses are read too (ADR-0198 amendment 4)."""
    ident = _first_id(entry, f"The setup's probe {n}", _PROBE_ID, "P1")
    probe = _object(entry, ident, ("id", "wall", "at_mm"), ("name", "heights"))
    heights = []
    for k, height in enumerate(_list(probe.get("heights", []), f"{ident}'s heights", MOST_HEIGHTS), start=1):
        what = f"{ident}'s height {k}"
        if not isinstance(height, dict) or len(height) != 1 or next(iter(height)) not in ("mm", "of_thickness"):
            raise PartSetupRefused(f"{what} is not {{\"mm\": a height in mm}} or {{\"of_thickness\": a share of the thickness}}")
        kind = next(iter(height))
        heights.append((kind, _number(height[kind], what)))
    return _Probe(id=ident, name=_name(probe.get("name"), f"{ident}'s name"), wall=_id(probe["wall"], _WALL_ID, f"{ident}'s wall", "W1"),
                  at_mm=_vector(probe["at_mm"], f"{ident}'s at_mm"), heights=heights)


def read_path(entry, n: int) -> _Path:
    """A straight line on a wall where the solve reads its answer at evenly spaced points (ADR-0198 amendment 1): {"id": "A1", "wall":
    "W1", "from_mm": [x, y, z], "to_mm": [x, y, z], "points"?: 2 to 201, "name"?}. Its ends must differ."""
    ident = _first_id(entry, f"The setup's path {n}", _PATH_ID, "A1")
    path = _object(entry, ident, ("id", "wall", "from_mm", "to_mm"), ("name", "points"))
    start, end = _vector(path["from_mm"], f"{ident}'s from_mm"), _vector(path["to_mm"], f"{ident}'s to_mm")
    if math.dist(start, end) <= POINT_ROUNDING_MM:
        raise PartSetupRefused(f"{ident} starts where it ends: give it two different points")
    points = path.get("points", PATH_POINTS)
    least, most = PATH_POINTS_RANGE
    if isinstance(points, bool) or not isinstance(points, int) or not least <= points <= most:
        raise PartSetupRefused(f"{ident}'s points is a whole number from {least} to {most}")
    return _Path(id=ident, name=_name(path.get("name"), f"{ident}'s name"), wall=_id(path["wall"], _WALL_ID, f"{ident}'s wall", "W1"),
                 from_mm=start, to_mm=end, points=points)


def read_connection(entry, n: int) -> _Connection:
    """Two walls bonded face to face (ADR-0204): {"id": "J1", "is": "bonded", "walls": ["W1", "W2"], "name"?, "adhesive"?}, the wall
    bonded to first, then the wall bonded on it, through the adhesive layer where one is stated (amendment 1). Whether the map holds
    them and they lie as bonded walls lie is the check's."""
    ident = _first_id(entry, f"The setup's connection {n}", _CONNECTION_ID, "J1")
    connection = _object(entry, ident, ("id", "is", "walls"), ("name", "adhesive"))
    if connection["is"] != "bonded":
        raise PartSetupRefused(f"{ident}'s is \"bonded\": two walls bonded face to face, the one connection a setup states for now")
    walls = connection["walls"]
    if not isinstance(walls, list) or len(walls) != 2:
        raise PartSetupRefused(f"{ident}'s walls are two: the wall bonded to, then the wall bonded on it")
    base, on = (_id(w, _WALL_ID, f"{ident}'s walls", "W1") for w in walls)
    adhesive = None if connection.get("adhesive") is None else read_adhesive(connection["adhesive"], f"{ident}'s adhesive")
    return _Connection(id=ident, name=_name(connection.get("name"), f"{ident}'s name"), kind="bonded", base=base, on=on,
                       adhesive=adhesive)


def read_adhesive(entry, what: str) -> Adhesive:
    """An adhesive layer (ADR-0204 amendment 1): {"thickness_mm", "shear_modulus_mpa", "poisson_ratio", "name"?,
    "shear_strength_mpa"?, "peel_strength_mpa"?}, each number within `ADHESIVE_LIMITS`."""
    values = _object(entry, what, ("thickness_mm", "shear_modulus_mpa", "poisson_ratio"), ("name", "shear_strength_mpa", "peel_strength_mpa"))
    read: dict = {}
    for key, (least, most) in ADHESIVE_LIMITS.items():
        if values.get(key) is None:
            continue
        number = _number(values[key], f"{what}'s {key}")
        if not least <= number <= most:
            raise PartSetupRefused(f"{what}'s {key} is {number:g}, and it is read from {least:g} to {most:g}")
        read[key] = number
    return Adhesive(name=_name(values.get("name"), f"{what}'s name"), **read)


def read_piece(entry, n: int) -> _Piece:
    """A named piece of an edge or a hole (ADR-0187): {"id": "C1", "wall": "W1", "edge": "E2" or "hole": "H1", "within_mm"?:
    [[x0, y0, z0], [x1, y1, z1]], "name"?}; with neither edge nor hole, a piece of the wall's area (amendment 2). Whether the map holds
    its wall, edge or hole is the check's."""
    ident = _first_id(entry, f"The setup's piece {n}", _PIECE_ID, "C1")
    piece = _object(entry, ident, ("id", "wall"), ("name", "edge", "hole", "within_mm"))
    if "edge" in piece and "hole" in piece:
        raise PartSetupRefused(f"{ident} is a piece of one edge, of one hole or of its wall's area: give edge or hole, not both")
    box = piece.get("within_mm")
    if box is not None:
        if not isinstance(box, list) or len(box) != 2:
            raise PartSetupRefused(f"{ident}'s within_mm is a box, two corners [[x0, y0, z0], [x1, y1, z1]] in mm")
        low, high = (_vector(corner, f"{ident}'s within_mm") for corner in box)
        if any(lo > hi for lo, hi in zip(low, high, strict=True)):
            raise PartSetupRefused(f"{ident}'s within_mm gives its lower corner first: each of x0, y0 and z0 is at most x1, y1 and z1")
        box = (low, high)
    return _Piece(id=ident, name=_name(piece.get("name"), f"{ident}'s name"), wall=_id(piece["wall"], _WALL_ID, f"{ident}'s wall", "W1"),
                  edge=None if "edge" not in piece else _id(piece["edge"], _EDGE_ID, f"{ident}'s edge", "E1"),
                  hole=None if "hole" not in piece else _id(piece["hole"], _HOLE_ID, f"{ident}'s hole", "H1"), within_mm=box)



def read_refine(entry, n: int) -> _Refine:
    """Where the mesh is made finer (ADR-0188): {"id": "F1", "size_mm": 0.5, and "wall" with "edge" or "hole", or "piece"}."""
    ident = _first_id(entry, f"The setup's refine {n}", _REFINE_ID, "F1")
    item = _object(entry, ident, ("id", "size_mm"), ("wall", "edge", "hole", "piece"))
    size = _number(item["size_mm"], f"{ident}'s size_mm")
    if not FINEST_MM <= size <= COARSEST_MM:
        raise PartSetupRefused(f"{ident}'s size_mm is an element size from {FINEST_MM:g} to {COARSEST_MM:g} mm")
    if "piece" in item:
        if {"wall", "edge", "hole"} & item.keys():
            raise PartSetupRefused(f"{ident} names a piece, or a wall with its edge or hole, not both")
        return _Refine(id=ident, wall=None, edge=None, hole=None, piece=_id(item["piece"], _PIECE_ID, f"{ident}'s piece", "C1"), size_mm=size)
    if "wall" not in item or ("edge" in item) == ("hole" in item):
        raise PartSetupRefused(f"{ident} names where the mesh is finer: a wall with one edge or one hole, or a piece")
    return _Refine(id=ident, wall=_id(item["wall"], _WALL_ID, f"{ident}'s wall", "W1"),
                   edge=None if "edge" not in item else _id(item["edge"], _EDGE_ID, f"{ident}'s edge", "E1"),
                   hole=None if "hole" not in item else _id(item["hole"], _HOLE_ID, f"{ident}'s hole", "H1"), piece=None, size_mm=size)


def _pairs(value, owner: str) -> list[tuple[str, str]]:
    """Edges as {"wall": "W3", "edge": "E2"}: an edge's id is unique only within its wall; a piece as {"piece": "C1"}, read as
    (PIECE, "C1")."""
    pairs = []
    for k, entry in enumerate(_list(value, f"{owner}'s on", MOST_LISTED), start=1):
        what = f"{owner}'s edge {k}"
        if isinstance(entry, dict) and "piece" in entry:
            pairs.append((PIECE, _id(_object(entry, what, ("piece",))["piece"], _PIECE_ID, f"{what}'s piece", "C1")))
            continue
        if not isinstance(entry, dict) or not {"wall", "edge"} <= entry.keys():
            raise PartSetupRefused(f"{what} is not an edge: an edge is named by its wall and its own id, as {{\"wall\": \"W1\", \"edge\": \"E1\"}}, "
                                   "and a piece of one by its id, as {\"piece\": \"C1\"}")
        pair = _object(entry, what, ("wall", "edge"))
        pairs.append((_id(pair["wall"], _WALL_ID, f"{what}'s wall", "W1"), _id(pair["edge"], _EDGE_ID, f"{what}'s edge", "E1")))
    return pairs


# ------------------------------------------------------------------------------------------------------------------- the readers

def _first_id(entry, what: str, pattern: re.Pattern, example: str) -> str:
    """An entry's id, read before its other keys, so what is said of them names it."""
    if not isinstance(entry, dict):
        raise PartSetupRefused(f"{what} is not an object")
    if "id" not in entry:
        raise PartSetupRefused(f"{what} has no id")
    return _id(entry["id"], pattern, f"{what}'s id", example)


def _object(value, what: str, required: tuple[str, ...], optional: tuple[str, ...] = ()) -> dict:
    if not isinstance(value, dict):
        raise PartSetupRefused(f"{what} is not an object")
    for key in value:
        if key not in required and key not in optional:
            raise PartSetupRefused(f"{what} has {_quoted(key)}, which it does not take: it takes {', '.join((*required, *optional))}")
    for key in required:
        if key not in value:
            raise PartSetupRefused(f"{what} has no {key}")
    return value


def _list(value, what: str, most: int) -> list:
    if not isinstance(value, list):
        raise PartSetupRefused(f"{what} are not a list")
    if len(value) > most:
        raise PartSetupRefused(f"{what} are {len(value)}, and at most {most} are read")
    return value


def _id(value, pattern: re.Pattern, what: str, example: str) -> str:
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise PartSetupRefused(f"{what} is not an id of the form {example}")
    return value


def _number(value, what: str) -> float:
    """A finite number; a boolean is none, and neither is an integer too large to be a float."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise PartSetupRefused(f"{what} is not a number")
    try:
        number = float(value)
    except OverflowError:
        raise PartSetupRefused(f"{what} is not a finite number") from None
    if not math.isfinite(number):
        raise PartSetupRefused(f"{what} is not a finite number")
    return number


def _vector(value, what: str) -> tuple[float, float, float]:
    if not isinstance(value, list) or len(value) != 3:
        raise PartSetupRefused(f"{what} is not three numbers, along x, y and z")
    x, y, z = (_number(v, what) for v in value)
    return x, y, z


def _word(value, what: str, longest: int) -> str:
    if not isinstance(value, str) or not value.strip():
        raise PartSetupRefused(f"{what} is not a word")
    if len(value) > longest:
        raise PartSetupRefused(f"{what} is longer than {longest} characters")
    if any(unicodedata.category(ch).startswith("C") for ch in value):
        raise PartSetupRefused(f"{what} holds a character that is not printed")
    return value


def _name(value, what: str) -> str | None:
    return None if value is None else _word(value, what, NAME_LONGEST)


def _quoted(key) -> str:
    """A key someone else wrote, shown in a sentence: quoted, in ASCII, and cut."""
    text = str(key)
    return json.dumps(text if len(text) <= 40 else text[:40] + "...", ensure_ascii=True)


# ------------------------------------------------------------------------------------------------------------------------- words

def _named(item: _Wall | _Body) -> str:
    return f"{item.id} ({item.name})" if item.name else item.id


def _and(ids: list[str]) -> str:
    shown = ids[:LISTED_IN_A_SENTENCE]
    more = len(ids) - len(shown)
    if more:
        return f"{', '.join(shown)} and {more} more"
    return shown[0] if len(shown) == 1 else f"{', '.join(shown[:-1])} and {shown[-1]}" if shown else ""


def _count(n: int, one: str) -> str:
    return f"{n} {one}" if n == 1 else f"{n} {one}s"
