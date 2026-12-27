"""The two lists of what a coupon's or a plate's run really uses (`run_lists`, ADR-0251), made from the plan and the setup it changes.

The run is sent the rows `planner.run_values` gives and no other, so the first list is read from those rows as the plan's changes leave them,
less the ones a step of the plan sets. A row takes one value, so a word in the quote of a step is no proof that the step took it: it counts
only where the step's line, what the step does (`MEANS`) or the setup holds it, as on the wing's page.

A size inside a worked-out force ("90 MPa × 20 mm × 1.04 mm") sets the force and not the coupon: it counts as used only where the coupon
itself has it, so a strip said to be 20 mm wide on a coupon 25 mm wide is shown."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Any, Callable, Iterable

from anisotropy_engine.library import library_material

from . import planner, proposals, run_lists, run_rows, setup_tools, tool_list

RUNS = ("check", "run", "qa")
HELD = ", as the setup has it"  # this page's own words for a value no change moved
# What each step does in the words engineers use for it (as `part_run_lists.MEANS`): only words the step really takes, or its purpose
MEANS: dict[str, str] = {
    "coupon": "coupon specimen strip sample made test tested tensile set setup laminate composite flat straight rectangular layup stack thick thickness total",
    "plate": "plate panel made set setup laminate composite flat rectangular layup stack thick thickness total",
    "unnotched tension": "tension tensile pull pulled pulling unnotched stretch stretched grip grips gripped clamped load loaded",
    "open-hole tension": "tension tensile pull pulled pulling open hole centre center central grip grips gripped clamped load loaded",
    "three-point bending": "bend bending bent flexure flexural three point three-point supports support rests nose pushed push mid-span middle halfway load loaded",
    "four-point bending": "bend bending bent flexure flexural four point four-point supports support rests noses pushed push load loaded",
    "layup": "layup lay laid lays stack stacked stacking sequence plies ply bottom top first up from degrees symmetric mirrored each angle angles axis",
    "length": "length long",
    "width": "width wide",
    "tab_length": "tab tabs grip grips end ends bonded untabbed",
    "hole_diameter": "hole diameter across centre center central",
    "ply_thickness": "ply plies thick thickness total equal each",
    "material": "material ply lamina properties constants modulus moduli stiffness longitudinal transverse poisson poisson's ratio strengths strength shear "
                "fibre fiber fibres matrix tension compression tensile compressive own xt xc yt yc e1 e2 g12 v12 nu12 s made "
                "swap prepreg softer stiffer stronger weaker one",
    "control": "force load loaded displacement travel stroke controlled control grip grips moved moves move pull pulled push pushed apply applied top",
    "value": "force load loaded displacement travel stroke moved moves move pull pulled push pushed mean average stress nominal apply applied top grip grips total gives giving",
    "element_size": "mesh element elements size",
    "criteria": "criterion criteria failure judge judged",
    "hold": "hold held kept keep fix fixed cannot support supported supports rest rests slide sliding slip slipping edge edges side sides end ends own line same itself",
    "move": "move moved moves displacement stroke pull pulled push pushed edge end",
    "force": "force load loaded apply applied pull pulled push pushed tension compression compress total edge end",
    "pressure": "pressure load loaded uniform face press pressed presses put apply applied suction underside over whole",
    "free": "free release released remove hold support",
    "unload": "unload remove removed load",
    "run": "run solve solved analyse analyze analysis static calculate results result strength stress strain displacement deflection",
}
# A turn left free and a clamp are each other's opposite, so each word counts only where a hold's line says so
CLAMPED, TURNS = "clamp clamped built-in encastre rigid rigidly", "simple simply pinned hinged turn turns rotate rotates free freely"
SINE = "p0 sin sine sinusoidal cos cosine half double pi x y a b peak middle"
_PLACE_OF_A_PLY = re.compile(r"\b(top|bottom|upper|lower|uppermost|lowest|outer|outermost|inner|innermost|middle)(?=(?:\s+(?:±|[-+])?\d+(?:[- ]?deg\w*|\s*°)?)?[\s-]+(?:ply|plies|layers?)\b)")
_ORDINALS = "first second third fourth fifth sixth seventh eighth ninth tenth one thicker thinner"
_LABELS = re.compile(r"(?:(?<=^)|(?<=[\s(]))([a-h])[.)](?=\s)")  # "a." and "(b)" before the cases of a list
# "with 0 degrees along the applied load", "0 is along x", "angles from the x axis"
_DATUM = re.compile(r"(?<![\w./])0\s*(?:°|deg(?:rees?)?)?\s+(?:(?:is|runs?|points?|lies|being|taken|measured)\s+){0,2}(?:along|parallel to|in|on)\s+(?:the\s+)?[\w-]+(?:\s+(?:load|axis|direction))?"
                    r"|\bangles?\s+(?:(?:is|are|being)\s+)?(?:(?:counted|measured|taken|given)\s+)?(?:from|to)\s+(?:the\s+)?[\w-]+(?:\s+(?:load|axis|direction))?", re.IGNORECASE)
ASKS = "break breaks fail fails survive hold holds safe strong enough"
PHRASES = ("first ply failure", "first ply to fail")
SIZES = {"length": "length", "width": "width", "tab_length": "tab length", "narrow_width": "narrow width", "narrow_length": "narrow length", "radius": "fillet radius",
         "span": "support span", "overhang": "overhang", "load_span": "loading span", "hole_diameter": "hole diameter", "thickness": "thickness"}
CONSTANTS = ("own_E1", "own_E2", "own_G12", "own_nu12", "own_F1t", "own_F1c", "own_F2t", "own_F2c", "own_F6")
_LABEL_UNIT = re.compile(r"\s*\(([^()]*)\)\s*$")
_NOT_LISTED = frozenset({"form_version", "input", "units", "test", "supports", "loads", "regions"})  # said beside the size, or listed by region
_PLACES = ("edge", "side", "end", "face", "hole", "tab", "corner", "area", "region", "strip", "patch")


def _form(content: dict[str, Any]) -> dict[str, str]:
    return {key: str(value).strip() for key, value in setup_tools.form_of(content).items() if str(value or "").strip()}


def _after(content: dict[str, Any], steps: list[dict[str, Any]]) -> dict[str, Any]:
    return setup_tools.change_setup(content, planner.changes_of(steps)).content


def _as_run(after: dict[str, Any], every: bool) -> tuple[dict[str, Any], list[str]]:
    """The setup as the run takes it, and what stands in where its test is one this run does not take: such a setup is sent as the tension
    strip the values leave unsaid, without the rows only its own test reads."""
    form = _form(after)
    left_out = {row.key: row for row in run_rows.not_used(form, planner.run_values(after, every))}
    if "test" not in left_out:
        return after, []
    taken = str(run_rows.UNSAID["test"])
    sizes = [f"{words} {_with_unit(key, form)}" for key, words in SIZES.items() if key in left_out]
    kept = {key: value for key, value in form.items() if key == "test" or key not in left_out}
    return {**after, "form": {**kept, "test": taken}}, [f"The setup's test is {form['test']}, and this run does not take it: it is run as an {taken} coupon"
                                                       + (f", without the {' and the '.join([', '.join(sizes[:-1]), sizes[-1]] if sizes[1:] else sizes)}" if sizes else "")]


def _set_by(steps: Iterable[dict[str, Any]]) -> set[str]:
    """The rows a step of the plan sets or restates, which its own line on the card says."""
    out: set[str] = set()
    for step in steps:
        change = step.get("change") or {}
        if change.get("action") == "layup":
            out |= {*setup_tools._ply_keys(), "symmetric"}
        elif change.get("action") == "row":
            out.add(str(change.get("key")))
        else:  # a row restated as the setup has it may carry no change
            out |= {f["key"] for f in setup_tools._fields() if str(step.get("line")).split(": ")[0] in {f["label"], *(f.get("labels") or {}).values()}}
    if "value" in out and any("so the Loading type is" in str(s.get("line")) for s in steps):
        out.add("control")
    return out


def _unit(key: str, form: dict[str, str]) -> str:
    """The unit of a row in the setup's own units, as its label has it; the load's is the loading type's."""
    labels = setup_tools.unit_labels(form)
    if key == "value":
        return labels["length"] if form.get("control") == "displacement" else labels["force"]
    f = setup_tools._field(key) or {}
    found = _LABEL_UNIT.search((f.get("labels") or {}).get(setup_tools.units_of(form), f.get("label", "")))
    return found.group(1) if found and f.get("kind") in ("number", "whole") else ""


def _with_unit(key: str, form: dict[str, str]) -> str:
    unit = _unit(key, form)
    return f"{form[key]} {unit}" if unit else form[key]


def _material(form: dict[str, str]) -> Any:
    try:
        return library_material(form["library"]) if form.get("library") else None
    except (ValueError, KeyError):
        return None


def _angles(form: dict[str, str]) -> list[str]:
    return [form[key] for key in setup_tools._ply_keys() if key in form]


def _mirrored(form: dict[str, str]) -> bool:
    return form.get("symmetric", "").lower() in ("yes", "true")


def _own_lengths(form: dict[str, str]) -> list[Decimal]:
    """The coupon's or the plate's own lengths in mm: its sizes, one ply and the whole stack."""
    in_mm = run_lists._LENGTHS.get(setup_tools.unit_labels(form)["length"], Decimal(1))
    out = []
    for key in (*SIZES, "ply_thickness"):
        try:
            out.append(Decimal(form[key]) * in_mm)
        except (KeyError, InvalidOperation):
            continue
    sides = 2 if _mirrored(form) else 1
    if "ply_thickness" in form:
        plies = [n for n in map(setup_tools._decimal, re.split(r"[,;]\s*", form["ply_thickness"])) if n is not None]
        return out + [n * in_mm for n in plies] + [(sum(plies) if len(plies) > 1 else sum(plies) * len(_angles(form))) * in_mm * sides]
    material = _material(form)
    if material is None or not getattr(material, "ply_thickness", None):
        return out
    ply = Decimal(str(material.ply_thickness)) * 1000  # the library is in SI
    return [*out, ply, ply * len(_angles(form)) * sides]


def _held_as(form: dict[str, str], turned: bool) -> Callable[[str], bool]:
    """Whether a layup or a material written in the sentence is the setup's own: a layup by its plies one by one, counted from x where the
    plan turned it, and a material by its name with its marks off ("IM7/8552" is IM7 / 8552)."""
    plies = [float(a) for a in _angles(form) if setup_tools._decimal(a) is not None]
    plies += plies[::-1] if _mirrored(form) else []
    material = _material(form)
    names = [] if material is None else [run_lists._marks_off(material.name), run_lists._marks_off(form["library"])]

    def same(written: str) -> bool:
        for layup in [written, *([proposals._turn_layup(written)] if turned else [])]:
            parts = proposals._layup_parts(layup) if layup else None
            if parts is not None and parts[0] and parts[0] + (parts[0][::-1] if parts[1] else []) == plies:
                return True
        name = run_lists._marks_off(written)
        return len(name) > 2 and any(name in whole for whole in names)
    return same


def _setup_step(form: dict[str, str], lines: Iterable[str], cases: int) -> dict[str, Any]:
    """The setup itself as something that receives: its material, its plies one by one, what its test stands on and how many edges are held, with the
    count of cases its message lists."""
    material = _material(form)
    edges = {line.split(":")[0] for line in lines if line.startswith("Edge-") and ": force" not in line and ": pressure" not in line}
    stands = {planner.BENDING_TEST: "2 supports 3 points", setup_tools.FOUR_POINT_TEST: "2 supports 4 points"}.get(form.get("test", ""), "")
    plies = [float(a) for a in _angles(form) * (2 if _mirrored(form) else 1) if setup_tools._decimal(a) is not None]
    return {"tool": "setup", "line": f"{material.name if material is not None else ''}. {stands}. {f'{len(edges)} edges, {len(edges)} sides' if edges else ''}. {cases or ''}",
            "change": {"angles": plies}}


def _as_written(step: dict[str, Any], form: dict[str, str]) -> dict[str, Any]:
    """A step with its value in the setup's unit beside its line, where the line gives a number under a row's label, and without the sizes a
    worked-out force is multiplied by, which are the coupon's only where the coupon has them."""
    change = dict(step.get("change") or {})
    line = str(step.get("line"))
    key = change.get("key")
    if change.get("action") == "layup":
        plies = _angles(form) * (2 if _mirrored(form) else 1)
        change["angles"] = [float(a) for a in plies if setup_tools._decimal(a) is not None]
        line = f"{line} {' '.join(f'{a} degrees' for a in plies)}"
    elif change.get("action") == "row" and key == "value":
        change.pop("value", None)
        line = f"{re.sub(r'×\s*[^×=≈)]*', ' ', line)} {form.get('value', '')} {_unit('value', form)}"
    elif change.get("action") == "row" and key in form:
        ply = setup_tools._ply_keys()
        # a ply's angle as the sentence counts it, where the line turned it: "(30 counted from x is -60 counted from y ...)"
        turned = "".join(f" {n} degrees" for n in re.findall(r"\(([-+]?\d+(?:\.\d+)?) counted from x", line)) if key in ply else ""
        line = f"{line} {_with_unit(key, form)}{' degrees' if key in ply else ''} {form[key] if key in CONSTANTS else ''}{turned}"
    return {**step, "line": line, "change": change or None}


def _means(sentence: str, steps: list[dict[str, Any]], form: dict[str, str], lines: Iterable[str], cases: int) -> list[str]:
    """The words engineers use for what this plan's steps do and for the setup as they leave it."""
    plain, lines = proposals._plain(sentence), list(lines)
    told = " ".join([*(str(s.get("line")) for s in steps), *lines])
    plate = form.get("test") == setup_tools.plate_test()
    out = [MEANS["plate" if plate else "coupon"], MEANS.get(form.get("test", ""), "")]
    for step in steps:
        change = step.get("change") or {}
        key = str(change.get("key") or "")
        out.append(MEANS.get(str(step.get("tool")), ""))
        if key:
            out.append(MEANS["material"] if key.startswith("own_") or key in ("library", "G13", "G23") else MEANS["layup"] if key.startswith("ply_") and key != "ply_thickness"
                       else MEANS.get(key, ""))
        if key.startswith("ply_"):
            out.append(_ORDINALS)
    if form.get("length") and form.get("length") == form.get("width"):
        out.append("square side")
    for line in [*lines, *(str(s.get("line")) for s in steps if s.get("tool") == "hold")]:
        out.append(CLAMPED if "encastre" in line or "tilt about x" in line and "tilt about y" in line else TURNS if "held along" in line else "")
    if "through the thickness" in told:
        out.append("full whole thickness height")
    if "half-sine" in told:
        out.append(SINE)
    if cases:
        out += ["once twice time times", *_LABELS.findall(plain)]
    if not re.search(r"\b(?:top|bottom|upper|lower|middle)\s+(?:edge|end|side|face|surface|tab|grip)", plain):
        out += _PLACE_OF_A_PLY.findall(plain)
    return out


def _axis_words(sentence: str, steps: Iterable[dict[str, Any]], form: dict[str, str]) -> list[str]:
    """The words that say where 0 degrees points ("with 0 along the length"), where the plan read them: its layup's step says so when it did
    not. A layup kept from the setup is counted from y, so only words that say y are its own."""
    laid = [s for s in steps if (s.get("change") or {}).get("action") == "layup" or str((s.get("change") or {}).get("key")).startswith("ply_")]
    way = proposals.angle_reference(sentence, form.get("test") == setup_tools.plate_test())
    if way not in ("x", "y") or way == "x" and not any("counted from x" in str(s.get("line")) for s in laid):
        return []
    return [m.group() for m in _DATUM.finditer(sentence)]


def not_used(sentence: str, steps: list[dict[str, Any]], unread: Iterable[str], after: dict[str, Any], every: bool, held: Iterable[str],
             cases: int = 0) -> list[str]:
    """What the sentence says that the run of the setup `after` does not take. `held` is what the run takes of the setup, as the card says it."""
    form, held = _form(after), list(held)
    tools = list(dict.fromkeys(str(s.get("tool")) for s in steps))
    words = tool_list.step_words("planner", planner.OFFERED, "plate")
    material = _material(form)
    labels = setup_tools.unit_labels(form)
    lines = [setup_tools.support_line(entry, labels) for entry in setup_tools.lists_of(after).get("supports") or []]
    turned = any("counted from x" in str(s.get("line")) for s in steps)
    listed = run_lists.not_used(sentence, [*(_as_written(s, form) for s in steps), _setup_step(form, lines, cases)],
                                runs=(*RUNS, "setup", *(t for t in planner.OFFERED if t != "answer")), unread=[*unread, *_axis_words(sentence, steps, form)], sent=held,
                                lengths_mm=_own_lengths(form), run_words=[words[t][0] for t in tools if t in words and t in ("run", "hold", "move", "force", "pressure")],
                                names=[*_means(sentence, steps, form, lines, cases), *held, *([material.name, form["library"]] if material is not None else [])],
                                asks=ASKS, phrases=PHRASES, same=_held_as(form, turned))
    return [run_lists.with_its_name(words, sentence) for words in listed]


def held_by(content: dict[str, Any], after: dict[str, Any], steps: list[dict[str, Any]], every: bool) -> list[str]:
    """What the run takes of the setup that no step of the plan says, one line for each kind of thing: only rows the run is sent."""
    form, values = _form(after), planner.run_values(after, every)
    said = _set_by(steps)
    left_out = {row.key for row in run_rows.not_used(form, values)}
    taken = {key for key in form if key not in said and key not in left_out and key not in run_rows.SAYS_ONLY and key not in _NOT_LISTED and not key.startswith("name_")}
    plate = form.get("test") == setup_tools.plate_test()
    own_test = "test" in form and "test" not in said and form["test"] == _form(content).get("test")  # not one the run puts in its place
    out: list[str] = []
    sizes = [f"{words} {_with_unit(key, form)}" for key, words in SIZES.items() if key in taken and not (key == "overhang" and _is_default(key, form))]
    kind = "The plate" if plate else f"The {form['test']} coupon" if own_test else "The coupon"
    if sizes:
        out.append(f"{kind}: {', '.join(sizes)}")
    elif not plate and own_test:
        out.append(f"Test: {form['test']}")
    plies = set(setup_tools._ply_keys()) | {"symmetric"}
    if _angles(form) and not plies <= said and plies & taken:
        out.append(f"Layup, bottom ply first: {setup_tools.layup_words(_angles(form), _mirrored(form))}")
    if "ply_thickness" in taken:
        out.append(f"Ply thickness {_with_unit('ply_thickness', form)}")
    material = _material(form)
    if material is not None and "library" in taken:
        out.append(f"Ply material {material.name}")
    own = [key for key in ("own_E", "own_nu", *CONSTANTS) if key in taken]
    if own:
        out.append(f"Your own ply material: {', '.join(f'{key[4:]} {_with_unit(key, form)}' for key in own)}")
    if not plate and form.get("value") and "value" in taken:
        out.append(f"Load: the top grip moved {_with_unit('value', form)}" if form.get("control") == "displacement" and form.get("test") != planner.BENDING_TEST
                   else f"Load: {_with_unit('value', form)}{', a displacement' if form.get('control') == 'displacement' else ', a force' if form.get('control') else ''}")
    elif "control" in taken:
        out.append(f"Loading type {form['control']}")
    lists, before, labels = setup_tools.lists_of(after), setup_tools.lists_of(content), setup_tools.unit_labels(form)
    lines = [str(s.get("line")) for s in steps]
    for name, words in (("supports", setup_tools.support_line), ("loads", setup_tools.load_line)):
        kept = [words(entry, labels) for entry in lists.get(name) or [] if entry in (before.get(name) or [])]
        out += [line for line in kept if not any(told.startswith(line) for told in lines)]
    done = {*SIZES, *plies, "ply_thickness", "library", "own_E", "own_nu", *CONSTANTS, "control", "value"}
    for key in form:  # any other row the run is sent, by its own label, so that none is silent
        if key in taken and key not in done and not _is_default(key, form):
            f = setup_tools._field(key) or {}
            label = _LABEL_UNIT.sub("", (f.get("labels") or {}).get(setup_tools.units_of(form), f.get("label", key)))
            out.append(f"{label}: {_with_unit(key, form)}")
    return out


def _is_default(key: str, form: dict[str, str]) -> bool:
    """Whether a row holds what the blank form holds, a standard setting."""
    f = setup_tools._field(key) or {}
    default = (f.get("defaults") or {}).get(setup_tools.units_of(form), f.get("default"))
    return default is not None and run_rows.same(form[key], default)


def _all_strengths(form: dict[str, str]) -> bool:
    """False for an own ply given without all five strengths: the run then judges no failure."""
    return bool(form.get("library")) or not any(key in form for key in CONSTANTS) or all(key in form for key in CONSTANTS[4:])


def _open(after: dict[str, Any], every: bool, steps: Iterable[dict[str, Any]] = ()) -> list[str]:
    """What the software puts in for a row left blank that can change what the answer says, so it always shows."""
    form = _form(after)
    out = []
    if form.get("test") != setup_tools.plate_test() and not every and "value" not in form:
        out.append(f"No load is given: the {'loading nose' if form.get('test') == planner.BENDING_TEST else 'top grip'} is moved the small amount the software chooses")
    if not _all_strengths(form) and not any("no failure load is given" in str(s.get("line")) for s in steps):  # a step that blanks them says so
        out.append("Not all five strengths of your own ply are given, so no failure is judged")
    return out


def _folded(after: dict[str, Any], every: bool) -> list[dict[str, str]]:
    form = _form(after)
    out = []
    if material := _material(form):
        what = "stiffness and strengths" if "ply_thickness" in form else "stiffness, ply thickness and strengths"
        out.append({"how": "library", "says": f"The {what} of {material.name}, the library's"})
    if every:
        return out
    blank = [words for key, words in list(SIZES.items())[:3] if key not in form]
    if form.get("test") in (None, setup_tools.DOGBONE_TEST) and form.get("standard", "").lower() != "none" and blank:
        out.append({"how": "standard", "says": f"The {' and the '.join(blank)}, from ASTM D3039 where its table has the layup; else the check asks for it"})
    if "element_size" not in form or _is_default("element_size", form):
        out.append({"how": "standard", "says": "The element size the software sets"})
    if not ("G13" in form and "G23" in form) and (material is not None or "own_G12" in form):
        out.append({"how": "standard", "says": "G13 and G23 estimated by the software, as the library gives none" if material is not None else "G13 and G23 taken as your G12"})
    if form.get("criteria", "all") == "all" and _all_strengths(form):
        out.append({"how": "standard", "says": "Every failure criterion the material's strengths allow"})
    return out


def lists(sentence: str, steps: list[dict[str, Any]], unread: Iterable[str], content: dict[str, Any], every: bool,
          cases: int = 0) -> tuple[list[dict[str, str]], list[str]]:
    """Both lists of a plan on a coupon or a plate: what its run also uses, and what its sentence says that the run does not use."""
    after, instead = _as_run(_after(content, steps), every)
    held = held_by(content, after, steps, every)
    unused = not_used(sentence, steps, unread, after, every, held, cases)
    if not any(s.get("tool") == "run" for s in steps):  # a plan that runs nothing sends nothing
        return [], unused
    also = [{"how": "stand-in", "says": says} for says in [*instead, *_open(after, every, steps)]]
    for step in steps:
        region = (step.get("change") or {}).get("region")
        also += [{"how": "place", "says": says} for says in run_lists.pointed_at(sentence, step.get("quote"), _PLACES, str(region or ""))]
    return [*also, *({"how": "kept", "says": f"{says}{HELD}"} for says in held), *_folded(after, every)], unused
