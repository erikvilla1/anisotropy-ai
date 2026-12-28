"""Several bonded joints worked side by side (ADR-0238): a stepped joint and a plain one, two strap thicknesses, a repair with one ply more.

`joint_cases` takes a joint's table and its cases. A case is that joint with what differs in it, stated by `describe_joint`'s paths, as many as it
takes, another number of steps among them; one with nothing stated is the joint itself. Each case is a whole joint of its own, worked by `joint_report`,
so its numbers are the ones its own page would give, and a case the calculation refuses keeps its reason and stops none of the others. The joint
given is not changed.

- For each adhesive of a case: the largest shear stress and its place, the elastic limit load and every place that yields first at it, the load the
  adhesive fails at, the load each adherend whose strength is stated breaks at, and what the joint is expected to fail at and by; and the shear stress
  and both adherends' loads along the bond and at every step's end, under the load stated, or at the case's own elastic limit with none (`basis`).
  An adhesive whose plastic strain is stated has its stress, its strain and the lengths it has yielded over `at_failure`, and the load a bond of one step
  carries at most however long it is (`longest`).
- With a factor of safety stated (ADR-0184 amendment 50), `safety` is the joint's own and each case's (they may differ), and an adhesive's `safety` holds each load
  its row gives against it (`row_factored`). `elastic` stays what it was: whether the adhesive is elastic at the load stated, with no factor in it.
- `beside`: each of those loads and the largest stress over the least of the cases'.
- `against`: every case worked again over a range of one more input, such as the bondline's thickness, for one curve each on one graph: the largest
  shear stress, its ratio to the one without the adherends' shear, and the loads. Every point drawn is worked, none interpolated.
- `bending`, and that of `against`: which loads these are (`side_by_side`, ADR-0184 amendment 47). "bent": pulled laps of one bond, each load, what goes
  first and the largest stress with the bending of the overlap in them, those of the bond held flat beside them (`held_flat`), and none (`no_load`, why)
  for a lap it can't be worked for, or whose adhesive is too soft for a peel that counts in the others. The curves, the places and the ratio to the
  stress without the adherends' shear stay the bond held flat's. "flat": the bond held flat in every one, the bent loads beside (`bent`) where there
  are any. None: joints this does not concern.
"""

import math

from .joint import _shears, _value, describe_joint, described_words, joint_from_dict, joint_left_behind, joint_left_words, joint_report, not_bent, other_share, peel_of, row_factored, side_by_side, stated_path, with_bending
from .joint_compare import ONLY_BENDING, _ends, _named, compared_kind, only_bending
from .units import UNIT_SYSTEMS

MAX_CASES = 8
RANGE_POINTS = 40  # each case is worked at this many parts of a range
WIDE = 20  # a range whose largest value is more than this many times its smallest is stepped by ratios, as it is then drawn
MOST_BENT = 24  # a bent lap takes a fifth of a second for each adhesive: a range is worked at fewer values rather than more often than this
MEASURES = ("peak_shear", "elastic_limit_load", "failure_load", "expected_load", "design_load")
_REACHED = 1 - 1e-6  # every place within this of the largest stress reaches the limit with it


def _place(row: dict) -> dict:
    return {key: row[key] for key in ("x", "at", "step", "fraction")}


def _held(table: dict, report: dict) -> list[dict | None]:
    """For each adhesive that takes no plastic strain and fails below the load stated, its elastic state under that load: what its stress would be if it
    held, which is what the joints are compared by. None for every other."""
    past = [answer.get("past_failure") is not None and (answer.get("strains") or {}).get("plastic") == 0 for answer in report["adhesives"]]
    if not any(past):
        return [None] * len(past)
    elastic = table | {"adhesives": [{key: value for key, value in row.items() if key not in ("plastic_strain", "design_strain", "design_share")} for row in table["adhesives"]]}
    return [answer["at_load"] if each else None for each, answer in zip(past, joint_report(joint_from_dict(elastic), bending=False)["adhesives"], strict=True)]


def _worked(report: dict, answer: dict, held: dict | None = None) -> dict:
    """One adhesive of a case, from its report's answer; `held`, its elastic state under a load it fails below."""
    past = answer.get("past_failure") is not None
    basis, state = ("at_load", held) if held else next(((name, answer[name]) for name in (("at_failure",) if past else ("at_load", "at_limit")) if answer.get(name)), (None, None))
    limit, reserve, breaks = answer["at_limit"], answer["reserve"], answer.get("breaks") or {}
    sizes = [] if limit is None else [abs(row["shear"]) for row in limit["stations"]]
    # the stations hold every step's two ends, where the shear stress of a step is largest
    ends = [row for row, size in zip([] if limit is None else limit["stations"], sizes, strict=True) if size >= max(sizes) * _REACHED]
    sides = {side: {"load": row.get("load"), "held": (row.get("held") or {}).get("load"), "whole": row.get("whole")} for side, row in (breaks.get("adherends") or {}).items() if row["checked"]}
    transverse, design = answer.get("transverse"), answer.get("design") or {}
    boundaries = [] if state is None else [row | {"shear": next(s["shear"] for s in state["stations"] if abs(s["x"] - row["x"]) <= 1e-9 * report["length"])} for row in state["boundaries"]]
    return {
        "name": answer["name"], "basis": None if basis is None else basis.removeprefix("at_"), "load": None if state is None else state["load"],
        "peak_shear": None if state is None else abs(state["peak_shear"]["value"]), "peak_at": None if state is None else state["peak_shear"],
        "elastic_limit_load": None if answer["elastic_limit_load"] is None else abs(answer["elastic_limit_load"]), "yields_at": [_place(row) for row in ends],
        "elastic": None if reserve is None else reserve["factor"] >= 1, "failure_load": answer.get("failure_load"),
        "breaks": sides, "expected_load": breaks.get("load"), "first": breaks.get("first"), "missing": breaks.get("missing", []),
        "design_load": design.get("load"), "design_strain": design.get("strain"),
        "ratio": None if transverse is None else transverse["with"]["ratio"], "over_average": None if transverse is None else transverse["with"]["over_average"],
        "boundaries": boundaries, "curve": [] if state is None else state["curve"],
        "at_failure": None if (failed := answer.get("at_failure")) is None else {key: failed[key] for key in ("load", "curve", "strain_curve", "yielded", "elastic_length")},
        "longest": (answer.get("long_bond") or {}).get("failure"),
    }


def _bent(answer: dict) -> dict:
    """An adhesive's loads, what goes first and its largest stress with the bending of the overlap in them, under a case's own names."""
    of, bending = with_bending(answer), answer["bending"]
    breaks, limit, reserve = of.get("breaks") or {}, of["elastic_limit_load"], of["reserve"]
    # one the adhesive fails before keeps the load its surface would reach its strength at (`held`)
    sides = {side: {"load": row.get("load"), "held": bending["adherends"][side].get("load"), "whole": row.get("whole")} for side, row in (breaks.get("adherends") or {}).items() if row["checked"]}
    return {"peak_shear": None if bending["at_load"] is None else bending["at_load"]["peak_shear"], "past_failure": of.get("past_failure") is not None,
            "elastic_limit_load": limit, "elastic": None if reserve is None else reserve["factor"] >= 1, "failure_load": of.get("failure_load"),
            "breaks": sides, "expected_load": breaks.get("load"), "first": breaks.get("first"), "missing": breaks.get("missing", []), "peel_load": (breaks.get("peel") or {}).get("load")}


_NONE_GIVEN = {"failure_load": None, "expected_load": None, "first": None, "peel_load": None}
_FACTORED = {"limit": "elastic_limit_load", "failure": "failure_load", "breaks": "expected_load", "design": "design_load"}
_FLAT = ("elastic_limit_load", "failure_load", "expected_load", "design_load", "first")


def _with_bending(row: dict, answer: dict, loads: str | None, peels: bool) -> dict:
    """A case's row by the loads the cases are set side by side by (`loads_of`); `peels` where the adhesive's peel counts in another case."""
    if loads is None:
        return row
    bent = _bent(answer) if "bent" in answer else None
    if loads == "flat":
        return row | {"no_load": None, "bent": None if bent is None else {key: bent[key] for key in ("elastic_limit_load", "failure_load", "expected_load", "first")}}
    # how far a bent bond yields, the load at a strain and the most a longer one carries are not worked
    out = row | {"held_flat": {key: row[key] for key in _FLAT}, "peak_at": None, "at_failure": None, "longest": None, "design_load": None}
    if bent is None:  # what the bond held flat gives here would read as a gain beside the others
        return out | _NONE_GIVEN | {"peak_shear": None, "elastic_limit_load": None, "elastic": None, "breaks": {}, "missing": [], "past_failure": False, "no_load": not_bent(answer)}
    return out | bent | (_NONE_GIVEN | {"no_load": "soft"} if peels and peel_of(answer) == "soft" else {"no_load": None})


def _beside(cases: list[dict], count: int) -> list[dict]:
    """For each adhesive, each measure of every case over the least of theirs, None for a case that has none; a measure fewer than two cases have is left out."""
    out = []
    for k in range(count):
        rows = {}
        for measure in MEASURES:
            values = [None if case["refused"] else case["adhesives"][k][measure] for case in cases]
            given = [abs(value) for value in values if value]
            if len(given) > 1:
                rows[measure] = [None if not value else abs(value) / min(given) for value in values]
        out.append(rows)
    return out


def _round_values(low: float, high: float) -> list[float]:
    """The values of a range a table shows: its two ends and round ones between them, 1, 2 and 5 of each power of ten where the range is wide."""
    if low <= 0 or high / low <= WIDE:
        return _ends(low, high)
    powers = range(math.floor(math.log10(low)), math.ceil(math.log10(high)) + 1)
    return [low, *(value for p in powers for part in (1, 2, 5) if low * 1.001 < (value := float(f"{part}e{p}")) < high * 0.999), high]


_NOTHING = dict.fromkeys(("peak_shear", *_FLAT))


def _answers(table: dict, path: str, value: float) -> list[dict] | None:
    """A case's answers at one value of an input, with the bending of the overlap in them; None where it is refused."""
    try:
        return joint_report(joint_from_dict(describe_joint(table, [{"path": path, "value": value, "unit": None}], keep=True)))["adhesives"]
    except (ValueError, ArithmeticError):
        return None


def _over_range(tables: list[dict | None], data: dict, against: dict, bending: bool) -> dict:
    """Every case at each value of one input over a range. Where the cases bend, their loads are worked at the round values alone, and what is worked
    of the bond held flat, the ratio to the stress without the adherends' shear, at every one."""
    path, found, kind = against.get("path"), stated_path(against.get("path")), compared_kind(against.get("path"))
    if found is None or kind is None:
        raise ValueError(f"{path!r} is not a value of the joint that cases are worked over")
    units, name = data["units"], _named(data, found)
    low, high = sorted(_value(against.get(end) or {}, kind, units, f"The {name}") for end in ("from", "to"))
    if not low < high:
        raise ValueError(f"The {name} runs between two different values")
    shown = _round_values(low, high)
    count = sum(table is not None for table in tables) * len(data["adhesives"])
    thin = list(shown)
    while len(thin) > 3 and len(thin) * count > MOST_BENT:
        thin = [thin[0], *thin[1:-1][::2], thin[-1]]
    answers = {(value, n): worked for value in thin for n, table in enumerate(tables) if table is not None and (worked := _answers(table, path, value))} if bending else {}
    said, peels = side_by_side(list(answers.values())) if answers else (None, [False] * len(data["adhesives"]))
    loads = None if said is None else said["loads"]
    if answers and found[2] in ONLY_BENDING:
        only_bending(found, name, loads, [answer for each in answers.values() for answer in each], peels, len(peels))
    if loads == "bent":
        shown = thin
    wide = low > 0 and high / low > WIDE
    drawn = [low * (high / low) ** (k / RANGE_POINTS) if wide else low + (high - low) * k / RANGE_POINTS for k in range(1, RANGE_POINTS)]
    values = sorted([(value, True) for value in shown] + [(value, False) for value in drawn if all(not math.isclose(value, each, rel_tol=1e-3) for each in shown)])
    rows, refused = [], None
    for value, round_one in values:
        row: list = []
        for n, table in enumerate(tables):
            if table is None:
                row.append(None)
                continue
            try:
                joint = joint_from_dict(describe_joint(table, [{"path": path, "value": value, "unit": None}], keep=True))
            except ValueError as error:
                refused = refused or str(error)
                row.append(None)
                continue
            each = []
            for k, ((_, adhesive), yields) in enumerate(zip(joint.adhesives, joint.yields, strict=True)):
                own = _shears(joint, adhesive, yields, joint.share, joint.system)
                plain = None if joint.share is None else _shears(joint, adhesive, yields, None, joint.system)
                second = None if joint.share is None else other_share(joint.share)
                other = None if plain is None or not plain["per_load"] else _shears(joint, adhesive, yields, second, joint.system)
                each.append({"peak_shear": own["peak"], "elastic_limit_load": own["limit"], "failure_load": own.get("failure"),
                             "ratio": None if other is None else own["per_load"] / plain["per_load"],
                             "other": None if other is None else {"share": second, "ratio": other["per_load"] / plain["per_load"]}})
                if loads == "bent":
                    bent = _with_bending(_NOTHING, answers[value, n][k], loads, peels[k]) if (value, n) in answers else _NOTHING
                    each[-1] |= {key: bent[key] for key in ("peak_shear", "elastic_limit_load", "failure_load", "expected_load")}
            row.append(each)
        rows.append({"value": value, "round": round_one, "cases": row})
    if all(each is None for row in rows for each in row["cases"]):
        raise ValueError(refused or f"No case can be worked over the {name}")
    return {"path": path, "name": name, "unit": "" if kind == "strain" else UNIT_SYSTEMS[units][kind][1], "wide": wide, "rows": rows, "bending": said}


def _unchanged(data: dict, table: dict, path: str) -> bool:
    """Whether a value stated for a case is the joint's own: one said again beside those that differ, as every step's is where one step is added."""
    found = stated_path(path)
    if found is None or found[0] not in ("adherends", "steps", "adhesives"):
        return False
    name, index, key = found
    if index is None:
        return len(data[name]) == len(table[name])
    key = key.replace("half_", "").replace("_plies", "_thickness")
    rows = [list(each[name]) if name != "adherends" else [each[name].get(index) or {}] for each in (data, table)]
    if index != "all" and name != "adherends":
        rows = [each[index - 1:index] for each in rows]
    values = [{row.get(key) for row in each} for each in rows]
    if index == "all":  # one value for every step, however many each of the two has
        return len(values[0]) == 1 and values[0] == values[1] and None not in values[0]
    return bool(rows[0]) and None not in values[0] and values[0] == values[1]


def joint_cases(data: dict, cases: list[dict], against: dict | None = None, bending: bool = True) -> dict:
    """A joint's cases worked side by side, each {"name" (optional), "stated" (`describe_joint`'s entries, none for the joint itself)}, in the joint's own
    units; see the module's own words. One case alone is set beside the joint itself; the joint itself alone is worked over a range. `bending`
    false works the bond held flat alone."""
    report = joint_report(joint_from_dict(data), bending)  # refused in the joint's own words before any case is worked
    if not isinstance(cases, list) or not cases or any(not isinstance(case, dict) for case in cases):
        raise ValueError("Joints are set side by side by their cases, each with what differs in it")
    if len(cases) == 1 and cases[0].get("stated"):
        cases = [{"name": None, "stated": []}, *cases]
    if not (1 if against else 2) <= len(cases) <= MAX_CASES:
        raise ValueError(f"From 2 to {MAX_CASES} joints are set side by side, got {len(cases)}" + ("" if len(cases) > 1 else ": the joint alone is worked over a range of one more input, with both its ends"))
    if sum(not case.get("stated") for case in cases) > 1:
        raise ValueError("Two cases state nothing that differs, so they are one joint: each case but one states what differs in it")
    out, tables, answers, paths = [], [], [], set()
    for number, case in enumerate(cases, 1):
        stated = case.get("stated") or []
        if any(isinstance(entry, dict) and entry.get("path") in ("units", "adhesives.count") for entry in stated):
            raise ValueError("The joints set side by side are in one unit system and hold the same adhesives: those are the joint's own")
        row: dict = {"name": case.get("name"), "number": number, "differs": [], "refused": None, "joint": None, "adhesives": []}
        table = None
        try:
            table = describe_joint(data, stated) if stated else data
            own = joint_report(joint_from_dict(table), bending) if stated else report
            if len(own["adhesives"]) != len(report["adhesives"]):
                raise ValueError("The joints set side by side hold the same adhesives")
            # a thickness counted in plies is said with their number, so the ply's own thickness beside it is no difference of its own
            counted = {str(entry.get("path")).split(".")[-1].removesuffix("_plies") for entry in stated if str(entry.get("path")).endswith("_plies")}
            differs = [entry for entry in stated if entry.get("path") not in {f"adherends.{side}.ply_thickness" for side in counted} and not _unchanged(data, table, entry["path"])]
            if len(table["steps"]) == 1 < len(data["steps"]):  # what the one step is, also where only their number is stated
                said = {str(entry.get("path")).split(".")[-1].replace("half_", "").replace("_plies", "_thickness") for entry in stated if str(entry.get("path")).startswith("steps.")}
                differs += [{"path": f"steps.1.{key}", "value": value, "unit": None} for key, value in table["steps"][0].items()
                            if key in ("length", "load_in_thickness", "load_out_thickness") and key not in said and not _unchanged(data, table, f"steps.all.{key}")]
            left = [] if not stated else joint_left_words(table, joint_left_behind(data, stated))
            unused = [] if not left else [f"not used, as given for the material before: {', '.join(dict.fromkeys(f'the {words} of {part}' for part, words, _, _ in left))}"]
            row |= {"differs": [*(described_words(table, differs) if differs else []), *unused], "joint": table, "length": own["length"], "steps": len(table["steps"]), **({"safety": own["safety"]} if "safety" in own else {}),
                    "adhesives": [_worked(own, answer, held) for answer, held in zip(own["adhesives"], _held(table, own), strict=True)]}
            answers.append(own["adhesives"])
            paths |= {entry["path"] for entry in differs}
        except (ValueError, ArithmeticError) as error:
            row["refused"], table = str(error) or "It gives no solvable joint", None
        out.append(row)
        tables.append(table)
    if all(row["refused"] for row in out):
        raise ValueError(out[0]["refused"])
    said, peels = side_by_side(answers) if bending else (None, [])
    if bending:
        loads, only = None if said is None else said["loads"], [(path, stated_path(path)) for path in sorted(paths)]
        if only and all(found[2] in ONLY_BENDING for _, found in only):  # joints that differ in nothing their loads are of would be said to be alike
            only_bending(only[0][1], _named(data, only[0][1]), loads, [answer for each in answers for answer in each], peels, len(peels))
        for row, each in zip((row for row in out if not row["refused"]), answers, strict=True):
            row["adhesives"] = [_with_bending(row["adhesives"][k], answer, loads, peels[k]) for k, answer in enumerate(each)]
    for row in out:  # once every row has the loads it is set beside the others by
        for each in row["adhesives"]:
            each |= row_factored(each, row.get("safety"), _FACTORED)
            if each.get("bent"):  # the loads with the bending in them, beside those of the bond held flat
                each["bent"] = row_factored(each["bent"], row.get("safety"), _FACTORED)
    return {"units": report["units"], "adherends": report["adherends"], **({"loading": report["loading"]} if "loading" in report else {}), "axis": report["axis"], **({"safety": report["safety"]} if "safety" in report else {}),
            **({"middle": report["middle"]} if "middle" in report else {}), **({"doubler": report["doubler"]} if "doubler" in report else {}),
            "adhesives": [answer["name"] for answer in report["adhesives"]], "cases": out, "beside": _beside(out, len(report["adhesives"])),
            "against": None if not against else _over_range(tables, data, against, bending), "bending": said}
