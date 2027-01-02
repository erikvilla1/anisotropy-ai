"""What a part's plan card says of its run (`run_card`, ADR-0251 amendment 4).

A part's run is sent its setup as the plan leaves it (`part_planner.change_part_setup`), with what the run's own step adds: an analysis, the
cases of a sweep, a design, a repair or a damage. The card is read from that, entry by entry. Each entry has words here; a key that has none is
printed by its own name (`_leaves`), so a key added to the setup later is said badly rather than left out. Every load and support stands open, old
and new: a load left on from before is the unsafe case."""

from __future__ import annotations

import math
from typing import Any, Iterable, Iterator

from anisotropy_engine.library import find_dataset, library_material

from . import part_planner as pp
from .run_card import Said, card_of, number

RUNS = ("solve", "design", "repair", "damage")
_ANALYSIS, _LOADS, _COMBINED, _SUPPORTS, _JUDGED, _LAYUPS, _BONDS, _READ, _MESH, _ENERGIES = (
    "Analysis", "Loads", "Load cases", "Supports", "Strength check", "Layup", "Bonded walls", "Places to read", "Mesh", "Fracture energies")
_PLY = "Ply material"
ORDER = (_ANALYSIS, "Cases", "Design", "Repair", "Damage", "Patch", _LOADS, _COMBINED, _SUPPORTS, _JUDGED, _PLY, _ENERGIES, _LAYUPS, _BONDS, _READ, _MESH)
STRENGTHS = ("F1t", "F1c", "F2t", "F2c", "F6")
UNITS = {"_mm": "mm", "_mpa": "MPa", "_MPa": "MPa", "_kPa": "kPa", "_N_mm": "N·mm", "_N": "N", "_m_s2": "m/s²", "_kj_m2": "kJ/m²", "_kg_m3": "kg/m³", "_degrees": "°"}
MODES = {"frequencies": 6, "buckling": 4}  # what the solve finds where the setup gives no number (`part_setup.DEFAULT_MODES`)
_SIDES = {"side_a": "side A", "side_b": "side B"}


def _leaves(value: Any, name: str = "") -> Iterator[str]:
    """Each number and word of an entry by its own key, for what has no words of its own."""
    if isinstance(value, dict):
        for key, held in value.items():
            yield from _leaves(held, f"{name} {key}".strip())
    elif isinstance(value, list) and any(isinstance(v, (dict, list)) for v in value):
        for n, held in enumerate(value, start=1):
            yield from _leaves(held, f"{name} {n}")
    else:
        unit = next((end for end in UNITS if name.endswith(end)), "")
        said = name.removesuffix(unit).replace("_", " ")
        held = ", ".join(number(v) for v in value) if isinstance(value, list) else "none" if value is None else "yes" if value is True else "no" if value is False else _SIDES.get(str(value), number(value))
        yield f"{said}: {held}{'' if not unit or value is None else '°' if unit == '_degrees' else ' ' + UNITS[unit]}"


def _rest(entry: dict[str, Any], *said: str) -> str:
    """What an entry holds beside the keys already in words."""
    left = [words for key, value in entry.items() if key not in said for words in _leaves(value, key)]
    return "".join(f", {words}" for words in left)


def _along(vector: Any, unit: str = "") -> str:
    """A vector by its size and axis where it lies along one, else by its three parts."""
    parts = [float(v) for v in vector or [0, 0, 0]]
    there = [k for k, v in enumerate(parts) if v]
    if len(there) == 1:
        return f"{number(abs(parts[there[0]]))}{unit} along {'−' if parts[there[0]] < 0 else ''}{'xyz'[there[0]]}"
    return f"({', '.join(number(v) for v in parts)}){unit}"


def _way(vector: Any) -> str:
    """A direction: the axis it lies along, whatever its length, else its three parts."""
    said = _along(vector)
    if " along " in said:
        return said.split(" along ")[1]
    length = math.sqrt(sum(float(v) ** 2 for v in vector or [])) or 1.0
    return f"({', '.join(f'{float(v) / length:.3g}'.replace('-', '−') for v in vector or [])})"


def _at(point: Any) -> str:
    return f"({', '.join(number(v) for v in point or [])}) mm"


def _walls(walls: Iterable[str]) -> str:
    return pp._id_words(list(walls)) or "no wall"


def _place(one: Any, pieces: dict[str, Any]) -> str:
    """An edge, a hole or a piece, as an entry names it."""
    if not isinstance(one, dict):
        return str(one)
    if "piece" in one:
        piece = pieces.get(str(one["piece"])) or {}
        whole = f"{_place({k: piece[k] for k in ('wall', 'edge', 'hole') if k in piece}, {})}" if piece else "a piece the setup does not hold"
        box = piece.get("within_mm")
        return f"{one['piece']} ({whole}{f', within {_at(box[0])} to {_at(box[1])}' if box else ''})"
    return f"hole {one['hole']} of {one.get('wall')}" if "hole" in one else f"edge {one['edge']} of {one.get('wall')}" if "edge" in one else f"{one.get('wall')}"


def _on(places: Any, setup: dict[str, Any], offer: pp.Offer) -> str:
    """The places an entry is on: an end or another group of edges in the plan's own words with the edges named, else each by name."""
    pieces = {str(p.get("id")): p for p in setup.get("pieces") or [] if isinstance(p, dict)}
    named = ", ".join(_place(one, pieces) for one in places or [])
    keys = {offer.canonical.get(key, key) for key in ((str(o.get("wall")), str(o.get("edge"))) for o in places or [] if isinstance(o, dict) and "edge" in o)}
    if len(keys) == len(places or []) and keys:
        group = next((g for g in offer.groups.values() if {offer.canonical.get(e.key, e.key) for e in g.edges} == keys), None)
        if group is not None and group.end is not None:
            return f"{group.words} ({named})"
    return named or "nowhere"


def _support(support: dict[str, Any], setup: dict[str, Any], offer: pp.Offer) -> str:
    holds = {"held": f"held in {', '.join(support.get('freedoms') or [])}", "symmetry": f"symmetry plane across {support.get('normal')}"}.get(str(support.get("holds")), str(support.get("holds")))
    moves = support.get("moves_mm")
    return (f"{_on(support.get('on'), setup, offer)}: {holds}{f', moved {_along(moves, ' mm')}' if moves else ''}"
            f"{_rest(support, 'id', 'on', 'holds', 'freedoms', 'normal', 'moves_mm')}")


def _load(load: dict[str, Any], setup: dict[str, Any], offer: pp.Offer) -> str:
    kind, known = str(load.get("is")), ("id", "is", "on")
    if kind == "edge force":
        return f"force of {_along(load.get('force_N'), ' N')} in total on {_on(load.get('on'), setup, offer)}{_rest(load, *known, 'force_N')}"
    if kind == "edge moment":
        return f"moment of {_along(load.get('moment_N_mm'), ' N·mm')} in total on {_on(load.get('on'), setup, offer)}{_rest(load, *known, 'moment_N_mm')}"
    if kind == "point force":
        return f"force of {_along(load.get('force_N'), ' N')} at {_at(load.get('at_mm'))} on {load.get('wall')}{_rest(load, *known, 'force_N', 'at_mm', 'wall')}"
    if kind == "acceleration":
        return f"acceleration of {_along(load.get('acceleration_m_s2'), ' m/s²')} of the mass of {_walls(load.get('on') or [])}{_rest(load, *known, 'acceleration_m_s2')}"
    acts = load.get("acts")
    side = str(load.get("pushes_on"))
    way = f"acting along {_way(acts.get('along'))} per {acts.get('per')}" if isinstance(acts, dict) else f"pushing on {_SIDES.get(side, side)}, toward {_SIDES['side_b' if side == 'side_a' else 'side_a']}"
    sine = ", at its middle and falling as a half-sine to nothing on its sides" if load.get("distribution") == "sine" else ""
    varied = "".join(f", times a factor along {_way(v.get('along'))} of " + ", ".join(f"{number(f)} at {number(s)} mm" for s, f in v.get("points") or []) for v in load.get("varies") or [])
    return (f"{kind} of {number(load.get('pressure_kPa'))} kPa on {_on(load.get('on'), setup, offer) if any(isinstance(o, dict) for o in load.get('on') or []) else _walls(load.get('on') or [])}, "
            f"{way}{sine}{varied}{_rest(load, *known, 'pressure_kPa', 'pushes_on', 'acts', 'varies', 'distribution')}")


def _ply(ply: dict[str, Any], setup: dict[str, Any], offer: pp.Offer) -> tuple[str, str]:
    """A ply's angle, and its thickness and material."""
    if "core" in ply:
        return "core", f"{number(ply.get('thickness_mm'))} mm of {_named(str(ply['core']), setup, offer)}{_rest(ply, 'core', 'thickness_mm')}"
    return (number(ply.get("angle_degrees")), f"{number(ply.get('thickness_mm'))} mm of {_named(str(ply.get('material')), setup, offer)}"
            f"{_rest(ply, 'material', 'angle_degrees', 'thickness_mm')}")


def _named(material: str, setup: dict[str, Any], offer: pp.Offer) -> str:
    return pp._material_name(material, setup, offer)


def _layup(region: dict[str, Any], setup: dict[str, Any], offer: pp.Offer) -> str:
    plies = [_ply(ply, setup, offer) for ply in region.get("plies") or []]
    each = list(dict.fromkeys(of for _, of in plies))
    n = f"{len(plies)} {'ply' if len(plies) == 1 else 'plies'}"
    stack = f"[{'/'.join(angle for angle, _ in plies)}], {n}"
    made = f"{'' if len(plies) == 1 else 'each '}{each[0]}" if len(each) == 1 else "in that order " + "; ".join(of for _, of in plies) if each else "no ply"
    drawn = region.get("drawn_at", "middle")
    at = {"middle": "", "side_a": ", drawn at side A's face", "side_b": ", drawn at side B's face"}.get(drawn) if isinstance(drawn, str) else f", drawn {number(drawn.get('from_side_a_mm'))} mm from side A"
    return f"{_walls(region.get('walls') or [])}: {stack} from side A to side B, {made}, 0° along {_way(region.get('zero_degrees'))}{at}{_rest(region, 'id', 'name', 'walls', 'plies', 'zero_degrees', 'drawn_at')}"


def _materials(setup: dict[str, Any], offer: pp.Offer) -> Iterator[Said]:
    """Each material the layups use, with its strengths and the state it was tested in; one of the setup's own that no layup uses is said so."""
    own = {str(m.get("id")): m for m in setup.get("materials") or [] if isinstance(m, dict)}
    used = list(dict.fromkeys((str(p.get("core") if "core" in p else p.get("material")), p.get("dataset")) for r in setup.get("regions") or [] for p in r.get("plies") or []))
    for ident, dataset in used:
        name = _named(ident, setup, offer)
        if ident in own:
            held = own[ident]
            strengths = held.get("strengths_MPa")
            key = (_PLY, held.get("name"))
            core = f", shear strength {number(held['shear_strength_mpa'])} MPa" if held.get("shear_strength_mpa") is not None else ", no shear strength set"
            said = core if held.get("is") == "core" else "".join(f", {k} {number(strengths[k])} MPa" for k in strengths) if strengths else ", no strengths set"
            yield Said((*key, "strengths"), _PLY, f"{name}, stated in this setup{said}", True)
            yield Said((*key, "constants"), _PLY, f"{name}{_rest(held, 'id', 'is', 'name', 'strengths_MPa', 'shear_strength_mpa')}")
            if held.get("is") != "core" and (missing := [k for k in ("G13_MPa", "G23_MPa") if held.get(k) is None]):
                yield Said((*key, "taken"), _PLY, f"{name}, {' and '.join({'G13_MPa': 'G13 taken as G12', 'G23_MPa': 'G23 taken as a third of E2'}[k] for k in missing)}")
            continue
        try:
            record, conditions = library_material(ident, dataset), find_dataset(ident, dataset)["conditions"].split(". ")[0].rstrip(".")
        except (ValueError, KeyError):  # a core, or a material the setup's check refuses by name
            yield Said((_PLY, ident, dataset), _PLY, name, True)
            continue
        strengths = record.lamina.strengths
        basis = f", dataset {dataset}" if dataset else ""
        said = "".join(f", {k} {number(getattr(strengths, k) / 1e6)} MPa" for k in STRENGTHS) if strengths is not None else ", no strengths in the library"
        yield Said((_PLY, ident, "strengths"), _PLY, f"{name}{basis}{said}, test condition: {conditions}", True)
        lamina = record.lamina
        yield Said((_PLY, ident, "constants"), _PLY, f"{name}, E1 {number(lamina.E1 / 1e9)} GPa, E2 {number(lamina.E2 / 1e9)} GPa, G12 {number(lamina.G12 / 1e9)} GPa, nu12 {number(lamina.nu12)}")
    for ident, held in own.items():
        if ident not in {i for i, _ in used}:
            yield Said((f"{_PLY} unused", held.get("name")), f"{_PLY}, not used by this run", f"{held.get('name')}{_rest(held, 'id', 'name')}")


def _numbered(what: str, entries: list[dict[str, Any]], words: Any, held: bool = False, unique: Any = None) -> Iterator[Said]:
    """One value for each entry; its key is the place it stands on, so a value changed in place is said with the one before it."""
    seen: dict[Any, int] = {}
    for entry in entries:
        key = str(unique(entry) if unique else entry.get("id"))
        seen[key] = seen.get(key, 0) + 1
        yield Said((what, key, str(seen[key])), what, words(entry), held)


def said_of(setup: dict[str, Any], offer: pp.Offer, designed: list[str] | None = None, worked: str | None = None) -> list[Said]:
    """Every entry of a setup in words. `designed`: the regions whose layup the run replaces by one it designs, None where it designs none;
    `worked`: what the run does in words, where that is more than the setup's own analysis."""
    out: list[Said] = []
    analysis = str(setup.get("analysis", "static"))
    words = {"static": "static and linear: the answer to the loads", "frequencies": "natural frequencies, with no load on the part", "buckling": "the answer to the loads and the factors the part buckles at",
             "progressive": "loads or moves raised until the part can carry no more, its plies judged by Hashin's modes"}.get(analysis, analysis)
    modes = setup.get("modes", MODES.get(analysis))
    law = setup.get("law") or ("crack band" if setup.get("fracture_energies") else "ply discount")
    words = worked or words
    out.append(Said((_ANALYSIS,), _ANALYSIS, words + (f", the lowest {number(modes)}" if modes is not None else "") + (f", a failed ply treated by the {law}" if analysis == "progressive" else ""), True))
    lists = {key: [e for e in setup.get(key) or [] if isinstance(e, dict)] for key in
             ("loads", "supports", "regions", "connections", "probes", "paths", "refine", "pieces", "patterns", "cases", "fracture_energies")}
    place = lambda e: (e.get("is"), e.get("on"), e.get("wall"), e.get("at_mm"))  # noqa: E731
    idle = f"{_LOADS}, not used by this run" if analysis == "frequencies" else _LOADS
    out += _numbered(idle, lists["loads"], lambda e: _load(e, setup, offer), True, place) if lists["loads"] else [Said((_LOADS,), _LOADS, "none", True)]
    out += _numbered(_SUPPORTS, lists["supports"], lambda e: _support(e, setup, offer), True, lambda e: e.get("on")) if lists["supports"] else [Said((_SUPPORTS,), _SUPPORTS, "none", True)]
    loads = {str(e.get("id")): _load(e, setup, offer) for e in lists["loads"]}
    patterns = {str(p.get("id")): p for p in lists["patterns"]}
    for case in lists["cases"]:
        summed = [f"{number(s.get('factor'))} times {patterns.get(str(s.get('pattern')), {}).get('name') or s.get('pattern')}" for s in case.get("sum") or []]
        out.append(Said((_COMBINED, str(case.get("id"))), _COMBINED, f"{case.get('name') or case.get('id')}: {' plus '.join(summed)}{_rest(case, 'id', 'name', 'sum')}", True))
    for ident, pattern in patterns.items():
        held = "; ".join(loads.get(str(one), str(one)) for one in pattern.get("loads") or [])
        out.append(Said((_COMBINED, ident), _COMBINED, f"{pattern.get('name') or ident} is the {held}{_rest(pattern, 'id', 'name', 'loads')}", True))
    stated = setup.get("criterion")
    criterion = str(stated or "max_stress").replace("-", "_")
    f12 = setup.get("f12_star")
    out.append(Said((_JUDGED,), _JUDGED, f"{pp.CRITERION_WORDS.get(criterion, criterion.replace('_', ' '))}{f', f12* {number(f12)}' if f12 is not None else ''}{'' if stated else ', chosen by the software'}", True))
    out += _materials(setup, offer)
    for entry in lists["fracture_energies"]:
        out.append(Said((_ENERGIES, str(entry.get("material"))), _ENERGIES, f"{_named(str(entry.get('material')), setup, offer)}{_rest(entry, 'material')}", True))
    for region in lists["regions"]:
        replaced = designed is not None and (not designed or str(region.get("id")) in designed)
        what = f"{_LAYUPS}, which the design replaces" if replaced else _LAYUPS
        out += _numbered(what, [region], lambda e: _layup(e, setup, offer), False, lambda e: sorted(e.get("walls") or []))
    bond = lambda e: (f"{' and '.join(str(w) for w in e.get('walls') or [])}, {'through an adhesive' + _rest(e['adhesive']) if e.get('adhesive') else 'with no adhesive layer'}"  # noqa: E731
                      f"{_rest(e, 'id', 'is', 'name', 'walls', 'adhesive')}")
    out += _numbered(_BONDS, lists["connections"], bond, False, lambda e: sorted(str(w) for w in e.get("walls") or []))
    height = lambda h: f"{number(h['mm'])} mm from the middle" if "mm" in h else f"{number(h.get('of_thickness'))} of the thickness from the middle"  # noqa: E731
    out += _numbered(_READ, lists["probes"], lambda e: f"{_at(e.get('at_mm'))} on {e.get('wall')}{''.join(f', {height(h)}' for h in e.get('heights') or [])}{_rest(e, 'id', 'name', 'wall', 'at_mm', 'heights')}")
    out += _numbered(_READ, lists["paths"], lambda e: f"the line from {_at(e.get('from_mm'))} to {_at(e.get('to_mm'))} on {e.get('wall')}, {number(e.get('points', 21))} points{_rest(e, 'id', 'name', 'wall', 'from_mm', 'to_mm', 'points')}")
    pieces = {str(p.get("id")): p for p in lists["pieces"]}
    out += _numbered(_MESH, lists["refine"], lambda e: f"{number(e.get('size_mm'))} mm at {_place({k: e[k] for k in ('wall', 'edge', 'hole', 'piece') if k in e}, pieces)}{_rest(e, 'id', 'size_mm', 'wall', 'edge', 'hole', 'piece')}")
    out += [Said((_MESH, "pieces", ident), _MESH, f"cut at {_place({'piece': ident}, pieces)}{_rest(p, 'id', 'name', 'wall', 'edge', 'hole', 'within_mm')}") for ident, p in pieces.items()]
    if setup.get("elements"):
        out.append(Said((_MESH, "elements"), _MESH, f"elements: {setup['elements']}"))
    known = {"schema", "analysis", "modes", "law", "criterion", "f12_star", "elements", "materials", *lists}
    out += [Said(("else", key), "Also set", words) for key, value in setup.items() if key not in known for words in _leaves(value, key)]
    return sorted(out, key=lambda said: next((i for i, what in enumerate(ORDER) if said.what.startswith(what)), len(ORDER)))


def _named_leaves(key: str, value: Any) -> Iterator[Said]:
    """Each value of a run's own request, by its key's words."""
    yield from (Said(("run", key, words.split(":")[0]), key.capitalize(), words, True) for words in _leaves(value))


def _damage(asked: dict[str, Any]) -> Iterator[Said]:
    """A damage and its patch, as the run is sent them or the page holds them from the run before."""
    yield from _named_leaves("damage", asked.get("damage"))
    if not asked.get("repaired"):
        yield Said(("run", "patch"), "Patch", "none: the part undamaged and with the damage alone", True)
        return
    yield from _named_leaves("patch", asked.get("patch") or {})
    yield Said(("run", "patch"), "Patch", "what is not listed here is suggested by the software, with its reason" if asked.get("patch") else "every value suggested by the software, with its reason", True)


def _design(design: dict[str, Any], setup: dict[str, Any], offer: pp.Offer) -> Iterator[Said]:
    regions = design.get("regions")
    walls = [w for r in setup.get("regions") or [] if regions is not None and str(r.get("id")) in regions for w in r.get("walls") or []]
    angles = design.get("angles_degrees")
    dataset = f", dataset {design['dataset']}" if design.get("dataset") else ""
    for key, words in {"target": f"a strength ratio of at least {number(design.get('target_strength_ratio'))}", "walls": _walls(walls) if regions is not None else "every wall, as the message names none",
                       "ply": f"plies of {number(design.get('ply_thickness_mm'))} mm {_named(str(design.get('material')), setup, offer)}{dataset}",
                       "most": f"at most {number(design.get('most_plies'))} plies", "angles": "angles chosen by the software" if angles is None else f"angles {', '.join(number(a) for a in angles)}"}.items():
        yield Said(("run", "design", key), "Design", words, True)
    left = _rest(design, "target_strength_ratio", "regions", "ply_thickness_mm", "material", "dataset", "most_plies", "angles_degrees")
    if left:
        yield Said(("run", "design", "else"), "Design", left.removeprefix(", "), True)


def _asked(step: dict[str, Any], offer: pp.Offer, setup: dict[str, Any]) -> Iterator[Said]:
    """What the run's own step is sent beside the setup: the cases of a sweep, a study of the mesh, a design or a repair."""
    sweep = step.get("sweep")
    if sweep:
        swept = (f"the total thickness of {_walls(sweep.get('walls') or [])} at {', '.join(number(v) for v in sweep['values'])} mm" if sweep.get("what") == "total_thickness" else
                 _swept(sweep, setup, offer))
        yield Said(("run", "sweep"), "Cases", swept, True)
    if step.get("mesh_study"):
        yield Said(("run", "study"), _ANALYSIS, "solved again on finer meshes to say how far the answer moves", True)
    if step.get("design"):
        yield from _design(step["design"], setup, offer)
    if step.get("repair"):
        yield from _named_leaves("repair", step["repair"])


def _swept(sweep: dict[str, Any], setup: dict[str, Any], offer: pp.Offer) -> str:
    load = next((one for one in setup.get("loads") or [] if one.get("id") == sweep.get("load")), None)
    unit = "kPa" if load is not None and load.get("is") == "pressure" else "N"
    return f"in place of the {_load(load, setup, offer) if load else sweep.get('load')}, its size at {', '.join(number(v) for v in sweep['values'])} {unit}"


def _software(step: dict[str, Any], sent: dict[str, Any]) -> Iterator[Said]:
    if not sent.get("refine"):
        yield Said(("software", "mesh"), _MESH, "element sizes by the software's own rule")
    left_out = ["temperature", "moisture", "repeated loading", "large displacement"]
    if sent.get("analysis", "static") in ("static", "progressive") and step.get("tool") != "damage":
        left_out.append("buckling")
    yield Said(("software", "left_out"), "Left out", f"{', '.join(left_out)}, and failure between the plies")
    yield Said(("software", "method"), "Method", "its own numerical settings are fixed and not listed here")


def of(offer: pp.Offer, steps: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The card of a part's plan, from the setup it starts from and its checked steps; none for a plan that opens another page's setup."""
    if any(step.get("tool") == "coupon" for step in steps):
        return None
    after, _ = pp.change_part_setup(offer.setup, pp.changes_of(steps))
    run = next((step for step in steps if step.get("tool") in RUNS), None)
    adds: dict[str, Any] = {}
    if run is not None and run.get("analysis") == "buckling":
        adds = {key: value for key, value in pp.buckling_setup(after).items() if key in ("analysis", "modes")}
    elif run is not None and run.get("progressive"):
        adds = dict(run["progressive"]["setup"])
    design = (run or {}).get("design")
    designed = None if not design else list(design.get("regions") or [])
    sent = {**after, **adds}
    tool = (run or {}).get("tool")
    worked = {"damage": "the load the part carries undamaged and with the damage, each where its first fibres break or it buckles", "design": "static and linear: a layup designed, then the part solved with it",
              "repair": "static and linear: the part solved for the loads at the repair, and the repair worked under them"}.get(str(tool))
    asked = list(_asked(run, offer, sent)) if run else []  # the run's own, which the setup held no value of before
    now, was = list(asked), list(asked)
    if tool == "damage":
        now += _damage(run["damage"])
        was += _damage(offer.damaged) if offer.damaged is not None else now[len(asked):]
    elif run and offer.damaged is not None:  # the damage of the run before stays on the page: this run solves the part without it
        idle = [Said(v.field, f"{v.what}, not used by this run", v.words, True) for v in _damage(offer.damaged)]
        now, was = [*now, *idle], [*was, *idle]
    before = said_of({**offer.setup, **{key: value for key, value in adds.items() if key != "fracture_energies"}}, offer, designed, worked)
    return card_of([*was, *before], [*now, *said_of(sent, offer, designed, worked)], list(_software(run, sent)) if run else [])
