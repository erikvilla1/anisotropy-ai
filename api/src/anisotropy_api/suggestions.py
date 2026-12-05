"""One suggestion after a result (ADR-0152), for a coupon and a plate: the lowest margin the result gives, read where the chat reads it,
and one change to try next, written as a typed change and judged by a real preview solve of the model as changed.

- `lowest_margin`: from a result's summary as the fea package wrote it (ADR-0085), the answer the chat leads with: the criterion that
  fails first on the answer's basis (the gauge section where a coupon has one, else the whole model), its load factor R (or, with
  nonlinear geometry, its failure index), the ply, its angle, the mode, the element and the place. Nothing is computed.
- `candidates`: the changes the written rules below offer for that answer, each a typed change: plies added through
  `setup_tools.change_setup` row changes, a ply turned, or the part made wider through `shape_tools.change_shape`. A rule never picks a
  number of a result; it picks a change, and the preview says what the change does.
- `suggest`: the setup previewed as it is (the lowest margin), each candidate previewed on a copy, and the one that raises R the most
  offered, or none, with what was tried. Every number the answer holds is a preview solve's (ADR-0001); no model is asked.

The rules, by what fails first and how the part is loaded (`loading_of`):

- Fibres fail (tension or compression along the ply's fibres): under a force or a pressure, more plies at that angle share the load.
- The matrix fails across the fibres: under a force or a pressure, plies turned a quarter turn from the weak ply carry the load along
  their fibres; a weak ply at 0° or 90° may also be turned to that angle (one at another angle is half a ± pair, and stays).
- With no mode to go by (an interactive criterion with no maximum stress or strain beside it at that angle), both directions are tried.
- In-plane shear: under a force or a pressure, plies at 45° either side of the weak ply carry the shear along their fibres.
- A force along the part's length (a coupon under a force, a plate pulled on its ends): the part made 25 % wider spreads it.
- Under a set travel (a coupon's displacement, a plate's set move) the travel sets the strain, and a ply fails at much the same strain
  whatever the plies or the size: no rule applies, and the answer says so and that a force compares designs.
- Plies added go in at the middle of the stack under a force, and on the outside under a pressure, where bending strains them most.
- A change keeps the laminate the engineer stated in shape: a symmetric stack stays symmetric (its rows are the lower half), an angle other
  than 0° and 90° goes in as a ± pair so a balanced stack stays balanced, the form's ply rows are not exceeded, the stack keeps two
  angles at least, and each of the 0°, ±45° and 90° families that held 10 % of the plies or more still does (the 10 % rule).
- A change is offered only when its preview raises R by more than 1 % (lowers the failure index, with nonlinear geometry); the largest
  rise is offered, the earlier rule on a tie.
"""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Callable

from . import setup_tools, shape_tools
from .proposals import _written

CRITERION_NAMES = {"max_stress": "Maximum stress", "max_strain": "Maximum strain", "tsai_hill": "Tsai-Hill", "tsai_wu": "Tsai-Wu"}
# The engine's governing modes in short words, as the chat says them (lib/studio-answer.ts MODE_SHORT, fea explain.py MODE_WORDS).
MODE_WORDS = {
    "longitudinal tension": "tension along the fibres", "longitudinal compression": "compression along the fibres",
    "transverse tension": "tension across the fibres", "transverse compression": "compression across the fibres", "in-plane shear": "in-plane shear",
    "interactive": "the combined stresses", "none": "no stress",
}
FIBRES = ("longitudinal tension", "longitudinal compression")
ACROSS = ("transverse tension", "transverse compression")
SHEAR = ("in-plane shear",)
MODE_CRITERIA = ("max_stress", "max_strain")  # the criteria that name a mode: an interactive criterion's driver is read from them
BASIS_WORDS = {"gauge": "the gauge section", "whole": "the whole model"}
LOADINGS = ("force", "pressure", "travel")
END_REGIONS = ("Edge-Bottom", "Edge-Top", "Tab-Bottom", "Tab-Top")  # a plate's ends: a force along y there pulls along its length
MAX_PLY_ROWS = 20  # the form's ply rows (anisotropy_fea.intake.PLIES; api/tests/test_suggestions.py holds it to the form's definition)
MAX_CANDIDATES = 3
RISE = Decimal("0.01")  # a change is offered only when its preview raises R by more than this share
WIDER = Decimal("1.25")
FAMILY_SHARE = Decimal("0.1")  # the 10 % rule
TRAVEL = ("under a set travel the strain is set, and a ply fails at much the same strain whatever the plies or the size: no change "
          "raises R by much. Load it by a force to compare designs")
PREVIEWS = 1 + MAX_CANDIDATES  # the most previews a suggestion asks for: the setup as it is, and each candidate


# ----------------------------------------------------------------------------------------------------- the lowest margin

def _element_number(label: Any) -> int | None:
    text = str(label or "")
    tail = text[text.rfind(".") + 1:]
    return int(tail) if tail.isdigit() else None


def lowest_margin(summary: dict[str, Any] | None) -> dict[str, Any] | None:
    """The answer a result leads with (ADR-0085), as `answerOf` in `lib/studio-answer.ts` reads it: the verdict's earliest criterion on
    the verdict's basis, with its R (`factor`) and failure index, the ply that fails first and its angle, face and mode, the element and
    the place, and whether a ply has already failed. `driver` is the mode a rule acts on: the criterion's own, or for an interactive
    criterion (Tsai-Hill, Tsai-Wu) the mode the maximum stress or strain criterion names for a ply at the same angle, else None.
    `measure` is what a change is judged by: R, or with nonlinear geometry (ADR-0142) the failure index, since R is then no multiple of
    the load. None for a result with no answer (no criterion chosen, or written before the package wrote one)."""
    if not isinstance(summary, dict) or not isinstance(summary.get("verdict"), dict):
        return None
    verdict = summary["verdict"]
    basis = verdict.get("basis") if verdict.get("basis") in BASIS_WORDS else "whole"
    table = (summary.get("fpf_gauge") if basis == "gauge" else summary.get("fpf")) or {}
    criterion = verdict.get("earliest")
    row = table.get(criterion) if isinstance(table, dict) else None
    if not isinstance(row, dict) or row.get("fails") is None or not isinstance(row.get("factor"), (int, float)):
        return None
    mode = str(row.get("mode") or "")
    driver = mode if mode in (*FIBRES, *ACROSS, *SHEAR) else None
    if driver is None:
        for other in MODE_CRITERIA:
            found = table.get(other)
            if isinstance(found, dict) and found.get("angle") == row.get("angle") and found.get("mode") in (*FIBRES, *ACROSS, *SHEAR):
                driver = found["mode"]
                break
    followed = bool(summary.get("followed"))
    outside = verdict.get("outside_earlier") if isinstance(verdict.get("outside_earlier"), dict) else None
    return {
        "criterion": criterion, "name": CRITERION_NAMES.get(criterion, criterion), "factor": row["factor"], "index": row.get("index"),
        "fails": bool(row["fails"]), "ply": row.get("ply"), "angle": row.get("angle"), "face": row.get("face"),
        "tied_plies": [p for p in row.get("tied_plies") or [] if p != row.get("ply")], "mode": mode, "mode_words": MODE_WORDS.get(mode, mode),
        "driver": driver, "element": _element_number(row.get("label")), "place": row.get("place"), "basis": basis,
        "basis_words": BASIS_WORDS[basis], "touches_held": bool(row.get("touches_held")), "at_held_corner": bool(row.get("at_held_corner")),
        "followed": followed, "measure": "index" if followed else "factor",
        "outside": None if outside is None else {"criterion": outside.get("criterion"), "factor": outside.get("factor"), "place": outside.get("place"),
                                                  "touches_grip": bool(outside.get("touches_grip")), "near_tab": bool(outside.get("near_tab"))},
    }


def raises(before: dict[str, Any], after: dict[str, Any]) -> bool:
    """Whether a change's lowest margin is better than the setup's by more than `RISE`: R higher, or with nonlinear geometry the failure
    index lower. Judged on the two answers as the previews wrote them."""
    if before["measure"] == "index" or after["measure"] == "index":
        b, a = before.get("index"), after.get("index")
        return isinstance(b, (int, float)) and isinstance(a, (int, float)) and a > 0 and Decimal(repr(b)) > Decimal(repr(a)) * (1 + RISE)
    return Decimal(repr(after["factor"])) > Decimal(repr(before["factor"])) * (1 + RISE)


def _better(a: dict[str, Any], b: dict[str, Any]) -> bool:
    """Whether answer `a` is strictly better than `b`, by the measure both are judged by."""
    if a["measure"] == "index" or b["measure"] == "index":
        return (a.get("index") or 0) < (b.get("index") or 0)
    return a["factor"] > b["factor"]


# ----------------------------------------------------------------------------------------------------- how the part is loaded

def loading_of(content: dict[str, Any], summary: dict[str, Any]) -> str:
    """How the part is loaded, as the rules read it: `travel` under a set displacement (a coupon's displacement control, or a plate with a
    set move), `pressure` for a plate under a pressure, `force` otherwise."""
    if shape_tools.template_of(content) == "plate":
        lists = setup_tools.lists_of(content)
        if any(setup_tools._text(s.get("value")).strip() for s in lists["supports"]):
            return "travel"
        return "pressure" if any(l.get("kind") == "pressure" for l in lists["loads"]) else "force"
    control = (summary.get("applied") or {}).get("control")
    return "travel" if control == "displacement" else "force"


def pulled_along_its_length(content: dict[str, Any], loading: str) -> bool:
    """Whether the load is a force along the part's length, which a wider part spreads: a coupon under a force, or a plate whose every
    load is a force along y on one of its ends."""
    if loading != "force":
        return False
    if shape_tools.template_of(content) != "plate":
        return True
    loads = setup_tools.lists_of(content)["loads"]
    return bool(loads) and all(l.get("kind") == "force" and l.get("dof") == 2 and l.get("region") in END_REGIONS for l in loads)


# ----------------------------------------------------------------------------------------------------- the laminate

def _angle(text: str) -> Decimal | None:
    return setup_tools._decimal(text)


def normalised(angle: Decimal) -> Decimal:
    """An angle in (-90, 90], as a ply's angle is stated: 180° turns a ply onto itself."""
    while angle > 90:
        angle -= 180
    while angle <= -90:
        angle += 180
    return angle


def _deg(angle: Decimal) -> str:
    return _written(angle) if angle >= 0 else f"−{_written(-angle)}"


def stack_of(form: dict[str, str]) -> tuple[list[str], bool] | str:
    """The ply rows as written, bottom first, and whether they are the lower half of a symmetric stack; or why no rule can change them."""
    if form.get("material_kind") == "isotropic":
        return "the material is isotropic: it has no plies to add or turn"
    rows = [setup_tools._text(form.get(f"ply_{i}")).strip() for i in range(1, MAX_PLY_ROWS + 1)]
    filled = [i for i, r in enumerate(rows) if r]
    if not filled:
        return "the setup states no plies"
    if filled != list(range(len(filled))):
        return "the ply rows have a gap: fill them from Ply 1 up first"
    stack = rows[:len(filled)]
    if any(_angle(a) is None for a in stack):
        return "a ply row is not a number"
    return stack, setup_tools._text(form.get("symmetric")).strip() == "yes"


def laminate(stack: list[str], symmetric: bool) -> list[Decimal]:
    """Every ply's angle, bottom first: the rows, mirrored for a symmetric stack."""
    angles = [normalised(_angle(a)) for a in stack]  # type: ignore[arg-type]
    return angles + angles[::-1] if symmetric else angles


def row_of(ply: int, stack: list[str], symmetric: bool) -> int | None:
    """The row (from 1) a ply of the laminate (from 1) is stated by: a symmetric stack's upper half mirrors its rows."""
    n = len(stack)
    if symmetric:
        return ply if 1 <= ply <= n else 2 * n + 1 - ply if n < ply <= 2 * n else None
    return ply if 1 <= ply <= n else None


def _family(angle: Decimal) -> str:
    a = abs(normalised(angle))
    return "0" if a == 0 else "90" if a == 90 else "45" if a == 45 else "other"


def keeps_its_shape(before: list[Decimal], after: list[Decimal]) -> str | None:
    """Why a laminate after a change breaks the shape the engineer stated, or None: it keeps two angles at least, and every family of
    0°, ±45° and 90° that held 10 % of the plies or more before still does (the 10 % rule)."""
    if len(set(after)) < 2:
        return "it would leave every ply at one angle"

    def share(family: str, angles: list[Decimal]) -> Decimal:
        return Decimal(sum(_family(a) == family for a in angles)) / Decimal(len(angles))

    for family, words in (("0", "0°"), ("45", "±45°"), ("90", "90°")):
        if share(family, before) >= FAMILY_SHARE and share(family, after) < FAMILY_SHARE:
            return f"it would leave fewer than 10 % of the plies at {words}"
    return None


# ----------------------------------------------------------------------------------------------------- the candidates

@dataclass
class Candidate:
    """A change a rule offers: its rule, its words, the typed changes (rows for `plies`, shape changes for `shape`), and the row changes
    they compile into, or why it cannot be made (`refused`)."""

    rule: str
    kind: str  # plies or shape
    title: str
    why: str
    changes: list[dict[str, Any]]
    refused: str | None = None
    layup: tuple[str, str] | None = None  # a ply change's stack before and after, as the page writes a layup


def _pair(angle: Decimal) -> list[Decimal]:
    """The plies added for one direction in a stack's lower half: one at 0° or 90°, a ± pair at any other angle."""
    a = normalised(angle)
    return [a] if a in (0, 90) else [abs(a), -abs(a)]


def _rows(stack: list[str], new: list[str]) -> list[dict[str, Any]]:
    return [{"action": "row", "key": f"ply_{i}", "value": value} for i, value in enumerate(new, start=1)
            if i > len(stack) or _angle(stack[i - 1]) != _angle(value)]


def layup_words(stack: list[str], symmetric: bool) -> str:
    """A stack as the page writes it: "[45/0/−45/90]s", the rows bottom first."""
    return "[" + "/".join(_deg(normalised(_angle(a))) for a in stack) + "]" + ("s" if symmetric else "")  # type: ignore[arg-type]


def _plies_words(added: list[Decimal]) -> str:
    angles = sorted(set(added), reverse=True)
    count = {2: "two", 4: "four", 6: "six", 8: "eight"}.get(len(added), str(len(added)))
    return f"Add {count} {_deg(angles[0])}° plies" if len(angles) == 1 else f"Add {count} plies at {' and '.join(f'{_deg(a)}°' for a in angles)}"


def _added(stack: list[str], symmetric: bool, half: list[Decimal], outside: bool) -> list[str] | str:
    """The rows after plies are added: in a symmetric stack the lower half takes `half` (at the midplane, or on the outside); a stack stated
    whole takes `half` and its mirror (at the middle, or on both faces), so a symmetric one stays symmetric."""
    written = [_written(a) for a in half]
    if symmetric:
        rows = written + stack if outside else stack + written
    elif outside:
        rows = written + stack + written[::-1]
    else:
        middle = len(stack) // 2
        rows = stack[:middle] + written + written[::-1] + stack[middle:]
    if len(rows) > MAX_PLY_ROWS:
        return f"the form holds {MAX_PLY_ROWS} ply rows, and this would need {len(rows)}"
    return rows


def _ply_names(row: int, stack: list[str], symmetric: bool) -> str:
    """The plies a row states, in words: "ply 4", or a symmetric stack's "plies 4 and 5"."""
    plies = sorted({row, 2 * len(stack) + 1 - row}) if symmetric else [row]
    return f"ply {plies[0]}" if len(plies) == 1 else f"plies {plies[0]} and {plies[1]}"


def candidates(content: dict[str, Any], lowest: dict[str, Any], loading: str) -> list[Candidate] | str:
    """The changes the rules offer for this answer, in the order the rules rank them, at most `MAX_CANDIDATES`; or why none applies."""
    if loading == "travel":
        return TRAVEL
    form = setup_tools.form_of(content)
    found = stack_of(form)
    plies_why = found if isinstance(found, str) else None
    out: list[Candidate] = []
    if not isinstance(found, str):
        stack, symmetric = found
        row = row_of(int(lowest["ply"] or 0), stack, symmetric)
        theta = _angle(stack[row - 1]) if row else None
        if row is None or theta is None or lowest.get("angle") is None or normalised(theta) != normalised(Decimal(repr(float(lowest["angle"])))):
            return "the result is not of this setup: its weak ply is not the setup's. Run it again for a suggestion"
        theta = normalised(theta)
        before = laminate(stack, symmetric)
        driver = lowest["driver"]
        names = _ply_names(row, stack, symmetric)
        outside = loading == "pressure"  # bending: plies on the outside carry it best
        where = "They go on the outside, where the bending stresses are largest." if outside else "They go in at the middle of the stack."

        def add(directions: list[Decimal], rule: str, why: str) -> None:
            half = list(dict.fromkeys(a for d in directions for a in _pair(d)))
            rows = _added(stack, symmetric, half, outside)
            added = half * 2
            title = _plies_words(added)
            if isinstance(rows, str):
                out.append(Candidate(rule, "plies", title, why, [], refused=rows))
                return
            broken = keeps_its_shape(before, laminate(rows, symmetric))
            balanced = " They go in as ± pairs, so the stack stays balanced." if any(a not in (0, 90) for a in half) else ""
            out.append(Candidate(rule, "plies", title, f"{why}{balanced} {where}", _rows(stack, rows), refused=broken,
                                 layup=(layup_words(stack, symmetric), layup_words(rows, symmetric))))

        def turn(to: Decimal, rule: str, why: str) -> None:
            if theta not in (0, 90):  # a ply of a ± pair turned alone would leave the stack unbalanced
                return
            to = normalised(to)
            rows = list(stack)
            rows[row - 1] = _written(to)
            title = f"Turn {names} from {_deg(theta)}° to {_deg(to)}°"
            broken = keeps_its_shape(before, laminate(rows, symmetric))
            out.append(Candidate(rule, "plies", title, why, _rows(stack, rows), refused=broken,
                                 layup=(layup_words(stack, symmetric), layup_words(rows, symmetric))))

        across = normalised(theta + 90)
        if driver in FIBRES or driver is None:
            add([theta], "fibres-share", f"The {_deg(theta)}° fibres carry the load and fail first; more of them share it.")
        if driver in ACROSS or driver is None:
            add([across], "across-carry", f"The load runs across the fibres of {names} ({_deg(theta)}°); plies at {_deg(across)}° carry it along theirs.")
        if driver in ACROSS:
            turn(across, "turn-weak-ply", f"{names.capitalize()} ({_deg(theta)}°) fails across its fibres; turned to {_deg(across)}° it carries the load along them.")
        if driver in SHEAR:
            add([theta + 45, theta - 45], "shear-pair", f"{names.capitalize()} ({_deg(theta)}°) fails in shear; plies at 45° to it carry shear along their fibres.")
    if pulled_along_its_length(content, loading):
        out.append(Candidate("wider", "shape", "Make it 25 % wider", "The same force over a wider part lowers the stress.",
                             [{"action": "scale", "size": "width", "factor": str(WIDER)}]))
    if not out:
        return plies_why or "no rule offers a change for this answer"
    unique: list[Candidate] = []  # a ±45° ply's plies along and across its fibres are the same pair: tried once
    for candidate in out:
        if not any(c.changes == candidate.changes and c.kind == candidate.kind for c in unique):
            unique.append(candidate)
    return unique[:MAX_CANDIDATES]


# ----------------------------------------------------------------------------------------------------- the suggestion

@dataclass
class Previewed:
    """A preview solve of a setup, as the live solver answered it: the summary (None when nothing was solved) and the setup check."""

    summary: dict[str, Any] | None
    checklist: dict[str, Any]


NOT_THE_PARTS = shape_tools.NOT_THE_PARTS


def first_problem(checklist: dict[str, Any]) -> str:
    """Why a setup was not solved, in the check's words: its first item that fails or misses, a run's own items (the second solver, the
    report) left out."""
    for item in checklist.get("items") or []:
        if item.get("state") in ("fail", "missing") and item.get("id") not in NOT_THE_PARTS:
            return f"{item.get('label') or item.get('id')}: {item.get('message') or item.get('state')}"
    return "the setup check stopped it"


def _made(content: dict[str, Any], candidate: Candidate, every: bool, checklist: dict[str, Any]) -> tuple[dict[str, Any], list[dict], list[str]] | str:
    """The setup after a candidate, its row changes and the lines of what changed; or why the setup's own tools refuse it."""
    if candidate.kind == "shape":
        changed = shape_tools.change_shape(content, candidate.changes, every=every, checklist=checklist)
        if not changed.ok:
            return "; ".join(r["reason"] for r in changed.refused)
        return changed.content, changed.rows, changed.done
    made = setup_tools.change_setup(content, candidate.changes)
    if not made.ok:
        return "; ".join(r["reason"] for r in made.refused)
    return made.content, candidate.changes, made.done


def sizes_moved(before: dict[str, Any], after: dict[str, Any], content: dict[str, Any]) -> list[dict[str, Any]]:
    """The sizes the fea package chose for blank rows that a change moved (a coupon's standard sizes follow its layup's class): each with
    its label, before and after, as the two checks wrote them."""
    was, now = shape_tools.chosen_sizes(before), shape_tools.chosen_sizes(after)
    form = setup_tools.form_of(content)
    return [{"row": key, "label": shape_tools._label(key, form), "before": was[key]["value"], "after": now[key]["value"]}
            for key in shape_tools.SIZE_KEYS if key in was and key in now and was[key]["value"] != now[key]["value"]]


def suggest(content: dict[str, Any], preview: Callable[[dict[str, Any]], Previewed], every: bool = False, parallel: int = 1) -> dict[str, Any]:
    """The lowest margin of the setup as it stands and one change to try, every number from a preview solve. `preview` solves a setup as
    the page would send it; `parallel` previews run at once (the live solver's warm workers). The answer's `state`:

    - `suggested`: `suggestion` is the change whose preview raised R the most, by more than 1 %; `tried` holds every candidate.
    - `none`: no candidate raised R, or no rule offers one; `reason` says why, and `tried` what was previewed.
    - `no_answer`: the result gives no first-ply failure to improve (no criterion, an isotropic coupon's).
    - `unsolved`: the setup as it stands does not solve; `reason` is the check's.
    """
    started = time.perf_counter()
    digest = setup_tools.content_digest(content)
    base = preview(content)
    previews = 1

    def answer(state: str, **rest: Any) -> dict[str, Any]:
        return {"state": state, "lowest": rest.get("lowest"), "suggestion": rest.get("suggestion"), "tried": rest.get("tried", []),
                "reason": rest.get("reason"), "loading": rest.get("loading"), "digest": digest, "previews": previews,
                "seconds": round(time.perf_counter() - started, 3)}

    if base.summary is None:
        return answer("unsolved", reason=first_problem(base.checklist))
    lowest = lowest_margin(base.summary)
    if lowest is None:
        return answer("no_answer", reason="the result gives no first-ply failure: choose a failure criterion to have one")
    loading = loading_of(content, base.summary)
    offered = candidates(content, lowest, loading)
    if isinstance(offered, str):
        return answer("none", lowest=lowest, loading=loading, reason=offered)

    tried: list[dict[str, Any]] = []
    ready: list[tuple[int, Candidate, dict[str, Any], list[dict], list[str]]] = []
    for i, candidate in enumerate(offered):
        entry = {"rule": candidate.rule, "kind": candidate.kind, "title": candidate.title, "state": "refused", "after": None, "reason": candidate.refused}
        tried.append(entry)
        if candidate.refused:
            continue
        made = _made(content, candidate, every, base.checklist)
        if isinstance(made, str):
            entry["reason"] = made
            continue
        ready.append((i, candidate, *made))

    with ThreadPoolExecutor(max_workers=max(1, min(parallel, len(ready) or 1))) as pool:
        solved = list(pool.map(lambda r: preview(r[2]), ready))
    previews += len(ready)

    best: tuple[dict[str, Any], int, Candidate, dict[str, Any], list[dict], list[str], Previewed] | None = None
    for (i, candidate, after_content, rows, done), found in zip(ready, solved):
        entry = tried[i]
        if found.summary is None:
            entry["reason"] = f"the setup check refuses it: {first_problem(found.checklist)}"
            continue
        after = lowest_margin(found.summary)
        if after is None:
            entry.update(state="no_answer", reason="its result gives no first-ply failure")
            continue
        better = raises(lowest, after)
        entry.update(state="raises" if better else "no_rise", after=after, reason=None)
        if better and (best is None or _better(after, best[0])):
            best = (after, i, candidate, after_content, rows, done, found)

    if best is None:
        better_words = "raises R" if lowest["measure"] == "factor" else "lowers the failure index"
        reason = (f"none of the changes the rules offer {better_words} by more than 1 %" if ready else
                  "; ".join(f"{t['title']}: {t['reason']}" for t in tried))
        return answer("none", lowest=lowest, loading=loading, tried=tried, reason=reason)
    after, _, candidate, after_content, rows, done, found = best
    suggestion = {"rule": candidate.rule, "kind": candidate.kind, "title": candidate.title, "why": candidate.why, "changes": candidate.changes,
                  "rows": rows, "done": done, "layup": None if candidate.layup is None else {"before": candidate.layup[0], "after": candidate.layup[1]},
                  "after": after, "sizes_moved": sizes_moved(base.checklist, found.checklist, content),
                  "digest_after": setup_tools.content_digest(after_content)}
    return answer("suggested", lowest=lowest, loading=loading, tried=tried, suggestion=suggestion)
