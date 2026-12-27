"""One tool list for every API (ADR-0183, extending ADR-0177 from the part agent's seven tools to every kind of project): each tool a
model may be offered is defined once here, with the words it is shown, what it takes, the route it calls and the kinds of project it fits.
The planners and the MCP server read their tools' words from this list, so the AI's idea of what it can set cannot drift from what the
tool takes; `GET /v1/tools` serves the list and `scripts/export-tool-list.py` writes it to `lib/tool-list.json`, where the MCP server,
which runs from a checkout and does not import the API, reads it.

A record (`Tool`):

- `id`: unique over the list, `<group>.<name>` (`wing.check` and `coupon_plate.check` are two tools).
- `name`: the name a model is shown. Two tools may share one (the planners' `answer`), never on one door for one kind of project.
- `group`: who defines it (`GROUPS`): each group's tools are in its own module of `tool_groups/`, so groups never edit one file.
- `kind`: `reads`, `checks`, `changes`, `starts_run` or `polls` (`KINDS`).
- `fits`: the kinds of project it is offered on (`PROJECT_KINDS`, the planner's own `planner.KINDS`); the materials group's fit the five kinds before the bonded joint,
  but for its one search (`materials.search_references`, ADR-0211), which fits every kind.
- `doors`: who shows it to a model (`DOORS`): a planner of the API (one of four, or the first draft's) or the MCP server; none for a
  route only a page calls today, listed so an agent's file can name it (it then calls its route and has no door's own words).
- `words`: the one sentence a model is shown; `words_for` a door's own sentence where that door shows another today. A planner step's
  arguments are `takes` (argument -> words), `takes_for` a door's own; an MCP tool's arguments are `input` (a JSON schema). Every prompt
  stays as it was when the list was made (slice 1 changes no behaviour): a door's own words are kept, listed, and made one in a later
  change proved by that door's question banks.
- `route`: the route it calls (`Route`: method, path and, where the list says how, its body made from the input as ADR-0177's `body`;
  none where the door's own code makes it). A planner's step has none: it is carried by its plan's approval as the typed change named in
  `carries` (for example `hold` of `setup_tools.ACTIONS`).
- `service`: the part agent's service a run of it starts (`part_services.SERVICES`).
- `generated`: the MCP server registers it from the list with no code of its own (ADR-0177); its input then keeps the schema rules the
  server types arguments with (every argument required, none of a union type, only `MCP_SCHEMA_WORDS`).

The list's rules are held by `api/tests/test_tool_list.py`; each group's own test holds its tools to its planner's view, its module's
actions and the MCP server's tools as they were on main before the move.
"""

from __future__ import annotations

import importlib
import json
from dataclasses import dataclass, field
from functools import cache
from typing import Any, Literal

SCHEMA = "anisotropy.tool-list.v1"
KINDS = ("reads", "checks", "changes", "starts_run", "polls")
Kind = Literal["reads", "checks", "changes", "starts_run", "polls"]
PROJECT_KINDS = ("coupon", "plate", "wing", "repair", "part", "joint", "bolted", "scarf", "plies")  # `planner.KINDS`; the test holds the two equal
ProjectKind = Literal["coupon", "plate", "wing", "repair", "part", "joint", "bolted", "scarf", "plies"]
# Who shows a tool to a model: the coupon's and the plate's planner (`planner.py`), the wing's and the repair's (`planner_kinds.py`), the
# part's (`part_planner.py`), the first draft's (`draft.py`), the bonded joint's (`joint_planner.py`, ADR-0185 amendment 5), the start of
# a part stated in words (`part_start.py`, ADR-0206 amendment 1), and the MCP
# server, the door for outside models.
DOORS = ("planner", "wing_planner", "repair_planner", "part_planner", "draft", "joint_planner", "bolted_planner", "scarf_planner", "plies_planner", "start", "mcp")
Door = Literal["planner", "wing_planner", "repair_planner", "part_planner", "draft", "joint_planner", "bolted_planner", "scarf_planner", "plies_planner", "start", "mcp"]
PLANNER_DOORS = ("planner", "wing_planner", "repair_planner", "part_planner", "draft", "joint_planner", "bolted_planner", "scarf_planner", "plies_planner", "start")
# The groups that define tools, each in its own module `tool_groups/<group>.py`, in the order the list holds them.
GROUPS = ("part", "coupon_plate", "wing", "repair", "materials", "joint", "bolted", "scarf", "plies", "report", "start", "design", "verification", "memory")
METHODS = ("GET", "POST", "PUT", "PATCH")
# The ways a route's body is made from a tool's input (ADR-0177): an argument as given, a file at an argument's path, what the caller
# holds under an id, a fixed value.
BODY_WAYS = ("from", "file", "held", "value")
# The words of a JSON schema the MCP server types a generated tool's arguments with (`mcp-server/src/anisotropy_mcp/part_tools.py`).
MCP_SCHEMA_WORDS = frozenset({"type", "description", "enum", "minLength", "maxLength", "pattern"})

ABOUT = ("Every tool a model may be offered, each defined once: its id (group.name), the name a model is shown, its kind, the kinds of "
         "project it fits, who shows it (doors), its words and a door's own words where that door shows others today, what it takes "
         "(takes for a planner's step, input as a JSON schema for an MCP tool), the route it calls and, for a planner's step, the typed "
         "change its approval carries it as.")


@dataclass(frozen=True)
class Route:
    """The route a tool calls. `body` makes the route's JSON body from the tool's input, key by key (`BODY_WAYS`); None where the
    door's own code makes it (the MCP server's hand-written tools)."""

    method: Literal["GET", "POST", "PUT", "PATCH"]
    path: str
    body: dict[str, dict[str, Any]] | None = None

    def listed(self) -> dict[str, Any]:
        return {"method": self.method, "path": self.path, "body": self.body}


@dataclass(frozen=True)
class Tool:
    """One tool, as every door shows it."""

    group: str
    name: str
    kind: Kind
    fits: tuple[ProjectKind, ...]
    doors: tuple[Door, ...]
    words: str
    takes: dict[str, str] = field(default_factory=dict)
    input: dict[str, Any] | None = None
    route: Route | None = None
    carries: str | None = None
    service: str | None = None
    generated: bool = False
    words_for: dict[Door, str] = field(default_factory=dict)
    takes_for: dict[Door, dict[str, str]] = field(default_factory=dict)

    @property
    def id(self) -> str:
        return f"{self.group}.{self.name}"

    def words_at(self, door: Door) -> str:
        """The sentence `door` shows a model."""
        return self.words_for.get(door, self.words)

    def takes_at(self, door: Door) -> dict[str, str]:
        """What `door` tells a model the tool takes, argument by argument, in order."""
        return dict(self.takes_for.get(door, self.takes))

    def listed(self) -> dict[str, Any]:
        return {"id": self.id, "name": self.name, "group": self.group, "kind": self.kind, "fits": list(self.fits),
                "doors": list(self.doors), "words": self.words, "takes": dict(self.takes), "input": self.input,
                "route": self.route.listed() if self.route else None, "carries": self.carries, "service": self.service,
                "generated": self.generated, "words_for": dict(self.words_for),
                "takes_for": {door: dict(takes) for door, takes in self.takes_for.items()}}


def required(**properties: dict[str, Any]) -> dict[str, Any]:
    """An input of required arguments, as a generated MCP tool's must be: an object whose every property is required."""
    return {"type": "object", "properties": properties, "required": list(properties)}


@cache
def every() -> tuple[Tool, ...]:
    """Every tool, group by group in `GROUPS`' order, each group's in its module's order (`tool_groups.<group>.TOOLS`)."""
    found: list[Tool] = []
    for group in GROUPS:
        module = importlib.import_module(f".tool_groups.{group}", __package__)
        found.extend(module.TOOLS)
    return tuple(found)


@cache
def by_id() -> dict[str, Tool]:
    return {tool.id: tool for tool in every()}


def tool(tool_id: str) -> Tool:
    """The tool of that id; a KeyError names an id the list does not hold."""
    return by_id()[tool_id]


def offered(door: Door, kind: ProjectKind | None = None, group: str | None = None) -> tuple[Tool, ...]:
    """The tools `door` shows, in the list's order: those that fit a kind of project, of one group, or all."""
    return tuple(t for t in every() if door in t.doors and (kind is None or kind in t.fits) and (group is None or t.group == group))


def step_words(door: Door, names: tuple[str, ...] | list[str], kind: ProjectKind) -> dict[str, tuple[str, dict[str, str]]]:
    """A planner's step tools as it shows them, by name: (the sentence, argument -> words), in the order `names` gives. The planners'
    own `TOOL_WORDS` are made by this, so a planner shows exactly the list's words."""
    shown = {t.name: t for t in offered(door, kind)}
    missing = [name for name in names if name not in shown]
    if missing:
        raise KeyError(f"the tool list offers no {', '.join(missing)} through {door} on a {kind}")
    return {name: (shown[name].words_at(door), shown[name].takes_at(door)) for name in names}


def tool_list() -> dict[str, Any]:
    """The list as `GET /v1/tools` answers it and `lib/tool-list.json` holds it: the same for everyone, with no secret in it."""
    return {"schema": SCHEMA, "about": ABOUT, "kinds": list(KINDS), "project_kinds": list(PROJECT_KINDS), "doors": list(DOORS),
            "groups": list(GROUPS), "tools": [t.listed() for t in every()]}


def render() -> str:
    """The list as `lib/tool-list.json` holds it (one space of indent, UTF-8, a newline at the end, as the part tools' list)."""
    return json.dumps(tool_list(), indent=1, ensure_ascii=False) + "\n"
