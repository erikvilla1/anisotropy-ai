"""A library of test parts no template makes, each drawn with Gmsh's OpenCASCADE as a CAD program would hand it over, with the facts a
reader must find in it (ADR-0167).

This is the second layer of the proof that the product reads any part: each engine is held to known answers (the benchmarks), and the
part reader to parts whose walls, thicknesses, holes and joins are known because they were drawn so. A part a teammate or a customer
brings joins the private set under `.local/`, never this file (ADR-0042).

Each part is a function that draws it into `occ` (millimetres) and a `Facts` of what the part map must say. Sizes are compared within
`SIZE_MM`; an area within `AREA_SHARE` (a curved side's area is the kernel's integral).

Surface models (ADR-0167 amendment 1) are drawn as a shell model is: each surface at a wall's mid-thickness, with no thickness, and
named as a CAD program names its parts (`named`). The product's own wing is one of them, written by the product's own exporter
(`wing_shape.build_wing_shape`), so the map reads back the skins, spars and ribs the wing's description gives.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

SIZE_MM = 1e-6
AREA_SHARE = 1e-6


@dataclass(frozen=True)
class Wall:
    # One thickness, the least and the most of a wall that tapers, or None for a surface: drawn at its mid-thickness, it has none.
    thickness: float | tuple[float, float] | None
    shape: str  # "flat", "curved one way" or "curved both ways"
    holes: tuple[float, ...] = ()  # the round holes' diameters, smallest first
    area: float | None = None
    size: tuple[float, float] | None = None
    body: str = "B1"
    name: str | None = None  # the name the file gives the wall's part
    role: str | None = None  # what the wall does in the part (part_roles.py, ADR-0167 amendment 2)


@dataclass(frozen=True)
class Facts:
    bodies: int
    walls: tuple[Wall, ...]  # in any order
    joins: tuple[tuple[str, float], ...] = ()  # each join's kind and angle, in any order
    body_joins: int = 0
    blocks: int = 0  # bodies with no wall at all
    faces_not_read: int = 0
    volume: float | None = None  # of all solids together, mm3
    seams: tuple[tuple[str, float, float, bool], ...] = ()  # where surfaces meet: kind, angle, length and whether the file stitched them
    name: str | None = None  # the name the file gives the whole part
    kind: str | None = None  # what the part is (part_roles.py, ADR-0167 amendment 2)


@dataclass(frozen=True)
class Part:
    name: str
    draw: Callable | None  # draws the part into `occ`; None for a part that writes its own file (`make`)
    facts: Facts
    about: str = ""
    tags: tuple[str, ...] = field(default_factory=tuple)
    written: Callable[[Path], None] | None = None  # done to the file once it is written: the parts named, the solids made surfaces
    make: Callable[[Path], None] | None = None  # writes the file itself, as the product's own exporter does


def named(*names: str, whole: str = "Assembly") -> Callable[[Path], None]:
    """Names the file's parts in the order they were drawn, as a CAD program names them: one part by its own name, several as the
    parts of an assembly called `whole`."""
    def name(path: Path) -> None:
        from anisotropy_fea.wing_shape import name_step_products

        if len(names) > 1:
            name_step_products(path, whole, list(names))
            return
        text = path.read_text(encoding="ascii")
        pattern = re.compile(r"PRODUCT\('(Open CASCADE STEP translator [0-9.]+ \d+)',\s*'\1'")
        assert len(pattern.findall(text)) == 1, "one part, one product"
        path.write_text(pattern.sub(f"PRODUCT('{names[0]}',\n  '{names[0]}'", text), encoding="ascii")

    return name


def as_surfaces(path: Path) -> None:
    """The file's solids written as surface models: each solid's faces one shell, stitched along their shared edges as a CAD
    program's surface body is, with no solid inside. Gmsh's own writer gives each surface its own shell, unstitched."""
    text = path.read_text(encoding="ascii")
    text = re.sub(r"MANIFOLD_SOLID_BREP\('([^']*)',(#\d+)\)", r"SHELL_BASED_SURFACE_MODEL('\1',(\2))", text)
    text = text.replace("CLOSED_SHELL", "OPEN_SHELL").replace("ADVANCED_BREP_SHAPE_REPRESENTATION", "MANIFOLD_SURFACE_SHAPE_REPRESENTATION")
    path.write_text(text, encoding="ascii")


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


def stepped_strip(occ) -> None:
    """A strip 90 mm long and 40 wide, flat on top and stepped underneath: 2 mm thick over its first 30 mm, 4 over the next 30 and 6
    over the last, so its one top face runs over all three steps (a laminate dropping plies on one face)."""
    first = occ.addBox(0, 0, 4, 90, 40, 2)
    second = occ.addBox(30, 0, 2, 60, 40, 2)
    third = occ.addBox(60, 0, 0, 30, 40, 2)
    occ.fuse([(3, first)], [(3, second), (3, third)])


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


# --- surface models ---------------------------------------------------------------------------------------------------------------

def skin_panel_surface(occ) -> None:
    """The plate with two holes as a shell model draws it: one surface, 200 x 80, drilled 10 and 16 mm, at its mid-thickness."""
    panel = occ.addRectangle(0, 0, 0, 200, 80)
    occ.cut([(2, panel)], [(2, occ.addDisk(50, 40, 0, 5, 5)), (2, occ.addDisk(150, 40, 0, 8, 8))])


def open_hole_panel_surface(occ) -> None:
    """A panel as a shell model draws it: one surface, 300 x 60, with one 10 mm hole through its middle, at its mid-thickness."""
    panel = occ.addRectangle(0, 0, 0, 300, 60)
    occ.cut([(2, panel)], [(2, occ.addDisk(150, 30, 0, 5, 5))])


def stiffened_skin_surfaces(occ) -> None:
    """A skin 200 x 100 and a stiffener's web 30 tall standing on it along its middle, two parts drawn touching, not stitched: the
    web's lower edge lies on the skin, a tee."""
    occ.addRectangle(0, 0, 0, 200, 100)
    web = occ.addRectangle(0, 0, 0, 200, 30)
    occ.rotate([(2, web)], 0, 0, 0, 1, 0, 0, math.pi / 2)
    occ.translate([(2, web)], 0, 50, 0)


def i_beam_surfaces(occ) -> None:
    """An I beam 200 mm long along x drawn for meshing, as the library's example is: a web 40 mm deep and two flanges 20 mm wide,
    each flange two surfaces 10 mm wide either side of the web, five parts touching along their edges, not stitched."""
    occ.addRectangle(0, -10, 0, 200, 10)  # the lower flange's two pieces
    occ.addRectangle(0, 0, 0, 200, 10)
    web = occ.addRectangle(0, 0, 0, 200, 40)
    occ.rotate([(2, web)], 0, 0, 0, 1, 0, 0, math.pi / 2)
    occ.addRectangle(0, -10, 40, 200, 10)  # the upper flange's
    occ.addRectangle(0, 0, 40, 200, 10)


def wing_box_surfaces(occ) -> None:
    """A box beam 400 mm long along x whose skins run past its webs, as a wing box's covers run past its spars (ADR-0167 amendment
    11): two skins 120 mm wide, 40 mm apart, and two webs 40 mm deep standing on both, 15 mm in from the skins' edges; four parts
    touching along their edges, not stitched."""
    occ.addRectangle(0, 0, 0, 400, 120)  # the lower skin
    occ.addRectangle(0, 0, 40, 400, 120)  # the upper skin
    for y in (15, 105):
        web = occ.addRectangle(0, y, 0, 400, 40)
        occ.rotate([(2, web)], 0, y, 0, 1, 0, 0, math.pi / 2)


def z_stringer_surfaces(occ) -> None:
    """A Z stringer 300 mm long along x as its mid-surfaces (ADR-0167 amendment 15): a web 50 mm deep, a flange 25 mm wide off its
    foot one way and one off its top the other way; three parts touching along their edges, not stitched."""
    occ.addRectangle(0, -25, 0, 300, 25)  # the lower flange
    web = occ.addRectangle(0, 0, 0, 300, 50)
    occ.rotate([(2, web)], 0, 0, 0, 1, 0, 0, math.pi / 2)
    occ.addRectangle(0, 0, 50, 300, 25)  # the upper flange


def angle_surfaces(occ) -> None:
    """An angle drawn as two surfaces, 100 x 40 and 60 x 40, meeting square along a 40 mm edge, each its own part: edge to edge."""
    occ.addRectangle(0, 0, 0, 100, 40)
    leg = occ.addRectangle(0, 0, 0, 60, 40)
    occ.rotate([(2, leg)], 0, 0, 0, 0, 1, 0, -math.pi / 2)


def doubler_on_plate_surfaces(occ) -> None:
    """A base plate 200 x 80 and a doubler 80 x 80 over its middle, each drawn at its mid-surface, flat and parallel, 1.3 mm apart: the gap
    of an 8-ply base and a 4-ply doubler of 0.18288 mm plies with an adhesive layer 0.2 mm thick between them (ADR-0204 amendment 1).
    Two parts that do not touch: a bond, not a seam, joins them."""
    occ.addRectangle(0, 0, 0, 200, 80)
    occ.addRectangle(60, 0, 1.3, 80, 80)


def tube_surface(occ) -> None:
    """A tube 40 mm across and 200 long as its mid-surface: one closed surface, its side A outside."""
    import gmsh

    body = occ.addCylinder(0, 0, 0, 200, 0, 0, 20)
    occ.remove([(3, body)])
    occ.synchronize()
    occ.remove([(2, t) for _, t in gmsh.model.getEntities(2) if gmsh.model.getType(2, t) == "Plane"], recursive=True)


def box_surfaces(occ) -> None:
    """A closed box 300 x 40 x 30 whose six faces are one stitched surface body (`as_surfaces`): a spar box's skins and webs."""
    occ.addBox(0, 0, 0, 300, 40, 30)


WING_RIBS = (0.0, 0.5, 1.0, 1.5, 2.0)  # the example wing's rib stations, m from the root: at the root, every 0.5 m, and at the tip
WING_SPAN_MM = 2000.0


def product_wing(path: Path) -> None:
    """The example wing's skins, spars and ribs as the product exports them (`build_wing_shape`): named surfaces, unstitched."""
    from anisotropy_fea.wing_shape import build_wing_shape, rib_stations
    from test_wing_shape import example  # the engine's example wing, as the wing tests read it

    wing = example()
    assert len(rib_stations(wing)) == len(WING_RIBS) and all(math.isclose(a, b) for a, b in zip(rib_stations(wing), WING_RIBS, strict=True))
    build_wing_shape(wing, path)


LIBRARY: tuple[Part, ...] = (
    Part("plate-two-holes", plate_two_holes, Facts(
        bodies=1, walls=(Wall(3, "flat", holes=(10, 16), area=200 * 80 - math.pi * (25 + 64), size=(200, 80), role="plate"),),
        volume=3 * (200 * 80 - math.pi * (25 + 64)), kind="plate")),
    Part("j-strip", j_strip, Facts(
        bodies=1,
        walls=(Wall(3, "flat", area=150 * 40, size=(150, 40), role="leg"), Wall(3, "curved one way", role="bend"),
               Wall(3, "flat", area=60 * 40, size=(60, 40), role="leg")),
        joins=(("smooth", 0.0), ("smooth", 0.0)),
        volume=3 * 40 * (150 + 60) + math.pi / 2 * (43 ** 2 - 40 ** 2) * 40, kind="bent strip")),
    Part("l-bracket", l_bracket, Facts(
        bodies=1, walls=(Wall(4, "flat", role="leg"), Wall(4, "flat", role="leg")), joins=(("corner", 90.0),), volume=4 * 40 * (100 + 60 - 4),
        kind="angle")),
    Part("tube", tube, Facts(
        bodies=1, walls=(Wall(1.5, "curved one way", area=2 * math.pi * 19.25 * 200, role="tube wall"),),
        volume=math.pi * (20 ** 2 - 18.5 ** 2) * 200, kind="tube")),
    Part("box-beam", box_beam, Facts(
        bodies=1, walls=(Wall(2, "flat", role="box wall"),) * 4,
        joins=(("corner", 90.0),) * 4, volume=300 * (40 * 30 - 36 * 26), kind="box beam")),
    Part("bench", bench, Facts(
        bodies=3,
        walls=(Wall(10, "flat", size=(400, 120), body="B1", role="plate"), Wall(10, "flat", size=(300, 120), body="B2", role="plate"),
               Wall(10, "flat", size=(300, 120), body="B3", role="plate")),
        body_joins=2, volume=400 * 120 * 10 + 2 * 10 * 120 * 300, kind="parts that touch")),
    Part("block", block, Facts(bodies=1, walls=(), blocks=1, faces_not_read=6, volume=40 * 40 * 30, kind="block")),
    Part("dome", dome, Facts(bodies=1, walls=(Wall(2, "curved both ways", role="shell"),), kind="shell")),
    Part("t-joint", t_joint, Facts(
        bodies=1, walls=(Wall(4, "flat", size=(200, 100), role="skin"), Wall(4, "flat", size=(100, 40), role="stiffener")),
        joins=(("corner", 90.0),), volume=200 * 100 * 4 + 4 * 100 * 40, kind="stiffened panel")),
    Part("stepped-plate", stepped_plate, Facts(
        bodies=1, walls=(Wall(2, "flat", size=(50, 50), area=50 * 50, role="plate"), Wall(4, "flat", size=(50, 50), area=50 * 50, role="plate")),
        joins=(("step", 0.0),), faces_not_read=1, volume=100 * 50 * 2 + 50 * 50 * 2, kind="stepped plate")),
    Part("stepped-strip", stepped_strip, Facts(
        bodies=1, walls=(Wall(2, "flat", size=(40, 30), area=40 * 30, role="plate"), Wall(4, "flat", size=(40, 30), area=40 * 30, role="plate"),
                         Wall(6, "flat", size=(40, 30), area=40 * 30, role="plate")),
        joins=(("step", 0.0), ("step", 0.0)), faces_not_read=2, volume=40 * 30 * (2 + 4 + 6), kind="stepped plate")),
    Part("filleted-bracket", filleted_bracket, Facts(
        bodies=1, walls=(Wall(4, "flat", role="leg"), Wall(4, "curved one way", role="bend"), Wall(4, "flat", role="leg")),
        joins=(("smooth", 0.0), ("smooth", 0.0)),
        volume=4 * 40 * (100 - 10 + 60 - 10) + math.pi / 4 * (10 ** 2 - 6 ** 2) * 40, kind="angle")),
    Part("slotted-plate", slotted_plate, Facts(
        bodies=1, walls=(Wall(2.5, "flat", size=(120, 60), role="plate"),), volume=2.5 * (120 * 60 - 22 * 8 - math.pi * 16), kind="plate")),
    Part("tapered-wall", tapered_wall, Facts(bodies=1, walls=(Wall((2, 4), "flat", role="plate"),), volume=50 * 100 * 3, kind="plate")),
    Part("turned-plate", turned_plate, Facts(
        bodies=1, walls=(Wall(3, "flat", holes=(10, 16), size=(200, 80), role="plate"),), volume=3 * (200 * 80 - math.pi * (25 + 64)),
        kind="plate")),
    Part("frame-plate", frame_plate, Facts(
        bodies=1, walls=(Wall(2, "flat", holes=(6,) * 64, size=(300, 300), role="plate"),), volume=2 * (300 * 300 - 64 * math.pi * 9),
        kind="plate")),
    Part("pinned-lug", pinned_lug, Facts(
        bodies=2, walls=(Wall(5, "flat", holes=(10,), role="lug"),), blocks=1, faces_not_read=3, body_joins=1,
        volume=5 * (80 * 40 - math.pi * 25) + math.pi * 25 * 25, kind="pinned joint")),
    Part("skin-panel-surface", skin_panel_surface, Facts(
        bodies=1, walls=(Wall(None, "flat", holes=(10, 16), area=200 * 80 - math.pi * (25 + 64), size=(200, 80), name="Skin panel",
                              role="panel"),),
        name="Skin panel", kind="plate"), written=named("Skin panel")),
    Part("open-hole-panel-surface", open_hole_panel_surface, Facts(
        bodies=1, walls=(Wall(None, "flat", holes=(10,), area=300 * 60 - math.pi * 25, size=(300, 60), role="panel"),), kind="plate")),
    Part("stiffened-skin-surfaces", stiffened_skin_surfaces, Facts(
        bodies=2, walls=(Wall(None, "flat", area=200 * 100, size=(200, 100), name="Skin", role="skin"),
                         Wall(None, "flat", area=200 * 30, size=(200, 30), body="B2", name="Stiffener", role="stiffener")),
        seams=(("tee", 90.0, 200.0, False),), name="Panel", kind="stiffened panel"), written=named("Skin", "Stiffener", whole="Panel")),
    Part("angle-surfaces", angle_surfaces, Facts(
        bodies=2, walls=(Wall(None, "flat", size=(100, 40), name="Base", role="leg"),
                         Wall(None, "flat", size=(60, 40), body="B2", name="Upright", role="leg")),
        seams=(("corner", 90.0, 40.0, False),), name="Angle", kind="angle"), written=named("Base", "Upright", whole="Angle")),
    Part("i-beam-surfaces", i_beam_surfaces, Facts(
        bodies=5, walls=(*(Wall(None, "flat", area=2000, size=(200, 10), body=f"B{k}", name=name, role="flange")
                           for k, name in ((2, "Lower flange left"), (3, "Upper flange left"), (4, "Lower flange right"),
                                           (5, "Upper flange right"))),
                         Wall(None, "flat", area=8000, size=(200, 40), body="B1", name="Web", role="web")),
        seams=(("smooth", 0.0, 200.0, False),) * 2 + (("corner", 90.0, 200.0, False),) * 4, name="I beam", kind="I beam"),
        written=named("Lower flange left", "Lower flange right", "Web", "Upper flange left", "Upper flange right", whole="I beam")),
    Part("wing-box-surfaces", wing_box_surfaces, Facts(
        bodies=4, walls=(Wall(None, "flat", area=400 * 120, size=(400, 120), body="B1", name="Lower skin", role="skin"),
                         Wall(None, "flat", area=400 * 120, size=(400, 120), body="B2", name="Upper skin", role="skin"),
                         Wall(None, "flat", area=400 * 40, size=(400, 40), body="B3", name="Front spar", role="web"),
                         Wall(None, "flat", area=400 * 40, size=(400, 40), body="B4", name="Rear spar", role="web")),
        seams=(("tee", 90.0, 400.0, False),) * 4, name="Wing box", kind="box beam"),
        written=named("Lower skin", "Upper skin", "Front spar", "Rear spar", whole="Wing box")),
    Part("z-stringer-surfaces", z_stringer_surfaces, Facts(
        bodies=3, walls=(Wall(None, "flat", area=300 * 25, size=(300, 25), body="B2", name="Lower flange", role="flange"),
                         Wall(None, "flat", area=300 * 50, size=(300, 50), body="B1", name="Web", role="web"),
                         Wall(None, "flat", area=300 * 25, size=(300, 25), body="B3", name="Upper flange", role="flange")),
        seams=(("corner", 90.0, 300.0, False),) * 2, name="Z stringer", kind="bent strip"),
        written=named("Lower flange", "Web", "Upper flange", whole="Z stringer")),
    Part("doubler-on-plate-surfaces", doubler_on_plate_surfaces, Facts(
        bodies=2, walls=(Wall(None, "flat", area=200 * 80, size=(200, 80), name="Base", role="wall"),
                         Wall(None, "flat", area=80 * 80, size=(80, 80), body="B2", name="Doubler", role="wall")),
        name="Panel", kind="walls"), written=named("Base", "Doubler", whole="Panel")),
    Part("tube-surface", tube_surface, Facts(
        bodies=1, walls=(Wall(None, "curved one way", area=2 * math.pi * 20 * 200, size=(200, 40), role="tube wall"),), kind="tube")),
    Part("box-surfaces", box_surfaces, Facts(
        bodies=1, walls=tuple(Wall(None, "flat", size=size, role="box wall" if size[0] == 300 else "end wall")
                              for size in ((300, 40), (300, 40), (300, 30), (300, 30), (40, 30), (40, 30))),
        seams=tuple(("corner", 90.0, length, True) for length in (300, 300, 300, 300, 40, 40, 40, 40, 30, 30, 30, 30)), kind="closed box"),
        written=as_surfaces),
    Part("product-wing", None, Facts(
        bodies=9,
        walls=(Wall(None, "curved one way", body="B1", name="Upper skin", role="skin"),
               Wall(None, "curved one way", body="B2", name="Lower skin", role="skin"),
               Wall(None, "flat", body="B3", name="Front spar", role="spar"), Wall(None, "flat", body="B4", name="Rear spar", role="spar"),
               *(Wall(None, "flat", body=f"B{5 + k}", name=f"Rib {k + 1}", role="rib") for k in range(len(WING_RIBS)))),
        name="Example straight wing", kind="wing"), make=product_wing),
)
