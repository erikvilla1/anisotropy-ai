"""A library of test parts no template makes, each drawn with Gmsh's OpenCASCADE as a CAD program would hand it over, with the facts a
reader must find in it (ADR-0167).

This is the second layer of the proof that the product reads any part: each engine is held to known answers (the benchmarks), and the
part reader to parts whose walls, thicknesses, holes and joins are known because they were drawn so. A part a teammate or a customer
brings joins the private set under `.local/`, never this file (ADR-0042).

Each part is a function that draws it into `occ` (millimetres) and a `Facts` of what the part map must say. Sizes are compared within
`SIZE_MM`; an area within `AREA_SHARE` (a curved side's area is the kernel's integral).
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field

SIZE_MM = 1e-6
AREA_SHARE = 1e-6


@dataclass(frozen=True)
class Wall:
    thickness: float | tuple[float, float]  # one thickness, or the least and the most of a wall that tapers
    shape: str  # "flat", "curved one way" or "curved both ways"
    holes: tuple[float, ...] = ()  # the round holes' diameters, smallest first
    area: float | None = None
    size: tuple[float, float] | None = None
    body: str = "B1"


@dataclass(frozen=True)
class Facts:
    bodies: int
    walls: tuple[Wall, ...]  # in any order
    joins: tuple[tuple[str, float], ...] = ()  # each join's kind and angle, in any order
    body_joins: int = 0
    blocks: int = 0  # bodies with no wall at all
    faces_not_read: int = 0
    volume: float | None = None  # of all bodies together, mm3


@dataclass(frozen=True)
class Part:
    name: str
    draw: Callable
    facts: Facts
    about: str = ""
    tags: tuple[str, ...] = field(default_factory=tuple)


def plate_two_holes(occ) -> None:
    """A flat plate 200 x 80 x 3 with a 10 mm and a 16 mm round hole: a drilled skin or a mounting plate."""
    box = occ.addBox(0, 0, 0, 200, 80, 3)
    occ.cut([(3, box)], [(3, occ.addCylinder(50, 40, -1, 0, 0, 5, 5)), (3, occ.addCylinder(150, 40, -1, 0, 0, 5, 8))])


def j_strip(occ) -> None:
    """A strip 3 mm thick and 40 mm wide bent into a J: 150 mm straight, a half turn of 40 mm inside radius, 60 mm back. The shape
    of a prosthetic running foot, of a leaf spring or a landing gear leg."""
    r, t, w = 40.0, 3.0, 40.0
    long = occ.addBox(0, 0, 0, 150, w, t)
    outer = occ.addCylinder(150, 0, r + t, 0, w, 0, r + t)
    inner = occ.addCylinder(150, 0, r + t, 0, w, 0, r)
    ring, _ = occ.cut([(3, outer)], [(3, inner)])
    half = occ.addBox(150, -1, -1, r + t + 1, w + 2, 2 * (r + t) + 2)
    bend, _ = occ.intersect(ring, [(3, half)])
    short = occ.addBox(90, 0, 2 * r + t, 60, w, t)
    occ.fuse([(3, long)], bend + [(3, short)])


def l_bracket(occ) -> None:
    """An angle bracket: two flat legs 4 mm thick and 40 mm wide, 100 and 60 mm long, square to each other."""
    base = occ.addBox(0, 0, 0, 100, 40, 4)
    upright = occ.addBox(0, 0, 0, 4, 40, 60)
    occ.fuse([(3, base)], [(3, upright)])


def tube(occ) -> None:
    """A round tube 40 mm across and 1.5 mm thick, 200 mm long: a drone arm, a boom, a spar."""
    outer = occ.addCylinder(0, 0, 0, 200, 0, 0, 20)
    inner = occ.addCylinder(-1, 0, 0, 202, 0, 0, 18.5)
    occ.cut([(3, outer)], [(3, inner)])


def box_beam(occ) -> None:
    """A rectangular tube 40 x 30 mm outside with 2 mm walls, 300 mm long: a spar box, a frame member."""
    outer = occ.addBox(0, 0, 0, 300, 40, 30)
    inner = occ.addBox(-1, 2, 2, 302, 36, 26)
    occ.cut([(3, outer)], [(3, inner)])


def bench(occ) -> None:
    """A bench of three separate bodies: a seat 400 x 120 x 10 resting on two legs 10 x 120 x 300. Each body is a flat wall, and
    each leg touches the seat."""
    occ.addBox(0, 0, 300, 400, 120, 10)
    occ.addBox(20, 0, 0, 10, 120, 300)
    occ.addBox(370, 0, 0, 10, 120, 300)


def block(occ) -> None:
    """A solid block 40 x 40 x 30: no wall, too thick for shells."""
    occ.addBox(0, 0, 0, 40, 40, 30)


def dome(occ) -> None:
    """A spherical cap 2 mm thick, 100 mm outside radius, cut 60 mm above its centre: curved both ways, like a radome or a helmet."""
    outer = occ.addSphere(0, 0, 0, 100)
    inner = occ.addSphere(0, 0, 0, 98)
    shell, _ = occ.cut([(3, outer)], [(3, inner)])
    cap = occ.addBox(-110, -110, 60, 220, 220, 60)
    occ.intersect(shell, [(3, cap)])


def t_joint(occ) -> None:
    """A skin 200 x 100 x 4 with a rib 4 mm thick and 40 mm tall standing on its middle, in one solid: a stiffened panel."""
    skin = occ.addBox(0, 0, 0, 200, 100, 4)
    rib = occ.addBox(98, 0, 4, 4, 100, 40)
    occ.fuse([(3, skin)], [(3, rib)])


def stepped_plate(occ) -> None:
    """A plate 2 mm thick over its first 50 mm and 4 mm over its last 50, 50 mm wide: a ply drop, a doubler."""
    thin = occ.addBox(0, 0, 0, 100, 50, 2)
    thick = occ.addBox(50, 0, 2, 50, 50, 2)
    occ.fuse([(3, thin)], [(3, thick)])


def filleted_bracket(occ) -> None:
    """The angle bracket with its corner rounded as a press brake bends it: 6 mm inside radius, 4 mm thick, so the bend is a curved
    wall between two flat legs, smooth on both sides."""
    t, r, w = 4.0, 6.0, 40.0
    base = occ.addBox(r + t, 0, 0, 100 - r - t, w, t)
    upright = occ.addBox(0, 0, r + t, t, w, 60 - r - t)
    outer = occ.addCylinder(r + t, 0, r + t, 0, w, 0, r + t)
    inner = occ.addCylinder(r + t, 0, r + t, 0, w, 0, r)
    ring, _ = occ.cut([(3, outer)], [(3, inner)])
    quarter = occ.addBox(0, -1, 0, r + t, w + 2, r + t)
    bend, _ = occ.intersect(ring, [(3, quarter)])
    occ.fuse([(3, base)], bend + [(3, upright)])


def slotted_plate(occ) -> None:
    """A plate 120 x 60 x 2.5 with a slot 30 x 8 with round ends: a hole that is not round."""
    box = occ.addBox(0, 0, 0, 120, 60, 2.5)
    slot = occ.addBox(46, 26, -1, 22, 8, 4.5)
    ends = [occ.addCylinder(46, 30, -1, 0, 0, 4.5, 4), occ.addCylinder(68, 30, -1, 0, 0, 4.5, 4)]
    cutter, _ = occ.fuse([(3, slot)], [(3, e) for e in ends])
    occ.cut([(3, box)], cutter)


def tapered_wall(occ) -> None:
    """A wedge 100 mm long and 50 wide whose thickness falls from 4 mm to 2 mm: a tapered skin, a blade's trailing part."""
    points = [occ.addPoint(0, 0, 0), occ.addPoint(100, 0, 0), occ.addPoint(100, 0, 2), occ.addPoint(0, 0, 4)]
    lines = [occ.addLine(points[i], points[(i + 1) % 4]) for i in range(4)]
    face = occ.addPlaneSurface([occ.addCurveLoop(lines)])
    occ.extrude([(2, face)], 0, 50, 0)


def turned_plate(occ) -> None:
    """The plate with two holes turned 30 degrees about one axis and 50 about another, as a part placed in an assembly lies."""
    plate_two_holes(occ)
    occ.rotate(occ.getEntities(3), 0, 0, 0, 1, 0, 0, math.radians(30))
    occ.rotate(occ.getEntities(3), 0, 0, 0, 0, 1, 1, math.radians(50))


def frame_plate(occ) -> None:
    """A flat drone frame plate 300 x 300 x 2 drilled with a grid of 64 round holes of 6 mm: many faces, read in seconds."""
    box = occ.addBox(0, 0, 0, 300, 300, 2)
    occ.cut([(3, box)], [(3, occ.addCylinder(30 + 34 * i, 30 + 34 * j, -1, 0, 0, 4, 3)) for i in range(8) for j in range(8)])


def pinned_lug(occ) -> None:
    """A plate 80 x 40 x 5 with a 10 mm hole and a solid pin 10 mm across through it, two bodies: the pin is a block, touching."""
    box = occ.addBox(0, 0, 0, 80, 40, 5)
    occ.cut([(3, box)], [(3, occ.addCylinder(60, 20, -1, 0, 0, 7, 5))])
    occ.addCylinder(60, 20, -10, 0, 0, 25, 5)


LIBRARY: tuple[Part, ...] = (
    Part("plate-two-holes", plate_two_holes, Facts(
        bodies=1, walls=(Wall(3, "flat", holes=(10, 16), area=200 * 80 - math.pi * (25 + 64), size=(200, 80)),),
        volume=3 * (200 * 80 - math.pi * (25 + 64)))),
    Part("j-strip", j_strip, Facts(
        bodies=1,
        walls=(Wall(3, "flat", area=150 * 40, size=(150, 40)), Wall(3, "curved one way"), Wall(3, "flat", area=60 * 40, size=(60, 40))),
        joins=(("smooth", 0.0), ("smooth", 0.0)),
        volume=3 * 40 * (150 + 60) + math.pi / 2 * (43 ** 2 - 40 ** 2) * 40)),
    Part("l-bracket", l_bracket, Facts(
        bodies=1, walls=(Wall(4, "flat"), Wall(4, "flat")), joins=(("corner", 90.0),), volume=4 * 40 * (100 + 60 - 4))),
    Part("tube", tube, Facts(
        bodies=1, walls=(Wall(1.5, "curved one way", area=2 * math.pi * 19.25 * 200),), volume=math.pi * (20 ** 2 - 18.5 ** 2) * 200)),
    Part("box-beam", box_beam, Facts(
        bodies=1, walls=(Wall(2, "flat"), Wall(2, "flat"), Wall(2, "flat"), Wall(2, "flat")),
        joins=(("corner", 90.0),) * 4, volume=300 * (40 * 30 - 36 * 26))),
    Part("bench", bench, Facts(
        bodies=3,
        walls=(Wall(10, "flat", size=(400, 120), body="B1"), Wall(10, "flat", size=(300, 120), body="B2"),
               Wall(10, "flat", size=(300, 120), body="B3")),
        body_joins=2, volume=400 * 120 * 10 + 2 * 10 * 120 * 300)),
    Part("block", block, Facts(bodies=1, walls=(), blocks=1, faces_not_read=6, volume=40 * 40 * 30)),
    Part("dome", dome, Facts(bodies=1, walls=(Wall(2, "curved both ways"),))),
    Part("t-joint", t_joint, Facts(
        bodies=1, walls=(Wall(4, "flat"), Wall(4, "flat")), joins=(("corner", 90.0),), volume=200 * 100 * 4 + 4 * 100 * 40)),
    Part("stepped-plate", stepped_plate, Facts(
        bodies=1, walls=(Wall(2, "flat"), Wall(4, "flat")), joins=(("step", 0.0),), faces_not_read=1,
        volume=100 * 50 * 2 + 50 * 50 * 2)),
    Part("filleted-bracket", filleted_bracket, Facts(
        bodies=1, walls=(Wall(4, "flat"), Wall(4, "curved one way"), Wall(4, "flat")), joins=(("smooth", 0.0), ("smooth", 0.0)),
        volume=4 * 40 * (100 - 10 + 60 - 10) + math.pi / 4 * (10 ** 2 - 6 ** 2) * 40)),
    Part("slotted-plate", slotted_plate, Facts(
        bodies=1, walls=(Wall(2.5, "flat", size=(120, 60)),), volume=2.5 * (120 * 60 - 22 * 8 - math.pi * 16))),
    Part("tapered-wall", tapered_wall, Facts(bodies=1, walls=(Wall((2, 4), "flat"),), volume=50 * 100 * 3)),
    Part("turned-plate", turned_plate, Facts(
        bodies=1, walls=(Wall(3, "flat", holes=(10, 16), size=(200, 80)),), volume=3 * (200 * 80 - math.pi * (25 + 64)))),
    Part("frame-plate", frame_plate, Facts(
        bodies=1, walls=(Wall(2, "flat", holes=(6,) * 64, size=(300, 300)),), volume=2 * (300 * 300 - 64 * math.pi * 9))),
    Part("pinned-lug", pinned_lug, Facts(
        bodies=2, walls=(Wall(5, "flat", holes=(10,)),), blocks=1, faces_not_read=3, body_joins=1,
        volume=5 * (80 * 40 - math.pi * 25) + math.pi * 25 * 25)),
)
