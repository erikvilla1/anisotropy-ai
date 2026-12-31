"""A part's surfaces solved in CalculiX from its part map and a setup (ADR-0169).

The part map (`part_map`, ADR-0167) names a part's walls and their edges; a setup (`anisotropy.part-setup.v1`, stated by the engineer,
a consultant or the agent) gives every wall a layup and puts supports on edges and loads on edges and walls. This solves the part and
answers `anisotropy.part-result.v1`: the largest displacement, each wall's lowest strength ratio and where it lies, each support's
reaction, and the checks that the answer balances. Version 1 solves walls drawn as surfaces at their mid-thickness (ADR-0167
amendment 1); a part with solid walls is refused. The setup is first checked against the map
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
- Supports hold an edge's nodes: clamped, all six freedoms; pinned, the three translations; simply supported, the displacement out of
  the wall's plane and along the edge, and the turning about the wall's in-plane normal to the edge, so that every point through the
  laminate's thickness keeps its place along the edge while the edge turns about its own line and slides across it in the wall's plane
  (the edge of Navier's plate in first-order theory; `held_nodes`); simply supported free in plane, the displacement out of the wall's
  plane and the same turning alone, so that the edge also slides along itself, as a plate's edge is held in buckling, where a
  support that stops the edge along itself takes a share of the load in the wall's plane (ADR-0169 amendment 18). A node held in one
  displacement is held in axes whose first is that direction (`node_hold`). A node on several supports' edges is held by all of them together
  and its reaction counted with the first support that lists it. Each held node's freedoms are written in the part's axes where its
  held directions lie along them; otherwise in the node's own axes (`*TRANSFORM`), as on an edge that runs along no axis of the
  drawing. CalculiX holds a shell node's freedom in the part's axes at the node's own place on the
  mid-surface, but a freedom in a node's own axes, by a transform or an equation alike, at the mean of the two faces of the brick it
  expands the shell into, leaving the brick's middle free to move through the thickness. A thick wall's edge sinks there: an IM7/8552
  [0/90/0/90]s square plate simply supported under a uniform pressure, drawn turned in space, deflected 15 % more than drawn along the
  axes at a span of four thicknesses, 1.1 % at ten, 0.09 % at twenty and 0.002 % at fifty (CalculiX 2.21, 16 by 16 elements,
  2026-12-05); drawn along the axes and held with a transform it equals itself turned to the digit, so the transform holds the
  directions and the turning it should. The answer says so where it applies (`AXES_CHECK`).
  CalculiX, Abaqus and Ansys turn such a node's loads with its supports, so every file writes them along the node's own axes
  (`loads_as_read`, amendment 24).
- Loads. An edge force is spread evenly over the listed edges' total length, as the consistent nodal forces of a uniform line load on
  each quadratic element edge (1/6, 4/6, 1/6 of the edge's share). A point force goes on the element of its wall that holds its point,
  as each of the element's eight nodes' shape function there times the force (`place_on_wall`): the forces add up to the force, and
  their moment about any point is the force's at its point, since the element maps its nodes' places the same way. A point of the wall
  lies on the element's mid-surface within half the wall's laminate thickness and `POINT_REACH` of the element size (a curved wall's
  straight-edged elements stand off the surface drawn); a point farther from every element of its wall is refused. A pressure goes on
  as the consistent nodal forces of the pressure on each element's mid-surface, pushing toward side B when it pushes on side A: uniform,
  or a sine, its value at the middle of the walls it presses falling as a double half-sine to nothing on their sides,
  p = p0 sin(pi s) sin(pi t), with s and t the place's share of the walls' extent along the first wall's length (the map's `along`) and
  across it in their plane (`sine_shape`). A sine goes on flat walls that lie in one plane, as a plate's load does (ADR-0169 amendment 9).
  A pressure's size may instead vary along one or two directions, each by a line of points (`varies_shape`), and a pressure may act
  along a fixed direction per the area seen along it, p |n . along| dA, in place of along the walls' normal (`consistent_projected`;
  ADR-0169 amendment 12): a wing's lift per plan area along its span and chord.
  The nodal forces are integrated at each element's three by three Gauss points with the pressure there, so the sine or the line is
  resolved within each element. Every load is written to CalculiX as these
  nodal forces (`*CLOAD`), so the load solved is the load the answer states: CalculiX's own shell pressure (`*DLOAD` P) put 422.40 N
  on the example wing whose lower skin's 0.5 kPa makes 422.75 N over its mid-surface, and the answer balanced neither (ADR-0169).
- The ply's out-of-plane constants follow the rule the wing uses (ADR-0090): E3 = E2, G13 = G12, G23 = E2 / 3, nu13 = nu23 = 0; a
  material of the setup's own that states G13 or G23 is solved with its own (`out_of_plane`, ADR-0168 amendment 3).
- A sheet loaded in its plane (`membrane_axis`, ADR-0169 amendment 5) is solved as laminate theory takes it. The model says when it is
  one, never a name: every element lies in one plane across an axis of the drawing, every load is a force in that plane, and every
  region's plies read the same from either side. The one brick through the laminate that CalculiX makes of a composite shell lets plies
  at an angle other than 0 and 90 shear against each other through the thickness beside a hole or a free edge, which laminate theory
  does not, and its ply stresses there depart from laminate theory's by a tenth or more. Such a sheet is solved instead as one plane-
  stress layer of its laminate's in-plane stiffness A / t (`write_plane_deck`), and each ply's stress is laminate theory's from that
  layer's strain (`plane_faces`). Holding the brick's plies straight with a stiff normal instead (`write_calculix.STIFF_NORMAL`, the
  coupon twin's) is a penalty: elements much thinner than the laminate part the plies again, and a factor large enough to stop that
  leaves CalculiX's solve a residual beyond the checks' roundoff on a long sheet's coarse elements. A part still solved as shells says
  so for each wall where it can happen (`edge_plies`, ADR-0169 amendment 7): one with a ply at other than 0 and 90 degrees and a hole or
  an edge that meets no other wall and no support holds. The sentence says what is known, that each ply's stress beside them can differ
  from laminate theory, and no direction: the parts measured are no proof of a side.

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
  slice 2's check do (`max_stress`); without one it is maximum stress, the engine's default (`failure.first_ply_failure`) and the example wing's.
  Tsai-Wu takes the interaction term f12* from the setup's `f12_star` and is refused without it, as slice 2 refuses it (ADR-0198
  amendment 3). Maximum strain needs strain limits, which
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
  Each also reads the laminate through its thickness there (`probe_reading`, ADR-0198): every ply's stress on both faces, its strength
  ratio, the lowest, and the force and moment resultants, on either shell. A setup's paths are straight lines on walls read so at
  evenly spaced points (`path_reading`, ADR-0198 amendment 1), a point in a hole or past an edge listed as off the wall.

Units: the map, the setup and the result are in millimetres, newtons, kilopascals and degrees; the model is built in SI (metres,
pascals, ADR-0002) and the deck written in millimetres, newtons and megapascals. A refusal (`PartSolveRefused`) is a plain sentence that
never states a path or the kernel's words.
"""

from __future__ import annotations

import hashlib
import math
import shutil
import tempfile
import time
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np

from anisotropy_engine.failure import scaled_strength_ratios
from anisotropy_engine.lamina import Lamina
from anisotropy_engine.rotation import stress_transformation

from .calculix import TWIN_MEMORY_FIT, CalculixError, parse_dat, run_calculix
from . import part_along
from .part_map import SCHEMA as MAP_SCHEMA
from .part_map import TOUCH_MM
from .part_map import _area_and_centre
from .mesh import _shear_of, _shear_profile
from .part_setup import FREEDOMS, HOLDS, SIMPLY_FREE, TSAI_WU_NEEDS, Adhesive, PartSetupRefused, check_part_setup, held_freedoms, read_fracture_energies, read_law
from .part_mesh_quality import mesh_quality
from .part_pressed import said_beside, said_of_cases
from .part_rigid import held_check, held_whole, set_moves, turns_to_check
from .stopwatch import timed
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
KG_M3_TO_T_MM3 = 1e-12  # a density in kg/m^3 as CalculiX reads it in a deck in mm, N and MPa: tonnes per cubic mm
KPA = 1e3
TARGET_ELEMENTS = 2000  # the default element size covers the part's area with about this many elements: seconds in CalculiX
ACROSS_NARROWEST = 4  # and puts at least this many elements across its narrowest wall
GROWN_SPARE = 1.1  # a default size made larger for a solve's ceiling aims a tenth under it: a mesh holds a few percent more elements
ACROSS_OURS = 21  # on our shell, each four-sided piece of a wall narrower than this many elements of the size is laid in rows this many
# across its narrowest span (`narrow_floor`, ADR-0182 amendment 9). A wall bent across its span, as a closed box's walls are when it
# racks, bends there as a beam of n linear elements with one shear strain each (MITC4 in cylindrical bending), whose stiffness against
# a sway of one edge with both edges' rotations held is 1/(n^2 - 1) high (fea/docs/theory.md Section 20.10): 6.7 % at the 4 across
# `ACROSS_NARROWEST` gives, 0.23 % at 21, the fewest under a quarter of the 1 % pass mark. A wall pressed between two held edges
# reads 4/(n^2 - 4) stiff, 0.92 % at 21.
FEWEST_ACROSS = 2  # a default size made larger may leave the narrowest wall no fewer elements across: fewer cannot bend it (ADR-0169 am. 1)
# than its area over the size squared (the product's wing 3.1 % more at 7.4 mm, 3.7 % at 8.2 mm, 6.2 % at 8.5 mm; ADR-0169 amendment 1)
ZERO_LEANS_DEGREES = 10.0  # a 0 degree direction this close to a wall's normal gives it no fibre direction (the contract's rule)
AREA_SHARE = 1e-6  # a wall's face is the map's when their areas agree to this share, or to `MAP_ROUNDING` (the map keeps a nanometre)
MAP_ROUNDING = 1e-5
KNOT_DEGREES = 20.0  # CalculiX expands a node of shells whose normals differ by less than this about their mean normal, and makes a knot
# otherwise: two flat S8R elements folded by 19 degrees shared one pair of expanded nodes and by 20 degrees had two (CalculiX 2.21, run
# 2026-12-03 on a fold of 0.5 to 45 degrees)
PRINTED_DIGITS = 1e-6  # CalculiX prints seven digits; the checks allow this share of the forces and moments they add up
ASTRAY = 1e-4  # of the forces (or moments) added up: what the supports' nodes carry in a way no support holds, past this, is a load that
# acted otherwise than stated (up to 2e-6 where every load acts as stated, all of it CalculiX's seven digits)
REACTION_AGREES = 1e-5  # a node's expanded forces, worked out here, agree with CalculiX's printed reaction to this share of their size
CRITERIA = ("max_stress", "max_strain", "tsai_hill", "tsai_wu")  # the engine's names; a setup may write them with a hyphen
DEFAULT_CRITERION = "max_stress"
PLACE_STEPS = 50  # Gauss-Newton steps that find a point's place in an element: a flat element takes two or three
POINT_REACH = 0.1  # a point stated on a wall may lie this share of the element size off its mesh, besides half the laminate's thickness:
# a curved wall's straight-edged element stands up to h^2 / 8R off the surface drawn, under a tenth of h where the radius R is 1.25 h or more
PROBLEMS_SAID = 3  # a setup that is not ready is refused naming this many of its problems, and how many more the check lists
SIMPLY_SUPPORTED = "simply supported"
SIMPLE = (SIMPLY_SUPPORTED, SIMPLY_FREE)  # the simple supports, which hold directions of the edge's own (ADR-0169 amendments 8 and 18)
AXIS_ALIGNED = 1e-9  # a held direction lies along an axis of the part when its other two components are this small
SPAN_RANK = 1e-6  # held directions span a dimension when its singular value is this share of the largest
ACROSS = 1e-4  # a held turning lies across a held displacement, or a plane of turnings holds a direction, when their cosine is this
# small: a direction is taken along a part's axis when it lies within 4.5e-5 radians of it (`AXIS_ALIGNED`), so two held at right
# angles may meet at a cosine of that
# Above this ratio of a wall's laminate thickness to the length of an edge held in its own axes, the edge's sinking through the thickness
# (see the module) is past about 1 % of the deflection: 1.1 % at a tenth on the plate measured
THICK_FOR_OWN_AXES = 0.1
TURNED_ROUNDOFF = 1e-12  # of a node's load: a component this small along the node's own axes is the turning's roundoff
ONE_HELD_REFUSED = ("The part holds an edge free in its plane along no axis of the drawing, which CalculiX's shell holds at its brick's "
                    "faces, where the edge takes a share of the load in the wall's plane: our own shell answers it")
AXES_CHECK = "edges held in their own axes"
DISTRIBUTIONS = ("uniform", "sine")  # how a pressure varies over its walls (see the module)
SAME_PLANE = 1e-6  # a sine pressure's walls lie in one plane: their normals within this sine of each other
SAME_PLANE_MM = 1e-3  # and their middles within this of the first wall's plane
SIDES = ("side_a", "side_b")
SOLVER_TIMEOUT_S = 600.0
MESHINGS = ((8, 3, 0), (8, 1, 0), (6, 1, 0), (6, 1, 1))  # Gmsh's Mesh.Algorithm, RecombinationAlgorithm, SubdivisionAlgorithm (`_generate`)
LEAST_QUALITY = 0.1  # the least minimum scaled Jacobian taken: 1 is a square, 0 a flat element, below 0 one turned inside out
RELOCATED = 5  # Gmsh's passes over the nodes of a mesh numbered in order (`_smoothed_in_order`): as well shaped as its own smoothing leaves it
COUNT_WITHIN = (0.5, 2.0)  # a mesh holds between these shares of the elements its area holds at its size: Gmsh's quadrilateral
# frontal-Delaunay put 137 elements on a tube that holds 1005 at 5 mm, some wrapped round it (2026-12-03), and frontal-Delaunay with
# Blossom 1180
SOLVER_THREADS = 4
SOLID_COSTS = 4  # a part solved as solid layers takes this share of the ceiling's elements (in-plane): each ply's bricks carry about
# four times the unknowns of CalculiX's shell, which it expands to one brick through the laminate (ADR-0201)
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
RING_GROWTH = 0.1  # beside a hole, elements of the hole's own size (`ring_edge`) grow by this share of their distance from it to the
# solve's size, so a hole takes its elements round it however coarse the rest; at 0.2 the hole's edge read up to half a percent either
# side at 64 round, as the mesher laid the quads, at 0.1 within a quarter (ADR-0169 amendment 5)
RING_LAYERS = 6  # next to a hole, its elements are laid in this many layers of quadrilaterals along it (Gmsh's boundary layer, `_ring_fields`),
# the first as deep as the ring's elements are long and each RING_GROWTH deeper than the one before, as the coupon's rows round its hole
# are laid (ADR-0030 amendment 10). Laid freely instead, the quads at a hole differ from mesh to mesh, and the stress read at its edge
# wobbled 0.3 to 0.6 % between one count round it and the next, enough to keep a refined series from settling; [0/90]2s on a plate of
# our own read 8.8 % above Lekhnitskii's closed form at 64 round laid freely and 3.0 % in layers (ADR-0169 amendment 6)
RING_SAMPLES = 400  # the distance from a hole's curves is measured to at least this many points along each (`_ring_fields`)
SAMPLES_AN_ELEMENT = 4  # and to this many to each of its elements: with 400 alone a ring of 1,641 elements round a 10 mm hole was
# meshed with 1,492, the size between the points being larger than the ring's (ADR-0169 amendment 6)
# A sheet loaded in its plane (`membrane_axis`, ADR-0169 amendment 5).
FLAT_SHARE = 1e-9  # a part is flat when its elements' normals, and its nodes' places across its plane, agree to this share
PLANE_MOVES = 1e-6  # a sheet solved in its plane may move across it by at most this share of its largest movement in it (`plane_check`)
PLANE_CHECK = "loaded in its plane"
# The stress at a part's holes (ADR-0169 amendment 6, `hole_peaks` and `part_hole_study`). How closely a hole's elements read the stress
# beside it depends on how sharply the laminate's stress peaks there: Lekhnitskii's peak for a hole in an infinite plate of it, over the
# far stress, is 3 for a laminate stiff alike every way in its plane and 5.458 for [0/90]2s of IM7/8552 pulled along a fibre.
HOLE_CHECK = "stress at holes"
PEAK_MEASURED = 4.2655  # the sharpest peak `ROUND_A_HOLE` elements round a hole, laid in layers, are measured to read within 1 % of a
# refined mesh, read at the hole's edge on plates of our own: [0/30/0/-30]s pulled 19 degrees off its 0 plies, where it peaks most, read
# 0.28 % low at 64 (ADR-0169 amendment 6). [0/90]2s, 5.458, read 2.5 % high. Past it a strength ratio beside a hole of one mesh can read
# high. The 3.4538 first measured on a ring laid freely is withdrawn, not adjusted: that ring is not the one the mesher lays
PEAK_STEP_DEG = 1  # a laminate's peak is the largest over the directions it may be pulled along in its plane, in steps of this
# The plies beside a hole or a free edge of a wall solved as shells (`edge_plies`, ADR-0169 amendment 7).
SQUARE_PLY_DEG = 1e-6  # a ply within this of 0 or 90 degrees (or of -90, 180, ...) is one of them; any other lies at an angle
# A ceiling on a solve's elements (`solve`'s `most_elements`) is stated for laminates of CEILING_PLIES plies or fewer; a part of more
# plies takes fewer, as many as CalculiX's estimated memory allows at the ceiling's 8 plies. CalculiX holds the memory of a composite
# shell solve, a + b plies + c plies^2 an element (`calculix.TWIN_MEMORY_FIT`, fitted to coupons for ADR-0064 amendment 5), and the
# part solves measured for ADR-0170, a plate of 8 to 64 plies and 8,100 to 40,000 elements and the product's wing, peaked within 0.4
# and 0.5 GiB of it, our own process included.
CEILING_PLIES = 8
# The switch (ADR-0182 amendment 4): the shell that answers a part, "ours" (`part_shell`, MITC4 on the engine's ABD, theory Section 20)
# or "calculix" (this module's composite S8R). A part with a hole is answered by ours too since its rings round a hole are refined until
# the answer settles, by the open-hole coupon's rule (`part_hole_study`, ADR-0182 amendment 8); amendment 4 sent it to CalculiX while
# our shell read a sharp hole high at the part flow's 64 elements round it. The ceiling on elements stays CalculiX's, so the mesh
# does not change with the switch and CalculiX can check our answer on it (`part_job`): our solve took 3.4 GiB at 30,000 elements of
# 8 plies and 3.5 GiB at 25,600 of 32 plies, where CalculiX took 5.4 and 9.8 GiB (theory Section 20.8).
SHELL = "ours"
SHELLS = ("ours", "calculix")


class PartSolveRefused(ShapeError):
    """The part cannot be solved as mapped and set up; the message says why, in plain words."""


class PartTooLarge(PartSolveRefused):
    """The part's mesh is larger than a solve here takes (`too_many_elements`): `elements`, the count it has or would have."""

    def __init__(self, message: str, elements: int = 0) -> None:
        super().__init__(message)
        self.elements = elements


@dataclass(frozen=True)
class Ply:
    material: str  # the library id, and the dataset when one is named: "im7-8552" or "im7-8552/dataset"; or the setup's own id, "M1"
    lamina: Lamina
    angle_deg: float
    thickness_m: float
    density_kg_m3: float | None = None  # where the library or the setup states it: an acceleration's load needs it (ADR-0193 am. 1)
    shear_moduli: tuple[float | None, float | None] = (None, None)  # G13 and G23, Pa, as the setup's own material states them
    core: bool = False  # a sandwich core layer (ADR-0169 amendment 14): rated by its transverse shear, not by a ply criterion
    core_strength_Pa: float | None = None  # the core's transverse shear strength, where stated


def _core_ply(ply: dict, where: str, own: dict[str, Lamina], own_density: dict[str, float | None],
              own_core: dict[str, float | None]) -> Ply:
    """A sandwich core layer (ADR-0169 amendment 14), {"core": id, "thickness_mm"}: the setup's own core or the library's, taken as the
    wing's model takes one, its modulus in every direction, its shear modulus in every plane and every Poisson ratio zero, at angle 0
    in the region's axes."""
    from anisotropy_fea.part_setup import MATERIAL_ID, core_material

    material = _text(ply.get("core"), f"{where}'s core")
    thickness = _number(ply.get("thickness_mm"), f"{where}'s thickness")
    if thickness <= 0:
        raise PartSolveRefused(f"{where}'s thickness must be more than zero")
    if MATERIAL_ID.fullmatch(material):
        if material not in own_core:
            raise PartSolveRefused(f"{where}: {material} is not a core the setup states (\"is\": \"core\")")
        lamina = own[material]
        return Ply(material, lamina, 0.0, thickness * MM, density_kg_m3=own_density[material], shear_moduli=(lamina.G12, lamina.G12),
                   core=True, core_strength_Pa=own_core[material])
    made = core_material(material)
    if isinstance(made, str):
        raise PartSolveRefused(f"{where}: {made}")
    strength = next((v.value for v in made.values if v.role == "shear_strength"), None)
    return Ply(material, made.lamina, 0.0, thickness * MM, density_kg_m3=made.density_kg_per_m3,
               shear_moduli=(made.lamina.G12, made.lamina.G12), core=True, core_strength_Pa=strength)


def out_of_plane(ply: Ply) -> tuple[float, float]:
    """A ply's transverse shear moduli G13 and G23, Pa: each as the setup's own material states it (ADR-0168 amendment 3), and
    otherwise by the rule the wing uses (ADR-0090), G13 = G12 and G23 = E2 / 3."""
    G13, G23 = ply.shear_moduli
    return (ply.lamina.G12 if G13 is None else G13, ply.lamina.E2 / 3 if G23 is None else G23)


@dataclass(frozen=True)
class Region:
    id: str
    walls: tuple[str, ...]
    plies: tuple[Ply, ...]  # from side A to side B, as the setup lists them
    zero: np.ndarray  # the 0 degree direction, a unit vector
    offset_m: float = 0.0  # where the stack's middle lies from the drawn surface along the normal out of side A (ADR-0169 am. 15)

    @property
    def thickness_m(self) -> float:
        return sum(ply.thickness_m for ply in self.plies)

    @property
    def areal_mass_kg_m2(self) -> float | None:
        """The laminate's mass per area, every ply's density times its thickness; None where a ply's density is not known."""
        if any(ply.density_kg_m3 is None for ply in self.plies):
            return None
        return sum(ply.density_kg_m3 * ply.thickness_m for ply in self.plies)


@dataclass(frozen=True)
class Piece:
    """A named piece of an edge or a hole (ADR-0187): the part of it inside a box (mm), or the whole of it; with neither edge nor hole, a
    piece of the wall's area (amendment 2)."""

    id: str
    wall: str
    edge: str | None
    hole: str | None
    low_mm: tuple[float, float, float] | None
    high_mm: tuple[float, float, float] | None

    @property
    def area(self) -> bool:
        return self.edge is None and self.hole is None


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
class Site:
    """A round place on a flat wall left out of the mesh, for a mesh of its own to be laid in it (`site_mesh`, ADR-0237): the wall, the
    place's middle and radius (mm), and how many elements lie round it, even, so the two meshes share every node of the circle."""

    wall: str
    centre_mm: tuple[float, float, float]
    radius_mm: float
    around: int


@dataclass(frozen=True)
class Support:
    id: str
    on: tuple[tuple[str, str], ...]  # (wall, edge), or (wall, piece) for a piece
    holds: str
    freedoms: tuple[int, ...] = (0, 1, 2, 3, 4, 5)  # the freedoms held, 0 to 2 the translations, 3 to 5 the turns (ADR-0193)
    moves_m: np.ndarray | None = None  # the held translations set to these, in metres, instead of zero (ADR-0193 amendment 2)


@dataclass(frozen=True)
class Load:
    id: str
    kind: str  # "edge force", "point force", "pressure", "acceleration" or "edge moment"
    on: tuple  # (wall, edge) pairs for an edge force, wall ids for a pressure or an acceleration, the one wall of a point force
    force_N: np.ndarray | None = None
    pressure_Pa: float | None = None
    pushes_on: str | None = None
    distribution: str = "uniform"  # a pressure's: "uniform", or "sine" (see the module)
    axes: np.ndarray | None = None  # a sine pressure's two directions in its walls' plane: the first wall's length and across it
    # a pressure's size along directions (ADR-0169 amendment 12): each (unit direction, places m rising, factors), multiplied
    varies: tuple[tuple[np.ndarray, np.ndarray, np.ndarray], ...] = ()
    acts: np.ndarray | None = None  # a pressure's fixed unit direction, per projected area, in place of its walls' normal
    at_m: np.ndarray | None = None  # a point force's point
    acceleration: np.ndarray | None = None  # an acceleration's, m/s^2, of its walls' own mass
    moment_Nm: np.ndarray | None = None  # an edge moment's total, N m about the part's axes (ADR-0193 amendment 3)


@dataclass(frozen=True)
class Probe:
    id: str
    name: str | None
    wall: str
    at_m: np.ndarray
    heights: tuple[tuple[str, float], ...] = ()  # ("mm", v) or ("of_thickness", share) out of side A from the middle (ADR-0198 am. 4)


@dataclass(frozen=True)
class PathLine:
    id: str
    name: str | None
    wall: str
    start_m: np.ndarray
    end_m: np.ndarray
    points: int


@dataclass(frozen=True)
class Connection:
    """Two walls bonded face to face (ADR-0204): `on`, bonded on `base`, its nodes tied to `base`'s elements under them, or glued to
    them through `adhesive` where one is stated (amendment 1)."""

    id: str
    name: str | None
    base: str
    on: str
    adhesive: Adhesive | None = None


@dataclass(frozen=True)
class Setup:
    regions: tuple[Region, ...]
    supports: tuple[Support, ...]
    loads: tuple[Load, ...]
    criterion: str  # the engine's name: "max_stress", ...
    probes: tuple[Probe, ...] = ()
    pieces: tuple[Piece, ...] = ()
    refine: tuple[Refine, ...] = ()
    paths: tuple[PathLine, ...] = ()  # straight lines on walls read at evenly spaced points (ADR-0198 amendment 1)
    elements: str = "shell"  # "shell", or "solid": each ply a layer of bricks, solved in CalculiX (`part_solid`, ADR-0201)
    analysis: str = "static"  # "static"; "frequencies", the natural modes on our shell (`part_modes`, ADR-0202); or "buckling", the
    # answer to the loads and the factors on them that buckle the part, on our shell (amendment 1); or "progressive", its plies
    # followed to failure as the loads rise (`part_damage`, ADR-0205)
    modes: int = 6  # the lowest natural modes a frequencies analysis finds, or buckling modes a buckling analysis
    f12_star: float | None = None  # Tsai-Wu's interaction term f12 / sqrt(f11 f22), stated with that criterion (ADR-0198 amendment 3)
    connections: tuple[Connection, ...] = ()  # walls bonded face to face (ADR-0204)
    fracture: tuple[tuple[str, tuple[float, float, float, float]], ...] = ()  # each material's fracture energies, J/m^2 (ADR-0205 am. 1)
    law: str = "ply discount"  # a progressive analysis's: "ply discount" or "crack band" (ADR-0205 am. 1)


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
    holes: list[dict] = field(default_factory=list)  # each map hole as meshed: its wall, id, shape, span, elements round it and nodes on it
    round_a_hole: int = 64  # the elements round a round hole the mesh was made with (`ring_edge`; ROUND_A_HOLE unless a study refined it)
    along: dict[str, object] = field(default_factory=dict)  # each wall whose elements lie along its plies' fibres: its rows (`part_along`)
    not_along: str | None = None  # why a wall with holes and a crack band's plies is meshed in rings instead
    layered: bool = False  # whether the elements next to its holes lie in layers along them (`RING_LAYERS`)
    pieces: tuple[Piece, ...] = ()  # the pieces the surfaces were cut for
    areas: dict[str, np.ndarray] = field(default_factory=dict)  # each piece of a wall's area: its elements (ADR-0187 amendment 2)
    refine: tuple[Refine, ...] = ()  # where the mesh was made finer
    connections: tuple[Connection, ...] = ()  # the walls bonded face to face it was meshed for (ADR-0204)
    ties: tuple = ()  # facet_shell.Tie: each node of a wall bonded on rigidly, tied to the element under it (`bonded_ties`)
    bonds: dict = field(default_factory=dict)  # each connection's id: {"overlap_mm2", "tied_nodes", "alike"} (`bonded_ties`)
    glued: tuple = ()  # facet_shell.Glued: each node of a wall bonded on through an adhesive, glued to the element under it
    # (`adhesive_layers`, ADR-0204 amendment 1); its connection's bonds entry holds its "layer", the slice of them that are its
    laid_across: dict[str, int] = field(default_factory=dict)  # each narrow wall laid in rows across its narrowest span: its rows (`_lay_across`)
    across: int = 0  # the rows asked across a narrow wall (`ACROSS_OURS`, fewer under a ceiling, more in the displacement's study); 0, none
    site_nodes: np.ndarray | None = None  # the corner nodes on a `Site`'s circle, whose inside this mesh leaves out (ADR-0237); None, no site
    turns_stay: tuple | None = None  # (`part_rigid.turns_key`, free motions, centre): a setup whose free turns its solve reads its supports' forces for (ADR-0169 amendment 22)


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
    shear_share: float | None = None  # our shell's: the energy stored in shear through the thickness over that in bending, the part's
    wall_shear_shares: dict[str, float | None] = field(default_factory=dict)  # and each wall's (`part_shell.shear_shares`)
    # our shell's: every ply face it reads at an edge, a free edge's corners, a hole's sides and a clamped edge's sides (ADR-0182
    # amendments 3, 8 and 14), `point` the index of the place read (each place's faces taken through the thickness together)
    edges: Points | None = None
    # mode 1's shape at the corners, its translations (n, 3) in no unit: a buckling solve's (ADR-0202 amendment 1) or a natural mode's
    # (ADR-0202), kept for the result field the job writes beside the answer (`part_field`, ADR-0223); None for any other analysis
    mode_shape: np.ndarray | None = None
    # our shell's own solution (`facet_shell.FacetSolution`: every node's six freedoms), kept for the displacement study's check of the
    # part's corners, which asks of it whether a firmer tie could move it before it solves the mesh again (ADR-0182 amendment 18)
    facet: object | None = None
    # a buckling solve's mode 1 as our shell's solution, its shape for the displacement (every node's six freedoms), kept for the study
    # of the lowest factor's check of the part's corners, which asks the same of the mode as of the solution (ADR-0202 amendment 4)
    mode_facet: object | None = None
    # what the check of its buckling asks (`part_beside`, ADR-0202 amendment 7): each load case's id, its solution on our shell and the
    # factor its plies carry, for a setup with load cases; and the same setup solved on coarser meshes, the coarsest first, where the
    # displacement's study solved them
    cases: tuple[tuple[str, object, float | None], ...] = ()
    coarser: tuple["Solved", ...] = ()
    work: float = 0.0  # what following its plies to failure took, a mesh left for its work included (`facet_steps.SteppedShell.work`)


def answering_shell(part_map: dict) -> str:
    """The shell that answers this part (ADR-0182 amendment 4): `SHELL`, a part with a hole too (amendment 8: our shell's rings round a
    hole are refined until its answer settles, `part_hole_study`)."""
    return SHELL


# A break followed on elements laid along the fibres is stopped once its solves have taken this much work (`facet_steps.SteppedShell.work`),
# and the part is solved in rings. By work and not by the clock (ADR-0205 amendment 14): the same part answers on the same mesh however
# fast the machine is that minute. Of twelve plates an engineer might send, the most any took was 284 (200 by 100 mm, two holes, 22,400
# elements) and the next 236 (200 by 50 mm of [0]8, a hole of 10 mm), so none lies within a tenth of the limit; the rings of the first took
# 159 more, and both with the rest of the job end inside `part_job.FOLLOWED_S`
ALONG_WORK = 330.0
IN_TURN = "a job that solves the part several times over does not have the time for it"  # why such a job's elements are laid in rings


class OutOfTime(Exception):
    """A job's own time ran out while its part was followed to failure: it has no answer, and never another mesh's (ADR-0205 amendment 14)."""


def solve(step_path: Path | str, part_map: dict, setup: dict, element_size_mm: float | None = None, workdir: Path | str | None = None,
          ccx: str | None = None, most_elements: int | None = None, on_stage: Callable[[str], None] | None = None,
          model: PartModel | None = None, round_a_hole: int | None = None, size_rule: str | None = None, shell: str | None = None,
          plane: bool = True, across: int | None = None, drilling: float | None = None,
          load_cases: list[tuple[dict, dict, dict[str, float]]] | None = None, in_rings: str | None = None,
          most_work: float | None = None, until: float | None = None) -> Solved:
    """`solve_part`, keeping the model, the displacements and the printed points beside the part-result, solved on the shell `shell`
    names, "ours" or "calculix", and by default the one that answers the part (`answering_shell`, ADR-0182 amendment 4), CalculiX
    when a support holds an edge that runs along none of the part's axes (ADR-0169 amendment 8, which our shell refuses): our shell takes
    the mesh made here and needs no CalculiX (`part_shell.solve_model`), so `workdir` and `ccx` are CalculiX's alone. With
    `most_elements`, a part whose surfaces take more elements than that at the element size is refused, a ceiling stated for
    `CEILING_PLIES` plies and lowered for more (`most_elements_for`): before it is meshed, by its area at that size
    (`expected_elements`) and each wall's plies over its area, and once meshed, by its mesh, which `_generate` lets hold up to twice
    that, and each element's plies. A size the request does not give is the rule's, made larger when its count would pass the ceiling
    (`size_within_ceiling`, ADR-0169 amendment 1). `on_stage` is told each stage as it begins: `check` (the map and the setup), `mesh`,
    `solve` (CalculiX, or our shell) and `read` (the answer from what CalculiX printed, or from our solve). `model`, a mesh
    `build_model` made of this map for a setup with the same regions on the same walls, the same 0 degree directions, supports and
    loads, is solved again with this setup's plies instead of meshing the part again (ADR-0173: a layup design solves one mesh round
    after round); its element size is the solve's. `round_a_hole`, the elements round a round hole (`ROUND_A_HOLE` when not given), is
    what the study of the holes' rings refines (`part_hole_study`); `size_rule` says where a size the study passes on came from. With
    `plane` False, CalculiX solves a sheet loaded in its plane as its composite shells all the same, the model its Abaqus and Ansys files
    state (`part_files`, ADR-0180 amendment 1). `across`, the rows our shell lays across a narrow wall (`ACROSS_OURS` when not given,
    ADR-0182 amendment 9), is what the study of the displacement refines with the size (`part_settle`); a ceiling lowers it as it
    lowers the default. `drilling`, our shell's drilling penalty as a share of `facet_shell.shear_mean(A)` (`facet_shell.DRILLING` when None), is what the
    study's check of a part's corners changes (`part_settle.corner_check`, ADR-0182 amendment 10). `load_cases`, a setup's load cases
    as `part_cases.load_case_setups` makes them, with `setup` the same setup with all its loads (ADR-0169 amendment 13), solves each
    case on the one mesh and answers the governing case whole with every case's row beside it: on our shell each load once and the
    cases summed from them (`part_shell.solve_model_cases`), else each case's setup solved in turn. `in_rings`, why no wall's elements
    are to lie along its plies' fibres (`build_model`), given by a job that solves the part several times on meshes of one kind.
    `most_work`, what following the plies to failure may take on whichever mesh, past which `facet_steps.TooMuchWork` is raised; without
    it a job's part laid along its fibres is given `ALONG_WORK` and then solved in rings. `until`, the moment (`time.perf_counter`) a
    job's time runs out: a part still being followed to failure then has no answer, and `OutOfTime` is raised."""
    stage = on_stage or (lambda _: None)
    stage("check")
    surface_walls(part_map)
    setup_ready(part_map, setup)
    stated = read_setup(part_map, setup)
    chosen = shell is None
    shell = answering_shell(part_map) if chosen else shell
    if shell not in SHELLS:
        raise ValueError(f"No shell {shell!r}: the shells are {SHELLS}")
    if model is not None:
        _same_mesh(model, stated)
        element_size_mm = model.element_size_mm
    if element_size_mm is not None and (isinstance(element_size_mm, bool) or not isinstance(element_size_mm, (int, float))
                                        or not math.isfinite(element_size_mm) or element_size_mm <= 0):
        raise PartSolveRefused("The element size must be a positive number of millimetres")
    round_a_hole = ROUND_A_HOLE if round_a_hole is None else int(round_a_hole)
    across = (ACROSS_OURS if across is None else int(across)) if shell == "ours" else 0  # our shell's rows across narrow walls (ADR-0182
    # amendment 9); fewer where a ceiling binds
    if stated.elements == "solid" or stated.connections:
        across = 0  # none for walls solved as solid layers in CalculiX (ADR-0201), nor where walls bonded face to face are meshed alike
        # node over node (ADR-0204): the rows' grid and the overlap's copied mesh are not put together yet (`build_model`)
    if most_elements is not None and stated.elements == "solid":  # a brick per ply costs more than a shell's ply (ADR-0201)
        most_elements = max(1, most_elements // SOLID_COSTS)
    pulled = pull_element_size(part_map, stated) if element_size_mm is None and model is None and shell == "ours" else None
    if most_elements is not None:
        plies_of = {wall: len(region.plies) for region in stated.regions for wall in region.walls}
        plies = [plies_of[wall["id"]] for wall in part_map["walls"]]
        most = most_elements_for(most_elements, plies, [float(wall["area_mm2"]) for wall in part_map["walls"]])
        lowered = plies if most < most_elements else None
        if element_size_mm is None:  # the rule's size, made larger when the ceiling would refuse it (ADR-0169 amendment 1)
            element_size_mm, size_rule = size_within_ceiling(part_map, most, lowered)
            if pulled is not None and pulled[0] > element_size_mm:
                element_size_mm, size_rule, across = *pulled, pull_rows(part_map, pulled[0], across)
        expected = expected_elements(part_map, element_size_mm, round_a_hole)
        if expected > most:
            raise too_many_elements(expected, most, element_size_mm, about=True, plies=lowered)
        if across:
            across = narrow_floor(part_map, element_size_mm, most - expected, most_rows=across)
    elif pulled is not None and pulled[0] > default_element_size(part_map)[0]:
        element_size_mm, size_rule, across = *pulled, pull_rows(part_map, pulled[0], across)
    began = time.perf_counter()
    stage("mesh")
    if model is None:
        with timed("geometry_mesh_s"):
            model = build_model(Path(step_path), part_map, stated, element_size_mm, size_rule, round_a_hole, across, in_rings=in_rings)
    if most_elements is not None:
        count, plies = int(model.mesh.elements.shape[0]), np.array([len(region.plies) for region in stated.regions])[model.region_of]
        most = most_elements_for(most_elements, plies)
        if count > most and model.along:  # the rows along its fibres take more than a mesh in rings: the part is solved on that, and it is said
            model = build_model(Path(step_path), part_map, stated, element_size_mm, size_rule, round_a_hole, across, along=False)
            model.not_along = f"laid along them the mesh would take {count:,} elements, and a solve here takes at most {most:,}"
            count = int(model.mesh.elements.shape[0])
            most = most_elements_for(most_elements, np.array([len(region.plies) for region in stated.regions])[model.region_of])
        if count > most:
            raise too_many_elements(count, most, model.element_size_mm, plies=plies if most < most_elements else None)
    if load_cases is not None:  # a setup's load cases, each on this one mesh (ADR-0169 amendment 13)
        holds = held_nodes(model, stated)[1]
        axes = chosen and any(hold.axes is not None for hold in holds.values()) and not one_held_own(holds)
        if one_held_own(holds) and shell == "calculix" and not chosen:
            raise PartSolveRefused(ONE_HELD_REFUSED)
        if one_held_own(holds):
            shell = "ours"
        if stated.analysis == "static" and stated.elements == "shell" and shell == "ours" and not axes:
            from .part_shell import solve_model_cases

            return solve_model_cases(model, stated, part_map, stage, began, drilling,
                                     [(case, read_setup(part_map, own), factors) for case, own, factors in load_cases])
        return _each_case(step_path, part_map, model, load_cases, stage, workdir=workdir, ccx=ccx, round_a_hole=round_a_hole,
                          size_rule=size_rule, shell=None if chosen else shell, plane=plane, across=across, drilling=drilling)
    if stated.analysis == "frequencies":  # the natural modes, on our shell whichever shell would answer the part (ADR-0202)
        from .part_modes import solve_modes

        return solve_modes(model, stated, part_map, stage, began)
    if stated.analysis == "progressive":  # the answer to the loads, then its plies followed to failure on our shell (ADR-0205)
        from .facet_steps import TooMuchWork
        from .part_damage import solve_progressive

        def in_time(name: str) -> None:
            if until is not None and time.perf_counter() > until:
                raise OutOfTime
            stage(name)

        left = 0.0
        if model.along and most_elements is not None and most_work is None:  # a job's elements along the fibres have their work: past it
            try:  # the part is solved in rings, and it is said
                return solve_progressive(model, stated, part_map, in_time, began, ALONG_WORK)
            except TooMuchWork as over:
                left = over.work
                model = build_model(Path(step_path), part_map, stated, element_size_mm, size_rule, round_a_hole, across, along=False)
                model.not_along = "laid along them the solve would take more work than it is given here"
        solved = solve_progressive(model, stated, part_map, in_time, began, most_work)
        return replace(solved, work=solved.work + left) if left else solved
    if stated.analysis == "buckling":  # the answer to the loads and the factors that buckle the part, on our shell (amendment 1)
        from .part_modes import solve_buckling

        return solve_buckling(model, stated, part_map, stage, began, drilling)
    if stated.elements == "solid":  # the walls as solid layers, in CalculiX whichever shell would answer them (ADR-0201)
        from .part_solid import solve_solid

        return solve_solid(model, stated, part_map, stage, began, workdir, ccx)
    if shell == "ours" and turns_to_check(model, stated) is not None:  # our shell reads its supports' forces for a free turn its
        from .part_shell import solve_model  # supports' moves act on, held meanwhile (ADR-0169 amendment 22)

        return solve_model(model, stated, part_map, stage, began, drilling)
    holds = held_nodes(model, stated)[1]
    if one_held_own(holds):  # a node held in its own axes in one displacement slides in CalculiX's transform (ADR-0169 amendment 18)
        if shell == "calculix" and not chosen:
            raise PartSolveRefused(ONE_HELD_REFUSED)
        shell = "ours"
    elif shell == "ours" and chosen and any(hold.axes is not None for hold in holds.values()):
        shell = "calculix"  # CalculiX holds an edge in its own axes, as it was chosen to before our shell could (ADR-0169 amendment 8)
    if shell == "calculix" and has_core(stated):
        raise PartSolveRefused(CORE_SHELL_REFUSED)
    if shell == "calculix" and any(region.offset_m for region in stated.regions):
        raise PartSolveRefused(OFFSET_SHELL_REFUSED)
    if shell == "ours":
        from .part_shell import solve_model  # it reads this module's model and answer: imported here, so neither imports the other first
        return solve_model(model, stated, part_map, stage, began, drilling)
    forces = applied_forces(model, stated)
    probes = probe_places(model, stated)
    path_places(model, stated)  # a path that misses its wall is refused before the solve runs
    with timed("calculix_deck_s"):
        deck = write_deck(model, stated, forces, plane=plane)
    owned = workdir is None
    folder = Path(tempfile.mkdtemp(prefix="part-")) if owned else Path(workdir)
    folder.mkdir(parents=True, exist_ok=True)
    try:
        (folder / "part.inp").write_text(deck, encoding="utf-8")
        stage("solve")
        try:
            with timed("calculix_run_s"):
                run = run_calculix(folder / "part.inp", ccx=ccx, workdir=folder, timeout_s=SOLVER_TIMEOUT_S, threads=SOLVER_THREADS)
        except CalculixError as exc:
            raise solver_refusal(exc) from exc
        stage("read")
        with timed("calculix_read_s"):
            answer, displacements, points = read_answer(model, stated, forces, run.dat_text, part_map, probes, plane=plane)
    finally:
        if owned:
            shutil.rmtree(folder, ignore_errors=True)
    answer["solver"] = {"name": "CalculiX", "version": run.version, "seconds": round(run.elapsed_s, 3)}
    answer["seconds"] = round(time.perf_counter() - began, 3)
    said_beside(answer, model, stated, points)  # a pushed wall whose buckling this answer does not check (ADR-0202 amendment 5)
    return Solved(model, stated, forces, displacements, points, answer)


def _each_case(step_path, part_map: dict, model: PartModel, load_cases: list, stage: Callable[[str], None], **solving) -> Solved:
    """A setup's load cases where they are not summed from each load's solve (CalculiX, solid plies): each case's setup solved in turn
    on the one mesh, the governing case's solve kept whole with every case's row (`part_cases.load_case_row`) beside it."""
    from .part_cases import governing, load_case_row
    from .part_setup import EACH_CASE_MOST

    if len(load_cases) > EACH_CASE_MOST:
        raise PartSolveRefused(f"The setup states {len(load_cases)} load cases, and where each is its own solve (CalculiX, or walls as solid "
                               f"plies) at most {EACH_CASE_MOST} are solved in one job: our shell sums more from one solve per load")
    rows, answers, best = [], [], None
    for k, (case, own, _) in enumerate(load_cases):
        told = (lambda name: stage(name) if name in ("solve", "read") else None) if k == 0 else None
        solved = solve(step_path, part_map, own, model=model, on_stage=told, **solving)
        rows.append(load_case_row(case, solved.answer))
        answers.append(solved.answer)
        if rows[-1]["solver"] != rows[0]["solver"]:
            raise PartSolveRefused(f"Load case {case['id']} was answered by {rows[-1]['solver']} and {rows[0]['id']} by "
                                   f"{rows[0]['solver']}: the cases are set side by side only from one solver")
        if governing(rows) == k:
            best = solved
    assert best is not None
    said_of_cases(best.answer, answers)
    best.answer["governing_case"] = rows[governing(rows)]["id"]
    best.answer["load_cases"] = rows
    return best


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
    named |= {pair for load in setup.loads if load.kind in ("edge force", "edge moment") for pair in load.on}
    named |= pressed_pieces(setup)
    if not named <= set(model.edge_lines):
        raise ValueError("The mesh was made for supports and loads on other edges")
    cut = {piece.id: piece for piece in model.pieces}
    if any(cut.get(piece.id) != piece for piece in setup.pieces if (piece.wall, piece.id) in named):
        raise ValueError("The mesh was made for other pieces")
    if model.refine != setup.refine:
        raise ValueError("The mesh was made finer in other places")
    if model.connections != setup.connections:
        raise ValueError("The mesh was made for other walls bonded on")


def expected_elements(part_map: dict, element_size_mm: float, round_a_hole: int = ROUND_A_HOLE) -> int:
    """About how many elements the map's surfaces take at that size: their area over the square of the size, and the elements the
    rings round their holes add (`ring_elements`), as `_generate` counts the elements a mesh should hold."""
    area = sum(float(wall["area_mm2"]) for wall in part_map["walls"])
    return math.ceil(area / element_size_mm**2 + ring_elements(part_map, element_size_mm, round_a_hole))


def ring_edge(hole: dict, round_a_hole: int = ROUND_A_HOLE) -> float:
    """The element size along a hole of the map, mm: pi times its narrowest span over `round_a_hole` (`ROUND_A_HOLE` unless the study of
    the holes' rings refines it), so a round hole has that many elements round it and a hole of another shape elements no longer
    (ADR-0169 amendments 3 and 5)."""
    across = float(hole["diameter_mm"]) if hole.get("is") == "round" else float(min(hole["size_mm"]))
    return math.pi * across / round_a_hole


def ring_elements(part_map: dict, element_size_mm: float, round_a_hole: int = ROUND_A_HOLE,
                  finer: dict[tuple[str, str], float] | None = None) -> float:
    """About how many more elements the map's holes take than their area at the solve's size: round each hole, elements of its own
    size (`ring_edge`) growing by `RING_GROWTH` of their distance from it, h = e + g s, out to the solve's size h0. A band of length
    P + 2 pi s at distance s holds 1/h^2 elements per unit area where the rest holds 1/h0^2, so the hole of perimeter P adds

        integral from 0 to (h0 - e)/g of (P + 2 pi s)(1/h^2 - 1/h0^2) ds
          = [(P - 2 pi e/g)(1/e - 1/h0) + (2 pi/g) ln(h0/e)]/g - [P r + pi r^2]/h0^2, r = (h0 - e)/g,

    a round hole's perimeter its own, another shape's the rectangle's round it. A hole a setup makes finer (`finer`, `hole_refined`) is
    ringed at that size where it is the smaller."""
    h0, g, extra, finer = float(element_size_mm), RING_GROWTH, 0.0, finer or {}
    for wall in part_map["walls"]:
        for hole in wall.get("holes") or []:
            e = min(ring_edge(hole, round_a_hole), finer.get((wall["id"], hole["id"]), math.inf))
            if e >= h0:
                continue
            perimeter = math.pi * float(hole["diameter_mm"]) if hole.get("is") == "round" else 2.0 * sum(float(v) for v in hole["size_mm"])
            r = (h0 - e) / g
            extra += ((perimeter - 2 * math.pi * e / g) * (1 / e - 1 / h0) + 2 * math.pi / g * math.log(h0 / e)) / g
            extra -= (perimeter * r + math.pi * r**2) / h0**2
            layers = ring_layers(e, h0)  # the layers hold P / e elements each, where the band they fill held its free share
            outer = e * (1 + g) ** layers
            extra += perimeter / e * layers - ((perimeter - 2 * math.pi * e / g) * (1 / e - 1 / outer) + 2 * math.pi / g * math.log(outer / e)) / g
    return extra


def ring_layers(edge: float, size_mm: float) -> int:
    """How many layers of quadrilaterals lie along a hole whose ring's elements are `edge` long, in a mesh of `size_mm`: `RING_LAYERS`,
    fewer where the layers would grow past the solve's size."""
    return max(0, min(RING_LAYERS, math.floor(math.log(size_mm / edge) / math.log(1.0 + RING_GROWTH) + 1e-9)))


def narrow_elements(part_map: dict, element_size_mm: float, across: int) -> float:
    """About how many more elements the walls `narrow_floor` lays `across` rows across take than their area at the size: each wall of
    four edges and no hole narrower than that many elements, its length (area over narrowest span) over the size, rounded up, times
    `across`, each made even as `_lay_across` makes them, less its area over the size squared."""
    extra = 0.0
    for wall in part_map["walls"]:
        span, area = float(wall["size_mm"][1]), float(wall["area_mm2"])
        if span / element_size_mm < across and not wall.get("holes") and len(wall["edges"]) == 4:
            along = math.ceil(round(area / span / element_size_mm, 6))
            extra += (along + along % 2) * (across + across % 2) - area / element_size_mm**2
    return max(extra, 0.0)


def narrow_floor(part_map: dict, element_size_mm: float, room: float | None = None, most_rows: int | None = None) -> int:
    """The rows across their narrowest span our shell lays the narrow walls in (ADR-0182 amendment 9): `ACROSS_OURS` (or `most_rows`),
    or, where a solve's ceiling leaves `room` for fewer more elements than that takes, the most that fits; 0 when not even
    `ACROSS_NARROWEST` fits, and the walls are meshed at the size alone."""
    for across in range(ACROSS_OURS if most_rows is None else most_rows, ACROSS_NARROWEST - 1, -1):
        if room is None or narrow_elements(part_map, element_size_mm, across) <= room:
            return across
    return 0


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


def too_many_elements(elements: int, most: int, element_size_mm: float, about: bool = False, plies=None) -> PartTooLarge:
    """The refusal of a part whose mesh is larger than a solve here takes, in the solve's own words for a model too large; `plies`
    (each wall's or element's), given when its laminates lowered the most it takes, are said with it."""
    return PartTooLarge(f"At {element_size_mm:g} mm the part's surfaces {'would take about' if about else 'take'} {elements:,} elements, "
                            f"and a solve here takes at most {most:,}{_of_plies(plies)}: give a larger element size", elements)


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
                               "and solids are not solved yet")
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

    from anisotropy_fea.part_setup import (MATERIAL_ID, PartSetupRefused, drawn_offset_mm, own_material, read_connection, read_drawn_at,
                                            read_material, read_piece, read_refine)

    walls = surface_walls(part_map)
    if not isinstance(setup, dict) or setup.get("schema") != SETUP_SCHEMA:
        raise PartSolveRefused(f"The setup is not a part setup ({SETUP_SCHEMA})")
    if setup.get("cases"):  # each is solved as its own setup (ADR-0169 amendment 13), never all its loads at once
        raise PartSolveRefused("The setup states load cases, and each is solved as its own setup (`part_cases.solve_load_cases`): solve "
                               "it as a part's job, or solve one case's setup")
    own: dict[str, Lamina] = {}
    own_density: dict[str, float | None] = {}
    shear: dict[str, tuple[float | None, float | None]] = {}
    own_core: dict[str, float | None] = {}  # the setup's own cores and their shear strengths (ADR-0169 amendment 14)
    for k, stated in enumerate(setup.get("materials") or [], start=1):
        try:
            material = read_material(stated, k)
        except PartSetupRefused as refused:
            raise PartSolveRefused(str(refused)) from None
        made = own_material(material)
        if isinstance(made, str):
            raise PartSolveRefused(f"Material {material.id} ({material.name}) cannot be a ply: {made}")
        own[material.id] = made.lamina
        own_density[material.id] = made.density_kg_per_m3
        if material.is_core:
            own_core[material.id] = None if material.core_strength_MPa is None else material.core_strength_MPa * MPA
        shear[material.id] = tuple(None if value is None else value * MPA for value in (material.G13_MPa, material.G23_MPa))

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
            if "core" in ply:
                plies.append(_core_ply(ply, where, own, own_density, own_core))
                continue
            material = _text(ply.get("material"), f"{where}'s material")
            dataset = ply.get("dataset")
            if MATERIAL_ID.fullmatch(material):
                if material in own_core:
                    raise PartSolveRefused(f"{where}: {material} is a core, stated as a core layer ({{\"core\": \"{material}\", ...}})")
                if material not in own or dataset is not None:
                    raise PartSolveRefused(f"{where}: {material} is not a material the setup states" if material not in own else
                                           f"{where}: {material} is the setup's own material, which has no dataset")
                angle = _number(ply.get("angle_degrees"), f"{where}'s angle")
                thickness = _number(ply.get("thickness_mm"), f"{where}'s thickness")
                if thickness <= 0:
                    raise PartSolveRefused(f"{where}'s thickness must be more than zero")
                plies.append(Ply(material, own[material], angle, thickness * MM, density_kg_m3=own_density[material],
                                 shear_moduli=shear[material]))
                continue
            try:
                record = find_dataset(material, dataset)
            except ValueError:
                raise PartSolveRefused(f"{where}: the material library has no {material}" + (f" with the dataset {dataset}" if dataset else "")) from None
            if record.get("family") == "Sandwich cores":
                raise PartSolveRefused(f"{where} is a core ({material}), stated as a core layer ({{\"core\": \"{material}\", ...}})")
            try:
                found = library_material(material, dataset)
                lamina = found.lamina
            except ValueError:
                raise PartSolveRefused(f"{where}: the library gives {material} no elastic constants for a ply") from None
            angle = _number(ply.get("angle_degrees"), f"{where}'s angle")
            thickness = _number(ply.get("thickness_mm"), f"{where}'s thickness")
            if thickness <= 0:
                raise PartSolveRefused(f"{where}'s thickness must be more than zero")
            plies.append(Ply(material if not dataset else f"{material}/{dataset}", lamina, angle, thickness * MM, found.density_kg_per_m3))
        zero = region.get("zero_degrees")
        if not isinstance(zero, list) or len(zero) != 3:
            raise PartSolveRefused(f"Region {ident}'s zero_degrees is a direction of three numbers, x, y and z")
        zero = np.array([_number(v, f"Region {ident}'s zero_degrees") for v in zero])
        if not np.linalg.norm(zero) > 0:
            raise PartSolveRefused(f"Region {ident}'s zero_degrees has no length")
        try:
            drawn_at = read_drawn_at(region.get("drawn_at", "middle"), f"Region {ident}")
        except PartSetupRefused as refused:
            raise PartSolveRefused(str(refused)) from None
        thickness_mm = sum(ply.thickness_m for ply in plies) / MM
        if not isinstance(drawn_at, str) and not 0 <= drawn_at <= thickness_mm:
            raise PartSolveRefused(f"Region {ident}'s drawn surface lies {drawn_at:g} mm from side A, outside its {thickness_mm:g} mm stack")
        regions.append(Region(ident, tuple(listed), tuple(plies), zero / np.linalg.norm(zero),
                              offset_m=drawn_offset_mm(drawn_at, thickness_mm) * MM))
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
            if pieces[read.piece].area:
                raise PartSolveRefused(f"{read.id} names piece {read.piece}, a piece of a wall's area, and the mesh is made finer along an "
                                       "edge, a hole or a piece of one")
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
        freedoms = held_freedoms(support)
        if holds not in HOLDS or (holds not in SIMPLE and not freedoms):
            raise PartSolveRefused(f"Support {ident} holds its edges clamped, pinned, simply supported (along itself, or {SIMPLY_FREE}), "
                                   f"held in chosen freedoms or as a symmetry plane, not {holds!r}")
        on = support.get("on")
        if not isinstance(on, list) or not on:
            raise PartSolveRefused(f"Support {ident} names no edge")
        pairs = tuple(edge(item, f"Support {ident}") for item in on)
        if len(set(pairs)) != len(pairs):
            raise PartSolveRefused(f"Support {ident} names an edge twice")
        if holds in (*SIMPLE, "symmetry") and any(pieces[p].area for _, p in pairs if p in pieces):
            raise PartSolveRefused(f"Support {ident} holds a piece of a wall's area, which is clamped, pinned or held in chosen freedoms, "
                                   "not simply supported nor a symmetry plane")
        moves = support.get("moves_mm")
        if moves is not None:
            moves = _point_m(moves, f"Support {ident}'s moves_mm")
            if any(moves[d] != 0 and d not in freedoms for d in range(3)) or not np.any(moves):
                raise PartSolveRefused(f"Support {ident} moves only the translations it holds, and by something other than zero")
        supports.append(Support(ident, pairs, holds, freedoms, moves))
    # a part held nowhere is solved only where its loads balance: then it is held as a whole alone (`part_rigid`, ADR-0169 amendment
    # 17); where they do not, no hold is added and the solve says the part moves without bound, as before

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
            if any(pieces[p].area for _, p in pairs if p in pieces):
                raise PartSolveRefused(f"Load {ident} is spread along edges, and names a piece of a wall's area")
            force = load.get("force_N")
            if not isinstance(force, list) or len(force) != 3:
                raise PartSolveRefused(f"Load {ident}'s force_N is three numbers, newtons along x, y and z")
            force = np.array([_number(v, f"Load {ident}'s force") for v in force])
            if not np.linalg.norm(force) > 0:
                raise PartSolveRefused(f"Load {ident}'s force is zero")
            loads.append(Load(ident, kind, pairs, force_N=force))
        elif kind == "edge moment":
            pairs = tuple(edge(item, f"Load {ident}") for item in on)
            if len(set(pairs)) != len(pairs):
                raise PartSolveRefused(f"Load {ident} names an edge twice")
            if any(pieces[p].area for _, p in pairs if p in pieces):
                raise PartSolveRefused(f"Load {ident} is spread along edges, and names a piece of a wall's area")
            moment = _point_m(load.get("moment_N_mm"), f"Load {ident}'s moment_N_mm")
            if not np.linalg.norm(moment) > 0:
                raise PartSolveRefused(f"Load {ident}'s moment is zero")
            loads.append(Load(ident, kind, pairs, moment_Nm=moment))
        elif kind == "acceleration":
            for wall in on:
                if not isinstance(wall, str) or wall not in walls:
                    raise PartSolveRefused(f"Load {ident} names wall {wall}, which the part map does not have")
            if len(set(on)) != len(on):
                raise PartSolveRefused(f"Load {ident} names a wall twice")
            acceleration = load.get("acceleration_m_s2")
            if not isinstance(acceleration, list) or len(acceleration) != 3:
                raise PartSolveRefused(f"Load {ident}'s acceleration_m_s2 is three numbers, m/s^2 along x, y and z")
            acceleration = np.array([_number(v, f"Load {ident}'s acceleration") for v in acceleration])
            if not np.linalg.norm(acceleration) > 0:
                raise PartSolveRefused(f"Load {ident}'s acceleration is zero")
            loads.append(Load(ident, kind, tuple(on), acceleration=acceleration))
        elif kind == "pressure":
            named_on = []
            for wall in on:
                if isinstance(wall, dict) and set(wall) == {"piece"}:  # a piece of a wall's area (ADR-0187 amendment 2)
                    piece = pieces.get(wall["piece"]) if isinstance(wall["piece"], str) else None
                    if piece is None or not piece.area:
                        raise PartSolveRefused(f"Load {ident} names piece {wall['piece']}, which the setup's pieces do not state as a piece "
                                               "of a wall's area")
                    if piece.wall in on:
                        raise PartSolveRefused(f"Load {ident} pushes on wall {piece.wall} and on piece {piece.id} of it both")
                    named_on.append(piece.id)
                    continue
                if not isinstance(wall, str) or wall not in walls:
                    raise PartSolveRefused(f"Load {ident} names wall {wall}, which the part map does not have")
                named_on.append(wall)
            if len(set(named_on)) != len(named_on):
                raise PartSolveRefused(f"Load {ident} names a wall twice")
            on = named_on
            if load.get("distribution") == "sine" and any(item in pieces for item in on):
                raise PartSolveRefused(f"Load {ident} is a sine, which is put on whole walls, not on a piece of a wall's area")
            pressure = _number(load.get("pressure_kPa"), f"Load {ident}'s pressure")
            if pressure <= 0:
                raise PartSolveRefused(f"Load {ident}'s pressure must be more than zero; pushes_on says which side it pushes")
            acts = _acts(load.get("acts"), ident)
            if acts is None and load.get("pushes_on") not in SIDES:
                raise PartSolveRefused(f"Load {ident} pushes on side_a or side_b")
            distribution = load.get("distribution", "uniform")
            if distribution not in DISTRIBUTIONS:
                raise PartSolveRefused(f"Load {ident}'s pressure is uniform or a sine, not {distribution!r}")
            varies = _varies(load.get("varies"), ident)
            if varies and distribution == "sine":
                raise PartSolveRefused(f"Load {ident} is a sine and varies along a line both: state one way its size varies")
            axes = _sine_axes(ident, [walls[w] for w in on]) if distribution == "sine" else None
            loads.append(Load(ident, kind, tuple(on), pressure_Pa=pressure * KPA, pushes_on=None if acts is not None else load["pushes_on"],
                              distribution=distribution, axes=axes, varies=varies, acts=acts))
        else:
            raise PartSolveRefused(f"Load {ident} is an edge force, a point force, a pressure, an acceleration or an edge moment, not {kind!r}")
    if not loads and setup.get("analysis", "static") != "frequencies":  # a part's natural frequencies take none (ADR-0202)
        if not any(support.moves_m is not None for support in supports):
            raise PartSolveRefused("The setup puts no load on the part")
    probes = []
    for k, probe in enumerate(setup.get("probes") or []):
        ident = _text(probe.get("id") if isinstance(probe, dict) else None, f"probe {k + 1}'s id")
        wall = probe.get("wall")
        if not isinstance(wall, str) or wall not in walls:
            raise PartSolveRefused(f"Probe {ident} is on wall {wall}, which the part map does not have")
        heights = tuple((next(iter(h)), _number(next(iter(h.values())), f"Probe {ident}'s height")) for h in probe.get("heights") or []
                        if isinstance(h, dict) and len(h) == 1 and next(iter(h)) in ("mm", "of_thickness"))
        if len(heights) != len(probe.get("heights") or []):
            raise PartSolveRefused(f"Probe {ident}'s heights are each {{\"mm\": a height}} or {{\"of_thickness\": a share of the thickness}}")
        probes.append(Probe(ident, probe.get("name"), wall, _point_m(probe.get("at_mm"), f"Probe {ident}'s at_mm"), heights))
    if len({probe.id for probe in probes}) != len(probes):
        raise PartSolveRefused("Two probes have one id")
    paths = []
    for k, path in enumerate(setup.get("paths") or []):
        ident = _text(path.get("id") if isinstance(path, dict) else None, f"path {k + 1}'s id")
        wall = path.get("wall")
        if not isinstance(wall, str) or wall not in walls:
            raise PartSolveRefused(f"Path {ident} is on wall {wall}, which the part map does not have")
        points = path.get("points", PATH_POINTS)
        if isinstance(points, bool) or not isinstance(points, int) or not 2 <= points <= 201:
            raise PartSolveRefused(f"Path {ident}'s points is a whole number from 2 to 201")
        paths.append(PathLine(ident, path.get("name"), wall, _point_m(path.get("from_mm"), f"Path {ident}'s from_mm"),
                              _point_m(path.get("to_mm"), f"Path {ident}'s to_mm"), points))
    if len({path.id for path in paths}) != len(paths):
        raise PartSolveRefused("Two paths have one id")

    criterion = setup.get("criterion")
    criterion = DEFAULT_CRITERION if criterion is None else criterion.replace("-", "_") if isinstance(criterion, str) else criterion
    if criterion not in CRITERIA:
        raise PartSolveRefused(f"The setup's criterion is one of {', '.join(name.replace('_', '-') for name in CRITERIA)}")
    f12_star = setup.get("f12_star")
    if f12_star is not None:
        f12_star = _number(f12_star, "the setup's f12_star")
        if not -1.0 < f12_star < 1.0:
            raise PartSolveRefused("The setup's f12_star is a number strictly between -1 and 1")
        if criterion != "tsai_wu":
            raise PartSolveRefused("The setup's f12_star is Tsai-Wu's interaction term: state \"criterion\": \"tsai-wu\" with it")
    if criterion == "tsai_wu" and f12_star is None:  # as slice 2's check (part_setup._criterion) says it
        raise PartSolveRefused(TSAI_WU_NEEDS)
    for region in regions:
        for n, ply in enumerate(region.plies, start=1):
            if criterion == "max_strain" and ply.lamina.strain_limits is None:
                raise PartSolveRefused(f"Region {region.id}'s ply {n}: maximum strain needs each ply's strain limits, which the library "
                                       f"does not state for {ply.material}: choose max-stress or tsai-hill")
    elements = setup.get("elements", "shell")
    if elements not in ("shell", "solid"):
        raise PartSolveRefused("The setup's elements is \"shell\" or \"solid\"")
    analysis = setup.get("analysis", "static")
    if analysis not in ("static", "frequencies", "buckling", "progressive"):
        raise PartSolveRefused("The setup's analysis is \"static\", \"frequencies\", \"buckling\" or \"progressive\"")
    modes = setup.get("modes", 4 if analysis == "buckling" else 6)
    if "modes" in setup and analysis in ("static", "progressive"):
        raise PartSolveRefused("The setup's modes are a frequencies or a buckling analysis's: state \"analysis\": \"frequencies\" or "
                               "\"buckling\" with them")
    connections = []
    for k, stated in enumerate(setup.get("connections") or [], start=1):
        try:
            read = read_connection(stated, k)
        except PartSetupRefused as refused:
            raise PartSolveRefused(str(refused)) from None
        if read.base not in walls or read.on not in walls:
            raise PartSolveRefused(f"Connection {read.id} names a wall the map does not hold")
        connections.append(Connection(id=read.id, name=read.name, base=read.base, on=read.on, adhesive=read.adhesive))
    fracture = []
    for k, stated in enumerate(setup.get("fracture_energies") or [], start=1):
        try:
            fracture.append(read_fracture_energies(stated, k))
        except PartSetupRefused as refused:
            raise PartSolveRefused(str(refused)) from None
    if fracture and analysis != "progressive":
        raise PartSolveRefused("The setup's fracture_energies soften the plies of a progressive failure analysis: state \"analysis\": "
                               "\"progressive\" with them")
    try:
        law = read_law(setup.get("law"), analysis, bool(fracture))
    except PartSetupRefused as refused:
        raise PartSolveRefused(str(refused)) from None
    return Setup(tuple(regions), tuple(supports), tuple(loads), criterion, tuple(probes), tuple(pieces.values()), tuple(refine),
                 tuple(paths), elements, analysis, int(modes), f12_star, tuple(connections), tuple(fracture), law)


def _acts(value, ident: str) -> np.ndarray | None:
    """A pressure's fixed direction (ADR-0169 amendment 12), a unit vector, or None for one along its walls' normal."""
    if value is None:
        return None
    if not isinstance(value, dict) or value.get("per") != "projected area":
        raise PartSolveRefused(f"Load {ident}'s acts is {{\"along\": [x, y, z], \"per\": \"projected area\"}}")
    along = _point_m(value.get("along"), f"Load {ident}'s acts along", 1.0)
    size = float(np.linalg.norm(along))
    if not size > 0:
        raise PartSolveRefused(f"Load {ident} acts along [0, 0, 0]")
    return along / size


def _varies(value, ident: str) -> tuple[tuple[np.ndarray, np.ndarray, np.ndarray], ...]:
    """A pressure's lines along directions (ADR-0169 amendment 12): each its unit direction, its places in metres (rising) and its
    factors."""
    if value is None:
        return ()
    if not isinstance(value, list) or not 1 <= len(value) <= 2:
        raise PartSolveRefused(f"Load {ident}'s varies lists one or two directions")
    out = []
    for k, item in enumerate(value, start=1):
        what = f"Load {ident}'s varies {k}"
        if not isinstance(item, dict):
            raise PartSolveRefused(f"{what} is {{\"along\": [x, y, z], \"points\": [[s_mm, factor], ...]}}")
        along = _point_m(item.get("along"), f"{what}'s along", 1.0)
        size = float(np.linalg.norm(along))
        points = item.get("points")
        if not size > 0:
            raise PartSolveRefused(f"{what} is along [0, 0, 0]")
        if not isinstance(points, list) or not 2 <= len(points) <= 51 or any(not isinstance(p, list) or len(p) != 2 for p in points):
            raise PartSolveRefused(f"{what}'s points are from 2 to 51 pairs, [s_mm, factor]")
        line = np.array([[_number(a, f"{what}'s point"), _number(b, f"{what}'s point")] for a, b in points])
        if np.any(np.diff(line[:, 0]) <= 0):
            raise PartSolveRefused(f"{what}'s places do not each lie past the one before")
        out.append((along / size, line[:, 0] * MM, line[:, 1]))
    return tuple(out)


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


PULL_BAND = 0.42  # a pull's elements, as a share of the length at which a fibre crack would snap back


def pull_element_size(part_map: dict, stated: Setup) -> tuple[float, str] | None:
    """The element size, mm, for a part pulled to failure by a support that moves, its plies softened by their fracture energies (the
    crack band, ADR-0205 amendment 6), and where it came from; None for any other setup. A fibre crack of energy G in a ply of
    strength X and modulus E1 softens over an element shorter than 2 G E1 / X^2, past which its line snaps back, and gathers into one
    row of elements while they are longer than about a third of it: smaller ones let the break spread over many rows, whose force
    then neither settles nor falls. `PULL_BAND` of the shortest such length keeps the answer's mesh between the two, and the two
    coarser meshes of its study (1.5 and 2.25 times it) under the snap-back. Never fewer than `ACROSS_NARROWEST` across the narrowest wall."""
    from .part_damage import energies_of

    if stated.analysis != "progressive" or stated.law != "crack band" or not any(
            support.moves_m is not None and np.any(support.moves_m) for support in stated.supports):
        return None
    energies, _, lacking = energies_of(stated)
    if lacking:
        return None
    lengths = []
    for region, stack in zip(stated.regions, energies, strict=True):
        for ply, energy in zip(reversed(region.plies), stack, strict=True):
            lamina = ply.lamina
            if lamina.strengths is not None:
                lengths += [2.0 * energy.fibre_tension * lamina.E1 / lamina.strengths.F1t**2,
                            2.0 * energy.fibre_compression * lamina.E1 / lamina.strengths.F1c**2]
    if not lengths:
        return None
    snaps = min(lengths) / MM
    size = min(PULL_BAND * snaps, min(float(wall["size_mm"][1]) for wall in part_map["walls"]) / ACROSS_NARROWEST)
    exponent = math.floor(math.log10(size)) - 1
    size = float(f"{math.floor(size / 10**exponent)}e{exponent}")
    return size, (f"a pull to failure: {PULL_BAND:g} of the {snaps:.3g} mm at which a fibre crack of the plies' fracture energy would snap "
                  "back, so a break gathers into one row of elements, to two figures")


def pull_rows(part_map: dict, size_mm: float, most: int) -> int:
    """The rows a pull's narrow walls are laid in: elements about as long as they are wide, a grid the break can run straight across."""
    narrowest = min(float(wall["size_mm"][1]) for wall in part_map["walls"])
    return min(most, math.floor(narrowest / size_mm) + 1)


def build_model(step_path: Path, part_map: dict, setup: Setup, element_size_mm: float | None, size_rule: str | None = None,
                round_a_hole: int = ROUND_A_HOLE, across: int | None = None, site: Site | None = None, along: bool = True,
                in_rings: str | None = None) -> PartModel:
    """Read the file again, check it against the map, cut the surfaces where they meet, mesh them and orient every element. Without a
    size, the rule's (`default_element_size`); `size_rule` says where a size given here came from, None for the request. Every hole
    gets `round_a_hole` elements round it, or as long as a round hole of its narrowest span gets (`ring_edge`). Each four-sided piece
    of a wall narrower than `across` elements of the size is laid in `across` rows across its narrowest span (`_lay_across`); by
    default `ACROSS_OURS` where our shell answers the part (`answering_shell`, ADR-0182 amendment 9), and 0, none, where CalculiX's
    eight-node shell does, for walls solved as solid layers (ADR-0201) and for a part with walls bonded face to face (ADR-0204), whose
    overlaps are meshed node over node by constraints the rows' grid is not put together with yet. `site`, a round place on a flat wall,
    is left out of the mesh, its circle's nodes kept (`PartModel.site_nodes`), for `site_mesh` to lay a mesh of its own in (ADR-0237).
    A wall with a hole or a notch whose plies are softened by their fracture energies has its elements laid along their fibres where they
    can be (`part_along`), unless `along` is False; where they cannot, or `in_rings` says why they are not to be, they are laid in rings
    round its holes and the model says why (`PartModel.not_along`)."""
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
    if across is None:
        across = ACROSS_OURS if answering_shell(part_map) == "ours" else 0
    if setup.elements == "solid" or setup.connections or site is not None:
        across = 0  # solid layers are CalculiX's bricks (ADR-0201); bonded walls' overlaps are meshed node over node (ADR-0204)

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
            return _mesh_part(gmsh, part_map, setup, element_size_mm, size_rule, round_a_hole, across, site, along, in_rings)
        except part_along.NotLaid as exc:  # meshed again below, in rings round its holes, and said
            not_along = str(exc)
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
    model = build_model(step_path, part_map, setup, element_size_mm, size_rule, round_a_hole, across=across, site=site, along=False)
    model.not_along = not_along
    return model


def _check_against_map(gmsh, part_map: dict) -> None:
    """Every wall's face has the map's area and every edge's curves its length, in the file as the kernel reads it now."""
    model = gmsh.model
    if model.getEntities(3):
        raise PartSolveRefused("This file holds solids: this solve takes walls drawn as surfaces at their mid-thickness, and solids are "
                               "not solved yet")
    faces = {tag for _, tag in model.getEntities(2)}
    curves = {tag for _, tag in model.getEntities(1)}
    mapped = set()
    for wall in part_map["walls"]:
        if len(wall["side_a"]["faces"]) != 1:  # a surface wall is one face (part_map._write_sheets)
            raise PartSolveRefused(f"The part map's wall {wall['id']} is not one surface. Map the file again")
        (face,) = wall["side_a"]["faces"]
        mapped.add(face)
        # the face's area as the map reads it: the kernel's own is off for a face bounded by a long free curve (ADR-0167 am. 7)
        if face not in faces or not _agrees(_area_and_centre(gmsh, face)[0], float(wall["area_mm2"])):
            raise PartSolveRefused(f"The file does not match its part map: wall {wall['id']} is not where the map put it. Map the file again")
        for edge in wall["edges"]:
            if not set(edge["curves"]) <= curves or not _agrees(sum(float(model.occ.getMass(1, c)) for c in edge["curves"]), float(edge["length_mm"])):
                raise PartSolveRefused(f"The file does not match its part map: edge {edge['id']} of wall {wall['id']} is not where the map "
                                       "put it. Map the file again")
    if mapped != faces:
        raise PartSolveRefused("The file does not match its part map: it holds surfaces the map does not. Map the file again")


def _agrees(measured: float, mapped: float) -> bool:
    return abs(measured - mapped) <= AREA_SHARE * abs(mapped) + MAP_ROUNDING


def _mesh_part(gmsh, part_map: dict, setup: Setup, element_size_mm: float, size_rule: str | None, round_a_hole: int = ROUND_A_HOLE,
               across: int = 0, site: Site | None = None, along: bool = True, in_rings: str | None = None) -> PartModel:
    model, occ = gmsh.model, gmsh.model.occ
    walls = {wall["id"]: wall for wall in part_map["walls"]}
    face_of = {wall["side_a"]["faces"][0]: wall["id"] for wall in walls.values()}
    low, high = np.split(np.asarray(model.getBoundingBox(-1, -1), dtype=float), 2)
    near = max(TOUCH_MM, 1e-6 * float(np.linalg.norm(high - low)))  # a point this close to a face or a curve lies on it

    # The pieces a support or a load names: where each box's faces cross its edge or hole, on the drawn model's curves (ADR-0187).
    wanted = {pair for support in setup.supports for pair in support.on}
    wanted |= {pair for load in setup.loads if load.kind in ("edge force", "edge moment") for pair in load.on}
    wanted |= pressed_pieces(setup)
    refined_pieces = {item.piece for item in setup.refine if item.piece is not None}
    used_pieces = tuple(piece for piece in setup.pieces if (piece.wall, piece.id) in wanted or piece.id in refined_pieces)
    piece_length, cuts = {}, []
    boxed = [piece for piece in used_pieces if piece.area and piece.low_mm is not None]
    model.setCurrent("part-as-drawn")
    for piece in used_pieces:
        if piece.area:
            continue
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

    # Cut every surface where another meets it, so that the mesh shares nodes along each seam, and at each piece's ends; and each pair
    # of walls bonded face to face where the other's outline falls on it, a copy of each laid on the other (ADR-0204), so that where they
    # overlap they are meshed alike.
    model.setCurrent("part-solved")
    area_mm2 = {}
    fibre_rows = _fibre_rows(walls, setup, element_size_mm, round_a_hole, site) if along else {}
    if fibre_rows and in_rings is not None:
        raise part_along.NotLaid(in_rings)
    if len(face_of) > 1 or cuts or setup.connections or boxed or site is not None or fibre_rows:
        area_mm2 = _fragment(model, occ, walls, face_of, cuts, setup.connections, boxed, near, site, fibre_rows)
    pieces = [tag for _, tag in model.getEntities(2)]
    curve_points, curve_length = {}, {}
    for _, curve in model.getEntities(1):
        curve_length[curve] = float(occ.getMass(1, curve))
        lo, hi = model.getParametrizationBounds(1, curve)
        curve_points[curve] = np.asarray(model.getValue(1, curve, [lo[0], (lo[0] + hi[0]) / 2, hi[0]]), dtype=float).reshape(3, 3)
    finer = hole_refined(setup)
    model.setCurrent("part-as-drawn")
    rings = {}
    for wall_id, wall in walls.items():
        for hole in wall.get("holes") or []:
            edge = min(ring_edge(hole, round_a_hole), finer.get((wall_id, hole["id"]), math.inf))
            if edge < element_size_mm and wall_id not in fibre_rows:
                rings.update(dict.fromkeys(_hole_curves(model, hole, curve_points, near), edge))
    places = _refined_curves(model, walls, setup, tuple(p for p in used_pieces if not p.area), piece_length, near, curve_points)
    model.setCurrent("part-solved")
    sited, ringed = [], part_map
    if site is not None:  # the site's circle, meshed as a hole's edge is, with exactly the elements asked round it
        middle_mm = np.asarray(site.centre_mm, dtype=float)
        sited = [curve for curve, points in curve_points.items()
                 if (np.abs(np.linalg.norm(points - middle_mm, axis=1) - site.radius_mm) <= near).all()
                 and abs(curve_length[curve] - 2 * math.pi * site.radius_mm) <= 1e-6 * curve_length[curve]]
        if len(sited) != 1:
            raise PartSolveRefused("The place asked for on the wall could not be cut out of it: it crosses an edge, a hole or another wall")
        model.mesh.setTransfiniteCurve(sited[0], site.around + 1)
        circle = {"id": "site", "is": "round", "diameter_mm": 2 * site.radius_mm * round_a_hole / site.around}  # `ring_edge`: its own count
        if 2 * math.pi * site.radius_mm / site.around < element_size_mm:
            rings[sited[0]] = 2 * math.pi * site.radius_mm / site.around
        ringed = {**part_map, "walls": [{**w, "holes": [*(w.get("holes") or []), circle]} if w["id"] == site.wall else w
                                        for w in part_map["walls"]]}
    pieces_of = _pieces_of(model, pieces, face_of, near, by_corners=bool(fibre_rows)) if across or fibre_rows else {}
    # a wall that meets one laid along its fibres is meshed freely to the counts of the seam between them, not in rows of its own
    laid, laid_extra = _lay_across(gmsh, pieces_of, part_map, element_size_mm, across) if across and not fibre_rows else ({}, 0.0)
    # Gmsh drops nodes nearer to each other than the least size it is given, and the rows' elements beside a hole are shorter than their length
    size_mm = element_size_mm
    least_mm = min((min(rows.length, rows.high) / 2 for rows in fibre_rows.values()), default=math.inf)
    for wall_id, rows in fibre_rows.items():
        laid_extra += part_along.lay(gmsh, pieces_of[wall_id], rows, near) - float(walls[wall_id]["area_mm2"]) / size_mm**2
        ringed = {**ringed, "walls": [{**w, "holes": []} if w["id"] == wall_id else w for w in ringed["walls"]]}
    # rows are a grid's, the same at every run by themselves; a wall beside them that is not laid in rows is not
    steady = setup.analysis == "progressive" and any(wall_id not in fibre_rows for wall_id in walls)
    grids = [piece for wall_id in fibre_rows for piece in pieces_of[wall_id]] if steady else []
    try:
        layered = _generate(gmsh, size_mm, rings, ring_elements(ringed, size_mm, round_a_hole, finer) + laid_extra, places, least_mm, steady, grids)
    except SurfacesNotMeshed as exc:  # whose walls, in words (ADR-0169 amendment 16)
        owners = sorted(_pieces_of(model, exc.surfaces, face_of, near))
        said = ", ".join(owners[:-1]) + f" and {owners[-1]}" if len(owners) > 1 else (owners[0] if owners else "some of its pieces")
        raise PartSolveRefused(f"The part's surfaces could not be meshed at {exc.size_mm:g} mm: the mesher could not keep to the edges "
                               f"of {said}, at any way it meshes. Redraw "
                               f"{'the surface of that wall' if len(owners) == 1 else 'the surfaces of those walls'}, or try another element "
                               "size") from exc
    except PartSolveRefused as exc:
        if fibre_rows:
            raise part_along.NotLaid("its elements would be too misshapen") from exc
        if not laid:
            raise
        model.mesh.removeConstraints([])  # the rows' counts, the only constraints set: the walls are meshed at the size alone
        laid = {}
        layered = _generate(gmsh, element_size_mm, rings, ring_elements(ringed, element_size_mm, round_a_hole, finer), places, steady=steady)

    node_tags, coords, _ = model.mesh.getNodes()
    nodes_mm = np.asarray(coords, dtype=float).reshape(-1, 3)
    if steady:  # numbered by where they lie, and the elements by their nodes, so that ties and sums are taken in one order as well
        order = _in_order(nodes_mm)
        node_tags, nodes_mm = np.asarray(node_tags)[order], np.round(nodes_mm[order], 6)  # to a nanometre: no last digit is left to the order the kernel summed in
    index = {int(tag): k for k, tag in enumerate(node_tags)}
    quads, piece_of = [], []
    for piece in pieces:
        types, _, connectivity = model.mesh.getElements(2, piece)
        if [int(t) for t in types] != [3]:
            raise PartSolveRefused("The part's surfaces could not be meshed with quadrilaterals only")
        quads.append(np.vectorize(index.__getitem__)(np.asarray(connectivity[0], dtype=np.int64).reshape(-1, 4)))
        piece_of += [piece] * len(quads[-1])
        if steady:
            first = quads[-1].argmin(axis=1)[:, None]
            turned = np.take_along_axis(quads[-1], (first + np.arange(4)) % 4, axis=1)
            quads[-1] = turned[np.lexsort(turned.T[::-1])]
    quads = np.vstack(quads)
    piece_of = np.asarray(piece_of)
    # Each piece's wall: the face it lies on, measured at a point of the piece near one of its elements' middle.
    probe = {}
    for piece in pieces:
        first = int(np.nonzero(piece_of == piece)[0][0])
        on, _ = model.getClosestPoint(2, piece, list(nodes_mm[quads[first]].mean(axis=0)))
        probe[piece] = np.asarray(on, dtype=float)
    lines = {}
    for curve in curve_points:
        types, _, connectivity = model.mesh.getElements(1, curve)
        if [int(t) for t in types] != [1]:
            raise PartSolveRefused("The part's edges could not be meshed")
        lines[curve] = np.vectorize(index.__getitem__)(np.asarray(connectivity[0], dtype=np.int64).reshape(-1, 2))
        if steady:
            lines[curve] = lines[curve][np.lexsort(lines[curve].T[::-1])]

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
        if piece is not None and piece.area:
            continue
        edge = _piece_base(walls, piece) if piece is not None else next(e for e in walls[wall]["edges"] if e["id"] == ident)
        found = _along(model, curve_points, edge["curves"], piece, near)
        total = sum(curve_length[c] for c in found)  # the curves' own lengths: the straight elements along a curved edge fall short of it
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
    for hole in holes:  # the hole's corner nodes, in the mesh's numbering (`hole_edge_faces`)
        hole["nodes"] = np.unique(renumber[hole.pop("segments")])
    site_nodes = None if site is None else np.unique(renumber[lines[sited[0]]])
    areas = _area_elements(mesh, wall_of, [piece for piece in used_pieces if piece.area], area_mm2, near)
    for ident, elements in areas.items():  # a piece of a wall's area: every side of its elements, end, middle, end (ADR-0187 am. 2)
        own = mesh.elements[elements]
        sides = {}
        for k in range(4):
            for a, b, m in zip(own[:, k].tolist(), own[:, (k + 1) % 4].tolist(), own[:, 4 + k].tolist(), strict=True):
                sides[(min(a, b), max(a, b))] = (a, m, b)
        edge_lines[(by_id[ident].wall, ident)] = np.asarray(list(sides.values()), dtype=np.int64)

    region_index = {wall: k for k, region in enumerate(setup.regions) for wall in region.walls}
    region_of = np.array([region_index[w] for w in wall_of], dtype=np.int64)
    corner = mesh.nodes[mesh.elements[:, :4]]
    normals = np.cross(corner[:, 2] - corner[:, 0], corner[:, 3] - corner[:, 1])
    normals /= np.linalg.norm(normals, axis=1)[:, None]
    groups, group_of = orientation_groups(normals, region_of, wall_of, setup.regions)
    ties, bonds = bonded_ties(mesh.nodes, mesh.elements[:, :4], wall_of, walls, setup.connections)
    thickness_of = {wall: region.thickness_m for region in setup.regions for wall in region.walls}
    ties, glued = adhesive_layers(mesh.nodes, mesh.elements[:, :4], wall_of, ties, bonds, setup.connections, thickness_of)
    return PartModel(mesh=mesh, wall_of=wall_of, region_of=region_of, group_of=group_of, groups=groups, normals=normals,
                     edge_lines=edge_lines, element_size_mm=float(element_size_mm), size_rule=size_rule,
                     centre=mesh.nodes.mean(axis=0), holes=holes, round_a_hole=int(round_a_hole), layered=bool(layered), along=fibre_rows,
                     pieces=used_pieces, areas=areas, refine=setup.refine, laid_across=laid, across=int(across or 0),
                     connections=setup.connections, ties=ties, bonds=bonds, glued=glued, site_nodes=site_nodes)


def _fibre_rows(walls: dict[str, dict], setup: Setup, size_mm: float, round_a_hole: int, site: Site | None) -> dict:
    """The walls whose elements are laid along their plies' fibres, each with its rows (`part_along`): those with a hole in a run that
    softens the plies by their fracture energies."""
    from .part_damage import energies_of

    if setup.analysis != "progressive" or setup.law != "crack band":
        return {}
    pulls = [load.force_N for load in setup.loads if load.force_N is not None]
    pulls += [support.moves_m for support in setup.supports if support.moves_m is not None]
    pull = max((np.nan_to_num(np.asarray(p, dtype=float)) for p in pulls), key=lambda p: float(np.linalg.norm(p)), default=np.zeros(3))
    region_of = {wall: region for region in setup.regions for wall in region.walls}
    energies_in = dict(zip((region.id for region in setup.regions), energies_of(setup)[0], strict=True))
    out = {}
    for wall_id, wall in walls.items():
        if not wall.get("holes") and not notched(wall):
            continue
        region = region_of[wall_id]
        softens = part_along.split_length(tuple(reversed(region.plies)), energies_in[region.id]) / MM
        if not math.isfinite(softens):
            continue  # its fibres break before it splits: the break runs across them, and rings round its holes serve
        if setup.connections or site is not None or setup.refine:
            raise part_along.NotLaid("the wall is bonded to another, or a place on it is meshed finer")
        rows = part_along.rows_of(wall, region.plies, region.zero, pull, size_mm, softens,
                                  round_a_hole / ROUND_A_HOLE, _met(wall, walls))
        if rows is not None:
            alone = len(walls) == 1 and _pushed_along(setup, rows.along) and not region.offset_m
            out[wall_id] = replace(rows, checked=alone and part_along.of_a_checked_kind(rows, wall, region.plies))
    return out


def _pushed_along(setup: Setup, along: np.ndarray) -> bool:
    """Whether the part has one load, an even force on one edge along this direction, and one support, which does not move."""
    if len(setup.loads) != 1 or len(setup.supports) != 1 or setup.loads[0].kind != "edge force" or len(setup.loads[0].on) != 1:
        return False
    if setup.loads[0].moment_Nm is not None or setup.supports[0].moves_m is not None:
        return False
    force = np.asarray(setup.loads[0].force_N, dtype=float)
    return abs(float(force @ along)) > (1 - 1e-9) * float(np.linalg.norm(force)) > 0


def notched(wall: dict) -> bool:
    """Whether a flat wall's outline turns inward anywhere, as at a slot cut in from its edge: it bounds less than the least shape round
    it that turns only outward."""
    if (wall.get("shape") or {}).get("is") != "flat":
        return False
    pieces = [piece for loop in wall["loops"] if loop["is"] == "outline" for piece in loop["pieces"]]
    normal, turns = np.asarray(wall["normal"], dtype=float), []
    points = [np.asarray(p, dtype=float) for piece in pieces for p in (piece["points_mm"][:-1] if "points_mm" in piece else [piece["from_mm"]])]
    if any(piece["is"] == "arc" and float(piece["turn_degrees"]) < 0 for piece in pieces):
        return True
    for before, at, after in zip(points[-1:] + points[:-1], points, points[1:] + points[:1], strict=True):
        turns.append(float(normal @ np.cross(at - before, after - at)) / max(float(np.linalg.norm(at - before) * np.linalg.norm(after - at)), 1e-300))
    return min(turns, default=0.0) < -1e-3


def _met(wall: dict, walls: dict[str, dict]) -> np.ndarray | None:
    """The corners of the other walls that lie on a flat wall's plane, mm: where a seam on it begins, ends or turns."""
    normal, centre = np.asarray(wall["normal"], dtype=float), np.asarray(wall["centre_mm"], dtype=float)
    points = [point for other in walls.values() if other is not wall for loop in other.get("loops") or [] for piece in loop["pieces"]
              for point in (piece.get("from_mm"), piece.get("to_mm")) if point is not None]
    on = [point for point in points if abs(float((np.asarray(point, dtype=float) - centre) @ normal)) <= 1e-3]
    return np.array(on, dtype=float) if on else None


def bonds_answer(model: PartModel) -> dict:
    """The answer's `connections` (ADR-0204), none without bonds: each bond's `id`, `name`, `walls` (bonded to, then bonded on),
    `bonded_mm2`, the area bonded, `tied_nodes`, `free_nodes` (over a hole of the wall under it or past its edge), `meshed_alike` (node
    over node) and `says`, a sentence that also says where its stress is not known."""
    if not model.connections:
        return {}
    out = []
    for connection in model.connections:
        bond = model.bonds[connection.id]
        laid = "node over node" if bond["alike"] else "on its elements, the two meshed apart"
        free = (f" Its {bond['free_nodes']} nodes past {connection.base}'s edges or over its holes are not bonded."
                if bond.get("free_nodes") else "")
        glue = connection.adhesive
        if glue is None:
            says = (f"{connection.on} is bonded on {connection.base} over {bond['overlap_mm2']:,.0f} mm2, rigidly: its {bond['tied_nodes']} "
                    f"nodes over it move with {connection.base}'s under them, {laid}, as a tie of two shells does.{free} Where the bond "
                    "ends the stress is not known from one mesh: a rigid bond passes the load across there in a peak an adhesive's give "
                    "would spread")
        else:
            says = (f"{connection.on} is bonded on {connection.base} over {bond['overlap_mm2']:,.0f} mm2 through {glue.name or 'its adhesive'}, "
                    f"{glue.thickness_mm:g} mm thick: its {bond['tied_nodes']} nodes over it are held to {connection.base}'s under them, "
                    f"{laid}, by the layer's stiffness in shear and in peel, as a cohesive layer of two shells does.{free}")
        out.append({"id": connection.id, "name": connection.name, "is": "bonded", "walls": [connection.base, connection.on],
                    "bonded_mm2": _round(bond["overlap_mm2"]), "tied_nodes": bond["tied_nodes"], "free_nodes": bond["free_nodes"],
                    "meshed_alike": bond["alike"], **({"through": "adhesive"} if glue is not None else {"through": "rigid tie"}),
                    "says": says})
    return {"connections": out}


TIE_REACH = 1e-6  # a node bonded on lies over an element when its place there is within this of the element's (-1, 1) square


def _fragment(model, occ, walls: dict[str, dict], face_of: dict[int, str], cuts: list, connections: tuple[Connection, ...],
              boxed: list[Piece] = (), near: float = 0.0, site: Site | None = None, fibre_rows: dict | None = None) -> dict[str, float]:
    """The cut model's surfaces (`_mesh_part`): every face of the map cut where another meets it and at the points `cuts`; and for each
    bonded pair, a copy of the wall bonded on laid on the wall under it and a copy of that wall laid on the wall bonded on, cut with
    them, so each holds the other's outline. A copy's piece that lies on no wall (the doubler over a hole of the skin, or past its
    edge) is taken away; each piece of the wall bonded on that lies over the wall under it is then meshed as that wall's piece under
    it is, node over node (Gmsh's periodic surfaces), where the two pieces are one shape. Each piece of a wall's area in a box (ADR-0187
    amendment 1): the part of the wall's face inside the box, thickened by `near` across a side it has none along (a box drawn in the
    wall's plane), cut with them, so the wall is cut along the box's outline. A `site`'s disc is cut out of its wall and taken away
    (ADR-0237). Answers each such piece's area (mm2)."""
    faces = {wall_id: wall["side_a"]["faces"][0] for wall_id, wall in walls.items()}
    objects = [(2, tag) for tag in sorted(face_of)]
    tools = [(0, occ.addPoint(*p)) for p in cuts]
    for wall_id, rows in (fibre_rows or {}).items():  # the lines a wall's elements are laid between, along its fibres (`part_along`)
        tools += part_along.add_lines(occ, walls[wall_id], rows, faces[wall_id])
    area_mm2 = {}
    for piece in boxed:
        low, high = np.asarray(piece.low_mm, dtype=float), np.asarray(piece.high_mm, dtype=float)
        flat = high - low <= 2 * near  # a box drawn in a wall's plane: thickened across it, its outline kept
        low, high = np.where(flat, low - 2 * near, low), np.where(flat, high + 2 * near, high)
        size = high - low
        box = occ.addBox(*low, *size)
        inside, _ = occ.intersect(occ.copy([(2, faces[piece.wall])]), [(3, box)])
        occ.synchronize()
        area_mm2[piece.id] = sum(float(occ.getMass(2, tag)) for dim, tag in inside if dim == 2)
        if area_mm2[piece.id] <= near**2:
            raise PartSolveRefused(f"Piece {piece.id}'s box holds none of wall {piece.wall}'s area: state a box round the part of it the "
                                   "piece is")
        tools += [(dim, tag) for dim, tag in inside if dim == 2]
    laid = []
    for connection in connections:
        shift = bonded_shift(walls[connection.base], walls[connection.on])
        down = occ.copy([(2, faces[connection.on])])
        occ.translate(down, *shift)
        up = occ.copy([(2, faces[connection.base])])
        occ.translate(up, *(-shift))
        laid.append((connection, shift, len(tools), len(down), len(down) + len(up)))
        tools += down + up
    if site is not None:
        disc = occ.addDisk(*site.centre_mm, site.radius_mm, site.radius_mm, zAxis=list(walls[site.wall]["normal"]))
        tools.append((2, disc))
    _, out = occ.fragment(objects, tools)
    occ.synchronize()
    if site is not None:  # last of the tools: its pieces lie on the wall, and are taken out of every list below
        gone = {t for dim, t in out[-1] if dim == 2}
        out = [[(dim, t) for dim, t in kept_of if not (dim == 2 and t in gone)] for kept_of in out]
        occ.remove([(2, t) for t in sorted(gone)], recursive=True)
        occ.synchronize()
    after = {tag: {t for _, t in out[k]} for k, (_, tag) in enumerate(objects)}
    kept = set().union(*after.values())
    copies = {t for k in range(len(objects), len(out)) for _, t in out[k]}
    occ.remove([(2, t) for t in sorted(copies - kept)], recursive=True)
    occ.synchronize()
    for connection, shift, _, _, _ in laid:
        under = after[faces[connection.base]]
        for piece in sorted(after[faces[connection.on]]):
            mass, centre = float(occ.getMass(2, piece)), np.asarray(occ.getCenterOfMass(2, piece), dtype=float) + shift
            match = [t for t in under if abs(float(occ.getMass(2, t)) - mass) <= 1e-9 * mass
                     and float(np.linalg.norm(np.asarray(occ.getCenterOfMass(2, t), dtype=float) - centre)) <= 1e-6 * math.sqrt(mass)]
            if len(match) == 1:
                model.mesh.setPeriodic(2, [piece], match, [1, 0, 0, -shift[0], 0, 1, 0, -shift[1], 0, 0, 1, -shift[2], 0, 0, 0, 1])
    return area_mm2


def _area_elements(mesh, wall_of: np.ndarray, areas: list[Piece], area_mm2: dict[str, float], near: float) -> dict[str, np.ndarray]:
    """Each piece of a wall's area (ADR-0187 amendment 2) as its elements: its wall's elements whose middle lies in its box, all of them
    without one. The wall was cut along the box's outline, so their area must be the box's part of the wall to a percent (the facets of
    a curved wall fall a little short of it), or the piece could not be followed through the mesh."""
    out = {}
    corners = mesh.nodes[mesh.elements[:, :4]]
    middles = corners.mean(axis=1) / MM
    for piece in areas:
        mine = wall_of == piece.wall
        if piece.low_mm is not None:
            low, high = np.asarray(piece.low_mm) - 2 * near, np.asarray(piece.high_mm) + 2 * near
            mine &= ((middles >= low) & (middles <= high)).all(axis=1)
        elements = np.flatnonzero(mine)
        if piece.low_mm is not None:
            own = corners[elements] / MM
            area = float(np.linalg.norm(np.cross(own[:, 2] - own[:, 0], own[:, 3] - own[:, 1]), axis=1).sum()) / 2
            if not elements.size or abs(area - area_mm2[piece.id]) > 0.01 * area_mm2[piece.id]:
                raise PartSolveRefused(f"Piece {piece.id} could not be followed through the mesh")
        out[piece.id] = elements
    return out


def bonded_shift(base: dict, on: dict) -> np.ndarray:
    """The move, in mm, that lays a wall bonded on onto the plane of the wall under it, along that wall's normal (ADR-0204)."""
    normal = np.asarray(base["normal"], dtype=float)
    return -float(np.dot(np.subtract(on["centre_mm"], base["centre_mm"]), normal)) * normal


def bonded_ties(nodes_m: np.ndarray, corners: np.ndarray, wall_of: np.ndarray, walls: dict[str, dict],
                connections: tuple[Connection, ...]) -> tuple[tuple, dict]:
    """Each corner node of a wall bonded on, tied to the element of the wall under it that holds the node's foot on that wall's plane
    (ADR-0204): its bilinear weights there and the offset from the foot to the node (`facet_shell.Tie`). Meshed alike, a node's foot is
    a node of the wall under it, its weight 1. A node with no element under it (over a hole of that wall, or past its edge) is not
    tied, and moves as its own wall moves it. Answers the ties and, by connection, the area bonded in mm2 (of the elements tied at every
    corner), the nodes tied, those left free, and whether the tied ones were meshed alike. A wall bonded on with no node over the other
    is refused."""
    from .facet_shell import Tie

    ties, bonds = [], {}
    for connection in connections:
        normal = np.asarray(walls[connection.base]["normal"], dtype=float)
        under = np.flatnonzero(wall_of == connection.base)
        bonded_on = np.flatnonzero(wall_of == connection.on)
        X = nodes_m[corners[under]]
        origin = X[0, 0]
        e1 = X[0, 1] - X[0, 0]
        e1 = e1 - (e1 @ normal) * normal
        e1 /= np.linalg.norm(e1)
        e2 = np.cross(normal, e1)
        plane = np.stack([(X - origin) @ e1, (X - origin) @ e2], axis=2)  # (k, 4, 2): the elements under, in the plane
        centres = plane.mean(axis=1)
        reach = np.linalg.norm(plane - centres[:, None, :], axis=2).max(axis=1)
        alike, first = 0, len(ties)
        nodes = np.unique(corners[bonded_on])
        for node in nodes:
            foot = np.array([(nodes_m[node] - origin) @ e1, (nodes_m[node] - origin) @ e2])
            candidates = np.flatnonzero(np.linalg.norm(centres - foot, axis=1) <= reach * (1 + 1e-9))
            found = None
            for k in candidates[np.argsort(np.linalg.norm(centres[candidates] - foot, axis=1))]:
                xi, eta = _inverse_bilinear(plane[k], foot)
                if max(abs(xi), abs(eta)) <= 1 + TIE_REACH:
                    found = k, xi, eta
                    break
            if found is None:  # over a hole of the wall under it, or past its edge: not bonded there
                continue
            k, xi, eta = found
            weights = np.array([(1 - xi) * (1 - eta), (1 + xi) * (1 - eta), (1 + xi) * (1 + eta), (1 - xi) * (1 + eta)]) / 4
            weights[np.abs(weights) < 1e-12] = 0.0
            alike += int(np.isclose(weights.max(), 1.0, atol=1e-9))
            point = weights @ nodes_m[corners[under[k]]]
            ties.append(Tie(int(node), tuple(int(v) for v in corners[under[k]]), tuple(float(w) for w in weights),
                            tuple(float(v) for v in nodes_m[node] - point)))
        tied = {tie.node for tie in ties[first:]}
        if not tied:
            raise PartSolveRefused(f"No part of {connection.on} lies over {connection.base}, so {connection.id} bonds nothing: draw "
                                   f"{connection.on} over {connection.base}")
        over = [e for e in bonded_on if tied.issuperset(corners[e].tolist())]  # the elements bonded all round
        X_on = nodes_m[corners[over]]
        area = float(np.linalg.norm(np.cross(X_on[:, 2] - X_on[:, 0], X_on[:, 3] - X_on[:, 1]), axis=1).sum() / 2) if over else 0.0
        bonds[connection.id] = {"overlap_mm2": area / MM**2, "tied_nodes": len(tied), "alike": alike == len(tied),
                                "free_nodes": int(len(nodes) - len(tied)), "ties": (first, len(ties))}
    return tuple(ties), bonds


def adhesive_layers(nodes_m: np.ndarray, corners: np.ndarray, wall_of: np.ndarray, ties: tuple, bonds: dict,
                    connections: tuple[Connection, ...], thickness_of: dict[str, float]) -> tuple[tuple, tuple]:
    """The ties of each pair bonded through an adhesive (ADR-0204 amendment 1) as `facet_shell.Glued`: the same node over the same
    element, its normal from the wall under it toward the node, the levers from each mid-surface to the layer's middle (half the
    wall's thickness and half the layer's), the node's share of the area bonded (a fourth of each of its wall's elements bonded all
    round) and the layer's stiffness per area. Answers the rigid ties left and the glued nodes, and puts each connection's slice of
    them in its bonds entry as "layer"."""
    from .facet_shell import Glued

    layered = [c for c in connections if c.adhesive is not None]
    if not layered:
        return ties, ()
    glue_slices = {c.id: bonds[c.id]["ties"] for c in layered}
    rigid = tuple(tie for k, tie in enumerate(ties) if not any(a <= k < b for a, b in glue_slices.values()))
    glued = []
    for connection in layered:
        wall = connection.on
        mine = ties[slice(*glue_slices[connection.id])]
        tied = {tie.node for tie in mine}
        share = np.zeros(nodes_m.shape[0])
        for e in np.flatnonzero(wall_of == wall):
            if tied.issuperset(corners[e].tolist()):
                X = nodes_m[corners[e]]
                share[corners[e]] += np.linalg.norm(np.cross(X[2] - X[0], X[3] - X[1])) / 8
        shear, peel = connection.adhesive.stiffness_pa_m()
        layer = connection.adhesive.thickness_mm * MM
        first = len(glued)
        for tie in mine:
            if share[tie.node] <= 0.0:  # a node bonded by no element of its own, at a corner of a hole's outline: nothing to hold
                continue
            offset = np.asarray(tie.offset, dtype=float)
            glued.append(Glued(tie.node, tie.masters, tie.weights, tuple(offset / np.linalg.norm(offset)),
                               (thickness_of[connection.base] + layer) / 2, (thickness_of[wall] + layer) / 2, float(share[tie.node]),
                               shear, peel))
        bonds[connection.id]["layer"] = (first, len(glued))
    return rigid, tuple(glued)


def _inverse_bilinear(corners: np.ndarray, point: np.ndarray) -> tuple[float, float]:
    """The place (xi, eta) of a point in a four-node element in its plane, corners (4, 2) counterclockwise from (-1, -1), by Newton's
    steps from the middle; a point outside the element comes out past the (-1, 1) square."""
    xi = eta = 0.0
    for _ in range(25):
        n = np.array([(1 - xi) * (1 - eta), (1 + xi) * (1 - eta), (1 + xi) * (1 + eta), (1 - xi) * (1 + eta)]) / 4
        dn = np.array([[-(1 - eta), (1 - eta), (1 + eta), -(1 + eta)], [-(1 - xi), -(1 + xi), (1 + xi), (1 - xi)]]) / 4
        miss = n @ corners - point
        J = dn @ corners  # rows d/dxi, d/deta of (x, y)
        step = np.linalg.solve(J.T, miss)
        xi, eta = xi - step[0], eta - step[1]
        if abs(step).max() < 1e-13:
            break
    return float(xi), float(eta)


REFINE_BAND = 2.0  # a refined curve's elements keep their size this many of them away from it
REFINE_GROWTH = 3.0  # and grow back to the solve's size over this many of the solve's elements


def _along(model, curve_points: dict, originals, piece: Piece | None, near: float) -> list[int]:
    """The cut model's curves, each by its ends and middle (`curve_points`), that lie along the drawn curves `originals`, and in the
    piece's box when there is one. The drawn model is current."""
    return [curve for curve, points in curve_points.items()
            if any(all(_distance(model, 1, original, p) <= near for p in points) for original in originals)
            and (piece is None or piece.low_mm is None or _in_box(points, piece, 2 * near).all())]


def _refined_curves(model, walls: dict, setup: Setup, pieces: tuple[Piece, ...], piece_length: dict, near: float,
                    curve_points: dict) -> list[tuple[list[int], float, float]]:
    """Each place the setup makes the mesh finer along an edge or a piece (ADR-0188) as the cut model's curves along it (`curve_points`,
    each curve's ends and middle), its size and its length (mm); a whole hole made finer is a ring of that size instead
    (`hole_refined`). The drawn model is current, and stays so."""
    by_id = {piece.id: piece for piece in pieces}
    places = []
    for item in setup.refine:
        piece = by_id.get(item.piece) if item.piece is not None else None
        if piece is not None:
            base, length = _piece_base(walls, piece), piece_length[piece.id]
        elif item.edge is not None:
            base = next(e for e in walls[item.wall]["edges"] if e["id"] == item.edge)
            length = float(base["length_mm"])
        else:
            continue
        found = _along(model, curve_points, base["curves"], piece, near)
        if not found:
            raise PartSolveRefused(f"{item.id}'s place could not be followed through the cut surfaces")
        places.append((found, item.size_mm, length))
    return places


def hole_refined(setup: Setup) -> dict[tuple[str, str], float]:
    """The size each whole hole a setup makes finer is made (ADR-0188 amendment 1), by its wall and hole: the solve rings that hole with
    elements of that size where it is finer than the ring's own (`ring_edge`), so the hole is meshed as the rings mesh every hole, in
    layers and growing to the size elsewhere."""
    out: dict[tuple[str, str], float] = {}
    for item in setup.refine:
        if item.piece is None and item.hole is not None:
            out[(item.wall, item.hole)] = min(item.size_mm, out.get((item.wall, item.hole), math.inf))
    return out


def refined_mesh(model: PartModel) -> dict:
    """Where the mesh was made finer, for a result's `mesh` (ADR-0188): `refined`, each place's id, where and size; nothing for a mesh of
    one size everywhere, whose result is as it was."""
    if not model.refine:
        return {}
    return {"refined": [{"id": item.id, "on": f"piece {item.piece}" if item.piece is not None else
                         f"edge {item.edge} of {item.wall}" if item.edge is not None else f"hole {item.hole} of {item.wall}",
                         "size_mm": item.size_mm} for item in model.refine]}


def refined_count(area: float, size: float, places: list[tuple[list[int], float, float]]) -> float:
    """About how many elements of `size` the area holds with each place made finer (`_ring_fields`): within the band d of a curve
    of length L the elements are s across, then grow linearly to S over T, which holds L*T/(s*S) of them; the bands are taken on one
    side of each curve and apart from each other, as an estimate the count's check is loose enough to take."""
    count = area / size**2
    for _, s, length in places:
        if s >= size:
            continue
        band, growth = REFINE_BAND * s, REFINE_GROWTH * size
        count += length * (band / s**2 + growth / (s * size) - (band + growth) / size**2)
    return count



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
            found = _hole_curves(model, hole, curve_points, near)
            if not found:  # no curve of the cut model lies along it: it is not measured, rather than said to have no elements
                continue
            segments = np.vstack([lines[c] for c in found])
            found_holes.append({"wall": wall["id"], "hole": hole["id"], "is": hole.get("is"), "across_mm": across,
                                "half_mm": (reach - near) / 2, "centre_mm": centre, "elements": int(len(segments)),
                                "perimeter_mm": float(np.linalg.norm(nodes_mm[segments[:, 1]] - nodes_mm[segments[:, 0]], axis=1).sum()),
                                "segments": segments})
    return found_holes


def _hole_curves(model, hole: dict, curve_points: dict, near: float) -> list[int]:
    """The cut model's curves that lie along a hole's own curves, as a loaded edge's are found; the drawn model is current. A curve is
    tried only when it lies within the hole's reach of its centre, so a part with many curves is not measured curve by curve against
    every hole."""
    centre = np.asarray(hole["centre_mm"], dtype=float)
    reach = (float(hole["diameter_mm"]) if hole.get("is") == "round" else float(max(hole["size_mm"]))) + near
    return [curve for curve, points in curve_points.items()
            if (np.linalg.norm(points - centre, axis=1) <= reach).all()
            and any(all(_distance(model, 1, original, p) <= near for p in points) for original in hole["curves"])]


def _distance(model, dim: int, tag: int, point: np.ndarray) -> float:
    """How far `point` lies from the entity. The kernel projects a point onto a face's untrimmed surface, so a point of one flat wall
    is at no distance from every other wall in its plane (a wall cut into zones, a flange beside a box's cover): a point whose
    projection falls outside the face's trimmed outline is not on that face, as `part_map` judges a facing (`isInside` on the
    projection's parameters)."""
    reached, uv = model.getClosestPoint(dim, tag, list(point))
    if dim == 2 and not model.isInside(2, tag, list(uv), parametric=True):
        return math.inf
    return float(np.linalg.norm(np.asarray(reached, dtype=float) - point))


class SurfacesNotMeshed(PartSolveRefused):
    """Surfaces of the cut model the kernel left with no element (`_generate`): `_mesh_part` says whose walls they are."""

    def __init__(self, surfaces: list[int], size_mm: float):
        self.surfaces, self.size_mm = surfaces, size_mm
        super().__init__(f"The part's surfaces could not be meshed at {size_mm:g} mm: the mesher could not keep to the edges of some")


def _generate(gmsh, size_mm: float, rings: dict[int, float] | None = None, ring_extra: float = 0.0,
              places: list[tuple[list[int], float, float]] | None = None, least_mm: float = math.inf, steady: bool = False,
              grids: list[int] | None = None) -> bool:
    """Quadrilaterals of about `size_mm`, the first of `MESHINGS` that makes them well: frontal-Delaunay for quadrilaterals with
    full-quad Blossom recombination, then with plain Blossom; then frontal-Delaunay with Blossom, which meshes a closed surface such as
    a tube's that the first two cannot (the first refuses one, the second leaves a few elements wrapped round it); last, the wing's way
    (`wing_shape._mesh`), every element split into quadrilaterals from a mesh twice as coarse, which always gives quadrilaterals and
    shapes them less well. A mesh is taken when it holds only quadrilaterals, none turned inside out or nearly flat (Gmsh's minimum
    scaled Jacobian above `LEAST_QUALITY`), and about as many as the area holds at that size (`COUNT_WITHIN`) with the rings' (`ring_extra`).
    `rings`, the cut model's curves along a hole each with its hole's element size (`ring_edge`, smaller than `size_mm`), are meshed at
    that size, the elements beside them growing by `RING_GROWTH` of their distance to `size_mm` (ADR-0169 amendment 5), the first of them
    in layers along the hole (`RING_LAYERS`, amendment 6); where no way meshes the layers well, the rings are meshed freely. Answers
    whether the rings were laid in layers. `places` are the curves a setup makes finer, each with its size and length (ADR-0188), each
    held to its size by a field of its own (`_ring_fields`) and counted as `refined_count` counts it. `least_mm`, the shortest elements a
    surface laid as a grid takes on its own curves, where they are shorter than all of these. `steady`, the same mesh to the last bit at
    every run (`_smoothed_in_order`), the surfaces `grids` left as they are laid."""
    option, mesh = gmsh.option, gmsh.model.mesh
    option.setNumber("Mesh.MeshSizeFromPoints", 0)
    option.setNumber("Mesh.MeshSizeFromCurvature", 0)
    option.setNumber("Mesh.RecombineAll", 1)
    area = sum(float(gmsh.model.occ.getMass(2, tag)) for _, tag in gmsh.model.getEntities(2))
    rings, places = rings or {}, places or []
    expected = refined_count(area, size_mm, places) + ring_extra
    finest = min([size_mm, least_mm, *rings.values(), *(s for _, s, _ in places)])
    extend, smoothing = option.getNumber("Mesh.MeshSizeExtendFromBoundary"), option.getNumber("Mesh.Smoothing")
    try:
        if steady:
            option.setNumber("Mesh.Smoothing", 0)
        for layered, (algorithm, recombination, subdivision) in [(layered, way) for layered in ((True, False) if rings else (False,))
                                                                 for way in MESHINGS]:
            mesh.clear()
            coarse = 2.0 if subdivision else 1.0
            fields = _ring_fields(gmsh, coarse * size_mm, {curve: coarse * edge for curve, edge in rings.items()}, layered,
                                  [(curves, coarse * s, length) for curves, s, length in places])
            option.setNumber("Mesh.MeshSizeExtendFromBoundary", 0 if fields else extend)
            option.setNumber("Mesh.Algorithm", algorithm)
            option.setNumber("Mesh.MeshSizeMin", coarse * finest)
            option.setNumber("Mesh.MeshSizeMax", coarse * size_mm)
            option.setNumber("Mesh.RecombinationAlgorithm", recombination)
            option.setNumber("Mesh.SubdivisionAlgorithm", subdivision)
            try:
                with _quiet():
                    mesh.generate(2)
                    if steady:
                        _smoothed_in_order(mesh, grids or [])
            except Exception:  # noqa: S112  the kernel cannot mesh the surfaces this way: the next way is tried
                continue
            finally:
                for tag in fields:
                    mesh.field.remove(tag)
            types, tags, _ = mesh.getElements(2)
            empty = [surface for _, surface in gmsh.model.getEntities(2) if not len(mesh.getElements(2, surface)[1])]
            if empty:  # the kernel leaves a surface it cannot triangulate empty, without an error (ADR-0169 amendment 16): every way
                # fails on it alike, and the slower ways can run without end on it, so none is tried after it
                raise SurfacesNotMeshed(empty, size_mm)
            if [int(t) for t in types] != [3]:
                continue
            quality = np.asarray(mesh.getElementQualities(list(tags[0]), "minSICN"), dtype=float)
            if quality.min() > LEAST_QUALITY and COUNT_WITHIN[0] <= len(tags[0]) / expected <= COUNT_WITHIN[1]:
                return layered
    finally:
        option.setNumber("Mesh.MeshSizeExtendFromBoundary", extend)
        option.setNumber("Mesh.Smoothing", smoothing)
    if steady:  # no way of meshing leaves it well shaped so: as Gmsh smooths it, then, and not refused
        return _generate(gmsh, size_mm, rings, ring_extra, places, least_mm)
    raise PartSolveRefused(f"The part's surfaces could not be meshed with well-shaped quadrilaterals of {size_mm:g} mm: try another "
                           "element size")


def _in_order(points: np.ndarray) -> np.ndarray:
    """The order of these points (n, 3), mm, by where they lie: x, then y, then z, each to a millionth of a millimetre."""
    return np.lexsort(np.round(points, 6).T[::-1])


def _smoothed_in_order(mesh, grids: list[int]) -> None:
    """The mesh's nodes numbered by where they lie, and then moved to better its elements' shapes. Gmsh numbers them in an order that changes
    from run to run and smooths them in that order, which left a third of a plate's nodes up to 3 millionths of a metre apart from one run to
    the next: nothing to a stress, but plies followed to failure crack in another order, and the load they gave way at moved by up to 3 %
    (ADR-0205 amendment 14). Gmsh moves the nodes of every surface, whichever it is given, so those inside the surfaces `grids` are put back
    where they were laid."""
    tags, points, _ = mesh.getNodes()
    numbers = np.empty(len(tags), dtype=np.int64)
    numbers[_in_order(np.asarray(points, dtype=float).reshape(-1, 3))] = np.arange(1, len(tags) + 1)
    mesh.renumberNodes(tags, numbers)
    laid = [mesh.getNodes(2, surface)[1:] for surface in grids]
    mesh.optimize("Relocate2D", niter=RELOCATED)
    for surface, (points, places) in zip(grids, laid, strict=True):  # a surface's nodes keep their order there, and not their numbers
        tags = mesh.getNodes(2, surface)[0]
        for tag, point, place in zip(tags, np.reshape(points, (-1, 3)), np.reshape(places, (-1, 2)), strict=True):
            mesh.setNode(tag, point, place)


def _pieces_of(model, pieces: list[int], face_of: dict[int, str], near: float, by_corners: bool = False) -> dict[str, list[int]]:
    """Each wall's pieces of the cut model, before it is meshed: the wall whose face lies within `near` of a point of the piece next
    to its centre of mass. A piece on no wall, or on two, is left out: `_mesh_part` refuses it once meshed. `by_corners`, a piece whose
    centre of mass lies in a hole, as that of a thin strip bent over one does, is the wall's that all its corners lie on."""
    found: dict[str, list[int]] = {}
    points, corners = {}, {}
    for piece in pieces:
        on, _ = model.getClosestPoint(2, piece, list(model.occ.getCenterOfMass(2, piece)))
        points[piece] = np.asarray(on, dtype=float)
        if by_corners:
            corners[piece] = [np.asarray(model.getValue(0, tag, []), dtype=float) for _, tag in model.getBoundary([(2, piece)], recursive=True)]
    model.setCurrent("part-as-drawn")
    try:
        for piece, point in points.items():
            faces = [face for face in face_of if _distance(model, 2, face, point) <= near]
            if not faces and by_corners:
                faces = [face for face in face_of if all(_distance(model, 2, face, corner) <= near for corner in corners[piece])]
            if len(faces) == 1:
                found.setdefault(face_of[faces[0]], []).append(piece)
    finally:
        model.setCurrent("part-solved")
    return found


def _lay_across(gmsh, pieces_of: dict[str, list[int]], part_map: dict, size_mm: float, across: int) -> tuple[dict[str, int], float]:
    """Lay each four-sided piece of a wall narrower than `across` elements of `size_mm` in rows across its narrowest span (ADR-0182
    amendment 9, `ACROSS_OURS`): its two shorter opposite sides take `across` elements, as many more as the piece is wider than the
    wall's narrowest span, and its two longer sides the size's, as the free mesh round it would put along them; where a curve is
    shared, the most any piece asks of it, and each piece's opposite sides the larger of their two counts, until none changes. Gmsh
    then meshes each such piece as a grid (a transfinite surface), its elements long along the wall and short across it, and the
    pieces round it freely to the counts on their shared curves. A piece with a hole, more than four sides or a side not straight is
    meshed at the size alone, and so is one whose short sides another piece shares that has a side not straight: Gmsh could not mesh
    the example wing's rib noses, between two splines, round a spar's short sides laid so, nor its skins round a rib laid so. Answers each wall laid so and its
    rows, and about how many more elements than their area at the size its pieces take."""
    model, occ = gmsh.model, gmsh.model.occ
    walls = {wall["id"]: wall for wall in part_map["walls"]}
    counts: dict[int, int] = {}
    sides: dict[int, tuple[tuple[int, int], tuple[int, int]]] = {}
    wall_of: dict[int, str] = {}
    for wall_id, pieces in pieces_of.items():
        span = float(walls[wall_id]["size_mm"][1])
        if span / size_mm >= across:
            continue
        for piece in pieces:
            loops, curves = occ.getCurveLoops(piece)
            if len(loops) != 1 or len(curves[0]) != 4:
                continue
            c = [abs(int(t)) for t in curves[0]]
            if any(model.getType(1, curve) != "Line" for curve in c):
                continue
            length = [float(occ.getMass(1, t)) for t in c]
            short = 0 if length[0] + length[2] <= length[1] + length[3] else 1
            beside = {int(other) for curve in (c[short], c[short + 2]) for other in model.getAdjacencies(1, curve)[0]} - {piece}
            if any(model.getType(1, abs(int(t))) != "Line" for other in beside for t in occ.getCurveLoops(other)[1][0]):
                continue
            width, long = max(length[short], length[short + 2]), max(length[1 - short], length[3 - short])
            rows = max(across, math.ceil(round(across * width / span, 6)))
            along = max(1, math.ceil(round(long / size_mm, 6)))
            for curve, n in ((c[short], rows), (c[short + 2], rows), (c[1 - short], along), (c[3 - short], along)):
                counts[curve] = max(counts.get(curve, 0), n)
            sides[piece] = ((c[short], c[short + 2]), (c[1 - short], c[3 - short]))
            wall_of[piece] = wall_id
    changed = True
    while changed:
        changed = False
        for pairs in sides.values():
            for a, b in pairs:
                n = max(counts[a], counts[b])
                if counts[a] != n or counts[b] != n:
                    counts[a] = counts[b] = n
                    changed = True
    for curve in counts:
        counts[curve] += counts[curve] % 2
    for curve, n in counts.items():
        model.mesh.setTransfiniteCurve(curve, n + 1)
    laid: dict[str, int] = {}
    extra = 0.0
    for piece, (across_pair, along_pair) in sides.items():
        model.mesh.setTransfiniteSurface(piece)
        laid[wall_of[piece]] = max(laid.get(wall_of[piece], 0), counts[across_pair[0]])
        extra += counts[across_pair[0]] * counts[along_pair[0]] - float(occ.getMass(2, piece)) / size_mm**2
    return laid, extra


def _ring_fields(gmsh, size_mm: float, rings: dict[int, float], layered: bool = False,
                 places: list[tuple[list[int], float, float]] | None = None) -> list[int]:
    """The background size round the rings' curves (`_generate`): for each hole's element size, the distance from its curves, the size
    growing from it by `RING_GROWTH` of that distance to `size_mm`, and the least of them. The distance is measured to points along each
    curve, at least `RING_SAMPLES` and `SAMPLES_AN_ELEMENT` to each of its elements, so the size between them is the ring's own. With
    `layered`, the curves' first elements lie in `ring_layers` layers of quadrilaterals along them, as deep as they are long and each
    deeper by `RING_GROWTH`: a boundary layer, which reaches as far as the growing size would. Each of `places`, the curves a setup makes
    finer (ADR-0188), keeps its own size `REFINE_BAND` of its elements from them and grows to `size_mm` over `REFINE_GROWTH` of the
    solve's. Answers the fields' tags, to be removed."""
    places = [place for place in places or [] if place[1] < size_mm]
    if not rings and not places:
        return []
    field = gmsh.model.mesh.field
    tags, thresholds = [], []
    for curves, s, _ in places:
        distance = field.add("Distance")
        field.setNumbers(distance, "CurvesList", curves)
        field.setNumber(distance, "Sampling", max(RING_SAMPLES, math.ceil(SAMPLES_AN_ELEMENT * max(
            float(gmsh.model.occ.getMass(1, curve)) for curve in curves) / s)))
        threshold = field.add("Threshold")
        field.setNumber(threshold, "InField", distance)
        field.setNumber(threshold, "SizeMin", s)
        field.setNumber(threshold, "SizeMax", size_mm)
        field.setNumber(threshold, "DistMin", REFINE_BAND * s)
        field.setNumber(threshold, "DistMax", REFINE_BAND * s + REFINE_GROWTH * size_mm)
        tags += [distance, threshold]
        thresholds.append(threshold)
    for edge in sorted(set(rings.values())):
        curves = sorted(curve for curve, e in rings.items() if e == edge)
        longest = max(float(gmsh.model.occ.getMass(1, curve)) for curve in curves)
        distance = field.add("Distance")
        field.setNumbers(distance, "CurvesList", curves)
        field.setNumber(distance, "Sampling", max(RING_SAMPLES, math.ceil(SAMPLES_AN_ELEMENT * longest / edge)))
        threshold = field.add("Threshold")
        field.setNumber(threshold, "InField", distance)
        field.setNumber(threshold, "SizeMin", edge)
        field.setNumber(threshold, "SizeMax", size_mm)
        field.setNumber(threshold, "DistMin", 0.0)
        field.setNumber(threshold, "DistMax", (size_mm - edge) / RING_GROWTH)
        tags += [distance, threshold]
        thresholds.append(threshold)
    least = field.add("Min")
    field.setNumbers(least, "FieldsList", thresholds)
    field.setAsBackgroundMesh(least)
    tags.append(least)
    for edge in sorted(set(rings.values())) if layered else []:
        layers = ring_layers(edge, size_mm)
        if layers == 0:
            continue
        layer = field.add("BoundaryLayer")
        field.setNumbers(layer, "CurvesList", sorted(curve for curve, e in rings.items() if e == edge))
        field.setNumber(layer, "Size", edge)
        field.setNumber(layer, "Ratio", 1.0 + RING_GROWTH)
        field.setNumber(layer, "Thickness", edge * ((1.0 + RING_GROWTH) ** layers - 1.0) / RING_GROWTH * (1.0 + 1e-6))
        field.setNumber(layer, "Quads", 1)
        field.setAsBoundaryLayer(layer)
        tags.append(layer)
    return tags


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
    couples: np.ndarray | None = None  # (n, 3) N m: every edge moment as nodal couples about the part's axes, or None (ADR-0193 am. 3)
    moments: dict[str, np.ndarray] = field(default_factory=dict)  # an edge moment's id -> its total couple, N m


def applied_forces(model: PartModel, setup: Setup) -> Applied:
    """Each load as nodal forces: an edge force as the consistent forces of a uniform line load over its edges' whole length (1/6,
    4/6 and 1/6 of each element edge's share); a point force as each node of the element that holds its point getting its shape
    function there times the force (`place_on_wall`); a pressure as its consistent forces over each element (three by three Gauss
    points of the eight shape functions), on the side `pushes_on` names; an acceleration as the consistent forces of its walls' mass
    per area times it (`acceleration_traction`, `consistent_traction`); an edge moment as couples on the nodes' rotations, spread over
    its edges as an edge force is."""
    mesh = model.mesh
    nodal = np.zeros(mesh.nodes.shape)
    by_load = {}
    points = {}
    couples, moments = None, {}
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
        elif load.kind == "edge moment":  # spread per unit length as an edge force is, onto the rotations (ADR-0193 amendment 3)
            segments = np.vstack([model.edge_lines[pair] for pair in load.on])
            lengths = np.linalg.norm(mesh.nodes[segments[:, 2]] - mesh.nodes[segments[:, 0]], axis=1)
            share = load.moment_Nm[None, :] * (lengths / lengths.sum())[:, None]
            if couples is None:
                couples = np.zeros(mesh.nodes.shape)
            for column, part in ((0, 1 / 6), (1, 4 / 6), (2, 1 / 6)):
                np.add.at(couples, segments[:, column], part * share)
            by_load[load.id] = np.zeros(3)
            moments[load.id] = load.moment_Nm.copy()
        elif load.kind == "acceleration":
            traction = acceleration_traction(model, setup, load)
            nodal_now = consistent_traction(mesh, traction)
            nodal += nodal_now
            by_load[load.id] = nodal_now.sum(axis=0)
        else:
            on = pressed(model, load)
            shape = pressure_shape(mesh, load, on)
            if load.acts is not None:  # along its fixed direction, per the area seen along it (ADR-0169 amendment 12)
                nodal_now = consistent_projected(mesh, on, load.pressure_Pa, load.acts, shape)
            else:  # positive along the element normal, which points out of side A: a pressure on side A pushes toward side B
                signed = np.zeros(mesh.elements.shape[0])
                signed[on] = -load.pressure_Pa if load.pushes_on == "side_a" else load.pressure_Pa
                nodal_now = consistent_pressure(mesh, signed, shape)
            nodal += nodal_now
            by_load[load.id] = nodal_now.sum(axis=0)
    return Applied(nodal, by_load, points, couples, moments)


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


def pressed_pieces(setup: Setup) -> set[tuple[str, str]]:
    """The pieces of a wall's area the setup's pressures push on (ADR-0187 amendment 2), as (wall, piece)."""
    by_id = {piece.id: piece for piece in setup.pieces}
    return {(by_id[item].wall, item) for load in setup.loads if load.kind == "pressure" for item in load.on if item in by_id}


def pressed(model: PartModel, load: Load) -> np.ndarray:
    """The elements a pressure pushes on, (ne,) bool: those of the walls it names and of the pieces of a wall's area it names (ADR-0187
    amendment 2)."""
    mask = np.isin(model.wall_of, list(load.on))
    for item in load.on:
        if item in model.areas:
            mask[model.areas[item]] = True
    return mask


def acceleration_traction(model: PartModel, setup: Setup, load: Load) -> np.ndarray:
    """An acceleration's load on each element of its walls as a force per area of mid-surface (N/m^2, (elements, 3)): the element's
    region's mass per area times the acceleration (ADR-0193 amendment 1). Refused where a ply's density is not known."""
    traction = np.zeros((model.mesh.elements.shape[0], 3))
    region_of = {wall: region for region in setup.regions for wall in region.walls}
    for wall in load.on:
        region = region_of[wall]
        mass = region.areal_mass_kg_m2
        if mass is None:
            unknown = sorted({ply.material for ply in region.plies if ply.density_kg_m3 is None})
            raise PartSolveRefused(f"Load {load.id} needs the mass of wall {wall}, and the density of {', '.join(unknown)} is not known: "
                                   "state it, or put the weight on as a pressure or a force")
        traction[model.wall_of == wall] = mass * load.acceleration
    return traction


def consistent_traction(mesh, traction: np.ndarray) -> np.ndarray:
    """The nodal forces of a force per area `traction` ((elements, 3), N/m^2, fixed in direction) on the eight-node elements: the
    integral of each shape function times it over the element's area, by three by three Gauss points, as `consistent_pressure`."""
    out = np.zeros(mesh.nodes.shape)
    chosen = np.nonzero(np.abs(traction).sum(axis=1))[0]
    points, weights = GAUSS_3
    for xi, wx in zip(points, weights):
        for eta, we in zip(points, weights):
            n, dxi, deta = serendipity(float(xi), float(eta))
            X = mesh.nodes[mesh.elements[chosen]]
            area = np.linalg.norm(np.cross(np.einsum("a,kai->ki", dxi, X), np.einsum("a,kai->ki", deta, X)), axis=1)
            force = traction[chosen] * (area * wx * we)[:, None]
            np.add.at(out, mesh.elements[chosen], n[None, :, None] * force[:, None, :])
    return out


def consistent_pressure(mesh, pressure: np.ndarray, shape: Callable[[np.ndarray], np.ndarray] | None = None) -> np.ndarray:
    """The nodal forces of a pressure `pressure` (Pa per element, positive along the element normal) on the eight-node elements: the
    integral of each shape function times the pressure times the normal over the element, by three by three Gauss points, exact for
    the straight-sided element under a uniform pressure. A `shape` scales the pressure at each Gauss point by its value at the point's
    place (m), (k, 3) to (k,)."""
    out = np.zeros(mesh.nodes.shape)
    points, weights = GAUSS_3
    for xi, wx in zip(points, weights):
        for eta, we in zip(points, weights):
            n, dxi, deta = serendipity(float(xi), float(eta))
            chosen = np.nonzero(pressure)[0]
            X = mesh.nodes[mesh.elements[chosen]]  # (k, 8, 3)
            area_normal = np.cross(np.einsum("a,kai->ki", dxi, X), np.einsum("a,kai->ki", deta, X))
            force = pressure[chosen, None] * area_normal * wx * we
            if shape is not None:
                force = force * shape(np.einsum("a,kai->ki", n, X))[:, None]
            np.add.at(out, mesh.elements[chosen], n[None, :, None] * force[:, None, :])
    return out


def consistent_projected(mesh, on: np.ndarray, pressure_Pa: float, along: np.ndarray,
                         shape: Callable[[np.ndarray], np.ndarray] | None = None) -> np.ndarray:
    """The nodal forces of a pressure that acts along the fixed unit direction `along` per the area seen along it (ADR-0169 amendment
    12) on the elements `on` (a mask): the integral of each shape function times p |n . along| dA, as along, n dA the element's area
    normal, by three by three Gauss points, scaled by `shape` at each point as `consistent_pressure` is."""
    out = np.zeros(mesh.nodes.shape)
    chosen = np.flatnonzero(on)
    points, weights = GAUSS_3
    for xi, wx in zip(points, weights):
        for eta, we in zip(points, weights):
            n, dxi, deta = serendipity(float(xi), float(eta))
            X = mesh.nodes[mesh.elements[chosen]]
            area_normal = np.cross(np.einsum("a,kai->ki", dxi, X), np.einsum("a,kai->ki", deta, X))
            size = pressure_Pa * np.abs(area_normal @ along) * wx * we
            if shape is not None:
                size = size * shape(np.einsum("a,kai->ki", n, X))
            np.add.at(out, mesh.elements[chosen], n[None, :, None] * (size[:, None] * along[None, :])[:, None, :])
    return out


def pressure_shape(mesh, load: Load, on: np.ndarray) -> Callable[[np.ndarray], np.ndarray] | None:
    """How a pressure's size varies over its walls, the factor at places (m), (k, 3) to (k,): a sine over the extent of its walls'
    nodes (`sine_shape`), its lines along directions (`varies_shape`), or None where it is uniform."""
    if load.axes is not None:
        return sine_shape(mesh.nodes[np.unique(mesh.elements[on])], load.axes)
    if load.varies:
        return varies_shape(load.varies)
    return None


def varies_shape(varies: tuple[tuple[np.ndarray, np.ndarray, np.ndarray], ...]) -> Callable[[np.ndarray], np.ndarray]:
    """A pressure's factor at places (m) from its lines (ADR-0169 amendment 12): along each direction, the place's distance s = x . along
    from the part's origin, the factor straight between the line's points and held at its end values past them, the directions'
    factors multiplied."""
    def shape(points: np.ndarray) -> np.ndarray:
        out = np.ones(points.shape[0])
        for along, places, factors in varies:
            out = out * np.interp(points @ along, places, factors)
        return out
    return shape


def sine_shape(nodes: np.ndarray, axes: np.ndarray) -> Callable[[np.ndarray], np.ndarray]:
    """A double half-sine over the extent of `nodes` (m) along the two `axes`: 1 at its middle and 0 on its sides,
    sin(pi s) sin(pi t), s and t a place's share of the extent along each axis."""
    along = nodes @ axes.T
    low, span = along.min(axis=0), np.ptp(along, axis=0)

    def shape(points: np.ndarray) -> np.ndarray:
        share = np.clip((points @ axes.T - low) / span, 0.0, 1.0)
        return np.sin(np.pi * share[:, 0]) * np.sin(np.pi * share[:, 1])
    return shape


def _sine_axes(ident: str, walls: list[dict]) -> np.ndarray:
    """A sine pressure's two directions: the first wall's length (the map's `along`) and across it in its plane; its walls must be flat
    and lie in that one plane (the setup's check says so first, `part_setup`)."""
    flat = [w for w in walls if (w.get("shape") or {}).get("is") == "flat" and w.get("normal") and w.get("along") and w.get("centre_mm")]
    if len(flat) != len(walls):
        raise PartSolveRefused(f"Load {ident}'s sine pressure goes on flat walls; {_and([w['id'] for w in walls if w not in flat])} "
                               f"{'is' if len(walls) - len(flat) == 1 else 'are'} not flat")
    normal, along = (np.asarray(walls[0][key], dtype=float) for key in ("normal", "along"))
    centre = np.asarray(walls[0]["centre_mm"], dtype=float)
    for wall in walls[1:]:
        if (np.linalg.norm(np.cross(normal, np.asarray(wall["normal"], dtype=float))) > SAME_PLANE
                or abs(float((np.asarray(wall["centre_mm"], dtype=float) - centre) @ normal)) > SAME_PLANE_MM):
            raise PartSolveRefused(f"Load {ident}'s walls do not lie in one plane: a sine pressure falls to nothing on the sides of one "
                                   "flat surface")
    across = np.cross(normal, along)
    return np.array([along / np.linalg.norm(along), across / np.linalg.norm(across)])


# ------------------------------------------------------------------------------------------------------------------------- the deck

@dataclass(frozen=True)
class Hold:
    """How a node is held: CalculiX's freedoms (1 to 3 the translations, 4 to 6 the turnings) along `axes`, whose rows are unit vectors,
    or along the part's own axes when `axes` is None."""
    freedoms: tuple[int, ...]
    axes: np.ndarray | None = None


def held_nodes(model: PartModel, setup: Setup, whole: bool = True) -> tuple[dict[str, np.ndarray], dict[int, Hold]]:
    """Each support's nodes (a node on two supports' edges counted with the first that lists it, or with the one that moves it where
    the others hold none of the translations it moves, ADR-0193 amendment 6) and every held node's `Hold`: the
    directions all the supports at it hold (`held_directions`), in the part's axes where they lie along them (`node_hold`). With
    `whole`, a part the supports leave free to move as a whole in a way no load pushes it is held at the fewest points that stop it
    too, each where it carries no force (`part_rigid.held_whole`, ADR-0169 amendment 10)."""
    owned, taken = {}, set()
    moves: dict[int, list[np.ndarray]] = defaultdict(list)
    turns: dict[int, list[np.ndarray]] = defaultdict(list)
    lines, directions = {}, {}
    for support in setup.supports:
        lines[support.id] = np.unique(np.concatenate([model.edge_lines[pair].ravel() for pair in support.on]))
        directions[support.id] = held_directions(model, support)
        for node, (held_moves, held_turns) in directions[support.id].items():
            moves[node] += held_moves
            turns[node] += held_turns
    holds = {node: node_hold(moves[node], turns[node], node) for node in moves}
    # a support that moves its edges moves every node of them: a node it shares with a support that holds none of the translations
    # it moves (a symmetry plane's edge meeting a moved end) is counted with it, whichever is listed first, or the node would stay
    # where it was while its neighbours moved (ADR-0193 amendment 2, corrected by amendment 6)
    claimed: dict[str, list[int]] = defaultdict(list)
    for support in setup.supports:
        if support.moves_m is None:
            continue
        sets = [d for d in range(3) if support.moves_m[d] != 0.0]
        for node in lines[support.id].tolist():
            others = [v for other in setup.supports if other is not support
                      for v in directions[other.id].get(node, ([], []))[0]]
            if node not in taken and others and holds[node].axes is None and not any(abs(v[d]) > SAME_PLANE for v in others for d in sets):
                claimed[support.id].append(node)
                taken.add(node)
    for support in setup.supports:
        mine = np.array(sorted(claimed[support.id] + [n for n in lines[support.id].tolist() if n not in taken]), dtype=np.int64)
        taken.update(mine.tolist())
        owned[support.id] = mine
    for support in setup.supports:  # a move is set along the part's axes (ADR-0193 amendment 2), never along an edge's own
        if support.moves_m is not None and any(holds[n].axes is not None for n in owned[support.id].tolist()):
            raise PartSolveRefused(f"Support {support.id} moves its edges, and another support holds a node of them along an edge's own "
                                   "axes, along which a move is not set: hold that node along the part's axes, or move another edge")
    return owned, (held_whole(model, setup, holds, set_moves(setup, owned)) if whole else holds)


def held_directions(model: PartModel, support: Support) -> dict[int, tuple[list[np.ndarray], list[np.ndarray]]]:
    """The directions a support holds at each node of its edges, the displacements' and the turnings': clamped, every one; pinned, every
    displacement; simply supported, the wall's normal and the edge's tangent, and the turning about the wall's in-plane normal to the edge
    (their cross product); simply supported free in plane, the wall's normal and that turning alone (ADR-0169 amendment 18). The tangent
    at a node is the quadratic segment's own there, averaged over the segments that meet at it."""
    axes = np.eye(3)
    # clamped, pinned, held in chosen freedoms and a symmetry plane hold freedoms of the part's own axes (`Support.freedoms`, ADR-0193)
    stated = ([axes[d] for d in support.freedoms if d < 3], [axes[d - 3] for d in support.freedoms if d >= 3])
    out: dict[int, tuple[list, list]] = {}
    for pair in support.on:
        segments = model.edge_lines[pair]
        if support.holds not in SIMPLE:
            for node in np.unique(segments).tolist():
                out[node] = stated
            continue
        along: dict[int, np.ndarray] = {}
        for first, middle, last in segments.tolist():
            p0, pm, p2 = model.mesh.nodes[[first, middle, last]]
            for node, tangent in ((first, -3 * p0 + 4 * pm - p2), (middle, p2 - p0), (last, p0 - 4 * pm + 3 * p2)):
                tangent = tangent / np.linalg.norm(tangent)
                if node in along:
                    along[node] = along[node] + (tangent if float(along[node] @ tangent) >= 0 else -tangent)
                else:
                    along[node] = tangent
        on_wall = np.nonzero(model.wall_of == pair[0])[0]
        for node, tangent in along.items():
            touching = on_wall[(model.mesh.elements[on_wall] == node).any(axis=1)]
            normal = model.normals[touching].sum(axis=0)
            normal = normal / np.linalg.norm(normal)
            tangent = tangent - (tangent @ normal) * normal
            tangent = tangent / np.linalg.norm(tangent)
            moves, turns = out.get(node, ([], []))
            held = [normal, tangent] if support.holds == SIMPLY_SUPPORTED else [normal]
            out[node] = (moves + held, turns + [np.cross(tangent, normal)])
    return out


def _span(directions: list[np.ndarray]) -> np.ndarray:
    """An orthonormal basis of the directions' span, its rows: the part's own axes where as many of them lie in it as it has dimensions."""
    if not directions:
        return np.zeros((0, 3))
    _, values, rows = np.linalg.svd(np.asarray(directions, dtype=float))
    rows = rows[: int((values > SPAN_RANK * values[0]).sum())]
    inside = [axis for axis in np.eye(3) if np.linalg.norm(rows @ axis) > 1 - AXIS_ALIGNED]
    return np.array(inside) if len(inside) == rows.shape[0] else rows


def node_hold(moves: list[np.ndarray], turns: list[np.ndarray], node: int = -1) -> Hold:
    """The freedoms that hold every direction given, and the axes they are along: the part's own where each held direction lies along one
    of them, as on an edge drawn along an axis; otherwise axes whose first ones span the held directions. Every displacement held and a
    turning about one or two directions: those directions first. A displacement in two directions held (a simply supported edge): the
    free one first, so that the freedoms are the second and third, and the turning about the free one, the first. A displacement in one
    direction held (a simple support free in its plane, ADR-0169 amendment 18): that direction first, and the turnings held about
    directions across it next, or about it and one direction across it."""
    held_moves, held_turns = _span(moves), _span(turns)
    along = [[int(np.argmax(np.abs(row))) for row in rows] if all(np.abs(row).max() > 1 - AXIS_ALIGNED for row in rows) else None
             for rows in (held_moves, held_turns)]
    if along[0] is not None and along[1] is not None and (along[0] or along[1]):
        # every held direction lies along an axis of the part: the node is held in every freedom any of its supports names (ADR-0193),
        # whatever their kinds, as a roller that stops one displacement or a pinned edge that meets a symmetry plane
        return Hold(tuple(sorted({k + 1 for k in along[0]} | {k + 4 for k in along[1]})))
    if held_moves.shape[0] == 3:
        if held_turns.shape[0] in (0, 3):
            return Hold((1, 2, 3, 4, 5, 6) if held_turns.shape[0] else (1, 2, 3))
        if held_turns.shape[0] == 1:
            first = held_turns[0]
            second = np.cross(first, np.eye(3)[int(np.argmin(np.abs(first)))])
            axes = np.array([first, second / np.linalg.norm(second), np.cross(first, second / np.linalg.norm(second))])
            return _in_part_axes(Hold((1, 2, 3, 4), axes))
        third = np.cross(held_turns[0], held_turns[1])
        axes = np.array([held_turns[0], np.cross(third, held_turns[0]) / np.linalg.norm(third), third / np.linalg.norm(third)])
        return _in_part_axes(Hold((1, 2, 3, 4, 5), axes))
    if held_moves.shape[0] == 2:
        free = np.cross(held_moves[0], held_moves[1])
        free = free / np.linalg.norm(free)
        count = held_turns.shape[0]
        if count in (0, 3) or (count == 1 and abs(float(held_turns[0] @ free)) > 1 - SPAN_RANK):
            axes = np.array([free, held_moves[0], np.cross(free, held_moves[0])])
            return _in_part_axes(Hold({0: (2, 3), 1: (2, 3, 4), 3: (2, 3, 4, 5, 6)}[count], axes))
        # where a simple support meets one free in its plane (amendment 18): the turnings about the free direction and one of the held
        # displacements, that displacement second
        about = np.cross(held_turns[0], held_turns[1]) if count == 2 else None
        if about is not None and abs(float(about @ free)) < ACROSS * float(np.linalg.norm(about)):
            second = np.cross(about, free)
            second = second / np.linalg.norm(second)
            return _in_part_axes(Hold((2, 3, 4, 5), np.array([free, second, np.cross(free, second)])))
        raise PartSolveRefused(f"The supports at node {node + 1} hold it in ways that cannot be put together: the turnings they hold "
                               "are not about the one direction its displacements are free in")
    if held_moves.shape[0] == 1:
        return _in_part_axes(_one_held(held_moves[0], held_turns, node))
    raise PartSolveRefused(f"The supports at node {node + 1} hold its displacement in no direction, and turnings along none of the "
                           "part's axes")


def _one_held(normal: np.ndarray, held_turns: np.ndarray, node: int) -> Hold:
    """A node held in one displacement, along `normal`, and in the turnings `held_turns` spans (`node_hold`): axes whose first is the
    normal, the turnings about the second and third when they lie across it, about the first and second when it is one of them."""
    count = held_turns.shape[0]
    if count in (0, 3):
        return Hold((1,) if count == 0 else (1, 4, 5, 6), _axes_from(normal))
    if count == 1:
        turn = held_turns[0]
        along = abs(float(turn @ normal))
        if along > 1 - SPAN_RANK:
            return Hold((1, 4), _axes_from(normal))
        if along < ACROSS:
            turn = turn - float(turn @ normal) * normal
            turn = turn / np.linalg.norm(turn)
            return Hold((1, 5), np.array([normal, turn, np.cross(normal, turn)]))
    else:
        across = np.cross(held_turns[0], held_turns[1])
        across = across / np.linalg.norm(across)
        along = abs(float(across @ normal))
        if along > 1 - SPAN_RANK:  # the turnings are about every direction across the normal
            second = held_turns[0] - float(held_turns[0] @ normal) * normal
            second = second / np.linalg.norm(second)
            return Hold((1, 5, 6), np.array([normal, second, np.cross(normal, second)]))
        if along < ACROSS:  # about the normal and one direction across it
            second = np.cross(across, normal)
            second = second / np.linalg.norm(second)
            return Hold((1, 4, 5), np.array([normal, second, np.cross(normal, second)]))
    raise PartSolveRefused(f"The supports at node {node + 1} hold it in ways that cannot be put together: the turnings they hold are "
                           "neither across the one direction its displacement is held in nor about it")


def _axes_from(first: np.ndarray) -> np.ndarray:
    """Axes at right angles whose first is `first`, a unit direction: the second across it toward the part's axis it lies least along."""
    second = np.cross(first, np.eye(3)[int(np.argmin(np.abs(first)))])
    second = second / np.linalg.norm(second)
    return np.array([first, second, np.cross(first, second)])


def one_held_own(holds: dict[int, Hold]) -> bool:
    """Whether a node is held in its own axes in one displacement alone (a simple support free in its plane on an edge along no axis of
    the part, ADR-0169 amendment 18). CalculiX's transform of such a shell node lets its edge take a share of the load in the wall's
    plane (the holds that stop the part as a whole carried 12 % of it on a square panel turned in space, `ONE_HELD_REFUSED`), so our
    shell answers such a part, and CalculiX does not check it."""
    return any(hold.axes is not None and sum(f <= 3 for f in hold.freedoms) == 1 for hold in holds.values())


def _in_part_axes(hold: Hold) -> Hold:
    """The hold in the part's own axes, when each of its axes lies along one of them: the same freedoms, renumbered."""
    lying = np.abs(hold.axes) > 1 - AXIS_ALIGNED
    if not (lying.sum(axis=1) == 1).all():
        return hold
    part_axis = lying.argmax(axis=1)
    return Hold(tuple(sorted(int(part_axis[(f - 1) % 3]) + 1 + (3 if f > 3 else 0) for f in hold.freedoms)))


def support_named(support: Support) -> dict:
    """What a part-result's support says beyond how it holds: the freedoms a held edge or a symmetry plane holds, named (ADR-0193);
    nothing for clamped and pinned, whose answers stay as they were."""
    named = {"freedoms": [FREEDOMS[d] for d in support.freedoms]} if support.holds in ("held", "symmetry") else {}
    if support.moves_m is not None:  # and what a moving support sets its held translations to, mm (ADR-0193 amendment 2)
        named["moves_mm"] = [_round(float(v) / MM) for v in support.moves_m]
    return named


def moved_lines(setup: Setup, cols: tuple[int, ...] = (0, 1, 2)) -> list[tuple[str, int, float]]:
    """Each support that moves its edges (ADR-0193 amendment 2) as (its node set, SUPPORTk; the freedom, one-based in `cols`; the value
    in mm), one per held translation it sets to other than zero. A deck writes them in its step, after the held sets' zeros, so they
    replace those zeros on the support's own nodes."""
    out = []
    for k, support in enumerate(setup.supports, start=1):
        if support.moves_m is None:
            continue
        for j, d in enumerate(cols):
            if d < 3 and d in support.freedoms and support.moves_m[d] != 0.0:
                out.append((f"SUPPORT{k}", j + 1, float(support.moves_m[d] / MM)))
    return out


ADHESIVE_BRICK = "C3D20"  # the twin's brick through an adhesive layer (ADR-0204 amendment 1)
TIE_TOLERANCE = 0.1  # of the gap between bonded walls' planes: their shells' faces meet within it, as the check lets them be drawn


def tie_lines(model: PartModel, setup: Setup) -> list[str]:
    """Each bonded pair as CalculiX ties two shells (ADR-0204): the faces of the wall bonded on that face the wall under it, tied to
    the faces of the elements under it that face back, which touch them when each is drawn at its mid-surface half the two thicknesses
    apart (`*TIE` between element faces, S2 the face on the side the normal points to, S1 the other; position tolerance `TIE_TOLERANCE` of
    the gap)."""
    out: list[str] = []
    corners = model.mesh.elements[:, :4]
    under_nodes = {node for tie in (*model.ties, *model.glued) for node, weight in zip(tie.masters, tie.weights, strict=True) if weight > 0}
    next_node, next_element = model.mesh.nodes.shape[0] + 1, model.mesh.elements.shape[0] + 1
    for k, connection in enumerate(setup.connections, start=1):
        base = np.flatnonzero(model.wall_of == connection.base)
        on = np.flatnonzero(model.wall_of == connection.on)
        normal = model.normals[base[0]]
        toward = float((model.mesh.nodes[corners[on]].mean(axis=(0, 1)) - model.mesh.nodes[corners[base]].mean(axis=(0, 1))) @ normal)
        direction = normal * np.sign(toward)
        under = [e for e in base if under_nodes.intersection(corners[e].tolist())]
        out += [f"** Bond {connection.id}: {connection.on} {'tied' if connection.adhesive is None else 'glued'} on {connection.base} (ADR-0204)",
                f"*SURFACE, NAME=UNDER{k}, TYPE=ELEMENT"]
        out += [f"{e + 1}, {'S2' if model.normals[e] @ direction > 0 else 'S1'}" for e in under]
        out += [f"*SURFACE, NAME=BONDED{k}, TYPE=ELEMENT"]
        out += [f"{e + 1}, {'S1' if model.normals[e] @ direction > 0 else 'S2'}" for e in on]
        if connection.adhesive is None:
            out += [f"*TIE, NAME=BOND{k}, POSITION TOLERANCE={_num(TIE_TOLERANCE * abs(toward) / MM)}", f"BONDED{k}, UNDER{k}"]
            continue
        lines, next_node, next_element = adhesive_brick_lines(model, connection, k, on, direction, next_node, next_element)
        out += lines
    return out


def adhesive_brick_lines(model: PartModel, connection: Connection, k: int, on: np.ndarray, direction: np.ndarray, next_node: int,
                         next_element: int) -> tuple[list[str], int, int]:
    """An adhesive layer as CalculiX solves it for the twin (ADR-0204 amendment 1): one twenty-node brick (`ADHESIVE_BRICK`) through
    the layer's thickness under each element of the wall bonded on that the layer holds all round, between the two walls' faces, its
    isotropic adhesive of modulus 2 G (1 + nu), and its two faces' nodes tied to the faces of the two walls' shells (`*TIE`, the
    bricks' nodes the slaves; one node a line, as CalculiX reads a node surface). The brick's faces are quadratic as the shells' are:
    eight-node bricks tied to them hold the layer too stiff where the shells curve between their nodes, and come to ours only on a
    mesh four times finer (fea/tests/test_part_glued.py). The layer's mass is left out, as our shell leaves it out (a density of almost
    nothing, which a frequency step needs)."""
    glue = connection.adhesive
    layer = model.glued[slice(*model.bonds[connection.id]["layer"])]
    elements = model.mesh.elements
    t = glue.thickness_mm * MM
    n = np.asarray(layer[0].normal, dtype=float)
    own = layer[0].own_half
    glued = {g.node for g in layer}
    places: dict[tuple[int, str], int] = {}
    rows: list[str] = []

    def node(mesh_node: int, where: str) -> int:
        nonlocal next_node
        if (mesh_node, where) not in places:
            lever = {"top": own - t / 2, "middle": own, "bottom": own + t / 2}[where]
            places[(mesh_node, where)] = next_node
            rows.append(f"{next_node}, " + ", ".join(_num(v / MM) for v in model.mesh.nodes[mesh_node] - n * lever))
            next_node += 1
        return places[(mesh_node, where)]

    bricks = []
    for e in on:
        corners, middles = elements[e, :4].tolist(), elements[e, 4:8].tolist()  # middles: of sides 1-2, 2-3, 3-4, 4-1
        if not glued.issuperset(corners):
            continue
        if model.normals[e] @ direction < 0:  # counterclockwise seen from the bonded wall, so the bottom face's nodes come first
            corners, middles = corners[::-1], [middles[2], middles[1], middles[0], middles[3]]
        labels = ([node(c, "bottom") for c in corners] + [node(c, "top") for c in corners] + [node(m, "bottom") for m in middles]
                  + [node(m, "top") for m in middles] + [node(c, "middle") for c in corners])
        bricks.append(f"{next_element}, " + ", ".join(str(v) for v in labels[:15]) + ",")
        bricks.append(", ".join(str(v) for v in labels[15:]))
        next_element += 1
    top = sorted(label for (_, where), label in places.items() if where == "top")
    bottom = sorted(label for (_, where), label in places.items() if where == "bottom")
    E = 2 * glue.shear_modulus_mpa * (1 + glue.poisson_ratio)
    tolerance = _num(TIE_TOLERANCE * t / MM)
    lines = ["*NODE", *rows, f"*ELEMENT, TYPE={ADHESIVE_BRICK}, ELSET=GLUE{k}", *bricks,
             f"*MATERIAL, NAME=ADHESIVE{k}", "*ELASTIC", f"{_num(E)}, {_num(glue.poisson_ratio)}", "*DENSITY", "1e-15",
             f"*SOLID SECTION, ELSET=GLUE{k}, MATERIAL=ADHESIVE{k}",
             f"*SURFACE, NAME=GLUETOP{k}, TYPE=NODE", *(str(v) for v in top),
             f"*SURFACE, NAME=GLUEBOTTOM{k}, TYPE=NODE", *(str(v) for v in bottom),
             f"*TIE, NAME=GLUEON{k}, POSITION TOLERANCE={tolerance}", f"GLUETOP{k}, BONDED{k}",
             f"*TIE, NAME=GLUEUNDER{k}, POSITION TOLERANCE={tolerance}", f"GLUEBOTTOM{k}, UNDER{k}"]
    return lines, next_node, next_element


def membrane_axis(model: PartModel, setup: Setup) -> int | None:
    """The axis of the drawing (0, 1 or 2: x, y or z) across a sheet loaded in its plane, or None when the part is not one (see the
    module, ADR-0169 amendment 5): every element's normal lies along that axis and every node in one plane across it, every load is a
    force in that plane (an edge force or a point force; a pressure pushes across it), and every region's plies read the same from
    either side, in material, angle and thickness, so nothing in the sheet bends it. A part flat in a plane at a slant to the drawing's
    axes is not one yet: CalculiX's plane-stress elements lie in its x-y plane, and the deck only turns the drawing's axes onto it."""
    nodes, normals = model.mesh.nodes, model.normals
    if setup.connections:  # walls bonded on lie off the sheet's plane, their offset bending it (ADR-0204)
        return None
    if any(region.offset_m for region in setup.regions):  # a stack off its drawn surface is bent by a load in it (ADR-0169 am. 15)
        return None
    axis = int(np.argmax(np.abs(normals[0])))
    if float((1.0 - np.abs(normals[:, axis])).max()) > FLAT_SHARE:
        return None
    size = float(np.linalg.norm(nodes.max(axis=0) - nodes.min(axis=0)))
    if float(np.ptp(nodes[:, axis])) > FLAT_SHARE * size:
        return None
    if any(s.moves_m is not None and abs(float(s.moves_m[axis])) > 0.0 for s in setup.supports):
        return None  # a support moved across the sheet bends it
    for load in setup.loads:
        if load.kind not in ("edge force", "point force") or load.force_N is None:
            return None
        if abs(float(load.force_N[axis])) > FLAT_SHARE * float(np.linalg.norm(load.force_N)):
            return None
    for region in setup.regions:
        for a, b in zip(region.plies, reversed(region.plies)):
            if (a.material != b.material or abs(a.angle_deg - b.angle_deg) > FLAT_SHARE
                    or abs(a.thickness_m - b.thickness_m) > FLAT_SHARE * a.thickness_m):
                return None
    if any(hold.axes is not None for hold in held_nodes(model, setup)[1].values()):
        return None  # an edge held in its own axes (amendment 8): the plane deck holds only along the drawing's
    return axis


def write_deck(model: PartModel, setup: Setup, applied: Applied, plane: bool = True, step: str = "static") -> str:
    """The CalculiX deck in mm, N and MPa: nodes, S8R elements, one material per library material, one composite section per
    orientation group with the plies from side B up (see the module), the supports, every load as its nodal forces (`*CLOAD`, see the
    module) and the print requests. A sheet loaded in its plane (`membrane_axis`) is written as one plane-stress layer instead
    (`write_plane_deck`), unless `plane` is False. With `step` "frequency" or "buckle" the deck is the second solver's of a part's
    natural frequencies or buckling (ADR-0202 amendment 2): each material with its density (tonnes per cubic mm), and one `*FREQUENCY`
    step of `setup.modes` modes with no load, or one `*BUCKLE` step of `setup.modes` factors on the loads; nothing is printed but the
    frequencies or the factors, which CalculiX prints of itself."""
    if step not in ("static", "frequency", "buckle"):
        raise ValueError(f"No step {step!r}")
    axis = membrane_axis(model, setup) if plane and step == "static" else None
    if axis is not None:
        return write_plane_deck(model, setup, applied, axis)
    mesh = model.mesh
    out = ["*HEADING", "A part's surfaces: written by anisotropy_fea.part_solve (ADR-0169); units mm, N, MPa",
           f"** {mesh.elements.shape[0]} S8R shells at {model.element_size_mm:g} mm, every ply a layer, listed from side B up",
           "*NODE, NSET=NALL"]
    out += [f"{k + 1}, {_num(x / MM)}, {_num(y / MM)}, {_num(z / MM)}" for k, (x, y, z) in enumerate(mesh.nodes)]
    out.append("*ELEMENT, TYPE=S8R, ELSET=EALL")
    out += [f"{k + 1}, " + ", ".join(str(n + 1) for n in nodes) for k, nodes in enumerate(mesh.elements.tolist())]
    materials = material_names(setup)
    out.append("** The ply's out-of-plane constants by the rule the wing uses (ADR-0090): E3 = E2, G13 = G12, G23 = E2 / 3, nu13 = nu23 = 0;"
               " G13 and G23 as a material of the setup's own states them.")
    for key, name in materials.items():
        ply = next(ply for region in setup.regions for ply in region.plies if ply.material == key)
        lamina, (G13, G23) = ply.lamina, out_of_plane(ply)
        out += [f"** {name}: the library's {key}", f"*MATERIAL, NAME={name}", "*ELASTIC, TYPE=ENGINEERING CONSTANTS",
                ", ".join(_num(v) for v in (lamina.E1 / MPA, lamina.E2 / MPA, lamina.E2 / MPA, lamina.nu12, 0.0, 0.0, lamina.G12 / MPA,
                                            G13 / MPA)),
                f"{_num(G23 / MPA)}, 293."]
        if step != "static":  # the mass a frequency step needs
            density = next((ply.density_kg_m3 for region in setup.regions for ply in region.plies if ply.material == key), None)
            if density is not None:
                out += ["*DENSITY", _num(density * KG_M3_TO_T_MM3)]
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
    owned, holds = held_nodes(model, setup)
    for k, support in enumerate(setup.supports, start=1):
        out.append(f"*NSET, NSET=SUPPORT{k}")
        out += _rows(owned[support.id] + 1)
    out += _held_sets(holds)
    out += tie_lines(model, setup)
    if step == "frequency":
        return "\n".join(out + ["*STEP", "*FREQUENCY", str(setup.modes), "*END STEP"]) + "\n"
    out += ["*STEP", "*BUCKLE" if step == "buckle" else "*STATIC"] + ([str(setup.modes)] if step == "buckle" else [])
    moved = moved_lines(setup)
    if moved:
        out += ["*BOUNDARY"] + [f"{name}, {d}, {d}, {_num(value)}" for name, d, value in moved]
    nodal, couples = loads_as_read(applied, held_groups(holds))
    lines = [f"{n + 1}, {d + 1}, {_num(nodal[n, d])}" for n in range(nodal.shape[0]) for d in range(3) if nodal[n, d] != 0.0]
    if couples is not None:  # an edge moment's couples on the rotations, N mm (ADR-0193 amendment 3)
        lines += [f"{n + 1}, {d + 4}, {_num(couples[n, d] / MM)}" for n in range(nodal.shape[0]) for d in range(3)
                  if couples[n, d] != 0.0]
    if lines:
        out += ["*CLOAD"] + lines
    if step == "buckle":
        return "\n".join(out + ["*END STEP"]) + "\n"
    out += ["*NODE PRINT, NSET=NALL, GLOBAL=YES", "U"]  # in the part's axes, also at a node held in its own (`*TRANSFORM`)
    for k in range(1, len(setup.supports) + 1):
        out += [f"*NODE PRINT, NSET=SUPPORT{k}, GLOBAL=YES", "RF"]
    out += ["*EL PRINT, ELSET=EALL, GLOBAL=YES", "S", "*END STEP"]
    return "\n".join(out) + "\n"


@dataclass(frozen=True)
class HeldGroup:
    """Held nodes that share their freedoms and axes: `name` the set's name in every file we write (HELD6 clamped, HELD3 pinned,
    HELDM<freedoms> any other freedoms in the part's axes, OWNAXES<k> in their own), `axes` None in the part's axes. Every name is a
    set of its own: a node held in z alone is HELDM3, never HELD3, which CalculiX, Abaqus and Ansys would read as one set with the
    pinned nodes, holding it as they are (ADR-0193 amendment 5)."""
    name: str
    freedoms: tuple[int, ...]
    axes: np.ndarray | None
    nodes: np.ndarray


def held_groups(holds: dict[int, Hold]) -> list[HeldGroup]:
    """The held nodes in groups, each held one way: in the part's axes by the freedoms they hold, most freedoms first, and in their own
    axes one group for each freedoms and axes (a straight edge's nodes share one)."""
    in_part: dict[tuple[int, ...], list[int]] = defaultdict(list)
    turned: dict[tuple, tuple[tuple[int, ...], np.ndarray, list[int]]] = {}
    for node, hold in sorted(holds.items()):
        if hold.axes is None:
            in_part[hold.freedoms].append(node)
        else:
            key = (hold.freedoms, *np.round(hold.axes[:2].ravel(), 9).tolist())
            turned.setdefault(key, (hold.freedoms, hold.axes, []))[2].append(node)
    named = {(1, 2, 3, 4, 5, 6): "HELD6", (1, 2, 3): "HELD3"}
    groups = [HeldGroup(named.get(freedoms, f"HELDM{''.join(map(str, freedoms))}"), freedoms, None, np.asarray(nodes))
              for freedoms, nodes in sorted(in_part.items(), key=lambda item: (-len(item[0]), item[0]))]
    groups += [HeldGroup(f"OWNAXES{k}", freedoms, axes, np.asarray(nodes)) for k, (freedoms, axes, nodes) in enumerate(turned.values(), start=1)]
    return groups


def loads_as_read(applied: Applied, groups: list[HeldGroup]) -> tuple[np.ndarray, np.ndarray | None]:
    """The nodal forces and couples (None without any) as CalculiX, Abaqus and Ansys read them from a file: along the part's axes, but
    along its own axes at a node held in them, where a `*TRANSFORM`, a `*Transform` or an `NROTAT` turns the node's loads with its
    supports (ADR-0169 amendment 24). A component that is only the turning's roundoff is zero. The loads given are not changed."""
    turned = [group for group in groups if group.axes is not None]
    if not turned:
        return applied.nodal, applied.couples

    def along(values: np.ndarray | None) -> np.ndarray | None:
        if values is None:
            return None
        out = values.copy()
        for group in turned:
            own = values[group.nodes] @ group.axes.T
            own[np.abs(own) <= TURNED_ROUNDOFF * np.linalg.norm(own, axis=1, keepdims=True)] = 0.0
            out[group.nodes] = own
        return out

    return along(applied.nodal), along(applied.couples)


def _held_sets(holds: dict[int, Hold]) -> list[str]:
    """The held nodes' sets and their *BOUNDARY (`held_groups`), each in its own axes with its *TRANSFORM."""
    out: list[str] = []
    for group in held_groups(holds):
        out.append(f"*NSET, NSET={group.name}")
        out += _rows(group.nodes + 1)
        if group.axes is not None:
            out += [f"*TRANSFORM, NSET={group.name}, TYPE=R", ", ".join(_num(v) for v in (*group.axes[0], *group.axes[1]))]
        out += ["*BOUNDARY"] + [f"{group.name}, {first}, {last}" for first, last in runs(group.freedoms)]
    return out


def runs(freedoms: tuple[int, ...]) -> list[tuple[int, int]]:
    """Consecutive freedoms as (first, last) runs: (1, 2, 3, 5) as (1, 3) and (5, 5)."""
    runs: list[list[int]] = []
    for f in freedoms:
        if runs and f == runs[-1][1] + 1:
            runs[-1][1] = f
        else:
            runs.append([f, f])
    return [(a, b) for a, b in runs]


# ------------------------------------------------------------------------------------------------------- a sheet loaded in its plane

PLANE_COLUMNS = {0: (1, 2, 0), 1: (2, 0, 1), 2: (0, 1, 2)}  # the drawing's axes written as CalculiX's x, y and z, so that a sheet across
# axis 0, 1 or 2 lies in CalculiX's x-y plane, where its plane-stress elements must: a turn of the axes, never a mirror


def plane_written(model: PartModel, axis: int) -> np.ndarray:
    """The elements' nodes as the plane deck writes them: each element whose normal points down CalculiX's z (`PLANE_COLUMNS`) turned
    over, its corners and middles read the other way round, so that every element's corners run anticlockwise in its x-y plane."""
    down = model.normals[:, axis] < 0
    written = model.mesh.elements.copy()
    written[down] = written[down][:, [0, 3, 2, 1, 7, 6, 5, 4]]
    return written


def plane_stiffness(region: Region) -> np.ndarray:
    """The region's laminate in its plane as one layer, its stiffness A / t (Pa) in the region's own axes, x its 0 degree direction:
    the engine's A matrix of its plies (`response.abd_matrix`) over their thickness, its 16 and 26 terms whole."""
    from anisotropy_engine.response import abd_matrix

    from .part_setup import engine_plies

    plies = engine_plies([(p.lamina, p.angle_deg, p.thickness_m / MM) for p in region.plies])
    return np.asarray(abd_matrix(plies), dtype=float)[:3, :3] / region.thickness_m


def write_plane_deck(model: PartModel, setup: Setup, applied: Applied, axis: int) -> str:
    """The deck of a sheet loaded in its plane (ADR-0169 amendment 5), in mm, N and MPa: the axes turned so that the sheet lies in
    CalculiX's x-y plane (`PLANE_COLUMNS`), its elements plane-stress CPS8R (`plane_written`), each region one material, its laminate's
    in-plane stiffness A / t (`plane_stiffness`) written as an anisotropic material in the region's 0 degree axes (out of the plane: no
    coupling to the in-plane strains, and a modulus and shear moduli of its transverse stiffness and in-plane shear, which a layer
    pulled in its plane never strains), one solid section of the region's thickness per orientation group, oriented along its 0 degree
    direction, each support holding the plane's two translations, the loads' nodal forces in the plane, and the print requests."""
    mesh, cols = model.mesh, list(PLANE_COLUMNS[axis])
    written = plane_written(model, axis)
    out = ["*HEADING", "A part's surfaces as a sheet loaded in its plane: written by anisotropy_fea.part_solve (ADR-0169 amendment 5); "
           "units mm, N, MPa",
           f"** {mesh.elements.shape[0]} CPS8R plane-stress elements at {model.element_size_mm:g} mm: the drawing's axes "
           f"{', '.join('xyz'[c] for c in cols)} written as x, y, z, each region one layer of its laminate's in-plane stiffness",
           "*NODE, NSET=NALL"]
    out += [f"{k + 1}, " + ", ".join(_num(v / MM) for v in xyz[cols]) for k, xyz in enumerate(mesh.nodes)]
    out.append("*ELEMENT, TYPE=CPS8R, ELSET=EALL")
    out += [f"{k + 1}, " + ", ".join(str(n + 1) for n in nodes) for k, nodes in enumerate(written.tolist())]
    for k, region in enumerate(setup.regions):
        Q = plane_stiffness(region) / MPA
        # CalculiX's anisotropic order: D1111, D1122, D2222, D1133, D2233, D3333, D1112, D2212, D3312, D1212, D1113, D2213, D3313,
        # D1213, D1313, D1123, D2223, D3323, D1223, D1323, D2323
        D = [Q[0, 0], Q[0, 1], Q[1, 1], 0.0, 0.0, Q[1, 1], Q[0, 2], Q[1, 2], 0.0, Q[2, 2], 0.0, 0.0, 0.0, 0.0, Q[2, 2], 0.0, 0.0, 0.0, 0.0,
             0.0, Q[2, 2]]
        out += [f"** L{k + 1}: region {region.id}'s laminate in its plane, A / t in its 0 degree axes", f"*MATERIAL, NAME=L{k + 1}",
                "*ELASTIC, TYPE=ANISO", ", ".join(_num(v) for v in D[:8]), ", ".join(_num(v) for v in D[8:16]),
                ", ".join(_num(v) for v in D[16:]) + ", 293."]
    for group in model.groups:
        region = setup.regions[group.section]
        fibre, across = fibre_axes(group, 0.0)
        out.append(f"*ELSET, ELSET={group.name}")
        out += _rows(group.members + 1)
        out.append(f"*ORIENTATION, NAME={group.name}_0")
        out.append(", ".join(_num(v) for v in (*fibre[cols], *across[cols])))
        out.append(f"*SOLID SECTION, ELSET={group.name}, MATERIAL=L{group.section + 1}, ORIENTATION={group.name}_0")
        out.append(_num(region.thickness_m / MM))
    owned, holds = held_nodes(model, setup)
    for k, support in enumerate(setup.supports, start=1):
        out.append(f"*NSET, NSET=SUPPORT{k}")
        out += _rows(owned[support.id] + 1)
    out += _plane_held_sets(holds, cols)
    out += ["*STEP", "*STATIC"]
    moved = moved_lines(setup, cols=tuple(cols))
    if moved:
        out += ["*BOUNDARY"] + [f"{name}, {d}, {d}, {_num(value)}" for name, d, value in moved]
    nodal = applied.nodal[:, cols]
    lines = [f"{n + 1}, {d + 1}, {_num(nodal[n, d])}" for n in range(nodal.shape[0]) for d in range(2) if nodal[n, d] != 0.0]
    if lines:
        out += ["*CLOAD"] + lines
    out += ["*NODE PRINT, NSET=NALL", "U"]
    for k in range(1, len(setup.supports) + 1):
        out += [f"*NODE PRINT, NSET=SUPPORT{k}", "RF"]
    out += ["*EL PRINT, ELSET=EALL, GLOBAL=YES", "S", "*END STEP"]
    return "\n".join(out) + "\n"


def _plane_held_sets(holds: dict[int, Hold], cols: list[int]) -> list[str]:
    """The held nodes' sets and *BOUNDARY in the plane deck: each node holds the plane's translations its supports hold, the drawing's
    axes `cols[0]` and `cols[1]` written as CalculiX's x and y (HELD both, as a clamped or pinned edge does; HELD1 or HELD2 one, as a
    simply supported edge along the other does). A hold in an edge's own axes never reaches here: `membrane_axis` sends its part to
    the shells."""
    sets: dict[tuple[int, ...], list[int]] = defaultdict(list)
    for node, hold in sorted(holds.items()):
        if hold.axes is not None:
            raise PartSolveRefused("A sheet loaded in its plane is held only along the drawing's axes")
        written = tuple(k + 1 for k in range(2) if cols[k] + 1 in hold.freedoms)
        if written:
            sets[written].append(node)
    out: list[str] = []
    for written, nodes in sorted(sets.items(), key=lambda item: (-len(item[0]), item[0])):
        name = "HELD" if len(written) == 2 else f"HELD{written[0]}"
        out += [f"*NSET, NSET={name}"] + _rows(np.asarray(nodes) + 1) + ["*BOUNDARY"]
        out += [f"{name}, {first}, {last}" for first, last in runs(written)]
    return out

def material_names(setup: Setup) -> dict[str, str]:
    """A CalculiX material name for each library material the plies use, in the order they first appear."""
    names: dict[str, str] = {}
    for region in setup.regions:
        for ply in region.plies:
            names.setdefault(ply.material, f"M{len(names) + 1}")
    return names


def _plane_points(model: PartModel, element: np.ndarray, point: np.ndarray, stress_global: np.ndarray, axis: int
                  ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The plane deck's printed stress (MPa, its turned axes) under each element's four in-plane points: CalculiX expands a CPS8R
    element into a twenty-node brick through the thickness integrated at two levels, each with the four in-plane points, xi counted
    first; a layer pulled in its plane has one stress at both, and their mean is taken. Answers the element, the in-plane point (0 to
    3) and [sxx, syy, szz, sxy, sxz, syz]."""
    which = (point - 1) % POINTS_IN_PLANE
    keys, slot = np.unique(element * POINTS_IN_PLANE + which, return_inverse=True)
    if (np.bincount(slot) != 2).any():
        raise PartSolveRefused("CalculiX did not print both levels of every point of the sheet")
    mean = np.zeros((keys.size, 6))
    np.add.at(mean, slot, stress_global / 2)
    return keys // POINTS_IN_PLANE, keys % POINTS_IN_PLANE, mean


def plane_faces(model: PartModel, setup: Setup, axis: int, element: np.ndarray, point: np.ndarray, stress_global: np.ndarray
                ) -> tuple[np.ndarray, ...]:
    """Every ply's faces under each in-plane point of a sheet loaded in its plane (ADR-0169 amendment 5), as `ply_faces` answers them:
    the layer's stress there, turned into its region's own axes (x its 0 degree direction), is its strain through the layer's stiffness
    (`plane_stiffness`), the mid-plane strain every ply shares, and each ply's faces' stresses are the engine's from it
    (`response.ply_surface_arrays`, no curvature), in the ply's fibre axes. The points are numbered as the deck wrote the element
    (`plane_written`)."""
    from anisotropy_engine.response import ply_interfaces, ply_surface_arrays

    from .part_setup import engine_plies

    cols = list(PLANE_COLUMNS[axis])
    written = plane_written(model, axis)
    owner, which, mean = _plane_points(model, element, point, stress_global, axis)
    tensor = np.zeros((owner.size, 3, 3))
    tensor[:, 0, 0], tensor[:, 1, 1], tensor[:, 2, 2] = mean[:, 0], mean[:, 1], mean[:, 2]
    tensor[:, 0, 1] = tensor[:, 1, 0] = mean[:, 3]
    tensor[:, 0, 2] = tensor[:, 2, 0] = mean[:, 4]
    tensor[:, 1, 2] = tensor[:, 2, 1] = mean[:, 5]
    tensor *= MPA
    x_axis, y_axis = np.zeros((owner.size, 3)), np.zeros((owner.size, 3))
    for k, group in enumerate(model.groups):
        chosen = model.group_of[owner] == k
        if chosen.any():
            fibre, across = fibre_axes(group, 0.0)
            x_axis[chosen], y_axis[chosen] = fibre[cols], across[cols]
    in_axes = np.stack([np.einsum("ki,kij,kj->k", x_axis, tensor, x_axis), np.einsum("ki,kij,kj->k", y_axis, tensor, y_axis),
                        np.einsum("ki,kij,kj->k", x_axis, tensor, y_axis)], axis=1)
    g = 1 / math.sqrt(3)
    shapes = np.array([serendipity(xi, eta)[0] for xi, eta in ((-g, -g), (g, -g), (-g, g), (g, g))])
    middle = np.einsum("ka,kai->ki", shapes[which], model.mesh.nodes[written[owner]])
    parts = []
    for k, region in enumerate(setup.regions):
        chosen = np.nonzero(model.region_of[owner] == k)[0]
        if not chosen.size:
            continue
        plies = engine_plies([(p.lamina, p.angle_deg, p.thickness_m / MM) for p in region.plies])
        strain = in_axes[chosen] @ np.linalg.inv(plane_stiffness(region)).T
        _, _, _, stress_12 = ply_surface_arrays(plies, strain, np.zeros_like(strain))  # (points, plies, 2, 3), side B's ply first
        z = np.asarray(ply_interfaces(plies), dtype=float)
        count = len(plies)
        rows, engine_ply, face = np.meshgrid(chosen, np.arange(count), np.arange(2), indexing="ij")
        rows, engine_ply, face = rows.ravel(), engine_ply.ravel(), face.ravel()
        height = z[engine_ply + face]
        parts.append((owner[rows], count - 1 - engine_ply, middle[rows] + height[:, None] * model.normals[owner[rows]], height,
                      stress_12.reshape(-1, 3), which[rows]))
    return tuple(np.concatenate([part[n] for part in parts]) for n in range(6))


def plane_node_forces(model: PartModel, setup: Setup, axis: int, held: np.ndarray, element: np.ndarray, point: np.ndarray,
                      stress_global: np.ndarray) -> dict[int, tuple[np.ndarray, np.ndarray, float]]:
    """For each held node of a sheet loaded in its plane, as `expanded_node_forces` answers: the forces its elements put on it from
    their printed stresses (N, in the drawing's axes), no couple, and the sum of their sizes. Each element is its layer of thickness
    t, integrated at its four in-plane points: f_a = t sum over the points of the in-plane stress times the gradient of N_a, times the
    point's Jacobian, in the plane deck's turned axes (`PLANE_COLUMNS`), as CalculiX's own reactions are worked."""
    cols = list(PLANE_COLUMNS[axis])
    written = plane_written(model, axis)
    owner, which, mean = _plane_points(model, element, point, stress_global, axis)
    plane_nodes = model.mesh.nodes[:, cols][:, :2]
    g = 1 / math.sqrt(3)
    derivatives = [np.vstack(serendipity(xi, eta)[1:]) for xi, eta in ((-g, -g), (g, -g), (-g, g), (g, g))]  # (2, 8) each
    held_set = set(held.tolist())
    touching = np.isin(written, held).any(axis=1)
    sums, sizes = defaultdict(lambda: np.zeros(3)), defaultdict(float)
    for row in np.nonzero(touching[owner])[0].tolist():
        e, w = int(owner[row]), int(which[row])
        t = setup.regions[model.region_of[e]].thickness_m
        X = plane_nodes[written[e]]  # (8, 2)
        J = derivatives[w] @ X  # d(x, y)/d(xi, eta)
        gradient = np.linalg.solve(J, derivatives[w])  # (2, 8): dN/dx, dN/dy
        s = mean[row] * MPA
        sigma = np.array([[s[0], s[3]], [s[3], s[1]]])
        force = (gradient.T @ sigma) * t * np.linalg.det(J)  # (8, 2)
        for a, node in enumerate(written[e].tolist()):
            if node in held_set:
                turned = np.zeros(3)
                turned[cols[:2]] = force[a]
                sums[node] += turned
                sizes[node] += float(np.abs(force[a]).sum())
    return {n: (sums[n], np.zeros(3), sizes[n]) for n in held_set}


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
    place += (height + offsets_of(model, setup, element_f))[:, None] * model.normals[element_f]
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


# The bilinear fit through an element's four in-plane points (xi counted first), taken to its four corners (S8R order): the point at
# (s, t) of +-1/sqrt(3) weighs (1 + s xi/g)(1 + t eta/g)/4 at a corner (xi, eta) of +-1, g = 1/sqrt(3) (`hole_edge_faces`).
_POINTS_ST = ((-1, -1), (1, -1), (-1, 1), (1, 1))
TO_CORNERS = np.array([[(1 + s * xi * math.sqrt(3)) * (1 + t * eta * math.sqrt(3)) / 4 for s, t in _POINTS_ST]
                       for xi, eta in ((-1, -1), (1, -1), (1, 1), (-1, 1))])


def hole_edge_faces(model: PartModel, element: np.ndarray, ply: np.ndarray, height: np.ndarray, local: np.ndarray, which: np.ndarray,
                    corners_of: np.ndarray | None = None, acted: np.ndarray | None = None,
                    offsets: np.ndarray | None = None) -> tuple[np.ndarray, ...]:
    """Every ply face's stress at the corners of an element that lie on a hole (ADR-0169 amendment 5), from the faces under its four
    in-plane points (`ply_faces`, `plane_faces`): the bilinear fit through the face's stress at the four points, taken to the corner,
    and the two elements' values at a corner they share averaged, as a solver's nodal stress is. The stress beside a hole peaks at its
    edge and falls fast away from it, and the points lie a fifth of an element inside (at 1/sqrt(3) of the half-length from the
    middle): an open hole's peak read there at 64 elements round it is about 4 % low, and at its edge within a few tenths of a percent
    (fea/tests/test_part_solve.py). Only a hole's free corners are
    read so: an element with a node a support holds or a load acts on (`acted`, the nodes' indices) is not, since at a support's corner
    or a load's point the stress grows as the mesh is refined (ADR-0066). `corners_of` are the elements' corners in the order the deck
    wrote them, which numbers the points (the mesh's own when not given). Answers, a row per face and corner: the element, the ply,
    where the face's corner lies (m), its height (m), [sigma1, sigma2, tau12] in the ply's fibre axes (Pa), and the hole's id."""
    hole_at = np.full(model.mesh.nodes.shape[0], -1, dtype=np.int64)
    for k, hole in enumerate(model.holes):
        hole_at[hole["nodes"]] = k
    on = hole_at >= 0
    corners = model.mesh.elements[:, :4] if corners_of is None else corners_of
    near = np.zeros(model.mesh.elements.shape[0], dtype=bool)
    if acted is not None and len(acted):
        touched = np.zeros(model.mesh.nodes.shape[0], dtype=bool)
        touched[np.asarray(acted, dtype=np.int64)] = True
        near = touched[model.mesh.elements].any(axis=1)
    rows = np.nonzero((on[corners].any(axis=1) & ~near)[element])[0]
    if not rows.size:
        return (np.zeros(0, dtype=np.int64), np.zeros(0, dtype=np.int64), np.zeros((0, 3)), np.zeros(0), np.zeros((0, 3)),
                np.zeros(0, dtype=object))
    groups = rows[np.lexsort((which[rows], height[rows], ply[rows], element[rows]))].reshape(-1, POINTS_IN_PLANE)
    if (which[groups] != np.arange(POINTS_IN_PLANE)).any() or (element[groups] != element[groups[:, :1]]).any():
        raise PartSolveRefused("CalculiX did not print every in-plane point of the elements at a hole")
    at = np.einsum("cp,kpi->kci", TO_CORNERS, local[groups])  # (faces, corners, 3)
    owner = element[groups[:, 0]]
    node = corners[owner]
    face, corner = np.nonzero(on[node])
    e, n = owner[face], node[face, corner]
    # one value a node, ply and face: the mean of the elements' that meet there
    _, first, inverse = np.unique(np.column_stack([n, ply[groups[face, 0]], height[groups[face, 0]]]), axis=0, return_index=True,
                                  return_inverse=True)
    inverse = inverse.ravel()
    stress = np.zeros((len(first), 3))
    np.add.at(stress, inverse, at[face, corner])
    stress /= np.bincount(inverse, minlength=len(first))[:, None]
    face, e, n = face[first], e[first], n[first]
    shift = 0.0 if offsets is None else offsets[e]  # each element's stack's middle off its drawn surface (ADR-0169 amendment 15)
    place = model.mesh.nodes[n] + (height[groups[face, 0]] + shift)[:, None] * model.normals[e]
    names = np.array([hole["hole"] for hole in model.holes], dtype=object)
    return e, ply[groups[face, 0]], place, height[groups[face, 0]], stress, names[hole_at[n]]


def _ratios(model: PartModel, setup: Setup, element: np.ndarray, ply: np.ndarray, local: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Each face's strength ratio, material by material, and its material's key."""
    ratio = np.full(len(element), np.inf)
    material_of = np.empty(len(element), dtype=object)
    for k, region in enumerate(setup.regions):
        chosen = model.region_of[element] == k
        material_of[chosen] = np.array([region.plies[p].material for p in ply[chosen]], dtype=object)
    for key, lamina in {p.material: p.lamina for region in setup.regions for p in region.plies}.items():
        chosen = material_of == key
        if chosen.any() and lamina.strengths is not None:  # a ply with no strengths has no ratio (ADR-0169 amendment 4)
            ratio[chosen], _ = scaled_strength_ratios(setup.criterion, lamina, local[chosen], setup.f12_star, with_modes=False)
    return ratio, material_of


def read_answer(model: PartModel, setup: Setup, applied: Applied, dat: str, part_map: dict, probes: dict[str, Placed] | None = None,
                plane: bool = True) -> tuple[dict, np.ndarray, Points]:
    """The part-result from CalculiX's printed answer (see the module), every node's displacement (m) and every ply face. Each probe's
    displacement is its element's nodal displacements times the shape functions at its place (`probes`, or `probe_places` when not
    given). A sheet loaded in its plane (`membrane_axis`) is read from its plane deck (`write_plane_deck`): its plies' faces by laminate
    theory from the layer's strain (`plane_faces`), its supports' reactions from its elements' forces (`plane_node_forces`), unless
    `plane` is False, as `write_deck` wrote it."""
    mesh = model.mesh
    axis = membrane_axis(model, setup) if plane else None
    printed = parse_dat(dat)
    moved = printed.displacements("NALL")
    u = np.zeros(mesh.nodes.shape)
    u[moved.ids[:, 0] - 1] = moved.values[:, :3] * MM
    if axis is not None:  # back from the plane deck's axes
        turned, u = u, np.zeros(mesh.nodes.shape)
        u[:, list(PLANE_COLUMNS[axis])] = turned
    size = float(np.linalg.norm(mesh.nodes.max(axis=0) - mesh.nodes.min(axis=0)))
    if not np.isfinite(u).all() or np.abs(u).max() > 1e3 * size:
        raise PartSolveRefused("The part moves without bound under the loads: the supports leave it free to move one way or turn about an "
                               "edge, so add a support or clamp one")
    stresses = printed.stresses("EALL")
    printed_element, printed_point = stresses.ids[:, 0] - 1, stresses.ids[:, 1]
    if axis is None:
        element, ply, places, heights, local, under = ply_faces(model, setup, printed_element, printed_point, stresses.values[:, :6])
        corners_of = mesh.elements[:, :4]
    else:
        element, ply, places, heights, local, under = plane_faces(model, setup, axis, printed_element, printed_point,
                                                                  stresses.values[:, :6])
        corners_of = plane_written(model, axis)[:, :4]

    ratio, material_of = _ratios(model, setup, element, ply, local)
    # The stress at a hole's edge, taken there from the points beside it, read with them (ADR-0169 amendment 5).
    is_held = np.zeros(mesh.nodes.shape[0], dtype=bool)
    is_held[list(held_nodes(model, setup)[1])] = True
    acted = np.nonzero(is_held | (np.abs(applied.nodal).sum(axis=1) > 0))[0]  # held or loaded nodes
    e_element, e_ply, e_places, e_heights, e_local, e_hole = hole_edge_faces(model, element, ply, heights, local, under, corners_of, acted,
                                                                                offsets_of(model, setup, np.arange(model.mesh.elements.shape[0])))
    e_ratio, e_material = _ratios(model, setup, e_element, e_ply, e_local)
    laminae = {p.material: p.lamina for region in setup.regions for p in region.plies}
    engine_criterion = setup.criterion
    cored = {p.material for region in setup.regions for p in region.plies if p.core}  # rated by their shear (ADR-0169 am. 14)
    unrated = sorted({key for key, lamina in laminae.items() if lamina.strengths is None and key not in cored and (material_of == key).any()})
    walls_out = []
    for wall in part_map["walls"]:
        region = setup.regions[model.region_of[np.nonzero(model.wall_of == wall["id"])[0][0]]]
        entry = {"id": wall["id"], "name": wall.get("name"), "lowest_strength_ratio": None, "ply": None, "angle_degrees": None,
                 "at_mm": None, "criterion": setup.criterion, "mode": None, "region": region.id}
        lowest = None
        for rows_ratio, rows_element, rows_ply, rows_place, rows_local, rows_material, rows_hole in (
                (ratio, element, ply, places, local, material_of, None), (e_ratio, e_element, e_ply, e_places, e_local, e_material, e_hole)):
            chosen = np.nonzero(model.wall_of[rows_element] == wall["id"])[0]
            finite = chosen[np.isfinite(rows_ratio[chosen])]
            if finite.size:
                k = int(finite[np.argmin(rows_ratio[finite])])
                if lowest is None or rows_ratio[k] < lowest[0]:
                    lowest = (rows_ratio[k], rows_ply[k], rows_place[k], rows_local[k:k + 1], rows_material[k],
                              None if rows_hole is None else str(rows_hole[k]))
        if lowest is not None:
            value, k_ply, place, k_local, k_material, hole = lowest
            _, modes = scaled_strength_ratios(engine_criterion, laminae[k_material], k_local, setup.f12_star)
            entry.update({"lowest_strength_ratio": _round(value), "ply": int(k_ply) + 1,
                          "angle_degrees": region.plies[int(k_ply)].angle_deg, "at_mm": _mm_point(place), "mode": modes[0]})
            if hole is not None:
                entry["at_hole_edge"] = hole
        walls_out.append(entry)

    # The largest displacement and the wall it is on.
    size_u = np.linalg.norm(u, axis=1)
    worst = int(np.argmax(size_u))
    first = int(np.nonzero((mesh.elements == worst).any(axis=1))[0][0])

    if axis is None:
        supports_out, checks = support_reactions(model, setup, applied, printed, printed_element, printed_point, stresses.values[:, :6])
    else:
        owned = list(held_nodes(model, setup)[0].values())  # none where the part is held only as a whole (ADR-0169 amendment 17)
        held = np.concatenate(owned) if owned else np.empty(0, dtype=np.int64)
        forces = plane_node_forces(model, setup, axis, held, printed_element, printed_point, stresses.values[:, :6])
        supports_out, checks = support_reactions(model, setup, applied, printed, printed_element, printed_point, stresses.values[:, :6],
                                                 forces, list(PLANE_COLUMNS[axis]))
    wall_hot_spots(model, setup, Points(element, ply, places, heights, local, ratio, under), walls_out)
    wall_stresses(model, setup, part_map, [(Points(element, ply, places, heights, local, ratio, under), None),
                                           (Points(e_element, e_ply, e_places, e_heights, e_local, e_ratio,
                                                   np.zeros(e_element.size, dtype=np.int64)), e_hole)], walls_out)
    checks.append(small_features(model, part_map, walls_out))
    stated = held_nodes(model, setup, whole=False)
    whole = held_check(model, setup, stated[1], set_moves(setup, stated[0]))  # held as a whole, and where (ADR-0169 am. 10, 20)
    if whole is not None:
        checks.append(whole)
    if axis is not None:
        checks.append(plane_check(u, axis))
    peaks = hole_peaks(model, setup, walls_out)
    if peaks is not None:
        checks.append(peaks)
    probed = probe_places(model, setup) if probes is None else probes
    read = Points(element, ply, places, heights, local, ratio, under)
    nodes = mesh.elements.shape[0]
    answer = {
        "schema": SCHEMA,
        "state": "solved",
        "mesh": {"elements": int(nodes), "nodes": int(mesh.nodes.shape[0]), "element_size_mm": model.element_size_mm,
                 "element": "S8R" if axis is None else "CPS8R",
                 "element_size_from": "the request" if model.size_rule is None else model.size_rule, "digest": mesh_digest(mesh),
                 **refined_mesh(model),
                 "quality": mesh_quality(mesh.nodes / MM, mesh.elements, model.wall_of, {w["id"]: w["at_mm"] for w in walls_out})},
        "displacement": {"largest_mm": _round(size_u[worst] / MM), "at_mm": _mm_point(mesh.nodes[worst]), "wall": str(model.wall_of[first]),
                         "vector_mm": _mm_point(u[worst]), "out_of_plane": out_of_plane_most(mesh.nodes, mesh.elements, u, model.wall_of)},
        "walls": walls_out,
        **bonds_answer(model),
        "first_ply_failure": first_ply_failure(setup, walls_out),
        "strength_ratios_missing": None if not unrated else
            f"{_and(unrated)} {'states' if len(unrated) == 1 else 'state'} no strengths, so {'its plies have' if len(unrated) == 1 else 'their plies have'} "
            "no strength ratio",
        "edge_plies": edge_plies(model, setup, part_map) if axis is None else None,
        "supports": supports_out,
        "loads": [{"id": load_id, "force_N": [_round(v) for v in force], **_where(applied.points.get(load_id)),
                   **({"moment_N_mm": [_round(v / MM) for v in applied.moments[load_id]]} if load_id in applied.moments else {})}
                  for load_id, force in applied.by_load.items()],
        "probes": [{"id": probe.id, "name": probe.name, "wall": probe.wall, **_where(probed[probe.id]),
                    "displacement_mm": _mm_point(probed[probe.id].shape @ u[mesh.elements[probed[probe.id].element]]),
                    **probe_reading(model, setup, read, probed[probe.id], probe.heights)}
                   for probe in setup.probes],
        **({"paths": [path_reading(model, setup, read, path, placed, lambda at: at.shape @ u[mesh.elements[at.element]])
                      for path, placed in zip(setup.paths, path_places(model, setup).values(), strict=True)]} if setup.paths else {}),
        "checks": checks,
    }
    return answer, u, read


PATH_POINTS = 21  # the points read along a path that states none (part_setup.PATH_POINTS)
HOT_SPOTS = 5  # a wall's lowest strength ratios named, each a place of its own (ADR-0198 amendment 4)
HOT_SPOT_APART = 3.0  # element sizes between two of them: nearer, they are one place
RATIO_BANDS = (1.0, 1.5, 2.0, 3.0)  # the ratios a wall's area is measured below: 1 fails, the others are common design margins
OF_LOWEST = (1.1, 1.5, 2.0)  # and the multiples of its lowest it is measured within: a small share is a local peak, a large one broad


def wall_hot_spots(model: PartModel, setup: Setup, points: Points, walls_out: list[dict]) -> None:
    """Each wall's places of low strength ratio and how much of it is highly stressed (ADR-0198 amendment 4), what an analyst reads off
    a contour plot: `hot_spots`, the wall's lowest ratio (as `walls_out` has it, a hole's edge included) and then the lowest of its
    elements' own lowest ratios (every ply face under its four points) that lie `HOT_SPOT_APART` element sizes or more from every
    place already named, up to `HOT_SPOTS`, each with its ply, angle, mode and place; and `ratio_area`, the wall's area and the share
    of it whose elements' lowest ratio is below each of `RATIO_BANDS` and within each of `OF_LOWEST` times the wall's lowest. An
    element's area is its corners' quadrilateral's, half the cross product of its diagonals. Added to each entry of `walls_out`."""
    mesh = model.mesh
    corners = mesh.nodes[mesh.elements[:, :4]]
    area = 0.5 * np.linalg.norm(np.cross(corners[:, 2] - corners[:, 0], corners[:, 3] - corners[:, 1]), axis=1)
    rows = np.flatnonzero(np.isfinite(points.ratio))
    rows = rows[np.lexsort((points.ratio[rows], points.element[rows]))]
    first = rows[np.r_[True, points.element[rows][1:] != points.element[rows][:-1]]] if rows.size else rows  # each element's lowest row
    lowest_row = np.full(mesh.elements.shape[0], -1)
    lowest_row[points.element[first]] = first
    apart = HOT_SPOT_APART * model.element_size_mm * MM
    for entry in walls_out:
        elements = np.flatnonzero(model.wall_of == entry["id"])
        wall_area = float(area[elements].sum())
        rated = elements[lowest_row[elements] >= 0]
        element_lowest = np.full(elements.size, np.inf)
        element_lowest[lowest_row[elements] >= 0] = points.ratio[lowest_row[rated]]
        spots, taken = [], []
        if entry.get("lowest_strength_ratio") is not None:
            spots.append({key: entry[key] for key in ("lowest_strength_ratio", "ply", "angle_degrees", "mode", "at_mm")}
                         | ({"at_hole_edge": entry["at_hole_edge"]} if "at_hole_edge" in entry else {}))
            taken.append(np.asarray(entry["at_mm"]) * MM)
            region_of = setup.regions
            for row in lowest_row[rated][np.argsort(points.ratio[lowest_row[rated]], kind="stable")]:
                if len(spots) >= HOT_SPOTS:
                    break
                place = points.place[row]
                if min(float(np.linalg.norm(place - other)) for other in taken) < apart:
                    continue
                region = region_of[int(model.region_of[points.element[row]])]
                ply = region.plies[int(points.ply[row])]
                _, modes = scaled_strength_ratios(setup.criterion, ply.lamina, points.stress_12[row:row + 1], setup.f12_star)
                spots.append({"lowest_strength_ratio": _round(points.ratio[row]), "ply": int(points.ply[row]) + 1,
                              "angle_degrees": ply.angle_deg, "mode": modes[0], "at_mm": _mm_point(place)})
                taken.append(place)
        lowest = entry.get("lowest_strength_ratio")
        areas = area[elements] / wall_area if wall_area > 0 else np.zeros(elements.size)
        entry["hot_spots"] = spots
        entry["ratio_area"] = {
            "wall_area_mm2": round(wall_area / MM**2, 3) + 0.0,
            "below": [{"ratio": band, "share": _share(areas, element_lowest < band)} for band in RATIO_BANDS],
            "within_of_lowest": [] if lowest is None else
                [{"times": times, "ratio": _round(times * lowest), "share": _share(areas, element_lowest <= times * lowest)} for times in OF_LOWEST],
            "read_from": "each element's lowest ratio over every ply face under its four in-plane points, its area its corners'"}


LARGEST_STRESSES = (("sigma1_tension", 0, 1), ("sigma1_compression", 0, -1), ("sigma2_tension", 1, 1), ("sigma2_compression", 1, -1),
                    ("tau12", 2, 0))  # (name, component of [sigma1, sigma2, tau12], sign: 1 the largest above zero, -1 below, 0 by size)
SINGULAR_REACH = 1.5  # element sizes: a face this near a point force, a held edge's end or a joint at an angle has no finite value
# (the standing's NEAR_ELEMENTS, part_standing)
CORNER_JOINS = ("corner", "tee", "crossing")  # the map's joins at an angle (part_standing.CORNER_JOINS)
ZERO_SHARE = 1e-6  # a stress under this share of the wall's largest is the solve's rounding, not a stress: a key has none
CRITERION_WORDS = {"max_stress": "maximum stress", "max_strain": "maximum strain", "tsai_hill": "Tsai-Hill", "tsai_wu": "Tsai-Wu"}


def singular_places(model: PartModel, setup: Setup, part_map: dict) -> tuple[np.ndarray, list[str]]:
    """Where a ply's stress has no finite value in the model (ADR-0198 amendment 3), as the standing finds them (`part_standing`'s
    singular point): each point force's point, each end of the held edges (the edges of every support taken together, so two held
    edges that meet at a corner end nowhere there; a symmetry plane's own ends are none), each node of a joint where walls meet at
    an angle, and each node where a bond ends (ADR-0204: a tied node of the bonded wall's outline or beside one of its nodes left
    free; a rigid tie passes the load across there in a peak an adhesive's give would spread). Answers their places (m) and what each is."""
    mesh = model.mesh
    places, names = [], []
    for load in setup.loads:
        if load.kind == "point force" and load.at_m is not None:
            places.append(np.asarray(load.at_m, dtype=float))
            names.append(f"the point force {load.id}")
    segments = [(support, model.edge_lines[pair]) for support in setup.supports for pair in support.on
                if pair in model.edge_lines and pair[1] not in model.areas]
    if segments:
        ends = np.concatenate([np.concatenate([lines[:, 0], lines[:, -1]]) for _, lines in segments])
        node, count = np.unique(ends, return_counts=True)
        for end in node[count == 1].tolist():
            owner = next(support for support, lines in segments if end in lines[:, 0] or end in lines[:, -1])
            if owner.holds == "symmetry":  # a symmetry plane cuts the part and holds nothing a real part is held by
                continue
            places.append(mesh.nodes[end])
            names.append(f"an end of support {owner.id}'s edges")
    corners = mesh.elements[:, :4]
    if model.areas:  # a corner of a held piece of a wall's area inside the part: a node of one of its elements and of others beside it
        count = np.bincount(corners.ravel(), minlength=mesh.nodes.shape[0])
        for support in setup.supports:
            for _, ident in support.on:
                if ident not in model.areas or support.holds == "symmetry":
                    continue
                own = corners[model.areas[ident]].ravel()
                node, times = np.unique(own, return_counts=True)
                for end in node[(times == 1) & (count[node] > 1)].tolist():
                    places.append(mesh.nodes[end])
                    names.append(f"a corner of support {support.id}'s area")
    for join in part_map.get("wall_joins") or []:
        if join.get("is") not in CORNER_JOINS:
            continue
        a, b = join.get("wall"), join.get("with")
        shared = np.intersect1d(corners[model.wall_of == a], corners[model.wall_of == b])
        places.extend(mesh.nodes[shared])
        names.extend([f"the joint where {a} meets {b}"] * shared.size)
    tied = np.zeros(mesh.nodes.shape[0], dtype=bool)
    tied[[tie.node for tie in model.ties]] = True
    for connection in setup.connections:  # the tied nodes on the bonded wall's outline or beside a node left free
        if connection.adhesive is not None:  # an adhesive's give spreads the load over a length (ADR-0204 amendment 1): no peak
            continue
        own = corners[model.wall_of == connection.on]
        sides = np.sort(np.stack([own, np.roll(own, -1, axis=1)], axis=2).reshape(-1, 2), axis=1)
        unique, count = np.unique(sides, axis=0, return_counts=True)
        end = np.zeros(mesh.nodes.shape[0], dtype=bool)
        end[np.unique(unique[count == 1])] = True
        end[own[~tied[own].all(axis=1)].ravel()] = True
        ends = np.flatnonzero(end & tied)
        places.extend(mesh.nodes[ends])
        names.extend([f"an end of {connection.on}'s bond {connection.id}"] * ends.size)
    return (np.asarray(places, dtype=float).reshape(-1, 3), names)


def _toward(points: Points) -> np.ndarray:
    """Each face's side within its ply: True toward side A (the higher of the ply's two faces along the normal out of side A), from
    the mean height of the rows of its element and ply, which hold both faces alike."""
    if not points.element.size:
        return np.zeros(0, dtype=bool)
    key = points.element.astype(np.int64) * 10_000 + points.ply.astype(np.int64)
    _, group = np.unique(key, return_inverse=True)
    group = group.ravel()
    middle = np.bincount(group, weights=points.height) / np.bincount(group)
    return points.height > middle[group]


def wall_stresses(model: PartModel, setup: Setup, part_map: dict, read: list[tuple[Points, np.ndarray | None]],
                  walls_out: list[dict]) -> None:
    """Each wall's largest ply stresses and the ply face at its lowest strength ratio (ADR-0198 amendment 3), what an analyst reads off
    an envelope plot of S11, S22 and S12 and a probe at the critical point: `largest_stress`, the largest tension and compression along
    and across the fibres and the largest in-plane shear by size (its sign kept), each with its value (MPa), ply, angle, face, place, the
    hole whose edge it is read at, and whether the value is known: a face within `SINGULAR_REACH` element sizes of a singular place
    (`singular_places`) has none, the number being the mesh's, so `value_known` is false and `why` says what to read instead; a key is
    None where no face of the wall has a stress of that sign above `ZERO_SHARE` of the wall's largest. And `lowest_face`, the face at
    the wall's lowest ratio: its ply, angle, face, height, [sigma1, sigma2, tau12] (MPa), ratio, mode and whether its value is known.
    `read` holds every face read on the part, each with the hole its row is read at (None for faces inside the elements), the faces at
    holes' and free edges' among them. Added to each entry."""
    places, names = singular_places(model, setup, part_map)
    reach = SINGULAR_REACH * model.element_size_mm * MM
    toward = [_toward(points) for points, _ in read]
    walls_largest = {}
    for points, _ in read:
        for wall, size in zip(model.wall_of[points.element].tolist(), np.abs(points.stress_12).max(axis=1).tolist(), strict=True):
            walls_largest[wall] = max(walls_largest.get(wall, 0.0), size)

    def face_of(j: int, k: int) -> str:
        return "toward side A" if toward[j][k] else "toward side B"

    def known(place: np.ndarray) -> dict:
        if places.size:
            distance = np.linalg.norm(places - place, axis=1)
            near = int(np.argmin(distance))
            if distance[near] <= reach:
                return {"value_known": False,
                        "why": (f"it lies at {names[near]}, where a ply's stress has no finite value in this model: the number grows as "
                                "the mesh is refined there; read a probe a short distance off, or give the real radius or bearing area")}
        return {"value_known": True}

    for entry in walls_out:
        region = setup.regions[int(model.region_of[np.flatnonzero(model.wall_of == entry["id"])[0]])]
        mine = [np.flatnonzero(model.wall_of[points.element] == entry["id"]) for points, _ in read]
        largest = {}
        for name, component, sign in LARGEST_STRESSES:
            best = None  # (size, source, row)
            for j, (points, _) in enumerate(read):
                rows = mine[j]
                if not rows.size:
                    continue
                values = points.stress_12[rows, component] * (sign if sign else 1.0)
                size = values if sign else np.abs(values)
                k = int(np.argmax(size))
                if size[k] > ZERO_SHARE * walls_largest[entry["id"]] and (best is None or size[k] > best[0]):
                    best = (float(size[k]), j, int(rows[k]))
            if best is None:
                largest[name] = None
                continue
            _, j, k = best
            points, hole = read[j]
            ply = int(points.ply[k])
            out = {"MPa": _round(points.stress_12[k, component] / MPA), "ply": ply + 1, "angle_degrees": region.plies[ply].angle_deg,
                   "face": face_of(j, k), "at_mm": _mm_point(points.place[k]),
                   "at_hole_edge": None if hole is None or hole[k] is None else str(hole[k]), **known(points.place[k])}
            largest[name] = out
        entry["largest_stress"] = largest
        lowest = None  # (ratio, source, row)
        for j, (points, _) in enumerate(read):
            rows = mine[j][np.isfinite(points.ratio[mine[j]])]
            if rows.size:
                k = int(rows[np.argmin(points.ratio[rows])])
                if lowest is None or points.ratio[k] < lowest[0]:
                    lowest = (float(points.ratio[k]), j, k)
        if lowest is None:
            entry["lowest_face"] = None
            continue
        value, j, k = lowest
        points = read[j][0]
        ply = region.plies[int(points.ply[k])]
        _, modes = scaled_strength_ratios(setup.criterion, ply.lamina, points.stress_12[k:k + 1], setup.f12_star)
        entry["lowest_face"] = {"ply": int(points.ply[k]) + 1, "angle_degrees": ply.angle_deg, "face": face_of(j, k),
                                "height_mm": round(float(points.height[k]) / MM, 6) + 0.0,
                                "stress_MPa": [_round(v / MPA) for v in points.stress_12[k]], "strength_ratio": _round(value),
                                "mode": modes[0], **known(points.place[k])}


# CalculiX's composite shell is expanded into one brick through the thickness, whose transverse shear adds the layers' stiffness side by
# side: a stiff face beside a soft core then carries the shear the core should, and a soft-cored sandwich reads hundreds of times too
# stiff (ADR-0169 amendment 14). Our shell takes the plies' shear in series through the thickness, and solid plies model each layer.
CORE_SHELL_REFUSED = ("A layup with a sandwich core is solved on our shell or as solid plies, not on a shell made of one brick through "
                      "its thickness, which adds the layers' shear side by side: the core's shear would read far too stiff")
# CalculiX's expanded shell takes an OFFSET for its bricks, but spreads a force on a shell node over the brick's nodes through the
# thickness, so a pull on the edge of a wall drawn at its face acts at the plies' middle: measured, a strip drawn at side A and pulled
# at its tip does not bend there, where it bends as the beam on our shell (ADR-0169 amendment 15).
OFFSET_SHELL_REFUSED = ("A region drawn off its stack's middle is solved on our shell or as solid plies, not on a shell made of one brick "
                        "through its thickness, which puts a force on the drawn surface at the plies' middle")
CORE_HEIGHTS = (0.0, 0.25, 0.5, 0.75, 1.0)


def offsets_of(model: PartModel, setup: Setup, element: np.ndarray) -> np.ndarray:
    """Each element's offset (m): where its stack's middle lies from the drawn surface along the normal out of side A (ADR-0169
    amendment 15), 0 for a region drawn at its middle. A ply face's place is the drawn surface's point plus its height from the
    middle plus this, along the normal."""
    return np.array([region.offset_m for region in setup.regions])[model.region_of[np.asarray(element, dtype=np.int64)]]  # where in a core layer its transverse shear is read, from its face toward side B (0) up


def has_core(setup: Setup) -> bool:
    """Whether a region's stack holds a sandwich core layer (ADR-0169 amendment 14)."""
    return any(ply.core for region in setup.regions for ply in region.plies)


def away_from_supports(model: PartModel, setup: Setup) -> np.ndarray:
    """Each element's whether it touches no node a support holds: where a shell's answer is read away from a held edge's boundary
    layer (`core_shear_answer`'s `largest_away`)."""
    held = np.zeros(model.mesh.nodes.shape[0], dtype=bool)
    held[np.array(sorted(held_nodes(model, setup, whole=False)[1]), dtype=np.int64)] = True
    return ~held[model.mesh.elements].any(axis=1)


def core_shear_answer(model: PartModel, setup: Setup, part_map: dict, read: dict[str, tuple]) -> list[dict]:
    """Each wall with a core layer, its core's largest transverse shear (ADR-0169 amendment 14): the resultant sqrt(tau_xz^2 +
    tau_yz^2) through the core, where it is (`read`: each wall's resultant in Pa, its core ply counted from side A from 0, and its place
    in metres, then the same away from the supports or None), and its strength ratio, the core's shear strength over it, where the core
    states one; and `largest_away`, the same read only on elements that touch no held node (and lie beside no point where the model's
    stress has no single value), so a peak in a held edge's boundary layer is told from the core's shear along the wall."""
    out = []
    for wall in part_map["walls"]:
        region = setup.regions[int(model.region_of[np.flatnonzero(model.wall_of == wall["id"])[0]])]
        if not any(ply.core for ply in region.plies) or wall["id"] not in read:
            continue
        resultant, k, at, away = read[wall["id"]]
        ply = region.plies[k]

        def ratio_of(value: float, ply=ply) -> float | None:
            return None if ply.core_strength_Pa is None or not value > 0 else _round(ply.core_strength_Pa / value)

        far = None
        if away is not None:
            far_resultant, far_k, far_at = away
            far = {"largest_shear_MPa": _round(far_resultant / MPA), "ply": far_k + 1, "at_mm": _mm_point(far_at),
                   "strength_ratio": ratio_of(far_resultant)}
        out.append({"wall": wall["id"], "region": region.id, "ply": k + 1, "core": ply.material,
                    "largest_shear_MPa": _round(resultant / MPA), "at_mm": _mm_point(at),
                    "shear_strength_MPa": None if ply.core_strength_Pa is None else _round(ply.core_strength_Pa / MPA),
                    "strength_ratio": ratio_of(resultant), "largest_away": far,
                    **({} if ply.core_strength_Pa is not None else {"why": f"{ply.material} states no shear strength, so its shear has no ratio"})})
    return out


def lowest_core_ratio(answer: dict) -> float | None:
    """The lowest strength ratio of the cores' shear in a part-result (`core_shear_answer`), None where none has one."""
    ratios = [row["strength_ratio"] for row in answer.get("core_shear") or [] if row.get("strength_ratio") is not None]
    return min(ratios) if ratios else None


def first_ply_failure(setup: Setup, walls_out: list[dict]) -> dict | None:
    """The loads at which the part's first ply fails (ADR-0198 amendment 3): every load, and every support's movement, times the part's
    lowest strength ratio R, the factor they may all be multiplied by before the criterion is reached somewhere. A linear static answer
    scales with its loads, so this is the load an analyst finds by raising them together until the lowest ratio is 1. The first ply to
    fail is the onset of damage, not the part's failure; where the lowest ratio lies at a singular point its value, and so these
    loads, are the mesh's (`value_known` false, as its `lowest_face` says). None where no wall has a ratio, or the answer is not a
    static one."""
    rated = [w for w in walls_out if w.get("lowest_strength_ratio") is not None]
    if setup.analysis != "static" or not rated:
        return None
    wall = min(rated, key=lambda w: w["lowest_strength_ratio"])
    ratio = wall["lowest_strength_ratio"]
    face = wall.get("lowest_face") or {}
    loads = []
    for load in setup.loads:
        row = {"id": load.id, "is": load.kind}
        if load.force_N is not None:
            row["force_N"] = [_round(v * ratio) for v in load.force_N]
        if load.pressure_Pa is not None:
            row["pressure_kPa"] = _round(load.pressure_Pa / KPA * ratio)
        if load.acceleration is not None:
            row["acceleration_m_s2"] = [_round(v * ratio) for v in load.acceleration]
        if load.moment_Nm is not None:
            row["moment_N_mm"] = [_round(v / MM * ratio) for v in load.moment_Nm]
        loads.append(row)
    caveat = "" if face.get("value_known", True) else (". Its lowest ratio lies at a singular point, so this load is the mesh's, not "
                                                       "the part's")
    moved = [{"id": s.id, "moves_mm": [_round(v / MM * ratio) for v in s.moves_m]} for s in setup.supports if s.moves_m is not None]
    return {"ratio": ratio, "wall": wall["id"], "ply": wall["ply"], "angle_degrees": wall["angle_degrees"], "mode": wall["mode"],
            "loads": loads, "supports_moved": moved, "value_known": face.get("value_known", True),
            **({"why": face["why"].replace("it lies", "the lowest strength ratio lies", 1)} if "why" in face else {}),
            "says": (f"Every load{' and support movement' if moved else ''} times {ratio:g} first fails ply {wall['ply']} "
                     f"({wall['angle_degrees']:g} degrees) of wall {wall['id']} by {CRITERION_WORDS[setup.criterion]}"
                     f"{' (' + wall['mode'] + ')' if wall.get('mode') else ''}: the answer is linear, so its stresses scale with the "
                     "loads together; this is where damage begins, not the part's failure" + caveat)}


def path_places(model: PartModel, setup: Setup) -> dict[str, list[Placed | None]]:
    """Each path's points, evenly spaced from its start to its end, each placed on its wall's mesh as a probe is (`place_on_wall`), or
    None where the point lies farther from every element of the wall than a probe may (inside a hole, past an edge). A path with no point
    on its wall is refused (ADR-0198 amendment 1)."""
    placed = {}
    for path in setup.paths:
        region = next(region for region in setup.regions if path.wall in region.walls)
        reach = region.thickness_m / 2 + POINT_REACH * model.element_size_mm * MM
        found = []
        for t in np.linspace(0.0, 1.0, path.points):
            at = place_on_wall(model, path.wall, path.start_m + t * (path.end_m - path.start_m), reach)
            found.append(at if at is not None and at.off_m <= reach else None)
        if all(at is None for at in found):
            raise PartSolveRefused(f"Path {path.id} does not cross wall {path.wall}: none of its points lies on the wall's mesh, so state "
                                   "two points of the wall")
        placed[path.id] = found
    return placed


def path_reading(model: PartModel, setup: Setup, points: Points, path: PathLine, placed: list[Placed | None],
                 moved: Callable[[Placed], np.ndarray]) -> dict:
    """What a path reads at each of its points (ADR-0198 amendment 1), as an Abaqus or Ansys path plot does: the distance along it, the
    point read, its displacement (`moved`, the shell's own interpolation), the laminate's lowest strength ratio there with its ply and
    face, and the force and moment per width, each taken as a probe takes them (`probe_reading`); a point off the wall (in a hole, past
    an edge) is listed as off it, with nothing read. The path's own lines name its largest displacement and its lowest ratio, and where
    along it each lies."""
    length = float(np.linalg.norm(path.end_m - path.start_m))
    rows, largest, lowest = [], None, None
    for k, at in enumerate(placed):
        distance = length * k / (path.points - 1)
        if at is None:
            rows.append({"distance_mm": round(distance / MM, 6) + 0.0,
                         "at_mm": _mm_point(path.start_m + (path.end_m - path.start_m) * k / (path.points - 1)), "on_wall": False})
            continue
        read = probe_reading(model, setup, points, at)
        u = moved(at)
        row = {"distance_mm": round(distance / MM, 6) + 0.0, "at_mm": _mm_point(at.point), "on_wall": True,
               "displacement_mm": _mm_point(u), "lowest_strength_ratio": read["lowest_strength_ratio"], "lowest_at": read["lowest_at"],
               "N_N_per_mm": read["resultants"]["N_N_per_mm"], "M_N_mm_per_mm": read["resultants"]["M_N_mm_per_mm"]}
        rows.append(row)
        size = float(np.linalg.norm(u))
        if largest is None or size > largest[0]:
            largest = (size, row["distance_mm"])
        if row["lowest_strength_ratio"] is not None and (lowest is None or row["lowest_strength_ratio"] < lowest[0]):
            lowest = (row["lowest_strength_ratio"], row["distance_mm"], row["lowest_at"])
    off = sum(1 for at in placed if at is None)
    return {"id": path.id, "name": path.name, "wall": path.wall, "from_mm": _mm_point(path.start_m), "to_mm": _mm_point(path.end_m),
            "length_mm": round(length / MM, 6) + 0.0, "points": rows,
            "largest_displacement": None if largest is None else {"mm": _round(largest[0] / MM), "distance_mm": largest[1]},
            "lowest_strength_ratio": None if lowest is None else {"value": lowest[0], "distance_mm": lowest[1], **lowest[2]},
            "off_wall": off,
            "axes": "N and M in the wall's 0 and 90 degree directions; distances from the path's start"}


def _share(areas: np.ndarray, chosen: np.ndarray) -> float:
    return round(float(areas[chosen].sum()), 4) + 0.0


PROBE_POINTS = ((-1, -1), (1, -1), (-1, 1), (1, 1))  # the corners of the square of an element's 2 by 2 in-plane points, xi counted first
PROBE_READ_FROM = ("its element's four in-plane integration points, taken to the probe's place by the bilinear field through them")


def probe_reading(model: PartModel, setup: Setup, points: Points, placed: Placed, asked: tuple[tuple[str, float], ...] = (),
                  shear_force: np.ndarray | None = None, engine_plies: list | None = None) -> dict:
    """What a probe reads through the laminate at its place (ADR-0198, slice F8a of the FEA agent), as an Abaqus probe of a section
    point or an Ansys path through the layers does: every ply's stress in its fibre axes on both its faces, its strength ratio and mode
    there, the point's lowest, and the laminate's force and moment resultants. Each value is taken from the four in-plane points of the
    element that holds the probe (`Points.point`, xi counted first, at xi, eta = +-1/sqrt 3 on both shells) by the bilinear field
    through them, evaluated at the probe's place: the stress at the points themselves where the probe stands on one, and on a field
    that varies linearly across the element, its value anywhere. A strength ratio is the criterion's on the stress so found, never a
    blend of the points' ratios. The resultants are part_design's, from the faces: N = sum of t (sigma_b + sigma_t) / 2 and M = sum of
    t / 6 [sigma_b (2 z_b + z_t) + sigma_t (z_b + 2 z_t)], each face's stress turned from its ply's fibre axes into the wall's 0 and
    90 degree directions, z the height along the normal out of side A; N in N/mm and M in N mm/mm.

    Each face also gives its stress in the wall's 0 and 90 degree directions (`stress_wall_MPa`, sigma_x, sigma_y, tau_xy), and, where the
    solve gives the element's shear forces (our shell: `shear_force`, N/m in the wall's directions, with `engine_plies`, side B first),
    the transverse shear stress there (`transverse_shear_MPa`, tau_xz, tau_yz) by the equilibrium of the plies through the thickness in
    cylindrical bending (`mesh.shear_through_thickness`, the estimate Abaqus and Nastran print for a composite shell). With `asked`,
    each asked height is read too (ADR-0198 amendment 4): inside a ply its in-plane stress linear between the ply's faces and its
    transverse shear on the same equilibrium; on an interface both plies, the in-plane stress jumping and the shear the same."""
    rows = np.flatnonzero(points.element == placed.element)
    region = setup.regions[int(model.region_of[placed.element])]
    shear = None
    if shear_force is not None and engine_plies is not None:
        profile = _shear_profile(engine_plies)

        def shear(j: int, t: float, profile=profile) -> np.ndarray:  # engine ply j (side B first), t from its lower face (0) to upper (1)
            if (j == 0 and t == 0.0) or (j == len(profile) - 1 and t == 1.0):
                return np.zeros(2)  # the free faces carry none
            return _shear_of(profile[j][2](t)) @ np.asarray(shear_force, dtype=float)
    face_stack = []
    root3 = math.sqrt(3.0)
    weights = np.array([(1 + s * placed.xi * root3) * (1 + t * placed.eta * root3) / 4 for s, t in PROBE_POINTS])
    plies_out, lowest = [], None
    N, M = np.zeros(3), np.zeros(3)
    for k, ply in enumerate(region.plies):
        faces = np.zeros((2, 3))  # the face toward side B, then toward side A: the lower height first
        heights = np.zeros(2)
        for p in range(4):
            under = rows[(points.ply[rows] == k) & (points.point[rows] == p)]
            if under.size != 2:
                raise PartSolveRefused("The solve did not give both faces of every ply under every point, so a probe cannot be read there")
            under = under[np.argsort(points.height[under])]
            faces += weights[p] * points.stress_12[under]
            heights += weights[p] * points.height[under]
        if ply.lamina.strengths is not None and np.abs(faces).max() > 0:
            ratios, modes = scaled_strength_ratios(setup.criterion, ply.lamina, faces, setup.f12_star)
        else:
            ratios, modes = np.full(2, np.inf), [None, None]
        back = stress_transformation(-float(ply.angle_deg))  # [sigma_x, sigma_y, tau_xy] = T(-theta) [sigma1, sigma2, tau12]
        (z_b, z_t), (s_b, s_t) = heights, faces @ back.T
        t = z_t - z_b
        N += t * (s_b + s_t) / 2
        M += t / 6 * (s_b * (2 * z_b + z_t) + s_t * (z_b + 2 * z_t))
        out = []
        wall_faces = (s_b, s_t)
        face_stack.append((k, ply, faces.copy(), wall_faces, float(z_b), float(z_t)))
        for face, side in ((1, "toward side A"), (0, "toward side B")):
            ratio = float(ratios[face])
            entry = {"face": side, "height_mm": round(float(heights[face]) / MM, 6) + 0.0,
                     "stress_MPa": [_round(v / MPA) for v in faces[face]],
                     "stress_wall_MPa": [_round(v / MPA) for v in wall_faces[face]],
                     "strength_ratio": _round(ratio) if math.isfinite(ratio) else None,
                     "mode": modes[face] if math.isfinite(ratio) else None}
            if shear is not None:
                entry["transverse_shear_MPa"] = [_round(v / MPA) for v in shear(len(region.plies) - 1 - k, float(face))]
            out.append(entry)
            if math.isfinite(ratio) and (lowest is None or ratio < lowest[0]):
                lowest = (ratio, k + 1, side)
        plies_out.append({"ply": k + 1, "angle_degrees": ply.angle_deg, "material": ply.material, "faces": out})
    read = {"plies": plies_out,
            "lowest_strength_ratio": None if lowest is None else _round(lowest[0]),
            "lowest_at": None if lowest is None else {"ply": lowest[1], "face": lowest[2]},
            "resultants": {"N_N_per_mm": [round(float(v) * MM, 6) + 0.0 for v in N], "M_N_mm_per_mm": [round(float(v), 6) + 0.0 for v in M],
                           "axes": "the wall's 0 and 90 degree directions"},
            "read_from": PROBE_READ_FROM}
    if shear is not None:
        read["transverse_shear_from"] = TRANSVERSE_SHEAR_FROM
    if asked:
        read["at_heights"] = [_at_height(kind, value, face_stack, shear) for kind, value in asked]
    return read


TRANSVERSE_SHEAR_FROM = ("the element's shear forces at its middle, shared through the thickness by the plies' equilibrium in cylindrical "
                         "bending, as Abaqus and Nastran estimate it for a composite shell")
ON_INTERFACE = 1e-9  # m: a height this close to a ply's face is on it


def _at_height(kind: str, value: float, stack: list, shear) -> dict:
    """The plies' stresses at one asked height (`probe_reading`): the ply that holds it, both plies on an interface."""
    bottom, top = stack[-1][4], stack[0][5]  # the stack is listed from side A: its last ply's lower face is side B's
    z = value * MM if kind == "mm" else bottom + (value + 0.5) * (top - bottom)
    z = min(max(z, bottom), top)
    asked = f"{value:g} mm" if kind == "mm" else f"{value:g} of the thickness"
    plies, sheared = [], None
    for k, ply, faces, wall_faces, z_b, z_t in stack:
        if z < z_b - ON_INTERFACE or z > z_t + ON_INTERFACE:
            continue
        t = 0.0 if z <= z_b + ON_INTERFACE else 1.0 if z >= z_t - ON_INTERFACE else (z - z_b) / (z_t - z_b)
        fibre = (1 - t) * faces[0] + t * faces[1]
        wall = (1 - t) * wall_faces[0] + t * wall_faces[1]
        plies.append({"ply": k + 1, "angle_degrees": ply.angle_deg, "stress_MPa": [_round(v / MPA) for v in fibre],
                      "stress_wall_MPa": [_round(v / MPA) for v in wall]})
        if shear is not None and sheared is None:
            sheared = shear(len(stack) - 1 - k, t)
    out = {"asked": asked, "height_mm": round(z / MM, 6) + 0.0, "on_interface": len(plies) > 1, "plies": plies}
    if shear is not None:
        out["transverse_shear_MPa"] = [_round(v / MPA) for v in sheared]
    return out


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


def _element_across(model: PartModel, wall: str, at_mm) -> float:
    """The shortest side, in mm, of a wall's element whose middle lies nearest `at_mm`: in a wall laid in rows (`_lay_across`) its
    elements' length across the wall, which the mesh check counts a laid wall's depth in."""
    corners = model.mesh.nodes[model.mesh.elements[np.flatnonzero(model.wall_of == wall), :4]] * 1e3  # (k, 4, 3) mm
    nearest = corners[int(np.argmin(np.linalg.norm(corners.mean(axis=1) - np.asarray(at_mm, dtype=float), axis=1)))]
    return float(np.linalg.norm(nearest - np.roll(nearest, -1, axis=0), axis=1).min())


def small_features(model: PartModel, part_map: dict, walls_out: list[dict]) -> dict:
    """Whether the mesh is fine enough beside the part's small features to trust the stress there (ADR-0169 amendment 3): every hole
    with elements along its edge no longer than a round hole of its narrowest span takes (`ROUND_A_HOLE` round it), every curved wall
    with elements spanning no more than `TURN_A_CURVE_DEG` of its turn at its tightest radius, and every wall `FEWEST_ACROSS` elements
    across or more, overall and where its lowest strength ratio lies (`wall_depth`, ADR-0182 amendment 6), a wall laid in rows across
    its span counted in its rows and the length of its elements across (`_element_across`, amendment 9). The check names each feature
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
        rows = model.laid_across.get(wall["id"])  # a wall laid in rows across its span is that many elements across (ADR-0182 amendment 9)
        if (rows or narrowest / size) < FEWEST_ACROSS:
            short.append((f"{wall['id']} is {narrowest / size:.2g} elements across its {narrowest:g} mm, and bending across a wall takes "
                          f"{FEWEST_ACROSS}", {"wall": wall["id"], "feature": "width", "elements": round(narrowest / size, 2),
                                               "needed": FEWEST_ACROSS, "beside_lowest": None}))
            untrusted.append(wall["id"])
            continue
        at = lowest.get(wall["id"], {}).get("at_mm")
        if at is not None:
            across = _element_across(model, wall["id"], at) if rows else size
            depth = wall_depth(model, wall["id"], at, 2 * FEWEST_ACROSS * across)
            if round(depth / across, 2) < FEWEST_ACROSS:
                short.append((f"{wall['id']} is {depth / across:.2g} elements across where its lowest strength ratio lies ({depth:.2g} mm), "
                              f"and bending across a wall takes {FEWEST_ACROSS}",
                              {"wall": wall["id"], "feature": "depth", "elements": round(depth / across, 2), "needed": FEWEST_ACROSS,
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


def laminate_peak(region: Region) -> tuple[float, float]:
    """The sharpest the stress of the region's laminate peaks beside a round hole, over the far stress, and the direction of the pull
    that makes it, in degrees from the region's 0 degree direction: Lekhnitskii's peak for an infinite plate (`fields.hole_peak`,
    fea/docs/theory.md Section 7), the largest over pulls along every direction in its plane in steps of `PEAK_STEP_DEG`. The
    largest, since the load beside a hole of a part has no one direction known ahead: a pressure bends the wall, a curve turns it."""
    from .fields import hole_peak
    from .part_setup import engine_plies

    best = (0.0, 0.0)
    for along in range(0, 180, PEAK_STEP_DEG):  # the laminate turned so that the pull along `along` lies along its x axis
        peak = hole_peak(engine_plies([(p.lamina, p.angle_deg - along, p.thickness_m / MM) for p in region.plies]), along=0)
        if peak > best[0] + 1e-12:
            best = (peak, float(along))
    return best


def edge_plies(model: PartModel, setup: Setup, part_map: dict) -> dict | None:
    """The walls of a part solved as shells beside whose holes and free edges each ply's stress can differ from laminate theory
    (ADR-0169 amendment 7, fea/docs/theory.md Section 15.11): a wall whose laminate has a ply at other than 0 and 90 degrees, with a
    hole, or an edge that meets no other wall and that no support holds. CalculiX solves a shell as one brick through the laminate's
    thickness, and there such plies move against each other through it, which laminate theory does not let them do. Answers the walls
    (`walls`), those with a hole and those with a free edge apart, and a sentence (`says`); None when no wall is one. Never asked of a
    sheet solved as one layer in its plane: its plies take the layer's strain, laminate theory's own model of such a sheet. The
    sentence names no direction: the parts measured are no proof of a side."""
    held = {pair for support in setup.supports for pair in support.on}
    holed = {hole["wall"] for hole in model.holes}
    holes, edges, free = [], [], 0
    for wall in part_map["walls"]:
        region = setup.regions[int(model.region_of[np.nonzero(model.wall_of == wall["id"])[0][0]])]
        if all(min(ply.angle_deg % 90.0, 90.0 - ply.angle_deg % 90.0) <= SQUARE_PLY_DEG for ply in region.plies):
            continue
        if wall["id"] in holed:
            holes.append(wall["id"])
        loose = [edge for edge in wall["edges"] if not edge["meets"] and (wall["id"], edge["id"]) not in held]
        if loose:
            edges.append(wall["id"])
            free += len(loose)
    walls = sorted(set(holes) | set(edges), key=lambda w: (len(w), w))
    if not walls:
        return None
    count = sum(1 for hole in model.holes if hole["wall"] in holes)
    one = len(walls) == 1  # one wall: "its holes and free edges"; more: each named
    named = [f"{kind}{'' if n == 1 else 's'}" + ("" if one else f" of {_and(which)}")
             for kind, n, which in (("hole", count, holes), ("free edge", free, edges)) if which]
    places = "its " + " and ".join(named) if one else " and ".join(f"the {words}" for words in named)
    return {"walls": walls, "holes": holes, "free_edges": edges,
            "says": (f"{_and(walls)} {'has' if one else 'have'} plies at angles other than 0 and 90 degrees, and beside {places} each "
                     "ply's stress comes from a shell model that lets those plies move against each other through the thickness: it can "
                     "differ from laminate theory by a tenth or more")}


def mesh_digest(mesh) -> str:
    """The mesh an answer came from, as the first 16 hex digits of the SHA-256 of its nodes' coordinates and its elements' nodes, as
    solved (ADR-0169 amendment 6). Two answers with one digest came from the same mesh; a ring laid in layers is smoothed by the mesher
    in an order that changes from run to run, so a repeat can give another digest and an answer about a part in 100,000 apart."""
    nodes = np.ascontiguousarray(mesh.nodes, dtype="<f8")
    elements = np.ascontiguousarray(mesh.elements, dtype="<i8")
    return hashlib.sha256(nodes.tobytes() + elements.tobytes()).hexdigest()[:16]


def hole_peaks(model: PartModel, setup: Setup, walls_out: list[dict], measured_to: float = PEAK_MEASURED) -> dict | None:
    """Whether one mesh reads the stress beside the part's holes (ADR-0169 amendment 6): every wall with a hole, its laminate's peak
    (`laminate_peak`) against the sharpest its `model.round_a_hole` elements round a hole are measured for (`measured_to`, at
    `ROUND_A_HOLE`: `PEAK_MEASURED` for CalculiX's plane-stress layer, `part_shell.PEAK_MEASURED` for our shell). A wall past it is
    named (`walls`): a peak that sharp is read low, so its strength ratio can read high, and its
    answer is not known from this mesh, unless a ply fails all the same (`fails_all_the_same`): the part's lowest ratio is under 1, and a
    peak read low reads a ratio high, so the true one is lower still. None for a part with no hole. A study that refines the holes' rings until the answer settles
    (`part_hole_study`) puts its own check of this name in place of this one."""
    holed = sorted({hole["wall"] for hole in model.holes}, key=lambda w: (len(w), w))
    if not holed:
        return None
    region_of = {wall: setup.regions[int(model.region_of[np.nonzero(model.wall_of == wall)[0][0]])] for wall in holed}
    found = {}
    for wall in holed:
        region = region_of[wall]
        if region.id not in found:
            found[region.id] = laminate_peak(region)
    peaks = [{"wall": wall, "peak": round(found[region_of[wall].id][0], 4), "along_degrees": found[region_of[wall].id][1]} for wall in holed]
    measured = model.round_a_hole == ROUND_A_HOLE
    past = [entry["wall"] for entry in peaks if not measured or entry["peak"] > measured_to]
    sharpest = max(peaks, key=lambda entry: entry["peak"])
    rated = [wall["lowest_strength_ratio"] for wall in walls_out if wall.get("lowest_strength_ratio") is not None]
    fails = bool(rated) and min(rated) < 1.0
    if not past:
        return {"name": HOLE_CHECK, "passed": True, "walls": [], "peaks": peaks, "measured_to": measured_to,
                "says": (f"beside its holes the laminate of {_and(holed)} peaks at {sharpest['peak']:.4g} times the far stress at most, "
                         f"within the {measured_to:.4g} that {ROUND_A_HOLE} elements round a hole are measured to read within 1 %")}
    if not measured:
        return {"name": HOLE_CHECK, "passed": False, "walls": past, "peaks": peaks, "measured_to": None, "fails_all_the_same": fails,
                "says": (f"{model.round_a_hole} elements round a hole are not measured for the stress beside it, so the strength ratio "
                         f"of {_and(past)} is not known from this mesh")}
    worst = max((entry for entry in peaks if entry["wall"] in past), key=lambda entry: entry["peak"])
    # a hole the setup refines (`refine`) has more elements round it than the count measured: say how many, not the count measured
    finer = min((int(hole["elements"]) for hole in model.holes if hole["wall"] in past), default=ROUND_A_HOLE)
    meshed = ("" if finer <= ROUND_A_HOLE else
              f"; this mesh has {finer} or more elements round each of their holes, finer than that but not measured, and a study "
              "of the holes, refining them until the answer settles, says whether it holds")
    return {"name": HOLE_CHECK, "passed": False, "walls": past, "peaks": peaks, "measured_to": measured_to, "fails_all_the_same": fails,
            "says": (f"beside its holes the laminate of {_and(past)} peaks at {worst['peak']:.4g} times the far stress, pulled at "
                     f"{worst['along_degrees']:g} degrees to its 0 degree direction, past the {measured_to:.4g} that {ROUND_A_HOLE} "
                     f"elements round a hole are measured to read within 1 %: a peak this sharp is read low, so the strength ratio of "
                     f"{_and(past)} can read high, and it is not known from this mesh"
                     + (", though a ply fails all the same" if fails else "") + meshed)}


def along_free(hold: Hold, carried: np.ndarray, turns: bool = False) -> float:
    """The size of the part of a held node's reaction force (its couple, with `turns`) along the directions its hold leaves free, where a
    support can put none: what is left there is a load that acted on the node otherwise than stated (ADR-0169 amendment 25)."""
    axes = np.eye(3) if hold.axes is None else hold.axes
    first = 4 if turns else 1
    return float(np.linalg.norm(axes[[d for d in range(3) if d + first not in hold.freedoms]] @ carried))


def put_otherwise(setup: Setup, nodal: np.ndarray, by_load: dict[str, np.ndarray]) -> float:
    """How far the nodal forces' sum is from the forces the setup states (N, the largest component): an edge force and a point force as
    stated, any other load as the force it put on (`by_load`)."""
    stated = sum((load.force_N if load.kind in ("edge force", "point force") else by_load[load.id] for load in setup.loads), np.zeros(3))
    return float(np.abs(nodal.sum(axis=0) - stated).max())


def astray_words(share: float) -> str:
    """What an equilibrium check says where a load did not act as stated: nothing where it did."""
    return "" if share <= ASTRAY else (f"; but {share:.1e} of them act where no support holds the part or are not the loads stated, so a "
                                       "load did not reach the part as stated, and this answer does not stand")


def support_reactions(model: PartModel, setup: Setup, applied: Applied, printed, element: np.ndarray, point: np.ndarray,
                      stress_global: np.ndarray, forces: dict | None = None, columns: list[int] | None = None
                      ) -> tuple[list[dict], list[dict]]:
    """Each support's force and moment about its edges' middle, and the checks on them (see the module): the forces the elements need
    at the held nodes (`expanded_node_forces`, or `forces` when given: a sheet loaded in its plane's, `plane_node_forces`), less the
    loads put straight onto those nodes, are the supports' reactions; a reaction along a direction no support holds there is a load that
    acted otherwise than stated (`along_free`), which the balance alone cannot see; the reactions must balance the loads' forces and
    moments, and agree node by node with the reactions CalculiX prints, in the plane deck's turned axes when `columns` gives them
    (`PLANE_COLUMNS`)."""
    mesh = model.mesh
    owned, holds = held_nodes(model, setup)
    all_held = np.concatenate(list(owned.values())) if owned else np.empty(0, dtype=np.int64)  # none: held only as a whole (am. 17)
    expanded = expanded_node_forces(model, setup, all_held, element, point, stress_global) if forces is None else forces
    centre = model.centre
    force_sum, force_scale = applied.nodal.sum(axis=0), float(np.abs(applied.nodal).sum())
    turning = np.cross(mesh.nodes - centre, applied.nodal)
    applied_couples = applied.couples if applied.couples is not None else np.zeros(mesh.nodes.shape)  # an edge moment's (am. 3)
    moment_sum = turning.sum(axis=0) + applied_couples.sum(axis=0)
    moment_scale = float(np.abs(turning).sum()) + float(np.abs(applied_couples).sum())
    out, apart, curved = [], 0.0, False
    joined = {n for tie in (*model.ties, *model.glued) for n in (tie.node, *tie.masters)}  # a tie's force goes any way a wall pulls it
    stray, stray_turn = 0.0, 0.0
    printed_sum = applied.nodal.sum(axis=0)
    for k, support in enumerate(setup.supports, start=1):
        mine = owned[support.id].tolist()
        block = printed.forces(f"SUPPORT{k}")
        values = block.values[:, :3]
        if columns is not None:
            values = np.zeros_like(values)
            values[:, columns] = block.values[:, :3]
        rf = dict(zip((block.ids[:, 0] - 1).tolist(), values))
        reaction = np.array([expanded[n][0] - applied.nodal[n] for n in mine])  # the force the elements need at the support's nodes,
        # less the loads put straight onto them, which never pass through the elements
        couples = np.array([expanded[n][1] - applied_couples[n] for n in mine])
        stray += sum(along_free(holds[n], force) for n, force in zip(mine, reaction, strict=True) if n not in joined)
        # a couple only where a load put one on: at a node two walls share, CalculiX reads the turnings along the part's axes even where
        # the node has its own, so the support puts a couple about the direction left free (5e-4 of the moments on a thick angle section)
        stray_turn += sum(along_free(holds[n], couple, turns=True) for n, couple in zip(mine, couples, strict=True)
                          if n not in joined and applied_couples[n].any())
        printed_sum = printed_sum + sum(rf[n] - applied.nodal[n] for n in mine)
        for n in mine:
            gap = float(np.abs(expanded[n][0] - rf[n]).max()) / max(expanded[n][2], 1e-300)
            if gap > apart:
                apart, curved = gap, any(d >= 3 for d in support.freedoms) and _bent_at(model, n)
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
                    "moment_N_mm": [_round(v / MM) for v in moment], "about_mm": _mm_point(about), **support_named(support)})
    balance, turn = float(np.abs(force_sum).max()), float(np.abs(moment_sum).max())
    lost = max(stray, put_otherwise(setup, applied.nodal, applied.by_load)) / max(force_scale, 1e-300)
    lost_turn = stray_turn / max(moment_scale, 1e-300)
    checks = [
        {"name": "equilibrium", "passed": bool(balance <= PRINTED_DIGITS * force_scale and lost <= ASTRAY),
         "says": f"the supports' reactions balance the applied loads to {balance / force_scale:.1e} of the forces added up (CalculiX "
                 f"prints seven digits, so up to {PRINTED_DIGITS:.0e} is roundoff)" + astray_words(lost)},
        {"name": "moment equilibrium", "passed": bool(turn <= PRINTED_DIGITS * moment_scale and lost_turn <= ASTRAY),
         "says": f"the supports' moments balance the loads' moments about the part's middle to {turn / moment_scale:.1e} of the moments "
                 "added up" + astray_words(lost_turn)},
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
    own = own_axes_check(model, setup)
    if own is not None:
        checks.append(own)
    return out, checks


def own_axes_check(model: PartModel, setup: Setup) -> dict | None:
    """Where a support holds an edge in the edge's own axes (see the module), a check that says so, and fails where the wall's laminate is
    thicker than `THICK_FOR_OWN_AXES` of that edge's length; None where every held node is held in the part's axes."""
    _, holds = held_nodes(model, setup)
    turned = {node for node, hold in holds.items() if hold.axes is not None}
    if not turned:
        return None
    named, thick = [], []
    for support in setup.supports:
        for wall, edge in support.on:
            segments = model.edge_lines[(wall, edge)]
            if not turned.intersection(segments.ravel().tolist()):
                continue
            named.append(f"{support.id} on {wall} {edge}")
            length = float(np.linalg.norm(model.mesh.nodes[segments[:, 2]] - model.mesh.nodes[segments[:, 0]], axis=1).sum())
            region = setup.regions[model.region_of[np.nonzero(model.wall_of == wall)[0][0]]]
            if region.thickness_m > THICK_FOR_OWN_AXES * length:
                thick.append(f"{wall} {edge} ({_round(region.thickness_m / MM)} mm thick, {_round(length / MM)} mm long)")
    says = (f"{_and(named)} {'runs' if len(named) == 1 else 'run'} along no axis of the drawing, so CalculiX holds {'it' if len(named) == 1 else 'them'} "
            "at the two faces of the brick it expands the shell into, not at the mid-surface, and a wall's edge can sink through its "
            "thickness there: on a square plate this added 0.09 % to the deflection at a span of 20 thicknesses, 1.1 % at 10 and 15 % at 4")
    if thick:
        says += f"; {_and(thick)} {'is' if len(thick) == 1 else 'are'} thicker than a tenth of {'its' if len(thick) == 1 else 'their'} length, so the answer may be too soft by a percent or more"
    return {"name": AXES_CHECK, "passed": not thick, "says": says}


def plane_check(u: np.ndarray, axis: int) -> dict:
    """The check on a sheet loaded in its plane (ADR-0169 amendment 5): its largest movement across the plane, as a share of its largest
    movement in it, at most `PLANE_MOVES`. The plane deck has no freedom across the plane, so this is nil by construction: the guard is
    the rule that chose it (`membrane_axis`), and the check says the solve kept to it."""
    across = float(np.abs(u[:, axis]).max())
    inside = float(np.linalg.norm(np.delete(u, axis, axis=1), axis=1).max())
    share = across / inside if inside > 0 else 0.0
    passed = share <= PLANE_MOVES
    says = ("the part is flat, its loads lie in its plane and its plies read the same from either side, so it was solved as one layer of "
            "its laminate's stiffness in its plane, each ply's stress from that layer's strain by laminate theory; its largest movement "
            f"across the plane is {share:.1e} of its largest in it")
    says += "" if passed else f", more than {PLANE_MOVES:.0e}: the solve did not stay in the plane, so these numbers are not checked"
    return {"name": PLANE_CHECK, "passed": bool(passed), "says": says}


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
            X[a] = mesh.nodes[shell[k]] + (side * t / 2 + region.offset_m) * normals[(e, int(shell[k]))]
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


def out_of_plane_most(nodes: np.ndarray, elements: np.ndarray, u: np.ndarray, wall_of: np.ndarray) -> dict:
    """The largest displacement out of the walls' own surface and the wall it is on (ADR-0186 amendment 7): at each element's corners,
    the displacement along the element's normal, the cross product of its diagonals. A part stretched in its own plane moves far
    and out of its plane not at all."""
    corners = np.asarray(elements)[:, :4]
    xyz = nodes[corners]
    normal = np.cross(xyz[:, 2] - xyz[:, 0], xyz[:, 3] - xyz[:, 1])
    normal /= np.maximum(np.linalg.norm(normal, axis=1), 1e-300)[:, None]
    across = np.abs(np.einsum("eni,ei->en", u[corners][:, :, :3], normal)).max(axis=1)
    worst = int(np.argmax(across))
    return {"largest_mm": _round(float(across[worst]) / MM), "wall": str(wall_of[worst])}


def _mm_point(point: np.ndarray) -> list[float]:
    return [round(float(v) / MM, 6) + 0.0 for v in point]
