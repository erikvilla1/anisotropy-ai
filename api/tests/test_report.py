"""The Report agent (ADR-0192): a wing's record made by code from its hand calculation and its finite element check, the checks that
keep a model's report or refuse it (a number the record does not hold, an equation, code, a program's name, a verdict in words of its
own, theory not on offer, a key result left out), the template's report that stands when they refuse twice, and the routes that write,
keep, list and read a project's reports behind the orchestrator's switch. A scripted client plays the model, as
api/tests/test_planner.py does: nothing here calls a model or a solver."""

import copy
import dataclasses
import json
import re
import tomllib
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import text

from anisotropy_engine.wing.analysis import analyze_wing
from anisotropy_engine.wing.wing_file import wing_from_dict, wing_report

from anisotropy_api import access, orchestrator, report, specialists, theory, tool_list
from anisotropy_api.main import RUN_ID_HEADER, app
from anisotropy_api.records import REPORT_KINDS

from access_tokens import EMAIL, token
from conftest import needs_test_database
from schema_limits import assert_within_limits
from test_planner import PLATE, calls, project, scripted
from test_planner_kinds import kinds_api  # noqa: F401  (a fixture)

ROOT = Path(__file__).resolve().parents[2]
WING = ROOT / "tests" / "fixtures" / "wing" / "example-saved.toml"
CHECK = ROOT / "tests" / "fixtures" / "wing" / "example-check.json"
STUDIO_COPY = ROOT / "lib" / "studio-copy.ts"
TEMPLATE_THEORY = ["engine:13-wing-section", "engine:13-wing-checks-of-every-case", "engine:5-failure",
                   "fea:10-the-wing-in-calculix-10-3-margins-deflection-and-twist"]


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
                            "compression, in case 6. Read 0.046 m out from the root, the finite element model finds +0.106 where the "
                            "hand calculation finds +0.114. One side's walls weigh 2.225 kg."],
                rows=[*key, "tip_deflection"]),
        section("checks", ["The shear centre, the torsion stiffness and the first bending frequency of the finite element model are set "
                           "beside the hand calculation's; the shear centre is 0.1858 m by hand and 0.1861 m by the model."],
                rows=["shear_center_hand", "shear_center_fe", "torsion_stiffness_hand", "torsion_stiffness_fe"]),
        section("limits", ["The finite element model holds the root fully clamped, so at the root itself it reads 0.221 below zero; "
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
    assert (write.kind, write.fits, write.route.method, write.route.path) == ("reads", ("wing",), "POST", "/v1/projects/{project_id}/reports")
    assert (read.kind, read.route.method, read.route.path) == ("reads", "GET", "/v1/projects/{project_id}/reports/{report_id}")
    assert report.KINDS == REPORT_KINDS == ("wing",)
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
def test_a_report_is_its_projects_and_of_a_wing_today(reports):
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
    assert refused.status_code == 422 and refused.json()["detail"] == "A report is written of a wing project today."
    assert client.post(f"/v1/projects/{pid}/reports", json={"title": "Report"}).status_code == 422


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
    assert "report" not in [a["name"] for a in orchestrator.offer("plate")], "a report is a wing's today"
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
