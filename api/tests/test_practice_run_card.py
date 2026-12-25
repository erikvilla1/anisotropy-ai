"""The practice run follows the plate's card at the start box (ADR-0212 amendment 11, ADR-0233): a layered plate stated with its sizes is
read into its card and confirmed, solved and answered, or opened without it, as an engineer would. The statement is made up."""

from __future__ import annotations

import base64
import importlib.util
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from statement_readings import FULL, ask, full, place

from anisotropy_api import statement_reader
from anisotropy_api.planner import Planned

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("practice_run_card", ROOT / "scripts" / "practice-run.py")
run = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run)

THICK = " are simply supported and free to move in the plane"
OPEN = FULL.replace(THICK, " are simply supported").replace("each 0.125 mm thick", "each 1.25 mm thick")  # whether the edges slide is open
NO_PLY = FULL.replace(", each 0.125 mm thick", "")


def opened() -> dict:
    """The made-up plate with its in-plane support not said, thick enough for it to matter, so the card asks."""
    raw = full()
    raw["supports"][0].update(normal="not_said", along="not_said")
    next(s for s in raw["sizes"] if s["what"] == "ply_thickness").update(value="1.25", quote="each 1.25 mm thick")
    return raw


class Page:
    """The start box, the plate stated as a part, its run and its card's answers, made up: what each was asked is kept."""

    def __init__(self, reads: bool = True, ran: dict | None = None):
        self.reads, self.runs, self.asks = reads, [], []
        self.ran = ran or {"state": "done", "message": "all values agree", "fields": {"labels": {"length": "in"}, "summary": {"fpf": {"max_stress": {}, "tsai_hill": {}}}}, "explanation": None}

    def named(self, words):
        return None

    def shown(self, ask):
        if ask["kind"] == "plate":
            return {"checks": [{"id": "equilibrium", "verdict": "pass", "line": "balanced"}, {"id": "mesh", "verdict": "warning", "line": "still moving"},
                               {"id": "place", "verdict": "warning", "line": "at a held edge"}]}
        if ask["kind"] == "plate answer":
            self.asks.append(dict(ask))
            if "at" not in ask and ask["read"]:
                return {"needs": "at", "with": ask["read"]}
            return {"answer": {"state": "done", "heading": f"Said of {ask['at']['quantity'] if 'at' in ask else 'the whole plate'}.", "more": [], "note": None}}
        return {"route": "draft", "page": "coupon", "readsAsPlate": self.reads, "namedDesign": False, "needsAPart": False, "way": "model"}

    def plate(self, values, part_map=None):
        return {"drawn": {"panel": "made up"}, "reasons": [], "left_out": [], "setup": None if part_map is None else {"supports": values["supports"]}}

    def draw(self, description):
        return {"state": "drawn", "map": {"walls": [{"id": "W1"}]}, "file_base64": base64.b64encode(b"step").decode()}

    def run_plate(self, values):
        self.runs.append(values)
        return self.ran

    def plate_at(self, values, place, quantity):
        return {"quantity": quantity, "answers": [{"place": "the middle of the model, (4, 3) in"}, {"place": "the edge of Hole"}], "refused": None}


def attempt_of(statement: str, page: Page, *readings, **problem):
    """An attempt whose reader gives these readings, in turn; `None` for a statement that is about no plate."""
    made = run.Attempt({"id": "made-up-plate", "ask": statement, "key": {"answers": ["displacement"], "setup": {"criterion": "tsai_hill"}}, **problem}, None, page, True, 0.3, {"startOnModel": True})
    left, made.read = list(readings), []

    def reader(words):
        made.read.append(words)
        raw = left.pop(0)
        return Planned("refused", reason=statement_reader.NOT_A_PLATE) if raw is None else \
            Planned("proposed", steps=statement_reader.check(raw, words, last=True).steps)

    made._read_statement = reader
    return made


def test_a_card_with_nothing_open_is_confirmed_run_and_its_questions_answered():
    page = Page()
    record = attempt_of(FULL, page, full()).run()
    assert record["card"]["confirmed"] and record["ended"] is None and record["error"] is None and record["questions"] == []
    assert len(page.runs) == 1 and record["requests"] == [], "no agent plans a confirmed plate"
    assert [a["question"] for a in record["answers"]] == ["What is the largest deflection?"] and record["answers"][0]["heading"] == "Said of the whole plate."
    assert record["built"]["setup"]["criterion"] == "tsai_hill", "the plate's run works every criterion, the key's among them"
    # the run's own checks, by the names the scorer reads: a mesh still moving is not settled, and a place at an edge is said, not failed
    assert {c["name"]: c["passed"] for c in record["job"]["result"]["checks"]} == {"equilibrium": True, "displacement": False, "where it is read": True}


def test_a_value_the_card_reads_at_a_place_is_read_from_the_plates_own_result():
    page, raw = Page(), full()
    raw["asks"][0].update(place="the centre", quote="the deflection at the centre")
    raw["places"] = [place("the centre", x="center", y="center")]
    statement = FULL.replace("Find the largest deflection", "Find the deflection at the centre")
    record = attempt_of(statement, page, raw).run()
    assert page.asks[0]["read"]["quantity"] == "U3" and page.asks[1]["at"]["quantity"] == "U3" and record["answers"][0]["heading"] == "Said of U3."
    assert [(p["wall"], p["at_mm"]) for p in record["built"]["setup"]["probes"]] == [("W1", [pytest.approx(101.6), pytest.approx(76.2), 0.0])], \
        "the point read counts as one the setup marks, in mm, and a place with no one point does not"


def test_a_plate_judged_by_tsai_wu_is_stated_as_a_part_with_its_interaction_term():
    ran = {"state": "done", "message": "all values agree", "fields": {"summary": {"fpf": {"max_stress": {}, "tsai_wu": {}}}}, "explanation": None}
    key = {"answers": ["displacement"], "setup": {"criterion": "tsai_wu", "f12_star": -0.4}}
    raw, words = full(), " Xt = 2000 MPa, Xc = 1200 MPa, Yt = 50 MPa, Yc = 200 MPa, S = 80 MPa. Find the first ply to fail by Tsai-Wu."
    raw["material"][0]["properties"] += [{"role": r, "value": v, "unit": "MPa", "also_value": "", "also_unit": ""}
                                         for r, v in (("Xt", "2000"), ("Xc", "1200"), ("Yt", "50"), ("Yc", "200"), ("S", "80"))]
    raw["asks"].append(ask("first_ply_failure", "Find the first ply to fail by Tsai-Wu", method="Tsai-Wu", criterion="tsai_wu"))
    built = attempt_of(FULL + words, Page(ran=ran), raw, key=key).run()["built"]
    assert built["setup"]["criterion"] == "tsai_wu" and built["setup"]["f12_star"] == -0.5, "the term the card took, not the key's"
    assert built["marks_points"] is False


def test_a_plate_whose_run_fails_ends_there_with_its_reason():
    record = attempt_of(FULL, Page(ran={"state": "failed", "message": "the mesh is too coarse", "fields": None, "explanation": None}), full()).run()
    assert record["job"]["state"] == "failed" and record["answers"] == [] and "the mesh is too coarse" in record["ended"]


def test_what_is_missing_is_said_with_the_problems_reply_and_counts_as_a_question_asked():
    short = full()
    short["sizes"] = short["sizes"][:2]
    attempt = attempt_of(NO_PLY, Page(), short, full(), replies=["each 0.125 mm thick"])
    record = attempt.run()
    assert attempt.read[1] == statement_reader.with_added(NO_PLY, ["each 0.125 mm thick"]), "read again with the words added, as on the site"
    assert record["card"]["confirmed"] and len(record["questions"]) == 1 and "How thick is one ply?" in record["questions"][0]


def test_an_open_choice_is_picked_as_the_problems_owner_would_and_the_pick_is_recorded(monkeypatch):
    page = Page()
    monkeypatch.setattr(run, "key_model", lambda problem, tools: {"slides": True})
    free = {}

    def faults(built, key, answers, exact=False):  # the key's edges slide: the setup holds nothing along them
        assert exact, "the pick is the one held as the key's solve holds it"
        held = sum(len(s["dofs"]) for s in built["setup"]["supports"] if s["region"].startswith("Edge-"))
        free[held] = built
        return [("supports", "held")] * held, None

    monkeypatch.setattr(run.bank, "build_faults", faults)
    record = attempt_of(OPEN, page, opened()).run()
    assert len(free) == 2, "each pick was tried"
    assert record["card"]["shown"][0]["picks"] == {"slides": "free"} and record["card"]["confirmed"]


def test_the_statement_is_opened_without_the_card_where_it_cannot_be_confirmed_or_does_not_answer_all_that_is_asked():
    buckles = full()
    buckles["asks"].append(ask("buckling_load", "the buckling load"))
    short = full()
    short["sizes"] = short["sizes"][:2]
    for statement, raw, why in ((f"{FULL} Give the buckling load.", buckles, "does not answer: the buckling load"), (NO_PLY, short, "no reply left"),
                                (FULL, None, "no card was shown")):
        attempt, page = attempt_of(statement, Page(), raw), Page()
        attempt.tools = page
        replies: list[str] = []
        assert attempt._front_door(statement, replies) == statement, "the whole statement goes the way it went before the card"
        assert not page.runs and attempt.record["card"]["confirmed"] is False and why in attempt.record["card"]["why"]
        assert attempt.record["questions"] == [], "what the card left open is not asked of whoever opens the statement without it"


def test_a_reading_whose_code_breaks_shows_no_card_and_the_statement_goes_on(monkeypatch):
    def breaks(raw, words):
        raise TypeError("no size to set up")

    monkeypatch.setattr(run, "card_ways", breaks)
    attempt = attempt_of(FULL, Page(), full())
    assert attempt._front_door(FULL, []) == FULL, "the site's box catches the error and goes on without its card"
    assert attempt.record["card"]["confirmed"] is False and "TypeError: no size to set up" in attempt.record["card"]["why"]


def test_a_reply_the_card_did_not_settle_is_still_there_for_the_agents():
    short = full()
    short["sizes"] = short["sizes"][:2]
    attempt, replies = attempt_of(NO_PLY, Page(), short, short), ["the usual ply"]
    assert attempt._front_door(NO_PLY, replies) == NO_PLY and replies == ["the usual ply"]


def test_a_statement_the_box_does_not_read_as_a_plate_shows_no_card():
    attempt = attempt_of(FULL, Page(reads=False))
    assert attempt._front_door(FULL, []) == FULL and "card" not in attempt.record


@pytest.mark.skipif(shutil.which("uv") is None, reason="uv is not on PATH")
def test_a_cards_plate_is_stated_as_a_part_with_its_corner_holds_left_to_the_parts_solve(tmp_path):
    (_, card, made), = run.card_ways(full(), FULL)
    values = made["values"]
    assert card["ready"] and any(s["region"] == "Corner-A" for s in values["supports"]), "the card holds the plate still at its corners"
    (tmp_path / "ask.json").write_text(json.dumps({"plate": values, "map": None}), encoding="utf-8")
    done = subprocess.run(["uv", "run", "--project", "fea", "--extra", "mesh", "python", "scripts/practice-plate.py", str(tmp_path / "ask.json")], cwd=ROOT,
                          env={**os.environ, "ANISOTROPY_ALL_TESTS": "on"}, capture_output=True, text=True, check=True)
    made = json.loads(done.stdout)
    assert made["reasons"] == [] and made["drawn"]["panel"] == {"length_mm": 200.0, "width_mm": 400.0} and made["drawn"]["holes"] == []
