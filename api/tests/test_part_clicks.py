"""The places clicked on a part (ADR-0255, `part_clicks.py`): a click found on the map by its size and position as well as its number,
the words that point at it written out as the place, and a plan held to it. The maps are the public parts of `tests/fixtures/part-agent/`,
the setup's check is the real one, and each plan is what a model might answer, written here: no model is called."""

from __future__ import annotations

import copy

import pytest

from anisotropy_api import part_clicks as pc
from anisotropy_api import part_planner as pp

from part_check import checker, empty, part_map
from test_part_planner import plan, step

PLATE = "plate-two-holes"
PANEL = "z-stringer-surfaces"


def pick(name: str, wall: str, own: str | None = None, at=None) -> dict:
    place = next(p for p in pc.places(part_map(name)) if (p["wall"], p["id"]) == (wall, own))
    return {**place, "at_mm": at}


def read(sentence: str, *picks: dict, name: str = PLATE) -> pc.Read:
    return pc.read(list(picks), part_map(name), sentence)


def judged(sentence: str, picks: list[dict], *steps, name: str = PLATE, setup: dict | None = None, **more):
    """A plan judged on a message with its clicks, each step's quote written as the message was typed, then read as the message was."""
    m = part_map(name)
    said = pc.read(picks, m, sentence)
    assert said.question is None, said.question
    offer = pp.with_clicks(pp.read_offer(m, setup or empty()), said.clicks)
    return pp.check_part_plan(plan(*steps, **more), said.sentence, offer, checker), said.sentence


E1, E2, E3, H1, H2, W1 = (pick(PLATE, "W1", own) for own in ("E1", "E2", "E3", "H1", "H2", None))
FACE = {**W1, "at_mm": [120.5, 40, 3]}


# ------------------------------------------------------------------------------------------------------------ the click found

def test_every_place_of_every_map_is_found_as_itself():
    for name in (PLATE, PANEL, "product-wing", "t-joint", "airfoil-rib-holes", "wing-box-surfaces", "z-stringer-surfaces"):
        m = part_map(name)
        for place in pc.places(m):
            [click] = pc.found([place], m)
            assert (click.kind, click.wall, click.id) == (place["is"], place["wall"], place["id"]), (name, place)


def test_a_wall_numbered_again_is_followed_by_its_size_and_position_and_a_place_that_moved_is_asked():
    m = part_map(PANEL)
    renamed = copy.deepcopy(m)
    first, second = (w["id"] for w in renamed["walls"][:2])
    renamed["walls"][0]["id"], renamed["walls"][1]["id"] = second, first
    edge = next(p for p in pc.places(m) if p["wall"] == first and p["is"] == "edge")
    [click] = pc.found([edge], renamed)
    assert click.wall == second and click.id == edge["id"]
    for change in ({"size": edge["size"] + 1}, {"centre_mm": [edge["centre_mm"][0] + 1, *edge["centre_mm"][1:]]}):
        with pytest.raises(pc.ClickLost, match="Click the place you mean on the model, then send your answer"):
            pc.found([{**edge, **change}], m)


def test_a_hole_whose_own_number_shifted_is_asked_and_never_taken_by_its_number():
    m = part_map(PLATE)
    holes = m["walls"][0]["holes"]
    holes[0]["id"], holes[1]["id"] = holes[1]["id"], holes[0]["id"]
    with pytest.raises(pc.ClickLost):
        pc.found([H1], m)


def test_a_corner_is_found_where_its_two_edges_meet():
    m = part_map(PLATE)
    corner = {"is": "corner", "wall": "W1", "id": "E1/E2", "size": 90.0, "centre_mm": [0, 0, 1.5], "at_mm": None}
    point = next((p for e, p in pc.corners_of(m["walls"][0]) if e == "E1" and any(e2 == "E2" and p2 == p for e2, p2 in pc.corners_of(m["walls"][0]))), None)
    if point is None:
        pytest.skip("the map draws no outline")
    corner["centre_mm"] = list(point)
    [click] = pc.found([corner], m)
    assert click.words.startswith("the corner of W1 at the point x = ")
    with pytest.raises(pc.ClickLost):
        pc.found([{**corner, "centre_mm": [5, 5, 5]}], m)


# ------------------------------------------------------------------------------------------------------- the words that point

@pytest.mark.parametrize("sentence, picks, becomes", [
    ("Pull this edge with 2 kN", [E2], "Pull edge E2 of W1 with 2 kN"),
    ("Hold this edge and pull this one with 2 kN", [E1, E3], "Hold edge E1 of W1 and pull edge E3 of W1 with 2 kN"),
    ("Hold this edge and pull the other one with 2 kN", [E1, E3], "Hold edge E1 of W1 and pull edge E3 of W1 with 2 kN"),
    ("Clamp these two edges and pull this one along x", [E1, E3, E2], "Clamp edge E1 of W1 and edge E3 of W1 and pull edge E2 of W1 along x"),
    ("Clamp both edges and push on this face", [E1, E3, W1], "Clamp edge E1 of W1 and edge E3 of W1 and push on wall W1"),
    ("Clamp the first edge and pull the second one", [E1, E3], "Clamp edge E1 of W1 and pull edge E3 of W1"),
    ("Pull with 2 kN", [E2], "Pull edge E2 of W1 with 2 kN"),
    ("clamp it", [E1], "clamp edge E1 of W1"),
    ("Clamp the edge at x = 0 and pull the edge with 2 kN", [E2], "Clamp the edge at x = 0 and pull edge E2 of W1 with 2 kN"),
    ("Hold everything except this edge", [E1], "Hold everything except edge E1 of W1"),
    ("Put a 200 N force here", [FACE], "Put a 200 N force at the point x = 120.5 mm, y = 40 mm, z = 3 mm on W1"),
    ("How much does this point move?", [FACE], "How much does the point x = 120.5 mm, y = 40 mm, z = 3 mm on W1 move?"),
    ("Put 5 kPa on this face", [FACE], "Put 5 kPa on wall W1"),
    ("Make these holes 12 mm", [H1, H2], "Make hole H1 of W1 and hole H2 of W1 12 mm"),
    ("Lay up this part [0/90]s and clamp this edge", [E1], "Lay up this part [0/90]s and clamp edge E1 of W1"),
    ("Solve it", [E1], "Solve it"),  # nothing of the message is of a place
    ("Clamp the end at x = 0", [E2], "Clamp the end at x = 0"),
])
def test_the_words_that_point_are_written_out_as_the_place(sentence, picks, becomes):
    said = read(sentence, *picks)
    assert (said.question, said.sentence) == (None, becomes)


@pytest.mark.parametrize("sentence, picks, asks", [
    ("Pull this edge with 2 kN", [E1, E3], "Which do you mean by “this edge”?"),
    ("Hold this edge and pull this one with 2 kN", [E1], "means two places, and you clicked one"),
    ("Clamp these edges", [E1], "Hold Shift and click every place"),
    ("Pull this hole", [E2], "you clicked edge E2 of W1"),
    ("Clamp this 80 mm edge", [E2], "you clicked edge E2 of W1, 200 mm long"),
    ("Hold this edge", [], "Which edge do you mean by “this edge”?"),
    ("Hold this edge", [E1, W1], "You also clicked wall W1"),
    ("Hold this edge, pull this edge", [E1, E2, E3], "Which do you mean"),
])
def test_words_that_could_mean_more_than_one_click_or_none_are_asked_with_the_message_kept_as_typed(sentence, picks, asks):
    said = read(sentence, *picks)
    assert said.question is not None and asks in said.question and said.question.endswith(pc.CLICK_AGAIN)
    assert said.sentence == sentence, "the places are clicked again for the message as it was typed"


def test_a_page_that_sends_no_clicks_changes_nothing():
    assert pc.read(None, part_map(PLATE), "Hold this edge") == pc.Read("Hold this edge", said="Hold this edge")


def test_an_answer_keeps_the_places_its_message_had_and_reads_only_its_own_words():
    first = read("Clamp the edge at x = 0 and pull this edge with 2 kN", E2).sentence
    whole = first + ". Along x. Also hold this edge"
    said = pc.read([E2, E1], part_map(PLATE), whole, len(first))
    assert said.question is None and said.sentence == first + ". Along x. Also hold edge E1 of W1"


def test_a_stage_follows_a_wall_numbered_again_and_stops_where_its_place_is_gone():
    m = part_map(PANEL)
    renamed = copy.deepcopy(m)
    first, second = (w["id"] for w in renamed["walls"][:2])
    renamed["walls"][0]["id"], renamed["walls"][1]["id"] = second, first
    edge = next(p for p in pc.places(m) if p["wall"] == first and p["is"] == "edge")
    whole = pc.read([edge], m, "Pull this edge with 2 kN and solve").sentence
    now = pc.carried([edge], renamed, whole, whole)
    assert now.sentence == f"Pull edge {edge['id']} of {second} with 2 kN and solve" and now.clicks[0].wall == second
    renamed["walls"][0]["edges"] = [{**e, "length_mm": e["length_mm"] + 5} for e in renamed["walls"][0]["edges"]]
    assert "changed since you clicked" in pc.carried([edge], renamed, whole, whole).refused
    assert pc.carried([edge], renamed, "Solve it.", whole).refused is None, "a stage whose words name no such place is not stopped"


# -------------------------------------------------------------------------------------------------- the plan held to the click

def test_pull_this_edge_is_taken_on_that_edge_alone():
    m = part_map(PLATE)
    offer = pp.read_offer(m, empty())
    edges = {e["id"]: e["centre_mm"] for e in m["walls"][0]["edges"]}
    group_of = {own: next(g.id for g in offer.groups.values() if len(g.edges) == 1 and g.edges[0].id == own) for own in edges}
    for clicked in edges:
        out = pc.outward(m, pc.found([pick(PLATE, "W1", clicked)], m)[0])
        way = ("+" if out[1] == "high" else "-") + "xyz"[out[0]]
        for planned in edges:
            out, _ = judged("Pull this edge with 2 kN", [pick(PLATE, "W1", clicked)],
                            step("force", f"Pull edge {clicked} of W1 with 2 kN", edges=[group_of[planned]], value="2", unit="kN", direction=way))
            assert (not out.reasons) == (planned == clicked), (clicked, planned, out.reasons)
            if planned != clicked:
                assert out.asking.startswith("I could not plan this on the place you clicked")


def test_a_step_with_no_place_in_its_words_goes_on_the_click():
    quote = "2 kN along x"
    for edges, kept in ((["end-x-high"], True), (["end-x-low"], False)):
        out, _ = judged(quote, [pick(PLATE, "W1", "E4") if part_map(PLATE)["walls"][0]["edges"][3]["centre_mm"][0] == 200 else
                                next(p for p in pc.places(part_map(PLATE)) if p["is"] == "edge" and p["centre_mm"][0] == 200)],
                        step("force", quote, edges=edges, value="2", unit="kN", direction="+x"))
        assert (not out.reasons) == kept, out.reasons


def test_two_clicks_swapped_between_a_hold_and_a_force_are_stopped():
    m = part_map(PLATE)
    left = next(p for p in pc.places(m) if p["is"] == "edge" and p["centre_mm"][0] == 0)
    right = next(p for p in pc.places(m) if p["is"] == "edge" and p["centre_mm"][0] == 200)
    sentence = "Clamp this edge and pull this one with 2 kN"
    hold, force = f"Clamp edge {left['id']} of W1", f"pull edge {right['id']} of W1 with 2 kN"
    whole = f"{hold} and {force}"
    for quotes in ((hold, force), (whole, whole)):  # a quote may run over both clauses: each step is held to its own
        for held, pulled, way, kept in (("end-x-low", "end-x-high", "+x", True), ("end-x-high", "end-x-low", "-x", False),
                                        ("end-x-low", "end-x-low", "-x", False)):
            out, _ = judged(sentence, [left, right], step("hold", quotes[0], edges=[held], holds="clamped"),
                            step("force", quotes[1], edges=[pulled], value="2", unit="kN", direction=way))
            assert (not out.reasons) == kept, (quotes, held, pulled, out.reasons)


def test_a_clicked_place_the_message_names_is_never_left_out():
    m = part_map(PLATE)
    left = next(p for p in pc.places(m) if p["is"] == "edge" and p["centre_mm"][0] == 0)
    out, _ = judged("Clamp the end at x = 200 and hold this edge", [left], step("hold", "Clamp the end at x = 200", edges=["end-x-high"], holds="clamped"))
    assert any(f"no step goes on edge {left['id']} of W1" in reason for reason in out.reasons)


def test_all_but_the_click_and_the_edge_opposite_are_read():
    m = part_map(PLATE)
    left = next(p for p in pc.places(m) if p["is"] == "edge" and p["centre_mm"][0] == 0)
    for sentence, tries in (("Clamp all edges except this one", ((["end-x-high", "end-y-low", "end-y-high"], True), (["free-W1"], False), (["end-x-high"], False))),
                            ("Clamp the edge opposite this one", ((["end-x-high"], True), (["end-x-low"], False), (["end-y-low"], False)))):
        for edges, kept in tries:
            out, said = judged(sentence, [left], step("hold", pc.read([left], m, sentence).sentence, edges=edges, holds="clamped"))
            assert (not out.reasons) == kept, (said, edges, out.reasons)


def test_a_face_a_point_and_a_hole():
    m = part_map(PANEL)
    walls = [p for p in pc.places(m) if p["is"] == "wall"]
    assert len(walls) > 1
    for wall in walls:
        quote = f"Lay up IM7/8552 [0/90]s on wall {wall['wall']}"
        for other in walls:
            out, _ = judged("Lay up IM7/8552 [0/90]s on this face", [wall],
                            step("layup", quote, walls=[other["wall"]], material="im7-8552", layup="[0/90]s"), name=PANEL)
            assert (not out.reasons) == (other is wall), out.reasons
    said = read("Put a 200 N force down here", FACE).sentence
    out, _ = judged("Put a 200 N force down here", [FACE], step("point_force", said, walls=["W1"], at=["120.5 mm", "40 mm", "3 mm"], value="200", unit="N", direction="-z"))
    assert not out.reasons, out.reasons
    for hole, kept in (("hole-W1-H1", True), ("hole-W1-H2", False)):
        out, _ = judged("Clamp this hole", [H1], step("hold", "Clamp hole H1 of W1", edges=[hole], holds="clamped"))
        assert (not out.reasons) == kept, out.reasons


def test_the_model_is_shown_the_places_only_when_some_are_clicked():
    m = part_map(PLATE)
    offer = pp.read_offer(m, empty())
    assert "clicked" not in pp.part_view("Clamp it", offer)
    shown = pp.part_view("Clamp edge E1 of W1", pp.with_clicks(offer, pc.found([E1, FACE], m)))["clicked"]
    assert [sorted(p) for p in shown["places"]] == [["edge_group", "is"], ["is", "wall"]]
    assert all(p.get("edge_group", "end-x-low") in offer.groups for p in shown["places"])


# ------------------------------------------------------------------------------------------------- the reader, and a size change

def test_a_message_is_written_out_by_its_reader():
    """The reader of the words that point (`part_clicks.settled`), called as `test_long_messages.py` times it."""
    clicks = pc.found([E1, E3, FACE], part_map(PLATE))
    said, question = pc.settled("Clamp both edges, press on this face with 5 kPa and solve", clicks)
    assert question is None and said == "Clamp edge E1 of W1 and edge E3 of W1, press on wall W1 with 5 kPa and solve"


def _rib():
    import json
    from part_check import PAGES
    from test_part_start import RIB_DESIGN, RIB_PART
    drawn = json.loads((PAGES / "flat-wing-rib-drawn.json").read_text(encoding="utf-8"))["drawn"]
    return drawn, RIB_DESIGN["recipe"], RIB_PART


def test_a_clicked_hole_is_changed_by_the_size_that_draws_it_and_the_others_it_draws_are_asked():
    from anisotropy_api import part_start
    drawn, recipe, part = _rib()
    m, features = drawn["map"], drawn["features"]
    holes = {p["id"]: p for p in pc.places(m) if p["is"] == "hole"}

    def change(own: str, name: str, sentence: str = "Make this hole {} mm in diameter"):
        said = pc.read([holes[own]], m, sentence.format(value))
        assert said.question is None
        raw = {"steps": [{"tool": "change_size", "args": {"name": name, "value": value, "unit": "mm", "how": "to"}, "quote": f"{value} mm"}],
               "question": None, "unread": []}
        sizes = pc.Sizes(said.clicks, recipe, features)
        return part_start.check_resize(raw, said.sentence, part, recipe, None, None, sizes), sizes

    value = "17"
    good, sizes = change("H1", "front_spar_at_mm", "Move this hole to {} mm from the leading edge")
    assert not good.reasons and good.question is None and good.steps
    assert sizes.view()[0]["drawn_by"] == ["front_spar_at_mm", "spar_d_mm"]
    bad, _ = change("H1", "hole_d_mm")
    assert "does not draw hole H1 of W1" in bad.reasons[0] and "Which size should change" in bad.asking
    asked, _ = change("H3", "hole_d_mm")
    assert asked.question == "The size that draws hole H3 of W1 also draws hole H2 of W1 and hole H4 of W1. Should all of them change?"
    assert change("H3", "hole_d_mm", "Make this hole {} mm in diameter, all the holes")[0].steps


# --------------------------------------------------------------------------------------------------------------- the routes

def test_a_click_is_read_strictly():
    from pydantic import ValidationError
    from anisotropy_api.schemas import PartPick, picks_sent
    assert picks_sent([PartPick.model_validate(E1)]) == [E1] and picks_sent(None) is None and picks_sent([]) == []
    for bad in ({"id": None}, {"id": "H1"}, {"id": "E1/E2"}, {"size": float("nan")}, {"centre_mm": [0, 0]}, {"wall": "wing"}, {"is": "line"}, {"name": "x"}):
        with pytest.raises(ValidationError):
            PartPick.model_validate({**E1, **bad})


def test_a_point_clicked_on_a_face_is_not_taken_on_another_face_of_the_same_plane():
    m = copy.deepcopy(part_map(PLATE))
    twin = copy.deepcopy(m["walls"][0])
    twin["id"] = "W2"
    m["walls"].append(twin)
    click = {**W1, "at_mm": [100, 40, m["walls"][0]["centre_mm"][2]]}
    said = pc.read([click], m, "Put a 200 N force along x here")
    [named] = said.clicks
    at = tuple(click["at_mm"])
    for wall, kept in (("W1", True), ("W2", False)):
        on = pc.Placed(1, "point_force", said.sentence, walls=frozenset({wall}), point=at)
        assert (not pc.reasons([on], said.sentence, [named], m, {})) == kept


# ------------------------------------------------------------------------------- the words and the click against each other

E4 = pick(PLATE, "W1", "E4")  # the end at x = 200; E1 is the end at x = 0


@pytest.mark.parametrize("sentence, picks, becomes", [
    ("Hold the first and pull the second with 2 kN", [E1, E4], "Hold edge E1 of W1 and pull edge E4 of W1 with 2 kN"),
    ("Pull the second with 2 kN and hold the first", [E1, E4], "Pull edge E4 of W1 with 2 kN and hold edge E1 of W1"),
    ("Fix the first edge I clicked, then pull the last edge I clicked with 2 kN", [E1, E4], "Fix edge E1 of W1, then pull edge E4 of W1 with 2 kN"),
    ("Clamp the edge I clicked first and pull the one I clicked last with 2 kN", [E1, E4], "Clamp edge E1 of W1 and pull edge E4 of W1 with 2 kN"),
    ("My first click is clamped, my second click is pulled with 2 kN", [E1, E4], "edge E1 of W1 is clamped, edge E4 of W1 is pulled with 2 kN"),
    ("Hold click 2 and pull #1 with 1 kN", [E1, E4], "Hold edge E4 of W1 and pull edge E1 of W1 with 1 kN"),
    ("Hold the former and pull the latter with 2 kN", [E1, E4], "Hold edge E1 of W1 and pull edge E4 of W1 with 2 kN"),
    ("Hold the first, pull the other with 2 kN", [E1, E4], "Hold edge E1 of W1, pull edge E4 of W1 with 2 kN"),
    ("Clamp the first two and pull the last with 2 kN", [E1, E3, E4], "Clamp edge E1 of W1 and edge E3 of W1 and pull edge E4 of W1 with 2 kN"),
    ("Clamp the first hole and pull the second edge with 1 kN", [H1, E4], "Clamp hole H1 of W1 and pull edge E4 of W1 with 1 kN"),
    ("The first ply fails first. Clamp this edge", [E1], "The first ply fails first. Clamp edge E1 of W1"),
    ("What is the first mode when I clamp this edge?", [E1], "What is the first mode when I clamp edge E1 of W1?"),
])
def test_clicks_named_by_the_order_they_were_made_in(sentence, picks, becomes):
    said = read(sentence, *picks)
    assert (said.question, said.sentence) == (None, becomes)


@pytest.mark.parametrize("sentence, wrong, right", [
    ("Hold this edge at x = 0", E4, E1), ("Pull this edge, at x = 200 mm, with 2 kN", E1, E4), ("Hold this left edge", E4, E1), ("Hold this top edge", E2, E3),
    ("Hold this edge on the left", E4, E1), ("Hold this edge, the left one, and solve", E4, E1), ("Hold this short edge", E3, E1), ("Hold this long edge", E1, E2),
    ("Hold this edge (E2)", E4, E2), ("Clamp the left end, this edge", E4, E1), ("At x = 0 clamp this edge", E4, E1), ("Clamp the left end here", E4, E1),
    ("Clamp this small hole", H2, H1), ("Put 50 N here, at x = 120 mm", {**FACE, "at_mm": [20, 40, 3]}, FACE),
])
def test_words_beside_the_click_that_say_another_place_are_asked_about(sentence, wrong, right):
    said = read(sentence, wrong)
    assert said.question and "These are not the same place" in said.question and said.question.endswith(pc.CLICK_AGAIN)
    assert read(sentence, right).question is None


@pytest.mark.parametrize("sentence", ["Pull this edge to the left with 2 kN", "Pull this edge along x with 2 kN", "Hold this edge and the left end", "Hold this edge, at x = 0 pull with 2 kN"])
def test_a_way_or_a_second_place_beside_the_click_is_no_disagreement(sentence):
    assert read(sentence, E4).question is None


def test_a_name_of_the_file_beside_the_click_is_held_to_it():
    m = part_map(PANEL)
    webs = [w["id"] for w in m["walls"] if "web" in pc._wall_words(m, w["id"])]
    others = [w["id"] for w in m["walls"] if pc._wall_words(m, w["id"]).strip() and w["id"] not in webs]
    if not webs:  # the part's walls carry no such name: give them one
        m = copy.deepcopy(m)
        m["bodies"] = [{**b, "name": name} for b, name in zip(m["bodies"], ["web", "flange", "skin", "cap", "leg"], strict=False)]
        webs, others = ([w for b in m["bodies"] if ("web" in b["name"]) == is_web for w in b["walls"]] for is_web in (True, False))
    face = {p["wall"]: {**p, "at_mm": None} for p in pc.places(m) if p["is"] == "wall"}
    assert pc.read([face[others[0]]], m, "Push on this web with 5 kPa").question
    assert pc.read([face[webs[0]]], m, "Push on this web with 5 kPa").question is None


def _hold(quote: str, *edges: str) -> dict:
    return step("hold", quote, edges=list(edges), holds="clamped")


@pytest.mark.parametrize("sentence, click, steps", [
    # the plan follows the words
    ("Clamp the left end", E4, [_hold("Clamp the left end", "end-x-low")]),
    ("Clamp the end at x = 0 mm", E3, [_hold("Clamp the end at x = 0 mm", "end-x-low")]),
    ("Clamp E1", E4, [_hold("Clamp E1", "end-x-low")]),
    ("Clamp the small hole", H2, [_hold("Clamp the small hole", "hole-W1-H1")]),
    # the plan follows the click
    ("Clamp the left end", E4, [_hold("Clamp the left end", "end-x-high")]),
    ("Clamp the end at x = 0 mm", E3, [_hold("Clamp the end at x = 0 mm", "end-y-high")]),
    ("Clamp E1", E4, [_hold("Clamp E1", "end-x-high")]),
])
def test_words_and_a_click_that_name_different_places_are_asked_at_once_whichever_the_plan_follows(sentence, click, steps):
    out, _ = judged(sentence, [click], *steps)
    assert out.reasons and out.ask_now, "not sent back to the model: a second plan would follow one of the two in silence"
    assert out.asking.startswith("You clicked ") and "name another place" in out.asking and out.asking.endswith(pc.CLICK_AGAIN)


@pytest.mark.parametrize("sentence, click, steps", [
    ("Clamp the left end", E1, [_hold("Clamp the left end", "end-x-low")]),
    ("Clamp all four edges", E4, [_hold("Clamp all four edges", "end-x-low", "end-x-high", "end-y-low", "end-y-high")]),
    ("Clamp the left end", W1, [_hold("Clamp the left end", "end-x-low")]),
    # the answer to the question: the place alone, after the words it settles
    ("Clamp the left end. This one", E4, [_hold("Clamp the left end", "end-x-high")]),
    ("Clamp the left end. I mean this edge", E1, [_hold("Clamp the left end", "end-x-low")]),
])
def test_words_and_a_click_that_agree_or_were_answered_are_planned(sentence, click, steps):
    out, _ = judged(sentence, [click], *steps)
    assert not out.reasons, out.reasons


def test_an_answer_still_holds_the_plan_to_the_click():
    out, _ = judged("Clamp the left end. This one", [E4], _hold("Clamp the left end", "end-x-low"))
    assert out.reasons


def test_words_shown_to_the_engineer_hold_no_id_of_the_planner():
    offer = pp.read_offer(part_map(PLATE), empty())
    said = pp.in_words("Is the load on end-x-low, on `end-x-high` or at the hole-W1-H1?", offer)
    assert said.startswith("Is the load on the end at x = 0 mm, on the end at x = 200 mm or at the bore of hole H1 of W1") and "end-x" not in said
    assert pp.in_words("A mid-end-load is fine", offer) == "A mid-end-load is fine"


def test_a_face_is_told_with_its_whole_area():
    assert "15720 mm²" in pc.found([W1], part_map(PLATE))[0].about


# --------------------------------------------------------------------- choosing among clicks, spots on one face, one instruction on two places

SPOT_1, SPOT_2 = ({**W1, "at_mm": at} for at in ([20, 30, 3], [120.5, 40, 3]))
AT_1, AT_2 = "the point x = 20 mm, y = 30 mm, z = 3 mm on W1", "the point x = 120.5 mm, y = 40 mm, z = 3 mm on W1"


@pytest.mark.parametrize("sentence, picks, becomes, kept", [
    ("Clamp only the first edge I clicked", [E1, E4], "Clamp only edge E1 of W1", ["E1"]),
    ("Clamp only the second of my clicks", [E1, E4], "Clamp only edge E4 of W1", ["E4"]),
    ("Of the two edges I clicked, hold only the first", [E1, E4], "Of the two edges I clicked, hold only edge E1 of W1", ["E1"]),
    ("Only one of my clicks counts: clamp the first", [E1, E4], "Only one of my clicks counts: clamp edge E1 of W1", ["E1"]),
    ("Use only the last click: clamp it", [E1, E4], "Use only edge E4 of W1: clamp edge E4 of W1", ["E4"]),
    ("Clamp the first and ignore the second", [E1, E4], "Clamp edge E1 of W1 and ignore edge E4 of W1", ["E1"]),
    ("Clamp the second, the first was a mistake", [E1, E4], "Clamp edge E4 of W1, edge E1 of W1 was a mistake", ["E4"]),
    ("clamp just this edge", [E1, W1], "clamp just edge E1 of W1", ["E1"]),
    ("Clamp both this edge and the left end", [E4], "Clamp edge E4 of W1 and the left end", ["E4"]),
    ("Clamp both this edge and that one", [E1, E4], "Clamp edge E1 of W1 and edge E4 of W1", ["E1", "E4"]),
    ("Push on this face with 5 kPa", [SPOT_1, SPOT_2], "Push on wall W1 with 5 kPa", [None]),
    ("Put 50 N down at the first spot and 80 N down at the second", [SPOT_1, SPOT_2], f"Put 50 N down at {AT_1} and 80 N down at {AT_2}", [None, None]),
    ("80 N down at my second click, 50 N down at the first", [SPOT_1, SPOT_2], f"80 N down at {AT_2}, 50 N down at {AT_1}", [None, None]),
    ("Put 50 N down here and 80 N down here", [SPOT_1, SPOT_2], f"Put 50 N down at {AT_1} and 80 N down at {AT_2}", [None, None]),
])
def test_words_choose_among_the_clicks(sentence, picks, becomes, kept):
    said = read(sentence, *picks)
    assert (said.question, said.sentence, [c.id for c in said.clicks]) == (None, becomes, kept)


def test_only_this_edge_with_two_edges_clicked_is_still_asked():
    assert "Which do you mean" in read("Only hold this edge", E1, E4).question


def _down(quote: str, at: list, value: str) -> dict:
    return step("point_force", quote, walls=["W1"], at=at, value=value, unit="N", direction="-z")


def test_forces_at_two_spots_of_one_face_are_each_held_to_their_own():
    sentence, one, two = "Put 50 N down at the first spot and 80 N down at the second", ["20 mm", "30 mm", "3 mm"], ["120.5 mm", "40 mm", "3 mm"]
    first, second = read(sentence, SPOT_1, SPOT_2).sentence.split(" and ")
    for steps, kept in (([_down(first, one, "50"), _down(second, two, "80")], True), ([_down(first, two, "50"), _down(second, one, "80")], False),
                        ([_down(first, one, "50")], False)):
        out, _ = judged(sentence, [SPOT_1, SPOT_2], *steps)
        assert (not out.reasons) == kept, out.reasons


@pytest.mark.parametrize("sentence, written, steps, kept", [
    ("Clamp this edge and the left end", "Clamp edge E4 of W1 and the left end", [["end-x-low", "end-x-high"]], True),
    ("Clamp this edge and the left end", "Clamp edge E4 of W1 and the left end", [["end-x-low"], ["end-x-high"]], True),  # the same words, a step each
    ("Clamp this edge and the left end", "Clamp edge E4 of W1 and the left end", [["end-x-low"]], False),
    ("Clamp this edge and the left end", "Clamp edge E4 of W1 and the left end", [["end-x-high"]], False),
    ("Clamp this edge and the opposite one", "Clamp edge E4 of W1 and the opposite one", [["end-x-low", "end-x-high"]], True),
    ("Clamp this edge and the opposite one", "Clamp edge E4 of W1 and the opposite one", [["end-x-high"]], False),
])
def test_one_instruction_on_the_click_and_on_another_place(sentence, written, steps, kept):
    out, said = judged(sentence, [E4], *[_hold(written, *edges) for edges in steps])
    assert said == written and (not out.reasons) == kept, out.reasons


def _pulled() -> dict:
    return {**empty(), "loads": [{"id": "L1", "is": "edge force", "on": [{"wall": "W1", "edge": "E4"}], "force_N": [2000.0, 0, 0]}]}


def test_a_changed_value_keeps_the_way_the_load_there_points():
    for sentence, setup, way, kept in (("Change the force on this edge to 3 kN", _pulled(), "+x", True), ("Change the force on this edge to 3 kN", _pulled(), "-x", False),
                                       ("Change the force on this edge to 3 kN", _pulled(), "+y", False), ("Change the force on this edge to 3 kN", empty(), "+x", False),
                                       ("Put a force of 3 kN on this edge", _pulled(), "+x", False)):  # no word of a change: which way is asked, as ever
        out, _ = judged(sentence, [E4], step("force", read(sentence, E4).sentence, edges=["end-x-high"], value="3", unit="kN", direction=way), setup=setup)
        assert (not out.reasons) == kept, (sentence, way, out.reasons)
    offer = pp.with_clicks(pp.read_offer(part_map(PLATE), _pulled()), pc.found([E4, E1], part_map(PLATE)))
    places = pp.part_view("x", offer)["clicked"]["places"]
    assert places[0]["now"] == ["a force of [2000.0, 0, 0] N in x, y, z"] and "now" not in places[1]


def _made(monkeypatch, sentence: str, picks: list[dict], raw: dict):
    """A message planned by a model that always answers `raw`."""
    from types import SimpleNamespace

    from anisotropy_api import planner
    monkeypatch.setattr(planner, "_asked", lambda *a, **k: SimpleNamespace(raw=raw, writer="claude", model="m", reason=None, calls=[]))
    monkeypatch.setattr(planner, "_billed", lambda calls, reading: reading)
    m = part_map(PLATE)
    said = pc.read(picks, m, sentence)
    return pp.make_part_plan(None, said.sentence, pp.with_clicks(pp.read_offer(m, empty()), said.clicks), checker, [])


def test_a_planners_own_question_about_the_place_says_what_was_clicked(monkeypatch):
    made = _made(monkeypatch, "Clamp the small end", [E4], {**plan(), "question": "Which end is the small end, the end at x = 0 mm or the end at y = 0 mm?"})
    assert made.state == "question" and "You clicked edge E4 of W1" in made.question and made.question.endswith(pc.CLICK_AGAIN)
    for question in ("Which way does the force on the edge act?", "Which end is meant, edge E4 of W1 or the end at x = 0 mm?"):
        offer = pp.with_clicks(pp.read_offer(part_map(PLATE), empty()), pc.found([E4], part_map(PLATE)))
        assert pc.with_the_click(question, "Pull the small end", offer.clicks) == question


def test_the_checks_own_words_are_never_shown_to_the_engineer(monkeypatch):
    sentence = "Put 50 N down at the first spot and 80 N down at the second"
    first, second = read(sentence, SPOT_1, SPOT_2).sentence.split(" and ")
    made = _made(monkeypatch, sentence, [SPOT_1, SPOT_2], plan(_down(first, ["70 mm", "35 mm", "3 mm"], "50"), _down(second, ["120.5 mm", "40 mm", "3 mm"], "80")))
    assert made.state == "question" and made.question.startswith("I could not plan this on the places you clicked"), made
    assert "clicked at (20, 30, 3) mm" in made.question and "coordinate" not in made.question
