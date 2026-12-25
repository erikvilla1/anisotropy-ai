"""Any part read from a STEP file into a part map: its bodies, the thin walls they are made of, each wall's thickness, shape, holes and
sides, and where walls and bodies meet (ADR-0167).

The part map is what the workspace and its agent know of a part no template made. A customer's STEP file holds the shape, and at most
the names its CAD program gave the parts: no plies, no material. So this reads only what the shape shows, and says what it did not
understand instead of guessing:

- a body is one solid of the file, or a set of surfaces that are not the faces of a solid (a surface model, as a shell model is
  drawn: each surface at a wall's mid-thickness), surfaces that share an edge in the file being one body;
- a wall is two sets of faces of one body that face each other across the material at one thickness, or a thickness that changes
  smoothly (a taper), and that is at least `SLENDER` times as wide as it is thick: the part of a body a shell element can stand for;
- a wall's sides are its faces that run through the thickness from one of its faces to the other: its edges (where a support or a load
  goes) and the walls of its holes;
- two walls join where their faces meet, smoothly (a bend) or at an angle (a corner, a rib on a skin);
- two bodies are joined where their faces touch;
- everything else (a face no wall explains, a body with no wall at all: a block) is listed as not read;
- each surface of a surface model is a wall drawn at its mid-surface (ADR-0167 amendment 1). The file states no thickness for it: its
  layup gives one. Where two surfaces meet (`_seams`), whether the file stitched them along a shared edge or only drew them touching,
  the seam is a join: edge to edge (smooth, or a corner with the angle one turns from the other: near 180 where they fold back, as a
  wing's skins at a sharp trailing edge), a tee (the edge of one, the stem, lies on the other: a rib or a spar web on a skin), or a
  crossing (they pass through each other: a spar web through a rib). Found by cutting the surfaces where they meet (an OpenCASCADE
  fragment) after everything else is measured: a seam bounds one piece of a surface it ends on and two of a surface it crosses;
- the names the file gives its parts and its assembly are kept on the bodies and walls they name, as the file's text: a name says
  what someone called a part, never what it is, and the shape decides that. The names are read only from a file made of entities known
  to name no other document (`_NAMES_SAFE`): the kernel reads names with an assembly's documents and would open any other file one of
  them names.
- each wall says the way it runs (`along`: its length's direction) and the part its own axes (`axes`: the principal directions of all
  its curves, longest first, with its size along each; on a plate with holes off its middle, laid along its sides, `_along_the_plate`), and from the map alone `part_roles.py` adds what each wall does (`role`: a
  skin, a spar, a rib, a stiffener, a leg, a bend...) and what the part is (`kind`: a plate, an angle, a stiffened panel, a box, a
  wing...), with the facts that decided it and what the shape cannot tell (ADR-0167 amendment 2).

How a wall is found (`_facings`, `_clusters`, `_walls`). Each face is sampled on a grid over its parameters (`GRID` by `GRID`, the
points inside the trimmed face kept). From each point the material lies along the inward normal; the face across the material is the
nearest face of the same body that the point projects onto along that normal, inside its trimmed outline, facing back within `ANGLE`,
with material all the way between (`BETWEEN` points checked). Faces reached by at least `FACING_SHARE` of a face's points face it, at
the thicknesses those points measured. Facings that share a face and agree on the thickness are one candidate wall, its faces split
into two sides. The candidates are taken thinnest first: one is a wall when it is slender enough and none of its faces is already a
side (an edge or a hole) of a thinner wall. Thinnest first is what reads a 3 mm strip bent into a J, 10 mm wide, as a curved strip
3 mm thick, rather than a flat plate 10 mm thick cut to the shape of a J: both pairs of faces face each other, and the strip's faces
make the J's outline faces its edges.

Sizes are in millimetres, the kernel's unit here as in `plate_step` (the file's own unit is read and named, `file_unit`). The file is
someone else's: its text is read in one pass, numbers that cannot be sizes are refused before the kernel sees them, and the kernel opens
no other file the file names, by `plate_step`'s own checks. A refusal (`PartMapRefused`) never states a path or the kernel's words.
"""

from __future__ import annotations

import math
import re
import tempfile
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .plate_step import (
    HEADER,
    MOST_CORNERS,
    NOT_READ,
    PlateStepRefused,
    _plain,
    _refuse_numbers,
    _span,
    _stated_unit,
)
from .part_roles import describe
from .wing_shape import ShapeError, _gmsh, _quiet

SCHEMA = "anisotropy.part-map.v1"
# A wall is at least this many times as wide (its second largest extent) as it is thick: the usual limit where a shell element still
# stands for a solid one. A thicker piece is a block, for solid elements, which a later slice offers.
SLENDER = 5.0
GRID = 6  # points along each of a face's two parameters: 36 at most per face, those outside its trimmed outline left out
FINER = 18  # the grid tried again on a face that kept fewer than `FEWEST` points (a narrow face)
FEWEST = 4
FACING_SHARE = 0.2  # a face faces another when at least this share of its points reach it
ANGLE = math.radians(10)  # how far from facing straight back two faces of a wall may lean: a taper of up to 10 degrees
BETWEEN = 3  # points checked inside the body between a point and the face across it
SAME_THICKNESS = 0.01  # two thicknesses are one when they differ by less than this share of the larger
SIZE_TOLERANCE_MM = 1e-6  # a nanometre, as `plate_step`: closer than this is the same size
TOUCH_MM = 1e-3  # two bodies closer than a micrometre touch
TURNED_BY_CUTS = 10.0  # degrees a hole off a plate's middle may turn its principal directions by, for them to be laid along its sides again
MOST_FACES = 4000  # faces read in one file; a larger file is refused by its count, not read for minutes
MOST_BODIES = 500
DIGITS = 6  # decimals of a millimetre kept in the map: a nanometre
SMOOTH_DEGREES = 1.0  # two walls whose faces meet within this angle run on into each other: a bend, not a corner
NAME_LONGEST = 120  # characters of a name the file gives a part kept in the map
# A flat wall's outline traced as loops of pieces (ADR-0226): a curve no farther than `STRAIGHT_MM` from the straight line between its
# ends is a line, and one no farther than that from one circle an arc. The kernel states a drawn line or circle exactly; another CAD
# program may write one as a spline a fraction of a micrometre off, which is still that line. Anything else is a curve, kept as
# `CURVE_POINTS` points. Ends closer than `CHAIN_MM` are one corner: an exporter that writes each edge with its own vertices is still
# traced.
STRAIGHT_MM = 1e-4
PIECE_SAMPLES = 17  # points along a curve where it is classed as a line, an arc or a curve
CURVE_POINTS = 33
CHAIN_MM = 1e-3
# A hole that is not round is stated by the extents of its rim and the middle of its rim's length (ADR-0226): the rim is sampled every
# `RIM_STEP_MM` along each curve (at least `RIM_LEAST`, at most `RIM_MOST` points a curve), so a slot's tip is found within a
# micrometre whichever way the file splits the rim into curves.
RIM_STEP_MM = 0.05
RIM_LEAST = 16
RIM_MOST = 4000
# A flat wall's length and width are measured on its curves: each curve sampled at `REACH_SAMPLES` points, then again round its best
# sample, `REACH_ROUNDS` times in all (each round closes in sixteen times).
REACH_SAMPLES = 33
REACH_ROUNDS = 5
# The box round an outline of free curves (an airfoil) is turned to its straight edges or its longest reach, the two points of it
# farthest apart, sought among the corners of the hull of its curves sampled at `HULL_SAMPLES` points each (`_longest_reach`).
HULL_SAMPLES = 1025
# A flat face bounded by a free curve is integrated along its curves (`_area_and_centre`): each in `FREE_SPANS` stretches of its
# parameter with `GAUSS_POINTS` Gauss points in each.
FREE_SPANS = 512
GAUSS_POINTS = 4
# The drawing answered beside the map (ADR-0167 amendment 3). At most this many triangles: about 2 MB of JSON at the most (a vertex
# for every two triangles, three coordinates of up to nine characters each, three indices a triangle), which a browser reads and
# three.js draws at once on a laptop, while the parts read today take a few thousand. A part that would take more is drawn coarser.
DRAWING_MOST_TRIANGLES = 60_000
DRAWING_STEPS = 40  # the first try's largest triangle: the part's diagonal over this
DRAWING_FINEST = 10  # and its smallest at most this many times smaller: a sharp trailing edge is not drawn in tenths of a millimetre
DRAWING_CURVATURE = 12  # triangles per full turn of a curved face on every try but the last, so a wing's nose is drawn round
# A circle (a hole's rim, a tube's end) is drawn with this many sides on the first try, half as many on each try after, never fewer
# than `DRAWING_CIRCLE_LEAST` but on the last: 48 sides read as round on a page (12 read as a polygon), the shape itself is the
# kernel's true circle whatever its drawing (ADR-0167 amendment 18).
DRAWING_CIRCLE = 48
DRAWING_CIRCLE_LEAST = 12
DRAWING_TRIES = 5  # each try coarser than the one before (at least twice), the last with no refinement for curvature
DRAWING_DIGITS = 2  # a drawing's coordinates to 0.01 mm
DRAWING_GRID = 8  # a face the mesher leaves empty is drawn from a grid of this many cells each way over its parameters
# Names are read with the kernel's labels, and with labels the kernel also reads an assembly's documents and opens any other file one
# names. So labels are on only for a file whose every word outside its strings and comments is one of these: the long names of the
# entities a CAD program writes for shapes, their placement in an assembly, units, colours and layers, and who made the file, none of
# them a document or an external reference. A short name (the kernel reads DCMFL as DOCUMENT_FILE), a name in lower case, a
# user-defined entity or any other entity turns them off, and the file is read without names, as `plate_step` reads every file.
_NAMES_SAFE = frozenset(name.encode("ascii") for name in """
    ISO HEADER FILE_DESCRIPTION FILE_NAME FILE_SCHEMA ENDSEC DATA END
    APPLICATION_CONTEXT APPLICATION_PROTOCOL_DEFINITION PRODUCT PRODUCT_CONTEXT MECHANICAL_CONTEXT PRODUCT_DEFINITION
    PRODUCT_DEFINITION_CONTEXT DESIGN_CONTEXT PRODUCT_DEFINITION_FORMATION PRODUCT_DEFINITION_FORMATION_WITH_SPECIFIED_SOURCE
    PRODUCT_DEFINITION_SHAPE PRODUCT_CATEGORY PRODUCT_RELATED_PRODUCT_CATEGORY PRODUCT_CATEGORY_RELATIONSHIP
    NEXT_ASSEMBLY_USAGE_OCCURRENCE SHAPE_DEFINITION_REPRESENTATION CONTEXT_DEPENDENT_SHAPE_REPRESENTATION SHAPE_REPRESENTATION
    SHAPE_REPRESENTATION_RELATIONSHIP REPRESENTATION_RELATIONSHIP REPRESENTATION_RELATIONSHIP_WITH_TRANSFORMATION
    ITEM_DEFINED_TRANSFORMATION ADVANCED_BREP_SHAPE_REPRESENTATION MANIFOLD_SURFACE_SHAPE_REPRESENTATION
    FACETED_BREP_SHAPE_REPRESENTATION GEOMETRICALLY_BOUNDED_SURFACE_SHAPE_REPRESENTATION
    GEOMETRICALLY_BOUNDED_WIREFRAME_SHAPE_REPRESENTATION EDGE_BASED_WIREFRAME_SHAPE_REPRESENTATION MAPPED_ITEM REPRESENTATION_MAP
    REPRESENTATION REPRESENTATION_ITEM REPRESENTATION_CONTEXT GEOMETRIC_REPRESENTATION_CONTEXT GLOBAL_UNIT_ASSIGNED_CONTEXT
    GLOBAL_UNCERTAINTY_ASSIGNED_CONTEXT UNCERTAINTY_MEASURE_WITH_UNIT PARAMETRIC_REPRESENTATION_CONTEXT DEFINITIONAL_REPRESENTATION
    GEOMETRIC_REPRESENTATION_ITEM TOPOLOGICAL_REPRESENTATION_ITEM
    LENGTH_UNIT PLANE_ANGLE_UNIT SOLID_ANGLE_UNIT MASS_UNIT AREA_UNIT VOLUME_UNIT NAMED_UNIT SI_UNIT CONVERSION_BASED_UNIT
    DERIVED_UNIT DERIVED_UNIT_ELEMENT DIMENSIONAL_EXPONENTS MEASURE_WITH_UNIT LENGTH_MEASURE_WITH_UNIT PLANE_ANGLE_MEASURE_WITH_UNIT
    LENGTH_MEASURE POSITIVE_LENGTH_MEASURE PLANE_ANGLE_MEASURE POSITIVE_PLANE_ANGLE_MEASURE RATIO_MEASURE POSITIVE_RATIO_MEASURE
    PARAMETER_VALUE COUNT_MEASURE AREA_MEASURE VOLUME_MEASURE MASS_MEASURE
    CARTESIAN_POINT DIRECTION VECTOR AXIS1_PLACEMENT AXIS2_PLACEMENT_2D AXIS2_PLACEMENT_3D CARTESIAN_TRANSFORMATION_OPERATOR_3D
    LINE CIRCLE ELLIPSE PARABOLA HYPERBOLA POLYLINE CURVE BOUNDED_CURVE B_SPLINE_CURVE B_SPLINE_CURVE_WITH_KNOTS BEZIER_CURVE
    RATIONAL_B_SPLINE_CURVE UNIFORM_CURVE QUASI_UNIFORM_CURVE TRIMMED_CURVE COMPOSITE_CURVE COMPOSITE_CURVE_SEGMENT
    OFFSET_CURVE_3D PCURVE SURFACE_CURVE SEAM_CURVE INTERSECTION_CURVE BOUNDARY_CURVE OUTER_BOUNDARY_CURVE
    SURFACE BOUNDED_SURFACE PLANE CYLINDRICAL_SURFACE CONICAL_SURFACE SPHERICAL_SURFACE TOROIDAL_SURFACE DEGENERATE_TOROIDAL_SURFACE
    B_SPLINE_SURFACE B_SPLINE_SURFACE_WITH_KNOTS BEZIER_SURFACE RATIONAL_B_SPLINE_SURFACE UNIFORM_SURFACE QUASI_UNIFORM_SURFACE
    SURFACE_OF_LINEAR_EXTRUSION SURFACE_OF_REVOLUTION OFFSET_SURFACE RECTANGULAR_TRIMMED_SURFACE CURVE_BOUNDED_SURFACE
    VERTEX_POINT EDGE_CURVE ORIENTED_EDGE EDGE_LOOP VERTEX_LOOP POLY_LOOP FACE_BOUND FACE_OUTER_BOUND ADVANCED_FACE FACE_SURFACE
    ORIENTED_FACE CONNECTED_FACE_SET OPEN_SHELL CLOSED_SHELL ORIENTED_OPEN_SHELL ORIENTED_CLOSED_SHELL MANIFOLD_SOLID_BREP
    BREP_WITH_VOIDS SHELL_BASED_SURFACE_MODEL FACE_BASED_SURFACE_MODEL GEOMETRIC_SET GEOMETRIC_CURVE_SET
    STYLED_ITEM OVER_RIDING_STYLED_ITEM PRESENTATION_STYLE_ASSIGNMENT PRESENTATION_STYLE_BY_CONTEXT SURFACE_STYLE_USAGE
    SURFACE_SIDE_STYLE SURFACE_STYLE_FILL_AREA FILL_AREA_STYLE FILL_AREA_STYLE_COLOUR SURFACE_STYLE_RENDERING
    SURFACE_STYLE_RENDERING_WITH_PROPERTIES SURFACE_STYLE_TRANSPARENT COLOUR_RGB DRAUGHTING_PRE_DEFINED_COLOUR CURVE_STYLE
    DRAUGHTING_PRE_DEFINED_CURVE_FONT MECHANICAL_DESIGN_GEOMETRIC_PRESENTATION_REPRESENTATION PRESENTATION_LAYER_ASSIGNMENT
    INVISIBILITY
    PERSON ORGANIZATION PERSON_AND_ORGANIZATION PERSON_AND_ORGANIZATION_ROLE CC_DESIGN_PERSON_AND_ORGANIZATION_ASSIGNMENT APPROVAL
    APPROVAL_STATUS APPROVAL_ROLE APPROVAL_DATE_TIME APPROVAL_PERSON_ORGANIZATION CC_DESIGN_APPROVAL DATE_AND_TIME CALENDAR_DATE
    LOCAL_TIME COORDINATED_UNIVERSAL_TIME_OFFSET DATE_TIME_ROLE CC_DESIGN_DATE_AND_TIME_ASSIGNMENT SECURITY_CLASSIFICATION
    SECURITY_CLASSIFICATION_LEVEL CC_DESIGN_SECURITY_CLASSIFICATION
""".split())
# A file's words are what is left of its text once its enumerations' values (.T., .MILLI.) and its numbers (an instance's #12, a
# coordinate's 1.5E-07) are taken out: an entity's name, a typed value's, a user-defined entity's with its "!", and anything else.
_ENUMERATION = re.compile(rb"\.[A-Za-z_][A-Za-z0-9_]*\.")
_WORD_NUMBER = re.compile(rb"(?<![A-Za-z0-9_])[0-9]+(?:\.[0-9]*)?(?:[Ee][+-]?[0-9]+)?")
_WORD = re.compile(rb"!?[A-Za-z0-9_]+")
# The name OpenCASCADE's writer gives a product it was given no name for: the writer's, not the part's.
_PLACEHOLDER = re.compile(r"Open CASCADE STEP translator [0-9. ]*")


class PartMapRefused(ShapeError):
    """The file could not be read into a part map; the message says what was found."""


@dataclass
class _Face:
    tag: int
    body: int
    kind: str  # the kernel's surface type: Plane, Cylinder, Cone, Sphere, Torus, BSplineSurface, ...
    area: float
    centre: np.ndarray
    low: np.ndarray
    high: np.ndarray
    points: np.ndarray = field(default_factory=lambda: np.zeros((0, 3)))
    normals: np.ndarray = field(default_factory=lambda: np.zeros((0, 3)))  # outward, from the body
    uvs: np.ndarray = field(default_factory=lambda: np.zeros((0, 2)))
    curves: set[int] = field(default_factory=set)


@dataclass
class _Facing:
    a: int
    b: int
    thickness: list[float]  # the distances the points of `a` that reach `b` measured


@dataclass
class _Wall:
    body: int
    a: list[int]
    b: list[int]
    thickness: list[float]


def read_part_map(step_path: Path | str) -> dict:
    """The part map of a STEP file (see the module). Raises `PartMapRefused` with what was found for a file that is not a STEP file,
    states no length unit it can read, holds a number that cannot be a size, or holds no solid; `ShapeError` where Gmsh is not
    installed."""
    return _read(step_path, None)[0]


def read_part(step_path: Path | str, most_triangles: int = DRAWING_MOST_TRIANGLES) -> tuple[dict, dict]:
    """The part map of a STEP file and its drawing beside it (ADR-0167 amendment 3): each wall's side A as triangles and its edges as
    lines, from the same model the map is read from (`_tessellate`, `_drawing`). The map is `read_part_map`'s, unchanged; the drawing
    holds at most `most_triangles` and is coarsened to fit, never refused for its size. Refused as `read_part_map` refuses."""
    mapped, drawing = _read(step_path, most_triangles)
    assert drawing is not None
    return mapped, drawing


def _read(step_path: Path | str, most_triangles: int | None) -> tuple[dict, dict | None]:
    """The map, and the drawing when `most_triangles` is given."""
    path = Path(step_path)
    data = path.read_bytes()
    if not data.lstrip(b"\xef\xbb\xbf \t\r\n").startswith(HEADER):
        raise PartMapRefused("This is not a STEP file: a STEP file begins with ISO-10303-21;")
    try:
        plain, whole = _plain(data)
        factor, file_unit = _stated_unit(plain)
        if not whole:
            raise PartMapRefused(NOT_READ)
        _refuse_numbers(plain)
    except PlateStepRefused as exc:
        raise PartMapRefused(str(exc)) from None
    if path.suffix.lower() not in (".step", ".stp"):
        raise ShapeError("A STEP file's name ends in .step or .stp")

    gmsh = _gmsh()
    owned = not gmsh.isInitialized()
    if owned:
        gmsh.initialize()
    before = gmsh.option.getString("Geometry.OCCTargetUnit")
    labels = gmsh.option.getNumber("Geometry.OCCImportLabels")
    names = _names_safe(plain)
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.option.setNumber("General.Verbosity", 0)
        gmsh.option.setString("Geometry.OCCTargetUnit", "MM")  # the kernel converts every coordinate to millimetres as it reads
        # With labels the kernel reads the parts' names, and with them an assembly's documents, opening any other file one names: on
        # only for a file every word of which is a known entity that is no document (`_NAMES_SAFE`).
        gmsh.option.setNumber("Geometry.OCCImportLabels", 1 if names else 0)
        gmsh.model.add("part-map")
        try:
            with _quiet():
                gmsh.model.occ.importShapes(str(path), highestDimOnly=False)
            gmsh.model.occ.synchronize()
        except Exception as exc:  # the kernel's own failure: a plain refusal, the cause chained for the log
            raise PartMapRefused(NOT_READ) from exc
        if not gmsh.model.getEntities(2) and (unread := _unread_faces(plain)):
            named = _named(data, plain)  # faces no product names: read again from a copy that names their shape (amendment 17)
            if named is None:
                raise PartMapRefused(unread)
            names = False
            gmsh.option.setNumber("Geometry.OCCImportLabels", 0)
            gmsh.model.remove()
            gmsh.model.add("part-map")
            with tempfile.TemporaryDirectory() as folder:
                copy = Path(folder) / "named.step"
                copy.write_bytes(named)
                try:
                    with _quiet():
                        gmsh.model.occ.importShapes(str(copy), highestDimOnly=False)
                    gmsh.model.occ.synchronize()
                except Exception as exc:
                    raise PartMapRefused(NOT_READ) from exc
            if not gmsh.model.getEntities(2):
                raise PartMapRefused(unread)
        checked = _unit_checked(gmsh, plain, factor)  # before the map, which cuts the surfaces where they meet and adds corners
        try:
            mapped, drawing = _map(gmsh, names, most_triangles)
        except PartMapRefused:
            raise
        except Exception as exc:  # none of the kernel's words reach a refusal
            raise PartMapRefused("The file's shape could not be measured, so nothing was read from it") from exc
        mapped["file_unit"] = file_unit
        mapped["unit_checked"] = checked
        mapped["names_read"] = names
        return mapped, drawing
    finally:
        gmsh.option.setString("Geometry.OCCTargetUnit", before)
        gmsh.option.setNumber("Geometry.OCCImportLabels", labels)
        if owned:
            gmsh.finalize()
        else:
            gmsh.model.remove()


_FACE_STATED = re.compile(rb"=\s*(?:ADVANCED_FACE|FACE_SURFACE)\s*\(")


def _unread_faces(plain: bytes) -> str | None:
    """Why a file whose text states faces was read by the kernel as none, or None when it states none (then it holds no surface). The
    kernel reads a shape through the product that names it (a SHAPE_DEFINITION_REPRESENTATION); a file without one, as some older
    exporters write, is read as empty, and the refusal must not say the file holds no solid."""
    faces = len(_FACE_STATED.findall(plain))
    if not faces:
        return None
    why = ("" if b"SHAPE_DEFINITION_REPRESENTATION" in plain else
           ": no product in the file names the shape its faces make (it has no SHAPE_DEFINITION_REPRESENTATION), and a shape is read "
           "through the product that names it")
    return f"The file states {_count(faces, 'face')}, and none of them could be read{why}. Nothing was read from it"


# The representations that hold a shape's geometry, which a product names (`_named`); a bare SHAPE_REPRESENTATION is named only where
# the file holds none of these.
_HOLDS_SHAPE = re.compile(rb"#(\d+)\s*=\s*(ADVANCED_BREP_SHAPE_REPRESENTATION|FACETED_BREP_SHAPE_REPRESENTATION|"
                          rb"MANIFOLD_SURFACE_SHAPE_REPRESENTATION|GEOMETRICALLY_BOUNDED_SURFACE_SHAPE_REPRESENTATION|"
                          rb"SHAPE_REPRESENTATION)\s*\(")
_ENTITY_ID = re.compile(rb"#(\d+)\s*=")
_FILE_END = re.compile(rb"ENDSEC\s*;\s*END-ISO-10303-21\s*;\s*$")


def _named(data: bytes, plain: bytes) -> bytes | None:
    """A file whose faces no product names (no SHAPE_DEFINITION_REPRESENTATION, as some older exporters write it, `_unread_faces`) with
    a product added for each representation of its shape (ADR-0167 amendment 17): the kernel reads a shape only through the product
    that names it, and the product states nothing of the shape, only that it is a part. The products are nameless, each its own
    entities at numbers after the file's last, written before the file's data ends. None where a product names a shape already, the
    file holds no representation of one, or its text does not end as a file does."""
    if b"SHAPE_DEFINITION_REPRESENTATION" in plain or not _FILE_END.search(plain):
        return None
    held = [(int(n), kind) for n, kind in _HOLDS_SHAPE.findall(plain)]
    shapes = [n for n, kind in held if kind != b"SHAPE_REPRESENTATION"] or [n for n, _ in held]
    if not shapes or len(shapes) > MOST_BODIES:
        return None
    end = data.rfind(b"END-ISO-10303-21")
    end = data.rfind(b"ENDSEC", 0, end)
    if end < 0:
        return None
    at = 1 + max(int(n) for n in _ENTITY_ID.findall(plain))
    added = [f"#{at}=APPLICATION_CONTEXT('');", f"#{at + 1}=PRODUCT_CONTEXT('',#{at},'mechanical');",
             f"#{at + 2}=PRODUCT_DEFINITION_CONTEXT('',#{at},'design');"]
    for k, shape in enumerate(shapes):
        n = at + 3 + 5 * k
        added += [f"#{n}=PRODUCT('','','',(#{at + 1}));", f"#{n + 1}=PRODUCT_DEFINITION_FORMATION('','',#{n});",
                  f"#{n + 2}=PRODUCT_DEFINITION('','',#{n + 1},#{at + 2});", f"#{n + 3}=PRODUCT_DEFINITION_SHAPE('','',#{n + 2});",
                  f"#{n + 4}=SHAPE_DEFINITION_REPRESENTATION(#{n + 3},#{shape});"]
    return data[:end] + "\n".join(added).encode("ascii") + b"\n" + data[end:]


def _names_safe(plain: bytes) -> bool:
    """Whether every word of a file's text, as `_plain` leaves it, is one of `_NAMES_SAFE`: then its names may be read."""
    return set(_WORD.findall(_WORD_NUMBER.sub(b" ", _ENUMERATION.sub(b" ", plain)))) <= _NAMES_SAFE


def _unit_checked(gmsh, plain: bytes, factor: float) -> bool:
    """Whether the unit the text states was checked against the shape the kernel read: for one body, the largest distance between two
    of its corners as the text states them, times the unit, is the kernel's. An assembly places its bodies, which moves corners apart,
    and a file of more than `MOST_CORNERS` corners is not compared point by point: those are not checked, and the map says so. A check
    that fails refuses the file, as `plate_step` does."""
    solids = [tag for _, tag in gmsh.model.getEntities(3)]
    loose = _loose(gmsh, solids)
    if not ((len(solids) == 1 and not loose) or (not solids and len(_sheets(gmsh, loose)) == 1)):
        return False
    span = _span(plain)
    corners = [np.asarray(gmsh.model.getValue(0, tag, []), dtype=float) for _, tag in gmsh.model.getEntities(0)]
    if span is None or not 2 <= len(corners) <= MOST_CORNERS:
        return False
    at = np.asarray(corners)
    read = float(np.sqrt(((at[:, None, :] - at[None, :, :]) ** 2).sum(axis=2).max()))
    if abs(span * factor - read) > 1e-6 * read + 10 * SIZE_TOLERANCE_MM:
        raise PartMapRefused("The file's sizes could not be checked against the unit it states: the corner points in its text and the shape "
                             "read from it do not agree, so nothing was read from it")
    return True


# --------------------------------------------------------------------------------------------------------------------------- the map

def _map(gmsh, names: bool, most_triangles: int | None = None) -> tuple[dict, dict | None]:
    """The map, and with `most_triangles` its drawing: the surfaces are drawn before `_write_sheets` cuts them where they meet."""
    model = gmsh.model
    bodies = [tag for _, tag in model.getEntities(3)]
    surfaces = [tag for _, tag in model.getEntities(2)]
    if not surfaces:
        raise PartMapRefused(f"The file holds no solid and no surface, only {_count(len(model.getEntities(1)), 'curve')}. A part is read "
                             "from its solids and its surfaces")
    if len(bodies) > MOST_BODIES:
        raise PartMapRefused(f"The file holds {len(bodies)} solids; a part of at most {MOST_BODIES} is read")
    if len(surfaces) > MOST_FACES:
        raise PartMapRefused(f"The file holds {len(surfaces)} faces; a part of at most {MOST_FACES} is read")

    faces: dict[int, _Face] = {}
    faces_of: dict[int, list[int]] = {}
    for body in bodies:
        faces_of[body] = [abs(tag) for _, tag in model.getBoundary([(3, body)], combined=False, oriented=False)]
        for tag in faces_of[body]:
            if tag in faces:  # a face two solids share: the file's solids are glued into one; read with the first
                continue
            low, high = np.split(np.asarray(model.getBoundingBox(2, tag), dtype=float), 2)
            area, centre = _area_and_centre(gmsh, tag)
            faces[tag] = _Face(tag=tag, body=body, kind=model.getType(2, tag), area=area, centre=centre, low=low, high=high,
                               curves={abs(c) for _, c in model.getBoundary([(2, tag)], combined=False, oriented=False)})
            _sample(gmsh, faces[tag])
    loose = [tag for tag in surfaces if tag not in faces]
    sheets = _sheets(gmsh, loose)
    if len(bodies) + len(sheets) > MOST_BODIES:
        raise PartMapRefused(f"The file holds {len(bodies) + len(sheets)} bodies; a part of at most {MOST_BODIES} is read")

    by_curve: dict[int, set[int]] = defaultdict(set)
    for face in faces.values():
        for curve in face.curves:
            by_curve[curve].add(face.tag)

    facings = _facings(gmsh, faces, faces_of)
    walls = _walls(gmsh, _clusters(facings), faces, by_curve)
    named = _Names(gmsh) if names else None
    mapped = _write(gmsh, faces, faces_of, walls, by_curve, named)
    mapped["axes"] = _axes(gmsh)
    drawn = None
    own_sides = _drawn_sides(mapped, gmsh, faces)
    if most_triangles is not None:  # each solid wall's own side and every surface, as the file draws them
        drawn = _tessellate(gmsh, [tag for faces_drawn in own_sides.values() for tag in faces_drawn] + [t for tags in sheets for t in tags],
                            most_triangles)
    _write_sheets(gmsh, mapped, sheets, named)  # last: it cuts the surfaces where they meet
    mapped["axes"] = _along_the_plate(gmsh, mapped["axes"], mapped["walls"])
    describe(mapped)  # what each wall does and what the part is, from the map alone (part_roles.py)
    return mapped, None if drawn is None else _drawing(mapped, drawn, faces, most_triangles, own_sides)


def _axes(gmsh) -> list[dict]:
    """The part's own axes: the principal directions of points along all its curves, longest first, each with the part's size along
    it. A wing's first is its span; a part about as long one way as another has no first axis of its own, and its sizes say so."""
    model = gmsh.model
    points = []
    for _, curve in model.getEntities(1):
        low, high = model.getParametrizationBounds(1, curve)
        points.append(np.asarray(model.getValue(1, curve, list(np.linspace(low[0], high[0], 9))), dtype=float).reshape(-1, 3))
    spans, axes = _principal(np.vstack(points) if points else np.zeros((0, 3)))
    return [{"direction": _direction(axis), "size_mm": _mm(float(span))} for span, axis in zip(spans, axes, strict=True)]


def _along_the_plate(gmsh, axes: list[dict], walls: list[dict]) -> list[dict]:
    """The part's axes laid along its largest wall, on a part of flat walls whose largest has a straight side running its length and lies
    within `TURNED_BY_CUTS` of them. The principal directions of points along the curves turn with every hole that is off the middle: a
    400 by 250 mm plate with one 20 mm hole near a corner had its length 4.6 degrees off its own long sides, and with it 0 degrees of a
    layup nobody gave a direction. A part with a curved wall, or whose walls lie across its principal directions, keeps them."""
    if not walls or any((w.get("shape") or {}).get("is") != "flat" or not w.get("along") or not w.get("normal") for w in walls):
        return axes
    largest = max(walls, key=lambda w: w.get("area_mm2") or 0.0)
    along, normal = (np.asarray(largest[key], dtype=float) for key in ("along", "normal"))
    frame = np.asarray([along, np.cross(normal, along), normal])
    old = np.asarray([axis["direction"] for axis in axes], dtype=float)
    share = np.abs(old @ frame.T)
    nearest = np.argmax(share, axis=1)
    if len(set(nearest.tolist())) != 3 or share[np.arange(3), nearest].min() < math.cos(math.radians(TURNED_BY_CUTS)):
        return axes
    model, points, straight = gmsh.model, [], 0.0
    for _, curve in model.getEntities(1):
        low, high = model.getParametrizationBounds(1, curve)
        at = np.asarray(model.getValue(1, curve, list(np.linspace(low[0], high[0], 9))), dtype=float).reshape(-1, 3)
        points.append(at)
        if model.getType(1, curve) == "Line":
            way = at[-1] - at[0]
            if np.linalg.norm(np.cross(way, along)) <= 1e-6 * np.linalg.norm(way):
                straight = max(straight, float(np.linalg.norm(way)))
    if straight < 0.5 * float(largest["size_mm"][0]):
        return axes
    spans = np.ptp(np.vstack(points) @ frame.T, axis=0)
    order = sorted(nearest.tolist(), key=lambda k: -round(float(spans[k]), 6))  # as long one way as another: the order it had
    return [{"direction": _direction(_pointed(frame[k])), "size_mm": _mm(float(spans[k]))} for k in order]


def _sample(gmsh, face: _Face) -> None:
    """Points on the face, inside its trimmed outline, each with the normal pointing out of its body."""
    model = gmsh.model
    low, high = model.getParametrizationBounds(2, face.tag)
    for n in (GRID, FINER):
        uvs = [(low[0] + (i + 0.5) / n * (high[0] - low[0]), low[1] + (j + 0.5) / n * (high[1] - low[1])) for i in range(n) for j in range(n)]
        kept = [uv for uv in uvs if model.isInside(2, face.tag, list(uv), parametric=True)]
        if len(kept) >= FEWEST:
            break
    if not kept:
        return
    flat = [value for uv in kept for value in uv]
    points = np.asarray(model.getValue(2, face.tag, flat), dtype=float).reshape(-1, 3)
    normals = np.asarray(model.getNormal(face.tag, flat), dtype=float).reshape(-1, 3)
    normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-300)
    # The kernel's normal follows the face's own orientation; out of the body is the way the body is not.
    reach = max(float(np.linalg.norm(face.high - face.low)), 1.0) * 1e-4
    probe = points[len(points) // 2] - reach * normals[len(points) // 2]
    if not model.isInside(3, face.body, list(probe)):
        normals = -normals
    face.points, face.normals, face.uvs = points, normals, np.asarray(kept, dtype=float)


def _facings(gmsh, faces: dict[int, _Face], faces_of: dict[int, list[int]]) -> list[_Facing]:
    """For each face, the faces across the material from it and the thicknesses its points measured to each (see the module)."""
    model = gmsh.model
    cos = math.cos(ANGLE)
    found: list[_Facing] = []
    for body, tags in faces_of.items():
        own = [faces[tag] for tag in tags if faces[tag].body == body]
        for face in own:
            if not len(face.points):
                continue
            # A wall is at most its width over `SLENDER` thick, and its width is at most the face's largest extent.
            reach = float(np.max(face.high - face.low)) / SLENDER + SIZE_TOLERANCE_MM
            near = [other for other in own if other.tag != face.tag and _boxes_meet(face, other, reach)]
            hits: dict[int, list[float]] = defaultdict(list)
            for point, normal in zip(face.points, face.normals, strict=True):
                best: tuple[float, int] | None = None
                for other in near:
                    reached, uv = model.getClosestPoint(2, other.tag, list(point))
                    reached = np.asarray(reached, dtype=float)
                    step = reached - point
                    distance = float(np.linalg.norm(step))
                    if distance <= SIZE_TOLERANCE_MM or distance > reach or (best is not None and distance >= best[0]):
                        continue
                    if float(np.dot(step / distance, -normal)) < cos:
                        continue
                    if not model.isInside(2, other.tag, list(uv), parametric=True):
                        continue
                    back = np.asarray(model.getNormal(other.tag, list(uv)), dtype=float)
                    back /= max(float(np.linalg.norm(back)), 1e-300)
                    if abs(float(np.dot(back, normal))) < cos:
                        continue
                    if not all(model.isInside(3, body, list(point + step * k / (BETWEEN + 1))) for k in range(1, BETWEEN + 1)):
                        continue
                    best = (distance, other.tag)
                if best is not None:
                    hits[best[1]].append(best[0])
            for other, thickness in hits.items():
                if len(thickness) >= FACING_SHARE * len(face.points):
                    found.append(_Facing(a=face.tag, b=other, thickness=thickness))
    return found


def _boxes_meet(face: _Face, other: _Face, reach: float) -> bool:
    return bool(np.all(other.low <= face.high + reach) and np.all(other.high >= face.low - reach))


def _same(a: list[float], b: list[float]) -> bool:
    """Whether two sets of thicknesses are one wall's: their ranges overlap, within `SAME_THICKNESS` of the larger."""
    slack = SAME_THICKNESS * max(max(a), max(b)) + SIZE_TOLERANCE_MM
    return min(a) <= max(b) + slack and min(b) <= max(a) + slack


def _clusters(facings: list[_Facing]) -> list[list[_Facing]]:
    """Facings that share a face and agree on the thickness, gathered: each gathering is one candidate wall."""
    parent = list(range(len(facings)))

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    by_face: dict[int, list[int]] = defaultdict(list)
    for i, facing in enumerate(facings):
        by_face[facing.a].append(i)
        by_face[facing.b].append(i)
    for indices in by_face.values():
        for i in indices:
            for j in indices:
                if i < j and _same(facings[i].thickness, facings[j].thickness):
                    parent[root(i)] = root(j)
    gathered: dict[int, list[_Facing]] = defaultdict(list)
    for i, facing in enumerate(facings):
        gathered[root(i)].append(facing)
    return list(gathered.values())


def _sides(cluster: list[_Facing]) -> tuple[list[int], list[int]] | None:
    """The cluster's faces split into its two sides: a face and the faces it faces are on opposite sides. None when they cannot be
    split so (a face would be on both sides)."""
    links: dict[int, set[int]] = defaultdict(set)
    for facing in cluster:
        links[facing.a].add(facing.b)
        links[facing.b].add(facing.a)
    side: dict[int, int] = {}
    for start in sorted(links):
        if start in side:
            continue
        side[start] = 0
        queue = [start]
        while queue:
            at = queue.pop()
            for other in links[at]:
                if other not in side:
                    side[other] = 1 - side[at]
                    queue.append(other)
                elif side[other] == side[at]:
                    return None
    return sorted(t for t, s in side.items() if s == 0), sorted(t for t, s in side.items() if s == 1)


def _extents(points: np.ndarray) -> np.ndarray:
    """The extents of a cloud of points along its own principal directions, largest first."""
    return _principal(points)[0]


def _principal(points: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The extents of a cloud of points along its own principal directions, largest first, and those directions (rows), each turned
    to point the way of its largest coordinate so that the same shape gives the same directions."""
    if len(points) < 2:
        return np.zeros(3), np.eye(3)
    centred = points - points.mean(axis=0)
    _, _, axes = np.linalg.svd(centred, full_matrices=False)
    axes = np.vstack([axes, np.cross(axes[0], axes[1])]) if len(axes) == 2 else axes
    spans = np.ptp(centred @ axes.T, axis=0)
    order = np.argsort(-spans, kind="stable")
    axes = np.asarray([_pointed(axes[i]) for i in order])
    return spans[order], axes


def _runs(points: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """A curved wall's extents and the direction of the largest: the way it runs."""
    spans, axes = _principal(points)
    return spans, axes[0]


def _direction(direction: np.ndarray) -> list[float]:
    """A unit direction as the map writes it."""
    return [round(float(v), 9) + 0.0 for v in direction]


def _pointed(direction: np.ndarray) -> np.ndarray:
    """A direction or its opposite, whichever has its largest coordinate positive: a line's direction stated one way."""
    direction = np.asarray(direction, dtype=float) / np.linalg.norm(direction)
    return direction if direction[int(np.argmax(np.abs(direction)))] > 0 else -direction


def _rectangle(gmsh, points: np.ndarray, tags: list[int], faces: dict[int, _Face]) -> np.ndarray:
    """A flat side's length and width: the sides of the smallest rectangle in its plane around it, turned to one of its straight edges
    or to its principal directions. A square's principal directions are any two, so the edges are tried too."""
    return _rectangle_along(gmsh, points, tags, faces)[0]


def _rectangle_along(gmsh, points: np.ndarray, tags: list[int], faces: dict[int, _Face],
                     also: list[int] = ()) -> tuple[np.ndarray, np.ndarray]:
    """`_rectangle`, and the direction of the rectangle's longer side: the way the wall runs. The curves of the faces `also` (a
    wall's other side, `_both_sides`) are measured too; the plane is the faces `tags`'."""
    normal = np.mean(np.vstack([faces[t].normals for t in tags if len(faces[t].normals)]), axis=0)
    tags = list(tags) + [t for t in also if t not in tags]
    normal /= np.linalg.norm(normal)
    helper = np.eye(3)[int(np.argmin(np.abs(normal)))]
    u = np.cross(normal, helper)
    u /= np.linalg.norm(u)
    v = np.cross(normal, u)
    flat = np.column_stack([points @ u, points @ v])
    curves = sorted({curve for tag in tags for curve in faces[tag].curves})
    free = any(gmsh.model.getType(1, curve) not in ("Line", "Circle") for curve in curves)
    if free:
        # An outline of free curves (an airfoil): the file's axes and its sampled points' principal direction turn with the file or
        # with where its samples fell, so its box is turned only to its straight edges or to its longest reach, the line between its
        # two points farthest apart (an airfoil's chord, near enough), found on the curves themselves, and each box is measured on
        # them too: the box is the shape's own wherever the file lies, and the wall runs along its chord.
        directions = [_longest_reach(gmsh, curves, u, v)]
    else:
        directions = [np.asarray([1.0, 0.0])]
        centred = flat - flat.mean(axis=0)
        _, _, principal = np.linalg.svd(centred, full_matrices=False)
        directions.append(principal[0])
    for tag in tags:
        for curve in faces[tag].curves:
            if gmsh.model.getType(1, curve) == "Line":
                low, high = gmsh.model.getParametrizationBounds(1, curve)
                ends = np.asarray(gmsh.model.getValue(1, curve, [low[0], high[0]]), dtype=float).reshape(2, 3)
                along = ends[1] - ends[0]
                d = np.asarray([along @ u, along @ v])
                if np.linalg.norm(d) > SIZE_TOLERANCE_MM:
                    directions.append(d / np.linalg.norm(d))
    def reach(way: np.ndarray) -> float:
        return _reach(gmsh, curves, way[0] * u + way[1] * v) if free else float(np.ptp(flat @ way))

    best = None
    for d in directions:
        across = np.asarray([-d[1], d[0]])
        sides = sorted(((reach(d), d), (reach(across), across)), key=lambda side: -side[0])
        if best is None or sides[0][0] * sides[1][0] < best[0][0] * best[1][0] - 1e-12:
            best = sides
    (_, along), (_, across) = best
    # the box is chosen on the sampled points; its sides are then measured on the curves themselves, so that a round or curved
    # outline's size does not depend on where its samples fell (ADR-0226)
    length, width = (_reach(gmsh, curves, way[0] * u + way[1] * v) for way in (along, across))
    return np.asarray([length, width, 0.0]), _pointed(along[0] * u + along[1] * v)


def _area_and_centre(gmsh, tag: int) -> tuple[float, np.ndarray]:
    """A face's area and the centre of it. The kernel integrates over a face with a fixed rule along each of its curves, which is exact
    for lines and circles but not for a long free curve (a spline through many points, an airfoil's): a flat face bounded by one is
    integrated here along its curves instead (Green's theorem, `FREE_SPANS` stretches of each curve, `GAUSS_POINTS` Gauss points in
    each), so that its area and centre do not depend on how the file splits its outline into curves."""
    model = gmsh.model
    boundary = model.getBoundary([(2, tag)], combined=False, oriented=True)
    if model.getType(2, tag) != "Plane" or all(model.getType(1, abs(c)) in ("Line", "Circle") for _, c in boundary):
        return float(model.occ.getMass(2, tag)), np.asarray(model.occ.getCenterOfMass(2, tag), dtype=float)
    low, high = model.getParametrizationBounds(2, tag)
    normal = np.asarray(model.getNormal(tag, [(low[0] + high[0]) / 2, (low[1] + high[1]) / 2]), dtype=float)
    normal /= np.linalg.norm(normal)
    u = np.cross(normal, np.eye(3)[int(np.argmin(np.abs(normal)))])
    u /= np.linalg.norm(u)
    v = np.cross(normal, u)
    origin = None
    nodes, weights = np.polynomial.legendre.leggauss(GAUSS_POINTS)
    area = moment_u = moment_v = 0.0
    for _, signed in boundary:
        curve = abs(signed)
        first, last = (float(b[0]) for b in model.getParametrizationBounds(1, curve))
        edges = np.linspace(first, last, FREE_SPANS + 1)
        half = np.diff(edges)[:, None] / 2
        ts = ((edges[:-1, None] + edges[1:, None]) / 2 + half * nodes[None, :]).ravel()
        w = (half * weights[None, :]).ravel() * (1.0 if signed > 0 else -1.0)
        points = np.asarray(model.getValue(1, curve, list(ts)), dtype=float).reshape(-1, 3)
        ways = np.asarray(model.getDerivative(1, curve, list(ts)), dtype=float).reshape(-1, 3)
        if origin is None:
            origin = points[0]
        x, y = (points - origin) @ u, (points - origin) @ v
        dx, dy = ways @ u, ways @ v
        area += float(np.sum(w * (x * dy - y * dx))) / 2
        moment_u += float(np.sum(w * x * x * dy)) / 2
        moment_v -= float(np.sum(w * y * y * dx)) / 2
    return abs(area), origin + moment_u / area * u + moment_v / area * v


def _longest_reach(gmsh, curves: list[int], u: np.ndarray, v: np.ndarray) -> np.ndarray:
    """The way, in a plane's axes u and v, from one to the other of the two points of curves farthest apart: found among the corners of
    the hull of the curves sampled at `HULL_SAMPLES` points each, then each point sought again closer along its curve, farthest from
    the other (as `_reach` seeks a curve's farthest point), `REACH_ROUNDS` times."""
    from scipy.spatial import ConvexHull

    model = gmsh.model
    where, points = [], []
    for curve in curves:
        low, high = (float(b[0]) for b in model.getParametrizationBounds(1, curve))
        ts = np.linspace(low, high, HULL_SAMPLES)
        points.append(np.asarray(model.getValue(1, curve, list(ts)), dtype=float).reshape(-1, 3))
        where += [(curve, float(t), low, high) for t in ts]
    points = np.vstack(points)
    flat = np.column_stack([points @ u, points @ v])
    corners = ConvexHull(flat).vertices
    apart = np.linalg.norm(flat[corners][:, None, :] - flat[corners][None, :, :], axis=2)
    i, j = np.unravel_index(int(np.argmax(apart)), apart.shape)
    ends = [[where[corners[i]], flat[corners[i]]], [where[corners[j]], flat[corners[j]]]]

    def sought(end: list, other: np.ndarray) -> None:
        (curve, t, low, high), _ = end
        step = (high - low) / (HULL_SAMPLES - 1)
        for _ in range(REACH_ROUNDS):
            ts = np.clip(np.linspace(t - step, t + step, REACH_SAMPLES), low, high)
            found = np.asarray(model.getValue(1, curve, list(ts)), dtype=float).reshape(-1, 3)
            at = np.column_stack([found @ u, found @ v])
            k = int(np.argmax(np.linalg.norm(at - other, axis=1)))
            t, step = float(ts[k]), 2 * step / (REACH_SAMPLES - 1)
            end[:] = [(curve, t, low, high), at[k]]

    for _ in range(2):
        sought(ends[0], ends[1][1])
        sought(ends[1], ends[0][1])
    way = ends[1][1] - ends[0][1]
    return way / np.linalg.norm(way)


def _reach(gmsh, curves: list[int], way: np.ndarray) -> float:
    """How far curves reach along `way`, largest less least: each curve's farthest point each way found by sampling it and sampling
    again closer round its best sample (`REACH_SAMPLES`, `REACH_ROUNDS` times), so to a fraction of a nanometre on any smooth curve."""
    model = gmsh.model
    most, least = -math.inf, math.inf
    for curve in curves:
        low, high = (float(v[0]) for v in model.getParametrizationBounds(1, curve))
        for sign in (1.0, -1.0):
            best = -math.inf
            brackets = [(low, high)]
            for _ in range(REACH_ROUNDS):
                found = []
                for left, right in brackets:
                    ts = np.linspace(left, right, REACH_SAMPLES)
                    values = sign * (np.asarray(model.getValue(1, curve, list(ts)), dtype=float).reshape(-1, 3) @ way)
                    k = int(np.argmax(values))
                    found.append((float(values[k]), ts, k))
                value, ts, k = max(found, key=lambda f: f[0])
                best = max(best, value)
                last = len(ts) - 1
                brackets = [(ts[max(k - 1, 0)], ts[min(k + 1, last)])]
                if k in (0, last) and len(found) == 1 and (ts[0], ts[-1]) == (low, high):  # a closed curve's best may lie past its seam
                    brackets.append((ts[last - 1], ts[last]) if k == 0 else (ts[0], ts[1]))
            if sign > 0:
                most = max(most, best)
            else:
                least = min(least, -best)
    return most - least if curves else 0.0


def _outline(gmsh, tags: list[int], faces: dict[int, _Face]) -> np.ndarray:
    """Points on the boundary curves and the sample points of a side of a wall: what its extents are measured on."""
    model = gmsh.model
    points = [faces[tag].points for tag in tags if len(faces[tag].points)]
    for tag in tags:
        for curve in faces[tag].curves:
            low, high = model.getParametrizationBounds(1, curve)
            ts = list(np.linspace(low[0], high[0], 9))
            points.append(np.asarray(model.getValue(1, curve, ts), dtype=float).reshape(-1, 3))
    return np.vstack(points) if points else np.zeros((0, 3))


def _walls(gmsh, clusters: list[list[_Facing]], faces: dict[int, _Face], by_curve: dict[int, set[int]]) -> list[_Wall]:
    """The walls among the candidates, thinnest first (see the module). A candidate too short to be a wall on its own is still one when
    it runs on smoothly, at the same thickness, from a wall: the bend between two legs of a bracket is a few millimetres of arc, and part
    of one sheet with them."""
    candidates = []
    for cluster in clusters:
        split = _sides(cluster)
        if split is None:
            continue
        thickness = [t for facing in cluster for t in facing.thickness]
        candidates.append(_Wall(body=faces[cluster[0].a].body, a=split[0], b=split[1], thickness=thickness))
    candidates.sort(key=lambda c: float(np.median(c.thickness)))
    taken: list[_Wall] = []
    edge_faces: set[int] = set()
    waiting: list[_Wall] = []
    for wall in candidates:
        if edge_faces & set(wall.a + wall.b):
            continue
        if _extents(_outline(gmsh, wall.a, faces))[1] < SLENDER * max(wall.thickness):  # its width, measured to its outline
            waiting.append(wall)
            continue
        taken.append(wall)
        edge_faces.update(_edges_of(wall, faces, by_curve))
    grew = True
    while grew:
        grew = False
        for wall in list(waiting):
            if edge_faces & set(wall.a + wall.b) or not any(_runs_on(gmsh, wall, other, faces) for other in taken):
                continue
            waiting.remove(wall)
            taken.append(wall)
            edge_faces.update(_edges_of(wall, faces, by_curve))
            grew = True
    return taken


def _runs_on(gmsh, wall: _Wall, other: _Wall, faces: dict[int, _Face]) -> bool:
    """Whether a wall runs on smoothly from another at the same thickness: a face of each side meets a face of the same side of the
    other along a curve, the two faces' normals agreeing there."""
    if wall.body != other.body or not _same(wall.thickness, other.thickness):
        return False
    meets = 0
    for mine, theirs in ((wall.a, other.a), (wall.a, other.b), (wall.b, other.a), (wall.b, other.b)):
        for one in mine:
            for two in theirs:
                shared = faces[one].curves & faces[two].curves
                if shared and _angle(gmsh, min(shared), one, two) <= SMOOTH_DEGREES:
                    meets += 1
    return meets >= 2


def _edges_of(wall: _Wall, faces: dict[int, _Face], by_curve: dict[int, set[int]]) -> set[int]:
    """The faces that run through the wall's thickness: each meets a face of one side and a face of the other."""
    def touching(tags: list[int]) -> set[int]:
        return {other for tag in tags for curve in faces[tag].curves for other in by_curve[curve]} - set(tags)

    return (touching(wall.a) & touching(wall.b)) - set(wall.a) - set(wall.b)


# ---------------------------------------------------------------------------------------------------------------------- the writing

def _write(gmsh, faces: dict[int, _Face], faces_of: dict[int, list[int]], walls: list[_Wall], by_curve: dict[int, set[int]],
           named: _Names | None) -> dict:
    model = gmsh.model
    body_ids = {body: f"B{n}" for n, body in enumerate(sorted(faces_of, key=lambda b: -float(model.occ.getMass(3, b))), start=1)}
    counted: dict[int, int] = defaultdict(int)
    for wall in walls:
        for tag in wall.a + wall.b:
            counted[tag] += 1
    shared = frozenset(tag for tag, n in counted.items() if n > 1)
    partial = {id(wall): _partial(gmsh, wall, faces, shared) for wall in walls}
    walls = sorted(walls, key=lambda w: (int(body_ids[w.body][1:]), -_area(w, faces, partial[id(w)])))
    wall_ids = {id(wall): f"W{n}" for n, wall in enumerate(walls, start=1)}
    ends: dict[int, int] = defaultdict(int)  # a face through the thickness of several walls: one end face of a tee, an angle, a box
    for wall in walls:
        for tag in _edges_of(wall, faces, by_curve):
            ends[tag] += 1
    common_ends = frozenset(tag for tag, n in ends.items() if n > 1)
    explained: set[int] = set()
    written_walls = []
    for wall in walls:
        a, b = _outer_first(wall, faces)
        wall.a, wall.b = a, b
        edges = sorted(_edges_of(wall, faces, by_curve))
        own = _own_side(wall, partial[id(wall)])
        holes, sides = _holes(gmsh, wall, edges, faces, by_curve, own, _mid_shift(wall, faces, partial[id(wall)]), common_ends)
        explained.update(wall.a + wall.b + edges)
        thickness = np.asarray(wall.thickness)
        mean = float(thickness.mean())
        constant = float(thickness.max() - thickness.min()) <= SAME_THICKNESS * float(thickness.max()) + SIZE_TOLERANCE_MM
        outline = _outline(gmsh, own, faces)
        spans, along = _runs(outline) if _bent(wall, faces) else _rectangle_along(gmsh, outline, own, faces)
        loops = None
        area, centre = _area(wall, faces, partial[id(wall)]), _wall_centre(wall, faces, partial[id(wall)])
        if not _bent(wall, faces):  # a flat wall's outline at its mid-surface, each piece named by the edge or hole it bounds
            labels = {curve: entry["id"] for entry in sides for curve in faces[entry["face"]].curves}
            labels.update({curve: hole["id"] for hole in holes for tag in hole["faces"] for curve in faces[tag].curves})
            normal = np.asarray(_normal(wall, faces), dtype=float)
            normal /= np.linalg.norm(normal)
            loops = _loops(gmsh, own, faces, centre, normal, labels)
            both = None if shared & set(wall.a + wall.b) else _both_sides(gmsh, wall, edges, faces, by_curve, centre, normal)
            whole = None if both is None else _closed(gmsh, both, normal, labels)
            measured = None if whole is None else _measured(whole, centre, normal)
            if measured is not None and measured[0] > sum(faces[t].area for t in own) * (1 + 1e-9) + SIZE_TOLERANCE_MM:
                loops, (area, centre) = whole, measured  # stood on from both sides: the two sides' outline together
                both_outlines = np.vstack([_outline(gmsh, wall.a, faces), _outline(gmsh, wall.b, faces)])
                spans, along = _rectangle_along(gmsh, both_outlines, own, faces, also=wall.a + wall.b)
                _edges_measured(sides, whole)
        written_walls.append({
            "id": wall_ids[id(wall)],
            "body": body_ids[wall.body],
            "name": named.common(2, wall.a + wall.b) if named else None,
            "drawn_as": "solid",
            "thickness_mm": _mm(mean) if constant else None,
            "thickness_range_mm": [_mm(float(thickness.min())), _mm(float(thickness.max()))],
            "constant_thickness": constant,
            "shape": _shape(gmsh, wall, faces, float(spans[0])),
            "area_mm2": _mm(area),
            "size_mm": [_mm(float(spans[0])), _mm(float(spans[1]))],
            "along": _direction(along),
            "centre_mm": _point(centre),
            "normal": _normal(wall, faces),
            "side_a": {"faces": wall.a, "is": "outer" if _bent(wall, faces) else "upward"},
            "side_b": {"faces": wall.b},
            "edges": sides,
            "holes": holes,
            "loops": loops,
        })
    joins = _joins(gmsh, walls, wall_ids, faces, by_curve)
    for written in written_walls:
        joined = [join["with"] for join in joins if join["wall"] == written["id"]] + [join["wall"] for join in joins if join["with"] == written["id"]]
        written["joins"] = sorted(joined, key=lambda w: int(w[1:]))
    written_bodies = []
    for body, ident in sorted(body_ids.items(), key=lambda item: int(item[1][1:])):
        own = [tag for tag in faces_of[body] if faces[tag].body == body]
        low, high = np.split(np.asarray(model.getBoundingBox(3, body), dtype=float), 2)
        other = [tag for tag in own if tag not in explained]
        written_bodies.append({
            "id": ident,
            "name": named.of(3, body) if named else None,
            "volume_mm3": _mm(float(model.occ.getMass(3, body))),
            "centre_mm": _point(np.asarray(model.occ.getCenterOfMass(3, body), dtype=float)),
            "box_mm": [_point(low), _point(high)],
            "walls": [w["id"] for w in written_walls if w["body"] == ident],
            "faces": len(own),
            "faces_not_read": [{"face": tag, "kind": faces[tag].kind, "area_mm2": _mm(faces[tag].area)} for tag in other],
            "is": "walls" if not other else ("block" if not any(w["body"] == ident for w in written_walls) else "walls and more"),
        })
    return {
        "schema": SCHEMA,
        "name": named.assembly if named else None,
        "bodies": written_bodies,
        "walls": written_walls,
        "wall_joins": joins,
        "body_joins": _touching(gmsh, faces_of, faces, body_ids),
        "limits": {"slender": SLENDER, "taper_degrees": math.degrees(ANGLE), "smooth_degrees": SMOOTH_DEGREES},
    }


def _area(wall: _Wall, faces: dict[int, _Face], partial: list[int] | None = None) -> float:
    """A wall's area at its mid-surface: the mean of its two sides' (exact for a flat wall and for a bend, whose sides' areas grow with
    the radius). A side that is not the whole wall (`_partial`: a face another wall shares, under a step in thickness, is wider than
    this wall; a side other walls stand on lacks their feet) is not counted: the other side's area alone is taken then."""
    area_a, area_b = (sum(faces[t].area for t in side) for side in (wall.a, wall.b))
    if partial is wall.a:
        return area_b
    if partial is wall.b:
        return area_a
    return (area_a + area_b) / 2


def _centre(tags: list[int], faces: dict[int, _Face]) -> np.ndarray:
    weights = np.asarray([faces[t].area for t in tags])
    return np.average(np.asarray([faces[t].centre for t in tags]), axis=0, weights=weights)


def _partial(gmsh, wall: _Wall, faces: dict[int, _Face], shared: frozenset[int]) -> list[int] | None:
    """The side of a wall that is not the whole of it, or None. A side with a face another wall shares (the one face across a step in
    thickness), while the other side's faces are its own. Or, on a flat wall, a side other walls stand on, while the other side is
    whole (ADR-0167 amendment 12): a web's foot on a tee's flange cuts the flange's side into pieces apart, or a hole in it where the
    web stops short of the flange's ends, so that side is bounded by more loops than the other; the foot is no hole and no edge of
    the flange, whose material runs on under it."""
    if shared & set(wall.a) and not shared & set(wall.b):
        return wall.a
    if shared & set(wall.b) and not shared & set(wall.a):
        return wall.b
    if _bent(wall, faces):
        return None
    loops_a, loops_b = (_loop_count(gmsh, side, faces) for side in (wall.a, wall.b))
    return wall.a if loops_a > loops_b else wall.b if loops_b > loops_a else None


def _loop_count(gmsh, side: list[int], faces: dict[int, _Face]) -> int:
    """How many closed loops bound a side's faces together: its outline's, one for each hole, and one for each piece apart."""
    count: dict[int, int] = defaultdict(int)
    for tag in side:
        for curve in faces[tag].curves:
            count[curve] += 1
    bounding = [curve for curve, n in count.items() if n == 1]
    parent = {curve: curve for curve in bounding}

    def root(curve: int) -> int:
        while parent[curve] != curve:
            parent[curve] = parent[parent[curve]]
            curve = parent[curve]
        return curve

    at_point: dict[int, list[int]] = defaultdict(list)
    for curve in bounding:
        for point in gmsh.model.getAdjacencies(1, curve)[1]:
            at_point[int(point)].append(curve)
    for curves in at_point.values():
        for curve in curves[1:]:
            parent[root(curve)] = root(curves[0])
    return len({root(curve) for curve in bounding})


def _own_side(wall: _Wall, partial: list[int] | None = None) -> list[int]:
    """The side a wall's size, centre and edges are measured on: side A, unless side A is not the whole wall (`_partial`); then side
    B, which is."""
    return wall.b if partial is wall.a else wall.a


def _inward(wall: _Wall, faces: dict[int, _Face], side: list[int]) -> np.ndarray:
    """From a flat wall's side to its mid-surface: half its thickness into the material (a face's normals point out of it)."""
    normal = np.mean(np.vstack([faces[t].normals for t in side if len(faces[t].normals)]), axis=0)
    return -normal / np.linalg.norm(normal) * float(np.mean(wall.thickness)) / 2


def _mid_shift(wall: _Wall, faces: dict[int, _Face], partial: list[int] | None = None) -> np.ndarray | None:
    """From a flat wall's own side to its mid-surface, when its other side is not the whole wall (`_partial`): half its thickness
    into the material. None otherwise: the mean of the two sides is the mid-surface then."""
    if _bent(wall, faces) or partial is None:
        return None
    return _inward(wall, faces, _own_side(wall, partial))


def _wall_centre(wall: _Wall, faces: dict[int, _Face], partial: list[int] | None = None) -> np.ndarray:
    """A wall's centre at its mid-surface: the mean of its two sides' centres; or, when one side is not the whole wall (`_partial`: a
    face other walls share, a step in thickness; a side other walls stand on), the centre of its own side moved half its thickness
    into the material."""
    shift = _mid_shift(wall, faces, partial)
    if shift is None:
        return (_centre(wall.a, faces) + _centre(wall.b, faces)) / 2
    return _centre(_own_side(wall, partial), faces) + shift


def _bent(wall: _Wall, faces: dict[int, _Face]) -> bool:
    return any(faces[t].kind != "Plane" for t in wall.a + wall.b)


def _outer_first(wall: _Wall, faces: dict[int, _Face]) -> tuple[list[int], list[int]]:
    """Side A is the outer side of a bent wall (the larger) and the side facing up of a flat one: +z, else +y, else +x."""
    area_a, area_b = (sum(faces[t].area for t in side) for side in (wall.a, wall.b))
    if _bent(wall, faces) and abs(area_a - area_b) > 1e-9 * max(area_a, area_b):
        return (wall.a, wall.b) if area_a > area_b else (wall.b, wall.a)
    facing = np.mean(np.vstack([faces[t].normals for t in wall.a if len(faces[t].normals)]), axis=0)
    for axis in (2, 1, 0):
        if abs(facing[axis]) > 1e-6:
            return (wall.a, wall.b) if facing[axis] > 0 else (wall.b, wall.a)
    return wall.a, wall.b


def _shape(gmsh, wall: _Wall, faces: dict[int, _Face], span: float) -> dict:
    """Flat, curved one way (a bend, a tube, a cone) or curved both ways (a dome, a blade), from the principal curvatures of side A."""
    model = gmsh.model
    largest: list[float] = []
    smallest: list[float] = []
    for tag in wall.a:
        face = faces[tag]
        if not len(face.uvs):
            continue
        k1, k2, *_ = model.getPrincipalCurvatures(tag, [v for uv in face.uvs for v in uv])
        for one, two in zip(k1, k2, strict=True):
            big, small = sorted((abs(one), abs(two)), reverse=True)
            largest.append(big)
            smallest.append(small)
    flat_below = 1e-6 / max(span, 1e-9)
    if not largest or max(largest) <= flat_below:
        return {"is": "flat"}
    radii = [1 / k for k in largest if k > flat_below]
    if max(smallest) <= flat_below:
        return {"is": "curved one way", "radius_mm": [_mm(min(radii)), _mm(max(radii))]}
    return {"is": "curved both ways", "radius_mm": [_mm(min(radii)), _mm(max(radii))]}


def _normal(wall: _Wall, faces: dict[int, _Face]) -> list[float] | None:
    """The way side A faces, for a flat wall; None for a bent one."""
    if _bent(wall, faces):
        return None
    normal = np.mean(np.vstack([faces[t].normals for t in wall.a if len(faces[t].normals)]), axis=0)
    return [round(float(v), 9) + 0.0 for v in normal / np.linalg.norm(normal)]


def _holes(gmsh, wall: _Wall, edges: list[int], faces: dict[int, _Face], by_curve: dict[int, set[int]], own: list[int] | None = None,
           shift: np.ndarray | None = None, common: frozenset[int] = frozenset()) -> tuple[list[dict], list[dict]]:
    """A wall's through-thickness faces split into its holes (their faces meet its own side, `_own_side`, on an inner loop of its
    outline) and its edges. A hole made of several faces is one hole; a round one is stated by its diameter, any other by its extents.
    An edge's length is where its face meets the own side; its centre is its face's, or, on a wall one of whose sides is not the
    whole wall (`shift`, `_mid_shift`), the middle of that meeting moved to the mid-surface, since the edge's face may run past the
    wall. So too where the edge's face is one other walls' edges share (`common`: the one end face of a tee, an angle or a box beam,
    ADR-0167 amendment 12), the middle moved half the flat wall's thickness into it."""
    model = gmsh.model
    own = wall.a if own is None else own
    inner: set[int] = set()
    for tag in own:
        _, loops = model.occ.getCurveLoops(tag)
        loops = [{abs(int(c)) for c in loop} for loop in loops]
        if len(loops) > 1:
            outer = max(loops, key=lambda loop: _curve_extent(gmsh, loop))
            for loop in loops:
                if loop is not outer:
                    inner.update(loop)
    side_a = set(own)
    hole_faces = [tag for tag in edges if any(curve in inner and by_curve[curve] & side_a for curve in faces[tag].curves)]
    groups: list[set[int]] = []
    for tag in hole_faces:
        joined = [group for group in groups if any(faces[tag].curves & faces[other].curves for other in group)]
        merged = {tag}.union(*joined) if joined else {tag}
        groups = [group for group in groups if group not in joined] + [merged]
    holes = []
    for n, group in enumerate(sorted(groups, key=lambda g: min(g)), start=1):
        rim = [curve for tag in group for curve in faces[tag].curves if curve in inner and by_curve[curve] & side_a]
        points = _curve_points(gmsh, rim)
        centre = points.mean(axis=0)
        radius = _one_cylinder(gmsh, sorted(group), faces)
        hole = {"id": f"H{n}", "faces": sorted(group), "centre_mm": _point(centre)}
        if radius is not None:
            hole.update({"is": "round", "diameter_mm": _mm(2 * radius)})
        else:
            centre, spans = _rim(gmsh, rim)
            hole.update({"centre_mm": _point(centre), "is": "other", "size_mm": [_mm(float(spans[0])), _mm(float(spans[1]))]})
        holes.append(hole)
    in_holes = {tag for group in groups for tag in group}
    sides = []
    for n, tag in enumerate(sorted(t for t in edges if t not in in_holes), start=1):
        shared = [curve for curve in faces[tag].curves if by_curve[curve] & side_a]
        face = faces[tag]
        centre = face.centre if shift is None or not shared else _curve_points(gmsh, shared).mean(axis=0) + shift
        if shift is None and shared and tag in common and not _bent(wall, faces):
            centre = _curve_centre(gmsh, shared) + _inward(wall, faces, own)
        if shared and any(model.getType(1, c) not in ("Line", "Circle") for c in shared):
            # An edge along a free curve (an airfoil's): the kernel's centre of a face along one is not its middle, nor are points at
            # equal steps of a spline's parameter at equal steps along it. The middle of the curves by their length is taken, moved off
            # the own side as the face's centre is (or by `shift`), so the edge's centre does not depend on how the file splits it.
            along = _curve_centre(gmsh, shared)
            normals = [faces[t].normals for t in own if len(faces[t].normals)]
            if shift is not None:
                centre = along + shift
            elif normals and not _bent(wall, faces):
                normal = np.mean(np.vstack(normals), axis=0)
                normal /= np.linalg.norm(normal)
                centre = along + float((face.centre - along) @ normal) * normal
        sides.append({"id": f"E{n}", "face": tag, "length_mm": _mm(sum(float(model.occ.getMass(1, c)) for c in shared)),
                      "centre_mm": _point(centre),
                      "facing": None if face.kind != "Plane" or not len(face.normals) else [round(float(v), 9) + 0.0 for v in face.normals[0]]})
    return holes, sides


def _loops(gmsh, side: list[int], faces: dict[int, _Face], centre: np.ndarray, normal: np.ndarray, labels: dict[int, str]) -> list[dict] | None:
    """A flat wall's outline at its mid-surface as closed loops (ADR-0226): the outer loop first, then one loop for each hole, each a
    list of pieces in order around it, counterclockwise seen from side A (`normal`). A piece is a `line` (`from_mm`, `to_mm`), an `arc`
    (with its `centre_mm`, `radius_mm` and `turn_degrees`, counterclockwise positive; a whole circle turns 360) or a `curve`
    (`points_mm`), and names the edge or the hole it bounds where the map has one (`labels`, by curve). The pieces are the curves that
    bound the side's faces once, each moved onto the mid-surface through `centre` along `normal`. None when the curves do not close
    into loops: the outline is then not stated."""
    normal = normal / np.linalg.norm(normal)
    count: dict[int, int] = defaultdict(int)
    for tag in side:
        for curve in faces[tag].curves:
            count[curve] += 1
    pieces = [(curve, _on_plane(gmsh, curve, centre, normal)) for curve in sorted(c for c, n in count.items() if n == 1)]
    return _closed(gmsh, pieces, normal, labels)


def _on_plane(gmsh, curve: int, centre: np.ndarray, normal: np.ndarray) -> np.ndarray:
    """Points along a curve (`PIECE_SAMPLES`, from its start to its end) moved onto the plane through `centre` square to `normal`."""
    low, high = gmsh.model.getParametrizationBounds(1, curve)
    at = np.asarray(gmsh.model.getValue(1, curve, list(np.linspace(low[0], high[0], PIECE_SAMPLES))), dtype=float).reshape(-1, 3)
    return at - np.outer((at - centre) @ normal, normal)


def _closed(gmsh, pieces: list[tuple[int, np.ndarray]], normal: np.ndarray, labels: dict[int, str]) -> list[dict] | None:
    """Pieces of an outline (a curve and points along it on the mid-surface) chained end to end into closed loops and written as
    `_loops` states them; None when they do not close."""
    loops: list[list[tuple[int, np.ndarray]]] = []
    left = list(pieces)
    while left:
        curve, at = left.pop(0)
        chain = [(curve, at)]
        while float(np.linalg.norm(chain[-1][1][-1] - chain[0][1][0])) > CHAIN_MM:
            end = chain[-1][1][-1]
            follow = next(((n, False) for n, (_, p) in enumerate(left) if float(np.linalg.norm(p[0] - end)) <= CHAIN_MM), None) \
                or next(((n, True) for n, (_, p) in enumerate(left) if float(np.linalg.norm(p[-1] - end)) <= CHAIN_MM), None)
            if follow is None:
                return None
            c, p = left.pop(follow[0])
            chain.append((c, p[::-1] if follow[1] else p))
        loops.append(chain)
    helper = np.eye(3)[int(np.argmin(np.abs(normal)))]
    u = np.cross(normal, helper)
    u /= np.linalg.norm(u)
    v = np.cross(normal, u)

    def area(chain: list[tuple[int, np.ndarray]]) -> float:
        points = np.vstack([p[:-1] for _, p in chain])
        x, y = points @ u, points @ v
        return 0.5 * float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))

    loops.sort(key=lambda chain: -abs(area(chain)))
    written = []
    for n, chain in enumerate(loops):
        if area(chain) < 0:
            chain = [(c, p[::-1]) for c, p in reversed(chain)]
        out = [_piece(gmsh, c, p, normal, labels.get(c) if n == 0 else None) for c, p in chain]
        hole = None if n == 0 else next(iter(sorted({labels[c] for c, _ in chain if c in labels})), None)
        written.append({"is": "outline", "pieces": out} if n == 0 else {"is": "hole", "hole": hole, "pieces": out})
    return written


def _both_sides(gmsh, wall: _Wall, edges: list[int], faces: dict[int, _Face], by_curve: dict[int, set[int]], centre: np.ndarray,
                normal: np.ndarray) -> list[tuple[int, np.ndarray]] | None:
    """The outline of a flat wall that other walls stand on from both its sides at different places (ADR-0167 amendment 16), as
    pieces at its mid-surface for `_closed`; None for any other wall. Neither side is then the whole wall: each lacks the feet of the
    walls standing on it, where the other side's faces run on under them, so the outline is the two sides' together. A piece is a
    curve of either side that bounds one of the wall's own edges or holes (`edges`), not a foot: the straight pieces along one flat
    edge are joined where they overlap or meet, and a curved edge or a hole's rim is taken from one side, which must bound it as
    wholly as the other does. None too where the pieces so taken do not close round the wall: a wall that ends at walls standing on
    both its sides at one place (each half of a cross's skin) or at a corner is not one of these."""
    own = set(edges)
    found: dict[int, tuple[list, list]] = defaultdict(lambda: ([], []))
    feet = [False, False]
    for n, side in enumerate((wall.a, wall.b)):
        count: dict[int, int] = defaultdict(int)
        for tag in side:
            for curve in faces[tag].curves:
                count[curve] += 1
        for curve in sorted(c for c, k in count.items() if k == 1):
            face = min(by_curve[curve] & own, default=None)
            if face is None:
                feet[n] = True
                continue
            found[face][n].append((curve, _on_plane(gmsh, curve, centre, normal)))
    if not all(feet):
        return None
    pieces: list[tuple[int, np.ndarray]] = []
    for face in sorted(found):
        on_a, on_b = found[face]
        if faces[face].kind == "Plane" and all(_straight(at) for _, at in on_a + on_b):
            joined = _joined(on_a + on_b)
            if joined is None:
                return None
            pieces += joined
            continue
        reach = [sum(float(np.linalg.norm(np.diff(at, axis=0), axis=1).sum()) for _, at in on) for on in (on_a, on_b)]
        if abs(reach[0] - reach[1]) > CHAIN_MM * max(1, len(on_a) + len(on_b)):
            return None
        pieces += on_a or on_b
    return pieces


def _straight(at: np.ndarray) -> bool:
    """Whether points along a curve lie on the straight line between its ends, within `STRAIGHT_MM` (as `_piece` reads a line)."""
    chord = at[-1] - at[0]
    length = float(np.linalg.norm(chord))
    if length <= CHAIN_MM:
        return False
    off = at - at[0] - np.outer((at - at[0]) @ (chord / length), chord / length)
    return float(np.max(np.linalg.norm(off, axis=1))) <= STRAIGHT_MM


def _joined(lines: list[tuple[int, np.ndarray]]) -> list[tuple[int, np.ndarray]] | None:
    """Straight pieces along one line joined where they overlap or meet end to end, each joined piece named by the curve of its first
    piece; None when they are not along one line (an edge face that leans, its two sides' lines apart at the mid-surface)."""
    (_, first), *_ = lines
    start = first[0]
    way = (first[-1] - first[0]) / float(np.linalg.norm(first[-1] - first[0]))
    spans = []
    for curve, at in lines:
        for point in (at[0], at[-1]):
            off = point - start - float((point - start) @ way) * way
            if float(np.linalg.norm(off)) > CHAIN_MM:
                return None
        spans.append((*sorted((float((at[0] - start) @ way), float((at[-1] - start) @ way))), curve))
    spans.sort()
    runs: list[list] = []
    for low, high, curve in spans:
        if runs and low <= runs[-1][1] + CHAIN_MM:
            runs[-1][1] = max(runs[-1][1], high)
        else:
            runs.append([low, high, curve])
    return [(curve, np.vstack([start + low * way, start + high * way])) for low, high, curve in runs]


def _measured(loops: list[dict], centre: np.ndarray, normal: np.ndarray) -> tuple[float, np.ndarray] | None:
    """The area and centre of a flat wall's outline (`_closed`): its outer loop's, less its holes'; None when it bounds nothing."""
    helper = np.eye(3)[int(np.argmin(np.abs(normal)))]
    along = np.cross(normal, helper)
    along /= np.linalg.norm(along)
    across = np.cross(normal, along)
    area, moment = 0.0, np.zeros(2)
    for loop in loops:
        loop_area, loop_mid = _loop_measure(loop["pieces"], centre, along, across, normal)
        sign = 1.0 if loop["is"] == "outline" else -1.0
        area += sign * loop_area
        moment += sign * loop_area * loop_mid
    if area <= SIZE_TOLERANCE_MM:
        return None
    return area, centre + moment[0] / area * along + moment[1] / area * across


def _edges_measured(sides: list[dict], loops: list[dict]) -> None:
    """Each edge's length, and a straight edge's middle, as the pieces of the outline `loops` that bound it (`_both_sides`): the
    edge's face meets each side of the wall only in part where walls stand on it."""
    pieces = [piece for loop in loops for piece in loop["pieces"] if piece.get("edge")]
    for entry in sides:
        own = [piece for piece in pieces if piece["edge"] == entry["id"]]
        if not own:
            continue
        lengths = [_piece_length(piece) for piece in own]
        entry["length_mm"] = _mm(sum(lengths))
        if all(piece["is"] == "line" for piece in own):
            middles = [(np.asarray(piece["from_mm"], dtype=float) + np.asarray(piece["to_mm"], dtype=float)) / 2 for piece in own]
            entry["centre_mm"] = _point(np.average(np.vstack(middles), axis=0, weights=lengths))


def _piece_length(piece: dict) -> float:
    """A piece of an outline's length: a line's, an arc's (its radius times its turn) or a curve's through its points."""
    if piece["is"] == "line":
        return float(np.linalg.norm(np.asarray(piece["to_mm"], dtype=float) - np.asarray(piece["from_mm"], dtype=float)))
    if piece["is"] == "arc":
        return float(piece["radius_mm"]) * math.radians(abs(float(piece["turn_degrees"])))
    return float(np.linalg.norm(np.diff(np.asarray(piece["points_mm"], dtype=float), axis=0), axis=1).sum())


def _loop_measure(pieces: list[dict], origin: np.ndarray, along: np.ndarray, across: np.ndarray, normal: np.ndarray) -> tuple[float, np.ndarray]:
    """The area a loop of a wall's outline (`_loops`: lines, arcs and curves, counterclockwise seen along `normal`) bounds and its
    centroid, in the wall's plane (`along`, `across` from `origin`): the polygon through its pieces' ends and a curve's points, and
    each arc's segment beyond its chord (r^2 (t - sin t) / 2, its centroid 4 r sin^3(t/2) / (3 (t - sin t)) from the arc's centre
    toward its middle; a whole circle is its disc)."""
    def flat(point) -> np.ndarray:
        offset = np.asarray(point, dtype=float) - origin
        return np.asarray([float(offset @ along), float(offset @ across)])

    ring: list[np.ndarray] = []
    segments: list[tuple[float, np.ndarray]] = []
    for piece in pieces:
        if piece.get("is") == "curve":
            ring += [flat(point) for point in piece["points_mm"][:-1]]
            continue
        ring.append(flat(piece["from_mm"]))
        if piece.get("is") == "arc":
            turn = math.radians(float(piece["turn_degrees"]))
            radius = float(piece["radius_mm"])
            centre, start = flat(piece["centre_mm"]), flat(piece["from_mm"])
            if float(normal @ np.cross(along, across)) < 0:
                turn = -turn
            angle = math.atan2(*(start - centre)[::-1]) + turn / 2
            size = abs(turn)
            area = radius ** 2 * (size - math.sin(size)) / 2
            reach = 4 * radius * math.sin(size / 2) ** 3 / (3 * (size - math.sin(size))) if size > 1e-9 else radius
            segments.append((math.copysign(area, turn), centre + reach * np.asarray([math.cos(angle), math.sin(angle)])))
    area, moment = 0.0, np.zeros(2)
    for p, q in zip(ring, ring[1:] + ring[:1], strict=True):
        cross = float(p[0] * q[1] - q[0] * p[1])
        area += cross / 2
        moment += cross * (p + q) / 6
    for segment, mid in segments:
        area += segment
        moment += segment * mid
    if abs(area) < 1e-12:
        return 0.0, np.zeros(2)
    return abs(area), moment / area


def _piece(gmsh, curve: int, at: np.ndarray, normal: np.ndarray, edge: str | None) -> dict:
    """One curve of an outline, as `_loops` states it, from points along it in the order the loop runs."""
    start, end = at[0], at[-1]
    chord = end - start
    length = float(np.linalg.norm(chord))
    named = {} if edge is None else {"edge": edge}
    if length > CHAIN_MM:
        off = at - start - np.outer((at - start) @ (chord / length), chord / length)
        if float(np.max(np.linalg.norm(off, axis=1))) <= STRAIGHT_MM:
            return {"is": "line", **named, "from_mm": _point(start), "to_mm": _point(end)}
    centre, radius = _circle_within(at[:-1] if length <= CHAIN_MM else at, STRAIGHT_MM)
    if radius is not None:
        steps = [math.degrees(math.atan2(float(np.dot(np.cross(a - centre, b - centre), normal)), float(np.dot(a - centre, b - centre))))
                 for a, b in zip(at[:-1], at[1:], strict=True)]
        return {"is": "arc", **named, "from_mm": _point(start), "to_mm": _point(end), "centre_mm": _point(centre), "radius_mm": _mm(radius),
                "turn_degrees": round(sum(steps), 6) + 0.0}
    low, high = gmsh.model.getParametrizationBounds(1, curve)
    points = np.asarray(gmsh.model.getValue(1, curve, list(np.linspace(low[0], high[0], CURVE_POINTS))), dtype=float).reshape(-1, 3)
    points = points - np.outer((points - at.mean(axis=0)) @ normal, normal)
    if float(np.linalg.norm(points[0] - start)) > float(np.linalg.norm(points[-1] - start)):
        points = points[::-1]
    return {"is": "curve", **named, "points_mm": [_point(p) for p in points]}


def _circle_within(points: np.ndarray, within_mm: float) -> tuple[np.ndarray, float | None]:
    """The circle through points in a plane (least squares), its radius None when a point lies farther than `within_mm` from it."""
    if len(points) < 3:
        return points.mean(axis=0), None
    middle = points.mean(axis=0)
    centred = points - middle
    _, _, axes = np.linalg.svd(centred, full_matrices=False)
    flat = np.column_stack([centred @ axes[0], centred @ axes[1]])
    solved, *_ = np.linalg.lstsq(np.column_stack([2 * flat, np.ones(len(flat))]), (flat ** 2).sum(axis=1), rcond=None)
    radius = float(np.sqrt(max(float(solved[2] + solved[0] ** 2 + solved[1] ** 2), 0.0)))
    if radius <= 0 or float(np.max(np.abs(np.linalg.norm(flat - solved[:2], axis=1) - radius))) > within_mm:
        return middle, None
    return middle + solved[0] * axes[0] + solved[1] * axes[1], radius


def _one_cylinder(gmsh, tags: list[int], faces: dict[int, _Face]) -> float | None:
    """The radius of a hole whose faces are all one round cylinder (one radius, one axis), as the kernel states it; None otherwise."""
    radii, axes, centres = [], [], []
    for tag in tags:
        if faces[tag].kind != "Cylinder":
            return None
        values = [float(v) for v in gmsh.model.getEntityProperties(2, tag)[1]]
        if len(values) != 7:
            return None
        centres.append(np.asarray(values[:3]))
        axes.append(np.asarray(values[3:6]) / np.linalg.norm(values[3:6]))
        radii.append(values[6])
    if max(radii) - min(radii) > 1e-9 * max(radii) + SIZE_TOLERANCE_MM:
        return None
    for axis, centre in zip(axes, centres, strict=True):
        if abs(abs(float(np.dot(axis, axes[0]))) - 1) > 1e-9:
            return None
        off = (centre - centres[0]) - np.dot(centre - centres[0], axes[0]) * axes[0]
        if float(np.linalg.norm(off)) > SIZE_TOLERANCE_MM:
            return None
    return float(np.mean(radii))


def _curve_centre(gmsh, curves: list[int]) -> np.ndarray:
    """The middle of curves by their length: each curve's centre as the kernel states it, weighed by its length."""
    lengths = np.array([float(gmsh.model.occ.getMass(1, curve)) for curve in curves])
    centres = np.array([gmsh.model.occ.getCenterOfMass(1, curve) for curve in curves], dtype=float)
    return (lengths[:, None] * centres).sum(axis=0) / lengths.sum()


def _curve_points(gmsh, curves: list[int], n: int = 16) -> np.ndarray:
    """Points along curves at the middles of `n` equal steps of each one's parameter: a closed curve's start is not counted twice."""
    model = gmsh.model
    points = []
    for curve in curves:
        low, high = model.getParametrizationBounds(1, curve)
        ts = [low[0] + (k + 0.5) / n * (high[0] - low[0]) for k in range(n)]
        points.append(np.asarray(model.getValue(1, curve, ts), dtype=float).reshape(-1, 3))
    return np.vstack(points)


def _rim(gmsh, curves: list[int]) -> tuple[np.ndarray, np.ndarray]:
    """The middle of a hole's rim by its length, and the rim's extents along its own principal directions, largest first, from points
    every `RIM_STEP_MM` along it: neither changes with how many curves the file splits the rim into."""
    model = gmsh.model
    lengths = np.array([float(model.occ.getMass(1, curve)) for curve in curves])
    middles = np.array([model.occ.getCenterOfMass(1, curve) for curve in curves], dtype=float).reshape(-1, 3)
    centre = (lengths[:, None] * middles).sum(axis=0) / lengths.sum() if lengths.sum() > 0 else middles.mean(axis=0)
    points = []
    for curve, length in zip(curves, lengths):
        n = int(min(RIM_MOST, max(RIM_LEAST, np.ceil(length / RIM_STEP_MM))))
        low, high = model.getParametrizationBounds(1, curve)
        ts = [low[0] + k / n * (high[0] - low[0]) for k in range(n + 1)]
        points.append(np.asarray(model.getValue(1, curve, ts), dtype=float).reshape(-1, 3))
    return centre, _extents(np.vstack(points))


def _curve_extent(gmsh, curves: set[int]) -> float:
    return float(_extents(_curve_points(gmsh, sorted(curves), 5))[0])


def _joins(gmsh, walls: list[_Wall], wall_ids: dict[int, str], faces: dict[int, _Face], by_curve: dict[int, set[int]]) -> list[dict]:
    """Walls whose faces meet along a curve: smoothly (the faces' normals agree where they meet) or at an angle."""
    owners: dict[int, list[_Wall]] = defaultdict(list)
    for wall in walls:
        for tag in wall.a + wall.b:
            owners[tag].append(wall)

    def key(one: _Wall, two: _Wall) -> tuple[str, str]:
        return tuple(sorted((wall_ids[id(one)], wall_ids[id(two)]), key=lambda w: int(w[1:])))  # type: ignore[return-value]

    def other_side(wall: _Wall, face: int) -> list[int]:
        return wall.b if face in wall.a else wall.a

    def beside(tags: list[int]) -> set[int]:
        return {other for tag in tags for curve in faces[tag].curves for other in by_curve[curve]} - set(tags)

    def meet(one: list[int], two: list[int], face: int) -> bool:
        """Whether the other sides of two walls on one face meet: a face of each along a curve, or both along a face between them
        that does not reach the common face (a step's riser; a face along the whole part, which reaches it, does not count)."""
        curves_one = {curve for tag in one for curve in faces[tag].curves}
        curves_two = {curve for tag in two for curve in faces[tag].curves}
        if curves_one & curves_two:
            return True
        return any(face not in beside([between]) for between in beside(one) & beside(two) - {face})

    found: dict[tuple[str, str], tuple[float, str]] = {}
    for face, walls_on_face in owners.items():  # two walls with one face in common whose other sides meet: a step in thickness
        for i, one in enumerate(walls_on_face):
            for two in walls_on_face[i + 1:]:
                if meet(other_side(one, face), other_side(two, face), face):
                    found[key(one, two)] = (0.0, "step")
    for curve, tags in by_curve.items():
        meeting = sorted(tags)
        for i, first in enumerate(meeting):
            for second in meeting[i + 1:]:
                for one in owners.get(first, []):
                    for two in owners.get(second, []):
                        if one is two or found.get(key(one, two), (0.0, ""))[1] == "step":
                            continue
                        angle = _angle(gmsh, curve, first, second)
                        if angle < found.get(key(one, two), (180.0, ""))[0]:
                            found[key(one, two)] = (angle, "smooth" if angle <= SMOOTH_DEGREES else "corner")
    return [{"wall": a, "with": b, "angle_degrees": round(angle, 3), "is": kind}
            for (a, b), (angle, kind) in sorted(found.items(), key=lambda item: (int(item[0][0][1:]), int(item[0][1][1:])))]


def _angle(gmsh, curve: int, first: int, second: int) -> float:
    """The angle between two faces' normals where they meet, at the middle of the curve they share: 0 where one runs on into the other."""
    model = gmsh.model
    low, high = model.getParametrizationBounds(1, curve)
    at = model.getValue(1, curve, [(low[0] + high[0]) / 2])
    normals = []
    for face in (first, second):
        _, uv = model.getClosestPoint(2, face, list(at))
        normal = np.asarray(model.getNormal(face, list(uv)), dtype=float)
        normals.append(normal / np.linalg.norm(normal))
    cosine = abs(float(np.dot(normals[0], normals[1])))
    return math.degrees(math.acos(min(1.0, cosine)))


def _touching(gmsh, faces_of: dict[int, list[int]], faces: dict[int, _Face], body_ids: dict[int, str]) -> list[dict]:
    """Bodies whose faces touch, and which faces: where one body is bonded, bolted or pressed on another."""
    model = gmsh.model
    bodies = sorted(faces_of, key=lambda b: int(body_ids[b][1:]))
    boxes = {b: np.split(np.asarray(model.getBoundingBox(3, b), dtype=float), 2) for b in bodies}
    joined = []
    for i, one in enumerate(bodies):
        for two in bodies[i + 1:]:
            (low1, high1), (low2, high2) = boxes[one], boxes[two]
            if not (np.all(low2 <= high1 + TOUCH_MM) and np.all(high2 >= low1 - TOUCH_MM)):
                continue
            if float(model.occ.getDistance(3, one, 3, two)[0]) > TOUCH_MM:
                continue
            pairs = []
            for f1 in faces_of[one]:
                for f2 in faces_of[two]:
                    a, b = faces[f1], faces[f2]
                    if not _boxes_meet(a, b, TOUCH_MM):
                        continue
                    if float(model.occ.getDistance(2, f1, 2, f2)[0]) > TOUCH_MM:
                        continue
                    if a.kind == "Plane" and b.kind == "Plane" and len(a.normals) and len(b.normals) \
                            and float(np.dot(a.normals[0], b.normals[0])) < -math.cos(ANGLE):
                        pairs.append([f1, f2])
            joined.append({"bodies": [body_ids[one], body_ids[two]], "faces": pairs, "is": "faces touch" if pairs else "touch"})
    return joined


# ---------------------------------------------------------------------------------------------------------------- names and surfaces

class _Names:
    """The names the file gives its parts, as the kernel read them with labels: each entity's name is the path of names down the
    assembly to its part ("Shapes/<assembly>/<instance>/<part>"), and the part's own name is the last of them. A name is the file's
    text, cut to `NAME_LONGEST` characters without control characters; the writer's placeholder is no name."""

    def __init__(self, gmsh):
        self.gmsh = gmsh
        paths = [gmsh.model.getEntityName(dim, tag) for dim in (2, 3) for _, tag in gmsh.model.getEntities(dim)]
        roots = {path.split("/")[1] for path in paths if path.count("/") >= 1}
        self.assembly = _clean(roots.pop()) if len(roots) == 1 else None

    def of(self, dim: int, tag: int) -> str | None:
        path = self.gmsh.model.getEntityName(dim, tag)
        return _clean(path.rsplit("/", 1)[-1]) if path else None

    def common(self, dim: int, tags: list[int]) -> str | None:
        """The one name all the entities have, or None."""
        found = {self.of(dim, tag) for tag in tags}
        return found.pop() if len(found) == 1 else None


def _clean(name: str) -> str | None:
    kept = " ".join("".join(" " if unicodedata.category(ch).startswith("C") else ch for ch in name).split())[:NAME_LONGEST].strip()
    return None if not kept or _PLACEHOLDER.fullmatch(kept) else kept


def _loose(gmsh, solids: list[int]) -> list[int]:
    """The surfaces that are no solid's faces."""
    bounding = {abs(tag) for body in solids for _, tag in gmsh.model.getBoundary([(3, body)], combined=False, oriented=False)}
    return [tag for _, tag in gmsh.model.getEntities(2) if tag not in bounding]


def _sheets(gmsh, loose: list[int]) -> list[list[int]]:
    """The surfaces that are no solid's faces, gathered into bodies: surfaces that share an edge in the file are one body."""
    parent = {tag: tag for tag in loose}

    def root(tag: int) -> int:
        while parent[tag] != tag:
            parent[tag] = parent[parent[tag]]
            tag = parent[tag]
        return tag

    by_curve: dict[int, list[int]] = defaultdict(list)
    for tag in loose:
        for _, curve in gmsh.model.getBoundary([(2, tag)], combined=False, oriented=False):
            by_curve[abs(curve)].append(tag)
    for tags in by_curve.values():
        for tag in tags[1:]:
            parent[root(tag)] = root(tags[0])
    gathered: dict[int, list[int]] = defaultdict(list)
    for tag in loose:
        gathered[root(tag)].append(tag)
    return [sorted(tags) for tags in gathered.values()]


def _write_sheets(gmsh, mapped: dict, sheets: list[list[int]], named: _Names | None) -> None:
    """The surface model's bodies and walls, added to the map after the solids', and the seams where surfaces meet."""
    if not sheets:
        return
    model = gmsh.model
    faces: dict[int, _Face] = {}
    for n, tags in enumerate(sheets):
        for tag in tags:
            low, high = np.split(np.asarray(model.getBoundingBox(2, tag), dtype=float), 2)
            area, centre = _area_and_centre(gmsh, tag)
            faces[tag] = _Face(tag=tag, body=-1 - n, kind=model.getType(2, tag), area=area, centre=centre, low=low, high=high,
                               curves={abs(c) for _, c in model.getBoundary([(2, tag)], combined=False, oriented=False)})
            _sample_sheet(gmsh, faces[tag])
    every = list(faces.values())
    middle = np.average(np.asarray([f.centre for f in every]), axis=0, weights=np.asarray([f.area for f in every]))
    # Largest first; bodies and walls alike in size (a wing's ribs) in the order of their centres along x, then y, then z.
    order = lambda tags: (-round(sum(faces[t].area for t in tags), DIGITS), *(round(float(v), DIGITS) for v in faces[min(tags)].centre))  # noqa: E731
    sheets = sorted(sheets, key=order)
    first_body = len(mapped["bodies"]) + 1
    next_wall = len(mapped["walls"]) + 1
    wall_of: dict[int, dict] = {}
    edge_points: dict[int, list[tuple[dict, np.ndarray]]] = {}
    for n, tags in enumerate(sheets):
        ident = f"B{first_body + n}"
        written = []
        for tag in sorted(tags, key=lambda t: order([t])):
            face = faces[tag]
            wall = _Wall(body=face.body, a=[tag], b=[tag], thickness=[])
            outline = _outline(gmsh, [tag], faces)
            flat = None if face.kind != "Plane" else _rectangle_along(gmsh, outline, [tag], faces)
            shape = _shape(gmsh, wall, faces, float(_extents(outline)[0]))
            if shape["is"] == "flat" and flat is None and len(face.normals):
                flat = _rectangle_along(gmsh, outline, [tag], faces)
            spans, along_wall = flat if shape["is"] == "flat" and flat is not None else _runs(outline)
            along, side = _sheet_side(face, shape, middle)
            edges, holes = _sheet_edges(gmsh, face)
            loops = None
            if shape["is"] == "flat" and len(face.normals):
                labels = {curve: entry["id"] for entry, _ in edges for curve in entry["curves"]}
                labels.update({curve: hole["id"] for hole in holes for curve in hole["curves"]})
                loops = _loops(gmsh, [tag], faces, face.centre, (1 if along else -1) * np.mean(face.normals, axis=0), labels)
            entry = {
                "id": f"W{next_wall}",
                "body": ident,
                "name": named.of(2, tag) if named else None,
                "drawn_as": "mid-surface",
                "thickness_mm": None,  # a surface states no thickness: its layup gives one
                "thickness_range_mm": None,
                "constant_thickness": None,
                "shape": shape,
                "area_mm2": _mm(face.area),
                "size_mm": [_mm(float(spans[0])), _mm(float(spans[1]))],
                "along": _direction(along_wall),
                "centre_mm": _point(face.centre),
                "normal": None if shape["is"] != "flat" or not len(face.normals) else
                          [round(float(v), 9) + 0.0 for v in (1 if along else -1) * np.mean(face.normals, axis=0) / np.linalg.norm(np.mean(face.normals, axis=0))],
                "side_a": {"faces": [tag], "is": side, "along_normal": along},
                "side_b": {"faces": [tag], "along_normal": not along},
                "edges": [entry for entry, _ in edges],
                "holes": holes,
                "loops": loops,
                "joins": [],
            }
            edge_points[tag] = edges
            next_wall += 1
            wall_of[tag] = entry
            written.append(entry)
        low = np.min([faces[t].low for t in tags], axis=0)
        high = np.max([faces[t].high for t in tags], axis=0)
        area = sum(faces[t].area for t in tags)
        mapped["bodies"].append({
            "id": ident,
            "name": named.common(2, tags) if named else None,
            "volume_mm3": None,
            "area_mm2": _mm(area),
            "centre_mm": _point(np.average(np.asarray([faces[t].centre for t in tags]), axis=0, weights=np.asarray([faces[t].area for t in tags]))),
            "box_mm": [_point(low), _point(high)],
            "walls": [w["id"] for w in written],
            "faces": len(tags),
            "faces_not_read": [],
            "is": "surfaces",
        })
        mapped["walls"] += written
    mapped["wall_joins"] += _seams(gmsh, wall_of, edge_points)
    for written in mapped["walls"]:
        joined = {join["with"] for join in mapped["wall_joins"] if join["wall"] == written["id"]}
        joined |= {join["wall"] for join in mapped["wall_joins"] if join["with"] == written["id"]}
        written["joins"] = sorted(joined, key=lambda w: int(w[1:]))


def _sample_sheet(gmsh, face: _Face) -> None:
    """Points on a surface, inside its trimmed outline, each with the surface's own normal: a surface has no inside to point out of."""
    model = gmsh.model
    low, high = model.getParametrizationBounds(2, face.tag)
    for n in (GRID, FINER):
        uvs = [(low[0] + (i + 0.5) / n * (high[0] - low[0]), low[1] + (j + 0.5) / n * (high[1] - low[1])) for i in range(n) for j in range(n)]
        kept = [uv for uv in uvs if model.isInside(2, face.tag, list(uv), parametric=True)]
        if len(kept) >= FEWEST:
            break
    if not kept:
        return
    flat = [value for uv in kept for value in uv]
    normals = np.asarray(model.getNormal(face.tag, flat), dtype=float).reshape(-1, 3)
    face.points = np.asarray(model.getValue(2, face.tag, flat), dtype=float).reshape(-1, 3)
    face.normals = normals / np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-300)
    face.uvs = np.asarray(kept, dtype=float)


def _sheet_side(face: _Face, shape: dict, middle: np.ndarray) -> tuple[bool, str]:
    """Side A of a surface, and whether it lies along the surface's own normal: for a curved one the side facing away from the middle
    of the part's surfaces (out of a wing, out of a tube), for a flat one the side facing up (+z, else +y, else +x), as a solid wall's."""
    if not len(face.normals):
        return True, "upward"
    if shape["is"] != "flat":
        away = float(np.mean(np.einsum("ij,ij->i", face.normals, face.points - middle)))
        if abs(away) > SIZE_TOLERANCE_MM:
            return away > 0, "outer"
    facing = np.mean(face.normals, axis=0)
    for axis in (2, 1, 0):
        if abs(facing[axis]) > 1e-6:
            return bool(facing[axis] > 0), "upward"
    return True, "upward"


def _sheet_edges(gmsh, face: _Face) -> tuple[list[tuple[dict, np.ndarray]], list[dict]]:
    """A surface's outline: its outer loop's curves are its edges, each with points along it to tell later which walls it meets; each
    inner loop is a hole, round when all its points are one distance from one centre in its plane."""
    model = gmsh.model
    _, loops = model.occ.getCurveLoops(face.tag)
    loops = [[abs(int(c)) for c in loop] for loop in loops]
    if not loops:
        return [], []
    outer = max(loops, key=lambda loop: _curve_extent(gmsh, set(loop)))
    edges = []
    # A curve the outer loop runs along twice, once each way, is where a closed surface (a tube's) meets itself: no edge.
    for n, curve in enumerate((c for c in dict.fromkeys(outer) if outer.count(c) == 1), start=1):
        low, high = model.getParametrizationBounds(1, curve)
        points = np.asarray(model.getValue(1, curve, [low[0] + k / 4 * (high[0] - low[0]) for k in (1, 2, 3)]), dtype=float).reshape(-1, 3)
        edges.append(({"id": f"E{n}", "curves": [curve], "length_mm": _mm(float(model.occ.getMass(1, curve))),
                       "centre_mm": _point(np.asarray(model.occ.getCenterOfMass(1, curve), dtype=float)), "meets": []}, points))
    holes = []
    for n, loop in enumerate((loop for loop in loops if loop is not outer), start=1):
        points = _curve_points(gmsh, loop)
        hole = {"id": f"H{n}", "curves": loop}
        centre, radius = _circle(points)
        if radius is not None:
            hole.update({"centre_mm": _point(centre), "is": "round", "diameter_mm": _mm(2 * radius)})
        else:
            centre, spans = _rim(gmsh, loop)
            hole.update({"centre_mm": _point(centre), "is": "other", "size_mm": [_mm(float(spans[0])), _mm(float(spans[1]))]})
        holes.append(hole)
    return edges, holes


def _circle(points: np.ndarray) -> tuple[np.ndarray, float | None]:
    """The centre and radius of the circle through points in a plane (least squares), the radius None when they are not one circle."""
    middle = points.mean(axis=0)
    centred = points - middle
    _, _, axes = np.linalg.svd(centred, full_matrices=False)
    if float(np.max(np.abs(centred @ axes[2]))) > SIZE_TOLERANCE_MM:
        return middle, None
    flat = np.column_stack([centred @ axes[0], centred @ axes[1]])
    solved, *_ = np.linalg.lstsq(np.column_stack([2 * flat, np.ones(len(flat))]), (flat ** 2).sum(axis=1), rcond=None)
    centre2 = solved[:2]
    radii = np.linalg.norm(flat - centre2, axis=1)
    radius = float(radii.mean())
    if float(radii.max() - radii.min()) > 1e-9 * radius + SIZE_TOLERANCE_MM:
        return middle, None
    return middle + centre2[0] * axes[0] + centre2[1] * axes[1], radius


def _seams(gmsh, wall_of: dict[int, dict], edge_points: dict[int, list[tuple[dict, np.ndarray]]]) -> list[dict]:
    """Where the surfaces meet, each seam a join (see the module): the surfaces are cut where they meet, and each curve two of them
    share afterwards is part of a seam. A curve bounds one piece of a surface it lies on the edge of, and two of one it runs across; a
    curve that ends inside a surface (a stiffener running out on a skin) stays in one piece of it, embedded, which lies on both sides of
    it as across one it runs through (ADR-0167 amendment 9).
    The curves of one kind between two walls that join end to end are one seam, its length theirs together. Stitched: the file drew
    the two surfaces sharing an edge. Each edge of a wall that lies along a seam where it ends meets the other wall."""
    model = gmsh.model
    originals = sorted(wall_of)
    if len(originals) < 2:
        return []
    shared_in_file = {tag: {abs(c) for _, c in model.getBoundary([(2, tag)], combined=False, oriented=False)} for tag in originals}
    _, pieces = model.occ.fragment([(2, tag) for tag in originals], [])
    model.occ.synchronize()
    piece_of: dict[int, set[int]] = defaultdict(set)
    for tag, made in zip(originals, pieces, strict=True):
        for _, piece in made:
            piece_of[piece].add(tag)
    bounded: dict[int, set[int]] = defaultdict(set)
    inside: set[tuple[int, int]] = set()  # a curve that ends inside a piece, which keeps it embedded: the piece lies on both sides of it
    for piece in piece_of:
        for _, curve in model.getBoundary([(2, piece)], combined=False, oriented=False):
            bounded[abs(curve)].add(piece)
        for dim, curve in model.mesh.getEmbedded(2, piece):
            if dim == 1:
                bounded[abs(curve)].add(piece)
                inside.add((abs(curve), piece))
    between: dict[tuple[int, int], list[tuple[int, str, int | None, int, int]]] = defaultdict(list)
    for curve, around in bounded.items():
        by_original: dict[int, list[int]] = defaultdict(list)
        for piece in around:
            for tag in piece_of[piece]:
                by_original[tag].append(piece)
        meeting = sorted(by_original)
        for i, one in enumerate(meeting):
            for two in meeting[i + 1:]:
                ends_one, ends_two = ((len(by_original[tag]) == 1 and (curve, by_original[tag][0]) not in inside) for tag in (one, two))
                kind = "edge" if ends_one and ends_two else "tee" if ends_one or ends_two else "crossing"
                stem = None if kind != "tee" else (one if ends_one else two)
                between[(one, two)].append((curve, kind, stem, by_original[one][0], by_original[two][0]))
    joins = []
    for (one, two), curves in between.items():
        for kind, stem, chain in _chains(gmsh, curves):
            longest = max(chain, key=lambda item: float(model.occ.getMass(1, item[0])))
            turn, planes = _turn(gmsh, *longest)
            if kind == "edge":
                kind, angle = ("smooth" if turn <= SMOOTH_DEGREES else "corner"), turn
            else:
                angle = planes
            first, second = sorted((wall_of[one]["id"], wall_of[two]["id"]), key=lambda w: int(w[1:]))
            joins.append({"wall": first, "with": second, "angle_degrees": round(angle, 3), "is": kind,
                          "length_mm": _mm(sum(float(model.occ.getMass(1, c)) for c, *_ in chain)),
                          "stitched": bool(shared_in_file[one] & shared_in_file[two]),
                          "stem": None if stem is None else wall_of[stem]["id"]})
            ends = [tag for tag, ending in ((one, kind in ("smooth", "corner") or stem == one), (two, kind in ("smooth", "corner") or stem == two)) if ending]
            for tag in ends:
                other = wall_of[two if tag == one else one]["id"]
                for edge, points in edge_points[tag]:
                    if other not in edge["meets"] and any(_on_curve(gmsh, point, c) for point in points for c, *_ in chain):
                        edge["meets"].append(other)
    for wall in wall_of.values():
        for edge in wall["edges"]:
            edge["meets"].sort(key=lambda w: int(w[1:]))
    return sorted(joins, key=lambda j: (int(j["wall"][1:]), int(j["with"][1:]), -j["length_mm"]))


def _chains(gmsh, curves: list[tuple[int, str, int | None, int, int]]) -> list[tuple[str, int | None, list]]:
    """The curves of one kind (and stem) between two surfaces, gathered into chains of curves that share an end."""
    groups: dict[tuple[str, int | None], list] = defaultdict(list)
    for item in curves:
        groups[(item[1], item[2])].append(item)
    chains = []
    for (kind, stem), items in groups.items():
        ends = {item[0]: {abs(p) for _, p in gmsh.model.getBoundary([(1, item[0])], combined=False, oriented=False)} for item in items}
        left = list(items)
        while left:
            chain = [left.pop(0)]
            grew = True
            while grew:
                grew = False
                for item in list(left):
                    if any(ends[item[0]] & ends[c[0]] for c in chain):
                        chain.append(item)
                        left.remove(item)
                        grew = True
            chains.append((kind, stem, chain))
    return chains


def _turn(gmsh, curve: int, kind: str, stem: int | None, first: int, second: int) -> tuple[float, float]:
    """At the middle of a seam: the angle one surface turns from the other where they meet edge to edge (0 where one runs on into the
    other, 90 at a square corner, near 180 where it folds back), and the angle between their planes (0 to 90)."""
    model = gmsh.model
    low, high = model.getParametrizationBounds(1, curve)
    t = (low[0] + high[0]) / 2
    at = np.asarray(model.getValue(1, curve, [t]), dtype=float)
    along = np.asarray(model.getDerivative(1, curve, [t]), dtype=float)
    along /= max(float(np.linalg.norm(along)), 1e-300)
    normals, into = [], []
    for piece in (first, second):
        _, uv = model.getClosestPoint(2, piece, list(at))
        normal = np.asarray(model.getNormal(piece, list(uv)), dtype=float)
        normal /= max(float(np.linalg.norm(normal)), 1e-300)
        across = np.cross(normal, along)
        across /= max(float(np.linalg.norm(across)), 1e-300)
        low2, high2 = np.split(np.asarray(model.getBoundingBox(2, piece), dtype=float), 2)
        step = 1e-4 * max(float(np.linalg.norm(high2 - low2)), 1.0)
        best, way = -math.inf, across
        for candidate in (across, -across):
            reached, uv2 = model.getClosestPoint(2, piece, list(at + step * candidate))
            if not model.isInside(2, piece, list(uv2), parametric=True):
                continue
            gone = float(np.dot(np.asarray(reached, dtype=float) - at, candidate))
            if gone > best:
                best, way = gone, candidate
        normals.append(normal)
        into.append(way)
    turn = 180.0 - math.degrees(math.acos(max(-1.0, min(1.0, float(np.dot(into[0], into[1]))))))
    planes = math.degrees(math.acos(min(1.0, abs(float(np.dot(normals[0], normals[1]))))))
    return turn, planes


def _on_curve(gmsh, point: np.ndarray, curve: int) -> bool:
    reached, _ = gmsh.model.getClosestPoint(1, curve, list(point))
    return float(np.linalg.norm(np.asarray(reached, dtype=float) - point)) <= TOUCH_MM


def _count(n: int, one: str) -> str:
    return f"{n} {one}" if n == 1 else f"{n} {one}s"


def _mm(value: float) -> float:
    return round(float(value), DIGITS) + 0.0


def _point(point: np.ndarray) -> list[float]:
    return [_mm(float(v)) for v in point]


# ------------------------------------------------------------------------------------------------------------------------ the drawing

@dataclass
class _Drawn:
    """Surfaces as triangles and curves as lines, taken from the model before `_write_sheets` cuts it: by the file's own tags."""
    faces: dict[int, tuple[np.ndarray, np.ndarray]]  # a face's points (n, 3) and its triangles as indices into them (m, 3)
    lines: dict[int, np.ndarray]  # a curve's points in order (k, 3), a closed curve's first point repeated at its end
    size_mm: float  # the largest triangle's size the drawing was made at
    # what each curve is (`_curve_kind`: straight, an arc and its radius, or another curve) and its two ends, each with the direction
    # the curve leaves it in (`_curve_ends`), for the page to name what is picked: an edge, a hole, a corner (ADR-0167 amendment 18)
    kinds: dict[int, tuple[str, float | None]] = field(default_factory=dict)
    ends: dict[int, tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]] = field(default_factory=dict)


_DRAWING_OPTIONS = ("Mesh.Algorithm", "Mesh.RecombineAll", "Mesh.MeshSizeFromPoints", "Mesh.MeshSizeFromCurvature", "Mesh.MeshSizeMin",
                    "Mesh.MeshSizeMax", "Mesh.MinimumCirclePoints", "Mesh.MinimumCurvePoints", "Mesh.MeshSizeExtendFromBoundary")


def _tessellate(gmsh, drawn: list[int], most: int) -> _Drawn:
    """The faces `drawn` as triangles and their curves as lines, from a coarse Gmsh mesh of the model as it was read: triangles of at
    most the part's diagonal over `DRAWING_STEPS`, finer where a face curves. A mesh of more than `most` triangles on these faces is
    made again coarser, up to `DRAWING_TRIES` times; `_drawing` keeps the cap whatever the last gives. A face the mesher leaves empty
    is drawn from a grid over its parameters (`_grid`) and a curve it leaves bare from points along it, so every wall is drawn. The
    mesh is cleared afterwards and Gmsh's options put back: the model is the map's, as it was."""
    model, option, mesh = gmsh.model, gmsh.option, gmsh.model.mesh
    drawn = sorted(set(drawn))
    if not drawn:  # a part of blocks alone has no wall to draw
        return _Drawn(faces={}, lines={}, size_mm=0.0)
    curves = sorted({abs(c) for tag in drawn for _, c in model.getBoundary([(2, tag)], combined=False, oriented=False)})
    boxes = np.asarray([model.getBoundingBox(2, tag) for tag in drawn], dtype=float)
    size = max(float(np.linalg.norm(boxes[:, 3:].max(axis=0) - boxes[:, :3].min(axis=0))), 1.0) / DRAWING_STEPS
    before = {name: option.getNumber(name) for name in _DRAWING_OPTIONS}
    try:
        option.setNumber("Mesh.Algorithm", 6)  # frontal-Delaunay: well-shaped triangles on any surface
        option.setNumber("Mesh.RecombineAll", 0)
        option.setNumber("Mesh.MeshSizeFromPoints", 0)
        option.setNumber("Mesh.MeshSizeExtendFromBoundary", 0)  # a hole's small triangles stay round the hole, not across the face
        taken = None
        for attempt in range(DRAWING_TRIES):
            last = attempt == DRAWING_TRIES - 1
            option.setNumber("Mesh.MeshSizeMax", size)
            option.setNumber("Mesh.MeshSizeMin", size / DRAWING_FINEST)
            option.setNumber("Mesh.MeshSizeFromCurvature", 0 if last else DRAWING_CURVATURE)
            option.setNumber("Mesh.MinimumCirclePoints", 4 if last else max(DRAWING_CIRCLE_LEAST, DRAWING_CIRCLE >> attempt))
            option.setNumber("Mesh.MinimumCurvePoints", 2 if last else 3)
            mesh.clear()
            try:
                with _quiet():
                    mesh.generate(2)
            except Exception:  # noqa: S110  the faces the kernel could not mesh are drawn from their grids below
                pass
            taken = _taken(gmsh, drawn, curves, size)
            count = sum(len(triangles) for _, triangles in taken.faces.values())
            if count <= most:
                break
            size *= max(2.0, 1.1 * math.sqrt(count / most))
        return taken
    finally:
        mesh.clear()
        for name, value in before.items():
            option.setNumber(name, value)


def _taken(gmsh, drawn: list[int], curves: list[int], size: float) -> _Drawn:
    """The mesh just made, face by face and curve by curve, with a grid or points along it where the mesh left one empty."""
    model, mesh = gmsh.model, gmsh.model.mesh
    faces: dict[int, tuple[np.ndarray, np.ndarray]] = {}
    for tag in drawn:
        nodes, coords, _ = mesh.getNodes(2, tag, includeBoundary=True)
        index = {int(node): k for k, node in enumerate(nodes)}
        types, _, connectivity = mesh.getElements(2, tag)
        triangles = [np.asarray([index[int(n)] for n in nodes_of], dtype=np.int64).reshape(-1, 3)
                     for kind, nodes_of in zip(types, connectivity, strict=True) if int(kind) == 2 and all(int(n) in index for n in nodes_of)]
        joined = np.vstack(triangles) if triangles else np.zeros((0, 3), dtype=np.int64)
        faces[tag] = (np.asarray(coords, dtype=float).reshape(-1, 3), joined) if len(joined) else _grid(gmsh, tag)
    lines: dict[int, np.ndarray] = {}
    for curve in curves:
        _, coords, parameters = mesh.getNodes(1, curve, includeBoundary=True, returnParametricCoord=True)
        points = np.asarray(coords, dtype=float).reshape(-1, 3)
        low, high = model.getParametrizationBounds(1, curve)
        if len(points) < 2:
            points = np.asarray(model.getValue(1, curve, list(np.linspace(low[0], high[0], 17))), dtype=float).reshape(-1, 3)
        else:
            points = points[np.argsort(np.asarray(parameters, dtype=float), kind="stable")]
        ends = np.asarray(model.getValue(1, curve, [low[0], high[0]]), dtype=float).reshape(2, 3)
        if float(np.linalg.norm(ends[0] - ends[1])) <= TOUCH_MM and float(np.linalg.norm(points[0] - points[-1])) > TOUCH_MM:
            points = np.vstack([points, points[:1]])  # a closed curve (a hole's rim, a tube's end) drawn round to its start
        lines[curve] = points
    return _Drawn(faces=faces, lines=lines, size_mm=size, kinds={curve: _curve_kind(gmsh, curve, lines[curve]) for curve in curves},
                  ends={curve: ends for curve in curves if (ends := _curve_ends(gmsh, curve)) is not None})


def _curve_kind(gmsh, curve: int, points: np.ndarray) -> tuple[str, float | None]:
    """What a curve is, as the page says it: "straight", "arc" (a piece of a circle, or a whole one) with its radius in mm, or "curve".
    A circle is the kernel's own; a line is the kernel's, or any curve whose points lie on the line through its ends."""
    model = gmsh.model
    kind = model.getType(1, curve)
    if kind == "Circle":
        low, high = model.getParametrizationBounds(1, curve)
        bent = float(model.getCurvature(1, curve, [(low[0] + high[0]) / 2])[0])
        return ("arc", _mm(1 / bent)) if bent > 0 else ("curve", None)
    if kind == "Line":
        return "straight", None
    way = points[-1] - points[0]
    long = float(np.linalg.norm(way))
    if long > TOUCH_MM and len(points) >= 2:
        off = np.linalg.norm(np.cross(points - points[0], way / long), axis=1)
        if float(off.max()) <= TOUCH_MM:
            return "straight", None
    return "curve", None


def _curve_ends(gmsh, curve: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray] | None:
    """A curve's start and end, and the unit directions it leaves each in (into the curve): None for a curve with no direction at an
    end the kernel can give."""
    model = gmsh.model
    low, high = model.getParametrizationBounds(1, curve)
    at = np.asarray(model.getValue(1, curve, [low[0], high[0]]), dtype=float).reshape(2, 3)
    way = np.asarray(model.getDerivative(1, curve, [low[0], high[0]]), dtype=float).reshape(2, 3)
    long = np.linalg.norm(way, axis=1)
    if not np.all(long > 1e-12):
        return None
    return at[0], way[0] / long[0], at[1], -way[1] / long[1]


def _grid(gmsh, tag: int, n: int = DRAWING_GRID) -> tuple[np.ndarray, np.ndarray]:
    """A face drawn from a grid of `n` by `n` cells over its parameters: a cell's triangle is kept where its three corners lie inside
    the face's trimmed outline. Coarser at a trimmed edge than the mesh, and only for a face the mesher could not mesh."""
    model = gmsh.model
    low, high = model.getParametrizationBounds(2, tag)
    us, vs = np.linspace(low[0], high[0], n + 1), np.linspace(low[1], high[1], n + 1)
    uvs = [(float(u), float(v)) for u in us for v in vs]
    inside = [bool(model.isInside(2, tag, list(uv), parametric=True)) for uv in uvs]
    points = np.asarray(model.getValue(2, tag, [value for uv in uvs for value in uv]), dtype=float).reshape(-1, 3)
    at = lambda i, j: i * (n + 1) + j  # noqa: E731
    triangles = []
    for i in range(n):
        for j in range(n):
            for corners in ((at(i, j), at(i + 1, j), at(i + 1, j + 1)), (at(i, j), at(i + 1, j + 1), at(i, j + 1))):
                if all(inside[c] for c in corners):
                    triangles.append(corners)
    return points, np.asarray(triangles, dtype=np.int64).reshape(-1, 3)


def _drawn_sides(mapped: dict, gmsh, faces: dict[int, _Face] | None = None) -> dict[str, list[int]]:
    """The faces each solid wall is measured and drawn on (`_own_side`): side A, or side B where side A is not the whole wall
    (`_partial`: a face other walls share, under a step in thickness; a side other walls stand on). From the map and the file open in
    the kernel, by the face numbers the map names (`faces`, the reader's own, else read from the kernel again)."""
    solid = [wall for wall in mapped["walls"] if wall["drawn_as"] == "solid"]
    counted: dict[int, int] = defaultdict(int)
    for wall in solid:
        for tag in wall["side_a"]["faces"] + wall["side_b"]["faces"]:
            counted[tag] += 1
    shared = frozenset(tag for tag, n in counted.items() if n > 1)
    if faces is None:
        model = gmsh.model
        faces = {tag: _Face(tag=tag, body=0, kind=model.getType(2, tag), area=0.0, centre=np.zeros(3), low=np.zeros(3), high=np.zeros(3),
                            curves={abs(c) for _, c in model.getBoundary([(2, tag)], combined=False, oriented=False)})
                 for tag in counted}
    sides = {}
    for wall in solid:
        read = _Wall(0, wall["side_a"]["faces"], wall["side_b"]["faces"], [])
        sides[wall["id"]] = _own_side(read, _partial(gmsh, read, faces, shared))
    return sides


def _drawing(mapped: dict, drawn: _Drawn, solid_faces: dict[int, _Face], most: int, sides: dict[str, list[int]]) -> dict:
    """The drawing as it is answered beside the map: each solid wall's own side (`sides`: side A, or side B where side A is not the
    whole wall, `_own_side`) and each surface as `positions` (x, y, z after
    each other, mm, to 0.01 mm) and `triangles` (three indices into them each), its faces' shared points written once; and each wall's
    edges as lines of points, one line a curve of the edge: a surface's edge is its curves, a solid wall's edge the curves its face
    shares with the side drawn, each line saying what its curve is (`is`: straight, arc with its `radius_mm`, or curve); each hole's
    rim as one closed line (`holes`); and each corner of a wall, where two of its edges meet at an angle (`corners`: the edges, the
    point and the angle between them, ADR-0167 amendment 18). At most
    `most` triangles in all: where even the coarsest mesh holds more, the walls past the cap are listed with no triangles and the
    drawing says it is not `complete`, so the read is never refused for its drawing."""
    walls, edges, holes, corners = [], [], [], []
    total, complete = 0, True
    for wall in mapped["walls"]:
        index: dict[tuple[float, float, float], int] = {}
        triangles: list[int] = []
        for tag in sides.get(wall["id"], wall["side_a"]["faces"]):
            points, faces_triangles = drawn.faces.get(tag, (np.zeros((0, 3)), np.zeros((0, 3), dtype=np.int64)))
            local = [index.setdefault(_drawn_point(point), len(index)) for point in points]
            for a, b, c in faces_triangles:
                one, two, three = local[int(a)], local[int(b)], local[int(c)]
                if one != two and two != three and one != three:  # a triangle smaller than the rounding is no triangle
                    triangles += [one, two, three]
        if total + len(triangles) // 3 > most:
            index, triangles, complete = {}, [], False
        total += len(triangles) // 3
        walls.append({"id": wall["id"], "positions": [v for point in index for v in point], "triangles": triangles})
        if wall["drawn_as"] == "mid-surface":
            lines = [(edge["id"], curve) for edge in wall["edges"] for curve in edge["curves"]]
            rims = [(hole["id"], list(hole.get("curves") or [])) for hole in wall["holes"]]
        else:
            side = set().union(*(solid_faces[tag].curves for tag in sides[wall["id"]]))
            lines = [(edge["id"], curve) for edge in wall["edges"] for curve in sorted(solid_faces[edge["face"]].curves & side)]
            rims = [(hole["id"], sorted(set().union(*(solid_faces[tag].curves for tag in hole["faces"])) & side)) for hole in wall["holes"]]
        lines = [(edge, curve) for edge, curve in lines if curve in drawn.lines]
        for edge, curve in lines:
            kind, radius = drawn.kinds.get(curve, ("curve", None))
            edges.append({"wall": wall["id"], "edge": edge, "points": [v for point in drawn.lines[curve] for v in _drawn_point(point)],
                          "is": kind, **({"radius_mm": radius} if radius is not None else {})})
        for hole, curves in rims:
            rim = _chained([drawn.lines[curve] for curve in curves if curve in drawn.lines])
            if rim is not None:
                holes.append({"wall": wall["id"], "hole": hole, "points": [v for point in rim for v in _drawn_point(point)]})
        corners += _corners(wall["id"], [(edge, drawn.ends[curve]) for edge, curve in lines if curve in drawn.ends])
    return {"walls": walls, "edges": edges, "holes": holes, "corners": corners, "triangles": total,
            "size_mm": round(drawn.size_mm, DRAWING_DIGITS) + 0.0, "complete": complete}


def _chained(lines: list[np.ndarray]) -> np.ndarray | None:
    """Lines laid end to end into one: each next the one whose start or end (then turned) touches the last point within `CHAIN_MM`;
    None for no line, or lines that do not run on into each other."""
    if not lines:
        return None
    left = list(lines[1:])
    chain = [lines[0]]
    while left:
        end = chain[-1][-1]
        found = next((n for n, line in enumerate(left) if min(float(np.linalg.norm(line[0] - end)),
                                                              float(np.linalg.norm(line[-1] - end))) <= CHAIN_MM), None)
        if found is None:
            return None
        line = left.pop(found)
        chain.append(line if float(np.linalg.norm(line[0] - end)) <= CHAIN_MM else line[::-1])
    return np.vstack([chain[0]] + [line[1:] for line in chain[1:]])


def _corners(wall: str, ends: list[tuple[str, tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]]]) -> list[dict]:
    """A wall's corners: each point where the ends of two of its edges meet within `CHAIN_MM`, with the angle between the directions
    the two leave it in (90 at a square corner, small at a sharp point); edges that run on into each other within `SMOOTH_DEGREES`
    (a side cut in two, a rounded corner's arc) make none. A closed curve has no end."""
    tips = []
    for edge, (start, leaves, end, arrives) in ends:
        if float(np.linalg.norm(start - end)) > CHAIN_MM:
            tips += [(edge, start, leaves), (edge, end, arrives)]
    found: dict[tuple[float, float, float], dict] = {}
    for i, (one, at, way) in enumerate(tips):
        for two, other, other_way in tips[i + 1:]:
            if one == two or float(np.linalg.norm(at - other)) > CHAIN_MM:
                continue
            angle = math.degrees(math.acos(max(-1.0, min(1.0, float(way @ other_way)))))
            if angle >= 180 - SMOOTH_DEGREES:
                continue
            key = _drawn_point(at)
            if key not in found:
                found[key] = {"wall": wall, "edges": sorted({one, two}, key=lambda e: int(e[1:])), "at_mm": list(key),
                              "angle_degrees": round(angle, DRAWING_DIGITS) + 0.0}
    return sorted(found.values(), key=lambda c: [int(e[1:]) for e in c["edges"]])


def _drawn_point(point: np.ndarray) -> tuple[float, float, float]:
    x, y, z = (round(float(v), DRAWING_DIGITS) + 0.0 for v in point)
    return x, y, z
