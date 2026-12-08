"""Agents as files (ADR-0185): today's planners read their instructions and their tools from api/specialists/planners/<name>/specialist.md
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
WORK_AGENTS = ("cad", "composite", "fea", "layup", "optimization", "repair")
READ_ONLY = ("composite", "optimization")  # the plan: they start read-only, part of no planner yet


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
    monkeypatch.setattr(specialists, "PLANNERS", copy / "planners")
    for cached in (specialists.load, specialists.agent, specialists.rule):
        cached.cache_clear()
    yield copy
    for cached in (specialists.load, specialists.agent, specialists.rule):
        cached.cache_clear()


def rewrite(folder: Path, name: str, old: str, new: str) -> None:
    """Replace words in a file of the copy: an agent by its name, a planner as planners/<name>."""
    path = folder / name / specialists.FILE
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def test_a_file_may_narrow_its_tools_and_never_add_one(folder):
    rewrite(folder, "planners/wing", "tools: [add_plies, remove_plies, analyze, check, answer]", "tools: [add_plies, analyze, answer]")
    assert specialists.load("wing").tools_offered() == ("add_plies", "analyze", "answer")
    specialists.load.cache_clear()
    rewrite(folder, "planners/wing", "tools: [add_plies, analyze, answer]", "tools: [add_plies, analyze, answer, solve_coupon]")
    with pytest.raises(SpecialistFileError, match="solve_coupon, which the one tool list does not offer through wing_planner on wing"):
        specialists.load("wing").tools_offered()
    specialists.load.cache_clear()
    rewrite(folder, "planners/wing", "solve_coupon", "describe")  # the repair planner's tool, not the wing's door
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
    rewrite(folder, "planners/wing", old, new)
    with pytest.raises(SpecialistFileError, match=reason):
        specialists.load("wing").tools_offered()


def test_lines_and_paragraphs_are_one_line_to_the_model_and_the_version_follows_every_file(folder):
    before = specialists.load("wing")
    rewrite(folder, "planners/wing", "You read an engineer's sentence", "You read an\nengineer's sentence")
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


# Which agent owns each tool a planner shows; None is the planner's own until it is regrouped (Composite, read-only at the start).
OWNERS = {
    "coupon-plate": {"hold": "fea", "move": "fea", "force": "fea", "pressure": "fea", "free": "fea", "unload": "fea", "row": None,
                     "layup": "layup", "run": "fea", "answer": "fea"},
    "first-draft": {"set": "cad", "scale": "cad", "add": "cad", "feature": "cad", "add_rib": "cad", "remove_rib": "cad",
                    "move_rib": "cad", "add_steps": "repair", "remove_steps": "repair", "set_steps": "repair", "regroup": "repair",
                    "regroup_steps": "repair"},
    "part": {"material": None, "layup": "layup", "hold": "fea", "force": "fea", "point_force": "fea", "pressure": "fea",
             "criterion": "fea", "free": "fea", "unload": "fea", "probe": "fea", "solve": "fea", "design": "layup", "repair": "repair",
             "answer": "fea"},
    "repair": {name: "repair" for name in ("describe", "set", "add_steps", "remove_steps", "set_steps", "regroup", "regroup_steps",
                                           "sweep", "use_pick", "solve", "bond", "answer")},
    "wing": {"add_plies": "layup", "remove_plies": "layup", "analyze": "fea", "check": "fea", "answer": "fea"},
}
# Where each agent's words are: the planners whose instructions hold sentences that are that agent's work alone.
WORDS_ON = {"cad": ["first-draft"], "composite": [], "fea": ["part"], "layup": ["coupon-plate", "part", "wing"], "optimization": [],
            "repair": ["part", "repair"]}


def test_the_planners_are_made_of_agents_by_work_and_each_tool_has_at_most_one_owner():
    assert specialists.agent_names() == WORK_AGENTS
    assert {p.name: p.owners() for p in specialists.every()} == OWNERS
    assert {name: sorted(specialists.agent(name).words) for name in WORK_AGENTS} == WORDS_ON
    owned: dict[str, str] = {}
    for name in WORK_AGENTS:
        for tool in specialists.agent(name).tools:
            assert tool not in owned, f"{tool} is {owned[tool]}'s and {name}'s"
            owned[tool] = name
    for frame in specialists.every():
        for name in frame.agents:
            assert name in frame.owners().values(), f"{name} brings {frame.name} no tool"
    shown = {t.id for frame in specialists.every() for k in frame.kinds for t in tool_list.offered(frame.door, k)}  # type: ignore[arg-type]
    carrying = {tool for name in WORK_AGENTS if name not in READ_ONLY for tool in specialists.agent(name).tools}
    # an agent that carries changes owns only tools a planner shows today, and tools that only read: its sight (ADR-0186), which the
    # MCP server shows and the orchestrator's stages will (slice 3)
    unshown = carrying - shown
    assert all(tool_list.tool(t).kind == "reads" for t in unshown), f"{sorted(unshown)} change a project and no planner shows them"
    assert unshown == {"part.read_part_model"}


def test_composite_and_optimization_only_read_and_no_planner_is_made_of_them_yet():
    for name in READ_ONLY:
        spec = specialists.agent(name)
        spec.check_tools()
        assert {tool_list.tool(t).kind for t in spec.tools} == {"reads"}, f"{name} starts read-only"
        assert spec.words == {} and not any(name in frame.agents for frame in specialists.every())


def test_an_agents_words_are_placed_where_the_planner_names_it_and_its_version_follows_the_agent(folder):
    part = specialists.load("part")
    part_free_version = specialists.load("first-draft").version
    fea_version, layup_version = specialists.agent("fea").version, specialists.agent("layup").version
    assert "{{fea}}" not in part.own and specialists.agent("fea").words["part"] in part.own
    rewrite(folder, "fea", "Give a support's kind", "Give a support's\nkind")
    specialists.load.cache_clear()
    specialists.agent.cache_clear()
    again = specialists.load("part")
    assert again.instructions == part.instructions and again.version != part.version
    assert specialists.load("first-draft").version == part_free_version  # a planner FEA is not part of keeps its version
    assert specialists.agent("fea").version != fea_version and specialists.agent("layup").version == layup_version
    assert again.record() == {"planner": "part", "planner_version": again.version,
                              "agents": {"fea": specialists.agent("fea").version, "layup": layup_version,
                                         "repair": specialists.agent("repair").version}}


def test_every_planner_names_itself_its_version_and_each_agents_for_a_plans_record():
    """ADR-0185 amendment 4: what a plan's row keeps, `agent_plans.planner`, `planner_version` (12 characters) and `agents`."""
    for spec in specialists.every():
        made = spec.record()
        assert (made["planner"], made["planner_version"], list(made["agents"])) == (spec.name, spec.version, list(spec.agents))
        assert len(spec.version) == 12 and all(len(v) == 12 for v in made["agents"].values())
    assert {name: len(specialists.agent(name).version) for name in specialists.agent_names()} == {name: 12 for name in WORK_AGENTS}


@pytest.mark.parametrize("where, old, new, reason", [
    ("planners/part", "agents: [fea, layup, repair]", "agents: [layup, repair]", "places an agent it does not name"),
    ("planners/part", "{{fea}}\n", "", "has words for part that are placed nowhere"),
    ("planners/part", "{{fea}}\n", "{{fea}}\n{{fea}}\n", "placed twice"),
    ("planners/coupon-plate", "rules: [voice, decides]\n---\n", "rules: [voice, decides]\n---\n{{fea}}\n", "has no words for coupon-plate"),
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
    rewrite(folder, "planners/wing", "agents: [fea, layup]", "agents: [fea, layup, fea-twin]")
    with pytest.raises(SpecialistFileError, match="analyze is owned by fea and by fea-twin"):
        specialists.load("wing").tools_offered()
