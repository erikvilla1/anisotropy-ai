"""What the API's structured outputs take of a schema (https://platform.claude.com/docs/en/build-with-claude/structured-outputs,
"Schema complexity limits"): at most 16 parameters whose type is a union (`anyOf`, or a list of types) and at most 24 optional
parameters (not listed in their object's `required`), each summed over the whole schema. Past either, the API refuses every request
that carries the schema, so a planner that crosses one answers nothing at all (PR #344's first Assistant check: 17 unions, every
request errored)."""

from __future__ import annotations

from typing import Any

MOST_UNIONS = 16
MOST_OPTIONAL = 24


def unions(schema: Any, path: str = "") -> list[str]:
    """The paths of the parameters whose type is a union."""
    found: list[str] = []
    if isinstance(schema, dict):
        if "anyOf" in schema or isinstance(schema.get("type"), list):
            found.append(path or "/")
        for key, value in schema.items():
            found += unions(value, f"{path}/{key}")
    elif isinstance(schema, list):
        for index, value in enumerate(schema):
            found += unions(value, f"{path}[{index}]")
    return found


def optional(schema: Any, path: str = "") -> list[str]:
    """The paths of the parameters an object lists in its properties and not in its `required`."""
    found: list[str] = []
    if isinstance(schema, dict):
        properties = schema.get("properties")
        if isinstance(properties, dict):
            required = set(schema.get("required", []))
            found += [f"{path}/{name}" for name in properties if name not in required]
        for key, value in schema.items():
            found += optional(value, f"{path}/{key}")
    elif isinstance(schema, list):
        for index, value in enumerate(schema):
            found += optional(value, f"{path}[{index}]")
    return found


def assert_within_limits(schema: dict) -> None:
    taken = unions(schema)
    assert len(taken) <= MOST_UNIONS, f"{len(taken)} parameters of a union type, and the API takes {MOST_UNIONS}: {taken}"
    left = optional(schema)
    assert len(left) <= MOST_OPTIONAL, f"{len(left)} optional parameters, and the API takes {MOST_OPTIONAL}: {left}"
