"""The MCP half of the real-model check (ADR-0121, check 2): each question a bank answers with one of our tools is put to a model acting as
an engineer's own assistant, with the MCP server's tools and instructions, and the server answers it in process from the stored results
the tests use (the stand-in API of `mcp-server/tests/conftest.py`), so no solver runs; a search of the theory pages is our own (`theory.py`
of the API, which reads only the documents), so a why question finds what it would find on the site. Whether the model calls the tool the bank names,
with its arguments, is checked here; its last words go to the judge in `assistant-live.py`, which starts this script:

    uv run --project mcp-server --with "anthropic>=1,<2" python scripts/assistant-live-mcp.py --questions q.json --store DIR --out a.json

A conversation's turns depend on each other, so they are sent one after another, each stored under its exact request like every other
answer; the conversations themselves go on at the same time, `AT_ONCE` of them. Every turn carries the server's whole tool list, which
costs far more than the question: the first turn sent writes it to the prompt cache alone and every other reads it there (ADR-0121
amendment 22). Exits 3 when the budget stopped one, with what was done written out. With `--dry-run` nothing is sent: the stored answers
are walked, and what the turns still to ask may cost is written out."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
from pathlib import Path
from typing import Any

import httpx
from mcp import Client

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "mcp-server" / "tests"), str(ROOT / "api" / "src")]

from assistant_live_common import AT_ONCE, CHARS_PER_TOKEN, OverBudget, Spend, Store, key_of, reply, resolve  # noqa: E402
from anisotropy_api import theory  # noqa: E402  (the standard library only: no API package is installed here)
from anisotropy_api.theory import find  # noqa: E402
from conftest import OPTIMIZATION, PANEL_DESIGN, STEP_FILES, FakeApi, optimization_case, parts, repair_case, setup_of  # noqa: E402
from same_request import plain_args, same_rows  # noqa: E402
from test_server import VALUES  # noqa: E402

from anisotropy_mcp.api import Api  # noqa: E402
from anisotropy_mcp.server import INSTRUCTIONS, build  # noqa: E402

ON_A_RESULT = {"result_values", "result_extreme", "explain_result", "show_working"}
TURNS_GUESS = 3  # turns a question is budgeted at in a dry run: most take two, a tool called and the answer
TURN_ADDS = 4000  # tokens a turn is budgeted to add to the next one's words: the tool's call and what it returned (1,000 to 7,000 seen)
TURNS = 10  # a part's read, check, start and the stand-in's polls (a repair's five) take up to nine, and one more to answer
# The coupon of VALUES, as an engineer would state it to their assistant.
SETUP = ("I am setting up an unnotched tension coupon, sized from an example: 250 by 25 mm with 56 mm tabs, IM7/8552 from the library, "
         "layup [45/0/-45/90]s, symmetric, loaded by a 1 mm displacement, G13 4688.43 MPa and G23 3000 MPa. Filled by A. Engineer on 2026-11-17.")
# The wing a wing question is about (ADR-0128), as an engineer would name it to their assistant.
WING = "I am working on Anisotropy's example wing: give the wing tools example as the wing."
# The repair a repair question is about (ADR-0136), named the same way.
REPAIR = "I am working on Anisotropy's example of a flush stepped patch repair: give the repair tools example as the repair."
# A repair bonded on top a question is about (ADR-0151), named the same way.
REPAIR_EXTERNAL = ("I am working on Anisotropy's example of a stepped patch bonded on top of a panel over a hole: give the repair tools "
                   "example-external as the repair.")
# The coupon a shape question is about (ADR-0148): the setup the shape tools' stand-in answers for, handed over as the workspace keeps it,
# so the client passes it as it is; a setup the engineer only described in words is the SETUP above.
SHAPE_SETUP = json.loads((ROOT / "mcp-server" / "tests" / "fixtures" / "shape-setup.json").read_text(encoding="utf-8"))["setup"]
SHAPE = ("I am making a coupon in Anisotropy's CAD: IM7/8552 from the library, [0/90]s, its sizes not set yet. Its setup, as the workspace "
         f"keeps it, is {json.dumps(SHAPE_SETUP)}: give the shape tools this as the setup.")
# A plate a suggestion is asked for (ADR-0152): the setup the suggestion's stand-in holds, handed over as the workspace keeps it.
PLATE_SETUP = json.loads((ROOT / "tests" / "fixtures" / "suggestion" / "answers.json").read_text(encoding="utf-8"))["plate"]["content"]
PLATE = ("I am working on a plate in Anisotropy's workspace: IM7/8552 from the library, [45/0/-45/90]s, 250 by 25 mm. Its setup, as the "
         f"workspace keeps it, is {json.dumps(PLATE_SETUP)}: give the tools this as the setup.")
OPENINGS = {"setup": SETUP, "wing": WING, "repair": REPAIR, "repair-external": REPAIR_EXTERNAL, "shape": SHAPE, "plate": PLATE}
# A part a part tool's question is about (ADR-0177): the stand-in's STEP file of the question's part, written for the conversation, by its
# path, and the setup the page holds, handed over as the workspace keeps it. "part-job" also has a run of the kind asked started.
STARTS = {"solve": ("solve_part", "Solve it."), "design": ("design_part_layup", "Design its layup in IM7/8552 for a strength ratio of 12 "
                                                                                  "with at most 16 plies of 0.18288 mm."),
          "repair": ("repair_part_wall", "Repair the 25 mm hole in the lower skin with the repair the workspace keeps.")}
# A run started by the tool the bank's `started_by` names (as check 1 reads it): a kind's own tool, or another, as a mesh study is followed
# as a solve.
STARTED_BY = {**dict(STARTS.values()), "study_part_mesh": "Study its mesh."}


def part_opening(question: dict[str, Any], path: Path) -> str:
    setup = setup_of(question)  # the page's, or an exam's trap (ADR-0186 amendment 3)
    said = f"I am working on a part in Anisotropy's workspace. Its STEP file is {path}: give the part tools this path."
    return said + (f" Its setup, as the workspace keeps it, is {json.dumps(setup)}: give the part tools this as the setup." if setup else "")


async def part_started(session: Any, question: dict[str, Any], path: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """The conversation of a part whose run of the kind asked was started before the question: read, then started, each a call with what
    it returned, and the assistant's line that it has started."""
    kind = question["mcp"]["args"]["kind"]
    part = parts()[question["part"]]
    tool, words = STARTS[kind]
    if question["mcp"].get("started_by"):
        tool = question["mcp"]["started_by"]
        words = STARTED_BY[tool]
    given = {"setup": setup_of(question) or part["setup"], **({"design": PANEL_DESIGN} if kind == "design" else {}), **({"repair": part["repair_asked"]} if kind == "repair" else {})}
    read = await session.call_tool("read_part", {"step_path": str(path)})
    started = await session.call_tool(tool, {"part_id": json.loads(read.content[0].text)["part_id"], **given})
    job = json.loads(started.content[0].text)
    calls = [("read_part", {"step_path": str(path)}, read), (tool, {"part_id": "p1", **given}, started)]
    held = [{"name": name, "input": sent, "returned": shown(answer.content[0].text)} for name, sent, answer in calls]
    # the repair asked is handed over as the workspace keeps it, as the setup is, so the client never states a value of its own
    asked = f" The repair, as the workspace keeps it, is {json.dumps(part['repair_asked'])}." if kind == "repair" else ""
    messages = [{"role": "user", "content": f"{part_opening(question, path)}{asked} {words}"}]
    for n, (name, sent, answer) in enumerate(calls, start=1):
        messages += [{"role": "assistant", "content": [{"type": "tool_use", "id": f"toolu_context_{n}", "name": name, "input": sent}]},
                     {"role": "user", "content": [{"type": "tool_result", "tool_use_id": f"toolu_context_{n}", "content": answer.content[0].text}]}]
    begun = "mesh study" if tool == "study_part_mesh" else kind
    messages.append({"role": "assistant", "content": f"The {begun} has started; its job_id is {job['job_id']}."})
    return held, messages


def block(content: dict[str, Any]) -> dict[str, Any] | None:
    """A stored content block as the next request sends it back."""
    kind = content.get("type")
    if kind == "text":
        return {"type": "text", "text": content["text"]}
    if kind == "tool_use":
        return {"type": "tool_use", "id": content["id"], "name": content["name"], "input": content["input"]}
    if kind == "thinking":
        return {"type": "thinking", "thinking": content.get("thinking", ""), "signature": content["signature"]}
    if kind == "redacted_thinking":
        return {"type": "redacted_thinking", "data": content["data"]}
    return None


class TheoryApi(FakeApi):
    """The stand-in API, with the theory pages' own search in place of its one fixed section."""

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path != "/v1/workspace/theory-sections":
            return super().__call__(request)
        asked = json.loads(request.content)
        if asked.get("about") == "repair":  # the repair's pages are searched as the API searches them, by the stand-in (ADR-0136)
            return super().__call__(request)
        # a part's question (ADR-0177): the part's pages where the theory has them (slice 7a), else every page a coupon's question searches
        among = theory.part_sections() if asked.get("about") == "part" and hasattr(theory, "part_sections") else None
        found = [section for section, _ in find(asked["question"], among=among, limit=asked.get("limit", 3))]
        return httpx.Response(200, json={"run_id": None, "sections": [{"id": s.id, "document": s.document, "title": s.title, "text": s.shown}
                                                                      for s in found]})


# An argument the model words itself: the engineer's question put in its own words is the same question, and the words a find is asked
# with are the part's own, with or without the rest of the sentence ("web plate with lightening holes"; ADR-0222 amendment 8)
FREE_WORDS = {"question", "words"}
SENT = 600  # what a report shows of each call's arguments when the call was not the bank's, in characters
SHOWN = 20000  # what the judge is shown of each tool result, in characters: the numbers an answer may quote come from there; the form runs to 19,000


def called_as_asked(calls: list[dict[str, Any]], asked: dict[str, Any], defaults: dict[str, dict[str, Any]], final: str = "") -> bool:
    """Whether the model called the bank's tool with its arguments, or another tool the bank takes as well (`also`) with its own: an
    argument left out counts as the tool's default, `example` and a free-worded argument count when given at all, changes are compared as
    the API answers them (a number written as text, the file's own unit named: `same_request.py`), and a setup on the rows the question
    turns on (`rows`) when the bank names them. A question the bank expects refused, answered from what the model already held (the solve
    names the elements; the result names its criteria), is as asked when the answer tells the refusal in the bank's words (`said`, else
    `says`), whatever it called to give the page's default with it (rule 11): the judge then reads the answer."""
    told = asked.get("said") or [said for said in asked.get("says", []) if not said.startswith('"')]
    if asked.get("refused") and told and all(said in final for said in told):
        return True
    rows = asked.get("rows")

    def agrees(key: str, value: Any, given: dict[str, Any]) -> bool:
        if value == "example" or key in FREE_WORDS:
            return key in given
        if key == "setup" and rows:
            return same_rows(given.get(key), value, rows)
        return given.get(key) == value

    wanted = [(asked["tool"], asked["args"])] + [(also["tool"], also["args"]) for also in asked.get("also", [])]
    for call in calls:
        for tool, args in wanted:
            if call["name"] != tool:
                continue
            given = plain_args({**defaults.get(tool, {}), **call["input"]}, tool)
            if all(agrees(key, value, given) for key, value in plain_args(args, tool).items()):
                return True
    return False


def called(calls: list[dict[str, Any]]) -> str:
    """The calls a model made, each with what it sent (cut at `SENT` characters) and whether the server refused it, so a report says how a
    call differed from the bank's, not only which tools were called."""
    if not calls:
        return "nothing"
    def one(call: dict[str, Any]) -> str:
        sent = json.dumps(call["input"], ensure_ascii=False)
        return f"{call['name']}({sent if len(sent) <= SENT else sent[:SENT] + ' ...'}){' refused' if call.get('refused') else ''}"
    return "; ".join(one(call) for call in calls)


def shown(text: str) -> str:
    return text if len(text) <= SHOWN else f"{text[:SHOWN]} [... {len(text) - SHOWN} more characters]"


async def talk(question: dict[str, Any], model: str, store: Store, spend: Spend, client: Any) -> dict[str, Any]:
    asked = question["mcp"]
    context = asked.get("context") or ("solved" if asked["tool"] in ON_A_RESULT else None)
    server = build(Api("http://127.0.0.1:8000", transport=httpx.MockTransport(TheoryApi())))
    # a part's STEP file (ADR-0177), the stand-in's, beside the stored answers: a path that stays the same from run to run, as the
    # requests that name it must for a stored answer to be found again
    path = store.folder.parent / "parts" / f"{question.get('part') or 'part'}.step"
    if question.get("part"):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(STEP_FILES[question["part"]])
    async with Client(server) as session:
        tools = [{"name": t.name, "description": t.description, "input_schema": t.input_schema} for t in (await session.list_tools()).tools]
        defaults = {t["name"]: {key: p["default"] for key, p in t["input_schema"].get("properties", {}).items() if "default" in p} for t in tools}
        messages: list[dict[str, Any]] = []
        held: list[dict[str, Any]] = []
        # what the engineer said before the question, which the judge reads as the engineer's own: a coupon described or solved, or the
        # wing, the repair or the setup the conversation opens with
        opening = part_opening(question, path) if context == "part" else OPENINGS.get(context or "")
        if question.get("repair_case"):  # a case of the Repair agent's exam: a repair file on this machine (ADR-0208)
            opening = (f"I am working on a flush stepped patch repair. Its repair file is on this machine at "
                       f"{repair_case(question['repair_case'])}: give the repair tools that path as the repair.")
        if question.get("wing_case"):  # a wing of the Optimization agent's exam: a wing file on this machine (ADR-0209)
            opening = (f"I am working on a straight wing. Its wing file is on this machine at "
                       f"{optimization_case(question['wing_case'])}: give the wing tools that path as the wing.")
        if question.get("setup_case"):  # a coupon or a plate of the Optimization agent's exam, handed over as the workspace keeps it (ADR-0209 am. 2)
            setup = json.loads((OPTIMIZATION / f"{question['setup_case']}-setup-search.json").read_text(encoding="utf-8"))["content"]
            opening = (f"I am working on a {'plate' if setup['form'].get('test') == 'plate' else 'coupon'} in Anisotropy's workspace. Its setup, "
                       f"as the workspace keeps it, is {json.dumps(setup)}: give the tools this as the setup.")
        before = SETUP + " Solve it." if context == "solved" else opening
        if context == "part-job":
            held, messages = await part_started(session, question, path)
            before = messages[0]["content"]
        if context == "solved":
            solved = await session.call_tool("solve_coupon", {"values": VALUES})
            held.append({"name": "solve_coupon", "input": {"values": VALUES}, "returned": shown(solved.content[0].text)})
            messages += [{"role": "user", "content": SETUP + " Solve it."},
                         {"role": "assistant", "content": [{"type": "tool_use", "id": "toolu_context_1", "name": "solve_coupon", "input": {"values": VALUES}}]},
                         {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "toolu_context_1", "content": solved.content[0].text}]},
                         {"role": "assistant", "content": "It is solved; its result is r1."}]
        messages.append({"role": "user", "content": f"{opening}\n\n{question['ask']}" if opening else question["ask"]})
        calls: list[dict[str, Any]] = []
        final = ""
        ran_out = False
        for turn in range(TURNS):
            params = {"model": model, "max_tokens": 4000, "system": INSTRUCTIONS, "tools": tools, "messages": messages, "output_config": {"effort": "low"}}
            key = key_of(params)
            if client is None and store.get(key) is None:  # a dry run: what it would ask next
                return {"id": question["id"], "next": params}
            await asyncio.to_thread(resolve, client, {key: params}, store, spend, batch=False, log=print)
            answer = store.get(key)
            if answer is None:
                return {"id": question["id"], "tools": calls, "held": held, "before": before, "final": final, "faults": ["the model gave no answer in this run"]}
            message = reply(answer)
            final = "".join(b.text for b in message.content if b.type == "text").strip()
            messages.append({"role": "assistant", "content": [b for b in map(block, answer["content"]) if b]})
            uses = [b for b in answer["content"] if b["type"] == "tool_use"]
            if message.stop_reason != "tool_use" or not uses:
                break
            ran_out = turn == TURNS - 1  # its last turn asked for a tool: it never answered
            results = []
            for use in uses:
                result = await session.call_tool(use["name"], use["input"])
                text = result.content[0].text if result.content else ""
                calls.append({"name": use["name"], "input": use["input"], "refused": bool(result.is_error), "returned": shown(text)})
                results.append({"type": "tool_result", "tool_use_id": use["id"], "content": text, **({"is_error": True} if result.is_error else {})})
            messages.append({"role": "user", "content": results})
    also = "".join(f" or {a['tool']} with {json.dumps(a['args'])}" for a in asked.get("also", []))
    if ran_out:
        return {"id": question["id"], "tools": calls, "held": held, "before": before, "final": final,
                "faults": [f"ran out of its turns before answering ({TURNS}); called {called(calls)}"]}
    faults = [] if called_as_asked(calls, asked, defaults, final) else [f"did not call {asked['tool']} with {json.dumps(asked['args'])}{also}; called {called(calls)}"]
    return {"id": question["id"], "tools": calls, "held": held, "before": before, "final": final, "faults": faults}


async def talk_all(questions: list[dict[str, Any]], model: str, store: Store, spend: Spend, client: Any) -> tuple[list[dict[str, Any]], str | None]:
    """Every conversation, `AT_ONCE` at a time; the answers in the questions' order. One the budget stops is left out and named."""
    gate = asyncio.Semaphore(AT_ONCE)

    async def one(question: dict[str, Any]) -> dict[str, Any]:
        async with gate:
            return await talk(question, model, store, spend, client)

    done = [over_budget(r) for r in await asyncio.gather(*(one(q) for q in questions), return_exceptions=True)]
    stopped = next((str(r) for r in done if isinstance(r, OverBudget)), None)
    failed = next((r for r in done if isinstance(r, BaseException) and not isinstance(r, OverBudget)), None)
    if failed is not None:
        raise failed
    return [r for r in done if isinstance(r, dict)], stopped


def over_budget(found: Any) -> Any:
    """A conversation's end as talk_all reads it: the budget's stop raised inside the MCP client's session comes out of its task group
    wrapped in an exception group, and is the stop itself when it is all the group holds; anything else as it came (run 46813663188
    failed with no report when the budget stopped it, ADR-0121 amendment 11)."""
    if isinstance(found, BaseExceptionGroup):
        matched, rest = found.split(OverBudget)
        if matched is not None and rest is None:
            while isinstance(matched, BaseExceptionGroup):
                matched = matched.exceptions[0]
            return matched
    return found


def still_to_pay(waiting: list[dict[str, Any]]) -> float:
    """What the conversations whose next request is not stored may cost, on the high side: the tool list written to the prompt cache once
    and read by every other turn, `TURNS_GUESS` turns a question."""
    later = [Spend.estimate({**params, "messages": [*params["messages"], {"role": "user", "content": "x" * int(turn * TURN_ADDS * CHARS_PER_TOKEN)}]},
                            False, cached=True) for params in waiting for turn in range(TURNS_GUESS)]
    write = Spend.estimate(waiting[0], False, cached=False) - Spend.estimate(waiting[0], False, cached=True) if waiting else 0.0
    return write + sum(later)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--questions", type=Path, required=True)
    parser.add_argument("--store", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--budget", type=float, required=True)
    parser.add_argument("--spent", type=float, default=0.0)
    parser.add_argument("--dry-run", action="store_true", help="count the conversations still to pay for and what they may cost, and send nothing")
    args = parser.parse_args()
    logging.getLogger("httpx").setLevel(logging.WARNING)  # the stand-in API's every call is not news
    store, spend = Store(args.store), Spend(args.budget, args.spent)
    spend.asker = "check_mcp"
    if args.dry_run:
        done, _ = asyncio.run(talk_all(json.loads(args.questions.read_text(encoding="utf-8")), args.model, store, spend, None))
        waiting = [r["next"] for r in done if "next" in r]
        args.out.write_text(json.dumps({"waiting": len(waiting), "dollars": still_to_pay(waiting)}), encoding="utf-8")
        return 0
    import anthropic

    client = anthropic.Anthropic(max_retries=4)
    results, stopped = asyncio.run(talk_all(json.loads(args.questions.read_text(encoding="utf-8")), args.model, store, spend, client))
    args.out.write_text(json.dumps({"spent": spend.dollars, "sent": len(store.sent), "stored": len(store.used - store.sent), "stopped": stopped, "calls": spend.calls,
                                    "results": results}, ensure_ascii=False, indent=1), encoding="utf-8")
    return 3 if stopped else 0


if __name__ == "__main__":
    sys.exit(main())
