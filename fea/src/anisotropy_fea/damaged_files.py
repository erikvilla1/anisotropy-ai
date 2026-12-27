"""A damaged part's files for the engineer's own programs (ADR-0237 amendment 5): each state as an Abaqus and as an Ansys Mechanical APDL
input file, and the patch as a STEP file.

**The model files** state what our shell solved for one state (`damaged_part.solve_state`): its own four-node mesh, the plies left at each
place and where their middle lies from the drawn surface, the freedoms held and every load as the nodal forces the solve took. A plain
part's files (`part_files`) state eight-node shells, for CalculiX solves those; no eight-node model of a damaged part was ever solved,
so these do not claim one.

- Abaqus: S4, its membrane with incompatible modes as our shell's (ADR-0182 amendment 3). Ansys: SHELL181 with KEYOPT(3) = 2, the same.
- The adhesive is springs at the nodes, as in the solve (`facet_shell.Glued`). At the layer's middle over each glued node lie two nodes
  at one point, one held by a rigid link to the patch's node and one to the wall's under it; three springs join them, two along the wall
  (the adhesive's G / t times the node's share of the area) and one across it (E / t times it). Abaqus: `*MPC` BEAM and SPRING2;
  Ansys: MPC184 rigid beams and COMBIN14. A lever of no length needs no link, and the spring joins the shell's node itself.
- The load is the one the state carries, stated in the file's head, applied in one static step with large displacement on, because the
  walls straighten or bend as they are pulled (`damaged_part`, the solve). Our solve holds that pull to the walls' own w alone and takes
  the rest linearly, so the program's answer is not to be the same number; how far apart they lie has not been measured. Where the walls buckle at that load the step is linear, and the head says so: a static
  step would not pass it.

A part with walls bonded face to face is given no model file: the bond there is stated for our shell alone.

**The patch's STEP file** holds one solid a ply: a disc as wide as its step's cut and as thick as the ply, named by its number in the wall,
its angle and its material, the cover's plies after them, where the solve has them in the part's own axes: each lifted off its ledge by the
adhesive's thickness, which is left empty.

Nothing here solves or judges. Lengths in mm, forces in N, stresses in MPa in the files; SI inside.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

from .part_files import (
    FIRST_SYSTEM, FREEDOM_LABELS, _abaqus_comment, _labels, _laminae, abaqus_materials, abaqus_sections, ansys_materials, ansys_sections,
    ansys_systems, material_names, system_angles,
)
from .part_solve import MM, orientation_groups, runs
from .wing_shape import ShapeError, _gmsh, _quiet, name_step_products
from .write_abaqus import number
from .write_ansys import _block, _comment, _real, ascii_text

ENDINGS = {"abaqus": "abaqus.inp", "ansys": "ansys.cdb"}
PATCH_FILE = "patch.step"
NO_LEVER_M = 1e-9  # a lever shorter than this is none: a rigid link of no length has no direction
SAYS = {"undamaged": "the undamaged part", "damaged": "the damaged part with nothing done about it", "repaired": "the part with its patch"}


class DamagedFilesError(ValueError):
    """A state these files cannot state; the sentence says why."""


@dataclass(frozen=True)
class Posed:
    """What a state's solve was given beside its mesh: each support's nodes, every held freedom (node, 0 to 5) and its value, the nodes
    held in axes of their own (rows) and the nodal forces and moments (nodes by 6, global axes, SI) of the loads as stated."""

    supports: dict[str, np.ndarray]
    held: dict[tuple[int, int], float]
    axes: dict[int, np.ndarray]
    forces: np.ndarray


@dataclass(frozen=True)
class _Glue:
    """The adhesive as the files write it: the added nodes' places (m), numbered on from the shell's; the rigid links (shell node, added
    node); the springs (patch's end, wall's end, area m2) and their stiffness per area along and across the wall (Pa/m); its axes."""

    nodes: np.ndarray
    links: list[tuple[int, int]]
    springs: list[tuple[int, int, float, float, float]]
    axes: np.ndarray


@dataclass(frozen=True)
class Stated:
    """One state ready to be written: the shell's corner nodes, elements, setup with plain region names, orientation groups, adhesive,
    held groups, nodal forces at the load carried, that load and whether the step takes large displacement."""

    name: str
    nodes: np.ndarray
    elements: np.ndarray
    region_of: np.ndarray
    group_of: np.ndarray
    groups: list
    setup: object
    places: tuple[str, ...]
    glue: _Glue | None
    supports: dict[str, np.ndarray]
    held: list[tuple[tuple[int, ...], tuple[float, ...], np.ndarray | None, np.ndarray]]
    forces: np.ndarray
    factor: float
    buckles: bool
    largest_mm: float


def _glue_of(glued: Sequence, nodes: np.ndarray) -> _Glue | None:
    if not glued:
        return None
    normal = np.asarray(glued[0].normal, dtype=float)
    if any(one.weights != (1.0, 0.0, 0.0, 0.0) or abs(float(np.dot(one.normal, normal)) - 1) > 1e-9 for one in glued):
        raise DamagedFilesError("The part's walls are bonded face to face, which a damaged part's model files do not state yet")
    across = np.eye(3)[int(np.argmin(np.abs(normal)))]
    first = np.cross(across, normal)
    first /= np.linalg.norm(first)
    added, links, springs = [], [], []

    def end(node: int, lever: float) -> int:
        if abs(lever) <= NO_LEVER_M:
            return node
        added.append(nodes[node] + lever * normal)
        links.append((node, len(nodes) + len(added) - 1))
        return links[-1][1]

    for one in glued:
        springs.append((end(one.node, -one.own_half), end(one.masters[0], one.under_half), one.area, one.shear, one.peel))
    return _Glue(np.array(added), links, springs, np.array([first, np.cross(normal, first), normal]))


def _held_groups(posed: Posed, factor: float) -> list[tuple[tuple[int, ...], tuple[float, ...], np.ndarray | None, np.ndarray]]:
    """The held nodes in groups held alike: the freedoms (1 to 6), their values (m, at the load the file states), the axes, the nodes."""
    by_node: dict[int, list[tuple[int, float]]] = defaultdict(list)
    for (node, freedom), value in posed.held.items():
        by_node[node].append((freedom + 1, factor * value))
    groups: dict[tuple, list] = {}
    for node, holds in sorted(by_node.items()):
        holds.sort()
        own = posed.axes.get(node)
        key = (tuple(holds), None if own is None else tuple(np.round(np.asarray(own)[:2].ravel(), 9)))
        groups.setdefault(key, [own, []])[1].append(node)
    return [(tuple(f for f, _ in holds), tuple(v for _, v in holds), own, np.array(nodes)) for (holds, _), (own, nodes) in groups.items()]


def stated(state) -> Stated:
    """A solved state (`damaged_part.State`) as its files state it, at the load it carries."""
    model, posed = state.site.model, state.posed
    if model.ties:
        raise DamagedFilesError("The part's walls are bonded face to face, which a damaged part's model files do not state yet")
    corners = state.ours.corners
    nodes = np.asarray(model.mesh.nodes[:corners], dtype=float)
    regions = state.site.setup.regions
    setup = replace(state.site.setup, regions=tuple(replace(region, id=f"R{k}") for k, region in enumerate(regions, start=1)))
    groups, group_of = orientation_groups(model.normals, model.region_of, model.wall_of, setup.regions)
    carried = state.carries.get("factor")
    known = carried is not None and math.isfinite(carried) and carried > 0
    factor = float(carried) if known else 1.0
    forces = factor * posed.forces
    for node, own in posed.axes.items():  # both programs read a load at a node with its own axes along those axes
        forces[node] = np.concatenate([own @ forces[node, :3], own @ forces[node, 3:]])
    moved = np.linalg.norm(np.asarray(state.solution.displacement)[:corners, :3], axis=1).max()
    return Stated(state.name, nodes, np.asarray(model.mesh.elements[:, :4]), np.asarray(model.region_of), group_of, groups, setup,
                  tuple(region.id for region in regions), _glue_of(model.glued, nodes), posed.supports, _held_groups(posed, factor), forces,
                  factor, state.buckles is not None, factor * float(moved) / MM)


def _head(this: Stated) -> list[str]:
    step = ("The part's walls buckle at this load, so the step is linear: it does not show the buckling, which needs a step of its own." if this.buckles
            else "One static step with large displacement on.")
    return [f"{SAYS[this.name][0].upper()}{SAYS[this.name][1:]}, at {this.factor:.6g} times the loads of its setup, the load Anisotropy finds it carries. {step}",
            f"At this load Anisotropy's own solve moves its furthest node {this.largest_mm:.4g} mm."]


def _springs_by_size(glue: _Glue) -> list[tuple[float, float, float, list[tuple[int, int]]]]:
    """The springs in sets of one stiffness: the area (m2), the stiffness along and across the wall (N/m) and the pairs of ends."""
    sets: dict[tuple, tuple[float, float, float, list]] = {}
    for a, b, area, shear, peel in glue.springs:
        sets.setdefault((f"{area:.9g}", shear, peel), (area, area * shear, area * peel, []))[3].append((a, b))
    return list(sets.values())


def abaqus_file(this: Stated, title: str) -> str:
    """The state as an Abaqus/Standard input file, in mm, N and MPa (see the module)."""
    names = material_names(this.setup)
    out = ["*Heading", f" {ascii_text(title)[:200]}"]
    out += _abaqus_comment("Written by Anisotropy from its own solve of a damaged part (ADR-0237): the mesh, plies, adhesive, supports and loads it "
                           "solved. Units: mm, N, MPa.")
    for line in _head(this):
        out += _abaqus_comment(line)
    out += _abaqus_comment(f"{len(this.elements)} S4 shells; each element's normal points out of its wall's side A, and each section lists its plies "
                           "from side B up, each with its angle about that normal.")
    out.append("*Node, nset=NALL")
    out += [f"{k}, " + ", ".join(number(float(v) / MM) for v in xyz) for k, xyz in enumerate(this.nodes, start=1)]
    out.append("*Element, type=S4, elset=EALL")
    out += [f"{k}, " + ", ".join(str(n + 1) for n in nodes) for k, nodes in enumerate(this.elements.tolist(), start=1)]
    for region, place in zip(this.setup.regions, this.places, strict=True):
        out += _abaqus_comment(f"Region {region.id}: {place}")
    out += abaqus_materials(this.setup, names) + abaqus_sections(this.groups, this.setup, names)
    if this.glue is not None:
        out += _abaqus_comment("The adhesive: at its middle over each glued node two nodes at one point, one on a rigid link to the patch's node and "
                               "one to the wall's, joined by springs, 1 and 2 along the wall and 3 across it. A spring's force over its area "
                               "is the adhesive's stress there.")
        out.append("*Node, nset=ADHESIVE-NODES")
        out += [f"{k}, " + ", ".join(number(float(v) / MM) for v in xyz) for k, xyz in enumerate(this.glue.nodes, start=len(this.nodes) + 1)]
        out += ["*Orientation, name=ORI-ADHESIVE", ", ".join(number(float(v)) for v in this.glue.axes[:2].ravel()), "3, 0."]
        element = len(this.elements)
        for k, (area, along, over, pairs) in enumerate(_springs_by_size(this.glue), start=1):
            out += _abaqus_comment(f"Adhesive springs {k}: {area / MM**2:.6g} mm2 each")
            for freedom, stiffness in ((1, along), (2, along), (3, over)):
                name = f"ADHESIVE-{k}-{freedom}"
                out.append(f"*Element, type=SPRING2, elset={name}")
                for a, b in pairs:
                    element += 1
                    out.append(f"{element}, {a + 1}, {b + 1}")
                out += [f"*Spring, elset={name}, orientation=ORI-ADHESIVE", f"{freedom}, {freedom}", number(stiffness * MM)]
        if this.glue.links:
            out += ["*MPC", *(f"BEAM, {added + 1}, {node + 1}" for node, added in this.glue.links)]
    for k, (support, nodes) in enumerate(this.supports.items(), start=1):
        out += _abaqus_comment(f"SUPPORT{k}: support {support}") + [f"*Nset, nset=SUPPORT{k}", *_labels(nodes + 1)]
    for k, (_, _, axes, nodes) in enumerate(this.held, start=1):
        out += [f"*Nset, nset=HELD{k}", *_labels(nodes + 1)]
        if axes is not None:
            out += [f"*Transform, nset=HELD{k}, type=R", ", ".join(number(float(v)) for v in np.asarray(axes)[:2].ravel())]
    out.append("*Boundary")
    out += [f"HELD{k}, {first}, {last}" for k, (freedoms, _, _, _) in enumerate(this.held, start=1) for first, last in runs(freedoms)]
    out += ["*Step, name=Load, nlgeom=NO", "*Static"] if this.buckles else ["*Step, name=Load, nlgeom=YES, inc=100", "*Static", "0.25, 1., 1e-05, 1."]
    moved = [f"HELD{k}, {f}, {f}, {number(value / (MM if f <= 3 else 1.0))}" for k, (freedoms, values, _, _) in enumerate(this.held, start=1)
             for f, value in zip(freedoms, values, strict=True) if value]
    if moved:
        out += ["*Boundary", *moved]
    lines = [f"{n + 1}, {d + 1}, {number(float(this.forces[n, d]) / (1.0 if d < 3 else MM))}" for n, d in zip(*np.nonzero(this.forces), strict=True)]
    if lines:
        out += _abaqus_comment("Every load as nodal forces, N, and moments, N mm; at a node with a *Transform along its own axes.") + ["*Cload", *lines]
    out += ["*Output, field, variable=PRESELECT", "*Element Output, directions=YES", "SF,", "*Output, history, variable=PRESELECT",
            "*Node Print, nset=NALL, summary=NO, global=YES, frequency=1000", "U"]
    for k in range(1, len(this.supports) + 1):
        out += [f"*Node Print, nset=SUPPORT{k}, totals=YES, summary=NO, global=YES, frequency=1000", "RF"]
    return "\n".join([*out, "*End Step"]) + "\n"


def ansys_file(this: Stated, title: str) -> str:
    """The state as an Ansys Mechanical APDL input file, in mm, N and MPa (see the module): read it with /INPUT, or run it in batch."""
    table = f"{this.name}-ansys-u"
    names = material_names(this.setup)
    numbers = {key: k for k, key in enumerate(_laminae(this.setup), start=1)}
    out = _comment(f"{title}. Written by Anisotropy from its own solve of a damaged part (ADR-0237): the mesh, plies, adhesive, supports and loads it "
                   "solved. Ansys Mechanical APDL input: read it with /INPUT (File > Read Input from), or run it in batch. Units: mm, N, MPa.")
    for line in _head(this):
        out += _comment(line)
    glue = this.glue
    count = len(this.nodes) + (0 if glue is None else len(glue.nodes))
    out += ["/PREP7", "/TITLE,Damaged part from Anisotropy: " + this.name, "/UNITS,MPA"]
    out += _comment("SHELL181, the four-node layered shell, with full integration and incompatible modes, results kept through every layer.")
    out += ["ET,1,181", "KEYOPT,1,3,2", "KEYOPT,1,8,2", f"NBLOCK,6,SOLID,{count:10d},{count:10d}", "(3i9,6e21.13e3)"]
    placed = this.nodes if glue is None or not len(glue.nodes) else np.vstack([this.nodes, glue.nodes])
    out += [f"{k:9d}{0:9d}{0:9d}" + "".join(_real(float(v) / MM) for v in xyz) for k, xyz in enumerate(placed, start=1)]
    out.append("N,R5.3,LOC,       -1,")
    out += _comment("One coordinate system for each orientation group: x its 0 degree direction, z the normal out of side A. Each element takes its "
                    "group's as its element system (ESYS), so a layer's angle is the ply's.")
    out += ansys_systems(this.groups) + ansys_materials(this.setup, names)
    for region, place in zip(this.setup.regions, this.places, strict=True):
        out += _comment(f"Region {region.id}: {place}")
    out += ansys_sections(this.setup, numbers)
    out += [f"EBLOCK,19,SOLID,{len(this.elements):10d},{len(this.elements):10d}", "(19i10)"]
    for e, nodes in enumerate(this.elements.tolist()):
        section = int(this.region_of[e])
        fields = [numbers[this.setup.regions[section].plies[-1].material], 1, 1, section + 1, FIRST_SYSTEM + int(this.group_of[e]), 0, 0, 0, 4, 0,
                  e + 1, *(n + 1 for n in nodes)]
        out.append("".join(f"{value:10d}" for value in fields))
    out.append("-1")
    system = FIRST_SYSTEM + len(this.groups)
    if glue is not None:
        out += _comment("The adhesive: at its middle over each glued node two nodes at one point, one on a rigid beam (MPC184) to the patch's node and "
                        "one to the wall's, joined by springs (COMBIN14) along their nodal axes, x and y along the wall and z across it. A "
                        "spring's force over its area is the adhesive's stress there.")
        a, b, c = system_angles(glue.axes[0], glue.axes[2])
        ends = sorted({end for a_, b_, *_ in glue.springs for end in (a_, b_)})
        out += [f"LOCAL,{system},0,0.,0.,0.,{number(a)},{number(b)},{number(c)}", f"CMBLOCK,N_ADHESIVE,NODE,{len(ends):10d}", "(8i10)",
                *_block([n + 1 for n in ends]), "CMSEL,S,N_ADHESIVE", "NROTAT,ALL", "ALLSEL,ALL", "CSYS,0",
                "ET,2,184", "KEYOPT,2,1,1", *(f"ET,{2 + f},14\nKEYOPT,{2 + f},2,{f}" for f in (1, 2, 3))]
        system += 1
        if glue.links:
            out += ["TYPE,2", *(f"E,{node + 1},{added + 1}" for node, added in glue.links)]
        for k, (area, along, over, pairs) in enumerate(_springs_by_size(glue), start=1):
            out += _comment(f"Adhesive springs {k}: {area / MM**2:.6g} mm2 each")
            for freedom, stiffness in ((1, along), (2, along), (3, over)):
                real = 1 + 3 * (k - 1) + freedom
                out += [f"R,{real},{number(stiffness * MM)}", f"TYPE,{2 + freedom}", f"REAL,{real}", *(f"E,{a_ + 1},{b_ + 1}" for a_, b_ in pairs)]
    components = [(f"N_SUPPORT{k}", nodes) for k, nodes in enumerate(this.supports.values(), start=1)]
    components += [(f"N_HELD{k}", nodes) for k, (_, _, _, nodes) in enumerate(this.held, start=1)]
    for name, nodes in components:
        out += [f"CMBLOCK,{name},NODE,{len(nodes):10d}", "(8i10)", *_block([int(n) + 1 for n in nodes])]
    for k, (_, _, axes, _) in enumerate(this.held, start=1):
        if axes is not None:
            a, b, c = system_angles(np.asarray(axes)[0], np.asarray(axes)[2])
            out += [f"LOCAL,{system},0,0.,0.,0.,{number(a)},{number(b)},{number(c)}", f"CMSEL,S,N_HELD{k}", "NROTAT,ALL", "ALLSEL,ALL", "CSYS,0"]
            system += 1
    out += [f"D,N_HELD{k},{FREEDOM_LABELS[f - 1]},{number(value / (MM if f <= 3 else 1.0))}"
            for k, (freedoms, values, _, _) in enumerate(this.held, start=1) for f, value in zip(freedoms, values, strict=True)]
    labels = ("FX", "FY", "FZ", "MX", "MY", "MZ")
    lines = [f"F,{n + 1},{labels[d]},{number(float(this.forces[n, d]) / (1.0 if d < 3 else MM))}" for n, d in zip(*np.nonzero(this.forces), strict=True)]
    if lines:
        out += _comment("Every load as nodal forces, N, and moments, N mm; at a turned node along its own axes.") + lines
    out += ["FINISH", "/SOLU", "ANTYPE,STATIC"]
    out += ["NLGEOM,OFF"] if this.buckles else ["NLGEOM,ON", "AUTOTS,ON", "NSUBST,4,100,1"]
    out += ["OUTRES,ALL,LAST", "SOLVE", "FINISH"]
    out += _comment(f"Each support's reactions, then every node's displacement in the global axes, written to {table}.txt.")
    out += ["/POST1", "SET,LAST", "RSYS,0"]
    for k in range(1, len(this.supports) + 1):
        out += [f"CMSEL,S,N_SUPPORT{k}", "PRRSOL", "ALLSEL,ALL"]
    out += [f"NN = {len(this.nodes)}", "*DIM,UU,ARRAY,NN,3", *(f"*VGET,UU(1,{k}),NODE,1,U,{axis}" for k, axis in enumerate("XYZ", start=1)),
            f"*CFOPEN,'{table}','txt'", "*VWRITE,SEQU,UU(1,1),UU(1,2),UU(1,3)", "(F10.0,3E24.15)", "*CFCLOS", "FINISH"]
    return "\n".join(out) + "\n"


def write_model_files(state, folder: Path) -> dict[str, Path]:
    """Both files of a state into `folder`, by program. Raises `DamagedFilesError` where they cannot state it."""
    this = stated(state)
    title = f"A damaged part, {this.name}"
    written = {}
    for program, write in (("abaqus", abaqus_file), ("ansys", ansys_file)):
        path = folder / f"{this.name}-{ENDINGS[program]}"
        path.write_text(write(this, title), encoding="ascii", newline="\n")
        written[program] = path
    return written


@dataclass(frozen=True)
class PatchPly:
    """One ply of the patch as its file holds it: its name, its radius, and its two faces' heights over the wall's drawn surface along
    the normal out of side A (mm)."""

    name: str
    radius_mm: float
    from_mm: float
    to_mm: float


def patch_plies(patch: dict, wall_thickness_mm: float) -> list[PatchPly]:
    """The patch's plies as discs, from the answer's own words for it (`damaged_part.patch_answer`): the deepest step's last, the cover's
    after them, each where the solve has it, off its ledge by the adhesive's thickness."""
    side = 1.0 if patch["cut_from"] == "side_a" else -1.0
    face = wall_thickness_mm / 2 + patch["adhesive"]["thickness_mm"]
    out, depth = [], 0.0
    for step in patch["each_step"]:
        for ply in step["plies"]:
            thick = ply["thickness_mm"]
            out.append(PatchPly(f"Ply {ply['ply']}, {ply['angle_degrees']:g} deg, {ply['material']}, step {step['step']}", step["outer_radius_mm"],
                                side * (face - depth), side * (face - depth - thick)))
            depth += thick
    cover, height = patch["cover"], 0.0
    if cover:
        thick, material = cover["ply_thickness_mm"], cover["material"]
        for k, angle in enumerate(cover["angles_degrees"], start=1):
            out.append(PatchPly(f"Cover ply {k}, {angle:g} deg, {material}", patch["with_cover_mm"] / 2, side * (face + height), side * (face + height + thick)))
            height += thick
    return out


def write_patch_step(plies: Sequence[PatchPly], centre_mm: Sequence[float], normal: Sequence[float], path: Path) -> Path:
    """The patch's plies as solids in one STEP file, mm, in the part's own axes: `centre_mm` the damage's middle on the wall's drawn surface,
    `normal` the wall's out of side A."""
    gmsh = _gmsh()
    normal = np.asarray(normal, dtype=float) / np.linalg.norm(normal)
    owned = not gmsh.isInitialized()
    if owned:
        gmsh.initialize()
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.option.setNumber("General.Verbosity", 0)
        gmsh.model.add("patch")
        occ = gmsh.model.occ
        for ply in plies:
            low, high = min(ply.from_mm, ply.to_mm), max(ply.from_mm, ply.to_mm)
            occ.addCylinder(*(np.asarray(centre_mm, dtype=float) + low * normal), *((high - low) * normal), ply.radius_mm)
        occ.synchronize()
        if len(gmsh.model.getEntities(3)) != len(plies):
            raise ShapeError("The patch's plies were not all built")
        with _quiet():  # OpenCASCADE's STEP writer prints its transfer statistics to the terminal
            gmsh.write(str(path))
        name_step_products(path, "Stepped patch", [ascii_text(ply.name) for ply in plies])
    finally:
        if owned:
            gmsh.finalize()
        else:
            gmsh.model.remove()
    return path
