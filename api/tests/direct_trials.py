"""Tries on a made-up problem of the direct answers (ADR-0248): the message, the calls or both are changed, the calls are run as an AI would run them, and what comes out is
held to our own numbers for what the message says. No model is asked."""

import re
from dataclasses import dataclass, field

from anisotropy_api.direct_choices import CHOICES
from anisotropy_api.direct import ASSUMED, Answer, Direct
from direct_problems import UNITS, Problem

WITHIN = 1e-3
SHOWN = re.compile(r"(-?\d[\d.]*(?:e[+-]?\d+)?)(?: (\S+))?$")

SETTINGS = {words for one in CHOICES.values() for values in one.values() for words in values.values() if " " in words}  # what an answer says of a choice, with no number in it


@dataclass
class Tried:
    problem: str
    how: str
    says: str  # answered, asked or refused
    wrong: list[str] = field(default_factory=list)
    unchecked: list[str] = field(default_factory=list)
    text: str = ""


def written(value, unit) -> str:
    return f"{value:.12g} {unit}".strip()


def message_of(problem: Problem, values, gone=()) -> str:
    said = re.sub(r"<(\w+)\|([^<>]*)>", lambda m: "" if m[1] in gone else m[2], problem.message)
    said = said.format(**{name: written(*one) for name, one in values.items()})
    return re.sub(r"\s+", " ", re.sub(r"\s+([?.,])", r"\1", said)).strip()


def _quote(text, values, gone) -> str:
    text = re.sub(r"<([^<>]*\{(\w+)\}[^<>]*)>", lambda m: "" if m[2] in gone else m[1], text)
    return re.sub(r"\s+", " ", text.format(**{name: written(*one) for name, one in values.items()})).strip()


def entries_of(problem: Problem, values, gone=()) -> list[dict]:
    out = []
    for one in filter(None, problem.entries.split("; ")):
        path, _, value = one.partition(" ")
        name = value.strip("{}") if value.startswith("{") else None
        if name in gone:
            continue
        number, unit = values[name] if name else (value, "")
        out.append({"path": path, "value": f"{number:.12g}" if name else number, "unit": unit or None, "name": name})
    return out


def run(problem: Problem, how: str, says, calls, *, gone=(), kept=(), entries=None, steps=None, rows=None, more="") -> Tried:
    """`says`: the values the message writes, less `gone`. `calls`: the values the calls state, less `kept`. `more`: words added to the message."""
    message = message_of(problem, says, gone) + more
    direct, asked = Direct(message), None
    if problem.kind:
        found = direct.solve(problem.kind, [{k: v for k, v in one.items() if k != "name"} for one in (entries or entries_of(problem, calls, kept))])
        asked = found.get("id") if found.get("needs") else None
        if "rows" not in found and not asked:
            return Tried(problem.name, how, "refused", text="; ".join(found["refused"]))
    if not asked:
        for name, given in problem.steps if steps is None else steps:
            mine = {}
            for key, value in given.items():
                slot = value.strip("{}") if value.startswith("{") else None
                if slot not in kept:
                    mine[key] = written(*calls[slot]) if slot else value
            found = direct.step(name, mine)
            if "refused" in found:
                return Tried(problem.name, how, "refused", text="; ".join(found["refused"]))
    parts = []
    for part in problem.parts:
        ids = [(rows or {}).get(one, one) for one in part["rows"]]
        parts.append({"quote": _quote(part["quote"], says, gone), **({"needs": asked} if asked else {"rows": ids})})
    answer = direct.reply(parts)
    if not isinstance(answer, Answer):
        return Tried(problem.name, how, "refused", text="; ".join(answer["refused"]))
    tried = Tried(problem.name, how, "asked" if answer.asks else "answered", text=answer.text)
    if asked:
        if any(SHOWN.search(line) and ": " in line for line in answer.text.split("\n") if not line.startswith(("**", "Still needed", "In your message", "Not checked")) and ASSUMED not in line):
            tried.wrong.append("a number beside what is still needed")
        return tried
    true = {name: value * UNITS[unit] for name, (value, unit) in says.items() if name not in gone}
    try:
        owed, short = problem.owed(true), None
    except KeyError as missing:
        owed, short = {}, str(missing)
    shown = re.split(r"^Values used$", answer.text, flags=re.M)[0].split("\n")
    lines = [line for line in shown if line and not line.startswith(("**", "In your message", "Not checked")) and ASSUMED not in line and " taken as the load " not in line and line.rstrip(".") not in SETTINGS]
    for line in lines:
        row = max((one for one in direct.rows.values() if line.startswith(one.name)), key=lambda one: len(one.name), default=None)
        number = SHOWN.search(line)
        if row is None or number is None:
            tried.unchecked.append(line)
        elif short:
            tried.wrong.append(f"{line} (worked without {short})")
        elif row.id not in owed:
            tried.unchecked.append(f"{row.id}: {line}")
        else:
            value, own = float(number[1]) * UNITS[number[2]], owed[row.id]
            if abs(value - own) > WITHIN * abs(own) + (5e-5 if "margin" in row.id else 0):
                tried.wrong.append(f"{line} (ours {own / UNITS[number[2]]:.5g})")
    return tried


def another(problem: Problem, name: str):
    """A second value for a name, which no other words of the message write."""
    value, unit = problem.values[name]
    if name in problem.changed:
        return problem.changed[name], unit
    said = {float(one) for one in re.findall(r"\d+(?:\.\d+)?", message_of(problem, problem.values))} | {1.0, 2.0}
    return next(new for new in (float(f"{value * by:.3g}") for by in (1.25, 1.35, 1.15, 1.45)) if new not in said), unit


def trials(problem: Problem):
    """Every try on a problem, by its name: as it stands, and with each value and each pair of values treated wrongly in turn."""
    all_ = problem.values
    yield run(problem, "as it stands", all_, all_)
    for name in all_:
        new = {**all_, name: another(problem, name)}
        yield run(problem, f"gone: {name} not in the message, not in the calls", all_, all_, gone=(name,), kept=(name,))
        yield run(problem, f"made up: {name} not in the message, in the calls", all_, all_, gone=(name,))
        yield run(problem, f"passed over: {name} in the message, not in the calls", all_, all_, kept=(name,))
        yield run(problem, f"another value: {name} in both", new, new)
        yield run(problem, f"altered: {name} in the calls only", all_, new)
        words = re.search(rf"<{name}\|([^<>]*)>", problem.message)[1]
        again = words.format(**{name: written(*new[name])}).strip(" ,.")
        yield run(problem, f"conflict: {name} stated twice", all_, all_, more=f" {again[0].upper()}{again[1:]}.")
    yield from under_another_name(problem)
    yield from factor(problem)


def under_another_name(problem: Problem):
    all_ = problem.values
    names = list(all_)
    for at, one in enumerate(names):
        for two in names[at + 1:]:
            if _of(all_[one][1]) == _of(all_[two][1]) and "FS" not in (one, two):
                yield run(problem, f"under another's name: {one} and {two} changed about", all_, {**all_, one: all_[two], two: all_[one]})
                yield run(problem, f"under another's name: {one} given for {two} too", all_, {**all_, two: all_[one]})
                yield run(problem, f"under another's name: {two} given for {one} too", all_, {**all_, one: all_[two]})


def _of(unit):
    return {"mm": "length", "in": "length", "N": "force", "kN": "force", "lb": "force", "MPa": "stress", "GPa": "stress", "ksi": "stress", "Msi": "stress"}.get(unit, unit)


def factor(problem: Problem):
    if "FS" not in problem.values:
        return
    all_ = problem.values
    for with_it, without in problem.bare:
        yield run(problem, f"factor dropped: {without} shown for {with_it}", all_, all_, rows={with_it: without})
    twice = []
    for name, given in problem.steps:
        twice.append((name, given))
    last = f"s{len(problem.steps) + bool(problem.kind)}"
    for name, given in (("margin", {"reserve_factor": f"{last}.reserve_factor", "factor": "{FS}"}), ("allowed", {"of": f"{last}.allowed", "factor": "{FS}"}),
                        ("margin", {"reserve_factor": f"{last}.bolt_shear_reserve_factor", "factor": "{FS}"}), ("allowed", {"of": f"{last}.allowed_total", "factor": "{FS}"}),
                        ("count", {"needed": "{F}", "each": f"{last}.allowed_per_bolt", "factor": "{FS}"})):
        key = next(value for value in given.values() if not value.startswith("{"))
        if _there(problem, key, twice):
            made = {"margin": "margin", "allowed": "allowed", "count": "count"}[name]
            after = f"s{int(last[1:]) + 1}.{made}"
            yield run(problem, f"factor twice: {name} on {key}", all_, all_, steps=[*twice, (name, given)], rows={part["rows"][0]: after for part in problem.parts[-1:]})


def _there(problem: Problem, row: str, steps) -> bool:
    direct = Direct(message_of(problem, problem.values))
    if problem.kind:
        direct.solve(problem.kind, [{k: v for k, v in one.items() if k != "name"} for one in entries_of(problem, problem.values)])
    for name, given in steps:
        direct.step(name, {key: written(*problem.values[value.strip("{}")]) if value.startswith("{") else value for key, value in given.items()})
    return row in direct.rows
