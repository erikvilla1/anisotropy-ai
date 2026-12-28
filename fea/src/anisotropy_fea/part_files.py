"""A solved part's model as an Abaqus input file and as an Ansys Mechanical APDL input file, and what each program printed read back
beside CalculiX's answer (ADR-0180).

    python -m anisotropy_fea.part_files request.json --out DIR
    python -m anisotropy_fea.part_files request.json --abaqus part-abaqus.dat --ansys part-ansys-u.txt [--files DIR]

`request.json` is a part solve's request as the job takes it (`part_job`): the STEP file's name, the part map, the setup and optionally
the element size. The first form solves it as the job does and writes `part-abaqus.inp` and `part-ansys.cdb`, the files the job writes
beside its part-result; the second solves it again and prints what Abaqus and Ansys printed for those files beside CalculiX's answer
on the model they state. Both forms mesh the part as the job does, a flat sheet's holes' rings refined until its answer settles, then
a part our shell answers refined whole until its displacement settles, the finest mesh answering (`part_settle.settle`, ADR-0182
amendment 10), and the second has CalculiX solve that mesh as the files' composite shells, whichever model answered the part
(ADR-0180 amendment 1). With `--files`, the files in that folder (the ones downloaded) must be the ones this solve writes,
character for character, so the numbers read back are of the mesh solved here: a flat sheet's ring round a hole, laid in layers, can
mesh differently on a repeat (ADR-0169 amendment 6), and its downloaded files are then refused.

Both files state the part's mesh as eight-node composite shells (`part_solve.write_deck`), node for node and element for element: the
same plies in the same order, the same supports and every load as the same nodal forces (ADR-0180 amendment 1). That is the model
CalculiX solves when its shells answer; the twin's, solved after the answer, when our own shell answers (ADR-0182 amendment 4); and the
same sheet stated ply by ply when CalculiX answers a flat sheet loaded in its plane as one plane-stress layer (ADR-0169 amendment 5).
They are a second and a third solver's reading of that model, so they check the solver and the way the model is stated to it, not the
model's assumptions.

- Abaqus: S8R, a flat input file (no parts or assembly), in mm, N and MPa. Each orientation group of the solve is an element set with
  its own `*Orientation`: 1 along the region's 0 degree direction projected onto the group's plane, 3 the normal out of side A, and its
  `*Shell Section, composite` lists the plies from side B up, as CalculiX's deck does, each with its angle about that normal. A ply's
  material is `*Elastic, type=LAMINA` with the out-of-plane rule of the solve: G13 = G12, G23 = E2 / 3, or as the setup's own material
  states them. Nodes held in their own axes
  (a simply supported edge along no axis of the drawing, `part_solve.held_groups`) take a `*Transform`, and their loads are written
  along those axes, as the program reads them (`part_solve.loads_as_read`). The step prints every node's
  displacement and each support's reaction with its total (`*Node Print`, in the global axes), and keeps the standard field output with
  the shells' section forces.
- Ansys: SHELL281 (S8R's node order, corners then midsides), every element's x axis set by a local coordinate system of its group
  (`ESYS`): x the 0 degree direction, z the normal out of side A, so a layer's angle is the ply's (layers listed from the bottom face up,
  along the element normal). Each ply material is stated by its nine constants by the same rule (EZ = EY, PRYZ = PRXZ = 0, GXZ = GXY,
  GYZ = EY / 3). Nodes held in their own axes have their nodal coordinate systems turned onto a local system (`NROTAT`), so that `D`
  holds along those axes, and `F` acts along them (`part_solve.loads_as_read`). The file solves one linear static step, lists each
  support's reactions and writes `part-ansys-u.txt`: every node's number and its displacement along x, y and z.

Neither file states a strength: the strength ratios are the engine's, read from CalculiX's stresses (`part_solve`). What is read back
is displacement: every node's, the largest, and each point read (`probes`), each the element's nodal displacements times the shape
functions at its place, as the part-result reads them.
"""

from __future__ import annotations

import argparse
import math
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .abaqus_dat import AbaqusDatError, parse_abaqus_dat
from .part_solve import (
    MM, MPA, PartModel, PartSolveRefused, Setup, Solved, applied_forces, held_groups, held_nodes, loads_as_read, moved_lines,
    out_of_plane, probe_places,
    runs,
)
from .write_abaqus import number
from .write_ansys import _block, _comment, _real, ascii_text

ABAQUS_FILE = "part-abaqus.inp"
ANSYS_FILE = "part-ansys.cdb"
ANSYS_TABLE = "part-ansys-u"  # the table the Ansys file writes, ANSYS_TABLE.txt
ABAQUS_LINE = 120  # characters in a comment line of the Abaqus file; Abaqus cuts an input line at 256 and warns
FIRST_SYSTEM = 11  # the first local coordinate system number a user may give in Mechanical APDL
SECTION_POINTS = 3  # integration points through each layer, both programs' default
PRINTED_TOLERANCE = 1e-3  # Abaqus prints about four figures: its forces against the load
SMALL = 1e-3  # a reported number below this share of the largest displacement is set beside it, not beside itself
FREEDOM_LABELS = ("UX", "UY", "UZ", "ROTX", "ROTY", "ROTZ")  # Mechanical APDL's names of a shell node's six freedoms
SUPPORTS_SAID = ("Supports: clamped holds all six freedoms and pinned the three displacements; simply supported holds the displacement "
                 "out of the wall's plane and along the edge, and the turning about the wall's in-plane normal to the edge, and simply "
                 "supported free in plane the same but the displacement along the edge, each node in the part's axes where those "
                 "directions lie along them, otherwise in its own (ADR-0169 amendments 8 and 18).")


class PartFilesError(ValueError):
    """The files cannot be written for this model, or what a program printed is not this model's."""


def _abaqus_comment(text: str) -> list[str]:
    """`** text`, in ASCII, wrapped at spaces."""
    pieces, words = [], []
    for word in ascii_text(text).split():
        if words and len(" ".join(["**", *words, word])) > ABAQUS_LINE:
            pieces.append(" ".join(["**", *words]))
            words = ["  "]
        words.append(word)
    return [*pieces, " ".join(["**", *words])]


def _labels(values) -> list[str]:
    """Labels 16 to a line, as Abaqus reads a set's data lines."""
    values = [str(int(v)) for v in values]
    return [", ".join(values[i:i + 16]) for i in range(0, len(values), 16)]


def material_names(setup: Setup) -> dict[str, str]:
    """A name in each file for each ply material, in the order the plies first name them: a setup's own material keeps its id (M1), a
    library material its id in capitals with every sign that is not a letter or a digit written as `_` (IM7_8552)."""
    names: dict[str, str] = {}
    for region in setup.regions:
        for ply in region.plies:
            if ply.material not in names:
                name = re.sub(r"[^A-Za-z0-9]", "_", ply.material).upper()
                names[ply.material] = name if name[:1].isalpha() else f"L_{name}"
    if len(set(names.values())) != len(names):
        raise PartFilesError("two ply materials give the same name in the files")
    return names


def _laminae(setup: Setup) -> dict[str, object]:
    return {ply.material: ply.lamina for region in setup.regions for ply in region.plies}


def _shear_moduli(setup: Setup) -> dict[str, tuple[float, float]]:
    """Each ply material's G13 and G23, Pa, as the solve takes them (`part_solve.out_of_plane`, ADR-0168 amendment 3)."""
    return {ply.material: out_of_plane(ply) for region in setup.regions for ply in region.plies}


def _what(key: str) -> str:
    return f"the setup's own material {key}" if re.fullmatch(r"M\d+", key) else f"the library's {key}"


def ansys_offset(region) -> str:
    """Where a section's nodes lie in its stack (ADR-0169 amendment 15): MID, TOP (side A's face, the element normal's side) or BOT
    (side B's), and otherwise USER with the nodes' distance from the middle in mm along the element normal, as Ansys locates a
    shell's nodes from its section's middle."""
    half = region.thickness_m / 2
    if not region.offset_m:
        return "SECOFFSET,MID"
    if abs(region.offset_m + half) <= 1e-12:
        return "SECOFFSET,TOP"
    if abs(region.offset_m - half) <= 1e-12:
        return "SECOFFSET,BOT"
    return f"SECOFFSET,USER,{number(-region.offset_m / MM)}"


def abaqus_materials(setup: Setup, names: dict[str, str]) -> list[str]:
    """Each ply material's lines in the Abaqus file."""
    out = _abaqus_comment("Ply materials, with the out-of-plane rule of the solve: G13 = G12, G23 = E2 / 3, or as the setup's own material "
                           "states them.")
    shear = _shear_moduli(setup)
    for key, lamina in _laminae(setup).items():
        G13, G23 = shear[key]
        out += _abaqus_comment(f"{names[key]}: {_what(key)}")
        out += [f"*Material, name={names[key]}", "*Elastic, type=LAMINA",
                ", ".join(number(v) for v in (lamina.E1 / MPA, lamina.E2 / MPA, lamina.nu12, lamina.G12 / MPA, G13 / MPA, G23 / MPA))]
    return out


def abaqus_sections(groups, setup: Setup, names: dict[str, str]) -> list[str]:
    """Each orientation group's elements, directions and plies, side B's first, in the Abaqus file."""
    out: list[str] = []
    for group in groups:
        region = setup.regions[group.section]
        side = np.cross(group.normal, group.reference)
        out += _abaqus_comment(f"{group.name}: region {region.id}'s elements whose normals point one way; 1 is its 0 degree direction, 3 the "
                               "normal out of side A")
        out.append(f"*Elset, elset={group.name}")
        out += _labels(group.members + 1)
        out += [f"*Orientation, name=ORI-{group.name}", ", ".join(number(float(v)) for v in (*group.reference, *side)), "3, 0."]
        # a drawn surface off the plies' middle (ADR-0169 amendment 15): offset, in thicknesses along the normal, is where the
        # nodes' surface lies from the middle
        shifted = f", offset={number(-region.offset_m / region.thickness_m)}" if region.offset_m else ""
        out.append(f"*Shell Section, elset={group.name}, composite, orientation=ORI-{group.name}{shifted}")
        for k, ply in reversed(list(enumerate(region.plies))):  # side B first: Abaqus stacks from the negative-normal face
            out.append(f"{number(ply.thickness_m / MM)}, {SECTION_POINTS}, {names[ply.material]}, {number(ply.angle_deg)}, {region.id}-P{k + 1}")
    return out


def abaqus_file(model: PartModel, setup: Setup, applied, title: str = "A part's surfaces") -> str:
    """The solved model as an Abaqus/Standard input file, in mm, N and MPa (see the module)."""
    mesh = model.mesh
    names = material_names(setup)
    out = ["*Heading", f" {ascii_text(title)[:200]}"]
    out += _abaqus_comment("Written by Anisotropy from the part's solve (ADR-0180): the mesh, plies, supports and loads CalculiX solved. "
                           "Units: mm, N, MPa. Run it as it is (abaqus job=part-abaqus), or open it with File > Import > Model.")
    out += _abaqus_comment(f"{mesh.elements.shape[0]} S8R shells at {model.element_size_mm:g} mm; each element's normal points out of its wall's "
                           "side A, and each section lists its plies from side B up, each with its angle about that normal.")
    out.append("*Node, nset=NALL")
    out += [f"{k + 1}, {number(x / MM)}, {number(y / MM)}, {number(z / MM)}" for k, (x, y, z) in enumerate(mesh.nodes)]
    out.append("*Element, type=S8R, elset=EALL")
    out += [f"{k + 1}, " + ", ".join(str(n + 1) for n in nodes) for k, nodes in enumerate(mesh.elements.tolist())]
    out += abaqus_materials(setup, names) + abaqus_sections(model.groups, setup, names)
    owned, holds = held_nodes(model, setup)
    for k, support in enumerate(setup.supports, start=1):
        out += _abaqus_comment(f"SUPPORT{k}: support {support.id}, {support.holds}")
        out.append(f"*Nset, nset=SUPPORT{k}")
        out += _labels(owned[support.id] + 1)
    groups = held_groups(holds)
    out += _abaqus_comment(SUPPORTS_SAID)
    for group in groups:
        out.append(f"*Nset, nset={group.name}")
        out += _labels(group.nodes + 1)
        if group.axes is not None:
            out += [f"*Transform, nset={group.name}, type=R", ", ".join(number(float(v)) for v in (*group.axes[0], *group.axes[1]))]
    out.append("*Boundary")
    out += [f"{group.name}, {first}, {last}" for group in groups for first, last in runs(group.freedoms)]
    out += ["*Step, name=Load, nlgeom=NO", "*Static"]
    moved = moved_lines(setup)
    if moved:  # a support that moves its edges, in mm, replacing the held zeros on its own nodes (ADR-0193 amendment 2)
        out += ["*Boundary"] + [f"{name}, {d}, {d}, {number(value)}" for name, d, value in moved]
    nodal, couples = loads_as_read(applied, groups)
    lines = [f"{n + 1}, {d + 1}, {number(float(nodal[n, d]))}" for n in range(nodal.shape[0]) for d in range(3) if nodal[n, d] != 0.0]
    if couples is not None:  # an edge moment's couples, N mm (ADR-0193 amendment 3)
        lines += [f"{n + 1}, {d + 4}, {number(float(couples[n, d] / MM))}" for n in range(couples.shape[0]) for d in range(3)
                  if couples[n, d] != 0.0]
    if lines:
        out += _abaqus_comment("Every load as the nodal forces CalculiX was given, N.")
        out += ["*Cload", *lines]
    out += ["*Output, field, variable=PRESELECT", "*Element Output, directions=YES", "SF,", "*Output, history, variable=PRESELECT",
            "*Node Print, nset=NALL, summary=NO, global=YES", "U"]
    for k in range(1, len(setup.supports) + 1):
        out += [f"*Node Print, nset=SUPPORT{k}, totals=YES, summary=NO, global=YES", "RF"]
    out.append("*End Step")
    return "\n".join(out) + "\n"


UPRIGHT = 1e-8  # a local y leaning off global z by less is along it: its lean is roundoff, which says nothing of the first turn


def system_angles(x: np.ndarray, z: np.ndarray) -> tuple[float, float, float]:
    """The three angles of Mechanical APDL's `LOCAL` command, degrees, for the system whose x and z are these unit vectors: THXY about
    the local Z (x toward y), then THYZ about the local X (y toward z), then THZX about the local Y (z toward x), so its axes are the
    columns of Rz(THXY) Rx(THYZ) Ry(THZX)."""
    y = np.cross(z, x)
    r = np.column_stack([x, y, z])
    level = math.hypot(float(r[0, 1]), float(r[1, 1]))  # how far the local y leans off global z
    if level < UPRIGHT:  # the local y along global z: the first and third turns are about one axis, so the third is none
        a, b, c = math.atan2(float(r[1, 0]), float(r[0, 0])), math.copysign(math.pi / 2, float(r[2, 1])), 0.0
    else:
        a, b, c = (math.atan2(-float(r[0, 1]), float(r[1, 1])), math.atan2(float(r[2, 1]), level),
                   math.atan2(-float(r[2, 0]), float(r[2, 2])))
    return math.degrees(a), math.degrees(b), math.degrees(c)


def system_axes(thxy: float, thyz: float, thzx: float) -> np.ndarray:
    """The axes (columns) of a `LOCAL` system from its three angles, degrees: the inverse of `system_angles`."""
    a, b, c = (math.radians(v) for v in (thxy, thyz, thzx))
    rz = np.array([[math.cos(a), -math.sin(a), 0.0], [math.sin(a), math.cos(a), 0.0], [0.0, 0.0, 1.0]])
    rx = np.array([[1.0, 0.0, 0.0], [0.0, math.cos(b), -math.sin(b)], [0.0, math.sin(b), math.cos(b)]])
    ry = np.array([[math.cos(c), 0.0, math.sin(c)], [0.0, 1.0, 0.0], [-math.sin(c), 0.0, math.cos(c)]])
    return rz @ rx @ ry


def ansys_systems(groups) -> list[str]:
    """One local system for each orientation group: x its 0 degree direction, z the normal out of side A."""
    out: list[str] = []
    for k, group in enumerate(groups):
        a, b, c = system_angles(group.reference, group.normal)
        out.append(f"LOCAL,{FIRST_SYSTEM + k},0,0.,0.,0.,{number(a)},{number(b)},{number(c)}")
    out.append("CSYS,0")
    return out


def ansys_materials(setup: Setup, names: dict[str, str]) -> list[str]:
    """Each ply material's nine constants in the Ansys file, numbered in the order the plies first name them."""
    out = _comment("Ply materials: x the fibre, z the thickness, with the out-of-plane rule of the solve: EZ = EY, PRYZ = PRXZ = 0, GXZ = GXY, "
                    "GYZ = EY / 3, or GXZ and GYZ as the setup's own material states them.")
    shear = _shear_moduli(setup)
    for n, (key, lamina) in enumerate(_laminae(setup).items(), start=1):
        G13, G23 = shear[key]
        out += _comment(f"Material {n}: {names[key]}, {_what(key)}")
        for label, value in (("EX", lamina.E1 / MPA), ("EY", lamina.E2 / MPA), ("EZ", lamina.E2 / MPA), ("PRXY", lamina.nu12), ("PRYZ", 0.0),
                             ("PRXZ", 0.0), ("GXY", lamina.G12 / MPA), ("GYZ", G23 / MPA), ("GXZ", G13 / MPA)):
            out.append(f"MP,{label},{n},{number(value)}")
    return out


def ansys_sections(setup: Setup, numbers: dict[str, int]) -> list[str]:
    """Each region's layered section in the Ansys file, its plies from side B up; `numbers`: each material's."""
    out: list[str] = []
    for k, region in enumerate(setup.regions, start=1):
        out += _comment(f"Section {k}: region {region.id}, every ply from the bottom face (side B) up: thickness, material, angle, integration points.")
        out.append(f"SECTYPE,{k},SHELL,,{region.id}")
        for ply in reversed(region.plies):
            out.append(f"SECDATA,{number(ply.thickness_m / MM)},{numbers[ply.material]},{number(ply.angle_deg)},{SECTION_POINTS}")
        out.append(ansys_offset(region))
    return out


def ansys_file(model: PartModel, setup: Setup, applied, title: str = "A part's surfaces", table: str = ANSYS_TABLE) -> str:
    """The solved model as an Ansys Mechanical APDL input file, in mm, N and MPa: read it with /INPUT, or run it in batch. It builds the
    model, solves it and writes `<table>.txt`: one line for each node, its number and its displacement along x, y and z (see the module)."""
    if not table or any(sign in table for sign in "',!$%&/\\ "):
        raise PartFilesError(f"The Ansys table's name must be plain, got {table!r}")
    mesh = model.mesh
    names = material_names(setup)
    laminae = _laminae(setup)
    numbers = {key: k for k, key in enumerate(laminae, start=1)}
    out: list[str] = []
    out += _comment(f"{title}. Written by Anisotropy from the part's solve (ADR-0180): the mesh, plies, supports and loads CalculiX solved. "
                    "Ansys Mechanical APDL input: read it with /INPUT (File > Read Input from), or run it in batch. Units: mm, N, MPa.")
    out += _comment(f"It builds the model, solves one linear static load step, lists each support's reactions and writes {table}.txt: every node's "
                    "number and its displacement along x, y and z.")
    out += ["/PREP7", "/TITLE," + re.sub(r"[^A-Za-z0-9 .;:()/\[\]+=_-]", " ", ascii_text(title).replace(",", ";"))[:72].rstrip(), "/UNITS,MPA"]
    out += _comment("SHELL281, the eight-node layered shell (S8R's node order: the corners, then the middle of each edge).")
    out += ["ET,1,281"]
    out += _comment("KEYOPT(8) = 2: results kept at the bottom, top and middle of every layer.")
    out += ["KEYOPT,1,8,2"]
    out.append(f"NBLOCK,6,SOLID,{mesh.nodes.shape[0]:10d},{mesh.nodes.shape[0]:10d}")
    out.append("(3i9,6e21.13e3)")
    out += [f"{k:9d}{0:9d}{0:9d}{_real(x / MM)}{_real(y / MM)}{_real(z / MM)}" for k, (x, y, z) in enumerate(mesh.nodes, start=1)]
    out.append("N,R5.3,LOC,       -1,")
    out += _comment("One coordinate system for each orientation group, the elements of a region whose normals point one way: x is the region's "
                    "0 degree direction projected onto the group's plane and z the normal out of side A. Each element takes its group's system as "
                    "its element system (ESYS), so a layer's angle is the ply's.")
    out += ansys_systems(model.groups) + ansys_materials(setup, names) + ansys_sections(setup, numbers)
    out += _comment("Elements: material, type, real constant, section, element system, birth, solid model, shape, node count, unused, number, nodes.")
    out.append(f"EBLOCK,19,SOLID,{mesh.elements.shape[0]:10d},{mesh.elements.shape[0]:10d}")
    out.append("(19i10)")
    for e, nodes in enumerate(mesh.elements.tolist()):
        region = setup.regions[int(model.region_of[e])]
        fields = [numbers[region.plies[-1].material], 1, int(model.region_of[e]) + 1, int(model.region_of[e]) + 1,
                  FIRST_SYSTEM + int(model.group_of[e]), 0, 0, 0, 8, 0, e + 1, *(n + 1 for n in nodes)]
        out.append("".join(f"{value:10d}" for value in fields))
    out.append("-1")
    owned, holds = held_nodes(model, setup)
    groups = held_groups(holds)
    components = [(f"N_SUPPORT{k}", owned[support.id]) for k, support in enumerate(setup.supports, start=1)]
    components += [(f"N_{group.name}", group.nodes) for group in groups]
    for name, indices in components:
        out.append(f"CMBLOCK,{name},NODE,{len(indices):10d}")
        out.append("(8i10)")
        out += _block([int(i) + 1 for i in indices])
    out += _comment(SUPPORTS_SAID)
    turned = [group for group in groups if group.axes is not None]
    if turned:
        out += _comment("Nodes held in their own axes: each group's nodal coordinate system turned onto a local system (NROTAT), x, y and z "
                        "its first, second and third axes, so that D holds along them.")
    for k, group in enumerate(turned):
        a, b, c = system_angles(group.axes[0], group.axes[2])
        out += [f"LOCAL,{FIRST_SYSTEM + len(model.groups) + k},0,0.,0.,0.,{number(a)},{number(b)},{number(c)}", f"CMSEL,S,N_{group.name}",
                "NROTAT,ALL", "ALLSEL,ALL", "CSYS,0"]
    for group in groups:
        if group.freedoms == (1, 2, 3, 4, 5, 6):
            out.append(f"D,N_{group.name},ALL,0.")
        else:
            out += [f"D,N_{group.name},{FREEDOM_LABELS[f - 1]},0." for f in group.freedoms]
    moved = moved_lines(setup)
    if moved:
        out += _comment("A support that moves its edges, mm: these replace its nodes' zeros above.")
        out += [f"D,N_{name},{FREEDOM_LABELS[d - 1]},{number(value)}" for name, d, value in moved]
    labels = ("FX", "FY", "FZ")
    nodal, couples = loads_as_read(applied, groups)
    lines = [f"F,{n + 1},{labels[d]},{number(float(nodal[n, d]))}" for n in range(nodal.shape[0]) for d in range(3) if nodal[n, d] != 0.0]
    if couples is not None:  # an edge moment's couples, N mm (ADR-0193 amendment 3)
        lines += [f"F,{n + 1},{('MX', 'MY', 'MZ')[d]},{number(float(couples[n, d] / MM))}" for n in range(couples.shape[0])
                  for d in range(3) if couples[n, d] != 0.0]
    if lines:
        out += _comment("Every load as the nodal forces CalculiX was given, N.")
        out += lines
    out.append("FINISH")
    out += _comment("One linear static load step.")
    out += ["/SOLU", "ANTYPE,STATIC", "NLGEOM,OFF", "OUTRES,ALL,ALL", "SOLVE", "FINISH"]
    out += _comment(f"Each support's reactions, then every node's displacement in the global axes, written to {table}.txt.")
    out += ["/POST1", "SET,LAST", "RSYS,0"]
    for k in range(1, len(setup.supports) + 1):
        out += [f"CMSEL,S,N_SUPPORT{k}", "PRRSOL", "ALLSEL,ALL"]
    out += ["*GET,NN,NODE,0,NUM,MAX", "*DIM,UU,ARRAY,NN,3", "*VGET,UU(1,1),NODE,1,U,X", "*VGET,UU(1,2),NODE,1,U,Y", "*VGET,UU(1,3),NODE,1,U,Z",
            f"*CFOPEN,'{table}','txt'", "*VWRITE,SEQU,UU(1,1),UU(1,2),UU(1,3)", "(F10.0,3E24.15)", "*CFCLOS", "FINISH"]
    return "\n".join(out) + "\n"


@dataclass(frozen=True)
class ReadBack:
    """What a program printed for one of the files, in SI: every node's displacement (m), and, where it printed them, each support's
    total reaction (N)."""

    program: str
    version: str | None
    displacements: np.ndarray
    reactions: dict[str, np.ndarray]


def read_abaqus(model: PartModel, setup: Setup, dat_text: str) -> ReadBack:
    """Every node's displacement and each support's total reaction from the `.dat` Abaqus wrote for `abaqus_file`."""
    try:
        dat = parse_abaqus_dat(dat_text)
        table = dat.find("node", "NALL", "U1")
        at = [table.column(name) for name in ("U1", "U2", "U3")]
        u = _every_node(model, np.array([row.label for row in table.rows]), np.array([[row.values[k] for k in at] for row in table.rows]), "Abaqus")
        reactions = {}
        for k, support in enumerate(setup.supports, start=1):
            printed = dat.find("node", f"SUPPORT{k}", "RF1")
            if printed.total is None:
                raise PartFilesError(f"Abaqus printed no total for SUPPORT{k}")
            reactions[support.id] = np.array([printed.total[printed.column(name)] for name in ("RF1", "RF2", "RF3")])
    except AbaqusDatError as error:
        raise PartFilesError(str(error)) from error
    return ReadBack("Abaqus", dat.version, u * MM, reactions)


def read_ansys(model: PartModel, table_text: str) -> ReadBack:
    """Every node's displacement from the table the Ansys file wrote: one row for each node, its number and its displacement along x, y
    and z, mm."""
    try:
        rows = np.array([[float(word) for word in line.split()] for line in table_text.splitlines() if line.strip()])
    except ValueError as error:
        raise PartFilesError(f"The Ansys table does not read as numbers: {error}") from error
    if rows.ndim != 2 or rows.shape[1] != 4:
        raise PartFilesError("The Ansys table must have 4 columns: the node's number, then its displacement along x, y and z")
    return ReadBack("Ansys", None, _every_node(model, rows[:, 0].astype(int), rows[:, 1:], "Ansys") * MM, {})


def _every_node(model: PartModel, labels: np.ndarray, values: np.ndarray, program: str) -> np.ndarray:
    count = model.mesh.nodes.shape[0]
    if len(labels) != count or not np.array_equal(np.sort(labels), np.arange(1, count + 1)):
        raise PartFilesError(f"{program} printed {len(labels)} nodes; the model has {count}, numbered from 1: the results are not this model's")
    u = np.zeros((count, 3))
    u[labels - 1] = values
    if not np.isfinite(u).all():
        raise PartFilesError(f"{program} printed a displacement that is not a number")
    return u


def compare(solved: Solved, theirs: ReadBack) -> dict:
    """Another program's displacements beside CalculiX's, for one model: `rows` holds each reported number as (what, ours, theirs), mm;
    `largest` the largest gaps: any node's displacement as a share of the largest displacement, and any reported number as a share of
    itself (a number below `SMALL` of the largest displacement as a share of the largest); and, where the program printed its reactions,
    how far they are from balancing the loads, as a share of the load."""
    model, setup, ours = solved.model, solved.setup, solved.displacements
    u = theirs.displacements
    size_ours, size_theirs = np.linalg.norm(ours, axis=1), np.linalg.norm(u, axis=1)
    largest = float(size_ours.max())
    if largest <= 0.0:
        raise PartFilesError("The part does not move in CalculiX's answer, so there is nothing to compare")
    rows: list[tuple[str, float, float]] = [("largest displacement", largest / MM, float(size_theirs.max()) / MM)]
    places = probe_places(model, setup)
    for probe in setup.probes:
        placed = places[probe.id]
        nodes = model.mesh.elements[placed.element]
        a, b = placed.shape @ ours[nodes], placed.shape @ u[nodes]
        for axis, name in enumerate("xyz"):
            rows.append((f"{probe.id} moves along {name}", float(a[axis]) / MM, float(b[axis]) / MM))
    gaps = [abs(b - a) / (abs(a) if abs(a) >= SMALL * largest / MM else largest / MM) for _, a, b in rows]
    found = {"rows": rows, "largest": {"node": float(np.max(np.linalg.norm(u - ours, axis=1))) / largest, "reported": max(gaps)},
             "same_place": int(np.argmax(size_ours)) == int(np.argmax(size_theirs)), "program": theirs.program, "version": theirs.version}
    if theirs.reactions:
        load = solved.applied.nodal.sum(axis=0)
        total = sum(theirs.reactions.values())
        found["equilibrium"] = float(np.linalg.norm(total + load)) / max(float(np.linalg.norm(load)), 1e-30)
    return found


def write_files(solved: Solved, folder: Path, title: str = "A part's surfaces") -> dict[str, Path]:
    """Both files of a solve into `folder`, by the job's output keys. They state the eight-node model CalculiX's deck states, its
    loads as that deck's nodal forces (`part_solve.applied_forces`), whichever shell answered: our shell puts the loads on the
    corners alone (ADR-0182 amendment 4), which on an eight-node element is another load. A part solved as solid layers (ADR-0201)
    has no files yet: a shell model's would state another model, so none is written; nor has a part's natural frequencies (ADR-0202),
    whose files would state a frequency step the files do not write yet, nor its buckling (amendment 1), whose files would state a buckle
    step."""
    if solved.setup.elements == "solid" or solved.setup.analysis != "static":
        return {}
    folder.mkdir(parents=True, exist_ok=True)
    written = {}
    applied = applied_forces(solved.model, solved.setup)
    for key, name, text in (("abaqus_model", ABAQUS_FILE, abaqus_file(solved.model, solved.setup, applied, title)),
                            ("ansys_model", ANSYS_FILE, ansys_file(solved.model, solved.setup, applied, title))):
        path = folder / name
        draft = path.with_name(path.name + ".draft")
        draft.write_text(text, encoding="ascii", newline="\n")
        draft.replace(path)
        written[key] = path
    return written


def main(argv: list[str] | None = None) -> int:
    from .part_job import MOST_ELEMENTS, read_request
    from .part_settle import settle
    from .part_solve import solve

    parser = argparse.ArgumentParser(prog="python -m anisotropy_fea.part_files",
                                     description="A solved part as an Abaqus and an Ansys input file, and their results read back (ADR-0180).")
    parser.add_argument("request", type=Path, help="request.json as a part solve's job takes it: {step, part_map, setup, element_size_mm?}")
    parser.add_argument("--out", type=Path, help=f"folder for {ABAQUS_FILE} and {ANSYS_FILE}")
    parser.add_argument("--abaqus", type=Path, help="the .dat Abaqus wrote for the file, to compare")
    parser.add_argument("--ansys", type=Path, help=f"the table the Ansys file wrote ({ANSYS_TABLE}.txt), to compare")
    parser.add_argument("--files", type=Path, help="the folder of the files that were run: they must be the ones this solve writes")
    parser.add_argument("--most", type=int, default=MOST_ELEMENTS, help="the job's ceiling on elements, which may make the default size larger")
    args = parser.parse_args(argv)
    if args.out is None and args.abaqus is None and args.ansys is None:
        parser.error("say --out to write the files, or --abaqus or --ansys to compare a run")
    try:
        step, part_map, setup, size = read_request(args.request)
        answered = settle(step, part_map, setup, size, most_elements=args.most)  # the job's mesh, whichever model answers it (part_job)
        solved = answered if answered.answer["solver"]["name"] == "CalculiX" and answered.answer["mesh"]["element"] == "S8R" else solve(
            step, part_map, setup, most_elements=args.most, model=answered.model, shell="calculix", plane=False)  # the files' shells
        if args.out is not None:
            for path in write_files(solved, args.out).values():
                print(path)
        if args.files is not None:
            for name, text in ((ABAQUS_FILE, abaqus_file(solved.model, solved.setup, solved.applied)),
                               (ANSYS_FILE, ansys_file(solved.model, solved.setup, solved.applied))):
                given = args.files / name
                if given.is_file() and given.read_text(encoding="ascii", errors="replace").replace("\r\n", "\n") != text:
                    raise PartFilesError(f"{name} is not the file this solve writes (another mesh, setup or version): its numbers would not be "
                                         "this model's")
        runs = []
        if args.abaqus is not None:
            runs.append(read_abaqus(solved.model, solved.setup, args.abaqus.read_text(encoding="utf-8", errors="replace")))
        if args.ansys is not None:
            runs.append(read_ansys(solved.model, args.ansys.read_text(encoding="utf-8", errors="replace")))
        mesh = solved.answer["mesh"]
        if runs:
            print(f"{mesh['elements']} elements, {mesh['nodes']} nodes at {mesh['element_size_mm']:g} mm; CalculiX {solved.answer['solver']['version']}")
        for theirs in runs:
            found = compare(solved, theirs)
            print(f"\n{theirs.program} ({theirs.version or 'version not printed'}) beside CalculiX, mm:")
            for what, a, b in found["rows"]:
                print(f"  {what:<40} {a:>14.6g} {b:>14.6g}")
            print(f"  largest gap: a node's displacement {found['largest']['node']:.2e} of the largest displacement; a reported number "
                  f"{found['largest']['reported']:.2e}; the largest displacement is {'at the same node' if found['same_place'] else 'at ANOTHER node'}")
            if "equilibrium" in found:
                print(f"  {theirs.program}'s reactions balance the loads within {found['equilibrium']:.1e} of the load")
    except (PartFilesError, PartSolveRefused, OSError) as error:
        print(f"refused: {(str(error).splitlines() or [type(error).__name__])[0]}")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
