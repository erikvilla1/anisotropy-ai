"""Agents as files (ADR-0185): today's planners read their instructions and their tools from api/specialists/<name>/specialist.md
through one harness (`specialists.py`), with no change in what a model is given; a file can narrow the one tool list, never add to
it; each planner's questions are chosen from the banks by its bank.json. Step 2b: agents by work (`fea` first) own tools of the list
and their words for each planner they are part of, and a planner is made of them with no word changed.

`tests/fixtures/specialists/words.json` holds the words and tools as they were before the move (plan/agents at 61bdeb0). A change of
what a model is given writes it again with ANISOTROPY_WRITE_SPECIALIST_FIXTURES=1, in the pull request that makes the change.
"""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import pytest

from anisotropy_api import assistant, draft, part_planner, planner, planner_kinds, specialists, tool_list
from anisotropy_api.specialists import SpecialistFileError

ROOT = Path(__file__).resolve().parents[2]
WORDS = ROOT / "tests" / "fixtures" / "specialists" / "words.json"
BANKS = ROOT / "tests" / "assistant-questions"
WRITE = "ANISOTROPY_WRITE_SPECIALIST_FIXTURES"
AGENTS = ("coupon-plate", "first-draft", "part", "repair", "wing")  # the planners
WORK_AGENTS = ("fea",)


def now() -> dict:
    """The words and tools as the planners give them now, in the fixture's shape."""
    moved = {"PLAN_SYSTEM", "WING_PLAN_SYSTEM", "REPAIR_PLAN_SYSTEM", "PART_PLAN_SYSTEM", "DRAFT_SYSTEM"}
    return {
        "instructions": {"coupon-plate": assistant.PLAN_SYSTEM, "wing": planner_kinds.WING.instructions,
                         "repair": planner_kinds.REPAIR.instructions, "part": part_planner.SPECIALIST.instructions,
                         "first-draft": draft.SPECIALIST.instructions},
        "tools": {"coupon-plate": list(planner.OFFERED), "coupon": planner.tool_names({"form": {"test": "unnotched tension"}}),
                  "wing": list(planner_kinds.WING_TOOLS), "repair": list(planner_kinds.REPAIR_TOOLS), "part": list(part_planner.TOOLS),
                  "first-draft": list(draft.TOOLS)},
        "assistant": {k: v for k, v in sorted(vars(assistant).items()) if k.isupper() and isinstance(v, str) and k not in moved},
    }


def test_the_planners_give_the_model_the_words_and_tools_they_gave_before_the_move():
    expected = json.loads(WORDS.read_text(encoding="utf-8"))
    current = now()
    if os.environ.get(WRITE) == "1":
        WORDS.write_text(json.dumps({"about": expected["about"], **current}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    for name, words in expected["instructions"].items():
        assert current["instructions"][name] == words, f"the {name} planner's instructions changed"
    assert current["tools"] == expected["tools"]
    assert current["assistant"] == expected["assistant"], "a writer's instructions or the shared voice changed"


def test_every_agent_is_a_folder_its_name_its_own_and_the_planner_reads_its_file():
    assert specialists.names() == AGENTS
    by_name = {s.name: s for s in specialists.every()}
    assert planner.SPECIALIST is by_name["coupon-plate"] and assistant.PLAN_SYSTEM == by_name["coupon-plate"].instructions
    assert planner_kinds.WING is by_name["wing"] and planner_kinds.REPAIR is by_name["repair"]
    assert part_planner.SPECIALIST is by_name["part"] and draft.SPECIALIST is by_name["first-draft"]
    doors = {s.door for s in by_name.values()}
    assert doors == set(tool_list.PLANNER_DOORS), "one agent for each planner's door of the one tool list"


def test_every_agent_is_asked_as_every_call_is_today():
    for spec in specialists.every():
        assert (spec.model, spec.effort) == ("site", assistant.EFFORT), spec.name
        assert spec.skills == () and spec.rules[-2:] == ("voice", "decides"), spec.name
        assert spec.instructions == " ".join([spec.own, *(specialists.rule(r) for r in spec.rules)])


def test_every_tool_an_agent_lists_is_offered_by_the_one_list_through_its_door():
    for spec in specialists.every():
        offered = {t.name for kind in spec.kinds for t in tool_list.offered(spec.door, kind)}  # type: ignore[arg-type]
        assert set(spec.tools) <= offered, spec.name
        assert spec.tools_offered() == spec.tools
    # the planners take nothing else: the server's own steps are not an agent's
    assert "check" not in planner.OFFERED and "qa" not in planner.OFFERED and "check" not in part_planner.TOOLS
    for template, actions in draft.ACTIONS.items():
        assert set(actions) <= set(draft.TOOLS), template


def test_a_coupon_is_offered_the_agents_tools_that_fit_a_coupon_and_a_plate_all_of_them():
    coupon = {"form": {"test": "unnotched tension"}}
    plate = {"form": {"test": "plate"}}
    assert planner.tool_names(coupon) == ["row", "layup", "run", "answer"]
    assert planner.tool_names(plate) == list(planner.SPECIALIST.tools)


@pytest.fixture
def folder(tmp_path, monkeypatch):
    """A copy of api/specialists the harness reads instead, its caches emptied before and after."""
    copy = tmp_path / "specialists"
    shutil.copytree(specialists.ROOT, copy)
    monkeypatch.setattr(specialists, "ROOT", copy)
    monkeypatch.setattr(specialists, "RULES", copy / "rules")
    for cached in (specialists.load, specialists.agent, specialists.rule):
        cached.cache_clear()
    yield copy
    for cached in (specialists.load, specialists.agent, specialists.rule):
        cached.cache_clear()


def rewrite(folder: Path, name: str, old: str, new: str) -> None:
    path = folder / name / specialists.FILE
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def test_a_file_may_narrow_its_tools_and_never_add_one(folder):
    rewrite(folder, "wing", "tools: [add_plies, remove_plies, analyze, check, answer]", "tools: [add_plies, analyze, answer]")
    assert specialists.load("wing").tools_offered() == ("add_plies", "analyze", "answer")
    specialists.load.cache_clear()
    rewrite(folder, "wing", "tools: [add_plies, analyze, answer]", "tools: [add_plies, analyze, answer, solve_coupon]")
    with pytest.raises(SpecialistFileError, match="solve_coupon, which the one tool list does not offer through wing_planner on wing"):
        specialists.load("wing").tools_offered()
    specialists.load.cache_clear()
    rewrite(folder, "wing", "solve_coupon", "describe")  # the repair planner's tool, not the wing's door
    with pytest.raises(SpecialistFileError, match="describe, which the one tool list does not offer"):
        specialists.load("wing").tools_offered()


@pytest.mark.parametrize("old, new, reason", [
    ("model: site", "model: claude-opus-5-5", "the deployment's model"),
    ("effort: low", "effort: high", "at effort low"),
    ("kinds: [wing]", "kinds: wing", "is a list"),
    ("skills: []", "skills: [ply-rules]", "skills/ply-rules.md is not there"),
    ("rules: [plan-steps, voice, decides]", "rules: [plan-steps, voice, tone]", "no shared rule 'tone'"),
    ("name: wing", "name: wings", "not its folder's"),
    ("shown_as: Wing\n", "", "lacks shown_as"),
    ("door: wing_planner\n", "door: wing_planner\nsecret: x\n", "secret is not a key"),
    ("tools: [add_plies,", "tools: [add_plies, add_plies,", "names one item twice"),
    ("You read an engineer's sentence", "You  read an engineer's sentence", "two spaces"),
])
def test_a_file_the_harness_cannot_read_as_written_is_refused_by_what_is_wrong(folder, old, new, reason):
    rewrite(folder, "wing", old, new)
    with pytest.raises(SpecialistFileError, match=reason):
        specialists.load("wing").tools_offered()


def test_lines_and_paragraphs_are_one_line_to_the_model_and_the_version_follows_every_file(folder):
    before = specialists.load("wing")
    rewrite(folder, "wing", "You read an engineer's sentence", "You read an\nengineer's sentence")
    specialists.load.cache_clear()
    wrapped = specialists.load("wing")
    assert wrapped.instructions == before.instructions and wrapped.version != before.version
    path = folder / "rules" / "voice.md"
    path.write_text(path.read_text(encoding="utf-8") + "\nNever use an emoji.\n", encoding="utf-8")
    specialists.load.cache_clear()
    specialists.rule.cache_clear()
    voiced = specialists.load("wing")
    assert voiced.instructions.endswith(f"Never use an emoji. {specialists.rule('decides')}") and voiced.version != wrapped.version


def _questions() -> dict[str, list[dict]]:
    return {path.name: json.loads(path.read_text(encoding="utf-8"))["questions"] for path in sorted(BANKS.glob("*.json"))}


def _chosen(selector: dict, question: dict) -> bool:
    return question.get("route") == selector["route"] and ("pages" not in selector or question.get("page") in selector["pages"])


def test_each_agents_bank_is_the_questions_its_planner_answers_and_each_such_question_is_one_agents():
    banks = _questions()
    claimed: dict[tuple[str, int], str] = {}
    for name in AGENTS:
        chosen = specialists.bank(name)
        assert chosen["agent"] == name and set(chosen) == {"agent", "about", "questions", "banks", "count"}
        found = {bank: [n for n, q in enumerate(qs) if _chosen(chosen["questions"], q)] for bank, qs in banks.items()}
        found = {bank: ns for bank, ns in found.items() if ns}
        assert sorted(found) == chosen["banks"], f"{name}'s questions are in {sorted(found)}"
        assert sum(map(len, found.values())) == chosen["count"], f"{name}'s bank.json counts {chosen['count']}"
        for bank, ns in found.items():
            for n in ns:
                assert (bank, n) not in claimed, f"{bank} question {n + 1} is {claimed[(bank, n)]}'s and {name}'s"
                claimed[(bank, n)] = name
    planned = {(bank, n) for bank, qs in banks.items() for n, q in enumerate(qs)
               if q.get("route") in ("plan", "wing-plan", "repair-plan", "draft")}
    assert planned == set(claimed), "every question a planner answers is one agent's"


def test_the_planners_are_made_of_agents_by_work_and_each_tool_has_at_most_one_owner():
    assert specialists.agent_names() == WORK_AGENTS
    owners = {p.name: p.owners() for p in specialists.every()}
    assert {name for name, who in owners["part"].items() if who == "fea"} == {
        "hold", "force", "point_force", "pressure", "criterion", "free", "unload", "probe", "solve", "answer"}
    assert [name for name, who in owners["part"].items() if who is None] == ["material", "layup", "design", "repair"]
    assert [name for name, who in owners["coupon-plate"].items() if who is None] == ["row", "layup"]
    assert [name for name, who in owners["wing"].items() if who is None] == ["add_plies", "remove_plies"]
    assert set(owners["repair"].values()) == {None} and set(owners["first-draft"].values()) == {None}
    fea = specialists.agent("fea")
    assert sorted(fea.words) == ["part"], "the FEA agent's words are its part planner's; on the others it brings tools only"
    for planner in specialists.every():
        for name in planner.agents:
            assert set(specialists.agent(name).tools) & {t.id for k in planner.kinds for t in tool_list.offered(planner.door, k)}, (
                f"{name} brings {planner.name} no tool")


def test_an_agents_words_are_placed_where_the_planner_names_it_and_its_version_follows_the_agent(folder):
    part = specialists.load("part")
    assert "{{fea}}" not in part.own and specialists.agent("fea").words["part"] in part.own
    path = folder / "fea" / specialists.FILE
    path.write_text(path.read_text(encoding="utf-8").replace("Give a support's kind", "Give a support's\nkind", 1), encoding="utf-8")
    specialists.load.cache_clear()
    specialists.agent.cache_clear()
    again = specialists.load("part")
    assert again.instructions == part.instructions and again.version != part.version
    

@pytest.mark.parametrize("where, old, new, reason", [
    ("part", "agents: [fea]", "agents: []", "places an agent it does not name"),
    ("part", "{{fea}}\n", "", "has words for part that are placed nowhere"),
    ("part", "{{fea}}\n", "{{fea}}\n{{fea}}\n", "placed twice"),
    ("coupon-plate", "rules: [voice, decides]\n---\n", "rules: [voice, decides]\n---\n{{fea}}\n", "has no words for coupon-plate"),
    ("fea", "tools: [coupon_plate.hold,", "tools: [coupon_plate.hold, coupon_plate.shout,", "coupon_plate.shout, which the one tool list does not hold"),
    ("fea", "## part\n", "", "its words come under a line ## <planner>"),
    ("fea", "skills: []", "skills: []\nrules: [voice]", "rules is not a key of this file"),
])
def test_a_planner_or_an_agent_composed_wrong_is_refused_by_what_is_wrong(folder, where, old, new, reason):
    rewrite(folder, where, old, new)
    specialists.agent.cache_clear()
    with pytest.raises(SpecialistFileError, match=reason):
        specialists.load("part").tools_offered()
        specialists.load("coupon-plate").tools_offered()


def test_two_agents_may_not_own_one_tool_of_a_planner(folder):
    copy = folder / "fea-twin"
    copy.mkdir()
    text = (folder / "fea" / specialists.FILE).read_text(encoding="utf-8").replace("name: fea", "name: fea-twin").split("## part")[0]
    (copy / specialists.FILE).write_text(text, encoding="utf-8")
    rewrite(folder, "wing", "agents: [fea]", "agents: [fea, fea-twin]")
    with pytest.raises(SpecialistFileError, match="analyze is owned by fea and by fea-twin"):
        specialists.load("wing").tools_offered()
