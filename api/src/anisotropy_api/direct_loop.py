"""The AI's turns behind a direct answer (ADR-0248): it calls the solvers and the steps of `direct.Direct`, and ends with a reply code checks and writes.

`answer_directly` asks the model, runs the tools it calls, and asks again with what they gave, until `Direct.reply` takes its reply. The model's own words reach
nobody: the text of an answer is made by `Direct`, so a turn that writes a number in prose changes nothing. The limits are here and in no instruction: so many turns, so
many tool calls, so many seconds, and so many dollars. A turn's room to write is what the dollars left can pay for, so a question never costs more than its
limit by the prices of the list. Past any of them there is no answer, with why, and the caller goes on as it does today.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from decimal import Decimal
from functools import cache
from typing import Any, Protocol

from . import specialists
from .bolted_planner import PATH_WORDS as BOLTED_WORDS
from .direct import Answer, Direct, SOLVERS
from .direct_steps import STEPS, shown
from .joint_planner import PATH_WORDS as BONDED_WORDS
from .model_costs import PER_TOKEN, PRICES, ModelCall

AGENT, CALL, FEATURE = "direct", "answer", "direct_answer"
MODEL = "claude-opus-5-6"  # this route's own, whatever the site's is, unless the deployment names another for the feature
MAX_TURNS, MAX_CALLS, MAX_SECONDS = 8, 16, 90.0
MAX_USD = Decimal("0.11")
MAX_TOKENS, MIN_TOKENS = 6000, 1200  # the most a turn may write, and the least that is worth asking a turn for; the hidden thinking counts
CHARACTERS = 3  # to a token, fewer than the text here has: what a turn will read is priced on the high side
NOT_STATED = ("solid.", "symbol.", "bolt.holes")  # another tool's paths, or a joint's that stands: this route has none


class Turns(Protocol):
    def turn(self, feature: str, model: str, effort: str, system: str, tools: list[dict[str, Any]], messages: list[dict[str, Any]],
             max_tokens: int) -> tuple[Any | None, str | None, ModelCall | None]: ...


@dataclass(frozen=True)
class Asked:
    """What became of a question: its answer, or why there is none, with every turn that was billed and every tool called."""

    answer: Answer | None
    reason: str | None
    calls: tuple[ModelCall, ...]
    tools: tuple[dict[str, Any], ...]  # name, input and what it gave, in order
    version: str  # the words the AI was given

    @property
    def cost_usd(self) -> Decimal:
        return sum((call.cost_usd or Decimal(0) for call in self.calls), Decimal(0))


def _paths(words: dict[str, str]) -> str:
    return "\n".join(f"{path}: {what}" for path, what in words.items() if not path.startswith(NOT_STATED))


@cache
def system() -> str:
    """The agent's words, then the paths a call of `solve` may state."""
    return "\n\n".join([" ".join([specialists.agent(AGENT).words[CALL], specialists.rule("workings")]),
                        f"Paths of bonded_joint:\n{_paths(BONDED_WORDS)}", f"Paths of bolted_joint, where <plate> is inner, outer or all:\n{_paths(BOLTED_WORDS)}"])


def _object(properties: dict[str, Any]) -> dict[str, Any]:
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


def _list(properties: dict[str, Any]) -> dict[str, Any]:
    return {"type": "array", "items": _object(properties)}


@cache
def _tools() -> str:
    text = {"type": "string"}
    steps = "\n".join(f"{name}: {step.says} ({'; '.join(f'{key}, {words}' for key, words in step.takes.items())})" for name, step in STEPS.items())
    return json.dumps([
        {"name": "solve", "description": f"Works {' or '.join(SOLVERS.values())} from values of the message, and gives every result by its id.", "strict": True,
         "input_schema": _object({"kind": {"type": "string", "enum": list(SOLVERS)}, "stated": _list({"path": text, "value": text, "unit": text})})},
        {"name": "step", "description": f"One simple step on results and on numbers of the message. The steps, each with its inputs:\n{steps}", "strict": True,
         "input_schema": _object({"name": {"type": "string", "enum": list(STEPS)}, "given": _list({"input": text, "value": text})})},
        {"name": "reply", "description": "Ends the work: which results answer each thing the message asks. It is refused, with why, until every part is answered.", "strict": True,
         "input_schema": _object({"parts": _list({"quote": text, "rows": {"type": "array", "items": text}, "needs": text, "cannot": {"type": "boolean"}})})},
    ])


def tools() -> list[dict[str, Any]]:
    return json.loads(_tools())


def _said(found: dict[str, Any]) -> str:
    """What a call gave, as the AI reads it: a line for each result, in place of its record."""
    lines = [f"{row['id']} | {row['name']} | {row['value'] if isinstance(row['value'], str) else shown(row['value'], row.get('unit'))}" for row in found.get("rows") or []]
    rest = [f"{key}: {'; '.join(value) if isinstance(value, list) else value}" for key, value in found.items() if key != "rows"]
    return "\n".join([*rest, *lines])


def _run(direct: Direct, name: str, given: dict[str, Any]) -> tuple[Answer | None, str, bool]:
    """A tool called: the answer where it is a reply that stands, what the AI is told, and whether that is a refusal."""
    if name == "solve":
        found: Any = direct.solve(str(given.get("kind")), given.get("stated") or [])
    elif name == "step":
        entries = [one for one in given.get("given") or [] if str(one.get("value") or "").strip()]
        if len({one["input"] for one in entries}) < len(entries):
            found = {"refused": ["an input is given twice"]}
        else:
            found = direct.step(str(given.get("name")), {one["input"]: one["value"] for one in entries})
    elif name == "reply":
        found = direct.reply(given.get("parts") or [])
        if isinstance(found, Answer):
            return found, "", False
    else:
        found = {"refused": [f"{name!r} is no tool here"]}
    return None, _said(found), "refused" in found


def _room(left: Decimal, model: str, read: int, new: float) -> int:
    """How many tokens a turn may write on the dollars left, after what it reads: `read` tokens the provider kept, `new` ones it has not seen yet."""
    row = PRICES.get(model)
    if row is None:
        return 0
    _, write, _, kept, out = (Decimal(rate) / PER_TOKEN for rate in row)
    return min(MAX_TOKENS, int((left - read * kept - Decimal(new) * write) / out))


def answer_directly(asks: Turns, message: str, max_usd: Decimal = MAX_USD, calls: list[ModelCall] | None = None) -> Asked:
    """The message answered from the solvers, or why it is not, within the limits. Each billed turn goes into `calls`, the caller's own list where it gives one, as it
    is made, so that what was billed is known even where this ends in an error."""
    spec, words, offered, direct = specialists.agent(AGENT), system(), tools(), Direct(message)
    messages: list[dict[str, Any]] = [{"role": "user", "content": direct.text}]
    calls = [] if calls is None else calls
    ran: list[dict[str, Any]] = []
    began, spent, read, new = time.monotonic(), Decimal(0), 0, (len(words) + len(_tools()) + len(direct.text)) / CHARACTERS
    model = getattr(asks, "models", {}).get(FEATURE, MODEL)

    def ended(answer: Answer | None, reason: str | None) -> Asked:
        return Asked(answer, reason, tuple(calls), tuple(ran), spec.version)

    for _ in range(MAX_TURNS):
        if time.monotonic() - began > MAX_SECONDS:
            return ended(None, "the time for one question ran out")
        room = _room(max_usd - spent, model, read, new)
        if room < MIN_TOKENS:
            return ended(None, "the cost limit for one question is reached")
        response, refused, call = asks.turn(FEATURE, MODEL, spec.effort, words, offered, messages, room)
        if response is None:
            return ended(None, refused or "the model gave no answer")
        if call is not None:
            calls.append(call)
        if call is None or call.cost_usd is None:  # what it cost is not known, so no limit can be kept
            return ended(None, "the turn's cost is not known")
        spent += call.cost_usd
        read, new = call.input_tokens + call.cache_read_tokens + call.cache_write_tokens, call.output_tokens
        if response.stop_reason not in ("tool_use", "end_turn"):  # cut short, declined or out of its schema: none of its calls is run
            return ended(None, f"the model's turn ended early ({response.stop_reason})")
        messages.append({"role": "assistant", "content": response.content})
        results = []
        for block in response.content:
            if getattr(block, "type", "") != "tool_use":
                continue
            if len(ran) >= MAX_CALLS:
                return ended(None, "the most tool calls for one question is reached")
            given = block.input if isinstance(block.input, dict) else {}
            answer, told, wrong = _run(direct, block.name, given)
            ran.append({"name": block.name, "input": given, "gave": told or "the answer"})
            if answer is not None:
                return ended(answer, None)
            results.append({"type": "tool_result", "tool_use_id": block.id, "content": told, **({"is_error": True} if wrong else {})})
        messages.append({"role": "user", "content": results or "Nothing was called, and text reaches nobody. Call reply, or the tool it still needs."})
        new += len(json.dumps(messages[-1], ensure_ascii=False)) / CHARACTERS
    return ended(None, "the most turns for one question is reached")


__all__ = ["Asked", "answer_directly", "system", "tools"]
