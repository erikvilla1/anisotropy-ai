"""A part's flat walls solved as solid layers in CalculiX (ADR-0201, slice F3a of the FEA agent).

A shell stands for a wall much wider than it is thick: it takes the stress through the thickness to be nil (sigma_33) or of a set shape
(the transverse shears), which is what lets it be one element through the laminate. A thick laminate, a short span, a stress the plies
pass between them (the interlaminar shear and peel) need more: the wall built as a solid, each ply its own layer of twenty-node bricks
(C3D20R), stacked along the normal, as an analyst does in Abaqus (C3D20R, or its layered solid) or Ansys (SOLID186 layered). A setup
asks for it with `"elements": "solid"`; the part is then solved here, in CalculiX, never on our shell.

How it is built (`solid_model`):

- The part's mesh is made as for shells (`part_solve.build_model`), its eight-node quadrilaterals on the walls' mid-surfaces, and each is
  stacked into one brick per ply, side B at the bottom: the in-plane nodes are copied at every level of the laminate, each ply's
  faces and its middle, at its height along the normal out of side A (the region's laminate centred on the mid-surface). A brick's
  bottom face is its in-plane element at its ply's lower face, its top face the same at its upper face, and its four middle nodes
  stand at the corners only, as a C3D20's do: so a corner of the in-plane mesh has a node at every level and a middle node at the
  faces' levels only.
- Version 1 solves flat walls that join no other wall (the map's `shape` flat and no `joins`): a solid at a join of walls overlaps its
  neighbour, which needs the connections of slice F5. A curved wall or one at a join is refused by name.
- Each ply's bricks take its material and its fibre axes, the same as the shell's ply (`fibre_axes`), as a solid section with an
  orientation. The material's constants are the shell's (ADR-0090: E3 = E2, G13 = G12, G23 = E2 / 3, nu13 = nu23 = 0): with no Poisson
  coupling through the thickness, a thin wall's in-plane response is laminate theory's, as the shell's is.
- Supports. A solid node moves and does not turn, so a support holds translations. Those it holds are held on the laminate's
  middle level, the line a pin holds; where an edge's middle node has no node there (a laminate of an odd number of plies), the mean
  of the two faces beside it is held, by an equation. A turn it holds about an axis a stops the edge's lines through the thickness
  turning: they would move along a x n (n the wall's normal), so that translation is held at every level of its edges, and must be
  one the support holds (a clamp and a symmetry plane do); a turn about the normal is held by the plies themselves. A hold that names
  turns and no translation, or a turn whose line moves along no axis of the part or along one it leaves free, is refused by name. A
  moving support sets its held translations to its values, a pair's mean through a node of its own held at the value.
- Loads. Each is put on as consistent nodal forces, integrated over the bricks with the twenty shape functions (three points each
  way): an edge force as a uniform traction over the edges' faces through the whole thickness; a pressure on its side's face; a point
  force on the side A face of the element that holds its point; an acceleration as its plies' density times it, through every brick.
  A moment on edges is refused in version 1.

What is read back:

- Displacements of every node; the mid-surface's (the middle level, or the mean of the two faces next to it where a middle node has
  no node there) are the part's, as a shell's are.
- Each brick's stress at its eight points, printed in global axes. Its two levels lie at +-1/sqrt(3) of the ply's half-thickness, and
  its stress varies linearly through the ply, so the two give both of the ply's faces exactly, as the shell's layers do (theory 15.5).
  Each face's stress is turned into the ply's fibre axes, so its strength ratio, a wall's lowest, the probes, the paths and the low
  places are read as on a shell; and each wall's largest stresses between plies
  (`interlaminar`: tau_xz, tau_yz and sigma_zz in the wall's 0 and 90 degree directions and its normal, each the mean of the two plies'
  faces at an interface) are stated with where they lie.
- Reactions are CalculiX's printed forces at the support's held nodes, which hold no turn: each support's force and its moment about
  its edges' middle, and the checks that they balance the loads.
"""

from __future__ import annotations

import math
import shutil
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .calculix import CalculixError, parse_dat, run_calculix
from .part_solve import (
    MM,
    pressed,
    MPA,
    PRINTED_DIGITS,
    SCHEMA,
    SOLVER_THREADS,
    SOLVER_TIMEOUT_S,
    Applied,
    PartModel,
    PartSolveRefused,
    Placed,
    Points,
    Setup,
    Solved,
    _and,
    _mm_point,
    _placed,
    _ratios,
    _round,
    _to_segments,
    _where,
    pressure_shape,
    material_names,
    mesh_digest,
    path_places,
    path_reading,
    probe_places,
    probe_reading,
    refined_mesh,
    small_features,
    solver_refusal,
    first_ply_failure,
    out_of_plane,
    offsets_of,
    away_from_supports,
    core_shear_answer,
    has_core,
    support_named,
    wall_hot_spots,
    wall_stresses,
)
from .part_mesh_quality import mesh_quality
from .part_pressed import said_beside
from .part_setup import FREEDOMS as FREEDOM_NAMES, SIMPLY_FREE
from .wing_model import _angle_name, _num, _rows, fibre_axes, serendipity

ELEMENT = "C3D20R"
DECAYS = 6.0  # an edge's disturbance has died to e^-6 of itself, a quarter of a percent, this many decay lengths away (`away_lengths`)
FREE_EDGE_THICKNESSES = 2.0  # and a free edge's layer of stresses between plies, about one laminate thick, twice over
BRICK_LONGEST = 15.0  # a brick's in-plane size over its ply's thickness, at most, for its stresses between plies. Read at element
# middles on a clamped cantilever (bricks 27, 13.7 and 6.8 plies long): at mid-span within 1.2 % of the laminated beam at every size;
# just past the away length from the clamp, halving 13.7 moved the shear up to 1.6 % and halving 27 up to 3.5 %; from 30 mm on, under 1 %
SLANT = 1e-6  # a turn's line moves along one of the part's axes when within this of it (`_across`)
SOLID = "solid"
G = 1 / math.sqrt(3)
IN_PLANE = ((-G, -G), (G, -G), (-G, G), (G, G))  # the in-plane points, xi counted first, as both shells and C3D20R number them
GAUSS = (np.array([-math.sqrt(0.6), 0.0, math.sqrt(0.6)]), np.array([5 / 9, 8 / 9, 5 / 9]))
# A C3D20's nodes as (xi, eta, zeta), CalculiX's order: the bottom corners, the top corners, the bottom middles, the top middles, the
# middles of the four upright edges.
BRICK = np.array([(-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1), (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1),
                  (0, -1, -1), (1, 0, -1), (0, 1, -1), (-1, 0, -1), (0, -1, 1), (1, 0, 1), (0, 1, 1), (-1, 0, 1),
                  (-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)], dtype=float)


@dataclass(frozen=True)
class SolidModel:
    """The bricks stacked from a part's shell mesh: node places (m); each brick's twenty nodes (CalculiX's order); the in-plane element
    and the ply (from side A, from 0) each brick stands for; `level_node`, (in-plane nodes, levels) the node at each level of each
    in-plane node, -1 where it has none; each in-plane element's levels' heights along the normal out of side A (m) are its region's."""

    nodes: np.ndarray
    bricks: np.ndarray
    of_element: np.ndarray
    ply: np.ndarray
    level_node: np.ndarray
    heights: dict[int, np.ndarray]  # region index -> (levels,) heights, side B first


def solid_wanted(setup: dict) -> bool:
    return isinstance(setup, dict) and setup.get("elements") == SOLID


def check_solid(model: PartModel, setup: Setup, part_map: dict) -> None:
    """What version 1 of the solid cannot solve, refused by name before a deck is written."""
    for wall in part_map["walls"]:
        if (wall.get("shape") or {}).get("is") != "flat":
            raise PartSolveRefused(f"Wall {wall['id']} is curved, and a solid wall is solved flat only for now: solve it as shells")
        if wall.get("joins"):
            raise PartSolveRefused(f"Wall {wall['id']} joins another wall, and solid walls that join need connections a solve does not "
                                   "make yet: solve the part as shells")
    for support in setup.supports:
        if any(ident in model.areas for _, ident in support.on):  # ADR-0187 amendment 2
            raise PartSolveRefused(f"Support {support.id} holds a piece of a wall's area, which a solid wall does not take yet: solve the "
                                   "part as shells")
        if support.holds in ("simply supported", SIMPLY_FREE):  # its directions are the wall's normal and the edge's line (ADR-0169
            # amendments 8 and 18)
            raise PartSolveRefused(f"Support {support.id} is {support.holds}, which a solid wall does not take yet: hold its edges in "
                                   "chosen freedoms, or solve the part as shells")
        if not any(d < 3 for d in support.freedoms):
            raise PartSolveRefused(f"Support {support.id} holds turns alone, and a solid's nodes do not turn: hold its translations too")
    for load in setup.loads:
        if load.kind == "edge moment":
            raise PartSolveRefused(f"Load {load.id} is a moment on edges, which a solid wall does not take yet: solve the part as shells, "
                                   "or put the moment on as a pair of edge forces")


def levels_of(setup: Setup) -> dict[int, np.ndarray]:
    """Each region's levels, side B first: each ply's lower face, its middle and its upper face, along the normal out of side A, the
    laminate centred on the mid-surface. A region of n plies has 2n + 1."""
    out = {}
    for k, region in enumerate(setup.regions):
        faces = np.concatenate([[0.0], np.cumsum([p.thickness_m for p in reversed(region.plies)])]) - region.thickness_m / 2
        levels = np.empty(2 * len(region.plies) + 1)
        levels[0::2] = faces
        levels[1::2] = (faces[:-1] + faces[1:]) / 2
        out[k] = levels
    return out


def solid_model(model: PartModel, setup: Setup) -> SolidModel:
    """The bricks of the walls' plies (see the module): every in-plane element of region r stacked into one brick per ply."""
    mesh = model.mesh
    heights = levels_of(setup)
    most = max(len(levels) for levels in heights.values())
    n_nodes = mesh.nodes.shape[0]
    region_of_node = np.full(n_nodes, -1)
    for e, nodes in enumerate(mesh.elements):
        r = int(model.region_of[e])
        clash = (region_of_node[nodes] >= 0) & (region_of_node[nodes] != r)
        if clash.any():
            raise PartSolveRefused("Two regions meet along a line of nodes, and a solid wall's plies must run on across it: give the "
                                   "wall one layup, or solve the part as shells")
        region_of_node[nodes] = r
    corner = np.zeros(n_nodes, dtype=bool)
    corner[mesh.elements[:, :4].ravel()] = True
    normal_of_node = np.zeros((n_nodes, 3))
    normal_of_node[mesh.elements.ravel()] = np.repeat(model.normals, 8, axis=0)
    level_node = np.full((n_nodes, most), -1, dtype=np.int64)
    places = []
    for node in range(n_nodes):
        r = region_of_node[node]
        if r < 0:
            continue
        for level, z in enumerate(heights[r]):
            if level % 2 == 1 and not corner[node]:
                continue
            level_node[node, level] = len(places)
            # the plies' middle off the drawn surface where the region says so (ADR-0169 amendment 15)
            places.append(mesh.nodes[node] + (z + setup.regions[r].offset_m) * normal_of_node[node])
    bricks, of_element, ply = [], [], []
    for e, nodes in enumerate(mesh.elements):
        r = int(model.region_of[e])
        n_plies = len(setup.regions[r].plies)
        for k in range(n_plies):  # from side A
            bottom = 2 * (n_plies - 1 - k)
            middle, top = bottom + 1, bottom + 2
            c, m = nodes[:4], nodes[4:]
            brick = np.concatenate([level_node[c, bottom], level_node[c, top], level_node[m, bottom], level_node[m, top],
                                    level_node[c, middle]])
            bricks.append(brick)
            of_element.append(e)
            ply.append(k)
    return SolidModel(np.array(places), np.array(bricks, dtype=np.int64), np.array(of_element), np.array(ply), level_node, heights)


def brick_shape(xi: float, eta: float, zeta: float) -> tuple[np.ndarray, np.ndarray]:
    """The twenty serendipity shape functions of a C3D20 at (xi, eta, zeta) and their derivatives, (20,) and (20, 3)."""
    N, dN = np.empty(20), np.empty((20, 3))
    for a, (xa, ya, za) in enumerate(BRICK):
        if xa and ya and za:
            s, t, u = 1 + xi * xa, 1 + eta * ya, 1 + zeta * za
            q = xi * xa + eta * ya + zeta * za - 2
            N[a] = s * t * u * q / 8
            dN[a] = [xa * t * u * (q + s) / 8, ya * s * u * (q + t) / 8, za * s * t * (q + u) / 8]
        else:
            terms = []
            for value, node in ((xi, xa), (eta, ya), (zeta, za)):
                terms.append((1 - value * value, -2 * value) if node == 0 else (1 + value * node, node))
            (f0, d0), (f1, d1), (f2, d2) = terms
            N[a] = f0 * f1 * f2 / 4
            dN[a] = [d0 * f1 * f2 / 4, f0 * d1 * f2 / 4, f0 * f1 * d2 / 4]
    return N, dN


def _face_shape(xi: float, eta: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    return serendipity(xi, eta)


def face_forces(nodes_xyz: np.ndarray, traction: np.ndarray, shape=None) -> np.ndarray:
    """The consistent nodal forces of a traction (N/m^2, a vector) over an eight-node face (its nodes in S8R order), (8, 3): uniform, or
    scaled at each Gauss point by `shape` at its place (m), (k, 3) to (k,), a pressure's sine or line (ADR-0169 amendments 9, 12)."""
    out = np.zeros((8, 3))
    points, weights = GAUSS
    for xi, wx in zip(points, weights, strict=True):
        for eta, wy in zip(points, weights, strict=True):
            n, dxi, deta = _face_shape(float(xi), float(eta))
            area = float(np.linalg.norm(np.cross(dxi @ nodes_xyz, deta @ nodes_xyz)))
            factor = 1.0 if shape is None else float(shape((n @ nodes_xyz)[None, :])[0])
            out += wx * wy * area * factor * n[:, None] * traction[None, :]
    return out


def body_forces(nodes_xyz: np.ndarray, force_per_volume: np.ndarray) -> np.ndarray:
    """The consistent nodal forces of a uniform force per volume (N/m^3) through a brick (its nodes in CalculiX's order), (20, 3)."""
    out = np.zeros((20, 3))
    points, weights = GAUSS
    for xi, wx in zip(points, weights, strict=True):
        for eta, wy in zip(points, weights, strict=True):
            for zeta, wz in zip(points, weights, strict=True):
                N, dN = brick_shape(float(xi), float(eta), float(zeta))
                volume = abs(float(np.linalg.det(dN.T @ nodes_xyz)))
                out += wx * wy * wz * volume * N[:, None] * force_per_volume[None, :]
    return out


def solid_loads(model: PartModel, solid: SolidModel, setup: Setup) -> Applied:
    """Each load as consistent nodal forces on the bricks' nodes (see the module), with each load's total and a point force's place."""
    mesh = model.mesh
    nodal = np.zeros(solid.nodes.shape)
    by_load, points = {}, {}
    for load in setup.loads:
        before = nodal.sum(axis=0)
        if load.kind == "edge force":
            segments = np.vstack([model.edge_lines[pair] for pair in load.on])
            faces = []
            for end0, mid, end1 in segments.tolist():
                top = int(np.flatnonzero(solid.level_node[end0] >= 0).max())
                for bottom in range(0, top, 2):
                    face = [solid.level_node[end0, bottom], solid.level_node[end1, bottom], solid.level_node[end1, bottom + 2],
                            solid.level_node[end0, bottom + 2], solid.level_node[mid, bottom], solid.level_node[end1, bottom + 1],
                            solid.level_node[mid, bottom + 2], solid.level_node[end0, bottom + 1]]
                    faces.append(face)
            faces = np.array(faces, dtype=np.int64)
            areas = []
            for face in faces:
                areas.append(float(face_forces(solid.nodes[face], np.array([1.0, 0.0, 0.0]))[:, 0].sum()))
            traction = load.force_N / sum(areas)
            for face in faces:
                np.add.at(nodal, face, face_forces(solid.nodes[face], traction))
        elif load.kind == "pressure":
            mask = pressed(model, load)
            shape = pressure_shape(mesh, load, mask)  # a sine or a line, at each Gauss point of the face (ADR-0169 am. 9, 12)
            for e in np.flatnonzero(mask).tolist():
                r = int(model.region_of[e])
                top = len(solid.heights[r]) - 1
                if load.acts is not None:  # along its direction, per the area seen along it, on the face it comes from (am. 12)
                    side_a = float(model.normals[e] @ load.acts) < 0  # it pushes against the normal, out of side A: it comes from A
                    traction = load.pressure_Pa * abs(float(model.normals[e] @ load.acts)) * load.acts
                else:
                    side_a = load.pushes_on == "side_a"
                    traction = load.pressure_Pa * (-model.normals[e] if side_a else model.normals[e])  # toward the other side
                face = solid.level_node[mesh.elements[e], top if side_a else 0]
                np.add.at(nodal, face, face_forces(solid.nodes[face], traction, shape))
        elif load.kind == "point force":
            placed = _placed(model, setup, load.on[0], load.at_m, f"Load {load.id}'s point")
            r = int(model.region_of[placed.element])
            face = solid.level_node[mesh.elements[placed.element], len(solid.heights[r]) - 1]
            np.add.at(nodal, face, placed.shape[:, None] * load.force_N[None, :])
            points[load.id] = placed
        elif load.kind == "acceleration":
            for b, brick in enumerate(solid.bricks):
                region = setup.regions[int(model.region_of[solid.of_element[b]])]
                density = region.plies[int(solid.ply[b])].density_kg_m3
                if density is None:
                    raise PartSolveRefused(f"Load {load.id} needs the density of every ply of region {region.id}: state it")
                np.add.at(nodal, brick, body_forces(solid.nodes[brick], density * load.acceleration))
        else:
            raise PartSolveRefused(f"Load {load.id} is a {load.kind}, which a solid wall does not take yet")
        by_load[load.id] = nodal.sum(axis=0) - before if load.kind != "point force" else load.force_N.copy()
    return Applied(nodal, by_load, points)


@dataclass(frozen=True)
class SolidHolds:
    """How the supports hold the bricks' nodes (see the module): `held`, (node, freedom 0 to 2, value m) rows the deck's *BOUNDARY
    writes; `paired`, (node, node, freedom, value m) rows where the middle of the laminate has no node, each pair's mean held to the
    value by an equation; and each support's nodes it owns for its reaction (a node two supports hold counted with the first)."""

    held: list[tuple[int, int, float]]
    paired: list[tuple[int, int, int, float]]
    owning: list[np.ndarray]


def _across(support, normal: np.ndarray) -> set[int]:
    """The translations a support must hold at every level of its edges so that their lines through the thickness do not turn about
    the axes it holds turns about: a turn about axis a moves the line along a x n, which must be one of the part's axes and held."""
    every = set()
    for d in support.freedoms:
        if d < 3:
            continue
        axis = np.zeros(3)
        axis[d - 3] = 1.0
        moves = np.cross(axis, normal)
        if float(np.linalg.norm(moves)) < SLANT:
            continue  # a turn about the normal: the bricks' plies stop it by holding the edge's translations
        j = int(np.argmax(np.abs(moves)))
        if 1.0 - abs(float(moves[j])) > SLANT:
            raise PartSolveRefused(f"Support {support.id} holds a turn of a wall at a slant to the part's axes, which a solid wall "
                                   "does not take yet: clamp it, or solve the part as shells")
        if j not in support.freedoms:
            raise PartSolveRefused(f"Support {support.id} holds the turn {FREEDOM_NAMES[d]} without the translation "
                                   f"{FREEDOM_NAMES[j]}, and a solid wall's edge stops turning only where that translation is held "
                                   f"through its thickness: hold {FREEDOM_NAMES[j]} as well, or solve the part as shells")
        every.add(j)
    return every


def solid_holds(model: PartModel, solid: SolidModel, setup: Setup) -> SolidHolds:
    """Each support's held translations on the bricks' nodes (see the module): those `_across` names at every level of its edges, the
    rest on the laminate's middle level, or, at an edge's middle node of a laminate of an odd number of plies, which has no node
    there, as the mean of the two faces next to it."""
    held, paired, owning, taken = {}, {}, [], set()
    for support in setup.supports:
        in_plane = np.unique(np.concatenate([model.edge_lines[pair].ravel() for pair in support.on]))
        wall = support.on[0][0]
        normal = model.normals[int(np.flatnonzero(model.wall_of == wall)[0])]
        every = _across(support, normal)
        mine = []
        for d in (k for k in support.freedoms if k < 3):
            value = 0.0 if support.moves_m is None else float(support.moves_m[d])
            for node in in_plane.tolist():
                row = solid.level_node[node]
                if d in every:
                    for n in row[row >= 0].tolist():
                        held[(n, d)] = value
                        mine.append(n)
                    continue
                middle = _middle_level(row)
                if row[middle] >= 0:
                    held[(int(row[middle]), d)] = value
                    mine.append(int(row[middle]))
                else:
                    pair = (int(row[middle - 1]), int(row[middle + 1]))
                    paired[(*pair, d)] = value
                    mine += list(pair)
        mine = np.unique(np.array(mine, dtype=np.int64))
        owning.append(np.array([n for n in mine.tolist() if n not in taken], dtype=np.int64))
        taken.update(mine.tolist())
    for (a, b, d), value in list(paired.items()):  # a pair a support holds as well: its faces held to the value
        if (a, d) in held or (b, d) in held:
            del paired[(a, b, d)]
            held.setdefault((a, d), value)
            held.setdefault((b, d), value)
    return SolidHolds([(n, d, v) for (n, d), v in sorted(held.items())], [(a, b, d, v) for (a, b, d), v in sorted(paired.items())],
                      owning)


def _middle_level(row: np.ndarray) -> int:
    """The middle level of an in-plane node's levels: its region's laminate has 2n + 1, its top one 2n, and the middle is n, whether or
    not a node stands there."""
    return int(np.flatnonzero(row >= 0).max()) // 2


def write_solid_deck(model: PartModel, solid: SolidModel, setup: Setup, applied: Applied) -> str:
    """The CalculiX deck in mm, N and MPa: the bricks' nodes and elements, the materials (the shell's constants), one solid section
    per orientation group and ply with that ply's fibre axes, every support's held translations (and their set values), the loads as
    nodal forces and the print requests."""
    out = ["*HEADING", "A part's walls as solid plies: written by anisotropy_fea.part_solid (ADR-0201); units mm, N, MPa",
           f"** {solid.bricks.shape[0]} C3D20R bricks, one per ply of each of {model.mesh.elements.shape[0]} elements at "
           f"{model.element_size_mm:g} mm", "*NODE, NSET=NALL"]
    out += [f"{k + 1}, {_num(x / MM)}, {_num(y / MM)}, {_num(z / MM)}" for k, (x, y, z) in enumerate(solid.nodes)]
    out.append("*ELEMENT, TYPE=C3D20R, ELSET=EALL")
    out += [f"{k + 1}, " + ", ".join(str(n + 1) for n in brick[:15]) + ",\n" + ", ".join(str(n + 1) for n in brick[15:])
            for k, brick in enumerate(solid.bricks.tolist())]
    materials = material_names(setup)
    out.append("** The ply's out-of-plane constants by the rule the shells use (ADR-0090): E3 = E2, G13 = G12, G23 = E2 / 3, "
               "nu13 = nu23 = 0; G13 and G23 as the setup's own material states them, and a core's its shear modulus.")
    for key, name in materials.items():
        ply = next(ply for region in setup.regions for ply in region.plies if ply.material == key)
        lamina, (G13, G23) = ply.lamina, out_of_plane(ply)
        out += [f"*MATERIAL, NAME={name}", "*ELASTIC, TYPE=ENGINEERING CONSTANTS",
                ", ".join(_num(v) for v in (lamina.E1 / MPA, lamina.E2 / MPA, lamina.E2 / MPA, lamina.nu12, 0.0, 0.0, lamina.G12 / MPA,
                                            G13 / MPA)),
                f"{_num(G23 / MPA)}, 293."]
    group_of_brick = model.group_of[solid.of_element]
    for g, group in enumerate(model.groups):
        region = setup.regions[group.section]
        for k, ply in enumerate(region.plies):
            members = np.flatnonzero((group_of_brick == g) & (solid.ply == k))
            if not members.size:
                continue
            name = f"{group.name}_P{k + 1}"
            fibre, across = fibre_axes(group, ply.angle_deg)
            out.append(f"*ELSET, ELSET={name}")
            out += _rows(members + 1)
            out += [f"*ORIENTATION, NAME={name}_{_angle_name(ply.angle_deg)}", ", ".join(_num(v) for v in (*fibre, *across)),
                    f"*SOLID SECTION, ELSET={name}, MATERIAL={materials[ply.material]}, ORIENTATION={name}_{_angle_name(ply.angle_deg)}"]
    holds = solid_holds(model, solid, setup)
    for k, mine in enumerate(holds.owning, start=1):
        out.append(f"*NSET, NSET=SUPPORT{k}")
        out += _rows(mine + 1)
    # A pair's mean held to a value other than zero is tied to a node of its own, unjoined to any brick, set to the value.
    spare = solid.nodes.shape[0]
    tied = {}
    for _, _, d, value in holds.paired:
        if value != 0.0 and (d, value) not in tied:
            tied[(d, value)] = spare
            spare += 1
    if tied:
        out.append("*NODE, NSET=TIED")
        out += [f"{n + 1}, 0., 0., 0." for n in tied.values()]
    if holds.paired:
        out.append("*EQUATION")
        for a, b, d, value in holds.paired:
            if value == 0.0:
                out += ["2", f"{a + 1}, {d + 1}, 1., {b + 1}, {d + 1}, 1."]
            else:
                out += ["3", f"{a + 1}, {d + 1}, 1., {b + 1}, {d + 1}, 1., {tied[(d, value)] + 1}, {d + 1}, -2."]
    out += ["*STEP", "*STATIC", "*BOUNDARY"]
    out += [f"{n + 1}, {d + 1}, {d + 1}" + (f", {_num(value / MM)}" if value else "") for n, d, value in holds.held]
    if tied:
        out += [f"{n + 1}, 1, 3" for n in tied.values()]  # the tied node's other freedoms held to nothing
        out += [f"{n + 1}, {d + 1}, {d + 1}, {_num(value / MM)}" for (d, value), n in tied.items()]
    lines = [f"{n + 1}, {d + 1}, {_num(applied.nodal[n, d])}" for n in range(applied.nodal.shape[0]) for d in range(3)
             if applied.nodal[n, d] != 0.0]
    if lines:
        out += ["*CLOAD"] + lines
    out += ["*NODE PRINT, NSET=NALL", "U"]
    for k in range(1, len(setup.supports) + 1):
        out += [f"*NODE PRINT, NSET=SUPPORT{k}", "RF"]
    out += ["*EL PRINT, ELSET=EALL, GLOBAL=YES", "S", "*END STEP"]
    return "\n".join(out) + "\n"


def solid_faces(model: PartModel, solid: SolidModel, setup: Setup, brick: np.ndarray, point: np.ndarray, stress: np.ndarray
                ) -> tuple[Points, np.ndarray]:
    """Both faces of every ply under each in-plane point, from the bricks' printed points (global axes, MPa): the two levels of a
    brick's points (+-1/sqrt 3 of its ply's half-thickness) give its faces exactly, the stress being linear through it. Answers the
    faces in the shells' form (`Points`, ply from side A, its stress in fibre axes, no ratio yet) and each face's full stress tensor
    (Pa, global axes)."""
    number = point - 1
    level, which = number // 4, number % 4
    key = brick * 4 + which
    lower, upper = np.flatnonzero(level == 0), np.flatnonzero(level == 1)
    lower, upper = lower[np.argsort(key[lower], kind="stable")], upper[np.argsort(key[upper], kind="stable")]
    if lower.size != upper.size or (key[lower] != key[upper]).any():
        raise PartSolveRefused("CalculiX did not print both levels of every brick's points")
    middle = (stress[lower] + stress[upper]) / 2
    slope = (stress[upper] - stress[lower]) / (2 * G)
    faces = np.concatenate([middle - slope, middle + slope]) * MPA  # every lower face, then every upper face
    rows = np.concatenate([lower, lower])
    upper_face = np.repeat([0, 1], lower.size)
    b = brick[rows]
    element, ply, which_f = solid.of_element[b], solid.ply[b], which[rows]
    height = np.empty(rows.size)
    for r, levels in solid.heights.items():
        chosen = model.region_of[element] == r
        n_plies = (len(levels) - 1) // 2
        height[chosen] = levels[2 * (n_plies - 1 - ply[chosen]) + 2 * upper_face[chosen]]
    shapes = np.array([serendipity(xi, eta)[0] for xi, eta in IN_PLANE])
    place = np.einsum("ka,kai->ki", shapes[which_f], model.mesh.nodes[model.mesh.elements[element]])
    place += (height + offsets_of(model, setup, element))[:, None] * model.normals[element]
    tensor = np.zeros((rows.size, 3, 3))
    tensor[:, 0, 0], tensor[:, 1, 1], tensor[:, 2, 2] = faces[:, 0], faces[:, 1], faces[:, 2]
    tensor[:, 0, 1] = tensor[:, 1, 0] = faces[:, 3]
    tensor[:, 0, 2] = tensor[:, 2, 0] = faces[:, 4]
    tensor[:, 1, 2] = tensor[:, 2, 1] = faces[:, 5]
    local = np.zeros((rows.size, 3))
    group_key = model.group_of[element] * 10_000 + ply
    for gk in np.unique(group_key):
        chosen = group_key == gk
        group = model.groups[int(gk // 10_000)]
        fibre, across = fibre_axes(group, setup.regions[group.section].plies[int(gk % 10_000)].angle_deg)
        t = tensor[chosen]
        local[chosen, 0] = np.einsum("i,kij,j->k", fibre, t, fibre)
        local[chosen, 1] = np.einsum("i,kij,j->k", across, t, across)
        local[chosen, 2] = np.einsum("i,kij,j->k", fibre, t, across)
    points = Points(element=element, ply=ply, place=place, height=height, stress_12=local, ratio=np.zeros(rows.size), point=which_f)
    return points, tensor


def away_lengths(setup: Setup) -> tuple[np.ndarray, np.ndarray]:
    """Each region's distances, m, past which a place is away from a support or a load, and from a free edge (`element_beside`). Both
    are lengths of the laminate, never of the mesh, so a reading away from them is one a finer mesh settles on. From a support or a
    load: `DECAYS` times h / pi sqrt(E1 / G13), the length over which a disturbance at the end of an orthotropic strip dies away by e
    (Horgan's decay of Saint-Venant end effects; h the laminate's thickness, E1 / G13 its plies' largest, G13 = G12 by the solid's
    rule), so `DECAYS` of them leave e^-6 of it. From a free edge: `FREE_EDGE_THICKNESSES` times h, the free edge's layer of stresses
    between plies being about one laminate thick (Pipes and Pagano)."""
    decay = np.array([DECAYS * region.thickness_m / math.pi * max(math.sqrt(p.lamina.E1 / p.lamina.G12) for p in region.plies)
                      for region in setup.regions])
    return decay, np.array([FREE_EDGE_THICKNESSES * region.thickness_m for region in setup.regions])


def element_beside(model: PartModel, setup: Setup) -> np.ndarray:
    """What each element lies near, the first found, or "" for nothing: a support's edges ("support S1"), an edge force's ("load
    L1") or a free edge of its wall's mesh ("a free edge": an edge of one element alone, the wall's outline or a hole). A stress
    between plies peaks there, where the plies end or are held, and such a peak grows as the mesh is made finer (a singular point), so
    the reading names it and reads the largest away from it as well. An element is near when any of it lies within `away_lengths`:
    its middle within that distance and half its longest diagonal."""
    mesh = model.mesh
    from_held, from_edge = (lengths[model.region_of] for lengths in away_lengths(setup))
    corners = mesh.nodes[mesh.elements[:, :4]]
    middles = corners.mean(axis=1)
    half = 0.5 * np.maximum(np.linalg.norm(corners[:, 2] - corners[:, 0], axis=1), np.linalg.norm(corners[:, 3] - corners[:, 1], axis=1))
    out = np.full(mesh.elements.shape[0], "", dtype=object)

    def mark(chosen: np.ndarray, segments: np.ndarray, name: str, within: np.ndarray = from_held) -> None:
        open_ = chosen[out[chosen] == ""]
        if segments.size and open_.size:
            near = _to_segments(middles[open_], mesh.nodes[segments[:, 0]], mesh.nodes[segments[:, -1]]) <= within[open_] + half[open_]
            out[open_[near]] = name

    every = np.arange(mesh.elements.shape[0])
    for support in setup.supports:
        mark(every, np.vstack([model.edge_lines[pair] for pair in support.on]), f"support {support.id}")
    for load in setup.loads:
        if load.kind == "edge force":
            mark(every, np.vstack([model.edge_lines[pair] for pair in load.on]), f"load {load.id}")
    for wall in np.unique(model.wall_of).tolist():
        chosen = np.flatnonzero(model.wall_of == wall)
        corners = mesh.elements[chosen, :4]
        edges = np.sort(np.stack([corners, np.roll(corners, -1, axis=1)], axis=2).reshape(-1, 2), axis=1)
        unique, count = np.unique(edges, axis=0, return_counts=True)
        mark(chosen, unique[count == 1], "a free edge", from_edge)
    return out


def interlaminar(model: PartModel, setup: Setup, points: Points, tensor: np.ndarray) -> dict[str, dict]:
    """Each wall's largest stresses between plies (see the module): at every interface under every in-plane point, the two plies'
    faces' tau_xz, tau_yz and sigma_zz in the wall's axes (`wall_axes`), their mean; for each, the largest by size anywhere, with what
    it lies beside (`element_beside`), and the largest away from everything, each with its value (MPa), where it lies and the plies it
    lies between (counted from side A)."""
    beside = element_beside(model, setup)
    order = np.lexsort((points.ply, points.point, points.element))  # under each point, its plies from side A, each face toward A first
    order = order[np.lexsort((-points.height[order], points.point[order], points.element[order]))]
    element, ply = points.element[order], points.ply[order]
    # A face toward side B followed, under the same point, by the next ply's face toward side A: an interface.
    lower = np.flatnonzero((element[1:] == element[:-1]) & (points.point[order][1:] == points.point[order][:-1])
                           & (ply[1:] == ply[:-1] + 1))
    first, second = order[lower], order[lower + 1]
    out: dict[str, dict] = {}
    names = ("tau_xz", "tau_yz", "sigma_zz")
    for wall in np.unique(model.wall_of).tolist():
        mine = np.flatnonzero(model.wall_of[points.element[first]] == wall)
        if not mine.size:
            continue
        axes = wall_axes(model, int(np.flatnonzero(model.wall_of == wall)[0]))
        # Each element's interface read at its middle, the mean of its four in-plane points (`_middles`).
        key = points.element[first[mine]] * 10_000 + points.ply[first[mine]]
        _, one, group = np.unique(key, return_index=True, return_inverse=True)
        values = _middles(_between((tensor[first[mine]] + tensor[second[mine]]) / 2, axes), group, one.size)
        place = _middles(points.place[first[mine]], group, one.size)
        mine = mine[one]
        where = beside[points.element[first[mine]]]
        entry = {}
        for j, name in enumerate(names):
            size = np.abs(values[:, j])
            entry[name] = {}
            for label, chosen in (("largest", np.arange(mine.size)), ("largest_away", np.flatnonzero(where == ""))):
                if not chosen.size:
                    entry[name][label] = None
                    continue
                k = int(chosen[np.argmax(size[chosen])])
                row = first[mine[k]]
                entry[name][label] = {"MPa": _round(values[k, j] / MPA), "at_mm": _mm_point(place[k]),
                                      "between_plies": [int(points.ply[row]) + 1, int(points.ply[row]) + 2],
                                      **({"beside": where[k] or None} if label == "largest" else {})}
                if label == "largest" and where[k]:  # a singular point: the number is the mesh's, not the part's
                    entry[name][label]["value_known"] = False
                    entry[name][label]["why"] = (f"it lies beside {where[k]}, where the stresses between plies have no finite value in "
                                                 "this model: the number grows as the mesh is refined there; read largest_away, or a "
                                                 "probe a short distance off")
        region = int(model.region_of[np.flatnonzero(model.wall_of == wall)[0]])
        from_held, from_edge = (float(lengths[region]) for lengths in away_lengths(setup))
        entry["away_means_mm"] = {"from_supports_and_loads": _round(from_held / MM), "from_free_edges": _round(from_edge / MM)}
        entry["axes"] = "x the wall's 0 degree direction, y its 90, z the normal out of side A"
        out[str(wall)] = entry
    return out


def _middles(values: np.ndarray, group: np.ndarray, groups: int) -> np.ndarray:
    """The mean of each group's rows: an element's four in-plane points at one interface, its value at its middle. A reduced-
    integration brick's stresses between plies swing linearly across it by a spurious amount where they change along the wall, near
    a support or a load (measured on a clamped strip with bricks 13.7 plies long: up to 2.5 times the beam's shear at one point and
    half of it at the next); the mean of the four cancels the swing and settles on the finer mesh's value."""
    out = np.zeros((groups,) + values.shape[1:])
    np.add.at(out, group, values)
    return out / np.bincount(group, minlength=groups).reshape((groups,) + (1,) * (values.ndim - 1))


def wall_axes(model: PartModel, element: int) -> np.ndarray:
    """The axes an element's wall reads its stresses between plies in, rows x, y, z: its region's 0 degree direction, 90 degrees from
    it about the normal, and the normal out of side A."""
    group = model.groups[int(model.group_of[element])]
    x_axis, _ = fibre_axes(group, 0.0)
    return np.array([x_axis, np.cross(group.normal, x_axis), group.normal])


def solid_core_shear(model: PartModel, setup: Setup, points: Points, tensor: np.ndarray) -> dict[str, tuple]:
    """Each cored wall's largest transverse shear in a core layer (ADR-0169 amendment 14): the resultant sqrt(tau_xz^2 + tau_yz^2) in
    the wall's axes (`wall_axes`) on every face of its core layers, with the core ply, counted from side A from 0, and the face's place;
    then the same on elements that touch no held node (`away_from_supports`), None where there are none."""
    best: dict[str, tuple] = {}
    away = away_from_supports(model, setup)
    region = model.region_of[points.element]
    core = np.zeros(len(points.element), dtype=bool)
    for r, stated in enumerate(setup.regions):
        for k, ply in enumerate(stated.plies):
            if ply.core:
                core |= (region == r) & (points.ply == k)
    for wall in np.unique(model.wall_of).tolist():
        mine = np.flatnonzero(core & (model.wall_of[points.element] == wall))
        if not mine.size:
            continue
        axes = wall_axes(model, int(np.flatnonzero(model.wall_of == wall)[0]))
        size = np.linalg.norm(_between(tensor[mine], axes)[:, :2], axis=1)
        i = int(mine[np.argmax(size)])
        far = np.flatnonzero(away[points.element[mine]])
        j = int(mine[far[np.argmax(size[far])]]) if far.size else None
        best[wall] = (float(size.max()), int(points.ply[i]), points.place[i],
                      None if j is None else (float(size[far].max()), int(points.ply[j]), points.place[j]))
    return best


def _between(tensor: np.ndarray, axes: np.ndarray) -> np.ndarray:
    """tau_xz, tau_yz and sigma_zz of stress tensors (..., 3, 3) in the axes given (rows x, y, z)."""
    x, y, z = axes
    return np.stack([np.einsum("i,...ij,j->...", x, tensor, z), np.einsum("i,...ij,j->...", y, tensor, z),
                     np.einsum("i,...ij,j->...", z, tensor, z)], axis=-1)


def between_plies(model: PartModel, setup: Setup, points: Points, tensor: np.ndarray, placed: Placed) -> list[dict]:
    """The stresses between plies at a probe (ADR-0201), as an analyst reads interlaminar shear and peel through the thickness: at each
    interface, from side A, tau_xz, tau_yz and sigma_zz in the wall's axes (`wall_axes`), the mean of the two plies' faces there, read
    at the middle of the element the probe lies in: the mean of its four in-plane points (`_middles` says why not the bilinear field
    `probe_reading` takes a face's stress by)."""
    rows = np.flatnonzero(points.element == placed.element)
    region = setup.regions[int(model.region_of[placed.element])]
    weights = np.full(4, 0.25)
    axes = wall_axes(model, placed.element)
    out = []
    for k in range(len(region.plies) - 1):  # between ply k + 1 and ply k + 2, counted from side A
        value, height = np.zeros(3), 0.0
        for p in range(4):
            under = rows[points.point[rows] == p]
            above = under[points.ply[under] == k]
            below = under[points.ply[under] == k + 1]
            upper_face = above[np.argmin(points.height[above])]  # ply k's face toward side B
            lower_face = below[np.argmax(points.height[below])]  # ply k + 1's face toward side A
            value += weights[p] * _between((tensor[upper_face] + tensor[lower_face]) / 2, axes)
            height += weights[p] * float(points.height[upper_face])
        out.append({"between_plies": [k + 1, k + 2], "height_mm": round(height / MM, 6) + 0.0,
                    "tau_xz_MPa": _round(value[0] / MPA), "tau_yz_MPa": _round(value[1] / MPA), "sigma_zz_MPa": _round(value[2] / MPA)})
    return out


def solid_reactions(model: PartModel, solid: SolidModel, setup: Setup, applied: Applied, printed, owning: list[np.ndarray]
                    ) -> tuple[list[dict], list[dict]]:
    """Each support's force and moment about its edges' middle from CalculiX's printed reactions at the nodes it owns, and the checks
    that they balance the loads' forces and moments about the part's middle."""
    mesh = model.mesh
    centre = model.centre
    force_sum, force_scale = applied.nodal.sum(axis=0), float(np.abs(applied.nodal).sum())
    turning = np.cross(solid.nodes - centre, applied.nodal)
    moment_sum, moment_scale = turning.sum(axis=0), float(np.abs(turning).sum())
    out = []
    for k, support in enumerate(setup.supports, start=1):
        block = printed.forces(f"SUPPORT{k}")
        ids = block.ids[:, 0] - 1
        rf = block.values[:, :3]
        segments = np.vstack([model.edge_lines[pair] for pair in support.on])
        lengths = np.linalg.norm(mesh.nodes[segments[:, 2]] - mesh.nodes[segments[:, 0]], axis=1)
        about = (lengths[:, None] * mesh.nodes[segments[:, 1]]).sum(axis=0) / lengths.sum()
        reaction = rf - applied.nodal[ids]
        force = reaction.sum(axis=0)
        moment = np.cross(solid.nodes[ids] - about, reaction).sum(axis=0)
        force_sum = force_sum + force
        force_scale += float(np.abs(reaction).sum())
        moment_sum = moment_sum + np.cross(solid.nodes[ids] - centre, reaction).sum(axis=0)
        moment_scale += float(np.abs(np.cross(solid.nodes[ids] - centre, reaction)).sum())
        out.append({"id": support.id, "holds": support.holds, "force_N": [_round(v) for v in force],
                    "moment_N_mm": [_round(v / MM) for v in moment], "about_mm": _mm_point(about), **support_named(support)})
    balance, turn = float(np.abs(force_sum).max()), float(np.abs(moment_sum).max())
    checks = [
        {"name": "equilibrium", "passed": bool(balance <= PRINTED_DIGITS * max(force_scale, 1e-300)),
         "says": f"the supports' reactions balance the applied loads to {balance / max(force_scale, 1e-300):.1e} of the forces added up "
                 f"(CalculiX prints seven digits, so up to {PRINTED_DIGITS:.0e} is roundoff)"},
        {"name": "moment equilibrium", "passed": bool(turn <= PRINTED_DIGITS * max(moment_scale, 1e-300)),
         "says": f"the supports' moments balance the loads' moments about the part's middle to {turn / max(moment_scale, 1e-300):.1e} of "
                 "the moments added up"},
    ]
    return out, checks


def brick_check(model: PartModel, setup: Setup) -> dict:
    """Whether the bricks are short enough for the stresses between plies (`BRICK_LONGEST`): the element size over the thinnest ply.
    Longer bricks still give the displacements and the plies' own stresses, which bending carries; the stresses between plies, which
    vary over a ply's thickness, are read too coarsely."""
    thinnest = min(ply.thickness_m for region in setup.regions for ply in region.plies)
    longest = model.element_size_mm * MM / thinnest
    passed = longest <= BRICK_LONGEST
    return {"name": "bricks through the plies", "passed": bool(passed), "size_over_thinnest_ply": round(longest, 2),
            "says": (f"each brick is {longest:.1f} times as long as its thinnest ply is thick, within the {BRICK_LONGEST:g} at which the "
                     "stresses between plies were measured: about 1 % where they change slowly along the wall; just past the away "
                     "length from a support or a load they had not settled, halving the bricks still moving them by up to 2 %, so the "
                     "error there is 2 % or more; for a value there, solve again at half the size and compare" if passed else
                     f"each brick is {longest:.1f} times as long as its thinnest ply is thick, more than the {BRICK_LONGEST:g} within "
                     "which the stresses between plies were measured: read them on a finer mesh, at most "
                     f"{BRICK_LONGEST * thinnest / MM:.3g} mm; the displacements and the plies' own stresses stand")}


def mid_surface(model: PartModel, solid: SolidModel, u_solid: np.ndarray) -> np.ndarray:
    """Every in-plane node's displacement: its middle level's, or the mean of the two faces' next to it where it has no node there."""
    u = np.zeros(model.mesh.nodes.shape)
    for node, row in enumerate(solid.level_node):
        if (row < 0).all():
            continue
        middle = _middle_level(row)
        if row[middle] >= 0:
            u[node] = u_solid[row[middle]]
        else:
            u[node] = (u_solid[row[middle - 1]] + u_solid[row[middle + 1]]) / 2
    return u


def solve_solid(model: PartModel, setup: Setup, part_map: dict, stage, began: float, workdir: Path | str | None = None,
                ccx: str | None = None) -> Solved:
    """The part's walls solved as solid plies in CalculiX (see the module), answered as `part_solve.solve` answers a shell solve, with
    `mesh.element` C3D20R, `mesh.plies_through` and each wall's `interlaminar` besides."""
    check_solid(model, setup, part_map)
    solid = solid_model(model, setup)
    applied = solid_loads(model, solid, setup)
    probes = probe_places(model, setup)
    path_places(model, setup)
    deck = write_solid_deck(model, solid, setup, applied)
    owned_dir = workdir is None
    folder = Path(tempfile.mkdtemp(prefix="part-solid-")) if owned_dir else Path(workdir)
    folder.mkdir(parents=True, exist_ok=True)
    try:
        (folder / "part.inp").write_text(deck, encoding="utf-8")
        stage("solve")
        try:
            run = run_calculix(folder / "part.inp", ccx=ccx, workdir=folder, timeout_s=SOLVER_TIMEOUT_S, threads=SOLVER_THREADS)
        except CalculixError as exc:
            raise solver_refusal(exc) from exc
        stage("read")
        printed = parse_dat(run.dat_text)
    finally:
        if owned_dir:
            shutil.rmtree(folder, ignore_errors=True)
    moved = printed.displacements("NALL")
    u_solid = np.zeros(solid.nodes.shape)
    u_solid[moved.ids[:, 0] - 1] = moved.values[:, :3] * MM
    size = float(np.linalg.norm(solid.nodes.max(axis=0) - solid.nodes.min(axis=0)))
    if not np.isfinite(u_solid).all() or np.abs(u_solid).max() > 1e3 * size:
        raise PartSolveRefused("The part moves without bound under the loads: the supports leave it free to move one way or turn about an "
                               "edge, so add a support or clamp one")
    u = mid_surface(model, solid, u_solid)
    stresses = printed.stresses("EALL")
    points, tensor = solid_faces(model, solid, setup, stresses.ids[:, 0] - 1, stresses.ids[:, 1], stresses.values[:, :6])
    ratio, material_of = _ratios(model, setup, points.element, points.ply, points.stress_12)
    points = Points(points.element, points.ply, points.place, points.height, points.stress_12, ratio, points.point)
    from anisotropy_engine.failure import scaled_strength_ratios

    laminae = {p.material: p.lamina for region in setup.regions for p in region.plies}
    walls_out = []
    for wall in part_map["walls"]:
        region = setup.regions[model.region_of[np.flatnonzero(model.wall_of == wall["id"])[0]]]
        entry = {"id": wall["id"], "name": wall.get("name"), "lowest_strength_ratio": None, "ply": None, "angle_degrees": None,
                 "at_mm": None, "criterion": setup.criterion, "mode": None, "region": region.id}
        chosen = np.flatnonzero(model.wall_of[points.element] == wall["id"])
        finite = chosen[np.isfinite(ratio[chosen])]
        if finite.size:
            k = int(finite[np.argmin(ratio[finite])])
            _, modes = scaled_strength_ratios(setup.criterion, laminae[material_of[k]], points.stress_12[k:k + 1], setup.f12_star)
            entry.update({"lowest_strength_ratio": _round(ratio[k]), "ply": int(points.ply[k]) + 1,
                          "angle_degrees": region.plies[int(points.ply[k])].angle_deg, "at_mm": _mm_point(points.place[k]),
                          "mode": modes[0]})
        walls_out.append(entry)
    supports_out, checks = solid_reactions(model, solid, setup, applied, printed, solid_holds(model, solid, setup).owning)
    wall_hot_spots(model, setup, points, walls_out)
    wall_stresses(model, setup, part_map, [(points, None)], walls_out)
    between = interlaminar(model, setup, points, tensor)
    for entry in walls_out:
        entry["interlaminar"] = between.get(entry["id"])
    checks.append(small_features(model, part_map, walls_out))
    checks.append(brick_check(model, setup))
    unrated = sorted({key for key, lamina in laminae.items() if lamina.strengths is None
                      and not any(p.core for region in setup.regions for p in region.plies if p.material == key)})
    mesh = model.mesh
    size_u = np.linalg.norm(u, axis=1)
    worst = int(np.argmax(size_u))
    first = int(np.flatnonzero((mesh.elements == worst).any(axis=1))[0])
    answer = {
        "schema": SCHEMA,
        "state": "solved",
        "mesh": {"elements": int(solid.bricks.shape[0]), "nodes": int(solid.nodes.shape[0]), "element_size_mm": model.element_size_mm,
                 "element": ELEMENT, "plies_through": "one brick through each ply", "in_plane_elements": int(mesh.elements.shape[0]),
                 "element_size_from": "the request" if model.size_rule is None else model.size_rule, "digest": mesh_digest(mesh),
                 **refined_mesh(model),
                 "quality": mesh_quality(mesh.nodes / MM, mesh.elements, model.wall_of, {w["id"]: w["at_mm"] for w in walls_out})},
        "displacement": {"largest_mm": _round(size_u[worst] / MM), "at_mm": _mm_point(mesh.nodes[worst]), "wall": str(model.wall_of[first]),
                         "vector_mm": _mm_point(u[worst])},
        "walls": walls_out,
        **({"core_shear": core_shear_answer(model, setup, part_map, solid_core_shear(model, setup, points, tensor))}
           if has_core(setup) else {}),
        "first_ply_failure": first_ply_failure(setup, walls_out),
        "strength_ratios_missing": None if not unrated else
            f"{_and(unrated)} {'states' if len(unrated) == 1 else 'state'} no strengths, so {'its plies have' if len(unrated) == 1 else 'their plies have'} "
            "no strength ratio",
        "supports": supports_out,
        "loads": [{"id": load_id, "force_N": [_round(v) for v in force], **_where(applied.points.get(load_id))}
                  for load_id, force in applied.by_load.items()],
        "probes": [{"id": probe.id, "name": probe.name, "wall": probe.wall, **_where(probes[probe.id]),
                    "displacement_mm": _mm_point(probes[probe.id].shape @ u[mesh.elements[probes[probe.id].element]]),
                    **probe_reading(model, setup, points, probes[probe.id], probe.heights),
                    "interfaces": between_plies(model, setup, points, tensor, probes[probe.id])}
                   for probe in setup.probes],
        **({"paths": [path_reading(model, setup, points, path, placed, lambda at: at.shape @ u[mesh.elements[at.element]])
                      for path, placed in zip(setup.paths, path_places(model, setup).values(), strict=True)]} if setup.paths else {}),
        "checks": checks,
        "solver": {"name": "CalculiX", "version": run.version, "seconds": round(run.elapsed_s, 3)},
    }
    answer["seconds"] = round(time.perf_counter() - began, 3)
    said_beside(answer, model, setup, points)  # a pushed wall whose buckling this answer does not check (ADR-0202 amendment 5)
    return Solved(model, setup, applied, u, points, answer)
