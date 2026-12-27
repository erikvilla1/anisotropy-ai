"""The two lists of what a part's run really uses (`run_lists`, ADR-0251), made for a part's plan from the plan and the setup it starts from."""

from __future__ import annotations

import math
import re
from decimal import Decimal
from typing import Any, Iterable

from . import account, library_lines, part_planner, run_lists, tool_list
from .part_planner import Offer

# What each step does in the words engineers use for it, where the step's own line writes another: a line says "a move of 4 mm", an
# engineer "stroke control". Only words the step really takes belong here. A word that asks for more than the step does (cyclic, wet,
# buckling on a plain solve) never does: it is what the card has to show.
MEANS: dict[str, str] = {
    "material": "tape ply lamina laminate properties constants modulus moduli stiffness longitudinal transverse poisson ratio strengths fibre matrix "
                "tension compression in-plane shear density",
    "layup": "lay laid layup laminate stack ply plies walls all over allowables",
    "hold": "hold held fixed clamped encastre pinned support supported bolted solidly root",
    "move": "stroke displacement control controlled grip gripped pull pulled move moved load",
    "force": "load loaded pull pulled push pushed tension compression compress fitting actuator",
    "point_force": "load loaded weight actuator pull push",
    "moment": "moment couple bending bend bends plane load",
    "pressure": "pressure load suction pushes",
    "acceleration": "gravity shock inertia load mass gauge sensor box weight bonded glued bolted fastened attached",
    "bond_walls": "bond bonded glue glued adhesive bondline",
    "solve": "solve run static check strength stress displacement deflection reactions",
    "study": "solve run mesh convergence study trust",
    "cases": "solve run compare cases sweep",
    "buckling": "solve run buckle buckles buckling load running nx ny factor compress",
    "progressive": "pull carry carries follow damage failure fails separation rupture peak ultimate load fracture energy energies gft gfc gmt gmc",
    "design": "design layup sizing lightest",
    "repair": "repair patch",
    "damage": "damage damaged carry carries load still left undamaged patch repair repaired dropped hit struck knocked impact tool move moved suggested",
}


LOADS = {"edge force": "force", "point force": "point_force", "edge moment": "moment", "pressure": "pressure", "acceleration": "acceleration"}


def kind_of(step: dict[str, Any]) -> str:
    """The tool a kept step was planned with: a run that stands in the solve's place is kept as a solve that says which."""
    if step.get("tool") == "solve" and (step.get("mesh_study") or step.get("sweep")):
        return "study" if step.get("mesh_study") else "cases"
    return str(step.get("analysis") or step.get("tool"))


def words_for(sentence: str, steps: Iterable[dict[str, Any]], offer: Offer) -> list[str]:
    """The words the page itself writes for this plan: what its steps do (`MEANS`), the names of the walls they touch, the names the
    sentence writes of the part, how the part is held, and the sides and shapes a line writes in its own way."""
    steps = list(steps)
    tools = {kind_of(s) for s in steps}
    # a sentence that follows a run speaks of the loads and supports that run had ("near the pulled end")
    tools |= {LOADS[load["is"]] for load in offer.setup.get("loads") or [] if isinstance(load, dict) and load.get("is") in LOADS}
    touched = {w for s in steps for w in [*(s.get("regions") or []), *re.findall(r"\bW\d+\b", s.get("line") or "")]}
    for first, last in (m for s in steps for m in re.findall(r"\bW(\d+) to W(\d+)\b", s.get("line") or "")):
        touched |= {f"W{n}" for n in range(int(first), int(last) + 1)}
    named = [name for name, walls in offer.names if touched & set(walls)]
    held = [str(s.get("holds") or "") for s in offer.setup.get("supports") or [] if isinstance(s, dict)]
    return [*(MEANS[t] for t in tools if t in MEANS), *named, *(n["words"] for n in part_planner.names_in(sentence, offer)), *held, "part panel top bottom inside outside back front left right doubler curve"]


def not_used(sentence: str, steps: list[dict[str, Any]], unread: Iterable[str], offer: Offer) -> list[str]:
    """What the sentence says that the part's run does not take."""
    if any(s.get("tool") == "coupon" for s in steps):  # the step only opens the coupon page, whose own plan lists what it leaves out
        return []
    runs = [kind for s in steps if (kind := kind_of(s)) in part_planner.RUNS]
    words = tool_list.step_words("part_planner", part_planner.RUNS, "part")
    held = [entry["says"] for entry in also_uses(sentence, steps, [], offer) if entry["how"] != "standard"]  # a setting nobody chose holds no number
    return run_lists.not_used(sentence, steps, runs=part_planner.RUNS, unread=unread, lengths_mm=account.part_lengths(offer.part_map),
                              run_words=[words[t][0] for t in dict.fromkeys(runs)], names=words_for(sentence, steps, offer), holds=held)


# ===================================================================================================== what the run also uses

KEPT = ", kept from before"
STATED_THICKNESS_MM = Decimal(1)  # a length up to this left out of the run may be a ply's thickness: the library's then stands in for it
SHOWN_LOADS = {"edge force": ("force_N", "N"), "point force": ("force_N", "N"), "edge moment": ("moment_N_mm", "N·mm"),
               "acceleration": ("acceleration_m_s2", "m/s²")}
LARGER = {"N": ("kN", 1000.0), "N·mm": ("N·m", 1000.0)}
HELD_WORDS = {"clamped": "clamped", "pinned": "pinned", "simply supported": "simply supported",
              part_planner.SIMPLY_FREE: "simply supported and free in plane"}
# what else a setup may hold that a plan's steps never set, each in the words it is kept under; one of these the page adds later shows by its key
OTHER_KEPT = {"refine": "a finer mesh at the places set", "elements": "the element type set", "modes": "the number of modes set",
              "cases": "the load cases, each load times its factor", "fracture_energies": "the plies' fracture energies",
              "law": "the law the plies soften by"}
QUIET = ("schema", "regions", "supports", "loads", "probes", "materials", "pieces", "connections", "criterion", "f12_star", "patterns", "paths",
         "analysis", *OTHER_KEPT)


def _shown(value: float, unit: str) -> str:
    size = abs(float(value))
    if unit in LARGER and size >= LARGER[unit][1]:
        unit, size = LARGER[unit][0], size / LARGER[unit][1]
    return f"{size:.6g} {unit}"


def _numbers(value: Any) -> list[float]:
    return [float(v) for v in value] if isinstance(value, (list, tuple)) and all(part_planner._finite(v) is not None for v in value) else []


def _at(point: Any) -> str:
    return f"({', '.join(f'{v:.6g}' for v in _numbers(point))}) mm"


def _place(on: Any, setup: dict[str, Any], offer: Offer) -> tuple[str, part_planner.EdgeGroup | None]:
    """Where a support or a load is, in the words the page gives the places on offer, and the place when it is one of them."""
    on = [p for p in on or [] if isinstance(p, dict)]
    pieces = {p.get("id"): p for p in setup.get("pieces") or [] if isinstance(p, dict)}
    keys = part_planner._keys(on, pieces)
    seams = {offer.canonical.get(key, key) for key in keys}
    for group in offer.groups.values():
        if {offer.canonical.get(e.key, e.key) for e in group.edges} == seams:
            return group.words, group
    def part(ident: str) -> str:
        """A part of an edge or a hole, or of a wall's area (ADR-0187), by what it is cut from."""
        piece = pieces.get(ident) or {}
        cut = f"hole {piece['hole']}" if piece.get("hole") else f"edge {piece['edge']}" if piece.get("edge") else "the area"
        return f"a part of {cut} of {piece.get('wall')}"

    said = [part(ident) if wall == "piece" else f"{'hole' if str(ident).startswith('H') else 'edge'} {ident} of {wall}" for wall, ident in sorted(keys, key=str)]
    if len(said) > 4:
        walls = list(dict.fromkeys(wall for wall, _ in sorted(keys, key=str) if wall != "piece"))
        return f"{len(said)} edges of {part_planner._listed(walls)}", None
    return part_planner._listed(said), None


def _load_words(load: dict[str, Any], setup: dict[str, Any], offer: Offer, sweep: Any) -> str:
    """A load kept, in one line: its size, its way and its place. A size the cases replace is not said to be kept."""
    kind = str(load.get("is"))
    swept = isinstance(sweep, dict) and sweep.get("what") == "load" and sweep.get("load") == load.get("id")
    if kind == "pressure":
        walls = part_planner._listed([w if isinstance(w, str) else _place([w], setup, offer)[0] for w in load.get("on") or []])
        side = {"side_a": "side A of ", "side_b": "side B of "}.get(str(load.get("pushes_on")), "")
        value = part_planner._finite(load.get("pressure_kPa")) or 0.0
        how = " (a half sine, this at its middle)" if load.get("distribution") == "sine" else " (varying over the walls)" if load.get("varies") else ""
        way = ", along a set direction" if load.get("acts") else ""
        size = "A pressure" if swept else f"A pressure of {'-' if value < 0 else ''}{_shown(value, 'kPa')}"
        return f"{size} on {side}{walls}{way}{how}" + (", its place kept from before and its size each case's" if swept else KEPT)
    if kind not in SHOWN_LOADS:
        return f"A load, {kind}{KEPT}"
    key, unit = SHOWN_LOADS[kind]
    vector = _numbers(load.get(key)) or [0.0, 0.0, 0.0]
    axis = part_planner._axis_of(tuple(vector))
    size = _shown(math.hypot(*vector), unit)
    way = f"along {axis}" if axis else f"along ({', '.join(f'{v:.6g}' for v in vector)})"
    if kind == "acceleration":
        return f"An acceleration of {size} {way} on the own mass of {part_planner._listed([str(w) for w in load.get('on') or []])}{KEPT}"
    if kind == "point force":
        words, place = "force", f"at {_at(load.get('at_mm'))} on {load.get('wall')}"
    else:
        place, group = _place(load.get("on"), setup, offer)
        place, words = f"on {place}", "moment" if kind == "edge moment" else "force"
        if words == "moment":
            way = way.replace("along", "about", 1)
        elif group is not None and group.end is not None and axis and part_planner.AXES[group.end[0]] == axis[1]:
            words = "pull" if (group.end[1] == "high") == (axis[0] == "+") else "push"
            way = f"({axis})"
    if swept:
        return f"A {words} {way} {place}, its place kept from before and its size each case's"
    return f"A {size} {words} {way} {place}{KEPT}"


def _support_words(support: dict[str, Any], setup: dict[str, Any], offer: Offer) -> str:
    place, _ = _place(support.get("on"), setup, offer)
    moves = _numbers(support.get("moves_mm"))
    if any(moves):
        axis = part_planner._axis_of(tuple(moves))
        way = f"along {axis}" if axis else f"along ({', '.join(f'{v:.6g}' for v in moves)})"
        return f"A move of {_shown(math.hypot(*moves), 'mm')} {way} on {place}{KEPT}"
    holds = str(support.get("holds"))
    if holds == "held":
        said = f"Held {part_planner._freedom_words([str(f) for f in support.get('freedoms') or []])} alone"
    elif holds == "symmetry":
        said = f"A symmetry plane across {support.get('normal')}"
    else:
        said = HELD_WORDS.get(holds, holds).capitalize()
    return f"{said} on {place}{KEPT}"


def _stack(angles: list[Any]) -> str:
    """A layup in brackets as an engineer writes it: "[0/90]2s"."""
    half = angles[:len(angles) // 2]
    mirrored = len(angles) > 1 and len(angles) % 2 == 0 and half == angles[len(angles) // 2:][::-1]
    listed = half if mirrored else angles
    for size in range(1, len(listed) + 1):
        if len(listed) % size == 0 and listed[:size] * (len(listed) // size) == listed:
            times = len(listed) // size
            return f"[{'/'.join(f'{float(a):g}' for a in listed[:size])}]{times if times > 1 else ''}{'s' if mirrored else ''}"
    return "[]"


def _named(material: Any, setup: dict[str, Any], offer: Offer) -> str:
    own = next((m.get("name") for m in setup.get("materials") or [] if isinstance(m, dict) and m.get("id") == material), None)
    return str(own or (offer.materials.get(str(material)) or {}).get("name") or material)


def _layup_words(region: dict[str, Any], setup: dict[str, Any], offer: Offer, sweep: Any) -> str:
    plies = [p for p in region.get("plies") or [] if isinstance(p, dict)]
    names = list(dict.fromkeys(_named(p.get("core") or p.get("material"), setup, offer) for p in plies))
    sizes = {part_planner._finite(p.get("thickness_mm")) or 0.0 for p in plies}
    if isinstance(sweep, dict) and sweep.get("what") == "total_thickness" and set(region.get("walls") or []) & set(sweep.get("walls") or []):
        thick = "its thickness each case's"
    elif len(sizes) == 1:
        thick = f"{sizes.pop():.6g} mm a ply"
    else:
        thick = f"{sum(part_planner._finite(p.get('thickness_mm')) or 0.0 for p in plies):.6g} mm in all"
    stack = _stack([p.get("angle_degrees") or 0 for p in plies]) if len(names) == 1 else f"{len(plies)} layers"
    sets = sorted({str(p["dataset"]) for p in plies if p.get("dataset")})
    zero = _numbers(region.get("zero_degrees"))
    return (f"{part_planner._listed(names)} {stack}, {thick}" + (f", with the values of {part_planner._listed(sets)}" if sets else "")
            + (f", 0 degrees along {part_planner._direction_words(tuple(zero)).removeprefix('+')}" if len(zero) == 3 else ""))


def _damage_words(step: dict[str, Any], sentence: str, offer: Offer) -> list[str]:
    """What a damage step takes from the damaged part run before (`offer.damaged`) that the sentence does not write."""
    held, sent = offer.damaged, step.get("damage")
    if not held or not isinstance(sent, dict):
        return []
    said = run_lists._plain(sentence)
    written = run_lists.values_of(sentence)

    def stated(size: Any) -> bool:
        return any(v.same(run_lists.Value(Decimal(str(size)), None)) or v.written is not None and v.written == Decimal(str(size)) for v in written)

    before, now, out = held["damage"], sent.get("damage") or {}, []
    if now.get("diameter_mm") == before.get("diameter_mm") and not stated(now.get("diameter_mm")):
        out.append(f"{now['diameter_mm']:.6g} mm across")
    if now.get("depth") == before.get("depth"):
        depth = now.get("depth")
        if depth == "through":
            out += [] if re.search(r"\bthrough\b", said) else ["right through the wall"]
        elif isinstance(depth, dict) and depth.get("plies") is not None and not stated(depth["plies"]):
            out.append(f"{depth['plies']} plies deep")
    if now.get("at_mm") == before.get("at_mm") and not re.search(r"\b(?:middle|cent(?:re|er)(?:ed|d)?|midway|mid)\b", said) and not all(stated(abs(v)) for v in now.get("at_mm") or []):
        out.append(f"centred at {_at(now.get('at_mm'))}")
    lines = [f"The damage in {now.get('wall')}: {', '.join(out)}{KEPT}"] if out else []
    patch, old, kept = sent.get("patch") or {}, held.get("patch") or {}, []
    for key, words in (("steps", "{} steps"), ("plies_per_step", "{} plies a step"), ("step_length_mm", "steps {} mm long"),
                       ("across_mm", "{} mm across at its widest cut")):
        if key in patch and patch[key] == old.get(key) and not stated(patch[key]):
            kept.append(words.format(f"{float(patch[key]):.6g}"))
    adhesive = patch.get("adhesive")
    name = adhesive.get("name") if isinstance(adhesive, dict) else adhesive
    if adhesive is not None and adhesive == old.get("adhesive") and not (name and str(name).lower() in sentence.lower()):
        kept.append(f"its adhesive{f', {name}' if name else ''}")
    if patch.get("cover") is not None and patch["cover"] == old.get("cover"):
        kept.append("its cover plies")
    if patch.get("cut_from") is not None and patch["cut_from"] == old.get("cut_from") and "side" not in said:
        kept.append(f"cut from side {str(patch['cut_from'])[-1].upper()}")
    return lines + ([f"The patch: {', '.join(kept)}{KEPT}"] if kept else [])


PLACES = ("wall", "walls", "edge", "edges", "end", "ends", "side", "sides", "face", "faces", "hole", "holes", "corner", "rim", "point", "spot", "place", "area", "surface")


def _pointed(sentence: str, steps: list[dict[str, Any]], after: dict[str, Any], offer: Offer) -> list[str]:
    """Where each step took "this edge" or "this wall" to be: the page does not send what is picked."""
    # a wall's own name and role ("this skin"); a name of every wall is the part itself
    called = [name for name, walls in offer.names if walls and len(set(walls)) < len(offer.walls)] + [w.role for w in offer.walls.values() if w.role]
    named = {words[-1] for name in called if (words := re.findall(r"[a-z]+", name.lower()))} - {"part", "panel"}
    out: list[str] = []
    for step in steps:
        on = (step.get("change") or {}).get("on") or []
        if on and all(isinstance(p, dict) for p in on):
            place = _place(on, after, offer)[0]
        elif (at := (step.get("change") or {}).get("at_mm")) is not None:
            place = _at(at)
        else:
            place = part_planner._id_words(list(step.get("regions") or [])) if step.get("regions") else ""
        out += run_lists.pointed_at(sentence, step.get("quote"), {*PLACES, *named}, place)
    return out


def _set_values(key: str, setup: dict[str, Any]) -> str:
    """What a setting kept holds, in numbers: the sizes of a finer mesh, a count of modes, each case's factors, the fracture energies."""
    held = setup.get(key)
    rows = [row for row in held if isinstance(row, dict)] if isinstance(held, list) else []
    if key == "refine":
        said = [f"{row.get('size_mm')} mm at {row.get('piece') or ' '.join(str(row[k]) for k in ('wall', 'edge', 'hole') if row.get(k))}" for row in rows]
    elif key == "cases":
        loads = {p.get("id"): " and ".join(map(str, p.get("loads") or [])) for p in setup.get("patterns") or [] if isinstance(p, dict)}
        said = [f"{row.get('name') or row.get('id')} = " + " + ".join(f"{part['factor']:g} x {loads.get(part.get('pattern'), part.get('pattern'))}"
                                                                  for part in row.get("sum") or [] if isinstance(part, dict)) for row in rows]
    elif key == "fracture_energies":
        said = [f"{row.get('material')} " + ", ".join(f"{name.removesuffix('_kj_m2').replace('_', ' ')} {value:g} kJ/m²" for name, value in row.items()
                                                      if name.endswith("_kj_m2") and isinstance(value, (int, float))) for row in rows]
    else:
        said = [str(held)] if isinstance(held, (int, float, str)) and not isinstance(held, bool) else []
    return f": {'; '.join(said)}" if said else ""


def _unsaid(material: dict[str, Any], sentence: str) -> str:
    """The values of a library material the sentence completed that the sentence does not write."""
    written = run_lists.values_of(sentence)
    si = {key.removesuffix("_MPa"): value * 1e6 for key, value in {**material, **(material.get("strengths_MPa") or {})}.items()
          if isinstance(value, (int, float)) and (key.endswith("_MPa") or key in library_lines.STRENGTHS)}
    si |= {"nu12": material["nu12"]} if isinstance(material.get("nu12"), (int, float)) else {}
    return library_lines.constants_line({key: value for key, value in si.items() if not any(
        v.is_one(run_lists.Value(Decimal(str(value)), "Pa"), account._SAME) or key == "nu12" and v.size == Decimal(str(value)) for v in written)})


# The element size the solve takes when the request gives none, as `part_solve.default_element_size` works it (its two constants are held to
# that module's by a test). A pull to failure takes one from the plies' fracture energies, never above the size at the narrowest wall.
TARGET_ELEMENTS, ACROSS_NARROWEST, ROUND_A_HOLE = 2000, 4, 64


def element_size_mm(part_map: dict[str, Any]) -> float | None:
    """The solve's own element size for this part, mm, before a ceiling on the count makes it larger; None where the map lacks a wall's size."""
    walls = [w for w in part_map.get("walls") or [] if isinstance(w, dict)]
    areas = [part_planner._finite(w.get("area_mm2")) for w in walls]
    spans = [part_planner._finite(w["size_mm"][1]) if isinstance(w.get("size_mm"), list) and len(w["size_mm"]) > 1 else None for w in walls]
    if not walls or any(v is None or v <= 0 for v in (*areas, *spans)):
        return None
    size = min(math.sqrt(sum(areas) / TARGET_ELEMENTS), min(spans) / ACROSS_NARROWEST)  # type: ignore[arg-type,type-var,operator]
    exponent = math.floor(math.log10(size)) - 1
    return float(f"{math.floor(size / 10**exponent)}e{exponent}")


def _mesh_words(part_map: dict[str, Any], *, pulled: bool, finer: bool = False) -> str:
    """The mesh the software sets, with its numbers: what is settled only as the run starts is said to be."""
    size, holes = element_size_mm(part_map), any(w.get("holes") for w in part_map.get("walls") or [] if isinstance(w, dict))
    if size is None:
        return "The element size the software sets as the run starts; the result gives it"
    if pulled:
        spans = min(float(w["size_mm"][1]) for w in part_map["walls"]) / ACROSS_NARROWEST
        return f"An element size of at most {spans:.3g} mm, which the software sets from the plies' fracture energies as the run starts; the result gives it"
    away = " away from those places" if finer else ""
    rings = f", at least {ROUND_A_HOLE} elements round each hole" if holes else ""
    return f"An element size of about {size:g} mm{away}, which the software sets{rings}; larger if the part would take too many elements, and the result gives it"


def also_uses(sentence: str, steps: list[dict[str, Any]], unused: Iterable[str], offer: Offer) -> list[dict[str, str]]:
    """What the part's run takes that the sentence did not say, each with how it got there (`run_lists.HOW`). It is read from the setup
    the plan's changes leave, which is the setup its approval makes and the run is sent: whatever is in it that no step made was there
    before. A plan that runs nothing sends nothing, so it has no such list. `unused` is the other list (`not_used`)."""
    run = next((s for s in steps if s.get("tool") in part_planner.RUNS), None)
    if run is None:
        return []
    kind = kind_of(run)
    after = part_planner.change_part_setup(offer.setup, part_planner.changes_of(steps))[0]
    effects = [(s.get("change") or {}).get("effect") or {} for s in steps]
    made = {ident for effect in effects for ident in effect.get("made") or []}
    sweep = run.get("sweep")

    def held(key: str) -> list[dict[str, Any]]:
        return [entry for entry in after.get(key) or [] if isinstance(entry, dict) and entry.get("id") not in made]

    kept = [_load_words(load, after, offer, sweep) for load in held("loads")]
    moved = [s for s in held("supports") if any(_numbers(s.get("moves_mm")))]
    kept += [_support_words(s, after, offer) for s in (*moved, *(s for s in held("supports") if s not in moved))]
    layups: dict[str, list[str]] = {}
    designed = set(run.get("regions") or []) if kind == "design" else set()
    for region in held("regions"):
        walls = [w for w in region.get("walls") or [] if w not in designed]
        if walls:
            layups.setdefault(_layup_words(region, after, offer, sweep), []).extend(walls)
    kept += [f"The layup of {part_planner._id_words(walls)}: {words}{KEPT}" for words, walls in layups.items()]
    # the material a design takes from the layup is said to be kept only where a layup stood there before: one this plan lays up was stated
    if "the layup's material now" in str(run.get("line")) and any(designed & set(region.get("walls") or []) for region in held("regions")):
        kept.append(f"The ply material {_named((run.get('design') or {}).get('material'), after, offer)}, of the layup there before")
    for bond in held("connections"):
        glue = bond.get("adhesive") if isinstance(bond.get("adhesive"), dict) else None
        walls = [str(w) for w in bond.get("walls") or []]
        through = "" if glue is None else (f" through {glue.get('name') or 'an adhesive'} {glue.get('thickness_mm')} mm thick, "
                                           f"shear modulus {glue.get('shear_modulus_mpa')} MPa")
        kept.append(f"{part_planner._listed(walls)} bonded face to face{through}{KEPT}")
    kept += [f"Results read at {_at(p.get('at_mm'))} on {p.get('wall')}{KEPT}" for p in held("probes")]
    chosen = any((s.get("change") or {}).get("action") == "criterion" for s in steps)
    judged = kind not in ("progressive", "damage")  # these two follow the plies by laws of their own, which their lines say
    if judged and after.get("criterion") and not chosen:
        words = str(after["criterion"]).replace("-", "_")
        term = f" with f12* = {after['f12_star']}" if after.get("f12_star") is not None else ""
        kept.append(f"The {part_planner.CRITERION_WORDS.get(words, words)} criterion{term}{KEPT}")
    if kind == "solve" and after.get("analysis") not in (None, "static"):
        kept.append(f"The analysis set, {after['analysis']}{KEPT}")
    others = [(key, OTHER_KEPT.get(key)) for key in after if after[key] and (key in OTHER_KEPT or key not in QUIET)]
    kept += [f"{said[0].upper()}{said[1:]}{_set_values(key, after)}{KEPT}" for key, said in ((key, words or f"the setting {key.replace('_', ' ')}") for key, words in others)]
    kept += _damage_words(run, sentence, offer)
    out = [{"how": "kept", "says": says} for says in dict.fromkeys(kept)]
    out += [{"how": "place", "says": says} for says in dict.fromkeys(_pointed(sentence, steps, after, offer))]

    # the library's own values, and a standard setting where none was named
    plies = [p for region in after.get("regions") or [] if isinstance(region, dict) for p in region.get("plies") or [] if isinstance(p, dict)]
    own = {m.get("id"): m for m in after.get("materials") or [] if isinstance(m, dict)}
    materials = list(dict.fromkeys([str(p.get("material")) for p in plies if p.get("material") in offer.materials and p.get("material") not in own]
                                   + [m for m in [(run.get("design") or {}).get("material")] if m in offer.materials]))
    left_out = any(v.of == "mm" and 0 < v.size <= STATED_THICKNESS_MM for words in unused for v in run_lists.values_of(words))
    for step in steps:
        if "(the library's ply)" in str(step.get("line")):
            source = step.get("design") or step.get("change") or {}
            thickness = source.get("ply_thickness_mm", source.get("thickness_mm"))
            material, new = source.get("material"), ((step.get("change") or {}).get("effect") or {}).get("made") or []
            if material == part_planner.STATED or (step.get("change") or {}).get("completed"):  # as the region it made holds it
                material = next((r["plies"][0]["material"] for r in after.get("regions") or [] if r.get("id") in new and r.get("plies")), material)
            says = f"A ply thickness of {float(thickness):.6g} mm for {_named(material, after, offer)}, the library's"
            out.append({"how": "stand-in", "says": f"{says}: the plan took none from your message"} if left_out else {"how": "library", "says": says})
    weighs = any(load.get("is") == "acceleration" for load in after.get("loads") or [] if isinstance(load, dict))
    for m in materials:
        sets = {p.get("dataset") for p in plies if p.get("material") == m} or {None}  # a design's own material is laid in no ply yet
        out += [{"how": "library", "says": library_lines.library_line(_named(m, after, offer), m, named, shear_rule=True, density=weighs)}
                for named in sorted(sets, key=str)]
    for ident in dict.fromkeys(p.get("material") for p in plies if p.get("material") in own):
        if str(own[ident].get("source") or "").startswith("the library's"):  # a library material the sentence completed (`completed`)
            out.append({"how": "library", "says": f"The other values of {own[ident].get('name')}, the library's: {_unsaid(own[ident], sentence)}"})
        g12, e2 = (part_planner._finite(own[ident].get(key)) for key in ("G12_MPa", "E2_MPa"))
        rules = [f"{rule}{'' if value is None else f' = {library_lines.figure(value / 1000)} GPa'}"
                 for key, rule, value in (("G13_MPa", "G13 = G12", g12), ("G23_MPa", "G23 = E2 / 3", None if e2 is None else e2 / 3))
                 if own[ident].get(key) is None]
        if rules:
            out.append({"how": "standard", "says": f"{' and '.join(rules)} for {own[ident].get('name')}, as neither is stated" if len(rules) == 2
                        else f"{rules[0]} for {own[ident].get('name')}, as it is not stated"})
    if judged and not after.get("criterion"):
        out.append({"how": "standard", "says": f"The {part_planner.CRITERION_WORDS['max_stress']} criterion, as none was named"})
    out.append({"how": "standard", "says": _mesh_words(offer.part_map, pulled=kind == "progressive" and bool(moved), finer=bool(after.get("refine")))})
    unique = {entry["says"]: entry for entry in out}
    return sorted(unique.values(), key=lambda entry: run_lists.HOW.index(entry["how"]))
