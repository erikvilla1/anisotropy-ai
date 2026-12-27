"""Agents as files (ADR-0185): the planners the API asks a model through, and the agents they are made of, as folders of
`api/specialists/`, read by this one harness.

There are two kinds of folder, each with a `specialist.md` that opens with a front matter of fixed keys:

- A planner, `api/specialists/planners/<name>/` (today's five: `coupon-plate`, `wing`, `repair`, `part`, `first-draft`), is what one
  call to the model is: the frame of the
  instructions (what the model is given, the order of a plan's steps, the cases, the question back), the door of the one tool list it
  shows tools through and the kinds of project it plans for, its tools in the order the model is shown them, the agents it is made of
  and the shared rules it ends with. Its `bank.json` chooses its questions from the banks.

      ---
      name: part
      shown_as: Part
      does: Plans a sentence about a part read from a STEP file ...
      door: part_planner               a door of the one tool list (`tool_list.DOORS`)
      kinds: [part]                    the kinds of project it plans for (`tool_list.PROJECT_KINDS`)
      model: site                      the model the deployment names (ANISOTROPY_ASSISTANT_MODEL): the only value honoured today
      effort: low                      `assistant.EFFORT`, the effort of every call: the only value honoured today
      agents: [fea]                    the agents (by work) whose tools and words it takes, ADR-0185 step 2b
      tools: [material, layup, hold, ...]   its tools, in the order the model is shown them
      skills: []                       files of skills/ it reads (none yet)
      rules: [plan-steps, voice, decides]   shared instructions from api/specialists/rules/, after its own, in this order
      ---
      You read an engineer's sentence about a composite part ...
      {{fea}}                          a line that is only an agent's name in braces: that agent's words for this planner
      ...

- An agent by work, `api/specialists/<name>/` (`fea`, `layup`, `cad`, `repair`, `composite`; `optimization` read-only; `report`, which
  reads only and is asked in a call of its own), owns tools of the one tool list by id, across doors, and holds its words for each
  planner it is part of, under a line `## <planner>`, and for a call of its own (`AGENT_CALLS`) under a line `## <call>`:

      ---
      name: fea
      shown_as: FEA
      does: Sets supports, loads, the criterion and the point read, solves and reads results
      model: site
      effort: low
      tools: [coupon_plate.hold, part.hold, wing.check, ...]
      skills: []
      ---
      ## part
      Give a support's kind, ...

The words are written over lines for reading. The model is given them as one line: a planner's lines, with each `{{agent}}` line
replaced by that agent's words for it, are joined by one space (the blank line between paragraphs too), and then each rule in `rules`.
So what a model is given is the planner's instructions as they were in `assistant.py` before the move, character for character
(`api/tests/test_specialists.py` against `tests/fixtures/specialists/words.json`); moving words from a planner to an agent changes none.

A file may narrow, never loosen. A planner's tool must be one the one tool list offers through its door on one of its kinds; an
agent's tool must be an id of the list; a tool a planner shows is owned by at most one of its agents, and one no agent owns yet is the
planner's own until it is regrouped. The guards stay in code. `version` is the digest of every file the words are made from (the
planner's, each agent's it is made of with the agent's skills, each rule and skill), so a record can name the exact words; an agent has
a version of its own, the digest of its file and its skills, and a plan's row keeps the planner, its version and each agent's
(`Specialist.record`, ADR-0185 amendment 4).

Nothing here imports the tool list until tools are checked: `assistant.py` reads the shared rules from here, and the tool list's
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
PLANNERS = ROOT / "planners"
ORCHESTRATOR = "orchestrator"  # the folder of the one that chooses who works next (ADR-0191)
NOT_AGENTS = ("planners", "rules", ORCHESTRATOR)  # the folders of api/specialists that hold no agent
FILE = "specialist.md"
BANK = "bank.json"
PLANNER_KEYS = ("name", "shown_as", "does", "door", "kinds", "model", "effort", "agents", "tools", "skills", "rules")
AGENT_KEYS = ("name", "shown_as", "does", "model", "effort", "tools", "skills")
ORCHESTRATOR_KEYS = ("name", "shown_as", "does", "model", "effort", "rules")
ORCHESTRATOR_CALLS = ("stages", "next")  # its two calls, each with words of its own under a line `## <call>`
# An agent that is asked in a call of its own, not as part of a planner's, holds that call's words under a line `## <call>` (ADR-0192):
# the Report agent writes a report in one call, `write`; the Verification agent reads a sentence into targets in one, `target` (ADR-0221);
# the Optimization agent reads a sentence into a study of one named size of a part in one, `study` (ADR-0224 amendment 1); the Reader
# reads a plate problem stated in words into fields in one, `statement`, and has no tool: it changes nothing (ADR-0232). The Direct
# answers agent answers a simple question in a call of several turns, `answer`, with tools of its own that are no planner's (ADR-0248).
AGENT_CALLS: dict[str, tuple[str, ...]] = {"direct": ("answer",), "optimization": ("study",), "reader": ("statement",), "report": ("write",), "verification": ("target",)}
SKILL_KEYS = ("name", "loads_when", "on")  # a skill's front matter (ADR-0186 amendment 2)
LISTS = frozenset({"kinds", "agents", "tools", "skills", "rules", "on"})
MODELS = ("site",)  # the deployment's model, as every call today (ADR-0052); naming one per agent is a later, proved change
EFFORTS = ("low",)  # `assistant.EFFORT`, held equal by the tests
OWN_EFFORT = {"direct": "medium"}  # an agent whose call works over several turns with tools, and asks at an effort of its own (`direct_loop.py`, ADR-0248)
_NAME = re.compile(r"^[a-z][a-z0-9-]*$")
_WORD = re.compile(r"^[a-z][a-z0-9_.-]*$")
_KEY_LINE = re.compile(r"^([a-z_]+): ?(.*)$")
_PLACE = re.compile(r"^\{\{([a-z][a-z0-9-]*)\}\}$")  # a line that is an agent's words in a planner
_SECTION = re.compile(r"^## ([a-z][a-z0-9-]*)$")  # a line that opens an agent's words for one planner


class SpecialistFileError(ValueError):
    """A file the harness refuses, naming the file and what is wrong (ADR-0003: nothing is guessed)."""


@dataclass(frozen=True)
class Agent:
    """An agent by work: the tools of the one list it owns, by id, and its words for each planner it is part of."""

    name: str
    shown_as: str
    does: str
    model: str
    effort: str
    tools: tuple[str, ...]
    skills: tuple[str, ...]
    words: dict[str, str]  # planner -> its words there, as one line
    data: bytes
    parts: tuple[tuple[str, bytes], ...]  # its file and its skills, the files its words are made from
    version: str  # their digest

    def check_tools(self) -> None:
        """Every tool it owns is an id of the one tool list."""
        from . import tool_list

        unknown = [t for t in self.tools if t not in tool_list.by_id()]
        if unknown:
            raise SpecialistFileError(f"{self.name}/{FILE} owns {', '.join(unknown)}, which the one tool list does not hold")

    def listed(self) -> dict[str, Any]:
        return {"name": self.name, "shown_as": self.shown_as, "does": self.does, "model": self.model, "effort": self.effort,
                "tools": list(self.tools), "skills": list(self.skills), "planners": sorted(self.words), "version": self.version}


@dataclass(frozen=True)
class Specialist:
    """A planner: one call to the model, made of its frame and the agents it names."""

    name: str
    shown_as: str
    does: str
    door: str
    kinds: tuple[str, ...]
    model: str
    effort: str
    agents: tuple[str, ...]
    tools: tuple[str, ...]
    skills: tuple[str, ...]
    rules: tuple[str, ...]
    own: str  # its words with each agent's words in its place, as one line
    version: str

    @property
    def instructions(self) -> str:
        """The words the model is given: its own (its agents' in place), then each shared rule, joined by one space."""
        return " ".join([self.own, *(rule(name) for name in self.rules)])

    def _offered(self) -> dict[str, Any]:
        from . import tool_list

        return {t.name: t for k in self.kinds for t in tool_list.offered(self.door, k)}  # type: ignore[arg-type]

    def tools_offered(self, kind: str | None = None) -> tuple[str, ...]:
        """Its tools in its order, those that fit `kind` when one is given. A tool the one tool list does not offer through its door on
        any of its kinds is refused: a file narrows the list, never adds to it. Its agents' tools are checked as well (`owners`)."""
        offered = self._offered()
        unknown = [name for name in self.tools if name not in offered]
        if unknown:
            raise SpecialistFileError(f"{self.name}/{FILE} lists {', '.join(unknown)}, which the one tool list does not offer through "
                                      f"{self.door} on {', '.join(self.kinds)}")
        if kind is not None and kind not in self.kinds:
            raise SpecialistFileError(f"{self.name} plans for {', '.join(self.kinds)}, not for a {kind}")
        self.owners()
        return tuple(name for name in self.tools if kind is None or kind in offered[name].fits)

    def owners(self) -> dict[str, str | None]:
        """Each of its tools by name, with the agent that owns it, or None while it is the planner's own. An agent's tool that this
        planner's door does not show is not offered here; a tool two of its agents own is refused."""
        offered = self._offered()
        found: dict[str, str | None] = {name: None for name in self.tools}
        for name in self.agents:
            spec = agent(name)
            spec.check_tools()
            for name_here, tool in offered.items():
                if tool.id in spec.tools and name_here in found:
                    if found[name_here] is not None:
                        raise SpecialistFileError(f"{self.name}: {name_here} is owned by {found[name_here]} and by {name}")
                    found[name_here] = name
        return found

    def record(self) -> dict[str, Any]:
        """What a plan's row keeps of the words its model was given (ADR-0185 amendment 4): this planner, its version, and each agent
        it is made of with that agent's version."""
        return {"planner": self.name, "planner_version": self.version, "agents": {a: agent(a).version for a in self.agents}}

    def listed(self) -> dict[str, Any]:
        return {"name": self.name, "shown_as": self.shown_as, "does": self.does, "door": self.door, "kinds": list(self.kinds),
                "model": self.model, "effort": self.effort, "agents": list(self.agents), "tools": list(self.tools),
                "skills": list(self.skills), "rules": list(self.rules), "version": self.version}


def _check_lines(lines: list[str], where: str) -> None:
    """A line may not begin or end with a space or hold a tab or two spaces in a row, so the joined text has exactly the spaces the
    file shows."""
    for n, line in enumerate(lines, 1):
        if line != line.strip() or "\t" in line or "  " in line or "\r" in line:
            raise SpecialistFileError(f"{where}, line {n} of its text: a space at an end, a tab, two spaces or a carriage return")


def _one_line(text: str, where: str) -> str:
    """The text as the model reads it: its lines joined by one space, blank lines between paragraphs too."""
    lines = text.split("\n")
    _check_lines(lines, where)
    joined = " ".join(line for line in lines if line)
    if not joined:
        raise SpecialistFileError(f"{where} has no text")
    return joined


def _front(text: str, where: str, keys: tuple[str, ...]) -> tuple[dict[str, Any], str]:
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
        if key not in keys:
            raise SpecialistFileError(f"{where}: {key} is not a key of this file; the keys are {', '.join(keys)}")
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
    missing = [key for key in keys if key not in found]
    if missing:
        raise SpecialistFileError(f"{where}: its front matter lacks {', '.join(missing)}")
    if "model" not in keys:  # a skill's file: it names no model
        return found, "\n".join(lines[end + 1:]).strip("\n")
    if found["model"] not in MODELS:
        raise SpecialistFileError(f"{where}: model {found['model']!r}; the API asks every agent on the deployment's model (model: site)")
    efforts = (OWN_EFFORT[found["name"]],) if found["name"] in OWN_EFFORT else EFFORTS
    if found["effort"] not in efforts:
        raise SpecialistFileError(f"{where}: effort {found['effort']!r}; the API asks it at effort {', '.join(efforts)}")
    return found, "\n".join(lines[end + 1:]).strip("\n")


@cache
def rule(name: str) -> str:
    """A shared rule's words as one line (`api/specialists/rules/<name>.md`, plain text with no front matter)."""
    path = RULES / f"{name}.md"
    if not _NAME.match(name) or not path.is_file():
        raise SpecialistFileError(f"no shared rule {name!r} in api/specialists/rules/")
    return _one_line(path.read_text(encoding="utf-8").strip("\n"), f"rules/{name}.md")


def _skills_present(folder: Path, skills: tuple[str, ...], where: str) -> None:
    for s in skills:
        if not (folder / "skills" / f"{s}.md").is_file():
            raise SpecialistFileError(f"{where} names the skill {s}, and skills/{s}.md is not there")


def _read(name: str, planner: bool) -> tuple[Path, bytes, str]:
    folder = (PLANNERS if planner else ROOT) / name
    where = f"api/specialists/{'planners/' if planner else ''}{name}/{FILE}"
    if not _NAME.match(name) or name in NOT_AGENTS or not (folder / FILE).is_file():
        raise SpecialistFileError(f"no {'planner' if planner else 'agent'} {name!r}: {where} does not exist")
    return folder, (folder / FILE).read_bytes(), where


@cache
def agent(name: str) -> Agent:
    """The agent of that folder, its file read and checked: the keys, the model and effort honoured, its skills present, its words
    one section per planner (`## <planner>`), each with text."""
    folder, data, where = _read(name, planner=False)
    found, body = _front(data.decode("utf-8"), where, AGENT_KEYS)
    if found["name"] != name:
        raise SpecialistFileError(f"{where}: its name is {found['name']!r}, not its folder's")
    if not found["tools"] and name not in AGENT_CALLS:
        raise SpecialistFileError(f"{where}: an agent owns one tool at least, or has a call of its own")
    _skills_present(folder, found["skills"], where)
    words: dict[str, list[str]] = {}
    current: str | None = None
    for line in body.split("\n") if body else []:
        section = _SECTION.match(line)
        if section:
            current = section.group(1)
            if current in words:
                raise SpecialistFileError(f"{where}: its words for {current} are given twice")
            words[current] = []
        elif current is None:
            if line:
                raise SpecialistFileError(f"{where}: its words come under a line ## <planner>")
        else:
            words[current].append(line)
    unknown = [section for section in words if section not in names() and section not in AGENT_CALLS.get(name, ())]
    if unknown:
        raise SpecialistFileError(f"{where}: ## {unknown[0]} is neither a planner nor a call of its own")
    joined = {planner: _one_line("\n".join(lines).strip("\n"), f"{where}, ## {planner}") for planner, lines in words.items()}
    parts = ((f"{name}/{FILE}", data), *((f"{name}/skills/{s}.md", (folder / "skills" / f"{s}.md").read_bytes()) for s in found["skills"]))
    return Agent(name=name, shown_as=found["shown_as"], does=found["does"], model=found["model"], effort=found["effort"],
                 tools=found["tools"], skills=found["skills"], words=joined, data=data, parts=parts, version=_version(list(parts)))


def _version(parts: list[tuple[str, bytes]]) -> str:
    """The digest of every file the words are made from, in order."""
    digest = hashlib.sha256()
    for name, data in parts:
        digest.update(name.encode("utf-8") + b"\0" + str(len(data)).encode("ascii") + b"\0" + data)
    return digest.hexdigest()[:12]


def load(name: str) -> Specialist:
    """The planner of that folder, its file read and checked: the keys, the model and effort honoured, its rules and skills present,
    each agent it names read and placed where its line `{{agent}}` is, every agent's words for it placed once and none placed that it
    does not name. Its tools are checked against the one tool list by `tools_offered`."""
    return _load(name, None)


def staged(name: str, agents: tuple[str, ...] | list[str]) -> Specialist:
    """That planner's frame for a stage of some of its agents (ADR-0206 amendment 11): only their words are placed, in the frame's
    order, and its tools are those they own and those no agent of the frame owns. With every agent of the frame it is `load(name)`
    itself, to the byte. An agent the frame does not name, or none, is refused."""
    whole = _load(name, None)
    unknown = [a for a in agents if a not in whole.agents]
    if unknown or not agents:
        raise SpecialistFileError(f"{name}: a stage of {', '.join(unknown) or 'no agent'} is not made of its agents ({', '.join(whole.agents)})")
    kept = tuple(a for a in whole.agents if a in agents)
    return whole if kept == whole.agents else _load(name, kept)


@cache
def _load(name: str, only: tuple[str, ...] | None) -> Specialist:
    """`load`, or with `only` the frame for a stage of those of its agents (`staged`)."""
    folder, data, where = _read(name, planner=True)
    found, body = _front(data.decode("utf-8"), where, PLANNER_KEYS)
    if found["name"] != name:
        raise SpecialistFileError(f"{where}: its name is {found['name']!r}, not its folder's")
    if not found["kinds"] or not found["tools"]:
        raise SpecialistFileError(f"{where}: a planner plans for one kind of project at least and has one tool at least")
    for r in found["rules"]:
        rule(r)
    _skills_present(folder, found["skills"], where)
    agents = {a: agent(a) for a in found["agents"]}
    lines = body.split("\n")
    _check_lines(lines, where)
    placed: list[str] = []
    made: list[str] = []
    for line in lines:
        place = _PLACE.match(line)
        if place is None:
            made.append(line)
            continue
        who = place.group(1)
        if who not in agents:
            raise SpecialistFileError(f"{where}: {{{{{who}}}}} places an agent it does not name under agents")
        if who in placed:
            raise SpecialistFileError(f"{where}: {who}'s words are placed twice")
        if name not in agents[who].words:
            raise SpecialistFileError(f"{where}: {who} has no words for {name} (a line ## {name} in {who}/{FILE})")
        placed.append(who)
        if only is None or who in only:
            made.append(agents[who].words[name])
    unplaced = [a for a, spec in agents.items() if name in spec.words and a not in placed]
    if unplaced:
        raise SpecialistFileError(f"{where}: {', '.join(unplaced)} has words for {name} that are placed nowhere (a line {{{{agent}}}})")
    named, tools = found["agents"], found["tools"]
    if only is not None:
        # a stage of some of its agents: their tools, and the frame's own, in the frame's order
        owners = _load(name, None).owners()
        named = only
        tools = tuple(t for t in found["tools"] if owners[t] is None or owners[t] in only)
    parts = [(f"planners/{name}/{FILE}", data), *(part for a in named for part in agents[a].parts),
             *((f"rules/{r}.md", (RULES / f"{r}.md").read_bytes()) for r in found["rules"]),
             *((f"planners/{name}/skills/{s}.md", (folder / "skills" / f"{s}.md").read_bytes()) for s in found["skills"])]
    return Specialist(name=name, shown_as=found["shown_as"], does=found["does"], door=found["door"], kinds=found["kinds"],
                      model=found["model"], effort=found["effort"], agents=named, tools=tools,
                      skills=found["skills"], rules=found["rules"], own=_one_line("\n".join(made), where),
                      # a stage's frame is named by the whole planner's version: with the agents placed, which its record names
                      # each with its own version, the words can be made again
                      version=_version(parts) if only is None else _load(name, None).version)


load.cache_clear = _load.cache_clear  # type: ignore[attr-defined]  # the files read again, as when `load` kept them itself


@dataclass(frozen=True)
class Skill:
    """A skill of an agent (ADR-0186 amendment 2): a short rule for one situation a part can be in, in our words, ending with what to
    say or ask. `on` names the situations it loads on, as the fea package's reading and standing name them; `says` is its text as one
    line."""

    name: str
    loads_when: str
    on: tuple[str, ...]
    says: str

    def shown(self) -> dict[str, str]:
        return {"name": self.name, "when": self.loads_when, "says": self.says}


@cache
def skill(agent_name: str, name: str) -> Skill:
    """The skill `skills/<name>.md` of that agent, its front matter (`SKILL_KEYS`) read and checked."""
    where = f"api/specialists/{agent_name}/skills/{name}.md"
    path = ROOT / agent_name / "skills" / f"{name}.md"
    if not _NAME.match(agent_name) or not _NAME.match(name) or not path.is_file():
        raise SpecialistFileError(f"no skill {name!r}: {where} does not exist")
    found, body = _front(path.read_text(encoding="utf-8"), where, SKILL_KEYS)
    if found["name"] != name:
        raise SpecialistFileError(f"{where}: its name is {found['name']!r}, not its file's")
    if not found["on"]:
        raise SpecialistFileError(f"{where}: a skill loads on one situation at least")
    return Skill(name=name, loads_when=found["loads_when"], on=found["on"], says=_one_line(body, where))


def skills_for(agent_name: str, situations: list[str] | tuple[str, ...]) -> list[dict[str, str]]:
    """The skills of that agent that load on any of these situations, in the order its file lists them, each as a tool's answer
    carries it: its name, when it loads and what it says. A situation no skill loads on brings none."""
    present = set(situations)
    return [found.shown() for name in agent(agent_name).skills if present & set((found := skill(agent_name, name)).on)]


@dataclass(frozen=True)
class Orchestrator:
    """The orchestrator (ADR-0191): it owns no tool and plans no step; it chooses which agents work on a sentence, stage by stage. Its
    words for each of its calls (`ORCHESTRATOR_CALLS`), each followed by its shared rules, and the digest of the files they are made from."""

    name: str
    shown_as: str
    does: str
    model: str
    effort: str
    rules: tuple[str, ...]
    words: dict[str, str]
    version: str

    def instructions(self, call: str) -> str:
        """The words the model is given for one of its calls: its own, then each shared rule, joined by one space."""
        return " ".join([self.words[call], *(rule(name) for name in self.rules)])

    def listed(self) -> dict[str, Any]:
        return {"name": self.name, "shown_as": self.shown_as, "does": self.does, "model": self.model, "effort": self.effort,
                "rules": list(self.rules), "calls": list(self.words), "version": self.version}


@cache
def orchestrator() -> Orchestrator:
    """The orchestrator's file, `api/specialists/orchestrator/specialist.md`, read and checked: the keys, the model and effort honoured,
    its rules present, and words for each of its calls and no other, under a line `## <call>`."""
    where = f"api/specialists/{ORCHESTRATOR}/{FILE}"
    path = ROOT / ORCHESTRATOR / FILE
    if not path.is_file():
        raise SpecialistFileError(f"{where} does not exist")
    data = path.read_bytes()
    found, body = _front(data.decode("utf-8"), where, ORCHESTRATOR_KEYS)
    if found["name"] != ORCHESTRATOR:
        raise SpecialistFileError(f"{where}: its name is {found['name']!r}, not its folder's")
    for r in found["rules"]:
        rule(r)
    words: dict[str, list[str]] = {}
    current: str | None = None
    for line in body.split("\n") if body else []:
        section = _SECTION.match(line)
        if section:
            current = section.group(1)
            if current in words:
                raise SpecialistFileError(f"{where}: its words for {current} are given twice")
            words[current] = []
        elif current is None:
            if line:
                raise SpecialistFileError(f"{where}: its words come under a line ## <call>")
        else:
            words[current].append(line)
    if tuple(words) != ORCHESTRATOR_CALLS:
        raise SpecialistFileError(f"{where}: its sections are {', '.join(words) or 'none'}; they are {', '.join(ORCHESTRATOR_CALLS)}, in that order")
    joined = {call: _one_line("\n".join(lines).strip("\n"), f"{where}, ## {call}") for call, lines in words.items()}
    parts = [(f"{ORCHESTRATOR}/{FILE}", data), *((f"rules/{r}.md", (RULES / f"{r}.md").read_bytes()) for r in found["rules"])]
    return Orchestrator(name=ORCHESTRATOR, shown_as=found["shown_as"], does=found["does"], model=found["model"], effort=found["effort"],
                        rules=found["rules"], words=joined, version=_version(parts))


def names() -> tuple[str, ...]:
    """Every planner, by folder name in order: a folder of api/specialists/planners that holds a specialist.md."""
    return tuple(sorted(p.name for p in PLANNERS.iterdir() if (p / FILE).is_file()))


def agent_names() -> tuple[str, ...]:
    """Every agent, by folder name in order: a folder of api/specialists, but planners/ and rules/, that holds a specialist.md."""
    return tuple(sorted(p.name for p in ROOT.iterdir() if p.name not in NOT_AGENTS and (p / FILE).is_file()))


def every() -> tuple[Specialist, ...]:
    return tuple(load(name) for name in names())


def bank(name: str) -> dict[str, Any]:
    """The planner's `bank.json`: which questions of the banks (tests/assistant-questions/) are its own, by bank, route and page."""
    path = PLANNERS / name / BANK
    if not path.is_file():
        raise SpecialistFileError(f"api/specialists/planners/{name}/{BANK} does not exist")
    return json.loads(path.read_text(encoding="utf-8"))
