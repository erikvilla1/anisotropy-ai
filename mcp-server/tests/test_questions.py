"""The question banks of the assistant (ADR-0121), as an MCP client's model meets them: a question a bank answers with one of our tools
is put to that tool, on the result the stand-in API returns, and its answer must hold what the bank says. Every tool is asked about by
at least one question, so a new tool fails here until a bank asks something it answers. The banks are `tests/assistant-questions/`;
the page's side is `tests/assistant-questions.test.ts`, the API's `api/tests/test_assistant_questions.py`. Nothing here calls a model."""

import json
from pathlib import Path

import pytest

from conftest import OPTIMIZATION, PANEL_DESIGN, STEP_FILES, Refused, optimization_case, parts, repair_case, setup_of
from test_server import TOOLS, VALUES

BANKS = Path(__file__).resolve().parents[2] / "tests" / "assistant-questions"
LIVE = [bank for bank in (json.loads(path.read_text(encoding="utf-8")) for path in sorted(BANKS.glob("*.json"))) if not bank.get("waiting")]
ASKED = [(bank["feature"], q) for bank in LIVE for q in bank["questions"] if q.get("mcp")]
ON_A_RESULT = {"result_values", "result_extreme", "explain_result", "show_working"}  # tools that read a result the server holds
# tools that work on a part the server holds (ADR-0177): read first with read_part, as rule 31 of the instructions says; part_job follows
# a run its kind starts
ON_A_PART = {"check_part_setup", "read_part_model", "solve_part", "study_part_mesh", "design_part_layup", "repair_part_wall", "part_job",
             "find_designs",  # the library's find compares a part read first, when its question is asked on a part (ADR-0214)
             "find_past_jobs"}  # so does the find of the engineer's own closed jobs (ADR-0222 amendment 3)
STARTS = {"solve": "solve_part", "design": "design_part_layup", "repair": "repair_part_wall"}


def compact(answer) -> str:
    return str(answer) if isinstance(answer, Refused) else json.dumps(answer, separators=(",", ":"), ensure_ascii=False)


def test_every_tool_is_asked_about():
    named = {q["mcp"]["tool"] for _, q in ASKED}
    assert len(ASKED) >= 10 and named <= set(TOOLS), f"tools the server does not offer: {sorted(named - set(TOOLS))}"
    assert set(TOOLS) <= named, f"tools no question asks about: {sorted(set(TOOLS) - named)}; add questions that a client's model answers with them"


def on_a_part(call, question: dict, args: dict, folder: Path) -> tuple[list, dict]:
    """A part tool's `example` arguments as the question's part makes them: the stand-in's STEP file of its part, written to `folder`,
    the part_id read_part answers, the setup the page holds (`setup`), the design or the repair the stand-in holds for the part, and the
    job_id a run of the kind asked started. The steps first read the part."""
    name = question["part"]
    path = folder / f"{name}.step"
    path.write_bytes(STEP_FILES[name])
    part = parts()[name]
    examples = {"step_path": str(path), "part_id": "p1", "setup": setup_of(question) or part["setup"], "design": PANEL_DESIGN,
                "repair": part.get("repair_asked")}
    args = {key: examples[key] if value == "example" and key in examples else value for key, value in args.items()}
    if question["mcp"]["tool"] not in ON_A_PART:
        return [], args
    steps = [("read_part", {"step_path": str(path)})]
    if question["mcp"]["tool"] == "part_job" and args.get("job_id") == "example":
        start = question["mcp"].get("started_by") or STARTS[args["kind"]]  # a mesh study is followed as a solve (ADR-0189)
        given = {"part_id": "p1", "setup": examples["setup"], **({"design": PANEL_DESIGN} if args["kind"] == "design" else {}),
                 **({"repair": part["repair_asked"]} if args["kind"] == "repair" else {})}
        started = call(*steps, (start, given))[-1]
        assert not isinstance(started, Refused) and started["started"], f"{start} did not start on {name}: {started}"
        return [], {**args, "job_id": started["job_id"]}
    return steps, args


@pytest.mark.parametrize(("feature", "question"), ASKED, ids=lambda v: v["ask"] if isinstance(v, dict) else v)
def test_a_question_answered_by_a_tool_gets_what_its_bank_says(call, feature, question, tmp_path):
    asked = question["mcp"]
    args = {key: VALUES if key == "values" and value == "example" else value for key, value in asked["args"].items()}
    steps = [("solve_coupon", {"values": VALUES})] if asked["tool"] in ON_A_RESULT else []
    if asked["tool"] in ON_A_RESULT:
        args = {"result_id": "r1", **args}
    if question.get("part"):
        steps, args = on_a_part(call, question, args, tmp_path)
    if question.get("repair_case") and args.get("repair") == "example":  # an exam's case is a repair file on this machine (ADR-0208)
        args = {**args, "repair": str(repair_case(question["repair_case"]))}
    if question.get("wing_case") and args.get("wing") == "example":  # a wing of the Optimization agent's exam, a file on this machine (ADR-0209)
        args = {**args, "wing": str(optimization_case(question["wing_case"]))}
    if question.get("setup_case") and args.get("setup") == "example":  # a coupon or a plate of the Optimization agent's exam (ADR-0209 am. 2)
        args = {**args, "setup": json.loads((OPTIMIZATION / f"{question['setup_case']}-setup-search.json").read_text(encoding="utf-8"))["content"]}
    answer = call(*steps, (asked["tool"], args))[-1]
    text = compact(answer)
    found = [f"refused: {text[:200]}" if isinstance(answer, Refused) != bool(asked.get("refused")) else None]
    found += [f"does not say {says}" for says in asked.get("says", []) if says not in text]
    found = [f for f in found if f]
    where = f"{feature}: “{question['ask']}” ({asked['tool']})"
    if str(question.get("gap", "")).startswith("mcp:"):
        assert found, f"{where}: the gap “{question['gap']}” is closed; take the mark off"
    else:
        assert not found, f"{where}: {'; '.join(found)}"


ALSO = [(feature, question, also) for feature, question in ASKED for also in question["mcp"].get("also", [])]


@pytest.mark.parametrize(("feature", "question", "also"), ALSO, ids=lambda v: v["ask"] if isinstance(v, dict) and "ask" in v else v.get("tool") if isinstance(v, dict) else v)
def test_another_tool_a_question_takes_answers_from_the_api_as_its_bank_says(call, feature, question, also):
    """A question two calls answer rightly (`also`: a repair's change of steps is both a shape change and the repair's own change, ADR-0136
    and ADR-0151; ribs taken out and put back every 0.4 m is the spacing set, ADR-0121 amendment 10) is answered by the other call too,
    as the bank says; the real-model check counts either call as asked."""
    other = also["tool"] != question["mcp"]["tool"] or also["args"] != question["mcp"]["args"]
    assert also["tool"] in TOOLS and other, f"{feature}: “{question['ask']}”: also names {also['tool']} with the bank's own arguments"
    answer = call((also["tool"], also["args"]))[-1]
    text = compact(answer)
    found = [f"refused: {text[:200]}" if isinstance(answer, Refused) != bool(also.get("refused")) else None]
    found += [f"does not say {says}" for says in also.get("says", []) if says not in text]
    assert "not in this stand-in" not in text, f"{feature}: “{question['ask']}” ({also['tool']}): the stand-in holds no answer for it"
    assert not [f for f in found if f], f"{feature}: “{question['ask']}” ({also['tool']}): {'; '.join(f for f in found if f)}"
