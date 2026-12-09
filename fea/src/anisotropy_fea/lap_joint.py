"""A bonded single-lap joint solved in CalculiX (ADR-0194): two flat adherends as shells, a solid adhesive layer tied between their
faces, one end held and the other pulled, followed as the joint turns when asked.

The hand-worked joint of ADR-0184 (`anisotropy_engine.joint`) shears the adhesive alone and stretches the adherends; it leaves out
what governs a single lap: the load path's offset bends the adherends, the overlap turns under load, and the adhesive is pulled
apart (peel) at the overlap's ends. This model keeps all three.

    lower adherend:  x from overlap - lower.length to overlap, mid-surface at z = t_lower / 2
    adhesive:        x from 0 to overlap, z from t_lower to t_lower + t_adhesive, `layers` twenty-node bricks through it
    upper adherend:  x from 0 to upper.length, mid-surface at z = t_lower + t_adhesive + t_upper / 2
    y from 0 to the width for all three.

Each adherend is an eight-node shell (S8R) on its mid-surface, a laminate (plies bottom first, ADR-0004, angles from x) or one
isotropic material. CalculiX expands each shell into a brick through its thickness, so the shell's bottom and top faces are real
faces at the adherend's own surfaces; the adhesive's bottom nodes are tied (`*TIE`) to the lower adherend's top face and its top
nodes to the upper adherend's bottom face. The adhesive's plan mesh is the shells' own, so every tied node sits on a face node:
the tie is exact, and the offset between a shell's mid-surface and its face is carried by the brick, as bonded contact with the
shell's thickness effect carries it in other programs.

The lower adherend's far end is held: `clamped` (every freedom) or `pinned` (its line held in x, y and z, free to turn about y).
The upper adherend's far end carries the load, a force per unit width along x that keeps its direction, spread over the edge's
nodes as a quadratic edge spreads it (1/6, 2/3, 1/6 of each element's share); the end is `free` or `guided` (held in z, free
to turn). A pinned end with a free one is a mechanism and is refused. `large` follows the joint as its shape changes
(`*STEP, NLGEOM`, ADR-0142); without it the solve is linear, which for a single lap is only right at small loads.

The answer: the loaded end's displacement at every increment, the held end's reaction, and the adhesive's stresses at its nodes
along the centre line of the width (y = width / 2) at its bottom face, mid-thickness and top face: peel and shear in the global
axes, and in the bondline's own turned axes (the adhesive's mid-surface slope after deformation, read from its nodes). Stresses
are CalculiX's nodal values (extrapolated from the integration points and averaged between the bricks that share a node).

Not modeled: a yielding or failing adhesive, adhesive fillets, contact outside the overlap, ply failure, temperature. Nothing is
guessed: a missing value or an unknown key is refused (ADR-0003).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .calculix import CalculixResult, run_calculix
from .frd import read_frd
from .write_calculix import LargeDisplacement

HELD_ENDS = ("clamped", "pinned")
LOADED_ENDS = ("free", "guided")
UNITS = {"SI": (1.0, 1.0), "mm-MPa": (1e-3, 1e6)}  # length factor to m, stress factor to Pa
MOST_ELEMENTS = 40000
TIE_TOLERANCE = 0.01  # of the adhesive's thickness: tied nodes sit on face nodes, so any gap past this is a fault of the mesh


class LapJointError(ValueError):
    """The joint cannot be built as stated."""


@dataclass(frozen=True)
class PlyMaterial:
    """A ply's engineering constants in Pa: 1 along the fibres, 2 across them in the ply's plane, 3 through its thickness."""

    name: str
    e1: float
    e2: float
    e3: float
    nu12: float
    nu13: float
    nu23: float
    g12: float
    g13: float
    g23: float


@dataclass(frozen=True)
class Ply:
    thickness_m: float
    angle_deg: float  # fibres from x, counterclockwise seen from +z (ADR-0004)
    material: PlyMaterial


@dataclass(frozen=True)
class Adherend:
    length_m: float
    plies: tuple[Ply, ...] = ()  # bottom first
    modulus: float | None = None  # isotropic: Young's modulus (Pa), Poisson's ratio and thickness instead of plies
    poisson: float | None = None
    thickness_m: float | None = None

    @property
    def thickness(self) -> float:
        return sum(p.thickness_m for p in self.plies) if self.plies else float(self.thickness_m)


@dataclass(frozen=True)
class Adhesive:
    modulus: float  # Pa
    poisson: float
    thickness_m: float
    layers: int = 2  # bricks through the thickness


@dataclass(frozen=True)
class LapJoint:
    lower: Adherend  # held at its far end
    upper: Adherend  # pulled at its far end
    adhesive: Adhesive
    width_m: float
    overlap_m: float
    load_per_width: float  # N/m along +x on the upper adherend's far end
    element_size_m: float
    held: str = "clamped"
    loaded: str = "free"
    large: LargeDisplacement | None = None

    def __post_init__(self):
        for name, value in (("width", self.width_m), ("overlap", self.overlap_m), ("element size", self.element_size_m),
                            ("lower length", self.lower.length_m), ("upper length", self.upper.length_m)):
            if not (isinstance(value, (int, float)) and math.isfinite(value) and value > 0):
                raise LapJointError(f"The {name} must be a positive number, got {value!r}")
        if not math.isfinite(self.load_per_width):
            raise LapJointError("The load must be a finite number")
        for name, a in (("lower", self.lower), ("upper", self.upper)):
            if a.plies and a.modulus is not None:
                raise LapJointError(f"The {name} adherend states both plies and a modulus; state one")
            if not a.plies and (a.modulus is None or a.poisson is None or a.thickness_m is None):
                raise LapJointError(f"The {name} adherend needs plies, or a modulus, a Poisson's ratio and a thickness")
            if not a.plies and not (a.modulus > 0 and -1 < a.poisson < 0.5 and a.thickness_m > 0):
                raise LapJointError(f"The {name} adherend's modulus and thickness must be positive and its Poisson's ratio in (-1, 0.5)")
            if any(p.thickness_m <= 0 for p in a.plies):
                raise LapJointError(f"Every ply of the {name} adherend needs a positive thickness")
        if self.overlap_m > min(self.lower.length_m, self.upper.length_m) + 1e-12:
            raise LapJointError("The overlap cannot be longer than either adherend")
        ad = self.adhesive
        if not (ad.modulus > 0 and ad.thickness_m > 0 and -1 < ad.poisson < 0.5):
            raise LapJointError("The adhesive needs a positive modulus and thickness and a Poisson's ratio in (-1, 0.5)")
        if not (isinstance(ad.layers, int) and 1 <= ad.layers <= 8):
            raise LapJointError("The adhesive is meshed with 1 to 8 bricks through its thickness")
        if self.held not in HELD_ENDS:
            raise LapJointError(f"The held end is one of {', '.join(HELD_ENDS)}, got {self.held!r}")
        if self.loaded not in LOADED_ENDS:
            raise LapJointError(f"The loaded end is one of {', '.join(LOADED_ENDS)}, got {self.loaded!r}")
        if self.held == "pinned" and self.loaded == "free":
            raise LapJointError("A pinned end with a free loaded end can turn as a whole: guide the loaded end or clamp the held one")


# --- the mesh -----------------------------------------------------------------------------------------------------------


def _divisions(length: float, size: float) -> int:
    return max(1, math.ceil(length / size - 1e-9))


def _line(start: float, end: float, size: float) -> np.ndarray:
    return np.linspace(start, end, _divisions(end - start, size) + 1)


@dataclass
class JointMesh:
    """Nodes (mm) and elements of the three bodies, and the sets the deck names."""

    nodes: dict[int, tuple[float, float, float]]
    lower: list[list[int]]
    upper: list[list[int]]
    adhesive: list[list[int]]
    lower_overlap: list[int]  # element numbers (1-based, in deck order) whose top face is tied
    upper_overlap: list[int]
    adhesive_bottom: list[int]
    adhesive_top: list[int]
    held: list[int]
    loaded: dict[int, float]  # node -> share of the edge's force
    loaded_middle: int
    levels: tuple[float, ...]  # the adhesive's node heights (mm), bottom first
    width_mm: float

    @property
    def element_count(self) -> int:
        return len(self.lower) + len(self.upper) + len(self.adhesive)


def build_mesh(joint: LapJoint) -> JointMesh:
    mm = 1e3
    h = joint.element_size_m * mm
    c = joint.overlap_m * mm
    w = joint.width_m * mm
    tl, ta, tu = joint.lower.thickness * mm, joint.adhesive.thickness_m * mm, joint.upper.thickness * mm
    x_lower = np.concatenate([_line(c - joint.lower.length_m * mm, 0.0, h)[:-1], _line(0.0, c, h)]) if joint.lower.length_m * mm > c + 1e-9 \
        else _line(0.0, c, h)
    x_overlap = _line(0.0, c, h)
    x_upper = np.concatenate([x_overlap[:-1], _line(c, joint.upper.length_m * mm, h)]) if joint.upper.length_m * mm > c + 1e-9 else x_overlap
    ys = _line(0.0, w, h)
    ny = len(ys) - 1
    layers = joint.adhesive.layers
    levels = tuple(float(z) for z in np.linspace(tl, tl + ta, 2 * layers + 1))
    estimate = (len(x_lower) + len(x_upper) - 2 + (len(x_overlap) - 1) * layers) * ny
    if estimate > MOST_ELEMENTS:
        raise LapJointError(f"This element size makes about {estimate} elements; the most solved here is {MOST_ELEMENTS}: use a larger size")
    nodes: dict[tuple[float, float, float], int] = {}

    def node(x: float, y: float, z: float) -> int:
        key = (round(float(x), 9), round(float(y), 9), round(float(z), 9))
        if key not in nodes:
            nodes[key] = len(nodes) + 1
        return nodes[key]

    def shell(xs: np.ndarray, z: float) -> list[list[int]]:
        out = []
        for i in range(len(xs) - 1):
            for j in range(ny):
                x0, x1, y0, y1 = xs[i], xs[i + 1], ys[j], ys[j + 1]
                xm, ym = (x0 + x1) / 2, (y0 + y1) / 2
                out.append([node(x0, y0, z), node(x1, y0, z), node(x1, y1, z), node(x0, y1, z),
                            node(xm, y0, z), node(x1, ym, z), node(xm, y1, z), node(x0, ym, z)])
        return out

    lower = shell(x_lower, tl / 2)
    upper = shell(x_upper, tl + ta + tu / 2)
    adhesive = []
    for i in range(len(x_overlap) - 1):
        for j in range(ny):
            for k in range(layers):
                x0, x1, y0, y1 = x_overlap[i], x_overlap[i + 1], ys[j], ys[j + 1]
                z0, zm, z1 = levels[2 * k], levels[2 * k + 1], levels[2 * k + 2]
                xm, ym = (x0 + x1) / 2, (y0 + y1) / 2
                corners = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1),
                           (xm, y0, z0), (x1, ym, z0), (xm, y1, z0), (x0, ym, z0), (xm, y0, z1), (x1, ym, z1), (xm, y1, z1), (x0, ym, z1),
                           (x0, y0, zm), (x1, y0, zm), (x1, y1, zm), (x0, y1, zm)]
                adhesive.append([node(*p) for p in corners])
    by_number = {n: k for k, n in nodes.items()}

    def centre_x(element: list[int]) -> float:
        return (by_number[element[0]][0] + by_number[element[1]][0]) / 2

    lower_overlap = [k + 1 for k, e in enumerate(lower) if 0.0 < centre_x(e) < c]
    upper_overlap = [len(lower) + k + 1 for k, e in enumerate(upper) if 0.0 < centre_x(e) < c]
    bottom = sorted(n for k, n in nodes.items() if abs(k[2] - levels[0]) < 1e-9)
    top = sorted(n for k, n in nodes.items() if abs(k[2] - levels[-1]) < 1e-9)
    x_held, x_load = float(x_lower[0]), float(x_upper[-1])
    held = sorted(n for k, n in nodes.items() if abs(k[0] - x_held) < 1e-9 and abs(k[2] - tl / 2) < 1e-9)
    z_upper = tl + ta + tu / 2
    loaded: dict[int, float] = {}
    for j in range(ny):
        y0, y1 = ys[j], ys[j + 1]
        for y, share in ((y0, 1 / 6), (y1, 1 / 6), ((y0 + y1) / 2, 2 / 3)):
            n = nodes[(round(x_load, 9), round(float(y), 9), round(z_upper, 9))]
            loaded[n] = loaded.get(n, 0.0) + share * (y1 - y0) / w
    middle = min(loaded, key=lambda n: abs(by_number[n][1] - w / 2))
    return JointMesh(nodes=by_number, lower=lower, upper=upper, adhesive=adhesive, lower_overlap=lower_overlap, upper_overlap=upper_overlap,
                     adhesive_bottom=bottom, adhesive_top=top, held=held, loaded=loaded, loaded_middle=middle, levels=levels, width_mm=w)


# --- the deck -----------------------------------------------------------------------------------------------------------


def _g(value: float) -> str:
    return f"{value:.10g}"


def _rows(numbers: list[int], per_line: int = 12) -> list[str]:
    return [", ".join(str(n) for n in numbers[i:i + per_line]) for i in range(0, len(numbers), per_line)]


def _orientation(angle_deg: float) -> str:
    return "OR" + (f"{angle_deg:g}".replace("-", "M").replace(".", "P"))


def _section(name: str, adherend: Adherend) -> list[str]:
    if not adherend.plies:
        return [f"*SHELL SECTION, ELSET={name}, MATERIAL={name}-MAT", _g(adherend.thickness_m * 1e3)]
    return [f"*SHELL SECTION, ELSET={name}, COMPOSITE"] + \
        [f"{_g(p.thickness_m * 1e3)}, , {p.material.name}, {_orientation(p.angle_deg)}" for p in adherend.plies]


def write_deck(joint: LapJoint, mesh: JointMesh | None = None) -> str:
    """The CalculiX deck in N, mm and MPa."""
    mesh = mesh or build_mesh(joint)
    out = ["*HEADING", "Bonded single-lap joint: shells tied through a solid adhesive (Anisotropy, ADR-0194). Units N, mm, MPa.", "*NODE"]
    out += [f"{n}, {_g(x)}, {_g(y)}, {_g(z)}" for n, (x, y, z) in sorted(mesh.nodes.items())]
    number = 0
    for name, kind, elements in (("LOWER", "S8R", mesh.lower), ("UPPER", "S8R", mesh.upper), ("ADHESIVE", "C3D20", mesh.adhesive)):
        out.append(f"*ELEMENT, TYPE={kind}, ELSET={name}")
        for element in elements:
            number += 1
            row = [number] + element
            out.append(", ".join(map(str, row[:16])) + ("," if len(row) > 16 else ""))
            if len(row) > 16:
                out.append(", ".join(map(str, row[16:])))
    out += ["*NSET, NSET=ADHESIVE-BOTTOM"] + _rows(mesh.adhesive_bottom) + ["*NSET, NSET=ADHESIVE-TOP"] + _rows(mesh.adhesive_top)
    out += ["*NSET, NSET=HELD"] + _rows(mesh.held) + ["*NSET, NSET=LOADED"] + _rows(sorted(mesh.loaded))
    out += ["*NSET, NSET=LOADED-MIDDLE", str(mesh.loaded_middle)]
    out += ["*SURFACE, NAME=LOWER-TOP, TYPE=ELEMENT"] + [f"{e}, S2" for e in mesh.lower_overlap]
    out += ["*SURFACE, NAME=UPPER-BOTTOM, TYPE=ELEMENT"] + [f"{e}, S1" for e in mesh.upper_overlap]
    out += ["*SURFACE, NAME=ADHESIVE-BOTTOM-NODES, TYPE=NODE", "ADHESIVE-BOTTOM", "*SURFACE, NAME=ADHESIVE-TOP-NODES, TYPE=NODE", "ADHESIVE-TOP"]
    tolerance = _g(TIE_TOLERANCE * joint.adhesive.thickness_m * 1e3)
    out += [f"*TIE, NAME=BOND-LOWER, POSITION TOLERANCE={tolerance}", "ADHESIVE-BOTTOM-NODES, LOWER-TOP",
            f"*TIE, NAME=BOND-UPPER, POSITION TOLERANCE={tolerance}", "ADHESIVE-TOP-NODES, UPPER-BOTTOM"]
    materials: dict[str, PlyMaterial] = {}
    angles: set[float] = set()
    for name, adherend in (("LOWER", joint.lower), ("UPPER", joint.upper)):
        if adherend.plies:
            for p in adherend.plies:
                if p.material.name in materials and materials[p.material.name] != p.material:
                    raise LapJointError(f"Two different ply materials are both named {p.material.name!r}")
                materials[p.material.name] = p.material
                angles.add(p.angle_deg)
        else:
            out += [f"*MATERIAL, NAME={name}-MAT", "*ELASTIC", f"{_g(adherend.modulus / 1e6)}, {_g(adherend.poisson)}"]
    for m in materials.values():
        out += [f"*MATERIAL, NAME={m.name}", "*ELASTIC, TYPE=ENGINEERING CONSTANTS",
                ", ".join(_g(v) for v in (m.e1 / 1e6, m.e2 / 1e6, m.e3 / 1e6, m.nu12, m.nu13, m.nu23, m.g12 / 1e6, m.g13 / 1e6)),
                f"{_g(m.g23 / 1e6)}, 0."]
    out += ["*MATERIAL, NAME=ADHESIVE-MAT", "*ELASTIC", f"{_g(joint.adhesive.modulus / 1e6)}, {_g(joint.adhesive.poisson)}"]
    for angle in sorted(angles):
        a = math.radians(angle)
        out += [f"*ORIENTATION, NAME={_orientation(angle)}", f"{_g(math.cos(a))}, {_g(math.sin(a))}, 0., {_g(-math.sin(a))}, {_g(math.cos(a))}, 0."]
    out += _section("LOWER", joint.lower) + _section("UPPER", joint.upper)
    out += ["*SOLID SECTION, ELSET=ADHESIVE, MATERIAL=ADHESIVE-MAT"]
    out += ["*BOUNDARY", f"HELD, 1, {6 if joint.held == 'clamped' else 3}"]
    if joint.loaded == "guided":
        out += ["LOADED, 3, 3"]
    large = joint.large
    if large is None:
        out += ["*STEP", "*STATIC"]
    else:
        out += [f"*STEP, NLGEOM, INC={large.most}", "*STATIC", f"{_g(large.first)}, 1."]
    total = joint.load_per_width * 1e-3 * mesh.width_mm  # N
    out.append("*CLOAD")
    out += [f"{n}, 1, {_g(share * total)}" for n, share in sorted(mesh.loaded.items())]
    prints = ["*NODE PRINT, NSET=LOADED-MIDDLE", "U", "*NODE PRINT, NSET=HELD, TOTALS=ONLY", "RF"]
    files = ["*NODE FILE", "U", "*EL FILE", "S"]
    if large is None:
        out += prints + files + ["*END STEP"]
    else:
        # CalculiX writes prints and files at one frequency per step. The followed step prints at every increment and writes no
        # file; a second step of one increment under the same load, already in balance, writes the result file once.
        out += prints + ["*END STEP", "*STEP, NLGEOM, INC=2", "*STATIC", "1., 1."] + files + ["*END STEP"]
    return "\n".join(out) + "\n"


# --- the answer ---------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class AlongTheBond:
    """The adhesive's stresses (Pa) at its nodes along the width's centre line at one height, x in m from the overlap's start."""

    height: str  # "bottom", "middle" or "top"
    y_m: float  # the node row's place across the width
    x_m: tuple[float, ...]
    peel: tuple[float, ...]  # sigma_zz, global axes
    shear: tuple[float, ...]  # sigma_xz, global axes
    peel_bond: tuple[float, ...]  # normal to the bondline as it has turned
    shear_bond: tuple[float, ...]  # along it


@dataclass(frozen=True)
class JointResult:
    load_fractions: tuple[float, ...]
    loaded_end: tuple[tuple[float, float, float], ...]  # m, at each fraction, the loaded edge's middle node
    reaction: tuple[float, float, float]  # N, the held end's total at the last increment
    along: tuple[AlongTheBond, ...]
    load: float  # N, the whole applied force
    average_shear: float  # Pa, load / bonded area
    carried: tuple[float, float]  # N, the shear stress sigma_xz added up over the adhesive's bottom and top faces (undeformed area)
    solve: CalculixResult | None = field(default=None, compare=False, repr=False)

    def peak(self, quantity: str, height: str = "middle") -> tuple[float, float]:
        """The largest value of `peel`, `shear`, `peel_bond` or `shear_bond` at a height, and its x (m)."""
        row = next(a for a in self.along if a.height == height)
        values = np.asarray(getattr(row, quantity))
        k = int(np.argmax(values))
        return float(values[k]), row.x_m[k]


def _history(dat_text: str) -> tuple[tuple[float, ...], tuple[tuple[float, float, float], ...], tuple[float, float, float]]:
    fractions, ends, reaction = [], [], (math.nan,) * 3
    lines = dat_text.splitlines()
    for i, line in enumerate(lines):
        text = line.strip()
        time = float(text.split()[-1]) if text.startswith(("displacements", "total force")) else 0.0
        if time > 1.0 + 1e-9:
            continue  # the second step's print, at the same load (a followed solve's step that writes the file)
        if text.startswith("displacements (vx,vy,vz) for set LOADED-MIDDLE"):
            fractions.append(time)
            row = next(lines[k] for k in range(i + 1, len(lines)) if lines[k].strip())
            ends.append(tuple(float(v) * 1e-3 for v in row.split()[1:4]))
        elif text.startswith("total force (fx,fy,fz) for set HELD"):
            row = next(lines[k] for k in range(i + 1, len(lines)) if lines[k].strip())
            reaction = tuple(float(v) for v in row.split()[:3])
    if not fractions:
        raise LapJointError("CalculiX printed no displacement of the loaded end: the solve did not finish")
    return tuple(fractions), tuple(ends), reaction


def bond_profiles(mesh: JointMesh, stress: dict[int, tuple[float, ...]], displacement: dict[int, tuple[float, ...]]) -> tuple[AlongTheBond, ...]:
    """Peel and shear along the centre line of the width at the adhesive's bottom, middle and top, in global axes and in the
    bondline's turned axes. The turn at a station is the slope of the line joining the deformed bottom and top-face rows (the
    adhesive's mid-surface) between its neighbours."""
    centre = mesh.width_mm / 2
    rows: dict[float, int] = {}
    for n, p in mesh.nodes.items():
        if n in stress and abs(p[2] - mesh.levels[0]) < 1e-9:
            rows[round(p[1], 9)] = rows.get(round(p[1], 9), 0) + 1
    nearest = min(abs(v - centre) for v in rows)
    gap = min((b - a for a, b in zip(sorted(rows), sorted(rows)[1:])), default=0.0)
    # the row nearest the centre, or one beside it within half a node spacing when that one also holds the midside nodes along x
    y = max((v for v in rows if abs(v - centre) <= nearest + gap / 2 + 1e-9), key=lambda v: (rows[v], -abs(v - centre)))
    out = []
    mid_level = mesh.levels[len(mesh.levels) // 2]

    def row_at(z: float) -> list[int]:
        found = [n for n, p in mesh.nodes.items() if abs(p[1] - y) < 1e-9 and abs(p[2] - z) < 1e-9 and n in stress]
        return sorted(found, key=lambda n: mesh.nodes[n][0])

    middle = row_at(mid_level)
    xs = np.array([mesh.nodes[n][0] for n in middle])
    zs = np.array([mesh.nodes[n][2] + displacement.get(n, (0.0, 0.0, 0.0))[2] for n in middle])
    xd = xs + np.array([displacement.get(n, (0.0, 0.0, 0.0))[0] for n in middle])
    turn = np.arctan(np.gradient(zs, xd)) if len(xs) > 1 else np.zeros(len(xs))
    for height, z in (("bottom", mesh.levels[0]), ("middle", mid_level), ("top", mesh.levels[-1])):
        row = row_at(z)
        s = np.array([stress[n] for n in row])  # SXX SYY SZZ SXY SYZ SZX, MPa
        a = np.interp([mesh.nodes[n][0] for n in row], xs, turn)
        sxx, szz, sxz = s[:, 0], s[:, 2], s[:, 5]
        cos, sin = np.cos(a), np.sin(a)
        peel_bond = sxx * sin ** 2 + szz * cos ** 2 - 2 * sxz * sin * cos
        shear_bond = (sxx - szz) * sin * cos + sxz * (cos ** 2 - sin ** 2)
        out.append(AlongTheBond(height=height, y_m=y * 1e-3, x_m=tuple(mesh.nodes[n][0] * 1e-3 for n in row), peel=tuple(szz * 1e6), shear=tuple(sxz * 1e6),
                                peel_bond=tuple(peel_bond * 1e6), shear_bond=tuple(shear_bond * 1e6)))
    return tuple(out)


def _serendipity(xi: float, eta: float) -> np.ndarray:
    corners = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
    n = [(1 + xi * a) * (1 + eta * b) * (xi * a + eta * b - 1) / 4 for a, b in corners]
    n += [(1 - xi ** 2) * (1 - eta) / 2, (1 + xi) * (1 - eta ** 2) / 2, (1 - xi ** 2) * (1 + eta) / 2, (1 - xi) * (1 - eta ** 2) / 2]
    return np.array(n)


def bond_force(mesh: JointMesh, stress: dict[int, tuple[float, ...]], layers: int) -> tuple[float, float]:
    """The shear stress sigma_xz added up over the adhesive's bottom and top faces (N): each face of eight nodes interpolated as
    its brick does and integrated by 3 x 3 Gauss points on its plan rectangle. In equilibrium it is the load, less what the
    adhesive's ends carry; a check, not a result."""
    gauss = [(-math.sqrt(0.6), 5 / 9), (0.0, 8 / 9), (math.sqrt(0.6), 5 / 9)]
    shapes = [(_serendipity(a, b), wa * wb) for a, wa in gauss for b, wb in gauss]
    totals = []
    for face in ("bottom", "top"):
        total = 0.0
        for k, element in enumerate(mesh.adhesive):
            layer = k % layers
            if (face == "bottom" and layer != 0) or (face == "top" and layer != layers - 1):
                continue
            nodes = element[0:4] + element[8:12] if face == "bottom" else element[4:8] + element[12:16]
            x0, y0 = mesh.nodes[nodes[0]][:2]
            x1, y1 = mesh.nodes[nodes[2]][:2]
            tau = np.array([stress[n][5] for n in nodes])
            total += sum(w * float(shape @ tau) for shape, w in shapes) * abs((x1 - x0) * (y1 - y0)) / 4
        totals.append(total)  # MPa mm^2 = N
    return totals[0], totals[1]


def solve_joint(joint: LapJoint, workdir: Path | str, ccx: str | Path | None = None, timeout_s: float = 1800.0, threads: int = 1,
                job: str = "lap-joint") -> JointResult:
    """Write the deck, solve it in CalculiX and read the answer."""
    workdir = Path(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    mesh = build_mesh(joint)
    deck = workdir / f"{job}.inp"
    deck.write_text(write_deck(joint, mesh), encoding="utf-8")
    run = run_calculix(deck, ccx=ccx, workdir=workdir, timeout_s=timeout_s, threads=threads)
    if run.returncode != 0 or run.errors:
        raise LapJointError(f"CalculiX stopped: {'; '.join(run.errors) or run.stdout[-400:]}")
    fractions, ends, reaction = _history(run.dat_text)
    if abs(fractions[-1] - 1.0) > 1e-6:
        raise LapJointError(f"The solve stopped at {fractions[-1]:.3g} of the load")
    frd = read_frd(run.frd_path)
    load = joint.load_per_width * joint.width_m
    return JointResult(load_fractions=fractions, loaded_end=ends, reaction=reaction, along=bond_profiles(mesh, frd.stress, frd.displacement),
                       load=load, average_shear=load / (joint.width_m * joint.overlap_m),
                       carried=bond_force(mesh, frd.stress, joint.adhesive.layers), solve=run)


# --- a stated table -----------------------------------------------------------------------------------------------------

ADHEREND_KEYS = {"length", "plies", "modulus", "poisson", "thickness"}
PLY_KEYS = {"thickness", "angle", "material"}
MATERIAL_KEYS = {"e1", "e2", "e3", "nu12", "nu13", "nu23", "g12", "g13", "g23"}
TOP_KEYS = {"units", "materials", "lower", "upper", "adhesive", "width", "overlap", "load_per_width", "element_size", "held", "loaded", "large"}


def _check(table: object, name: str, keys: set[str], required: set[str]) -> dict:
    if not isinstance(table, dict):
        raise LapJointError(f"{name} must be a table")
    unknown = sorted(set(table) - keys)
    if unknown:
        raise LapJointError(f"{name} has values this model does not read: {', '.join(unknown)}")
    missing = sorted(required - set(table))
    if missing:
        raise LapJointError(f"{name} is missing: {', '.join(missing)}")
    return table


def joint_from_dict(data: dict) -> LapJoint:
    """A joint from a table in `units` "SI" or "mm-MPa" (load per width in N/mm there). Ply materials are named in [materials]."""
    _check(data, "The joint", TOP_KEYS, {"units", "lower", "upper", "adhesive", "width", "overlap", "load_per_width", "element_size"})
    if data["units"] not in UNITS:
        raise LapJointError(f"units is one of {', '.join(UNITS)}, got {data['units']!r}")
    length, stress = UNITS[data["units"]]
    materials = {}
    for name, m in (data.get("materials") or {}).items():
        _check(m, f"Material {name}", MATERIAL_KEYS, MATERIAL_KEYS)
        materials[name] = PlyMaterial(name=name, **{k: float(m[k]) * (stress if k[0] in "eg" else 1.0) for k in MATERIAL_KEYS})

    def adherend(table: dict, name: str) -> Adherend:
        _check(table, f"The {name} adherend", ADHEREND_KEYS, {"length"})
        plies = []
        for k, p in enumerate(table.get("plies") or []):
            _check(p, f"Ply {k + 1} of the {name} adherend", PLY_KEYS, PLY_KEYS)
            if p["material"] not in materials:
                raise LapJointError(f"Ply {k + 1} of the {name} adherend names {p['material']!r}, which [materials] does not state")
            plies.append(Ply(thickness_m=float(p["thickness"]) * length, angle_deg=float(p["angle"]), material=materials[p["material"]]))
        return Adherend(length_m=float(table["length"]) * length, plies=tuple(plies),
                        modulus=None if "modulus" not in table else float(table["modulus"]) * stress,
                        poisson=None if "poisson" not in table else float(table["poisson"]),
                        thickness_m=None if "thickness" not in table else float(table["thickness"]) * length)

    ad = _check(data["adhesive"], "The adhesive", {"modulus", "poisson", "thickness", "layers"}, {"modulus", "poisson", "thickness"})
    large = data.get("large", False)
    if not isinstance(large, bool):
        raise LapJointError("large is true or false")
    return LapJoint(lower=adherend(data["lower"], "lower"), upper=adherend(data["upper"], "upper"),
                    adhesive=Adhesive(modulus=float(ad["modulus"]) * stress, poisson=float(ad["poisson"]), thickness_m=float(ad["thickness"]) * length,
                                      layers=int(ad.get("layers", 2))),
                    width_m=float(data["width"]) * length, overlap_m=float(data["overlap"]) * length,
                    load_per_width=float(data["load_per_width"]) * stress * length, element_size_m=float(data["element_size"]) * length,
                    held=data.get("held", "clamped"), loaded=data.get("loaded", "free"), large=LargeDisplacement() if large else None)


# --- the report and the command ---------------------------------------------------------------------------------------


def joint_report(result: JointResult) -> dict:
    """The answer in N, mm and MPa, for a page, a tool or a record: the loaded end's path, the held end's force, the shear the bond
    carries, the largest peel and shear at each height with their places, and the values along the bond."""
    def mpa(values) -> list[float]:
        return [round(v / 1e6, 6) for v in values]

    heights = {}
    for row in result.along:
        peaks = {}
        for quantity in ("peel", "shear", "peel_bond", "shear_bond"):
            value, x = result.peak(quantity, row.height)
            peaks[quantity] = {"value": round(value / 1e6, 6), "x": round(x * 1e3, 6)}
        heights[row.height] = {"y": round(row.y_m * 1e3, 6), "x": [round(x * 1e3, 6) for x in row.x_m], "peel": mpa(row.peel),
                               "shear": mpa(row.shear), "peel_bond": mpa(row.peel_bond), "shear_bond": mpa(row.shear_bond), "largest": peaks}
    return {
        "units": {"force": "N", "length": "mm", "stress": "MPa"},
        "load": round(result.load, 6),
        "average_shear": round(result.average_shear / 1e6, 6),
        "loaded_end": [{"fraction": round(f, 6), "displacement": [round(v * 1e3, 6) for v in u]}
                       for f, u in zip(result.load_fractions, result.loaded_end)],
        "reaction": [round(v, 6) for v in result.reaction],
        "carried": {"bottom": round(result.carried[0], 6), "top": round(result.carried[1], 6)},
        "along_the_bond": heights,
        "ends_note": "The adhesive's square ends are singular in elasticity: a value at an end node grows as the mesh is refined.",
    }


def main(argv: list[str] | None = None) -> int:
    """`python -m anisotropy_fea.lap_joint joint.toml out/ [--threads N]`: solve a joint stated in a table and write
    lap-joint.json beside the deck and CalculiX's files."""
    import argparse
    import json
    import tomllib

    parser = argparse.ArgumentParser(description="Solve a bonded single-lap joint in CalculiX (ADR-0194).")
    parser.add_argument("table", type=Path, help="the joint's table (TOML)")
    parser.add_argument("out", type=Path, help="the folder for the deck, CalculiX's files and lap-joint.json")
    parser.add_argument("--threads", type=int, default=1)
    args = parser.parse_args(argv)
    try:
        joint = joint_from_dict(tomllib.loads(args.table.read_text(encoding="utf-8")))
        result = solve_joint(joint, args.out, threads=args.threads)
    except (LapJointError, tomllib.TOMLDecodeError, OSError) as error:
        print(f"lap joint: {error}")
        return 2
    report = joint_report(result)
    (args.out / "lap-joint.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    middle = report["along_the_bond"]["middle"]["largest"]
    end = report["loaded_end"][-1]["displacement"]
    print(f"Loaded end moves {end[0]:.4g} mm along and {end[2]:.4g} mm out of the plane; at the adhesive's mid-thickness the largest "
          f"peel is {middle['peel']['value']:.4g} MPa at x = {middle['peel']['x']:.4g} mm and the largest shear "
          f"{middle['shear']['value']:.4g} MPa at x = {middle['shear']['x']:.4g} mm.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
