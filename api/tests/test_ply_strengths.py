"""An own ply made another keeps no strength of the ply before unasked (ADR-0144 amendment 45; the mark is the validation register's VR-124)."""

import json
import os
from pathlib import Path

import pytest

from anisotropy_api import planner, ply_strengths, setup_tools

OWN = {"test": "unnotched tension", "units": "mm-MPa", "length": "250", "width": "25", "ply_1": "0", "ply_2": "90", "symmetric": "yes", "control": "displacement", "value": "1",
       "own_name": "PREPREG-01", "own_E1": "165000", "own_E2": "9000", "own_G12": "5000", "own_nu12": "0.3",
       "own_F1t": "2501", "own_F1c": "1700", "own_F2t": "64", "own_F2c": "286", "own_F6": "92"}
STRENGTHS = list(ply_strengths.STRENGTHS)


def step(tool, quote, **given):
    return {"tool": tool, "args": {name: given.get(name) for name in planner.ARGS}, "quote": quote}


# ten made-up wordings, each with the change a plan makes of it: (sentence, row, value, unit, the change's words, the run's words)
WORDINGS = [
    ("Set E1 to 60000 MPa and run it", "own_E1", "60000", "MPa", "Set E1 to 60000 MPa", "run it"),
    ("My ply is softer than I thought, E1 is 60 GPa. Run it again.", "own_E1", "60", "GPa", "E1 is 60 GPa", "Run it again"),
    ("make the transverse modulus E2 7 GPa, then solve it", "own_E2", "7", "GPa", "make the transverse modulus E2 7 GPa", "solve it"),
    ("G12 should be 3000 MPa. Run the analysis.", "own_G12", "3000", "MPa", "G12 should be 3000 MPa", "Run the analysis"),
    ("change nu12 to 0.25 and run", "own_nu12", "0.25", None, "change nu12 to 0.25", "run"),
    ("Set E1 to 45 GPa for the new roll and run", "own_E1", "45", "GPa", "Set E1 to 45 GPa", "run"),
    ("use a glass ply instead, E1 = 25 GPa, run it please", "own_E1", "25", "GPa", "E1 = 25 GPa", "run it"),
    ("E1 23 Msi pls, run it", "own_E1", "23", "Msi", "E1 23 Msi", "run it"),
    ("Swap the prepreg for one with an E1 of 230 GPa", "own_E1", "230", "GPa", "Swap the prepreg for one with an E1 of 230 GPa", None),
    ("With E1 at 60 GPa, is it strong enough? Run it.", "own_E1", "60", "GPa", "With E1 at 60 GPa", "Run it"),
]


class Writer:
    """A model that answers with the plans it is given, in turn, and keeps the sentences it was sent."""

    def __init__(self, *plans):
        self.plans, self.sent = list(plans), []

    def plan(self, view, schema, **_):
        self.sent.append(view)
        raw = self.plans.pop(0) if len(self.plans) > 1 else self.plans[0]
        return type("Reading", (), {"raw": raw, "call": None, "reason": None, "writer": "stand-in", "model": "stand-in"})()


def raw_plan(*steps, unread=()):
    return {"steps": list(steps), "question": None, "unread": list(unread)}


def made(wording, asked=None, more=(), said="", form=OWN):
    ask, key, value, unit, words, run = wording
    steps = [step("material", words, key=key, value=value, unit=unit), *more, *([step("run", run)] if run else [])]
    writer, content = Writer(raw_plan(*steps)), {"form": dict(form), "plate": None}
    found = planner.make_plan(writer, f"{ask.rstrip('. ')}. {said}" if said else ask, content, [], asked=asked)
    after = setup_tools.change_setup(content, [s["change"] for s in found.steps if s.get("change")]).content if found.state == "proposed" else None
    return found, None if after is None else planner.run_values(after, False), writer


@pytest.mark.parametrize("wording", WORDINGS, ids=[w[0][:30] for w in WORDINGS])
def test_no_wording_is_answered_on_the_old_strengths_unasked(wording):
    found, _, _ = made(wording)
    assert found.state == "question" and not found.steps, (found.state, found.reason)
    for part in ("F1t of 2501 MPa", "F6 of 92 MPa", "the ply before", '"the same"', '"not known"'):
        assert part in found.question
    asked = found.question
    kept, values, writer = made(wording, [(asked, "They still hold")], said="They still hold")
    assert kept.state == "proposed", (kept.reason, kept.question)
    assert [values[key] for key in STRENGTHS] == [2501, 1700, 64, 286, 92]
    assert sum("you said it still holds" in s["line"] for s in kept.steps) == 5
    assert "still hold" not in json.dumps(writer.sent[0]), "what only keeps or drops the strengths is not the model's to read"
    gone, values, _ = made(wording, [(asked, "not known")], said="not known")
    assert gone.state == "proposed" and not set(STRENGTHS) & set(values), gone.reason
    assert sum("no failure load is given" in s["line"] for s in gone.steps) == 5
    tools = [s["tool"] for s in gone.steps]
    assert "run" not in tools or max(n for n, s in enumerate(gone.steps) if s.get("change")) < tools.index("run")


def test_another_ply_by_name_beside_another_change_is_asked_about():
    """A name is no row a plan sets, so the model lists its words as not offered: the run would answer for the ply before."""
    ask, quote = "The ply is GLASS-7781 now and the width is 30 mm, run it", "The ply is GLASS-7781 now"
    unread, width = [{"quote": quote, "reason": "not_offered"}], step("size", "the width is 30 mm", key="width", value="30", unit="mm")
    plan, content = raw_plan(width, step("run", "run it"), unread=unread), {"form": dict(OWN), "plate": None}
    found = planner.make_plan(Writer(plan), ask, content, [])
    assert found.state == "question" and quote in found.question and "F1t of 2501 MPa" in found.question, found.reason
    said = planner.make_plan(Writer(plan), f"{ask}. the same", content, [], asked=[(found.question, "the same")])
    assert said.state == "proposed" and [u["quote"] for u in said.unread] == [quote]
    assert planner.make_plan(Writer(plan), ask, {"form": {**OWN, "library": "im7-8552"}, "plate": None}, []).state == "proposed"
    alone = planner.make_plan(Writer(raw_plan(step("run", "run it"), unread=unread)), "The ply is GLASS-7781 now, run it", content, [])
    assert alone.state == "refused"  # as before: a run of the setup as it stands is no answer to it


def test_the_question_is_asked_at_once_unless_the_sentence_speaks_of_a_strength():
    assert len(made(WORDINGS[0])[2].sent) == 1
    assert len(made(WORDINGS[9])[2].sent) == 2  # the model is told once, since it may have missed one


def test_new_strengths_leave_the_old_ones_out():
    asked = made(WORDINGS[0])[0].question
    more = [step("material", "F1t 1200 MPa", key="own_F1t", value="1200", unit="MPa")]
    found, values, _ = made(WORDINGS[0], [(asked, "F1t 1200 MPa")], more, "F1t 1200 MPa")
    assert found.state == "proposed" and values["own_F1t"] == 1200 and not set(STRENGTHS[1:]) & set(values)
    ask = "Set E1 to 60 GPa and F1t to 1200 MPa, run it"  # given with the change: the other four are asked for
    found, _, _ = made((ask, "own_E1", "60", "GPa", "Set E1 to 60 GPa", "run it"), more=[step("material", "F1t to 1200 MPa", key="own_F1t", value="1200", unit="MPa")])
    assert found.state == "question" and "F1t" not in found.question and "F1c of 1700 MPa" in found.question


@pytest.mark.parametrize("said", ["it is IM7", "the same as the glass one", "yes but softer", "maybe", "not sure they still hold"])
def test_an_answer_that_says_neither_is_asked_again(said):
    asked = made(WORDINGS[0])[0].question
    assert made(WORDINGS[0], [(asked, said)], said=said)[0].state == "question"


def test_nothing_in_the_sentence_itself_is_taken_for_an_answer():
    assert made(("Set E1 to 60000 MPa and run it. The same.", *WORDINGS[0][1:]))[0].state == "question"
    other = "What is the width?"
    assert made(WORDINGS[0], [(other, "the same")], said="the same")[0].state == "question"


def test_a_ply_that_stays_is_not_asked_about():
    run = step("run", "run it")
    for ask, change, form in (("Set the width to 30 mm and run it", step("size", "Set the width to 30 mm", key="width", value="30", unit="mm"), OWN),
                              ("Set E1 to 165 GPa and run it", step("material", "Set E1 to 165 GPa", key="own_E1", value="165", unit="GPa"), OWN),
                              ("Set F1t to 2000 MPa and run it", step("material", "Set F1t to 2000 MPa", key="own_F1t", value="2000", unit="MPa"), OWN),
                              ("Set E2 to 9 GPa and run it", step("material", "Set E2 to 9 GPa", key="own_E2", value="9", unit="GPa"), {**OWN, "own_E2": ""}),
                              ("Set E1 to 60 GPa and run it", step("material", "Set E1 to 60 GPa", key="own_E1", value="60", unit="GPa"),
                               {k: v for k, v in OWN.items() if k not in STRENGTHS})):
        found = planner.check_plan(raw_plan(change, run), ask, {"form": form, "plate": None})
        assert found.ok and found.question is None and found.steps, (ask, found.reasons, found.question)


def test_a_typed_change_that_cannot_be_asked_about_is_refused_until_the_strengths_are_said():
    row = lambda key, value: {"action": "row", "key": key, "value": value, "unit": None}  # noqa: E731
    def refused(*changes, form=OWN):
        content = {"form": form, "plate": None}
        return ply_strengths.refusals(form, setup_tools.form_of(setup_tools.change_setup(content, list(changes)).content), list(changes))
    found = refused(row("width", "30"), row("own_E1", "60000"))
    assert [r["change"] for r in found] == [2] and "F1t of 2501 MPa" in found[0]["reason"] and "ask the engineer" in found[0]["reason"]
    assert refused(row("own_E1", "60000"), row("own_F1t", "1200"))[0]["change"] == 1
    assert refused(row("own_E1", ""))  # left blank first, the next constant would complete the old ply
    assert not refused(row("own_E1", "60000"), *(row(key, OWN[key]) for key in STRENGTHS))
    assert not refused(row("own_E1", "60000"), *(row(key, "") for key in STRENGTHS))
    assert not refused(row("library", "im7-8552"), row("own_E1", "60000"))


PAGE = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "setup-tools" / "ply-strengths.json"


def test_the_page_reads_a_change_and_an_answer_as_this_does():
    """`tests/ply-strengths.test.ts` holds the page to these."""
    ways = [{key: value} for key, value in [("own_E1", "60000"), ("own_E1", "165000.0"), ("own_E2", "7000"), ("own_G12", "3000"), ("own_nu12", "0.25"), ("own_name", "T300"),
                                            ("own_E1", ""), ("width", "30"), ("own_F1t", "1800"), ("library", "im7-8552")]]
    ways += [{"own_E1": "60000", "own_F1t": "1200"}, {"own_E1": "60000", **{key: "1" for key in STRENGTHS}}]
    forms = {"own": OWN, "no name": {**OWN, "own_name": ""}, "two strengths": {**OWN, "own_F2t": "", "own_F2c": "", "own_F6": ""}, "one": {**OWN, **dict.fromkeys(STRENGTHS[1:], "")},
             "inches": {**OWN, "units": "in-ksi"}}
    changes = []
    for name, form in forms.items():
        for rows in ways:
            held = ply_strengths.left(form, {**form, **rows}, rows)
            changes.append([name, rows, held, ply_strengths.question(held, {**form, **rows}) if held else None])
    says = ["the same", "The same.", "they still hold", "yes", "Yes, they are", "keep them", "leave them as they are", "no change", "not known", "Not known.", "unknown", "no", "I don't know",
            "drop them", "leave them out", "the same as the glass one", "yes but softer", "F1t 1200 MPa", "", "maybe", "not the same", "don’t know"]
    ours = {"forms": forms, "changes": changes, "answers": [[said, ply_strengths.answered(said)] for said in says]}
    if os.environ.get("ANISOTROPY_WRITE_FIXTURES") == "1":
        lines = lambda rows: ",\n".join("  " + json.dumps(r, ensure_ascii=False) for r in rows)  # noqa: E731
        PAGE.write_text(f'{{\n "forms": {json.dumps(forms, ensure_ascii=False)},\n "changes": [\n{lines(changes)}\n ],\n "answers": [\n{lines(ours["answers"])}\n ]\n}}\n', encoding="utf-8")
    assert json.loads(PAGE.read_text(encoding="utf-8")) == ours, "run this test with ANISOTROPY_WRITE_FIXTURES=1 if the change is meant"
