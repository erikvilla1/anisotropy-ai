"""One change to try after a repair's result (ADR-0165 amendment 1): written rules offer changes to the bond, each is worked on a copy
of the repair file by the hand calculation, as `preview_change` works one (ADR-0136), and one is picked.

The measure is the hand calculation's first limit: the load per unit width at which the adhesive reaches its elastic limit at a
step's end (ADR-0130). On the example it ranks the changes as the bond followed until it lets go does (ADR-0140): a thicker bondline
raises both, a longer step or one more step neither, its steps being long already (2026-12-02).

The rules: steps half as long again, one more step where the patch takes the angles of the plies removed, the patch's or the cover's
overlap half as long again, and a bondline half as thick again, never past 0.25 mm (the founder, 2026-12-01: "Yes, up to 0.25 mm").
The pick follows the wing's rule, pass first (ADR-0165): a repair past its first limit at its load gets the change that carries the
load with the smallest repair across, or, when none does, the one that raises the limit most, said as the closest; a repair that is
elastic at its load gets the change that raises the limit most, the smaller repair breaking a tie. A change counts when it raises the
limit by more than 1 %. Nothing is kept: the engineer applies the change, or not.
"""

from __future__ import annotations

import time

from .changes import RepairChange, _listed, _system, in_file_units, preview_change, shown, summary
from .description import RepairError
from .repair_file import repair_from_dict, repair_report

LONGER = 1.5  # a length or the bondline is offered half as long again
BONDLINE_MOST = (0.25, "mm")  # the founder's limit for a bondline offered, 2026-12-01
LEAST_RISE = 0.01  # the first limit must rise by more than 1 % for a change to count (ADR-0152)


def _value(data: dict, table: str, key: str) -> float | None:
    block = data.get(table)
    value = block.get(key) if isinstance(block, dict) else None
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def offers(data: dict) -> list[tuple[str, str, RepairChange, str]]:
    """The written rules: (rule, title, change, why) for each change the repair can be offered, in the file's units."""
    length = _system(data)["length"][1]
    found: list[tuple[str, str, RepairChange, str]] = []
    step = _value(data, "steps", "length")
    if step is not None:
        new = float(f"{step * LONGER:.6g}")
        found.append(("longer steps", f"Make each step {shown(new)} {length} long", RepairChange(action="set", quantity="step_length", value=new),
                      "A longer step spreads its share of the load over more bond, until the shear at its ends stops falling."))
    own_lengths = isinstance(data.get("steps"), dict) and isinstance(data["steps"].get("length"), (list, tuple))
    if _listed(data) is None and data.get("kind", "flush") == "flush" and not own_lengths:  # a list of lengths has no length for a new ledge
        found.append(("one more step", "Cut one more step", RepairChange(action="add_steps", count=1),
                      "One more step shares the load among more ledges, each carrying less."))
    for table, quantity, words in (("patch", "patch_overlap", "the patch's overlap"), ("cover", "cover_overlap", "the cover plies' overlap")):
        overlap = _value(data, table, "overlap")
        if overlap is not None:
            new = float(f"{overlap * LONGER:.6g}")
            found.append((f"longer {table} overlap", f"Make {words} {shown(new)} {length}", RepairChange(action="set", quantity=quantity, value=new),
                          f"A longer overlap gives {words.removeprefix('the ')} more bond to carry the load past the hole."))
    bondline, most = _value(data, "adhesive", "thickness"), in_file_units(data, *BONDLINE_MOST, "length")
    if bondline is not None and bondline < most * (1 - 1e-9):
        new = min(float(f"{bondline * LONGER:.6g}"), most)
        found.append(("thicker bondline", f"Make the bondline {shown(new)} {length} thick", RepairChange(action="set", quantity="bondline", value=new),
                      "A thicker bondline shears less for the same slip between patch and laminate, so the shear peaks where the bond ends fall; "
                      f"offered up to {shown(most)} {length}, what a film adhesive gives."))
    return found


def suggest(data: dict) -> dict:
    """The repair worked as it is, the rules' changes each worked on a copy, and the one picked, or none with the reason. Every number is
    the hand calculation's, in the file's units."""
    began = time.perf_counter()
    repair, load = repair_from_dict(data)
    report = repair_report(repair, data["units"], load)
    before = summary(data, report)
    units = report["units"]

    def answer(state: str, **rest) -> dict:
        return {"state": state, "before": before, "units": units, "seconds": round(time.perf_counter() - began, 3), **rest}

    limit, stated = before["elastic_limit_load"], before["load"]
    if limit is None:
        return answer("none", reason="The hand calculation gives no first limit without the adhesive's shear strength: state it first.")
    past = stated is not None and abs(stated) > limit  # a push is below zero, a limit a size
    tried: list[dict] = []
    for rule, title, change, why in offers(data):
        entry = {"rule": rule, "title": title, "why": why, "change": change.model_dump()}
        try:
            preview = preview_change(data, change)
        except (RepairError, ValueError) as exc:
            tried.append({**entry, "state": "refused", "reason": str(exc)})
            continue
        after = preview["after"]
        if after["elastic_limit_load"] is None:
            tried.append({**entry, "state": "refused", "reason": "The changed repair has no first limit by hand."})
            continue
        tried.append({**entry, "state": "worked", "words": preview["words"], "repair": preview["repair"], "after": after,
                      "rise": after["elastic_limit_load"] / limit - 1.0, "limit_added": after["elastic_limit_load"] - limit,
                      "carries": stated is None or after["elastic_limit_load"] >= abs(stated)})
    worked = [t for t in tried if t["state"] == "worked"]
    rising = [t for t in worked if t["rise"] > LEAST_RISE]
    shown_ = [{k: v for k, v in t.items() if k not in ("repair", "change")} for t in tried]
    if past:
        carrying = [t for t in rising if t["carries"]]
        if carrying:
            pick, basis = min(carrying, key=lambda t: (t["after"]["repair_diameter"], -t["rise"])), "carries"
        elif rising:
            pick, basis = max(rising, key=lambda t: (t["rise"], -t["after"]["repair_diameter"])), "closest"
        else:
            return answer("none", reason=_none_reason(tried), tried=shown_)
    elif rising:
        pick, basis = max(rising, key=lambda t: (t["rise"], -t["after"]["repair_diameter"])), "largest"
    else:
        return answer("none", reason=_none_reason(tried), tried=shown_)
    suggestion = {key: pick[key] for key in ("rule", "title", "why", "change", "words", "repair", "after", "rise", "limit_added", "carries")}
    return answer("found", basis=basis, past=past, suggestion=suggestion, tried=[t for t in shown_ if t["title"] != pick["title"]])


def _none_reason(tried: list[dict]) -> str:
    if not tried:
        return "No written rule offers a change for this repair: its bondline is at 0.25 mm already and it states no step length or overlap."
    return "None of the changes tried raises the first limit by more than 1 %: the steps and overlaps are long enough to carry all they can."
