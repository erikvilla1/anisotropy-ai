"""Writes tests/fixtures/repair/exam/<case>-answer.json, the API's answer to each case of the Repair agent's exam (ADR-0208): each case,
tests/fixtures/repair/exam/<case>.toml, is Anisotropy's example flush repair with one trap set (a load past the adhesive's elastic limit,
no load, no shear strength, short steps, steep steps, a thick bondline, a patch of other angles or of another stiffness), and its answer
is what POST /v1/repairs/analyze gives for it, the standing and the Repair agent's skills included. The MCP server's stand-in answers
those to the exam's questions, so the questions meet what the API says; api/tests/test_repair_standing_api.py holds each file to the
API as it stands.

Run from the repository root:

    uv run --project api python scripts/make-repair-exam-fixtures.py
"""
from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from anisotropy_api.main import REPAIRS, app

EXAM = Path("tests/fixtures/repair/exam")


def answer(case: Path, client: TestClient) -> dict:
    """The API's answer to one case, with no run id and the engine's version fixed, so the files do not change from run to run."""
    found = client.post(REPAIRS, json={"toml": case.read_text(encoding="utf-8")})
    found.raise_for_status()
    return {**found.json(), "run_id": None, "engine_version": "0.1.0"}


def main() -> None:
    client = TestClient(app, headers={"X-Anisotropy-Actor": "test"})
    for case in sorted(EXAM.glob("*.toml")):
        out = EXAM / f"{case.stem}-answer.json"
        out.write_text(json.dumps(answer(case, client), separators=(",", ":"), ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print(f"wrote {out}")


if __name__ == "__main__":
    main()
