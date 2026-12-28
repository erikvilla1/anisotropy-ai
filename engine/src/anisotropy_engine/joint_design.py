"""What makes a bonded joint stronger, and a bonded lap or external patch laid out for the load it carries (ADR-0238 amendment 4).

`improve_joint`: every input of a joint tried at half as much again and at one and a half times less, one at a time, and ranked by what it does
to the load the joint fails at, or to the adhesive's largest shear stress under the load stated (`improve.ranked`). A plain overlap is tried in two and in three equal steps too.
A pulled lap of one bond is worked with the bending of its overlap in every trial (ADR-0184 amendment 47): then no steps are tried, as the bending of a stepped one is not worked,
and a trial it can't be worked for has no load, as the bond held flat would read as a gain.

`design_joint`: a joint whose bond is open. What is stated stays as stated. A patch or strap given by its ply is built up from one ply, one more in
each step towards the damage; one of a stated thickness is one overlap. Every ply count, every length and every material on offer is a whole
joint, worked as any other (`joint_report`): the skin and the patch by the strengths stated and the adhesive by its shear strength. The lengths tried start at the least the sentence allows; where it
allows any, they are so many transfer lengths, 1/lambda of the joint's own shear lag, past which more length adds next to nothing. The best is the one of the least material among
those within `NEAR` of the strongest or, where a load is asked of it and the strongest is not, the lightest that carries that load.

A sentence may give the rule its shortest overlap is to be sized by instead ("add 3/lambda to the plastic zone"): the length then follows from the load the bond has to
pass, the least that anything breaks at in a bond as long as one likes or the load asked for, over the adhesive's shear strength, with so many transfer lengths beside it.

What the shear lag leaves out is left out of the choice too: peel at the ends, the bending of a one-sided patch, and the load the part carries beside the damage. A lap that
bends as it is pulled is chosen with its bond held flat, and what it fails at with the bending in it is given beside that (`bends`).
"""

from __future__ import annotations

import copy
import itertools
import math
from typing import Callable

from .bolted_design import design_limits as _limits
from .improve import ranked, short, tried
from .joint import NOT_WORKED, PLY_KEYS, MissingValues, _layup, describe_joint, joint_from_dict, joint_report, keeps, not_bent, peel_of, side_by_side, stated_path, with_bending
from .units import UNIT_SYSTEMS

PAST_BY_HEAT = "The temperature change alone takes the adhesive past its elastic limit, and what the joint carries after that is not worked"
BOTH_LOADS = "A bond is not laid out under a load along the joint and a shear load in its plane at once. State the overlap, and the joint is worked under both"
GOALS = ("failure", "peak")
AIMS = ("strongest", "lightest")
# What a design is held to, under the path a sentence states it by.
DESIGN_PATHS = {"design.damage": "length", "design.longest": "length", "design.width": "length", "design.ledge": "length", "design.ledge_thicknesses": "times", "design.drop": "length",
                "design.transfer_lengths": "times", "design.load": "N", "design.shear": "N", "design.aim": AIMS}  # `load`: asked along the joint; `shear`: in its plane
# The keys of a load along the joint and of a shear load in its plane, among the loads held beside another.
_HELD_KINDS = {"load": ("load", "load_share"), "shear": ("shear", "shear_share")}
MOST_PLIES = 16
NEAR = 0.05  # joints within this of the strongest are taken as strong as it is: the one of the least material is chosen
STIFFEST = 1.5  # no patch is tried much stiffer than the part it is bonded to: it draws the load to itself and bends the more
STALE = 4  # this many more plies in a row that bring no stronger joint end the search
LONG = 60  # so many transfer lengths make a bond as long as one likes: its ends no longer feel each other
_SIDES = {"load_in": "the part the load comes in through", "load_out": "the part the load leaves through"}


def design_limits(entries: list[dict], units: str) -> dict:
    """The limits stated, by name in the units of the table."""
    return _limits(entries, units, DESIGN_PATHS)


def _strength(answer: dict, names: dict) -> tuple[float | None, str | None, bool]:
    """The load a joint fails at with one adhesive, in size, what fails first in words, and whether that is a failure or, for an adhesive whose plastic
    strain is not stated, its elastic limit: an adherend that breaks before either comes first."""
    breaks = answer.get("breaks") or {}
    if breaks.get("load") is not None:
        first = breaks["first"]
        return breaks["load"], {"adhesive": "shear in the adhesive", "peel": "peel in the adhesive"}.get(first) or f"{names[first]} breaking", True
    if answer.get("failure_load") is not None:
        return abs(answer["failure_load"]), "shear in the adhesive", True
    limit = answer["elastic_limit_load"]
    return (None, None, False) if limit is None else (abs(limit), "the adhesive reaching its shear strength", False)


def _past_by_heat(answer: dict) -> bool:
    """Whether the temperature change alone takes the adhesive past its elastic limit, so that no load is given for it."""
    return bool((answer.get("temperature") or {}).get("past"))


def _names(report: dict) -> dict:
    return {side: report["adherends"].get(side) or words for side, words in _SIDES.items()}


def _scaled(table: dict, side: str, key: str, factor: float) -> dict:
    """The table with one adherend's modulus or thickness times a factor, in every step."""
    out = copy.deepcopy(table)
    if key == "modulus" and "modulus" in out["adherends"][side]:
        out["adherends"][side]["modulus"] *= factor
    for step in out["steps"]:
        if f"{side}_{key}" in step:
            step[f"{side}_{key}"] *= factor
    return out


def _in_steps(table: dict, count: int) -> dict:
    """A plain overlap cut into equal steps, each adherend tapered evenly to its own tip."""
    out, step = copy.deepcopy(table), table["steps"][0]
    out["steps"] = [step | {"length": step["length"] / count, "load_in_thickness": step["load_in_thickness"] * (count - k) / count, "load_out_thickness": step["load_out_thickness"] * (k + 1) / count}
                    for k in range(count)]
    return out


def improve_joint(data: dict, goal: str = GOALS[0]) -> dict:
    """What raises the load the joint fails at ("failure") or lowers the adhesive's largest shear stress under the load stated ("peak"), with the first
    adhesive stated: each input tried by itself (`improve.ranked`), with what fails first at each value. `goal` comes back as "limit" where the adhesive has no
    plastic strain stated, and the load is then the one that brings it to its shear strength. `bending`, of a lap that bends as it is pulled: what its
    numbers are of, as `side_by_side` gives it, "flat" in all of them where the joint's own bending can't be worked. A trial then has `no_load` where its own
    can't be (`NOT_WORKED`), where its adhesive is too "soft" for a peel that counts in the joint, where a "peel" counts that does not in the joint, or, for a
    stress, where it fails before the load ("past"); and where a "temperature" change alone takes its adhesive past its elastic limit, after which no load or
    stress is worked (ADR-0184 amendment 24): with the joint's own past it there is nothing to compare. With a factor of safety stated, `factor` gives it: a stress is the one under the load
    times that factor (`at`), and a load is given without it."""
    if goal not in GOALS:
        raise ValueError(f"The goal is one of {', '.join(GOALS)}, got {goal!r}")
    table = copy.deepcopy(data)
    table["adhesives"] = table["adhesives"][:1]
    for key in ("bondline", "stations", "held"):
        table.pop(key, None)
    # a stress is worked at the load stated times the factor of safety, and a load is given without it: `factor` says which one was stated (ADR-0184 amendment 50)
    factor = joint_from_dict(table).factor
    if goal == "peak" and factor > 1:
        table["applied"] = (table.get("applied") or {}) | {key: table["applied"][key] * factor for key in ("load", "shear") if key in (table.get("applied") or {})}
        table.pop("safety")
    joint = joint_from_dict(table)
    report = joint_report(joint)
    names, units, own = _names(report), table["units"], report["adhesives"][0]
    why = not_bent(own)
    bent, tried_answers = why is None, [own]

    def peak_of(answer: dict) -> float | None:
        """The largest shear stress under the load stated, None past the load the adhesive fails at."""
        at_load = answer["bending"]["at_load"] if bent else answer["at_load"]
        return None if at_load is None else at_load["peak_shear"] if bent else abs(at_load["peak_shear"]["value"])

    def answered(changed: dict) -> dict:
        answer = joint_report(joint_from_dict(changed), bending=bent)["adhesives"][0]
        if bent:
            tried_answers.append(answer)
            if (not_worked := not_bent(answer)) is not None:
                return {"no_load": not_worked}
        if _past_by_heat(answer):
            return {"no_load": "temperature"}
        if goal == "peak":
            peak = peak_of(answer)
            return {"no_load": "past"} if peak is None else {"result": peak}
        if bent and peel_of(answer) != peel_of(own):  # one load with the peel in it and one without are not compared
            return {"no_load": "soft" if peel_of(answer) == "soft" else "peel"}
        load, first, _ = _strength(with_bending(answer) if bent else answer, names)
        return {"result": load, "first": first}

    if _past_by_heat(own):
        raise ValueError(f"{PAST_BY_HEAT}, so no change to it can be compared")
    load, first, fails = _strength(with_bending(own) if bent else own, names)
    if goal == "peak" and not {"load", "shear"} & (table.get("applied") or {}).keys():
        raise MissingValues("The largest shear stress needs a load", ["the load"], table)
    if goal == "peak" and peak_of(own) is None:
        raise ValueError(f"The adhesive fails before the load stated{f' times the factor of safety of {factor:.6g}' if factor > 1 else ''}, so it has no largest shear stress there to lower. Ask what would raise the load the joint fails at")
    if goal == "failure" and load is None:
        raise MissingValues("A failure load needs a strength", ["the adhesive's shear strength"], table)
    present = load if goal == "failure" else peak_of(own)
    entries: list[dict] = []
    changes: dict[str, Callable[[float], dict]] = {}

    def add(path: str, name: str, unit: str, value: float, values: list, change: Callable[[float], dict]) -> None:
        entries.append({"path": path, "name": name, "unit": unit, "from": value, "values": values})
        changes[path] = change

    unit = lambda kind: UNIT_SYSTEMS[units][kind][1]  # noqa: E731
    steps, glue = table["steps"], table["adhesives"][0]

    def set_step(k: int) -> Callable[[float], dict]:
        return lambda value: table | {"steps": [step | {"length": value} if n == k else step for n, step in enumerate(steps)]}

    for k, step in enumerate(steps) if len(steps) <= 6 else ():
        add(f"steps.{k + 1}.length", "overlap" if len(steps) == 1 else f"length of step {k + 1}", unit("length"), step["length"], tried(step["length"]), set_step(k))
    in_steps = len(steps) == 1 and not table.get("doubler") and not any("layup" in table["adherends"][side] for side in _SIDES)
    if in_steps and not bent:
        add("steps.count", "number of steps", "", 1, [2, 3], lambda count: _in_steps(table, int(count)))
    for side in _SIDES:
        if "layup" in table["adherends"][side] or joint.plies[side] is not None:
            continue
        for key, word in (("thickness", "thickness"), ("modulus", "modulus")):
            held = [step.get(f"{side}_{key}", table["adherends"][side].get(key)) for step in steps]
            if any(value is None for value in held):
                continue
            kind = "length" if key == "thickness" else "modulus"
            if len(set(held)) == 1:
                add(f"{side}.{key}", f"{word} of {names[side]}", unit(kind), held[0], tried(held[0]), lambda value, side=side, key=key, was=held[0]: _scaled(table, side, key, value / was))
            else:  # it differs from step to step: every one by the same factor
                add(f"{side}.{key}", f"{word} of {names[side]} in every step", "times", 1, tried(1), lambda value, side=side, key=key: _scaled(table, side, key, value))
    for key, word, kind in (("thickness", "adhesive's thickness", "length"), ("shear_modulus", "adhesive's shear modulus", "stress"),
                            *((("shear_strength", "adhesive's shear strength", "stress"), ("plastic_strain", "adhesive's plastic shear strain", "")) if goal == "failure" else ())):
        if glue.get(key):
            add(f"adhesives.1.{key}", word, unit(kind) if kind else "", glue[key], tried(glue[key]), lambda value, key=key: table | {"adhesives": [glue | {key: value}]})

    if bent:  # what only the bending uses, where it is stated
        for side in _SIDES:
            if table["adherends"][side].get("free_length"):
                free = table["adherends"][side]["free_length"]
                add(f"{side}.free_length", f"length of {names[side]} outside the overlap", unit("length"), free, tried(free),
                    lambda value, side=side: table | {"adherends": table["adherends"] | {side: table["adherends"][side] | {"free_length": value}}})
        for key, word in (("peel_strength", "adhesive's peel strength"), ("tensile_modulus", "adhesive's modulus in tension")) if goal == "failure" and peel_of(own) == "checked" else ():
            if glue.get(key):
                add(f"adhesives.1.{key}", word, unit("stress"), glue[key], tried(glue[key]), lambda value, key=key: table | {"adhesives": [glue | {key: value}]})

    rows = ranked(present, entries, lambda entry, value: answered(changes[entry["path"]](value)), higher=goal == "failure")
    said = side_by_side([[answer] for answer in tried_answers])[0] if bent else {"loads": "flat", "why": [why], "peel": None, "free_length": None} if why in NOT_WORKED else None
    for side, runs in ((said or {}).get("free_length") or {}).items():
        if runs["stated"]:  # the joint's own, which every trial but its own keeps
            runs["length"] = table["adherends"][side]["free_length"]
    return {"goal": "peak" if goal == "peak" else "failure" if fails else "limit", **({"factor": factor} if factor > 1 else {}), "present": present, "unit": report["units"]["stress" if goal == "peak" else "force"],
            "at": None if goal != "peak" else abs(table["applied"]["load"]) if (table.get("applied") or {}).get("load") else None, "first": first if goal == "failure" else None, "rows": rows,
            "bending": said, "steps_not_tried": in_steps and bent, "adherends": names, "length_unit": report["units"]["length"]}


# ---------------------------------------------------------------------------------------------------------------------- a bond to choose

def _neat(value: float) -> float:
    """A length rounded up to two figures, as one would lay it out."""
    if value <= 0:
        return value
    step = 10.0 ** (math.floor(math.log10(value)) - 1)
    return float(f"{math.ceil(value / step - 1e-9) * step:.6g}")


def _open(stated: list[dict]) -> tuple[bool, bool]:
    """Whether the load-out adherend is built up of plies, its number of them open, and whether the bond's length is open."""
    found = [stated_path(entry["path"]) for entry in stated]
    thick = any(one and one[0] == "steps" and one[2] in ("load_out_thickness", "load_out_plies") for one in found)
    return not thick, not any(one and one[0] == "steps" and one[2] == "length" for one in found)


def _stiffness(table: dict) -> float:
    """The patch's modulus times its thickness over the part's, where the patch is thickest."""
    step = joint_from_dict(table).steps[-1]
    return step.outer_modulus_pa * step.outer_thickness_m / (step.inner_modulus_pa * step.inner_thickness_m)


_ITS_MATERIAL = {"adherends": ("modulus", "strength", "expansion", "library", "E1", "E2", "G12", "nu12", "F1t", "F1c", "F2t", "F2c", "F12"), "adhesives": ("modulus", "strength", "strain", "ratio", "expansion")}


def _apart(base: list[dict], option: dict) -> list[dict]:
    """What the description says, without the values of the material that an option replaces: one that names a part's material, or states a stiffness where the
    description states one, has only its own (ADR-0184 amendment 49). A strength given beside no stiffness is said of every option."""
    read = lambda entry: str(entry["path"]).split(".")  # noqa: E731
    part = lambda path: (path[0], path[1] if path[0] == "adherends" else "") if path[0] in _ITS_MATERIAL and len(path) == 3 else None  # noqa: E731
    stiff = lambda path: path[-1] in ("modulus", "shear_modulus", "E1", "library")  # noqa: E731
    # a step's own modulus is its adherend's material's too, however the steps are told
    stepped = lambda path: next((("adherends", side) for side in ("load_in", "load_out") if path[0] == "steps" and path[-1] == f"{side}_modulus"), None)  # noqa: E731
    of_step = lambda path: next((("adherends", side) for side in ("load_in", "load_out") if path[0] == "steps" and path[-1].startswith(side) and path[-1].endswith(("modulus", "expansion"))), None)  # noqa: E731
    held = {stepped(path) or part(path) for entry in base if stiff(path := read(entry)) or stepped(path)}
    other = {stepped(path) or part(path) for entry in option["stated"] if (path := read(entry))[-1] == "name" or (stiff(path) or stepped(path)) and (stepped(path) or part(path)) in held} - {None}
    return [entry for entry in base if of_step(path := read(entry)) not in other and (part(path) not in other or not path[-1].endswith(_ITS_MATERIAL[path[0]]))]


def _laminate(base: list[dict], option: dict) -> tuple[list[dict], list[float] | None, bool]:
    """A material on offer with what the description says of the patch: its entries, the angles its plies repeat where it is worked from its ply, and
    whether the ply's own values were set aside. A laminate given by its modulus along the load is worked by that and by its strength, whatever
    the ply is said to be beside it: they are the laminate's own. One given by its ply alone needs its plies' angles."""
    entries = [*_apart(base, option), *option["stated"]]
    ply = {f"adherends.load_out.{key}" for key in PLY_KEYS if key != "ply_thickness"}
    said = {entry["path"]: entry["value"] for entry in entries if entry["path"] in ply}
    of_ply = set(said) - {"adherends.load_out.layup", "adherends.load_out.plies_dropped_at"}
    if any(entry["path"] == "adherends.load_out.modulus" for entry in entries):
        return [entry for entry in entries if entry["path"] not in ply], None, bool(of_ply)
    if not of_ply:
        return [entry for entry in entries if entry["path"] not in ply], None, False
    if "adherends.load_out.layup" not in said:
        raise MissingValues("The design is missing: the angles of the patch's plies", ["the angles of the patch's plies, or the laminate's modulus along the load and its strength"])
    return [entry for entry in entries if entry["path"] not in ply or entry["path"] in of_ply], _layup(said["adherends.load_out.layup"], "The patch's layup"), False


def _by_rule(report: dict, table: dict, load: float | None, times: float) -> dict:
    """The shortest overlap by a design rule: the plastic zones over which the adhesive passes the load it has to develop at its shear strength, and `times` transfer lengths of elastic bond beside
    them. `report`: the joint's own, worked with a bond as long as one likes. `load`: the load per unit width asked for, None for the least that anything breaks at. A doubler's is
    from its middle to one edge, and its bond passes the doubler's share of the load alone. Under a shear load in the plane no adherend's own break is worked, so the bond develops the load it
    is under, or as much of it as the adhesive passes."""
    answer = report["adhesives"][0]
    breaks = answer["breaks"] if report.get("loading") != "shear" else {"load": abs(answer["failure_load"]), "first": "adhesive"}
    share, doubler = 1.0, table.get("doubler") is not None
    if doubler:  # in a long bond the doubler takes the same share of any load
        row = next(row for row in breaks["adherends"].values() if row.get("load") and row.get("doubler_load"))
        share = row["doubler_load"] / row["load"]
    develops = min(breaks["load"], load or math.inf)
    passes, faces, transfer = develops * share, 1 if table.get("middle") is None else 2, 1 / answer["equations"]["constants"][0]["lambda"]
    plastic, elastic = passes / (faces * table["adhesives"][0]["shear_strength"]), times * transfer
    return {"develops": develops, "first": None if load is not None and load < breaks["load"] else breaks["first"], "passes": passes, "plastic": plastic, "elastic": elastic, "times": times, "transfer": transfer,
            "each": plastic + elastic, "doubler": doubler, "bonds": faces,
            "most": None if answer.get("failure_load") is None else abs(answer["failure_load"]) * share}  # what the adhesive itself passes at its failure, however long the bond


def _bends(table: dict) -> dict | None:
    """What a lap fails at with the bending of its overlap in it, and first by what, or `why` that can't be worked; None for a joint of another kind."""
    report = joint_report(joint_from_dict(table))
    answer = report["adhesives"][0]
    why = not_bent(answer)
    if why is not None:
        return {"load": None, "first": None, "fails": False, "why": why} if why in NOT_WORKED else None
    load, first, fails = _strength(with_bending(answer), _names(report))
    return {"load": load, "first": first, "fails": fails, "why": None, "peel": peel_of(answer)}


def _loaded(table: dict, asked: dict) -> set[str]:
    """The kinds of load a bond to be laid out is under, "load" along the joint and "shear" in its plane: the joint's own, one held beside them, and the one `asked` of the bond."""
    own, beside = table.get("applied") or {}, table.get("held") or []
    return {kind for kind, keys in _HELD_KINDS.items() if own.get(kind) or asked.get(kind) or any(one.get(key) for one in beside for key in keys)}


def design_joint(data: dict | None, stated: list[dict], options: list[dict] | None = None, limits: list[dict] | None = None, whole: bool = True) -> dict:
    """The bond of a joint whose materials are stated and whose lengths, and plies where it is a patch, are open: see the module's own words.
    `stated`: a description's entries, but for what is open; the repaired part is the load-in adherend and the patch the load-out one. `options`: the materials on offer, each
    a name and entries of its own. `limits`: entries under `DESIGN_PATHS`. A bond under a load along it and a shear load in its plane at once is refused, whether each is the
    joint's own, held or asked of the bond (`design.load`, `design.shear`): a load is held only against a limit of its own kind. A shear asked of a joint with none is put on it. Returns the entries of the whole joint chosen (`stated`), its table and
    report, the layout, the joints it was chosen from, and the whole table of each material's best (`each`) where there is more than one."""
    base = [entry if not str(entry["path"]).startswith("steps.") else entry | {"path": "steps.all." + str(entry["path"]).rpartition(".")[2]} for entry in stated if entry["path"] != "steps.count"]
    ladder, lengths_open = _open(stated)
    if not lengths_open:
        raise ValueError("The bond's lengths are stated already, so there is no layout to choose: ask what load it fails at, or what would make it stronger")
    if data is None or whole:
        units = next((entry["value"] for entry in stated if entry["path"] == "units"), (data or {}).get("units", "mm-MPa"))
    else:
        units = data["units"]
    held = design_limits(limits or [], units)
    if held.get("longest") is not None and held.get("damage") is not None and held["longest"] <= held["damage"]:
        raise ValueError("The patch may be no longer than the damage it covers, so no bond is left")
    asked = {kind: held[kind] for kind in _HELD_KINDS if held.get(kind) is not None}
    kind = "shear" if "shear" in asked else "load"
    in_plane = [{**entry, "path": "applied.shear"} for entry in limits or [] if entry["path"] == "design.shear"][-1:]
    choices, rows, taken = options or [{"name": "", "stated": []}], [], 0
    materials = [_laminate(base, option) for option in choices] if ladder else [([*_apart(base, option), *option["stated"]], None, False) for option in choices]
    half = lambda value: None if value is None else (value - held.get("damage", 0.0)) / (2 if held.get("damage") is not None else 1)  # noqa: E731
    room = half(held.get("longest"))  # the overlap there is room for, on each side of the damage

    def laid(option: dict, plies: int | None, lengths: list[float]) -> dict:
        count = len(lengths)
        own, angles, _ = materials[next(k for k, one in enumerate(choices) if one is option)]
        entries = [*own, {"path": "steps.count", "value": count, "unit": None}]
        stack = lambda many: "[" + "/".join(f"{angles[k % len(angles)]:g}" for k in range(many)) + "]"  # noqa: E731
        if plies is not None and angles:  # its plies in the order stated, over and over, the first against the part
            entries.append({"path": "adherends.load_out.layup", "value": stack(plies), "unit": None})
        for k, length in enumerate(lengths, 1):
            entries.append({"path": f"steps.{k}.length", "value": length, "unit": None})
            if plies is not None:
                entries.append({"path": f"steps.{k}.load_out_plies", "value": k, "unit": None})
                if angles and len(set(angles)) > 1:
                    entries.append({"path": f"steps.{k}.load_out_layup", "value": stack(k), "unit": None})
        table = describe_joint(data, entries, whole)
        if len(asked) > 1 or len(_loaded(table, asked)) > 1:  # its load would be of the one alone, with the other unsaid and no part checked for its break
            raise ValueError(BOTH_LOADS)
        if in_plane and not (table.get("applied") or {}).get("shear"):
            entries += in_plane
            table = describe_joint(data, entries, whole)
        return {"entries": entries, "table": table}

    # the load it has to carry is the one asked of it times the factor of safety (ADR-0184 amendment 50)
    factor_of = lambda table: (table.get("safety") or {}).get("factor", 1.0)  # noqa: E731

    def answered(option: dict, plies: int | None, lengths: list[float]) -> dict:
        made = laid(option, plies, lengths)
        joint = joint_from_dict(made["table"])
        if joint.loading == "both":
            raise ValueError(BOTH_LOADS)
        if "load" in asked and joint.loading != "load":  # the moduli stated are those of a shear alone, and so would its limit be
            needs = ["each adherend's modulus along the load"]
            raise MissingValues(f"A load along the joint is worked with it. The design is missing: {needs[0]}", needs, made["table"])
        report = joint_report(joint, bending=False)  # a patch over a cut bends otherwise than a lap does
        answer = report["adhesives"][0]
        if _past_by_heat(answer):
            raise ValueError(f"{PAST_BY_HEAT}, with an overlap of {sum(lengths):.4g} {UNIT_SYSTEMS[units]['length'][1]}, so no bond is laid out for it")
        breaks = answer.get("breaks") or {}
        pushed = ((made["table"].get("applied") or {}).get("load") or 0) < 0
        needs = [f"the strength in {'compression' if pushed else 'tension'} of {'the patch' if side == 'load_out' and ladder else _names(report)[side]}" for side in ("load_in", "load_out") if side in breaks.get("missing", ()) or not breaks]
        if answer["elastic_limit_load"] is None:
            needs.append("the adhesive's shear strength")
        if needs:
            raise MissingValues(f"The design is missing: {'; '.join(needs)}", needs, made["table"])
        load, first, fails = _strength(answer, _names(report))
        steps = made["table"]["steps"]
        overlap = sum(lengths)
        return {**made, "report": report, "name": option.get("name") or "", "plies": plies, "lengths": lengths, "overlap": overlap, "load": load, "first": first, "fails": fails,
                "area": sum(step["length"] * step["load_out_thickness"] for step in steps) * (2 if "damage" in held else 1) + held.get("damage", 0.0) * steps[-1]["load_out_thickness"],
                "long": overlap if "damage" not in held else held["damage"] + 2 * overlap}

    if held.get("ledge_thicknesses") is not None:
        first = laid(choices[0], 1 if ladder else None, [1.0])["table"]["steps"][0]["load_in_thickness"]
        held["ledge"] = max(held.get("ledge", 0.0), held["ledge_thicknesses"] * first)
    by_transfer = {"ledge": held.get("ledge") is None, "drop": ladder and held.get("drop") is None}
    refused, rules = None, {}
    if held.get("transfer_lengths") is not None and ladder:
        raise ValueError("A rule of the plastic zone and so many transfer lengths sizes one overlap; a patch built up of plies has a length for each step")
    for option in choices if held.get("transfer_lengths") is not None else []:
        near = answered(option, None, [_neat(held.get("ledge") or 1.0)])
        long = answered(option, None, [_neat(LONG / near["report"]["adhesives"][0]["equations"]["constants"][0]["lambda"])])
        glue, sheared, passes = long["report"]["adhesives"][0], long["report"].get("loading") == "shear", asked.get(kind)
        if sheared and long["table"].get("doubler") is not None:
            raise ValueError("The overlap by a rule of the plastic zone is worked for a doubler under a load along the joint, not under a shear load in its plane. State the overlap, and the joint is worked under it")
        if sheared:
            passes = asked.get("shear") or abs((long["table"].get("applied") or {}).get("shear") or 0) or None
        if (glue.get("failure_load") if sheared else glue["breaks"]["load"]) is None:
            raise MissingValues("The design is missing: the adhesive's plastic shear strain", ["the adhesive's plastic shear strain, or how many times the elastic one it is"], long["table"])
        if sheared and passes is None:  # with no break of a part worked there is no other load to size it by
            raise MissingValues("The design is missing: the shear load the bond has to pass", ["the shear load in the plane that the bond has to pass"], long["table"])
        rule = rules[option.get("name") or ""] = _by_rule(long["report"], long["table"], None if passes is None else passes * factor_of(long["table"]), held["transfer_lengths"])
        overlap = max(rule["each"], held.get("ledge") or 0.0) * (2 if rule["doubler"] else 1)
        if room is not None and overlap > room * (1 + 1e-9):
            refused = f"The shortest overlap by that rule is {overlap:.4g} {UNIT_SYSTEMS[units]['length'][1]}, which is longer than there is room for"
            continue
        taken += 1
        rows.append(answered(option, None, [float(f"{overlap:.6g}")]))
    for option in choices if held.get("transfer_lengths") is None else []:
        best, stale = 0.0, 0
        for plies in range(1, MOST_PLIES + 1) if ladder else [None]:
            count = plies or 1
            # the longest transfer length of the joint's steps, by its own shear lag, sets the lengths nobody did
            trial = answered(option, plies, [_neat(held.get("ledge") or 1.0)] * count) if any(by_transfer.values()) else None
            transfer = None if trial is None else max(1 / row["lambda"] for row in trial["report"]["adhesives"][0]["equations"]["constants"])
            ledges = [_neat(times * transfer) for times in (3, 5, 8)] if by_transfer["ledge"] else [short(times * held["ledge"]) for times in (1, 1.5, 2)]
            drops = [0.0] if count == 1 else [_neat(times * transfer) for times in (2, 4)] if by_transfer["drop"] else [short(times * held["drop"]) for times in (1.1, 1.5, 2)]
            top = 0.0
            for ledge, drop in itertools.product(ledges, drops):
                lengths = [drop] * (count - 1) + [ledge]
                if room is not None and sum(lengths) > room * (1 + 1e-9):
                    refused = refused or "No bond of the least lengths asked for fits in the length there is"
                    continue
                taken += 1
                row = answered(option, plies, lengths)
                rows.append(row)
                top = max(top, row["load"])
            if plies and rows and _stiffness(rows[-1]["table"]) > STIFFEST:
                break
            stale = 0 if top > best * 1.005 else stale + 1
            best = max(best, top)
            if stale >= STALE or not top and rows:
                break
    if not rows:
        raise ValueError(refused or "No bond could be laid out within the limits stated")
    # a load stated with the joint and none asked of the bond is held against the bond all the same; it does not choose the layout by itself
    applied = rows[0]["table"].get("applied") or {}
    own = None if asked else next((one for one in _HELD_KINDS if applied.get(one)), None)  # along the joint or in its plane: never both, which is refused
    kind = own or kind
    need = abs(applied[own]) if own else asked.get(kind)
    factor = factor_of(rows[0]["table"])
    carries = [row for row in rows if need is not None and keeps(row["load"], need * factor)]

    def pick(among: list[dict]) -> dict:
        top = max(row["load"] for row in among)
        return min((row for row in among if row["load"] >= top * (1 - NEAR)), key=lambda row: (row["area"], -row["load"]))

    aim = held.get("aim") or AIMS[0 if need is None or own else 1]  # a load it has to carry, and no more said, is met with the least material
    chosen = min(carries, key=lambda row: (row["area"], -row["load"])) if carries and aim == "lightest" else pick(carries or rows)
    groups: dict[tuple, list[dict]] = {}
    for row in rows:
        groups.setdefault((row["name"], row["plies"]), []).append(row)
    # beside it: its own material with fewer and more plies, and the best of every other material
    beside = [pick(group) if key != (chosen["name"], chosen["plies"]) else chosen for key, group in groups.items() if key[0] == chosen["name"] and (key[1] is None or abs(key[1] - chosen["plies"]) <= 2)]
    others = [pick([row for row in rows if row["name"] == option.get("name")]) for option in choices if (option.get("name") or "") != chosen["name"] and any(row["name"] == option.get("name") for row in rows)]
    line = lambda row: {key: row[key] for key in ("name", "plies", "lengths", "overlap", "long", "load", "first", "fails", "area")} | {"chosen": row is chosen}  # noqa: E731
    steps = chosen["table"]["steps"]
    bends = None if ladder or "damage" in held else _bends(chosen["table"])
    if bends is not None and need is not None and bends["load"] is not None:
        bends["met"] = keeps(bends["load"], need * factor)
    return {"stated": chosen["entries"], "table": chosen["table"], "report": chosen["report"], "chosen": line(chosen), "options": [line(row) for row in (*beside, *others)], "worked": taken,
            **({} if len(choices) < 2 else {"each": [{"name": row["name"], "joint": row["table"]} for row in (chosen, *others)]}),  # every value each material's best was worked with
            "steps": [{"length": step["length"], "plies": None if chosen["plies"] is None else k, "thickness": step["load_out_thickness"]} for k, step in enumerate(steps, 1)],
            "bends": bends,
            "need": None if need is None else {"load": need, "kind": kind, "met": keeps(chosen["load"], need * factor), "any": bool(carries), **({"stated": True} if own else {}), **({} if factor == 1 else {"factor": factor, "needs": need * factor})}, "aim": aim,
            "damage": held.get("damage"), "longest": held.get("longest"), "width": held.get("width"), "ledge": held.get("ledge"), "drop": held.get("drop"),
            "units": {"length": UNIT_SYSTEMS[units]["length"][1], "force": UNIT_SYSTEMS[units]["N"][1]},
            "by_plies": [{"name": name, "points": [{"plies": plies, "load": max(row["load"] for row in group)} for (own_name, plies), group in groups.items() if own_name == name]} for name in dict.fromkeys(key[0] for key in groups)] if ladder else [],
            "by_transfer": [key for key, own_length in by_transfer.items() if own_length and not rules], "rule": rules.get(chosen["name"]), "most": max(row["load"] for row in rows), "stiffness": _stiffness(chosen["table"]), "ply_aside": any(aside for _, _, aside in materials)}
