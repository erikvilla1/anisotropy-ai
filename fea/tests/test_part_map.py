"""Any part read from a STEP file into a part map (ADR-0167).

Every part of the test library (`part_library.py`) is drawn with Gmsh's OpenCASCADE, written as a STEP file as a CAD program hands
one over, read back, and held to the facts it was drawn with: its bodies, its walls (thickness, flat or curved, holes, size, area), how
its walls join, which bodies touch, what is a block and what was not read, and its volume. Surface models (amendment 1) are held to
their walls drawn at the mid-surface, the names the file gives them and the seams where they meet; the product's own wing to the skins,
spars and ribs its description gives. Then the file's own checks: a unit the file states, files that are not STEP files, state no
unit, hold a number that cannot be a size or hold neither a solid nor a surface, names never read from a file that names another
document, and the studio tool's command. Every test that reads a shape skips with a reason when Gmsh is not installed
(`uv sync --extra mesh`).
"""

from __future__ import annotations

import json
import math
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest
from part_library import (
    AREA_SHARE,
    LIBRARY,
    SIZE_MM,
    WING_RIBS,
    WING_SPAN_MM,
    Part,
    frame_plate,
    j_strip,
    named,
    plate_two_holes,
    product_wing,
    skin_panel_surface,
    stiffened_skin_surfaces,
    tube,
    tube_surface,
)
from test_plate_step import Drawn, naming, restated

from anisotropy_fea.mesher import gmsh_available
from anisotropy_fea.part_map import DRAWING_DIGITS, DRAWING_MOST_TRIANGLES, SCHEMA, SLENDER, PartMapRefused, _drawn_sides, _names_safe, read_part, read_part_map
from anisotropy_fea.plate_step import _plain

STUDIO = Path(__file__).parents[1] / "tools" / "studio_tool.py"
needs_gmsh = pytest.mark.skipif(gmsh_available() is None,
                                reason="Gmsh is not available: from fea/ run `uv sync --extra mesh` (on Linux also apt install libglu1-mesa)")


@pytest.fixture
def drawn(tmp_path) -> Drawn:
    if gmsh_available() is None:
        pytest.skip("Gmsh is not available")
    return Drawn(tmp_path)


def thickness_of(wall: dict) -> float | tuple[float, float] | None:
    if wall["drawn_as"] == "mid-surface":
        return None
    return wall["thickness_mm"] if wall["constant_thickness"] else tuple(wall["thickness_range_mm"])


def matches(fact, wall: dict) -> bool:
    """Whether a wall of the map is the wall the fact describes: its body, name, thickness, shape and round holes."""
    if wall["body"] != fact.body or wall["shape"]["is"] != fact.shape or (fact.name is not None and wall["name"] != fact.name):
        return False
    if fact.role is not None and wall["role"]["is"] != fact.role:
        return False
    if fact.thickness is None:
        if wall["drawn_as"] != "mid-surface" or wall["thickness_mm"] is not None:
            return False
    elif wall["drawn_as"] != "solid":
        return False
    elif isinstance(fact.thickness, tuple):
        low, high = fact.thickness
        if wall["constant_thickness"] or not low - SIZE_MM <= wall["thickness_range_mm"][0] <= wall["thickness_range_mm"][1] <= high + SIZE_MM:
            return False
    elif not wall["constant_thickness"] or abs(wall["thickness_mm"] - fact.thickness) > SIZE_MM:
        return False
    holes = sorted(hole["diameter_mm"] for hole in wall["holes"] if hole["is"] == "round")
    return len(holes) == len(fact.holes) and all(abs(a - b) <= SIZE_MM for a, b in zip(holes, sorted(fact.holes), strict=True))


@needs_gmsh
@pytest.mark.parametrize("part", LIBRARY, ids=[part.name for part in LIBRARY])
def test_every_part_of_the_library_reads_to_the_facts_it_was_drawn_with(drawn, part: Part):
    mapped = read_part_map(written(drawn, part))
    facts = part.facts
    assert mapped["schema"] == SCHEMA and mapped["file_unit"] == "millimetres" and mapped["names_read"] is True
    assert mapped["name"] == facts.name
    assert mapped["kind"]["is"] == facts.kind, mapped["kind"]
    assert mapped["kind"]["says"] and mapped["kind"]["why"] and mapped["kind"]["open"]  # what it is, why, and what to ask
    assert all(wall["role"]["name_agrees"] is not False for wall in mapped["walls"])
    for wall in mapped["walls"]:  # the way each wall runs lies in it: square to a flat wall's normal
        assert math.isclose(sum(v * v for v in wall["along"]), 1.0, abs_tol=1e-6)
        if wall["normal"] is not None:
            assert abs(sum(a * n for a, n in zip(wall["along"], wall["normal"], strict=True))) < 1e-6
    assert mapped["axes"][0]["size_mm"] >= mapped["axes"][1]["size_mm"] >= mapped["axes"][2]["size_mm"]
    assert len(mapped["bodies"]) == facts.bodies
    walls = list(mapped["walls"])
    assert len(walls) == len(facts.walls), [(w["id"], thickness_of(w), w["shape"]) for w in walls]
    for fact in facts.walls:  # each fact claims one wall of the map, so two walls alike are claimed by two facts
        found = next((wall for wall in walls if matches(fact, wall)), None)
        assert found is not None, (fact, [(w["id"], w["body"], thickness_of(w), w["shape"], w["holes"]) for w in walls])
        walls.remove(found)
        if fact.area is not None:
            assert found["area_mm2"] == pytest.approx(fact.area, rel=AREA_SHARE)
        if fact.size is not None:
            assert found["size_mm"] == pytest.approx(list(fact.size), abs=SIZE_MM)
    solid_joins = [join for join in mapped["wall_joins"] if "length_mm" not in join]
    assert sorted((join["is"], join["angle_degrees"]) for join in solid_joins) == sorted(facts.joins)
    if part.make is None:  # the product's wing is held to its seams by a test of its own
        seams = sorted((j["is"], j["angle_degrees"], j["length_mm"], j["stitched"]) for j in mapped["wall_joins"] if "length_mm" in j)
        assert seams == pytest.approx(sorted(facts.seams), abs=SIZE_MM)
    assert len(mapped["body_joins"]) == facts.body_joins
    assert sum(body["is"] == "block" for body in mapped["bodies"]) == facts.blocks
    assert sum(len(body["faces_not_read"]) for body in mapped["bodies"]) == facts.faces_not_read
    if facts.volume is not None:
        assert sum(body["volume_mm3"] or 0.0 for body in mapped["bodies"]) == pytest.approx(facts.volume, rel=1e-6)
    json.dumps(mapped, allow_nan=False)  # the map goes out as JSON as it is


def written(drawn, part: Part) -> Path:
    """The part's STEP file: drawn, or written by the product's own exporter, then named or made surfaces as the part says."""
    if part.make is not None:
        path = drawn.folder / f"{part.name}.step"
        part.make(path)
    else:
        path = drawn.write(part.draw, f"{part.name}.step")
    if part.written is not None:
        part.written(path)
    return path


@needs_gmsh
def test_a_strip_bent_into_a_j_is_three_walls_of_its_thickness_not_one_plate_as_thick_as_it_is_wide(drawn):
    """Thinnest first: the J's outline faces face each other across its 40 mm width, and would be a flat plate 40 mm thick cut to a J
    if they were taken first. They are the strip's edges instead, and the strip is a flat, a bend and a flat, 3 mm thick, joined
    smoothly, the bend of the J's own radius at its outer side."""
    mapped = read_part_map(drawn.write(j_strip))
    walls = mapped["walls"]
    assert [wall["thickness_mm"] for wall in walls] == [3.0, 3.0, 3.0]
    bend = next(wall for wall in walls if wall["shape"]["is"] == "curved one way")
    assert bend["shape"]["radius_mm"] == [43.0, 43.0] and bend["side_a"]["is"] == "outer" and bend["normal"] is None
    assert sorted(bend["joins"]) == sorted(w["id"] for w in walls if w is not bend)
    assert all(join["is"] == "smooth" for join in mapped["wall_joins"])
    outline = {edge["face"] for wall in walls for edge in wall["edges"]}
    assert len(outline) == 4  # the J's two outline faces and its two ends


@needs_gmsh
def test_a_flat_walls_side_a_faces_up_and_its_edges_and_holes_are_listed_with_their_sizes(drawn):
    mapped = read_part_map(drawn.write(plate_two_holes))
    (wall,) = mapped["walls"]
    assert wall["normal"] == [0.0, 0.0, 1.0] and wall["side_a"]["is"] == "upward"
    left = 200 * 80 - math.pi * (25 + 64)  # the centre is the area's: the larger hole, on the right, moves it left
    assert wall["centre_mm"] == pytest.approx([(200 * 80 * 100 - math.pi * 25 * 50 - math.pi * 64 * 150) / left, 40.0, 1.5], abs=1e-6)
    assert sorted(edge["length_mm"] for edge in wall["edges"]) == pytest.approx([80.0, 80.0, 200.0, 200.0], abs=SIZE_MM)
    holes = sorted(wall["holes"], key=lambda hole: hole["diameter_mm"])
    assert [hole["centre_mm"][:2] for hole in holes] == [pytest.approx([50.0, 40.0], abs=1e-6), pytest.approx([150.0, 40.0], abs=1e-6)]
    assert all(set(hole["faces"]).isdisjoint(edge["face"] for edge in wall["edges"]) for hole in holes)


@needs_gmsh
def test_a_part_in_inches_reads_in_millimetres_and_names_the_unit_its_file_states(drawn):
    def small(occ):
        box = occ.addBox(0, 0, 0, 8, 3, 0.125)
        occ.cut([(3, box)], [(3, occ.addCylinder(4, 1.5, -1, 0, 0, 3, 0.125))])

    mapped = read_part_map(restated(drawn.write(small), "inches"))
    (wall,) = mapped["walls"]
    assert mapped["file_unit"] == "inches" and mapped["unit_checked"] is True
    assert wall["thickness_mm"] == pytest.approx(3.175, abs=SIZE_MM) and wall["size_mm"] == pytest.approx([203.2, 76.2], abs=SIZE_MM)
    assert wall["holes"][0]["diameter_mm"] == pytest.approx(6.35, abs=SIZE_MM)


@needs_gmsh
def test_a_piece_thicker_than_a_fifth_of_its_width_is_a_block_not_a_wall(drawn):
    mapped = read_part_map(drawn.write(lambda occ: occ.addBox(0, 0, 0, 100, 40, 40 / SLENDER + 0.5)))
    assert mapped["walls"] == [] and mapped["bodies"][0]["is"] == "block"
    mapped = read_part_map(drawn.write(lambda occ: occ.addBox(0, 0, 0, 100, 40, 40 / SLENDER - 0.5)))
    assert len(mapped["walls"]) == 1 and mapped["bodies"][0]["is"] == "walls"


@needs_gmsh
def test_a_tube_is_one_wall_curved_one_way_with_its_two_ends_for_edges(drawn):
    mapped = read_part_map(drawn.write(tube))
    (wall,) = mapped["walls"]
    assert wall["shape"] == {"is": "curved one way", "radius_mm": [20.0, 20.0]} and len(wall["edges"]) == 2
    assert wall["holes"] == [] and wall["joins"] == []


@needs_gmsh
def test_a_plate_drilled_with_64_holes_reads_in_seconds(drawn):
    step = drawn.write(frame_plate)
    started = time.perf_counter()
    mapped = read_part_map(step)
    assert time.perf_counter() - started < 30
    assert len(mapped["walls"][0]["holes"]) == 64


# --- surface models (amendment 1) --------------------------------------------------------------------------------------------------

def side_a_direction(step: Path, wall: dict) -> list[float]:
    """The way side A faces at the middle of a surface wall's face, from the kernel: its normal, turned when side A lies against it."""
    import gmsh

    gmsh.initialize()
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.option.setNumber("Geometry.OCCImportLabels", 0)
        gmsh.model.occ.importShapes(str(step))
        gmsh.model.occ.synchronize()
        (face,) = wall["side_a"]["faces"]
        _, uv = gmsh.model.getClosestPoint(2, face, wall["centre_mm"])
        normal = [float(v) for v in gmsh.model.getNormal(face, list(uv))]
    finally:
        gmsh.finalize()
    return normal if wall["side_a"]["along_normal"] else [-v for v in normal]


@needs_gmsh
def test_the_products_own_wing_reads_back_as_its_skins_spars_and_ribs_joined_where_they_meet(drawn):
    """The wing the product exports (skins, spar webs and ribs at their mid-surfaces, named, touching but not stitched) is read as
    the wing its description gives: the ribs at their stations, the skins meeting smoothly at the nose and folding back at the trailing
    edge, the spar webs standing on both skins along the span and passing through the inner ribs, the root and tip ribs closing the
    skins' ends. The skins' side A is outside the wing, where a skin's plies are counted from."""
    step = drawn.folder / "wing.step"
    product_wing(step)
    mapped = read_part_map(step)
    walls = {wall["name"]: wall for wall in mapped["walls"]}
    ribs = [f"Rib {k + 1}" for k in range(len(WING_RIBS))]
    assert list(walls) == ["Upper skin", "Lower skin", "Front spar", "Rear spar", *ribs]
    assert all(wall["drawn_as"] == "mid-surface" and wall["thickness_mm"] is None for wall in walls.values())
    assert [walls[rib]["centre_mm"][1] for rib in ribs] == pytest.approx([1000 * y for y in WING_RIBS], abs=SIZE_MM)
    ident = {name: wall["id"] for name, wall in walls.items()}

    def seams(one: str, two: str) -> list[tuple[str, str | None]]:
        pair = sorted((ident[one], ident[two]), key=lambda w: int(w[1:]))
        return sorted((j["is"], j["stem"]) for j in mapped["wall_joins"] if [j["wall"], j["with"]] == pair)

    skins = [j for j in mapped["wall_joins"] if {j["wall"], j["with"]} == {ident["Upper skin"], ident["Lower skin"]}]
    nose, tail = sorted(skins, key=lambda j: j["angle_degrees"])
    assert nose["is"] == "smooth" and tail["is"] == "corner" and tail["angle_degrees"] > 90  # the trailing edge folds back
    assert nose["length_mm"] == pytest.approx(WING_SPAN_MM, abs=SIZE_MM) and tail["length_mm"] == pytest.approx(WING_SPAN_MM, abs=SIZE_MM)
    for spar in ("Front spar", "Rear spar"):
        for skin in ("Upper skin", "Lower skin"):
            assert seams(spar, skin) == [("tee", ident[spar])]
        assert seams(spar, ribs[0]) == seams(spar, ribs[-1]) == [("tee", ident[spar])]  # its ends on the root and tip ribs
        assert all(seams(spar, rib) == [("crossing", None)] for rib in ribs[1:-1])
        spanwise = [j for j in mapped["wall_joins"] if j["stem"] == ident[spar] and j["length_mm"] > 1000]
        assert [j["length_mm"] for j in spanwise] == pytest.approx([WING_SPAN_MM] * 2, abs=SIZE_MM)
    for skin in ("Upper skin", "Lower skin"):
        assert seams(skin, ribs[0]) == seams(skin, ribs[-1]) == [("corner", None)]
        assert all(seams(skin, rib) == [("tee", ident[rib])] for rib in ribs[1:-1])
    assert not any(j["stitched"] for j in mapped["wall_joins"])
    root = walls[ribs[0]]
    assert sorted(w for edge in root["edges"] for w in edge["meets"]) == sorted([ident["Upper skin"], ident["Lower skin"]])
    assert walls["Upper skin"]["side_a"]["is"] == walls["Lower skin"]["side_a"]["is"] == "outer"
    assert side_a_direction(step, walls["Upper skin"])[2] > 0.9 and side_a_direction(step, walls["Lower skin"])[2] < -0.9
    assert mapped["unit_checked"] is False  # an assembly of parts: placed, not compared corner to corner
    kind = mapped["kind"]  # read as a wing from its shape, the names agreeing; which end is the root the shape cannot say
    assert kind["is"] == "wing" and kind["span_mm"] == pytest.approx(WING_SPAN_MM, abs=SIZE_MM) and kind["span_axis"] == [0.0, 1.0, 0.0]
    assert kind["says"].startswith("a wing 2000 mm long along y: 2 skins meeting at a rounded edge and a sharp edge")
    assert kind["says"].endswith("2 spars along the span and 5 ribs across it")
    assert any("root" in line and '"Rib 1"' in line and f'"Rib {len(WING_RIBS)}"' in line for line in kind["open"])
    assert [walls[name]["role"]["is"] for name in walls] == ["skin", "skin", "spar", "spar", *["rib"] * len(WING_RIBS)]
    assert all(wall["role"]["name_agrees"] is True for wall in walls.values())


@needs_gmsh
def test_a_name_that_disagrees_with_the_shape_is_kept_and_asked_about_not_obeyed(drawn):
    """The shape decides what a wall does; a name that says otherwise is flagged and becomes a question, never the answer."""
    step = drawn.write(stiffened_skin_surfaces)
    named("Stiffener", "Skin", whole="Panel")(step)  # the names swapped
    mapped = read_part_map(step)
    roles = {wall["name"]: wall["role"] for wall in mapped["walls"]}
    assert roles["Stiffener"]["is"] == "skin" and roles["Stiffener"]["name_agrees"] is False
    assert roles["Skin"]["is"] == "stiffener" and roles["Skin"]["name_agrees"] is False
    assert mapped["kind"]["is"] == "stiffened panel"
    assert sum('is named "' in line for line in mapped["kind"]["open"]) == 2


@needs_gmsh
def test_walls_no_rule_fits_are_described_as_walls_and_the_part_is_asked_about(drawn):
    """Two surfaces passing through each other, an X: no known kind, so the map counts what it found and asks what the part is."""
    def crossed(occ):
        occ.addRectangle(0, 0, 0, 100, 60)
        occ.rotate([(2, occ.addRectangle(0, 0, 0, 100, 60))], 0, 30, 0, 1, 0, 0, math.pi / 2)  # across the first, through its middle

    mapped = read_part_map(drawn.write(crossed))
    assert [join["is"] for join in mapped["wall_joins"]] == ["crossing"]
    assert mapped["kind"]["is"] == "walls" and mapped["kind"]["says"] == "2 walls joined by 1 crossing"
    assert [wall["role"]["is"] for wall in mapped["walls"]] == ["wall", "wall"]
    assert mapped["kind"]["open"] == ["what is this part, and what does it carry?"]


def _section(occ, *segments, length=400.0):
    """Flat surfaces along x, one a segment [(y, z), (y, z)] of a section, as a surface model draws a beam: each its own surface."""
    for (y0, z0), (y1, z1) in segments:
        corners = [occ.addPoint(0, y0, z0), occ.addPoint(0, y1, z1), occ.addPoint(length, y1, z1), occ.addPoint(length, y0, z0)]
        occ.addPlaneSurface([occ.addCurveLoop([occ.addLine(corners[k], corners[(k + 1) % 4]) for k in range(4)])])


@needs_gmsh
def test_a_web_between_two_flanges_is_an_i_beam_whole_or_drawn_in_two_pieces_at_the_web(drawn):
    """ADR-0167 amendment 10: a web standing between two flanges along the part is an I beam, its flanges whole (the web stands on
    each, a tee) or each in two pieces in one plane either side of the web, as a surface model drawn for meshing draws one; an H
    beam where its flanges are about as wide as it is deep. A T, a channel and a box of skins past their spars are not."""
    library = read_part_map(Path(__file__).resolve().parents[2] / "library" / "fe-examples" / "i-beam-loaded-at-its-tip.step")
    assert library["kind"]["is"] == "I beam" and library["kind"]["depth_mm"] == pytest.approx(40)
    assert library["kind"]["says"] == ("an I beam 200 mm long along x: a web 40 mm deep between two flanges 20 mm wide, each drawn in two "
                                       "pieces either side of the web")
    assert [w["role"]["is"] for w in library["walls"]] == ["web", "flange", "flange", "flange", "flange"]
    whole = read_part_map(drawn.write(lambda occ: _section(occ, ((-40, 0), (40, 0)), ((0, 0), (0, 120)), ((-30, 120), (30, 120)))))
    assert whole["kind"]["says"] == "an I beam 400 mm long along x: a web 120 mm deep between two flanges 60 and 80 mm wide"
    assert sorted(w["role"]["is"] for w in whole["walls"]) == ["flange", "flange", "web"]
    wide = read_part_map(drawn.write(lambda occ: _section(occ, ((-60, 0), (0, 0)), ((0, 0), (60, 0)), ((0, 0), (0, 120)),
                                                          ((-60, 120), (60, 120)))))
    assert wide["kind"]["says"] == ("an H beam 400 mm long along x: a web 120 mm deep between two flanges 120 mm wide, one drawn in two "
                                    "pieces either side of the web")
    assert wide["kind"]["why"][-1] == "its flanges about as wide as it is deep: an H beam, an I beam with wide flanges"
    tee = read_part_map(drawn.write(lambda occ: _section(occ, ((-40, 0), (40, 0)), ((0, 0), (0, 120)))))
    channel = read_part_map(drawn.write(lambda occ: _section(occ, ((0, 0), (40, 0)), ((0, 0), (0, 120)), ((0, 120), (40, 120)))))
    boxed = read_part_map(drawn.write(lambda occ: _section(occ, ((0, 0), (300, 0)), ((30, 0), (30, 60)), ((270, 0), (270, 60)),
                                                           ((0, 60), (300, 60)))))
    assert [m["kind"]["is"] for m in (tee, channel, boxed)] == ["stiffened panel", "bent strip", "walls"]


@needs_gmsh
def test_a_cross_and_a_fin_on_a_tube_are_not_a_box_beam_or_a_bent_strip(drawn):
    """ADR-0167 amendment 13: a skin with a blade standing on each side of it at one place, one solid, reads as four walls each
    joined to two others, but they meet at one line and close round nothing: not a box beam. A fin standing on a tube meets its
    curved wall sharp: the tube is no bend, and the part no bent strip. Each is said as walls and asked about, never guessed."""
    cross = read_part_map(drawn.write(lambda occ: occ.fuse([(3, occ.addBox(0, 0, 0, 400, 100, 3))], [
        (3, occ.addBox(0, 48.5, 3, 400, 3, 30)), (3, occ.addBox(0, 48.5, -30, 400, 3, 30))])))
    assert len(cross["walls"]) == 4 and cross["kind"]["is"] == "walls"
    def finned(occ):
        tube, _ = occ.cut([(3, occ.addCylinder(0, 0, 0, 300, 0, 0, 20))], [(3, occ.addCylinder(-1, 0, 0, 302, 0, 0, 18.5))])
        occ.fuse(tube, [(3, occ.addBox(0, -1.5, 19, 300, 3, 40))])
    fin = read_part_map(drawn.write(finned))
    assert [w["shape"]["is"] for w in fin["walls"]] == ["curved one way", "flat"] and fin["kind"]["is"] == "walls"
    assert "bend" not in {w["role"]["is"] for w in fin["walls"]}


@needs_gmsh
@pytest.mark.parametrize("blades", [
    ((48.5, 3, 30), (78.5, -20, 20)),  # a blade on each face, apart
    ((18.5, 3, 30), (78.5, 3, 30), (48.5, -20, 20)),  # two on one face, one on the other between them
])
def test_a_skin_with_walls_standing_on_both_its_faces_apart_is_measured_whole(drawn, blades):
    """ADR-0167 amendment 16: a skin with blades standing on both its faces at different places, one solid, has neither face whole:
    each lacks the feet of the blades standing on it, where the other face runs on under them. Its outline at its mid-surface is the
    two faces' together: 100 mm wide, its holes alone loops inside it. Before, it was one face's larger strip with a loop for the
    other strip, its area the mean of its faces' and its ends 97 mm long."""
    def build(occ):
        skin, _ = occ.fuse([(3, occ.addBox(0, 0, 0, 400, 100, 3))], [(3, occ.addBox(0, y, z, 400, 3, h)) for y, z, h in blades])
        occ.cut(skin, [(3, occ.addCylinder(300, 30, -1, 0, 0, 5, 4))])
    mapped = read_part_map(drawn.write(build))
    skin = mapped["walls"][0]
    hole = 16 * math.pi
    assert skin["area_mm2"] == pytest.approx(40000 - hole)
    assert skin["centre_mm"] == pytest.approx([(40000 * 200 - hole * 300) / (40000 - hole), (40000 * 50 - hole * 30) / (40000 - hole), 1.5])
    assert skin["size_mm"] == pytest.approx([400, 100])
    assert [(loop["is"], loop.get("hole")) for loop in skin["loops"]] == [("outline", None), ("hole", "H1")]
    assert sorted(piece["edge"] for piece in skin["loops"][0]["pieces"]) == ["E1", "E2", "E3", "E4"]
    assert sorted(edge["length_mm"] for edge in skin["edges"]) == pytest.approx([100, 100, 400, 400])
    ends = sorted(edge["centre_mm"] for edge in skin["edges"] if edge["length_mm"] < 200)
    assert [v for end in ends for v in end] == pytest.approx([0, 50, 1.5, 400, 50, 1.5])  # each end's middle, where before it was its face's
    assert mapped["kind"]["is"] == "stiffened panel" and len(mapped["walls"]) == len(blades) + 1


@needs_gmsh
def test_skins_with_webs_standing_between_them_round_cells_are_a_box_beam_of_skins_and_webs(drawn):
    """ADR-0167 amendment 11: two parallel skins with webs standing between them, closing round at least one cell, are a box beam:
    its skins running past its webs (a wing box's covers past its spars), more than one cell, a skin drawn in pieces where a web
    stands, or a blade standing on a skin (a stiffener). A ring of four walls alone stays a box of four box walls. Before, each of
    these read as walls joined some other way."""
    past = read_part_map(drawn.write(lambda occ: _section(occ, ((0, 0), (300, 0)), ((30, 0), (30, 60)), ((270, 0), (270, 60)),
                                                          ((0, 60), (300, 60)), length=800)))
    assert past["kind"]["is"] == "box beam" and past["kind"]["cells"] == 1
    assert past["kind"]["says"] == ("a box beam 800 mm long along x: 2 skins and 2 webs between them, 1 cell, the skins running past "
                                    "the webs, its ends open")
    assert sorted(w["role"]["is"] for w in past["walls"]) == ["skin", "skin", "web", "web"]
    cells = read_part_map(drawn.write(lambda occ: _section(occ, ((0, 0), (300, 0)), ((0, 0), (0, 60)), ((120, 0), (120, 60)),
                                                           ((300, 0), (300, 60)), ((0, 60), (300, 60)), length=800)))
    assert cells["kind"]["says"] == "a box beam 800 mm long along x: 2 skins and 3 webs between them, 2 cells, its ends open"
    pieces = read_part_map(drawn.write(lambda occ: _section(
        occ, ((0, 0), (120, 0)), ((120, 0), (300, 0)), ((0, 0), (0, 60)), ((120, 0), (120, 60)), ((300, 0), (300, 60)),
        ((0, 60), (120, 60)), ((120, 60), (300, 60)), length=800)))
    assert pieces["kind"]["says"] == ("a box beam 800 mm long along x: 2 skins and 3 webs between them, 2 cells (a skin or web drawn in "
                                      "pieces in one plane counts as one), its ends open")
    assert pieces["kind"]["why"][0] == "W5, W6 and W7 flat along the length, each standing between the skins W1+W3 and W2+W4"
    blade = read_part_map(drawn.write(lambda occ: _section(occ, ((0, 0), (300, 0)), ((0, 0), (0, 60)), ((300, 0), (300, 60)),
                                                           ((0, 60), (300, 60)), ((50, 60), (50, 80)), length=800)))
    assert blade["kind"]["says"] == ("a box beam 800 mm long along x: 2 skins and 2 webs between them, 1 cell, 1 stiffener on a skin, "
                                     "its ends open")
    assert sorted(w["role"]["is"] for w in blade["walls"]) == ["skin", "skin", "stiffener", "web", "web"]
    ring = read_part_map(drawn.write(lambda occ: _section(occ, ((0, 0), (300, 0)), ((300, 0), (300, 60)), ((300, 60), (0, 60)),
                                                          ((0, 60), (0, 0)), length=800)))
    assert ring["kind"]["says"] == "a box beam 800 mm long along x: 4 walls round its section, its ends open"
    assert {w["role"]["is"] for w in ring["walls"]} == {"box wall"}
    tilted = read_part_map(drawn.write(lambda occ: _section(occ, ((0, 0), (300, 0)), ((30, 0), (60, 60)), ((270, 0), (270, 60)),
                                                            ((0, 60), (300, 60)), length=800)))
    assert tilted["kind"]["is"] == "walls"  # a web leaning more than 20 degrees off square: three ways, not skins and webs


def _elbow(occ, solid: bool) -> None:
    """A round tube 40 mm across turning a quarter turn 100 mm round between two straight lengths of 150 mm: three surfaces, or a
    solid 2 mm thick."""
    def pieces(radius):
        return [occ.addTorus(0, 0, 0, 100, radius, angle=math.pi / 2), occ.addCylinder(100, 0, 0, 0, -150, 0, radius),
                occ.addCylinder(0, 100, 0, -150, 0, 0, radius)]

    if solid:
        outer, inner = pieces(20), pieces(18)
        whole, _ = occ.fuse([(3, outer[0])], [(3, v) for v in outer[1:]])
        hollow, _ = occ.fuse([(3, inner[0])], [(3, v) for v in inner[1:]])
        occ.cut(whole, hollow)
        return
    import gmsh

    solids = pieces(20)
    occ.synchronize()
    sides = {f for v in solids for d, f in gmsh.model.getBoundary([(3, v)], oriented=False) if gmsh.model.getType(d, f) != "Plane"}
    occ.remove([(3, v) for v in solids])
    occ.synchronize()
    occ.remove([(2, f) for _, f in gmsh.model.getEntities(2) if f not in sides], recursive=True)


@needs_gmsh
@pytest.mark.parametrize("solid", [False, True], ids=["surfaces", "solid"])
def test_a_tube_turning_between_straight_lengths_is_a_bent_tube(drawn, solid):
    """ADR-0167 amendment 10: walls each closed round on itself, joined end to end, are a bent tube: a wall curved one way a straight
    length of it, one curved both ways a bend. Before, an elbow read as a bent strip of three bends."""
    mapped = read_part_map(drawn.write(lambda occ: _elbow(occ, solid)))
    assert mapped["kind"]["is"] == "bent tube" and mapped["kind"]["says"] == "a bent tube 40 mm across: 2 straight lengths and 1 bend"
    assert sorted(w["role"]["is"] for w in mapped["walls"]) == ["bend", "tube wall", "tube wall"]
    assert [j["is"] for j in mapped["wall_joins"]] == ["smooth", "smooth"]


@needs_gmsh
def test_a_surface_is_a_wall_drawn_at_its_mid_surface_with_its_edges_and_holes_and_no_thickness(drawn):
    step = drawn.write(skin_panel_surface)
    named("Skin panel")(step)
    mapped = read_part_map(step)
    (body,) = mapped["bodies"]
    (wall,) = mapped["walls"]
    assert body["is"] == "surfaces" and body["volume_mm3"] is None and body["name"] == "Skin panel"
    assert wall["thickness_mm"] is None and wall["thickness_range_mm"] is None and wall["constant_thickness"] is None
    assert wall["normal"] == [0.0, 0.0, 1.0] and wall["side_a"]["is"] == "upward"
    assert sorted(edge["length_mm"] for edge in wall["edges"]) == pytest.approx([80.0, 80.0, 200.0, 200.0], abs=SIZE_MM)
    assert all(edge["meets"] == [] for edge in wall["edges"])
    holes = sorted(wall["holes"], key=lambda hole: hole["diameter_mm"])
    assert [hole["diameter_mm"] for hole in holes] == pytest.approx([10.0, 16.0], abs=SIZE_MM)
    assert [hole["centre_mm"] for hole in holes] == [pytest.approx([50.0, 40.0, 0.0], abs=1e-6), pytest.approx([150.0, 40.0, 0.0], abs=1e-6)]
    assert mapped["unit_checked"] is True  # one body: the corners its text states span what the kernel read


@needs_gmsh
def test_a_stiffener_drawn_on_a_skin_is_a_tee_whose_edge_meets_the_skin_and_the_skins_edges_are_free(drawn):
    step = drawn.write(stiffened_skin_surfaces)
    named("Skin", "Stiffener", whole="Panel")(step)
    mapped = read_part_map(step)
    skin, web = mapped["walls"]
    (seam,) = mapped["wall_joins"]
    assert (seam["is"], seam["stem"], seam["stitched"]) == ("tee", web["id"], False)
    assert [edge["meets"] for edge in skin["edges"]] == [[], [], [], []]  # a load or a support may go on any of them
    assert sorted(len(edge["meets"]) for edge in web["edges"]) == [0, 0, 0, 1]
    assert skin["joins"] == [web["id"]] and web["joins"] == [skin["id"]]


@needs_gmsh
def test_a_stiffener_running_out_on_a_skin_is_a_tee_along_its_own_length(drawn):
    # ADR-0167 amendment 9: a blade 200 mm long standing on the middle of a 400 mm skin, its ends inside the skin: the cut leaves its
    # foot inside the skin's one face, which lies on both sides of it, so it is a tee as one running the whole skin is
    def run_out(occ):
        occ.addRectangle(0, 0, 0, 100, 400)
        blade = occ.addRectangle(0, 0, 0, 200, 30)
        occ.rotate([(2, blade)], 0, 0, 0, 1, 0, 0, math.pi / 2)
        occ.rotate([(2, blade)], 0, 0, 0, 0, 0, 1, math.pi / 2)
        occ.translate([(2, blade)], 50, 100, 0)

    mapped = read_part_map(drawn.write(run_out))
    skin, blade = mapped["walls"]
    (seam,) = mapped["wall_joins"]
    assert (seam["is"], seam["stem"], seam["angle_degrees"], seam["length_mm"]) == ("tee", blade["id"], 90.0, pytest.approx(200.0))
    assert [edge["meets"] for edge in skin["edges"]] == [[], [], [], []]
    assert sorted(len(edge["meets"]) for edge in blade["edges"]) == [0, 0, 0, 1]
    assert mapped["kind"]["is"] == "stiffened panel"


@needs_gmsh
def test_a_tube_drawn_as_a_surface_has_its_side_a_outside_and_its_two_ends_for_edges(drawn):
    step = drawn.write(tube_surface)
    mapped = read_part_map(step)
    (wall,) = mapped["walls"]
    assert wall["shape"] == {"is": "curved one way", "radius_mm": [20.0, 20.0]} and wall["side_a"]["is"] == "outer"
    assert [edge["length_mm"] for edge in wall["edges"]] == pytest.approx([40 * math.pi] * 2, abs=SIZE_MM)  # not the closing line
    outward = side_a_direction(step, wall)
    centre = wall["centre_mm"]
    import gmsh

    gmsh.initialize()
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.model.occ.importShapes(str(step))
        gmsh.model.occ.synchronize()
        (face,) = wall["side_a"]["faces"]
        point, _ = gmsh.model.getClosestPoint(2, face, centre)
    finally:
        gmsh.finalize()
    assert outward[1] * point[1] + outward[2] * point[2] > 0  # away from the tube's axis, along x


@needs_gmsh
def test_a_surface_model_in_inches_reads_in_millimetres(drawn):
    mapped = read_part_map(restated(drawn.write(skin_panel_surface), "inches"))
    (wall,) = mapped["walls"]
    assert mapped["file_unit"] == "inches" and mapped["unit_checked"] is True
    assert wall["size_mm"] == pytest.approx([200 * 25.4, 80 * 25.4], abs=SIZE_MM)
    assert sorted(hole["diameter_mm"] for hole in wall["holes"]) == pytest.approx([254.0, 406.4], abs=SIZE_MM)


@needs_gmsh
def test_a_name_is_kept_as_the_files_text_cut_to_its_length_without_control_characters(drawn):
    step = drawn.write(skin_panel_surface)
    long = "Skin " + "x" * 200
    named(long)(step)
    step.write_text(step.read_text(encoding="ascii").replace("Skin x", "Skin\\X\\09x", 1), encoding="ascii")  # a tab, as STEP writes one
    (wall,) = read_part_map(step)["walls"]
    assert wall["name"] == ("Skin x" + "x" * 200)[:120]


# The short names STEP gives the entities that name a document, which the kernel reads as the long ones (ISO 10303-21 short names).
SHORT_NAMES = {
    "PRODUCT_DEFINITION_WITH_ASSOCIATED_DOCUMENTS": "PDWAD", "DOCUMENT_FILE": "DCMFL", "DOCUMENT_TYPE": "DCMTYP",
    "APPLIED_EXTERNAL_IDENTIFICATION_ASSIGNMENT": "AEIA", "EXTERNAL_SOURCE": "EXTSRC", "APPLIED_DOCUMENT_REFERENCE": "APDCRF",
    "DOCUMENT_REPRESENTATION_TYPE": "DCRPTY",
}


def shortened(text: str, names: dict[str, str]) -> str:
    """The file's text with each entity of `names` written by its short name."""
    for long, short in names.items():
        text, count = re.subn(rf"(?<![A-Z_]){long}\(", f"{short}(", text)
        assert count, long
    return text


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="a named pipe tells whether a file was opened, and this system has none")
@needs_gmsh
@pytest.mark.parametrize("spelling", ["long names", "short names"])
def test_names_are_not_read_from_a_file_that_names_another_document_and_that_file_is_never_opened(drawn, spelling):
    """The kernel reads names with an assembly's documents and opens any file one names, by an entity's long name or its short one
    (DCMFL for DOCUMENT_FILE). A file that names a document is read with no names, as `plate_step` reads every file, and its walls
    still are."""
    pipe = drawn.folder / "elsewhere.step"
    os.mkfifo(pipe)
    step = drawn.write(plate_two_holes)
    named("Mounting plate")(step)
    text = naming(step.read_text(encoding="ascii"), str(pipe))
    step.write_text(shortened(text, SHORT_NAMES) if spelling == "short names" else text, encoding="ascii")
    reader = subprocess.Popen([sys.executable, "-c", READ_ONE, str(step)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                              encoding="utf-8")
    opened = False
    try:
        started = time.monotonic()
        while reader.poll() is None and time.monotonic() - started < 60 and not opened:
            try:
                os.close(os.open(pipe, os.O_WRONLY | os.O_NONBLOCK))  # succeeds only while a reader holds the pipe open
                opened = True
            except OSError:
                time.sleep(0.01)
        out, err = reader.communicate(timeout=60)
    finally:
        if reader.poll() is None:
            reader.kill()
    assert not opened, "the reader opened the file the upload names"
    assert reader.returncode == 0, err[-2000:]
    mapped = json.loads(out)
    assert mapped["names_read"] is False and mapped["name"] is None and mapped["bodies"][0]["name"] is None
    assert [wall["thickness_mm"] for wall in mapped["walls"]] == [3.0]


READ_ONE = """
import json, sys
from anisotropy_fea.part_map import read_part_map
print(json.dumps(read_part_map(sys.argv[1])))
"""


@needs_gmsh
def test_a_file_that_writes_an_entity_by_its_short_name_is_read_without_names(drawn):
    """Only the long names the reader expects turn names on: a short one, here CRTPNT for CARTESIAN_POINT, which names no document,
    turns them off and nothing else, and the walls are read as before."""
    step = drawn.write(plate_two_holes)
    named("Mounting plate")(step)
    step.write_text(shortened(step.read_text(encoding="ascii"), {"CARTESIAN_POINT": "CRTPNT"}), encoding="ascii")
    mapped = read_part_map(step)
    assert mapped["names_read"] is False and mapped["name"] is None
    assert [wall["thickness_mm"] for wall in mapped["walls"]] == [3.0]


@pytest.mark.parametrize(("text", "safe"), [
    (b"#1=CARTESIAN_POINT('',(1.E-07,2.5E+3,3.));#2=(LENGTH_UNIT()NAMED_UNIT(*)SI_UNIT(.MILLI.,.METRE.));", True),
    (b"#1=DCMFL('',$);", False),  # a document by its short name
    (b"#1=DOCUMENT_FILE('',$);", False),
    (b"#1=cartesian_point('',(0.,0.,0.));", False),  # a long name in lower case
    (b"#1=!FOO('');", False),  # a user-defined entity
    (b"#1=8DCMFL('');", False),  # a word after a number
    (b"#1=DOCUMENT/**/_FILE('');", False),  # a name cut by a comment
    (b"#1=CARTESIAN_POINT(\"0ABC\");", False),  # a binary value's letters
])
def test_names_are_read_only_from_a_file_whose_every_word_is_a_long_name_the_reader_expects(text, safe):
    assert _names_safe(_plain(text)[0]) is safe


# --- what is refused --------------------------------------------------------------------------------------------------------------

def refusal(path: Path) -> str:
    with pytest.raises(PartMapRefused) as refused:
        read_part_map(path)
    assert str(path) not in str(refused.value) and path.name not in str(refused.value)
    return str(refused.value)


def test_a_file_that_is_not_a_step_file_is_refused_as_that(tmp_path):
    path = tmp_path / "part.step"
    path.write_bytes(b"solid part\nendsolid part\n")
    assert refusal(path) == "This is not a STEP file: a STEP file begins with ISO-10303-21;"


@needs_gmsh
def test_a_file_that_states_no_unit_is_refused(drawn):
    assert refusal(restated(drawn.write(plate_two_holes), "none")).startswith("The file states no length unit")


@needs_gmsh
def test_a_file_with_a_number_that_cannot_be_a_size_is_refused_before_the_kernel_reads_it(drawn):
    step = drawn.write(plate_two_holes)
    text = step.read_text(encoding="ascii")
    first = text.index("CARTESIAN_POINT")
    bad = step.with_name("bad.step")
    bad.write_text(text[:first] + text[first:].replace("0.", "1.E400", 1), encoding="ascii")
    assert refusal(bad).startswith("The file holds a number that cannot be a size")


@needs_gmsh
def test_a_file_of_curves_alone_is_refused_for_having_no_solid_and_no_surface(drawn):
    def wire(occ):
        corners = [occ.addPoint(x, y, 0) for x, y in ((0, 0), (100, 0), (100, 50))]
        occ.addLine(corners[0], corners[1])
        occ.addLine(corners[1], corners[2])

    assert refusal(drawn.write(wire)) == ("The file holds no solid and no surface, only 2 curves. A part is read from its solids and its "
                                          "surfaces")



@needs_gmsh
@pytest.mark.parametrize("build", [lambda occ: occ.addBox(0, 0, 0, 100, 50, 2), lambda occ: occ.addRectangle(0, 0, 0, 100, 50)],
                         ids=["solid", "surface"])
def test_a_file_whose_faces_no_product_names_is_read_as_the_same_part(drawn, build):
    """Some older exporters write a solid's faces with no product naming its shape, and the kernel reads such a file as empty
    (amendment 5 said so). Amendment 17: it is read from a copy that adds a nameless product for the shape, and is the same part as
    the file with its product (made here by leaving out a plate's, and a sheet's, SHAPE_DEFINITION_REPRESENTATION); no name is read.
    A file whose faces no representation holds is still refused saying why."""
    step = drawn.write(build)
    text = step.read_text(encoding="ascii")
    orphan = step.with_name("orphan.step")
    orphan.write_text("\n".join(line for line in text.splitlines() if "SHAPE_DEFINITION_REPRESENTATION" not in line) + "\n", encoding="ascii")
    before = orphan.read_bytes()
    named, kept = read_part_map(orphan), read_part_map(step)
    assert named["walls"] == kept["walls"] and [b["is"] for b in named["bodies"]] == [b["is"] for b in kept["bodies"]]
    assert named["walls"][0]["size_mm"] == [100.0, 50.0] and named["names_read"] is False and named["unit_checked"] is True
    assert orphan.read_bytes() == before  # the file itself is not changed
    held = step.with_name("loose.step")
    held.write_text("\n".join(line for line in text.splitlines()
                              if "SHAPE_DEFINITION_REPRESENTATION" not in line and "SHAPE_REPRESENTATION(" not in line) + "\n",
                    encoding="ascii")
    faces = 6 if named["bodies"][0]["is"] != "surfaces" else 1
    assert refusal(held) == (f"The file states {faces} face{'s' if faces > 1 else ''}, and none of them could be read: no product in the "
                             "file names the shape its faces make (it has no SHAPE_DEFINITION_REPRESENTATION), and a shape is read "
                             "through the product that names it. Nothing was read from it")


# --- the drawing beside the map (amendment 3) -------------------------------------------------------------------------------------

ON_WALL_MM = 10 ** -DRAWING_DIGITS  # a point of the drawing is rounded to 0.01 mm: within this of the face it was drawn on


def triples(flat: list[float]) -> list[tuple[float, float, float]]:
    assert len(flat) % 3 == 0
    return [tuple(flat[k:k + 3]) for k in range(0, len(flat), 3)]


def distances_to_faces(path: Path, mapped: dict, drawing: dict) -> dict[str, float]:
    """Each wall's farthest drawn point from the side it is drawn on (side A, or its own side B under a face other walls share), measured
    by the kernel on the file read again as the reader reads it (the same unit and labels, so the same face numbers), before any surface
    is cut."""
    import gmsh

    gmsh.initialize()
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.option.setString("Geometry.OCCTargetUnit", "MM")
        gmsh.option.setNumber("Geometry.OCCImportLabels", 1 if mapped["names_read"] else 0)
        gmsh.model.occ.importShapes(str(path), highestDimOnly=False)
        gmsh.model.occ.synchronize()
        farthest = {}
        sides = _drawn_sides(mapped, gmsh)
        for wall, drawn in zip(mapped["walls"], drawing["walls"], strict=True):
            worst = 0.0
            for point in triples(drawn["positions"]):
                worst = max(worst, min(math.dist(point, gmsh.model.getClosestPoint(2, face, list(point))[0])
                                       for face in sides.get(wall["id"], wall["side_a"]["faces"])))
            farthest[wall["id"]] = worst
        return farthest
    finally:
        gmsh.finalize()


def drawn_sides(path: Path, mapped: dict) -> dict[str, list[int]]:
    """The faces each solid wall is drawn on (`_drawn_sides`), from the file read again as the reader reads it."""
    import gmsh

    gmsh.initialize()
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.option.setString("Geometry.OCCTargetUnit", "MM")
        gmsh.option.setNumber("Geometry.OCCImportLabels", 1 if mapped["names_read"] else 0)
        gmsh.model.occ.importShapes(str(path), highestDimOnly=False)
        gmsh.model.occ.synchronize()
        return _drawn_sides(mapped, gmsh)
    finally:
        gmsh.finalize()


def area(drawn: dict) -> float:
    points = triples(drawn["positions"])
    total = 0.0
    for k in range(0, len(drawn["triangles"]), 3):
        a, b, c = (points[i] for i in drawn["triangles"][k:k + 3])
        u, v = [b[i] - a[i] for i in range(3)], [c[i] - a[i] for i in range(3)]
        total += math.hypot(u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]) / 2
    return total


@needs_gmsh
@pytest.mark.parametrize("part", LIBRARY, ids=[part.name for part in LIBRARY])
def test_every_wall_is_drawn_beside_the_map_on_its_side_a_and_every_edge_as_a_line_of_its_length(drawn, part: Part):
    """The drawing (ADR-0167 amendment 3) is answered beside the map, which is the map `read_part_map` reads, unchanged. Every wall has
    triangles, every point lies on the wall's side A within the rounding, the triangles cover side A's area (a hole or a curve drawn
    as straight sides, from 12 a turn, leaves it within 2 %, where side A is the wall's own area), and each edge is drawn as lines as
    long as the map says it is."""
    path = written(drawn, part)
    mapped, drawing = read_part(path)
    assert mapped == read_part_map(path)
    assert "drawing" not in mapped and drawing["complete"] is True
    assert [w["id"] for w in drawing["walls"]] == [w["id"] for w in mapped["walls"]]
    assert drawing["triangles"] == sum(len(w["triangles"]) // 3 for w in drawing["walls"]) <= DRAWING_MOST_TRIANGLES
    for wall, drawn_wall in zip(mapped["walls"], drawing["walls"], strict=True):
        positions = drawn_wall["positions"]
        assert drawn_wall["triangles"], f"{wall['id']} is not drawn"
        assert all(0 <= i < len(positions) // 3 for i in drawn_wall["triangles"]) and len(drawn_wall["triangles"]) % 3 == 0
        assert all(round(v, DRAWING_DIGITS) == v for v in positions)
        # a solid wall's side A is its mid-surface's area only where it is flat and meets no other wall: an angle's outer face runs
        # over the corner, and a bend's is larger
        if wall["drawn_as"] == "mid-surface" or (wall["shape"]["is"] == "flat" and not wall["joins"]):
            assert area(drawn_wall) == pytest.approx(wall["area_mm2"], rel=0.02), wall["id"]
        lines = [e for e in drawing["edges"] if e["wall"] == wall["id"]]
        for edge in wall["edges"]:
            drawn_lines = [triples(e["points"]) for e in lines if e["edge"] == edge["id"]]
            assert drawn_lines, f"{wall['id']} {edge['id']} is not drawn"
            length = sum(math.dist(a, b) for line in drawn_lines for a, b in zip(line, line[1:], strict=False))
            assert length == pytest.approx(edge["length_mm"], rel=0.02), (wall["id"], edge["id"])
    assert all(d <= ON_WALL_MM for d in distances_to_faces(path, mapped, drawing).values())


@needs_gmsh
def test_a_wall_under_a_face_other_walls_share_is_measured_on_its_own_side_and_joins_only_its_neighbours(drawn):
    """The stepped strip (part_library): its top face runs over all three steps, so it is side A of every wall and none of them alone.
    Each wall's size, centre and edges are read on its own tread: its 30 mm of the strip, its centre at its own mid-thickness, its two
    long edges 30 mm each where they meet the tread. A step joins its neighbours only: the thin end and the thick end both touch the
    top face, and the strip's long sides run along all three, but no riser lies between them."""
    part = next(p for p in LIBRARY if p.name == "stepped-strip")
    path = written(drawn, part)
    mapped, drawing = read_part(path)
    by_thickness = {round(wall["thickness_mm"]): wall for wall in mapped["walls"]}
    assert sorted(by_thickness) == [2, 4, 6]
    for t, x in ((2, 15.0), (4, 45.0), (6, 75.0)):
        wall = by_thickness[t]
        assert wall["size_mm"] == pytest.approx([40.0, 30.0], abs=SIZE_MM) and wall["area_mm2"] == pytest.approx(1200.0, rel=1e-6)
        assert wall["centre_mm"] == pytest.approx([x, 20.0, 6.0 - t / 2], abs=1e-6)
        long_sides = sorted((edge for edge in wall["edges"] if abs(edge["facing"][1]) > 0.9), key=lambda edge: edge["centre_mm"][1])
        assert [edge["length_mm"] for edge in long_sides] == pytest.approx([30.0, 30.0], abs=SIZE_MM)
        assert [edge["centre_mm"] for edge in long_sides] == [pytest.approx([x, y, 6.0 - t / 2], abs=1e-6) for y in (0.0, 40.0)]
    thin, middle, thick = (by_thickness[t]["id"] for t in (2, 4, 6))
    assert by_thickness[2]["joins"] == [middle] and by_thickness[6]["joins"] == [middle] and sorted(by_thickness[4]["joins"]) == sorted([thin, thick])
    sides = drawn_sides(path, mapped)
    assert all(sides[wall["id"]] == wall["side_b"]["faces"] for wall in mapped["walls"])  # drawn on its own tread, not the top face
    for wall, drawn_wall in zip(mapped["walls"], drawing["walls"], strict=True):
        assert area(drawn_wall) == pytest.approx(wall["area_mm2"], rel=0.02), wall["id"]


@needs_gmsh
def test_a_drawing_past_its_cap_is_drawn_coarser_and_never_refuses_the_read(drawn):
    """64 holes drawn at a cap of 800 triangles: coarser, every wall still drawn. The product's wing at a cap of 10, below what any
    mesh of its nine walls can hold: the read still answers its map, and the drawing keeps its cap and says it is not complete."""
    plate = written(drawn, next(p for p in LIBRARY if p.name == "frame-plate"))
    _, fine = read_part(plate)
    mapped, coarse = read_part(plate, most_triangles=800)
    assert 800 < fine["triangles"] <= DRAWING_MOST_TRIANGLES and coarse["triangles"] <= 800 and coarse["complete"] is True
    assert coarse["size_mm"] > fine["size_mm"] and all(w["triangles"] for w in coarse["walls"])
    wing = written(drawn, next(p for p in LIBRARY if p.name == "product-wing"))
    mapped, capped = read_part(wing, most_triangles=10)
    assert mapped == read_part_map(wing) and len(mapped["walls"]) == 9
    assert capped["triangles"] <= 10 and capped["complete"] is False and len(capped["walls"]) == 9


@needs_gmsh
def test_a_hole_is_drawn_round(drawn):
    """Amendment 18: a hole's rim is drawn with 48 sides on the first try, so it reads as round on the page; at 12 it read as a
    polygon. The shape is the kernel's true circle whatever its drawing: only the picture changes."""
    mapped, drawing = read_part(drawn.write(_holed_plate))
    (wall,) = drawing["walls"]
    points = [wall["positions"][k:k + 3] for k in range(0, len(wall["positions"]), 3)]
    rim = {(round(x, 1), round(y, 1)) for x, y, _ in points if abs(math.hypot(x - 50, y - 25) - 10) < 2 * 10 ** -DRAWING_DIGITS}
    assert len(rim) >= 48 and mapped["walls"][0]["holes"][0]["diameter_mm"] == 20.0


def _rounded_sheet(occ):
    occ.cut([(2, occ.addRectangle(0, 0, 0, 100, 50, roundedRadius=5))], [(2, occ.addDisk(50, 25, 0, 10, 10))])


def _holed_plate(occ):
    occ.cut([(3, occ.addBox(0, 0, 0, 100, 50, 2))], [(3, occ.addCylinder(50, 25, -1, 0, 0, 4, 10))])


@needs_gmsh
@pytest.mark.parametrize(("build", "straight", "arcs", "corners"), [(_holed_plate, 4, 0, 4), (_rounded_sheet, 4, 4, 0)],
                         ids=["solid plate", "sheet with rounded corners"])
def test_the_drawing_names_each_edges_curve_each_holes_rim_and_each_corner(drawn, build, straight, arcs, corners):
    """Amendment 18: what the page needs to name what is picked. Each edge line says what its curve is (straight, or an arc with its
    radius); each hole's rim is one closed line round it; each corner is where two edges meet at an angle, with the angle, and a rounded
    corner (an arc run on into its sides) is no corner."""
    mapped, drawing = read_part(drawn.write(build))
    kinds = [e["is"] for e in drawing["edges"]]
    assert kinds.count("straight") == straight and kinds.count("arc") == arcs and len(kinds) == straight + arcs
    assert {e["radius_mm"] for e in drawing["edges"] if e["is"] == "arc"} <= {5.0}
    assert all("radius_mm" not in e for e in drawing["edges"] if e["is"] != "arc")
    (rim,) = drawing["holes"]
    points = [rim["points"][k:k + 3] for k in range(0, len(rim["points"]), 3)]
    assert (rim["wall"], rim["hole"]) == ("W1", mapped["walls"][0]["holes"][0]["id"]) and points[0] == points[-1] and len(points) >= 49
    assert all(abs(math.hypot(x - 50, y - 25) - 10) < 2 * 10 ** -DRAWING_DIGITS for x, y, _ in points)
    assert len(drawing["corners"]) == corners
    assert all(c["angle_degrees"] == 90.0 and len(c["edges"]) == 2 and c["wall"] == "W1" for c in drawing["corners"])
    assert sorted((x, y) for x, y, _ in (c["at_mm"] for c in drawing["corners"])) == ([(0, 0), (0, 50), (100, 0), (100, 50)] if corners else [])


@needs_gmsh
def test_the_products_wing_is_drawn_in_a_few_thousand_triangles_in_a_second(drawn):
    """The drawing the page receives for the product's wing: light enough to send with every read."""
    wing = written(drawn, next(p for p in LIBRARY if p.name == "product-wing"))
    started = time.perf_counter()
    read_part_map(wing)
    mapped_s = time.perf_counter() - started
    started = time.perf_counter()
    _, drawing = read_part(wing)
    drawn_s = time.perf_counter() - started
    assert 1000 < drawing["triangles"] < 10_000, drawing["triangles"]
    assert len(json.dumps(drawing, separators=(",", ":"))) < 250_000
    assert drawn_s - mapped_s < 5.0, (mapped_s, drawn_s)


# --- the studio tool --------------------------------------------------------------------------------------------------------------

@needs_gmsh
def test_the_tool_writes_the_map_or_the_refusal_as_part_map_json(drawn, tmp_path):
    step = drawn.write(plate_two_holes)
    out = tmp_path / "out"
    done = subprocess.run([sys.executable, str(STUDIO), "part-map", str(step), "--out", str(out), "--limit-s", "120"],
                          capture_output=True, text=True, encoding="utf-8", timeout=180)
    assert done.returncode == 0 and done.stdout.startswith("read: "), done.stdout + done.stderr
    answer = json.loads((out / "part-map.json").read_text(encoding="utf-8"))
    assert answer["state"] == "read" and answer["map"]["walls"][0]["thickness_mm"] == 3.0
    assert [w["id"] for w in answer["drawing"]["walls"]] == ["W1"] and "drawing" not in answer["map"]  # beside the map (amendment 3)
    curve = drawn.write(lambda occ: occ.addLine(occ.addPoint(0, 0, 0), occ.addPoint(100, 0, 0)))
    done = subprocess.run([sys.executable, str(STUDIO), "part-map", str(curve), "--out", str(out)],
                          capture_output=True, text=True, encoding="utf-8", timeout=180)
    answer = json.loads((out / "part-map.json").read_text(encoding="utf-8"))
    assert done.returncode == 0 and answer["state"] == "refused" and "no solid and no surface" in answer["problem"]


def test_the_library_holds_parts_of_every_kind_the_map_names():
    """The library covers each kind of wall, join and body the map can state, so none goes untested (the product's wing holds the
    smooth joins, the folds and the crossings of surfaces: its own test)."""
    shapes = {wall.shape for part in LIBRARY for wall in part.facts.walls}
    joins = {kind for part in LIBRARY for kind, _ in part.facts.joins}
    seams = {(kind, stitched) for part in LIBRARY for kind, _, _, stitched in part.facts.seams}
    assert shapes == {"flat", "curved one way", "curved both ways"}
    assert joins == {"smooth", "corner", "step"}
    assert seams == {("tee", False), ("corner", False), ("corner", True), ("smooth", False)}
    assert any(wall.thickness is None and wall.shape != "flat" for part in LIBRARY for wall in part.facts.walls)
    assert any(part.facts.blocks for part in LIBRARY) and any(part.facts.body_joins for part in LIBRARY)
    assert any(isinstance(wall.thickness, tuple) for part in LIBRARY for wall in part.facts.walls)
    assert math.isclose(SLENDER, 5.0)


AGENT_FIXTURES = Path(__file__).parents[2] / "tests" / "fixtures" / "part-agent"
AGENT_PARTS = ("product-wing", "plate-two-holes", "t-joint", "skin-panel-surface", "stiffened-skin-surfaces", "open-hole-panel-surface",
               "doubler-on-plate-surfaces", "i-beam-surfaces", "wing-box-surfaces", "z-stringer-surfaces")
AGENT_MM = 1e-5  # how far a number of a committed map may lie from today's read: the map writes six decimals


def differences(today, kept, where: str = "map") -> list[str]:
    """Where a map read today differs from a kept one: a key, a length or a text that is not the same, or a number further than
    `AGENT_MM` (a part in a million of it for a large one)."""
    if isinstance(today, dict) and isinstance(kept, dict):
        if set(today) != set(kept):
            return [f"{where}: keys {sorted(set(today) ^ set(kept))}"]
        return [found for key in today for found in differences(today[key], kept[key], f"{where}.{key}")]
    if isinstance(today, list) and isinstance(kept, list):
        if len(today) != len(kept):
            return [f"{where}: {len(today)} items, kept {len(kept)}"]
        return [found for n, (a, b) in enumerate(zip(today, kept, strict=True)) for found in differences(a, b, f"{where}[{n}]")]
    numbers = all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (today, kept))
    if numbers and math.isclose(today, kept, rel_tol=1e-6, abs_tol=AGENT_MM):
        return []
    return [] if today == kept else [f"{where}: {today!r}, kept {kept!r}"]


@needs_gmsh
@pytest.mark.parametrize("name", AGENT_PARTS)
def test_the_part_agents_maps_are_what_the_reader_writes_today(drawn, name):
    """tests/fixtures/part-agent/<name>.json is a part map the part agent's planner is tested with (api/tests/test_part_planner.py,
    ADR-0171): each is the map of a part of this library as the reader writes it today, the product's own wing among them. Rewrite
    them with  ANISOTROPY_WRITE_FIXTURES=1 uv run pytest tests/test_part_map.py -k part_agents  after a change to what the reader
    writes, and run the planner's tests again."""
    part = next(part for part in LIBRARY if part.name == name)
    today = read_part_map(written(drawn, part))
    path = AGENT_FIXTURES / f"{name}.json"
    if os.environ.get("ANISOTROPY_WRITE_FIXTURES") == "1":
        AGENT_FIXTURES.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(today, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    assert differences(today, json.loads(path.read_text(encoding="utf-8"))) == []


# a made-up rib drawn by a recipe (ADR-0226): a NACA 0015 outline of 320 mm chord with two 18 mm spar holes and a 24 mm hole between, for
# the planner's holds on a hole's bore and on a curved edge (ADR-0171 amendment 20)
AGENT_RECIPES = {"airfoil-rib-holes": {
    "schema": "anisotropy.drawn-part.v2", "sizes": {"chord_mm": 320, "spar_d_mm": 18, "hole_d_mm": 24},
    "moves": [{"id": "web", "move": "sheet", "outline": {"is": "airfoil", "naca": "0015", "chord_mm": {"size": "chord_mm"}}},
              {"id": "front", "move": "cutout", "in": "web", "shape": {"is": "round", "diameter_mm": {"size": "spar_d_mm"}}, "at_mm": [80, 0]},
              {"id": "middle", "move": "cutout", "in": "web", "shape": {"is": "round", "diameter_mm": {"size": "hole_d_mm"}}, "at_mm": [150, 0]},
              {"id": "rear", "move": "cutout", "in": "web", "shape": {"is": "round", "diameter_mm": {"size": "spar_d_mm"}}, "at_mm": [220, 0]}]}}


@needs_gmsh
@pytest.mark.parametrize("name", AGENT_RECIPES)
def test_the_part_agents_drawn_maps_are_what_the_recipe_and_the_reader_give_today(tmp_path, name):
    """tests/fixtures/part-agent/<name>.json for a part drawn by a recipe, kept as the library's are (rewrite with
    ANISOTROPY_WRITE_FIXTURES=1, as above)."""
    from anisotropy_fea import part_recipe

    today = part_recipe.draw_recipe(part_recipe.read_recipe(AGENT_RECIPES[name]), tmp_path / f"{name}.step").part_map
    path = AGENT_FIXTURES / f"{name}.json"
    if os.environ.get("ANISOTROPY_WRITE_FIXTURES") == "1":
        path.write_text(json.dumps(today, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    assert differences(today, json.loads(path.read_text(encoding="utf-8"))) == []


@needs_gmsh
def test_the_part_pages_example_is_read_as_a_channel_of_three_walls():
    """The example the part page offers (ADR-0172 amendment 4), the site's own file: read as any part is."""
    mapped = read_part_map(Path(__file__).parents[2] / "public" / "examples" / "c-channel.step")
    assert mapped["kind"]["is"] == "bent strip"
    assert sorted(round(w["area_mm2"]) for w in mapped["walls"]) == [12000, 12000, 24000]  # two 30 mm flanges and a 60 mm web, 400 mm long


def airfoil_face(tmp_path, name, pieces, turned=None):
    """The map of a NACA 4415 rib of 450 mm chord drawn through the definition's points (61 a surface), its outline in `pieces`: one
    spline round the nose ("one"), that spline cut at the nose ("cut") or two splines from the nose ("two"); turned anywhere if asked."""
    import gmsh
    from anisotropy_engine.wing.airfoil import naca4

    stations = [(1 - math.cos(math.pi * k / 60)) / 2 for k in range(61)]
    upper, lower = ([(x * 450, z * 450) for x, z in surface] for surface in naca4("4415").outline_points(stations))
    gmsh.initialize()
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.model.add(name)
        occ = gmsh.model.occ
        if pieces == "two":
            nose = occ.addPoint(0, 0, 0)
            top = [nose] + [occ.addPoint(x, y, 0) for x, y in upper[1:]]
            bottom = [nose] + [occ.addPoint(x, y, 0) for x, y in lower[1:]]
            curves = [occ.addSpline(top), occ.addLine(top[-1], bottom[-1]), occ.addSpline(bottom)]
            occ.remove([(0, t) for t in top[1:-1] + bottom[1:-1]])  # a file holds no loose points
        else:
            tags = [occ.addPoint(x, y, 0) for x, y in upper[::-1] + lower[1:]]
            curves = [occ.addSpline(tags), occ.addLine(tags[-1], tags[0])]
            occ.remove([(0, t) for t in tags[1:-1] if pieces == "one" or t != tags[60]])
            if pieces == "cut":
                _, (halves, aft, *_) = occ.fragment([(1, c) for c in curves], [(0, tags[60])])
                curves = [t for _, t in halves] + [aft[0][1]]
        face = [(2, occ.addPlaneSurface([occ.addCurveLoop(curves)]))]
        if turned is not None:
            axis, degrees, shift = turned
            occ.rotate(face, 0, 0, 0, *axis, math.radians(degrees))
            occ.translate(face, *shift)
        occ.synchronize()
        path = tmp_path / f"{name}.step"
        gmsh.write(str(path))
    finally:
        gmsh.finalize()
    (wall,) = read_part_map(path)["walls"]
    return wall


@needs_gmsh
def test_a_flat_wall_bounded_by_long_splines_reads_one_area_and_centre_however_its_outline_is_split(tmp_path):
    # The kernel's own rule read the one spline's face 0.16 % large; integrated along its curves, each reading is the shoelace sum of
    # the definition's 40 001 points a surface (6 999.1 mm2 here) to a few hundredths of a square millimetre, the splines' own
    # difference from the formula
    from anisotropy_engine.wing.airfoil import naca4

    upper, lower = naca4("4415").outline_points([(1 - math.cos(math.pi * k / 40000)) / 2 for k in range(40001)])
    points = [(x * 450, z * 450) for x, z in list(upper)[::-1] + list(lower)[1:]]
    exact = abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1]))) / 2
    walls = {pieces: airfoil_face(tmp_path, pieces, pieces) for pieces in ("one", "cut", "two")}
    for wall in walls.values():
        assert wall["area_mm2"] == pytest.approx(exact, abs=0.02)
        assert wall["centre_mm"] == pytest.approx(walls["cut"]["centre_mm"], abs=2e-4)


@needs_gmsh
def test_a_curved_outlines_box_runs_along_its_longest_reach_wherever_the_file_lies(tmp_path):
    # a cambered rib's box was the file's axes' where they gave the smallest: turned, another; now its longest reach (near its chord)
    flat = airfoil_face(tmp_path, "flat", "cut")
    turned = airfoil_face(tmp_path, "turned", "cut", turned=((1.0, 2.0, 3.0), 37.0, (250.0, -80.0, 33.3)))
    assert turned["size_mm"] == pytest.approx(flat["size_mm"], abs=1e-5)
    assert flat["size_mm"][0] == pytest.approx(450.306, abs=1e-3)  # from the trailing edge's upper end to the nose's farthest point
    assert abs(flat["along"][0]) > 0.9999  # along the chord, near enough


@needs_gmsh
@pytest.mark.parametrize("turned", [0.0, 30.0])
def test_a_hole_off_the_middle_does_not_turn_a_plates_length(tmp_path, turned):
    """The plate's first axis is where 0 degrees of a layup points when nobody says: along its long sides, wherever its holes are."""
    def build(occ):
        sheet = occ.addRectangle(0, 0, 0, 400, 250)
        plate, _ = occ.cut([(2, sheet)], [(2, occ.addDisk(320, 190, 0, 10, 10))])
        occ.rotate(plate, 0, 0, 0, 0, 0, 1, math.radians(turned))

    axes = read_part_map(Drawn(tmp_path).write(build, "plate.step"))["axes"]
    c, s = math.cos(math.radians(turned)), math.sin(math.radians(turned))
    assert axes[0]["direction"] == pytest.approx([c, s, 0], abs=1e-6) and axes[1]["direction"] == pytest.approx([-s, c, 0], abs=1e-6)
    assert [axis["size_mm"] for axis in axes] == pytest.approx([400, 250, 0], abs=1e-6)
