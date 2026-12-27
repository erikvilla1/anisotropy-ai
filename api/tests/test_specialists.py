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

from anisotropy_api import assistant, bolted_planner, draft, joint_planner, part_planner, part_start, planner, planner_kinds, plies_planner, scarf_planner, specialists, tool_list
from anisotropy_api.specialists import SpecialistFileError

ROOT = Path(__file__).resolve().parents[2]
WORDS = ROOT / "tests" / "fixtures" / "specialists" / "words.json"
BANKS = ROOT / "tests" / "assistant-questions"
WRITE = "ANISOTROPY_WRITE_SPECIALIST_FIXTURES"
AGENTS = ("bolted", "coupon-plate", "first-draft", "joint", "part", "part-start", "plies", "repair", "scarf", "wing")  # the planners
WORK_AGENTS = ("cad", "composite", "fea", "layup", "optimization", "reader", "repair", "report", "verification")
# The plan: they start read-only, part of no planner yet; the Report agent reads only, and is asked in a call of its own (ADR-0192).
# Composite left them when it took a part's material and criterion steps (ADR-0210 amendment 2).
READ_ONLY = ("optimization", "reader", "report", "verification")  # the Verification agent reads only too (ADR-0221)
NO_TOOL = ("reader",)  # it fills a form from a statement's words and code judges it: it owns no tool and changes nothing (ADR-0232)


def now() -> dict:
    """The words and tools as the planners give them now, in the fixture's shape."""
    moved = {"PLAN_SYSTEM", "WING_PLAN_SYSTEM", "REPAIR_PLAN_SYSTEM", "PART_PLAN_SYSTEM", "DRAFT_SYSTEM", "JOINT_PLAN_SYSTEM"}
    return {
        "instructions": {"coupon-plate": assistant.PLAN_SYSTEM, "wing": planner_kinds.WING.instructions,
                         "repair": planner_kinds.REPAIR.instructions, "part": part_planner.SPECIALIST.instructions,
                         "first-draft": draft.SPECIALIST.instructions, "joint": joint_planner.SPECIALIST.instructions, "bolted": bolted_planner.SPECIALIST.instructions, "scarf": scarf_planner.SPECIALIST.instructions, "plies": plies_planner.SPECIALIST.instructions,
                         "part-start": part_start.SPECIALIST.instructions},
        "tools": {"coupon-plate": list(planner.OFFERED), "coupon": planner.tool_names({"form": {"test": "unnotched tension"}}),
                  "wing": list(planner_kinds.WING_TOOLS), "repair": list(planner_kinds.REPAIR_TOOLS), "part": list(part_planner.TOOLS),
                  "first-draft": list(draft.TOOLS), "joint": list(joint_planner.JOINT_TOOLS), "bolted": list(bolted_planner.BOLTED_TOOLS), "scarf": list(scarf_planner.SCARF_TOOLS), "plies": list(plies_planner.PLIES_TOOLS), "part-start": list(part_start.TOOLS)},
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
    assert joint_planner.SPECIALIST is by_name["joint"]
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
    assert planner.tool_names(coupon) == ["setting", "size", "material", "stack", "layup", "run", "answer"]
    assert planner.tool_names(plate) == list(planner.SPECIALIST.tools)


@pytest.fixture
def folder(tmp_path, monkeypatch):
    """A copy of api/specialists the harness reads instead, its caches emptied before and after."""
    copy = tmp_path / "specialists"
    shutil.copytree(specialists.ROOT, copy)
    monkeypatch.setattr(specialists, "ROOT", copy)
    monkeypatch.setattr(specialists, "RULES", copy / "rules")
    monkeypatch.setattr(specialists, "PLANNERS", copy / "planners")
    for cached in (specialists.load, specialists.agent, specialists.rule, specialists.skill):
        cached.cache_clear()
    yield copy
    for cached in (specialists.load, specialists.agent, specialists.rule, specialists.skill):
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
               if q.get("route") in ("plan", "wing-plan", "repair-plan", "draft", "joint-plan", "bolted-plan", "scarf-plan", "plies-plan", "start")}
    assert planned == set(claimed), "every question a planner answers is one agent's"


# Which agent owns each tool a planner shows; None is the planner's own until it is regrouped (Composite, read-only at the start).
OWNERS = {
    "coupon-plate": {"hold": "fea", "move": "fea", "force": "fea", "pressure": "fea", "free": "fea", "unload": "fea", "setting": "fea", "size": "cad", "material": "composite", "stack": "layup",
                     "layup": "layup", "run": "fea", "answer": "fea"},
    "first-draft": {"set": "cad", "scale": "cad", "add": "cad", "feature": "cad", "add_rib": "cad", "remove_rib": "cad",
                    "move_rib": "cad", "add_steps": "repair", "remove_steps": "repair", "set_steps": "repair", "regroup": "repair",
                    "regroup_steps": "repair"},
    "part": {"material": "composite", "layup": "layup", "hold": "fea", "move": "fea", "force": "fea", "point_force": "fea", "moment": "fea", "pressure": "fea", "acceleration": "fea",
             "criterion": "composite", "free": "fea", "unload": "fea", "probe": "fea", "bond_walls": "fea", "solve": "fea", "study": "fea", "cases": "fea", "buckling": "fea", "progressive": "fea", "design": "layup",
             "repair": "repair", "damage": "repair",
             "answer": "fea", "coupon": "fea"},
    "repair": {name: "repair" for name in ("describe", "set", "add_steps", "remove_steps", "set_steps", "regroup", "regroup_steps", "hold", "gauge", "weave",
                                           "sweep", "use_pick", "solve", "bond", "plies", "answer")},
    "wing": {"add_plies": "layup", "remove_plies": "layup", "analyze": "fea", "check": "fea", "answer": "fea"},
    "joint": {"describe": "fea", "answer": "fea", "compare": "fea", "cases": "fea", "improve": "fea", "design": "fea", "derive": "fea", "check": "fea"},
    "bolted": {"describe": "fea", "answer": "fea", "compare": "fea", "improve": "fea", "design": "fea"},
    "scarf": {"describe": "fea", "answer": "fea", "compare": "fea"},
    "plies": {"describe": "fea", "answer": "fea", "compare": "fea"},
    "part-start": {"panel": "cad", "hole": "cad", "use_design": "cad", "change_size": "cad"},
}
# Where each agent's words are: the planners whose instructions hold sentences that are that agent's work alone.
WORDS_ON = {"cad": ["first-draft", "part-start"], "composite": ["part"], "fea": ["part"], "layup": ["coupon-plate", "part", "wing"], "optimization": ["study"],
            "reader": ["statement"], "repair": ["part", "repair"], "report": ["write"], "verification": ["target"]}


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
    assert unshown == {"part.read_part_model", "materials.list_materials", "materials.material_values", "materials.search_references", "design.find_designs",
                       "materials.laminate_response", "materials.solve_laminate", "materials.laminate_moments_for_curvature", "memory.find_past_jobs"}, (
        "the FEA agent's sight, its find of the engineer's own closed jobs (ADR-0222 amendment 3) and the Composite agent's reads, the one "
        "search among them (ADR-0211)")


def test_optimization_and_report_only_read_and_no_planner_is_made_of_them_yet():
    for name in READ_ONLY:
        spec = specialists.agent(name)
        spec.check_tools()
        assert {tool_list.tool(t).kind for t in spec.tools} == (set() if name in NO_TOOL else {"reads"}), f"{name} starts read-only"
        assert sorted(spec.words) == sorted(specialists.AGENT_CALLS.get(name, ())), f"{name} has words only for its own calls"
        assert not any(name in frame.agents for frame in specialists.every())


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
                              "agents": {"composite": specialists.agent("composite").version,
                                         "fea": specialists.agent("fea").version, "layup": layup_version,
                                         "repair": specialists.agent("repair").version}}


def test_every_planner_names_itself_its_version_and_each_agents_for_a_plans_record():
    """ADR-0185 amendment 4: what a plan's row keeps, `agent_plans.planner`, `planner_version` (12 characters) and `agents`."""
    for spec in specialists.every():
        made = spec.record()
        assert (made["planner"], made["planner_version"], list(made["agents"])) == (spec.name, spec.version, list(spec.agents))
        assert len(spec.version) == 12 and all(len(v) == 12 for v in made["agents"].values())
    assert {name: len(specialists.agent(name).version) for name in specialists.agent_names()} == {name: 12 for name in WORK_AGENTS}


@pytest.mark.parametrize("where, old, new, reason", [
    ("planners/part", "agents: [composite, fea, layup, repair]", "agents: [composite, layup, repair]", "places an agent it does not name"),
    ("planners/part", "{{fea}}\n", "", "has words for part that are placed nowhere"),
    ("planners/part", "{{fea}}\n", "{{fea}}\n{{fea}}\n", "placed twice"),
    ("planners/coupon-plate", "rules: [voice, decides]\n---\n", "rules: [voice, decides]\n---\n{{fea}}\n", "has no words for coupon-plate"),
    ("fea", "tools: [coupon_plate.hold,", "tools: [coupon_plate.hold, coupon_plate.shout,", "coupon_plate.shout, which the one tool list does not hold"),
    ("fea", "## part\n", "", "its words come under a line ## <planner>"),
    ("fea", "effort: low\n", "effort: low\nrules: [voice]\n", "rules is not a key of this file"),
])
def test_a_planner_or_an_agent_composed_wrong_is_refused_by_what_is_wrong(folder, where, old, new, reason):
    rewrite(folder, where, old, new)
    specialists.agent.cache_clear()
    with pytest.raises(SpecialistFileError, match=reason):
        specialists.load("part").tools_offered()
        specialists.load("coupon-plate").tools_offered()


def test_an_agents_words_under_a_heading_neither_a_planner_nor_a_call_of_its_own_are_refused(folder):
    rewrite(folder, "report", "## write\n", "## writes\n")
    with pytest.raises(SpecialistFileError, match="## writes is neither a planner nor a call of its own"):
        specialists.agent("report")


def test_two_agents_may_not_own_one_tool_of_a_planner(folder):
    copy = folder / "fea-twin"
    shutil.copytree(folder / "fea" / "skills", copy / "skills")  # its skills beside it, as the agent it copies has them
    text = (folder / "fea" / specialists.FILE).read_text(encoding="utf-8").replace("name: fea", "name: fea-twin").split("## part")[0]
    (copy / specialists.FILE).write_text(text, encoding="utf-8")
    rewrite(folder, "planners/wing", "agents: [fea, layup]", "agents: [fea, layup, fea-twin]")
    with pytest.raises(SpecialistFileError, match="analyze is owned by fea and by fea-twin"):
        specialists.load("wing").tools_offered()


# --- the FEA agent's skills (ADR-0186 amendment 2) ----------------------------------------------------------------------------------

FEA_SKILLS = ("shell-or-solid", "where-mesh-fine", "settled", "singular-points", "enough-support", "how-a-load-arrives")
SITUATIONS = ("thick-wall", "coarse-at-feature", "free-to-move", "point-force", "peak-at-singular-point", "unsettled")  # the fea package's


def test_the_fea_agent_has_its_first_six_skills_each_a_rule_for_a_situation_ending_with_what_to_say():
    assert specialists.agent("fea").skills == FEA_SKILLS
    loaded = [specialists.skill("fea", name) for name in FEA_SKILLS]
    assert {situation for found in loaded for situation in found.on} == set(SITUATIONS)
    for found in loaded:
        assert found.loads_when and set(found.on) <= set(SITUATIONS), found.name
        assert "Say: \"" in found.says and found.says.endswith(("\"", "?\"")), found.name
        assert len(found.says.split()) <= 110, f"{found.name}: a skill is a short note, {len(found.says.split())} words"
    # the skills are no planner's words: what a planner gives the model is unchanged by them
    assert "Say:" not in specialists.load("part").instructions


def test_only_the_skills_whose_situation_the_part_is_in_are_loaded_in_the_agents_order():
    assert specialists.skills_for("fea", []) == []
    assert specialists.skills_for("fea", ["something-new"]) == []
    found = specialists.skills_for("fea", ["unsettled", "free-to-move", "peak-at-singular-point"])
    assert [s["name"] for s in found] == ["settled", "singular-points", "enough-support"]
    assert found[1] == {"name": "singular-points", "when": specialists.skill("fea", "singular-points").loads_when,
                        "says": specialists.skill("fea", "singular-points").says}


@pytest.mark.parametrize("old, new, reason", [
    ("on: [point-force]", "on: []", "loads on one situation at least"),
    ("on: [point-force]", "on: point-force", "is a list"),
    ("name: how-a-load-arrives", "name: how-loads-arrive", "not its file's"),
    ("loads_when: a load is a point force\n", "", "lacks loads_when"),
    ("A force on one point", "A force  on one point", "two spaces"),
])
def test_a_skill_the_harness_cannot_read_as_written_is_refused_by_what_is_wrong(folder, old, new, reason):
    path = folder / "fea" / "skills" / "how-a-load-arrives.md"
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    with pytest.raises(SpecialistFileError, match=reason):
        specialists.skills_for("fea", ["point-force"])


def test_the_fea_agents_version_follows_its_skills(folder):
    before = specialists.agent("fea").version
    path = folder / "fea" / "skills" / "settled.md"
    path.write_text(path.read_text(encoding="utf-8").replace("the stated mark", "the mark stated"), encoding="utf-8")
    specialists.agent.cache_clear()
    assert specialists.agent("fea").version != before


def test_each_trap_of_the_fea_exam_carries_the_skills_its_situations_load():
    """The FEA exam's readings (tests/fixtures/part-page/exam-*.json, ADR-0186 amendment 3) carry the skills the agent's files give
    for their situations now; write them again with scripts/make-fea-exam-fixtures.py when a skill changes."""
    exams = sorted((Path(__file__).parents[2] / "tests" / "fixtures" / "part-page").glob("exam-*.json"))
    assert len(exams) == 10
    for path in exams:
        reading = json.loads(path.read_text(encoding="utf-8"))["reading"]["reading"]
        # the FEA agent's skills, then the Layup agent's (a wall thick for a shell, ADR-0210 amendment 1)
        assert reading["skills"] == [*specialists.skills_for("fea", reading["situations"]),
                                     *specialists.skills_for("layup", reading["situations"])], path.name
        # the panel as the page holds it sets no trap, nor the bolted one now each hole is ringed (ADR-0169 amendment 6), nor the panel
        # under its own weight, whose question is the weight's sum (ADR-0193 amendment 1), nor the one whose edge is pushed (amendment 2) or bent (amendment 3)
        assert reading["situations"] or path.stem in ("exam-panel-sound", "exam-panel-bolted", "exam-panel-weight", "exam-panel-pushed",
                                                      "exam-panel-bent"), path.name


def test_a_stage_of_some_of_a_planners_agents_is_given_their_words_and_tools_alone_and_the_whole_planner_when_it_names_them_all():
    whole = specialists.load("part")
    assert specialists.staged("part", ["repair", "layup", "fea", "composite"]) is whole, "every agent, in any order: the planner itself, to the byte"
    owners = whole.owners()
    two = specialists.staged("part", ["layup", "fea"])
    assert two.agents == ("fea", "layup"), "in the frame's order"
    assert two.tools == tuple(t for t in whole.tools if owners[t] not in ("repair", "composite")) and "repair" not in two.tools_offered("part")
    for name in ("fea", "layup"):
        assert specialists.agent(name).words["part"] in two.own
    assert specialists.agent("repair").words["part"] not in two.own and specialists.agent("repair").words["part"] in whole.own
    # the frame's own words are all there: taking the placed agents' words out of each leaves the same text but for the one left out
    left_out = whole.own
    for name in ("repair", "composite"):
        left_out = left_out.replace(" " + specialists.agent(name).words["part"], "", 1)
    assert two.own == left_out
    one = specialists.staged("part", ("layup",))
    assert one.tools_offered("part") == tuple(t for t in whole.tools if owners[t] in (None, "layup")), "its own tools and the frame's unowned"
    assert set(one.owners().values()) <= {None, "layup"}
    # what a plan's row keeps lets the words be made again: the planner's version, and the agents placed with theirs
    assert one.record() == {"planner": "part", "planner_version": whole.version, "agents": {"layup": specialists.agent("layup").version}}
    assert one.instructions.endswith(whole.instructions[len(whole.own):]), "the shared rules follow, as ever"
    for wrong in (["cad"], ["layup", "report"], []):
        with pytest.raises(SpecialistFileError, match="is not made of its agents"):
            specialists.staged("part", wrong)
