"""What the sentence says that the run does not take (`run_lists.not_used`, ADR-0251), on parts' plans as `check_part_plan` keeps them."""

from __future__ import annotations

import pytest

from anisotropy_api import account, run_lists, tool_list
from anisotropy_api import part_planner as pp

from test_part_planner import PANEL_PLAN, checked, offer, plan, step

HEAD = "Lay up IM7/8552 [0/90]2s on all walls, clamp the end at x = 0, pull the end at x = 200 with 2 kN and "


def left(raw: dict, ask: str) -> list[str]:
    out = checked(raw, ask)
    assert out.ok, out.reasons
    words = tool_list.step_words("part_planner", pp.RUNS, "part")
    return run_lists.not_used(ask, out.steps, runs=pp.RUNS, unread=[u["quote"] for u in out.unread],
                              lengths_mm=account.part_lengths(offer("skin-panel-surface").part_map),
                              run_words=[pp.SPECIALIST.instructions, *(w[0] for w in words.values())])


@pytest.mark.parametrize("tail, said", [
    ("solve", []),
    ("solve it with a safety factor of 1.5", ["safety factor of 1.5"]),
    ("solve for its natural frequencies", ["natural frequencies"]),
    ("solve for the interlaminar shear stress at the free edge", ["interlaminar"]),
    ("solve it at 82 degC wet", ["82 degc wet"]),
    ("solve with the part heated by 50 degC", ["heated by 50 degc"]),
    ("solve with 0.5 mm elements at the free edge", ["0.5 mm elements"]),
    ("solve for the fatigue life at 10000 cycles", ["fatigue life at 10000 cycles"]),
])
@pytest.mark.parametrize("quoted", ["whole", "short"])
def test_words_and_numbers_the_run_never_receives_are_listed_whether_or_not_the_run_quotes_them(tail, said, quoted):
    quote = tail if quoted == "whole" else "solve it" if tail.startswith("solve it") else "solve"
    found = left(plan(*PANEL_PLAN["steps"][:3], step("solve", quote)), HEAD + tail)
    assert len(found) == len(said) and all(words in shown for words, shown in zip(said, found)), found


def test_a_number_received_as_another_quantity_is_not_received():
    """2 kN is sent; 2 mm is not."""
    assert left(plan(*PANEL_PLAN["steps"][:3], step("solve", "solve with 2 mm elements")), HEAD + "solve with 2 mm elements") == ["2 mm elements"]


def test_a_number_the_sentence_sets_aside_is_not_listed():
    ask = HEAD.replace("2 kN", "2 kN, not 3 kN,") + "solve"
    assert left(plan(*PANEL_PLAN["steps"][:2], step("force", "pull the end at x = 200 with 2 kN", edges=["end-x-high"], value="2", unit="kN",
                                                     direction="+x"), step("solve", "solve")), ask) == []


def test_what_the_plan_lists_as_not_read_is_not_said_twice():
    ask = HEAD + "solve for its natural frequencies"
    raw = plan(*PANEL_PLAN["steps"][:3], step("solve", "solve"), unread=[{"quote": "natural frequencies", "reason": "not_offered"}])
    assert left(raw, ask) == []
