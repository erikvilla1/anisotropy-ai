"""A coupon's and a plate's bounded search (ADR-0209 amendment 2): the suggestion's rules applied round after round, each setup judged
by a preview, ranked "pass first, then per kg", run as a job the requester asks for until it is done, and the Optimization exam's
coupon and plate cases held to the API's answers where the fea package's kernel can run."""

import json
import shutil
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from anisotropy_api import main, setup_search, setup_tools, specialists
from anisotropy_api import suggestions as rules
from anisotropy_api.coupon_jobs import FEA, studio_command
from anisotropy_api.live import LiveSolver
from anisotropy_api.main import SETUP_SEARCHES, app
from anisotropy_api.settings import ALL_TESTS_VARIABLE, RECORDING_VARIABLE

from test_shape_tools import COUPON
from test_suggestions import FORCED, raised, same

OUT = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "optimization"
SETUP_CASES = ("coupon-forced", "coupon-travel", "plate-held", "coupon-far-short")


def model(content: dict) -> float:
    """A stand-in R: the 90° plies crack first, each pair of 0° plies added raises R by 0.5, and R goes with the width."""
    form = setup_tools.form_of(content)
    zeros = sum(form.get(f"ply_{i}") == "0" for i in range(1, rules.MAX_PLY_ROWS + 1))
    width = float(form.get("width") or 25.0)
    return (0.8 + 0.5 * (zeros - 1)) * width / 25.0


def preview_of(refuse_wide: bool = False, wait: threading.Event | None = None):
    asked = []

    def preview(content):
        if wait is not None:
            wait.wait(5)
        asked.append(content)
        form = setup_tools.form_of(content)
        if refuse_wide and form.get("width"):
            return rules.Previewed(None, {"items": [{"id": "geometry", "label": "Geometry", "state": "fail", "message": "too wide"}]})
        return rules.Previewed(raised(model(content)), {"state": "ready", "items": [], "built": [{"row": "width", "value": 25.0, "reason": "the standard"}]})
    return preview, asked


# ------------------------------------------------------------------------------------------- the search, on a stand-in preview

def test_a_failing_coupon_gets_the_setups_that_hold_first_the_lightest_first_each_previewed_once():
    preview, asked = preview_of()
    found = setup_search.search_setup(FORCED, preview)
    assert found["state"] == "found" and found["fails"] and found["any_passes"]
    assert found["before"]["factor"] == pytest.approx(0.8) and found["before"]["plies"] == 8 and found["before"]["width"] == 25.0
    first = found["best"][0]
    assert first["passes"] and first["mass_added"] == 0.25 and first["words"] == ["Add two 0° plies: [45/0/−45/90]s → [45/0/−45/90/0]s"]
    assert [row["mass_added"] for row in found["best"]] == sorted(row["mass_added"] for row in found["best"])
    assert all(row["judged"]["factor"] > found["before"]["factor"] * 1.01 for row in found["best"])
    keys = [setup_tools.content_digest(c) for c in asked]
    assert len(keys) == len(set(keys)) == found["worked"] + 1  # the setup as stated, and each setup tried once
    assert found["situations"] == ["designs-found", "preview-ranked"] and found["ranked_by"].startswith("A setup that holds")
    assert found["digest"] == setup_tools.content_digest(FORCED) and found["stopped"] is None


def test_each_step_carries_the_row_changes_the_page_applies_and_a_turn_the_ten_percent_rule_refuses_is_kept_with_its_reason():
    preview, _ = preview_of()
    found = setup_search.search_setup(FORCED, preview)
    step = found["best"][0]["changes"][0]["change"]
    assert step["kind"] == "plies" and step["rows"] == [{"action": "row", "key": "ply_5", "value": "0"}] and step["done"] == ["Ply 5: blank → 0"]
    refused = [t for t in found["tried"] if t["state"] == "refused"]
    assert refused and all(t["reason"] == "it would leave fewer than 10 % of the plies at 90°" for t in refused)
    wider = next(t for t in found["tried"] if t["titles"] == ["Make it 25 % wider"])
    assert wider["state"] == "worked" and wider["judged"]["width"] == 31.25


def test_a_setup_the_check_refuses_is_said_not_worked_and_the_search_goes_on():
    preview, _ = preview_of(refuse_wide=True)
    found = setup_search.search_setup(FORCED, preview)
    wider = next(t for t in found["tried"] if t["titles"] == ["Make it 25 % wider"])
    assert wider["state"] == "refused" and wider["reason"] == "the setup check refuses it: Geometry: too wide"
    assert found["state"] == "found"


def test_a_coupon_that_holds_is_ranked_by_r_added_per_mass_and_a_wider_part_no_better_is_covered():
    held = {**FORCED, "form": {**FORCED["form"], "value": "10000"}}  # the stand-in is the same at any load: 0.8 fails; raise it
    preview, _ = preview_of()

    def holding(content):
        answer = preview(content)
        return rules.Previewed(raised(model(content) + 0.5), answer.checklist)
    found = setup_search.search_setup(held, holding)
    assert not found["fails"] and found["ranked_by"].startswith("The most R added")
    gains = [(row["judged"]["factor"] - found["before"]["factor"]) / row["mass_added"] for row in found["best"]]
    assert gains == sorted(gains, reverse=True)
    assert len({tuple(row["words"]) for row in found["best"]}) == len(found["best"])


def test_under_a_set_travel_nothing_is_searched_and_the_reason_is_the_suggestions():
    preview, asked = preview_of()
    travel = {**COUPON}
    found = setup_search.search_setup(travel, lambda c: rules.Previewed(
        {**raised(0.8), "applied": {"control": "displacement", "value": 1.0, "unit": "mm"}}, preview(c).checklist))
    assert found["state"] == "none" and found["reason"] == rules.TRAVEL and found["situations"] == ["nothing-better"] and found["worked"] == 0


def test_a_setup_that_does_not_solve_is_unsolved_with_the_checks_reason():
    with pytest.raises(setup_search.Unsolved, match="Laminate: not symmetric"):
        setup_search.search_setup(FORCED, lambda c: rules.Previewed(None, {"items": [{"id": "laminate", "label": "Laminate", "state": "fail",
                                                                                      "message": "not symmetric"}]}))


def test_the_same_answer_at_any_parallel_and_a_time_bound_says_it_stopped():
    one = setup_search.search_setup(FORCED, preview_of()[0])
    three = setup_search.search_setup(FORCED, preview_of()[0], parallel=3)
    assert {**one, "seconds": 0} == {**three, "seconds": 0}
    late = setup_search.search_setup(FORCED, preview_of()[0], seconds=0.0)
    assert late["rounds"] == 1 and late["stopped"] == "time" and "search-capped" in late["situations"]


# ------------------------------------------------------------------------------------------- the job and its routes

client = TestClient(app, headers={"X-Anisotropy-Actor": "test"})


@pytest.fixture
def stand_in(monkeypatch):
    monkeypatch.setenv(RECORDING_VARIABLE, "off")
    monkeypatch.setattr(app.state, "live", LiveSolver(None, Path("/nonexistent"), 2), raising=False)
    monkeypatch.setattr(app.state, "settings", None, raising=False)
    monkeypatch.setattr(app.state, "searches", setup_search.SearchJobs(), raising=False)
    gate = threading.Event()
    monkeypatch.setattr(main, "_search_previewer", lambda request: preview_of(wait=gate)[0])
    return gate


def finished(search: str, actor: str = "test") -> dict:
    for _ in range(200):
        job = client.get(f"{SETUP_SEARCHES}/{search}", headers={"X-Anisotropy-Actor": actor}).json()
        if job["state"] != "running":
            return job
        time.sleep(0.02)
    raise AssertionError("the search did not end")


def test_a_search_starts_as_a_job_answers_when_done_with_the_skills_of_its_situations_and_applies_nothing(stand_in):
    started = client.post(SETUP_SEARCHES, json={"content": FORCED})
    assert started.status_code == 202
    job = started.json()
    assert job["state"] == "running" and job["kind"] == "coupon" and job["bounds"] == {"tries": 40, "rounds": 3, "beam": 3, "keep": 3}
    assert client.post(SETUP_SEARCHES, json={"content": FORCED}).status_code == 429  # one running per person
    stand_in.set()
    done = finished(job["search"])
    answer = done["answer"]
    assert done["state"] == "done" and done["worked"] == answer["worked"] and answer["kind"] == "coupon"
    assert answer["skills"] == specialists.skills_for("optimization", answer["situations"])
    assert {s["name"] for s in answer["skills"]} == {"offer-the-options", "run-the-pick"}
    assert answer["digest"] == setup_tools.content_digest(FORCED)


def test_another_persons_search_and_one_not_held_are_not_found_in_the_same_words(stand_in):
    stand_in.set()
    search = client.post(SETUP_SEARCHES, json={"content": FORCED}).json()["search"]
    other = client.get(f"{SETUP_SEARCHES}/{search}", headers={"X-Anisotropy-Actor": "assistant"})
    gone = client.get(f"{SETUP_SEARCHES}/no-such-search")
    assert other.status_code == gone.status_code == 404 and other.json() == gone.json()
    finished(search)


def test_a_setup_that_does_not_solve_ends_unsolved_with_the_reason(stand_in, monkeypatch):
    monkeypatch.setattr(main, "_search_previewer", lambda request: lambda content: rules.Previewed(
        None, {"items": [{"id": "load", "label": "Load", "state": "missing", "message": "give a value"}]}))
    search = client.post(SETUP_SEARCHES, json={"content": FORCED}).json()["search"]
    job = finished(search)
    assert job["state"] == "unsolved" and job["reason"] == "Load: give a value" and job["answer"] is None


def test_a_finished_search_is_dropped_an_hour_after_it_ended():
    jobs = setup_search.SearchJobs()
    job = jobs.start("me", "coupon", lambda told: {"state": "none"})
    for _ in range(100):
        if job.ended:
            break
        time.sleep(0.01)
    assert jobs.get("me", job.id) is job and jobs.get("you", job.id) is None
    job.ended -= setup_search.KEPT_S + 1
    assert jobs.get("me", job.id) is None


# ------------------------------------------------------------------------------------------- the exam's cases, on the kernel's own previews

needs_fea = pytest.mark.skipif(shutil.which("uv") is None or not (FEA / ".venv").is_dir(),
                               reason="the fea environment is not installed (cd fea && uv sync)")


@pytest.fixture(scope="module")
def warm(tmp_path_factory):
    live = LiveSolver(studio_command(), tmp_path_factory.mktemp("setup-search") / "live", 1, timeout_s=120.0, wait_s=120.0)
    yield live
    live.close()


def test_the_exams_coupon_and_plate_cases_set_every_situation_but_the_bounds_and_the_hand_calculation():
    said = {s for name in SETUP_CASES for s in (json.loads((OUT / f"{name}-setup-search.json").read_text(encoding="utf-8"))["job"]["answer"]
                                                  or {}).get("situations", [])}
    assert said == {"designs-found", "nothing-better", "goal-not-reached", "preview-ranked"}


@needs_fea
def test_the_exams_coupon_and_plate_cases_are_the_apis_answers(warm, monkeypatch):
    """tests/fixtures/optimization/<case>-setup-search.json: what the MCP server's stand-in answers to the exam's questions; write them
    again with `uv run --project api python scripts/make-optimization-exam-fixtures.py` when a rule, an order or a skill changes."""
    monkeypatch.setenv(RECORDING_VARIABLE, "off")
    monkeypatch.setattr(app.state, "live", warm, raising=False)
    monkeypatch.setattr(app.state, "settings", None, raising=False)
    monkeypatch.setattr(app.state, "searches", setup_search.SearchJobs(), raising=False)
    monkeypatch.delenv(ALL_TESTS_VARIABLE, raising=False)
    for name in SETUP_CASES:
        kept = json.loads((OUT / f"{name}-setup-search.json").read_text(encoding="utf-8"))
        search = client.post(SETUP_SEARCHES, json={"content": kept["content"]}).json()["search"]
        job = finished_slowly(search)
        answer, held = job["answer"], kept["job"]["answer"]
        for key in ("state", "before", "best", "worked", "rounds", "capped", "situations", "skills", "reason", "ranked_by"):
            assert same(answer[key], held[key]), f"{name}: {key}"


def finished_slowly(search: str) -> dict:
    for _ in range(600):
        job = client.get(f"{SETUP_SEARCHES}/{search}").json()
        if job["state"] != "running":
            return job
        time.sleep(0.5)
    raise AssertionError("the search did not end in five minutes")
