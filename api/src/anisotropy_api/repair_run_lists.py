"""The two lists of what a repair's run really uses (`run_lists`, ADR-0251), made for a repair's plan from the plan and the description it changes.

The run is sent the whole description, so every value of it that the sentence did not give is listed, one line for each of its tables, and
only where a run of this plan reads it: the hand calculation reads no panel and no fracture energy, and following the bond raises a pull of
its own. A new material or a new adhesive starts its table afresh (the engine's `describe_repair`), so what the old one held and the new one
does not state is gone from the run: that is said too, since an adhesive with no shear strength is judged against none."""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any, Iterable

from anisotropy_engine.library import library_adhesive, library_material
from anisotropy_engine.repair import RepairChange, repair_unstated
from anisotropy_engine.repair.changes import FILE_KINDS, QUANTITIES, angle_words, change_repair, count_words, shown
from anisotropy_engine.repair.repair_file import EVERY_ENERGY, SHEAR_LAW, STRENGTHS, THROUGH
from anisotropy_engine.units import UNIT_SYSTEMS

from . import library_lines, planner_kinds, run_lists
from .example_repair import EXAMPLES
from .planner import numbers_written

KEPT = ", kept from before"
# What each step does in the words engineers use for it, as `part_run_lists.MEANS`: only words the step really takes, or its purpose
MEANS: dict[str, str] = {
    "sweep": "sweep vary varying compare comparing try smallest repair range values load elastic adhesive stays stay",
    "use_pick": "pick best smallest repair chosen that one",
    "solve": "solve slice finite element fe fea model check analysis analyze analyse shear peel stress stresses",
    "bond": "follow bond bondline adhesive until lets go let fails fail softens debonds load",
    "plies": "carry pull load until cannot can't hold no longer fails fail breaks break plies ply bond damage crack ultimate",
    "answer": "result results answer",
    "hold": "grip gripped grips hold held clamp clamped panel strip ends apart free bend flat",
    "gauge": "gauge read reads reading measure measured strain extensometer centred",
    "weave": "woven weave fabric cloth tape unidirectional",
}
SHARED = "repair patch laminate skin part damaged area cut cutout out bond bonded steps step plies ply each every new adhesive film thick long wide load change update set lay laid layup"
# what the engineer calls a value of the adhesive that its line names otherwise
ALLOWABLE = "allowable allowed stress limit reaches"
_ONE_CASE = re.compile(r"(?:two|three|four|five|six)\s+\S+|one at a time|in turn|followed by.*|[a-z]", re.IGNORECASE)  # how a sentence sets out its cases
SLICES = ("solve", "bond", "plies")  # the runs that model the slice; the rest is worked by hand

# each value of a table in words, in the order a line gives them, with the runs that read it (None: every one)
_ADHESIVE = (("shear_modulus", "shear modulus", None), ("thickness", "bondline", None), ("shear_strength", "shear strength", None),
             ("poisson", "Poisson's ratio", SLICES), ("peel_strength", "peel strength", SLICES),
             ("peel_energy", "fracture energy in peel", ("bond", "plies")), ("shear_energy", "fracture energy in shear", ("bond", "plies")))
_TABLES = {"parent": "The laminate", "patch": "The patch", "cover": "The cover plies"}
_GROUPS = ((THROUGH, "constants through the thickness", SLICES), (STRENGTHS, "ply strengths", SLICES),
           (EVERY_ENERGY, "fracture energies", ("plies",)), (SHEAR_LAW, "shear yielding and softening", ("plies",)))


def changed_repair(repair: dict[str, Any], steps: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """The description a plan's changes leave, as its runs are sent it."""
    for step in steps:
        if step.get("tool") in (*planner_kinds.REPAIR_CHANGES, "use_pick") and isinstance(step.get("change"), dict):
            repair = change_repair(repair, RepairChange(**step["change"]))
    return repair


def _said_paths(steps: Iterable[dict[str, Any]], sentence: str, repair: dict[str, Any], after: dict[str, Any]) -> set[str]:
    """Each value of the description a step states, by its path; one a step only restates as the repair held it, and the sentence never
    writes, is still the repair's own."""
    written = {abs(n) for n in numbers_written(sentence)}
    out: set[str] = set()
    for step in steps:
        change = step.get("change")
        if step.get("tool") not in (*planner_kinds.REPAIR_CHANGES, "use_pick") or not isinstance(change, dict):
            continue
        if change["action"] == "set":
            out.add(".".join(QUANTITIES[change["quantity"]][:2]))
        elif change["action"] != "describe":
            out |= {"steps.count", "steps.plies"} | ({"patch.layup"} if change.get("angles") else set())
        for entry in change.get("stated") or []:
            table, _, key = entry["path"].partition(".")
            held = (repair.get(table) or {}).get(key) if key else None
            if key and isinstance(entry.get("value"), (int, float)) and entry["value"] == held and abs(Decimal(str(held))) not in written:
                continue
            out |= {f"{table}.{k}" for k in ("E1", "E2", "G12", "nu12", *(THROUGH if key == "isotropic" else ()))} if key in ("E", "nu", "isotropic") \
                else {f"{table}.layup"} if key == "plies" and table in _TABLES else {entry["path"]}
            if key == "library":  # its published values stand in the table, and the step's own line gives them
                out |= {f"{table}.{k}" for k in after.get(table) or {} if k != "layup" and k != "overlap"}
    return out


def _unit(table: str, key: str, system: dict[str, Any]) -> str:
    kind = FILE_KINDS.get(table, {}).get(key)
    return f" {system[kind][1]}" if kind else ""


def _amount(table: str, key: str, value: Any, system: dict[str, Any]) -> str:
    if isinstance(value, list):
        return f"{', '.join(shown(v) for v in value)}{_unit(table, key, system)}"
    return f"{shown(value)}{_unit(table, key, system)}" if isinstance(value, (int, float)) else str(value)


def _name(table: dict[str, Any]) -> str:
    if "library" not in table:
        return f"{table.get('name') or 'a typed ply'}"
    try:
        return library_material(table["library"], table.get("dataset")).name
    except ValueError:
        return str(table["library"])


def _lines(after: dict[str, Any], said: set[str], tools: set[str]) -> list[tuple[str, tuple[str, ...]]]:
    """What the plan's runs read of the description beside what the sentence gives, one line a table, with the paths each is from."""
    system = UNIT_SYSTEMS[after["units"]]
    reads = lambda runs: runs is None or bool(tools & set(runs))  # noqa: E731
    left = lambda table, key: key in (after.get(table) or {}) and f"{table}.{key}" not in said  # noqa: E731
    out: list[tuple[str, tuple[str, ...]]] = []

    def add(head: str, parts: list[tuple[str, str]]) -> None:
        if parts:
            out.append((f"{head}: {', '.join(words for words, _ in parts)}", tuple(path for _, path in parts)))

    external = after.get("kind") == "external"
    shape = [(f"damage {_amount('damage', 'diameter', after['damage']['diameter'], system)} across", "damage.diameter")] if left("damage", "diameter") else []
    count = after["steps"].get("count")
    shape += [(f"{count_words(count)} {'step' if count == 1 else 'steps'}", "steps.count")] if left("steps", "count") else []
    if "steps.plies" not in said and (left("steps", "count") or left("steps", "plies")):
        per = after["steps"].get("plies", 1)
        shape.append((f"{count_words(per)} {'ply' if per == 1 else 'plies'} in each step", "steps.plies"))
    if left("steps", "length"):
        length = after["steps"]["length"]
        shape.append((f"{'ledges' if isinstance(length, list) else 'each step'} {_amount('steps', 'length', length, system)} long", "steps.length"))
    if shape and "kind" not in said:
        shape.insert(0, ("a patch bonded on top over a hole" if external else "a flush patch in a stepped cut", "kind"))
    if "patch.shape" not in said and (shape or "shape" in (after.get("patch") or {})):
        strip = (after.get("patch") or {}).get("shape") == "strip"
        shape.append(("a strip across the panel" if strip else "round", "patch.shape"))
    add("The repair's shape", shape)

    for table, head in _TABLES.items():
        held = after.get(table)
        if not isinstance(held, dict):
            if table == "patch":
                out.append(("The patch: the laminate's own material in the angles of the plies removed", ("patch",)))
            continue
        parts: list[tuple[str, str]] = []
        typed = "library" not in held and "E1" in held
        if left(table, "library") or typed and f"{table}.E1" not in said:
            parts.append((_name(held), f"{table}.library" if "library" in held else f"{table}.E1"))
        if typed:
            parts += [(f"{key} {_amount(table, key, held[key], system)}", f"{table}.{key}") for key in ("E1", "E2", "G12", "nu12") if left(table, key)]
        if not typed and "library" not in held:
            parts.append(("the laminate's own material" if table == "patch" else "the patch's own material", table))
        if left(table, "ply_thickness"):
            parts.append((f"{_amount(table, 'ply_thickness', held['ply_thickness'], system)} a ply", f"{table}.ply_thickness"))
        if left(table, "layup"):
            parts.append((f"plies {angle_words(held['layup'])}", f"{table}.layup"))
        elif table == "patch" and "layup" not in held:
            parts.append(("in the angles of the plies removed", "patch"))
        if left(table, "overlap"):
            past = "the hole's edge" if table == "patch" else "the widest cut"
            parts.append((f"reaching {_amount(table, 'overlap', held['overlap'], system)} past {past}", f"{table}.overlap"))
        for keys, words, runs in _GROUPS:
            if reads(runs) and (given := [key for key in keys if left(table, key)]):
                values = ", ".join(f"{key.replace('_', ' ')} {_amount(table, key, held[key], system)}" for key in given)
                parts.append((f"{words} {values}", f"{table}.{given[0]}"))
        if any("own material" not in words for words, _ in parts):
            add(head, parts)
    add("The adhesive", [(f"{words} {_amount('adhesive', key, after['adhesive'][key], system)}", f"adhesive.{key}")
                         for key, words, runs in _ADHESIVE if reads(runs) and left("adhesive", key)])
    if reads(SLICES):
        panel = after.get("panel") or {}
        parts = [(f"{_amount('panel', key, panel[key], system)} {words}", f"panel.{key}") for key, words in (("length", "long"), ("width", "wide")) if left("panel", key)]
        if "panel.held" not in said:
            parts.append(("gripped at its ends" if panel.get("held") == "ends" else "held flat on its back face", "panel.held"))
        if left("panel", "gauge"):
            parts.append((f"a gauge {_amount('panel', 'gauge', panel['gauge'], system)} long on the {panel.get('gauge_face', 'back')} face", "panel.gauge"))
        add("The panel", parts)
        if isinstance(after.get("delamination"), dict) and tools & {"bond", "plies"}:
            out.append((f"The patch's plies may part from each other, between {after['delamination'].get('between')}", ("delamination",)))
    if isinstance(after.get("pocket"), dict):
        fill = "resin" if after["pocket"].get("fill") == "resin" else "the patch"
        out.append((f"The deepest step filled with {fill}", ("pocket",)))
    if left("applied", "load"):
        own = bool(tools & set(SLICES)) and not tools & {"solve", "sweep"}  # these two raise a pull of their own until the repair lets go
        out.append((f"The load{', for the hand calculation alone, as the run raises a pull of its own' if own else ''}: "
                    f"{_amount('applied', 'load', after['applied']['load'], system)}", ("applied.load",)))
    return out


def held_by(repair: dict[str, Any], steps: list[dict[str, Any]], sentence: str) -> list[tuple[str, bool]]:
    """What the plan's runs take of the repair as its changes leave it, each line with whether it is still an example repair's own."""
    after = changed_repair(repair, steps)
    if "steps" not in after or "adhesive" not in after:
        return []
    tools = {str(s.get("tool")) for s in steps}

    def at(data: dict[str, Any], path: str) -> Any:
        table, _, key = path.partition(".")
        held = data.get(table)
        return held.get(key) if key and isinstance(held, dict) else held

    lines = _lines(after, _said_paths(steps, sentence, repair, after), tools)
    return [(says, any(repair.get("units") == e["units"] == after["units"] and all(at(after, p) == at(e, p) for p in paths) for e in EXAMPLES))
            for says, paths in lines]


def dropped(repair: dict[str, Any], steps: list[dict[str, Any]]) -> list[str]:
    """What the repair held and its runs are no longer sent, because a step's new adhesive or new material starts its table afresh."""
    after = changed_repair(repair, steps)
    system = UNIT_SYSTEMS.get(repair.get("units"))
    out = []
    if system is None:
        return out
    gone = lambda table: [key for key in repair.get(table) or {} if key not in (after.get(table) or {})]  # noqa: E731
    if isinstance(repair.get("adhesive"), dict) and (lost := set(gone("adhesive")) - {"library"}):
        named = [f"{words} {_amount('adhesive', key, repair['adhesive'][key], system)}" for key, words, _ in _ADHESIVE if key in lost]
        judged = ": without a shear strength, no load is given for the adhesive's elastic limit" if "shear_strength" in lost else ""
        out.append(f"A new adhesive with no {_or([words for key, words, _ in _ADHESIVE if key in lost])}{judged}. The old adhesive's are not used: {', '.join(named)}")
    for table, whose in (("parent", "the laminate"), ("patch", "the patch"), ("cover", "the cover plies")):
        if not isinstance(after.get(table), dict):
            if isinstance(repair.get(table), dict):
                out.append(f"A repair without {whose}: the plies held before are not used")
            continue
        lost = set(gone(table))
        if groups := [words for keys, words, _ in _GROUPS if lost & set(keys)]:
            out.append(f"A new material for {whose} with no {_or(groups)} typed: the old material's are not used")
    if "gauge" in gone("panel"):
        out.append("A panel with no gauge: it reads a strip gripped at its ends alone")
    return out


def _or(words: list[str]) -> str:
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} or {words[-1]}"


def not_used(sentence: str, steps: list[dict[str, Any]], unread: Iterable[str], held: Iterable[str], after: dict[str, Any], cases: bool = False) -> list[str]:
    """What the sentence says that the repair's run does not take. `held` is what the run takes of the repair itself, as the card says it."""
    tools = list(dict.fromkeys(str(s.get("tool")) for s in steps))
    words = planner_kinds.REPAIR_TOOL_WORDS
    # a value the repair already has is taken when the sentence repeats it, whatever this plan's runs read of it
    whole = [*held, *(says for says, _ in _lines(after, set(), set()))] if "steps" in after and "adhesive" in after else list(held)
    allowable = any("shear strength" in str(w) for w in (*whole, *(s.get("line") for s in steps)))
    listed = run_lists.not_used(sentence, steps, runs=(*planner_kinds.REPAIR_RUNS, *SLICES, "sweep", "use_pick", *planner_kinds.REPAIR_CHANGES), unread=unread,
                                holds=[*whole, *(entry["says"] for entry in _folded(after, steps) if entry["how"] == "library")],
                                run_words=[words[t][0] for t in tools if t in words and t in (*SLICES, "sweep")],
                                names=[SHARED, *([ALLOWABLE] if allowable else []), *(MEANS[t] for t in tools if t in MEANS)])
    return [phrase for phrase in listed if not (cases and _ONE_CASE.fullmatch(phrase))]


# the elements beside an edge, as a share of the bondline's thickness: `repair_model.FINE_PER_BONDLINE` and `repair_bond`'s, held to them by a test
FINE_PER_BONDLINE = {"solve": 8, "bond": 4}


def _mesh_words(after: dict[str, Any], run: str) -> str:
    """The mesh of the solve of the slice, or of the run that follows the bond or the plies, which has its own."""
    thick = (after.get("adhesive") or {}).get("thickness")
    system = UNIT_SYSTEMS[after["units"]]
    if not isinstance(thick, (int, float)):
        return "The element sizes the software sets as the run starts; the result gives them"
    per = FINE_PER_BONDLINE[run]
    size = _amount("adhesive", "thickness", float(f"{thick / per:.4g}"), system)
    return (f"{'In the run to failure, elements' if run == 'bond' else 'Elements'} about {size} long beside the edges of the bond, 1/{per} of the bondline's thickness, which the software sets; they grow away from "
            f"the edges" + (", and are kept short enough for a crack of the fracture energies used" if run == "bond" else ""))


def _library_words(table: dict[str, Any], slices: bool) -> str:
    try:
        record = library_material(table["library"], table.get("dataset"))
    except ValueError:
        return f"The stiffness and ply thickness of {_name(table)}, the library's"
    said = library_lines.library_line(record.name, table["library"], table.get("dataset"), only=(*library_lines.STIFFNESS, *(library_lines.STRENGTHS if slices else ())))
    thick = "" if "ply_thickness" in table or record.ply_thickness_m is None else f"; {1000 * record.ply_thickness_m:.6g} mm a ply"
    return said + thick


def _library_glue(ident: str) -> str:
    glue = library_adhesive(ident)
    named = {"shear_modulus": "shear modulus", "shear_strength": "shear strength", "thickness": "tested bondline"}
    said = ", ".join(f"{named.get(v.role, v.role)} " + (f"{1000 * v.value:.4g} mm" if v.role == "thickness" else f"{library_lines.figure(v.value / 1e6)} MPa") for v in glue.values)
    return f"The published values of {glue.name}, the library's: {said}"


def _swept(change: dict[str, Any], after: dict[str, Any]) -> str:
    """The range a sweep takes when the sentence gives none, in numbers: a fifth of the value as it stands to twice it."""
    if change.get("quantity") == "steps":
        return "Every way the same plies can be grouped in equal steps"
    path = QUANTITIES.get(str(change.get("quantity")))
    table, key = (path[0], path[1]) if path else ("", "")
    now = (after.get(table) or {}).get(key) if isinstance(after.get(table), dict) else None
    said = "The range of the sweep the software sets: from a fifth of the value as it stands to twice it"
    return said + (f", {_amount(table, key, float(f'{0.2 * now:.4g}'), UNIT_SYSTEMS[after['units']])} to {_amount(table, key, 2 * now, UNIT_SYSTEMS[after['units']])}"
                   if isinstance(now, (int, float)) else "")


def _folded(after: dict[str, Any], steps: list[dict[str, Any]]) -> list[dict[str, str]]:
    """The library's values and the software's own settings: every other thing the run takes, folded on the card."""
    tools = {str(s.get("tool")) for s in steps}
    out = []
    out += [{"how": "library", "says": says} for says in dict.fromkeys(_library_words(after[t], bool(tools & set(SLICES))) for t in _TABLES
                                                                          if isinstance(after.get(t), dict) and "library" in after[t])]
    adhesive = after.get("adhesive") or {}
    if "library" in adhesive:
        out.append({"how": "library", "says": _library_glue(adhesive["library"])})
    cut = next((s["change"].get("cut_faces") for s in steps if s.get("tool") == "solve" and isinstance(s.get("change"), dict)), None)
    if cut == "open":
        out.append({"how": "standard", "says": "The cut faces of the plies left open: only the bondline carries the load across"})
    out += [{"how": "standard", "says": _mesh_words(after, run)} for run, of in (("solve", {"solve"}), ("bond", {"bond", "plies"})) if tools & of]
    out += [{"how": "standard", "says": _swept(s["change"], after)} for s in steps
            if s.get("tool") == "sweep" and not (s["change"].get("start") or s["change"].get("values"))]
    return out


def also_uses(repair: dict[str, Any], steps: list[dict[str, Any]], held: Iterable[tuple[str, bool]]) -> list[dict[str, str]]:
    """What the repair's runs take that the sentence did not say, and first what a new adhesive or material left them without."""
    lost = [{"how": "stand-in", "says": says} for says in dropped(repair, steps)]
    if repair_unstated(repair):  # begun by this plan: nothing was there before, so a value the sentence leaves out is the software's reading
        lines = [{"how": "stand-in", "says": f"{says}, as your message does not say"} for says, _ in held]
    else:
        lines = [{"how": "example", "says": f"{says}, the example's"} if example else {"how": "kept", "says": f"{says}{KEPT}"} for says, example in held]
    return [*lost, *lines, *_folded(changed_repair(repair, steps), steps)]
