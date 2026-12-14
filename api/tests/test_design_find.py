"""The design library's find (ADR-0214): the design a sentence names first leads, meaning orders the rest and finds one alone only when
very close; a part map is compared by its kind, its walls and holes counted and its sizes as numbers, and a design of another kind or
another count of walls is never offered for it; a customer's own design is found for its owner alone; the route answers what the find
answers and records the words, never a map's sizes. The MCP stand-in's answers (`tests/fixtures/design-library/find.json`) are the
find's own, written here with ANISOTROPY_WRITE_DESIGN_FIXTURES=1."""

import datetime as dt
import json
import os
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from anisotropy_api import design_find, design_library, meaning
from anisotropy_api.design_find import find_designs, named_at
from anisotropy_api.main import app
from anisotropy_api.records import DesignRow, DesignSizeRow, ProjectRow, Run
from anisotropy_api.settings import DATABASE_VARIABLE, RECORDING_VARIABLE

from closed_cases import closed_case
from conftest import TEST_URL, needs_test_database

REPO = Path(__file__).resolve().parents[2]
BANK = REPO / "tests" / "assistant-questions" / "design-library.json"
FIXTURE = REPO / "tests" / "fixtures" / "design-library" / "find.json"
PARTS = REPO / "tests" / "fixtures" / "part-agent"
NOW = dt.datetime(2026, 12, 10, 21, 0, tzinfo=dt.timezone.utc)
needs_meaning = pytest.mark.skipif(meaning.model() is None, reason="the meaning model's files are not here (CI fetches them)")


def ids(found: list[dict]) -> list[str]:
    return [item["design"] for item in found]


def channel_map(walls: list[list[float]], kind: str = "bent strip", holes: int = 0) -> dict:
    """A part map as our reader makes one, cut to what the find reads: its kind, each wall's two sizes and its holes."""
    return {"kind": {"is": kind}, "walls": [{"id": f"W{n + 1}", "size_mm": size, "holes": [{}] * (holes if n == 0 else 0)}
                                            for n, size in enumerate(walls)]}


# ------------------------------------------------------------------------------------------------------------- by the words


@pytest.mark.parametrize("words, called, at", [
    ("A C-channel 600 mm long", ["c-channel", "channel"], (1, "c-channel")),
    ("two U channels", ["u-channel", "channel"], (1, "u-channel")),  # a plural, and a hyphen read as a space
    ("ribs, three of them", ["rib"], (0, "rib")),
    ("a box spar or a boxes beam", ["box beam"], None),  # only the last word of a name may be plural
    ("a stringer 500 mm long", ["hat"], None),
    ("hat-section stringer", ["hat", "hat section"], (0, "hat section")),  # the longer name at the same place
])
def test_a_name_is_found_as_whole_words_and_the_earliest_counts(words, called, at):
    assert named_at(words, called) == at


def test_the_part_named_first_leads_though_another_is_named_after_it():
    found = find_designs("A flat rib for a NACA 2412 wing, chord 300 mm, with a hole for a 16 mm spar tube at 25 % chord")
    assert ids(found)[0] == "flat-wing-rib"
    assert found[0]["why"][0] == 'The words name it: "flat rib".'  # the longest name where the part is first named (ADR-0214 am. 6)
    assert any("after the part named first" in line for item in found[1:] for line in item["why"])


@needs_meaning
def test_words_that_name_no_design_find_none_and_meaning_alone_finds_only_what_is_very_close():
    assert find_designs("do you have a design for a drone motor arm?") == []
    assert find_designs("a cylindrical pressure vessel") == []
    assert ids(find_designs("an I-beam 2 m long")) == ["i-beam"]  # named since the I beam joined the library (ADR-0214 amendment 5)
    # every rib of the library is a wing rib by name (ADR-0214 amendment 6): meaning ranks the plain one first, and a rib's own
    # interface, said, ranks its own version first
    ribs = ids(find_designs("make me a wing rib"))
    assert ribs[0] == "flat-wing-rib" and sorted(ribs[1:]) == ["wing-rib-box-spar", "wing-rib-spar-caps"]
    assert ids(find_designs("is there a rib design for a wing built on a box spar?"))[0] == "wing-rib-box-spar"
    assert ids(find_designs("a wing rib with notches top and bottom for the spar cap strips"))[0] == "wing-rib-spar-caps"
    assert ids(find_designs("a box spar 800 long")) == ["box-spar", "tube-spar"], "a box spar is no rib"


def test_a_found_design_says_what_it_is_and_its_sizes_and_never_its_recipe():
    found, = find_designs("an L bracket", limit=1)
    assert found["design"] == "angle-bracket" and found["kind"] == "angle" and not found["yours"]
    assert found["words"].startswith("An angle bracket") and "recipe" not in found
    assert found["sizes"][0] == {"name": "base_w_mm", "role": "the base's width, along the back edge (x)", "value": 80, "unit": "mm"}
    assert 0 < found["score"] <= 1


@pytest.mark.parametrize("asked, says", [
    ({}, "find needs the engineer's words, a part map, or both"),
    ({"words": "a rib", "limit": 0}, "a find answers 1 to 8 designs"),
    ({"words": "a rib", "limit": True}, "a find answers 1 to 8 designs"),
    ({"part_map": {"kind": "plate"}}, "the part map is not one our reader made"),
    ({"words": "x" * 4001}, "the words are not text of at most 4000 characters"),
])
def test_a_find_is_refused_when_it_has_nothing_to_compare_or_asks_too_much(asked, says):
    with pytest.raises(ValueError, match=says):
        find_designs(**asked)


# ------------------------------------------------------------------------------------------------------------- by a part map


def test_a_part_map_finds_designs_of_its_kind_and_count_of_walls_alone_with_its_sizes_compared():
    found = find_designs(part_map=channel_map([[600, 80], [600, 25], [600, 25]]))
    assert ids(found) == ["c-channel", "z-stiffener"]  # both bent strips of three walls; the hat has five
    channel = found[0]
    assert channel["why"] == ["Our reader reads the part as a bent strip, as this design.",
                              "3 walls, as this design: the part's 600 x 80, 600 x 25, 600 x 25 mm, this design's 400 x 60, 400 x 30, 400 x "
                              "30 mm; its named sizes change them.", "No hole, as this design."]
    same = find_designs(part_map=channel_map([[400, 60], [400, 30], [400, 30]]))[0]
    assert same["design"] == "c-channel" and same["score"] == 1.0 and "its named sizes change them" not in same["why"][1]
    assert find_designs(part_map=channel_map([[500, 20]], kind="wing")) == []
    assert ids(find_designs(part_map=channel_map([[200, 80]], kind="plate", holes=3)))[0] == "lightened-plate"


def flat_wall(size: list[float], area: float, holes: list[float] = ()) -> dict:
    return {"id": "W1", "size_mm": size, "area_mm2": area, "shape": {"is": "flat"},
            "holes": [{"is": "round", "diameter_mm": d} for d in holes]}


def test_a_walls_outline_fill_is_its_shape_whatever_its_sizes_its_holes_filled_in():
    assert design_library.wall_fill(flat_wall([400, 200], 80_000)) == 1.0
    assert design_library.wall_fill(flat_wall([800, 400], 240_000)) == 0.75  # an L, at twice the L plate's sizes
    assert design_library.wall_fill(flat_wall([250, 150], 37_500 - 3 * 3.14159265 * 30 ** 2, [60, 60, 60])) == 1.0
    assert design_library.wall_fill({**flat_wall([75, 400], 30_000), "shape": {"is": "curved one way"}}) is None
    assert design_library.wall_fill({"id": "W1", "size_mm": [400, 200], "shape": {"is": "flat"}, "holes": []}) is None  # no area read
    assert design_library.wall_fill({**flat_wall([400, 200], 70_000), "holes": [{"is": "slot"}]}) is None  # a hole of no diameter


def test_a_part_whose_outline_is_another_shape_is_not_offered_the_design_whatever_its_sizes():
    plate = {"kind": {"is": "plate"}}
    rectangle = design_find.find_designs(part_map={**plate, "walls": [flat_wall([600, 300], 180_000)]})
    assert "l-shaped-plate" not in ids(rectangle) and "flat-wing-rib" not in ids(rectangle) and "lightened-plate" in ids(rectangle)
    l_shaped = design_find.find_designs(part_map={**plate, "walls": [flat_wall([600, 300], 135_000)]})
    assert ids(l_shaped)[0] == "l-shaped-plate" and "lightened-plate" not in ids(l_shaped)  # a rib's outline fills about as much
    unread = design_find.find_designs(part_map={**plate, "walls": [{"id": "W1", "size_mm": [600, 300], "holes": []}]})
    assert "l-shaped-plate" in ids(unread)  # a map that gives no area is compared by its sizes alone, as before


def test_words_and_a_map_together_are_the_mean_of_both_and_the_map_decides_the_kind():
    both = find_designs("a channel section", channel_map([[400, 60], [400, 30], [400, 30]]))
    assert ids(both)[0] == "c-channel" and both[0]["why"][0] == 'The words name it: "channel section".'
    assert find_designs("a wing rib", channel_map([[400, 60], [400, 30], [400, 30]]))[0]["design"] != "flat-wing-rib"


# ------------------------------------------------------------------------------------------------------------- the bank's answers


# a part read and compared, as the MCP server's own test asks it (mcp-server/tests/test_part_tools.py): no bank question is asked on a
# part, since the part page's questions are the part planner's, which does not show this tool (ADR-0214)
ON_A_PART = [{"words": "what is this part, is it like anything in the library?", "part": "skin-panel-surface"}]


def bank_answers() -> list[dict]:
    asked = [{"words": q["mcp"]["args"]["words"], "part": None} for q in json.loads(BANK.read_text(encoding="utf-8"))["questions"]]
    answers = []
    for ask in [*asked, *ON_A_PART]:
        part_map = json.loads((PARTS / f"{ask['part']}.json").read_text(encoding="utf-8")) if ask["part"] else None
        answers.append({**ask, "designs": find_designs(ask["words"], part_map)})
    return answers


@needs_meaning
def test_the_mcp_stand_ins_answers_are_what_the_find_answers_the_banks_questions():
    answers = bank_answers()
    if os.environ.get("ANISOTROPY_WRITE_DESIGN_FIXTURES") == "1":
        FIXTURE.parent.mkdir(parents=True, exist_ok=True)
        FIXTURE.write_text(json.dumps({"about": "The design library's find (ADR-0214) as the API answers the questions of "
                                                "tests/assistant-questions/design-library.json; written by api/tests/test_design_find.py with "
                                                "ANISOTROPY_WRITE_DESIGN_FIXTURES=1; read by the MCP server's stand-in API.",
                                       "answers": answers}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    assert json.loads(FIXTURE.read_text(encoding="utf-8"))["answers"] == answers


@needs_meaning
def test_the_name_a_bank_question_says_the_find_calls_its_design_by_is_the_finds():
    # the FEA start routes a statement by the name the find calls its closest design in it (ADR-0215 amendment 5), and its bank
    # questions say that name for the page's own tests (`named`): each is held to the find, so a change to the library shows there
    said = [(path.name, q) for path in sorted(BANK.parent.glob("*.json"))
            for q in json.loads(path.read_text(encoding="utf-8")).get("questions", []) if "named" in q]
    assert len(said) >= 4
    for bank, q in said:
        found = find_designs(q["ask"], None, limit=1)
        assert found and found[0]["named"] == q["named"], f"{bank}: {q['ask']!r} is named {found[0]['named'] if found else None!r}"


# ------------------------------------------------------------------------------------------------------------- the route


def test_the_route_answers_the_find_and_refuses_nothing_to_compare(monkeypatch):
    monkeypatch.setenv(RECORDING_VARIABLE, "off")
    with TestClient(app, headers={"X-Anisotropy-Actor": "studio"}) as client:
        found = client.post("/v1/designs/find", json={"words": "is there a starting design for an L bracket"})
        assert found.status_code == 200 and found.json()["run_id"] is None
        assert found.json()["designs"] == find_designs("is there a starting design for an L bracket")
        assert client.post("/v1/designs/find", json={}).status_code == 422
        assert client.post("/v1/designs/find", json={"part_map": {"kind": "plate"}}).status_code == 422
        assert client.post("/v1/designs/find", json={"words": "a rib", "limit": 9}).status_code == 422


@needs_test_database
def test_a_find_finds_the_owners_own_design_for_them_alone_and_records_no_map_sizes(empty_runs, monkeypatch):
    pid = uuid.uuid4()
    mine = str(uuid.uuid4())
    with Session(empty_runs) as session:
        session.add(ProjectRow(id=pid, kind="model", name="part", actor="studio", user_email=None, content={}, created_at=NOW, updated_at=NOW))
        session.flush()
        session.add(DesignRow(id=mine, name="My gusset", called=["gusset", "gusset plate"], kind="plate", words="a triangular gusset plate of mine",
                              source="customer-job", licence="the customer's own", actor="studio", project_id=pid, recipe=None, model=None,
                              reads_as={"kind": "plate", "walls": [[100, 70]], "holes": 1}, created_at=NOW, updated_at=NOW))
        session.add(closed_case(pid))  # found only while its job is closed (ADR-0222)
        session.commit()
    assert ids(find_designs("a gusset", engine=empty_runs, actor="studio"))[0] == mine
    assert mine not in ids(find_designs("a gusset", engine=empty_runs, actor="test"))
    monkeypatch.setenv(RECORDING_VARIABLE, "on")
    monkeypatch.setenv(DATABASE_VARIABLE, TEST_URL)
    with TestClient(app, headers={"X-Anisotropy-Actor": "studio"}) as client:
        part_map = channel_map([[100, 70]], kind="plate", holes=1)
        found = client.post("/v1/designs/find", json={"words": "a gusset plate", "part_map": part_map})
        assert found.status_code == 200 and found.json()["designs"][0]["design"] == mine and found.json()["designs"][0]["yours"]
    with Session(empty_runs) as session:
        run = session.scalars(select(Run).where(Run.endpoint == "/v1/designs/find")).one()
    assert run.inputs == {"words": "a gusset plate", "part_kind": "plate", "part_walls": 1, "limit": 3}
    assert run.response["designs"][0] == mine
    with Session(empty_runs) as session:
        session.query(DesignSizeRow).delete()
        session.query(DesignRow).filter(DesignRow.id == mine).delete()
        session.commit()


def test_the_find_scores_are_written_down_once():
    assert design_find.NAMED_FIRST + 0.5 <= 1 and design_find.SAME_WALLS + design_find.SAME_HOLES + design_find.SIZES == 1


def test_a_found_design_says_the_name_the_words_call_it_by_or_none():
    rib = find_designs("Create a UAV wing rib with a 450 mm chord")[0]
    assert rib["design"] == "flat-wing-rib" and rib["named"] == "wing rib"
    by_map = find_designs(part_map=channel_map([[200, 80]], kind="plate", holes=3))
    assert by_map and all(found["named"] is None for found in by_map)
