"""Another material in a bonded joint's change (ADR-0184 amendment 49): how its parts are called, and what a description's values of the material before are
worth, settled in one function for the planner, as `bolted_planner._settled` does for a bolted joint.

Nothing here computes a result (ADR-0001)."""

from __future__ import annotations

import re
from typing import Any

from anisotropy_engine.joint import DOUBLER, MIDDLES, describe_joint, joint_left_behind, joint_left_words, joint_other_parts, stated_path
from anisotropy_engine.joint_cases import MAX_CASES

from . import material_words
from .material_words import ONE, Doubt, Vocabulary

SIDES = ("load_in", "load_out")
_GLUE = re.compile(r"\b(?:adhesives?|glues?|glued|pastes?|films?|bond\s*lines?|glue\s*lines?|bond(?:ed|ing)?\s+(?:it\s+|them\s+)?with)\b", re.I)
_A_GLUE = re.compile(r"\b(?:epox(?:y|ies)|acrylics?|\w*acrylates?|(?:poly)?urethanes?|silicones?|sealants?|solders?|brazes?)\b", re.I)
_PLATE = r"(?:plate|sheet|laminate|adherend|member|bar|panel|side|skin|strap|patch|doubler|stringer|flange|web|half)"
_INNER, _OUTER = r"middle|inner|inside|cent(?:re|er)|central|main", r"outer|outside|straps?|covers?|cheeks?"
_UNDER, _OVER = r"skins?|panels?|parent|base|substrate|under(?:lying)?", r"doublers?|patch(?:es)?|stringers?|straps?|stiffeners?|flanges?"

_WORDS = frozenset("""
laminate laminates adherend adherends bondline bondlines bond bonds bonded bonding bond-line adhesive adhesives glue glues glued gluing glueline film films paste pastes ply plies
overlap overlaps overlapped overlapping peel peels peeled peeling land lands ledge ledges cure cured cures curing cooldown cool cools cooled cooling heat heated heating cte ctes microstrain
squeeze-out squeeze fillet fillets spew taper tapers tapered tapering scarf scarfed debond debonds debonded delaminate delamination creep creeps lag shear-lag volkersen hart-smith goland reissner
cohesive interface interfacial doubler doublers skin skins flange flanges web webs fibre fibres fiber fibers crush crushes expand expands eccentric eccentricity void voids hardest
pool pools pooled pooling laid lay lays laying layer layers stacked such die dies prep finish finishes gxy
fly flies temperature temperatures hot hotter warm warmer cold colder meant mesh meshes meshed remesh fem converge converged converges numerical numerically calculix tau_p gamma_p gamma_e g_xy nxy nx xt xc yt yc e1 e2 g12 g13 g23 nu12 t1 t2 ta tb ti to go gi ga eta lambda 2c c x g e l
""".split())
_PHRASES = (re.compile(r"\[[^\]]*\]\s*\d*[sSTt]*(?!\w)"),  # a layup: `_layup_alone` reads it
            re.compile(r"(?<![\w.])\d*\.?\d+(?:e[+-]?\d+|\s*x\s*10\s*\^?\s*[-−]?\d+)", re.I),
            re.compile(r"\bplastic\s+(?:shear\s+)?(?:strains?|zones?|regions?|parts?|ranges?|one|flow|deformation)\b|(?<![\w.])\d[tc]\b", re.I),  # "2t thick"
            re.compile(r"\b(?:joint|case|option|design|version|variant)\s+[A-Z0-9]\b"),
            re.compile(r"\b(?:solid|brick)\s+(?=(?:3-?d|fe|fem|finite|models?|elements?|mesh(?:es)?|checks?|analysis|simulations?)\b)", re.I))  # "a solid model"; "a solid laminate" is asked about
_KINDS = re.compile(r"\b(?:an?|another|into|of|as|for|use)\s+(?:(?!(?:the|our|its|this|that|these|those|each|both|either|every|your)\s)[A-Za-z][\w-]*\s+)?(films?|pastes?|laminates?)\b", re.I)  # "a film" where a paste was; "the film" is the one there is
_NOUN = re.compile(r"(?<!\bfor )(?<!\bto )(?<!\binto )\bthe\s+$", re.I)  # "the titanium at 68 GPa": the one there is
_OTHER = re.compile(r"(?:stiff|soft|strong|weak|light|heavi|hard|tough|cheap|new|bett)er\b|(?:high|low)(?:er)?[\s-](?:modulus|strength|grade)\b", re.I)  # "the stiffer alloy" is never the one there
_LAYUP = re.compile(r"\[[^\]]*\d[^\]]*\]\s*\d*[sSTt]*(?!\w)")
# the only ways an engineer says, unasked, that the values stay: the whole of a clause, so that "everything else is unknown" and "half the same strength" are asked about
_ITS = r"(?:the|its|their|all|all\s+the|both)"
_STAYS = r"(?:(?:is|are|stays?|remains?)\s+(?:the\s+same|unchanged|as\s+(?:it\s+(?:is|was)|they\s+(?:are|were)|is|before|given))|the\s+same|unchanged|as\s+(?:it\s+(?:is|was)|they\s+(?:are|were)|is|before|given)|stays?|holds?|still\s+holds?)"
_CLAUSES = re.compile(r"[.?!](?=\s|$)|[;,:]|\b(?:and|but|with)\b", re.I)
_STRENGTHS_KEPT = re.compile(rf"(?:(?:please\s+)?(?:leave|keep)\s+(?:{_ITS}\s+)?(?:same\s+)?strengths?(?:\s+{_STAYS})?|(?:do\s+not|don['’]t)\s+drop\s+{_ITS}\s+strengths?|(?:{_ITS}\s+)?strengths?\s+{_STAYS}|(?:at\s+)?(?:the\s+)?same\s+strengths?)", re.I)
_REST_KEPT = re.compile(rf"(?:(?:please\s+)?(?:leave|keep)\s+(?:everything\s+else|all\s+else|the\s+rest|the\s+others)(?:\s+{_STAYS})?|(?:everything\s+else|all\s+else|the\s+rest|the\s+others)\s+{_STAYS}"
                        r"|(?:change\s+)?nothing\s+else(?:\s+(?:changes|is\s+changed|is\s+different))?|no\s+other\s+changes?|(?:do\s+not|don['’]t)\s+change\s+anything\s+else)", re.I)
NO_STRENGTH = frozenset({"peak", "stations", "forces", "steps", "equations", "place", "outside"})  # the answers that ask no strength of an adherend


def vocabulary(joint: dict[str, Any]) -> Vocabulary:
    """How this joint's parts are called: by its adherends' own names, by where they are where the joint says it, and otherwise as one of the two."""
    word = lambda words: re.compile(rf"\b(?:{words})\b", re.I)  # noqa: E731
    side_of = lambda words: word(rf"(?:{words})(?:\s+{_PLATE}(?:e?s)?)?")  # noqa: E731  # "the left plate", "the outer plates"
    rows: list[tuple[re.Pattern[str], tuple[str, ...]]] = [(_GLUE, ("adhesive",))]
    names = {side: set(re.findall(r"[a-z0-9]{2,}", str(((joint.get("adherends") or {}).get(side) or {}).get("name") or "").lower())) for side in SIDES}
    for side, other in (SIDES, SIDES[::-1]):
        if own := sorted(names[side] - names[other] - {f"{word}s" for word in names[other]} - {"the", "of", "and", "in", "to"}):
            rows.append((side_of("|".join(map(re.escape, own))), (side,)))
        rows.append((side_of(side.replace("_", r"[\s-]")), (side,)))
    if joint.get("middle") in MIDDLES:
        rows += [(side_of(_INNER), (joint["middle"],)), (side_of(_OUTER), (next(side for side in SIDES if side != joint["middle"]),))]
    elif joint.get("doubler") == DOUBLER:
        rows += [(side_of(_OVER), ("load_out",)), (side_of(_UNDER), ("load_in",))]
    rows += [(word(rf"(?:both|each|all)\s+(?:\w+\s+)?{_PLATE}s?|{_PLATE}(?:e?s)"), SIDES), (word(rf"(?:left|right|upper|lower)(?:\s+{_PLATE})?"), (ONE,)), (word(_PLATE), (ONE,))]
    plates = tuple((pattern, parts, "new plate") for pattern, parts in rows[1:])
    return Vocabulary(tuple(rows), _WORDS, _PHRASES, _KINDS, (*plates, (_GLUE, ("adhesive",), "new adhesive")), frozenset({"adhesive"}))


STUFF = r"(?:material|metal|alloy|laminate|composite|stock|grade)"
# the words that say one adherend is of the other's material: they name none themselves
OF_THE_OTHER = re.compile(rf"\b(?:same|identical)\s+{STUFF}\b(?:\s+(?:as|to))?|\b{STUFF}\s+(?:of|as)\s+(?=the\s)|(?<=['’]s)\s+(?:own\s+)?{STUFF}\b", re.I)


def _names(joint: dict[str, Any]) -> dict[str, str | None]:
    """What each part is known by; None where it has no name."""
    glues = [str(row["name"]) for row in joint.get("adhesives") or [] if isinstance(row, dict) and row.get("name")]
    return {**{side: ((joint.get("adherends") or {}).get(side) or {}).get("name") for side in SIDES}, "adhesive": " ".join(glues) or None}


def without_names(joint: dict[str, Any]) -> dict[str, Any]:
    """The joint with no name of its parts: what one is called by where it is of another material than its name says."""
    bare = lambda part: {key: value for key, value in part.items() if key != "name"}  # noqa: E731
    return {**joint, "adherends": {side: bare(part) for side, part in joint["adherends"].items()}, "adhesives": [bare(one) for one in joint["adhesives"]]}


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
        there = not _OTHER.match(one.name) and (one.which or _NOUN.search(sentence[:at]) is not None and not re.search(r"\binstead\b(?!\s+of)", sentence))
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


def told_apart(sentence: str) -> str:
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
    left, says = _left(joint, named), told_apart(sentence)
    only_strengths = bool(left) and all(path.endswith("strength") or re.search(r"\.F\d+[tc]?$", path) for _, _, path, _ in left)
    clauses = [clause.strip() for clause in _CLAUSES.split(says)]
    told = (only_strengths and any(map(_STRENGTHS_KEPT.fullmatch, clauses)) or bool(left) and not missed and any(map(_REST_KEPT.fullmatch, clauses)) and not any(
        entry["path"].endswith((".name", ".library")) for entry in entries))
    asks = [step["args"].get("asks") if step.get("tool") == "answer" else None for step in steps
            if isinstance(step, dict) and step.get("tool") not in ("describe", "derive") and isinstance(step.get("args"), dict)]
    idle = only_strengths and not missed and asks and NO_STRENGTH.issuperset(asks) and all(path.startswith("adherends.") for _, _, path, _ in left)
    if left and not told and not idle and (doubt := material_words.in_doubt(left, sentence, entries, " and ".join(dict.fromkeys(missed.values())) or None)):
        return entries, "", doubt
    kept = told or material_words.answered(entries) == "kept"
    out = [*entries, *material_words.kept(_left(joint, entries), told)] if kept else named
    return out, material_words.said(left, told) + _what_stays(joint, out, says if out else sentence, {path for _, _, path, _ in left}), None


def _sides_spoken(joint: dict[str, Any], entries: list[dict[str, Any]], says: str) -> set[str]:
    """The parts a change speaks of, by what it states and by its words: "the plate" is the one the change states a value of, and either where it states none."""
    spoken = set()
    for entry in entries:
        table, index, key = stated_path(entry["path"]) or ("", "", "")
        spoken |= {"adhesive"} if table == "adhesives" else {str(index)} if table == "adherends" else {side for side in SIDES if table == "steps" and key.startswith(side)}
    words = material_words.parts_of(says, vocabulary(joint))
    return spoken | (words - {ONE}) | (set(SIDES) if ONE in words and not spoken & set(SIDES) else set())


def _strengths(joint: dict[str, Any], parts: set[str]) -> dict[str, Any]:
    """The strengths that the parts hold, by path."""
    out = {f"adherends.{side}.{key}": value for side in SIDES if side in parts for key, value in ((joint.get("adherends") or {}).get(side) or {}).items()}
    if "adhesive" in parts:
        out |= {f"adhesives.{n}.{key}": value for n, row in enumerate(joint.get("adhesives") or [], 1) if isinstance(row, dict) for key, value in row.items()}
    return {path: value for path, value in out.items() if path.endswith("strength") and isinstance(value, (int, float))}


def _what_stays(joint: dict[str, Any], entries: list[dict[str, Any]], says: str, told: set[str]) -> str:
    """What the step's line says stays as it was: what stands beside a new modulus, and the strengths of each part the change speaks of, where an engineer sees
    what the reading of the words has missed. `told` are the values the line says already."""
    if not entries:
        return material_words.stay(joint_left_words(joint, _strengths(joint, _sides_spoken(joint, [], says))))
    table = describe_joint(joint, [entry for entry in entries if entry["path"] == "units"], keep=True) if any(entry["path"] == "units" for entry in entries) else joint
    stand = {path: value for values in joint_other_parts(joint, entries).values() for path, value in values.items()}
    stated = {entry["path"] for entry in entries}
    stated |= {f"adhesives.{n}.{path.rpartition('.')[2]}" for path in stated if path.startswith("adhesives.all.") for n in range(1, 1 + len(joint.get("adhesives") or []))}
    count = next((entry["value"] for entry in entries if entry["path"] == "adhesives.count"), None)
    gone = set(joint_left_behind(joint, entries)) | stated | told
    stand |= {path: value for path, value in _strengths(table, _sides_spoken(joint, entries, says)).items() if path not in gone and (count is None or not path.startswith("adhesives.") or int(path.split(".")[1]) <= count)}
    return material_words.stay(joint_left_words(table, stand)) if stand else ""


# --------------------------------------------------------------------------------------------------------------- materials set side by side

_STIFF = re.compile(r"(?:modulus|\.E1|\.layup|\.library)$")  # what makes a case's part another material


def _part_of(path: str) -> str | None:
    """The part whose stiffness a comparison varies."""
    if not _STIFF.search(path) or not (found := stated_path(path)):
        return None
    table, index, key = found
    return "adhesive" if table == "adhesives" else str(index) if table == "adherends" else next((side for side in SIDES if table == "steps" and key.startswith(side)), None)


def _named_of(words: str, part: str, joint: dict[str, Any], used: frozenset[float]) -> list[str]:
    """The materials that words may name for one part, each once."""
    held, out = _names(joint), []
    for one in material_words.named(words, tuple(held.values()), used, vocabulary(joint)):
        near = one.parts or (("adhesive",) if _A_GLUE.search(one.name) else (part,))
        if len(one.name) > 1 and (part in near or ONE in near and part in SIDES) and one.name.lower() not in {name.lower() for name in out}:
            out.append(one.name)
    return out


def _materials_compared(path: str, values: list[Any], quote: str, sentence: str, joint: dict[str, Any], steps: list[Any]) -> list[str]:
    """The materials that a comparison of a stiffness names for the part it varies; none where it varies the stiffness of the one there is. They are read in the
    comparison's own words, and in the whole sentence where they say none and the plan changes nothing besides."""
    if (part := _part_of(path)) is None:
        return []
    described = [step for step in steps if isinstance(step, dict) and step.get("tool") == "describe" and isinstance(step.get("args"), dict)]
    stated = [entry for step in described for entry in step["args"].get("stated") or [] if isinstance(entry, dict)]
    joint = {} if any(step["args"].get("whole") is True for step in described) else joint
    own = next((str(entry.get("value")) for entry in stated if str(entry.get("path")).endswith(".name") and _named_part(str(entry["path"])) == part), _names(joint)[part])
    used = frozenset(float(value) for value in values if isinstance(value, (int, float)))
    if names := _named_of(quote, part, joint, used) or (_named_of(sentence, part, joint, used) if not described else []):
        there = own is None and _NOUN.search(quote[:max(quote.find(names[0]), 0)]) is not None and not re.search(r"\binstead\b(?!\s+of)", quote)
        if len(names) == 1 and (there or material_words.is_named(names[0], own)):
            return []
    return names


def _named_part(path: str) -> str | None:
    table, index, _ = stated_path(path) or ("", "", "")
    return "adhesive" if table == "adhesives" else str(index) if table == "adherends" else None


def as_materials(change: dict[str, Any], quote: str, sentence: str, joint: dict[str, Any], steps: list[Any]) -> tuple[dict[str, Any] | None, str | None]:
    """A comparison of one part's stiffness that is one of materials, as joints side by side, each of which leaves out what was given for the material there was,
    beside the joint as described; or why it is refused. Neither for a stiffness varied on its own: that part keeps its strengths."""
    if not change["values"] or not _materials_compared(change["path"], [value["value"] for value in change["values"]], quote, sentence, joint, steps):
        return None, None
    if len(change["values"]) > MAX_CASES:
        return None, f"at most {MAX_CASES} materials are set side by side at once"
    return {"action": "cases", "cases": [{"name": None, "stated": [{"path": change["path"], **value}]} for value in change["values"]], "against": None, "asks": change["asks"],
            "of": {"path": change["path"], "values": change["values"], "beside": len(change["values"]) < MAX_CASES, "materials": True}}, None


def strengths_of_a_comparison(change: dict[str, Any], joint: dict[str, Any]) -> str:
    """What a comparison's line says where a stiffness is varied on its own: the strengths it is worked with."""
    part = _part_of(change["path"])
    return material_words.stay(joint_left_words(joint, stand)) if part and (stand := _strengths(joint, {part})) else ""


def _number(value: Any) -> float | None:
    return float(value) if re.fullmatch(r"\d+(?:\.\d+)?", str(value or "").strip()) else None


def _own_names(words: str, stated: set[str], joint: dict[str, Any]) -> list[str]:
    """The materials a case's name gives to parts whose stiffness it states: "brass inner plate at 100 GPa and a steel outer plate" with one modulus has the
    brass alone, and the steel, which would be worked with what the plate before it had, is asked about. None of one part's names where they are more than its materials."""
    out, near = [], {True: stated & {"adhesive"}, False: stated & set(SIDES)}
    glue = lambda one: "adhesive" in one.parts or not one.parts and _A_GLUE.search(one.name) is not None  # noqa: E731
    found = [one for one in material_words.named(words, tuple(_names(joint).values()), frozenset(), vocabulary(joint)) if len(one.name) > 1]
    for kind, parts in near.items():
        own = [one for one in found if glue(one) is kind and (kind or set(one.parts) <= {*parts, ONE})]
        out += [one.name for one in own] if len({one.name.lower() for one in own}) <= len(parts) else []
    return out


def carried(steps: list[Any], sentence: str, joint: dict[str, Any]) -> str:
    """The materials that a comparison, joints side by side or a design's options have as their own, each with its stiffness: they are no change of the joint as
    it stands. One that a case names and states no stiffness of is not among them, whatever else it states, so it is asked about."""
    out: list[str] = []
    for step in steps:
        args = step.get("args") if isinstance(step, dict) else None
        if not isinstance(args, dict) or step.get("tool") not in ("compare", "cases", "design"):
            continue
        quote, stated = str(step.get("quote") or ""), [entry for entry in args.get("stated") or [] if isinstance(entry, dict)]
        if step["tool"] == "compare":
            if values := [number for entry in stated if (number := _number(entry.get("value"))) is not None]:
                names = _materials_compared(str(stated[0].get("path") or ""), values, quote, sentence, joint, steps)
                out += names if len(names) <= len(values) else []
            continue
        cases = [case for case in args.get("cases") or [] if isinstance(case, dict)]
        rows = [[entry for entry in case.get("stated") or [] if isinstance(entry, dict)] for case in cases]
        own = [{part for entry in row if (part := _part_of(str(entry.get("path") or "")))} for row in rows]
        out += [name for case, parts in zip(cases, own, strict=True) if parts and case.get("name") for name in _own_names(str(case["name"]), parts, joint)]
        if unnamed := [parts for case, parts in zip(cases, own, strict=True) if parts and not case.get("name")]:
            used = frozenset(number for row in rows for entry in row if (number := _number(entry.get("value"))) is not None)
            names = [name for part in sorted(set().union(*unnamed)) for name in _named_of(quote, part, joint, used) if not material_words.is_named(name, " ".join(out))]
            out += names if len(set(names)) <= len(unnamed) else []
    return " ".join(out)


def _base_names(words: str, table: dict[str, Any], part: str) -> list[str]:
    """What a part of the joint as described is of: its own name, or the first materials its description's words name, as many as its adherends' stiffnesses."""
    if own := _names(table)[part]:
        return [own]
    many = 1 if part == "adhesive" else len({((table.get("adherends") or {}).get(side) or {}).get("modulus") for side in SIDES})
    return _named_of(words, part, table, frozenset())[:many]


def with_own_values(cases: list[dict[str, Any]], quote: str, words: str, table: dict[str, Any]) -> tuple[list[dict[str, Any]], str | None]:
    """The cases of a joint stated in the same sentence, or a design's options, where one that is named as another material and states no stiffness of it gets
    that name as its part's: what the material described had is not its, whichever of its own values it states. `quote` are the step's words and `words` the
    description's. Or why they cannot be told apart."""
    def others(one: material_words.Named, row: list[dict[str, Any]]) -> list[str]:
        touched = {side for entry in row for side in SIDES if side in str(entry["path"])}
        parts = one.parts or (("adhesive",) if _A_GLUE.search(one.name) else (ONE,))
        near = (touched & set(SIDES) or set(SIDES)) if ONE in parts else parts
        return [part for part in near if len(one.name) > 1 and not any(material_words.is_named(one.name, name) for name in _base_names(words, table, part))]

    of, held = vocabulary(table), tuple(_names(table).values())
    unnamed = [case for case in cases if case["stated"] and not (case.get("name") and material_words.names_one(str(case["name"]), of))]
    said_of = [one for one in material_words.named(quote, held, frozenset(float(entry["value"]) for case in cases for entry in case["stated"] if isinstance(entry["value"], (int, float))), of)
               if not any(material_words.is_named(one.name, case.get("name")) for case in cases)]
    out = []
    for case in cases:
        stiff = {part for entry in case["stated"] if (part := _part_of(entry["path"]))}
        found = material_words.named(OF_THE_OTHER.sub(" ", str(case["name"])), held, frozenset(), of) if case not in unnamed and case.get("name") else said_of if case in unnamed else []
        spoken = {part for entry in case["stated"] for part in (*SIDES, "adhesive") if part in str(entry["path"])}  # a case without a name is of the material the sentence names where it states a value of that part
        new = [(part, one.name) for one in found for part in others(one, case["stated"]) if part not in stiff and (case not in unnamed or part in spoken)]
        if new and case in unnamed and len(unnamed) > 1:
            return cases, f"name each case by its material: the sentence speaks of {new[0][1]}, and no case says that it is of it"
        names = {f"adhesives.{'all' if len(table.get('adhesives') or []) != 1 else 1}.name" if part == "adhesive" else f"adherends.{part}.name": name for part, name in reversed(new)}
        out.append({**case, "stated": [*case["stated"], *({"path": path, "value": name, "unit": None} for path, name in names.items() if path not in {entry["path"] for entry in case["stated"]})]})
    return out, None


def sketched(entries: list[dict[str, Any]]) -> dict[str, Any]:
    """The adherends' values as written, the adhesive's name and the kind of joint that a description's entries state, for one whose bond is still open and makes no joint yet."""
    out: dict[str, Any] = {"adherends": {}, "adhesives": [{}]}
    for entry in entries:
        table, index, key = stated_path(entry["path"]) or ("", "", "")
        if table == "adherends":
            for side in SIDES if index == "all" else (str(index),):
                out["adherends"].setdefault(side, {})[key] = entry["value"]
        elif table == "adhesives" and key == "name":
            out["adhesives"][0]["name"] = entry["value"]
        elif entry["path"] in ("middle", "doubler"):
            out[entry["path"]] = entry["value"]
    return out
