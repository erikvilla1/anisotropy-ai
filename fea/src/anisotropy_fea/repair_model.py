"""A stepped patch repair's slice solved in CalculiX (ADR-0132): the model built from the repair's description, the solve, and
the answer read back.

    python -m anisotropy_fea.repair_model ../engine/examples/example-patch-repair.toml [--out DIR] [--criterion tsai_hill]

The slice is the one the engine describes (ADR-0131): one half of the cut along the load through the repair's middle, r from
the middle outward and z up from the laminate's bottom face, every ply and the adhesive a part of its own. CalculiX solves it
as a plane of eight-node elements (CPE8R) in the repair's elastic state under the load. This package writes the deck and reads
the result; every stiffness in the deck and every ply stress in the answer is the engine's (ADR-0001, ADR-0067).

What the model is, part by part:

- The mesh is `slice_mesh`'s grid, graded: an eighth of the bondline's thickness long beside every step's end, cut and edge,
  growing away from them; two elements through the bondline, one through each ply. Each four-node cell becomes an eight-node
  element by a node at the middle of every edge.
- Each ply is an orthotropic solid turned to its angle, the adhesive an isotropic one (`anisotropy_engine.repair.solid`).
- Across the width the slice strains as the laminate far from the repair does: a plane element allows no strain across the
  width, so every material is given an expansion of -1 in that direction and the whole slice a temperature equal to the
  laminate's far-field width strain. The strain that makes stress across the width is then that width strain everywhere.
  A strip (ADR-0131 amendment 4, flush or bonded on top) runs across the panel's whole width, so no laminate beside it holds
  it to that strain: each column of elements strains across the width as its own stack does, the plies and the adhesive
  together carrying the load with no force across the width, by laminate theory (`width_strains`, ADR-0132 amendment 3).
  Each material is then split by the width strain of its elements, each part given its own expansion, and the temperature
  is 1. Far from the repair the stack is the laminate's, so the strain there is the far field's either way.
- The middle is a plane of symmetry (no movement along r), and the laminate's bottom face is held flat (no movement along z):
  the panel does not bend, as the hand calculation assumes and as a panel on its structure nearly does.
- The load is put on the panel's end as the stress each ply has far from the repair, so the end is the laminate theory's.
- The adhesive on the cut faces of a flush repair carries nothing unless asked (`cut_faces="open"`): those elements are left
  out, a gap one bondline wide between the end of a laminate ply and the patch ply that butts against it. That is the hand
  calculation's assumption and the safe one, since a butt joint in tension is the first thing to crack. With
  `cut_faces="bonded"` they are solved as bonded, and the stress across each is reported.

What is read back, each from the mean of an element's integration points: the force along the load in the patch, the laminate
and the adhesive at every station; the adhesive's shear and peel stress along every bond, averaged through its thickness; the
stress across every cut face; and each ply's stresses in its own axes, averaged through the ply's thickness at every station,
with its strength ratio. Averages through a thickness are what settle as the mesh is refined: the stress at the corner where
a step ends has no upper bound in an elastic solution.

A bond is a flat stretch of adhesive with the patch (or the cover plies) on it and the laminate under it. The corner of
adhesive under or over a cut face joins nothing and is not read. Where a bond ends at a square corner the elastic stress has no
upper bound at the corner itself, and the mean through the thickness rises steeply within one bondline's thickness of it: read
at the last station it would keep changing as the mesh is refined. The largest shear and the largest peel stress are therefore
means over a square of adhesive, the bondline's thickness high and as long, which settle; the curves along each bond are the
means through the thickness, station by station.

Two checks are made on every solve and refuse it: the forces at every station add up to the load, and midway between the
repair and the panel's end the strain is the laminate theory's.

With `hold="everywhere"` every node is kept from moving through the thickness. That is not a repair: it is the hand
calculation's own assumption (nothing bends, nothing peels), used to check the model against the stepped lap.
"""

from __future__ import annotations

import json
import math
import sys
import tempfile
import time
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

from anisotropy_engine.failure import CRITERIA, scaled_strength_ratios
from anisotropy_engine.repair import (
    FarField, Region, Repair, RepairError, StepLap, adhesive_stiffness, far_field, lap_steps, ply_axis_stress, ply_stiffness, repair_from_dict,
    repair_lap, resin_stiffness,
)
from anisotropy_engine.repair.solid import plane_stress_stiffness
from anisotropy_engine.units import UNIT_SYSTEMS

from .bond_solver import point_gradients
from .calculix import CalculixError, parse_dat, run_calculix
from .repair_shape import MM, REFUSED, SliceMesh, read_repair_file, slice_mesh
from .wing_shape import ShapeError

MPA = 1e6
FINE_PER_BONDLINE = 8  # the elements beside an edge are this fraction of the bondline's thickness long (ADR-0132's mesh study)
ADHESIVE_LAYERS = 2
HOLDS = ("bottom", "everywhere", "ends")  # "ends": a strip gripped at its ends, free to bend (ADR-0195, `repair_grips`)
CUT_FACES = ("open", "bonded")
CHECKED_CRITERIA = ("max_stress", "tsai_hill")  # the two the slice's plies are checked by; both need only the five ply strengths
EQUILIBRIUM_TOLERANCE = 1e-4  # of the load: how far the forces at a station may be from adding up to it
BONDED_TO = ("parent", "resin")  # what a flat bondline joins the patch to: the laminate, or a pocket's resin (ADR-0199)
FAR_FIELD_TOLERANCE = 0.01  # of the far-field strain: how far the strain midway to the panel's end may be from it
MATCH_TOLERANCE = 1e-6  # of the largest product of a stiffness and a strain in a kind of part: how far CalculiX's stress may be from the engine's stiffness times CalculiX's strain
TURNED_MATCH_TOLERANCE = 1e-3  # the same for CalculiX's large-rotation solve of a gripped strip, its stress turned back by the printed movements (ADR-0195)
MOST_ELEMENTS = 40_000  # ADR-0132 amendment 2: the most a solve from the page takes, as a coupon's mesh (ADR-0086 amendment 1); about half a minute of CalculiX
REPORT = "repair-solve.json"
STOPPED = 3  # the exit status when the solver could not solve the deck; a repair that is refused ends with repair_shape.REFUSED


class SliceModelError(ValueError):
    """The repair's slice cannot be solved as stated, or its solution failed one of the model's own checks."""


@dataclass(frozen=True)
class SliceModel:
    """A repair's slice as CalculiX solves it. `nodes_m` holds the mesh's corner nodes first, in the mesh's order, then one
    node at the middle of every element edge; `elements` is (m, 8), four corners then the four edge middles, as CPE8R numbers
    them. `stiffness` is each rectangle's, in the slice's axes (Pa), in the order of the mesh's rectangles."""

    repair: Repair
    load_n_per_m: float
    mesh: SliceMesh
    nodes_m: np.ndarray
    elements: np.ndarray
    stiffness: tuple[np.ndarray, ...]
    far: FarField
    hold: str
    cut_faces: str
    deck: str
    width: np.ndarray  # each element's strain across the width (`width_strains`)

    @property
    def fine_m(self) -> float:
        return float(np.min(np.diff(self.mesh.r_lines_m)))


@dataclass(frozen=True)
class SliceResults:
    """What CalculiX returned, one row for each element: the mean of its integration points. `strain` is along the load,
    through the thickness, and the engineering shear strain between them; `stress` (Pa) is along the load, across the width,
    through the thickness, and the shear stress between the load's direction and the thickness."""

    strain: np.ndarray
    stress: np.ndarray
    seconds: float
    equations: int | None
    solver: str | None
    # A strip gripped at its ends (ADR-0195): each element's stress along the load on a cut across the slice as it was before it
    # moved, the stress turned with the element (`repair_grips.along_load`), and every node's movement (m, along r and z)
    along: np.ndarray | None = None
    displacement: np.ndarray | None = None


def _number(value: float) -> str:
    return f"{float(value):.12g}"


def _rows(values: list[int], per_line: int = 12) -> list[str]:
    return [", ".join(str(v) for v in values[k:k + per_line]) for k in range(0, len(values), per_line)]


def _eight_node(mesh: SliceMesh) -> tuple[np.ndarray, np.ndarray]:
    """The mesh's cells as eight-node elements: the corner nodes kept, one node added at the middle of every edge, shared by
    the two elements that meet there."""
    nodes = [tuple(point) for point in mesh.nodes_m]
    middle: dict[tuple[int, int], int] = {}
    elements = np.zeros((len(mesh.quads), 8), dtype=int)
    for e, quad in enumerate(mesh.quads):
        elements[e, :4] = quad
        for k in range(4):
            a, b = int(quad[k]), int(quad[(k + 1) % 4])
            key = (min(a, b), max(a, b))
            if key not in middle:
                middle[key] = len(nodes)
                nodes.append(tuple((mesh.nodes_m[a] + mesh.nodes_m[b]) / 2))
            elements[e, 4 + k] = middle[key]
    return np.array(nodes), elements


def is_cut_face(repair: Repair, part: Region) -> bool:
    """An adhesive rectangle up a cut face, one bondline wide, not along the slice (a ledge, the floor, under the cover
    plies or under an external patch); or a pocket's resin against its cut face, as wide (ADR-0199)."""
    return part.kind in ("adhesive", "resin") and part.r1 - part.r0 <= repair.adhesive.thickness_m * (1 + 1e-6)


def _without_cut_faces(repair: Repair, mesh: SliceMesh) -> SliceMesh:
    """The mesh less the elements of the adhesive on the cut faces (and of a pocket's resin against its cut face), and less
    the nodes only they used."""
    keep = np.array([not is_cut_face(repair, mesh.regions[index]) for index in mesh.region])
    quads = mesh.quads[keep]
    used = np.unique(quads)
    renumber = np.full(len(mesh.nodes_m), -1)
    renumber[used] = np.arange(len(used))
    return SliceMesh(nodes_m=mesh.nodes_m[used], quads=renumber[quads], region=mesh.region[keep], regions=mesh.regions, cell=mesh.cell[keep],
                     r_lines_m=mesh.r_lines_m, z_lines_m=mesh.z_lines_m)


def region_stiffness(repair: Repair, part: Region) -> np.ndarray:
    """A rectangle's stiffness in the slice's axes, Pa: the adhesive's, a pocket's resin's (ADR-0199), or its ply's material
    turned to the ply's angle (a cover ply is of the patch's material unless the repair gives the cover plies one of their
    own, ADR-0131 amendment 3)."""
    if part.kind == "adhesive":
        return adhesive_stiffness(repair.adhesive)
    if part.kind == "resin":
        return resin_stiffness(repair.pocket)
    return ply_stiffness(repair.material(part.kind), part.angle_deg)


def material_groups(mesh: SliceMesh, stiffness: tuple[np.ndarray, ...]) -> list[tuple[int, list[int], np.ndarray]]:
    """The model's materials: the rectangles that share one stiffness share one. Each is its number, its rectangles and its
    elements; a material none of whose elements is in the mesh is left out and its number is not used."""
    groups: dict[bytes, list[int]] = {}
    for index, matrix in enumerate(stiffness):
        groups.setdefault(np.round(matrix / MPA, 6).tobytes(), []).append(index)
    found = []
    for number, members in enumerate(groups.values(), 1):
        inside = np.flatnonzero(np.isin(mesh.region, members))
        if inside.size:
            found.append((number, members, inside))
    return found


def width_strains(repair: Repair, mesh: SliceMesh, stiffness: tuple[np.ndarray, ...], far: FarField, load_n_per_m: float) -> np.ndarray:
    """Each element's strain across the width under the load per unit width (ADR-0132 amendment 3). A round repair sits in a
    wide panel that holds it to the laminate's far-field width strain, everywhere. A strip (ADR-0131 amendment 4) runs across
    the panel's whole width, with nothing beside it to hold it: each column of elements, a station of the slice, strains
    across the width as its own stack does. With a_ij the sums of each element's reduced stiffness (free through the
    thickness, as `plane_stress_stiffness` gives it) times its height, and N the load the station carries,

        strain_x = N / (a_11 - a_12^2 / a_22)        strain_width = -(a_12 / a_22) strain_x

    which is `far_field`'s own rule for the laminate's plies, so a station of laminate alone has the far field's strain. Its
    plies are held to one width strain, as a laminate's are: each ply free on its own (plane stress) would let a 45 degree ply
    contract past a 0 degree one beside it and make the laminate softer than laminate theory."""
    width = np.full(len(mesh.quads), float(far.strain_width))
    if repair.patch_shape != "strip":
        return width
    heights = np.diff(mesh.z_lines_m)[mesh.cell[:, 1]]
    reduced = [plane_stress_stiffness(matrix) for matrix in stiffness]
    stacks: dict[tuple, float] = {}
    for column in np.unique(mesh.cell[:, 0]):
        inside = np.flatnonzero(mesh.cell[:, 0] == column)
        stack = tuple(zip(mesh.cell[inside, 1].tolist(), mesh.region[inside].tolist()))
        if stack not in stacks:
            a11, a12, a22 = (math.fsum(float(reduced[region][i, j]) * float(heights[e]) for e, region in zip(inside, mesh.region[inside]))
                             for i, j in ((0, 0), (0, 1), (1, 1)))
            strain = -a12 / a22 * float(load_n_per_m) / (a11 - a12**2 / a22)
            stacks[stack] = float(far.strain_width) if math.isclose(strain, far.strain_width, rel_tol=1e-9, abs_tol=0.0) else strain
        width[inside] = stacks[stack]
    return width


def across(repair: Repair) -> str:
    """How a report names the condition across the width (ADR-0132 amendment 3): "far_field", the laminate's far-field width
    strain everywhere, or "free", each station of a strip its own stack's."""
    return "free" if repair.patch_shape == "strip" else "far_field"


def width_groups(mesh: SliceMesh, stiffness: tuple[np.ndarray, ...], width: np.ndarray) -> list[tuple[int, list[int], np.ndarray, float]]:
    """The model's materials, each split by the width strain of its elements: its number, its rectangles, its elements and
    their width strain. A material whose elements share one width strain (every one of a round repair's) keeps its number
    from `material_groups`; one split in k parts is numbered 100 times that number plus 1 to k."""
    found = []
    for number, members, inside in material_groups(mesh, stiffness):
        values = list(dict.fromkeys(width[inside].tolist()))
        for k, value in enumerate(values, 1):
            found.append((number if len(values) == 1 else 100 * number + k, members, inside[width[inside] == value], float(value)))
    return found


def width_load(far: FarField, width: np.ndarray) -> tuple[float, dict[float, str]]:
    """How a deck puts the width strain on: one temperature for the whole slice and, for each width strain, the expansion
    across the width that times the temperature makes it. With one width strain everywhere (a round repair) the temperature
    is the far field's strain and every expansion -1, as before ADR-0132 amendment 3; otherwise the temperature is 1."""
    values = dict.fromkeys(np.asarray(width, dtype=float).tolist())
    if len(values) == 1 and next(iter(values)) == far.strain_width:
        return float(far.strain_width), {value: "-1." for value in values}
    return 1.0, {value: _number(-value) for value in values}


def held_nodes(nodes: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The nodes on the middle of the repair (r = 0) and those on the laminate's bottom face (z = 0)."""
    close = 1e-9 * float(nodes[:, 0].max())
    return np.flatnonzero(nodes[:, 0] < close), np.flatnonzero(nodes[:, 1] < close)


def grip_nodes(nodes: np.ndarray) -> np.ndarray:
    """The nodes on the panel's end (the largest r), bottom first: where a strip gripped at its ends meets its grip (ADR-0195)."""
    along = nodes[:, 0]
    found = np.flatnonzero(along > float(along.max()) * (1 - 1e-9))
    return found[np.argsort(nodes[found, 1], kind="stable")]


def gauge_row(nodes: np.ndarray, elements: np.ndarray, kinds: np.ndarray, length_m: float, face: str) -> np.ndarray:
    """A gauge centred on the repair (ADR-0196): the row that, times every node's two movements (along r, then z), is how far the
    gauge's two ends move apart. The middle is a plane of symmetry, so that is twice the movement along the load at half the
    gauge's length from it, on the face: the laminate's bottom ("back"), or the highest solid that is not adhesive there
    ("front"), read on that element's edge by its three nodes' quadratic shapes."""
    r = length_m / 2
    start, end = nodes[elements[:, 0], 0], nodes[elements[:, 1], 0]
    close = 1e-9 * float(nodes[:, 0].max())
    inside = (start <= r + close) & (end >= r - close) & (kinds != "adhesive")
    if face == "back":
        inside &= nodes[elements[:, 0], 1] < 1e-9 * float(nodes[:, 1].max())
    if not inside.any():
        raise SliceModelError(f"No solid of the slice lies at the gauge's end, {r:g} m from the repair's middle, on its {face} face")
    if face == "back":
        element = int(np.flatnonzero(inside)[0])
        edge = elements[element, [0, 4, 1]]
    else:
        element = int(np.argmax(np.where(inside, nodes[elements[:, 3], 1], -np.inf)))
        edge = elements[element, [3, 6, 2]]
    xi = 2 * (r - start[element]) / (end[element] - start[element]) - 1
    row = np.zeros(2 * len(nodes))
    np.add.at(row, 2 * edge, 2 * np.array([xi * (xi - 1) / 2, 1 - xi**2, xi * (xi + 1) / 2]))
    return row


def strip_width(repair: Repair, units: str) -> dict:
    """A strip's width in a unit system's length, for a page to give a load per unit width as the force on the whole strip, as a
    test machine reads it (ADR-0196); nothing for a round repair, whose panel's width is not where the load is read."""
    return {"strip_width": repair.panel_width_m / UNIT_SYSTEMS[units]["length"][0]} if repair.patch_shape == "strip" and repair.panel_width_m is not None else {}


def element_kinds(mesh: SliceMesh) -> np.ndarray:
    """The kind of part ("parent", "patch", "cover", "adhesive" or "resin") of every element of the mesh."""
    return np.array([part.kind for part in mesh.regions])[mesh.region]


def end_pressures(mesh: SliceMesh, far: FarField) -> list[tuple[int, float]]:
    """The load: for every element on the panel's end, the pressure (Pa) on its edge at the larger r, which is face 2 of the
    element. A pressure pushes into an element, so a ply in tension has a negative one. Refused when the repair reaches the
    end of the panel."""
    last = int(mesh.cell[:, 0].max())
    loads = []
    for e in np.flatnonzero(mesh.cell[:, 0] == last):
        part = mesh.regions[mesh.region[e]]
        if part.kind != "parent":
            raise SliceModelError("The panel's end must be laminate only: the repair reaches the end of the panel")
        loads.append((int(e), -float(far.ply_stress_x[part.ply - 1])))
    return loads


def _deck(repair: Repair, mesh: SliceMesh, nodes: np.ndarray, elements: np.ndarray, stiffness: tuple[np.ndarray, ...], far: FarField,
          hold: str, load_n_per_m: float, width: np.ndarray) -> str:
    """The CalculiX deck, in mm, N and MPa. CalculiX's x is the load's direction, its y the thickness and its z the width, so a
    stiffness's rows are renamed on the way: of the slice's (x, width, thickness), CalculiX's 1 is x, 2 the thickness and 3
    the width. Only the nine constants of *ELASTIC, TYPE=ORTHO are written: the terms that tie a turned ply's shear across the
    width to its stretching make no stress in the plane of a slice that neither shears nor moves across its width, and the
    engine puts them back when it works out the ply's own stresses."""
    temperature, expansion = width_load(far, width)
    across = (f"the far-field width strain {_number(far.strain_width)} is put on as a temperature" if temperature == far.strain_width else
              "each station's own width strain is put on as its parts' expansion, the temperature 1 (a strip, ADR-0132 amendment 3)")
    out = ["** A stepped patch repair's slice (ADR-0132), written by anisotropy_fea.repair_model. Units: mm, N, MPa.",
           f"** Load {_number(load_n_per_m / 1e3)} N/mm of width; {across}."]
    if hold == "ends":
        out += ["** The strip is gripped at its ends and free to bend between them (ADR-0195): the end of the slice is the grip's edge,",
                "** held straight and square, and the step follows the strip as it turns (NLGEOM). Its answer is our own solve's twin."]
    out += ["*NODE, NSET=NALL"]
    out += [f"{k + 1}, {_number(r / MM)}, {_number(z / MM)}" for k, (r, z) in enumerate(nodes)]
    for number, members, inside, strain in width_groups(mesh, stiffness, width):
        c = stiffness[members[0]] / MPA  # rows and columns: xx, yy (width), zz (thickness), yz, xz, xy
        out.append(f"** Material {number}: {', '.join(mesh.regions[index].name for index in members)}")
        out.append(f"*ELEMENT, TYPE=CPE8R, ELSET=M{number}")
        out += [", ".join(str(v) for v in [e + 1, *(elements[e] + 1)]) for e in inside]
        out += [f"*MATERIAL, NAME=MAT{number}", "*ELASTIC, TYPE=ORTHO",
                # D1111, D1122, D2222, D1133, D2233, D3333, D1212, D1313, then D2323 on the next line
                ", ".join(_number(v) for v in (c[0, 0], c[0, 2], c[2, 2], c[0, 1], c[2, 1], c[1, 1], c[4, 4], c[5, 5])), _number(c[3, 3]),
                "*EXPANSION, TYPE=ORTHO, ZERO=0.", f"0., 0., {expansion[strain]}",
                f"*SOLID SECTION, ELSET=M{number}, MATERIAL=MAT{number}", "1."]
    out.append("*ELSET, ELSET=EALL, GENERATE")
    out.append(f"1, {len(elements)}, 1")
    middle, bottom = held_nodes(nodes)
    out.append("*NSET, NSET=MIDDLE")
    out += _rows([k + 1 for k in middle])
    if hold == "ends":
        return "\n".join(out + _gripped_steps(nodes, load_n_per_m, temperature)) + "\n"
    out.append("*NSET, NSET=BOTTOM")
    out += _rows([k + 1 for k in bottom])
    out += ["*BOUNDARY", "MIDDLE, 1, 1, 0.", f"{'NALL' if hold == 'everywhere' else 'BOTTOM'}, 2, 2, 0.",
            "*INITIAL CONDITIONS, TYPE=TEMPERATURE", "NALL, 0.",
            "*STEP", "*STATIC", "*TEMPERATURE", f"NALL, {_number(temperature)}",
            "** The load: each ply's far-field stress on the panel's end (face 2 of an element is its edge at the larger r).", "*DLOAD"]
    out += [f"{e + 1}, P2, {_number(pressure / MPA)}" for e, pressure in end_pressures(mesh, far)]
    out += ["*EL PRINT, ELSET=EALL", "S, E", "*END STEP"]
    return "\n".join(out) + "\n"


def _gripped_steps(nodes: np.ndarray, load_n_per_m: float, temperature: float) -> list[str]:
    """The end of a gripped strip's deck (ADR-0195): the grip's edge held from moving through the thickness, its nodes tied to
    move along the load as its first one does, the load one force on that node, and the step solved following the strip as
    it turns. The movements are printed with the stresses and strains: a large-rotation solve prints the stress in the
    turned element (Cauchy's), which is turned back to the slice's own axes by them."""
    grip = grip_nodes(nodes)
    out = ["*NSET, NSET=GRIP", *_rows([k + 1 for k in grip]),
           "*BOUNDARY", "MIDDLE, 1, 1, 0.", "GRIP, 2, 2, 0.",
           "** The grip holds the end straight: each of its nodes moves along the load as its first node does.", "*EQUATION"]
    for k in grip[1:]:
        out += ["2", f"{k + 1}, 1, 1., {grip[0] + 1}, 1, -1."]
    out += ["*INITIAL CONDITIONS, TYPE=TEMPERATURE", "NALL, 0.",
            "*STEP, NLGEOM, INC=1000", "*STATIC", "0.1, 1.", "*TEMPERATURE", f"NALL, {_number(temperature)}",
            "** The load: one force on the grip, the load per unit width on a slice 1 mm wide.", "*CLOAD",
            f"{grip[0] + 1}, 1, {_number(load_n_per_m / 1e3)}",
            "*NODE PRINT, NSET=NALL, FREQUENCY=1000", "U", "*EL PRINT, ELSET=EALL, FREQUENCY=1000", "S, E", "*END STEP"]
    return out


def _too_many(elements: int, most: int, at_least: bool = False) -> SliceModelError:
    """The refusal of a slice larger than a solve takes, with what makes it large (ADR-0132 amendment 2)."""
    return SliceModelError(f"The slice would have {'more than ' if at_least else ''}{elements:,} elements, and a solve takes at most {most:,}. Its "
                           "elements are an eighth of a step long over half the panel's length: lengthen the steps or shorten the panel")


def build_slice_model(repair: Repair, load_n_per_m: float, *, element_size_m: float | None = None, fine_m: float | None = None,
                      hold: str | None = None, cut_faces: str = "open", most_elements: int | None = None) -> SliceModel:
    """The model of a repair's slice under a load per unit width (N/m, tension positive). `element_size_m` is the longest
    element along the slice (an eighth of the step length unless said) and `fine_m` the length of the elements beside every
    edge (an eighth of the bondline's thickness unless said). The adhesive on the cut faces carries nothing (`cut_faces =
    "open"`) or is bonded. Refused when the repair lacks what a solve needs: the adhesive's Poisson's ratio, a material's
    constants through the thickness, a load. With `most_elements`, refused too when the slice has more elements than that, a
    slice far larger before it is meshed: a solve passes the limit, a file written for another program does not.

    `hold` is the repair's own unless said: "ends" for a strip gripped at its ends (the description's `panel_held`, ADR-0195),
    "bottom" for a panel held flat. "everywhere" is the stepped lap's own assumption, a check of a panel held flat."""
    own = "ends" if repair.panel_held == "ends" else "bottom"
    hold = own if hold is None else hold
    if hold not in HOLDS:
        raise SliceModelError(f"hold must be one of {', '.join(HOLDS)}, got {hold!r}")
    if (hold == "ends") != (own == "ends"):
        raise SliceModelError("A strip gripped at its ends is solved gripped, and a panel held flat is solved held: the hold must be the repair's own")
    if hold == "ends" and isinstance(load_n_per_m, (int, float)) and not isinstance(load_n_per_m, bool) and load_n_per_m < 0:
        raise SliceModelError("A strip gripped at its ends is solved pulled, not pressed: pressed between its grips it may buckle, which this "
                              "model does not follow (ADR-0195)")
    if cut_faces not in CUT_FACES:
        raise SliceModelError(f"cut_faces must be one of {', '.join(CUT_FACES)}, got {cut_faces!r}")
    if isinstance(load_n_per_m, bool) or not isinstance(load_n_per_m, (int, float)) or not math.isfinite(load_n_per_m) or load_n_per_m == 0:
        raise SliceModelError("The solve of the slice needs a load: a finite number that is not zero")
    try:
        far = far_field(repair, float(load_n_per_m))
        if fine_m is None:
            fine_m = repair.adhesive.thickness_m / FINE_PER_BONDLINE
        if most_elements is not None:  # no element along the slice is longer than the element size, so it has at least this many columns
            longest = repair.step_length_m / 8 if element_size_m is None else element_size_m
            columns = repair.panel_length_m / 2 / longest if isinstance(longest, (int, float)) and longest > 0 else 0
            if columns > most_elements:
                raise _too_many(math.floor(columns), most_elements, at_least=True)
        mesh = slice_mesh(repair, element_size_m, fine_m=fine_m, adhesive_layers=ADHESIVE_LAYERS)
        if cut_faces == "open":
            mesh = _without_cut_faces(repair, mesh)
        if most_elements is not None and len(mesh.quads) > most_elements:
            raise _too_many(len(mesh.quads), most_elements)
        stiffness = tuple(region_stiffness(repair, part) for part in mesh.regions)
    except (RepairError, ShapeError) as error:
        raise SliceModelError(str(error)) from error
    nodes, elements = _eight_node(mesh)
    width = width_strains(repair, mesh, stiffness, far, float(load_n_per_m))
    deck = _deck(repair, mesh, nodes, elements, stiffness, far, hold, float(load_n_per_m), width)
    return SliceModel(repair, float(load_n_per_m), mesh, nodes, elements, stiffness, far, hold, cut_faces, deck, width)


def read_results(model: SliceModel, dat_text: str, seconds: float = 0.0, equations: int | None = None, solver: str | None = None) -> SliceResults:
    """The element means of the stresses and strains CalculiX printed, in SI. CalculiX prints every integration point of every
    element, in its own order and its own axes (x the load, y the thickness, z the width), and a shear strain as half the
    engineering one. Refused when a row is missing, or when CalculiX's stress is not the engine's stiffness times CalculiX's
    strain: that would mean the deck's materials are not the ones the answer is worked out with."""
    dat = parse_dat(dat_text)
    count = len(model.elements)

    def points(block) -> np.ndarray:
        labels = block.ids[:, 0]
        order = np.lexsort((block.ids[:, 1], labels))
        found, extra = divmod(len(labels), count)
        if extra or found < 1 or not np.array_equal(labels[order].reshape(count, found)[:, 0], np.arange(1, count + 1)):
            raise SliceModelError("CalculiX did not print every element's integration points")
        return block.values[order].reshape(count, found, -1)

    if model.hold == "ends":
        return _turned_results(model, dat, points(dat.stresses("EALL")) * MPA, points(dat.strains("EALL")), float(seconds), equations, solver)
    printed_stress, printed_strain = points(dat.stresses("EALL")).mean(axis=1) * MPA, points(dat.strains("EALL")).mean(axis=1)  # xx, yy, zz, xy, xz, yz
    strain = np.column_stack([printed_strain[:, 0], printed_strain[:, 1], 2 * printed_strain[:, 3]])
    stress = np.column_stack([printed_stress[:, 0], printed_stress[:, 2], printed_stress[:, 1], printed_stress[:, 3]])
    return matched_results(model, strain, stress, float(seconds), equations, solver)


def _turned_results(model: SliceModel, dat, stress: np.ndarray, strain: np.ndarray, seconds: float, equations: int | None,
                    solver: str | None) -> SliceResults:
    """A gripped strip's large-rotation solve read back in the slice's own axes (ADR-0195). CalculiX prints, at the end of the
    step, the stress in the turned element (Cauchy's, sigma) and the Lagrange strain E. With F = I + the gradient of the
    printed movements at each integration point and J its determinant, the stress in the element's axes before it turned
    is S = J F^-1 sigma F^-T (the second Piola-Kirchhoff stress), which a solid answers by S = C E; the stress along the
    load on a cut across the slice as it was is the first row of F S. Across the width nothing turns (F33 = 1). CalculiX
    numbers a CPE8R's eight points with the first axis fastest, then the second, then across the width; the two across the
    width are alike and are averaged."""
    block = dat.displacements("NALL")
    if abs(block.time - 1.0) > 1e-6:
        raise SliceModelError(f"CalculiX's large-rotation solve stopped at {block.time:.3g} of the load")
    order = np.argsort(block.ids[:, 0], kind="stable")
    if not np.array_equal(block.ids[order, 0], np.arange(1, len(model.nodes_m) + 1)):
        raise SliceModelError("CalculiX did not print every node's movement")
    moved = block.values[order][:, :2] * MM
    if stress.shape[1] != 8 or strain.shape[1] != 8:
        raise SliceModelError("CalculiX did not print a gripped strip's eight integration points of every element")
    # our points run first axis outer, second inner: (-,-), (-,+), (+,-), (+,+); CalculiX's first axis fastest
    printed = {0: (0, 4), 1: (2, 6), 2: (1, 5), 3: (3, 7)}
    turned, green, along = [], [], []
    for k, gradient in enumerate(point_gradients(model.nodes_m, model.elements, moved.ravel())):
        sigma = stress[:, list(printed[k])].mean(axis=1)  # xx, yy (thickness), zz (width), xy, xz, yz
        lagrange = strain[:, list(printed[k])].mean(axis=1)
        f = np.eye(2) + gradient
        j = np.linalg.det(f)
        inverse = np.linalg.inv(f)
        cauchy = np.empty((len(f), 2, 2))
        cauchy[:, 0, 0], cauchy[:, 1, 1], cauchy[:, 0, 1] = sigma[:, 0], sigma[:, 1], sigma[:, 3]
        cauchy[:, 1, 0] = cauchy[:, 0, 1]
        second = j[:, None, None] * np.einsum("eij,ejk,elk->eil", inverse, cauchy, inverse)
        turned.append(np.column_stack([second[:, 0, 0], j * sigma[:, 2], second[:, 1, 1], second[:, 0, 1]]))
        green.append(np.column_stack([lagrange[:, 0], lagrange[:, 1], 2 * lagrange[:, 3]]))
        along.append(f[:, 0, 0] * second[:, 0, 0] + f[:, 0, 1] * second[:, 1, 0])
    results = matched_results(model, np.mean(green, axis=0), np.mean(turned, axis=0), seconds, equations, solver,
                              tolerance=TURNED_MATCH_TOLERANCE)
    return replace(results, along=np.mean(along, axis=0), displacement=moved)


def matched_results(model: SliceModel, strain: np.ndarray, stress: np.ndarray, seconds: float = 0.0, equations: int | None = None,
                    solver: str | None = None, *, tolerance: float = MATCH_TOLERANCE, program: str = "CalculiX") -> SliceResults:
    """A program's element means as the slice's results, refused when its stress is not the engine's stiffness times its own
    strain within `tolerance`. `strain` and `stress` are in SI, one row for each element, as `SliceResults` holds them.

    Each kind of part (the laminate, the patch, the cover plies, the adhesive) is measured against its own largest product of
    a stiffness and a strain, the terms a stress is the sum of, not all of them against the model's largest stress (ADR-0132
    amendment 2). For a ply the two are alike. In an adhesive that is nearly incompressible the terms are hundreds of times
    the stress they add up to, so the last digit a program prints of a strain moves the stress by more than the tolerance;
    measured against the largest stress, a right solve of such an adhesive was refused."""
    if strain.shape != (len(model.elements), 3) or stress.shape != (len(model.elements), 4) or not (np.isfinite(strain).all() and np.isfinite(stress).all()):
        raise SliceModelError(f"{program} did not give every element's three strains and four stresses")
    gap = np.abs(_stress_in_slice_axes(model, strain)[:, [0, 1, 2, 4]] - stress)
    terms = _stress_in_slice_axes(model, strain, absolute=True)[:, [0, 1, 2, 4]]
    kinds = np.array([part.kind for part in model.mesh.regions])[model.mesh.region]
    off = 0.0
    for kind in sorted(set(kinds)):
        largest_gap, largest_term = float(np.max(gap[kinds == kind])), float(np.max(terms[kinds == kind]))
        off = max(off, largest_gap / largest_term if largest_term > 0 else (0.0 if largest_gap == 0 else math.inf))
    if not off < tolerance:
        raise SliceModelError(f"{program}'s stresses are not the engine's stiffness times its strains (off by {off:.2e} of the largest term)")
    return SliceResults(strain, stress, float(seconds), equations, solver)


def _strain_in_slice_axes(model: SliceModel, strain: np.ndarray) -> np.ndarray:
    """The six strains of every element in the slice's axes (xx, yy, zz, yz, xz, xy) from the three the plane has: the width
    strain is the model's (the laminate's far-field one, or a strip's station's own), and the slice neither shears in the
    laminate's plane nor across its width."""
    full = np.zeros((len(strain), 6))
    full[:, 0], full[:, 1], full[:, 2], full[:, 4] = strain[:, 0], model.width, strain[:, 1], strain[:, 2]
    return full


def _stress_in_slice_axes(model: SliceModel, strain: np.ndarray, absolute: bool = False) -> np.ndarray:
    """Every element's six stresses in the slice's axes (Pa), by the engine's stiffness of its rectangle. With `absolute`, the
    sum of the sizes of the terms each stress adds up, which is what rounding a strain is measured against."""
    full = _strain_in_slice_axes(model, strain)
    stress = np.zeros_like(full)
    for index, matrix in enumerate(model.stiffness):
        rows = model.mesh.region == index
        stress[rows] = np.abs(full[rows]) @ np.abs(matrix).T if absolute else full[rows] @ matrix.T
    return stress


def run_slice_model(model: SliceModel, workdir: Path | str | None = None, ccx: str | None = None, threads: int = 1,
                    timeout_s: float = 600.0) -> SliceResults:
    """Solve the deck with CalculiX and read the result. With `workdir` the deck and CalculiX's files are kept there."""
    owned = workdir is None
    folder = Path(tempfile.mkdtemp(prefix="repair-slice-")) if owned else Path(workdir)
    folder.mkdir(parents=True, exist_ok=True)
    try:
        deck = folder / "repair-slice.inp"
        deck.write_text(model.deck, encoding="utf-8", newline="\n")
        try:
            result = run_calculix(deck, ccx=ccx, threads=threads, timeout_s=timeout_s)
        except CalculixError as error:
            raise SliceModelError(str(error)) from error
        equations, lines = None, result.stdout.splitlines()
        for k, line in enumerate(lines[:-1]):
            if line.strip() == "number of equations":
                equations = int(lines[k + 1].strip())
                break
        return read_results(model, result.dat_text, result.elapsed_s, equations, result.version)
    finally:
        if owned:
            import shutil

            shutil.rmtree(folder, ignore_errors=True)


@dataclass(frozen=True)
class BondLine:
    """One bond, a flat stretch of adhesive with the patch on it and the laminate under it: where its stations are (m from
    the middle), and there the adhesive's shear stress (positive when it passes tension into the patch) and its peel stress
    (positive when it pulls the patch off), each the mean through the bondline's thickness, Pa. `edges_m` are the ends of
    the stations' columns, one more than the stations."""

    name: str
    step: int | None
    r_m: np.ndarray
    shear_pa: np.ndarray
    peel_pa: np.ndarray
    edges_m: np.ndarray

    def largest_mean(self, values: np.ndarray, length_m: float, size=np.abs) -> tuple[float, float]:
        """The mean of `values` (one per station, constant over its column) over a stretch `length_m` long, where `size` of
        that mean is largest along the bond: the mean, and the middle of the stretch. A bond shorter than the length is
        taken whole. The mean over a moving stretch changes at a constant rate between the positions where one of its ends
        meets a column's end, so the largest is at one of those positions."""
        edges = np.asarray(self.edges_m, dtype=float)
        length = min(float(length_m), float(edges[-1] - edges[0]))
        integral = np.concatenate([[0.0], np.cumsum(np.asarray(values, dtype=float) * np.diff(edges))])
        starts = np.unique(np.clip(np.concatenate([edges, edges - length]), edges[0], edges[-1] - length))
        means = (np.interp(starts + length, edges, integral) - np.interp(starts, edges, integral)) / length
        k = int(np.argmax(size(means)))
        return float(means[k]), float(starts[k] + length / 2)


@dataclass(frozen=True)
class CutFace:
    """The adhesive on one cut face, or a pocket's resin against its cut face (ADR-0199): the mean stress across it (along
    the load, tension positive) and the mean shear stress along it, Pa."""

    name: str
    step: int | None
    normal_pa: float
    shear_pa: float


@dataclass(frozen=True)
class Peak:
    """A largest stress along the bondline: the mean over a square of adhesive, the bondline's thickness high and as long
    (Pa), where the square's middle is (m from the middle of the repair) and on which bond."""

    value_pa: float
    r_m: float
    name: str


@dataclass(frozen=True)
class Boundary:
    """One boundary of the repair's lap: where it is, and the force per unit width (N/m) the patch, the laminate and the
    adhesive carry across that station by the model, with the patch's force by the hand calculation; and a pocket's resin's
    (ADR-0199), when the repair has one."""

    name: str
    r_m: float
    patch: float
    laminate: float
    adhesive: float
    hand_patch: float
    resin: float | None = None


@dataclass(frozen=True)
class PlyAlong:
    """A ply at every station it has, each the mean through its thickness: `column` is its first station, `load_pa` its
    stress along the load, `stress_pa` its stress along its fibres (Pa), and `ratio` its strength ratio by the slice's criterion, None when its material has no
    strengths. The least of `ratio` is the ply's own (`PlyCheck.ratio`)."""

    column: int
    load_pa: np.ndarray
    stress_pa: np.ndarray
    ratio: np.ndarray | None


@dataclass(frozen=True)
class PlyCheck:
    """One ply's weakest station: its strength ratio there (the factor on the load at which the ply reaches a strength), the
    mode, where, and the ply's stresses in its own axes there (sigma1, sigma2, tau12, Pa). `ratio` is None for a ply whose
    material has no strengths. `along` is the ply at every station it has (ADR-0132 amendment 4)."""

    name: str
    kind: str
    angle_deg: float
    ratio: float | None
    mode: str | None
    r_m: float | None
    stress_pa: tuple[float, float, float] | None
    along: PlyAlong | None = None


@dataclass(frozen=True)
class SliceAnswer:
    """The solved slice. Forces are per unit width (N/m) at `stations_m`, the middle of every column of elements."""

    model: SliceModel
    results: SliceResults
    criterion: str
    stations_m: np.ndarray
    patch_force: np.ndarray  # the patch's plies and the cover plies
    laminate_force: np.ndarray
    adhesive_force: np.ndarray
    equilibrium_error: float  # the largest gap between the forces' sum (the resin's too) and the load, as a fraction of the load
    far_field_error: float  # the largest gap between a ply's strain midway to the panel's end and the far-field strain, as a fraction of it
    bond: tuple[BondLine, ...]
    cut_faces: tuple[CutFace, ...]
    peak_shear: Peak
    peak_peel: Peak
    boundaries: tuple[Boundary, ...]
    lap: StepLap
    plies: tuple[PlyCheck, ...]
    # A strip gripped at its ends (ADR-0195) is stiffened by its own pull, so its stresses do not grow in proportion to the
    # load: the three loads below are then each found by solving again (`repair_grips.gripped_limits`), "adhesive", "peel"
    # and "ply" with the name of the first ply under "ply_name". None: the stresses scale with the load.
    found_limits: dict | None = None
    # A gripped strip's gauge (ADR-0196), in SI: its "length" and "face", its "strain" under the model's load, and the chord
    # "modulus" between the strains "from" and "to", the load over the laminate's "thickness", with the two "loads" it is found at.
    gauge: dict | None = None
    resin_force: np.ndarray | None = None  # a pocket's resin (ADR-0199); None when the deepest step holds patch plies

    @property
    def elastic_limit_load(self) -> float | None:
        """The load per unit width (N/m) at which the largest shear stress along the bondline reaches the adhesive's shear
        strength; None when the adhesive has none. Not the repair's strength: the adhesive yields before it fails."""
        if self.found_limits is not None:
            return self.found_limits["adhesive"]
        strength = self.model.repair.adhesive.shear_strength_pa
        return None if strength is None else abs(self.model.load_n_per_m) * strength / abs(self.peak_shear.value_pa)

    @property
    def peel_limit_load(self) -> float | None:
        """The load per unit width (N/m) at which the largest peel stress along the bondline reaches the bond's peel
        strength; None when the adhesive states none, or when nothing along the bondline is pulled apart."""
        if self.found_limits is not None:
            return self.found_limits["peel"]
        strength = self.model.repair.adhesive.peel_strength_pa
        if strength is None or self.peak_peel.value_pa <= 0:
            return None
        return abs(self.model.load_n_per_m) * strength / self.peak_peel.value_pa

    @property
    def first_ply(self) -> PlyCheck | None:
        """The ply that reaches a strength first, among the plies whose material has strengths. Its ratio and station are the
        ones under the load solved."""
        checked = [ply for ply in self.plies if ply.ratio is not None]
        if self.found_limits is not None and self.found_limits.get("ply_name") is not None:
            return next(ply for ply in checked if ply.name == self.found_limits["ply_name"])
        return min(checked, key=lambda ply: ply.ratio) if checked else None

    @property
    def first_ply_load(self) -> float | None:
        if self.found_limits is not None:
            return self.found_limits["ply"]
        first = self.first_ply
        return None if first is None else abs(self.model.load_n_per_m) * first.ratio

    @property
    def deflection_m(self) -> float | None:
        """A gripped strip's movement through the thickness at the repair's middle, on the laminate's bottom face (m, positive
        towards the patch's side); None for a panel held flat."""
        if self.model.hold != "ends" or self.results.displacement is None:
            return None
        middle = held_nodes(self.model.nodes_m)[0]
        return float(self.results.displacement[middle[np.argmin(self.model.nodes_m[middle, 1])], 1])

    @property
    def first(self) -> tuple[str, float] | None:
        """What reaches its limit first as the load grows, and at what load per unit width (N/m): "adhesive" (its shear
        stress at its elastic limit), "peel" (the bondline's peel stress at the peel strength) or "ply" (the first ply at a
        strength). None when none of the three has a strength to reach."""
        limits = [(name, load) for name, load in (("adhesive", self.elastic_limit_load), ("peel", self.peel_limit_load),
                                                  ("ply", self.first_ply_load)) if load is not None]
        return min(limits, key=lambda limit: limit[1]) if limits else None


def laminate_strain(model: SliceModel, results: SliceResults, rows: np.ndarray) -> np.ndarray:
    """The strain along the load a laminate has at the given elements of one station, far from the repair: the far field's
    for a panel held flat. A gripped strip bends (ADR-0195), so there it is a stretch and a curvature, the straight line
    through the thickness that fits the elements' strains best, each weighed by its height: a section that stays plane, as
    laminate theory's does."""
    if model.hold != "ends":
        return np.full(int(np.count_nonzero(rows)), float(model.far.strain_x))
    layer = model.mesh.cell[rows, 1]
    middle = (model.mesh.z_lines_m[layer] + model.mesh.z_lines_m[layer + 1]) / 2
    weight = np.sqrt(np.diff(model.mesh.z_lines_m)[layer])
    line = np.linalg.lstsq(np.column_stack([np.ones_like(middle), middle]) * weight[:, None], results.strain[rows, 0] * weight, rcond=None)[0]
    return line[0] + line[1] * middle


def slice_answer(model: SliceModel, results: SliceResults, criterion: str = "max_stress", *,
                 equilibrium_tolerance: float = EQUILIBRIUM_TOLERANCE) -> SliceAnswer:
    """Read the solved slice: the forces at every station, the bondline's stresses, the lap's boundaries beside the hand
    calculation, and every ply's weakest station by `criterion` ("max_stress" or "tsai_hill"). Refused when the forces do not
    add up to the load or the far field is not the laminate theory's. `equilibrium_tolerance` is wider only for results a
    program printed to a few figures (`repair_files`)."""
    if criterion not in CHECKED_CRITERIA or criterion not in CRITERIA:
        raise SliceModelError(f"The plies of a slice are checked by one of {', '.join(CHECKED_CRITERIA)}, got {criterion!r}")
    repair, mesh, load = model.repair, model.mesh, model.load_n_per_m
    column, layer = mesh.cell[:, 0], mesh.cell[:, 1]
    columns = len(mesh.r_lines_m) - 1
    stations = (mesh.r_lines_m[:-1] + mesh.r_lines_m[1:]) / 2
    height = np.diff(mesh.z_lines_m)[layer]
    kinds = np.array([part.kind for part in mesh.regions])[mesh.region]

    along = results.stress[:, 0] if results.along is None else results.along  # a gripped strip's turns with it (ADR-0195)

    def force(*names: str) -> np.ndarray:
        rows = np.isin(kinds, names)
        return np.bincount(column[rows], weights=(along * height)[rows], minlength=columns)

    patch, laminate, adhesive = force("patch", "cover"), force("parent"), force("adhesive")
    resin = force("resin") if repair.pocket is not None else None
    equilibrium = float(np.max(np.abs(patch + laminate + adhesive + (0.0 if resin is None else resin) - load))) / abs(load)
    if not equilibrium < equilibrium_tolerance:
        raise SliceModelError(f"The forces along the load do not add up to the load at every station (off by {equilibrium:.2e} of it)")
    outer = repair.patch_radius_m if repair.external else repair.cover_radius_m
    midway = int(np.argmin(np.abs(stations - (outer + repair.panel_length_m / 2) / 2)))
    there = (column == midway) & (kinds == "parent")
    far_error = float(np.max(np.abs(results.strain[there, 0] - laminate_strain(model, results, there)))) / abs(model.far.strain_x)
    if not far_error < FAR_FIELD_TOLERANCE:
        raise SliceModelError(f"Midway between the repair and the panel's end the strain is not yet the laminate's far from a repair (off by "
                              f"{far_error:.1%}): the panel is too short around the repair for this model; give a longer panel")

    kind_at = {(int(c), int(k)): str(kind) for c, k, kind in zip(column, layer, kinds)}
    bond, faces = [], []
    for index, part in enumerate(mesh.regions):
        if part.kind != "adhesive" and not (part.kind == "resin" and is_cut_face(repair, part)):  # a pocket's resin against its cut face (ADR-0199)
            continue
        rows = mesh.region == index
        if not rows.any():
            continue  # a cut face left open
        if not is_cut_face(repair, part):
            # the bond is where the adhesive has the patch on it and the laminate, or a pocket's resin (ADR-0199), under it: not
            # its end under an open cut face or over one, a corner of adhesive that joins nothing
            low, high = int(layer[rows].min()), int(layer[rows].max())
            inside = np.array([c for c in np.unique(column[rows])
                               if kind_at.get((int(c), high + 1)) in ("patch", "cover") and kind_at.get((int(c), low - 1)) in BONDED_TO], dtype=int)
            if inside.size == 0:
                continue
            thickness = np.bincount(column[rows], weights=height[rows], minlength=columns)[inside]
            shear = np.bincount(column[rows], weights=(-results.stress[:, 3] * height)[rows], minlength=columns)[inside] / thickness
            peel = np.bincount(column[rows], weights=(results.stress[:, 2] * height)[rows], minlength=columns)[inside] / thickness
            if not np.array_equal(inside, np.arange(inside[0], inside[-1] + 1)):
                raise SliceModelError(f"{part.name} does not join the patch and the laminate along one stretch")
            bond.append(BondLine(part.name, part.step, stations[inside], shear, peel, mesh.r_lines_m[inside[0]:inside[-1] + 2]))
        else:
            area = (np.diff(mesh.r_lines_m)[column] * height)[rows]
            faces.append(CutFace(part.name, part.step, float(np.average(results.stress[rows, 0], weights=area)),
                                 float(np.average(-results.stress[rows, 3], weights=area))))
    if not bond:
        raise SliceModelError("The repair has no flat bondline to read")

    def peak(values: str, size) -> Peak:
        found = [(line, *line.largest_mean(getattr(line, values), repair.adhesive.thickness_m, size)) for line in bond]
        line, value, r = max(found, key=lambda item: float(size(item[1])))
        return Peak(value, r, line.name)

    lap = repair_lap(repair, load)
    steps, names, _ = lap_steps(repair)
    boundaries, r = [], outer
    for step, name, hand in zip(steps, names, lap.forces[1:]):
        r -= step.length_m
        at = r if r > 1e-9 * outer else 0.0  # the sum of the steps ends at the middle but for rounding
        boundaries.append(Boundary(name, at, float(np.interp(at, stations, patch)), float(np.interp(at, stations, laminate)),
                                   float(np.interp(at, stations, adhesive)), float(hand),
                                   None if resin is None else float(np.interp(at, stations, resin))))

    full = _strain_in_slice_axes(model, results.strain)
    plies = []
    for index, part in enumerate(mesh.regions):
        if part.kind in ("adhesive", "resin"):  # not a ply: no ply's criterion reads it
            continue
        material = repair.material(part.kind)
        rows = mesh.region == index
        inside = np.unique(column[rows])
        thickness = np.bincount(column[rows], weights=height[rows], minlength=columns)[inside]
        mean = np.column_stack([np.bincount(column[rows], weights=(full[:, k] * height)[rows], minlength=columns)[inside] / thickness for k in range(6)])
        carried = np.bincount(column[rows], weights=(along * height)[rows], minlength=columns)[inside] / thickness
        own = ply_axis_stress(model.stiffness[index], part.angle_deg, mean)[:, [0, 1, 5]]  # sigma1, sigma2, tau12 at every station
        if material.lamina.strengths is None:
            plies.append(PlyCheck(part.name, part.kind, part.angle_deg, None, None, None, None, PlyAlong(int(inside[0]), carried, own[:, 0], None)))
            continue
        ratios, modes = scaled_strength_ratios(criterion, material.lamina, own, None)
        k = int(np.argmin(ratios))
        plies.append(PlyCheck(part.name, part.kind, part.angle_deg, float(ratios[k]), modes[k], float(stations[inside][k]),
                              tuple(float(v) for v in own[k]), PlyAlong(int(inside[0]), carried, own[:, 0], np.asarray(ratios, dtype=float))))
    return SliceAnswer(model, results, criterion, stations, patch, laminate, adhesive, equilibrium, far_error, tuple(bond), tuple(faces),
                       peak("shear_pa", np.abs), peak("peel_pa", lambda values: values), tuple(boundaries), lap, tuple(plies),
                       resin_force=resin)


def solve_slice(repair: Repair, load_n_per_m: float, *, criterion: str = "max_stress", workdir: Path | str | None = None, ccx: str | None = None,
                threads: int = 1, **options) -> SliceAnswer:
    """Build the slice's model, solve it and read the answer: `build_slice_model`, `run_slice_model`, `slice_answer`. A strip
    gripped at its ends is solved by our own elements stiffened by its pull (`repair_grips.gripped_answer`, ADR-0195)."""
    if criterion not in CHECKED_CRITERIA:
        raise SliceModelError(f"The plies of a slice are checked by one of {', '.join(CHECKED_CRITERIA)}, got {criterion!r}")
    model = build_slice_model(repair, load_n_per_m, **options)
    if model.hold == "ends":
        from .repair_grips import gripped_answer

        return gripped_answer(model, criterion)[0]
    return slice_answer(model, run_slice_model(model, workdir, ccx, threads), criterion)


def _figures(values: np.ndarray, figures: int) -> list[float]:
    """Numbers as a picture's data carries them, each to `figures` figures."""
    return [float(f"{value:.{figures}g}") for value in values]


def slice_mesh_report(answer: SliceAnswer, units: str) -> dict:
    """The solved mesh as a picture's data (ADR-0132 amendment 4): its lines along the load (`r`, from the middle outward) and through the
    thickness (`z`, from the laminate's bottom face), and its parts in the order of the repair's rectangles, each a block of the
    grid from line `column` and line `layer`, `columns` long. A part's three stresses are its elements' own, in the
    model's order (along the load, one layer after another): `along` the load, `through` the thickness, and `shear`, positive
    when it passes tension into the patch, as the bond's is. A part with no element (a cut face left open) is not listed."""
    system, model, mesh = UNIT_SYSTEMS[units], answer.model, answer.model.mesh
    length, unit = system["length"][0], system["stress"][0]
    stress = answer.results.stress
    along = stress[:, 0] if answer.results.along is None else answer.results.along  # as the forces are summed
    parts = []
    for index, part in enumerate(mesh.regions):
        rows = np.flatnonzero(mesh.region == index)
        if rows.size == 0:
            continue
        rows = rows[np.lexsort((mesh.cell[rows, 0], mesh.cell[rows, 1]))]
        column, layer = mesh.cell[rows].min(axis=0)
        columns, layers = mesh.cell[rows].max(axis=0) - (column, layer) + 1
        if rows.size != columns * layers:
            raise SliceModelError(f"{part.name} is not one block of the mesh's grid")
        parts.append({"name": part.name, "column": int(column), "layer": int(layer), "columns": int(columns),
                      "along": _figures(along[rows] / unit, 4), "through": _figures(stress[rows, 2] / unit, 4),
                      "shear": _figures(-stress[rows, 3] / unit, 4)})
    return {"r": _figures(mesh.r_lines_m / length, 7), "z": _figures(mesh.z_lines_m / length, 7), "parts": parts}


def slice_report(answer: SliceAnswer, units: str, twin: dict | None = None) -> dict:
    """The solved slice as plain numbers in a unit system (the systems of the engine's units.py): the model, its two checks,
    the far field, the bondline, the forces along the slice and at the lap's boundaries beside the hand calculation, the
    plies, and what reaches its limit first. A strip gripped at its ends (ADR-0195) adds its deflection at the repair's
    middle and, when CalculiX's large-rotation solve was run beside ours, `twin`: how far it is from ours
    (`repair_grips.twin_differences`), with its solver and seconds."""
    if units not in UNIT_SYSTEMS:
        raise SliceModelError(f"units must be one of {', '.join(UNIT_SYSTEMS)}, got {units!r}")
    system = UNIT_SYSTEMS[units]
    length, stress, force = system["length"][0], system["stress"][0], system["N"][0]
    model, results, repair = answer.model, answer.results, answer.model.repair

    def peak(value: Peak) -> dict:
        return {"value": value.value_pa / stress, "r": value.r_m / length, "part": value.name}

    def ply_along(along: PlyAlong) -> dict:
        used = {} if along.ratio is None else {"used": _figures(1 / along.ratio, 6)}  # an unloaded ply's ratio is infinite: none used
        return {"column": along.column, "load": _figures(along.load_pa / stress, 5), "stress": _figures(along.stress_pa / stress, 5)} | used

    def ply(check: PlyCheck) -> dict:
        return {"name": check.name, "kind": check.kind, "angle": check.angle_deg, "strength_ratio": check.ratio, "mode": check.mode,
                "r": None if check.r_m is None else check.r_m / length,
                "stress": None if check.stress_pa is None else [value / stress for value in check.stress_pa]}

    hand_peak = answer.lap.peak_shear[0]
    strength = repair.adhesive.shear_strength_pa
    first, first_ply = answer.first, answer.first_ply
    gripped = {} if answer.deflection_m is None else {"deflection": answer.deflection_m / length}
    if answer.gauge is not None:
        gripped["gauge"] = gauge_report(answer.gauge, units)
    if twin is not None:
        gripped["twin"] = twin
    solver = results.solver if model.hold == "ends" else "CalculiX" + (f" {results.solver}" if results.solver else "")
    return {
        "units": {"length": system["length"][1], "stress": system["stress"][1], "force": system["N"][1]},
        "load": model.load_n_per_m / force,
        "model": {"solver": solver, "element": "CPE8R", "elements": int(len(model.elements)),
                  "nodes": int(len(model.nodes_m)), "equations": results.equations, "seconds": round(results.seconds, 2),
                  "element_size": float(np.max(np.diff(model.mesh.r_lines_m))) / length, "fine_size": model.fine_m / length, "hold": model.hold,
                  "cut_faces": model.cut_faces, "width": across(repair)} | strip_width(repair, units),
        "checks": {"equilibrium": answer.equilibrium_error, "far_field": answer.far_field_error},
        "far_field": {"strain_x": model.far.strain_x, "strain_width": model.far.strain_width,
                      "ply_stress_x": [value / stress for value in model.far.ply_stress_x]},
        "bond": {
            "peak_shear": peak(answer.peak_shear), "peak_peel": peak(answer.peak_peel), "mean_over": repair.adhesive.thickness_m / length,
            "lines": [{"name": line.name, "step": line.step, "r": (line.r_m / length).tolist(), "shear": (line.shear_pa / stress).tolist(),
                       "peel": (line.peel_pa / stress).tolist()} for line in answer.bond],
            "cut_faces": [{"name": face.name, "step": face.step, "normal": face.normal_pa / stress, "shear": face.shear_pa / stress}
                          for face in answer.cut_faces],
        },
        "forces": {"r": (answer.stations_m / length).tolist(), "patch": (answer.patch_force / force).tolist(),
                   "laminate": (answer.laminate_force / force).tolist(), "adhesive": (answer.adhesive_force / force).tolist()}
        | ({} if answer.resin_force is None else {"resin": (answer.resin_force / force).tolist()}),
        "boundaries": [{"name": b.name, "r": b.r_m / length, "patch": b.patch / force, "laminate": b.laminate / force, "adhesive": b.adhesive / force,
                        "hand_patch": b.hand_patch / force} | ({} if b.resin is None else {"resin": b.resin / force}) for b in answer.boundaries],
        "hand": {"peak_shear": abs(hand_peak) / stress,
                 "elastic_limit_load": None if strength is None else abs(model.load_n_per_m) * strength / abs(hand_peak) / force},
        "elastic_limit_load": None if answer.elastic_limit_load is None else answer.elastic_limit_load / force,
        "peel_limit_load": None if answer.peel_limit_load is None else answer.peel_limit_load / force,
        "criterion": answer.criterion,
        "plies": [ply(check) | ({} if check.along is None else {"along": ply_along(check.along)}) for check in answer.plies],
        "first_ply": None if first_ply is None else ply(first_ply) | {"load": answer.first_ply_load / force},
        "first": None if first is None else {"what": first[0], "load": first[1] / force},
        "elements": slice_mesh_report(answer, units),
    } | gripped


def gauge_report(gauge: dict, units: str) -> dict:
    """A gauge's reading in a unit system: its length and face, its strain, and the chord modulus with the two strains it is taken
    between, the laminate's thickness the load is divided by and the two loads per unit width it is found at."""
    system = UNIT_SYSTEMS[units]
    length, modulus, force = system["length"][0], system["modulus"][0], system["N"][0]
    return {"length": gauge["length"] / length, "face": gauge["face"], "strain": gauge["strain"], "modulus": gauge["modulus"] / modulus,
            "modulus_unit": system["modulus"][1], "from": gauge["from"], "to": gauge["to"], "thickness": gauge["thickness"] / length,
            "loads": [load / force for load in gauge["loads"]]}


FIRST_WORDS = {"adhesive": "the adhesive reaches its elastic limit in shear", "peel": "the bondline's peel stress reaches the peel strength",
               "ply": "a ply reaches a strength"}


def headline(report: dict) -> str:
    """The solve in one line."""
    u, bond = report["units"], report["bond"]
    line = (f"Under {report['load']:g} {u['force']}: largest bondline shear {abs(bond['peak_shear']['value']):.4g} {u['stress']} "
            f"(hand calculation {report['hand']['peak_shear']:.4g}), largest peel {bond['peak_peel']['value']:.4g} {u['stress']}")
    if report.get("deflection") is not None:
        line += f"; gripped at its ends, it bends {abs(report['deflection']):.3g} {u['length']} at its middle"
    if report.get("gauge") is not None:
        gauge = report["gauge"]
        line += (f"; its {gauge['length']:g} {u['length']} gauge on the {gauge['face']} face reads {gauge['strain']:.4%}, a modulus of "
                 f"{gauge['modulus']:.4g} {gauge['modulus_unit']} from {gauge['from']:.1%} to {gauge['to']:.1%}")
    if report["first"] is not None:
        line += f"; first, {FIRST_WORDS[report['first']['what']]} at {report['first']['load']:.4g} {u['force']}"
    return line


def main(argv: list[str] | None = None) -> int:
    """`python -m anisotropy_fea.repair_model <repair.toml> [--out DIR] [--criterion NAME] [--size mm] [--fine mm]`: solve the
    slice of a repair file and print the answer in the file's units; with --out, keep the deck, CalculiX's files and
    repair-solve.json there, the report with the solve in one line as its `headline`. Ends with status 2 and "refused: ..."
    when the repair cannot be read, modelled or passes a check of the solve, and with status 3 and the cause on stderr when
    the solver could not solve the deck."""
    import argparse

    parser = argparse.ArgumentParser(prog="python -m anisotropy_fea.repair_model", description="Solve a stepped patch repair's slice in CalculiX (ADR-0132).")
    parser.add_argument("repair", type=Path, help="the repair, a TOML file (engine/examples/example-patch-repair.toml) or the same table as .json")
    parser.add_argument("--out", type=Path, help="folder for the deck, CalculiX's files and repair-solve.json")
    parser.add_argument("--criterion", default="max_stress", choices=CHECKED_CRITERIA, help="how the plies are checked (default max_stress)")
    parser.add_argument("--size", type=float, help="the longest element along the slice, mm")
    parser.add_argument("--fine", type=float, help="the element length beside every edge, mm")
    parser.add_argument("--cut-faces", default="open", choices=CUT_FACES, help="whether the adhesive on the cut faces carries load (default open: it does not)")
    parser.add_argument("--threads", type=int, default=1)
    parser.add_argument("--twin", action="store_true", help="a strip gripped at its ends: also solve it in CalculiX following its turns, and report "
                        "how far that is from our own solve (ADR-0195)")
    args = parser.parse_args(argv)
    try:
        case = read_repair_file(args.repair)  # a repair file, the same table as .json (a page's), or a validation case
        repair, load = repair_from_dict(case)
        if load is None:
            raise SliceModelError("The file states no load ([applied] load), so the slice is not solved")
        started = time.monotonic()
        model = build_slice_model(repair, load, cut_faces=args.cut_faces, element_size_m=None if args.size is None else args.size * MM,
                                  fine_m=None if args.fine is None else args.fine * MM, most_elements=MOST_ELEMENTS)
        twin = None
        if model.hold == "ends":  # our own solve stiffened by the pull is the answer, CalculiX's large-rotation solve its twin (ADR-0195)
            from .repair_grips import gripped_answer, twin_differences

            try:
                answer = gripped_answer(model, args.criterion)[0]
            except RuntimeError as error:  # our solver, not the repair (a matrix it cannot factor, a limit load not found)
                print(f"stopped: {(str(error).splitlines() or [type(error).__name__])[0]}", file=sys.stderr)
                return STOPPED
            if args.out:
                args.out.mkdir(parents=True, exist_ok=True)
                (args.out / "repair-slice.inp").write_text(model.deck, encoding="utf-8", newline="\n")
            if args.twin:
                try:
                    results = run_slice_model(model, args.out, threads=args.threads)
                    twin = twin_differences(answer, slice_answer(model, results, args.criterion)) | {
                        "solver": "CalculiX" + (f" {results.solver}" if results.solver else "") + ", following the turns", "seconds": round(results.seconds, 2)}
                except SliceModelError as error:  # the twin's solver, not the repair
                    print(f"stopped: {(str(error).splitlines() or [type(error).__name__])[0]}", file=sys.stderr)
                    return STOPPED
        else:
            try:
                results = run_slice_model(model, args.out, threads=args.threads)
            except SliceModelError as error:  # the solver, not the repair: its words go to stderr, and the status says which it was
                print(f"stopped: {(str(error).splitlines() or [type(error).__name__])[0]}", file=sys.stderr)
                return STOPPED
            answer = slice_answer(model, results, args.criterion)
        report = slice_report(answer, case["units"], twin)
    except (SliceModelError, RepairError, ShapeError, OSError) as error:
        print(f"refused: {(str(error).splitlines() or [type(error).__name__])[0]}")
        return REFUSED
    u, model, bond = report["units"], report["model"], report["bond"]
    length, stress, force = u["length"], u["stress"], u["force"]
    print(case.get("title") or args.repair.stem)
    print(f"{model['solver']}: {model['elements']} elements ({model['element']}), {model['equations']} equations, {time.monotonic() - started:.1f} s; "
          f"elements {model['fine_size']:.3g} to {model['element_size']:.3g} {length} long")
    if report.get("deflection") is not None:
        print(f"Gripped at its ends and free to bend between them: the middle moves {report['deflection']:.4g} {length} through the thickness")
    if report.get("twin") is not None:
        twin = report["twin"]
        print(f"{twin['solver']}: largest shear {twin['peak_shear']:.2%}, largest peel {twin['peak_peel']:.2%} and the deflection "
              f"{twin['deflection']:.2%} from ours" + (f", the gauge's strain {twin['gauge']:.2%}" if "gauge" in twin else "")
              + f", in {twin['seconds']:.1f} s")
    if report.get("gauge") is not None:
        gauge = report["gauge"]
        print(f"Gauge {gauge['length']:g} {length} on the {gauge['face']} face: {gauge['strain']:.4%} under this load; chord modulus "
              f"{gauge['modulus']:.5g} {gauge['modulus_unit']} from {gauge['from']:.1%} to {gauge['to']:.1%} (the load over the laminate's "
              f"{gauge['thickness']:.4g} {length})")
    if not repair.external:
        print("The adhesive on the cut faces " + ("is bonded" if model["cut_faces"] == "bonded" else "carries nothing (a gap one bondline wide)"))
    print(f"Checks: forces add up to the load within {report['checks']['equilibrium']:.1e} of it; far-field strain within "
          f"{report['checks']['far_field']:.1e} of the laminate theory's")
    resin = "resin" in report["forces"]  # a pocket's resin (ADR-0199)
    print(f"\n{'boundary of the lap':<22} {'r':>9} {'patch':>10} {'laminate':>10} {'adhesive':>10}" + (f" {'resin':>10}" if resin else "")
          + f" {'patch by hand':>14}   ({length}, {force})")
    for b in report["boundaries"]:
        print(f"{b['name']:<22} {b['r']:>9.4g} {b['patch']:>10.4g} {b['laminate']:>10.4g} {b['adhesive']:>10.4g}" + (f" {b['resin']:>10.4g}" if resin else "")
              + f" {b['hand_patch']:>14.4g}")
    print(f"\nBondline under {report['load']:g} {force}, each stress the mean over a square of adhesive as long as the bondline is thick:")
    print(f"  largest shear {abs(bond['peak_shear']['value']):.4g} {stress} at r = {bond['peak_shear']['r']:.4g} {length} ({bond['peak_shear']['part']}); "
          f"the hand calculation's is {report['hand']['peak_shear']:.4g}")
    print(f"  largest peel {bond['peak_peel']['value']:.4g} {stress} at r = {bond['peak_peel']['r']:.4g} {length} ({bond['peak_peel']['part']})"
          + (f"; it reaches the peel strength at {report['peel_limit_load']:.4g} {force}" if report["peel_limit_load"] is not None
             else "; not judged: the adhesive states no peel strength"))
    for face in bond["cut_faces"]:
        print(f"  {face['name']}: {face['normal']:.4g} {stress} across it")
    if report["elastic_limit_load"] is not None:
        print(f"  load at the adhesive's elastic limit: {report['elastic_limit_load']:.4g} {force} (hand calculation "
              f"{report['hand']['elastic_limit_load']:.4g}); not the repair's strength: the adhesive yields before it fails")
    checked = [p for p in report["plies"] if p["strength_ratio"] is not None]
    if checked:
        print(f"\nPlies by {report['criterion'].replace('_', ' ')}, each at its weakest station (stresses the mean through the ply's thickness):")
        for p in sorted(checked, key=lambda p: p["strength_ratio"])[:6]:
            print(f"  {p['name']:<28} strength ratio {p['strength_ratio']:>7.3f}, {p['mode']}, at r = {p['r']:.4g} {length}")
    else:
        print("\nNo ply is checked: the materials state no strengths")
    if report["first"] is not None:
        print(f"\nFirst, {FIRST_WORDS[report['first']['what']]}, at {report['first']['load']:.4g} {force}")
    if args.out:
        (args.out / REPORT).write_text(json.dumps(report | {"headline": headline(report)}, indent=1), encoding="utf-8")
        print(f"\n{args.out / REPORT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
