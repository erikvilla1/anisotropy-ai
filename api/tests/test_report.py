"""The Report agent (ADR-0192): a wing's record made by code from its hand calculation and its finite element check, the checks that
keep a model's report or refuse it (a number the record does not hold, an equation, code, a program's name, a verdict in words of its
own, theory not on offer, a key result left out), the template's report that stands when they refuse twice, and the routes that write,
keep, list and read a project's reports behind the orchestrator's switch. A scripted client plays the model, as
api/tests/test_planner.py does: nothing here calls a model or a solver."""

import copy
import dataclasses
import json
import os
import re
import tomllib
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import text

from anisotropy_engine.wing.analysis import analyze_wing
from anisotropy_engine.wing.wing_file import wing_from_dict, wing_report

from anisotropy_api import access, older_runs, orchestrator, planner, report, setup_tools, specialists, theory, tool_list
from anisotropy_api.main import RUN_ID_HEADER, app
from anisotropy_api.records import REPORT_KINDS

from access_tokens import EMAIL, token
from conftest import needs_test_database
from schema_limits import assert_within_limits
from test_planner import COUPON, PLATE, PULLED, calls, project, scripted
from test_planner_kinds import kinds_api  # noqa: F401  (a fixture)

ROOT = Path(__file__).resolve().parents[2]
WING = ROOT / "tests" / "fixtures" / "wing" / "example-saved.toml"
CHECK = ROOT / "tests" / "fixtures" / "wing" / "example-check.json"
STUDIO_COPY = ROOT / "lib" / "studio-copy.ts"
CONTRACTS = ROOT / "tests" / "fixtures" / "report"
WRITE_CONTRACT = "ANISOTROPY_WRITE_PLANNER_FIXTURES"
TEMPLATE_THEORY = ["engine:13-wing-section", "engine:13-wing-checks-of-every-case", "engine:5-failure",
                   "fea:10-the-wing-in-calculix-10-3-margins-deflection-and-twist"]


def contract(name: str, ours: dict) -> None:
    """The API's answers the page's tests read (tests/agent-reports.test.ts and tests/browser/report-view.spec.ts), kept beside them:
    written with WRITE_CONTRACT=1, and otherwise checked to hold the same keys, sections, headings and verdict."""
    path = CONTRACTS / f"{name}.json"
    if os.environ.get(WRITE_CONTRACT) == "1":
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(ours, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    kept = json.loads(path.read_text(encoding="utf-8"))
    assert list(kept) == list(ours), f"run with {WRITE_CONTRACT}=1"
    for key, body in ours.items():
        if isinstance(body, list):
            assert [set(r) for r in kept[key]] == [set(r) for r in body], f"{name} {key}: run with {WRITE_CONTRACT}=1"
            continue
        assert set(kept[key]) == set(body), f"{name} {key}: run with {WRITE_CONTRACT}=1"
        if "sections" not in body:
            assert kept[key] == body, f"{name} {key}: run with {WRITE_CONTRACT}=1"
            continue
        shape = lambda sections: [(s["key"], s["heading"], s["verdict"], sorted(s)) for s in sections]  # noqa: E731
        assert shape(kept[key]["sections"]) == shape(body["sections"]), f"{name} {key}: run with {WRITE_CONTRACT}=1"


def wing() -> dict:
    return tomllib.loads(WING.read_text(encoding="utf-8"))


def hand(described: dict) -> dict:
    stated, envelope = wing_from_dict(described)
    return wing_report(analyze_wing(stated, envelope), described["units"], described["envelope"]["speed_unit"])


def fe_check() -> dict:
    found = json.loads(CHECK.read_text(encoding="utf-8"))
    return found.get("report") or found


@pytest.fixture(scope="module")
def checked() -> report.Record:
    """The example wing's record with its finite element check."""
    described = wing()
    return report.wing_record(described, hand(described), fe_check(), engine_version="test", check_run={"job": "j", "run": None})


@pytest.fixture(scope="module")
def alone() -> report.Record:
    """The example wing's record with no finite element check among the project's runs."""
    described = wing()
    return report.wing_record(described, hand(described), None, engine_version="test")


def section(key: str, paragraphs=(), theory_ids=(), rows=()) -> dict:
    return {"key": key, "paragraphs": list(paragraphs), "theory": list(theory_ids), "rows": list(rows)}


def good(record: report.Record) -> dict:
    """A report a careful writer gives for the example wing with its check: every number one the record holds."""
    key = [f.id for f in record.facts if f.key]
    return {"sections": [
        section("problem", ["The wing is a straight half span of 2 m with a 0.45 m chord and a NACA 2412 section, built of IM7 / 8552 "
                            "plies on B-basis strengths. Its skin, spar webs and ribs are laid up as the table shows, and 34 flight "
                            "cases were worked at an ultimate factor of 1.5."],
                rows=["half_span", "chord", "airfoil", "material", "skin_layup", "spar_layup", "cases", "ultimate_factor", "criterion"]),
        section("method", ["The hand calculation treats the box between the spars as one closed thin-walled cell, finds the loads along "
                           "the span in each flight case, and checks every ply of the skin and the spar webs by the maximum stress "
                           "criterion and every panel for buckling.",
                           "The finite element model then works the same wing as a shell model and reads the same margins away from "
                           "the clamped root."],
                theory_ids=TEMPLATE_THEORY),
        section("results", ["The lowest margin by hand is +0.061, in the 0° ply of the upper skin at the root, in longitudinal "
                            "compression, in case 6. Read 0.046 m out from the root, the finite element model finds +0.094 where the "
                            "hand calculation finds +0.116. One side's walls weigh 2.225 kg."],
                rows=[*key, "tip_deflection"]),
        section("checks", ["The shear centre, the torsion stiffness and the first bending frequency of the finite element model are set "
                           "beside the hand calculation's; the shear centre is 0.1858 m by hand and 0.1861 m by the model."],
                rows=["shear_center_hand", "shear_center_fe", "torsion_stiffness_hand", "torsion_stiffness_fe"]),
        section("limits", ["The finite element model holds the root fully clamped, so at the root itself it reads 0.486 below zero; "
                           "a real root gives a little. Three design rules of the layups are not met."]),
    ]}


def unchecked() -> dict:
    """A careful writer's report of the example wing with no finite element check among its project's runs."""
    described = wing()
    raw = good(report.wing_record(described, hand(described), None, engine_version="x"))
    raw["sections"][1]["theory"] = TEMPLATE_THEORY[:3]
    raw["sections"][2]["paragraphs"] = ["The lowest margin by hand is +0.061, in the 0° ply of the upper skin at the root, in case 6."]
    raw["sections"][3].update(paragraphs=["Three design rules of the layups are not met."], rows=["rules_not_met"])
    raw["sections"][4]["paragraphs"] = ["The hand calculation alone gives these results."]
    return raw


def with_paragraph(raw: dict, key: str, paragraph: str) -> dict:
    changed = copy.deepcopy(raw)
    next(s for s in changed["sections"] if s["key"] == key)["paragraphs"] = [paragraph]
    return changed


# ------------------------------------------------------------------------------------------- the record

def test_the_record_holds_the_engines_numbers_as_the_wing_page_prints_them(checked, alone):
    described = wing()
    worked = hand(described)
    governing = worked["governing"]
    assert checked.fact("lowest_margin").value == governing["margin_ultimate"]
    assert checked.fact("lowest_margin").shown == f"{governing['margin_ultimate']:+.3f}" and checked.fact("lowest_margin").key
    assert checked.fact("mass").value == worked["design"]["mass"] and checked.fact("mass").unit == "kg"
    assert checked.fact("cases").shown == str(len(worked["cases"]))
    assert checked.verdict[0] == f"Passes the {len(worked['cases'])} cases run." and checked.verdict[1].startswith("Lowest margin +0.061 on B-basis")
    check = fe_check()
    assert checked.fact("fe_lowest").value == check["lowest"]["margin_ultimate"]
    assert checked.fact("fe_lowest_hand").value == check["lowest_hand"]["margin_ultimate"]
    assert checked.fact("torsion_stiffness_fe").unit == "N·m²", "a unit as the page prints it, never as code writes it"
    assert [f.id for f in checked.facts if f.key] == ["lowest_margin", "lowest_where", "mass", "fe_lowest", "fe_lowest_hand"]
    assert [f.id for f in alone.facts if f.key] == ["lowest_margin", "lowest_where", "mass"]
    assert not any(f.id.startswith("fe_") or f.part == "checks" and f.id != "rules_not_met" for f in alone.facts)
    assert alone.limits[0].startswith("No finite element check of this wing is among the project's runs")
    assert checked.limits[0].startswith("The finite element model holds the root fully clamped")
    assert checked.runs == ({"what": "hand calculation", "engine_version": "test"}, {"what": "finite element check", "job": "j", "run": None})
    assert checked.digest != alone.digest and len(checked.digest) == 64
    # each design rule not met once, with the layups it is not met by, so a reader can tie the count to the rules (the bank's first run)
    unmet = [r for r in worked["rules"] if r["met"] is False]
    assert checked.fact("rules_not_met").value == len(unmet)
    ruled = [line for line in checked.limits if line.startswith("Design rule not met by the ")]
    assert len(ruled) == len({r["words"] for r in unmet}) and all(r["words"] in " ".join(ruled) for r in unmet)


def test_once_the_wing_check_reports_its_settle_check_the_roots_margin_is_not_known_and_settled_is_said_only_at_the_mark():
    """The wing check's report since ADR-0117 amendment 2: the clamped root has no finite stress, so its margin is not a number to
    print, and the lowest past the root zone is "settled" only when the settle rule says so, worded as the wing page words it."""
    described, base = wing(), fe_check()
    settle = {"element_sizes": [28.28, 20.0, 14.14], "margins": [0.0782, 0.0921, 0.0973], "root_margins": [-0.2612, -0.3219, -0.3615],
              "order": 2.88, "order_used": 2.0, "safety": 3.0, "left": 0.01406, "left_margin": 0.01543, "settled": False}
    check = {**base, "settle": settle, "lowest": {**base["lowest"], "on_line": True},
             "lowest_root": {**base["lowest_root"], "not_known": {"is": "held joint"}}}
    record = report.wing_record(described, hand(described), check, engine_version="test")
    assert record.fact("fe_root").shown == "not known from this model" and record.fact("fe_root").value is None
    assert record.fact("fe_settled").shown == "not settled: about 1.4 % may remain, 0.015 in margin" and record.fact("fe_settled").key
    assert record.fact("fe_meshes").shown == "28.3, 20, 14.1" and record.fact("fe_mesh_margins").shown == "+0.078, +0.092, +0.097"
    assert any("the root's own margin is not known from this model" in line and "(-0.261, -0.322, -0.361)" in line for line in record.limits)
    assert any("which governs" in line for line in record.limits)
    assert not any("at the root itself the model reads" in line for line in record.limits)
    both = report.wing_record(described, hand(described), {**check, "settle": {**settle, "left": None, "left_margin": None}}, engine_version="t")
    assert both.fact("fe_settled").shown == "not settled: the meshes move it both ways, by up to 0.019"
    done = report.wing_record(described, hand(described), {**check, "settle": {**settle, "settled": True}}, engine_version="t")
    assert done.fact("fe_settled").shown == "settled"
    assert report.check_report({"sections": report.template_report(record)}, record).ok
    assert "fe_settled" in report.template_report(record)[2]["rows"]


def test_the_theory_on_offer_is_the_wings_and_the_finite_element_models_only_with_a_check(checked, alone):
    ids = {s.id for s in theory.sections()}
    assert set(checked.theory) <= ids and set(TEMPLATE_THEORY) <= set(checked.theory)
    assert any(t.startswith("fea:") for t in checked.theory) and not any(t.startswith("fea:") for t in alone.theory)
    for found in map(report.section, checked.theory):
        assert not report.PROGRAMS.search(report.cited(found)), "a report names no program, a section's title included"
    assert report.equations(report.section("engine:5-failure")), "the failure section prints its equations"


def test_nothing_a_report_shows_from_its_record_holds_a_word_a_customers_page_never_shows(checked, alone):
    for record in (checked, alone):
        texts = [t for f in record.facts for t in (f.label, f.shown, f.unit)] + list(record.verdict) + list(record.limits)
        texts += [report.cited(report.section(t)) for t in record.theory]
        found = {text: report.banned_in(text) for text in texts if report.banned_in(text)}
        assert not found, found
        assert not any(report.PROGRAMS.search(t) or report.CODE.search(t) for t in record.limits + record.verdict)


def test_the_banned_words_are_the_pages_own_list():
    """`report.BANNED` is `BANNED_TERMS` of lib/studio-copy.ts, label by label and pattern by pattern: a report is read on the page."""
    listed = re.findall(r'\{ label: "([^"]+)", pattern: /(.+?)/([a-z]*) \}', STUDIO_COPY.read_text(encoding="utf-8"))
    assert listed and [label for label, _, _ in listed] == list(report.BANNED)
    for label, source, flags in listed:
        ours = report.BANNED[label]
        assert ours.pattern == source.replace("\\/", "/") and bool(ours.flags & re.IGNORECASE) == ("i" in flags), label


def test_the_model_sees_the_facts_verdict_limits_and_theory_and_nothing_of_who_asked(checked):
    view = report.view(checked)
    assert set(view) == {"asked", "project", "sections", "facts", "verdict", "limits", "theory"}
    assert view["asked"] is None and report.view(checked, "  For the customer's manager  ")["asked"] == "For the customer's manager"
    assert view["project"] == "wing" and [s["key"] for s in view["sections"]] == list(report.KEYS)
    assert {f["id"] for f in view["facts"]} == set(checked.ids)
    assert next(f for f in view["facts"] if f["id"] == "mass")["value"] == "2.225 kg"
    shown = json.dumps(view, ensure_ascii=False)
    assert checked.title not in shown and EMAIL not in shown and "test" not in json.dumps(view["facts"])
    assert not report.PROGRAMS.search(shown.replace("fea:10-the-wing-in-calculix", "")), "no program but in a section's id"
    assert report.view(checked, None, {"report": {}, "reasons": ["r"]})["refused"] == {"report": {}, "reasons": ["r"]}
    schema = report.schema(checked)
    assert_within_limits(schema)
    entry = schema["properties"]["sections"]["items"]["properties"]
    assert entry["rows"]["items"]["enum"] == list(checked.ids) and entry["theory"]["items"]["enum"] == list(checked.theory)
    words = report.words()
    assert words.startswith(specialists.agent("report").words["write"]) and words.endswith(specialists.rule("decides"))


# ------------------------------------------------------------------------------------------- the checks

def test_the_template_and_a_careful_report_pass_the_checks(checked, alone):
    for record in (checked, alone):
        template = report.template_report(record)
        made = report.check_report({"sections": template}, record)
        assert made.ok, made.reasons
        assert report.numbers_shown(record, template) == []
        assert {f.id for f in record.facts if f.key} <= set(template[2]["rows"])
        assert template[1]["theory"] == [t for t in TEMPLATE_THEORY if t in record.theory]
    kept = report.check_report(good(checked), checked)
    assert kept.ok, kept.reasons
    assert [s["key"] for s in kept.sections] == list(report.KEYS) and report.numbers_shown(checked, kept.sections) == []


@pytest.mark.parametrize("key, paragraph, reason", [
    ("results", "The lowest margin by hand is +0.07 at the root.", "writes +0.07, which the record does not hold"),
    ("results", "The two margins differ by 0.008.", "writes 0.008, which the record does not hold"),
    ("method", "Each ply's failure index is sigma_1/X_t, which must stay below 1.", "writes an equation"),
    ("method", "The stress is found as N = A times the strain.", "writes an equation"),
    ("method", "The loads come from wing_file.py in the repository.", "names code"),
    ("method", "The shell model is solved by CalculiX.", "names a program"),
    ("method", "Our engine works the loads along the span.", "words a customer's page never shows"),
    ("results", "The wing passes every case run.", "judges the result in words of its own"),
    ("results", "The design holds up in every case.", "judges the result in words of its own"),
    ("limits", "With these margins the wing is safe to fly.", "calls the design “safe”"),
    ("problem", "", "has an empty paragraph"),
])
def test_a_report_that_writes_what_the_record_does_not_hold_is_refused_by_what_is_wrong(checked, key, paragraph, reason):
    made = report.check_report(with_paragraph(good(checked), key, paragraph), checked)
    assert not made.ok and made.sections == []
    assert any(reason in r for r in made.reasons), made.reasons


def test_a_number_is_read_where_it_ends_a_sentence_or_a_range_and_never_in_a_name():
    assert report.WRITTEN.findall("It is 0.008. Then 12.") == ["0.008", "12"]
    assert report.WRITTEN.findall("from 0.25-0.65 of the chord, -0.221 at the root") == ["0.25", "0.65", "-0.221"]
    assert report.WRITTEN.findall("IM7 plies, version 2.1.0, NACA 2412, 3.5e4, Coupon-1.1068, x-5") == ["2412", "3.5e4"]


def test_the_verdict_may_be_quoted_as_it_is_written_and_a_negative_margin_given_by_its_size(checked):
    quoted = with_paragraph(good(checked), "results", f"{checked.verdict[0]} The lowest margin by hand is +0.061.")
    assert report.check_report(quoted, checked).ok
    reworded = with_paragraph(good(checked), "results", "It passes all 34 cases that were run.")
    assert not report.check_report(reworded, checked).ok
    # the report bank's first real-model run (2026-12-08): the verdict quoted inside a sentence of the model's own words was refused
    # every time, though the reason said a sentence may quote it
    inside = with_paragraph(good(checked), "results", f"The analysis states: “{checked.verdict[0]}” and “{checked.verdict[1][:42].rstrip()}”.")
    assert report.check_report(inside, checked).ok, report.check_report(inside, checked).reasons
    straight = with_paragraph(good(checked), "results", f'By hand the wing reads "{checked.verdict[0].rstrip(".")}", as the verdict says.')
    assert report.check_report(straight, checked).ok
    lifted = with_paragraph(good(checked), "results", "So the wing “passes” for the customer.")
    assert "judges the result in words of its own" in " ".join(report.check_report(lifted, checked).reasons), "a lone word is no quote"
    misquoted = with_paragraph(good(checked), "results", "The analysis states: “The wing passes every case run.”")
    assert "judges the result in words of its own" in " ".join(report.check_report(misquoted, checked).reasons)


@pytest.mark.parametrize("change, reason", [
    (lambda raw: raw["sections"].reverse(), "a report has problem, method, results, checks, limits, once each, in that order"),
    (lambda raw: raw["sections"].pop(), "a report has problem, method, results, checks, limits"),
    (lambda raw: raw["sections"][1].update(theory=[]), "the method rests on 0 theory sections"),
    (lambda raw: raw["sections"][1].update(theory=["engine:1-unknown"]), "names theory not on offer: engine:1-unknown"),
    (lambda raw: raw["sections"][2]["rows"].remove("fe_lowest_hand"), "the results leave out fe_lowest_hand"),
    (lambda raw: raw["sections"][3]["rows"].append("weight"), "shows rows the record does not hold: weight"),
    (lambda raw: raw["sections"][0]["paragraphs"].extend(["A.", "B.", "C."]), "“The problem” has 4 paragraphs"),
    (lambda raw: raw["sections"][0]["paragraphs"].append("x " * 400), "longer than 600 characters"),
])
def test_a_report_shaped_wrong_is_refused_by_what_is_wrong(checked, change, reason):
    raw = good(checked)
    change(raw)
    made = report.check_report(raw, checked)
    assert not made.ok and any(reason in r for r in made.reasons), made.reasons


def test_a_row_shown_twice_and_theory_outside_the_method_are_taken_out_not_refused(checked):
    """The bank's second real-model run (2026-12-08): every first report was refused for one of these, which code can settle itself."""
    raw = good(checked)
    raw["sections"][0]["rows"] += ["lowest_margin", "half_span"]  # a key result shown in the problem too, and a row twice in one table
    raw["sections"][3].update(theory=["engine:5-failure"], rows=[*raw["sections"][3]["rows"], "mass", "fe_root"])
    raw["sections"][4].update(theory=["engine:13-wing-section"], rows=["fe_root", "half_span", "rules_not_met"])
    made = report.check_report(raw, checked)
    assert made.ok, made.reasons
    problem, method, results, checks, limits = made.sections
    assert problem["rows"].count("half_span") == 1 and "lowest_margin" not in problem["rows"] and "lowest_margin" in results["rows"]
    assert "mass" not in checks["rows"] and checks["theory"] == [] and limits["theory"] == [] and method["theory"] == list(TEMPLATE_THEORY)
    assert "fe_root" in checks["rows"] and limits["rows"] == ["rules_not_met"], "shown where its part is, else where first shown"
    raw["sections"][3]["rows"].append("weight")
    assert "shows rows the record does not hold: weight" in " ".join(report.check_report(raw, checked).reasons)


def test_a_check_that_finds_the_wing_short_comes_before_the_hand_calculations_verdict(checked):
    """ADR-0117 amendment 4: the check works what the hand calculation leaves out, a core's shear, so where it finds less than nothing of a
    margin the report does not open with "Passes"."""
    assert checked.fact("fe_core").value > 0 and checked.fact("fe_buckling").value > 0
    found = fe_check()
    found["cases"] = [{**case, "core": -0.2} for case in found["cases"]]
    described = wing()
    record = report.wing_record(described, hand(described), found, engine_version="test", check_run={"job": "j", "run": None})
    assert record.verdict[0] == "Fails in the finite element check: core shear -0.200." and record.verdict[1].startswith("By hand, passes the ")
    assert record.verdict[2] == checked.verdict[1]


def test_a_report_is_shown_with_the_verdict_the_limits_the_equations_and_the_values_as_the_record_holds_them(checked):
    shown = report.shown(checked, report.check_report(good(checked), checked).sections)
    assert [s["heading"] for s in shown] == [heading for _, heading in report.SECTIONS]
    assert shown[2]["verdict"] == list(checked.verdict) and all(s["verdict"] == [] for s in shown if s["key"] != "results")
    assert shown[4]["stated"] == list(checked.limits) and all(s["stated"] == [] for s in shown if s["key"] != "limits")
    assert report.shown(checked, report.template_report(checked))[4]["stated"] == list(checked.limits), "the template's too"
    failure = next(t for t in shown[1]["theory"] if t["id"] == "engine:5-failure")
    assert failure["equations"] == report.equations(report.section("engine:5-failure")) and failure["cited"] == "Laminate theory, 5. Failure"
    assert shown[2]["rows"][0] == {"id": "lowest_margin", "label": "Lowest margin at ultimate load, by hand", "value": "+0.061", "unit": ""}


# ------------------------------------------------------------------------------------------- the call

class Answers:
    """An assistant whose report readings are scripted: each call answers the next, and each view it was shown is kept."""

    def __init__(self, *answers):
        self.answers, self.views = list(answers), []

    def report(self, view, schema, system):
        self.views.append(view)
        raw = self.answers.pop(0)
        return SimpleNamespace(raw=raw, writer="claude" if raw is not None else "template", model="m" if raw is not None else None,
                               reason=None if raw is not None else "no model", call=None)


def test_a_report_refused_once_is_asked_again_with_the_reasons_and_refused_twice_the_templates_stands(checked):
    bad = with_paragraph(good(checked), "results", "The wing passes every case run.")
    fixed = Answers(bad, good(checked))
    made = report.write(fixed, checked, [])
    assert (made.writer, made.model, made.withheld) == ("claude", "m", False)
    assert fixed.views[1]["refused"]["report"] == bad and any("judges the result" in r for r in fixed.views[1]["refused"]["reasons"])
    twice = report.write(Answers(bad, bad), checked, [])
    assert (twice.writer, twice.withheld, twice.sections) == ("template", True, report.template_report(checked))
    assert "judges the result" in twice.reason
    none = report.write(Answers(None), checked, [])
    assert (none.writer, none.withheld, none.reason) == ("template", False, "no model")


# ------------------------------------------------------------------------------------------- the routes

@pytest.fixture
def reports(kinds_api, monkeypatch):  # noqa: F811
    """The wing API with the orchestrator switched on."""
    monkeypatch.setattr(app.state, "settings", dataclasses.replace(app.state.settings, orchestrator=True))
    return kinds_api


def test_the_report_tools_are_in_the_one_list_and_their_routes_are_the_apis():
    write, read = tool_list.tool("report.write_report"), tool_list.tool("report.read_report")
    assert (write.kind, write.fits, write.route.method, write.route.path) == ("reads", ("wing", "coupon", "plate"), "POST",
                                                                              "/v1/projects/{project_id}/reports")
    assert (read.kind, read.route.method, read.route.path) == ("reads", "GET", "/v1/projects/{project_id}/reports/{report_id}")
    assert report.KINDS == REPORT_KINDS == ("wing", "coupon", "plate")
    assert specialists.agent("report").tools == ("report.write_report", "report.read_report")


@needs_test_database
def test_with_the_switch_off_the_report_routes_do_not_exist(kinds_api):  # noqa: F811
    client = kinds_api.client
    pid = project(client, {"wing": wing()}, kind="wing")
    assert client.post(f"/v1/projects/{pid}/reports", json={}).status_code == 404
    assert client.get(f"/v1/projects/{pid}/reports").status_code == 404
    assert client.get(f"/v1/projects/{pid}/reports/{uuid.uuid4()}").status_code == 404


@needs_test_database
def test_with_no_model_the_templates_report_is_kept_listed_and_read_as_it_was_written(reports):
    client = reports.client
    pid = project(client, {"wing": wing()}, kind="wing")
    asked = client.post(f"/v1/projects/{pid}/reports", json={})
    assert asked.status_code == 200, asked.text
    body = asked.json()
    assert (body["writer"], body["model"], body["withheld"], body["kind"], body["project"]) == ("template", None, False, "wing", pid)
    assert asked.headers[RUN_ID_HEADER] == body["run_id"]
    assert [s["key"] for s in body["sections"]] == list(report.KEYS)
    assert body["sections"][2]["verdict"][0].startswith("Passes the ") and body["sections"][4]["stated"][0].startswith("No finite element check")
    assert body["agent_version"] == specialists.agent("report").version and len(body["record_sha256"]) == 64
    assert body["runs"] == [{"what": "hand calculation", "engine_version": body["runs"][0]["engine_version"]}]
    listed = client.get(f"/v1/projects/{pid}/reports").json()
    assert [(r["id"], r["writer"], r["withheld"]) for r in listed] == [(body["id"], "template", False)]
    read = client.get(f"/v1/projects/{pid}/reports/{body['id']}")
    assert read.status_code == 200 and {**read.json(), "run_id": body["run_id"]} == body
    contract("wing-report", {"written": body, "listed": listed})
    with reports.engine.connect() as connection:
        run = connection.execute(text("SELECT endpoint, inputs, response FROM runs WHERE id = :id"), {"id": body["run_id"]}).mappings().one()
    assert run["endpoint"] == "/v1/projects/{project_id}/reports" and run["inputs"] == {"project": pid, "report": body["id"], "ask": None}
    assert run["response"]["id"] == body["id"] and "record" not in run["response"], "the run keeps which report, the report's row keeps it"


@needs_test_database
def test_a_models_report_is_kept_with_its_calls_named_by_the_report(reports, monkeypatch):
    client = reports.client
    pid = project(client, {"wing": wing()}, kind="wing")
    raw = unchecked()
    model = scripted(monkeypatch, raw)
    asked = client.post(f"/v1/projects/{pid}/reports", json={"ask": "Keep it short, for the customer's manager"})
    assert asked.status_code == 200, asked.text
    body = asked.json()
    assert (body["writer"], body["model"], body["withheld"]) == ("anthropic", "claude-opus-5-5", False)
    assert body["sections"][2]["paragraphs"] == raw["sections"][2]["paragraphs"]
    shown = json.loads(model.asked[0]["messages"][0]["content"])
    assert len(model.asked) == 1 and (shown["project"], shown["asked"]) == ("wing", "Keep it short, for the customer's manager")
    made = calls(reports.engine)
    assert [(c.feature, c.user_email, str(c.run_id), str(c.trace_id)) for c in made] == [("write_report", EMAIL, body["run_id"], body["id"])]
    with reports.engine.connect() as connection:
        kept = connection.execute(text("SELECT trace_id, user_email FROM agent_reports WHERE id = :id"), {"id": body["id"]}).one()
    assert kept == (None, EMAIL), "a report asked on its own is part of no request"


@needs_test_database
def test_a_models_report_refused_twice_is_set_aside_for_the_templates_with_the_reasons(reports, monkeypatch):
    client = reports.client
    pid = project(client, {"wing": wing()}, kind="wing")
    bad = {"sections": [section(k, ["The wing passes, with lowest margin +0.07."], ["engine:5-failure"] if k == "method" else [])
                        for k in report.KEYS]}
    scripted(monkeypatch, bad, bad)
    body = client.post(f"/v1/projects/{pid}/reports", json={}).json()
    assert (body["writer"], body["model"], body["withheld"]) == ("template", None, True)
    assert "+0.07" in body["reason"] and "judges the result" in body["reason"]
    assert [c.feature for c in calls(reports.engine)] == ["write_report", "write_report"]


@needs_test_database
def test_a_report_reads_the_projects_latest_check_of_this_same_wing_and_no_other(reports, monkeypatch):
    client = reports.client
    described = wing()
    pid = project(client, {"wing": described}, kind="wing")
    started = client.post("/v1/wings/checks", json={"wing": described, "project_id": pid})
    assert started.status_code == 202, started.text
    job_id = started.json()["job_id"]
    with reports.engine.begin() as connection:
        connection.execute(text("UPDATE jobs SET state = 'done' WHERE id = :id"), {"id": job_id})
    read = []

    def output(jobs, job):
        read.append(str(job.id))
        return SimpleNamespace(report=fe_check(), job_id=str(job.id), run_id=None, finished_at=None)

    monkeypatch.setattr(reports.main, "_wing_check_output", output)
    body = client.post(f"/v1/projects/{pid}/reports", json={}).json()
    assert read == [job_id]
    assert body["runs"][1] == {"what": "finite element check", "job": job_id, "run": None, "finished_at": None}
    assert "fe_lowest" in [r["id"] for r in body["sections"][2]["rows"]]
    changed = {**described, "geometry": {**described["geometry"], "chord": 0.5}}
    assert client.put(f"/v1/projects/{pid}", json={"kind": "wing", "name": "Wing", "content": {"wing": changed}}).status_code == 200
    again = client.post(f"/v1/projects/{pid}/reports", json={}).json()
    assert read == [job_id] and len(again["runs"]) == 1, "the check of the wing before the change is not this wing's"


@needs_test_database
def test_a_report_is_its_projects_and_of_a_wing_a_coupon_or_a_plate(reports):
    client = reports.client
    pid = project(client, {"wing": wing()}, kind="wing")
    mine = client.post(f"/v1/projects/{pid}/reports", json={}).json()
    colleague = {access.HEADER: token(email="colleague@example.com")}
    assert client.post(f"/v1/projects/{pid}/reports", json={}, headers=colleague).status_code == 404
    assert client.get(f"/v1/projects/{pid}/reports", headers=colleague).status_code == 404
    assert client.get(f"/v1/projects/{pid}/reports/{mine['id']}", headers=colleague).status_code == 404
    assert client.get(f"/v1/projects/{pid}/reports/{uuid.uuid4()}").status_code == 404
    assert client.get(f"/v1/projects/{uuid.uuid4()}/reports/{mine['id']}").status_code == 404
    plate = project(client, PLATE)
    refused = client.post(f"/v1/projects/{plate}/reports", json={})
    assert refused.status_code == 422 and refused.json()["detail"] == reports.main.REPORT_NOT_RUN, "no run of the plate: no report"
    laminate = project(client, {"plies": []}, kind="laminate")
    refused = client.post(f"/v1/projects/{laminate}/reports", json={})
    assert refused.status_code == 422 and refused.json()["detail"] == "A report is written of a wing, a coupon or a plate project today."
    assert client.post(f"/v1/projects/{pid}/reports", json={"title": "Report"}).status_code == 422


# ------------------------------------------------------------------------------------------- a coupon's and a plate's report

SHEETS = ROOT / "tests" / "fixtures"


def sheet(folder: str) -> dict:
    return json.loads((SHEETS / folder / "explanation.json").read_text(encoding="utf-8"))["facts"]


def coupon_of(folder: str = "studio", kind: str = "coupon", result: str | None = "57 of 57 recorded values agree with CalculiX") -> report.Record:
    content = PULLED if kind == "plate" else COUPON
    return report.coupon_record(kind, setup_tools.read_setup(content), sheet(folder), result=result, materials=planner.library(), title="Bracket")


def test_a_largest_stress_with_no_criterion_is_labelled_with_the_place_its_sheet_names():
    """Without a criterion a sheet names the place apart (`ext_basis`); one written before that may name the wrong one, so none is said."""
    def label(**changed) -> str:
        facts = {**sheet("studio"), "criteria": [], "earliest": None, **changed}
        return report.coupon_record("coupon", setup_tools.read_setup(COUPON), facts, result=None, materials=planner.library(),
                                    title="Bracket").fact("ext_S22_tension").label
    assert label(basis="the gauge section", ext_basis="the gauge section").startswith("Largest tension across the fibres in the gauge section, ply ")
    assert label(basis="the whole model").startswith("Largest tension across the fibres, ply ")


def test_a_report_without_a_criterion_says_a_stress_is_higher_outside_the_gauge_section_or_can_be():
    """A new run's sheet holds the whole model's largest stresses; an older run's does not, and its note says to solve again."""
    def limits(**changed) -> str:
        facts = {**sheet("studio"), "criteria": [], "earliest": None, "ext_basis": "the gauge section", **changed}
        return " ".join(report.coupon_record("coupon", setup_tools.read_setup(COUPON), facts, result=None, materials=planner.library(), title="Bracket").limits)
    assert ("Outside the gauge section a stress is higher: largest tension across the fibres is 999.5 MPa, at element 12."
            in limits(whole_S22_tension=999.5, whole_S22_tension_element="12", whole_S12_largest=0.001))
    assert "is higher" not in limits(whole_S22_tension=sheet("studio")["ext_S22_tension"])
    assert older_runs.SOLVE_AGAIN in limits(ext_note=older_runs.SOLVE_AGAIN)
    assert "is higher" not in limits(criteria=["tsai_hill"], earliest="tsai_hill", whole_S22_tension=999.5)


def test_a_coupons_record_is_its_setup_and_its_runs_fact_sheet_as_the_page_prints_them():
    coupon = coupon_of()
    facts = sheet("studio")
    assert coupon.fact("reaction").shown == "16220" and coupon.fact("reaction").unit == "N" and coupon.fact("reaction").key
    assert coupon.fact("first_ply").value == facts["tsai_hill_factor"] and coupon.fact("first_ply").shown == "1.032"
    assert coupon.fact("first_ply_where").shown == "ply 4 at 90°, by the combined stresses, 12 mm from the nearer tab line"
    assert coupon.fact("material").shown == "IM7 / 8552" and coupon.fact("layup").shown == "[45/0/-45/90]s"
    assert coupon.fact("loading").shown == "displacement of 1 mm along the coupon"
    assert coupon.fact("ext_S11_compression").shown == "-364.8"
    assert coupon.fact("ext_S11_compression").label == "Largest compression along the fibres in the gauge section, ply 4 at 90°"
    # the verdict in the coupon page's words (`answerStat`): the verdict and R, the criterion, ply and basis, the earlier failure apart
    assert coupon.verdict == ("Holds, R = 1.032.", "Tsai-Hill, ply 4 · 90°, the gauge section.",
                              "At a grip edge R = 1.013, reported apart: stress there grows with a finer mesh.")
    assert coupon.fact("second_solver").shown == "Checked by a second solver.", "the product's brief words: no count, no program"
    assert [f.id for f in coupon.facts if f.key] == ["reaction", "max_displacement", "first_ply", "first_ply_where"]
    assert coupon.limits[0].startswith("R is the load factor at first-ply failure, the onset of damage.")
    assert coupon.theory[0] == "fea:1-what-the-membrane-model-represents-and-when-it-refuses" and "fea:9-the-quantities-of-a-test-standard" not in coupon.theory
    standards = coupon_of("studio-standards")
    assert standards.fact("tm_modulus").shown == "60.85" and standards.fact("tm_modulus_theory").part == "checks"
    assert "fea:9-the-quantities-of-a-test-standard" in standards.theory
    differs = coupon_of(result="55 of 57 recorded values agree with CalculiX")
    assert differs.fact("second_solver").shown.startswith("A second solver differs") and differs.limits[1] == differs.fact("second_solver").shown
    assert coupon_of(result=None).fact("second_solver").shown == "No second solver's check is recorded for this run."
    # on a hole's first mesh the mesh goes before the verb, so what differs follows "differs on", never "the answer is on on"
    assert report.second_solver("57 of 57 recorded values agree with CalculiX", 64) == (
        "Checked by a second solver on the first mesh round the hole (64 nodes), not the finer one the answer is on.")
    assert report.second_solver("55 of 57 recorded values agree with CalculiX", 64) == (
        "A second solver, run on the first mesh round the hole (64 nodes) and not the finer one the answer is on, differs on some values: "
        "treat this result with care.")


def test_a_plates_record_names_its_supports_and_loads_and_says_where_a_held_edge_decides():
    plate = coupon_of("studio-plate-clamped", "plate", "12 of 12 recorded values agree with CalculiX")
    assert plate.kind == "plate" and plate.fact("held_1").shown == "Edge-Bottom: fixed (encastre)"
    assert plate.fact("loaded_1").shown == "Edge-Top: force of 2000 N along y"
    assert plate.verdict[2].startswith("The first failure is where a held edge meets a free one"), "the held corner's sentence, as the page says it"
    assert plate.theory[0] == "fea:8-the-flat-shell-bending-transverse-shear-and-pressure"
    followed = coupon_of("studio-followed", "plate", "nonlinear geometry: the linear check of the model")
    assert followed.verdict[0] == "Holds, failure index 0.1257." and followed.fact("first_ply").label.startswith("Failure index")
    assert followed.fact("second_solver").shown.startswith("Nonlinear geometry: one solver gives this answer")
    assert followed.fact("followed_change").shown == "48.93 % smaller" and "fea:14-a-plate-followed-as-its-shape-changes" in followed.theory
    bare = coupon_of("studio-plate", "plate", None)
    assert bare.verdict == ("No failure criterion was chosen, so first-ply failure is not reported.",) and "first_ply" not in bare.ids


def test_a_thick_plates_record_says_what_one_shear_stiffness_cannot_follow_in_the_explanations_words():
    """ADR-0053 amendment 8: after the thickness line, the share of the plies' shear flexibility one stiffness cannot follow, in the words
    of `spread_sentence` in fea/src/anisotropy_fea/explain.py."""
    facts = {**sheet("studio-plate-clamped"), "shear_share_percent": 65.49, "shear_share_limit_percent": 5.0}
    content = setup_tools.read_setup(PULLED)
    plain = report.coupon_record("plate", content, facts, result=None, materials=planner.library(), title="Bracket")
    said = report.coupon_record("plate", content, {**facts, "shear_spread_percent": 5.33}, result=None, materials=planner.library(), title="Bracket")
    thick = [i for i, limit in enumerate(said.limits) if limit.startswith("The laminate is thick for a shell")]
    assert thick and said.limits[thick[0] + 1] == (
        "The shell carries the shear through the thickness in one stiffness, taken in the laminate's own axes; this laminate's plies change "
        "their shear flexibility with direction by up to 5.33 % more than one stiffness can follow, so the shear's part of the answer is "
        "uncertain by about that much.")
    assert len(said.limits) == len(plain.limits) + 1
    # how far off grows with the share, in the explanation's words (ADR-0053 amendment 9): 65.49 % is ten percent or more, 2.4 times tens
    assert "so on a laminate this thick its stresses can be off by ten percent or more;" in said.limits[thick[0]]
    times = report.coupon_record("plate", content, {**sheet("studio-plate-clamped"), "shear_share_times": 2.4, "shear_share_limit_percent": 5.0},
                                 result=None, materials=planner.library(), title="Bracket")
    assert any("stores 2.4 times as much energy" in limit and "off by tens of percent;" in limit for limit in times.limits), times.limits


@pytest.mark.parametrize("folder, kind", [("studio", "coupon"), ("studio-standards", "coupon"), ("studio-plate-clamped", "plate"),
                                          ("studio-followed", "plate"), ("studio-plate", "plate")])
def test_a_coupons_and_a_plates_template_passes_the_checks_and_shows_no_word_a_page_never_shows(folder, kind):
    record = coupon_of(folder, kind)
    made = report.check_report({"sections": report.template_report(record)}, record)
    assert made.ok, made.reasons
    shown = report.shown(record, made.sections)
    texts = [record.title, *record.verdict, *record.limits] + [f"{r['label']} {r['value']}" for s in shown for r in s["rows"]]
    texts += [t["cited"] for s in shown for t in s["theory"]]
    assert not [w for text in texts for w in report.banned_in(text)], "a customer's page never shows these words"
    assert not [text for text in texts if report.PROGRAMS.search(text)]
    assert report.numbers_shown(record, made.sections) == []
    quoted = with_paragraph({"sections": report.template_report(record)}, "results", f"The run reads “{record.verdict[0]}”")
    assert report.check_report(quoted, record).ok


@pytest.mark.parametrize("said", ["The coupon holds under this load.", "So the plate survives the pull.", "Each specimen withstands it.",
                                  "The panel holds with room to spare."])
def test_a_coupons_or_a_plates_report_may_not_judge_it_in_words_of_its_own(said):
    record = coupon_of()
    judged = report.check_report(with_paragraph({"sections": report.template_report(record)}, "results", said), record)
    assert not judged.ok and "judges the result in words of its own" in " ".join(judged.reasons)


@needs_test_database
def test_a_coupons_report_reads_its_latest_run_of_the_model_as_it_stands_and_none_of_another(reports, monkeypatch):
    client = reports.client
    pid = project(client, COUPON)
    refused = client.post(f"/v1/projects/{pid}/reports", json={})
    assert refused.status_code == 422 and refused.json()["detail"] == reports.main.REPORT_NOT_RUN
    values = planner.run_values(COUPON, False)
    started = client.post("/v1/coupon-jobs", json={"values": values, "run_by": "studio", "pdf": False, "project_id": pid})
    assert started.status_code == 202, started.text
    job_id = started.json()["job_id"]
    with reports.engine.begin() as connection:
        connection.execute(text("UPDATE jobs SET state = 'done' WHERE id = :id"), {"id": job_id})
    read, real = [], reports.jobs.output_file

    def output_file(job, key):
        read.append((str(job.id), key))
        return SHEETS / "studio" / "explanation.json" if key == "explanation" else real(job, key)

    monkeypatch.setattr(reports.jobs, "output_file", output_file)
    asked = client.post(f"/v1/projects/{pid}/reports", json={})
    assert asked.status_code == 200, asked.text
    body = asked.json()
    assert read == [(job_id, "explanation")] and (body["kind"], body["writer"]) == ("coupon", "template")
    assert body["runs"] == [{"what": "finite element analysis", "job": job_id, "run": None, "finished_at": None}]
    results = body["sections"][2]
    assert results["verdict"][0] == "Holds, R = 1.032." and [r["id"] for r in results["rows"]][:4] == [
        "reaction", "max_displacement", "first_ply", "first_ply_where"]
    assert client.get(f"/v1/projects/{pid}/reports/{body['id']}").json()["sections"] == body["sections"]
    contract("coupon-report", {"written": body, "refused": refused.json()})
    changed = {**COUPON, "form": {**COUPON["form"], "ply_1": "45"}}
    assert client.put(f"/v1/projects/{pid}", json={"kind": "fea", "name": "Coupon", "content": changed}).status_code == 200
    again = client.post(f"/v1/projects/{pid}/reports", json={})
    assert again.status_code == 422 and again.json()["detail"] == reports.main.REPORT_NOT_RUN, "the run of the coupon before the change is not this one's"
    assert read == [(job_id, "explanation")]


# ------------------------------------------------------------------------------------------- the report as a request's last stage

REPORT_ASK = "add two 0° plies to the skin, check it and write the report for my customer"


def two_stages(first: str = "layup", report_first: bool = False) -> dict:
    work = {"agents": ["layup", "fea"], "does": "Add the plies to the skin and check the wing", "words": ["add two 0° plies to the skin", "check it"],
            "from_result": False}
    written = {"agents": ["report"], "does": "Write the report of how the wing was analysed", "words": ["write the report for my customer"],
               "from_result": False}
    return {"stages": [written, work] if report_first else [work, written], "question": None}


def test_the_report_is_a_stage_of_its_own_and_the_last():
    kept = orchestrator.check_stages(two_stages(), REPORT_ASK, "wing")
    assert kept.ok, kept.reasons
    assert [(s["agents"], s["shown"], s["only_reads"], s["approval"]) for s in kept.stages][1] == (["report"], ["Report"], True, "none")
    first = orchestrator.check_stages(two_stages(report_first=True), REPORT_ASK, "wing")
    assert not first.ok and "stage 1 is report's, which comes last" in "; ".join(first.reasons)
    together = two_stages()
    together["stages"][1]["agents"] = ["report", "fea"]
    assert "only reads, with other agents" in "; ".join(orchestrator.check_stages(together, REPORT_ASK, "wing").reasons)
    assert all("report" in [a["name"] for a in orchestrator.offer(kind)] for kind in ("wing", "coupon", "plate"))
    plate = orchestrator.check_stages({"stages": [{"agents": ["fea"], "does": "Run it", "words": ["run it"], "from_result": False},
                                                  {"agents": ["report"], "does": "Write the report", "words": ["write the report"], "from_result": False}]},
                                      "run it and write the report", "plate")
    assert plate.ok, plate.reasons
    assert "List it only when the sentence asks for a report" in specialists.orchestrator().instructions("stages")


@needs_test_database
def test_a_report_stage_writes_the_report_at_once_as_a_run_of_the_stage_and_ends_the_request(reports, monkeypatch):
    ask = "Write the report of this wing for my customer"
    listed = {"stages": [{"agents": ["report"], "does": "Write the report of how the wing was analysed", "words": [ask], "from_result": False}],
              "question": None}
    model = scripted(monkeypatch, listed, unchecked())
    client = reports.client
    pid = project(client, {"wing": wing()}, kind="wing")
    body = client.post(f"/v1/projects/{pid}/requests", json={"ask": ask}).json()
    rid = body["id"]
    assert [(s["agents"], s["approval"], s["state"]) for s in body["stages"]] == [(["report"], "none", "planned")]
    done = client.post(f"/v1/projects/{pid}/requests/{rid}/advance")
    assert done.status_code == 200, done.text
    one = done.json()["stages"][0]
    assert (done.json()["state"], one["state"], one["plan"], done.json()["calls"]) == ("done", "done", None, 2)
    facts = one["facts"]
    assert (facts["tool"], facts["writer"], facts["withheld"], facts["title"]) == ("write_report", "anthropic", False, "Example straight wing")
    assert facts["verdict"][0] == "Passes the 34 cases run." and "sections" not in facts, "the stage keeps which report, not its words"
    assert json.loads(model.asked[1]["messages"][0]["content"])["asked"] == ask + ".", "the stage's words are what was asked of the report"
    kept = client.get(f"/v1/projects/{pid}/reports/{facts['report']}")
    assert kept.status_code == 200 and kept.json()["sections"][2]["paragraphs"] == unchecked()["sections"][2]["paragraphs"]
    with reports.engine.connect() as connection:
        row = connection.execute(text("SELECT trace_id, parent_id FROM agent_reports WHERE id = :id"), {"id": facts["report"]}).one()
        run = connection.execute(text("SELECT endpoint, trace_id, parent_id FROM runs WHERE id = :id"), {"id": one["run"]}).one()
    assert (str(row[0]), str(row[1])) == (rid, one["id"]), "the report names the request and the stage it was written for"
    assert (run[0], str(run[1]), str(run[2])) == ("/v1/projects/{project_id}/reports", rid, one["id"]), "the report is a run of the stage"
    assert sorted((c.feature, str(c.trace_id)) for c in calls(reports.engine)) == [("plan_stages", rid), ("write_report", rid)]
    assert client.get(f"/v1/projects/{pid}").json()["content"]["wing"] == wing(), "nothing in the project changed"


@needs_test_database
def test_a_report_stage_past_the_requests_cost_cap_writes_nothing(reports, monkeypatch):
    ask = "Write the report of this wing for my customer"
    listed = {"stages": [{"agents": ["report"], "does": "Write the report of how the wing was analysed", "words": [ask], "from_result": False}],
              "question": None}
    model = scripted(monkeypatch, listed, unchecked())
    client = reports.client
    pid = project(client, {"wing": wing()}, kind="wing")
    rid = client.post(f"/v1/projects/{pid}/requests", json={"ask": ask}).json()["id"]
    with reports.engine.begin() as connection:
        connection.execute(text("UPDATE agent_requests SET cost_cap_usd = 0.000001 WHERE id = :id"), {"id": rid})
    capped_ = client.post(f"/v1/projects/{pid}/requests/{rid}/advance").json()
    assert (capped_["state"], capped_["reason"]) == ("capped", orchestrator.CAPPED_COST) and len(model.asked) == 1
    assert capped_["stages"][0]["state"] == "planned" and client.get(f"/v1/projects/{pid}/reports").json() == []
