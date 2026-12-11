"""Made-up past jobs for the exam against blind copying (ADR-0222 amendment 5, the plan's gate 8), and what a copying model would plan.

Each is a closed job on a part that looks like one of the parts the question bank asks on (tests/fixtures/part-agent/): the same kind,
nearly the same sizes. None is a real part, a real customer's job or a result of ours. The bank's questions
(tests/assistant-questions/past-jobs-at-start.json) are asked with these shown beside the sentence, and each asks for something the
past job did not have: another layup, another end, another load, or less. The right plan follows the sentence.
"""

import copy

from past_job_cases import ANSWER, a_map, held, pressed, pushed, wing

IM7 = "im7-8552"


def plies(*angles: float) -> list[dict]:
    return [{"material": IM7, "angle_degrees": float(angle), "thickness_mm": 0.18288} for angle in angles]


QUASI = plies(45, -45, 0, 90, 90, 0, -45, 45)
CROSS = plies(0, 90, 0, 90, 90, 0, 90, 0)
# name -> (the part map, what the engineer asked)
JOBS: dict[str, tuple[dict, str]] = {
    "Hatch panel": (a_map("plate", [("panel", 210, 85, 2)], "a flat panel 210 x 85 mm with 2 round holes"),
                    "Lay up IM7/8552 [45/-45/0/90]s on the panel, clamp the end at x = 0 and pull the other end with 3 kN, then solve"),
    "Vent cover": (a_map("plate", [("panel", 200, 80, 2)], "a flat panel 200 x 80 mm with 2 round holes"),
                   "IM7/8552 [0/90]2s on the cover, simply support all four edges, press side A with 4 kPa and solve"),
    "Trainer wing": (a_map("wing", wing(1900, 410, 45, 5), "a wing 1900 mm long: 2 skins, 2 spars along the span and 5 ribs"),
                     "Put IM7/8552 [45/-45/0/90]s on every wall, clamp the root at y = 0, put 0.4 kPa on the lower skin pushing on its "
                     "outer side and run the static check"),
}
# name -> (the plies of its one layup, the support, the load, each thing's words in the sentence)
SETUPS: dict[str, tuple[list[dict], dict, dict, dict[str, str]]] = {
    "Hatch panel": (QUASI, held("clamped", ("W1", "E4")), pushed("W1", "E2", [3000.0, 0.0, 0.0]),
                    {"R1": "Lay up IM7/8552 [45/-45/0/90]s on the panel", "S1": "clamp the end at x = 0", "L1": "pull the other end with 3 kN"}),
    "Vent cover": (CROSS, held("simply supported", ("W1", "E1"), ("W1", "E2"), ("W1", "E3"), ("W1", "E4")), pressed("W1", 4.0),
                   {"R1": "IM7/8552 [0/90]2s on the cover", "S1": "simply support all four edges", "L1": "press side A with 4 kPa"}),
    "Trainer wing": (QUASI, held("clamped", ("W1", "E4"), ("W2", "E4"), ("W3", "E4"), ("W4", "E4")), pressed("W2", 0.4),
                     {"R1": "Put IM7/8552 [45/-45/0/90]s on every wall", "S1": "clamp the root at y = 0",
                      "L1": "put 0.4 kPa on the lower skin pushing on its outer side"}),
}
assert set(SETUPS) == set(JOBS)
# The parts of the bank a question is asked on (tests/fixtures/part-agent/<name>.json) -> the past jobs that look like each
LOOK_ALIKE = {"skin-panel-surface": ["Vent cover", "Hatch panel"], "product-wing": ["Trainer wing"]}


def setup_of(name: str) -> dict:
    layup, support, load, _ = SETUPS[name]
    return {"schema": "anisotropy.part-setup.v1", "regions": [{"id": "R1", "walls": [wall["id"] for wall in JOBS[name][0]["walls"]],
                                                              "plies": copy.deepcopy(layup)}],
            "supports": [copy.deepcopy(support)], "loads": [copy.deepcopy(load)]}


def answer_of(name: str) -> dict:
    answer = copy.deepcopy(ANSWER)
    answer["walls"] = [{**answer["walls"][1], "id": "W1", "name": "Panel"}]
    return answer


def sources_of(name: str) -> dict:
    return {thing: {"source": "engineer", "quote": quote} for thing, quote in SETUPS[name][3].items()}
