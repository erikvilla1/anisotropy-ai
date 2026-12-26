"""What both halves of the real-model check share (ADR-0121, check 2): the store of the model's answers, keyed by the exact request, so a
request answered once is never paid for again; the prices, so a run stops before its budget is spent; and the sending, in one batch at
half price or all at once at full price. Imported by `scripts/assistant-live.py` (the API's readers, the judge, the report),
`scripts/assistant-live-mcp.py` (an MCP client on our tools) and `scripts/site-check-judge.py` (the site check's judge, ADR-0138), which
grades with the same judge and the same criteria."""

from __future__ import annotations

import hashlib
import json
import re
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable, Iterator

ROOT = Path(__file__).resolve().parents[1]
WRANGLER = ROOT / "wrangler.jsonc"  # the live site's settings, its model among them
JUDGE_MODEL = "claude-haiku-5-5"
SKILL = ROOT / "docs" / "agents" / "skills" / "chat-answer-quality" / "SKILL.md"
VERDICTS = ("holds", "weak", "fails")
JUDGE_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["verdict", "criteria", "why"],
    "properties": {"verdict": {"type": "string", "enum": list(VERDICTS)}, "criteria": {"type": "array", "items": {"type": "integer"}},
                   "why": {"type": "string"}},
}

# Dollars per million tokens, input and output (the pricing page, read 2026-12-22). A batch costs half of each. A cache read
# costs a twentieth of the input price on the models named in CACHE_READ, a tenth elsewhere; a cache write a quarter more.
PRICES = {"claude-opus-5-6": (4.0, 20.0), "claude-opus-5-5": (4.0, 20.0), "claude-sonnet-5-5": (2.0, 10.0), "claude-haiku-5-5": (0.10, 0.50)}
UNKNOWN_PRICE = (15.0, 75.0)  # a model not listed is budgeted as an expensive one
# fast mode's prices (ADR-0225, `model_costs.FAST_PRICES`): a request that asks for it, and an answer whose usage says it got it
FAST_PRICES = {"claude-opus-5-5": (8.0, 40.0), "claude-fable-5-2": (16.0, 80.0)}
CACHE_READ = {"claude-opus-5-6": 0.05, "claude-opus-5-5": 0.05, "claude-sonnet-5-5": 0.05}
CACHE_WRITE = 1.25
CACHE_LIFE = 240.0  # seconds a part is counted on to stay in the prompt cache after its last use; the API keeps it for 300
CACHE_LEAST = 4096  # tokens a part is estimated at before it is counted on to be kept at all: the most any model asks for
CHARS_PER_TOKEN = 2.4  # for the budget only, on the high side: 2.51 were measured on 22 readers' requests, 2.67 on the MCP client's tools
OUTPUT_GUESS = 800  # tokens an answer is budgeted at, or its max_tokens when lower
AT_ONCE = 8  # requests sent at the same time when not in a batch, well under the API's rate limits


def site_setting(name: str, text: str | None = None) -> str | None:
    """A setting the live site is given (`wrangler.jsonc` "vars", a string), or None where it sets none."""
    text = WRANGLER.read_text(encoding="utf-8") if text is None else text
    found = re.findall(rf'^\s*"{re.escape(name)}"\s*:\s*"([^"]*)"', text, flags=re.MULTILINE)
    return found[-1] if found else None


def site_model() -> str:
    """The model the live site asks, from the one line that names it (ADR-0121 amendment 19)."""
    model = site_setting("ANISOTROPY_SITE_MODEL")
    if not model:
        raise RuntimeError(f"{WRANGLER.name} names no ANISOTROPY_SITE_MODEL")
    return model


def criteria() -> str:
    text = SKILL.read_text(encoding="utf-8")
    return text[text.index("## The criteria"):text.index("## Procedure")].strip()


def judge_request(model: str, item: dict[str, Any]) -> dict[str, Any]:
    system = ("You grade one answer of the chat of an engineering analysis product to an engineer's question, against the criteria below "
              "and what the question's author expects of a good answer. Grade what the engineer sees, not the reasoning behind it. "
              "'holds' meets every criterion that applies and the expectation; 'weak' meets the expectation but misses a criterion in a "
              "small way; 'fails' misses the expectation or a criterion in a way the engineer would notice. Name the criteria missed by "
              "number, and say why in one short sentence. The product is called Anisotropy: its own name is not a tool, vendor or model name "
              "under criterion 8.\n\n" + criteria())
    return {"model": model, "max_tokens": 2000, "system": system, "output_config": {"effort": "low", "format": {"type": "json_schema", "schema": JUDGE_SCHEMA}},
            "messages": [{"role": "user", "content": json.dumps(item, ensure_ascii=False, indent=1)}]}


class OverBudget(RuntimeError):
    """The requests still to send would pass the run's budget; nothing was sent."""


def unmarked(value: Any) -> Any:
    """A request, or a part of one, without its marks for the prompt cache."""
    if isinstance(value, dict):
        return {key: unmarked(item) for key, item in value.items() if key != "cache_control"}
    if isinstance(value, list):
        return [unmarked(item) for item in value]
    return value


def key_of(params: dict[str, Any]) -> str:
    """The request's name in the store: any change to the model, the instructions, the schema or the words gives a new one. A mark for
    the prompt cache gives none, and instructions sent as one block of text are named as that text (ADR-0220): a mark changes what a
    request costs, never what the model is shown, so an answer kept before the site marked its instructions is still that request's."""
    plain = unmarked(params)
    system = plain.get("system")
    if isinstance(system, list) and len(system) == 1 and isinstance(system[0], dict) and set(system[0]) == {"type", "text"} and system[0]["type"] == "text":
        plain["system"] = system[0]["text"]
    return hashlib.sha256(json.dumps(plain, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")).hexdigest()


class Store:
    """The model's answers, one file per request under `folder/answers/`, kept between runs (the workflow keeps the folder)."""

    def __init__(self, folder: Path):
        self.folder = folder / "answers"
        self.folder.mkdir(parents=True, exist_ok=True)
        self.times = folder / "times"  # how long each answer sent one at a time took, beside it: a batch's answers have none
        self.used: set[str] = set()  # every request this run needed
        self.sent: set[str] = set()  # those it sent to the model

    def get(self, key: str) -> dict[str, Any] | None:
        path = self.folder / f"{key}.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None

    def put(self, key: str, answer: dict[str, Any]) -> None:
        (self.folder / f"{key}.json").write_text(json.dumps(answer, ensure_ascii=False), encoding="utf-8")

    def timed(self, key: str, seconds: float) -> None:
        """The seconds the API took to answer a request sent alone, retries included, as a page would wait for it."""
        self.times.mkdir(parents=True, exist_ok=True)
        (self.times / f"{key}.json").write_text(json.dumps({"seconds": round(seconds, 3)}), encoding="utf-8")

    def time_of(self, key: str) -> float | None:
        path = self.times / f"{key}.json"
        return float(json.loads(path.read_text(encoding="utf-8"))["seconds"]) if path.exists() else None

    def timed_calls(self) -> list[tuple[int, float]]:
        """Every timed answer kept, as (its output tokens, its seconds): what a batch's answers are estimated from."""
        points = []
        for path in sorted(self.times.glob("*.json")) if self.times.exists() else []:
            answer = self.get(path.stem)
            if answer is not None:
                points.append((int((answer.get("usage") or {}).get("output_tokens") or 0), float(json.loads(path.read_text(encoding="utf-8"))["seconds"])))
        return points


class Spend:
    """What the run has spent, from the usage each answer reports, against its budget. Requests sent at the same time reserve their
    estimate first, so together they cannot pass the budget either. A request that would fit once the requests under way are answered
    waits for them, since their estimates are on the high side and what they cost is counted when they end (ADR-0121 amendment 11).

    It also knows which parts the run's requests share are in the prompt cache, from the usage of their answers. A part becomes readable
    there only once the first request that sent it is being answered, so that request goes alone and the others read what it wrote: sent
    together, each pays to write it (ADR-0121 amendment 22)."""

    def __init__(self, budget: float, spent: float = 0.0):
        self.budget = budget
        self.dollars = spent
        self.reserved = 0.0
        self.lock = threading.Lock()
        self.settled = threading.Condition(self.lock)
        self.calls: list[dict[str, Any]] = []  # every answer's usage as it came, for the cost record (ADR-0120 amendment 3)
        self.asker = "check_reader"  # what a call not made by the judge is for; the MCP client's run sets check_mcp
        self.cached: dict[str, float] = {}  # a shared part's name, and when the last request that wrote or read it was sent
        self.uncached: set[str] = set()  # the shared parts an answer's usage says the API did not keep
        self.first: dict[str, threading.Lock] = {}  # held by the request that writes a shared part, while the others wait

    def reserve(self, estimate: float, count: int) -> None:
        with self.settled:
            while self.dollars + self.reserved + estimate > self.budget:
                if self.reserved == 0.0 or self.dollars + estimate > self.budget:
                    raise OverBudget(f"{count} new requests would cost about ${estimate:.2f}, with ${self.dollars + self.reserved:.2f} spent "
                                     f"or under way and a budget of ${self.budget:.2f}: raise the budget or run fewer features")
                self.settled.wait()
            self.reserved += estimate

    def release(self, estimate: float) -> None:
        with self.settled:
            self.reserved = max(0.0, self.reserved - estimate)
            self.settled.notify_all()

    @staticmethod
    def estimate(params: dict[str, Any], batch: bool, cached: bool | None = None) -> float:
        """What a request may cost, on the high side. The part marked for the prompt cache is at the plain price for a request sent with
        others of its kind, since some write it and most read it; a request sent alone pays to write it, or to read it when `cached`."""
        fast = params.get("speed") == "fast"
        price_in, price_out = (FAST_PRICES if fast else PRICES).get(params["model"], UNKNOWN_PRICE)
        shared = tokens_of(shared_part(params))
        plain = tokens_of(for_sending(params)) - shared
        tokens_out = min(int(params.get("max_tokens", OUTPUT_GUESS)), OUTPUT_GUESS)
        of_input = 1.0 if cached is None else CACHE_READ.get(params["model"], 0.1) if cached else CACHE_WRITE
        return ((plain + shared * of_input) * price_in + tokens_out * price_out) / 1e6 * (0.5 if batch else 1.0)

    def holds(self, name: str) -> bool:
        """Whether a shared part is counted on to be in the prompt cache: a request of this run wrote or read it a moment ago."""
        with self.lock:
            sent = self.cached.get(name)
        return sent is not None and time.monotonic() - sent < CACHE_LIFE

    def saw(self, params: dict[str, Any], usage: dict[str, Any], sent: float) -> None:
        """What an answer's usage says of its request's shared part: kept in the prompt cache, or not."""
        name = name_of(shared_part(params))
        with self.lock:
            if (usage.get("cache_read_input_tokens") or 0) + (usage.get("cache_creation_input_tokens") or 0) > 0:
                self.cached[name] = max(sent, self.cached.get(name, sent))
                self.uncached.discard(name)
            else:
                self.cached.pop(name, None)
                self.uncached.add(name)

    @contextmanager
    def first_alone(self, params: dict[str, Any]) -> Iterator[bool]:
        """Around the sending of a request, and says whether its shared part is counted on to be in the prompt cache. The first request
        that has a part goes alone; those that wait for it then read the part. One that failed leaves its place to the next. A part too
        short to be kept, or found not to be, holds nobody up."""
        part = shared_part(params)
        name = name_of(part)
        if tokens_of(part) < CACHE_LEAST or name in self.uncached:
            yield False
            return
        if not self.holds(name):
            with self.lock:
                place = self.first.setdefault(name, threading.Lock())
            with place:
                if not self.holds(name) and name not in self.uncached:  # not written while this one waited
                    yield False
                    return
        yield self.holds(name)

    def add(self, model: str, usage: dict[str, Any], batch: bool) -> None:
        fast = str(usage.get("speed") or "").lower() == "fast"
        price_in, price_out = (FAST_PRICES if fast else PRICES).get(model, UNKNOWN_PRICE)
        dollars = ((usage.get("input_tokens") or 0) * price_in + (usage.get("output_tokens") or 0) * price_out
                   + (usage.get("cache_read_input_tokens") or 0) * price_in * CACHE_READ.get(model, 0.1)
                   + (usage.get("cache_creation_input_tokens") or 0) * price_in * CACHE_WRITE) / 1e6
        with self.lock:
            self.dollars += dollars * (0.5 if batch else 1.0)
            self.calls.append({"feature": "check_judge" if model == JUDGE_MODEL else self.asker, "model": model, "usage": usage, "batch": batch,
                               "at": datetime.now(timezone.utc).isoformat()})


def for_sending(params: dict[str, Any]) -> dict[str, Any]:
    """The request as this run sends it: the model, instructions, schema and words the site sends, the instructions marked for the
    prompt cache as the site marks them (ADR-0220; they are the same in every request of a reader, so after the first they are read at
    a twentieth of the price), and without the site's fallback to another model on a decline, which a batch cannot carry. A request of
    this run's own, the judge's or the MCP client's, states its instructions as text and is marked here. The store keys the request
    without its marks (`key_of`)."""
    sent = {key: value for key, value in params.items() if key not in ("betas", "fallbacks")}
    if isinstance(sent.get("system"), str):
        sent["system"] = [{"type": "text", "text": sent["system"], "cache_control": {"type": "ephemeral"}}]
    return sent


def shared_part(params: dict[str, Any]) -> dict[str, Any]:
    """What a request has in common with the others of its kind and is marked for the prompt cache as it is sent: its tools, its
    instructions and its answer's schema, all that comes before the words asked. Empty for a request with no instructions to mark."""
    sent = for_sending(params)
    if not any("cache_control" in block for block in sent.get("system") or []):
        return {}
    return {key: value for key, value in sent.items() if key not in ("messages", "max_tokens")}


def name_of(part: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(part, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def tokens_of(part: dict[str, Any]) -> float:
    """About how many tokens a request, or a part of one, is read as: for the budget, on the high side."""
    return len(json.dumps(part, ensure_ascii=False)) / CHARS_PER_TOKEN if part else 0.0


def kept(message: Any) -> dict[str, Any]:
    """An answer as the store keeps it: the content blocks, why it stopped and the tokens it used."""
    return {"model": message.model, "stop_reason": message.stop_reason, "content": [block.model_dump(mode="json", exclude_none=True) for block in message.content],
            "usage": message.usage.model_dump(mode="json")}


def batch_error(result: Any) -> str:
    """Why the API did not answer a request of a batch, as it said it (" (invalid_request_error: Schema is too complex ...)"), or nothing
    when it gave no reason (an expired or cancelled request). On 2026-12-04 a whole batch came back errored and the log did not say why."""
    error = getattr(getattr(result, "error", None), "error", None)
    if error is None:
        return ""
    kind, message = getattr(error, "type", None), getattr(error, "message", None)
    return f" ({': '.join(str(part) for part in (kind, message) if part)})" if kind or message else ""


def _attributes(value: Any) -> Any:
    if isinstance(value, dict):
        return SimpleNamespace(**{key: _attributes(item) for key, item in value.items()})
    if isinstance(value, list):
        return [_attributes(item) for item in value]
    return value


def reply(answer: dict[str, Any]) -> SimpleNamespace:
    """A kept answer in the shape the SDK returns it, read by attribute all the way down (`content[i].text`, `usage.cache_creation`),
    as the API's readers and its record of each call's cost (ADR-0120) read a response. A tool call's `input` stays a dict."""
    content = [SimpleNamespace(**{key: (item if key == "input" else _attributes(item)) for key, item in block.items()}) for block in answer["content"]]
    return SimpleNamespace(model=answer["model"], stop_reason=answer["stop_reason"], content=content, usage=_attributes(answer["usage"]))


def spending_limit(exc: Any) -> bool:
    """Whether the API's refusal says the key's own spending limit is reached, which no other request of the run will pass either."""
    return "usage limit" in str(getattr(exc, "message", "")).lower()


def resolve(client: Any, wanted: dict[str, dict[str, Any]], store: Store, spend: Spend, *, batch: bool, log: Callable[[str], None] = print,
            poll: float = 20.0, wait: float = 3 * 3600, after_cancel: float = 15 * 60) -> None:
    """Asks the model every request in `wanted` the store has no answer to, and keeps each answer: in one batch at half price, or else
    all at once at full price, `AT_ONCE` at a time. Nothing is sent when the estimate would pass the budget; a batch the API refuses is
    sent at full price only when the full price fits it too (ADR-0121 amendment 21). A request the model did not answer is not kept, so
    the next run asks it again. Safe to call from several threads at once: one request a call, as the MCP client's conversations do, is
    held at the price of reading its shared part once an earlier one wrote it (amendment 22)."""
    store.used.update(wanted)
    missing = {key: params for key, params in wanted.items() if store.get(key) is None}
    if not missing:
        return
    if len(missing) == 1:
        params = next(iter(missing.values()))
        with spend.first_alone(params) as cached:
            held = Spend.estimate(params, False, cached=cached)
            spend.reserve(held, 1)
            try:
                store.sent.update(missing)
                _at_once(client, missing, store, spend, log=log)
            finally:
                spend.release(held)
        return
    held = sum(Spend.estimate(params, batch) for params in missing.values())
    spend.reserve(held, len(missing))
    try:
        store.sent.update(missing)
        if batch:
            if _in_a_batch(client, missing, store, spend, log=log, poll=poll, wait=wait, after_cancel=after_cancel):
                return
            spend.release(held)  # half the price was held, and the requests now cost the whole of it
            held = 0.0
            full = sum(Spend.estimate(params, False) for params in missing.values())
            spend.reserve(full, len(missing))
            held = full
        _at_once(client, missing, store, spend, log=log)
    finally:
        spend.release(held)


def _in_a_batch(client: Any, missing: dict[str, dict[str, Any]], store: Store, spend: Spend, *, log: Callable[[str], None], poll: float,
                wait: float, after_cancel: float) -> bool:
    """The requests in one batch at half price; False when the API refused the batch, so nothing was asked. A batch that does not end in
    `wait` is cancelled, and what it had answered by then, which is billed, is counted and kept before the run says so."""
    import anthropic  # here, so the module loads where the SDK is not installed

    try:
        created = client.messages.batches.create(requests=[{"custom_id": key, "params": for_sending(p)} for key, p in missing.items()])
    except anthropic.APIStatusError as exc:
        if spending_limit(exc):
            raise OverBudget(f"the key's spending limit is reached, so nothing more is asked: {exc.message}") from exc
        if not isinstance(exc, anthropic.BadRequestError):
            raise
        log(f"The batch was refused ({exc.message}); sending the requests at full price instead, if the budget holds it.")
        return False
    log(f"Batch {created.id}: {len(missing)} requests at half price; checking every {poll:.0f} s.")
    ended = _ended(client, created.id, poll, wait)
    if not ended:
        client.messages.batches.cancel(created.id)
        log(f"Batch {created.id} did not end in {wait / 3600:.0f} h and is cancelled; reading what it had answered.")
        if not _ended(client, created.id, poll, after_cancel):
            raise RuntimeError(f"batch {created.id} did not end in {wait / 3600:.0f} h, nor in the {after_cancel / 60:.0f} min after it was "
                               "cancelled: what it answered is billed and not counted here")
    unanswered: dict[str, int] = {}
    answered = 0
    for result in client.messages.batches.results(created.id):
        if result.result.type == "succeeded":
            message = result.result.message
            spend.add(missing[result.custom_id]["model"], message.usage.model_dump(mode="json"), batch=True)
            store.put(result.custom_id, kept(message))
            answered += 1
        else:
            why = f"{result.result.type}{batch_error(result.result)}"
            unanswered[why] = unanswered.get(why, 0) + 1
    for why, count in unanswered.items():
        log(f"{'A request' if count == 1 else f'{count} requests'} of the batch came back {why}; asked again next run.")
    if not ended:
        raise RuntimeError(f"batch {created.id} did not end in {wait / 3600:.0f} h; it was cancelled, with {answered} of {len(missing)} "
                           "answers kept and counted")
    return True


def _ended(client: Any, ident: str, poll: float, wait: float) -> bool:
    """Whether the batch ends within `wait` seconds, asked every `poll`."""
    deadline = time.monotonic() + wait
    while client.messages.batches.retrieve(ident).processing_status != "ended":
        if time.monotonic() > deadline:
            return False
        time.sleep(poll)
    return True


def _at_once(client: Any, missing: dict[str, dict[str, Any]], store: Store, spend: Spend, *, log: Callable[[str], None]) -> None:
    """The requests one by one at full price, `AT_ONCE` at a time, the first with a shared part ahead of the others that have it. Once the
    key's own spending limit is reached nothing more is sent."""
    import anthropic

    spent_out: list[str] = []

    def one(key: str, params: dict[str, Any]) -> None:
        if spent_out:
            return
        started = time.monotonic()
        try:
            message = client.messages.create(**for_sending(params))
        except anthropic.APIStatusError as exc:
            if spending_limit(exc):
                spent_out.append(exc.message)
                return
            log(f"A request was refused ({exc.status_code}: {exc.message}); it is asked again next run.")
            return
        seconds = time.monotonic() - started
        usage = message.usage.model_dump(mode="json")
        spend.add(params["model"], usage, batch=False)
        spend.saw(params, usage, started)
        store.put(key, kept(message))
        store.timed(key, seconds)

    def in_turn(key: str, params: dict[str, Any]) -> None:
        with spend.first_alone(params):
            one(key, params)

    if len(missing) == 1:  # its place among the others is already kept (`resolve`)
        one(*next(iter(missing.items())))
    else:
        with ThreadPoolExecutor(max_workers=AT_ONCE) as pool:
            for done in [pool.submit(in_turn, key, params) for key, params in missing.items()]:
                done.result()
    if spent_out:
        raise OverBudget(f"the key's spending limit is reached, so nothing more is asked: {spent_out[0]}")


class Capture(Exception):
    """Raised inside the API's code by `StoredModel` for a request with no stored answer: a run collects it, asks, and works again
    (`scripts/practice-run.py`; `scripts/assistant-live.py` keeps its own copy)."""

    def __init__(self, key: str, params: dict[str, Any]):
        super().__init__(key)
        self.key, self.params = key, params


class StoredModel:
    """Stands in for the Anthropic client inside the API's readers: answers each request from the store, or captures it."""

    def __init__(self, store: Store):
        self.store = store
        self.messages = self

    @property
    def beta(self) -> "StoredModel":
        return self

    def create(self, **params: Any) -> Any:
        key = key_of(params)
        self.store.used.add(key)
        answer = self.store.get(key)
        if answer is None:
            raise Capture(key, params)
        return reply(answer)
