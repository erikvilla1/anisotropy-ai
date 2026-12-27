"""The planner on a laminate worked by hand (ADR-0247): an engineer's sentence read by one call to the model into a plan of the laminate's own tools, the
checks that keep it or refuse it, only what the question needs asked for by code with what was stated kept, and the approval that works the laminate. The
contract with the page is `tests/fixtures/planner/plies-*.json`, written from these answers with ANISOTROPY_WRITE_PLANNER_FIXTURES=1. A scripted client plays
the model: nothing here calls one. Every laminate and sentence here is our own."""

import functools
import json
import uuid

import pytest
from sqlalchemy import text

from anisotropy_api import access
from anisotropy_api import plies_planner as pp
from anisotropy_api.main import PLIES_PLANS, RUN_ID_HEADER
from anisotropy_api.planner import decimal_points
from anisotropy_api.records import STALE_PLIES
from anisotropy_engine.plies_description import plies_path

from access_tokens import token
from conftest import instructions, needs_test_database
from schema_limits import assert_within_limits
from test_joint_planner import joints_api  # noqa: F401
from test_planner import calls, scripted
from test_planner_kinds import contract, run_of
from test_scarf_planner import plan, said, step, with_entry, without

STRENGTH_ASK = ("A [0/60/-60]s laminate has 0.125 mm plies: E1 145 GPa, E2 9.5 GPa, G12 5.2 GPa, nu12 0.31, strengths 2100, 1300, 55, 210 and 90 MPa. A 25 mm wide strip is pulled along 0. "
                "At what load does the first ply fail, and how?")
PLY = [said("laminate.ply_thickness", "0.125", "mm"), said("laminate.E1", "145", "GPa"), said("laminate.E2", "9.5", "GPa"), said("laminate.G12", "5.2", "GPa"), said("laminate.nu12", "0.31")]
STRENGTHS = [said(f"laminate.{key}", value, "MPa") for key, value in (("F1t", "2100"), ("F1c", "1300"), ("F2t", "55"), ("F2c", "210"), ("F6", "90"))]
STRENGTH_PLAN = plan(step("describe", "A [0/60/-60]s laminate has 0.125 mm plies", [said("laminate.layup", "[0/60/-60]s"), *PLY, *STRENGTHS, said("strip.width", "25", "mm")], True),
                     step("answer", "At what load does the first ply fail, and how?", question="At what load does the first ply fail, and how?", asks="strength"))
STRESS_ASK = ("A [0/90]2s laminate of 0.2 mm plies is pulled with 300 N/mm along 0. E1 is 40 GPa, E2 9 GPa and nu12 0.27. What are the strain and the stress in the 90 plies?")
STRESS_PLAN = plan(step("describe", "A [0/90]2s laminate of 0.2 mm plies is pulled with 300 N/mm along 0", [
    said("laminate.layup", "[0/90]2s"), said("laminate.ply_thickness", "0.2", "mm"), said("laminate.E1", "40", "GPa"), said("laminate.E2", "9", "GPa"), said("laminate.nu12", "0.27"), said("applied.Nx", "300", "N/mm")], True),
    step("answer", "What are the strain", question="What is the strain?", asks="strain"), step("answer", "the stress in the 90 plies", question="What is the stress in the 90 plies?", asks="stress"))
HOLE_ASK = ("Strip of [±45]2s glass, 1.2 in wide with a 0.2 in hole, plies 0.006 in, E1 5.6 Msi, E2 1.3 Msi, G12 0.6 Msi, v12 0.26, Xt 150, Xc 85, Yt 6, Yc 20, S 10 ksi, under 900 lbf. "
            "Take the average net stress as the laminate's. Give the net stress, the stresses along the fibres axes in the +45 plies and the Tsai-Wu strength ratio with F12 = 0.")
HOLE_PLAN = plan(step("describe", "Strip of [±45]2s glass, 1.2 in wide with a 0.2 in hole", [
    said("laminate.layup", "[±45]2s"), said("strip.width", "1.2", "in"), said("strip.hole", "0.2", "in"), said("laminate.ply_thickness", "0.006", "in"), said("laminate.E1", "5.6", "Msi"), said("laminate.E2", "1.3", "Msi"),
    said("laminate.G12", "0.6", "Msi"), said("laminate.nu12", "0.26"), *(said(f"laminate.{key}", value, "ksi") for key, value in (("F1t", "150"), ("F1c", "85"), ("F2t", "6"), ("F2c", "20"), ("F6", "10"))),
    said("applied.force", "900", "lbf"), said("applied.section", "net"), said("check.criterion", "tsai_wu"), said("check.f12_star", "0")], True),
    step("answer", "Give the net stress", question="What is the net stress?", asks="section"),
    step("answer", "the stresses along the fibres axes in the +45 plies", question="What are the stresses in the +45 plies?", asks="stress"),
    step("answer", "the Tsai-Wu strength ratio with F12 = 0", question="What is the Tsai-Wu strength ratio?", asks="strength"))
COMPARE_ASK = "E1 is 160 GPa, E2 9 GPa, G12 5.5 GPa and nu12 0.3. How do the laminate moduli of [0/45/-45/90]s and [0/0/45/-45]s compare?"
COMPARE_PLAN = plan(step("describe", "E1 is 160 GPa, E2 9 GPa, G12 5.5 GPa and nu12 0.3", [said("laminate.E1", "160", "GPa"), said("laminate.E2", "9", "GPa"), said("laminate.G12", "5.5", "GPa"), said("laminate.nu12", "0.3")], True),
                    step("compare", "How do the laminate moduli of [0/45/-45/90]s and [0/0/45/-45]s compare?", [said("laminate.layup", "[0/45/-45/90]s"), said("laminate.layup", "[0/0/45/-45]s")],
                         question="How do the two layups' moduli compare?", asks="stiffness"))


def checked_plan(raw: dict, ask: str, table: dict | None = None):
    return pp.check_plies_plan(raw, decimal_points(ask), table or {})


def worked(raw: dict, ask: str, table: dict | None = None) -> dict:
    checked = checked_plan(raw, ask, table)
    assert not checked.reasons, checked.reasons
    return pp.worked(table or {}, checked.steps)


@functools.lru_cache
def the_strip() -> dict:
    return worked(STRENGTH_PLAN, STRENGTH_ASK)


def change(ask: str, *entries: dict, table: dict | None = None) -> dict:
    """What a sentence that only states values leaves of a laminate."""
    ask = decimal_points(ask)
    return worked(plan(step("describe", ask, entries, False)), ask, table or the_strip()["table"])


# ------------------------------------------------------------------------------------------- what the model is shown and asked for

def test_the_model_sees_the_laminates_values_and_never_its_name():
    held = change("It is Acme tape", said("laminate.name", "Acme tape"))["table"]
    view = pp.plies_view("What fails first?", held)
    assert held["laminate"]["name"] == "Acme tape" and "Acme" not in json.dumps(view["laminate"]) and view["laminate"]["strip"]["width"] == "25 mm"
    assert [tool["name"] for tool in view["tools"]] == ["describe", "answer", "compare"] == list(pp.PLIES_TOOLS)
    assert pp.plies_view("x", {})["laminate"] is None and "typical" not in view
    assert_within_limits(pp.plies_schema())


def test_every_path_the_model_is_shown_is_one_the_engine_takes_and_the_other_way_round():
    from anisotropy_engine.plies_description import _TABLES
    assert all(plies_path(path) for path in pp.PATH_WORDS)
    assert {f"{table}.{key}" for table, keys in _TABLES.items() for key in keys if key != "library"} | {"units"} == set(pp.PATH_WORDS)


# ------------------------------------------------------------------------------------------- a layup and a value, written as engineers write them

@pytest.mark.parametrize("words, value, angles", [
    ("[0/90]2s", "[0/90]2s", [0, 90, 0, 90, 90, 0, 90, 0]), ("[0₂/±45]ₛ", "[0_2/±45]s", [0, 0, 45, -45, -45, 45, 0, 0]), ("[+30/-30]s", "[+30/-30]s", [30, -30, -30, 30]), ("[+30 / -30]s", "[+30/-30]s", [30, -30, -30, 30]),
    ("[(0/90)_2]_s", "[(0/90)2]s", [0, 90, 0, 90, 90, 0, 90, 0]), ("[0°/45°/−45°/90°]s", "[0/45/-45/90]s", [0, 45, -45, 90, 90, -45, 45, 0]), ("[+-45]s", "[±45]s", [45, -45, -45, 45]), ("a single ply at 30°", "[30]", [30]),
    ("a unidirectional laminate", "[0]", [0]), ("8 plies, all plies along 0", "[0]8", [0] * 8),
    ("[0_2/90]_s", "[0_2/90]s", [0, 0, 90, 90, 0, 0]), ("[(±45)2/0] symmetric", "[(±45)2/0]s", [45, -45, 45, -45, 0, 0, -45, 45, -45, 45]), ("(0/90)s", "[0/90]s", [0, 90, 90, 0]), ("[0/45/-45/90]T", "[0/45/-45/90]", [0, 45, -45, 90])])
def test_a_layup_is_read_however_it_is_printed(words, value, angles):
    left = change(f"Make it {words} now", said("laminate.layup", value))
    assert left["report"]["angles"] == angles


@pytest.mark.parametrize("words, entry, held", [
    ("E1 is 20 x 10^6 psi", said("laminate.E1", "20 x 10^6", "psi"), ("laminate", "E1", 137895)),
    ("Strain it to 4000 microstrain", said("applied.ex", "4000", "microstrain"), ("applied", "ex", 0.004)),
    ("Strain it to 0.4 %", said("applied.ex", "0.4", "%"), ("applied", "ex", 0.004)),
    ("Strain it to 0.004", said("applied.ex", "0.004"), ("applied", "ex", 0.004)),
    ("Pull it with 9 kN", said("applied.force", "9", "kN"), ("applied", "force", 9000)),
    ("Pull it with 2,000 lbf", said("applied.force", "2,000", "lbf"), ("applied", "force", 8896.44)),
    ("It is in compression under 4 kN", said("applied.force", "4", "kN"), ("applied", "force", -4000)),
    ("Its ply is 5.5 mils thick", said("laminate.ply_thickness", "5.5", "mils"), ("laminate", "ply_thickness", 0.1397)),
    ("Mx is 12 N·mm/mm", said("applied.Mx", "12", "N·mm/mm"), ("applied", "Mx", 12)),
    ("The strip is 1/2 in wide", said("strip.width", "0.5", "in"), ("strip", "width", 12.7)),
])
def test_a_value_is_read_with_its_own_unit(words, entry, held):
    entries = [entry, *([said("applied.direction", "compression")] if "compression" in words else [])]
    table = change(words, *entries)["table"]
    assert table[held[0]][held[1]] == pytest.approx(held[2], rel=1e-4)


@pytest.mark.parametrize("words, entry, reason", [
    ("Make it [0/90]4s", said("laminate.layup", "[0/45]4s"), "not a layup the sentence writes"),
    ("Pull it with 9 kN", said("applied.force", "8", "kN"), "not a number the sentence writes"),
    ("Check it by Tsai-Hill", said("check.criterion", "tsai_wu"), "does not name tsai_wu"),
    ("Its hole is 5 mm", said("applied.section", "net"), "applied.section is not stated"),
    ("Pull it with 9 kN", said("applied.direction", "compression"), "does not say that the laminate is pushed"),
    ("Strain it to 4000", said("applied.ex", "4000"), "is a strain, and 4000 is none"),
])
def test_a_value_that_is_not_the_sentences_is_refused(words, entry, reason):
    checked = checked_plan(plan(step("describe", words, [entry], False)), words, the_strip()["table"])
    assert any(reason in why for why in checked.reasons), checked.reasons


def test_a_push_is_not_worked_as_a_pull():
    ask = "It carries 4 kN in compression. Does it hold?"
    raw = plan(step("describe", "It carries 4 kN in compression", [said("applied.force", "4", "kN")], False), step("answer", "Does it hold?", question="Does it hold?", asks="strength"))
    assert any(pp.PUSHED in why for why in checked_plan(raw, ask, the_strip()["table"]).reasons)
    done = worked(with_entry(raw, "applied.direction", "compression"), ask, the_strip()["table"])
    assert done["report"]["force"] == pytest.approx(-4) and "buckling" in done["report"]["not_checked"]
    assert not pp.pushed("strengths: 2100 MPa in tension and 1300 MPa in compression")


# ------------------------------------------------------------------------------------------- plans worked, and only what is needed asked for

def test_the_first_plys_failure_is_worked_with_no_length_and_no_tabs():
    strength = the_strip()["report"]["strength"]
    assert the_strip()["missing"] == [] and strength["force"] == pytest.approx(strength["stress"][0] * 25 * 0.75 / 1e3) and strength["ratio"] is None


def test_a_value_the_answer_does_not_need_is_not_asked_for():
    done = worked(STRESS_PLAN, STRESS_ASK)  # a cross-ply pulled along a fibre: no shear modulus moves it
    assert done["missing"] == [] and done["report"]["unstated"] == ["G12"] and done["report"]["constants"]["Gxy"] is None
    moduli = plan(STRESS_PLAN["steps"][0], step("answer", "What are the strain", question="What are its stiffness matrices?", asks="matrices"))
    assert worked(moduli, STRESS_ASK)["missing"] == ["the ply's shear modulus"]


def test_the_plies_a_question_names_go_with_it():
    steps = checked_plan(STRESS_PLAN, STRESS_ASK).steps
    assert steps[2]["change"] == {"asks": "stress", "angles": [90.0]} and steps[1]["change"] == {"asks": "strain"}
    steps = checked_plan(HOLE_PLAN, HOLE_ASK).steps
    assert [s["change"] for s in steps[1:]] == [{"asks": "section"}, {"asks": "stress", "angles": [45.0]}, {"asks": "strength"}]


def test_a_hole_with_the_net_stress_taken_as_the_laminates():
    done = worked(HOLE_PLAN, HOLE_ASK)["report"]
    net = 900 / (1.0 * 8 * 0.006) / 1000
    assert done["section"]["net"] == pytest.approx(net) and done["strength"]["criterion"] == "tsai_wu" and done["strength"]["f12_star"] == 0 and not done["strength"]["f12_taken"]
    faces = done["plies"][0]["faces"][0]["stress_12"]
    assert abs(faces[2]) == pytest.approx(net / 2) and faces[0] + faces[1] == pytest.approx(net)  # a pull of a ±45: half of it in shear


def test_what_is_missing_is_asked_for_once_and_the_answer_completes_it():
    left = worked(without(STRENGTH_PLAN, "laminate.E2", "laminate.nu12"), STRENGTH_ASK)
    assert left["report"] is None and left["missing"] == ["the ply's modulus across its fibres", "the ply's Poisson's ratio"] and left["question"].endswith("?")
    full = worked(plan(step("describe", "9.5 GPa and 0.31", [said("laminate.E2", "9.5", "GPa"), said("laminate.nu12", "0.31")], False)), "9.5 GPa and 0.31", left["table"])
    assert full["report"]["strength"] == the_strip()["report"]["strength"]
    bare = plan(step("describe", "A [0/90]s laminate", [said("laminate.layup", "[0/90]s")], True), step("answer", "what load does it take?", question="What load does it take?", asks="strength"))
    assert worked(bare, "A [0/90]s laminate, what load does it take?")["missing"] == ["the ply's strengths: along and across its fibres in tension and in compression, and in shear"]


def test_two_layups_are_compared_with_none_stated():
    done = worked(COMPARE_PLAN, COMPARE_ASK)
    rows = done["compared"][2]["rows"]
    assert done["report"] is None and done["missing"] == [] and done["compared"][2]["asks"] == "stiffness" and rows[1]["Ex"] > rows[0]["Ex"] > 0


@pytest.mark.parametrize("entry, words", [
    (said("laminate.E2", "9.5", "MPa"), "E2 = 0.0095 GPa is outside what a ply's E2 is"), (said("laminate.ply_thickness", "0.125", "in"), "25.4 times"), (said("laminate.E2", "200", "GPa"), "E2 (200 GPa) is larger than E1")])
def test_a_unit_that_may_have_slipped_is_said_with_the_answer(entry, words):
    ask = f"Its {entry['path']} is {entry['value']} {entry['unit']}"
    assert any(words in line for line in change(ask, entry)["report"]["warnings"]), change(ask, entry)["report"]["warnings"]
    assert the_strip()["report"]["warnings"] == []


def test_typical_values_come_from_the_library_only_where_they_are_asked_for():
    from anisotropy_api import typical_values
    ply = typical_values.shown()["plies"][0]
    ask = f"A [0/90]s laminate is 25 mm wide. Use typical published values for the ply {ply['name']}. What is its modulus?"
    raw = plan(step("describe", "A [0/90]s laminate is 25 mm wide", [said("laminate.layup", "[0/90]s"), said("laminate.library", ply["id"]), said("strip.width", "25", "mm")], True),
               step("answer", "What is its modulus?", question="What is its modulus?", asks="stiffness"))
    checked = checked_plan(raw, ask)
    assert not checked.reasons, checked.reasons
    assert "Typical published values, not design values" in checked.steps[0]["line"] and pp.worked({}, checked.steps)["report"]["constants"]["Ex"] > 0


def test_values_without_units_are_asked_about():
    ask = "A [0/90]s laminate with E1 140 and E2 10 is pulled. What is its modulus?"
    checked = checked_plan(plan(step("describe", "A [0/90]s laminate with E1 140 and E2 10 is pulled", [said("laminate.layup", "[0/90]s"), said("laminate.E1", "140"), said("laminate.E2", "10")], True),
                                step("answer", "What is its modulus?", question="What is its modulus?", asks="stiffness")), ask)
    assert checked.asking == "Which units are these values in?"


# ------------------------------------------------------------------------------------------- over the API

def a_plan(client, ask: str, table: dict | None = None) -> dict:
    asked = client.post(PLIES_PLANS, json={"ask": ask, "laminate": table or {}})
    assert asked.status_code == 200, asked.text
    return asked.json()


@needs_test_database
@pytest.mark.parametrize("name, raw, ask", [("strength", STRENGTH_PLAN, STRENGTH_ASK), ("stress", STRESS_PLAN, STRESS_ASK), ("hole", HOLE_PLAN, HOLE_ASK), ("compare", COMPARE_PLAN, COMPARE_ASK),
                                            ("missing", without(STRENGTH_PLAN, "laminate.E2", "laminate.nu12"), STRENGTH_ASK.replace(" E2 9.5 GPa,", "").replace(" nu12 0.31,", ""))])
def test_a_laminate_is_planned_approved_and_worked(joints_api, monkeypatch, name, raw, ask):  # noqa: F811
    model = scripted(monkeypatch, raw)
    client = joints_api.client
    body = a_plan(client, ask)
    assert (body["state"], body["kind"], body["project"], [s["tool"] for s in body["steps"]]) == ("proposed", "plies", None, [s["tool"] for s in raw["steps"]])
    assert len(model.asked) == 1 and len(calls(joints_api.engine)) == 1 and instructions(model.asked[0]) == pp.SPECIALIST.instructions
    with joints_api.engine.connect() as connection:
        named = connection.execute(text("SELECT planner FROM agent_plans WHERE id = :id"), {"id": body["id"]}).scalar()
    assert named == "plies"
    at = f"{PLIES_PLANS}/{body['id']}/approve"
    assert client.post(at, json={"laminate": {}, "base": body["base"]}, headers={access.HEADER: token(email="other@example.com")}).status_code == 404
    done = client.post(at, json={"laminate": {}, "base": body["base"]})
    assert done.status_code == 200, done.text
    approved = done.json()
    contract(f"plies-{name}.json", {"proposed": body, "approved": approved})
    assert approved["plan"]["state"] == "done" and {s["state"] for s in approved["plan"]["steps"]} == {"done"}
    if name == "missing":
        assert approved["report"] is None and approved["question"].endswith("?") and approved["laminate"]["laminate"]["E1"] == 145000
    elif name == "compare":
        assert approved["report"] is None and approved["missing"] == [] and len(approved["compared"]["2"]["rows"]) == 2
    else:
        assert approved["report"] == json.loads(json.dumps(worked(raw, ask)["report"])) and approved["missing"] == []
    assert client.post(at, json={"laminate": {}, "base": body["base"]}).status_code == 409, "approved once"
    assert run_of(joints_api.engine, done.headers[RUN_ID_HEADER]).endpoint == f"{PLIES_PLANS}/{{plan_id}}/approve"


@needs_test_database
def test_a_laminate_changed_since_its_plan_is_409(joints_api, monkeypatch):  # noqa: F811
    scripted(monkeypatch, STRENGTH_PLAN)
    client = joints_api.client
    body = a_plan(client, STRENGTH_ASK)
    stale = client.post(f"{PLIES_PLANS}/{body['id']}/approve", json={"laminate": {"units": "US"}, "base": body["base"]})
    assert stale.status_code == 409 and stale.json()["detail"] == STALE_PLIES
    assert client.post(f"{PLIES_PLANS}/{uuid.uuid4()}/approve", json={"laminate": {}, "base": body["base"]}).status_code == 404


def test_a_factor_of_safety_and_a_value_no_step_uses_are_said_by_the_server():
    left = lambda more: [(part["reason"], part["quote"]) for part in pp.check_plies_plan(STRENGTH_PLAN, STRENGTH_ASK.replace("At what load", f"{more} At what load"), {}).unread]  # noqa: E731
    [(reason, quote)] = left("It must carry 3 kN with a factor of safety of 1.5.")
    assert reason == "no_factor" and "1.5" in quote
    [(reason, quote)] = left("It must carry 3 kN.")
    assert reason == "not_used" and "3 kN" in quote
    assert pp.check_plies_plan(STRENGTH_PLAN, STRENGTH_ASK, {}).unread == []
