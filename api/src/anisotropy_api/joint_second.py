"""A second joint in the message that states the first (ADR-0184 amendment 49): what the words say of it and no step states, so that it is asked for and never worked
with the first joint's value without a word.

The materials are read as every other change of one is, by the words that are no plain ones (`material_words.named`), so no list of materials is needed. What is told
by comparing ("half the overlap", "a thinner bond line") is read by the value it is said of. What is written as a number and used by no step is `joint_words.unused`'s.

Nothing here computes a result (ADR-0001)."""

from __future__ import annotations

import re
from typing import Any

from . import material_words
from .bolted_words import written_in
from .joint_materials import _A_GLUE, _LAYUP, SIDES, _part_of, vocabulary
from .joint_words import answer_text, told
from .material_words import ONE, Doubt

_JOINT = r"(?:laps?|joints?|splices?|ones?|designs?|versions?|variants?|specimens?|coupons?|cases?|options?|configurations?|arrangements?|assembl(?:y|ies)|bonds?(?!\s*-?lines?\b))"
_ANOTHER = re.compile(rf"\b(?:second|third|2nd|3rd|other|others|another|next|alternative|different|new|same|similar|identical|like)\s+(?:(?!(?:plate|sheet|strap|side|end|adherend)s?\b)[\w-]+\s+){{0,2}}?{_JOINT}\b", re.I)
# where the words turn from the joint described to another; one that comes too early costs nothing, for the materials are then counted
_TURNS = re.compile(rf"{_ANOTHER.pattern}|\b(?:the\s+)?same\s*,?\s+(?:but|except|with|in|made|of|glued|bonded|at|again|thing|joined)\b|\bcompar\w+|\bversus\b|\bvs\b|\binstead\b|\balternatively\b"
                    r"|\brepeat\w*|\bredo\b|\bwhat\s+(?:if|about)\b|\bhow\s+about\b|\bif\s+(?:it|they|the|both|i|we)\b|\b(?:and|or|then)\s+(?:(?:also|again|then|now|what)\s+)*(?:with|in|using|made|for)\b|\bidentical\b", re.I)

_LESS_OR_MORE = (r"(?:half|halv\w+|twice|doubl\w+(?![\s-]+(?:lap|strap|shear|cover|butt|splice))|tripl\w+|treble\w*|quarter(?:ed)?|\d+(?:\.\d+)?\s*(?:times|x|%|percent|per\s+cent)|third|thirds|higher|lower|greater|less|lesser|more|larger|smaller|bigger|reduc\w+|increas\w+|decreas\w+"
                 r"|rais\w+|lowered|cut|drop\w*|fall\w*|chang\w+|differs?|no|without|unknown|not|twofold|halfway|improv\w+|wors\w+|better|poor\w*)")
_KINDS = {  # what is said to be another, and the paths that state it
    "overlap": (rf"\b(?:overlaps?|lap\s+length|bond\s+length|length)\b", r"\.length$|\.half_length$|^steps\.count$|design\."),
    "bond line": (r"\b(?:(?:bond|glue)\s*-?lines?|(?:adhesive|glue|film|paste)(?:'s)?\s+(?:layer|thickness))\b", r"^adhesives\..*thickness$|^bondline\."),
    "thickness": (r"\b(?:thickness(?:es)?|gauge|plies)\b", r"thickness$|plies|\.layup$|^bondline\."),
    "adhesive": (r"\b(?:adhesives?|glues?|pastes?|films?)\b(?!\s+(?:layer|thickness)|'s)", r"^adhesives\.|^bondline\."),
    "stiffness": (r"\b(?:modul(?:us|i)|stiffness(?:es)?)\b", r"modulus$|\.E1$|\.G\d+$|\.library$|\.layup$"),
    "strength": (r"\bstrengths?\b", r"strength$|\.library$"),
    "plastic strain": (r"\b(?:plastic\s+(?:shear\s+)?strain|plasticity|plastic|yielding|ductility)\b", r"plastic_strain$"),
    "material": (r"\b(?:materials?|metals?|alloys?|grades?|laminates?|lay-?ups?)\b", r"modulus$|\.E1$|\.library$|\.layup$"),
    "plates": (r"\b(?:plates?|sheets?|straps?|adherends?|skins?|patch(?:es)?|doublers?)\b", r"^adherends\.|_thickness$|_plies$"),
}
_READ = {name: (re.compile(noun, re.I), re.compile(path)) for name, (noun, path) in _KINDS.items()}
_OTHER = re.compile(r"\b(?:different|another|other|new|alternative)\s+(?:[\w-]+\s+)?$", re.I)
_CHANGED = re.compile(rf"\b{_LESS_OR_MORE}(?![\w-])", re.I)
_ALONE = (  # words that say it by themselves
    (re.compile(r"\b(?:thicker|thinner|thickened|thinned)\b", re.I), re.compile(r"thickness$|plies|^bondline\.|\.layup$")),
    (re.compile(r"(?<!\bno )\b(?:longer|shorter|lengthened|shortened)\b", re.I), re.compile(r"\.length$|\.half_length$|^steps\.")),
    (re.compile(r"\b(?:linear(?:ly)?(?:\s+elastic)?\s+to\s+failure|perfectly\s+plastic|without\s+(?:any\s+)?(?:yield\w*|plastic\w*)|no\s+(?:yield\w*|plastic\w*))\b", re.I), re.compile(r"plastic_strain$")),
    (re.compile(r"\b(?:double|single)[\s-]+(?:lap|strap)\b|\bscarf(?:ed)?\b|\bstepped\b|\btaper\w*", re.I), re.compile(r"^(?:middle|doubler)$|^steps\.|half_thickness$|half_length$")),
    (re.compile(r"\b(?:hot|cold|warm)(?:er)?\b|\bpush(?:ed)?\b|\bcompress\w+", re.I), re.compile(r"^applied\.|temperature|compression|change$")),
)
_OF_THE_ANSWER = re.compile(r"\b(?:which|how\s+much|by\s+what|by\s+how|what\s+(?:is|are)\s+the\s+(?:ratio|difference)|does\s+it\s+matter)\b", re.I)  # "which one has the higher elastic limit?"
_CLAUSE = re.compile(r"(?<=[.?!;:])\s+|,\s+|\s+\b(?:and|but)\b\s+", re.I)
_LOADS = re.compile(r"\b(?:loads?|forces?|pull|limit|factor|margin|stress(?:es)?|capacity)\b", re.I)

_ASKED = "another joint than the first"
_SAME = re.compile(r"(?:yes\W+)?(?:(?:it is|it's|they are|they're|all|all of it is|everything is|its values are)\s+)?(?:the\s+)?(?:same|unchanged)(?:\s+(?:values?|as\s+(?:the\s+)?(?:first|before|in\s+the\s+first)(?:\s+(?:one|joint|lap))?))?")


def _region(message: str, described: list[dict[str, Any]]) -> tuple[int, bool]:
    """Where the words turn to another joint, and whether the joint described is told before that, all its numbers with it."""
    numbers = {float(entry["value"]) for entry in described if isinstance(entry["value"], (int, float)) and not isinstance(entry["value"], bool) and not entry.get("worked")}
    first = None
    for match in _TURNS.finditer(message):
        first = match.start() if first is None else first
        if numbers <= {one.bare for one in written_in(message[:match.start()])}:
            return match.start(), True
    return (len(message) if first is None else first), False


def _stated(steps: list[tuple[str, Any]]) -> list[tuple[str, list[dict[str, Any]]]]:
    """Each other joint that the steps work: its name and what is stated of it."""
    out: list[tuple[str, list[dict[str, Any]]]] = []
    for tool, change in steps:
        if tool == "design":
            out += [(str(one.get("name") or ""), [*(one.get("stated") or []), *change[2]]) for one in change[1]]
        elif "cases" in change:
            over = [change["against"]] if change.get("against") else []
            out += [(str(one.get("name") or ""), [*(one.get("stated") or []), *over]) for one in change["cases"] if one.get("stated") or one.get("name")]
        elif "path" in change:
            out += [("", [{"path": change["path"], **value}]) for value in change["values"] or [{"value": None}]]
    return out


def _parts(one: material_words.Named) -> tuple[str, ...]:
    return one.parts or (("adhesive",) if _A_GLUE.search(one.name) and "/" not in one.name else SIDES)


_LED = re.compile(r"(?:\b(?:in|of|from|with|using|uses?|used|is|are|be|has|have|into|to|by|than|now|but|a|an|the|another|some|both|and|or|for|versus|vs|instead)|[,:(])\s*$", re.I)
_ENDED = re.compile(r"\s*(?:$|[.,;:?!)]|(?:and|or|but|with|at|instead|now|this|for|over|then|as|on|has|have|is|are|fail|carr|take|of)\b)", re.I)
_BEARS = re.compile(rf"\s*(?:[\w-]+\s+)?(?:{_JOINT}|(?:plate|sheet|laminate|adherend|member|bar|panel|side|skin|strap|patch|doubler|stringer|adhesive|glue|paste|film|epoxy)s?)\b", re.I)


def _as_a_material(message: str, start: int, stop: int) -> bool:
    """Whether a word stands where a material's name does: before a part or a joint ("brass plates"), or led in and closed by the plain words that go with one ("in
    brass with", "is titanium."). A long statement is full of other words that are not plain: headings, symbols, places of a drawing."""
    return _BEARS.match(message, stop) is not None or _LED.search(message[:start]) is not None and _ENDED.match(message, stop) is not None


def _materials(message: str, start: int, before: bool, described: list[dict[str, Any]], joints: list[tuple[str, list[dict[str, Any]]]], table: dict[str, Any]) -> list[str]:
    """The materials the message names of another joint and no step gives a stiffness of its own, for every part they are said of."""
    of = vocabulary(table)
    used = frozenset(float(entry["value"]) for _, entries in [("", described), *joints] for entry in entries if isinstance(entry.get("value"), (int, float)))
    held = tuple(entry["value"] for entry in described if entry["path"].endswith(".name"))
    told_first, later, at = [], [], 0
    for one in material_words.named(message, held, used, of):
        if len(one.name) < 2:
            continue
        found = message.find(one.name, at)
        found = found if found >= 0 else message.find(one.name)
        at = max(at, found)
        if not (before and found < start) and not _as_a_material(message, found, found + len(one.name)):
            continue
        (told_first if before and found < start else later).append(one)
    if not before:  # the first of them are the joint's own: as many as its adherends have stiffnesses, and one adhesive
        plates = max(1, len({entry["value"] for entry in described if entry["path"].startswith("adherends.") and _part_of(entry["path"])}))
        for glue, many in ((False, plates), (True, max(1, len(table.get("adhesives") or [])))):
            own: list[str] = []
            for one in [one for one in later if ("adhesive" in _parts(one)) is glue]:
                if any(material_words.is_named(one.name, name) or material_words.is_named(name, one.name) for name in own) or len(own) < many:
                    own.append(one.name)
                    told_first.append(one)
                    later.remove(one)
    of_glue = {glue: [one.name for one in told_first if ("adhesive" in _parts(one)) is glue] + [str(name) for entry, name in ((entry, entry["value"]) for entry in described if entry["path"].endswith(".name")) if entry["path"].startswith("adhesives") is glue]
               for glue in (True, False)}
    stiff = [({part for entry in entries if (part := _part_of(str(entry["path"])))}, name) for name, entries in joints]
    out: list[str] = []
    spare = {glue: sum(bool(parts & ({"adhesive"} if glue else set(SIDES))) and not material_words.names_one(name, of) for parts, name in stiff) for glue in (True, False)}  # joints with a stiffness and no material's name
    seen: set[str] = set()
    for one in later:
        parts, glue = _parts(one), "adhesive" in _parts(one)
        own = of_glue[glue]
        if one.name.lower() in seen or one.lost:
            continue
        if any(material_words.is_named(one.name, name) for name in own) and (len({name.lower() for name in own}) == 1 or one.which or set(parts) != set(SIDES)):
            continue
        seen.add(one.name.lower())
        needs = {"adhesive"} if glue else set(SIDES) if set(SIDES) <= set(parts) else set(parts) - {ONE}
        gives = lambda have, needs=needs: needs <= have if needs else bool(have & set(SIDES))  # noqa: E731
        if any(material_words.is_named(one.name, name) and gives(have) for have, name in stiff):
            continue
        if spare[glue] and any(gives(have) for have, name in stiff if not material_words.names_one(name, of)):
            spare[glue] -= 1
            continue
        out.append(one.name)
    if (layup := _LAYUP.search(message, start)) and before and not any(entry["path"].endswith(("layup", "library")) or "plies" in entry["path"] for _, entries in joints for entry in entries):
        out.append(layup.group())
    return out


def _compared(text: str, joints: list[tuple[str, list[dict[str, Any]]]]) -> list[str]:
    """What the words say of another joint by comparing, and no step states a value of."""
    paths = [str(entry["path"]) for _, entries in joints for entry in entries]
    out = []
    for clause in _CLAUSE.split(text):
        if _OF_THE_ANSWER.search(clause):
            continue
        for word, path in _ALONE:
            if (match := word.search(clause)) and not any(path.search(one) for one in paths):
                out.append(match.group())
        for noun, path in _READ.values():
            if any(path.search(one) for one in paths):
                continue
            for match in noun.finditer(clause):
                near = [one for one in _CHANGED.finditer(clause) if (between := clause[one.end():match.start()] if one.end() <= match.start() else clause[match.end():one.start()]) is not None
                        and len(between.split()) <= 4 and not _LOADS.search(between)]
                if other := _OTHER.search(clause[:match.start()]):
                    out.append(clause[other.start():match.end()])
                    break
                if near:
                    a, b = min(near[0].start(), match.start()), max(near[0].end(), match.end())
                    out.append(clause[a:b])
                    break
    return [one for one in out if not any(one != other and one in other for other in out)]


def unheard(message: str, described: list[dict[str, Any]], table: dict[str, Any], steps: list[tuple[str, Any]], unused: list[str]) -> Doubt | None:
    """The question for what the message says of another joint than the one it `described`, and none of its `steps` states; None where they state all of it, or the
    engineer, asked, has said that it is as in the first. `unused` are the values the message writes that no step uses."""
    joints = _stated([(tool, change) for tool, change in steps if tool in ("cases", "compare", "design")])
    start, before = _region(message, described)
    if not joints and not (before and _ANOTHER.search(message, start)):
        return None
    words = [*_materials(message, start, before, described, joints, table)]
    if before:
        words += [one for one in _compared(message[start:], joints) if not any(word in one for word in words)]
        words += [one for one in unused if message.find(one) >= start and not any(one in word or word in one for word in words)]
    words = [one for one in dict.fromkeys(words) if not _SAME.fullmatch(answer_text(told(re.compile(rf"“{re.escape(one)}”.*{_ASKED}", re.S))))]
    if not words:
        return None
    said = " and ".join(f"“{one}”" for one in words[:4])
    return Doubt(f"the message says {said} of {_ASKED}, and no step states a value for it: state each value the message writes of that joint in its case, or ask for it",
                 f"You wrote {said} of {_ASKED}. What are its values there, such as the modulus and the strength of a material? Answer \"the same\" if they are the first joint's.", False)
