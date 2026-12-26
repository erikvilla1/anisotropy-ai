"""A stand-in for the API (ADR-0107): the answers are the files the browser tests use, which the fea package wrote (`tests/fixtures/`),
so a tool is tried on a real result without a solver. Nothing here reaches a network."""

import asyncio
import base64
import importlib.util
import json
import re
import sys
from functools import cache
from pathlib import Path

import httpx
import pytest
from mcp import Client

from anisotropy_mcp.api import Api
from anisotropy_mcp.server import build
from same_request import plain_change, plain_changes

REPO = Path(__file__).resolve().parents[2]
STUDIO = REPO / "tests" / "fixtures" / "studio"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
WING = REPO / "tests" / "fixtures" / "wing"  # the engine's answers for the wing (ADR-0128), written by scripts/wing-choices.py
REPAIR = REPO / "tests" / "fixtures" / "repair"  # the engine's and the solver's answers for the repair (ADR-0136), written by scripts/repair-choices.py


def repair_case(name: str) -> Path:
    """A case of the Repair agent's exam (ADR-0208): Anisotropy's example flush repair with one trap set, as a file on this machine."""
    return REPAIR / "exam" / f"{name}.toml"


OPTIMIZATION = REPO / "tests" / "fixtures" / "optimization"  # the Optimization agent's exam (ADR-0209), by scripts/make-optimization-exam-fixtures.py


def search_case(toml: str) -> str | None:
    """The case of the Optimization agent's exam a repair or wing file is, by its text, or None: the stand-in answers its search with
    the API's answer to that case."""
    examples = REPO / "engine" / "examples"
    files = {"repair-example": examples / "example-patch-repair.toml", "repair-external": examples / "example-external-patch-repair.toml",
             "repair-past-limit": REPAIR / "exam" / "past-limit.toml", "repair-no-strength": REPAIR / "exam" / "no-strength.toml",
             "wing-example": examples / "example-wing.toml", "wing-fails": OPTIMIZATION / "wing-fails.toml",
             "wing-far-short": OPTIMIZATION / "wing-far-short.toml"}
    return next((name for name, path in files.items() if path.read_text(encoding="utf-8") == toml), None)


SETUP_SEARCH_CASES = ("coupon-forced", "coupon-travel", "plate-held", "coupon-far-short")  # tests/fixtures/optimization/<case>-setup-search.json


def optimization_case(name: str) -> Path:
    """A wing of the Optimization agent's exam (ADR-0209), as a file on this machine."""
    return OPTIMIZATION / f"{name}.toml"


def exam_case(toml: str) -> str | None:
    """The exam case a repair file is, by its text, or None: the stand-in answers it with the API's answer to that case
    (`scripts/make-repair-exam-fixtures.py`)."""
    return next((path.stem for path in sorted((REPAIR / "exam").glob("*.toml")) if path.read_text(encoding="utf-8") == toml), None)
REPAIR_SWEEP = {"quantity": "step_length", "start": 3, "end": 25, "unit": "mm", "load": 230, "load_unit": "N/mm"}  # the sweep the fixture holds
SUGGESTION = REPO / "tests" / "fixtures" / "suggestion"  # the API's answers for one suggestion after a result (ADR-0152), held by api/tests/test_suggestions.py
SECTIONS = [{"id": "engine:5-failure", "document": "Laminate theory", "title": "5. Failure", "text": "Tsai-Hill combines the stresses of a ply."}]
PART_PAGE = REPO / "tests" / "fixtures" / "part-page"  # the API's own answers on the fea test library's public parts (ADR-0172)
PLANNER = REPO / "tests" / "fixtures" / "planner"  # the plans' approvals, with the setup each left and the API's check of it
# The parts the stand-in reads (ADR-0177): the fea test library's public skin panel and the product's own example wing
# (fea/tests/part_library.py), never a customer's part. A test writes one as a file with its name in it, and the stand-in answers that
# file with the part's map as the API read the real one; the real file is read by `test_part_tools.py`'s test with the real API.
CAD_EXAM = ("hole-near-edge", "holes-close", "hole-wide", "unit-slip")  # the CAD agent's exam (ADR-0208 amendment 1), maps of their own
STEP_FILES = {name: f"ISO-10303-21;\n/* the stand-in's {name} */\nEND-ISO-10303-21;\n".encode("ascii")
              for name in ("skin-panel-surface", "product-wing", *(f"cad-{case}" for case in CAD_EXAM))}
PANEL_DESIGN = {"target_strength_ratio": 12, "most_plies": 16, "material": "im7-8552", "ply_thickness_mm": 0.18288, "angles_degrees": None,
                "regions": None, "dataset": None}  # the panel's design the part page's fixtures hold (api/tests/test_part_designs_api.py)


@cache
def theory():
    """The API's own theory search (`api/src/anisotropy_api/theory.py`, the standard library only), loaded by its path: a wing's question
    is searched among the wing's theory and the reference pages as the API searches it (ADR-0127, ADR-0128), so a client's model reads
    the sections the API would send."""
    spec = importlib.util.spec_from_file_location("stand_in_theory", REPO / "api" / "src" / "anisotropy_api" / "theory.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # a dataclass reads its module's names
    spec.loader.exec_module(module)
    return module


def wing_sections(question: str, limit: int) -> list[dict]:
    found = theory().find(question, among=theory().wing_sections(), limit=limit)
    return [{"id": s.id, "document": s.document, "title": s.title, "text": s.shown} for s, _ in found]


def repair_sections(question: str, limit: int) -> list[dict]:
    found = theory().find(question, among=theory().repair_sections(), limit=limit)
    return [{"id": s.id, "document": s.document, "title": s.title, "text": s.shown} for s, _ in found]


def repair_kind(body: dict) -> str:
    """Which example a repair request is of, as the stand-in holds them: the one bonded on top, or the flush one."""
    sent = body.get("toml") if isinstance(body.get("toml"), str) else json.dumps(body.get("repair"))
    return "example-external" if 'kind = "external"' in sent or '"kind": "external"' in sent else "example"


def fixture(name: str, folder: Path = STUDIO) -> dict:
    return json.loads((folder / name).read_text(encoding="utf-8"))


@cache
def design_answers() -> list[dict]:
    """The design library's find as the API answers the bank's questions (`tests/fixtures/design-library/find.json`, ADR-0214)."""
    return json.loads((REPO / "tests" / "fixtures" / "design-library" / "find.json").read_text(encoding="utf-8"))["answers"]


def held_for_words(answers: list[dict], body: dict, same_part) -> dict | None:
    """The answer a find's stand-in holds for the words sent: the one for those very words, else the one whose sentence holds every
    word sent, the fewest words more. A client may send the part's words alone ("web plate with lightening holes") where the bank holds
    the engineer's whole sentence ("Have I solved a web plate with lightening holes before?"): the real find puts the same job first
    for both (api/tests/test_past_jobs.py), so the sentence's answer stands in. Words of no sentence held are not in the stand-in."""
    on_part = [a for a in answers if same_part(a)]
    words = body.get("words")
    exact = [a for a in on_part if a["words"] == words]
    if exact or not isinstance(words, str):
        return exact[0] if exact else None
    terms = lambda text: set(re.findall(r"[a-z0-9]+", text.lower()))  # noqa: E731
    sent = terms(words)
    within = [a for a in on_part if sent and sent <= terms(a["words"])]
    return min(within, key=lambda a: len(terms(a["words"]) - sent)) if within else None


@cache
def past_job_answers() -> list[dict]:
    """The find of similar past jobs as the API answers the bank's questions for an engineer whose closed jobs are made up
    (`tests/fixtures/past-jobs/find.json`, ADR-0222 amendment 3)."""
    return json.loads((REPO / "tests" / "fixtures" / "past-jobs" / "find.json").read_text(encoding="utf-8"))["answers"]


@cache
def parts() -> dict[str, dict]:
    """What the stand-in answers for each part (ADR-0177), every answer the API's own: the map as `POST /v1/part-maps` read the real file,
    the setup the part page holds on it and the API's check of that setup, and each run's polls from its start to its end. For the
    panel, `fixtures/part-answers.json` adds the API's answers to a setup with no load, to a refused design and to an unknown job,
    written by `test_part_tools.py` from a running API, and its mesh study's polls are the API's real study (ADR-0189,
    `part-study-*.json`, written by api/tests/test_part_designs_api.py), as its solve with a probe at its middle is (ADR-0198,
    `part-probe-*.json` of the setup in `skin-panel-probed.json`), and its solve as solid layers (ADR-0201, `part-solid-*.json` of
    the setup in `skin-panel-solid.json`), and its natural frequencies (ADR-0202, `part-modes-*.json` of the setup in
    `skin-panel-modes.json`), and its buckling with its free end pressed (ADR-0202 amendment 1, `part-buckling-*.json` of the setup in
    `skin-panel-buckling.json`)."""
    panel, wing = fixture("skin-panel-surface.json", PART_PAGE), fixture("product-wing.json", PART_PAGE)
    repaired = fixture("part-approve-repair-wing.json", PLANNER)
    recorded = fixture("part-answers.json", FIXTURES)
    return {
        "skin-panel-surface": {"read": panel["read"], "setup": panel["setup"], "check": recorded["check_ready"], "solve": panel["polls"],
                               "design": [fixture("part-design-running.json", PART_PAGE), fixture("part-design-done.json", PART_PAGE)],
                               "study": [fixture("part-study-running.json", PART_PAGE), fixture("part-study-done.json", PART_PAGE)],
                               "probed": fixture("skin-panel-probed.json", PART_PAGE)["setup"],
                               "probe": [fixture("part-probe-running.json", PART_PAGE), fixture("part-probe-done.json", PART_PAGE)],
                               "solid_setup": fixture("skin-panel-solid.json", PART_PAGE)["setup"],
                               "solid": [fixture("part-solid-running.json", PART_PAGE), fixture("part-solid-done.json", PART_PAGE)],
                               "modes_setup": fixture("skin-panel-modes.json", PART_PAGE)["setup"],
                               "modes": [fixture("part-modes-running.json", PART_PAGE), fixture("part-modes-done.json", PART_PAGE)],
                               "buckling_setup": fixture("skin-panel-buckling.json", PART_PAGE)["setup"],
                               "buckling": [fixture("part-buckling-running.json", PART_PAGE), fixture("part-buckling-done.json", PART_PAGE)],
                               "design_asked": PANEL_DESIGN, "recorded": recorded},
        "product-wing": {"read": wing["read"], "setup": repaired["setup"],
                         "check": {"run_id": None, "state": repaired["check"]["state"], "problem": None, "check": repaired["check"]["check"],
                                   "seconds": None},
                         "repair": fixture("part-repair-wing-running.json", PART_PAGE)["polls"],
                         "repair_asked": next(step["repair"] for step in repaired["plan"]["steps"] if step.get("repair"))},
        # the CAD agent's exam: the panel's map with one trap of its shape, as POST /v1/part-maps answers it (scripts/make-cad-exam-fixtures.py)
        **{f"cad-{case}": {"read": fixture(f"{case}-read.json", REPO / "tests" / "fixtures" / "cad" / "exam"), "setup": None}
           for case in CAD_EXAM},
    }


@cache
def laminate_answers() -> list[dict]:
    """The API's answers to every laminate the banks put to solve_laminate, each beside its body (ADR-0210;
    tests/fixtures/laminate-exam/answers.json, written by scripts/make-laminate-exam-fixtures.py)."""
    return json.loads((REPO / "tests" / "fixtures" / "laminate-exam" / "answers.json").read_text(encoding="utf-8"))


@cache
def exams() -> dict[str, dict]:
    """The FEA exam's setups on the skin panel, each with what POST /v1/part-readings answered for it, skills and all (ADR-0186
    amendment 3; tests/fixtures/part-page/exam-*.json, written by scripts/make-fea-exam-fixtures.py); `exam-panel-sound` is the panel
    as its page holds it, so a reading of the page's own setup is the real reader's too."""
    return {path.stem: json.loads(path.read_text(encoding="utf-8")) for path in sorted(PART_PAGE.glob("exam-*.json"))}


def setup_of(question: dict) -> dict | None:
    """The setup a bank's question on a part is asked with: an exam's (`exam-...`), or the one the page holds on its part."""
    name = question.get("setup")
    if not name:
        return None
    if name.startswith("exam-"):
        return exams()[name]["setup"]
    return parts()[question["part"]]["probed" if name.endswith("-probed") else "solid_setup" if name.endswith("-solid") else
                                      "modes_setup" if name.endswith("-modes") else "buckling_setup" if name.endswith("-buckling") else
                                      "setup"]


def part_of(body: dict) -> tuple[str, dict] | None:
    """The part a request is about, by the file or the map it sends."""
    if "file_base64" in body:
        sent = base64.b64decode(body["file_base64"])
        found = next((name for name, file in STEP_FILES.items() if file == sent), None)
        if found is None or ("part_map" in body and body["part_map"] != parts()[found]["read"]["map"]):
            return None
        return found, parts()[found]
    return next(((name, part) for name, part in parts().items() if part["read"]["map"] == body.get("part_map")), None)


@cache
def example_wing() -> str:
    """Anisotropy's example wing file, as the wing tools send it for `example`."""
    return (REPO / "engine" / "examples" / "example-wing.toml").read_text(encoding="utf-8")


class FakeApi:
    """Answers the routes the tools call, and keeps what was asked. `blocked` makes the solve answer a check that does not pass."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, dict | None, dict]] = []
        self.blocked = False
        self.all_tests = False
        self.sections = SECTIONS
        self.refuse: tuple[int, object] | None = None
        self.no_solver = False  # the repair's slice cannot be solved
        self.jobs: dict[str, list[dict]] = {}  # a part's run by its id: the polls left, the last one kept
        self.search_polls = 0  # how many times a coupon's or a plate's search answers running before it is done

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content) if request.content else None
        self.calls.append((request.method, request.url.path, body, dict(request.headers)))
        if self.refuse is not None:
            return httpx.Response(self.refuse[0], json={"detail": self.refuse[1]})
        path = request.url.path
        if path == "/v1/materials":
            return httpx.Response(200, json=[
                {"material_id": "im7-8552", "name": "IM7 / 8552", "dataset_id": "ncamp-im7-8552-2019-rtd-normalized-v1", "dataset": "NCAMP 2019", "primary": True,
                 "rights": "open-publisher", "elastic_inputs": True},
                {"material_id": "as4-3501", "name": "AS4 / 3501-6", "dataset_id": "maddocks-1995-table-6-2", "dataset": "NASA CR-199802 1995", "primary": False,
                 "rights": "open-publisher", "elastic_inputs": False}])
        if path == "/v1/materials/im7-8552":
            dataset = request.url.params.get("dataset")  # the API's own answer for the primary dataset (api/tests/test_library_api.py keeps it so)
            return httpx.Response(200, json={**fixture("material-im7-8552.json", FIXTURES), **({"dataset_asked": dataset} if dataset else {})})
        if path == "/v1/laminates/solve":  # the API's own answer for the same laminate (scripts/make-laminate-exam-fixtures.py, ADR-0210)
            found = next((kept["answer"] for kept in laminate_answers() if kept["request"] == body), None)
            return httpx.Response(200, json=found) if found is not None else httpx.Response(
                422, json={"detail": "no laminate of the stand-in's: write it with scripts/make-laminate-exam-fixtures.py"})
        if path.startswith("/v1/materials/"):
            return httpx.Response(404, json={"detail": f"unknown library material {path.rsplit('/', 1)[1]!r}"})
        if path == "/v1/coupon-tests":
            return httpx.Response(200, json={"all": self.all_tests})
        if path == "/v1/coupon-jobs/check":
            return httpx.Response(200, json={"run_id": None, "state": "ready", "designation": "IM7-UNT-L1", "checklist": fixture("checklist.json"),
                                             "preview": fixture("preview.json")})
        if path == "/v1/coupon-jobs/live":
            if self.blocked:
                checklist = fixture("checklist.json")
                checklist["state"] = "blocked"
                checklist["items"][2].update(state="missing", message="Length (mm): required", rows=["Length (mm)"])
                return httpx.Response(200, json={"run_id": None, "state": "blocked", "designation": None, "solver": "kernel", "warm": True, "seconds": 0.1,
                                                 "timings": {}, "checklist": checklist, "preview": None, "fields": None, "explanation": None})
            return httpx.Response(200, json={"run_id": None, "state": "ready", "designation": "IM7-UNT-L1", "solver": "kernel", "warm": True, "seconds": 0.7,
                                             "timings": {}, "checklist": fixture("checklist.json"), "preview": fixture("preview.json"),
                                             "fields": fixture("fields.json"), "explanation": fixture("explanation.json")})
        if path in ("/v1/workspace/setup", "/v1/workspace/setup-changes"):  # the API's own answers for one plate (ADR-0143)
            held = fixture("plate-setup.json", FIXTURES)
            if body["content"] != held["setup"]:
                return httpx.Response(422, json={"detail": "not in this stand-in"})
            if path == "/v1/workspace/setup":
                return httpx.Response(200, json=held["read"])
            for asked, answer in ((held["changes"], held["preview"]), (held["refused_changes"], held["refused"])):
                if body["changes"] == asked:
                    return httpx.Response(200, json=answer)
            return httpx.Response(422, json={"detail": "not in this stand-in"})
        if path in ("/v1/workspace/shape", "/v1/workspace/shape-changes"):  # the API's own answers for one coupon's shape (ADR-0148)
            held = fixture("shape-setup.json", FIXTURES)
            if path == "/v1/workspace/shape" and body["content"] == held["bending"]["setup"]:  # a three-point bending strip, read only
                return httpx.Response(200, json=held["bending"]["read"])
            if body["content"] != held["setup"]:
                return httpx.Response(422, json={"detail": "not in this stand-in"})
            if path == "/v1/workspace/shape":
                return httpx.Response(200, json=held["read"])
            sent = plain_changes(body["changes"], "preview_shape_change")  # "200" and "200 mm" are the API's 200 (same_request.py)
            for asked, answer in ((held["changes"], held["preview"]), (held["failing_changes"], held["failing"]),
                                  (held["refused_changes"], held["refused"])):
                if sent == plain_changes(asked, "preview_shape_change"):
                    return httpx.Response(200, json=answer)
            return httpx.Response(422, json={"detail": "not in this stand-in"})
        if path == "/v1/designs/find":  # the library's find (ADR-0214): the API's own answers to the bank's questions, written by
            # api/tests/test_design_find.py from the real find; a part's map is the stand-in's own map of the part asked
            found = held_for_words(design_answers(), body, lambda a: (a["part"] is None) == (body.get("part_map") is None)
                                   and (a["part"] is None or body["part_map"] == parts()[a["part"]]["read"]["map"]))
            if found is None:
                return httpx.Response(422, json={"detail": "not in this stand-in"})
            return httpx.Response(200, json={"run_id": None, "designs": found["designs"]})
        if path == "/v1/past-jobs/find":  # the find of past jobs (ADR-0222 amendment 3): the API's own answers to the bank's questions
            # over made-up closed jobs, written by api/tests/test_past_jobs.py from the real find; a part's map is the stand-in's own
            found = held_for_words(past_job_answers(), body, lambda a: (a["part"] is None) == (body.get("part_map") is None)
                                   and (a["part"] is None or body["part_map"] == parts()[a["part"]]["read"]["map"]))
            if found is None:
                return httpx.Response(422, json={"detail": "not in this stand-in"})
            return httpx.Response(200, json={"run_id": None, "jobs": found["jobs"]})
        if path.startswith("/v1/part-"):
            return self.part(request.method, path, body)
        if path == "/v1/workspace/theory-sections" and body.get("about") == "part":
            # a part's question (ADR-0177): the API's own search of the part's pages where its theory has them (slice 7a), else the sections held
            if hasattr(theory(), "part_sections"):
                return httpx.Response(200, json={"run_id": None, "sections": sections_of(body["question"], body.get("limit", 3), theory().part_sections())})
            return httpx.Response(200, json={"run_id": None, "sections": self.sections})
        if path == "/v1/workspace/theory-sections":
            if body.get("about") == "wing":  # the wing's questions: the API's own search of the wing's pages
                return httpx.Response(200, json={"run_id": None, "sections": wing_sections(body["question"], body.get("limit", 2))})
            if body.get("about") == "repair":  # the repair's questions: the API's own search of the repair's pages
                return httpx.Response(200, json={"run_id": None, "sections": repair_sections(body["question"], body.get("limit", 2)) + shown(theory().find_worked_repairs(body["question"]))})
            if body.get("about") == "all":  # the one shelf (ADR-0211), and the published repairs after it (ADR-0242)
                return httpx.Response(200, json={"run_id": None, "sections": shown(theory().find_on_shelf(body["question"], limit=body.get("limit", 3)))})
            return httpx.Response(200, json={"run_id": None, "sections": self.sections})
        if path == "/v1/repairs/analyze":  # a case of the Repair agent's exam by its file (ADR-0208), else the example's answer by its kind
            case = exam_case(body["toml"])
            if case is not None:
                return httpx.Response(200, json=fixture(f"{case}-answer.json", REPAIR / "exam"))
            return httpx.Response(200, json=fixture("external-answer.json" if 'kind = "external"' in body["toml"] else "example-answer.json", REPAIR))
        if path in ("/v1/repairs/search", "/v1/wings/search"):  # a case of the Optimization agent's exam by its file (ADR-0209)
            case = search_case(body["toml"])
            if case is None or case.startswith("wing") != (path == "/v1/wings/search"):
                return httpx.Response(422, json={"detail": "not in this stand-in"})
            return httpx.Response(200, json=fixture(f"{case}-search.json", OPTIMIZATION))
        if path == "/v1/repairs/solve":
            if self.no_solver:
                return httpx.Response(503, json={"detail": "The slice cannot be solved right now. Try again in a minute."})
            return httpx.Response(200, json=fixture("example-solve.json", REPAIR))
        if path == "/v1/repairs/bond":  # the example's bond followed until it lets go, whatever repair file is sent
            return httpx.Response(200, json=fixture("example-bond.json", REPAIR))
        if path == "/v1/repairs/plies":  # a ply run started: queued at once, as the API answers it
            done = fixture("example-plies.json", REPAIR)
            return httpx.Response(202, json={**done, "state": "queued", "stage": None, "stages_done": [], "finished_at": None, "run_id": None,
                                             "headline": None, "report": None, "finer": body.get("finer", 0)})
        if path == "/v1/repairs/plies/" + fixture("example-plies.json", REPAIR)["job_id"]:  # the same run, once done
            return httpx.Response(200, json=fixture("example-plies.json", REPAIR))
        if path == "/v1/repairs/changes":  # the changes the fixtures hold, of the flush example and of the one bonded on top
            change, kind = plain_change(body["change"], "preview_repair_change"), repair_kind(body)
            for held in fixture("repair-shape.json", FIXTURES)["changes"]:  # the API's own answers, the bank's questions' (ADR-0151)
                if held["repair"] == kind and plain_change(held["change"], "preview_repair_change") == change:
                    return httpx.Response(held["status"], json=held["answer"])
            if kind != "example":
                return httpx.Response(422, json={"detail": "not in this stand-in"})
            if change == {"action": "add_steps", "count": 1}:
                return httpx.Response(200, json=fixture("example-step-change.json", REPAIR))
            if change == {"action": "set", "quantity": "step_length", "value": 0.5, "unit": "in"}:
                return httpx.Response(200, json=fixture("example-change.json", REPAIR))
            if change == {"action": "set_steps", "count": 9}:
                return httpx.Response(422, json={"detail": "9 steps of 1 plies remove 9 plies, and the laminate has 8"})
            return httpx.Response(422, json={"detail": "not in this stand-in"})
        if path == "/v1/repairs/sweeps":  # the one sweep the fixture holds, with the check of its pick's solved slice
            if body["sweep"] == REPAIR_SWEEP:
                return httpx.Response(200, json={**fixture("example-sweep.json", REPAIR), "check": fixture("example-sweep-check.json", REPAIR)})
            return httpx.Response(422, json={"detail": "not in this stand-in"})
        if path in ("/v1/repairs/shape-map", "/v1/repairs/shape-changes"):  # the API's own answers for the examples' shapes (ADR-0151)
            held = fixture("repair-shape.json", FIXTURES)
            kind = repair_kind(body)
            if path == "/v1/repairs/shape-map":
                return httpx.Response(200, json=held["read"][kind])
            sent = plain_changes(body["changes"], "preview_repair_shape_change")
            for preview in held["previews"]:
                if preview["repair"] == kind and plain_changes(preview["changes"], "preview_repair_shape_change") == sent:
                    return httpx.Response(200, json=preview["answer"])
            return httpx.Response(422, json={"detail": "not in this stand-in"})
        if path == "/v1/wings/analyze":  # the example wing's answer, whatever wing file is sent
            # with the Layup agent's situations and skills the API adds (ADR-0210 amendment 1; scripts/make-laminate-exam-fixtures.py)
            return httpx.Response(200, json={**fixture("example-answer.json", WING), **fixture("wing-skills.json", REPO / "tests" / "fixtures" / "laminate-exam")})
        if path == "/v1/wings/changes":  # two 0° plies on the skin, root to 40 %; caps the example does not have are refused as the engine refuses them
            change = body["change"]
            if change["part"] == "spar_caps" and "[spar_caps]" not in body["toml"]:
                return httpx.Response(422, json={"detail": "The wing has no spar caps: add them on the Layup step first."})
            if change == {"action": "add_plies", "part": "skin", "angle": 0, "count": 2, "start": 0, "end": 0.4, "placement": "beside"}:
                return httpx.Response(200, json=fixture("skin-preview.json", WING))
            return httpx.Response(422, json={"detail": "not in this stand-in"})
        if path in ("/v1/wings/shape-map", "/v1/wings/shape-changes"):  # the API's own answers for the example wing's shape (ADR-0150)
            held = fixture("wing-shape.json", FIXTURES)
            if path == "/v1/wings/shape-map":
                return httpx.Response(200, json=held["read"]) if body == {"toml": example_wing()} else httpx.Response(422, json={"detail": "not in this stand-in"})
            named = {preview["name"]: preview for preview in held["previews"]}
            sent = {**body, "changes": plain_changes(body.get("changes"), "preview_wing_shape_change")}
            for preview in held["previews"]:  # a preview of the example, or of the wing after another preview
                wing = {"toml": example_wing()} if preview["wing"] == "example" else {"wing": named[preview["wing"]]["answer"]["wing"]}
                if sent == {**wing, "changes": plain_changes(preview["changes"], "preview_wing_shape_change")}:
                    return httpx.Response(200, json=preview["answer"])
            return httpx.Response(422, json={"detail": "not in this stand-in"})
        if path == "/v1/workspace/suggestion":  # the API's own answers for a coupon under a force, one under its set travel, a held plate (ADR-0152)
            held = fixture("answers.json", SUGGESTION)
            for name in ("forced", "travel", "plate", "example"):
                if body["content"] == held[name]["content"]:
                    return httpx.Response(200, json=held[name]["answer"])
            # any other setup, as a client's model states it in the real-model run: the answer of its kind, as the wing's is the example's
            form = body["content"].get("form") or {}
            kind = "plate" if form.get("test") == "plate" else "forced" if form.get("control") == "force" else "example"
            return httpx.Response(200, json=held[kind]["answer"])
        if path == "/v1/workspace/searches" or path.startswith("/v1/workspace/searches/"):
            return self.setup_search(path, body)
        return httpx.Response(404, json={"detail": "Not Found"})

    def setup_search(self, path: str, body: dict | None) -> httpx.Response:
        """A coupon's or a plate's search (ADR-0209 amendment 2): a case of the Optimization agent's exam by its setup, else the case of its
        kind (a plate, a coupon under a force, one under a set travel), as the suggestion's stand-in answers; running `search_polls` times."""
        if body is not None:
            content = body["content"]
            case = next((name for name in SETUP_SEARCH_CASES if fixture(f"{name}-setup-search.json", OPTIMIZATION)["content"] == content), None)
            if case is None:
                form = content.get("form") or {}
                case = "plate-held" if form.get("test") == "plate" else "coupon-forced" if form.get("control") == "force" else "coupon-travel"
        else:
            case = path.rsplit("/", 1)[1].removeprefix("exam-")
            if case not in SETUP_SEARCH_CASES:
                return httpx.Response(404, json={"detail": "No search of yours by that id is held here any more. Start it again."})
        job = {**fixture(f"{case}-setup-search.json", OPTIMIZATION)["job"], "search": f"exam-{case}"}
        if self.search_polls > 0:
            self.search_polls -= 1
            job = {**job, "state": "running", "answer": None, "worked": 4, "rounds": 1}
        return httpx.Response(202 if body is not None else 200, json=job)

    def part(self, method: str, path: str, body: dict | None) -> httpx.Response:
        """The part routes (ADR-0167 to ADR-0176), answered as the API answered them for the public panel and wing."""
        not_held = httpx.Response(422, json={"detail": "not in this stand-in"})
        if method == "GET":
            kind, _, job_id = path.removeprefix("/v1/part-").partition("/")
            polls = self.jobs.get(f"{kind}:{job_id}")
            if polls is None:
                return httpx.Response(404, json={"detail": parts()["skin-panel-surface"]["recorded"]["no_such_job"]["detail"]})
            return httpx.Response(200, json=polls.pop(0) if len(polls) > 1 else polls[0])
        if path == "/v1/part-maps":
            found = part_of(body)
            return httpx.Response(200, json=found[1]["read"] if found else parts()["skin-panel-surface"]["recorded"]["read_not_step"])
        found = part_of(body)
        if found is None:
            return not_held
        name, part = found
        if path == "/v1/part-readings":  # the reading's own numbers are fea/tests/test_part_reading.py's: here, that it is passed on
            exam = next((e for e in exams().values() if e["setup"] == body["setup"] and e["read"]["map"] == body["part_map"]), None)
            if exam is not None and set(body) == {"part_map", "setup"}:  # an exam's trap, as the API read it
                return httpx.Response(200, json=exam["reading"])
            return not_held  # a setup no fixture read (the panel as its page holds it is exam-panel-sound)
        if path == "/v1/part-setups":
            if body["setup"] == part["setup"]:
                return httpx.Response(200, json=part["check"])
            if name == "skin-panel-surface" and body["setup"] == {**part["setup"], "loads": []}:
                return httpx.Response(200, json=part["recorded"]["check_bare"])
            return not_held
        if name == "skin-panel-surface" and body["setup"] == {**part["setup"], "loads": []}:
            return httpx.Response(422, json=part["recorded"]["solve_bare"])
        probed = path == "/v1/part-solves" and "probed" in part and body["setup"] == part["probed"]
        solid = path == "/v1/part-solves" and "solid_setup" in part and body["setup"] == part["solid_setup"]
        modes = path == "/v1/part-solves" and "modes_setup" in part and body["setup"] == part["modes_setup"]
        buckles = path == "/v1/part-solves" and "buckling_setup" in part and body["setup"] == part["buckling_setup"]
        if body["setup"] != part["setup"] and not probed and not solid and not modes and not buckles:
            return not_held
        runs = {"/v1/part-solves": ("solves", "solve", None), "/v1/part-designs": ("designs", "design", "design"),
                "/v1/part-repairs": ("repairs", "repair", "repair")}
        kind, held, asked = runs[path]
        if path == "/v1/part-solves" and body.get("mesh_study") is True:  # a mesh study is a solve asked for its study (ADR-0189)
            held = "study"
        elif probed:  # the panel solved with a probe at its middle (ADR-0198)
            held = "probe"
        elif solid:  # the panel solved as solid layers (ADR-0201)
            held = "solid"
        elif modes:  # the panel's natural frequencies (ADR-0202)
            held = "modes"
        elif buckles:  # the panel pressed at its free end, its buckling factors (ADR-0202 amendment 1)
            held = "buckling"
        if asked is not None and stated(body.get(asked)) != stated(part.get(f"{held}_asked")):
            if name == "skin-panel-surface" and asked == "design" and stated(body["design"]) == stated({**PANEL_DESIGN, "most_plies": 99}):
                return httpx.Response(422, json=part["recorded"]["design_refused"])
            return not_held
        if held not in part:
            return not_held
        polls = [dict(poll) for poll in part[held]]
        self.jobs[f"{kind}:{polls[0]['job_id']}"] = polls[1:] or polls
        return httpx.Response(202, json=polls[0])


def stated(asked: dict | None) -> dict | None:
    """A design or a repair as the fea package's readers take it: a key given as null is a key not stated."""
    return {key: value for key, value in asked.items() if value is not None} if isinstance(asked, dict) else asked


def sections_of(question: str, limit: int, among: list) -> list[dict]:
    return shown(theory().find(question, among=among, limit=limit))


def shown(found: list) -> list[dict]:
    return [{"id": s.id, "document": s.document, "title": s.title, "text": s.shown} for s, _ in found]


@pytest.fixture
def fake() -> FakeApi:
    return FakeApi()


@pytest.fixture
def call(fake):
    """Call a tool as an MCP client does, in process: the tool's answer read back from its text, or the refusal's words."""
    server = build(Api("http://127.0.0.1:8000", transport=httpx.MockTransport(fake)))

    def run(*steps: tuple[str, dict]) -> list:
        async def session() -> list:
            answers = []
            async with Client(server) as client:
                for name, arguments in steps:
                    result = await client.call_tool(name, arguments)
                    text = result.content[0].text if result.content else ""
                    answers.append(Refused(text) if result.is_error else json.loads(text))
            return answers
        return asyncio.run(session())

    return run


class Refused(str):
    """A tool's refusal, as the client's model reads it."""
