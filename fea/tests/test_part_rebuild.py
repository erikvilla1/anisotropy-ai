"""Any flat part read from a file, rebuilt as named sizes (ADR-0226). The parts are made as a customer's CAD program would make them,
solids cut by Gmsh's OpenCASCADE kernel and turned anywhere in space, or drawn from the library's own designs; each is read by
`part_map`, rebuilt by `part_rebuild` and drawn again, and that drawing must be the file within `SAME_PART_MM`."""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pytest

from anisotropy_fea import part_map, part_recipe
from anisotropy_fea.part_fit import match_design
from anisotropy_fea.part_rebuild import SAME_MM, SAME_PART_MM, prove, rebuild, rebuild_part, size_unit

gmsh = pytest.importorskip("gmsh")

DESIGNS = Path(__file__).resolve().parents[2] / "library" / "designs"
TURNED = ((1.0, 2.0, 3.0), 37.0, (250.0, -80.0, 33.3))  # an axis, an angle about it and a shift: the file lies anywhere


def solid(tmp_path, name, build, turned=TURNED):
    """The map of a solid part cut by `build(occ)` from boxes and cylinders, then turned and shifted as a file from anywhere would be."""
    gmsh.initialize()
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.model.add(name)
        occ = gmsh.model.occ
        build(occ)
        if turned is not None:
            axis, degrees, shift = turned
            volumes = occ.getEntities(3)
            occ.rotate(volumes, 0, 0, 0, *axis, math.radians(degrees))
            occ.translate(volumes, *shift)
        occ.synchronize()
        path = tmp_path / f"{name}.step"
        gmsh.write(str(path))
    finally:
        gmsh.finalize()
    return part_map.read_part_map(path), path


def plate_with_a_row(occ):
    # 80 x 250 x 3 with three 40 mm holes, 55 mm from one end and 70 apart, on the middle line
    plate = occ.addBox(0, 0, 0, 80, 250, 3)
    occ.cut([(3, plate)], [(3, occ.addCylinder(40, 55 + 70 * k, -1, 0, 0, 5, 20)) for k in range(3)])


def l_plate(occ):
    # an L of 120 x 60 with a 50 x 40 corner cut away, 2 mm thick: a grid of 4 x 2 holes of 6 mm, a slot and a rectangular cutout
    plate = occ.addBox(0, 0, 0, 120, 60, 2)
    occ.cut([(3, plate)], [(3, occ.addBox(80, 30, -1, 50, 40, 4))])
    tools = [(3, occ.addCylinder(15 + 12 * i, 10 + 15 * j, -1, 0, 0, 4, 3)) for i in range(4) for j in range(2)]
    slot, _ = occ.fuse([(3, occ.addBox(95, 5, -1, 16, 6, 4))],
                       [(3, occ.addCylinder(95, 8, -1, 0, 0, 4, 3)), (3, occ.addCylinder(111, 8, -1, 0, 0, 4, 3))])
    tools += slot
    tools.append((3, occ.addBox(20, 42, -1, 15, 8, 4)))
    occ.cut([(3, 1)], tools)


def disc(occ):
    # a 200 mm disc, 4 mm thick, with a 50 mm hole at its centre and two 12 mm holes 60 mm either side of it
    plate = occ.addCylinder(0, 0, 0, 0, 0, 4, 100)
    tools = [(3, occ.addCylinder(0, 0, -1, 0, 0, 6, 25))] + [(3, occ.addCylinder(x, 0, -1, 0, 0, 6, 6)) for x in (-60, 60)]
    occ.cut([(3, plate)], tools)


def slanting_row(occ):
    # holes in a row that runs neither along nor across the plate
    plate = occ.addBox(0, 0, 0, 100, 160, 2.5)
    occ.cut([(3, plate)], [(3, occ.addCylinder(20 + 25 * k, 30 + 40 * k, -1, 0, 0, 5, 4)) for k in range(3)])


def _prism(occ, face, thickness):
    return [e for e in occ.extrude([(2, face)], 0, 0, thickness) if e[0] == 3]


def rounded_plate(occ):
    # 80 x 250 x 3, its corners rounded to 12 mm; a row of three 20 mm holes and a 30 x 20 window rounded to 4 mm, on the middle line
    plate = _prism(occ, occ.addRectangle(0, 0, 0, 80, 250, roundedRadius=12), 3)
    tools = [(3, occ.addCylinder(40, 60 + 65 * k, -1, 0, 0, 5, 10)) for k in range(3)]
    tools += _prism(occ, occ.addRectangle(25, 215, -1, 30, 20, roundedRadius=4), 5)
    occ.cut(plate, tools)


def _filleted(occ, points, radii, thickness=2.0):
    """A plate of these corners whose upright edges are rounded where a radius is given, as a CAD program fillets them."""
    tags = [occ.addPoint(x, y, 0) for x, y in points]
    face = occ.addPlaneSurface([occ.addCurveLoop([occ.addLine(tags[k], tags[(k + 1) % len(tags)]) for k in range(len(tags))])])
    plate = _prism(occ, face, thickness)
    occ.synchronize()
    edges, sizes = [], []
    for (x, y), r in zip(points, radii, strict=True):
        if r:
            found = gmsh.model.getEntitiesInBoundingBox(x - 1e-3, y - 1e-3, -1e-3, x + 1e-3, y + 1e-3, thickness + 1e-3, 1)
            edges += [t for _, t in found]
            sizes += [r] * len(found)
    occ.fillet([t for _, t in plate], edges, sizes)


def filleted_l(occ):
    # an L: three outside corners rounded to 8 mm, the inside corner to 5 mm, two corners left sharp
    _filleted(occ, [(0, 0), (100, 0), (100, 40), (40, 40), (40, 120), (0, 120)], [0, 8, 8, 5, 8, 0])


def two_radii(occ):
    # a 60 x 140 plate with two corners rounded to 10 mm and two to 4 mm
    _filleted(occ, [(0, 0), (60, 0), (60, 140), (0, 140)], [10, 4, 10, 4], thickness=1.5)


def test_a_solid_plate_with_a_row_of_holes_is_rebuilt_as_the_library_writes_that_part(tmp_path):
    found, _ = solid(tmp_path, "row", plate_with_a_row)
    rebuilt = rebuild(found)
    assert rebuilt.reasons == ()
    assert rebuilt.description["sizes"] == {"width_mm": 80.0, "length_mm": 250.0, "hole_diameter_mm": 40.0, "hole_y_mm": 55.0,
                                            "hole_count": 3, "hole_pitch_mm": 70.0}
    hole = rebuilt.description["moves"][1]
    # the holes on the middle line follow the width: half of it, as the library's lightened plate states them
    assert hole["at_mm"] == [{"size": "width_mm", "times": 0.5}, {"size": "hole_y_mm"}]
    assert hole["repeat"] == {"count": {"size": "hole_count"}, "step_mm": [0, {"size": "hole_pitch_mm"}]}
    # a solid file is drawn at its mid-surface; the note says where its thickness went
    assert rebuilt.notes == ("The file's wall is 3 mm thick. The sizes are its mid-surface's: the layup gives the thickness.",)
    assert prove(rebuilt.description, rebuilt.motion, found, tmp_path / "again.step") == (True, [])


def test_an_l_plate_with_a_grid_a_slot_and_a_cutout_is_rebuilt_wherever_the_file_lies(tmp_path):
    found, _ = solid(tmp_path, "l", l_plate)
    answer = rebuild_part(found, tmp_path / "again.step")
    assert answer["rebuilt"], answer["why_not"]
    sizes = {s["name"]: s["value"] for s in answer["sizes"]}
    # the part's own axes run along its longest side: the L's corner steps are one size each, the 4 x 2 grid is two rows of four
    assert sizes == {"width_mm": 60.0, "length_mm": 120.0, "step_x1_mm": 30.0, "step_y1_mm": 80.0,
                     "hole_diameter_mm": 6.0, "hole_x_mm": 35.0, "hole_y_mm": 15.0, "hole_count": 4, "hole_pitch_mm": 12.0,
                     "hole_row_pitch_mm": 15.0, "slot_length_mm": 22.0, "slot_width_mm": 6.0, "slot_x_mm": 52.0, "slot_y_mm": 103.0,
                     "cutout_width_mm": 8.0, "cutout_height_mm": 15.0, "cutout_x_mm": 14.0, "cutout_y_mm": 27.5}
    rows = [move for move in answer["description"]["moves"] if move["id"].startswith("hole-row-")]
    assert [row["at_mm"] for row in rows] == [[{"size": "hole_x_mm"}, {"size": "hole_y_mm"}],
                                              [{"size": "hole_row_pitch_mm", "times": 1, "plus": {"size": "hole_x_mm"}}, {"size": "hole_y_mm"}]]
    assert all(s["unit"] == ("count" if s["name"].endswith("_count") else "mm") for s in answer["sizes"])


def test_a_round_part_is_stated_from_its_centre_and_a_place_before_it_is_a_size_taken_back(tmp_path):
    found, _ = solid(tmp_path, "disc", disc)
    rebuilt = rebuild(found)
    assert rebuilt.reasons == ()
    assert rebuilt.description["moves"][0]["outline"] == {"is": "circle", "diameter_mm": {"size": "diameter_mm"}}
    assert rebuilt.description["sizes"] == {"diameter_mm": 200.0, "hole_a_diameter_mm": 50.0, "hole_b_diameter_mm": 12.0,
                                            "hole_b_x_mm": 60.0, "hole_b_count": 2, "hole_b_pitch_mm": 120.0}
    centred, pair = rebuilt.description["moves"][1:]
    assert centred["at_mm"] == [0, 0]
    assert pair["at_mm"] == [{"size": "hole_b_x_mm", "times": -1}, 0]
    assert prove(rebuilt.description, rebuilt.motion, found, tmp_path / "again.step") == (True, [])


def test_a_slanting_row_is_stated_by_a_step_each_way(tmp_path):
    found, _ = solid(tmp_path, "slant", slanting_row, turned=None)
    rebuilt = rebuild(found)
    assert rebuilt.reasons == ()
    (row,) = rebuilt.description["moves"][1:]
    assert sorted(name for name in rebuilt.description["sizes"] if "pitch" in name) == ["hole_pitch_x_mm", "hole_pitch_y_mm"]
    assert row["repeat"]["count"] == {"size": "hole_count"} and rebuilt.description["sizes"]["hole_count"] == 3
    assert prove(rebuilt.description, rebuilt.motion, found, tmp_path / "again.step") == (True, [])


def test_rounded_corners_are_rebuilt_as_their_radius_and_drawn_again_to_prove_it(tmp_path):
    # ADR-0226 amendment 2: a rectangle rounded alike stays a rectangle; its window keeps its rounding as a size of its own
    found, _ = solid(tmp_path, "rounded", rounded_plate)
    answer = rebuild_part(found, tmp_path / "again.step")
    assert answer["rebuilt"], answer["why_not"]
    assert answer["description"]["sizes"] == {
        "width_mm": 80.0, "length_mm": 250.0, "corner_radius_mm": 12.0, "hole_diameter_mm": 20.0, "hole_y_mm": 60.0, "hole_count": 3,
        "hole_pitch_mm": 65.0, "cutout_width_mm": 30.0, "cutout_height_mm": 20.0, "cutout_corner_radius_mm": 4.0, "cutout_y_mm": 225.0}
    plate, _, window = answer["description"]["moves"]
    assert plate["outline"] == {"is": "rectangle", "width_mm": {"size": "width_mm"}, "length_mm": {"size": "length_mm"},
                                "corner_radius_mm": {"size": "corner_radius_mm"}}
    assert window["shape"]["corner_radius_mm"] == {"size": "cutout_corner_radius_mm"}
    # the corner of an L is where its sides would meet, as a drawing dimensions it; an inside corner's radius is a size of its own
    found, _ = solid(tmp_path, "l", filleted_l)
    answer = rebuild_part(found, tmp_path / "again-l.step")
    assert answer["rebuilt"], answer["why_not"]
    sizes = answer["description"]["sizes"]
    assert sizes == {"width_mm": 100.0, "length_mm": 120.0, "step_x1_mm": 40.0, "step_y1_mm": 40.0, "corner_radius_mm": 8.0,
                     "inside_corner_radius_mm": 5.0} or sizes == {"width_mm": 120.0, "length_mm": 100.0, "step_x1_mm": 80.0,
                                                                  "step_y1_mm": 60.0, "corner_radius_mm": 8.0, "inside_corner_radius_mm": 5.0}
    radii = answer["description"]["moves"][0]["outline"]["corner_radii_mm"]
    assert sorted(json.dumps(r) for r in radii) == sorted(json.dumps(r) for r in [0, 0, {"size": "inside_corner_radius_mm"}]
                                                           + [{"size": "corner_radius_mm"}] * 3)
    # corners of one kind rounded to two radii: a letter each, in the order met going round from the corner nearest the origin
    found, _ = solid(tmp_path, "two", two_radii)
    answer = rebuild_part(found, tmp_path / "again-two.step")
    assert answer["rebuilt"], answer["why_not"]
    outline = answer["description"]["moves"][0]["outline"]
    origin = outline["points_mm"].index([0, 0])
    assert outline["is"] == "polygon" and outline["corner_radii_mm"][origin] == {"size": "corner_a_radius_mm"}
    assert sorted(v for n, v in answer["description"]["sizes"].items() if "radius" in n) == [4.0, 10.0]
    assert sorted(json.dumps(r) for r in outline["corner_radii_mm"]) == sorted(
        [json.dumps({"size": "corner_a_radius_mm"})] * 2 + [json.dumps({"size": "corner_b_radius_mm"})] * 2)


def _resplit(found, loop_is, change):
    """The map with the first loop of a kind changed as another CAD program might write it."""
    changed = json.loads(json.dumps(found))
    loop = next(lp for lp in changed["walls"][0]["loops"] if lp["is"] == loop_is)
    loop["pieces"] = change(loop["pieces"])
    return changed


def test_a_side_cut_in_two_and_a_circle_drawn_as_two_arcs_are_read_as_one(tmp_path):
    # an exporter may split a straight side at a point along it, or write a circle as two arcs: the part is the same
    found, _ = solid(tmp_path, "row", plate_with_a_row, turned=None)
    plain = rebuild(found).description

    def halve_a_side(pieces):
        side = pieces[0]
        middle = [(a + b) / 2 for a, b in zip(side["from_mm"], side["to_mm"], strict=True)]
        return [{**side, "to_mm": middle}, {**side, "from_mm": middle}] + pieces[1:]

    assert rebuild(_resplit(found, "outline", halve_a_side)).description == plain

    def two_arcs(pieces):
        (whole,) = pieces
        centre, start = whole["centre_mm"], whole["from_mm"]
        across = [2 * c - s for c, s in zip(centre, start, strict=True)]
        return [{**whole, "to_mm": across, "turn_degrees": 180.0}, {**whole, "from_mm": across, "turn_degrees": 180.0}]

    assert rebuild(_resplit(found, "hole", two_arcs)).description == plain


def test_a_hole_whose_corners_are_rounded_to_different_radii_says_so(tmp_path):
    def build(occ):
        plate = occ.addBox(0, 0, 0, 100, 100, 2)
        tool = _prism(occ, occ.addRectangle(30, 30, -1, 40, 30), 4)
        occ.synchronize()
        edges = [t for x, y in ((30, 30), (70, 30)) for _, t in gmsh.model.getEntitiesInBoundingBox(x - 1e-3, y - 1e-3, -1.001, x + 1e-3,
                                                                                                      y + 1e-3, 3.001, 1)]
        rounded = occ.fillet([t for _, t in tool], edges, [3.0] * len(edges))
        occ.cut([(3, plate)], rounded)
    found, _ = solid(tmp_path, "odd", build)
    holes = [lp for lp in found["walls"][0]["loops"] if lp["is"] == "hole"]
    assert len(holes) == 1
    stated = rebuild(found)
    assert stated.reasons == () and stated.description["moves"][1]["shape"]["corner_radii_mm"].count(0) == 2  # two rounded alike: read

    def unlike(pieces):  # the same hole with one corner's arc read at another radius
        arc = next(p for p in pieces if p["is"] == "arc")
        return [({**p, "radius_mm": arc["radius_mm"] + 1} if p is arc else p) for p in pieces]

    assert rebuild(_resplit(found, "hole", unlike)).reasons == ("The hole H1 has corners rounded to different radii, which is not rebuilt yet",)


def drawn_file(tmp_path, name, recipe, turned=TURNED, flip=False, thickness=None, drilled=()):
    """The map of a part drawn from a description as another CAD program would send it: its sheet made a solid `thickness` thick (or
    left a sheet) and drilled through with round holes (diameter, x, y), turned half a turn about x (`flip`, the other face up), then
    turned and shifted anywhere."""
    sheet = part_recipe.draw_recipe(part_recipe.read_recipe(recipe), tmp_path / f"{name}-sheet.step")
    gmsh.initialize()
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.model.add(name)
        occ = gmsh.model.occ
        shapes = occ.importShapes(str(tmp_path / f"{name}-sheet.step"))
        if thickness is not None:
            faces = [shape for shape in shapes if shape[0] == 2]
            shapes = [shape for shape in occ.extrude(faces, 0, 0, thickness) if shape[0] == 3]
            occ.translate(shapes, 0, 0, -thickness / 2)
            if drilled:
                shapes, _ = occ.cut(shapes, [(3, occ.addCylinder(x, y, -thickness, 0, 0, 2 * thickness, d / 2)) for d, x, y in drilled])
        if flip:
            occ.rotate(shapes, 0, 0, 0, 1, 0, 0, math.pi)
        axis, degrees, shift = turned
        occ.rotate(shapes, 0, 0, 0, *axis, math.radians(degrees))
        occ.translate(shapes, *shift)
        occ.synchronize()
        path = tmp_path / f"{name}.step"
        gmsh.write(str(path))
    finally:
        gmsh.finalize()
    assert sheet.part_map["walls"]
    return part_map.read_part_map(path)


def naca_sizes(digits):
    """The three numbers a NACA four-digit airfoil's digits stand for, as a rebuild names them (ADR-0226 amendment 14)."""
    return {"camber_percent": float(digits[0]), "camber_position_percent": 10.0 * int(digits[1]), "thickness_percent": float(digits[2:])}


NACA_OUTLINE = {"is": "airfoil", "chord_mm": {"size": "chord_mm"},
                "naca": {key: {"size": key} for key in ("camber_percent", "camber_position_percent", "thickness_percent")}}


def airfoil_sheet(digits, chord, holes=()):
    moves = [{"id": "web", "move": "sheet", "outline": {"is": "airfoil", "naca": digits, "chord_mm": {"size": "chord_mm"}}}]
    moves += [{"id": f"hole-{k}", "move": "cutout", "in": "web", "shape": {"is": "round", "diameter_mm": d}, "at_mm": [x, y]}
              for k, (d, x, y) in enumerate(holes, start=1)]
    return {"schema": "anisotropy.drawn-part.v2", "sizes": {"chord_mm": chord}, "moves": moves}


def test_the_library_rib_is_rebuilt_as_its_naca_airfoil_and_chord_with_its_rows_of_holes(tmp_path):
    # ADR-0226 amendment 3: the outline is named by the four-digit formula that draws it, the holes are placed from its nose
    rib = json.loads((DESIGNS / "flat-wing-rib.json").read_text(encoding="utf-8"))["recipe"]
    found = part_recipe.draw_recipe(part_recipe.read_recipe(rib), tmp_path / "rib.step").part_map
    rebuilt = rebuild(found)
    assert rebuilt.reasons == ()
    assert rebuilt.description["moves"][0]["outline"] == NACA_OUTLINE
    assert rebuilt.description["sizes"] == {"chord_mm": 450.0, **naca_sizes("0012"), "hole_a_diameter_mm": 30.0, "hole_a_x_mm": 160.0, "hole_a_count": 3,
                                            "hole_a_pitch_mm": 42.5, "hole_b_diameter_mm": 20.0, "hole_b_x_mm": 112.5, "hole_b_count": 2,
                                            "hole_b_pitch_mm": 180.0}
    # its holes on the camber line are placed from it, as the library places them (ADR-0226 amendment 23)
    assert [move.get("from") for move in rebuilt.description["moves"][1:]] == ["camber", "camber"]
    assert rebuilt.notes == ("Its outline is the NACA 0012 airfoil, 450 mm chord, as the four-digit formula draws it.",
                             "Its holes on the airfoil's camber line are placed from that line, so they stay on it when the camber, "
                             "thickness or chord changes.")
    assert prove(rebuilt.description, rebuilt.motion, found, tmp_path / "again.step") == (True, [])


def test_a_rebuilt_ribs_airfoil_changes_by_its_camber_and_thickness_sizes(tmp_path):
    # ADR-0226 amendment 14: the rib's digits are three named sizes in percent of its chord, so the sizes changed draw the airfoil of
    # the digits they make, its holes where they were
    found = drawn_file(tmp_path, "naca2412", airfoil_sheet("2412", 300.0, [(12.0, 90.0, 0.0)]))
    rebuilt = rebuild(found)
    assert rebuilt.reasons == () and {k: rebuilt.description["sizes"][k] for k in naca_sizes("2412")} == naca_sizes("2412")
    assert {s["name"]: s["unit"] for s in rebuilt.sizes if s["name"].endswith("_percent")} == dict.fromkeys(naca_sizes("2412"), "percent")
    changed = part_recipe.with_sizes(part_recipe.read_recipe(rebuilt.description), {"thickness_percent": 15, "camber_percent": 4})
    assert changed.sheets[0].outline.naca == "4415"
    drawn = part_recipe.draw_recipe(changed, tmp_path / "4415.step")
    (web,) = drawn.part_map["walls"]
    assert len(web["holes"]) == 1 and web["holes"][0]["diameter_mm"] == pytest.approx(12.0)


@pytest.mark.parametrize("digits, chord, flip, thickness", [
    ("2412", 300.0, False, None),  # cambered, its sheet turned anywhere
    ("4415", 1000.0, True, None),  # cambered more, a longer chord, the other face up: the axes turn back so the camber lies up
    ("0009", 160.0, True, 2.0),  # a solid file, read at its mid-surface
])
def test_an_airfoil_part_is_rebuilt_from_its_nose_wherever_and_whichever_face_up_the_file_lies(tmp_path, digits, chord, flip, thickness):
    hole = (12.0, 0.3 * chord, 0.0)
    if thickness is None:
        found = drawn_file(tmp_path, f"naca{digits}", airfoil_sheet(digits, chord, [hole]), flip=flip)
    else:  # the hole drilled through the solid, as a CAD program cuts it
        found = drawn_file(tmp_path, f"naca{digits}", airfoil_sheet(digits, chord), flip=flip, thickness=thickness, drilled=[hole])
    rebuilt = rebuild(found)
    assert rebuilt.reasons == ()
    assert rebuilt.description["moves"][0]["outline"] == NACA_OUTLINE
    assert rebuilt.description["sizes"] == pytest.approx({"chord_mm": chord, **naca_sizes(digits), "hole_diameter_mm": 12.0,
                                                          "hole_x_mm": 0.3 * chord}, abs=1e-3)
    assert rebuilt.notes[0].startswith(f"Its outline is the NACA {digits} airfoil")
    assert prove(rebuilt.description, rebuilt.motion, found, tmp_path / "again.step") == (True, [])


def textbook_file(tmp_path, digits, chord, points, nose, thickness=None, flip=False, hole=None):
    """The map of a NACA rib as a customer's CAD program draws it through the definition's points (`points` a surface at cosine
    stations, each laid off square to the camber line): one spline round the nose (`nose` "one"), the same cut at the nose ("cut"), or
    two splines from the nose ("two"); the open trailing edge a line. Cut with a round hole (diameter, x, y), or a solid `thickness` thick drilled through, turned
    half a turn about x (`flip`), then turned and shifted anywhere."""
    from anisotropy_engine.wing.airfoil import naca4

    stations = [(1 - math.cos(math.pi * k / (points - 1))) / 2 for k in range(points)]
    upper, lower = ([(x * chord, z * chord) for x, z in surface] for surface in naca4(digits).outline_points(stations))
    gmsh.initialize()
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.model.add(f"naca{digits}")
        occ = gmsh.model.occ
        if nose in ("one", "cut"):
            tags = [occ.addPoint(x, y, 0) for x, y in upper[::-1] + lower[1:]]
            tip, trailing = tags[points - 1], occ.addLine(tags[-1], tags[0])
            spline = occ.addSpline(tags)
            occ.remove([(0, t) for t in tags[1:-1] if t != tip or nose == "one"])
            curves = [spline, trailing]
            if nose == "cut":
                _, (halves, aft, *_) = occ.fragment([(1, spline), (1, trailing)], [(0, tip)])
                curves = [t for _, t in halves] + [aft[0][1]]
        else:
            tip = occ.addPoint(0, 0, 0)
            top = [tip] + [occ.addPoint(x, y, 0) for x, y in upper[1:]]
            bottom = [tip] + [occ.addPoint(x, y, 0) for x, y in lower[1:]]
            curves = [occ.addSpline(top), occ.addLine(top[-1], bottom[-1]), occ.addSpline(bottom)]
            occ.remove([(0, t) for t in top[1:-1] + bottom[1:-1]])
        shapes = [(2, occ.addPlaneSurface([occ.addCurveLoop(curves)]))]
        if thickness is None and hole is not None:
            shapes, _ = occ.cut(shapes, [(2, occ.addDisk(hole[1], hole[2], 0, hole[0] / 2, hole[0] / 2))])
        if thickness is not None:
            shapes = [shape for shape in occ.extrude(shapes, 0, 0, thickness) if shape[0] == 3]
            if hole is not None:
                shapes, _ = occ.cut(shapes, [(3, occ.addCylinder(hole[1], hole[2], -thickness, 0, 0, 3 * thickness, hole[0] / 2))])
        if flip:
            occ.rotate(shapes, 0, 0, 0, 1, 0, 0, math.pi)
        axis, degrees, shift = TURNED
        occ.rotate(shapes, 0, 0, 0, *axis, math.radians(degrees))
        occ.translate(shapes, *shift)
        occ.synchronize()
        path = tmp_path / f"textbook-{digits}.step"
        gmsh.write(str(path))
    finally:
        gmsh.finalize()
    return part_map.read_part_map(path)


@pytest.mark.parametrize("digits, chord, points, nose, thickness, flip", [
    ("4415", 1000.0, 81, "two", None, False),  # two splines from the nose, through more points than the product draws
    ("2412", 300.0, 35, "cut", None, True),  # one spline round the nose cut there, through fewer, the other face up
    ("6409", 500.0, 101, "two", 2.0, True),  # cambered most where its camber is, thin: a solid, drilled, the other face up
    ("4415", 1000.0, 81, "one", None, False),  # one spline round the nose, uncut: its 2 edges are our 3 (amendment 9)
    ("4415", 600.0, 61, "one", 3.0, True),  # the same as a solid, whose edge along the curve is the curve's (ADR-0167 amendment 8)
])
def test_a_cambered_rib_drawn_the_textbook_way_is_rebuilt_as_its_digits_and_proved(tmp_path, digits, chord, points, nose, thickness,
                                                                                   flip):
    # ADR-0226 amendment 8: the formula's airfoil drawn as its definition draws it is laid on the file's (the middle of its trailing
    # edge on the file's, the chord's length and way by least squares, the chord from the point where its curves meet at the nose)
    from anisotropy_engine.wing.airfoil import naca4

    camber = naca4(digits).camber_height(0.3) * chord
    found = textbook_file(tmp_path, digits, chord, points, nose, thickness, flip, hole=(12.0, 0.3 * chord, camber))
    rebuilt = rebuild(found)
    assert rebuilt.reasons == ()
    assert rebuilt.description["moves"][0]["outline"] == NACA_OUTLINE
    # the hole on the camber line is placed from it (amendment 23): no height of its own
    assert rebuilt.description["sizes"] == pytest.approx({"chord_mm": chord, **naca_sizes(digits), "hole_diameter_mm": 12.0,
                                                          "hole_x_mm": 0.3 * chord}, abs=1e-3)
    assert rebuilt.description["moves"][1]["from"] == "camber" and rebuilt.description["moves"][1]["at_mm"] == [{"size": "hole_x_mm"}, 0]
    # the chord as drawn, from the point at the nose or made round where the file cannot tell (amendment 10), and the hole from it
    assert (rebuilt.description["sizes"]["chord_mm"], rebuilt.description["sizes"]["hole_x_mm"]) == (chord, round(0.3 * chord, 4))
    assert prove(rebuilt.description, rebuilt.motion, found, tmp_path / "again.step") == (True, [])


def test_holes_on_a_cambered_ribs_camber_line_are_rebuilt_as_one_row_from_it_and_stay_on_it_as_the_airfoil_changes(tmp_path):
    # ADR-0226 amendment 23: a row of lightening holes on the camber line of a NACA 2412 rib, in equal steps along the chord, and a
    # spar hole on it, are placed from the line: one row (its first hole's x, its count and pitch), not a hole each at its own height.
    # A hole off the line stays placed from the chord.
    from anisotropy_engine.wing.airfoil import naca4

    chord = 400.0
    on = naca4("2412").camber_height

    def at(x):
        return x, chord * on(x / chord)

    holes = [(24.0, *at(x)) for x in (140.0, 180.0, 220.0)] + [(16.0, *at(100.0)), (8.0, 300.0, 4.0)]
    found = drawn_file(tmp_path, "naca2412-row", airfoil_sheet("2412", chord, holes))
    rebuilt = rebuild(found)
    assert rebuilt.reasons == ()
    cutouts = rebuilt.description["moves"][1:]
    assert [(move.get("from"), move.get("repeat", {}).get("count")) for move in cutouts] == [
        ("camber", {"size": "hole_a_count"}), ("camber", None), (None, None)]
    assert rebuilt.description["sizes"] == pytest.approx({
        "chord_mm": chord, **naca_sizes("2412"), "hole_a_diameter_mm": 24.0, "hole_a_x_mm": 140.0, "hole_a_count": 3,
        "hole_a_pitch_mm": 40.0, "hole_b_diameter_mm": 16.0, "hole_b_x_mm": 100.0, "hole_c_diameter_mm": 8.0, "hole_c_x_mm": 300.0, "hole_c_y_mm": 4.0}, abs=1e-3)
    assert prove(rebuilt.description, rebuilt.motion, found, tmp_path / "again.step") == (True, [])
    # the camber, the thickness and the chord changed: the holes placed from the line are on the new line, the other where it was
    changed = part_recipe.with_sizes(part_recipe.read_recipe(rebuilt.description),
                                     {"camber_percent": 4, "thickness_percent": 15, "chord_mm": 500})
    drawn = part_recipe.draw_recipe(changed, tmp_path / "4415.step")
    centres = sorted((round(f["centre_mm"][0], 6), f["centre_mm"][1]) for f in drawn.features.values() if f["is"] == "hole")
    new = naca4("4415").camber_height
    assert [x for x, _ in centres] == [100.0, 140.0, 180.0, 220.0, 300.0]
    assert [y for _, y in centres[:4]] == pytest.approx([500.0 * new(x / 500.0) for x, _ in centres[:4]], abs=1e-6)
    assert centres[4][1] == pytest.approx(4.0, abs=1e-6)


def notched_rib(digits, chord, notch, at, shape=None):
    """A rib of these digits with a rectangle `notch` (width, depth) cut into its upper and its lower surface at each chord place `at`,
    as the description draws a notch for a spar's caps (ADR-0213 amendment 5), and a row of three lightening holes on its camber line."""
    recipe = airfoil_sheet(digits, chord)
    width, depth = notch
    cut = shape or {"is": "rectangle", "width_mm": width, "height_mm": 2 * depth}
    recipe["moves"] += [{"id": f"cap-{surface}-{k}", "move": "cutout", "in": "web", "from": surface, "shape": cut, "at_mm": [x, 0]}
                        for k, x in enumerate(at, start=1) for surface in ("upper", "lower")]
    recipe["moves"].append({"id": "lightening", "move": "cutout", "in": "web", "from": "camber", "shape": {"is": "round", "diameter_mm": 20},
                            "at_mm": [0.4 * chord, 0], "repeat": {"count": 3, "step_mm": [0.1 * chord, 0]}})
    return recipe


def test_a_rib_notched_at_its_surfaces_is_rebuilt_with_its_notches_placed_from_them_and_they_stay_in_them_as_the_airfoil_changes(tmp_path):
    # ADR-0226 amendment 23: straight edges in runs of three between the airfoil's curves, square to its chord and along it, are a
    # notch cut into its upper or lower surface: the airfoil is fitted to its curves alone, and each notch is a rectangle placed from
    # its surface, its width and its depth named sizes
    from anisotropy_engine.wing.airfoil import naca4

    found = drawn_file(tmp_path, "notched", notched_rib("2412", 400.0, (10.0, 2.5), (100.0, 280.0)), flip=True)
    rebuilt = rebuild(found)
    assert rebuilt.reasons == ()
    sizes = rebuilt.description["sizes"]
    assert sizes == pytest.approx({"chord_mm": 400.0, **naca_sizes("2412"), "hole_diameter_mm": 20.0, "hole_x_mm": 160.0, "hole_count": 3,
                                   "hole_pitch_mm": 40.0, "notch_width_mm": 10.0, "notch_depth_mm": 2.5, "notch_1_x_mm": 100.0,
                                   "notch_1_count": 2, "notch_1_pitch_mm": 180.0, "notch_2_count": 2}, abs=1e-3)
    notches = [move for move in rebuilt.description["moves"] if move.get("from") in ("upper", "lower")]
    assert sorted(move["from"] for move in notches) == ["lower", "upper"]
    assert all(move["shape"] == {"is": "rectangle", "width_mm": {"size": "notch_width_mm"},
                                 "height_mm": {"size": "notch_depth_mm", "times": 2}} for move in notches)
    assert rebuilt.notes[1] == ("Its holes on the airfoil's camber line and its notches in its upper and lower surfaces are placed from "
                                "those lines, so they stay on them when the camber, thickness or chord changes.")
    assert prove(rebuilt.description, rebuilt.motion, found, tmp_path / "again.step") == (True, [])
    # a thicker, more cambered airfoil on a longer chord: each notch is still centred on its surface, as deep, where it was along it
    changed = part_recipe.with_sizes(part_recipe.read_recipe(rebuilt.description),
                                     {"camber_percent": 4, "thickness_percent": 15, "chord_mm": 500})
    drawn = part_recipe.draw_recipe(changed, tmp_path / "4415.step")
    foil = naca4("4415")
    cut = sorted((f["centre_mm"][0], f["centre_mm"][1]) for f in drawn.features.values() if f["is"] == "notch")
    assert [round(x, 6) for x, _ in cut] == [100.0, 100.0, 280.0, 280.0]
    assert sorted(y for _, y in cut) == pytest.approx(sorted(500.0 * h for x in (100.0, 280.0) for h in foil.surface_heights(x / 500.0)),
                                                      abs=1e-6)


def test_straight_edges_in_an_airfoils_outline_that_are_no_square_notch_say_why(tmp_path):
    # a vee cut into each surface: two straight edges, no rectangle square to the chord, so the part is not rebuilt and says so
    vee = {"is": "polygon", "points_mm": [[-6, 4], [6, 4], [0, -3]]}
    found = drawn_file(tmp_path, "vee", notched_rib("0012", 300.0, (0, 0), (120.0,), shape=vee))
    rebuilt = rebuild(found)
    assert rebuilt.description is None
    assert rebuilt.reasons == ("Its airfoil's outline is cut by straight edges that are no notch, which is rebuilt only as a rectangle "
                               "cut square into its upper or lower surface today",)


@pytest.mark.parametrize("chord, read", [
    (450.0, 450.0),  # a whole millimetre: the fit's hair off it (450.0001) is no size of the file's
    (457.2, 457.2),  # eighteen inches: a tenth, never the whole millimetre beside it, which lies farther from the points
    (300.004, None),  # four micrometres off round: farther than the file can be off, so the fit's chord stands
])
def test_a_fitted_chord_is_made_round_only_where_the_file_cannot_tell_it_from_the_round_one(tmp_path, chord, read):
    # ADR-0226 amendment 10: a rib drawn as one curve round its nose has no point there, and its chord is the fit's
    from anisotropy_engine.wing.airfoil import naca4

    camber = naca4("2412").camber_height(0.3) * chord
    found = textbook_file(tmp_path, "2412", chord, 61, "one", hole=(6.0, 0.3 * chord, camber))
    rebuilt = rebuild(found)
    assert rebuilt.reasons == ()
    sizes = rebuilt.description["sizes"]
    if read is not None:
        assert (sizes["chord_mm"], sizes["hole_x_mm"]) == (read, round(0.3 * read, 4))
    else:
        assert sizes["chord_mm"] == pytest.approx(chord, abs=SAME_MM) and sizes["chord_mm"] != round(chord, 2)
    assert prove(rebuilt.description, rebuilt.motion, found, tmp_path / "again.step") == (True, [])


ANGLED = {"schema": "anisotropy.drawn-part.v2", "sizes": {"lip_mm": 30, "tab_mm": 20, "tip_mm": 12, "lip_degrees": 75, "tab_degrees": 110,
                                                          "tip_degrees": 90}, "moves": [
    {"id": "base", "move": "sheet", "outline": {"is": "polygon", "points_mm": [[0, 0], [120, 0], [120, 50], [50, 50], [50, 90], [0, 90]]}},
    {"id": "h", "move": "cutout", "in": "base", "shape": {"is": "round", "diameter_mm": 10}, "at_mm": [25, 25],
     "repeat": {"count": 3, "step_mm": [35, 0]}},
    {"id": "lip", "move": "flange", "on": {"wall": "base", "edge_at_mm": [120, 25, 0]}, "height_mm": {"size": "lip_mm"},
     "angle_degrees": {"size": "lip_degrees"}, "side": "a"},
    {"id": "tab", "move": "flange", "on": {"wall": "base", "edge_at_mm": [25, 90, 0]}, "height_mm": {"size": "tab_mm"},
     "angle_degrees": {"size": "tab_degrees"}, "side": "b"},
    {"id": "tip", "move": "flange", "on": {"wall": "lip", "edge_at_mm": [128, 25, 29]}, "height_mm": {"size": "tip_mm"},
     "angle_degrees": {"size": "tip_degrees"}, "side": "a"}]}


@pytest.mark.parametrize("flip", [False, True])
def test_a_sheet_with_flanges_is_rebuilt_as_its_base_and_flanges_wherever_and_whichever_face_up_the_file_lies(tmp_path, flip):
    # ADR-0226 amendment 4: an L-shaped base with three holes, a lip bent 75 degrees, a tab bent 110 the other way, and a tip square on
    # the lip, sent as surfaces turned anywhere: the base is the sheet, each other wall a flange by its height and angle
    found = drawn_file(tmp_path, "angled", ANGLED, flip=flip)
    rebuilt = rebuild(found)
    assert rebuilt.reasons == ()
    sizes = rebuilt.description["sizes"]
    assert {name: sizes[name] for name in sizes if name.startswith("flange")} == {
        "flange_a_height_mm": 30.0, "flange_a_angle_degrees": 75.0, "flange_b_height_mm": 20.0, "flange_b_angle_degrees": 110.0,
        "flange_c_height_mm": 12.0, "flange_c_angle_degrees": 90.0}
    flanges = [move for move in rebuilt.description["moves"] if move["move"] == "flange"]
    assert [move["on"]["wall"] for move in flanges] == ["plate", "plate", "flange-1"]  # the tip stands on the lip
    # the point naming each side is a sum of the sizes that place it, so a flange follows its side when a size changes
    assert all(isinstance(v, (dict, float)) for move in flanges for v in move["on"]["edge_at_mm"])
    assert prove(rebuilt.description, rebuilt.motion, found, tmp_path / "again.step") == (True, [])
    wider = {**sizes, "length_mm": sizes["length_mm"] + 30}
    drawn = part_recipe.draw_recipe(part_recipe.read_recipe({**rebuilt.description, "sizes": wider}), tmp_path / "wider.step")
    assert len(drawn.part_map["walls"]) == 4 and len(drawn.part_map["wall_joins"]) == 3


def test_a_channel_and_a_hat_are_a_web_and_flanges_of_one_height_sharing_one_size(tmp_path):
    for name, expected in (("c-channel", {"width_mm": 60.0, "length_mm": 400.0, "flanges_height_mm": 30.0, "flanges_angle_degrees": 90.0}),
                           ("hat-stringer", {"width_mm": 20.0, "length_mm": 500.0, "flanges_a_height_mm": 25.0, "flanges_a_angle_degrees": 90.0,
                                             "flanges_b_height_mm": 15.0, "flanges_b_angle_degrees": 90.0})):
        recipe = json.loads((DESIGNS / f"{name}.json").read_text(encoding="utf-8"))["recipe"]
        found = drawn_file(tmp_path, name, recipe)
        answer = rebuild_part(found, tmp_path / f"{name}-again.step")
        assert answer["rebuilt"], answer["why_not"]
        assert {s["name"]: s["value"] for s in answer["sizes"]} == expected


def two_holed_walls(occ):
    # a 80 x 60 base with two holes and a 40 mm wall square on its far side with one hole: the base has more holes, so it is the sheet
    occ.addRectangle(0, 0, 0, 80, 60)
    wall = occ.addRectangle(0, 0, 0, 80, 40)
    occ.rotate([(2, wall)], 0, 0, 0, 1, 0, 0, math.pi / 2)
    occ.translate([(2, wall)], 0, 60, 0)
    occ.cut([(2, wall)], [(2, occ.addDisk(40, 60, 20, 5, 5, zAxis=[0, 1, 0]))])
    occ.cut([(2, 1)], [(2, occ.addDisk(20 + 40 * k, 20, 0, 4, 4)) for k in range(2)])
    occ.fragment(occ.getEntities(2), [])


def short_wall(occ):
    # a 40 mm wide wall standing on the middle of an 80 mm side
    occ.addRectangle(0, 0, 0, 80, 60)
    wall = occ.addRectangle(0, 0, 0, 40, 30)
    occ.rotate([(2, wall)], 0, 0, 0, 1, 0, 0, math.pi / 2)
    occ.translate([(2, wall)], 20, 60, 0)
    occ.fragment(occ.getEntities(2), [])


def surfaces(tmp_path, name, build, turned=TURNED):
    """The map of a part made of surfaces by `build(occ)`, turned and shifted as a file from anywhere would be."""
    gmsh.initialize()
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.model.add(name)
        occ = gmsh.model.occ
        build(occ)
        occ.synchronize()
        axis, degrees, shift = turned
        faces = gmsh.model.getEntities(2)
        occ.rotate(faces, 0, 0, 0, *axis, math.radians(degrees))
        occ.translate(faces, *shift)
        occ.synchronize()
        path = tmp_path / f"{name}.step"
        gmsh.write(str(path))
    finally:
        gmsh.finalize()
    return part_map.read_part_map(path)


def bent_l(occ):
    # an L bent from 2 mm sheet: legs of 60 and 40 mm outside, 80 mm wide, its bend rounded 3 mm inside and 5 mm outside
    body, _ = occ.fuse([(3, occ.addBox(0, 0, 0, 60, 80, 2))], [(3, occ.addBox(0, 0, 0, 2, 80, 40))])
    volume = body[0][1]
    for corner, radius in (((2, 0, 2, 2, 80, 2), 3.0), ((0, 0, 0, 0, 80, 0), 5.0)):
        occ.synchronize()
        edge = next(tag for _, tag in gmsh.model.getEntities(1)
                    if all(abs(a - b) < 1e-6 for a, b in zip(gmsh.model.getBoundingBox(1, tag), corner)))
        volume = occ.fillet([volume], [edge], [radius])[0][1]


def welded_l(occ):
    # the same L as two plates fused at a sharp corner, as a welded or machined part is drawn
    occ.fuse([(3, occ.addBox(0, 0, 0, 60, 80, 2))], [(3, occ.addBox(0, 0, 0, 2, 80, 40))])


def bent_profile(points, radii, thickness, length):
    """A sheet `thickness` thick bent as a press brake bends it, as a CAD program's sheet-metal part is drawn: its mid-line in x-z
    through `points`, each corner between bent to its radius in `radii` at the middle of the thickness, swept `length` along y."""
    def build(occ):
        p = [np.asarray(q, dtype=float) for q in points]
        d = [(p[j + 1] - p[j]) / np.linalg.norm(p[j + 1] - p[j]) for j in range(len(p) - 1)]
        n = [np.array([-v[1], v[0]]) for v in d]
        bends = []  # each corner's tangent points on its two sides and the centre of its arcs
        for i in range(1, len(p) - 1):
            turn = math.acos(float(np.clip(d[i - 1] @ d[i], -1.0, 1.0)))
            left = 1.0 if d[i - 1][0] * d[i][1] - d[i - 1][1] * d[i][0] > 0 else -1.0
            back = radii[i - 1] * math.tan(turn / 2)
            bends.append((p[i] - back * d[i - 1], p[i] + back * d[i], p[i] - back * d[i - 1] + radii[i - 1] * left * n[i - 1]))

        def point(v):
            return occ.addPoint(float(v[0]), 0.0, float(v[1]))

        def face(side):  # one face of the sheet from its first end to its last: its points, and each arc's centre after it
            walk = [(p[0] + side * thickness / 2 * n[0], None)]
            for k, (first, then, centre) in enumerate(bends):
                walk += [(first + side * thickness / 2 * n[k], None), (then + side * thickness / 2 * n[k + 1], centre)]
            return walk + [(p[-1] + side * thickness / 2 * n[-1], None)]

        top, bottom = face(1.0), face(-1.0)
        # round the outline: along the top face, across the last end, back along the bottom face, across the first end
        walk = top + [(q, None) for q, _ in bottom[-1:]]
        for k in range(len(bottom) - 1, 0, -1):
            walk.append((bottom[k - 1][0], bottom[k][1]))
        tags = [point(q) for q, _ in walk]
        curves = []
        for k in range(len(walk)):
            centre = walk[(k + 1) % len(walk)][1]
            if centre is None:
                curves.append(occ.addLine(tags[k], tags[(k + 1) % len(walk)]))
            else:
                middle = point(centre)
                curves.append(occ.addCircleArc(tags[k], middle, tags[(k + 1) % len(walk)]))
                occ.remove([(0, middle)])
        occ.extrude([(2, occ.addPlaneSurface([occ.addCurveLoop(curves)]))], 0, length, 0)
    return build


def overhanging_wall(occ):
    # a 40 mm wide wall standing on an 80 mm side and running 20 mm past its end: part of a side of each
    occ.addRectangle(0, 0, 0, 80, 60)
    wall = occ.addRectangle(0, 0, 0, 40, 30)
    occ.rotate([(2, wall)], 0, 0, 0, 1, 0, 0, math.pi / 2)
    occ.translate([(2, wall)], 60, 60, 0)
    occ.fragment(occ.getEntities(2), [])


def test_walls_meeting_along_part_of_a_side_of_each_say_why(tmp_path):
    assert rebuild(surfaces(tmp_path, "over", overhanging_wall)).reasons == (
        "Its walls meet along part of a side of each, and a flange stands along a whole side of its own today",)


def test_a_wall_on_part_of_a_side_is_a_flange_by_its_length_and_its_middle_along_that_side(tmp_path):
    # ADR-0226 amendment 7: a 40 mm wall standing on the middle of the base's 80 mm side is a flange 40 long, centred on that side
    found = surfaces(tmp_path, "short", short_wall)
    rebuilt = rebuild(found)
    assert rebuilt.reasons == ()
    assert rebuilt.description["sizes"] == {"width_mm": 60.0, "length_mm": 80.0, "flange_height_mm": 30.0, "flange_angle_degrees": 90.0,
                                            "flange_length_mm": 40.0}
    flange = next(m for m in rebuilt.description["moves"] if m["move"] == "flange")
    assert (flange["length_mm"], flange["along_mm"]) == ({"size": "flange_length_mm"}, {"size": "length_mm", "times": 0.5})
    assert prove(rebuilt.description, rebuilt.motion, found, tmp_path / "again.step") == (True, [])


def tab_part(*flanges, holes=()):
    moves = [{"id": "plate", "move": "sheet", "outline": {"is": "rectangle", "width_mm": 120, "length_mm": 200}}]
    for ident, length, along, bend, at in flanges:
        moves.append({"id": ident, "move": "flange", "on": {"wall": "plate", "edge_at_mm": at}, "height_mm": 50, "angle_degrees": 90,
                      "side": "a", "length_mm": length, "along_mm": along} | ({"bend_radius_mm": bend} if bend else {}))
    moves += [{"id": f"h{k}", "move": "cutout", "in": inside, "shape": {"is": "round", "diameter_mm": 8}, "at_mm": at}
              for k, (inside, at) in enumerate(holes)]
    return {"schema": "anisotropy.drawn-part.v2", "moves": moves}


FAR = [60, 200, 0]  # a point on the plate's far side, which runs along x from 0 to 120


@pytest.mark.parametrize("flip", [False, True])
@pytest.mark.parametrize("recipe, sizes, places", [
    (tab_part(("tab", 40, 45, None, FAR)), {"flange_length_mm": 40.0, "flange_along_mm": 45.0}, [{"size": "flange_along_mm"}]),
    (tab_part(("tab", 40, 100, 3, FAR)), {"flange_length_mm": 40.0, "bend_radius_mm": 3.0},
     [{"size": "flange_length_mm", "times": -0.5, "plus": {"size": "width_mm"}}]),
    (tab_part(("one", 30, 15, 3, FAR), ("two", 30, 60, 3, FAR), holes=[("two", [15, 25])]),
     {"flanges_length_mm": 30.0, "bend_radius_mm": 3.0, "hole_diameter_mm": 8.0},
     [{"size": "flanges_length_mm", "times": 0.5}, {"size": "width_mm", "times": 0.5}]),
])
def test_tabs_are_rebuilt_by_their_length_and_place_wherever_and_whichever_face_up_the_file_lies(tmp_path, flip, recipe, sizes, places):
    # off the middle, a place of its own; at the end of the side, the side less half its length; at the start, half its length;
    # centred, half the side. A hole centred along a tab is half the tab's length.
    found = drawn_file(tmp_path, "tabs", recipe, flip=flip)
    rebuilt = rebuild(found)
    assert rebuilt.reasons == ()
    got = rebuilt.description["sizes"]
    assert {k: got[k] for k in sizes} == sizes and got["width_mm"] == 120.0 and got["length_mm"] == 200.0
    assert [m["along_mm"] for m in rebuilt.description["moves"] if m["move"] == "flange"] == places
    assert prove(rebuilt.description, rebuilt.motion, found, tmp_path / "again.step") == (True, [])


def test_a_rebuilt_tab_stays_centred_or_at_its_end_when_a_size_changes(tmp_path):
    found = drawn_file(tmp_path, "tabs", tab_part(("one", 30, 15, 3, FAR), ("two", 30, 60, 3, FAR), ("three", 40, 100, None,
                                                                                                       [120, 100, 0])))
    rebuilt = rebuild(found)
    assert rebuilt.reasons == ()
    assert {k: v for k, v in rebuilt.description["sizes"].items() if "length" in k} == {"length_mm": 200.0, "flange_a_length_mm": 40.0,
                                                                                    "flanges_b_length_mm": 30.0}
    changed = {**rebuilt.description["sizes"], "width_mm": 180.0, "length_mm": 260.0, "flanges_b_length_mm": 50.0}
    drawn = part_recipe.draw_recipe(part_recipe.read_recipe({**rebuilt.description, "sizes": changed}), tmp_path / "wider.step")
    walls = {w["id"]: w for w in drawn.part_map["walls"]}
    mids = sorted(round(float(np.dot(walls[drawn.features[f"flange-{n}"]["wall"]]["centre_mm"], (1, 0, 0))), 6) for n in (1, 2, 3))
    assert len(walls) == 6 and mids == [25.0, 90.0, 180.0]  # at the start (half its new 50 mm), centred on 180, and on the side x = 180


def test_a_solid_tab_bent_with_reliefs_is_rebuilt_set_in_from_its_sheets_edge_with_its_reliefs_named(tmp_path):
    # a sheet-metal tab as a CAD program draws it: 2 mm sheet, the tab bent up 4 mm (at the mid-surface) along 80 mm of a 160 mm side,
    # a relief 1 mm wide cut 2 mm past the bend at each end of it, and the sheet beside it reaching the tab's outside face. At the
    # mid-surface the sheet is a 61 x 160 rectangle, the tab standing 1 mm in from its edge (half the thickness), its reliefs 1 mm
    # wide and 6 mm deep from where the walls meet drawn sharp (ADR-0226 amendment 12).
    prof = bent_profile([(60, 0), (0, 0), (0, 40)], [4.0], 2.0, 80.0)

    def build(occ):
        prof(occ)
        occ.synchronize()
        tab = occ.getEntities(3)
        plate = occ.addBox(-1, -40, -1, 61, 160, 2)
        cuts = [(3, occ.addBox(-2, y, -2, 8, 1, 4)) for y in (-1, 80)] + [(3, occ.addBox(-2, 0, -2, 6, 80, 4))]
        cut, _ = occ.cut([(3, plate)], cuts)
        occ.fuse(tab, cut)

    found, _ = solid(tmp_path, "tab", build)
    rebuilt = rebuild(found)
    assert rebuilt.reasons == ()
    assert rebuilt.description["sizes"] == {"width_mm": 61.0, "length_mm": 160.0, "flange_height_mm": 40.0, "flange_angle_degrees": 90.0,
                                            "flange_length_mm": 80.0, "bend_radius_mm": 4.0, "tab_inset_mm": 1.0, "relief_width_mm": 1.0,
                                            "relief_depth_mm": 6.0}
    assert rebuilt.description["moves"][0]["outline"]["is"] == "rectangle"
    assert rebuilt.notes[-1] == ("A tab stands 1 mm in from the edge of the sheet beside it, where the walls meet drawn sharp: half the "
                                 "wall's thickness, its outside face flush with that edge.")
    assert prove(rebuilt.description, rebuilt.motion, found, tmp_path / "again.step") == (True, [])
    # the reliefs made deeper and the tab longer, the part is drawn again with them
    changed = {**rebuilt.description["sizes"], "relief_depth_mm": 9.0, "flange_length_mm": 100.0}
    drawn = part_recipe.draw_recipe(part_recipe.read_recipe({**rebuilt.description, "sizes": changed}), tmp_path / "changed.step")
    plate = next(w for w in drawn.part_map["walls"] if w["id"] == drawn.features["plate"]["wall"])
    assert plate["area_mm2"] == pytest.approx(61 * 160 - 100 * 5 - 2 * 1 * 10)


@pytest.mark.parametrize("bottom", [6.0, 5.0])
def test_a_solid_tab_with_round_ended_reliefs_is_rebuilt_with_its_reliefs_obround(tmp_path, bottom):
    # the same CAD tab, its reliefs 2 mm wide and round-ended (Onshape's obround, Fusion's round): a half circle of radius 1 at the
    # bottom, `bottom` mm from where the walls meet drawn sharp (ADR-0226 amendment 13); at 5 mm the round starts where the bend
    # ends, 4 mm in, and the reliefs' straight sides stop there
    prof = bent_profile([(60, 0), (0, 0), (0, 40)], [4.0], 2.0, 80.0)

    def build(occ):
        prof(occ)
        occ.synchronize()
        tab = occ.getEntities(3)
        plate = occ.addBox(-1, -40, -1, 61, 160, 2)
        cuts = [(3, occ.addBox(-2, y, -2, bottom + 1, 2, 4)) for y in (-2, 80)] + [(3, occ.addBox(-2, 0, -2, 6, 80, 4))]
        cuts += [(3, occ.addCylinder(bottom - 1, y, -2, 0, 0, 4, 1)) for y in (-1, 81)]
        cut, _ = occ.cut([(3, plate)], cuts)
        occ.fuse(tab, cut)

    found, _ = solid(tmp_path, "round", build)
    rebuilt = rebuild(found)
    assert rebuilt.reasons == ()
    assert rebuilt.description["sizes"] == {"width_mm": 61.0, "length_mm": 160.0, "flange_height_mm": 40.0, "flange_angle_degrees": 90.0,
                                            "flange_length_mm": 80.0, "bend_radius_mm": 4.0, "tab_inset_mm": 1.0, "relief_width_mm": 2.0,
                                            "relief_depth_mm": bottom}
    assert rebuilt.description["moves"][1]["relief_shape"] == "obround"
    assert prove(rebuilt.description, rebuilt.motion, found, tmp_path / "again.step") == (True, [])


def cad_tabs(*tabs, shape=None):
    """A plate with tabs as a CAD program draws them: each (id, length, middle along the far side or None at its end, inset, relief
    (width, depth) or None, bend radius or None); `shape` the reliefs' shape where it is stated."""
    moves = [{"id": "plate", "move": "sheet", "outline": {"is": "rectangle", "width_mm": 120, "length_mm": 200}}]
    for ident, length, along, inset, relief, bend in tabs:
        move = {"id": ident, "move": "flange", "on": {"wall": "plate", "edge_at_mm": FAR}, "height_mm": 50, "angle_degrees": 90,
                "side": "a", "length_mm": length, "along_mm": along if along is not None else 120 - length / 2}
        move |= {"inset_mm": inset} if inset else {}
        move |= {"relief_width_mm": relief[0], "relief_depth_mm": relief[1]} if relief else {}
        move |= {"relief_shape": shape} if relief and shape else {}
        moves.append(move | ({"bend_radius_mm": bend} if bend else {}))
    return {"schema": "anisotropy.drawn-part.v2", "moves": moves}


@pytest.mark.parametrize("flip", [False, True])
@pytest.mark.parametrize("recipe, sizes", [
    (cad_tabs(("tab", 40, 45, 1, (1.5, 5), None)), {"tab_inset_mm": 1.0, "relief_width_mm": 1.5, "relief_depth_mm": 5.0}),
    (cad_tabs(("tab", 40, 45, 1, None, 3)), {"tab_inset_mm": 1.0, "bend_radius_mm": 3.0}),
    (cad_tabs(("tab", 40, 45, None, (2, 6), 3)), {"relief_width_mm": 2.0, "relief_depth_mm": 6.0, "bend_radius_mm": 3.0}),
    (cad_tabs(("tab", 40, 45, None, (3, 5), None)), {"relief_width_mm": 3.0, "relief_depth_mm": 5.0}),
    (cad_tabs(("tab", 40, None, 1, (1.5, 5), 3)), {"tab_inset_mm": 1.0, "relief_width_mm": 1.5, "relief_depth_mm": 5.0}),
    (cad_tabs(("tab", 40, None, 1, None, 3)), {"tab_inset_mm": 1.0, "flange_length_mm": 40.0}),
    (cad_tabs(("one", 30, 20, 1, (1, 5), 3), ("two", 30, 80, 2, (1, 6), 3)),
     {"tab_inset_a_mm": 1.0, "tab_inset_b_mm": 2.0, "relief_a_width_mm": 1.0, "relief_a_depth_mm": 5.0, "relief_b_width_mm": 1.0,
      "relief_b_depth_mm": 6.0}),
])
def test_tabs_set_in_and_relieved_are_rebuilt_by_their_inset_and_reliefs_whichever_face_up_the_file_lies(tmp_path, flip, recipe, sizes):
    # the sheet's outline is the rectangle each tab is set in from: its insets and reliefs sizes of their own, a letter each where
    # tabs differ; a tab run to the end of its side is relieved at its other end only, and set in, its corner moves in
    found = drawn_file(tmp_path, "tabs", recipe, flip=flip)
    rebuilt = rebuild(found)
    assert rebuilt.reasons == ()
    got = rebuilt.description["sizes"]
    assert {k: got[k] for k in sizes} == sizes and (got["width_mm"], got["length_mm"]) == (120.0, 200.0)
    assert not any(name.startswith("step_") for name in got) and rebuilt.description["moves"][0]["outline"]["is"] == "rectangle"
    assert prove(rebuilt.description, rebuilt.motion, found, tmp_path / "again.step") == (True, [])


@pytest.mark.parametrize("flip", [False, True])
@pytest.mark.parametrize("recipe", [
    cad_tabs(("tab", 40, 45, 1, (2, 6), 3), shape="obround"),
    cad_tabs(("tab", 40, 45, None, (3, 5), None), shape="obround"),
    cad_tabs(("tab", 40, None, 1, (2, 6), 3), shape="obround"),
    cad_tabs(("tab", 40, 45, 1, (2, 4), 3), shape="obround"),  # the round starts where the bend ends
])
def test_tabs_with_round_ended_reliefs_are_rebuilt_obround_whichever_face_up_the_file_lies(tmp_path, flip, recipe):
    found = drawn_file(tmp_path, "round", recipe, flip=flip)
    rebuilt = rebuild(found)
    assert rebuilt.reasons == ()
    move = recipe["moves"][1]
    got = rebuilt.description["sizes"]
    assert (got["relief_width_mm"], got["relief_depth_mm"]) == (move["relief_width_mm"], move["relief_depth_mm"])
    assert rebuilt.description["moves"][1]["relief_shape"] == "obround" and not any(name.startswith("step_") for name in got)
    assert prove(rebuilt.description, rebuilt.motion, found, tmp_path / "again.step") == (True, [])


def test_a_sheet_stepped_unevenly_beside_a_tab_keeps_its_own_corners(tmp_path):
    # beside one end of the tab the sheet steps out 1 mm, beside the other 2 mm: no one inset says both, so the outline is a polygon
    # of its own corners, as before amendment 12, and the tab stands on its side between the steps
    def build(occ):
        points = [(0, 0), (120, 0), (120, 202), (80, 202), (80, 200), (40, 200), (40, 201), (0, 201)]
        tags = [occ.addPoint(x, y, 0) for x, y in points]
        occ.addPlaneSurface([occ.addCurveLoop([occ.addLine(tags[k], tags[(k + 1) % len(tags)]) for k in range(len(tags))])])
        occ.addRectangle(40, 200, 0, 40, 50)
        occ.rotate([(2, occ.getEntities(2)[-1][1])], 40, 200, 0, 1, 0, 0, math.pi / 2)
        occ.fragment(occ.getEntities(2), [])

    found = surfaces(tmp_path, "uneven", build)
    rebuilt = rebuild(found)
    assert rebuilt.reasons == ()
    got = rebuilt.description["sizes"]
    assert rebuilt.description["moves"][0]["outline"]["is"] == "polygon" and not any(n.startswith(("tab_inset", "relief")) for n in got)
    assert prove(rebuilt.description, rebuilt.motion, found, tmp_path / "again.step") == (True, [])


def test_tabs_read_as_set_in_that_leave_the_part_unread_are_read_again_as_the_outlines_own_corners(tmp_path, monkeypatch):
    # whatever stops a part read with its tabs set in, it is read again as it was before amendment 12 rather than not at all
    from anisotropy_fea import part_rebuild

    found = drawn_file(tmp_path, "tab", cad_tabs(("tab", 40, 45, 1, (1.5, 5), 3)))
    standing = part_rebuild._standing

    def refusing(*args, **kwargs):
        if len(args) > 5 and args[5]:
            raise part_rebuild._NotRead("a reading this test refuses")
        return standing(*args, **kwargs)

    monkeypatch.setattr(part_rebuild, "_standing", refusing)
    rebuilt = rebuild(found)
    assert rebuilt.reasons == () and rebuilt.description["moves"][0]["outline"]["is"] == "polygon"
    assert prove(rebuilt.description, rebuilt.motion, found, tmp_path / "again.step") == (True, [])


def test_a_flanges_hole_is_placed_along_it_and_up_it(tmp_path):
    # ADR-0226 amendment 6: the wall standing on the base keeps its hole, placed in its own axes: along the edge it stands on, from the
    # end that edge runs from, and up from that edge; here centred both ways, so it follows the base's length and the flange's height
    found = surfaces(tmp_path, "holed", two_holed_walls)
    rebuilt = rebuild(found)
    assert rebuilt.reasons == ()
    assert rebuilt.description["sizes"] == pytest.approx({
        "width_mm": 60.0, "length_mm": 80.0, "hole_b_diameter_mm": 8.0, "hole_b_x_mm": 40.0, "hole_b_y_mm": 20.0, "hole_b_count": 2,
        "hole_b_pitch_mm": 40.0, "flange_height_mm": 40.0, "flange_angle_degrees": 90.0, "hole_a_diameter_mm": 10.0})
    flange_hole = next(m for m in rebuilt.description["moves"] if m["move"] == "cutout" and m["in"] == "flange-1")
    assert flange_hole["at_mm"] == [{"size": "length_mm", "times": 0.5}, {"size": "flange_height_mm", "times": 0.5}]  # centred both ways
    assert prove(rebuilt.description, rebuilt.motion, found, tmp_path / "again.step") == (True, [])


L_HOLED = {"schema": "anisotropy.drawn-part.v2", "moves": [
    {"id": "base", "move": "sheet", "outline": {"is": "rectangle", "width_mm": 60, "length_mm": 80}},
    {"id": "base-holes", "move": "cutout", "in": "base", "shape": {"is": "round", "diameter_mm": 8}, "at_mm": [30, 20],
     "repeat": {"count": 2, "step_mm": [0, 40]}},
    {"id": "leg", "move": "flange", "on": {"wall": "base", "edge_at_mm": [60, 40, 0]}, "height_mm": 40, "angle_degrees": 90, "side": "a"},
    {"id": "leg-holes", "move": "cutout", "in": "leg", "shape": {"is": "round", "diameter_mm": 8}, "at_mm": [20, 25],
     "repeat": {"count": 2, "step_mm": [40, 0]}},
    {"id": "leg-slot", "move": "cutout", "in": "leg", "shape": {"is": "slot", "length_mm": 16, "width_mm": 6, "angle_degrees": 90},
     "at_mm": [40, 20]}]}


@pytest.mark.parametrize("flip, bend", [(False, None), (True, None), (False, 3)])
def test_an_l_bracket_with_holes_in_both_legs_is_rebuilt_whichever_face_is_up_and_bent_or_sharp(tmp_path, flip, bend):
    # the leg has more holes (two and a slot, drawn a quarter circle at a time), so it is the base; the plate is a flange on it
    moves = [({**m, "bend_radius_mm": bend} if m["id"] == "leg" and bend else m) for m in L_HOLED["moves"]]
    found = drawn_file(tmp_path, "l", {**L_HOLED, "moves": moves}, flip=flip)
    rebuilt = rebuild(found)
    assert rebuilt.reasons == ()
    sizes = rebuilt.description["sizes"]
    assert {k: sizes[k] for k in ("width_mm", "length_mm", "flange_height_mm", "hole_diameter_mm", "slot_length_mm", "slot_width_mm",
                                  "hole_2_along_mm", "hole_2_count")} == {
        "width_mm": 40.0, "length_mm": 80.0, "flange_height_mm": 60.0, "hole_diameter_mm": 8.0, "slot_length_mm": 16.0,
        "slot_width_mm": 6.0, "hole_2_along_mm": 20.0, "hole_2_count": 2}
    assert sizes.get("bend_radius_mm") == bend
    in_flange = next(m for m in rebuilt.description["moves"] if m["move"] == "cutout" and m["in"] == "flange-1")
    assert in_flange["at_mm"][1] == {"size": "flange_height_mm", "times": 0.5}
    assert in_flange["repeat"]["step_mm"] == [{"size": "hole_1_pitch_mm"}, 0]  # the plate's holes 40 apart, as the leg's are
    assert prove(rebuilt.description, rebuilt.motion, found, tmp_path / "again.step") == (True, [])


def drilled(build, holes):
    """A solid built by `build` drilled through by cylinders: (diameter, a point on its axis before the part, its axis's length)."""
    def made(occ):
        build(occ)
        occ.synchronize()
        occ.cut(occ.getEntities(3), [(3, occ.addCylinder(*start, *axis, d / 2)) for d, start, axis in holes])
    return made


def test_a_solid_bent_l_drilled_through_both_legs_is_rebuilt_with_its_holes_on_its_mid_surface(tmp_path):
    holes = [(8, (30, y, -5), (0, 0, 10)) for y in (20, 60)] + [(6, (-5, y, 25), (10, 0, 0)) for y in (20, 40, 60)]
    found, _ = solid(tmp_path, "drilled", drilled(bent_profile([(60, 0), (0, 0), (0, 40)], [4], 2.0, 80.0), holes))
    rebuilt = rebuild(found)
    assert rebuilt.reasons == ()
    assert rebuilt.description["sizes"] == pytest.approx({
        "width_mm": 40.0, "length_mm": 80.0, "hole_b_diameter_mm": 6.0, "hole_b_x_mm": 25.0, "hole_b_y_mm": 20.0, "hole_b_count": 3,
        "hole_b_pitch_mm": 20.0, "flange_height_mm": 60.0, "flange_angle_degrees": 90.0, "bend_radius_mm": 4.0, "hole_a_diameter_mm": 8.0,
        "hole_a_along_mm": 20.0, "hole_a_count": 2, "hole_a_pitch_mm": 40.0})
    assert prove(rebuilt.description, rebuilt.motion, found, tmp_path / "again.step") == (True, [])


def test_a_solid_bent_l_is_its_mid_surface_drawn_sharp_and_its_bend_a_radius(tmp_path):
    # ADR-0226 amendment 5: the L bent 3 mm inside and 5 mm outside from 2 mm sheet is, at its mid-surface, a 59 mm leg and a 39 mm
    # flange meeting where they would drawn sharp, joined by a bend 4 mm in radius
    found, _ = solid(tmp_path, "bent", bent_l)
    rebuilt = rebuild(found)
    assert rebuilt.reasons == ()
    assert rebuilt.description["sizes"] == pytest.approx({"width_mm": 59.0, "length_mm": 80.0, "flange_height_mm": 39.0,
                                                          "flange_angle_degrees": 90.0, "bend_radius_mm": 4.0})
    assert rebuilt.notes == ("The file's wall is 2 mm thick. The sizes are its mid-surface's: the layup gives the thickness.",
                             "Its bends' radius is taken at the middle of the wall's thickness: 4 mm, 1 mm more than inside the bend and 1 "
                             "mm less than outside it.")
    assert prove(rebuilt.description, rebuilt.motion, found, tmp_path / "again.step") == (True, [])
    # the solid read at its mid-surface is a surface model's map: three walls, each edge one piece of its outline, the bend between
    mid = part_recipe.as_mid_surface(found)
    assert [body["is"] for body in mid["bodies"]] == ["surfaces"]
    bend = next(wall for wall in mid["walls"] if wall["shape"]["is"] == "curved one way")
    assert bend["shape"]["radius_mm"] == [4.0, 4.0] and len(bend["edges"]) == 4
    assert sorted(len(wall["edges"]) for wall in mid["walls"]) == [4, 4, 4]


@pytest.mark.parametrize("name, points, radii, thickness, expected", [
    # a lipped channel: a 60 mm web, 30 mm sides, 10 mm lips turned in, every bend 3 mm at the mid-surface (2 inside, 4 outside)
    ("lipped", [(10, 30), (0, 30), (0, 0), (60, 0), (60, 30), (50, 30)], [3, 3, 3, 3], 2.0,
     {"width_mm": 60.0, "length_mm": 400.0, "flanges_a_height_mm": 30.0, "flanges_a_angle_degrees": 90.0, "flanges_b_height_mm": 10.0,
      "flanges_b_angle_degrees": 90.0, "bend_radius_mm": 3.0}),
    # a Z of 1.6 mm sheet, its two bends of two radii: a letter each, in the order the flanges are built
    ("zed", [(-25, 0), (0, 0), (0, 50), (20, 50)], [4, 2.5], 1.6,
     {"width_mm": 50.0, "length_mm": 400.0, "flange_a_height_mm": 25.0, "flange_a_angle_degrees": 90.0, "flange_b_height_mm": 20.0,
      "flange_b_angle_degrees": 90.0, "bend_a_radius_mm": 4.0, "bend_b_radius_mm": 2.5}),
    # a hat whose sides lean out: its crown the base, its sides and feet each a family, all bent 5 mm
    ("hat", [(-20, 0), (0, 0), (10, 30), (50, 30), (60, 0), (80, 0)], [5, 5, 5, 5], 2.0,
     {"width_mm": 40.0, "length_mm": 400.0, "flanges_a_height_mm": math.hypot(10, 30), "flanges_a_angle_degrees": 71.5651,
      "flanges_b_height_mm": 20.0, "flanges_b_angle_degrees": 71.5651, "bend_radius_mm": 5.0}),
])
def test_a_solid_bent_sheet_is_rebuilt_as_flanges_drawn_sharp_with_its_bends_radii(tmp_path, name, points, radii, thickness, expected):
    found, _ = solid(tmp_path, name, bent_profile(points, radii, thickness, 400.0))
    rebuilt = rebuild(found)
    assert rebuilt.reasons == ()
    assert rebuilt.description["sizes"] == pytest.approx(expected, abs=1e-3)
    flanges = [move for move in rebuilt.description["moves"] if move["move"] == "flange"]
    assert all(move["bend_radius_mm"]["size"].startswith("bend_") for move in flanges)
    assert prove(rebuilt.description, rebuilt.motion, found, tmp_path / "again.step") == (True, [])
    # a bend's radius is a size like any other: changed, the part is drawn again with the same walls and joins
    radius = next(n for n in expected if n.startswith("bend_"))
    larger = {**rebuilt.description["sizes"], radius: rebuilt.description["sizes"][radius] + 1.0}
    drawn = part_recipe.draw_recipe(part_recipe.read_recipe({**rebuilt.description, "sizes": larger}), tmp_path / "larger.step")
    assert len(drawn.part_map["walls"]) == len(found["walls"])


BENT = {"schema": "anisotropy.drawn-part.v2", "sizes": {"web_mm": 60, "long_mm": 400, "side_mm": 30, "lip_mm": 10, "square_degrees": 90,
                                                        "bend_mm": 3, "lip_bend_mm": 1.5}, "moves": [
    {"id": "web", "move": "sheet", "outline": {"is": "rectangle", "width_mm": {"size": "web_mm"}, "length_mm": {"size": "long_mm"}}},
    {"id": "left", "move": "flange", "on": {"wall": "web", "edge_at_mm": [0, 200, 0]}, "height_mm": {"size": "side_mm"},
     "angle_degrees": {"size": "square_degrees"}, "side": "a", "bend_radius_mm": {"size": "bend_mm"}},
    {"id": "right", "move": "flange", "on": {"wall": "web", "edge_at_mm": [60, 200, 0]}, "height_mm": {"size": "side_mm"},
     "angle_degrees": {"size": "square_degrees"}, "side": "a", "bend_radius_mm": {"size": "bend_mm"}},
    {"id": "left-lip", "move": "flange", "on": {"wall": "left", "edge_at_mm": [0, 200, 30]}, "height_mm": {"size": "lip_mm"},
     "angle_degrees": {"size": "square_degrees"}, "side": "b", "bend_radius_mm": {"size": "lip_bend_mm"}},
    {"id": "right-lip", "move": "flange", "on": {"wall": "right", "edge_at_mm": [60, 200, 30]}, "height_mm": {"size": "lip_mm"},
     "angle_degrees": {"size": "square_degrees"}, "side": "a", "bend_radius_mm": {"size": "lip_bend_mm"}}]}


def test_a_bent_part_drawn_as_surfaces_is_rebuilt_as_the_description_it_was_drawn_from(tmp_path):
    # a lipped channel, its sides bent 3 mm round and its lips 1.5 mm, sent as surfaces turned anywhere and the other face up
    found = drawn_file(tmp_path, "bent", BENT, flip=True)
    answer = rebuild_part(found, tmp_path / "again.step")
    assert answer["rebuilt"], answer["why_not"]
    assert {s["name"]: s["value"] for s in answer["sizes"]} == {
        "width_mm": 60.0, "length_mm": 400.0, "flanges_a_height_mm": 30.0, "flanges_a_angle_degrees": 90.0, "flanges_b_height_mm": 10.0,
        "flanges_b_angle_degrees": 90.0, "bend_a_radius_mm": 3.0, "bend_b_radius_mm": 1.5}
    assert answer["notes"] == ["Its bends' radius is the radius of the surface drawn, the middle of the wall's thickness."]


# --- walls standing on each other: one section swept along a length (ADR-0226 amendment 15) -------------------------------------------


def _s(name, times=None, plus=None):
    ref = {"size": name}
    if times is not None:
        ref["times"] = times
    if plus is not None:
        ref["plus"] = plus
    return ref


def swept(sizes, main, *branches):
    """A part of one section swept along x, as another CAD program would draw it: its walls the segments of polylines, each branch
    standing on one before it."""
    return {"schema": "anisotropy.drawn-part.v2", "sizes": {**sizes, "long_mm": sizes.get("long_mm", 400)},
            "moves": [{"id": "beam", "move": "profile", "section_mm": main, "branches_mm": list(branches), "length_mm": _s("long_mm"),
                       "along": "x"}]}


WING_BOX = swept({"w_mm": 300, "h_mm": 60, "in_mm": 30, "long_mm": 800}, [[0, 0], [_s("w_mm"), 0]],
                 [[_s("in_mm"), 0], [_s("in_mm"), _s("h_mm")]],
                 [[_s("w_mm", plus=_s("in_mm", -1)), 0], [_s("w_mm", plus=_s("in_mm", -1)), _s("h_mm")]],
                 [[0, _s("h_mm")], [_s("w_mm"), _s("h_mm")]])
SECTIONS = [
    pytest.param(WING_BOX, {"width_mm": 300, "height_mm": 60, "length_mm": 800, "step_x1_mm": 30}, id="wing box, skins past its spars"),
    pytest.param(swept({"b_mm": 80, "h_mm": 120, "long_mm": 600}, [[0, 0], [_s("b_mm"), 0]],
                       [[_s("b_mm", 0.5), 0], [_s("b_mm", 0.5), _s("h_mm")]], [[0, _s("h_mm")], [_s("b_mm"), _s("h_mm")]]),
                 {"width_mm": 80, "height_mm": 120, "length_mm": 600}, id="I beam"),
    pytest.param(swept({"w_mm": 300, "h_mm": 25, "long_mm": 500, "a_mm": 40, "b_mm": 130, "c_mm": 240}, [[0, 0], [_s("w_mm"), 0]],
                       *[[[_s(k), 0], [_s(k), _s("h_mm")]] for k in ("a_mm", "b_mm", "c_mm")]),
                 {"width_mm": 300, "height_mm": 25, "length_mm": 500, "step_x1_mm": 40, "step_x2_mm": 130, "step_x3_mm": 240},
                 id="panel with three blades"),
    pytest.param(swept({"w_mm": 100, "h_mm": 30, "lip_mm": 12, "a_mm": 35}, [[0, 0], [_s("w_mm"), 0]],
                       [[_s("a_mm"), 0], [_s("a_mm"), _s("h_mm")], [_s("a_mm", plus=_s("lip_mm")), _s("h_mm")]]),
                 {"width_mm": 100, "height_mm": 30, "length_mm": 400, "step_x1_mm": 35, "step_x2_mm": 47}, id="lipped blade"),
    pytest.param(swept({"w_mm": 100, "h_mm": 30, "a_mm": 35, "lean_mm": 17.3205}, [[0, 0], [_s("w_mm"), 0]],
                       [[_s("a_mm"), 0], [_s("a_mm", plus=_s("lean_mm")), _s("h_mm")]]),
                 {"width_mm": 100, "height_mm": 30, "length_mm": 400, "step_x1_mm": 35, "step_x2_mm": 52.3205}, id="leaning blade"),
    # amendment 17: a wall drawn in two pieces where a wall stands between them, as a surface model drawn for meshing draws it
    pytest.param(swept({"b_mm": 80, "h_mm": 120, "long_mm": 600}, [[0, 0], [_s("b_mm", 0.5), 0], [_s("b_mm"), 0]],
                       [[_s("b_mm", 0.5), 0], [_s("b_mm", 0.5), _s("h_mm")]], [[0, _s("h_mm")], [_s("b_mm", 0.5), _s("h_mm")], [_s("b_mm"), _s("h_mm")]]),
                 {"width_mm": 80, "height_mm": 120, "length_mm": 600}, id="I beam, its flanges in two pieces at its web"),
    pytest.param(swept({"w_mm": 100, "h_mm": 30, "a_mm": 35, "lean_mm": 17.3205}, [[0, 0], [_s("a_mm"), 0], [_s("w_mm"), 0]],
                       [[_s("a_mm"), 0], [_s("a_mm", plus=_s("lean_mm")), _s("h_mm")]]),
                 {"width_mm": 100, "height_mm": 30, "length_mm": 400, "step_x1_mm": 35, "step_x2_mm": 52.3205},
                 id="leaning blade, its skin in two pieces at it"),
    pytest.param(swept({"w_mm": 200, "h_mm": 30, "d_mm": 20, "a_mm": 50, "b_mm": 150}, [[0, 0], [_s("w_mm"), 0]],
                       [[_s("a_mm"), 0], [_s("a_mm"), _s("h_mm")]], [[_s("b_mm"), 0], [_s("b_mm"), _s("d_mm", -1)]]),
                 {"width_mm": 200, "height_mm": 50, "length_mm": 400, "step_x1_mm": 50, "step_z1_mm": 20}, id="blades on both faces"),
]


@pytest.mark.parametrize("flip", [False, True])
@pytest.mark.parametrize("recipe, sizes", SECTIONS)
def test_walls_standing_on_each_other_are_one_section_swept_along_its_length_wherever_the_file_lies(tmp_path, flip, recipe, sizes):
    # the section's places are sizes from the corner where x and z are least: x across, z from the wall most walls stand on toward
    # them, y along the length; a place half way across is half the width, a place as far in from the far side as one from the near
    # side is the width less it; the description is the same whichever way the file was turned
    found = drawn_file(tmp_path, "beam", recipe, flip=flip)
    rebuilt = rebuild(found)
    assert rebuilt.reasons == ()
    assert rebuilt.description["sizes"] == pytest.approx(sizes)
    (move,) = rebuilt.description["moves"]
    assert (move["id"], move["move"], move["along"], len(move["branches_mm"])) == ("section", "profile", "y", len(recipe["moves"][0]["branches_mm"]))
    assert prove(rebuilt.description, rebuilt.motion, found, tmp_path / "again.step") == (True, [])


def test_a_rebuilt_wing_box_moves_both_spars_by_their_one_inset_and_its_skins_by_its_height(tmp_path):
    found = drawn_file(tmp_path, "box", WING_BOX)
    rebuilt = rebuild(found)
    (move,) = rebuilt.description["moves"]
    assert move["branches_mm"][1][0][0] == {"size": "width_mm", "plus": {"size": "step_x1_mm", "times": -1}}  # the rear spar's place
    changed = {**rebuilt.description["sizes"], "step_x1_mm": 50.0, "height_mm": 70.0}
    drawn = part_recipe.draw_recipe(part_recipe.read_recipe({**rebuilt.description, "sizes": changed}), tmp_path / "moved.step")
    centres = {f: drawn.features[f]["centre_mm"] for f in ("section.1", "section.2", "section.3", "section.4")}
    assert centres == pytest.approx({"section.1": [150, 400, 0], "section.2": [50, 400, 35], "section.3": [250, 400, 35],
                                     "section.4": [150, 400, 70]})


def short_blade(occ):
    # a 30 mm blade standing on a 100 x 400 skin along half its length
    occ.addRectangle(0, 0, 0, 100, 400)
    blade = occ.addRectangle(0, 0, 0, 200, 30)
    occ.rotate([(2, blade)], 0, 0, 0, 1, 0, 0, math.pi / 2)
    occ.rotate([(2, blade)], 0, 0, 0, 0, 0, 1, math.pi / 2)
    occ.translate([(2, blade)], 50, 100, 0)


def holed_blade(occ):
    # a blade along the whole skin, with a lightening hole
    occ.addRectangle(0, 0, 0, 100, 400)
    blade = occ.addRectangle(0, 0, 0, 400, 30)
    occ.cut([(2, blade)], [(2, occ.addDisk(200, 15, 0, 8, 8))])
    occ.rotate(occ.getEntities(2)[-1:], 0, 0, 0, 1, 0, 0, math.pi / 2)
    occ.rotate(occ.getEntities(2)[-1:], 0, 0, 0, 0, 0, 1, math.pi / 2)
    occ.translate(occ.getEntities(2)[-1:], 50, 0, 0)


def boxed_web(occ):
    # a closed box of four walls meeting at corners, a web standing inside it from its floor to its lid
    for x, y, z, dx, dz in ((0, 0, 0, 100, 0), (0, 0, 40, 100, 0), (0, 0, 0, 0, 40), (100, 0, 0, 0, 40), (50, 0, 0, 0, 40)):
        tags = [occ.addPoint(*p) for p in ((x, y, z), (x + dx, y, z + dz), (x + dx, 300, z + dz), (x, 300, z))]
        occ.addPlaneSurface([occ.addCurveLoop([occ.addLine(tags[k], tags[(k + 1) % 4]) for k in range(4)])])


def two_boxes(occ):
    # two closed boxes side by side, a web between them standing inside a wall of each
    for x, z, dx, dz in ((0, 0, 100, 0), (0, 40, 100, 0), (0, 0, 0, 40), (100, 0, 0, 40), (200, 0, 100, 0), (200, 40, 100, 0),
                         (200, 0, 0, 40), (300, 0, 0, 40), (100, 20, 100, 0)):
        tags = [occ.addPoint(*p) for p in ((x, 0, z), (x + dx, 0, z + dz), (x + dx, 300, z + dz), (x, 300, z))]
        occ.addPlaneSurface([occ.addCurveLoop([occ.addLine(tags[k], tags[(k + 1) % 4]) for k in range(4)])])


def solid_tee(occ):
    occ.fuse([(3, occ.addBox(0, 0, 0, 100, 400, 2))], [(3, occ.addBox(49, 0, 2, 2, 400, 30))])


def finned_tube(occ):
    # a tube 40 mm across, 1.5 mm thick, a fin 3 mm thick standing on it along its length, in one solid
    tube, _ = occ.cut([(3, occ.addCylinder(0, 0, 0, 300, 0, 0, 20))], [(3, occ.addCylinder(-1, 0, 0, 302, 0, 0, 18.5))])
    occ.fuse(tube, [(3, occ.addBox(0, -1.5, 19, 300, 3, 40))])


def welded_tee(occ):
    # a 4 mm flange 60 wide, a 2 mm web 30 tall standing on it 11 mm from one side: a machined T, its walls of two thicknesses
    occ.fuse([(3, occ.addBox(0, 0, 0, 400, 60, 4))], [(3, occ.addBox(0, 10, 4, 400, 2, 30))])


def machined_i(occ):
    # flanges 60 wide and 6 thick, a 4 mm web between them, 100 deep and 500 long
    occ.fuse([(3, occ.addBox(0, 0, 0, 500, 60, 6))], [(3, occ.addBox(0, 28, 6, 500, 4, 88)), (3, occ.addBox(0, 0, 94, 500, 60, 6))])


def extruded_box(occ, web=False):
    # a box 100 x 40 outside, 3 mm walls, 400 long; with a 3 mm web half way across, two cells
    inside = [(0, 3, 3, 400, 94, 34)] if not web else [(0, 3, 3, 400, 45.5, 34), (0, 51.5, 3, 400, 45.5, 34)]
    occ.cut([(3, occ.addBox(0, 0, 0, 400, 100, 40))], [(3, occ.addBox(*box)) for box in inside])


def welded_channel(occ):
    # a floor 80 wide and two walls 43 tall, 3 mm thick, 300 long: a channel welded or machined
    occ.fuse([(3, occ.addBox(0, 0, 0, 300, 80, 3))], [(3, occ.addBox(0, 0, 3, 300, 3, 40)), (3, occ.addBox(0, 77, 3, 300, 3, 40))])


def holed_tee(occ):
    # solid_tee with an 8 mm hole through its flange, 20 mm from one side and 100 from one end
    tee, _ = occ.fuse([(3, occ.addBox(0, 0, 0, 400, 60, 3))], [(3, occ.addBox(0, 28.5, 3, 400, 3, 30))])
    occ.cut(tee, [(3, occ.addCylinder(100, 20, -1, 0, 0, 5, 4))])


def blades_both_faces(occ, below_at=78.5, above=(48.5,)):
    # a 3 mm skin 100 wide, 30 mm blades on its upper face and a 20 mm blade on its lower face at another place
    occ.fuse([(3, occ.addBox(0, 0, 0, 400, 100, 3))],
             [(3, occ.addBox(0, y, 3, 400, 3, 30)) for y in above] + [(3, occ.addBox(0, below_at, -20, 400, 3, 20))])


def solid_cross(occ, skin=3.0, blade=3.0, at=48.5, below=30.0, above=30.0):
    # a blade through a skin, one solid: the skin 100 wide, the blade `below` under it and `above` over it
    occ.fuse([(3, occ.addBox(0, 0, 0, 400, 100, skin))], [(3, occ.addBox(0, at, -below, 400, blade, below + skin + above))])


SHARP = "The sizes are their mid-surfaces', where the walls meet drawn sharp: the layup gives the thickness."
SOLID_WALLS = [  # amendment 19: each the part drawn sharp at its walls' mid-surfaces, its sizes, and its walls' thickness
    pytest.param(solid_tee, {"width_mm": 100, "height_mm": 31, "length_mm": 400}, "2", id="tee"),
    pytest.param(welded_tee, {"width_mm": 60, "height_mm": 32, "length_mm": 400, "step_x1_mm": 11}, "4 and 2", id="tee-off-middle"),
    pytest.param(machined_i, {"width_mm": 60, "height_mm": 94, "length_mm": 500}, "6 and 4", id="i-beam"),
    pytest.param(extruded_box, {"width_mm": 97, "height_mm": 37, "length_mm": 400}, "3", id="box"),
    pytest.param(lambda occ: extruded_box(occ, web=True), {"width_mm": 97, "height_mm": 37, "length_mm": 400}, "3", id="box-with-web"),
    pytest.param(welded_l, {"width_mm": 59, "length_mm": 80, "flange_height_mm": 39, "flange_angle_degrees": 90}, "2", id="angle"),
    pytest.param(welded_channel, {"width_mm": 77, "length_mm": 300, "flanges_height_mm": 41.5, "flanges_angle_degrees": 90}, "3",
                 id="channel"),
    pytest.param(holed_tee, {"width_mm": 60, "height_mm": 31.5, "length_mm": 400, "hole_diameter_mm": 8, "hole_along_mm": 300,
                             "hole_across_mm": 20}, "3", id="tee-with-a-hole"),
    # amendment 22 (ADR-0167 amendment 16): a skin stood on from both its faces at different places is measured whole
    pytest.param(blades_both_faces, {"width_mm": 100, "height_mm": 53, "length_mm": 400, "step_x1_mm": 20, "step_z1_mm": 21.5}, "3",
                 id="blades-on-both-faces"),
    pytest.param(lambda occ: blades_both_faces(occ, 48.5, (18.5, 78.5)),
                 {"width_mm": 100, "height_mm": 53, "length_mm": 400, "step_x1_mm": 20, "step_z1_mm": 21.5}, "3", id="two-over-one-under"),
    # amendment 22: a cross, the skin's two pieces and the blade's meeting round the block they share
    pytest.param(solid_cross, {"width_mm": 100, "height_mm": 63, "length_mm": 400}, "3", id="cross"),
    pytest.param(lambda occ: solid_cross(occ, skin=4, blade=2, at=29, below=18, above=40),
                 {"width_mm": 100, "height_mm": 62, "length_mm": 400, "step_x1_mm": 30, "step_z1_mm": 20}, "4 and 2", id="cross-off-middle"),
]


@pytest.mark.parametrize(("build", "sizes", "thick"), SOLID_WALLS)
def test_a_solid_of_flat_walls_meeting_sharp_is_rebuilt_at_their_mid_surfaces_drawn_sharp(tmp_path, build, sizes, thick):
    # amendment 19: a machined, extruded or welded part (a T, an I, a box, an angle, a channel), turned and shifted as a file from
    # anywhere is, rebuilt as the same part drawn as surfaces at its walls' mid-surfaces meeting sharp, and proved against the file
    found, _ = solid(tmp_path, "solid", build)
    answer = rebuild_part(found, tmp_path / "again.step")
    assert answer["rebuilt"], answer["why_not"]
    assert {s["name"]: s["value"] for s in answer["sizes"]} == pytest.approx(sizes)
    assert answer["notes"] == [f"The file's walls are {thick} mm thick. {SHARP}"]


def test_a_solid_cross_is_carried_as_the_surface_model_drawn_in_four_pieces(tmp_path):
    # amendment 22: each piece's side at the block is carried to the plane the other's two pieces share; the skin's pieces are then
    # joined smoothly where they meet, and the blade's, each carried side meeting the three other pieces, as a surface model's
    found, _ = solid(tmp_path, "cross", solid_cross, turned=None)
    mid = part_recipe.as_mid_surface(found)
    assert [body["is"] for body in mid["bodies"]] == ["surfaces"]
    joins = sorted((join["wall"], join["with"], join["is"], join["length_mm"]) for join in mid["wall_joins"])
    skin, blade = (sorted(w["id"] for w in mid["walls"] if abs(w["normal"][axis]) > 0.5) for axis in (2, 1))
    assert joins == sorted([(*skin, "smooth", 400.0), (*blade, "smooth", 400.0)]
                           + [(*sorted((one, two), key=lambda w: int(w[1:])), "corner", 400.0) for one in skin for two in blade])
    walls = {w["id"]: w for w in mid["walls"]}
    assert sorted(walls[skin[0]]["joins"]) == sorted([skin[1], *blade])
    for ident, wall in walls.items():
        (met,) = [edge["meets"] for edge in wall["edges"] if edge["meets"]]
        assert sorted(met) == sorted(set(walls) - {ident})
    assert sorted(walls[w]["area_mm2"] for w in walls) == pytest.approx([400 * 31.5, 400 * 31.5, 400 * 50, 400 * 50])


def test_a_side_at_two_walls_is_carried_only_to_the_plane_both_pieces_of_a_wall_through_it_share():
    z, y = np.asarray([0.0, 0.0, 1.0]), np.asarray([0.0, 1.0, 0.0])
    plane = {"W1": (z, np.asarray([0, 0, 1.5])), "W2": (z, np.asarray([0, 0, 1.5])), "W3": (y, np.asarray([0, 50.0, 0])),
             "W4": (y, np.asarray([0, 50.0, 0]))}
    cross = {("W1", 2): ["W3", "W4"], ("W2", 0): ["W3", "W4"], ("W3", 3): ["W1", "W2"], ("W4", 1): ["W1", "W2"]}
    assert part_recipe._crossed(cross, plane) == {"W1": ("W2",), "W2": ("W1",), "W3": ("W4",), "W4": ("W3",)}
    assert part_recipe._crossed({("W1", 2): ["W3"], ("W3", 3): ["W1"]}, plane) == {}  # a tee or a corner: no cross
    # the blade's two pieces in two planes, a side at three walls, a blade's piece standing on one skin piece alone
    assert part_recipe._crossed(cross, {**plane, "W4": (y, np.asarray([0, 52.0, 0]))}) is None
    assert part_recipe._crossed({**cross, ("W1", 2): ["W3", "W4", "W2"]}, plane) is None
    assert part_recipe._crossed({**cross, ("W4", 1): ["W1"]}, plane) is None


def test_walls_standing_on_each_other_that_are_no_one_section_say_why(tmp_path):
    assert rebuild(surfaces(tmp_path, "grid", blade_each_way)).reasons == (
        "Its walls are not one section swept along one length (each square to the section, two sides of each along the part), and a "
        "part whose walls stand on each other is rebuilt as such a section today",)
    assert rebuild(surfaces(tmp_path, "cells", two_boxes)).reasons == (
        "Its walls close round two cells at corners apart from each other, and a section is rebuilt with one closed polyline, its "
        "branches standing on it, today",)
    found, _ = solid(tmp_path, "finned", finned_tube)  # amendment 19: a solid's walls meet sharp, one of them not flat
    assert rebuild(found).reasons == (
        "Its walls W1 and W2 meet at a sharp corner in a solid, and such a solid is rebuilt where its walls are each flat, of one "
        "thickness and edged straight, and each two meet once, at a corner, one standing on the other inside its outline, or as a blade "
        "through a skin",)
    # amendment 17: a wall in two pieces is one wall of the section only where one wall stands between them
    assert rebuild(surfaces(tmp_path, "pieces", skin_in_pieces)).reasons == (
        "Its walls W1 and W2 run on from each other in one plane (one wall drawn in pieces) with no wall standing where they meet, which "
        "is not rebuilt yet",)
    # amendment 20: a cross rebuilds, but two blades leaning apart from where a skin's pieces meet are no cross
    assert rebuild(surfaces(tmp_path, "vee", vee_on_pieces)).reasons == (
        "More than one wall stands where its walls W1 and W2 run on from each other, which is not rebuilt yet",)


def skin_in_pieces(occ):
    # a skin drawn as two pieces side by side, and a blade standing on one of them away from where they meet
    occ.addRectangle(0, 0, 0, 50, 400)
    occ.addRectangle(50, 0, 0, 50, 400)
    blade = occ.addRectangle(0, 0, 0, 400, 30)
    occ.rotate([(2, blade)], 0, 0, 0, 1, 0, 0, math.pi / 2)
    occ.rotate([(2, blade)], 0, 0, 0, 0, 0, 1, math.pi / 2)
    occ.translate([(2, blade)], 75, 0, 0)


def crossed_skin(occ):
    # a skin drawn as two pieces with a blade standing on each face where they meet
    occ.addRectangle(0, 0, 0, 50, 400)
    occ.addRectangle(50, 0, 0, 50, 400)
    for z in (0, -30):
        blade = occ.addRectangle(0, 0, 0, 400, 30)
        occ.rotate([(2, blade)], 0, 0, 0, 1, 0, 0, math.pi / 2)
        occ.rotate([(2, blade)], 0, 0, 0, 0, 0, 1, math.pi / 2)
        occ.translate([(2, blade)], 50, 0, z)


def blade(occ, x, z, height, length=400):
    """A blade along y from 0, at x, from z up `height`."""
    made = occ.addRectangle(0, 0, 0, length, height)
    occ.rotate([(2, made)], 0, 0, 0, 1, 0, 0, math.pi / 2)
    occ.rotate([(2, made)], 0, 0, 0, 0, 0, 1, math.pi / 2)
    occ.translate([(2, made)], x, 0, z)


def vee_on_pieces(occ):
    # a skin drawn as two pieces with two blades leaning apart from where they meet
    occ.addRectangle(0, 0, 0, 50, 400)
    occ.addRectangle(50, 0, 0, 50, 400)
    for lean in (1, -1):
        made = occ.addRectangle(0, 0, 0, 400, 30)
        occ.rotate([(2, made)], 0, 0, 0, 1, 0, 0, math.pi / 2)
        occ.rotate([(2, made)], 0, 0, 0, 0, 0, 1, math.pi / 2)
        occ.rotate([(2, made)], 0, 0, 0, 0, 1, 0, lean * math.pi / 4)
        occ.translate([(2, made)], 50, 0, 0)


def whole_skin_crossed(occ):
    # a whole skin with a blade in two pieces, one standing on each face of it where the other stands
    occ.addRectangle(0, 0, 0, 100, 400)
    blade(occ, 50, 0, 30)
    blade(occ, 50, -30, 30)


def blade_through(x, below, above):
    def build(occ):  # a whole blade drawn through a whole skin
        occ.addRectangle(0, 0, 0, 100, 400)
        blade(occ, x, -below, below + above)
    return build


def skin_pieces_on_a_blade(occ):
    # a skin drawn as two pieces, each standing on a whole blade passing between them
    occ.addRectangle(0, 0, 0, 50, 400)
    occ.addRectangle(50, 0, 0, 50, 400)
    blade(occ, 50, -30, 60)


HALF_UP, HALF_ACROSS = _s("height_mm", 0.5), _s("width_mm", 0.5)


@pytest.mark.parametrize(("build", "sizes", "section", "branch"), [
    # all four pieces: each pair one polyline, crossing where both run straight on
    (crossed_skin, {"width_mm": 100, "height_mm": 60, "length_mm": 400},
     [[0, HALF_UP], [HALF_ACROSS, HALF_UP], [_s("width_mm"), HALF_UP]], [[HALF_ACROSS, 0], [HALF_ACROSS, HALF_UP], [HALF_ACROSS, _s("height_mm")]]),
    # a whole skin: the blade's two pieces one polyline running straight on through it
    (whole_skin_crossed, {"width_mm": 100, "height_mm": 60, "length_mm": 400},
     [[0, HALF_UP], [_s("width_mm"), HALF_UP]], [[HALF_ACROSS, 0], [HALF_ACROSS, HALF_UP], [HALF_ACROSS, _s("height_mm")]]),
    # the skin's pieces standing on a whole blade: the blade is the wall they stand on, so it is the section's base
    (skin_pieces_on_a_blade, {"width_mm": 60, "height_mm": 100, "length_mm": 400},
     [[0, HALF_UP], [_s("width_mm"), HALF_UP]], [[HALF_ACROSS, 0], [HALF_ACROSS, HALF_UP], [HALF_ACROSS, _s("height_mm")]]),
    # a whole blade through a whole skin, off its middle both ways: two places their own sizes
    (blade_through(30, 20, 40), {"width_mm": 100, "height_mm": 60, "length_mm": 400, "step_x1_mm": 30, "step_z1_mm": 20},
     [[0, _s("step_z1_mm")], [_s("width_mm"), _s("step_z1_mm")]], [[_s("step_x1_mm"), 0], [_s("step_x1_mm"), _s("height_mm")]]),
])
def test_a_cross_is_rebuilt_as_a_skin_and_a_blade_crossing_it_as_the_file_draws_them(tmp_path, build, sizes, section, branch):
    # ADR-0226 amendment 20: a blade crossing a skin, each whole or in two pieces where they cross, is the section the description
    # draws: the skin and the blade each one polyline, running straight on where it is drawn in two pieces; the file's part again
    found = surfaces(tmp_path, "cross", build)
    answer = rebuild_part(found, tmp_path / "again.step")
    assert answer["rebuilt"], answer["why_not"]
    assert {s["name"]: s["value"] for s in answer["sizes"]} == pytest.approx(sizes)
    (move,) = answer["description"]["moves"]
    assert (move["section_mm"], move["branches_mm"]) == (section, [branch])


def blade_each_way(occ):
    # a blade along a skin's length and a rib across it, standing apart: no one way every wall runs
    occ.addRectangle(0, 0, 0, 100, 400)
    blade(occ, 50, 0, 30)
    rib = occ.addRectangle(0, 0, 0, 40, 30)
    occ.rotate([(2, rib)], 0, 0, 0, 1, 0, 0, math.pi / 2)
    occ.translate([(2, rib)], 0, 200, 0)


def flush_blade(occ):
    # a blade standing on a skin from one of its ends, stopping 100 mm short of the other
    occ.addRectangle(0, 0, 0, 100, 400)
    blade(occ, 50, 0, 30, length=300)


def tee_running_out(occ):
    # a T stiffener, a blade 40 tall and a cap 40 wide on it, standing on a 200 x 400 skin from 50 to 300 along it
    occ.addRectangle(0, 0, 0, 200, 400)
    blade(occ, 100, 0, 40, length=250)
    occ.translate([(2, occ.getEntities(2)[-1][1])], 0, 50, 0)
    occ.addRectangle(80, 50, 40, 40, 250)


def machined_run_out(occ):
    # a 2 mm skin 100 x 400 with a 2 mm blade 30 tall machined on its middle from 100 to 300 along it
    occ.fuse([(3, occ.addBox(0, 0, 0, 100, 400, 2))], [(3, occ.addBox(49, 100, 2, 2, 200, 30))])


def angle_cut_back(occ):
    # an angle stiffener standing on a skin, its leg along the skin's whole length and its other leg cut back to half of it
    occ.addRectangle(0, 0, 0, 100, 400)
    blade(occ, 50, 0, 30)
    occ.addRectangle(50, 0, 30, 20, 200)


@pytest.mark.parametrize(("build", "sizes", "along"), [
    # a blade on the middle of a skin, as far short of each end: one size, the far place that size taken back from the length
    (short_blade, {"width_mm": 100, "height_mm": 30, "length_mm": 400, "step_y1_mm": 100},
     [[_s("step_y1_mm"), _s("length_mm", plus=_s("step_y1_mm", -1))]]),
    # from one end of the skin
    (flush_blade, {"width_mm": 100, "height_mm": 30, "length_mm": 400, "step_y1_mm": 300}, [[0, _s("step_y1_mm")]]),
    # a T stiffener running out: its blade and its cap along one part, two places their own sizes
    (tee_running_out, {"width_mm": 200, "height_mm": 40, "length_mm": 400, "step_x1_mm": 80, "step_y1_mm": 50, "step_y2_mm": 300},
     [[_s("step_y1_mm"), _s("step_y2_mm")], [_s("step_y1_mm"), _s("step_y2_mm")]]),
])
def test_a_wall_stopping_short_of_the_parts_ends_is_rebuilt_where_it_starts_and_ends_along_the_part(tmp_path, build, sizes, along):
    # ADR-0226 amendment 21: a stiffener running out on a skin, turned and shifted as a file from anywhere is, rebuilt as the section
    # with its branch along part of the length, each place where a wall starts or ends a size, and proved against the file
    found = surfaces(tmp_path, "runs-out", build)
    answer = rebuild_part(found, tmp_path / "again.step")
    assert answer["rebuilt"], answer["why_not"]
    assert {s["name"]: s["value"] for s in answer["sizes"]} == pytest.approx(sizes)
    (move,) = answer["description"]["moves"]
    assert move["branches_along_mm"] == along


def test_a_machined_stiffener_running_out_is_rebuilt_at_its_walls_mid_surfaces(tmp_path):
    # amendments 19 and 21: the solid's blade stops short of the skin's ends; at the mid-surfaces it stands from the skin's
    found, _ = solid(tmp_path, "machined", machined_run_out)
    answer = rebuild_part(found, tmp_path / "again.step")
    assert answer["rebuilt"], answer["why_not"]
    assert {s["name"]: s["value"] for s in answer["sizes"]} == pytest.approx(
        {"width_mm": 100, "height_mm": 31, "length_mm": 400, "step_y1_mm": 100})
    assert answer["notes"] == [f"The file's walls are 2 mm thick. {SHARP}"]


def test_walls_of_one_polyline_running_along_different_lengths_are_not_rebuilt_yet(tmp_path):
    # amendment 21: a polyline runs along one part of the length; an angle whose leg is cut back is said, never guessed
    reasons = rebuild(surfaces(tmp_path, "cut-back", angle_cut_back)).reasons
    assert len(reasons) == 1 and "run along different lengths of the part, which is not rebuilt yet" in reasons[0], reasons


def test_an_i_beam_drawn_for_meshing_with_its_flanges_in_two_pieces_at_its_web_is_rebuilt_as_one_section(tmp_path):
    # amendment 17: the library's I beam, each flange two walls running on from each other where the web stands, is the I beam the
    # description draws: each flange one polyline through the web's place, half the width across, the web a branch standing there
    path = Path(__file__).resolve().parents[2] / "library" / "fe-examples" / "i-beam-loaded-at-its-tip.step"
    answer = rebuild_part(part_map.read_part_map(path), tmp_path / "again.step")
    assert answer["rebuilt"], answer["why_not"]
    assert {s["name"]: s["value"] for s in answer["sizes"]} == {"width_mm": 20, "height_mm": 40, "length_mm": 200}
    half, height = _s("width_mm", 0.5), _s("height_mm")
    (move,) = answer["description"]["moves"]
    assert (move["section_mm"], move["branches_mm"]) == ([[0, 0], [half, 0], [_s("width_mm"), 0]],
                                                         [[[half, 0], [half, height]], [[0, height], [half, height], [_s("width_mm"), height]]])


def test_a_blades_lightening_hole_is_a_hole_in_its_wall_placed_along_the_part_and_across_it(tmp_path):
    # ADR-0226 amendment 16: a blade drawn by another CAD program with a hole through it half way along and half way up: the hole is
    # a cutout in the blade's wall of the section, each place half the size it is centred on
    answer = rebuild_part(surfaces(tmp_path, "holed", holed_blade), tmp_path / "again.step")
    assert answer["rebuilt"], answer["why_not"]
    assert {s["name"]: s["value"] for s in answer["sizes"]} == {"width_mm": 100, "height_mm": 30, "length_mm": 400, "hole_diameter_mm": 16}
    assert answer["description"]["moves"][1] == {
        "id": "hole", "move": "cutout", "in": "section.2", "shape": {"is": "round", "diameter_mm": {"size": "hole_diameter_mm"}},
        "at_mm": [{"size": "length_mm", "times": 0.5}, {"size": "height_mm", "times": 0.5}]}


def _holed_wing_box():
    """`WING_BOX` with three lightening holes in each spar, half way up, the first 100 mm from one end, and an access slot in its upper
    skin nearer the other end: alike across its section and up it, but not end to end."""
    half_up = _s("h_mm", 0.5)
    row = {"count": 3, "step_mm": [150, 0]}
    holes = [{"id": f"spar-{k}-holes", "move": "cutout", "in": f"beam.{k}", "shape": {"is": "round", "diameter_mm": 30},
              "at_mm": [100, half_up], "repeat": row} for k in (2, 3)]
    slot = {"id": "access", "move": "cutout", "in": "beam.4", "shape": {"is": "slot", "length_mm": 120, "width_mm": 50, "angle_degrees": 0},
            "at_mm": [600, _s("w_mm", 0.5)]}
    return {**WING_BOX, "moves": [*WING_BOX["moves"], *holes, slot]}


def test_a_wing_box_with_holes_in_its_spars_and_skin_is_rebuilt_alike_however_the_file_was_turned(tmp_path):
    # ADR-0226 amendment 16: a section alike both ways across it and up it is laid in the axes whose holes come first, so the file
    # turned end for end or upside down gives the same description; it is the file's part, and its holes move with the sizes
    recipe = _holed_wing_box()
    turns = [(TURNED, False), (TURNED, True), (((0.0, 0.0, 1.0), 180.0, (5.0, 6.0, 7.0)), False), (((0.0, 1.0, 0.0), 180.0, (0.0, 0.0, 0.0)), True)]
    found = [drawn_file(tmp_path, f"box-{n}", recipe, turned=turned, flip=flip) for n, (turned, flip) in enumerate(turns)]
    rebuilt = [rebuild(one) for one in found]
    assert all(r.reasons == () and r.description == rebuilt[0].description for r in rebuilt)
    sizes = rebuilt[0].description["sizes"]
    assert {k: sizes[k] for k in ("width_mm", "height_mm", "length_mm", "step_x1_mm", "hole_diameter_mm", "hole_1_along_mm",
                                   "hole_1_count", "hole_1_pitch_mm", "hole_2_count", "slot_length_mm", "slot_width_mm")} == {
        "width_mm": 300, "height_mm": 60, "length_mm": 800, "step_x1_mm": 30, "hole_diameter_mm": 30, "hole_1_along_mm": 100,
        "hole_1_count": 3, "hole_1_pitch_mm": 150, "hole_2_count": 3, "slot_length_mm": 120, "slot_width_mm": 50}
    holes = [m for m in rebuilt[0].description["moves"] if m["move"] == "cutout"]
    assert [m["at_mm"][1] for m in holes if m["shape"]["is"] == "round"] == [_s("height_mm", 0.5)] * 2  # half way up each spar
    for n, (one, again) in enumerate(zip(found, rebuilt, strict=True)):
        assert prove(again.description, again.motion, one, tmp_path / f"again-{n}.step") == (True, [])
    deeper = part_recipe.draw_recipe(part_recipe.read_recipe({**rebuilt[0].description, "sizes": {**sizes, "height_mm": 80.0}}),
                                     tmp_path / "deeper.step")
    skin = deeper.features[next(m["in"] for m in holes if m["shape"]["is"] == "slot")]["wall"]
    assert {round(f["centre_mm"][2], 6) for f in deeper.features.values() if f["is"] == "hole" and f["wall"] != skin} == {40.0}


def closed(sizes, main, *branches, cutouts=()):
    """A part of one section swept along x whose section closes round a cell (ADR-0226 amendment 18), as another CAD program would draw
    it: a box beam, a box with webs inside it or walls standing on it."""
    move = {"id": "box", "move": "profile", "section_mm": main, "length_mm": 400, "along": "x"}
    if branches:
        move["branches_mm"] = list(branches)
    return {"schema": "anisotropy.drawn-part.v2", "sizes": sizes, "moves": [move, *cutouts]}


BOX = [[0, 0], [300, 0], [300, 60], [0, 60], [0, 0]]
CELLS = [
    pytest.param(closed({}, BOX), {"width_mm": 300, "height_mm": 60, "length_mm": 400}, id="box beam"),
    pytest.param(closed({}, BOX, [[120, 0], [120, 60]]), {"width_mm": 300, "height_mm": 60, "length_mm": 400, "step_x1_mm": 120},
                 id="two cells, a web inside"),
    pytest.param(closed({}, [[0, 0], [120, 0], [300, 0], [300, 60], [120, 60], [0, 60], [0, 0]], [[120, 0], [120, 60]]),
                 {"width_mm": 300, "height_mm": 60, "length_mm": 400, "step_x1_mm": 120}, id="two cells, skins in pieces at the web"),
    pytest.param(closed({}, [[0, 0], [300, 0], [300, 40], [0, 60], [0, 0]]), {"width_mm": 300, "height_mm": 60, "length_mm": 400,
                                                                               "step_z1_mm": 20}, id="tapering box"),
    pytest.param(closed({}, BOX, [[50, 60], [50, 80]]), {"width_mm": 300, "height_mm": 80, "length_mm": 400, "step_x1_mm": 50,
                                                         "step_z1_mm": 60}, id="box with a blade on it"),
    pytest.param(closed({}, BOX, cutouts=[{"id": "hole", "move": "cutout", "in": "box.2", "shape": {"is": "round", "diameter_mm": 20},
                                           "at_mm": [200, 30]}]),
                 {"width_mm": 300, "height_mm": 60, "length_mm": 400, "hole_diameter_mm": 20}, id="box with a hole in a web"),
]


@pytest.mark.parametrize("flip", [False, True])
@pytest.mark.parametrize("recipe, sizes", CELLS)
def test_walls_closing_round_a_cell_are_one_closed_section_wherever_the_file_lies(tmp_path, flip, recipe, sizes):
    # ADR-0226 amendment 18: walls joined at corners round a cell are the section's one closed polyline, from its corner whose place
    # comes first; walls standing inside it or on it are its branches; the base a wall the others are square or parallel to, so a
    # tapering box lies on its square side; the description is the same whichever way the file was turned
    found = drawn_file(tmp_path, "box", recipe, flip=flip)
    rebuilt = rebuild(found)
    assert rebuilt.reasons == ()
    assert rebuilt.description["sizes"] == pytest.approx(sizes)
    move = rebuilt.description["moves"][0]
    assert move["section_mm"][0] == move["section_mm"][-1] and len(move.get("branches_mm", [])) == len(recipe["moves"][0].get("branches_mm", []))
    assert prove(rebuilt.description, rebuilt.motion, found, tmp_path / "again.step") == (True, [])


def test_a_box_with_a_web_inside_drawn_by_another_cad_program_is_a_closed_section_and_a_branch(tmp_path):
    # amendment 18: a closed box of four walls meeting at corners, a web standing inside it from its floor to its lid, half way across
    answer = rebuild_part(surfaces(tmp_path, "cell", boxed_web), tmp_path / "again.step")
    assert answer["rebuilt"], answer["why_not"]
    assert {s["name"]: s["value"] for s in answer["sizes"]} == {"width_mm": 100, "height_mm": 40, "length_mm": 300}
    (move,) = answer["description"]["moves"]
    assert move["branches_mm"] == [[[_s("width_mm", 0.5), 0], [_s("width_mm", 0.5), _s("height_mm")]]]


def _library():
    return [pytest.param(json.loads(path.read_text(encoding="utf-8")), id=path.stem) for path in sorted(DESIGNS.glob("*.json"))]


@pytest.mark.parametrize("design", _library())
def test_each_design_of_the_library_drawn_as_a_customer_would_send_it_is_rebuilt_or_says_why(tmp_path, design):
    # no rule for any one design: a flat sheet of straight edges, rounded corners or a NACA airfoil, with round holes, and flat walls
    # joined edge to edge (a bracket, a channel, a Z, a hat) are rebuilt and proved; any other part says why
    recipe = design["recipe"]
    drawn = part_recipe.draw_recipe(part_recipe.read_recipe(recipe), tmp_path / "theirs.step")
    answer = rebuild_part(drawn.part_map, tmp_path / "again.step")
    moves = [move["move"] for move in recipe["moves"]]
    boxed = moves == ["tube"] and recipe["moves"][0]["section"]["is"] == "rectangle"  # a box beam: a closed section (amendment 18)
    # an airfoil whose outline notches cut (a rib notched for spar caps) is read too: its notches placed from its surfaces (amendment 23)
    if boxed or moves.count("sheet") + moves.count("profile") == 1 and set(moves) <= {"sheet", "cutout", "flange", "profile"}:
        assert answer["rebuilt"], answer["why_not"]
        # at most three sizes more than the design names, and three more where the airfoil it names by its digits is named by the
        # numbers they stand for (ADR-0226 amendment 14)
        airfoil = any((move.get("outline") or {}).get("is") == "airfoil" for move in recipe["moves"])
        assert len(answer["sizes"]) <= len(recipe["sizes"]) + 3 + (3 if airfoil else 0)
    else:
        assert not answer["rebuilt"] and answer["description"] is None
        assert answer["why_not"] and ("today" in answer["why_not"][0] or "yet" in answer["why_not"][0])


def test_a_solid_file_of_a_library_design_is_matched_to_it_at_its_mid_surface(tmp_path):
    # the lightened plate as a CAD program sends it: a 3 mm solid. Door 1 compares it at its mid-surface, where the design draws
    design = json.loads((DESIGNS / "lightened-plate.json").read_text(encoding="utf-8"))["recipe"]
    found, _ = solid(tmp_path, "lightened", lambda occ: occ.cut([(3, occ.addBox(0, 0, 0, 150, 250, 3))],
                                                                [(3, occ.addCylinder(75, 55 + 70 * k, -1, 0, 0, 5, 20)) for k in range(3)]))
    answer = match_design(design, found, tmp_path / "ours.step")
    assert answer["fits"] and answer["changeable"], answer["why_not"]
    assert answer["sizes"] == pytest.approx({name: float(value) for name, value in design["sizes"].items()}, abs=2e-3)


def test_a_machined_i_beam_is_matched_to_the_librarys_i_beam_at_its_walls_mid_surfaces(tmp_path):
    # amendment 19: a solid I beam, flanges 6 mm and web 4 mm thick, its flanges' mid-surfaces 100 apart, matched to the design that
    # draws its walls at their mid-surfaces meeting sharp
    design = json.loads((DESIGNS / "i-beam.json").read_text(encoding="utf-8"))["recipe"]
    found, _ = solid(tmp_path, "machined-i", lambda occ: occ.fuse(
        [(3, occ.addBox(0, 0, -3, 800, 60, 6))], [(3, occ.addBox(0, 28, 3, 800, 4, 94)), (3, occ.addBox(0, 0, 97, 800, 60, 6))]))
    answer = match_design(design, found, tmp_path / "ours.step")
    assert answer["fits"] and answer["changeable"], answer["why_not"]
    assert answer["sizes"] == pytest.approx({"length_mm": 800, "web_mm": 100, "flange_mm": 60}, abs=2e-3)


def test_a_part_of_several_walls_or_a_curved_outline_that_is_no_naca_airfoil_says_why_and_is_never_guessed(tmp_path):
    # an airfoil stated by its points, a cambered plank of a section: curved, and no four-digit airfoil lies within 0.05 % of its chord
    plank = {"schema": "anisotropy.drawn-part.v2", "sizes": {"chord_mm": 400}, "moves": [{"id": "web", "move": "sheet", "outline": {
        "is": "airfoil", "chord_mm": {"size": "chord_mm"},
        "points": {"upper": [[0, 0], [0.05, 0.05], [0.3, 0.09], [0.7, 0.07], [1, 0.004]],
                   "lower": [[0, 0], [0.05, -0.02], [0.3, -0.02], [0.7, -0.005], [1, -0.004]]}}}]}
    found = part_recipe.draw_recipe(part_recipe.read_recipe(plank), tmp_path / "plank.step").part_map
    (reason,) = rebuild(found).reasons
    assert reason.startswith("Its outline has curved edges that are no NACA four-digit airfoil (the nearest, NACA ") and reason.endswith(
        "mm from it), and an outline is rebuilt from straight edges, rounded corners, whole circles and NACA four-digit airfoils today")
    tube = json.loads((DESIGNS / "tube-spar.json").read_text(encoding="utf-8"))["recipe"]
    found = part_recipe.draw_recipe(part_recipe.read_recipe(tube), tmp_path / "tube.step").part_map
    assert rebuild(found).description is None and rebuild(found).reasons
    assert rebuild({"walls": "none"}).description is None


def test_a_size_has_the_unit_its_name_ends_in():
    assert (size_unit("hole_count"), size_unit("slot_x_mm"), size_unit("turn_degrees")) == ("count", "mm", "degrees")
    assert SAME_PART_MM == 0.01


def test_the_tool_rebuilds_a_part_when_asked_and_no_design_of_those_held_is_it(tmp_path):
    import subprocess
    import sys

    tool = Path(__file__).resolve().parents[1] / "tools" / "studio_tool.py"

    def held(request, name):
        (tmp_path / f"{name}.json").write_text(json.dumps(request), encoding="utf-8")
        done = subprocess.run([sys.executable, str(tool), "part-match", str(tmp_path / f"{name}.json"), "--out", str(tmp_path / name),
                               "--limit-s", "120"], capture_output=True, text=True, check=False)
        assert done.returncode == 0, done.stderr
        return json.loads((tmp_path / name / "part-match.json").read_text(encoding="utf-8"))

    plate = json.loads((DESIGNS / "lightened-plate.json").read_text(encoding="utf-8"))["recipe"]
    found, _ = solid(tmp_path, "l", l_plate)
    alone = held({"part_map": found, "designs": [], "rebuild": True}, "alone")
    assert alone["state"] == "matched" and alone["matches"] == []
    assert alone["rebuilt"]["rebuilt"] and alone["rebuilt"]["why_not"] == [] and len(alone["rebuilt"]["sizes"]) == 18
    # held against a design it is not: the design says why, and the part is rebuilt as its own sizes
    beside = held({"part_map": found, "designs": [{"id": "lightened-plate", "description": plate}], "rebuild": True}, "beside")
    assert not beside["matches"][0]["changeable"] and beside["rebuilt"]["description"] == alone["rebuilt"]["description"]
    # a solid file that is a design of the library is that design: nothing is rebuilt
    lightened, _ = solid(tmp_path, "lightened", lambda occ: occ.cut([(3, occ.addBox(0, 0, 0, 150, 250, 3))],
                                                                     [(3, occ.addCylinder(75, 55 + 70 * k, -1, 0, 0, 5, 20)) for k in range(3)]))
    design = held({"part_map": lightened, "designs": [{"id": "lightened-plate", "description": plate}], "rebuild": True}, "design")
    assert design["matches"][0]["changeable"] and design["rebuilt"] is None
    # without `rebuild` the answer is as it was; asked with no design and no rebuild, or rebuild not true or false, it is refused
    assert "rebuilt" not in held({"part_map": lightened, "designs": [{"id": "lightened-plate", "description": plate}]}, "plain")
    for bad in ({"part_map": found, "designs": []}, {"part_map": found, "designs": [], "rebuild": "yes"}, {"part_map": found, "designs": [], "more": 1}):
        assert held(bad, "bad")["state"] == "refused"
    # a part that cannot be rebuilt says why
    curved = held({"part_map": {"walls": [{"shape": {"is": "curved"}}]}, "designs": [], "rebuild": True}, "curved")
    assert curved["state"] == "matched" and not curved["rebuilt"]["rebuilt"] and curved["rebuilt"]["why_not"]
