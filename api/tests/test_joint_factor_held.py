"""A bonded joint held to a factor of safety, and a message that writes another (ADR-0184 amendment 50): the new one takes the place of the old only where the message says
so in one of a few whole sentences, and nothing beside it says what else it is for. Any other message is asked which one holds. The wordings were written before the code
that reads them was run on them; the first part of each list came from a review."""

import pytest

from anisotropy_api.bolted_words import NO_FACTOR
from anisotropy_api.joint_factor import FACTOR_ASKED
from anisotropy_api.joint_planner import check_joint_plan

from test_joint_factor import LOAD, LOADED, SF, lap, reasons
from test_joint_planner import plan, step
from test_joint_words import planned, said, table_of

HOLD = "Does it hold?"
REPLACES = """Change the factor of safety to 1.2.
Lower the safety factor to 1.2.
Set the factor of safety at 1.2 for the load.
Use a factor of safety of 1.2 instead.
The factor of safety is 1.2.
Set the factor of safety to 1.2.
Make the factor of safety 1.2.
Please reduce our factor of safety to 1.2.
Bring the factor of safety back down to 1.2.
Decrease the FoS to 1.2 please.
Now change the safety factor to 1.2, please.
Change to a factor of safety of 1.2.
The factor of safety is now 1.2.
Our factor of safety is 1.2.
The factor of safety = 1.2.
Factor of safety: 1.2.
Instead, use a factor of safety of 1.2.
Take a safety factor of 1.2 instead, for the whole joint.
Change the factor of safety to 1.2 for the whole joint.
Change the factor of safety from 1.7 to 1.2.
Change the factor to 1.2.
Can you change the factor of safety to 1.2?
OK, let's set the factor of safety to 1.2.
Set the design factor to 1.2.
Lower the factor of safety to 120%.
Thanks. Change the factor of safety to 1.2.
Make the overlap 32 mm. Change the factor of safety to 1.2.
Change the factor of safety to 1.2. Make the overlap 32 mm.""".split("\n")
ASKS = """It also needs 1.2 for creep.
Vibration calls for a safety factor of 1.2.
The glue has a factor of safety of 1.2 when wet.
Put a factor of safety of 1.2 on the peel.
The factor of safety is not 1.2.
The factor of safety was 1.2.
The factor of safety is no longer 1.2.
The factor of safety must be no less than 1.2.
Increase the factor of safety by 1.2.
Increase the factor of safety by 1.2 times.
Raise the factor of safety 1.2 times.
Reduce the factor of safety by 1.2.
Up the factor of safety by a further 1.2.
Put a factor of safety of 1.2 on top.
Another factor of safety of 1.2.
A second factor of safety, 1.2.
Wear: factor of safety 1.2.
Factor of safety 1.2 (wear).
Factor of safety 1.2, wear.
Factor of safety of 1.2 - that is for heat.
Factor of safety of 1.2. That is for heat.
For heat: use a factor of safety of 1.2.
Because of heat, use a factor of safety of 1.2.
The heat needs it. Use a factor of safety of 1.2.
Make it 1.2.
Use 1.2 instead.
What if the factor of safety is 1.2?
The factor of safety is 1.2, not 1.7.
Do not use a factor of safety of 1.2.
Don't lower the factor of safety to 1.2.
Never take a factor of safety of 1.2.
The client asked whether a factor of safety of 1.2 is enough.
The factor of safety from the test was 1.2.
Use a factor of safety of 1.2.
A factor of safety is 1.2.
Heat: change the factor of safety to 1.2.
In the wet, the factor of safety is 1.2.
The factor of safety is 1.2 in the wet.
The factor of safety is 1.2 for heat.
The factor of safety is 1.2 on the peel.
Set the factor of safety to 1.2 for the heat.
Set the factor of safety to 1.2 or so.
Set the factor of safety to 1.2 times what it was.
Raise the factor of safety to 1.2 more.
Change the factor of safety to 1.2 only when it is hot.
Change the factor of safety to 1.2. That is for heat.
Change the factor of safety to 1.2. It gets hot there.
The heat needs it. Change the factor of safety to 1.2.
Creep needs more. The factor of safety is 1.2.
Change the factor of safety to 1.2. The peel has a factor of safety of 1.2.
The factor of safety is 1.2; that is what the peel needs.
The factor of safety is 1.2, does it hold for creep?
The factor of safety is 1.2?
Change the factor of safety from 1.5 to 1.2.
Multiply the factor of safety by 1.2.
Add 1.2 to the factor of safety.
Set the peel's factor of safety to 1.2.
Set the factor of safety of the glue to 1.2.
Would a factor of safety of 1.2 do?
Does it hold with a factor of safety of 1.2?
We once had a factor of safety of 1.2.
The factor of safety used to be 1.2.
Set the factor of safety to 1.2 mm.
Set the load factor to 1.2 and keep the factor of safety.""".split("\n")
SIZE = said("steps.1.length", "32", "mm")


@pytest.fixture(scope="module")
def held():
    return table_of(planned(LOADED.format(" with a safety factor of 1.7"), lap(LOAD, said(SF, "1.7")), asks="limit"))


def message(words):
    return words if words.endswith("?") and "hange" not in words and "old" in words else f"{words} {HOLD}"


def sent(words, held, value="1.2"):
    stated = [*([SIZE] if "32 mm" in words else []), *([said(SF, value)] if value else [])]
    said_in = message(words)
    if ". " not in words:
        return planned(said_in, stated, held, asks="limit")
    question = said_in.rsplit(". ", 1)[1]  # more sentences than one state the values: the step quotes them all
    return check_joint_plan(plan(*([step("describe", words, stated=stated)] if stated else []), step("answer", question, question=question, asks="limit")), said_in, held)


@pytest.mark.parametrize("words", REPLACES)
def test_a_factor_plainly_put_in_the_place_of_the_one_held_is_taken_without_a_question(held, words):
    out = sent(words, held, "120%" if "120%" in words else "1.2")
    assert out.ok and not out.asking and not out.question, out.reasons
    assert table_of(out, held)["safety"] == {"factor": 1.2}


@pytest.mark.parametrize("words", ASKS)
def test_any_other_factor_written_on_a_joint_held_to_one_is_asked_about(held, words):
    out = sent(words, held)
    assert not out.ok and out.asking == FACTOR_ASKED, (out.steps, out.reasons)


@pytest.mark.parametrize("words, values", [("Increase the factor of safety by 20 percent.", ("1.2", "2.04", "20%", "1.9")), ("Cut the factor of safety in half.", ("0.85", "2")), ("Double the factor of safety.", ("3.4", "2"))])
def test_a_change_of_the_factor_held_that_writes_no_new_one_is_asked_about(held, words, values):
    for value in values:
        assert sent(words, held, value).asking == FACTOR_ASKED, value


@pytest.mark.parametrize("words", [words for words in ASKS if "factor of safety of 1.2" in words and "peel" not in words])
def test_a_factor_named_on_a_joint_held_to_one_is_asked_about_where_the_plan_states_none(held, words):
    out = sent(words, held, None)
    assert not out.ok and out.asking == FACTOR_ASKED, out.steps


def test_what_the_engineer_answers_is_the_factor(held):
    words = f"For heat: use a factor of safety of 1.2. {HOLD}"
    for answer, factor in (("2.04", 2.04), ("1.7", 1.7), ("1.2", 1.2)):
        out = planned(words, [said(SF, answer)], held, asks="limit", asked_back=(FACTOR_ASKED, answer))
        assert out.ok and table_of(out, held)["safety"] == {"factor": factor}, out.reasons


@pytest.mark.parametrize("words", [f"Make the overlap 32 mm. {HOLD}", HOLD, f"Keep the factor of safety of 1.7. {HOLD}", "Does it hold with the factor of safety of 1.7?"])
def test_a_message_that_writes_no_other_factor_keeps_the_one_held(held, words):
    for more in ([], [said(SF, "1.7")] if "1.7" in words else []):
        out = planned(words, [*([SIZE] if "32 mm" in words else []), *more], held, asks="limit")
        assert out.ok and not out.asking and table_of(out, held)["safety"] == {"factor": 1.7}, out.reasons


@pytest.mark.parametrize("words", ["The factor of safety was 1.2.", "Use a factor of safety of 1.2.", "The factor of safety is 1.2."])
def test_a_joint_held_to_none_takes_the_first_one_stated(words):
    bare = table_of(planned(LOADED.format(""), lap(LOAD), asks="limit"))
    out = sent(words, bare)
    assert out.ok and table_of(out, bare)["safety"] == {"factor": 1.2}


@pytest.mark.parametrize("words", ["two and a half", "2.5"])
def test_a_factor_stated_before_the_question_is_counted_or_asked_about(held, words):
    ask = f"we want a factor of safety of {words}, is it still elastic?"
    bare = table_of(planned(LOADED.format(""), lap(LOAD), asks="limit"))
    assert table_of(planned(ask, [said(SF, "2.5")], bare, asks="limit"), bare)["safety"] == {"factor": 2.5}
    assert planned(ask, [said(SF, "2.5")], held, asks="limit").asking == FACTOR_ASKED
    assert reasons(planned(ask, [], bare, asks="limit")) == [NO_FACTOR]
