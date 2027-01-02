"""The theory pages as sections found by a question's words (ADR-0102, proposed): the split, the ranking, and that nothing is found for
words the pages do not hold."""

from __future__ import annotations

import json
import re
from pathlib import Path

import tomllib

from anisotropy_api.theory import (MAX_SECTION_CHARS, SHELF_SUBJECTS, SOURCES, TESTED_AT, example_sections, fe_example_sections, find, material_section, material_sections, of_subject, part_sections,
                                   repair_entry_sections, repair_joint_sections, repair_sections, sections, shelf_sections, split, support_load_sections, wing_sections,
                                   words_of)

REPO = Path(__file__).resolve().parents[2]

PAGE = """# A page

Opening words that belong to no section.

## 1. Stiffness (`lamina.py`)

The reduced stiffness of a ply from its moduli.

### In other axes

Rotation of the stiffness by the fibre angle.

## 2. Failure

The strength ratio by maximum stress and by Tsai-Hill.

## Empty
"""


def test_a_page_is_split_at_its_headings_and_a_sub_section_carries_its_parents_title():
    found = split("page", "A page", PAGE)
    assert [(s.id, s.title) for s in found] == [("page:1-stiffness", "1. Stiffness"), ("page:1-stiffness-in-other-axes", "1. Stiffness: In other axes"),
                                                ("page:2-failure", "2. Failure")]
    assert found[0].text == "The reduced stiffness of a ply from its moduli." and found[1].cited() == "A page, 1. Stiffness: In other axes"
    assert all("Opening words" not in s.text for s in found)  # text before the first section is no section


def test_words_drop_the_grammar_and_a_plurals_s():
    assert words_of("Why are the stresses in the 90 degree plies highest?") == ["stress", "degree", "highest"]
    assert words_of("σ₁ and τ₁₂ across the fibres") == ["σ", "τ", "across", "fibre"]
    assert words_of("max sigma in the fibers, tied") == ["maximum", "σ", "fibre", "tie"]  # one spelling for a word written two ways


def test_a_question_finds_the_section_that_holds_its_words_best_first_and_nothing_for_words_no_section_holds():
    among = tuple(split("page", "A page", PAGE))
    assert [s.id for s, _ in find("how is the stiffness rotated by the fibre angle?", among)][0] == "page:1-stiffness-in-other-axes"
    assert [s.id for s, _ in find("what is the Tsai-Hill strength ratio?", among)] == ["page:2-failure"]
    assert find("banana", among) == [] and find("why is it?", among) == [] and find("stiffness", ()) == []
    first, second = find("stiffness", among)
    assert first[1] >= second[1] and find("stiffness", among) == find("stiffness", among)  # the same question, the same answer


def test_the_real_pages_are_read_and_the_plain_questions_find_their_sections():
    found = sections()
    assert {s.source for s in found} == set(SOURCES) and len({s.id for s in found}) == len(found) >= 40
    assert all(s.text and len(s.text) <= MAX_SECTION_CHARS for s in found)
    # an equation's section is among the three a question brings to the model
    for question, title in [("what is the Tsai-Hill failure index?", "5. Failure"), ("why do the reactions equal the applied force?", "4. Solution and reactions"),
                            ("how is the ply stress rotated into material axes?", "6. Ply stresses in material axes"),
                            ("what does a temperature change do to the plies?", "7. Temperature change")]:
        assert title in [s.title for s, _ in find(question, limit=3)], question


def test_a_question_of_why_finds_its_reason_first():
    for question, title in [
        ("why is ply 4 in compression?", "Why a 90-degree ply is in compression along its fibres when the coupon is pulled"),
        ("why does ply 4 fail first?", "Why a 90-degree ply usually fails first in a tension coupon"),
        ("why is the shear negative in ply 1?", "Why plies at plus and minus 45 degrees carry shear"),
        ("what does the failure index mean?", "What the factor at first-ply failure and the failure index mean"),
        ("why is the stress higher at the grips?", "Why the stress is highest at the grips and is reported apart from the answer"),
        ("why do the 0 plies carry the most load?", "Why plies at different angles carry different stresses"),
        ("why does a finer mesh change the stress?", "Why the element size changes the numbers"),
        ("why are ply 4 and ply 5 tied?", "Why two plies tie"),
        ("what is the reaction force and why", "Why the grip's reaction is what it is"),
    ]:
        section = find(question)[0][0]
        assert (section.document, section.title) == ("Reasons behind a result", title), question
    # a reason is among the three even when an equation's section comes first
    assert "Why the failure criteria give different factors" in [s.title for s, _ in find("why is tsai-hill lower than max stress?", limit=3)]


def test_the_page_of_reasons_names_no_program_and_writes_no_value_of_a_result():
    reasons = [s for s in sections() if s.source == "reasons"]
    assert len(reasons) == 12
    for section in reasons:
        assert not any(name in section.text for name in ("Abaqus", "CalculiX", "PrePoMax", "Claude", "`")), section.title
        assert "From: " in section.text, section.title  # each reason names the theory it rests on
        assert not [n for n in __import__("re").findall(r"\d+\.\d+", section.text)], section.title  # no decimal number: nothing to copy as a result


def test_the_sections_of_a_part_read_from_a_step_file_are_read_but_kept_out_of_a_coupons_search():
    # ADR-0102 amendment 7: the part's solve (ADR-0169) added Section 15 to the finite element page, whose heading names `part_solve.py`,
    # and its layup design (ADR-0173) Section 16, whose heading names `part_design.py`, and a repair on any of its walls (ADR-0175)
    # Section 17, whose heading names `part_repair.py`; the mesh study (ADR-0189) Section 21, whose heading names `part_mesh_study.py`,
    # and the shape of a part's elements (ADR-0190) Section 22, whose heading names `part_mesh_quality.py`; no chat answers a question
    # about such a part yet, and "holds" (a support holds an edge) is a coupon's word too
    part = of_subject("part")
    # every heading of Sections 15 to 17, 21 and 22 on the page is one section, counted from the page so that a new subsection needs no
    # edit here
    headings = re.findall(r"^#{2,3} (?:1[5-7]|2[12])[. ]", (REPO / "fea" / "docs" / "theory.md").read_text(encoding="utf-8"), flags=re.MULTILINE)
    assert len(headings) >= 25 and len(part) == len(headings) and all(s.source == "fea" and s.id.startswith(("fea:15-a-part-s-surfaces-solved-in-calculix",
                                                                          "fea:16-a-part-s-layup-designed-for-its-loads",
                                                                          "fea:17-a-repair-on-any-wall-of-a-part",
                                                                          "fea:21-a-part-s-mesh-study",
                                                                          "fea:22-the-shape-of-a-part-s-elements")) for s in part)
    assert find("why are the support reactions taken from the elements' forces?", among=part)[0][0].id.endswith("15-6-the-supports-reactions")
    for question in ("explain why the coupon holds", "why is the stress read on a ply's faces?"):
        assert all(s.subject == "" for s, _ in find(question, limit=10)), question


def test_our_shells_sections_are_searched_by_the_parts_chat_and_not_a_coupons():
    # ADR-0182: our own shell for a part's walls, Section 19, whose heading names `facet_shell.py`, and the part's walls solved on it,
    # Section 20, `part_shell.py`. A part's answer comes from that shell since the switch (amendment 4), so the part's chat reads them;
    # a coupon's chat does not, and a question about a shell there finds what it found
    shell = of_subject("our-shell")
    assert shell and all(s.source == "fea" and s.id.startswith(("fea:19-our-shell-on-walls-in-space",
                                                                "fea:20-a-part-s-walls-solved-on-our-own-shell")) for s in shell)
    assert {s.id.split("-")[0] for s in shell} == {"fea:19", "fea:20"}
    assert set(shell) <= set(part_sections())
    assert not set(shell) & (set(of_subject()) | set(wing_sections()) | set(repair_sections()))
    for question in ("what is a shell element?", "what is the drilling rotation of a shell?"):
        assert all(s.subject == "" for s, _ in find(question, limit=10)), question
    assert find("how is the stress at a free edge read?", among=part_sections())[0][0].id.endswith("20-5-the-stress-at-a-free-edge")
    assert find("how is the answer checked against a second solver?", among=part_sections())[0][0].id.endswith("20-6-the-twin-check")


def test_the_repairs_sections_are_read_but_kept_out_of_a_coupons_search():
    # ADR-0102 amendment 5: no chat answers a question about a repair yet, and its words ("the 0° ply carries", "the load") are a coupon's too
    repair = of_subject("repair")
    # amendment 6: the solve of the slice (ADR-0132) added a section to each theory page; the finite element one names `repair_model.py`
    slice_sections = {s.id for s in repair if s.source == "fea"}
    assert {s.id for s in repair} - slice_sections == {"engine:16-stepped-lap-bond", "engine:16-stepped-lap-bond-the-bending-and-the-peel-of-a-lap-of-one-bond",
                                                    "engine:17-stepped-patch-repair", "engine:18-the-repair-s-plies-as-solids", "engine:19-bolted-joint"}  # the bolted patch, ADR-0236
    assert {s.id for s in of_subject("scarf")} == {s.id for s in sections() if s.id.startswith("engine:20-flush-scarf-repair")} != set()  # its own subject, ADR-0243
    assert {s.id for s in of_subject("plies")} == {"engine:21-a-laminate-stated-in-values"}  # and ADR-0247's
    # ADR-0140: the bond followed until it lets go added Section 12, which names `repair_bond.py`; ADR-0141: the plies
    # damaged beside it added Section 13, which names `repair_plies.py`; ADR-0195: the strip gripped at its ends added 11.7;
    # ADR-0200: the patch's plies parting from each other added 13.5; ADR-0203: a ply whose shear yields and softens, 13.6;
    # ADR-0141 amendment 3: the panel without its repair, 13.7; its amendment 14: the load from its low to its high, 13.9
    assert len(slice_sections) == 24 and all(name.startswith(("fea:11-the-repair-s-slice-in-calculix",
                                                              "fea:12-a-repair-s-bond-followed-to-failure",
                                                              "fea:13-a-repair-s-plies-damaged-beside-its-bond"))
                                             for name in slice_sections)
    assert find("how long may an element be for a crack to soften in it?", among=repair)[0][0].id.endswith("13-2-the-band-a-crack-softens-in")
    assert find("how is the path followed past the peak load by the energy the bond spends?", among=repair)[0][0].id.endswith("12-3-the-path")
    assert set(repair) | set(of_subject("repair-references")) | set(of_subject("wing")) | set(of_subject("references")) | set(of_subject("part")) \
        | set(of_subject("part-references")) | set(of_subject("our-shell")) | set(of_subject("scarf")) | set(of_subject("plies")) | set(of_subject()) == set(sections())
    for question in ("how come the 0 ply carries most of the load", "why does the adhesive's shear stress peak at the end of a step?"):
        assert all(s.subject == "" for s, _ in find(question, limit=10)), question
    assert find("why does the adhesive's shear stress peak at the end of a step?", among=repair)[0][0].id == "engine:16-stepped-lap-bond"
    assert find("how stiff is a patch ply at an angle on a ledge?", among=repair)[0][0].id == "engine:17-stepped-patch-repair"
    assert find("how is a ply turned to its angle as a solid?", among=repair)[0][0].id == "engine:18-the-repair-s-plies-as-solids"
    assert find("why is the peel stress read as a mean over a square of adhesive?", among=repair)[0][0].id.endswith("11-2-what-is-read-back")


def test_the_wings_sections_are_read_but_searched_only_by_their_subject():
    # ADR-0102 amendment 4: no chat answers a question about a wing yet, so its sections are kept out of what a question is matched against
    wing = of_subject("wing")
    assert {s.id for s in wing} >= {"engine:13-wing", "engine:15-spar-caps-and-layups-that-change-along-the-span", "fea:10-the-wing-in-calculix"}
    assert all(s.subject == "wing" for s in wing)
    assert set(wing) | set(of_subject("references")) | set(of_subject("repair")) | set(of_subject("repair-references")) | set(of_subject("part")) \
        | set(of_subject("part-references")) | set(of_subject("our-shell")) | set(of_subject("scarf")) | set(of_subject("plies")) | set(of_subject()) == set(sections())
    assert "engine:14-design-rules-of-a-stack" in {s.id for s in of_subject()}  # a laminate's rules are not the wing's alone
    question = "why do spar caps carry the bending?"
    assert all(s.subject == "" for s, _ in find(question, limit=10))
    assert find(question, among=wing)[0][0].id == "engine:15-spar-caps-and-layups-that-change-along-the-span"


def test_a_sections_other_words_find_it_as_its_titles_do_and_are_never_shown():
    page = "# A page\n\n## Ply drops\n\n<!-- also: taper, run-out -->\n\nWhere plies end along the span.\n\n## Balance\n\nPlus and minus pairs.\n"
    drops, balance = split("page", "A page", page, "references")
    assert drops.also == "taper, run-out" and "also" not in drops.text and "taper" not in drops.shown and balance.also == ""
    assert drops.subject == balance.subject == "references"
    assert [s.id for s, _ in find("what taper ratio?", (drops, balance))] == ["page:ply-drops"]
    assert find("what run-out does it need?", (drops, balance))[0][0] is drops


# The wing's questions about rules, tests and allowables (tests/assistant-questions/wing.json, waiting for the wing's chat) and the
# reference section each must find first among what the wing's chat searches (ADR-0127). The value in the answer is the wing's or the
# record's; the section only explains it.
WING_ASKS = {
    "what ply drop ratio should I use?": "rules:ply-drops-how-long-the-run-out-is",
    "how many 0° plies can I stack together?": "rules:plies-of-one-angle-in-a-row",
    "does my skin meet the 10% rule?": "rules:the-10-rule",
    "which ASTM test gives the compression allowable?": "tests:compression-along-the-fibres",
    "what allowables are you using for the spar caps?": "allowables:which-strengths-a-wing-used",
}
# Other words for the same subjects, as engineers type them: each finds its section first.
OTHER_WORDS = {
    "what taper should a ply drop-off have": "rules:ply-drops",
    "how many plies can I drop at one place": "rules:ply-drops-how-many-plies-end-at-one-place",
    "max consecutive same angle plies": "rules:plies-of-one-angle-in-a-row",
    "what is the ten percent rule": "rules:the-10-rule",
    "should I use A-basis or B-basis": "allowables:which-basis-to-use-where",
    "what does B-basis mean": "allowables:mean-b-basis-and-a-basis",
    "what is a B-estimate": "allowables:b-basis-values-and-b-estimates",
    "hot wet knockdown": "allowables:environment-hot-wet-and-cold",
    "how is the margin of safety calculated": "allowables:design-values-and-the-margin-of-safety",
    "what is CAI": "tests:impact-and-compression-after-impact-astm-d7136-d7136m-astm-d7137-d7137m",
    "what test gives the shear strength": "tests:in-plane-shear-astm-d3518-d3518m-astm-d5379-d5379m",
}


def test_the_reference_pages_are_searched_only_with_the_wings_sections_and_answer_the_wings_questions_first():
    references = of_subject("references")
    assert {s.source for s in references} == {"rules", "tests", "allowables"} and len(references) >= 20
    assert set(wing_sections()) == set(references) | set(of_subject("wing"))
    asked = {q["ask"] for q in json.loads((REPO / "tests" / "assistant-questions" / "wing.json").read_text(encoding="utf-8"))["questions"]}
    assert set(WING_ASKS) <= asked  # the bank's own words
    for question, section in {**WING_ASKS, **OTHER_WORDS}.items():
        found = [s.id for s, _ in find(question, among=wing_sections(), limit=3)]
        assert found[0] == section, (question, found)
        assert all(s.subject == "" for s, _ in find(question, limit=10)), question  # a coupon's chat never finds them


def test_the_reference_pages_cite_their_sources_name_no_program_and_hold_no_value_of_a_material():
    library = json.loads((REPO / "engine" / "src" / "anisotropy_engine" / "data" / "material-library.json").read_text(encoding="utf-8"))
    values = {f"{p['sourceValue']:g}" for d in library["datasets"] for p in d["properties"] if p.get("sourceValue") and p["sourceValue"] >= 1}
    for section in of_subject("references"):
        assert "Sources: " in section.text, section.title  # each section names where it comes from
        assert section.also, section.title  # every section names the other words it is asked by
        assert not any(name in section.text for name in ("Abaqus", "CalculiX", "PrePoMax", "Ansys", "Claude", "`")), section.title
        cited = re.sub(r"\b(?:sections?|equation|paragraph|Table|definition)\s+\S+", "", section.text)  # where in a source, not a value
        numbers = set(re.findall(r"\d+\.\d+", cited))
        assert not numbers & values, (section.title, numbers & values)  # a value is read from the record, never from a page



# What an engineer asks the repair's chat to explain (tests/assistant-questions/repair.json holds the bank's own) and the section of the
# page "Bonded repairs" each must find first among what the repair's chat searches (ADR-0136). Every number in an answer is the
# repair's report's or its solved slice's; the section only explains it.
REPAIR_ASKS = {
    "how does the hand calculation work": "repairs:the-hand-calculation-and-the-solved-slice",
    "why do the two answers differ": "repairs:the-hand-calculation-and-the-solved-slice",
    "why does the patch need the same stiffness as the laminate": "repairs:a-patch-as-stiff-as-the-laminate",
    "why does the shear stress peak at the end of a step?": "repairs:why-the-shear-stress-peaks-at-the-ends-of-a-step",
    "why is the shear highest at the ends": "repairs:why-the-shear-stress-peaks-at-the-ends-of-a-step",
    "what is shear lag": "repairs:why-the-shear-stress-peaks-at-the-ends-of-a-step",
    "does a longer step help?": "repairs:why-a-longer-step-stops-helping",
    "how long should a step be": "repairs:why-a-longer-step-stops-helping",
    "why do more steps lower the shear": "repairs:why-more-steps-lower-the-peak",
    "how many steps should I use": "repairs:why-more-steps-lower-the-peak",
    "what does a thicker bondline do": "repairs:why-a-thicker-bondline-lowers-the-peak-shear",
    "what is peel stress": "repairs:peel-stress",
    "why is there no peel in the hand calculation": "repairs:peel-stress",
    "is the elastic limit load the strength?": "repairs:the-load-at-the-adhesive-s-elastic-limit-is-not-the-strength",
    "why is it not the repair's strength": "repairs:the-load-at-the-adhesive-s-elastic-limit-is-not-the-strength",
    "what are cover plies for": "repairs:cover-plies",
    "what is the difference between a flush and an external patch": "repairs:flush-and-external-patches",
    "why does the patch layup matter": "repairs:a-patch-as-stiff-as-the-laminate",
    "what does the sweep's pick mean": "repairs:what-a-sweep-and-its-pick-mean",
    # the bond followed until it lets go (ADR-0140)
    "why does the bond soften before it lets go": "repairs:how-a-bond-softens-and-lets-go",
    "why does the load keep rising after the bond softens": "repairs:how-a-bond-softens-and-lets-go",
    "what is a cohesive zone": "repairs:how-a-bond-softens-and-lets-go",
    "why is the load at which the bond lets go not the strength": "repairs:how-a-bond-softens-and-lets-go",
    "what is fracture energy": "repairs:fracture-energy",
    "what is GIIc": "repairs:fracture-energy",
    "where do I get the fracture energies": "repairs:fracture-energy",
    # the repair carried until it cannot hold the load (ADR-0141)
    "why do the 90 degree plies crack first": "repairs:how-the-plies-damage-and-what-the-load-a-repair-carries-means",
    "why does the largest load move with the mesh": "repairs:how-the-plies-damage-and-what-the-load-a-repair-carries-means",
    "why is a low and a high load given for a value that was not measured": "fea:13-a-repair-s-plies-damaged-beside-its-bond-13-9-the-load-from-its-low-to-its-high-where-a-value-was-not-measured",
    "what is a matrix crack": "repairs:how-the-plies-damage-and-what-the-load-a-repair-carries-means",
    "why does it carry more than the first ply failure load": "repairs:how-the-plies-damage-and-what-the-load-a-repair-carries-means",
}


def test_the_repairs_page_is_searched_only_with_the_repairs_theory_and_answers_the_repairs_questions_first():
    page = of_subject("repair-references")
    assert {s.source for s in page} == {"repairs"} and len(page) == 14 and all(s.document == "Bonded repairs" for s in page)
    assert set(repair_sections()) == set(page) | set(of_subject("repair")) | set(repair_entry_sections())  # with the entries (ADR-0217)
    for question, section in REPAIR_ASKS.items():
        found = [s.id for s, _ in find(question, among=repair_sections(), limit=3)]
        assert found[0] == section, (question, found)
        assert all(s.subject == "" for s, _ in find(question, limit=10)), question  # a coupon's chat never finds them
        assert all(s.subject in ("wing", "references") for s, _ in find(question, among=wing_sections(), limit=10)), question  # nor the wing's
    # a question the theory answers better still finds the theory
    assert find("why is the peel stress read as a mean over a square of adhesive?", among=repair_sections())[0][0].id.endswith("11-2-what-is-read-back")


def test_the_repairs_page_cites_its_sources_names_no_program_gives_no_verdict_and_holds_no_value_of_a_material():
    library = json.loads((REPO / "engine" / "src" / "anisotropy_engine" / "data" / "material-library.json").read_text(encoding="utf-8"))
    values = {f"{p['sourceValue']:g}" for d in library["datasets"] for p in d["properties"] if p.get("sourceValue") and p["sourceValue"] >= 1}
    for section in of_subject("repair-references"):
        assert "Sources: " in section.text, section.title  # each section names where it comes from
        assert section.also, section.title  # every section names the other words it is asked by
        assert not any(name in section.text for name in ("Abaqus", "CalculiX", "PrePoMax", "Ansys", "Claude", "`", "engine")), section.title
        assert not re.findall(r"\d+\.\d+", section.text), section.title  # no decimal number: nothing to copy as a result
        cited = re.sub(r"CR-\d+|\(\d{4}\)|pp?\. \S+(?: to \S+)?|Mechanics \d+|Luftfahrtforschung \d+|Volume \d+|Chapter \d+|MIL-HDBK-17-3F", "", section.text)
        assert not set(re.findall(r"\d{2,}", cited)) & values, section.title  # a value is read from the repair, never from a page


# What an engineer asks the part's chat about rules or theory (tests/assistant-questions/part-agent.json holds the bank's own) and the
# section each must find first among what the part's chat searches: its own theory, the page "Thin-walled parts", the wing's reference
# pages and the page "Bonded repairs" (ADR-0127 amendment 1). Every number in an answer is the part's result's; a section only explains it.
# A wider set, scored as shares, is `fixtures/part-reference-questions.json` (`test_part_reference_scores.py`).
PART_ASKS = {
    "what does a strength ratio of 1.5 mean": "parts:the-first-ply-strength-ratio-of-a-part",
    "why are plus and minus 45 plies on the outside": "rules:45-plies-on-the-outside",
    "is the joint between the spar and the skin modelled": "parts:joints-between-walls",
    "does the check include buckling": "parts:when-a-static-check-is-not-enough",
    "what is a shell model": "parts:what-a-shell-model-of-a-thin-part-is",
    "should I clamp the root or pin it?": "parts:supports-and-loads-on-a-part",
    # our own shell's theory, searched by the part's chat since the switch (ADR-0182 amendment 4)
    "how does a second solver check the answer?": "fea:20-a-part-s-walls-solved-on-our-own-shell-20-6-the-twin-check",
    "how is the stress at a free edge read?": "fea:20-a-part-s-walls-solved-on-our-own-shell-20-5-the-stress-at-a-free-edge",
    "why does the stress at the root change with the mesh?": "fea:20-a-part-s-walls-solved-on-our-own-shell-20-8-the-switch",
    "how is the moment at a clamped root read?": "fea:20-a-part-s-walls-solved-on-our-own-shell-20-13-the-stress-at-a-clamped-edge",
    "why is a layup design sized on the readings that verify it?": "fea:16-a-part-s-layup-designed-for-its-loads-16-1-a-wall-s-resultants",
    "why is a rib's strength ratio near its tail not trusted?": "fea:20-a-part-s-walls-solved-on-our-own-shell-20-7-the-mesh-our-shell-needs",
    "why is a thick wall not checked by a second solver?": "fea:20-a-part-s-walls-solved-on-our-own-shell-20-6-the-twin-check",
    "why was the mesh round a hole refined several times?": "fea:20-a-part-s-walls-solved-on-our-own-shell-20-9-a-hole-s-rings-on-our-shell",
    "why are narrow walls meshed in rows across them?": "fea:20-a-part-s-walls-solved-on-our-own-shell-20-10-walls-bent-across-their-span-rows-across-a-narrow-wall",
    "why has the displacement not settled?": "fea:20-a-part-s-walls-solved-on-our-own-shell-20-11-the-displacement-as-the-whole-mesh-is-refined",
    "why is the displacement not known to better than how the corners are modelled?": "fea:20-a-part-s-walls-solved-on-our-own-shell-20-11-the-displacement-as-the-whole-mesh-is-refined",
    "why does a joint between two walls hold the same at every mesh?": "fea:19-our-shell-on-walls-in-space-19-3-the-drilling-rotation",
    "how are rotations joined inside a curved wall?": "fea:19-our-shell-on-walls-in-space-19-3-the-drilling-rotation",
    "why does how the corners are built make a closed box's twist uncertain?": "fea:20-a-part-s-walls-solved-on-our-own-shell-20-11-the-displacement-as-the-whole-mesh-is-refined",
    "why was the finest mesh not solved again for the corners?": "fea:20-a-part-s-walls-solved-on-our-own-shell-20-11-the-displacement-as-the-whole-mesh-is-refined",
    "why was the part answered by the mesh it was first solved on?": "fea:20-a-part-s-walls-solved-on-our-own-shell-20-11-the-displacement-as-the-whole-mesh-is-refined",
    "why may the displacement read large where a wall curves tightly for its thickness?": "fea:20-a-part-s-walls-solved-on-our-own-shell-20-12-walls-that-curve-tightly-for-their-thickness",
    "why is the lowest strength ratio at the root not known from this model?": "fea:20-a-part-s-walls-solved-on-our-own-shell-20-13-the-stress-at-a-clamped-edge",
}


def test_the_parts_page_is_searched_only_with_the_parts_theory_and_the_references_and_answers_the_parts_questions_first():
    page = of_subject("part-references")
    assert {s.source for s in page} == {"parts"} and len(page) == 9 and all(s.document == "Thin-walled parts" for s in page)
    assert set(part_sections()) == set(page) | set(of_subject("part")) | set(of_subject("our-shell")) | set(of_subject("references")) \
        | set(of_subject("repair-references"))
    # the chats of the wing and the repair search as before: the page is in neither
    assert not set(page) & (set(wing_sections()) | set(repair_sections()))
    bank = json.loads((REPO / "tests" / "assistant-questions" / "part-agent.json").read_text(encoding="utf-8"))["questions"]
    asked = {q["ask"]: q.get("sections", []) for q in bank}
    assert {q for q in PART_ASKS if q in asked} == {q for q, sections in asked.items() if sections}  # the bank's own words, each pinned here
    for question, section in PART_ASKS.items():
        found = [s.id for s, _ in find(question, among=part_sections(), limit=3)]
        assert found[0] == section, (question, found)
        assert question not in asked or asked[question] == [section], question  # the bank names the same section
        assert all(s.subject == "" for s, _ in find(question, limit=10)), question  # a coupon's chat never finds the part's shelf


def test_the_parts_page_cites_its_sources_names_no_program_gives_no_verdict_and_holds_no_value_of_a_material():
    library = json.loads((REPO / "engine" / "src" / "anisotropy_engine" / "data" / "material-library.json").read_text(encoding="utf-8"))
    values = {f"{p['sourceValue']:g}" for d in library["datasets"] for p in d["properties"] if p.get("sourceValue") and p["sourceValue"] >= 1}
    for section in of_subject("part-references"):
        assert "Sources: " in section.text, section.title  # each section names where it comes from
        assert section.also, section.title  # every section names the other words it is asked by
        # shown in the part's chat as it is (lib/studio-copy.ts, BANNED_TERMS): no program, no file, no record's number
        shown = f"{section.title}\n{section.text}"
        assert not re.search(r"Abaqus|CalculiX|PrePoMax|Ansys|Gmsh|OpenCASCADE|Claude|`|\.py\b|\bengines?\b|\bAPI\b|\bADR-\d{4}\b", shown), section.title
        # where in a source, not a value: a report's or a rule's number, a year, a page, a section, a paragraph
        cited = re.sub(r"SP-\d+|CFR \d+\.\d+|AC \d+-\d+B|\(\d{4}\)|\(p\. [^)]*\)|Section \d+|section \S+|paragraph \S+|lesson \S+|Volume \d+"
                       r"|MIL-HDBK-\S+", "", section.text)
        assert not re.findall(r"\d+\.\d+", cited), section.title  # no decimal number: nothing to copy as a result
        assert not (set(re.findall(r"\d{2,}", cited)) - {"45", "90"}) & values, section.title  # a value is read from the part's result, never from a page



# ------------------------------------------------------------------------------------------------- the one shelf (ADR-0211)

LIBRARY = REPO / "engine" / "src" / "anisotropy_engine" / "data" / "material-library.json"
CASES = REPO / "engine" / "validation"
# shown to every agent and every client as it is (lib/studio-copy.ts, BANNED_TERMS): no program, no file, no record's number
NEVER_SHOWN = re.compile(r"Abaqus|CalculiX|PrePoMax|Ansys|Claude|Anthropic|`|\.py\b|\.toml\b|\bengines?\b|\bdecks\b|\bADR-\d{4}\b|\bconstructed-", re.I)


def _datasets() -> dict[str, list[dict]]:
    by_material: dict[str, list[dict]] = {}
    for dataset in json.loads(LIBRARY.read_text(encoding="utf-8"))["datasets"]:
        by_material.setdefault(dataset["materialId"], []).append(dataset)
    return by_material


def test_the_shelf_holds_every_page_every_material_we_may_show_and_our_own_worked_examples_and_nothing_twice():
    shelf = shelf_sections()
    ids = [section.id for section in shelf]
    assert len(ids) == len(set(ids))
    assert {section.id for section in sections()} <= set(ids)  # every page of every subject, the coupon's, wing's, repair's and part's
    shown = {d["materialId"] for datasets in _datasets().values() for d in datasets if d["source"]["rights"] != "user-supplied"}
    assert {section.id for section in material_sections()} == {f"materials:{material}" for material in shown} and len(shown) >= 20
    ours = {path.stem for path in CASES.glob("*/*.toml") if not path.stem.startswith("_")
            and re.match(r"(?:Constructed|Synthetic)\b", tomllib.loads(path.read_text(encoding="utf-8")).get("source", ""))}
    assert {section.id for section in example_sections()} == {f"examples:{stem}" for stem in ours} and len(ours) >= 15
    printed = [path.stem for path in CASES.glob("*/*.toml") if tomllib.loads(path.read_text(encoding="utf-8")).get("source", "").startswith("Daniel & Ishai")]
    assert printed and not {f"examples:{stem}" for stem in printed} & set(ids)  # a book's printed problem is not ours to show


def test_a_material_is_described_from_its_record_never_valued_and_each_dataset_cites_its_source():
    for material, datasets in _datasets().items():
        if all(d["source"]["rights"] == "user-supplied" for d in datasets):
            continue
        section = material_section(material, [d for d in datasets if d["source"]["rights"] != "user-supplied"])
        # the text is the same whatever the values: it never reads a property (values stay with material_values, ADR-0211)
        blank = [{**d, "properties": []} for d in datasets if d["source"]["rights"] != "user-supplied"]
        assert material_section(material, blank).text == section.text, material
        assert f"In the library as {material}" in section.text and "never from this text" in section.text
        assert section.text.count("\n\nSource: ") == len(blank), material  # each dataset ends with its source
        described = "\n".join(line for line in section.text.split("\n") if not line.startswith("Source: "))
        for dataset in blank:
            described = described.replace(dataset["datasetId"], "")
        described = TESTED_AT.sub("", described.replace(material, ""))  # the temperature it was tested at: a condition (ADR-0242)
        assert not re.search(r"\d+\.\d+|\d\s*(?:MPa|GPa|psi|ksi|Msi|°|%)", described), (material, described)
        assert not NEVER_SHOWN.search(f"{section.title}\n{section.text}"), material


def test_a_worked_example_is_ours_names_no_code_and_says_its_numbers_are_its_own():
    for section in example_sections():
        assert section.document == "Worked examples" and section.subject == "examples" and "worked example" in section.also
        assert section.text.endswith("Its numbers are the example's, never a project's."), section.id
        assert not NEVER_SHOWN.search(f"{section.title}\n{section.text}"), section.id
        assert not re.search(r"\b(?:engine|fea|api|docs)/|\b[a-z]+(?:_[a-z0-9]+){2,}\b", section.text), section.id


SHELF_ASKS = {
    "which library material is a glass fabric with a paste adhesive": "materials:7781-ea9396",
    "do we have a carbon thermoplastic in the library": "materials:as4-apc2",
    "is there a worked example of a sandwich wing": "examples:constructed-straight-sandwich-wing",
}


def test_the_one_shelf_finds_a_material_and_a_worked_example_and_a_kinds_own_search_never_does():
    shelf = shelf_sections()
    for question, section in SHELF_ASKS.items():
        assert [s.id for s, _ in find(question, among=shelf, limit=3)][:1] == [section], question
        for among in (None, wing_sections(), repair_sections(), part_sections()):
            assert not any(s.subject in {"materials", "examples"} for s, _ in find(question, among=among, limit=5)), question


SUPPORTS_LOADS = Path(__file__).resolve().parents[2] / "library" / "supports-loads"


def test_the_shelf_holds_every_support_and_load_of_the_library_and_what_a_setup_cannot_state_yet():
    # ADR-0216: one section per entry and one per gap, each with its source, found only by the one shelf
    entries = [json.loads(path.read_text(encoding="utf-8")) for path in sorted(SUPPORTS_LOADS.glob("*.json")) if path.name != "not-yet.json"]
    gaps = json.loads((SUPPORTS_LOADS / "not-yet.json").read_text(encoding="utf-8"))["gaps"]
    held = support_load_sections()
    assert [s.id for s in held] == [f"supports-loads:{e['id']}" for e in entries] + [f"supports-loads:{g['id']}" for g in gaps]
    assert set(held) <= set(shelf_sections()) and "supports-loads" in SHELF_SUBJECTS
    for section, entry in zip(held, entries):
        assert section.document == "Supports and loads" and section.subject == "supports-loads" and section.title == entry["name"]
        assert f"Stated in a part's setup as: {json.dumps(entry['states'], ensure_ascii=False, separators=(', ', ': '))}" in section.text
        for said in (entry["means"], entry["when"], entry["check"], entry["mistake"]):
            assert said in section.text, (entry["id"], said)
        assert section.text.endswith("never a project's.") and not NEVER_SHOWN.search(f"{section.title}\n{section.text}"), entry["id"]
        # a setup's own keys (acceleration_m_s2) are the setup's words, so only our code's paths are kept out
        assert not re.search(r"\b(?:engine|fea|api|docs|library)/", section.text), entry["id"]
    for section in held[len(entries):]:
        assert section.title.startswith("Not yet: ") and "cannot" in section.text
    for among in (None, wing_sections(), repair_sections(), part_sections()):  # a kind's own search does not hold them
        assert not any(s.subject == "supports-loads" for s, _ in find("encastre clamped edge roller symmetry", among=among, limit=10))


REPAIRS_JOINTS = Path(__file__).resolve().parents[2] / "library" / "repairs-joints"


def test_the_shelf_holds_every_repair_and_joint_entry_and_what_cannot_be_stated_yet_and_the_repairs_search_holds_the_entries():
    # ADR-0217: one section per entry and one per gap on the shelf; the entries, not the gaps, in the repair's own search; no number of
    # an entry's example in its section, so a reader takes the project's numbers from the project
    entries = [json.loads(path.read_text(encoding="utf-8")) for path in sorted(REPAIRS_JOINTS.glob("*.json")) if path.name != "not-yet.json"]
    gaps = json.loads((REPAIRS_JOINTS / "not-yet.json").read_text(encoding="utf-8"))["gaps"]
    held = repair_joint_sections()
    assert [s.id for s in held] == [f"repairs-joints:{e['id']}" for e in entries] + [f"repairs-joints:{g['id']}" for g in gaps]
    assert set(held) <= set(shelf_sections()) and "repairs-joints" in SHELF_SUBJECTS
    assert set(repair_entry_sections()) == set(held[:len(entries)]) <= set(repair_sections())
    for section, entry in zip(held, entries):
        assert section.document == "Repair and joint knowledge" and section.subject == "repairs-joints" and section.title == entry["name"]
        for said in (entry["means"], entry["carries"], entry["when"], entry["check"], entry["mistake"]):
            assert said in section.text, (entry["id"], said)
        assert not re.search(r"\b(?:engine|fea|api|docs|library)/|ADR-\d", section.text), entry["id"]
        assert entry["example"]["says"] not in section.text and "Stated on our model by " in section.text, entry["id"]
    for section in held[len(entries):]:
        assert section.title.startswith("Not yet: ") and re.search(r"\bcannot\b|\bnot\b", section.text)
    for among in (None, wing_sections(), part_sections()):  # nor a coupon's, a wing's or a part's own search
        assert not any(s.subject == "repairs-joints" for s, _ in find("scarf doubler cap ply disbond double strap", among=among, limit=10))


FE_EXAMPLES = Path(__file__).resolve().parents[2] / "library" / "fe-examples"


def test_the_shelf_holds_each_published_fe_example_in_words_with_its_setup_and_never_a_result():
    # ADR-0211 amendment 1: one section per example, what it is, what it shows, its supports, loads and analysis and how to check an
    # answer; the result its source states and ours stay in the file (held by fea/tests/test_fe_examples.py), as does the credit
    entries = [json.loads(path.read_text(encoding="utf-8")) for path in sorted(FE_EXAMPLES.glob("*.json"))]
    held = fe_example_sections()
    assert [s.id for s in held] == [f"fe-examples:{e['id']}" for e in entries] and len(held) >= 3
    assert set(held) <= set(shelf_sections()) and "fe-examples" in SHELF_SUBJECTS
    for section, entry in zip(held, entries):
        assert section.document == "Finite element examples" and section.subject == "fe-examples" and section.title == entry["name"]
        for said in (entry["means"], entry["check"], *entry["teaches"]):
            assert said in section.text, (entry["id"], said)
        assert '"supports": ' in section.text and '"materials"' not in section.text and len(section.text) <= MAX_SECTION_CHARS
        assert section.text.endswith("never a project's.") and not NEVER_SHOWN.search(f"{section.title}\n{section.text}"), entry["id"]
        assert not re.search(r"\b(?:engine|fea|api|docs|library)/|ADR-\d|Kraska|MIT\b", section.text), entry["id"]
        shown = section.text.replace(entry["cites"], "")
        for value in (*entry["theirs"]["values"].values(), *entry["ours"]["values"].values()):
            assert f"{value:g}" not in shown and str(value) not in shown, (entry["id"], value)  # no result reaches a reader
        assert entry["cites"] not in section.text and entry["theirs"]["solver"] not in section.text
    for among in (None, wing_sections(), repair_sections(), part_sections()):  # a kind's own search does not hold them
        assert not any(s.subject == "fe-examples" for s, _ in find("tube bend natural frequency own weight I-beam", among=among, limit=10))

