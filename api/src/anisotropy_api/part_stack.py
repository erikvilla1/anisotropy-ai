"""Plies added to a wall's layup, and the layup's material changed, each in a sentence that writes no layup (ADR-0171 amendment 37).

An engineer changes a part by what differs: "add two more 45 degree plies, one on each face", "change the material to AS4/8552". The model
says what is added or swapped, as the sentence writes it; the code writes the new layup from the one the wall has, so no model ever copies
a stack of plies. What the sentence leaves open (how many, where, how thick a ply of a new material is) is asked back, never assumed.

A new material brings its own constants, strengths and density and none of the old one's: the old material's typed values, its fracture
energies and Tsai-Wu's interaction term f12* go with it (`forget_old`), and what the new one lacks is asked for as for any layup.

`part_planner` types both steps here (`added`, `swapped`), and makes them on a copy of the setup (`add_plies`, `change_material`)."""

from __future__ import annotations

import copy
import json
import re
from decimal import Decimal
from typing import Any

from . import part_planner as pp
from . import whole_message
from .proposals import _plain, _written
from .proposals import COUNT_WORDS as _WORDS

COUNT_WORDS = {"one": 1, **_WORDS}
TOOLS = ("add_plies", "change_material")
PLACES = ("each_face", "side_a", "side_b", "middle")  # where added plies go; the schema's empty string is a place not said
_PLACE_WORDS = {"each_face": "one face and the other", "side_a": "side A's face", "side_b": "side B's face", "middle": "the middle"}

_FACE = r"(?:faces?|sides?|surfaces?|skins?)"
_EACH_FACE = re.compile(rf"\b(?:each|both|either|every|per|two|opposite)\s+(?:(?:outer|outside|of\s+(?:the|its))\s+)*{_FACE}\b|"
                        r"\b(?:top|upper)\s+and\s+(?:the\s+|on\s+(?:the\s+)?)?(?:bottom|lower)\b|\bouter\s+(?:faces|sides|surfaces)\b")
_MIDDLE = re.compile(r"\b(?:middle|mid-?\s?(?:plane|dle|thickness)|centre|center)\b")
_TOP = re.compile(rf"\b(?:top|upper)(?:\s+{_FACE})?\b")
_BOTTOM = re.compile(rf"\b(?:bottom|lower|underside)(?:\s+{_FACE})?\b")
_ANY_PLACE = re.compile(rf"\b{_FACE}\b|\b(?:outside|inside|outer|inner|outermost|innermost|exterior|interior|top|bottom|upper|lower|underside|between|under|over|"
                        r"middle|mid\w*|centre|center)\b")
_PER_FACE = re.compile(r"\b(?:each|per|every|apiece|either)\b")  # what makes a count the count at each place, not of them all
_COUNT = re.compile(rf"(?<![\w.])({'|'.join(sorted(COUNT_WORDS, key=len, reverse=True))}|\d+)(?![\w.])")
# "one on each face", "two more 45 degree plies to each side": the count at each place, wherever the step put it
_EACH_COUNT = re.compile(rf"(?<![\w.])(?P<n>{'|'.join(sorted(COUNT_WORDS, key=len, reverse=True))}|an?|another|\d+)\s+(?:(?!and\b|\d)[a-z]+\s+|[-+±]?\d+(?:\s*°|[\s-]*deg\w*)\s+)*?"
                         rf"(?:(?:on|to|at|onto|for)\s+)?(?:each|either|every|per)\s+(?:(?:outer|outside)\s+)?{_FACE}\b")
_ONE = re.compile(r"(?<!\w)(?:an?|another|single)\s")
_ANGLE = re.compile(r"(?P<both>±|\+\s*/\s*-|\+-)?\s*(?P<sign>[-+])?\s*(?P<n>\d+(?:\.\d+)?)(?!\s+\d)(?!\d)")
# "same ply thickness", "keep the thickness", "the plies stay as thick as they are": never of another thing's thickness, nor negated
_KEEP = re.compile(r"(?<!not )(?<!n't )(?<!not the )\b(?:keep(?:ing)?|same|unchanged|retain(?:ing)?)\b(?P<a>[^.;,]{0,30})\bthick\w*|"
                   r"\bthick\w*\b(?P<b>[^.;,]{0,20})\b(?:kept|unchanged|the\s+same|as\s+(?:it\s+is|they\s+are|now|before))\b")
_KEEP_ANSWER = re.compile(r"(?:yes,?\s+)?(?:keep|same|the\s+same)(?:\s+(?:it|them|that|one|as\s+(?:it\s+is|they\s+are|now|before)|the\s+same))*")
_OTHER_THICKNESS = re.compile(r"\b(?:adhesive|bond\w*|glue\w*|patch\w*|step\w*|film|total|overall|laminate|panel|wall|skin|part|not)\b")


def keeps_thickness(sentence: str) -> bool:
    """Whether the sentence, or a short answer to the question that asks it ("keep it", "same"), says the plies keep the thickness they have."""
    if _KEEP_ANSWER.fullmatch(_plain(pp.planner._CHANGE.get() or "").strip(" .!")):
        return True
    if "ply thickness" in whole_message.keeps(_plain(sentence)):  # the wall's own thickness kept is asked about where the plan changes it (`whole_message.broken`)
        return True
    return any(not _OTHER_THICKNESS.search(m.group("a") or m.group("b") or "") for m in _KEEP.finditer(_plain(sentence)))


def _is_angle(word: str, angles: list[float]) -> bool:
    return word.isdigit() and float(word) in {abs(a) for a in angles}


def _count(text: str, angles: list[float]) -> int | None:
    """The one count a copy holds ("two more", "one on each face", "a ply each side"), its angles passed over: in "add 45 plies" the 45 is
    the angle the step gives, and no count is written."""
    plain = re.sub(r"\[[^\]]*\]\s*_?\d*s?|(?:±|\+\s*/\s*-|[-+])?\s*\d+(?:\.\d+)?\s*(?:°|deg(?:rees?)?\b)", " ", _plain(text))
    found = {int(w) if w.isdigit() else COUNT_WORDS[w] for w in _COUNT.findall(plain) if not _is_angle(w, angles)}
    count = found.pop() if len(found) == 1 else 1 if not found and _ONE.search(plain) else None
    return count * 2 if count is not None and re.search(r"\bpairs?\b", plain) else count


def read_angles(text: str) -> list[float] | None:
    """The plies added at one place as the sentence writes them: a layup between brackets, or angles one after another ("45 degree",
    "±45", "a 45 and a 90")."""
    plain = _plain(text).replace("−", "-")
    if "[" in plain:
        return pp.read_layup(text)
    angles: list[float] = []
    for found in _ANGLE.finditer(plain):
        size = float(found.group("n"))
        if size > 90:
            return None
        angles += [size, -size] if found.group("both") else [-size if found.group("sign") == "-" else size]
    return angles or None


def _faces(text: str, walls: list[str], offer: pp.Offer) -> set[str]:
    """The places the words name, as the map lets them be read; empty when they name none it can tell."""
    if _EACH_FACE.search(text):
        return {"each_face"}
    named = {f"side_{m.group(1)}" for m in pp.SIDE_LETTER.finditer(text)}
    if _MIDDLE.search(text):
        named.add("middle")
    shapes = [offer.walls[w] for w in walls]
    if all(w.side_a == "outer" and w.normal is None for w in shapes):
        named |= ({"side_a"} if pp.OUTER.search(text) else set()) | ({"side_b"} if pp.INNER.search(text) else set())
    ups = {None if w.normal is None or abs(w.normal[2]) < 0.9 else w.normal[2] > 0 for w in shapes}
    if len(ups) == 1 and None not in ups:
        up = ups.pop()
        named |= ({"side_a" if up else "side_b"} if _TOP.search(text) else set()) | ({"side_b" if up else "side_a"} if _BOTTOM.search(text) else set())
    return named


def added(args: dict[str, Any], walls: list[str], sentence: str, offer: pp.Offer, quote: str, out: pp.Typed) -> pp.Typed:
    """An add_plies step: the angle or angles, how many, and the face or faces, each the sentence's."""
    given, reasons = pp._copied(args.get("quantities"), sentence, ("plies_added", "plies_each_face"), "an add_plies step")
    out.reasons += reasons
    written = args.get("layup")
    angles = None
    if not isinstance(written, str) or not written.strip():
        out.reasons.append("an add_plies step copies the angle of the plies added as the sentence writes it")
    elif pp._squash(written) not in pp._squash(sentence):
        out.reasons.append("the angle of the plies added is not written in the sentence")
    else:
        angles = read_angles(written)
        if angles is None:
            out.reasons.append(f"{pp.shown(written, 'the plies added')} is not a ply angle from -90 to 90 degrees, nor a layup between brackets")
    text = _plain(quote)
    place, said = args.get("place") or "", _faces(text, walls, offer)
    if place and place not in PLACES:
        out.reasons.append(f"{pp.shown(place, 'the place given')} is not a place plies are added at; they are {', '.join(PLACES)}")
    elif len(said) > 1 or not place and not said or place and not said and not _ANY_PLACE.search(text):
        place = ""
    elif place and said and place not in said:
        out.reasons.append(f"the sentence adds the plies at {_PLACE_WORDS[next(iter(said))]}, and the step at {_PLACE_WORDS[place]}")
    elif said:
        place = next(iter(said))
    material = args.get("material")
    if material is not None:
        reason = None if material == pp.STATED else pp._ply_material_reason(str(material), offer, sentence)
        if reason:
            out.reasons.append(reason)
    thickness, words = None, ""
    if args.get("value") is not None:
        _, thickness, words, reasons = pp._measure(args.get("value"), args.get("unit"), sentence, pp.THICKNESS_UNITS, "ply thickness")
        out.reasons += reasons
        if thickness is not None and thickness <= 0:
            out.reasons.append("a ply is thicker than 0 mm")
    elif material is not None and material in offer.materials and offer.materials[material]["ply_mm"] is not None:
        thickness = Decimal(repr(offer.materials[material]["ply_mm"]))
        words = f"{_written(thickness)} mm (the library's ply)"
    if out.reasons:
        return out
    places = 2 if place == "each_face" else 1
    total = _count(given["plies_added"], angles) if "plies_added" in given else None
    each = _count(given["plies_each_face"], angles) if "plies_each_face" in given else None
    if "plies_each_face" in given and not _PER_FACE.search(_plain(given["plies_each_face"])):
        total, each = total if total is not None else each, None  # "two on both faces" does not say two on each
    clause = next((m for m in _EACH_COUNT.finditer(text) if not _is_angle(m.group("n"), angles) and not (
        m.group("n") in ("a", "an", "another") and len(angles) > 1)), None)
    if each is None and clause is not None:
        word = clause.group("n")
        each = int(word) if word.isdigit() else COUNT_WORDS.get(word, 1)
        total = None if total == each else total  # the one count the sentence writes is the count at each face
    listed = f"{pp._listed([_written(Decimal(repr(a))) for a in angles])} degree"
    if len(angles) > 1 and total is None and each is None:
        each = len(angles)  # a stack written out is its own count
    asks = []
    if total is None and each is None:
        asks.append(f"how many {listed} plies are added")
    if not place:
        asks.append("where they go: one on each face, on side A's face, on side B's face, or in the middle")
    if not asks and each is None and places == 2:  # a count beside two faces: of both together only where the sentence says so
        if total % 2:
            asks.append(f"how many go on each face, as {total} in all cannot be shared evenly")
        elif re.search(r"\b(?:in\s+(?:all|total)|altogether|total)\b", text):
            each = total // 2
        else:
            asks.append(f"whether that is {total // 2} on each face ({total} in all) or {total} on each face ({total * 2} in all)")
    if asks:
        out.ask = f"To add the {listed} plies I need to know {pp._listed(asks)}. Which is it?"
        return out
    each = total if each is None else each
    if total is not None and total != each * places:
        out.reasons.append(f"the sentence adds {total} plies, and {each} at each place makes {each * places}")
    if each % len(angles):
        out.reasons.append(f"{each} plies at each place are not a whole number of times the {len(angles)} angles given")
    if out.reasons or each < 1:
        out.reasons += [] if out.reasons else ["at least one ply is added"]
        return out
    out.walls = list(walls)
    out.change = {"action": "add_plies", "walls": list(walls), "angles": angles * (each // len(angles)), "place": place,
                  "material": material, "thickness_mm": None if thickness is None else float(thickness)}
    out.said = {"layup": written, "thickness": words, "own": True}
    return out


def swapped(args: dict[str, Any], walls: list[str], sentence: str, offer: pp.Offer, out: pp.Typed, stated: dict[str, Any] | None,
            strengths: bool) -> pp.Typed:
    """A change_material step: every ply of the walls made of another material, its angles kept."""
    material = args.get("material")
    if material == pp.STATED:
        if stated is None:
            out.reasons.append("a change to a material the sentence states by its constants comes after the material step that states it")
    else:
        reason = pp._ply_material_reason(str(material), offer, sentence) if material else "a change_material step names the new material"
        if reason:
            out.reasons.append(reason)
    if out.reasons:
        return out
    name = f"the stated material, {stated['name']}" if material == pp.STATED else offer.materials[material]["name"]
    now = sorted({float(p["thickness_mm"]) for r in offer.setup.get("regions") or [] if set(r.get("walls") or []) & set(walls)
                  for p in r.get("plies") or [] if isinstance(p, dict) and p.get("thickness_mm")})
    held = " and ".join(f"{_shown_mm(t)} mm" for t in now)
    thickness, words, keep = None, "", keeps_thickness(sentence)
    if args.get("value") is not None:
        _, thickness, words, reasons = pp._measure(args.get("value"), args.get("unit"), sentence, pp.THICKNESS_UNITS, "ply thickness")
        out.reasons += reasons
        if thickness is not None and thickness <= 0:
            out.reasons.append("a ply is thicker than 0 mm")
        words += ", as the sentence gives it"
    elif not keep:
        ply = None if material == pp.STATED else offer.materials[material]["ply_mm"]
        if ply is None:
            lacks = f"The sentence gives no ply thickness for {name}" if material == pp.STATED else f"The library gives no ply thickness for {name}"
            same = f", or should the plies keep the \"same ply thickness\", {held}" if held else ""
            out.ask = f"{lacks}. How thick is one ply of it, with its unit{same}?"
            return out
        thickness, words = Decimal(repr(ply)), f"{_written(Decimal(repr(ply)))} mm (the library's ply)"
    if out.reasons:
        return out
    more, words_of = pp.library_ply(material, sentence, offer, strengths, out)
    if out.reasons or out.ask is not None:
        return out
    out.walls = list(walls)
    out.change = {"action": "change_material", "walls": list(walls), "material": material,
                  "thickness_mm": None if thickness is None else float(thickness), **more}
    out.said = {"layup": "", "thickness": words, "own": True if thickness is None else args.get("value") is not None, "strengths": words_of}
    return out


# ===================================================================================================== the changes made on a copy
def _touched(new: dict[str, Any], walls: list[str], index: int, next_id: Any, made: list[str], changed: list[str]) -> list[dict[str, Any]]:
    """The regions of these walls and no others: a region that also lays up another wall is split first."""
    left, out = set(walls), []
    for region in list(new["regions"]):
        on = [w for w in region.get("walls") or [] if w in left]
        if not on:
            continue
        left -= set(on)
        if len(on) < len(region["walls"]):
            region["walls"] = [w for w in region["walls"] if w not in on]
            changed.append(region["id"])
            region = {**copy.deepcopy(region), "id": next_id(), "walls": on}
            new["regions"].append(region)
            made.append(region["id"])
        else:
            changed.append(region["id"])
        out.append(region)
    if left:
        bare = [w for w in walls if w in left]
        raise pp.ChangeRefused(index, f"{pp._id_words(bare)} {'has' if len(bare) == 1 else 'have'} no layup yet, so there are no plies to change: lay it up first")
    for region in out:
        if any("core" in p for p in region["plies"]):
            raise pp.ChangeRefused(index, "the layup has a sandwich core: write its new layup out whole")
    return out


def add_plies(new: dict[str, Any], change: dict[str, Any], material: str | None, index: int, next_id: Any, made: list[str], changed: list[str]) -> None:
    """The plies added to each region of the walls: the angles from the face inward, of the layup's own material and ply thickness unless
    the step gives others. A layup of two materials, or of plies of two thicknesses, does not say which: the step must."""
    for region in _touched(new, change["walls"], index, next_id, made, changed):
        plies = region["plies"]
        alike = [p for p in plies if material is None or p["material"] == material]
        kinds = {json.dumps({k: v for k, v in p.items() if k not in ("angle_degrees", "thickness_mm")}, sort_keys=True) for p in alike}
        if material is None and len(kinds) > 1:
            raise pp.ChangeRefused(index, "the layup has plies of more than one material: say which material the added plies are of")
        thickness = change["thickness_mm"]
        if thickness is None:
            sizes = {p["thickness_mm"] for p in alike}
            if len(sizes) != 1:
                raise pp.ChangeRefused(index, "say how thick the added plies are: " + (
                    "the layup's plies are not all of one thickness" if sizes else "their material has no ply thickness in the library"))
            thickness = sizes.pop()
        base = json.loads(kinds.pop()) if kinds else {"material": material}
        outer = [{**copy.deepcopy(base), "angle_degrees": a, "thickness_mm": thickness} for a in change["angles"]]
        if change["place"] == "each_face":
            plies = [*outer, *plies, *copy.deepcopy(outer[::-1])]
        elif change["place"] == "side_a":
            plies = [*outer, *plies]
        elif change["place"] == "side_b":
            plies = [*plies, *outer[::-1]]
        else:
            if len(plies) % 2:
                raise pp.ChangeRefused(index, f"the layup's middle is inside its ply {len(plies) // 2 + 1} of {len(plies)}, so no ply goes there: write the "
                                              "new layup out whole")
            half = len(plies) // 2
            plies = [*plies[:half], *outer, *plies[half:]]
        if len(plies) > pp.MOST_PLIES:
            raise pp.ChangeRefused(index, f"a layup has 1 to {pp.MOST_PLIES} plies")
        region["plies"] = plies


def change_material(new: dict[str, Any], change: dict[str, Any], material: str, index: int, next_id: Any, made: list[str], changed: list[str]) -> None:
    """Every ply of the walls made of the new material, its angle kept: nothing else a ply held (a dataset, a basis) stays with it."""
    regions = _touched(new, change["walls"], index, next_id, made, changed)
    if any(len({p["material"] for p in region["plies"]}) > 1 for region in regions):
        raise pp.ChangeRefused(index, "the layup has plies of more than one material, and the sentence does not say which changes: write the new layup out whole")
    extra = {"dataset": change["dataset"]} if change.get("dataset") is not None else {}
    before = copy.deepcopy([region["plies"] for region in regions])
    for region in regions:
        region["plies"] = [{"material": material, "angle_degrees": p["angle_degrees"],
                            "thickness_mm": p["thickness_mm"] if change["thickness_mm"] is None else change["thickness_mm"], **extra} for p in region["plies"]]
    if before == [region["plies"] for region in regions] and change.get("completed") is None:
        raise pp.ChangeRefused(index, "the plies are of that material already, so there is nothing to change")


def materials_used(setup: dict[str, Any]) -> set[str]:
    return {str(p["material"]) for r in setup.get("regions") or [] for p in r.get("plies") or [] if isinstance(p, dict) and p.get("material")}


def forget_old(new: dict[str, Any], before: set[str], f12_said: bool) -> list[str]:
    """What was typed for a material no ply is made of any more goes: its constants, its fracture energies, and Tsai-Wu's interaction term
    where a new material came in and the plan does not give it again. The setup's check asks for what the new material then lacks."""
    now, gone = materials_used(new), []
    left = before - now
    if new.get("materials"):
        kept = [m for m in new["materials"] if m.get("id") not in left]
        if len(kept) != len(new["materials"]):
            gone.append("materials")
            new["materials"] = kept
            if not kept:
                del new["materials"]
    if new.get("fracture_energies"):
        kept = [e for e in new["fracture_energies"] if e.get("material") not in left]
        if len(kept) != len(new["fracture_energies"]):
            gone.append("fracture_energies")
            new["fracture_energies"] = kept
            if not kept:
                del new["fracture_energies"]
    if now - before and before and not f12_said and new.get("f12_star") is not None:
        del new["f12_star"]
        gone.append("f12_star")
    return gone


# ===================================================================================================== the lines
def _shown_mm(value: float) -> str:
    return f"{value:.4f}".rstrip("0").rstrip(".")


def stack_words(plies: list[dict[str, Any]]) -> str:
    """A region's angles from side A as an engineer writes them, its second half left out where it mirrors the first."""
    angles = [_written(Decimal(repr(float(p["angle_degrees"])))) for p in plies]
    if len(angles) % 2 == 0 and angles == angles[::-1]:
        return f"[{'/'.join(angles[:len(angles) // 2])}]s"
    return f"[{'/'.join(angles)}]"


def region_of(setup: dict[str, Any], wall: str) -> list[dict[str, Any]]:
    return next((r["plies"] for r in setup.get("regions") or [] if wall in (r.get("walls") or [])), [])


def _total(plies: list[dict[str, Any]]) -> str:
    return _shown_mm(sum(float(p["thickness_mm"]) for p in plies))


GONE = {"f12_star": "Tsai-Wu's interaction term f12* was given for the old material and is taken out",
        "fracture_energies": "the old material's fracture energies are taken out"}


def line(typed: pp.Typed, before: dict[str, Any], after: dict[str, Any], sentence: str, offer: pp.Offer) -> str:
    """A step's line with the layup it leaves, so what is approved is the new stack and not only the words that asked for it."""
    change = typed.change
    where = pp._walls_words(change["walls"], sentence, offer)
    seen, stacks = [], []
    for wall in change["walls"]:
        old, new = region_of(before, wall), region_of(after, wall)
        if (old, new) not in seen:
            seen.append((old, new))
            stacks.append((wall, old, new))
    several = len(stacks) > 1
    if change["action"] == "add_plies":
        count, each = len(change["angles"]) * (2 if change["place"] == "each_face" else 1), len(change["angles"])
        angles = pp._listed(list(dict.fromkeys(_written(Decimal(repr(a))) for a in change["angles"])))
        place = {"each_face": f"{each} on each face", "side_a": "on side A's face", "side_b": "on side B's face", "middle": "in the middle"}[change["place"]]
        ply = _added_ply(change, stacks[0][2])
        lead = (f"Add {count} {'ply' if count == 1 else 'plies'} at {angles} degrees to {where}, {place}, of {pp._material_name(ply['material'], after, offer)}, "
                f"{typed.said['thickness'] or _shown_mm(ply['thickness_mm']) + ' mm as the other plies'}")
        if each > 1 and len(set(change["angles"])) > 1:
            lead += ", listed from the face inward" if change["place"] != "middle" else ", listed from side A"
    else:
        old = pp._listed(list(dict.fromkeys(pp._material_name(p["material"], before, offer) for _, plies, _ in stacks for p in plies)))
        new = pp._material_name(stacks[0][2][0]["material"], after, offer)
        was = " and ".join(sorted({f"{_shown_mm(p['thickness_mm'])} mm" for _, plies, _ in stacks for p in plies}))
        ply = f"plies kept at {was}" if change["thickness_mm"] is None else f"plies of {typed.said['thickness']}; they were {was}"
        lead = f"Change the plies of {where} from {old} to {new}, their angles kept, {ply}. None of the old material's values is kept"
        words = typed.said.get("strengths")
        lead += f"; {words}" if words else ""
    made = ". ".join((f"{wall}: " if several else "") + (f"{len(old)} plies become {len(new)}" if len(old) != len(new) else f"{len(new)} plies")
                     + f", {stack_words(new)} from side A, {_total(old)} mm thick before and {_total(new)} mm now" for wall, old, new in stacks)
    return f"{lead}. {made}"


def damage_words(change: dict[str, Any], before: dict[str, Any], held: dict[str, Any] | None, read: Any = None) -> str:
    """What damage counted in plies takes in once plies are added inside its depth, said before the plan is approved: the count stays, so
    the plies it means do not (ADR-0237 amendment 8). `held` is the damage the page holds, `read` the plan's own damage step.
    Nothing where that step gives another depth or wall, or where no added ply is that near the damaged side."""
    damage = (held or {}).get("damage") or {}
    depth = damage.get("depth")
    if (change["action"] != "add_plies" or damage.get("wall") not in change["walls"] or not isinstance(depth, dict) or not depth.get("plies")
            or (read is not None and (read.depth != depth or read.wall != damage["wall"]))):
        return ""
    deep, added, side = int(depth["plies"]), len(change["angles"]), depth.get("from") or "side_a"
    under = {"each_face": 0, side: 0, "middle": len(region_of(before, damage["wall"])) // 2}.get(change["place"])  # old plies between the side and the added ones
    taken = 0 if under is None else max(0, min(added, deep - under))
    if not taken:
        return ""
    new = ("the added ply" if added == 1 else f"the {added} added plies there") if taken == added else f"{taken} of the {added} added plies there"
    old = deep - taken
    return (f". The damage stays {deep} {'ply' if deep == 1 else 'plies'} deep from side {side[-1].upper()}: it now takes in {new} and "
            f"{'none' if old == 0 else old} of the old ones. Say its depth if that is not so")


def _added_ply(change: dict[str, Any], plies: list[dict[str, Any]]) -> dict[str, Any]:
    return plies[-1] if change["place"] == "side_b" else plies[(len(plies) - len(change["angles"])) // 2] if change["place"] == "middle" else plies[0]


def sizes_set(change: dict[str, Any], after: dict[str, Any], final: dict[str, Any], later: list[dict[str, Any]]) -> tuple[list[float], int]:
    """The ply thicknesses a step sets, and how many plies its walls then have: what the stated thicknesses are held to. Where a later
    step of the plan changes the material of the plies added, they are of the thickness that step leaves them."""
    swapped = any(one["action"] == "change_material" and change["walls"][0] in one["walls"] for one in later)
    plies = region_of(final if swapped else after, change["walls"][0])
    if change["action"] == "add_plies" and not swapped:
        return [float(_added_ply(change, plies)["thickness_mm"])], len(change["angles"])
    return list(dict.fromkeys(float(p["thickness_mm"]) for p in plies)), len(plies)


def gone_words(effect: dict[str, list[str]]) -> str:
    said = [GONE[what] for what in effect.get("forgotten") or [] if what in GONE]
    return f". {pp._listed(said)[0].upper()}{pp._listed(said)[1:]}" if said else ""
