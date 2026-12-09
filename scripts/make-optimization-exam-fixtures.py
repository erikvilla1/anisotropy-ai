"""Writes tests/fixtures/optimization/<case>-search.json, the API's answer to each case of the Optimization agent's exam (ADR-0209): a
bounded search from Anisotropy's two example repairs, from two cases of the Repair agent's exam (loaded past what any repair tried
carries, no adhesive strength), from the example wing and from two wings made from it (one that fails and a few plies fix, one that no
wing within the bounds fixes). Each answer is what POST /v1/repairs/search or /v1/wings/search gives, the Optimization agent's skills
included; the MCP server's stand-in answers those to the exam's questions, and api/tests/test_design_search_api.py holds each file to the
API as it stands.

Run from the repository root:

    uv run --project api python scripts/make-optimization-exam-fixtures.py
"""
from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from anisotropy_api.main import REPAIR_SEARCH, WING_SEARCH, app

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


def main() -> None:
    client = TestClient(app, headers={"X-Anisotropy-Actor": "test"})
    for name, (route, case) in CASES.items():
        out = OUT / f"{name}-search.json"
        out.write_text(json.dumps(answer(route, case, client), separators=(",", ":"), ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print(f"wrote {out}")


if __name__ == "__main__":
    main()
