"""A factor of safety is counted where the message says it, by its place and not by its size (ADR-0248, factor_by_place)."""

import pytest

from anisotropy_api.direct import Direct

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
