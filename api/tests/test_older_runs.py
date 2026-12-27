"""An older run's explanation put right as it is read (`older_runs`): the place of its largest ply stresses, on the stand-in job of
test_assistant.py; the stored file stays as the run wrote it."""

import copy
import hashlib
import json

import pytest

from anisotropy_api import older_runs

from test_assistant import client, ended, jobs  # noqa: F401  (jobs: the fixture)

VALUES = "the largest tension across the fibres is 60.42 MPa in ply 1 (90 degrees) at element 12 (1, 2 mm); these are element centroids in the ply's axes."
OLD = {"writer": "template", "facts": {"criteria": [], "basis": "the whole model", "isotropic": False, "ext_S22_tension": 60.42, "max_S22": 69.95},
       "sentences": ["A coupon.", f"In the whole model, each ply in its own fibre axes: {VALUES}", "No criterion."], "setup_sentences": ["Ready."]}


def fields(basis: str) -> dict:
    return {"summary": {"ply_extremes": {"basis": basis}}}


def never() -> dict:
    raise AssertionError("the fields are not needed")


def test_an_older_runs_gauge_stresses_are_said_in_the_gauge_section_and_no_value_changes():
    before = copy.deepcopy(OLD)
    read = older_runs.explanation_as_read(OLD, lambda: fields("gauge"))
    assert read["sentences"] == ["A coupon.", f"In the gauge section, each ply in its own fibre axes: {VALUES}", older_runs.SOLVE_AGAIN, "No criterion."]
    assert read["facts"] == {**OLD["facts"], "basis": "the gauge section", "ext_basis": "the gauge section", "max_basis": "the whole model",
                             "ext_note": older_runs.SOLVE_AGAIN}
    assert OLD == before and read["setup_sentences"] == ["Ready."]


def test_a_run_whose_place_is_right_is_given_as_it_is():
    assert older_runs.explanation_as_read(OLD, lambda: fields("whole")) is OLD  # no gauge section: a plate, a bending coupon
    for changed in ({"criteria": ["tsai_hill"]}, {"ext_basis": "the gauge section"}):
        sheet = {**OLD, "facts": {**OLD["facts"], **changed}}
        assert older_runs.explanation_as_read(sheet, never) is sheet
    for other in ({"sentences": []}, {"facts": {}}, {"facts": {"criteria": [], "max_S22": 1.0}}):
        assert older_runs.explanation_as_read(other, never) is other


@pytest.mark.parametrize("lost", [None, {}, {"summary": {}}])
def test_with_no_fields_to_read_no_place_is_named(lost):
    read = older_runs.explanation_as_read(OLD, lambda: lost)
    assert read["sentences"][1:3] == [f"Each ply in its own fibre axes: {VALUES}", older_runs.PLACE_LOST]
    assert read["facts"]["basis"] is None and "ext_basis" not in read["facts"] and read["facts"]["ext_note"] == older_runs.PLACE_LOST


def test_an_isotropic_coupons_sentence_is_the_whole_models_and_stays():
    said = ["The largest von Mises stress is 80 MPa."]
    read = older_runs.explanation_as_read({"facts": {**OLD["facts"], "isotropic": True}, "sentences": said}, lambda: fields("gauge"))
    assert read["sentences"] == said and read["facts"]["basis"] == "the whole model" and read["facts"]["ext_basis"] == "the gauge section"


def test_every_route_gives_an_older_run_put_right_and_leaves_its_file(jobs, monkeypatch, tmp_path):  # noqa: F811
    job_id = ended(client.post("/v1/coupon-jobs", json={"coupon": "IM7-UNT-L1", "run_by": "A. Engineer"}).json()["job_id"])["job_id"]
    stored = {"explanation": tmp_path / "explanation.json", "fields": tmp_path / "fields.json"}
    stored["explanation"].write_text(json.dumps(OLD), encoding="utf-8")
    stored["fields"].write_text(json.dumps(fields("gauge")), encoding="utf-8")
    digest, real = hashlib.sha256(stored["explanation"].read_bytes()).hexdigest(), type(jobs).output_file
    monkeypatch.setattr(type(jobs), "output_file", lambda self, job, key: stored.get(key) or real(self, job, key))
    page = client.get(f"/v1/coupon-jobs/{job_id}/files/explanation").json()
    prose = client.post(f"/v1/coupon-jobs/{job_id}/explain", json={"kind": "result"}).json()
    assert page["sentences"] == prose["prose"] and page["facts"] == prose["facts"]
    assert "whole model" not in " ".join(page["sentences"]) and prose["prose"].count(older_runs.SOLVE_AGAIN) == 1
    saved = client.get(f"/v1/coupon-jobs/{job_id}/files/explanation", params={"name": "mine.json"})
    assert saved.headers["content-disposition"] == 'attachment; filename="mine.json"' and saved.json() == page
    assert hashlib.sha256(stored["explanation"].read_bytes()).hexdigest() == digest
    stored["fields"] = tmp_path / "gone.json"
    assert older_runs.PLACE_LOST in client.get(f"/v1/coupon-jobs/{job_id}/files/explanation").json()["sentences"]
