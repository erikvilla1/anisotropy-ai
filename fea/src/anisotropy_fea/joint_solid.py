"""A stepped-lap bonded joint solved in CalculiX as solid bricks (ADR-0231): the joint the engineer's table states
(`anisotropy_engine.joint`, ADR-0184), built in three dimensions as a strip of its width, so that what the hand-worked answer
leaves out can be seen and the hand answer checked.

    x  along the joint from its start (the load-out adherend's tip) to its far end, as the table's x; each adherend runs on
       alone for `lead` beyond the joint
    y  across the width, 0 to `width`
    z  through the thickness from the load-out adherend's lower face at z = 0: the load-out adherend, the adhesive on every
       step's tread, then the load-in adherend

Three solid regions of twenty-node bricks with reduced integration (C3D20R), each with its own isotropic material, sharing their
nodes where they meet: the bond is perfect, with no contact surfaces and no sliding. The adhesive has `layers` bricks through
its thickness. Where a step ends, the load-in adherend's ply end and the adhesive under it stop a gap short of the load-out
adherend's riser (one bondline's thickness unless stated), so the step faces carry nothing and all the load crosses the
treads, as the hand model takes it. Along x the bricks are
`end_size` long at every step's two ends and grow by `growth` from there up to `largest`; across the width they are finer
toward the two free edges.

Supports and load. The load-out adherend's lower face is held from moving through the thickness (u_z = 0): the model is half
of a joint that is the same on both sides of that face, or a joint backed against bending. The load-out adherend's far end
face is held along the joint (u_x = 0) and one line of it at mid-width across the width (u_y = 0). The load-in adherend's end
face is pulled by a uniform traction that adds up to the load per unit width.

A double lap (ADR-0231 amendment 6) is the same on both sides of the middle plane of the adherend in its middle, so half of it is
built and that plane is the face held. `held` names that adherend. Where it is the load-in one the half is built turned end for
end (`SolidJoint.turned`), the load-in adherend as the lower one, and `solve_joint` gives the answer back along the table's own x
and by the table's own names; the load-in adherend's end is then the one held along the joint and the load-out one's is pulled.

The answer. The held end's force; along the bond, at every column of adhesive bricks, the shear stress (minus tau_xz, positive
as a tension load passes into the load-out adherend) and the peel stress (sigma_z) averaged through the bondline's thickness
and across the width, with the largest and smallest values at any integration point of the column; and the largest shear and
peel at any integration point of the adhesive. The mean shear along the bond adds up to the load, which the report states as
a check. A value at a square corner of a step rises without limit as
the mesh is refined: it is reported apart, and it is for the settle rule to say so, not for one mesh.

The hand model's assumptions (`assumptions="hand"`, ADR-0231 amendment 1). The same mesh can be solved as the hand-worked
answer's own model, to show that the two agree before they are compared where they should differ: every node is held through
the thickness and across the width, so nothing bends, peels or narrows; each adherend is given no Poisson's ratio and a shear
stiffness through its thickness a thousand times its modulus, so it only stretches, the same at every height; and the adhesive
is given its shear modulus in the x-z plane and next to no stiffness along the joint, so it only shears and presses on no
riser. What is left is the shear-lag model of ADR-0130 on the solid's mesh, and `hand_check` holds its shear at the hand
answer's stations, and the load passed to the load-out adherend at every step boundary, to the hand answer.

Not modeled: a yielding or failing adhesive, adhesive fillets, laminate adherends ply by ply (each adherend is one isotropic
material with the table's modulus along the load), temperature, a joint that bends freely. Nothing is guessed: the table gives
no Poisson's ratio, so each is stated here, and a missing or impossible value is refused (ADR-0003).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

from anisotropy_engine.joint import Joint

from .calculix import CalculixResult, run_calculix

MOST_ELEMENTS = 40000
MM, MPA = 1e3, 1e-6  # the deck is written in mm, N and MPa
REGIONS = ("load_out", "adhesive", "load_in")
ASSUMPTIONS = ("full", "hand")
STIFF_IN_SHEAR = 1000.0  # hand assumptions: an adherend's shear modulus through its thickness, in its Young's moduli
SOFT_ALONG = 1e-6  # hand assumptions: the adhesive's modulus along the joint, in its shear moduli
AGREES_WITHIN = 0.01  # of the largest hand shear, or of the load
# A twenty-node brick's nodes as steps on a lattice of corner and mid-side points, in CalculiX's order.
BRICK = ((0, 0, 0), (2, 0, 0), (2, 2, 0), (0, 2, 0), (0, 0, 2), (2, 0, 2), (2, 2, 2), (0, 2, 2), (1, 0, 0), (2, 1, 0), (1, 2, 0), (0, 1, 0),
         (1, 0, 2), (2, 1, 2), (1, 2, 2), (0, 1, 2), (0, 0, 1), (2, 0, 1), (2, 2, 1), (0, 2, 1))


class SolidJointError(ValueError):
    """The joint cannot be built as stated."""


def _positive(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
        raise SolidJointError(f"{name} must be a positive, finite number, got {value!r}")
    return float(value)


def _poisson(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value < 0.5:
        raise SolidJointError(f"{name} must be a Poisson's ratio from 0 to less than 0.5, got {value!r}")
    return float(value)


@dataclass(frozen=True)
class SolidJoint:
    """One adhesive of a stated joint as a solid model, in SI. `steps` are the table's (length, load-out thickness and modulus,
    load-in thickness and modulus); the mesh sizes are lengths in metres."""

    steps: tuple[tuple[float, float, float, float, float], ...]  # length, load-out thickness, load-out modulus, load-in thickness, load-in modulus
    adhesive_shear_modulus: float
    adhesive_thickness_m: float
    load_n_per_m: float
    width_m: float
    poisson_load_in: float
    poisson_load_out: float
    poisson_adhesive: float
    layers: int = 2
    end_size_m: float | None = None  # a brick's length at a step's end; the adhesive's thickness when not stated
    growth: float = 1.7
    largest_m: float | None = None  # the longest brick; a sixth of the shortest step when not stated
    across: int = 6
    lead_m: float | None = None  # each adherend alone beyond the joint; three times the joint's greatest thickness when not stated
    gap_m: float | None = None  # how far a ply end and its tread's adhesive stop short of the riser; the adhesive's thickness when not stated
    assumptions: str = "full"  # "full": three isotropic solids; "hand": the hand-worked model's assumptions on the same mesh
    held: str = "load_out"  # the adherend whose lower face is held through the thickness: the one in the middle of a double lap, half of it

    def __post_init__(self):
        if not self.steps:
            raise SolidJointError("A joint needs at least one step")
        if self.held not in ("load_out", "load_in"):
            raise SolidJointError(f"The adherend held through the thickness must be load_out or load_in, got {self.held!r}")
        if self.assumptions not in ASSUMPTIONS:
            raise SolidJointError(f"The model's assumptions must be one of {', '.join(ASSUMPTIONS)}, got {self.assumptions!r}")
        for number, (length, out, out_modulus, inn, in_modulus) in enumerate(self.steps, 1):
            for value, name in ((length, "length"), (out, "load-out thickness"), (out_modulus, "load-out modulus"), (inn, "load-in thickness"),
                                (in_modulus, "load-in modulus")):
                _positive(value, f"Step {number}'s {name}")
        for number in range(1, len(self.steps)):
            before, after = self.steps[number - 1], self.steps[number]
            if after[1] < before[1] * (1 - 1e-9) or after[3] > before[3] * (1 + 1e-9):
                raise SolidJointError(f"Step {number + 1} cannot be built as a solid yet: along the joint the load-out adherend must keep its thickness or "
                                      f"grow, and the load-in adherend keep its thickness or thin, step by step")
            if before[2] != after[2] or before[4] != after[4]:
                raise SolidJointError(f"Step {number + 1} states a modulus of its own: the solid model takes one modulus for each adherend")
        _positive(self.adhesive_shear_modulus, "The adhesive's shear modulus")
        ta = _positive(self.adhesive_thickness_m, "The adhesive's thickness")
        if isinstance(self.load_n_per_m, bool) or not isinstance(self.load_n_per_m, (int, float)) or not math.isfinite(self.load_n_per_m) or self.load_n_per_m == 0:
            raise SolidJointError(f"The load must be a finite number other than zero, got {self.load_n_per_m!r}")
        _positive(self.width_m, "The width")
        _poisson(self.poisson_load_in, "The load-in adherend's Poisson's ratio")
        _poisson(self.poisson_load_out, "The load-out adherend's Poisson's ratio")
        _poisson(self.poisson_adhesive, "The adhesive's Poisson's ratio")
        if isinstance(self.layers, bool) or not isinstance(self.layers, int) or not 1 <= self.layers <= 8:
            raise SolidJointError(f"The bricks through the adhesive must be a whole number from 1 to 8, got {self.layers!r}")
        if isinstance(self.across, bool) or not isinstance(self.across, int) or not 2 <= self.across <= 20:
            raise SolidJointError(f"The bricks across the width must be a whole number from 2 to 20, got {self.across!r}")
        if not 1.0 <= self.growth <= 3.0:
            raise SolidJointError(f"The growth of the bricks' length must be from 1 to 3, got {self.growth!r}")
        shortest = min(step[0] for step in self.steps)
        if shortest <= 4 * ta or (self.gap_m is not None and shortest <= 4 * self.gap_m):
            raise SolidJointError("A step is no longer than four times the adhesive's thickness or the gap in front of a riser: too short to build with its ends left open")
        for value, name in ((self.end_size_m, "The bricks' length at a step's end"), (self.largest_m, "The longest brick"), (self.lead_m, "The adherends' length beyond the joint"),
                            (self.gap_m, "The gap in front of a riser")):
            if value is not None:
                _positive(value, name)

    def turned(self) -> "SolidJoint":
        """The same joint read from its other end, where the load-out adherend is the one the load comes in through."""
        return replace(self, steps=tuple((length, inn, in_modulus, out, out_modulus) for length, out, out_modulus, inn, in_modulus in reversed(self.steps)),
                       poisson_load_in=self.poisson_load_out, poisson_load_out=self.poisson_load_in, held="load_in" if self.held == "load_out" else "load_out")

    @property
    def gap(self) -> float:
        return self.gap_m if self.gap_m is not None else self.adhesive_thickness_m

    @property
    def end_size(self) -> float:
        return self.end_size_m if self.end_size_m is not None else self.adhesive_thickness_m

    @property
    def largest(self) -> float:
        return max(self.end_size, self.largest_m if self.largest_m is not None else min(step[0] for step in self.steps) / 6)

    @property
    def thickness_m(self) -> float:
        return max(step[1] + self.adhesive_thickness_m + step[3] for step in self.steps)

    @property
    def lead(self) -> float:
        return self.lead_m if self.lead_m is not None else 3 * self.thickness_m

    @property
    def length_m(self) -> float:
        return sum(step[0] for step in self.steps)


def solid_joint(joint: Joint, adhesive: int, load_n_per_m: float, width_m: float, poisson_load_in: float, poisson_load_out: float,
                poisson_adhesive: float, **mesh) -> SolidJoint:
    """The solid model of a stated joint for one of its adhesives (counted from 0) under a load per unit width."""
    if isinstance(adhesive, bool) or not isinstance(adhesive, int) or not 0 <= adhesive < len(joint.adhesives):
        raise SolidJointError(f"The joint states {len(joint.adhesives)} adhesive(s); adhesive {adhesive!r} is not one of them")
    if joint.doubler:  # the solid model has one cut end on each side (ADR-0231): an adherend that runs on past both ends of the bond is not built
        raise SolidJointError("A doubler on an adherend that runs on past both its ends is worked by hand, and is not built as a solid yet")
    stated = joint.adhesives[adhesive][1]
    steps = tuple((s.length_m, s.outer_thickness_m, s.outer_modulus_pa, s.inner_thickness_m, s.inner_modulus_pa) for s in joint.steps)
    return SolidJoint(steps=steps, adhesive_shear_modulus=stated.shear_modulus_pa, adhesive_thickness_m=stated.thickness_m, load_n_per_m=load_n_per_m,
                      width_m=width_m, poisson_load_in=poisson_load_in, poisson_load_out=poisson_load_out, poisson_adhesive=poisson_adhesive,
                      held=joint.middle or "load_out", **mesh)


# --- the mesh ---------------------------------------------------------------------------------------------------------


def graded(start: float, end: float, first: float, growth: float, largest: float, both: bool) -> np.ndarray:
    """Points from `start` to `end`: bricks `first` long at `start` (and at `end` too when `both`), each `growth` times the one
    before up to `largest`, the rest shared equally."""
    length = end - start
    sizes: list[float] = []
    size = min(first, largest)
    while sum(sizes) + size < (length / 2 if both else length) - 1e-12 * max(1.0, abs(length)) and size < largest:
        sizes.append(size)
        size = min(size * growth, largest)
    rest = length - (2 if both else 1) * sum(sizes)
    count = max(1, math.ceil(rest / largest - 1e-9))
    sequence = sizes + [rest / count] * count + (sizes[::-1] if both else [])
    points = start + np.concatenate([[0.0], np.cumsum(sequence)])
    points[-1] = end
    return points


@dataclass
class SolidMesh:
    nodes: np.ndarray  # (n, 3) in metres; node numbers are rows + 1
    bricks: np.ndarray  # (e, 20) node numbers
    region: np.ndarray  # (e,) one of REGIONS for each brick
    cell: np.ndarray  # (e, 3) the brick's column along x, across y and through z
    xs: np.ndarray
    ys: np.ndarray
    zs: np.ndarray

    def count(self, region: str) -> int:
        return int(np.sum(self.region == region))


def build_mesh(joint: SolidJoint) -> SolidMesh:
    ta, first, grow, largest = joint.adhesive_thickness_m, joint.end_size, joint.growth, joint.largest
    bounds = np.concatenate([[0.0], np.cumsum([step[0] for step in joint.steps])])
    last = len(joint.steps) - 1
    xs = list((0.0 - graded(0.0, joint.lead, first, grow, largest, both=False))[::-1])
    for k in range(len(joint.steps)):
        riser = k < last and joint.steps[k + 1][1] > joint.steps[k][1] * (1 + 1e-9)
        if riser:  # the step's last column is the gap in front of the riser
            xs += list(graded(bounds[k], bounds[k + 1] - joint.gap, first, grow, largest, both=True)[1:]) + [bounds[k + 1]]
        else:
            xs += list(graded(bounds[k], bounds[k + 1], first, grow, largest, both=True)[1:])
    xs += list(graded(bounds[-1], bounds[-1] + joint.lead, first, grow, largest, both=False)[1:])
    xs = np.array(xs)

    levels = {0.0}
    for _, out, _, inn, _ in joint.steps:
        levels |= {round(out + ta * j / joint.layers, 12) for j in range(joint.layers + 1)} | {round(out + ta + inn, 12)}
    levels = sorted(levels)
    zs = [levels[0]]
    thickest = joint.thickness_m / 6
    for low, high in zip(levels, levels[1:]):
        if high - low < ta / (joint.layers * 1000):
            raise SolidJointError("Two steps' faces lie closer together than a thousandth of an adhesive brick: state the thicknesses so that they meet or differ")
        parts = max(1, math.ceil((high - low) / thickest - 1e-9))
        zs += [low + (high - low) * p / parts for p in range(1, parts + 1)]
    zs = np.array(zs)

    half = joint.across // 2
    side = np.array([(i / half) ** 1.6 for i in range(half + 1)]) / 2  # finer toward the free edge
    ys = np.concatenate([side, (1 - side[::-1])[1:]]) if joint.across % 2 == 0 else np.linspace(0, 1, joint.across + 1)
    ys = ys * joint.width_m

    def region(xc: float, zc: float) -> str | None:
        if xc < 0:
            _, out, _, inn, _ = joint.steps[0]
            return "load_in" if out + ta < zc < out + ta + inn else None
        if xc > bounds[-1]:
            return "load_out" if zc < joint.steps[-1][1] else None
        k = min(last, int(np.searchsorted(bounds, xc, side="right")) - 1)
        out, inn = joint.steps[k][1], joint.steps[k][3]
        if zc < out:
            return "load_out"
        if zc > out + ta + inn:
            return None
        if k < last and xc > bounds[k + 1] - joint.gap and zc < joint.steps[k + 1][1] + ta:
            return None  # the gap in front of the riser: the ply end and its tread's adhesive stop short of it
        return "adhesive" if zc < out + ta else "load_in"

    nx, ny, nz = len(xs) - 1, len(ys) - 1, len(zs) - 1
    lattice = (2 * nx + 1, 2 * ny + 1, 2 * nz + 1)
    index = lambda i, j, k: (i * lattice[1] + j) * lattice[2] + k  # noqa: E731
    bricks, regions, cells = [], [], []
    for i in range(nx):
        for k in range(nz):
            name = region((xs[i] + xs[i + 1]) / 2, (zs[k] + zs[k + 1]) / 2)
            if name is None:
                continue
            for j in range(ny):
                bricks.append([index(2 * i + a, 2 * j + b, 2 * k + c) for a, b, c in BRICK])
                regions.append(name)
                cells.append((i, j, k))
    if len(bricks) > MOST_ELEMENTS:
        raise SolidJointError(f"The mesh would have {len(bricks):,} bricks, more than the {MOST_ELEMENTS:,} this model solves: state larger bricks")
    bricks = np.array(bricks)
    used = np.unique(bricks)
    number = np.zeros(used.max() + 1, dtype=int)
    number[used] = np.arange(1, len(used) + 1)
    i, j, k = np.unravel_index(used, lattice)
    line = lambda points: np.insert((points[:-1] + points[1:]) / 2, np.arange(len(points)), points)  # noqa: E731  corners and mid-points in turn
    nodes = np.column_stack([line(xs)[i], line(ys)[j], line(zs)[k]])
    return SolidMesh(nodes=nodes, bricks=number[bricks], region=np.array(regions), cell=np.array(cells), xs=xs, ys=ys, zs=zs)


# --- the deck ---------------------------------------------------------------------------------------------------------


def _g(value: float) -> str:
    return f"{value:.9g}"


def _rows(numbers, per_line: int = 12) -> list[str]:
    numbers = [str(int(n)) for n in numbers]
    return [", ".join(numbers[a:a + per_line]) for a in range(0, len(numbers), per_line)]


def write_deck(joint: SolidJoint, mesh: SolidMesh | None = None) -> str:
    mesh = mesh or build_mesh(joint)
    nodes = mesh.nodes
    scale = max(joint.length_m, joint.thickness_m)
    near = lambda values, target: np.abs(values - target) < 1e-9 * scale  # noqa: E731
    lines = ["*HEADING", "A stepped-lap bonded joint as solid bricks (mm, N, MPa)", "*NODE, NSET=NALL"]
    lines += [f"{n + 1}, {_g(p[0] * MM)}, {_g(p[1] * MM)}, {_g(p[2] * MM)}" for n, p in enumerate(nodes)]
    for name in REGIONS:
        lines.append(f"*ELEMENT, TYPE=C3D20R, ELSET=E_{name.upper()}")
        for e in np.nonzero(mesh.region == name)[0]:
            brick = mesh.bricks[e]
            lines += [f"{e + 1}, " + ", ".join(map(str, brick[:15])) + ",", ", ".join(map(str, brick[15:]))]
    lines += ["*ELSET, ELSET=EALL", ", ".join(f"E_{name.upper()}" for name in REGIONS)]
    far = float(mesh.xs[-1])
    for name, mask in (("N_FACE", near(nodes[:, 2], 0.0)), ("N_HELD", near(nodes[:, 0], far)),
                       ("N_LINE", near(nodes[:, 0], far) & near(nodes[:, 1], joint.width_m / 2))):
        lines += [f"*NSET, NSET={name}"] + _rows(np.nonzero(mask)[0] + 1)
    lines += ["*ELSET, ELSET=E_PULLED"] + _rows(np.nonzero((mesh.cell[:, 0] == 0) & (mesh.region == "load_in"))[0] + 1)
    out_modulus, in_modulus = joint.steps[0][2], joint.steps[0][4]
    adhesive_modulus = 2 * joint.adhesive_shear_modulus * (1 + joint.poisson_adhesive)
    hand = joint.assumptions == "hand"
    for name, modulus, poisson in (("LOAD_OUT", out_modulus, joint.poisson_load_out), ("ADHESIVE", adhesive_modulus, joint.poisson_adhesive),
                                   ("LOAD_IN", in_modulus, joint.poisson_load_in)):
        lines.append(f"*MATERIAL, NAME={name}")
        if not hand:
            lines += ["*ELASTIC", f"{_g(modulus * MPA)}, {_g(poisson)}"]
        else:  # E1, E2, E3, nu12, nu13, nu23, G12, G13 / G23: 1 along the joint, 3 through the thickness
            shear = joint.adhesive_shear_modulus * MPA
            e1, e, g12, g13 = ((shear * SOFT_ALONG, shear, shear, shear) if name == "ADHESIVE" else
                               (modulus * MPA, modulus * MPA, modulus * MPA / 2, modulus * MPA * STIFF_IN_SHEAR))
            lines += ["*ELASTIC, TYPE=ENGINEERING CONSTANTS", f"{_g(e1)}, {_g(e)}, {_g(e)}, 0., 0., 0., {_g(g12)}, {_g(g13)},", f"{_g(g12)}"]
        lines.append(f"*SOLID SECTION, ELSET=E_{name}, MATERIAL={name}")
    traction = joint.load_n_per_m / joint.steps[0][3]  # Pa on the load-in adherend's end face, tension positive
    lines += ["*BOUNDARY", "N_HELD, 1, 1, 0."] + (["NALL, 2, 3, 0."] if hand else ["N_FACE, 3, 3, 0.", "N_LINE, 2, 2, 0."]) + ["*STEP", "*STATIC",
              "*DLOAD", f"E_PULLED, P6, {_g(-traction * MPA)}",  # face 6 is the brick's face toward -x; a negative pressure pulls it toward -x
              "*NODE FILE", "U", "*EL PRINT, ELSET=EALL", "S", "*NODE PRINT, NSET=N_HELD, TOTALS=ONLY", "RF", "*END STEP"]
    return "\n".join(lines) + "\n"


# --- the answer -------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class AlongTheBond:
    """One column of adhesive bricks: its middle along the joint, its step (from 1), and its shear (minus tau_xz) and peel (sigma_z)
    in Pa, averaged through the bondline and across the width, with the extremes at any of its integration points."""

    x_m: float
    step: int
    length_m: float
    shear: float
    shear_largest: float
    peel: float
    peel_largest: float
    peel_smallest: float


@dataclass(frozen=True)
class BrickValues:
    """The solved mesh for a picture of it: the lattice's lines in metres, each brick's place on it and region, and each brick's
    mean stresses in Pa as columns (along the joint, the shear the bond passes (minus tau_xz), through the thickness, equivalent)."""

    xs: np.ndarray
    ys: np.ndarray
    zs: np.ndarray
    cell: np.ndarray  # (e, 3)
    region: np.ndarray  # (e,)
    values: np.ndarray  # (e, 4)


BRICK_VALUES = ("axial", "shear", "peel", "equivalent")


def brick_values(mesh: SolidMesh, stress: np.ndarray) -> BrickValues:
    """Each brick's mean over its eight integration points; the equivalent (von Mises) stress is each point's own, then the mean."""
    s = stress / MPA
    xx, yy, zz, xy, xz, yz = (s[:, :, c] for c in range(6))
    equivalent = np.sqrt(((xx - yy) ** 2 + (yy - zz) ** 2 + (zz - xx) ** 2) / 2 + 3 * (xy ** 2 + xz ** 2 + yz ** 2))
    values = np.column_stack([xx.mean(axis=1), -xz.mean(axis=1), zz.mean(axis=1), equivalent.mean(axis=1)])
    return BrickValues(xs=mesh.xs, ys=mesh.ys, zs=mesh.zs, cell=mesh.cell, region=mesh.region, values=values)


@dataclass(frozen=True)
class SolidJointResult:
    load: float  # N on the model's width
    reaction: tuple[float, float, float]  # N, the held end's force
    along: tuple[AlongTheBond, ...]
    carried: float  # N: the mean shear along the bond added up over the bond's area
    largest_shear: tuple[float, float]  # Pa at any integration point of the adhesive, and its x in metres
    largest_peel: tuple[float, float]
    elements: dict[str, int]
    nodes: int
    solve: CalculixResult
    bricks: BrickValues | None = None  # the solved mesh and each brick's mean stresses, for a picture of it


def read_stresses(dat_text: str, elements: int) -> np.ndarray:
    """The stresses CalculiX prints at every integration point, as (element, 8 points, [xx, yy, zz, xy, xz, yz]) in MPa."""
    rows: list[list[str]] = []
    reading = False
    for line in dat_text.splitlines():
        if "stresses (elem" in line:
            reading = True
            continue
        if reading:
            parts = line.split()
            if len(parts) == 8:
                rows.append(parts)
            elif parts and not parts[0].lstrip("-").isdigit():
                reading = False
    values = np.array(rows, dtype=float)
    if len(values) != elements * 8:
        raise SolidJointError(f"CalculiX printed stresses at {len(values)} points; {elements * 8} were expected")
    values = values[np.lexsort((values[:, 1], values[:, 0]))]
    return values[:, 2:].reshape(elements, 8, 6)


def _reaction(dat_text: str) -> tuple[float, float, float]:
    lines = dat_text.splitlines()
    for number, line in enumerate(lines):
        if "total force" in line:
            for after in lines[number + 1:number + 4]:
                parts = after.split()
                if len(parts) == 3:
                    return float(parts[0]), float(parts[1]), float(parts[2])
    raise SolidJointError("CalculiX printed no force at the held end")


def _mean(values: np.ndarray, weight: np.ndarray) -> float:
    return float(np.sum(values.mean(axis=1) * weight) / np.sum(weight))


def bond_profile(joint: SolidJoint, mesh: SolidMesh, stress: np.ndarray) -> tuple[AlongTheBond, ...]:
    """The adhesive's shear and peel column by column along the joint. Every integration point of a brick stands for an eighth
    of it, so a column's mean weighs each brick by its width times its thickness."""
    bounds = np.concatenate([[0.0], np.cumsum([step[0] for step in joint.steps])])
    adhesive = np.nonzero(mesh.region == "adhesive")[0]
    columns: dict[int, list[int]] = {}
    for e in adhesive:
        columns.setdefault(int(mesh.cell[e, 0]), []).append(int(e))
    along = []
    for i in sorted(columns):
        members = np.array(columns[i])
        j, k = mesh.cell[members, 1], mesh.cell[members, 2]
        weight = (mesh.ys[j + 1] - mesh.ys[j]) * (mesh.zs[k + 1] - mesh.zs[k])
        shear, peel = -stress[members][:, :, 4] / MPA, stress[members][:, :, 2] / MPA  # shear positive as a tension load passes down into the load-out adherend
        x = float(mesh.xs[i] + mesh.xs[i + 1]) / 2
        along.append(AlongTheBond(x_m=x, step=min(len(joint.steps), int(np.searchsorted(bounds, x, side="right"))), length_m=float(mesh.xs[i + 1] - mesh.xs[i]),
                                  shear=_mean(shear, weight), shear_largest=float(shear.flat[np.argmax(np.abs(shear))]), peel=_mean(peel, weight),
                                  peel_largest=float(peel.max()), peel_smallest=float(peel.min())))
    return tuple(along)


def solve_joint(joint: SolidJoint, workdir: Path | str, ccx: str | Path | None = None, timeout_s: float = 1800.0, threads: int = 1,
                job: str = "joint-solid") -> SolidJointResult:
    """Write the deck, solve it in CalculiX and read the answer."""
    if joint.held == "load_in":  # half a double lap with the load-in adherend in its middle: built turned, answered as stated
        return turned_back(joint, solve_joint(joint.turned(), workdir, ccx=ccx, timeout_s=timeout_s, threads=threads, job=job))
    workdir = Path(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    mesh = build_mesh(joint)
    deck = workdir / f"{job}.inp"
    deck.write_text(write_deck(joint, mesh), encoding="utf-8")
    run = run_calculix(deck, ccx=ccx, workdir=workdir, timeout_s=timeout_s, threads=threads)
    if run.returncode != 0 or run.errors:
        raise SolidJointError(f"CalculiX stopped: {'; '.join(run.errors) or run.stdout[-400:]}")
    stress = read_stresses(run.dat_text, len(mesh.bricks))
    along = bond_profile(joint, mesh, stress)
    largest_shear = max(along, key=lambda column: abs(column.shear_largest))
    largest_peel = max(along, key=lambda column: column.peel_largest)
    return SolidJointResult(load=joint.load_n_per_m * joint.width_m, reaction=_reaction(run.dat_text), along=along,
                            carried=sum(column.shear * column.length_m for column in along) * joint.width_m,
                            largest_shear=(largest_shear.shear_largest, largest_shear.x_m), largest_peel=(largest_peel.peel_largest, largest_peel.x_m),
                            elements={name: mesh.count(name) for name in REGIONS}, nodes=len(mesh.nodes), solve=run,
                            bricks=brick_values(mesh, stress))


def turned_back(joint: SolidJoint, found: SolidJointResult) -> SolidJointResult:
    """The answer of a joint solved turned end for end, along the joint's own x and by its own adherends. The shear is the one a tension
    load gives as it passes across the bond, which is positive read from either end."""
    length, last = joint.length_m, len(joint.steps) + 1
    other = {"load_in": "load_out", "load_out": "load_in", "adhesive": "adhesive"}
    bricks = found.bricks
    if bricks is not None:
        cell = bricks.cell.copy()
        cell[:, 0] = len(bricks.xs) - 2 - cell[:, 0]
        bricks = replace(bricks, xs=(length - bricks.xs)[::-1], cell=cell, region=np.array([other[name] for name in bricks.region]))
    return replace(found, along=tuple(replace(column, x_m=length - column.x_m, step=last - column.step) for column in reversed(found.along)),
                   largest_shear=(found.largest_shear[0], length - found.largest_shear[1]), largest_peel=(found.largest_peel[0], length - found.largest_peel[1]),
                   elements={other[name]: count for name, count in found.elements.items()}, bricks=bricks)


def joint_report(joint: SolidJoint, result: SolidJointResult) -> dict:
    """The answer as a table in SI (N, m, Pa), with the check that the bond carries the load."""
    return {
        "model": {"elements": result.elements, "nodes": result.nodes, "width": joint.width_m, "layers": joint.layers, "end_size": joint.end_size,
                  "largest": joint.largest, "lead": joint.lead},
        "load": result.load, "reaction": list(result.reaction), "carried_by_the_bond": result.carried,
        "bond_carries_the_load_within": abs(abs(result.carried) - abs(result.load)) / abs(result.load),
        "largest_shear": {"value": result.largest_shear[0], "x": result.largest_shear[1]},
        "largest_peel": {"value": result.largest_peel[0], "x": result.largest_peel[1]},
        "along": [{"x": c.x_m, "step": c.step, "shear": c.shear, "shear_largest": c.shear_largest, "peel": c.peel, "peel_largest": c.peel_largest,
                   "peel_smallest": c.peel_smallest} for c in result.along],
    }


# --- held to the hand-worked answer (ADR-0231 amendment 1) --------------------------------------------------------------


def _curve(own: list[AlongTheBond], x_m: float) -> tuple[float, float, float, float]:
    """The parabola whose mean over each of the three columns of a step nearest a place is that column's mean shear, as
    (a, b, c, x0) of a + b t + c t^2 with t = x - x0. A column's value is a mean over its length, not a value at its middle:
    on a curve that bends, a straight line between middles reads high by the bend, which this does not."""
    near = sorted(sorted(own, key=lambda c: abs(c.x_m - x_m))[:3], key=lambda c: c.x_m)
    x0 = near[1].x_m
    rows, means = [], []
    for column in near:
        low, high = column.x_m - column.length_m / 2 - x0, column.x_m + column.length_m / 2 - x0
        rows.append([1.0, (low + high) / 2, (low * low + low * high + high * high) / 3])
        means.append(column.shear)
    a, b, c = np.linalg.solve(np.array(rows), np.array(means))
    return float(a), float(b), float(c), x0


def shear_at(result: SolidJointResult, x_m: float) -> float:
    """The bond's mean shear at a place along the joint, from the columns of the place's own step: the parabola that has the
    three nearest columns' means (`_curve`), which also carries a step's end to the end and not half a brick inside it. On a
    boundary between two steps the place is read from the step that ends there. A step of fewer than three columns is read
    on the straight line through its two, or as its one."""
    step = next((c.step for c in result.along if c.x_m - c.length_m / 2 - 1e-12 <= x_m <= c.x_m + c.length_m / 2 + 1e-12), None)
    if step is None:
        raise SolidJointError(f"x = {x_m:g} m is not on the bond")
    own = [c for c in result.along if c.step == step]
    if len(own) == 1:
        return float(own[0].shear)
    if len(own) == 2:
        return float(own[0].shear + (own[1].shear - own[0].shear) * (x_m - own[0].x_m) / (own[1].x_m - own[0].x_m))
    a, b, c, x0 = _curve(own, x_m)
    return a + b * (x_m - x0) + c * (x_m - x0) ** 2


def passed_by(result: SolidJointResult, x_m: float, width_m: float) -> float:
    """The load the bond has passed to the load-out adherend from the joint's start to a place, in N on the model's width:
    the columns' mean shear added up, a column the place cuts counted for the part before it."""
    total = 0.0
    for column in result.along:
        start = column.x_m - column.length_m / 2
        total += column.shear * min(column.length_m, max(0.0, x_m - start))
    return total * width_m


def hand_check(joint: Joint, adhesive: int, workdir: Path | str, load_n_per_m: float | None = None, divisions: int = 4,
               ccx: str | Path | None = None, **mesh) -> dict:
    """The solid model under the hand-worked answer's assumptions, held to that answer: the shear at both ends of every step
    and the points that divide each into `divisions` parts, and the load the load-out adherend carries at every step boundary.
    `agrees` when no shear differs by more than a hundredth of the largest hand shear and no force by more than a hundredth
    of the load. SI throughout. The load is the joint's own when none is given, and one N/m when the joint states none: the
    model is linear, so the differences as fractions are the same at any load."""
    from anisotropy_engine.repair.step_lap import step_lap  # the hand model itself, not the page's report of it

    if isinstance(adhesive, bool) or not isinstance(adhesive, int) or not 0 <= adhesive < len(joint.adhesives):
        raise SolidJointError(f"The joint states {len(joint.adhesives)} adhesive(s); adhesive {adhesive!r} is not one of them")
    load = load_n_per_m if load_n_per_m is not None else joint.load_n_per_m if joint.load_n_per_m is not None else 1.0
    lap = step_lap(joint.steps, joint.adhesives[adhesive][1], load)
    thickness = max(s.outer_thickness_m + s.inner_thickness_m for s in joint.steps)
    ta = joint.adhesives[adhesive][1].thickness_m
    shortest = min(s.length_m for s in joint.steps)
    # the hand model bonds each tread to its end, and its shear is read between column means, so the columns are kept short
    settings = {"across": 2, "layers": 1, "end_size_m": ta / 2, "gap_m": ta / 20, "largest_m": shortest / 24, **mesh}
    model = solid_joint(joint, adhesive, load, thickness, 0.0, 0.0, 0.0, assumptions="hand", **settings)
    result = solve_joint(model, workdir, ccx=ccx, job="joint-solid-hand")
    stations = []
    for k, step in enumerate(lap.steps):
        for i in range(0 if k == 0 else 1, divisions + 1):
            x = float(lap.starts[k]) + step.length_m * i / divisions
            stations.append({"x": x, "step": k + 1, "hand": float(lap.shear(k, -step.length_m / 2 + step.length_m * i / divisions)), "solid": shear_at(result, x)})
    largest = max(abs(station["hand"]) for station in stations)
    for station in stations:
        station["difference"] = (station["solid"] - station["hand"]) / largest
    forces = [{"x": float(lap.starts[k]), "hand": float(out), "solid": passed_by(result, float(lap.starts[k]), model.width_m) / model.width_m,
               } for k, out in enumerate(lap.forces)]
    for force in forces:
        force["difference"] = (force["solid"] - force["hand"]) / load
    worst_shear = max(abs(station["difference"]) for station in stations)
    worst_force = max(abs(force["difference"]) for force in forces)
    return {"load": load, "stations": stations, "forces": forces, "largest_shear_difference": worst_shear, "largest_force_difference": worst_force,
            "agrees_within": AGREES_WITHIN, "agrees": worst_shear <= AGREES_WITHIN and worst_force <= AGREES_WITHIN,
            "model": {"elements": result.elements, "nodes": result.nodes, "end_size": model.end_size, "layers": model.layers}}
