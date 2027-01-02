"""What a first draft's card says the part still holds of its template (ADR-0251 amendment 3): the example's loads, criterion and ply stand open, a blank
part says that it has none, and each size the draft changes is said with the template's own."""

import copy

import pytest

from anisotropy_api import draft, draft_run_card, wing_run_card
from anisotropy_engine.wing import wing_from_dict
from test_draft import COUPON, COUPON_GOOD, OFFERED, REPAIR, REPAIR_GOOD, WING, WING_GOOD, check, drafted
from test_planner import FakeWriter


class Writer(FakeWriter):
    def plan(self, view, schema, **_):  # a draft's own instructions go with the call
        return super().plan(view, schema)


def card(raw: dict, sentence: str) -> dict:
    steps, held = check(raw, sentence).steps, copy.deepcopy(OFFERED)
    assert steps
    made = draft_run_card.of(OFFERED, steps, True)
    assert OFFERED == held and made["stops"] is None  # no template moves
    return made


def values(made: dict, part: str) -> dict[str, list[str]]:
    return {r["what"]: r["values"] for r in made[part]}


def test_the_examples_loads_and_ply_stand_open_and_the_changed_size_is_said():
    made = card(WING_GOOD, WING)
    shape, = made["changes"]
    assert shape["what"] == "Shape" and shape["now"].startswith("Half span 2.5 m") and shape["was"].startswith("Half span 2 m")
    left = values(made, "worked_at")
    assert list(left) == ["Flight loads", "Strength check", "Ply material"]
    example = OFFERED["wing"]
    said = [v.words for v in wing_run_card.said_of(*wing_from_dict(example), example) if v.worked_at]
    assert sorted(v.lower() for held in left.values() for v in held) == sorted(w.lower() for w in said)  # the example's own, every one


def test_a_repairs_example_load_stands_open_beside_what_follows_its_steps():
    made = card(REPAIR_GOOD, REPAIR)
    assert {"Repair", "Patch"} <= {c["what"] for c in made["changes"]}  # the plies that come with the steps are said too
    assert values(made, "worked_at")["Load"] == ["100 N/mm of width, pulling"]
    assert not any("not used" in r["what"] for part in ("worked_at", "rest") for r in made[part])  # nothing runs, so nothing is said of a run


@pytest.mark.parametrize("template", ["coupon", "plate"])
def test_a_blank_part_says_that_it_has_no_ply_and_no_plies_yet(template):
    made = draft_run_card.of(OFFERED, [{"change": {"template": template, "page": "coupon"}}], False)
    left = values(made, "worked_at")
    assert (left["Ply material"], left["Laminate"], left["Strength check"]) == (["None set yet"], ["No plies set yet"], ["No ply to judge yet"])
    assert template == "coupon" or (left["Supports"], left["Loads"]) == (["None"], ["None"])
    assert not made["changes"]


def test_a_coupons_sizes_are_in_the_units_it_starts_in():
    made = card(COUPON_GOOD, COUPON)
    assert made["changes"] == [{"what": "Size", "now": "Length 300 mm, width 30 mm", "was": None}]
    inches = draft_run_card.of(OFFERED, [{"change": {"template": "coupon", "units": "in-psi"}}, {"change": {"action": "set", "size": "width", "value": "1", "unit": "in"}}], True)
    assert inches["changes"] == [{"what": "Size", "now": "Width 1 in", "was": None}]


def test_changes_the_template_does_not_take_are_never_shown_as_none():
    made = draft_run_card.of(OFFERED, [{"change": {"template": "wing"}}, {"change": {"action": "set", "size": "width", "value": "1", "unit": "m"}}], True)
    assert made["stops"].startswith("The template does not take this draft's changes: ") and not made["worked_at"]


def test_every_proposed_draft_carries_its_card_and_no_other():
    made = draft.make_draft(Writer(WING_GOOD), WING, OFFERED, True, [])
    assert made.run_card == draft_run_card.of(OFFERED, made.steps, True)
    assert draft.make_draft(Writer(drafted("wing", question="Is the span tip to tip?")), WING, OFFERED, True, []).run_card is None
