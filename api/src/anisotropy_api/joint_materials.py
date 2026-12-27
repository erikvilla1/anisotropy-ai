"""Another material in a bonded joint's change (ADR-0184 amendment 49): how its parts are called, and what a description's values of the material before are
worth, settled in one function for the planner, as `bolted_planner._settled` does for a bolted joint.

Nothing here computes a result (ADR-0001)."""

from __future__ import annotations

import re
from typing import Any

from anisotropy_engine.joint import DOUBLER, MIDDLES, joint_left_behind, joint_left_words, joint_other_parts, stated_path

from . import material_words
from .material_words import ONE, Doubt, Vocabulary

SIDES = ("load_in", "load_out")
_GLUE = re.compile(r"\b(?:adhesives?|glues?|glued|pastes?|films?|bond\s*lines?|glue\s*lines?|bond\s+(?:it|them)\s+with)\b", re.I)
_A_GLUE = re.compile(r"\b(?:epox(?:y|ies)|acrylics?|\w*acrylates?|(?:poly)?urethanes?|silicones?|sealants?|solders?|brazes?)\b", re.I)
_PLATE = r"(?:plate|sheet|laminate|adherend|member|bar|panel|side|skin|strap|patch|doubler|stringer|flange|web|half)"
_INNER, _OUTER = r"middle|inner|inside|cent(?:re|er)|central|main", r"outer|outside|straps?|covers?|cheeks?"
_UNDER, _OVER = r"skins?|panels?|parent|base|substrate|under(?:lying)?", r"doublers?|patch(?:es)?|stringers?|straps?|stiffeners?|flanges?"

_WORDS = frozenset("""
laminate laminates adherend adherends bondline bondlines bond bonds bonded bonding bond-line adhesive adhesives glue glues glued gluing glueline film films paste pastes ply plies
overlap overlaps overlapped overlapping peel peels peeled peeling land lands ledge ledges cure cured cures curing cooldown cool cools cooled cooling heat heated heating cte ctes microstrain
squeeze-out squeeze fillet fillets spew taper tapers tapered tapering scarf scarfed debond debonds debonded delaminate delamination creep creeps lag shear-lag volkersen hart-smith goland reissner
cohesive interface interfacial doubler doublers skin skins flange flanges web webs fibre fibres fiber fibers crush crushes expand expands eccentric eccentricity void voids hardest
fly flies tau_p gamma_p gamma_e g_xy nxy nx xt xc yt yc e1 e2 g12 g13 g23 nu12 t1 t2 ta tb ti to go gi ga eta lambda 2c c x g e l
""".split())
_PHRASES = (re.compile(r"\[[^\]]*\]\s*\d*[sSTt]*(?!\w)"),  # a layup: `_layup_alone` reads it
            re.compile(r"(?<![\w.])\d*\.?\d+(?:e[+-]?\d+|\s*x\s*10\s*\^?\s*[-−]?\d+)", re.I),
            re.compile(r"\b(?:joint|case|option|design|version|variant)\s+[A-Z0-9]\b"))
_KINDS = re.compile(r"\b(?:an?|another|into|of|as|for|use)\s+(?:[A-Za-z][\w-]*\s+)?(films?|pastes?|laminates?)\b", re.I)  # "a film" where a paste was; "the film" is the one there is
_NOUN = re.compile(r"(?<!\bfor )(?<!\bto )(?<!\binto )\bthe\s+$", re.I)  # "the titanium at 68 GPa": the one there is
_LAYUP = re.compile(r"\[[^\]]*\d[^\]]*\]\s*\d*[sSTt]*(?!\w)")
_STRENGTHS_KEPT = re.compile(r"\b(?:leave|keep|same|(?:not|n['’]t)\s+drop)\b[^.;?!]{0,20}\bstrengths?\b", re.I)
_REST_KEPT = re.compile(r"\b(?:everything|anything|nothing|all)\s+else\b|\bno\s+other\b|\bthe\s+(?:rest|others)\b", re.I)
_NO_STRENGTH = frozenset({"peak", "stations", "forces", "steps", "equations", "place", "outside"})  # the answers that ask no strength of an adherend


def vocabulary(joint: dict[str, Any]) -> Vocabulary:
    """How this joint's parts are called: by its adherends' own names, by where they are where the joint says it, and otherwise as one of the two."""
    word = lambda words: re.compile(rf"\b(?:{words})\b", re.I)  # noqa: E731
    rows: list[tuple[re.Pattern[str], tuple[str, ...]]] = [(_GLUE, ("adhesive",))]
    names = {side: set(re.findall(r"[a-z0-9]{2,}", str(((joint.get("adherends") or {}).get(side) or {}).get("name") or "").lower())) for side in SIDES}
    for side, other in (SIDES, SIDES[::-1]):
        if own := sorted(names[side] - names[other] - {"the", "of", "and", "in", "to"}):
            rows.append((word("|".join(map(re.escape, own))), (side,)))
        rows.append((word(side.replace("_", r"[\s-]")), (side,)))
    if joint.get("middle") in MIDDLES:
        rows += [(word(_INNER), (joint["middle"],)), (word(_OUTER), (next(side for side in SIDES if side != joint["middle"]),))]
    elif joint.get("doubler") == DOUBLER:
        rows += [(word(_OVER), ("load_out",)), (word(_UNDER), ("load_in",))]
    rows += [(word(rf"(?:both|each|all)\s+(?:\w+\s+)?{_PLATE}s?|{_PLATE}(?:e?s)"), SIDES), (word(rf"{_PLATE}|left|right|upper|lower"), (ONE,))]
    plates = tuple((pattern, parts, "new plate") for pattern, parts in rows[1:])
    return Vocabulary(tuple(rows), _WORDS, _PHRASES, _KINDS, (*plates, (_GLUE, ("adhesive",), "new adhesive")))


def _names(joint: dict[str, Any]) -> dict[str, str | None]:
    """What each part is known by; None where it has no name."""
    glues = [str(row["name"]) for row in joint.get("adhesives") or [] if isinstance(row, dict) and row.get("name")]
    return {**{side: ((joint.get("adherends") or {}).get(side) or {}).get("name") for side in SIDES}, "adhesive": " ".join(glues) or None}


def _changed(joint: dict[str, Any], entries: list[dict[str, Any]]) -> set[str]:
    """The parts that the plan itself makes of another material, as the engine finds them, and a new adhesive's row."""
    if not entries:
        return set()
    found = {"adhesive" if part.startswith("adhesive") else part for part in joint_other_parts(joint, entries)}
    held = len(joint.get("adhesives") or [])
    new = [path for entry in entries if (path := stated_path(entry["path"])) and path[0] == "adhesives" and isinstance(path[1], int) and path[1] > held]
    return found | ({"adhesive"} if new else set())


def _missed(sentence: str, joint: dict[str, Any], entries: list[dict[str, Any]], carried: str) -> dict[str, str]:
    """The parts whose material the sentence's words may change where the plan does not, each with those words."""
    of, held, changed, out = vocabulary(joint), _names(joint), _changed(joint, entries), {}
    used = frozenset(float(entry["value"]) for entry in entries if isinstance(entry["value"], (int, float)))
    planned = " ".join(str(entry["value"]) for entry in entries if entry["path"].endswith((".name", ".library")))
    answered, given = material_words.answered_parts(), material_words.answered(entries) == "given"
    loose = []
    for one in material_words.named(sentence, tuple(held.values()), used, of):
        if len(one.name) == 1 or carried and material_words.is_named(one.name, carried) or one.name in answered:
            continue
        at = sentence.find(one.name)
        parts = one.parts or (("adhesive",) if _A_GLUE.search(one.name) and "/" not in one.name else ())
        there = one.which or _NOUN.search(sentence[:at]) is not None and not re.search(r"\binstead\b(?!\s+of)", sentence)
        if there and (any(material_words.is_named(one.name, name) for name in held.values()) or all(held[part] is None for part in ((*SIDES, "adhesive") if not parts or ONE in parts else parts))):
            continue
        if not parts or given and not one.parts:
            loose.append(one)
            continue
        if ONE in parts:  # one of the two: the one the plan changes, or either
            parts = () if changed & set(SIDES) or any(material_words.is_named(one.name, held[side]) for side in SIDES) else SIDES
        for part in parts:
            same = material_words.is_named(one.name, held[part])
            if part not in changed and (same or held[part] is None if one.lost else not same):
                out.setdefault(part, f"not {one.name}" if one.lost else one.name)
    # names said of no part: the plan's own changes are theirs, as many as there are, and any over are of what the plan leaves as it was
    loose = [one for one in loose if not material_words.is_named(one.name, planned) and not any(material_words.is_named(one.name, name) for name in held.values())]
    groups = ("adhesive" in changed) + bool(changed & set(SIDES))
    if len({one.name for one in loose}) > groups:
        for part in ("load_in", "load_out", "adhesive"):
            if part not in changed and not (part in SIDES and changed & set(SIDES)):
                out.setdefault(part, loose[-1].name)
    return out | _layup_alone(sentence, joint, entries, changed)


def _layup_alone(sentence: str, joint: dict[str, Any], entries: list[dict[str, Any]], changed: set[str]) -> dict[str, str]:
    """A layup written for a plate that is stated by its modulus, where the plan states no plies: it is another material."""
    found = _LAYUP.search(sentence)
    if not found or any(entry["path"].endswith(("layup", "library")) for entry in entries):
        return {}
    return {side: found.group() for side in SIDES if side not in changed and "modulus" in ((joint.get("adherends") or {}).get(side) or {})}


def _told_apart(sentence: str) -> str:
    """The sentence without its questions: what it says is to be done."""
    return " ".join(words for words in re.split(r"(?<=[.?!])\s+", sentence) if not words.endswith("?"))


def _left(joint: dict[str, Any], entries: list[dict[str, Any]]) -> material_words.Left:
    units = next((entry["value"] for entry in entries if entry["path"] == "units"), joint.get("units"))
    return joint_left_words({**joint, "units": units}, joint_left_behind(joint, entries)) if entries else []


def settled(entries: list[dict[str, Any]], sentence: str, joint: dict[str, Any], whole: bool, steps: list[Any], carried: str = "") -> tuple[list[dict[str, Any]], str, Doubt | None]:
    """A change's entries once it is settled what the values of the material before are worth: the entries, what the step's line says of those values, and
    the question where the engineer has to be asked first. Raises as the engine does where an entry cannot be read."""
    if whole or not joint:
        return entries, "", None
    missed = _missed(sentence, joint, entries, carried)
    called = [{"path": f"adhesives.{'all' if len(joint.get('adhesives') or []) != 1 else 1}.name" if part == "adhesive" else f"adherends.{part}.name", "value": name, "unit": None}
              for part, name in missed.items()]
    named = [*(entry for entry in entries if entry["path"] not in {one["path"] for one in called}), *called]
    left, says = _left(joint, named), _told_apart(sentence)
    only_strengths = bool(left) and all(path.endswith("strength") or re.search(r"\.F\d+[tc]?$", path) for _, _, path, _ in left)
    told = only_strengths and _STRENGTHS_KEPT.search(says) is not None or bool(left) and not missed and _REST_KEPT.search(says) is not None and not any(
        entry["path"].endswith((".name", ".library")) for entry in entries)
    asks = [step["args"].get("asks") if step.get("tool") == "answer" else None for step in steps
            if isinstance(step, dict) and step.get("tool") not in ("describe", "derive") and isinstance(step.get("args"), dict)]
    idle = only_strengths and not missed and asks and _NO_STRENGTH.issuperset(asks) and all(path.startswith("adherends.") for _, _, path, _ in left)
    if left and not told and not idle and (doubt := material_words.in_doubt(left, sentence, entries, " and ".join(dict.fromkeys(missed.values())) or None)):
        return entries, "", doubt
    kept = told or material_words.answered(entries) == "kept"
    out = [*entries, *material_words.kept(_left(joint, entries), told)] if kept else named
    stand = {path: value for values in (joint_other_parts(joint, out) if out else {}).values() for path, value in values.items()}
    units = next((entry["value"] for entry in out if entry["path"] == "units"), joint.get("units"))
    stays = material_words.stay(joint_left_words({**joint, "units": units}, stand)) if stand else ""
    return out, material_words.said(left, told) + stays, None
