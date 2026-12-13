"""A design's named sizes fitted to a part read from a file (ADR-0215). Panels are drawn by `drawn_part` and read by `part_map`, so
what is fitted is what a customer's file would give; a file lying elsewhere is that map with every place moved."""

from __future__ import annotations

import copy
import math

import numpy as np
import pytest

from anisotropy_fea import drawn_part, part_map
from anisotropy_fea import part_recipe
from anisotropy_fea.part_fit import Fit, fit_drawn, fit_sizes, form_of, match_design, value_of

pytest.importorskip("gmsh")

DESIGN = {"schema": "anisotropy.drawn-part.v2",
          "sizes": {"length_mm": 300, "width_mm": 120, "hole_d_mm": 8, "edge_mm": 20, "pitch_mm": 40, "hole_count": 3},
          "moves": [
              {"id": "panel", "move": "sheet", "outline": {"is": "rectangle", "length_mm": {"size": "length_mm"}, "width_mm": {"size": "width_mm"}}},
              {"id": "row", "move": "cutout", "in": "panel", "shape": {"is": "round", "diameter_mm": {"size": "hole_d_mm"}},
               "at_mm": [{"size": "width_mm", "times": 0.5}, {"size": "edge_mm"}],
               "repeat": {"count": {"size": "hole_count"}, "step_mm": [0, {"size": "pitch_mm"}]}}]}


def read(length, width, holes, tmp_path, name="part"):
    """The map of a panel drawn with round holes [(diameter, x, y), ...]."""
    part = drawn_part.read_drawn_part({"schema": drawn_part.SCHEMA, "panel": {"length_mm": length, "width_mm": width},
                                       "holes": [{"diameter_mm": d, "at_mm": [x, y]} for d, x, y in holes]})
    return part_map.read_part_map(drawn_part.draw_part(part, tmp_path / f"{name}.step"))


def moved(found, rotation, shift):
    """The map of the same part lying elsewhere: every place turned and shifted, every direction turned."""
    rotation, shift = np.asarray(rotation, dtype=float), np.asarray(shift, dtype=float)
    out = copy.deepcopy(found)
    place = lambda p: [float(v) for v in rotation @ np.asarray(p, dtype=float) + shift]  # noqa: E731
    turn = lambda d: None if d is None else [float(v) for v in rotation @ np.asarray(d, dtype=float)]  # noqa: E731  (a curved wall has no normal)
    for wall in out["walls"]:
        wall["centre_mm"], wall["normal"], wall["along"] = place(wall["centre_mm"]), turn(wall["normal"]), turn(wall["along"])
        for entry in wall["edges"] + wall["holes"]:
            entry["centre_mm"] = place(entry["centre_mm"])
    return out


def about(axis, degrees):
    axis = np.asarray(axis, dtype=float) / np.linalg.norm(axis)
    k = np.asarray([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
    a = math.radians(degrees)
    return np.eye(3) + math.sin(a) * k + (1 - math.cos(a)) * k @ k


def test_a_number_of_a_move_is_read_as_its_linear_form():
    sizes = {"foot_mm": 30, "crown_mm": 12}
    assert form_of(7, sizes) == ({}, 7.0)
    form = form_of({"size": "foot_mm", "times": 2, "plus": {"size": "crown_mm", "plus": 5}}, sizes)
    assert form == ({"crown_mm": 1.0, "foot_mm": 2.0}, 5.0) and value_of(form, sizes) == 77
    assert value_of(form_of({"size": "foot_mm", "plus": {"size": "foot_mm", "times": -0.5}}, sizes), sizes) == 15


def test_the_designs_own_part_gives_the_designs_own_sizes(tmp_path):
    found = read(300, 120, [(8, 60, 20), (8, 60, 60), (8, 60, 100)], tmp_path)
    fit = fit_sizes(DESIGN, found)
    assert fit.sizes == {name: float(value) for name, value in DESIGN["sizes"].items()} and fit.reasons == ()
    assert fit.measured == ("edge_mm", "hole_d_mm", "length_mm", "pitch_mm", "width_mm") and fit.kept == ("hole_count",)
    assert fit.misfit_mm == 0 and fit.motion == {"rotation": [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]], "shift_mm": [0.0, 0.0, 0.0]}


def test_another_size_of_the_same_kind_of_part_is_read_off_the_file(tmp_path):
    # longer, narrower, five larger holes at another pitch and edge distance
    found = read(412.5, 90, [(6.35, 45, 31.75 + 25.4 * k) for k in range(5)], tmp_path)
    fit = fit_sizes(DESIGN, found)
    assert fit.sizes == {"length_mm": 412.5, "width_mm": 90.0, "hole_d_mm": 6.35, "edge_mm": 31.75, "pitch_mm": 25.4, "hole_count": 5.0}
    assert "hole_count" in fit.measured and fit.kept == ()


@pytest.mark.parametrize("rotation, shift", [
    (about([0, 0, 1], 90), [10, -40, 5]),                      # turned in its plane
    (about([1, 0, 0], 180), [0, 0, 0]),                        # side A down
    (about([1, 2, 3], 37) @ about([0, 0, 1], 180), [250, -80, 33.3]),  # anywhere
])
def test_a_file_lying_anywhere_gives_the_same_sizes_and_the_motion_that_lays_it_in_the_designs_axes(tmp_path, rotation, shift):
    drawn = read(412.5, 90, [(6.35, 45, 31.75 + 25.4 * k) for k in range(5)], tmp_path)
    fit = fit_sizes(DESIGN, moved(drawn, rotation, shift))
    assert fit.sizes == {"length_mm": 412.5, "width_mm": 90.0, "hole_d_mm": 6.35, "edge_mm": 31.75, "pitch_mm": 25.4, "hole_count": 5.0}
    # the motion puts each hole of the file where the fitted description draws it, on the sheet's own plane (z = 0)
    back, by = np.asarray(fit.motion["rotation"]), np.asarray(fit.motion["shift_mm"])
    assert abs(np.linalg.det(back) - 1) < 1e-8
    places = sorted((tuple(back @ np.asarray(h["centre_mm"]) + by) for h in moved(drawn, rotation, shift)["walls"][0]["holes"]), key=lambda place: place[1])
    assert np.allclose(places, [(45.0, 31.75 + 25.4 * k, 0.0) for k in range(5)], atol=1e-4)


def test_a_part_the_design_cannot_be_says_why(tmp_path):
    # holes that are not a row: no sizes lay the design's row on them
    scattered = fit_sizes(DESIGN, read(300, 120, [(8, 30, 20), (8, 90, 150), (8, 60, 270)], tmp_path))
    assert scattered.sizes is None and "no sizes of the design lay its holes and edges on the part's" in scattered.reasons[0]
    # no holes at all: a row has at least one
    assert "the part has 0 holes" in fit_sizes(DESIGN, read(300, 120, [], tmp_path, "bare")).reasons[0]
    # two repeats: which count changed is not the file's to say
    two = copy.deepcopy(DESIGN)
    two["sizes"]["other_count"] = 2
    two["moves"].append({**copy.deepcopy(DESIGN["moves"][1]), "id": "second", "at_mm": [10, 10], "repeat": {"count": {"size": "other_count"}, "step_mm": [0, 30]}})
    assert "that no one count of it changes" in fit_sizes(two, read(300, 120, [(8, 60, 20)], tmp_path, "one")).reasons[0]
    # a design built with more than a sheet and its cutouts, a part of several walls, another schema
    bent = copy.deepcopy(DESIGN)
    bent["moves"].append({"id": "lip", "move": "flange", "on": {"wall": "panel", "edge_at_mm": [60, 0, 0]}, "height_mm": 20, "angle_degrees": 90, "side": "a"})
    found = read(300, 120, [(8, 60, 20), (8, 60, 60), (8, 60, 100)], tmp_path, "row")
    assert fit_sizes(bent, found).reasons == ("sizes are fitted to a design of one flat sheet and its cutouts; this design is built with flange",)
    assert "one flat wall; this part is 2 walls" in fit_sizes(DESIGN, {**found, "walls": found["walls"] * 2}).reasons[0]
    assert fit_sizes({**DESIGN, "schema": drawn_part.SCHEMA}, found) == Fit(None, reasons=("the design is not stated as anisotropy.drawn-part.v2 with named sizes",))


def test_a_size_the_file_does_not_show_stays_as_the_design_has_it_and_a_notch_is_not_looked_for(tmp_path):
    design = copy.deepcopy(DESIGN)
    design["sizes"]["notch_d_mm"] = 30
    design["moves"].append({"id": "relief", "move": "cutout", "in": "panel", "shape": {"is": "round", "diameter_mm": {"size": "notch_d_mm"}}, "at_mm": [0, 150]})
    found = read(300, 120, [(8, 60, 20), (8, 60, 60), (8, 60, 100)], tmp_path)
    features = {"panel": {"is": "wall"}, "row": {"is": "holes"}, "row.1": {"is": "hole"}, "row.2": {"is": "hole"}, "row.3": {"is": "hole"},
                "relief": {"is": "notch"}}
    fit = fit_sizes(design, found, features=features)
    assert fit.sizes is not None and fit.sizes["notch_d_mm"] == 30 and "notch_d_mm" in fit.kept


# ------------------------------------------------------------------------------------------- fitted, redrawn and compared (door 1)

RIB = {"schema": "anisotropy.drawn-part.v2",
       "sizes": {"chord_mm": 450, "front_spar_at_mm": 112.5, "rear_spar_at_mm": 292.5, "spar_d_mm": 20, "hole_d_mm": 14, "hole_count": 3, "hole_pitch_mm": 42.5},
       "moves": [
           {"id": "web", "move": "sheet", "outline": {"is": "airfoil", "naca": "0012", "chord_mm": {"size": "chord_mm"}}},
           {"id": "front-spar", "move": "cutout", "in": "web", "shape": {"is": "round", "diameter_mm": {"size": "spar_d_mm"}}, "at_mm": [{"size": "front_spar_at_mm"}, 0]},
           {"id": "rear-spar", "move": "cutout", "in": "web", "shape": {"is": "round", "diameter_mm": {"size": "spar_d_mm"}}, "at_mm": [{"size": "rear_spar_at_mm"}, 0]},
           {"id": "lightening", "move": "cutout", "in": "web", "shape": {"is": "round", "diameter_mm": {"size": "hole_d_mm"}},
            "at_mm": [160, 0], "repeat": {"count": {"size": "hole_count"}, "step_mm": [{"size": "hole_pitch_mm"}, 0]}}]}


def drawn_at(design, sizes, path):
    return part_recipe.draw_recipe(part_recipe.with_sizes(part_recipe.read_recipe(design), sizes), path).part_map


def test_a_file_that_is_the_design_at_other_sizes_is_matched_and_its_sizes_can_be_changed(tmp_path):
    asked = {"length_mm": 412.5, "width_mm": 90, "hole_d_mm": 6.35, "edge_mm": 31.75, "pitch_mm": 25.4, "hole_count": 5}
    theirs = moved(drawn_at(DESIGN, asked, tmp_path / "theirs.step"), about([1, 2, 3], 37), [250, -80, 33.3])
    found = match_design(DESIGN, theirs, tmp_path / "ours.step")
    assert found["fits"] and found["changeable"] and found["why_not"] == []
    assert found["sizes"] == {**{name: float(value) for name, value in asked.items()}}
    # the description answered is the design at the file's sizes: drawn again, it is the same part
    assert found["description"]["sizes"] == asked and found["description"]["moves"] == DESIGN["moves"]
    assert part_recipe.same_part(drawn_at(found["description"], {}, tmp_path / "again.step"), theirs, 0.01, motion=found["motion"]) == (True, [])


def test_a_rib_of_another_chord_with_its_spars_elsewhere_is_matched(tmp_path):
    asked = {"chord_mm": 600, "front_spar_at_mm": 120, "rear_spar_at_mm": 400, "spar_d_mm": 25, "hole_d_mm": 18, "hole_count": 4, "hole_pitch_mm": 50}
    theirs = moved(drawn_at(RIB, asked, tmp_path / "theirs.step"), about([0, 1, 0], 90), [0, 0, 1200])
    found = match_design(RIB, theirs, tmp_path / "ours.step")
    assert found["fits"] and found["changeable"], found["why_not"]
    assert found["sizes"] == {name: float(value) for name, value in asked.items()} and found["kept"] == []


def test_a_part_that_fits_the_sizes_but_is_not_the_design_is_matched_and_not_changeable(tmp_path):
    # a slot where the design has a round hole of the same centre: the centres fit, the redrawn part is another
    slotted = {**DESIGN, "sizes": {"length_mm": 300, "width_mm": 120, "edge_mm": 20, "lean_degrees": 0},
               "moves": [DESIGN["moves"][0], {"id": "slot", "move": "cutout", "in": "panel", "shape": {"is": "slot", "length_mm": 30, "width_mm": 8, "angle_degrees": {"size": "lean_degrees"}},
                                              "at_mm": [{"size": "width_mm", "times": 0.5}, {"size": "edge_mm"}]}]}
    one_hole = {**DESIGN, "sizes": {**DESIGN["sizes"], "hole_count": 1}}
    found = match_design(one_hole, drawn_at(slotted, {}, tmp_path / "theirs.step"), tmp_path / "ours.step")
    assert found["fits"] and not found["changeable"] and found["description"] is None
    assert found["kept"] == ["hole_count", "hole_d_mm", "pitch_mm"]  # one copy shows no pitch, a slot no diameter
    assert any("hole H1 is round against other" in said for said in found["why_not"])
    # a description that cannot be read answers its refusal, and nothing fits
    refused = match_design({**DESIGN, "sizes": {}}, drawn_at(DESIGN, {}, tmp_path / "own.step"), tmp_path / "none.step")
    assert not refused["fits"] and refused["why_not"]


def test_the_tool_holds_a_read_part_against_designs_in_the_order_asked(tmp_path):
    import json
    import subprocess
    import sys
    from pathlib import Path

    tool = Path(__file__).resolve().parents[1] / "tools" / "studio_tool.py"
    asked = {"length_mm": 412.5, "width_mm": 90, "hole_d_mm": 6.35, "edge_mm": 31.75, "pitch_mm": 25.4, "hole_count": 5}
    theirs = moved(drawn_at(DESIGN, asked, tmp_path / "theirs.step"), about([0, 0, 1], 30), [1, 2, 3])

    def held(request, name):
        (tmp_path / f"{name}.json").write_text(json.dumps(request), encoding="utf-8")
        done = subprocess.run([sys.executable, str(tool), "part-match", str(tmp_path / f"{name}.json"), "--out", str(tmp_path / name), "--limit-s", "120"],
                              capture_output=True, text=True, check=False)
        assert done.returncode == 0, done.stderr
        return json.loads((tmp_path / name / "part-match.json").read_text(encoding="utf-8"))

    answer = held({"part_map": theirs, "designs": [{"id": "rib", "description": RIB}, {"id": "hole-row", "description": DESIGN}]}, "two")
    assert answer["state"] == "matched" and [m["id"] for m in answer["matches"]] == ["rib", "hole-row"]
    rib, row = answer["matches"]
    # five holes in a line are where a rib's holes could be, so its sizes fit; redrawn it is another part, so it is not changeable
    assert rib["fits"] and not rib["changeable"] and rib["description"] is None and rib["why_not"]
    assert row["fits"] and row["changeable"] and row["sizes"] == {name: float(value) for name, value in asked.items()} and row["description"]["sizes"] == asked
    assert set(row) == {"id", "fits", "sizes", "measured", "kept", "changeable", "description", "why_not", "drawn", "motion"} and rib["drawn"] and row["drawn"]
    # of many designs every one is fitted, and only the first three that fit are drawn: a fourth that fits says so and no more
    many = held({"part_map": theirs, "designs": [{"id": f"row-{n}", "description": DESIGN} for n in range(5)]}, "many")
    assert [(m["fits"], m["drawn"], m["changeable"]) for m in many["matches"]] == [(True, True, True)] * 3 + [(True, False, False)] * 2
    # a part of several walls: no flat design fits it, so the first three designs built with other moves are fitted by drawing
    # them, in the order asked; the one after them is not drawn
    by_id = {p.id: p.values[0] for p in _library_designs(flat=False)}
    channel = moved(drawn_at(by_id["c-channel"], {"length_mm": 520, "web_mm": 78, "flange_mm": 39}, tmp_path / "channel.step"), about([0, 1, 0], 90), [5, 6, 7])
    asked_for = ["z-stiffener", "c-channel", "hat-stringer", "box-spar"]
    walls = held({"part_map": channel, "designs": [{"id": "rib", "description": RIB}, *({"id": name, "description": by_id[name]} for name in asked_for)]}, "walls")
    assert [(m["id"], m["fits"], m["drawn"], m["changeable"]) for m in walls["matches"]] == [
        ("rib", False, False, False), ("z-stiffener", False, True, False), ("c-channel", True, True, True), ("hat-stringer", False, True, False),
        ("box-spar", False, False, False)]
    assert walls["matches"][2]["sizes"] == {"length_mm": 520.0, "web_mm": 78.0, "flange_mm": 39.0}
    for bad in ({"part_map": theirs}, {"part_map": theirs, "designs": []}, {"part_map": theirs, "designs": [{"id": "x"}] }, {"part_map": theirs, "designs": [{"id": "x", "description": DESIGN}] * 65}, []):
        assert held(bad, "bad")["state"] == "refused"
    # a map that holds too little to fit is said so, never a traceback
    odd = held({"part_map": {"walls": [{"shape": {"is": "flat"}}]}, "designs": [{"id": "x", "description": DESIGN}]}, "odd")
    assert odd["state"] == "matched" and not odd["matches"][0]["fits"]
    holes = [{"id": f"H{n}", "is": "round", "diameter_mm": 8} for n in range(3)]
    assert held({"part_map": {"walls": [{"shape": {"is": "flat"}, "holes": holes}]}, "designs": [{"id": "x", "description": DESIGN}]}, "odder")["state"] == "refused"


def _library_designs(flat):
    import json
    from pathlib import Path

    found = []
    for path in sorted((Path(__file__).resolve().parents[2] / "library" / "designs").glob("*.json")):
        design = json.loads(path.read_text(encoding="utf-8"))
        moves = [move["move"] for move in design["recipe"]["moves"]]
        if (set(moves) <= {"sheet", "cutout"} and moves.count("sheet") == 1) == flat:
            found.append(pytest.param(design["recipe"], id=design["id"]))
    return found


ANYWHERE = (about([1, 2, 3], 37) @ about([1, 0, 0], 180), [250, -80, 33.3])


@pytest.mark.parametrize("recipe", _library_designs(flat=False))
@pytest.mark.parametrize("scale", [1.0, 1.3])
def test_each_library_design_of_several_walls_or_a_curved_one_is_matched_at_its_own_sizes_and_a_third_larger_wherever_it_lies(tmp_path, recipe, scale):
    # a channel, a Z, a hat, a box, a tube, a bracket, two or three sheets laid on one another: fitted with no rule for any of them,
    # by drawing the design with each size moved
    asked = {name: (value if not name.endswith("_mm") else round(value * scale, 3)) for name, value in recipe["sizes"].items()}
    theirs = moved(drawn_at(recipe, asked, tmp_path / "theirs.step"), *ANYWHERE)
    found = match_design(recipe, theirs, tmp_path / "ours.step")
    assert found["fits"] and found["changeable"], found["why_not"]
    assert found["sizes"] == pytest.approx({name: float(value) for name, value in asked.items()}, abs=2e-3)
    assert found["description"]["moves"] == recipe["moves"]
    assert part_recipe.same_part(drawn_at(found["description"], {}, tmp_path / "again.step"), theirs, 0.01, motion=found["motion"]) == (True, [])


BRACKET = next(p.values[0] for p in _library_designs(flat=False) if p.id == "angle-bracket")
CHANNEL = next(p.values[0] for p in _library_designs(flat=False) if p.id == "c-channel")


def test_a_bracket_with_another_count_of_bolts_and_its_flange_at_another_angle_is_read_off_the_file(tmp_path):
    # three bolts cannot be drawn at the design's own pitch (the third leaves the base), so their places are counted from the first
    # two; an angle bends what the sizes move, so the design is drawn again at the sizes found until the drawing is what was foretold
    asked = {"base_w_mm": 104, "base_d_mm": 78, "flange_h_mm": 65, "flange_angle_degrees": 100, "bolt_d_mm": 8.45, "bolt_count": 3,
             "bolt_pitch_mm": 30, "bolt_back_mm": 26}
    with pytest.raises(part_recipe.RecipeRefused):
        drawn_at(BRACKET, {"bolt_count": 3}, tmp_path / "no.step")
    theirs = moved(drawn_at(BRACKET, asked, tmp_path / "theirs.step"), *ANYWHERE)
    fit = fit_drawn(BRACKET, theirs, tmp_path / "ours.step")[0]
    assert fit.sizes == pytest.approx({name: float(value) for name, value in asked.items()}, abs=1e-3) and fit.kept == ()
    assert fit.misfit_mm <= 1e-3 and abs(np.linalg.det(np.asarray(fit.motion["rotation"])) - 1) < 1e-8
    found = match_design(BRACKET, theirs, tmp_path / "ours.step")
    assert found["changeable"] and found["sizes"]["bolt_count"] == 3.0, found["why_not"]


def test_a_part_of_several_walls_that_is_not_the_design_says_why_and_is_not_changeable(tmp_path):
    channel = drawn_at(CHANNEL, {}, tmp_path / "channel.step")
    zed = next(p.values[0] for p in _library_designs(flat=False) if p.id == "z-stiffener")
    # a Z has three walls as a channel has, and its flanges turn opposite ways: no sizes of it lay its walls on a channel's
    other = match_design(zed, channel, tmp_path / "zed.step")
    assert not other["fits"] and not other["changeable"] and "no sizes of the design lay its walls" in other["why_not"][0]
    # another count of walls is said before any size is tried
    hat = next(p.values[0] for p in _library_designs(flat=False) if p.id == "hat-stringer")
    assert "the design draws 5 walls" in match_design(hat, channel, tmp_path / "hat.step")["why_not"][0]
    # a flat panel is no channel, and a channel no flat panel
    panel = drawn_at(DESIGN, {}, tmp_path / "panel.step")
    assert "the design draws 3 walls" in match_design(CHANNEL, panel, tmp_path / "c.step")["why_not"][0]
    assert not match_design(DESIGN, channel, tmp_path / "p.step")["fits"]
    # a bracket with one more hole in its base, off the row of bolts: three holes as three bolts would be, and no sizes put a row there
    holed = {**BRACKET, "moves": [*BRACKET["moves"], {"id": "drain", "move": "cutout", "in": "base", "shape": {"is": "round", "diameter_mm": 5}, "at_mm": [40, 12]}]}
    found = match_design(BRACKET, drawn_at(holed, {}, tmp_path / "holed.step"), tmp_path / "b.step")
    assert not found["fits"] and not found["changeable"] and found["why_not"]


def _flat_library_designs():
    import json
    from pathlib import Path

    found = []
    for path in sorted((Path(__file__).resolve().parents[2] / "library" / "designs").glob("*.json")):
        design = json.loads(path.read_text(encoding="utf-8"))
        if {move["move"] for move in design["recipe"]["moves"]} <= {"sheet", "cutout"}:
            found.append(pytest.param(design["recipe"], id=design["id"]))
    return found


@pytest.mark.parametrize("recipe", _flat_library_designs())
@pytest.mark.parametrize("scale", [1.0, 1.3])
def test_each_flat_design_of_the_library_is_matched_at_its_own_sizes_and_a_third_larger_wherever_it_lies(tmp_path, recipe, scale):
    asked = {name: (value if not name.endswith("_mm") else round(value * scale, 3)) for name, value in recipe["sizes"].items()}
    theirs = moved(drawn_at(recipe, asked, tmp_path / "theirs.step"), about([1, 2, 3], 37) @ about([1, 0, 0], 180), [250, -80, 33.3])
    found = match_design(recipe, theirs, tmp_path / "ours.step")
    if scale != 1.0 and any(move["move"] == "cutout" and move["shape"]["is"] != "round" for move in recipe["moves"]):
        # a gap, not a rule: a size that only a cutout that is not round or a notch measures (a box spar's opening, a spar cap's
        # notch) is not fitted yet, so at other sizes than the design's the part is never said to be changeable at sizes that do
        # not draw it: it says why (ADR-0214 amendment 6)
        assert not found["changeable"] and found["description"] is None and found["why_not"]
        return
    assert found["fits"] and found["changeable"], found["why_not"]
    assert found["sizes"] == pytest.approx({name: float(value) for name, value in asked.items()}, abs=2e-3)


TRAPEZOID = {"schema": "anisotropy.drawn-part.v2", "sizes": {"base_mm": 240, "top_mm": 150, "height_mm": 90},
             "moves": [{"id": "web", "move": "sheet", "outline": {"is": "polygon", "points_mm": [
                 [0, 0], [{"size": "base_mm"}, 0], [{"size": "top_mm"}, {"size": "height_mm"}], [0, {"size": "height_mm"}]]}}]}


def test_a_sheet_with_no_hole_is_fitted_by_its_straight_edges_alone(tmp_path):
    # a made-up web with no cutout: nothing but its edges places it and gives its sizes
    asked = {"base_mm": 300.0, "top_mm": 170.0, "height_mm": 110.0}
    theirs = moved(drawn_at(TRAPEZOID, asked, tmp_path / "theirs.step"), *ANYWHERE)
    found = match_design(TRAPEZOID, theirs, tmp_path / "ours.step")
    assert found["fits"] and found["changeable"], found["why_not"]
    assert found["sizes"] == pytest.approx(asked, abs=2e-3)


def on_camber_line(design, naca):
    """The design with its airfoil of these digits and every cutout placed from its camber line (ADR-0213 amendment 5)."""
    out = copy.deepcopy(design)
    for move in out["moves"]:
        if move["move"] == "cutout":
            move["from"] = "camber"
        else:
            move["outline"]["naca"] = naca
    return out


@pytest.mark.parametrize("naca", ["0012", "2412"])
def test_a_rib_whose_holes_sit_on_its_camber_line_is_matched_by_the_sums_or_cambered_by_drawing_it(tmp_path, naca):
    # ADR-0213 amendment 5: an uncambered airfoil's camber line is its chord, so its holes are fitted by the sums as before; on a
    # cambered one each hole's height follows the airfoil's formula, which no sum gives, so the design is fitted by drawing it
    design = on_camber_line(RIB, naca)
    asked = {"chord_mm": 600, "front_spar_at_mm": 120, "rear_spar_at_mm": 400, "spar_d_mm": 25, "hole_d_mm": 18, "hole_count": 4, "hole_pitch_mm": 50}
    theirs = moved(drawn_at(design, asked, tmp_path / "theirs.step"), about([0, 1, 0], 90), [0, 0, 1200])
    found = match_design(design, theirs, tmp_path / "ours.step")
    assert found["fits"] and found["changeable"], found["why_not"]
    assert found["sizes"] == pytest.approx({name: float(value) for name, value in asked.items()}, abs=2e-3)
    summed = fit_sizes(design, theirs)
    if naca == "0012":
        assert summed.sizes == pytest.approx({name: float(value) for name, value in asked.items()}, abs=2e-3)
    else:
        assert summed.sizes is None and "measured from its airfoil's camber line, which no sum of the sizes gives" in summed.reasons[0]


def test_a_rib_notched_on_both_surfaces_for_a_spars_caps_is_matched_by_its_holes(tmp_path):
    # a notch is no hole of the part, so a notch placed from a surface is not looked for: the holes give the sizes, the notches' own
    # sizes stay as the design has them, and the part drawn again at those sizes is the file
    design = copy.deepcopy(RIB)
    design["sizes"].update({"cap_width_mm": 24, "cap_depth_mm": 5})
    design["moves"] += [{"id": f"cap-{line}", "move": "cutout", "in": "web", "from": line,
                         "shape": {"is": "rectangle", "width_mm": {"size": "cap_width_mm"}, "height_mm": {"size": "cap_depth_mm", "times": 2}},
                         "at_mm": [{"size": "rear_spar_at_mm"}, 0]} for line in ("upper", "lower")]
    asked = {"chord_mm": 520, "front_spar_at_mm": 110, "rear_spar_at_mm": 330, "spar_d_mm": 22, "hole_d_mm": 16, "hole_count": 3, "hole_pitch_mm": 45}
    theirs = moved(drawn_at(design, asked, tmp_path / "theirs.step"), about([1, 2, 3], 37), [250, -80, 33.3])
    found = match_design(design, theirs, tmp_path / "ours.step")
    assert found["fits"] and found["changeable"], found["why_not"]
    assert found["sizes"] == pytest.approx({**{name: float(value) for name, value in asked.items()}, "cap_width_mm": 24, "cap_depth_mm": 5}, abs=2e-3)
    assert {"cap_width_mm", "cap_depth_mm"} <= set(found["kept"])
