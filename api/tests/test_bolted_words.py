"""What the words beside a number say it is (ADR-0236 amendment 7): the sizes bolts are named by, a value stated for the wrong part, a load that is not
worked here, and the values a message gives that nothing used. The fault each case holds is one a plan written by hand passed with on 2026-12-26. Every joint
and number here is our own."""

import pytest

from anisotropy_api import account
from anisotropy_api import bolted_planner as bp
from anisotropy_api.bolted_words import NOT_USED, PUSH_ASKED, SIDE_ASKED, misread, not_worked, unused, written_in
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
    ("The plates take 260 MPa in shear", "The plates take 260 MPa in shear"), ("With a factor of safety of 2", "With a factor of safety of 2"), ("It runs at 80 °C", "It runs at 80 °C"),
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


def test_a_factor_of_safety_is_not_put_into_the_load():
    """The page judges the answer with the factor; the load stays the one stated (the paid check of 2026-12-27, in numbers of our own)."""
    ask = FACTORED.format(", with a safety factor of 1.6")
    times = checked(ask, [*LAPPED, said("rows.all.bolt_load", "= 1.6 * 6 kN", "")])
    assert len(times.reasons) == 1 and "and the factor under applied.factor" in times.reasons[0]
    plain = checked(ask, [*LAPPED, said("rows.all.bolt_load", "6", "kN")])
    assert plain.reasons == [] and [p["reason"] for p in plain.unread] == [NOT_USED] and "safety factor of 1.6" in plain.unread[0]["quote"]


@pytest.mark.parametrize("said_so", [", and the load is to be multiplied by a safety factor of 1.6", ", applying a safety factor of 1.6 to the load", ", with a load factor of 1.6"])
def test_a_factor_the_sentence_puts_on_the_load_is_worked_into_it(said_so):
    assert checked(FACTORED.format(said_so), [*LAPPED, said("rows.all.bolt_load", "= 1.6 * 6 kN", "")]).reasons == []


def test_a_count_that_equals_the_factor_is_no_factor():
    ask = "Two 5 mm bolts, 600 MPa in shear, side by side in one row, single shear. Each side takes 4 kN, with a safety factor of 2. Does it hold?"
    entries = [{"path": "applied.force", "value": 8.0, "unit": "kN", "worked": "2 × 4 kN = 8 kN"}]
    assert misread(entries, ask) == []


def test_a_size_keeps_the_factor_of_safety_in_the_load():
    entries = [{"path": "applied.force", "value": 24.0, "unit": "kN", "worked": "1.6 × 15 kN = 24 kN"}]
    ask = "How many 6 mm rivets carry 15 kN with a factor of safety of 1.6?"
    assert misread(entries, ask, sizing=True) == [] and len(misread(entries, ask)) == 1


def test_what_the_joint_holds_or_the_plan_lists_is_not_listed_again():
    held = bp._held({"units": "mm-MPa", "bolt": {"diameter": 8.0}, "applied": {"force": 90000.0}})
    sentence = "Change the bolts from 8 mm to 10 mm at 90 kN, at 80 °C"
    steps = [{"change": {"stated": [{"path": "bolt.diameter", "value": 10.0, "unit": "mm"}]}}]
    assert unused(sentence, steps, held, []) == ["at 80 °C"]
    assert unused(sentence, steps, held, ["at 80 °C"]) == []


def test_a_value_used_in_a_working_is_used():
    sentence = read("Middle plate 10 mm, stressed to 60 MPa, 1/64 in oversize, a load factor of 1.5")
    steps = [{"change": {"stated": [{"path": "applied.load", "value": 900.0, "unit": "N/mm", "worked": "1.5 × 60 MPa × 10 mm = 900 N/mm"}]}}]
    assert unused(sentence, steps, {}, []) == ["0.015625 in oversize"]


def test_numbers_are_read_with_their_units():
    assert [(w.quantity, round(w.value, 6)) for w in written_in("1,250 N, 440 N/mm², 3000 lb/in, 5D, 0.5 cm, 34 %, 1.2 kN/mm, 7075-T6")][:7] == [
        ("force", 1250), ("stress", 440), ("line", round(3000 * 4.4482216152605 / 25.4, 6)), ("diameters", 5), ("length", 5), ("share", 34), ("line", 1200)]


def test_a_request_of_several_stages_finds_a_quote_in_either_form():
    """The bolted joint's plan quotes "0.25 in bolts" for the "1/4-20 bolts" the request wrote: the size is not listed as dropped."""
    assert account.not_placed("One row of 1/4-20 bolts, 1 in apart", ["One row of 0.25 in bolts, 1 in apart"]) == []
    assert account.not_placed("One row of 1/4-20 bolts, 1 in apart", ["One row of 1/4-20 bolts"]) == ["1 in"]


def test_a_factor_stated_on_the_load_is_the_joints_and_is_not_put_in_twice():
    """Amendment 8: the factor has a path of its own, a plan that states it leaves no words unread, and one that also works it into the load is refused."""
    ask = FACTORED.format(", with a safety factor of 1.6")
    told = checked(ask, [*LAPPED, said("rows.all.bolt_load", "6", "kN"), said("applied.factor", "1.6")], "margins")
    assert told.ok, told.reasons
    assert told.steps[0]["change"]["stated"][-1] == {"path": "applied.factor", "value": 1.6, "unit": None}
    twice = checked(ask, [*LAPPED, said("rows.all.bolt_load", "= 1.6 * 6 kN"), said("applied.factor", "1.6")], "margins")
    assert not twice.ok
