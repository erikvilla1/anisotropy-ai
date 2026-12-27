"""Talks about a bonded joint with a factor of safety in them (ADR-0184 amendment 50), through the API's own routes with plans written by hand: the factor is stated,
kept by the joint, changed, missed and then stated, held while the overlap is compared, and used to lay the overlap out. Kept as
`tests/fixtures/planner/joint-factor-talk.json`, which `tests/browser/joint-factor.spec.ts` answers. Written anew with ANISOTROPY_WRITE_PLANNER_FIXTURES=1."""

import pytest

from anisotropy_api.main import JOINT_PLANS
from anisotropy_engine.joint import joint_from_dict, joint_report

from conftest import needs_test_database
from test_joint_factor_page import STRAPS, VALUES
from test_joint_planner import a_joint_plan, joints_api, plan, said, step  # noqa: F401
from test_planner import scripted
from test_planner_kinds import contract

FACTOR = lambda value: said("safety.factor", value)  # noqa: E731
TO_LAY_OUT = STRAPS.replace("overlap by 25 mm and are bonded", "are bonded") + "The straps break at 300 MPa in tension. "
STRENGTHS = [said(f"adherends.{side}.tension_strength", "300", "MPa") for side in ("load_in", "load_out")]


def joint(*more, but=()):
    return step("describe", "Two aluminium straps", stated=[*({**v, "value": str(v["value"])} for v in VALUES if v["path"] not in but), *more], whole=True)


def answered(question, asks):
    return step("answer", question, question=question, asks=asks)


def talks():
    """Each talk's messages that need a plan, with the plan a model could write for each and whether a part of it is left uncounted. The page answers a bare
    "What load does it fail at?" from the report it holds, so no plan is made for one."""
    largest, double, fails = "What is the largest load it can carry with a factor of safety of 2?", "It must hold double. ", "What load does it fail at?"
    across, overlap, hold = "What load does it fail at with an overlap at 15, 25 and 60 mm?", "What overlap should I use?", "Will the bond hold?"
    lengths = [said("steps.all.length", value, "mm") for value in ("15", "25", "60")]
    return {
        "stated": [(STRAPS + largest, [joint(FACTOR("2")), answered(largest, "limit")], False),
                   (f"The factor of safety is 1.05. {hold}", [step("describe", "The factor of safety is 1.05", stated=[FACTOR("1.05")]), answered(hold, "limit")], False)],
        "missed": [(STRAPS + double + hold, [joint(), answered(hold, "limit")], True),
                   (f"The factor of safety is 2. {hold}", [step("describe", "The factor of safety is 2", stated=[FACTOR("2")]), answered(hold, "limit")], False)],
        "compared": [(f"{STRAPS}The factor of safety is 2. {fails}", [joint(FACTOR("2")), answered(fails, "failure")], False),
                     (across, [step("compare", across, stated=lengths, question=across, asks="failure")], False)],
        "laid out": [(f"{TO_LAY_OUT}The factor of safety is 1.5. {overlap}", [joint(*STRENGTHS, FACTOR("1.5"), but=("steps.1.length",)), step("design", overlap, question=overlap)], False)],
    }


@needs_test_database
def test_a_factor_of_safety_is_kept_changed_missed_and_laid_out_with_through_a_talk(joints_api, monkeypatch):  # noqa: F811
    client, kept = joints_api.client, {}
    for name, turns in talks().items():
        held: dict = {}
        kept[name] = []
        for ask, steps, missed in turns:
            scripted(monkeypatch, plan(*steps))
            body = a_joint_plan(client, joint=held, ask=ask).json()
            assert body["state"] == "proposed", (ask, body["reason"], body["question"])
            assert [part["reason"] for part in body["unread"]] == (["no_factor"] if missed else []), ask
            done = client.post(f"{JOINT_PLANS}/{body['id']}/approve", json={"joint": held, "base": body["base"]})
            assert done.status_code == 200, done.text
            held = done.json()["joint"]
            assert done.json()["report"] == joint_report(joint_from_dict(held)), "every number is the engine's own"
            kept[name].append({"plan": body, "approved": done.json()})
    factors = lambda name: [turn["approved"]["joint"].get("safety") for turn in kept[name]]  # noqa: E731
    assert factors("stated") == [{"factor": 2}, {"factor": 1.05}]
    assert factors("missed") == [None, {"factor": 2}]
    change = kept["compared"][1]["plan"]["steps"][0]["change"]
    found = client.post("/v1/joints/compare", json={"joint": kept["compared"][1]["approved"]["joint"], **{key: change[key] for key in ("path", "values", "between")}})
    assert found.status_code == 200, found.text
    kept["compared"][1]["comparison"] = {**found.json(), "run_id": None}
    # the elastic limits a second route gives, the two straps and the film solved as beams (register VR-138), at 15, 25 and 60 mm
    assert [row["adhesives"][0]["elastic_limit_load"] for row in found.json()["comparison"]["rows"]] == pytest.approx([183.66, 216.71, 301.29], rel=0.01)
    contract("joint-factor-talk.json", kept)
