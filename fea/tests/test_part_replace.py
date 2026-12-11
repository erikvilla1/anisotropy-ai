"""A setup carried to a description drawn at other sizes (ADR-0213 amendment 2): `part_replace.replace_setup` and the edge names and
wall boxes a drawing answers for it (`part_recipe.Drawn`)."""

from __future__ import annotations

import math

import pytest
from test_part_recipe import cutout, flange, lap, needs_gmsh, part, profile, rectangle, rib

from anisotropy_fea.part_recipe import draw_recipe, read_recipe, with_sizes
from anisotropy_fea.part_replace import replace_setup
from anisotropy_fea.part_setup import SCHEMA, check_part_setup

QUASI = (45, 0, -45, 90, 90, -45, 0, 45)


def region(ident, walls):
    return {"id": ident, "walls": walls, "plies": [{"material": "im7-8552", "angle_degrees": a, "thickness_mm": 0.18288} for a in QUASI],
            "zero_degrees": [1, 0, 0]}


def drawn_pair(tmp_path, described, changes):
    recipe = read_recipe(described)
    return draw_recipe(recipe, tmp_path / "old.step"), draw_recipe(with_sizes(recipe, changes), tmp_path / "new.step")


def hole_of(drawn, feature):
    found = drawn.features[feature]
    wall = next(w for w in drawn.part_map["walls"] if w["id"] == found["wall"])
    return found["wall"], next(h for h in wall["holes"] if h["id"] == found["hole"])


def edge_named(drawn, wall, name):
    return next(e for e, n in drawn.edge_names[wall].items() if n == name)


@needs_gmsh
def test_edges_are_named_by_their_moves_and_walls_boxed_by_their_arithmetic(tmp_path):
    drawn = draw_recipe(read_recipe(rib()), tmp_path / "rib.step")
    assert sorted(drawn.edge_names["W1"].values()) == ["lower", "trailing", "upper"]
    (low, high), chord = drawn.boxes["W1"], 450
    assert low[0] == 0 and high[0] == chord and high[1] == pytest.approx(0.06 * chord, rel=2e-3) and low[1] == -high[1]
    notched = draw_recipe(read_recipe(part(rectangle(200, 120), cutout("notch", [120, 100], **{"is": "rectangle", "width_mm": 30,
                                                                                            "height_mm": 20}))), tmp_path / "notch.step")
    names = sorted(notched.edge_names["W1"].values())
    assert names == ["notch:side.1", "notch:side.3", "notch:side.4", "side.1", "side.2/1", "side.2/2", "side.3", "side.4"]
    walls = {w["id"]: w for w in notched.part_map["walls"]}
    upper, lower = (walls["W1"]["edges"][int(edge_named(notched, "W1", n)[1:]) - 1] for n in ("side.2/2", "side.2/1"))
    assert upper["centre_mm"][1] > lower["centre_mm"][1]  # pieces counted along the side, from its first corner
    channel = draw_recipe(read_recipe(part(profile([[30, 0], [0, 0], [0, 60], [30, 60]], 400))), tmp_path / "c.step")
    assert all(sorted(n.values()) == ["side.1", "side.2", "side.3", "side.4"] for n in channel.edge_names.values())


@needs_gmsh
def test_a_rib_made_bigger_keeps_its_supports_loads_probes_and_refines_on_the_same_features(tmp_path):
    old, new = drawn_pair(tmp_path, rib(), {"chord_mm": 500, "spar_d_mm": 16, "hole_count": 2, "hole_pitch_mm": 50})
    front_wall, front = hole_of(old, "front-spar")
    _, rear = hole_of(old, "rear-spar")
    _, third = hole_of(old, "lightening.3")
    _, second = hole_of(old, "lightening.2")
    rim = [second["centre_mm"][0] + 15, second["centre_mm"][1], 0.0]  # on lightening.2's rim
    setup = {
        "schema": SCHEMA, "regions": [region("R1", ["W1"])],
        "pieces": [{"id": "C1", "wall": "W1", "hole": front["id"]}, {"id": "C2", "wall": "W1", "hole": rear["id"],
                                                                     "within_mm": [[280, -20, -1], [310, 0, 1]]}],
        "supports": [{"id": "S1", "on": [{"piece": "C1"}, {"piece": "C2"}], "holds": "pinned"}],
        "loads": [{"id": "L1", "is": "edge force", "on": [{"wall": "W1", "edge": edge_named(old, "W1", "upper")}], "force_N": [0, 100, 0]},
                  {"id": "L2", "is": "point force", "wall": "W1", "at_mm": [400, 0, 0], "force_N": [0, 10, 0]},
                  {"id": "L3", "is": "pressure", "on": ["W1"], "pressure_kPa": 5, "pushes_on": "side_a"}],
        "probes": [{"id": "P1", "wall": "W1", "at_mm": rim}, {"id": "P2", "wall": "W1", "at_mm": [third["centre_mm"][0] + 15, 0, 0]}],
        "paths": [{"id": "A1", "wall": "W1", "from_mm": [40, 0, 0], "to_mm": [70, 0, 0]}],
        "refine": [{"id": "F1", "size_mm": 1, "wall": "W1", "hole": third["id"]}, {"id": "F2", "size_mm": 1, "piece": "C1"},
                   {"id": "F3", "size_mm": 2, "wall": "W1", "edge": edge_named(old, "W1", "trailing")}],
    }
    carried, not_found = replace_setup(setup, old, new)
    assert sorted((n["in"], n["id"]) for n in not_found) == [("probes", "P2"), ("refine", "F1")]
    assert all("lightening.3" in n["says"] and n["was"] in setup[n["in"]] for n in not_found)
    _, new_front = hole_of(new, "front-spar")
    _, new_rear = hole_of(new, "rear-spar")
    assert carried["pieces"][0] == {"id": "C1", "wall": "W1", "hole": new_front["id"]}
    scale = 16 / 20  # the box of the rear spar's piece moves with its hole and scales with its size
    assert carried["pieces"][1]["within_mm"][0] == pytest.approx([new_rear["centre_mm"][0] + (280 - rear["centre_mm"][0]) * scale,
                                                                  -20 * scale, -1 * scale])
    assert carried["loads"][0]["on"] == [{"wall": "W1", "edge": edge_named(new, "W1", "upper")}]
    assert carried["loads"][1]["at_mm"] == pytest.approx([400 * 500 / 450, 0, 0])
    _, new_second = hole_of(new, "lightening.2")
    probe = carried["probes"][0]["at_mm"]
    assert math.dist(probe, new_second["centre_mm"]) == pytest.approx(15, abs=1e-6)  # still on the rim of the 30 mm hole
    assert carried["paths"][0]["to_mm"] == pytest.approx([70 * 500 / 450, 0, 0])
    assert carried["refine"] == [{"id": "F2", "size_mm": 1, "piece": "C1"},
                                     {"id": "F3", "size_mm": 2, "wall": "W1", "edge": edge_named(new, "W1", "trailing")}]
    assert setup["probes"][0]["at_mm"] == rim  # the setup given is left as it was
    assert check_part_setup(new.part_map, carried)["state"] == "ready"


@needs_gmsh
def test_a_side_cut_in_pieces_carries_a_support_to_every_piece_and_refuses_one_edge(tmp_path):
    notch = {"is": "rectangle", "width_mm": {"size": "notch_w_mm"}, "height_mm": 20}
    described = part(rectangle(200, 120), cutout("notch", [{"size": "notch_x_mm"}, 100], **notch),
                     sizes={"notch_x_mm": 100, "notch_w_mm": 10})  # a hole at first: side.2 whole
    old, new = drawn_pair(tmp_path, described, {"notch_x_mm": 120, "notch_w_mm": 30})  # now across side.2: a notch
    assert old.features["notch"]["is"] == "hole" and new.features["notch"]["is"] == "notch"
    side = edge_named(old, "W1", "side.2")
    setup = {"schema": SCHEMA, "regions": [region("R1", ["W1"])],
             "supports": [{"id": "S1", "on": [{"wall": "W1", "edge": side}], "holds": "clamped"}],
             "refine": [{"id": "F1", "size_mm": 1, "wall": "W1", "edge": side},
                        {"id": "F2", "size_mm": 1, "wall": "W1", "hole": old.features["notch"]["hole"]}],
             "loads": [{"id": "L1", "is": "edge force", "on": [{"wall": "W1", "edge": edge_named(old, "W1", "side.4")}],
                        "force_N": [-100, 0, 0]}]}
    carried, not_found = replace_setup(setup, old, new)
    pieces = {edge_named(new, "W1", "side.2/1"), edge_named(new, "W1", "side.2/2")}
    assert {e["edge"] for e in carried["supports"][0]["on"]} == pieces
    assert [(n["id"], n["in"]) for n in not_found] == [("F1", "refine"), ("F2", "refine")]
    assert "cut in 2 pieces" in not_found[0]["says"] and "cutout notch" in not_found[1]["says"]
    back, lost = replace_setup(carried, new, old)  # a piece of a side whose pieces are not there at the other sizes
    assert lost[0]["id"] == "S1" and "piece 1 of its side.2" in lost[0]["says"]


@needs_gmsh
def test_walls_and_their_joins_are_carried_by_the_moves_that_made_them(tmp_path):
    described = part(rectangle({"size": "depth_mm"}, 80, ident="base"),
                     flange("base", [40, {"size": "depth_mm"}, 0], {"size": "height_mm"}, ident="back"),
                     sizes={"depth_mm": 60, "height_mm": 50})
    old, new = drawn_pair(tmp_path, described, {"depth_mm": 90, "height_mm": 40})
    back = old.features["back"]["wall"]
    top = edge_named(old, back, "side.3")  # the flange's free edge
    setup = {"schema": SCHEMA, "regions": [region("R1", [old.features["base"]["wall"]]), region("R2", [back])],
             "supports": [{"id": "S1", "on": [{"wall": old.features["base"]["wall"], "edge": edge_named(old, old.features["base"]["wall"], "side.1")}],
                           "holds": "clamped"}],
             "loads": [{"id": "L1", "is": "edge force", "on": [{"wall": back, "edge": top}], "force_N": [0, 50, 0]}],
             "probes": [{"id": "P1", "wall": back, "at_mm": [40, 60, 25]}]}
    carried, not_found = replace_setup(setup, old, new)
    assert not_found == []
    new_back = new.features["back"]["wall"]
    assert carried["loads"][0]["on"] == [{"wall": new_back, "edge": edge_named(new, new_back, "side.3")}]
    assert carried["probes"][0]["at_mm"] == pytest.approx([40, 90, 20])  # the flange's middle stays its middle
    assert check_part_setup(new.part_map, carried)["state"] == "ready"
    fewer = read_recipe(part(profile([[30, 0], [0, 0], [0, 60], [30, 60]], 400, ident="c")))
    three = draw_recipe(fewer, tmp_path / "three.step")
    two = draw_recipe(read_recipe(part(profile([[30, 0], [0, 0], [0, 60]], 400, ident="c"))), tmp_path / "two.step")
    gone = three.features["c.3"]["wall"]
    _, lost = replace_setup({"regions": [region("R1", [three.features["c.1"]["wall"], gone])]}, three, two)
    assert [(n["in"], n["was"]["walls"]) for n in lost] == [("regions", [gone])] and "(c.3) is not drawn" in lost[0]["says"]


@needs_gmsh
def test_the_tool_draws_the_new_sizes_and_answers_the_setup_carried_and_what_was_not(tmp_path):
    import json
    import subprocess
    import sys
    from pathlib import Path

    tool = Path(__file__).resolve().parents[1] / "tools" / "studio_tool.py"
    old = draw_recipe(read_recipe(rib()), tmp_path / "old.step")
    _, third = hole_of(old, "lightening.3")
    setup = {"schema": SCHEMA, "regions": [region("R1", ["W1"])],
             "supports": [{"id": "S1", "on": [{"wall": "W1", "edge": edge_named(old, "W1", "upper")}], "holds": "clamped"}],
             "loads": [{"id": "L1", "is": "pressure", "on": ["W1"], "pressure_kPa": 5, "pushes_on": "side_a"}],
             "refine": [{"id": "F1", "size_mm": 1, "wall": "W1", "hole": third["id"]}]}

    def run(request: dict, folder: str) -> dict:
        path = tmp_path / f"{folder}.json"
        path.write_text(json.dumps(request), encoding="utf-8")
        done = subprocess.run([sys.executable, str(tool), "part-resize", str(path), "--out", str(tmp_path / folder), "--limit-s", "60"],
                              capture_output=True, text=True, timeout=120)
        assert done.returncode == 0, done.stderr
        return json.loads((tmp_path / folder / "part-resized.json").read_text(encoding="utf-8"))

    answer = run({"description": rib(), "sizes": {"hole_count": 2}, "setup": setup}, "out")
    assert answer["state"] == "drawn" and answer["description"]["sizes"]["hole_count"] == 2 and "lightening.3" not in answer["features"]
    assert answer["setup"]["supports"] == setup["supports"] and answer["setup"]["refine"] == []
    assert [(n["in"], n["id"]) for n in answer["not_found"]] == [("refine", "F1")]
    assert run({"description": rib(), "sizes": {"hole_count": 4}}, "meet")["state"] == "refused"
    refused = run({"description": rib(), "sizes": {"hole_count": 2}, "setup": {"supports": "everywhere"}}, "bad")
    assert refused["state"] == "refused" and "setup" not in refused


@needs_gmsh
def test_a_lap_bonded_as_its_drawing_says_is_ready_and_a_thicker_adhesive_moves_the_laid_wall_with_its_setup(tmp_path):
    """The setup's bond is written from the drawing's `laid_on` (ADR-0213 amendment 4), the gap set as the layup stage sets it (half of
    each layup's thickness and the adhesive's); the gap changed with the adhesive, the setup carried is ready as it is."""
    thick = len(QUASI) * 0.18288
    glue = {"name": "a film adhesive", "thickness_mm": 0.2, "shear_modulus_mpa": 800.0, "poisson_ratio": 0.35}
    old, new = drawn_pair(tmp_path, lap(bond_gap_mm=thick + 0.2), {"bond_gap_mm": thick + 0.4})
    laid_on = old.features["upper"]["laid_on"]
    lower, upper = laid_on["wall"], old.features["upper"]["wall"]
    (x0, y0), (x1, y1) = laid_on["overlap_box_mm"]
    setup = {
        "schema": SCHEMA, "regions": [region("R1", [lower]), region("R2", [upper])],
        "supports": [{"id": "S1", "holds": "clamped", "on": [{"wall": lower, "edge": edge_named(old, lower, "side.1")}]}],
        "loads": [{"id": "L1", "is": "edge force", "on": [{"wall": upper, "edge": edge_named(old, upper, "side.3")}], "force_N": [0, 4000, 0]}],
        "probes": [{"id": "P1", "wall": upper, "at_mm": [(x0 + x1) / 2, (y0 + y1) / 2, laid_on["gap_mm"]]}],
        "connections": [{"id": "J1", "is": "bonded", "walls": [laid_on["wall"], upper], "adhesive": glue}],
    }
    checked = check_part_setup(old.part_map, setup)
    assert checked["state"] == "ready" and not checked["problems"]
    assert checked["connections"][0]["bonded_gap_mm"] == pytest.approx(thick + 0.2)
    carried, not_found = replace_setup(setup, old, new)
    assert not not_found and carried["connections"][0]["walls"] == [new.features["lower"]["wall"], new.features["upper"]["wall"]]
    assert carried["probes"][0]["at_mm"] == pytest.approx([12.5, 93.75, thick + 0.4])
    # the bond still states the old adhesive, so the check says the walls lie apart by other than it; with the new one it is ready
    says = {p["where"]: p["says"] for p in check_part_setup(new.part_map, carried)["problems"]}
    assert "lie half their layups' thicknesses apart and the adhesive layer between" in says["J1"]
    carried["connections"][0]["adhesive"] = {**glue, "thickness_mm": 0.4}
    assert check_part_setup(new.part_map, carried)["state"] == "ready"
