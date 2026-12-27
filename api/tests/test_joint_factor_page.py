"""What the page is given for a bonded joint with a factor of safety in its message (ADR-0184 amendment 50): plans written by hand, held by the plan's own checks and
worked by the engine, kept as `tests/fixtures/joint-factor.json` for the page's own test to answer. Written anew with ANISOTROPY_WRITE_PLANNER_FIXTURES=1."""

import json
import os
import re
from pathlib import Path

from anisotropy_api.joint_planner import check_joint_plan, described
from anisotropy_engine.joint import joint_from_dict, joint_report
from anisotropy_engine.joint_cases import joint_cases
from anisotropy_engine.joint_compare import compare_joint
from anisotropy_engine.joint_design import design_joint
from test_joint_words import planned, said

FILE = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "joint-factor.json"
STRAPS = ("Two aluminium straps, each 30 mm wide and 2 mm thick, overlap by 25 mm and are bonded with a 0.2 mm film whose shear modulus is 900 MPa and shear strength 40 MPa; "
          "aluminium E = 70 GPa. They are pulled with 6 kN. ")
VALUES = [said("adherends.load_in.modulus", 70, "GPa"), said("adherends.load_out.modulus", 70, "GPa"), said("steps.1.length", 25, "mm"), said("steps.1.load_in_thickness", 2, "mm"),
          said("steps.1.load_out_thickness", 2, "mm"), said("adhesives.1.shear_modulus", 900, "MPa"), said("adhesives.1.thickness", 0.2, "mm"), said("adhesives.1.shear_strength", 40, "MPa"),
          said("applied.force", 6, "kN"), said("applied.width", 30, "mm")]
# what is asked, what the plan says it asks, and the factor the plan states, None where it states none; the last of a talk says more than one message
ASKED = [
    ("What is the margin of safety with a factor of safety of 1.5?", "limit", "1.5"), ("What is the largest load it can carry with a factor of safety of 2?", "limit", "2"),
    ("What is the allowable load with a factor of safety of 2?", "failure", "2"), ("Will the bond hold with a factor of safety of 2?", "failure", "2"),
    ("The factor of safety is 2. Will the bond hold?", "limit", "2"), ("Will the bond hold with a safety factor of 2?", "limit", "2"), ("What is the elastic limit load? The factor of safety is 2.", "limit", "2"),
    ("The factor of safety is 1.05. Will the bond hold?", "limit", "1.05"), ("The factor of safety is 1.05. Is it still elastic at twice the load?", "limit", "1.05"), ("The factor of safety is 2. What fails first?", "breaks", "2"),
    ("The factor of safety is 2. Does it stay elastic?", "limit", "2"), ("The factor of safety is 2. How does the bond do?", "whole", "2"), ("The factor of safety is 2. What is the largest shear stress?", "peak", "2"),
    ("The factor of safety is 2. How much of the bond has yielded?", "yielded", "2"),
    ("Will the bond hold?", "limit", None), ("What is the margin of safety?", "limit", None), ("What load does it fail at?", "failure", None), ("What load breaks it first?", "breaks", None), ("Is it still elastic at twice the load?", "limit", None),
    ("How does the bond do?", "whole", None),
    ("The factor of safety is 2. Will the bond hold? ", "limit", "missed"), ("It must hold double. Will the bond hold?", "failure", "missed"), ("We want 1.5 on it. What is the margin of safety?", "limit", "missed"),
    ("Derate it by 40 %. Does it stay elastic?", "limit", "missed"), ("The factor of safety is 2. What is the largest load it can carry?", "failure", "missed"), ("The factor of safety is 2. How does the bond do?", "whole", "missed"),
]
MORE = {"film": ("", []), "yields": ("The film strains 0.1 past yield. ", [said("adhesives.1.plastic_strain", 0.1)]),
        "breaks": ("The film strains 0.1 past yield. The straps break at 300 MPa in tension and 300 MPa in compression. ", [said("adhesives.1.plastic_strain", 0.1), *(said(f"adherends.{side}.{way}_strength", 300, "MPa") for side in ("load_in", "load_out") for way in ("tension", "compression"))])}


STATED = {"units": "mm-MPa", "adherends": {"load_in": {"modulus": 70000.0}, "load_out": {"modulus": 70000.0}}, "steps": [{"length": 25.0, "load_in_thickness": 2.0, "load_out_thickness": 2.0}],
          "adhesives": [{"shear_modulus": 900.0, "thickness": 0.2, "shear_strength": 40.0}], "applied": {"load": 200.0}, "safety": {"factor": 1.5}}
DOUBLE = STATED | {"middle": "load_in", "steps": [{"length": 25.0, "load_in_thickness": 4.0, "load_out_thickness": 2.0}], "applied": {"load": 400.0}}
STIFF = {side: {"modulus": 70000.0, "shear_modulus": 26000.0} for side in ("load_in", "load_out")}
# joints whose answers take another way through the page, each with its marks in `tests/joint-factor.test.ts`
OTHERS = {"double": DOUBLE, "double at 2": DOUBLE | {"safety": {"factor": 2.0}}, "both loads": DOUBLE | {"adherends": STIFF, "applied": {"load": 400.0, "shear": 100.0}},
          "colder": DOUBLE | {"adherends": {"load_in": {"modulus": 70000.0, "thermal_expansion": 23e-6}, "load_out": {"modulus": 70000.0, "thermal_expansion": 12e-6}}, "temperature": {"change": -50.0}},
          "colder, no load": {k: v for k, v in DOUBLE.items() if k != "applied"} | {"adherends": {"load_in": {"modulus": 70000.0, "thermal_expansion": 23e-6}, "load_out": {"modulus": 70000.0, "thermal_expansion": 12e-6}}, "temperature": {"change": -50.0}},
          "two adhesives": DOUBLE | {"adhesives": [{"name": "film", **STATED["adhesives"][0]}, {"name": "paste", "shear_modulus": 400.0, "thickness": 0.2, "shear_strength": 25.0}]},
          # both stay elastic at the load, neither keeps the factor, and the first named is not the weaker
          "two adhesives, neither": DOUBLE | {"applied": {"load": 320.0}, "safety": {"factor": 2.0}, "adhesives": [{"name": "film", **STATED["adhesives"][0]}, {"name": "paste", "shear_modulus": 400.0, "thickness": 0.2, "shear_strength": 25.0}]},
          "at a strain": DOUBLE | {"adhesives": [STATED["adhesives"][0] | {"plastic_strain": 0.1, "design_share": 0.5}]}, "a hair past": DOUBLE | {"applied": {"load": 419.2164}},
          "no strength": DOUBLE | {"adhesives": [{"shear_modulus": 900.0, "thickness": 0.2}]}}


def beside():
    """A comparison, joints side by side and a bond laid out, as the engine gives them to the page."""
    lengths, factor = [{"value": v, "unit": "mm"} for v in (15, 25, 60)], [{"path": "safety.factor", "value": 2, "unit": None}]
    given = [e for e in VALUES if not e["path"].startswith("applied") and e["path"] != "steps.1.length"] + [said("applied.load", 200, "N/mm"), said("safety.factor", 1.5), *(said(f"adherends.{side}.tension_strength", 300, "MPa") for side in ("load_in", "load_out"))]
    stated = [{"path": "units", "value": "mm-MPa", "unit": None}, *({**e, "value": float(e["value"]), "unit": e["unit"] or None} for e in given)]
    laid = lambda entries, **more: {k: v for k, v in design_joint(None, entries, **more).items() if k not in ("stated", "table", "report")}  # noqa: E731
    bare = [e for e in stated if e["path"] != "applied.load"]
    return {"designed, no load": laid(bare) | {"factor": 1.5}, "designed, no factor": laid([e for e in stated if e["path"] != "safety.factor"]),
            "designed, too much": laid([*bare, {"path": "applied.load", "value": 400.0, "unit": "N/mm"}]) | {"factor": 1.5},
            "compared": compare_joint(STATED, "steps.all.length", lengths), "compared double": compare_joint(DOUBLE, "steps.all.length", lengths), "compared with none": compare_joint({k: v for k, v in DOUBLE.items() if k != "safety"}, "steps.all.length", lengths),
            "cases": joint_cases(STATED, [{"name": None, "stated": []}, {"name": "thicker film", "stated": [{"path": "adhesives.1.thickness", "value": 0.4, "unit": "mm"}]}]),
            "cases, own factors": joint_cases(DOUBLE, [{"name": None, "stated": []}, {"name": "at 2", "stated": factor}]),
            "designed": {k: v for k, v in design_joint(None, stated).items() if k not in ("stated", "table", "report")} | {"factor": 1.5}, "designed to carry": {k: v for k, v in design_joint(None, stated, limits=[{"path": "design.load", "value": 120.0, "unit": "N/mm"}]).items() if k not in ("stated", "table", "report")}}


def small(value, key=""):
    """The report without its drawn curves, to six figures: the words of an answer read neither."""
    if isinstance(value, dict):
        return {k: small(v, k) for k, v in value.items() if k != "profile"}
    if isinstance(value, list):
        return [] if key in ("curve", "strain_curve") else [small(v) for v in value]
    return float(f"{value:.9g}") if isinstance(value, float) else value


def worked():
    out = []
    for name, (words, stated) in MORE.items():
        for question, asks, factor in ASKED:
            message = STRAPS + words + question
            values, before = [*VALUES, *stated, *([] if factor in (None, "missed") else [said("safety.factor", factor)])], {}
            if "twice the load" in question:  # asked once the joint is known: in the message that states it, that load is asked for with its unit (amendment 49)
                *first, message = re.split(r"(?<=[.?!])\s+", message)
                before, values = described({}, planned(" ".join([*first, "What load does it fail at?"]), values, asks="failure").steps), []
            plan = planned(message, values, before, asks=asks)
            assert plan.ok, (message, plan.reasons)
            table = described(before, plan.steps)
            asked = [part for part in plan.steps if part["tool"] == "answer"][0]
            out.append({"joint": name, "question": question, "asks": asks, "factor": None if factor is None else factor if factor == "missed" else float(factor), "unread": plan.unread,
                        "asked": asked.get("question") or question, "table": table, "report": joint_report(joint_from_dict(table))})
    reports: list = []
    for row in out:
        report = small(row.pop("report"))
        if report not in reports:
            reports.append(report)
        row["report"] = reports.index(report)
        row["unread"] = [{"quote": part["quote"], "reason": part["reason"]} for part in row["unread"]]
        row.pop("table")
    return json.loads(json.dumps({"reports": reports, "asked": out, "others": {name: small(joint_report(joint_from_dict(table))) for name, table in OTHERS.items()}, "beside": small(beside())}))


def test_the_page_is_given_the_factor_or_what_is_left_out():
    now = worked()
    for row in now["asked"]:
        report = now["reports"][row["report"]]
        assert ("safety" in report) == isinstance(row["factor"], float), row["question"]
        assert ([part["reason"] for part in row["unread"]] in (["no_factor"], ["not_used"])) == (row["factor"] == "missed"), (row["question"], row["unread"])
    if os.environ.get("ANISOTROPY_WRITE_PLANNER_FIXTURES"):
        FILE.write_text(json.dumps(now, separators=(",", ":")) + "\n")
    assert json.loads(FILE.read_text())["asked"] == now["asked"]


def test_a_bond_laid_out_keeps_the_factor_also_where_no_load_is_asked_of_it():
    ask = (STRAPS.replace("overlap by 25 mm and are bonded", "are bonded") + "The straps break at 300 MPa in tension. The factor of safety is 1.5. What overlap should I use?")
    stated = [*(v for v in VALUES if v["path"] != "steps.1.length"), *(said(f"adherends.{side}.tension_strength", 300, "MPa") for side in ("load_in", "load_out")), said("safety.factor", 1.5)]
    step = lambda tool, quote, **args: {"tool": tool, "quote": quote, "args": {"stated": [], "whole": None, "question": None, "asks": None, "form": None, "between": None, "cases": None} | args}  # noqa: E731
    question = "What overlap should I use?"
    plan = check_joint_plan({"steps": [step("describe", "Two aluminium straps", stated=stated, whole=True), step("design", question, question=question)], "question": None, "unread": []}, ask, {})
    assert plan.ok and not plan.unread, plan.reasons
    found = next(part["change"]["found"] for part in plan.steps if part["tool"] == "design")
    assert found["factor"] == 1.5 and found["need"] == {"load": 200.0, "met": True, "any": True, "stated": True, "factor": 1.5, "needs": 300.0} and found["bends"]["met"] is False
    assert described({}, plan.steps)["safety"] == {"factor": 1.5}
