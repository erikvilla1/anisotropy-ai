"""A part's surfaces solved in CalculiX from its part map and a setup (ADR-0169).

The part map (`part_map`, ADR-0167) names a part's walls and their edges; a setup (`anisotropy.part-setup.v1`, stated by the engineer,
a consultant or the agent) gives every wall a layup and puts supports on edges and loads on edges and walls. This solves the part and
answers `anisotropy.part-result.v1`: the largest displacement, each wall's lowest strength ratio and where it lies, each support's
reaction, and the checks that the answer balances. Version 1 solves walls drawn as surfaces at their mid-thickness (ADR-0167
amendment 1); a part with solid walls is refused, solids being solved in a later slice. The setup is first checked against the map
by slice 2's check (`part_setup.check_part_setup`, ADR-0168), and a setup it does not answer `ready` is refused with every problem the
check names; what only the solve can find (a 0 degree direction standing on a curved wall somewhere, a file that is not its map's) is
refused here.

How it is built (`solve_part`):

- The STEP file is read again as the map read it (millimetres, every dimension, names off: none are needed), twice: one model kept as the
  file draws it, to measure against, and one cut and meshed. Every wall's face is checked by its area and every edge's curves by their
  length against the map, so a map of another file, or one the kernel numbered otherwise, is refused rather than guessed at.
- The surfaces are cut where they meet (an OpenCASCADE fragment, as `part_map._seams` finds the seams), so a tee, a crossing or two
  surfaces that only touch edge to edge share their nodes along the seam: the mesh is conforming and no tie is needed. A piece knows
  its wall by lying on that wall's face, and a loaded or supported edge its pieces by lying on its curve: the fragment's own map leaves
  out the curves it only renumbers, so where things lie decides.
- Gmsh meshes quadrilaterals, the first of four ways that makes them well (`_generate`: frontal-Delaunay for quadrilaterals, then
  frontal-Delaunay, both recombined by Blossom, and last the wing's subdivision, `wing_shape._mesh`), promoted to eight-node S8R shells
  with straight edges (`wing_model.quadratic`): CalculiX's composite shells are S8R only (ADR-0030). The element size is the request's,
  or `default_element_size`, and the result states which.
- Plies and side A (the contract's rule, ADR-0167 and ADR-0004). The setup lists a wall's plies from side A to side B. Every element's
  nodes are ordered so that its normal points out of side A: the map's `side_a.along_normal` says whether side A lies along the
  kernel's face normal, and the kernel's normal is read at each element's centre. CalculiX stacks a composite shell's layers from the
  element's negative-normal side to its positive side (fea/checks/calculix-conventions.toml, `layer_order`), so the deck lists the
  plies reversed: its first layer is the setup's last ply, the one on side B. The engine lists plies from the bottom face up (ADR-0004),
  its z pointing out of side A in the wall's own axes, so the engine's laminate of a wall is the same reversed list
  (`part_setup.engine_plies`, the one function both slices use); the angles are unchanged, both measured about the normal out of side A. `test_part_solve.py`
  proves the order on an unsymmetric [0/90] wall, whose tension bends it toward one side, and on the same wall with its side A turned
  over, which bends it the other way.
- Fibre axes. A wall's 0 degree direction at an element is the region's `zero_degrees` projected onto the element's plane, and a ply at
  theta turns from it about the normal out of side A (right hand). A wall where the direction comes within `ZERO_LEANS_DEGREES` of an
  element's normal is refused by name. Elements of one region whose normals agree within half of `ANGLE_STEP_DEG` share an orientation
  (`wing_model.fibre_axes`), as the wing's curved skins do, so a fibre lies within a degree of where the rule puts it.
- Pieces (ADR-0187). A setup may name a piece of an edge or a hole, the part of it inside a box, and hold or load only that piece, as
  an Abaqus partition with its set or an Ansys named selection does. Where each box's faces cross its edge's or hole's curves (found
  along each curve and closed in on by halving), a point is put and the surfaces are cut with the points in the same fragment as the
  seams, so the mesh has a node there and the piece's own element edges begin and end on the box. A piece's curves are the cut model's
  curves along its edge or hole whose ends and middle lie in its box; together they must be the length of the edge or hole the box
  holds, as the file's own curve gives it, within 1 %, and a box that holds none of it is refused by name.
- Local refinement (ADR-0188). A setup's `refine` makes the mesh finer along an edge, a hole or a piece, as an Abaqus local seed or an
  Ansys edge sizing does: a Gmsh size field gives the elements `size_mm` within `REFINE_BAND` of their size of the curves, growing
  back to the solve's size over `REFINE_GROWTH` of the solve's elements, the finest of every field where two meet. The count a mesh
  is taken at (`COUNT_WITHIN`) is the area's at the solve's size and the bands' at theirs (`_refined_count`).
- Supports hold an edge's nodes: clamped, all six freedoms; pinned, the three translations. A node on two supports' edges is held as the
  stronger and its reaction counted with the first support that lists it.
- Loads. An edge force is spread evenly over the listed edges' total length, as the consistent nodal forces of a uniform line load on
  each quadratic element edge (1/6, 4/6, 1/6 of the edge's share). A point force goes on the element of its wall that holds its point,
  as each of the element's eight nodes' shape function there times the force (`place_on_wall`): the forces add up to the force, and
  their moment about any point is the force's at its point, since the element maps its nodes' places the same way. A point of the wall
  lies on the element's mid-surface within half the wall's laminate thickness and `POINT_REACH` of the element size (a curved wall's
  straight-edged elements stand off the surface drawn); a point farther from every element of its wall is refused. A pressure goes on as the consistent nodal forces of a uniform
  pressure on each element's mid-surface, pushing toward side B when it pushes on side A. Every load is written to CalculiX as these
  nodal forces (`*CLOAD`), so the load solved is the load the answer states: CalculiX's own shell pressure (`*DLOAD` P) put 422.40 N
  on the example wing whose lower skin's 0.5 kPa makes 422.75 N over its mid-surface, and the answer balanced neither (ADR-0169).
- The ply's out-of-plane constants follow the rule the wing uses (ADR-0090): E3 = E2, G13 = G12, G23 = E2 / 3, nu13 = nu23 = 0.

What is read back:

- Displacements of every node, and each ply's stresses at every integration point, printed in global axes (`*EL PRINT, GLOBAL=YES`, no
  COORD: CalculiX 2.21 stops on 14 layers or more when it prints in the layers' own axes, ADR-0030 amendment 9). CalculiX integrates a
  layer at two levels inside it, and its stress varies linearly through the layer, so the two give the stress on both of the ply's
  faces exactly (`ply_faces`), where the engine checks a ply (`failure.first_ply_failure`); the stresses are turned into each ply's
  fibre axes, the same axes its orientation gave the solver. The levels themselves lie 21 % of a ply's thickness inside its faces, so
  in bending a ratio read there, as the wing model reads its own, would miss a part of the outer face's stress.
- Strength ratios are the engine's (`anisotropy_engine.failure.scaled_strength_ratios`) on every ply face, the convention of the engine
  and the wing model: R is the factor every load may be multiplied by before the criterion is reached, so R below 1 fails and 1 is first-ply
  failure. A wall's governing point is therefore its lowest R, `lowest_strength_ratio`. The criterion is the setup's, in the engine's
  names with a hyphen or an underscore (`max-stress` or `max_stress`, `tsai-hill`, ...), and the result names it as the engine and
  slice 2's check do (`max_stress`); without one it is maximum stress, the engine's default (`failure.first_ply_failure`) and the example wing's. Tsai-Wu is refused, as slice 2
  refuses it: it needs the interaction term f12*, which a setup has no place to state yet. Maximum strain needs strain limits, which
  the library does not state. A ply whose material states no strengths has no strength ratio: its walls are answered with none, and
  `strength_ratios_missing` says why (ADR-0169 amendment 4).
- A ply's material is the library's, or one the setup states by its constants (`materials`, ADR-0168 amendment 2), made into the
  engine's ply as slice 2's check makes it (`part_setup.own_material`).
- Reactions. A support's reaction is the force the elements' stresses need at its nodes, less the loads put straight onto those
  nodes, which never pass through the elements. CalculiX expands each S8R shell into a twenty-node brick through the laminate's thickness and holds a
  clamped node's turning through the brick's nodes above and below it, and it prints no reaction moment of a composite shell's node.
  So the forces each element puts on the brick nodes at a support are worked out here from the element's printed stresses, by the
  brick's own integration (`expanded_node_forces`): their sum at a node is its reaction force and their moment about it its share of
  the support's moment. On a flat or pinned edge they agree with CalculiX's printed reactions (`*NODE PRINT` RF) to a part in a million
  or better; on a clamped curved edge CalculiX's printed reactions do not balance the loads (by 1.6 % on a clamped tube at 5 mm
  elements, 0.9 % at 2.5 mm) while these do to a part in a hundred million, so these are stated and the difference is a check.
- Checks on every answer: the supports' forces balance the applied loads; their moments balance the loads' moments; and the forces
  the elements put on the supports agree with CalculiX's printed reactions, or the check says by how much they differ and why.

- Probes. A setup's probes are points of walls, placed as a point force is; each one's displacement is its element's nodal
  displacements times the shape functions there, and the answer states where it was read and how far the stated point lies from it.

Units: the map, the setup and the result are in millimetres, newtons, kilopascals and degrees; the model is built in SI (metres,
pascals, ADR-0002) and the deck written in millimetres, newtons and megapascals. A refusal (`PartSolveRefused`) is a plain sentence that
never states a path or the kernel's words.
"""

from __future__ import annotations

import math
import shutil
import tempfile
import time
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from anisotropy_engine.failure import scaled_strength_ratios
from anisotropy_engine.lamina import Lamina

from .calculix import TWIN_MEMORY_FIT, CalculixError, parse_dat, run_calculix
from .part_map import SCHEMA as MAP_SCHEMA
from .part_map import TOUCH_MM
from .part_setup import PartSetupRefused, check_part_setup
from .plate_step import HEADER, NOT_READ, PlateStepRefused, _plain, _refuse_numbers
from .wing_model import (
    ANGLE_STEP_DEG,
    GAUSS_3,
    POINTS_IN_PLANE,
    POINTS_PER_LAYER,
    Group,
    _angle_name,
    _num,
    _rows,
    fibre_axes,
    quadratic,
    serendipity,
)
from .wing_shape import ShapeError, ShellMesh, _gmsh, _quiet

SCHEMA = "anisotropy.part-result.v1"
SETUP_SCHEMA = "anisotropy.part-setup.v1"
MM = 1e-3  # metres per millimetre
MPA = 1e6
KPA = 1e3
TARGET_ELEMENTS = 2000  # the default element size covers the part's area with about this many elements: seconds in CalculiX
ACROSS_NARROWEST = 4  # and puts at least this many elements across its narrowest wall
GROWN_SPARE = 1.1  # a default size made larger for a solve's ceiling aims a tenth under it: a mesh holds a few percent more elements
FEWEST_ACROSS = 2  # a default size made larger may leave the narrowest wall no fewer elements across: fewer cannot bend it (ADR-0169 am. 1)
# than its area over the size squared (the product's wing 3.1 % more at 7.4 mm, 3.7 % at 8.2 mm, 6.2 % at 8.5 mm; ADR-0169 amendment 1)
ZERO_LEANS_DEGREES = 10.0  # a 0 degree direction this close to a wall's normal gives it no fibre direction (the contract's rule)
AREA_SHARE = 1e-6  # a wall's face is the map's when their areas agree to this share, or to `MAP_ROUNDING` (the map keeps a nanometre)
MAP_ROUNDING = 1e-5
KNOT_DEGREES = 20.0  # CalculiX expands a node of shells whose normals differ by less than this about their mean normal, and makes a knot
# otherwise: two flat S8R elements folded by 19 degrees shared one pair of expanded nodes and by 20 degrees had two (CalculiX 2.21, run
# 2026-12-03 on a fold of 0.5 to 45 degrees)
PRINTED_DIGITS = 1e-6  # CalculiX prints seven digits; the checks allow this share of the forces and moments they add up
REACTION_AGREES = 1e-5  # a node's expanded forces, worked out here, agree with CalculiX's printed reaction to this share of their size
CRITERIA = ("max_stress", "max_strain", "tsai_hill", "tsai_wu")  # the engine's names; a setup may write them with a hyphen
DEFAULT_CRITERION = "max_stress"
PLACE_STEPS = 50  # Gauss-Newton steps that find a point's place in an element: a flat element takes two or three
POINT_REACH = 0.1  # a point stated on a wall may lie this share of the element size off its mesh, besides half the laminate's thickness:
# a curved wall's straight-edged element stands up to h^2 / 8R off the surface drawn, under a tenth of h where the radius R is 1.25 h or more
PROBLEMS_SAID = 3  # a setup that is not ready is refused naming this many of its problems, and how many more the check lists
HOLDS = {"pinned": 3, "clamped": 6}  # the freedoms a support holds
SIDES = ("side_a", "side_b")
SOLVER_TIMEOUT_S = 600.0
MESHINGS = ((8, 3, 0), (8, 1, 0), (6, 1, 0), (6, 1, 1))  # Gmsh's Mesh.Algorithm, RecombinationAlgorithm, SubdivisionAlgorithm (`_generate`)
LEAST_QUALITY = 0.1  # the least minimum scaled Jacobian taken: 1 is a square, 0 a flat element, below 0 one turned inside out
COUNT_WITHIN = (0.5, 2.0)  # a mesh holds between these shares of the elements its area holds at its size: Gmsh's quadrilateral
# frontal-Delaunay put 137 elements on a tube that holds 1005 at 5 mm, some wrapped round it (2026-12-03), and frontal-Delaunay with
# Blossom 1180
SOLVER_THREADS = 4
# The mesh beside a part's small features (ADR-0169 amendment 3, `small_features`). The mesh is one size everywhere, so a hole, a tight
# curve or a narrow wall gets the solve's element however small it is, and a stress that rises over a short length beside it is read
# low where that element is too large for it: the strength ratio there reads high, on the unsafe side, and the answer said nothing.
ROUND_A_HOLE = 64  # elements round a round hole, at least: the fewest the open-hole coupon's mesh study measured to read the element at
# the peak beside a hole within 1 % of the far-field stress (`intake`'s hole rows, ADR-0030 amendment 10). The stress beside a hole
# rises over a length set by its narrowest span, so a hole of another shape takes elements no longer than a round hole of its
# narrowest span does: pi times that span over ROUND_A_HOLE.
TURN_A_CURVE_DEG = 360.0 / 32  # the most of a curved wall's turn one element spans, at its tightest radius (a fillet's, a bend's, a
# tube's): its shells have straight edges (`wing_model.quadratic`), so each cuts the curve's corner by more as it spans more of it. A
# tube 40 mm across under an inside pressure, solved here, read its hoop ply's stress away from its ends 6.5 % above that of 96
# elements round at 16 round, 0.9 % at 24 and 0.1 % at 32 (2026-12-04, ADR-0169 amendment 3)
FEATURE_REACH = 2  # a wall's lowest strength ratio lies beside a feature when within this many elements of its edge
DEPTH_SAMPLES = 4  # steps a side across each element, its corners and edges included, at whose points the circles that measure a wall's
# depth are centred (`wall_depth`): a quarter of an element apart, so a strip's middle line is a centre at any count of elements across. A wall narrows where its outline does (a rib's tail between two
# skins, a gusset's tip), so its overall narrowest can leave the place of its lowest ratio under one element deep: the example wing's
# ribs, 47 mm deep, are 5 mm deep where their lowest ratio lies at 8.5 mm elements, and our shell read it 66.8 there and 80.3 at 6 mm
# (CalculiX 77.7 at 6 mm), 2026-12-07
MESH_CHECK = "mesh at small features"
# A ceiling on a solve's elements (`solve`'s `most_elements`) is stated for laminates of CEILING_PLIES plies or fewer; a part of more
# plies takes fewer, as many as CalculiX's estimated memory allows at the ceiling's 8 plies. CalculiX holds the memory of a composite
# shell solve, a + b plies + c plies^2 an element (`calculix.TWIN_MEMORY_FIT`, fitted to coupons for ADR-0064 amendment 5), and the
# part solves measured for ADR-0170, a plate of 8 to 64 plies and 8,100 to 40,000 elements and the product's wing, peaked within 0.4
# and 0.5 GiB of it, our own process included.
CEILING_PLIES = 8
# The switch (ADR-0182 amendment 4): the shell that answers a part, "ours" (`part_shell`, MITC4 on the engine's ABD, theory Section 20)
# or "calculix" (this module's composite S8R). A part with a hole is answered by CalculiX whatever this says (`answering_shell`): our
# shell reads a sharp hole high at the part flow's 64 elements round it, and is not answered there until its rings are refined until
# the answer settles, by the open-hole coupon's rule (ADR-0030 amendment 13). The ceiling on elements stays CalculiX's, so the mesh
# does not change with the switch and CalculiX can check our answer on it (`part_job`): our solve took 3.4 GiB at 30,000 elements of
# 8 plies and 3.5 GiB at 25,600 of 32 plies, where CalculiX took 5.4 and 9.8 GiB (theory Section 20.8).
SHELL = "ours"
SHELLS = ("ours", "calculix")


class PartSolveRefused(ShapeError):
    """The part cannot be solved as mapped and set up; the message says why, in plain words."""


@dataclass(frozen=True)
class Ply:
    material: str  # the library id, and the dataset when one is named: "im7-8552" or "im7-8552/dataset"; or the setup's own id, "M1"
    lamina: Lamina
    angle_deg: float
    thickness_m: float


@dataclass(frozen=True)
class Region:
    id: str
    walls: tuple[str, ...]
    plies: tuple[Ply, ...]  # from side A to side B, as the setup lists them
    zero: np.ndarray  # the 0 degree direction, a unit vector

    @property
    def thickness_m(self) -> float:
        return sum(ply.thickness_m for ply in self.plies)


@dataclass(frozen=True)
class Piece:
    """A named piece of an edge or a hole (ADR-0187): the part of it inside a box (mm), or the whole of it."""

    id: str
    wall: str
    edge: str | None
    hole: str | None
    low_mm: tuple[float, float, float] | None
    high_mm: tuple[float, float, float] | None


@dataclass(frozen=True)
class Refine:
    """Where the mesh is made finer (ADR-0188): along an edge or a hole of a wall, or a piece, at `size_mm`."""

    id: str
    wall: str
    edge: str | None
    hole: str | None
    piece: str | None
    size_mm: float


@dataclass(frozen=True)
class Support:
    id: str
    on: tuple[tuple[str, str], ...]  # (wall, edge), or (wall, piece) for a piece
    holds: str


@dataclass(frozen=True)
class Load:
    id: str
    kind: str  # "edge force", "point force" or "pressure"
    on: tuple  # (wall, edge) pairs for an edge force, wall ids for a pressure, the one wall of a point force
    force_N: np.ndarray | None = None
    pressure_Pa: float | None = None
    pushes_on: str | None = None
    at_m: np.ndarray | None = None  # a point force's point


@dataclass(frozen=True)
class Probe:
    id: str
    name: str | None
    wall: str
    at_m: np.ndarray


@dataclass(frozen=True)
class Setup:
    regions: tuple[Region, ...]
    supports: tuple[Support, ...]
    loads: tuple[Load, ...]
    criterion: str  # the engine's name: "max_stress", ...
    probes: tuple[Probe, ...] = ()
    pieces: tuple[Piece, ...] = ()
    refine: tuple[Refine, ...] = ()
    refine: tuple[Refine, ...] = ()


@dataclass
class PartModel:
    """The meshed part: nodes in metres, S8R elements ordered so that each normal points out of its wall's side A."""

    mesh: object  # wing_model.QuadraticMesh
    wall_of: np.ndarray  # (ne,) wall id of each element
    region_of: np.ndarray  # (ne,) index into setup.regions
    group_of: np.ndarray  # (ne,) index into groups
    groups: list[Group]
    normals: np.ndarray  # (ne, 3) unit, out of side A
    edge_lines: dict[tuple[str, str], np.ndarray]  # (wall, edge) -> (k, 3) node indices of its quadratic segments: end, middle, end
    element_size_mm: float
    size_rule: str | None  # how the default size was found; None when the request gave it
    centre: np.ndarray = field(default_factory=lambda: np.zeros(3))
    holes: list[dict] = field(default_factory=list)  # each map hole as meshed: its wall, id, shape, span and elements round it
    pieces: tuple[Piece, ...] = ()  # the pieces the surfaces were cut for
    refine: tuple[Refine, ...] = ()  # where the mesh was made finer


# ------------------------------------------------------------------------------------------------------------------------- the solve

def solve_part(step_path: Path | str, part_map: dict, setup: dict, element_size_mm: float | None = None, workdir: Path | str | None = None,
               ccx: str | None = None) -> dict:
    """The part-result (`anisotropy.part-result.v1`) of a part map's surface walls under a setup (see the module). Raises
    `PartSolveRefused` with a plain reason for what cannot be solved; `ShapeError` where Gmsh is not installed; `CalculixError` where
    CalculiX is not."""
    return solve(step_path, part_map, setup, element_size_mm, workdir, ccx).answer


@dataclass(frozen=True)
class Points:
    """Both faces of every ply under each in-plane integration point, one row each (`ply_faces`): the element, the ply (counted from
    side A, from 0), where the point lies (m) and its height along the normal out of side A from the mid-surface (m), its stress in the
    ply's fibre axes [sigma1, sigma2, tau12] (Pa), its strength ratio, and which of the element's four in-plane points it lies under
    (0 to 3, xi counted first), so the faces under one point can be taken through the thickness together (`part_design.resultants`)."""

    element: np.ndarray
    ply: np.ndarray
    place: np.ndarray
    height: np.ndarray
    stress_12: np.ndarray
    ratio: np.ndarray
    point: np.ndarray


@dataclass(frozen=True)
class Solved:
    """A solve kept whole: the meshed model, the setup as read, the loads as nodal forces, every node's displacement (m), every ply
    face's stress and strength ratio, and the part-result."""

    model: PartModel
    setup: Setup
    applied: Applied
    displacements: np.ndarray
    points: Points
    answer: dict


def answering_shell(part_map: dict) -> str:
    """The shell that answers this part (ADR-0182 amendment 4): `SHELL`, unless a wall of the map has a hole, which CalculiX answers
    until our shell's rings round a hole are refined until its answer settles."""
    return "calculix" if any(wall.get("holes") for wall in part_map["walls"]) else SHELL


def solve(step_path: Path | str, part_map: dict, setup: dict, element_size_mm: float | None = None, workdir: Path | str | None = None,
          ccx: str | None = None, most_elements: int | None = None, on_stage: Callable[[str], None] | None = None,
          model: PartModel | None = None, shell: str | None = None) -> Solved:
    """`solve_part`, keeping the model, the displacements and the printed points beside the part-result, solved on the shell `shell`
    names, "ours" or "calculix", and by default the one that answers the part (`answering_shell`, ADR-0182 amendment 4): our shell takes
    the mesh made here and needs no CalculiX (`part_shell.solve_model`), so `workdir` and `ccx` are CalculiX's alone. With
    `most_elements`, a part whose surfaces take more elements than that at the element size is refused, a ceiling stated for
    `CEILING_PLIES` plies and lowered for more (`most_elements_for`): before it is meshed, by its area at that size
    (`expected_elements`) and each wall's plies over its area, and once meshed, by its mesh, which `_generate` lets hold up to twice
    that, and each element's plies. A size the request does not give is the rule's, made larger when its count would pass the ceiling
    (`size_within_ceiling`, ADR-0169 amendment 1). `on_stage` is told each stage as it begins: `check` (the map and the setup), `mesh`,
    `solve` (CalculiX, or our shell) and `read` (the answer from what CalculiX printed, or from our solve). `model`, a mesh
    `build_model` made of this map for a setup with the same regions on the same walls, the same 0 degree directions, supports and
    loads, is solved again with this setup's plies instead of meshing the part again (ADR-0173: a layup design solves one mesh round
    after round); its element size is the solve's."""
    stage = on_stage or (lambda _: None)
    stage("check")
    surface_walls(part_map)
    setup_ready(part_map, setup)
    stated = read_setup(part_map, setup)
    shell = answering_shell(part_map) if shell is None else shell
    if shell not in SHELLS:
        raise ValueError(f"No shell {shell!r}: the shells are {SHELLS}")
    if model is not None:
        _same_mesh(model, stated)
        element_size_mm = model.element_size_mm
    if element_size_mm is not None and (isinstance(element_size_mm, bool) or not isinstance(element_size_mm, (int, float))
                                        or not math.isfinite(element_size_mm) or element_size_mm <= 0):
        raise PartSolveRefused("The element size must be a positive number of millimetres")
    size_rule = None
    if most_elements is not None:
        plies_of = {wall: len(region.plies) for region in stated.regions for wall in region.walls}
        plies = [plies_of[wall["id"]] for wall in part_map["walls"]]
        most = most_elements_for(most_elements, plies, [float(wall["area_mm2"]) for wall in part_map["walls"]])
        lowered = plies if most < most_elements else None
        if element_size_mm is None:  # the rule's size, made larger when the ceiling would refuse it (ADR-0169 amendment 1)
            element_size_mm, size_rule = size_within_ceiling(part_map, most, lowered)
        expected = expected_elements(part_map, element_size_mm)
        if expected > most:
            raise too_many_elements(expected, most, element_size_mm, about=True, plies=lowered)
    began = time.perf_counter()
    stage("mesh")
    if model is None:
        model = build_model(Path(step_path), part_map, stated, element_size_mm, size_rule)
    if most_elements is not None:
        count, plies = int(model.mesh.elements.shape[0]), np.array([len(region.plies) for region in stated.regions])[model.region_of]
        most = most_elements_for(most_elements, plies)
        if count > most:
            raise too_many_elements(count, most, model.element_size_mm, plies=plies if most < most_elements else None)
    if shell == "ours":
        from .part_shell import solve_model  # it reads this module's model and answer: imported here, so neither imports the other first
        return solve_model(model, stated, part_map, stage, began)
    forces = applied_forces(model, stated)
    probes = probe_places(model, stated)
    deck = write_deck(model, stated, forces)
    owned = workdir is None
    folder = Path(tempfile.mkdtemp(prefix="part-")) if owned else Path(workdir)
    folder.mkdir(parents=True, exist_ok=True)
    try:
        (folder / "part.inp").write_text(deck, encoding="utf-8")
        stage("solve")
        try:
            run = run_calculix(folder / "part.inp", ccx=ccx, workdir=folder, timeout_s=SOLVER_TIMEOUT_S, threads=SOLVER_THREADS)
        except CalculixError as exc:
            raise solver_refusal(exc) from exc
        stage("read")
        answer, displacements, points = read_answer(model, stated, forces, run.dat_text, part_map, probes)
    finally:
        if owned:
            shutil.rmtree(folder, ignore_errors=True)
    answer["solver"] = {"name": "CalculiX", "version": run.version, "seconds": round(run.elapsed_s, 3)}
    answer["seconds"] = round(time.perf_counter() - began, 3)
    return Solved(model, stated, forces, displacements, points, answer)


def _same_mesh(model: PartModel, setup: Setup) -> None:
    """A model meshed for another setup is not solved with this one: its elements' regions must be this setup's regions of their
    walls, each group's 0 degree direction its region's projected, and every edge a support or a load names must be followed."""
    index = {wall: k for k, region in enumerate(setup.regions) for wall in region.walls}
    if any(index.get(str(wall)) != int(region) for wall, region in zip(model.wall_of, model.region_of, strict=True)):
        raise ValueError("The mesh was made for regions on other walls")
    for group in model.groups:
        zero = setup.regions[group.section].zero
        projected = zero - (zero @ group.normal) * group.normal
        if not np.allclose(projected / np.linalg.norm(projected), group.reference, atol=1e-12):
            raise ValueError("The mesh was made for another 0 degree direction")
    named = {pair for support in setup.supports for pair in support.on}
    named |= {pair for load in setup.loads if load.kind == "edge force" for pair in load.on}
    if not named <= set(model.edge_lines):
        raise ValueError("The mesh was made for supports and loads on other edges")
    cut = {piece.id: piece for piece in model.pieces}
    if any(cut.get(piece.id) != piece for piece in setup.pieces if (piece.wall, piece.id) in named):
        raise ValueError("The mesh was made for other pieces")
    if model.refine != setup.refine:
        raise ValueError("The mesh was made finer in other places")


def expected_elements(part_map: dict, element_size_mm: float) -> int:
    """About how many elements the map's surfaces take at that size: their area over the square of the size, as `_generate` counts the
    elements a mesh should hold."""
    return math.ceil(sum(float(wall["area_mm2"]) for wall in part_map["walls"]) / element_size_mm**2)


def most_elements_for(most: int, plies, weights=None) -> int:
    """The most elements a part takes under a ceiling of `most` stated for `CEILING_PLIES` plies, `plies` holding each wall's plies
    (`weights` their areas) or each element's: as many when its elements weigh no more than that many plies' on average, and fewer for
    thicker laminates, as many as CalculiX's estimated memory (`calculix.TWIN_MEMORY_FIT`: a + b plies + c plies^2 an element, times
    (elements / 20,000)^d) allows at the ceiling."""
    a, b, c, d = TWIN_MEMORY_FIT
    plies = np.asarray(plies, dtype=float)
    weight = float(np.average(a + b * plies + c * plies**2, weights=weights))
    allowed = a + b * CEILING_PLIES + c * CEILING_PLIES**2
    return most if weight <= allowed else math.floor(most * (allowed / weight) ** (1 / (1 + d)))


def _of_plies(plies) -> str:
    """The plies (each wall's or element's) that lowered the most elements a solve takes, as the words after its number."""
    if plies is None:
        return ""
    low, high = int(np.min(plies)), int(np.max(plies))
    return f" elements of {high} plies" if low == high else f" elements of layups of {low} to {high} plies"


def too_many_elements(elements: int, most: int, element_size_mm: float, about: bool = False, plies=None) -> PartSolveRefused:
    """The refusal of a part whose mesh is larger than a solve here takes, in the solve's own words for a model too large; `plies`
    (each wall's or element's), given when its laminates lowered the most it takes, are said with it."""
    return PartSolveRefused(f"At {element_size_mm:g} mm the part's surfaces {'would take about' if about else 'take'} {elements:,} elements, "
                            f"and a solve here takes at most {most:,}{_of_plies(plies)}: give a larger element size")


def size_within_ceiling(part_map: dict, most: int, plies=None) -> tuple[float, str]:
    """The element size, mm, and where it came from, when the request gives none and a ceiling holds the solve to `most` elements
    (ADR-0169 amendment 1): the rule's (`default_element_size`) when its count at that size is within the ceiling; otherwise the
    smallest size of two figures whose count is `GROWN_SPARE` under it, said with the elements it then puts across the narrowest wall,
    and refused when that is fewer than `FEWEST_ACROSS`. `plies` are the walls' plies when they lowered `most`, said with it."""
    size, rule = default_element_size(part_map)
    expected = expected_elements(part_map, size)
    if expected <= most:
        return size, rule
    area = sum(float(wall["area_mm2"]) for wall in part_map["walls"])
    narrowest = min(float(wall["size_mm"][1]) for wall in part_map["walls"])
    wanted = math.sqrt(area * GROWN_SPARE / most)
    exponent = math.floor(math.log10(wanted)) - 1
    grown = max(float(f"{math.ceil(round(wanted / 10**exponent, 9))}e{exponent}"), size)  # two figures, rounded up
    if narrowest / grown < FEWEST_ACROSS:
        raise PartSolveRefused(f"This part is too large to solve here: within the {most:,}{_of_plies(plies) or ' elements'} a solve here "
                               f"takes, the element size would be {grown:g} mm, and its narrowest wall ({narrowest:g} mm) would be fewer "
                               f"than {FEWEST_ACROSS} elements across")
    return grown, (f"{rule}, gave {size:g} mm and about {expected:,} elements; the size was made larger to stay within the {most:,}"
                   f"{_of_plies(plies) or ' elements'} a solve here takes, to {grown:g} mm, so the narrowest wall is "
                   f"{narrowest / grown:.2g} elements across")


def solver_refusal(exc: CalculixError) -> Exception:
    """CalculiX's failure in plain words (its own text names the job's folder): a solver that is not installed stays a `CalculixError`;
    one that ran out of time, or whose equation solver stopped on a large model (`calculix.KNOWN_FATALS`), asks for larger elements;
    any other stop is most often a part its supports leave free to move."""
    said = str(exc)
    if "not found" in said:
        return exc
    if "did not finish" in said:
        return PartSolveRefused(f"CalculiX did not finish the part within {SOLVER_TIMEOUT_S:g} s: give a larger element size")
    if "GPart_makeYCmap" in said or "ordering the equations" in said:
        return PartSolveRefused("CalculiX's equation solver stopped while ordering the equations, as it does on some large models of "
                                "composite shells: give a larger element size")
    return PartSolveRefused("CalculiX could not solve the part as it is held: most often the supports leave it free to move one way or "
                            "turn about an edge, so add a support or clamp one")


# ------------------------------------------------------------------------------------------------------------------------- the setup

def surface_walls(part_map: dict) -> dict[str, dict]:
    """The map's walls by id, when every one is drawn as a surface: a map that is not one, or a part drawn as solids, is refused before
    its setup is read, since no setup would let this solve take it."""
    if not isinstance(part_map, dict) or part_map.get("schema") != MAP_SCHEMA:
        raise PartSolveRefused(f"The part map is not a part map ({MAP_SCHEMA})")
    listed = part_map.get("walls", [])
    if not isinstance(listed, list) or not all(isinstance(wall, dict) and isinstance(wall.get("id"), str) for wall in listed):
        raise PartSolveRefused("The part map's walls are not a list of walls with ids")
    walls = {wall["id"]: wall for wall in listed}
    solids = [w for w, wall in walls.items() if wall.get("drawn_as") != "mid-surface"]
    blocks = [body.get("id") for body in part_map.get("bodies", []) if isinstance(body, dict) and body.get("is") not in ("surfaces",)]
    if solids or blocks:
        named = ", ".join(solids) if solids else ", ".join(str(b) for b in blocks)
        raise PartSolveRefused(f"This part is drawn as solids ({named}): this solve takes walls drawn as surfaces at their mid-thickness, "
                               "and solids are solved in a later slice")
    if not walls:
        raise PartSolveRefused("The part map holds no wall to solve")
    return walls


def setup_ready(part_map: dict, setup: dict) -> dict:
    """Slice 2's check of the setup against the map (`part_setup.check_part_setup`, ADR-0168): its answer when it is `ready`; a setup
    or a map the check refuses is refused in the check's own sentence, and one it answers `incomplete` names its first problems, as the
    check says them, and how many more there are."""
    try:
        checked = check_part_setup(part_map, setup)
    except PartSetupRefused as exc:
        raise PartSolveRefused(str(exc)) from None
    if checked["state"] != "ready":
        problems = [problem["says"] for problem in checked["problems"]]
        more = len(problems) - PROBLEMS_SAID
        raise PartSolveRefused("The setup is not ready to solve: " + ". ".join(problems[:PROBLEMS_SAID])
                               + (f". The setup's check lists {more} more problem{'s' if more > 1 else ''}" if more > 0 else ""))
    return checked


def read_setup(part_map: dict, setup: dict) -> Setup:
    """The setup read against the map: what the solve needs, each fault refused in a plain sentence. `solve` has slice 2's check
    (`setup_ready`) pass the setup first, so a fault here is one only the solve meets."""
    from anisotropy_engine.library import find_dataset, library_material

    from anisotropy_fea.part_setup import MATERIAL_ID, PartSetupRefused, own_material, read_material, read_piece, read_refine

    walls = surface_walls(part_map)
    if not isinstance(setup, dict) or setup.get("schema") != SETUP_SCHEMA:
        raise PartSolveRefused(f"The setup is not a part setup ({SETUP_SCHEMA})")
    own: dict[str, Lamina] = {}
    for k, stated in enumerate(setup.get("materials") or [], start=1):
        try:
            material = read_material(stated, k)
        except PartSetupRefused as refused:
            raise PartSolveRefused(str(refused)) from None
        made = own_material(material)
        if isinstance(made, str):
            raise PartSolveRefused(f"Material {material.id} ({material.name}) cannot be a ply: {made}")
        own[material.id] = made.lamina

    regions, owner = [], {}
    for k, region in enumerate(_listed(setup, "regions")):
        ident = _text(region.get("id"), f"region {k + 1}'s id")
        listed = region.get("walls")
        if not isinstance(listed, list) or not listed:
            raise PartSolveRefused(f"Region {ident} names no wall")
        for wall in listed:
            if not isinstance(wall, str) or wall not in walls:
                raise PartSolveRefused(f"Region {ident} names wall {wall}, which the part map does not have")
            if wall in owner:
                raise PartSolveRefused(f"Wall {wall} is in two regions, {owner[wall]} and {ident}: a wall takes one layup")
            owner[wall] = ident
        plies = []
        stated_plies = region.get("plies")
        if not isinstance(stated_plies, list) or not stated_plies:
            raise PartSolveRefused(f"Region {ident} lists no ply")
        for n, ply in enumerate(stated_plies, start=1):
            where = f"Region {ident}'s ply {n}"
            if not isinstance(ply, dict):
                raise PartSolveRefused(f"{where} is not a ply")
            material = _text(ply.get("material"), f"{where}'s material")
            dataset = ply.get("dataset")
            if MATERIAL_ID.fullmatch(material):
                if material not in own or dataset is not None:
                    raise PartSolveRefused(f"{where}: {material} is not a material the setup states" if material not in own else
                                           f"{where}: {material} is the setup's own material, which has no dataset")
                angle = _number(ply.get("angle_degrees"), f"{where}'s angle")
                thickness = _number(ply.get("thickness_mm"), f"{where}'s thickness")
                if thickness <= 0:
                    raise PartSolveRefused(f"{where}'s thickness must be more than zero")
                plies.append(Ply(material, own[material], angle, thickness * MM))
                continue
            try:
                record = find_dataset(material, dataset)
            except ValueError:
                raise PartSolveRefused(f"{where}: the material library has no {material}" + (f" with the dataset {dataset}" if dataset else "")) from None
            if record.get("family") == "Sandwich cores":
                raise PartSolveRefused(f"{where} is a core ({material}): this solve takes plies only, and a sandwich is solved in a later slice")
            try:
                lamina = library_material(material, dataset).lamina
            except ValueError:
                raise PartSolveRefused(f"{where}: the library gives {material} no elastic constants for a ply") from None
            angle = _number(ply.get("angle_degrees"), f"{where}'s angle")
            thickness = _number(ply.get("thickness_mm"), f"{where}'s thickness")
            if thickness <= 0:
                raise PartSolveRefused(f"{where}'s thickness must be more than zero")
            plies.append(Ply(material if not dataset else f"{material}/{dataset}", lamina, angle, thickness * MM))
        zero = region.get("zero_degrees")
        if not isinstance(zero, list) or len(zero) != 3:
            raise PartSolveRefused(f"Region {ident}'s zero_degrees is a direction of three numbers, x, y and z")
        zero = np.array([_number(v, f"Region {ident}'s zero_degrees") for v in zero])
        if not np.linalg.norm(zero) > 0:
            raise PartSolveRefused(f"Region {ident}'s zero_degrees has no length")
        regions.append(Region(ident, tuple(listed), tuple(plies), zero / np.linalg.norm(zero)))
    bare = [w for w in walls if w not in owner]
    if bare:
        raise PartSolveRefused(f"{_and(bare)} {'has' if len(bare) == 1 else 'have'} no layup: put {'it' if len(bare) == 1 else 'them'} in a region")

    pieces: dict[str, Piece] = {}
    for k, stated in enumerate(setup.get("pieces") or [], start=1):
        try:
            read = read_piece(stated, k)
        except PartSetupRefused as refused:
            raise PartSolveRefused(str(refused)) from None
        if read.id in pieces:
            raise PartSolveRefused(f"Two pieces are called {read.id}")
        if read.wall not in walls:
            raise PartSolveRefused(f"Piece {read.id} is on wall {read.wall}, which the part map does not have as a surface")
        if read.edge is not None and read.edge not in {e["id"] for e in walls[read.wall]["edges"]}:
            raise PartSolveRefused(f"Piece {read.id} is cut from edge {read.edge} of wall {read.wall}, which has no such edge")
        if read.hole is not None and read.hole not in {h["id"] for h in walls[read.wall].get("holes") or []}:
            raise PartSolveRefused(f"Piece {read.id} is cut from hole {read.hole} of wall {read.wall}, which has no such hole")
        low, high = read.within_mm if read.within_mm is not None else (None, None)
        pieces[read.id] = Piece(read.id, read.wall, read.edge, read.hole, low, high)

    refine = []
    for k, stated in enumerate(setup.get("refine") or [], start=1):
        try:
            read = read_refine(stated, k)
        except PartSetupRefused as refused:
            raise PartSolveRefused(str(refused)) from None
        if read.piece is not None:
            if read.piece not in pieces:
                raise PartSolveRefused(f"{read.id} names piece {read.piece}, which the setup's pieces do not state")
            wall = pieces[read.piece].wall
        else:
            wall = read.wall
            if wall not in walls:
                raise PartSolveRefused(f"{read.id} is on wall {wall}, which the part map does not have as a surface")
            if read.edge is not None and read.edge not in {e["id"] for e in walls[wall]["edges"]}:
                raise PartSolveRefused(f"{read.id} names edge {read.edge} of wall {wall}, which has no such edge")
            if read.hole is not None and read.hole not in {h["id"] for h in walls[wall].get("holes") or []}:
                raise PartSolveRefused(f"{read.id} names hole {read.hole} of wall {wall}, which has no such hole")
        refine.append(Refine(read.id, wall, read.edge, read.hole, read.piece, read.size_mm))

    def edge(item, where: str) -> tuple[str, str]:
        if isinstance(item, dict) and set(item) == {"piece"}:
            piece = pieces.get(item["piece"]) if isinstance(item["piece"], str) else None
            if piece is None:
                raise PartSolveRefused(f"{where} names piece {item['piece']}, which the setup's pieces do not state")
            return piece.wall, piece.id
        if not isinstance(item, dict) or set(item) != {"wall", "edge"}:
            raise PartSolveRefused(f"{where} names an edge as {{\"wall\": ..., \"edge\": ...}}")
        wall, ident = item["wall"], item["edge"]
        if not isinstance(wall, str) or wall not in walls:
            raise PartSolveRefused(f"{where} names wall {wall}, which the part map does not have")
        if not isinstance(ident, str) or ident not in {e["id"] for e in walls[wall]["edges"]}:
            raise PartSolveRefused(f"{where} names edge {ident} of wall {wall}, which has no such edge")
        return wall, ident

    supports, seen = [], set()
    for k, support in enumerate(_listed(setup, "supports")):
        ident = _text(support.get("id"), f"support {k + 1}'s id")
        if ident in seen:
            raise PartSolveRefused(f"Two supports are called {ident}")
        seen.add(ident)
        holds = support.get("holds")
        if holds not in HOLDS:
            raise PartSolveRefused(f"Support {ident} holds its edges clamped or pinned, not {holds!r}")
        on = support.get("on")
        if not isinstance(on, list) or not on:
            raise PartSolveRefused(f"Support {ident} names no edge")
        pairs = tuple(edge(item, f"Support {ident}") for item in on)
        if len(set(pairs)) != len(pairs):
            raise PartSolveRefused(f"Support {ident} names an edge twice")
        supports.append(Support(ident, pairs, holds))
    if not supports:
        raise PartSolveRefused("The setup holds the part nowhere: a solve needs at least one support")

    loads, seen = [], set()
    for k, load in enumerate(_listed(setup, "loads")):
        ident = _text(load.get("id"), f"load {k + 1}'s id")
        if ident in seen:
            raise PartSolveRefused(f"Two loads are called {ident}")
        seen.add(ident)
        kind, on = load.get("is"), load.get("on")
        if kind == "point force":
            wall = load.get("wall")
            if not isinstance(wall, str) or wall not in walls:
                raise PartSolveRefused(f"Load {ident} is on wall {wall}, which the part map does not have")
            force = _point_m(load.get("force_N"), f"Load {ident}'s force_N", 1.0)
            if not np.linalg.norm(force) > 0:
                raise PartSolveRefused(f"Load {ident}'s force is zero")
            loads.append(Load(ident, kind, (wall,), force_N=force, at_m=_point_m(load.get("at_mm"), f"Load {ident}'s at_mm")))
            continue
        if not isinstance(on, list) or not on:
            raise PartSolveRefused(f"Load {ident} is put on nothing")
        if kind == "edge force":
            pairs = tuple(edge(item, f"Load {ident}") for item in on)
            if len(set(pairs)) != len(pairs):
                raise PartSolveRefused(f"Load {ident} names an edge twice")
            force = load.get("force_N")
            if not isinstance(force, list) or len(force) != 3:
                raise PartSolveRefused(f"Load {ident}'s force_N is three numbers, newtons along x, y and z")
            force = np.array([_number(v, f"Load {ident}'s force") for v in force])
            if not np.linalg.norm(force) > 0:
                raise PartSolveRefused(f"Load {ident}'s force is zero")
            loads.append(Load(ident, kind, pairs, force_N=force))
        elif kind == "pressure":
            for wall in on:
                if not isinstance(wall, str) or wall not in walls:
                    raise PartSolveRefused(f"Load {ident} names wall {wall}, which the part map does not have")
            if len(set(on)) != len(on):
                raise PartSolveRefused(f"Load {ident} names a wall twice")
            pressure = _number(load.get("pressure_kPa"), f"Load {ident}'s pressure")
            if pressure <= 0:
                raise PartSolveRefused(f"Load {ident}'s pressure must be more than zero; pushes_on says which side it pushes")
            if load.get("pushes_on") not in SIDES:
                raise PartSolveRefused(f"Load {ident} pushes on side_a or side_b")
            loads.append(Load(ident, kind, tuple(on), pressure_Pa=pressure * KPA, pushes_on=load["pushes_on"]))
        else:
            raise PartSolveRefused(f"Load {ident} is an edge force, a point force or a pressure, not {kind!r}")
    if not loads:
        raise PartSolveRefused("The setup puts no load on the part")
    probes = []
    for k, probe in enumerate(setup.get("probes") or []):
        ident = _text(probe.get("id") if isinstance(probe, dict) else None, f"probe {k + 1}'s id")
        wall = probe.get("wall")
        if not isinstance(wall, str) or wall not in walls:
            raise PartSolveRefused(f"Probe {ident} is on wall {wall}, which the part map does not have")
        probes.append(Probe(ident, probe.get("name"), wall, _point_m(probe.get("at_mm"), f"Probe {ident}'s at_mm")))
    if len({probe.id for probe in probes}) != len(probes):
        raise PartSolveRefused("Two probes have one id")

    criterion = setup.get("criterion")
    criterion = DEFAULT_CRITERION if criterion is None else criterion.replace("-", "_") if isinstance(criterion, str) else criterion
    if criterion not in CRITERIA:
        raise PartSolveRefused(f"The setup's criterion is one of {', '.join(name.replace('_', '-') for name in CRITERIA)}")
    if criterion == "tsai_wu":  # as slice 2's check (part_setup._criterion) says it
        raise PartSolveRefused("Tsai-Wu needs the interaction term f12*, measured or assumed, and a setup has no place to state it yet: "
                               "choose max-stress or tsai-hill")
    for region in regions:
        for n, ply in enumerate(region.plies, start=1):
            if criterion == "max_strain" and ply.lamina.strain_limits is None:
                raise PartSolveRefused(f"Region {region.id}'s ply {n}: maximum strain needs each ply's strain limits, which the library "
                                       f"does not state for {ply.material}: choose max-stress or tsai-hill")
    return Setup(tuple(regions), tuple(supports), tuple(loads), criterion, tuple(probes), tuple(pieces.values()), tuple(refine))


def _point_m(value, what: str, unit: float = MM) -> np.ndarray:
    """Three numbers, x, y and z, times `unit`: a point stated in millimetres, in metres."""
    if not isinstance(value, list) or len(value) != 3:
        raise PartSolveRefused(f"{what} is three numbers, along x, y and z")
    return np.array([_number(v, what) for v in value]) * unit


def _listed(setup: dict, key: str) -> list:
    value = setup.get(key)
    if not isinstance(value, list) or not all(isinstance(item, dict) for item in value):
        raise PartSolveRefused(f"The setup's {key} is a list")
    return value


def _text(value, what: str) -> str:
    if not isinstance(value, str) or not value:
        raise PartSolveRefused(f"{what[0].upper()}{what[1:]} is missing")
    return value


def _number(value, what: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise PartSolveRefused(f"{what[0].upper()}{what[1:]} is not a number")
    return float(value)


def _and(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


# ------------------------------------------------------------------------------------------------------------------------- the model

def default_element_size(part_map: dict) -> tuple[float, str]:
    """The element size, mm, when the request gives none: the part's area over `TARGET_ELEMENTS` elements, at most a
    `ACROSS_NARROWEST`th of its narrowest wall, kept to two significant figures and rounded down."""
    walls = part_map["walls"]
    area = sum(float(wall["area_mm2"]) for wall in walls)
    narrowest = min(float(wall["size_mm"][1]) for wall in walls)
    size = min(math.sqrt(area / TARGET_ELEMENTS), narrowest / ACROSS_NARROWEST)
    exponent = math.floor(math.log10(size)) - 1
    size = float(f"{math.floor(size / 10**exponent)}e{exponent}")  # two figures, rounded down, written as they read (1.4, not 1.4000000000000001)
    return size, (f"the part's {area:.6g} mm2 over about {TARGET_ELEMENTS} elements, and at least {ACROSS_NARROWEST} across its narrowest "
                  f"wall ({narrowest:.6g} mm), to two figures")


def build_model(step_path: Path, part_map: dict, setup: Setup, element_size_mm: float | None, size_rule: str | None = None) -> PartModel:
    """Read the file again, check it against the map, cut the surfaces where they meet, mesh them and orient every element. Without a
    size, the rule's (`default_element_size`); `size_rule` says where a size given here came from, None for the request."""
    data = step_path.read_bytes()
    if not data.lstrip(b"\xef\xbb\xbf \t\r\n").startswith(HEADER):
        raise PartSolveRefused("This is not a STEP file: a STEP file begins with ISO-10303-21;")
    try:
        plain, whole = _plain(data)
        if not whole:
            raise PartSolveRefused(NOT_READ)
        _refuse_numbers(plain)
    except PlateStepRefused as exc:
        raise PartSolveRefused(str(exc)) from None
    if step_path.suffix.lower() not in (".step", ".stp"):
        raise PartSolveRefused("A STEP file's name ends in .step or .stp")
    if element_size_mm is None:
        element_size_mm, size_rule = default_element_size(part_map)

    gmsh = _gmsh()
    owned = not gmsh.isInitialized()
    if owned:
        gmsh.initialize()
    before = gmsh.option.getString("Geometry.OCCTargetUnit")
    labels = gmsh.option.getNumber("Geometry.OCCImportLabels")
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.option.setNumber("General.Verbosity", 0)
        gmsh.option.setString("Geometry.OCCTargetUnit", "MM")  # as the map read it
        gmsh.option.setNumber("Geometry.OCCImportLabels", 0)  # no names are needed, and without them the kernel opens no other file
        for name in ("part-as-drawn", "part-solved"):
            gmsh.model.add(name)
            try:
                with _quiet():
                    gmsh.model.occ.importShapes(str(step_path), highestDimOnly=False)
                gmsh.model.occ.synchronize()
            except Exception as exc:  # the kernel's own failure: a plain refusal, the cause chained for the log
                raise PartSolveRefused(NOT_READ) from exc
        gmsh.model.setCurrent("part-as-drawn")
        _check_against_map(gmsh, part_map)
        try:
            return _mesh_part(gmsh, part_map, setup, element_size_mm, size_rule)
        except PartSolveRefused:
            raise
        except Exception as exc:  # none of the kernel's words reach a refusal
            raise PartSolveRefused("The part's surfaces could not be meshed") from exc
    finally:
        gmsh.option.setString("Geometry.OCCTargetUnit", before)
        gmsh.option.setNumber("Geometry.OCCImportLabels", labels)
        if owned:
            gmsh.finalize()
        else:
            for name in ("part-as-drawn", "part-solved"):
                try:
                    gmsh.model.setCurrent(name)
                    gmsh.model.remove()
                except Exception:  # noqa: S110  a model that was never added
                    pass


def _check_against_map(gmsh, part_map: dict) -> None:
    """Every wall's face has the map's area and every edge's curves its length, in the file as the kernel reads it now."""
    model = gmsh.model
    if model.getEntities(3):
        raise PartSolveRefused("This file holds solids: this solve takes walls drawn as surfaces at their mid-thickness, and solids are "
                               "solved in a later slice")
    faces = {tag for _, tag in model.getEntities(2)}
    curves = {tag for _, tag in model.getEntities(1)}
    mapped = set()
    for wall in part_map["walls"]:
        if len(wall["side_a"]["faces"]) != 1:  # a surface wall is one face (part_map._write_sheets)
            raise PartSolveRefused(f"The part map's wall {wall['id']} is not one surface. Map the file again")
        (face,) = wall["side_a"]["faces"]
        mapped.add(face)
        if face not in faces or not _agrees(float(model.occ.getMass(2, face)), float(wall["area_mm2"])):
            raise PartSolveRefused(f"The file does not match its part map: wall {wall['id']} is not where the map put it. Map the file again")
        for edge in wall["edges"]:
            if not set(edge["curves"]) <= curves or not _agrees(sum(float(model.occ.getMass(1, c)) for c in edge["curves"]), float(edge["length_mm"])):
                raise PartSolveRefused(f"The file does not match its part map: edge {edge['id']} of wall {wall['id']} is not where the map "
                                       "put it. Map the file again")
    if mapped != faces:
        raise PartSolveRefused("The file does not match its part map: it holds surfaces the map does not. Map the file again")


def _agrees(measured: float, mapped: float) -> bool:
    return abs(measured - mapped) <= AREA_SHARE * abs(mapped) + MAP_ROUNDING


def _mesh_part(gmsh, part_map: dict, setup: Setup, element_size_mm: float, size_rule: str | None) -> PartModel:
    model, occ = gmsh.model, gmsh.model.occ
    walls = {wall["id"]: wall for wall in part_map["walls"]}
    face_of = {wall["side_a"]["faces"][0]: wall["id"] for wall in walls.values()}
    low, high = np.split(np.asarray(model.getBoundingBox(-1, -1), dtype=float), 2)
    near = max(TOUCH_MM, 1e-6 * float(np.linalg.norm(high - low)))  # a point this close to a face or a curve lies on it

    # The pieces a support or a load names: where each box's faces cross its edge or hole, on the drawn model's curves (ADR-0187).
    wanted = {pair for support in setup.supports for pair in support.on}
    wanted |= {pair for load in setup.loads if load.kind == "edge force" for pair in load.on}
    refined_pieces = {item.piece for item in setup.refine if item.piece is not None}
    used_pieces = tuple(piece for piece in setup.pieces if (piece.wall, piece.id) in wanted or piece.id in refined_pieces)
    piece_length, cuts = {}, []
    model.setCurrent("part-as-drawn")
    for piece in used_pieces:
        base = _piece_base(walls, piece)
        length = float(base["length_mm"])
        if piece.low_mm is not None:
            length = 0.0
            for curve in base["curves"]:
                spans, points = _inside_spans(model, curve, piece, near)
                length += sum(_curve_length(model, curve, a, b) for a, b in spans)
                cuts += [p for p in points if all(float(np.linalg.norm(p - q)) > near for q in cuts)]
        if length <= near:
            raise PartSolveRefused(f"Piece {piece.id}'s box holds none of {_base_words(piece)}: state a box round the part of it the piece is")
        piece_length[piece.id] = length

    # Cut every surface where another meets it, so that the mesh shares nodes along each seam, and at each piece's ends.
    model.setCurrent("part-solved")
    if len(face_of) > 1 or cuts:
        occ.fragment([(2, tag) for tag in sorted(face_of)], [(0, occ.addPoint(*p)) for p in cuts])
        occ.synchronize()
    pieces = [tag for _, tag in model.getEntities(2)]
    _generate(gmsh, element_size_mm, _refined_curves(model, walls, setup, used_pieces, piece_length, near))

    node_tags, coords, _ = model.mesh.getNodes()
    index = {int(tag): k for k, tag in enumerate(node_tags)}
    nodes_mm = np.asarray(coords, dtype=float).reshape(-1, 3)
    quads, piece_of = [], []
    for piece in pieces:
        types, _, connectivity = model.mesh.getElements(2, piece)
        if [int(t) for t in types] != [3]:
            raise PartSolveRefused("The part's surfaces could not be meshed with quadrilaterals only")
        quads.append(np.vectorize(index.__getitem__)(np.asarray(connectivity[0], dtype=np.int64).reshape(-1, 4)))
        piece_of += [piece] * len(quads[-1])
    quads = np.vstack(quads)
    piece_of = np.asarray(piece_of)
    # Each piece's wall: the face it lies on, measured at a point of the piece near one of its elements' middle.
    probe = {}
    for piece in pieces:
        first = int(np.nonzero(piece_of == piece)[0][0])
        on, _ = model.getClosestPoint(2, piece, list(nodes_mm[quads[first]].mean(axis=0)))
        probe[piece] = np.asarray(on, dtype=float)
    curve_points = {}
    for _, curve in model.getEntities(1):
        lo, hi = model.getParametrizationBounds(1, curve)
        curve_points[curve] = np.asarray(model.getValue(1, curve, [lo[0], (lo[0] + hi[0]) / 2, hi[0]]), dtype=float).reshape(3, 3)
    lines = {}
    for curve in curve_points:
        types, _, connectivity = model.mesh.getElements(1, curve)
        if [int(t) for t in types] != [1]:
            raise PartSolveRefused("The part's edges could not be meshed")
        lines[curve] = np.vectorize(index.__getitem__)(np.asarray(connectivity[0], dtype=np.int64).reshape(-1, 2))

    model.setCurrent("part-as-drawn")
    wall_of_piece = {}
    for piece, point in probe.items():
        found = [face for face in face_of if _distance(model, 2, face, point) <= near]
        if len(found) != 1:
            names = _and([face_of[f] for f in found]) if found else None
            raise PartSolveRefused(f"Walls {names} lie on top of each other: two surfaces drawn in one place" if names and len(found) > 1
                                   else "A piece of the cut surfaces lies on no wall of the map")
        wall_of_piece[piece] = face_of[found[0]]
    wall_of = np.array([wall_of_piece[p] for p in piece_of], dtype=object)
    # Order every element's corners so that its normal points out of its wall's side A, as the kernel's face normal says it lies.
    corner = nodes_mm[quads]
    normal = np.cross(corner[:, 2] - corner[:, 0], corner[:, 3] - corner[:, 1])
    if (np.linalg.norm(normal, axis=1) <= 1e-12 * element_size_mm**2).any():
        raise PartSolveRefused("The mesh has an element without area")
    for k, wall in enumerate(wall_of):
        face = walls[wall]["side_a"]["faces"][0]
        _, uv = model.getClosestPoint(2, face, list(corner[k].mean(axis=0)))
        kernel = np.asarray(model.getNormal(face, list(uv)), dtype=float)
        out_of_a = kernel if walls[wall]["side_a"]["along_normal"] else -kernel
        if float(normal[k] @ out_of_a) < 0:
            quads[k] = quads[k][::-1]
    # Each loaded or supported edge or piece: the curves of the cut model that lie along its own curves (and in its box).
    by_id = {piece.id: piece for piece in used_pieces}
    edge_curves = {}
    for wall, ident in sorted(wanted):
        piece = by_id.get(ident)
        edge = _piece_base(walls, piece) if piece is not None else next(e for e in walls[wall]["edges"] if e["id"] == ident)
        found = _along(model, curve_points, edge["curves"], piece, near)
        total = sum(float(np.linalg.norm(np.diff(nodes_mm[lines[c]], axis=1), axis=2).sum()) for c in found)
        length = piece_length[ident] if piece is not None else float(edge["length_mm"])
        if not found or abs(total - length) > 0.01 * length:
            raise PartSolveRefused(f"{'Piece ' + ident if piece is not None else f'Edge {ident} of wall {wall}'} could not be followed "
                                   "through the mesh")
        edge_curves[(wall, ident)] = found
    holes = _holes_meshed(model, walls, curve_points, lines, nodes_mm, near)
    model.setCurrent("part-solved")

    used = np.unique(quads)
    renumber = np.full(nodes_mm.shape[0], -1, dtype=np.int64)
    renumber[used] = np.arange(used.size)
    shell = ShellMesh(nodes=nodes_mm[used] * MM, elements=renumber[quads], element_sets={})
    mesh = quadratic(shell)
    middle = {}
    for element in mesh.elements:
        for k in range(4):
            a, b = int(element[k]), int(element[(k + 1) % 4])
            middle[(min(a, b), max(a, b))] = int(element[4 + k])
    edge_lines = {}
    for pair, found in edge_curves.items():
        segments = []
        for curve in found:
            for a, b in renumber[lines[curve]].tolist():
                if (min(a, b), max(a, b)) not in middle:
                    raise PartSolveRefused(f"Edge {pair[1]} of wall {pair[0]} could not be followed through the mesh")
                segments.append((a, middle[(min(a, b), max(a, b))], b))
        edge_lines[pair] = np.asarray(segments, dtype=np.int64)

    region_index = {wall: k for k, region in enumerate(setup.regions) for wall in region.walls}
    region_of = np.array([region_index[w] for w in wall_of], dtype=np.int64)
    corner = mesh.nodes[mesh.elements[:, :4]]
    normals = np.cross(corner[:, 2] - corner[:, 0], corner[:, 3] - corner[:, 1])
    normals /= np.linalg.norm(normals, axis=1)[:, None]
    groups, group_of = orientation_groups(normals, region_of, wall_of, setup.regions)
    return PartModel(mesh=mesh, wall_of=wall_of, region_of=region_of, group_of=group_of, groups=groups, normals=normals,
                     edge_lines=edge_lines, element_size_mm=float(element_size_mm), size_rule=size_rule,
                     centre=mesh.nodes.mean(axis=0), holes=holes, pieces=used_pieces, refine=setup.refine)


REFINE_BAND = 2.0  # a refined curve's elements keep their size this many of them away from it
REFINE_GROWTH = 3.0  # and grow back to the solve's size over this many of the solve's elements


def _along(model, curve_points: dict, originals, piece: Piece | None, near: float) -> list[int]:
    """The cut model's curves, each by its ends and middle (`curve_points`), that lie along the drawn curves `originals`, and in the
    piece's box when there is one. The drawn model is current."""
    return [curve for curve, points in curve_points.items()
            if any(all(_distance(model, 1, original, p) <= near for p in points) for original in originals)
            and (piece is None or piece.low_mm is None or _in_box(points, piece, 2 * near).all())]


def _refined_curves(model, walls: dict, setup: Setup, pieces: tuple[Piece, ...], piece_length: dict, near: float) -> list[tuple[list[int], float, float]]:
    """Each place the setup makes the mesh finer (ADR-0188) as the cut model's curves along it, its size and its length (mm). The cut
    model is current, and stays so."""
    if not setup.refine:
        return []
    curve_points = {}
    for _, curve in model.getEntities(1):
        lo, hi = model.getParametrizationBounds(1, curve)
        curve_points[curve] = np.asarray(model.getValue(1, curve, [lo[0], (lo[0] + hi[0]) / 2, hi[0]]), dtype=float).reshape(3, 3)
    by_id = {piece.id: piece for piece in pieces}
    places = []
    model.setCurrent("part-as-drawn")
    for item in setup.refine:
        piece = by_id.get(item.piece) if item.piece is not None else None
        if piece is not None:
            base, length = _piece_base(walls, piece), piece_length[piece.id]
        elif item.edge is not None:
            base = next(e for e in walls[item.wall]["edges"] if e["id"] == item.edge)
            length = float(base["length_mm"])
        else:
            base = _piece_base(walls, Piece(item.id, item.wall, None, item.hole, None, None))
            length = float(base["length_mm"])
        found = _along(model, curve_points, base["curves"], piece, near)
        if not found:
            raise PartSolveRefused(f"{item.id}'s place could not be followed through the cut surfaces")
        places.append((found, item.size_mm, length))
    model.setCurrent("part-solved")
    return places


def refined_mesh(model: PartModel) -> dict:
    """Where the mesh was made finer, for a result's `mesh` (ADR-0188): `refined`, each place's id, where and size; nothing for a mesh of
    one size everywhere, whose result is as it was."""
    if not model.refine:
        return {}
    return {"refined": [{"id": item.id, "on": f"piece {item.piece}" if item.piece is not None else
                         f"edge {item.edge} of {item.wall}" if item.edge is not None else f"hole {item.hole} of {item.wall}",
                         "size_mm": item.size_mm} for item in model.refine]}


def refined_count(area: float, size: float, places: list[tuple[list[int], float, float]]) -> float:
    """About how many elements of `size` the area holds with each place made finer (`_size_fields`): within the band d of a curve
    of length L the elements are s across, then grow linearly to S over T, which holds L*T/(s*S) of them; the bands are taken on one
    side of each curve and apart from each other, as an estimate the count's check is loose enough to take."""
    count = area / size**2
    for _, s, length in places:
        if s >= size:
            continue
        band, growth = REFINE_BAND * s, REFINE_GROWTH * size
        count += length * (band / s**2 + growth / (s * size) - (band + growth) / size**2)
    return count


def _size_fields(gmsh, size: float, places: list[tuple[list[int], float, float]], scale: float) -> None:
    """The size field of the places made finer (see the module), every size times `scale` (2 for a mesh made twice as coarse and
    split); none when there are none."""
    field = gmsh.model.mesh.field
    for tag in field.list():
        field.remove(tag)
    thresholds = []
    for curves, s, _ in places:
        if s >= size:
            continue
        distance = field.add("Distance")
        field.setNumbers(distance, "CurvesList", curves)
        field.setNumber(distance, "Sampling", 100)
        threshold = field.add("Threshold")
        field.setNumber(threshold, "InField", distance)
        field.setNumber(threshold, "SizeMin", scale * s)
        field.setNumber(threshold, "SizeMax", scale * size)
        field.setNumber(threshold, "DistMin", REFINE_BAND * s)
        field.setNumber(threshold, "DistMax", REFINE_BAND * s + REFINE_GROWTH * size)
        thresholds.append(threshold)
    if thresholds:
        finest = field.add("Min")
        field.setNumbers(finest, "FieldsList", thresholds)
        field.setAsBackgroundMesh(finest)


CUT_SAMPLES = 512  # points along each curve where a piece's box is looked for: a box face crossed twice within 1/512 of it is missed
BOX_TOLERANCE_MM = 1e-6  # a point a nanometre outside a piece's box is in it, as the setup's sizes are rounded (`part_setup.SIZE_TOLERANCE_MM`)
CUT_HALVINGS = 60  # halvings of the parameter step that closes in on a crossing: far below a nanometre on any part


def _piece_base(walls: dict, piece: Piece) -> dict:
    """The map's edge or hole a piece is cut from, as {"curves", "length_mm"}: a hole's length is its curves' together, measured on the
    drawn model by `_inside_spans` when the piece has a box, so a hole's own length is needed only for a piece without one."""
    wall = walls[piece.wall]
    if piece.edge is not None:
        return next(e for e in wall["edges"] if e["id"] == piece.edge)
    hole = next(h for h in wall.get("holes") or [] if h["id"] == piece.hole)
    if hole.get("is") == "round":
        length = math.pi * float(hole["diameter_mm"])
    else:
        length = float(hole.get("perimeter_mm") or 2 * sum(float(v) for v in hole.get("size_mm") or []))
    return {"curves": hole["curves"], "length_mm": length}


def _base_words(piece: Piece) -> str:
    return f"edge {piece.edge} of wall {piece.wall}" if piece.edge is not None else f"hole {piece.hole} of wall {piece.wall}"


def _in_box(points: np.ndarray, piece: Piece, tolerance: float) -> np.ndarray:
    low, high = np.asarray(piece.low_mm, dtype=float) - tolerance, np.asarray(piece.high_mm, dtype=float) + tolerance
    return ((points >= low) & (points <= high)).all(axis=-1)


def _inside_spans(model, curve: int, piece: Piece, near: float) -> tuple[list[tuple[float, float]], list[np.ndarray]]:
    """The parameter spans of a drawn curve that lie in a piece's box, and the points where the curve crosses the box's faces, other
    than its own ends: sampled at `CUT_SAMPLES` points and each crossing closed in on by halving. A point within `BOX_TOLERANCE_MM` of
    the box is in it, so a curve lying in a box's face is in the box, and the cut lies that close to the face; a crossing within `near`
    of a curve's end is the end itself, and needs no cut."""
    lo, hi = (float(b[0]) for b in model.getParametrizationBounds(1, curve))
    t = np.linspace(lo, hi, CUT_SAMPLES + 1)

    def at(values) -> np.ndarray:
        return np.asarray(model.getValue(1, curve, list(values)), dtype=float).reshape(-1, 3)

    inside = _in_box(at(t), piece, BOX_TOLERANCE_MM)
    crossings = []
    for k in np.nonzero(inside[:-1] != inside[1:])[0]:
        a, b = float(t[k]), float(t[k + 1])
        for _ in range(CUT_HALVINGS):
            middle = (a + b) / 2
            if _in_box(at([middle]), piece, BOX_TOLERANCE_MM)[0] == inside[k]:
                a = middle
            else:
                b = middle
        crossings.append((a + b) / 2)
    edges = [lo, *crossings, hi]
    spans = [(a, b) for n, (a, b) in enumerate(zip(edges[:-1], edges[1:], strict=True)) if bool(inside[0]) == (n % 2 == 0)]
    ends = at([lo, hi])
    points = [p for p in at(crossings) if np.linalg.norm(ends - p, axis=1).min() > near] if crossings else []
    return spans, points


def _curve_length(model, curve: int, a: float, b: float, samples: int = 256) -> float:
    points = np.asarray(model.getValue(1, curve, list(np.linspace(a, b, samples + 1))), dtype=float).reshape(-1, 3)
    return float(np.linalg.norm(np.diff(points, axis=0), axis=1).sum())


def _holes_meshed(model, walls: dict, curve_points: dict, lines: dict, nodes_mm: np.ndarray, near: float) -> list[dict]:
    """Every hole of the map as the mesh holds it: the cut model's curves that lie along the hole's own curves (as a loaded edge's are
    found), and the element edges on them. The drawn model is current. A curve is tried only when it lies within the hole's reach of
    its centre, so a part with many curves is not measured curve by curve against every hole."""
    found_holes = []
    for wall in walls.values():
        for hole in wall.get("holes") or []:
            centre = np.asarray(hole["centre_mm"], dtype=float)
            across = float(hole["diameter_mm"]) if hole.get("is") == "round" else float(min(hole["size_mm"]))
            reach = (float(hole["diameter_mm"]) if hole.get("is") == "round" else float(max(hole["size_mm"]))) + near
            found = [curve for curve, points in curve_points.items()
                     if (np.linalg.norm(points - centre, axis=1) <= reach).all()
                     and any(all(_distance(model, 1, original, p) <= near for p in points) for original in hole["curves"])]
            if not found:  # no curve of the cut model lies along it: it is not measured, rather than said to have no elements
                continue
            segments = np.vstack([lines[c] for c in found])
            found_holes.append({"wall": wall["id"], "hole": hole["id"], "is": hole.get("is"), "across_mm": across,
                                "half_mm": (reach - near) / 2, "centre_mm": centre, "elements": int(len(segments)),
                                "perimeter_mm": float(np.linalg.norm(nodes_mm[segments[:, 1]] - nodes_mm[segments[:, 0]], axis=1).sum())})
    return found_holes


def _distance(model, dim: int, tag: int, point: np.ndarray) -> float:
    """How far `point` lies from the entity. The kernel projects a point onto a face's untrimmed surface, so a point of one flat wall
    is at no distance from every other wall in its plane (a wall cut into zones, a flange beside a box's cover): a point whose
    projection falls outside the face's trimmed outline is not on that face, as `part_map` judges a facing (`isInside` on the
    projection's parameters)."""
    reached, uv = model.getClosestPoint(dim, tag, list(point))
    if dim == 2 and not model.isInside(2, tag, list(uv), parametric=True):
        return math.inf
    return float(np.linalg.norm(np.asarray(reached, dtype=float) - point))


def _generate(gmsh, size_mm: float, places: list[tuple[list[int], float, float]] | None = None) -> None:
    """Quadrilaterals of about `size_mm`, the first of `MESHINGS` that makes them well: frontal-Delaunay for quadrilaterals with
    full-quad Blossom recombination, then with plain Blossom; then frontal-Delaunay with Blossom, which meshes a closed surface such as
    a tube's that the first two cannot (the first refuses one, the second leaves a few elements wrapped round it); last, the wing's way
    (`wing_shape._mesh`), every element split into quadrilaterals from a mesh twice as coarse, which always gives quadrilaterals and
    shapes them less well. A mesh is taken when it holds only quadrilaterals, none turned inside out or nearly flat (Gmsh's minimum
    scaled Jacobian above `LEAST_QUALITY`), and about as many as the area holds at that size (`COUNT_WITHIN`). `places` are the curves
    made finer, each with its size and length (ADR-0188, `_size_fields`)."""
    option, mesh = gmsh.option, gmsh.model.mesh
    option.setNumber("Mesh.MeshSizeFromPoints", 0)
    option.setNumber("Mesh.MeshSizeFromCurvature", 0)
    option.setNumber("Mesh.RecombineAll", 1)
    area = sum(float(gmsh.model.occ.getMass(2, tag)) for _, tag in gmsh.model.getEntities(2))
    places = places or []
    expected = refined_count(area, size_mm, places)
    finest = min([size_mm, *(s for _, s, _ in places)])
    for algorithm, recombination, subdivision in MESHINGS:
        mesh.clear()
        coarse = 2.0 if subdivision else 1.0
        _size_fields(gmsh, size_mm, places, coarse)
        option.setNumber("Mesh.Algorithm", algorithm)
        option.setNumber("Mesh.MeshSizeMin", coarse * finest)
        option.setNumber("Mesh.MeshSizeMax", coarse * size_mm)
        option.setNumber("Mesh.RecombinationAlgorithm", recombination)
        option.setNumber("Mesh.SubdivisionAlgorithm", subdivision)
        try:
            with _quiet():
                mesh.generate(2)
        except Exception:  # noqa: S112  the kernel cannot mesh the surfaces this way: the next way is tried
            continue
        types, tags, _ = mesh.getElements(2)
        if [int(t) for t in types] != [3]:
            continue
        quality = np.asarray(mesh.getElementQualities(list(tags[0]), "minSICN"), dtype=float)
        if quality.min() > LEAST_QUALITY and COUNT_WITHIN[0] <= len(tags[0]) / expected <= COUNT_WITHIN[1]:
            return
    raise PartSolveRefused(f"The part's surfaces could not be meshed with well-shaped quadrilaterals of {size_mm:g} mm: try another "
                           "element size")


def orientation_groups(normals: np.ndarray, region_of: np.ndarray, wall_of: np.ndarray, regions: tuple[Region, ...],
                       step_deg: float = ANGLE_STEP_DEG) -> tuple[list[Group], np.ndarray]:
    """Elements of one region whose normals agree within half of `step_deg`, each group with the region's 0 degree direction
    projected onto its plane (see the module). A wall where that direction comes within `ZERO_LEANS_DEGREES` of an element's normal
    is refused."""
    leans = math.cos(math.radians(ZERO_LEANS_DEGREES))
    tight = math.cos(math.radians(step_deg / 2))
    groups: list[Group] = []
    group_of = np.empty(len(normals), dtype=np.int64)
    seeds: dict[int, list[int]] = defaultdict(list)  # region -> its groups
    for k, n in enumerate(normals):
        region = regions[region_of[k]]
        if abs(float(region.zero @ n)) > leans:
            raise PartSolveRefused(f"Wall {wall_of[k]}: region {region.id}'s 0 degree direction lies within {ZERO_LEANS_DEGREES:g} degrees "
                                   "of the wall's normal, so it gives the wall no fibre direction. State a direction along the wall")
        for g in seeds[region_of[k]]:
            if float(groups[g].normal @ n) > tight:
                group_of[k] = g
                break
        else:
            reference = region.zero - (region.zero @ n) * n
            groups.append(Group(name=f"G{len(groups) + 1}", section=int(region_of[k]), normal=n.copy(),
                                reference=reference / np.linalg.norm(reference), members=np.zeros(0, dtype=np.int64)))
            seeds[region_of[k]].append(len(groups) - 1)
            group_of[k] = len(groups) - 1
    groups = [Group(g.name, g.section, g.normal, g.reference, np.nonzero(group_of == k)[0]) for k, g in enumerate(groups)]
    return groups, group_of


# ------------------------------------------------------------------------------------------------------------------------- the loads

@dataclass(frozen=True)
class Placed:
    """A point stated on a wall, on its mesh: the element that holds it, the place in the element (xi, eta, each from -1 to 1), the
    point of the element's mid-surface there (m) and how far the point stated lies from it (m)."""

    element: int
    xi: float
    eta: float
    point: np.ndarray
    off_m: float

    @property
    def shape(self) -> np.ndarray:
        return serendipity(self.xi, self.eta)[0]


@dataclass(frozen=True)
class Applied:
    nodal: np.ndarray  # (n, 3) N: every load as nodal forces, the pressure's consistent ones included; the deck's *CLOAD
    by_load: dict[str, np.ndarray]  # load id -> its total force, N
    points: dict[str, Placed] = field(default_factory=dict)  # a point force's id -> where it went on


def applied_forces(model: PartModel, setup: Setup) -> Applied:
    """Each load as nodal forces: an edge force as the consistent forces of a uniform line load over its edges' whole length (1/6,
    4/6 and 1/6 of each element edge's share); a point force as each node of the element that holds its point getting its shape
    function there times the force (`place_on_wall`); a pressure as its consistent forces over each element (three by three Gauss
    points of the eight shape functions), on the side `pushes_on` names."""
    mesh = model.mesh
    nodal = np.zeros(mesh.nodes.shape)
    by_load = {}
    points = {}
    for load in setup.loads:
        if load.kind == "point force":
            placed = _placed(model, setup, load.on[0], load.at_m, f"Load {load.id}'s point")
            np.add.at(nodal, mesh.elements[placed.element], placed.shape[:, None] * load.force_N[None, :])
            by_load[load.id] = load.force_N.copy()
            points[load.id] = placed
        elif load.kind == "edge force":
            segments = np.vstack([model.edge_lines[pair] for pair in load.on])
            lengths = np.linalg.norm(mesh.nodes[segments[:, 2]] - mesh.nodes[segments[:, 0]], axis=1)
            share = load.force_N[None, :] * (lengths / lengths.sum())[:, None]
            for column, part in ((0, 1 / 6), (1, 4 / 6), (2, 1 / 6)):
                np.add.at(nodal, segments[:, column], part * share)
            by_load[load.id] = load.force_N.copy()
        else:
            on = np.isin(model.wall_of, list(load.on))
            # Positive along the element normal, which points out of side A: a pressure on side A pushes toward side B.
            before = nodal.sum(axis=0)
            signed = np.zeros(mesh.elements.shape[0])
            signed[on] = -load.pressure_Pa if load.pushes_on == "side_a" else load.pressure_Pa
            nodal += consistent_pressure(mesh, signed)
            by_load[load.id] = nodal.sum(axis=0) - before
    return Applied(nodal, by_load, points)


def probe_places(model: PartModel, setup: Setup) -> dict[str, Placed]:
    """Each probe's place on its wall's mesh, found before the solve runs so that a point off its wall is refused first."""
    return {probe.id: _placed(model, setup, probe.wall, probe.at_m, f"Probe {probe.id}'s point") for probe in setup.probes}


def _placed(model: PartModel, setup: Setup, wall: str, point_m: np.ndarray, what: str) -> Placed:
    """`place_on_wall` within the wall's reach (half its laminate's thickness and `POINT_REACH` of the element size), refused past it."""
    region = next(region for region in setup.regions if wall in region.walls)
    reach = region.thickness_m / 2 + POINT_REACH * model.element_size_mm * MM
    placed = place_on_wall(model, wall, point_m, reach)
    if placed is None or placed.off_m > reach:
        shown = ", ".join(f"{v / MM:.6g}" for v in point_m)
        nodes = model.mesh.nodes[np.unique(model.mesh.elements[model.wall_of == wall])]
        off = placed.off_m if placed is not None else float(np.linalg.norm(nodes - point_m, axis=1).min())
        raise PartSolveRefused(f"{what} ({shown}) mm is not on wall {wall}: it lies {off / MM:.4g} mm from the wall's mesh, and a point of "
                               f"a wall lies within {reach / MM:.3g} mm of its mid-surface here (half its laminate's thickness and a "
                               "tenth of an element): state a point of the wall")
    return placed


def place_on_wall(model: PartModel, wall: str, point_m: np.ndarray, reach_m: float) -> Placed | None:
    """The place on the wall's elements nearest the point: among the elements whose box, grown by `reach_m`, holds the point, the one
    whose mid-surface comes nearest it, at the place in it (xi, eta) found by Gauss-Newton steps on the eight-node map
    x(xi, eta) = sum of N_a(xi, eta) X_a, kept within the element. None when no element's box holds the point."""
    mesh = model.mesh
    chosen = np.nonzero(model.wall_of == wall)[0]
    corners = mesh.nodes[mesh.elements[chosen]]  # (k, 8, 3)
    near = chosen[np.all((corners.min(axis=1) - reach_m <= point_m) & (point_m <= corners.max(axis=1) + reach_m), axis=1)]
    best: Placed | None = None
    for element in near.tolist():
        X = mesh.nodes[mesh.elements[element]]
        xi = eta = 0.0
        for _ in range(PLACE_STEPS):
            n, dxi, deta = serendipity(xi, eta)
            J = np.column_stack((dxi @ X, deta @ X))
            step = np.linalg.lstsq(J, point_m - n @ X, rcond=None)[0]
            moved = float(np.clip(xi + step[0], -1.0, 1.0)), float(np.clip(eta + step[1], -1.0, 1.0))
            settled = abs(moved[0] - xi) + abs(moved[1] - eta) < 1e-12
            xi, eta = moved
            if settled:
                break
        at = serendipity(xi, eta)[0] @ X
        off = float(np.linalg.norm(point_m - at))
        if best is None or off < best.off_m:
            best = Placed(int(element), xi, eta, at, off)
    return best


def consistent_pressure(mesh, pressure: np.ndarray) -> np.ndarray:
    """The nodal forces of a pressure `pressure` (Pa per element, positive along the element normal) on the eight-node elements: the
    integral of each shape function times the pressure times the normal over the element, by three by three Gauss points, exact for
    the straight-sided element."""
    out = np.zeros(mesh.nodes.shape)
    points, weights = GAUSS_3
    for xi, wx in zip(points, weights):
        for eta, we in zip(points, weights):
            n, dxi, deta = serendipity(float(xi), float(eta))
            chosen = np.nonzero(pressure)[0]
            X = mesh.nodes[mesh.elements[chosen]]  # (k, 8, 3)
            area_normal = np.cross(np.einsum("a,kai->ki", dxi, X), np.einsum("a,kai->ki", deta, X))
            force = pressure[chosen, None] * area_normal * wx * we
            np.add.at(out, mesh.elements[chosen], n[None, :, None] * force[:, None, :])
    return out


# ------------------------------------------------------------------------------------------------------------------------- the deck

def held_nodes(model: PartModel, setup: Setup) -> tuple[dict[str, np.ndarray], np.ndarray]:
    """Each support's nodes (a node on two supports' edges counted with the first that lists it) and every node's hold: 0 free, 3
    pinned, 6 clamped, the stronger where two supports hold one node."""
    hold = np.zeros(model.mesh.nodes.shape[0], dtype=np.int64)
    owned, taken = {}, set()
    for support in setup.supports:
        nodes = np.unique(np.concatenate([model.edge_lines[pair].ravel() for pair in support.on]))
        hold[nodes] = np.maximum(hold[nodes], HOLDS[support.holds])
        mine = np.array([n for n in nodes.tolist() if n not in taken], dtype=np.int64)
        taken.update(mine.tolist())
        owned[support.id] = mine
    return owned, hold


def write_deck(model: PartModel, setup: Setup, applied: Applied) -> str:
    """The CalculiX deck in mm, N and MPa: nodes, S8R elements, one material per library material, one composite section per
    orientation group with the plies from side B up (see the module), the supports, every load as its nodal forces (`*CLOAD`, see the
    module) and the print requests."""
    mesh = model.mesh
    out = ["*HEADING", "A part's surfaces: written by anisotropy_fea.part_solve (ADR-0169); units mm, N, MPa",
           f"** {mesh.elements.shape[0]} S8R shells at {model.element_size_mm:g} mm, every ply a layer, listed from side B up",
           "*NODE, NSET=NALL"]
    out += [f"{k + 1}, {_num(x / MM)}, {_num(y / MM)}, {_num(z / MM)}" for k, (x, y, z) in enumerate(mesh.nodes)]
    out.append("*ELEMENT, TYPE=S8R, ELSET=EALL")
    out += [f"{k + 1}, " + ", ".join(str(n + 1) for n in nodes) for k, nodes in enumerate(mesh.elements.tolist())]
    materials = material_names(setup)
    out.append("** The ply's out-of-plane constants by the rule the wing uses (ADR-0090): E3 = E2, G13 = G12, G23 = E2 / 3, nu13 = nu23 = 0.")
    for key, name in materials.items():
        lamina = next(ply.lamina for region in setup.regions for ply in region.plies if ply.material == key)
        out += [f"** {name}: the library's {key}", f"*MATERIAL, NAME={name}", "*ELASTIC, TYPE=ENGINEERING CONSTANTS",
                ", ".join(_num(v) for v in (lamina.E1 / MPA, lamina.E2 / MPA, lamina.E2 / MPA, lamina.nu12, 0.0, 0.0, lamina.G12 / MPA,
                                            lamina.G12 / MPA)),
                f"{_num(lamina.E2 / 3 / MPA)}, 293."]
    for group in model.groups:
        region = setup.regions[group.section]
        out.append(f"*ELSET, ELSET={group.name}")
        out += _rows(group.members + 1)
        for angle in sorted({ply.angle_deg for ply in region.plies}):
            fibre, across = fibre_axes(group, angle)
            out.append(f"*ORIENTATION, NAME={group.name}_{_angle_name(angle)}")
            out.append(", ".join(_num(v) for v in (*fibre, *across)))
        out.append(f"*SHELL SECTION, ELSET={group.name}, COMPOSITE")
        for ply in reversed(region.plies):  # CalculiX's first layer is on the element's negative-normal side: side B
            out.append(f"{_num(ply.thickness_m / MM)}, , {materials[ply.material]}, {group.name}_{_angle_name(ply.angle_deg)}")
    owned, hold = held_nodes(model, setup)
    for k, support in enumerate(setup.supports, start=1):
        out.append(f"*NSET, NSET=SUPPORT{k}")
        out += _rows(owned[support.id] + 1)
    for freedoms in (6, 3):
        chosen = np.nonzero(hold == freedoms)[0]
        if chosen.size:
            out.append(f"*NSET, NSET=HELD{freedoms}")
            out += _rows(chosen + 1)
            out += ["*BOUNDARY", f"HELD{freedoms}, 1, {freedoms}"]
    out += ["*STEP", "*STATIC"]
    nodal = applied.nodal
    lines = [f"{n + 1}, {d + 1}, {_num(nodal[n, d])}" for n in range(nodal.shape[0]) for d in range(3) if nodal[n, d] != 0.0]
    if lines:
        out += ["*CLOAD"] + lines
    out += ["*NODE PRINT, NSET=NALL", "U"]
    for k in range(1, len(setup.supports) + 1):
        out += [f"*NODE PRINT, NSET=SUPPORT{k}", "RF"]
    out += ["*EL PRINT, ELSET=EALL, GLOBAL=YES", "S", "*END STEP"]
    return "\n".join(out) + "\n"


def material_names(setup: Setup) -> dict[str, str]:
    """A CalculiX material name for each library material the plies use, in the order they first appear."""
    names: dict[str, str] = {}
    for region in setup.regions:
        for ply in region.plies:
            names.setdefault(ply.material, f"M{len(names) + 1}")
    return names


# ------------------------------------------------------------------------------------------------------------------------- the answer

def ply_faces(model: PartModel, setup: Setup, element: np.ndarray, point: np.ndarray, stress_global: np.ndarray) -> tuple[np.ndarray, ...]:
    """The stress on both faces of every ply under each of an element's four in-plane points, from the printed points. CalculiX
    integrates each layer at two levels, 1/sqrt(3) of its half-thickness below and above its middle, and its stress varies linearly
    through a layer, so the two give each face exactly. Answers, one row per face (the bottom, side B's, then the top, side A's):
    the element; the ply, counted from side A from 0; where the face's point lies and its height from the mid-surface along the normal
    out of side A (m); [sigma1, sigma2, tau12] in the ply's fibre axes (Pa), the axes its orientation gave CalculiX; and the in-plane
    point it lies under (0 to 3)."""
    per_layer = POINTS_IN_PLANE * POINTS_PER_LAYER
    number = point - 1
    layer, level, which = number // per_layer, number % per_layer // POINTS_IN_PLANE, number % POINTS_IN_PLANE
    counts = np.array([len(region.plies) for region in setup.regions])[model.region_of[element]]
    if (layer >= counts).any():
        raise PartSolveRefused("CalculiX printed more integration points than the elements' plies hold")
    key = (element * int(counts.max()) + layer) * POINTS_IN_PLANE + which
    lower, upper = np.nonzero(level == 0)[0], np.nonzero(level == 1)[0]
    lower, upper = lower[np.argsort(key[lower], kind="stable")], upper[np.argsort(key[upper], kind="stable")]
    if lower.size != upper.size or (key[lower] != key[upper]).any():
        raise PartSolveRefused("CalculiX did not print both levels of every ply's integration points")
    g = 1 / math.sqrt(3)
    middle = (stress_global[lower] + stress_global[upper]) / 2
    slope = (stress_global[upper] - stress_global[lower]) / (2 * g)  # per half-thickness of the layer
    faces = np.concatenate([middle - slope, middle + slope]) * MPA  # every bottom face, then every top face
    rows = np.concatenate([lower, lower])
    top = np.repeat([0.0, 1.0], lower.size)
    element_f, layer_f, which_f = element[rows], layer[rows], which[rows]
    ply = counts[rows] - 1 - layer_f  # the layers stack from side B
    height = np.zeros(rows.size)
    for k, region in enumerate(setup.regions):
        chosen = model.region_of[element_f] == k
        if chosen.any():
            edges = np.concatenate([[0.0], np.cumsum([p.thickness_m for p in reversed(region.plies)])]) - region.thickness_m / 2
            height[chosen] = edges[layer_f[chosen] + top[chosen].astype(np.int64)]
    in_plane = [(-g, -g), (g, -g), (-g, g), (g, g)]  # xi counted first (calculix-conventions.toml, point_order)
    shapes = np.array([serendipity(xi, eta)[0] for xi, eta in in_plane])
    place = np.einsum("ka,kai->ki", shapes[which_f], model.mesh.nodes[model.mesh.elements[element_f]])
    place += height[:, None] * model.normals[element_f]
    tensor = np.zeros((rows.size, 3, 3))
    tensor[:, 0, 0], tensor[:, 1, 1], tensor[:, 2, 2] = faces[:, 0], faces[:, 1], faces[:, 2]
    tensor[:, 0, 1] = tensor[:, 1, 0] = faces[:, 3]
    tensor[:, 0, 2] = tensor[:, 2, 0] = faces[:, 4]
    tensor[:, 1, 2] = tensor[:, 2, 1] = faces[:, 5]
    local = np.zeros((rows.size, 3))
    group_key = model.group_of[element_f] * 10_000 + ply
    for gk in np.unique(group_key):
        chosen = group_key == gk
        group = model.groups[int(gk // 10_000)]
        fibre, across = fibre_axes(group, setup.regions[group.section].plies[int(gk % 10_000)].angle_deg)
        t = tensor[chosen]
        local[chosen, 0] = np.einsum("i,kij,j->k", fibre, t, fibre)
        local[chosen, 1] = np.einsum("i,kij,j->k", across, t, across)
        local[chosen, 2] = np.einsum("i,kij,j->k", fibre, t, across)
    return element_f, ply, place, height, local, which_f


def read_answer(model: PartModel, setup: Setup, applied: Applied, dat: str, part_map: dict, probes: dict[str, Placed] | None = None
                ) -> tuple[dict, np.ndarray, Points]:
    """The part-result from CalculiX's printed answer (see the module), every node's displacement (m) and every ply face. Each probe's
    displacement is its element's nodal displacements times the shape functions at its place (`probes`, or `probe_places` when not
    given)."""
    mesh = model.mesh
    printed = parse_dat(dat)
    moved = printed.displacements("NALL")
    u = np.zeros(mesh.nodes.shape)
    u[moved.ids[:, 0] - 1] = moved.values[:, :3] * MM
    size = float(np.linalg.norm(mesh.nodes.max(axis=0) - mesh.nodes.min(axis=0)))
    if not np.isfinite(u).all() or np.abs(u).max() > 1e3 * size:
        raise PartSolveRefused("The part moves without bound under the loads: the supports leave it free to move one way or turn about an "
                               "edge, so add a support or clamp one")
    stresses = printed.stresses("EALL")
    printed_element, printed_point = stresses.ids[:, 0] - 1, stresses.ids[:, 1]
    element, ply, places, heights, local, under = ply_faces(model, setup, printed_element, printed_point, stresses.values[:, :6])

    # Strength ratios, material by material.
    ratio = np.full(len(element), np.inf)
    material_of = np.empty(len(element), dtype=object)
    for k, region in enumerate(setup.regions):
        chosen = model.region_of[element] == k
        material_of[chosen] = np.array([region.plies[p].material for p in ply[chosen]], dtype=object)
    laminae = {p.material: p.lamina for region in setup.regions for p in region.plies}
    engine_criterion = setup.criterion
    for key, lamina in laminae.items():
        chosen = material_of == key
        if chosen.any() and lamina.strengths is not None:  # a ply with no strengths has no ratio (ADR-0169 amendment 4)
            ratio[chosen], _ = scaled_strength_ratios(engine_criterion, lamina, local[chosen], None, with_modes=False)
    unrated = sorted({key for key, lamina in laminae.items() if lamina.strengths is None and (material_of == key).any()})
    walls_out = []
    for wall in part_map["walls"]:
        chosen = np.nonzero(model.wall_of[element] == wall["id"])[0]
        region = setup.regions[model.region_of[np.nonzero(model.wall_of == wall["id"])[0][0]]]
        entry = {"id": wall["id"], "name": wall.get("name"), "lowest_strength_ratio": None, "ply": None, "angle_degrees": None,
                 "at_mm": None, "criterion": setup.criterion, "mode": None, "region": region.id}
        finite = chosen[np.isfinite(ratio[chosen])]
        if finite.size:
            k = int(finite[np.argmin(ratio[finite])])
            _, modes = scaled_strength_ratios(engine_criterion, laminae[material_of[k]], local[k:k + 1], None)
            entry.update({"lowest_strength_ratio": _round(ratio[k]), "ply": int(ply[k]) + 1,
                          "angle_degrees": region.plies[int(ply[k])].angle_deg, "at_mm": _mm_point(places[k]), "mode": modes[0]})
        walls_out.append(entry)

    # The largest displacement and the wall it is on.
    size_u = np.linalg.norm(u, axis=1)
    worst = int(np.argmax(size_u))
    first = int(np.nonzero((mesh.elements == worst).any(axis=1))[0][0])

    supports_out, checks = support_reactions(model, setup, applied, printed, printed_element, printed_point, stresses.values[:, :6])
    checks.append(small_features(model, part_map, walls_out))
    probed = probe_places(model, setup) if probes is None else probes
    nodes = mesh.elements.shape[0]
    answer = {
        "schema": SCHEMA,
        "state": "solved",
        "mesh": {"elements": int(nodes), "nodes": int(mesh.nodes.shape[0]), "element_size_mm": model.element_size_mm, "element": "S8R",
                 "element_size_from": "the request" if model.size_rule is None else model.size_rule, **refined_mesh(model)},
        "displacement": {"largest_mm": _round(size_u[worst] / MM), "at_mm": _mm_point(mesh.nodes[worst]), "wall": str(model.wall_of[first]),
                         "vector_mm": _mm_point(u[worst])},
        "walls": walls_out,
        "strength_ratios_missing": None if not unrated else
            f"{_and(unrated)} {'states' if len(unrated) == 1 else 'state'} no strengths, so {'its plies have' if len(unrated) == 1 else 'their plies have'} "
            "no strength ratio",
        "supports": supports_out,
        "loads": [{"id": load_id, "force_N": [_round(v) for v in force], **_where(applied.points.get(load_id))}
                  for load_id, force in applied.by_load.items()],
        "probes": [{"id": probe.id, "name": probe.name, "wall": probe.wall, **_where(probed[probe.id]),
                    "displacement_mm": _mm_point(probed[probe.id].shape @ u[mesh.elements[probed[probe.id].element]])}
                   for probe in setup.probes],
        "checks": checks,
    }
    return answer, u, Points(element, ply, places, heights, local, ratio, under)


def _to_segments(points: np.ndarray, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Each of (k, 3) points' distance to the nearest of the segments from a to b, (s, 3) each."""
    ab = b - a
    length2 = np.einsum("si,si->s", ab, ab)
    t = np.clip(np.einsum("ksi,si->ks", points[:, None, :] - a[None], ab) / np.where(length2 > 0, length2, 1.0), 0.0, 1.0)
    return np.linalg.norm(points[:, None, :] - (a[None] + t[..., None] * ab[None]), axis=2).min(axis=1)


def wall_depth(model: PartModel, wall: str, at_mm, reach_mm: float) -> float:
    """A wall's depth at a place, in mm, up to `reach_mm`: the diameter of the widest circle inside the wall that holds the middle of
    its element nearest `at_mm` (ADR-0182 amendment 6). The circles are centred on a grid of `DEPTH_SAMPLES` steps a side through each
    of the wall's elements within `reach_mm` / 2 of that middle, corners and edges included, each as wide as its centre's distance to
    the wall's edge: the edges of its elements that no other of its elements shares, a free edge or a joint with another wall. In a
    strip it is the strip's width; at a corner of a wide wall about three elements; in a rib's tail between two skins, the depth
    between them."""
    chosen = np.flatnonzero(model.wall_of == wall)
    corners = model.mesh.elements[chosen, :4]
    points = model.mesh.nodes[corners] * 1e3  # (k, 4, 3) mm
    middles = points.mean(axis=1)
    middle = middles[int(np.argmin(np.linalg.norm(middles - np.asarray(at_mm, dtype=float), axis=1)))]
    radius = reach_mm / 2
    edges = np.sort(np.stack([corners, np.roll(corners, -1, axis=1)], axis=2).reshape(-1, 2), axis=1)
    unique, counts = np.unique(edges, axis=0, return_counts=True)
    a, b = model.mesh.nodes[unique[counts == 1, 0]] * 1e3, model.mesh.nodes[unique[counts == 1, 1]] * 1e3
    near = np.linalg.norm((a + b) / 2 - middle, axis=1) <= 2 * radius + np.linalg.norm(b - a, axis=1)
    if not near.any():
        return reach_mm
    spread = np.linalg.norm(points - middles[:, None, :], axis=2).max(axis=1)
    close = np.linalg.norm(middles - middle, axis=1) <= radius + spread
    s = np.linspace(0.0, 1.0, DEPTH_SAMPLES + 1)
    xi, eta = (grid.ravel() for grid in np.meshgrid(s, s))
    weights = np.stack([(1 - xi) * (1 - eta), xi * (1 - eta), xi * eta, (1 - xi) * eta], axis=1)  # the bilinear shape functions
    centres = np.einsum("qa,kai->kqi", weights, points[close]).reshape(-1, 3)
    away = np.linalg.norm(centres - middle, axis=1)
    centres, away = centres[away <= radius], away[away <= radius]
    to_edge = np.minimum(_to_segments(centres, a[near], b[near]), radius)
    holds = to_edge >= away
    return float(min(2 * to_edge[holds].max(), reach_mm)) if holds.any() else 0.0


def small_features(model: PartModel, part_map: dict, walls_out: list[dict]) -> dict:
    """Whether the mesh is fine enough beside the part's small features to trust the stress there (ADR-0169 amendment 3): every hole
    with elements along its edge no longer than a round hole of its narrowest span takes (`ROUND_A_HOLE` round it), every curved wall
    with elements spanning no more than `TURN_A_CURVE_DEG` of its turn at its tightest radius, and every wall `FEWEST_ACROSS` elements
    across or more, overall and where its lowest strength ratio lies (`wall_depth`, ADR-0182 amendment 6). The check names each feature
    that falls short, how many elements it has and how many it takes, and the walls whose strength ratio it leaves untrusted (`walls`),
    saying where a wall's lowest ratio lies beside it. A rule on the mesh alone: it holds for any part, and needs no answer to compare
    with."""
    size = model.element_size_mm
    short, untrusted = [], []
    lowest = {wall["id"]: wall for wall in walls_out}
    for hole in model.holes:
        across, n = hole["across_mm"], hole["elements"]
        longest = math.pi * across / ROUND_A_HOLE  # the longest element its edge takes
        needed = math.ceil(round(hole["perimeter_mm"] / longest, 6)) if hole["perimeter_mm"] > 0 else ROUND_A_HOLE
        if n >= needed:
            continue
        shape = f"{across:g} mm across" if hole["is"] == "round" else f"{across:g} mm at its narrowest"
        at = lowest.get(hole["wall"], {}).get("at_mm")
        beside = at is not None and float(np.linalg.norm(np.asarray(at, dtype=float) - hole["centre_mm"])) <= hole["half_mm"] + FEATURE_REACH * size
        short.append((f"hole {hole['hole']} of {hole['wall']} ({shape}) has {n} element{'' if n == 1 else 's'} round it, where reading the "
                      f"stress beside it takes {needed}" + (f", and {hole['wall']}'s lowest strength ratio lies beside it" if beside else ""),
                      {"wall": hole["wall"], "feature": f"hole {hole['hole']}", "elements": n, "needed": needed, "beside_lowest": beside}))
        untrusted.append(hole["wall"])
    for wall in part_map["walls"]:
        radius = (wall.get("shape") or {}).get("radius_mm")
        if radius and float(min(radius)) > 0:
            tightest = float(min(radius))
            turn = math.degrees(size / tightest)
            needed = math.ceil(round(360.0 / TURN_A_CURVE_DEG, 6))
            per_turn = 2 * math.pi * tightest / size
            if round(per_turn, 2) < needed:  # to the hundredth it is said to: a radius the map reads 19.999 mm is not short of 32
                short.append((f"{wall['id']} curves at a {tightest:g} mm radius, and its {size:g} mm elements span {turn:.0f} degrees of "
                              f"its turn each, {per_turn:.2g} to a full turn where following the stress round a curve takes {needed}",
                              {"wall": wall["id"], "feature": "curve", "elements": round(per_turn, 2), "needed": needed, "beside_lowest": None}))
                untrusted.append(wall["id"])
        narrowest = float(wall["size_mm"][1])
        if narrowest / size < FEWEST_ACROSS:
            short.append((f"{wall['id']} is {narrowest / size:.2g} elements across its {narrowest:g} mm, and bending across a wall takes "
                          f"{FEWEST_ACROSS}", {"wall": wall["id"], "feature": "width", "elements": round(narrowest / size, 2),
                                               "needed": FEWEST_ACROSS, "beside_lowest": None}))
            untrusted.append(wall["id"])
            continue
        at = lowest.get(wall["id"], {}).get("at_mm")
        if at is not None:
            depth = wall_depth(model, wall["id"], at, 2 * FEWEST_ACROSS * size)
            if round(depth / size, 2) < FEWEST_ACROSS:
                short.append((f"{wall['id']} is {depth / size:.2g} elements across where its lowest strength ratio lies ({depth:.2g} mm), "
                              f"and bending across a wall takes {FEWEST_ACROSS}",
                              {"wall": wall["id"], "feature": "depth", "elements": round(depth / size, 2), "needed": FEWEST_ACROSS,
                               "beside_lowest": True}))
                untrusted.append(wall["id"])
    if not short:
        return {"name": MESH_CHECK, "passed": True, "features": [], "walls": [],
                "says": (f"at {size:g} mm every hole has the elements round it that reading the stress beside it takes, every curve "
                         "is followed closely enough, and every wall is wide enough for its elements")}
    said = [words for words, _ in short]
    listed = "; ".join(said[:3]) + (f"; and {len(said) - 3} more" if len(said) > 3 else "")
    walls = sorted(set(untrusted), key=lambda w: (len(w), w))
    return {"name": MESH_CHECK, "passed": False, "features": [entry for _, entry in short], "walls": walls,
            "says": (f"the mesh is too coarse at {len(short)} small feature{'' if len(short) == 1 else 's'} to trust the stress beside "
                     f"{'it' if len(short) == 1 else 'them'}: {listed}. A mesh this coarse misreads the stress beside such a feature, mostly "
                     f"low, so the strength ratio of {_and(walls)} can read high, on the unsafe side; a finer mesh there is needed to read it")}


def support_reactions(model: PartModel, setup: Setup, applied: Applied, printed, element: np.ndarray, point: np.ndarray,
                      stress_global: np.ndarray) -> tuple[list[dict], list[dict]]:
    """Each support's force and moment about its edges' middle, and the checks on them (see the module): the forces the elements need
    at the held nodes (`expanded_node_forces`), less the loads put straight onto those nodes, are the supports' reactions; they must
    balance the loads' forces and moments, and agree node by node with the reactions CalculiX prints."""
    mesh = model.mesh
    owned, _ = held_nodes(model, setup)
    all_held = np.concatenate(list(owned.values()))
    expanded = expanded_node_forces(model, setup, all_held, element, point, stress_global)
    centre = model.centre
    force_sum, force_scale = applied.nodal.sum(axis=0), float(np.abs(applied.nodal).sum())
    turning = np.cross(mesh.nodes - centre, applied.nodal)
    moment_sum, moment_scale = turning.sum(axis=0), float(np.abs(turning).sum())
    out, apart, curved = [], 0.0, False
    printed_sum = applied.nodal.sum(axis=0)
    for k, support in enumerate(setup.supports, start=1):
        mine = owned[support.id].tolist()
        block = printed.forces(f"SUPPORT{k}")
        rf = dict(zip((block.ids[:, 0] - 1).tolist(), block.values[:, :3]))
        reaction = np.array([expanded[n][0] - applied.nodal[n] for n in mine])  # the force the elements need at the support's nodes,
        # less the loads put straight onto them, which never pass through the elements
        couples = np.array([expanded[n][1] for n in mine])
        printed_sum = printed_sum + sum(rf[n] - applied.nodal[n] for n in mine)
        for n in mine:
            gap = float(np.abs(expanded[n][0] - rf[n]).max()) / max(expanded[n][2], 1e-300)
            if gap > apart:
                apart, curved = gap, support.holds == "clamped" and _bent_at(model, n)
        segments = np.vstack([model.edge_lines[pair] for pair in support.on])
        lengths = np.linalg.norm(mesh.nodes[segments[:, 2]] - mesh.nodes[segments[:, 0]], axis=1)
        about = (lengths[:, None] * mesh.nodes[segments[:, 1]]).sum(axis=0) / lengths.sum()
        force = reaction.sum(axis=0)
        moment = np.cross(mesh.nodes[mine] - about, reaction).sum(axis=0) + couples.sum(axis=0)
        force_sum = force_sum + force
        force_scale += float(np.abs(reaction).sum())
        moment_sum = moment_sum + moment + np.cross(about - centre, force)
        moment_scale += float(np.abs(np.cross(mesh.nodes[mine] - centre, reaction)).sum()) + float(np.abs(couples).sum())
        out.append({"id": support.id, "holds": support.holds, "force_N": [_round(v) for v in force],
                    "moment_N_mm": [_round(v / MM) for v in moment], "about_mm": _mm_point(about)})
    balance, turn = float(np.abs(force_sum).max()), float(np.abs(moment_sum).max())
    checks = [
        {"name": "equilibrium", "passed": bool(balance <= PRINTED_DIGITS * force_scale),
         "says": f"the supports' reactions balance the applied loads to {balance / force_scale:.1e} of the forces added up (CalculiX "
                 f"prints seven digits, so up to {PRINTED_DIGITS:.0e} is roundoff)"},
        {"name": "moment equilibrium", "passed": bool(turn <= PRINTED_DIGITS * moment_scale),
         "says": f"the supports' moments balance the loads' moments about the part's middle to {turn / moment_scale:.1e} of the moments "
                 "added up"},
    ]
    if apart <= REACTION_AGREES:
        says = (f"the forces the elements put on the supports agree with the reactions CalculiX prints to {apart:.1e} of each node's "
                "forces")
    elif curved:
        says = (f"the forces the elements put on a clamped curved edge differ from the reactions CalculiX prints by up to {apart:.1e} of "
                f"a node's forces: CalculiX's printed reactions balance the loads only to "
                f"{float(np.abs(printed_sum).max()) / force_scale:.1e} of the forces added up, so the reactions stated are the elements' "
                "forces, which balance them")
    else:
        says = (f"the forces the elements put on the supports differ from the reactions CalculiX prints by up to {apart:.1e} of a "
                "node's forces")
    checks.append({"name": "printed reactions", "passed": bool(apart <= REACTION_AGREES), "says": says})
    return out, checks


def _bent_at(model: PartModel, node: int) -> bool:
    """Whether the elements at a node lie in planes that differ by more than a degree: the surface is curved or folded there."""
    normals = model.normals[np.nonzero((model.mesh.elements == node).any(axis=1))[0]]
    return bool((normals @ normals[0] < math.cos(math.radians(1.0))).any())


# The twenty-node brick CalculiX expands an S8R shell into: its nodes' natural coordinates, bottom corners, top corners, bottom middles,
# top middles, then the middles of the four edges through the thickness.
BRICK = np.array([(-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1), (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1),
                  (0, -1, -1), (1, 0, -1), (0, 1, -1), (-1, 0, -1), (0, -1, 1), (1, 0, 1), (0, 1, 1), (-1, 0, 1),
                  (-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)], dtype=float)
# Each brick node's shell node (0 to 7, S8R order) and its side: -1 the bottom (side B), +1 the top (side A), 0 the middle.
BRICK_SHELL = [(k, -1) for k in range(4)] + [(k, 1) for k in range(4)] + [(4 + k, -1) for k in range(4)] + [(4 + k, 1) for k in range(4)] \
    + [(k, 0) for k in range(4)]
SHELL_NATURAL = np.array([(-1, -1), (1, -1), (1, 1), (-1, 1), (0, -1), (1, 0), (0, 1), (-1, 0)], dtype=float)


def brick_derivatives(xi: float, eta: float, zeta: float) -> np.ndarray:
    """The derivatives of the twenty-node brick's shape functions in xi, eta and zeta, (20, 3)."""
    out = np.zeros((20, 3))
    for a, (p, q, r) in enumerate(BRICK):
        if a < 8:
            s = p * xi + q * eta + r * zeta - 2
            A, B, C = 1 + p * xi, 1 + q * eta, 1 + r * zeta
            out[a] = [0.125 * p * B * C * (s + A), 0.125 * q * A * C * (s + B), 0.125 * r * A * B * (s + C)]
        elif p == 0:
            out[a] = [-0.5 * xi * (1 + q * eta) * (1 + r * zeta), 0.25 * (1 - xi * xi) * q * (1 + r * zeta), 0.25 * (1 - xi * xi) * (1 + q * eta) * r]
        elif q == 0:
            out[a] = [0.25 * p * (1 - eta * eta) * (1 + r * zeta), -0.5 * eta * (1 + p * xi) * (1 + r * zeta), 0.25 * (1 + p * xi) * (1 - eta * eta) * r]
        else:
            out[a] = [0.25 * p * (1 + q * eta) * (1 - zeta * zeta), 0.25 * (1 + p * xi) * q * (1 - zeta * zeta), -0.5 * zeta * (1 + p * xi) * (1 + q * eta)]
    return out


def node_normals(model: PartModel, chosen: np.ndarray) -> dict[tuple[int, int], np.ndarray]:
    """The normal CalculiX expands each node of the `chosen` elements along, by (element, node): the elements' own normals at the
    node, averaged over those within `KNOT_DEGREES` of the first of a set; an element further than that keeps a set of its own (a
    knot)."""
    mesh = model.mesh
    at: dict[int, list[tuple[int, np.ndarray]]] = defaultdict(list)
    touching = np.unique(mesh.elements[chosen])
    around = np.nonzero(np.isin(mesh.elements, touching).any(axis=1))[0]
    for e in around.tolist():
        X = mesh.nodes[mesh.elements[e]]
        for k, (xi, eta) in enumerate(SHELL_NATURAL):
            _, dxi, deta = serendipity(float(xi), float(eta))
            n = np.cross(dxi @ X, deta @ X)
            at[int(mesh.elements[e, k])].append((e, n / np.linalg.norm(n)))
    out = {}
    knot = math.cos(math.radians(KNOT_DEGREES))
    for node, members in at.items():
        sets: list[list[tuple[int, np.ndarray]]] = []
        for e, n in members:
            for one in sets:
                if float(one[0][1] @ n) > knot:
                    one.append((e, n))
                    break
            else:
                sets.append([(e, n)])
        for one in sets:
            mean = sum(n for _, n in one)
            for e, _ in one:
                out[(e, node)] = mean / np.linalg.norm(mean)
    return out


def expanded_node_forces(model: PartModel, setup: Setup, held: np.ndarray, element: np.ndarray, point: np.ndarray,
                         stress_global: np.ndarray) -> dict[int, tuple[np.ndarray, np.ndarray, float]]:
    """For each held node: the sum of the internal forces on the brick nodes it expands into (N), their moment about the node (N m)
    and the sum of their sizes, from the printed stresses of the elements at it. Each S8R element is CalculiX's twenty-node brick
    through the laminate's thickness along each node's normal (`node_normals`), integrated as CalculiX integrates a composite shell:
    two by two points in the plane, xi counted first, and two through each layer, from side B up (fea/checks/calculix-conventions.toml).
    f_a = sum over the points of sigma times the gradient of N_a, times the point's weight and Jacobian."""
    mesh = model.mesh
    chosen = np.nonzero(np.isin(mesh.elements, held).any(axis=1))[0]
    normals = node_normals(model, chosen)
    g = 1 / math.sqrt(3)
    in_plane = [(-g, -g), (g, -g), (-g, g), (g, g)]
    by_element = defaultdict(list)
    for row in np.nonzero(np.isin(element, chosen))[0].tolist():
        by_element[int(element[row])].append(row)
    sums = defaultdict(lambda: np.zeros(3))
    couples = defaultdict(lambda: np.zeros(3))
    sizes = defaultdict(float)
    held_set = set(held.tolist())
    for e in chosen.tolist():
        region = setup.regions[model.region_of[e]]
        stack = [ply.thickness_m for ply in reversed(region.plies)]
        t = sum(stack)
        edges = np.concatenate([[0.0], np.cumsum(stack)]) / t * 2 - 1
        shell = mesh.elements[e]
        X = np.zeros((20, 3))
        for a, (k, side) in enumerate(BRICK_SHELL):
            X[a] = mesh.nodes[shell[k]] + side * t / 2 * normals[(e, int(shell[k]))]
        force = np.zeros((20, 3))
        for row in by_element[e]:
            p = int(point[row]) - 1
            layer, level, which = p // 8, p % 8 // 4, p % 4
            middle, half = (edges[layer] + edges[layer + 1]) / 2, (edges[layer + 1] - edges[layer]) / 2
            xi, eta = in_plane[which]
            D = brick_derivatives(xi, eta, middle + (-1 if level == 0 else 1) * half * g)
            J = D.T @ X
            gradient = D @ np.linalg.inv(J).T
            s = stress_global[row] * MPA
            sigma = np.array([[s[0], s[3], s[4]], [s[3], s[1], s[5]], [s[4], s[5], s[2]]])
            force += gradient @ sigma * half * np.linalg.det(J)
        for a, (k, _) in enumerate(BRICK_SHELL):
            node = int(shell[k])
            if node in held_set:
                sums[node] += force[a]
                couples[node] += np.cross(X[a] - mesh.nodes[node], force[a])
                sizes[node] += float(np.abs(force[a]).sum())
    return {n: (sums[n], couples[n], sizes[n]) for n in held_set}


def _round(value: float) -> float:
    return float(f"{float(value):.6g}") + 0.0


def _where(placed: Placed | None) -> dict:
    """Where a point force went on, or a probe was read: the point of its element's mid-surface (mm), and how far the point stated
    lies from it (mm); nothing for a load that has no point."""
    return {} if placed is None else {"at_mm": _mm_point(placed.point), "off_mm": round(placed.off_m / MM, 6) + 0.0}


def _mm_point(point: np.ndarray) -> list[float]:
    return [round(float(v) / MM, 6) + 0.0 for v in point]
