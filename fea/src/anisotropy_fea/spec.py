"""Coupon model specifications: everything a finite element model is made from, stated in one TOML file (ADR-0030).

A spec names the coupon (its identity card, ADR-0038) and kind, its dimensions, the mesh controls, the layup, the material (from the engine's
cited library or explicit constants, with the out-of-plane constants every deck needs), the grips, the loading,
probe points and the output requests. Numbers are written in the spec's `units` and converted to SI once at
load (ADR-0002). Every key is required unless a default is stated here, and every invalid combination is
refused by name (ADR-0003). The spec is the source of the generated decks; a deck is never edited by hand.
"""

from __future__ import annotations

import hashlib
import math
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, PositiveFloat, ValidationError

from anisotropy_engine.failure import CRITERIA
from anisotropy_engine.lamina import Lamina, Strengths
from anisotropy_engine.laminate import Ply
from anisotropy_engine.library import library_material

from .dogbone import Outline, OutlineError, dogbone_outline
from .mesher import hole_blocks
from .standards import BY_DESIGNATION, PROFILES
from .standards.astm_d4018 import KIND as TOW_KIND
from .units import UNIT_LABEL, unit_factors

Kind = Literal["unnotched_tension", "open_hole_tension", "compression", "shear_pm45", "three_point_bending", "four_point_bending", "plate"]
BENDING_KINDS = ("three_point_bending", "four_point_bending")
IN_PLANE_KINDS = ("unnotched_tension", "open_hole_tension", "compression", "shear_pm45")
PLATE_KINDS = ("plate",)  # a plate states its supports and loads as lists over named regions (ADR-0054)
EDGE_REGIONS = ("Edge-Bottom", "Edge-Top", "Edge-Left", "Edge-Right")  # the plate's four edges, as node rows; Hole joins them when there is a hole
AREA_REGIONS = ("Face",)  # every element; Tab-Bottom and Tab-Top join when there are tabs; a [[regions]] box is an area too
RESERVED_REGIONS = (*EDGE_REGIONS, "Hole", *AREA_REGIONS, "Tab-Bottom", "Tab-Top", "Gauge", "Grip-Bottom", "Grip-Top")
LINE_TOLERANCE = 1e-9  # relative to the length: a node row must sit on a tab or support line within this
# The most elements our kernel builds and solves in one model: the setup check refuses a mesh past it before meshing (ADR-0086
# amendment 1), and the mesh study leaves out a refinement past it (ADR-0068). The file written for Abaqus or Ansys is not held to it,
# and is held to `MOST_ELEMENTS_STATED`.
MOST_ELEMENTS = 40_000
# The most elements a spec may state at all, whatever is made of it: a preview, a run, a file for Abaqus or Ansys, a STEP file (ADR-0086
# amendment 2). Judged from the counts, by arithmetic, before a row, a node or an element is built. It is set where the slowest file
# for Abaqus or Ansys came back in about two thirds of the 30 s the model file's route is given (2026-11-28, through the route, three
# runs each: at about 100,000 elements 15 to 20 s, the dog-bone's Ansys file the slowest at 18.5 to 19.4 s; at 120,000, 18 to 22 s; at
# 200,000, 33 to 37 s, past the limit). Timings on the hosted machine are not measured.
MOST_ELEMENTS_STATED = 100_000
# A coupon's ply angles are counted from its length axis, global y (ADR-0065): the load axis in tension and compression, the span in
# bending, the length of a plate. The engine counts from the laminate x axis (ADR-0004), so a stated angle has its fibre this far past x.
LENGTH_AXIS_ROTATION_DEG = 90.0
ANGLES_FROM_HINT = ("layup.angles_from = \"length\" is required (ADR-0065): a coupon's ply angles are counted from its length axis, the direction it "
                    "is pulled; a spec written before the convention is rewritten by fea/tools/migrate_angles.py, which keeps its physical laminate")


def normalised_angle(angle_deg: float) -> float:
    """The same fibre direction in (-90, 90]: a fibre has no arrow, so 180 degrees is 0 and -90 is 90."""
    angle = math.fmod(angle_deg, 180.0)
    if angle <= -90.0:
        angle += 180.0
    elif angle > 90.0:
        angle -= 180.0
    return 0.0 if angle == 0.0 else angle  # no negative zero


def fibre_angle(stated_deg: float) -> float:
    """The engine's angle, from the laminate x axis (ADR-0004), of a ply stated from the coupon's length axis (ADR-0065)."""
    return normalised_angle(stated_deg + LENGTH_AXIS_ROTATION_DEG)


class SpecError(ValueError):
    """The spec is incomplete, inconsistent, or asks for something this version does not build."""


class Record(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Dogbone(Record):
    """A dumbbell (dog-bone) outline, as the plastics tensile standard draws it (ADR-0075): a straight narrow section of `narrow_width` over
    `narrow_length` at mid-length, joined to the full width by a fillet of `radius` tangent to the narrow section; with `outer_radius`, a
    second arc of that radius tangent to the full width and to the fillet (a reverse curve, D638 Type IV). The outline is symmetric about
    both axes of the coupon; `geometry.width` is the overall width and `geometry.length` the overall length."""

    narrow_width: PositiveFloat
    narrow_length: PositiveFloat
    radius: PositiveFloat
    outer_radius: PositiveFloat | None = None


class Geometry(Record):
    length: PositiveFloat  # total length along the loading axis y, tabs included
    width: PositiveFloat  # along x; the overall width of a dog-bone
    thickness: PositiveFloat | None = None  # the coupon's thickness when its material is isotropic and it has no layup (ADR-0075)
    dogbone: Dogbone | None = None  # unnotched_tension only: a dumbbell outline instead of a straight strip (ADR-0075)
    tab_length: float | None = None  # in-plane kinds: gripped length at each end; 0 means no tabs
    hole_diameter: PositiveFloat | None = None  # open_hole_tension only
    span: PositiveFloat | None = None  # bending kinds: distance between the support lines
    overhang: float | None = None  # bending kinds: length = span + 2 * overhang is checked, not derived
    load_span: PositiveFloat | None = None  # four_point_bending only: distance between the loading-nose lines


class HoleMesh(Record):
    circumferential: int  # nodes around the hole, a multiple of 4
    radial_layers: int
    ring_ratio: float  # inner-square half-side = ring_ratio * hole radius
    growth: float  # radial progression coefficient


class MeshControls(Record):
    mesher: Literal["structured", "gmsh"]
    element_order: Literal[1, 2]
    element_size: PositiveFloat | None = None  # exactly one of element_size, (nx, ny) or (nx, y_partitions, y_seeds)
    nx: int | None = None
    ny: int | None = None
    # Structured mesher, seeded by segment as in Abaqus/CAE: the interior partition lines along y (bottom first) and the number
    # of element rows in each segment between 0, the partitions and the length. Replaces ny; reproduces a CAE mesh node for node.
    y_partitions: list[PositiveFloat] | None = None
    y_seeds: list[int] | None = None
    hole: HoleMesh | None = None


class Layup(Record):
    angles: list[float]  # bottom-first (ADR-0004); the lower half when symmetric; counted from the axis `angles_from` names
    angles_from: Literal["length"]  # the coupon's length axis, global y (ADR-0065); required, so an older spec is refused, never reinterpreted
    symmetric: bool
    # one thickness for every ply, "library" for the library record's, or one per listed ply, bottom-first and in step with `angles`
    # (the lower half when symmetric), for a stack whose plies differ (ADR-0046 amendment 10)
    ply_thickness: PositiveFloat | Literal["library"] | list[PositiveFloat]


class Transverse(Record):
    """Out-of-plane constants: Abaqus LAMINA needs G13 and G23; CalculiX ENGINEERING CONSTANTS also needs E3, nu13, nu23.

    `plane_stress = true` writes nu13 = nu23 = 0, so CalculiX's three-dimensional law, which couples the plies' thickness
    contraction through its single expanded brick, reduces to the plane stress that Abaqus LAMINA and our kernel assume;
    nu23 and nu13 are then not given. `plane_stress = false` sends nu23 and the derived or given nu13 to CalculiX as they are.
    """

    G13: PositiveFloat
    G23: PositiveFloat
    plane_stress: bool
    transverse_isotropy: bool  # true: E3 = E2 and nu13 = nu12, a stated rule; false: E3 and nu13 must be given
    nu23: float | None = None  # required unless plane_stress
    E3: PositiveFloat | None = None
    nu13: float | None = None


class MaterialSpec(Record):
    library: str | None = None  # engine library material id; with it, no explicit constants
    E: PositiveFloat | None = None  # an isotropic material (a plastic, ADR-0075): Young's modulus and Poisson's ratio, no plies and no
    nu: float | None = None  # [material.transverse]; the coupon then states geometry.thickness and no [layup]
    dataset: str | None = None  # the library's primary dataset when absent
    E1: PositiveFloat | None = None
    E2: PositiveFloat | None = None
    G12: PositiveFloat | None = None
    nu12: float | None = None
    F1t: PositiveFloat | None = None
    F1c: PositiveFloat | None = None
    F2t: PositiveFloat | None = None
    F2c: PositiveFloat | None = None
    F6: PositiveFloat | None = None
    f12_star: float | None = None  # Tsai-Wu interaction term; required when tsai_wu is requested; written as the sixth *Fail Stress value
    source: str | None = Field(default=None, min_length=1)  # where the team's own constants come from, as the team states it (a datasheet,
    # a test report); makes them rights class "user-supplied": private, kept with the coupon, never in the library (ADR-0018, ADR-0046)
    transverse: Transverse | None = None  # required for a lamina; refused for an isotropic material


class Grips(Record):
    kind: Literal["nodal", "coupling"]  # nodal: constraints on the grip node sets; coupling: reference nodes with kinematic couplings
    region: Literal["line", "tabs"]  # line: the end node rows only; tabs: every node within tab_length of each end (the team's decks)


class Region(Record):
    """A named box of a plate (ADR-0054): the nodes inside it form a node set, the elements whose centroid lies inside it an element set."""

    name: str
    x0: float
    x1: float
    y0: float
    y1: float


class Support(Record):
    """What a plate holds (ADR-0054): the degrees of freedom named, on every node of a region; a nonzero value is a prescribed displacement
    (dofs 1 to 3, length units) or rotation (dofs 4 to 6, radians) and needs exactly one dof."""

    region: str
    dofs: list[int]
    value: float = 0.0


PRESSURE_DISTRIBUTIONS = ("uniform", "sine")


class Load(Record):
    """What a plate carries (ADR-0054): a total force along one dof spread over a region as consistent nodal loads, or a pressure
    (stress units, positive against the plate's normal: pressing on its top face, toward -z) on an area region. A pressure is uniform,
    or, with `distribution = "sine"` (ADR-0054 amendment 2), `pressure` sin(pi (x - x0)/(x1 - x0)) sin(pi (y - y0)/(y1 - y0)) over the
    region's rectangle (`region_bounds`): `pressure` at its middle and nothing on its sides, each element carrying the distribution's
    mean over it as its own uniform pressure."""

    region: str
    dof: int | None = None
    total: float | None = None
    pressure: float | None = None
    distribution: Literal["uniform", "sine"] = "uniform"


class Loading(Record):
    control: Literal["displacement", "force"]
    value: float  # displacement: length at the moving grip (negative = compression); force: total force; bending: the nose's travel along z, or
    # the total force along z on the nose line(s) (negative = down onto the coupon; ADR-0089 amendment 10)
    # force control on nodal grips only (ADR-0030 amendment 7): true ties the top grip's nodes to move together along the coupon, the force on
    # their reference node, as a gripped tab does and as a coupled grip is; false spreads the force along the grip as a uniform traction
    rigid_grip: bool = False


class Probes(Record):
    nodes: dict[str, tuple[float, float]] = {}
    elements: dict[str, tuple[float, float]] = {}


class AbaqusOutput(Record):
    field_preselect: bool
    node_print: bool
    el_print: bool
    # field output at the middle of every layer, so Abaqus/CAE contours show each ply and tools/abaqus_every_output.py reads every element
    # and ply for the comparison with our kernel (ADR-0089 part 7; Abaqus 2025 accepted it on 2026-11-11); off unless a spec asks for it
    every_layer: bool = False
    # the deck's element for a mesh of order 1: S4R (one reduced-integration point and hourglass control, CAE's default) or S4 (full
    # integration, as our kernel's element is). The founder chose S4 for the tension coupon's comparison on 2026-11-11 (ADR-0089
    # amendment 2): S4's integration is our element's, and S4R's reduced integration and hourglass control are not
    element: Literal["S4R", "S4"] = "S4R"


class CalculixOutput(Record):
    node_print: bool
    el_print: bool
    frd: bool
    el_print_global: bool
    # the twin's normal on a linear membrane run of a layered material (ADR-0030 amendment 11): "stiff" writes E3, G13 and G23 a million
    # times E2 and G12 and nu13 = nu23 = 0, so the normal stays straight as in our membrane kernel; "stated" writes the constants the spec
    # states, as every deck did before 2026-12-02. The coupon input form writes "stiff"; a spec that does not say keeps "stated", so the
    # committed check records keep the decks they were made from
    normal: Literal["stiff", "stated"] = "stated"


ABAQUS_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_\-]{0,79}$")  # a letter, then letters, digits, - or _: no spaces or commas, at most 80


class Names(Record):
    """The names a deck gives its model, so a generated deck opens in Abaqus/CAE as the team named theirs (ADR-0035, amendment 1).

    Without a [names] table a deck uses our names, stated here: part "Coupon", instance "Coupon-1", the library material id in
    capitals (or "EXPLICIT"), layup "Layup-1", section set "All". Names never change the solution.
    """

    part: str
    instance: str
    material: str
    layup: str
    section_set: str


DEFAULT_NAMES = {"part": "Coupon", "instance": "Coupon-1", "layup": "Layup-1", "section_set": "All"}

TEST_CODES = {  # per kind: the test code of a coupon designation and the test's name, in the style of NCAMP's test names (ADR-0038)
    "unnotched_tension": ("UNT", "unnotched tension"),
    "compression": ("UNC", "unnotched compression"),
    "open_hole_tension": ("OHT", "open-hole tension"),
    "shear_pm45": ("IPS", "in-plane shear"),
    "three_point_bending": ("3PB", "three-point bending"),
    "four_point_bending": ("4PB", "four-point bending"),
    "plate": ("PLT", "plate"),
}
DESIGNATION = re.compile(r"^(?P<material>[A-Z][A-Z0-9]*)-(?P<test>[A-Z0-9]+)-(?P<layup>L[1-9][0-9]*)$")
TOW_TEST = "fibre tow tension"  # the fibre tow test of ASTM D4018 on the form's Test list: no spec kind, no model (ADR-0074)


def test_name(kind: str) -> str:
    """The test's name on the form: a spec kind's, or the fibre tow test's for the kind a tow standard covers (ADR-0074)."""
    return TOW_TEST if kind == TOW_KIND else TEST_CODES[kind][1]


class Coupon(Record):
    """The coupon's identity card (ADR-0038): its name, and what it is measured against.

    `designation` is <material code>-<test code>-<layup code>, for example IM7-UNT-L1: the material code names one library
    record, the test code follows from `kind` (TEST_CODES), and the layup code names one stacking sequence. The spec's title
    starts with the designation and the test's name. Material, layup and size are read from the rest of the spec.
    """

    designation: str
    standard: str = Field(min_length=1)  # the test standard the specimen follows, or "none"
    size_from: str = Field(min_length=1)  # where the dimensions come from
    team_model: str = Field(min_length=1)  # the team's own model of this coupon, or "not built yet"
    test_data: str = Field(min_length=1)  # measured results to benchmark against, or "none" and why


class StandardRef(Record):
    """The test standard the coupon follows (ADR-0072): a profile of `standards.PROFILES` by id, and the specimen it names when it names
    more than one. Only structure is checked here; how the coupon meets the standard is the checklist's (`standards.conformance`)."""

    id: str
    variant: str | None = None


class Strain(Record):
    """How the test measures strain along the coupon: an extensometer's gauge length or a bonded strain gauge's active length."""

    device: Literal["extensometer", "strain gauge"]
    gauge_length: PositiveFloat


class Tabs(Record):
    """Bonded tabs, drawn and reported: the model holds the gripped length rigidly and does not carry the tabs as material."""

    thickness: PositiveFloat
    bevel: float  # degrees from the coupon's face: 90 is a square end
    material: str | None = Field(default=None, min_length=1)


class Analysis(Record):
    """How the model is solved (ADR-0142). `large_displacement` follows the plate's shape as the load rises (a step with nonlinear geometry):
    CalculiX solves it in increments and our composite layer reads the plies from its strains (`followed_plate.py`); our own kernel stays
    linear and gives the answer the followed one is set beside."""

    large_displacement: bool = False


class OutputRequests(Record):
    fpf_criteria: list[str]
    abaqus: AbaqusOutput
    calculix: CalculixOutput


class CouponSpec(Record):
    title: str
    coupon: Coupon | None = None  # the identity card; every coupon model has one (ADR-0038)
    test_method: StandardRef | None = None  # the standard the specimen follows, when it follows one (ADR-0072)
    kind: Kind
    units: str  # the unit system the coupon is stated in and read in (units.UNIT_SYSTEMS); a deck is written in units.deck_units_of it (ADR-0061)
    geometry: Geometry
    tabs: Tabs | None = None  # bonded tabs: drawn and reported, not modelled as material
    mesh: MeshControls
    layup: Layup | None = None  # the plies; absent for an isotropic material, which states geometry.thickness instead (ADR-0075)
    material: MaterialSpec
    loading: Loading | None = None  # the one loading of a coupon kind; a plate lists its loads instead
    analysis: Analysis | None = None  # absent: one linear static step; a plate may ask for its shape to be followed (ADR-0142)
    output: OutputRequests
    grips: Grips | None = None  # required for in-plane kinds, absent for bending and for a plate
    supports: list[Support] = []  # a plate's supports (ADR-0054)
    loads: list[Load] = []  # a plate's loads
    regions: list[Region] = []  # a plate's own boxes, beside the built-in regions
    probes: Probes = Probes()
    strain: Strain | None = None  # how the test measures strain along the coupon (ADR-0072)
    names: Names | None = None  # the deck's part, instance, material, layup and section-set names; our names when absent
    source_sha256: str = ""
    source_path: str | None = None
    si: bool = False  # True once `to_si` has run


# --- loading and validation --------------------------------------------------------------------


def parse_spec(text: str, source_path: str | None = None) -> CouponSpec:
    """The spec exactly as written (its own units), validated for completeness and consistency."""
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise SpecError(f"spec is not valid TOML: {exc}") from None
    return spec_from_table(data, hashlib.sha256(text.encode("utf-8")).hexdigest(), source_path)


def spec_from_table(data: dict, source_sha256: str, source_path: str | None = None) -> CouponSpec:
    """The spec a TOML table states, validated as `parse_spec` validates a file: a file's whole text, or the table of a file that holds a
    spec beside something else (a large-displacement case, ADR-0142). `source_sha256` is the hash of the file's text."""
    loader_keys = [key for key in ("si", "source_sha256", "source_path") if key in data]
    if loader_keys:
        raise SpecError(f"spec: {', '.join(loader_keys)} {'is' if len(loader_keys) == 1 else 'are'} set by the loader, not written in a file")
    data["source_sha256"] = source_sha256
    data["source_path"] = source_path
    if isinstance(data.get("layup"), dict) and "angles_from" not in data["layup"]:  # an isotropic material has no layup to count from
        raise SpecError(f"spec: {ANGLES_FROM_HINT}")
    try:
        spec = CouponSpec(**data)
    except ValidationError as exc:
        problems = "; ".join(".".join(str(part) for part in error["loc"]) + ": " + error["msg"] for error in exc.errors())
        raise SpecError(f"spec: {problems}") from None
    validate_spec(spec)
    return spec


def load_spec(path: Path | str) -> CouponSpec:
    """Read, validate and convert a spec file to SI."""
    path = Path(path)
    return to_si(parse_spec(path.read_text(encoding="utf-8"), source_path=str(path)))


def validate_spec(spec: CouponSpec) -> None:
    """Cross-field rules. Works on the spec in its own units or in SI."""
    try:
        unit_factors(spec.units)
    except ValueError as exc:
        raise SpecError(str(exc)) from None
    g, m, kind = spec.geometry, spec.mesh, spec.kind
    bending = kind in BENDING_KINDS
    plate = kind in PLATE_KINDS

    def need(condition: bool, message: str) -> None:
        if not condition:
            raise SpecError(message)

    # geometry keys per kind
    if plate:
        need((m.hole is None) == (g.hole_diameter is None), "a plate with geometry.hole_diameter needs [mesh.hole], and [mesh.hole] needs a hole")
        need((m.mesher == "gmsh") == (g.hole_diameter is not None), "a plate with a hole is meshed by gmsh; without a hole by the structured mesher")
        need(g.span is None and g.overhang is None and g.load_span is None, "span, overhang and load_span belong to bending kinds only")
        need(g.tab_length is None or (g.tab_length >= 0 and 2 * g.tab_length < g.length), "geometry.tab_length must be zero or positive and the two tabs shorter than the length")
        need(spec.grips is None and spec.loading is None, "a plate takes no [grips] or [loading] table: it lists [[supports]] and [[loads]] over its regions")
        need(len(spec.supports) >= 1, "a plate needs at least one [[supports]] entry")
        need(len(spec.loads) >= 1 or any(s.value != 0.0 for s in spec.supports), "a plate needs a [[loads]] entry or a support with a nonzero value")
        names = [r.name for r in spec.regions]
        need(len(set(names)) == len(names), "regions: every name must be unique")
        for r in spec.regions:
            need(bool(ABAQUS_NAME.match(r.name)) and r.name not in RESERVED_REGIONS and not r.name.startswith(("Probe-", "RF-", "Pin-")),
                 f"regions: {r.name!r} is not a name a region may take (a letter, then letters, digits, - or _; not a built-in region's name)")
            need(r.x0 < r.x1 and r.y0 < r.y1, f"regions: {r.name!r} needs x0 < x1 and y0 < y1")
            need(0 <= r.x0 and r.x1 <= g.width and 0 <= r.y0 and r.y1 <= g.length, f"regions: {r.name!r} must lie inside the plate")
        known = plate_regions(spec)
        for i, s in enumerate(spec.supports):
            need(s.region in known, f"supports[{i}]: region {s.region!r} is not one of {', '.join(known)}")
            need(len(s.dofs) >= 1 and all(1 <= d <= 6 for d in s.dofs) and len(set(s.dofs)) == len(s.dofs), f"supports[{i}]: dofs are distinct numbers from 1 to 6")
            need(s.value == 0.0 or len(s.dofs) == 1, f"supports[{i}]: a nonzero value needs exactly one dof")
        for i, ld in enumerate(spec.loads):
            need(ld.region in known, f"loads[{i}]: region {ld.region!r} is not one of {', '.join(known)}")
            force = ld.dof is not None or ld.total is not None
            need(force != (ld.pressure is not None), f"loads[{i}]: give dof and total (a force), or pressure, not both and not neither")
            if force:
                need(ld.dof is not None and ld.total is not None, f"loads[{i}]: a force needs both dof and total")
                need(1 <= ld.dof <= 5 and ld.total != 0.0, f"loads[{i}]: dof must be 1 to 5 and total nonzero")
                need(ld.distribution == "uniform", f"loads[{i}]: a distribution belongs to a pressure; a force is spread as consistent loads")
            else:
                need(ld.pressure != 0.0, f"loads[{i}]: pressure must be nonzero")
                need(ld.region in area_regions(spec), f"loads[{i}]: a pressure acts on an area region ({', '.join(area_regions(spec))}), not on {ld.region!r}")
    else:
        need(not spec.supports and not spec.loads and not spec.regions, "[[supports]], [[loads]] and [[regions]] belong to the plate kind only")
        need(not follows_shape(spec), "analysis.large_displacement belongs to the plate kind only (ADR-0142): a coupon pulled along its length is "
                                      "solved as it stands")
        need(spec.loading is not None, "a coupon kind needs its [loading] table")
        need((g.hole_diameter is None) == (kind != "open_hole_tension"), "geometry.hole_diameter is required for open_hole_tension and refused for every other kind")
        need((m.hole is None) == (kind != "open_hole_tension"), "[mesh.hole] is required for open_hole_tension and refused for every other kind")
    if plate:
        pass
    elif bending:
        need(g.span is not None and g.overhang is not None, "bending kinds need geometry.span and geometry.overhang")
        need(g.tab_length is None, "bending kinds take no geometry.tab_length")
        need(spec.grips is None, "bending kinds take no [grips] table: the supports and noses are the constraints")
        need(g.overhang >= 0, "geometry.overhang must be zero or positive")
        need(math.isclose(g.length, g.span + 2 * g.overhang, rel_tol=1e-9), f"geometry.length ({g.length:g}) must equal span + 2 overhang ({g.span + 2 * g.overhang:g}); it is checked, not derived")
        need((g.load_span is not None) == (kind == "four_point_bending"), "geometry.load_span is required for four_point_bending and refused otherwise")
        if g.load_span is not None:
            need(g.load_span < g.span, "geometry.load_span must be smaller than the span")
    else:
        need(g.span is None and g.overhang is None and g.load_span is None, "span, overhang and load_span belong to bending kinds only")
        need(g.tab_length is not None, "in-plane kinds need geometry.tab_length (0 for no tabs)")
        need(g.tab_length >= 0 and 2 * g.tab_length < g.length, "geometry.tab_length must be zero or positive and the two tabs shorter than the length")
        need(spec.grips is not None, "in-plane kinds need a [grips] table with kind = \"nodal\" or \"coupling\" and region = \"line\" or \"tabs\"")
        need(not spec.loading.rigid_grip or (spec.loading.control == "force" and spec.grips is not None and spec.grips.kind == "nodal"),
             "loading.rigid_grip belongs to force control on nodal grips: a coupled grip is rigid already, and a displacement moves every grip node alike")
        if spec.grips is not None and spec.grips.region == "tabs":
            need(g.tab_length > 0, "grips.region = \"tabs\" needs a positive geometry.tab_length")
    if not plate:
        need((m.mesher == "gmsh") == (kind == "open_hole_tension"),
             "mesh.mesher = \"gmsh\" goes with open_hole_tension and open_hole_tension needs mesh.mesher = \"gmsh\": the structured mesher cannot cut a hole and makes every other kind")
    if g.hole_diameter is not None:
        need(g.hole_diameter < g.width, "geometry.hole_diameter must be smaller than the width")
        need(m.element_size is not None, "mesh.mesher = \"gmsh\" takes mesh.element_size for the blocks around the hole; nx and ny describe the structured rectangle only")
        hole = m.hole
        need(hole.circumferential >= 8 and hole.circumferential % 4 == 0, "mesh.hole.circumferential must be a multiple of 4, at least 8")
        need(hole.radial_layers >= 1 and hole.growth >= 1.0, "mesh.hole.radial_layers must be at least 1 and growth at least 1")
        need(hole.ring_ratio > 1.0 and hole.ring_ratio * g.hole_diameter / 2 < g.width / 2, "mesh.hole.ring_ratio must exceed 1 and keep the inner square inside the width")
        half = hole.ring_ratio * g.hole_diameter / 2
        need(half < g.length / 2, "mesh.hole.ring_ratio must keep the inner square inside the length")
        if g.tab_length:  # a plate may state none: the sentence prints it, so it is built only where there are tabs to judge
            need(g.tab_length < g.length / 2 - half,
                 f"the tabs (tab_length {g.tab_length:g}) must end before the inner square around the hole begins at y = {g.length / 2 - half:g}")
    # mesh counts
    seeded = m.y_partitions is not None or m.y_seeds is not None
    if seeded:
        need(m.y_partitions is not None and m.y_seeds is not None, "mesh.y_partitions and mesh.y_seeds go together")
        need(m.mesher == "structured", "mesh.y_partitions and mesh.y_seeds seed the structured mesher only")
        need(m.nx is not None and m.ny is None and m.element_size is None,
             "mesh.y_seeds replaces mesh.ny: give mesh.nx with mesh.y_partitions and mesh.y_seeds, and neither mesh.ny nor mesh.element_size")
        need(len(m.y_seeds) == len(m.y_partitions) + 1, "mesh.y_seeds needs one count per segment, one more than mesh.y_partitions")
        need(m.nx >= 1 and all(seed >= 1 for seed in m.y_seeds), "mesh.nx and every mesh.y_seeds count must be at least 1")
        edges = [0.0, *m.y_partitions, g.length]
        need(all(a < b for a, b in zip(edges, edges[1:])), "mesh.y_partitions must increase strictly and lie inside the length")
    else:
        need((m.element_size is None) != (m.nx is None and m.ny is None), "give mesh.element_size or both mesh.nx and mesh.ny, not both and not neither")
        need((m.nx is None) == (m.ny is None), "mesh.nx and mesh.ny go together")
        if m.nx is not None:
            need(m.nx >= 1 and m.ny >= 1, "mesh.nx and mesh.ny must be at least 1")
    try:  # arithmetic on the counts: nothing is built yet, and nothing is built for a mesh past the limit (ADR-0086 amendment 2)
        stated = element_estimate(spec)
    except OverflowError:  # a count beyond any number
        stated = None
    except TypeError:  # a count that is missing: the rules above and below name it
        stated = 0
    need(stated is not None and stated <= MOST_ELEMENTS_STATED,
         f"the mesh would have {element_count_text(stated)} elements; a setup holds at most {MOST_ELEMENTS_STATED:,}: give a larger mesh.element_size "
         + ("or fewer rows" if m.hole is None else "or, round the hole, a smaller mesh.hole.circumferential or fewer mesh.hole.radial_layers"))
    if m.mesher == "structured":
        nx, ny = mesh_counts(spec)
        lines = node_lines(spec)
        if seeded:
            rows = row_coordinates(spec)
            bad = [name for name, y in lines.items() if not any(abs(y - row) <= LINE_TOLERANCE * g.length for row in rows)]
            if bad:
                raise SpecError(f"mesh.y_partitions and mesh.y_seeds put no node row on the line(s) {bad} (y = {[f'{lines[b]:g}' for b in bad]}); "
                                f"add each line to mesh.y_partitions")
        else:
            bad = [name for name, y in lines.items() if not on_a_row(y, g.length, ny)]
            if bad:
                raise SpecError(f"mesh.ny = {ny} puts no node row on the line(s) {bad} (y = {[f'{lines[b]:g}' for b in bad]}); "
                                f"admissible ny near {ny}: {admissible_ny(g.length, list(lines.values()), ny)}")
    # the dog-bone outline (ADR-0075)
    if g.dogbone is not None:
        need(kind == "unnotched_tension", "geometry.dogbone belongs to unnotched_tension only")
        need(m.mesher == "structured", "a dog-bone is meshed by the structured mesher, its columns following the outline: set mesh.mesher = \"structured\"")
        try:
            outline_of(spec)
        except OutlineError as exc:
            raise SpecError(f"geometry.dogbone: {exc}") from None
    # layup, or the thickness of an isotropic material (ADR-0075)
    mat = spec.material
    isotropic = mat.E is not None or mat.nu is not None
    if isotropic:
        need(mat.E is not None and mat.nu is not None, "an isotropic material needs both material.E and material.nu")
        need(-1.0 < mat.nu < 0.5, f"material.nu must lie strictly between -1 and 0.5 for an isotropic material, not {mat.nu:g}")
        need(mat.library is None and mat.dataset is None and all(v is None for v in (mat.E1, mat.E2, mat.G12, mat.nu12, mat.F1t, mat.F1c, mat.F2t, mat.F2c, mat.F6,
                                                                                      mat.f12_star)),
             "material.E and material.nu state an isotropic material: give no library, no ply constants (E1, E2, G12, nu12) and no ply strengths")
        need(mat.transverse is None, "an isotropic material takes no [material.transverse]: its out-of-plane constants follow from E and nu")
        need(spec.layup is None and g.thickness is not None, "an isotropic material has no plies: give geometry.thickness and no [layup]")
        need(kind in IN_PLANE_KINDS and kind != "shear_pm45", "an isotropic material is built for the pulled and pushed coupons (not in-plane shear, "
                                                             "bending or a plate) in this version")
        need(not spec.output.fpf_criteria, "output.fpf_criteria: the first-ply failure criteria are written for plies; an isotropic material "
                                           "takes none in this version (its yield is a later part, ADR-0075)")
    else:
        need(spec.layup is not None, "the spec needs a [layup] (or, for an isotropic material, material.E, material.nu and geometry.thickness)")
        need(g.thickness is None, "geometry.thickness belongs to an isotropic material; a laminate's thickness follows from its plies")
        need(mat.transverse is not None, "material needs a [material.transverse] table: the out-of-plane constants every deck writes for a ply")
        need(len(spec.layup.angles) >= 1, "layup.angles must list at least one ply")
        if isinstance(spec.layup.ply_thickness, list):
            need(len(spec.layup.ply_thickness) == len(spec.layup.angles),
                 f"layup.ply_thickness lists {len(spec.layup.ply_thickness)} thicknesses and layup.angles {len(spec.layup.angles)} plies: "
                 "give one thickness per listed ply, bottom first, or one number for every ply")
    if kind == "shear_pm45" and not isotropic:
        angles = full_angles(spec)
        need(all(abs(abs(a) - 45.0) < 1e-9 for a in angles), "shear_pm45 needs every ply at +45 or -45 degrees")
        need(sum(a > 0 for a in angles) == sum(a < 0 for a in angles), "shear_pm45 needs a balanced layup: as many +45 as -45 plies")
    # material
    explicit = [mat.E1, mat.E2, mat.G12, mat.nu12]
    if isotropic:
        pass
    elif mat.library is not None:
        need(all(v is None for v in explicit + [mat.F1t, mat.F1c, mat.F2t, mat.F2c, mat.F6]), "material.library excludes explicit constants and strengths")
        need(mat.source is None, "material.source states where explicit constants come from; a library record carries its own citation")
    else:
        need(all(v is not None for v in explicit), "material needs library or all of E1, E2, G12, nu12")
        need(mat.dataset is None, "material.dataset goes with material.library")
        strengths = [mat.F1t, mat.F1c, mat.F2t, mat.F2c, mat.F6]
        need(all(v is not None for v in strengths) or all(v is None for v in strengths), "give all five strengths F1t, F1c, F2t, F2c, F6 or none")
    t = mat.transverse
    if t is None:
        pass
    elif t.plane_stress:
        need(t.nu23 is None and t.nu13 is None, "material.transverse: with plane_stress = true, nu13 = nu23 = 0 are written; do not give nu23 or nu13")
        if t.transverse_isotropy:
            need(t.E3 is None, "material.transverse: with transverse_isotropy = true, E3 is derived (E3 = E2); do not give it")
        else:
            need(t.E3 is not None, "material.transverse: with transverse_isotropy = false, E3 is required")
    else:
        need(t.nu23 is not None, "material.transverse: nu23 is required unless plane_stress = true")
        if t.transverse_isotropy:
            need(t.E3 is None and t.nu13 is None, "material.transverse: with transverse_isotropy = true, E3 and nu13 are derived (E3 = E2, nu13 = nu12); do not give them")
        else:
            need(t.E3 is not None and t.nu13 is not None, "material.transverse: with transverse_isotropy = false, E3 and nu13 are required")
    # loading
    if spec.loading is not None:
        need(spec.loading.value != 0, "loading.value must not be zero")
        if kind == "compression":
            need(spec.loading.value < 0, "compression needs a negative loading.value (a positive value is a tension coupon)")
        if kind in ("unnotched_tension", "open_hole_tension", "shear_pm45"):
            need(spec.loading.value > 0, f"{kind} needs a positive loading.value")
    # output
    for criterion in spec.output.fpf_criteria:
        need(criterion in CRITERIA, f"output.fpf_criteria: unknown criterion {criterion!r}; known: {', '.join(CRITERIA)}")
        need(criterion != "max_strain", "output.fpf_criteria: max_strain is refused; a deck carries no strain limits")
    if "tsai_wu" in spec.output.fpf_criteria:
        need(mat.f12_star is not None, "output.fpf_criteria asks for tsai_wu, so material.f12_star is required (ADR-0021)")
    if mat.f12_star is not None:
        need(-1.0 < mat.f12_star < 1.0, "material.f12_star must lie strictly between -1 and 1")
    # probes inside the coupon
    for group, probes in (("nodes", spec.probes.nodes), ("elements", spec.probes.elements)):
        for name, (x, y) in probes.items():
            need(0 <= x <= g.width and 0 <= y <= g.length, f"probes.{group} {name!r} at ({x:g}, {y:g}) lies outside the coupon")
    # names
    if spec.names is not None:
        for field in ("part", "instance", "material", "layup", "section_set"):
            value = getattr(spec.names, field)
            need(bool(ABAQUS_NAME.match(value)), f"names.{field} = {value!r}: a name starts with a letter and holds only letters, digits, - and _ (at most 80)")
        need(spec.names.part != spec.names.instance, "names.part and names.instance must differ")
    # the test standard, the strain measurement and the tabs (ADR-0072): their structure; how the coupon meets a standard is the checklist's
    if spec.test_method is not None:
        method = spec.test_method
        profile = PROFILES.get(method.id)
        need(profile is not None, f"test_method.id = {method.id!r} is not one of {', '.join(PROFILES)}")
        need(kind in profile.kinds, f"test_method.id = {method.id!r}: {profile.designation} covers {', '.join(test_name(k) for k in profile.kinds)}, "
                                    f"not {TEST_CODES[kind][1]}")
        need(spec.coupon is not None and spec.coupon.standard == profile.designation,
             f"test_method.id = {method.id!r} needs coupon.standard = {profile.designation!r}, the designation it is listed under")
        if profile.variant_words:
            need(method.variant in profile.variant_words, f"test_method.variant must be one of {', '.join(profile.variant_words)} for {profile.designation}")
        else:
            need(method.variant is None, f"test_method.variant: {profile.designation} names no specimens")
        if profile.requires_strain:
            need(spec.strain is not None, f"test_method.id = {method.id!r}: {profile.designation} counts the strain measurement's gauge length in its "
                                          "rules, so the spec needs a [strain] table")
    elif spec.coupon is not None:
        named = BY_DESIGNATION.get(spec.coupon.standard)
        need(named is None, f"coupon.standard = {spec.coupon.standard!r} names a standard we check, so the spec needs [test_method] id = {named.id!r}"
             if named is not None else "")
    if spec.strain is not None:
        need(kind in IN_PLANE_KINDS, "[strain] belongs to the pulled and pushed kinds")
        free = g.length - 2 * (g.tab_length or 0.0)
        need(spec.strain.gauge_length < free, f"strain.gauge_length ({spec.strain.gauge_length:g}) must fit between the grips, {free:g} apart")
        if g.dogbone is not None:  # over the fillets the strain is no longer the narrow section's, while the stress is read on it
            need(spec.strain.gauge_length <= g.dogbone.narrow_length, f"strain.gauge_length ({spec.strain.gauge_length:g}) must lie within the "
                 f"dog-bone's narrow section, geometry.dogbone.narrow_length = {g.dogbone.narrow_length:g}")
    if g.dogbone is not None and spec.grips is not None and spec.grips.region == "tabs":
        need(2 * (g.tab_length or 0.0) <= g.length - g.dogbone.narrow_length, f"geometry.tab_length ({g.tab_length:g}) reaches the dog-bone's "
             f"narrow section: each grip holds at most (length - narrow_length) / 2 = {(g.length - g.dogbone.narrow_length) / 2:g}")
    if spec.tabs is not None:
        need(kind in IN_PLANE_KINDS and bool(g.tab_length), "[tabs] describes bonded tabs: a pulled or pushed kind with a positive geometry.tab_length")
        need(0.0 < spec.tabs.bevel <= 90.0, f"tabs.bevel is an angle in degrees above 0 and at most 90, not {spec.tabs.bevel:g}")
    # the coupon's identity card
    if spec.coupon is not None:
        designation = spec.coupon.designation
        code, name = TEST_CODES[kind]
        match = DESIGNATION.match(designation)
        need(match is not None, f"coupon.designation = {designation!r}: write <material code>-<test code>-<layup code> in capitals, "
                                f"for example IM7-{code}-L1")
        need(match.group("test") == code, f"coupon.designation = {designation!r}: kind {kind} has the test code {code}, not {match.group('test')}")
        need(spec.title.startswith(f"{designation}, {name}: "), f"title must start with the coupon's name and test: \"{designation}, {name}: ...\"")


def follows_shape(spec: CouponSpec) -> bool:
    """Whether the spec asks for its shape to be followed as the load rises (`[analysis] large_displacement = true`, ADR-0142)."""
    return spec.analysis is not None and spec.analysis.large_displacement


def is_isotropic(spec: CouponSpec) -> bool:
    """The coupon is one isotropic material with no plies (ADR-0075): material.E and material.nu, geometry.thickness, no [layup]."""
    return spec.material.E is not None


def outline_of(spec: CouponSpec) -> Outline | None:
    """The dog-bone outline in the spec's lengths (SI once `to_si` has run); None for a straight strip. Raises OutlineError on sizes that make none."""
    g = spec.geometry
    if g.dogbone is None:
        return None
    d = g.dogbone
    return dogbone_outline(d.narrow_width, d.narrow_length, d.radius, d.outer_radius, g.width, g.length)


def section_width(spec: CouponSpec) -> float:
    """The width of the section the load is read over: the narrow section of a dog-bone, else the coupon's width."""
    g = spec.geometry
    return g.dogbone.narrow_width if g.dogbone is not None else g.width


def full_angles(spec: CouponSpec) -> list[float]:
    """The stated angles of every ply, bottom-first, the symmetric half mirrored: what the coupon's labels print (ADR-0065). An isotropic
    material is one layer of itself, its axis 1 along the length: [0] (ADR-0075)."""
    if spec.layup is None:
        return [0.0]
    angles = list(spec.layup.angles)
    return angles + angles[::-1] if spec.layup.symmetric else angles


def fibre_angles(spec: CouponSpec) -> list[float]:
    """The engine's angle of every ply, bottom-first: the stated angle turned from the length axis to the x axis (ADR-0065, ADR-0004)."""
    return [fibre_angle(angle) for angle in full_angles(spec)]


def mesh_counts(spec: CouponSpec) -> tuple[int, int]:
    m, g = spec.mesh, spec.geometry
    if m.y_seeds is not None:
        return m.nx, sum(m.y_seeds)
    if m.nx is not None:
        return m.nx, m.ny
    across = section_width(spec)  # a dog-bone's columns follow its outline, so the narrow section sets their count (ADR-0075)
    return max(1, math.ceil(across / m.element_size - 1e-9)), max(1, math.ceil(g.length / m.element_size - 1e-9))


def element_estimate(spec: CouponSpec) -> int:
    """How many elements the spec's mesh will have, from its counts alone, before anything is meshed: nx by ny for the structured mesher;
    for Gmsh's plate with a hole, the count of the blocks the mesher cuts (`mesher.hole_blocks`), which is the mesh's own: the column and
    the band through the hole carry a quarter of the nodes around it across the whole plate, so those nodes count far more than once."""
    m, g = spec.mesh, spec.geometry
    if m.mesher == "structured":
        nx, ny = mesh_counts(spec)
        return nx * ny
    if m.hole is None or g.hole_diameter is None:  # a spec the rules refuse by name: the rectangle at the element size
        return math.ceil(g.width / m.element_size) * math.ceil(g.length / m.element_size)
    blocks = hole_blocks(g.width, g.length, g.hole_diameter, m.element_size, m.hole.circumferential, m.hole.ring_ratio, g.tab_length or 0.0)
    return blocks.elements(m.hole.radial_layers)


def element_count_text(count: int | None) -> str:
    """An element count as a refusal prints it: with its thousands marked, and a count past a million million, or beyond any number
    (None), in words, since its digits would say nothing more."""
    return "more than 1,000,000,000,000" if count is None or count > 10**12 else f"{count:,}"


def row_coordinates(spec: CouponSpec) -> list[float] | None:
    """The y of every node row of a mesh seeded by segment (bottom first, 0 to the length), or None for a uniform mesh.

    Each segment between 0, the partition lines and the length is divided evenly into its seed count, as Abaqus/CAE's
    "seed edge by number" does; the rows therefore change spacing at the partition lines, exactly like a CAE mesh.
    """
    m, g = spec.mesh, spec.geometry
    if m.y_seeds is None:
        return None
    edges = [0.0, *m.y_partitions, g.length]
    rows = [a + (b - a) * k / n for a, b, n in zip(edges, edges[1:], m.y_seeds) for k in range(n)]
    return rows + [g.length]


def node_lines(spec: CouponSpec) -> dict[str, float]:
    """The y lines that must coincide with node rows: tab boundaries, support lines, loading-nose lines."""
    g = spec.geometry
    lines: dict[str, float] = {}
    if spec.kind in BENDING_KINDS:
        lines["Support-Left"] = g.overhang
        lines["Support-Right"] = g.length - g.overhang
        if spec.kind == "three_point_bending":
            lines["Nose"] = g.length / 2
        else:
            lines["Nose-1"] = g.length / 2 - g.load_span / 2
            lines["Nose-2"] = g.length / 2 + g.load_span / 2
    elif g.tab_length:
        lines["Tab-Bottom-Line"] = g.tab_length
        lines["Tab-Top-Line"] = g.length - g.tab_length
    return lines


def edge_regions(spec: CouponSpec) -> tuple[str, ...]:
    """The regions of a plate that are lines of nodes: the four edges and, with a hole, its ring."""
    return (*EDGE_REGIONS, *(("Hole",) if spec.geometry.hole_diameter is not None else ()))


def area_regions(spec: CouponSpec) -> tuple[str, ...]:
    """The regions of a plate that hold elements: the whole face, the tabs when there are tabs, and the spec's own boxes."""
    tabs = ("Tab-Bottom", "Tab-Top") if spec.geometry.tab_length else ()
    return (*AREA_REGIONS, *tabs, *(r.name for r in spec.regions))


def region_bounds(spec: CouponSpec, region: str) -> tuple[float, float, float, float]:
    """The rectangle (x0, x1, y0, y1) an area region covers, in the spec's own units: the whole plate for Face, the tabs' bands across the
    plate's width, a drawn box as drawn. A varying pressure is laid over it (ADR-0054 amendment 2). x runs across the plate, y along it."""
    g = spec.geometry
    if region == "Face":
        return 0.0, g.width, 0.0, g.length
    if region == "Tab-Bottom" and g.tab_length:
        return 0.0, g.width, 0.0, g.tab_length
    if region == "Tab-Top" and g.tab_length:
        return 0.0, g.width, g.length - g.tab_length, g.length
    for r in spec.regions:
        if r.name == region:
            return r.x0, r.x1, r.y0, r.y1
    raise SpecError(f"region {region!r} is not an area of this plate ({', '.join(area_regions(spec))})")


def plate_regions(spec: CouponSpec) -> tuple[str, ...]:
    """Every region a plate's supports and loads may name."""
    return (*edge_regions(spec), *area_regions(spec))


def on_a_row(y: float, length: float, ny: int) -> bool:
    position = y / length * ny
    return abs(position - round(position)) <= LINE_TOLERANCE * ny


def admissible_ny(length: float, lines: list[float], near: int, window: int = 12) -> list[int]:
    return [ny for ny in range(max(1, near - window), near + window + 1) if all(on_a_row(y, length, ny) for y in lines)]


# --- units --------------------------------------------------------------------------------------


def to_si(spec: CouponSpec) -> CouponSpec:
    """Every dimensioned number converted from the spec's units to SI base units; `si` set."""
    if spec.si:
        return spec
    f = unit_factors(spec.units)
    L, S, F = f["length"], f["stress"], f["force"]
    scale = lambda v, k: None if v is None else v * k  # noqa: E731
    d = spec.geometry.dogbone
    dogbone = None if d is None else d.model_copy(update={"narrow_width": d.narrow_width * L, "narrow_length": d.narrow_length * L, "radius": d.radius * L,
                                                          "outer_radius": scale(d.outer_radius, L)})
    g = spec.geometry.model_copy(update={"length": spec.geometry.length * L, "width": spec.geometry.width * L,
                                         "thickness": scale(spec.geometry.thickness, L), "dogbone": dogbone,
                                         "tab_length": scale(spec.geometry.tab_length, L), "hole_diameter": scale(spec.geometry.hole_diameter, L),
                                         "span": scale(spec.geometry.span, L), "overhang": scale(spec.geometry.overhang, L),
                                         "load_span": scale(spec.geometry.load_span, L)})
    m = spec.mesh.model_copy(update={"element_size": scale(spec.mesh.element_size, L),
                                     "y_partitions": None if spec.mesh.y_partitions is None else [p * L for p in spec.mesh.y_partitions]})
    layup = None if spec.layup is None else spec.layup.model_copy(
        update={"ply_thickness": spec.layup.ply_thickness if spec.layup.ply_thickness == "library"
                else [t * L for t in spec.layup.ply_thickness] if isinstance(spec.layup.ply_thickness, list) else spec.layup.ply_thickness * L})
    t = spec.material.transverse
    transverse = None if t is None else t.model_copy(update={"G13": t.G13 * S, "G23": t.G23 * S, "E3": scale(t.E3, S)})
    mat = spec.material.model_copy(update={"E": scale(spec.material.E, S), "E1": scale(spec.material.E1, S), "E2": scale(spec.material.E2, S), "G12": scale(spec.material.G12, S),
                                           "F1t": scale(spec.material.F1t, S), "F1c": scale(spec.material.F1c, S), "F2t": scale(spec.material.F2t, S),
                                           "F2c": scale(spec.material.F2c, S), "F6": scale(spec.material.F6, S), "transverse": transverse})
    loading = None if spec.loading is None else spec.loading.model_copy(update={"value": spec.loading.value * (L if spec.loading.control == "displacement" else F)})
    probes = spec.probes.model_copy(update={"nodes": {k: (x * L, y * L) for k, (x, y) in spec.probes.nodes.items()},
                                            "elements": {k: (x * L, y * L) for k, (x, y) in spec.probes.elements.items()}})
    supports = [s.model_copy(update={"value": s.value * (L if all(d <= 3 for d in s.dofs) else 1.0)}) for s in spec.supports]  # rotations stay in radians
    loads = [ld.model_copy(update={"total": scale(ld.total, F if ld.dof is None or ld.dof <= 3 else F * L), "pressure": scale(ld.pressure, S)})
             for ld in spec.loads]  # a total on a turn (dofs 4 to 6) is a moment: force times length
    regions = [r.model_copy(update={"x0": r.x0 * L, "x1": r.x1 * L, "y0": r.y0 * L, "y1": r.y1 * L}) for r in spec.regions]
    strain = None if spec.strain is None else spec.strain.model_copy(update={"gauge_length": spec.strain.gauge_length * L})
    tabs = None if spec.tabs is None else spec.tabs.model_copy(update={"thickness": spec.tabs.thickness * L})  # the bevel stays in degrees
    return spec.model_copy(update={"geometry": g, "mesh": m, "layup": layup, "material": mat, "loading": loading, "probes": probes, "si": True,
                                   "supports": supports, "loads": loads, "regions": regions, "strain": strain, "tabs": tabs})


# --- what the model takes from the spec ---------------------------------------------------------


@dataclass(frozen=True)
class MaterialDefinition:
    """One material, SI, with every constant a deck may need and where the numbers come from."""

    name: str
    E1: float
    E2: float
    nu12: float
    G12: float
    G13: float
    G23: float
    E3: float
    nu13: float
    nu23: float
    plane_stress: bool  # nu13 and nu23 above are 0 because the spec asked for plane stress
    strengths: Strengths | None
    f12_star: float | None
    source: str  # "library im7-8552 / <dataset>", "the team's own constants: <their source>", or "explicit constants in the spec"
    rights: str  # the library's rights class; "user-supplied" for the team's own constants (with a source); "spec" for explicit constants
    citation_lines: tuple[str, ...]  # one line per value, for the deck header
    isotropic: bool = False  # one isotropic material (ADR-0075): the decks write *Elastic E, nu and a homogeneous shell section

    @property
    def lamina(self) -> Lamina:
        return Lamina(E1=self.E1, E2=self.E2, G12=self.G12, nu12=self.nu12, strengths=self.strengths)


def spec_material(spec: CouponSpec) -> MaterialDefinition:
    """The material in SI. Library values carry their page citations; explicit constants carry none."""
    if not spec.si:
        raise SpecError("spec_material needs the spec in SI (load_spec or to_si)")
    mat = spec.material
    t = mat.transverse
    if mat.E is not None:  # isotropic (ADR-0075): every direction alike, G = E / (2 (1 + nu))
        E, nu = mat.E, mat.nu
        G = E / (2.0 * (1.0 + nu))
        if mat.source is not None:
            source, rights, name = f"the team's own constants: {mat.source}", "user-supplied", "EXPLICIT"
        else:
            source, rights, name = "explicit constants in the spec", "spec", "EXPLICIT"
        if spec.names is not None:
            name = spec.names.material
        return MaterialDefinition(name=name, E1=E, E2=E, nu12=nu, G12=G, G13=G, G23=G, E3=E, nu13=nu, nu23=nu, plane_stress=False, strengths=None,
                                  f12_star=None, source=source, rights=rights, citation_lines=(), isotropic=True)
    if mat.library is not None:
        try:
            lib = library_material(mat.library, mat.dataset)
        except ValueError as exc:
            raise SpecError(f"material.library: {exc}") from None
        lamina = lib.lamina
        citations = tuple(f"{v.role} = {v.source_value:g} {v.source_unit} ({v.basis}), page {v.page}: {v.reference_url}" for v in lib.values)
        source, rights, name = f"library {lib.material_id} / {lib.dataset_id} (record {lib.record_revision}; {lib.citation})", lib.rights, lib.material_id.upper()
        if lib.authors:
            source = f"library {lib.material_id} / {lib.dataset_id} (record {lib.record_revision}; {lib.authors}, {lib.citation})"
        strengths = lamina.strengths
        E1, E2, G12, nu12 = lamina.E1, lamina.E2, lamina.G12, lamina.nu12
    else:
        E1, E2, G12, nu12 = mat.E1, mat.E2, mat.G12, mat.nu12
        strengths = Strengths(F1t=mat.F1t, F1c=mat.F1c, F2t=mat.F2t, F2c=mat.F2c, F6=mat.F6) if mat.F1t is not None else None
        if mat.source is not None:  # the team's own constants, as stated on their coupon input form
            citations, source, rights, name = (), f"the team's own constants: {mat.source}", "user-supplied", "EXPLICIT"
        else:
            citations, source, rights, name = (), "explicit constants in the spec", "spec", "EXPLICIT"
    if spec.names is not None:
        name = spec.names.material
    E3 = E2 if t.transverse_isotropy else t.E3
    nu13 = 0.0 if t.plane_stress else (nu12 if t.transverse_isotropy else t.nu13)
    nu23 = 0.0 if t.plane_stress else t.nu23
    return MaterialDefinition(name=name, E1=E1, E2=E2, nu12=nu12, G12=G12, G13=t.G13, G23=t.G23, E3=E3, nu13=nu13, nu23=nu23, plane_stress=t.plane_stress,
                              strengths=strengths, f12_star=mat.f12_star, source=source, rights=rights, citation_lines=citations)


def spec_ply_thicknesses(spec: CouponSpec) -> list[float]:
    """Every ply's thickness, bottom-first, a symmetric layup's mirrored as its angles are (`full_angles`); for an isotropic material, the
    coupon's thickness, its one layer (ADR-0075). A layup may give one thickness per listed ply (ADR-0046 amendment 10)."""
    if spec.layup is not None and isinstance(spec.layup.ply_thickness, list):
        listed = [float(t) for t in spec.layup.ply_thickness]
        return listed + listed[::-1] if spec.layup.symmetric else listed
    return [spec_ply_thickness(spec)] * len(full_angles(spec))


def uniform_ply_thickness(spec: CouponSpec) -> float | None:
    """The one thickness every ply has, or None when the plies differ (ADR-0046 amendment 10)."""
    thicknesses = spec_ply_thicknesses(spec)
    return thicknesses[0] if all(t == thicknesses[0] for t in thicknesses) else None


def laminate_thickness(spec: CouponSpec) -> float:
    """The laminate's thickness: the sum of its plies', or an isotropic coupon's own."""
    return float(sum(spec_ply_thicknesses(spec)))


def spec_ply_thickness(spec: CouponSpec) -> float:
    """The thickness of one ply; for an isotropic material, the coupon's thickness, its one layer (ADR-0075). A layup whose plies differ
    has no one ply thickness and is refused here: ask `spec_ply_thicknesses` for them (ADR-0046 amendment 10)."""
    if spec.layup is None:
        return float(spec.geometry.thickness)
    if isinstance(spec.layup.ply_thickness, list):
        listed = {float(t) for t in spec.layup.ply_thickness}
        if len(listed) == 1:
            return listed.pop()
        raise SpecError("the plies of this layup differ in thickness: there is no one ply thickness (spec_ply_thicknesses gives each)")
    if spec.layup.ply_thickness != "library":
        return float(spec.layup.ply_thickness)
    mat = spec.material
    if mat.library is None:
        raise SpecError("layup.ply_thickness = \"library\" needs material.library")
    lib = library_material(mat.library, mat.dataset)
    if lib.ply_thickness_m is None:
        raise SpecError(f"layup.ply_thickness = \"library\": dataset {lib.dataset_id!r} has no ply thickness ({'; '.join(lib.not_provided) or 'not provided'})")
    return lib.ply_thickness_m


def layup_text(spec: CouponSpec) -> str:
    """The stacking sequence as written on a coupon, for example [45/0/-45/90]s; "isotropic" for a material with no plies (ADR-0075)."""
    if spec.layup is None:
        return "isotropic"
    return "[" + "/".join(f"{angle:g}" for angle in spec.layup.angles) + "]" + ("s" if spec.layup.symmetric else "")


def coupon_card(spec: CouponSpec) -> list[tuple[str, str]]:
    """The identity card as (label, value) rows, lengths in the spec's units; empty when the spec has no [coupon] table."""
    c = spec.coupon
    if c is None:
        return []
    unit, metres = UNIT_LABEL[spec.units]["length"], unit_factors(spec.units)["length"]
    factor = metres if spec.si else 1.0  # the spec's lengths are in SI once `to_si` has run
    length = lambda v: f"{v / factor:g} {unit}"  # noqa: E731
    g = spec.geometry
    plies = len(full_angles(spec))
    library_thickness = spec.layup is not None and spec.layup.ply_thickness == "library"
    scale = metres if library_thickness else factor  # a library thickness is always SI
    each = [t / scale for t in spec_ply_thicknesses(spec)]
    thickness = each[0]
    listed = each[: len(spec.layup.angles)] if spec.layup is not None else each
    of = (f"{thickness:g} {unit}" if all(t == thickness for t in each)
          else "/".join(f"{t:g}" for t in listed) + f" {unit}" + (" mirrored" if spec.layup is not None and spec.layup.symmetric else ""))
    mat = spec.material
    if mat.library is not None:
        material = f"{library_material(mat.library, mat.dataset).name} (library record {mat.library}, dataset {mat.dataset})"
    elif mat.source is not None:
        material = f"{spec.names.material if spec.names else 'own material'} (the team's own constants; source: {mat.source})"
    else:
        material = "explicit constants in the spec"
    if mat.E is not None:
        material += ", isotropic"
    size = f"{length(g.length)} long, {length(g.width)} wide"
    if g.dogbone is not None:
        d = g.dogbone
        size += (f", a dog-bone narrowing to {length(d.narrow_width)} over {length(d.narrow_length)} with a {length(d.radius)} fillet"
                 + (f" and a {length(d.outer_radius)} outer radius" if d.outer_radius is not None else ""))
    if g.tab_length:
        size += f", {length(g.tab_length)} tabs at each end"
    if g.hole_diameter:
        size += f", central hole of {length(g.hole_diameter)}"
    if g.span:
        size += f", span {length(g.span)}"
    card = [
        ("Coupon", c.designation),
        ("Test", TEST_CODES[spec.kind][1]),
        ("Material", material),
        ("Layup", f"none: one isotropic material, {thickness:g} {unit} thick" if spec.layup is None
         else f"{layup_text(spec)}, {plies} plies of {of}, {sum(each):g} {unit} thick"),
        ("Size", size),
        ("Size from", c.size_from),
        ("Standard", c.standard),
    ]
    if spec.test_method is not None and spec.test_method.variant is not None:  # rows a spec without a standard never prints (ADR-0072)
        card.append(("Specimen", spec.test_method.variant))
    if spec.tabs is not None:
        card.append(("Tabs", f"bonded, {length(spec.tabs.thickness)} thick, {spec.tabs.bevel:g} deg bevel" + (f", {spec.tabs.material}" if spec.tabs.material else "")
                     + "; drawn and reported, not modelled"))
    if spec.strain is not None:
        card.append(("Strain measurement", f"{spec.strain.device}, {length(spec.strain.gauge_length)} gauge length"))
    return card + [("Team's model", c.team_model), ("Test data", c.test_data)]


def spec_plies(spec: CouponSpec) -> list[Ply]:
    """The engine plies, bottom-first, symmetric layups expanded, SI; each ply's angle is its fibre angle from x (ADR-0065)."""
    material = spec_material(spec).lamina
    return [Ply(material=material, angle_deg=angle, thickness_m=thickness) for angle, thickness in zip(fibre_angles(spec), spec_ply_thicknesses(spec))]
