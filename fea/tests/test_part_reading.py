"""The whole model of a part read at once (ADR-0186, slice S1 of the FEA agent).

The maps are the part agent's fixtures (`tests/fixtures/part-agent/`, read by the part reader from the test library's parts), so nothing
here needs Gmsh. The rigid body check is held to what statics says of each support by hand: a plate pinned along one straight edge turns
about that edge; clamped along it, or pinned along two edges apart, it cannot move; held nowhere, it has six motions free. The sums of
the loads are held to the force times its arm worked here, and a pressure to the pressure times the wall's area in the map.
"""

from __future__ import annotations

import copy
import json
import math
from pathlib import Path

import pytest

from anisotropy_fea.part_reading import SCHEMA, THICK_SPAN, PartSetupRefused, direction_words, read_part_model

FIXTURES = Path(__file__).parents[2] / "tests" / "fixtures" / "part-agent"
QUASI = (45, 0, -45, 90, 90, -45, 0, 45)


def part(name: str) -> dict:
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


def plies(angles=QUASI * 2, t: float = 0.1875) -> list[dict]:
    return [{"material": "im7-8552", "angle_degrees": a, "thickness_mm": t} for a in angles]


def setup(walls=("W1",), supports=(), loads=(), angles=QUASI * 2, t=0.1875) -> dict:
    return {"schema": "anisotropy.part-setup.v1",
            "regions": [{"id": "R1", "walls": list(walls), "plies": plies(angles, t), "zero_degrees": [1, 0, 0]}],
            "supports": list(supports), "loads": list(loads)}


def held(holds: str, *edges: tuple[str, str], ident: str = "S1") -> dict:
    return {"id": ident, "on": [{"wall": w, "edge": e} for w, e in edges], "holds": holds}


def pull(force, *edges: tuple[str, str], ident: str = "L1") -> dict:
    return {"id": ident, "is": "edge force", "on": [{"wall": w, "edge": e} for w, e in edges], "force_N": list(force)}


def test_a_plate_pinned_along_one_edge_is_free_to_turn_about_that_edge_and_a_pull_in_its_plane_does_not_turn_it():
    reading = read_part_model(part("skin-panel-surface"), setup(supports=[held("pinned", ("W1", "E4"))],
                                                                loads=[pull((1000, 0, 0), ("W1", "E2"))]))
    assert reading["schema"] == SCHEMA
    rigid = reading["supports_and_loads"]["rigid_body"]
    assert not rigid["held"] and rigid["certain"]
    assert rigid["free"] == [{"is": "turn", "about": "+y", "through_mm": [0.0, 40.0, 0.0]}]
    assert rigid["loads_push_it"] is False  # the pull lies in the plane of the edge: no moment about it
    assert any("free to turn about an axis along +y" in s["says"] for s in reading["missing"]["stops_the_solve"])


def test_a_force_out_of_the_plane_turns_a_plate_pinned_along_one_edge():
    reading = read_part_model(part("skin-panel-surface"), setup(supports=[held("pinned", ("W1", "E4"))],
                                                                loads=[pull((0, 0, -50), ("W1", "E2"))]))
    sl = reading["supports_and_loads"]
    assert sl["rigid_body"]["loads_push_it"] is True
    # 50 N down at x = 200, about the middle of the box (100, 40, 0): a moment of -50 x 100 about -y, so +5000 N mm about y
    assert sl["total_force_N"] == [0.0, 0.0, -50.0]
    assert sl["total_moment_Nmm"] == [0.0, 5000.0, 0.0]
    assert sl["moment_about_mm"] == [100.0, 40.0, 0.0]
    assert "the loads push it that way" in reading["says"]


def test_a_plate_clamped_along_one_edge_or_pinned_along_two_apart_cannot_move():
    for supports in ([held("clamped", ("W1", "E4"))], [held("pinned", ("W1", "E4"), ("W1", "E2"))],
                     [held("pinned", ("W1", "E4")), held("pinned", ("W1", "E2"), ident="S2")]):
        reading = read_part_model(part("skin-panel-surface"), setup(supports=supports, loads=[pull((0, 0, -50), ("W1", "E1"))]))
        rigid = reading["supports_and_loads"]["rigid_body"]
        assert rigid["held"] and rigid["free"] == [] and not rigid["loads_push_it"], supports
        assert "hold it against every rigid motion" in reading["says"]


def test_a_plate_simply_supported_on_its_four_edges_cannot_move_and_on_one_edge_alone_is_free_to_slide_across_it():
    """A simply supported edge holds the displacement out of the wall's plane and along the edge, and the turning about the wall's
    in-plane normal to the edge (ADR-0169 amendment 8): four edges hold a plate against every rigid motion, as Navier's plate is held;
    one edge alone leaves it free to slide across that edge."""
    four = [held("simply supported", *(("W1", e) for e in ("E1", "E2", "E3", "E4")))]
    rigid = read_part_model(part("skin-panel-surface"), setup(supports=four, loads=[pull((0, 0, -50), ("W1", "E1"))]))["supports_and_loads"]["rigid_body"]
    assert rigid["held"] and rigid["free"] == [] and rigid["certain"]
    one = read_part_model(part("skin-panel-surface"), setup(supports=[held("simply supported", ("W1", "E4"))],
                                                            loads=[pull((0, 0, -50), ("W1", "E2"))]))["supports_and_loads"]["rigid_body"]
    assert not one["held"] and {"is": "translation", "along": "+x"} in one["free"]
    assert not any(m["is"] == "translation" and m["along"] in ("+y", "+z") for m in one["free"])


def test_a_part_held_nowhere_has_all_six_rigid_motions_free():
    reading = read_part_model(part("skin-panel-surface"), setup(loads=[pull((0, 0, -50), ("W1", "E1"))]))
    free = reading["supports_and_loads"]["rigid_body"]["free"]
    assert sorted(m["along"] for m in free if m["is"] == "translation") == ["+x", "+y", "+z"]
    assert len([m for m in free if m["is"] == "turn"]) == 3
    assert reading["state"] == "incomplete"  # the check's own problem: no support
    assert any(p["where"] == "supports" for p in reading["missing"]["stops_the_solve"])


def test_a_pressure_is_summed_as_the_pressure_times_the_walls_area_pushing_from_the_side_named():
    panel = part("skin-panel-surface")
    area = panel["walls"][0]["area_mm2"]
    for side, sign in (("side_a", -1.0), ("side_b", 1.0)):
        load = {"id": "L1", "is": "pressure", "on": ["W1"], "pressure_kPa": 10.0, "pushes_on": side}
        reading = read_part_model(panel, setup(supports=[held("clamped", ("W1", "E4"))], loads=[load]))
        total = reading["supports_and_loads"]["total_force_N"]
        assert total[:2] == [0.0, 0.0]
        assert total[2] == pytest.approx(sign * 10.0 * area * 1e-3, abs=1e-3)  # kPa x mm2 = 1e-3 N; side A faces +z


def test_a_wing_clamped_at_its_root_is_held_and_its_curved_skins_pressure_is_said_not_summed():
    wing = part("product-wing")
    root = [(w["id"], e["id"]) for w in wing["walls"] for e in w["edges"] if abs(e["centre_mm"][1]) < 1e-6]
    walls = [w["id"] for w in wing["walls"]]
    tip = [(w["id"], e["id"]) for w in wing["walls"] for e in w["edges"] if abs(e["centre_mm"][1] - 2000) < 1e-6 and w["id"] in ("W3", "W4")]
    load = {"id": "L2", "is": "pressure", "on": ["W2"], "pressure_kPa": 0.5, "pushes_on": "side_a"}
    reading = read_part_model(wing, {**setup(walls=walls, supports=[held("clamped", *root)], loads=[pull((0, 0, 100), *tip), load]),
                                     "regions": [{"id": "R1", "walls": walls, "plies": plies(), "zero_degrees": [0, 1, 0]}]})
    sl = reading["supports_and_loads"]
    assert sl["rigid_body"]["held"]
    assert sl["not_summed"] == ["L2 on W2"]
    assert sl["total_force_N"] == [0.0, 0.0, 100.0]  # the tip pull alone
    assert any("not in the totals" in s["says"] for s in reading["missing"]["to_say"])
    assert reading["regions"]["regions"][0]["zero_degrees_is"] == "+y"


def test_no_name_the_file_gives_its_parts_is_said():
    wing = part("product-wing")
    names = {w["name"] for w in wing["walls"] if w.get("name")} | {b["name"] for b in wing["bodies"] if b.get("name")}
    assert names  # the fixture's walls are named ("Upper skin", "Rib 1", ...)
    walls = [w["id"] for w in wing["walls"]]
    reading = read_part_model(wing, setup(walls=walls))
    text = json.dumps(reading)
    assert not [n for n in names if n in text]


def test_each_hole_of_a_surface_is_read_ringed_as_the_solve_rings_it_and_a_size_finer_than_the_ring_meshes_it_alone():
    """ADR-0169 amendment 6: the solve rings every hole of a surface with `ROUND_A_HOLE` elements (`ring_edge`) when they are finer than
    the size elsewhere, so the reading says the rings and finds no hole too coarse; a size asked finer than a ring meshes the hole alone."""
    panel = part("skin-panel-surface")  # holes of 10 and 16 mm
    reading = read_part_model(panel, setup(supports=[held("clamped", ("W1", "E4"))], loads=[pull((100, 0, 0), ("W1", "E2"))]))
    mesh = reading["mesh"]
    assert mesh["size_from"] != "the request" and not mesh["one_size_everywhere"]
    assert mesh["rings"] == [{"wall": "W1", "hole": "H1", "elements": 64, "size_mm": round(math.pi * 10 / 64, 3)},
                             {"wall": "W1", "hole": "H2", "elements": 64, "size_mm": round(math.pi * 16 / 64, 3)}]
    assert mesh["coarse_beside"] == [] and "in rings of 64 elements round each hole" in reading["says"]
    fine = read_part_model(panel, setup(supports=[held("clamped", ("W1", "E4"))], loads=[pull((100, 0, 0), ("W1", "E2"))]),
                           element_size_mm=0.45)
    assert fine["mesh"]["size_from"] == "the request" and fine["mesh"]["rings"] == [] and fine["mesh"]["one_size_everywhere"]
    assert fine["mesh"]["coarse_beside"] == []


def test_a_wall_too_narrow_for_the_size_asked_is_said_before_the_solve():
    panel = part("skin-panel-surface")  # 80 mm wide: 50 mm elements leave it under two across
    coarse = read_part_model(panel, setup(supports=[held("clamped", ("W1", "E4"))], loads=[pull((100, 0, 0), ("W1", "E2"))]),
                             element_size_mm=50)
    assert coarse["mesh"]["coarse_beside"] == [{"wall": "W1", "feature": "width", "elements": 1.6, "needed": 2, "size_there_mm": 40.0}]
    assert "Too coarse beside width of W1." in coarse["says"] and "coarse-at-feature" in coarse["situations"]


def test_walls_with_no_layup_and_walls_nothing_touches_are_listed():
    panel = part("stiffened-skin-surfaces")
    reading = read_part_model(panel, setup(walls=("W1",), supports=[held("clamped", ("W1", "E4"))],
                                           loads=[pull((0, 0, -10), ("W1", "E2"))]))
    assert reading["regions"]["walls_without_layup"] == ["W2"]
    assert reading["supports_and_loads"]["walls_untouched"] == ["W2"]
    assert reading["state"] == "incomplete"
    assert "No layup yet on W2." in reading["says"]


def test_a_wall_less_than_ten_times_as_wide_as_its_layup_is_thick_is_said_thick_for_a_shell():
    panel = part("skin-panel-surface")  # 80 mm wide: a 9 mm layup is under ten times thinner
    thick = read_part_model(panel, setup(supports=[held("clamped", ("W1", "E4"))], loads=[pull((100, 0, 0), ("W1", "E2"))], t=9 / 16 * 1.0))
    wall = thick["shape"]["walls"][0]
    assert wall["thickness_from"] == "its layup" and wall["thickness_mm"] == 9.0
    assert wall["span_over_thickness"] < THICK_SPAN and wall["thick_for_a_shell"]
    assert any("thick" in s["says"] for s in thick["missing"]["to_say"])
    thin = read_part_model(panel, setup(supports=[held("clamped", ("W1", "E4"))], loads=[pull((100, 0, 0), ("W1", "E2"))]))
    assert not thin["shape"]["walls"][0]["thick_for_a_shell"]


def test_a_request_that_is_not_a_setup_is_refused_by_the_checks_own_sentence():
    broken = setup()
    broken["regions"][0]["plies"] = "plies"
    with pytest.raises(PartSetupRefused):
        read_part_model(part("skin-panel-surface"), broken)


def test_the_reading_changes_neither_the_map_nor_the_setup():
    panel, stated = part("skin-panel-surface"), setup(supports=[held("pinned", ("W1", "E4"))], loads=[pull((0, 0, -5), ("W1", "E2"))])
    before = copy.deepcopy((panel, stated))
    read_part_model(panel, stated)
    assert (panel, stated) == before


def test_directions_are_said_as_an_axis_within_a_degree_of_one():
    assert direction_words([0, 0, 2]) == "+z"
    assert direction_words([-1, 0.01, 0]) == "-x"
    assert direction_words([1, 1, 0]) == "(0.71, 0.71, 0.00)"


def test_a_reading_names_the_situations_the_part_is_in_each_one_a_skill_of_the_fea_agent_loads_on():
    """ADR-0186 amendment 2: the situations a reading finds are the names the FEA agent's skills load on, and every situation has a skill
    and every skill names only situations (`api/specialists/fea/skills/*.md`, its line `on: [...]`)."""
    from anisotropy_fea.part_reading import SITUATIONS

    free = read_part_model(part("skin-panel-surface"), setup(supports=[held("pinned", ("W1", "E4"))],
                                                             loads=[{"id": "L1", "is": "point force", "wall": "W1", "force_N": [0, 0, -5],
                                                                     "at_mm": [100.0, 20.0, 0.0]}]), element_size_mm=50)
    assert free["situations"] == ["coarse-at-feature", "free-to-move", "point-force"]
    clamped = read_part_model(part("skin-panel-surface"), setup(supports=[held("clamped", ("W1", "E4"))],
                                                                loads=[pull((1000, 0, 0), ("W1", "E2"))]))
    assert clamped["situations"] == []
    skills = Path(__file__).parents[2] / "api" / "specialists" / "fea" / "skills"
    named = set()
    for file in skills.glob("*.md"):
        line = next(line for line in file.read_text(encoding="utf-8").split("\n") if line.startswith("on: "))
        on = {item.strip() for item in line[len("on: "):].strip("[]").split(",")}
        assert on <= set(SITUATIONS), (file.name, on)
        named |= on
    assert named == set(SITUATIONS)


@pytest.mark.parametrize("exam", sorted((Path(__file__).parents[2] / "tests" / "fixtures" / "part-page").glob("exam-*.json")),
                         ids=lambda path: path.stem)
def test_each_trap_of_the_fea_exam_is_read_as_its_fixture_holds(exam):
    """The FEA exam's setups (ADR-0186 amendment 3): what the API answered for each, kept for the MCP server's stand-in, is what the
    reader reads now; write them again with scripts/make-fea-exam-fixtures.py when the reading changes."""
    held = json.loads(exam.read_text(encoding="utf-8"))
    reading = dict(held["reading"]["reading"])
    reading.pop("skills")  # the API's, held by api/tests/test_specialists.py
    assert read_part_model(held["read"]["map"], held["setup"]) == reading


def bolted(box=((-1.0, 20.0, -1.0), (1.0, 60.0, 1.0)), holds="clamped") -> dict:
    """The panel held on a piece of its x = 0 edge (C1) and pulled by a bolt bearing on the far half of its 16 mm hole (C2)."""
    stated = setup(supports=[{"id": "S1", "on": [{"piece": "C1"}], "holds": holds}],
                   loads=[{"id": "L1", "is": "edge force", "on": [{"piece": "C2"}], "force_N": [3000, 0, 0]}])
    stated["pieces"] = [{"id": "C1", "name": "Clamp pad", "wall": "W1", "edge": "E4", "within_mm": [list(box[0]), list(box[1])]},
                        {"id": "C2", "wall": "W1", "hole": "H2", "within_mm": [[150, 0, -1], [200, 80, 1]]}]
    return stated


def test_a_piece_of_an_edge_is_read_as_its_edge_clipped_to_its_box_and_a_piece_of_a_round_hole_as_its_circles_points_inside():
    """ADR-0187. The clamp's piece runs from (0, 20) to (0, 60), 40 mm, and holds the panel; the bolt's force acts at the middle of the
    far half of the 16 mm hole, read at its circle's points in the box, 37 of 72 (the two on x = 150 included), its 36 arcs between them 25.13 mm, half the hole's 50.27."""
    reading = read_part_model(part("skin-panel-surface"), bolted())
    sl = reading["supports_and_loads"]
    clamp, bolt = sl["pieces"]
    assert clamp == {"id": "C1", "name": "Clamp pad", "wall": "W1", "of": "edge E4", "within_mm": [[-1.0, 20.0, -1.0], [1.0, 60.0, 1.0]],
                     "length_mm": 40.0, "ends_mm": [[0.0, 20.0, 0.0], [0.0, 60.0, 0.0]]}
    assert bolt["of"] == "hole H2" and bolt["ends_mm"] is None and bolt["length_mm"] == pytest.approx(8 * math.pi, rel=1e-5)
    assert sl["supports"] == [{"id": "S1", "holds": "clamped", "freedoms": ["x", "y", "z", "rx", "ry", "rz"], "edges": ["W1 C1"], "length_mm": 40.0}]
    assert sl["rigid_body"]["held"] and sl["rigid_body"]["certain"]
    (load,) = sl["loads"]
    assert load["at_mm"][0] > 150 + 8 * 0.6 and load["at_mm"][1] == pytest.approx(40, abs=1e-9)  # the far half's middle, past the hole's centre
    assert "Pieces: C1 is the part of edge E4 of W1 between (0, 20, 0) and (0, 60, 0) mm, 40 mm long; C2 is the part of hole H2 of W1 " \
           "within x 150 to 200, y 0 to 80, z -1 to 1 mm, 25.13 mm long." in reading["says"]
    assert reading["missing"]["stops_the_solve"] == []


def test_a_piece_pinned_along_a_line_leaves_the_turn_about_it_free_and_a_box_clear_of_its_edge_holds_nothing():
    pinned = read_part_model(part("skin-panel-surface"), bolted(holds="pinned"))["supports_and_loads"]["rigid_body"]
    assert pinned["free"] == [{"is": "turn", "about": "+y", "through_mm": [0.0, 40.0, 0.0]}]
    clear = read_part_model(part("skin-panel-surface"), bolted(box=((5.0, 20.0, -1.0), (10.0, 60.0, 1.0))))
    assert clear["supports_and_loads"]["pieces"][0]["length_mm"] == 0.0 and not clear["supports_and_loads"]["rigid_body"]["held"]


def test_a_hole_made_finer_than_its_ring_is_ringed_at_that_size_and_an_edge_made_finer_is_said_where_it_is_finer():
    """ADR-0188 amendment 1. At the solve's own 2.8 mm each hole is ringed with 64 elements (ADR-0169 amendment 6); made finer at 0.3
    mm, the 10 mm hole is ringed with 105, a hole made coarser than its ring keeps it, and an edge made finer at 1 mm is said finer; the
    count grows by the rings and the band along the edge, not by the whole panel at the finer size."""
    panel = part("skin-panel-surface")
    stated = setup(supports=[held("clamped", ("W1", "E4"))], loads=[pull((1000, 0, 0), ("W1", "E2"))])
    one_size = read_part_model(panel, stated)["mesh"]
    stated["refine"] = [{"id": "F1", "wall": "W1", "hole": "H1", "size_mm": 0.3}, {"id": "F2", "wall": "W1", "hole": "H2", "size_mm": 2.0},
                        {"id": "F3", "wall": "W1", "edge": "E2", "size_mm": 1.0}]
    reading = read_part_model(panel, stated)
    mesh = reading["mesh"]
    assert [(r["hole"], r["elements"]) for r in one_size["rings"]] == [("H1", 64), ("H2", 64)] and one_size["refined"] == []
    assert [(r["hole"], r["elements"], r["size_mm"]) for r in mesh["rings"]] == [("H1", 105, 0.3), ("H2", 64, 0.785)]
    assert mesh["coarse_beside"] == [] and mesh["element_size_mm"] == 2.8 and not mesh["one_size_everywhere"]
    assert [r["id"] for r in mesh["refined"]] == ["F1", "F2", "F3"] and mesh["refined"][2]["on"] == "edge E2 of W1"
    assert one_size["elements_about"] < mesh["elements_about"] < 3 * one_size["elements_about"]
    assert ("Mesh: 2.8 mm elements (the solve’s own size), in rings round each hole (105 round hole H1 of W1 and 64 round hole H2 of "
            "W1), finer along hole H1 of W1 (0.3 mm), hole H2 of W1 (2 mm) and edge E2 of W1 (1 mm), about ") in reading["says"]
