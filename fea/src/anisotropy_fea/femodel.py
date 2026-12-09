"""The complete, solver-neutral finite element model built from a spec and a mesh (ADR-0030).

Everything a deck needs is decided here once, in SI: the material definition, the section with its plies,
the orientation angles, reference points and couplings for coupled grips, every boundary condition, every
load, the probe sets, and the header lines that say where the numbers came from. The writers only format it.

A bending coupon (ADR-0053) rests on two support lines where w is held, is pushed by the loading nose line(s) with a
prescribed w or a total force spread evenly along them (ADR-0089 amendment 10), and is pinned in its plane at the centre node of each support line (both in-plane directions at the left
support, the across direction at the right), which removes the in-plane rigid motions without restraining the coupon's
Poisson contraction or its length change.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import numpy as np

from . import __version__ as package_version
from .units import deck_units_of
from .mesher import Mesh2D, gmsh_open_hole_plate, structured_dogbone, structured_rectangle
from .spec import (BENDING_KINDS, DEFAULT_NAMES, PLATE_KINDS, CouponSpec, Load, MaterialDefinition, SpecError, coupon_card, edge_regions,
                   fibre_angle, fibre_angles, full_angles, is_isotropic, mesh_counts, node_lines, outline_of, region_bounds, row_coordinates,
                   spec_material, spec_ply_thicknesses)

STEP_NAME = "Step-1"
CARD_IN_HEADING = ("Coupon", "Test", "Standard", "Specimen", "Tabs", "Strain measurement", "Size from", "Team's model", "Test data")  # the rest of the card is in the heading already


@dataclass(frozen=True)
class PlyDefinition:
    thickness_m: float
    angle_deg: float  # as the coupon states it, from the length axis (ADR-0065): what a deck's layer line and every label carry
    material: str
    name: str
    fibre_deg: float  # the engine's angle from global x (ADR-0004), the stated angle plus 90 brought into (-90, 90]: the physics


@dataclass(frozen=True)
class SectionDefinition:
    elset: str
    layup: str  # the composite layup's name in an Abaqus deck
    plies: tuple[PlyDefinition, ...]  # the full stack, bottom-first
    symmetric: bool
    listed: tuple[PlyDefinition, ...]  # what a deck lists: the lower half when symmetric, else the full stack
    homogeneous: bool = False  # one isotropic material (ADR-0075): a homogeneous shell section of the one layer's thickness, no layup


@dataclass(frozen=True)
class ReferencePoint:
    set_name: str  # the single-node set that names it in boundary conditions
    label: int  # assembly-level node label
    xy: tuple[float, float]


@dataclass(frozen=True)
class CouplingDefinition:
    name: str
    reference_set: str
    node_set: str  # the coupled nodes


@dataclass(frozen=True)
class BoundaryDefinition:
    target: str  # a node set name
    dof_first: int
    dof_last: int
    value: float = 0.0  # metres for dofs 1 to 3


@dataclass(frozen=True)
class LoadDefinition:
    target: str  # a node set name or Instance.label
    dof: int
    value: float  # newtons


@dataclass(frozen=True)
class PressureDefinition:
    elset: str  # an element set name
    value: float  # Pa, positive against the plate's normal: pressing on its top face (ADR-0053; the deck writers state it in each solver's own sign)
    # a pressure that varies over its region (ADR-0054 amendment 2): its distribution's name, value is its peak, and each element of the region
    # (mesh index) with its own uniform pressure, the distribution's mean over the element; the writers give every element its own line
    distribution: str = "uniform"
    elements: tuple[int, ...] = ()
    values: tuple[float, ...] = ()

    @property
    def varies(self) -> bool:
        return bool(self.elements)


@dataclass(frozen=True)
class FEModel:
    spec: CouponSpec
    mesh: Mesh2D
    material: MaterialDefinition
    section: SectionDefinition
    orientation_angles: tuple[float, ...]  # the distinct stated ply angles, for solvers that orient per ply: each names one orientation
    orientation_fibres: tuple[float, ...]  # the fibre angle from global x of each entry of orientation_angles: what the orientation's axes are
    reference_points: tuple[ReferencePoint, ...]
    couplings: tuple[CouplingDefinition, ...]
    boundaries: tuple[BoundaryDefinition, ...]
    loads: tuple[LoadDefinition, ...]
    probe_nodes: dict[str, int]  # probe name -> mesh node index
    probe_elements: dict[str, int]  # probe name -> mesh element index
    heading: tuple[str, ...]
    instance: str  # from the spec's [names], or DEFAULT_NAMES
    part: str
    pins: dict[str, int] = field(default_factory=dict)  # single-node sets that pin a bending coupon in its plane: set name -> mesh node index
    pressures: tuple[PressureDefinition, ...] = ()  # a plate's pressures (ADR-0054)

    @property
    def node_sets(self) -> dict[str, np.ndarray]:
        sets = dict(self.mesh.node_sets)
        if self.plate:
            sets["Face"] = np.arange(self.mesh.node_count)  # the whole face as a node set too, so a support may hold every node
        for name, index in self.pins.items():
            sets[name] = np.array([index])
        for name, index in self.probe_nodes.items():
            sets[f"Probe-{name}"] = np.array([index])
        return sets

    @property
    def plate(self) -> bool:
        return self.spec.kind in PLATE_KINDS

    @property
    def bending(self) -> bool:
        """Whether the model exercises the flat shell: a bending kind, or a plate that is loaded, pushed or held with a value out of its plane."""
        if self.spec.kind in BENDING_KINDS:
            return True
        if self.plate:
            return bool(self.pressures) or any(ld.dof >= 3 for ld in self.loads) or any(b.value != 0.0 and b.dof_first >= 3 for b in self.boundaries)
        return False

    @property
    def support_sets(self) -> tuple[str, ...]:
        """The node sets whose reaction a deck prints and a record compares: the two grips of an in-plane coupon (reference points when
        coupled), the supports and the loading nose(s) of a bending coupon, the supports of a plate in the order the spec lists them. A
        nose pushed by a force is loaded, not held, so it has no reaction to compare (ADR-0089 amendment 10): its supports alone answer."""
        if self.spec.kind in BENDING_KINDS:
            held = self.spec.loading is None or self.spec.loading.control == "displacement"
            return tuple(name for name in node_lines(self.spec) if held or not name.startswith("Nose"))
        if self.plate:
            return tuple(dict.fromkeys(s.region for s in self.spec.supports))
        driven = {coupling.node_set: coupling.reference_set for coupling in self.couplings}  # a coupled grip answers at its reference point
        return tuple(driven.get(name, name) for name in ("Grip-Top", "Grip-Bottom"))

    @property
    def reaction_set(self) -> str:
        """The grip of an in-plane coupon that carries the reaction: the moving one under displacement control, the held one under a force."""
        return self.support_sets[0 if self.spec.loading.control == "displacement" else 1]

    @property
    def nose_sets(self) -> tuple[str, ...]:
        return tuple(name for name in node_lines(self.spec) if name.startswith("Nose")) if self.bending else ()

    @property
    def element_sets(self) -> dict[str, np.ndarray]:
        sets = dict(self.mesh.element_sets)
        if self.plate:
            sets["Face"] = np.arange(self.mesh.element_count)
        for name, index in self.probe_elements.items():
            sets[f"Probe-{name}"] = np.array([index])
        return sets


def mesh_for_spec(spec: CouponSpec) -> Mesh2D:
    """The mesh the spec asks for: a structured rectangle, or Gmsh's O-grid for the open-hole coupon. A bending coupon is a structured
    rectangle with a node row on each support and nose line (`spec.node_lines`)."""
    if not spec.si:
        raise SpecError("mesh_for_spec needs the spec in SI (load_spec)")
    g = spec.geometry
    if spec.kind in BENDING_KINDS:
        nx, ny = mesh_counts(spec)
        return structured_rectangle(g.width, g.length, nx, ny, spec.mesh.element_order, node_rows=node_lines(spec), ys=row_coordinates(spec))
    bands = {}
    node_bands = {}
    boxes = {r.name: (r.x0, r.x1, r.y0, r.y1) for r in spec.regions} or None
    if g.tab_length:
        bands = {"Tab-Bottom": (0.0, g.tab_length), "Gauge": (g.tab_length, g.length - g.tab_length), "Tab-Top": (g.length - g.tab_length, g.length)}
        if spec.grips is not None and spec.grips.region == "tabs":
            # the whole tab is gripped: every node within tab_length of an end belongs to that grip set (as the team's decks do)
            node_bands = {"Grip-Bottom": (0.0, g.tab_length), "Grip-Top": (g.length - g.tab_length, g.length)}
        if spec.kind in PLATE_KINDS:  # a plate's tabs are regions: their nodes and their elements
            node_bands = {"Tab-Bottom": (0.0, g.tab_length), "Tab-Top": (g.length - g.tab_length, g.length)}
    if spec.mesh.mesher == "gmsh":
        hole = spec.mesh.hole
        return plate_sets(gmsh_open_hole_plate(g.width, g.length, g.hole_diameter, spec.mesh.element_size, hole.circumferential, hole.radial_layers,
                                               hole.ring_ratio, hole.growth, order=spec.mesh.element_order, tab_length=g.tab_length or 0.0,
                                               node_rows=node_lines(spec), element_bands=bands, node_bands=node_bands, boxes=boxes), spec)
    nx, ny = mesh_counts(spec)
    outline = outline_of(spec)
    if outline is not None:
        return structured_dogbone(g.width, g.length, outline.width_at, nx, ny, spec.mesh.element_order, node_rows=node_lines(spec),
                                  element_bands=bands, node_bands=node_bands, ys=row_coordinates(spec))
    return plate_sets(structured_rectangle(g.width, g.length, nx, ny, spec.mesh.element_order, node_rows=node_lines(spec), element_bands=bands,
                                           node_bands=node_bands, ys=row_coordinates(spec), boxes=boxes), spec)


def plate_sets(mesh: Mesh2D, spec: CouponSpec) -> Mesh2D:
    """A plate names its end rows Edge-Bottom and Edge-Top (ADR-0054), beside the mesher's Grip-Bottom and Grip-Top; a coupon's mesh is unchanged."""
    if spec.kind in PLATE_KINDS:
        mesh.node_sets["Edge-Bottom"] = mesh.node_sets["Grip-Bottom"]
        mesh.node_sets["Edge-Top"] = mesh.node_sets["Grip-Top"]
    return mesh


def section_shear_stiffness(model: "FEModel") -> np.ndarray:
    """The section's transverse shear stiffness H (2, 2) for [gamma_xz, gamma_yz] in global axes, SI, by the rule the kernel applies to a
    section that states none (`mesh.shear_stiffness_of_plies`, ADR-0053 amendment 3): the decks write it, so the files state the
    shell we solve. An isotropic material takes G13 = G23 = G. The rule is evaluated in the laminate's own axes, its 0 degree direction
    along the coupon's length (ADR-0065, ADR-0053 amendment 7), a quarter turn from global x."""
    from .mesh import ply_shear_moduli, shear_stiffness_of_plies  # the kernel's own rule; mesh imports nothing from here
    from .spec import LENGTH_AXIS_ROTATION_DEG, spec_plies

    plies = spec_plies(model.spec)
    m = model.material
    moduli = (m.G12, m.G12) if m.isotropic else (m.G13, m.G23)
    return shear_stiffness_of_plies(plies, [ply_shear_moduli(moduli, ply.angle_deg) for ply in plies], LENGTH_AXIS_ROTATION_DEG)


def laminate_section(spec: CouponSpec) -> tuple[MaterialDefinition, SectionDefinition]:
    """The model's material and its one section from the spec, with no mesh: the plies in order, each with its own thickness (ADR-0046 amendment 10).
    The model takes them from here, and so does the shape a CAD program opens (`coupon_shape`, ADR-0146), which needs no mesh."""
    if not spec.si:
        raise SpecError("the section is built from a spec in SI (load_spec)")
    material = spec_material(spec)
    thicknesses = spec_ply_thicknesses(spec)
    angles = full_angles(spec)
    fibres = fibre_angles(spec)
    names = spec.names.model_dump() if spec.names is not None else DEFAULT_NAMES
    plies = tuple(PlyDefinition(thickness, angle, material.name, f"Ply-{k}", fibre)
                  for k, (thickness, angle, fibre) in enumerate(zip(thicknesses, angles, fibres), start=1))
    symmetric = spec.layup is not None and spec.layup.symmetric
    listed = plies[: len(spec.layup.angles)] if symmetric else plies
    return material, SectionDefinition(elset=names["section_set"], layup=names["layup"], plies=plies, symmetric=symmetric, listed=listed,
                                       homogeneous=is_isotropic(spec))


def build_model(spec: CouponSpec, mesh: Mesh2D | None = None) -> FEModel:
    if not spec.si:
        raise SpecError("build_model needs the spec in SI (load_spec)")
    mesh = mesh if mesh is not None else mesh_for_spec(spec)
    material, section = laminate_section(spec)
    thicknesses, angles, fibres = spec_ply_thicknesses(spec), full_angles(spec), fibre_angles(spec)  # as the section holds them, for the notes below
    thickness = thicknesses[0]
    names = spec.names.model_dump() if spec.names is not None else DEFAULT_NAMES
    orientation_angles = tuple(sorted(set(angles)))
    orientation_fibres = tuple(fibre_angle(angle) for angle in orientation_angles)
    probe_nodes = {name: mesh.nearest_node(point) for name, point in spec.probes.nodes.items()}
    probe_elements = {name: mesh.nearest_element(point) for name, point in spec.probes.elements.items()}

    g, loading = spec.geometry, spec.loading
    reference_points: tuple[ReferencePoint, ...] = ()
    couplings: tuple[CouplingDefinition, ...] = ()
    boundaries: list[BoundaryDefinition] = []
    loads: list[LoadDefinition] = []
    pressures: list[PressureDefinition] = []
    pins: dict[str, int] = {}
    if spec.kind in PLATE_KINDS:
        edges = edge_regions(spec)
        available = set(mesh.node_sets) | {"Face"}
        for support in spec.supports:
            if support.region not in available or (support.region != "Face" and mesh.node_sets[support.region].size == 0):
                raise SpecError(f"region {support.region!r} holds no node on this mesh")
            boundaries += [BoundaryDefinition(support.region, dof, dof, support.value) for dof in sorted(support.dofs)]
        for load in spec.loads:
            if load.pressure is not None:
                pressures.append(pressure_definition(spec, mesh, load))
            elif load.region in edges:
                loads += consistent_edge_loads(mesh, load.region, load.dof, load.total, instance=names["instance"])
            else:
                elements = np.arange(mesh.element_count) if load.region == "Face" else mesh.element_sets[load.region]
                loads += consistent_area_loads(mesh, elements, load.dof, load.total, instance=names["instance"])
    elif spec.kind in BENDING_KINDS:
        lines = node_lines(spec)
        pins = {"Pin-Left": mesh.nearest_node((g.width / 2, lines["Support-Left"])), "Pin-Right": mesh.nearest_node((g.width / 2, lines["Support-Right"]))}
        boundaries += [BoundaryDefinition("Support-Left", 3, 3), BoundaryDefinition("Support-Right", 3, 3),
                       BoundaryDefinition("Pin-Left", 1, 2), BoundaryDefinition("Pin-Right", 1, 1)]
        noses = [name for name in lines if name.startswith("Nose")]
        if loading.control == "displacement":
            boundaries += [BoundaryDefinition(name, 3, 3, loading.value) for name in noses]
        else:  # a total force along z, shared equally by the nose lines and spread evenly across the width (ADR-0089 amendment 10)
            for name in noses:
                loads += consistent_edge_loads(mesh, name, 3, loading.value / len(noses), instance=names["instance"])
    elif spec.grips.kind == "coupling":
        reference_points = (ReferencePoint("RF-Bottom", 1, (g.width / 2, 0.0)), ReferencePoint("RF-Top", 2, (g.width / 2, g.length)))
        couplings = (CouplingDefinition("Grip-Bottom", "RF-Bottom", "Grip-Bottom"), CouplingDefinition("Grip-Top", "RF-Top", "Grip-Top"))
        boundaries.append(BoundaryDefinition("RF-Bottom", 1, 6))
        boundaries += [BoundaryDefinition("RF-Top", 1, 1), BoundaryDefinition("RF-Top", 3, 6)]
        if loading.control == "displacement":
            boundaries.append(BoundaryDefinition("RF-Top", 2, 2, loading.value))
        else:
            loads.append(LoadDefinition("RF-Top", 2, loading.value))
    elif loading.control == "force" and loading.rigid_grip:
        # a gripped tab under a force (ADR-0030 amendment 7): the bottom grip held node by node, the top grip's nodes moving together, driven by
        # one reference point that carries the force; the same model as coupled grips under a force, with a reaction a CalculiX deck can print
        reference_points = (ReferencePoint("RF-Top", 1, (g.width / 2, g.length)),)
        couplings = (CouplingDefinition("Grip-Top", "RF-Top", "Grip-Top"),)
        boundaries.append(BoundaryDefinition("Grip-Bottom", 1, 6))
        boundaries += [BoundaryDefinition("RF-Top", 1, 1), BoundaryDefinition("RF-Top", 3, 6)]
        loads.append(LoadDefinition("RF-Top", 2, loading.value))
    else:
        boundaries.append(BoundaryDefinition("Grip-Bottom", 1, 6))
        boundaries += [BoundaryDefinition("Grip-Top", 1, 1), BoundaryDefinition("Grip-Top", 3, 6)]
        if loading.control == "displacement":
            boundaries.append(BoundaryDefinition("Grip-Top", 2, 2, loading.value))
        else:
            loads += consistent_edge_loads(mesh, "Grip-Top", 2, loading.value, instance=names["instance"])

    heading = (
        f"Generated by anisotropy_fea {package_version} from spec {Path(spec.source_path).name if spec.source_path else '<text>'} "
        f"(sha256 {spec.source_sha256[:16]}); do not edit by hand.",
        f"{spec.title}",
        *[f"{label}: {value}" for label, value in coupon_card(spec) if label in CARD_IN_HEADING],
        f"kind {spec.kind}; length {g.length:g} m, width {g.width:g} m" + (f", tabs {g.tab_length:g} m" if g.tab_length else "")
        + (f", central hole of diameter {g.hole_diameter:g} m" if g.hole_diameter else "")
        + (f", dog-bone: narrow section {g.dogbone.narrow_width:g} m wide over {g.dogbone.narrow_length:g} m, fillet radius {g.dogbone.radius:g} m"
           + (f", outer radius {g.dogbone.outer_radius:g} m" if g.dogbone.outer_radius is not None else "") if g.dogbone is not None else ""),
        f"mesh {mesh.mesher}, {mesh.element_count} elements of order {mesh.order}, {mesh.node_count} nodes",
        (f"no layup: one isotropic material, {thickness:g} m thick, in a homogeneous shell section whose axis 1 is the length axis" if is_isotropic(spec) else
         f"layup bottom-first {angles}" + (" (listed as the symmetric half)" if spec.layup.symmetric else "")
         + f" from the length axis (fibres from x: {fibres}), "
         + (f"ply thickness {thickness:g} m" if len(set(thicknesses)) == 1 else f"ply thicknesses {[float(f'{t:g}') for t in thicknesses]} m")),
        f"material {material.name}: {material.source}; rights class {material.rights}",
        *[f"  {line}" for line in material.citation_lines],
        (f"isotropic: E {material.E1:g}, nu {material.nu12:g}, G = E / (2 (1 + nu)) = {material.G12:g} (SI)" if material.isotropic else
         f"out-of-plane constants: G13 {material.G13:g}, G23 {material.G23:g}, E3 {material.E3:g}, nu13 {material.nu13:g}, nu23 {material.nu23:g} (SI; "
         + ("transverse isotropy stated in the spec" if spec.material.transverse.transverse_isotropy else "given in the spec") + ")"
         + ("; nu13 = nu23 = 0 written for plane stress, as Abaqus LAMINA and our kernel assume (plane_stress = true in the spec)" if material.plane_stress else "")),
        (plate_words(spec) if spec.kind in PLATE_KINDS else
         f"supports at y = {g.overhang:g} and {g.length - g.overhang:g} m (w held along the row; the centre node of each row pins the in-plane motion), "
         f"loading nose{'s' if spec.kind == 'four_point_bending' else ''} at y = "
         + ", ".join(f"{y:g}" for name, y in node_lines(spec).items() if name.startswith("Nose"))
         + (f" m moved {loading.value:g} m along z" if loading.control == "displacement"
            else f" m pushed by {loading.value:g} N along z in all, spread evenly across the width")
         if spec.kind in BENDING_KINDS else
         f"grips {spec.grips.kind} on the {'end node rows' if spec.grips.region == 'line' else 'whole tab regions'}; "
         f"loading {loading.control} {loading.value:g} " + ("m" if loading.control == "displacement" else "N")
         + ("; the top grip moves as one, its reference point carrying the force" if loading.rigid_grip else "")),
        f"units of this deck: {deck_units_of(spec.units)}" + (f" (the coupon is stated in {spec.units})" if deck_units_of(spec.units) != spec.units else ""),
    )
    return FEModel(spec=spec, mesh=mesh, material=material, section=section, orientation_angles=orientation_angles, orientation_fibres=orientation_fibres,
                   reference_points=reference_points, couplings=couplings, boundaries=tuple(boundaries), loads=tuple(loads),
                   probe_nodes=probe_nodes, probe_elements=probe_elements, heading=heading, instance=names["instance"], part=names["part"], pins=pins,
                   pressures=tuple(pressures))


GAUSS_3 = ((-0.7745966692414834, 5.0 / 9.0), (0.0, 8.0 / 9.0), (0.7745966692414834, 5.0 / 9.0))  # three-point Gauss rule on [-1, 1]


def element_means(mesh: Mesh2D, elements: np.ndarray, value_at: Callable[[np.ndarray, np.ndarray], np.ndarray]) -> np.ndarray:
    """The mean of `value_at(x, y)` over each element listed (SI), on the bilinear map of its four corners with 3 x 3 Gauss points: the
    uniform pressure that puts the same total force on the element as the varying one (ADR-0054 amendment 2)."""
    corners = mesh.xy[np.asarray(mesh.corners)[elements]]  # (ne, 4, 2)
    total = np.zeros(len(elements))
    area = np.zeros(len(elements))
    for xi, wx in GAUSS_3:
        for eta, wy in GAUSS_3:
            N = 0.25 * np.array([(1 - xi) * (1 - eta), (1 + xi) * (1 - eta), (1 + xi) * (1 + eta), (1 - xi) * (1 + eta)])
            dxi = 0.25 * np.array([-(1 - eta), 1 - eta, 1 + eta, -(1 + eta)])
            deta = 0.25 * np.array([-(1 - xi), -(1 + xi), 1 + xi, 1 - xi])
            xy = np.einsum("i,eij->ej", N, corners)
            jx, jy = np.einsum("i,eij->ej", dxi, corners), np.einsum("i,eij->ej", deta, corners)
            det = jx[:, 0] * jy[:, 1] - jx[:, 1] * jy[:, 0]
            total += wx * wy * det * value_at(xy[:, 0], xy[:, 1])
            area += wx * wy * det
    return total / area


def pressure_definition(spec: CouponSpec, mesh: Mesh2D, load: Load) -> PressureDefinition:
    """A spec's pressure on its region: one value for a uniform pressure; for a varying one (ADR-0054 amendment 2), each element of the
    region with the distribution's mean over it (`element_means`), which it carries as its own uniform pressure, so the total force is
    right on every mesh. "sine" is p sin(pi (x - x0)/(x1 - x0)) sin(pi (y - y0)/(y1 - y0)) over the region's rectangle: p at its middle,
    nothing on its sides."""
    if load.distribution == "uniform":
        return PressureDefinition(load.region, load.pressure)
    if load.distribution != "sine":
        raise SpecError(f"a pressure's distribution is uniform or sine, not {load.distribution!r}")
    elements = np.arange(mesh.element_count) if load.region == "Face" else np.asarray(mesh.element_sets[load.region], dtype=int)
    x0, x1, y0, y1 = region_bounds(spec, load.region)

    def sine(x: np.ndarray, y: np.ndarray) -> np.ndarray:
        return load.pressure * np.sin(np.pi * (x - x0) / (x1 - x0)) * np.sin(np.pi * (y - y0) / (y1 - y0))
    values = element_means(mesh, elements, sine)
    return PressureDefinition(load.region, load.pressure, "sine", tuple(int(e) for e in elements), tuple(float(v) for v in values))


def plate_words(spec: CouponSpec) -> str:
    """A plate's supports and loads in one line, SI, for a deck's heading."""
    held = "; ".join(f"{s.region} dofs {','.join(str(d) for d in s.dofs)}" + (f" = {s.value:g}" if s.value else "") for s in spec.supports)
    loads = "; ".join(f"{ld.region} " + (f"pressure {ld.pressure:g} Pa" + (" at the middle of a double half-sine over the region" if ld.distribution == "sine" else "")
                                         if ld.pressure is not None else f"dof {ld.dof} total {ld.total:g} N") for ld in spec.loads)
    return f"plate: supports {held}" + (f"; loads {loads}" if loads else "")


def consistent_area_loads(mesh: Mesh2D, elements: np.ndarray, dof: int, total: float, instance: str) -> list[LoadDefinition]:
    """A uniform traction over the elements named, as consistent nodal loads summing to `total`: each four-node element gives a quarter of its
    area to each corner node (the bilinear element's consistent load for a uniform traction), and eight-node elements the serendipity weights
    (-1/12 at the corners, 1/3 at the midsides); the weights are scaled so their sum is the total force."""
    weights: dict[int, float] = {}
    for e in np.asarray(elements, dtype=int).tolist():
        nodes = mesh.corners[e]
        p = mesh.xy[nodes]
        area = 0.5 * abs(sum(p[i, 0] * p[(i + 1) % 4, 1] - p[(i + 1) % 4, 0] * p[i, 1] for i in range(4)))
        if mesh.midside is None:
            for node in nodes.tolist():
                weights[node] = weights.get(node, 0.0) + 0.25 * area
        else:
            for node in nodes.tolist():
                weights[node] = weights.get(node, 0.0) - area / 12.0
            for node in mesh.midside[e].tolist():
                weights[node] = weights.get(node, 0.0) + area / 3.0
    if not weights:
        raise SpecError("the region holds no element to load")
    scale = total / sum(weights.values())
    return [LoadDefinition(f"{instance}.{node + 1}", dof, w * scale) for node, w in sorted(weights.items())]


def consistent_edge_loads(mesh: Mesh2D, node_set: str, dof: int, total: float, instance: str) -> list[LoadDefinition]:
    """A uniform traction along the straight edge formed by a node set, as consistent nodal loads summing to `total`.

    Each element edge of length a carries weights [1/2, 1/2] on its corner nodes (4-node elements) or
    [1/6, 2/3, 1/6] on corner, midside, corner (8-node elements). Weights are accumulated per node and scaled so
    their sum is the total force, which also makes the loads exact for any element lengths.
    """
    members = set(mesh.node_sets[node_set].tolist())
    weights: dict[int, float] = {}
    for e, nodes in enumerate(mesh.corners):
        for k in range(4):
            a, b = int(nodes[k]), int(nodes[(k + 1) % 4])
            if a in members and b in members:
                length = float(np.linalg.norm(mesh.xy[a] - mesh.xy[b]))
                if mesh.midside is None:
                    for node, w in ((a, 0.5), (b, 0.5)):
                        weights[node] = weights.get(node, 0.0) + w * length
                else:
                    m = int(mesh.midside[e, k])
                    for node, w in ((a, 1.0 / 6.0), (m, 2.0 / 3.0), (b, 1.0 / 6.0)):
                        weights[node] = weights.get(node, 0.0) + w * length
    if not weights:
        raise SpecError(f"node set {node_set!r} forms no element edge to load")
    scale = total / sum(weights.values())
    return [LoadDefinition(f"{instance}.{node + 1}", dof, w * scale) for node, w in sorted(weights.items())]
