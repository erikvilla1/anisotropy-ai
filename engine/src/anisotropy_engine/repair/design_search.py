"""A bounded search for a better repair (ADR-0209): the written rules of one suggestion (ADR-0165 amendment 1: longer steps, one more
step, a longer overlap, a thicker bondline never past 0.25 mm) applied round after round to the best repairs found, each worked by the
hand calculation, at most `search.TRIES` of them (`anisotropy_engine.search`).

What ranks first, the founder's rule for one suggestion carried over: with a load stated, a repair whose adhesive is still elastic at it
("carries") comes before one that is not, and among those that carry the smallest repair across, then the highest elastic limit; among
those that do not, the highest elastic limit. With no load, the highest elastic limit, the smaller repair breaking a tie. A repair counts
only when its elastic limit is more than 1 % above the stated repair's. Every number is the hand calculation's, in the file's units; no
load is a strength, and nothing is applied.
"""

from __future__ import annotations

from ..search import Kind, Move, search, situations
from .suggestion import BONDLINE_MOST
from .changes import change_repair, change_words, in_file_units, summary
from .description import RepairError
from .repair_file import repair_from_dict, repair_report
from .suggestion import LEAST_RISE, offers


def judge(data: dict) -> dict:
    """A repair file worked by hand: the summary a change is judged by (`changes.summary`), in the file's units."""
    try:
        repair, load = repair_from_dict(data)
        return summary(data, repair_report(repair, data["units"], load))
    except RepairError as exc:
        raise ValueError(str(exc)) from exc


def _moves(data: dict, judged: dict) -> list[Move]:
    found = []
    for rule, title, change, why in offers(data):
        def apply(design: dict, change=change) -> dict:
            try:
                return change_repair(design, change)
            except RepairError as exc:
                raise ValueError(str(exc)) from exc
        found.append(Move(rule, title, why, change.model_dump(exclude_none=True), apply))
    return found


def carries(before: dict, judged: dict) -> bool:
    load = before.get("load")
    return load is None or (judged.get("elastic_limit_load") or 0.0) >= abs(load)  # a push is below zero, a limit a size


def _order(before: dict, judged: dict) -> tuple:
    limit, across = judged.get("elastic_limit_load") or 0.0, judged["repair_diameter"]
    if before.get("load") is None:
        return (0, -limit, across)
    return (0, across, -limit) if carries(before, judged) else (1, -limit, across)


def _counts(before: dict, judged: dict) -> bool:
    return (judged.get("elastic_limit_load") or 0.0) > before["elastic_limit_load"] * (1 + LEAST_RISE)


def _covers(kept: dict, other: dict) -> bool:
    """A repair offered covers another whose elastic limit is no higher by more than the least rise and which is no smaller across."""
    return ((other.get("elastic_limit_load") or 0.0) <= (kept.get("elastic_limit_load") or 0.0) * (1 + LEAST_RISE)
            and other["repair_diameter"] >= kept["repair_diameter"] - 1e-9)


KIND = Kind(moves=_moves, judge=judge, order=_order, counts=_counts, covers=_covers)


def search_repair(data: dict, **bounds) -> dict:
    """The repair as stated and a bounded search from it: the best repairs found (each with its chain of changes in words, the repair file
    it makes and its summary, and whether it carries the load stated), every repair tried, and why none was found when none was. A repair
    with no first limit by hand (no shear strength of its adhesive) is answered with the reason and no search."""
    before = judge(data)
    if before["elastic_limit_load"] is None:
        return {"state": "none", "before": before, "best": [], "tried": [], "worked": 0, "rounds": 0, "capped": False, "situations": ["nothing-better"],
                "reason": "The hand calculation gives no first limit without the adhesive's shear strength: state it first."}
    found = search(data, KIND, **bounds)
    for row in found["best"]:
        row["changes"] = net(row["changes"])
        row["carries"] = carries(before, row["judged"])
        row["words"] = _words(data, row)
    past = before["load"] is not None and abs(before["load"]) > before["elastic_limit_load"]
    state = "found" if found["best"] else "none"
    reason = None
    if not found["best"]:
        reason = ("None of the repairs tried raises the first limit by more than 1 %: past the adhesive's elastic trough a longer step or "
                  "overlap carries no more, and the bondline is offered no thicker." if found["worked"] else
                  "No written rule offers a change for this repair: its bondline is at 0.25 mm already and it states no step length or overlap.")
    any_carries = any(row["carries"] for row in found["best"])
    most = in_file_units(data, *BONDLINE_MOST, "length")
    at_bound = any(_bondline(row["design"]) is not None and _bondline(row["design"]) >= most * (1 - 1e-9) for row in found["best"])
    said = situations(found, goal=(any_carries if past else None), hand=True, bound=at_bound)
    ranked_by = ("The highest first limit first, the smaller repair breaking a tie." if before["load"] is None else
                 "Those still elastic at the load first, the smallest across first; then the highest first limit.")
    repair, load = repair_from_dict(data)
    units = repair_report(repair, data["units"], load)["units"]  # the file's units by quantity, as a change's preview states them
    return {**found, "state": state, "past": past, "any_carries": any_carries, "reason": reason, "ranked_by": ranked_by, "units": units,
            "situations": said}


def _bondline(data: dict) -> float | None:
    adhesive = data.get("adhesive")
    value = adhesive.get("thickness") if isinstance(adhesive, dict) else None
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def net(chain: list[dict]) -> list[dict]:
    """A chain of changes as the engineer would make them: a quantity set more than once is set once, to its last value, where it was
    first set; steps added more than once are added once, all of them. The repair each makes is the same."""
    found: list[dict] = []
    for step in chain:
        change = step["change"]
        same = next((n for n, kept in enumerate(found) if kept["change"].get("action") == change.get("action") and (
            change.get("action") == "add_steps" or kept["change"].get("quantity") == change.get("quantity"))), None)
        if same is None:
            found.append(step)
        elif change.get("action") == "add_steps":
            found[same] = {**step, "title": f"Cut {found[same]['change']['count'] + change['count']} more steps",
                           "change": {**change, "count": found[same]["change"]["count"] + change["count"]}}
        else:
            found[same] = step
    return found


def _words(data: dict, row: dict) -> list[str]:
    """Each change of a found repair's chain in one plain sentence, as the repair's page words a change, in order."""
    words, design = [], data
    for step in row["changes"]:
        from .changes import RepairChange

        change = RepairChange(**step["change"])
        changed = change_repair(design, change)
        words.append(change_words(design, changed, change, judge(changed)))
        design = changed
    return words
