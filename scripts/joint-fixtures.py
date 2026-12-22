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


# the example measured from its other end, with several positions asked at once (ADR-0184 amendment 12): each place of the answer
# carries the position the engineer's own axis gives it
OWN_AXIS = {"axis": {"from": "load_out"}, "at": [{"x": 0}, {"x": 9}, {"x": 21}]}


# the example with the shear strain its film takes past its elastic limit (ADR-0184 amendment 21): under its load, below the elastic
# limit; under one past it, where the film yields; and under one past the load it fails at
PLASTIC_STRAIN = 0.12
YIELDING = {"example-yields": 700, "example-past-failure": 5000}


def fixtures() -> dict[str, dict]:
    """Each fixture's name and its answer: the example under its load, the example with no load (each adhesive at its limit), the
    example with a place asked for (`PLACES`), the example with a second adhesive (`SECOND_ADHESIVE`), and the example measured from
    its other end with several positions asked (`OWN_AXIS`); and the example whose film yields, alone and beside a second (`YIELDING`)."""
    joint = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    unloaded = {key: value for key, value in joint.items() if key != "applied"}
    asked = {name: answer({**joint, "stations": {**joint.get("stations", {}), "at": at}}) for name, at in PLACES.items()}
    two = answer({**joint, "adhesives": [*joint["adhesives"], SECOND_ADHESIVE]})
    film = {**joint, "adhesives": [{**joint["adhesives"][0], "plastic_strain": PLASTIC_STRAIN}]}
    yields = {name: answer({**film, "applied": {**joint["applied"], "load": load}}) for name, load in YIELDING.items()}
    ductile = answer({**joint, "adhesives": [film["adhesives"][0], {**SECOND_ADHESIVE, "plastic_strain": 0.2}]})
    own = answer({**joint, "axis": OWN_AXIS["axis"], "stations": {**joint.get("stations", {}), "at": OWN_AXIS["at"]}})
    return {"example-answer": answer(joint), "example-limit": answer(unloaded), **asked, "example-two-adhesives": two, "example-own-axis": own,
            "example-ductile": answer(film), **yields, "example-two-ductile": ductile}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, body in fixtures().items():
        (OUT / f"{name}.json").write_text(json.dumps(body, indent=1) + "\n", encoding="utf-8")
        print(f"wrote {OUT / name}.json")


if __name__ == "__main__":
    main()
