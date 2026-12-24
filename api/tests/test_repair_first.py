"""A stepped patch repair stated from nothing in its conversation (ADR-0136 amendment 10): the sentence states one of its own, every value
it leaves out is asked for by code, and an answer carries its form. The contract files are read by the page's tests."""

import json
from types import SimpleNamespace

import pytest

from anisotropy_engine.repair import repair_from_dict, repair_report
from anisotropy_api import planner_kinds as kinds

from conftest import needs_test_database
from test_planner import scripted
from test_planner_kinds import FIXTURES, PLANS, contract, kinds_api, plan, repair, repair_step  # noqa: F401 - the fixture
from schema_limits import assert_within_limits

ASK = ("A skin of IM7/8552, laid up 45/0/-45/90/90/-45/0/45, has a damaged area 25 mm across. We cut it out in 4 steps, 1 ply and 12.5 mm each, and "
       "bond in a flush patch with an adhesive 0.1 mm thick, shear modulus 1000 MPa and shear strength 30 MPa. The load is 100 N/mm. "
       "What is the largest shear stress in the adhesive, and where is it?")
QUOTE, ASKED = ASK.split(" What is")[0], "What is" + ASK.split(" What is")[1]


def said(path: str, value: str, unit: str = "") -> dict:
    return {"path": path, "value": value, "unit": unit}


STATED = [said("kind", "flush"), said("parent.library", "IM7/8552"), *(said("parent.layup", a) for a in ("45", "0", "-45", "90", "90", "-45", "0", "45")),
          said("damage.diameter", "25", "mm"), said("steps.count", "4"), said("steps.plies", "1"), said("steps.length", "12.5", "mm"),
          said("adhesive.thickness", "0.1", "mm"), said("adhesive.shear_modulus", "1000", "MPa"), said("adhesive.shear_strength", "30", "MPa"),
          said("applied.load", "100", "N/mm")]
ANSWER = repair_step("answer", ASKED, question=ASKED, form="number", stated=[])
GOOD = plan(repair_step("describe", QUOTE, stated=STATED), ANSWER)


def lacking(*paths: str) -> dict:
    return plan(repair_step("describe", QUOTE, stated=[entry for entry in STATED if entry["path"] not in paths]), ANSWER)


def test_the_model_is_shown_no_repair_where_none_is_stated():
    assert kinds.repair_view(ASK, {})["repair"] is None and kinds.repair_view(ASK, {"units": "US"})["repair"] is None
    assert kinds.repair_view(ASK, repair())["repair"]["steps"] == 4
    assert_within_limits(kinds.repair_schema())


def test_a_repair_stated_from_nothing_is_the_sentences_and_worked_by_the_engine():
    out = kinds.check_repair_plan(GOOD, ASK, {})
    assert out.ok, out.reasons
    assert [step["tool"] for step in out.steps] == ["describe", "answer"] and out.steps[1]["change"] == {"form": "number"}
    assert "already holds" not in out.steps[0]["line"]


@pytest.mark.parametrize("left_out, asked", [
    (("adhesive.thickness",), "What is the adhesive's thickness?"),
    (("steps.length", "adhesive.thickness"), "What are the length of each step and the adhesive's thickness?"),
    (("kind",), "What is the patch's kind: flush in a stepped cut, or bonded on top of the laminate?"),
    (("parent.layup",), "What is the laminate's layup?"),
    (("applied.load", "adhesive.shear_strength"), "What is the load, or the adhesive's shear strength to find the load it takes?"),
])
def test_every_value_a_stated_repair_leaves_out_is_asked_for_and_none_is_filled_in(left_out, asked):
    out = kinds.check_repair_plan(lacking(*left_out), ASK, {})
    assert not out.ok and not out.steps and out.asking == asked


def test_a_change_an_answer_or_a_solve_with_no_repair_stated_asks_for_the_repair():
    ask = "add a step"
    out = kinds.check_repair_plan(plan(repair_step("add_steps", ask, count="1", stated=[])), "add 1 step", {})
    assert not out.ok
    ask = "solve the slice of the repair"
    out = kinds.check_repair_plan(plan(repair_step("solve", ask, stated=[])), ask, {})
    assert not out.ok and out.asking.startswith("What are ") and "the damage" in out.asking and "the number of steps" in out.asking


def test_a_value_stated_in_a_second_step_is_not_one_left_out():
    raw = lacking("applied.load")
    raw["steps"].insert(1, repair_step("describe", "The load is 100 N/mm", stated=[said("applied.load", "100", "N/mm")]))
    out = kinds.check_repair_plan(raw, ASK, {})
    assert out.ok and [step["tool"] for step in out.steps] == ["describe", "answer"]
    assert out.steps[0]["change"]["stated"][-1]["path"] == "applied.load"


def test_the_solve_of_a_repair_with_no_panel_asks_for_the_panels_length():
    ask = ASK + " Then check it with a finite element model."
    raw = plan(*GOOD["steps"], repair_step("solve", "check it with a finite element model", stated=[]))
    raw["steps"] = [raw["steps"][0], raw["steps"][2], raw["steps"][1]]
    out = kinds.check_repair_plan(raw, ask, {})
    assert out.ok and out.question and "the panel's length along the load" in out.question and "Poisson's ratio" in out.question


@pytest.mark.parametrize("form, held", [("curve", "curve"), (None, "number"), ("table", "number")])
def test_an_answer_carries_its_form(form, held):
    raw = plan(GOOD["steps"][0], repair_step("answer", ASKED, question=ASKED, form=form, stated=[]))
    assert kinds.check_repair_plan(raw, ASK, {}).steps[1]["change"] == {"form": held}


@needs_test_database
def test_a_repair_is_stated_from_nothing_and_a_value_left_out_twice_is_a_question(kinds_api, monkeypatch):  # noqa: F811
    client = kinds_api.client
    model = scripted(monkeypatch, lacking("adhesive.thickness"), lacking("adhesive.thickness"))
    asked = client.post(PLANS, json={"ask": ASK, "repair": {}}).json()
    assert (asked["state"], asked["question"], asked["steps"]) == ("question", "What is the adhesive's thickness?", [])
    assert len(model.asked) == 2, "the model is asked once more: the sentence may write it"
    scripted(monkeypatch, GOOD)
    body = client.post(PLANS, json={"ask": ASK, "repair": {}}).json()
    contract("repair-plan-first.json", body)
    done = client.post(f"{PLANS}/{body['id']}/approve", json={"repair": {}, "base": body["base"]})
    assert done.status_code == 200, done.text
    made = contract("repair-approve-first.json", done.json())
    held, load = repair_from_dict(made["repair"])
    assert made["repair"]["units"] == "mm-MPa" and "panel" not in made["repair"]
    assert json.loads(json.dumps(repair_report(held, "mm-MPa", load)))["lap"]["answer"]["peak_shear"]["value"] > 0
    assert (FIXTURES / "repair-approve-first.json").exists()


@needs_test_database
def test_a_repair_talk_asks_for_what_is_missing_then_answers_and_changes(kinds_api, monkeypatch):  # noqa: F811
    """The conversation's contract with the page: a repair stated with a value left out, the value given, and one change read by the page
    itself, each with the hand calculation the page then asks for."""
    client = kinds_api.client
    short = ASK.replace("an adhesive 0.1 mm thick, shear modulus", "an adhesive of shear modulus")
    quote = short.split(" What is")[0]
    stated = [entry for entry in STATED if entry["path"] != "adhesive.thickness"]
    talk = {}
    scripted(monkeypatch, *[plan(repair_step("describe", quote, stated=stated), ANSWER)] * 2)
    body = client.post(PLANS, json={"ask": short, "repair": {}}).json()
    assert (body["state"], body["question"]) == ("question", "What is the adhesive's thickness?")
    talk["question"] = {"plan": body}
    whole = f"{short}. 0.1 mm"  # as the page joins an answer to the sentence it completes
    thick = repair_step("describe", "0.1 mm", stated=[said("adhesive.thickness", "0.1", "mm")])
    scripted(monkeypatch, plan(repair_step("describe", quote, stated=stated), thick, ANSWER))
    body = client.post(PLANS, json={"ask": whole, "repair": {}}).json()
    assert body["state"] == "proposed", body["reason"]
    done = client.post(f"{PLANS}/{body['id']}/approve", json={"repair": {}, "base": body["base"]}).json()
    first = client.post("/v1/repairs/analyze", json={"repair": done["repair"]}).json()
    talk["stated"] = {"plan": body, "approved": done, "answer": first}
    change = client.post("/v1/repairs/changes", json={"repair": done["repair"], "change": {"action": "set", "quantity": "step_length", "value": 15, "unit": "mm"}}).json()
    talk["changed"] = {"preview": change, "answer": client.post("/v1/repairs/analyze", json={"repair": change["repair"]}).json()}
    for turn in (talk["stated"], talk["changed"]):
        held, load = repair_from_dict(turn["answer"]["repair"])
        assert turn["answer"]["report"] == json.loads(json.dumps(repair_report(held, "mm-MPa", load))), "every number is the engine's own"
        assert turn["answer"]["views"]["half_length"] is None and "panel's length" in " ".join(n["words"] for n in turn["answer"]["needs"])
    unloaded = {key: value for key, value in done["repair"].items() if key != "applied"}
    talk["unloaded"] = {"answer": client.post("/v1/repairs/analyze", json={"repair": unloaded}).json()}
    assert talk["unloaded"]["answer"]["report"]["lap"]["elastic_limit_load"] == pytest.approx(first["report"]["lap"]["answer"]["elastic_limit_load"])
    # the step length compared, at the values an engineer lists and over a range where none is named (amendment 11)
    work = lambda sweep: client.post("/v1/repairs/sweeps", json={"repair": done["repair"], "sweep": sweep})  # noqa: E731
    talk["compared"] = work({"quantity": "step_length", "values": [3, 8, 15], "unit": "mm"}).json()
    talk["swept"] = work({"quantity": "step_length"}).json()
    assert [row["value"] for row in talk["compared"]["rows"]] == [3, 8, 12.5, 15] and len(talk["swept"]["rows"]) > 10
    for row in talk["compared"]["rows"]:
        held, load = repair_from_dict(done["repair"] | {"steps": done["repair"]["steps"] | {"length": row["value"]}})
        assert row["elastic_limit_load"] == pytest.approx(repair_report(held, "mm-MPa", load)["lap"]["answer"]["elastic_limit_load"], rel=1e-12)
    # the same repair stated in inches: every value in its own unit, and the same answer once it is put back
    inch, ksi, load = 25.4, 6.894757293168, 0.1751268352464
    held = done["repair"]
    inches = held | {"units": "US", "steps": held["steps"] | {"length": 12.5 / inch}, "damage": {"diameter": 25 / inch}, "applied": {"load": 100 / load},
        "adhesive": {"shear_modulus": 1000 / ksi, "shear_strength": 30 / ksi, "thickness": 0.1 / inch}}
    talk["inches"] = {"answer": client.post("/v1/repairs/analyze", json={"repair": inches}).json()}
    by_hand, again = first["report"]["lap"]["answer"], talk["inches"]["answer"]["report"]["lap"]["answer"]
    assert again["peak_shear"]["value"] * ksi == pytest.approx(by_hand["peak_shear"]["value"], rel=1e-6)
    assert again["elastic_limit_load"] * load == pytest.approx(by_hand["elastic_limit_load"], rel=1e-6)
    contract("repair-talk.json", talk)


class Tries:
    """The model as two tries of its own words, one after the other."""

    def __init__(self, *raws):
        self.raws, self.views = list(raws), []

    def plan(self, view, schema, system=None):
        self.views.append(view)
        return SimpleNamespace(raw=self.raws.pop(0), reason=None, writer="claude", model="m", call=None)


THICK_ASK = ASK.replace("0.1 mm thick", "0.2 mm thick")  # thicker than the one ply a step holds, so the engine refuses the repair


def thick(diameter: str = "25") -> dict:
    stated = [{**entry, "value": {"adhesive.thickness": "0.2", "damage.diameter": diameter}.get(entry["path"], entry["value"])} for entry in STATED]
    return plan(repair_step("describe", THICK_ASK.split(" What is")[0], stated=stated), ANSWER)


def test_a_question_back_may_name_the_engines_own_number_from_the_refusal_and_never_one_the_model_made_up():
    question = "The adhesive, 0.2 mm, is thicker than one step's ply, 0.1829 mm: which of the two should change?"
    model = Tries(thick(), plan(question=question))
    asked = kinds.make_repair_plan(model, THICK_ASK, {}, [])
    assert "0.1829 mm" in model.views[1]["refused"]["reasons"][0]
    assert asked.state == "question" and asked.question == question
    # a number the refused plan wrote and the sentence does not is quoted back in its refusal, and stays the model's own
    made_up = kinds.make_repair_plan(Tries(thick("26.5"), plan(question="Is the damage 26.5 mm across?")), THICK_ASK, {}, [])
    assert made_up.state == "refused" and "26.5" in made_up.reason
    # and nothing is remembered for the next sentence
    assert kinds.check_repair_plan(plan(question=question), THICK_ASK, {}).reasons == ["the question back writes 0.1829, which the sentence does not"]


def test_where_the_question_back_cannot_stand_the_engineer_reads_why_the_plan_was_refused():
    refused = kinds.make_repair_plan(Tries(thick(), plan(question="Should the adhesive be 0.12 mm thick?")), THICK_ASK, {}, [])
    assert refused.state == "refused" and "must be thinner than the plies of one step" in refused.reason and "question back" not in refused.reason


def test_a_description_refused_for_one_value_is_never_asked_for_every_value():
    out = kinds.check_repair_plan(thick("26.5"), THICK_ASK, {})
    assert not out.ok and out.asking is None and all("no repair is stated yet" not in reason for reason in out.reasons)
