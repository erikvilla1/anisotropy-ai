"""A stated factor of safety on a flush scarf read from the sentence (ADR-0243 amendment 5): counted once where the sentence calls a number one, refused where
it does not, never left out in silence, and never held to be in a load because words say so. The model is played by plans written here: nothing calls one."""

import json
import re
from pathlib import Path

import pytest

from anisotropy_api import scarf_planner as sp
from anisotropy_api.planner import results_left
from anisotropy_api.scarf_factor import factor_stated, factors_said
from anisotropy_api.schemas import UnreadPart
from anisotropy_engine.scarf_description import describe_scarf

from test_scarf_planner import ALIKE as SCARF, ALIKE_VALUES as VALUES, plan, said, step


def asked(rest: str, *entries: dict, asks: str = "strength", table: dict | None = None):
    """A message of the scarf and `rest`, planned with its values and `entries`, then its last sentence as the question."""
    sentence = rest if table else f"{SCARF} {rest}"
    stated = [*([] if table else VALUES), *entries]
    question = rest.rpartition(". ")[2]
    steps = [step("describe", rest if table else SCARF.partition(",")[0], stated, not table)] if stated else []
    raw = plan(*steps, step("answer", question, question=question, asks=asks))
    return sentence, raw, sp.check_scarf_plan(raw, sentence, table or {})


HELD = describe_scarf(None, sp._stated([*VALUES, said("applied.load", "600", "N/mm")], f"{SCARF} It carries 600 N/mm.")[0] + [{"path": "units", "value": "mm-MPa", "unit": None}], True)


def settled(raw: dict, sentence: str, table: dict | None = None):
    with results_left():
        return sp.check_scarf_plan(raw, sentence, table or {})


def record(unread: list[dict]) -> list[tuple]:
    """The factors on the record of a message: what each comes to, where it is counted, and whether the message only compares it."""
    return [(part["factor"]["value"], part["factor"]["at"], *(["compared"] if part["factor"]["compared"] else [])) for part in unread if part["reason"] == "factor_stated"]


def others(unread: list[dict]) -> list[dict]:
    return [part for part in unread if part["reason"] != "factor_stated"]


ON = ["safety.factor"]


def test_the_largest_load_with_a_factor_of_two_is_half_of_what_the_scarf_carries():
    _, _, checked = asked("What is the largest load it can carry with a factor of safety of 2?", said("safety.factor", "2"))
    assert checked.ok, checked.reasons
    assert "a factor of safety of 2 on the load" in checked.steps[0]["line"] and record(checked.unread) == [(2, ON)] and not others(checked.unread)
    report = sp.worked({}, checked.steps)["report"]
    assert report["strength"]["allows"] == pytest.approx(525, rel=1e-3) and report["strength"]["load"] == pytest.approx(1050, rel=1e-3)


def test_a_scarf_that_carries_its_load_but_not_the_factor_is_not_kept():
    _, _, checked = asked("The load is 600 N/mm. The factor of safety is 2. Will it hold?", said("applied.load", "600", "N/mm"), said("safety.factor", "2"))
    assert checked.ok, checked.reasons
    strength = sp.worked({}, checked.steps)["report"]["strength"]
    assert strength["holds"] is True and strength["kept"] is False and strength["margin"] == pytest.approx(-0.125, abs=1e-3)


@pytest.mark.parametrize("words, value", [
    ("Use a safety factor of 1.5.", "1.5"), ("FoS 1.5.", "1.5"), ("It needs a 1.5 factor of safety.", "1.5"), ("The factor of safety for the 10 to 1 scarf is 2.", "2"),
    ("Keep a margin of safety of 0.5.", "1.5"), ("It must hold 1.5 times the load.", "1.5"), ("It has to carry 50 % more than the load.", "1.5"), ("It must hold 150 % of the load.", "1.5"),
    ("It has to carry twice the load.", "2"), ("Include a factor of safety of one and a half.", "1.5"), ("Apply an SF of 1.25 on the load.", "1.25"), ("With a safety factor of 2:1.", "2")])
def test_a_factor_is_read_by_whatever_name_and_never_left_out(words, value):
    load = said("applied.load", "600", "N/mm")
    sentence, _, checked = asked(f"The load is 600 N/mm. {words} Will it hold?", load, said("safety.factor", value))
    assert checked.ok, checked.reasons
    assert sp.worked({}, checked.steps)["report"]["safety"]["factor"] == float(value) and record(checked.unread) == [(float(value), ON)] and not others(checked.unread)
    _, raw, without = asked(f"The load is 600 N/mm. {words} Will it hold?", load)
    assert not without.ok and any("safety.factor" in reason for reason in without.reasons)
    kept = settled(raw, sentence)  # left out twice: the answer stands with the factor named as not counted
    assert kept.ok and record(kept.unread) == [(float(value), [])] and not others(kept.unread) and kept.unread[0]["quote"] in sentence


@pytest.mark.parametrize("value", ["10", "3", "0.4", "35", "16", "1.5"])
def test_a_number_not_called_a_factor_of_safety_is_refused_as_one(value):
    _, _, checked = asked("It has 16 plies. What load does it carry?", said("safety.factor", value))
    assert not checked.ok and any("factor of safety" in reason for reason in checked.reasons)


def test_a_load_said_to_have_the_factor_is_worked_as_the_plan_has_it_and_the_factor_named_where_it_is_not_counted():
    words = "The load is 600 N/mm, which already includes a factor of safety of 1.5. Will it hold?"
    load = said("applied.load", "600", "N/mm")
    _, _, twice = asked(words, load, said("safety.factor", "1.5"))
    assert twice.ok and record(twice.unread) == [(1.5, ON)], twice.reasons  # reads low, and the line says that it is counted
    _, _, once = asked(words, load)
    assert once.ok, once.reasons
    assert "safety" not in sp.worked({}, once.steps)["report"] and record(once.unread) == [(1.5, [])]
    _, _, asked_for = asked("The load is 600 N/mm, which does not include the factor of safety of 1.5 yet. Will it hold?", load, said("safety.factor", "1.5"))
    assert asked_for.ok, asked_for.reasons


@pytest.mark.parametrize("words", ["Design a repair that has a factor of safety of 1.5 at 600 N/mm.", "It must carry 600 N/mm and have a factor of safety of 1.5.",
                                   "It must be a joint which has a safety factor of 1.5 under 600 N/mm.", "Design it for 600 N/mm and include a factor of safety of 1.5."])
def test_a_repair_that_is_to_have_a_factor_counts_it(words):
    load = said("applied.load", "600", "N/mm")
    _, _, counted = asked(f"{words} Will it hold?", load, said("safety.factor", "1.5"))
    assert counted.ok, counted.reasons
    _, _, without = asked(f"{words} Will it hold?", load)
    assert not without.ok and any("safety.factor" in reason for reason in without.reasons)


@pytest.mark.parametrize("words", ["The factored load, SF 1.5, is 600 N/mm.", "600 N/mm is the ultimate load, factor of safety 1.5 included.", "The load is 600 N/mm ultimate (limit times a factor of safety of 1.5).",
                                   "The load with a factor of safety of 1.5 is 600 N/mm.", "Design a repair for 600 N/mm that has a factor of safety of 1.5.", "It has to carry 600 N/mm and has a factor of safety of 1.5."])
def test_a_load_that_may_have_the_factor_is_planned_either_way_and_a_factor_left_out_is_named(words):
    load = said("applied.load", "600", "N/mm")
    _, _, counted = asked(f"{words} Will it hold?", load, said("safety.factor", "1.5"))
    assert counted.ok, counted.reasons
    _, _, without = asked(f"{words} Will it hold?", load)
    assert without.ok, without.reasons
    assert record(without.unread) == [(1.5, [])] and not others(without.unread)


@pytest.mark.parametrize("words, factor", [("It must carry 1.5 x 600 N/mm.", 1.5), ("It must carry 600 N/mm times 1.5.", 1.5), ("It must carry 600 N/mm, factored by 1.5.", 1.5), ("It must carry double the 600 N/mm.", 2.0),
                                           ("The laminate's strength is 500 MPa and the load of 600 N/mm is multiplied by 1.5.", 1.5), ("Factored by 1.5, the load is 600 N/mm.", 1.5)])
def test_a_number_put_on_the_load_by_a_sign_or_a_word_is_not_left_out(words, factor):
    load = said("applied.load", "600", "N/mm")
    _, _, without = asked(f"{words} Will it hold?", load)
    assert not without.ok and any("safety.factor" in reason for reason in without.reasons)
    _, _, counted = asked(f"{words} Will it hold?", load, said("safety.factor", str(factor)))
    assert counted.ok, counted.reasons
    assert sp.worked({}, counted.steps)["report"]["safety"]["factor"] == factor


@pytest.mark.parametrize("words", ["The laminate's strength is factored by 0.8 for hot and wet.", "The film's strength was multiplied by 0.9 for moisture.", "The modulus is factored by 1.1.",
                                   "The length is the thickness multiplied by 20.", "The patch's thickness is the laminate's multiplied by 1.2."])
def test_a_number_put_on_a_strength_a_modulus_or_a_size_is_no_factor_of_safety(words):
    load = said("applied.load", "600", "N/mm")
    _, _, plain = asked(f"It must carry 600 N/mm. {words} Will it hold?", load)
    assert plain.ok, plain.reasons
    assert [part["reason"] for part in plain.unread] == ["not_used"] and "safety" not in sp.worked({}, plain.steps)["report"]  # left out of the plan, so named
    number = words.rstrip(".").split(" by ")[1].split()[0]
    _, _, counted = asked(f"It must carry 600 N/mm. {words} Will it hold?", load, said("safety.factor", number))
    assert not counted.ok


def test_a_knock_down_worked_into_the_strength_is_not_named_as_left_out():
    sentence = "It must carry 600 N/mm. The adhesive's shear strength is factored by 0.8. Will it hold?"
    held = [entry for entry in VALUES if entry["path"] != "adhesive.shear_strength"]
    whole = f"{SCARF} {sentence}"
    raw = plan(step("describe", SCARF.partition(",")[0], [*held, said("adhesive.shear_strength", "= 35 MPa * 0.8"), said("applied.load", "600", "N/mm")], True), step("answer", "Will it hold?", question="Will it hold?", asks="strength"))
    checked = sp.check_scarf_plan(raw, whole, {})
    assert checked.ok, checked.reasons
    assert not checked.unread


@pytest.mark.parametrize("words, path, values", [("What does it carry with the adhesive's shear strength of 35 MPa, and with it factored by 0.8?", "adhesive.shear_strength", [("35", "MPa"), ("= 35 MPa * 0.8", None)]),
                                                 ("Compare a bond line's thickness of 0.15 mm with that multiplied by 1.5.", "adhesive.thickness", [("0.15", "mm"), ("= 0.15 mm * 1.5", None)])])
def test_a_compared_value_worked_out_with_the_number_is_not_named_as_left_out(words, path, values):
    checked = sp.check_scarf_plan(plan(step("compare", words, [said(path, *value) for value in values], question=words)), words, HELD)
    assert checked.ok, checked.reasons
    assert not checked.unread
    raw = plan(step("compare", words, [said(path, *values[0]), said(path, "30" if "strength" in path else "0.3", values[0][1])], question=words))
    assert not sp.check_scarf_plan(raw, words, HELD).ok or sp.check_scarf_plan(raw, words, HELD).unread


@pytest.mark.parametrize("words", ["It must carry 600 N/mm with the laminate's strength factored by 1.2.", "It must carry 600 N/mm. That is multiplied by 1.2.", "The load on the 3 mm thickness is multiplied by 1.2, and it is 600 N/mm.",
                                   "The laminate sees 600 N/mm, or a stress of 200 MPa, which over its thickness is factored by 1.2."])
def test_a_number_that_may_be_put_on_the_load_or_on_something_else_is_named_where_it_is_not_counted(words):
    load = said("applied.load", "600", "N/mm")
    _, _, without = asked(f"{words} Will it hold?", load)
    assert without.ok, without.reasons
    assert record(without.unread) == [(1.2, [])] or not record(without.unread) and any("1.2" in part["quote"] for part in others(without.unread))
    _, _, counted = asked(f"{words} Will it hold?", load, said("safety.factor", "1.2"))
    assert counted.ok, counted.reasons


def test_a_factor_worked_into_the_load_is_refused():
    _, _, checked = asked("The load is 600 N/mm with a factor of safety of 1.5. Will it hold?", said("applied.load", "= 600 N/mm * 1.5"))
    assert not checked.ok and any("works the factor of safety into the value" in reason for reason in checked.reasons)


def test_a_multiple_of_the_load_worked_out_as_a_load_is_counted_once():
    _, _, checked = asked("The load is 600 N/mm. Will it hold twice that?", said("applied.load", "= 2 * 600 N/mm"))
    assert checked.ok, checked.reasons
    assert record(checked.unread) == [(2, ["applied.load"])] and not others(checked.unread)


def test_a_factor_with_no_number_is_named_as_not_counted():
    _, _, checked = asked("The load is 600 N/mm with the usual safety factor. Will it hold?", said("applied.load", "600", "N/mm"))
    assert checked.ok, checked.reasons
    assert record(checked.unread) == [(None, [])] and "usual safety factor" in checked.unread[0]["quote"] and not others(checked.unread)


def test_a_share_in_hand_can_be_read_two_ways_and_is_named_as_not_counted():
    _, _, checked = asked("The load is 600 N/mm. Will it hold with 50 % in hand?", said("applied.load", "600", "N/mm"))
    assert checked.ok, checked.reasons
    assert record(checked.unread) == [(None, [])] and "50 % in hand" in checked.unread[0]["quote"] and not others(checked.unread)


@pytest.mark.parametrize("words", ["What is the margin?", "What factor of safety does it have?", "Give the margin of safety."])
def test_a_factor_that_is_asked_for_is_not_one_left_out(words):
    _, _, checked = asked(f"The load is 600 N/mm. {words}", said("applied.load", "600", "N/mm"))
    assert checked.ok and not checked.unread, (checked.reasons, checked.unread)


def test_a_factor_stands_for_the_next_message_and_is_changed_or_taken_off_there():
    held = HELD | {"safety": {"factor": 1.5}}
    _, _, stays = asked("What load does it carry?", table=held)
    assert stays.ok and sp.worked(held, stays.steps)["report"]["safety"]["factor"] == 1.5
    _, _, other = asked("And with 2?", said("safety.factor", "2"), table=held)
    assert other.ok, other.reasons
    assert sp.worked(held, other.steps)["report"]["safety"]["factor"] == 2
    _, _, off = asked("What load does it carry with no factor of safety?", said("safety.factor", "1"), table=held)
    assert off.ok, off.reasons
    assert "safety" not in sp.worked(held, off.steps)["report"]
    _, _, kept_on = asked("What load does it carry with no factor of safety?", table=held)
    assert not kept_on.ok and any("takes the factor of safety off" in reason for reason in kept_on.reasons)


def test_factors_are_compared_and_every_row_counts_its_own():
    words = "Compare factors of safety of 1.5, 2 and 3."
    raw = plan(step("compare", words, [said("safety.factor", n) for n in ("1.5", "2", "3")], question="How do the factors of safety compare?"))
    checked = sp.check_scarf_plan(raw, words, HELD)
    assert checked.ok, checked.reasons
    assert "Compare the factor of safety: 1.5, 2, 3" in checked.steps[0]["line"]
    rows = sp.worked(HELD, checked.steps)["compared"][1]["rows"]
    assert [row["strength"]["allows"] for row in rows] == pytest.approx([700, 525, 350], rel=1e-3) and [row["strength"]["kept"] for row in rows] == [True, False, False]


def test_a_comparison_of_slopes_counts_the_factor_in_every_row():
    words = "Compare slopes of 10 and 20 to 1 with a factor of safety of 2."
    compare = step("compare", words, [said("scarf.slope", "10"), said("scarf.slope", "20")], question="How do the slopes compare?")
    alone = sp.check_scarf_plan(plan(compare), words, HELD)
    assert not alone.ok and any("no step counts" in reason for reason in alone.reasons)
    checked = sp.check_scarf_plan(plan(step("describe", "with a factor of safety of 2", [said("safety.factor", "2")]), compare), words, HELD)
    assert checked.ok, checked.reasons
    rows = sp.worked(HELD, checked.steps)["compared"][2]["rows"]
    assert [row["strength"]["allows"] for row in rows] == pytest.approx([525, 750], rel=1e-3) and all(row["safety"]["factor"] == 2 for row in rows)


def test_with_no_factor_the_answer_still_says_that_none_is_applied():
    _, _, checked = asked("What load does it carry?")
    report = sp.worked({}, checked.steps)["report"]
    assert "safety" not in report and any("factor of safety" in words for words in report["not_checked"])


@pytest.mark.parametrize("written, unit", [("0.5", None), ("1.5", "mm"), ("abc", None), ("-2", None)])
def test_what_is_no_factor_of_safety_is_refused(written, unit):
    assert factor_stated(written, unit, "with a factor of safety of 1.5 and 0.5 mm of film")[0] is None


def later(words: str, factor: str | None = None, instead: dict[str, str] | None = None) -> tuple[list[dict], bool]:
    """What a plan that counts `factor` leaves unread of `words`, and whether it stands at the first try. `instead`: the values it works another way."""
    values = [said(e["path"], *instead[e["path"]].split()) if e["path"] in (instead or {}) else e for e in VALUES]
    sentence, question = f"{SCARF} {words} What does it carry?", "What does it carry?"
    raw = plan(step("describe", SCARF.partition(",")[0], [*values, *([said("safety.factor", factor)] if factor else [])], True), step("answer", question, question=question, asks="strength"))
    once = sp.check_scarf_plan(raw, sentence, {})
    checked = once if once.ok else settled(raw, sentence)
    assert checked.ok, checked.reasons
    return checked.unread, once.ok


@pytest.mark.parametrize("words, factor, on_record", [
    ("Use a factor of safety of 1.5 on the load and a safety factor of 1.25 on the strengths.", "1.5", [(1.5, ON), (1.25, [])]), ("Use a material safety factor of 1.25 on the strengths.", None, [(1.25, [])]),
    ("Divide the strengths by a safety factor of 1.25 for heat.", None, [(1.25, [])]), ("Take a design factor of 1.25 off the laminate's strength.", None, [(1.25, [])]),
    ("Use a factor of safety of 1.5, and an FS of 1.25 for the fitting.", "1.5", [(1.5, ON), (1.25, [])]), ("Use an FS of 1.5 and 1.25 for the fitting.", "1.5", [(1.5, ON), (1.25, [])]),
    ("Use a safety factor of 1.25. It is for the strengths.", None, [(1.25, [])]), ("Use the usual safety factor.", None, [(None, [])]),
    ("Use a factor of safety of 1.5 on the load and the usual safety factor on the strengths.", "1.5", [(1.5, ON), (None, [])]), ("Use a factor of safety of 1.5. The usual safety factor applies to the strengths too.", "1.5", [(1.5, ON), (None, [])]),
    ("Use a safety factor of 1.25 on the strengths.", "1.25", [(1.25, ON)]), ("Use a factor of safety of 1.25 on the load and a safety factor of 1.25 on the strengths.", "1.25", [(1.25, ON), (1.25, [])]),
    ("Use a factor of safety of 1.5 on the load. Keep that factor of safety.", "1.5", [(1.5, ON)]), ("Use a safety factor of 1.25 for the strength of the repair.", "1.25", [(1.25, ON)]),
    ("Use an FS of 1.5 and 1.5 for the fitting.", "1.5", [(1.5, ON), (1.5, [])]),
    ("Use a factor of safety of 1.5 and a second safety factor of 1.5 for heat.", "1.5", [(1.5, ON), (1.5, [])])])
def test_every_factor_of_a_message_is_on_the_record_once_for_each_place(words, factor, on_record):
    """Two of one value are two: which the engineer means is not worked out from the numbers."""
    unread, _ = later(words, factor)
    assert record(unread) == on_record and not others(unread)


@pytest.mark.parametrize("words, factored, on_record", [
    ("What is the load with the usual extra safety factor?", True, 1), ("Which length keeps the usual safety factor?", False, 1), ("What load can it carry with the safety factor?", True, 0), ("What load can it carry with the safety factor?", False, 1),
    ("What is the load and the factor of safety?", False, 0), ("What is the margin of safety?", True, 0), ("Apply the same factor again.", True, 1), ("Apply a safety factor.", True, 1), ("Keep a healthy margin.", True, 1),
    ("Take the factor of safety off.", True, 0), ("Use the usual knock-down factor with a slope of 20.", False, 1), ("The strength has a knock-down factor of 0.8.", False, 0)])
def test_a_factor_with_no_number_is_on_the_record_unless_it_is_asked_for_or_is_the_one_counted(words, factored, on_record):
    assert record(factors_said(words, table={"safety": {"factor": 1.5}} if factored else {})[0]) == [(None, [])] * on_record


@pytest.mark.parametrize("words, factored, on_record", [
    ("What does it carry with the load factored?", False, 1), ("What does it carry if the load is factored?", False, 1), ("The load should be factored up.", False, 1), ("With the load of 600 N/mm factored, will it hold?", False, 1),
    ("Work it with the load factored by the usual amount.", False, 1), ("What does it carry with the load factored?", True, 0), ("The load is already factored.", False, 0), ("The factored load is 600 N/mm.", False, 0),
    ("The load is not factored.", False, 0), ("What does it carry without the load factored?", False, 0), ("Is the load factored?", False, 0), ("With the load factored (1.5).", False, 0), ("With heat and moisture factored in.", False, 0)])
def test_a_load_to_be_factored_with_no_number_is_a_factor_not_counted(words, factored, on_record):
    assert record(factors_said(words, table={"safety": {"factor": 1.5}} if factored else {})[0]) == [(None, [])] * on_record


def test_a_message_that_is_not_worked_has_its_factors_on_the_record_too():
    assert record(sp.factors_of("Weld it with a factor of safety of 1.5, and 2 for heat.")) == [(1.5, []), (2, [])]


def test_a_strength_written_out_with_its_safety_factor_in_it_is_used():
    words = "The laminate's strength is 500 MPa, with a safety factor of 1.25 on the laminate's strength 400 MPa."
    unread, stands = later(words, None, {"both.tension_strength": "400 MPa"})
    assert stands and record(unread) == [(1.25, ["laminate.tension_strength", "patch.tension_strength"])]
    unread, stands = later(words)
    assert not stands and record(unread) == [(1.25, [])]


@pytest.mark.parametrize("words", ["and derate by 1.25 for heat", "and 1.25 on the plate's strength", "and another 1.25 for heat"])
def test_a_number_that_is_not_called_a_factor_is_left_out_like_any_other(words):
    _, _, checked = asked(f"Use an FS of 1.25 on the load {words}. What load does it carry?", said("safety.factor", "1.25"))
    assert checked.ok and record(checked.unread) == [(1.25, ON)] and [part["reason"] for part in others(checked.unread)] == ["not_used"]


@pytest.mark.parametrize("words", ["Halve the laminate's strength for heat.", "Halving the laminate's strength covers heat."])
def test_a_strength_halved_by_a_verb_is_named_where_the_plan_misses_it(words):
    """The solver review's fault G."""
    _, _, checked = asked(f"{words} What load does it carry?")
    assert checked.ok, checked.reasons
    assert [part["reason"] for part in checked.unread] == ["not_used"], checked.unread


WITH_FACTOR = describe_scarf(HELD, [{"path": "safety.factor", "value": 1.5, "unit": None}], False)
LOAD_ASKED = "What is the largest load?"


def given(words: str, *entries: dict, table: dict = WITH_FACTOR, compare: list[dict] | None = None):
    """The record of a message to a scarf that has a factor of safety, with the reasons of what it leaves out, and the load allowed."""
    sentence = f"{words} The slope is 20 to 1. {LOAD_ASKED}"
    asks = step("compare", words, compare, question=LOAD_ASKED) if compare else step("answer", LOAD_ASKED, question=LOAD_ASKED, asks="strength")
    checked = settled(plan(step("describe", words, [said("scarf.slope", "20"), *entries], False), asks), sentence, table)
    assert checked.ok, checked.reasons
    report = sp.worked(table, checked.steps)["report"]
    return record(checked.unread), [part["reason"] for part in others(checked.unread)], report["strength"].get("allows")


@pytest.mark.parametrize("words", [
    "Use a second factor of safety of {} for heat.", "Add a further factor of safety of {} for heat.", "Use another FS of {} for the fitting.", "Put an extra factor of safety of {} on it.", "Use an FS of {} on top of that.",
    "Use a safety factor of {} for heat as well.", "Keep the factor of safety of {}.", "It must hold {} times the load.", "The safety factor is now {}.", "Allow a further {} safety factor for damage."])
def test_a_factor_given_to_a_scarf_that_has_one_is_said_whatever_the_words(words):
    """No list of words that mean "one more": each is on the record, in the load where the plan states it and nowhere where the plan leaves it out."""
    for entries, at in (((), []), ((said("safety.factor", "1.5"),), ON)):
        on_record, reasons, allows = given(words.format("1.5"), *entries)
        assert on_record == [(1.5, at)] and not reasons and allows == pytest.approx(1000, rel=1e-3)
    assert given(words.format("1.25"), said("safety.factor", "1.25"))[::2] == ([(1.25, ON)], pytest.approx(1200, rel=1e-3))
    assert given(words.format("1.25"))[::2] == ([(1.25, [])], pytest.approx(1000, rel=1e-3))


def test_a_factor_worked_into_the_load_is_on_the_record_there_and_one_only_said_to_be_in_it_is_not():
    assert given("The load was 600 N/mm. Now it must hold 1.5 times the load.", said("applied.load", "= 1.5 * 600 N/mm"))[0] == [(1.5, ["applied.load"])]
    assert given("The load of 600 N/mm already includes a factor of safety of 1.5.")[0] == [(1.5, [])]
    assert given("The load of 600 N/mm already includes a factor of safety of 1.5, and use another factor of safety of 2 for heat.")[0] == [(1.5, []), (2, [])]


def test_what_a_message_does_with_its_factor_is_on_the_record():
    assert given("Use a factor of safety of 1.5.", said("safety.factor", "1.5"), table=HELD)[0] == [(1.5, ON)]
    assert given("Take the factor of safety off.", said("safety.factor", "1"))[0] == []
    assert given("Make it so.")[0] == [] and given("Keep the factor of safety.")[0] == []
    assert given("Compare factors of safety of 1.5 and 2.", compare=[said("safety.factor", "1.5"), said("safety.factor", "2")])[0] == [(1.5, [], "compared"), (2, [], "compared")]
    _, _, anew = asked("The load is 600 N/mm. The factor of safety is 2. Will it hold?", said("applied.load", "600", "N/mm"), said("safety.factor", "2"))
    assert record(anew.unread) == [(2, ON)] and not others(anew.unread)


@pytest.mark.parametrize("words, piece", [
    ("a factor of safety of two hundred", "2"), ("a factor of safety of two thousand", "2"), ("a factor of safety of a hundred and two", "2"), ("a factor of safety of twenty five percent", "5 %"), ("a factor of safety of twenty-five", "5"),
    ("a factor of safety of two hundred and fifty percent", "50 %"), ("a factor of safety of 2 and a half", "2"), ("a safety factor of 2 1/2", "2"), ("a factor of safety of 2 and ½", "2"), ("a factor of safety of two point five", "2"),
    ("a factor of safety of 1.5 squared", "1.5"), ("a factor of safety of 2^3", "2"), ("a factor of safety of 1.5 and a bit", "1.5"), ("a factor of safety of the square root of 2", "2")])
def test_a_number_that_is_not_read_whole_is_never_the_factor_and_is_named(words, piece):
    """VR-289: "two hundred" was counted as 2, with nothing named."""
    assert factor_stated(piece.removesuffix(" %"), "%" if "%" in piece else None, f"Use {words}.")[0] is None
    assert record(factors_said(f"Use {words}.")[0]) == [(None, [])]
    held = record(factors_said(f"Use {words.replace('a ', 'the ', 1)}.", table={"safety": {"factor": 1.5}})[0])
    assert held == [(None, [])]  # beside a factor that is counted too: it is not that one said again
    _, raw, _ = asked(f"Use {words}. What load does it carry?")
    kept = settled(raw, f"{SCARF} Use {words}. What load does it carry?")
    assert kept.ok and record(kept.unread) == [(None, [])], (kept.reasons, kept.unread)


@pytest.mark.parametrize("words, factor", [
    ("a factor of safety of two and a half", 2.5), ("a factor of safety of one point five", 1.5), ("a factor of safety of 2, half the load", 2), ("a factor of safety of 1.5 and 600 N/mm", 1.5), ("a factor of safety of two for 16 plies", 2),
    ("a factor of safety of 2 with a 1/20 slope", 2), ("a factor of safety of 2 and 100 N/mm", 2), ("a safety factor of 2 at 20 to 1", 2), ("a factor of safety of 2 and half the load", 2)])
def test_a_number_that_is_read_whole_is_still_the_factor(words, factor):
    assert factor_stated(str(factor), None, f"Use {words}.") == (factor, None)
    assert record(factors_said(f"Use {words}.")[0]) == [(factor, [])]


def test_a_piece_of_a_longer_number_worked_into_the_load_is_named():
    words = "The load is 6 N/mm. Will it hold two hundred times the load?"
    _, _, checked = asked(words, said("applied.load", "= 2 * 6 N/mm"))
    assert checked.ok and [part["reason"] for part in others(checked.unread)] == ["not_used"], (checked.reasons, checked.unread)


@pytest.mark.parametrize("words", [
    "The plate is already cut, so use a factor of safety of 1.5.",
    "The plate is already cut and I want a factor of safety of 1.5.",
    "As already agreed with the customer, use a factor of safety of 1.5.",
    "The customer already asked for a factor of safety of 1.5.",
    "I already told you to use a factor of safety of 1.5.",
    "The factor of safety was already set at 1.5 by the customer.",
    "The factor of safety is already fixed at 1.5.",
    "The requirement contains a factor of safety of 1.5.",
    "The specification includes a factor of safety of 1.5.",
    "The standard includes a factor of safety of 1.5.",
    "Our design rule includes a factor of safety of 1.5.",
    "The drawing is included and asks for a factor of safety of 1.5.",
    "The patch has been applied, use a factor of safety of 1.5.",
    "The load was applied slowly, with a factor of safety of 1.5.",
    "The load is applied in tension and has a factor of safety of 1.5 to meet.",
    "Once the load has been applied it must keep a factor of safety of 1.5.",
    "Is it still safe with a factor of safety of 1.5 once the patch has been applied?",
    "The load does not yet have the factor of safety of 1.5.",
    "The load is without the factor of safety of 1.5.",
    "The load excludes the factor of safety of 1.5.",
    "Our load already leaves out the factor of safety of 1.5.",
    "The load is already the limit load, so a factor of safety of 1.5 is needed.",
    "This limit load already covers gusts, add a factor of safety of 1.5.",
    "The load already includes a 1.2 dynamic factor, use a factor of safety of 1.5 on top.",
    "The load already includes heat, so use a factor of safety of 1.5.",
    "The load includes a gust, so apply a factor of safety of 1.5.",
])
def test_already_said_of_something_else_than_the_load_never_puts_the_factor_in_it(words):
    """The reviewer's 26 sentences: each asks for the factor, and none may leave it out of the load as if it were in it."""
    message = f"The load is 1200 N/mm. {words} What is the largest load it can carry?"
    assert [one for one in record(factors_said(message, table={"applied": {"load": 1200}})[0]) if one[0]] == [(1.5, [])]
    assert factor_stated("1.5", None, message) == (1.5, None)


def test_a_factor_beside_an_already_of_something_else_is_counted_where_the_plan_states_it_and_named_where_it_does_not():
    words = "The plate is already cut, so use a factor of safety of 1.5."
    unread, stands = later(words, "1.5")
    assert stands and record(unread) == [(1.5, ON)]
    unread, stands = later(words)
    assert not stands and record(unread) == [(1.5, [])]


# What the words say a load or a strength has in it already: plainly, of another load, of a paper about the load, taken back, of one strength alone (the reviewer's, VR-549), and 20 of the
# same kind written before the mend was run (one of them, "1.5 in pounds", has its own test below)
IN_IT_ALREADY = [
    "The load is 600 N/mm, which already includes a factor of safety of 1.5.",
    "The load of 600 N/mm already includes a factor of safety of 1.5.",
    "The load of 600 N/mm already includes a 1.5 factor of safety.",
    "The load includes a factor of safety of 1.5.",
    "It must carry a load of 600 N/mm, which already includes a factor of safety of 1.5.",
    "Does the repair hold 600 N/mm, which already includes an SF of 1.5?",
    "The load is 600 N/mm and already includes a factor of safety of 1.5.",
    "The load is 600 N/mm and a factor of safety of 1.5 is already in it.",
    "A factor of safety of 1.5 is already in the load.",
    "The factor of safety of 1.5 was included in the load.",
    "The 1.5 factor of safety is already in the design load.",
    "The load is already factored by 1.5.",
    "The load of 600 N/mm has already been multiplied by a factor of safety of 1.5.",
    "The load of 600 N/mm already includes a factor of safety of 1.5, so do not add it again.",
    "The load of 600 N/mm already includes a factor of safety of 1.5, will it hold?",
    "Our limit load of 1,200 N/mm already has a safety factor of 1.5 in it.",
    "A factor of safety of 1.5 is already in the strengths.",
    "The strengths already include a factor of safety of 1.5.",
    "The allowables already have a safety factor of 1.5.",
    "The load is 600 N/mm and the strengths already include a factor of safety of 1.5.",
    "The strength of 500 MPa already includes a factor of safety of 1.5.",
    "The limit load is 1200 N/mm. The ultimate load already includes a factor of safety of 1.5.",
    "The limit load is 1200 N/mm. The ultimate load already has the factor of safety of 1.5 in it.",
    "The working load is 1200 N/mm. The design load includes a factor of safety of 1.5.",
    "The service load is 1200 N/mm. A factor of safety of 1.5 is included in the design load.",
    "The tension load is 1200 N/mm. The shear load already includes a factor of safety of 1.5.",
    "The factored load already includes a factor of safety of 1.5. The unfactored load is 1200 N/mm.",
    "The load is 1200 N/mm. All loads already include a factor of safety of 1.5 except this one.",
    "The load is 1200 N/mm. Our loads already include a factor of safety of 1.5, apart from the 1200 N/mm.",
    "The load is 1200 N/mm. A factor of safety of 1.5 is in the load spec, so use it.",
    "The load is 1200 N/mm. The factor of safety of 1.5 is in the load sheet you have to follow.",
    "The load is 1200 N/mm. The factor of safety of 1.5 is in the load report.",
    "The load is 1200 N/mm. A factor of safety of 1.5 is in the load case description, use it.",
    "The load is 1200 N/mm. A factor of safety of 1.5 is in the design load requirements.",
    "The load is 1200 N/mm. A factor of safety of 1.5 is included in the load requirements of the customer.",
    "The load is 1200 N/mm. The load already includes a factor of safety of 1.5. Sorry, it does not, please add it.",
    "The load is 1200 N/mm. The load already includes a factor of safety of 1.5, said the customer, who was mistaken.",
    "The load is 1200 N/mm. The load already includes a factor of safety of 1.5 as a target.",
    "The load is 1200 N/mm. A factor of safety of 1.5 is included in the load from now on.",
    "The load is 1200 N/mm. The load has already been multiplied by 1.5 in the spreadsheet column B, 1200 N/mm is column A.",
    "The load is 1200 N/mm. The laminate strength already includes a factor of safety of 1.5.",
    "The load is 1200 N/mm. The compression strength already includes a factor of safety of 1.5.",
    "The load is 1200 N/mm. The adhesive's shear strength already includes a factor of safety of 1.5.",
    "The load is 1200 N/mm. Our stress office put a factor of safety of 1.5 in the load already.",
    "The load is 1200 N/mm. The load you see has had its factor of safety of 1.5.",
    "The load is 1200 N/mm. There is a factor of safety of 1.5 baked into that load.",
    "The load is 1200 N/mm. That load carries a factor of safety of 1.5 already.",
    "The load is 1200 N/mm. The load is inclusive of a factor of safety of 1.5.",
    "The load is 1200 N/mm. No need to add a factor of safety of 1.5, the load has it.",
    "The load is 1200 N/mm. The load already includes a factor of safety of 1.5, or it should.",
    "The load is 1200 N/mm. The landing load already includes a factor of safety of 1.5, the load here is the gust load.",
    "The load is 1200 N/mm. In the test plan the load already includes a factor of safety of 1.5.",
    "The load is 1200 N/mm. The load already includes a factor of safety of 1.5 for the wing, this is the flap.",
    "The load is 1200 N/mm. Next month the load already includes a factor of safety of 1.5.",
    "The load is 1200 N/mm. The load envelope already includes a factor of safety of 1.5.",
    "The load is 1200 N/mm. A factor of safety of 1.5 is in the load, and I want one on top too.",
    "The load is 1200 N/mm. The peak load already includes a factor of safety of 1.5, I gave the mean load.",
    "The load is 1200 N/mm. The strengths I gave are allowables, with a factor of safety of 1.5 taken already.",
    "The load is 1200 N/mm. The patch strength already includes a factor of safety of 1.5, the plate's does not.",
    "The load is 1200 N/mm. The strengths in the handbook already include a factor of safety of 1.5, mine are raw.",
    "The load is 1200 N/mm. The load already includes the factor of safety of 1.5 that you should use.",
    "The load is 1200 N/mm. The load limit already includes a factor of safety of 1.5.",
]


@pytest.mark.parametrize("words", IN_IT_ALREADY)
def test_no_words_put_a_factor_in_a_load_or_a_strength(words):
    """Which load is meant, and whether it still holds, is the engineer's to say: a plan may count the factor, and one that does not has it named and asked about."""
    message = f"{words} What is the largest load it can carry?"
    table = {"applied": {"load": 1200}, "laminate": {"tension_strength": 500}, "adhesive": {"shear_strength": 25}}
    assert [one for one in record(factors_said(message, table=table)[0]) if one[0]] == [(1.5, [])]
    assert [one for one in record(factors_said(message, 1.5, table=table)[0]) if one[0]] == [(1.5, ON)]
    assert factor_stated("1.5", None, message) == (1.5, None)


@pytest.mark.parametrize("words", IN_IT_ALREADY)
def test_a_factor_said_to_be_in_a_load_is_in_the_answer_or_named_whichever_way_the_plan_goes(words):
    message = words.replace("1,200", "1200").replace("600", "1200")
    load = [said("applied.load", "1200", "N/mm")] if "1200" in message else []
    for entries, at in ((load, []), ([*load, said("safety.factor", "1.5")], ON)):
        sentence, raw, checked = asked(message + " What is the largest load it can carry?", *entries)
        if not checked.ok:
            checked = settled(raw, sentence)  # as after the model's one more try
        if not checked.ok:  # "please add it" planned by no step: there is no answer, and the factor is on the record of a message not worked
            assert "add it" in checked.reasons[0] and [one for one in record(sp.factors_of(sentence)) if one[0]] == [(1.5, [])]
            continue
        assert [one for one in record(checked.unread) if one[0]] == [(1.5, at)]


def test_a_factor_whose_number_is_read_as_inches_is_named_and_not_counted():
    """"1.5 in pounds": the number is read as a length, so the factor cannot be counted. A limit, on the safe side: the words are quoted twice."""
    _, _, checked = asked("The load is 1200 N/mm. The load already includes a factor of safety of 1.5 in pounds, not here. What is the largest load it can carry?", said("applied.load", "1200", "N/mm"))
    assert checked.ok and record(checked.unread) == [(None, [])] and [part["reason"] for part in others(checked.unread)] == ["not_used"]


def test_a_factor_in_service_is_a_factor_and_a_plan_without_it_goes_back():
    """The "in" of "2 in service" is no inch (`_NO_INCH`, shared with the bolted page), so the factor is one to count and no plan leaves it out."""
    _, _, checked = asked("The load is 1200 N/mm. Use a factor of safety of 2 in service. What is the largest load it can carry?", said("applied.load", "1200", "N/mm"))
    assert not checked.ok and "factor of safety (2)" in checked.reasons[0]


@pytest.mark.parametrize("words", [
    "Does the load of 600 N/mm already include a factor of safety of 1.5?",
    "The load already includes a factor of safety of 1.5?",
    "The load already includes a factor of safety of 1.5, right?",
    "Check if the load already includes a factor of safety of 1.5.",
    "The load of 600 N/mm must already include a factor of safety of 1.5.",
    "The load has a factor of safety of 1.5.",
    "The load is 600 N/mm and has a factor of safety of 1.5 to meet.",
    "For these loads include a factor of safety of 1.5.",
    "Use a factor of safety of 1.5 in the load.",
    "Make sure a factor of safety of 1.5 is included in the load.",
    "The old load already includes a factor of safety of 1.5.",
    "The gust load already includes a factor of safety of 1.5.",
    "The limit load is 800 N/mm. The ultimate load of 1200 N/mm already includes a factor of safety of 1.5.",
    "The load of 600 N/mm already includes a factor of safety of 1.5 and the load of 300 N/mm does not.",
    "The load includes a factor of safety of 1.5 that should be removed.",
    "The requirement is 600 N/mm and includes a factor of safety of 1.5.",
    "A repair that holds 600 N/mm already includes a factor of safety of 1.5.",
    "It already includes a factor of safety of 1.5.",
    "The load is not the one that already includes a factor of safety of 1.5.",
    "The load of 600 N/mm already includes gusts and needs a factor of safety of 1.5.",
    "The strength data already includes scatter, use a factor of safety of 1.5.",
    "The load of 600 N/mm already includes heat, a factor of safety of 1.5 is needed.",
    "Instead of a load that already includes a factor of safety of 1.5, use 600 N/mm.",
    "The load included a factor of safety of 1.5.",
    "The load, which had a factor of safety of 1.5, is 600 N/mm.",
])
def test_a_load_not_plainly_said_to_have_this_factor_does_not_have_it(words):
    """Asked, denied, doubted, said of another load or of the past, or asked for: a plan may count the factor, and one that does not has it named."""
    assert record(factors_said(words, table={"applied": {"load": 600}})[0]) == [(1.5, [])]
    assert factor_stated("1.5", None, words) == (1.5, None)


@pytest.mark.parametrize("words", [
    "Use a factor of safety of 1.5 each for heat and for the fitting.",
    "Use a factor of safety of 1.5 for heat and for the fitting, one on top of the other.",
    "Use a factor of safety of 1.5 for heat and for the fitting.",
    "Heat and the fitting each need a factor of safety of 1.5.",
    "Both heat and the fitting need a factor of safety of 1.5.",
    "For both heat and the fitting use a factor of safety of 1.5.",
    "A factor of safety of 1.5 on heat, ditto on the fitting.",
    "A factor of safety of 1.5 on heat, and likewise for the fitting.",
    "A factor of safety of 1.5 for heat, moisture too.",
    "A factor of safety of 1.5 for heat, and for the fitting as well.",
    "A factor of safety of 1.5 for heat as well as for the fitting.",
    "Use a factor of safety of 1.5 and another for heat, the same size.",
    "Use a factor of safety of 1.5 and one like it for heat.",
    "Use a factor of safety of 1.5 for heat and the same for the fitting.",
    "Use a factor of safety of 1.5 for heat, same again for the fitting.",
    "Use a factor of safety of 1.5 on the load and the strengths.",
    "Use a factor of safety of 1.5 on the load and on the strengths.",
    "Use factors of safety of 1.5 for heat and the fitting.",
    "Use a factor of safety of 1.5 apiece for heat and the fitting.",
    "Heat needs a factor of safety of 1.5 and so does the fitting.",
    "Use a factor of safety of 1.5 for heat. Ditto for the fitting.",
    "Use a factor of safety of 1.5 for heat. The same for the fitting.",
    "Use a factor of safety of 1.5 for heat. The fitting needs one too.",
    "Use a factor of safety of 1.5 for heat. The fitting as well.",
    "Use a factor of safety of 1.5 on the 1200 N/mm each for heat and for the fitting.",
    "Use a 1.5 factor of safety once for heat and once for the fitting.",
    "Use a factor of safety of 1.5 for heat, then for the fitting.",
    "Use a factor of safety of 1.5 separately for heat and for the fitting.",
    "Use a factor of safety of 1.5 for both heat and the fitting.",
    "Use a factor of safety of 1.5 twice.",
    "Apply the 1.5 factor of safety two times.",
    "Use an SF of 1.5 each for heat and for the fitting, and 2 for damage.",
    "Use a factor of safety of 1.5 again.",
    "Use a factor of safety of 1.5 for heat, moisture and damage.",
    "Use FoS 1.5 for both the heat and the fitting effects.",
    "We need a safety factor of 1.5 for each of these: heat, damage.",
    "Apply a safety factor of 1.5 for heat, and apply it again for the fitting.",
    "Apply a safety factor of 1.5 for heat, and apply it a second time for the fitting.",
    "Safety factor 1.5 on the load, and on the strengths as well.",
    "The factor of safety is 1.5 for heat. Do the same for the fitting.",
    "The factor of safety is 1.5 for heat. And for the fitting.",
    "The factor of safety is 1.5 for heat; the fitting has the same.",
    "Two effects, heat and damage, each with a factor of safety of 1.5.",
    "Fatigue and heat each carry a safety factor of 1.5.",
    "Use a factor of safety of 1.5 per effect: heat and damage.",
    "Use a factor of safety of 1.5 on both the load and the strengths.",
    "Put a factor of safety of 1.5 on heat and one on the fitting.",
    "Put a factor of safety of 1.5 on heat and an equal one on the fitting.",
    "Heat gets a factor of safety of 1.5, the fitting gets it too.",
    "Use a factor of safety of 1.5 for heat, with an identical one for the fitting.",
    "The factor of safety is 1.5 for heat and it is the same for the fitting.",
    "Use a safety factor of 1.5 for heat, damage gets the same.",
    "Use a safety factor of 1.5 multiplied by itself.",
    "Apply a safety factor of 1.5 due to ageing and due to lightning.",
    "A safety factor of 1.5 goes on ageing and on impact.",
    "Ageing: safety factor 1.5. Impact: likewise.",
    "With a safety factor of 1.5 for ageing, and also for impact.",
    "A safety factor of 1.5 for ageing. Impact needs the same.",
    "A safety factor of 1.5 covers ageing, another covers impact.",
    "A safety factor of 1.5 for ageing and as much for impact.",
    "We add a safety factor of 1.5 to the load and again to the strengths.",
    "Ageing and impact both have a safety factor of 1.5.",
])
def test_one_factor_that_may_be_asked_for_more_than_once_has_a_second_entry_in_its_own_words(words):
    """Counted once in silence, 1.5 for heat and 1.5 for the fitting read 50 % high. The second entry has no number and is in no value."""
    first, *more = [part for part in factors_said(words, 1.5, table={"safety": {"factor": 1.5}})[0]]
    assert first["factor"]["value"] == 1.5 and first["factor"]["at"] == ON and "repeats" not in first["factor"]
    again = [part for part in more if part["factor"].get("repeats")]
    assert len(again) == 1 and again[0]["quote"] in words and again[0]["factor"] == {"value": None, "at": [], "compared": False, "repeats": True}


@pytest.mark.parametrize("words", [
    "Use a factor of safety of 1.5.",
    "Use a factor of safety of 1.5 on both sides.",
    "Use a factor of safety of 1.5 for both plates.",
    "Use a factor of safety of 1.5 on each of the two laminates.",
    "Use a factor of safety of 1.5 in both tension and compression.",
    "Use a factor of safety of 1.5 with the same laminate and the same slope.",
    "Use a factor of safety of 1.5, with the same adhesive.",
    "Use a factor of safety of 1.5 too.",
    "Use a factor of safety of 1.5 as well.",
    "Use a safety factor of 1.5 for heat as well.",
    "Use an FS of 1.5 on top of that.",
    "Use a factor of safety of 1.5 on top of the load.",
    "Use a factor of safety of 1.5 and another FS of 1.25 for heat.",
    "Use an FS of 1.5 on the load and another 1.25 for heat.",
    "Use a factor of safety of 1.5 and a second safety factor of 2 for heat.",
    "Use a factor of safety of 1.5 and also 2 for the fitting.",
    "Use an FS of 1.5 and 1.25 for the fitting.",
    "Use a factor of safety of 1.5 on the load and a safety factor of 1.25 on the strengths.",
    "Use a factor of safety of 1.5, and what length does it need as well?",
    "Use a factor of safety of 1.5, then check the load again.",
    "Use a factor of safety of 1.5. The patch is the same.",
    "Use a factor of safety of 1.5. The patch is the same as the laminate.",
    "Use a factor of safety of 1.5. The patch has the same layup.",
    "Use a factor of safety of 1.5. Both plates are the same.",
    "Use a factor of safety of 1.5. What length does it need too?",
    "Both plates are 16 plies of 0.2 mm each and the factor of safety is 1.5.",
    "Use a factor of safety of 1.5, with 16 plies of 0.2 mm each.",
    "Use a factor of safety of 1.5 for the laminate and for the patch.",
    "Use a factor of safety of 1.5 with a slope of 20 to 1 on both sides.",
    "The factor of safety is 1.5 and the patch is the same.",
    "It must carry 600 N/mm with a factor of safety of 1.5 at the same time.",
    "Compare factors of safety of 1.5 and 2.",
    "Use a factor of safety of 1.5 on the load and find the strength.",
    "Keep the factor of safety of 1.5 for the new load too.",
    "The slope is 20 to 1 on both sides and the factor of safety is 1.5.",
    "Use a factor of safety of 1.5 and a slope of 30 for both the plate and the patch.",
    "With a factor of safety of 1.5, what is the largest load?",
    "Use a factor of safety of 1.5 and tell me the length too.",
    "Both the laminate and the patch have 16 plies, use a factor of safety of 1.5.",
    "The factor of safety is 1.5. The adhesive is the same on both sides.",
    "Each step is 0.5 in long and the factor of safety is 1.5.",
    "Use a factor of safety of 1.5 on the load. The film is 0.2 mm thick.",
    "I need a factor of safety of 1.5 for this repair and for the next one.",
    "Now use a factor of safety of 1.5 and keep the rest the same.",
    "Keep everything the same but with a factor of safety of 1.5.",
    "Is it still safe with a factor of safety of 1.5? The load is the same.",
    "Use a factor of safety of 1.5. Keep the same laminate for the patch.",
    "Change the factor of safety to 1.5, everything else stays the same.",
    "Use a factor of safety of 1.5. Everything else is the same.",
    "Make the patch of the same material and use a factor of safety of 1.5.",
    "Use a factor of safety of 1.5 and solve it again.",
    "The factor of safety is 1.5, as each customer asks.",
    "Use a factor of safety of 1.5 on the load, as the FAA requires it.",
    "Use a factor of safety of 1.5 because the customer needs it.",
    "What load does it carry with a factor of safety of 1.5, and with a longer slope as well?",
    "The repair needs a safety factor of 1.5, and the panel is 16 plies on both sides.",
    "Add a safety factor of 1.5 to the load and use a film adhesive.",
    "We want a safety factor of 1.5 under tension.",
    "A safety factor of 1.5 is what the manual asks, so apply it.",
    "With a safety factor of 1.5, is the repair strong enough?",
    "Raise the safety factor to 1.5 and keep the slope and the patch.",
    "The safety factor is 1.5. For the patch use the same tape.",
    "The safety factor is 1.5. The film is cured at the same time.",
    "A safety factor of 1.5 on the limit load, please.",
    "For the damaged skin, a safety factor of 1.5 and a slope of 30 to 1.",
])
def test_a_factor_asked_for_once_has_no_second_entry(words):
    assert not [part for part in factors_said(words)[0] if part["factor"].get("repeats")]


@pytest.mark.parametrize("words", ["Use a 1.5 factor of safety for damage plus 1.5 for heat.", "Use a safety factor 1.5 (heat), 1.5 (fitting).", "Use a factor of safety of 1.5 on heat. The fitting takes 1.5."])
def test_the_same_number_written_twice_is_named_as_a_number_not_used(words):
    unread, _ = later(words, "1.5")
    assert record(unread) == [(1.5, ON)] and [part["reason"] for part in others(unread)] == ["not_used"]


def test_a_second_factor_called_one_with_no_number_has_its_own_entry_and_no_third():
    assert record(factors_said("SF 1.5 on fatigue, and the same factor again on heat.")[0]) == [(1.5, []), (None, [])]


def test_the_mark_of_a_repeat_reaches_the_page_and_no_other_factor_carries_it():
    unread, stands = later("Use a factor of safety of 1.5 each for heat and for the fitting.", "1.5")
    first, again = [UnreadPart(**part).model_dump() for part in unread]
    assert stands and "repeats" not in first["factor"] and again == {"quote": "1.5 each for heat and for the fitting", "reason": "factor_stated",
                                                                     "factor": {"value": None, "at": [], "compared": False, "repeats": True}}


PHRASES = json.loads((Path(__file__).parent / "fixtures" / "scarf-factor-phrases.json").read_text(encoding="utf-8"))
_NUMBERS = {"two": 2, "one": 1, "three": 3, "half": 0.5, "hundred": 100, "five": 5}


def counted_and_said(words: str, factor: float | None) -> tuple[float, bool] | None:
    """The factor the table is given and whether anything of the words is named as not counted, for a plan that states `factor`; None where the plan is refused."""
    message = f"{SCARF} {words[0].upper()}{words[1:]}{'' if words[-1] in '.?' else '.'}{'' if words.endswith('?') else ' What does it carry?'}"
    question = message.rpartition(". ")[2]
    raw = plan(step("describe", SCARF.partition(",")[0], [*VALUES, *([said("safety.factor", f"{factor:g}")] if factor else [])], True), step("answer", question, question=question, asks="strength"))
    checked = settled(raw, message)
    if not checked.ok:
        return None
    given = [e["value"] for one in checked.steps if one["tool"] == "describe" for e in one["change"]["stated"] if e["path"] == "safety.factor"]
    return (given or [1])[0], any(part["reason"] != "factor_stated" or not part["factor"]["at"] for part in checked.unread)


@pytest.mark.parametrize("row", PHRASES["phrases"], ids=lambda row: row["words"])
def test_whatever_number_a_plan_takes_from_a_phrase_a_wrong_one_is_refused_or_said(row):
    """VR-287: 71 ways to write a factor, tried on the scarf. Each number of the phrase is stated as the factor in turn, and then none."""
    words, right = row["words"], row["right"]
    tried = {float(n.replace(",", ".")) for n in re.findall(r"\d+(?:[.,]\d+)?", words)} | {n for word, n in _NUMBERS.items() if re.search(rf"\b{word}\b", words)} | ({right} if isinstance(right, (int, float)) else set())
    for factor in sorted(n for n in tried if n >= 1):
        got = counted_and_said(words, factor)
        if factor == right:
            assert got is None if row.get("refused") else got == (right, "also" in row), (factor, got)
        else:
            assert got is None or got[1], f"{factor:g} is counted for {words!r} and nothing is said"
    alone = counted_and_said(words, None)
    assert alone is None or alone[0] == 1 and alone[1] == (right is not None), alone


@pytest.mark.parametrize("row", PHRASES["raised"], ids=lambda row: row["words"])
def test_words_that_raise_the_factor_are_never_dropped_in_silence(row):
    for factor in (1.5, None):
        got = counted_and_said(row["words"], factor)
        assert got is None or got[1], f"{factor} is counted where {row['right']} is right, and nothing is said"
