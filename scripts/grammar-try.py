"""Scratch experiment (not for main): which form of the part planner's per-tool step schema the API compiles, and what each writes.

Each variant is the part planner's own request on the speed probe's sentence with only the schema changed; one call each at standard
speed. A refused schema costs nothing. Prints seconds, output tokens and whether the planner's checks keep the plan."""

from __future__ import annotations

import copy
import importlib.util
import json
import sys
import time
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("speed_probe", ROOT / "scripts" / "speed-probe.py")
probe = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = probe
spec.loader.exec_module(probe)

from anisotropy_api import part_planner as pp  # noqa: E402


def defs_all(schema):
    """Every shape used by more than one tool written once in $defs."""
    s = copy.deepcopy(schema)
    shared = {}
    for choice in s["properties"]["steps"]["items"]["anyOf"]:
        for name, shape in choice["properties"]["args"]["properties"].items():
            if "$ref" in shape:
                continue
            shared.setdefault(name, shape)
            choice["properties"]["args"]["properties"][name] = {"$ref": f"#/$defs/{name}"}
    s["$defs"].update(shared)
    return s


def plain_ids(schema, quantities_too=False):
    """No part's ids in the grammar: walls, edges, material and zero_degrees as plain strings (the checks hold the ids)."""
    s = copy.deepcopy(schema)
    s["$defs"]["walls"] = {"type": "array", "items": {"type": "string"}}
    if "edges" in s["$defs"]:
        s["$defs"]["edges"] = {"type": "array", "items": {"type": "string"}}
    for choice in s["properties"]["steps"]["items"]["anyOf"]:
        props = choice["properties"]["args"]["properties"]
        for name in ("material", "zero_degrees"):
            if name in props:
                props[name] = {"type": "string"}
        if quantities_too and "quantities" in props:
            props["quantities"] = {"type": "array", "items": {"type": "object", "properties": {"what": {"type": "string"}, "text": {"type": "string"}},
                                                              "required": ["what", "text"], "additionalProperties": False}}
    return s


def no_enums(node):
    """Every enum but the tool's own a plain string."""
    if isinstance(node, dict):
        out = {k: no_enums(v) for k, v in node.items()}
        if "enum" in out and len(out["enum"]) > 1:
            del out["enum"]
        return out
    if isinstance(node, list):
        return [no_enums(v) for v in node]
    return node


def grouped(schema):
    """Tools with the same arguments in one choice, its tool one of them."""
    s = copy.deepcopy(schema)
    by = {}
    for choice in s["properties"]["steps"]["items"]["anyOf"]:
        key = json.dumps(choice["properties"]["args"], sort_keys=True)
        if key in by:
            by[key]["properties"]["tool"]["enum"].append(choice["properties"]["tool"]["enum"][0])
        else:
            by[key] = choice
    s["properties"]["steps"]["items"]["anyOf"] = list(by.values())
    return defs_all(s)


def first(schema, k):
    """The per-tool choice cut to its first k tools: does the number of choices decide the grammar's size?"""
    s = copy.deepcopy(schema)
    s["properties"]["steps"]["items"]["anyOf"] = s["properties"]["steps"]["items"]["anyOf"][:k]
    return s


def by_tool_arrays(schema):
    """No union: one list per tool, in the tools' order, each step its own arguments, its place in the plan (n) and its quote."""
    s = copy.deepcopy(schema)
    lists = {}
    for choice in s["properties"]["steps"]["items"]["anyOf"]:
        tool = choice["properties"]["tool"]["enum"][0]
        args = choice["properties"]["args"]
        props = {"n": {"type": "integer"}, **args["properties"], "quote": {"type": "string"}}
        lists[tool] = {"type": "array", "items": {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}}
    s["properties"] = {**lists, **{k: v for k, v in s["properties"].items() if k != "steps"}}
    s["required"] = list(s["properties"])
    return s


RARE = ("layup", "zero_degrees", "criterion", "side", "distribution", "at", "target", "most_plies", "angles")


def nested(schema):
    """One arguments object as before, its rarely used arguments in one group that is null on most steps."""
    s = copy.deepcopy(schema)
    shapes = {}
    for choice in s["properties"]["steps"]["items"]["anyOf"]:
        shapes.update(choice["properties"]["args"]["properties"])
    common = {n: ({"anyOf": [v, {"type": "null"}]} if n not in ("quantities",) else v) for n, v in shapes.items() if n not in RARE}
    more = {"type": "object", "properties": {n: shapes[n] for n in RARE if n in shapes}, "required": [n for n in RARE if n in shapes],
            "additionalProperties": False}
    args = {"type": "object", "properties": {**common, "more": {"anyOf": [more, {"type": "null"}]}},
            "required": [*common, "more"], "additionalProperties": False}
    tools = [c["properties"]["tool"]["enum"][0] for c in s["properties"]["steps"]["items"]["anyOf"]]
    s["properties"]["steps"]["items"] = {"type": "object", "properties": {"tool": {"type": "string", "enum": tools}, "args": args,
                                                                          "quote": {"type": "string"}},
                                         "required": ["tool", "args", "quote"], "additionalProperties": False}
    return s


def main() -> int:
    import anthropic

    wanted, checks = probe.requested(probe.SENTENCE, "skin-panel-surface")
    base = wanted["plan_steps"]
    schema = base["output_config"]["format"]["schema"]
    print("branches", len(schema["properties"]["steps"]["items"]["anyOf"]), "schema chars", len(json.dumps(schema)))
    variants = {"first_2": first(schema, 2), "first_4": first(schema, 4), "first_8": first(schema, 8), "first_12": first(schema, 12),
                "by_tool_arrays": by_tool_arrays(schema), "nested": nested(schema)}
    compile_only = "--real" not in sys.argv  # a tiny request: only whether the API compiles the schema, for about a cent
    client = anthropic.Anthropic(max_retries=0)
    spent, spend = Decimal(0), []
    out = ROOT / "speed-probe"
    out.mkdir(exist_ok=True)
    for name, variant in variants.items():
        if spent > Decimal("0.35"):
            print("budget reached")
            break
        params = copy.deepcopy(base)
        params["output_config"]["format"]["schema"] = variant
        if compile_only:
            params.pop("system", None)
            params["messages"] = [{"role": "user", "content": "Plan nothing: no step, no question, nothing unread."}]
            params["max_tokens"] = 300
        started = time.monotonic()
        try:
            answer = client.beta.messages.create(**params)
        except anthropic.APIStatusError as exc:
            print(json.dumps({"variant": name, "chars": len(json.dumps(variant)), "error": f"{exc.status_code}: {exc.message[:200]}"}))
            continue
        seconds = time.monotonic() - started
        cost = probe.cost_of(params, answer.usage) or Decimal(0)
        spent += cost
        spend.append({"feature": "check_reader", "model": params["model"], "usage": answer.usage.model_dump(mode="json"), "batch": False,
                      "at": datetime.now(timezone.utc).isoformat()})
        print(json.dumps({"variant": name, "chars": len(json.dumps(variant)), "seconds": round(seconds, 2),
                          "output_tokens": answer.usage.output_tokens, "cost_usd": float(cost), **probe.written(answer, checks["plan_steps"])}))
        text = "".join(getattr(b, "text", "") for b in answer.content if getattr(b, "type", "") == "text")
        print("PLAN", name, text[:3000])
    print(f"Spent ${spent:.4f}")
    if spend:
        (out / "spend.json").write_text(json.dumps(spend) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
