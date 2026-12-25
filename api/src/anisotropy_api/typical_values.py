"""Published typical values for what a sentence leaves out (ADR-0240). A planner's rule stays: every number comes from the sentence or from a checked
source. Where the sentence itself asks for typical or published values, code takes them from one record of the material library, the material the
sentence names or, where it names only a kind ("a film adhesive"), one the model picks from the library's own list. The model never sees or writes such
a number: it names a record under a `library` path, and what is filled in is said on the step it is filled in on, as typical, with its source, page and
condition. A sentence that does not ask for them, or a material the library does not hold, is asked back about as before."""

import re
from typing import Any

from anisotropy_engine.library import cited, find_dataset, library_adhesive, library_material, list_adhesives, list_plies

ADHESIVE, PLY = "adhesive", "ply"
THICKER = "must be thinner than the plies of one step"  # the engine's words for a bond line that fills a step

_KIND = r"(?:typical|published|handbook|textbook|literature|catalog(?:ue)?|data[- ]?sheet|library|representative|generic|book)"
_VALUES = r"(?:values?|propert(?:y|ies)|numbers?|data|constants?|figures?|moduli|modulus|strengths?|stiffness(?:es)?|thickness(?:es)?|ones?|allowables?)"
_ASKED = re.compile(rf"\b{_KIND}\b(?:[\s,]+[\w/'’-]+){{0,6}}?[\s,]+{_VALUES}\b|\b{_VALUES}\b(?:\s+[\w'’-]+){{0,3}}?\s+(?:from|in|that (?:is|are))\s+(?:\w+\s+){{0,3}}?{_KIND}\b"
                    rf"|\b(?:use|assume|take|pick|choose|go with|fill in|suppose)\b(?:\s+[\w'’-]+){{0,5}}?\s+(?:is |are )?{_KIND}\b"
                    rf"|\b(?:use|assume|take|pick|choose)\s+(?:whatever|what|something|anything)\b[^.;]{{0,30}}\b{_KIND}\b", re.I)
_REFUSED = re.compile(rf"\b(?:no|not|never|without|don['’]?t|do not|avoid|instead of|rather than)\b(?:\s+[\w'’-]+){{0,4}}?\s+{_KIND}\b", re.I)


def asked(sentence: str) -> bool:
    """Whether the sentence asks for typical or published values for what it leaves out: "use typical published values for the adhesive"."""
    kept = _REFUSED.sub(" ", sentence)
    return bool(_ASKED.search(kept))


def _plain(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _shelf(kind: str) -> list[dict]:
    return list_adhesives() if kind == ADHESIVE else list_plies()


def shown() -> dict[str, Any]:
    """What the model picks from where the sentence asks for typical values: the records by id and name, and never a value of theirs."""
    return {"adhesives": _shelf(ADHESIVE), "plies": _shelf(PLY)}


def record(written: str, kind: str, sentence: str) -> tuple[str | None, str | None]:
    """The library's record a path names, by its id or its name; or why it is not taken: the sentence does not ask for published values, the library holds no
    such record, or the sentence names another product of the kind, whose values are not this one's."""
    if not asked(sentence):
        return None, "the sentence does not ask for typical or published values: a value it leaves out is asked for"
    said = _plain(written)
    held = next((row for row in _shelf(kind) if said and said in (_plain(row["id"]), _plain(row["name"]))), None)
    what = "adhesive" if kind == ADHESIVE else "ply material"
    if held is None:
        return None, f"the library holds no published values for {written or 'it'}: say so and ask for them; no value is given from memory"
    forms = {form for form in ("film", "paste") if kind == ADHESIVE and re.search(rf"\b{form}s?\b", sentence, re.I)}
    if _plain(held["name"]) in _plain(sentence) or _plain(held["id"]) in _plain(sentence):
        return held["id"], None
    other = products(sentence, kind)
    if other:
        return None, (f"the sentence names {other[0]}, and the library's {held['name']} is another {what}: say that the library holds no published values for "
                      f"{other[0]} and ask for its values, or whether {held['name']}'s may stand in for it")
    if len(forms) == 1 and (form := next(iter(forms))) not in held["form"].lower():
        return None, f"the sentence says a {form} adhesive, and {held['name']} is a {held['form'].lower()}: take a {form} of the list"
    return held["id"], None


# Words that say what a product is: the name beside "adhesive", "film", "tape", "prepreg" or "ply" is a product where it holds a number.
_NEAR = {ADHESIVE: r"(?:adhesives?|film|paste|glue|bond ?line|bonded with|epoxy paste)", PLY: r"(?:tape|prepreg|pl(?:y|ies)|laminates?|skin|carbon|graphite|glass|fabric|wet lay-?up)"}
_PRODUCT = r"(?:[A-Z][A-Za-z]*[ -])?[A-Z]{0,4}[ -]?\d{2,5}(?:[-./][\dA-Z]+)*(?![\d.]*\s*(?:mm|cm|m|in|psi|ksi|msi|gpa|mpa|pa|n|lb|lbf|%|°|deg|plies|ply|percent|f|c|k)\b)"
_SUBSTITUTE = re.compile(r"\b(?:instead of|in place of|stand(?:s|ing)? in|similar|like|closest|equivalent|comparable|substitute)\b", re.I)


def products(sentence: str, kind: str) -> list[str]:
    """The products of a kind the sentence names, by a name with a number in it beside a word of the kind ("EA 9330 paste adhesive"); none where it allows
    another in its place ("a similar one")."""
    if _SUBSTITUTE.search(sentence):
        return []
    near, found = _NEAR[kind], []
    letters = r"(?=[^\s]*[A-Za-z]|[A-Z][A-Za-z]*[ -])"
    for pattern in (rf"\b(?P<name>{letters}{_PRODUCT})\s+(?:\w+\s+){{0,2}}?(?i:{near})\b", rf"\b(?i:{near})\s*(?:,|is|was|:|\()?\s*(?P<name>{letters}{_PRODUCT})"):
        for match in re.finditer(pattern, sentence):
            name = match.group("name").strip()
            if re.search(r"[A-Za-z]", name) and name not in found:
                found.append(name)
    return found


def words(material: str, kind: str, sentence: str, used: list[str] | None = None) -> str:
    """How a step says what was filled in: whose values they are, as printed, typical and from where. `used` keeps only the values taken."""
    named = _plain(find_dataset(material)["name"]) in _plain(sentence) or _plain(material) in _plain(sentence)
    if kind == ADHESIVE:
        held = library_adhesive(material)
        items = [item for item in held.values if used is None or item.role in used]
        labels = {"shear_modulus": "shear modulus", "shear_strength": "shear strength", "thickness": "bond line as tested"}
        name, source, conditions = held.name, held.citation, held.conditions
    else:
        held, row = library_material(material), find_dataset(material)
        labels = {"nu12": "ν12", "tply": "ply thickness"}
        if used is not None and "F1t" in used and "F6" in used:  # the five strengths are said together
            used = [role for role in used if not role.startswith("F")]
            labels["strengths"] = "its five strengths"
        items = [item for item in held.values if (item.role in ("E1", "E2", "G12", "nu12", "tply") if used is None else item.role in used)]
        name, source, conditions = held.name, cited(row["source"]), row["conditions"]
    if kind == PLY and used is None and held.lamina.strengths is not None:
        labels["strengths"] = "its five strengths"
    said = lambda item: "apparent shear strength" if item.key == "tau-apparent" else labels.get(item.role, item.role)  # noqa: E731  (a lap test's, as its report names it)
    values = ", ".join(f"{said(item)} {item.source_value:g}{'' if item.source_unit == '—' else ' ' + item.source_unit}" for item in items)
    values += f", and {labels['strengths']}" if "strengths" in labels else ""
    page = items[0].printed_page or items[0].page if items else None
    stand = "" if named else f", picked from the library because no {'adhesive' if kind == ADHESIVE else 'ply material'} is named"
    return (f"Typical published values, not design values: {name}{stand}: {values} ({source}{f', p. {page}' if page else ''}). "
            f"Tested: {conditions.split('. ')[0].rstrip('.')}")


def unheld(sentence: str) -> list[str]:
    """The adhesives and plies the sentence names that the library has no record of."""
    held = [_plain(row["name"]) for kind in (ADHESIVE, PLY) for row in _shelf(kind)]
    return list(dict.fromkeys(name for kind in (ADHESIVE, PLY) for name in products(sentence, kind) if not any(_plain(name) in row or row in _plain(name) for row in held)))


_OTHER_MATERIAL = re.compile(r"\b(?:modulus|strengths?)\b", re.I)
_ON_THE_SHELF = re.compile(r"\b(?:adhesive|ply|plies|laminate)", re.I)


def none_held(question: str, missing: list[str], sentence: str) -> str:
    """The question for what is still missing. Where the sentence asked for typical values it first says which the library does not hold: a product it has
    no record of, or a metal's or a fastener's, whose values it does not carry."""
    if not asked(sentence):
        return question
    lacking = unheld(sentence)
    if lacking:
        return f"The library holds no published values for {' or '.join(lacking)}, so none is filled in. {question}"
    if any(_OTHER_MATERIAL.search(words) and not _ON_THE_SHELF.search(re.sub(r", or .*", "", words)) for words in missing):
        return f"The library's typical values are for composite plies and adhesives; it holds none for a metal or a fastener. {question}"
    return question


TYPICAL_NAME = "(typical values)"  # after a library record's name wherever a joint holds its values, so every line that names it says what they are


def filled(material: str, kind: str, path: str, stated: set[str]) -> list[dict[str, Any]]:
    """A record's values as a joint's description states them, under the row `path` ("adhesives.1"), each as printed in its own unit, leaving out what the
    sentence states itself (`stated`, the paths it has already)."""
    if kind == ADHESIVE:
        held = library_adhesive(material)
        keys = {"shear_modulus": "shear_modulus", "thickness": "thickness", "shear_strength": "shear_strength"}
    else:
        held = library_material(material)
        keys = {"tply": "ply_thickness"} | {role: role for role in ("E1", "E2", "G12", "nu12", *(("F1t", "F1c", "F2t", "F2c", "F6") if held.lamina.strengths is not None else ()))}
    out = [{"path": f"{path}.{keys[item.role]}", "value": item.source_value, "unit": None if item.source_unit == "—" else item.source_unit}
           for item in held.values if item.role in keys and f"{path}.{keys[item.role]}" not in stated]
    return out and [*([] if f"{path}.name" in stated else [{"path": f"{path}.name", "value": f"{held.name} {TYPICAL_NAME}", "unit": None}]), *out]
