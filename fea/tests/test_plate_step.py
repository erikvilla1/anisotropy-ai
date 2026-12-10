"""A flat panel read from a STEP file into a plate's size (ADR-0147): the way back in of the file a plate leaves as (ADR-0146).

Two kinds of file are read here. The product's own: every plate and plate with a hole it writes reads back to the model's length,
width, thickness and hole diameter within 1e-6 mm. And files made another way, built here with Gmsh's OpenCASCADE directly and never
through `coupon_shape`, so the reader is not only held against its own writer: turned in space, stating inches, metres, centimetres
or feet, with rounded corners, two holes, an L-shaped outline, two solids, a hole off the centre, a curved shell and more. Each
refusal is held to what it says it found.

Every test that reads a shape skips with a reason when Gmsh is not installed (`uv sync --extra mesh`).
"""

import copy
import json
import math
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest

from anisotropy_fea import paths
from anisotropy_fea.coupon_shape import SMALLEST_MM, build_coupon_shape
from anisotropy_fea.mesher import gmsh_available
from anisotropy_fea.plate_step import (
    AXES, CENTRE_TOLERANCE_MM, LENGTH_UNITS, LONGER, PlateRead, PlateStepRefused, read_plate_step, size_text,
    stated_length_unit,
)
from anisotropy_fea.wing_shape import ShapeError

from test_coupon_shape import dogbone_type_iv, model_of, plate_with_a_hole, strip, table_of, thickness_of

STUDIO = Path(__file__).parents[1] / "tools" / "studio_tool.py"
needs_gmsh = pytest.mark.skipif(gmsh_available() is None,
                                reason="Gmsh is not available: from fea/ run `uv sync --extra mesh` (on Linux also apt install libglu1-mesa)")
MM = 1e-3
SIZE_MM = 1e-6  # how far a size read from a STEP file may be from the size the file was made with: a nanometre


# --- the product's own files, read back (ADR-0146 wrote them) -------------------------------------------------------------------

def sized_plate(length: float, width: float, hole: float | None = None, units: str | None = None, plies: tuple[int, float] | None = None) -> dict:
    """A plate's spec table of the given size, with a hole when one is given; `plies` is a count and a ply thickness."""
    table = plate_with_a_hole() if hole is not None else table_of("plate-pressure-isotropic")
    table["geometry"].update(length=length, width=width)
    if hole is not None:
        table["geometry"]["hole_diameter"] = hole
        table["mesh"]["element_size"] = min(length, width) / 20
    table["regions"] = []
    table["supports"] = [{"region": "Edge-Bottom", "dofs": [1, 2, 3]}]
    table["probes"] = {}
    if units is not None:
        table["units"] = units
    if plies is not None:
        table["layup"].update(angles=[0] * plies[0], ply_thickness=plies[1])
    return table


PLATES_WRITTEN = {
    "the public plate": lambda: table_of("plate-pressure-isotropic"),
    "the public plate with a hole": plate_with_a_hole,
    "longer than wide": lambda: sized_plate(300.0, 150.0),
    "wider than long": lambda: sized_plate(120.0, 400.0),
    "wider than long, with a hole": lambda: sized_plate(120.0, 400.0, hole=25.4),
    "sizes with decimals": lambda: sized_plate(237.3, 19.7, hole=6.35, plies=(8, 0.18288)),
    "a small hole": lambda: sized_plate(250.0, 36.0, hole=0.5),
    "a hole most of the width": lambda: sized_plate(80.0, 40.0, hole=15.0),
    "sixteen thin plies": lambda: sized_plate(500.0, 250.0, plies=(16, 0.125)),
    "square": lambda: sized_plate(75.0, 75.0, hole=10.0),
    "as thick as wide": lambda: sized_plate(250.0, 25.0, plies=(20, 1.25)),
    # thicker than wide with a centred hole: the hole runs through the thickness, so its axis tells the thickness (the third review: the
    # first two were refused, the next three "a round face does not run straight through its thickness")
    "thicker than wide, with a hole": lambda: sized_plate(250.0, 25.0, hole=6.0, plies=(24, 1.25)),
    "thicker than wide, with a hole, 250 by 10 and 16 thick": lambda: sized_plate(250.0, 10.0, hole=4.0, plies=(16, 1.0)),
    "4 wide, 100 long and 12 thick, with a 1 mm hole": lambda: sized_plate(100.0, 4.0, hole=1.0, plies=(12, 1.0)),
    "10 wide, 250 long and 32 thick, with a 4 mm hole": lambda: sized_plate(250.0, 10.0, hole=4.0, plies=(32, 1.0)),
    "4 long, 100 wide and 12 thick, with a 1 mm hole": lambda: sized_plate(4.0, 100.0, hole=1.0, plies=(12, 1.0)),
}
# Thicker than wide, with no hole: the second review read these back with the width and the thickness swapped. Along the file's axes the
# side along z is then not the smallest and no side is a third of the others, so the file does not show which side is the thickness:
# each is refused with its sizes along x, y and z, never read with its width for its thickness.
PLATES_WRITTEN_THICKER_THAN_WIDE = {
    "100 by 4 and 8 thick": (lambda: sized_plate(100.0, 4.0, plies=(16, 0.5)), (4.0, 100.0, 8.0)),
    "250 by 10 and 16 thick": (lambda: sized_plate(250.0, 10.0, plies=(16, 1.0)), (10.0, 250.0, 16.0)),
    "250 by 25 and 30 thick": (lambda: sized_plate(250.0, 25.0, plies=(24, 1.25)), (25.0, 250.0, 30.0)),
    "just under three times as thick as wide": (lambda: sized_plate(100.0, 4.0, plies=(14, 0.85)), (4.0, 100.0, 11.9)),
}
# Thicker than wide, with no hole, and its width (or its length) at most a third of each other side: the file holds what a panel standing
# on that edge holds, and is read as one, that side and the thickness swapped (ADR-0147 amendment 1, the known limit). The preview then
# says the file is thinner than the layup. The third review's plates: the length a third of the thickness, and the width exactly a third.
PLATES_WRITTEN_ON_THEIR_EDGE = {
    "4 wide, 100 long and 12 thick": (lambda: sized_plate(100.0, 4.0, plies=(8, 1.5)), (100.0, 12.0, 4.0)),
    "2.2 wide, 100 long and 6.6 thick: the width exactly a third": (lambda: sized_plate(100.0, 2.2, plies=(8, 0.825)), (100.0, 6.6, 2.2)),
    "2 wide, 100 long and 6 thick: the width exactly a third": (lambda: sized_plate(100.0, 2.0, plies=(8, 0.75)), (100.0, 6.0, 2.0)),
    "10 long, 100 wide and 40 thick": (lambda: sized_plate(10.0, 100.0, plies=(32, 1.25)), (100.0, 40.0, 10.0)),
    "10 long, 100 wide and 30 thick": (lambda: sized_plate(10.0, 100.0, plies=(24, 1.25)), (100.0, 30.0, 10.0)),
    "20 long, 250 wide and 60 thick": (lambda: sized_plate(20.0, 250.0, plies=(48, 1.25)), (250.0, 60.0, 20.0)),
}


def what_becomes_of(width: float, length: float, thickness: float, hole: bool) -> str:
    """What the reader makes of a plate the product writes (width along x, length along y, thickness along z), by its proportions and
    its hole, as ADR-0147 amendment 1 states it: read back as itself, refused, or read on its edge with a side and its thickness swapped.
    Ties and thirds hold within a nanometre."""
    if hole or thickness <= min(width, length) + SIZE_MM:
        return "read back"
    if any(side <= thickness / 3 + SIZE_MM and side <= other / 3 + SIZE_MM for side, other in ((width, length), (length, width))):
        return "read on its edge"
    return "refused"


def not_shown(x: float, y: float, z: float, unit: str = "mm") -> str:
    """The refusal of a panel along the file's axes whose side along z is not its smallest and no side of which is clearly thinnest."""
    return (f"The file does not show which side of the panel is its thickness: its sides along x, y and z are {x:g} {unit}, {y:g} {unit} and "
            f"{z:g} {unit}, the side along z is not its smallest, and no side is at most a third of each other side. Save the panel with its "
            "thickness along z and no larger than its other sides, or on its edge with its thickness at most a third of each other side")


def test_the_plates_read_back_here_include_the_two_the_writers_own_tests_write():
    from test_coupon_shape import KINDS

    assert KINDS["plate"]().get("kind") == PLATES_WRITTEN["the public plate"]()["kind"] == "plate"
    assert KINDS["plate with a hole"]() == PLATES_WRITTEN["the public plate with a hole"]()


@needs_gmsh
@pytest.mark.parametrize("name", list(PLATES_WRITTEN))
def test_every_plate_the_product_writes_as_a_step_file_reads_back_to_its_own_length_width_thickness_and_hole(tmp_path, name):
    """The round trip: the file `coupon_shape` writes for a plate is read back to the model's own sizes within a nanometre, and its
    length is the side along y whichever side is longer, as the plate has it."""
    model = model_of(PLATES_WRITTEN[name]())
    step = tmp_path / "plate.step"
    build_coupon_shape(model.spec, step)
    g = model.spec.geometry
    read = read_plate_step(step)
    assert read.length == pytest.approx(g.length / MM, abs=SIZE_MM) and read.width == pytest.approx(g.width / MM, abs=SIZE_MM)
    assert read.thickness == pytest.approx(thickness_of(model) / MM, abs=SIZE_MM)
    if g.hole_diameter is None:
        assert read.hole_diameter is None
    else:
        assert read.hole_diameter == pytest.approx(g.hole_diameter / MM, abs=SIZE_MM)
    assert read.file_unit == "millimetres" and read.length_from == AXES


@needs_gmsh
@pytest.mark.parametrize("name", list(PLATES_WRITTEN_THICKER_THAN_WIDE))
def test_a_plate_the_product_writes_thicker_than_it_is_wide_is_refused_with_its_sizes_and_never_read_with_its_width_for_its_thickness(tmp_path, name):
    make, sides = PLATES_WRITTEN_THICKER_THAN_WIDE[name]
    model = model_of(make())
    step = tmp_path / "plate.step"
    build_coupon_shape(model.spec, step)
    g = model.spec.geometry
    assert (g.width / MM, g.length / MM, thickness_of(model) / MM) == pytest.approx(sides, abs=SIZE_MM)
    assert refusal(step) == not_shown(*sides)


def test_which_of_the_products_plates_read_back_are_refused_or_are_read_on_their_edge_is_their_proportions_and_their_hole():
    """What divides the three lists is the plate's own proportions and whether it has a hole, as the records state it, not a choice of
    cases."""
    for lists, becomes in ((PLATES_WRITTEN, "read back"), (PLATES_WRITTEN_THICKER_THAN_WIDE, "refused"), (PLATES_WRITTEN_ON_THEIR_EDGE, "read on its edge")):
        for name, made in lists.items():
            model = model_of((made[0] if isinstance(made, tuple) else made)())
            g = model.spec.geometry
            assert what_becomes_of(g.width / MM, g.length / MM, thickness_of(model) / MM, g.hole_diameter is not None) == becomes, name


@needs_gmsh
@pytest.mark.parametrize("name", list(PLATES_WRITTEN_ON_THEIR_EDGE))
def test_a_plate_the_product_writes_whose_width_or_length_is_a_third_of_its_thickness_is_read_on_its_edge_and_the_file_is_thinner_than_its_layup(tmp_path, name):
    """The known limit: the file cannot tell such a plate from a panel standing on that edge. The longer side is taken as the length, and
    the thickness read is the layup's less what the preview states as "the file is ... thinner"."""
    make, (length, width, thickness) = PLATES_WRITTEN_ON_THEIR_EDGE[name]
    model = model_of(make())
    step = tmp_path / "plate.step"
    build_coupon_shape(model.spec, step)
    read = read_plate_step(step)
    assert (read.length, read.width, read.thickness, read.hole_diameter, read.length_from) == pytest.approx((length, width, thickness, None, LONGER), abs=SIZE_MM)
    assert read.thickness < thickness_of(model) / MM - 1.0


@needs_gmsh
def test_a_plate_stated_in_inches_is_written_in_millimetres_and_reads_back_to_its_inches(tmp_path):
    table = sized_plate(12.0, 5.0, hole=0.25, units="in-psi", plies=(8, 0.0072))
    model = model_of(table)
    build_coupon_shape(model.spec, tmp_path / "plate.step")
    read = read_plate_step(tmp_path / "plate.step", "in-psi")
    assert (read.length, read.width, read.hole_diameter) == pytest.approx((304.8, 127.0, 6.35), abs=SIZE_MM)
    assert read.thickness == pytest.approx(8 * 0.0072 * 25.4, abs=SIZE_MM)
    assert [size_text(v, "in-psi") for v in (read.length, read.width, read.hole_diameter, read.thickness)] == ["12", "5", "0.25", "0.0576"]


@needs_gmsh
@pytest.mark.parametrize("name, make, found", [
    ("a gripped strip", strip, "read"),
    ("an open-hole coupon", lambda: table_of("open-hole-im7-8552"), "read"),
    ("a strip with bonded tabs", lambda: strip(thickness=1.5, bevel=7.0), "The file holds 5 solids, an assembly."),
    ("a dog-bone", dogbone_type_iv, "The outline is not a rectangle: it has 8 straight edges and 8 round edges"),
])
def test_a_coupons_own_step_file_is_read_as_the_flat_rectangle_it_is_or_refused_for_what_it_holds(tmp_path, name, make, found):
    model = model_of(make())
    step = tmp_path / "coupon.step"
    build_coupon_shape(model.spec, step)
    if found != "read":
        with pytest.raises(PlateStepRefused) as refused:
            read_plate_step(step)
        assert found in str(refused.value), str(refused.value)
        return
    g = model.spec.geometry
    read = read_plate_step(step)
    assert (read.length, read.width, read.thickness) == pytest.approx((g.length / MM, g.width / MM, thickness_of(model) / MM), abs=SIZE_MM)
    assert read.hole_diameter == (None if g.hole_diameter is None else pytest.approx(g.hole_diameter / MM, abs=SIZE_MM))


# --- files made another way: Gmsh's OpenCASCADE directly, never `coupon_shape` -------------------------------------------------

class Drawn:
    """A shape drawn with Gmsh's OpenCASCADE and written as a STEP file, as a CAD program would hand one over."""

    def __init__(self, folder: Path):
        import gmsh

        self.gmsh, self.folder = gmsh, folder
        self.count = 0

    def write(self, build, name: str | None = None) -> Path:
        gmsh = self.gmsh
        gmsh.initialize()
        try:
            gmsh.option.setNumber("General.Terminal", 0)
            gmsh.option.setNumber("General.Verbosity", 0)
            gmsh.model.add("drawn")
            build(gmsh.model.occ)
            gmsh.model.occ.synchronize()
            self.count += 1
            path = self.folder / (name or f"drawn-{self.count}.step")
            from anisotropy_fea.wing_shape import _quiet

            with _quiet():
                gmsh.write(str(path))
        finally:
            gmsh.finalize()
        return path


@pytest.fixture
def drawn(tmp_path) -> Drawn:
    if gmsh_available() is None:
        pytest.skip("Gmsh is not available")
    return Drawn(tmp_path)


def panel(occ, length=100.0, width=60.0, thickness=2.0, holes=((30.0, 50.0, 10.0),)) -> int:
    """A panel `width` along x, `length` along y and `thickness` along z, drilled through at each (x, y, diameter)."""
    box = occ.addBox(0, 0, 0, width, length, thickness)
    if holes:
        occ.cut([(3, box)], [(3, occ.addCylinder(x, y, -1, 0, 0, thickness + 2, d / 2)) for x, y, d in holes])
    return box


def turned(occ, angle=0.7, axis=(1.0, 2.0, 3.0), move=(10.0, 20.0, 30.0)) -> None:
    """Every solid turned about an axis through the origin and moved, so nothing of it lies along x, y or z."""
    occ.rotate(occ.getEntities(3), 0, 0, 0, *axis, angle)
    occ.translate(occ.getEntities(3), *move)


UNIT_LINE = re.compile(r"#(\d+) = \( LENGTH_UNIT\(\) NAMED_UNIT\(\*\) SI_UNIT\(\.MILLI\.,\.METRE\.\) \);")


def restated(step: Path, unit: str) -> Path:
    """The file with the length unit it states written over: its numbers stand, and now count in `unit`. Gmsh writes millimetres only,
    so a file in another unit is made as a CAD program would write its header: an SI unit by its prefix, or a unit defined as so many
    millimetres (an inch is 25.4 of them)."""
    text = step.read_text(encoding="ascii")
    (found,) = UNIT_LINE.finditer(text)
    n = found.group(1)
    based = lambda word, mm: (f"#{n} = ( CONVERSION_BASED_UNIT('{word}',#900001) LENGTH_UNIT() NAMED_UNIT(#900002) );\n"  # noqa: E731
                              f"#900001 = LENGTH_MEASURE_WITH_UNIT(LENGTH_MEASURE({mm}),#900003);\n"
                              "#900002 = DIMENSIONAL_EXPONENTS(1.,0.,0.,0.,0.,0.,0.);\n"
                              "#900003 = ( LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT(.MILLI.,.METRE.) );")
    line = {"metres": f"#{n} = ( LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT($,.METRE.) );",
            "centimetres": f"#{n} = ( LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT(.CENTI.,.METRE.) );",
            "micrometres": f"#{n} = ( LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT(.MICRO.,.METRE.) );",
            "inches": based("INCH", "25.4"), "feet": based("FOOT", "304.8"), "furlongs": based("FURLONG", "201168."),
            "none": ""}[unit]
    out = step.with_name(f"{step.stem}-{unit}.step")
    out.write_text(text.replace(found.group(0), line), encoding="ascii")
    return out


def refusal(step: Path, units: str = "mm-MPa") -> str:
    with pytest.raises(PlateStepRefused) as refused:
        read_plate_step(step, units)
    return str(refused.value)


def test_a_panel_drawn_another_way_reads_to_the_sizes_it_was_drawn_with(drawn):
    read = read_plate_step(drawn.write(lambda occ: panel(occ, 100.0, 60.0, 2.0, ((30.0, 50.0, 10.0),))))
    assert read == PlateRead(length=100.0, width=60.0, thickness=2.0, hole_diameter=10.0, file_unit="millimetres", length_from=AXES)
    plain = read_plate_step(drawn.write(lambda occ: panel(occ, 237.3, 19.7, 1.46304, ())))
    assert plain == PlateRead(length=237.3, width=19.7, thickness=1.46304, hole_diameter=None, file_unit="millimetres", length_from=AXES)


def test_a_panel_that_lies_as_a_plate_is_drawn_keeps_its_side_along_y_as_its_length_even_when_it_is_the_shorter(drawn):
    read = read_plate_step(drawn.write(lambda occ: panel(occ, length=60.0, width=100.0, holes=())))
    assert (read.length, read.width, read.length_from) == (60.0, 100.0, AXES)


@pytest.mark.parametrize("angle, axis", [(0.7, (1.0, 2.0, 3.0)), (math.pi / 2, (1.0, 0.0, 0.0)), (math.pi / 2, (0.0, 1.0, 0.0)), (0.3, (0.0, 0.0, 1.0)),
                                          (2.1, (-3.0, 0.5, 1.0))],
                         ids=["about a skew axis", "on its edge, in the xz plane", "on its end, in the yz plane", "flat, turned 17 degrees about z",
                              "about another skew axis"])
def test_a_panel_turned_and_moved_in_space_reads_to_the_same_sizes_and_its_longer_side_is_its_length(drawn, angle, axis):
    def build(occ):
        panel(occ, length=60.0, width=100.0, thickness=2.5, holes=((50.0, 30.0, 12.0),))  # drawn with its longer side along x
        turned(occ, angle, axis)

    read = read_plate_step(drawn.write(build))
    assert (read.length, read.width, read.thickness, read.hole_diameter) == pytest.approx((100.0, 60.0, 2.5, 12.0), abs=SIZE_MM)
    assert read.length_from == LONGER


@pytest.mark.parametrize("build, sides", [
    (lambda occ: panel(occ, 250.0, 25.0, 30.0, ()), (25.0, 250.0, 30.0)),
    (lambda occ: occ.addBox(5.0, 6.0, 7.0, 100.0, 4.0, 10.0), (100.0, 4.0, 10.0)),
    (lambda occ: occ.addBox(5.0, 6.0, 7.0, 4.0, 100.0, 11.9), (4.0, 100.0, 11.9)),
    (lambda occ: occ.addBox(5.0, 6.0, 7.0, 4.0, 4.0, 100.0), (4.0, 4.0, 100.0)),
], ids=["the second review's strip", "100 along x, 4 along y and 10 along z", "4 along x and just under three times as thick along z",
        "a square bar standing on its end"])
def test_a_panel_along_the_axes_whose_side_along_z_is_not_its_smallest_and_no_side_clearly_thinnest_is_refused_with_its_sizes(drawn, build, sides):
    """The file does not show which side is the thickness. The second review's strip, 25 along x, 250 along y and 30 along z, was read 30
    wide and 25 thick with no refusal (its largest faces are its sides); a block 100, 4 and 10 along x, y and z was then read 4 long, 100
    wide and 10 thick. Each is refused with its sizes instead of read by a guess."""
    assert refusal(drawn.write(build)) == not_shown(*sides)


def hole_along(axis: int, box: tuple[float, float, float], diameter: float):
    """A block `box` along x, y and z with a round hole of `diameter` through its centre along x (0), y (1) or z (2)."""
    def build(occ):
        solid = occ.addBox(0.0, 0.0, 0.0, *box)
        start = [b / 2 for b in box]
        start[axis], reach = -1.0, [0.0, 0.0, 0.0]
        reach[axis] = box[axis] + 2.0
        occ.cut([(3, solid)], [(3, occ.addCylinder(*start, *reach, diameter / 2))])

    return build


@pytest.mark.parametrize("build, read", [
    (hole_along(2, (25.0, 250.0, 30.0), 6.0), (250.0, 25.0, 30.0, 6.0, AXES)),
    (hole_along(2, (4.0, 100.0, 12.0), 1.0), (100.0, 4.0, 12.0, 1.0, AXES)),
    (hole_along(2, (100.0, 10.0, 40.0), 2.0), (10.0, 100.0, 40.0, 2.0, AXES)),
    (hole_along(1, (60.0, 25.0, 30.0), 6.0), (60.0, 30.0, 25.0, 6.0, LONGER)),
    (hole_along(0, (2.5, 60.0, 100.0), 10.0), (100.0, 60.0, 2.5, 10.0, LONGER)),
], ids=["the second review's strip with a hole at its centre", "a plate 4 wide and 12 thick with a 1 mm hole", "a plate 10 long and 40 thick with a 2 mm hole",
        "its hole along y, its smallest side", "standing on its end, its hole along x"])
def test_a_panel_along_the_axes_with_a_hole_takes_the_holes_axis_for_its_thickness_when_the_hole_runs_along_z_or_its_smallest_side(drawn, build, read):
    """A hole runs from face to face, so its axis says which side is the thickness: along z, as a plate is drawn here, whatever the
    proportions, and along x or y where that side is the smallest. The third review: the second and third were refused, "a round face
    does not run straight through its thickness"; the fourth, "The file does not show which side of the panel is its thickness"."""
    got = read_plate_step(drawn.write(build))
    assert (got.length, got.width, got.thickness, got.hole_diameter, got.length_from) == pytest.approx(read, abs=SIZE_MM)


@pytest.mark.parametrize("build, read", [
    (hole_along(1, (4.0, 12.0, 100.0), 1.0), (100.0, 4.0, 12.0, 1.0, LONGER)),
    (hole_along(1, (5.0, 12.0, 100.0), 1.0), (100.0, 5.0, 12.0, 1.0, LONGER)),
    (hole_along(1, (10.0, 32.0, 250.0), 4.0), (250.0, 10.0, 32.0, 4.0, LONGER)),
    (hole_along(0, (12.0, 4.0, 100.0), 1.0), (100.0, 4.0, 12.0, 1.0, LONGER)),
    (hole_along(1, (100.0, 10.0, 5.0), 3.0), (100.0, 5.0, 10.0, 3.0, LONGER)),
    (hole_along(0, (25.0, 250.0, 2.5), 1.0), (250.0, 2.5, 25.0, 1.0, LONGER)),
], ids=["y up, 4 wide and 12 thick with a 1 mm hole", "y up, 5 wide and 12 thick with a 1 mm hole", "y up, 10 wide and 32 thick with a 4 mm hole",
        "x up, 4 wide and 12 thick with a 1 mm hole", "its side along z the smallest, its hole along y", "25 along x, 250 along y and 2.5 along z, drilled along x"])
def test_a_panel_along_the_axes_with_a_round_hole_through_it_takes_the_holes_axis_for_its_thickness_on_any_side(drawn, build, read):
    """The fourth review: a plate saved with y up, thicker than wide with a hole at its centre, was refused as "a round face does not run
    straight through its thickness" (the first, third and fourth here), or as "The file does not show which side of the panel is its
    thickness" (the second), though its hole runs from face to face along y; the same plates with z up read back. A round hole opens as
    a circle in each of the two flat faces across it, so the side it runs along is the thickness, whichever side that is. The last, a
    block 25 along x, 250 along y and 2.5 along z drilled along x, the third review took for a strip 2.5 thick with a hole across its
    width and refused; its file is the same as a panel 2.5 wide and 25 thick with its hole through its thickness, and is read as one."""
    got = read_plate_step(drawn.write(build))
    assert (got.length, got.width, got.thickness, got.hole_diameter, got.length_from) == pytest.approx(read, abs=SIZE_MM)


def rounded_edge_and_hole(occ):
    """A panel 60 by 100 by 2 with its hole at the centre and one edge of its top face rounded: a round face along x beside the hole."""
    import gmsh

    box = occ.addBox(0, 0, 0, 60, 100, 2)
    occ.synchronize()
    edge = next(tag for _, tag in gmsh.model.getEntities(1) if all(abs(v - w) < 1e-6 for v, w in zip(
        [gmsh.model.getBoundingBox(1, tag)[k] for k in (1, 2, 4, 5)], (0, 2, 0, 2), strict=True)))
    occ.cut(occ.fillet([box], [edge], [0.5]), [(3, occ.addCylinder(30, 50, -1, 0, 0, 4, 5))])


def blind_along(axis: int, box: tuple[float, float, float], diameter: float, depth: float):
    """A block with a round hole of `diameter` at the centre of its face across `axis`, `depth` deep: it opens on that face only."""
    def build(occ):
        solid = occ.addBox(0.0, 0.0, 0.0, *box)
        start = [b / 2 for b in box]
        start[axis], reach = box[axis] - depth, [0.0, 0.0, 0.0]
        reach[axis] = depth + 1.0
        occ.cut([(3, solid)], [(3, occ.addCylinder(*start, *reach, diameter / 2))])

    return build


def test_a_round_face_beside_the_hole_that_does_not_run_through_the_thickness_the_hole_shows_is_refused_so(drawn):
    said = refusal(drawn.write(rounded_edge_and_hole))
    assert said == "The solid is not a flat panel of one thickness: a round face does not run straight through its thickness", said


@pytest.mark.parametrize("build, taken", [
    (blind_along(1, (4.0, 12.0, 100.0), 1.0, 2.0), "4 mm"),
    (lambda occ: occ.cut([(3, occ.addBox(0, 0, 0, 36.0, 250.0, 2.5))], [(3, occ.addCylinder(18.0, 125.0 - 0.6, -1.0, 0.0, 0.6, 4.5, 3.0))]), "2.5 mm"),
], ids=["a block 4 by 12 by 100 with a hole 2 mm deep across y", "a panel with a hole that slants through it"])
def test_a_round_face_with_no_round_hole_through_the_panel_to_show_its_thickness_is_refused_against_the_side_taken_for_it(drawn, build, taken):
    """With no round hole through it, a block's thickness is told by its proportions, and a round face that does not run through the side
    so taken is refused as that, and not as a face that does not run through the thickness, which the file does not show. A block 4 along
    x, 12 along y and 100 along z with a hole 2 mm deep in its face across y: its side along x, a third of the others, is taken. A hole
    that slants through a panel opens in ellipses, not circles, so it shows no thickness either; the panel's proportions give its 2.5 mm."""
    said = refusal(drawn.write(build))
    assert said == f"The solid is not a flat panel of one thickness: a round face does not run straight through the side taken for its thickness, {taken}", said


def test_round_holes_through_a_block_along_two_of_its_sides_are_refused_as_holes_two_ways(drawn):
    def build(occ):
        solid = occ.addBox(0.0, 0.0, 0.0, 20.0, 20.0, 100.0)
        occ.cut([(3, solid)], [(3, occ.addCylinder(-1.0, 10.0, 25.0, 22.0, 0.0, 0.0, 2.0)), (3, occ.addCylinder(10.0, -1.0, 75.0, 0.0, 22.0, 0.0, 2.0))])

    said = refusal(drawn.write(build))
    assert said == ("The panel has round holes through it in 2 directions. A plate here has one round hole at its centre, through its "
                    "thickness"), said


def test_a_panel_with_many_blind_holes_looks_at_each_way_and_each_face_for_a_holes_opening_once(drawn, monkeypatch):
    """The fifth review: looking for round holes through the panel (`_bored`) took every round face's way again when it was no hole
    through, and looked again at every flat face across it for an opening, so 400 blind holes along z looked 160,800 times and took 15 s
    to refuse where they had taken 1.1 s before the fourth review's change; a file of some 2.5 MB could reach the reader's time limit.
    Each way is looked at once, and each face for an opening once at most."""
    from anisotropy_fea import plate_step

    side = 21

    def build(occ):
        box = occ.addBox(0.0, 0.0, 0.0, 10.0 * side + 10.0, 10.0 * side + 10.0, 5.0)
        occ.cut([(3, box)], [(3, occ.addCylinder(10.0 + 10.0 * (k % side), 10.0 + 10.0 * (k // side), 2.0, 0.0, 0.0, 4.0, 1.5)) for k in range(400)])

    step = drawn.write(build)
    looked: list[int] = []
    opens = plate_step._opens
    monkeypatch.setattr(plate_step, "_opens", lambda gmsh, face: looked.append(face) or opens(gmsh, face))
    said = refusal(step)
    assert said.startswith("The solid is not a flat panel of one thickness"), said
    assert len(looked) == len(set(looked)), f"{len(looked)} looks at {len(set(looked))} faces"
    assert len(looked) <= 402, len(looked)  # the panel's top and bottom and the 400 holes' floors, each once at most


def test_a_turned_panel_thicker_than_it_is_wide_with_a_hole_is_refused_as_turned_and_not_as_a_hole_that_does_not_run_through(drawn):
    """The third review: turned, the product's plate 4 wide and 12 thick with a 1 mm hole was refused as "a round face does not run
    straight through its thickness"; its largest faces are its sides. The hole's axis gives the thickness, and the panel is turned and
    not clearly thinner than it is wide."""
    def build(occ):
        hole_along(2, (4.0, 100.0, 12.0), 1.0)(occ)
        turned(occ)

    said = refusal(drawn.write(build))
    assert said.startswith("The panel is turned in the file and is not clearly thinner than it is wide: its sides are 4 mm, 12 mm and 100 mm."), said


@pytest.mark.parametrize("build, read", [
    (lambda occ: occ.addBox(5.0, 6.0, 7.0, 0.1, 0.3, 1.0), (1.0, 0.3, 0.1)),
    (lambda occ: occ.addBox(5.0, 6.0, 7.0, 2.2, 100.0, 6.6), (100.0, 6.6, 2.2)),
    (lambda occ: (panel(occ, 1.0, 0.3, 0.1, ()), turned(occ)), (1.0, 0.3, 0.1)),
], ids=["0.1 along x, a third of 0.3 along y", "2.2 along x, a third of 6.6 along z", "turned, 0.1 thick and 0.3 wide"])
def test_a_side_exactly_a_third_of_another_is_at_most_a_third_of_it_whatever_the_floats_make_of_a_third(drawn, build, read):
    """The third review: "no side is at most a third of each other side" was said of 0.1 beside 0.3, since a third of 0.3 in floats is
    under 0.1. A third is compared within the size tolerance, as every other size is."""
    got = read_plate_step(drawn.write(build))
    assert (got.length, got.width, got.thickness, got.length_from) == pytest.approx((*read, LONGER), abs=SIZE_MM)


def test_a_refused_panels_sizes_are_in_the_plates_own_units(drawn):
    said = refusal(drawn.write(lambda occ: occ.addBox(0.0, 0.0, 0.0, 25.4, 254.0, 30.48)), "in-psi")
    assert said == not_shown(1.0, 10.0, 1.2, "in"), said


@pytest.mark.parametrize("box, sizes", [
    ((25.0, 250.0, 25.0), (250.0, 25.0, 25.0)),  # as thick as wide: either side gives the same sizes
    ((25.0, 250.0, 20.0), (250.0, 25.0, 20.0)),  # thinnest along z, though not by a third
    ((250.0, 30.0, 30.0), (30.0, 250.0, 30.0)),  # its length along x, and as thick as wide: the side along y stays the length
], ids=["as thick as wide", "thinnest along z", "as thick as wide, its length along x"])
def test_a_panel_along_the_axes_whose_side_along_z_is_its_smallest_takes_z_as_its_thickness(drawn, box, sizes):
    read = read_plate_step(drawn.write(lambda occ: occ.addBox(5.0, 6.0, 7.0, *box)))
    assert (read.length, read.width, read.thickness, read.length_from) == (*sizes, AXES)


@pytest.mark.parametrize("box, sizes", [
    ((100.0, 2.5, 60.0), (100.0, 60.0, 2.5)),  # lying flat as a CAD program with y up draws a panel: thinnest along y
    ((2.5, 60.0, 100.0), (100.0, 60.0, 2.5)),  # standing on its end: thinnest along x
    ((250.0, 12.0, 36.0), (250.0, 36.0, 12.0)),  # its span along y a third of the next: still a panel on its edge
], ids=["along y", "along x", "a third of its width"])
def test_a_panel_standing_on_its_edge_along_the_axes_takes_its_thin_side_as_its_thickness(drawn, box, sizes):
    """Along the axes, a span along x or y at most a third of each other span is the thickness of a panel standing on its edge, and the
    longer of its other sides is the length."""
    read = read_plate_step(drawn.write(lambda occ: occ.addBox(5.0, 6.0, 7.0, *box)))
    assert (read.length, read.width, read.thickness, read.length_from) == (*sizes, LONGER)


@pytest.mark.parametrize("width, thickness, holes", [(25.0, 30.0, ()), (25.0, 30.0, ((12.5, 125.0, 6.0),)), (4.0, 8.0, ()), (16.0, 10.0, ()),
                                                     (25.0, 25.0, ()), (36.0, 12.1, ())],
                         ids=["thicker than wide", "thicker than wide, with a hole", "twice as thick as wide", "10 thick and 16 wide",
                              "as thick as wide", "just over a third as thick as wide"])
def test_a_turned_panel_not_clearly_thinner_than_it_is_wide_is_refused_and_never_read_with_its_width_for_its_thickness(drawn, width, thickness, holes):
    """Turned off the file's axes, a panel has only its largest faces to tell its thickness by: a strip 25 wide and 30 thick was read 30
    wide and 25 thick. It is read only when its thickness is at most a third of each other side, and otherwise refused in plain words."""
    def build(occ):
        panel(occ, 250.0, width, thickness, holes)
        turned(occ)

    said = refusal(drawn.write(build))
    sides = sorted([width, thickness, 250.0])
    assert said == (f"The panel is turned in the file and is not clearly thinner than it is wide: its sides are {sides[0]:g} mm, {sides[1]:g} mm and "
                    f"{sides[2]:g} mm. A turned panel is read only when its thickness is at most a third of each other side, so which side is its "
                    "thickness is not guessed. Save it lying as a plate is drawn here, its thickness along z and its sides along x and y"), said


def test_a_turned_panel_a_third_as_thick_as_it_is_wide_is_read(drawn):
    def build(occ):
        panel(occ, 250.0, 36.0, 12.0, ((18.0, 125.0, 6.0),))
        turned(occ)

    read = read_plate_step(drawn.write(build))
    assert (read.length, read.width, read.thickness, read.hole_diameter, read.length_from) == pytest.approx((250.0, 36.0, 12.0, 6.0, LONGER), abs=SIZE_MM)


@pytest.mark.parametrize("unit, mm", [("millimetres", 1.0), ("centimetres", 10.0), ("metres", 1000.0), ("inches", 25.4), ("feet", 304.8)])
@pytest.mark.parametrize("pose", ["as drawn", "turned"])
def test_a_file_is_read_in_the_unit_it_states(drawn, unit, mm, pose):
    """The same numbers, 0.3 by 0.15 by 0.004 with a hole of 0.025, stated in each unit a file may state: what is read is those numbers
    of that unit, in millimetres."""
    def build(occ):
        panel(occ, length=0.3, width=0.15, thickness=0.004, holes=((0.075, 0.15, 0.025),))
        if pose == "turned":
            turned(occ, move=(0.01, 0.02, 0.03))

    step = drawn.write(build)
    read = read_plate_step(step if unit == "millimetres" else restated(step, unit))
    assert read.file_unit == unit
    assert (read.length, read.width, read.thickness, read.hole_diameter) == pytest.approx((0.3 * mm, 0.15 * mm, 0.004 * mm, 0.025 * mm), abs=SIZE_MM)


def test_the_units_tried_are_every_unit_the_reader_accepts():
    assert set(LENGTH_UNITS.values()) == {"millimetres", "centimetres", "metres", "inches", "feet"}


def test_a_panel_in_inches_is_stated_in_the_plates_own_units_whichever_they_are(drawn):
    step = restated(drawn.write(lambda occ: panel(occ, length=12.0, width=5.0, thickness=0.125, holes=((2.5, 6.0, 0.25),))), "inches")
    read = read_plate_step(step)
    assert (read.length, read.width, read.thickness, read.hole_diameter) == pytest.approx((304.8, 127.0, 3.175, 6.35), abs=SIZE_MM)
    assert [size_text(read.length, units) for units in ("mm-MPa", "m-Pa", "in-psi", "in-ksi")] == ["304.8", "0.3048", "12", "12"]
    assert [size_text(read.hole_diameter, units) for units in ("mm-MPa", "m-Pa", "in-psi")] == ["6.35", "0.00635", "0.25"]


def test_a_size_is_written_in_plain_digits_with_at_most_twelve_and_no_exponent():
    assert size_text(300.0, "in-psi") == "11.811023622" and size_text(0.001, "m-Pa") == "0.000001" and size_text(250.0, "mm-MPa") == "250"
    assert abs(float(size_text(300.0, "in-psi")) * 25.4 - 300.0) < SIZE_MM


@pytest.mark.parametrize("unit, said", [
    ("micrometres", "The file states its lengths in a unit of 0.001 mm, which is not read. Lengths in millimetres, centimetres, metres, inches and feet are read"),
    ("furlongs", "The file states its lengths in a unit of 201168 mm, which is not read."),
    ("none", "The file states no length unit, so its sizes cannot be read."),
])
def test_a_file_in_a_unit_never_tried_or_with_no_unit_is_refused_and_not_read_by_a_default(drawn, unit, said):
    assert said in refusal(restated(drawn.write(panel), unit))


def test_a_file_that_states_two_length_units_is_refused(drawn):
    step = drawn.write(panel)
    text = step.read_text(encoding="ascii")
    extra = ("#900010 = ( GEOMETRIC_REPRESENTATION_CONTEXT(3) GLOBAL_UNIT_ASSIGNED_CONTEXT((#900011)) REPRESENTATION_CONTEXT('other','3D') );\n"
             "#900011 = ( LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT($,.METRE.) );\nENDSEC;")
    step.write_text(text.replace("ENDSEC;", extra, 2).replace(extra, "ENDSEC;", 1), encoding="ascii")  # into the data section, not the header
    assert "The file states more than one length unit (millimetres and metres)" in refusal(step)


def test_the_unit_is_read_from_the_files_unit_context_and_not_from_a_name_that_spells_one():
    """A part named like a unit, a comment and a unit no context uses change nothing: the unit is the one the shape's context assigns."""
    data = (b"ISO-10303-21;\nDATA;\n/* #9 = ( LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT($,.METRE.) ); */\n"
            b"#1 = PRODUCT('SI_UNIT(.MILLI.,.METRE.); GLOBAL_UNIT_ASSIGNED_CONTEXT((#3))','it''s',(#2));\n"
            b"#3 = ( LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT(.CENTI.,.METRE.) );\n"
            b"#4 = ( GEOMETRIC_REPRESENTATION_CONTEXT(3)\n  GLOBAL_UNIT_ASSIGNED_CONTEXT( ( #5 , #6 ) ) REPRESENTATION_CONTEXT('','') );\n"
            b"#5 = ( CONVERSION_BASED_UNIT( 'inch' , #7 ) LENGTH_UNIT() NAMED_UNIT(#8) );\n#6 = ( NAMED_UNIT(*) PLANE_ANGLE_UNIT() SI_UNIT($,.RADIAN.) );\n"
            b"#7 = LENGTH_MEASURE_WITH_UNIT( LENGTH_MEASURE( 2.54 ), #3 );\nENDSEC;\nEND-ISO-10303-21;\n")
    assert stated_length_unit(data) == (25.4, "inches")  # 2.54 of a centimetre


# --- a unit defined as so many of another: read when the other is a metric unit, refused by name when it is itself defined -------

def with_unit(step: Path, lines: str, name: str) -> Path:
    """The file with the statement of its length unit written over by `lines`, in which `{n}` stands for that statement's number: its
    numbers stand, and now count in the unit the lines state."""
    text = step.read_text(encoding="ascii")
    (found,) = UNIT_LINE.finditer(text)
    out = step.with_name(f"{step.stem}-{name}.step")
    out.write_text(text.replace(found.group(0), lines.replace("{n}", found.group(1))), encoding="ascii")
    return out


EXPONENTS = "#900002 = DIMENSIONAL_EXPONENTS(1.,0.,0.,0.,0.,0.,0.);\n"


def so_many(word: str, of: str, prefix: str, measure: str = "LENGTH_MEASURE_WITH_UNIT(LENGTH_MEASURE({of}),#900003)") -> str:
    """The statements of a unit defined as `of` of the metric unit with `prefix`: an inch as 25.4 of a millimetre."""
    return (f"#{{n}} = ( CONVERSION_BASED_UNIT('{word}',#900001) LENGTH_UNIT() NAMED_UNIT(#900002) );\n#900001 = {measure.format(of=of)};\n"
            f"{EXPONENTS}#900003 = ( LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT({prefix},.METRE.) );")


def inch_panel(occ) -> None:
    """A panel whose numbers are 12 by 5 by 0.125 with a hole of 0.25 at its centre: a panel drawn in inches."""
    panel(occ, length=12.0, width=5.0, thickness=0.125, holes=((2.5, 6.0, 0.25),))


# A unit defined through another defined unit, each a valid STEP file. The kernel does not follow the second definition and reads the
# numbers as millimetres, so 12 ft would be offered as 12 mm: the review of the first build read each of these as (12, 5, 0.125, 0.25).
CHAINED = {
    "a foot as 12 inches, the inch as 25.4 mm": (
        "#{n} = ( CONVERSION_BASED_UNIT('FOOT',#900001) LENGTH_UNIT() NAMED_UNIT(#900002) );\n"
        "#900001 = LENGTH_MEASURE_WITH_UNIT(LENGTH_MEASURE(12.),#900004);\n" + EXPONENTS
        + "#900003 = ( LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT(.MILLI.,.METRE.) );\n"
        "#900004 = ( CONVERSION_BASED_UNIT('INCH',#900005) LENGTH_UNIT() NAMED_UNIT(#900002) );\n"
        "#900005 = LENGTH_MEASURE_WITH_UNIT(LENGTH_MEASURE(25.4),#900003);"),
    "an inch as 25.4 of a millimetre that is itself defined as 0.001 m": (
        "#{n} = ( CONVERSION_BASED_UNIT('INCH',#900001) LENGTH_UNIT() NAMED_UNIT(#900002) );\n"
        "#900001 = LENGTH_MEASURE_WITH_UNIT(LENGTH_MEASURE(25.4),#900004);\n" + EXPONENTS
        + "#900003 = ( LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT($,.METRE.) );\n"
        "#900004 = ( CONVERSION_BASED_UNIT('MILLIMETRE',#900005) LENGTH_UNIT() NAMED_UNIT(#900002) );\n"
        "#900005 = LENGTH_MEASURE_WITH_UNIT(LENGTH_MEASURE(0.001),#900003);"),
    "a millimetre as so many inches, the inch as 25.4 mm": (
        "#{n} = ( CONVERSION_BASED_UNIT('MM',#900001) LENGTH_UNIT() NAMED_UNIT(#900002) );\n"
        "#900001 = LENGTH_MEASURE_WITH_UNIT(LENGTH_MEASURE(0.0393700787401575),#900004);\n" + EXPONENTS
        + "#900003 = ( LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT(.MILLI.,.METRE.) );\n"
        "#900004 = ( CONVERSION_BASED_UNIT('INCH',#900005) LENGTH_UNIT() NAMED_UNIT(#900002) );\n"
        "#900005 = LENGTH_MEASURE_WITH_UNIT(LENGTH_MEASURE(25.4),#900003);"),
}


@pytest.mark.parametrize("name", list(CHAINED))
@pytest.mark.parametrize("pose", ["as drawn", "turned"])
def test_a_unit_defined_through_another_defined_unit_is_refused_by_name_and_never_read_on_trust(drawn, name, pose):
    """Read with the real kernel behind the reader: a file whose foot is 12 of an inch, or whose inch counts a millimetre that is itself
    a defined unit, is refused before the kernel is trusted with it, whichever way the panel lies."""
    def build(occ):
        inch_panel(occ)
        if pose == "turned":
            turned(occ, move=(1.0, 2.0, 3.0))

    step = with_unit(drawn.write(build), CHAINED[name], "chained")
    said = refusal(step)
    assert said == ("The file defines its length unit as so many of another defined unit, not of a metric one (a foot as 12 inches, say). Such a "
                    "unit is not read: a unit is read when it is metric, or defined as so many of a metric unit"), said
    with pytest.raises(PlateStepRefused):
        stated_length_unit(step.read_bytes())


@pytest.mark.parametrize("word, of, prefix, unit, mm", [
    ("INCH", "25.4", ".MILLI.", "inches", 25.4), ("INCH", "2.54", ".CENTI.", "inches", 25.4), ("INCH", "0.254", ".DECI.", "inches", 25.4),
    ("INCH", "25400.", ".MICRO.", "inches", 25.4), ("INCH", "0.0254", "$", "inches", 25.4), ("INCH", "2.54E+01", ".MILLI.", "inches", 25.4),
    ("FOOT", "304.8", ".MILLI.", "feet", 304.8), ("FOOT", "0.3048", "$", "feet", 304.8), ("FOOT", "0.0003048", ".KILO.", "feet", 304.8),
    ("CENTIMETRE", "10.", ".MILLI.", "centimetres", 10.0), ("METRE", "1000.", ".MILLI.", "metres", 1000.0), ("MILLIMETRE", "0.001", "$", "millimetres", 1.0),
])
def test_a_unit_defined_as_so_many_of_a_metric_unit_is_read_whichever_metric_unit_it_counts(drawn, word, of, prefix, unit, mm):
    """One level, through the real kernel: an inch as 25.4 mm, 2.54 cm, 0.254 dm, 25400 micrometres or 0.0254 m; a foot as 0.3048 m or
    0.0003048 km. The numbers 12, 5, 0.125 and 0.25 are read as that many of the unit."""
    read = read_plate_step(with_unit(drawn.write(inch_panel), so_many(word, of, prefix), "of-metric"))
    assert read.file_unit == unit
    assert (read.length, read.width, read.thickness, read.hole_diameter) == pytest.approx((12 * mm, 5 * mm, 0.125 * mm, 0.25 * mm), abs=SIZE_MM)


def test_a_unit_whose_measure_is_written_as_a_plain_measure_with_unit_is_read(drawn):
    """`MEASURE_WITH_UNIT(LENGTH_MEASURE(25.4),#n)` is the same statement by its supertype's name, and the kernel reads it the same."""
    step = with_unit(drawn.write(inch_panel), so_many("INCH", "25.4", ".MILLI.", "MEASURE_WITH_UNIT(LENGTH_MEASURE({of}),#900003)"), "measure")
    read = read_plate_step(step)
    assert read.file_unit == "inches"
    assert (read.length, read.width, read.thickness, read.hole_diameter) == pytest.approx((304.8, 127.0, 3.175, 6.35), abs=SIZE_MM)


@pytest.mark.parametrize("measure", ["LENGTH_MEASURE_WITH_UNIT({of},#900003)", "MEASURE_WITH_UNIT( {of} , #900003 )"])
@pytest.mark.parametrize("of, prefix", [("25.4", ".MILLI."), ("0.0254", "$"), ("2.54E+01", ".MILLI.")])
def test_a_unit_whose_measure_is_a_bare_number_is_read_as_the_kernel_reads_it(drawn, measure, of, prefix):
    """Some older exporters write an inch's measure as a bare number, not typed as LENGTH_MEASURE(25.4). The kernel reads it the same
    (checked here through it), so it is read when the unit it counts is metric and the number finite and above nothing."""
    read = read_plate_step(with_unit(drawn.write(inch_panel), so_many("INCH", of, prefix, measure), "bare"))
    assert read.file_unit == "inches"
    assert (read.length, read.width, read.thickness, read.hole_diameter) == pytest.approx((304.8, 127.0, 3.175, 6.35), abs=SIZE_MM)


@pytest.mark.parametrize("measure", ["LENGTH_MEASURE_WITH_UNIT(-25.4,#900003)", "LENGTH_MEASURE_WITH_UNIT(0.,#900003)",
                                     "LENGTH_MEASURE_WITH_UNIT(25.4,#900002)"],
                         ids=["below nothing", "nothing", "counting no length unit"])
def test_a_bare_measure_that_is_not_a_length_of_a_metric_unit_is_still_refused(drawn, measure):
    said = refusal(with_unit(drawn.write(inch_panel), so_many("INCH", "25.4", ".MILLI.", measure), "bare-bad"))
    assert said.startswith("The file states a length unit that could not be read."), said


@pytest.mark.parametrize("measure", [
    "( LENGTH_MEASURE_WITH_UNIT() MEASURE_WITH_UNIT(LENGTH_MEASURE({of}),#900003) )",  # the kernel reads this one's numbers as millimetres
    "LENGTH_MEASURE_WITH_UNIT(POSITIVE_LENGTH_MEASURE({of}),#900003)", "LENGTH_MEASURE_WITH_UNIT(LENGTH_MEASURE({of}),#900003,#900002)",
], ids=["the measure as a list of its types", "a positive length measure", "a measure with a third value"])
def test_a_measure_written_any_other_way_is_not_read_on_trust(drawn, measure):
    said = refusal(with_unit(drawn.write(inch_panel), so_many("INCH", "25.4", ".MILLI.", measure), "other-measure"))
    assert said.startswith("The file states a length unit that could not be read."), said


# Files no CAD program writes, each made by hand: what its text states for a unit is not what the kernel reads its numbers in. The first
# build answered each with the kernel's sizes under the other unit's name.
def twice(text: str, found: re.Match) -> str:
    """The unit's statement number stated twice: as millimetres, then as inches."""
    return text.replace(found.group(0), found.group(0) + "\n" + so_many("INCH", "25.4", ".MILLI.").replace("{n}", found.group(1)))


def after_the_end(text: str, found: re.Match) -> str:
    """No unit in the file's data, and centimetres stated after the file's end."""
    return text.replace(found.group(0), "") + f"#{found.group(1)} = ( LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT(.CENTI.,.METRE.) );\n"


def in_the_header(text: str, found: re.Match) -> str:
    """No unit in the file's data, and centimetres stated in its header."""
    return text.replace(found.group(0), "").replace("ENDSEC;", f"#{found.group(1)} = ( LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT(.CENTI.,.METRE.) );\nENDSEC;", 1)


def two_prefixes(text: str, found: re.Match) -> str:
    """One unit statement with two metric units in it."""
    return text.replace(found.group(0), f"#{found.group(1)} = ( LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT(.CENTI.,.METRE.) SI_UNIT(.MILLI.,.METRE.) );")


UNCHECKED = "The file's sizes could not be checked against the unit it states ({unit}): the corner points in its text and the shape read from it do not agree, so nothing was read from it"


@pytest.mark.parametrize("change, said", [
    (twice, UNCHECKED.format(unit="inches")), (after_the_end, UNCHECKED.format(unit="centimetres")), (in_the_header, UNCHECKED.format(unit="centimetres")),
    (two_prefixes, "The file states a length unit that could not be read. Lengths in millimetres, centimetres, metres, inches and feet are read"),
], ids=["twice", "after_the_end", "in_the_header", "two_prefixes"])
def test_a_file_whose_text_states_one_unit_and_whose_shape_is_read_in_another_is_refused(drawn, change, said):
    """The sizes are the kernel's and the unit's name is the text's: where the two do not agree nothing is read. The corners the file's
    text states, in the unit it states, must span the panel the kernel read."""
    step = drawn.write(inch_panel)
    text = step.read_text(encoding="ascii")
    (found,) = UNIT_LINE.finditer(text)
    step.write_text(change(text, found), encoding="ascii")
    assert refusal(step) == said


def test_the_check_of_the_stated_unit_passes_every_unit_read_and_refuses_a_file_with_no_corner_points_to_go_by(drawn, monkeypatch):
    """What the text states is what the kernel read for every panel in this file that is read at all (each goes through the check); a
    file whose text states no corner point, or too many to be a panel's, cannot be checked and is not read."""
    import anisotropy_fea.plate_step as plate_step

    step = drawn.write(inch_panel)
    assert read_plate_step(restated(step, "inches")).length == pytest.approx(304.8, abs=SIZE_MM)
    monkeypatch.setattr(plate_step, "MOST_CORNERS", 4)
    assert refusal(step) == UNCHECKED.format(unit="millimetres")


# --- a file's text is someone else's: read in one pass, and no number the kernel cannot take reaches it -------------------------

GATE = """
import sys, time
from anisotropy_fea.plate_step import PlateStepRefused, stated_length_unit
data = eval(sys.argv[1])
started = time.perf_counter()
try:
    print("read", stated_length_unit(data))
except PlateStepRefused as refused:
    print("refused", refused)
print(f"seconds {time.perf_counter() - started:.3f}")
"""
HOSTILE_TEXT = {
    "90 quotes after a statement's start and no semicolon": "b'ISO-10303-21;\\nDATA;\\n#1=UNIT' + b\"'\" * 90 + b'\\n'",
    "a statement's start and five million spaces": "b'ISO-10303-21;\\nDATA;\\n#1=' + b' ' * 5_000_000",
    "a million statement starts and no semicolon": "b'ISO-10303-21;\\nDATA;\\n' + b'#1=UNIT ' * 600_000",
    "a million comments left open": "b'ISO-10303-21;\\nDATA;\\n' + b'/* UNIT ' * 600_000",
    "a million empty names": "b'ISO-10303-21;\\nDATA;\\n#1=UNIT(' + b\"''\" * 1_000_000 + b');\\n'",
    "one unit named a million times by one context": ("b'ISO-10303-21;\\nDATA;\\n#1=(GLOBAL_UNIT_ASSIGNED_CONTEXT((' + b'#2,' * 1_000_000 + b'#2)) UNIT);"
                                                      "#2=( LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT(.MICRO.,.METRE.) );'"),
    "a statement number of a million digits": "b'ISO-10303-21;\\nDATA;\\n#' + b'7' * 1_000_000 + b' = UNIT(#' + b'7' * 1_000_000 + b');\\n'",
    "five million semicolons": "b'ISO-10303-21;\\nDATA;\\n' + b';' * 5_000_000",
}
GATE_SECONDS = 5.0  # each is a few hundredths of a second on a laptop; the first build's statement pattern took minutes to years


@pytest.mark.parametrize("name", list(HOSTILE_TEXT))
def test_text_made_to_stall_the_unit_reader_is_answered_in_a_moment(name):
    """The file's text is read in one pass. Each of these is run in a process of its own, stopped after a minute, so a reader that
    stalls fails this test and does not hang the suite."""
    done = subprocess.run([sys.executable, "-c", GATE, HOSTILE_TEXT[name]], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert done.returncode == 0, done.stderr[-2000:]
    said, seconds = done.stdout.strip().rsplit("\n", 1)
    assert said.startswith(("refused The file states no length unit", "refused The file states its lengths in a unit of 0.001 mm")), said[:300]
    assert float(seconds.split()[1]) < GATE_SECONDS, seconds


def counted(units: int, own_measures: bool, long: bytes) -> bytes:
    """The text of a file that assigns `units` length units, each defined as so many of another statement made `long`: with
    `own_measures`, each unit is 25.4 of a millimetre by a measure of its own, and every measure counts one millimetre whose statement
    holds `long`; without, every unit counts one measure whose number is `long`."""
    numbers = [100 + 2 * k for k in range(units)]
    text = (b"ISO-10303-21;\nDATA;\n#1=(GLOBAL_UNIT_ASSIGNED_CONTEXT((" + b",".join(b"#%d" % n for n in numbers)
            + b")) REPRESENTATION_CONTEXT('',''));\n")
    if own_measures:
        text += b"".join(b"#%d=(CONVERSION_BASED_UNIT('INCH',#%d) LENGTH_UNIT() NAMED_UNIT(#5));\n#%d=LENGTH_MEASURE_WITH_UNIT(LENGTH_MEASURE(25.4),#3);\n"
                         % (n, n + 1, n + 1) for n in numbers)
        return text + b"#3=(LENGTH_UNIT() NAMED_UNIT(*) " + long + b" SI_UNIT(.MILLI.,.METRE.));\n"
    text += b"".join(b"#%d=(CONVERSION_BASED_UNIT('INCH',#2) LENGTH_UNIT() NAMED_UNIT(#5));\n" % n for n in numbers)
    return text + b"#2=LENGTH_MEASURE_WITH_UNIT(LENGTH_MEASURE(" + long + b"),#3,#4);\n#3=(LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT(.MILLI.,.METRE.));\n"


# Text that names one statement again and again, found after the review's fixes: a unit context opened and never closed was read to
# the end of its statement once for every opening, and a measure or a metric unit was read once for every unit that counts it. Each
# took the square of its length: 240 kB of openings 7.2 s, and 2,000 units counting one measure of a million digits 39 s, past the
# 30 s a read is allowed.
REREAD = {
    "a unit context opened 12,000 times and never closed": (
        lambda: b"ISO-10303-21;\nDATA;\n#1=(UNIT " + b"GLOBAL_UNIT_ASSIGNED_CONTEXT((" * 12_000 + b");\n", "refused The file states no length unit"),
    "1,000 units that count one measure of a million digits": (
        lambda: counted(1_000, False, b"1" * 1_000_000), "refused The file states a length unit that could not be read"),
    "8,000 inches whose measures count one millimetre of a million letters": (
        lambda: counted(8_000, True, b"X" * 1_000_000), "read (25.4, 'inches')"),
}


@pytest.mark.parametrize("name", list(REREAD))
def test_a_statement_named_again_and_again_is_read_once(tmp_path, name):
    """Each statement a unit counts is worked out once, however many units name it, and a context's list stops at the next
    parenthesis. Run as the test above: in a process of its own, stopped after a minute."""
    build, said = REREAD[name]
    path = tmp_path / "text.step"
    path.write_bytes(build())
    done = subprocess.run([sys.executable, "-c", GATE, f"open({str(path)!r}, 'rb').read()"], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert done.returncode == 0, done.stderr[-2000:]
    out, seconds = done.stdout.strip().rsplit("\n", 1)
    assert out.startswith(said), out[:300]
    assert float(seconds.split()[1]) < GATE_SECONDS, seconds


def test_a_name_that_holds_a_comments_start_hides_nothing_of_the_file():
    """`/*` inside a name is the name's own text; the unit stated after it is the file's."""
    data = (b"ISO-10303-21;\nDATA;\n#1 = PRODUCT('/*','',(#2));\n#3 = ( LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT(.CENTI.,.METRE.) );\n"
            b"#4 = ( GEOMETRIC_REPRESENTATION_CONTEXT(3) GLOBAL_UNIT_ASSIGNED_CONTEXT((#3)) REPRESENTATION_CONTEXT('*/','') );\n"
            b"/* a comment's own ' quote */ #5 = PRODUCT('it''s','',(#2));\nENDSEC;\nEND-ISO-10303-21;\n")
    assert stated_length_unit(data) == (10.0, "centimetres")


def kernel_not_asked(monkeypatch) -> None:
    import anisotropy_fea.plate_step as plate_step

    monkeypatch.setattr(plate_step, "_gmsh", lambda: pytest.fail("the kernel was asked to read a file its text gate should have refused"))


NOT_A_SIZE = "The file holds a number that cannot be a size: it is not a number, is infinite, or is larger than 1e12. Nothing was read from it"


@pytest.mark.parametrize("number", ["NAN", "nan", "-NAN", "INF", "-INF", "+Infinity", "1.#INF", "1.#QNAN", "-1.#IND", "1.E400", "-1.E400", "1.E309", "1" + "0" * 400 + ".",
                                    "1.E300", "2.E12", "-1.0000001E+12"])
def test_a_number_that_cannot_be_a_size_is_refused_before_the_kernel_sees_the_file(drawn, monkeypatch, number):
    """One coordinate of a 15 kB panel set to NAN or 1.E400 kept the kernel busy past the time allowed, or ended it with a signal: the
    file's numbers are checked in its text first."""
    step = drawn.write(panel)
    text = step.read_text(encoding="ascii")
    point = list(re.finditer(r"CARTESIAN_POINT\('',\(([^)]*)\)\)", text))[8]
    step.write_text(text[: point.start(1)] + f"{number},0.,0." + text[point.end(1):], encoding="ascii")
    kernel_not_asked(monkeypatch)
    assert refusal(step) == NOT_A_SIZE


def test_numbers_as_large_as_a_size_can_be_and_names_that_spell_a_bad_number_are_read(drawn):
    """1e12 itself is allowed (a million kilometres in millimetres), and a part named NAN, INF or 1.E400 is a name."""
    step = drawn.write(lambda occ: panel(occ, holes=()))
    text = step.read_text(encoding="ascii")
    product = re.search(r"PRODUCT\('[^']*',\s*'[^']*'", text)
    named = text.replace(product.group(0), "PRODUCT('NAN 1.E400 -INF','1.#QNAN'") + "/* NAN INF 1.E999 */\n"
    assert named != text
    step.write_text(named.replace("ENDSEC;\nEND-ISO", "#900900 = CARTESIAN_POINT('',(1.E12,-1.E+12,1000000000000.));\nENDSEC;\nEND-ISO"), encoding="ascii")
    assert read_plate_step(step) == PlateRead(100.0, 60.0, 2.0, None, "millimetres", AXES)


@needs_gmsh
def test_a_file_that_ends_inside_a_name_or_a_comment_is_refused_before_the_kernel_sees_it(drawn, monkeypatch):
    whole = drawn.write(panel).read_text(encoding="ascii")
    kernel_not_asked(monkeypatch)
    for cut in (whole + "#900900 = PRODUCT('a name left open\n", whole + "/* a comment left open\n"):
        path = drawn.folder / "open.step"
        path.write_text(cut, encoding="ascii")
        assert refusal(path) == "The file could not be read as a STEP file: it begins as one, and its shape could not be read"


# --- another file the upload names is never opened -------------------------------------------------------------------------------

def naming(text: str, other: str) -> str:
    """The file with its part given a document held in another file, `other`: the external reference of an assembly's STEP file."""
    (definition,) = re.finditer(r"#(\d+) = PRODUCT_DEFINITION\('([^']*)','([^']*)',(#\d+),(#\d+)\);", text)
    n, a, b, formation, context = definition.groups()
    text = text.replace(definition.group(0), f"#{n} = PRODUCT_DEFINITION_WITH_ASSOCIATED_DOCUMENTS('{a}','{b}',{formation},{context},(#800001));")
    extra = (f"#800001 = DOCUMENT_FILE('{other}','',$,#800002,'',$);\n#800002 = DOCUMENT_TYPE('');\n"
             f"#800003 = APPLIED_EXTERNAL_IDENTIFICATION_ASSIGNMENT('{other}',#800004,#800005,(#800001));\n"
             "#800004 = IDENTIFICATION_ROLE('external document id and location',$);\n#800005 = EXTERNAL_SOURCE(IDENTIFIER(''));\n"
             f"#800006 = APPLIED_DOCUMENT_REFERENCE(#800001,'',(#{n}));\n#800007 = OBJECT_ROLE('mandatory',$);\n#800008 = ROLE_ASSOCIATION(#800007,#800006);\n"
             "#800009 = DOCUMENT_REPRESENTATION_TYPE('digital',#800001);\n#800010 = PROPERTY_DEFINITION('external definition','',#800001);\n"
             "#800011 = PROPERTY_DEFINITION_REPRESENTATION(#800010,#800012);\n#800012 = REPRESENTATION('',(#800013),#800014);\n"
             "#800013 = DESCRIPTIVE_REPRESENTATION_ITEM('data format','STEP AP214');\n#800014 = REPRESENTATION_CONTEXT('','');\n")
    at = text.rindex("ENDSEC;")
    return text[:at] + extra + text[at:]


READ_ONE = """
import sys
from anisotropy_fea.plate_step import read_plate_step
print(read_plate_step(sys.argv[1]))
"""


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="a named pipe tells whether a file was opened, and this system has none")
def test_another_file_the_upload_names_is_not_opened(drawn):
    """An uploaded file may name another file as its part's document, by any path. The kernel followed that name and opened the file
    (seen with strace in the review of the first build). Here the name is a named pipe: whoever opens it to read lets this test open it
    to write, and nobody does, while the panel is read as ever."""
    pipe = drawn.folder / "elsewhere.step"
    os.mkfifo(pipe)
    step = drawn.write(lambda occ: panel(occ, holes=()))
    step.write_text(naming(step.read_text(encoding="ascii"), str(pipe)), encoding="ascii")
    reader = subprocess.Popen([sys.executable, "-c", READ_ONE, str(step)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
    opened = False
    try:
        started = time.monotonic()
        while reader.poll() is None and time.monotonic() - started < 60 and not opened:
            try:
                os.close(os.open(pipe, os.O_WRONLY | os.O_NONBLOCK))  # succeeds only while a reader holds the pipe open; closing it ends that read
                opened = True
            except OSError:
                time.sleep(0.01)
        out, err = reader.communicate(timeout=60)
    finally:
        if reader.poll() is None:
            reader.kill()
    assert not opened, "the reader opened the file the upload names"
    assert reader.returncode == 0 and "PlateRead(length=100.0, width=60.0, thickness=2.0, hole_diameter=None" in out, out + err[-2000:]


@needs_gmsh
def test_the_kernel_is_told_to_follow_no_name_to_another_file_and_is_left_as_it_was(drawn, monkeypatch):
    """`Geometry.OCCImportLabels` is what makes the kernel read a file's documents and the files they name: it is off while a file is
    read, and put back after."""
    import gmsh

    step = drawn.write(lambda occ: panel(occ, holes=()))
    seen = []
    gmsh.initialize()
    try:
        assert gmsh.option.getNumber("Geometry.OCCImportLabels") == 1, "the kernel's own default follows them"
        imported = gmsh.model.occ.importShapes
        monkeypatch.setattr(gmsh.model.occ, "importShapes", lambda *a, **k: (seen.append(gmsh.option.getNumber("Geometry.OCCImportLabels")), imported(*a, **k))[1])
        assert read_plate_step(step) == PlateRead(100.0, 60.0, 2.0, None, "millimetres", AXES)
        assert seen == [0]
        assert gmsh.option.getNumber("Geometry.OCCImportLabels") == 1
    finally:
        gmsh.finalize()


# --- refused, each with what was found -------------------------------------------------------------------------------------------

def fillet(occ):
    box = occ.addBox(0, 0, 0, 60, 100, 2)
    occ.synchronize()
    import gmsh

    upright = [tag for _, tag in gmsh.model.getEntities(1) if abs(gmsh.model.getBoundingBox(1, tag)[5] - gmsh.model.getBoundingBox(1, tag)[2]) > 1]
    occ.fillet([box], upright, [5.0])


def chamfer(occ):
    box = occ.addBox(0, 0, 0, 60, 100, 2)
    occ.synchronize()
    import gmsh

    top = next(tag for _, tag in gmsh.model.getEntities(2) if abs(gmsh.model.getBoundingBox(2, tag)[2] - 2) < 1e-6 and abs(gmsh.model.getBoundingBox(2, tag)[5] - 2) < 1e-6)
    edge = next(tag for _, tag in gmsh.model.getBoundary([(2, top)], oriented=False) if abs(gmsh.model.getBoundingBox(1, tag)[1] - gmsh.model.getBoundingBox(1, tag)[4]) < 1e-6)
    occ.chamfer([box], [edge], [top], [0.5])


def slot(occ):
    box = occ.addBox(0, 0, 0, 60, 100, 2)
    cut = occ.fuse([(3, occ.addCylinder(30, 45, -1, 0, 0, 4, 5))], [(3, occ.addCylinder(30, 55, -1, 0, 0, 4, 5)), (3, occ.addBox(25, 45, -1, 10, 10, 4))])[0]
    occ.cut([(3, box)], cut)


def curved_shell(occ):
    """A quarter of a tube, 2 thick: a curved panel."""
    outer = occ.addCylinder(0, 0, 0, 0, 0, 100, 50, angle=math.pi / 2)
    occ.cut([(3, outer)], [(3, occ.addCylinder(0, 0, -1, 0, 0, 102, 48, angle=math.pi / 2))])


def split_side(occ):
    """A rectangle whose bottom side is drawn as two edges in line, as a CAD program leaves one after a sketch point."""
    points = [occ.addPoint(x, y, 0) for x, y in ((0, 0), (25, 0), (60, 0), (60, 100), (0, 100))]
    loop = occ.addCurveLoop([occ.addLine(points[k], points[(k + 1) % 5]) for k in range(5)])
    occ.extrude([(2, occ.addPlaneSurface([loop]))], 0, 0, 2)


def halves(occ):
    """A hole whose wall is two half cylinders, as many CAD programs write a round hole."""
    box = occ.addBox(0, 0, 0, 60, 100, 2)
    first, second = (occ.addCylinder(30, 50, -1, 0, 0, 4, 5, angle=math.pi) for _ in range(2))
    occ.rotate([(3, second)], 30, 50, 0, 0, 0, 1, math.pi)
    occ.cut([(3, box)], [(3, first), (3, second)])


def parallelogram(occ):
    """A four-sided panel whose corners are not square."""
    points = [occ.addPoint(x, y, 0) for x, y in ((0, 0), (60, 0), (70, 100), (10, 100))]
    loop = occ.addCurveLoop([occ.addLine(points[k], points[(k + 1) % 4]) for k in range(4)])
    occ.extrude([(2, occ.addPlaneSurface([loop]))], 0, 0, 2)


REFUSED = {
    "rounded corners (a fillet)": (fillet, "The outline is not a rectangle: it has 4 straight edges and 4 round edges (rounded corners, or a curved side)"),
    "two holes": (lambda occ: panel(occ, holes=((20.0, 50.0, 10.0), (40.0, 50.0, 10.0))),
                  "The panel has 2 holes or cut-outs. A plate here has one round hole at its centre; several holes are not read yet"),
    "three holes, one at the centre": (lambda occ: panel(occ, holes=((30.0, 50.0, 10.0), (30.0, 20.0, 5.0), (30.0, 80.0, 5.0))), "The panel has 3 holes or cut-outs."),
    "an L-shape": (lambda occ: occ.cut([(3, occ.addBox(0, 0, 0, 60, 100, 2))], [(3, occ.addBox(30, 50, -1, 40, 60, 4))]),
                   "The outline is not a rectangle: it has 6 corners, and a rectangle has 4 (a notch, a step or a cut at an edge)"),
    "a notch at an edge": (lambda occ: occ.cut([(3, occ.addBox(0, 0, 0, 60, 100, 2))], [(3, occ.addBox(25, -1, -1, 10, 11, 4))]),
                           "The outline is not a rectangle: it has 8 corners, and a rectangle has 4"),
    "a parallelogram": (
        parallelogram,
        "The outline is not a rectangle: its four sides are 60 mm, 100.499 mm, 60 mm, 100.499 mm and its corners are not square"),
    "two solids": (lambda occ: (occ.addBox(0, 0, 0, 60, 100, 2), occ.addBox(100, 0, 0, 60, 100, 2)), "The file holds 2 solids, an assembly. One panel is read"),
    "a solid and a loose surface": (lambda occ: (occ.addBox(0, 0, 0, 60, 100, 2), occ.addRectangle(100, 0, 0, 60, 100)),
                                    "The file holds one solid and 1 surface that is no part of it."),
    "a surface with no thickness": (lambda occ: occ.addRectangle(0, 0, 0, 60, 100),
                                    "The file holds no solid: it holds 1 surface with no thickness. A panel is read as one solid with its thickness"),
    "a hole 0.5 mm off the centre": (lambda occ: panel(occ, holes=((30.0, 50.5, 10.0),)),
                                     "The hole is 0.5 mm off the panel's centre (0.5 mm along its 100 mm side and 0 mm along its 60 mm side). A plate here "
                                     "has its hole at the centre; a hole off the centre is not read yet"),
    "a hole off the centre both ways": (lambda occ: panel(occ, holes=((27.0, 54.0, 10.0),)),
                                        "The hole is 5 mm off the panel's centre (4 mm along its 100 mm side and 3 mm along its 60 mm side)."),
    "a curved shell": (curved_shell, "The solid is not flat: its largest face is curved, and a panel's largest faces are its two flat ones"),
    "a ball": (lambda occ: occ.addSphere(0, 0, 0, 10), "The solid is not flat: none of its 1 face is a plane"),
    "a round bar": (lambda occ: occ.addCylinder(0, 0, 0, 0, 0, 100, 5), "The solid is not flat: its largest face is curved"),
    "a disc": (lambda occ: occ.addCylinder(0, 0, 0, 0, 0, 2, 50), "The outline is not a rectangle: it has 1 round edge"),
    "a hole that does not go through": (lambda occ: occ.cut([(3, occ.addBox(0, 0, 0, 60, 100, 2))], [(3, occ.addCylinder(30, 50, 1, 0, 0, 4, 5))]),
                                        "The solid is not a flat panel of one thickness: it has flat faces at 3 heights (a step, a pocket or a hole that does not go through)"),
    "a slot": (slot, "The panel's cut-out is not a round hole: its edge has 2 straight edges and 2 round edges (a slot, a square or an oval)"),
    "a square cut-out": (lambda occ: occ.cut([(3, occ.addBox(0, 0, 0, 60, 100, 2))], [(3, occ.addBox(25, 45, -1, 10, 10, 4))]),
                         "The panel's cut-out is not a round hole: its edge has 4 straight edges"),
    "a countersunk hole": (lambda occ: occ.cut([(3, occ.addBox(0, 0, 0, 60, 100, 2))], [(3, occ.addCone(30, 50, -1, 0, 0, 4, 3, 7))]),
                           "The solid is not a flat panel of one thickness: it has 1 conical face (a countersunk hole?)"),
    "a step in thickness": (lambda occ: occ.fuse([(3, occ.addBox(0, 0, 0, 60, 100, 2))], [(3, occ.addBox(0, 0, 2, 60, 50, 1))]),
                            "The solid is not a flat panel of one thickness: it has flat faces at 3 heights"),
    "a chamfered edge": (chamfer, "The solid is not a flat panel of one thickness: 1 face slopes across its thickness (a chamfer or a taper)"),
}


@pytest.mark.parametrize("name", list(REFUSED))
@pytest.mark.parametrize("pose", ["as drawn", "turned"])
def test_what_is_not_one_flat_rectangle_with_at_most_one_hole_at_its_centre_is_refused_with_what_was_found(drawn, name, pose):
    build, said = REFUSED[name]

    def posed(occ):
        build(occ)
        if pose == "turned":
            turned(occ)

    found = refusal(drawn.write(posed))
    assert said in found, found


REAL = re.compile(r"(?<![#\w])-?\d+\.\d*(?:E[-+]?\d+)?")


def coarser(step: Path, significant: int | None = None, decimals: int | None = None, exponential: int | None = None) -> Path:
    """The file with every number of its data written with fewer digits, as a CAD program set to a coarse precision writes it: to so
    many `significant` digits, to so many `decimals`, or `exponential`: with an exponent and so many digits after the point (`%.4E`)."""
    head, data = step.read_text(encoding="ascii").split("DATA;", 1)

    def written(found: re.Match) -> str:
        value = float(found.group(0))
        if exponential is not None:
            return f"{value:.{exponential}E}"
        text = f"{value:.{decimals}f}" if decimals is not None else f"{value:.{significant}G}"
        if "E" in text:
            mantissa, exponent = text.split("E")
            return (mantissa if "." in mantissa else mantissa + ".") + "E" + exponent
        return text if "." in text else text + "."

    out = step.with_name(f"{step.stem}-coarser.step")
    out.write_text(head + "DATA;" + REAL.sub(written, data), encoding="ascii")
    return out


def turned_strip(occ) -> None:
    panel(occ, 250.0, 36.0, 2.5, ((18.0, 125.0, 6.0),))
    turned(occ)


TOO_COARSE = "The file's numbers are too coarse to read the panel: "


@pytest.mark.parametrize("digits", [{"significant": 8}, {"significant": 7}, {"decimals": 7}, {"decimals": 6}, {"decimals": 5}, {"decimals": 4}],
                         ids=lambda digits: " ".join(f"{count} {kind}" for kind, count in digits.items()))
def test_a_turned_panel_written_with_few_digits_is_refused_as_too_coarse_and_not_for_a_chamfer_it_does_not_have(drawn, digits):
    """A 250 by 36 by 2.5 panel turned in space and written with 8 significant digits or fewer was refused as "its corners do not all lie
    on its two faces" or as having "a chamfer or a taper". What is out is under a micrometre, the rounding of the file's own numbers."""
    said = refusal(coarser(drawn.write(turned_strip), **digits))
    assert said.startswith(TOO_COARSE) and said.endswith("by less than 0.001 mm. Save the file with more digits and read it again"), said
    assert not re.search(r"chamfer|taper|do not all lie|not a rectangle|not a flat panel", said), said


def test_a_turned_panel_written_with_ten_digits_is_read_and_a_coarse_file_states_its_micrometre_in_the_plates_unit(drawn):
    step = drawn.write(turned_strip)
    read = read_plate_step(coarser(step, significant=10))
    assert (read.length, read.width, read.thickness, read.hole_diameter) == pytest.approx((250.0, 36.0, 2.5, 6.0), abs=SIZE_MM)
    assert refusal(coarser(step, decimals=5), "in-psi").endswith("by less than 0.0000393701 in. Save the file with more digits and read it again")


def trapezoid(shorter: float):
    """A four-sided panel whose top side is `shorter` than its bottom side."""
    def build(occ):
        points = [occ.addPoint(x, y, 0) for x, y in ((0, 0), (60, 0), (60 - shorter, 100), (0, 100))]
        loop = occ.addCurveLoop([occ.addLine(points[k], points[(k + 1) % 4]) for k in range(4)])
        occ.extrude([(2, occ.addPlaneSurface([loop]))], 0, 0, 2)

    return build


def test_a_trapezoid_is_refused_by_how_far_its_sides_differ_and_one_a_hundredth_of_a_micrometre_out_as_too_coarse(drawn):
    """The first build said of a trapezoid 0.00001 mm out: "its four sides are 60 mm, 100 mm, 60 mm, 100 mm and its corners are not
    square", four sides that read as a rectangle's."""
    assert refusal(drawn.write(trapezoid(0.5))) == ("The outline is not a rectangle: its opposite sides differ by 0.5 mm (its four sides are 60 mm, "
                                                    "100.001 mm, 59.5 mm, 100 mm)")
    assert refusal(drawn.write(trapezoid(0.002))).startswith("The outline is not a rectangle: its opposite sides differ by 0.002 mm (its four sides are 60 mm, ")
    said = refusal(drawn.write(trapezoid(0.00001)))
    assert said == TOO_COARSE + "its opposite sides are not equal, by less than 0.001 mm. Save the file with more digits and read it again", said


def test_a_real_chamfer_a_real_taper_and_a_real_step_are_still_refused_as_what_they_are(drawn):
    """What is out by a micrometre or more is a shape, not rounding: a taper of 0.002 mm across the thickness is said as one."""
    def taper(occ):
        points = [occ.addPoint(x, 0, z) for x, z in ((0, 0), (60, 0), (59.998, 2), (0, 2))]
        loop = occ.addCurveLoop([occ.addLine(points[k], points[(k + 1) % 4]) for k in range(4)])
        occ.extrude([(2, occ.addPlaneSurface([loop]))], 0, 100, 0)

    assert "1 face slopes across its thickness (a chamfer or a taper)" in refusal(drawn.write(taper))
    assert "1 face slopes across its thickness (a chamfer or a taper)" in refusal(drawn.write(chamfer))
    step = drawn.write(lambda occ: occ.fuse([(3, occ.addBox(0, 0, 0, 60, 100, 2))], [(3, occ.addBox(0, 0, 2, 60, 50, 0.002))]))
    assert "it has flat faces at 3 heights" in refusal(step)


def pocket(occ):
    """A 0.5 mm deep pocket, 20 by 20, in the top face of a 36 by 250 by 2.5 panel."""
    occ.cut([(3, occ.addBox(0, 0, 0, 36.0, 250.0, 2.5))], [(3, occ.addBox(8.0, 115.0, 2.0, 20.0, 20.0, 1.0))])


def wider_at_one_end(occ):
    """A panel 36 wide at one end and 36.3 at the other, 250 long and 2.5 thick."""
    points = [occ.addPoint(*p) for p in ((0, 0, 0), (36.0, 0, 0), (36.15, 250.0, 0), (-0.15, 250.0, 0))]
    loop = occ.addCurveLoop([occ.addLine(points[k], points[(k + 1) % 4]) for k in range(4)])
    occ.extrude([(2, occ.addPlaneSurface([loop]))], 0, 0, 2.5)


@pytest.mark.parametrize("build, said", [
    (pocket, "The solid is not a flat panel of one thickness: it has flat faces at 3 heights (a step, a pocket or a hole that does not go through)"),
    (wider_at_one_end, "The outline is not a rectangle: its opposite sides differ by 0.3 mm (its four sides are 36 mm, 250 mm, 36.3 mm, 250 mm)"),
], ids=["a pocket 0.5 mm deep", "0.3 mm wider at one end"])
@pytest.mark.parametrize("decimals", [4, 3])
def test_a_pocket_or_a_taper_hundreds_of_times_what_the_rounding_can_make_is_refused_as_the_shape_alone(drawn, build, said, decimals):
    """The fourth review: a panel along the axes written to 0.001 mm with a pocket 0.5 mm deep, or 0.3 mm wider at one end, was refused as
    the shape "or the file's numbers are too coarse to tell", the rounding said to put it out by 0.88 mm: the rounding of its directions'
    place carried across the panel was laid on checks of places that no direction moves, and its directions, written 0.000 and 1.000, are
    exact. Each check has its own band: the outline and a face's height are out by the rounding of points, a few thousandths of a mm here."""
    assert refusal(coarser(drawn.write(build), decimals=decimals)) == said


def test_how_finely_a_file_is_written_takes_a_directions_axis_components_as_exact_and_a_number_with_an_exponent_by_its_own_place():
    """The fourth review. A direction's 0 or 1 (0.000, -1.000) is an axis's, not a rounded number, so it says nothing of how finely the
    file writes. A number written with an exponent is written to so many significant digits, not to a place: 2.5007E+02 is written to
    0.01, and a zero (0.0000E+00) is a zero whatever digits it shows; the finest place of such numbers was taken from their zeros, 0.0001."""
    from anisotropy_fea.plate_step import Written, _finest, _written

    points = b"#1 = CARTESIAN_POINT('',(0.000,250.000,2.500));"
    axes = b"#2 = DIRECTION('',(0.000,-1.000,0.000)); #3 = DIRECTION('',(-0.000,0.000,1.000));"
    assert _written(points + axes, 1.0) == Written(point_mm=0.001, direction=0.0)
    assert _written(points + axes + b"#4 = DIRECTION('',(-1.000,0.001,0.000));", 1.0) == Written(point_mm=0.001, direction=0.001)
    assert _finest([b"0.0000E+00,-2.5007E+02,2.5000E+00", b"0.0000E+00,0.0000E+00,0.0000E+00"]) == pytest.approx(0.01)
    assert _finest([b"1.2503E+02,1.8E+01,0.0000E+00"]) == pytest.approx(0.01)  # the most digits any shows, at the largest number's place
    assert _finest([b"7.0711E-01,7.0711E-01,0.0000E+00"]) == pytest.approx(1e-5)
    assert _finest([b"0.0000E+00,0.0000E+00"]) == 0.0
    assert _finest([b"250.066,36.,2.5"]) == pytest.approx(0.001)  # written without an exponent: the finest place any shows, as before


def test_a_centred_hole_in_a_file_written_with_an_exponent_is_said_to_be_off_the_centre_or_put_there_by_the_rounding(drawn):
    """The fourth review: a 36 by 250.066 panel with its 6 mm hole at the centre, written %.4E (five significant digits), was refused as
    "The hole is 0.005 mm off the panel's centre": its corners 250.066 along y are written 2.5007E+02, to 0.01 mm."""
    def centred(occ):
        occ.cut([(3, occ.addBox(0, 0, 0, 36.0, 250.066, 2.5))], [(3, occ.addCylinder(18.0, 125.033, -1, 0, 0, 4.5, 3.0))])

    step = drawn.write(centred)
    assert read_plate_step(step).hole_diameter == pytest.approx(6.0, abs=SIZE_MM)
    said = refusal(coarser(step, exponential=4))
    assert said.startswith("The hole is 0.005 mm off the panel's centre (") and said.endswith(EITHER_OFF.format(place="0.01 mm")), said


def test_the_shapes_the_first_slice_must_refuse_are_all_tried():
    """The founder's slice names them: rounded corners, slots and cut-outs, more than one hole, a hole off the centre, a hole that is
    not round or not through, an assembly, a shape that is not flat or not of one thickness."""
    for needed in ("rounded corners (a fillet)", "two holes", "an L-shape", "two solids", "a hole 0.5 mm off the centre", "a curved shell", "a slot",
                   "a hole that does not go through", "a step in thickness", "a square cut-out"):
        assert needed in REFUSED


def test_a_side_drawn_as_two_edges_in_line_is_one_side_and_a_hole_whose_wall_is_in_two_halves_is_one_hole(drawn):
    assert read_plate_step(drawn.write(split_side)) == PlateRead(100.0, 60.0, 2.0, None, "millimetres", AXES)
    assert read_plate_step(drawn.write(halves)) == PlateRead(100.0, 60.0, 2.0, 10.0, "millimetres", AXES)


@pytest.mark.parametrize("off_mm, read", [(0.0, True), (0.0004, True), (0.0009, True), (0.0011, False), (0.01, False)])
def test_a_hole_within_a_micrometre_of_the_centre_is_at_the_centre_and_one_further_off_is_refused_with_how_far(drawn, off_mm, read):
    step = drawn.write(lambda occ: panel(occ, holes=((30.0, 50.0 + off_mm, 10.0),)))
    assert CENTRE_TOLERANCE_MM == SMALLEST_MM == 0.001
    if read:
        assert read_plate_step(step).hole_diameter == 10.0
    else:
        assert f"The hole is {off_mm:g} mm off the panel's centre" in refusal(step)


def inch_strip(occ) -> None:
    """250 by 36 by 2.5 mm with a 6 mm hole at its centre, drawn in inches as the second review drew it: 9.84251968503937 in long."""
    panel(occ, 250.0 / 25.4, 36.0 / 25.4, 2.5 / 25.4, ((18.0 / 25.4, 125.0 / 25.4, 6.0 / 25.4),))


def test_a_hole_off_the_centre_by_the_rounding_of_a_coarse_file_is_refused_naming_the_rounding_and_not_as_a_hole_off_the_centre_alone(drawn):
    """The second review: the panel above stated in inches and written to four decimals, along the axes, was refused as "The hole is
    0.001796 mm off the panel's centre"; the rounding of its numbers puts a centred hole that far off. The third review: the file alone
    cannot tell that rounding from a hole that far off, so the refusal names both (no more than `Written.centre_mm`, the square root of 3
    times the place of the last digit its points are written to, past the centre's tolerance)."""
    step = restated(drawn.write(inch_strip), "inches")
    assert read_plate_step(step).hole_diameter == pytest.approx(6.0, abs=SIZE_MM), "written with all its digits, the hole is at the centre"
    said = refusal(coarser(step, decimals=4))
    assert said.startswith("The hole is 0.001796 mm off the panel's centre (") and said.endswith(EITHER_OFF.format(place="0.00254 mm")), said


EITHER_OFF = ("): either it is off the centre, which is not read yet, or the file's numbers, written to {place}, put a centred hole that far "
              "off. Save the file with more digits to tell, and read it again")


def test_a_hole_off_the_centre_by_what_the_files_numbers_cannot_tell_from_the_centre_names_both_causes(drawn):
    """The third review, (a) and (b). A panel 60 by 100.003 mm drawn with its hole at (30, 50), 0.0015 mm off its centre and written with
    all its digits, was refused as too coarse, and saving it with more digits cannot help: its numbers say only that the file may be
    written to 0.001 mm, and so the hole may be at the centre or off it. The panel in inches written to three decimals, its hole at the
    centre, was refused as "The hole is 0.017961 mm off the panel's centre": the rounding of numbers written to 0.0254 mm can put it there.
    Both name both. A hole whose own numbers are written to 0.0001 mm and are 0.0015 mm off is off the centre, and is said so."""
    def off(occ):
        occ.cut([(3, occ.addBox(0.0, 0.0, 0.0, 60.0, 100.003, 2.0))], [(3, occ.addCylinder(30.0, 50.0, -1.0, 0.0, 0.0, 4.0, 5.0))])

    said = refusal(drawn.write(off))
    assert said.startswith("The hole is 0.0015 mm off the panel's centre (") and said.endswith(EITHER_OFF.format(place="0.001 mm")), said
    inches = refusal(coarser(restated(drawn.write(inch_strip), "inches"), decimals=3))
    assert inches.startswith("The hole is 0.017961 mm off the panel's centre (") and inches.endswith(EITHER_OFF.format(place="0.0254 mm")), inches
    own = refusal(drawn.write(lambda occ: panel(occ, holes=((30.0, 50.0015, 10.0),))))
    assert own.startswith("The hole is 0.0015 mm off the panel's centre (") and own.endswith("A plate here has its hole at the centre; a hole off the centre is not read yet"), own


# How the rounding is named: an outline's sides are places, which the rounding of points puts out; a corner off the faces is a place
# against faces whose directions, rounded, carry across the panel (the fourth review: each check its own band).
POINTS_ROUNDED = r"the rounding of numbers written to 0\.00254 mm"
FACES_ROUNDED = r"the rounding of numbers written to 0\.00254 mm and of directions written to 0\.0001 over the panel's 25\d\.\d+ mm corner to corner"


@pytest.mark.parametrize("axis, angle, feature, out, rounded", [
    ((0.0, 0.0, 1.0), 0.3, "The outline is not a rectangle: its opposite sides differ by 0.003177 mm (its four sides are ", "0.003177 mm", POINTS_ROUNDED),
    ((1.0, 0.0, 0.0), 0.2, "The solid is not a flat panel of one thickness: its corners do not all lie on its two faces", None, FACES_ROUNDED),
], ids=["turned about z", "turned about x"])
def test_a_turned_panel_in_inches_written_to_four_decimals_is_refused_naming_the_shape_and_the_rounding_both(drawn, axis, angle, feature, out, rounded):
    """The third review, (c): out by more than a micrometre, these were refused as a shape they do not have; the rounding of numbers
    written to 0.0001 in (0.00254 mm), and for a corner against the faces of the directions written to 0.0001 over a panel 250 mm long,
    can put them out that far, so the refusal names both."""
    def build(occ):
        inch_strip(occ)
        turned(occ, angle, axis, (10.0 / 25.4, 20.0 / 25.4, 30.0 / 25.4))

    said = refusal(coarser(restated(drawn.write(build), "inches"), decimals=4))
    assert said.startswith(feature), said
    tail = re.search(r", or the file's numbers are too coarse to tell: it is out by ([\d.]+ mm), and " + rounded +
                     r" can put it out that far\. Save the file with more digits and read it again$", said)
    assert tail is not None and (out is None or tail.group(1) == out), said


@pytest.mark.parametrize("axis, angle", [((1.0, 2.0, 3.0), 0.7), ((0.0, 0.0, 1.0), 0.3), ((1.0, 0.0, 0.0), 0.2), ((3.0, -1.0, 2.0), 1.1)])
@pytest.mark.parametrize("decimals", [6, 5, 4])
def test_a_turned_panel_written_with_few_digits_is_never_refused_for_a_shape_alone(drawn, axis, angle, decimals):
    def build(occ):
        inch_strip(occ)
        turned(occ, angle, axis, (10.0 / 25.4, 20.0 / 25.4, 30.0 / 25.4))

    said = refusal(coarser(restated(drawn.write(build), "inches"), decimals=decimals))
    assert said.startswith(TOO_COARSE) or ", or the file's numbers are too coarse to tell: it is out by " in said, said


def test_a_refusal_states_its_sizes_in_the_units_of_the_plate_that_asked(drawn):
    step = drawn.write(lambda occ: panel(occ, length=254.0, width=127.0, holes=((63.5, 152.4, 12.7),)))
    said = refusal(step, "in-psi")
    assert "The hole is 1 in off the panel's centre (1 in along its 10 in side and 0 in along its 5 in side)" in said and " mm" not in said
    assert "The hole is 0.0254 m off the panel's centre" in refusal(step, "m-Pa")


@pytest.mark.parametrize("content, said", [
    (b"", "This is not a STEP file: a STEP file begins with ISO-10303-21;"),
    (b"*Heading\n*Node\n1, 0., 0., 0.\n", "This is not a STEP file"),
    (b"PK\x03\x04" + bytes(range(256)) * 4, "This is not a STEP file"),
    (b"solid plate\n facet normal 0 0 1\nendsolid plate\n", "This is not a STEP file"),
    (b"ISO-10303-21;\nHEADER;\nENDSEC;\nDATA;\nENDSEC;\nEND-ISO-10303-21;\n", "The file states no length unit"),
])
def test_a_file_that_is_no_step_file_is_refused_before_the_kernel_is_asked(tmp_path, monkeypatch, content, said):
    import anisotropy_fea.plate_step as plate_step

    monkeypatch.setattr(plate_step, "_gmsh", lambda: pytest.fail("the kernel was asked to read a file that is no STEP file"))
    path = tmp_path / "upload.step"
    path.write_bytes(content)
    assert said in refusal(path)


@needs_gmsh
def test_a_step_file_cut_short_or_with_no_shape_is_refused_in_plain_words_that_carry_none_of_the_kernels(drawn, tmp_path):
    whole = drawn.write(panel).read_text(encoding="ascii")
    unit = UNIT_LINE.search(whole)
    short = tmp_path / "short.step"
    short.write_text(whole[: unit.end() + 200], encoding="ascii")  # the unit is stated, and the file ends in the middle of a statement
    empty = tmp_path / "empty.step"
    empty.write_text(whole[: whole.index("DATA;")] + "DATA;\n" + whole[unit.start() - 300: unit.end() + 200].split("\n", 1)[1].rsplit("\n", 1)[0]
                     + "\nENDSEC;\nEND-ISO-10303-21;\n", encoding="ascii")
    for path in (short, empty):
        said = refusal(path)
        assert said.startswith(("The file could not be read as a STEP file", "The file holds no solid")), said
        assert not re.search(r"OCC|Open ?CASCADE|gmsh|Standard_|\.step|/tmp|\\\\|Traceback", said, re.IGNORECASE), said
        assert str(tmp_path) not in said


@needs_gmsh
def test_reading_a_file_leaves_the_kernel_as_it_was_for_the_next_shape(drawn, tmp_path):
    """The kernel keeps the unit it converts to for the whole process. A read asks for millimetres by name and puts the setting back,
    so a file read after another setting was used still comes in millimetres, and a shape written after a read is unchanged."""
    import gmsh

    step = drawn.write(lambda occ: panel(occ, holes=((30.0, 50.0, 10.0),)))
    gmsh.initialize()
    try:
        gmsh.option.setString("Geometry.OCCTargetUnit", "M")
        gmsh.model.add("other")
        gmsh.model.occ.importShapes(str(step))  # leaves the kernel converting to metres
        gmsh.model.remove()
        read = read_plate_step(step)
        assert (read.length, read.width, read.thickness, read.hole_diameter) == (100.0, 60.0, 2.0, 10.0)
        assert gmsh.option.getString("Geometry.OCCTargetUnit") == "M" and gmsh.isInitialized()
    finally:
        gmsh.finalize()
    model = model_of(plate_with_a_hole())
    build_coupon_shape(model.spec, tmp_path / "after.step")
    assert read_plate_step(tmp_path / "after.step").hole_diameter == pytest.approx(20.0, abs=SIZE_MM)


def test_without_gmsh_the_reader_says_so_and_refuses_nothing(tmp_path, monkeypatch):
    import anisotropy_fea.plate_step as plate_step

    def missing():
        raise ShapeError("Gmsh is not available; from fea/ run `uv sync --extra mesh`")

    monkeypatch.setattr(plate_step, "_gmsh", missing)
    path = tmp_path / "panel.step"
    path.write_bytes(b"ISO-10303-21;\nDATA;\n#1 = ( GEOMETRIC_REPRESENTATION_CONTEXT(3) GLOBAL_UNIT_ASSIGNED_CONTEXT((#2)) REPRESENTATION_CONTEXT('','') );\n"
                     b"#2 = ( LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT(.MILLI.,.METRE.) );\nENDSEC;\nEND-ISO-10303-21;\n")
    with pytest.raises(ShapeError) as raised:
        read_plate_step(path)
    assert not isinstance(raised.value, PlateStepRefused) and "Gmsh is not available" in str(raised.value)


# --- through the tool the API runs (fea/tools/studio_tool.py step) ---------------------------------------------------------------

PLATE_ROWS = json.loads((paths.ROOT / "tests" / "fixtures" / "studio-plate" / "values.json").read_text(encoding="utf-8"))
# a plate of plies as the workspace's model tree sends it: IM7/8552 [45/0/-45/90]s, held along its bottom edge and pulled at its top
LAMINATE_ROWS = {"form_version": PLATE_ROWS["form_version"], "input": "plate", "test": "plate", "length": 250, "width": 100, "library": "im7-8552",
                 "angles": [45, 0, -45, 90], "symmetric": "yes", "supports": [{"region": "Edge-Bottom", "dofs": [1, 2, 3]}],
                 "loads": [{"region": "Edge-Top", "dof": 2, "total": 1000}], "regions": []}


def run_step(folder: Path, step: Path, rows: dict, env: dict | None = None) -> tuple[subprocess.CompletedProcess, dict | None]:
    folder.mkdir(parents=True, exist_ok=True)
    values = folder / "values.json"
    values.write_text(json.dumps(rows), encoding="utf-8")
    out = folder / "out"
    done = subprocess.run([sys.executable, str(STUDIO), "--root", str(folder / "root"), "--every-test", "step", str(step), "--values", str(values), "--out", str(out)],
                          capture_output=True, text=True, encoding="utf-8", env=env)
    answer = json.loads((out / "step.json").read_text(encoding="utf-8")) if (out / "step.json").is_file() else None
    if answer is not None:
        assert sorted(p.name for p in out.iterdir()) == ["step.json"], "the tool writes its answer and nothing else"
    return done, answer


def test_the_tool_reads_a_panel_into_the_rows_a_plate_would_take_and_sets_the_layups_thickness_beside_the_files(drawn, tmp_path):
    step = drawn.write(lambda occ: panel(occ, length=300.0, width=150.0, thickness=2.5, holes=((75.0, 150.0, 6.35),)))
    done, answer = run_step(tmp_path / "run", step, LAMINATE_ROWS)
    assert done.returncode == 0 and done.stdout.startswith("read: "), done.stdout + done.stderr
    assert answer == {"state": "read", "units": "mm-MPa", "unit": "mm",
                      "found": {"length": "300", "width": "150", "thickness": "2.5", "hole_diameter": "6.35"},
                      "found_mm": {"length": 300.0, "width": 150.0, "thickness": 2.5, "hole_diameter": 6.35},
                      "file_unit": "millimetres", "length_from": "axes", "rows": {"length": "300", "width": "150", "hole_diameter": "6.35"},
                      "layup": {"thickness": "1.46304", "plies": 8, "difference": "1.03696", "file_is": "thicker"}, "then": None}


def test_the_tool_leaves_the_holes_row_blank_for_a_panel_with_no_hole_and_says_a_thinner_or_an_equal_thickness(drawn, tmp_path):
    thin = drawn.write(lambda occ: panel(occ, thickness=1.0, holes=()))
    _, answer = run_step(tmp_path / "thin", thin, {**LAMINATE_ROWS, "hole_diameter": 6})
    assert answer["rows"] == {"length": "100", "width": "60", "hole_diameter": ""} and answer["found"]["hole_diameter"] is None
    assert answer["layup"] == {"thickness": "1.46304", "plies": 8, "difference": "0.46304", "file_is": "thinner"}
    same = drawn.write(lambda occ: panel(occ, thickness=1.46304, holes=()))
    _, answer = run_step(tmp_path / "same", same, LAMINATE_ROWS)
    assert answer["layup"] == {"thickness": "1.46304", "plies": 8, "difference": "0", "file_is": "the same"}


@pytest.mark.parametrize("units, rows, layup", [
    ("in-psi", {"length": "12", "width": "5", "hole_diameter": "0.25"}, {"thickness": "0.0576", "plies": 8, "difference": "0.0674", "file_is": "thicker"}),
    ("m-Pa", {"length": "0.3048", "width": "0.127", "hole_diameter": "0.00635"}, {"thickness": "0.00146304", "plies": 8, "difference": "0.00171196", "file_is": "thicker"}),
])
def test_the_tool_states_a_panel_drawn_in_inches_in_the_plates_own_units(drawn, tmp_path, units, rows, layup):
    step = restated(drawn.write(lambda occ: panel(occ, length=12.0, width=5.0, thickness=0.125, holes=((2.5, 6.0, 0.25),))), "inches")
    plate = {**LAMINATE_ROWS, "units": units, "length": 10, "width": 4, "loads": [{"region": "Edge-Top", "dof": 2, "total": 100}]}
    if units == "in-psi":
        plate["ply_thickness"] = 0.0072
    _, answer = run_step(tmp_path / "run", step, plate)
    assert answer["state"] == "read" and answer["units"] == units and answer["file_unit"] == "inches", answer
    assert answer["rows"] == rows and answer["found"]["thickness"] == size_text(3.175, units) and answer["layup"] == layup
    assert answer["found_mm"] == {"length": 304.8, "width": 127.0, "thickness": 3.175, "hole_diameter": 6.35}


@pytest.mark.skipif(not hasattr(os, "mkfifo") or not hasattr(__import__("signal"), "SIGALRM"), reason="a named pipe and an alarm are POSIX's")
@needs_gmsh
def test_the_reader_ends_itself_at_its_own_limit_when_nothing_else_stops_it(tmp_path):
    """The second review: the API stops a read that outlasts its time, but a reader whose API died had no limit of its own and kept the
    file. Here the file is a named pipe nobody writes to, so reading it never ends: with `--limit-s` the reader ends itself."""
    import signal

    folder = tmp_path / "run"
    folder.mkdir()
    step = folder / "shape.step"
    os.mkfifo(step)
    values = folder / "values.json"
    values.write_text(json.dumps(LAMINATE_ROWS), encoding="utf-8")
    started = time.perf_counter()
    done = subprocess.run([sys.executable, str(STUDIO), "--root", str(folder / "root"), "--every-test", "step", str(step), "--values", str(values),
                           "--out", str(folder / "out"), "--limit-s", "2"], capture_output=True, text=True, encoding="utf-8", timeout=90)
    assert done.returncode == -signal.SIGALRM, (done.returncode, done.stderr[-500:])
    assert time.perf_counter() - started < 60
    assert not (folder / "out" / "step.json").exists()


@pytest.mark.skipif(os.name != "posix", reason="the limits are the system's, on POSIX")
def test_the_readers_own_limit_is_its_time_and_its_processor_time_and_it_writes_no_core_file(tmp_path):
    """`hold_to` as the reader sets it: an alarm after the seconds given, the same seconds of processor time and five more before the
    system kills it outright, and no core file of it; nothing at all without a limit."""
    import signal

    script = (f"import importlib.util, resource, sys, time\n"
              f"spec = importlib.util.spec_from_file_location('studio_tool', {str(STUDIO)!r})\n"
              f"tool = importlib.util.module_from_spec(spec); spec.loader.exec_module(tool)\n"
              f"before = resource.getrlimit(resource.RLIMIT_CPU)\n"
              f"tool.hold_to(None); tool.hold_to(0)\n"
              f"assert resource.getrlimit(resource.RLIMIT_CPU) == before, 'no limit, nothing set'\n"
              f"tool.hold_to(2.5)\n"
              f"print(resource.getrlimit(resource.RLIMIT_CPU), resource.getrlimit(resource.RLIMIT_CORE), flush=True)\n"
              f"time.sleep(60)\n")
    started = time.perf_counter()
    done = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, encoding="utf-8", timeout=90, cwd=tmp_path)
    assert done.returncode == -signal.SIGALRM, (done.returncode, done.stderr[-500:])
    assert time.perf_counter() - started < 60
    assert done.stdout.split("\n")[0] == "(3, 8) (0, 0)", done.stdout
    assert not list(tmp_path.iterdir()), "no core file"


def test_the_tool_reads_a_panel_before_the_plate_has_a_size_a_support_or_a_load(drawn, tmp_path):
    """A plate just started states its material and layup and nothing else: the file is what gives it its size."""
    step = drawn.write(lambda occ: panel(occ, holes=((30.0, 50.0, 10.0),)))
    fresh = {key: value for key, value in LAMINATE_ROWS.items() if key not in ("length", "width")} | {"supports": [], "loads": []}
    _, answer = run_step(tmp_path / "run", step, fresh)
    assert answer["state"] == "read" and answer["rows"] == {"length": "100", "width": "60", "hole_diameter": "10"}
    assert answer["layup"]["thickness"] == "1.46304"
    _, bare = run_step(tmp_path / "bare", step, {"form_version": PLATE_ROWS["form_version"], "input": "plate", "test": "plate"})
    assert bare["state"] == "read" and bare["layup"] is None, "with no material or layup yet there is no thickness to set beside the file's"


def test_the_layups_thickness_is_still_said_when_a_box_of_the_plate_would_lie_outside_the_new_size(drawn, tmp_path):
    step = drawn.write(lambda occ: panel(occ, holes=()))
    assert any(region["x1"] > 60 for region in PLATE_ROWS["regions"]), "the public plate has a box past x = 60"
    _, answer = run_step(tmp_path / "run", step, PLATE_ROWS)
    assert answer["state"] == "read" and answer["layup"] == {"thickness": "1", "plies": 1, "difference": "1", "file_is": "thicker"}


def test_sizes_the_plates_own_check_does_not_accept_are_refused_in_the_checks_own_words(drawn, tmp_path):
    """No limit is invented for a file: the plate as it would stand is judged by the setup check, and what stops it at a size row is why."""
    _, answer = run_step(tmp_path / "run", drawn.write(lambda occ: panel(occ, holes=())), {**LAMINATE_ROWS, "tab_length": 60})
    assert answer["state"] == "refused", answer
    assert answer["problem"] == "The file holds a flat panel of 100 by 60 mm, and this plate's own check does not accept those sizes"
    assert "the two tabs, 120 mm, must be shorter than the length, 100 mm" in answer["check"]["message"] and answer["check"]["state"] == "fail"
    assert "Length (mm)" in answer["check"]["rows"]


def test_what_the_check_would_then_stop_at_on_another_row_is_told_with_the_sizes_and_refuses_nothing(drawn, tmp_path):
    """A hole of 40 in a width of 60 is a size a plate's rows take; the nodes around it are another row's to change, and the answer says so."""
    _, answer = run_step(tmp_path / "run", drawn.write(lambda occ: panel(occ, holes=((30.0, 50.0, 40.0),))), LAMINATE_ROWS)
    assert answer["state"] == "read" and answer["rows"] == {"length": "100", "width": "60", "hole_diameter": "40"}
    assert "keep the inner square inside the width" in answer["then"]["message"] and answer["then"]["rows"] == ["Nodes around the hole"]
    _, plain = run_step(tmp_path / "plain", drawn.write(lambda occ: panel(occ, holes=((30.0, 50.0, 10.0),))), LAMINATE_ROWS)
    assert plain["state"] == "read" and plain["then"] is None


def test_the_tool_answers_a_refused_file_with_what_it_holds_and_exits_as_ever(drawn, tmp_path):
    step = drawn.write(lambda occ: panel(occ, holes=((30.0, 50.5, 10.0),)))
    done, answer = run_step(tmp_path / "run", step, {**LAMINATE_ROWS, "units": "in-psi", "length": 10, "width": 4, "ply_thickness": 0.0072})
    assert done.returncode == 0 and set(answer) == {"state", "problem"} and answer["state"] == "refused"
    assert answer["problem"].startswith("The hole is 0.019685 in off the panel's centre (0.019685 in along its 3.93701 in side and 0 in along its 2.3622 in side)") and str(tmp_path) not in json.dumps(answer)


def test_the_tool_reads_a_panel_into_a_plate_only(drawn, tmp_path):
    step = drawn.write(lambda occ: panel(occ, holes=()))
    done, answer = run_step(tmp_path / "run", step, {"form_version": PLATE_ROWS["form_version"], "test": "unnotched tension", "length": 250, "width": 25})
    assert done.returncode == 0 and answer == {"state": "blocked", "problem": "a flat panel is read into a plate, and this model is a unnotched tension"}


def test_the_tool_says_gmsh_is_not_installed_and_reads_nothing(tmp_path):
    hidden = tmp_path / "hidden"
    hidden.mkdir()
    (hidden / "gmsh.py").write_text("raise ImportError('hidden for this test')\n", encoding="utf-8")
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(hidden), *([os.environ["PYTHONPATH"]] if os.environ.get("PYTHONPATH") else [])])}
    step = tmp_path / "panel.step"
    step.write_bytes(b"ISO-10303-21;\n")
    done, answer = run_step(tmp_path / "run", step, LAMINATE_ROWS, env=env)
    assert done.returncode == 0 and answer["state"] == "unavailable" and "uv sync --extra mesh" in answer["problem"], done.stdout + done.stderr


def test_the_warm_worker_is_never_asked_to_read_a_step_file():
    """A file from outside is parsed in a process of its own, which ends with it: `serve`, which answers many people one after
    another, has no request that reads one."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("studio_tool_read", STUDIO)
    text = STUDIO.read_text(encoding="utf-8")
    serve = text[text.index("def serve("): text.index("def request_root(")]
    assert "step_read" not in serve and "plate_step" not in serve and spec is not None


@needs_gmsh
def test_the_round_trip_through_the_tool_from_the_rows_the_workspace_sends(tmp_path):
    """The tool writes a plate's STEP file from the workspace's rows (ADR-0146) and reads it back into the same rows."""
    rows = copy.deepcopy(LAMINATE_ROWS) | {"length": 237.3, "width": 91.7, "hole_diameter": 6.35}
    (tmp_path / "values.json").write_text(json.dumps(rows), encoding="utf-8")
    out = tmp_path / "model"
    wrote = subprocess.run([sys.executable, str(STUDIO), "--root", str(tmp_path / "root"), "--every-test", "model", str(tmp_path / "values.json"),
                            "--program", "step", "--out", str(out)], capture_output=True, text=True, encoding="utf-8")
    head = json.loads((out / "model.json").read_text(encoding="utf-8"))
    assert head["state"] == "written", wrote.stdout + wrote.stderr
    _, answer = run_step(tmp_path / "read", out / head["name"], {**rows, "length": 100, "width": 50, "hole_diameter": 10})
    assert answer["rows"] == {"length": "237.3", "width": "91.7", "hole_diameter": "6.35"} and answer["length_from"] == "axes"
    assert answer["layup"] == {"thickness": "1.46304", "plies": 8, "difference": "0", "file_is": "the same"} and answer["found"]["thickness"] == "1.46304"
