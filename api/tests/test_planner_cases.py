"""A whole problem in one message (ADR-0144 amendment 5): a layup written whole is one step, a plan holds up to 24 steps, and a sentence that
asks the same of several cases is planned one case at a time, each step reading its own case's words and those every case shares."""

import importlib.util
import json
from pathlib import Path

from anisotropy_api import planner
from anisotropy_api import setup_tools as tools
from anisotropy_api.main import app
from anisotropy_api.schemas import PlanOutput

from conftest import needs_test_database
from test_planner import COUPON, PLATE, plan, planning, project, scripted, step  # noqa: F401  (planning is a fixture)

# a made-up problem of two cases, as an engineer states one: no benchmark's words
SENTENCE = ("A coupon of IM7/8552 is pulled by a force. Layups, bottom ply first: a. [0/45/90]s pulled with 10 kN; "
            "b. [45/-45]s pulled with 6 kN. For each layup, run it and tell me which ply fails first.")
CASE_A = "a. [0/45/90]s pulled with 10 kN"
CASE_B = "b. [45/-45]s pulled with 6 kN"


def of_case(raw: dict, case: str | None, cases: tuple[str, ...] = (CASE_A, CASE_B)) -> dict:
    return {**raw, "cases": list(cases), "case": case}


def case_plan(layup: str, quote: str, newtons: str) -> dict:
    return plan(step("layup", layup, value=layup),
                step("setting", "pulled by a force", key="control", value="force"),
                step("setting", quote, key="value", value=newtons, unit="kN"),
                step("run", "run it"),
                step("answer", "tell me which ply fails first", question="Which ply fails first?"))


PLAN_A = of_case(case_plan("[0/45/90]s", "pulled with 10 kN", "10"), CASE_A)
PLAN_B = of_case(case_plan("[45/-45]s", "pulled with 6 kN", "6"), CASE_B)


# ------------------------------------------------------------------------------------------------- a layup written whole

def test_a_layup_written_whole_is_one_step_set_by_the_setups_own_reader():
    sentence = "lay it up as [±45/0₂]s and run it"
    checked = planner.check_plan(plan(step("layup", "lay it up as [±45/0₂]s", value="[±45/0₂]s"), step("run", "run it")), sentence, COUPON)
    assert checked.ok, checked.reasons
    assert checked.steps[0]["change"] == {"action": "layup", "value": "[±45/0₂]s"}
    assert checked.steps[0]["line"] == "Layup, bottom ply first: [0/90]s → [45/-45/0/0]s (8 plies)"
    assert [s["tool"] for s in checked.steps] == ["layup", "check", "run", "qa"]
    after = tools.change_setup(COUPON, planner.changes_of(checked.steps)).content["form"]
    assert [after[f"ply_{n}"] for n in range(1, 6)] == ["45", "-45", "0", "0", ""] and after["symmetric"] == "yes"


def test_a_layup_written_as_a_list_of_its_angles_is_one_step_where_a_row_for_each_ply_crowds_the_plan_past_its_most_steps():
    # a made-up coupon whose plies are listed, no brackets (ADR-0144 amendment 17): the planner's words and the layup tool's take the
    # list as one layup step, which the setup's own reader reads as it reads a bracketed layup
    angles = "45, -45, 0, 90, 90, 0, -45, 45"
    sentence = (f"A coupon 250 mm long and 25 mm wide, plies from the bottom face up: {angles} degrees, 0.125 mm each. "
                "E1 140 GPa, E2 9 GPa, G12 5 GPa, nu12 0.3, Xt 2200 MPa, Xc 1200 MPa, Yt 50 MPa, Yc 200 MPa, S 80 MPa, "
                "pulled by a force of 20 kN. Run it and tell me the strain, the largest stress, the first ply to fail, its criterion and the margin.")
    rows = [step("size", "250 mm long", key="length", value="250", unit="mm"), step("size", "25 mm wide", key="width", value="25", unit="mm"),
            step("stack", "0.125 mm each", key="ply_thickness", value="0.125", unit="mm"),
            *(step("material", f"{name} {value} {unit}", key=f"own_{key}", value=value, unit=unit) for name, key, value, unit in (
                ("E1", "E1", "140", "GPa"), ("E2", "E2", "9", "GPa"), ("G12", "G12", "5", "GPa"), ("Xt", "F1t", "2200", "MPa"),
                ("Xc", "F1c", "1200", "MPa"), ("Yt", "F2t", "50", "MPa"), ("Yc", "F2c", "200", "MPa"), ("S", "F6", "80", "MPa"))),
            step("material", "nu12 0.3", key="own_nu12", value="0.3"), step("setting", "pulled by a force", key="control", value="force"),
            step("setting", "20 kN", key="value", value="20", unit="kN")]
    asks = [step("run", "Run it"), *(step("answer", words, question=f"What is {words}?") for words in
                                     ("the strain", "the largest stress", "the first ply to fail", "its criterion", "the margin"))]
    listed = planner.check_plan(plan(step("layup", angles, value=angles), *rows, *asks), sentence, COUPON)
    assert listed.ok, listed.reasons
    # the software's own two: no tabs, as none are stated (amendment 39), and the library material left blank for the ply stated whole (43)
    assert len(listed.steps) == 1 + len(rows) + len(asks) + 2 + 2
    assert [s["line"] for s in listed.steps if (s.get("change") or {}).get("key") == "library"] != []
    assert listed.steps[0]["change"] == {"action": "layup", "value": angles}
    assert listed.steps[0]["line"] == "Layup, bottom ply first: [0/90]s → [45/-45/0/90/90/0/-45/45] (8 plies)"
    after = tools.change_setup(COUPON, planner.changes_of(listed.steps)).content["form"]
    assert [after[f"ply_{n}"] for n in range(1, 10)] == ["45", "-45", "0", "90", "90", "0", "-45", "45", ""]
    plies = [step("stack", angles, key=f"ply_{n}", value=a.strip()) for n, a in enumerate(angles.split(","), 1)]
    by_rows = planner.check_plan(plan(*plies, *rows, *asks), sentence, COUPON)
    assert by_rows.reasons == [f"the plan has {8 + len(rows) + len(asks) + 2} steps with the checks the software adds; a plan has at most 24"]


def test_a_layup_the_sentence_does_not_write_or_the_form_cannot_hold_is_refused():
    sentence = "lay it up as [±45/0₂]s and run it"
    other = planner.check_plan(plan(step("layup", "lay it up as [±45/0₂]s", value="[0/90/45]s"), step("run", "run it")), sentence, COUPON)
    assert other.reasons == ["step 1: its layup is not written so in the sentence: copy it as written, brackets and all"]
    rows = len(tools._ply_keys())
    long = "[" + "/".join(["0", "90"] * rows) + "]"
    too_many = planner.check_plan(plan(step("layup", long, value=long), step("run", "run it")), f"use {long} and run it", COUPON)
    assert too_many.reasons == [f"step 1: {long} lists {2 * rows} plies; the form holds {rows}"]
    isotropic = {**COUPON, "form": {**COUPON["form"], "test": "open-hole tension", "material_kind": "isotropic"}}
    flat = planner.check_plan(plan(step("layup", "lay it up as [±45/0₂]s", value="[±45/0₂]s"), step("run", "run it")), sentence, isotropic)
    assert flat.reasons == ["step 1: the material is isotropic, so it has no plies: set Material kind to plies first"]


def test_a_plate_takes_a_layup_step_too_and_a_stack_that_mirrors_itself_is_set_by_its_half_when_it_is_long():
    rows = len(tools._ply_keys())
    half = ["45", "0", "-45", "90"] * (rows // 4) + ["0"] * (rows % 4)
    stack = "[" + "/".join(half + half[::-1]) + "]"
    checked = planner.check_plan(plan(step("layup", stack, value=stack), step("run", "run it")), f"use {stack} and run it", PLATE)
    assert checked.ok, checked.reasons
    form = tools.change_setup(PLATE, planner.changes_of(checked.steps)).content["form"]
    assert [form[f"ply_{n}"] for n in range(1, rows + 1)] == half and form["symmetric"] == "yes"


# ------------------------------------------------------------------------------------------------- several cases, one at a time

def test_a_sentence_of_several_cases_plans_the_first_from_its_own_words():
    checked = planner.check_plan(PLAN_A, SENTENCE, COUPON)
    assert checked.ok, checked.reasons
    assert (checked.cases, checked.case) == ([CASE_A, CASE_B], CASE_A)
    assert [s["tool"] for s in checked.steps] == ["layup", "setting", "setting", "check", "run", "qa", "answer"]
    assert checked.steps[0]["line"] == "Layup, bottom ply first: [0/90]s → [0/45/90]s (6 plies)"


def test_the_next_case_is_planned_after_those_done_and_in_the_sentences_order():
    after_a = planner.check_plan(PLAN_B, SENTENCE, COUPON, [CASE_A])
    assert after_a.ok, after_a.reasons
    assert (after_a.cases, after_a.case) == ([CASE_A, CASE_B], CASE_B)
    assert planner.check_plan(PLAN_B, SENTENCE, COUPON).reasons[0] == (
        "case 1 of 2 is the next to plan: plan it alone, with its words as the case")
    assert planner.check_plan(PLAN_A, SENTENCE, COUPON, [CASE_A]).reasons[0] == (
        "case 2 of 2 is the next to plan: plan it alone, with its words as the case")
    assert planner.check_plan(PLAN_B, SENTENCE, COUPON, [CASE_A, CASE_B]).reasons == ["every case the sentence states was planned before"]


def test_a_value_of_another_case_is_refused_whichever_words_the_step_quotes():
    theirs = of_case(case_plan("[0/45/90]s", "pulled with 6 kN", "6"), CASE_A)
    assert planner.check_plan(theirs, SENTENCE, COUPON).reasons == [
        "step 3: its words are another case's, and this plan sets up case 1"]
    shared = of_case(case_plan("[0/45/90]s", "pulled by a force", "6"), CASE_A)
    assert planner.check_plan(shared, SENTENCE, COUPON).reasons == [
        "step 3: 6 is not a number the sentence writes; a value is copied as written and the tools convert it"]
    layup = of_case(case_plan("[45/-45]s", "pulled with 10 kN", "10"), CASE_A)
    assert planner.check_plan(layup, SENTENCE, COUPON).reasons == ["step 1: its words are another case's, and this plan sets up case 1"]


def test_cases_must_be_the_sentences_words_and_hold_those_planned_before():
    made_up = of_case(PLAN_A, CASE_A, (CASE_A, "c. [90]s pulled with 1 kN"))
    assert planner.check_plan(made_up, SENTENCE, COUPON).reasons == [
        "case 2 is not words of the sentence: each case is the words that state it, copied as written (its parts joined by …, "
        "when the sentence states them apart)"]
    none = {**PLAN_B, "cases": [], "case": None}
    assert planner.check_plan(none, SENTENCE, COUPON, [CASE_A]).reasons[0] == (
        "the sentence's cases were planned one at a time before this plan, and it lists none: list them under cases and plan the next")
    other = of_case(PLAN_B, CASE_B, (CASE_B, "For each layup, run it"))
    assert planner.check_plan(other, SENTENCE, COUPON, [CASE_A]).reasons[0] == (
        "the cases planned before are not all among the cases listed: list the sentence's cases as before")


def test_one_case_is_none_and_another_cases_words_are_not_said_unread():
    one = "A coupon of IM7/8552 is pulled by a force. Layup a. [0/45/90]s pulled with 10 kN: run it and tell me which ply fails first."
    single = of_case(PLAN_A, CASE_A, ("a. [0/45/90]s pulled with 10 kN",))
    checked = planner.check_plan(single, one, COUPON)
    assert checked.ok and (checked.cases, checked.case) == ([], None)
    unread = {**PLAN_A, "unread": [{"quote": CASE_B, "reason": "not_offered"}]}
    assert planner.check_plan(unread, SENTENCE, COUPON).unread == []


def test_a_sentence_of_several_layups_asked_of_each_with_no_cases_listed_is_planned_again():
    """The real-model check of 2026-12-05: the model planned the first layup of a sentence of two, asked "for each", and listed no
    cases, so the second would never have been planned. Two layups written whole and an "each" are cases; one layup changed into
    another is not."""
    reason = ("the sentence writes 2 layups ([0/45/90]s, [45/-45]s), each its own case: list the words that state each case under "
              "cases, in the sentence's order, and plan the first alone")
    unlisted = {**PLAN_A, "cases": [], "case": None}
    assert planner.check_plan(unlisted, SENTENCE, COUPON).reasons == [reason]
    assert planner.check_plan(of_case(PLAN_A, CASE_A, (CASE_A,)), SENTENCE, COUPON).reasons == [reason]
    assert planner.check_plan(PLAN_A, SENTENCE, COUPON).ok
    change = "change the layup from [0/90]s to [0/45/90]s and run it"
    assert planner.check_plan(plan(step("layup", "to [0/45/90]s", value="[0/45/90]s"), step("run", "run it")), change, COUPON).ok
    both = "run [0/45/90]s and [45/-45]s, both pulled with 10 kN"
    assert planner.unlisted_cases_reason(both, []) is not None and planner.unlisted_cases_reason(both, ["[0/45/90]s", "[45/-45]s"]) is None
    assert planner.unlisted_cases_reason("run each of them with [0/45/90]s", []) is None  # one layup is one case


def test_several_layups_are_cases_however_they_are_listed_and_one_changed_into_another_is_not():
    """Amendment 13: the cases are the layups stated, not the word "each": "for all three", "layups a to d", a table. The page's
    `caseLayups` reads the same sentences the same way (tests/studio-chat.test.ts)."""
    listed = {
        "Pull [0/90]2s, [30/-30]2s and [0/±45/90]s with 5 kN and give me the largest stress for all three.": 3,
        "Layups a to d: a [0/90]2s, b [30/-30]2s, c [0/±45/90]s, d [90/0]2s. Report the largest stress.": 4,
        "| Layup | Force |\n| --- | --- |\n| [0/90]2s | 5 kN |\n| [30/-30]2s | 4 kN |\nGive the largest stress.": 2,
        "[0/90]2s and [45/-45]2s, both pulled with 5 kN": 2,
    }
    for sentence, count in listed.items():
        assert len(planner.case_layups(sentence)) == count, sentence
        assert planner.unlisted_cases_reason(sentence, []) is not None, sentence
    for change in ("change the layup from [0/90]2s to [45/-45]2s", "make it [45/-45]2s instead of [0/90]2s", "[0/90]2s -> [45/-45]2s",
                   "replace [0/90]2s with [45/-45]2s and run it", "make it [0/90]2s, that is [0/90/0/90]s, and run it"):
        assert planner.case_layups(change) == [], change
        assert planner.unlisted_cases_reason(change, []) is None, change
    # one layup written in two ways builds the same plies: one case (amendment 30); the same angles unmirrored are another layup
    for one in ("[0/90]s, that is [0/90/90/0], pulled with 5 kN", "[0/90]2s ([0/90/0/90]s) pulled with 5 kN"):
        assert planner.case_layups(one) == [], one
    assert planner.case_layups("[0/90]s and [0/90], both pulled with 5 kN") == ["[0/90]s", "[0/90]"]


def test_the_real_model_check_reads_the_cases_as_the_route_answers_them(monkeypatch):
    """The real-model check of 2026-12-05 read "lists 0 cases" of a plan the checks had kept, so one with its cases listed: the check's
    reader of the plans route (`coupon_plans` in scripts/assistant-live.py) left out the two keys the bank's `cases` and `case` are read
    from. It answers them now, as the route does, and no key the route does not."""
    spec = importlib.util.spec_from_file_location("assistant_live", Path(__file__).resolve().parents[2] / "scripts" / "assistant-live.py")
    live = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(live)
    monkeypatch.setattr(app.state, "assistant", None, raising=False)  # the app has not started here: `scripted` sets it
    model = scripted(monkeypatch, PLAN_A)
    answer = live.coupon_plans(app.state.assistant, {"ask": SENTENCE, "content": COUPON})
    assert (answer["state"], answer["cases"], answer["case"]) == ("proposed", [CASE_A, CASE_B], CASE_A)
    assert set(answer) <= set(PlanOutput.model_fields)
    assert len(model.asked) == 1


def test_the_model_is_shown_the_cases_done_and_asked_for_the_cases():
    view = planner.plan_view(SENTENCE, COUPON, None, [CASE_A])
    assert view["cases_done"] == [CASE_A]
    schema = planner.plan_schema(COUPON)
    assert schema["properties"]["cases"] == {"type": "array", "items": {"type": "string"}}
    assert list(schema["properties"])[:2] == ["cases", "case"]  # said before any step is written
    assert "layup" in schema["properties"]["steps"]["items"]["properties"]["tool"]["enum"]


@needs_test_database
def test_each_case_is_its_own_plan_kept_with_the_cases_and_read_back(planning, monkeypatch):
    model = scripted(monkeypatch, PLAN_A, PLAN_B)
    pid = project(planning.client, COUPON)
    first = planning.client.post(f"/v1/projects/{pid}/plans", json={"ask": SENTENCE}).json()
    assert (first["state"], first["cases"], first["case"]) == ("proposed", [CASE_A, CASE_B], CASE_A)
    again = planning.client.get(f"/v1/projects/{pid}/plans/{first['id']}").json()
    assert (again["cases"], again["case"]) == ([CASE_A, CASE_B], CASE_A)
    second = planning.client.post(f"/v1/projects/{pid}/plans", json={"ask": SENTENCE, "cases_done": [CASE_A]}).json()
    assert (second["state"], second["case"]) == ("proposed", CASE_B)
    shown = json.loads(model.asked[1]["messages"][0]["content"])
    assert shown["cases_done"] == [CASE_A]
    too_many = planning.client.post(f"/v1/projects/{pid}/plans", json={"ask": SENTENCE, "cases_done": ["x"] * 9})
    assert too_many.status_code == 422


# ------------------------------------------------------------------------------------------------- loadings as cases (amendment 14)

# a made-up problem of two layups each loaded two ways, the layups and the loadings stated apart: no benchmark's words
TWO_WAYS = ("A coupon of IM7/8552. Layups, bottom ply first: a. [0/45/90]s; b. [45/-45]s. Pull each coupon twice: once by a 0.5 mm "
            "travel of the top grip, once by a force of 8 kN for a and 5 kN for b. Tell me the largest stress each time.")
TRAVEL = "once by a 0.5 mm travel of the top grip"
A_TRAVEL, A_FORCE = f"a. [0/45/90]s … {TRAVEL}", "a. [0/45/90]s … 8 kN for a"
B_TRAVEL, B_FORCE = f"b. [45/-45]s … {TRAVEL}", "b. [45/-45]s … 5 kN for b"
LOADINGS = (A_TRAVEL, A_FORCE, B_TRAVEL, B_FORCE)


def loading_plan(layup: str, control: str, quote: str, value: str, unit: str) -> dict:
    return plan(step("layup", layup, value=layup),
                step("setting", quote, key="control", value=control),
                step("setting", quote, key="value", value=value, unit=unit),
                step("run", "Pull each coupon twice"),
                step("answer", "Tell me the largest stress each time", question="What is the largest stress?"))


def test_one_coupon_loaded_two_ways_is_a_case_for_each_loading_its_layups_and_loadings_stated_apart():
    # the coupon is pulled by a force before the first case; "a 0.5 mm travel" names displacement control, as "8 kN" names force
    pulled = {**COUPON, "form": {**COUPON["form"], "control": "force", "value": "10"}}
    first = of_case(loading_plan("[0/45/90]s", "displacement", TRAVEL, "0.5", "mm"), A_TRAVEL, LOADINGS)
    checked = planner.check_plan(first, TWO_WAYS, pulled)
    assert checked.ok, checked.reasons
    assert (checked.cases, checked.case) == (list(LOADINGS), A_TRAVEL)
    second = of_case(loading_plan("[0/45/90]s", "force", "8 kN for a", "8", "kN"), A_FORCE, LOADINGS)
    after = planner.check_plan(second, TWO_WAYS, COUPON, [A_TRAVEL])
    assert after.ok, after.reasons
    assert after.case == A_FORCE
    # the case's own words are both of its places; another case's are blanked, the travel the force case does not share among them
    own = planner.own_words(TWO_WAYS, list(LOADINGS), A_FORCE)
    assert "a. [0/45/90]s" in own and "8 kN for a" in own
    assert "b. [45/-45]s" not in own and "5 kN for b" not in own and TRAVEL not in own
    assert TRAVEL in planner.own_words(TWO_WAYS, list(LOADINGS), B_TRAVEL)


def test_a_loading_of_another_case_is_refused_and_a_case_must_be_the_sentences_words_in_each_of_its_places():
    theirs = of_case(loading_plan("[0/45/90]s", "force", "5 kN for b", "5", "kN"), A_FORCE, LOADINGS)
    assert planner.check_plan(theirs, TWO_WAYS, COUPON, [A_TRAVEL]).reasons[0] == (
        "step 2: its words are another case's, and this plan sets up case 2")
    made_up = of_case(loading_plan("[0/45/90]s", "displacement", TRAVEL, "0.5", "mm"), A_TRAVEL,
                      (A_TRAVEL, "a. [0/45/90]s … once by a 2 mm travel"))
    assert planner.check_plan(made_up, TWO_WAYS, COUPON).reasons[0].startswith("case 2 is not words of the sentence")
    assert planner.case_parts(A_TRAVEL) == ["a. [0/45/90]s", TRAVEL]
    assert planner.case_parts("a. [0/45/90]s ... 8 kN for a") == ["a. [0/45/90]s", "8 kN for a"]
    assert planner.case_parts(CASE_A) == [CASE_A]


def test_the_coupon_planner_is_told_that_loadings_are_cases_and_never_not_offered():
    words = (Path(planner.__file__).resolve().parents[2] / "specialists" / "planners" / "coupon-plate" / "specialist.md").read_text()
    assert "loaded more than one way" in words and "joined by ' … '" in words
    assert "to run more than once" not in words


def test_a_travel_written_as_a_length_names_displacement_control_and_a_length_alone_does_not():
    assert planner.travel_written("pull it by a 1 mm grip travel")
    assert planner.travel_written("displaced by 0.5 mm at the top")
    assert planner.travel_written("a stroke of 2 mm")
    assert not planner.travel_written("a strip 200 mm long, pulled with 8 kN")
    assert not planner.travel_written("the travel of the grips is recorded; 8 kN")
