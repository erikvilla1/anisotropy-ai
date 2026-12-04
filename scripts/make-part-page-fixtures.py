"""Writes tests/fixtures/part-page/*.json, the part page's browser test's answers of the part routes (ADR-0172), from a running API and
the fea test library's public parts: the product's example wing and the skin panel (fea/tests/part_library.py), never a customer's part.

    POST /v1/part-maps    the map and its drawing (ADR-0167 amendment 3)
    POST /v1/part-solves  the solve started, then GET as it is polled until it ends (ADR-0170)

The setups solved are those the plans' approvals left in the API's own contract (tests/fixtures/planner/part-approve*.json, written by
api/tests/test_part_plans_api.py), so the page's test plans, approves and solves one part from end to end. Run from the repository root
with the API on port 8781 (records off is enough) and the STEP files written by the library into a folder:

    python scripts/make-part-page-fixtures.py <folder with product-wing.step and skin-panel-surface.step>

The wing's solve takes a few minutes at its default element size.

With `--repairs` it writes the repair's answers instead (ADR-0172 amendment 3, ADR-0176): the wing's approved repair
(tests/fixtures/planner/part-approve-repair-wing.json) started on POST /v1/part-repairs and polled until it ends, at the plan's 0.5 kPa
(part-repair-wing-running.json and -done.json) and again at 8 kPa (-past.json), and the repair page's hand calculation of the done
repair's file on POST /v1/repairs/analyze (-analyze.json). Each repair is one solve of the wing, about three minutes here.

    python scripts/make-part-page-fixtures.py <folder with product-wing.step> --repairs

With `--references` it writes what the part's chat is answered from for a question of rules or theory (ADR-0127 amendment 1): POST
/v1/workspace/theory-sections with `about` "part", as the page asks it, for the bank's questions of the pages and one the pages do not
cover (part-references.json). It needs no STEP file; `--api` names another address of the API.

    python scripts/make-part-page-fixtures.py --references --api http://127.0.0.1:8783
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


def polled(started_with: dict) -> list[dict]:
    """A job started and polled until it ends: each state and stage once, and the end; the run ids taken out. Polled often, since the
    check, the site and the hand working each take a second or two."""
    status, headers, started = asked("POST", "/v1/part-repairs", started_with)
    assert status == 202, started
    polls, seen = [started], {(started["state"], started.get("stage"))}
    while polls[-1]["state"] in ("queued", "running"):
        time.sleep(0.1)
        _, _, now = asked("GET", headers["location"])
        if (now["state"], now.get("stage")) not in seen or now["state"] not in ("queued", "running"):
            seen.add((now["state"], now.get("stage")))
            polls.append(now)
    for poll in polls:
        poll["run_id"] = None
    return polls


def written(name: str, about: str, body: dict) -> None:
    with open(OUT / f"{name}.json", "w", encoding="utf-8", newline="\n") as f:
        json.dump({"about": about, **body}, f, ensure_ascii=False, indent=1)
        f.write("\n")


def repairs(folder: Path) -> None:
    """The wing's repair as the page starts it after its plan's approval, at the plan's pressure and at 8 kPa."""
    step = base64.b64encode((folder / "product-wing.step").read_bytes()).decode()
    _, _, read = asked("POST", "/v1/part-maps", {"file_base64": step})
    approved = json.loads((PLANNER / "part-approve-repair-wing.json").read_text(encoding="utf-8"))
    repair = next(s["repair"] for s in approved["plan"]["steps"] if s.get("repair"))
    setup = approved["setup"]
    eight = {**setup, "loads": [{**load, "pressure_kPa": 8.0} for load in setup["loads"]]}
    where = ("Written by scripts/make-part-page-fixtures.py --repairs from a running API on the fea library's public product wing "
             "(fea/tests/part_library.py), set up and repaired as tests/fixtures/planner/part-approve-repair-wing.json approves it")
    polls = polled({"file_base64": step, "part_map": read["map"], "setup": setup, "repair": repair})
    written("part-repair-wing-running", f"A part's repair as GET /v1/part-repairs/{{id}} answers it from its start to its end. {where}.",
            {"polls": polls})
    done = polls[-1]
    written("part-repair-wing-done", f"A part's repair as GET /v1/part-repairs/{{id}} answers it once done. {where}.", done)
    past = polled({"file_base64": step, "part_map": read["map"], "setup": eight, "repair": repair})[-1]
    written("part-repair-wing-past", f"A part's repair as GET /v1/part-repairs/{{id}} answers it once done, the pressure 8 kPa in place of "
            f"the plan's 0.5 kPa, so the adhesive is past its elastic limit. {where}.", past)
    status, _, analyzed = asked("POST", "/v1/repairs/analyze", {"repair": done["result"]["repair_file"]})
    assert status == 200, analyzed
    analyzed["run_id"] = None
    written("part-repair-wing-analyze", "The repair page's hand calculation of the repair the part page opens there "
            "(part-repair-wing-done.json, its repair_file), as POST /v1/repairs/analyze answers it. Written by "
            "scripts/make-part-page-fixtures.py --repairs from a running API.", analyzed)
    for name, poll in (("done", done), ("past", past)):
        result = poll.get("result") or {}
        print(name, poll["state"], poll.get("problem"), result.get("says"))


REFERENCE_QUESTIONS = ("what does a strength ratio of 1.5 mean", "why are plus and minus 45 plies on the outside",
                       "is the joint between the spar and the skin modelled", "does the check include buckling",
                       "how are the support reactions worked out from the element forces", "why is the sky blue?")


def references() -> None:
    """The sections the part's chat is handed for each question, as `partReferences` in lib/studio-api.ts asks for them."""
    answers = {}
    for question in REFERENCE_QUESTIONS:
        status, _, found = asked("POST", "/v1/workspace/theory-sections", {"question": question, "about": "part", "limit": 3})
        assert status == 200, found
        answers[question] = {**found, "run_id": None}
    written("part-references", "What POST /v1/workspace/theory-sections answers the part's chat for a question of rules or theory "
            "(about \"part\", limit 3), by question. Written by scripts/make-part-page-fixtures.py --references from a running API; write "
            "it again when the pages change.", {"answers": answers})
    for question, found in answers.items():
        print(question, [s["id"] for s in found["sections"]])


if __name__ == "__main__":
    if "--api" in sys.argv:
        API = sys.argv[sys.argv.index("--api") + 1]
    if "--references" in sys.argv[1:]:
        references()
    elif "--repairs" in sys.argv[2:]:
        repairs(Path(sys.argv[1]))
    else:
        main(Path(sys.argv[1]))
