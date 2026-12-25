"""Practice problems (ADR-0212): a whole problem, stated as a customer states it, worked by the product's own agents from the first word to
the answer and scored step by step, so the agents have something to practise on that is not a benchmark. This module reads a bank
folder of problems and grades an attempt; it calls no model and solves nothing. `scripts/practice-run.py` makes the attempt and the
reference solve, and `api/tests/test_practice_bank.py` holds the grading to made-up cases.

A problem is one JSON file (`anisotropy.practice-problem.v1`): the statement (`ask`), the customer's answers to questions back
(`replies`), and the key: the part as drawn (`anisotropy.drawn-part.v1`) and the model set up on it by hand (`anisotropy.part-setup.v1`).
No number of the answer is typed in the key: the runner solves the key's own model with the same job the site runs, and that solve is
the reference. The key also says what the statement asks (`answers`, from `ANSWERS`), and optionally what the agents must ask back
(`asks`), what run it asks for (`solve`), words for the small judge (`judge`) and the tolerance on numbers (`within`).

An attempt is graded on four steps, each a row of the report:

- read: the statement listed as stages, asked back only where the key says and then about what it says, and no number of the statement
  left unplaced by the product's own count (`account.not_placed`);
- build: the part drawn and the setup the plans left are the key's, compared on the geometry, never on ids: the panel may be drawn
  turned or mirrored, a mirror read with its plies' angles mirrored too, so two models that answer alike are alike here;
- solve: the job ended done, its forces balance, the part is held, and every check it ran passed (the mesh settled among them);
- report: an answer for each thing the statement asks, its number within the tolerance of the reference, the failing ply and the
  criterion named, how far to trust it said; and the judge's grade of the wording where the key gives words for it.

Nothing from the benchmarks enters a problem (their statements, numbers, shapes or wording): the problems are made up, and a fifth of
them is held back in the private repository, run from there with the same scripts."""

from __future__ import annotations

import json
import math
import re
from itertools import permutations, product
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BANK = ROOT / "tests" / "practice-problems"
SCHEMA = "anisotropy.practice-problem.v1"
FEATURE = "practice"
STEPS = ("read", "build", "solve", "report")
# What a statement may ask of a part's result, each read from the answers the page shows (lib/part-page.ts `partPlanAnswer`).
ANSWERS = ("displacement", "strength_ratio", "first_ply_failure", "failure_load", "margin", "largest_stress", "buckling_load", "frequency",
           "ultimate_load", "trust")
# the analysis a key's setup must ask for an answer to be found at all (ADR-0202, ADR-0205)
ANALYSIS_OF = {"buckling_load": "buckling", "frequency": "frequencies", "ultimate_load": "progressive"}
STRENGTH_ANSWERS = ("strength_ratio", "first_ply_failure", "failure_load", "margin")
WITHIN = 0.01  # a number of the answer against the reference's, as a share: the plan's 1 %
SHARE = 0.005  # a value of the setup against the key's: what the customer typed, converted by the product's fixed tables
ANGLE = 0.05  # degrees, a ply's fibre direction against the key's
MOST_REPLIES = 4
PROBLEM_KEYS = {"schema", "id", "source", "ask", "replies", "step", "key", "title", "tags"}
KEY_KEYS = {"part", "setup", "solve", "asks", "answers", "judge", "within", "factor", "unsettled", "same_as"}
FREEDOMS = ("x", "y", "z", "rx", "ry", "rz")
OUT_OF_PLANE = ("z", "rx", "ry")  # a flat panel's bending freedoms: all that holds it matters to a bending answer of a symmetric stack
LOAD_ANSWERS = ("failure_load", "buckling_load", "ultimate_load")  # a factor on the loads as stated, said as the loads it makes
SIZE_FREE = (*LOAD_ANSWERS, "first_ply_failure", "frequency", "trust")  # answers the same whatever size the loads are stated at


def size_is_free(answers: list[str] | None) -> bool:
    """Whether the size a model states its loads at is not the problem's (ADR-0212 amendment 8): a load at which a part fails,
    buckles or breaks is asked, and nothing that changes with the loads' size (a displacement, a stress, a ratio or margin at the
    loads stated). Every answer is then the same whatever size they are stated at (a part with no load given is solved on a reference
    load), so the build is held to the key's loads in proportion, and where the failure load is asked the first ply's failure is
    answered by its ply and criterion, its factor being that load over the size stated."""
    return any(a in LOAD_ANSWERS for a in answers or []) and all(a in SIZE_FREE for a in answers or [])


class ProblemError(ValueError):
    """A problem file that is not one: said with its file's name, never scored."""


# ----------------------------------------------------------------------------------------------------------------- the bank

def problems(folder: Path = BANK, only: set[str] | None = None) -> list[dict[str, Any]]:
    """Every problem of a bank folder (`*.json`), by its file's name, each checked; `only` keeps those ids. A file that is no problem
    raises `ProblemError` with every reason, so a bank with one broken file is fixed before it is run."""
    found: list[dict[str, Any]] = []
    faults: list[str] = []
    for path in sorted(Path(folder).glob("*.json")):
        try:
            problem = json.loads(path.read_text(encoding="utf-8"))
        except ValueError as exc:
            faults.append(f"{path.name}: not JSON ({exc})")
            continue
        reasons = problem_faults(problem, path)
        if reasons:
            faults.extend(f"{path.name}: {reason}" for reason in reasons)
            continue
        if only and problem["id"] not in only:
            continue
        found.append({**problem, "folder": str(path.parent)})
    if faults:
        raise ProblemError("; ".join(faults))
    if only and len(found) != len(only):
        raise ProblemError(f"no problem named {', '.join(sorted(only - {p['id'] for p in found}))} in {folder}")
    return found


def problem_faults(problem: Any, path: Path | None = None) -> list[str]:
    """What is wrong with a problem as written: every reason, none for a problem the runner can attempt and grade."""
    if not isinstance(problem, dict):
        return ["a problem is a JSON object"]
    out = [f"it has {key!r}, which a problem has not" for key in sorted(set(problem) - PROBLEM_KEYS)]
    if problem.get("schema") != SCHEMA:
        out.append(f"its schema is {SCHEMA}")
    ident = problem.get("id")
    if not isinstance(ident, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,79}", ident):
        out.append("its id is lower-case letters, digits and hyphens")
    elif path is not None and path.stem != ident:
        out.append(f"its id is its file's name, {path.stem}")
    if not isinstance(problem.get("ask"), str) or not problem["ask"].strip():
        out.append("its ask is the statement, as a customer writes it")
    replies = problem.get("replies", [])
    if not isinstance(replies, list) or len(replies) > MOST_REPLIES or not all(isinstance(r, str) and r.strip() for r in replies):
        out.append(f"its replies are at most {MOST_REPLIES} answers, each words")
    step = problem.get("step")
    if step is not None and (not isinstance(step, str) or not re.fullmatch(r"[\w.-]+\.(?:step|stp)", step, re.IGNORECASE)):
        out.append("its step is a STEP file's name in the problem's own folder")
    key = problem.get("key")
    if not isinstance(key, dict):
        return [*out, "its key is an object"]
    out += [f"its key has {name!r}, which a key has not" for name in sorted(set(key) - KEY_KEYS)]
    if step is None and not (isinstance(key.get("part"), dict) and key["part"].get("schema") == "anisotropy.drawn-part.v1"):
        out.append("its key's part is the panel as anisotropy.drawn-part.v1 (or the problem brings a STEP file)")
    if step is not None and "part" in key:
        out.append("a problem with a STEP file has no key part: the part is the file's")
    if not (isinstance(key.get("setup"), dict) and key["setup"].get("schema") == "anisotropy.part-setup.v1"):
        out.append("its key's setup is the model set up by hand, as anisotropy.part-setup.v1")
    answers = key.get("answers")
    if not isinstance(answers, list) or not answers or any(a not in ANSWERS for a in answers) or len(set(answers)) != len(answers):
        out.append(f"its key's answers list what the statement asks, each once, of {', '.join(ANSWERS)}")
    asks = key.get("asks", [])
    if not isinstance(asks, list) or not all(isinstance(a, str) and a.strip() for a in asks):
        out.append("its key's asks are words the question back must name")
    solve = key.get("solve", {})
    if not isinstance(solve, dict) or set(solve) - {"mesh_study", "sweep"} or ("mesh_study" in solve and not isinstance(solve["mesh_study"], bool)):
        out.append("its key's solve is {\"mesh_study\": true} or {\"sweep\": {...}}")
    within = key.get("within", WITHIN)
    if not isinstance(within, (int, float)) or isinstance(within, bool) or not 0 < within <= 0.1:
        out.append("its key's within is a share above 0 and at most 0.1")
    if "judge" in key and (not isinstance(key["judge"], str) or not key["judge"].strip()):
        out.append("its key's judge is words")
    same_as = key.get("same_as", [])
    if not isinstance(same_as, list) or not all(isinstance(a, dict) and a and set(a) <= {"supports", "loads"}
                                                and all(isinstance(v, list) for v in a.values()) for a in same_as):
        out.append("its key's same_as lists other ways to set up the same problem, each {\"supports\": [...], \"loads\": [...]}")
    factor = key.get("factor")
    if factor is not None and (not isinstance(factor, (int, float)) or isinstance(factor, bool) or not 1 <= factor <= 10):
        out.append("its key's factor is a factor of safety from 1 to 10")
    if isinstance(answers, list) and "margin" in answers and factor is None:
        out.append("a margin is asked of a factor of safety: give the key's factor")
    unsettled = key.get("unsettled", [])
    if not isinstance(unsettled, list) or any(a not in ANSWERS or a == "trust" for a in unsettled):
        out.append("its key's unsettled lists answers, of those it asks, whose reference does not settle")
    elif isinstance(answers, list) and set(unsettled) - set(answers):
        out.append("its key's unsettled names an answer the statement does not ask")
    for answer, analysis in ANALYSIS_OF.items():
        if isinstance(answers, list) and answer in answers and (key.get("setup") or {}).get("analysis") != analysis:
            out.append(f"a {answer.replace('_', ' ')} is asked of a {analysis} analysis: the key's setup says \"analysis\": \"{analysis}\"")
    tags = problem.get("tags", [])
    if not isinstance(tags, list) or not all(isinstance(t, str) and re.fullmatch(r"[a-z0-9_]{1,40}", t) for t in tags):
        out.append("its tags are words of lower-case letters, digits and underscores")
    return out


# ----------------------------------------------------------------------------------------------------------------- places

def _distance(a: list[float], b: list[float]) -> float:
    return math.dist([float(v) for v in a], [float(v) for v in b])


def _wall(part_map: dict[str, Any], wall_id: str) -> dict[str, Any]:
    wall = next((w for w in part_map.get("walls") or [] if w.get("id") == wall_id), None)
    if wall is None:
        raise ProblemError(f"the map has no wall {wall_id}")
    return wall


def _nearest(items: list[dict[str, Any]], point: list[float], what: str) -> str:
    if not items:
        raise ProblemError(f"there is no {what} to name by a point")
    best = min(items, key=lambda item: _distance(item["centre_mm"], point))
    return best["id"]


def resolve_places(setup: dict[str, Any], part_map: dict[str, Any]) -> dict[str, Any]:
    """The key's setup with each place named by a point (`{"wall": "W1", "edge": {"at_mm": [x, y, z]}}`, or `"hole"`) given the id the
    map holds for the edge or the hole of that wall whose middle is nearest: a key is written on the part's geometry, and the ids are
    the drawing's. Everything else is kept as written."""
    def place(entry: Any) -> Any:
        if not isinstance(entry, dict) or "wall" not in entry:
            return entry
        out = dict(entry)
        for kind, listed in (("edge", "edges"), ("hole", "holes")):
            if isinstance(out.get(kind), dict) and "at_mm" in out[kind]:
                out[kind] = _nearest(_wall(part_map, out["wall"]).get(listed) or [], out[kind]["at_mm"], kind)
        return out

    resolved = json.loads(json.dumps(setup))
    for support in resolved.get("supports") or []:
        support["on"] = [place(e) for e in support.get("on") or []]
    for load in resolved.get("loads") or []:
        if load.get("is") in ("edge force", "edge moment"):
            load["on"] = [place(e) for e in load.get("on") or []]
    resolved["pieces"] = [place(p) for p in resolved.get("pieces") or []] or None
    resolved["refine"] = [place(r) for r in resolved.get("refine") or []] or None
    return {k: v for k, v in resolved.items() if v is not None}


# ----------------------------------------------------------------------------------------------------------------- the geometry
# A model is compared on its geometry. A drawn panel lies in z = 0 with side A up: x across the width from 0, y along the length from 0.
# The attempt's panel may be drawn turned or mirrored against the key's, and the whole model may be turned over (read through its
# thickness the other way: its stack from the other face, a pressure on the other side, every out-of-plane load reversed), which is the
# same model seen from below. Each of the sixteen ways is tried, and the one that leaves fewest differences is the reading. A part from a
# file is the same file on both sides: one way only.

def _box(part_map: dict[str, Any]) -> list[list[float]]:
    boxes = [b["box_mm"] for b in part_map.get("bodies") or [] if b.get("box_mm")]
    if not boxes:
        raise ProblemError("the map gives the part no box")
    return [[min(b[0][k] for b in boxes) for k in range(3)], [max(b[1][k] for b in boxes) for k in range(3)]]


def _flat(part_map: dict[str, Any]) -> bool:
    walls = part_map.get("walls") or []
    return len(walls) == 1 and (walls[0].get("shape") or {}).get("is") == "flat" and list(walls[0].get("normal") or []) == [0.0, 0.0, 1.0]


class Lay:
    """One way of laying the attempt's part on the key's: points and vectors in the plane turned by `turn` (a signed permutation of x
    and y) about the box's corner and moved by `shift`; z reversed when the part is turned over (`flip`). `mirror` when the plane is
    turned over by `turn`, so a moment's vector, an axial one, reverses with it."""

    def __init__(self, turn: tuple[tuple[int, int], tuple[int, int]], shift: tuple[float, float], flip: bool = False):
        self.turn, self.shift, self.flip = turn, shift, flip
        self.mirror = turn[0][0] * turn[1][1] - turn[0][1] * turn[1][0] < 0

    def vector(self, v: list[float]) -> list[float]:
        (a, b), (c, d) = self.turn
        out = [a * v[0] + b * v[1], c * v[0] + d * v[1]]
        if len(v) > 2:
            out.append(-v[2] if self.flip else v[2])
        return out

    def point(self, p: list[float]) -> list[float]:
        x, y, *rest = self.vector(p)
        return [x + self.shift[0], y + self.shift[1], *rest]

    def axial(self, v: list[float]) -> list[float]:
        """A moment's vector: turned as a vector, and reversed once for each way the lay turns space over."""
        turned = self.vector(v)
        return [-x for x in turned] if self.mirror != self.flip else turned

    def axis(self, k: int) -> int:
        """The axis an axis of the attempt lies along on the key's: x and y may swap, z stays."""
        if k == 2:
            return 2
        return 0 if self.turn[0][k] else 1

    def freedom(self, name: str) -> str:
        k = FREEDOMS.index(name)
        moved = self.axis(k % 3)
        return FREEDOMS[moved + (3 if k >= 3 else 0)]

    def fibre(self, degrees: float) -> float:
        """A fibre's direction in the plane, degrees from x, laid on the key's: mod 180. Turning the part over moves no fibre."""
        x, y, _ = self.vector([math.cos(math.radians(degrees)), math.sin(math.radians(degrees)), 0.0])
        return math.degrees(math.atan2(y, x)) % 180.0

    def side(self, side: str) -> str:
        """A drawn panel's side as the key reads it: side A is up, so turned over it is the key's side B."""
        return {"side_a": "side_b", "side_b": "side_a"}.get(side, side) if self.flip else side

    def stack(self, plies: list[Any]) -> list[Any]:
        """A stack listed from the bottom face up, as the key reads it: turned over, from the other face."""
        return list(reversed(plies)) if self.flip else list(plies)

    def words(self) -> dict[str, Any]:
        return {"turn": [list(row) for row in self.turn], "mirror": self.mirror, "flip": self.flip}


IDENTITY = Lay(((1, 0), (0, 1)), (0.0, 0.0))


def lays(got_map: dict[str, Any], key_map: dict[str, Any]) -> list[Lay]:
    """The ways the attempt's part may lie on the key's: for two flat panels, each signed turn of the plane that brings the attempt's box
    onto the key's within `SHARE` of its sizes, each also turned over; for anything else, as it is. None when no way brings the boxes
    together: the part drawn is not the key's."""
    if not (_flat(got_map) and _flat(key_map)):
        return [IDENTITY]
    (g0, g1), (k0, k1) = _box(got_map), _box(key_map)
    found = []
    for (i, j), (si, sj) in product(permutations((0, 1)), product((1, -1), repeat=2)):
        turn = ((si if i == 0 else 0, si if i == 1 else 0), (sj if j == 0 else 0, sj if j == 1 else 0))
        lay = Lay(turn, (0.0, 0.0))
        corners = [lay.point([x, y, 0.0]) for x in (g0[0], g1[0]) for y in (g0[1], g1[1])]
        low = [min(c[0] for c in corners), min(c[1] for c in corners)]
        high = [max(c[0] for c in corners), max(c[1] for c in corners)]
        if all(abs((high[k] - low[k]) - (k1[k] - k0[k])) <= SHARE * max(k1[k] - k0[k], 1e-9) for k in (0, 1)):
            found += [Lay(turn, (k0[0] - low[0], k0[1] - low[1]), flip) for flip in (False, True)]
    return found


def _close(a: float, b: float, share: float = SHARE, floor: float = 1e-9) -> bool:
    return abs(a - b) <= share * max(abs(a), abs(b), floor)


def _vectors_close(a: list[float], b: list[float], share: float = SHARE) -> bool:
    size = max(math.hypot(*a), math.hypot(*b), 1e-12)
    return math.dist(a, b) <= share * size


def _shown(v: float) -> str:
    return f"{v:.4g}"


def _vector_words(v: list[float]) -> str:
    return "[" + ", ".join(_shown(x) for x in v) + "]"


# ----------------------------------------------------------------------------------------------------------------- the model read

def ply_constants(setup: dict[str, Any], material: str, dataset: str | None = None) -> dict[str, float]:
    """A ply material's constants in MPa (E1, E2, G12, nu12, and the five strengths where known), of the setup's own materials or the
    engine's library."""
    own = next((m for m in setup.get("materials") or [] if m.get("id") == material), None)
    if own is not None:
        found = {k: float(own[f"{k}_MPa"]) for k in ("E1", "E2", "G12") if own.get(f"{k}_MPa") is not None}
        found["nu12"] = float(own["nu12"])
        for k in ("G13", "G23"):
            if own.get(f"{k}_MPa") is not None:
                found[k] = float(own[f"{k}_MPa"])
        for k, v in (own.get("strengths_MPa") or {}).items():
            found[k] = float(v)
        return found
    from anisotropy_engine.library import library_material  # the engine is in every environment that grades

    lamina = library_material(material, dataset).lamina
    found = {"E1": lamina.E1 / 1e6, "E2": lamina.E2 / 1e6, "G12": lamina.G12 / 1e6, "nu12": lamina.nu12}
    if lamina.strengths is not None:
        found.update({k: getattr(lamina.strengths, k) / 1e6 for k in ("F1t", "F1c", "F2t", "F2c", "F6")})
    return found


def _fibre_of(zero: list[float], angle: float) -> float:
    return (math.degrees(math.atan2(zero[1], zero[0])) + angle) % 180.0


DEFAULT_MODES = {"frequencies": 6, "buckling": 4}  # `part_setup.DEFAULT_MODES`: the modes an analysis finds when the setup names none


def _held_at(support: dict[str, Any], item: dict[str, Any] | None, part_map: dict[str, Any], tilt: bool = True) -> tuple[str, ...] | str:
    """The freedoms a support holds at one place, in the attempt's own axes (`part_setup.held_freedoms`); a simply supported straight
    edge of a flat panel holds the normal, z, its own line, x or y, and the turn along that line, ry along x or rx along y, since the
    line is held through the thickness (ADR-0169 amendment 8); with `tilt` off that turn is left out, as `build_faults` allows. A simply
    supported hole, or an edge of a part from a file, is said in words: it is compared as it is written. One simply supported free in
    plane holds the normal and the turn."""
    holds = support.get("holds")
    if holds == "clamped":
        return FREEDOMS
    if holds == "pinned":
        return FREEDOMS[:3]
    if holds == "held":
        return tuple(f for f in FREEDOMS if f in (support.get("freedoms") or []))
    if holds == "symmetry":
        k = "xyz".index(support.get("normal", "z"))
        return tuple(sorted({FREEDOMS[k], *(FREEDOMS[3 + j] for j in range(3) if j != k)}, key=FREEDOMS.index))
    if holds in ("simply supported", "simply supported, free in plane") and item is not None and _flat(part_map):
        free = holds != "simply supported"  # free in plane: the normal and the turn along the edge (ADR-0169 amendment 18)
        (x0, y0, _), (x1, y1, _) = _box(part_map)
        x, y = item["centre_mm"][0], item["centre_mm"][1]
        reach = SHARE * max(x1 - x0, y1 - y0)
        if min(abs(y - y0), abs(y - y1)) <= reach:
            return ("z", "ry") if free else ("x", "z", "ry") if tilt else ("x", "z")
        if min(abs(x - x0), abs(x - x1)) <= reach:
            return ("z", "rx") if free else ("y", "z", "rx") if tilt else ("y", "z")
    return str(holds)


def _symmetric(plies: list[dict[str, Any]]) -> bool:
    said = [(p.get("material"), p.get("dataset"), float(p.get("angle_degrees", 0)), float(p.get("thickness_mm", 0))) for p in plies]
    return bool(said) and said == said[::-1]


def bending_only(setup: dict[str, Any]) -> bool:
    """Whether only the out-of-plane holds matter to the answers of a setup: a static answer of stacks that are each symmetric, with no
    load that acts in the plane. Its bending is then apart from its stretching, so any supports that stop it moving in the plane give
    the same answer, and the key's supports are compared on z, rx and ry alone."""
    if setup.get("analysis", "static") != "static" or not all(_symmetric(r.get("plies") or []) for r in setup.get("regions") or []):
        return False
    for load in setup.get("loads") or []:
        kind = load.get("is")
        if kind in ("edge force", "point force") and any(abs(float(v)) > 0 for v in load["force_N"][:2]):
            return False
        if kind == "acceleration" and any(abs(float(v)) > 0 for v in load["acceleration_m_s2"][:2]):
            return False
        if kind == "edge moment" and abs(float(load["moment_N_mm"][2])) > 0:
            return False
    return True


def model_reading(part_map: dict[str, Any], setup: dict[str, Any], lay: Lay, key_map: dict[str, Any], bending: bool = False,
                  tilt: bool = True) -> dict[str, Any]:
    """A setup on its map read in the key's geometry, laid by `lay`: each wall's plies (constants, fibre direction, thickness, from the
    key's bottom face up), what each edge or hole of the key's map is held in (its out-of-plane freedoms alone with `bending`), the loads
    by kind and place with their totals, the criterion and the analysis, and the points read. Places are the key's ids, found as the
    key's edge or hole whose middle is nearest the attempt's laid; a place with none near is said so. `tilt`: see `_held_at`."""
    (k0, k1) = _box(key_map)
    reach = max(1.0, SHARE * max(k1[k] - k0[k] for k in range(3)))

    def wall_of(wall_id: str) -> str:
        wall = _wall(part_map, wall_id)
        return _nearest(key_map.get("walls") or [], lay.point(wall["centre_mm"]), "wall")

    def item_of(entry: dict[str, Any]) -> dict[str, Any] | None:
        wall = _wall(part_map, entry["wall"])
        for kind, listed in (("edge", "edges"), ("hole", "holes")):
            if kind in entry:
                return next((e for e in wall.get(listed) or [] if e.get("id") == entry[kind]), None)
        return None

    def place(entry: dict[str, Any]) -> str:
        if "piece" in entry:
            piece = next((p for p in setup.get("pieces") or [] if p.get("id") == entry["piece"]), None)
            if piece is None:
                return f"piece {entry['piece']} (not in the setup)"
            on = place({k: piece[k] for k in ("wall", "edge", "hole") if k in piece})
            if not piece.get("within_mm"):
                return on
            corners = [lay.point(c) for c in piece["within_mm"]]
            low = [round(min(c[k] for c in corners), 1) for k in range(3)]
            high = [round(max(c[k] for c in corners), 1) for k in range(3)]
            return f"{on} within {low} to {high}"
        key_wall = _wall(key_map, wall_of(entry["wall"]))
        for kind, listed in (("edge", "edges"), ("hole", "holes")):
            if kind in entry:
                item = item_of(entry)
                if item is None:
                    return f"{entry['wall']} {entry[kind]} (not on the part)"
                laid = lay.point(item["centre_mm"])
                near = min(key_wall.get(listed) or [], key=lambda e: _distance(e["centre_mm"], laid), default=None)
                if near is None or _distance(near["centre_mm"], laid) > reach:
                    return f"the {kind} at {_vector_words(laid)} mm (none of the key's)"
                return f"{key_wall['id']} {near['id']}"
        return f"{entry.get('wall')} (no edge or hole named)"

    plies: dict[str, list[dict[str, float]]] = {}
    for region in setup.get("regions") or []:
        zero = region.get("zero_degrees") or [1.0, 0.0, 0.0]
        stack = []
        for ply in lay.stack(region.get("plies") or []):
            constants = ply_constants(setup, ply["material"], ply.get("dataset"))
            stack.append({**constants, "fibre": lay.fibre(_fibre_of(zero, float(ply["angle_degrees"]))),
                          "thickness": float(ply["thickness_mm"])})
        for wall_id in region.get("walls") or []:
            plies[wall_of(wall_id)] = stack
    held: dict[str, Any] = {}
    for support in setup.get("supports") or []:
        moves = lay.vector([float(v) for v in support["moves_mm"]]) if support.get("moves_mm") else None
        for entry in support.get("on") or []:
            how = _held_at(support, item_of(entry) if "piece" not in entry else None, part_map, tilt)
            if not isinstance(how, str):
                how = tuple(sorted({lay.freedom(f) for f in how} & set(OUT_OF_PLANE if bending else FREEDOMS), key=FREEDOMS.index))
                if not how:
                    continue
            spot = place(entry)
            before = held.get(spot)
            if isinstance(before, dict) and isinstance(before["holds"], tuple) and isinstance(how, tuple):
                how = tuple(sorted(set(before["holds"]) | set(how), key=FREEDOMS.index))
            held[spot] = {"holds": how, "moves": moves}
    loads: dict[str, list[float]] = {}

    def add(name: str, value: list[float]) -> None:
        loads[name] = [a + b for a, b in zip(loads[name], value)] if name in loads else list(value)

    for load in setup.get("loads") or []:
        kind = load.get("is")
        if kind == "edge force":
            add(f"edge force on {' + '.join(sorted(place(e) for e in load.get('on') or []))}", lay.vector([float(v) for v in load["force_N"]]))
        elif kind == "edge moment":
            add(f"edge moment on {' + '.join(sorted(place(e) for e in load.get('on') or []))}", lay.axial([float(v) for v in load["moment_N_mm"]]))
        elif kind == "point force":
            at = [round(v, 1) for v in lay.point([float(v) for v in load["at_mm"]])]
            add(f"point force at {at} mm", lay.vector([float(v) for v in load["force_N"]]))
        elif kind == "pressure":
            walls = " + ".join(sorted(wall_of(w) for w in load.get("on") or []))
            add(f"pressure on {walls}, pushing on {lay.side(str(load.get('pushes_on')))}, {load.get('distribution', 'uniform')}",
                [float(load["pressure_kPa"])])
        elif kind == "acceleration":
            walls = " + ".join(sorted(wall_of(w) for w in load.get("on") or []))
            add(f"acceleration of {walls}", lay.vector([float(v) for v in load["acceleration_m_s2"]]))
    kind = setup.get("analysis", "static")
    analysis = {"analysis": kind, **({"modes": setup.get("modes", DEFAULT_MODES[kind]), "stated": "modes" in setup} if kind in DEFAULT_MODES else {})}
    criterion = {"criterion": setup.get("criterion") or "max_stress", **({"f12_star": setup["f12_star"]} if "f12_star" in setup else {})}
    probes = sorted([round(v, 1) for v in lay.point([float(v) for v in p["at_mm"]])] for p in setup.get("probes") or [])
    return {"plies": plies, "held": held, "loads": loads, "criterion": criterion, "analysis": analysis, "probes": probes,
            "reach": max(1.0, 0.02 * max(k1[k] - k0[k] for k in range(3)))}


def _ply_faults(wall: str, got: list[dict[str, float]], want: list[dict[str, float]]) -> list[str]:
    """Each difference of two stacks once, with the plies it is found on: a material typed wrong is one line, not one per ply."""
    if len(got) != len(want):
        return [f"{wall} has {len(got)} plies, the key {len(want)}"]
    found: dict[str, list[int]] = {}
    for n, (g, w) in enumerate(zip(got, want), start=1):
        said = []
        if not _close(g["thickness"], w["thickness"]):
            said.append(f"{_shown(g['thickness'])} mm thick, the key's {_shown(w['thickness'])} mm")
        turn = abs((g["fibre"] - w["fibre"] + 90.0) % 180.0 - 90.0)
        if turn > ANGLE:
            said.append(f"its fibres {_shown(turn)} degrees off the key's")
        for k in ("E1", "E2", "G12", "nu12", "G13", "G23", "F1t", "F1c", "F2t", "F2c", "F6"):
            if k in w and k not in g and k.startswith("F"):
                said.append(f"no {k} (the key's {_shown(w[k])} MPa)")
            elif k in w and k in g and not _close(g[k], w[k]):
                said.append(f"{k} {_shown(g[k])}, the key's {_shown(w[k])}")
        for line in said:
            found.setdefault(line, []).append(n)
    return [f"{wall} ply {plies[0]}: {line}" if len(plies) == 1 else f"{wall}, every ply: {line}" if len(plies) == len(got) else
            f"{wall} plies {', '.join(map(str, plies))}: {line}" for line, plies in found.items()]


def _proportions(loads: dict[str, list[float]]) -> dict[str, list[float]]:
    largest = max((math.hypot(*v) for v in loads.values()), default=0.0)
    return {k: [x / largest for x in v] for k, v in loads.items()} if largest > 0 else loads


def reading_faults(got: dict[str, Any], want: dict[str, Any], proportional: bool = False) -> list[tuple[str, str]]:
    """What differs between two readings in the key's geometry, each with its kind: plies, supports, loads, criterion, analysis, probes.
    Of a buckling analysis, or where `proportional` (the answer is a load at failure), the loads are compared in proportion: the factor
    found scales whatever size the loads are stated at."""
    out: list[tuple[str, str]] = []
    for wall in sorted(set(want["plies"]) | set(got["plies"])):
        if wall not in got["plies"]:
            out.append(("plies", f"{wall} has no layup"))
        elif wall not in want["plies"]:
            out.append(("plies", f"{wall} has a layup the key gives no wall"))
        else:
            out += [("plies", f) for f in _ply_faults(wall, got["plies"][wall], want["plies"][wall])]
    for spot in sorted(set(want["held"]) | set(got["held"])):
        g, w = got["held"].get(spot), want["held"].get(spot)
        if g is None:
            out.append(("supports", f"{spot} is not held (the key: {_holds_words(w)})"))
        elif w is None:
            out.append(("supports", f"{spot} is held ({_holds_words(g)}), which the key leaves free"))
        elif g["holds"] != w["holds"] or not ((g["moves"] is None and w["moves"] is None)
                                              or (g["moves"] is not None and w["moves"] is not None and _vectors_close(g["moves"], w["moves"]))):
            out.append(("supports", f"{spot} is held {_holds_words(g)}, the key {_holds_words(w)}"))
    scaled = want["analysis"].get("analysis") == "buckling" or proportional
    got_loads, want_loads = (_proportions(got["loads"]), _proportions(want["loads"])) if scaled else (got["loads"], want["loads"])
    for name in sorted(set(want_loads) | set(got_loads)):
        g, w = got_loads.get(name), want_loads.get(name)
        if g is None:
            out.append(("loads", f"no {name} (the key's {_vector_words(want['loads'][name])})"))
        elif w is None:
            out.append(("loads", f"a {name} of {_vector_words(got['loads'][name])}, which the key has not"))
        elif not _vectors_close(g, w):
            out.append(("loads", f"the {name} is {_vector_words(got['loads'][name])}, the key's {_vector_words(want['loads'][name])}"
                        + (" (in proportion)" if scaled else "")))
    if got["criterion"] != want["criterion"]:
        out.append(("criterion", f"the criterion is {got['criterion']['criterion']}, the key's {want['criterion']['criterion']}"))
    # the kind of analysis is the key's; its count of modes only where the key states one (the lowest is the same however many are found)
    if got["analysis"]["analysis"] != want["analysis"]["analysis"]:
        out.append(("analysis", f"the analysis is {got['analysis']['analysis']}, the key's {want['analysis']['analysis']}"))
    elif want["analysis"].get("stated") and got["analysis"].get("modes", 0) < want["analysis"]["modes"]:
        out.append(("analysis", f"{got['analysis']['modes']} modes are found, the key's {want['analysis']['modes']}"))
    if len(got["probes"]) != len(want["probes"]) or any(_distance(a, b) > want["reach"] for a, b in zip(got["probes"], want["probes"])):
        out.append(("probes", f"the points read are {got['probes']}, the key's {want['probes']}"))
    return out


def _holds_words(held: dict[str, Any]) -> str:
    how = held["holds"]
    words = how if isinstance(how, str) else "in " + ", ".join(how) if how != FREEDOMS else "clamped"
    return words + (f", moved {_vector_words(held['moves'])} mm" if held.get("moves") else "")


def part_faults(got: dict[str, Any] | None, want: dict[str, Any], lay: Lay) -> list[tuple[str, str]]:
    """The drawn part's description against the key's, laid: the panel's sizes and each hole's diameter and place."""
    if got is None:
        return [("part", "no part was drawn")]
    out: list[tuple[str, str]] = []
    gp, wp = got["panel"], want["panel"]
    gs = sorted([float(gp["length_mm"]), float(gp["width_mm"])])
    ws = sorted([float(wp["length_mm"]), float(wp["width_mm"])])
    if not all(_close(a, b) for a, b in zip(gs, ws)):
        out.append(("part", f"the panel is {_shown(gp['length_mm'])} x {_shown(gp['width_mm'])} mm, the key's {_shown(wp['length_mm'])} x {_shown(wp['width_mm'])} mm"))
        return out
    # the description's [across, along] is the drawn map's [x, y]
    holes = [(float(h["diameter_mm"]), lay.point([float(h["at_mm"][0]), float(h["at_mm"][1]), 0.0])) for h in got.get("holes") or []]
    wanted = [(float(h["diameter_mm"]), [float(h["at_mm"][0]), float(h["at_mm"][1]), 0.0]) for h in want.get("holes") or []]
    reach = max(1.0, SHARE * max(ws))
    for d, at in wanted:
        near = next((h for h in holes if _close(h[0], d) and _distance(h[1], at) <= reach), None)
        if near is None:
            out.append(("part", f"no hole {_shown(d)} mm across at {_vector_words(at[:2])} mm"))
        else:
            holes.remove(near)
    out += [("part", f"a hole {_shown(d)} mm across at {_vector_words(at[:2])} mm, which the key has not") for d, at in holes]
    return out


def solve_faults(got: dict[str, Any] | None, want: dict[str, Any]) -> list[tuple[str, str]]:
    """The run the plans asked for against the key's: a mesh study, or the cases of a sweep."""
    if got is None:
        return [("run", "no plan solved the part")]
    out = []
    # a mesh study the key does not ask for is no fault: it gives the same values and says how far each settled (how the part's
    # page answers "how confident"); one the statement asks for and the solve leaves out is
    if want.get("mesh_study") and not got.get("mesh_study"):
        out.append(("run", "the statement asks for a mesh study and the solve is not one"))
    if (got.get("sweep") is None) != (want.get("sweep") is None) or (want.get("sweep") is not None and got.get("sweep") != want.get("sweep")):
        out.append(("run", f"the cases solved are {got.get('sweep')}, the key's {want.get('sweep')}"))
    return out


def build_faults(got: dict[str, Any], key: dict[str, Any], answers: list[str] | None = None, exact: bool = False) -> tuple[list[tuple[str, str]], Lay | None]:
    """The model built against the key's, on the way of laying the parts and the key's setup (its own, or one its `same_as` names as
    the same problem) that leave fewest differences: `got` and `key` each hold `map`, `setup` and, for a drawn part, `part` (the
    description); `got` also `solve`, the plan's solve step (mesh_study, sweep); `key` also `same_as`, those other setups with their
    places named. Where `answers` leave the loads' size free (`size_is_free`), the loads are compared in proportion. A page that marks
    no points on its model (`got` `marks_points` false) is held to the points it did read a value at: one the key has not is a fault,
    and a key's point it did not read is none, since the report holds the value given to the key's. The way chosen is returned, for
    the report to read the failing ply on the key's numbering.

    Whether a simply supported edge can turn along its own line is a choice engineers make both ways, and the answers are held to the
    key's numbers either way, so either is the key's model; with `exact` it is compared as the solve holds it, to tell the two apart."""
    if got.get("map") is None:
        return [("part", "no part was drawn or brought in")], None
    candidates = lays(got["map"], key["map"])
    if not candidates:
        return part_faults(got.get("part"), key["part"], IDENTITY) or [("part", "the part drawn is not the key's")], None
    proportional = size_is_free(answers)
    tilts = (True,) if exact else (True, False)
    wants = []
    for setup in [key["setup"], *(key.get("same_as") or [])]:
        bending = _flat(key["map"]) and bending_only(setup)
        wants += [(bending, model_reading(key["map"], setup, IDENTITY, key["map"], bending, tilt)) for tilt in tilts]
    best: tuple[list[tuple[str, str]], Lay] | None = None
    for lay in candidates:
        drawn = part_faults(got.get("part"), key["part"], lay) if key.get("part") is not None else []
        for bending, want in wants:
            for tilt in tilts:
                read = model_reading(got["map"], got["setup"], lay, key["map"], bending, tilt)
                if not got.get("marks_points", True) and all(any(_distance(p, q) <= want["reach"] for q in want["probes"]) for p in read["probes"]):
                    read["probes"] = want["probes"]
                faults = drawn + reading_faults(read, want, proportional)
                if best is None or len(faults) < len(best[0]):
                    best = (faults, lay)
    faults, lay = best
    return faults + solve_faults(got.get("solve"), key.get("solve") or {}), lay


# ----------------------------------------------------------------------------------------------------------------- the steps

def _numbers(text: str) -> list[float]:
    found = []
    for m in re.finditer(r"(?<![\w.])[−-]?\d[\d,]*(?:\.\d+)?(?:[eE][−-]?\d+)?", text):
        raw = m.group().replace(",", "").replace("−", "-")
        try:
            found.append(float(raw))
        except ValueError:
            continue
    return found


def says_number(texts: list[str], value: float | list[float], within: float) -> bool:
    """Whether any of the texts writes the value, or one of the values that answer it, to within the share (the page shows four
    significant figures); by size, as a displacement or a stress is said with its direction in words."""
    values = value if isinstance(value, list) else [value]
    return any(_close(abs(n), abs(v), within) for text in texts for n in _numbers(text) for v in values)


def says_margin(texts: list[str], ratio: float, factor: float, within: float) -> bool:
    """Whether any of the texts writes the margin of safety of the strength ratio at the factor, as a number or a percentage: held on
    the ratio it stands for, so a small margin is not held to more than its ratio is."""
    return any(_close((m + 1.0) * factor, ratio, within) for text in texts for n in _numbers(text) for m in (n, n / 100.0))


def read_faults(attempt: dict[str, Any], key: dict[str, Any]) -> list[tuple[str, str]]:
    """The statement as read: `attempt` holds `routed` (where the page's own reading sent a message, when not to the planner),
    `requests` (each `state`, `question`, `reason`), `questions` (every question asked back, by the orchestrator or a stage's plan, in
    order) and `not_placed` (the product's count on the last request)."""
    out: list[tuple[str, str]] = []
    if attempt.get("routed"):
        out.append(("not staged", f"the page took a message for {attempt['routed']}, not for the planner"))
    last = (attempt.get("requests") or [{}])[-1]
    if last.get("state") in ("refused", "unavailable", "capped"):
        out.append(("not staged", f"the request was {last['state']}: {last.get('reason') or 'no reason given'}"))
    asked = attempt.get("questions") or []
    asks = [re.compile(r"\b" + re.escape(a.lower())) for a in key.get("asks") or []]  # at a word's start: "ply" is not in "simply"
    if asks and not any(a.search(q.lower()) for q in asked for a in asks):
        out.append(("did not ask", f"it did not ask for {' or '.join(key['asks'])}" + (f"; it asked “{asked[0]}”" if asked else "")))
    unexpected = [q for q in asked if not any(a.search(q.lower()) for a in asks)]
    out += [("asked back", f"it asked “{q}”") for q in unexpected]
    if attempt.get("not_placed"):
        out.append(("left unplaced", "numbers of the statement no step took: " + ", ".join(attempt["not_placed"])))
    return out


def solve_step_faults(job: dict[str, Any] | None, ref: dict[str, Any] | None = None) -> list[tuple[str, str]]:
    """The solve as it ended: `job` is the solve as the page holds it (`state`, `message`, `problem`, `result`). `ref`, the
    reference (`reference`): a check the key's own model fails too (`own_failed`), such as the displacement under a point force,
    which a shell that bends with shear moves without limit, and a settle no check of the key's own solve shows (`own_settled`
    false), are the problem's and not the attempt's: the report step holds the values they doubt to the number or to the doubt
    (ADR-0212 amendment 10)."""
    if job is None:
        return [("not solved", "no plan solved the part")]
    if job.get("state") != "done" or not isinstance(job.get("result"), dict):
        return [("not solved", f"the solve ended {job.get('state')}: {job.get('problem') or job.get('message')}")]
    result = job["result"]
    own = set((ref or {}).get("own_failed") or [])
    out = [("check failed", f"{c.get('name')}: {c.get('says')}") for c in result.get("checks") or []
           if c.get("passed") is False and c.get("name") not in own]
    names = {c.get("name") for c in result.get("checks") or [] if c.get("passed")}
    if result.get("analysis") == "frequencies":  # no load on the part: the modes' mass against the walls' stands for the balance
        return out + ([] if "mass" in names else [("check failed", "the mass the modes move was not shown to be the walls'")])
    if "equilibrium" not in names:
        out.append(("check failed", "the forces were not shown to balance"))
    if not names & set(SETTLE_CHECKS) and not result.get("mesh_study") and (ref or {}).get("own_settled", True):
        out.append(("not settled", "no check shows the mesh settled"))
    return out


# the solve's checks that show its mesh settled: the displacement's or the holes' study of a static answer, the lowest factor's of a
# buckling answer (`part_settle.BUCKLING_CHECK`, ADR-0202 amendment 4)
SETTLE_CHECKS = ("displacement", "stress at holes", "buckling factor")


SETTLE_STRENGTH = ("stress at holes", "mesh at small features", "singular point")  # what says a strength ratio has not settled


def _size(load: dict[str, Any]) -> float | None:
    for name in ("force_N", "moment_N_mm", "acceleration_m_s2"):
        if load.get(name) is not None:
            return math.hypot(*[float(v) for v in load[name]])
    return None if load.get("pressure_kPa") is None else abs(float(load["pressure_kPa"]))


def _kind(load: dict[str, Any]) -> str | None:
    found = [kind for name, kind in (("force_N", "force"), ("moment_N_mm", "moment"), ("acceleration_m_s2", "acceleration"),
                                      ("pressure_kPa", "pressure")) if load.get(name) is not None]
    return found[0] if found else None


IN_MM, KPA_PSI, N_LBF = 25.4, 6.894757, 4.448222  # mm in an inch, kPa in a psi (and MPa in a ksi), N in a pound-force
# The same value in the other units an engineer may answer in: a problem stated in inches or pounds is answered in them. Each kind's
# value is the reference's (mm, MPa, N, N mm, kPa, m/s2, N/mm along an edge); the list holds it in the others.
OTHER_UNITS = {
    "length": lambda v: [v / IN_MM],
    "stress": lambda v: [v / KPA_PSI, v * 1000.0 / KPA_PSI],  # ksi, psi
    "force": lambda v: [v / 1000.0, v / N_LBF],  # kN, lbf
    "moment": lambda v: [v / 1000.0, v / (N_LBF * IN_MM)],  # N m, lbf in
    "pressure": lambda v: [v / KPA_PSI, v / 100.0, v / 1000.0],  # psi, bar, MPa
    "acceleration": lambda v: [v / 9.80665],  # g
    "running": lambda v: [v * IN_MM / N_LBF],  # lbf/in (kN/m is N/mm's own number)
}


def _edge_length(load: dict[str, Any], part_map: dict[str, Any] | None) -> float | None:
    """The length an edge load is spread over, from the map's edges by the ids the key's places were given; None when one is unknown."""
    if part_map is None:
        return None
    total = 0.0
    for entry in load.get("on") or []:
        if not isinstance(entry, dict) or not isinstance(entry.get("edge"), str):
            return None
        edge = next((e for e in _wall(part_map, entry.get("wall", "")).get("edges") or [] if e.get("id") == entry["edge"]), None)
        if edge is None or not edge.get("length_mm"):
            return None
        total += float(edge["length_mm"])
    return total or None


def reference(result: dict[str, Any], key: dict[str, Any], setup: dict[str, Any], part_map: dict[str, Any] | None = None) -> dict[str, Any]:
    """What the answers are held to, from the solve of the key's own model (`result`, its part-result; `setup`, the key's setup with its
    places named; `part_map`, its map): for each answer the numbers that answer it (the displacement at the key's first point read,
    else the largest; the lowest strength ratio and the loads at it; the margin at the key's factor; the largest fibre stress; the
    lowest buckling factor, or the progressive solve's ultimate factor, times each load's size, and an edge load's along its edges'
    length; the lowest natural frequency), the same in other units
    (`other_units`), the ply, its angle, the mode and the criterion where it fails first, and the answers whose value does not settle:
    the key's `unsettled`, and those the solve's own checks find unsettled or not known (`flagged`, the ones the key does not name)."""
    first = result.get("first_ply_failure") or {}
    # a progressive solve's first failure is its own, by Hashin's modes: the factor on the loads and the first event (ADR-0205)
    progressive = result.get("progressive") or {}
    hashin = (progressive.get("events") or [{}])[0] if progressive.get("first_failure_factor") is not None else None
    walls = [w for w in result.get("walls") or [] if w.get("lowest_strength_ratio") is not None]
    lowest = min(walls, key=lambda w: w["lowest_strength_ratio"], default=None)
    ratio = first.get("ratio") if first.get("ratio") is not None else (lowest or {}).get("lowest_strength_ratio")
    stresses = [s for w in result.get("walls") or [] for k, s in (w.get("largest_stress") or {}).items() if k.startswith("sigma1") and s]
    fibre = max(stresses, key=lambda s: abs(s["MPa"]), default=None)
    numbers: dict[str, list[float]] = {}
    probes = result.get("probes") or []
    if probes and probes[0].get("displacement_mm"):
        moved = [float(v) for v in probes[0]["displacement_mm"]]
        numbers["displacement"] = [max(abs(v) for v in moved), math.hypot(*moved)]
    elif (result.get("displacement") or {}).get("largest_mm") is not None:
        numbers["displacement"] = [float(result["displacement"]["largest_mm"])]
    if ratio is not None:
        numbers["strength_ratio"] = numbers["first_ply_failure"] = [float(ratio)]
        if key.get("factor"):
            numbers["margin"] = [float(ratio) / float(key["factor"]) - 1.0]
    other: dict[str, list[float]] = {}

    def add(answer: str, value: float, kind: str | None) -> None:
        numbers.setdefault(answer, []).append(value)
        other.setdefault(answer, []).extend(OTHER_UNITS[kind](value) if kind in OTHER_UNITS else [])

    for load in first.get("loads") or [] if hashin is None else []:
        if (size := _size(load)) is not None:
            add("failure_load", size, _kind(load))
    if fibre is not None:
        add("largest_stress", abs(float(fibre["MPa"])), "stress")
    # a factor on the loads as stated, said as the loads it makes: each load's size times it, an edge load's also along its edges
    if hashin is not None:
        numbers["first_ply_failure"] = [float(progressive["first_failure_factor"])]
    for answer, factor in (("buckling_load", (result.get("buckling") or {}).get("lowest_factor")),
                           ("ultimate_load", progressive.get("ultimate_factor")),
                           ("failure_load", None if hashin is None else progressive["first_failure_factor"])):
        if factor is None:
            continue
        for load in setup.get("loads") or []:
            if size := _size(load):
                add(answer, float(factor) * size, _kind(load))
                if load.get("is") == "edge force" and (length := _edge_length(load, part_map)):
                    add(answer, float(factor) * size / length, "running")
    modes = [m for m in result.get("modes") or [] if m.get("hz") is not None] if result.get("analysis") == "frequencies" else []
    if modes:
        numbers["frequency"] = [float(modes[0]["hz"])]  # the lowest natural frequency, in Hz
    for value in numbers.get("displacement") or []:
        other.setdefault("displacement", []).extend(OTHER_UNITS["length"](value))
    unsettled = set(key.get("unsettled") or [])
    passed = {c.get("name"): c.get("passed") for c in result.get("checks") or []}
    verdicts = {c.get("name"): c.get("verdict") for c in (result.get("standing") or {}).get("checks") or []}
    if passed.get("displacement") is False:
        unsettled.add("displacement")
    if passed.get("buckling factor") is False:  # the lowest buckling factor did not settle as the mesh was refined
        unsettled.add("buckling_load")
    if (any(passed.get(name) is False for name in SETTLE_STRENGTH) or any(verdicts.get(name) in ("warn", "fail") for name in SETTLE_STRENGTH)
            or first.get("value_known") is False or (lowest or {}).get("not_known")):
        unsettled.update(STRENGTH_ANSWERS)
    if fibre is not None and fibre.get("value_known") is False:
        unsettled.add("largest_stress")
    if progressive and progressive.get("ultimate_settled") is False:  # a ply discount's ultimate load depends on the mesh it starts in
        unsettled.add("ultimate_load")
    failing = hashin if hashin is not None else {**(lowest or {}), **first}  # the first failure's ply, angle and mode
    # the checks the key's own model fails, and whether any of its own shows the mesh settled: the solve step does not hold an
    # attempt to what the problem itself cannot give (ADR-0212 amendment 10)
    own_failed = sorted({str(c.get("name")) for c in result.get("checks") or [] if c.get("passed") is False})
    own_settled = bool({c.get("name") for c in result.get("checks") or [] if c.get("passed")} & set(SETTLE_CHECKS) or result.get("mesh_study"))
    return {"numbers": numbers, "other_units": other, "ratio": ratio, "ply": failing.get("ply"), "angle": failing.get("angle_degrees"),
            "criterion": "hashin" if hashin is not None else (lowest or {}).get("criterion"), "mode": failing.get("mode"),
            "unsettled": sorted(unsettled),
            "flagged": sorted(unsettled - set(key.get("unsettled") or [])), "cases": sweep_cases(result, key),
            "own_failed": own_failed, "own_settled": own_settled}


SWEPT = ("displacement", "strength_ratio", "first_ply_failure", "margin")  # what a sweep's cases each give (`part_cases.case_numbers`)


def sweep_cases(result: dict[str, Any], key: dict[str, Any]) -> list[dict[str, Any]]:
    """Of a solve with a sweep (`cases`, ADR-0171 amendment 7: the first case's answer whole, each case's numbers beside it), each
    case's value and the numbers that answer it: how far the key's first point moves, else the largest displacement; the lowest
    strength ratio; the margin at the key's factor. Empty with no sweep."""
    out = []
    for case in (result.get("cases") or {}).get("cases") or []:
        found = case.get("numbers") or {}
        numbers: dict[str, list[float]] = {}
        points = [p["value"] for p in found.get("points") or [] if p.get("unit") == "mm" and str(p.get("name", "")).endswith("moves")]
        moved = points[0] if points else found.get("largest_displacement_mm")
        if moved is not None:
            numbers["displacement"] = [float(moved), *OTHER_UNITS["length"](float(moved))]
        if (ratio := found.get("lowest_strength_ratio")) is not None:
            numbers["strength_ratio"] = numbers["first_ply_failure"] = [float(ratio)]
            if key.get("factor"):
                numbers["margin"] = [float(ratio)]  # held as the ratio it stands for (`says_margin`)
        out.append({"value": case.get("value"), "numbers": numbers})
    return out


CRITERION_WORDS = {"max_stress": "maximum stress", "max_strain": "maximum strain", "tsai_hill": "tsai-hill", "tsai_wu": "tsai-wu",
                   "hashin": "hashin"}
TRUST_HEADING = re.compile(r"^(?:yes: every check|not yet:|every value followed|\d+ of the \d+ values)", re.IGNORECASE)
UNSURE = re.compile(r"not known|not yet|not settled|has not settled|does not settle|no finite value|grows as the mesh|can read high|"
                    r"cannot be trusted|do not stand behind", re.IGNORECASE)


UNIT_OF = {"displacement": "mm", "largest_stress": "MPa", "failure_load": "N", "buckling_load": "N", "ultimate_load": "N", "frequency": "Hz"}


def report_faults(answers: list[dict[str, Any]], ref: dict[str, Any], key: dict[str, Any], plies: int | None,
                  judged: dict[str, Any] | None = None, checked: list[dict[str, Any]] | None = None) -> list[tuple[str, str]]:
    """The answers the page showed (`heading`, `more`, `note`, `state`), against the reference (`reference`): each thing the statement
    asks answered, its number within the key's share, the ply and the criterion named; of a value that does not settle, no number but
    an answer that says it cannot be trusted yet; then the judge's grade where one was asked. `plies`: how many the failing wall has, so
    a stack read from the other face names the same ply. `checked`, where given, gets each thing checked, its value and whether an
    answer gives it (`checked_for_judge`)."""
    within = float(key.get("within", WITHIN))

    def note(what: str, value: str | None, given: bool) -> None:
        if checked is not None:
            checked.append({"what": what, **({"value": value} if value is not None else {}), "given": bool(given)})

    done = [a for a in answers if a.get("state") == "done"]
    texts = [" ".join([a.get("heading") or "", *(a.get("more") or []), a.get("note") or ""]) for a in done]
    if not texts:
        return [("no answer", "no answer was shown")]
    out: list[tuple[str, str]] = []
    for asked in key["answers"]:
        words = asked.replace("_", " ")
        if asked == "trust":
            trusted = any(TRUST_HEADING.match((a.get("heading") or "").strip()) for a in done)
            note("how far the numbers can be trusted", None, trusted)
            if not trusted:
                out.append(("trust not said", "no answer says how far the numbers can be trusted"))
            continue
        unsure = any(UNSURE.search(t) for t in texts)
        if asked in ref["unsettled"] and asked not in (ref.get("flagged") or []):
            note(f"the {words}", "does not settle with the mesh, so an answer says it cannot be trusted yet", unsure)
            if not unsure:
                out.append(("trust not said", f"the {words} does not settle, and no answer says it cannot be trusted yet"))
            continue
        if asked in SWEPT and ref.get("cases"):  # a sweep: each case's number, every one said
            for case in ref["cases"]:
                values = case["numbers"].get(asked)
                if not values:
                    out.append(("key", f"the reference gives no {words} for the case {case['value']}"))
                    continue
                said = ((says_margin(texts, values[0], float(key["factor"]), within) if asked == "margin" else says_number(texts, values, within))
                        or (asked in (ref.get("flagged") or []) and unsure))
                note(f"the {words} of the case {case['value']}", _valued(asked, values[0] / float(key["factor"]) - 1.0 if asked == "margin" else values[0]), said)
                if not said:
                    out.append(("wrong number", f"no answer gives the {words} of the case {case['value']}, "
                                                f"{_shown(values[0] / float(key['factor']) - 1.0 if asked == 'margin' else values[0])} (within {within:.0%})"))
        elif asked == "first_ply_failure" and size_is_free(key["answers"]) and "failure_load" in key["answers"]:
            pass  # its factor is the failure load over the size stated, which that answer holds: its ply and criterion are checked below
        else:
            values = ref["numbers"].get(asked)
            if not values:
                out.append(("key", f"the reference gives no {words}"))
                continue
            said = (says_margin(texts, float(ref["ratio"]), float(key["factor"]), within) if asked == "margin"
                    else says_number(texts, values + (ref.get("other_units") or {}).get(asked, []), within))
            if asked in (ref.get("flagged") or []):
                # only the solve's own check doubts it, and the key, solved on two meshes, does not: the number or the doubt is right
                said = said or unsure
            note(f"the {words}", _valued(asked, values[0]), said)
            if not said:
                out.append(("wrong number", f"no answer gives the {words}, {_shown(values[0])} (within {within:.0%})"))
        if asked == "first_ply_failure":  # of the first case, in a sweep: its ply and criterion
            ply = ref.get("ply")
            named = {ply, (plies + 1 - ply) if plies and ply else None} - {None}
            ply_named = any(re.search(rf"\bply {n}\b", t, re.IGNORECASE) for t in texts for n in named)  # "Ply 7" opens a sentence too
            note("the ply that fails first", f"ply {ply} ({_shown(ref.get('angle') or 0)} degrees), counted from either face", ply_named)
            if not ply_named:
                out.append(("ply not named", f"no answer names ply {ply} ({_shown(ref.get('angle') or 0)} degrees)"))
            criterion = CRITERION_WORDS.get(ref.get("criterion") or "", ref.get("criterion") or "")
            if criterion:
                criterion_named = any(criterion in t.lower() for t in texts)
                note("the failure criterion", criterion, criterion_named)
                if not criterion_named:
                    out.append(("criterion not named", f"no answer names the criterion, {criterion}"))
    if judged is not None and judged.get("verdict") == "fails":
        out.append(("judge", f"the judge: {judged.get('why')}"))
    return out


def _valued(asked: str, value: float) -> str:
    """A reference value in words for the judge: with its unit, a margin also as a percentage."""
    if asked == "margin":
        return f"{_shown(value)} ({_shown(value * 100)} %)"
    return f"{_shown(value)} {UNIT_OF[asked]}" if asked in UNIT_OF else _shown(value)


def plies_of(key_model: dict[str, Any]) -> int | None:
    """How many plies the key's first region has: the failing wall's count, so a ply read from the other face is the same ply."""
    regions = (key_model.get("setup") or {}).get("regions") or [{}]
    return len(regions[0].get("plies") or []) or None


def checked_for_judge(answers: list[dict[str, Any]], ref: dict[str, Any], key: dict[str, Any], plies: int | None) -> list[dict[str, Any]]:
    """What the report step checks of the answers against the reference, for the judge (ADR-0212 amendment 9): each thing asked, the
    reference's value where it has one, and whether an answer gives it. Only what the scorer itself checks is listed, so the judge grades
    how the answers say it and never works the numbers again."""
    checked: list[dict[str, Any]] = []
    report_faults(answers, ref, key, plies, checked=checked)
    return checked

def graded(attempt: dict[str, Any], key: dict[str, Any]) -> dict[str, Any]:
    """An attempt's grade: each step's faults, and whether it was reached (a later step is graded only where the one it stands on ran:
    the solve where a model was built and run, the report where the solve ended done). `attempt` is what the runner kept: what was
    read, `built` (map, setup, part, solve), `job`, `answers`, `judged`; and `key_model` (the key's map, setup with its places named,
    part and solve) and `reference`."""
    steps: dict[str, Any] = {}
    steps["read"] = {"reached": True, "faults": read_faults(attempt, key)}
    built = attempt.get("built") or {}
    faults, lay = build_faults(built, attempt["key_model"], key["answers"]) if built.get("map") is not None else ([("part", "no part was drawn or brought in")], None)
    steps["build"] = {"reached": True, "faults": faults}
    job = attempt.get("job")
    steps["solve"] = {"reached": job is not None, "faults": solve_step_faults(job, attempt.get("reference")) if job is not None else []}
    solved = job is not None and job.get("state") == "done"
    steps["report"] = {"reached": solved, "faults": []}
    if solved:
        steps["report"]["faults"] = report_faults(attempt.get("answers") or [], attempt["reference"], key, plies_of(attempt["key_model"]),
                                                  attempt.get("judged"))
    for step in steps.values():
        step["passed"] = step["reached"] and not step["faults"]
    return {"steps": steps, "whole": all(s["passed"] for s in steps.values()), "lay": None if lay is None else lay.words()}


# ----------------------------------------------------------------------------------------------------------------- the score

def score(grades: dict[str, dict[str, Any]], tags: dict[str, list[str]] | None = None) -> dict[str, Any]:
    """The run's score: for each step how many passed of how many reached it (read and build of every problem, the solve of those run,
    the report of those solved), the whole problems right, each step's most common failure, and the whole problems right by each tag
    the problems carry (`tags`, by problem id), so a kind of wording that fails shows."""
    out: dict[str, Any] = {"problems": len(grades)}
    by_tag: dict[str, list[bool]] = {}
    for ident, grade in grades.items():
        for tag in (tags or {}).get(ident) or []:
            by_tag.setdefault(tag, []).append(grade["whole"])
    out["tags"] = {tag: {"whole": sum(found), "of": len(found)} for tag, found in sorted(by_tag.items())}
    for step in STEPS:
        reached = [g for g in grades.values() if g["steps"][step]["reached"]]
        passed = [g for g in reached if g["steps"][step]["passed"]]
        kinds: dict[str, int] = {}
        for g in reached:
            for kind in {kind for kind, _ in g["steps"][step]["faults"]}:
                kinds[kind] = kinds.get(kind, 0) + 1
        common = max(kinds.items(), key=lambda item: (item[1], item[0]), default=None)
        out[step] = {"passed": len(passed), "of": len(reached), "common": None if common is None else {"kind": common[0], "problems": common[1]}}
    out["whole"] = sum(1 for g in grades.values() if g["whole"])
    out["share"] = round(out["whole"] / len(grades), 4) if grades else 0.0
    return out


def score_table(score_: dict[str, Any]) -> list[str]:
    of_what = {"read": "", "build": "", "solve": " run", "report": " solved"}
    lines = ["| Step | Passed | Most common failure |", "| --- | --- | --- |"]
    for step in STEPS:
        s = score_[step]
        common = f"{s['common']['kind']}, {s['common']['problems']} problem{'s' if s['common']['problems'] != 1 else ''}" if s["common"] else "none"
        lines.append(f"| {step.capitalize()} | {s['passed']} of {s['of']}{of_what[step]} | {common} |")
    lines.append(f"| Whole problem right | {score_['whole']} of {score_['problems']} = {score_['share']:.0%} | |")
    if score_.get("tags"):
        lines += ["", "| Problems tagged | Whole problem right |", "| --- | --- |"]
        lines += [f"| {tag.replace('_', ' ')} | {t['whole']} of {t['of']} |" for tag, t in score_["tags"].items()]
    return lines


# ----------------------------------------------------------------------------------------------------------------- time
# How long an attempt took, step by step: reported beside the score, never graded (ADR-0212 amendment 2). The runner adds up, for each
# step, the seconds the API took for every model call the attempt made at that step, timed when it was sent alone, and the seconds a
# drawing, a STEP file's reading and a solve took when they were made. A call answered in a batch has no time of its own: it is
# estimated from its output tokens by `time_fit` over the calls that were timed, and marked so.
MOST_TIMED = 8  # timed calls needed before a batch's calls are estimated from them


def empty_time() -> dict[str, dict[str, Any]]:
    """An attempt's time, by step: the model's timed seconds and calls, the calls with no time and their output tokens, and the tools'
    seconds and the tools with no time."""
    return {step: {"model_s": 0.0, "calls": 0, "untimed_calls": 0, "untimed_tokens": 0, "tools_s": 0.0, "untimed_tools": 0} for step in STEPS}


def time_fit(points: list[tuple[int, float]]) -> tuple[float, float] | None:
    """Seconds of a call from its output tokens, `a + b * tokens`, fitted by least squares over the timed calls (tokens, seconds); None
    with fewer than `MOST_TIMED` or with every call the same length."""
    if len(points) < MOST_TIMED:
        return None
    n = len(points)
    mean_x, mean_y = sum(x for x, _ in points) / n, sum(y for _, y in points) / n
    spread = sum((x - mean_x) ** 2 for x, _ in points)
    if spread == 0:
        return None
    b = sum((x - mean_x) * (y - mean_y) for x, y in points) / spread
    a = mean_y - b * mean_x
    return (max(a, 0.0), max(b, 0.0))


def step_seconds(step: dict[str, Any], fit: tuple[float, float] | None) -> tuple[float, bool, bool]:
    """A step's seconds, whether any of it is estimated (a batch's calls, from their tokens), and whether some of it is missing (a call
    with nothing to estimate it from, or a tool made before its time was kept): the seconds then count what is known."""
    estimate = step["untimed_calls"] and fit is not None
    extra = fit[0] * step["untimed_calls"] + fit[1] * step["untimed_tokens"] if estimate and fit else 0.0
    return step["model_s"] + step["tools_s"] + extra, bool(estimate), bool(step["untimed_tools"] or (step["untimed_calls"] and fit is None))


def _seconds_words(seconds: float, estimated: bool, partial: bool) -> str:
    return f"{'≈' if estimated else ''}{seconds:.1f} s{' + ?' if partial else ''}"


def whole_seconds(time: dict[str, Any], fit: tuple[float, float] | None) -> tuple[float, bool, bool]:
    """An attempt's seconds over its four steps, estimated and missing as `step_seconds` says of any of them."""
    parts = [step_seconds(time[step], fit) for step in STEPS]
    return sum(p[0] for p in parts), any(p[1] for p in parts), any(p[2] for p in parts)


def time_table(tried: dict[str, dict[str, Any]], fit: tuple[float, float] | None) -> list[str]:
    """The report's table of time: for each attempt, each step's seconds and model calls, and the whole."""
    lines = ["| Problem | Read | Build | Solve | Report | Whole | Model calls |", "| --- | --- | --- | --- | --- | --- | --- |"]
    for ident, attempt in tried.items():
        time = attempt.get("time")
        if not time:
            continue
        cells = []
        for step in STEPS:
            calls = time[step]["calls"]
            cells.append(_seconds_words(*step_seconds(time[step], fit)) + (f", {calls} call{'s' if calls != 1 else ''}" if calls else ""))
        lines.append(f"| {ident} | {' | '.join(cells)} | {_seconds_words(*whole_seconds(time, fit))} | {sum(time[s]['calls'] for s in STEPS)} |")
    return lines


def time_summary(tried: dict[str, dict[str, Any]], fit: tuple[float, float] | None) -> str:
    """One line of time with no problem named, for a log that must not name the problems' words: the median and longest attempt, each
    step's median, and how many attempts had some of their time missing."""
    def median(values: list[float]) -> float:
        values = sorted(values)
        return values[len(values) // 2] if len(values) % 2 else (values[len(values) // 2 - 1] + values[len(values) // 2]) / 2

    timed = [a["time"] for a in tried.values() if a.get("time")]
    if not timed:
        return "Time: no attempt was timed."
    wholes = [whole_seconds(t, fit) for t in timed]
    steps = ", ".join(f"{step} {median([step_seconds(t[step], fit)[0] for t in timed]):.1f} s" for step in STEPS)
    calls = median([float(sum(t[step]["calls"] for step in STEPS)) for t in timed])
    return (f"Time per attempt: median {median([w[0] for w in wholes]):.1f} s, longest {max(w[0] for w in wholes):.1f} s, of {len(timed)} "
            f"attempts; step medians {steps}; median {calls:.0f} model calls an attempt"
            + (f"; {sum(1 for w in wholes if w[1])} with calls answered in a batch, estimated from their tokens" if any(w[1] for w in wholes) else "")
            + (f"; {sum(1 for w in wholes if w[2])} with some time missing (counted as known)" if any(w[2] for w in wholes) else "") + ".")
