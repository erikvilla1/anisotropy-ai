"""A bonded joint's plan held to the words of its message (ADR-0184 amendment 48). Every case is a plan written by hand as a model could write it, put
through the planner's own checks; nothing here calls a model. The joint is our own: two 3 mm plates of 70 GPa, a 25 mm lap, a paste of 800 MPa and 35 MPa."""

import re

import pytest

from anisotropy_api import joint_planner as jp, joint_words
from anisotropy_api.numbers_read import worded_inches
from anisotropy_api.planner import decimal_points

LAP = "Two 3 mm aluminium plates, 70 GPa, are bonded in a single lap 25 mm long. The paste is 0.2 mm thick, G = 800 MPa, 35 MPa in shear, and strains 0.4 past yield. "


def said(path, value, unit=""):
    return {"path": path, "value": str(value), "unit": unit}


def lap(*more, **other):
    stated = {"adherends.load_in.modulus": (70, "GPa"), "adherends.load_out.modulus": (70, "GPa"), "steps.1.length": (25, "mm"), "steps.1.load_in_thickness": (3, "mm"),
              "steps.1.load_out_thickness": (3, "mm"), "adhesives.1.shear_modulus": (800, "MPa"), "adhesives.1.thickness": (0.2, "mm"), "adhesives.1.shear_strength": (35, "MPa"),
              "adhesives.1.plastic_strain": (0.4, "")}
    stated |= {{"L": "steps.1.length", "ti": "steps.1.load_in_thickness", "to": "steps.1.load_out_thickness", "G": "adhesives.1.shear_modulus", "t": "adhesives.1.thickness",
                "s": "adhesives.1.shear_strength", "Ei": "adherends.load_in.modulus", "Eo": "adherends.load_out.modulus"}[name]: value for name, value in other.items()}
    return [*(said(path, *value) for path, value in stated.items()), *more]


def planned(sentence, stated, table=None, asks="failure", asked_back=None):
    """The plan checked on `sentence`; `asked_back` is a question the page asked of it and the answer, which it sends after the sentence."""
    sentence += f" {asked_back[1]}" if asked_back else ""
    sentence = worded_inches(decimal_points(sentence))
    asked = [part for part in re.split(r"(?<=[.?!])\s+", sentence) if part.endswith("?")][-1]
    step = lambda tool, quote, **args: {"tool": tool, "quote": quote, "args": {"stated": [], "whole": None, "question": None, "asks": None, "form": None, "between": None, "cases": None} | args}  # noqa: E731
    steps = [step("describe", re.split(r"(?<=[.?!])\s+", sentence)[0][:70].strip(), stated=stated, whole=not table)] if stated else []
    return jp.check_joint_plan({"steps": [*steps, step("answer", asked, question=asked, asks=asks)], "question": None, "unread": []}, sentence, table or {}, [asked_back] if asked_back else None)


def table_of(out, before=None):
    assert out.ok, out.reasons
    return jp.described(before or {}, out.steps)


FAILS = "What load does it fail at?"
FORCED = [said("applied.force", 30, "kN"), said("applied.width", 100, "mm")]


@pytest.mark.parametrize("words, load", [("It is 100 mm wide and carries 30 kN.", 1000.0), ("The joint is 100 mm wide and carries 30 kN.", 1000.0), ("It carries 30 kN on every 100 mm of width.", 300.0)])
def test_a_total_force_stays_that_force_when_the_joint_is_made_narrower(words, load):
    held = table_of(planned(LAP + words + " Does it hold?", lap(*FORCED)))
    assert held["applied"]["load"] == 300
    out = planned("Make it 30 mm wide. Does it hold?", [said("applied.width", 30, "mm")], held)
    assert table_of(out, held)["applied"]["load"] == pytest.approx(load)


def test_a_force_whose_width_is_not_said_is_asked_about_and_the_answer_settles_it():
    held = table_of(planned(LAP + "It carries 30 kN on 100 mm. Does it hold?", lap(*FORCED)))
    change = [said("applied.width", 30, "mm")]
    out = planned("Make it 30 mm wide. Does it hold?", change, held)
    assert out.asking == "Can you tell me whether the 30 kN is on the whole joint or on each 100 mm of its width?"
    for answer, load in (("On the whole joint.", 1000.0), ("On each 100 mm.", 300.0)):
        assert table_of(planned(f"Make it 30 mm wide. Does it hold? {answer}", change, held), held)["applied"]["load"] == pytest.approx(load), answer


@pytest.mark.parametrize("words", ["The paste was compressed to 0.2 mm in the cure and it carries 300 N/mm. Does it hold?", "With a film 0.2 mm thick it is pushed with 300 N/mm. Does it hold?"])
@pytest.mark.parametrize("load", [300, -300])
@pytest.mark.parametrize("sense", ["pull", "push"])
def test_a_push_beside_the_load_and_the_glue_is_asked_about_and_the_answer_settles_it(words, load, sense):
    plan = lap(said("applied.load", load, "N/mm"), said("applied.sense", sense))
    asked = planned(LAP + words, plan)
    assert asked.asking == joint_words.SENSE_ASKED
    for answer, sign in (("Pulled.", 300), ("Pushed.", -300)):
        settled = planned(LAP + words, lap(said("applied.load", sign, "N/mm")), asked_back=(asked.asking, answer))
        assert table_of(settled)["applied"]["load"] == sign


@pytest.mark.parametrize("words", ["The bonded joint is pushed with 400 N/mm. Does it hold?", "The epoxy lap is in compression at 400 N/mm. Does it hold?"])
def test_the_bonded_joint_itself_is_what_the_load_pushes(words):
    assert planned(LAP + words, lap(said("applied.load", 400, "N/mm"), said("applied.sense", "pull"))).asking == joint_words.SENSE_ASKED
    assert table_of(planned(LAP + words, lap(said("applied.load", -400, "N/mm"))))["applied"]["load"] == -400


def test_a_specimens_width_is_not_the_joints():
    held = table_of(planned(LAP + "The specimen is 100 mm wide and carries 30 kN. Does it hold?", lap(*FORCED)))
    assert "whether the 30 kN is on the whole joint" in planned("The real joint is 2000 mm wide. Does it hold?", [said("applied.width", 2000, "mm")], held).asking
    whole = planned("The real joint is 2000 mm wide. Does it hold? It is the whole joint's.", [said("applied.width", 2000, "mm")], held)
    assert table_of(whole, held)["applied"]["load"] == 15


def test_a_push_said_apart_from_the_load_is_stated_by_the_plan():
    sentence = LAP + "The joint is pushed. The load is 400 N/mm. Does it hold?"
    assert not planned(sentence, lap(said("applied.load", -400, "N/mm"))).ok
    assert planned(sentence, lap(said("applied.load", -400, "N/mm"), said("applied.sense", "push"))).ok


def test_a_new_force_acts_on_the_width_the_joint_has():
    held = table_of(planned(LAP + "It is 100 mm wide and carries 30 kN. Does it hold?", lap(*FORCED)))
    assert table_of(planned("Now it carries 45 kN. Does it hold?", [said("applied.force", 45, "kN")], held), held)["applied"]["load"] == 450


@pytest.mark.parametrize("words, asked", [
    ("The end is pulled up off the plate with 20 N/mm.", joint_words.PEEL_ASKED), ("It is peeled with 20 N/mm.", joint_words.PEEL_ASKED),
    ("A load of 20 N/mm acts normal to the bond.", joint_words.PEEL_ASKED)])
def test_a_load_that_peels_is_asked_back_about(words, asked):
    out = planned(LAP + words + " Does it hold?", lap(said("applied.load", 20, "N/mm")))
    assert not out.ok and out.asking == asked


@pytest.mark.parametrize("moment", ["50 N·m", "50 N m", "50 Nm", "440 in-lb"])
def test_a_bending_moment_is_asked_back_about_and_said_to_be_left_out_once_agreed(moment):
    sentence = f"{LAP}It carries 300 N/mm and a bending moment of {moment}. Does it hold?"
    stated = lap(said("applied.load", 300, "N/mm"))
    assert planned(sentence, stated).asking == joint_words.MOMENT_ASKED
    assert not planned(sentence + " Yes, go ahead.", stated).ok, "no question was asked, so this is no answer"
    agreed = planned(sentence, stated, asked_back=(joint_words.MOMENT_ASKED, "Yes, the loads along the joint alone."))
    assert agreed.ok and any(moment in part["quote"] and part["reason"] == "not_used" for part in agreed.unread), agreed.unread


@pytest.mark.parametrize("words", ["It is pulled apart with 300 N/mm.", "It carries 300 N/mm. What is the peel stress?", "It carries 300 N/mm. What is the bending moment?", "It carries 300 N/mm over 25 mm."])
def test_a_pull_and_a_question_of_peel_or_of_the_moment_are_no_such_load(words):
    assert joint_words.not_worked(LAP + words) is None


@pytest.mark.parametrize("words", ["It is pushed with 400 N/mm.", "It is in compression at 400 N/mm.", "A compressive load of 400 N/mm acts on it.", "Compress it with 400 N/mm.", "The load is compressive, 400 N/mm.", "It takes 400 N/mm of compression."])
def test_a_push_is_never_worked_as_a_pull(words):
    wrong = planned(LAP + words + " Does it hold?", lap(said("applied.load", 400, "N/mm")))
    assert "it is below zero: applied.load is -400 N/mm" in " ".join(wrong.reasons) and wrong.asking == joint_words.SENSE_ASKED and wrong.ask_now
    insists = planned(LAP + words + " Does it hold?", lap(said("applied.load", 400, "N/mm"), said("applied.sense", "pull")))
    assert insists.asking == joint_words.SENSE_ASKED, "the words round the load say a push, so the engineer is asked and not the plan"
    right = planned(LAP + words + " Does it hold?", lap(said("applied.load", -400, "N/mm")))
    assert table_of(right)["applied"]["load"] == -400


def test_a_push_with_no_size_is_asked_for_and_a_strength_in_compression_is_no_push():
    assert planned(LAP + "It is pushed. " + FAILS, lap()).asking == joint_words.PUSH_ASKED
    assert not joint_words.pushed(LAP + "The plates take 300 MPa in tension and 250 MPa in compression. " + FAILS)
    assert not joint_words.pushed("It carries 300 N/mm in tension or in compression.")


@pytest.mark.parametrize("words", ["The paste was compressed to 0.2 mm in the cure.", "The plates were clamped in compression during the cure."])
def test_a_word_of_the_cure_never_turns_a_pull_into_a_push(words):
    sentence, load = LAP + "It carries 300 N/mm. " + words + " Does it hold?", said("applied.load", 300, "N/mm")
    assert planned(sentence, lap(load)).asking == joint_words.SENSE_ASKED
    assert table_of(planned(sentence, lap(load, said("applied.sense", "pull"))))["applied"]["load"] == 300
    for more in ([], [said("applied.sense", "push")]):
        assert planned(sentence, lap(said("applied.load", -300, "N/mm"), *more)).asking == joint_words.SENSE_ASKED, "nor is a plan that turns it round taken"
    for answer in ("It is pulled.", "Not pushed.", "It is not pushed, it is pulled.", "Pulled, not pushed", "+300 N/mm", "In tension."):
        assert table_of(planned(sentence, lap(load), asked_back=(joint_words.SENSE_ASKED, answer)))["applied"]["load"] == 300
        assert not planned(sentence, lap(said("applied.load", -300, "N/mm")), asked_back=(joint_words.SENSE_ASKED, answer)).ok


@pytest.mark.parametrize("answer", ["Only the paste was compressed.", "It is the paste that is pushed, not the joint.", "The push was in the cure.", "Not pushed, not pulled.", "No.", "yes", "It is squeezed."])
def test_words_that_are_no_answer_about_the_push_are_asked_again(answer):
    sentence = LAP + "It carries 300 N/mm with the paste compressed to 0.2 mm. Does it hold? " + answer
    for load in (300, -300):
        for sense in ([], [said("applied.sense", "pull")], [said("applied.sense", "push")]):
            out = planned(sentence, lap(said("applied.load", load, "N/mm"), *sense), asked_back=(joint_words.SENSE_ASKED, answer))
            assert out.asking == joint_words.SENSE_ASKED and out.ask_now and "-300" not in " ".join(out.reasons)


@pytest.mark.parametrize("words, load, sense", [("It is pulled with 300 N/mm.", -300, None), ("It is pulled with 300 N/mm.", -300, "pull"), ("It carries 300 N/mm.", -300, "pull"), ("It is not pulled but pushed with 300 N/mm.", 300, "push")])
def test_a_load_against_its_word_or_the_plans_own_is_asked_about(words, load, sense):
    out = planned(LAP + words + " Does it hold?", lap(said("applied.load", load, "N/mm"), *([said("applied.sense", sense)] if sense else [])))
    assert not out.ok and out.asking == joint_words.SENSE_ASKED


def test_a_value_no_material_has_is_asked_for_again():
    out = planned(LAP.replace("800 MPa", "800 GPa") + FAILS, lap(G=(800, "GPa")))
    assert not out.ok and "800 GPa is far above any adhesive's" in out.asking


@pytest.mark.parametrize("change, sentence, asked, named", [
    ({"s": (35, "ksi")}, LAP.replace("35 MPa", "35 ksi"), "Is the adhesive's shear strength really 35 ksi, which is far above a glue's?", "The plates are brazed. "),
    ({"Ei": (70, "MPa")}, LAP.replace("70 GPa", "70 GPa and 70 MPa"), "Is a plate's modulus really 70 MPa, which is far below a metal's or a composite's?", "One is a PVC foam. ")])
def test_a_value_few_materials_have_is_asked_about_and_taken_once_confirmed_or_named(change, sentence, asked, named):
    out = planned(sentence + FAILS, lap(**change))
    assert not out.ok and out.asking == asked
    assert planned(sentence + FAILS, lap(**change), asked_back=(asked, "Yes, that is right.")).ok
    assert not planned(sentence + FAILS, lap(**change), asked_back=(asked, "No, that is not right.")).ok
    assert planned(sentence + named + FAILS, lap(**change)).ok


@pytest.mark.parametrize("words, change", [
    ("It is 40 °C lower than when bonded.", -40), ("It was cured hot and is used 40 °C below its cure.", -40), ("It is 40 degrees C under the cure temperature.", -40),
    ("It was bonded cold and works 40 °C above that.", 40), ("The lower adherend is steel and the joint works 40 °C hotter than its cure.", 40),
    ("It was cured 60 °C above the service temperature.", -60), ("It was bonded 60 °C above its working temperature.", -60), ("Cured 60 °C hotter than it is used.", -60),
    ("It was cured 60 °C above room temperature and is used at room temperature.", -60), ("The service temperature is 60 °C below the cure temperature.", -60),
    ("It was bonded 60 °C below its service temperature.", 60), ("The joint works 60 °C above the cure.", 60), ("The cured joint is used 60 °C below its cure.", -60), ("The cured joint flies 60 °C below where it was made.", -60),
    ("What load does it fail at? The temperature rises by 60 °C in service. The lower plate is the titanium.", 60),
    ("Does it hold when the temperature rises by 60 °C? The load stays below 200 N/mm.", 60), ("Does it hold when it is cooled by 60 °C? The upper plate is the steel.", -60)])
def test_a_change_whose_words_and_sign_agree_is_taken_and_any_other_is_asked_about(words, change):
    assert jp._cooling(change, words) is None
    refused = jp._cooling(-change, words)
    assert jp.CHANGE_ASKED in refused and "negative" not in refused and "positive" not in refused, "the other sign is not offered"


@pytest.mark.parametrize("words", [
    "The bonded joint is 60 °C colder.", "The joint works 60 °C below room temperature.", "It has a hotter cure by 60 °C.", "The cured joint is used 60 °C below room temperature.",
    "Once cured, the joint is used 60 °C below room temperature.", "After curing it works 60 °C below room temperature.", "The cured assembly flies 60 °C below ambient.",
    "The cured laminate joint sits 60 °C above the hangar.", "The cured joint sits 60 °C above room temperature.", "After curing it sits 60 °C above room temperature."])
def test_a_change_whose_reference_is_not_told_is_asked_about_and_only_the_answer_settles_it(words):
    for value in (60, -60):
        assert jp.CHANGE_ASKED in jp._cooling(value, f"{words} {FAILS} The lower plate is colder.")
    for answer, sign in (("Colder.", -60), ("It is warmer in use.", 60)):
        with joint_words.answers_to([(jp.CHANGE_ASKED, answer)]):
            assert jp._cooling(sign, words) is None and jp.CHANGE_ASKED not in jp._cooling(-sign, words)
    for answer in ("The cure was colder.", "It was warmer when it was made.", "It was hotter then.", "The shop was warmer.", "The oven was hot.", "The upper plate is steel, for the higher load.",
                   "The lower plate is the steel one.", "Not warmer.", "yes", "-40 °C", "60 °C", "80 °C colder", "Colder at the cure."):
        with joint_words.answers_to([(jp.CHANGE_ASKED, answer)]):
            assert all(jp.CHANGE_ASKED in jp._cooling(value, words) for value in (60, -60)), answer
    for answer, sign in (("-60 °C.", -60), ("+60", 60), ("No, it is colder in use.", -60), ("Yes, colder than when it was bonded.", -60), ("60 °C warmer.", 60)):
        with joint_words.answers_to([(jp.CHANGE_ASKED, "The shop was cold."), (jp.CHANGE_ASKED, answer)]):
            assert jp._cooling(sign, words) is None and jp._cooling(-sign, words)


HOT = [said("adherends.load_in.thermal_expansion", 23e-6, "per °C"), said("adherends.load_out.thermal_expansion", 8.6e-6, "per °C")]


def test_a_sign_the_words_speak_against_is_asked_of_the_engineer_at_once():
    out = planned(LAP + "The expansions are 23e-6 and 8.6e-6 per °C. It cools by 60 °C. " + FAILS, lap(*HOT, said("temperature.change", 60, "°C")))
    assert out.ask_now and out.asking == jp.CHANGE_ASKED


def test_a_value_with_no_unit_is_asked_for_and_never_given_one():
    out = planned(LAP.replace("G = 800 MPa", "G = 0.8") + FAILS, lap(G=(0.8, "")))
    assert not out.ok and out.asking == "Which unit is the adhesive's shear modulus (0.8) in?"
    held = table_of(planned(LAP + FAILS, lap()))
    assert not planned("Use a paste of G = 0.9. " + FAILS, [said("adhesives.1.shear_modulus", 0.9)], held).ok
    load = planned(LAP + "It carries 300. Does it hold?", lap(said("applied.load", 300)))
    assert load.asking == "Which unit is the load (300) in?"


@pytest.mark.parametrize("sentence, stated", [
    (LAP.replace("0.2 mm", "0.2").replace("800 MPa", "800") + "Units are mm and MPa. " + FAILS, dict(t=(0.2, ""), G=(800, ""))),
    (LAP.replace("Two 3 mm aluminium plates", "Aluminium plates of 3 and 4 mm") + FAILS, dict(ti=(3, ""), to=(4, "mm"))),
    (LAP.replace("0.2 mm", "0.2") + FAILS, dict(t=(0.2, "")))])
def test_a_value_whose_unit_the_sentence_tells_is_taken(sentence, stated):
    out = planned(sentence, lap(**stated))
    assert out.ok, out.reasons


def test_a_change_of_about_the_same_size_is_in_the_unit_of_the_value_it_takes_the_place_of():
    held = table_of(planned(LAP + FAILS, lap()))
    assert table_of(planned("Make the overlap 40. " + FAILS, [said("steps.1.length", 40)], held), held)["steps"][0]["length"] == 40


@pytest.mark.parametrize("sentence, stated, words", [
    (LAP, dict(L=(3, "mm"), ti=(25, "mm"), to=(25, "mm")), "25 mm is written as a length, not as a thickness"),
    (LAP, dict(t=(3, "mm"), ti=(0.2, "mm")), "0.2 mm is written of the adhesive, not of an adherend"),
    (LAP.replace("35 MPa in shear", "35 MPa in tension"), {}, "35 MPa is written as in tension, not as a strength in shear"),
    (LAP.replace("G = 800", "E = 800"), {}, "800 MPa is written as a Young's modulus, not as a shear modulus"),
    (LAP.replace("strains 0.4 past yield", "fails at a shear strain of 0.4"), {}, "state it as adhesives.1.failure_strain"),
    (LAP.replace("single lap", "double lap"), {}, "state middle as load_in or load_out")])
def test_a_value_under_a_name_its_own_words_speak_against_is_sent_back(sentence, stated, words):
    out = planned(sentence + FAILS, lap(**stated))
    assert not out.ok and words in " ".join(out.reasons), out.reasons


def test_the_same_joint_stated_right_is_taken_and_every_value_of_it_is_used():
    out = planned(LAP + FAILS, lap())
    assert out.ok and out.unread == []


@pytest.mark.parametrize("words", ["With a factor of safety of 2, what load can it carry?", "It works at 80 °C. " + FAILS, "The plates take 100 MPa in tension. " + FAILS])
def test_a_value_nothing_uses_is_said(words):
    out = planned(LAP + words, lap())
    assert out.ok and [part["reason"] for part in out.unread] == ["not_used"], out.unread


def still(strength, made=""):
    """The question for the values the plates had, as it is asked of two alike."""
    return f'{made}Each adherend\'s tension strength of {strength} MPa was given for the material it had. What is it now? Answer "the same" if it still holds, or "not known" to leave it out.'


STRENGTHS = [said("adherends.load_in.tension_strength", 300, "MPa"), said("adherends.load_out.tension_strength", 300, "MPa")]


STRENGTHS_250 = [entry | {"value": "250"} for entry in STRENGTHS]


def moduli(value):
    return [said(f"adherends.{side}.modulus", value, "GPa") for side in ("load_in", "load_out")]


@pytest.mark.parametrize("words, value", [("Make the plates titanium, 110 GPa. ", 110), ("Take the aluminium at 68 GPa. ", 68)])
def test_a_new_modulus_beside_a_materials_name_never_drops_a_strength_or_keeps_it_unasked(words, value):
    held = table_of(planned(LAP + "The plates take 300 MPa in tension. " + FAILS, lap(*STRENGTHS)))
    out = planned(words + FAILS, moduli(value), held)
    assert out.asking == still(300)
    asked = (out.asking, "Still right.")
    kept = table_of(planned(words + FAILS, moduli(value), held, asked_back=asked), held)
    assert kept["adherends"]["load_in"] == {"modulus": value * 1000.0, "tension_strength": 300}
    gone = table_of(planned(words + FAILS, moduli(value), held, asked_back=(out.asking, "It is no longer known.")), held)
    assert "tension_strength" not in gone["adherends"]["load_in"] and gone["adherends"]["load_in"]["modulus"] == value * 1000
    both = [*moduli(value), said("adherends.load_in.tension_strength", 900, "MPa"), said("adherends.load_out.tension_strength", 900, "MPa")]
    assert planned(words + "They take 900 MPa in tension. " + FAILS, both, held).ok


@pytest.mark.parametrize("words, answer", [
    ("Does it hold if the aluminium is 68 GPa? Leave everything else as it is.", None), ("Does it hold with the aluminium at 68 GPa? No other change.", None),
    ("Does it hold with the aluminium at 68 GPa? Nothing else changes, no new strength.", None), ("Does it hold with the aluminium at 68 GPa? Do not drop the strengths.", None),
    ("Take the aluminium at 68 GPa. Does it hold? Leave the strength as it was.", None), ("Take the aluminium at 68 GPa. Does it hold?", "Leave the strength as it was."),
    ("Take the aluminium at 68 GPa. Does it hold?", "No change."), ("Take the aluminium at 68 GPa. Does it hold?", "Leave it.")])
def test_a_stated_strength_is_kept_and_said_to_be(words, answer):
    held = table_of(planned(LAP + "The plates take 250 MPa in tension. It carries 400 N/mm. " + FAILS, lap(*STRENGTHS_250, said("applied.load", 400, "N/mm"))))
    out = planned(words, moduli(68), held, asked_back=answer and (still(250), answer))
    assert table_of(out, held)["adherends"]["load_in"] == {"modulus": 68000.0, "tension_strength": 250}
    assert "You said that each adherend's tension strength of 250 MPa still holds" in str(out.steps[0])


@pytest.mark.parametrize("answer, reads", [("No.", "gone"), ("No, it is not.", "gone"), ("Unknown.", "gone"), ("I don’t know it.", "gone"), ("It is not right any more.", "gone"), ("Yes, it is.", "kept"),
    *((words, "unread") for words in ("neither", "It changes.", "It is lower.", "Not for aluminium.", "That was the steel's.", "The aluminium's is 300 MPa.", "In shear.", "It does not have the same strength."))])
def test_a_strength_in_doubt_is_kept_only_on_a_plain_yes(answer, reads):
    held = table_of(planned(LAP + "The plates take 900 MPa in tension. " + FAILS, lap(*[entry | {"value": "900"} for entry in STRENGTHS])))
    out = planned("Make the plates titanium, 110 GPa. " + FAILS + " " + answer, moduli(110), held, asked_back=(still(900), answer))
    if reads == "unread":
        assert not out.ok and out.asking == still(900)
    else:
        assert ("tension_strength" in table_of(out, held)["adherends"]["load_in"]) == (reads == "kept")


@pytest.mark.parametrize("words, answer", [("Make the plates aluminium in place of steel, 70 GPa. ", ""), ("Make the plates aluminium, 70 GPa. ", "That was the steel's.")])
def test_naming_the_old_material_too_does_not_keep_its_strength_unasked(words, answer):
    names = [said(f"adherends.{side}.name", "steel") for side in ("load_in", "load_out")]
    held = table_of(planned(LAP.replace("aluminium", "steel").replace("70 GPa", "205 GPa") + "The plates take 300 MPa in tension. " + FAILS, lap(*STRENGTHS, *names, Ei=(205, "GPa"), Eo=(205, "GPa"))))
    out = planned(f"{words}{FAILS} {answer}".strip(), moduli(70), held, asked_back=(still(300), answer) if answer else None)
    assert not out.ok and out.asking == still(300)


def test_what_an_answer_denies_is_not_what_it_says():
    ask = "Is the force on each 100 mm of the joint's width, or on all 500 mm of it?"
    entries = [said("applied.force", 30, "kN") | {"value": 30}, said("applied.width", 500, "mm") | {"value": 500}]
    sentence = "It is 500 mm wide and carries 30 kN on each 100 mm of its width."
    for answer, settled in (("On each 100 mm, not on the whole joint.", False), ("On the whole joint, not on each strip.", True)):
        with joint_words.answers_to([(ask, answer)]):
            assert (joint_words._spread_wider(entries, sentence) == []) == settled


def test_words_after_the_question_are_no_answer_where_none_was_asked():
    held = table_of(planned(LAP + "The plates take 300 MPa in tension. " + FAILS, lap(*STRENGTHS)))
    assert planned("Make the plates titanium, 110 GPa. " + FAILS + " It is no longer known.", moduli(110), held).asking == still(300)


def test_a_modulus_stated_again_is_another_material_and_asks():  # alloys of one metal are equally stiff
    held = table_of(planned(LAP + "The plates take 300 MPa in tension. " + FAILS, lap(*STRENGTHS)))
    assert planned("Make their modulus 72 GPa. " + FAILS, moduli(72), held).asking == still(300)


STRIP = "It carries 30 kN on every 100 mm of width. Does it hold?"


def test_a_new_force_after_one_on_each_strip_is_asked_about_and_never_put_on_another_width():
    strip = table_of(planned(LAP + STRIP, lap(*FORCED)))
    wide = table_of(planned("The joint is 1000 mm wide. Does it hold?", [said("applied.width", 1000, "mm")], strip), strip)
    new, ask = [said("applied.force", 45, "kN")], "Now it carries 45 kN. Does it hold?"
    assert planned(ask, new, wide).asking == "Can you tell me whether the 45 kN is on the whole joint or on each 100 mm of its width?"
    for answer, load in (("On each 100 mm.", 450.0), ("On the whole joint.", 45.0)):
        assert table_of(planned(f"{ask} {answer}", new, wide), wide)["applied"]["load"] == pytest.approx(load)
    assert not planned(f"{ask} On each 50 mm.", new, wide).ok
    whole = planned("The whole joint carries 100 kN in total. Does it hold?", [said("applied.force", 100, "kN")], strip)
    assert whole.asking == "What is the joint's whole width?"


@pytest.mark.parametrize("words", ["The joint is 500 mm wide and carries 30 kN on each 100 mm of its width.", "The joint is 500 mm wide, and every 100 mm of it carries 30 kN.",
                                   "The joint is 500 mm wide, with 30 kN on each strip of 100 mm.", "The joint is 500 mm wide and 30 kN goes through any 100 mm of it."])
def test_a_force_on_each_strip_is_never_spread_over_the_joints_whole_width(words):
    sentence = LAP + words + " Does it hold?"
    wrong = planned(sentence, lap(said("applied.force", 30, "kN"), said("applied.width", 500, "mm")))
    assert not wrong.ok and "is 100 mm and not 500 mm" in wrong.reasons[0]
    assert wrong.asking == "Is the force on each 100 mm of the joint's width, or on all 500 mm of it?"
    right = table_of(planned(sentence, lap(said("applied.force", 30, "kN"), said("applied.width", 100, "mm"))))
    assert right["applied"] == {"load": 300.0, "width": 100.0, "force_on": "strip"}
    total = table_of(planned(sentence, lap(said("applied.force", 30, "kN"), said("applied.width", 500, "mm")), asked_back=(wrong.asking, "In total.")))
    assert total["applied"]["load"] == 60.0


def test_a_bare_load_after_a_total_force_is_asked_about():
    held = table_of(planned(LAP + "It is 100 mm wide and carries 30 kN. Does it hold?", lap(*FORCED)))
    assert planned("Raise the load to 45. Does it hold?", [said("applied.load", 45)], held).asking == "Which unit is the load (45) in?"


def test_a_bare_length_far_from_the_one_it_replaces_is_asked_about():
    held = table_of(planned(LAP + FAILS, lap()))
    assert planned("Make the glue line 10 thick. " + FAILS, [said("adhesives.1.thickness", 10)], held).asking == "Which unit is the adhesive's thickness (10) in?"


def test_a_glue_by_any_name_is_not_taken_for_a_plate():
    sentence = LAP.replace("The paste is 0.2 mm thick", "The epoxy between the aluminium plates is 0.2 mm thick")
    assert planned(sentence + FAILS, lap()).ok
    assert planned(LAP.replace("The paste is 0.2 mm thick", "The hysol between the aluminium plates is 0.2 mm thick") + FAILS, lap()).ok


@pytest.mark.parametrize("sentence, stated, answer", [
    (LAP.replace("35 MPa in shear", "35 MPa in tension"), {}, "It is the shear strength."), (LAP.replace("strains 0.4 past yield", "fails at a shear strain of 0.4"), {}, "The part past yield."),
    (LAP.replace("single lap", "double lap"), {}, "A single lap.")])
def test_what_is_sent_back_twice_is_asked_and_the_answer_settles_it(sentence, stated, answer):
    out = planned(sentence + FAILS, lap(**stated))
    assert out.asking and out.asking.endswith("?")
    assert planned(sentence + FAILS, lap(**stated), asked_back=(out.asking, answer)).ok


def test_one_strength_for_two_directions_and_a_modulus_beside_a_length_are_read_as_written():
    both = [said(f"adherends.{side}.{key}_strength", 250, "MPa") for side in ("load_in", "load_out") for key in ("tension", "compression")]
    assert planned(LAP + "The plates take 250 MPa in tension and compression. " + FAILS, lap(*both)).ok
    assert planned(LAP.replace("Two 3 mm aluminium plates, 70 GPa, are bonded in a single lap 25 mm long", "Two 3 mm aluminium plates of 70 GPa overlap by 25 mm") + FAILS, lap()).ok


@pytest.mark.parametrize("written", ["a quarter inch", "1/4 in", '1/4"', "one-quarter inch"])
def test_a_length_in_words_is_read(written):
    out = planned(LAP.replace("25 mm long", f"{written} long") + FAILS, lap(L=(0.25, "in")))
    assert table_of(out)["steps"][0]["length"] == pytest.approx(6.35)


def test_the_width_of_a_solid_check_and_a_3d_model_are_no_values_left_out():
    sentence = LAP + "Check the hand answer with a 3D solid model 20 mm wide, Poisson's ratio 0.33 for each plate and 0.4 for the paste. " + FAILS
    raw = {"tool": "check", "quote": "Check the hand answer with a 3D solid model 20 mm wide", "args": {"stated": [said("solid.width", 20, "mm"), said("solid.poisson_load_in", 0.33),
           said("solid.poisson_load_out", 0.33), said("solid.poisson_adhesive", 0.4)], "whole": None, "question": None, "asks": None, "form": None, "between": None, "cases": None}}
    first = {"tool": "describe", "quote": "Two 3 mm aluminium plates", "args": raw["args"] | {"stated": lap(), "whole": True}}
    answer = {"tool": "answer", "quote": FAILS, "args": raw["args"] | {"stated": [], "question": FAILS, "asks": "failure"}}
    out = jp.check_joint_plan({"steps": [first, answer, raw], "question": None, "unread": []}, sentence, {})
    assert out.ok and out.unread == [], out.reasons or out.unread
