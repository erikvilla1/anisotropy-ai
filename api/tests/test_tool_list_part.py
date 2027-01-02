"""The part planner's steps in the one tool list (ADR-0183 amendment 6, `tool_groups/part.py`): the planner shows exactly the list's steps,
as it showed them on main before the move, and each run stands for the service the part agent's own tool starts.

`tests/fixtures/tool-list/part-planner.json` is the part planner's `TOOLS` and `TOOL_WORDS` on main (189683c), before its words moved into
the list. Its view's tools and its schema's tool names are made from those two alone (`part_view`, `part_schema`). A change here changes
what the model reads: make it on purpose, write the fixture again from the new words, and run the part's banks (ADR-0121)."""

from __future__ import annotations

import json
from pathlib import Path

from anisotropy_api import part_planner, part_services, part_tools, tool_list
from anisotropy_api.tool_groups import part as part_group

ROOT = Path(__file__).resolve().parents[2]
BEFORE = json.loads((ROOT / "tests" / "fixtures" / "tool-list" / "part-planner.json").read_text(encoding="utf-8"))


def test_the_part_planner_shows_the_lists_steps_word_for_word_as_it_did_before_the_move():
    assert list(part_planner.TOOLS) == BEFORE["TOOLS"]
    assert {name: [does, takes] for name, (does, takes) in part_planner.TOOL_WORDS.items()} == BEFORE["TOOL_WORDS"]
    assert list(part_planner.TOOL_WORDS) == BEFORE["TOOLS"]  # in the planner's order, as the model reads them
    assert part_planner.AT_WORDS == BEFORE["TOOL_WORDS"]["probe"][1]["at"]


def test_the_part_planner_offers_exactly_the_steps_the_list_fits_to_a_part():
    assert [t.name for t in tool_list.offered("part_planner", "part")] == list(part_planner.TOOLS)
    assert [t.name for t in part_group.STEPS] == list(part_planner.TOOLS)


def test_each_step_is_carried_by_the_step_of_its_name_and_each_run_stands_for_the_service_its_tool_starts():
    for step in part_group.STEPS:
        # the form of a change to the damaged part shown is the damage run, worked again (ADR-0237 amendment 10)
        assert step.carries == ("damage" if step.name == "change_damaged" else step.name) and step.route is None and step.fits == ("part",), step.id
        assert set(step.takes) <= set(part_planner.ARGS), f"{step.id} takes {sorted(set(step.takes) - set(part_planner.ARGS))}"
        if step.carries in part_planner.RUNS:
            assert step.kind == "starts_run" and step.service in part_services.SERVICE_IDS, step.id
            assert part_tools.starting(step.service) is not None, f"{step.id}: no part tool starts {step.service}"
        elif step.name == "answer":
            assert step.kind == "reads" and step.service is None
        elif step.name == "coupon":  # opens the part as a coupon on the FEA page (ADR-0171 amendment 6): the plan's only step, no change of the setup
            assert step.name not in part_planner.CHANGES and step.kind == "changes" and step.service is None
        else:
            assert step.name in part_planner.CHANGES and step.kind == "changes" and step.service is None, step.id
