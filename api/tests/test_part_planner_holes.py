"""The part planner holds a part at a hole's bore and on an edge of its own outline (ADR-0171 amendment 20, FINDINGS part 2: a part
bolted or pinned through holes, or held along one curved edge, could not be held as it is in service), and reads 0 degrees along a
flat airfoil-shaped part's chord. On a made-up rib drawn by a recipe (`airfoil-rib-holes`: a NACA 0015 outline of 320 mm chord, two
18 mm spar holes at 80 and 220 mm and a 24 mm hole between), never on a practice problem."""

from __future__ import annotations

from test_part_planner import checked, offer, plan, step

from anisotropy_api import part_planner as pp
from part_check import checker, empty

RIB = "airfoil-rib-holes"
LAYUP = step("layup", "Lay up IM7/8552 [0/45/-45/90]2s on the rib", walls=["W1"], material="im7-8552", layup="[0/45/-45/90]2s")
PRESS = step("pressure", "put 3 kPa on it pushing on side A", walls=["W1"], value="3", unit="kPa", side="side_a")


def _rib(*steps, unread=(), setup=None):
    sentence = ", ".join(s["quote"] for s in steps if s["tool"] != "solve") + (", solve" if any(s["tool"] == "solve" for s in steps) else "")
    return sentence, checked(plan(*steps, unread=unread), sentence, RIB, setup)


def _groups(name: str = RIB) -> dict:
    return {g["id"]: g for g in pp.part_view("hold it", offer(name))["edge_groups"]}


def test_a_ribs_holes_and_its_own_curved_edges_are_each_offered_by_id_beside_its_ends():
    groups = _groups()
    assert list(groups) == ["end-x-high", "free-W1", "edge-W1-E1", "edge-W1-E2", "hole-W1-H1", "hole-W1-H2", "hole-W1-H3"]
    assert groups["edge-W1-E1"]["is"] == "edge E1 of W1, a curved edge 329.1 mm long, on its +y side"
    assert groups["edge-W1-E2"]["is"] == "edge E2 of W1, a curved edge 329.1 mm long, on its -y side"
    assert groups["hole-W1-H1"]["is"] == "the bore of hole H1 of W1 (round, 18 mm across, its centre at (80, 0, 0) mm)"
    assert groups["hole-W1-H2"]["is"] == "the bore of hole H2 of W1 (round, 24 mm across, its centre at (150, 0, 0) mm)"
    assert groups["end-x-high"]["edges"] == 1, "the trailing edge is the end at x = 320 mm, so it is not offered again as edge E3"


def test_a_rib_clamped_at_its_two_spar_holes_holds_each_bore_as_a_piece_of_the_whole_hole_and_is_ready_to_solve():
    hold = step("hold", "clamp the rib at both spar holes", edges=["hole-W1-H1", "hole-W1-H3"], holds="clamped")
    _, out = _rib(LAYUP, hold, PRESS, step("solve", "solve"))
    assert out.ok, out.reasons
    held = out.steps[1]
    assert {k: v for k, v in held["change"].items() if k != "effect"} == {"action": "hold", "holds": "clamped", "on": [{"wall": "W1", "hole": "H1"}, {"wall": "W1", "hole": "H3"}]}
    assert held["line"].startswith("Clamp the bore of hole H1 of W1 (round, 18 mm across")
    setup, _ = pp.change_part_setup(empty(), pp.changes_of(out.steps))
    assert setup["pieces"] == [{"id": "C1", "wall": "W1", "hole": "H1"}, {"id": "C2", "wall": "W1", "hole": "H3"}]
    assert setup["supports"] == [{"id": "S1", "on": [{"piece": "C1"}, {"piece": "C2"}], "holds": "clamped"}]
    assert checker(offer(RIB).nameless_map, setup)["state"] == "ready"


def test_a_hole_already_held_is_held_again_by_its_own_piece_and_freed_by_its_bore():
    setup, _ = pp.change_part_setup(empty(), [{"action": "hold", "holds": "pinned", "on": [{"wall": "W1", "hole": "H1"}]}])
    again, effects = pp.change_part_setup(setup, [{"action": "hold", "holds": "clamped", "on": [{"wall": "W1", "hole": "H1"}]}])
    assert again["pieces"] == [{"id": "C1", "wall": "W1", "hole": "H1"}], "the hole's piece is used again, not made twice"
    assert again["supports"] == [{"id": "S2", "on": [{"piece": "C1"}], "holds": "clamped"}] and effects[0]["emptied"] == ["S1"]
    freed, _ = pp.change_part_setup(again, [{"action": "free", "on": [{"wall": "W1", "hole": "H1"}]}])
    assert freed["supports"] == []


def test_a_support_on_a_piece_of_a_walls_area_stays_when_an_edge_is_held():
    # a setup the page left with a support on a piece of the wall's area (ADR-0187 amendment 2): a hold elsewhere keeps it
    setup = {**empty(), "pieces": [{"id": "C1", "wall": "W1", "within_mm": [[100, -30, -1], [120, 30, 1]]}],
             "supports": [{"id": "S1", "on": [{"piece": "C1"}], "holds": "clamped"}]}
    made, _ = pp.change_part_setup(setup, [{"action": "hold", "holds": "pinned", "on": [{"wall": "W1", "hole": "H2"}]}])
    assert [s["id"] for s in made["supports"]] == ["S1", "S2"] and made["pieces"][1] == {"id": "C2", "wall": "W1", "hole": "H2"}
    unloaded, _ = pp.change_part_setup(made, [{"action": "free", "on": [{"wall": "W1", "hole": "H2"}]}])
    assert [s["id"] for s in unloaded["supports"]] == ["S1"]


def test_a_rib_clamped_along_its_lower_edge_holds_that_edge_alone():
    hold = step("hold", "clamp the lower edge E2", edges=["edge-W1-E2"], holds="clamped")
    _, out = _rib(LAYUP, hold, PRESS, step("solve", "solve"))
    assert out.ok, out.reasons
    assert out.steps[1]["change"]["on"] == [{"wall": "W1", "edge": "E2"}]
    assert out.steps[1]["line"] == "Clamp edge E2 of W1, a curved edge 329.1 mm long, on its -y side: 1 edge of W1"


def test_a_bore_is_not_simply_supported_loaded_by_an_even_force_or_read_at_its_middle():
    sentence = "simply support the rib at its spar holes"
    out = checked(plan(step("hold", sentence, edges=["hole-W1-H1"], holds="simply supported"), service=None), sentence, RIB)
    assert not out.ok and any("a hole's bore is clamped, pinned or held in chosen freedoms" in r for r in out.reasons)
    sentence = "pull the front spar hole along +x with 200 N"
    out = checked(plan(step("force", sentence, edges=["hole-W1-H1"], value="200", unit="N", direction="+x"), service=None), sentence, RIB)
    assert not out.ok and any("a force is not put on a hole's bore here" in r for r in out.reasons)


def test_zero_degrees_along_a_flat_airfoils_chord_is_its_first_axis_and_the_words_are_read():
    chord = {d["id"]: d["is"] for d in pp.part_view("x", offer(RIB))["directions"]}["axis-1"]
    assert chord == "along the part's first axis, the chord, its length, 320 mm (x)"
    words = "Lay up IM7/8552 [0/45/-45/90]2s on the rib with 0 deg along the chord"
    for zero in ("axis-1", None):
        layup = step("layup", "Lay up IM7/8552 [0/45/-45/90]2s on the rib", walls=["W1"], material="im7-8552", layup="[0/45/-45/90]2s",
                     zero_degrees=zero)
        out = checked(plan(layup, service=None, unread=[{"quote": "with 0 deg along the chord", "reason": "not_offered"}]), words, RIB)
        assert out.ok and out.unread == [], (zero, out.reasons, out.unread)
        assert "0 degrees along the chord, its length (x)" in out.steps[0]["line"]
    named = step("layup", words, walls=["W1"], material="im7-8552", layup="[0/45/-45/90]2s", zero_degrees="axis-1")
    assert checked(plan(named, service=None), words, RIB).ok
    # words naming another direction than the one set stay unread
    layup = step("layup", "Lay up IM7/8552 [0/45/-45/90]2s on the rib", walls=["W1"], material="im7-8552", layup="[0/45/-45/90]2s")
    out = checked(plan(layup, service=None, unread=[{"quote": "with 0 deg along y", "reason": "not_offered"}]),
                  "Lay up IM7/8552 [0/45/-45/90]2s on the rib with 0 deg along y", RIB)
    assert out.unread == [{"quote": "with 0 deg along y", "reason": "not_offered"}]


def test_a_flat_rectangular_panel_keeps_its_length_and_offers_none_of_its_edges_twice():
    assert {d["id"]: d["is"] for d in pp.part_view("x", offer("skin-panel-surface"))["directions"]}["axis-1"].startswith(
        "along the part's first axis, the length,")
    assert not [g for g in _groups("skin-panel-surface") if g.startswith("edge-")], "each of its four edges is an end alone"
