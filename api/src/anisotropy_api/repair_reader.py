"""The reading of a whole repair message, shown before anything is worked (ADR-0254). An engineer writes the repair in their own words, once: one
call to the model copies what the words say into a form, each value with the words it came from, and the questions in the order they are asked.
Code does the rest. It holds the form to the message (`reading_core.Reading`), decides the kind of repair from what the words say of the patch and
the cut, converts the units, and lets `repair_setup.py` work out what the engine needs and what is missing for the questions asked.

The three kinds it sets up are a patch bonded on top, a patch set flush in a stepped cut, and a flush scarf. Anything else (a bolted patch, a joint)
is no repair of this form, and the page goes on as it did. No wording is matched here: a new way to say a thing needs no new pattern.
"""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

from anisotropy_engine.library import list_adhesives, list_plies

from . import reading_core, specialists, typical_values
from .layup_code import NotACode, Stack, expanded, same_code
from .planner import Checked, Planned
from .planner_kinds import _step
from .reading_core import TAPE, WHY, WHY_WORDS, WOVEN, Quantity, Reading, _many, _of, _one, _plain, _stack_words, left_over, library_named
from .repair_setup import ASKS, KIND_WORDS, answers, field_of, plan
from .statement_words import number, says, writes

SCHEMA = "anisotropy.repair-reading.v1"
AGENT, CALL = "reader", "repair"
FIELDS = ("kind", "laminate", "damage", "taper", "patch", "cover", "glue", "loads", "asks", "units")
SHOWN = {"kind": "Repair", "laminate": "Laminate", "damage": "Damage", "taper": "Steps or slope", "patch": "Patch", "cover": "Cover plies", "glue": "Glue", "loads": "Load",
         "asks": "Asked", "units": "Units"}
ABOUT = ("repair", "bonded_joint", "bolted", "other")
MEMBERS = ("laminate", "patch", "cover", "both")
OF = (*MEMBERS, "glue", "damage", "taper", "panel", "load", "other")
LENGTHS = ("thickness", "ply_thickness", "diameter", "radius", "depth", "step_length", "taper_length", "length_per_ply", "outer_diameter", "first_overlap", "whole_overlap", "overlap",
           "width", "length")
STRESSES = ("E1", "E2", "G12", "E3", "G13", "G23", "E", "Xt", "Xc", "Yt", "Yc", "S", "strength", "compressive_strength", "shear_modulus", "shear_strength", "peel_strength")
PLAIN = ("nu12", "nu13", "nu23", "nu", "plies", "plies_removed", "steps", "plies_per_step", "slope", "safety", "load_share")
STRAINS = ("plastic_strain", "total_strain")
LOADS = ("force_per_width", "force", "stress", "strain")
DEGREES = ("cure", "service", "change")
WHAT = (*LENGTHS, *STRESSES, *PLAIN, *STRAINS, "angle", "alpha1", "alpha2", "alpha", *(f"load_{name}" for name in LOADS), *DEGREES, "energy", "material", "layup", "other")
MEASURES = {**dict.fromkeys(LENGTHS, "length"), **dict.fromkeys(STRESSES, "pressure"), "load_force_per_width": "force_per_length", "load_force": "force", "load_stress": "pressure",
            "load_strain": "share", **dict.fromkeys(DEGREES, "temperature")}
COUNTS = ("plies", "plies_removed", "steps", "plies_per_step")
WORDS_OF = {"both": "laminate and patch", "taper": "", "cover": "cover plies", "other": ""}
EXPANSIONS = ("alpha", "alpha1", "alpha2")
NAMES = {"first_overlap": "reach of its shortest plies past the hole's edge", "whole_overlap": "reach of its longest plies past the hole's edge", "overlap": "reach past the hole's edge",
         "outer_diameter": "width across", "taper_length": "length of the slope", "length_per_ply": "length for each ply", "step_length": "step length", "plies_per_step": "plies in each step",
         "plies_removed": "plies removed", "steps": "steps", "slope": "slope", "safety": "factor of safety", "load_force_per_width": "for each unit of width", "load_force": "in all",
         "load_share": "share of the load", "load_stress": "as a stress", "load_strain": "as a strain", "cure": "cure temperature", "service": "temperature in use", "change": "temperature change", "nu": "Poisson's ratio",
         "alpha": "thermal expansion along the load", "alpha1": "thermal expansion along the fibres", "alpha2": "thermal expansion across the fibres", "nu12": "ν12", "nu13": "ν13", "nu23": "ν23", "E": "Young's modulus", "ply_thickness": "ply thickness", "plies": "number of plies"}
GIVEN = ("words", "elsewhere", "name_only", "not_given")
SAME = ("none", "material", "layup", "thickness", "material_and_thickness", "all")
SENSES = ("tension", "compression", "shear", "bending", "not_said")
FIND = ("none", "scarf", "step_length", "overlap", "cover_overlap", "bondline", "steps", "other")
KIND_OPTIONS = {"steps": ("external", "flush"), "slope": ("external", "scarf"), "not_said": ("external", "flush", "scarf")}
NOT_THIS = "The message is not about a bonded repair of a laminate, so there is no repair to read."


# ----------------------------------------------------------------------------------------------- what the model answers

def schema() -> dict[str, Any]:
    """The reading as the model gives it (structured outputs): no optional parameter and no union, an empty string for what is not said."""
    text = {"type": "string"}

    def said(*names: str) -> dict[str, Any]:
        return _of(**{"is": _one((*names, "not_said")), "quote": text})

    value = _of(of=_one(OF), what=_one(WHAT), value=text, to=text, unit=text, also_value=text, also_unit=text,
                times_of=_one(("none", "laminate_thickness", "damage_diameter", "ply_thickness")), lowered=_one(("no", "by", "to")), only_for=text, quote=text)
    member = _of(of=_one((*MEMBERS, "glue")), name=text, given=_one(GIVEN), same=_one(SAME), typical=_one(("asked", "no")), typical_quote=text, form=_one(("film", "paste", "not_said")), quote=text)
    layup = _of(of=_one(MEMBERS), form=_one(("code", "list", "class")), written=text, code=text, plies=_many(_of(angle=text, material=text)),
                first=_one(("bottom", "top", "not_said")), first_quote=text, count=text, count_quote=text)
    ask = _of(what=_one(ASKS), find=_one(FIND), changed=_many({**value, "properties": {**value["properties"], "option": text}, "required": [*value["required"], "option"]}), quote=text)
    return _of(about=_one(ABOUT), part=text, place=said("on_top", "cut_in"), cut=said("steps", "slope"), held=said("bonded", "bolted", "both"), sides=said("one", "both"),
               core=said("sandwich", "solid"), shape=said("round", "strip", "other"), through=said("through", "part"), zero=said("load", "across_load", "other"), sense=_of(**{"is": _one(SENSES), "quote": text}),
               steps_from=said("inside", "outside"), load_on=said("this_part", "two_equal", "shared"), members=_many(member), layups=_many(layup), values=_many(value), asks=_many(ask), aside=_many(text),
               elsewhere=_many(_of(field=_one(FIELDS), what=text, quote=text)), doubts=_many(_of(field=_one(FIELDS), quote=text, why=_one(WHY), other=text)))


# ----------------------------------------------------------------------------------------------- the reading an engineer is shown

def _field(of: str) -> str:
    return {"both": "laminate", "panel": "damage", "load": "loads", "other": "loads"}.get(of, of)


# a size said of a thing under a name the setup has another word for: read so, it is not asked for again
_ALSO = {("damage", "width"): "damage.diameter", ("damage", "outer_diameter"): "damage.diameter", ("taper", "diameter"): "damage.diameter", ("taper", "radius"): "damage.radius",
         ("patch", "diameter"): "patch.outer_diameter", ("patch", "length"): "patch.outer_diameter", ("patch", "width"): "patch.outer_diameter", ("taper", "length"): "taper.taper_length",
         ("taper", "thickness"): "taper.depth", ("damage", "thickness"): "taper.depth", ("panel", "thickness"): "laminate.thickness", ("panel", "ply_thickness"): "laminate.ply_thickness", ("panel", "plies"): "laminate.plies",
         ("taper", "plies"): "taper.plies_removed", ("damage", "plies"): "taper.plies_removed", ("laminate", "width"): "panel.width", ("laminate", "length"): "panel.length",
         ("glue", "strength"): "glue.shear_strength", ("glue", "S"): "glue.shear_strength", ("glue", "G12"): "glue.shear_modulus", ("glue", "nu12"): "glue.nu", ("glue", "ply_thickness"): "glue.thickness",
         ("panel", "E"): "laminate.E", ("panel", "strength"): "laminate.strength", ("panel", "nu"): "laminate.nu"}


def _key(of: str, what: str) -> str:
    """Where a value stands in the setup: a load's and the cut's by their own names, whatever they are said of."""
    if (of, what) in _ALSO:
        return _ALSO[of, what]
    if what.startswith("load_"):
        return f"load.{what[5:]}"
    if what in (*DEGREES, "safety"):
        return f"load.{what}"
    if what in ("steps", "plies_per_step", "step_length", "slope", "angle", "taper_length", "length_per_ply", "plies_removed"):
        return f"taper.{what}"
    if what in ("first_overlap", "whole_overlap", "overlap") and of != "cover":
        return f"patch.{what}"
    if what == "depth":
        return "taper.depth"
    if what in ("shear_modulus", "shear_strength", "peel_strength", *STRAINS):
        return f"glue.{what}"
    if what == "outer_diameter":
        return "patch.outer_diameter"
    if what == "width" and of == "load":
        return "load.width"
    return f"{of}.{what}"


class _Judge(Reading):
    """One pass over a repair's reading: every value filled, checked and flagged, and the repair it makes."""

    def __init__(self, raw: dict[str, Any], statement: str, choices: dict[str, str] | None = None):
        super().__init__(raw, statement, FIELDS, choices)
        self.said: dict[str, Any] = {"kind": None, "units": "mm-MPa", "values": {}, "layups": {}, "library": {}, "names": {}, "same": {}, "lowered": [], "choices": self.choices,
                                     "through": None, "across": False, "sense": None, "shape": None, "cut": raw["cut"]["is"], "steps_from": raw["steps_from"]["is"]}
        self.asked: list[dict[str, Any]] = []
        self.taken: list[tuple[str, str]] = []
        self.whole: list[str] = []
        self.typical: list[str] = []

    def run(self) -> None:
        self.quoted(self.raw["part"], "part", needed=False)
        for name in ("values", "members", "layups", "shared", "words", "kind", "asks", "marks", "units", "unused", "work"):
            getattr(self, f"_{name}")()

    def fact(self, name: str) -> str:
        """A thing the words say of the repair, held to its quote."""
        entry = self.raw[name]
        if entry["is"] != "not_said":
            self.quoted(entry["quote"], name.replace("_", " "))
        return entry["is"]

    # ---- values

    def _values(self) -> None:
        held: dict[str, list[tuple[Decimal, dict[str, Any], str]]] = {}
        for entry in self.raw["values"]:
            self.about = "taper" if _key(entry["of"], entry["what"]).startswith("taper.") else _field(entry["of"])
            got = self._value(entry)
            if got is None:
                continue
            key, si, text = got
            if entry["lowered"] != "no":
                self.said["lowered"].append([key, str(si)])
                continue
            held.setdefault(key, []).append((si, entry, text))
        for key, many in held.items():
            self.about = "taper" if key.startswith("taper.") else _field(key.split(".")[0])
            shown = self.shown[self.about]
            sizes = list(dict.fromkeys(si for si, _, _ in many))
            if key == "taper.step_length" and len(many) > 1 and self._each_step(many):
                self.said["values"][key] = [str(si) for si, _, _ in many]
                shown.line(f"Step lengths in the order given: {', '.join(text for _, _, text in many)}")
                if self.said["steps_from"] == "not_said" and len(sizes) > 1:
                    pick = self.choices.get("steps_from")
                    if pick in ("inside", "outside"):
                        self.said["steps_from"] = pick
                    else:
                        shown.flag("steps_from", "The steps have lengths of their own. Is the first one listed at the outside of the repair, or next to the damage?", key="steps_from",
                                   options=[("outside", "At the outside"), ("inside", "Next to the damage")])
                continue
            if len(sizes) > 1 and max(sizes) - min(sizes) > abs(max(sizes, key=abs)) * Decimal("0.03"):
                pick = self.choices.get(key, "")
                if pick.isdigit() and int(pick) < len(many):
                    many = [many[int(pick)]]
                    shown.line(f"Set up with {many[0][2]}")
                else:
                    shown.flag("several", f"The words give more than one {NAMES.get(many[0][1]['what'], many[0][1]['what'].replace('_', ' '))}: {', '.join(text for _, _, text in many)}. "
                               "Which one should I set up?", key=key, options=[(str(n), text) for n, (_, _, text) in enumerate(many)])
            self.said["values"][key] = [str(many[0][0])]

    def _each_step(self, many: list[tuple[Decimal, dict[str, Any], str]]) -> bool:
        """Whether several step lengths are one for each step: said to be of a step each, or as many as the steps or the ledges between them."""
        held = {e["what"]: number(e["value"]) for e in self.raw["values"] if e["what"] in ("steps", "plies_removed", "plies_per_step", "plies")}
        counted = next((number(e["count"]) for e in self.raw["layups"] if e["of"] in ("laminate", "both") and e["count"].strip()), None)
        plies = held.get("plies_removed") or (held.get("plies") or counted if self.raw["through"]["is"] == "through" else None)
        steps = held.get("steps") or (plies / held["plies_per_step"] if plies and held.get("plies_per_step") else None)
        return self.said["steps_from"] != "not_said" or all(entry["only_for"].strip() for _, entry, _ in many) or steps is not None and len(many) in (steps, steps - 1)

    def _value(self, entry: dict[str, Any], case_of: bool = False) -> tuple[str, Decimal, str] | None:
        """One value checked against the words: where it stands, its size in SI and how it is written; None where it cannot stand."""
        what, of = entry["what"], entry["of"]
        if what in ("material", "layup"):
            self.refuse(f"{what} is a value only under what a question changes; a {what} goes under {'members' if what == 'material' else 'layups'}")
            return None
        name = f"{WORDS_OF.get(of, of)} {NAMES.get(what, what.replace('_', ' '))}".strip()
        if of == "cover":  # a cover ply runs on from the edge of the widest cut, not from the hole's
            name = name.replace("the hole's edge", "the cut's edge")
        self.quoted(entry["quote"], f"the {name}")
        if entry["value"].strip() and entry["quote"].strip() and not writes(entry["quote"], entry["value"].strip()):
            self.refuse(f"the {name}: its quote {entry['quote']!r} does not hold the number {entry['value']}; quote the words with the number in them")
        loose = entry["times_of"] != "none" or entry["lowered"] != "no"
        got = self.quantity(entry, name, self.about, None if loose else MEASURES.get(what))
        if got is None:
            return None
        self.taken += [(entry["value"], entry["unit"]), (entry["to"], entry["unit"]), (entry["also_value"], entry["also_unit"])]
        shown, key = self.shown[self.about], _key(of, what)
        if got.to is not None and not case_of:
            pick = self.choices.get(f"{key}.range")
            if pick in ("low", "high"):
                got = got if pick == "low" else Quantity(f"{entry['to']} {entry['unit']}".strip(), got.to, got.unit, got.known)
                shown.line(f"Set up with {got.text}")
            else:
                shown.flag("several", f"The {name} runs from {entry['value']} to {f"{entry['to']} {entry['unit']}".strip()}. Which value should I set up?", key=f"{key}.range",
                           options=[("low", f"{entry['value']} {entry['unit']}".strip()), ("high", f"{entry['to']} {entry['unit']}".strip())])
        si = self._size(got, entry, name)
        text = got.text
        if si is None:
            if what in ("energy", "other"):
                shown.line(f"{name.capitalize()} {got.text}", entry["quote"])
            return None
        if entry["lowered"] != "no":
            text = f"{'lowered by' if entry['lowered'] == 'by' else 'taken at'} {got.text}"
            si = 1 - si if entry["lowered"] == "by" else si
        elif loose:
            text = f"{got.text} times the {entry['times_of'].replace('_', ' ')}"
        if not case_of:
            also = f" ({entry['also_value']} {entry['also_unit']})" if entry["also_value"].strip() else ""
            shown.line(f"{name[:1].upper()}{name[1:]}: {text}{also}", entry["quote"])
        return key, si, text

    def _size(self, got: Quantity, entry: dict[str, Any], name: str) -> Decimal | None:
        what, value = entry["what"], got.value
        share = got.known is not None and got.known.measures == "share"
        if entry["lowered"] != "no":
            return value * got.known.si if share else value if value <= 1 else None
        if entry["times_of"] != "none":
            base = self._base(entry["times_of"])
            if base is None:
                self.shown[self.about].flag("times_what", f"The {name} is given as {got.text} times the {entry['times_of'].replace('_', ' ')}, which I cannot tell from the words. What is it?", "missing")
                return None
            return value * (got.known.si if share else 1) * base
        if what == "load_share":
            size = value * got.known.si if share else value
            if not 0 < size <= 1:
                self.refuse(f"the {name} is a part of the whole, above none and at most all of it, not {entry['value']}")
                return None
            return size
        if what in COUNTS:
            if value != int(value) or value < 1:
                self.refuse(f"the {name} is a whole number, not {entry['value']}")
                return None
            return value
        if what == "slope":  # the run over the rise, whichever way up it is written
            if value <= 0:
                self.refuse(f"the {name} is above zero")
                return None
            self.taken.append(("1", ""))  # the one it is the run of
            return 1 / value if value < 1 else value
        if what in PLAIN or what == "angle":
            return value
        if what in STRAINS:
            return value * got.known.si if share else value
        if what == "load_strain" and got.known is None and not entry["unit"].strip():
            return value
        if what in ("cure", "service"):
            if got.known is None:
                return None
            if got.known.system == "US":
                return (value - 32) * 5 / 9
            return value - Decimal("273.15") if re.fullmatch(r"\s*(?:deg\w*\s*)?k(?:elvin)?\s*", entry["unit"], re.I) else value
        if what in EXPANSIONS:
            size = per_degree(value, entry["unit"])
            if size is None:
                self.shown[self.about].flag("expansion_unit", f"The {name} is written {got.text}, and I cannot tell what it is for each degree. What is it, such as 23e-6 per °C?", "missing")
            return size
        wanted = MEASURES.get(what)
        if wanted is None:
            return None
        if got.known is None:
            if not entry["unit"].strip():
                self.unitless.append(name)
            return None
        return got.si if got.known.measures == wanted else None

    def _base(self, of: str) -> Decimal | None:
        """A size another one is given as a multiple of, from the values the words state outright."""
        stated = {(e["of"], e["what"]): e for e in self.raw["values"] if e["times_of"] == "none" and e["lowered"] == "no"}
        ways = {"laminate_thickness": (("laminate", "thickness"), ("both", "thickness")), "damage_diameter": (("damage", "diameter"),),
                "ply_thickness": (("laminate", "ply_thickness"), ("both", "ply_thickness"), ("patch", "ply_thickness"))}[of]
        for way in ways:
            if (entry := stated.get(way)) and (size := number(entry["value"])) is not None and (known := reading_core.unit(entry["unit"])) is not None:
                return size * known.si
        if of == "laminate_thickness" and (ply := self._base("ply_thickness")) is not None:
            for entry in self.raw["layups"]:
                if entry["of"] in ("laminate", "both") and entry["form"] != "class":
                    try:
                        return ply * (len(entry["plies"]) if entry["form"] == "list" else len(expanded(entry["code"]).plies))
                    except NotACode:
                        return None
        return None

    # ---- the members and their plies

    def _members(self) -> None:
        for entry in self.raw["members"]:
            of = entry["of"]
            self.about = _field(of)
            shown, name = self.shown[self.about], entry["name"].strip()
            self.quoted(entry["quote"], f"the {WORDS_OF.get(of, of)}'s material", needed=bool(name) or entry["same"] != "none")
            if name:
                self.quoted(name, f"the name of the {WORDS_OF.get(of, of)}'s material")
                self.said["names"][of] = name
                self.whole.append(name)
            if entry["same"] != "none" and of in ("laminate", "patch", "cover"):
                whose, other = ("patch", "patch") if of == "laminate" else (of, "laminate")  # said of either, it is so of both
                held = self.said["same"].setdefault(whose, {"material": False, "layup": False, "thickness": False})
                held |= {name: True for name, where in (("material", ("material", "material_and_thickness", "all")), ("layup", ("layup", "all")), ("thickness", ("thickness", "material_and_thickness", "all"))) if entry["same"] in where}
                shown.line(f"The {other}'s {({'material_and_thickness': 'material and thickness', 'all': 'material and plies'}).get(entry['same'], entry['same'])}".replace("'s layup", "'s plies"), entry["quote"])
            asked = entry["typical"] == "asked"
            if asked:
                self.quoted(entry["typical_quote"], f"the words that ask for published values for the {WORDS_OF.get(of, of)}")
                self.whole.append(entry["typical_quote"])
            if name:
                shown.line(f"{name}", entry["quote"])
            if entry["given"] == "elsewhere":
                shown.flag("elsewhere", f"The values of the {WORDS_OF.get(of, of)} are said to be somewhere else. What are they?", "missing")
            elif of == "glue":
                self._library_glue(entry, name, asked)
            elif name or asked:
                self._library_ply(entry, of, name, asked)

    def _stated(self, of: str) -> bool:
        """Whether the words state a member's own constants, so that its name stands for nothing more."""
        roles = ("shear_modulus", "E") if of == "glue" else ("E1", "E")
        return any(f"{of}.{role}" in self.said["values"] or of in ("laminate", "patch") and f"both.{role}" in self.said["values"] for role in roles)

    def _library_ply(self, entry: dict[str, Any], of: str, name: str, asked: bool) -> None:
        if self._stated(of):
            return
        words = f"{name} {entry['quote']}"
        rows = []
        if name:
            woven, tape = bool(WOVEN.search(words)), bool(TAPE.search(words))
            rows = [(row["Id"], row["Name"]) for row in (library_named(name, both=woven) if woven == tape else library_named(name, woven))]
        elif asked:
            rows = [(row["id"], row["name"]) for row in list_plies()]
        self._pick(of, rows, name, asked, "ply material", ask=False)

    def _library_glue(self, entry: dict[str, Any], name: str, asked: bool) -> None:
        has = {role for role in ("shear_modulus", "shear_strength", "thickness") if f"glue.{role}" in self.said["values"]}
        if len(has) == 3 or self._stated("glue") and not asked:
            return
        def bare(text: str) -> str:
            return re.sub(r"[^a-z0-9]", "", text.lower())
        rows = [(row["id"], row["name"]) for row in list_adhesives() if name and (bare(row["name"]) in bare(name) or len(bare(name)) > 3 and bare(name) in bare(row["name"]))]
        longest = max((len(bare(row[1])) for row in rows if bare(row[1]) in bare(name)), default=0)
        rows = [row for row in rows if len(bare(row[1])) == longest and bare(row[1]) in bare(name)] or rows  # the record whose whole name is written, before one it only begins like
        if not name and asked:
            rows = [(row["id"], row["name"]) for row in list_adhesives() if entry["form"] == "not_said" or entry["form"] in row["form"].lower()]
        self._pick("glue", rows, name, asked, "adhesive", ask=not asked)

    def _pick(self, of: str, rows: list[tuple[str, str]], name: str, asked: bool, what: str, ask: bool) -> None:
        """The library's record for a member: the one the words name, or the engineer's own pick of those that fit; never one chosen for them."""
        shown, key = self.shown[self.about], f"{of}_record"
        rows = [row for row in rows if row[0] == self.choices.get(key)] or rows
        if not rows:
            if asked:
                shown.flag("not_in_library", f"The library holds no published values for {name or 'it'}, so none are filled in.", "missing")
            return
        if len(rows) == 1 and (not ask or self.choices.get(key)):
            self.said["library"][of] = rows[0][0]
            self.typical.append(of)
            shown.line(typical_values.words(rows[0][0], typical_values.ADHESIVE if of == "glue" else typical_values.PLY, self.statement))
            return
        words = f"Shall I use the library's published values for {rows[0][1]}? They are typical, not for design." if len(rows) == 1 else \
            f"Which {what} of the library should I take the published values of?"
        shown.flag("library", words, "missing", key=key, options=[(row[0], "Yes, use them" if len(rows) == 1 else row[1]) for row in rows])

    def _layups(self) -> None:
        for entry in self.raw["layups"]:
            of = entry["of"]
            self.about = _field(of)
            shown, what = self.shown[self.about], f"the {WORDS_OF.get(of, of)}'s layup"
            stack = self._stack(entry, what)
            count = number(entry["count"]) if entry["count"].strip() else None
            if count is not None:
                self.quoted(entry["count_quote"], f"the ply count of {what}")
                self.taken.append((entry["count"], ""))
            if stack is None:
                if count is not None and count >= 1:
                    self.said["values"].setdefault(f"{of}.plies", [str(count)])
                    shown.line(f"{_plain(count)} plies", entry["count_quote"])
                continue
            if count is not None and int(count) != len(stack.plies):
                shown.flag("count_differs", f"The words say {_plain(count)} plies and {entry['written'] or 'the list'} has {len(stack.plies)}. Which is right?", "missing")
            first = entry["first"]
            if first != "not_said":
                self.quoted(entry["first_quote"], f"the face {what} starts from")
            elif not stack.symmetric:
                shown.flag("first_assumed", "The words do not say which face the layup starts from. I take the first ply as the one "
                           + ("on the laminate." if of in ("patch", "cover") else "farthest from the repair."), "assumed")
            self.said["layups"][of] = list(stack.plies[::-1] if first == "top" else stack.plies)
            many = f"{len(stack.plies)} {'ply' if len(stack.plies) == 1 else 'plies'}"
            shown.line(f"{entry['written'].strip() or 'As listed'}: {many}, {_stack_words(stack.plies)}", entry["written"])
        self._thickness()

    def _stack(self, entry: dict[str, Any], what: str) -> Stack | None:
        written, shown = entry["written"].strip(), self.shown[self.about]
        if written:
            self.quoted(written, what)
            self.whole.append(written)
        if entry["form"] == "class":
            if (angle := _one_way(written)) is not None and (count := self._counted(entry)) is not None:
                if re.search(r"\d", re.sub(r"\b\d+\s*-?\s*(?:ply|plies|layers?)\b", "", written)):
                    shown.line(f"{written}: every ply at {angle}°", written)
                else:
                    shown.line(written, written)
                    shown.flag("one_way_along", "The words name no angle for plies that all run one way. I take them along the load.", "assumed")
                return Stack(plies=(float(angle),) * count, mirrored=False)
            if written:
                shown.line(written, written)
                shown.flag("class_only", f"{written} says which angles there are, not their order. What is the ply order?", "missing")
            return None
        if entry["form"] == "list":
            stack = self._list(entry, what)
            self.taken += [(ply["angle"].replace("°", ""), "") for ply in entry["plies"]]
        elif not same_code(written, entry["code"]):
            self.refuse(f"{what}: the code {entry['code']!r} is not {written!r} with its counts marked; change nothing else")
            return None
        else:
            try:
                stack = expanded(entry["code"])
            except NotACode as why:
                shown.line(written, written)
                shown.flag("layup_not_read", f"I cannot list the plies of {written}: {why}. What is the ply order?", "missing")
                return None
        if stack is not None and len(stack.plies) == 1 and entry["form"] != "list" and (count := self._counted(entry)) is not None:  # "[0]" of a laminate of many plies: they all run so
            stack = Stack(plies=stack.plies * count, mirrored=False, of=stack.of * count)
        if stack is not None and any(stack.of) and len(set(stack.of)) > 1:
            shown.flag("two_materials", f"The plies of {written or 'the list'} are of more than one material, and this repair takes one. Which should I use for all of them?", "missing")
        return stack

    def _counted(self, entry: dict[str, Any]) -> int | None:
        """How many plies a stack has by the words: a count, or its thickness over a ply's; one where the thickness is given whole."""
        alike = [entry["of"], "both"]
        if self.said["same"].get("patch", {}).get("thickness") and entry["of"] in ("laminate", "patch"):
            alike.append("patch" if entry["of"] == "laminate" else "laminate")
        for of in alike:
            for each in self.raw["layups"]:
                if each["of"] == of and each["count"].strip() and (count := number(each["count"])) is not None and count >= 1:
                    return int(count)
        values = self.said["values"]
        size = {what: next((Decimal(values[f"{of}.{what}"][0]) for of in alike if f"{of}.{what}" in values), None) for what in ("plies", "thickness", "ply_thickness")}
        if size["plies"] is not None:
            return int(size["plies"])
        if size["thickness"] and size["ply_thickness"]:
            return max(1, round(size["thickness"] / size["ply_thickness"]))
        return 1 if size["thickness"] else None

    def _shared(self) -> None:
        """A material or a layup said to be the same of both is both's, whichever of the two the words give it for."""
        said = self.said
        if said["same"].get("patch", {}).get("material") and "laminate" not in said["library"] and "both" not in said["library"] and not self._stated("laminate"):
            if "patch" in said["library"]:
                said["library"]["laminate"] = said["library"].pop("patch")
            for key in [key for key in said["values"] if key.startswith("patch.") and key.split(".")[1] in (*STRESSES, "nu12", "nu", *EXPANSIONS, "ply_thickness")]:
                said["values"].setdefault(f"laminate.{key.split('.')[1]}", said["values"].pop(key))
        if said["same"].get("patch", {}).get("layup") and "patch" in said["layups"] and not {"laminate", "both"} & set(said["layups"]):
            said["layups"]["laminate"] = said["layups"]["patch"]
        if said["same"].get("patch", {}).get("thickness"):
            if said["same"]["patch"]["material"]:  # as thick, of the same material, and all its plies one way: the other's plies are those too
                for of, other in (("laminate", "patch"), ("patch", "laminate")):
                    if len(set(said["layups"].get(of, ()))) == 1 and other not in said["layups"] and not any(each["of"] == other for each in self.raw["layups"]):
                        said["layups"][other] = list(said["layups"][of])
            sizes = ("thickness", "ply_thickness", "plies")
            held = {of: {what: said["values"][f"{of}.{what}"] for what in sizes if f"{of}.{what}" in said["values"]} for of in ("laminate", "patch", "both")}
            for of, other in (("laminate", "patch"), ("patch", "laminate")):
                if held[of] and not held[other] and not held["both"] and not (other == "patch" and said["same"]["patch"]["layup"]) and not said["layups"].get(other):
                    said["values"] |= {f"{other}.{what}": size for what, size in held[of].items()}

    def _thickness(self) -> None:
        """A member's thickness against its plies: said in three ways, the three have to agree."""
        values, checked = self.said["values"], set()
        for of in ("laminate", "patch"):
            keys = [next((f"{who}.{what}" for who in (of, "both") if f"{who}.{what}" in values), None) for what in ("thickness", "ply_thickness")]
            counted = next((values[f"{who}.plies"][0] for who in (of, "both") if f"{who}.plies" in values), "0")
            count = len(self.said["layups"].get(of) or self.said["layups"].get("both") or []) or int(Decimal(counted))
            if not all(keys) or not count or (*keys, count) in checked:  # what is said of both is said once
                continue
            checked.add((*keys, count))
            whole, ply = (Decimal(values[key][0]) for key in keys)
            shown = self.shown[_field(of)]
            if (pick := self.choices.get(f"agree_{of}")) == f"{of}.ply_thickness":
                values.pop(keys[0])
                shown.line(f"Set up with plies of {_plain(ply * 1000)} mm")
            elif pick == f"{of}.thickness":
                values[keys[1]] = [str(whole / count)]
                shown.line(f"Set up with a thickness of {_plain(whole * 1000)} mm")
            elif abs(ply * count / whole - 1) > Decimal("0.03"):
                shown.flag("thickness_differs", f"{count} plies of {_plain(ply * 1000)} mm make {_plain(ply * count * 1000)} mm, and the words say {_plain(whole * 1000)} mm. Which is right?",
                           key=f"agree_{of}", options=[(f"{of}.ply_thickness", f"Plies of {_plain(ply * 1000)} mm"), (f"{of}.thickness", f"{_plain(whole * 1000)} mm in all")])
            else:
                shown.line(f"{count} plies make {_plain(ply * count * 1000)} mm: the count agrees with the thickness")

    # ---- what the repair is

    def _words(self) -> None:
        self.about = "loads"
        shown, sense, zero = self.shown["loads"], self.raw["sense"]["is"], self.fact("zero")
        if sense != "not_said":
            self.quoted(self.raw["sense"]["quote"], "which way the load acts")
        signed = next((v for key in LOADS if (v := self.said["values"].get(f"load.{key}"))), None)
        if sense in ("shear", "bending"):
            shown.flag("load_not_taken", f"The load is {'in shear' if sense == 'shear' else 'bending'}, and a repair is worked here for a pull or a push along one direction.")
            self.setup["cannot"] = f"The load is {'in shear' if sense == 'shear' else 'bending'}: a repair is worked here for a pull or a push along one direction alone."
        elif sense in ("tension", "compression"):
            self.said["sense"] = sense
            shown.line("Pulled" if sense == "tension" else "Pushed", self.raw["sense"]["quote"])
        elif signed and Decimal(signed[0]) < 0:
            self.said["sense"] = "compression"
            shown.line("Pushed: the load is written below zero")
        elif signed:
            pick = self.choices.get("sense")
            self.said["sense"] = pick if pick in ("tension", "compression") else "tension"
            shown.flag("sense_assumed", "The words do not say whether the load pulls or pushes. I take a pull.", "assumed", key="sense", options=[("tension", "It pulls"), ("compression", "It pushes")])
        elif any(entry["what"] not in ("size", "stiffness_match", "other") for entry in self.raw["asks"]):  # no load is stated, and a load it takes is one of a pull or of a push
            pick = self.choices.get("sense")
            self.said["sense"] = pick if pick in ("tension", "compression") else "tension"
            shown.flag("sense_assumed", "The words name no load and no direction for it. I take a pull.", "assumed", key="sense", options=[("tension", "It pulls"), ("compression", "It pushes")])
        on = self.fact("load_on")
        if on == "two_equal" and "load.share" not in self.said["values"]:
            self.said["values"]["load.share"] = ["0.5"]
        elif on == "shared" and "load.share" not in self.said["values"]:
            shown.flag("load_shared", f"The load is shared ({self.raw['load_on']['quote']}). How much of it does the side repaired take?", "missing")
        self.about = "laminate"
        if zero == "across_load" or self.choices.get("zero") == "across":
            self.said["across"] = True
            self.shown["laminate"].line("0° runs across the load", self.raw["zero"]["quote"])
        elif zero == "load":
            self.shown["laminate"].line("0° runs along the load", self.raw["zero"]["quote"])
        elif zero == "other":
            self.shown["laminate"].flag("zero_other", f"0° is measured from something else ({self.raw['zero']['quote']}). Is it along the load?", key="zero", options=[("along", "Along the load"), ("across", "Across it")])
        elif any(angle % 90 or set(plies) != {angle} for plies in self.said["layups"].values() for angle in plies):
            self.shown["laminate"].flag("zero_assumed", "The words do not say what 0° is measured from. I take the load's direction.", "assumed", key="zero",
                                        options=[("along", "Along the load"), ("across", "Across it")])
        through, shape = self.fact("through"), self.fact("shape")
        self.said["through"] = {"through": True, "part": False}.get(through)
        self.said["shape"] = shape if shape in ("round", "strip") else None
        if self.fact("sides") == "both":
            self.setup["cannot"] = "The repair is bonded on both sides, and what is worked here is a patch on one side."
            self.shown["kind"].flag("both_sides", self.setup["cannot"])
        if self.fact("core") == "sandwich":
            self.shown["laminate"].flag("sandwich", "The part is a sandwich. I work the repaired face sheet on its own, held flat by the core.", "assumed")
        self.fact("steps_from")

    def _kind(self) -> None:
        self.about = "kind"
        shown, place, cut = self.shown["kind"], self.fact("place"), self.fact("cut")
        self.fact("held")
        if cut == "not_said":
            values = self.said["values"]
            stepped = any(f"taper.{key}" in values for key in ("steps", "plies_per_step", "step_length"))
            sloped = any(f"taper.{key}" in values for key in ("slope", "angle", "taper_length"))
            cut = "steps" if stepped and not sloped else "slope" if sloped and not stepped else cut
        quote = self.raw["place"]["quote"] or self.raw["cut"]["quote"]
        guessed = place == "not_said" and self.choices.get("kind") is None
        place = self._placed(cut) if guessed else place
        guessed = guessed and place != "not_said"
        kind = "external" if place == "on_top" else {"steps": "flush", "slope": "scarf"}.get(cut) if place == "cut_in" else None
        options = ("flush", "scarf") if place == "cut_in" else KIND_OPTIONS[cut]
        if self.choices.get("kind") in options:
            kind = self.choices["kind"]
        self.said["cut"] = cut
        self.said["kind"], self.kinds = kind, options
        if kind:
            if guessed:
                shown.flag("kind_follows", f"{KIND_WORDS[kind]}: the words do not say it outright, and the sizes they give are of that kind.", "assumed", key="kind", options=[(k, KIND_WORDS[k]) for k in KIND_OPTIONS[cut]])
            else:
                shown.line(KIND_WORDS[kind], quote)
            return
        words = "Is the patch set in a stepped cut, or in a sloped one?" if place == "cut_in" else "The words do not say whether the patch is bonded on top or set in a cut. Which is it?"
        shown.flag("kind", words, "missing", key="kind", options=[(k, KIND_WORDS[k]) for k in options])

    def _placed(self, cut: str) -> str:
        """Where the patch lies, from sizes that only one kind has: a reach past the hole's edge is of a patch on top; plies taken out, a depth or cover plies past
        the cut are of one set in. Two parts bonded along a slope have it cut into them."""
        values = self.said["values"]
        on_top = any(f"patch.{key}" in values for key in ("first_overlap", "whole_overlap", "overlap"))
        cut_in = any(key in values for key in ("taper.depth", "taper.plies_removed")) or any(key.startswith("cover.") for key in values) or "cover" in self.said["layups"] \
            or self.raw["about"] == "bonded_joint" and cut == "slope"
        return "on_top" if on_top and not cut_in else "cut_in" if cut_in and not on_top else "not_said"

    # ---- the questions

    def _asks(self) -> None:
        self.about = "asks"
        shown = self.shown["asks"]
        for entry in self.raw["asks"]:
            self.quoted(entry["quote"], "a question")
            changes: list[dict[str, Any]] = []
            for change in entry["changed"]:
                made = self._change(change)
                if made is not None:
                    changes.append(made)
            cases = _cases(changes)
            self.asked.append({"what": entry["what"], "find": entry["find"], "quote": entry["quote"], "cases": cases})
            with_ = f", with {' and then '.join(' and '.join(one['words'] for one in each) for each in cases)}" if cases else ""
            shown.line(f"{len(self.asked)}. {_ask_words(entry)}{with_}", entry["quote"])
        if not self.asked:
            shown.flag("nothing_asked", "The message asks no question. I will work the load the repair carries.", "assumed")
            self.asked = [{"what": "load_carried", "find": "none", "quote": "", "cases": []}]

    def _change(self, entry: dict[str, Any]) -> dict[str, Any] | None:
        """What a question would have otherwise: a value in SI, a layup, or a material of the library."""
        of, what = entry["of"], entry["what"]
        if what == "layup":
            self.quoted(entry["quote"], "the layup a question changes")
            self.whole.append(entry["value"])
            try:
                stack = expanded(entry["value"])
            except NotACode:
                stack = None
            if stack is None or not says(self.statement, entry["value"]):
                self.refuse(f"the layup a question changes: {entry['value']!r} is no layup the message writes")
                return None
            return {"option": entry.get("option", ""), "key": f"{of}.layup", "plies": list(stack.plies), "words": f"the {of}'s layup {entry['value']}"}
        if what == "material":
            self.quoted(entry["value"], "the material a question changes")
            self.whole.append(entry["value"])
            rows = [(r["id"], r["name"]) for r in (list_adhesives() if of == "glue" else [])] or [(r["Id"], r["Name"]) for r in library_named(entry["value"])]
            if of == "glue":
                rows = [r for r in rows if re.sub(r"\W", "", r[1]).lower() in re.sub(r"\W", "", entry["value"]).lower()]
            if len(rows) != 1:
                self.shown["asks"].flag("not_in_library", f"The library holds no one record for {entry['value']}, so its case is not worked.", "check")
                return {"option": entry.get("option", ""), "key": f"{of}.unknown", "si": "0", "words": entry["value"]}
            return {"option": entry.get("option", ""), "key": f"{of}.material", "library": rows[0][0], "words": f"{rows[0][1]} for the {WORDS_OF.get(of, of)}"}
        got = self._value(entry, case_of=True)
        if got is None:
            return None
        key, si, text = got
        name, whose = NAMES.get(what, what.replace("_", " ")), f"the {WORDS_OF.get(of, of)}'s " if WORDS_OF.get(of, of) and not key.startswith(("taper.", "load.")) else ""
        words = f"{text} steps" if what == "step_length" and entry["lowered"] == "no" else f"a load of {text}" if what.startswith("load_") else f"{whose}{name} {text}"
        return {"option": entry.get("option", ""), "key": key, "si": str(si), "words": words, **({"lowered": True} if entry["lowered"] != "no" else {})}

    # ---- the end of a pass

    def _marks(self) -> None:
        for entry in self.raw["elsewhere"]:
            self.about = entry["field"]
            self.quoted(entry["quote"], "what is said to be elsewhere")
            self.whole.append(entry["quote"])
            self.shown[entry["field"]].flag("elsewhere", f"{entry['what'][:1].upper()}{entry['what'][1:]} is not in the words but in something they point to ({entry['quote']}). What is it?", "missing")
        for entry in self.raw["doubts"]:
            self.about = entry["field"]
            self.quoted(entry["quote"], "a doubt")
            other = f" Is it {entry['other']}?" if entry["other"].strip() else ""
            state = "missing" if entry["why"] == "two_values" and not self.shown[entry["field"]].state == "check" else "check"  # nothing is confirmed on one of two values without saying which
            self.shown[entry["field"]].flag("two_values" if entry["why"] == "two_values" else "doubt", f"“{entry['quote']}”: {WHY_WORDS[entry['why']]}.{other or (' Which one is right?' if state == 'missing' else ' I use it as printed.')}", state)

    def _units(self) -> None:
        self.about = "units"
        for name in dict.fromkeys(self.unitless):
            self.shown["units"].flag("no_unit", f"The {name} has no unit in the words. What is it in?", "missing")
        lengths = [entry["unit"] for entry in self.raw["values"] if entry["what"] in LENGTHS and entry["unit"].strip()]
        inches = sum(1 for name in lengths if (known := reading_core.unit(name)) is not None and known.system == "US")
        self.said["units"] = "US" if inches * 2 > len(lengths) else "mm-MPa"
        self.shown["units"].lines.clear()  # each value's unit stands with the value
        if len(self.systems) > 1:
            self.shown["units"].line(f"The words mix two unit systems. Each value is converted; answers are in {'inches and pounds' if self.said['units'] == 'US' else 'millimetres and newtons'}.")

    def _unused(self) -> None:
        """The numbers of the message that nothing took, and the words the reading says are of something else."""
        self.about = "asks"
        for quote in self.raw["aside"]:
            self.quoted(quote, "words put aside")
        found = left_over(self.statement, self.taken, [*self.whole, *self.raw["aside"]])
        for words in found:
            self.refuse(f"the number in “{words}” is in no field: give it its place, or its words under aside where it is no part of the repair")
        self.setup["not_used"] = [*self.raw["aside"], *found]
        self.unplaced = found

    def not_held(self) -> None:
        """A number with no place is shown as not used; anything else that does not hold is marked for the engineer to look at."""
        self.reasons = [(about, why) for about, why in self.reasons if " is in no field: " not in why]
        super().not_held()

    def _work(self) -> None:
        """The repair made of what was read: what was worked out or assumed for it, and what is still missing, each on its own field."""
        self.setup |= {"said": self.said, "asks": self.asked, "typical": self.typical}
        if self.said["kind"] is None:  # what every kind it may be still needs is asked with it, all in one go
            each = {kind: self._unasked(plan(self.said | {"kind": kind}, self.asked).missing) for kind in self.kinds}
            shared = [words for words in each[self.kinds[0]] if all(_asked_in(words, other) for other in each.values())]
            self._lacks(shared)
            more = {kind: [words for words in lacks if not any(_asked_in(one, [words]) for one in shared)] for kind, lacks in each.items()}
            if any(more.values()):
                self.shown["taper"].flag("by_kind", "Then, by which repair it is: " + "; ".join(f"for {_first_small(KIND_WORDS[kind])}, {', '.join(lacks)}" for kind, lacks in more.items() if lacks) + ".", "missing")
            return
        made = plan(self.said, self.asked)
        self._order_not_needed(made.missing)
        for note in made.notes:
            choice = {} if note.choice is None else {"key": note.choice[0], "options": list(note.choice[1])}
            if note.state == "read":
                self.shown[note.about].line(note.words)
            else:
                self.shown[note.about].flag(note.code, note.words, note.state, **choice)
        self._lacks(made.missing)
        if made.problem:
            self.setup["problem"] = made.problem
            self.shown["kind"].flag("cannot_be_worked", made.problem)
        self._told_once()

    def _order_not_needed(self, missing: list[str]) -> None:
        """A stack whose ply order the words leave out is asked about only where a question's answer takes that order."""
        for name in ("laminate", "patch", "cover"):
            if any(f"the {name}'s" in words and ("layup" in words or "material" in words) or words.startswith(f"the angles of the {name}'s") for words in missing):
                continue
            shown = self.shown[name]
            for flag in shown.flags:
                if flag["code"] in ("class_only", "layup_not_read"):
                    flag |= {"state": "assumed", "words": "The words do not give the order of the plies. These questions do not need it."}
            shown.state = max((flag["state"] for flag in shown.flags), key=reading_core.STATES.index, default="read")

    def _told_once(self) -> None:
        """A doubt of the reading about two values that the check of them asks about, or has a pick for, is not said beside it."""
        def held(flag: dict[str, Any]) -> bool:
            return flag.get("choice", {}).get("key", "").startswith("agree_")
        if not any(key.startswith("agree_") for key in self.choices) and not any(held(flag) for shown in self.shown.values() for flag in shown.flags):
            return
        for shown in self.shown.values():
            kept = [flag for flag in shown.flags if flag["code"] != "two_values"]
            if len(kept) != len(shown.flags):
                shown.flags[:], shown.state = kept, max((flag["state"] for flag in kept), key=reading_core.STATES.index, default="read")

    def _unasked(self, missing: list[str]) -> list[str]:
        """What is missing less what the card asks already in words of its own: a ply order it could not list, and with it the thickness of a ply
        where the whole thickness is stated."""
        codes = {name: {flag["code"] for flag in self.shown[name].flags} & {"class_only", "layup_not_read"} for name in ("laminate", "patch")}
        whole = "laminate.thickness" in self.said["values"] and codes["laminate"]
        return [words for words in missing if not (any(held and words.startswith(f"the {name}'s layup") for name, held in codes.items()) or whole and words in (
            "the laminate's ply thickness", "the laminate's thickness"))]

    def _lacks(self, missing: list[str]) -> None:
        offered = {name for name in ("glue", "laminate") for flag in self.shown[name].flags if flag["code"] == "library"}  # a record offered holds them
        missing = [words for words in self._unasked(missing) if not ("glue" in offered and words.startswith("the adhesive's") or "laminate" in offered and words.startswith("the laminate's material"))]
        self.setup["missing"] = missing
        for words in missing:
            self.shown[field_of(words)].flag("missing", f"Still needed: {words}.", "missing")


def _cases(changes: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """The cases a question names: the values of one option together, several values of one thing a case each, and otherwise one case with them all.
    Where no option is told, values that come round in the same order, a1 b1 a2 b2, are options too."""
    marks = [each.pop("option", "").strip().lower() for each in changes]
    keys = [each["key"] for each in changes]
    first = list(dict.fromkeys(keys))
    if any(marks):
        common = [each for each, mark in zip(changes, marks, strict=True) if not mark]
        cases = [[*common, *(each for each, held in zip(changes, marks, strict=True) if held == mark)] for mark in dict.fromkeys(mark for mark in marks if mark)]
    elif len(first) == len(keys):
        cases = [changes] if changes else []
    elif len(first) > 1 and keys == first * (len(keys) // len(first)):
        cases = [changes[i:i + len(first)] for i in range(0, len(changes), len(first))]
    else:
        cases = [[each] for each in changes]
    more = [[each for each in held if [one["key"] for one in case].count(each["key"]) == 1] for case in cases for held in [case]]
    split = []
    for case, alone in zip(cases, more, strict=True):  # two values of one thing inside an option are a case each, with the rest of the option
        twice = [each for each in case if each not in alone]
        split += [[*alone, each] for each in twice] if twice else [case]
    return [sorted(case, key=lambda each: not each["key"].endswith((".material", ".layup"))) for case in split]  # a material first: it takes the place of the values of the one before


_ONE_WAY = re.compile(r"\buni-?\s*directional(?:ly)?\b|\bUD\b|\b(?:all|every|each|only)\b|\b(?:same|one|single)\s+(?:way|direction)\b", re.I)


_NO_ANGLE = re.compile(r"\buni-?\s*directional(?:ly)?\b|\bUD\b|\b(?:same|one|single)\s+(?:way|direction)\b|\balong the (?:load|pull)\b", re.I)


def _one_way(written: str) -> int | None:
    """The angle of plies that are all said to run one way; along the load where no angle is named."""
    if _ONE_WAY.search(written) is None or re.search(r"[/%±]|quasi|cross|bias|woven|fabric|\b(?:tape|prepreg)\b", written, re.I):
        return None
    angles = {int(each) for each in re.findall(r"(?<![\d.])([+-]?\d{1,2})\s*(?:°|deg)", written)} or {int(each) for each in re.findall(r"(?<![\d.])(0|90)(?![\d.])", written)}
    if not angles and not _NO_ANGLE.search(written):  # "all 16 plies" says nothing of a direction
        return None
    return None if len(angles) > 1 else next(iter(angles), 0)


def _first_small(words: str) -> str:
    return words[:1].lower() + words[1:]


def _asked_in(words: str, others: list[str]) -> bool:
    """Whether a kind of repair that lacks `others` needs `words` too: named the same, or its laminate's material or plies, which each kind's
    calculation asks for in its own words."""
    return words in others or words.startswith("the laminate's") and any(other.startswith("the laminate's modulus along the load") for other in others)


_DEGREE = re.compile(r"(?:deg(?:ree)?s?\s*)?°?\s*(kelvin|celsius|centigrade|fahrenheit|[ckf])\b", re.I)
_MILLIONTHS = re.compile(r"ppm|micro|[µμu](?=\s*(?:m\b|in\b|ε|e\b|strain))|(?:x|×|·|\*)?\s*10\s*(?:\^|\*\*)?\s*(?:[-−–]\s*6|⁻⁶)|\be\s*[-−–]\s*0?6", re.I)
_LARGEST_EXPANSION = Decimal("0.001")  # for one degree: ten times what a soft polymer grows, so a larger one has lost its power of ten


def per_degree(value: Decimal, unit: str) -> Decimal | None:
    """A thermal expansion for each kelvin, from its number and the unit as printed; None where the unit names no degree or the size cannot be one."""
    rest = _MILLIONTHS.sub(" ", unit)
    scaled = value.scaleb(-6) if rest != unit else value
    degree = _DEGREE.search(rest)
    if degree is None or abs(scaled) >= _LARGEST_EXPANSION:
        return None
    return scaled * Decimal("1.8") if degree.group(1)[0].lower() == "f" else scaled


_ASK_WORDS = {"margin": "The margin", "load_carried": "The load the repair carries", "elastic_limit_load": "The load where the glue first yields", "first_failure": "What fails first",
              "bond_shear": "The shear stress in the glue", "peel": "The peel stress in the glue", "holds": "Whether it holds the load", "share_of_undamaged": "The share of the undamaged strength",
              "size": "How large the repair is", "stiffness_match": "How the patch's stiffness compares", "average_shear": "The average shear stress in the glue", "compare": "Which is better, and by how much", "advice": "What would make it better", "reliability": "How far the answer can be trusted"}
_FIND_WORDS = {"scarf": "The scarf length it needs", "step_length": "The step length it needs", "overlap": "The overlap it needs", "cover_overlap": "The cover plies' overlap it needs",
               "bondline": "The glue thickness it needs", "steps": "The number of steps it needs"}


def _ask_words(entry: dict[str, Any]) -> str:
    if entry["what"] == "needed_size":
        return _FIND_WORDS.get(entry["find"], "The size it needs")
    return _ASK_WORDS.get(entry["what"], entry["quote"].strip())


def judge(raw: dict[str, Any], statement: str, choices: dict[str, str] | None = None, last: bool = False) -> tuple[dict[str, Any], list[str]]:
    """The reading an engineer is shown, from the model's fields and the message, with the engineer's choices taken: each field's state, lines and
    flags, and what the engine is given; and the reasons it cannot stand, empty when it does. With `last`, no try is left: what the message does
    not write is marked for the engineer to look at."""
    pass_ = _Judge(raw, statement, choices)
    pass_.run()
    if last:
        pass_.not_held()
    fields = {name: {"shown_as": SHOWN[name], **pass_.shown[name].as_dict()} for name in FIELDS}
    needed = [name for name in FIELDS if pass_.shown[name].state in ("missing", "check")]
    return {"schema": SCHEMA, "kind": pass_.said["kind"], "part": raw["part"], "fields": fields, "open": needed, "setup": pass_.setup}, \
        [] if last else list(dict.fromkeys(why for _, why in pass_.reasons))


def to_settle(reading: dict[str, Any]) -> list[str]:
    """What the engineer has to say before a reading can be worked, every one in one go: each thing missing, and each choice the words leave open."""
    flags = [flag for name in FIELDS for flag in reading["fields"][name]["flags"]]
    return [flag["words"] for flag in flags if flag["state"] == "missing" or flag["state"] == "check" and "choice" in flag]


def worked(reading: dict[str, Any]) -> dict[str, Any]:
    """The answers to a reading's questions, in the order asked, each a value or a sentence that says why there is none (`repair_setup.answers`);
    none while something is still to be settled."""
    setup, open_ = reading["setup"], to_settle(reading)
    if open_ and not setup.get("cannot"):
        return {"kind": reading["kind"], "missing": open_, "problem": None, "answers": [], "limits": [], "cases": 0}
    if setup.get("cannot"):
        return {"kind": reading["kind"], "missing": [], "problem": setup["cannot"], "answers": [], "limits": [], "cases": 0}
    return answers(setup["said"], setup["asks"])


# ----------------------------------------------------------------------------------------------- the call

SYSTEM = specialists.agent(AGENT).words[CALL]


def this_form(raw: dict[str, Any]) -> bool:
    """Whether the message is of a repair this form sets up: bonded, of a laminate. A bonded joint is one where it is a scarf, or where a part is bonded on
    or into another as a patch is: the calculation is the same, whatever the message calls it."""
    joint = raw["about"] == "bonded_joint" and (raw["cut"]["is"] == "slope" or raw["place"]["is"] != "not_said")
    return (raw["about"] == "repair" or joint) and raw["held"]["is"] in ("bonded", "not_said")


def check(raw: dict[str, Any], statement: str, last: bool = False) -> Checked:
    """The reading judged: a step that carries it whole, or the reasons for one more try. A message of something else ends the call at once, so that
    the page goes on as it did."""
    if not this_form(raw):
        return Checked(reasons=[NOT_THIS], said=NOT_THIS, final=True)
    shown, reasons = judge(raw, statement, last=last)
    if reasons:
        return Checked(reasons=reasons)
    unsure = len(shown["open"])
    line = "The message read, field by field" + (f"; {unsure} to look at" if unsure else "")
    return Checked(steps=[_step(1, AGENT, "read_repair", line, quote=raw["part"], change={"raw": raw, "reading": shown})])


def make_reading(assistant: Any, statement: str, calls: list) -> Planned:
    """The reading of a repair message (`reading_core.made`)."""
    return reading_core.made(assistant, statement, calls, schema=schema(), check=check, system=SYSTEM)


def digest() -> str:
    """What a kept reading was made with: the schema and the reader's words."""
    return reading_core.digest(schema(), SYSTEM)
