"""A part described by named sizes and building moves is drawn, read back by the part reader and found to be what was described
(ADR-0213). Every part here is made up."""

from __future__ import annotations

import copy
import math
import re
from pathlib import Path

import pytest

from anisotropy_engine.wing.airfoil import Airfoil

from anisotropy_fea import part_map
from anisotropy_fea.drawn_part import DrawnPartRefused, draw_part, read_drawn_part
from anisotropy_fea.mesher import gmsh_available
from anisotropy_fea.part_recipe import (
    MOST_COPIES,
    SCHEMA,
    RecipeRefused,
    draw_recipe,
    read_recipe,
    same_part,
    uses,
    with_sizes,
)
from anisotropy_fea.wing_shape import ShapeError

needs_gmsh = pytest.mark.skipif(gmsh_available() is None, reason="Gmsh (the optional extra `mesh`) is not installed")


def part(*moves, sizes=None):
    found = {"schema": SCHEMA, "moves": list(moves)}
    if sizes is not None:
        found["sizes"] = sizes
    return found


def sheet(ident="plate", **outline):
    return {"id": ident, "move": "sheet", "outline": outline}


def shares(camber, position, thickness):
    """A NACA four-digit airfoil stated by the numbers its digits stand for (ADR-0226 amendment 14)."""
    return {"camber_percent": camber, "camber_position_percent": position, "thickness_percent": thickness}


def rectangle(length=200, width=120, ident="plate"):
    return sheet(ident, **{"is": "rectangle", "length_mm": length, "width_mm": width})


def cutout(ident, at, inside="plate", repeat=None, **shape):
    move = {"id": ident, "move": "cutout", "in": inside, "shape": shape, "at_mm": at}
    if repeat is not None:
        move["repeat"] = repeat
    return move


def flange(wall="plate", at=(60, 200, 0), height=50, angle=90, side="a", ident="lip"):
    return {"id": ident, "move": "flange", "on": {"wall": wall, "edge_at_mm": list(at)}, "height_mm": height, "angle_degrees": angle,
            "side": side}


def profile(section, length=400, along="x", ident="section"):
    return {"id": ident, "move": "profile", "section_mm": section, "length_mm": length, "along": along}


def branched(section, *branches, length=400, along="y", ident="section"):
    """A profile whose section has branches, each a polyline standing on one before it (ADR-0226 amendment 15)."""
    return {**profile(section, length, along, ident), "branches_mm": list(branches)}


def runs_out(section, *branches, along, length=400):
    """A profile whose branches run along part of its length (ADR-0226 amendment 21): `along` one [from, to] or None a branch."""
    return {**branched(section, *branches, length=length), "branches_along_mm": along}


def tube(section, length=800, along="z", ident="tube"):
    return {"id": ident, "move": "tube", "section": section, "length_mm": length, "along": along}


def rib(**changed):
    sizes = {"chord_mm": 450, "front_spar_at_mm": 112.5, "rear_spar_at_mm": 292.5, "spar_d_mm": 20, "hole_d_mm": 30, "hole_count": 3,
             "hole_pitch_mm": 42.5} | changed
    return part(sheet("web", **{"is": "airfoil", "naca": "0012", "chord_mm": {"size": "chord_mm"}}),
                cutout("front-spar", [{"size": "front_spar_at_mm"}, 0], "web", **{"is": "round", "diameter_mm": {"size": "spar_d_mm"}}),
                cutout("rear-spar", [{"size": "rear_spar_at_mm"}, 0], "web", **{"is": "round", "diameter_mm": {"size": "spar_d_mm"}}),
                cutout("lightening", [160, 0], "web", {"count": {"size": "hole_count"}, "step_mm": [{"size": "hole_pitch_mm"}, 0]},
                       **{"is": "round", "diameter_mm": {"size": "hole_d_mm"}}), sizes=sizes)


# --- reading ---------------------------------------------------------------------------------------------------------------------


def test_a_description_is_read_with_its_sizes_and_each_copy_of_a_repeat_is_its_own_cut():
    recipe = read_recipe(rib())
    assert [s.id for s in recipe.sheets] == ["web"]
    assert [c.feature for c in recipe.cuts] == ["front-spar", "rear-spar", "lightening.1", "lightening.2", "lightening.3"]
    assert [c.at for c in recipe.cuts] == [(112.5, 0), (292.5, 0), (160, 0), (202.5, 0), (245, 0)]
    assert recipe.cuts[2].shape.diameter_mm == 30 and recipe.sheets[0].outline.chord_mm == 450
    assert recipe.stated() == rib() and recipe.stated() is not recipe.description


def test_a_reference_adds_sizes_through_its_plus_and_uses_lists_each_field_as_a_sum():
    described = part(rectangle(100, {"size": "width_mm"}),
                     cutout("bolt", [{"size": "width_mm", "times": 0.5, "plus": {"size": "pitch_mm", "times": -0.5}},
                                     {"size": "back_mm", "plus": {"size": "back_mm", "plus": 2}}], **{"is": "round", "diameter_mm": 6}),
                     sizes={"width_mm": 80, "pitch_mm": 40, "back_mm": 20})
    recipe = read_recipe(described)
    assert recipe.cuts[0].at == (20.0, 42.0)
    assert uses(recipe) == [
        {"move": "plate", "field": "outline.width_mm", "terms": [{"size": "width_mm", "times": 1.0}], "plus": 0.0},
        {"move": "bolt", "field": "at_mm.0", "terms": [{"size": "width_mm", "times": 0.5}, {"size": "pitch_mm", "times": -0.5}], "plus": 0.0},
        {"move": "bolt", "field": "at_mm.1", "terms": [{"size": "back_mm", "times": 2.0}], "plus": 2.0}]
    assert with_sizes(recipe, {"pitch_mm": 30}).cuts[0].at == (25.0, 42.0)


def test_changing_a_named_size_changes_every_move_that_uses_it_and_nothing_else():
    recipe = with_sizes(read_recipe(rib()), {"spar_d_mm": 16, "hole_count": 2})
    assert [c.shape.diameter_mm for c in recipe.cuts] == [16, 16, 30, 30]
    assert recipe.sizes["chord_mm"] == 450 and recipe.description["sizes"]["spar_d_mm"] == 16
    with pytest.raises(RecipeRefused, match="names no size wing_mm"):
        with_sizes(recipe, {"wing_mm": 3})
    with pytest.raises(RecipeRefused, match="a count is a whole number"):
        with_sizes(recipe, {"hole_count": 2.5})


def test_a_v1_description_reads_as_a_rectangle_sheet_and_one_round_cutout_per_hole():
    v1 = {"schema": "anisotropy.drawn-part.v1", "panel": {"length_mm": 300, "width_mm": 60},
          "holes": [{"diameter_mm": 10, "at_mm": [30, 150]}, {"diameter_mm": 6, "at_mm": [15, 40]}]}
    recipe = read_recipe(v1)
    assert recipe.stated()["moves"] == [
        {"id": "panel", "move": "sheet", "outline": {"is": "rectangle", "length_mm": 300.0, "width_mm": 60.0}},
        {"id": "hole-1", "move": "cutout", "in": "panel", "shape": {"is": "round", "diameter_mm": 10.0}, "at_mm": [30.0, 150.0]},
        {"id": "hole-2", "move": "cutout", "in": "panel", "shape": {"is": "round", "diameter_mm": 6.0}, "at_mm": [15.0, 40.0]}]
    with pytest.raises(RecipeRefused, match="does not lie inside the panel"):
        read_recipe(v1 | {"holes": [{"diameter_mm": 70, "at_mm": [30, 150]}]})


ROUND = {"is": "round", "diameter_mm": 10}


@pytest.mark.parametrize("description, says", [
    ([], "not stated as its parts"),
    ({"schema": SCHEMA}, "does not state moves"),
    ({"schema": "anisotropy.drawn-part.v3", "moves": []}, "not stated as anisotropy.drawn-part.v2"),
    (part(rectangle()) | {"units": "mm"}, "states units"),
    (part(), "moves are not stated as a list"),
    (part(cutout("hole", [10, 10], **ROUND)), "no sheet, flange or wall of a profile before it"),
    (part(rectangle(), rectangle()), "Two moves are called plate"),
    (part(rectangle(ident="Plate")), "lower-case letters, digits and hyphens"),
    (part(rectangle(ident="plate.1")), "lower-case letters, digits and hyphens"),
    (part(rectangle(length="200")), "length is not a number"),
    (part(rectangle(length=float("inf"))), "length is not a number"),
    (part(rectangle(length=0)), "the smallest size drawn"),
    (part(rectangle(width=2e6)), "the largest size drawn"),
    (part(sheet(**{"is": "ellipse"})), "not a rectangle, a circle, a polygon or an airfoil"),
    (part(rectangle(length={"size": "length_mm"})), "a size the part does not name"),
    (part(rectangle(length={"size": "l_mm", "times": "2"}), sizes={"l_mm": 5}), "times is not a number"),
    (part(rectangle(length={"size": "l_mm", "scale": 2}), sizes={"l_mm": 5}), "states scale"),
    (part(rectangle(length={"size": "n_count"}), sizes={"n_count": 5}), "a length, and n_count is not"),
    (part(rectangle(), sizes={"length": 5}), "does not end in _mm, _count, _degrees or _percent"),
    (part(rectangle(), sizes={"Length_mm": 5}), "lower-case letters, digits and underscores"),
    (part(rectangle(), sizes={"spare_mm": 5}), "names spare_mm, which no move uses"),
    (part(rectangle(), cutout("h", [10, 10], repeat={"count": {"size": "n_count"}, "step_mm": [20, 0]}, **ROUND),
          sizes={"n_count": 2.5}), "a count is a whole number from 1"),
    (part(rectangle(), cutout("h", [10, 10], repeat={"count": MOST_COPIES + 1, "step_mm": [1, 0]}, **ROUND)), f"at most {MOST_COPIES}"),
    (part(rectangle(), cutout("h", [10, 10], repeat={"count": 3, "step_mm": [0, 0]}, **ROUND)), "with no step"),
    (part(rectangle(), cutout("h", [10, 10], repeat={"count": 0, "step_mm": [5, 0]}, **ROUND)), "a count is a whole number, 1 or more"),
    (part(rectangle(), cutout("h", [10], **ROUND)), "two distances"),
    (part(rectangle(), cutout("h", [10, 10], **{"is": "slot", "length_mm": 10, "width_mm": 10, "angle_degrees": 0})),
     "a slot is longer than it is wide"),
    (part(rectangle(), cutout("h", [10, 10], **{"is": "slot", "length_mm": 20, "width_mm": 10})), "does not state angle_degrees"),
    (part(rectangle(), cutout("h", [10, 10], **{"is": "slot", "length_mm": 20, "width_mm": 10, "angle_degrees": {"size": "a_mm"}}),
          sizes={"a_mm": 5}), "an angle, and a_mm is not"),
    (part(rectangle(), cutout("h", [10, 10], **{"is": "star"})), "not round, a slot, a rectangle or a polygon"),
    (part(sheet(**{"is": "polygon", "points_mm": [[0, 0], [10, 10], [10, 0], [0, 10]]})), "sides 1 and 3 cross"),
    (part(sheet(**{"is": "polygon", "points_mm": [[0, 0], [10, 0], [20, 0]]})), "encloses no area"),
    (part(sheet(**{"is": "polygon", "points_mm": [[0, 0], [10, 0]]})), "3 to 200 points"),
    (part(sheet(**{"is": "polygon", "points_mm": [[0, 0], [0, 0], [10, 0], [0, 10]]})), "corners 1 and 2 are one point"),
    (part(sheet(**{"is": "airfoil", "chord_mm": 300})), "its NACA digits or its points"),
    (part(sheet(**{"is": "airfoil", "chord_mm": 300, "naca": "12"})), "not four digits"),
    (part(sheet(**{"is": "airfoil", "chord_mm": 300, "naca": "0000"})), "not a four-digit airfoil with a thickness"),
    # its digits as the three numbers they stand for (ADR-0226 amendment 14), each held to what four digits can name
    (part(sheet(**{"is": "airfoil", "chord_mm": 300, "naca": {"camber_percent": 2, "thickness_percent": 12}})),
     "does not state camber_position_percent"),
    (part(sheet(**{"is": "airfoil", "chord_mm": 300, "naca": shares(2.5, 40, 12)})),
     "has a camber of 2.5 % of its chord; a NACA four-digit airfoil's is a whole percent from 0 to 9"),
    (part(sheet(**{"is": "airfoil", "chord_mm": 300, "naca": shares(12, 40, 12)})), "has a camber of 12 % of its chord"),
    (part(sheet(**{"is": "airfoil", "chord_mm": 300, "naca": shares(2, 45, 12)})),
     "has its camber largest 45 % of its chord from its nose; a NACA four-digit airfoil's is largest at a whole tenth"),
    (part(sheet(**{"is": "airfoil", "chord_mm": 300, "naca": shares(2, 40, 0)})),
     "is 0 % of its chord thick; a NACA four-digit airfoil is a whole percent from 1 to 99 thick"),
    (part(sheet(**{"is": "airfoil", "chord_mm": 300, "naca": shares(0, 40, 12)})),
     "has no camber, so its camber is largest nowhere: its place is 0 %, not 40 %"),
    (part(sheet(**{"is": "airfoil", "chord_mm": 300, "naca": shares(2, 0, 12)})),
     "has a camber of 2 % of its chord, so it is largest somewhere from 10 to 90 % of its chord from its nose, not 0 %"),
    (part(sheet(**{"is": "airfoil", "chord_mm": 300, "naca": shares(2, 40, {"size": "t_mm"})}), sizes={"t_mm": 12}),
     "a percent, and t_mm is not"),
    (part(sheet(**{"is": "airfoil", "chord_mm": 300, "naca": shares(2, 40, {"size": "t_percent"})}), sizes={"t_percent": 120}),
     "The size t_percent is 120 %; a share is stated from 0 to 100 %"),
    (part(sheet(**{"is": "airfoil", "chord_mm": 300, "points": {"upper": [[0, 0], [1, 0.01]], "lower": [[0, 0.01], [1, 0]]}})),
     "start from one nose point"),
    (part(sheet(**{"is": "airfoil", "chord_mm": 300, "points": {"upper": [[0, 0], [0.5, -0.05], [1, 0]], "lower": [[0, 0], [1, 0]]}})),
     "upper surface is not above"),
    (part(sheet(**{"is": "airfoil", "chord_mm": 300, "points": {"upper": [[0, 0], [0.9, 0.01]], "lower": [[0, 0], [1, 0]]}})),
     "runs to the trailing edge"),
    (part(rectangle(), {"id": "lip", "move": "flange"}), "does not state on, height_mm, angle_degrees, side"),
    (part(rectangle(), flange(wall="web")), "stands on web, which is no sheet or flange before it"),
    (part(rectangle(), flange(at=[0, 0])), "a point near it, [x, y, z]"),
    (part(rectangle(), flange(angle=180)), "more than 0 and less than 180 degrees"),
    (part(rectangle(), flange(angle=0)), "more than 0 and less than 180 degrees"),
    (part(rectangle(), flange(side="up")), "side a or side b"),
    (part(rectangle(), {**flange(), "bend_radius_mm": 0}), "The flange lip's bend radius is 0 mm; the smallest size drawn"),
    (part(profile([[0, 0], [10, 0], [10, 10]]), cutout("h", [5, 5], "section", **ROUND)),
     "is in section, which is no sheet, flange or wall of a profile before it"),
    (part(rectangle(), cutout("h", [10, 10], "lip", **ROUND), flange()), "is in lip, which is no sheet, flange or wall of a profile"),
    # a cutout in a profile's wall (ADR-0226 amendment 16) names the profile and the wall's number; a tube's walls take none
    (part(profile([[0, 0], [10, 0], [10, 10]]), cutout("h", [5, 5], "section.3", **ROUND)), "is in section.3, which is no sheet"),
    (part(cutout("h", [5, 5], "section.1", **ROUND), profile([[0, 0], [10, 0]])), "is in section.1, which is no sheet"),
    (part(tube({"is": "rectangle", "width_mm": 30, "height_mm": 40}), cutout("h", [5, 5], "tube.1", **ROUND)), "is in tube.1, which"),
    (part(profile([[0, 0]])), "2 to 200 points [u, v]"),
    (part(profile([[0, 0], [10, 0], [20, 0]])), "lie on one straight line"),
    (part(profile([[0, 0], [10, 0], [5, 0]])), "turns back on itself at point 2"),
    # a profile's section may close round a cell (ADR-0226 amendment 18): at least three segments, at a corner; a branch never closes
    (part(profile([[0, 0], [10, 0], [0, 0]])), "The profile section's section closes on itself in 2 segments; a closed section has at least"),
    (part(profile([[0, 5], [0, 0], [10, 0], [10, 10], [0, 10], [0, 5]])),
     "The profile section's section runs straight on where it closes; start a closed section at a corner"),
    (part(branched([[0, 0], [100, 0]], [[50, 0], [50, 30], [60, 30], [50, 0]])),
     "The profile section's branch 1 closes on itself; only a profile's section closes round a cell, and its branches stand on it"),
    (part(profile([[0, 0], [10, 0], [10, 10], [5, -5]])), "segments 1 and 3 cross"),
    (part(profile([[0, 0], [10, 0]], along="w")), "runs along x, y or z"),
    # a section's branches (ADR-0226 amendment 15) stand on a segment before them, an end of one inside the other
    (part({**profile([[0, 0], [100, 0]]), "branches_mm": []}), "branches are not stated as a list of 1 to 16 polylines"),
    (part(branched([[0, 0], [100, 0]], [[0, 0], [0, 30]])), "segment 1 of its section and segment 1 of its branch 1 meet at their ends"),
    (part(branched([[0, 0], [100, 0]], [[50, -10], [50, -0.0005]])), "come within 0.001 mm with no end of one inside the other"),
    (part(branched([[0, 0], [100, 0]], [[0.0005, 0], [0.0005, 30]])), "at an end of the segment one stands on"),
    (part(branched([[0, 0], [100, 0]], [[50, 0], [150, 0.5]])), "lie along each other"),
    (part(branched([[0, 0], [100, 0]], [[0, 10], [100, 10]])), "its branch 1 does not meet the section before it"),
    (part(branched([[0, 0], [100, 0]], [[50, 0], [50, 30], [50, 10]])), "The profile section's branch 1 turns back on itself at point 2"),
    # a polyline runs straight on only where a branch stands between its two pieces (amendment 17), one branch, leaving the line
    (part(branched([[0, 0], [50, 0], [100, 0]], [[25, 0], [25, 30]])),
     "The profile section's section: points 1 to 3 lie on one straight line; make them one segment, or stand a branch where its two"),
    (part(branched([[0, 0], [50, 0], [100, 0]], [[50, 0], [150, 0.5]])), "its branch 1 and its section lie along each other where one runs"),
    (part(branched([[0, 0], [50, 0], [100, 0]], [[50, 0], [50, 30]], [[50, 0], [50, -30]])),
     "its branch 2 and its section meet where another branch already stands"),
    # crosses (amendment 20): crossing at more than a degree, two polylines at one point, a branch through a segment away from its ends
    (part(branched([[0, 0], [100, 0]], [[0, -0.5], [100, 0.5]])), "pass through each other nearly along each other"),
    (part(branched([[0, 0], [50, 0], [100, 0]], [[0, -0.5], [50, 0], [100, 0.5]])),
     "its section and its branch 1 lie along each other where both run straight on"),
    (part(branched([[0, 0], [50, 0], [100, 0]], [[50, -30], [50, 0], [50, 30]], [[50, 0], [80, 30]])),
     "its branch 2 and its section meet where another branch already stands"),
    (part(branched([[0, 0], [100, 0]], [[50, 0], [50, 30]], [[50, 0], [50, -30]])),
     "segment 1 of its branch 1 and segment 1 of its branch 2 meet at their ends"),
    # a branch along part of the length (amendment 21): one entry a branch, from 0 to the length, only where the wall under it runs
    (part(profile([[0, 0], [100, 0]]) | {"branches_along_mm": [[0, 100]]}), "states where its branches run along its length, and it has no"),
    (part(runs_out([[0, 0], [100, 0]], [[50, 0], [50, 30]], along=[[0, 100], None])), "as a list of 1, one for each branch"),
    (part(runs_out([[0, 0], [100, 0]], [[50, 0], [50, 30]], along=[[-10, 300]])),
     "branch 1 runs along its length from -10 mm to 300 mm; a branch runs from 0 or more to the profile's length, 400 mm"),
    (part(runs_out([[0, 0], [100, 0]], [[50, 0], [50, 30]], along=[[300, 300]])), "from 300 mm to 300 mm; a branch runs"),
    (part(runs_out([[0, 0], [100, 0]], [[50, 0], [50, 30]], [[30, 30], [70, 30]], along=[[50, 300], [100, 200]])),
     "The profile section's branch 1 runs along its length from 50 mm to 300 mm, past an end of its branch 2, which it stands on "
     "(from 100 mm to 200 mm): a branch stands only where the wall under it runs"),
    (part(runs_out([[0, 0], [50, 0], [100, 0]], [[50, 0], [50, 30]], along=[[50, 300]])),
     "branch 1 stands where its section runs straight on, drawn in two pieces there, and runs along another part of its length "
     "(from 50 mm to 300 mm, where that runs from 0 mm to 400 mm), which is not drawn yet"),
    (part(runs_out([[0, 0], [100, 0]], [[50, -30], [50, 30]], along=[[50, 300]])),
     "section passes through its branch 1 and runs along another part of its length"),
    (part(tube({"is": "hexagon"})), "not round or a rectangle"),
    (part(tube({"is": "round", "diameter_mm": 0})), "the smallest size drawn"),
    (part(rectangle(), {"id": "lip", "move": "extrude"}), "not a sheet, a cutout, a flange, a profile or a tube"),
    # rounded corners (ADR-0226 amendment 2): each side keeps a straight part, and the arcs make one outline
    (part(sheet(**{"is": "rectangle", "length_mm": 200, "width_mm": 20, "corner_radius_mm": 10})),
     "corners 1 and 2 are rounded more than side 1 between them is long (20 mm, of which their arcs take 20 mm)"),
    (part(sheet(**{"is": "rectangle", "length_mm": 200, "width_mm": 20, "corner_radius_mm": 0})), "the smallest size drawn"),
    (part(sheet(**{"is": "polygon", "points_mm": [[0, 0], [10, 0], [0, 10]], "corner_radii_mm": [0, 1]})),
     "not stated as a list of 3, one for each corner (0 where it is sharp)"),
    (part(sheet(**{"is": "polygon", "points_mm": [[0, 0], [10, 0], [20, 0], [0, 10]], "corner_radii_mm": [0, 1, 0, 0]})),
     "corner 2 is rounded to 1 mm, and its sides turn too little there"),
    (part(sheet(**{"is": "polygon", "points_mm": [[0, 0], [20, 0], [20, 2], [2, 2], [2, 20], [0, 20]],
                   "corner_radii_mm": [8, 0, 0, 0, 0, 0]})), "its rounded corners cross its other sides"),
    (part(rectangle(), cutout("h", [60, 100], **{"is": "rectangle", "width_mm": 20, "height_mm": 8, "corner_radius_mm": 4})),
     "corners 2 and 3 are rounded more than side 2 between them is long"),
    (part(rectangle(), cutout("h", [60, 100], **{"is": "round", "diameter_mm": 8, "corner_radius_mm": 1})), "states corner_radius_mm"),
])
def test_what_cannot_be_drawn_is_refused_in_a_sentence(description, says):
    with pytest.raises(RecipeRefused) as refused:
        read_recipe(description)
    words = str(refused.value)
    assert says in words
    assert "/" not in words and "gmsh" not in words.lower() and "Traceback" not in words
    assert isinstance(refused.value, DrawnPartRefused)  # every caller of the v1 reader catches it as before


def test_a_reference_too_deep_is_refused():
    deep: dict = {"size": "a_mm"}
    for _ in range(10):
        deep = {"size": "a_mm", "plus": deep}
    with pytest.raises(RecipeRefused, match="more than 8 deep"):
        read_recipe(part(rectangle(length=deep), sizes={"a_mm": 1}))


# --- drawing and reading back ----------------------------------------------------------------------------------------------------


@needs_gmsh
def test_the_rib_is_drawn_read_back_as_a_plate_and_each_hole_is_its_cutout(tmp_path):
    drawn = draw_recipe(read_recipe(rib()), tmp_path / "rib.step")
    mapped = drawn.part_map
    assert mapped["kind"]["is"] == "plate" and len(mapped["walls"]) == 1
    wall = mapped["walls"][0]
    assert len(wall["edges"]) == 3  # the upper and lower surfaces and the open trailing edge's line
    assert sorted(h["diameter_mm"] for h in wall["holes"]) == pytest.approx([20, 20, 30, 30, 30])
    features = drawn.features
    assert features["web"] == {"is": "wall", "wall": "W1", "centre_mm": wall["centre_mm"]}
    for feature, x, d in [("front-spar", 112.5, 20), ("rear-spar", 292.5, 20), ("lightening.1", 160, 30), ("lightening.2", 202.5, 30),
                          ("lightening.3", 245, 30)]:
        hole = next(h for h in wall["holes"] if h["id"] == features[feature]["hole"])
        assert features[feature]["is"] == "hole" and features[feature]["wall"] == "W1"
        assert hole["centre_mm"] == pytest.approx([x, 0, 0], abs=1e-6) and hole["diameter_mm"] == pytest.approx(d, abs=1e-6)
    # the usual estimate of a NACA four-digit section's area, about 0.685 x thickness x chord squared (0.0822 c2 for 12 %), less the holes
    holes = math.pi * (2 * 20**2 + 3 * 30**2) / 4
    assert wall["area_mm2"] + holes == pytest.approx(0.0821 * 450**2, rel=2e-3)


def formula_area(digits: str, chord: float) -> float:
    """A NACA four-digit section's area as its definition draws it, from 40 001 points a surface (the shoelace sum)."""
    from anisotropy_engine.wing.airfoil import naca4

    upper, lower = naca4(digits).outline_points([(1 - math.cos(math.pi * k / 40000)) / 2 for k in range(40001)])
    points = [(x * chord, z * chord) for x, z in list(upper)[::-1] + list(lower)[1:]]
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1]))) / 2


@needs_gmsh
@pytest.mark.parametrize("digits, chord, ahead, past", [("4415", 1000.0, -0.443, 1000.208), ("2412", 300.0, 0.0, 300.025),
                                                         ("0012", 450.0, 0.0, 450.0)])
def test_a_naca_airfoil_is_drawn_as_its_definition_lays_it_off_square_to_its_camber_line(tmp_path, digits, chord, ahead, past):
    # ADR-0226 amendment 8: each point laid off from the camber line square to it, so a cambered one reaches ahead of its nose and its
    # upper surface past the end of its chord (the box by its points); one spline round the nose, cut there, keeps the nose's round
    described = part(sheet("web", **{"is": "airfoil", "naca": digits, "chord_mm": chord}))
    drawn = draw_recipe(read_recipe(described), tmp_path / "web.step")
    (wall,) = drawn.part_map["walls"]
    assert wall["area_mm2"] == pytest.approx(formula_area(digits, chord), abs=0.05)
    assert sorted(drawn.edge_names["W1"].values()) == ["lower", "trailing", "upper"]
    assert drawn.boxes["W1"][0][0] == pytest.approx(ahead, abs=1e-3) and drawn.boxes["W1"][1][0] == pytest.approx(past, abs=1e-3)


@needs_gmsh
def test_a_naca_airfoil_stated_by_its_camber_and_thickness_is_the_one_its_digits_name_and_changes_with_them(tmp_path):
    # ADR-0226 amendment 14: the three numbers the digits stand for, named sizes in percent of the chord, draw the airfoil the digits
    # draw; one changed draws the airfoil of the digits it makes
    named = {"chord_mm": 300, "camber_percent": 2, "camber_position_percent": 40, "thickness_percent": 12}
    described = part(sheet("web", **{"is": "airfoil", "chord_mm": {"size": "chord_mm"},
                                     "naca": shares(*({"size": key} for key in ("camber_percent", "camber_position_percent",
                                                                                "thickness_percent")))}), sizes=named)
    recipe = read_recipe(described)
    assert recipe.sheets[0].outline.naca == "2412"
    assert [use["field"] for use in recipe.used] == ["outline.chord_mm", "outline.naca.camber_percent",
                                                     "outline.naca.camber_position_percent", "outline.naca.thickness_percent"]
    (wall,) = draw_recipe(recipe, tmp_path / "2412.step").part_map["walls"]
    assert wall["area_mm2"] == pytest.approx(formula_area("2412", 300), abs=0.05)
    thicker = with_sizes(recipe, {"thickness_percent": 15, "camber_percent": 4})
    assert thicker.sheets[0].outline.naca == "4415"
    (wall,) = draw_recipe(thicker, tmp_path / "4415.step").part_map["walls"]
    assert wall["area_mm2"] == pytest.approx(formula_area("4415", 300), abs=0.05)
    with pytest.raises(RecipeRefused, match=re.escape("has its camber largest 35 % of its chord from its nose")):
        with_sizes(recipe, {"camber_position_percent": 35})


def camber_mm(chord, camber, position, x):
    """The NACA four-digit camber line's height, in millimetres, at x millimetres from the nose of a chord: its definition's two
    parabolas, written here again."""
    m, p, s = camber / 100, position / 100, x / chord
    return chord * (m / p**2 * (2 * p * s - s**2) if s < p else m / (1 - p) ** 2 * (1 - 2 * p + 2 * p * s - s**2))


@needs_gmsh
def test_a_cutout_placed_from_an_airfoils_camber_line_or_a_surface_stays_on_it_as_the_airfoil_and_its_chord_change(tmp_path):
    # ADR-0213 amendment 5: a hole on a cambered rib's camber line, a row of them each on it at its own x, and a notch on each surface
    # (where a spar's caps pass); the airfoil's numbers and its chord named sizes, so one changed moves them all with it
    named = {"chord_mm": 300, "camber_percent": 2, "camber_position_percent": 40, "thickness_percent": 12}
    described = part(sheet("web", **{"is": "airfoil", "chord_mm": {"size": "chord_mm"},
                                     "naca": shares(*({"size": key} for key in ("camber_percent", "camber_position_percent",
                                                                                "thickness_percent")))}),
                     {**cutout("spar", [120, 0], "web", **{"is": "round", "diameter_mm": 16}), "from": "camber"},
                     {**cutout("row", [60, 0], "web", {"count": 3, "step_mm": [100, 0]}, **{"is": "round", "diameter_mm": 10}), "from": "camber"},
                     {**cutout("cap-top", [210, 0], "web", **{"is": "rectangle", "width_mm": 20, "height_mm": 6}), "from": "upper"},
                     {**cutout("cap-bottom", [210, -1], "web", **{"is": "rectangle", "width_mm": 20, "height_mm": 6}), "from": "lower"},
                     sizes=named)
    recipe = read_recipe(described)
    at = {cut.feature: cut.at for cut in recipe.cuts}
    assert at["spar"] == pytest.approx((120, 6.0), abs=1e-9)  # where the camber is largest, 2 % of 300 mm
    for k, x in enumerate((60, 160, 260), start=1):
        assert at[f"row.{k}"] == pytest.approx((x, camber_mm(300, 2, 40, x)), abs=1e-9)
    upper, lower = Airfoil(name="2412", naca="2412").surface_heights(0.7)
    assert at["cap-top"] == pytest.approx((210, 300 * upper), abs=1e-9) and at["cap-bottom"] == pytest.approx((210, 300 * lower - 1), abs=1e-9)
    drawn = draw_recipe(recipe, tmp_path / "2412.step")
    (wall,) = drawn.part_map["walls"]
    assert len(wall["holes"]) == 4 and drawn.features["cap-top"]["is"] == drawn.features["cap-bottom"]["is"] == "notch"
    assert drawn.features["spar"]["centre_mm"] == pytest.approx([120, 6.0, 0], abs=1e-5)
    assert sorted(name for name in drawn.edge_names["W1"].values() if ":" not in name) == ["lower/1", "lower/2", "trailing", "upper/1", "upper/2"]
    # NACA 4415: the hole is still on the camber line, 4 % of the chord up
    assert {cut.feature: cut.at for cut in with_sizes(recipe, {"camber_percent": 4, "thickness_percent": 15}).cuts}["spar"] == pytest.approx((120, 12.0))
    # a longer chord: 120 mm from the nose is nearer it, where the line is lower
    longer = {cut.feature: cut.at for cut in with_sizes(recipe, {"chord_mm": 400}).cuts}
    assert longer["spar"] == pytest.approx((120, camber_mm(400, 2, 40, 120)), abs=1e-9) and longer["spar"][1] == pytest.approx(7.5)
    # an airfoil with no camber: its camber line is its chord, so the place is the one stated
    flat = with_sizes(recipe, {"camber_percent": 0, "camber_position_percent": 0})
    assert {cut.feature: cut.at for cut in flat.cuts}["spar"] == (120, 0.0)


def test_a_cutout_is_placed_from_an_airfoil_line_only_in_a_sheet_cut_to_an_airfoil_and_within_its_chord():
    web = sheet("web", **{"is": "airfoil", "naca": "2412", "chord_mm": 300})
    with pytest.raises(RecipeRefused, match=re.escape("is placed from the camber line of plate, which is no sheet cut to an airfoil")):
        read_recipe(part(rectangle(), {**cutout("hole", [60, 100], **{"is": "round", "diameter_mm": 10}), "from": "camber"}))
    with pytest.raises(RecipeRefused, match=re.escape("off its airfoil's chord (0 mm to 300 mm), where its camber line has no height")):
        read_recipe(part(web, {**cutout("hole", [301, 0], "web", **{"is": "round", "diameter_mm": 10}), "from": "camber"}))
    with pytest.raises(RecipeRefused, match=re.escape("copy 3")):  # a row running off the chord is refused at the copy that does
        read_recipe(part(web, {**cutout("row", [100, 0], "web", {"count": 3, "step_mm": [110, 0]}, **{"is": "round", "diameter_mm": 10}),
                               "from": "camber"}))
    with pytest.raises(RecipeRefused, match=re.escape("is placed from middle: a cutout is placed from its airfoil's camber line")):
        read_recipe(part(web, {**cutout("hole", [100, 0], "web", **{"is": "round", "diameter_mm": 10}), "from": "middle"}))


@needs_gmsh
def test_a_slot_is_a_hole_and_a_cutout_across_the_outline_is_a_notch_of_its_edges(tmp_path):
    described = part(rectangle(200, 120),
                     cutout("slot", [60, 100], **{"is": "slot", "length_mm": 40, "width_mm": 10, "angle_degrees": 90}),
                     cutout("notch", [120, 100], **{"is": "rectangle", "width_mm": 30, "height_mm": 20}))
    drawn = draw_recipe(read_recipe(described), tmp_path / "plate.step")
    wall = drawn.part_map["walls"][0]
    assert drawn.part_map["kind"]["is"] == "plate" and len(wall["holes"]) == 1 and wall["holes"][0]["is"] == "other"
    slot_area = 30 * 10 + math.pi * 25
    assert wall["area_mm2"] == pytest.approx(200 * 120 - slot_area - 15 * 20, abs=1e-5)
    assert drawn.features["slot"] == {"is": "hole", "wall": "W1", "hole": "H1", "centre_mm": wall["holes"][0]["centre_mm"]}
    notch = drawn.features["notch"]
    assert notch["is"] == "notch" and notch["centre_mm"] == [120.0, 100.0, 0.0]
    edges = {e["id"]: e for e in wall["edges"]}
    assert len(edges) == 8 and sorted(edges[e]["length_mm"] for e in notch["edges"]) == pytest.approx([15, 15, 20])
    assert all(edges[e]["centre_mm"][0] >= 105 - 1e-6 for e in notch["edges"])


@needs_gmsh
def test_a_polygon_a_circle_and_an_airfoil_of_points_are_drawn_with_polygon_and_round_holes(tmp_path):
    gusset = part(sheet("gusset", **{"is": "polygon", "points_mm": [[0, 0], [100, 0], [0, 70]]}),
                  cutout("hole", [25, 25], "gusset", **ROUND),
                  cutout("vent", [12, 40], "gusset", **{"is": "polygon", "points_mm": [[-3, -3], [6, -3], [-3, 4]]}))
    drawn = draw_recipe(read_recipe(gusset), tmp_path / "gusset.step")
    wall = drawn.part_map["walls"][0]
    assert wall["area_mm2"] == pytest.approx(3500 - math.pi * 25 - 9 * 7 / 2, abs=1e-5)
    assert drawn.features["vent"]["is"] == "hole" and drawn.features["hole"]["centre_mm"] == pytest.approx([25, 25, 0])
    disk = part(sheet("disk", **{"is": "circle", "diameter_mm": 100}), cutout("bore", [0, 0], "disk", **{"is": "round", "diameter_mm": 20}))
    drawn = draw_recipe(read_recipe(disk), tmp_path / "disk.step")
    assert drawn.part_map["walls"][0]["area_mm2"] == pytest.approx(math.pi * (50**2 - 10**2), abs=1e-5)
    wedge = part(sheet("fin", **{"is": "airfoil", "chord_mm": 200, "points": {"upper": [[0, 0], [0.3, 0.05], [1, 0]],
                                                                                    "lower": [[0, 0], [0.3, -0.05], [1, 0]]}}))
    drawn = draw_recipe(read_recipe(wedge), tmp_path / "fin.step")
    assert drawn.part_map["kind"]["is"] == "plate" and len(drawn.part_map["walls"][0]["edges"]) == 2  # a closed trailing edge


@needs_gmsh
def test_rounded_corners_are_drawn_tangent_to_their_sides_and_each_arc_is_a_named_edge(tmp_path):
    # ADR-0226 amendment 2: an arc of r at a corner turning by a takes r^2 (tan(a/2) - a/2) from an outside corner, adds it at an inside one
    square = 1 - math.pi / 4
    plate = part(sheet(**{"is": "rectangle", "width_mm": 80, "length_mm": 200, "corner_radius_mm": {"size": "corner_radius_mm"}}),
                 cutout("window", [40, 150], **{"is": "rectangle", "width_mm": 30, "height_mm": 20, "corner_radius_mm": 4}),
                 sizes={"corner_radius_mm": 10})
    drawn = draw_recipe(read_recipe(plate), tmp_path / "plate.step")
    wall = drawn.part_map["walls"][0]
    assert wall["area_mm2"] == pytest.approx(80 * 200 - 4 * 100 * square - (600 - 4 * 16 * square), abs=1e-5)
    assert sorted(drawn.edge_names["W1"].values()) == ["corner.1", "corner.2", "corner.3", "corner.4", "side.1", "side.2", "side.3",
                                                       "side.4"]
    edges = {e["id"]: e for e in wall["edges"]}
    named = {name: edges[e] for e, name in drawn.edge_names["W1"].items()}
    assert named["side.1"]["length_mm"] == pytest.approx(60) and named["side.2"]["length_mm"] == pytest.approx(180)
    assert named["corner.3"]["length_mm"] == pytest.approx(5 * math.pi) and named["corner.3"]["centre_mm"][0] > 75
    assert drawn.boxes["W1"] == [[0.0, 0.0, 0.0], [80.0, 200.0, 0.0]]  # each side keeps a straight part: the box is the rectangle's
    hole = wall["holes"][0]
    assert hole["is"] == "other" and hole["size_mm"] == pytest.approx([30, 20], abs=1e-3) and drawn.features["window"]["is"] == "hole"
    assert draw_recipe(with_sizes(read_recipe(plate), {"corner_radius_mm": 30}), tmp_path / "wider.step").part_map["walls"][0][
        "area_mm2"] == pytest.approx(80 * 200 - 4 * 900 * square - (600 - 4 * 16 * square), abs=1e-5)
    with pytest.raises(RecipeRefused, match="corners 1 and 2 are rounded more than side 1"):
        with_sizes(read_recipe(plate), {"corner_radius_mm": 40})
    # an L: three outside corners of 8 mm, the inside corner of 5 mm (it adds what an outside corner takes); a rounded notch
    l_plate = part(sheet(**{"is": "polygon", "points_mm": [[0, 0], [100, 0], [100, 40], [40, 40], [40, 120], [0, 120]],
                            "corner_radii_mm": [0, 8, 8, 5, 8, 0]}),
                   cutout("notch", [0, 80], **{"is": "rectangle", "width_mm": 20, "height_mm": 20, "corner_radius_mm": 3}))
    drawn = draw_recipe(read_recipe(l_plate), tmp_path / "l.step")
    wall = drawn.part_map["walls"][0]
    assert wall["area_mm2"] == pytest.approx(100 * 40 + 40 * 80 - 3 * 64 * square + 25 * square - (200 - 2 * 9 * square), abs=1e-5)
    names = set(drawn.edge_names["W1"].values())
    assert {"corner.2", "corner.3", "corner.4", "corner.5", "notch:corner.2", "notch:corner.3"} <= names
    assert "corner.1" not in names and "notch:corner.1" not in names  # sharp, and the notch's corners outside the plate are not drawn
    inside = next(e for e in wall["edges"] if drawn.edge_names["W1"][e["id"]] == "corner.4")
    assert inside["length_mm"] == pytest.approx(5 * math.pi / 2)


@needs_gmsh
def test_a_rounded_tip_draws_the_wall_box_short_of_where_its_sides_would_meet(tmp_path):
    tip = part(sheet(**{"is": "polygon", "points_mm": [[0, 0], [100, 0], [0, 70]], "corner_radii_mm": [0, 10, 0]}))
    drawn = draw_recipe(read_recipe(tip), tmp_path / "tip.step")
    half = math.atan2(70, 100) / 2  # half the angle between the sides at the tip
    reach = 100 - 10 / math.tan(half) + 10  # the arc's centre lies 10 / tan(half) back from the tip along the base, its rim 10 past it
    assert drawn.boxes["W1"][1][0] == pytest.approx(reach, abs=1e-9) and drawn.boxes["W1"][0] == pytest.approx([0, 0, 0], abs=1e-12)
    wall = drawn.part_map["walls"][0]
    assert wall["area_mm2"] == pytest.approx(3500 - 100 * (1 / math.tan(half) - (math.pi / 2 - half)), abs=1e-5)


@needs_gmsh
def test_a_v1_description_draws_the_same_map_as_the_v1_drawer(tmp_path):
    from anisotropy_fea.part_map import read_part

    v1 = {"schema": "anisotropy.drawn-part.v1", "panel": {"length_mm": 300, "width_mm": 60},
          "holes": [{"diameter_mm": 10, "at_mm": [30, 150]}, {"diameter_mm": 6, "at_mm": [15, 40]}, {"diameter_mm": 3, "at_mm": [50, 20]}]}
    before, drawing = read_part(draw_part(read_drawn_part(v1), tmp_path / "v1.step"))
    drawn = draw_recipe(read_recipe(v1), tmp_path / "v2.step")
    assert drawn.part_map == before and drawn.drawing == drawing
    assert set(drawn.features) == {"panel", "hole-1", "hole-2", "hole-3"}


@needs_gmsh
@pytest.mark.parametrize("described, says", [
    (part(rectangle(), cutout("h", [300, 50], **ROUND)), "lies outside the sheet plate"),
    (part(rectangle(), cutout("h", [5, 50], **ROUND)), "touches the edge of the sheet plate"),
    (part(rectangle(), cutout("a", [30, 50], **ROUND), cutout("b", [40, 50], **ROUND)), "cutouts a and b meet"),
    (part(rectangle(), cutout("a", [30, 50], repeat={"count": 2, "step_mm": [10, 0]}, **ROUND)), "cutouts a.1 and a.2 meet"),
    (part(rectangle(), cutout("cut", [60, 100], **{"is": "rectangle", "width_mm": 130, "height_mm": 10})), r"\(cut\) cut it into 2 pieces"),
    (part(rectangle(), cutout("cut", [60, 100], **{"is": "rectangle", "width_mm": 130, "height_mm": 210})), "takes the whole sheet"),
    (part(rectangle(), rectangle(ident="other")), "walls plate and other meet where no move joins them"),
])
def test_a_drawing_that_is_not_one_part_is_refused_and_leaves_no_file(tmp_path, described, says):
    with pytest.raises(RecipeRefused, match=says):
        draw_recipe(read_recipe(described), tmp_path / "part.step")
    assert not list(tmp_path.iterdir())


@needs_gmsh
def test_a_size_changed_past_what_fits_is_refused_in_the_drawing(tmp_path):
    recipe = with_sizes(read_recipe(rib()), {"hole_count": 4})  # the fourth lightening hole meets the rear spar's
    with pytest.raises(RecipeRefused, match="lightening.4 and rear-spar meet|rear-spar and lightening.4 meet"):
        draw_recipe(recipe, tmp_path / "rib.step")
    with pytest.raises(RecipeRefused, match=r"crossing the outline of the sheet web \(front-spar, rear-spar\) cut it into 3 pieces"):
        draw_recipe(with_sizes(read_recipe(rib()), {"spar_d_mm": 60}), tmp_path / "rib.step")  # the rib is 53 mm deep there
    with pytest.raises(ShapeError):
        draw_recipe(read_recipe(rib()), tmp_path / "rib.txt")
    assert not list(tmp_path.iterdir())


# --- two maps compared -----------------------------------------------------------------------------------------------------------


@needs_gmsh
def test_same_part_finds_a_part_drawn_elsewhere_the_same_once_moved_and_names_what_differs(tmp_path):
    at_origin = draw_recipe(read_recipe(part(rectangle(300, 60), cutout("h", [30, 150], **ROUND))), tmp_path / "a.step").part_map
    ok, differences = same_part(at_origin, at_origin, 1e-6)
    assert ok and differences == []
    shifted = part(sheet(**{"is": "polygon", "points_mm": [[10, 20], [70, 20], [70, 320], [10, 320]]}), cutout("h", [40, 170], **ROUND))
    elsewhere = draw_recipe(read_recipe(shifted), tmp_path / "b.step").part_map
    assert not same_part(at_origin, elsewhere, 1e-3)[0]
    assert same_part(at_origin, elsewhere, 1e-3, motion={"rotation": [[1, 0, 0], [0, 1, 0], [0, 0, 1]], "shift_mm": [-10, -20, 0]}) == (True, [])
    turned = part(sheet(**{"is": "polygon", "points_mm": [[0, 0], [300, 0], [300, 60], [0, 60]]}), cutout("h", [150, 30], **ROUND))
    lying = draw_recipe(read_recipe(turned), tmp_path / "c.step").part_map
    swap = {"rotation": [[0, 1, 0], [1, 0, 0], [0, 0, 1]], "shift_mm": [0, 0, 0]}  # x and y exchanged: a mirror, as a file may be
    assert same_part(at_origin, lying, 1e-3, motion=swap) == (True, [])
    moved = draw_recipe(read_recipe(part(rectangle(300, 60), cutout("h", [30, 152], **ROUND))), tmp_path / "d.step").part_map
    ok, differences = same_part(at_origin, moved, 1e-3)
    assert not ok and any("hole H1" in d for d in differences) and any("centre" in d for d in differences)
    assert same_part(at_origin, moved, 5.0)[0]
    with pytest.raises(RecipeRefused, match="stretches"):
        same_part(at_origin, moved, 1e-3, motion={"rotation": [[2, 0, 0], [0, 1, 0], [0, 0, 1]], "shift_mm": [0, 0, 0]})


@needs_gmsh
def test_same_part_compares_each_edge_so_notches_moved_to_other_sides_are_a_difference(tmp_path):
    notch = {"is": "rectangle", "width_mm": 30, "height_mm": 20}
    ends = part(rectangle(200, 120), cutout("one", [60, 200], **notch), cutout("two", [60, 0], **notch))
    sides = part(rectangle(200, 120), cutout("one", [0, 100], **notch), cutout("two", [120, 100], **notch))
    a, b = (draw_recipe(read_recipe(p), tmp_path / f"{n}.step").part_map for n, p in (("a", ends), ("b", sides)))
    (wall_a,), (wall_b,) = a["walls"], b["walls"]
    assert wall_a["area_mm2"] == pytest.approx(wall_b["area_mm2"]) and wall_a["centre_mm"] == pytest.approx(wall_b["centre_mm"])
    assert len(wall_a["edges"]) == len(wall_b["edges"]) == 12  # walls, area, centre and edge count alike: only the edges tell
    ok, differences = same_part(a, b, 1e-3)
    assert not ok and differences and all("edge" in d for d in differences)
    assert same_part(a, a, 1e-6) == (True, [])


@needs_gmsh
def test_an_outline_cut_into_edges_at_other_places_is_the_same_outline_and_its_runs_are_paired(tmp_path):
    # ADR-0226 amendment 9: a file may cut a straight side in two (or an airfoil's outline at its nose, or not): the edges left over on
    # each side are matched in runs that follow one another round the outline, by the run's centre and length
    from anisotropy_fea.part_recipe import paired_parts

    whole = draw_recipe(read_recipe(part(rectangle(80, 120), cutout("h", [40, 30], **ROUND))), tmp_path / "a.step").part_map
    cut = part(sheet(**{"is": "polygon", "points_mm": [[0, 0], [45, 0], [120, 0], [120, 80], [0, 80]]}), cutout("h", [40, 30], **ROUND))
    in_two = draw_recipe(read_recipe(cut), tmp_path / "b.step").part_map
    assert (len(whole["walls"][0]["edges"]), len(in_two["walls"][0]["edges"])) == (4, 5)
    assert same_part(whole, in_two, 1e-3) == (True, []) and same_part(in_two, whole, 1e-3) == (True, [])
    pairs = paired_parts(whole, in_two, 1e-3)
    assert len(pairs["edges"]) == 3 and len(pairs["holes"]) == 1
    ((wall_b, run_b), (wall_a, run_a)), = pairs["edge_runs"].items()
    assert (wall_b, len(run_b), wall_a, len(run_a)) == ("W1", 2, "W1", 1)
    bent = part(sheet(**{"is": "polygon", "points_mm": [[0, 0], [45, 0.5], [120, 0], [120, 80], [0, 80]]}), cutout("h", [40, 30], **ROUND))
    ok, differences = same_part(whole, draw_recipe(read_recipe(bent), tmp_path / "c.step").part_map, 1e-3)
    assert not ok and any("4 edges against 5" in d for d in differences)


def test_with_sizes_leaves_the_recipe_it_was_given_as_it_was():
    recipe = read_recipe(rib())
    before = copy.deepcopy(recipe.description)
    with_sizes(recipe, {"chord_mm": 500})
    assert recipe.description == before


@needs_gmsh
def test_the_tool_draws_a_v2_description_and_answers_its_features_beside_the_map(tmp_path):
    import base64
    import json
    import subprocess
    import sys
    from pathlib import Path

    from anisotropy_fea.part_map import read_part

    tool = Path(__file__).resolve().parents[1] / "tools" / "studio_tool.py"
    request = tmp_path / "request.json"
    request.write_text(json.dumps(rib()), encoding="utf-8")
    done = subprocess.run([sys.executable, str(tool), "part-draw", str(request), "--out", str(tmp_path / "out"), "--limit-s", "60"],
                          capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stderr
    answer = json.loads((tmp_path / "out" / "part-drawn.json").read_text(encoding="utf-8"))
    assert answer["state"] == "drawn" and answer["description"] == rib()
    assert set(answer["features"]) == {"web", "front-spar", "rear-spar", "lightening.1", "lightening.2", "lightening.3"}
    again = tmp_path / "again.step"
    again.write_bytes(base64.b64decode(answer["file_base64"]))
    assert read_part(again)[0] == answer["map"]
    request.write_text(json.dumps(rib(hole_count=4)), encoding="utf-8")
    subprocess.run([sys.executable, str(tool), "part-draw", str(request), "--out", str(tmp_path / "refused")], capture_output=True,
                   text=True, timeout=120, check=True)
    refused = json.loads((tmp_path / "refused" / "part-drawn.json").read_text(encoding="utf-8"))
    assert refused["state"] == "refused" and "meet" in refused["problem"] and "features" not in refused


# --- walls on walls and swept sections (amendment 1) -----------------------------------------------------------------------------


def _joins(drawn):
    return sorted((j["wall"], j["with"], j["is"], round(j["angle_degrees"], 3)) for j in drawn.part_map["wall_joins"])


@needs_gmsh
def test_an_angle_bracket_is_a_base_with_bolt_holes_and_a_flange_on_its_back_edge(tmp_path):
    sizes = {"base_w_mm": 80, "base_d_mm": 60, "flange_h_mm": 50, "bolt_d_mm": 6.5, "bolt_pitch_mm": 40, "bolt_back_mm": 20}
    bolt = {"is": "round", "diameter_mm": {"size": "bolt_d_mm"}}
    first = {"size": "base_w_mm", "times": 0.5, "plus": {"size": "bolt_pitch_mm", "times": -0.5}}
    row = {"size": "base_d_mm", "plus": {"size": "bolt_back_mm", "times": -1}}
    described = part(rectangle({"size": "base_d_mm"}, {"size": "base_w_mm"}, ident="base"),
                     cutout("bolts", [first, row], "base", {"count": 2, "step_mm": [{"size": "bolt_pitch_mm"}, 0]}, **bolt),
                     flange("base", [{"size": "base_w_mm", "times": 0.5}, {"size": "base_d_mm"}, 0], {"size": "flange_h_mm"}, ident="back"),
                     sizes=sizes)
    drawn = draw_recipe(read_recipe(described), tmp_path / "bracket.step")
    mapped = drawn.part_map
    assert mapped["kind"]["is"] == "angle" and len(mapped["walls"]) == 2
    base, back = (next(w for w in mapped["walls"] if w["id"] == drawn.features[f]["wall"]) for f in ("base", "back"))
    assert base["area_mm2"] == pytest.approx(80 * 60 - 2 * math.pi * 6.5**2 / 4, abs=1e-5) and back["area_mm2"] == pytest.approx(80 * 50)
    assert back["centre_mm"] == pytest.approx([40, 60, 25], abs=1e-6)  # standing up (+z) on the back edge, y = 60
    assert sorted(drawn.features[f]["centre_mm"][0] for f in ("bolts.1", "bolts.2")) == pytest.approx([20, 60])
    assert drawn.features["bolts.1"]["centre_mm"][1] == pytest.approx(40)
    assert _joins(drawn) == [(*sorted((base["id"], back["id"]), key=lambda w: int(w[1:])), "corner", 90.0)]
    lower = draw_recipe(read_recipe(described | {"moves": described["moves"][:2] + [described["moves"][2] | {"side": "b", "angle_degrees": 60}]}),
                        tmp_path / "lower.step")
    hanging = next(w for w in lower.part_map["walls"] if w["id"] == lower.features["back"]["wall"])
    assert hanging["centre_mm"] == pytest.approx([40, 60 + 25 * math.cos(math.radians(60)), -25 * math.sin(math.radians(60))], abs=1e-6)
    assert _joins(lower)[0][2:] == ("corner", 60.0)


@needs_gmsh
def test_the_c_channel_recipe_redraws_the_products_example_file_within_a_micrometre(tmp_path):
    from pathlib import Path

    from anisotropy_fea.part_map import read_part_map

    example = Path(__file__).resolve().parents[2] / "public" / "examples" / "c-channel.step"
    described = part(profile([[{"size": "flange_mm"}, 0], [0, 0], [0, {"size": "web_mm"}], [{"size": "flange_mm"}, {"size": "web_mm"}]],
                             {"size": "length_mm"}, ident="channel"), sizes={"length_mm": 400, "web_mm": 60, "flange_mm": 30})
    drawn = draw_recipe(read_recipe(described), tmp_path / "channel.step")
    assert drawn.part_map["kind"]["is"] == "bent strip" and len(drawn.part_map["walls"]) == 3
    assert drawn.features["channel"]["is"] == "walls" and len(drawn.features["channel"]["walls"]) == 3
    assert {drawn.features[f"channel.{k}"]["wall"] for k in (1, 2, 3)} == set(drawn.features["channel"]["walls"])
    assert same_part(read_part_map(example), drawn.part_map, 1e-3) == (True, [])
    wider = draw_recipe(with_sizes(read_recipe(described), {"flange_mm": 40}), tmp_path / "wider.step")
    ok, differences = same_part(read_part_map(example), wider.part_map, 1e-3)
    assert not ok and differences


@needs_gmsh
@pytest.mark.parametrize("section, walls, kind, says", [
    ([[40, 0], [0, 0], [0, 30]], 2, "angle", "an angle 500 mm long along y: two legs 40 and 30 mm wide, their planes 90 degrees apart"),
    ([[-15, 0], [0, 0], [0, 30], [15, 30]], 3, "bent strip",
     "a Z section 500 mm long along y: a web 30 mm deep, its flanges 15 mm wide turning opposite ways from it"),
    ([[30, 0], [0, 0], [0, 60], [10, 60]], 3, "bent strip",
     "a channel (a U, a C or a J) 500 mm long along y: a web 60 mm deep, its flanges 30 and 10 mm wide turning the same way from it"),
    ([[-25, 0], [-10, 0], [-10, 25], [10, 25], [10, 0], [25, 0]], 5, "bent strip",
     "a hat section 500 mm long along y: a crown 20 mm wide on two sides 25 mm high, a brim 15 mm wide either side"),
])
def test_profiles_are_read_back_as_their_walls_joined_at_each_turn(tmp_path, section, walls, kind, says):
    # ADR-0167 amendment 15: a strip whose end parts face the same way is a channel, a Z or a hat by which way each corner turns, and
    # an angle's legs are said across its section, its length along it
    drawn = draw_recipe(read_recipe(part(profile(section, 500, along="y"))), tmp_path / "profile.step")
    assert drawn.part_map["kind"]["is"] == kind and len(drawn.part_map["walls"]) == walls
    assert drawn.part_map["kind"]["says"] == says
    assert len(drawn.part_map["wall_joins"]) == walls - 1 and all(j["is"] == "corner" for j in drawn.part_map["wall_joins"])
    assert all(w["size_mm"][0] == pytest.approx(500) and w["along"] == pytest.approx([0, 1, 0]) for w in drawn.part_map["walls"])


@needs_gmsh
def test_an_angle_cleat_longer_than_its_legs_says_its_legs_across_its_section(tmp_path):
    # ADR-0167 amendment 15: a cleat 40 x 50 in section and 150 long has legs 40 and 50 mm wide, not "150 and 150 mm long"
    drawn = draw_recipe(read_recipe(part(profile([[40, 0], [0, 0], [0, 50]], 150, along="y"))), tmp_path / "cleat.step")
    assert drawn.part_map["kind"]["says"] == "an angle 150 mm long along y: two legs 50 and 40 mm wide, their planes 90 degrees apart"


@needs_gmsh
def test_tubes_are_one_curved_wall_or_a_box_of_four(tmp_path):
    drawn = draw_recipe(read_recipe(part(tube({"is": "round", "diameter_mm": 24}, 1000, along="x"))), tmp_path / "tube.step")
    (wall,) = drawn.part_map["walls"]
    assert drawn.part_map["kind"]["is"] == "tube" and wall["shape"]["is"] == "curved one way"
    assert wall["area_mm2"] == pytest.approx(math.pi * 24 * 1000, rel=1e-9) and drawn.features["tube"]["is"] == "wall"
    box = draw_recipe(read_recipe(part(tube({"is": "rectangle", "width_mm": 30, "height_mm": 40}, 800))), tmp_path / "box.step")
    assert box.part_map["kind"]["is"] == "box beam" and len(box.part_map["walls"]) == 4 and len(box.part_map["wall_joins"]) == 4
    assert sorted(w["area_mm2"] for w in box.part_map["walls"]) == pytest.approx([24000, 24000, 32000, 32000])
    assert box.features["tube"]["is"] == "walls" and box.features["tube.1"]["centre_mm"] == pytest.approx([0, -20, 400], abs=1e-6)


@needs_gmsh
def test_a_section_with_branches_is_read_back_with_each_branch_standing_on_its_wall_as_a_tee(tmp_path):
    # ADR-0226 amendment 15: a wing box whose skins run past its spars, as a customer's surface model draws it: each skin one wall
    # with the spar webs standing on it (tees, the web the stem), not cut where they meet; the solver cuts them as it meshes
    sizes = {"width_mm": 300, "height_mm": 60, "inset_mm": 30, "length_mm": 800}
    far = {"size": "width_mm", "plus": {"size": "inset_mm", "times": -1}}
    box = part(branched([[0, 0], [{"size": "width_mm"}, 0]], [[{"size": "inset_mm"}, 0], [{"size": "inset_mm"}, {"size": "height_mm"}]],
                        [[far, 0], [far, {"size": "height_mm"}]], [[0, {"size": "height_mm"}], [{"size": "width_mm"}, {"size": "height_mm"}]],
                        length={"size": "length_mm"}), sizes=sizes)
    drawn = draw_recipe(read_recipe(box), tmp_path / "box.step")
    walls = {name: drawn.features[f"section.{k}"]["wall"] for k, name in enumerate(("lower", "front", "rear", "upper"), start=1)}
    assert len(drawn.part_map["walls"]) == 4 and drawn.features["section"]["walls"] == list(walls.values())
    tees = {(j["wall"], j["with"], j["stem"], j["angle_degrees"]) for j in drawn.part_map["wall_joins"]}
    assert tees == {(*sorted((walls[skin], walls[web]), key=lambda w: int(w[1:])), walls[web], 90.0)
                    for skin in ("lower", "upper") for web in ("front", "rear")}
    assert all(j["is"] == "tee" for j in drawn.part_map["wall_joins"])
    deeper = draw_recipe(with_sizes(read_recipe(box), {"height_mm": 80, "inset_mm": 40}), tmp_path / "deeper.step")
    assert sorted(w["area_mm2"] for w in deeper.part_map["walls"]) == pytest.approx([64000, 64000, 240000, 240000])
    # a lipped blade on a skin: the blade's corner is a turn of its own polyline, its foot a tee on the skin, at the angle it leaves it
    lean = part(branched([[0, 0], [100, 0]], [[35, 0], [35 + 30 / math.tan(math.radians(60)), 30], [60, 30]]))
    joins = draw_recipe(read_recipe(lean), tmp_path / "lean.step").part_map["wall_joins"]
    assert sorted((j["is"], j["angle_degrees"]) for j in joins) == [("corner", 60.0), ("tee", 60.0)]


@needs_gmsh
def test_a_sections_wall_drawn_in_two_pieces_with_a_branch_standing_between_them_is_read_as_a_meshing_model_draws_it(tmp_path):
    # ADR-0226 amendment 17: an I beam whose flanges each run straight on through the web's place, as a surface model drawn for
    # meshing draws one: each flange two walls in one plane (a smooth join), the web at a corner with each piece, nothing a tee
    half, height = {"size": "width_mm", "times": 0.5}, {"size": "height_mm"}
    beam = part(branched([[0, 0], [half, 0], [{"size": "width_mm"}, 0]], [[half, 0], [half, height]],
                         [[0, height], [half, height], [{"size": "width_mm"}, height]], length={"size": "length_mm"}),
                sizes={"width_mm": 20, "height_mm": 40, "length_mm": 200})
    drawn = draw_recipe(read_recipe(beam), tmp_path / "beam.step")
    walls = [drawn.features[f"section.{k}"]["wall"] for k in range(1, 6)]  # lower pieces, web, upper pieces
    assert sorted(w["area_mm2"] for w in drawn.part_map["walls"]) == pytest.approx([2000] * 4 + [8000])
    joins = {(frozenset((j["wall"], j["with"])), j["is"], j["angle_degrees"]) for j in drawn.part_map["wall_joins"]}
    assert joins == {(frozenset((walls[0], walls[1])), "smooth", 0.0), (frozenset((walls[3], walls[4])), "smooth", 0.0)} | {
        (frozenset((walls[2], piece)), "corner", 90.0) for piece in (walls[0], walls[1], walls[3], walls[4])}
    # the library's I beam, drawn for meshing by another program, is the same part
    library = part_map.read_part_map(Path(__file__).resolve().parents[2] / "library" / "fe-examples" / "i-beam-loaded-at-its-tip.step")
    assert same_part(drawn.part_map, library, 0.01, {"rotation": [[0, -1, 0], [1, 0, 0], [0, 0, 1]], "shift_mm": [10, 0, 0]})[0]
    # a web leaning from where the pieces meet: each piece's corner at the angle it turns to it
    lean = part(branched([[0, 0], [35, 0], [100, 0]], [[35, 0], [35 + 30 / math.tan(math.radians(60)), 30]]))
    joins = draw_recipe(read_recipe(lean), tmp_path / "lean.step").part_map["wall_joins"]
    assert sorted((j["is"], j["angle_degrees"]) for j in joins) == [("corner", 60.0), ("corner", 120.0), ("smooth", 0.0)]


@needs_gmsh
@pytest.mark.parametrize(("section", "branch", "joins"), [
    # a skin in two pieces and a blade in two, all four meeting at one line: each pair runs on, each piece at a corner to the other two
    ([[0, 30], [50, 30], [100, 30]], [[50, 0], [50, 30], [50, 60]],
     {("smooth", 0.0, (1, 2)), ("smooth", 0.0, (3, 4))} | {("corner", 90.0, (a, b)) for a in (1, 2) for b in (3, 4)}),
    # a whole skin, and a blade in two pieces, one standing on each face of it: two tees, the pieces running on from each other
    ([[0, 30], [100, 30]], [[50, 0], [50, 30], [50, 60]], {("tee", 90.0, (1, 2)), ("tee", 90.0, (1, 3)), ("smooth", 0.0, (2, 3))}),
    # the skin in two pieces, each standing on a whole blade: the same part the other way round
    ([[0, 30], [50, 30], [100, 30]], [[50, 0], [50, 60]], {("tee", 90.0, (3, 1)), ("tee", 90.0, (3, 2)), ("smooth", 0.0, (1, 2))}),
    # a whole blade drawn through a whole skin, leaning: one crossing, at the angle between their planes
    ([[0, 30], [100, 30]], [[20, 0], [80, 60]], {("crossing", 45.0, (1, 2))}),
])
def test_a_cross_is_drawn_as_the_file_draws_it_its_skin_and_blade_whole_or_in_pieces(tmp_path, section, branch, joins):
    # ADR-0226 amendment 20: a blade crossing a skin, each whole or in two pieces at the line where they cross, is drawn with the walls
    # and joins a surface model of it has; a polyline runs straight on there only where the other crosses it
    drawn = draw_recipe(read_recipe(part(branched(section, branch))), tmp_path / "cross.step")
    wall = {k: drawn.features[f"section.{k}"]["wall"] for k in range(1, len(section) + len(branch) - 1)}
    found = {(j["is"], j["angle_degrees"], frozenset((j["wall"], j["with"])), j["stem"]) for j in drawn.part_map["wall_joins"]}
    assert found == {(kind, angle, frozenset((wall[a], wall[b])), wall[b] if kind == "tee" else None) for kind, angle, (a, b) in joins}


@needs_gmsh
@pytest.mark.parametrize(("branches", "along", "areas", "tees", "kind"), [
    # a blade on the middle of a skin, stopping short of both its ends
    ([[[100, 0], [100, 40]]], [[50, 300]], [80000, 10000], [250], "stiffened panel"),
    # one end flush with the skin's
    ([[[100, 0], [100, 40]]], [[0, 300]], [80000, 12000], [300], "stiffened panel"),
    # a T stiffener running out, its blade and its cap along one part of the length: no I beam, its web shorter than a flange
    ([[[100, 0], [100, 40]], [[80, 40], [120, 40]]], [[50, 300], [50, 300]], [80000, 10000, 10000], [250, 250], "walls"),
    # two blades, one along the whole length and one running out at one end
    ([[[60, 0], [60, 40]], [[140, 0], [140, 40]]], [None, [100, 400]], [80000, 16000, 12000], [400, 300], "stiffened panel"),
])
def test_a_branch_along_part_of_the_length_is_drawn_standing_where_its_wall_runs(tmp_path, branches, along, areas, tees, kind):
    # ADR-0226 amendment 21: a branch runs from and to places along the length, a stiffener running out short of its skin's ends; the
    # reader reads it standing on its skin along that part (ADR-0167 amendment 9), and a web shorter than a flange is no beam
    # (amendment 14)
    drawn = draw_recipe(read_recipe(part(runs_out([[0, 0], [200, 0]], *branches, along=along))), tmp_path / "runs-out.step")
    area = {w["id"]: w["area_mm2"] for w in drawn.part_map["walls"]}
    assert [area[drawn.features[f"section.{k}"]["wall"]] for k in range(1, len(areas) + 1)] == pytest.approx(areas)
    assert sorted(j["length_mm"] for j in drawn.part_map["wall_joins"] if j["is"] == "tee") == pytest.approx(sorted(tees))
    assert drawn.part_map["kind"]["is"] == kind


@needs_gmsh
def test_a_cutout_in_a_wall_running_out_is_placed_along_the_part_from_where_its_sweep_starts(tmp_path):
    # amendment 21: a wall's own axes start where the part's sweep starts, whichever part of the length the wall runs
    blade = part(runs_out([[0, 0], [200, 0]], [[100, 0], [100, 40]], along=[[50, 300]]), cutout("h", [175, 20], "section.2", **ROUND))
    drawn = draw_recipe(read_recipe(blade), tmp_path / "holed.step")
    assert drawn.features["h"]["centre_mm"] == pytest.approx([100, 175, 20], abs=1e-6)
    with pytest.raises(RecipeRefused, match="lies outside it"):
        draw_recipe(read_recipe(part(runs_out([[0, 0], [200, 0]], [[100, 0], [100, 40]], along=[[50, 300]]),
                                     cutout("h", [25, 20], "section.2", **ROUND))), tmp_path / "off.step")


@needs_gmsh
def test_a_section_that_closes_round_a_cell_is_a_ring_of_walls_its_branches_standing_inside_it(tmp_path):
    # ADR-0226 amendment 18: a box beam stated as its section, the polyline ending where it starts, is the box a rectangle tube draws
    box = part(profile([[-15, -20], [15, -20], [15, 20], [-15, 20], [-15, -20]], 800, along="z"))
    drawn = draw_recipe(read_recipe(box), tmp_path / "box.step")
    assert drawn.part_map["kind"]["is"] == "box beam" and len(drawn.features["section"]["walls"]) == 4
    assert sorted((j["is"], j["angle_degrees"]) for j in drawn.part_map["wall_joins"]) == [("corner", 90.0)] * 4
    tubed = draw_recipe(read_recipe(part(tube({"is": "rectangle", "width_mm": 30, "height_mm": 40}, 800))), tmp_path / "tube.step")
    assert same_part(tubed.part_map, drawn.part_map, 1e-3) == (True, [])
    # two cells: a web standing inside the box on both its skins, and a hole in the box's side placed in that wall's own axes
    cells = part(branched([[0, 0], [300, 0], [300, 60], [0, 60], [0, 0]], [[120, 0], [120, 60]], length=800),
                 cutout("h", [400, 30], "section.2", **ROUND))
    drawn = draw_recipe(read_recipe(cells), tmp_path / "cells.step")
    walls = [drawn.features[f"section.{k}"]["wall"] for k in range(1, 6)]  # lower, side, upper, side, web
    assert sorted(w["area_mm2"] for w in drawn.part_map["walls"]) == pytest.approx([48000 - math.pi * 25, 48000, 48000, 240000, 240000])
    joins = {(frozenset((j["wall"], j["with"])), j["is"]) for j in drawn.part_map["wall_joins"]}
    assert joins == {(frozenset((walls[k], walls[(k + 1) % 4])), "corner") for k in range(4)} | {
        (frozenset((walls[4], walls[k])), "tee") for k in (0, 2)}
    assert drawn.features["h"]["centre_mm"] == pytest.approx([300, 400, 30], abs=1e-6)


def holed_box(*cutouts, inset=30):
    """The wing box of `test_a_section_with_branches_...` with cutouts in its walls: section.1 the lower skin, .2 and .3 the spars, .4
    the upper skin."""
    far = {"size": "width_mm", "plus": {"size": "inset_mm", "times": -1}}
    height = {"size": "height_mm"}
    box = branched([[0, 0], [{"size": "width_mm"}, 0]], [[{"size": "inset_mm"}, 0], [{"size": "inset_mm"}, height]], [[far, 0], [far, height]],
                   [[0, height], [{"size": "width_mm"}, height]], length={"size": "length_mm"})
    return part(box, *cutouts, sizes={"width_mm": 300, "height_mm": 60, "inset_mm": inset, "length_mm": 800})


@needs_gmsh
def test_holes_in_a_sections_walls_are_placed_along_the_part_and_across_each_wall(tmp_path):
    # ADR-0226 amendment 16: lightening holes in both spar webs, half way up each, and an access slot in the upper skin; a cutout in a
    # profile's wall lies in that wall's own axes, u along the part from where it starts, v across the wall from its lower edge
    half = {"size": "height_mm", "times": 0.5}
    row = {"count": 4, "step_mm": [200, 0]}
    box = holed_box(cutout("front", [100, half], "section.2", row, **{"is": "round", "diameter_mm": 30}),
                    cutout("rear", [100, half], "section.3", row, **{"is": "round", "diameter_mm": 30}),
                    cutout("access", [400, 150], "section.4", **{"is": "slot", "length_mm": 120, "width_mm": 50, "angle_degrees": 0}))
    drawn = draw_recipe(read_recipe(box), tmp_path / "box.step")
    walls = {w["id"]: w for w in drawn.part_map["walls"]}
    assert drawn.features["front.1"]["centre_mm"] == pytest.approx([30, 100, 30], abs=1e-6)
    assert drawn.features["rear.4"]["centre_mm"] == pytest.approx([270, 700, 30], abs=1e-6)
    assert drawn.features["access"]["centre_mm"] == pytest.approx([150, 400, 60], abs=1e-6)
    assert [len(walls[drawn.features[f"section.{k}"]["wall"]]["holes"]) for k in range(1, 5)] == [0, 4, 4, 1]
    assert walls[drawn.features["section.2"]["wall"]]["area_mm2"] == pytest.approx(60 * 800 - 4 * math.pi * 15**2, rel=1e-9)
    assert sorted(j["is"] for j in drawn.part_map["wall_joins"]) == ["tee"] * 4  # each web still stands whole on both skins
    deeper = draw_recipe(with_sizes(read_recipe(box), {"height_mm": 90}), tmp_path / "deeper.step")
    assert deeper.features["front.1"]["centre_mm"] == pytest.approx([30, 100, 45], abs=1e-6)  # still half way up the web


@needs_gmsh
@pytest.mark.parametrize("described, says", [
    (holed_box(cutout("h", [400, 30], "section.1", **ROUND)),
     "The cutout h in the wall section.1 reaches the wall section.2, which stands on it; a cutout lies at least 0.001 mm clear"),
    (holed_box(cutout("h", [400, 58], "section.2", **ROUND)), "in the wall section.2, reaches its edge; a cutout in a wall of a profile"),
    (holed_box(cutout("h", [400, 30], "section.2", **ROUND), cutout("g", [405, 30], "section.2", **ROUND)), "The cutouts h and g meet"),
    (holed_box(cutout("h", [900, 30], "section.2", **ROUND)), "lies outside it, so it cuts nothing"),
])
def test_a_hole_in_a_sections_wall_that_reaches_its_edge_or_a_wall_standing_on_it_is_refused(tmp_path, described, says):
    with pytest.raises(RecipeRefused, match=re.escape(says)):
        draw_recipe(read_recipe(described), tmp_path / "part.step")
    assert not list(tmp_path.iterdir())


@needs_gmsh
def test_a_channel_of_flanges_and_a_flange_on_a_flange(tmp_path):
    u = part(rectangle(300, 60), flange(at=(0, 150, 0), height=30, ident="left"), flange(at=(60, 150, 0), height=30, ident="right"))
    drawn = draw_recipe(read_recipe(u), tmp_path / "u.step")
    assert drawn.part_map["kind"]["is"] == "bent strip" and len(drawn.part_map["wall_joins"]) == 2
    lip = part(rectangle(300, 60), flange(at=(60, 150, 0), height=30, ident="side"),
               flange("side", (60, 150, 30), 10, side="b", ident="lip"))  # side A of a wall at x = 60 faces +x
    drawn = draw_recipe(read_recipe(lip), tmp_path / "lip.step")
    walls = {w["id"]: w for w in drawn.part_map["walls"]}
    assert walls[drawn.features["lip"]["wall"]]["centre_mm"] == pytest.approx([55, 150, 30], abs=1e-6)  # turned in, over the plate
    assert drawn.part_map["kind"]["is"] == "bent strip"


@needs_gmsh
@pytest.mark.parametrize("described, says", [
    (part(rectangle(), flange(at=(120, 200, 0))), "as near two edges of plate"),
    (part(sheet("web", **{"is": "airfoil", "naca": "0012", "chord_mm": 300}), flange("web", (150, 30, 0), 10)), "not straight"),
    (part(rectangle(), profile([[50, -10], [50, 10]], 300, along="y")), "walls plate and section.1 meet where no move joins them"),
    (part(rectangle(), flange(at=(120, 100, 0), ident="one"), flange(at=(120, 100, 0), ident="two")), "walls one and two meet"),
    (part(rectangle(), flange(at=(120, 100, 0), ident="one"), flange(at=(60, 200, 0), ident="two")), "walls one and two meet"),  # a corner
])
def test_walls_that_meet_where_no_move_joins_them_are_refused(tmp_path, described, says):
    with pytest.raises(RecipeRefused, match=says):
        draw_recipe(read_recipe(described), tmp_path / "part.step")
    assert not list(tmp_path.iterdir())


# --- bent flanges (ADR-0226 amendment 5) ---------------------------------------------------------------------------------------------


def bent(move, radius):
    return {**move, "bend_radius_mm": radius}


@needs_gmsh
def test_a_bent_flange_is_its_bend_and_its_flat_its_sizes_reaching_the_edge_drawn_sharp(tmp_path):
    # a 59 x 80 plate and a 39 mm leg square on it, bent 4 mm: each flat stops 4 mm short of the edge they would meet at drawn sharp
    described = part(rectangle(80, 59), bent(flange(at=(0, 40, 0), height=39, ident="leg"), {"size": "bend_mm"}), sizes={"bend_mm": 4})
    drawn = draw_recipe(read_recipe(described), tmp_path / "l.step")
    walls = {w["id"]: w for w in drawn.part_map["walls"]}
    plate, leg, bend = (walls[drawn.features[f]["wall"]] for f in ("plate", "leg", "leg.bend"))
    assert plate["area_mm2"] == pytest.approx(55 * 80) and leg["area_mm2"] == pytest.approx(35 * 80)
    assert bend["shape"] == {"is": "curved one way", "radius_mm": [4.0, 4.0]}
    assert bend["area_mm2"] == pytest.approx(4 * math.pi / 2 * 80)
    assert sorted((j["is"], j["angle_degrees"]) for j in drawn.part_map["wall_joins"]) == [("smooth", 0.0)] * 2
    assert sorted(drawn.edge_names[bend["id"]].values()) == ["side.1", "side.2", "side.3", "side.4"]
    assert drawn.boxes[bend["id"]] == [pytest.approx([0, 0, 0], abs=1e-9), pytest.approx([4, 80, 4], abs=1e-9)]
    # the radius changed: the flats change with it, the part's sizes do not
    larger = draw_recipe(with_sizes(read_recipe(described), {"bend_mm": 10}), tmp_path / "larger.step")
    walls = {w["id"]: w for w in larger.part_map["walls"]}
    assert walls[larger.features["plate"]["wall"]]["area_mm2"] == pytest.approx(49 * 80)
    assert walls[larger.features["leg"]["wall"]]["area_mm2"] == pytest.approx(29 * 80)


@needs_gmsh
def test_a_lipped_channel_bent_at_each_edge_is_nine_walls_joined_smoothly(tmp_path):
    lipped = part(rectangle(300, 60), bent(flange(at=(0, 150, 0), height=30, ident="left"), 3),
                  bent(flange(at=(60, 150, 0), height=30, ident="right"), 3), bent(flange("left", (0, 150, 30), 10, ident="left-lip"), 2),
                  bent(flange("right", (60, 150, 30), 10, side="b", ident="right-lip"), 2))
    drawn = draw_recipe(read_recipe(lipped), tmp_path / "lipped.step")
    assert len(drawn.part_map["walls"]) == 9
    assert {j["is"] for j in drawn.part_map["wall_joins"]} == {"smooth"} and len(drawn.part_map["wall_joins"]) == 8
    walls = {w["id"]: w for w in drawn.part_map["walls"]}
    side = walls[drawn.features["right"]["wall"]]
    assert side["area_mm2"] == pytest.approx((30 - 3 - 2) * 300)  # its flat taken back at its foot by its bend, at its top by its lip's
    assert walls[drawn.features["right-lip"]["wall"]]["centre_mm"] == pytest.approx([60 - 2 - 4, 150, 30], abs=1e-6)  # turned in


@needs_gmsh
@pytest.mark.parametrize("described, says", [
    (part(sheet("plate", **{"is": "rectangle", "length_mm": 200, "width_mm": 120, "corner_radius_mm": 5}), bent(flange(), 3)),
     "stands on a side of plate whose corners are rounded"),
    (part(rectangle(), cutout("n", [60, 200], **{"is": "rectangle", "width_mm": 20, "height_mm": 20}), bent(flange(at=(60, 190, 0)), 3)),
     "no whole side of its outline or its quadrilateral"),
    (part(rectangle(), cutout("h", [60, 190], **ROUND), bent(flange(), 6)), "The cutout h lies where the bend of lip is drawn"),
    (part(rectangle(), bent(flange(), 3), flange(at=(120, 100, 0), ident="side")), "The flange side stands on a side of plate that the bend "
                                                                                   "of lip shortens"),
    (part(rectangle(10, 120), bent(flange(at=(60, 10, 0)), 20)), "more than the sides beside it are long"),
    (part(rectangle(), bent(flange(height=3), 5)), "take back more than it is high or long"),
])
def test_a_bend_that_cannot_be_drawn_is_refused_saying_why(tmp_path, described, says):
    with pytest.raises(RecipeRefused, match=says):
        draw_recipe(read_recipe(described), tmp_path / "part.step")
    assert not list(tmp_path.iterdir())


# --- cutouts in a flange (ADR-0226 amendment 6) ------------------------------------------------------------------------------------

SLOT = {"is": "slot", "length_mm": 20, "width_mm": 8, "angle_degrees": 30}


@needs_gmsh
def test_a_flanges_cutouts_are_placed_along_its_edge_and_up_it_and_cut_from_its_flat(tmp_path):
    # the lip stands on the plate's far side (y = 200), x from 0 to 120: u runs along x from 0, v up the lip; a hole and a row of slots
    described = part(rectangle(), flange(), cutout("h", [60, 25], "lip", **ROUND),
                     cutout("s", [20, 20], "lip", repeat={"count": 2, "step_mm": [80, 0]}, **SLOT))
    drawn = draw_recipe(read_recipe(described), tmp_path / "lip.step")
    walls = {w["id"]: w for w in drawn.part_map["walls"]}
    lip = walls[drawn.features["lip"]["wall"]]
    assert lip["area_mm2"] == pytest.approx(120 * 50 - 25 * math.pi - 2 * (12 * 8 + 16 * math.pi))
    assert {f: drawn.features[f]["centre_mm"] for f in ("h", "s.1", "s.2")} == {
        "h": pytest.approx([60, 200, 25], abs=1e-6), "s.1": pytest.approx([20, 200, 20], abs=1e-6),
        "s.2": pytest.approx([100, 200, 20], abs=1e-6)}
    assert all(drawn.features[f]["wall"] == lip["id"] for f in ("h", "s.1", "s.2"))
    # turned 60 degrees away from the plate's side A: v runs up the lip as it leans
    leaning = draw_recipe(read_recipe(part(rectangle(), flange(angle=60, side="b"), cutout("h", [60, 20], "lip", **ROUND))),
                          tmp_path / "leaning.step")
    assert leaning.features["h"]["centre_mm"] == pytest.approx([60, 200 + 20 * math.cos(math.radians(60)),
                                                                -20 * math.sin(math.radians(60))], abs=1e-6)
    # on a flange standing on the side x = 120, u runs along +y from its end at y = 0
    side = draw_recipe(read_recipe(part(rectangle(), flange(at=(120, 100, 0), ident="side"), cutout("h", [150, 30], "side", **ROUND))),
                       tmp_path / "side.step")
    assert side.features["h"]["centre_mm"] == pytest.approx([120, 150, 30], abs=1e-6)


@needs_gmsh
def test_a_bent_flanges_holes_are_placed_from_the_edge_drawn_sharp(tmp_path):
    # the lip bent 4 mm: its flat starts 4 mm up, and a hole 25 mm up is still 25 mm above where the walls would meet drawn sharp
    described = part(rectangle(), bent(flange(), 4), bent(flange("lip", (60, 200, 50), 15, ident="top"), 3),
                     cutout("h", [60, 30], "lip", **{"is": "round", "diameter_mm": 6}),
                     cutout("g", [60, 8], "top", **{"is": "round", "diameter_mm": 6}))
    drawn = draw_recipe(read_recipe(described), tmp_path / "bent.step")
    assert drawn.features["h"]["centre_mm"] == pytest.approx([60, 200, 30], abs=1e-6)
    assert drawn.features["g"]["centre_mm"] == pytest.approx([60, 208, 50], abs=1e-6)
    walls = {w["id"]: w for w in drawn.part_map["walls"]}
    assert walls[drawn.features["lip"]["wall"]]["area_mm2"] == pytest.approx((50 - 4 - 3) * 120 - 9 * math.pi)


@needs_gmsh
@pytest.mark.parametrize("described, says", [
    (part(rectangle(), bent(flange(), 4), cutout("h", [60, 7], "lip", **ROUND)), "The cutout h lies where the bend of lip is drawn"),
    (part(rectangle(), bent(flange(), 4), bent(flange("lip", (60, 200, 50), 15, ident="top"), 3),
          cutout("h", [60, 45], "lip", **{"is": "round", "diameter_mm": 6})), "The cutout h lies where the bend of top is drawn"),
    (part(rectangle(), flange(), cutout("h", [60, 47], "lip", **ROUND)),
     "The cutout h, centred at [60, 47] mm in the flange lip, reaches its edge; a cutout in a flange is a hole"),
    (part(rectangle(), flange(), cutout("h", [60, 80], "lip", **ROUND)), "lies outside it, so it cuts nothing"),
    (part(rectangle(), flange(), cutout("h", [60, 25], "lip", **ROUND), cutout("g", [66, 25], "lip", **ROUND)), "The cutouts h and g meet"),
])
def test_a_flanges_cutout_that_is_no_hole_in_its_flat_is_refused_saying_why(tmp_path, described, says):
    with pytest.raises(RecipeRefused, match=re.escape(says)):
        draw_recipe(read_recipe(described), tmp_path / "part.step")
    assert not list(tmp_path.iterdir())


# --- flanges along part of a side (ADR-0226 amendment 7) ---------------------------------------------------------------------------

def tab(length, along, **changed):
    return {**flange(**changed), "length_mm": length, "along_mm": along}


@needs_gmsh
def test_a_flange_along_part_of_a_side_stands_where_its_middle_is_placed_along_that_side(tmp_path):
    # the far side (y = 200) runs along x from 0: a tab 40 long centred 45 along it stands from x = 25 to 65; its hole is placed from
    # its own end, so 10 along it is x = 35
    drawn = draw_recipe(read_recipe(part(rectangle(), tab(40, 45), cutout("h", [10, 25], "lip", **ROUND))), tmp_path / "tab.step")
    walls = {w["id"]: w for w in drawn.part_map["walls"]}
    lip, plate = walls[drawn.features["lip"]["wall"]], walls[drawn.features["plate"]["wall"]]
    assert lip["area_mm2"] == pytest.approx(40 * 50 - 25 * math.pi) and plate["area_mm2"] == pytest.approx(200 * 120)
    assert lip["centre_mm"][0] == pytest.approx((2000 * 45 - 25 * math.pi * 35) / (2000 - 25 * math.pi), abs=1e-6)
    assert drawn.features["h"]["centre_mm"] == pytest.approx([35, 200, 25], abs=1e-6)
    assert [(j["is"], j["angle_degrees"]) for j in drawn.part_map["wall_joins"]] == [("corner", 90.0)]
    assert sorted(drawn.edge_names[plate["id"]].values()) == ["side.1", "side.2", "side.3/1", "side.3/2", "side.3/3", "side.4"]
    # two tabs on one side, and one on the side x = 120, which runs along y from 0: 150 along it is y = 150
    two = draw_recipe(read_recipe(part(rectangle(), tab(30, 20, ident="one"), tab(30, 100, ident="two"),
                                       tab(50, 150, at=(120, 100, 0), ident="side"))), tmp_path / "tabs.step")
    walls = {w["id"]: w for w in two.part_map["walls"]}
    assert [walls[two.features[f]["wall"]]["centre_mm"] for f in ("one", "two", "side")] == [
        pytest.approx([20, 200, 25], abs=1e-6), pytest.approx([100, 200, 25], abs=1e-6), pytest.approx([120, 150, 25], abs=1e-6)]
    assert len(two.part_map["wall_joins"]) == 3


@needs_gmsh
def test_a_bent_flange_along_part_of_a_side_notches_its_sheet_under_its_bend(tmp_path):
    # bent 3 mm: under the tab the plate's flat stops 3 mm short of the edge drawn sharp, a notch 40 long; beside it the plate runs to
    # that edge. At an end of the side, the corner moves in instead.
    drawn = draw_recipe(read_recipe(part(rectangle(), bent(tab(40, 60), 3))), tmp_path / "tab.step")
    walls = {w["id"]: w for w in drawn.part_map["walls"]}
    plate, lip, bend = (walls[drawn.features[f]["wall"]] for f in ("plate", "lip", "lip.bend"))
    assert plate["area_mm2"] == pytest.approx(200 * 120 - 40 * 3) and lip["area_mm2"] == pytest.approx(47 * 40)
    assert bend["area_mm2"] == pytest.approx(3 * math.pi / 2 * 40)
    assert len(next(lp for lp in plate["loops"] if lp["is"] == "outline")["pieces"]) == 8
    at_end = draw_recipe(read_recipe(part(rectangle(), bent(tab(40, 100), 3))), tmp_path / "end.step")
    plate = next(w for w in at_end.part_map["walls"] if w["id"] == at_end.features["plate"]["wall"])
    assert plate["area_mm2"] == pytest.approx(200 * 120 - 40 * 3)
    assert len(next(lp for lp in plate["loops"] if lp["is"] == "outline")["pieces"]) == 6
    # two tabs, bent, and a whole flange bent on the next side: each notched where it stands, the corners apart
    both = draw_recipe(read_recipe(part(rectangle(), bent(tab(30, 20, ident="one"), 3), bent(tab(30, 100, ident="two"), 3),
                                        bent(flange(at=(120, 100, 0), ident="side"), 2))), tmp_path / "both.step")
    plate = next(w for w in both.part_map["walls"] if w["id"] == both.features["plate"]["wall"])
    assert plate["area_mm2"] == pytest.approx(200 * 120 - 2 * 30 * 3 - 200 * 2)
    assert len(both.part_map["walls"]) == 7 and {j["is"] for j in both.part_map["wall_joins"]} == {"smooth"}


@pytest.mark.parametrize("described, says", [
    (part(rectangle(), {**flange(), "length_mm": 40}), "states its length along its edge and where its middle is along it together"),
    (part(rectangle(), tab(0, 60)), "The flange lip's length along its edge is 0 mm"),
])
def test_a_flange_along_part_of_a_side_stated_wrong_is_refused_saying_why(described, says):
    with pytest.raises(RecipeRefused, match=says):
        read_recipe(described)


@needs_gmsh
@pytest.mark.parametrize("described, says", [
    (part(rectangle(), tab(40, 110)), "The flange lip runs from 90 mm to 130 mm along its edge of plate, which is 120 mm long"),
    (part(rectangle(), tab(40, 20.0005)), "The flange lip stops 0.0005 mm short of an end of its edge of plate"),
    (part(rectangle(), bent(tab(40, 30, ident="one"), 3), tab(40, 60, ident="two")),
     "The flanges two and one stand on parts of one side of plate that meet"),
    (part(rectangle(), tab(40, 30, ident="one"), tab(40, 60, ident="two")), "The walls one and two meet where no move joins them"),
    (part(rectangle(), bent(tab(40, 100), 3), tab(50, 175, at=(120, 100, 0), ident="side")),
     "The flange side stands on a side of plate that the bend of lip shortens"),
    (part(rectangle(), flange(at=(120, 100, 0), ident="side"), bent(tab(50, 100, wall="side", at=(120, 100, 50), height=10, ident="top"), 2)),
     "The flange top is bent along part of a side of the flange side; a bend along part of a side stands on a sheet today"),
    (part(rectangle(), bent(tab(40, 60), 3), cutout("h", [60, 193], **ROUND)), "The cutout h lies where the bend of lip is drawn"),
])
def test_a_flange_along_part_of_a_side_that_cannot_be_drawn_is_refused_saying_why(tmp_path, described, says):
    with pytest.raises(RecipeRefused, match=re.escape(says)):
        draw_recipe(read_recipe(described), tmp_path / "part.step")
    assert not list(tmp_path.iterdir())


# --- tabs set in from their edge, with bend reliefs (ADR-0226 amendment 12) --------------------------------------------------------

def cad_tab(length, along, inset=None, relief=None, radius=None, **changed):
    """A tab as a CAD program draws it: set in `inset` from its edge, with reliefs (width, depth) beside its ends, bent or sharp."""
    move = tab(length, along, **changed)
    if inset is not None:
        move["inset_mm"] = inset
    if relief is not None:
        move["relief_width_mm"], move["relief_depth_mm"] = relief
    return bent(move, radius) if radius else move


def outline_of(drawn, feature="plate"):
    wall = next(w for w in drawn.part_map["walls"] if w["id"] == drawn.features[feature]["wall"])
    return wall, [tuple(round(v, 6) + 0.0 for v in pc["from_mm"][:2]) for pc in next(lp for lp in wall["loops"] if lp["is"] == "outline")["pieces"]]


@needs_gmsh
def test_a_tab_set_in_from_its_edge_with_reliefs_notches_its_sheet_as_a_cad_program_draws_it(tmp_path):
    # the far side (y = 200) runs along x; a tab 40 long centred 60 along it, set in 1 mm: the walls meet on y = 199, and the plate is
    # notched under the tab to that line and on by its bend (3 mm), to y = 196; a relief 1.5 wide beside each end reaches 5 mm past
    # the line, to y = 194. Beside the reliefs the plate runs out to its edge.
    drawn = draw_recipe(read_recipe(part(rectangle(), cad_tab(40, 60, 1, (1.5, 5), 3))), tmp_path / "tab.step")
    plate, points = outline_of(drawn)
    assert plate["area_mm2"] == pytest.approx(200 * 120 - 40 * 4 - 2 * 1.5 * 6)
    assert points == [(0, 0), (120, 0), (120, 200), (81.5, 200), (81.5, 194), (80, 194), (80, 196), (40, 196), (40, 194), (38.5, 194),
                      (38.5, 200), (0, 200)]
    walls = {w["id"]: w for w in drawn.part_map["walls"]}
    lip, bend = walls[drawn.features["lip"]["wall"]], walls[drawn.features["lip.bend"]["wall"]]
    assert lip["area_mm2"] == pytest.approx(47 * 40) and lip["centre_mm"][1] == pytest.approx(199)
    assert bend["area_mm2"] == pytest.approx(3 * math.pi / 2 * 40)
    # sharp, the plate is notched to the line the walls meet on; set in alone, it steps out beside the tab
    sharp = draw_recipe(read_recipe(part(rectangle(), cad_tab(40, 60, 1, (1.5, 5)))), tmp_path / "sharp.step")
    plate, points = outline_of(sharp)
    assert plate["area_mm2"] == pytest.approx(200 * 120 - 40 * 1 - 2 * 1.5 * 6) and len(points) == 12
    assert [(j["is"], j["angle_degrees"]) for j in sharp.part_map["wall_joins"]] == [("corner", 90.0)]
    assert next(w for w in sharp.part_map["walls"] if w["id"] == sharp.features["lip"]["wall"])["centre_mm"] == pytest.approx(
        [60, 199, 25], abs=1e-6)
    stepped = draw_recipe(read_recipe(part(rectangle(), cad_tab(40, 60, 1))), tmp_path / "stepped.step")
    plate, points = outline_of(stepped)
    assert plate["area_mm2"] == pytest.approx(200 * 120 - 40) and len(points) == 8
    # relieved alone, the notches start at the edge; a tab run to the end of its side is relieved at its other end only, and set
    # in, the corner it runs to moves in
    relieved = draw_recipe(read_recipe(part(rectangle(), cad_tab(40, 60, None, (1.5, 5), 3))), tmp_path / "relieved.step")
    assert outline_of(relieved)[0]["area_mm2"] == pytest.approx(200 * 120 - 40 * 3 - 2 * 1.5 * 5)
    at_end = draw_recipe(read_recipe(part(rectangle(), cad_tab(40, 100, 1, (1.5, 5), 3))), tmp_path / "end.step")
    plate, points = outline_of(at_end)
    assert plate["area_mm2"] == pytest.approx(200 * 120 - 40 * 4 - 1.5 * 6)
    assert (120, 196) in points and (120, 200) not in points and len(points) == 8


def obround(move):
    return {**move, "relief_shape": "obround"}


@needs_gmsh
def test_a_tabs_round_ended_reliefs_are_notched_to_a_half_circle_as_wide_as_them(tmp_path):
    # reliefs 2 wide and 6 deep from where the walls meet (y = 199), their ends round (ADR-0226 amendment 13): straight sides down to
    # y = 194, then a half circle of radius 1 to the bottom at y = 193; each a slot across the side, so a notch of the plate
    drawn = draw_recipe(read_recipe(part(rectangle(), obround(cad_tab(40, 60, 1, (2, 6), 3)))), tmp_path / "round.step")
    plate, points = outline_of(drawn)
    assert plate["area_mm2"] == pytest.approx(200 * 120 - 40 * 4 - 2 * (2 * 6 + math.pi / 2))
    pieces = next(lp for lp in plate["loops"] if lp["is"] == "outline")["pieces"]
    arcs = [pc for pc in pieces if pc["is"] == "arc"]
    assert len(arcs) == 4 and {pc["radius_mm"] for pc in arcs} == {1.0} and sum(abs(pc["turn_degrees"]) for pc in arcs) == pytest.approx(360)
    assert sorted({round(pc["centre_mm"][0], 6) for pc in arcs}) == [39, 81] and {round(pc["centre_mm"][1], 6) for pc in arcs} == {194}
    assert {"lip.relief.1", "lip.relief.2"} <= set(drawn.features)
    # a tab run to the end of its side has one, at its other end
    at_end = draw_recipe(read_recipe(part(rectangle(), obround(cad_tab(40, 100, 1, (2, 6), 3)))), tmp_path / "end.step")
    assert outline_of(at_end)[0]["area_mm2"] == pytest.approx(200 * 120 - 40 * 4 - (2 * 6 + math.pi / 2))
    assert "lip.relief.1" not in at_end.features and "lip.relief.2" in at_end.features
    # a round starting where the bend ends (4 deep from where the walls meet, the bend 3 back): the slot's straight side meets the
    # strip the bend takes at its corner
    touching = draw_recipe(read_recipe(part(rectangle(), obround(cad_tab(40, 60, 1, (2, 4), 3)))), tmp_path / "touching.step")
    assert outline_of(touching)[0]["area_mm2"] == pytest.approx(200 * 120 - 40 * 4 - 2 * (2 * 4 + math.pi / 2))


@pytest.mark.parametrize("described, says", [
    (part(rectangle(), {**tab(40, 60), "relief_width_mm": 2}), "states its bend reliefs' width and depth together, or neither"),
    (part(rectangle(), {**flange(), "relief_width_mm": 2, "relief_depth_mm": 5}),
     "stands along its whole edge, and bend reliefs belong to a tab"),
    (part(rectangle(), {**flange(), "inset_mm": 1}), "stands along its whole edge, and an inset belong to a tab"),
    (part(rectangle(), cad_tab(40, 60, 0)), "The flange lip's inset from its edge is 0 mm"),
    (part(rectangle(), obround(tab(40, 60))), "states the shape of bend reliefs it does not have"),
    (part(rectangle(), {**cad_tab(40, 60, None, (2, 6)), "relief_shape": "round"}), "a relief is a rectangle or obround"),
])
def test_a_tab_set_in_or_relieved_stated_wrong_is_refused_saying_why(described, says):
    with pytest.raises(RecipeRefused, match=re.escape(says)):
        read_recipe(described)


@needs_gmsh
@pytest.mark.parametrize("described, says", [
    (part(rectangle(), cad_tab(40, 60, 1, (1.5, 3), 3)),
     "The bend reliefs of lip are 3 mm deep, and its bend takes the sheet 3 mm back; a relief reaches at least"),
    (part(rectangle(), cad_tab(40, 21, None, (2, 5))), "The bend reliefs of lip, 2 mm wide beside its ends, run past the ends of its side"),
    (part(rectangle(), cad_tab(30, 20, None, (3, 5), ident="one"), cad_tab(30, 55, None, (3, 5), ident="two")),
     "The flanges one and two stand on parts of one side of plate that meet"),
    (part(rectangle(), flange(at=(120, 100, 0), ident="side"), cad_tab(50, 100, 1, wall="side", at=(120, 100, 50), height=10, ident="top")),
     "The flange top is set in from its edge and stands on the flange side; a tab with bend reliefs or set in from its edge stands on a "
     "sheet"),
    (part(rectangle(), obround(cad_tab(40, 60, 1, (4, 4), 3))),
     "The bend reliefs of lip are 4 mm deep and 4 mm wide, so their round ends start 2 mm in, and its bend takes the sheet 3 mm back; a "
     "round-ended relief's round starts where its bend ends or past it"),
    (part(rectangle(), obround(cad_tab(40, 60, 1, (2, 1)))),
     "The bend reliefs of lip are 1 mm deep and 2 mm wide, so their round ends start 0 mm in from where its walls meet; a round-ended "
     "relief's straight sides reach at least 0.001 mm past that line"),
    (part(rectangle(10, 120), cad_tab(40, 100, 6, None, 5, at=(60, 10, 0))),
     "The bend of lip takes 11 mm back from its side of plate, more than the sides beside it are long"),
])
def test_a_tab_set_in_or_relieved_that_cannot_be_drawn_is_refused_saying_why(tmp_path, described, says):
    with pytest.raises(RecipeRefused, match=re.escape(says)):
        draw_recipe(read_recipe(described), tmp_path / "part.step")
    assert not list(tmp_path.iterdir())


# --- a sheet laid on another (amendment 4) -----------------------------------------------------------------------------------------


def laid(ident, under, at, side="a", gap=None, length=100, width=25):
    move = rectangle(length, width, ident)
    move["on"] = {"sheet": under, "side": side, "gap_mm": gap or {"size": "bond_gap_mm"}, "at_mm": at}
    return move


def lap(**changed):
    """A single lap joint: two adherends, the second laid on the first at the far end, overlapping by `overlap_mm`."""
    sizes = {"length_mm": 100, "width_mm": 25, "overlap_mm": 12.5, "bond_gap_mm": 2.2} | changed
    adherend = {"length_mm": {"size": "length_mm"}, "width_mm": {"size": "width_mm"}}
    upper = sheet("upper", **{"is": "rectangle", **adherend})
    upper["on"] = {"sheet": "lower", "side": "a", "gap_mm": {"size": "bond_gap_mm"},
                   "at_mm": [0, {"size": "length_mm", "plus": {"size": "overlap_mm", "times": -1}}]}
    return part(sheet("lower", **{"is": "rectangle", **adherend}), upper, sizes=sizes)


@needs_gmsh
def test_a_single_lap_is_two_walls_apart_by_the_named_gap_and_says_what_the_setup_bonds(tmp_path):
    recipe = read_recipe(lap())
    assert {"move": "upper", "field": "on.gap_mm", "terms": [{"size": "bond_gap_mm", "times": 1.0}], "plus": 0.0} in uses(recipe)
    drawn = draw_recipe(recipe, tmp_path / "lap.step")
    walls = {w["id"]: w for w in drawn.part_map["walls"]}
    assert len(walls) == 2 and not drawn.part_map["wall_joins"] and not drawn.part_map["body_joins"]
    lower, upper = drawn.features["lower"]["wall"], drawn.features["upper"]["wall"]
    assert walls[lower]["centre_mm"] == pytest.approx([12.5, 50, 0], abs=1e-6)
    assert walls[upper]["centre_mm"] == pytest.approx([12.5, 137.5, 2.2], abs=1e-6)
    assert all(walls[w]["drawn_as"] == "mid-surface" and walls[w]["shape"]["is"] == "flat" for w in walls)
    assert drawn.features["upper"]["laid_on"] == {"wall": lower, "sheet": "lower", "side": "a", "gap_mm": pytest.approx(2.2),
                                                  "gap_from": {"terms": [{"size": "bond_gap_mm", "times": 1.0}], "plus": 0.0},
                                                  "overlap_mm2": pytest.approx(312.5), "overlap_box_mm": [[0, 87.5], [25, 100]]}
    assert "laid_on" not in drawn.features["lower"]
    assert drawn.boxes[upper] == [[0, 87.5, 2.2], [25, 187.5, 2.2]]
    assert sorted(drawn.edge_names[upper].values()) == ["side.1", "side.2", "side.3", "side.4"]
    # the layup stage changes the gap through its named size: the laid wall moves with it and nothing else does
    thicker = draw_recipe(with_sizes(recipe, {"bond_gap_mm": 2.5}), tmp_path / "thicker.step")
    moved = {w["id"]: w for w in thicker.part_map["walls"]}
    assert moved[thicker.features["upper"]["wall"]]["centre_mm"] == pytest.approx([12.5, 137.5, 2.5], abs=1e-6)
    assert moved[thicker.features["lower"]["wall"]]["centre_mm"] == walls[lower]["centre_mm"]
    longer = draw_recipe(with_sizes(recipe, {"overlap_mm": 20}), tmp_path / "longer.step")
    assert longer.features["upper"]["laid_on"]["overlap_box_mm"] == [[0, 80], [25, 100]]


@needs_gmsh
def test_a_double_lap_lays_a_strap_on_each_side_and_a_gap_may_be_a_sum_of_thicknesses(tmp_path):
    """Two outer straps on the two sides of one centre adherend; the gap stated as half of each thickness and the adhesive's."""
    gap = {"size": "t_inner_mm", "times": 0.5, "plus": {"size": "t_outer_mm", "times": 0.5, "plus": {"size": "adhesive_mm"}}}
    double = part(rectangle(150, 25, "inner"), laid("top", "inner", [0, 140], "a", gap), laid("bottom", "inner", [0, 140], "b", gap),
                  sizes={"t_inner_mm": 3.0, "t_outer_mm": 1.5, "adhesive_mm": 0.2})
    drawn = draw_recipe(read_recipe(double), tmp_path / "double.step")
    walls = {w["id"]: w for w in drawn.part_map["walls"]}
    assert len(walls) == 3 and not drawn.part_map["wall_joins"]
    assert walls[drawn.features["top"]["wall"]]["centre_mm"][2] == pytest.approx(2.45)
    assert walls[drawn.features["bottom"]["wall"]]["centre_mm"][2] == pytest.approx(-2.45)
    bottom = drawn.features["bottom"]["laid_on"]
    assert bottom["side"] == "b" and bottom["wall"] == drawn.features["inner"]["wall"] and bottom["overlap_mm2"] == pytest.approx(250)
    assert [t["size"] for t in bottom["gap_from"]["terms"]] == ["t_inner_mm", "t_outer_mm", "adhesive_mm"]


@needs_gmsh
def test_a_doubler_has_its_own_cutouts_in_its_plane_and_the_skins_flange_stands_clear_of_it(tmp_path):
    doubler = laid("doubler", "plate", [20, 50], gap={"size": "bond_gap_mm"}, length=100, width=80)
    described = part(rectangle(), doubler, cutout("bolt", [60, 100], "doubler", **ROUND), cutout("bolt-skin", [60, 100], **ROUND),
                     cutout("edge", [60, 150], "doubler", **{"is": "rectangle", "width_mm": 20, "height_mm": 10}),
                     flange(at=(60, 200, 0), height=20), sizes={"bond_gap_mm": 1.5})
    drawn = draw_recipe(read_recipe(described), tmp_path / "doubler.step")
    on = drawn.features["doubler"]["wall"]
    assert drawn.features["bolt"] == {"is": "hole", "wall": on, "hole": drawn.features["bolt"]["hole"], "centre_mm": [60, 100, 1.5]}
    assert drawn.features["bolt-skin"]["wall"] == drawn.features["plate"]["wall"]
    assert drawn.features["edge"]["is"] == "notch" and drawn.features["edge"]["centre_mm"] == [60, 150, 1.5]
    assert any(name.startswith("edge:side.") for name in drawn.edge_names[on].values())
    # the bond is where both walls are: the doubler less half its 20 x 10 mm notch and the bolt hole both have
    assert drawn.features["doubler"]["laid_on"]["overlap_mm2"] == pytest.approx(80 * 100 - 100 - math.pi * 25, rel=1e-9)
    assert len(drawn.part_map["wall_joins"]) == 1  # the flange, on the skin's far edge


@pytest.mark.parametrize("described, says", [
    (part(rectangle(), laid("doubler", "plate", [0, 0], gap=1.5)), "doubler's gap to plate is stated as a number: state it as a named size"),
    (part(rectangle(), laid("doubler", "skin", [0, 0]), sizes={"bond_gap_mm": 1}), "laid on skin, which is no sheet before it"),
    (part(rectangle(), laid("one", "plate", [0, 0]), laid("two", "one", [0, 0]), sizes={"bond_gap_mm": 1}),
     "two is laid on one, which is itself laid on plate: lay both on the sheet under them"),
    (part(rectangle(), laid("doubler", "plate", [0, 0], side="c"), sizes={"bond_gap_mm": 1}), "laid on side a or side b of plate"),
    (part(rectangle(), laid("doubler", "plate", [0, 0]), sizes={"bond_gap_mm": 0}), "doubler's gap to plate is 0 mm"),
    (part(rectangle(), laid("doubler", "plate", [0, 0], gap={"size": "hole_count"}), sizes={"hole_count": 2}), "is a length, and hole_count"),
])
def test_a_laid_sheet_that_cannot_be_read_is_refused_saying_why(described, says):
    with pytest.raises(RecipeRefused, match=says):
        read_recipe(described)


@needs_gmsh
@pytest.mark.parametrize("described, says", [
    (part(rectangle(), laid("doubler", "plate", [130, 0]), sizes={"bond_gap_mm": 1}), "lies over none of it"),
    (part(rectangle(), laid("doubler", "plate", [100, 0], length=50, width=40), flange(at=(120, 100, 0), height=30), sizes={"bond_gap_mm": 1}),
     "walls doubler and lip meet where no move joins them"),
])
def test_a_laid_sheet_beside_its_sheet_or_through_a_wall_is_refused(tmp_path, described, says):
    with pytest.raises(RecipeRefused, match=says):
        draw_recipe(read_recipe(described), tmp_path / "part.step")
    assert not list(tmp_path.iterdir())
