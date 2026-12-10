"""The part agent's tools (ADR-0177): one MCP tool per entry of `lib/part-tool-list.json`, the list the API defines
(`api/src/anisotropy_api/part_tools.py`) and serves (`GET /v1/part-tools`), each with the entry's name, its words as the description and
its input as the input schema, calling the entry's route on the API at `ANISOTROPY_API_URL`. Nothing about a tool is written here twice:
a tool added to the list is a tool here, with no code.

How the SDK takes a schema: `MCPServer.add_tool` and `@tool` build a tool's input schema from its function's signature and take none of
their own (`Tool.from_function` in `mcp/server/mcpserver/tools/base.py`: `parameters = ...arg_model.model_json_schema(by_alias=True)`;
the arguments are validated by that same model, `fn_metadata.validate_arguments`). So each entry gets a typed wrapper made from its input
when the server is built: one keyword argument per property, typed from its JSON schema (a string with its bounds and pattern, a choice
of words, an object), which the SDK validates a call with; the `Tool` the SDK makes of it then has its `parameters` set to the entry's
input as the list writes it, and goes to `MCPServer(tools=...)`, so a client is shown the list's schema exactly.
`tests/test_part_tools.py` holds the wrapper's own schema equal to the list's, titles aside.

The input is the outside model's view; the entry's `body` makes the route's body from it (`body_of`): a STEP file is given by its path
on this machine, read here and sent as base64, and never echoed; the part map it is read into is held here in memory under a `part_id`
with the file, as a coupon's result is held under a `result_id` (ADR-0107), so a client never pastes a map or a file. A tool that starts
a run (`starts_run`) is marked as not read-only, so the client asks its user before a run of minutes is started; the others read,
check or follow, and change nothing of the engineer's.
"""

from __future__ import annotations

import base64
import copy
import inspect
import json
import re
import threading
from collections import OrderedDict
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Any, Literal
from urllib.parse import quote

from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.mcpserver.tools import Tool
from mcp.types import ToolAnnotations
from pydantic import Field

from .api import Api, ApiRefused

REPO = Path(__file__).resolve().parents[3]
LIST = REPO / "lib" / "part-tool-list.json"  # written by scripts/export-part-tools.py from the API's own module
SCHEMA = "anisotropy.part-tool-list.v1"
PARTS_KEPT = 4  # parts read in a session, each with its STEP file (up to the list's most_bytes): the oldest goes first
SCHEMA_WORDS = {"type", "description", "enum", "minLength", "maxLength", "pattern"}  # what `typed` reads; the API's test holds the list to it
READS = ToolAnnotations(readOnlyHint=True, openWorldHint=False)
STARTS = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False)  # each call starts a run
ANNOTATIONS = {"reads": READS, "checks": READS, "polls": READS, "starts_run": STARTS}
# A program of this machine named in what a run answers (a check's sentence names the solver whose digits it allows for): the client's
# model is told never to name one (rule 3 of INSTRUCTIONS), so it is never handed one (ADR-0107 amendment 1).
PROGRAMS = {re.compile(r"\bCalculiX\b|\bccx\b", re.IGNORECASE): "the solver", re.compile(r"\bGmsh\b", re.IGNORECASE): "the mesher",
            re.compile(r"\bAbaqus\b|\bPrePoMax\b|\bAnsys\b", re.IGNORECASE): "another program"}
LEFT_OUT = {"run_id", "solver", "drawing"}  # the API's record, the solver's name and version, the page's drawing of the part's points


def tool_list(path: Path = LIST) -> dict[str, Any]:
    """The list as the API wrote it into the checkout."""
    try:
        listed = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RuntimeError(f"The part tools' list could not be read at {path}: {exc}. This server runs from a checkout of the repository, "
                           "where scripts/export-part-tools.py writes it.") from exc
    if listed.get("schema") != SCHEMA or not isinstance(listed.get("tools"), list):
        raise RuntimeError(f"{path} is not the part tools' list ({SCHEMA}); write it again with scripts/export-part-tools.py")
    return listed


class Parts:
    """The parts the server holds, newest last, by a short id: each part's STEP file and its map as the API read it. Nothing is written
    to disk, and the parts go when the client closes the server."""

    def __init__(self, kept: int = PARTS_KEPT) -> None:
        self.kept = kept
        self.held: OrderedDict[str, dict[str, Any]] = OrderedDict()
        self.count = 0
        self.lock = threading.Lock()  # the SDK runs a tool on a worker thread

    def keep(self, file: bytes, part_map: dict) -> str:
        with self.lock:
            self.count += 1
            name = f"p{self.count}"
            self.held[name] = {"file": file, "map": part_map}
            while len(self.held) > self.kept:
                self.held.popitem(last=False)
            return name

    def of(self, name: str) -> dict[str, Any]:
        with self.lock:
            if name in self.held:
                return self.held[name]
            have = f" It holds: {', '.join(self.held)}." if self.held else " It holds none yet."
        raise ToolError(f"No part {name!r} is held: this server keeps the last {self.kept} parts read in this session.{have} Read the part "
                        "with read_part first, and pass the part_id it returns.")


def typed(name: str, schema: dict[str, Any]) -> Any:
    """An argument's type as the SDK validates it, from its JSON schema in the list."""
    unread = set(schema) - SCHEMA_WORDS
    if unread:
        raise ValueError(f"{name}: this server types no argument with {sorted(unread)}; the list's test keeps to {sorted(SCHEMA_WORDS)}")
    said = schema.get("description")
    if schema.get("type") == "string" and "enum" in schema:
        return Annotated[Literal[tuple(schema["enum"])], Field(description=said)]
    if schema.get("type") == "string":
        return Annotated[str, Field(description=said, min_length=schema.get("minLength"), max_length=schema.get("maxLength"),
                                    pattern=schema.get("pattern"))]
    if schema.get("type") == "object":
        return Annotated[dict[str, Any], Field(description=said)]
    raise ValueError(f"{name}: this server types no argument of type {schema.get('type')!r}")


def wrapper(entry: dict[str, Any], run: Callable[[dict[str, Any]], str]) -> Callable[..., str]:
    """A function whose signature is the entry's input, for the SDK to validate a call with; it hands the arguments to `run`."""
    def call(**arguments: Any) -> str:
        return run(arguments)

    properties = entry["input"]["properties"]
    call.__signature__ = inspect.Signature(  # type: ignore[attr-defined]
        [inspect.Parameter(name, inspect.Parameter.KEYWORD_ONLY, annotation=typed(f"{entry['name']}.{name}", schema))
         for name, schema in properties.items()], return_annotation=str)
    call.__name__ = entry["name"]
    call.__doc__ = entry["words"]
    return call


def step_file(path_given: str, how: dict[str, Any]) -> bytes:
    """A file on this machine, read by its path as the list says (its suffixes, its most bytes). Neither its path nor a byte of it is
    said back: a refusal says what to give instead."""
    path = Path(path_given.strip()).expanduser()
    suffixes, most = how.get("suffixes") or [], how.get("most_bytes")
    if not suffixes or not isinstance(most, int) or most <= 0:
        # a list entry that names no suffixes or no size would read any file of this machine: nothing is read for it
        raise ToolError("This tool's file cannot be read: its entry of the tools' list names no file type or no largest size.")
    if path.suffix.lower() not in suffixes:
        raise ToolError(f"A part is read from its STEP file ({' or '.join(suffixes)}) on this machine, given by its full path.")
    try:
        size = path.stat().st_size if path.is_file() else None
    except OSError:
        size = None
    if size is None:
        raise ToolError("No file could be read at that path: give the STEP file's full path on this machine.")
    if not size or size > most:
        raise ToolError("The file is empty." if not size else f"The file is {size} bytes, and a STEP file read here is at most {most} bytes.")
    try:
        return path.read_bytes()
    except OSError as exc:
        raise ToolError("The file could not be read: give the STEP file's full path on this machine.") from exc


def body_of(entry: dict[str, Any], arguments: dict[str, Any], parts: Parts) -> tuple[dict[str, Any], dict[str, bytes]]:
    """The route's body made from a call's arguments by the entry's `body`, and the files read for it, by the argument that named them."""
    body: dict[str, Any] = {}
    files: dict[str, bytes] = {}
    for key, how in entry["body"].items():
        if "from" in how:
            body[key] = arguments[how["from"]]
        elif "file" in how:
            files[how["file"]] = step_file(arguments[how["file"]], how)
            body[key] = base64.b64encode(files[how["file"]]).decode("ascii")
        elif "held" in how:
            kept = parts.of(arguments[how["by"]])[how["held"]]
            body[key] = base64.b64encode(kept).decode("ascii") if how["held"] == "file" else kept
        elif "value" in how:
            body[key] = how["value"]
        else:
            raise ToolError(f"{entry['name']}: the tools' list gives no way to make {key}; write it again with scripts/export-part-tools.py")
    return body, files


def path_of(entry: dict[str, Any], arguments: dict[str, Any]) -> str:
    """The route with each `{name}` the argument of that name, as one piece of the path (validated by its pattern or its words first)."""
    return re.sub(r"\{(\w+)\}", lambda m: quote(str(arguments[m.group(1)]), safe=""), entry["route"])


def plain(value: Any) -> Any:
    """An answer as the client's model is handed it: no record id, no solver's name or version, no drawing, and no program of this
    machine named in a sentence."""
    if isinstance(value, dict):
        return {key: plain(item) for key, item in value.items() if key not in LEFT_OUT}
    if isinstance(value, list):
        return [plain(item) for item in value]
    if isinstance(value, str):
        for program, words in PROGRAMS.items():
            value = program.sub(words, value)
        return value
    return value


def said(result: dict) -> str:
    return json.dumps(result, ensure_ascii=False, separators=(",", ":"))


def job_kinds(listed: dict[str, Any]) -> dict[str, str]:
    """Which kind of run each route starts, as the tool that follows runs names it: its route with `{kind}` for each of its words."""
    kinds: dict[str, str] = {}
    for entry in listed["tools"]:
        words = ((entry["input"]["properties"].get("kind") or {}).get("enum")) if entry["kind"] == "polls" else None
        for word in words or []:
            kinds[path_of({"route": entry["route"]}, {"kind": word, "job_id": ""}).rstrip("/")] = word
    return kinds


def followed_by(listed: dict[str, Any]) -> str:
    return next((entry["name"] for entry in listed["tools"] if entry["kind"] == "polls"), "the tool that follows a run")


# ------------------------------------------------------------------------------------------ what each kind of tool hands the client

def read_answer(found: dict, files: dict[str, bytes], parts: Parts) -> dict:
    """A part read: its map, held here with its file under a new part_id; or the reader's refusal."""
    if found.get("state") == "read" and isinstance(found.get("map"), dict) and len(files) == 1:
        part_id = parts.keep(next(iter(files.values())), found["map"])
        answer = {"part_id": part_id, "state": "read", "map": plain(found["map"]), "seconds": found.get("seconds"),
                  "note": "The part map, as the file was read: its walls (W1, W2, ...) with their edges (E1, ...) and holes, its bodies, how the "
                          "walls join, its axes and kind, and what is open. A setup names walls and edges by these ids. Pass the part_id to the "
                          "other part tools; the map and the file are held here."}
        shape = found.get("shape")
        if isinstance(shape, dict):
            answer["shape"] = {key: shape[key] for key in ("checks", "situations", "skills") if key in shape}
            if shape.get("skills"):
                answer["shape_note"] = ("The shape's checks are the CAD agent's rules of thumb (ADR-0208 amendment 1): say each that warns, "
                                        "in its own words, before what the part is. Its skills are the CAD agent's rules for these "
                                        "situations: follow each, and say what its Say line says, its <...> filled from the checks' own "
                                        "numbers and ids; never move a hole or change a size yourself.")
        return answer
    return {"state": found.get("state"), "problem": found.get("problem"),
            "note": "Nothing was read: say the reason as written, and what the engineer can give instead."}


def started_answer(found: dict, kind: str | None, follow: str) -> dict:
    return {"started": True, "kind": kind, **plain(found),
            "note": f"A run of minutes has started; nothing is changed until it ends. Say so in one line, then follow it with {follow} (kind "
                    f"{kind}, this job_id) until its state is done, failed or stopped, asking about every half minute."}


def not_started(refused: ApiRefused) -> dict | None:
    """A run the API did not start because the setup is not ready, or the design or the repair was refused: its state, its sentence and
    every problem of the setup's check, so the client can say what to change. None for any other refusal."""
    detail = refused.detail
    if refused.status != 422 or not isinstance(detail, dict) or not isinstance(detail.get("problem"), str):
        return None
    check = detail.get("check") if isinstance(detail.get("check"), dict) else {}
    return {"started": False, "state": detail.get("state"), "problem": detail["problem"], "problems": plain(check.get("problems") or []),
            "note": "Nothing was started: say the reason and each problem where it is, as written, and ask for what only the engineer can "
                    "give; never choose a layup, a support, a load or a value for them."}


def check_answer(found: dict) -> dict:
    return {**plain(found), "note": "ready: nothing stops a run of this setup. incomplete: say each problem where it is, as written, and ask "
                                    "for what only the engineer can give. refused: the setup is not one; say why, as written. The numbers "
                                    "(thickness, stiffness, mass) are the analysis's, as written. A wall's area_mm2 and mass_g are of the "
                                    "wall as drawn, net of its holes: never say the holes are not taken off."}


def asked_of(kind: str | None, arguments: dict[str, Any]) -> dict[str, Any]:
    """What a run was started on, as its call asked it, so a poll can name the run: its kind and part, and the wall a repair is on, the
    target and ply limit a design reaches for."""
    asked: dict[str, Any] = {"kind": kind, "part_id": arguments.get("part_id")}
    repair, design = arguments.get("repair"), arguments.get("design")
    if isinstance(repair, dict):
        asked.update({"wall": repair.get("wall"), "repair_kind": repair.get("kind"), "damage_diameter_mm": repair.get("damage_diameter_mm"),
                      "steps": repair.get("steps")})
    if isinstance(design, dict):
        asked.update({key: design[key] for key in ("target_strength_ratio", "most_plies", "material") if key in design})
    return asked


SKILLS_NOTE = (" Each of its skills is the FEA agent's rule for a situation this part is in (ADR-0186): follow it, and say what its Say "
               "line says, its <...> filled from the answer's own numbers and names; never fill one with a number of your own.")


def reading_answer(found: dict) -> dict:
    """A part's whole model read (ADR-0186): as the API answered it, with a note only when the reading carries skills."""
    shown = plain(found)
    skills = (found.get("reading") or {}).get("skills") if isinstance(found.get("reading"), dict) else None
    return {**shown, "note": "The reading's skills are the FEA agent's rules for situations this part is in (ADR-0186): follow each, "
                             "and say what its Say line says, its <...> filled from the reading's own numbers and names; never fill "
                             "one with a number of your own."} if skills else shown


def job_answer(found: dict, follow: str, run: dict[str, Any] | None = None) -> dict:
    state = found.get("state")
    stages, done = found.get("stages") or [], found.get("stages_done") or []
    left = [stage for stage in stages if stage not in done and stage != found.get("stage")]
    note = {"queued": f"Waiting for a solver. Say which run this is (run) and that asking again in about half a minute follows it ({follow} "
                      "is called only when the engineer asks); never promise to check later or to report back.",
            "running": f"Still running. Say which run this is (run), the stage reached and the stages left, and that asking again in about "
                       f"half a minute follows it ({follow} is called only when the engineer asks); never promise to check later or to "
                       "report back.",
            "done": "Done: its result's numbers are the analysis's; give them as written, with their units. With a strength ratio, say in "
                    "one line what it is not: it is the factor on the stated loads at which the first ply fails, not the part's ultimate "
                    "strength, and silent on buckling, fatigue and damage.",
            "failed": "It ended without a result: say the reason as written.",
            "stopped": "It stopped before it finished: say what to do, as written."}.get(state, "")
    if state == "done" and isinstance((found.get("result") or {}).get("standing"), dict):
        note += (" The result's standing reads its own checks (ADR-0186): your first sentences are its opening, word for word, before any other number; then answer what was asked in at most three short sentences, with no headings or lists. When "
                 "trusted is false, say first that the value is not to be trusted yet and each check that failed or warned, in its words; "
                 "never say a check passed that the standing says was not run." + SKILLS_NOTE * bool(found["result"]["standing"].get("skills")))
    shown = {**plain(found), **({"stages_left": left} if state in ("queued", "running") else {})}
    return {**({"run": run} if run else {}), **shown, "note": note}


def sections_answer(question: str, found: dict) -> dict:
    sections = found.get("sections") or []
    return {"question": question, "sections": [{"id": s.get("id"), "from": f"{s.get('document')}, {s.get('title')}", "text": s.get("text")}
                                               for s in sections],
            "how_to_answer": "Explain from these sections and name the one you rest on. A number about the part comes from its run's "
                             "result, never from a section." + ("" if sections else " No section shares a word with this question: say "
                                                                "that Anisotropy's pages do not hold it.")}


def registered(api: Api, parts: Parts, path: Path = LIST) -> list[Tool]:
    """The tools of the list, for `MCPServer(tools=...)`: each the SDK's own `Tool` of a typed wrapper, shown with the list's input."""
    listed = tool_list(path)
    kinds, follow = job_kinds(listed), followed_by(listed)
    started: dict[str, dict[str, Any]] = {}  # what each run of this session was started on, by its job_id
    made = []
    for entry in listed["tools"]:
        run = runner(entry, api, parts, kinds, follow, started)
        tool = Tool.from_function(wrapper(entry, run), name=entry["name"], description=entry["words"],
                                  annotations=ANNOTATIONS[entry["kind"]], structured_output=False)
        made.append(tool.model_copy(update={"parameters": copy.deepcopy(entry["input"])}))
    return made


def runner(entry: dict[str, Any], api: Api, parts: Parts, kinds: dict[str, str], follow: str,
           started: dict[str, dict[str, Any]] | None = None) -> Callable[[dict[str, Any]], str]:
    started = {} if started is None else started
    """What a call of the entry's tool does: make the body, ask the route, and hand the client what it answered, as its kind shapes it."""
    def run(arguments: dict[str, Any]) -> str:
        files: dict[str, bytes] = {}
        try:
            if entry["method"] == "GET":
                found = api.get(path_of(entry, arguments))
            else:
                body, files = body_of(entry, arguments, parts)
                found = api.post(entry["route"], body)
        except ApiRefused as exc:
            refused = not_started(exc) if entry["kind"] == "starts_run" else None
            if refused is None:
                raise ToolError(str(exc)) from exc
            return said(refused)
        if not isinstance(found, dict):
            return said({"answer": plain(found)})
        if files:
            return said(read_answer(found, files, parts))
        if entry["kind"] == "starts_run":
            if isinstance(found.get("job_id"), str):
                started[found["job_id"]] = asked_of(kinds.get(entry["route"]), arguments)
            return said(started_answer(found, kinds.get(entry["route"]), follow))
        if entry["kind"] == "polls":
            return said(job_answer(found, follow, started.get(str(arguments.get("job_id")))))
        if entry["kind"] == "checks":
            return said(check_answer(found))
        if entry["route"] == "/v1/part-readings":
            return said(reading_answer(found))
        if entry["route"] == "/v1/workspace/theory-sections":
            return said(sections_answer(arguments.get("question", ""), found))
        return said(plain(found))

    return run
