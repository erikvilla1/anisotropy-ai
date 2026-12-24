"""A stated bonded joint's hand-worked answer checked by its solid model, as one command (ADR-0231 amendment 3).

    python -m anisotropy_fea.joint_check joint.json --out DIR --width 25 --poisson-load-in 0.3 --poisson-load-out 0.3 --poisson-adhesive 0.35

The joint is the table the hand calculation takes (`anisotropy_engine.joint`), as .json or .toml. What that table does not state
and a solid needs is stated here and never guessed (ADR-0003): the width modelled, in the table's length unit, and the three
Poisson's ratios. One adhesive is checked (`--adhesive`, counted from 1), under the load the table states or, with none, at that
adhesive's elastic limit load.

Three things are done, in this order, and the report (`joint-check.json` in the folder given) keeps each apart:

1. `hand_assumptions`: the solid under the hand calculation's own assumptions (`joint_solid.hand_check`) held to the hand
   answer. This is the check of the model itself: where it does not agree, nothing after it is read.
2. `solid`: the solid as stated, with its Poisson's ratios, its bending and its peel, solved on a series of meshes and judged
   by the one settle rule (`joint_settle.settle`): every value with whether it settled, and the bond's shear and peel along
   the joint on the finest mesh.
3. `beside`: the hand answer and the solid's, at both ends of every step and the points that divide each into four: the
   bond's shear by hand, the solid's mean shear through the bondline and across the width, and their difference as a share of
   the largest hand shear. This difference is not an error of either: it is what the hand calculation leaves out.

A double lap stated whole (`middle`, ADR-0184 amendment 34) is checked on half of it, as it is worked by hand, and every load given is
the whole joint's.

The report also holds the finest mesh as a picture's data (`view`, ADR-0231 amendment 5): the lattice's lines, each brick's place
on it by region and its mean stresses, and where the model is held and pulled.

Every value is in the table's own units. Ends with status 2 and a line `refused: ...` for a joint or a setting that cannot be
modelled, and with status 3 when the solver could not be run.
"""

from __future__ import annotations

import json
import sys
import tomllib
from pathlib import Path

import numpy as np
from anisotropy_engine.joint import joint_from_dict
from anisotropy_engine.repair.step_lap import elastic_limit_load, step_lap

from .calculix import find_ccx
from .joint_settle import settle
from .joint_solid import AGREES_WITHIN, BRICK_VALUES, REGIONS, BrickValues, SolidJoint, SolidJointError, hand_check, shear_at, solid_joint

REPORT = "joint-check.json"
REFUSED, STOPPED = 2, 3
PARTS = 4  # the places set beside the hand answer: both ends of every step and the points that divide each into this many
LEAVES_OUT = ("The hand calculation lets the adhesive only shear, the same through its thickness, and the adherends only stretch. The solid "
              "also bends under the load path's offset, peels the adhesive, narrows across its width, and lets the shear fall to nothing at the "
              "bond's free ends, so its shear peaks a little inside each step's end and not at it.")
NOT_AGREED = ("The solid under the hand calculation's own assumptions does not agree with the hand answer, so this model is not a check of it "
              "and its other values are not given.")


def check(table: dict, adhesive: int, width: float, poisson_load_in: float, poisson_load_out: float, poisson_adhesive: float, out: Path,
          meshes: int = 4, ccx: str | Path | None = None, **mesh) -> dict:
    """The report of the three steps for one adhesive (counted from 0), in the table's units."""
    joint = joint_from_dict(table)
    system = joint.system  # a double lap's unit of load is the whole joint's, on the half that is solved
    length, stress, force = system["length"][0], system["stress"][0], system["N"][0]
    for name, value in (("The width", width), ("The load-in adherend's Poisson's ratio", poisson_load_in),
                        ("The load-out adherend's Poisson's ratio", poisson_load_out), ("The adhesive's Poisson's ratio", poisson_adhesive)):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not value == value:
            raise SolidJointError(f"{name} must be a number, got {value!r}")
    if width <= 0:
        raise SolidJointError(f"The width must be greater than zero, got {width:g}")
    for name, value in (("load-in adherend's", poisson_load_in), ("load-out adherend's", poisson_load_out), ("adhesive's", poisson_adhesive)):
        if not 0 <= value < 0.5:
            raise SolidJointError(f"The {name} Poisson's ratio must be from 0 to less than 0.5, got {value:g}")
    if isinstance(adhesive, bool) or not isinstance(adhesive, int) or not 0 <= adhesive < len(joint.adhesives):
        raise SolidJointError(f"The joint states {len(joint.adhesives)} adhesive(s); adhesive {adhesive + 1 if isinstance(adhesive, int) else adhesive!r} "
                              "is not one of them")
    name, stated = joint.adhesives[adhesive]
    if joint.share is not None:
        raise SolidJointError("The joint states transverse shear moduli, and its hand answer is worked with them; the solid model's adherends shear by their modulus "
                              "and their Poisson's ratio, so it is no check of that answer. Leave them out to check the joint without them")
    if joint.change_k:
        raise SolidJointError("The joint states a temperature change, and its hand answer has it in; the solid model is worked at one temperature, so it is no check of "
                              "that answer. Leave it out to check the joint under its load alone")
    if joint.loading != "load":
        raise SolidJointError("The joint is loaded in shear in its plane; the solid model is a strip pulled along the joint, so it is no check of that "
                              "answer. State a load along the joint alone")
    at_limit = joint.load_n_per_m is None
    load = elastic_limit_load(step_lap(joint.steps, stated, 1.0)) if at_limit else joint.load_n_per_m
    if joint.yields[adhesive] and abs(load) > elastic_limit_load(step_lap(joint.steps, stated, 1.0)):
        raise SolidJointError("The load stated is past the adhesive's elastic limit and the hand answer has it yield; the solid model is elastic, so it "
                              "is no check of that answer. State a load up to the elastic limit, or none, and the joint is checked at the limit")
    lap = step_lap(joint.steps, stated, load)

    held = hand_check(joint, adhesive, out / "hand-assumptions", load_n_per_m=load, ccx=ccx)
    report: dict = {
        "units": {"force": system["N"][1], "stress": system["stress"][1], "length": system["length"][1]},
        **({} if joint.middle is None else {"middle": joint.middle, "bonds": joint.bonds}),
        "adhesive": {"number": adhesive + 1, "name": name},
        "load": load / force, "load_is": "the adhesive's elastic limit load" if at_limit else "the load stated",
        "stated": {"width": width, "poisson_load_in": poisson_load_in, "poisson_load_out": poisson_load_out, "poisson_adhesive": poisson_adhesive},
        "hand_assumptions": {
            "agrees": held["agrees"], "agrees_within": AGREES_WITHIN, "largest_shear_difference": held["largest_shear_difference"],
            "largest_force_difference": held["largest_force_difference"], "elements": sum(held["model"]["elements"].values()),
            "stations": [{"x": s["x"] / length, "step": s["step"], "hand": s["hand"] / stress, "solid": s["solid"] / stress, "difference": s["difference"]}
                         for s in held["stations"]],
            "forces": [{"x": f["x"] / length, "hand": f["hand"] / force, "solid": f["solid"] / force, "difference": f["difference"]} for f in held["forces"]],
        },
        "solid": None, "beside": None, "view": None, "leaves_out": LEAVES_OUT,
    }
    if not held["agrees"]:
        report["headline"] = NOT_AGREED
        return report

    model = solid_joint(joint, adhesive, load, width * length, poisson_load_in, poisson_load_out, poisson_adhesive,
                        **{"layers": 2, "across": 4, "end_size_m": stated.thickness_m, **mesh})
    study = settle(model, out / "solid", ccx=ccx, most=meshes)
    answer = study["answer"]
    scale = study["scale"]
    report["solid"] = {
        "settled": study["settled"], "inside_settled": study["inside_settled"], "near_ends_settled": study["near_ends_settled"],
        "points_settled": study["points_settled"], "capped": study["capped"], "words": study["words"],
        "meshes": [{"elements": m["elements"], "nodes": m["nodes"], "end_size": m["end_size"] / length, "largest": m["largest"] / length,
                    "through_adhesive": m["layers"], "across": m["across"], "seconds": round(m["seconds"], 1)} for m in study["meshes"]],
        "values": [{"name": key, "x": entry["x"] / length, "value": entry["value"] / stress, "on_each_mesh": [v / stress for v in entry["on_each_mesh"]],
                    "settled": entry["settled"], "left": entry["left"], "last_step": entry["last_step"]} for key, entry in study["values"].items()],
        "largest_mean_shear": scale / stress,
        "bond_carries_the_load_within": abs(abs(answer.carried) - abs(answer.load)) / abs(answer.load),
        "along": [{"x": c.x_m / length, "step": c.step, "shear": c.shear / stress, "peel": c.peel / stress} for c in answer.along],
    }
    largest_hand = max(abs(float(lap.shear(k, -step.length_m / 2 + step.length_m * i / PARTS))) for k, step in enumerate(lap.steps) for i in range(PARTS + 1))
    beside = []
    for k, step in enumerate(lap.steps):
        for i in range(0 if k == 0 else 1, PARTS + 1):
            x = float(lap.starts[k]) + step.length_m * i / PARTS
            hand = float(lap.shear(k, -step.length_m / 2 + step.length_m * i / PARTS))
            solid = shear_at(answer, x)
            beside.append({"x": x / length, "step": k + 1, "at": "start" if i == 0 else "end" if i == PARTS else "inside", "hand": hand / stress,
                           "solid": solid / stress, "difference": (solid - hand) / largest_hand})
    inside = [row for row in beside if row["at"] == "inside"]
    report["beside"] = {"largest_hand_shear": largest_hand / stress, "places": beside,
                        "largest_difference_inside": max(abs(row["difference"]) for row in inside),
                        "largest_difference": max(abs(row["difference"]) for row in beside)}
    report["view"] = view(model, answer.bricks, length, stress, mirrored=joint.middle is not None) if answer.bricks is not None else None
    report["headline"] = headline(report)
    return report


def _figures(values, figures: int = 4) -> list[float]:
    return [float(f"{value:.{figures - 1}e}") for value in values]


def view(model: SolidJoint, bricks: BrickValues, length: float, stress: float, mirrored: bool = False) -> dict:
    """The solved mesh as a picture's data, in the table's units: the lattice's lines along the joint (`xs`, from the joint's
    start), across the width (`ys`) and through the thickness (`zs`, from the load-out adherend's outer face); for each region
    its bricks as places on the lattice (`cells`: i, j, k in turn) and each brick's mean stresses to four figures, with the
    adhesive's shear strain; and `setup`:
    the end face held along the joint, the line held across the width, the face held through the thickness, and the end face
    pulled with its traction. Of a double lap it is the half that is solved, its heights measured from the middle plane of the
    adherend in its middle (`mirrored`), and the other half is the same turned over."""
    middle_first = model.held == "load_in"  # built turned: the load-in adherend's end is the one held, and the load-out one's the one pulled
    start, far = float(bricks.xs[0] / length), float(bricks.xs[-1] / length)
    parts = []
    for name in REGIONS:
        own = np.nonzero(bricks.region == name)[0]
        parts.append({"region": name, "cells": [int(v) for v in bricks.cell[own].ravel()],
                      **{key: _figures(bricks.values[own, column] / stress) for column, key in enumerate(BRICK_VALUES)}})
        if name == "adhesive":  # the shear strain the bond's shear stress stands for, by the adhesive's own shear modulus
            parts[-1]["shear_strain"] = _figures(bricks.values[own, BRICK_VALUES.index("shear")] / model.adhesive_shear_modulus)
    return {
        "xs": _figures(bricks.xs / length, 7), "ys": _figures(bricks.ys / length, 7), "zs": _figures(bricks.zs / length, 7), "parts": parts,
        **({"mirrored": True} if mirrored else {}),
        "setup": {"held": {"x": start if middle_first else far, "region": model.held}, "held_across": {"x": start if middle_first else far, "y": model.width_m / 2 / length},
                  "held_through": {"z": 0.0},
                  "pulled": {"x": far, "region": "load_out", "traction": model.load_n_per_m / model.steps[-1][1] / stress} if middle_first else
                            {"x": start, "region": "load_in", "traction": model.load_n_per_m / model.steps[0][3] / stress}},
    }


def headline(report: dict) -> str:
    """The check in one line: the model agrees with the hand answer under its assumptions, whether the solid's shear settled,
    and how far the solid's shear inside the steps is from the hand answer."""
    held, solid, beside = report["hand_assumptions"], report["solid"], report["beside"]
    settled = "has settled" if solid["settled"] else "has not settled everywhere"
    return (f"Under the hand calculation's assumptions the solid agrees with it within {100 * max(held['largest_shear_difference'], held['largest_force_difference']):.2g} %. "
            f"As stated, on {len(solid['meshes'])} meshes the bond's shear {settled}; inside the steps it differs from the hand answer by "
            f"{100 * beside['largest_difference_inside']:.2g} % of the largest hand shear at most.")


def main(argv: list[str] | None = None) -> int:
    """Check the joint in a file and write joint-check.json to the folder given, the check in one line as its `headline`."""
    import argparse

    parser = argparse.ArgumentParser(prog="python -m anisotropy_fea.joint_check",
                                     description="Check a bonded joint's hand-worked answer by its solid model in CalculiX (ADR-0231).")
    parser.add_argument("joint", type=Path, help="the joint: the table the hand calculation takes, as .json or .toml")
    parser.add_argument("--out", type=Path, required=True, help="folder for the decks, CalculiX's files and joint-check.json")
    parser.add_argument("--adhesive", type=int, default=1, help="which of the joint's adhesives, counted from 1 (default 1)")
    parser.add_argument("--width", type=float, required=True, help="the width modelled, in the table's length unit")
    parser.add_argument("--poisson-load-in", type=float, required=True)
    parser.add_argument("--poisson-load-out", type=float, required=True)
    parser.add_argument("--poisson-adhesive", type=float, required=True)
    parser.add_argument("--meshes", type=int, default=4, help="the most meshes the solid is solved on, from 3 to 6 (default 4)")
    args = parser.parse_args(argv)
    try:
        text = args.joint.read_text(encoding="utf-8")
        table = tomllib.loads(text) if args.joint.suffix == ".toml" else json.loads(text)
        if find_ccx() is None:
            print("stopped: CalculiX is not installed here", file=sys.stderr)
            return STOPPED
        args.out.mkdir(parents=True, exist_ok=True)
        try:
            report = check(table, args.adhesive - 1, args.width, args.poisson_load_in, args.poisson_load_out, args.poisson_adhesive, args.out, meshes=args.meshes)
        except SolidJointError as error:
            if str(error).startswith("CalculiX stopped"):
                print(f"stopped: {(str(error).splitlines() or ['CalculiX stopped'])[0]}", file=sys.stderr)
                return STOPPED
            raise
    except (ValueError, TypeError, KeyError, OSError) as error:  # SolidJointError is a ValueError; the engine refuses with ValueError
        print(f"refused: {(str(error).splitlines() or [type(error).__name__])[0]}")
        return REFUSED
    (args.out / REPORT).write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(report["headline"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
