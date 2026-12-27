#!/usr/bin/env python3
"""Writes the answers the bonded joint's page (ADR-0184) is tested with: the engine's answer to the page's example joint
(lib/joint-example.json) as the API gives it (POST /v1/joints/analyze, with no run id), under its load and with no load.

    uv run --project engine python scripts/joint-fixtures.py

`api/tests/test_joints_api.py` checks that the API answers what this script writes."""

import json
from importlib.metadata import version
from pathlib import Path

from anisotropy_engine.joint import joint_from_dict, joint_report
from anisotropy_engine.joint_cases import joint_cases
from anisotropy_engine.joint_compare import compare_joint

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
# the example with its laminates' strengths along the joint (ADR-0184 amendment 28): what breaks first beside a film worked to its failure, on
# a width; a load past it; a film with no plastic strain and one laminate's strength not stated; and both adhesives
STRENGTHS = {"load_in": {"tension_strength": 500, "compression_strength": 400}, "load_out": {"tension_strength": 260}}
HELD_MODULI = {"load_in": 90000, "load_out": 45000}
# a double lap stated whole (ADR-0184 amendment 34): one plate between two, bonded on both faces, as it is first stated and with a longer
# overlap; and a double strap joint in two steps, whose load leaves through the middle; and the lap with an adhesive that yields and plates
# whose strengths are stated, so the two outside break first
DOUBLE = {"units": "mm-MPa", "middle": "load_in", "adherends": {"load_in": {"name": "inner plate", "modulus": 70000}, "load_out": {"name": "outer plates", "modulus": 70000}},
          "steps": [{"length": 40, "load_in_thickness": 6, "load_out_thickness": 3}], "adhesives": [{"shear_modulus": 800, "thickness": 0.2, "shear_strength": 35}], "applied": {"load": 600}}
DOUBLES = {"double-lap": DOUBLE, "double-lap-longer": {**DOUBLE, "steps": [{**DOUBLE["steps"][0], "length": 50}]},
           "double-strap": {**DOUBLE, "middle": "load_out", "steps": [{"length": 15, "load_in_thickness": 3, "load_out_thickness": 4}, {"length": 15, "load_in_thickness": 1.5, "load_out_thickness": 8}]},
           "double-lap-breaks": {**DOUBLE, "adherends": {side: {**row, "tension_strength": strength} for (side, row), strength in zip(DOUBLE["adherends"].items(), (320, 250), strict=True)},
                                 "adhesives": [{**DOUBLE["adhesives"][0], "plastic_strain": 0.4}]}}
# a doubler on a skin that is not cut (ADR-0184 amendment 40): NASA CR-112238's worked example 2, public, whose report prints 900 lb/in through
# the bond as the skin breaks and 3842 as the most the bond passes; and one on each face
DOUBLER = {"units": "psi", "doubler": "load_out", "adherends": {"load_in": {"name": "skin", "modulus": 1e7, "tension_strength": 75000}, "load_out": {"name": "doubler", "modulus": 1e7}},
           "steps": [{"length": 3, "load_in_thickness": 0.03, "load_out_thickness": 0.02}], "adhesives": [{"shear_modulus": 60000, "thickness": 0.005, "shear_strength": 6000, "plastic_strain": 2}],
           "applied": {"load": 1000}}
DOUBLERS = {"doubler": DOUBLER, "doubler-two": {**DOUBLER, "middle": "load_in"}}
# the example with its right laminate stated by its plies (ADR-0184 amendment 29): which ply fails first, past it under a larger load, the
# same with every ply at one angle and checked by another criterion, and a ply whose strengths are not all stated
PLIED = {"layup": "[0/45/-45/90]s", "plies_dropped_at": "bond", "ply_thickness": 0.25, "E1": 150000, "E2": 9000, "G12": 5000, "nu12": 0.3,
         "F1t": 1900, "F1c": 1300, "F2t": 55, "F2c": 190, "F6": 85}


def fixtures() -> dict[str, dict]:
    """Each fixture's name and its answer: the example under its load, the example with no load (each adhesive at its limit), the
    example with a place asked for (`PLACES`), the example with a second adhesive (`SECOND_ADHESIVE`), and the example measured from
    its other end with several positions asked (`OWN_AXIS`); and the example whose film yields, alone and beside a second (`YIELDING`); and the example sheared in
    its plane (`SHEARED`), or through its adherends' thickness and over a range of bondlines (`THROUGH`, `BONDLINES`), or cooled from its cure (`COOLED`), held against its laminates' strengths (`STRENGTHS`) or one's plies (`PLIED`); and double
    laps stated whole (`DOUBLES`) and doublers (`DOUBLERS`)."""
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
    strong = {side: {**row, **STRENGTHS[side]} for side, row in joint["adherends"].items()}
    half = {**strong, "load_in": joint["adherends"]["load_in"]}
    sheared |= {"example-breaks": answer({**film, "adherends": strong, "applied": {**joint["applied"], "width": 25}}),
                "example-broken": answer({**film, "adherends": strong, "applied": {"load": 2000}}),
                "example-breaks-missing": answer({**joint, "adherends": half}),
                "example-two-breaks": answer({**joint, "adherends": strong, "adhesives": [film["adhesives"][0], {**SECOND_ADHESIVE, "plastic_strain": 0.02}]})}
    pulled = {**film, "applied": joint["applied"]}
    laminate = lambda ply: {"load_in": strong["load_in"], "load_out": {"name": joint["adherends"]["load_out"]["name"], **ply}}  # noqa: E731
    one_angle = {key: value for key, value in PLIED.items() if key != "plies_dropped_at"} | {"layup": "0", "F1t": 300}
    sheared |= {"example-plies": answer({**pulled, "adherends": laminate(PLIED)}),
                "example-plies-past": answer({**film, "adherends": laminate(PLIED), "applied": {"load": 2000}}),
                "example-plies-alike": answer({**pulled, "adherends": laminate(one_angle), "check": {"criterion": "tsai_wu", "f12_star": -0.5}}),
                "example-plies-missing": answer({**pulled, "adherends": laminate({key: value for key, value in PLIED.items() if key not in ("F2t", "F6")})})}
    return {"example-answer": answer(joint), "example-limit": answer(unloaded), **asked, "example-two-adhesives": two, "example-own-axis": own,
            "example-ductile": answer(film), **yields, "example-two-ductile": ductile, **sheared, **{name: answer(whole) for name, whole in (DOUBLES | DOUBLERS | BENDS).items()}}


# a pulled single lap of two plates, whose bending is worked (ADR-0184 amendment 47): with the plates' strengths and an adhesive that yields; under a
# load it carries; with a peel strength and no plastic strain; and with no strength of a plate
PLATE = {"modulus": 70000, "tension_strength": 300}
LAP = {"units": "mm-MPa", "adherends": {"load_in": {"name": "upper plate", **PLATE}, "load_out": {"name": "lower plate", **PLATE}},
       "steps": [{"length": 25, "load_in_thickness": 3, "load_out_thickness": 3}],
       "adhesives": [{"name": "paste", "shear_modulus": 800, "thickness": 0.2, "shear_strength": 35, "plastic_strain": 0.4}], "applied": {"load": 320}}
BRITTLE = [{key: value for key, value in LAP["adhesives"][0].items() if key != "plastic_strain"} | {"peel_strength": 40}]
UNLIKE = [{"length": 25, "load_in_thickness": 1.5, "load_out_thickness": 6}]
BENDS = {"lap-bends": LAP, "lap-bends-holds": {**LAP, "applied": {"load": 200}}, "lap-bends-peel": {**LAP, "adhesives": BRITTLE},
         "lap-bends-bond": {**LAP, "adherends": {side: {"name": row["name"], "modulus": row["modulus"]} for side, row in LAP["adherends"].items()}},
         # an adhesive too soft for its peel to be worked; one plate much stiffer than the other, how far they run on not stated, and stated
         "lap-bends-soft": {**LAP, "adhesives": [{**LAP["adhesives"][0], "shear_modulus": 100, "shear_strength": 10, "peel_strength": 5}], "applied": {"load": 100}},
         "lap-unlike": {**LAP, "steps": UNLIKE, "applied": {"load": 100}},
         "lap-unlike-free": {**LAP, "steps": UNLIKE, "applied": {"load": 100}, "adherends": {side: {**row, "free_length": 80} for side, row in LAP["adherends"].items()}}}


# a lap that bends compared at values of one input (`joint-compared.json`, amendment 47): the bent loads change with how far a part runs on and with the
# peel strength; a thickness it can't be worked at; a modulus too soft for the peel; a temperature, which holds every row flat; and loads past its own
THIN = {"load_in": {"modulus": 70000, "tension_strength": 300, "compression_strength": 300}, "load_out": {"modulus": 70000, "tension_strength": 300, "compression_strength": 300}}
OFFSET = {"units": "mm-MPa", "adherends": THIN, "steps": [{"length": 25, "load_in_thickness": 2, "load_out_thickness": 2}],
          "adhesives": [{"shear_modulus": 1000, "thickness": 0.2, "shear_strength": 30, "plastic_strain": 1}], "applied": {"load": 100}}
RUNS = {**OFFSET, "steps": [{"length": 25, "load_in_thickness": 2, "load_out_thickness": 6}], "adhesives": [{**OFFSET["adhesives"][0], "peel_strength": 60}],
        "adherends": {"load_in": {**THIN["load_in"], "free_length": 60}, "load_out": {**THIN["load_out"], "free_length": 80}}}
WARM = {**OFFSET, "adherends": {"load_in": {**THIN["load_in"], "thermal_expansion": 1e-5}, "load_out": {**THIN["load_out"], "thermal_expansion": 2e-5}}}
COMPARED = {"free": (RUNS, "adherends.load_out.free_length", (20, 200), "failure"), "peel": (RUNS, "adhesives.all.peel_strength", (10,), "failure"),
            "thick": (OFFSET, "steps.all.load_out_thickness", (4, 4.1), "failure"), "soft": ({**OFFSET, "adhesives": [{**OFFSET["adhesives"][0], "shear_modulus": 310, "peel_strength": 5}]}, "adhesives.all.shear_modulus", (290,), "failure"),
            "warm": (WARM, "temperature.change", (0, -40), "failure"), "load": (OFFSET, "applied.load", (200, 300), "whole"),
            # and one pushed, which no bending is worked for: the bond held flat, as every joint of another kind is compared
            "pushed": ({"units": "mm-MPa", "adherends": {"load_in": {"name": "aluminium plate", "modulus": 70000}, "load_out": {"name": "aluminium strap", "modulus": 70000}}, "applied": {"load": -300},
                        "steps": [{"length": 40, "load_in_thickness": 3, "load_out_thickness": 3}], "adhesives": [{"shear_modulus": 800, "thickness": 0.2, "shear_strength": 35}]}, "steps.all.length", (), "whole")}


def compared() -> dict:
    """Each as it is kept with its answer: what was asked, the joint and the comparison."""
    values = lambda of: [{"value": value, "unit": None} for value in of]  # noqa: E731
    return {name: {"ask": {"path": path, "values": values(of), "between": False, "asks": asks}, "joint": joint, "engine_version": "fixture", "comparison": compare_joint(joint, path, values(of))}
            for name, (joint, path, of, asks) in COMPARED.items()}


# laps that bend set side by side (`joint-side-by-side.json`, amendment 47), each with what differs in the second: how far a part runs on alone, which is all
# that tells the two apart; a part so much thicker that it can't be worked; an adhesive too soft for the peel; a step, which holds both flat; two adhesives
STEP = {"steps.count": 2, "steps.1.length": 15, "steps.2.length": 10, "steps.1.load_out_thickness": 1, "steps.2.load_out_thickness": 2}
TWO = {**RUNS, "adhesives": [{**RUNS["adhesives"][0], "name": "Film A"}, {**RUNS["adhesives"][0], "name": "Paste B", "shear_modulus": 500, "peel_strength": 30}]}
BESIDE = {"free": (RUNS, {"adherends.load_out.free_length": 20}, None, "whole"), "limit": (RUNS, {"adherends.load_out.free_length": 20}, None, "limit"), "thick": (OFFSET, {"steps.1.load_out_thickness": 4.1}, None, "failure"),
          "soft": (COMPARED["soft"][0], {"adhesives.1.shear_modulus": 290}, None, "failure"), "past": ({**RUNS, "applied": {"load": 200}}, {"adherends.load_out.free_length": 20}, None, "peak"),
          "step": (OFFSET, STEP, None, "whole"), "two": (TWO, {"adherends.load_out.free_length": 20}, None, "whole"),
          "range": (OFFSET, {"adhesives.1.thickness": 0.4}, ("steps.all.length", 20, 40), "failure"), "range-limit": (OFFSET, {"adhesives.1.thickness": 0.4}, ("steps.all.length", 20, 40), "limit")}


def beside() -> dict:
    """Each as it is kept with its answer: what was asked, the joint and the cases worked."""
    out = {}
    for name, (joint, differs, over, asks) in BESIDE.items():
        cases = [{"name": None, "stated": []}, {"name": "Joint Q", "stated": [{"path": path, "value": value, "unit": None} for path, value in differs.items()]}]
        against = None if over is None else {"path": over[0], "from": {"value": over[1], "unit": None}, "to": {"value": over[2], "unit": None}}
        found = joint_cases(joint, cases, against)
        for case in found["cases"]:  # the curves are the bond held flat's, held by the engine's own tests
            for row in case["adhesives"]:
                row["curve"] = row["curve"][::20]
        out[name] = {"ask": {"cases": cases, "against": against, "asks": asks}, "joint": joint, "engine_version": "fixture", "found": found}
    # and the planner's own two joints as an answer kept from before amendment 47 has them, or one of joints it does not concern: the bond held flat, nothing said of it
    talk = json.loads((OUT.parent / "planner" / "joint-cases.json").read_text(encoding="utf-8"))["cases"]
    for name, step in zip(("kept", "kept-range"), (step["change"] for step in talk["plan"]["steps"] if step["tool"] == "cases"), strict=True):
        joint = talk["approved"]["joint"]
        out[name] = {"ask": step, "joint": joint, "engine_version": "fixture", "found": joint_cases(joint, step["cases"], step["against"], bending=False)}
    return out


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, body in fixtures().items():
        (OUT / f"{name}.json").write_text(json.dumps(body, indent=1) + "\n", encoding="utf-8")
        print(f"wrote {OUT / name}.json")
    kept = OUT.parent / "joint-compared.json"
    kept.write_text(json.dumps(compared(), indent=1) + "\n", encoding="utf-8")
    print(f"wrote {kept}")
    kept = OUT.parent / "joint-side-by-side.json"
    kept.write_text(json.dumps(beside()) + "\n", encoding="utf-8")
    print(f"wrote {kept}")


if __name__ == "__main__":
    main()
