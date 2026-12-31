"""A damaged part's step of the part's plan (ADR-0237, `part_damage_plan.py`): the sentence's words for where a wall is damaged, how wide
and how deep, and the sizes of the patch it states, read into what `POST /v1/part-damages` takes; what is asked back; what a follow-up
keeps of the run before; and what is refused. No model is called: each plan is what a model might answer, written here. The damage's own
reader (the fea package's) is stood in for, and `test_part_damages_api.py` runs it."""

from __future__ import annotations

import copy

import pytest

from anisotropy_api import part_damage_plan as dp
from anisotropy_api import part_planner as pp
from anisotropy_api.planner import changed_by

from part_check import checker, empty, part_map
from test_part_planner import plan, step

PANEL = "skin-panel-surface"  # 200 by 80 mm in the xy plane, facing +z, with a 10 mm hole H1 at (50, 40) and a 16 mm hole H2 at (150, 40)
SET = "This panel is IM7/8552 [45/-45/0/90]2s, clamped at x = 0 and pulled at the other end. "
SETUP = {**empty(),
         "regions": [{"id": "R1", "walls": ["W1"], "zero_degrees": [1, 0, 0],
                      "plies": [{"angle_degrees": a, "material": "im7-8552", "thickness_mm": 0.18288} for a in [45, -45, 0, 90] * 2 + [90, 0, -45, 45] * 2]}],
         "supports": [{"id": "S1", "on": [{"wall": "W1", "edge": "E4"}], "holds": "clamped"}],
         "loads": [{"id": "L1", "is": "edge force", "on": [{"wall": "W1", "edge": "E2"}], "force_N": [1, 0, 0]}]}
HELD = {"damage": {"wall": "W1", "at_mm": [100, 40, 0], "diameter_mm": 24, "depth": "through"}, "patch": {"steps": 12}, "repaired": True}


def said(**words) -> list[dict]:
    return [{"what": what, "text": text} for what, text in words.items()]


def planned(sentence: str, copied: dict, *more: dict, name: str = PANEL, setup: dict | None = None, damaged: dict | None = None, check=checker, **args):
    """The sentence's plan with one damage step that copies those words, on a panel already set up."""
    offer = pp.read_offer(part_map(name), SETUP if setup is None else setup, damaged)
    given = {"walls": ["W1"], "quantities": said(**copied), **args}
    return pp.check_part_plan(plan(step("damage", sentence, **given), *more, service="repair"), sentence, offer, check)


def request(out) -> dict:
    assert not out.reasons and out.question is None, (out.reasons, out.question)
    assert [s["tool"] for s in out.steps] == ["check", "damage"]
    return out.steps[-1]["damage"]


def test_a_whole_sentence_sets_the_part_up_finds_its_load_on_a_reference_load_and_works_the_damage():
    ask = SET + "There is a 1 in hole in the middle. How much can it still carry, and what step patch would you suggest?"
    offer = pp.read_offer(part_map(PANEL), empty())
    out = pp.check_part_plan(plan(
        step("layup", "This panel is IM7/8552 [45/-45/0/90]2s", walls=["all"], material="im7-8552", layup="[45/-45/0/90]2s"),
        step("hold", "clamped at x = 0", edges=["end-x-low"], holds="clamped"),
        step("force", "pulled at the other end", edges=["end-x-high"], direction="+x", unit="N"),
        step("damage", "There is a 1 in hole in the middle", walls=["W1"], quantities=said(damage="1 in", at="in the middle")),
        step("answer", "How much can it still carry", question="How much can it still carry?"),
        step("answer", "what step patch would you suggest", question="What step patch do you suggest?"), service="repair"), ask, offer, checker)
    assert not out.reasons and out.question is None, (out.reasons, out.question)
    assert [s["tool"] for s in out.steps] == ["layup", "hold", "force", "check", "damage"], "the loads and the patch are the run's own answer: no step asks them"
    assert "the factor on it is the load the part carries" in out.steps[2]["line"]
    last = out.steps[-1]
    assert last["damage"] == {"damage": {"wall": "W1", "at_mm": [100.0, 40.0, 0.0], "diameter_mm": 25.4, "depth": "through"}, "repaired": True}
    assert last["regions"] == ["W1"] and last["role"] == "Solver"
    assert last["line"].startswith("Damage in W1: 1 in (25.4 mm) across, right through the wall, centred at the middle of the wall (x = 100, y = 40, z = 0 mm). ")
    assert "The software suggests the number of steps, their length and the adhesive from the load at the damage and says why." in last["line"]
    assert last["line"].endswith("Not the repair's strength: the adhesive yields before it fails.")


@pytest.mark.parametrize(("sentence", "copied", "args", "at", "across"), [
    ("a 24 mm hole at x = 100 mm, y = 40 mm: what load does it still carry", {"damage": "24 mm", "at": "x = 100 mm, y = 40 mm"}, {}, [100, 40, 0], 24),
    ("a 24 mm hole at (100, 40, 0) mm: what load does it still carry", {"damage": "24 mm", "at": "(100, 40, 0) mm"}, {}, [100, 40, 0], 24),
    ("a 1 in hole at x = 4 in, y = 1.5 in: what load does it still carry", {"damage": "1 in", "at": "x = 4 in, y = 1.5 in"}, {}, [101.6, 38.1, 0], 25.4),
    ("a 20 mm hole 60 mm from the clamped end and 30 mm from the side at y = 0: what load does it still carry",
     {"damage": "20 mm", "at": "60 mm from the clamped end and 30 mm from the side at y = 0"}, {"edges": ["end-x-low", "end-y-low"]}, [60, 30, 0], 20),
    ("a 20 mm hole 60 mm from the loaded end: what load does it still carry", {"damage": "20 mm", "at": "60 mm from the loaded end"},
     {"edges": ["end-x-high"]}, [140, 40, 0], 20),
    ("the hole near the pulled end is damage: how much load can the panel still carry", {}, {"edges": ["hole-W1-H2"]}, [150, 40, 0], 16),
])
def test_where_the_damage_is_and_how_wide_are_read_from_the_words(sentence, copied, args, at, across):
    damage = request(planned(sentence, copied, **args))["damage"]
    assert damage["at_mm"] == pytest.approx(at) and damage["diameter_mm"] == pytest.approx(across) and damage["depth"] == "through"


def test_a_place_given_by_one_distance_says_it_is_taken_midway_across():
    out = planned("a 20 mm hole 60 mm from the loaded end: what load does it still carry", {"damage": "20 mm", "at": "60 mm from the loaded end"},
                  edges=["end-x-high"])
    assert "centred 60 mm from the end at x = 200 mm and midway across (x = 140, y = 40, z = 0 mm)" in out.steps[-1]["line"]


@pytest.mark.parametrize(("words", "copied", "depth", "line"), [
    ("right through the wall", {"depth": "right through the wall"}, "through", "right through the wall"),
    ("4 plies deep", {"depth": "4 plies deep"}, {"plies": 4, "from": "side_a"}, "4 plies deep from side A (facing +z), the software's choice"),
    ("four plies deep on side B", {"depth": "four plies deep"}, {"plies": 4, "from": "side_b"}, "4 plies deep from side B (facing -z), centred"),
    ("4 plies deep from the bottom", {}, {"plies": 4, "from": "side_b"}, "4 plies deep from side B (facing -z), centred"),
    ("1 mm deep from the top", {"depth": "1 mm deep"}, {"plies": 6, "from": "side_a"}, "1 mm deep, which reaches into 6 of the wall's 16 plies from side A"),
    ("0.05 in deep", {"depth": "0.05 in deep"}, {"plies": 7, "from": "side_a"}, "0.05 in (1.27 mm) deep, which reaches into 7 of the wall's 16 plies"),
    ("half the thickness deep", {"depth": "half the thickness deep"}, {"plies": 8, "from": "side_a"}, "half the thickness deep, which reaches into 8 of"),
    ("16 plies deep", {"depth": "16 plies deep"}, "through", "through all 16 plies"),
])
def test_how_deep_the_damage_goes_is_read_in_plies_from_its_side(words, copied, depth, line):
    out = planned(f"an impact damaged 24 mm at x = 100 mm, y = 40 mm, {words}: what load does it still carry",
                  {"damage": "24 mm", "at": "x = 100 mm, y = 40 mm", **copied}, side="side_b" if "side B" in words else None)
    assert request(out)["damage"]["depth"] == depth and line in out.steps[-1]["line"]


@pytest.mark.parametrize(("sentence", "copied", "asked"), [
    ("there is damage in the middle: what load does it still carry", {"at": "in the middle"}, ("how wide the damage is", "how deep it goes")),
    ("there is a 24 mm hole in it: what load does it still carry", {"damage": "24 mm"}, ("where its middle is",)),
    ("a dent 24 mm wide in the middle: what load does it still carry", {"damage": "24 mm wide", "at": "in the middle"}, ("how deep it goes",)),
    ("a 24 mm hole in the middle, not all the way through: what load does it still carry", {"damage": "24 mm", "at": "in the middle"}, ("how deep it goes",)),
])
def test_what_the_damage_lacks_is_asked_back_once_and_nothing_is_assumed(sentence, copied, asked):
    out = planned(sentence, copied)
    assert not out.reasons and out.question.startswith("To work the load the part still carries I need ")
    assert all(words in out.question for words in asked) and out.question.endswith("?")
    assert not [s for s in out.steps if s["tool"] == "damage"]


@pytest.mark.parametrize(("words", "copied", "patch", "line"), [
    ("a step patch of 8 steps, each 6 mm long", {"steps": "8 steps", "step_length": "6 mm long"}, {"steps": 8, "step_length_mm": 6}, "(8 steps, steps 6 mm long)"),
    ("a stepped patch 70 mm across", {"patch_width": "70 mm across"}, {"across_mm": 70}, "(70 mm across at its widest cut)"),
    ("a 2.75 in wide step patch", {"patch_width": "2.75 in wide"}, {"across_mm": 69.85}, "(2.75 in (69.85 mm) across at its widest cut)"),
    ("a step patch with 2 plies per step", {"plies_per_step": "2 plies per step"}, {"plies_per_step": 2}, "(2 plies a step)"),
    ("a step patch bonded with FM 73 film", {"adhesive_name": "FM 73 film"}, {"adhesive": {"name": "FM 73"}}, "(bonded with FM 73 film)"),
    ("a step patch with an adhesive of shear modulus 800 MPa and shear strength 35 MPa, 0.15 mm thick",
     {"shear_modulus": "shear modulus 800 MPa", "shear_strength": "shear strength 35 MPa", "adhesive_thickness": "0.15 mm thick"},
     {"adhesive": {"shear_modulus_MPa": 800, "shear_strength_MPa": 35, "thickness_mm": 0.15}}, "bonded with an adhesive (shear modulus 800 MPa"),
    ("a step patch with cover plies [45/-45] reaching 12 mm past it", {"cover_layup": "[45/-45]", "cover_overlap": "12 mm past it"},
     {"cover": {"angles_degrees": [45, -45], "overlap_mm": 12}}, "cover plies [45/-45] reaching 12 mm past the widest cut"),
    ("a step patch", {}, None, "and with a step patch."),
])
def test_the_patchs_stated_sizes_are_read_and_the_others_are_left_to_the_software(words, copied, patch, line):
    out = planned(f"a 24 mm hole in the middle: what does it still carry, and with {words}", {"damage": "24 mm", "at": "in the middle", **copied})
    assert request(out).get("patch") == patch and line in out.steps[-1]["line"], out.steps[-1]["line"]


def test_a_size_the_sentence_writes_is_read_even_when_the_step_leaves_it_out():
    out = planned("a 24 mm hole in the middle: what does it carry with a patch 60 mm across and 8 steps", {"damage": "24 mm", "at": "in the middle"})
    assert request(out)["patch"] == {"steps": 8, "across_mm": 60}


def test_no_patch_is_worked_when_the_sentence_wants_none():
    out = planned("a 24 mm hole in the middle: what load does it still carry without a patch", {"damage": "24 mm", "at": "in the middle"})
    assert request(out)["repaired"] is False and "with no patch" in out.steps[-1]["line"] and "suggests" not in out.steps[-1]["line"]


@pytest.mark.parametrize(("sentence", "copied", "damage", "patch"), [
    ("use 8 steps", {"steps": "8 steps"}, {}, {"steps": 8}),
    ("make the patch 60 mm across", {"patch_width": "60 mm across"}, {}, {"steps": 12, "across_mm": 60}),
    ("2 plies per step instead", {"plies_per_step": "2 plies per step"}, {}, {"plies_per_step": 2}),
    ("make the hole 30 mm", {"damage": "30 mm"}, {"diameter_mm": 30}, {"steps": 12}),
    ("move the damage to x = 90 mm, y = 40 mm", {"at": "x = 90 mm, y = 40 mm"}, {"at_mm": [90, 40, 0]}, {"steps": 12}),
    ("what if it goes only 4 plies deep", {"depth": "4 plies deep"}, {"depth": {"plies": 4, "from": "side_a"}}, None),
    ("cut the steps from side B", {}, {}, {"steps": 12, "cut_from": "side_b"}),
    ("use EA 9696 instead", {"adhesive_name": "EA 9696"}, {}, {"steps": 12, "adhesive": {"name": "EA 9696"}}),
    ("go back to your suggested patch", {}, {}, None),
])
def test_a_follow_up_changes_the_value_it_states_and_keeps_the_rest(sentence, copied, damage, patch):
    out = planned(sentence, copied, damaged=HELD, walls=None, side="side_b" if "side B" in sentence else None)
    made = request(out)
    assert made["damage"] == {**HELD["damage"], **damage} and made.get("patch") == patch


def test_of_a_patchs_width_and_its_steps_length_the_one_just_stated_stands():
    wide = {**HELD, "patch": {"steps": 8, "across_mm": 60}}
    assert request(planned("make the steps 5 mm long", {"step_length": "5 mm long"}, damaged=wide))["patch"] == {"steps": 8, "step_length_mm": 5}


@pytest.mark.parametrize(("sentence", "copied", "patch"), [
    ("use 6 steps instead of 8 steps", {"steps": "6 steps"}, {"steps": 6}),
    ("use 6 steps rather than the 12 steps you gave, and FM 73", {"steps": "6 steps", "adhesive_name": "FM 73"}, {"steps": 6, "adhesive": {"name": "FM 73"}}),
    ("change it from 12 steps to 8 steps", {"steps": "8 steps"}, {"steps": 8}),
    ("change it from 12 steps to 8", {"steps": "8"}, {"steps": 8}),
    ("make the steps 10 mm long, not 6 mm long", {"step_length": "10 mm long"}, {"steps": 12, "step_length_mm": 10.0}),
])
def test_a_value_said_to_be_replaced_is_not_a_second_one(sentence, copied, patch):
    assert request(planned(sentence, copied, damaged=HELD))["patch"] == patch


@pytest.mark.parametrize(("first", "change", "copied", "damage", "patch"), [
    ("8 steps, each 6 mm long", "use 6 steps", {"steps": "6 steps"}, {}, {"steps": 6, "step_length_mm": 6.0}),
    ("8 steps, each 6 mm long", "2 plies a step", {"plies_per_step": "2 plies a step"}, {}, {"plies_per_step": 2, "step_length_mm": 6.0}),
    ("8 steps, each 6 mm long", "make the patch 70 mm across", {"patch_width": "70 mm across"}, {}, {"steps": 8, "across_mm": 70.0}),
    ("8 steps in damage 4 plies deep", "it is 6 plies deep", {"depth": "6 plies deep"}, {"depth": {"plies": 6, "from": "side_a"}}, {"steps": 8}),
    ("8 steps in damage 4 plies deep", "it goes right through", {"steps": "8 steps"}, {"depth": "through"}, {"steps": 8}),
])
def test_what_a_change_of_the_waiting_plan_states_stands_for_the_words_it_was_planned_from(first, change, copied, damage, patch):
    """A stage's plan made again reads its own words and then the change (`planner.changed_by`): both hold a number of steps."""
    with changed_by(change):
        read = request(planned(f"{first}. {change}.", copied, damaged=HELD))
    assert read["patch"] == patch and read["damage"] == {**HELD["damage"], **damage}


def test_a_copy_of_the_value_a_change_replaced_is_refused():
    with changed_by("use 6 steps"):
        out = planned("8 steps, each 6 mm long. use 6 steps.", {"steps": "8 steps"}, damaged=HELD)
    assert any("gives how many steps" in r or "6, not 8" in r for r in out.reasons), out.reasons


@pytest.mark.parametrize(("sentence", "copied", "args", "why"), [
    ("a 24 mm hole in the middle: what does it still carry", {"damage": "25 mm", "at": "in the middle"}, {}, "not words of the sentence"),
    ("pulled by 24 mm of movement; it is hurt in the middle: what does it still carry", {"damage": "24 mm", "at": "in the middle"}, {},
     "nothing beside 24 mm in the sentence says it is how wide the damage is"),
    ("a 24 mm hole in the middle, 8 steps: what does it still carry", {"damage": "24 mm", "at": "in the middle", "plies_per_step": "8"}, {},
     "is the plies a step"),
    ("a 24 mm hole in the middle: what does it still carry with a patch 60 mm across", {"damage": "24 mm", "at": "in the middle", "patch_width": "24 mm"}, {},
     "the sentence gives how wide the patch is as 60 mm, not 24 mm"),
    ("a 24 mm hole in the middle: what does it still carry", {"damage": "24 mm", "at": "in the middle"}, {"side": "side_b"},
     "the sentence does not say which side the damage is on"),
    ("a 24 mm hole 60 mm from the end: what does it still carry", {"damage": "24 mm", "at": "60 mm from the end"}, {},
     "names, in the same order, the end or the edge each one is measured from"),
])
def test_a_value_the_sentence_does_not_say_is_refused(sentence, copied, args, why):
    out = planned(sentence, copied, **args)
    assert any(why in reason for reason in out.reasons), out.reasons


def test_what_the_damages_own_reader_refuses_is_said_in_its_words_and_not_planned_again():
    def refuses(part, setup, damaged=None):
        return checker(part, setup) if damaged is None else {**checker(part, setup), "damaged": {"state": "refused", "problem": "W1 is curved, and damage is worked on a flat wall only for now"}}

    out = planned("a 24 mm hole in the middle: what does it still carry", {"damage": "24 mm", "at": "in the middle"}, check=refuses)
    assert out.final and out.said == "W1 is curved, and damage is worked on a flat wall only for now." and not out.steps


def test_the_reader_is_given_the_setup_the_plan_leaves_and_what_the_page_will_send():
    given = []

    def seen(part, setup, damaged=None):
        given.append((setup, damaged))
        return checker(part, setup, damaged)

    out = planned("a 24 mm hole in the middle: what does it still carry", {"damage": "24 mm", "at": "in the middle"}, check=seen)
    assert given[-1] == (SETUP, request(out))


def test_a_setup_not_ready_is_asked_back_in_the_checks_words():
    out = planned("a 24 mm hole in the middle: what does it still carry", {"damage": "24 mm", "at": "in the middle"}, setup={**SETUP, "loads": []})
    assert out.question.startswith("The setup is not ready to work the damaged part: ") and out.question.endswith("What should be added first?")


def test_one_run_a_plan_and_no_answer_of_another_result():
    ask = "a 24 mm hole in the middle: what does it still carry; solve it; how far does the end move"
    copied = {"damage": "24 mm", "at": "in the middle"}
    assert any("in one run" in reason for reason in planned(ask, copied, step("solve", "solve it")).reasons)
    assert any("another result is read from a solve of its own" in reason
               for reason in planned(ask, copied, step("answer", "how far does the end move", question="How far does the end move?")).reasons)


def test_a_library_material_that_lacks_strengths_is_asked_for_them():
    partial = next(m for m in pp.ply_materials() if pp.library_partial(m) is not None and pp.ply_materials()[m]["ply_mm"])
    name = pp.ply_materials()[partial]["name"]
    ask = f"Lay it up with {name} [0/90]2s. A 24 mm hole in the middle: what does it still carry with a step patch"
    offer = pp.read_offer(part_map(PANEL), SETUP)
    out = pp.check_part_plan(plan(step("layup", f"Lay it up with {name} [0/90]2s", walls=["all"], material=partial, layup="[0/90]2s"),
                                  step("damage", "A 24 mm hole in the middle", walls=["W1"], quantities=said(damage="24 mm", at="in the middle")),
                                  service="repair"), ask, offer, checker)
    assert not out.reasons and "strength" in out.question


def test_the_view_shows_the_damaged_part_the_page_holds_and_one_that_is_not_a_run_is_refused():
    offer = pp.read_offer(part_map(PANEL), SETUP, HELD)
    assert pp.part_view("use 8 steps", offer)["damaged"] == HELD
    assert "damaged" not in pp.part_view("use 8 steps", pp.read_offer(part_map(PANEL), SETUP))
    for wrong in ({}, {"damage": {}}, {**HELD, "damage": {**HELD["damage"], "at_mm": [1, 2]}}, {**HELD, "patch": 3}, "x"):
        with pytest.raises(dp.DamagedHeldRefused):
            pp.read_offer(part_map(PANEL), SETUP, wrong)


@pytest.mark.parametrize(("sentence", "sizes"), [
    ("use 2 steps", "2 steps"), ("make it 3 steps, each 10 mm", "3 steps, each 10 mm"), ("what if we try 6 steps instead of 8?", "6 steps"),
    ("make the patch 10.7 in across", "patch 10.7 in across"), ("a 2-step patch please", "2-step"), ("two plies a step", "two plies a step"),
])
def test_a_size_of_the_patch_said_alone_beside_a_damaged_part_is_planned_and_not_asked_back(sentence, sizes):
    asks = plan(service=None, question="Steps of what: load steps in the analysis, or something else on the part?")
    beside = pp.read_offer(part_map(PANEL), SETUP, HELD)
    out = pp.check_part_plan(asks, sentence, beside, checker)
    assert out.question is None and f'the sentence says only "{sizes}", a size of the step patch' in out.reasons[0]
    assert out.asking == f"Should the step patch of the damaged part have {sizes}?", "asked in the end, should the model ask twice"
    alone = pp.check_part_plan(asks, sentence, pp.read_offer(part_map(PANEL), SETUP), checker)
    assert alone.question and not alone.reasons, "with no damaged part on the page the question stands"


@pytest.mark.parametrize("sentence", [
    "solve it in 2 load steps", "use 2 steps for the other hole", "why does the patch have 8 steps?", "use 2 steps and 5 mm", "make it 30 mm", "use thicker plies",
])
def test_a_question_back_stands_where_the_words_say_more_than_a_size_of_the_patch(sentence):
    out = pp.check_part_plan(plan(service=None, question="What should it be changed to?"), sentence, pp.read_offer(part_map(PANEL), SETUP, HELD), checker)
    assert out.question == "What should it be changed to?" and not out.reasons


# HELD is a damage 24 mm across at (100, 40) on a panel with drawn holes of 10 and 16 mm (ADR-0237 amendment 9)
@pytest.mark.parametrize("sentence", [
    "the hole is 30 mm across now", "make the hole 1.25 in", "Change the hole to 30 mm and add two more 45 degree plies, one on each face",
    "move the hole 5 mm to the left", "the hole should be 30 mm wide, not 16 mm", "The hole's diameter is now 30 mm. Work the panel and its patch again.",
])
def test_the_hole_of_a_part_with_a_damage_and_drawn_holes_is_asked_which_never_guessed(sentence):
    offer = pp.read_offer(part_map(PANEL), SETUP, HELD)
    asked = "Which hole is it: the damage, 24 mm across, or a hole drawn in the part (10 mm and 16 mm across)?"
    known = dp.stages_known(sentence, offer)
    assert (known.state, known.question, known.stages) == ("question", asked, [])
    assert dp.stages_known(f"{sentence.rstrip('.')}. the damage", offer) is None, "answered, the sentence is listed as any other"
    assert dp.stages_known(sentence, offer, answered=True) is None, "never asked twice"
    assert dp.which_hole(sentence, pp.read_offer(part_map(PANEL), SETUP)) is None, "no damage is held: the only holes are drawn ones"


@pytest.mark.parametrize("sentence", [
    "the hole is 30 mm across now, not 24 mm", "open the 24 mm hole up to 30 mm", "the damage is 30 mm across now", "make the damaged hole 30 mm",
    "hole H1 is 12 mm", "the left hole is 12 mm across", "there is a 30 mm hole in the middle now", "how much load does it carry with the hole?",
    "Make the patch 60 mm across", "add two more 45 degree plies, one on each face", "what is the stress at the edge of the hole?",
])
def test_words_that_tell_the_damage_from_a_drawn_hole_are_not_asked_about(sentence):
    assert dp.which_hole(sentence, pp.read_offer(part_map(PANEL), SETUP, HELD)) is None


def test_a_damage_that_is_the_parts_only_hole_is_the_hole():
    at_h2 = {**HELD, "damage": {**HELD["damage"], "at_mm": [150, 40, 0], "diameter_mm": 16}}
    offer = pp.read_offer(part_map(PANEL), SETUP, at_h2)
    assert "a hole drawn in the part (10 mm across)" in dp.which_hole("the hole is 30 mm now", offer), "the hole that is the damage is not listed as another"
    offer.walls["W1"].holes[:] = [hole for hole in offer.walls["W1"].holes if hole.id == "H2"]
    assert dp.which_hole("the hole is 30 mm now", offer) is None


@pytest.mark.parametrize(("sentence", "copied", "args", "damage"), [
    ("the damage is 30 mm across now", {"damage": "30 mm across"}, {}, {"diameter_mm": 30}),
    ("The hole is 1.25 in across now, not 24 mm.", {"damage": "1.25 in across"}, {}, {"diameter_mm": 31.75}),
    ("it only went 4 plies deep after all", {"depth": "4 plies deep"}, {}, {"depth": {"plies": 4, "from": "side_a"}}),
    ("the damage is at x = 110 mm, y = 40 mm, not where I said", {"at": "x = 110 mm, y = 40 mm"}, {}, {"at_mm": [110, 40, 0]}),
])
def test_a_new_size_depth_or_place_of_the_damage_keeps_the_rest_of_it_and_the_patch(sentence, copied, args, damage):
    held = {**HELD, "patch": {"adhesive": {"name": "FM 73", "shear_modulus_MPa": 800.0, "shear_strength_MPa": 40.0}}}  # its steps are suggested anew where the depth changes
    made = request(planned(sentence, copied, damaged=held, **args))
    assert made == {**held, "damage": {**HELD["damage"], **damage}}
    kept = request(planned("the damage is 30 mm across now", {"damage": "30 mm across"}, damaged=HELD))
    assert kept["patch"] == HELD["patch"]


def test_the_hole_the_page_holds_is_no_deeper_for_being_called_a_hole_and_a_new_hole_goes_right_through():
    held = {**HELD, "damage": {**HELD["damage"], "depth": {"plies": 4, "from": "side_a"}}, "patch": {}}
    same = request(planned("The hole is 30 mm across now, not 24 mm.", {"damage": "30 mm across"}, damaged=held))["damage"]
    assert (same["diameter_mm"], same["depth"]) == (30, {"plies": 4, "from": "side_a"})
    assert request(planned("the hole is 30 mm across and goes right through now", {"damage": "30 mm across"}, damaged=held))["damage"]["depth"] == "through"
    assert request(planned("there is a 30 mm hole now", {"damage": "30 mm"}, damaged=held))["damage"]["depth"] == "through"


@pytest.mark.parametrize(("sentence", "copied", "args", "at", "words"), [
    ("Shift the damage 20 mm towards the loaded end", "20 mm towards the loaded end", {"edges": ["end-x-high"]}, [120, 40, 0], "moved 20 mm towards"),
    ("Shift the damage 20 mm towards the loaded end", None, {"edges": ["end-x-high"]}, [120, 40, 0], "moved 20 mm towards"),
    ("the damage is actually 15 mm closer to the clamped end", "15 mm closer to the clamped end", {"edges": ["end-x-low"]}, [85, 40, 0], "towards"),
    ("the damage is 1 in further from the clamped end than I said", "1 in further from the clamped end", {"edges": ["end-x-low"]}, [125.4, 40, 0], "away from"),
    ("move the damage 10 mm away from the side at y = 0", "10 mm away from the side at y = 0", {"edges": ["end-y-low"]}, [100, 50, 0], "away from"),
    ("move the damage 10 mm in -x", "10 mm in -x", {}, [90, 40, 0], "along -x"),
    ("the damage is 60 mm away from the loaded end", "60 mm away from the loaded end", {"edges": ["end-x-high"]}, [140, 40, 0], "60 mm from"),
    ("move the damage to 60 mm away from the loaded end", "60 mm away from the loaded end", {"edges": ["end-x-high"]}, [140, 40, 0], "60 mm from"),
])
def test_the_damage_held_is_moved_from_where_it_is_and_a_distance_from_an_end_is_still_one(sentence, copied, args, at, words):
    out = planned(sentence, {} if copied is None else {"at": copied}, damaged=HELD, **args)
    assert request(out) == {**HELD, "damage": {**HELD["damage"], "at_mm": pytest.approx(at)}} and words in out.steps[-1]["line"]


@pytest.mark.parametrize(("sentence", "copied", "args"), [
    ("Shift the damage 20 mm towards the loaded end", {"at": "20 mm towards the loaded end"}, {}),
    ("Shift the damage 20 mm towards the loaded end", {}, {}),
    ("move the damage 20 mm to the left", {}, {}),
    ("the damage sits nearer the free edge than I said, work it there", {}, {}),
    ("the damage is in the wrong place", {}, {}),
    ("move the damage 20 mm towards the loaded end and 5 mm towards the side at y = 0", {}, {"edges": ["end-x-high"]}),
])
def test_a_damage_said_to_have_moved_is_never_worked_again_where_it_was(sentence, copied, args):
    out = planned(sentence, copied, damaged=HELD, **args)
    assert out.question is not None and "where its middle is" in out.question and not out.reasons, (out.question, out.reasons)


@pytest.mark.parametrize("sentence", ["move the load 20 mm towards the tip and work the damage again", "the damage is 30 mm wide, shift the patch 5 mm over"])
def test_another_thing_moved_leaves_the_damage_where_it_is_and_its_distance_is_never_left_out_in_silence(sentence):
    out = planned(sentence, {"damage": "30 mm wide"} if "30" in sentence else {}, damaged=HELD)
    assert "(x = 100, y = 40, z = 0 mm)" in out.steps[-1]["line"] or "x = 100, y = 40, z = 0 mm" in out.steps[-1]["line"]
    assert out.question == f"The words give {'5' if '30' in sentence else '20'} mm, and nothing in the plan uses it: what is it?"
    assert request(planned("work the damaged panel again", {}, damaged=HELD))["damage"]["at_mm"] == [100, 40, 0]


@pytest.mark.parametrize(("sentence", "what", "damage"), [
    ("the damage is 2 5/16 in wide now", {"damage": "2.3125 in wide"}, {"diameter_mm": 58.7375}),
    ("the damage is 1/2 in wide now", {"damage": "0.5 in wide"}, {"diameter_mm": 12.7}),
    ("the damage is 1-1/2 in wide now", {"damage": "1.5 in wide"}, {"diameter_mm": 38.1}),
    ("the damage is 900 mil wide now", {"damage": "0.9 in wide"}, {"diameter_mm": 22.86}),
])
def test_a_size_in_a_fraction_of_an_inch_or_in_mil_is_read_whole_from_the_engineers_own_words(sentence, what, damage):
    from anisotropy_api.assistant import ClaudeAssistant
    from test_planner import Scripted
    offer = pp.read_offer(part_map(PANEL), SETUP, HELD)
    shown = pp.mils_in_inches(pp.decimal_points(sentence))
    answer = plan(step("damage", shown, walls=["W1"], quantities=said(**what)), service="repair")
    model = Scripted(answer)
    made = pp.make_part_plan(ClaudeAssistant("claude-opus-5-5", client=model), sentence, offer, checker, [], ["repair"])
    assert made.state == "proposed", made.reason
    assert made.steps[-1]["damage"] == {**HELD, "damage": {**HELD["damage"], **damage}}


@pytest.mark.parametrize(("sentence", "material", "thickness"), [
    ("Restack the wall as [0/60/-60]s with 0 degrees along x, material as before, and work the damage.", None, 0.18288),
    ("Make the layup [0/60/-60]s with 0 degrees along x, keep the same material, and work the damage.", "im7-8552", 0.18288),
    ("Change to [0/60/-60]s with 0 degrees along x, same prepreg but 5 mil plies, and work the damage.", "im7-8552", 0.127),
])
def test_a_new_layup_that_keeps_the_material_takes_the_walls_own_and_its_own_ply(sentence, material, thickness):
    said_as = pp.mils_in_inches(sentence)
    offer = pp.read_offer(part_map(PANEL), SETUP, HELD)
    lay = step("layup", said_as.split(", and")[0], walls=["W1"], material=material, layup="[0/60/-60]s", zero_degrees="x", value="0.005" if "mil" in sentence else None,
               unit="in" if "mil" in sentence else None)
    out = pp.check_part_plan(plan(lay, step("damage", "work the damage", walls=["W1"]), service="repair"), said_as, offer, checker)
    assert not out.reasons, out.reasons
    change = out.steps[0]["change"]
    assert (change["material"], change["thickness_mm"], change["angles"]) == ("im7-8552", thickness, [0, 60, -60, -60, 60, 0])
    if thickness == 0.18288:
        assert "0.18288 mm (the plies' own, kept)" in out.steps[0]["line"]


def test_a_material_kept_by_words_is_none_where_the_wall_has_two_or_the_sentence_names_one_or_keeps_none():
    offer = pp.read_offer(part_map(PANEL), copy.deepcopy(SETUP), HELD)
    assert pp.material_held(["W1"], "same material as now", offer) is not None
    assert pp.material_held(["W1"], "make it [0/90]s", offer) is None and pp.material_held(["W1"], "same material but AS4/8552", offer) is None
    offer.setup["regions"][0]["plies"][3]["material"] = "as4-8552"
    assert pp.material_held(["W1"], "same material as now", offer) is None


def test_a_length_in_mil_is_placed_by_a_step_that_holds_it_in_inches():
    from anisotropy_api import account
    assert account.not_placed("Use 8 mil plies", ["0.008 in plies"]) == [] == account.not_placed("Use 8 mil plies", ["8 mil plies"])
    assert account.not_placed("Use 8 mil plies", ["plies"]) == ["0.008 in"]


# ------------------------------------------------------------------- what the check of unseen messages found (ADR-0237 amendment 9)

DEEP = {**HELD, "damage": {**HELD["damage"], "depth": {"plies": 4, "from": "side_b"}}, "patch": {}}


@pytest.mark.parametrize(("words", "depth"), [  # the wall has 16 plies of 0.18288 mm
    ("the damage goes through all but the last 5 plies", {"plies": 11, "from": "side_b"}),
    ("the hole goes through everything except five plies", {"plies": 11, "from": "side_b"}),
    ("only 5 plies are left under the damage", {"plies": 11, "from": "side_b"}),
    ("5 of the 16 plies are still good", {"plies": 11, "from": "side_b"}),
    ("the damage is through, leaving 3 sound plies", {"plies": 13, "from": "side_b"}),
    ("the hole stops 2 plies short of the other face", {"plies": 14, "from": "side_b"}),
    ("the hole goes through all but the last ply", {"plies": 15, "from": "side_b"}),
    ("the hole leaves 1 mm of the laminate", {"plies": 11, "from": "side_b"}),  # 5 plies are 0.914 mm, the sixth is only partly sound
    ("a quarter of the thickness is still intact", {"plies": 12, "from": "side_b"}),
    ("the damage took out 12 plies and 4 plies are left", {"plies": 12, "from": "side_b"}),
    ("the hole goes through all but the bottom 5 plies", {"plies": 11, "from": "side_a"}),  # what is sound at the bottom is damaged from the top
    ("the hole goes through all but the 5 plies nearest side A", {"plies": 11, "from": "side_b"}),
    ("the damage is from side A and 5 plies are left", {"plies": 11, "from": "side_a"}),
])
def test_a_depth_told_by_what_is_left_sound_is_the_rest_of_the_wall(words, depth):
    for copied in ({}, {"depth": words}):
        out = planned(words, copied, damaged=DEEP)
        assert request(out)["damage"]["depth"] == depth, words


@pytest.mark.parametrize("words", [
    "the hole goes almost right through", "the hole goes through all but a few plies", "the damage is through, leaving 20 plies sound",
    "the damage took out 9 plies and 4 plies are left", "some of the plies are still good under the hole",
])
def test_a_depth_that_leaves_an_amount_not_said_or_one_the_wall_has_not_is_asked(words):
    out = planned(words, {"depth": words}, damaged=DEEP)
    assert out.question is not None and "how deep it goes" in out.question and not out.reasons, (out.question, out.reasons)


@pytest.mark.parametrize("words", ["the hole goes through the whole thickness", "the damage is right through all 16 plies", "the hole is right through, what load is left"])
def test_words_of_a_whole_thickness_or_of_what_load_is_left_still_go_right_through(words):
    assert request(planned(words, {}, damaged=DEEP))["damage"]["depth"] == "through"
    assert "where its middle is" in planned("the hole goes through the panel on the left side", {}, damaged=DEEP).question  # a place, and not one the page can take


def test_a_partial_damage_whose_side_is_not_said_again_stays_on_its_own():
    line = planned("the damage is 6 plies deep now", {"depth": "6 plies deep"}, damaged=DEEP).steps[-1]["line"]
    assert "from side B" in line and "the side it was on" in line and "software's choice" not in line


@pytest.mark.parametrize(("sentence", "copied"), [
    ("the damage reaches 15 mm from its middle in every direction", {"damage": "15 mm"}),
    ("the damage now reaches 15 mm out from its centre", {"damage": "reaches 15 mm out from its centre"}),
    ("the hole has a 15 mm radius now", {"damage": "15 mm radius"}), ("the hole's radius is 15 mm", {}),
    ("the hole extends 15 mm on every side of its centre", {"damage": "15 mm", "at": "its centre"}),
    ("from its centre to its edge the damage is 15 mm", {"damage": "15 mm"}),
])
def test_a_width_told_from_the_middle_of_the_damage_to_its_edge_is_doubled_and_moves_nothing(sentence, copied):
    out = planned(sentence, copied, damaged=HELD)
    made = request(out)["damage"]
    assert (made["diameter_mm"], made["at_mm"], made["depth"]) == (30, [100, 40, 0], "through")
    assert "30 mm (15 mm from its middle to its edge) across" in out.steps[-1]["line"]


def test_a_half_of_the_patch_is_the_patchs_and_a_distance_from_the_walls_middle_is_none():
    made = request(planned("give the patch a radius of 60 mm", {"patch_width": "60 mm"}, damaged=HELD))
    assert (made["damage"]["diameter_mm"], made["patch"]["across_mm"]) == (24, 120)
    out = planned("the damage reaches 15 mm from the middle of the panel", {"damage": "15 mm"}, damaged=HELD)
    assert out.question is not None and "how wide" in out.question


@pytest.mark.parametrize("what", ["damage", "patch_width"])
@pytest.mark.parametrize("sentence", ["Make it 50 mm across", "it should be 50 mm wide now", "try a diameter of 50 mm"])
def test_a_new_width_that_may_be_the_damages_or_the_patchs_is_asked(sentence, what):
    out = planned(sentence, {what: "50 mm"}, damaged={**HELD, "patch": {"across_mm": 120.0}})
    assert out.question == "Is 50 mm the new width of the damage, 24 mm now, or of the patch, 120 mm now?" and not out.reasons
    assert request(planned(f"{sentence}. the damage", {"damage": "50 mm"}, damaged=HELD))["damage"]["diameter_mm"] == 50
    assert request(planned(f"{sentence}. the patch", {"patch_width": "50 mm"}, damaged=HELD))["patch"]["across_mm"] == 50


def test_a_width_beside_what_it_was_is_no_question_nor_is_one_with_no_patch():
    assert request(planned("make it 50 mm across, not 24 mm", {"damage": "50 mm across"}, damaged=HELD))["damage"]["diameter_mm"] == 50
    assert request(planned("make it 50 mm across", {"damage": "50 mm across"}, damaged={**HELD, "patch": {}, "repaired": False}))["damage"]["diameter_mm"] == 50


@pytest.mark.parametrize(("sentence", "copied", "across", "depth"), [
    ("make the damage 10 mm wider", {"damage": "10 mm wider"}, 34, 4), ("the damage grew by 10 mm", {"damage": "10 mm"}, 34, 4),
    ("the damage is 0.5 in larger in diameter", {"damage": "0.5 in larger"}, 36.7, 4), ("the damage shrank by 4 mm after sanding", {"damage": "4 mm"}, 20, 4),
    ("the hole is twice as wide", {}, 48, 4), ("the damage is 2 plies deeper", {"depth": "2 plies deeper"}, 24, 6),
    ("one more ply is damaged", {}, 24, 5), ("the damage is half as deep", {}, 24, 2), ("widen the damage to 40 mm", {"damage": "40 mm"}, 40, 4),
])
def test_a_size_told_by_how_much_it_changes_is_worked_out_from_the_damage_held(sentence, copied, across, depth):
    made = request(planned(sentence, copied, damaged=DEEP))["damage"]
    assert (made["diameter_mm"], made["depth"]) == (across, {"plies": depth, "from": "side_b"})


@pytest.mark.parametrize(("sentence", "copied", "asked"), [
    ("make the damage wider", {}, "how wide"), ("make the damage deeper", {}, "how deep"), ("there is another 10 mm of damage", {"damage": "10 mm"}, "how wide"),
    ("make it 10 mm wider", {"damage": "10 mm wider"}, "whose width changes"),
    ("make the patch 10 mm wider", {"patch_width": "10 mm wider"}, "new size itself"), ("make the steps 2 mm longer", {"step_length": "2 mm longer"}, "new size itself"),
    ("use two more steps", {"steps": "two more steps"}, "new size itself"), ("add 2 steps", {"steps": "2 steps"}, "new size itself"),
])
def test_a_change_with_no_new_value_is_asked_and_never_read_as_the_value(sentence, copied, asked):
    out = planned(sentence, copied, damaged=DEEP)
    assert not out.reasons and out.question is not None and asked in out.question, (out.reasons, out.question)
