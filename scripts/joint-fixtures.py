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


# the example with its laminates' in-plane shear moduli (ADR-0184 amendment 22): sheared alone, sheared and pulled at once, and pulled
# with one load held while the other is raised to the elastic limit, on laminates of other moduli whose bond yields first at one end
# under the pull and at the other in shear
SHEAR_MODULI = {"load_in": 12000, "load_out": 24000}
SHEARED = {"example-shear": {"applied": {"shear": 120}}, "example-both": {"applied": {"load": 250, "shear": 120}, "stations": {"at": [{"step": 2, "fraction": 0.5}]}},
           "example-held": {"applied": {"load": 250}, "held": [{"load_share": 0.25}, {"load_share": 0.85}]}}
# the example with its laminates' transverse shear moduli (ADR-0184 amendment 23), worked over a range of bondline thicknesses; and the
# range alone, on the example as it is
THROUGH, BONDLINES = {"load_in": 4000, "load_out": 3500}, {"from": 0.05, "to": 1}
# the example with laminates that differ, cooled from its cure (ADR-0184 amendment 24): under its load; with none and its film's plastic
# strain, so it is worked to the load it fails at each way; and cooled so far that the change alone takes the film past its elastic limit
EXPANSION, COOLED = {"load_in": 2e-6, "load_out": 9e-6}, {"cure": 120, "service": -20}
HELD_MODULI = {"load_in": 90000, "load_out": 45000}
# a double lap stated whole (ADR-0184 amendment 34): one plate between two, bonded on both faces, as it is first stated and with a longer
# overlap; and a double strap joint in two steps, whose load leaves through the middle
DOUBLE = {"units": "mm-MPa", "middle": "load_in", "adherends": {"load_in": {"name": "inner plate", "modulus": 70000}, "load_out": {"name": "outer plates", "modulus": 70000}},
          "steps": [{"length": 40, "load_in_thickness": 6, "load_out_thickness": 3}], "adhesives": [{"shear_modulus": 800, "thickness": 0.2, "shear_strength": 35}], "applied": {"load": 600}}
DOUBLES = {"double-lap": DOUBLE, "double-lap-longer": {**DOUBLE, "steps": [{**DOUBLE["steps"][0], "length": 50}]},
           "double-strap": {**DOUBLE, "middle": "load_out", "steps": [{"length": 15, "load_in_thickness": 3, "load_out_thickness": 4}, {"length": 15, "load_in_thickness": 1.5, "load_out_thickness": 8}]}}


def fixtures() -> dict[str, dict]:
    """Each fixture's name and its answer: the example under its load, the example with no load (each adhesive at its limit), the
    example with a place asked for (`PLACES`), the example with a second adhesive (`SECOND_ADHESIVE`), and the example measured from
    its other end with several positions asked (`OWN_AXIS`); and the example whose film yields, alone and beside a second (`YIELDING`); and the example sheared in
    its plane (`SHEARED`), or through its adherends' thickness and over a range of bondlines (`THROUGH`, `BONDLINES`), or cooled from its cure (`COOLED`); and double
    laps stated whole (`DOUBLES`)."""
    joint = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    unloaded = {key: value for key, value in joint.items() if key != "applied"}
    asked = {name: answer({**joint, "stations": {**joint.get("stations", {}), "at": at}}) for name, at in PLACES.items()}
    two = answer({**joint, "adhesives": [*joint["adhesives"], SECOND_ADHESIVE]})
    film = {**joint, "adhesives": [{**joint["adhesives"][0], "plastic_strain": PLASTIC_STRAIN}]}
    yields = {name: answer({**film, "applied": {**joint["applied"], "load": load}}) for name, load in YIELDING.items()}
    ductile = answer({**joint, "adhesives": [film["adhesives"][0], {**SECOND_ADHESIVE, "plastic_strain": 0.2}]})
    own = answer({**joint, "axis": OWN_AXIS["axis"], "stations": {**joint.get("stations", {}), "at": OWN_AXIS["at"]}})
    turned = {side: {**row, "shear_modulus": SHEAR_MODULI[side]} for side, row in joint["adherends"].items()}
    sheared = {name: answer({**unloaded, "adherends": turned, **loads}) for name, loads in SHEARED.items() if name != "example-held"}
    other = {side: {**row, "modulus": HELD_MODULI[side]} for side, row in turned.items()}
    sheared["example-held"] = answer({**unloaded, "adherends": other, **SHEARED["example-held"]})
    thick = {side: {**row, "transverse_shear_modulus": THROUGH[side]} for side, row in joint["adherends"].items()}
    sheared |= {"example-transverse": answer({**joint, "adherends": thick, "bondline": BONDLINES}), "example-bondlines": answer({**joint, "bondline": BONDLINES})}
    laid = {**unloaded, "adherends": {side: {**row, "modulus": HELD_MODULI[side], "thermal_expansion": EXPANSION[side]} for side, row in joint["adherends"].items()}}
    sheared |= {"example-cooled": answer({**laid, "applied": joint["applied"], "temperature": COOLED}),
                "example-cooled-alone": answer({**laid, "adhesives": film["adhesives"], "temperature": COOLED}),
                "example-cooled-past": answer({**laid, "applied": joint["applied"], "temperature": {"change": -600}})}
    return {"example-answer": answer(joint), "example-limit": answer(unloaded), **asked, "example-two-adhesives": two, "example-own-axis": own,
            "example-ductile": answer(film), **yields, "example-two-ductile": ductile, **sheared, **{name: answer(whole) for name, whole in DOUBLES.items()}}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, body in fixtures().items():
        (OUT / f"{name}.json").write_text(json.dumps(body, indent=1) + "\n", encoding="utf-8")
        print(f"wrote {OUT / name}.json")


if __name__ == "__main__":
    main()
