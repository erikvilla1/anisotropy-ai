"""The overlap a bonded lap needs, on the average shear stress alone (ADR-0248, direct_overlap.py)."""

import pytest

from anisotropy_api.direct import Answer, Direct

LAP = "A single lap bonded joint has to carry 200 N/mm of width. The adhesive's allowable average shear stress is 10 MPa. "
DOUBLE = LAP.replace("single", "double")
ASKS = "What overlap length is needed?"
ONE = {"load": "200 N/mm", "strength": "10 MPa", "bonds": "1"}
TWO = ONE | {"bonds": "2"}
JOINT = "A single lap bonded joint has to carry 200 N/mm of width. "


def worked(message: str, given: dict, quote: str = ASKS):
    """The length in mm and the answer's words, or None and why not."""
    direct = Direct(message)
    found = direct.step("overlap", given)
    if not found.get("rows"):
        return None, found
    answer = direct.reply([{"quote": quote, "rows": ["s1.overlap"]}])
    row = found["rows"][0]
    return (row["value"] * {"mm": 1, "in": 25.4}[row["unit"]], answer.text) if isinstance(answer, Answer) else (None, answer)


@pytest.mark.parametrize(("message", "given", "length"), [
    (LAP, ONE, 20), (DOUBLE, TWO, 10), (LAP + "Use a factor of safety of 1.5. ", ONE | {"factor": "1.5"}, 30), (DOUBLE + "Use a factor of safety of 2. ", TWO | {"factor": "2"}, 20),
    ("A single lap shear joint, bonded, carries 1000 lb/in. The adhesive is good for 2500 psi in shear. ", ONE | {"load": "1000 lb/in", "strength": "2500 psi"}, 0.4 * 25.4),
    (JOINT + "Two 2 mm aluminium plates are bonded with an adhesive of 10 MPa shear strength. ", ONE, 20), (JOINT + "Neglect bending. Adhesive shear strength: 10 MPa. ", ONE, 20),
    ("A double lap bonded joint: the middle plate, 4 mm thick, passes 200 N/mm of width into two outer plates of 3 mm each. The adhesive's shear strength is 10 MPa. ", TWO, 10)])
def test_the_load_over_the_strength_and_the_bonds(message, given, length):
    value, text = worked(message + ASKS, given)
    assert value == pytest.approx(length)
    assert "Least overlap length" in text and "so a longer overlap or another joint may be needed" in text and "factor of safety of 2”" not in text  # the factor counted is not said to be left out


def test_a_strength_that_is_not_said_to_be_for_the_average_is_named_as_taken_so():
    assert "is taken as what that average may reach, which the message does not say" in worked(LAP.replace("allowable average shear stress", "shear strength") + ASKS, ONE)[1]
    assert "is taken as" not in worked(LAP + ASKS, ONE)[1].split("200 N/mm taken")[0]


def test_a_whole_load_goes_in_through_its_width():
    direct = Direct("A single lap bonded joint 25 mm wide carries 5 kN. The shear strength of the adhesive is 10 MPa. " + ASKS)
    assert "refused" in direct.step("overlap", ONE | {"load": "5 kN"})
    direct.step("per_width", {"total": "5 kN", "width": "25 mm"})
    assert direct.step("overlap", ONE | {"load": "s1.per_width"})["rows"][0]["value"] == pytest.approx(20)
    assert "refused" in direct.step("total", {"per_width": "s1.per_width", "width": "s2.overlap"})


@pytest.mark.parametrize("asks", ["What is the least overlap?", "How long must the overlap be?", "Find the overlap length required.", "What minimum overlap do I need?", "How much overlap is required?", "What is the required bond length?",
                                  "What length of overlap is needed?", "What overlap does the joint need?", "Calculate the minimum overlap length in inches."])
def test_the_questions_it_answers(asks):
    assert worked(LAP + asks, ONE, asks)[0] == pytest.approx(20)


@pytest.mark.parametrize("asks", ["What bond width is needed?", "What adhesive thickness is needed?", "What plate thickness is needed?", "What is the margin of safety?", "Does it hold?", "What overlap area is needed?",
                                  "What overlap is needed to keep the peak shear stress at 10 MPa?", "What overlap is needed for the bond to be as strong as the plates?"])
def test_the_questions_it_does_not(asks):
    assert worked(LAP + asks, ONE, asks)[0] is None


@pytest.mark.parametrize(("message", "given"), [
    (LAP, TWO), (DOUBLE, ONE), (LAP, ONE | {"strength": "35 MPa"}), (LAP, ONE | {"bonds": "3"}),
    (LAP + "Use a factor of safety of 2. ", ONE), (DOUBLE + "Use a factor of safety of 2. ", TWO), (LAP + "Use a factor of 2 on the load and a factor of safety of 2 on the strength. ", ONE | {"factor": "2"}),
    ("A double lap bonded joint. Each outer plate carries 200 N/mm of width. The adhesive's shear strength is 10 MPa. ", TWO), ("A double lap bonded joint. Each bond carries 200 N/mm of width. The adhesive's shear strength is 10 MPa. ", TWO),
    (JOINT + "The plates have a shear strength of 90 MPa and the adhesive 10 MPa. ", ONE | {"strength": "90 MPa"}), (JOINT + "The adhesive has a peel strength of 10 MPa. ", ONE), (JOINT + "The adhesive has a tensile strength of 10 MPa. ", ONE),
    (JOINT + "The adhesive shear modulus is 800 MPa and its shear strength is 10 MPa. ", ONE | {"strength": "800 MPa"}), (JOINT + "The adhesive shear strength is 10 MPa dry and 6 MPa wet. ", ONE),
    (JOINT + "The adhesive shear strength is 10 MPa. Moisture lowers it by 30 %. ", ONE), (JOINT + "The adhesive shear strength is 10 MPa with a knockdown of 0.8. ", ONE), (JOINT + "The adhesive shear strength is 10 MPa and the stress is not to pass half of it. ", ONE),
    (JOINT + "At ultimate it carries 300 N/mm. The adhesive shear strength is 10 MPa. ", ONE), (JOINT + "It also takes 3 kN sideways. The adhesive shear strength is 10 MPa. ", ONE), (JOINT + "It also carries a bending moment. The adhesive shear strength is 10 MPa. ", ONE),
    (JOINT + "The shear stress at the ends of the bond may be 10 MPa. ", ONE), ("A scarf joint carries 200 N/mm of width. The adhesive shear strength is 10 MPa. ", ONE),
    ("A single lap and a double lap bonded joint each carry 200 N/mm of width. The adhesive shear strength is 10 MPa. ", ONE)])
def test_what_stays_open(message, given):
    assert worked(message + ASKS, given)[0] is None


def test_how_many_bonds_is_asked_where_the_message_does_not_say():
    direct = Direct(LAP.replace("single lap ", "") + ASKS)
    found = direct.step("overlap", ONE)
    assert "one bond" in found["needs"] and "rows" not in found
    assert "Still needed: whether one bond carries the load" in direct.reply([{"quote": ASKS, "needs": found["id"]}]).text


@pytest.mark.parametrize("words", ["Two symmetric laminates are bonded in a lap joint.", "Two sheets are glued in a lap joint. Both faces are grit blasted.", "A lap joint, with a fillet at both sides.", "A lap joint, not a double lap."])
def test_words_of_a_surface_or_a_layup_do_not_say_how_many_bonds(words):
    message = f"{words} The joint has to carry 200 N/mm of width. The adhesive's shear strength is 10 MPa. "
    for given in (ONE, TWO):
        assert "whether one bond carries the load" in Direct(message + ASKS).step("overlap", given)["needs"]


DOUBTED = ["would be stronger", "was rejected", "was considered and dropped", "cannot be made", "may come later", "is for the next bay"]


@pytest.mark.parametrize("more", [*(f"A double lap {one}." for one in DOUBTED), "The adhesive data are for double lap joints.", "The bolts nearby are in double shear.", "It replaces the double lap.", "Is a double lap better?"])
def test_a_plain_lap_beside_a_double_one_is_asked_about_and_neither_is_refused(more):
    message = f"A lap joint. {more} The joint has to carry 200 N/mm of width. The adhesive's shear strength is 10 MPa. "
    for given in (ONE, TWO):
        assert "whether one bond carries the load" in Direct(message + ASKS).step("overlap", given)["needs"]


def test_every_lap_says_its_bonds_and_how_to_change_them():
    for message, given, line in ((LAP, ONE, "Counted as one bond, a single lap. If two bonds share the load, call the joint a double lap and ask again."), (DOUBLE, TWO, "Counted as two bonds, a double lap. If one bond carries the load, call the joint a single lap and ask again.")):
        direct = Direct(message + ASKS)
        assert line in direct.reply([{"quote": ASKS, "rows": [direct.step("overlap", given)["rows"][0]["id"]]}]).text.split("\n")
