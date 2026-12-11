"""A part drawn again at each of listed values of one of its named sizes and solved at each, as a study an engineer picks from
(ADR-0224): the lightening holes of a rib from 20 to 38 mm, a flange's height, a panel's width. Nothing here computes a result: each
sample is the part's own description drawn at that size (`part_recipe.with_sizes`, `draw_recipe`), the setup carried to the new
drawing as a size changed by a word is carried (`part_replace.replace_setup`), checked as any setup is (`part_setup.check_part_setup`)
and solved as any setup is (`part_settle.settle`).

- `read_study`: the study as a request carries it, {"what": "size", "size": a named size of the description, "values": [...], two to
  `MOST_SAMPLES`, each once, "description": the `anisotropy.drawn-part.v2` the part was drawn from, "rules"?: {`least_strength_ratio`,
  `least_buckling_factor`, `least_web_mm`, each a number above 0}}. Read strictly; nothing is defaulted.
- Each sample states what an engineer weighs sizes by: the part's mass (the check's, each region's walls' area times its layup's
  mass per area), its narrowest web round its holes (`part_recipe.Drawn.webs`, measured by the geometry kernel on the shape drawn),
  the lowest strength ratio and where (`part_cases.case_numbers`), the largest displacement, and the lowest buckling factor where the
  setup asks for buckling. A sample that cannot be drawn (holes that meet), whose setup cannot be carried, whose check is not ready,
  or whose solve is refused, is kept with the sentence why, never guessed or left out.
- `judge`: whether a sample passes the rules stated, and which it fails, in words; a sample whose number a rule needs is not known
  (a buckling factor of a static solve) is not judged on that rule and says so. With no rule stated, every sample solved passes.
- `solve_study`: every sample in turn (the `cases` stage). The lightest sample that passes is the study's pick, `best`; the part's
  answer is that sample's, whole, with the study beside it; where none passes, the first sample solved is answered. Each solved
  sample's values by element are written beside the answer (`part_field`, one file a sample), so the page shows any of them.

The setup names walls, edges and holes by the map's ids, so the part's map must be the drawing its description makes, the same ids at
the same places (`names_agree`): a customer's own file read and matched to a design is another reading of it, and is refused here
with why, as a size changed by a word is.
"""

from __future__ import annotations

import math
import tempfile
from collections.abc import Callable
from pathlib import Path

from .part_cases import CASES_STAGE, case_numbers
from .part_field import write_field
from .part_recipe import KINDS, Drawn, RecipeRefused, draw_recipe, read_recipe, with_sizes
from .part_replace import replace_setup
from .part_settle import settle
from .part_setup import check_part_setup
from .part_solve import PartSolveRefused, Solved
from .wing_shape import ShapeError

MOST_SAMPLES = 10  # the samples one study solves, one after another, within one job's ceiling
RULES = ("least_strength_ratio", "least_buckling_factor", "least_web_mm")
RULE_WORDS = {"least_strength_ratio": "strength ratio", "least_buckling_factor": "buckling factor", "least_web_mm": "web"}
UNITS = {"length": "mm", "count": "", "angle": "degrees"}
SAME_PLACE_MM = 0.01  # how far a wall's, an edge's or a hole's centre may lie from the same one's in the drawing (the API's own figure)
FIELD_FILE = "part-field-sample-{n}.json"
FIELD_KEY = "result_field_sample_{n}"  # each sample's field among the job's outputs, n from 1


def _finite(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def read_study(raw: object) -> dict:
    """The study as a request carries it, checked whole (see the module); PartSolveRefused, in a plain sentence, when it is not one."""
    if not isinstance(raw, dict) or raw.get("what") != "size":
        raise PartSolveRefused("A study of a size says what it changes: size")
    unknown = set(raw) - {"what", "size", "values", "description", "rules"}
    if unknown:
        raise PartSolveRefused(f"A study of a size states its size, values, description and rules; not {', '.join(sorted(map(str, unknown)))}")
    size, values, description = raw.get("size"), raw.get("values"), raw.get("description")
    if not isinstance(size, str) or not size:
        raise PartSolveRefused("A study of a size names the size, as its description names it")
    if not isinstance(values, list) or not all(_finite(v) for v in values):
        raise PartSolveRefused("A study lists its values as numbers")
    if not 2 <= len(values) <= MOST_SAMPLES:
        raise PartSolveRefused(f"A study lists from 2 to {MOST_SAMPLES} values")
    if len({float(v) for v in values}) != len(values):
        raise PartSolveRefused("A study lists each value once")
    if not isinstance(description, dict):
        raise PartSolveRefused("A study of a size carries the description the part was drawn from")
    try:
        recipe = read_recipe(description)
    except RecipeRefused as exc:
        raise PartSolveRefused(f"The study's description cannot be read: {exc}") from exc
    if size not in recipe.sizes:
        raise PartSolveRefused(f"The part's description names no size {size[:64]}")
    rules = raw.get("rules") or {}
    if not isinstance(rules, dict) or set(rules) - set(RULES):
        raise PartSolveRefused(f"A study's rules are {', '.join(RULES)}; each a number above 0")
    if not all(_finite(v) and v > 0 for v in rules.values()):
        raise PartSolveRefused("Each rule of a study is a number above 0")
    kind = next((k for suffix, k in KINDS.items() if size.endswith(suffix)), "length")
    return {"what": "size", "size": size, "unit": UNITS[kind], "values": [float(v) for v in values], "recipe": recipe,
            "rules": {name: float(rules[name]) for name in RULES if name in rules}}


def names_agree(held: dict, drawn: dict) -> bool:
    """Whether two maps of one part name the same things the same way: every wall, edge and hole of one is in the other under its id,
    its centre within `SAME_PLACE_MM`. A setup names walls, edges and holes by these ids, so only then is a setup stated on one map
    stated on the other."""
    def places(part_map: dict) -> dict[str, list]:
        found: dict[str, list] = {}
        for wall in part_map.get("walls") or []:
            found[f"wall {wall.get('id')}"] = list(wall.get("centre_mm") or [])
            for kind in ("edges", "holes"):
                for item in wall.get(kind) or []:
                    found[f"{kind} {wall.get('id')} {item.get('id')}"] = list(item.get("centre_mm") or [])
        return found
    a, b = places(held), places(drawn)
    return set(a) == set(b) and all(len(a[k]) == 3 and len(b[k]) == 3 and max(abs(x - y) for x, y in zip(a[k], b[k])) <= SAME_PLACE_MM
                                    for k in a)


def mass_g(check: dict) -> float | None:
    """The part's mass as its check states it: each region's walls' mass summed; None where a region's is not known (a ply whose
    density the library does not state)."""
    masses = [region.get("mass_g") for region in check.get("regions") or []]
    if not masses or any(not _finite(m) for m in masses):
        return None
    return float(sum(masses))


def web_of(drawn: Drawn) -> dict | None:
    """The part's narrowest web round its holes, of all its sheets: {least_mm, wall, between}; None for a part with no hole."""
    found = None
    for wall, web in drawn.webs.items():
        if found is None or web["least_mm"] < found["least_mm"]:
            found = {"least_mm": web["least_mm"], "wall": wall, "between": list(web["between"])}
    return found


def _number(value: float, digits: int = 4) -> str:
    return f"{value:.{digits}g}"


def judge(numbers: dict, rules: dict) -> tuple[bool, list[str], list[str]]:
    """Whether a sample passes the rules stated, the rules it fails, and the rules it could not be judged on, each in words."""
    fails, unjudged = [], []
    checks = (("least_strength_ratio", numbers.get("lowest_strength_ratio"), ""),
              ("least_buckling_factor", numbers.get("buckling_factor"), ""),
              ("least_web_mm", numbers.get("web_mm"), " mm"))
    for name, found, unit in checks:
        if name not in rules:
            continue
        limit = rules[name]
        if found is None:
            unjudged.append(f"its {RULE_WORDS[name]} is not known, so it is not judged on the {RULE_WORDS[name]} of at least "
                            f"{_number(limit)}{unit}")
        elif found < limit:
            fails.append(f"{RULE_WORDS[name]} {_number(found)}{unit}, under {_number(limit)}{unit}")
    return not fails, fails, unjudged


def _sample(value: float, **found) -> dict:
    return {"value": value, "drawn": False, "solved": False, "problem": None, "numbers": None, "passes": None, "fails": [],
            "unjudged": [], "field": None, **found}


def solve_study(step_path: Path | str, part_map: dict, setup: dict, study: dict, element_size_mm: float | None = None,
                most_elements: int | None = None, on_stage: Callable[[str], None] | None = None, *, out: Path,
                solve_at: Callable[..., Solved] = settle) -> tuple[Solved, dict, dict, dict[str, Path]]:
    """Every sample drawn, carried, checked and solved in turn (see the module). Returns the sample answered whole, its own
    {step, part_map, setup} (what a second solver checks it on), the study, and each solved sample's field file by its output key
    (written into `out`, with the shown sample's STEP file). PartSolveRefused when the study cannot stand: the part's map is not its description's drawing, or
    no sample could be solved, each sample's sentence then said."""
    study = read_study(study)
    recipe, size, rules = study["recipe"], study["size"], study["rules"]
    work = tempfile.TemporaryDirectory(prefix="part-study-")
    try:
        folder = Path(work.name)
        try:
            base = draw_recipe(recipe, folder / "as-drawn.step")
        except (RecipeRefused, ShapeError) as exc:
            raise PartSolveRefused(f"The part's description cannot be drawn as it is: {exc}") from exc
        if not names_agree(part_map, base.part_map):
            raise PartSolveRefused("The part's map is not the drawing its description makes (a file read from elsewhere and matched to a "
                                   "design names its walls, edges and holes its own way), so its setup cannot be carried to other sizes")
        samples: list[dict] = []
        solved: dict[int, tuple[Solved, dict]] = {}
        fields: dict[str, Path] = {}
        for n, value in enumerate(study["values"], start=1):
            try:
                drawn = draw_recipe(with_sizes(recipe, {size: value}), folder / f"sample-{n}.step")
            except (RecipeRefused, ShapeError) as exc:
                samples.append(_sample(value, problem=str(exc)))
                continue
            web = web_of(drawn)
            try:
                carried, lost = replace_setup(setup, base, drawn)
            except (RecipeRefused, ShapeError) as exc:
                samples.append(_sample(value, drawn=True, problem=f"Its setup could not be carried: {exc}"))
                continue
            if lost:
                says = "; ".join(f"{entry.get('in')} {entry.get('id')}: {entry.get('says')}" for entry in lost[:3])
                samples.append(_sample(value, drawn=True, problem=f"Its setup could not be carried whole: {says}"))
                continue
            check = check_part_setup(drawn.part_map, carried)
            if check.get("state") != "ready":
                says = "; ".join(str(p.get("says")) for p in (check.get("problems") or [])[:3])
                samples.append(_sample(value, drawn=True, problem=f"Its setup is not ready to solve: {says}"))
                continue
            try:
                each = solve_at(drawn.path, drawn.part_map, carried, element_size_mm, most_elements=most_elements,
                                on_stage=on_stage if not solved else None)
            except PartSolveRefused as exc:
                samples.append(_sample(value, drawn=True, problem=str(exc)))
                continue
            if not solved and on_stage is not None:
                on_stage(CASES_STAGE)
            numbers = {**case_numbers(each.answer), "buckling_factor": (each.answer.get("buckling") or {}).get("lowest_factor"),
                       "mass_g": mass_g(check), "web_mm": None if web is None else web["least_mm"],
                       "web_between": None if web is None else web["between"], "elements": each.answer["mesh"]["elements"]}
            passes, fails, unjudged = judge(numbers, rules)
            key = None
            try:
                shows = {"swept": "size", "size": size, "value": value, "unit": study["unit"]}
                path = write_field(each, out, name=FIELD_FILE.format(n=n), shows=shows)
                key = FIELD_KEY.format(n=n)
                fields[key] = path
            except Exception:  # a sample whose field cannot be written is still a sample: the page shows its numbers
                key = None
            samples.append(_sample(value, drawn=True, solved=True, numbers=numbers, passes=passes, fails=fails, unjudged=unjudged,
                                   field=key))
            solved[len(samples) - 1] = (each, {"step": drawn.path, "part_map": drawn.part_map, "setup": carried})
        if not solved:
            says = "; ".join(f"at {_number(s['value'])}{(' ' + study['unit']) if study['unit'] else ''}: {s['problem']}" for s in samples[:4])
            raise PartSolveRefused(f"No sample of the study could be solved: {says}")
        passing = [i for i in solved if samples[i]["passes"] and samples[i]["numbers"]["mass_g"] is not None]
        best = min(passing, key=lambda i: samples[i]["numbers"]["mass_g"]) if passing else None
        shown = best if best is not None else min(solved)
        found = {"what": "size", "size": size, "unit": study["unit"], "values": study["values"], "rules": rules,
                 "goal": "least mass", "best": best, "shown": shown, "samples": samples}
        answer, own = solved[shown]
        kept = out / "study-shown.step"  # the shown sample's file outlives the folder: the second solver reads it after this returns
        out.mkdir(parents=True, exist_ok=True)
        kept.write_bytes(Path(own["step"]).read_bytes())
        return answer, {**own, "step": kept}, found, fields
    finally:
        work.cleanup()
