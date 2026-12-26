"""Made-up past jobs for the tests of the find of similar past jobs (ADR-0222 amendment 3), and the pairs the find must get right.

None of this is a real part, a real customer's job or a result of ours: each is a stand-in drawn as its part map would read (the kind
our reader gives such a part, its walls' two sizes, its holes, a wing's walls by role), with the sentence an engineer might ask. The
answer every one is closed on is `ANSWER` with the job's own walls named (`answer_of`), whose numbers are invented and chosen to be
found nowhere else, so a test can look for them. Each job's supports and loads (`SETUPS`) are what its sentence asks for.
"""

import copy
import datetime as dt
import uuid

from anisotropy_api import case_records, solver_faults
from anisotropy_api.records import CaseRow, ProjectRow

NOW = dt.datetime(2026, 12, 11, 3, 0, tzinfo=dt.timezone.utc)
CLOSER = "reviewer@example.com"
# a solve's answer as the solver prints it; its values (7.7731, 9.4142 ...) appear in no setup here
ANSWER = {"schema": "anisotropy.part-result.v1", "state": "solved",
          "mesh": {"elements": 1200, "nodes": 3700, "element_size_mm": 5.0, "element": "S8R"},
          "displacement": {"largest_mm": 7.7731, "at_mm": [71.3, 297.9, 0.6], "wall": "W1", "vector_mm": [0.0113, 0.0227, -7.7729]},
          "walls": [{"id": "W1", "name": "Web", "lowest_strength_ratio": 9.4142, "ply": 3, "angle_degrees": 0.0, "at_mm": [13.7, 0.9, 0.3],
                     "criterion": "max_stress", "mode": "longitudinal tension", "region": "R1"},
                    {"id": "W2", "name": "Flange", "lowest_strength_ratio": 6.2831, "ply": 1, "angle_degrees": 45.0, "at_mm": [0.7, 12.9, 0.1],
                     "criterion": "max_stress", "mode": "in-plane shear", "region": "R1"}],
          "supports": [{"id": "S1", "holds": "clamped", "force_N": [0.0, 0.0, 113.7], "moment_N_mm": [0.0, 517.3, 0.0], "about_mm": [0.0, 0.0, 0.0]}],
          "loads": [], "checks": [{"name": "equilibrium", "passed": True, "says": "the supports' reactions balance the applied loads to 3.3e-09"},
                                  {"name": "displacement", "passed": True, "says": "the displacement settled to 0.4 %"}],
          "solver": {"name": "CalculiX", "version": "2.21", "seconds": 3.2}, "seconds": 5.0}
RESULT_NUMBERS = (7.7731, 9.4142, 6.2831, 71.3, 297.9, 13.7, 12.9, 113.7, 517.3, 0.0113, 0.0227, -7.7729)
PLIES = [{"material": "im7-8552", "angle_degrees": angle, "thickness_mm": 0.18288} for angle in (45.0, -45.0, 0.0, 90.0, 90.0, 0.0, -45.0, 45.0)]


def a_map(kind: str, walls: list[tuple], says: str) -> dict:
    """A part map as our reader writes the things a find compares: `walls` as (role or None, size a, size b, holes)."""
    return {"schema": "anisotropy.part-map.v1", "kind": {"is": kind, "says": says},
            "walls": [{"id": f"W{n}", "size_mm": [a, b], "holes": [{"id": f"H{h}"} for h in range(1, holes + 1)],
                       **({"role": {"is": role}} if role else {})} for n, (role, a, b, holes) in enumerate(walls, 1)]}


def wing(span: float, chord: float, depth: float, ribs: int) -> list[tuple]:
    return [("skin", span, chord, 0), ("skin", span, chord, 0), ("spar", span, depth, 0), ("spar", span, depth, 0), *[("rib", chord, depth, 0)] * ribs]


# name -> (the part map, what the engineer asked)
JOBS: dict[str, tuple[dict, str]] = {
    "Floor web plate": (a_map("plate", [(None, 150, 300, 3)], "a flat plate 300 mm by 150 mm with 3 round holes"),
                        "Web plate with three lightening holes: clamp one end and put 2 kN of shear on the other."),
    "Access cover": (a_map("plate", [(None, 400, 400, 1)], "a flat plate 400 mm square with 1 hole"),
                     "Square access cover with a centre cut-out, simply supported, under 5 kPa of pressure."),
    "Long doubler strip": (a_map("plate", [(None, 60, 900, 0)], "a flat strip 900 mm by 60 mm"),
                           "Doubler strip pulled in tension, 12 kN along its length."),
    "UAV wing box": (a_map("wing", wing(2000, 420, 60, 5), "a wing 2000 mm long: 2 skins, 2 spars along the span and 5 ribs"),
                     "Wing box for a small UAV: clamp the root and put 0.5 kPa on the lower skin."),
    "Tail fin box": (a_map("wing", wing(700, 300, 40, 3), "a wing 700 mm long: 2 skins, 2 spars and 3 ribs"),
                     "Vertical tail fin, root clamped, a side gust as pressure on one skin."),
    "C-channel floor beam": (a_map("bent strip", [(None, 1200, 80, 0), (None, 1200, 40, 0), (None, 1200, 40, 0)], "a strip bent twice: a C-channel 1200 mm long"),
                             "C-channel floor beam on two supports with a load at mid-span."),
    "Short channel bracket": (a_map("bent strip", [(None, 200, 60, 2), (None, 200, 30, 0), (None, 200, 30, 0)], "a strip bent twice: a channel 200 mm long with 2 holes"),
                              "Short channel bracket clamped along its web, a pull on one flange."),
    "Hat stringer": (a_map("bent strip", [(None, 500, 25, 0), (None, 500, 25, 0), (None, 500, 20, 0), (None, 500, 15, 0), (None, 500, 15, 0)],
                           "a strip bent four times: a hat section 500 mm long"),
                     "Hat stringer for a fuselage panel in compression along its length."),
    "Tray angle bracket": (a_map("angle", [(None, 120, 50, 2), (None, 120, 50, 0)], "two walls meeting at a right angle"),
                           "L bracket holding an equipment tray, bolted on one leg, the load on the free leg."),
    "Drone arm tube": (a_map("tube", [(None, 1500, 157, 0)], "a round tube 1500 mm long"),
                       "Round tube spar for a drone motor arm in bending, clamped at the body."),
}


def held(holds: str, *on: tuple[str, str]) -> dict:
    return {"id": "S1", "on": [{"wall": wall, "edge": edge} for wall, edge in on], "holds": holds}


def pushed(wall: str, edge: str, force: list[float]) -> dict:
    return {"id": "L1", "is": "edge force", "on": [{"wall": wall, "edge": edge}], "force_N": force}


def pressed(wall: str, kPa: float) -> dict:
    return {"id": "L1", "is": "pressure", "on": [wall], "pressure_kPa": kPa, "pushes_on": "side_a"}


# name -> (the support, the load, the wall that governed and its name, another wall's name or None): what each job's sentence asks for
SETUPS: dict[str, tuple[dict, dict, tuple[str, str], tuple[str, str] | None]] = {
    "Floor web plate": (held("clamped", ("W1", "E4")), pushed("W1", "E2", [0.0, 2000.0, 0.0]), ("W1", "Web"), None),
    "Access cover": (held("pinned", ("W1", "E1"), ("W1", "E2"), ("W1", "E3"), ("W1", "E4")), pressed("W1", 5.0), ("W1", "Cover"), None),
    "Long doubler strip": (held("clamped", ("W1", "E4")), pushed("W1", "E2", [12000.0, 0.0, 0.0]), ("W1", "Strip"), None),
    "UAV wing box": (held("clamped", ("W1", "E4"), ("W2", "E4"), ("W3", "E4"), ("W4", "E4")), pressed("W2", 0.5), ("W3", "Front spar"), ("W1", "Upper skin")),
    "Tail fin box": (held("clamped", ("W1", "E4"), ("W2", "E4"), ("W3", "E4"), ("W4", "E4")), pressed("W1", 1.2), ("W1", "Left skin"), ("W3", "Front spar")),
    "C-channel floor beam": (held("pinned", ("W1", "E2"), ("W1", "E4")),
                             {"id": "L1", "is": "point force", "wall": "W1", "force_N": [0.0, 0.0, -1500.0], "at_mm": [600.0, 40.0, 0.0]},
                             ("W2", "Upper flange"), ("W1", "Web")),
    "Short channel bracket": (held("clamped", ("W1", "E1"), ("W1", "E3")), pushed("W2", "E3", [0.0, 800.0, 0.0]), ("W1", "Web"), ("W2", "Flange")),
    "Hat stringer": (held("clamped", ("W1", "E4")), pushed("W1", "E2", [-9000.0, 0.0, 0.0]), ("W1", "Crown"), ("W2", "Side web")),
    "Tray angle bracket": (held("clamped", ("W1", "E4")), pushed("W2", "E2", [0.0, 0.0, -400.0]), ("W1", "Fixed leg"), ("W2", "Free leg")),
    "Drone arm tube": (held("clamped", ("W1", "E4")), pushed("W1", "E2", [0.0, 0.0, -60.0]), ("W1", "Tube"), None),
}
assert set(SETUPS) == set(JOBS)


def setup_of(name: str) -> dict:
    """The setup a job was closed on: one layup on every wall, and the support and load its sentence asks for."""
    support, load, _, _ = SETUPS[name]
    return {"schema": "anisotropy.part-setup.v1", "regions": [{"id": "R1", "walls": [wall["id"] for wall in JOBS[name][0]["walls"]], "plies": PLIES}],
            "supports": [copy.deepcopy(support)], "loads": [copy.deepcopy(load)]}


def answer_of(name: str) -> dict:
    """`ANSWER` with the job's own walls: the wall that governed (the lowest ratio) and, where the part has another, one more."""
    _, _, (wall, called), other = SETUPS[name]
    answer = copy.deepcopy(ANSWER)
    high, low = answer["walls"]
    answer["walls"] = [*([{**high, "id": other[0], "name": other[1]}] if other else []), {**low, "id": wall, "name": called}]
    answer["displacement"]["wall"] = wall
    return answer


# What the find must get right: a part read, words, or both -> the past job that must come first (None: none may be found).
PAIRS: list[tuple[str, dict | None, str | None, str | None]] = [
    ("a plate with three holes, a little larger", a_map("plate", [(None, 160, 320, 3)], ""), None, "Floor web plate"),
    ("a square cover with one hole", a_map("plate", [(None, 380, 420, 1)], ""), None, "Access cover"),
    ("a long narrow strip", a_map("plate", [(None, 70, 850, 0)], ""), None, "Long doubler strip"),
    ("a wing a little shorter, as many ribs", a_map("wing", wing(1800, 400, 55, 5), ""), None, "UAV wing box"),
    ("a small fin", a_map("wing", wing(650, 280, 38, 3), ""), None, "Tail fin box"),
    ("a long channel", a_map("bent strip", [(None, 1100, 75, 0), (None, 1100, 38, 0), (None, 1100, 38, 0)], ""), None, "C-channel floor beam"),
    ("a short channel with two holes", a_map("bent strip", [(None, 220, 64, 2), (None, 220, 32, 0), (None, 220, 32, 0)], ""), None, "Short channel bracket"),
    ("a hat section", a_map("bent strip", [(None, 480, 26, 0), (None, 480, 26, 0), (None, 480, 20, 0), (None, 480, 16, 0), (None, 480, 16, 0)], ""), None, "Hat stringer"),
    ("an angle", a_map("angle", [(None, 110, 55, 2), (None, 110, 55, 0)], ""), None, "Tray angle bracket"),
    ("a tube", a_map("tube", [(None, 1400, 150, 0)], ""), None, "Drone arm tube"),
    ("a box beam, which no past job is", a_map("box beam", [(None, 800, 40, 0), (None, 800, 40, 0), (None, 800, 30, 0), (None, 800, 30, 0)], ""), None, None),
    ("words: a web plate", None, "I have a web plate with lightening holes, clamped at one end", "Floor web plate"),
    ("words: a wing box", None, "wing box for my UAV with pressure on the lower skin", "UAV wing box"),
    ("words: a hat stringer", None, "a hat stringer under compression", "Hat stringer"),
    ("words: a tube spar", None, "tube spar for a drone arm in bending", "Drone arm tube"),
    ("words: an L bracket", None, "an L bracket that holds a tray", "Tray angle bracket"),
    ("words: a cover under pressure", None, "access cover under pressure", "Access cover"),
    ("words: nothing like any job", None, "gearbox housing casting for a lathe", None),
    ("both: a channel and its words", a_map("bent strip", [(None, 1150, 78, 0), (None, 1150, 40, 0), (None, 1150, 40, 0)], ""),
     "a floor beam on two supports", "C-channel floor beam"),
    ("both: the map decides the kind", a_map("plate", [(None, 155, 310, 3)], ""), "a hat stringer under compression", "Floor web plate"),
]


def close_jobs(session, *, user_email: str | None, actor: str = "browser", jobs: dict[str, tuple[dict, str]] | None = None,
               setup=setup_of, answer=answer_of, sources=lambda name: {}) -> dict[str, uuid.UUID]:
    """Each job of `jobs` (all of `JOBS` by default) as a model project of that owner's, closed with its record as a closing writes
    it (`case_records.case_record`), a minute apart in the order given: the project ids by name. Another set of made-up jobs gives
    its own `setup`, `answer` and `sources` by name (the model's sources: what stated each thing of the setup, and in which words)."""
    made = {}
    for n, (name, (part_map, ask)) in enumerate((jobs or JOBS).items()):
        # the same ids every time, so the answers kept for the MCP server's stand-in (tests/fixtures/past-jobs/find.json) stay the same
        pid, at = uuid.uuid5(uuid.NAMESPACE_OID, f"past-job/{user_email or actor}/{name}"), NOW + dt.timedelta(minutes=n)
        model = {"schema": "anisotropy.model.v1", "part_map": copy.deepcopy(part_map), "setup": setup(name), "sources": sources(name), "drawn": None,
                 "design": None, "file": {"name": "part.step", "bytes": 10, "sha256": "0" * 64}, "solve": {"job": str(uuid.uuid4()), "setup": setup(name)}}
        record = case_records.case_record(name, model, answer(name), asked=[{"at": at.isoformat(), "ask": ask, "state": "done", "stages": []}], report=None)
        session.add(ProjectRow(id=pid, kind="model", name=name, actor=actor, user_email=user_email, content={"model": model}, created_at=at, updated_at=at))
        session.flush()
        session.add(CaseRow(project_id=pid, actor=actor, user_email=user_email, status="closed", closed_by=CLOSER, closed_at=at,
                            job_id=model["solve"]["job"], model_sha256=case_records.model_digest(model),
                            solver={"engine_version": "0.1.0", "api_version": "0.1.0", "git_commit": "c" * 40, "run": str(uuid.uuid4()),
                                    "solved_at": (at - dt.timedelta(minutes=5)).isoformat(),
                                    "faults_fixed": solver_faults.fixed_here()},  # each solved by today's build, which has every fix
                            agents={"orchestrator": ["o" * 12], "planners": {}, "agents": {"fea": ["f1"]}, "models": ["model-a"]},
                            history=[], model=model, record=record, created_at=at, updated_at=at))
        made[name] = pid
    session.commit()
    return made
