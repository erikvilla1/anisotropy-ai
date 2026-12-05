"""A coupon job's result read at a place named in words (ADR-0181): POST /v1/coupon-jobs/{id}/at hands the fields the run wrote, the
place and the quantity to fea/tools/studio_tool.py place, and answers with what it read or the reason it cannot. Stand-ins play the run
and the tool here, so these tests need neither the fea environment nor CalculiX; fea/tests/test_places.py runs the reader and the tool."""

import json
import sys
import uuid

import pytest
from fastapi.testclient import TestClient

from anisotropy_api.coupon_jobs import CouponJobs
from anisotropy_api.main import app, job_recorder

from test_coupon_jobs_api import STAND_IN, ended, form_request

STUDIO_STAND_IN = r'''
"""A stand-in for fea/tools/studio_tool.py place: the quantity chooses what it does; each call is written down beside the tool."""
import argparse, json, pathlib, sys, time
parser = argparse.ArgumentParser()
parser.add_argument("--root")
commands = parser.add_subparsers(dest="command", required=True)
p = commands.add_parser("place"); p.add_argument("fields"); p.add_argument("--place", required=True); p.add_argument("--quantity", required=True)
args = parser.parse_args()
calls = pathlib.Path(__file__).with_name("calls.jsonl")
with calls.open("a", encoding="utf-8") as kept:
    kept.write(json.dumps({"fields": args.fields, "place": json.loads(args.place), "quantity": args.quantity,
                           "summary": json.loads(pathlib.Path(args.fields).read_text(encoding="utf-8"))["summary"]}) + "\n")
if args.quantity == "FAILS":
    sys.exit("studio_tool: the result or the place cannot be read: broken")
if args.quantity == "SLOW":
    time.sleep(5)
if args.quantity == "M_x":
    print(json.dumps({"refused": "this result is a membrane solve, loaded in its plane, so it holds no bending moment"}))
    sys.exit(0)
answer = {"quantity": args.quantity, "words": "laminate stress along y", "value": 25.0, "unit": "MPa", "place": "the centre of the model, (10, 10)",
          "elements": [{"element": "P.1", "centroid": [5.0, 5.0], "centroid_from_point": 7.071068}, {"element": "P.2", "centroid": [15.0, 5.0]}],
          "method": "the mean of 2 elements that share the point", "frame": "x and y are the model's own coordinates in mm",
          "values": [10.0, 40.0]}
print(json.dumps({"answers": [answer]}))
'''

client = TestClient(app, headers={"X-Anisotropy-Actor": "test"})  # no lifespan: nothing is recorded here
CENTRE = {"place": {"point": "centre"}, "quantity": "laminate_sigma_y"}


@pytest.fixture
def jobs(tmp_path, monkeypatch):
    """Coupon jobs that run the run's stand-in and ask the tool's stand-in."""
    (tmp_path / "stand_in.py").write_text(STAND_IN, encoding="utf-8")
    (tmp_path / "studio_stand_in.py").write_text(STUDIO_STAND_IN, encoding="utf-8")
    registry = CouponJobs([sys.executable, str(tmp_path / "stand_in.py")], job_recorder(app), tmp_path / "jobs",
                          studio=[sys.executable, str(tmp_path / "studio_stand_in.py")])
    monkeypatch.setattr(app.state, "coupon_jobs", registry, raising=False)
    return registry


def calls(tmp_path) -> list[dict]:
    path = tmp_path / "calls.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.is_file() else []


def done_job(**changes) -> str:
    started = client.post("/v1/coupon-jobs", json=form_request(pdf=False, **changes)).json()
    assert ended(started["job_id"])["state"] == "done"
    return started["job_id"]


def test_a_done_jobs_result_is_read_at_a_place_from_the_fields_the_run_wrote(jobs, tmp_path):
    job_id = done_job()
    answer = client.post(f"/v1/coupon-jobs/{job_id}/at", json=CENTRE)
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert body["job_id"] == job_id and body["quantity"] == "laminate_sigma_y" and body["refused"] is None
    (read,) = body["answers"]
    assert read["value"] == 25.0 and read["values"] == [10.0, 40.0] and [e["element"] for e in read["elements"]] == ["P.1", "P.2"]
    assert read["elements"][1]["centroid_from_point"] is None and read["off"] is None and "model's own coordinates" in read["frame"]
    (call,) = calls(tmp_path)
    assert call["fields"].endswith("fields.json") and call["summary"] == {"reaction": {"value": 1.0}}  # the run's own file, as written
    assert call["place"] == {"point": "centre"} and call["quantity"] == "laminate_sigma_y"


def test_a_place_the_result_cannot_answer_is_refused_in_words(jobs):
    body = client.post(f"/v1/coupon-jobs/{done_job()}/at", json={"place": {"point": [5, 5]}, "quantity": "M_x"}).json()
    assert body["answers"] == [] and "holds no bending moment" in body["refused"]


@pytest.mark.parametrize(("asked", "reason"), [
    ({"place": {"point": [1, 2], "hole_edge": {}}, "quantity": "U1"}, "this one names point, hole_edge"),
    ({"place": {"through": {"ply": 1}}, "quantity": "S11"}, "this one names none"),
    ({"place": {"point": [1, 2], "near": 3}, "quantity": "U1"}, "a place has no key 'near'"),
    ({"place": {"hole_edge": {}, "angles_deg": list(range(65))}, "quantity": "tangential"}, "at most 64 numbers"),
    ({"place": {"point": [1, 2]}, "quantity": "sigma y"}, "String should match pattern"),
    ({"place": {"point": [1, 2]}}, "Field required"),
])
def test_a_place_not_written_as_one_starts_nothing(jobs, tmp_path, asked, reason):
    job_id = done_job()
    answer = client.post(f"/v1/coupon-jobs/{job_id}/at", json=asked)
    assert answer.status_code == 422 and reason in answer.text
    assert calls(tmp_path) == []


def test_a_job_with_no_fields_is_409_and_an_unknown_job_404(jobs):
    stopped = client.post("/v1/coupon-jobs", json={"coupon": "STOPS", "run_by": "A. Engineer"}).json()
    assert ended(stopped["job_id"])["state"] == "stopped"
    answer = client.post(f"/v1/coupon-jobs/{stopped['job_id']}/at", json=CENTRE)
    assert answer.status_code == 409 and "has no result to read yet" in answer.json()["detail"]
    assert client.post(f"/v1/coupon-jobs/{uuid.uuid4()}/at", json=CENTRE).status_code == 404


def test_a_tool_that_fails_or_outlasts_its_time_is_answered_with_the_reason(jobs, monkeypatch):
    job_id = done_job()
    failed = client.post(f"/v1/coupon-jobs/{job_id}/at", json={**CENTRE, "quantity": "FAILS"})
    assert failed.status_code == 503 and "cannot be read: broken" in failed.json()["detail"]
    monkeypatch.setattr("anisotropy_api.coupon_jobs.PLACE_TIMEOUT_S", 0.5)
    slow = client.post(f"/v1/coupon-jobs/{job_id}/at", json={**CENTRE, "quantity": "SLOW"})
    assert slow.status_code == 504 and "did not answer in 0.5 s" in slow.json()["detail"]
