"""Write the answers the MCP server's stand-in API gives `solve_laminate` (ADR-0210): every laminate a bank's question puts to that tool,
solved by the API's own `POST /v1/laminates/solve`, checks and skills included (all but `DROPPED`), into
tests/fixtures/laminate-exam/answers.json; and the Layup agent's situations and skills the API adds to the example wing's answer
(ADR-0210 amendment 1), into tests/fixtures/laminate-exam/wing-skills.json, which the stand-in adds to the wing's kept answer.

The stand-in (mcp-server/tests/conftest.py) answers a body with the answer written here for the same body, so the free check of the
banks reads what the API says today. Write the file again when a laminate check, a skill or a bank's laminate changes. Run from the
repository root:

    uv run --project api python scripts/make-laminate-exam-fixtures.py
"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from anisotropy_api.main import app

REPO = Path(__file__).resolve().parents[1]
BANKS = REPO / "tests" / "assistant-questions"
OUT = REPO / "tests" / "fixtures" / "laminate-exam" / "answers.json"
WING_OUT = REPO / "tests" / "fixtures" / "laminate-exam" / "wing-skills.json"
EXAMPLE_WING = REPO / "engine" / "examples" / "example-wing.toml"
TOOL = "solve_laminate"
DROPPED = ("results", "case")  # the engine's full results and the solved case: the tool passes neither on, so the file keeps neither


def bodies() -> list[dict]:
    """Every laminate a bank's question puts to the tool, once each, in the banks' order."""
    seen: list[dict] = []
    for path in sorted(BANKS.glob("*.json")):
        for question in json.loads(path.read_text(encoding="utf-8"))["questions"]:
            asked = question.get("mcp") or {}
            if asked.get("tool") == TOOL and asked["args"] not in seen:
                seen.append(asked["args"])
    return seen


def main() -> None:
    client = TestClient(app)
    written = []
    for body in bodies():
        response = client.post("/v1/laminates/solve", json=body, headers={"X-Anisotropy-Actor": "test"})
        if response.status_code != 200:
            raise SystemExit(f"{json.dumps(body)} was refused: {response.status_code} {response.text}")
        answer = {key: value for key, value in response.json().items() if key not in DROPPED}
        written.append({"request": body, "answer": answer})
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(written, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"written {len(written)} answers to {OUT.relative_to(REPO)}")
    response = client.post("/v1/wings/analyze", json={"toml": EXAMPLE_WING.read_text(encoding="utf-8")}, headers={"X-Anisotropy-Actor": "test"})
    if response.status_code != 200:
        raise SystemExit(f"the example wing was refused: {response.status_code} {response.text}")
    wing = {key: response.json()[key] for key in ("situations", "skills")}
    WING_OUT.write_text(json.dumps(wing, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"written the example wing's {wing['situations']} to {WING_OUT.relative_to(REPO)}")


if __name__ == "__main__":
    main()
