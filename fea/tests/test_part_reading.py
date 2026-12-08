"""The whole model of a part read at once (ADR-0186, slice S1 of the FEA agent).

The maps are the part agent's fixtures (`tests/fixtures/part-agent/`, read by the part reader from the test library's parts), so nothing
here needs Gmsh. The rigid body check is held to what statics says of each support by hand: a plate pinned along one straight edge turns
about that edge; clamped along it, or pinned along two edges apart, it cannot move; held nowhere, it has six motions free. The sums of
the loads are held to the force times its arm worked here, and a pressure to the pressure times the wall's area in the map.
"""

from __future__ import annotations

import copy
import json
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


def test_a_hole_too_small_for_the_solves_element_is_said_before_the_solve_and_a_finer_size_given_clears_it():
    panel = part("skin-panel-surface")  # holes of 10 and 16 mm
    reading = read_part_model(panel, setup(supports=[held("clamped", ("W1", "E4"))], loads=[pull((100, 0, 0), ("W1", "E2"))]))
    mesh = reading["mesh"]
    assert mesh["size_from"] != "the request" and mesh["one_size_everywhere"]
    assert {c["feature"] for c in mesh["coarse_beside"]} == {"hole H1", "hole H2"}
    assert all(c["needed"] == 64 for c in mesh["coarse_beside"])
    fine = read_part_model(panel, setup(supports=[held("clamped", ("W1", "E4"))], loads=[pull((100, 0, 0), ("W1", "E2"))]),
                           element_size_mm=0.45)
    assert fine["mesh"]["size_from"] == "the request" and fine["mesh"]["coarse_beside"] == []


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
