#!/usr/bin/env python3
"""Writes the answers the bonded joint's page (ADR-0184) is tested with: the engine's answer to the page's example joint
(lib/joint-example.json) as the API gives it (POST /v1/joints/analyze, with no run id), under its load and with no load.

    uv run --project engine python scripts/joint-fixtures.py

`api/tests/test_joints_api.py` checks that the API answers what this script writes."""

import json
from importlib.metadata import version
from pathlib import Path

from anisotropy_engine.joint import joint_from_dict, joint_report

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "lib" / "joint-example.json"
OUT = ROOT / "tests" / "fixtures" / "joint"


def answer(joint: dict) -> dict:
    """The API's answer to a joint, with no run id."""
    return {"run_id": None, "engine_version": version("anisotropy-engine"), "joint": joint, "report": joint_report(joint_from_dict(joint))}


# the places the page asks the engine for, one question at a time (ADR-0184 amendment 4): a step's middle, and a distance in another unit
PLACES = {"example-at": [{"step": 2, "fraction": 0.5}], "example-at-x": [{"x": 0.5, "unit": "in"}]}

# a second adhesive on the same joint, so the page shows every adhesive's forces and steps' loads side by side (ADR-0184 amendment 5)
SECOND_ADHESIVE = {"name": "paste adhesive", "shear_modulus": 1100, "thickness": 0.25, "shear_strength": 30}


def fixtures() -> dict[str, dict]:
    """Each fixture's name and its answer: the example under its load, the example with no load (each adhesive at its limit), the
    example with a place asked for (`PLACES`), and the example with a second adhesive (`SECOND_ADHESIVE`)."""
    joint = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    unloaded = {key: value for key, value in joint.items() if key != "applied"}
    asked = {name: answer({**joint, "stations": {**joint.get("stations", {}), "at": at}}) for name, at in PLACES.items()}
    two = answer({**joint, "adhesives": [*joint["adhesives"], SECOND_ADHESIVE]})
    return {"example-answer": answer(joint), "example-limit": answer(unloaded), **asked, "example-two-adhesives": two}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, body in fixtures().items():
        (OUT / f"{name}.json").write_text(json.dumps(body, indent=1) + "\n", encoding="utf-8")
        print(f"wrote {OUT / name}.json")


if __name__ == "__main__":
    main()
