"""Writes tests/fixtures/optimization/<case>-search.json, the API's answer to each case of the Optimization agent's exam (ADR-0209): a
bounded search from Anisotropy's two example repairs, from two cases of the Repair agent's exam (loaded past what any repair tried
carries, no adhesive strength), from the example wing and from two wings made from it (one that fails and a few plies fix, one that no
wing within the bounds fixes). Each answer is what POST /v1/repairs/search or /v1/wings/search gives, the Optimization agent's skills
included; the MCP server's stand-in answers those to the exam's questions, and api/tests/test_design_search_api.py holds each file to the
API as it stands.

A coupon's and a plate's search (amendment 2) is judged by preview solves of the fea package's kernel, so those cases are written only
where the fea environment is installed (cd fea && uv sync): tests/fixtures/optimization/<case>-setup-search.json holds the setup searched
(from tests/fixtures/suggestion/answers.json, one made from it at a far higher load) and what GET /v1/workspace/searches/{id} answers
once it is done; api/tests/test_setup_search.py holds each to the API where the kernel can run.

Run from the repository root:

    uv run --project api python scripts/make-optimization-exam-fixtures.py
"""
from __future__ import annotations

import json
import shutil
import tempfile
import time
from pathlib import Path

from fastapi.testclient import TestClient

from anisotropy_api.coupon_jobs import FEA, studio_command
from anisotropy_api.live import LiveSolver
from anisotropy_api.main import REPAIR_SEARCH, SETUP_SEARCHES, WING_SEARCH, app

OUT = Path("tests/fixtures/optimization")
EXAMPLES = Path("engine/examples")
REPAIR_EXAM = Path("tests/fixtures/repair/exam")
# each case: the route it is searched on and the file searched
CASES = {
    "repair-example": (REPAIR_SEARCH, EXAMPLES / "example-patch-repair.toml"),
    "repair-external": (REPAIR_SEARCH, EXAMPLES / "example-external-patch-repair.toml"),
    "repair-past-limit": (REPAIR_SEARCH, REPAIR_EXAM / "past-limit.toml"),
    "repair-no-strength": (REPAIR_SEARCH, REPAIR_EXAM / "no-strength.toml"),
    "wing-example": (WING_SEARCH, EXAMPLES / "example-wing.toml"),
    "wing-fails": (WING_SEARCH, OUT / "wing-fails.toml"),
    "wing-far-short": (WING_SEARCH, OUT / "wing-far-short.toml"),
}


def answer(route: str, case: Path, client: TestClient) -> dict:
    """The API's answer to one case, with no run id, the engine's version fixed and no time taken, so the files do not change from run
    to run."""
    found = client.post(route, json={"toml": case.read_text(encoding="utf-8")})
    found.raise_for_status()
    return {**found.json(), "run_id": None, "engine_version": "0.1.0", "seconds": None}


def setup_cases() -> dict[str, dict]:
    """The coupon's and the plate's cases: three setups of the suggestion's stand-in answers (a coupon under a force that fails at it, a
    coupon under a set travel, a held plate that holds) and the first at six times its force, which no setup within the bounds holds."""
    held = json.loads(Path("tests/fixtures/suggestion/answers.json").read_text(encoding="utf-8"))
    forced = held["forced"]["content"]
    far = {**forced, "form": {**forced["form"], "value": str(int(forced["form"]["value"]) * 6)}}
    return {"coupon-forced": forced, "coupon-travel": held["travel"]["content"], "plate-held": held["plate"]["content"], "coupon-far-short": far}


def setup_answer(content: dict, client: TestClient) -> dict:
    """The API's answer to one setup's search once done, its id, run id, engine's version and times fixed."""
    started = client.post(SETUP_SEARCHES, json={"content": content})
    started.raise_for_status()
    search = started.json()["search"]
    while (job := client.get(f"{SETUP_SEARCHES}/{search}").json())["state"] == "running":
        time.sleep(0.5)
    if job.get("answer"):
        job["answer"] = {**job["answer"], "run_id": None, "engine_version": "0.1.0", "seconds": None}
    return {**job, "search": "exam", "seconds": None}


def main() -> None:
    client = TestClient(app, headers={"X-Anisotropy-Actor": "test"})
    for name, (route, case) in CASES.items():
        out = OUT / f"{name}-search.json"
        out.write_text(json.dumps(answer(route, case, client), separators=(",", ":"), ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print(f"wrote {out}")
    if shutil.which("uv") is None or not (FEA / ".venv").is_dir():
        print("the fea environment is not installed (cd fea && uv sync): the coupon's and the plate's cases are not written")
        return
    live = LiveSolver(studio_command(), Path(tempfile.mkdtemp()) / "live", 1, timeout_s=120.0, wait_s=120.0)
    app.state.live, app.state.settings = live, None
    try:
        for name, content in setup_cases().items():
            out = OUT / f"{name}-setup-search.json"
            kept = {"content": content, "job": setup_answer(content, client)}
            out.write_text(json.dumps(kept, separators=(",", ":"), ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
            print(f"wrote {out}")
    finally:
        live.close()


if __name__ == "__main__":
    main()
