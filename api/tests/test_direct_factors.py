"""A factor of safety is counted where the message says it, by its place and not by its size (ADR-0248, factor_by_place)."""

import pytest

from anisotropy_api.direct import Direct
from anisotropy_api.direct_always import factor_line, second_factor

PLATE = "A plate carries a stress of 100 MPa and its strength is 300 MPa. "
BOLTS = "Single shear. The total load on the joint is 100 kN. Each bolt can carry 12 kN. "
LEFT = "In your message and not used here:"


def answered(message: str, step: str, given: dict, question: str) -> tuple[float, str]:
    """The value shown and the line of what is not used."""
    direct = Direct(message + question)
    row = direct.step(step, given)["rows"][-1]
    text = direct.reply([{"quote": question, "rows": [row["id"]]}]).text
    return row["value"], next((line for line in text.split("\n") if line.startswith(LEFT)), "")


def margin(message: str, factor: str) -> tuple[float, str]:
    return answered(message, "margin", {"strength": "300 MPa", "stress": "100 MPa", "factor": factor}, "What is the margin of safety?")


def count(message: str, factor: str) -> tuple[float, str]:
    return answered(message, "count", {"needed": "100 kN", "each": "12 kN", "factor": factor}, "How many bolts are needed?")


@pytest.mark.parametrize("factor", ["2", "1.5"])
@pytest.mark.parametrize(("first", "second"), [("The load takes a factor of safety of {}.", "The strength takes a factor of safety of {}."), ("Use a safety factor of {}.", "The fitting factor is {}."), ("FOS = {} on the load.", "FOS = {} on the strength.")])
def test_the_second_of_two_equal_factors_is_named(first, second, factor):
    first, second = first.format(factor), second.format(factor)
    for work, message in ((margin, PLATE), (count, BOLTS)):
        _, left = work(f"{message}{first} {second} ", factor)
        assert second.rstrip(".") in left and first.rstrip(".") not in left


def test_one_factor_is_counted_and_not_named():
    assert margin(PLATE + "Use a factor of safety of 2. ", "2") == (pytest.approx(0.5), "")
    assert margin("A double lap bonded joint. " + PLATE + "Use a factor of safety of 2. ", "2")[1] == ""


@pytest.mark.parametrize("message", ["In a gust the load is twice as much. {}Use a factor of safety of 2. ", "{}Use a factor of safety of 2. In a gust the load is twice as much. ", "A double lap bonded joint. In a gust the load is twice as much. {}Use a factor of safety of 2. "])
def test_another_word_of_the_same_size_is_named_wherever_it_stands(message):
    for work, words in ((margin, PLATE), (count, BOLTS)):
        _, left = work(message.format(words), "2")
        assert "In a gust the load is twice as much" in left and "factor of safety" not in left


def text_of(message: str, step: str, given: dict, question: str) -> str:
    direct = Direct(message + question)
    return direct.reply([{"quote": question, "rows": [direct.step(step, given)["rows"][-1]["id"]]}]).text


def test_every_answer_says_which_factor_is_in_it_and_where():
    question = "What is the margin of safety?"
    assert "The factor of 2 is counted once, in the margin. No other factor is counted." in text_of(PLATE + "Use a factor of safety of 2. ", "margin", {"strength": "300 MPa", "stress": "100 MPa", "factor": "2"}, question)
    assert "No factor of safety is counted." in text_of(PLATE, "margin", {"strength": "300 MPa", "stress": "100 MPa"}, question)
    assert "The factor of 2 is counted once, on the load. No other factor is counted." in text_of(BOLTS + "Use a factor of safety of 2. ", "count", {"needed": "100 kN", "each": "12 kN", "factor": "2"}, "How many bolts are needed?")


def test_results_with_and_without_the_factor_are_told_apart():
    line = factor_line([("Margin of safety, with the factor of 2 counted: a", frozenset({(2.0, "in the margin")})), ("Average shear stress; b", frozenset())])
    assert line == "The factor of 2 is counted once, in the margin, for “Margin of safety”. No factor of safety is counted for “Average shear stress”. No other factor is counted."


SECOND = ["Use a factor of safety of {} on the load, and the same on the strength. ", "Use a factor of safety of {} on the load and on the strength. ", "Use a factor of safety of {} on the load and an equal one on the strength. ",
          "Use a factor of safety of {} on the load, and a fitting factor equal to it. ", "The load and the strength each take a factor of safety of {}. "]


@pytest.mark.parametrize("words", SECOND)
@pytest.mark.parametrize("factor", ["2", "1.5"])
def test_a_second_factor_in_the_clause_of_the_first_is_asked_about(words, factor):
    for message, step, given in ((PLATE, "margin", {"strength": "300 MPa", "stress": "100 MPa"}), (BOLTS, "count", {"needed": "100 kN", "each": "12 kN"})):
        found = Direct(message + words.format(factor)).step(step, given | {"factor": factor})
        assert "rows" not in found and "once or twice" in found["needs"] and f"{float(factor) ** 2:g}" in found["needs"]


@pytest.mark.parametrize("words", ["Use a factor of safety of 2 on the load. ", "Use a factor of safety of 2 on the load, the strength is 300 MPa. ", "Use a factor of safety of 2 on the load and find the margin. ", "Each plate has a factor of safety of 2. ",
                                   "Use a factor of safety of 2 in all, on the load and the strength. ", "Both plates are 2 mm thick, and use a factor of safety of 2. ", "With a factor of safety of 2, what carries the same load? "])
def test_one_factor_is_not_asked_about(words):
    assert second_factor(PLATE + words, 2.0) == ""
