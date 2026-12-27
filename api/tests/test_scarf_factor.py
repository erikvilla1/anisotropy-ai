"""A stated factor of safety on a flush scarf read from the sentence (ADR-0243 amendment 5): counted once where the sentence calls a number one, refused where
it does not, never left out in silence, and never counted on a load said to have it. The model is played by plans written here: nothing calls one."""

import pytest

from anisotropy_api import scarf_planner as sp
from anisotropy_api.planner import results_left
from anisotropy_api.scarf_factor import factor_stated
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


def test_the_largest_load_with_a_factor_of_two_is_half_of_what_the_scarf_carries():
    _, _, checked = asked("What is the largest load it can carry with a factor of safety of 2?", said("safety.factor", "2"))
    assert checked.ok, checked.reasons
    assert "a factor of safety of 2 on the load" in checked.steps[0]["line"] and not checked.unread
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
    assert sp.worked({}, checked.steps)["report"]["safety"]["factor"] == float(value) and not checked.unread
    _, raw, without = asked(f"The load is 600 N/mm. {words} Will it hold?", load)
    assert not without.ok and any("safety.factor" in reason for reason in without.reasons)
    kept = settled(raw, sentence)  # left out twice: the answer stands with the factor named as not counted
    assert kept.ok and [part["reason"] for part in kept.unread] == ["not_used"] and kept.unread[0]["quote"] in sentence


@pytest.mark.parametrize("value", ["10", "3", "0.4", "35", "16", "1.5"])
def test_a_number_not_called_a_factor_of_safety_is_refused_as_one(value):
    _, _, checked = asked("It has 16 plies. What load does it carry?", said("safety.factor", value))
    assert not checked.ok and any("factor of safety" in reason for reason in checked.reasons)


def test_a_load_said_to_have_the_factor_is_not_multiplied_again():
    words = "The load is 600 N/mm, which already includes a factor of safety of 1.5. Will it hold?"
    load = said("applied.load", "600", "N/mm")
    _, _, twice = asked(words, load, said("safety.factor", "1.5"))
    assert not twice.ok and any("in it already" in reason for reason in twice.reasons)
    _, _, once = asked(words, load)
    assert once.ok, once.reasons
    assert "safety" not in sp.worked({}, once.steps)["report"] and [part["reason"] for part in once.unread] == ["no_factor"]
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
    assert [part["reason"] for part in without.unread] == ["not_used"]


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
    assert [part["reason"] for part in without.unread if "200 MPa" not in part["quote"] or "1.2" in part["quote"]] == ["not_used"]
    _, _, counted = asked(f"{words} Will it hold?", load, said("safety.factor", "1.2"))
    assert counted.ok, counted.reasons


def test_a_factor_worked_into_the_load_is_refused():
    _, _, checked = asked("The load is 600 N/mm with a factor of safety of 1.5. Will it hold?", said("applied.load", "= 600 N/mm * 1.5"))
    assert not checked.ok and any("works the factor of safety into the value" in reason for reason in checked.reasons)


def test_a_multiple_of_the_load_worked_out_as_a_load_is_counted_once():
    _, _, checked = asked("The load is 600 N/mm. Will it hold twice that?", said("applied.load", "= 2 * 600 N/mm"))
    assert checked.ok, checked.reasons
    assert not checked.unread


def test_a_factor_with_no_number_is_named_as_not_counted():
    _, _, checked = asked("The load is 600 N/mm with the usual safety factor. Will it hold?", said("applied.load", "600", "N/mm"))
    assert checked.ok, checked.reasons
    assert [part["reason"] for part in checked.unread] == ["not_used"] and "usual safety factor" in checked.unread[0]["quote"]


def test_a_share_in_hand_can_be_read_two_ways_and_is_named_as_not_counted():
    _, _, checked = asked("The load is 600 N/mm. Will it hold with 50 % in hand?", said("applied.load", "600", "N/mm"))
    assert checked.ok, checked.reasons
    assert [part["reason"] for part in checked.unread] == ["not_used"] and "50 % in hand" in checked.unread[0]["quote"]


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


STRENGTHS = {"laminate.tension_strength": [400], "adhesive.shear_strength": [28]}


@pytest.mark.parametrize("words, factor, quote, needs", [
    ("Use a factor of safety of 1.5 on the load and a safety factor of 1.25 on the strengths.", "1.5", "1.25 on the strengths", STRENGTHS), ("Use a material safety factor of 1.25 on the strengths.", None, "1.25 on the strengths", STRENGTHS),
    ("Divide the strengths by a safety factor of 1.25 for heat.", None, "1.25 for heat", STRENGTHS), ("Take a design factor of 1.25 off the laminate's strength.", None, "1.25 off", {"laminate.tension_strength": [400]}),
    ("Use a factor of safety of 1.5, and an FS of 1.25 for the fitting.", "1.5", "1.25 for the fitting", None), ("Use an FS of 1.5 and 1.25 for the fitting.", "1.5", "1.25 for the fitting", None),
    ("Use a safety factor of 1.25. It is for the strengths.", None, "1.25", {"safety.factor": [1.25]}), ("Use the usual safety factor.", None, "usual", None),
    ("Use a factor of safety of 1.5 on the load and the usual safety factor on the strengths.", "1.5", "usual", None), ("Use a factor of safety of 1.5. The usual safety factor applies to the strengths too.", "1.5", "usual", None),
    ("Use a safety factor of 1.25 on the strengths.", "1.25", "1.25 on the strengths", STRENGTHS), ("Use a factor of safety of 1.25 on the load and a safety factor of 1.25 on the strengths.", "1.25", "on the strengths", STRENGTHS)])
def test_a_factor_left_out_is_settled_by_nothing_but_its_own_value(words, factor, quote, needs):
    # as a factor that any later one replaces, the strengths read 1.25 times too high once "a factor of safety of 2 on the load" is said, with nothing named
    (part,), _ = later(words, factor)
    assert part["reason"] == "not_used" and quote in part["quote"]
    assert part.get("needs") == (needs and {path: [pytest.approx(n) for n in do] for path, do in needs.items()})


@pytest.mark.parametrize("words, factor", [("Use a factor of safety of 1.5 on the load. Keep that factor of safety.", "1.5"), ("Use a safety factor of 1.25 on strength.", "1.25"), ("Use a safety factor of 1.25 for the strength of the repair.", "1.25")])
def test_a_factor_that_is_counted_is_not_named_again(words, factor):
    assert later(words, factor) == ([], True)


def test_a_strength_written_out_with_its_safety_factor_in_it_is_used():
    words = "The laminate's strength is 500 MPa, with a safety factor of 1.25 on the laminate's strength 400 MPa."
    unread, stands = later(words, None, {"both.tension_strength": "400 MPa"})
    assert stands and not any("1.25" in part["quote"] for part in unread)
    unread, stands = later(words)
    assert not stands and any("1.25" in part["quote"] for part in unread)


@pytest.mark.parametrize("words, factor", [("Use an FS of 1.25 on the load and 1.25 on the plate's strength.", "1.25"), ("Use an FS of 1.5 and 1.5 for the fitting.", "1.5"),
                                           ("Use a factor of safety of 1.5 on the load and another 1.5 for heat.", "1.5"), ("Use a factor of safety of 1.5 and a second safety factor of 1.5 for heat.", "1.5"),
                                           ("Use an FS of 1.25 on the load and derate by 1.25 for heat.", "1.25")])
def test_a_number_written_twice_and_counted_once_is_named(words, factor):
    """The solver review's fault F: the same number a second time took the place of the counted one, and nobody was told."""
    _, _, checked = asked(f"{words} What load does it carry?", said("safety.factor", factor))
    assert checked.ok, checked.reasons
    assert [part["reason"] for part in checked.unread] == ["not_used"], checked.unread


@pytest.mark.parametrize("words", ["Halve the laminate's strength for heat.", "Halving the laminate's strength covers heat."])
def test_a_strength_halved_by_a_verb_is_named_where_the_plan_misses_it(words):
    """The solver review's fault G."""
    _, _, checked = asked(f"{words} What load does it carry?")
    assert checked.ok, checked.reasons
    assert [part["reason"] for part in checked.unread] == ["not_used"], checked.unread


WITH_FACTOR = describe_scarf(HELD, [{"path": "safety.factor", "value": 1.5, "unit": None}], False)
LOAD_ASKED = "What is the largest load?"


def given(words: str, *entries: dict, table: dict = WITH_FACTOR, compare: list[dict] | None = None):
    """The notes on a factor of safety a message gives to a scarf that has one, with the reasons of what it leaves out, and the load allowed."""
    sentence = f"{words} The slope is 20 to 1. {LOAD_ASKED}"
    asks = step("compare", words, compare, question=LOAD_ASKED) if compare else step("answer", LOAD_ASKED, question=LOAD_ASKED, asks="strength")
    checked = settled(plan(step("describe", words, [said("scarf.slope", "20"), *entries], False), asks), sentence, table)
    assert checked.ok, checked.reasons
    report = sp.worked(table, checked.steps)["report"]
    return [part["over"] for part in checked.unread if part["reason"] == "factor_again"], [part["reason"] for part in checked.unread], report["strength"].get("allows")


@pytest.mark.parametrize("words", [
    "Use a second factor of safety of {} for heat.", "Add a further factor of safety of {} for heat.", "Use another FS of {} for the fitting.", "Put an extra factor of safety of {} on it.", "Use an FS of {} on top of that.",
    "Use a safety factor of {} for heat as well.", "Keep the factor of safety of {}.", "It must hold {} times the load.", "The safety factor is now {}.", "Allow a further {} safety factor for damage."])
def test_a_factor_given_to_a_scarf_that_has_one_is_said_whatever_the_words(words):
    """No list of words that mean "one more": each says which factor counts, stated by the plan or left out of it."""
    for entries in ([], [said("safety.factor", "1.5")]):
        over, _, allows = given(words.format("1.5"), *entries)
        assert over == [{"held": 1.5, "said": 1.5, "both": False}] and allows == pytest.approx(1000, rel=1e-3)
    over, reasons, allows = given(words.format("1.25"), said("safety.factor", "1.25"))
    assert over == [{"held": 1.5, "said": 1.25, "both": False}] and allows == pytest.approx(1200, rel=1e-3)
    over, reasons, allows = given(words.format("1.25"))
    assert not over and "not_used" in reasons and allows == pytest.approx(1000, rel=1e-3)  # left out: named as any other number


def test_a_factor_the_load_has_already_is_on_top_of_the_one_the_scarf_has():
    both = {"held": 1.5, "both": True}
    assert given("The load was 600 N/mm. Now it must hold 1.5 times the load.", said("applied.load", "= 1.5 * 600 N/mm"))[0] == [both | {"said": 1.5}]
    assert given("The load was 600 N/mm. Now it must hold 1.25 times the load.", said("applied.load", "= 1.25 * 600 N/mm"))[0] == [both | {"said": 1.25}]
    assert given("The load of 600 N/mm already includes a factor of safety of 1.5.")[0] == [both | {"said": 1.5}]


def test_nothing_is_said_of_a_second_factor_where_there_is_none():
    assert given("Use a factor of safety of 1.5.", said("safety.factor", "1.5"), table=HELD)[0] == []
    assert given("Take the factor of safety off.", said("safety.factor", "1"))[0] == []
    assert given("Make it so.")[0] == [] and given("Keep the factor of safety.")[0] == []
    assert given("Compare factors of safety of 1.5 and 2.", compare=[said("safety.factor", "1.5"), said("safety.factor", "2")])[0] == []
    _, _, anew = asked("The load is 600 N/mm. The factor of safety is 2. Will it hold?", said("applied.load", "600", "N/mm"), said("safety.factor", "2"))
    assert not anew.unread
