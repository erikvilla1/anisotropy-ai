"""The free rewording bank (ADR-0121 amendment 18) held to the coupon planner's own checks, with no model: a right plan of every made-up
phrasing (each row copied as the sentence writes it, quoting the sentence's own words) is kept whole, so the guards never refuse a
wording an engineer may use, and a plan with a number the sentence does not write is refused. The page's side (the start box's way and
the coupon page's reader) is `tests/rewordings.test.ts`."""

from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path
from typing import Any

import pytest

from anisotropy_api import planner, setup_tools

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("rewordings", ROOT / "scripts" / "rewordings.py")
rewordings = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rewordings)

CASES = rewordings.cases()
# a coupon the page opens with no setup yet: the planner reads the whole statement onto it
BLANK = {"form": {"test": "unnotched tension", "units": "mm-MPa"}, "plate": None}


def step(tool: str, quote: str, **args: Any) -> dict[str, Any]:
    return {"tool": tool, "args": {**dict.fromkeys(planner.CHANGE_ARGS.get(tool, ())), **args}, "quote": quote}


def right_plan(case: dict[str, Any]) -> dict[str, Any]:
    """The plan a right reading of the case makes: its test where it is not the coupon's own, each stated row, the layup, the run and the
    answer to what it asks."""
    steps = []
    if case["test"] != BLANK["form"]["test"]:
        steps.append(step("setting", case["test_quote"], key="test", value=case["test"], unit=None))
    steps += [step(planner.row_tool(r["key"]), r["quote"], key=r["key"], value=r["value"], unit=r["unit"]) for r in case["rows"]]
    steps += [step("layup", case["layup"]["value"], value=case["layup"]["value"]), step("run", case["ask"]),
              step("answer", case["ask"], question=case["question"])]
    return {"steps": steps, "question": None, "unread": []}


def ids(cases: list[dict[str, Any]]) -> list[str]:
    return [case["id"] for case in cases]


def test_the_written_bank_is_the_grammar_expanded_and_says_every_test_the_coupon_page_runs_in_hundreds_of_ways():
    assert (ROOT / "tests" / "rewordings" / "coupon-tests.cases.json").read_text(encoding="utf-8") == rewordings.written(), \
        "run `python scripts/rewordings.py --write`"
    assert {case["test"] for case in CASES} == set(setup_tools.coupon_tests())
    for test in setup_tools.coupon_tests():
        assert sum(case["test"] == test for case in CASES) >= 120, test
    assert len({case["sentence"] for case in CASES}) == len(CASES)


def test_every_fragment_of_the_grammar_is_said_by_some_case():
    """A fragment no case uses is a wording the bank claims and never checks."""
    g = rewordings.grammar()
    for test, spec_ in g["tests"].items():
        mine = [case for case in CASES if case["test"] == test]
        lists = {"name": spec_["names"], "ask": spec_["asks"], "layup": g["layups"], "material": g["materials"], "noun": g["nouns"],
                 "layup_phrase": g["layup_phrases"], "ply": g["ply_phrases"], **spec_["parts"],
                 **{key: options for key, options in {**g["values"], **spec_.get("values", {})}.items()}}
        for slot, items in lists.items():
            used = {case["made_of"][slot] for case in mine}
            assert used == set(range(len(items))), f"{test} {slot}: fragments {sorted(set(range(len(items))) - used)} never said"
        for kind in ("named", "described"):
            used = {case["made_of"]["template"] for case in mine if case["named"] == (kind == "named")}
            assert used == set(range(len(spec_[kind]))), f"{test} {kind} templates {sorted(set(range(len(spec_[kind]))) - used)} never said"


def test_every_quote_of_a_case_is_words_of_its_sentence():
    for case in CASES:
        sentence = case["sentence"].lower()
        quotes = [r["quote"] for r in case["rows"]] + [case["layup"]["value"], case["ask"]] + ([case["test_quote"]] if case["test_quote"] else [])
        for quote in quotes:
            assert quote.lower() in sentence, f"{case['id']}: {quote!r} is not in {case['sentence']!r}"


@pytest.mark.parametrize("case", CASES, ids=ids(CASES))
def test_a_right_plan_of_every_phrasing_is_kept_whole_with_the_numbers_as_written(case):
    checked = planner.check_plan(right_plan(case), case["sentence"], BLANK)
    assert checked.reasons == [], case["sentence"]
    rows = {s["change"]["key"]: (s["change"]["value"], s["change"].get("unit")) for s in checked.steps if s["tool"] in planner.ROW_TOOLS}
    for row in case["rows"]:
        assert rows[row["key"]] == (row["value"], row["unit"]), f"{row['key']}: {case['sentence']}"
    if case["test"] != BLANK["form"]["test"]:
        assert rows["test"][0] == case["test"]
    assert [s["tool"] for s in checked.steps if s["tool"] in ("layup", "run", "answer")] == ["layup", "run", "answer"]


def test_a_plan_with_a_number_the_sentence_does_not_write_is_refused():
    """The bank's passes mean something: the same checks refuse a plan that changes one stated number."""
    for case in CASES[:: len(CASES) // 12]:
        plan = right_plan(case)
        row = next(s for s in plan["steps"] if s["tool"] == "size" and s["args"]["key"] == "length")
        row["args"]["value"] = str(float(row["args"]["value"]) + 7)
        assert planner.check_plan(plan, case["sentence"], BLANK).reasons, case["sentence"]


def test_no_case_is_a_statement_kept_private():
    """The bank is made-up problems only: no sentence holds a benchmark's words or an outside solver's name (ADR-0133)."""
    words = json.dumps(CASES).lower()
    for private in (r"benchmark", r"abaqus", r"ansys", r"\bexams?\b"):
        assert not re.search(private, words), private
