"""A question a planner asks back may write a number the product itself showed the model, by the word the product named it by (ADR-0139
amendment 1): a part's hole of 16 mm, a coupon's width of 25 mm, the form's 16 ply rows. It still may not write a number nobody gave (the
model inventing the engineer's value), the product's number by another word ("16 kN" for a 16 mm hole), or a number bare. No model is
called: each answer is what a model might write."""

from __future__ import annotations

from decimal import Decimal

import pytest

from anisotropy_api import part_planner as pp
from anisotropy_api import planner
from anisotropy_api.planner import asked_back_reason, comma_numbers, named_numbers, rows_shown, said_back, shown_numbers

from part_check import checker, empty, part_map

COUPON = {"form": {"test": "unnotched tension", "units": "mm-MPa", "length": "250", "width": "25", "library": "im7-8552", "ply_1": "0",
                   "ply_2": "90", "symmetric": "yes", "control": "displacement", "value": "1", "filled_by": ""},
          "plate": {"supports": [], "loads": [], "regions": []}}


def D(text: str) -> Decimal:
    return Decimal(text)


def test_a_number_is_named_by_the_word_after_it_or_after_the_last_number_of_its_list():
    assert named_numbers("holes of 10 and 16 mm, a 200 x 80 mm panel, 16 plies, 2 kN, 0.125\", x = 400 mm, [0/90]2s, ply 3") == [
        (D("10"), "mm"), (D("16"), "mm"), (D("200"), "mm"), (D("80"), "mm"), (D("16"), "ply"), (D("2"), "kN"), (D("0.125"), "in"),
        (D("400"), "mm"), (D("0"), None), (D("90"), None), (D("2"), "s"), (D("3"), None)]
    assert named_numbers("10 mm and 16 kN") == [(D("10"), "mm"), (D("16"), "kN")]  # a word between ends the list
    assert named_numbers("-5 kN") == [(D("5"), "kN")]  # without its sign, as the guard compares numbers


def test_a_view_shows_numbers_by_their_keys_units_their_nouns_and_their_texts_words_never_the_sentences_or_a_refused_plans():
    view = {"sentence": "pull it with 7 kN", "walls": [{"thickness_mm": 2.0, "size_mm": [200.0, 80.0], "plies": 16, "id": "W1"}],
            "loads": [{"force_N": 500, "pressure_kPa": 0.5}], "says": "a panel with 2 round holes (10 mm and 16 mm)", "open": True,
            "refused": {"plan": {"question": "Is it 9 kN?"}, "reasons": ["the question back writes 9, which the sentence does not"]}}
    shown = shown_numbers(view)
    for pair in [(D("2"), "mm"), (D("200"), "mm"), (D("80"), "mm"), (D("16"), "ply"), (D("500"), "N"), (D("0.5"), "kPa"), (D("10"), "mm"),
                 (D("16"), "mm"), (D("2"), "round")]:
        assert pair in shown, pair
    assert not any(n in (D("7"), D("9")) for n, _ in shown)  # the engineer's and the model's own numbers are not the product's
    assert not any(word is None for _, word in shown)  # a number with no word names nothing a question could check


QUESTIONS_SHOWN = [
    "The part on the page is a 200 x 80 mm panel with holes of 10 and 16 mm, not the plate you describe: which part do you mean?",
    "Do you mean the hole of 16 mm or the hole of 10 mm?",
]
QUESTIONS_REFUSED = [
    ("Should I pull it with 7 kN?", "7"),  # a value nobody gave: the model inventing the engineer's number
    ("Should I pull the panel with 16 kN?", "16"),  # the product's 16 mm, written as a force
    ("Is the load 16?", "16"),  # the product's number, bare
    ("Do you mean the 175 mm end?", "175"),  # a size the part does not have
    ("Do you mean the hole of 16.5 mm?", "16.5"),  # nor a number worked out from one it has
]


def part_checked(question: str, sentence: str = "pull the panel and tell me the stress at the hole"):
    return pp.check_part_plan({"service": "static_check", "steps": [], "question": question, "unread": []}, sentence,
                              pp.read_offer(part_map("skin-panel-surface"), empty()), checker)


@pytest.mark.parametrize("question", QUESTIONS_SHOWN)
def test_a_part_question_back_may_name_what_the_part_shows_by_its_own_words(question):
    out = part_checked(question)
    assert out.ok and out.question == question


@pytest.mark.parametrize("question,stray", QUESTIONS_REFUSED)
def test_a_part_question_back_still_may_not_invent_a_number_or_use_the_products_by_another_word(question, stray):
    out = part_checked(question)
    assert out.question is None
    assert out.reasons == [f"the question back writes {stray}, which the sentence does not"]


def test_the_sentences_own_numbers_still_stand_bare_and_by_any_word():
    """What the guard held before is unchanged: a number the sentence writes may be written back as the sentence's."""
    out = part_checked("Is the 7 the load in kN?", "pull the panel with 7 and solve")
    assert out.ok


def test_a_coupons_question_back_may_name_its_rows_by_their_units_and_the_forms_ply_rows():
    rows = planner.plan_view("x", COUPON)["rows"]
    plies = sum(1 for row in rows if row.get("kind") == "angle")  # the form's ply rows, however many it holds (ADR-0046)
    shown = rows_shown(rows)
    assert plies > 0 and {(D("250"), "mm"), (D("25"), "mm"), (D(plies), "ply")} <= shown
    for question in [f"The form holds {plies} plies a half: which plies should it keep?", "Should the width stay 25 mm?"]:
        out = planner.check_plan({"steps": [], "question": question, "unread": []}, "make it a bit wider", COUPON)
        assert out.ok and out.question == question, out.reasons
    for question, stray in [("Should the width be 30 mm?", "30"), ("Should the force be 25 kN?", "25")]:
        out = planner.check_plan({"steps": [], "question": question, "unread": []}, "make it a bit wider", COUPON)
        assert out.reasons == [f"the question back writes {stray}, which the sentence does not"]


def test_words_said_back_keep_the_same_rule():
    shown = frozenset({(D("16"), "mm")})
    assert said_back("The hole is 16 mm across", "solve it", shown) == "The hole is 16 mm across"
    assert said_back("The load is 16 kN", "solve it", shown) is None
    assert asked_back_reason("Is the hole 16 mm?", "solve it") == "the question back writes 16, which the sentence does not"  # none shown


def test_a_number_the_sentence_writes_with_a_decimal_comma_may_be_written_with_a_point():
    sentence = "A panel 300 x 200 mm, E1 = 135,5 GPa, E2 = 9,2 GPa, 16 plies of 0,15 mm, angles 0,45,90 and [0,90]s."
    assert comma_numbers(sentence) == {D("135.5"), D("9.2"), D("0.15")}, "no list and no bracketed layup"
    assert asked_back_reason("Is E1 135.5 GPa along the 300 mm side, with plies of 0.15 mm?", sentence) is None
    assert asked_back_reason("Is E1 135,5 GPa along the 300 mm side?", sentence) is None, "as written still stands"
    assert asked_back_reason("Is E1 135.6 GPa?", sentence) == "the question back writes 135.6, which the sentence does not"
    assert asked_back_reason("Is the ratio 0.9?", sentence) == "the question back writes 0.9, which the sentence does not"
    assert comma_numbers("loads of 1,500 N and 12,5 kN, holes at 10, 20 and 30 mm") == {D("1.500"), D("12.5")}


def test_a_question_back_that_asks_the_engineer_for_a_result_is_refused_and_one_for_an_input_stands():
    """ADR-0139 amendment 4, on made-up cases: the work finds a result, the engineer gives what the sentence left out."""
    from anisotropy_api.planner import RESULT_ASKED_BACK
    sentence = "a lid 400 x 300 mm, clamped all round, under a pressure of 2 kPa"
    for asked in ("How far does the clamped lid deflect at its centre under the pressure?", "How much will the shelf sag under the books?",
                  "Will the bracket fail under that load?", "Does the lid buckle?", "What is the largest deflection in the middle of the lid?",
                  "What is the peak stress in the skin?"):
        assert asked_back_reason(asked, sentence) == RESULT_ASKED_BACK, asked
    for asked in ("How thick is the lid?", "What is the deflection limit you work to?", "What is the stress allowable to judge it by?",
                  "How much load does the shelf carry?", "Does the lid hold at all four edges?", "Which edge is clamped?",
                  "Which deflection do you want: at the centre or at the free edge?", "What pressure does it see?"):
        assert asked_back_reason(asked, sentence) is None, asked


def test_a_question_of_the_sentence_handed_back_is_refused_and_a_question_of_its_own_stands():
    """ADR-0139 amendment 13, on made-up cases: the sentence asks it, so it is not what the sentence left out."""
    from anisotropy_api.planner import RESULT_ASKED_BACK, hands_back
    sentence = ("How much load does this tie carry before it snaps? Carbon, 120 mm x 20 mm, plies 0.15 mm. Is one end enough to hold it? "
                "What force does the bolt at 2.5 mm from the edge see, and which ply goes first?")
    for asked in ("How much load does the tie carry before it snaps?", "How much load does this tie carry?", "Is one end enough to hold it?",
                  "What force does the bolt at 2.5 mm from the edge see, and which ply goes first?"):
        assert asked_back_reason(asked, sentence) == RESULT_ASKED_BACK, asked
    for asked in ("Which end is held?", "Is the 120 mm along the fibres?", "How thick is the tie at the bolt?", "Which bolt?",
                  "Is the load on one end or on both ends of the tie?"):
        assert asked_back_reason(asked, sentence) is None, asked
    assert not hands_back("Which edge?", "Hold it. Which edge?"), "too short to show whose question it is"
    assert asked_back_reason("How much force will the strap take before it breaks?", "a strap 90 x 15 mm, pull it") == RESULT_ASKED_BACK, "reworded"
    assert asked_back_reason("How much load does the part see when it is full?", "a tank bracket 90 x 15 mm") is None, "an input"


def test_a_question_back_about_commas_is_refused_where_they_are_decimal_commas_and_stands_where_thousands_could_be_meant():
    """ADR-0139 amendment 5, on a made-up sentence: each comma sits between digits in a value with its unit."""
    from anisotropy_api.planner import COMMAS_ASKED_BACK
    sentence = "a ply with E1 = 142,5 GPa, E2 = 8,7 GPa; G12 = 4,6 GPa and nu12 = 0,29, plies 0,14 mm thick"
    asked = "Do the commas in 142,5 GPa, 8,7 GPa and 0,14 mm mark decimal points, or do they separate values?"
    assert asked_back_reason(asked, sentence) == COMMAS_ASKED_BACK
    assert asked_back_reason("Which wall takes these plies?", sentence) is None
    thousands = "push 1,500 N on the end of a strip 12,5 mm wide"
    assert asked_back_reason("Is 1,500 N written with a decimal comma or a thousands comma?", thousands) is None
    assert asked_back_reason("Do the commas separate the angles?", "plies at 0, 45 and 90 on every wall") is None, "no decimal comma written"



def test_a_decimal_comma_is_written_as_a_point_and_every_other_comma_is_left():
    """ADR-0139 amendment 6: what every planner's model is shown and its checks read. The length never changes."""
    points = planner.decimal_points
    assert points("E1 = 135,5 GPa, E2 = 9,2 GPa, nu12 = 0,31 and plies 0,15 mm") == "E1 = 135.5 GPa, E2 = 9.2 GPa, nu12 = 0.31 and plies 0.15 mm"
    assert points("plies of 0,125 mm (2,5 kN at 12,75 mm)") == "plies of 0.125 mm (2.5 kN at 12.75 mm)"
    for left in ("a load of 1,250 N", "[0,90]s and 0,45,90", "0,90 degree plies", "45,90 plies", "a hole at (100,50)", "take 3,4 or 5 plies",
                 "1.250,5 N", "walls W1,2"):
        assert points(left) == left, left
    assert points("12,5 and 13,5 mm") == "12.5 and 13.5 mm"
    long = "push with 2,5 kN, then 1,250 N, on a 0,4 m span"
    assert len(points(long)) == len(long) and points(long) == "push with 2.5 kN, then 1,250 N, on a 0.4 m span"
