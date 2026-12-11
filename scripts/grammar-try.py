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


def main() -> int:
    import anthropic

    wanted, checks = probe.requested(probe.SENTENCE, "skin-panel-surface")
    base = wanted["plan_steps"]
    schema = base["output_config"]["format"]["schema"]
    print("branches", len(schema["properties"]["steps"]["items"]["anyOf"]), "schema chars", len(json.dumps(schema)))
    variants = {"defs_all": defs_all(schema), "grouped": grouped(schema), "plain_ids": defs_all(plain_ids(schema)),
                "plain_ids_and_quantities": defs_all(plain_ids(schema, True)), "no_enums": no_enums(defs_all(schema))}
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
