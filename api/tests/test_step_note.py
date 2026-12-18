"""A step the page reports keeps a note of any length, shortened to its first `STEP_NOTE_LIMIT` characters (ADR-0144 amendment 22):
a report refused for its note's length left its step planned, and the plan waited on it for good."""

from anisotropy_api.schemas import STEP_NOTE_LIMIT, PartStepReport, StepReport, note_within

# a made-up second solver's line, as long as a list of every value that did not agree
LONG = "Second solver: 12 of 40 values within 3 %; " + "; ".join(f"value {i} at element {100 + i} differs by {i + 3}.{i} %" for i in range(20))


def test_a_long_note_is_kept_shortened_at_a_whole_word():
    assert len(LONG) > STEP_NOTE_LIMIT
    kept = StepReport.model_validate({"state": "done", "note": LONG}).note
    assert kept is not None and len(kept) <= STEP_NOTE_LIMIT and kept.endswith("…")
    assert LONG.startswith(kept[:-1]) and LONG[len(kept) - 1] in " ;,."  # cut after a whole word
    assert PartStepReport.model_validate({"state": "failed", "note": LONG}).note == kept


def test_a_short_note_and_no_note_are_kept_as_written():
    assert StepReport.model_validate({"state": "done", "note": "every check passes"}).note == "every check passes"
    assert StepReport.model_validate({"state": "running"}).note is None
    exact = "a" * STEP_NOTE_LIMIT
    assert note_within(exact) == exact
    one_word = "b" * (STEP_NOTE_LIMIT + 50)  # no space to cut at: cut at the limit
    assert len(note_within(one_word)) == STEP_NOTE_LIMIT
