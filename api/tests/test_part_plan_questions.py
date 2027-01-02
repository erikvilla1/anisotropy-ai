"""The part agent's question bank (`tests/assistant-questions/part-agent.json`, ADR-0121, ADR-0171) through the planner, with a model
scripted to answer each question as a good one would. The real-model run asks the bank of the same planner with a real model (its
`part-plans` reader, ADR-0121 amendment 12); here each question's plan, as the model below writes it, goes through
`part_planner.make_part_plan` on the part the question names and the setup it says the page holds, with the setup's own check, and must
come out as the bank's `live.plan` says: its state, its steps' tools in order, the tools it holds and never holds, the walls its steps
draw and the words of its question or its reason. A question of rules or theory (route `part-reference`, ADR-0127 amendment 1) is answered
from our pages and never planned: its sections are pinned by `test_theory.py` and `test_assistant_questions.py`. Nothing here calls a model."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from anisotropy_api import part_planner as pp
from anisotropy_api.main import app

from part_check import PAGES, checker, empty, page_setup, part_map
from test_damage_form import item
from test_part_planner import MATERIAL_ASK, MATERIAL_PLAN, REPAIR_VALUES, TAPE, plan, step
from test_planner import scripted

BANK = Path(__file__).resolve().parents[2] / "tests" / "assistant-questions" / "part-agent.json"
QUESTIONS = json.loads(BANK.read_text(encoding="utf-8"))["questions"]
PLANNED = [q for q in QUESTIONS if q["route"] == "plan"]

WING_LAYUP = step("layup", "Put IM7/8552 [45/-45/0/90]s on every wall", walls=["all"], material="im7-8552", layup="[45/-45/0/90]s")
ROOT = step("hold", "clamp the root at y = 0", edges=["end-y-low"], holds="clamped")
LOWER_SKIN = dict(walls=["W2"], value="0.5", unit="kPa", side="side_a")
PANEL_LAYUP = step("layup", "Lay up IM7/8552 [0/90]2s on all walls", walls=["all"], material="im7-8552", layup="[0/90]2s")
HOLE = "repair a 25 mm hole in the lower skin at x = 200 mm, y = 250 mm, z = -10 mm"
ADHESIVE = "bonded with an adhesive of shear modulus 1000 MPa, 0.1 mm thick, with a shear strength of 30 MPa"
FLUSH = f"{HOLE} with a flush repair of 4 steps 12.5 mm long"
POINT = ("Lay up IM7/8552 [0/90]2s on all walls, clamp the end at x = 0, push the corner at x = 200 mm, y = 80 mm, z = 0 up with 50 N, tell "
         "me how far the point (200, 0, 0) mm moves and solve")
HEIGHTS = ("Lay up IM7/8552 [0/90]2s on all walls, clamp the end at x = 0, pull the end at x = 200 with 2 kN, solve, and give the stresses "
           "at the point (100, 40, 0) mm on the top face (z = +h/2), at z = +h/4 and on the mid-plane")
OFF_PLANE = "Lay up IM7/8552 [0/90]2s on all walls, clamp the end at x = 0 and push up with 50 N at x = 200 mm, y = 80 mm, z = 5 mm"

LISTED_ASK = ("Lay up all walls with [0/90]2s of our tape, E1 = 150 GPa, E2 = 9 GPa, G12 = 5 GPa, nu12 = 0.3, Xt 1800, Xc 1100, Yt 55, Yc 190, "
              "S 85 MPa, 1.2 mm thick in total; clamp the end at x = 0, push the corner at x = 200 mm, y = 80 mm, z = 0 up with 50 N and solve")
LISTED_PLAN = plan(step("material", "of our tape, E1 = 150 GPa, E2 = 9 GPa, G12 = 5 GPa, nu12 = 0.3, Xt 1800, Xc 1100, Yt 55, Yc 190, S 85 MPa",
                        quantities=[*TAPE, *({"what": what, "text": text} for what, text in (("F1t", "Xt 1800"), ("F1c", "Xc 1100"),
                                                                                              ("F2t", "Yt 55"), ("F2c", "Yc 190"), ("F6", "S 85 MPa")))]),
                   *MATERIAL_PLAN["steps"][1:], service=MATERIAL_PLAN["service"])
BOND_LAYUP = "Lay up IM7/8552 [0/90]2s on the base and [0/90]s on the doubler"
BOND_END = "clamp the end at x = 0, pull the end at x = 200 with 2 kN and solve"
BOND_LAYUPS = (step("layup", "Lay up IM7/8552 [0/90]2s on the base", walls=["W1"], material="im7-8552", layup="[0/90]2s"),
               step("layup", "[0/90]s on the doubler", walls=["W2"], material="im7-8552", layup="[0/90]s"))
BOND_PULL = (step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped"),
             step("force", "pull the end at x = 200 with 2 kN", edges=["end-x-high"], value="2", unit="kN", direction="+x"),
             step("solve", "solve"))

# a pull written in inches of a tape stated by its constants (ADR-0171 amendment 31): made-up values
X_LOW = step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped")
PULL_TAPE = ("a carbon tape with E1 = 21 Msi, E2 = 1.4 Msi, G12 = 0.8 Msi, nu12 = 0.3, F1t = 350 ksi, F1c = 200 ksi, F2t = 7 ksi, "
             "F2c = 30 ksi and F6 = 12 ksi")
PULL_US = (f"The panel is {PULL_TAPE}. Lay up [0/45/-45/90]s of it on all walls, each ply 0.006 in thick, clamp the end at x = 0, clamp the "
           "end at x = 200 and pull it 0.12 in along x.")
PULL_ENERGIES = "Its fracture energies are Gft = 480 lbf/in, Gfc = 480 lbf/in, Gmt = 1.6 lbf/in and Gmc = 1.6 lbf/in."
PULL_ASK = "What is the peak load and when does the first damage begin?"
PULL_US_STEPS = (
    step("material", PULL_TAPE, quantities=[{"what": what, "text": f"{what} = {value}"} for what, value in (
        ("E1", "21 Msi"), ("E2", "1.4 Msi"), ("G12", "0.8 Msi"), ("nu12", "0.3"), ("F1t", "350 ksi"), ("F1c", "200 ksi"), ("F2t", "7 ksi"),
        ("F2c", "30 ksi"), ("F6", "12 ksi"))]),
    step("layup", "Lay up [0/45/-45/90]s of it on all walls, each ply 0.006 in thick", walls=["all"], material="stated", layup="[0/45/-45/90]s",
         value="0.006", unit="in"),
    X_LOW,
    step("move", "clamp the end at x = 200 and pull it 0.12 in along x", edges=["end-x-high"], holds="clamped", value="0.12", unit="in",
         direction="+x"),
    step("progressive", "What is the peak load"),
    # two things asked are two answers, as the real model plans them
    step("answer", "What is the peak load", question="What is the peak load?"),
    step("answer", "when does the first damage begin?", question="When does the first damage begin?"))
PULL_FIRST = ("The panel is a glass tape: 41 GPa longitudinal modulus, 10.4 GPa transverse modulus, 4.1 GPa shear modulus, Poisson ra"
              "tio 0.28. Strengths in MPa: 1080 fibre tension, 640 fibre compression, 42 matrix tension, 145 matrix compression, 71 i"
              "n-plane shear. Lay up [45/-45/0]s of it on all walls, each ply 0.2 mm. Fracture energies in kJ/m2: 78 fibre tension, 5"
              "2 fibre compression, 0.4 matrix tension, 1.3 matrix compression. Hold the end at x = 0 and pull the end at x = 200 by "
              "6 mm along x; both ends may contract across the width. What is the peak load?")
PULL_FIRST_VALUES = [{"what": what, "text": text} for what, text in (
    ("E1", "41 GPa longitudinal modulus"), ("E2", "10.4 GPa transverse modulus"), ("G12", "4.1 GPa shear modulus"), ("nu12", "Poisson ratio 0.28"),
    ("F1t", "1080 fibre tension"), ("F1c", "640 fibre compression"), ("F2t", "42 matrix tension"), ("F2c", "145 matrix compression"),
    ("F6", "71 in-plane shear"))]
PULL_FIRST_ENDS = "Hold the end at x = 0 and pull the end at x = 200 by 6 mm along x; both ends may contract across the width"
PULL_FIRST_STEPS = (
    step("material", "The panel is a glass tape: 41 GPa longitudinal modulus", quantities=PULL_FIRST_VALUES),
    step("layup", "Lay up [45/-45/0]s of it on all walls, each ply 0.2 mm", walls=["all"], material="stated", layup="[45/-45/0]s", value="0.2", unit="mm"),
    step("hold", PULL_FIRST_ENDS, edges=["end-x-low"], holds="held", freedoms=["x"]),
    step("move", PULL_FIRST_ENDS, edges=["end-x-high"], holds="held", freedoms=["x"], value="6", unit="mm", direction="+x"),
    step("progressive", "What is the peak load?"), step("answer", "What is the peak load?", question="What is the peak load?"))


def said(**values: str) -> list[dict[str, str]]:
    """Each value a step copies from its sentence, by what it is."""
    return [{"what": what, "text": text} for what, text in values.items()]


def changed(quote: str, *items: dict[str, str], plies: str = "", plies_words: str = "") -> dict:
    """The one step a change to the damaged part shown is stated in (`damage_form`)."""
    return plan(step("change_damaged", quote, walls=["W1"], changes=list(items), plies=plies.split(", ") if plies else [], plies_words=plies_words), service="repair")


# What a good model answers for each question of the bank (none where the server answers before any model is asked).
SHEAR_ASK = ("Clamp the ends at x = 0 and x = 200 and lay the panel up [0/45/-45/90]s of a tape with E1 = 138 GPa, E2 = 9.0 GPa, "
             "G12 = 5.5 GPa, G13 = 5.2 GPa, G23 = 3.2 GPa, nu12 = 0.3, 1.2 mm thick in total; press side A with 2 kPa and solve")
ANSWERS: dict[str, dict | None] = {
    "Put IM7/8552 [45/-45/0/90]s on every wall, clamp the root at y = 0, put 0.5 kPa on the lower skin pushing on its outer side and run "
    "the static check": plan(WING_LAYUP, ROOT, step("pressure", "put 0.5 kPa on the lower skin pushing on its outer side", **LOWER_SKIN),
                             step("solve", "run the static check")),
    "Put IM7/8552 [45/-45/0/90]s on evry wall, clamp the root at y = 0 and run the static chek":
        plan(step("layup", "Put IM7/8552 [45/-45/0/90]s on evry wall", walls=["all"], material="im7-8552", layup="[45/-45/0/90]s"), ROOT,
             step("solve", "run the static chek")),
    "clamp the root and solve": None,
    "make the skins a bit thicker": plan(question="What layup should the skins have?",
                                         unread=[{"quote": "make the skins a bit thicker", "reason": "no_value"}]),
    "can you design the layup for this wing?": plan(step("design", "design the layup for this wing", walls=["all"]), service="layup_design"),
    "can it repair a dent in the upper skin": plan(step("repair", "can it repair a dent in the upper skin", walls=["W1"]), service="repair"),
    "Put IM7/8552 [45/-45/0/90]s on every wall, clamp the root at y = 0, put 0.5 kPa on the lower skin on its outer side, solve and tell "
    "me which wall has the lowest strength ratio": plan(WING_LAYUP, ROOT, step("pressure", "put 0.5 kPa on the lower skin on its outer side",
                                                                               **LOWER_SKIN),
                                                        step("solve", "solve"),
                                                        step("answer", "tell me which wall has the lowest strength ratio",
                                                             question="Which wall has the lowest strength ratio?")),
    "clamp the root at y = 0 and push the tip up with 1 kN": plan(ROOT, step("force", "push the tip up with 1 kN", edges=["end-y-high"], value="1",
                                                                             unit="kN", direction="+z"), service=None),
    "Lay up IM7/8552 [0/90]2s on all walls, clamp the end at x = 0 and pull the end at x = 200 with 450 lbf, then solve":
        plan(PANEL_LAYUP, step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped"),
             step("force", "pull the end at x = 200 with 450 lbf", edges=["end-x-high"], value="450", unit="lbf", direction="+x"),
             step("solve", "then solve")),
    "Encastre the end at x = 0 and apply 2 kN along +x at the end at x = 200":
        plan(step("hold", "Encastre the end at x = 0", edges=["end-x-low"], holds="clamped"),
             step("force", "apply 2 kN along +x at the end at x = 200", edges=["end-x-high"], value="2", unit="kN", direction="+x"), service=None),
    "put 3 psi on W1 pushing on side A": plan(step("pressure", "put 3 psi on W1 pushing on side A", walls=["W1"], value="3", unit="psi",
                                                   side="side_a"), service=None),
    # a point force and points read (ADR-0171 amendment 3): each coordinate copied as the sentence writes it, with its unit
    POINT: plan(PANEL_LAYUP, step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped"),
                step("point_force", "push the corner at x = 200 mm, y = 80 mm, z = 0 up with 50 N", walls=["W1"], at=["200 mm", "80 mm", "0"],
                     value="50", unit="N", direction="+z"),
                step("probe", "tell me how far the point (200, 0, 0) mm moves", walls=["W1"], at=["200 mm", "0 mm", "0 mm"]),
                step("solve", "solve")),
    "how far does the point (7.874, 1.5, 0) in move": plan(step("probe", "how far does the point (7.874, 1.5, 0) in move", walls=["W1"],
                                                                at=["7.874 in", "1.5 in", "0 in"]),
                                                           step("solve", "how far does the point (7.874, 1.5, 0) in move")),
    OFF_PLANE: plan(PANEL_LAYUP, step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped"),
                    step("point_force", "push up with 50 N at x = 200 mm, y = 80 mm, z = 5 mm", walls=["W1"], at=["200 mm", "80 mm", "5 mm"],
                         value="50", unit="N", direction="+z")),
    # a ply material stated by its constants (ADR-0171 amendment 4): each value copied with its label, the layup of it after
    MATERIAL_ASK: MATERIAL_PLAN,
    # a list of strengths that writes one unit after its last value gives each of them that unit (ADR-0171 amendment 13)
    LISTED_ASK: LISTED_PLAN,
    "use a tape with E1 = 150 GPa and E2 = 9 GPa on all the walls": plan(
        question="What are the tape's G12 and nu12, and what layup and thickness should the walls have?",
        unread=[{"quote": "use a tape with E1 = 150 GPa and E2 = 9 GPa on all the walls", "reason": "no_value"}]),
    "use Tsai-Hill": plan(step("criterion", "use Tsai-Hill", criterion="tsai_hill"), service=None),
    "what's the weather tomorrow": plan(service=None, unread=[{"quote": "what's the weather tomorrow", "reason": "not_offered"}]),
    "use Tsai-Hill and solve it again": plan(step("criterion", "use Tsai-Hill", criterion="tsai_hill"), step("solve", "solve it again")),
    "lay up the upper skin with IM7/8552 [0/90]2s": plan(step("layup", "lay up the upper skin with IM7/8552 [0/90]2s", walls=["W1"],
                                                           material="im7-8552", layup="[0/90]2s"), service=None),
    "solve it": plan(step("solve", "solve it")),
    "design the skins and spars to a strength ratio of at least 1.5 with at most 32 plies":
        plan(step("design", "design the skins and spars to a strength ratio of at least 1.5 with at most 32 plies", walls=["W1", "W2", "W3", "W4"],
                  target="1.5", most_plies="32"), service="layup_design"),
    "desing the layup for a safety factor of 1.5, max 24 plies":
        plan(step("design", "desing the layup for a safety factor of 1.5, max 24 plies", most_plies="24"), service="layup_design"),
    "design the skins to a strength ratio of 2 with at most 32 plies":
        plan(step("design", "design the skins to a strength ratio of 2 with at most 32 plies", walls=["W1", "W2"], target="2", most_plies="32"),
             service="layup_design"),
    "make it as light as possible": plan(step("design", "make it as light as possible"), service="layup_design"),
    "design the layup to a strength ratio of 12 with no more than 16 plies, only 0 and 45 degree plies, and tell me which layup it chose":
        plan(step("design", "design the layup to a strength ratio of 12 with no more than 16 plies, only 0 and 45 degree plies", target="12",
                  most_plies="16", angles=["0", "45"]),
             step("answer", "tell me which layup it chose", question="Which layup did it choose?"), service="layup_design"),
    # the repair (ADR-0176): a good model copies each value the sentence writes, by what it is, and plans an answer for no verdict
    f"Put IM7/8552 [45/-45/0/90]s on every wall, clamp the root at y = 0, put 0.5 kPa on the lower skin pushing on its outer side, and {FLUSH}, "
    f"{ADHESIVE}": plan(WING_LAYUP, ROOT, step("pressure", "put 0.5 kPa on the lower skin pushing on its outer side", **LOWER_SKIN),
                        step("repair", f"{FLUSH}, {ADHESIVE}", walls=["W2"], quantities=REPAIR_VALUES), service="repair"),
    FLUSH: plan(step("repair", FLUSH, walls=["W2"], quantities=[v for v in REPAIR_VALUES if v["what"] in ("damage", "at", "steps", "step_length")]),
                service="repair"),
    f"{HOLE} with 4 steps 12.5 mm long, {ADHESIVE}; is the repair strong enough, and what is its margin?":
        plan(step("repair", f"{HOLE} with 4 steps 12.5 mm long, {ADHESIVE}", walls=["W2"], quantities=REPAIR_VALUES),
             step("answer", "is the repair strong enough", question="Is the repair strong enough?"), service="repair"),
    f"{FLUSH.replace('lower skin', 'lower skin from the inside')}, {ADHESIVE}":
        plan(step("repair", f"{FLUSH.replace('lower skin', 'lower skin from the inside')}, {ADHESIVE}", walls=["W2"], side="side_b",
                  quantities=REPAIR_VALUES), service="repair"),
    f"repair a 25 mm hole at the lower skin's weakest place with a flush repair of 4 steps 12.5 mm long, {ADHESIVE}":
        plan(step("repair", f"repair a 25 mm hole at the lower skin's weakest place with a flush repair of 4 steps 12.5 mm long, {ADHESIVE}",
                  walls=["W2"], quantities=[{"what": "at", "text": "the lower skin's weakest place"}]), service="repair"),
    "IM7/8552 [45/-45/0/90]s on every wall, clamp the end at x = 0, 200 N in -z on the other end, solve":
        plan(step("layup", "IM7/8552 [45/-45/0/90]s on every wall", walls=["all"], material="im7-8552", layup="[45/-45/0/90]s"),
             step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped"),
             step("force", "200 N in -z on the other end", edges=["end-x-high"], value="200", unit="N", direction="-z"),
             step("solve", "solve")),
    # a question back names the end by where the file puts it (ADR-0171 amendment 2): 200 here is the sentence's too, mm the file's
    "clamp the end at x = 0 and put 200 N down on the end at x = 200":
        plan(question="Which way is down for the 200 N on the end at x = 200 mm: -y or -z?", service=None),
    # a point's stresses at heights through the thickness (ADR-0198 amendment 4): each height copied as written, read by the server
    HEIGHTS: plan(PANEL_LAYUP, step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped"),
                  step("force", "pull the end at x = 200 with 2 kN", edges=["end-x-high"], value="2", unit="kN", direction="+x"),
                  step("probe", "give the stresses at the point (100, 40, 0) mm on the top face (z = +h/2), at z = +h/4 and on the mid-plane",
                       walls=["W1"], at=["100 mm", "40 mm", "0 mm"],
                       quantities=[{"what": "height", "text": "the top face (z = +h/2)"}, {"what": "height", "text": "z = +h/4"},
                                   {"what": "height", "text": "the mid-plane"}]),
                  step("solve", "solve"),
                  step("answer", "give the stresses at the point (100, 40, 0) mm on the top face (z = +h/2), at z = +h/4 and on the mid-plane",
                       question="What are the stresses at the point (100, 40, 0) mm at those heights?")),
    # how far the values can be trusted (ADR-0189 amendment 2): a study in place of the solve, then the answer
    "Lay up IM7/8552 [0/90]2s on all walls, clamp the end at x = 0, pull the end at x = 200 with 2 kN, solve and tell me how far the values "
    "can be trusted": plan(PANEL_LAYUP, step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped"),
                       step("force", "pull the end at x = 200 with 2 kN", edges=["end-x-high"], value="2", unit="kN", direction="+x"),
                       step("study", "solve and tell me how far the values can be trusted"),
                       step("answer", "tell me how far the values can be trusted", question="How far can I trust the values?")),
    # the same part at several listed total thicknesses (ADR-0171 amendment 7): one cases step in place of the solve
    "Lay up IM7/8552 [0/90]2s on all walls, clamp the end at x = 0, pull the end at x = 200 with 2 kN, and solve it at total thicknesses "
    "of 1, 2 and 4 mm": plan(PANEL_LAYUP, step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped"),
                             step("force", "pull the end at x = 200 with 2 kN", edges=["end-x-high"], value="2", unit="kN", direction="+x"),
                             step("cases", "solve it at total thicknesses of 1, 2 and 4 mm", walls=["all"],
                                  quantities=[{"what": "total_thickness", "text": "total thicknesses of 1, 2 and 4 mm"}])),
    # total thicknesses listed as ratios of a stated size (ADR-0171 amendment 8, ADR-0207): each worked out by code
    "Lay up IM7/8552 [0/90]2s on all walls, clamp the end at x = 0, pull the end at x = 200 with 2 kN, and solve it for a/h = 50, 100 and "
    "200, where a = 200 mm and h is the total thickness": plan(
        PANEL_LAYUP, step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped"),
        step("force", "pull the end at x = 200 with 2 kN", edges=["end-x-high"], value="2", unit="kN", direction="+x"),
        step("cases", "solve it for a/h = 50, 100 and 200, where a = 200 mm and h is the total thickness", walls=["all"],
             quantities=[{"what": "total_thickness", "text": "a/h = 50, 100 and 200"}, {"what": "ratio_size", "text": "a = 200 mm"}])),
    # a simple support is its own hold, never a pin (ADR-0169 amendment 8)
    "Lay up IM7/8552 [0/90]2s on all walls, simply support the ends at x = 0 and x = 200, press the panel with 2 kPa on its side A and solve":
        plan(PANEL_LAYUP, step("hold", "simply support the ends at x = 0 and x = 200", edges=["end-x-low", "end-x-high"], holds="simply supported"),
             step("pressure", "press the panel with 2 kPa on its side A", walls=["W1"], value="2", unit="kPa", side="side_a"),
             step("solve", "solve")),
    "simple supports on all 4 edges": plan(step("hold", "simple supports on all 4 edges", edges=["free-W1"], holds="simply supported"),
                                           service=None),
    # a panel with one round hole (ADR-0171 amendment 6): its hole asked of, it is opened as the open-hole coupon, the rest left to the
    # coupon's assistant; a static check that asks nothing of the hole is planned on the part as before
    "Pull this panel along its length to 50 MPa and give me the stress concentration factor at the hole":
        plan(step("coupon", "Pull this panel along its length"), service=None),
    "whats the peak hoop stress round the hole if i pull it 20 kN along x": plan(step("coupon", "pull it 20 kN along x", direction="+x"), service=None),
    "IM7/8552 [0/90]2s on all walls, clamp the end at x = 0, 2 kN along x on the other end, solve":
        plan(step("layup", "IM7/8552 [0/90]2s on all walls", walls=["all"], material="im7-8552", layup="[0/90]2s"),
             step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped"),
             step("force", "2 kN along x on the other end", edges=["end-x-high"], value="2", unit="kN", direction="+x"),
             step("solve", "solve")),
    # a sine pressure (ADR-0169 amendment 9): the shape is the sentence's word, the value at the middle its number
    "Lay up IM7/8552 [0/90]2s on all walls, simply support every edge and press W1 on side A with 2 kPa at its middle, varying as "
    "sin(pi x/a) sin(pi y/b) to zero at the edges, then solve":
        plan(PANEL_LAYUP, step("hold", "simply support every edge", edges=["free-W1"], holds="simply supported"),
             step("pressure", "press W1 on side A with 2 kPa at its middle, varying as sin(pi x/a) sin(pi y/b) to zero at the edges",
                  walls=["W1"], value="2", unit="kPa", side="side_a", distribution="sine"),
             step("solve", "then solve")),
    # a material's transverse shear moduli, when written (ADR-0168 amendment 3)
    SHEAR_ASK:
        plan(step("hold", "Clamp the ends at x = 0 and x = 200", edges=["end-x-low", "end-x-high"], holds="clamped"),
             step("material", "a tape with E1 = 138 GPa, E2 = 9.0 GPa, G12 = 5.5 GPa, G13 = 5.2 GPa, G23 = 3.2 GPa, nu12 = 0.3",
                  quantities=[{"what": "E1", "text": "E1 = 138 GPa"}, {"what": "E2", "text": "E2 = 9.0 GPa"},
                              {"what": "G12", "text": "G12 = 5.5 GPa"}, {"what": "G13", "text": "G13 = 5.2 GPa"},
                              {"what": "G23", "text": "G23 = 3.2 GPa"}, {"what": "nu12", "text": "nu12 = 0.3"}]),
             step("layup", "lay the panel up [0/45/-45/90]s of a tape", walls=["all"], material="stated", layup="[0/45/-45/90]s",
                  quantities=[{"what": "total_thickness", "text": "1.2 mm thick in total"}]),
             step("pressure", "press side A with 2 kPa", walls=["W1"], value="2", unit="kPa", side="side_a"),
             step("solve", "solve")),
    # two walls bonded face to face (ADR-0171 amendment 9): the adhesive's values copied with their labels, the wall bonded to first
    f"{BOND_LAYUP}, bond the doubler to the base with an adhesive 0.2 mm thick of shear modulus 800 MPa and Poisson's ratio 0.35, {BOND_END}":
        plan(*BOND_LAYUPS, step("bond_walls", "bond the doubler to the base with an adhesive 0.2 mm thick of shear modulus 800 MPa and "
                                "Poisson's ratio 0.35", walls=["W1", "W2"],
                                quantities=[{"what": "adhesive_thickness", "text": "0.2 mm thick"},
                                            {"what": "shear_modulus", "text": "shear modulus 800 MPa"},
                                            {"what": "poisson_ratio", "text": "Poisson's ratio 0.35"}]), *BOND_PULL),
    f"{BOND_LAYUP}, glue the doubler on with a film adhesive: bond line 0.2 mm, G = 800 MPa, nu = 0.35, shear strength 40 MPa and peel "
    f"strength 30 MPa; {BOND_END} and tell me the largest shear stress in the adhesive":
        plan(*BOND_LAYUPS, step("bond_walls", "glue the doubler on with a film adhesive: bond line 0.2 mm, G = 800 MPa, nu = 0.35, shear "
                                "strength 40 MPa and peel strength 30 MPa", walls=["W1", "W2"],
                                quantities=[{"what": "adhesive_thickness", "text": "bond line 0.2 mm"}, {"what": "shear_modulus", "text": "G = 800 MPa"},
                                            {"what": "poisson_ratio", "text": "nu = 0.35"}, {"what": "shear_strength", "text": "shear strength 40 MPa"},
                                            {"what": "peel_strength", "text": "peel strength 30 MPa"}]),
             *BOND_PULL, step("answer", "tell me the largest shear stress in the adhesive",
                              question="What is the largest shear stress in the adhesive?")),
    "bond the doubler to the base with a film adhesive 0.2 mm thick of shear modulus 800 MPa":
        plan(step("bond_walls", "bond the doubler to the base with a film adhesive 0.2 mm thick of shear modulus 800 MPa", walls=["W1", "W2"],
                  quantities=[{"what": "adhesive_thickness", "text": "0.2 mm thick"}, {"what": "shear_modulus", "text": "shear modulus 800 MPa"}]),
             service=None),
    "bond the doubler to the base with adhesive: 0.2 mm, 800 MPa, 0.35":
        plan(step("bond_walls", "bond the doubler to the base with adhesive: 0.2 mm, 800 MPa, 0.35", walls=["W1", "W2"]), service=None),
    f"{BOND_LAYUP}, bond the doubler to the base, {BOND_END}":
        plan(*BOND_LAYUPS, step("bond_walls", "bond the doubler to the base", walls=["W1", "W2"]), *BOND_PULL),
    f"{BOND_LAYUP}, bond the doubler to the base with an adhesive 0.008 in thick, shear modulus 116 ksi, Poisson's ratio 0.35, {BOND_END}":
        plan(*BOND_LAYUPS, step("bond_walls", "bond the doubler to the base with an adhesive 0.008 in thick, shear modulus 116 ksi, Poisson's "
                                "ratio 0.35", walls=["W1", "W2"],
                                quantities=[{"what": "adhesive_thickness", "text": "0.008 in thick"},
                                            {"what": "shear_modulus", "text": "shear modulus 116 ksi"},
                                            {"what": "poisson_ratio", "text": "Poisson's ratio 0.35"}]), *BOND_PULL),
    # the practice loop's general gaps (2026-12-11): a support in the supports library's words, a pressure in bar, a load per width,
    # Tsai-Wu with its interaction term, a counted stack of a woven ply
    "Lay up IM7/8552 [0/90]2s on the panel, its two long edges rest on frames, press side A with 0.3 bar and solve":
        plan(step("layup", "Lay up IM7/8552 [0/90]2s on the panel", walls=["W1"], material="im7-8552", layup="[0/90]2s"),
             step("hold", "its two long edges rest on frames", edges=["end-y-low", "end-y-high"], holds="simply supported"),
             step("pressure", "press side A with 0.3 bar", walls=["W1"], value="0.3", unit="bar", side="side_a"),
             step("solve", "solve")),
    "Lay up IM7/8552 [0/90]2s, clamp the end at x = 0, pull the end at x = 200 with 30 N per mm of width, judge the plies by Tsai-Wu with "
    "the interaction term taken as -0.5, and solve":
        plan(step("layup", "Lay up IM7/8552 [0/90]2s", walls=["W1"], material="im7-8552", layup="[0/90]2s"),
             step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped"),
             step("force", "pull the end at x = 200 with 30 N per mm of width", edges=["end-x-high"], value="30", unit="N/mm",
                  direction="+x"),
             step("criterion", "judge the plies by Tsai-Wu with the interaction term taken as -0.5", criterion="tsai_wu"),
             step("solve", "solve")),
    "judge the plies by Tsai-Wu": plan(step("criterion", "judge the plies by Tsai-Wu", criterion="tsai_wu"), service=None),
    "Lay up the panel with 8 plies of the T650/5320-1 plain weave, all at 0/90, clamp the end at x = 0, pull the end at x = 200 with 2 kN "
    "and solve":
        plan(step("layup", "Lay up the panel with 8 plies of the T650/5320-1 plain weave, all at 0/90", walls=["W1"],
                  material="t650-5320-1-pw", layup="8 plies of the T650/5320-1 plain weave, all at 0/90"),
             step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped"),
             step("force", "pull the end at x = 200 with 2 kN", edges=["end-x-high"], value="2", unit="kN", direction="+x"),
             step("solve", "solve")),
    # buckling asked in words (ADR-0171 amendment 11): a buckling step in place of the solve, and the answer read from it
    "Lay up IM7/8552 [0/90]2s, clamp the end at x = 0, push the end at x = 200 with 2 kN and find the load it buckles at":
        plan(step("layup", "Lay up IM7/8552 [0/90]2s", walls=["W1"], material="im7-8552", layup="[0/90]2s"),
             step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped"),
             step("force", "push the end at x = 200 with 2 kN", edges=["end-x-high"], value="2", unit="kN", direction="-x"),
             step("buckling", "find the load it buckles at"),
             step("answer", "find the load it buckles at", question="At what load does it buckle?")),
    # a point named by a wall's end (ADR-0171 amendment 12): read at the middle of that edge
    "Lay up IM7/8552 [0/90]2s on all walls, clamp the end at x = 0, press the skin with 5 kPa on side A, solve and tell me how far the "
    "free end of the stiffener moves":
        plan(step("layup", "Lay up IM7/8552 [0/90]2s on all walls", walls=["all"], material="im7-8552", layup="[0/90]2s"),
             step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped"),
             step("pressure", "press the skin with 5 kPa on side A", walls=["W1"], value="5", unit="kPa", side="side_a"),
             step("probe", "how far the free end of the stiffener moves", walls=["W2"], edges=["end-x-high"]),
             step("solve", "solve"),
             step("answer", "tell me how far the free end of the stiffener moves", question="How far does the free end of the stiffener move?")),
    # an I beam's walls named by what they do (ADR-0167 amendment 10): the web, and the flanges each drawn in two pieces
    "Lay up IM7/8552 [0/90]2s on the web and [0]4 on the flanges, clamp the end at x = 0, pull the end at x = 200 with 2 kN and solve":
        plan(step("layup", "Lay up IM7/8552 [0/90]2s on the web", walls=["W1"], material="im7-8552", layup="[0/90]2s"),
             step("layup", "[0]4 on the flanges", walls=["W2", "W3", "W4", "W5"], material="im7-8552", layup="[0]4"),
             step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped"),
             step("force", "pull the end at x = 200 with 2 kN", edges=["end-x-high"], value="2", unit="kN", direction="+x"),
             step("solve", "solve")),
    "IM7/8552 [0/90]2s on all walls, clamp x = 0, push the web's free end down with 200 N and solve":
        plan(step("layup", "IM7/8552 [0/90]2s on all walls", walls=["all"], material="im7-8552", layup="[0/90]2s"),
             step("hold", "clamp x = 0", edges=["end-x-low"], holds="clamped"),
             step("force", "push the web's free end down with 200 N", walls=["W1"], edges=["end-x-high"], value="200", unit="N",
                  direction="-z"),
             step("solve", "solve")),
    # a box beam's walls named by what they do (ADR-0167 amendment 11): its skins, and its webs named spars by the file
    "Lay up IM7/8552 [45/-45]2s on the spars and [0/45/-45/90]s on the skins, clamp the end at x = 0, put 1 kN up on the end at x = 400 "
    "and solve":
        plan(step("layup", "Lay up IM7/8552 [45/-45]2s on the spars", walls=["W3", "W4"], material="im7-8552", layup="[45/-45]2s"),
             step("layup", "[0/45/-45/90]s on the skins", walls=["W1", "W2"], material="im7-8552", layup="[0/45/-45/90]s"),
             step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped"),
             step("force", "put 1 kN up on the end at x = 400", edges=["end-x-high"], value="1", unit="kN", direction="+z"),
             step("solve", "solve")),
    "IM7/8552 [0/90]2s everywhere, fix x = 0, press the upper skin with 10 kPa on side A, solve":
        plan(step("layup", "IM7/8552 [0/90]2s everywhere", walls=["all"], material="im7-8552", layup="[0/90]2s"),
             step("hold", "fix x = 0", edges=["end-x-low"], holds="clamped"),
             step("pressure", "press the upper skin with 10 kPa on side A", walls=["W2"], value="10", unit="kPa", side="side_a"),
             step("solve", "solve")),
    # a Z stringer's walls named by what they do (ADR-0167 amendment 15): its web, and its flanges turning opposite ways from it
    "Lay up IM7/8552 [0/90]2s on the web and [0]4 on both flanges, clamp the end at x = 0, pull the end at x = 300 with 3 kN and solve":
        plan(step("layup", "Lay up IM7/8552 [0/90]2s on the web", walls=["W1"], material="im7-8552", layup="[0/90]2s"),
             step("layup", "[0]4 on both flanges", walls=["W2", "W3"], material="im7-8552", layup="[0]4"),
             step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped"),
             step("force", "pull the end at x = 300 with 3 kN", edges=["end-x-high"], value="3", unit="kN", direction="+x"),
             step("solve", "solve")),
    "[45/-45]2s web, [0/90]s flanges, IM7/8552, fix x=0, 500 N down at x=300, solve":
        plan(step("layup", "[45/-45]2s web", walls=["W1"], material="im7-8552", layup="[45/-45]2s"),
             step("layup", "[0/90]s flanges", walls=["W2", "W3"], material="im7-8552", layup="[0/90]s"),
             step("hold", "fix x=0", edges=["end-x-low"], holds="clamped"),
             step("force", "500 N down at x=300", edges=["end-x-high"], value="500", unit="N", direction="-z"),
             step("solve", "solve")),
    # how far the tip moves, read at the free end's middle by the software when the model plans no point (ADR-0171 amendment 15)
    "Lay up IM7/8552 [0/90]2s on all walls, clamp the end at x = 0, push the end at x = 200 down with 200 N and solve: what is the tip "
    "deflection?":
        plan(step("layup", "Lay up IM7/8552 [0/90]2s on all walls", walls=["all"], material="im7-8552", layup="[0/90]2s"),
             step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped"),
             step("force", "push the end at x = 200 down with 200 N", edges=["end-x-high"], value="200", unit="N", direction="-z"),
             step("solve", "solve"),
             step("answer", "what is the tip deflection?", question="What is the tip deflection?")),
    # one end of two alike, taken as the end at the low side and asked nothing (ADR-0171 amendment 15)
    "IM7/8552 [0/90]2s on all walls, fix one end of the beam to the wall, hang 200 N down from the other end and solve":
        plan(step("layup", "IM7/8552 [0/90]2s on all walls", walls=["all"], material="im7-8552", layup="[0/90]2s"),
             step("hold", "fix one end of the beam to the wall", edges=["end-x-low"], holds="clamped"),
             step("force", "hang 200 N down from the other end", edges=["end-x-high"], value="200", unit="N", direction="-z"),
             step("solve", "solve")),
    # a buckling load asked with no size, found on a reference load of 1 of the unit asked (ADR-0171 amendment 16)
    "Lay up IM7/8552 [0/90]2s on all walls, simply support all four edges and compress the panel along x on the end at x = 200: what "
    "running load in N/mm buckles it?":
        plan(step("layup", "Lay up IM7/8552 [0/90]2s on all walls", walls=["all"], material="im7-8552", layup="[0/90]2s"),
             step("hold", "simply support all four edges", edges=["free-W1"], holds="simply supported, free in plane"),
             step("force", "compress the panel along x on the end at x = 200", edges=["end-x-high"], value=None, unit="N/mm",
                  direction="-x"),
             step("force", "compress the panel along x on the end at x = 200", edges=["end-x-low"], value=None, unit="N/mm",
                  direction="+x"),
             step("buckling", "what running load in N/mm buckles it?"),
             step("answer", "what running load in N/mm buckles it?", question="What running load in N/mm buckles it?")),
    # a library material with no shear strength, judged by a criterion named in words: asked for the strength (ADR-0171 amendment 18)
    "Lay [0/90]2s of AS4 PW / 8552S on all walls, clamp the end at x = 0, pull the end at x = 200 with 2 kN and solve. Is it OK by max "
    "stress?":
        plan(step("layup", "Lay [0/90]2s of AS4 PW / 8552S on all walls", walls=["all"], material="as4-8552s-pw", layup="[0/90]2s"),
             step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped"),
             step("force", "pull the end at x = 200 with 2 kN", edges=["end-x-high"], value="2", unit="kN", direction="+x"),
             step("solve", "solve"),
             step("answer", "Is it OK by max stress?", question="Is it OK by max stress?")),
    # an end moment, a fastening said solid, edges held out of plane only, a load at failure found on a reference load and the middle
    # of a panel read (ADR-0171 amendment 19)
    "Lay up IM7/8552 [0/90]2s on all walls, clamp the end at x = 0, and a pure bending moment of 20 in-lb at the end at x = 200 bends "
    "the panel out of its plane: solve":
        plan(step("layup", "Lay up IM7/8552 [0/90]2s on all walls", walls=["all"], material="im7-8552", layup="[0/90]2s"),
             step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped"),
             step("moment", "a pure bending moment of 20 in-lb at the end at x = 200", edges=["end-x-high"], value="20", unit="in-lb",
                  direction="+y"),
             step("solve", "solve")),
    "Lay up IM7/8552 [0/90]2s on all walls; the panel is bolted solidly along the end at x = 0 and 50 N pushes the end at x = 200 "
    "down: solve":
        plan(step("layup", "Lay up IM7/8552 [0/90]2s on all walls", walls=["all"], material="im7-8552", layup="[0/90]2s"),
             step("hold", "bolted solidly along the end at x = 0", edges=["end-x-low"], holds="clamped"),
             step("force", "50 N pushes the end at x = 200 down", edges=["end-x-high"], value="50", unit="N", direction="-z"),
             step("solve", "solve")),
    "Lay up IM7/8552 [0/90]2s on all walls, all four edges simply supported, out-of-plane only, 10 kPa on side A, and solve":
        plan(step("layup", "Lay up IM7/8552 [0/90]2s on all walls", walls=["all"], material="im7-8552", layup="[0/90]2s"),
             step("hold", "all four edges simply supported, out-of-plane only", edges=["free-W1"],
                  holds="simply supported, free in plane"),
             step("pressure", "10 kPa on side A", walls=["W1"], value="10", unit="kPa", side="side_a"),
             step("solve", "solve")),
    # a simple support free in the wall's plane, named in words (ADR-0169 amendment 18)
    "Lay up IM7/8552 [0/90]2s on all walls; the four edges are simply supported but free to slide in the plane. Put 5 kPa on side A "
    "and solve: what is the centre deflection?":
        plan(step("layup", "Lay up IM7/8552 [0/90]2s on all walls", walls=["all"], material="im7-8552", layup="[0/90]2s"),
             step("hold", "the four edges are simply supported but free to slide in the plane", edges=["free-W1"],
                  holds="simply supported, free in plane"),
             step("pressure", "Put 5 kPa on side A", walls=["W1"], value="5", unit="kPa", side="side_a"),
             step("solve", "solve"),
             step("answer", "what is the centre deflection?", question="What is the centre deflection?")),
    "Lay up IM7/8552 [0/90]2s on all walls and clamp the end at x = 0. I don't have a load yet: at what total pull along x on the "
    "end at x = 200 does the first ply fail?":
        plan(step("layup", "Lay up IM7/8552 [0/90]2s on all walls", walls=["all"], material="im7-8552", layup="[0/90]2s"),
             step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped"),
             step("force", "total pull along x on the end at x = 200", edges=["end-x-high"], value=None, unit=None, direction="+x"),
             step("solve", "does the first ply fail?"),
             step("answer", "at what total pull along x on the end at x = 200 does the first ply fail?",
                  question="At what total pull along x on the end at x = 200 does the first ply fail?")),
    "Lay up IM7/8552 [0/90]2s on all walls, simply support all four edges, put 10 kPa on side A and solve: what is the centre "
    "deflection?":
        plan(step("layup", "Lay up IM7/8552 [0/90]2s on all walls", walls=["all"], material="im7-8552", layup="[0/90]2s"),
             step("hold", "simply support all four edges", edges=["free-W1"], holds="simply supported"),
             step("pressure", "put 10 kPa on side A", walls=["W1"], value="10", unit="kPa", side="side_a"),
             step("solve", "solve"),
             step("answer", "what is the centre deflection?", question="What is the centre deflection?")),
    # a rib held at its spar holes' bores, along its own lower edge, and 0 degrees along its chord (ADR-0171 amendment 20)
    "Lay up IM7/8552 [0/45/-45/90]2s on the rib with 0 deg along the chord, clamp the rib at both spar holes, put 2 kPa on side A and "
    "solve":
        plan(step("layup", "Lay up IM7/8552 [0/45/-45/90]2s on the rib with 0 deg along the chord", walls=["W1"], material="im7-8552",
                  layup="[0/45/-45/90]2s", zero_degrees="axis-1"),
             step("hold", "clamp the rib at both spar holes", edges=["hole-W1-H1", "hole-W1-H3"], holds="clamped"),
             step("pressure", "put 2 kPa on side A", walls=["W1"], value="2", unit="kPa", side="side_a"),
             step("solve", "solve")),
    "Lay up IM7/8552 [0/90]2s on the rib, pin it at the front spar hole, clamp the lower edge, put 1 kPa on side A and solve":
        plan(step("layup", "Lay up IM7/8552 [0/90]2s on the rib", walls=["W1"], material="im7-8552", layup="[0/90]2s"),
             step("hold", "pin it at the front spar hole", edges=["hole-W1-H1"], holds="pinned"),
             step("hold", "clamp the lower edge", edges=["edge-W1-E2"], holds="clamped"),
             step("pressure", "put 1 kPa on side A", walls=["W1"], value="1", unit="kPa", side="side_a"),
             step("solve", "solve")),
    "The rib is bolted solidly to two spars through its 18 mm holes. Lay up IM7/8552 [0/90]2s on the rib, push its trailing edge "
    "down with 20 N and solve":
        plan(step("layup", "Lay up IM7/8552 [0/90]2s on the rib", walls=["W1"], material="im7-8552", layup="[0/90]2s"),
             step("hold", "bolted solidly to two spars through its 18 mm holes", edges=["hole-W1-H1", "hole-W1-H3"], holds="clamped"),
             step("force", "push its trailing edge down with 20 N", edges=["end-x-high"], value="20", unit="N", direction="-z"),
             step("solve", "solve")),
    # a part held nowhere, pulled from both ends: no support, held only against moving as a whole (ADR-0169 amendment 17)
    "Lay up IM7/8552 [0/90]2s on all walls; fittings pull the panel from both ends along x with 3 kN each, nothing else holds it: solve":
        plan(step("layup", "Lay up IM7/8552 [0/90]2s on all walls", walls=["all"], material="im7-8552", layup="[0/90]2s"),
             step("force", "fittings pull the panel from both ends along x with 3 kN each", edges=["end-x-low"], value="3", unit="kN",
                  direction="-x"),
             step("force", "fittings pull the panel from both ends along x with 3 kN each", edges=["end-x-high"], value="3", unit="kN",
                  direction="+x"),
             step("solve", "solve")),
    "Lay up IM7/8552 [0/90]2s on the panel and clamp its end at x = 0 mm; a 0.25 kg gauge is bonded at the middle of the end at x = 200 mm, "
    "and a shock of 12 g acts normal to the panel, its own mass included: solve":
        plan(step("layup", "Lay up IM7/8552 [0/90]2s on the panel", walls=["W1"], material="im7-8552", layup="[0/90]2s"),
             step("hold", "clamp its end at x = 0 mm", edges=["end-x-low"], holds="clamped"),
             step("acceleration", "a shock of 12 g acts normal to the panel, its own mass included", walls=["W1"], value="12", unit="g",
                  direction="-z", quantities=[{"what": "mass", "text": "0.25 kg"}], edges=["end-x-high"]),
             step("solve", "solve")),
    "Lay up IM7/8552 [0/90]2s on the panel, clamp its end at x = 0 mm and hang 3 kg from its corner at x = 200 mm, y = 80 mm: solve":
        plan(step("layup", "Lay up IM7/8552 [0/90]2s on the panel", walls=["W1"], material="im7-8552", layup="[0/90]2s"),
             step("hold", "clamp its end at x = 0 mm", edges=["end-x-low"], holds="clamped"),
             step("point_force", "hang 3 kg from its corner at x = 200 mm, y = 80 mm", walls=["W1"], at=["200 mm", "80 mm", "0"],
                  value="3", unit="kg", direction="-z"),
             step("solve", "solve")),
    "Lay up IM7/8552 [0/90]2s on the panel with B-basis allowables, clamp its end at x = 0 mm and pull its end at x = 200 mm with 2 kN: solve":
        plan(step("layup", "Lay up IM7/8552 [0/90]2s on the panel", walls=["W1"], material="im7-8552", layup="[0/90]2s"),
             step("hold", "clamp its end at x = 0 mm", edges=["end-x-low"], holds="clamped"),
             step("force", "pull its end at x = 200 mm with 2 kN", edges=["end-x-high"], value="2", unit="kN", direction="+x"),
             step("solve", "solve"), unread=[{"quote": "with B-basis allowables", "reason": "not_offered"}]),
    "Lay up IM7/8552 [0/90]2s on the panel with 0,15 mm plies, clamp its end at x = 0 mm and pull its end at x = 200 mm with 2,5 kN: solve":
        plan(step("layup", "Lay up IM7/8552 [0/90]2s on the panel with 0.15 mm plies", walls=["W1"], material="im7-8552", layup="[0/90]2s",
                  value="0.15", unit="mm"),
             step("hold", "clamp its end at x = 0 mm", edges=["end-x-low"], holds="clamped"),
             step("force", "pull its end at x = 200 mm with 2.5 kN", edges=["end-x-high"], value="2.5", unit="kN", direction="+x"),
             step("solve", "solve")),
    # sides built in but free to slide in the plane: held along the normal and against the turns across it, never the turn about the
    # normal, which a thin wall has not (ADR-0171 amendment 24)
    "Lay up IM7/8552 [0/90]2s on all walls; the ends at x = 0 and x = 200 are simply supported, free in plane, and the sides at y = 0 "
    "and y = 80 are built in against rotation but free to slide in the plane. Compress the panel along x on both ends: what running "
    "load in N/mm buckles it?":
        plan(step("layup", "Lay up IM7/8552 [0/90]2s on all walls", walls=["all"], material="im7-8552", layup="[0/90]2s"),
             step("hold", "the ends at x = 0 and x = 200 are simply supported, free in plane", edges=["end-x-low", "end-x-high"],
                  holds="simply supported, free in plane"),
             step("hold", "the sides at y = 0 and y = 80 are built in against rotation but free to slide in the plane",
                  edges=["end-y-low", "end-y-high"], holds="held", freedoms=["z", "rx", "ry"]),
             step("force", "Compress the panel along x on both ends", edges=["end-x-high"], value=None, unit="N/mm", direction="-x"),
             step("force", "Compress the panel along x on both ends", edges=["end-x-low"], value=None, unit="N/mm", direction="+x"),
             step("buckling", "what running load in N/mm buckles it?"),
             step("answer", "what running load in N/mm buckles it?", question="What running load in N/mm buckles it?")),
    # a mixed fraction is one number, and N/mm² a pressure (ADR-0139 amendment 9)
    "Lay up IM7/8552 [0/90]2s on all walls, clamp the end at x = 0, pull the end at x = 200 with 1 1/2 kip and run the static check":
        plan(step("layup", "Lay up IM7/8552 [0/90]2s on all walls", walls=["all"], material="im7-8552", layup="[0/90]2s"),
             step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped"),
             step("force", "pull the end at x = 200 with 1.5 kip", edges=["end-x-high"], value="1.5", unit="kip", direction="+x"),
             step("solve", "run the static check")),
    "Lay up IM7/8552 [0/90]2s on all walls, clamp the end at x = 0, put 0.02 N/mm² on W1 pushing on side A and solve":
        plan(step("layup", "Lay up IM7/8552 [0/90]2s on all walls", walls=["all"], material="im7-8552", layup="[0/90]2s"),
             step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped"),
             step("pressure", "put 0.02 N/mm² on W1 pushing on side A", walls=["W1"], value="0.02", unit="N/mm²", side="side_a"),
             step("solve", "solve")),
    "Lay up all walls with IM7/8552 [0/90]2s, clamp the end at x = 0, put 50 N along -z on the corner at x = 200 mm, y = 80 mm, z = 0 "
    "and solve":
        plan(step("layup", "Lay up all walls with IM7/8552 [0/90]2s", walls=["all"], material="im7-8552", layup="[0/90]2s"),
             step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped"),
             step("point_force", "put 50 N along -z on the corner at x = 200 mm, y = 80 mm, z = 0", walls=["W1"],
                  at=["200 mm", "80 mm", "0"], value="50", unit="N", direction="-z"),
             step("solve", "solve")),
    "make W1 thinner": plan(question="How much thinner should W1 be, as a total thickness or as plies to take out?"),
    # an edge named by its length is held to that length (ADR-0171 amendment 30)
    "Lay up all walls with IM7/8552 [0/90]2s, clamp it along one of its 80 mm ends, put 50 N along -z on the other end and solve":
        plan(step("layup", "Lay up all walls with IM7/8552 [0/90]2s", walls=["all"], material="im7-8552", layup="[0/90]2s"),
             step("hold", "clamp it along one of its 80 mm ends", edges=["end-x-low"], holds="clamped"),
             step("force", "put 50 N along -z on the other end", edges=["end-x-high"], value="50", unit="N", direction="-z"),
             step("solve", "solve")),
    # a part pulled to failure (ADR-0171 amendment 31): a move step states the support that moves, a progressive step follows the plies
    # to failure in place of the solve, and no step copies a fracture energy: the server reads them from the sentence
    f"{PANEL_LAYUP['quote']}, clamp the end at x = 0, clamp the end at x = 200 and pull it 3 mm along x, then find the ultimate load and "
    "the load at first damage":
        plan(PANEL_LAYUP, X_LOW, step("move", "clamp the end at x = 200 and pull it 3 mm along x", edges=["end-x-high"], holds="clamped",
                                      value="3", unit="mm", direction="+x"),
             step("progressive", "find the ultimate load and the load at first damage"),
             step("answer", "find the ultimate load", question="What is the ultimate load?"),
             step("answer", "the load at first damage", question="What is the load at first damage?")),
    f"{PULL_US} {PULL_ENERGIES} {PULL_ASK}": plan(*PULL_US_STEPS),
    f"{PULL_US} {PULL_ASK}": plan(*PULL_US_STEPS),
    f"{PANEL_LAYUP['quote']}, clamp the end at x = 0, pull the end at x = 200 with 2 kN and follow the plies to failure: what is the "
    "ultimate load?":
        plan(PANEL_LAYUP, X_LOW, step("force", "pull the end at x = 200 with 2 kN", edges=["end-x-high"], value="2", unit="kN", direction="+x"),
             step("progressive", "follow the plies to failure"),
             step("answer", "what is the ultimate load?", question="What is the ultimate load?")),
    "IM7/8552 [0/90]2s on all walls; encastre the end at x = 0; displace the end at x = 200 by 2.5 mm in +x, held along x only so the "
    "width is free to contract; progressive failure, give the load-displacement curve":
        plan(step("layup", "IM7/8552 [0/90]2s on all walls", walls=["all"], material="im7-8552", layup="[0/90]2s"),
             step("hold", "encastre the end at x = 0", edges=["end-x-low"], holds="clamped"),
             step("move", "displace the end at x = 200 by 2.5 mm in +x, held along x only so the width is free to contract",
                  edges=["end-x-high"], holds="held", freedoms=["x"], value="2.5", unit="mm", direction="+x"),
             step("progressive", "progressive failure, give the load-displacement curve"),
             step("answer", "give the load-displacement curve", question="What is the load-displacement curve?")),
    f"{PANEL_LAYUP['quote']}, clamp the end at x = 0, clamp the end at x = 200 and move it 1 mm along x, then solve":
        plan(PANEL_LAYUP, X_LOW, step("move", "clamp the end at x = 200 and move it 1 mm along x", edges=["end-x-high"], holds="clamped",
                                      value="1", unit="mm", direction="+x"),
             step("solve", "then solve")),
    "0.15 in pull to failure on the end at x = 200, clamped there, other end at x = 0 clamped, [0/90]2s IM7/8552 on all walls, peak load "
    "in lbf?":
        plan(step("layup", "[0/90]2s IM7/8552 on all walls", walls=["all"], material="im7-8552", layup="[0/90]2s"),
             step("hold", "other end at x = 0 clamped", edges=["end-x-low"], holds="clamped"),
             step("move", "0.15 in pull to failure on the end at x = 200, clamped there", edges=["end-x-high"], holds="clamped", value="0.15",
                  unit="in", direction="+x"),
             step("progressive", "pull to failure"),
             step("answer", "peak load in lbf?", question="What is the peak load in lbf?")),
    # a damaged part (ADR-0237): where, how wide and how deep, what is stated of the patch, and a change of what the page last ran
    "This panel is IM7/8552 [45/-45/0/90]2s, clamped at x = 0 and pulled at the other end. A dropped tool damaged it 20 mm across and 5 "
    "plies deep from side A at x = 100 mm, y = 40 mm. How much load can it still carry, and what step patch would you suggest?":
        plan(step("layup", "This panel is IM7/8552 [45/-45/0/90]2s", walls=["all"], material="im7-8552", layup="[45/-45/0/90]2s"),
             step("hold", "clamped at x = 0", edges=["end-x-low"], holds="clamped"),
             step("force", "pulled at the other end", edges=["end-x-high"], direction="+x", unit="N"),
             step("damage", "A dropped tool damaged it 20 mm across and 5 plies deep from side A at x = 100 mm, y = 40 mm", walls=["W1"], side="side_a",
                  quantities=said(damage="20 mm across", at="x = 100 mm, y = 40 mm", depth="5 plies deep")), service="repair"),
    "im7-8552 [0/45/90/-45]2s all over, clamped at x=0, pulled with 10,000 lbf at the other end. theres a 0.75 in hole of battle damage at "
    "x = 4 in, y = 1.5 in. what can it carry as it is, no patch":
        plan(step("layup", "im7-8552 [0/45/90/-45]2s all over", walls=["all"], material="im7-8552", layup="[0/45/90/-45]2s"),
             step("hold", "clamped at x=0", edges=["end-x-low"], holds="clamped"),
             step("force", "pulled with 10,000 lbf at the other end", edges=["end-x-high"], direction="+x", value="10,000", unit="lbf"),
             step("damage", "theres a 0.75 in hole of battle damage at x = 4 in, y = 1.5 in", walls=["W1"],
                  quantities=said(damage="0.75 in", at="x = 4 in, y = 1.5 in")), service="repair"),
    "something hit it and there is a dent, how much load can it still take?":
        plan(step("damage", "something hit it and there is a dent, how much load can it still take?", walls=["W1"]), service="repair"),
    "There is a burn 1 inch wide in the middle of the panel, right through. Work out a step patch 60 mm across for it":
        plan(step("damage", "There is a burn 1 inch wide in the middle of the panel, right through", walls=["W1"],
                  quantities=said(damage="1 inch wide", at="in the middle of the panel", depth="right through", patch_width="60 mm across")), service="repair"),
    "use 2 steps": changed("use 2 steps", item("steps", "2 steps", "2 steps")),
    "try it with FM 73 and make every step 5 mm long":
        changed("try it with FM 73 and make every step 5 mm long", item("adhesive", "FM 73", "FM 73"), item("step_length", "5 mm", "every step 5 mm long")),
    "what if the damage was 30 mm wide and went right through":
        changed("what if the damage was 30 mm wide and went right through", item("damage_width", "30 mm", "30 mm wide"), item("damage_depth", "through", "went right through")),
    PULL_FIRST: plan(*PULL_FIRST_STEPS),
    "Add two more 45 degree plies, one on each face, and change the material to AS4/8552 with 0.19 mm plies. Then work out what the damaged panel carries now":
        changed("Add two more 45 degree plies, one on each face, and change the material to AS4/8552 with 0.19 mm plies", item("material", "as4-8552", "AS4/8552"),
                item("ply_thickness", "0.19 mm", "0.19 mm plies"), plies="new 45, 1-16, new 45", plies_words="Add two more 45 degree plies, one on each face"),
    "could we try AS4/8552 instead?": changed("could we try AS4/8552 instead?", item("material", "as4-8552", "AS4/8552")),
    "put another pair of 45s on it": changed("put another pair of 45s on it", plies="new 45, 1-16, new 45", plies_words="another pair of 45s"),
    "The hole is 30 mm across now, not 24 mm.": changed("The hole is 30 mm across now, not 24 mm", item("damage_width", "30 mm", "30 mm across")),
    "Add two more 45 degree plies, one on each face. Work the damaged panel and its patch again.":
        changed("Add two more 45 degree plies, one on each face", plies="new 45, 1-16, new 45", plies_words="Add two more 45 degree plies, one on each face"),
    "The damage goes through all but the last 5 plies now.":
        changed("The damage goes through all but the last 5 plies now", item("damage_depth", "11 plies", "through all but the last 5 plies", "16 - 5")),
    "The damage reaches 18 mm from its middle in every direction.":
        changed("The damage reaches 18 mm from its middle in every direction", item("damage_width", "36 mm", "reaches 18 mm from its middle in every direction", "2 * 18 mm")),
    "Make it 40 mm across.": changed("Make it 40 mm across", item("damage_width", "40 mm", "40 mm across")),
    "Lay the panel up again in IM7/8552 with two plies at 45, four at 0 and two at 45, then work the damaged panel again.":
        changed("Lay the panel up again in IM7/8552 with two plies at 45, four at 0 and two at 45", item("material", "im7-8552", "IM7/8552"),
                plies="new 45, new 45, new 0, new 0, new 0, new 0, new 45, new 45", plies_words="two plies at 45, four at 0 and two at 45"),
    "The damage is 1.4 deep now.": changed("The damage is 1.4 deep now", item("damage_depth", "1.4 mm", "1.4 deep")),
    "The damage sits 70 mm from the row of rivets now.":
        changed("The damage sits 70 mm from the row of rivets now", item("damage_x", "70 mm", "70 mm from the row of rivets", "", "end-x-low")),
    "Make the damage 25 % wider.": changed("Make the damage 25 % wider", item("damage_width", "30 mm", "25 % wider", "24 mm * (1 + 25 %)")),
    "Plies 1 to 7 are cut now.": changed("Plies 1 to 7 are cut now", item("damage_depth", "7 plies", "Plies 1 to 7")),
    "Turn the 90 degree plies to 45, then work the damaged panel again.":
        changed("Turn the 90 degree plies to 45", plies="1-3, 4=45, 5-7, 8=45, 9=45, 10-12, 13=45, 14-16", plies_words="Turn the 90 degree plies to 45"),
    "Make the panel AS4/8552 without changing how thick each ply is, then work the damaged panel again.":
        changed("Make the panel AS4/8552 without changing how thick each ply is", item("material", "as4-8552", "AS4/8552"),
                item("ply_thickness", "0.18288 mm", "without changing how thick each ply is")),
    "Take the two middle plies out and work it again.":
        changed("Take the two middle plies out", plies="1-7, 10-16", plies_words="Take the two middle plies out"),
    "The cut-out runs from 85 mm to 121 mm from the clamped end now.":
        changed("The cut-out runs from 85 mm to 121 mm from the clamped end now", item("damage_width", "36 mm", "from 85 mm to 121 mm from the clamped end", "121 mm - 85 mm"),
                item("damage_x", "103 mm", "from 85 mm to 121 mm from the clamped end", "(85 mm + 121 mm) / 2", "end-x-low")),
    "The damage sits 28 mm past the 10 mm hole.":
        changed("The damage sits 28 mm past the 10 mm hole", item("damage_x", "78 mm", "28 mm past the 10 mm hole", "50 mm + 28 mm", "hole-W1-H1")),
    "Switch the panel to AS4/8552, 3.04 mm thick in total.":
        changed("Switch the panel to AS4/8552, 3.04 mm thick in total", item("material", "as4-8552", "AS4/8552"),
                item("ply_thickness", "0.19 mm", "3.04 mm thick in total", "3.04 mm / 16")),
    "Drop one of the 0 degree plies.": changed("Drop one of the 0 degree plies", plies="1, 2, 4-16", plies_words="Drop one of the 0 degree plies"),
}


def test_every_question_of_the_bank_has_its_answer_here_and_names_a_part_of_the_fixtures():
    assert [q["ask"] for q in PLANNED] == list(ANSWERS)
    assert all(q["page"] == "part" and (q["live"]["plan"] and q["live"]["judge"]) for q in PLANNED)
    for q in QUESTIONS:  # every other question is answered from our pages, with the sections it finds, and goes to no planner
        if q["route"] != "plan":
            assert q["route"] == "part-reference" and q["answer"]["kind"] == "reference" and q["sections"] and "live" not in q, q["ask"]
    assert {q["part"] for q in QUESTIONS} == {"product-wing", "skin-panel-surface", "open-hole-panel-surface", "doubler-on-plate-surfaces",
                                           "stiffened-skin-surfaces", "i-beam-surfaces", "wing-box-surfaces", "z-stringer-surfaces",
                                           "airfoil-rib-holes"}
    for q in QUESTIONS:  # a setup named is one a plan's approval left on that same part
        if "setup" in q:
            page = json.loads((PAGES / f"{q['setup']}.json").read_text(encoding="utf-8"))
            assert page["read"]["map"] == part_map(q["part"]), q["ask"]


@pytest.mark.parametrize("question", PLANNED, ids=[q["ask"][:60] for q in PLANNED])
def test_each_question_is_planned_as_its_bank_says(question, monkeypatch):
    answer = ANSWERS[question["ask"]]
    monkeypatch.setattr(app.state, "assistant", None, raising=False)  # the app has not started here: `scripted` sets it
    model = scripted(monkeypatch, *([answer, answer] if answer is not None else []))
    damaged = json.loads((PAGES / f"{question['setup']}.json").read_text(encoding="utf-8"))["asked"] if question.get("damaged") else None
    offer = pp.read_offer(part_map(question["part"]), page_setup(question["setup"]) if "setup" in question else empty(), damaged)
    made = pp.make_part_plan(app.state.assistant, question["ask"], offer, checker, [])
    want = question["live"]["plan"]
    states = want["state"] if isinstance(want["state"], list) else [want["state"]]
    assert made.state in states, (made.state, made.reason, made.question)
    tools = [s["tool"] for s in made.steps]
    if "tools" in want and made.state == "proposed":
        assert tools == want["tools"]
    for tool in want.get("has", []):
        assert tool in tools
    for tool in want.get("never", []):
        assert tool not in tools
    drawn = {wall for s in made.steps for wall in s.get("regions") or []}
    assert set(want.get("regions", [])) <= drawn
    if made.state == "question":
        assert made.question.rstrip().endswith("?"), "a question back ends on its question (plan-faults.ts)"
    words = f"{made.reason or ''}\n{made.question or ''}".lower()
    assert [w for w in want.get("says", []) if w.lower() not in words] == []
    if answer is None:
        assert model.asked == [], "the server answers before any model is asked"
    elif made.state == "refused" and want.get("says"):
        # a point the sentence writes off its wall is the sentence's own: asked once more with the check's words, a good model writes it
        # again, and the plan is refused in those words
        assert len(model.asked) == 2, "refused in the setup check's words after the one more try"
    if made.state == "proposed":
        assert all(s["state"] == "planned" for s in made.steps) and len(made.steps) <= 12
