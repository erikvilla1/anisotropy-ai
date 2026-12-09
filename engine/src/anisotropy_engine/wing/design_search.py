"""A bounded search for a better wing (ADR-0209): the written rules of one suggestion (ADR-0165: pairs of plies at the angle the
governing check needs, on the part it names, over a stretch from the root) applied round after round to the best wings found, each worked
by the hand calculation, at most `search.TRIES` of them (`anisotropy_engine.search`). Each round reads the governing check of the wing it
goes on from, so when plies on the skin move the lowest margin to the webs, the next round offers the webs' plies.

What ranks first, the founder's rule for one suggestion carried over ("Pass first, then per kg", 2026-12-01): for a wing that fails, a wing
that passes before one that does not, the lightest first, then the highest lowest margin; for a wing that passes, the most margin added
for each unit of mass added. A wing counts only when its lowest strength ratio is more than 1 % above the stated wing's and it breaks no
design rule the stated wing met. Every number is the hand calculation's, in the file's units; nothing is applied.
"""

from __future__ import annotations

from ..search import Kind, Move, search, situations
from .changes import change_wing, change_words, wing_summary
from .suggestion import LEAST_RISE, MEMBER, _changes, _stretch_ends, _title, lowest_margin, offers, worked


def judge(data: dict) -> dict:
    """A wing file worked by hand: its summary (`changes.wing_summary`), the check that governs and where, and the design rules each part
    breaks somewhere, by part and name."""
    report = worked(data)
    broken: dict[str, list[str]] = {}
    for rule in report.get("rules", []):
        if not rule["met"] and rule["rule"] not in broken.setdefault(rule["part"], []):
            broken[rule["part"]].append(rule["rule"])
    return {**wing_summary(report), "lowest_check": lowest_margin(report), "units": report["units"], "broken": broken}


def _moves(data: dict, judged: dict) -> list[Move]:
    lowest = judged["lowest_check"]
    if lowest is None:
        return []
    found = []
    for offer in offers(data, lowest, judged["units"]):
        for end in _stretch_ends(data, lowest):
            changes = _changes(offer, end)

            def apply(design: dict, changes=changes) -> dict:
                for change in changes:
                    design = change_wing(design, change)
                return design
            found.append(Move(offer.rule, _title(offer, end), offer.why, [c.model_dump() for c in changes], apply))
    return found


def _ratio(judged: dict) -> float:
    return 1.0 + judged["governing"]["margin_ultimate"]


def _newly_broken(before: dict, judged: dict) -> bool:
    return any(name not in before["broken"].get(part, []) for part, names in judged["broken"].items() for name in names
               if part in MEMBER.values())


def _order(before: dict, judged: dict) -> tuple:
    added = judged["mass"] - before["mass"]
    if before["passes"] is False:
        return (0, added, -_ratio(judged)) if judged["passes"] else (1, -_ratio(judged), added)
    margin = judged["governing"]["margin_ultimate"] - before["governing"]["margin_ultimate"]
    return (0, -(margin / added) if added > 0 else 0.0, -margin)


def _counts(before: dict, judged: dict) -> bool:
    return _ratio(judged) > _ratio(before) * (1 + LEAST_RISE) and not _newly_broken(before, judged)


def _covers(kept: dict, other: dict) -> bool:
    """A wing offered covers another when the other passes no more often, is no stronger by more than the least rise and is no lighter:
    plies that do not raise the lowest margin are not a choice."""
    return (other["passes"] <= kept["passes"] and _ratio(other) <= _ratio(kept) * (1 + LEAST_RISE)
            and other["mass"] >= kept["mass"] - 1e-12)


KIND = Kind(moves=_moves, judge=judge, order=_order, counts=_counts, covers=_covers)


def search_wing(data: dict, **bounds) -> dict:
    """The wing as stated and a bounded search from it: the best wings found (each with its chain of ply changes in words, the wing file it
    makes, its summary, the mass it adds and the margin it adds, and the design rules of the parts it changes, as a preview shows them), every wing tried, and why none was found when none was. A wing with no
    flight case run is answered with the reason and no search."""
    before = judge(data)
    if before["lowest_check"] is None or before["passes"] is None:
        return {"state": "none", "before": before, "best": [], "tried": [], "worked": 0, "rounds": 0, "capped": False, "situations": ["nothing-better"],
                "reason": "No flight case ran, so there is no margin to raise: give the envelope the values its cases need."}
    found = search(data, KIND, **bounds)
    for row in found["best"]:
        row["mass_added"] = row["judged"]["mass"] - before["mass"]
        row["margin_added"] = row["judged"]["governing"]["margin_ultimate"] - before["governing"]["margin_ultimate"]
        row["passes"] = row["judged"]["passes"]
        row["words"] = _words(data, row)
        touched = {MEMBER[c["part"]] for step in row["changes"] for c in step["change"]}
        row["rules"] = [rule for rule in worked(row["design"]).get("rules", []) if rule["part"] in touched]  # as one suggestion shows them
    state = "found" if found["best"] else "none"
    reason = None if found["best"] else (
        "None of the wings tried raises the lowest margin by more than 1 % without breaking a design rule the wing meets."
        if found["worked"] else f"No written rule offers a change for {before['lowest_check']['check']} in this mode yet.")
    fails, any_passes = before["passes"] is False, any(row["passes"] for row in found["best"])
    ranked_by = ("A wing that passes before one that does not, the lightest first." if fails else
                 "The most margin added for each unit of mass added.")
    return {**found, "state": state, "fails": fails, "any_passes": any_passes, "reason": reason, "ranked_by": ranked_by,
            "situations": situations(found, goal=(any_passes if fails else None), hand=True)}


def _words(data: dict, row: dict) -> list[str]:
    """Each ply change of a found wing's chain in one plain sentence, as the wing's page words a change, in order."""
    from .changes import PlyChange

    words, design = [], data
    for step in row["changes"]:
        for stated in step["change"]:
            change = PlyChange(**stated)
            words.append(change_words(design, change))
            design = change_wing(design, change)
    return words
