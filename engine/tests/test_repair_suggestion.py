"""One change to try after a repair's result (ADR-0165 amendment 1): written rules offer longer steps, one more step, a longer overlap
and a thicker bondline never past 0.25 mm, each worked by hand on a copy; past its first limit the change that carries the load with
the smallest repair, elastic the largest rise."""

import copy
import tomllib
from pathlib import Path

import pytest

from anisotropy_engine.repair.changes import RepairChange, preview_change
from anisotropy_engine.repair.suggestion import BONDLINE_MOST, LEAST_RISE, offers, suggest

EXAMPLES = Path(__file__).parents[1] / "examples"
FLUSH = tomllib.loads((EXAMPLES / "example-patch-repair.toml").read_text(encoding="utf-8"))
EXTERNAL = tomllib.loads((EXAMPLES / "example-external-patch-repair.toml").read_text(encoding="utf-8"))


def with_(data: dict, table: str, key: str, value) -> dict:
    changed = copy.deepcopy(data)
    changed[table][key] = value
    return changed


def test_the_rules_offer_steps_a_step_where_no_angle_is_guessed_the_overlaps_and_the_bondline():
    assert [rule for rule, *_ in offers(FLUSH)] == ["longer steps", "one more step", "longer cover overlap", "thicker bondline"]
    # a patch bonded on top lists its plies: a new step would need their angles, which no rule guesses (ADR-0003)
    assert [rule for rule, *_ in offers(EXTERNAL)] == ["longer steps", "longer patch overlap", "thicker bondline"]
    titles = {rule: title for rule, title, *_ in offers(FLUSH)}
    assert titles["longer steps"] == "Make each step 18.75 mm long" and titles["thicker bondline"] == "Make the bondline 0.15 mm thick"


def test_the_bondline_is_offered_half_as_thick_again_never_past_the_founders_quarter_millimetre():
    assert BONDLINE_MOST == (0.25, "mm")
    bondline = lambda data: next(c for rule, _, c, _ in offers(data) if rule == "thicker bondline")  # noqa: E731
    assert bondline(with_(FLUSH, "adhesive", "thickness", 0.2)).value == 0.25
    assert "thicker bondline" not in [rule for rule, *_ in offers(with_(FLUSH, "adhesive", "thickness", 0.25))]


def test_an_elastic_repair_gets_the_largest_rise_and_on_the_example_only_the_bondline_moves_the_first_limit():
    answer = suggest(FLUSH)
    assert answer["state"] == "found" and answer["basis"] == "largest" and answer["past"] is False
    picked = answer["suggestion"]
    assert picked["change"] == RepairChange(action="set", quantity="bondline", value=0.15).model_dump()
    assert answer["before"]["elastic_limit_load"] == pytest.approx(237.10, abs=0.01)
    assert picked["after"]["elastic_limit_load"] == pytest.approx(290.32, abs=0.01)
    # 12.5 mm steps are long already: half as long again, one more step and a longer cover move the limit by less than 1 %
    for other in answer["tried"]:
        assert other["state"] == "worked" and abs(other["rise"]) < LEAST_RISE, other["title"]


def test_the_suggestion_is_the_preview_of_its_change():
    picked = suggest(EXTERNAL)["suggestion"]
    preview = preview_change(EXTERNAL, RepairChange(**picked["change"]))
    assert picked["words"] == preview["words"] and picked["repair"] == preview["repair"] and picked["after"] == preview["after"]


def test_a_repair_past_its_first_limit_gets_the_change_that_carries_the_load_with_the_smallest_repair():
    answer = suggest(with_(FLUSH, "applied", "load", 260.0))
    assert answer["past"] is True and answer["basis"] == "carries"
    assert answer["suggestion"]["rule"] == "thicker bondline" and answer["suggestion"]["carries"] is True
    assert answer["suggestion"]["after"]["repair_diameter"] == answer["before"]["repair_diameter"]


def test_when_nothing_carries_the_load_the_largest_rise_is_offered_as_the_closest():
    answer = suggest(with_(FLUSH, "applied", "load", 400.0))
    assert answer["basis"] == "closest" and answer["suggestion"]["carries"] is False
    assert answer["suggestion"]["after"]["elastic_limit_load"] < 400.0


def test_short_steps_are_offered_longer_and_the_bondline_still_rises_most():
    answer = suggest(with_(FLUSH, "steps", "length", 4.0))
    steps = next(t for t in answer["tried"] if t["rule"] == "longer steps")
    assert steps["title"] == "Make each step 6 mm long" and steps["rise"] > LEAST_RISE
    assert answer["suggestion"]["rule"] == "thicker bondline" and answer["suggestion"]["rise"] > steps["rise"]


def test_a_bondline_the_repair_cannot_take_is_refused_in_the_engines_words():
    """The engine keeps a bondline thinner than one step's plies (0.1829 mm here, ADR-0131): 0.18 mm half as thick again is refused."""
    answer = suggest(with_(FLUSH, "adhesive", "thickness", 0.18))
    refused = next(t for t in answer["tried"] if t["rule"] == "thicker bondline")
    assert refused["state"] == "refused" and "must be thinner than the plies of one step" in refused["reason"]


def test_none_is_said_with_the_reason():
    answer = suggest(with_(with_(FLUSH, "adhesive", "thickness", 0.18), "steps", "length", 25.0 / 2))
    assert answer["state"] == "none" and "long enough" in answer["reason"]
    unlimited = copy.deepcopy(FLUSH)
    unlimited["adhesive"].pop("shear_strength")
    answer = suggest(unlimited)
    assert answer["state"] == "none" and answer["reason"].startswith("The hand calculation gives no first limit without the adhesive's shear strength")
    unloaded = copy.deepcopy(FLUSH)  # the load at the limit needs no load stated: the answer is the same change
    unloaded.pop("applied")
    assert suggest(unloaded)["suggestion"]["change"] == suggest(FLUSH)["suggestion"]["change"]


def test_the_repair_given_is_never_changed():
    given = copy.deepcopy(FLUSH)
    suggest(given)
    assert given == FLUSH


def test_steps_of_their_own_lengths_are_offered_no_longer_step_and_no_new_step():
    own = with_(FLUSH, "steps", "length", [FLUSH["steps"]["length"] + k for k in range(FLUSH["steps"]["count"] - 1)])
    assert [rule for rule, *_ in offers(own)] == ["longer cover overlap", "thicker bondline"]  # no one step length, and no length for a new ledge
    assert suggest(own)["state"] == "found"  # it still answers, from the changes it can work


def test_a_push_is_judged_by_its_size_as_a_pull_is():
    """A push is a load below zero and an elastic limit a size: compared with its sign, every push was said to be carried."""
    from anisotropy_engine.repair.design_search import carries, search_repair

    data = FLUSH
    limit = suggest(data)["before"]["elastic_limit_load"]
    pull, push = (suggest(data | {"applied": {"load": sign * 3 * limit}}) for sign in (1, -1))
    assert [t.get("carries") for t in push["tried"]] == [t.get("carries") for t in pull["tried"]] and False in [t.get("carries") for t in push["tried"]]
    assert push["reason" if "reason" in pull else "state"] == pull["reason" if "reason" in pull else "state"]
    before = {"load": -3 * limit}
    assert not carries(before, {"elastic_limit_load": limit}) and carries(before, {"elastic_limit_load": 4 * limit})
    assert search_repair(data | {"applied": {"load": -3 * limit}})["best"][0]["carries"] == search_repair(data | {"applied": {"load": 3 * limit}})["best"][0]["carries"]
