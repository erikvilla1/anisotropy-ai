"""The bank of the reading of a whole repair message (`tests/assistant-questions/repair-reading.json`, ADR-0254), graded by code. A question is a
message as an engineer might write it; what is wanted (`live.repair`) is the kind of repair, each value in SI, the plies, the questions in their
order with how many cases each has, what is still to be settled and what is not used. A value the reading holds that the message does not give, or
one it gives with another size, is a miss, and so is a question to the engineer the bank does not want. `scripts/assistant-live.py --features
repair-reading` asks the real model."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BANK = ROOT / "tests" / "assistant-questions" / "repair-reading.json"
FEATURE = "repair-reading"
ROUTE = "read"
WITHIN = 0.002  # of the value: a message's own digits, converted


def bank(path: Path = BANK) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def questions(path: Path = BANK) -> list[dict[str, Any]]:
    return [{"page": "repair", "route": ROUTE, **question, "id": f"{FEATURE}#{n}", "feature": FEATURE} for n, question in enumerate(bank(path)["questions"], 1)]


def as_got(planned: Any) -> dict[str, Any]:
    """What `repair_reader.make_reading` answered, with what its confirmed card would answer, as it is graded and shown."""
    from anisotropy_api import repair_reader

    change = planned.steps[0]["change"] if planned.steps else None
    reading = change and change["reading"]
    return {"state": planned.state, "reason": planned.reason, "writer": planned.writer, "reading": reading, "raw": change and change["raw"],
            "settle": repair_reader.to_settle(reading) if reading else [], "worked": repair_reader.worked(reading) if reading else None}


def _near(want: float, got: Any) -> bool:
    return got is not None and abs(float(got) - want) <= WITHIN * max(abs(want), 1e-12)


def graded(want: dict[str, Any], got: dict[str, Any] | None) -> dict[str, list[str]]:
    """Each thing the bank wants, with why it is a miss; empty when it is right. Every value counts by itself."""
    values = want.get("values", {})
    names = [name for name in want if name != "values"] + [f"value {key}" for key in values]
    if got is None or got["reading"] is None:
        return {name: [f"no reading: {(got or {}).get('reason') or 'the model gave no answer'}"] for name in names}
    setup, out = got["reading"]["setup"], {name: [] for name in names}
    said = setup["said"]
    if "kind" in want and said["kind"] != want["kind"]:
        out["kind"].append(f"it is {said['kind']}, not {want['kind']}")
    for key, size in values.items():  # a value the form has two right places for is wanted under "a|b", in either and not in both
        had = next((said["values"][name] for name in key.split("|") if name in said["values"]), None)
        wanted = size if isinstance(size, list) else [size]
        if had is None or len(had) != len(wanted) or not all(_near(w, h) for w, h in zip(wanted, had, strict=True)):
            out[f"value {key}"].append(f"{key} is {had}, not {size}")
    extra = sorted(set(said["values"]) - {next((name for name in key.split("|") if name in said["values"]), key) for key in values})
    may, more = want.get("may", {}), []  # values a right reading may hold or leave out, each with its size, so that a wrong one still counts
    for key in extra:
        held = said["values"][key]
        if key not in may:
            more.append(f"{key} is read as {held}, and the bank has no such value")
        elif len(held) != 1 or not _near(may[key], held[0]):
            more.append(f"{key} is {held}, not {may[key]}")
    if more:
        out["nothing else read"] = more
    for of, plies in want.get("layups", {}).items():
        had = "/".join(f"{angle:g}" for angle in next((said["layups"][name] for name in of.split("|") if name in said["layups"]), []))
        if had != plies:
            out["layups"].append(f"{of} is {had or None}, not {plies}")
    for key in ("sense", "through", "across"):
        if key in want and said[key] != want[key]:
            out[key].append(f"it is {said[key]}, not {want[key]}")
    if "asks" in want:  # "margin x2" is asked in two cases, "margin x?" in any number of them
        had = [(one["what"], len(one["cases"])) for one in setup["asks"]]
        right = len(had) == len(want["asks"]) and all(what in one.partition(" x")[0].split("|") and one.partition(" x")[2] in ("?", str(count) if count else "") for (what, count), one in zip(had, want["asks"], strict=True))
        if not right:
            out["asks"].append(f"asked are {had}, not {want['asks']}")
    if "settle" in want:  # each a word or two of what is asked, "a|b" where either will do; nothing else may be asked
        left = list(got["settle"])
        for wanted in want["settle"]:
            found = next((line for line in left if any(word.lower() in line.lower() for word in wanted.split("|"))), None)
            if found is None:
                out["settle"].append(f"nothing asks for {wanted}: {got['settle']}")
            else:
                left.remove(found)
        out["settle"] += [f"it asks what it need not: {line}" for line in left]
    if "not_used" in want:
        had = " ; ".join(setup["not_used"])
        out["not_used"] += [f"{words} is not among what is not used: {had}" for words in want["not_used"] if words not in had]
        if len(setup["not_used"]) > len(want["not_used"]):
            out["not_used"].append(f"more is said not to be used: {had}")
    return out


def faults(want: dict[str, Any], got: dict[str, Any] | None) -> list[str]:
    if not want:  # not a repair of this form: said so, and nothing read
        return [] if got is not None and got["state"] == "refused" else ["it is read as a repair of this form, and it is none"]
    return [f"{name}: {why}" for name, reasons in graded(want, got).items() for why in reasons]


def shown(got: dict[str, Any] | None) -> str:
    """The reading and its answers in a few lines, as a person grades them."""
    if got is None or got["reading"] is None:
        return f"no reading: {(got or {}).get('reason') or 'no answer'}"
    out = []
    for field in got["reading"]["fields"].values():
        if field["lines"] or field["flags"]:
            said = " | ".join([line["text"] for line in field["lines"]] + [f"[{flag['code']}] {flag['words']}" for flag in field["flags"]])
            out.append(f"{field['shown_as']} ({field['state']}): {said}")
    out += [f"Not used: {words}" for words in got["reading"]["setup"]["not_used"]]
    worked = got["worked"] or {}
    out += [f"To settle: {words}" for words in got["settle"]] + [f"Answer {one['n']}: {one['words']}" for one in worked.get("answers", [])]
    out += [f"Said beside the answers: {words}" for words in [worked.get("caution"), *worked.get("limits", [])] if words]
    return "\n".join(out + ([f"Not worked: {worked['problem']}"] if worked.get("problem") else []))


def score(rows: list[tuple[dict[str, Any], dict[str, Any] | None]]) -> str:
    """The share of values read right and of messages with no miss, as the run's report gives them."""
    values: list[bool] = []
    whole = 0
    for question, got in rows:
        found = graded(question["live"]["repair"], got)
        whole += not faults(question["live"]["repair"], got)
        values += [not reasons for name, reasons in found.items() if name.startswith("value ") or name == "nothing else read"]
    if not rows:
        return "No message graded."
    share = f" ({Decimal(100 * sum(values)) / len(values):.1f} %)" if values else ""
    return f"Values read right: {sum(values)} of {len(values)}{share}; messages with no miss: {whole} of {len(rows)}."
