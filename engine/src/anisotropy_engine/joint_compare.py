"""One value of a bonded joint compared at several (ADR-0184 amendment 32): the whole joint worked by hand at each.

`compare_joint` takes a joint's table, the path of one value it states (`describe_joint`'s paths: a step's length, an adherend's thickness
or modulus, an adhesive's thickness, shear modulus or strength, the load, the temperature change) and the values to compare it at, each in
the unit it was written in. Every value is a whole joint: `describe_joint` puts it in the table and `joint_report` works it, so a row's
numbers are the ones the joint's own page gives for that joint, and a value the calculation refuses is a row with its reason. The value
the joint has now is always among the rows (`current`), and one written in another unit is said as written too (`typed`).

- `values` alone: those. `between`: two values are the ends of a range, and round values between them are worked too.
- No values: the engine takes four round ones about the value the joint has now, half of it to one and a half times it, and says so
  (`stated` false). That is where to look, never a value of the joint: the joint itself is not changed by a comparison.
- `line`: the same at values between the smallest and the largest row, close enough to draw; every point is worked, none interpolated.
- `flat`: from which row on the largest shear stress, the elastic limit load and the load it fails at each stay within `FLAT_WITHIN` of
  their value at the largest row: where a larger value stops mattering. It is the hand calculation's answer: that model has no creep, which a longer
  overlap or a thicker bond is also chosen for.
- With a factor of safety stated (amendment 50), `safety` gives it, and each row's holds the row's loads against it (`row_factored`); `elastic` is still whether
  the adhesive is elastic at the load stated, with no factor in it.
- `bending`: which loads the rows give (`loads_of`, amendment 47). "bent": a pulled lap of one bond, each row's largest stress and loads with the
  bending of the overlap in them, and none (`no_load`, why) at a value it can't be worked at, or at one too soft for its peel where the peel counts at
  the others. "flat": the bond held flat at every row, with the bent loads beside them (`bent`) where there are any. None: a joint this does not concern.
"""

import math

from .joint import ADHEREND_KEYS, ADHESIVE_KEYS, NOT_WORKED, STEP_KEYS, _as_typed, _tidy, _value, describe_joint, joint_from_dict, joint_report, not_bent, peel_of, row_factored, side_by_side, stated_path, with_bending
from .repair.sweeps import FLAT_SHARE, FLAT_WITHIN, round_increment
from .units import UNIT_SYSTEMS

MAX_COMPARED = 12  # the values compared at once, the joint's own besides
ABOUT = (0.5, 0.75, 1.0, 1.5)  # with none stated: these times the value the joint has now, each a round number
BETWEEN = 6  # a range is cut in at most this many round parts
LINE_POINTS = 24
_ANSWERS = ("peak_shear", "elastic_limit_load", "failure_load")  # what is drawn against the value, and judged flat
# What may be compared: the values a joint states as numbers of its own, with what each is.
_numbers = lambda keys: {key: kind for key, kind in keys.items() if kind not in (None, "alpha", "portion")}  # noqa: E731
ONLY_BENDING = ("free_length", "peel_strength", "tensile_modulus")  # values that enter the bending of the overlap and its peel, and nothing else
_COMPARED = {"adherends": _numbers(ADHEREND_KEYS), "steps": _numbers(STEP_KEYS), "adhesives": _numbers(ADHESIVE_KEYS),
             "applied": {"load": "N", "shear": "N"}, "temperature": {"change": "delta_T"}}


def compared_kind(path: object) -> str | None:
    """What the value at a path is converted as, or None when it is not one a comparison varies."""
    found = stated_path(path)
    return None if found is None else _COMPARED.get(found[0], {}).get(found[2])


def _held(data: dict, found: tuple) -> float | None:
    """The value the joint has at a path now: None where it states none, or where every step or adhesive is meant and they differ."""
    table, index, key = found
    if table in ("applied", "temperature"):
        rows = [data.get(table) or {}]
    elif table == "adherends":
        rows = [data["adherends"][index]]
    else:
        rows = data[table] if index == "all" else data[table][index - 1:index]
    values = [row.get(key) for row in rows]
    if not values or any(not isinstance(value, (int, float)) for value in values) or max(values) != min(values):
        return None
    return float(values[0])


def _named(data: dict, found: tuple) -> str:
    """The value compared, in words: "overlap", "length of step 2", "thickness of the plate", "adhesive thickness"."""
    table, index, key = found
    if table == "applied":
        return "load" if key == "load" else "in-plane shear load"
    if table == "temperature":
        return "temperature change"
    part = lambda side: data["adherends"][side].get("name") or f"the {side.replace('_', '-')} part"  # noqa: E731
    if table == "adherends":
        return f"{key.replace('_', ' ')} of {part(index)}"
    several = len(data[table]) > 1
    if table == "steps":
        if key == "length":
            return "overlap" if not several else "length of every step" if index == "all" else f"length of step {index}"
        side = "load_in" if key.startswith("load_in") else "load_out"
        return f"{key.removeprefix(f'{side}_').replace('_', ' ')} of {part(side)}" + ("" if not several else " in every step" if index == "all" else f" in step {index}")
    words = key.replace("_", " ")
    return f"adhesive {words}" if not several or index == "all" else f"{words} of {data['adhesives'][index - 1].get('name') or f'adhesive {index}'}"


def _round(value: float) -> float:
    """A value as short as it is looked at: three figures where it has no more (37.5, 225), two otherwise (half of 12.7 is 6.4)."""
    short = float(f"{value:.3g}")
    return short if math.isclose(short, value, rel_tol=1e-9) else float(f"{value:.2g}")


def compared_name(data: dict, path: str) -> str:
    """The value at a path a comparison varies, in the words a comparison calls it by."""
    return _named(data, stated_path(path))


def _ends(low: float, high: float) -> list[float]:
    """The ends of a range and the round values between them."""
    part = round_increment(high - low, BETWEEN)
    return [low, *(value for k in range(math.ceil(low / part), math.floor(high / part) + 1) if low < (value := _tidy(k * part)) < high), high]


def _worked(data: dict, path: str, value: float, current: bool, bending: bool = True) -> dict:
    """The joint worked with the value at the path, or the reason it is refused; `answers`, the report's own, until the rows are read (`_read`)."""
    row = {"value": value, "current": current, "refused": None}
    try:
        report = joint_report(joint_from_dict(describe_joint(data, [{"path": path, "value": value, "unit": None}], keep=True)), bending=bending)
    except (ValueError, ArithmeticError) as error:
        return {**row, "refused": str(error) or "It gives no solvable joint", "answers": []}
    return {**row, "answers": report["adhesives"], "safety": report.get("safety")}


def _loads(answer: dict) -> dict:
    """An adhesive's loads, of the bond held flat or bent (`with_bending`)."""
    limit, reserve = answer["elastic_limit_load"], answer["reserve"]
    breaks = answer.get("breaks") or {}  # what fails first, where an adherend's strength is stated (amendment 28)
    return {
        "elastic_limit_load": None if limit is None else abs(limit),
        # whether the adhesive stays elastic at the load stated: None with no strength or no load to say it by
        "elastic": None if reserve is None else reserve["factor"] >= 1,
        # the joint's: the least load anything fails at, and what does; the adhesive's own where no adherend's strength is stated
        "failure_load": answer.get("failure_load") if breaks.get("first") is None else breaks["load"],
        "first": breaks.get("first"),
    }


def _read(answer: dict, loads: str | None, peels: bool) -> dict:
    """What a row gives of one adhesive, by the loads the comparison is of (`loads_of`); `peels` where the peel counts at another row."""
    state = answer["at_load"]
    out = {"name": answer["name"], "peak_shear": None if state is None else abs(state["peak_shear"]["value"]),
           "least_shear": None if state is None else float(min(abs(point["shear"]) for point in state["curve"]))}
    if loads is None:
        return out | _loads(answer)
    if loads == "flat":
        return out | _loads(answer) | {"no_load": None, "bent": _loads(with_bending(answer)) if "bent" in answer else None}
    if "bent" not in answer:  # what the bond held flat gives here would read as a gain beside the others
        return out | {"peak_shear": None, "elastic_limit_load": None, "elastic": None, "failure_load": None, "first": None, "no_load": not_bent(answer)}
    at, bent = answer["bending"]["at_load"], _loads(with_bending(answer))
    soft = peels and peel_of(answer) == "soft"
    return out | {"peak_shear": None if at is None else at["peak_shear"], "past_failure": answer["bent"].get("past_failure") is not None} | bent \
        | ({"failure_load": None, "first": None, "no_load": "soft"} if soft else {"no_load": None})


def _factored(row: dict, safety: dict | None) -> dict:
    """A row's loads held against a factor of safety, and those with the bending in them beside them."""
    names = {"limit": "elastic_limit_load", "failure": "failure_load"}
    return row_factored(row, safety, names) | ({"bent": row_factored(row["bent"], safety, names)} if row.get("bent") else {})


def _flat(rows: list[dict], index: int, of: str) -> dict | None:
    """From which row on one of an adhesive's answers stays within `FLAT_WITHIN` of the last row's: over three rows or more, and a share
    of the range worth saying; None otherwise."""
    worked = [row for row in rows if row["refused"] is None and (row["adhesives"][index].get("no_load") is None or row["adhesives"][index][of] is not None)]
    values = [row["adhesives"][index][of] for row in worked]
    if len(worked) < 3 or any(value is None for value in values):
        return None
    first = len(worked) - 1
    while first > 0 and abs(values[first - 1] - values[-1]) <= FLAT_WITHIN * abs(values[-1]):
        first -= 1
    span = worked[-1]["value"] - worked[0]["value"]
    if first == len(worked) - 1 or worked[-1]["value"] - worked[first]["value"] < FLAT_SHARE * span:
        return None
    return {"from": worked[first]["value"], "every_row": first == 0}


def only_bending(found: tuple, name: str, loads: str | None, answers: list[dict], peels: list[bool], several: int) -> None:
    """Refuses a comparison of a value only the bending uses where no row's bending, or no peel, is worked: every row would be the same, and would say
    that the value does not matter."""
    table, index, key = found
    if loads != "bent":
        whys = [NOT_WORKED[why] for answer in answers if (why := not_bent(answer)) in NOT_WORKED]
        raise ValueError(f"The {name} counts only in the bending of the overlap, which is not worked for this joint" + (f": {whys[0]}" if whys else ""))
    meant = range(several) if table != "adhesives" or index == "all" else [index - 1]
    if key == "peel_strength" and not any(peels[k] for k in meant):
        raise ValueError(f"The {name} can't be compared: the adhesive is too soft for its peel to be worked by hand")


def compare_joint(data: dict, path: str, values: list[dict] | None = None, between: bool = False, bending: bool = True) -> dict:
    """The joint worked at each value of one path, in the joint's own units; see the module's own words. The table given is not changed. `bending`
    false works the bond held flat alone."""
    report = joint_report(joint_from_dict(data))  # refused in the joint's own words before anything is compared
    found, kind = stated_path(path), compared_kind(path)
    if found is None or kind is None:
        raise ValueError(f"{path!r} is not a value of the joint a comparison varies")
    table, index, _ = found
    if table in ("steps", "adhesives") and index != "all" and index > len(data[table]):
        raise ValueError(f"The joint has {len(data[table])} {table if len(data[table]) != 1 else table[:-1]}: {table[:-1]} {index} is not one of them")
    name, units = _named(data, found), data["units"]
    present = report["temperature"]["change"] if table == "temperature" and "temperature" in report else _held(data, found)
    given = [_value(entry, kind, units, f"The {name}") for entry in values or []]
    if len(given) > MAX_COMPARED:
        raise ValueError(f"At most {MAX_COMPARED} values are compared at once, got {len(given)}")
    if between:
        if len(given) != 2 or not min(given) < max(given):
            raise ValueError("A range runs between two different values")
        wanted = _ends(min(given), max(given))
    elif given:
        wanted = given
    elif present:
        wanted = [present if times == 1.0 else _round(times * present) for times in ABOUT]
    else:
        raise ValueError(f"State the values to compare the {name} at: " + ("the steps differ in it" if table == "steps" and index == "all" else "the joint has none of its own to look about"))
    kept: list[float] = []
    for value in sorted([*wanted, *([] if present is None else [present])]):
        if not kept or not math.isclose(value, kept[-1], rel_tol=1e-9, abs_tol=1e-15):
            kept.append(value)
    if len(kept) < 2:
        raise ValueError(f"A comparison needs two different values of the {name}")
    own = lambda value: present is not None and math.isclose(value, present, rel_tol=1e-9, abs_tol=1e-15)  # noqa: E731
    rows = [_worked(data, path, value, own(value), bending) for value in kept]
    unit = "" if kind == "strain" else UNIT_SYSTEMS[units][kind][1]
    for value, entry in zip(given, values or [], strict=True):  # one written in another unit is said as written, beside what it is here
        if entry.get("unit") not in (None, unit):
            next(row for row in rows if math.isclose(row["value"], value, rel_tol=1e-9, abs_tol=1e-15))["typed"] = f"{_as_typed(entry['value'])} {entry['unit']}"
    if all(row["refused"] for row in rows):
        raise ValueError(rows[0]["refused"])
    answers = [answer for row in rows for answer in row["answers"]]
    said, peels = side_by_side([row["answers"] for row in rows if row["answers"]]) if bending else (None, [False] * len(data["adhesives"]))
    loads = None if said is None else said["loads"]
    if bending and found[2] in ONLY_BENDING:
        only_bending(found, name, loads, answers, peels, len(peels))
    for row in rows:
        safety = row.pop("safety", None)  # each row's own: the load it is held against may be what is compared
        row["adhesives"] = [_factored(_read(answer, loads, peels[k]), safety) for k, answer in enumerate(row.pop("answers"))]
    low, high = kept[0], kept[-1]
    wide = low > 0 and high / low > 20  # a wide range is stepped by ratios, so its small end is drawn as closely as its large one
    drawn = [_tidy(low * (high / low) ** (k / LINE_POINTS) if wide else low + (high - low) * k / LINE_POINTS) for k in range(1, LINE_POINTS)]
    # with the bending in it a joint takes thirty times as long to work, so its line runs through the rows alone; every other is worked closely
    more = [] if loads == "bent" else [_worked(data, path, value, False, bending=False) for value in drawn]
    for row in more:
        row["adhesives"] = [_read(answer, None, False) for answer in row.pop("answers")]
    line = sorted((row for row in [*rows, *more] if row["refused"] is None), key=lambda row: row["value"])
    return {"path": path, "name": name, "unit": unit, "present": present, "stated": bool(given), "rows": rows,
            "line": [{"value": row["value"], "adhesives": [{key: a[key] for key in _ANSWERS} for a in row["adhesives"]]} for row in line],
            "flat": [{of: _flat(rows, k, of) for of in _ANSWERS} for k in range(len(data["adhesives"]))], "units": report["units"], "adhesives": [a["name"] for a in report["adhesives"]], "bending": said,
            **({"safety": report["safety"]} if "safety" in report else {})}
