"""Agents as files (ADR-0185): each agent the API asks a model through is a folder `api/specialists/<name>/`, read by this one harness.

`specialist.md` opens with a front matter of fixed keys and then holds the agent's instructions, the words the model is given:

    ---
    name: wing                       the folder's name
    shown_as: Wing                   the agent's name in words (no page shows it yet)
    does: Plans a sentence on the wing page as ply changes, its two analyses and answers
    door: wing_planner               who shows its tools today: a door of the one tool list (`tool_list.DOORS`)
    kinds: [wing]                    the kinds of project it plans for (`tool_list.PROJECT_KINDS`)
    model: site                      the model the deployment names (ANISOTROPY_ASSISTANT_MODEL): the only value the API honours today
    effort: low                      `assistant.EFFORT`, the effort of every call: the only value the API honours today
    tools: [add_plies, remove_plies, analyze, check, answer]   its tools, in the order the model is shown them
    skills: []                       files of skills/ it reads (none yet)
    rules: [plan-steps, voice, decides]   shared instructions from api/specialists/rules/, given after its own, in this order
    ---
    You read an engineer's sentence in a composite wing workspace ...

The instructions are written over lines for reading. The model is given them as one line: every line break, and the blank line between
two paragraphs, is read as one space, and the agent's text and then each rule in `rules` are joined by one space. So the words a model
is given are the planner's instructions as they were in `assistant.py` before the move, character for character (held by
`api/tests/test_specialists.py` against `tests/fixtures/specialists/before-the-move.json`).

A file may narrow, never loosen: every tool it lists must be one the one tool list offers through its door on one of its kinds (an
unknown tool, or a tool of another door, is refused), and the guards stay in code. Each agent's questions are chosen from the question
banks by its `bank.json`. `version` is the digest of every file its instructions are made from, so a record can name the exact words.

Nothing here imports the tool list until `tools_offered` is asked: `assistant.py` reads the shared rules from here, and the tool list's
groups import modules that import `assistant.py`.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2] / "specialists"  # api/specialists, beside src/ (the image copies api/ whole, Dockerfile)
RULES = ROOT / "rules"
FILE = "specialist.md"
BANK = "bank.json"
KEYS = ("name", "shown_as", "does", "door", "kinds", "model", "effort", "tools", "skills", "rules")
LISTS = frozenset({"kinds", "tools", "skills", "rules"})
MODELS = ("site",)  # the deployment's model, as every call today (ADR-0052); naming one per agent is a later, proved change
EFFORTS = ("low",)  # `assistant.EFFORT`, held equal by the tests
_NAME = re.compile(r"^[a-z][a-z0-9-]*$")
_WORD = re.compile(r"^[a-z][a-z0-9_-]*$")
_KEY_LINE = re.compile(r"^([a-z_]+): ?(.*)$")


class SpecialistFileError(ValueError):
    """A file the harness refuses, naming the file and what is wrong (ADR-0003: nothing is guessed)."""


@dataclass(frozen=True)
class Specialist:
    name: str
    shown_as: str
    does: str
    door: str
    kinds: tuple[str, ...]
    model: str
    effort: str
    tools: tuple[str, ...]
    skills: tuple[str, ...]
    rules: tuple[str, ...]
    own: str  # its own instructions, as one line
    version: str

    @property
    def instructions(self) -> str:
        """The words the model is given: its own, then each shared rule, joined by one space."""
        return " ".join([self.own, *(rule(name) for name in self.rules)])

    def tools_offered(self, kind: str | None = None) -> tuple[str, ...]:
        """Its tools in its order, those that fit `kind` when one is given. A tool the one tool list does not offer through its door on
        any of its kinds is refused: a file narrows the list, never adds to it."""
        from . import tool_list

        offered = {t.name: t for k in self.kinds for t in tool_list.offered(self.door, k)}  # type: ignore[arg-type]
        unknown = [name for name in self.tools if name not in offered]
        if unknown:
            raise SpecialistFileError(f"{self.name}/{FILE} lists {', '.join(unknown)}, which the one tool list does not offer through "
                                      f"{self.door} on {', '.join(self.kinds)}")
        if kind is not None and kind not in self.kinds:
            raise SpecialistFileError(f"{self.name} plans for {', '.join(self.kinds)}, not for a {kind}")
        return tuple(name for name in self.tools if kind is None or kind in offered[name].fits)

    def listed(self) -> dict[str, Any]:
        return {"name": self.name, "shown_as": self.shown_as, "does": self.does, "door": self.door, "kinds": list(self.kinds),
                "model": self.model, "effort": self.effort, "tools": list(self.tools), "skills": list(self.skills),
                "rules": list(self.rules), "version": self.version}


def _one_line(text: str, where: str) -> str:
    """The text as the model reads it: its lines joined by one space, blank lines between paragraphs too. A line may not begin or end
    with a space or hold a tab or two spaces in a row, so the joined text has exactly the spaces the file shows."""
    lines = text.split("\n")
    for n, line in enumerate(lines, 1):
        if line != line.strip() or "\t" in line or "  " in line or "\r" in line:
            raise SpecialistFileError(f"{where}, line {n} of its text: a space at an end, a tab, two spaces or a carriage return")
    joined = " ".join(line for line in lines if line)
    if not joined:
        raise SpecialistFileError(f"{where} has no text")
    return joined


def _front(text: str, where: str) -> tuple[dict[str, Any], str]:
    lines = text.split("\n")
    if not lines or lines[0] != "---":
        raise SpecialistFileError(f"{where} does not open with a front matter (a line ---)")
    try:
        end = lines.index("---", 1)
    except ValueError:
        raise SpecialistFileError(f"{where}: its front matter has no closing line ---") from None
    found: dict[str, Any] = {}
    for line in lines[1:end]:
        match = _KEY_LINE.match(line)
        if match is None:
            raise SpecialistFileError(f"{where}: {line!r} is not a line `key: value` of the front matter")
        key, value = match.group(1), match.group(2).strip()
        if key not in KEYS:
            raise SpecialistFileError(f"{where}: {key} is not a key of an agent's file; the keys are {', '.join(KEYS)}")
        if key in found:
            raise SpecialistFileError(f"{where}: {key} is given twice")
        if key in LISTS:
            if not (value.startswith("[") and value.endswith("]")):
                raise SpecialistFileError(f"{where}: {key} is a list, written [a, b]")
            items = [item.strip() for item in value[1:-1].split(",")] if value[1:-1].strip() else []
            bad = [item for item in items if not _WORD.match(item)]
            if bad:
                raise SpecialistFileError(f"{where}: {key} holds {', '.join(map(repr, bad))}, not a name")
            if len(set(items)) != len(items):
                raise SpecialistFileError(f"{where}: {key} names one item twice")
            found[key] = tuple(items)
        else:
            if not value:
                raise SpecialistFileError(f"{where}: {key} is empty")
            found[key] = value
    missing = [key for key in KEYS if key not in found]
    if missing:
        raise SpecialistFileError(f"{where}: its front matter lacks {', '.join(missing)}")
    return found, "\n".join(lines[end + 1:]).strip("\n")


@cache
def rule(name: str) -> str:
    """A shared rule's words as one line (`api/specialists/rules/<name>.md`, plain text with no front matter)."""
    path = RULES / f"{name}.md"
    if not _WORD.match(name) or not path.is_file():
        raise SpecialistFileError(f"no shared rule {name!r} in api/specialists/rules/")
    return _one_line(path.read_text(encoding="utf-8").strip("\n"), f"rules/{name}.md")


def _version(spec_bytes: bytes, folder: Path, rules: tuple[str, ...], skills: tuple[str, ...]) -> str:
    """The digest of every file the agent's words are made from: its own file, then each rule and skill it names, in order."""
    digest = hashlib.sha256()
    parts = [(FILE, spec_bytes), *((f"rules/{r}.md", (RULES / f"{r}.md").read_bytes()) for r in rules),
             *((f"skills/{s}.md", (folder / "skills" / f"{s}.md").read_bytes()) for s in skills)]
    for name, data in parts:
        digest.update(name.encode("utf-8") + b"\0" + str(len(data)).encode("ascii") + b"\0" + data)
    return digest.hexdigest()[:12]


@cache
def load(name: str) -> Specialist:
    """The agent of that folder, its file read and checked: the keys, the model and the effort the API honours, its rules and skills
    present. Its tools are checked against the one tool list by `tools_offered`."""
    folder = ROOT / name
    where = f"api/specialists/{name}/{FILE}"
    if not _NAME.match(name) or not (folder / FILE).is_file():
        raise SpecialistFileError(f"no agent {name!r}: {where} does not exist")
    data = (folder / FILE).read_bytes()
    found, body = _front(data.decode("utf-8"), where)
    if found["name"] != name:
        raise SpecialistFileError(f"{where}: its name is {found['name']!r}, not its folder's")
    if found["model"] not in MODELS:
        raise SpecialistFileError(f"{where}: model {found['model']!r}; the API asks every agent on the deployment's model (model: site)")
    if found["effort"] not in EFFORTS:
        raise SpecialistFileError(f"{where}: effort {found['effort']!r}; the API asks every agent at effort {', '.join(EFFORTS)}")
    if not found["kinds"] or not found["tools"]:
        raise SpecialistFileError(f"{where}: an agent plans for one kind of project at least and has one tool at least")
    for r in found["rules"]:
        rule(r)
    for s in found["skills"]:
        if not (folder / "skills" / f"{s}.md").is_file():
            raise SpecialistFileError(f"{where} names the skill {s}, and skills/{s}.md is not there")
    return Specialist(name=name, shown_as=found["shown_as"], does=found["does"], door=found["door"], kinds=found["kinds"],
                      model=found["model"], effort=found["effort"], tools=found["tools"], skills=found["skills"], rules=found["rules"],
                      own=_one_line(body, where), version=_version(data, folder, found["rules"], found["skills"]))


def names() -> tuple[str, ...]:
    """Every agent, by folder name in order: a folder of api/specialists that holds a specialist.md."""
    return tuple(sorted(p.name for p in ROOT.iterdir() if (p / FILE).is_file()))


def every() -> tuple[Specialist, ...]:
    return tuple(load(name) for name in names())


def bank(name: str) -> dict[str, Any]:
    """The agent's `bank.json`: which questions of the banks (tests/assistant-questions/) are its own, by bank, route and page."""
    path = ROOT / name / BANK
    if not path.is_file():
        raise SpecialistFileError(f"api/specialists/{name}/{BANK} does not exist")
    return json.loads(path.read_text(encoding="utf-8"))
