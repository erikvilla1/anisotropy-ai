"""One change to try after a wing's result (ADR-0165): written rules offer ply changes for the check that governs, each is worked on
a copy of the wing file by the hand calculation, as `preview_change` works one (ADR-0128), and one is picked by the founder's rule.

The founder's rule (2026-12-01, "Pass first, then per kg"): a wing that fails gets the lightest change that brings every margin to
zero or more; when none tried does, the one that raises the lowest margin the most, said so. A wing that passes gets the change that
adds the most margin for each unit of mass added. A change counts only when it raises the lowest strength ratio (1 + the margin at
ultimate load) by more than 1 %, as for a coupon (ADR-0152), and only when it breaks no design rule the part met before.

The rules know the check that governs and its mode, never the engineer's aims: a mass limit, how the part is made, a stack they must
keep. Nothing is kept here: the engineer applies the change, or not.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

from .changes import EDGE, PARTS, PlyChange, _angle_words, change_wing, change_words, wing_summary

STRETCHES = (0.25, 0.5, 0.75, 1.0)  # a change runs from the root to one of these fractions of the half span, past the governing station
LEAST_RISE = 0.01  # the lowest strength ratio must rise by more than 1 % for a change to count (ADR-0152)
FIBRE = ("longitudinal tension", "longitudinal compression")
TRANSVERSE = ("transverse tension", "transverse compression")
SHEAR = ("in-plane shear",)
MEMBER = {"skin": "skin", "spar": "spar", "spar_caps": "cap"}  # a part of the wing file, as the report's design rules name it


@dataclass(frozen=True)
class Offer:
    """Plies a written rule offers: pairs of each angle added to one part, at each stretch from the root that covers the station."""

    rule: str
    part: str
    angles: tuple[float, ...]
    why: str


def worked(data: dict) -> dict:
    """The wing file worked by hand, in its own units: the report the page shows."""
    from .analysis import analyze_wing
    from .wing_file import wing_from_dict, wing_report

    wing, envelope = wing_from_dict(data)
    return wing_report(analyze_wing(wing, envelope), data.get("units", "SI"), data.get("envelope", {}).get("speed_unit", "m/s"))


def lowest_margin(report: dict) -> dict | None:
    """The check that governs, as the report names it (case, label, altitude, check, margin at ultimate load), with where and how from
    that case's own entry: the station from the root, the member, the ply's angle and the mode. None when no case ran."""
    governing = report.get("governing")
    if not governing:
        return None
    for case in report["cases"]:
        if case["number"] == governing["case"] and case["altitude"] == governing["altitude"]:
            check = case["checks"].get(governing["check"]) or {}
            return {**governing, **{key: check.get(key) for key in ("station", "member", "ply_angle", "mode", "strength_ratio")}}
    return dict(governing)


def _where(lowest: dict, units: dict) -> str:
    station = lowest.get("station")
    place = "at the root" if station is not None and station < EDGE else f"{station:.3g} {units['length']} from the root" if station is not None else ""
    ply = f"{_angle_words(lowest['ply_angle'])} ply" if lowest.get("ply_angle") is not None else ""
    member = " ".join(w for w in (lowest.get("member") or "", ply) if w)
    return ", ".join(w for w in (f"the {member}" if member else "", place, f"case {lowest['case']} ({lowest['label']})") if w)


def offers(data: dict, lowest: dict, units: dict) -> list[Offer]:
    """The written rules: the plies offered for the check that governs and its mode. Spar caps are offered only on a wing that has them."""
    check, mode = lowest["check"], lowest.get("mode") or ""
    where = _where(lowest, units)
    caps = "spar_caps" in data
    found: list[Offer] = []
    if check == "skin plies":
        if mode in FIBRE or mode in TRANSVERSE:
            found.append(Offer("skin 0°", "skin", (0.0,), f"The lowest margin is {mode} in {where}: plies at 0° carry the wing's bending along the span."))
            if caps:
                found.append(Offer("caps 0°", "spar_caps", (0.0,), f"The lowest margin is {mode} in {where}: the spar caps carry most of the bending, at 0°."))
        if mode in SHEAR or mode in TRANSVERSE:
            found.append(Offer("skin ±45°", "skin", (45.0, -45.0), f"The lowest margin is {mode} in {where}: plies at ±45° carry the skin's shear."))
    elif check == "spar plies":
        if mode in SHEAR or mode in TRANSVERSE:
            found.append(Offer("webs ±45°", "spar", (45.0, -45.0), f"The lowest margin is {mode} in {where}: plies at ±45° carry the webs' shear."))
        if mode in FIBRE or mode in TRANSVERSE:
            found.append(Offer("webs 0°", "spar", (0.0,), f"The lowest margin is {mode} in {where}: plies at 0° carry the webs' bending along the span."))
            if caps:
                found.append(Offer("caps 0°", "spar_caps", (0.0,), f"The lowest margin is {mode} in {where}: the spar caps carry most of the bending, at 0°."))
    elif check == "skin buckling":
        why = f"The lowest margin is the skin's buckling in {where}: a thicker skin buckles at a higher load"
        found.append(Offer("skin 0° against buckling", "skin", (0.0,), f"{why}; plies at 0° are tried."))
        found.append(Offer("skin ±45° against buckling", "skin", (45.0, -45.0), f"{why}; plies at ±45° are tried."))
    elif check == "web buckling":
        found.append(Offer("webs ±45° against buckling", "spar", (45.0, -45.0),
                           f"The lowest margin is a web's buckling in shear in {where}: plies at ±45° stiffen a web against it."))
    return found


def _stretch_ends(data: dict, lowest: dict) -> list[float]:
    """The ends of the stretches from the root that reach past the governing station; the whole span alone when there is none."""
    station, half_span = lowest.get("station"), float(data["geometry"]["half_span"])
    if station is None or not half_span > 0:
        return [1.0]
    return [end for end in STRETCHES if end > 1 - EDGE or end * half_span > station + EDGE * half_span]


def _changes(offer: Offer, end: float) -> list[PlyChange]:
    return [PlyChange(action="add_plies", part=offer.part, angle=angle, count=2, end=end) for angle in offer.angles]


def _title(offer: Offer, end: float) -> str:
    """The change in a heading's words, 60 characters at most: a ±45° pair is four plies, the stretch a percentage of the half span."""
    count = 2 * len(offer.angles)
    angles = "±45°" if len(offer.angles) == 2 else _angle_words(offer.angles[0])
    span = "along the whole span" if end > 1 - EDGE else f"from the root to {100 * end:g} % span"
    return f"Add {count} {angles} plies to {PARTS[offer.part]} {span}"


def _broken(report: dict, member: str) -> dict[str, str]:
    """The design rules a part breaks somewhere, by name, with the words of the first place it breaks each."""
    found: dict[str, str] = {}
    for rule in report.get("rules", []):
        if rule["part"] == member and not rule["met"]:
            found.setdefault(rule["rule"], rule["words"])
    return found


def suggest(data: dict) -> dict:
    """The wing worked as it is, the rules' changes each worked on a copy, and the one the founder's rule picks, or none with the reason.
    Every number is the hand calculation's, in the file's units."""
    began = time.perf_counter()
    report = worked(data)
    units = report["units"]
    lowest = lowest_margin(report)

    def answer(state: str, **rest) -> dict:
        return {"state": state, "lowest": lowest, "passes": report["passes"], "units": units,
                "seconds": round(time.perf_counter() - began, 3), **rest}

    if lowest is None or report["passes"] is None:
        return answer("none", reason="No flight case ran, so there is no margin to raise: give the envelope the values its cases need.")
    before = wing_summary(report)
    ratio = 1.0 + before["governing"]["margin_ultimate"]
    tried: list[dict] = []
    for offer in offers(data, lowest, units):
        for end in _stretch_ends(data, lowest):
            changes, title = _changes(offer, end), _title(offer, end)
            entry = {"rule": offer.rule, "title": title, "why": offer.why, "changes": [c.model_dump() for c in changes]}
            try:
                changed, words = data, []
                for change in changes:
                    words.append(change_words(changed, change))
                    changed = change_wing(changed, change)
                after_report = worked(changed)
            except ValueError as exc:
                tried.append({**entry, "state": "refused", "reason": str(exc)})
                continue
            newly = {name: text for name, text in _broken(after_report, MEMBER[offer.part]).items()
                     if name not in _broken(report, MEMBER[offer.part])}
            if newly:
                tried.append({**entry, "state": "refused", "reason": next(iter(newly.values()))})
                continue
            after = wing_summary(after_report)
            margin_added = after["governing"]["margin_ultimate"] - before["governing"]["margin_ultimate"]
            mass_added = after["mass"] - before["mass"]
            tried.append({**entry, "state": "worked", "words": " ".join(words), "wing": changed, "after": after,
                          "rise": (1.0 + after["governing"]["margin_ultimate"]) / ratio - 1.0, "margin_added": margin_added,
                          "mass_added": mass_added, "per_mass": margin_added / mass_added if mass_added > 0 else None,
                          "rules": [rule for rule in after_report["rules"] if rule["part"] == MEMBER[offer.part]]})
    worked_ = [t for t in tried if t["state"] == "worked"]
    rising = [t for t in worked_ if t["rise"] > LEAST_RISE]
    shown = [{k: v for k, v in t.items() if k not in ("wing", "rules", "changes")} for t in tried]
    if not tried:
        return answer("none", reason=f"No written rule offers a change for {lowest['check']} in {lowest.get('mode') or 'this mode'} yet.",
                      before=before)
    if report["passes"] is False:
        passing = [t for t in worked_ if t["after"]["passes"]]
        if passing:
            pick, basis = min(passing, key=lambda t: (t["mass_added"], -t["margin_added"])), "passes"
        elif rising:
            pick, basis = max(rising, key=lambda t: (t["rise"], -t["mass_added"])), "closest"
        else:
            return answer("none", reason="None of the changes tried raises the lowest margin by more than 1 %.", before=before, tried=shown)
    else:
        with_mass = [t for t in rising if t["per_mass"] is not None]
        if not with_mass:
            return answer("none", reason="None of the changes tried raises the lowest margin by more than 1 %.", before=before, tried=shown)
        pick, basis = max(with_mass, key=lambda t: (t["per_mass"], t["margin_added"])), "per_mass"
    suggestion = {key: pick[key] for key in ("rule", "title", "why", "changes", "words", "wing", "after", "rise", "margin_added",
                                             "mass_added", "per_mass", "rules")}
    others = [t for t in shown if t["title"] != pick["title"]]
    return answer("found", basis=basis, before=before, suggestion=suggestion, tried=others)
