"""The orchestrator's question bank (`tests/assistant-questions/orchestrator.json`, ADR-0191 amendment 1) read and graded by code.

A question is a sentence an engineer types on a project (`route` "stages": which agents work on it, in what order) or a moment later
in the same request (`route` "next": an earlier stage has ended with facts, and the stage that waits on them goes on, is skipped or
stops the request). The bank says what a right answer holds in terms code can read: who is in each stage, whether a stage waits on a
result, and the spans of the sentence (or of the facts) a stage carries. The words the engineer would read are a judge's to grade
(`live.judge`), as in every bank (ADR-0121).

Used by `api/tests/test_orchestrator_bank.py`, which holds every expectation to the API's own guards with no model, and by
`scripts/assistant-live.py`, which asks the real model. Nothing here calls a model."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BANK = ROOT / "tests" / "assistant-questions" / "orchestrator.json"
FEATURE = "orchestrator"
ROUTES = ("stages", "next")
# The kind of project a bank's page holds (the pages of tests/assistant-questions/harness.ts the orchestrator's questions are asked on).
KIND_OF_PAGE = {"wing": "wing", "wing-caps": "wing", "plate": "plate", "setup": "coupon", "ready": "coupon", "results": "coupon", "repair": "repair", "part": "part", "joint": "joint",
                "workspace": "part"}
# The pages whose request comes before its part is held (ADR-0206 amendment 9): the orchestrator is then offered the CAD agent too.
NO_PART_PAGES = frozenset({"workspace"})  # the start page: a statement in words, no file
REFERENCE_LINE = "Do this stage's part of the sentence"
REFERENCE_QUESTION = "What would you like done here?"


def bank() -> dict[str, Any]:
    return json.loads(BANK.read_text(encoding="utf-8"))


def questions(route: str | None = None) -> list[dict[str, Any]]:
    """The bank's questions, each with its id (`orchestrator#n`, as the other banks' are named) and the kind of project it is asked on."""
    out = []
    for n, question in enumerate(bank()["questions"], 1):
        if route is None or question["route"] == route:
            out.append({**question, "id": f"{FEATURE}#{n}", "feature": FEATURE, "project": KIND_OF_PAGE[question["page"]],
                        "part_held": question["page"] not in NO_PART_PAGES, "sized": bool(question.get("sized")),  # sized: ADR-0215
                        # the page holds a damage it worked, with its patch: the model is told that alone (ADR-0237 amendment 9)
                        "damaged": {"repaired": True} if question.get("damaged") else None})
    return out


def plain(text: str) -> str:
    return " ".join(str(text).lower().split())


def _within(span: str, texts: list[str]) -> bool:
    return any(plain(span) in plain(text) for text in texts)


def _readings(want: dict[str, Any]) -> list[dict[str, Any]]:
    """The expectation and every other reading the bank takes as right (`also`)."""
    return [{k: v for k, v in want.items() if k != "also"}, *want.get("also", [])]


def _one(want: dict[str, Any], got: dict[str, Any]) -> list[str]:
    if got["state"] != want["state"]:
        told = (f": the {got['opens']} page" if got.get("opens") else f": {got['reason']}" if got.get("reason")
                else f": “{got['question']}”" if got.get("question") else "")
        return [f"it is {got['state']}{told}, expected {want['state']}" + (f": the {want['page']} page" if want["state"] == "opens" else "")]
    if want["state"] == "opens":  # the sentence is a page's own work (ADR-0191 amendment 21): that page, and nothing else
        return [] if got.get("opens") == want["page"] else [f"it opens the {got.get('opens')} page, expected the {want['page']} page"]
    if want["state"] != "staged":
        return []
    listed, stages = want["list"], got["stages"]
    order = " then ".join("+".join(s["agents"]) for s in stages)
    if len(stages) != len(listed):
        return [f"{len(stages)} stages ({order}), expected {len(listed)}"]
    out = []
    for n, (wanted, stage) in enumerate(zip(listed, stages), 1):
        if sorted(stage["agents"]) != sorted(wanted["agents"]):
            out.append(f"stage {n} is {'+'.join(stage['agents'])}, expected {'+'.join(wanted['agents'])}")
        if bool(stage["from_result"]) != bool(wanted["from_result"]):
            out.append(f"stage {n} {'waits' if stage['from_result'] else 'does not wait'} on a result, expected the other")
        out += [f"stage {n} does not carry “{span}”" for span in wanted.get("carries", []) if not _within(span, stage["words"])]
        out += [f"stage {n} carries “{span}”, another stage's" for span in wanted.get("leaves", []) if _within(span, stage["words"])]
    return out


def stages_faults(want: dict[str, Any], got: dict[str, Any]) -> list[str]:
    """What is wrong with a list of stages against the bank's expectation (`live.stages`); none when any reading the bank takes holds.
    `got` is `{state, stages: [{agents, from_result, words}], question, reason, opens}`, as `orchestrator.make_stages` answers, with
    state `opens` when it names a page of its own. The bank expects that as `{"state": "opens", "page": ...}`."""
    found = [_one(reading, got) for reading in _readings(want)]
    return [] if any(not faults for faults in found) else found[0]


def next_faults(want: dict[str, Any], got: dict[str, Any]) -> list[str]:
    """What is wrong with the choice for a stage that waited on a result (`live.next`). `got` is `{action, words, because, reason}`:
    the words the stage carries once checked (the quotes chosen, then the stage's own words of the sentence)."""
    if got.get("reason"):
        return [f"the answer was refused: {got['reason']}"]
    if got["action"] != want["action"]:
        return [f"it chose to {got['action']}" + (f" because “{got['because']}”" if got.get("because") else "") + f", expected {want['action']}"]
    if want["action"] == "go":
        return [f"the stage does not carry “{span}”" for span in want.get("carries", []) if not _within(span, got["words"])]
    if want.get("because") and not (_within(want["because"], [got.get("because") or ""]) or _within(got.get("because") or "\0", [want["because"]])):
        return [f"its reason quotes “{got.get('because')}”, expected “{want['because']}”"]
    return []


def staged_as_got(staged: Any) -> dict[str, Any]:
    """`orchestrator.Staged` in the shape the grader reads: a sentence that opens a page of its own is `opens`, whatever state the
    request is kept in."""
    return {"state": "opens" if staged.opens else staged.state, "opens": staged.opens, "question": staged.question, "reason": staged.reason,
            "stages": [{"agents": s["agents"], "from_result": s["from_result"], "words": s["words"], "does": s["does"], "shown": s["shown"]}
                       for s in staged.stages]}


def next_as_got(chosen: Any, reason: str | None) -> dict[str, Any]:
    """`orchestrator.Next` (or none, with why) in the shape the grader reads."""
    if chosen is None or not chosen.ok:
        return {"action": None, "words": [], "because": None, "reason": reason or "; ".join(chosen.reasons if chosen else []) or "no answer"}
    return {"action": chosen.action, "words": chosen.words, "because": chosen.because, "reason": None}


def reference_list(want: dict[str, Any]) -> dict[str, Any]:
    """The plainest list of stages that meets an expectation, as a model would write it: each stage carrying exactly the spans the bank
    names. The free check passes it through the API's guards, so a bank can never expect a list the guards would refuse."""
    if want["state"] == "question":
        return {"stages": [], "question": REFERENCE_QUESTION}
    if want["state"] == "opens":
        return {"stages": [], "question": None, "opens": want["page"]}
    return {"question": None, "stages": [{"agents": s["agents"], "does": REFERENCE_LINE, "words": list(s.get("carries", [])),
                                          "from_result": s["from_result"]} for s in want["list"]]}


def given_stages(question: dict[str, Any], check_stages: Any) -> list[dict[str, Any]]:
    """The stages a `next` question starts from: the list it gives, kept by the API's own check, with every stage before the last
    ended and holding the facts the bank gives it."""
    given = question["given"]
    checked = check_stages({"stages": given["list"], "question": None}, question["ask"], question["project"], question.get("part_held", True), question.get("sized", False))
    if not checked.ok:
        raise ValueError(f"{question['id']}: the list it starts from is refused: {'; '.join(checked.reasons)}")
    if len(given["facts"]) != len(checked.stages) - 1:
        raise ValueError(f"{question['id']}: facts for every stage but the last")
    for stage, facts in zip(checked.stages, given["facts"]):
        stage.update(state="done", facts=facts)
    return checked.stages


def shown_stages(got: dict[str, Any]) -> str:
    """One line of what was chosen, for the report and the judge."""
    if got["state"] == "opens":
        return f"opens the {got['opens']} page"
    if got["state"] != "staged":
        return f"{got['state']}: {got.get('question') or got.get('reason') or ''}".strip()
    return " | ".join(f"{n}. {' + '.join(s.get('shown') or s['agents'])}{' (waits on the result)' if s['from_result'] else ''}: {s.get('does', '')} "
                      f"[{'; '.join(s['words'])}]" for n, s in enumerate(got["stages"], 1))
