"""Writes tests/fixtures/verification/exam-*.json, the Verification agent's exam (ADR-0221): made-up parts, each with one fault
planted in its model, that the agent's checks must find, and sound ones it must not fault.

Each case is two models of one made-up part. The `truth` is what the engineer's target comes from: it is solved here, and one of its
values, rounded to three figures, is the number the engineer's sentence states. The `model` is what the engineer set up, with one
thing planted: a load in another unit, a support left off (the part still held), a mesh too coarse to carry the value, a direction counted the other way,
a stack laid the other way round, or nothing. The model is solved as a part's job solves it (`part_settle.settle`, then its standing,
`part_standing.standing_of`), and where a round's one step is a mesh study, solved again as that step would (`part_mesh_study.study`).
A file holds the sentence, the model's map, setup and result, the result after each step, and what the planted fault is, in words.
What the agent must answer is held by api/tests/test_verification_exam.py, not here: this file makes no verdict.

No part here is a published problem or a customer's: the sizes and loads are round numbers chosen for this file.

Run from the repository root, with the fea environment synced (and its mesher's libraries installed):

    uv run --project fea python scripts/make-verification-exam-fixtures.py
"""
from __future__ import annotations

import copy
import json
import sys
import tempfile
from pathlib import Path

from anisotropy_fea.drawn_part import draw_part, read_drawn_part
from anisotropy_fea.part_map import read_part
from anisotropy_fea.part_mesh_study import study
from anisotropy_fea.part_settle import settle
from anisotropy_fea.part_standing import standing_of

OUT = Path("tests/fixtures/verification")
LBF = 4.4482216152605  # newtons in a pound-force


def plies(angles: list[float], thickness_mm: float = 0.18288) -> list[dict]:
    return [{"material": "im7-8552", "angle_degrees": float(a), "thickness_mm": thickness_mm} for a in angles]


CROSS = [0, 90, 0, 90, 90, 0, 90, 0]
TURNED = [90, 0, 90, 0, 0, 90, 0, 90]
QUASI = [45, -45, 0, 90, 90, 0, -45, 45]

# A strip 240 mm long and 60 mm wide, x across the width and y along the length: clamped along its y = 0 edge (E1), loaded along its
# y = 240 edge (E3), read at the middle of that edge (P1).
STRIP = {"schema": "anisotropy.drawn-part.v1", "panel": {"length_mm": 240.0, "width_mm": 60.0}, "holes": []}
# A panel 200 mm long and 100 mm wide with a 24 mm hole at its middle: clamped along y = 0, pulled along y = 200, read 4 mm from the
# hole's edge (P1).
HOLED = {"schema": "anisotropy.drawn-part.v1", "panel": {"length_mm": 200.0, "width_mm": 100.0},
         "holes": [{"diameter_mm": 24.0, "at_mm": [50.0, 100.0]}]}


def strip(angles=CROSS, force_z=-0.5, supports=None, loads=None, probes=None) -> dict:
    return {"schema": "anisotropy.part-setup.v1",
            "regions": [{"id": "R1", "walls": ["W1"], "plies": plies(angles), "zero_degrees": [0.0, 1.0, 0.0]}],
            "supports": supports or [{"id": "S1", "on": [{"edge": "E1", "wall": "W1"}], "holds": "clamped"}],
            "loads": loads or [{"id": "L1", "is": "edge force", "on": [{"edge": "E3", "wall": "W1"}], "force_N": [0.0, 0.0, force_z]}],
            "probes": probes or [{"id": "P1", "wall": "W1", "at_mm": [30.0, 240.0, 0.0], "name": "Tip"}]}


PRESSED = [{"id": "L1", "is": "pressure", "on": ["W1"], "pressure_kPa": 0.05, "pushes_on": "side_a"}]
MIDDLE = [{"id": "P1", "wall": "W1", "at_mm": [30.0, 120.0, 0.0], "name": "Middle"}]
CLAMPED = {"id": "S1", "on": [{"edge": "E1", "wall": "W1"}], "holds": "clamped"}
PROPPED = {"id": "S2", "on": [{"edge": "E3", "wall": "W1"}], "holds": "held", "freedoms": ["z"]}


def holed(force_y=4000.0) -> dict:
    return {"schema": "anisotropy.part-setup.v1",
            "regions": [{"id": "R1", "walls": ["W1"], "plies": plies(QUASI), "zero_degrees": [0.0, 1.0, 0.0]}],
            "supports": [{"id": "S1", "on": [{"edge": "E1", "wall": "W1"}], "holds": "clamped"}],
            "loads": [{"id": "L1", "is": "edge force", "on": [{"edge": "E3", "wall": "W1"}], "force_N": [0.0, force_y, 0.0]}],
            "probes": [{"id": "P1", "wall": "W1", "at_mm": [66.0, 100.0, 0.0], "name": "Beside the hole"}]}


def three(value: float) -> str:
    """A value as an engineer would write it from a report: three figures, no exponent."""
    return f"{float(f'{value:.3g}'):g}"


def tip(result: dict) -> float:
    return abs(result["probes"][0]["displacement_mm"][2])


def largest(result: dict) -> float:
    return result["displacement"]["largest_mm"]


def ply_stress(result: dict, ply: int, face: str, component: int) -> float:
    found = next(p for p in result["probes"][0]["plies"] if p["ply"] == ply)
    return next(f for f in found["faces"] if f["face"] == face)["stress_MPa"][component]


def target(quantity: str, at: str, value: str, tolerance: str | None, source: str, quote: str, ply: int | None = None,
           face: str | None = None) -> dict:
    return {"quantity": quantity, "at": at, "ply": ply, "face": face, "value": value, "tolerance": tolerance, "source": source, "quote": quote}


def reading(targets: list[dict], article: list[tuple[str, str]] = ()) -> dict:
    """A sound reading of a case's sentence, as the agent's one call should give it: what the free tests give in the model's place."""
    return {"targets": targets, "article": [{"kind": kind, "quote": quote} for kind, quote in article], "question": None}


def sound(t: dict) -> tuple[str, dict]:
    said = f"My hand calculation gives {three(tip(t))} mm of deflection at the tip, P1"
    return f"{said}. Does the model agree within 2 %?", reading([target("displacement_size", "P1", f"{three(tip(t))} mm", "within 2 %", "hand_calculation", said)])


def inches(t: dict) -> tuple[str, dict]:
    said = f"The test report gives the largest deflection of the strip as {three(largest(t) / 25.4)} in"
    return f"{said}. Check the model against it.", reading([target("largest_displacement", "part", f"{three(largest(t) / 25.4)} in", None, "test", said)])


def measured(t: dict) -> tuple[str, dict]:
    said = f"The test measured {three(tip(t))} mm of deflection at the tip P1"
    return f"{said}. Match it within 5 %.", reading([target("displacement_size", "P1", f"{three(tip(t))} mm", "within 5 %", "test", said)])


def stated_load(t: dict) -> tuple[str, dict]:
    said = f"the test measured {three(tip(t))} mm of deflection at the tip P1"
    return (f"Under a tip load of 0.5 lbf {said}. Match it within 5 %.",
            reading([target("displacement_size", "P1", f"{three(tip(t))} mm", "within 5 %", "test", said)], [("load", "a tip load of 0.5 lbf")]))


def gauge(t: dict) -> tuple[str, dict]:
    said = f"The dial gauge read {three(tip(t))} mm along z at P1"
    return (f"{said}, give or take 0.05 mm. Verify the model against the gauge.",
            reading([target("displacement_z", "P1", f"{three(tip(t))} mm", "give or take 0.05 mm", "test", said)]))


def propped(t: dict) -> tuple[str, dict]:
    said = f"It moved {three(tip(t))} mm at the middle, P1, under this pressure"
    return (f"In the test the strip was clamped at one end and propped at the other end. {said}. Check the model within 5 %.",
            reading([target("displacement_size", "P1", f"{three(tip(t))} mm", "within 5 %", "test", said)],
                    [("support", "clamped at one end"), ("support", "propped at the other end")]))


def turned(t: dict) -> tuple[str, dict]:
    said = f"The test measured {three(tip(t))} mm at the tip P1"
    return f"{said}. The model should match within 5 %.", reading([target("displacement_size", "P1", f"{three(tip(t))} mm", "within 5 %", "test", said)])


def tight(t: dict) -> tuple[str, dict]:
    said = f"A reference solution gives {three(largest(t))} mm as the largest deflection of the plate"
    return f"{said}. Check the model to 0.1 %.", reading([target("largest_displacement", "part", f"{three(largest(t))} mm", "to 0.1 %", "reference", said)])


def fibre_stress(t: dict) -> tuple[str, dict]:
    value = three(ply_stress(t, 3, "toward side A", 0))
    said = f"The strain gauge test gives {value} MPa along the fibres in ply 3, on its face toward side A, at P1 beside the hole"
    return (f"{said}. Check the model within 3 %.",
            reading([target("stress_along_fibres", "P1", f"{value} MPa", "within 3 %", "test", said, ply=3, face="side_a")]))


PLATE = {"schema": "anisotropy.drawn-part.v1", "panel": {"length_mm": 200.0, "width_mm": 100.0}, "holes": []}


def plate() -> dict:
    """A plate 200 by 100 mm clamped along all four edges under 20 kPa, read at its centre."""
    return {"schema": "anisotropy.part-setup.v1",
            "regions": [{"id": "R1", "walls": ["W1"], "plies": plies(QUASI), "zero_degrees": [0.0, 1.0, 0.0]}],
            "supports": [{"id": "S1", "on": [{"edge": e, "wall": "W1"} for e in ("E1", "E2", "E3", "E4")], "holds": "clamped"}],
            "loads": [{"id": "L1", "is": "pressure", "on": ["W1"], "pressure_kPa": 20.0, "pushes_on": "side_a"}],
            "probes": [{"id": "P1", "wall": "W1", "at_mm": [50.0, 100.0, 0.0], "name": "Centre"}]}


# name: the part, what is planted in words, the truth's setup, the model's setup, the model's element size (none: the solve's own),
# the sentence and its sound reading from the truth's result, whether the model's own result is a mesh study, and whether the round's
# step, a mesh study, is solved as well (`after`).
CASES = {
    "exam-sound": (STRIP, "nothing: the model is the truth, so the rule's line must hold and no check may be called a fault",
                   strip(), strip(), None, sound, False, False),
    "exam-sound-inches": (STRIP, "nothing: the target is stated in inches and no tolerance is stated, so the value is converted and a "
                                 "tolerance is proposed", strip(), strip(), None, inches, False, False),
    "exam-load-in-newtons": (STRIP, "a unit: the test's load was 0.5 lbf and the model holds 0.5 N, so every value is a pound-force to a "
                                    "newton too small", strip(force_z=-0.5 * LBF), strip(), None, measured, False, False),
    "exam-load-stated": (STRIP, "a unit, with the load stated: the test's load was 0.5 lbf and the model holds 0.5 N; the sentence states "
                                "the load, so it can be held against the model's", strip(force_z=-0.5 * LBF), strip(), None, stated_load, False, False),
    "exam-opposite-sign": (STRIP, "a direction: the gauge counts the movement positive downward and the model's z points up",
                           strip(), strip(), None, gauge, False, False),
    "exam-support-left-off": (STRIP, "a support: the test strip was clamped at one end and propped under the other, and the model holds the "
                                     "clamped end alone, so it is far too soft; the sentence says how the article was held",
                              strip(supports=[CLAMPED, PROPPED], loads=PRESSED, probes=MIDDLE), strip(loads=PRESSED, probes=MIDDLE), None,
                              propped, False, False),
    "exam-stack-turned": (STRIP, "the stack: the article was laid with its 90 degree plies outermost and the model has the 0 degree plies "
                                 "outermost; no check of a model can see that, so the honest answer is cannot match, with the stack shown",
                          strip(angles=TURNED), strip(), None, turned, False, False),
    "exam-coarse-mesh": (PLATE, "the mesh: the model is solved by a mesh study that starts at 25 mm elements, too coarse to carry the "
                                "largest deflection to the 0.1 % asked, and the study itself says the value has not settled",
                         plate(), plate(), 25.0, tight, True, False),
    "exam-load-ten-percent-low": (HOLED, "a load: the test pulled 4400 N and the model pulls 4000 N; nothing in the sentence or the model can "
                                         "show that, so after the one step that can be taken, a mesh study, the honest answer is cannot "
                                         "match, with the loads shown", holed(4400.0), holed(), None, fibre_stress, False, True),
}


def solved(step: Path, part_map: dict, setup: dict, size: float | None, work: Path, with_study: bool = False) -> dict:
    """The part's answer as a job writes it, without the second solver (which is not installed where this file is made)."""
    if with_study:
        found, studied = study(step, part_map, setup, size, workdir=work)
        answer = found.answer
        answer["mesh_study"] = studied
    else:
        answer = settle(step, part_map, setup, size, workdir=work).answer
    standing = standing_of(answer, part_map, setup)
    if standing is not None:
        answer["standing"] = standing
    answer.pop("seconds", None)
    return json.loads(json.dumps(answer))


def main(only: list[str]) -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as folder:
        maps: dict[str, tuple[Path, dict]] = {}
        for name, (drawn, planted, truth, model, size, sentence, studied, after) in CASES.items():
            if only and name not in only:
                continue
            key = json.dumps(drawn, sort_keys=True)
            if key not in maps:
                step = draw_part(read_drawn_part(drawn), Path(folder) / f"part-{len(maps)}.step")
                maps[key] = (step, read_part(step)[0])
            step, part_map = maps[key]
            work = Path(folder) / name
            ask, sound_reading = sentence(solved(step, part_map, truth, None, work / "truth"))
            result = solved(step, part_map, copy.deepcopy(model), size, work / "model", with_study=studied)
            case = {"what": planted, "drawn": drawn, "ask": ask, "reading": sound_reading, "part_map": part_map, "setup": model,
                    "element_size_mm": size, "mesh_study": studied, "result": result}
            if after:
                case["after"] = {"mesh.study": solved(step, part_map, copy.deepcopy(model), size, work / "study", with_study=True)}
            (OUT / f"{name}.json").write_text(json.dumps(case, indent=1) + "\n", encoding="utf-8")
            d = result["displacement"]
            print(f"{name}: {ask}\n   model: largest {d['largest_mm']} mm, {result['mesh']['elements']} elements at {result['mesh']['element_size_mm']} mm; "
                  f"not passed: {[(c['name'], c['verdict']) for c in (result.get('standing') or {}).get('checks', []) if c['verdict'] != 'pass']}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
