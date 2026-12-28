"""A damaged part's files (ADR-0237 amendment 5), read back by readers of their own: nothing here calls the writer's helpers. What each
model file says is put on our shell again and solved, and the patch's STEP file is opened and measured. Neither Abaqus nor Ansys is
run: these tests hold what the files say, not what those programs answer to them."""

from __future__ import annotations

import json
import math
import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from scipy.sparse import coo_matrix
from test_damaged_part import MATERIAL, QUASI, damage, plate, pulled, row
from test_plate_step import Drawn

from anisotropy_engine.lamina import Lamina
from anisotropy_engine.laminate import Ply
from anisotropy_fea.damaged_files import DamagedFilesError, _wide_enough, patch_plies, stated, write_model_files, write_patch_step
from anisotropy_fea.damaged_part import files_of, work_damage
from anisotropy_fea.facet_shell import FacetShell, Tie, glue_stresses, solve_facet
from anisotropy_fea.mesher import gmsh_available
from anisotropy_fea.part_map import read_part_map
from anisotropy_fea.part_shell import section_of

MM = 1e-3


@dataclass
class Read:
    """What a file says, in mm, N and MPa: each element's plies from side B up (thickness, angle, material), its 1 direction and
    where its nodes lie from its plies' middle along the normal; the rigid links and springs; the holds and loads along each node's axes."""

    nodes: dict[int, np.ndarray] = field(default_factory=dict)
    elements: dict[int, list[int]] = field(default_factory=dict)
    materials: dict[str, tuple] = field(default_factory=dict)  # E1, E2, nu12, G12, G13, G23
    plies: dict[int, list[tuple[float, float, str]]] = field(default_factory=dict)
    first: dict[int, np.ndarray] = field(default_factory=dict)
    nodes_off: dict[int, float] = field(default_factory=dict)
    links: list[tuple[int, int]] = field(default_factory=list)  # the node it hangs on, added node
    springs: list[tuple[int, int, int, float]] = field(default_factory=list)  # ends, freedom 1 to 3, N/mm
    spring_axes: np.ndarray | None = None
    axes: dict[int, np.ndarray] = field(default_factory=dict)
    held: dict[tuple[int, int], float] = field(default_factory=dict)
    loads: dict[tuple[int, int], float] = field(default_factory=dict)
    large: bool = False


def _axes(a, b) -> np.ndarray:
    x = np.array(a) / np.linalg.norm(a)
    z = np.cross(x, b)
    z /= np.linalg.norm(z)
    return np.array([x, np.cross(z, x), z])


def read_abaqus(text: str) -> Read:
    out, sets, orientations = Read(), {}, {}
    blocks: list[tuple[str, dict, list[list[str]]]] = []
    for line in text.splitlines():
        if line.startswith("**"):
            continue
        assert len(line) <= 256
        if line.startswith("*"):
            head, *options = [part.strip() for part in line[1:].split(",")]
            blocks.append((head.lower(), {k.strip().lower(): v.strip() for k, _, v in (o.partition("=") for o in options)}, []))
        else:
            blocks[-1][2].append([part.strip() for part in line.rstrip(",").split(",")])
    material = None
    for head, options, rows in blocks:
        if head == "node":
            out.nodes |= {int(r[0]): np.array([float(v) for v in r[1:]]) for r in rows}
        elif head == "element" and options["type"] == "S4":
            out.elements |= {int(r[0]): [int(v) for v in r[1:]] for r in rows}
        elif head == "element":
            assert options["type"] == "SPRING2"
            sets[options["elset"]] = [(int(r[1]), int(r[2])) for r in rows]
        elif head in ("elset", "nset"):
            sets[options[head]] = [int(v) for r in rows for v in r]
        elif head == "material":
            material = options["name"]
        elif head == "elastic":
            assert options["type"] == "LAMINA"
            out.materials[material] = tuple(float(v) for v in rows[0])
        elif head == "orientation":
            assert rows[1] == ["3", "0."]
            values = [float(v) for v in rows[0]]
            orientations[options["name"]] = _axes(values[:3], values[3:])
        elif head == "shell section":
            plies = [(float(r[0]), float(r[3]), r[2]) for r in rows]
            thick = sum(p[0] for p in plies)
            for e in sets[options["elset"]]:
                assert e not in out.plies
                out.plies[e], out.first[e] = plies, orientations[options["orientation"]][0]
                out.nodes_off[e] = float(options.get("offset", 0)) * thick
        elif head == "spring":
            assert rows[0][0] == rows[0][1]
            out.spring_axes = orientations[options["orientation"]]
            out.springs += [(a, b, int(rows[0][0]), float(rows[1][0])) for a, b in sets[options["elset"]]]
        elif head == "mpc":
            assert all(r[0] == "BEAM" for r in rows)
            out.links += [(int(r[2]), int(r[1])) for r in rows]
        elif head == "transform":
            values = [float(v) for v in rows[0]]
            out.axes |= dict.fromkeys(sets[options["nset"]], _axes(values[:3], values[3:]))
        elif head == "boundary":
            for name, first, last, *value in rows:
                out.held |= {(n, d): float(value[0]) if value else 0.0 for n in sets[name] for d in range(int(first), int(last) + 1)}
        elif head == "cload":
            assert len({(r[0], r[1]) for r in rows}) == len(rows)
            out.loads |= {(int(n), int(d)): float(v) for n, d, v in rows}
        elif head == "step":
            out.large = options["nlgeom"] == "YES"
    return out


def _turned(xy: float, yz: float, zx: float) -> np.ndarray:
    """APDL's LOCAL angles: about z, then the new x, then the new y (degrees); its axes as rows."""
    c, s = np.cos(np.radians([xy, yz, zx])), np.sin(np.radians([xy, yz, zx]))
    about_z = np.array([[c[0], -s[0], 0], [s[0], c[0], 0], [0, 0, 1]])
    about_x = np.array([[1, 0, 0], [0, c[1], -s[1]], [0, s[1], c[1]]])
    about_y = np.array([[c[2], 0, s[2]], [0, 1, 0], [-s[2], 0, c[2]]])
    return (about_z @ about_x @ about_y).T


def read_ansys(text: str) -> Read:
    out = Read()
    lines = iter([line for line in text.splitlines() if not line.startswith("!")])
    systems, constants, sections, kinds, sets = {}, {}, {}, {}, {}
    kind = real = chosen = None
    real_of = {}
    pending = []
    number_of = {"UX": 1, "UY": 2, "UZ": 3, "ROTX": 4, "ROTY": 5, "ROTZ": 6, "FX": 1, "FY": 2, "FZ": 3, "MX": 4, "MY": 5, "MZ": 6}
    for line in lines:
        assert len(line) <= 250
        word = [part.strip() for part in line.split(",")]
        if word[0] == "NBLOCK":
            assert next(lines) == "(3i9,6e21.13e3)"
            for _ in range(int(word[4])):
                text_ = next(lines)
                out.nodes[int(text_[:9])] = np.array([float(text_[27 + 21 * k: 48 + 21 * k]) for k in range(3)])
        elif word[0] == "EBLOCK":
            assert next(lines) == "(19i10)"
            for _ in range(int(word[4])):
                v = [int(x) for x in next(lines).split()]
                assert v[1] == 1 and v[8] == 4
                pending.append((v[10], v[3], v[4], v[11:]))
        elif word[0] == "CMBLOCK":
            next(lines)
            found: list[int] = []
            while len(found) < int(word[3]):
                found += [int(x) for x in next(lines).split()]
            assert all(n > 0 for n in found)
            sets[word[1]] = found
        elif word[0] == "LOCAL":
            systems[int(word[1])] = _turned(*(float(v) for v in word[6:9]))
            active = int(word[1])
        elif word[0] == "MP":
            constants.setdefault(int(word[2]), {})[word[1]] = float(word[3])
        elif word[0] == "SECTYPE":
            section = sections[int(word[1])] = {"plies": [], "off": 0.0}
        elif word[0] == "SECDATA":
            section["plies"].append((float(word[1]), float(word[3]), word[2]))
        elif word[0] == "SECOFFSET":
            half = sum(p[0] for p in section["plies"]) / 2
            section["off"] = {"MID": 0.0, "TOP": half, "BOT": -half}.get(word[1]) if word[1] != "USER" else float(word[2])
        elif word[0] == "ET":
            kinds[int(word[1])] = [int(word[2]), {}]
        elif word[0] == "KEYOPT":
            kinds[int(word[1])][1][int(word[2])] = int(word[3])
        elif word[0] == "TYPE":
            kind = kinds[int(word[1])]
        elif word[0] == "R":
            real_of[int(word[1])] = float(word[2])
        elif word[0] == "REAL":
            real = real_of[int(word[1])]
        elif word[0] == "E" and kind[0] == 184:
            assert kind[1] == {1: 1}
            out.links.append((int(word[1]), int(word[2])))
        elif word[0] == "E":
            assert kind[0] == 14
            out.springs.append((int(word[1]), int(word[2]), kind[1][2], real))
        elif word[0] == "CMSEL" and word[1] == "S":
            chosen = word[2]
        elif word[0] == "NROTAT":
            if chosen == "N_ADHESIVE":
                out.spring_axes = systems[active]
                on_adhesive = set(sets[chosen])
            else:
                out.axes |= dict.fromkeys(sets[chosen], systems[active])
        elif word[0] == "D":
            out.held |= {(n, number_of[word[2]]): float(word[3]) for n in sets[word[1]]}
        elif word[0] == "F":
            assert (int(word[1]), number_of[word[2]]) not in out.loads
            out.loads[(int(word[1]), number_of[word[2]])] = float(word[3])
        elif word[0] == "NLGEOM":
            out.large = word[1] == "ON"
    out.materials = {str(n): (c["EX"], c["EY"], c["PRXY"], c["GXY"], c["GXZ"], c["GYZ"]) for n, c in constants.items()}
    for number, which, system, nodes in pending:
        out.elements[number], out.plies[number] = nodes, sections[which]["plies"]
        out.first[number], out.nodes_off[number] = systems[system][0], sections[which]["off"]
    if out.springs:
        assert on_adhesive == {n for a, b, *_ in out.springs for n in (a, b)}
    return out


def solved_again(read: Read, drawn: int) -> np.ndarray:
    """Nodes 1 to `drawn`'s displacement (mm), from what the file says alone."""
    moved = _solved(read)
    return np.array([moved(n) for n in range(1, drawn + 1)]) / MM


def adhesive_opens(read: Read) -> np.ndarray:
    """How far the adhesive's two faces move apart at each of its places (mm): along the wall and across it."""
    moved = _solved(read)
    pairs = dict.fromkeys((a, b) for a, b, *_ in read.springs)
    apart = np.array([read.spring_axes @ (moved(a) - moved(b)) for a, b in pairs]) / MM
    return np.column_stack([np.hypot(apart[:, 0], apart[:, 1]), apart[:, 2]])


def _solved(read: Read):
    """Each node's displacement (m) from a linear solve of the file on our shell, the adhesive its own springs.
    Nodes joined by rigid links move as one body: one of them that a shell stands on carries it, and the rest follow it by their levers."""
    of_shells = sorted({n for nodes in read.elements.values() for n in nodes})
    row = {n: k for k, n in enumerate(of_shells)}
    hangs = {added: node for node, added in read.links}
    assert len(hangs) == len(read.links) and not set(hangs) & set(hangs.values())  # one link a node, never a chain
    bodies: dict[int, list[int]] = {}
    for added, node in hangs.items():
        bodies.setdefault(node, [node]).append(added)
    on: dict[int, int] = {n: n for n in of_shells}
    for body in bodies.values():
        carrier = next(n for n in body if n in row)
        on |= dict.fromkeys(body, carrier)
    lever = lambda n: (read.nodes[n] - read.nodes[on[n]]) * MM  # noqa: E731
    count = len(of_shells)
    laminates, which, seen = [], [], {}
    for e in sorted(read.elements):
        key = (tuple(read.plies[e]), round(read.nodes_off[e], 9))
        if key not in seen:
            seen[key] = len(laminates)
            stack = []
            for thick, angle, material in read.plies[e]:
                E1, E2, nu12, G12, _, _ = read.materials[material]
                stack.append(Ply(material=Lamina(E1=E1 * 1e6, E2=E2 * 1e6, nu12=nu12, G12=G12 * 1e6), angle_deg=angle, thickness_m=thick * MM))
            moduli = [(read.materials[m][4] * 1e6, read.materials[m][5] * 1e6) for _, _, m in read.plies[e]]
            laminates.append(section_of(stack, moduli, -read.nodes_off[e] * MM))
        which.append(seen[key])
    order = sorted(read.elements)
    shell = FacetShell(nodes=np.array([read.nodes[n] for n in of_shells]) * MM,
                       elements=np.array([[row[n] for n in read.elements[e]] for e in order]),
                       section_of=np.array(which), sections=tuple(laminates), reference=np.array([read.first[e] for e in order]))
    rows, cols, values = [], [], []
    for a, b, freedom, stiffness in read.springs:
        assert np.allclose(read.nodes[a], read.nodes[b], atol=1e-6)  # a spring of no length: only the faces' moving apart strains it
        way, put = read.spring_axes[freedom - 1], np.zeros(12)
        dofs = []
        for k, (end, sign) in enumerate(((a, 1.0), (b, -1.0))):
            put[6 * k: 6 * k + 3], put[6 * k + 3: 6 * k + 6] = sign * way, sign * np.cross(lever(end), way)  # way . (u + theta x lever)
            dofs += [6 * row[on[end]] + d for d in range(6)]
        K = stiffness / MM * np.outer(put, put)
        rows += np.repeat(dofs, 12).tolist()
        cols += dofs * 12
        values += K.ravel().tolist()
    added = coo_matrix((values, (rows, cols)), shape=(6 * count, 6 * count)).tocsr()
    assert all(on[n] == n for n, _ in read.held) and all(on[n] == n for n in read.axes)
    held = {(row[n], d - 1): v * (MM if d <= 3 else 1.0) for (n, d), v in read.held.items()}
    forces = np.zeros((count, 6))
    for (n, d), v in read.loads.items():
        way = (read.axes[n][(d - 1) % 3] if n in read.axes else np.eye(3)[(d - 1) % 3]) * v * (1.0 if d <= 3 else MM)
        forces[row[on[n]], 3 * ((d - 1) // 3): 3 * ((d - 1) // 3) + 3] += way
        if d <= 3:
            forces[row[on[n]], 3:] += np.cross(lever(n), way)
    ties = [Tie(row[n], (row[on[n]],) * 4, (1.0, 0.0, 0.0, 0.0), tuple(lever(n))) for n in of_shells if on[n] != n]
    moves = solve_facet(shell, held, forces, ties=ties, axes={row[n]: np.asarray(a) for n, a in read.axes.items()}, added=added).displacement
    return lambda n: moves[row[on[n]], :3] + np.cross(moves[row[on[n]], 3:], lever(n))


def read_words(folder: Path, program: str) -> list[str]:
    """The words of the comments at the head of a state's file, as one run of them."""
    text = next(folder.glob(f"*{'abaqus.inp' if program == 'abaqus' else 'ansys.cdb'}")).read_text(encoding="ascii")
    return [word for line in text.splitlines() if line.startswith(("**", "!")) for word in line.lstrip("*!").split()]


def longest(read: Read) -> float:
    """The most an element of the file is longer than wide: its longest edge over its shortest."""
    corners = np.array([[read.nodes[n] for n in nodes] for nodes in read.elements.values()])
    edges = np.linalg.norm(corners - np.roll(corners, 1, axis=1), axis=2)
    return float((edges.max(axis=1) / edges.min(axis=1)).max())


def ours_linear(state) -> np.ndarray:
    """The state's own model solved once more, without the walls' pull, at the load it carries (mm)."""
    model, posed = state.site.model, state.posed
    factor = state.carries["factor"]
    return factor * solve_facet(state.ours.shell, posed.held, posed.forces, glued=model.glued, axes=posed.axes).displacement[:, :3] / MM


def holds_the_state(state, folder: Path, load_N: float | None = None) -> dict[str, Read]:
    """Both files of a state, read back, say what was solved."""
    model, out, regions = state.site.model, {}, state.site.setup.regions
    for program, path in write_model_files(state, folder).items():
        text = path.read_text(encoding="ascii")
        read = out[program] = (read_abaqus if program == "abaqus" else read_ansys)(text)
        corners = state.ours.corners
        rings, shells = np.asarray(state.site.ring_of), model.mesh.elements[:, :4]
        moved = np.linalg.norm(np.array([read.nodes[n] for n in range(1, corners + 1)]) - model.mesh.nodes[:corners] / MM, axis=1) > 1e-6
        ends = [n for n in np.unique(shells) if len(set(rings[(shells == n).any(axis=1)].tolist())) > 1]  # where one step meets the next
        assert not moved[np.unique(shells[rings < 0])].any() and not moved[ends].any()
        assert longest(read) < 900
        assert ("wider here than Anisotropy solved" in " ".join(re.sub(r"\n(\*\*|!)", " ", text).split())) == moved.any()
        corner_of = {added: node for node, added in read.links}
        drawn_on = [[corner_of.get(n, n) for n in read.elements[e]] for e in sorted(read.elements)]
        assert drawn_on == (shells + 1).tolist()
        far = any(abs(regions[k].offset_m) > regions[k].thickness_m / 2 * (1 + 1e-9) for k in set(model.region_of[rings >= 0].tolist()))
        for e in range(0, len(model.region_of), 7):
            region = regions[model.region_of[e]]
            assert [(p[0], p[1]) for p in read.plies[e + 1]] == [(pytest.approx(p.thickness_m / MM), pytest.approx(p.angle_deg)) for p in reversed(region.plies)]
            stand = [(read.nodes[n] - read.nodes[at]) @ model.normals[e] for n, at in zip(read.elements[e + 1], drawn_on[e], strict=True)]
            assert np.allclose(stand, region.offset_m / MM if far and rings[e] >= 0 else 0.0, atol=1e-6)
            assert np.allclose(stand - np.array(read.nodes_off[e + 1]), region.offset_m / MM, atol=1e-6)
        assert len(read.springs) == 3 * len(model.glued)
        holds, bonded = defaultdict(float), defaultdict(float)  # mm2 of the bond at each node of the patch: by its springs, by the shells drawn
        for a, _, freedom, stiffness in read.springs:
            if freedom == 3:
                holds[corner_of.get(a, a)] += stiffness / (model.glued[0].peel / 1e9)
        for e in np.flatnonzero(np.asarray(state.site.patch) & np.isin(rings, list(state.site.glue_of))).tolist():  # not over the hole
            p = [read.nodes[n] for n in drawn_on[e]]
            for n in drawn_on[e]:
                bonded[n] += float(np.linalg.norm(np.cross(p[2] - p[0], p[3] - p[1]))) / 8
        assert bonded == pytest.approx(dict(holds), rel=1e-5)
        ours, theirs = ours_linear(state), solved_again(read, corners)
        near = 2e-3 if far else 1e-3  # our drilling tie (facet_shell) reads a turn at the shell's own nodes: moved ones turn a little otherwise
        assert np.linalg.norm(theirs - ours, axis=1).max() < near * np.linalg.norm(ours, axis=1).max()
        assert f"{state.carries['factor']:.6g} times the loads" in re.sub(r"\n(\*\*|!)\s*", " ", text)
        assert read.large == (state.buckles is None)
        if load_N is not None:
            total = sum(v for (n, d), v in read.loads.items() if d == 1 and n not in read.axes)
            assert total == pytest.approx(state.carries["factor"] * load_N, rel=1e-3)
    return out


def measured(path: Path) -> list[tuple[str, float, np.ndarray, np.ndarray, np.ndarray]]:
    """Each solid of a STEP file: its name, its volume, its middle and its flat faces' middles and radii, as a CAD program finds them."""
    import gmsh

    names = [n for n in re.findall(r"PRODUCT\('([^']*)'", path.read_text(encoding="ascii"))]
    gmsh.initialize()
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.model.occ.importShapes(str(path))
        gmsh.model.occ.synchronize()
        out = []
        for _, tag in gmsh.model.getEntities(3):
            flat = [t for _, t in gmsh.model.getBoundary([(3, tag)], oriented=False) if gmsh.model.getType(2, t) == "Plane"]
            areas = [gmsh.model.occ.getMass(2, t) for t in flat]
            out.append((gmsh.model.occ.getMass(3, tag), np.array(gmsh.model.occ.getCenterOfMass(3, tag)),
                        np.array([gmsh.model.occ.getCenterOfMass(2, t) for t in flat]), np.sqrt(np.array(areas) / math.pi)))
        return [n for n in names if n != "Stepped patch"], out
    finally:
        gmsh.finalize()


def holds_the_patch(answer: dict, part_map: dict, path: Path) -> None:
    """The STEP file holds the patch the answer states, worked here from the answer by hand."""
    patch, hurt = answer["patch"], answer["damage"]
    names, solids = measured(path)
    normal = np.asarray(next(w for w in part_map["walls"] if w["id"] == hurt["wall"])["normal"], dtype=float)
    out_of = normal if patch["cut_from"] == "side_a" else -normal  # away from the wall, on the side cut from
    middle = np.array(hurt["at_mm"], dtype=float)
    wall, glue = hurt["wall_thickness_mm"], patch["adhesive"]["thickness_mm"]
    cover = patch["cover"]["angles_degrees"] if patch["cover"] else []
    assert len(solids) == len(names) == patch["plies"] + len(cover)
    want = {}
    for step in patch["each_step"]:
        at = step["from_mm"]
        for ply in step["plies"]:
            want[f"Ply {ply['ply']}, {ply['angle_degrees']:g} deg, {ply['material']}, step {step['step']}"] = (step["outer_radius_mm"], wall / 2 + glue - at, -ply["thickness_mm"])
            at += ply["thickness_mm"]
    for k, angle in enumerate(cover):
        thick = patch["cover"]["ply_thickness_mm"]
        want[f"Cover ply {k + 1}, {angle:g} deg, {patch['cover']['material']}"] = (patch["with_cover_mm"] / 2, wall / 2 + glue + k * thick, thick)
    assert set(names) == set(want)
    widest = 0.0
    for name, (volume, centre, faces, radii) in zip(names, solids, strict=True):
        radius, face, thick = want[name]
        assert volume == pytest.approx(math.pi * radius**2 * abs(thick), rel=1e-3)
        assert radii == pytest.approx([radius, radius], rel=1e-3)
        heights = sorted((faces - middle) @ out_of)
        assert heights == pytest.approx(sorted([face, face + thick]), abs=1e-3 * wall)
        assert np.linalg.norm(np.cross(centre - middle, out_of)) < 1e-3 * wall
        widest = max(widest, 2 * radii.max())
    assert widest == pytest.approx(patch["with_cover_mm"], rel=1e-3)


@pytest.fixture(scope="module")
def worked(tmp_path_factory):
    """A pulled plate, damaged three plies deep from side B, its patch with two cover plies."""
    if gmsh_available() is None:
        pytest.skip("Gmsh is not installed: uv sync --extra mesh")
    path, part_map = plate(tmp_path_factory.mktemp("files"), 300, 200, ((240, 160, 12),))
    setup = pulled(part_map, 300, 200, QUASI, 40e3, held=("bottom", "top"))
    answer, states = work_damage(path, part_map, setup, damage((120, 90), 30, {"plies": 3, "from": "side_b"}),
                                 {"cover": {"angles_degrees": [45, 0], "overlap_mm": 8.0}})
    return part_map, answer, states


@pytest.mark.parametrize("state", ["undamaged", "damaged", "repaired"])
def test_each_states_files_say_what_was_solved(worked, state, tmp_path):
    _, answer, states = worked
    found = holds_the_state(states[state], tmp_path, 40e3)
    assert states[state].carries["factor"] == pytest.approx(row(answer, state)["carries"]["factor"], rel=1e-5)
    assert bool(found["abaqus"].springs) == (state == "repaired")


def test_a_wrong_file_is_told_from_a_right_one(worked, tmp_path):
    """The reader finds what a wrong writer would do: an angle turned, an offset the other way, an adhesive half as stiff, a load missed."""
    state = worked[2]["repaired"]
    read = read_abaqus(write_model_files(state, tmp_path)["abaqus"].read_text(encoding="ascii"))
    ours = ours_linear(state)
    gap = lambda: np.linalg.norm(solved_again(read, len(ours)) - ours, axis=1).max() / np.linalg.norm(ours, axis=1).max()  # noqa: E731
    assert gap() < 1e-6
    read.nodes_off = {e: -v for e, v in read.nodes_off.items()}
    assert gap() > 1e-3
    read.nodes_off = {e: -v for e, v in read.nodes_off.items()}
    whole, read.springs = read.springs, [(a, b, d, k / 2) for a, b, d, k in read.springs]
    assert gap() > 1e-3
    read.springs = whole
    plies = read.plies
    read.plies = {e: [(t, -a, m) for t, a, m in p] for e, p in plies.items()}
    read.plies = {e: [*p[:-1], (p[-1][0], p[-1][1] + 45, p[-1][2])] for e, p in plies.items()}
    assert gap() > 1e-3


def test_a_patch_over_a_thin_rest_of_the_wall_stands_its_shells_at_their_own_middles(tmp_path):
    """A hole through sixteen plies, patched: beside the hole the wall is one ply thick, seven of its thicknesses or more from the drawn
    surface. No shell there states an offset, no row is too thin to be read, and a node put on the wrong side is found."""
    if gmsh_available() is None:
        pytest.skip("Gmsh is not installed: uv sync --extra mesh")
    path, part_map = plate(tmp_path, 300, 300)
    setup = pulled(part_map, 300, 300, QUASI + QUASI[::-1], 40e3, ply_mm=0.18, held=("bottom", "top"))
    _, states = work_damage(path, part_map, setup, damage((150, 150), 30), {})
    state = states["repaired"]
    found = holds_the_state(state, tmp_path, 40e3)
    read, corners = found["abaqus"], state.ours.corners
    assert "wider here than Anisotropy solved" in " ".join(read_words(tmp_path, "abaqus")) and "wider here than Anisotropy solved" in " ".join(read_words(tmp_path, "ansys"))
    own = {n for nodes in read.elements.values() for n in nodes if n > corners}
    assert own and own <= {added for _, added in read.links} and set(found["ansys"].nodes) == set(read.nodes)
    ours, model, posed = ours_linear(state), state.site.model, state.posed
    opens = np.abs(adhesive_opens(read)).max(axis=0)
    solved = solve_facet(state.ours.shell, posed.held, posed.forces, glued=model.glued, axes=posed.axes).displacement
    normal, stress = np.asarray(model.glued[0].normal), state.carries["factor"] * glue_stresses(solved, model.glued)
    peel = stress @ normal
    shear = np.linalg.norm(stress - np.outer(peel, normal), axis=1)
    assert opens[0] * MM * model.glued[0].shear == pytest.approx(shear.max(), rel=0.01)
    assert opens[1] * MM * model.glued[0].peel == pytest.approx(np.abs(peel).max(), rel=0.01)
    words = " ".join(read_words(tmp_path, "abaqus"))
    said = [-float(n) if way == "lower" else float(n) for n, way in re.findall(r"largest (?:shear reads|peel) (?:within )?([\d.e-]+) % ?(higher|lower|)", words)]
    drawn = [100 * (opens[0] * MM * model.glued[0].shear / shear.max() - 1), 100 * (opens[1] * MM * model.glued[0].peel / np.abs(peel).max() - 1)]
    assert len(said) == 2 and said == pytest.approx(drawn, abs=0.35)  # the shells' own middles move them by a third of a percent at most
    at = dict((added, node) for node, added in read.links)
    read.nodes |= {n: 2 * read.nodes[at[n]] - read.nodes[n] for n in own}
    assert np.linalg.norm(solved_again(read, corners) - ours, axis=1).max() > 1e-2 * np.linalg.norm(ours, axis=1).max()


def _round_place(rings: list[list[float]], around: int = 32, uneven_mm: float = 0.0):
    """A place of whole rings, each given by the radii (mm) its rows end at: what `_wide_enough` reads of a site, its nodes and elements.
    Every other node of a circle lies `uneven_mm` further out."""
    radii = sorted({r for ring in rings for r in ring})
    turn = 2 * np.pi * np.arange(around) / around
    nodes = np.array([[(r + uneven_mm * (k % 2)) * math.cos(t), (r + uneven_mm * (k % 2)) * math.sin(t), 0.0] for r in radii for k, t in enumerate(turn)]) * MM
    elements, ring_of = [], []
    for which, ring in enumerate(rings):
        for a, b in zip(ring[:-1], ring[1:], strict=True):
            i, o = radii.index(a) * around, radii.index(b) * around
            elements += [[i + k, o + k, o + (k + 1) % around, i + (k + 1) % around] for k in range(around)]
            ring_of += [which] * around
    site = SimpleNamespace(ring_of=np.array(ring_of), around=around, model=SimpleNamespace(normals=np.tile([0.0, 0.0, 1.0], (len(elements), 1))))
    return site, nodes, np.array(elements)


def _radii_mm(nodes: np.ndarray) -> np.ndarray:
    return np.linalg.norm(nodes, axis=1).reshape(-1, 32) / MM


def test_thin_rows_take_their_width_from_as_many_rows_as_it_needs_and_a_ring_without_room_is_refused():
    least = 2 * 101 * math.sin(math.pi / 32) / 800  # about 0.025 mm
    site, nodes, elements = _round_place([[100, 100.002, 100.005, 100.07, 100.135, 100.2, 100.205, 100.21], [100.21, 103, 106]])
    drawn, (rows, solved, wide) = _wide_enough(site, nodes, elements)
    ends = _radii_mm(drawn)[:, 0]
    assert rows == 4 and solved == pytest.approx(0.002, rel=1e-3) and wide == pytest.approx(least, rel=0.02)
    assert (np.diff(ends) > 0.98 * least).all() and ends[[0, 7, 8, 9]] == pytest.approx([100, 100.21, 103, 106])
    with pytest.raises(DamagedFilesError, match="A step of 0.1 mm is too narrow"):
        _wide_enough(*_round_place([[100, 100.002, 100.03, 100.05, 100.07, 100.1], [100.1, 103]]))


def test_a_circles_nodes_a_hair_apart_are_one_circle():
    even, hair = (_wide_enough(*_round_place([[130.000005, 130.004, 132, 134]], uneven_mm=uneven)) for uneven in (0.0, 1e-6))
    assert even[1][0] == hair[1][0] == 1 and hair[1][2] == pytest.approx(even[1][2], rel=1e-3)
    assert np.abs(_radii_mm(hair[0]) - _radii_mm(even[0])).max() < 2e-6


def test_the_patchs_step_file_measures_as_the_answer_states(worked, tmp_path):
    part_map, answer, states = worked
    files = files_of(answer, states, part_map, tmp_path)
    assert set(files) == {f"{p}_{s}" for p in ("abaqus", "ansys") for s in states} | {"patch_step"}
    assert answer["patch"]["cut_from"] == "side_b" and len(answer["patch"]["cover"]["angles_degrees"]) == 2
    holds_the_patch(answer, part_map, Path(files["patch_step"]))
    alone = files_of(answer, {k: states[k] for k in ("undamaged", "damaged")}, part_map, tmp_path)
    assert "patch_step" not in alone


def test_a_wall_that_leans_with_edges_along_no_axis_keeps_its_holds_its_loads_and_its_patchs_place(tmp_path):
    """The programs read a load at a node held in its own axes along those axes: a pressure on a leaning wall, held simply on all its edges."""
    if gmsh_available() is None:
        pytest.skip("Gmsh is not installed: uv sync --extra mesh")

    def build(occ):
        sheet = occ.addRectangle(0, 0, 0, 200, 160)
        occ.rotate([(2, sheet)], 0, 0, 0, 0, 0, 1, math.radians(25))
        occ.rotate([(2, sheet)], 0, 0, 0, 1, 0, 0, math.radians(35))

    path = Drawn(tmp_path).write(build, "leaning.step")
    part_map = read_part_map(path)
    wall = part_map["walls"][0]
    spin, lean = math.radians(25), math.radians(35)
    along = [math.cos(spin), math.sin(spin) * math.cos(lean), math.sin(spin) * math.sin(lean)]
    up = [-math.sin(spin), math.cos(spin) * math.cos(lean), math.cos(spin) * math.sin(lean)]
    middle = (100 * np.array(along) + 80 * np.array(up)).tolist()
    setup = {"schema": "anisotropy.part-setup.v1", "criterion": "max_stress",
             "regions": [{"id": "R1", "walls": ["W1"], "zero_degrees": along,
                          "plies": [{"material": MATERIAL, "angle_degrees": a, "thickness_mm": 2.0} for a in QUASI]}],
             "supports": [{"id": "S1", "holds": "simply supported", "on": [{"wall": "W1", "edge": e["id"]} for e in wall["edges"]]}],
             "loads": [{"id": "L1", "is": "pressure", "on": ["W1"], "pressure_kPa": 1.0, "pushes_on": "side_a"}]}
    answer, states = work_damage(path, part_map, setup, {"wall": "W1", "at_mm": middle, "diameter_mm": 20, "depth": {"plies": 3, "from": "side_a"}})
    for state in states.values():
        found = holds_the_state(state, tmp_path)
        assert found["abaqus"].axes and found["ansys"].axes
    files = files_of(answer, states, part_map, tmp_path)
    holds_the_patch(answer, part_map, Path(files["patch_step"]))


def test_a_bond_these_files_do_not_state_is_refused_with_a_reason(worked, tmp_path):
    from dataclasses import replace

    state = worked[2]["repaired"]
    model = state.site.model
    bonded = replace(state, site=replace(state.site, model=replace(model, glued=(replace(model.glued[0], weights=(0.25,) * 4), *model.glued[1:]))))
    with pytest.raises(DamagedFilesError, match="bonded face to face"):
        stated(bonded)
    answer = dict(worked[1])  # and the answer carries the reason, for the page to say; the patch's own file still stands
    files = files_of(answer, {"repaired": bonded}, worked[0], tmp_path)
    assert set(files) == {"patch_step"} and "bonded face to face" in answer["no_files"] and "no_files" not in worked[1]


def test_a_state_that_buckles_is_given_a_linear_step(worked, tmp_path):
    from dataclasses import replace

    state = replace(worked[2]["damaged"], buckles=1.0)
    for program, path in write_model_files(state, tmp_path).items():
        text = path.read_text(encoding="ascii")
        assert "walls buckle at this load, so the step is linear" in re.sub(r"\n(\*\*|!)\s*", " ", text)
        assert not (read_abaqus if program == "abaqus" else read_ansys)(text).large


def test_plies_of_the_patch_follow_the_answer_and_not_an_order_of_their_own(tmp_path):
    patch = {"cut_from": "side_a", "adhesive": {"thickness_mm": 0.2}, "with_cover_mm": 40.0, "cover": None,
             "each_step": [{"step": 1, "outer_radius_mm": 20.0, "plies": [{"ply": 1, "angle_degrees": 45, "material": "m", "thickness_mm": 0.5}]},
                           {"step": 2, "outer_radius_mm": 10.0, "plies": [{"ply": 2, "angle_degrees": 0, "material": "m", "thickness_mm": 0.25}]}]}
    plies = patch_plies(json.loads(json.dumps(patch)), 1.0)
    assert [(p.name, p.radius_mm, p.from_mm, p.to_mm) for p in plies] == [
        ("Ply 1, 45 deg, m, step 1", 20.0, pytest.approx(0.7), pytest.approx(0.2)), ("Ply 2, 0 deg, m, step 2", 10.0, pytest.approx(0.2), pytest.approx(-0.05))]
    if gmsh_available() is not None:
        names, solids = measured(write_patch_step(plies, (1, 2, 3), (0, 0, 2), tmp_path / "patch.step"))
        assert names == [p.name for p in plies] and solids[0][1] == pytest.approx([1, 2, 3.45])
