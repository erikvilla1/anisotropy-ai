"""What the words beside a number say it is (ADR-0236 amendment 7): the sizes bolts are named by, a value stated for the wrong part, a load that is not
worked here, and the values a message gives that nothing used. The fault each case holds is one a plan written by hand passed with on 2026-12-26. Every joint
and number here is our own."""

import pytest

from anisotropy_api import account
from anisotropy_api import bolted_planner as bp
from anisotropy_api.bolted_words import HELD_ALREADY, NO_FACTOR, NOT_USED, PUSH_ASKED, SIDE_ASKED, factor_written, left_over, misread, not_worked, said_left, written_in
from anisotropy_api.numbers_read import fastener_sizes, inch_marks, metric_threads
from anisotropy_api.planner import decimal_points

from test_bolted_planner import plan, said, step


def read(sentence: str) -> str:
    """The sentence as the bolted joint's model is shown it, and as its checks read it (`make_bolted_plan`)."""
    return inch_marks(fastener_sizes(decimal_points(sentence)))


def checked(sentence: str, stated: list, asks: str = "failure", table: dict | None = None, extra=()):
    sentence = read(sentence)
    question = [part.strip() for part in sentence.split(". ") if part.strip().endswith("?")][-1]
    return bp.check_bolted_plan(plan(step("describe", sentence.split(". ")[0], stated, not table), *(extra or [step("answer", question, question=question, asks=asks)])), sentence, table or {})


# ------------------------------------------------------------------------------------------------------------------ sizes by name

@pytest.mark.parametrize("written, shown", [
    ("one row of 1/4-20 bolts", "one row of 0.25 in bolts"), ("5/16-18 UNC bolts", "0.3125 in UNC bolts"), ("quarter inch bolts", "0.25 in bolts"),
    ("a quarter-inch bolt", "a 0.25 in bolt"), ("three-eighths inch bolts", "0.375 in bolts"), ("half an inch thick", "0.5 in thick"),
    ("a quarter of an inch from the end", "0.25 in from the end"), ("one and a half inches wide", "1.5 in wide"), ('1/4" bolts', "0.25 in bolts"),
    ("3/16 rivets 1 in apart", "0.1875 in rivets 1 in apart"), ("#10-32 screws", "0.19 in screws"), ("three diameters to the end", "3 diameters to the end"),
    ("two and a half bolt diameters", "2.5 bolt diameters"),
    # what may mean two things, or is no size, stays as it is written
    ("three quarter inch bolts", "three quarter inch bolts"), ("2 1/4 bolts", "2 1/4 bolts"), ("bolts of two diameters", "bolts of two diameters"),
    ("the #3 bolt", "the #3 bolt"), ("0/90 plies", "0/90 plies"), ("a third of the bolts", "a third of the bolts")])
def test_a_bolt_named_by_its_size_is_read_as_a_length(written, shown):
    assert read(written) == shown
    assert read(shown) == shown  # and reading it twice changes nothing


@pytest.mark.parametrize("written", ["M8", "M8x1.25", "M8 x 1.25 x 30", "M8×30", "M8-1.25", "M8s"])
def test_a_metric_thread_is_its_diameter_whatever_follows_it(written):
    ask = f"Two 5 mm plates lapped with one row of {written} bolts, 40 mm apart across the load. The plates take 800 MPa in bearing, the bolts 600 MPa in shear. What load does it fail at?"
    for value, unit in (("8", "mm"), ("8", ""), ("M8", "")):
        out = checked(ask, [said("shear", "single"), said("members.all.thickness", "5", "mm"), said("rows.count", "one"), said("bolt.diameter", value, unit), said("layout.pitch", "40", "mm"),
                            said("members.all.bearing_strength", "800", "MPa"), said("bolt.shear_strength", "600", "MPa")])
        assert out.reasons == []
        assert next(e for e in out.steps[0]["change"]["stated"] if e["path"] == "bolt.diameter") == {"path": "bolt.diameter", "value": 8.0, "unit": "mm"}


def test_what_is_no_thread_is_not_read_as_one():
    assert metric_threads("IM7 plies at M20 MPa, 8 mm bolts") == []
    assert metric_threads("M6, M8 or M10") == [6.0, 8.0, 10.0]
    _, reasons = bp._stated([said("bolt.diameter", "10", "mm")], "one M8 bolt")
    assert reasons  # another size than the thread's is still not the sentence's


def test_a_hole_is_worked_from_the_threads_size():
    entries, reasons = bp._stated([said("bolt.hole_diameter", "=8 mm + 0.5 mm", "")], "M8 bolts in holes 0.5 mm larger")
    assert reasons == [] and entries[0]["value"] == pytest.approx(8.5)


def test_each_in_the_first_row_is_no_load_per_inch():
    """"5 kN each in the first row" was read as 5 kN/in, and the right plan sent back."""
    ask = ("The bolts of two rows carry 5 kN each in the first row and 3 kN each in the second, one 6 mm bolt in each row. The plate is 4 mm thick, 60 mm wide and "
           "500 MPa in bearing. What is the margin of safety?")
    out = checked(ask, [said("rows.count", "two"), said("rows.all.bolts", "one"), said("rows.1.bolt_load", "5", "kN"), said("rows.2.bolt_load", "3", "kN"), said("bolt.diameter", "6", "mm"),
                        said("members.inner.thickness", "4", "mm"), said("layout.width", "60", "mm"), said("members.inner.bearing_strength", "500", "MPa")])
    assert out.reasons == []


# ----------------------------------------------------------------------------------------------------- how many bolts, for a total load

LAP = "Two 5 mm aluminium plates lapped, 150 mm wide, joined by one row of 6 mm bolts in single shear, 600 MPa in shear. It has to carry 40 kN. How many bolts do I need?"


def test_how_many_bolts_carry_a_total_load():
    """40 kN on 6 mm bolts of 600 MPa, 16.96 kN each: three carry it."""
    question = "How many bolts do I need?"
    out = checked(LAP, [said("shear", "single"), said("members.all.thickness", "5", "mm"), said("members.all.material", "metal"), said("layout.width", "150", "mm"), said("rows.count", "one"),
                        said("bolt.diameter", "6", "mm"), said("bolt.shear_strength", "600", "MPa"), said("applied.force", "40", "kN")],
                  extra=[step("compare", question, [said("rows.all.bolts", "needed")], question=question)])
    assert out.reasons == []
    done = bp.worked({}, out.steps)
    assert done["table"]["rows"][0]["bolts"] == 3


# ----------------------------------------------------------------------------------------------------- a value under the wrong name

@pytest.mark.parametrize("sentence, stated, why", [
    # a load on each bolt as the whole joint's: 5 bolts of 9 kN were answered with a margin of 8.41 where 0.88 is right
    ("Five bolts in a row and each bolt carries 9 kN", [("applied.force", 9, "kN"), ("rows.count", 1, None), ("rows.all.bolts", 5, None)], "the load on each bolt"),
    ("Two rows with 9 kN per bolt", [("applied.force", 9, "kN"), ("rows.count", 2, None)], "the load on each bolt"),
    ("Two rows with 90 kN in total", [("rows.all.bolt_load", 90, "kN"), ("rows.count", 2, None)], "written as a total"),
    ("one row of 9 mm holes", [("bolt.diameter", 9, "mm")], "the holes' diameter"),
    ("8 mm bolts, 30 mm clear between the holes", [("layout.pitch", 30, "mm")], "clear distance"),
    ("20 mm from the hole edge to the plate end", [("layout.edge_distance", 20, "mm")], "from the hole's edge"),
    ("The plates take 440 MPa in tension and 800 MPa in bearing", [("members.all.tension_strength", 800, "MPa"), ("members.all.bearing_strength", 440, "MPa")], "written as in bearing"),
    ("Ftu = 64 ksi, Fbru = 120 ksi", [("members.all.tension_strength", 120, "ksi")], "written as in bearing"),
    ("The plates take 300 MPa in compression", [("members.all.tension_strength", 300, "MPa")], "written as in compression"),
    ("Bolts at 30 mm pitch, rows 25 mm apart", [("layout.pitch", 25, "mm"), ("rows.all.spacing", 30, "mm")], "the spacing between the rows"),
    ("Pitch 40 mm, 24 mm to the ends", [("layout.pitch", 24, "mm"), ("layout.edge_distance", 40, "mm")], "the distance to an end"),
    ("The plates have a modulus of 71 GPa and titanium bolts join them", [("bolt.modulus", 71, "GPa")], "the plates' modulus"),
    ("The bolts take 610 MPa in shear", [("members.all.shear_strength", 610, "MPa")], "the bolts' shear strength"),
    ("A joint in double shear", [("shear", "single", None)], "double shear, not single"),
    ("A plate 6 mm thick", [("members.inner.half_thickness", 6, "mm")], "no half of a thickness"),
    ("3 rows of 4 bolts", [("rows.count", 4, None), ("rows.all.bolts", 3, None)], "3 rows of 4"),
    ("6 bolts of 10 mm hold it", [("rows.count", 6, None), ("rows.all.bolts", 2, None)], "are 12"),
    ("two lines of three along the pull", [("rows.count", 2, None), ("rows.all.bolts", 3, None)], "2 lines of 3"),
    ("5 rows of 6 mm bolts", [("rows.count", 6, None)], "no count")])
def test_a_value_the_words_say_is_another_is_refused(sentence, stated, why):
    reasons = misread([{"path": path, "value": value, "unit": unit} for path, value, unit in stated], read(sentence))
    assert reasons and why in " ".join(reasons)


@pytest.mark.parametrize("sentence, stated", [
    ("Strengths in tension, bearing and shear of 440, 800 and 260 MPa", [("members.all.tension_strength", 440, "MPa"), ("members.all.bearing_strength", 800, "MPa"), ("members.all.shear_strength", 260, "MPa")]),
    ("Tension strength 440 MPa, take bearing as the same", [("members.all.tension_strength", 440, "MPa"), ("members.all.bearing_strength", 440, "MPa")]),
    ("Six 8 mm bolts in 3 rows, 30 mm apart", [("rows.count", 3, None), ("rows.all.bolts", 2, None), ("bolt.diameter", 8, "mm"), ("layout.pitch", 30, "mm")]),
    ("What does each bolt carry at 9 kN with two rows", [("applied.force", 9, "kN"), ("rows.count", 2, None)]),
    ("8 mm bolts in 8 mm holes", [("bolt.diameter", 8, "mm")]), ("M8 bolts and plates 8 mm thick", [("bolt.diameter", 8, "mm")]),
    ("One bolt in a strip 40 mm wide", [("layout.pitch", 40, "mm")]), ("Everything is steel of 205 GPa", [("bolt.modulus", 205, "GPa"), ("members.all.modulus", 205, "GPa")]),
    ("Steel plates of 205 GPa and steel bolts", [("bolt.modulus", 205, "GPa")]), ("Rows at 25 mm pitch", [("rows.all.spacing", 25, "mm")]),
    ("two rows of 5 mm bolts", [("rows.count", 2, None), ("bolt.diameter", 5, "mm")]), ("30 mm apart both ways", [("layout.pitch", 30, "mm"), ("rows.all.spacing", 30, "mm")])])
def test_a_value_the_words_do_not_speak_against_stands(sentence, stated):
    assert misread([{"path": path, "value": value, "unit": unit} for path, value, unit in stated], read(sentence)) == []


# a load on each bolt, or on each row, and a load on the whole joint, on two rows of two bolts
ON_ONE = [
    "Each of four bolts carries 10 kN", "10 kN goes into each hole", "Every one of the bolts sees 10 kN", "Every bolt sees 10 kN",
    "Any one of the four bolts takes 10 kN", "The load per fastener comes to 10 kN", "Four bolts, 10 kN each", "Four bolts carrying 10 kN apiece",
    "Four bolts at 10 kN each", "Four bolts (10 kN each)", "Four bolts are loaded to 10 kN each", "10 kN for every bolt", "10 kN each on four bolts",
    "The four bolts each carry 10 kN", "The bolts are each loaded to 10 kN", "Each hole passes 10 kN", "At every hole 10 kN is passed",
    "The individual bolt load is 10 kN", "Bolt load 10 kN", "A bolt load of 10 kN", "A 10 kN bolt load", "10 kN/bolt", "10 kN / bolt", "10 kN per bolt",
    "10 kN per 8 mm bolt", "10 kN per steel fastener", "A load of 10 kN on each of the four bolts", "10 kN on each of the bolts",
    "10 kN passes through every fastener", "10 kN of shear at each rivet", "Each bolt feels 10 kN", "Each bolt is under 10 kN", "Each bolt has 10 kN on it",
    "Each bolt has to carry 10 kN", "Each 8 mm bolt must carry a load of 10 kN", "Each single bolt will transfer about 10 kN",
    "For each bolt the load is 10 kN", "On each bolt there is 10 kN", "Each bolt, an 8 mm one, carries 10 kN", "Each bolt, 8 mm in diameter, carries 10 kN",
    "The most loaded bolt carries 10 kN", "The bolt carries 10 kN", "The load on the critical fastener is 10 kN", "The load on one bolt is 10 kN",
    "Load on a bolt: 10 kN", "10 kN on one bolt", "10 kN on a single bolt", "10 kN through any one bolt", "One single bolt takes 10 kN",
    "Each bolt carries 10 kN of the total 40 kN", "Does it hold if each bolt carries 10 kN", "What is the margin if each of four bolts takes 10 kN",
    "What is the margin with 10 kN on each bolt", "Which plate fails first when every fastener transfers 10 kN", "Load: 10 kN per fastener",
    "Loaded with 10 kN per bolt", "Suppose each bolt gets 10 kN", "Each bolt gets a 10 kN pull", "Each pin reacts 10 kN",
    "A force of 10 kN acts on every bolt", "10 kN is what each bolt carries", "10 kN is the load on each bolt", "10 kN is each bolt's load",
    "Each bolt's load is 10 kN", "Each bolt load is 10 kN", "Each fastener's share is 10 kN", "Each bolt works at 10 kN", "Each bolt must resist 10 kN",
    "Each bolt in the joint carries 10 kN", "Each bolt of the lap takes 10 kN", "Each bolt in each row takes 10 kN", "All bolts carry 10 kN each",
    "Both bolts take 10 kN each", "Both bolts of a row take 10 kN each", "Each of the two rows carries 10 kN", "10 kN on each row", "10 kN per row",
    "Every row takes 10 kN", "Two rows of 2 bolts, each row carrying 10 kN", "Two rows, 10 kN each", "Two rows of bolts at 10 kN each",
    "Two rows of two bolts take 10 kN each", "Load per bolt: 10 kN", "Load on each bolt: 10 kN", "Load per bolt = 10 kN", "Force per bolt 10 kN",
    "Shear per fastener is 10 kN", "Bolt load: 10 kN", "Load per bolt is 10 kN", "Load on one fastener: 10 kN",
    "Assume every one of the four fasteners is subjected to 10 kN", "It puts 10 kN on every one of the four bolts", "10 kN acts on each fastener",
    "We measured 10 kN at every bolt", "We see 10 kN in every bolt", "Every fastener location sees 10 kN", "Each of the rivets is loaded with 10 kN",
    "Each of these bolts is designed for 10 kN", "Each of the four M8 bolts carries a shear load of 10 kN", "The shear force on every bolt is 10 kN",
    "The shear in each bolt is 10 kN", "The force through each hole is 10 kN", "Each hole is loaded by 10 kN", "The bearing load at each hole is 10 kN",
    "All four bolts carry 10 kN apiece", "The bolts take 10 kN each", "The bolts see a load of 10 kN each", "Each one of the bolts must hold 10 kN",
    "A load of 10 kN per bolt acts on the joint", "The joint has a load of 10 kN per bolt", "The joint is loaded to 10 kN per bolt",
    "With a load of 10 kN per bolt, does it hold", "Does it hold 10 kN per bolt", "Can it carry 10 kN per bolt", "Does it hold with 10 kN on every bolt",
    "Does the joint survive 10 kN on each bolt", "Will it take 10 kN at each hole", "Is it safe at 10 kN per fastener", "10 kN per bolt is applied",
    "The applied load is 10 kN per bolt", "Applied: 10 kN/fastener", "P = 10 kN per bolt", "Pbolt load 10 kN per bolt", "10 kN per bolt location",
    "10 kN each bolt", "Each bolt: 10 kN", "Per bolt: 10 kN", "Per bolt we have 10 kN", "Per fastener the load is 10 kN", "Now every bolt has to take 10 kN",
    "Say the worst bolt sees 10 kN", "The first bolt takes 10 kN", "A single fastener carries 10 kN", "There is 10 kN on each of the holes",
    "Each of the 4 bolts is carrying 10 kN", "Each bolt sees a shear of 10 kN and the plates pull apart", "Every pin is to transfer 10 kN"]
ON_ALL = [
    "The joint carries 10 kN", "The bolts carry 10 kN", "The four bolts together carry 10 kN", "Four bolts of 8 mm each carry 10 kN",
    "Four bolts, 8 mm each, carry 10 kN", "What does each bolt carry at 10 kN", "What load does each bolt carry under 10 kN",
    "With 10 kN on it, what does each bolt carry", "With 10 kN what does each bolt carry", "How much of the 10 kN does each bolt carry",
    "How much of the 10 kN goes to each bolt", "How is 10 kN shared by each bolt", "10 kN is shared equally by each bolt", "10 kN is split over the bolts",
    "Find the load on each bolt for 10 kN", "Find the load on each bolt under 10 kN", "Find what each bolt carries under 10 kN",
    "Find what each bolt carries at 10 kN", "Find what each bolt carries with 10 kN on the joint",
    "Give the load on each bolt when the joint is pulled with 10 kN", "The joint has a bolt in each hole and carries 10 kN",
    "10 kN on the joint with an 8 mm bolt in each hole", "10 kN on the joint with 8 mm bolts in each hole", "10 kN through two bolts in each row",
    "Two bolts in each row carry 10 kN", "Two bolts in each row under 10 kN", "Two bolts per row carry 10 kN", "With 2 bolts per row it carries 10 kN",
    "Two rows with two bolts in each and 10 kN on it", "Two rows of 2 bolts each carry 10 kN", "Two rows, 2 bolts each, 10 kN on the joint",
    "Each bolt is steel in a joint under 10 kN", "Each bolt is 8 mm in a joint under 10 kN", "Each bolt is 8 mm under 10 kN",
    "Each bolt is titanium under 10 kN", "Each hole is 8.5 mm at 10 kN", "Each bolt takes its share of 10 kN", "Each bolt takes a quarter of the 10 kN",
    "Each bolt shares 10 kN with the others", "The bolt pattern carries 10 kN", "The bolt group takes 10 kN", "The bolted joint carries 10 kN",
    "The bolt joint takes 10 kN", "10 kN on the bolt group", "10 kN on the bolted joint", "10 kN through the bolt row", "The plate with a hole carries 10 kN",
    "The skin has a hole, and it carries 10 kN", "The plate behind the bolt carries 10 kN", "10 kN on the plates", "The plates carry 10 kN each",
    "Two plates lapped by four bolts, 10 kN on each plate", "Two outer plates take 10 kN each", "10 kN in each plate", "10 kN at each end",
    "10 kN pulls at both ends", "A total of 10 kN on each bolt group", "10 kN in total through the bolts", "The load is 10 kN", "Load 10 kN, each bolt 8 mm",
    "Load 10 kN; each bolt 8 mm", "10 kN, 8 mm bolts, 30 mm apart", "A 10 kN load with rows 25 mm apart", "Do the bolts hold 10 kN",
    "Will each bolt hold at 10 kN", "Does each bolt hold 10 kN", "Does every bolt hold at 10 kN", "Is each bolt strong enough for 10 kN",
    "Is each bolt ok at 10 kN", "10 kN applied; what is the load per bolt", "What's the load per bolt at 10 kN", "What is the load per bolt for 10 kN",
    "What's the bolt load at 10 kN", "Bolt loads for 10 kN", "The bolt loads at 10 kN, please", "I need the bolt loads for 10 kN", "Load per bolt at 10 kN",
    "Load on each bolt under 10 kN", "Share of each bolt at 10 kN", "The bolts are loaded in shear by 10 kN", "A 10 kN pull is carried by four bolts",
    "Four bolts take 10 kN", "A row of bolts carries 10 kN", "How many bolts for 10 kN", "Can one bolt fewer carry 10 kN",
    "If one bolt is lost does it carry 10 kN", "If one bolt breaks the rest carry 10 kN", "With one bolt missing it carries 10 kN",
    "A bolt every 30 mm and 10 kN on it", "A bolt every 30 mm carries 10 kN", "The hole at each bolt is 9 mm and it takes 10 kN", "Load on the joint: 10 kN",
    "Load: 10 kN", "Four bolts: 10 kN", "Load per bolt for 10 kN", "Load per bolt at 10 kN, please", "Two bolts in each row: 10 kN",
    "Each bolt: 8 mm. Load: 10 kN", "Bolts: 8 mm each. Load: 10 kN", "Bolts 8 mm each, load 10 kN", "Four bolts, 8 mm each, 10 kN",
    "Each bolt is 8 mm, the load is 10 kN", "Each bolt is 8 mm and the load is 10 kN", "I want the load on each bolt at 10 kN",
    "Each bolt fits its hole and 10 kN pulls the joint", "The bolt holes are 9 mm and it carries 10 kN",
    "The end bolt is 20 mm from the edge and the joint takes 10 kN", "The four 8 mm bolts carry 10 kN between them", "10 kN is what the four bolts carry",
    "The joint has to carry 10 kN with every bolt in place", "Every bolt is tight and the joint carries 10 kN",
    "Each bolt is an M8, and 10 kN pulls on the plates", "One bolt at each corner and 10 kN on the plate", "There is one bolt at each corner under 10 kN",
    "The bolts sit 30 mm from each other and carry 10 kN", "Each row has two bolts and the load is 10 kN", "Each row has two bolts, 10 kN on the joint",
    "10 kN on a joint with 2 bolts in each of its rows", "Four bolts resist 10 kN", "Four rivets share 10 kN", "I load the joint to 10 kN",
    "The lug is pulled by 10 kN", "We put 10 kN on the joint, how much does each bolt see", "The load on the bolts is 10 kN",
    "The force on the bolts is 10 kN", "Load on the bolt group: 10 kN", "The load the bolts carry is 10 kN", "10 kN goes through the bolts",
    "10 kN goes through the holes", "10 kN is carried through the row of bolts", "Tell me each bolt's load at 10 kN",
    "Tell me the load in each bolt under 10 kN", "Show how each bolt is loaded at 10 kN", "Work out what every bolt sees at 10 kN",
    "What is the shear stress in each bolt at 10 kN", "What's the bearing stress at each hole for 10 kN", "Compute the margin of each bolt at 10 kN",
    "What margin has each bolt at 10 kN", "Bearing stress at each hole under 10 kN", "Margin of each bolt at 10 kN", "The stress in each bolt at 10 kN",
    "Load share of each bolt with 10 kN on the joint", "Check each bolt at 10 kN", "Check every bolt for 10 kN", "Check the joint at 10 kN and each bolt",
    "Size the bolt for 10 kN", "Pick a bolt for 10 kN", "Pick the bolt that carries 10 kN", "Would a bigger bolt carry 10 kN",
    "Which bolt fails first at 10 kN", "Does the first bolt fail at 10 kN", "Does the bolt shear at 10 kN", "Is the bolt strong enough at 10 kN",
    "The bolt shears before the plate, at 10 kN on the joint", "The bolt is steel, 10 kN on the joint", "A bolt joins them and carries 10 kN",
    "The bolt size is 8 mm and the load 10 kN", "The hole is 8 mm and the load 10 kN", "The bolt spacing is 30 mm, the pull 10 kN",
    "Each plate is pulled by 10 kN", "Each side is pulled by 10 kN"]


@pytest.mark.parametrize("words", [*ON_ONE, *ON_ALL])
def test_a_load_on_each_bolt_is_told_from_the_whole_joints(words):
    reasons = misread([{"path": path, "value": value, "unit": unit} for path, value, unit in (("applied.force", 10, "kN"), ("rows.count", 2, None), ("rows.all.bolts", 2, None))], read(words + "."))
    assert any("written as the load on each" in reason for reason in reasons) is (words in ON_ONE)


def test_a_load_on_each_bolt_of_a_joint_that_holds_a_load_is_worked_as_the_whole():
    """40 kN held on four bolts, then 12 kN on each: 12 kN was taken for the whole load, a quarter of the 48 kN there are."""
    ask = "Two rows of 2 bolts of 10 mm lap two 5 mm plates in single shear, 60 mm wide. The bolts take 400 MPa in shear and the plates 800 MPa in bearing. It carries 40 kN. "
    joint = [said("shear", "single"), said("rows.count", "two"), said("rows.all.bolts", "2"), said("bolt.diameter", "10", "mm"), said("members.all.thickness", "5", "mm"), said("layout.width", "60", "mm"),
             said("bolt.shear_strength", "400", "MPa"), said("members.all.bearing_strength", "800", "MPa"), said("applied.force", "40", "kN")]
    question = "Does it hold?"
    answer = step("answer", question, question=question, asks="failure")
    held = worked(bp.check_bolted_plan(plan(step("describe", ask.split(". ")[0], joint, True), answer), read(ask + question), {}))["table"]
    then = "Now each of the bolts carries 12 kN. "
    change = lambda value, unit: bp.check_bolted_plan(plan(step("describe", then.split(". ")[0], [said("applied.force", value, unit)]), answer), read(then + question), held)  # noqa: E731
    assert "the number of bolts times it" in " ".join(change("12", "kN").reasons)
    assert bp.worked(held, change("= 4 * 12 kN", "").steps)["table"]["applied"]["force"] == 48000
    pick = "Would 10 or 12 kN on every fastener hold?"
    compared = lambda *values: bp.check_bolted_plan(plan(step("describe", ask.split(". ")[0], joint, True), step("compare", pick, [said("applied.force", v, u) for v, u in values], question=pick)), read(ask + pick), {})  # noqa: E731
    assert "the load on each bolt" in " ".join(compared(("10", "kN"), ("12", "kN")).reasons)
    assert not compared(("= 4 * 10 kN", ""), ("= 4 * 12 kN", "")).reasons


# --------------------------------------------------------------------------------------------------------------- a load not worked here

@pytest.mark.parametrize("sentence, asked", [
    ("The joint is in compression at 40 kN.", PUSH_ASKED), ("40 kN pushes the plates together.", PUSH_ASKED),
    ("The 9 kN load acts 150 mm to the side of the bolts.", SIDE_ASKED), ("An eccentric load of 9 kN.", SIDE_ASKED),
    ("The compressive yield strength is 300 MPa.", None), ("There is no compression here.", None), ("Can I push it to 40 kN?", None), ("It is pulled to 40 kN.", None),
    ("The force is 20 kN and it is 20 mm from the bolts to the end.", None),
    # asked back, and answered: the page sends the answer after the sentence it completes
    ("The joint is in compression at 40 kN. Yes", None), ("The joint is in compression at 40 kN. Work it in tension instead.", None)])
def test_a_load_that_is_not_worked_is_asked_about(sentence, asked):
    assert (not_worked(sentence) or (None, None))[1] == asked


def test_a_pushed_joint_is_never_answered_as_a_pulled_one():
    ask = "Two 5 mm plates lapped with one row of 8 mm bolts 40 mm apart, 800 MPa in bearing, bolts 600 MPa in shear, under a compressive load. What load does it fail at?"
    out = checked(ask, [said("members.all.thickness", "5", "mm"), said("bolt.diameter", "8", "mm"), said("layout.pitch", "40", "mm"), said("members.all.bearing_strength", "800", "MPa"), said("bolt.shear_strength", "600", "MPa")])
    assert out.reasons and out.asking == PUSH_ASKED and not out.steps


# --------------------------------------------------------------------------------------------------------------- values nothing used

BARE = [said("shear", "single"), said("members.all.thickness", "5", "mm"), said("rows.count", "one"), said("bolt.diameter", "8", "mm"), said("layout.pitch", "40", "mm"),
        said("members.all.bearing_strength", "800", "MPa"), said("bolt.shear_strength", "600", "MPa")]


@pytest.mark.parametrize("more, listed", [
    ("The plates take 260 MPa in shear", "The plates take 260 MPa in shear"), ("It runs at 80 °C", "It runs at 80 °C"),
    ("The plates carry 60 MPa", "The plates carry 60 MPa"), ("The sheets are aluminium", None), ("The plates are 5 mm thick", None), ("They are 0.5 cm thick", None)])
def test_a_value_nothing_used_is_listed(more, listed):
    ask = f"Two 5 mm plates lapped in single shear with one row of 8 mm bolts, 40 mm apart. 800 MPa in bearing for the plates, 600 MPa in shear for the bolts. {more}. What load does it fail at?"
    out = checked(ask, BARE)
    assert out.reasons == []
    assert out.unread == ([] if listed is None else [{"quote": listed, "reason": NOT_USED}])


FACTORED = ("Three rows of 7 mm bolts lap two 4 mm plates, 3 bolts across each row, single shear. Each bolt carries 6 kN. The bolts take 610 MPa in shear and the plates 700 MPa in bearing{0}. "
            "Does it hold?")
LAPPED = [said("shear", "single"), said("members.all.thickness", "4", "mm"), said("rows.count", "3"), said("rows.all.bolts", "3"), said("bolt.diameter", "7", "mm"),
          said("members.all.bearing_strength", "700", "MPa"), said("bolt.shear_strength", "610", "MPa")]


SF = "safety.factor"


def worked(out, table=None):
    assert out.reasons == [], out.reasons
    return bp.worked(table or {}, out.steps)


def test_a_factor_of_safety_is_a_value_of_the_joint_and_not_put_into_the_load():
    """The load stays the one stated and the engine works the margin with the factor (the paid check of 2026-12-27, in numbers of our own)."""
    ask = FACTORED.format(", with a safety factor of 1.6")
    for more in ([], [said(SF, "1.6")]):  # worked into the load it is sent back, whether the factor is stated beside it or not
        times = checked(ask, [*LAPPED, said("rows.all.bolt_load", "= 1.6 * 6 kN", ""), *more])
        assert len(times.reasons) == 1 and "the factor once, as safety.factor" in times.reasons[0]
    out = checked(ask, [*LAPPED, said("rows.all.bolt_load", "6", "kN"), said(SF, "1.6")])
    done = worked(out)
    alone = bp.worked({}, checked(ask, [*LAPPED, said("rows.all.bolt_load", "6", "kN")]).steps)["report"]
    assert out.unread == [] and done["table"]["safety"] == {"factor": 1.6}
    report = done["report"]
    assert {k: v for k, v in report.items() if k not in ("safety", "unchecked")} == {k: v for k, v in alone.items() if k != "unchecked"} and "safety" not in alone
    assert report["safety"]["margin"] == pytest.approx((report["failure"]["margin"] + 1) / 1.6 - 1) and report["safety"]["kept"] == (report["safety"]["margin"] >= 0)


ONE = "One 10 mm bolt laps two 5 mm plates in single shear, 60 mm wide. The bolt takes 400 MPa in shear and the plates 800 MPa in bearing and 500 MPa in tension. There is no stress concentration. It carries 25 kN{0}. Does it hold?"
ONE_IS = [said("shear", "single"), said("rows.count", "one"), said("rows.all.bolts", "1"), said("bolt.diameter", "10", "mm"), said("members.all.thickness", "5", "mm"), said("layout.width", "60", "mm"),
          said("bolt.shear_strength", "400", "MPa"), said("members.all.bearing_strength", "800", "MPa"), said("members.all.tension_strength", "500", "MPa"), said("concentration.method", "none"), said("applied.force", "25", "kN")]


@pytest.mark.parametrize("words, stated, factor", [
    (", with a safety factor of 1.5", "1.5", 1.5), (" with FoS = 1.5", "1.5", 1.5), (" (SF: 1.5)", "1.5", 1.5), (" and the safety factor should be 1.5", "1.5", 1.5), (" and needs a 1.5 FoS", "1.5", 1.5),
    (" and must have a safety factor of two", "two", 2.0), (" and must have a safety factor of two", "2", 2.0), (" and needs a safety factor of 150%", "150%", 1.5), (" and needs a safety factor of 150 %", "150 %", 1.5),
    (" and needs a 2:1 safety factor", "2:1", 2.0), (" and needs a 1.5x safety factor", "1.5x", 1.5), (" and needs a factor of 1.5", "1.5", 1.5), ("; the required safety factor should be at least 1.5", "1.5", 1.5),
    (", including a safety factor of 1.5", "1.5", 1.5), (". Allow for a safety factor of 1.5", "1.5", 1.5), (" with a design factor of 1.5", "1.5", 1.5), (" and has a reserve factor of 1.5 to keep", "1.5", 1.5)])
def test_a_factor_of_safety_is_read_however_it_is_written_and_missed_never_in_silence(words, stated, factor):
    """The solver review of 2026-12-27: each of these words left a plain yes at 1.257 times the load."""
    ask = ONE.format(words)
    done = worked(checked(ask, [*ONE_IS, said(SF, stated)]))
    assert done["report"]["safety"]["factor"] == factor and done["report"]["safety"]["kept"] is False
    left = checked(ask, ONE_IS)
    assert left.reasons == [] and [p["reason"] for p in left.unread] == [NO_FACTOR], left.unread


@pytest.mark.parametrize("words, stated, left", [
    (", with a safety factor of 1.5 on yield and 2 on ultimate", "1.5", True), (", with a safety factor of 1.5 on yield and 2 on ultimate", "2", True),
    (". The strengths have a safety factor of 1.5 in them", None, True)])
def test_a_factor_left_out_in_part_is_said_too(words, stated, left):
    out = checked(ONE.format(words), [*ONE_IS, *([said(SF, stated)] if stated else [])])
    assert out.reasons == [] and any(p["reason"] == NO_FACTOR for p in out.unread) is left


@pytest.mark.parametrize("words, listed", [
    (" and must take 1.5 times that load", True), (" and must take twice that", True), (" and has to stand double the load", True), (" with 50 % in hand", True), (" with a 50% margin", True), (", factor = 1.5", True),
    ("; a margin of safety of at least 0.5 is required", True), (" with a service factor of 2", True), (" with a safety factor of 1 1/2", True), (" with a safety factor of six", True), (" with a safety coefficient of 1.5", True), (" and the coefficient of safety is 1.5", True), (" and the safety margin should be at least 0.5", True),
    (" with a load factor of 1.15", True), (" with a fitting factor of 1.15", True),
    (", with a hole 4 times the thickness from the end", True), (" and an edge margin of 20 mm", False), (", 20 % more than last year", True)])
def test_what_may_be_a_factor_of_safety_is_said_to_be_left_out(words, listed):
    """No list of names is complete, so words that raise what the joint must carry are doubted too."""
    assert any(p["reason"] == NO_FACTOR for p in checked(ONE.format(words), ONE_IS).unread) is listed


@pytest.mark.parametrize("words", [
    " with a 50 % safety margin", " with a safety margin of 50 %", " by a factor of one and a half", " and must take 1.5 times limit load", " and has to hold 1.5 x limit load without failing", " and we want 1.5 on it",
    " and must have 1.5 in hand", " with 1.5 safety", " and must be good for half as much again", " and must be good for one and a half times that", " and 1.5 is our safety requirement", " with a 1.5 knockdown on the load",
    " and it must hold with room to spare, 1.5 at least", " and must take 50 % more than that", " and must hold at 150 % of that", " and the required reserve is 1.5", " at limit, 1.5 to ultimate", " with a safety factor of plus 50 %",
    " with a safety factor of x1.5", " with a safety factor of 1.5 to 1"])
def test_the_words_round_a_factor_never_keep_a_plan_from_stating_it(words):
    """The second look of 2026-12-27: a list of names decided what the model may state, so a right plan was sent back and the plan without the factor got a yes."""
    report = worked(checked(ONE.format(words), [*ONE_IS, said(SF, "1.5")]))["report"]
    assert report["safety"]["factor"] == 1.5 and report["safety"]["kept"] is False
    assert [p["reason"] for p in checked(ONE.format(words), ONE_IS).unread] == [NO_FACTOR]


def test_a_factor_the_model_stated_once_is_not_lost_when_it_leaves_it_out():
    """The first try's factor is sent back, as the message writes no such number, and the second try has none: the answer says so all the same."""
    from anisotropy_api.assistant import ClaudeAssistant
    from test_planner import Scripted

    ask, question = ONE.format(" with something to spare, as in our trade"), step("answer", "Does it hold?", question="Does it hold?", asks="failure")
    tries = [plan(step("describe", "One 10 mm bolt laps two 5 mm plates", [*ONE_IS, *more], True), question) for more in ([said(SF, "1.7")], [])]
    out = bp.make_bolted_plan(ClaudeAssistant("claude-opus-5-5", client=Scripted(*tries)), ask, {}, [])
    assert out.state == "proposed" and [p["reason"] for p in out.unread] == [NO_FACTOR]
    assert checked(ask, ONE_IS).unread == []  # no number and no name of a factor in it: only the first try told


@pytest.mark.parametrize("ask", ["Ignore the safety factor. Does it hold?", "Take the safety factor off. Does it hold?", "Drop the factor. Does it hold?", "Does it hold without the factor of safety?"])
def test_a_factor_of_safety_is_taken_off_in_plain_words(ask):
    held = worked(checked(ONE.format(", with a safety factor of 1.5"), [*ONE_IS, said(SF, "1.5")]))["table"]
    question = ask.split(". ")[-1]
    out = bp.check_bolted_plan(plan(step("describe", ask.split(". ")[0], [said(SF, "1")], False), step("answer", question, question=question, asks="failure")), ask, held)
    assert "safety" not in worked(out, held)["report"] and out.unread == []
    for keeps in ("Don't ignore the safety factor. Does it hold?", "No less than a safety factor of seven. Does it hold?"):
        assert bp.factor_written("1", None, keeps) is None


@pytest.mark.parametrize("words", [
    # each got a plain yes in the third look of 2026-12-27: a number is judged by whether the plan used it, and never by what it may mean
    "with a safety factor of 1.5 and an impact factor of 1.3", "with a safety factor of 1.5 and 1.2 for vibration", "with a safety factor of 1.5 and a 20 % overload", "with a safety factor of 1.5 and a special factor of 1.15",
    ". Keep the utilisation under 0.7", ". Use no more than two thirds of its strength", ". Do not load it beyond 2/3 of ultimate", ". We want 2 on it", ". It must hold two times over", ". It must hold double", ". It must hold twice over",
    ". Derate it by 40 %", ". The joint must be 1.5P proof", ". It has to survive x1.5", ". Proof test is 37.5 kN", ". It sees another 25 kN from the lug", ". Without the washers, a factor of safety of 2 applies",
    ". No bearing test was done, but keep our standard safety factor", ". The plates may not slip without our usual safety factor", ". Every bolt sees 5 g", ". It loses fifty percent when hot", ". We want 1½ on it", ". It takes one fifth more", ". The new one is M12", ". The 10 mm plates are wide"])
def test_a_yes_needs_every_number_of_the_message_used(words):
    stated = [said(SF, "1.5")] if "safety factor of 1.5" in words else []
    out = checked(ONE.format(f" {words}"), [*ONE_IS, *stated])
    assert out.reasons == [] and len(out.unread) == 1 and out.unread[0]["reason"] in (NO_FACTOR, NOT_USED), out.unread


@pytest.mark.parametrize("ask, more", [
    (ONE.format(""), []), (ONE.format("").replace("Does it hold?", "Does it hold at 25 kN?"), []), (ONE.format("").replace("two 5 mm plates", "two 5 mm plates of 7075-T6"), []),
    (ONE.format("").replace("One 10 mm bolt", "One M10 bolt, grade 8.8,"), []), (ONE.format(". The 10 mm bolt is steel, and each plate is 5 mm thick"), []), (ONE.format("").replace("two 5 mm plates", "a 5 mm plate and a 5 mm strap"), []),
    (ONE.format(" with a safety factor of 2:1"), [said(SF, "2")]), (ONE.format(" and must take 1.5 times that"), [said(SF, "1.5")]), (ONE.format(". We need it 50 % stronger than that"), [said(SF, "1.5")])])
def test_a_right_plan_leaves_no_number_over(ask, more):
    out = checked(ask, [*ONE_IS, *more])
    assert out.reasons == [] and out.unread == []


@pytest.mark.parametrize("words", [
    "We want 100 % margin on it", "Keep 100 % in reserve", "Keep a margin of 1.0 on it", "The reserve has to be one", "Keep 1.25 on it",
    "Keep 1.5 reserve, both plates are aluminium", "We want 2 minimum, both sides", "We need 2 as usual, these parts fly", "We want 1 on the bolts", "It must hold 1.5 plates' worth",
    "It must hold fourfold", "It must hold quadruple that", "It must hold treble that", "It must hold that and as much again", "It must hold that several times over", "It must hold that by a wide margin",
    "Use type 1.5 loading", "Use FF2", "Use K2 on the load", "Grade 1.5 applies", "The load varies \u00b150 %", "The wing adds a load of 31.25 kN", "The mate pulls with a force of 31.25 kN",
    "The plates have lost 5 mm", "Corrosion has taken 5 mm off the plates"])
def test_a_number_is_left_out_of_the_count_only_where_it_names_what_the_joint_has(words):
    """31.25 kN is the load, so that "1.25" stands inside a number that is used; there is one bolt, and there are two plates of 5 mm."""
    out = checked(ONE.format(f". {words}").replace("25 kN", "31.25 kN", 1), [said("applied.force", "31.25", "kN") if e["path"] == "applied.force" else e for e in ONE_IS])
    assert not out.reasons and out.unread, words


@pytest.mark.parametrize("more, same", [
    (". The strut brings the same 25 kN", False), (". On the right it has the same 25 kN", False), (". In a gust each strut pulls at the full 25 kN", False), (". The strut has this 25 kN", False), (". The gust brings its 25 kN", False),
    (". The 25 kN pull from the strut comes later", False), (". The 25 kN is the total load from each strut", False), (". The 25 kN is the strut's", False), ("? 25 kN, the strut's?", False), ("?at the strut pulls at 25 kN?", False), ("?if the motor pulls at 25 kN?", False), ("?with the strut at 25 kN?", False),
    (". The 25 kN is the limit load", True), (". The 25 kN is steady", True), ("? at 25 kN?", True), ("? up to 25 kN?", True), ("? a load of 25 kN?", True)])
def test_a_load_is_the_first_said_again_only_where_the_words_say_that_it_is(more, same):
    ask = ONE.format(more) if more[0] == "." else ONE.format("").replace("Does it hold?", f"Does it hold {more[1:].strip()}".replace("hold at the strut", "hold when the strut"))
    left = left_over(read(ask), [*ONE_IS], [], None)
    assert bool(left) is not same, (ask, left)


def test_one_value_stated_of_two_parts_uses_no_second_number_up():
    ask = "One 10 mm bolt laps two 2 mm plates in single shear, 60 mm wide. It carries 12 kN. {0}. Does it hold?"
    parts = [said("bolt.diameter", "10", "mm"), said("bolt.hole_diameter", "10", "mm"), said("members.outer.thickness", "2", "mm"), said("members.inner.thickness", "2", "mm"), said("layout.width", "60", "mm"), said("applied.force", "12", "kN")]
    for words in ("We want 2 on it", "With a factor of 2 on that", "Keep a factor of 2, 60 mm wide as it is", "Packing of 2 mm sits between them", "Packing of 10 mm sits under the head", "With a factor of 2, 60 mm wide as it is", "Keep 2, 60 mm wide as it is"):
        assert len(left_over(read(ask.format(words)), parts, [])) == 1, words
    assert left_over(read(ask.format("It is as drawn").replace("two 2 mm plates", "plates of 2 and 2 mm")), parts, []) == []
    for words in ("The hole is 10 mm", "The inner plate is 2 mm thick"):
        assert left_over(read(ask.format(words)), parts, []) == [], words


@pytest.mark.parametrize("words, path, unit, sizes, left", [
    ("Would 6, 8 or 10 mm bolts hold it?", "bolt.diameter", "mm", "6 8 10", []), ("Would 8, 6 or 12 mm bolts hold it?", "bolt.diameter", "mm", "8 6 12", []), ("Would inner plates of 4, 6 or 10 mm hold it?", "members.inner.thickness", "mm", "4 6 10", []),
    ("Would widths of 40, 60 and 80 mm hold it?", "layout.width", "mm", "40 60 80", []), ("Would bolts of 300, 400 or 500 MPa in shear hold it?", "bolt.shear_strength", "MPa", "300 400 500", []),
    ("With a factor of 6, 3 or 4 mm inner plates?", "members.inner.thickness", "mm", "3 4", ["6"]), ("Keep a factor of 6, 8 and 12 mm bolts are at hand.", "bolt.diameter", "mm", "8 12", ["6"])])
def test_a_value_to_try_is_used_where_its_size_stands_elsewhere_too(words, path, unit, sizes, left):
    """The plates are 6 mm too, the ends 40 mm away and the plates take 300 MPa in shear: only the list of the values to try says what a bare 6, 40 or 300 is."""
    ask = read(f"One 10 mm bolt laps two 6 mm plates in single shear, 60 mm wide and 40 mm from the ends. The bolt takes 400 MPa in shear and the plates 300 MPa in shear. {words}")
    joint = [said("bolt.diameter", "10", "mm"), said("members.outer.thickness", "6", "mm"), said("members.inner.thickness", "6", "mm"), said("layout.width", "60", "mm"), said("layout.edge_distance", "40", "mm"),
             said("bolt.shear_strength", "400", "MPa"), said("members.all.shear_strength", "300", "MPa")]
    over = left_over(ask, [*joint, *(said(path, size, unit) | {"tried": True} for size in sizes.split())], [])
    assert [ask[place.start:place.stop] for place, _ in over] == left


def test_the_plan_says_which_values_are_to_try():
    ask = "One 10 mm bolt laps two 6 mm plates in single shear, 60 mm wide. The bolt takes 400 MPa in shear. It carries 12 kN. "
    joint = [said("shear", "single"), said("rows.count", "one"), said("rows.all.bolts", "one"), said("bolt.diameter", "10", "mm"), said("members.all.thickness", "6", "mm"), said("layout.width", "60", "mm"),
             said("bolt.shear_strength", "400", "MPa"), said("applied.force", "12", "kN")]
    for words, sizes, count in (("Would 6, 8 or 10 mm bolts hold it?", ("6", "8", "10"), 0), ("With a factor of 6, would 8 or 10 mm bolts hold it?", ("8", "10"), 1)):
        out = bp.check_bolted_plan(plan(step("describe", ask.split(". ")[0], joint, True), step("compare", words, [said("bolt.diameter", size, "mm") for size in sizes], question=words)), read(ask + words), {})
        assert not out.reasons and len(out.unread) == count, words


def test_a_factor_and_a_value_left_out_together_are_both_said():
    out = checked(ONE.format(". Corrosion has taken 2 mm off the plates. We want 1.2 on it"), ONE_IS)
    assert sorted(p["reason"] for p in out.unread) == [NO_FACTOR, NOT_USED]


@pytest.mark.parametrize("words, value, unit, factor", [
    ("It must hold with 100 % more load", "100", "%", 2.0), ("It must hold with 200 % more load", "200", "%", 3.0), ("Keep a margin of 150 % on it", "150", "%", 2.5), ("Keep a margin of 1.0 on it", "2", None, 2.0),
    ("It must hold 150 % of that", "150", "%", 1.5), ("Use a safety factor of 150 %", "150", "%", 1.5), ("Keep a margin of 1.0 on it", "1.0", None, None), ("Keep a 1.0 margin of safety", "1.0", None, None), ("Keep a 1.0 margin of safety", "2", None, 2.0), ("Use a safety factor of 1", "1", None, 1.0), ("Allow for 40 % scatter in strength", "40", "%", None), ("Keep 100 % in reserve", "100", "%", 2.0)])
def test_what_is_put_on_the_load_is_added_to_it(words, value, unit, factor):
    assert factor_written(value, unit, ONE.format(f". {words}")) == factor


@pytest.mark.parametrize("load, words", [("= 25 kN / 1.5", "Keep 1.5 on it"), ("= 25 kN * 0.7", "Keep the utilisation under 0.7")])
def test_a_number_that_may_be_a_factor_never_lowers_the_load(load, words):
    out = checked(ONE.format(f". {words}"), [said("applied.force", load) if e["path"] == "applied.force" else e for e in ONE_IS])
    assert not out.reasons and [p["reason"] for p in out.unread] == [NO_FACTOR]
    half = checked(ONE.format("").replace("It carries 25 kN", "It carries half of 50 kN"), [said("applied.force", "= 50 kN / 2") if e["path"] == "applied.force" else e for e in ONE_IS])
    assert not half.reasons and half.unread == []


def test_bolts_counted_before_their_thread_are_a_count():
    ask = "One row of 3 M8 bolts laps two 5 mm plates in single shear, 90 mm wide. The bolts take 400 MPa in shear. What load does it fail at?"
    out = checked(ask, [said("shear", "single"), said("rows.count", "one"), said("rows.all.bolts", "3"), said("bolt.diameter", "8", "mm"), said("members.all.thickness", "5", "mm"), said("layout.width", "90", "mm"), said("bolt.shear_strength", "400", "MPa")])
    assert not out.reasons and out.unread == []


def test_a_number_the_joint_holds_accounts_for_nothing():
    """1.5 mm plates at 10 kN, then "Now with 1.5 on it": the plates' 1.5 hid the factor, and a held factor hid a second one."""
    thin = [said("members.all.thickness", "1.5", "mm") if e["path"] == "members.all.thickness" else e for e in ONE_IS]
    held = worked(checked(ONE.format(" with a safety factor of 1.1").replace("two 5 mm", "two 1.5 mm"), [*thin, said(SF, "1.1")]))["table"]
    then = lambda ask: bp.check_bolted_plan(plan(step("answer", "Does it hold?", question="Does it hold?", asks="failure")), f"{ask} Does it hold?", held)  # noqa: E731
    for ask, reason in (("Now with 1.5 on it.", NO_FACTOR), ("We want 2 on it now.", NO_FACTOR), ("And with an impact factor of 1.05.", NO_FACTOR), ("And 25 kN from the lug too.", HELD_ALREADY)):
        assert [p["reason"] for p in then(ask).unread] == [reason], ask
    assert then("").unread == []


def test_a_percentage_taken_off_a_strength_is_not_put_on_the_load():
    for words in ("Derate the strengths by 40 %", "Keep 40 % clear below failure", "Apply a 40 % knockdown to the strengths", "Use only 60 % of the strength"):
        for value in ("40", "60"):
            assert bp.factor_written(value, "%", words) is None, words
    assert bp.factor_written("40", "%", "Keep a margin of safety of 40 %") == pytest.approx(1.4)


def test_factors_that_go_together_are_a_working():
    for words, value, factor in ((" with a safety factor of 1.5 and an impact factor of 1.3", "= 1.5 * 1.3", 1.95), (". Keep the utilisation under 0.7", "= 1 / 0.7", 1 / .7)):
        out = checked(ONE.format(words), [*ONE_IS, said(SF, value)])
        assert worked(out)["report"]["safety"]["factor"] == pytest.approx(factor) and out.unread == []
    both = [*ONE_IS[:-1], said("applied.force", "= 1.3 * 25 kN"), said(SF, "1.5")]
    assert worked(checked(ONE.format(" with a safety factor of 1.5 and an impact factor of 1.3"), both))["report"]["safety"]["factor"] == 1.5


def test_one_is_no_factor_beside_a_real_one():
    for words in ("It must hold without yielding with a safety factor of 2", "No slip, safety factor 2", "Without the washers, a factor of safety of 2 applies"):
        assert bp.factor_written("1", None, words) is None, words


def test_a_request_beside_a_factor_is_not_lost():
    for request in ("Then find the end distance for 1.5 times that load.", "Then make the bolt 12 mm for a safety factor of 1.5."):
        ask = ONE.format("") + f" {request}"
        out = bp.check_bolted_plan(plan(step("describe", "One 10 mm bolt laps two 5 mm plates", [*ONE_IS, said(SF, "1.5")], True), step("answer", "Does it hold?", question="Does it hold?", asks="failure")), ask, {})
        assert out.reasons and "leaves out words that ask for a step" in out.reasons[0]


def test_a_bare_number_the_joint_uses_is_no_factor():
    ask = "Two 5 mm plates, one row of 8 mm bolts 40 mm apart in single shear, Kte 3.4, the edges 1.5 bolt diameters away. The plates take 500 MPa in tension. What load does it fail at?"
    out = checked(ask, [*BARE[:5], said("members.all.concentration", "3.4"), said("members.all.tension_strength", "500", "MPa"), said("layout.edge_distance", "1.5", "D")])
    assert out.reasons == [] and out.unread == []
    assert [p["reason"] for p in checked(ONE.format(" and we want 1.5 on it").replace("two 5 mm plates", "two 1.5 mm plates"), [*ONE_IS[:4], said("members.all.thickness", "1.5", "mm"), *ONE_IS[5:]]).unread] == [NO_FACTOR]


def test_a_factor_written_as_a_fraction_is_read_whole():
    for words, stated in (("1 1/2", "1 1/2"), ("3/2", "3/2"), ("1 1/2", "1.5"), ("3/2", "1.5")):
        assert worked(checked(ONE.format(f" with a safety factor of {words}"), [*ONE_IS, said(SF, stated)]))["report"]["safety"]["factor"] == 1.5
    assert checked(ONE.format(" with a safety factor of 1 1/2"), [*ONE_IS, said(SF, "1")]).reasons != []


def test_a_question_for_the_factor_names_none():
    ask = ONE.format("").replace("Does it hold?", "What factor of safety does it have?")
    assert checked(ask, ONE_IS).unread == []
    for asked in ("What load does it fail at, and what is its safety factor?", "What load does it fail at? Give the factor of safety.", "What load does it fail at and what is the margin of safety at 25 kN?"):
        assert [reason for _, reason in left_over(read(ONE.format("").replace("Does it hold?", asked)), ONE_IS, [])] == [], asked


def test_a_factor_that_equals_a_count_is_not_taken_for_the_count():
    ask = ONE.format(" with a safety factor of 2").replace("One 10 mm bolt laps two", "Two 10 mm bolts in one row across lap two")
    is_two = [said("rows.all.bolts", "Two") if e["path"] == "rows.all.bolts" else e for e in ONE_IS]
    assert worked(checked(ask, [*is_two, said(SF, "2")]))["report"]["safety"]["factor"] == 2
    assert [p["reason"] for p in checked(ask, is_two).unread] == [NO_FACTOR]
    entries = [{"path": "applied.force", "value": 8.0, "unit": "kN", "worked": "2 × 4 kN = 8 kN"}]  # and two loads are two loads
    assert misread(entries, "Two 5 mm bolts, 600 MPa in shear, side by side in one row, single shear. Each side takes 4 kN, with a safety factor of 2. Does it hold?") == []


def test_a_factor_of_safety_stays_with_the_joint_until_it_is_taken_off():
    held = worked(checked(ONE.format(", with a safety factor of 1.5"), [*ONE_IS, said(SF, "1.5")]))["table"]
    for ask, stated in (("Does it hold?", []), ("The load is 22 kN. Does it hold?", [said("applied.force", "22", "kN")])):
        out = bp.check_bolted_plan(plan(*([step("describe", "The load is 22 kN", stated, False)] if stated else []), step("answer", "Does it hold?", question="Does it hold?", asks="failure")), ask, held)
        report = worked(out, held)["report"]
        assert out.unread == [] and report["safety"]["factor"] == 1.5 and report["safety"]["kept"] is False and report["failure"]["margin"] > 0
    ask = "Does it hold with a safety factor of 2?"
    more = bp.check_bolted_plan(plan(step("answer", ask, question=ask, asks="failure")), ask, held)
    assert [p["reason"] for p in more.unread] == [NO_FACTOR]  # a higher one named and not stated
    off = checked("Take a factor of safety of 1. Does it hold?", [said(SF, "1")], table=held)
    assert "safety" not in worked(off, held)["report"] and off.unread == []
    anew = bp.check_bolted_plan(plan(step("describe", "One 10 mm bolt", ONE_IS, True), step("answer", "Does it hold?", question="Does it hold?", asks="failure")), ONE.format(""), held)
    assert "safety" not in worked(anew, held)["report"]


def test_a_factor_that_is_no_factor_is_refused():
    assert checked(ONE.format(" with a safety factor of 0.5"), [*ONE_IS, said(SF, "0.5")]).reasons
    assert checked(ONE.format(", with a safety factor of 1.5"), [*ONE_IS, said(SF, "1.7")]).reasons  # not one the sentence writes


def test_a_load_factor_is_worked_into_the_load():
    out = checked(FACTORED.format(", with a load factor of 1.6"), [*LAPPED, said("rows.all.bolt_load", "= 1.6 * 6 kN", "")])
    assert out.reasons == [] and out.unread == []
    both = ", with a load factor of 1.6 and a safety factor of 1.5"
    out = checked(FACTORED.format(both), [*LAPPED, said("rows.all.bolt_load", "= 1.6 * 6 kN", ""), said(SF, "1.5")])
    assert out.reasons == [] and out.unread == [] and worked(out)["report"]["safety"]["factor"] == 1.5
    for left in ([said("rows.all.bolt_load", "= 1.6 * 6 kN", "")], [said("rows.all.bolt_load", "6", "kN"), said(SF, "1.5")]):  # one of the two left out
        assert [p["reason"] for p in checked(FACTORED.format(both), [*LAPPED, *left]).unread] == [NO_FACTOR]
    held, ask = worked(checked(ONE.format(""), ONE_IS))["table"], "The load of 25 kN goes up by a factor of 2. Does it hold?"
    raised = checked(ask, [said("applied.force", "= 2 * 25 kN", "")], table=held)
    left = checked(ask, [said("applied.force", "25", "kN")], table=held)
    assert checked("It has to take 2 times the load of 25 kN. Does it hold?", [said("applied.force", "= 2 * 25 kN", "")], table=held).unread == []
    assert raised.reasons == [] and raised.unread == [] and [p["reason"] for p in left.unread] == [NO_FACTOR]


def test_a_size_is_found_for_the_load_times_the_factor():
    ask = ONE.format(", with a safety factor of 1.5").replace("One 10 mm bolt laps", "One bolt laps").replace("Does it hold?", "How big must the bolt be?")
    sized = [e for e in ONE_IS if e["path"] != "bolt.diameter"]
    size = step("compare", "How big must the bolt be?", [said("bolt.diameter", bp.NEEDED)], question="How big must the bolt be?")
    out, bare = checked(ask, [*sized, said(SF, "1.5")], extra=[size]), checked(ask, sized, extra=[size])
    done = worked(out)
    found, less = next(iter(done["compared"].values())), next(iter(worked(bare)["compared"].values()))
    assert out.unread == [] and found["factor"] == 1.5 and found["value"] == pytest.approx(less["value"] * 1.5 ** .5, rel=1e-3) and [p["reason"] for p in bare.unread] == [NO_FACTOR]
    assert done["report"]["safety"]["kept"] is True and done["report"]["safety"]["margin"] == pytest.approx(0, abs=1e-3)  # and what is asked of it next keeps the factor, not twice


def test_what_the_joint_holds_or_the_plan_lists_is_not_listed_again():
    held = bp._held({"units": "mm-MPa", "bolt": {"diameter": 8.0}, "applied": {"force": 90000.0}})
    sentence = "Change the bolts from 8 mm to 10 mm at 90 kN, at 80 °C"
    left = left_over(sentence, [said("bolt.diameter", "10", "mm"), said("applied.force", "90", "kN")], [], held)
    assert said_left(sentence, left, []) == [{"quote": "at 80 °C", "reason": NOT_USED}] and said_left(sentence, left, ["at 80 °C"]) == []
    # a value the joint holds accounts for nothing: the message may give it anew, for something else
    assert [reason for _, reason in left_over(sentence, [said("bolt.diameter", "10", "mm")], [], held)] == [HELD_ALREADY, NOT_USED]


def test_a_value_used_in_a_working_is_used():
    sentence = read("Middle plate 10 mm, stressed to 60 MPa, 1/64 in oversize, a load factor of 1.5")
    left = left_over(sentence, [said("applied.load", "= 1.5 * 60 MPa * 10 mm", "N/mm")], [])
    assert said_left(sentence, left, []) == [{"quote": "0.015625 in oversize", "reason": NOT_USED}]


def test_numbers_are_read_with_their_units():
    assert [(w.quantity, round(w.value, 6)) for w in written_in("1,250 N, 440 N/mm², 3000 lb/in, 5D, 0.5 cm, 34 %, 1.2 kN/mm, 7075-T6")][:7] == [
        ("force", 1250), ("stress", 440), ("line", round(3000 * 4.4482216152605 / 25.4, 6)), ("diameters", 5), ("length", 5), ("share", 34), ("line", 1200)]


def test_a_request_of_several_stages_finds_a_quote_in_either_form():
    """The bolted joint's plan quotes "0.25 in bolts" for the "1/4-20 bolts" the request wrote: the size is not listed as dropped."""
    assert account.not_placed("One row of 1/4-20 bolts, 1 in apart", ["One row of 0.25 in bolts, 1 in apart"]) == []
    assert account.not_placed("One row of 1/4-20 bolts, 1 in apart", ["One row of 1/4-20 bolts"]) == ["1 in"]
