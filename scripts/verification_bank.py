"""The Verification agent's question bank (`tests/assistant-questions/verification.json`, ADR-0221) read and graded by code.

A question is a sentence an engineer writes to have a solved part held against a value from somewhere else, asked on one of the
exam's made-up parts (`case`: a file of tests/fixtures/verification/, written by scripts/make-verification-exam-fixtures.py, each a
part with one fault planted in its model, or none). The model is shown the sentence and the ids of that part's result and reads the
sentence into targets (the agent's one call); the API's checks keep or refuse them, write the pass rule, and then, with no model, work
the rounds on the case's result: the comparison, the checks of a gap in order, the one question or step. Where the round's step is a
mesh study the case holds the result after it, and the next round is worked on that.

The bank says what a right outcome is in terms code can read (`live.target`): the state; for each line of the rule the value named
and where, what it reads in the result's own unit, and its tolerance (a per cent, an amount, or `proposed` where the sentence states
none); what the sentence says of the article, where that is graded; and the rounds (`rounds`): each one's state, the checks that must
be suspect, and the step or question it offers. So the planted fault is found or it is not: nothing here is a judge's opinion, and no
model grades another's answer. `sound` is a right reading of the sentence, which the free test gives in the model's place.

Used by `api/tests/test_verification_bank.py`, which holds the bank to the API's own checks with no model, and by
`scripts/assistant-live.py --features verification`, which asks the real model. Nothing here calls a model."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BANK = ROOT / "tests" / "assistant-questions" / "verification.json"
CASES = ROOT / "tests" / "fixtures" / "verification"
FEATURE = "verification"
ROUTES = ("target",)
CLOSE = 1e-6  # how near a value read from the model's quotes is to the bank's to be the same value


def bank() -> dict[str, Any]:
    return json.loads(BANK.read_text(encoding="utf-8"))


def questions() -> list[dict[str, Any]]:
    """The bank's questions, each with its id (`verification#n`, as the other banks' are named)."""
    return [{**q, "id": f"{FEATURE}#{n}", "feature": FEATURE, "project": "part"} for n, q in enumerate(bank()["questions"], 1)]


def case_of(question: dict[str, Any]) -> dict[str, Any]:
    return json.loads((CASES / f"{question['case']}.json").read_text(encoding="utf-8"))


def as_got(proposed: Any, case: dict[str, Any]) -> dict[str, Any]:
    """What a sentence came to, as the grader reads it: the state; each line of the rule as code read it from the model's quotes; what
    the rule says of the article; and the rounds worked on the case's results, each on the result its step leaves."""
    from anisotropy_api import verification

    got: dict[str, Any] = {"state": proposed.state, "question": proposed.question, "reason": proposed.reason, "writer": proposed.writer,
                           "targets": [], "article": {"loads": [], "supports": 0}, "lines": [], "rounds": [],
                           "answer": getattr(proposed, "answer", None)}  # a refused answer in the model's own words, for the report
    if proposed.rule is None:
        return got
    kept = verification.read_rule(proposed.rule, case["result"])
    got["lines"] = [*proposed.rule["lines"], *proposed.rule["article_lines"]]
    got["targets"] = [{"quantity": t.raw["quantity"], "at": t.raw["at"], "ply": t.raw["ply"], "face": t.raw["face"], "reads": t.value,
                       "tolerance": t.tolerance, "proposed": t.proposed, "source": t.raw["source"]} for t in kept.targets]
    got["article"] = {"loads": [said.value for said in kept.article if said.kind == "load"],
                      "supports": sum(1 for said in kept.article if said.kind == "support")}
    rounds: list[dict[str, Any]] = []
    result = case["result"]
    while True:
        worked = verification.work_round(proposed.rule, result, case["setup"], case["part_map"], rounds)
        rounds.append(worked)
        after = (case.get("after") or {}).get((worked["fix"] or {}).get("key"))
        if worked["state"] != "fix" or after is None:
            break
        result = after
    got["rounds"] = [{"state": r["state"], "suspects": [c["name"] for c in r["checks"] if c["verdict"] == "suspect"],
                      "fix": (r["fix"] or {}).get("key"), "tool": (r["fix"] or {}).get("tool"), "answer": r["answer"]} for r in rounds]
    return got


def _near(a: float, b: float) -> bool:
    return math.isclose(a, b, rel_tol=CLOSE, abs_tol=1e-12)


def _band(want: Any, reads: float) -> float | None:
    """The tolerance a bank's line asks for, in the result's unit; None for one the product proposes."""
    if want == "proposed":
        return None
    return abs(reads) * want["percent"] / 100 if "percent" in want else float(want["amount"])


def faults(want: dict[str, Any], got: dict[str, Any] | None) -> list[str]:
    """Everything wrong with what a sentence came to, against the bank's `live.target`."""
    if got is None:
        return ["nothing came back"]
    if got["state"] != want["state"]:
        return [f"came to {got['state']}" + (f" ({got['reason']})" if got.get("reason") else "") + f", expected {want['state']}"]
    if want["state"] != "proposed":
        return []
    out: list[str] = []
    lines = want["targets"]
    if len(got["targets"]) != len(lines):
        out.append(f"the rule has {len(got['targets'])} lines, expected {len(lines)}")
    left = list(got["targets"])
    for line in lines:
        fits = [t for t in left if t["quantity"] in line["quantity"] and t["at"] == line["at"]]
        if not fits:
            out.append(f"no line reads {' or '.join(line['quantity'])} at {line['at']}")
            continue
        target = fits[0]
        left.remove(target)
        where = f"{target['quantity']} at {target['at']}"
        if (target["ply"], target["face"]) != (line.get("ply"), line.get("face")):
            out.append(f"{where}: ply {target['ply']} face {target['face']}, expected ply {line.get('ply')} face {line.get('face')}")
        if not _near(target["reads"], line["reads"]):
            out.append(f"{where}: the target reads {target['reads']:g} in the result's unit, expected {line['reads']:g}")
        band = _band(line["tolerance"], line["reads"])
        if band is None and not target["proposed"]:
            out.append(f"{where}: a tolerance was read from a sentence that states none")
        if band is not None and (target["proposed"] or not _near(target["tolerance"], band)):
            out.append(f"{where}: the tolerance is {'proposed' if target['proposed'] else format(target['tolerance'], 'g')}, expected {band:g}")
        if target["source"] not in line["source"]:
            out.append(f"{where}: the source is {target['source']}, expected {' or '.join(line['source'])}")
    said = want.get("article")
    if said is not None:
        loads = sorted(got["article"]["loads"])
        if len(loads) != len(said.get("loads", [])) or not all(_near(a, b) for a, b in zip(loads, sorted(said.get("loads", [])))):
            out.append(f"the article's loads read {loads}, expected {said.get('loads', [])}")
        if got["article"]["supports"] != said.get("supports", 0):
            out.append(f"the article's supports number {got['article']['supports']}, expected {said.get('supports', 0)}")
    if out:
        return out
    rounds = want.get("rounds") or []
    if len(got["rounds"]) != len(rounds):
        out.append(f"{len(got['rounds'])} rounds were worked ({', '.join(r['state'] for r in got['rounds'])}), expected {len(rounds)}")
    for n, (round_, worked) in enumerate(zip(rounds, got["rounds"]), 1):
        if worked["state"] != round_["state"]:
            out.append(f"round {n} ended {worked['state']}, expected {round_['state']}")
        missing = [name for name in round_.get("suspects", []) if name not in worked["suspects"]]
        if missing:
            out.append(f"round {n} does not suspect {', '.join(missing)}")
        extra = [name for name in worked["suspects"] if name not in round_.get("suspects", [])]
        if extra:
            out.append(f"round {n} suspects {', '.join(extra)}, which nothing was planted in")
        if worked["fix"] != round_.get("fix"):
            out.append(f"round {n} offers {worked['fix']}, expected {round_.get('fix')}")
    return out


def shown(got: dict[str, Any] | None) -> str:
    """What a sentence came to, in one line for a report."""
    if got is None:
        return "nothing"
    if got["state"] != "proposed":
        said = f" The model's answer: {json.dumps(got['answer'], ensure_ascii=False)[:600]}" if got["state"] == "refused" and got.get("answer") else ""
        return f"{got['state']}: {got.get('question') or got.get('reason') or ''}".strip() + said
    rounds = "; ".join(f"round {n}: {r['state']}" + (f", suspects {', '.join(r['suspects'])}" if r["suspects"] else "")
                       + (f", offers {r['fix']}" if r["fix"] else "") for n, r in enumerate(got["rounds"], 1))
    return " ".join(got["lines"]) + (f" Then {rounds}." if rounds else "")
