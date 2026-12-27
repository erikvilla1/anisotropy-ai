"""What a load of a message is on, in the plans of a bolted and of a bonded joint (ADR-0236 amendment 12, ADR-0184 amendment 53): made-up messages. One bolt's, one row's or one strap's load is never taken as the
whole joint's: clear words send the plan back, open ones are asked of the engineer, and a load on the whole joint is answered with no question."""

import pytest
from anisotropy_api import bolted_planner as bp
from anisotropy_api import joint_planner as jp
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
    "The bolt joint takes 10 kN", "10 kN on the bolt group", "10 kN on the bolted joint", "10 kN through the bolt row", "The plate with a hole carries 10 kN",
    "The skin has a hole, and it carries 10 kN", "The plate behind the bolt carries 10 kN", "10 kN on the plates", "The plates carry 10 kN each",
    "Two plates lapped by four bolts, 10 kN on each plate", "Two outer plates take 10 kN each", "10 kN in each plate", "10 kN at each end", "10 kN pulls at both ends",
    "A total of 10 kN on each bolt group", "10 kN in total through the bolts", "The load is 10 kN", "Load 10 kN, each bolt 8 mm", "Load 10 kN; each bolt 8 mm", "10 kN, 8 mm bolts, 30 mm apart",
    "A 10 kN load with rows 25 mm apart", "Do the bolts hold 10 kN", "Will each bolt hold at 10 kN", "Does each bolt hold 10 kN", "Does every bolt hold at 10 kN",
    "Is each bolt strong enough for 10 kN", "Is each bolt ok at 10 kN", "10 kN applied; what is the load per bolt", "What's the load per bolt at 10 kN", "What is the load per bolt for 10 kN",
    "What's the bolt load at 10 kN", "Bolt loads for 10 kN", "The bolt loads at 10 kN, please", "I need the bolt loads for 10 kN", "Load per bolt at 10 kN", "Load on each bolt under 10 kN",
    "Share of each bolt at 10 kN", "The bolts are loaded in shear by 10 kN", "A 10 kN pull is carried by four bolts", "Four bolts take 10 kN", "A row of bolts carries 10 kN",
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
    "The load the bolts carry is 10 kN", "10 kN goes through the bolts", "10 kN goes through the holes", "10 kN is carried through the row of bolts", "Tell me each bolt's load at 10 kN",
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
    assert unclear.ok and unclear.question == "Is 12 kN the load on the whole joint, all 6 bolts together, or on each row?" and not unclear.steps  # asked at once, with no second try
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
    assert "the load on each bolt" in " ".join(compared.reasons)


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
