"""The bounded search (ADR-0209): it always ends within its bounds, keeps only changes that better their parent, offers three real
choices in the kind's order, and says which situations its answer is in; the repair's and the wing's searches on the examples."""

import tomllib
from pathlib import Path

import pytest

from anisotropy_engine.repair.design_search import net, search_repair
from anisotropy_engine.search import SITUATIONS, Kind, Move, search, situations
from anisotropy_engine.wing.design_search import search_wing

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def _load(name: str) -> dict:
    return tomllib.loads((EXAMPLES / name).read_text(encoding="utf-8"))


def toy(step_cost: float = 1.0) -> Kind:
    """A design with a value `x` and a cost `c`: +1 or +2 to x, each at a cost; a design is judged by x and c; best is the highest x,
    then the lowest c; counts when x rises."""
    def moves(design, judged):
        return [Move("add", f"Add {n}", "more is better", {"add": n}, lambda d, n=n: {"x": d["x"] + n, "c": d["c"] + step_cost * n * n})
                for n in (1, 2)]
    return Kind(moves=moves, judge=lambda d: dict(d), order=lambda before, j: (-j["x"], j["c"]),
                counts=lambda before, j: j["x"] > before["x"], covers=lambda kept, other: other["x"] <= kept["x"] and other["c"] >= kept["c"])


def test_a_search_ends_within_its_bounds_and_says_when_the_bound_on_tries_stopped_it():
    found = search({"x": 0, "c": 0}, toy(), tries=5, rounds=3)
    assert found["worked"] == 5 and found["capped"] and found["rounds"] <= 3
    assert "search-capped" in situations(found, goal=None, hand=True)
    free = search({"x": 0, "c": 0}, toy(), tries=40, rounds=2)
    assert not free["capped"] and free["rounds"] == 2 and free["worked"] <= 40


def test_a_round_judged_in_parallel_gives_the_same_answer_and_a_time_bound_stops_before_a_round():
    one = search({"x": 0, "c": 0}, toy(), tries=20)
    told = []
    four = search({"x": 0, "c": 0}, toy(), tries=20, parallel=4, progress=lambda worked, round_: told.append((worked, round_)))
    assert {**one, "seconds": 0} == {**four, "seconds": 0}
    assert told and told[-1] == (four["worked"], four["rounds"])
    late = search({"x": 0, "c": 0}, toy(), seconds=0.0)
    assert late["rounds"] == 1 and late["capped"] and late["stopped"] == "time"  # the first round always runs
    assert one["stopped"] in (None, "tries") and not search({"x": 0, "c": 0}, toy(), tries=40, rounds=1)["stopped"]


def test_a_search_combines_changes_round_after_round_and_offers_three_real_choices_best_first():
    found = search({"x": 0, "c": 0}, toy(), rounds=3, beam=3, keep=3)
    best = found["best"]
    assert [row["rank"] for row in best] == [1, 2, 3]
    assert best[0]["judged"]["x"] == 6 and [c["title"] for c in best[0]["changes"]] == ["Add 2", "Add 2", "Add 2"]
    xs = [row["judged"]["x"] for row in best]
    assert xs == sorted(xs, reverse=True) and len(set(xs)) == 3  # none covers another
    assert found["tried"] and all(entry["state"] == "worked" for entry in found["tried"])


def test_a_change_that_does_not_better_its_parent_is_neither_kept_nor_gone_on_from():
    def moves(design, judged):
        return [Move("same", "Do nothing useful", "", {}, lambda d: {**d, "n": d.get("n", 0) + 1})]
    kind = Kind(moves=moves, judge=lambda d: {"x": d["x"]}, order=lambda b, j: (-j["x"],), counts=lambda b, j: j["x"] > b["x"])
    found = search({"x": 1}, kind)
    assert found["best"] == [] and found["worked"] == 1 and found["rounds"] == 1
    assert situations(found, goal=None, hand=True) == ["nothing-better"]


def test_a_change_the_design_cannot_take_is_kept_as_refused_with_the_reason():
    def bad(d):
        raise ValueError("this change cannot be made")
    kind = Kind(moves=lambda d, j: [Move("bad", "Bad", "", {}, bad)], judge=lambda d: dict(d), order=lambda b, j: (0,), counts=lambda b, j: True)
    found = search({"x": 0}, kind)
    assert found["tried"] == [{"round": 1, "titles": ["Bad"], "state": "refused", "reason": "this change cannot be made"}]


def test_every_situation_is_one_the_answer_can_be_in():
    assert set(SITUATIONS) == {"designs-found", "nothing-better", "goal-not-reached", "search-capped", "hand-ranked", "at-an-offer-bound",
                               "preview-ranked"}
    found = {"best": [{}], "capped": False}
    assert situations(found, goal=False, hand=False, bound=True) == ["designs-found", "goal-not-reached", "at-an-offer-bound"]
    assert situations(found, goal=None, hand=False, preview=True) == ["designs-found", "preview-ranked"]
    assert situations({"best": [], "capped": False}, goal=None, hand=False, preview=True) == ["nothing-better"]


def test_the_repair_search_raises_the_first_limit_and_says_a_bondline_at_its_bound():
    found = search_repair(_load("example-external-patch-repair.toml"))
    assert found["state"] == "found" and found["ranked_by"]
    first = found["best"][0]
    assert first["judged"]["elastic_limit_load"] > found["before"]["elastic_limit_load"] * 1.01 and first["carries"]
    assert first["design"]["adhesive"]["thickness"] == pytest.approx(0.25) and "at-an-offer-bound" in found["situations"]
    assert all(row["words"] for row in found["best"])


def test_the_repair_search_past_every_limit_tried_says_the_goal_is_not_reached():
    data = _load("example-patch-repair.toml")
    data["applied"]["load"] = 300.0
    found = search_repair(data)
    assert found["past"] and not found["any_carries"] and "goal-not-reached" in found["situations"]


def test_a_repair_with_no_first_limit_is_answered_with_the_reason_and_no_search():
    data = _load("example-patch-repair.toml")
    del data["adhesive"]["shear_strength"]
    found = search_repair(data)
    assert found["state"] == "none" and found["worked"] == 0 and found["situations"] == ["nothing-better"] and found["reason"]


def test_repeated_changes_of_one_quantity_are_said_once_at_their_last_value():
    chain = [{"change": {"action": "set", "quantity": "bondline", "value": 0.15}}, {"change": {"action": "set", "quantity": "bondline", "value": 0.2}}]
    assert [c["change"]["value"] for c in net(chain)] == [0.2]


def test_the_wing_search_on_a_failing_wing_offers_a_passing_wing_first_lightest_first():
    data = _load("example-wing.toml")
    data["envelope"]["positive_load_factor"] = 6.0
    found = search_wing(data)
    assert found["fails"] and found["any_passes"] and found["best"][0]["passes"]
    assert found["worked"] <= 40 and found["rounds"] <= 3
    passing = [row["mass_added"] for row in found["best"] if row["passes"]]
    assert passing == sorted(passing)
    assert all(row["margin_added"] > 0 and row["words"] for row in found["best"])
