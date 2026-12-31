"""A solved slice's answer at another load, scaled from the solve (ADR-0132 amendment 5).

A repair's slice held flat is solved in its elastic state with small movements and every support fixed, so each force, stress
and strain goes with the load: at `f` times the load each is `f` times as large, each strength ratio is divided by `f`, and a load
at which something reaches its limit stays where it is. `scaled_report` applies that to the report `repair_model.slice_report`
writes, number by number, and refuses a slice it does not hold for: a strip gripped at its ends stiffens as it is pulled
(ADR-0195). A load turned from a pull into a push is refused too, since a ply's strengths differ between the two.

It reads the report alone, so it needs neither the solver nor numpy and answers in a tenth of a second.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

REPORT = "slice-scaled.json"
REFUSED = 2
FIGURES = 7  # more than the mesh's own four, so a load moved many times gathers no rounding

FIRST_WORDS = {"adhesive": "the adhesive reaches its elastic limit in shear", "peel": "the bondline's peel stress reaches the peel strength",
               "ply": "a ply reaches a strength"}
PLIES_OF = {"parent": "the laminate's plies", "patch": "the patch's plies", "cover": "the cover plies"}


class ScaleError(ValueError):
    """The solved slice does not answer for another load by scaling."""


def headline(report: dict) -> str:
    """The solve in one line."""
    u, bond = report["units"], report["bond"]
    line = (f"Under {report['load']:g} {u['force']}: largest bondline shear {abs(bond['peak_shear']['value']):.4g} {u['stress']} "
            f"(hand calculation {report['hand']['peak_shear']:.4g}), largest peel {bond['peak_peel']['value']:.4g} {u['stress']}")
    if report.get("deflection") is not None:
        line += f"; gripped at its ends, it bends {abs(report['deflection']):.3g} {u['length']} at its middle"
    if report.get("gauge") is not None:
        gauge = report["gauge"]
        line += (f"; its {gauge['length']:g} {u['length']} gauge on the {gauge['face']} face reads {gauge['strain']:.4%}, a modulus of "
                 f"{gauge['modulus']:.4g} {gauge['modulus_unit']} from {gauge['from']:.1%} to {gauge['to']:.1%}")
    if report["first"] is not None:
        line += f"; first, {FIRST_WORDS[report['first']['what']]} at {report['first']['load']:.4g} {u['force']}"
        whose = [words for kind, words in PLIES_OF.items() if any(ply.get("kind") == kind and ply["strength_ratio"] is None for ply in report["plies"])]
        if whose:
            line += f", with no strength stated to check {' or '.join(whose)} against"
    return line


def _times(value, factor: float):
    """A number, or every number of a list, times the factor; nothing stays nothing."""
    if value is None:
        return None
    if isinstance(value, list):
        return [_times(item, factor) for item in value]
    return float(f"{value * factor:.{FIGURES}g}")


def _with(table: dict, factor: float, *names: str) -> dict:
    """A table with the numbers named, where it has them, times the factor."""
    return table | {name: _times(table[name], factor) for name in names if name in table}


def _ply(ply: dict, factor: float) -> dict:
    out = _with(ply, factor, "stress")
    out["strength_ratio"] = _times(ply["strength_ratio"], 1 / factor)
    if "along" in ply:
        out["along"] = _with(ply["along"], factor, "load", "stress", "used")
    return out  # a first ply's `load` is the load it is reached at, which does not move


def scaled_report(report: dict, load: float) -> dict:
    """The solved slice's report (`repair_model.slice_report`) at the load per unit width `load`, in its own units. `scaled_from`
    says the load it was solved at. Refused where the slice's answer does not go with its load."""
    try:
        solved = float(report["load"])
        if report["model"]["hold"] == "ends":
            raise ScaleError("A strip gripped at its ends stiffens as it is pulled, so its slice is solved again at each load")
        if isinstance(load, bool) or not isinstance(load, (int, float)) or not math.isfinite(load) or load == 0:
            raise ScaleError("The slice needs a load: a finite number that is not zero")
        if not math.isfinite(solved) or solved == 0 or (load > 0) != (solved > 0):
            raise ScaleError("A pull and a push do not reach a ply's strengths alike, so the slice is solved again")
        f = load / solved
        bond, hand = report["bond"], report["hand"]
        out = report | {
            "load": float(load),
            "scaled_from": float(report.get("scaled_from", solved)),
            "far_field": _with(report["far_field"], f, "strain_x", "strain_width", "ply_stress_x"),
            "bond": bond | {
                "peak_shear": _with(bond["peak_shear"], f, "value"), "peak_peel": _with(bond["peak_peel"], f, "value"),
                "lines": [_with(line, f, "shear", "peel") for line in bond["lines"]],
                "cut_faces": [_with(face, f, "normal", "shear") for face in bond["cut_faces"]],
            },
            "forces": _with(report["forces"], f, "patch", "laminate", "adhesive", "resin"),
            "boundaries": [_with(b, f, "patch", "laminate", "adhesive", "hand_patch", "resin") for b in report["boundaries"]],
            "hand": _with(hand, f, "peak_shear"),
            "plies": [_ply(ply, f) for ply in report["plies"]],
            "first_ply": None if report["first_ply"] is None else _ply(report["first_ply"], f),
        }
        if "elements" in report:
            out["elements"] = report["elements"] | {"parts": [_with(part, f, "along", "through", "shear") for part in report["elements"]["parts"]]}
        return out
    except (KeyError, TypeError, AttributeError, OverflowError) as error:
        raise ScaleError("The solved slice could not be read, so it is solved again") from error


def main(argv: list[str] | None = None) -> int:
    """`python -m anisotropy_fea.slice_scale <solved.json> --out DIR`: the solved slice in the file (`report`) at its `load`, written
    to slice-scaled.json with its headline. Ends with status 2 and "refused: ..." when it cannot be scaled."""
    parser = argparse.ArgumentParser(prog="python -m anisotropy_fea.slice_scale", description="A solved slice's answer at another load (ADR-0132 amendment 5).")
    parser.add_argument("solved", type=Path, help="a JSON file with the solved slice's `report` and the `load` asked for")
    parser.add_argument("--out", type=Path, required=True, help="folder for slice-scaled.json")
    args = parser.parse_args(argv)
    try:
        given = json.loads(args.solved.read_text(encoding="utf-8"))
        report = scaled_report(given["report"], given["load"])
        line = headline(report)
    except (ScaleError, OSError, ValueError, KeyError, TypeError) as error:
        print(f"refused: {error if isinstance(error, ScaleError) else 'The solved slice could not be read, so it is solved again'}")
        return REFUSED
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / REPORT).write_text(json.dumps(report | {"headline": line}), encoding="utf-8")
    print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
