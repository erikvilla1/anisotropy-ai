"""Writes tests/fixtures/part-page/*.json, the part page's browser test's answers of the part routes (ADR-0172), from a running API and
the fea test library's public parts: the product's example wing and the skin panel (fea/tests/part_library.py), never a customer's part.

    POST /v1/part-maps    the map and its drawing (ADR-0167 amendment 3)
    POST /v1/part-solves  the solve started, then GET as it is polled until it ends (ADR-0170)

The setups solved are those the plans' approvals left in the API's own contract (tests/fixtures/planner/part-approve*.json, written by
api/tests/test_part_plans_api.py), so the page's test plans, approves and solves one part from end to end. Run from the repository root
with the API on port 8781 (records off is enough) and the STEP files written by the library into a folder:

    python scripts/make-part-page-fixtures.py <folder with product-wing.step and skin-panel-surface.step>

The wing's solve takes a few minutes at its default element size.
"""
import base64
import json
import sys
import time
import urllib.request
from pathlib import Path

API = "http://127.0.0.1:8781"
OUT = Path("tests/fixtures/part-page")
PLANNER = Path("tests/fixtures/planner")
OPEN = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # a local API: never through the proxy
H = {"Content-Type": "application/json", "X-Anisotropy-Actor": "browser"}
PARTS = {"product-wing": "part-approve.json", "skin-panel-surface": "part-approve-answered.json"}


def asked(method, path, body=None):
    request = urllib.request.Request(f"{API}{path}", data=None if body is None else json.dumps(body).encode(), headers=H, method=method)
    with OPEN.open(request, timeout=600) as found:
        return found.status, dict(found.headers), json.load(found)


def main(folder: Path) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, approval in PARTS.items():
        step = base64.b64encode((folder / f"{name}.step").read_bytes()).decode()
        _, _, read = asked("POST", "/v1/part-maps", {"file_base64": step})
        read["run_id"] = None
        setup = json.loads((PLANNER / approval).read_text(encoding="utf-8"))["setup"]
        status, headers, started = asked("POST", "/v1/part-solves", {"file_base64": step, "part_map": read["map"], "setup": setup})
        assert status == 202, started
        polls, seen = [started], {(started["state"], started.get("stage"))}
        while polls[-1]["state"] in ("queued", "running"):
            time.sleep(2)
            _, _, now = asked("GET", headers["location"])
            if (now["state"], now.get("stage")) not in seen or now["state"] not in ("queued", "running"):
                seen.add((now["state"], now.get("stage")))
                polls.append(now)
        for poll in polls:
            poll["run_id"] = None
        about = ("Answers of the API for the part page's browser test (ADR-0172), from the fea test library's public part "
                 f"{name}; written by scripts/make-part-page-fixtures.py from a running API; write them again when its answers change")
        with open(OUT / f"{name}.json", "w", encoding="utf-8", newline="\n") as f:
            # one line: the drawing's numbers one to a line would make the file five times larger
            json.dump({"about": about, "read": read, "setup": setup, "polls": polls}, f, ensure_ascii=False, separators=(",", ":"))
            f.write("\n")
        result = polls[-1].get("result") or {}
        print(name, read["state"], read["drawing"]["triangles"], [(p["state"], p.get("stage")) for p in polls],
              result.get("mesh"), polls[-1].get("problem"))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
