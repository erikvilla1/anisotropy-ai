"""Plies added to a layup and its material changed in a sentence that writes no layup (`part_stack`, ADR-0171 amendment 37)."""

from __future__ import annotations

import copy
import json

import pytest

from anisotropy_api import part_planner as pp
from anisotropy_api import part_stack

from part_check import checker, part_map
from test_part_damage_plan import SETUP
from test_damage_form import item
from test_part_planner import plan, step

STACK = [45, 45, 90, -45, 45, 0, 45, 90, -45, 0, 0, -45, 90, 45, 0, -45, 90, 45, 45]  # FAA TC-24/38 panel 2, as fea/tests/test_damaged_part.py
PLY = 0.007621 * 25.4
HELD = {"damage": {"wall": "W1", "at_mm": [100.0, 40.0, 0.0], "diameter_mm": 20.0, "depth": "through"}, "patch": {}, "repaired": True}
ADD = "Add two more 45 degree plies, one on each face"
SWAP = "change the material to AS4/8552"


def panel(angles=STACK, thickness=PLY, material="im7-8552", **more) -> dict:
    setup = copy.deepcopy(SETUP)
    setup["regions"] = [{"id": "R1", "walls": ["W1"], "zero_degrees": [1.0, 0.0, 0.0],
                         "plies": [{"material": material, "angle_degrees": float(a), "thickness_mm": thickness} for a in angles]}]
    return {**setup, **more}


def add(quote=ADD, layup="45 degree", total="two more", each="one on each face", place="each_face", **more):
    counts = [{"what": what, "text": text} for what, text in (("plies_added", total), ("plies_each_face", each)) if text]
    return step("add_plies", quote, walls=["W1"], layup=layup, quantities=counts, place=place, **more)


def swap(quote=SWAP, material="as4-8552", **more):
    return step("change_material", quote, walls=["W1"], material=material, **more)


def planned(sentence, *steps, setup=None, damaged=None, check=checker):
    offer = pp.read_offer(part_map("skin-panel-surface"), panel() if setup is None else setup, damaged)
    return pp.check_part_plan(plan(*steps), sentence, offer, check)


def form(sentence, plies="", words="", *items):
    """A change to the damaged part shown (`damage_form`): its plies as they then are, one by one, and each new value."""
    return step("change_damaged", sentence, walls=["W1"], changes=list(items), plies=plies.split(", ") if plies else [], plies_words=words)


def left(out, setup=None) -> dict:
    """The setup the plan's approval makes, as the server makes it again from the kept steps."""
    assert out.ok and out.question is None, (out.reasons, out.question)
    return pp.change_part_setup(panel() if setup is None else setup, pp.changes_of(json.loads(json.dumps(out.steps))))[0]


def angles(setup, n=0):
    return [p["angle_degrees"] for p in setup["regions"][n]["plies"]]


def test_one_sentence_adds_plies_changes_the_material_and_works_the_damage_again():
    sentence = f"{ADD}, and {SWAP}, 0.19 mm a ply. How much load does the damaged panel carry now?"
    out = planned(sentence, form(sentence, f"new 45, 1-{len(STACK)}, new 45", ADD, item("material", "as4-8552", SWAP), item("ply_thickness", "0.19 mm", "0.19 mm a ply")),
                  damaged=HELD)
    assert [s["tool"] for s in out.steps] == ["add_plies", "change_material", "check", "damage"], (out.reasons, out.question)
    after = left(out)
    assert angles(after) == [45, *STACK, 45]
    assert {(p["material"], p["thickness_mm"]) for p in after["regions"][0]["plies"]} == {("as4-8552", 0.19)}
    assert after["regions"][0]["id"] == "R1" and after["loads"] == SETUP["loads"] and after["supports"] == SETUP["supports"]
    assert "19 plies become 21, [45/45/45/90/" in out.steps[0]["line"] and "IM7 / 8552, 0.1936 mm as the other plies" in out.steps[0]["line"]
    assert "from IM7 / 8552 to AS4 / 8552" in out.steps[1]["line"] and "they were 0.1936 mm" in out.steps[1]["line"]
    assert "None of the old material's values is kept" in out.steps[1]["line"]


def deep(plies, side="side_a", wall="W1") -> dict:
    return {**HELD, "damage": {**HELD["damage"], "wall": wall, "depth": {"plies": plies, "from": side}}}


@pytest.mark.parametrize("plies, side, words, listed, says", [
    (4, "side_a", ADD, "new 45, 1-16, new 45", "The damage stays 4 plies deep from side A: it now takes in the added ply and 3 of the old ones. Say its depth if that is not so"),
    (4, "side_b", ADD, "new 45, 1-16, new 45", "from side B: it now takes in the added ply and 3 of the old ones"),
    (1, "side_a", ADD, "new 45, 1-16, new 45", "The damage stays 1 ply deep from side A: it now takes in the added ply and none of the old ones"),
    (4, "side_a", "Add two more 45 degree plies on side A", "new 45, new 45, 1-16", "takes in the 2 added plies there and 2 of the old ones"),
    (1, "side_a", "Add two more 45 degree plies on side A", "new 45, new 45, 1-16", "takes in 1 of the 2 added plies there and none of the old ones"),
    (4, "side_a", "Add two more 45 degree plies on side B", "1-16, new 45, new 45", None),
    (4, "side_a", "Add two more 45 degree plies in the middle", "1-8, new 45, new 45, 9-16", None),
    (9, "side_b", "Add two more 45 degree plies in the middle", "1-8, new 45, new 45, 9-16", "from side B: it now takes in 1 of the 2 added plies there and 8 of the old ones"),
])
def test_plies_added_inside_the_damages_depth_are_said_before_the_plan_is_approved(plies, side, words, listed, says):
    """Damage counted in plies keeps its count, so plies added at its side change which plies it means (ADR-0237 amendment 8)."""
    out = planned(words, form(words, listed, words), setup=panel(STACK[:16]), damaged=deep(plies, side))
    assert out.ok and out.question is None, (out.reasons, out.question)
    assert (says in out.steps[0]["line"]) if says else ("damage" not in out.steps[0]["line"])


def test_damage_through_the_wall_on_another_wall_or_said_anew_is_not_said_to_take_in_the_added_plies():
    listed = f"new 45, 1-{len(STACK)}, new 45"
    assert "damage" not in planned(ADD, form(ADD, listed, ADD), damaged=HELD).steps[0]["line"]
    ask = "How much load does the damaged panel carry now?"
    kept = planned(f"{ADD}. {ask}", form(ADD, listed, ADD), damaged=deep(4))
    assert "it now takes in the added ply and 3 of the old ones" in kept.steps[0]["line"]
    assert kept.steps[-1]["damage"]["damage"]["depth"] == {"plies": 4, "from": "side_a"}
    anew = "How much load does the panel carry with the damage 5 plies deep?"
    said = planned(f"{ADD}. {anew}", form(ADD, listed, ADD, item("damage_depth", "5 plies", "5 plies deep")), damaged=deep(4))
    assert "takes in" not in said.steps[0]["line"] and said.steps[-1]["damage"]["damage"]["depth"]["plies"] == 5
    change = {"action": "add_plies", "walls": ["W1"], "angles": [45.0], "place": "side_a"}
    assert part_stack.damage_words(change, panel(), deep(4, wall="W2")) == ""


def test_the_order_of_the_two_changes_does_not_change_the_layup_they_leave():
    sentence = f"{ADD}, and {SWAP}, 0.19 mm a ply"
    new = swap(value="0.19", unit="mm")
    assert left(planned(sentence, add(), new))["regions"] == left(planned(sentence, new, add()))["regions"]


@pytest.mark.parametrize("sentence, given, expected", [
    ("Add a 45 ply on each face", {"layup": "45", "total": "", "each": "a 45 ply on each face"}, [45, 0, 90, 45]),
    ("Add two 45 degree plies to each face", {"total": "", "each": "two 45 degree plies to each face"}, [45, 45, 0, 90, 45, 45]),
    ("Add two 45 degree plies to each face", {"total": "two", "each": ""}, [45, 45, 0, 90, 45, 45]),
    ("Add two more 45 degree plies, one on each face", {"each": ""}, [45, 0, 90, 45]),
    ("Add two 45 degree plies in total, on both faces", {"total": "two", "each": ""}, [45, 0, 90, 45]),
    ("Put [45/-45] on each face as extra plies", {"layup": "[45/-45]", "total": "", "each": ""}, [45, -45, 0, 90, -45, 45]),
    ("Add a ±45 pair to each side", {"layup": "±45", "total": "", "each": ""}, [45, -45, 0, 90, -45, 45]),
    ("Add another pair of 45 degree plies, one on each face", {"total": "another pair"}, [45, 0, 90, 45]),
    ("Add three -45 degree plies on side B", {"layup": "-45 degree", "total": "three", "each": "", "place": "side_b"}, [0, 90, -45, -45, -45]),
    ("Add one 90° ply on the top face", {"layup": "90°", "total": "one", "each": "", "place": "side_a"}, [90, 0, 90]),
    ("Add 2 30 degree plies on the bottom", {"layup": "30 degree", "total": "2", "each": "", "place": "side_b"}, [0, 90, 30, 30]),
    ("Add two 0 degree plies in the middle", {"layup": "0 degree", "each": "", "total": "two", "place": "middle"}, [0, 0, 0, 90]),
])
def test_where_and_how_many_plies_are_read_as_the_sentence_says_them(sentence, given, expected):
    setup = panel([0, 90])
    assert angles(left(planned(sentence, add(sentence, **given), setup=setup), setup)) == expected


@pytest.mark.parametrize("sentence, given, asked", [
    ("Add two more 45 degree plies", {"each": "", "place": ""}, "where they go"),
    ("Add two more 45 degree plies", {"each": "", "place": "each_face"}, "where they go"),  # a place the sentence does not say is asked
    ("Add 45 degree plies on each face", {"total": "", "each": ""}, "how many 45 degree plies"),
    ("Add two 45 degree plies on both faces", {"total": "two", "each": ""}, "1 on each face (2 in all) or 2 on each face (4 in all)"),
    ("Add three 45 degree plies on both faces", {"total": "three", "each": ""}, "cannot be shared evenly"),
])
def test_what_the_sentence_leaves_open_of_the_added_plies_is_asked(sentence, given, asked):
    out = planned(sentence, add(sentence, **given))
    assert out.question is not None and asked in out.question and not out.steps, (out.reasons, out.question)


@pytest.mark.parametrize("sentence, given, why", [
    (ADD, {"layup": "30 degree"}, "not written in the sentence"),
    (ADD, {"place": "side_a"}, "one face and the other"),
    ("Add three 45 degree plies, one on each face", {"total": "three"}, "the sentence adds 3 plies, and 1 at each place makes 2"),
    ("Add a 45 degree ply in the middle", {"total": "", "each": "", "place": "middle"}, None),
])
def test_a_step_that_does_not_say_what_the_sentence_says_is_refused(sentence, given, why):
    out = planned(sentence, add(sentence, **given))
    if why is None:  # nineteen plies: the middle is inside the tenth
        assert out.question is not None or any("inside its ply 10 of 19" in r for r in out.reasons)
    else:
        assert not out.ok and any(why in r for r in out.reasons), out.reasons


def test_added_plies_of_a_material_or_a_thickness_of_their_own():
    sentence = "Add a 0 degree ply of IM7/BT250E-6 on side A"
    setup = panel([0, 90])
    given = {"layup": "0 degree", "total": "a 0 degree ply", "each": "", "place": "side_a", "material": "im7-bt250e-6"}
    first = left(planned(sentence, add(sentence, **given), setup=setup), setup)["regions"][0]["plies"][0]
    assert first == {"material": "im7-bt250e-6", "angle_degrees": 0.0, "thickness_mm": 0.14732}
    sentence = "Add a 0 degree ply on side A, 0.1 mm thick"
    given = {"layup": "0 degree", "total": "a 0 degree ply", "each": "", "place": "side_a", "value": "0.1", "unit": "mm"}
    assert left(planned(sentence, add(sentence, **given), setup=setup), setup)["regions"][0]["plies"][0]["thickness_mm"] == 0.1


def test_a_material_with_no_ply_thickness_is_asked_for_it_and_the_old_one_is_kept_only_when_said():
    out = planned(f"{ADD}, and {SWAP}", add(), swap())
    assert out.question == ("The library gives no ply thickness for AS4 / 8552. How thick is one ply of it, with its unit, or should the plies keep "
                            "the \"same ply thickness\", 0.1936 mm?")
    sentence = f"{ADD}, and {SWAP}. Same ply thickness."
    assert {p["thickness_mm"] for p in left(planned(sentence, add(), swap()))["regions"][0]["plies"]} == {PLY}


@pytest.mark.parametrize("words", ["keep the adhesive thickness the same", "not the same ply thickness", "keep the total thickness", "the same patch, 2 mm thick"])
def test_words_about_another_thickness_keep_no_ply_thickness(words):
    assert not part_stack.keeps_thickness(f"{SWAP}, {words}")


@pytest.mark.parametrize("answer, kept", [("keep it", True), ("Same.", True), ("yes, keep them as they are", True), ("0.19 mm", False), ("not the same", False)])
def test_a_short_answer_to_the_question_is_read_as_one(answer, kept):
    token = pp.planner._CHANGE.set(answer)
    try:
        assert part_stack.keeps_thickness(f"{SWAP}. {answer}") is kept
    finally:
        pp.planner._CHANGE.reset(token)


def test_a_material_with_a_ply_of_its_own_says_the_thickness_changed():
    sentence = "Swap the material for IM7/BT250E-6"
    out = planned(sentence, swap(sentence, material="im7-bt250e-6"))
    assert {p["thickness_mm"] for p in left(out)["regions"][0]["plies"]} == {0.14732}
    assert "plies of 0.14732 mm (the library's ply); they were 0.1936 mm" in out.steps[0]["line"]


def test_a_stated_ply_thickness_the_step_leaves_out_stops_the_plan():
    sentence = "Change the material to IM7/BT250E-6, 0.2 mm plies"
    out = planned(sentence, swap(sentence, material="im7-bt250e-6"))
    assert any("the sentence gives plies 0.2 mm thick" in r for r in out.reasons), (out.reasons, out.question)


OLD = {"id": "M1", "name": "house tape", "E1_MPa": 150000.0, "E2_MPa": 9000.0, "G12_MPa": 5000.0, "nu12": 0.3,
       "strengths_MPa": {"F1t": 9999.0, "F1c": 9999.0, "F2t": 999.0, "F2c": 999.0, "F6": 999.0}}


def test_nothing_typed_for_the_old_material_stays_with_the_new_one():
    setup = panel(material="M1", materials=[OLD], criterion="tsai_wu", f12_star=-0.5, fracture_energies=[{"material": "M1", "ft": 1.0}])
    sentence = f"{SWAP}, 0.19 mm a ply"
    out = planned(sentence, swap(value="0.19", unit="mm"), setup=setup, check=lambda *a: {"state": "ready", "problems": []})
    after = left(out, setup)
    assert not {"materials", "f12_star", "fracture_energies"} & set(after) and "9999" not in json.dumps(after)
    assert "f12* was given for the old material" in out.steps[0]["line"] and "fracture energies" in out.steps[0]["line"]


def test_a_run_after_the_swap_asks_for_the_interaction_term_again():
    setup = panel(criterion="tsai_wu", f12_star=-0.5)
    out = planned(f"{SWAP}, 0.19 mm a ply and solve", swap(value="0.19", unit="mm"), step("solve", "solve"), setup=setup)
    assert "f12" in " ".join([out.question or "", *out.reasons])


def test_a_whole_layup_of_a_new_material_drops_the_interaction_term_too_and_one_given_again_stays():
    layup = {"action": "layup", "material": "as4-8552", "thickness_mm": 0.19, "angles": [0.0], "regions": [{"walls": ["W1"], "zero_degrees": [1, 0, 0]}]}
    setup = panel(criterion="tsai_wu", f12_star=-0.5)
    assert "f12_star" not in pp.change_part_setup(setup, [layup])[0]
    again = {"action": "criterion", "criterion": "tsai_wu", "f12_star": -0.3}
    for order in ([again, layup], [layup, again]):
        assert pp.change_part_setup(setup, order)[0]["f12_star"] == -0.3
    assert pp.change_part_setup(setup, [{**layup, "material": "im7-8552"}])[0]["f12_star"] == -0.5  # the same material keeps it


def test_a_new_material_stated_by_its_constants_brings_only_its_own():
    setup = panel(material="M1", materials=[OLD])
    sentence = "Change the material to E1 = 120 GPa, E2 = 8 GPa, G12 = 4 GPa, nu12 = 0.31, 0.2 mm plies"
    values = [{"what": w, "text": t} for w, t in (("E1", "E1 = 120 GPa"), ("E2", "E2 = 8 GPa"), ("G12", "G12 = 4 GPa"), ("nu12", "nu12 = 0.31"))]
    out = planned(sentence, step("material", sentence, quantities=values), swap(sentence, material="stated", value="0.2", unit="mm"), setup=setup)
    after = left(out, setup)
    assert len(after["materials"]) == 1 and "9999" not in json.dumps(after) and after["materials"][0].get("strengths_MPa") is None


def test_a_wall_with_no_layup_a_layup_of_two_materials_and_the_same_material_are_refused():
    assert any("no layup yet" in r for r in planned(ADD, add(), setup={**panel(), "regions": []}).reasons)
    mixed = panel([0, 90])
    mixed["regions"][0]["plies"][1]["material"] = "im7-bt250e-6"
    assert any("more than one material" in r for r in planned(ADD, add(), setup=mixed).reasons)
    assert any("more than one material" in r for r in planned(f"{SWAP}, 0.19 mm a ply", swap(value="0.19", unit="mm"), setup=mixed).reasons)
    same = "Change the material to IM7/8552, same ply thickness"
    assert any("of that material already" in r for r in planned(same, swap(same, material="im7-8552")).reasons)


def test_a_change_on_one_wall_of_a_shared_layup_leaves_the_others_as_they_were():
    setup = {"regions": [{"id": "R1", "walls": ["W1", "W2"], "zero_degrees": [1, 0, 0],
                          "plies": [{"material": "im7-8552", "angle_degrees": 0.0, "thickness_mm": 0.18}]}]}
    change = {"action": "add_plies", "walls": ["W2"], "angles": [45.0], "place": "each_face", "material": None, "thickness_mm": None}
    new, effects = pp.change_part_setup(setup, [change])
    assert [(r["id"], r["walls"], [p["angle_degrees"] for p in r["plies"]]) for r in new["regions"]] == [("R1", ["W1"], [0.0]), ("R2", ["W2"], [45.0, 0.0, 45.0])]
    assert effects[0]["made"] == ["R2"] and setup["regions"][0]["walls"] == ["W1", "W2"]


def test_a_strength_basis_and_the_strengths_a_material_lacks_are_held_to_as_for_a_layup():
    out = planned("Change the material to AS4 PW/8552S and solve for the lowest strength ratio",
                  swap("Change the material to AS4 PW/8552S", material="as4-8552s-pw"), step("solve", "solve for the lowest strength ratio"))
    assert out.question is not None and "F6" in out.question or any("woven" in r or "weave" in r for r in out.reasons), (out.reasons, out.question)


def test_the_view_shows_the_layup_so_the_model_needs_to_copy_none():
    region = pp._setup_view(panel())["regions"][0]
    assert region["layup"] == "[" + "/".join(str(a) for a in STACK) + "]" and region["ply_mm"] == pytest.approx(PLY, abs=1e-6)
    assert part_stack.stack_words(panel([0, 90, 90, 0])["regions"][0]["plies"]) == "[0/90]s"
