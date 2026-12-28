"""What a load of a message is on, in the plans of a bolted and of a bonded joint (ADR-0236 amendment 12, ADR-0184 amendment 53): made-up messages. One bolt's, one row's or one strap's load is never taken as the
whole joint's: clear words send the plan back, open ones are asked of the engineer, and a load on the whole joint is answered with no question."""

import itertools
import json
import os
from pathlib import Path

import pytest
from anisotropy_api import bolted_planner as bp
from anisotropy_api import joint_planner as jp
from anisotropy_api.bolted_words import misread
from anisotropy_api.load_part import answered, loads

BOLTS = "Two plates 5 mm thick are lapped with two rows of 2 bolts of 8 mm. "
STRAPS = "A middle plate 4 mm thick is bonded between two straps, each 2 mm thick, with an overlap of 25 mm. "
# a load on each bolt, or on each row
ON_ONE = [
    "Each of four bolts carries 10 kN", "10 kN goes into each hole", "Every one of the bolts sees 10 kN", "Every bolt sees 10 kN", "Any one of the four bolts takes 10 kN",
    "The load per fastener comes to 10 kN", "Four bolts, 10 kN each", "Four bolts carrying 10 kN apiece", "Four bolts at 10 kN each", "Four bolts (10 kN each)",
    "Four bolts are loaded to 10 kN each", "10 kN for every bolt", "10 kN each on four bolts", "The four bolts each carry 10 kN", "The bolts are each loaded to 10 kN", "Each hole passes 10 kN",
    "At every hole 10 kN is passed", "The individual bolt load is 10 kN", "Bolt load 10 kN", "A bolt load of 10 kN", "A 10 kN bolt load", "10 kN/bolt", "10 kN / bolt", "10 kN per bolt",
    "10 kN per 8 mm bolt", "10 kN per steel fastener", "A load of 10 kN on each of the four bolts", "10 kN on each of the bolts", "10 kN passes through every fastener",
    "10 kN of shear at each rivet", "Each bolt feels 10 kN", "Each bolt is under 10 kN", "Each bolt has 10 kN on it", "Each bolt has to carry 10 kN", "Each 8 mm bolt must carry a load of 10 kN",
    "Each single bolt will transfer about 10 kN", "For each bolt the load is 10 kN", "On each bolt there is 10 kN", "Each bolt, an 8 mm one, carries 10 kN",
    "Each bolt, 8 mm in diameter, carries 10 kN", "The most loaded bolt carries 10 kN", "The bolt carries 10 kN", "The load on the critical fastener is 10 kN", "The load on one bolt is 10 kN",
    "Load on a bolt: 10 kN", "10 kN on one bolt", "10 kN on a single bolt", "10 kN through any one bolt", "One single bolt takes 10 kN", "Each bolt carries 10 kN of the total 40 kN",
    "Does it hold if each bolt carries 10 kN", "What is the margin if each of four bolts takes 10 kN", "What is the margin with 10 kN on each bolt",
    "Which plate fails first when every fastener transfers 10 kN", "Load: 10 kN per fastener", "Loaded with 10 kN per bolt", "Suppose each bolt gets 10 kN", "Each bolt gets a 10 kN pull",
    "Each pin reacts 10 kN", "A force of 10 kN acts on every bolt", "10 kN is what each bolt carries", "10 kN is the load on each bolt", "10 kN is each bolt's load", "Each bolt's load is 10 kN",
    "Each bolt load is 10 kN", "Each fastener's share is 10 kN", "Each bolt works at 10 kN", "Each bolt must resist 10 kN", "Each bolt in the joint carries 10 kN",
    "Each bolt of the lap takes 10 kN", "Each bolt in each row takes 10 kN", "All bolts carry 10 kN each", "Both bolts take 10 kN each", "Both bolts of a row take 10 kN each",
    "Each of the two rows carries 10 kN", "10 kN on each row", "10 kN per row", "Every row takes 10 kN", "Two rows of 2 bolts, each row carrying 10 kN", "Two rows, 10 kN each",
    "Two rows of bolts at 10 kN each", "Two rows of two bolts take 10 kN each", "Load per bolt: 10 kN", "Load on each bolt: 10 kN", "Load per bolt = 10 kN", "Force per bolt 10 kN",
    "Shear per fastener is 10 kN", "Bolt load: 10 kN", "Load per bolt is 10 kN", "Load on one fastener: 10 kN", "Assume every one of the four fasteners is subjected to 10 kN",
    "It puts 10 kN on every one of the four bolts", "10 kN acts on each fastener", "We measured 10 kN at every bolt", "We see 10 kN in every bolt", "Every fastener location sees 10 kN",
    "Each of the rivets is loaded with 10 kN", "Each of these bolts is designed for 10 kN", "Each of the four M8 bolts carries a shear load of 10 kN", "The shear force on every bolt is 10 kN",
    "The shear in each bolt is 10 kN", "The force through each hole is 10 kN", "Each hole is loaded by 10 kN", "The bearing load at each hole is 10 kN", "All four bolts carry 10 kN apiece",
    "The bolts take 10 kN each", "The bolts see a load of 10 kN each", "Each one of the bolts must hold 10 kN", "A load of 10 kN per bolt acts on the joint",
    "The joint has a load of 10 kN per bolt", "The joint is loaded to 10 kN per bolt", "With a load of 10 kN per bolt, does it hold", "Does it hold 10 kN per bolt", "Can it carry 10 kN per bolt",
    "Does it hold with 10 kN on every bolt", "Does the joint survive 10 kN on each bolt", "Will it take 10 kN at each hole", "Is it safe at 10 kN per fastener", "10 kN per bolt is applied",
    "The applied load is 10 kN per bolt", "Applied: 10 kN/fastener", "P = 10 kN per bolt", "Pbolt load 10 kN per bolt", "10 kN per bolt location", "10 kN each bolt", "Each bolt: 10 kN",
    "Per bolt: 10 kN", "Per bolt we have 10 kN", "Per fastener the load is 10 kN", "Now every bolt has to take 10 kN", "Say the worst bolt sees 10 kN", "The first bolt takes 10 kN",
    "A single fastener carries 10 kN", "There is 10 kN on each of the holes", "Each of the 4 bolts is carrying 10 kN", "Each bolt sees a shear of 10 kN and the plates pull apart",
    "Every pin is to transfer 10 kN"]
OPEN_OR_ONE = [
    "A row of bolts carries 10 kN", "10 kN through the bolt row", "10 kN is carried through the row of bolts",  # one of the joint's two rows
    "Each of the four bolts is made of steel and carries 10 kN.", "Each bolt is torqued and carries 10 kN.", "For each bolt, the load is 10 kN.", "On every bolt, 10 kN acts in shear.",
    "The load is 10 kN, on each bolt.", "Each bolt, once tightened, carries 10 kN.", "The load is 10 kN (per bolt).", "Load per bolt: 10 kN.", "Every one of the bolts has a load of 10 kN.",
    "The bolts are each loaded with 10 kN.", "The bolts individually carry 10 kN.", "Each of them carries 10 kN.", "One of them carries 10 kN.", "They carry 10 kN each.",
    "Each hole is loaded by 10 kN.", "Each bolt transfers a force; that force is 10 kN.", "Each bolt carries a load. The load is 10 kN.", "The joint carries 10 kN, on each bolt.",
    "Each bolt in the joint carries 10 kN.", "On each bolt, the joint carries 10 kN.", "The total load on each bolt is 10 kN.", "Each bolt is torqued. It carries 10 kN.",
    "The joint has 4 bolts and each carries 10 kN.", "The first row carries 10 kN.", "On the first row, 10 kN acts.", "Load per bolt:|10 kN", "Each bolt carries approx. 10 kN.",
    "Bolt 1 carries 10 kN.", "Half of the joint carries 10 kN.", "For each bolt we take the total load of 10 kN.", "In the joint each fastener transmits 10 kN of shear.",
    "10 kN goes into each of the four holes.", "The joint carries 10 kN per fastener.", "The joint transfers 10 kN through each bolt.", "The joint's bolts each see 10 kN.",
    "The joint has a load of 10 kN at every bolt.", "Load = 10 kN/bolt.", "10 kN/bolt is applied to the joint.", "The joint is loaded so that every bolt carries its 10 kN.",
    "The joint sees 10 kN on one bolt.", "The joint is pulled until the bolts each see 10 kN."]
# a load on the whole joint, which main answers
ON_ALL = [
    "The joint carries 10 kN", "The bolts carry 10 kN", "The four bolts together carry 10 kN", "Four bolts of 8 mm each carry 10 kN", "Four bolts, 8 mm each, carry 10 kN",
    "What does each bolt carry at 10 kN", "What load does each bolt carry under 10 kN", "With 10 kN on it, what does each bolt carry", "With 10 kN what does each bolt carry",
    "How much of the 10 kN does each bolt carry", "How much of the 10 kN goes to each bolt", "How is 10 kN shared by each bolt", "10 kN is shared equally by each bolt",
    "10 kN is split over the bolts", "Find the load on each bolt for 10 kN", "Find the load on each bolt under 10 kN", "Find what each bolt carries under 10 kN",
    "Find what each bolt carries at 10 kN", "Find what each bolt carries with 10 kN on the joint", "Give the load on each bolt when the joint is pulled with 10 kN",
    "The joint has a bolt in each hole and carries 10 kN", "10 kN on the joint with an 8 mm bolt in each hole", "10 kN on the joint with 8 mm bolts in each hole",
    "10 kN through two bolts in each row", "Two bolts in each row carry 10 kN", "Two bolts in each row under 10 kN", "Two bolts per row carry 10 kN", "With 2 bolts per row it carries 10 kN",
    "Two rows with two bolts in each and 10 kN on it", "Two rows of 2 bolts each carry 10 kN", "Two rows, 2 bolts each, 10 kN on the joint", "Each bolt is steel in a joint under 10 kN",
    "Each bolt is 8 mm in a joint under 10 kN", "Each bolt is 8 mm under 10 kN", "Each bolt is titanium under 10 kN", "Each hole is 8.5 mm at 10 kN", "Each bolt takes its share of 10 kN",
    "Each bolt takes a quarter of the 10 kN", "Each bolt shares 10 kN with the others", "The bolt pattern carries 10 kN", "The bolt group takes 10 kN", "The bolted joint carries 10 kN",
    "The bolt joint takes 10 kN", "10 kN on the bolt group", "10 kN on the bolted joint", "The plate with a hole carries 10 kN",
    "The skin has a hole, and it carries 10 kN", "The plate behind the bolt carries 10 kN", "10 kN on the plates", "The plates carry 10 kN each",
    "Two plates lapped by four bolts, 10 kN on each plate", "Two outer plates take 10 kN each", "10 kN in each plate", "10 kN at each end", "10 kN pulls at both ends",
    "A total of 10 kN on each bolt group", "10 kN in total through the bolts", "The load is 10 kN", "Load 10 kN, each bolt 8 mm", "Load 10 kN; each bolt 8 mm", "10 kN, 8 mm bolts, 30 mm apart",
    "A 10 kN load with rows 25 mm apart", "Do the bolts hold 10 kN", "Will each bolt hold at 10 kN", "Does every bolt hold at 10 kN",
    "Is each bolt ok at 10 kN", "10 kN applied; what is the load per bolt", "What's the load per bolt at 10 kN", "What is the load per bolt for 10 kN",
    "What's the bolt load at 10 kN", "Bolt loads for 10 kN", "The bolt loads at 10 kN, please", "I need the bolt loads for 10 kN", "Load per bolt at 10 kN", "Load on each bolt under 10 kN",
    "Share of each bolt at 10 kN", "The bolts are loaded in shear by 10 kN", "A 10 kN pull is carried by four bolts", "Four bolts take 10 kN", 
    "How many bolts for 10 kN", "Can one bolt fewer carry 10 kN", "If one bolt is lost does it carry 10 kN", "If one bolt breaks the rest carry 10 kN", "With one bolt missing it carries 10 kN",
    "A bolt every 30 mm and 10 kN on it", "A bolt every 30 mm carries 10 kN", "The hole at each bolt is 9 mm and it takes 10 kN", "Load on the joint: 10 kN", "Load: 10 kN", "Four bolts: 10 kN",
    "Load per bolt for 10 kN", "Load per bolt at 10 kN, please", "Two bolts in each row: 10 kN", "Each bolt: 8 mm. Load: 10 kN", "Bolts: 8 mm each. Load: 10 kN", "Bolts 8 mm each, load 10 kN",
    "Four bolts, 8 mm each, 10 kN", "Each bolt is 8 mm, the load is 10 kN", "Each bolt is 8 mm and the load is 10 kN", "I want the load on each bolt at 10 kN",
    "Each bolt fits its hole and 10 kN pulls the joint", "The bolt holes are 9 mm and it carries 10 kN", "The end bolt is 20 mm from the edge and the joint takes 10 kN",
    "The four 8 mm bolts carry 10 kN between them", "10 kN is what the four bolts carry", "The joint has to carry 10 kN with every bolt in place",
    "Every bolt is tight and the joint carries 10 kN", "Each bolt is an M8, and 10 kN pulls on the plates", "One bolt at each corner and 10 kN on the plate",
    "There is one bolt at each corner under 10 kN", "The bolts sit 30 mm from each other and carry 10 kN", "Each row has two bolts and the load is 10 kN",
    "Each row has two bolts, 10 kN on the joint", "10 kN on a joint with 2 bolts in each of its rows", "Four bolts resist 10 kN", "Four rivets share 10 kN", "I load the joint to 10 kN",
    "The lug is pulled by 10 kN", "We put 10 kN on the joint, how much does each bolt see", "The load on the bolts is 10 kN", "The force on the bolts is 10 kN", "Load on the bolt group: 10 kN",
    "The load the bolts carry is 10 kN", "10 kN goes through the bolts", "10 kN goes through the holes", "Tell me each bolt's load at 10 kN",
    "Tell me the load in each bolt under 10 kN", "Show how each bolt is loaded at 10 kN", "Work out what every bolt sees at 10 kN", "What is the shear stress in each bolt at 10 kN",
    "What's the bearing stress at each hole for 10 kN", "Compute the margin of each bolt at 10 kN", "What margin has each bolt at 10 kN", "Bearing stress at each hole under 10 kN",
    "Margin of each bolt at 10 kN", "The stress in each bolt at 10 kN", "Load share of each bolt with 10 kN on the joint", "Check each bolt at 10 kN", "Check every bolt for 10 kN",
    "Check the joint at 10 kN and each bolt", "Size the bolt for 10 kN", "Pick a bolt for 10 kN", "Pick the bolt that carries 10 kN", "Would a bigger bolt carry 10 kN",
    "Which bolt fails first at 10 kN", "Does the first bolt fail at 10 kN", "Does the bolt shear at 10 kN", "Is the bolt strong enough at 10 kN",
    "The bolt shears before the plate, at 10 kN on the joint", "The bolt is steel, 10 kN on the joint", "A bolt joins them and carries 10 kN", "The bolt size is 8 mm and the load 10 kN",
    "The hole is 8 mm and the load 10 kN", "The bolt spacing is 30 mm, the pull 10 kN", "Each plate is pulled by 10 kN", "Each side is pulled by 10 kN", "The joint carries 10 kN.",
    "It carries 10 kN.", "The load is 10 kN.", "A pull of 10 kN acts on the joint.", "The four bolts carry 10 kN in total.", "10 kN is shared by the bolts.", "The total load is 10 kN.",
    "The joint is pulled with 10 kN.", "The plates are pulled with 10 kN.", "The plates carry 10 kN.", "Two plates are joined by 4 bolts and carry 10 kN.",
    "The joint has 3 rows, each of 2 bolts, and carries 10 kN.", "Each bolt is 7 mm in diameter and the joint carries 10 kN.", "How many bolts are needed for 10 kN?",
    "What load does each bolt carry when the joint is pulled with 10 kN?", "The joint must carry 10 kN. What does each bolt carry?", "The load is 10 kN. How much load does each bolt take?",
    "A tensile load of 10 kN is applied to the plates.", "A riveted lap joint with 4 rivets carries 10 kN.", "The bolted joint is subjected to a tensile force of 10 kN.",
    "The splice carries a load of 10 kN.", "The joint is loaded in tension by 10 kN.", "There are 2 bolts in each row and the joint carries 10 kN.", "Under a load of 10 kN, does the joint hold?",
    "Applied load: 10 kN.", "P = 10 kN.", "Is the joint safe under 10 kN?", "The joint carries 10 kN and the bolt shear strength is 290 MPa.",
    "The load of 10 kN is shared equally among the four bolts."]
ONE_STRAPS = [
    "Each strap carries 10 kN.", "Each side carries 10 kN.", "Half of the joint carries 10 kN.", "On each strap, 10 kN acts.", "Each strap is pulled and carries 10 kN.",
    "The straps carry 10 kN each.", "Each bondline carries 10 kN.", "One strap carries 10 kN.", "The load per bond line is 10 kN.", "The load is 10 kN, on each side.",
    "The load is 10 kN per strap.", "The top strap carries 10 kN.", "Each strap takes a load. The load is 10 kN.", "The outer plates each carry 10 kN.", "Each plate carries 10 kN.",
    "The joint carries 10 kN on each side.", "The joint carries 10 kN per bond.", "Each half of the joint carries 10 kN.", "Each shear plane carries 10 kN.",
    "The adhesive layers each pass 10 kN."]
BOTH_STRAPS = [
    "The joint carries 10 kN.", "The load is 10 kN.", "The middle plate carries 10 kN.", "The middle plate is pulled with 10 kN.", "The joint is pulled with 10 kN at each end.",
    "A plate has a strap on each side and carries 10 kN.", "The total load is 10 kN.", "The assembly is loaded with 10 kN.", "Each strap is 2 mm thick and the joint carries 10 kN.",
    "What load does each strap carry when the joint is pulled with 10 kN?"]


def on(entries, words, bonded=False):
    found = loads([{"path": path, "value": value, "unit": unit} for path, value, unit in entries], (STRAPS if bonded else BOLTS) + words + ("" if words[-1] in ".?" else "."), bonded=bonded)
    assert bool(found.reasons or found.open) is bool(found.asking) or found.reasons
    return "open" if found.open else "back" if found.reasons else "whole"


FOUR = [("applied.force", 10, "kN"), ("rows.count", 2, None), ("rows.all.bolts", 2, None)]
LAP = [("applied.force", 10, "kN"), ("middle", "load_in", None)]


@pytest.mark.parametrize("words", [*ON_ONE, *OPEN_OR_ONE])
def test_one_bolts_load_is_never_taken_as_the_whole_joints(words):
    assert on(FOUR, words) != "whole"


@pytest.mark.parametrize("words", ON_ALL)
def test_a_load_on_the_whole_joint_is_answered_with_no_question(words):
    assert on(FOUR, words) == "whole"


@pytest.mark.parametrize("words", ONE_STRAPS)
def test_one_straps_load_is_never_taken_as_the_whole_joints(words):
    assert on(LAP, words, bonded=True) != "whole"
    assert on([("applied.force", 10, "kN"), ("shear", "double", None), ("rows.count", 1, None), ("rows.all.bolts", 1, None)], words) != "whole"


@pytest.mark.parametrize("words", BOTH_STRAPS)
def test_a_load_on_both_straps_together_is_answered_with_no_question(words):
    assert on(LAP, words, bonded=True) == "whole"


def test_one_bolt_in_single_shear_has_no_part_to_ask_about():
    one = [("applied.force", 10, "kN"), ("rows.count", 1, None), ("rows.all.bolts", 1, None), ("shear", "single", None)]
    assert all(on(one, words) == "whole" for words in ("The bolt carries 10 kN", "Each bolt carries 10 kN"))
    assert on([("applied.force", 10, "kN")], "Each strap carries 10 kN", bonded=True) == "whole"  # a single lap


@pytest.mark.parametrize(("said_back", "what"), [("On each bolt", "bolt"), ("each bolt", "bolt"), ("It's per bolt", "bolt"), ("each bolt, not the joint", "bolt"), ("10 kN is on each bolt.", "bolt"), ("per row", "row"),
                                                 ("on each strap", "strap"), ("each", "each"), ("The whole joint", "whole"), ("in all", "whole"), ("total", "whole"), ("all 4 bolts together", "whole"),
                                                 ("both straps together", "whole"), ("the whole joint, not each bolt", "whole"), ("It is the total load on the joint", "whole"), ("25 mm", None), ("All bolts carry 10 kN each", None)])
def test_the_answer_to_the_question_ends_it(said_back, what):
    ask = "Each of two plates carries 10 kN on four bolts. Does it hold"
    assert answered(f"{ask}? {said_back}") == answered(f"{ask}?. {said_back}") == what


said = lambda path, value, unit="": {"path": path, "value": value, "unit": unit}  # noqa: E731


def step(tool, quote, stated=(), whole=None, question=None, asks=None):
    return {"tool": tool, "args": {"stated": list(stated), "whole": whole, "question": question, "asks": asks, "form": None, "between": None, "cases": None}, "quote": quote}


def plan(*steps):
    return {"steps": list(steps), "unplanned": None, "question": None}


SIX = "Three rows of 2 bolts of 10 mm lap two 5 mm plates in single shear, 60 mm wide. The bolts take 400 MPa in shear and the plates 800 MPa in bearing. "
JOINT = [said("shear", "single"), said("rows.count", "three"), said("rows.all.bolts", "2"), said("bolt.diameter", "10", "mm"), said("members.all.thickness", "5", "mm"), said("layout.width", "60", "mm"),
         said("bolt.shear_strength", "400", "MPa"), said("members.all.bearing_strength", "800", "MPa"), said("stiffness.method", "equal")]
HOLD = "Does it hold?"


def bolted(load, *entries, table=None, after="", quote=None):
    ask = (load if table else SIX + load) + f" {HOLD}{after}"
    return bp.check_bolted_plan(plan(step("describe", quote or (load if table else SIX.split(". ")[0]), entries, not table), step("answer", HOLD, question=HOLD, asks="failure")), ask, table or {})


def test_the_bolted_plan_goes_back_or_asks_and_the_answer_settles_it():
    joint = [entry for entry in JOINT if entry["path"] != "stiffness.method"]
    each = bolted("Each bolt carries 12 kN.", *joint, said("applied.force", "12", "kN"))
    assert "state it as rows.all.bolt_load" in " ".join(each.reasons) and each.asking == "Is 12 kN the load on the whole joint, all 6 bolts together, or on each bolt?"
    assert bolted("Each bolt carries 12 kN.", *joint, said("rows.all.bolt_load", "12", "kN")).ok
    unclear = bolted("The first row takes 12 kN.", *joint, said("applied.force", "12", "kN"))
    assert unclear.ok and unclear.question == "Is 12 kN the load on the whole joint, all 6 bolts together, on each row, or on each bolt? If only some of them carry it, give the load on the whole joint." and not unclear.steps  # asked at once, with no second try
    whole = bolted("The first row takes 12 kN.", *joint, said("applied.force", "12", "kN"), after=" The whole joint")
    assert whole.steps and whole.question is None
    one = bolted("The first row takes 12 kN.", *joint, said("applied.force", "12", "kN"), after=" On each bolt")
    assert one.reasons and one.question is None and one.asking is None
    assert bolted("The first row takes 12 kN.", *joint, said("rows.all.bolt_load", "12", "kN"), after=" On each bolt").steps
    assert "= 3 * 12 kN" in " ".join(bolted("The first row takes 12 kN.", *joint, said("applied.force", "12", "kN"), after=" On each row").reasons)
    assert bolted("The first row takes 12 kN.", *joint, said("applied.force", "= 3 * 12 kN"), after=" On each row").steps


def test_a_new_load_on_each_bolt_of_a_joint_that_holds_one_is_worked_as_the_whole():
    joint = [entry for entry in JOINT if entry["path"] != "stiffness.method"]
    held = bp.worked({}, bolted("It carries 40 kN.", *joint, said("applied.force", "40", "kN")).steps)["table"]
    then = "Now each of the 6 bolts carries 12 kN."
    assert "= 6 * 12 kN" in " ".join(bolted(then, said("applied.force", "12", "kN"), table=held).reasons)
    made = bolted(then, said("applied.force", "= 6 * 12 kN"), table=held)
    assert made.steps and bp.worked(held, made.steps)["table"]["applied"]["force"] == 72000
    unsaid = bolted("Now each bolt carries 12 kN.", said("applied.force", "12", "kN"), table=held)  # the 6 is the held joint's, so no working of the model may write it
    assert "6 × 12 kN = 72 kN" in str(unsaid.steps[0]) and bp.worked(held, unsaid.steps)["table"]["applied"]["force"] == 72000
    rows = bolted("Now each row carries 12 kN.", said("applied.force", "12", "kN"), table=held)
    assert bp.worked(held, rows.steps)["table"]["applied"]["force"] == 36000
    pick = "Would 10 or 12 kN on every fastener hold?"
    compared = bp.check_bolted_plan(plan(step("compare", pick, [said("applied.force", "10", "kN"), said("applied.force", "12", "kN")], question=pick)), pick, held)
    assert compared.question and not compared.steps


def bonded(load, value, unit="kN", after=""):
    first = "A double lap joint 25 mm wide: a 5 mm titanium plate, E = 110 GPa, between two 2 mm carbon straps, E = 60 GPa, over a 35 mm overlap."
    peak = "What is the peak shear?"
    ask = f"{first} The film is 0.2 mm thick, G = 750 MPa, and yields at 38 MPa in shear. {load} {peak}{after}"
    stated = [said("middle", "load_in"), said("adherends.load_in.modulus", "110", "GPa"), said("adherends.load_out.modulus", "60", "GPa"), said("steps.1.length", "35", "mm"), said("steps.1.load_in_thickness", "5", "mm"),
              said("steps.1.load_out_thickness", "2", "mm"), said("adhesives.1.thickness", "0.2", "mm"), said("adhesives.1.shear_modulus", "750", "MPa"), said("adhesives.1.shear_strength", "38", "MPa"),
              said("applied.force", value, unit), said("applied.width", "25", "mm")]
    return jp.check_joint_plan(plan(step("describe", first, stated, True), step("answer", peak, question=peak, asks="peak")), ask, {})


def test_the_bonded_plan_goes_back_or_asks_and_the_answer_settles_it():
    each = bonded("Each strap carries 3 kN.", "3")
    assert "= 2 * 3 kN" in " ".join(each.reasons) and each.asking == "Is 3 kN the load on the whole joint, both bonds together, or on each strap?"
    assert bonded("Each strap carries 3 kN.", "= 2 * 3 kN", "").steps
    unclear = bonded("Each plate carries 3 kN.", "3")  # all of it for the middle plate, half for an outer one
    assert unclear.ok and unclear.question and not unclear.steps
    assert bonded("Each plate carries 3 kN.", "3", after=" The whole joint").steps
    assert bonded("Each plate carries 3 kN.", "3", after=" on each strap").reasons
    assert bonded("Each plate carries 3 kN.", "= 2 * 3 kN", "", after=" on each strap").steps
    assert bonded("The joint carries 3 kN.", "3").steps


# ------------------------------------------------------------------------------------------- the whole load is worked out only from a plain, whole phrase
def _held(shear="single", load="40", **on):
    words = f"Three rows of 2 bolts of 10 mm lap 5 mm plates in {shear} shear, 60 mm wide. The bolts take 400 MPa in shear and the plates 800 MPa in bearing. The joint carries {load} kN. {'That is on one half of the joint. ' if on else ''}"
    joint = [said("shear", shear), *(entry for entry in JOINT if entry["path"] not in ("shear", "stiffness.method")), said("applied.force", load, "kN"), *(said("applied.on", "half") for _ in on)]
    out = bp.check_bolted_plan(plan(step("describe", words.split(". ")[0], joint, True), step("answer", HOLD, question=HOLD, asks="failure")), words + HOLD, {})
    return bp.worked({}, out.steps)["table"]


LATER = {"single": _held(), "double": _held("double", "100"), "half": _held("double", "50", on="half")}


def then(words, table, load="12", after=""):
    """The load in N a held joint ends with, as it is counted, or "asked", or why the plan goes back."""
    out = bolted(words, said("applied.force", load, "kN"), table=LATER[table], after=f" {after}" if after else "")
    if out.reasons:
        return " ".join(out.reasons)
    return "asked" if out.question else bp.worked(LATER[table], out.steps)["table"]["applied"]["force"]


@pytest.mark.parametrize(("words", "table", "load"), [
    ("Now each bolt carries 12 kN.", "single", 72000), ("Now every fastener takes 12 kN.", "single", 72000), ("Now the load is 12 kN per bolt.", "single", 72000), ("Raise the load to 12 kN per bolt.", "single", 72000),
    ("Now each row carries 12 kN.", "single", 36000), ("Now the load is 12 kN per row.", "single", 36000), ("Now each bolt carries 12 kN through both its shear planes.", "double", 72000), ("Now each row carries 12 kN through both shear planes together.", "double", 36000),
    ("Now each bolt carries 12 kN at each shear plane.", "double", 144000), ("Now the load is 12 kN per bolt per shear plane.", "double", 144000),
    ("Now the joint carries 12 kN.", "double", 12000), ("Now all the bolts carry 12 kN.", "single", 12000), ("Now the middle plate carries 12 kN.", "double", 12000),
    ("Now each strap carries 12 kN.", "half", 24000), ("Now each half of the joint carries 12 kN.", "half", 24000), ("Now the load is 12 kN.", "half", 24000)])
def test_a_plain_whole_phrase_is_worked_to_the_right_load(words, table, load):
    assert then(words, table) == load


@pytest.mark.parametrize(("words", "table"), [
    *((words, "single") for words in (
        "Now both bolts of each row carry 12 kN each.", "Now the bolts of each row carry 12 kN each.", "Now the bolts in every row carry 12 kN each.", "Now both bolts of each row take 12 kN.",
        "Now the middle bolt carries 12 kN.", "Now a middle bolt carries 12 kN.", "Now the second bolt carries 12 kN.", "Now the least loaded bolt carries 12 kN.", "Now one bolt carries 12 kN.",
        "Now each bolt of the end row carries 12 kN.", "In the middle row, each bolt carries 12 kN.", "Now each of the two bolts carries 12 kN.", "Now both rows carry 12 kN each.", "Now each pair of bolts carries 12 kN.",
        "Now every two bolts carry 12 kN.", "Now each bolt pair carries 12 kN.", "Now each bolt carries 12 kN more.", "Raise the load by 12 kN per bolt.", "Now each bolt can take at most 12 kN.", "Now each bolt is preloaded to 12 kN.",
        "Now each bolt carries 12 kN except the middle one.", "Now each bolt carries 12 kN. The end bolts carry more.",
        "Now the bolt nearest the end carries 12 kN.", "Now bolt A takes 12 kN.", "Now a fastener sees 12 kN.", "Now 12 kN goes through the corner fastener.", "Now the row takes 12 kN.", "Now the two end bolts carry 12 kN.",
        "Now two of the bolts carry 12 kN.", "Now the outer rows carry 12 kN.")),
    *((words, "double") for words in (
        "Now each bolt carries 12 kN on each side.", "Now each bolt passes 12 kN into each strap.", "Now each strap takes 12 kN from each bolt.", "Now each side of every bolt sees 12 kN.",
        "Now each bolt carries 12 kN, and that is at each plane.", "Now the load on each strap is 12 kN per row.", "Now each shear plane carries 12 kN.", "Now the upper cover plate carries 12 kN.", "Now a strap takes 12 kN.",
        "Now 12 kN goes into the lower strap.", "Now the outer plate sees 12 kN.", "Now either strap carries 12 kN.")),
    ("Now each bolt carries 12 kN.", "half")])
def test_every_other_word_for_a_part_is_asked_about(words, table):
    assert then(words, table) == "asked"


@pytest.mark.parametrize(("words", "table", "reply", "load"), [
    ("Now each bolt carries 12 kN per shear plane.", "double", "On each bolt at each shear plane", 144000), ("Now each bolt carries 12 kN per shear plane.", "double", "at each shear plane (144 kN in all)", 144000),
    ("Now each bolt carries 12 kN per shear plane.", "double", "On each bolt through both its shear planes", 72000), ("Now each bolt carries 12 kN per shear plane.", "double", "The whole joint", 12000),
    ("Now each bolt carries 12 kN per shear plane.", "double", "On each bolt", "asked"), ("Now each bolt carries 12 kN per shear plane.", "double", "Both planes together", "asked"),
    ("Now each strap carries 12 kN per row.", "double", "On each row at each shear plane", 72000), ("Now each strap carries 12 kN per row.", "double", "On each row", "asked"),
    ("Now the top strap carries 12 kN.", "double", "Both sides together", 12000), ("Now the bolts of each row carry 12 kN each.", "single", "On each bolt", 72000), ("Now the bolts of each row carry 12 kN each.", "single", "On each row", 36000),
    ("Now each bolt carries 12 kN.", "half", "On each bolt in that half", 144000), ("Now each bolt carries 12 kN.", "half", "The half", 24000), ("Now the middle bolt carries 12 kN.", "single", "Only the middle one", "asked")])
def test_the_reply_settles_which_part_and_which_plane(words, table, reply, load):
    assert then(words, table, after=reply) == load


@pytest.mark.parametrize(("words", "table"), [
    *((words, "single") for words in (
        "Now the load per row is 12 kN, per bolt.", "Now each row carries 12 kN (per bolt).", "Now each row carries 12 kN. Both bolts see that.", "Now each row carries 12 kN, bolt by bolt.", "Now each row takes 12 kN, on every hole.",
        "Loads per bolt. Each row carries 12 kN.")),
    *((words, "double") for words in (
        "Now each bolt carries 12 kN.", "Now each row carries 12 kN.", "Now each strap carries 12 kN, per bolt.", "Now the load per strap is 12 kN, per bolt.", "Now each bolt carries 12 kN at each interface.", "Now each bolt carries 12 kN per interface.",
        "Now each bolt carries 12 kN in single shear.", "Now each bolt carries 12 kN per cut.", "Now each bolt carries 12 kN per shear section.", "Now each bolt carries 12 kN, above and below the middle plate.", "Now each bolt carries 12 kN, top and bottom.",
        "Now each bolt carries 12 kN. Check with that on each shear plane.", "Now each bolt carries 12 kN. Does the joint hold that per shear plane?", "I give loads per shear plane. The joint stays as it is. Each bolt now carries 12 kN.",
        "Now each bolt carries 12 kN through both shear planes, 12 kN in each.", "Now the middle bolt carries 12 kN at each shear plane."))])
def test_a_bolts_load_in_double_shear_and_a_bolt_beside_a_row_or_strap_are_asked_with_every_reading(words, table):
    asked = bolted(words, said("applied.force", "12", "kN"), table=LATER[table])
    assert asked.question and not asked.steps
    assert "or on each bolt" in asked.question if table == "single" else "through both its shear planes" in asked.question and "at each shear plane" in asked.question


@pytest.mark.parametrize("reply", ["Only one bolt.", "Just one bolt.", "One bolt.", "On one bolt only.", "On a single bolt.", "One.", "Just the one bolt.", "One of them.", "Only one of the six bolts.", "1 bolt.", "Only one row.", "One bolt, both shear planes.", "Only one strap."])
def test_one_bolt_said_to_our_question_is_never_every_bolt(reply):
    for table in LATER:
        for words in ("Now the middle bolt carries 12 kN.", "Now the middle row carries 12 kN.", "Now one bolt carries 12 kN.", *(("Now each bolt carries 12 kN.", "Now the top strap carries 12 kN.") if table != "single" else ())):
            assert then(words, table, after=reply) == "asked", (table, words)
    assert loads([said("applied.load", 7, "kN")], f"Now the top strap carries 7 kN. {HOLD} {reply}", {"middle": "load_in", "applied": {"load": 1}}, bonded=True).open


def test_a_load_worked_out_says_what_it_stands_on():
    line = lambda words, table, load="12", after="": bolted(words, said("applied.force", load, "kN" if "=" not in load else None), table=LATER[table], after=after).steps[0]["line"]  # noqa: E731
    assert "6 bolts, 12 kN on each: 6 × 12 kN = 72 kN" in line("Now each bolt carries 12 kN.", "single") and "3 rows, 12 kN on each: 3 × 12 kN = 36 kN" in line("Now each row carries 12 kN.", "single")
    assert "6 bolts, 12 kN on each, through both shear planes together: 6 × 12 kN = 72 kN" in line("Now each bolt carries 12 kN.", "double", after=" On each bolt through both its shear planes")
    assert "6 bolts, 12 kN on each, at each of its two shear planes: 12 × 12 kN = 144 kN" in line("Now each bolt carries 12 kN.", "double", after=" On each bolt at each shear plane")
    assert "2 straps, 12 kN on each: 2 × 12 kN = 24 kN" in line("Now each strap carries 12 kN.", "double", "= 2 * 12 kN")


def test_a_working_of_the_model_is_held_to_the_words():
    asked = lambda words, load, table="double": bolted(words, said("applied.force", load), table=LATER[table])  # noqa: E731
    assert asked("Now each strap carries 12 kN, per bolt.", "= 2 * 12 kN").question and asked("Now 3 rows of 2 bolts, 12 kN per row, per bolt.", "= 3 * 12 kN", "single").question
    planes = "Now each of the 6 bolts carries 12 kN at each shear plane."
    assert "= 12 * 12 kN" in " ".join(asked(planes, "= 6 * 12 kN").reasons) and asked(planes, "= 2 * 6 * 12 kN").steps


def test_a_whole_load_given_as_the_reply_is_the_one_stated():
    words = "Now each bolt carries 12 kN per shear plane."
    assert all("the message ends with 144 kN" in then(words, "double", after=reply) and then(words, "double", "144", reply) == 144000 for reply in ("144 kN", "144 kN in all"))


def test_the_question_names_the_readings_with_the_load_each_makes():
    planes = bolted("Now each bolt carries 12 kN.", said("applied.force", "12", "kN"), table=LATER["double"]).question
    assert planes == "Is 12 kN the load on the whole joint, all 6 bolts together, on each bolt through both its shear planes (72 kN in all), or on each bolt at each shear plane (144 kN in all)?"
    mixed = bolted("Now the bolts of each row carry 12 kN each.", said("applied.force", "12", "kN"), table=LATER["single"]).question
    assert mixed == "Is 12 kN the load on the whole joint, all 6 bolts together, on each row, or on each bolt?"


def test_a_load_stated_for_each_bolt_at_one_shear_plane_is_not_taken_as_all_the_bolt_carries():
    joint = [said("shear", "double"), *(entry for entry in JOINT if entry["path"] not in ("shear", "stiffness.method"))]
    ask = lambda load, unit="kN", after="": bp.check_bolted_plan(  # noqa: E731
        plan(step("describe", "Three rows of 2 bolts of 10 mm lap two 5 mm plates in double shear, 60 mm wide", [*joint, said("rows.all.bolt_load", load, unit)], True), step("answer", HOLD, question=HOLD, asks="failure")),
        SIX.replace("single", "double") + f"Each bolt carries 12 kN per shear plane. {HOLD}{after}", {})
    assert "= 2 * 12 kN" in " ".join(ask("12").reasons) and "= 2 * 12 kN" in " ".join(ask("12", after=" at each shear plane").reasons)
    assert ask("= 2 * 12 kN", "", " at each shear plane").steps and ask("12", after=" On each bolt through both its shear planes").steps


@pytest.mark.parametrize("words", ["a pitch of 40 mm in the load direction", "a 40 mm pitch, along the load", "a pitch of 40 mm parallel to the load", "an axial pitch of 40 mm", "a bolt pitch along the load of 40 mm"])
def test_a_pitch_along_the_load_is_the_rows_spacing(words):
    sentence = f"Three rows of 2 bolts with {words}."
    assert misread([{"path": "rows.all.spacing", "value": 40, "unit": "mm"}], sentence) == [] and misread([{"path": "layout.pitch", "value": 40, "unit": "mm"}], sentence)


def test_a_pitch_across_the_load_is_still_no_spacing_of_rows():
    for words in ("a pitch of 40 mm across the load", "a transverse pitch of 40 mm, with 30 mm along the load", "a pitch of 40 mm, and 30 mm in the load direction", "a pitch of 40 mm"):
        assert misread([{"path": "rows.all.spacing", "value": 40, "unit": "mm"}], f"Three rows of 2 bolts, {words}.") and not misread([{"path": "layout.pitch", "value": 40, "unit": "mm"}], f"Three rows of 2 bolts, {words}.")


# ------------------------------------------------------------------------------------------- each kind of card, for the page's test
CARDS = Path(__file__).resolve().parents[2] / "tests/fixtures/planner/load-part-cards.json"
ROW_LOAD = "Now each row carries 12 kN, left and right."
ASKED = {"answer": (HOLD, "answer", []), "width": ("Compare widths of 60 mm and 80 mm.", "compare", [said("layout.width", "60", "mm"), said("layout.width", "80", "mm")]),
         "diameter": ("Compare bolts of 8 mm and 12 mm.", "compare", [said("bolt.diameter", "8", "mm"), said("bolt.diameter", "12", "mm")]),
         "size": ("How thick must both plates be?", "compare", [said("members.all.thickness", "needed")]), "improve": ("What would make it stronger?", "improve", [])}


def test_the_plan_says_what_a_load_stands_on_whatever_is_asked_after_it():
    """The page's cards of these answers are held to the same words in tests/worked-from-cards.test.ts, from the fixture this writes with ANISOTROPY_WRITE_PLANNER_FIXTURES=1."""
    whole = [*JOINT, said("members.all.modulus", "70", "GPa"), said("members.all.tension_strength", "500", "MPa"), said("bolt.modulus", "200", "GPa"), said("rows.all.spacing", "40", "mm"), said("layout.edge_distance", "30", "mm"), said("applied.force", "40", "kN")]
    words = f"{SIX}Both plates are 70 GPa and take 500 MPa in tension, the bolts 200 GPa. The bolts are spaced 40 mm and the last holes are 30 mm from the plate's end. The joint carries 40 kN. {HOLD}"
    held = bp.worked({}, bp.check_bolted_plan(plan(step("describe", SIX.split(". ")[0], whole, True), step("answer", HOLD, question=HOLD, asks="failure")), words, {}).steps)["table"]
    made = {}
    for name, (asked, tool, values) in ASKED.items():
        out = bp.check_bolted_plan(plan(step("describe", ROW_LOAD, [said("applied.force", "12", "kN")], False), step(tool, asked, values, question=asked, asks="failure")), f"{ROW_LOAD} {asked}", held)
        done = bp.worked(held, out.steps)
        assert "Worked out from your message: 3 rows, 12 kN on each: 3 × 12 kN = 36 kN" in out.steps[0]["line"] and done["report"], name
        made[name] = {"lines": [each["line"] for each in out.steps], "table": done["table"], "report": done["report"], "compared": list(done["compared"].values())}
    if os.environ.get("ANISOTROPY_WRITE_PLANNER_FIXTURES") == "1":
        CARDS.write_text(json.dumps(made, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    kept = json.loads(CARDS.read_text(encoding="utf-8"))
    assert {name: (each["lines"], each["table"]) for name, each in kept.items()} == {name: (each["lines"], json.loads(json.dumps(each["table"]))) for name, each in made.items()}


# ------------------------------------------------------------------------------------------- the load on each bolt, for the page's test
HELD = Path(__file__).resolve().parents[2] / "tests/fixtures/planner/bolted-load-held.json"
#: 3 rows of 2 bolts, 60 mm wide, under 180 kN on the whole joint: 30 kN on each bolt, however the load is stated
WAYS = {"a force": [said("applied.force", "180", "kN")], "a load on the width": [said("applied.load", "3000", "N/mm")],
        "a force on half": [said("applied.force", "90", "kN"), said("applied.on", "half")], "a load on the width of half": [said("applied.load", "1500", "N/mm"), said("applied.on", "half")],
        "each bolt": [said("rows.all.bolt_load", "30", "kN")], "each bolt of half": [said("rows.all.bolt_load", "15", "kN"), said("applied.on", "half")]}


def test_one_load_stated_every_way_gives_each_bolt_the_same_load():
    """The line that names the load is held to the engine's own bolt loads in tests/load-taken.test.ts, from the fixture this writes with ANISOTROPY_WRITE_PLANNER_FIXTURES=1."""
    made = {}
    for units in ("mm-MPa", "US"):
        for kind, shear in itertools.product(("joint", "patch"), ("single", "double")):
            for way, load in WAYS.items():
                if "half" in way and shear == "single":
                    continue
                stated = [said("units", units), said("kind", kind), said("shear", shear), said("rows.count", 3), said("rows.all.bolts", 2), said("bolt.diameter", 10, "mm"), said("members.all.thickness", 5, "mm"),
                          said("layout.width", 60, "mm"), said("rows.all.spacing", 40, "mm"), said("layout.edge_distance", 30, "mm"), said("members.all.modulus", 70, "GPa"), said("bolt.modulus", 200, "GPa"),
                          said("bolt.shear_strength", 400, "MPa"), said("members.all.bearing_strength", 800, "MPa"), said("members.all.tension_strength", 500, "MPa")]
                stated += [{**each, "value": float(each["value"]) if each["value"] != "half" else "half"} for each in load]
                done = bp.worked({}, [{"tool": "describe", "n": 1, "change": {"stated": [{**each, "unit": each["unit"] or None} for each in stated], "whole": True}}])
                table, report = done["table"], done["report"]
                whole = sum(row["bolt_load"] * row["bolts"] for row in report["rows"]) * (2 if report.get("half") else 1)
                assert whole == pytest.approx(180_000 / (1 if units == "mm-MPa" else 4.4482216152605), rel=1e-6), (units, kind, shear, way)
                made[f"{units}, {kind}, {shear} shear, {way}"] = json.loads(json.dumps({
                    "table": {"applied": table.get("applied"), "rows": [{key: row[key] for key in ("bolts", "bolt_load") if key in row} for row in table["rows"]]},
                    "report": {key: report[key] for key in ("kind", "shear", "units", "strip", "at", "half") if key in report} | {"rows": [{key: row[key] for key in ("row", "bolts", "share", "bolt_load")} for row in report["rows"]]}}))
    if os.environ.get("ANISOTROPY_WRITE_PLANNER_FIXTURES") == "1":
        HELD.write_text(json.dumps(made, ensure_ascii=False) + "\n", encoding="utf-8")
    kept = json.loads(HELD.read_text(encoding="utf-8"))
    assert list(kept) == list(made)
    for name, each in made.items():
        assert kept[name]["table"] == each["table"] and [row["bolt_load"] for row in kept[name]["report"]["rows"]] == pytest.approx([row["bolt_load"] for row in each["report"]["rows"]]), name


# ------------------------------------------------------------------------------------------- later messages, for the page's test
LATER_TALKS = Path(__file__).resolve().parents[2] / "tests/fixtures/planner/load-stands.json"


def test_a_later_message_keeps_the_load_and_its_plan_no_longer_says_what_it_stands_on():
    """So the page has to: tests/browser/bolted.spec.ts plays these conversations, which this writes with ANISOTROPY_WRITE_PLANNER_FIXTURES=1."""
    whole = [*JOINT, said("members.all.modulus", "70", "GPa"), said("members.all.tension_strength", "500", "MPa"), said("bolt.modulus", "200", "GPa"), said("rows.all.spacing", "40", "mm"),
             said("layout.edge_distance", "30", "mm"), said("applied.force", "40", "kN")]
    words = f"{SIX}Both plates are 70 GPa and take 500 MPa in tension, the bolts 200 GPa. The bolts are spaced 40 mm and the last holes are 30 mm from the plate's end. The joint carries 40 kN. {HOLD}"
    start = bp.worked({}, bp.check_bolted_plan(plan(step("describe", SIX.split(". ")[0], whole, True), step("answer", HOLD, question=HOLD, asks="failure")), words, {}).steps)["table"]
    load, hold = step("describe", ROW_LOAD, [said("applied.force", "12", "kN")], False), step("answer", HOLD, question=HOLD, asks="failure")
    change = lambda quote, *entries: step("describe", quote, entries, False)  # noqa: E731
    wide, rows, needed = change("Make it 80 mm wide.", said("layout.width", "80", "mm")), change("Make it 4 rows.", said("rows.count", "4")), "How many rows are needed?"
    asked, tool, values = ASKED["width"]
    widths, size = step(tool, asked, values, question=asked), step("compare", needed, [said("rows.count", "needed")], question=needed)
    talks = {"compared": [[load, size], [widths]], "wider": [[load, size], [wide, hold]], "more rows": [[load, hold], [rows, widths]],
             "same load again": [[load, hold], [change("The joint now carries 36 kN.", said("applied.force", "36", "kN")), hold], [widths]]}
    made = {"start": start, "talks": {}}
    for name, turns in talks.items():
        table, kept = start, []
        for number, steps in enumerate(turns):
            words = " ".join(each["quote"] for each in steps)
            out = bp.check_bolted_plan(plan(*steps), words, table)
            done = bp.worked(table, out.steps)
            table = done["table"]
            assert not out.reasons and table["applied"] == {"force": 36000.0} and ("Worked out from your message" in " ".join(each["line"] for each in out.steps)) == (number == 0), (name, words)
            kept.append({"ask": words, "steps": out.steps, "table": table, "report": done["report"], "compared": {str(k): v for k, v in done["compared"].items()}})
        made["talks"][name] = kept
    made = json.loads(json.dumps(made))
    if os.environ.get("ANISOTROPY_WRITE_PLANNER_FIXTURES") == "1":
        LATER_TALKS.write_text(json.dumps(made, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    assert [[(t["ask"], t["steps"], t["table"]) for t in talk] for talk in json.loads(LATER_TALKS.read_text(encoding="utf-8"))["talks"].values()] == [[(t["ask"], t["steps"], t["table"]) for t in talk] for talk in made["talks"].values()]


# ---- the joint's own load, whatever stands beside it; and the words that tie it to one part (VR-366)
WHOLE_WITH_PARTS_BESIDE = [
    "The joint now carries 12 kN through both shear planes.", "The joint now carries 12 kN, 6 bolts with two shear planes each.", "The six bolts now carry 12 kN in all, two per row.",
    "The total load is now 12 kN on 3 rows of 2 bolts, each row alike.", "The joint now carries 12 kN in total through the two straps, each 5 mm thick.",
    "Now 12 kN altogether; every bolt gets a sixth of it.", "The joint now takes 12 kN in all, counted over every row.", "The joint now carries 12 kN in total, not on each bolt.", "The splice now carries 12 kN in all, half through each strap.",
    "The joint now carries 12 kN shared equally by each bolt.", "The joint now carries 12 kN in total and we use a washer under each bolt.",
    "The joint now carries 12 kN overall; each one of the bolts takes some.", "Now the total bolt load is 12 kN.", "Now a total of 12 kN runs through the joint, which has 2 bolts a row.",
]
TIED_TO_ONE = [  # the words that touch the load put it on one part, whatever else the sentence calls it
    "The joint now carries 12 kN, that is per bolt.", "The joint now sees 12 kN a bolt.", "The joint now carries 12 kN (each bolt).", "The joint now carries 12 kN; this is for one bolt.", "The joint now carries 12 kN in total for one row.",
    "The joint now carries 12 kN/bolt in total.", "Each row of the joint now carries 12 kN in total.", "Now 12 kN in total in each row.", "Every bolt, in total, now carries 12 kN.", "All six bolts now carry a total of 12 kN each.",
    "The six bolts of the joint now each carry 12 kN in all.", "The total for a bolt is now 12 kN.", "The total load on each bolt is now 12 kN.",
    "Now P_b = 12 kN.", "Now Pbolt = 12 kN.", "Now P/6 = 12 kN.", "Now F_bolt is 12 kN.", "Now P1 = P2 = 12 kN.", "Now P_row = 12 kN.", "Now 12 kN = P/n.", "Now P_b (kN) = 12 kN.",
]
NAMED_FURTHER_OFF = [  # a part is named, and no word ties the load to it: taken on the whole joint with no question, and the line under the answer says so (`checkYours`, lib/load-stands.ts)
    "The joint now carries 12 kN, bolt by bolt.", "The joint now carries 12 kN, every bolt the same.", "The joint now carries 12 kN, and so does each bolt.", "The joint now carries 12 kN, which is what each bolt carries.",
    "The first row of the joint now carries 12 kN altogether.", "The joint now carries 12 kN, 1 washer on each.",
]
ONE_SIDE_AT_A_TIME = [
    "The top strap now carries 12 kN and the bottom strap carries 12 kN.", "Now top: 12 kN, bottom: 12 kN.", "Now 12 kN on top and 12 kN below.",
    "The front plate now carries 12 kN, the back plate carries 12 kN.", "Now the straps carry 12 kN and 12 kN.", "The joint now carries 12 kN, that is on each strap.", "Now P_strap = 12 kN.",
]
A_LETTER_OF_THE_JOINT = ["Now P = 12 kN.", "Now P_total = 12 kN.", "Now P_max = 12 kN.", "Now F_applied = 12 kN.", "Now the applied load is P = 12 kN."]
TWELVE = [("applied.force", 12, "kN")]


def _asked(words: str, held: dict, bonded: bool = False) -> str | None:
    found = loads([{"path": path, "value": value, "unit": unit} for path, value, unit in TWELVE], f"{words} {HOLD}", held, bonded)
    return found.asking if found.open else "; ".join(found.reasons) or None


@pytest.mark.parametrize("table", ["single", "double"])
@pytest.mark.parametrize("words", WHOLE_WITH_PARTS_BESIDE + A_LETTER_OF_THE_JOINT)
def test_the_joints_own_load_is_not_asked_about_whatever_stands_beside_it(words, table):
    assert _asked(words, LATER[table]) is None


@pytest.mark.parametrize("table", ["single", "double"])
@pytest.mark.parametrize("words", TIED_TO_ONE)
def test_a_load_tied_to_one_part_or_written_as_its_letter_is_asked_about_though_the_joint_is_named(words, table):
    assert "or on each bolt" in _asked(words, LATER[table]) or "on each row" in _asked(words, LATER[table])


@pytest.mark.parametrize("table", ["single", "double"])
@pytest.mark.parametrize("words", NAMED_FURTHER_OFF)
def test_a_part_named_further_off_asks_nothing(words, table):
    assert _asked(words, LATER[table]) is None


@pytest.mark.parametrize("words, asked", [("The applied load on the half joint is F = 12 kN. Find the load in each bolt (be sure these sum to the applied total loading F = 12 kN).", False), ("The load on each bolt of the half joint is 12 kN.", True), ("Each bolt in that half now takes 12 kN in all.", True)])
def test_a_load_on_the_half_that_is_counted_is_asked_about_only_beside_a_bolt(words, asked):
    held = LATER["double"] | {"applied": (LATER["double"].get("applied") or {}) | {"on": "half"}}
    assert bool(_asked(words, held)) is asked


#: "in-plane" says which way a load acts; both outer parts together are the whole joint
WHICH_WAY = ["The in-plane load is now 12 kN.", "The in-plane pull is now 12 kN.", "It is now pulled in its plane by 12 kN.", "Now 12 kN acts in the plane of the plates.", "The plates are now pulled in plane with 12 kN.", "In plane 12 kN is applied now."]
OUTER_TOGETHER = ["Both outer plates together now take 12 kN.", "The outer plates together now carry 12 kN.", "Taken together, both outer plates carry 12 kN.", "Now 12 kN is carried by the two outer plates together.", "Both cover plates together take 12 kN through the bolts."]
HALF_CARRIES = ["One half of the joint carries 12 kN.", "The half joint carries 12 kN.", "By symmetry one half takes 12 kN.", "We model one half of the joint, and that half carries 12 kN.", "Because it is symmetric, half of it carries 12 kN.", "That half of the lap joint has to transfer 12 kN.",
                "The half joint takes 12 kN through its six bolts."]
#: the same words beside one bolt, one row or one part
STILL_ONE_PART = ["An in-plane load of 12 kN now acts on one bolt.", "Now 12 kN acts in plane 1 of each bolt.", "The in-plane load on each outer plate is now 12 kN.", "Every bolt has two shear planes. The load in the plane is now 12 kN at each.",
                  "Both outer plates together now carry 12 kN per bolt.", "Both outer plates together now bring 12 kN into the first row.", "Both outer plates together now take 12 kN. That is per bolt.", "Both outer plates now carry 12 kN each."]
STILL_ONE_OF_HALF = ["One half of the joint carries 12 kN per bolt.", "One half of the joint carries 12 kN at each bolt.", "One half of the joint carries 12 kN in each row.", "Half of the bolts carry 12 kN.", "One half of the joint carries 12 kN on its first bolt."]


@pytest.mark.parametrize("words", [*WHICH_WAY, *OUTER_TOGETHER])
def test_which_way_a_load_acts_and_both_outer_parts_together_are_not_asked_about(words):
    assert _asked(words, LATER["double"]) is None
    assert "bolts" in words or _asked(words, {"middle": "load_in"}, bonded=True) is None


@pytest.mark.parametrize("words", STILL_ONE_PART)
def test_one_part_named_beside_them_still_is(words):
    assert _asked(words, LATER["double"])


@pytest.mark.parametrize(("words", "asked"), [*((w, False) for w in HALF_CARRIES), *((w, True) for w in STILL_ONE_OF_HALF)])
def test_the_half_that_carries_a_load_is_what_it_is_on(words, asked):
    assert bool(_asked(words, LATER["double"] | {"applied": (LATER["double"].get("applied") or {}) | {"on": "half"}})) is asked


def test_the_load_it_is_not_does_not_ask():
    assert _asked("The joint now carries 12 kN, not 12 kN per bolt.", LATER["single"]) is None


@pytest.mark.parametrize(("words", "table"), [
    *((words, "half") for words in ("Now the half joint carries 12 kN for one row of two bolts.", "Now one half of the joint carries 12 kN, one row of it.", "Now one half of the joint carries 12 kN through one row of it.", "Now the half joint carries 12 kN with a row of bolts.")),
    *((words, "double") for words in ("Now both outer plates together take 12 kN for one row of bolts.", "Now the outer plates together take 12 kN from one row of two bolts.", "Now both straps together carry 12 kN, that is one row of bolts."))])
def test_one_row_beside_the_half_or_both_outer_parts_is_asked_about(words, table):
    assert then(words, table) == "asked"


def test_the_rows_there_are_beside_the_half_or_both_outer_parts_are_not_asked_about():
    assert then("Now the half joint carries 12 kN with its 3 rows of 2 bolts.", "half") == 24000
    assert then("Now both straps together carry 12 kN through 3 rows of 2 bolts.", "double") == 12000


@pytest.mark.parametrize("words", ONE_SIDE_AT_A_TIME)
def test_the_two_outer_plates_loads_named_one_at_a_time_are_asked_about(words):
    assert _asked(words, LATER["double"]) and _asked(words, {"middle": "load_in"}, bonded=True)


def test_a_load_per_bolt_all_in_is_no_reply_that_it_is_the_whole():
    assert answered("Three rows of 2 bolts. 12 kN/bolt, all in.") is None


# a factor of safety that is also how many parts there are: neither the one for the other nor the one lost in the other
SAFETY = ["The factor of safety is {f}.", "It must hold {f} times that.", "Keep a margin of {f} on it.", "Use {f} on the load.", "The load factor is {f}.", "It has to survive {f}x.", "Take a factor of {f} altogether.",
          "All {f} of the safety factor are needed."]



@pytest.mark.parametrize(("words", "number", "whole"), [("Now each bolt carries 12 kN.", 6, 72000), ("Now each row carries 12 kN.", 3, 36000)])
def test_a_factor_of_safety_equal_to_the_number_of_bolts_or_rows_stands_beside_their_load(words, number, whole):
    for of in SAFETY:
        for factor in (number, number + 1):  # the working takes the message's own numbers, so it is written only where the factor is as many; else the server works it
            entry = said("applied.force", f"= {number} * 12 kN") if factor == number else said("applied.force", "12", "kN")
            message = f"{words} {of.format(f=factor)}"
            out = bolted(message, entry, said("safety.factor", str(factor)), table=LATER["single"])
            assert out.ok and not out.unread, (message, out.reasons, out.unread)
            assert bp.worked(LATER["single"], out.steps)["table"]["applied"]["force"] == whole
            left = bolted(message, entry, table=LATER["single"])  # the plan does not state the factor: it is said, and no answer calls the load carried
            assert left.ok and [part["reason"] for part in left.unread] == ["no_factor"], (message, left.reasons, left.unread)


def test_a_factor_of_safety_of_two_stands_beside_a_load_on_each_strap_or_shear_plane():
    held = {"middle": "load_in", "adherends": {"load_in": {"modulus": 70000.0}, "load_out": {"modulus": 70000.0}}, "adhesives": [{"shear_modulus": 800.0, "thickness": 0.2, "shear_strength": 35.0}],
            "steps": [{"length": 25.0, "load_in_thickness": 3.0, "load_out_thickness": 1.5}], "applied": {"load": 100.0}, "units": "mm-MPa"}
    for of in [*SAFETY, "Use factor of safety {f} in total.", "Keep {f} in all.", "Hold every {f} of safety."]:
        for factor in (2, 3):
            message = f"Now each strap carries 150 N/mm. {of.format(f=factor)}"
            for stated in ((said("safety.factor", str(factor)),), ()):
                out = jp.check_joint_plan(plan(step("describe", message, [said("applied.load", "= 2 * 150 N/mm"), *stated], False), step("answer", HOLD, question=HOLD, asks="limit")), f"{message} {HOLD}", held)
                assert out.ok and "2 straps, 150 N/mm on each: 2 × 150 N/mm = 300 N/mm" in out.steps[0]["line"], (message, out.reasons)
                assert [part["reason"] for part in out.unread] == ([] if stated else ["no_factor"]), (message, out.unread)
    double = [said("shear", "double"), *(entry for entry in JOINT if entry["path"] not in ("shear", "stiffness.method")), said("rows.all.bolt_load", "= 2 * 12 kN")]
    for stated in ((said("safety.factor", "2"),), ()):
        out = bp.check_bolted_plan(plan(step("describe", "Three rows of 2 bolts of 10 mm lap two 5 mm plates in double shear, 60 mm wide", [*double, *stated], True), step("answer", HOLD, question=HOLD, asks="failure")),
                                   SIX.replace("single", "double") + f"Each bolt carries 12 kN per shear plane. The factor of safety is 2. {HOLD}", {})
        assert out.ok and ("no_factor" in [part["reason"] for part in out.unread]) is not bool(stated), (out.reasons, out.unread)


def test_a_factor_of_safety_is_still_not_worked_into_a_load():
    two = said("safety.factor", "2")
    for words, load in (("Now the joint carries 12 kN. The factor of safety is 2.", "= 2 * 12 kN"), ("Now each row carries 12 kN. The factor of safety is 2.", "= 6 * 12 kN"), ("Now each row carries 12 kN. The factor of safety is 2.", "= 2 * 12 kN"),
                        ("Now each row carries 12 kN. The factor of safety is 2.", "= 2 * 3 * 12 kN")):
        assert not bolted(words, said("applied.force", load), two, table=LATER["single"]).ok, (words, load)


@pytest.mark.parametrize("words", ["Now each of the six bolts carries 12 kN.", "Now each bolt carries 12 kN, and there are 6 bolts.", "Now each bolt carries 12 kN, and there are six.", "Now the 6 bolts carry 12 kN each."])
def test_the_number_of_bolts_written_beside_their_load_is_no_factor(words):
    out = bolted(words, said("applied.force", "= 6 * 12 kN"), table=LATER["single"])
    assert out.ok and not out.unread, (out.reasons, out.unread)


# ---- a load asked of one bolt or row is that one's (ADR-0236 amendment 21); of the joint under a load, or of another size or number of bolts, it is the joint's
ASKED_OF_ONE = [
    "Does each bolt hold 10 kN in this joint?", "Does each bolt hold 10 kN in all load cases?",
    "Does each bolt hold 10 kN?", "Is each bolt strong enough for 10 kN?", "Can one bolt take 10 kN?", "Can a bolt take 10 kN?", "Will any one bolt carry 10 kN?",
    "Could a single bolt survive 10 kN?", "Can each of the bolts take 10 kN?", "Can each of the four bolts hold 10 kN?", "Does each M8 bolt hold 10 kN?", "Can each titanium bolt take 10 kN?",
    "Does each fastener hold 10 kN?", "Does each rivet stand 10 kN?", "Can each bolt really take 10 kN?", "Can each bolt safely take 10 kN?", "Is each bolt able to carry 10 kN?",
    "Is each bolt good for 10 kN?", "Is one bolt fine with 10 kN?", "Does each bolt in the joint hold 10 kN?", "Does each row hold 10 kN?", "Can one row take 10 kN?",
    "Can each bolt hold up to 10 kN?", "Does each bolt hold a load of 10 kN?", "Does the bolt hold 10 kN?", "Won't each bolt hold 10 kN?", "Can each bolt cope with 10 kN?",
    "Swap nothing, does each bolt hold 10 kN?", "Tell me, can each bolt take 10 kN?", "Can each single bolt withstand 10 kN of shear?", "Is each bolt up to 10 kN?",
    "Does each bolt manage 10 kN?", "Can each bolt be loaded with 10 kN?", "Can each bolt be loaded to 10 kN?", "Does each bolt have to carry 10 kN?", "Is 10 kN too much for each bolt?",
    "Is 10 kN ok for one bolt?", "Can 10 kN go through each bolt?", "Can I put 10 kN on each bolt?", "Can we hang 10 kN on one bolt?", "Which bolt fails if each holds 10 kN?",
    "Does each bolt withstand 10 kN before it shears?", "How well does each bolt hold 10 kN?", "Will each bolt be able to hold 10 kN?", "Would one bolt alone hold 10 kN?",
    "Does each hold 10 kN?", "Do they each hold 10 kN?", "Do the bolts hold 10 kN apiece?", "Can every one of the bolts hold 10 kN?", "Can each bolt's shank take 10 kN?",
    "Does each bolt hole hold 10 kN?",
]
ASKED_OF_THE_JOINT = [
    "Does each bolt hold a joint load of 10 kN?", "Does each bolt hold a total load of 10 kN?", "Does each bolt hold 10 kN in all?",
    "Do the bolts hold 10 kN?", "Can the bolts take 10 kN?", "Does each bolt hold at 10 kN?", "Does each bolt hold under 10 kN?", "Does each bolt hold when the joint carries 10 kN?",
    "Does each bolt survive with 10 kN on the joint?", "Does each bolt hold 10 kN on the joint?", "Is each bolt ok at 10 kN?", "Can one bolt fewer carry 10 kN?",
    "Would a bigger bolt carry 10 kN?", "Can one more bolt help at 10 kN?", "Does the joint hold 10 kN?", "Can the bolted joint take 10 kN?", "Can the bolt group take 10 kN?",
    "Does the bolt pattern hold 10 kN?", "Which bolt carries most of the 10 kN?", "What does each bolt carry at 10 kN?", "Would one bolt less still hold 10 kN?",
    "Would a 10 mm bolt hold 10 kN?", "Would an M10 bolt size carry 10 kN?", "Do all the bolts together hold 10 kN?", "Does it hold 10 kN with one bolt lost?",
    "Can the joint take 10 kN if one bolt is missing?", "Does the end bolt fail at 10 kN?", "Is the worst bolt safe at 10 kN?", "Will titanium bolts hold 10 kN?",
    "Would steel bolts take 10 kN?", "Are the bolts strong enough for 10 kN?", "Is the joint fine with 10 kN?", "Can a joint with one bolt per row take 10 kN?",
    "Does each bolt take its share of 10 kN?", "How much of 10 kN does each bolt take?",
]


@pytest.mark.parametrize("words", ASKED_OF_ONE)
def test_a_load_asked_of_one_bolt_or_row_is_not_taken_as_the_whole_joints(words):
    assert on(FOUR, words) != "whole"


@pytest.mark.parametrize("words", ASKED_OF_THE_JOINT)
def test_a_question_about_the_bolts_under_the_joints_load_is_answered_with_no_question(words):
    assert on(FOUR, words) == "whole"


@pytest.mark.parametrize("words", ["Does each bond hold 10 kN?", "Can one strap take 10 kN?", "Is each bond line fine with 10 kN?", "Does the top strap hold 10 kN?", "Does each side hold 10 kN?", "Can either strap carry 10 kN?"])
def test_a_load_asked_of_one_strap_or_bond_is_not_taken_as_the_whole_joints(words):
    assert on(LAP, words, bonded=True) != "whole"


@pytest.mark.parametrize("words", ["Do the bonds hold 10 kN?", "Does the bond hold 10 kN?", "Does the adhesive hold 10 kN?", "Does each bond hold at 10 kN?", "Do the straps hold 10 kN?", "Does each strap hold 10 kN on the joint?"])
def test_a_question_about_the_bond_under_the_joints_load_is_answered_with_no_question(words):
    assert on(LAP, words, bonded=True) == "whole"
