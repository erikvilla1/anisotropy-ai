"""A kept report typeset as an engineering report (ADR-0192 amendment 5): the LaTeX `report_document` writes from the report as it was
kept, its escapes, its equations, the route that hands out the PDF, and, where this machine has a typesetter, the PDF itself."""

from __future__ import annotations

import json
import re
import uuid
from pathlib import Path

import pytest

from anisotropy_api import access, report, report_document, theory

from access_tokens import token
from conftest import needs_test_database
from test_planner import project
from test_planner_kinds import kinds_api  # noqa: F401  (a fixture)
from test_report import reports, wing  # noqa: F401  (a fixture and the example wing)

ROOT = Path(__file__).resolve().parents[2]
CONTRACTS = ROOT / "tests" / "fixtures" / "report"


def kept(kind: str) -> dict:
    return json.loads((CONTRACTS / f"{kind}-report.json").read_text(encoding="utf-8"))["written"]


@pytest.mark.parametrize("kind", ["wing", "coupon"])
def test_the_document_holds_every_row_the_verdict_and_the_limits_as_the_report_was_kept(kind):
    written = kept(kind)
    source = report_document.document(written)
    for section in written["sections"]:
        for row in section["rows"]:
            assert report_document.tex(row["value"]) in source, row["id"]
            assert report_document.tex(row["label"]) in source, row["id"]
        for said in section["verdict"] + section["stated"] + section["paragraphs"]:
            assert report_document.tex(said) in source
    assert source.count(r"\begin{equation}") == sum(len(t["equations"]) for s in written["sections"] for t in s["theory"])
    assert "Checked" in source and "Approved" in source and written["id"] in source
    assert source.startswith(r"\documentclass") and source.rstrip().endswith(r"\end{document}")


def test_a_wing_is_drawn_to_scale_and_a_coupon_in_plan():
    wing_source, coupon_source = report_document.document(kept("wing")), report_document.document(kept("coupon"))
    assert "The wing as analysed" in wing_source and "The section, NACA 2412" in wing_source
    assert "The coupon as analysed, in plan" in coupon_source
    facts = {f["id"]: f for f in kept("wing")["record"]["facts"]}
    assert report_document.wing_drawings({**facts, "airfoil": {"shown": "Clark Y"}})[1:] == [], "only a four-digit NACA section is drawn"
    assert report_document.wing_drawings({k: v for k, v in facts.items() if k != "chord"}) == [], "no chord, no drawing"


def test_nothing_the_model_writes_reaches_tex_as_a_command():
    written = kept("wing")
    said = r"See \input{/etc/passwd} and \write18{rm -rf /} at 50 % of $x$ & #1 _a {b} ~ ^, σ₁ ≤ τ₁₂, −0.5 and [0/-45]s."
    written["sections"][0]["paragraphs"] = [said]
    source = report_document.document(written)
    words = report_document.tex(said)
    assert words in source
    assert r"\input{" not in words and r"\write18" not in words and "$x$" not in words
    assert re.findall(r"(?<!\\)[&%#_]", words.replace(r"\&", "").replace(r"\%", "").replace(r"\#", "").replace(r"\_", "")) == []
    assert r"$\sigma$\textsubscript{1} $\le$ $\tau$\textsubscript{12}" in words and r"\textminus{}0.5" in words and r"[0/\textminus{}45]s" in words


def test_an_equation_is_aligned_only_at_its_own_alignment_points_and_a_long_line_is_set_one_equation_a_line():
    cases = r"X = \begin{cases} F_{1t} & \sigma_1 \ge 0 \\ F_{1c} & \sigma_1 < 0 \end{cases}, \qquad R = \frac{1}{\sqrt{\mathrm{FI}}} + " + "a" * 80
    set_out = report_document.equation(cases)
    assert r"\begin{gathered}" in set_out and r"\end{cases}, \\ R =" in set_out
    assert r"\begin{aligned}" in report_document.equation(r"a &= b \\ c &= d")
    assert report_document.equation(r"E = \frac{1}{t a_{11}},") == "\\begin{equation}\n\\begin{gathered}E = \\frac{1}{t a_{11}}\\end{gathered}\n\\end{equation}"


def test_every_theory_section_a_report_may_rest_on_is_set_by_the_document():
    sections = [s for s in theory.sections() if report.equations(s)]
    written = kept("wing")
    written["sections"][1]["theory"] = [{"id": s.id, "cited": report.cited(s), "equations": report.equations(s)} for s in sections]
    source = report_document.document(written)
    assert source.count(r"\begin{equation}") == sum(len(report.equations(s)) for s in sections)
    if report_document.typesetter() is None:
        pytest.skip("no typesetter on this machine: the solver image's check typesets the report (docker/warm-tectonic.py)")
    made = report_document.pdf({**written, "id": str(uuid.uuid4())})
    assert made.startswith(b"%PDF")


@needs_test_database
def test_the_route_hands_out_the_reports_pdf_to_its_owner_only(reports, monkeypatch):  # noqa: F811
    client = reports.client
    pid = project(client, {"wing": wing()}, kind="wing")
    rid = client.post(f"/v1/projects/{pid}/reports", json={}).json()["id"]
    handed = []
    monkeypatch.setattr(report_document, "pdf", lambda written: handed.append(written) or b"%PDF-1.7 the report")
    answer = client.get(f"/v1/projects/{pid}/reports/{rid}/pdf")
    assert answer.status_code == 200 and answer.content == b"%PDF-1.7 the report"
    assert answer.headers["content-type"] == "application/pdf"
    assert answer.headers["content-disposition"] == 'attachment; filename="Example-straight-wing.pdf"'
    assert handed[0]["id"] == rid and handed[0] == client.get(f"/v1/projects/{pid}/reports/{rid}").json() | {"run_id": None}
    colleague = {access.HEADER: token(email="colleague@example.com")}
    assert client.get(f"/v1/projects/{pid}/reports/{rid}/pdf", headers=colleague).status_code == 404
    assert client.get(f"/v1/projects/{pid}/reports/{uuid.uuid4()}/pdf").status_code == 404


@needs_test_database
def test_with_no_typesetter_the_route_says_to_print_from_the_page(reports, monkeypatch):  # noqa: F811
    client = reports.client
    pid = project(client, {"wing": wing()}, kind="wing")
    rid = client.post(f"/v1/projects/{pid}/reports", json={}).json()["id"]
    monkeypatch.setattr(report_document, "typesetter", lambda: None)
    answer = client.get(f"/v1/projects/{pid}/reports/{rid}/pdf")
    assert answer.status_code == 503 and answer.json()["detail"] == reports.main.NO_TYPESETTER


@needs_test_database
def test_with_the_switch_off_the_pdf_route_does_not_exist(kinds_api):  # noqa: F811
    pid = project(kinds_api.client, {"wing": wing()}, kind="wing")
    assert kinds_api.client.get(f"/v1/projects/{pid}/reports/{uuid.uuid4()}/pdf").status_code == 404
