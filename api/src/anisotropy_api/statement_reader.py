"""The reading of a plate or laminate problem, shown before anything is solved (ADR-0232). One call to the model copies what a statement
says into typed fields, each with the words it came from, and says what the statement leaves out. Code does the rest: it refuses a
quote or a number the statement does not write, expands the layup ply by ply, converts the units, checks a second unit, a ply count
and a thickness against each other, and marks what is assumed, missing or in doubt. No wording is matched here: a new way to say a
thing needs no new pattern, because the model reads the words and code reads only what the model filled in.

A reading has eight fields an engineer confirms (`FIELDS`) and the material. Each has a state: `read`, from the statement's words;
`assumed`, by a usual convention, shown as such; `check`, read but in doubt; `missing`. Every flag says what is unsure in plain words
and, where one choice settles it, offers the choices; `judge` with those choices gives the reading again with no call to the model.
Nothing unsure is settled by a guess (ADR-0003), and nothing here computes a result (ADR-0001).
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from . import setup_tools, specialists
from .layup_code import NotACode, Stack, expanded, same_code
from .planner import Checked, Planned, plan_with
from .planner_kinds import _step
from .statement_words import Unit, number, ply_named, says, unit, writes

_LETTERS = re.compile(r"[^a-z0-9]")
SCHEMA = "anisotropy.statement-reading.v1"
AGENT, CALL = "reader", "statement"
FIELDS = ("size", "layup", "zero", "supports", "loads", "units", "places", "asks")
SHOWN = {"size": "Size", "layup": "Plies", "zero": "0° direction", "supports": "Supports", "loads": "Loads", "units": "Units",
         "places": "Places", "asks": "Asked", "material": "Material"}
ABOUT = (*FIELDS, "material")
STATES = ("read", "assumed", "check", "missing")
APART = Decimal("0.03")  # two printings of one quantity further apart than this are shown as two
THIN = 100  # a side this many times the thickness: an edge free to slide along itself then moves the deflection by about 0.2 % (ADR-0232)
PLY = (Decimal("0.00002"), Decimal("0.0015"))  # m: what one ply's thickness is, a thin tape to a heavy fabric
MODULUS = {"E1": (Decimal("1e9"), Decimal("1e12")), "E2": (Decimal("1e8"), Decimal("5e11")), "G12": (Decimal("1e8"), Decimal("2e11")),
           "G13": (Decimal("1e8"), Decimal("2e11")), "G23": (Decimal("1e8"), Decimal("2e11"))}

KINDS = ("plate", "laminate", "other")
SIZE_OF = ("part", "larger", "free", "hole", "face_sheet", "core", "other")
LAYERS = ("ply", "core", "other")  # what a material is of: only a ply's goes into the laminate
SIZE_WHAT = ("length", "width", "side", "thickness", "ply_thickness", "diameter", "radius", "ratio")
SAID = ("held", "free", "not_said")
EDGES = ("all_edges", "x_low", "x_high", "y_low", "y_high", "loaded_edges", "unloaded_edges", "long_edges", "short_edges", "one_edge",
         "one_long_edge", "one_short_edge", "two_edges", "opposite_edge", "other_edges", "corner", "point", "hole_edge", "other")
QUANTITIES = ("pressure", "force", "force_per_length", "moment_per_length", "stress", "displacement", "temperature_change", "temperature", "other")
MEASURED = {"pressure": "pressure", "stress": "pressure", "force": "force", "force_per_length": "force_per_length",
            "moment_per_length": "moment_per_length", "displacement": "length", "temperature_change": "temperature", "temperature": "temperature"}
COMPONENTS = ("x", "y", "xy", "z", "xz", "yz", "11", "22", "12", "13", "23", "all", "not_said")  # of a stress, a strain or a curvature asked for
FACES = ("bottom", "top", "middle", "not_said")
ORIGINS, HEIGHTS = ("corner", "center", "other", "not_said"), ("middle", "bottom", "top", "not_said")
ASKS = ("deflection", "stress", "strain", "ply_stress", "ply_strain", "curvature", "stiffness", "laminate_constants", "thermal_expansion",
        "thermal_resultants", "first_ply_failure", "failure_index", "failure_load", "buckling_load", "mode_shape", "frequency", "reaction", "load_to_apply",
        "reliability", "other")
NO_LOAD = frozenset({"stiffness", "laminate_constants", "thermal_expansion"})  # what a laminate has with no load on it
CRITERIA = ("not_said", "max_stress", "tsai_hill", "tsai_wu", "other")  # the failure criterion an ask names
LOADED_EDGES = ("not_said", "x_low", "x_high", "y_low", "y_high", "free_edge", "opposite_edge")
SIDES = {"x_low": "The edge where x starts", "x_high": "The edge where x ends", "y_low": "The edge where y starts", "y_high": "The edge where y ends"}
FACING = {"x_low": "x_high", "x_high": "x_low", "y_low": "y_high", "y_high": "y_low"}
# how a material's name says that its plies are woven, or that they are not
WOVEN = re.compile(r"\b(?:\d*k[- ]?)?(?:plain[- ]weave|pw|(?:[458]|four|five|eight)[- ]?(?:hs|h|harness)(?:[- ]satin)?|satin(?:[- ]weave)?|twill(?:[- ]weave)?|woven|weave|"
                   r"(?<!crimp )(?:fabric|cloth))(?:\s+\d+k)?\b", re.I)
TAPE = re.compile(r"\b(?:(?:slit[- ]|uni)?tape|unidirectional|uni|ud)\b", re.I)
GRAVITY = Decimal("9.80665")  # m/s^2, standard
HOWS = ("value", "plot", "compare", "find_load", "yes_no")
GIVEN = ("words", "elsewhere", "name_only", "not_given")
SYMBOLS = {"F12": "f12*", "nu12": "ν12", "alpha1": "α1", "alpha2": "α2"}
ROLES = ("E1", "E2", "G12", "G13", "G23", "nu12", "alpha1", "alpha2", "Xt", "Xc", "Yt", "Yc", "S", "F12", "density", "other")
WHY = ("lost_sign", "lost_exponent", "lost_symbol", "unit_slip", "two_values", "unclear")
WHY_WORDS = {"lost_sign": "a sign may have been lost in copying", "lost_exponent": "a power of ten may have been lost in copying",
             "lost_symbol": "a symbol may have been lost in copying", "unit_slip": "the unit looks wrong for the value",
             "two_values": "the statement gives two values that disagree", "unclear": "the words can be read more than one way"}


# ----------------------------------------------------------------------------------------------- what the model answers

def _of(**properties: Any) -> dict[str, Any]:
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


def _many(item: dict[str, Any]) -> dict[str, Any]:
    return {"type": "array", "items": item}


def _one(names: tuple[str, ...]) -> dict[str, Any]:
    return {"type": "string", "enum": list(names)}


def schema() -> dict[str, Any]:
    """The reading as the model gives it (structured outputs): no optional parameter and no union, an empty string for what is not said."""
    text, flag = {"type": "string"}, {"type": "boolean"}
    size = _of(of=_one(SIZE_OF), what=_one(SIZE_WHAT), axis=_one(("x", "y", "not_said")), value=text, to=text, unit=text, also_value=text, also_unit=text,
               times_of=_one(("none", "length", "width", "thickness", "diameter")), only_for=text, quote=text)
    layup = _of(form=_one(("code", "list", "class")), written=text, code=text, plies=_many(_of(angle=text, thickness=text, unit=text, material=text)),
                first=_one(("bottom", "top", "not_said")), first_quote=text, count=text, count_quote=text, case=text)
    support = _of(where=_one(EDGES), deflection=_one(SAID), rotation=_one(SAID), normal=_one(SAID), along=_one(SAID), length=text, unit=text,
                  through=_one(("yes", "no", "not_said")), word=text, fixture=flag, quote=text)
    load = _of(quantity=_one(QUANTITIES), component=_one(("x", "y", "xy", "z", "not_said")), value=text, to=text, unit=text, also_value=text,
               also_unit=text, on=_one(("face", "patch", "point", "edges", "body")),
               sense=_one(("tension", "compression", "shear", "up", "down", "not_said")), shape=_one(("uniform", "sine", "other", "not_said")),
               relation=text, role=_one(("start", "end", "none")), varies=flag, place=text, edge=_one(LOADED_EDGES), case=text, quote=text)
    place = _of(quote=text, x=text, y=text, z=text, unit=text, ply=text, face=_one(FACES), known=_one(("words", "figure")))
    ask = _of(quantity=_one(ASKS), component=_one(COMPONENTS), quote=text, place=text, unit=text, method=text, criterion=_one(CRITERIA), safety=text, how=_one(HOWS))
    hole = _of(count=text, x=text, y=text, unit=text, quote=text)
    prop = _of(role=_one(ROLES), value=text, unit=text, also_value=text, also_unit=text)
    material = _of(name=text, of=_one(LAYERS), given=_one(GIVEN), sheet=flag, usual_ply=flag, properties=_many(prop), quote=text)
    return _of(kind=_one(KINDS), part=text, sizes=_many(size), holes=_many(hole), layups=_many(layup),
               zero=_of(along=_one(("x", "y", "long_side", "short_side", "load", "other", "not_said")),
                        positive=_one(("counter_clockwise", "clockwise", "not_said")), quote=text),
               supports=_many(support), loads=_many(load), not_static=_many(text), places=_many(place),
               origin=_of(along=_one(ORIGINS), height=_one(HEIGHTS), quote=text), asks=_many(ask),
               measured=_many(_of(quantity=_one(ASKS), component=_one(COMPONENTS), quote=text)),
               given_answers=_many(text), material=_many(material), elsewhere=_many(_of(field=_one(ABOUT), what=text, quote=text)),
               cases=_many(_of(field=_one(ABOUT), quote=text)), system=_of(name=_one(("SI", "US", "not_said")), quote=text),
               doubts=_many(_of(field=_one(ABOUT), quote=text, why=_one(WHY), other=text)))


# ----------------------------------------------------------------------------------------------- the reading an engineer is shown

@dataclass
class Shown:
    """One field as the card shows it: its state, a line for each thing read with its words, and what is unsure."""

    state: str = "read"
    lines: list[dict[str, str]] = field(default_factory=list)
    flags: list[dict[str, Any]] = field(default_factory=list)

    def line(self, text: str, quote: str = "") -> None:
        if {"text": text, "quote": quote} not in self.lines:
            self.lines.append({"text": text, "quote": quote})

    def flag(self, code: str, words: str, state: str = "check", **choice: Any) -> None:
        """What is unsure, in words; with `key` and `options` ([value, words] pairs), the choice that settles it."""
        entry: dict[str, Any] = {"code": code, "words": words, "state": state}
        if choice:
            entry["choice"] = {"key": choice["key"], "options": [{"value": v, "words": w} for v, w in choice["options"]]}
        if entry not in self.flags:
            self.flags.append(entry)
        if STATES.index(state) > STATES.index(self.state):
            self.state = state

    def as_dict(self) -> dict[str, Any]:
        return {"state": self.state, "lines": self.lines, "flags": self.flags}


@dataclass(frozen=True)
class Quantity:
    """A value as printed and in SI, and the end of its range when it has one."""

    text: str
    value: Decimal
    unit: str
    known: Unit | None
    to: Decimal | None = None

    @property
    def si(self) -> Decimal | None:
        return None if self.known is None else self.value * self.known.si


def _plain(value: Decimal) -> str:
    text = format(value.normalize(), "f")
    return text if len(text) <= 12 else f"{float(value):.4g}"


def _angle(value: float) -> str:
    return f"{value:g}"


def _stack_words(plies: tuple[float, ...]) -> str:
    return "/".join(_angle(a) for a in plies)


def _mm(si: Decimal) -> str:
    return f"{float(si * 1000):.4g} mm"


_ALL_EDGES = {"where": "all_edges", "deflection": "held", "normal": "not_said", "along": "not_said", "through": "not_said", "word": "", "fixture": False, "quote": ""}


class _Judge:
    """One pass over a reading: every field filled, checked and flagged. `reasons` are what the model must put right: a quote or a
    number the statement does not write, a field that contradicts itself."""

    def __init__(self, raw: dict[str, Any], statement: str, choices: dict[str, str] | None = None):
        self.raw, self.statement, self.choices = raw, statement, dict(choices or {})
        self.reasons: list[tuple[str, str]] = []  # the field each is about, and why
        self.about = "size"
        self.shown = {name: Shown() for name in ABOUT}
        self.setup: dict[str, Any] = {"kind": raw["kind"]}
        self.systems: set[str] = set()
        self.unitless: list[str] = []

    def refuse(self, why: str) -> None:
        self.reasons.append((self.about, why))

    # ---- what the statement writes

    def quoted(self, quote: str, what: str, needed: bool = True) -> None:
        if not quote.strip():
            if needed:
                self.refuse(f"{what} has no quote")
        elif not says(self.statement, quote):
            self.refuse(f"{what}: the statement does not write {quote!r}; copy one run of its words")

    def quantity(self, entry: dict[str, Any], what: str, about: str, expects: str | None = None, needed: bool | None = None) -> Quantity | None:
        """The value of an entry with its unit, checked against the statement and against its second printing; None with no value. A unit
        not known is asked about where the value goes into the setup: with `needed`, or when `expects` says what it measures."""
        text = entry["value"].strip()
        if not text:
            return None
        value = number(text)
        if value is None:
            self.refuse(f"{what}: {text!r} is not a number as printed; give the digits alone and the unit apart")
            return None
        if not writes(self.statement, text):
            self.refuse(f"{what}: the statement does not write the number {text}")
        to = None
        if entry.get("to", "").strip():
            to = number(entry["to"])
            if to is None or not writes(self.statement, entry["to"]):
                self.refuse(f"{what}: the statement does not write the number {entry['to']!r}")
        name = entry["unit"].strip()
        known = unit(name) if name else None
        if name and not says(self.statement, name):
            self.refuse(f"{what}: the statement does not write the unit {name!r}")
        if name and known is None and (expects is not None if needed is None else needed):
            self.shown["units"].flag("unit_not_known", f"The unit {name} of the {what} is not one I know. What is it?", "missing")
        if known is not None:
            if known.system != "both" and known.measures != "temperature":
                self.systems.add(known.system)
            self.shown["units"].line(f"{what}: {text} {name}", entry.get("quote", ""))
            if expects and known.measures != expects:
                self._misfit(what, text, name, known, expects, about)
        self._second(entry, what, value, known, about)
        return Quantity(f"{text} {name}".strip(), value, name, known, to)

    def _misfit(self, what: str, text: str, name: str, known: Unit, expects: str, about: str) -> None:
        if expects == "moment_per_length" and known.measures in ("force", "force_per_length", "moment"):
            words = f"The {what} is a moment on each unit of width, and the statement prints it in {name}. I read it as a moment per width."
        else:
            words = f"The {what} is printed as {text} {name}, which measures {known.measures.replace('_', ' ')}, not {expects.replace('_', ' ')}."
        self.shown["units"].flag("unit_does_not_fit", words)
        self.shown[about].flag("unit_does_not_fit", words)

    def _second(self, entry: dict[str, Any], what: str, value: Decimal, known: Unit | None, about: str) -> None:
        text, name = entry.get("also_value", "").strip(), entry.get("also_unit", "").strip()
        other, held = (number(text), unit(name)) if text and name else (None, None)
        if other is None or held is None or known is None or known.measures != held.measures or known.measures == "temperature":
            return
        if not writes(self.statement, text):
            self.refuse(f"{what}: the statement does not write the number {text}")
            return
        first, second = value * known.si, other * held.si
        if second and abs(first / second - 1) > APART:
            words = (f"The {what} is printed as {entry['value']} {entry['unit']} and as {text} {name}, which are "
                     f"{abs(float(first / second) - 1) * 100:.0f} % apart. I use the first.")
            self.shown["units"].flag("two_printings_apart", words)
            self.shown[about].flag("two_printings_apart", words)

    # ---- the fields

    def run(self) -> None:
        if self.raw["kind"] == "other":
            return
        self.quoted(self.raw["part"], "part", needed=False)
        for name in ("size", "layup", "zero", "supports", "loads", "places", "asks", "material", "units"):
            self.about = name
            getattr(self, name)()
        self.marks()

    @property
    def plate(self) -> bool:
        return self.raw["kind"] == "plate"

    def size(self) -> None:
        shown = self.shown["size"]
        found: dict[tuple[str, str], list[tuple[Quantity, dict[str, Any]]]] = {}
        for entry in self.raw["sizes"]:
            what = entry["what"].replace("_", " ")
            name = what if entry["of"] == "part" else f"{ {'free': 'free region', 'larger': 'larger piece'}.get(entry['of'], entry['of'].replace('_', ' ')) } {what}"
            self.quoted(entry["quote"], f"the {name}")
            times = entry["times_of"] != "none" or entry["what"] == "ratio"
            got = self.quantity(entry, name, "size", None if times else "length")
            if got is None:
                continue
            if not times and not entry["unit"].strip():
                self.unitless.append(name)
            found.setdefault((entry["of"], entry["what"]), []).append((got, entry))
            also = f" ({entry['also_value']} {entry['also_unit']})" if entry["also_value"].strip() else ""
            to = f" to {entry['to']}" if got.to is not None else ""
            share = got.known is not None and got.known.measures == "share"
            after = f" {entry['unit']}" if entry["unit"] else ""
            if entry["times_of"] != "none":
                after += f" {'of' if share else 'times'} the {entry['times_of']}"
            only = f", for {entry['only_for']}" if entry["only_for"].strip() else ""
            shown.line(f"{name.capitalize()} {entry['value']}{to}{after}{also}{only}", entry["quote"])
            if got.to is not None:
                shown.flag("several", f"The {name} runs from {entry['value']} to {entry['to']} {entry['unit']}. Which one should I set up?")
        region = next((of for of in ("free", "part", "larger") if any((of, w) in found for w in ("length", "width", "side", "diameter"))), None)
        if region == "free" and any(of in ("part", "larger") for of, _ in found):
            shown.flag("free_region", "A fixture holds the rest of the part, so I set up only the region it leaves free.")
        self._sides(found, region, shown)
        self._thickness(found, shown)
        self._sandwich(found, shown)
        self._holes(any(of == "hole" for of, _ in found), shown)
        for (of, what), many in found.items():
            if what != "ply_thickness" and of in (region, "hole", "part") and not self._one_size(many, found):
                name = f"{'hole ' if of == 'hole' else ''}{what}"
                shown.flag("several", f"The statement gives several sizes for the {name}: {', '.join(q.text for q, _ in many)}. Which one should I set up?")
            if of == "hole":
                self.setup.setdefault("hole", []).extend({"what": e["what"], "si": None if (si := self._worked(q, e, found)[0]) is None else str(si), "text": q.text}
                                                           for q, e in many)

    def _holes(self, sized: bool, shown: Shown) -> None:
        """How many holes there are and where, so that none is moved or left out: the setup takes one, at the plate's middle."""
        holes = self.raw.get("holes", [])
        if not holes and not sized:
            return
        many = Decimal(0)
        for hole in holes:
            self.quoted(hole["quote"], "a hole")
            count = number(hole["count"]) if hole["count"].strip() else Decimal(1)  # "several" is no number, and more than one
            many += count if count is not None and count > 0 else 2
            for axis in ("x", "y"):
                if number(hole[axis]) is not None and not writes(self.statement, hole[axis]):
                    self.refuse(f"a hole: the statement does not write {axis} = {hole[axis]}")
            at = [f"{axis} = {hole[axis]}{' ' + hole['unit'] if hole['unit'].strip() and number(hole[axis]) is not None else ''}" for axis in ("x", "y") if hole[axis].strip()]
            shown.line(f"{'Hole' if count == 1 else 'Several holes' if count is None else _plain(count) + ' holes'}{' at ' + ', '.join(at) if at else ''}", hole["quote"])
        self.setup["holes"] = {"count": int(many) or 1, "at": [{k: hole[k] for k in ("x", "y", "unit")} for hole in holes]}
        if not sized:
            shown.flag("size_missing", "The size of the hole is not in the words. How large is it?", "missing")
        if many > 1 or all(hole["x"].strip() and hole["y"].strip() for hole in holes or [{"x": "", "y": ""}]):
            return
        if self.choices.get("hole_place") in ("center", "other"):
            said = self.setup["holes"]["at"][0] if holes else {"x": "", "y": "", "unit": ""}
            self.setup["holes"]["at"] = [{"unit": said["unit"], **{k: said[k].strip() or self.choices["hole_place"] for k in ("x", "y")}}]
            shown.line("Hole in the plate's middle" if self.choices["hole_place"] == "center" else "Hole away from the plate's middle")
        else:
            shown.flag("hole_place", "The statement does not say where the hole is. Is it in the plate's middle?", key="hole_place",
                       options=[("center", "At the middle"), ("other", "Somewhere else")])

    def _sides(self, found: dict, region: str | None, shown: Shown) -> None:
        if not self.plate:
            return
        # A size given in its own right comes before the same one given as a multiple of another.
        named = {w: sorted(found.get((region, w), []), key=lambda got: got[1]["times_of"] != "none") for w in ("length", "width", "side", "diameter")} if region else {}
        sides = [many[0] for many in (named.get("length", []), named.get("width", [])) if many]
        if not sides and named.get("side"):
            sides = [named["side"][0]] * 2
        if not sides:
            if named.get("diameter"):
                self.setup["round"] = named["diameter"][0][0].text
                shown.flag("round_region", f"The free region is round, {named['diameter'][0][0].text} across. The plate page takes rectangles.")
            elif ("part", "ratio") in found:
                shown.flag("size_missing", f"Only the ratio of the sides is given ({found[('part', 'ratio')][0][0].text}). What are the length and the width?", "missing")
            else:
                shown.flag("size_missing", "The length and the width are not in the words. What are they?", "missing")
            return
        if len(sides) == 1:
            shown.flag("size_missing", "Only one side is given. What is the other?", "missing")
            return
        scaled = self._multiples(sides, found)
        (first, a), (second, b) = sides
        turned = a["axis"] == "y" or b["axis"] == "x"
        stated = any(e["axis"] != "not_said" for e in (a, b))
        if self.choices.get("sides") in ("first_x", "first_y"):
            turned, stated = self.choices["sides"] == "first_y", True
        x, y = (1, 0) if turned else (0, 1)
        texts = [first.text, second.text]
        self.setup["x"], self.setup["y"] = ({"text": texts[i], "si": None if scaled[i] is None else str(scaled[i])} for i in (x, y))
        self.setup["x_named"] = stated
        if not stated and scaled[0] != scaled[1]:
            shown.line(f"x runs along the {texts[0]} side", "")
            shown.flag("x_assumed", f"The statement does not say which side is x. I take the first one, {texts[0]}.", "assumed",
                       key="sides", options=[("first_x", f"x along {texts[0]}"), ("first_y", f"x along {texts[1]}")])

    def _worked(self, got: Quantity, entry: dict[str, Any], found: dict) -> tuple[Decimal | None, Decimal | None]:
        """A size in SI, and the size it is a multiple of where it is given as one."""
        if entry["times_of"] == "none":
            return got.si, None
        base = next((q.si for (_, w), many in found.items() if w == entry["times_of"] for q, e in many if e["times_of"] == "none"), None)
        if base is None and entry["times_of"] == "thickness":
            base = self._by_plies(found)
        times = got.value * (got.known.si if got.known is not None and got.known.measures == "share" else 1)
        return None if base is None else times * base, base

    def _by_plies(self, found: dict) -> Decimal | None:
        """The laminate's thickness from its plies, where the words give a ply's thickness and one count of plies; None when they do not."""
        each = [q.si for (of, w), many in found.items() if w == "ply_thickness" and of in ("part", "larger", "free") for q, e in many if e["times_of"] == "none"
                and not e["only_for"].strip()]
        own = self._own_ply()[1]
        ply = each[0] if len(each) == 1 else own if not each else None
        pick = self.choices.get("layup", "")
        entries = self.raw["layups"][int(pick): int(pick) + 1] if pick.isdigit() else self.raw["layups"]
        counts = set()
        for entry in entries:
            if entry["form"] == "list":
                counts.add(0 if any(p["thickness"].strip() for p in entry["plies"]) else len(entry["plies"]))
                continue
            try:
                counts.add(len(expanded(entry["code"]).plies))
            except NotACode:
                counts.add(0)
        count = counts.pop() if len(counts) == 1 else 0
        return ply * count if ply is not None and count else None

    def _one_size(self, many: list, found: dict) -> bool:
        """Whether every way the statement gives one size comes to the same size."""
        first, held = many[0]
        size = self._worked(first, held, found)[0]
        for got, entry in many[1:]:
            other = self._worked(got, entry, found)[0]
            if size is None or other is None:
                if (first.value, first.unit, held["times_of"]) != (got.value, got.unit, entry["times_of"]):
                    return False
                continue
            alike = first.unit == got.unit and held["times_of"] == entry["times_of"]
            if size != other if alike or not size else abs(other / size - 1) > APART:
                return False
        return True

    def _multiples(self, sides: list, found: dict) -> list[Decimal | None]:
        """The two sides in SI, one given as a multiple of another size worked out from it."""
        made: list[Decimal | None] = []
        for got, entry in sides:
            size, base = self._worked(got, entry, found)
            made.append(size)
            if size is None and entry["times_of"] != "none":
                self.shown["size"].flag("size_missing", f"The {entry['what'].replace('_', ' ')} is given as {got.text} times the {entry['times_of']}, and I cannot tell the "
                                        f"{entry['times_of']} from the words. What is it?", "missing")
            if base is not None and size is not None:
                share = got.known is not None and got.known.measures == "share"
                self.shown["size"].line(f"{got.text} {'of' if share else 'times'} {_mm(base)} is {_mm(size)}", entry["quote"])
        return made

    def _thickness(self, found: dict, shown: Shown) -> None:
        plies = found.get(("part", "ply_thickness"), []) + found.get(("larger", "ply_thickness"), []) + found.get(("free", "ply_thickness"), [])
        whole = found.get(("part", "thickness"), []) + found.get(("free", "thickness"), []) + found.get(("larger", "thickness"), [])
        made = [(q, e, self._worked(q, e, found)[0]) for q, e in plies]
        for got, _, size in made:
            if size is not None and not PLY[0] <= size <= PLY[1]:
                words = f"A ply {got.text} thick is {_mm(size)}, which no usual ply is. Is the unit right?"
                shown.flag("ply_thickness_odd", words)
                self.shown["units"].flag("ply_thickness_odd", words)
        total = self._worked(*whole[0], found)[0] if whole else None
        if total is not None:
            self.setup["thickness"] = {"text": whole[0][0].text, "si": str(total)}
        self.setup["ply_thickness"] = [{"text": q.text, "si": None if size is None else str(size), "only_for": e["only_for"]} for q, e, size in made]

    def _sandwich(self, found: dict, shown: Shown) -> None:
        """A sandwich's own thicknesses, one face sheet's and the core's, apart from a ply's and the plate's."""
        held = {of: next(((q.text, self._worked(q, e, found)[0]) for (o, w), many in found.items() if o == of and w in ("thickness", "ply_thickness") for q, e in many), None) for of in ("face_sheet", "core")}
        if not any(o in held for o, _ in found) and not any(m["of"] == "core" for m in self.raw["material"]):
            return
        self.setup["sandwich"] = {of: None if got is None or got[1] is None else {"text": got[0], "si": str(got[1])} for of, got in held.items()}
        face, core = self.setup["sandwich"]["face_sheet"], self.setup["sandwich"]["core"]
        whole = self.setup.get("thickness")
        if face and core and whole:
            total = 2 * Decimal(face["si"]) + Decimal(core["si"])
            if abs(total / Decimal(whole["si"]) - 1) > APART:
                shown.flag("thickness_differs", f"Two face sheets and the core make {_mm(total)}, and the statement says the plate is {whole['text']}. Which is right?")

    def _some_thickness(self) -> bool:
        """Whether a thickness is read that a ply's can be told from: the plate's, a ply's, or a sandwich's face sheet's."""
        return bool(self.setup.get("thickness") or self.setup.get("ply_thickness") or (self.setup.get("sandwich") or {}).get("face_sheet"))

    def layup(self) -> None:
        shown = self.shown["layup"]
        layups = self.raw["layups"]
        if not layups:
            shown.flag("layup_missing", "The plies are not in the words. What is the layup?", "missing")
            if not self._some_thickness():
                self._no_thickness()
            return
        made: list[dict[str, Any]] = []
        for n, entry in enumerate(layups):
            stack = self._stack(entry, shown, f"layup {n + 1}" if len(layups) > 1 else "the layup")
            if stack is not None:
                made.append(stack)
        self.setup["layups"] = made
        if len(layups) > 1:
            pick = self.choices.get("layup", "")
            if pick.isdigit() and int(pick) < len(made):
                self.setup["layup"] = made[int(pick)]
                shown.line(f"Set up: {made[int(pick)]['name']}")
            else:
                shown.flag("several", f"The statement gives {len(layups)} layups. Which one should I set up?",
                           **({"key": "layup", "options": [(str(k), m["name"]) for k, m in enumerate(made)]} if made else {}))
        elif made:
            self.setup["layup"] = made[0]
        if not made and not self._some_thickness():
            self._no_thickness()

    def _library(self, entry: dict[str, Any]) -> list[dict[str, Any]]:
        """The library's materials that a named one may be: with its weave where the name, or its quote, says it is woven or a tape, and
        of either kind where only the rest of the statement speaks of a weave."""
        words = f"{entry['name']} {entry['quote']}"
        woven, tape = bool(WOVEN.search(words)), bool(TAPE.search(words))
        if woven == tape:
            return library_named(entry["name"], both=woven or bool(WOVEN.search(self.statement)))
        return library_named(entry["name"], woven)

    def _own_ply(self) -> tuple[dict[str, Any] | None, Decimal | None]:
        """The library's row of the one material named that holds a ply's thickness, and that thickness in SI where the words, or a pick,
        call for it."""
        plies = [m for m in self.raw["material"] if m["of"] == "ply" and m["given"] in ("elsewhere", "name_only")]
        rows = self._library(plies[0]) if len(plies) == 1 else []
        rows = [row for row in rows if row["Id"] == self.choices.get("material")] or rows
        if len(rows) != 1 or rows[0].get("Ply thickness (mm)") is None:
            return None, None
        wanted = plies[0].get("usual_ply") or self.choices.get("own_ply") == "yes"
        return rows[0], _row_ply(rows[0]) / 1000 if wanted else None

    def _no_thickness(self) -> None:
        row, own = self._own_ply()
        if row is not None:
            rows, thick = [row], _row_ply(row)
            if own is not None:
                self.setup["ply_thickness"] = [{"text": f"{thick} mm", "si": str(thick / 1000), "only_for": ""}]
                self.shown["size"].line(f"Each ply {thick} mm, as the library gives for {rows[0]['Name']}")
            else:
                self.shown["size"].flag("thickness_missing", f"No thickness is in the words. The library gives {thick} mm for a ply of {rows[0]['Name']}. "
                                        "Is that the one?", "missing", key="own_ply", options=[("yes", f"{thick} mm a ply")])
            return
        self.shown["size"].flag("thickness_missing", "No thickness is in the words, for a ply or for the plate. How thick is one ply?", "missing")

    def _stack(self, entry: dict[str, Any], shown: Shown, what: str) -> dict[str, Any] | None:
        written = entry["written"].strip()
        count = number(entry["count"]) if entry["count"].strip() else None
        if entry["count_quote"].strip():
            self.quoted(entry["count_quote"], f"the ply count of {what}")
        if written:
            self.quoted(written, what)
        if entry["first"] != "not_said":
            self.quoted(entry["first_quote"], f"the face {what} starts from")
        plies_text = f", {_plain(count)} plies" if count is not None else ""
        if entry["form"] == "class":
            shown.line(f"{written}{plies_text}", written)
            shown.flag("class_only", f"{written or 'The name'} says which angles there are, not their order. What is the ply order?", "missing")
            return None
        if entry["form"] == "list":
            stack = self._list(entry, what)
        else:
            if not same_code(written, entry["code"]):
                self.refuse(f"{what}: the code {entry['code']!r} is not {written!r} with its counts marked; change nothing else")
                return None
            try:
                stack = expanded(entry["code"])
            except NotACode as why:
                shown.line(written, written)
                shown.flag("layup_not_read", f"I cannot list the plies of {written}: {why}. What is the ply order?", "missing")
                return None
        if stack is None:
            return None
        name = written if entry["form"] == "code" else f"{len(stack.plies)} plies as listed"
        shown.line(f"{name}: {len(stack.plies)} plies, {_stack_words(stack.plies)}", written or entry["count_quote"])
        self._stack_flags(entry, stack, count, shown, name)
        first = self.choices.get("first") or (entry["first"] if entry["first"] != "not_said" else "bottom")
        plies = stack.plies if first == "bottom" else stack.plies[::-1]
        self._sum(entry, stack, shown, name)
        if first == "top" and "ply_thicknesses" in self.setup:
            self.setup["ply_thicknesses"].reverse()  # bottom ply first, as the plies
        of = list(stack.of if first == "bottom" else stack.of[::-1])
        if of:
            shown.line(f"Each ply's material as the statement names it: {'/'.join(name or 'not named' for name in stack.of)}")
        return {"name": name, "plies": [_angle(a) for a in plies], "of": of, "symmetric": stack.symmetric, "first": first, "case": entry["case"]}

    def _list(self, entry: dict[str, Any], what: str) -> Stack | None:
        angles: list[float] = []
        for k, ply in enumerate(entry["plies"], start=1):
            text = ply["angle"].strip()
            value = {"x": Decimal(0), "y": Decimal(90)}.get(text.lower()) if text.lower() in ("x", "y") else number(text.replace("°", ""))
            if value is None or abs(value) > 90:
                self.refuse(f"{what}: ply {k}'s angle {text!r} is not an angle from -90 to 90, or x or y")
                return None
            if text.lower() not in ("x", "y") and not writes(self.statement, text.replace("°", "").lstrip("+")) \
                    and not writes(self.statement, text.lstrip("+-−")):
                self.refuse(f"{what}: the statement does not write ply {k}'s angle {text}")
            angles.append(float(value) or 0.0)
        if not angles:
            self.refuse(f"{what} is a list with no ply in it")
            return None
        of = tuple(ply["material"].strip() for ply in entry["plies"])
        for name in dict.fromkeys(filter(None, of)):
            self.quoted(name, f"the material of a ply of {what}")
        return Stack(tuple(angles), False, (), of if any(of) else ())

    def _stack_flags(self, entry: dict[str, Any], stack: Stack, count: Decimal | None, shown: Shown, name: str) -> None:
        if count is not None and int(count) != len(stack.plies):
            shown.flag("count_differs", f"The statement says {_plain(count)} plies and {name} lists {len(stack.plies)}. Which is right?")
        for mark, before in stack.marks:
            shown.flag("mark_not_ply", f"{mark} after ply {before} of {name} is not an angle. I read it as something between two plies, not a ply.")
        if not stack.balanced:
            shown.flag("unbalanced", f"{name} has a + or − ply with no partner. Is that as you mean it, or was a sign lost?")
        if not stack.symmetric and entry["first"] == "not_said" and "first" not in self.choices:
            shown.flag("face_assumed", f"{name} is not symmetric, and the statement does not say which face the list starts from. I take the bottom.",
                       "assumed", key="first", options=[("bottom", "First ply at the bottom"), ("top", "First ply at the top")])

    def _sum(self, entry: dict[str, Any], stack: Stack, shown: Shown, name: str) -> None:
        """The laminate's thickness from its plies, beside the one stated."""
        single = [p for p in self.setup.get("ply_thickness", []) if p["si"]]
        each = [self.quantity({"value": p["thickness"], "unit": p["unit"]}, f"ply {k} thickness", "layup", "length")
                for k, p in enumerate(entry["plies"], start=1) if p["thickness"].strip()]
        stated = self.setup.get("thickness")
        total = None
        if each and len(each) == len(stack.plies) and all(q is not None and q.si is not None for q in each):
            sizes = [q.si for q in each if q is not None and q.si is not None]
            total = sum(sizes, Decimal(0))
            if not all(PLY[0] <= s <= PLY[1] for s in sizes):
                words = f"A ply {each[0].text if each[0] else ''} thick is {_mm(sizes[0])}, which no usual ply is. Is the unit right?"
                shown.flag("ply_thickness_odd", words)
                self.shown["units"].flag("ply_thickness_odd", words)
            self.setup["ply_thicknesses"] = [str(s) for s in sizes]
        elif len({p["si"] for p in single}) == 1:
            total = Decimal(single[0]["si"]) * len(stack.plies)
        if total is not None and stated is not None and "sandwich" not in self.setup:
            apart = abs(total / Decimal(stated["si"]) - 1)
            if apart > APART:
                self.shown["size"].flag("thickness_differs", f"{len(stack.plies)} plies make {_mm(total)}, and the statement says the plate is "
                                        f"{stated['text']}. Which should I use?", key="thickness", options=[("plies", "The plies"), ("stated", stated["text"])])
        if total is None and not self._some_thickness():
            self._no_thickness()
        elif total is None and len(single) > 1 and not all(p["only_for"] for p in single):
            self.shown["size"].flag("several", f"The statement gives several ply thicknesses: {'; '.join(p['text'] for p in single)}. Which one should I set up?")

    def zero(self) -> None:
        shown, raw = self.shown["zero"], self.raw["zero"]
        along = raw["along"]
        if along != "not_said":
            self.quoted(raw["quote"], "the 0° direction")
        pick = self.choices.get("zero")
        if pick in ("x", "y"):
            self.setup["zero"] = pick
            shown.line(f"0° runs along {pick}, as you chose")
        elif along in ("x", "y"):
            self.setup["zero"] = along
            shown.line(f"0° runs along {along}", raw["quote"])
        elif along in ("long_side", "short_side"):
            self._zero_by_side(along, raw["quote"], shown)
        elif along == "load":
            component = next((c for c in (e["component"] for e in self.raw["loads"]) if c in ("x", "y")), "x")
            self.setup["zero"] = component
            shown.line(f"0° runs along the load, which I put along {component}", raw["quote"])
        elif along == "other":
            shown.line("0° is named by something else", raw["quote"])
            self._zero_choice(shown, "zero_other", f"The statement measures 0° from this: {raw['quote']}. Is that along x or along y?", "check")
        else:
            self.setup["zero"] = "x"
            size = self.setup.get("x", {}).get("text", "")
            where = f"x, the {size} side" if size else "x"
            shown.line(f"0° runs along {where}")
            if self.setup.get("x_named"):
                self._zero_choice(shown, "zero_assumed", f"The statement names the x-axis but does not say what 0° is measured from. I take {where}.", "assumed")
            else:
                self._zero_choice(shown, "zero_assumed", f"The statement does not say which way 0° runs. I take {where}.", "assumed")
        if raw["positive"] != "not_said":
            self.setup["positive"] = raw["positive"]
            shown.line(f"Angles are positive {raw['positive'].replace('_', '-')}")
        elif any(float(a) % 90 for m in self.setup.get("layups", []) for a in m["plies"]) and not all(
                Stack(tuple(float(a) for a in m["plies"]), False).balanced for m in self.setup.get("layups", [])):
            shown.flag("positive_assumed", "The + and − plies do not cancel, and the statement does not say which way + turns. I take counter-clockwise from 0°, seen from the top.",
                       "assumed")

    @staticmethod
    def _zero_choice(shown: Shown, code: str, words: str, state: str) -> None:
        shown.flag(code, words, state, key="zero", options=[("x", "0° along x"), ("y", "0° along y")])

    def _zero_by_side(self, along: str, quote: str, shown: Shown) -> None:
        sides = {axis: self.setup.get(axis, {}).get("si") for axis in ("x", "y")}
        name = "long" if along == "long_side" else "short"
        if None in sides.values() or sides["x"] == sides["y"]:
            shown.line(f"0° runs along the {name} side", quote)
            self._zero_choice(shown, "zero_side_unclear", f"0° runs along the {name} side, and I cannot tell which side that is.", "check")
            return
        longer = "x" if Decimal(sides["x"]) > Decimal(sides["y"]) else "y"
        axis = longer if along == "long_side" else ("y" if longer == "x" else "x")
        self.setup["zero"] = axis
        shown.line(f"0° runs along the {name} side, {self.setup[axis]['text']}, which is {axis}", quote)

    def supports(self) -> None:
        shown = self.shown["supports"]
        if not self.plate:
            shown.line("None: this is a laminate under loads per width, with no edges to hold")
            return
        held: list[dict[str, Any]] = []
        silent: list[str] = []
        sliding: list[str] = []
        bends, slides = self._bends_only(), self.choices.get("slides")
        picked = self.choices.get("supports")
        for entry in self._told_edges(shown) or ([_ALL_EDGES | {"rotation": "held" if picked == "clamped" else "free"}] if picked in ("simple", "clamped") else []):
            where = entry["where"].replace("_", " ")
            self.quoted(entry["quote"], f"the support of {where}", needed=picked is None)
            if entry["where"] == "point":
                shown.line("One point is fixed. That only stops the part from drifting; its edges are free", entry["quote"])
                held.append({**{k: entry[k] for k in ("where", "deflection", "rotation", "normal", "along")}})
                continue
            if bends and entry["deflection"] == "held" and entry["rotation"] == "free" and entry["along"] == "not_said":
                if slides in ("held", "free"):
                    entry = {**entry, "along": slides, "through": "yes" if slides == "held" else entry["through"]}
                else:
                    sliding.append(where)
            says_ = []
            for part, name in (("deflection", "deflection"), ("rotation", "rotation"), ("normal", "movement across the edge"), ("along", "movement along the edge")):
                choice = self.choices.get("in_plane") if part in ("normal", "along") and entry[part] == "not_said" else None
                value = choice if choice in ("held", "free") else entry[part]
                entry = {**entry, part: value}
                if value != "not_said":
                    says_.append(f"{name} {value}")
            shown.line(f"{where.capitalize()}: {', '.join(says_) or entry['word']}", entry["quote"])
            if entry["fixture"]:
                shown.flag("fixture", f"The support is a test rig ({entry['word'] or entry['quote']}). I read what it holds as shown.")
            if entry["deflection"] == "not_said" or entry["rotation"] == "not_said":
                shown.flag("support_unclear", f"The words for {where} do not say whether it can {'deflect' if entry['deflection'] == 'not_said' else 'rotate'}.")
            free = entry["deflection"] == entry["rotation"] == "free" and "held" not in (entry["normal"], entry["along"])
            if entry["where"] not in self._KNOWN:
                if free:  # "the other three edges are free": nothing is held there, so which they are changes nothing
                    continue
                if not any(f["code"] == "which_edge" and "choice" in f for f in shown.flags):  # one pick settles the others
                    shown.flag("which_edge", f"Which edge is meant by {entry['quote']}?")
            if "not_said" in (entry["normal"], entry["along"]) and where not in sliding and not free:
                silent.append(where)
            held.append({k: entry[k] for k in ("where", "deflection", "rotation", "normal", "along", "through")})
        self.setup["supports"] = held
        if not held and self._in_plane_only():
            shown.flag("edges_free", "The statement holds no edge, and every load acts in the plane. I leave the edges free and only stop the plate "
                       "from drifting, which puts no force in it.", "assumed")
        elif not held:
            shown.flag("supports_missing", "The words do not say how the edges are held. How are they?", "missing", key="supports",
                       options=[("simple", "Simply supported all round"), ("clamped", "Clamped all round")])
        elif sliding:
            words = (f"The statement does not say whether {' and '.join(dict.fromkeys(sliding))} can slide along their own length. Where they can, the plate "
                     "twists a little at its edges")
            options = [("held", "Held along their length"), ("free", "Free to slide along it")]
            if self._thin() and self._away_from_shear():
                shown.flag("in_plane_not_said", f"{words}. On a plate this thin that moves what is asked by about 1 % at most, so I leave them free.",
                           "assumed", key="slides", options=options)
            else:
                shown.flag("in_plane_not_said", f"{words}, which changes the shear there and, in a thicker plate, the deflection. Which is it?", "check",
                           key="slides", options=options)
        elif silent:
            how = "in the plane" if any(h["along"] == "not_said" for h in held if h.get("through")) else "across themselves in the plane"
            words = f"The statement does not say whether {' and '.join(dict.fromkeys(silent))} can move {how}."
            options = [("free", "Free to move in the plane"), ("held", "Held in the plane")]
            if bends:
                shown.flag("in_plane_not_said", f"{words} With symmetric plies and only a load across the plate it changes nothing in a linear "
                           "analysis, so I leave it free.", "assumed", key="in_plane", options=options)
            else:
                shown.flag("in_plane_not_said", words, "check", key="in_plane", options=options)
        if any(h.get("along") == "held" and h.get("rotation") == "free" and h.get("through") == "not_said" for h in held):
            through = self.choices.get("through")
            if through in ("yes", "no"):
                for h in held:
                    if h.get("through") == "not_said":
                        h["through"] = through
                shown.line("Held along the edge " + ("over the whole thickness" if through == "yes" else "at mid-thickness only"))
            else:
                shown.flag("through_assumed", "The statement holds an edge from moving along itself and does not say at which height. I take the whole "
                           "thickness.", "assumed", key="through", options=[("yes", "The whole thickness"), ("no", "Mid-thickness only")])

    _KNOWN = frozenset({"all_edges", *SIDES, "loaded_edges", "unloaded_edges", "long_edges", "short_edges", "hole_edge", "point"})

    def _pairs(self, which: str, length: Decimal | None = None) -> list[tuple[str, str]]:
        """The pairs of facing edges that are the longer ones, the shorter ones, or as long as told; both pairs when nothing tells them apart."""
        pairs = {"y": ("x_low", "x_high"), "x": ("y_low", "y_high")}  # by the side each runs along
        x, y = ((self.setup.get(a) or {}).get("si") for a in ("x", "y"))
        if x is None or y is None or (which == "" and length is None):
            return list(pairs.values())
        sides = {"x": Decimal(x), "y": Decimal(y)}
        want = length if length is not None else max(sides.values()) if which == "long" else min(sides.values())
        return [pairs[a] for a in ("y", "x") if want > 0 and abs(sides[a] / want - 1) <= APART]

    def _told_edges(self, shown: Shown) -> list[dict[str, Any]]:
        """The supports with each edge the words tell by its length, by the edge that faces it or as the rest put on x and y. Of two facing
        edges either may be the one meant: the plate turned half round is the same plate. So one is taken, unless something else is
        placed along the plate; then it is asked. What the words do not settle keeps its name, and is asked about."""
        made = [dict(entry) for entry in self.raw["supports"]]
        loads = [e for e in self.raw["loads"] if e["on"] == "edges"]
        ways = {e["component"] for e in loads if e["component"] in ("x", "y")}
        used = {e["where"] for e in made if e["where"] in SIDES} | {e.get("edge") for e in loads if e.get("edge") in SIDES}
        used |= self._long_short(made, ways)
        placed = any(p[axis].strip() not in ("", "center") for p in self.raw["places"] for axis in ("x", "y"))
        picked = False  # one pick settles one support
        for e in made:
            if e["where"] not in ("one_edge", "one_long_edge", "one_short_edge", "two_edges"):
                continue
            size, known = number(e["length"]) if e.get("length", "").strip() else None, unit(e["unit"]) if e.get("unit", "").strip() else None
            if size is not None and not writes(self.statement, e["length"]):
                self.refuse(f"the support {e['quote']!r}: the statement does not write the length {e['length']}")
            long = size * known.si if size is not None and known is not None and known.measures == "length" else None
            pairs = self._pairs({"one_long_edge": "long", "one_short_edge": "short"}.get(e["where"], ""), long)
            if e["where"] == "two_edges":
                pick = next((p for p in pairs if p[0][0] == self.choices.get("edge")), pairs[0] if len(pairs) == 1 else None)
                if pick:
                    e["where"], e["with"] = pick
                    used |= set(pick)
                else:
                    shown.flag("which_edge", f"Which edges are meant by {e['quote']}?", key="edge", options=[("x", "The two at the ends of x"), ("y", "The two at the ends of y")])
                continue
            may = [edge for pair in pairs for edge in pair if edge not in used]
            pick = None
            if len(may) == 1 or (len(pairs) == 1 and len(may) == 2 and not placed):
                pick = may[0]
                if len(may) == 2:
                    shown.line(f"Either of the two facing edges gives the same plate, so I take {SIDES[pick][0].lower()}{SIDES[pick][1:]}")
            elif not picked and self.choices.get("edge") in may:
                pick, picked = self.choices["edge"], True
            if pick:
                e["where"] = pick
                used.add(pick)
            elif may and not picked and not any(f["code"] == "which_edge" for f in shown.flags) and not (
                    e["deflection"] == e["rotation"] == "free" and not any(o["where"] in ("other_edges", "opposite_edge") for o in made)):
                shown.flag("which_edge", f"Which edge is meant by {e['quote']}?", key="edge", options=[(edge, SIDES[edge]) for edge in may])
        for e in made:
            single = [o["where"] for o in made if o is not e and o["where"] in SIDES and "with" not in o]
            if e["where"] == "opposite_edge" and len(single) == 1:
                e["where"] = FACING[single[0]]
                used.add(e["where"])
        rest = [edge for edge in SIDES if edge not in {w for e in made for w in (e["where"], e.get("with"))} | self._long_short(made, ways)]
        out = []
        for e in made:
            both = e.pop("with", None)
            if e["where"] == "other_edges" and rest and len(made) > 1 and all(o is e or o["where"] in self._KNOWN for o in made):
                out += [{**e, "where": edge} for edge in rest]
                continue
            out += [e, {**e, "where": both}] if both else [e]
        return out

    def _long_short(self, made: list[dict[str, Any]], ways: set[str]) -> set[str]:
        """The edges that supports named by their length or their load hold."""
        found: set[str] = set()
        for e in made:
            if e["where"] in ("long_edges", "short_edges") and len(pairs := self._pairs(e["where"].split("_")[0])) == 1:
                found |= set(pairs[0])
            if e["where"] in ("loaded_edges", "unloaded_edges") and len(ways) == 1:
                found |= {"x_low", "x_high"} if (ways == {"x"}) == (e["where"] == "loaded_edges") else {"y_low", "y_high"}
        return found

    def _bends_only(self) -> bool:
        """Whether nothing the statement says makes the plate stretch in its plane: every layup symmetric, and every load across the plate."""
        made, each = self.setup.get("layups", []), self.setup.get("ply_thicknesses", [])
        loads = [e for e in self.raw["loads"] if e["value"].strip() or e["relation"].strip() or e["varies"]]
        return (bool(made) and all(m["symmetric"] for m in made) and each == each[::-1] and bool(loads)
                and all(e["quantity"] == "pressure" or (e["quantity"] in ("force", "displacement") and e["component"] == "z") for e in loads))

    def _thin(self) -> bool:
        """Whether the plate's shorter side is at least a hundred times its thickness, as far as both are read."""
        sides = [Decimal(side["si"]) for side in (self.setup.get("x"), self.setup.get("y")) if side and side["si"] is not None]
        whole, plies = self.setup.get("thickness"), (self.setup.get("layup") or {}).get("plies", [])
        each = [Decimal(ply["si"]) for ply in self.setup.get("ply_thickness", []) if ply["si"] is not None]
        thick = Decimal(whole["si"]) if whole else sum((Decimal(s) for s in self.setup.get("ply_thicknesses", [])), Decimal(0)) or max(each, default=Decimal(0)) * len(plies)
        return len(sides) == 2 and thick > 0 and min(sides) >= THIN * thick

    def _away_from_shear(self) -> bool:
        """Whether all that is asked is a deflection, or a stress or strain that stretches: what an edge sliding along itself hardly moves."""
        asks = [e for e in self.raw["asks"] if e["quantity"] != "reliability"]  # which asks for no value
        return bool(asks) and all(e["quantity"] == "deflection" or (("stress" in e["quantity"] or "strain" in e["quantity"])
                                                                               and e["component"] in ("x", "y", "11", "22")) for e in asks)

    def _in_plane_only(self) -> bool:
        """Whether every load pulls or shears the plate in its own plane and no question needs to know how its edges are held."""
        loads = [e for e in self.raw["loads"] if e["value"].strip() or e["relation"].strip() or e["varies"]]
        return (bool(loads) and not {e["quantity"] for e in self.raw["asks"]} & {"buckling_load", "mode_shape", "frequency"}
                and all(e["quantity"] in ("force_per_length", "stress", "force", "displacement") and e["component"] in ("x", "y", "xy") for e in loads))

    def loads(self) -> None:
        shown = self.shown["loads"]
        entries = self.raw["loads"]
        valued = {(e["quantity"], e["component"]) for e in entries if e["value"].strip()}
        kept: list[dict[str, Any]] = []
        ends: dict[str, Quantity] = {}
        for entry in entries:
            name = {"force_per_length": "load per width", "moment_per_length": "moment per width", "temperature_change": "temperature change"}.get(
                entry["quantity"], entry["quantity"])
            axis = {"x": " x", "y": " y", "xy": " xy", "z": "", "not_said": ""}[entry["component"]]
            what = f"{name}{axis}"
            self.quoted(entry["quote"], f"the {what}")
            hung = entry["quantity"] == "force" and (mass := unit(entry["unit"]) if entry["unit"].strip() else None) is not None and mass.measures == "mass"
            got = self.quantity(entry, what, "loads", None if hung else MEASURED.get(entry["quantity"]))
            if entry["quantity"] == "temperature" and got is not None and entry["role"] in ("start", "end"):
                ends[entry["role"]] = got
                shown.line(f"{'From' if entry['role'] == 'start' else 'To'} {got.text}", entry["quote"])
                continue
            sense = ("" if entry["sense"] == "not_said" else f", {entry['sense']}") + {
                "sine": ", as a half sine wave each way", "other": ", not even"}.get(entry["shape"], "")
            place = f", {entry['place']}" if entry["place"].strip() else ""
            case = f" ({entry['case']})" if entry["case"].strip() else ""
            if got is None and not entry["relation"].strip():
                if any(q == entry["quantity"] and (c == entry["component"] or "not_said" in (c, entry["component"])) for q, c in valued):
                    continue  # named here, its number given elsewhere
                if self._told_again(entry):
                    continue
                shown.line(f"{what.capitalize()}{sense}{place}{case}, no size given", entry["quote"])
                if entry["varies"]:
                    shown.flag("load_to_find", f"The {what} has no size: it is the load to be found or changed.", "check")
                else:
                    shown.flag("load_missing", f"The {what} has no size. How large is it?", "missing")
            elif got is None:
                shown.line(f"{what.capitalize()} {entry['relation']}{sense}{case}", entry["quote"])
            else:
                if not entry["unit"].strip() and got.value != 0:
                    self.unitless.append(what)
                to = f" to {entry['to']}" if got.to is not None else ""
                relation = f" ({entry['relation']})" if entry["relation"].strip() else ""
                shown.line(f"{what.capitalize()} {entry['value']}{to} {entry['unit']}".rstrip() + f"{sense}{place}{relation}{case}", entry["quote"])
                if got.to is not None:
                    shown.flag("several", f"The {what} runs from {entry['value']} to {entry['to']} {entry['unit']}, so this is a set of runs.")
            si = None if got is None else got.si
            if hung and si is not None:
                si *= GRAVITY
                shown.line(f"Its weight is {_plain(si)} N, at 9.80665 m/s²", entry["quote"])
            way, edge = self._over_an_edge(entry, what, shown)
            kept.append({**{k: entry[k] for k in ("quantity", "value", "to", "unit", "on", "sense", "shape", "relation", "varies", "place", "case")},
                         "component": way, "edge": edge, "si": None if si is None else str(si)})
        if ends:
            self._change(ends, shown, kept)
        for quote in self.raw["not_static"]:
            self.quoted(quote, "what is not a static load")
            shown.line(f"Not a static load, so not set up: {quote}", quote)
        if self.raw["not_static"]:
            shown.flag("not_static", "The statement has a load or a condition that a static run does not take. It is listed here and left out.",
                       "check" if kept else "missing")
        self.setup["loads"] = kept
        asked = {entry["quantity"] for entry in self.raw["asks"]}
        if not kept and asked and asked <= NO_LOAD and not self.plate:
            shown.line("None needed: only the laminate's own constants are asked")
        elif not kept:
            shown.flag("loads_missing", "No load is in the words. What acts on the plate?", "missing")

    def _over_an_edge(self, entry: dict[str, Any], what: str, shown: Shown) -> tuple[str, str]:
        """Which way a load on the edges acts, and the edge that one across the plate acts on, each asked where the words leave it open."""
        way, edge = entry["component"], entry.get("edge", "not_said")
        if entry["on"] != "edges" or entry["quantity"] not in ("force", "force_per_length", "stress"):
            return way, edge
        if way == "not_said" and entry["sense"] in ("up", "down"):
            way = "z"
        if way == "not_said":
            ways = {"x": "Along x, in the plane", "y": "Along y, in the plane", "xy": "As a shear in the plane", "z": "Across the plate, out of its plane"}
            may = ("x", "y") if entry["sense"] in ("tension", "compression") else ("xy", "z") if entry["sense"] == "shear" else ("x", "y", "z")
            way = self.choices.get("load_way", way) if self.choices.get("load_way") in may else way
            if way == "not_said":
                shown.flag("load_way", f"The words do not say which way the {what} acts.", key="load_way", options=[(k, ways[k]) for k in may])
        if way != "z":
            return way, edge
        names = SIDES
        if edge not in names:
            held = {side for s in self.setup.get("supports", []) if s["deflection"] == "held" for side in (names if s["where"] == "all_edges" else [s["where"]])}
            free = [side for side in names if side not in held]
            if edge == "free_edge" and len(free) == 1 and held <= set(names):
                edge = free[0]
            elif edge == "opposite_edge" and len(held) == 1 and held <= set(names):
                edge = FACING[next(iter(held))]
            elif edge == "opposite_edge" and any(f["code"] == "which_edge" for f in self.shown["supports"].flags):
                return way, "not_said"  # which edge is held is asked first, and settles this one
            elif self.choices.get("load_edge") in names:
                edge = self.choices["load_edge"]
            else:
                shown.flag("load_edge", f"Which edge does the {what} act on?", key="load_edge", options=[(side, names[side]) for side in free or names])
                return way, "not_said"
            shown.line(f"{names[edge]} carries it")
        return way, edge

    def _told_again(self, entry: dict[str, Any]) -> bool:
        """Whether a load with no size is one that has its size elsewhere under another name: "loaded in compression" beside 500 N/mm. Both
        act in the plane, and neither their directions, their senses nor the parts of the problem they belong to differ."""
        def in_plane(e: dict[str, Any]) -> bool:
            return e["quantity"] in ("force", "force_per_length", "stress", "displacement") and e["component"] != "z" and e["sense"] not in ("up", "down")

        def way(e: dict[str, Any]) -> str:  # it shears the plate, pulls or presses it, or the words do not say
            if e["component"] == "xy" or e["sense"] == "shear":
                return "shear"
            return "pull" if e["component"] in ("x", "y") or e["sense"] != "not_said" else ""

        if entry["varies"] or not in_plane(entry):
            return False
        return any(e["value"].strip() and in_plane(e) and e["case"] == entry["case"] and (way(e) == way(entry) or "" in (way(e), way(entry)))
                   and all(e[k] == entry[k] or "not_said" in (e[k], entry[k]) for k in ("component", "sense")) for e in self.raw["loads"])

    def _change(self, ends: dict[str, Quantity], shown: Shown, kept: list[dict[str, Any]]) -> None:
        if set(ends) != {"start", "end"}:
            only = next(iter(ends.values()))
            shown.flag("temperature_one_end", f"Only one temperature is given, {only.text}. What does it change from or to?", "missing")
            return
        start, end = ends["start"], ends["end"]
        if start.known is None or end.known is None or start.known.si != end.known.si:
            shown.flag("temperature_units", f"The two temperatures, {start.text} and {end.text}, are not in one unit.")
            return
        change = end.value - start.value
        shown.line(f"Temperature change {_plain(change)} {end.unit}, from {start.text} to {end.text}")
        kept.append({"quantity": "temperature_change", "component": "not_said", "value": _plain(change), "to": "", "unit": end.unit, "on": "body",
                     "sense": "not_said", "shape": "uniform", "relation": "", "varies": False, "place": "", "case": "", "si": str(change * end.known.si)})

    def places(self) -> None:
        shown = self.shown["places"]
        kept = []
        for entry in self.raw["places"]:
            self.quoted(entry["quote"], "a place")
            at = [f"{axis} = {entry[axis]}{' ' + entry['unit'] if entry['unit'].strip() and number(entry[axis]) is not None else ''}" for axis in ("x", "y", "z") if entry[axis].strip()]
            face = "" if entry["face"] == "not_said" else f"{entry['face']} of "
            if entry["ply"].strip():
                named = ply_named(self.statement, entry["ply"], entry["quote"])
                if named is None:
                    self.refuse(f"the place {entry['quote']!r}: the statement does not write ply {entry['ply']}")
                else:
                    entry = {**entry, "ply": str(named[0]), "ply_from": named[1]}
                at.append(f"{face}ply {entry['ply']}{' from the ' + named[1] if named and named[1] else ''}")
            elif face:
                at.append("middle of the thickness" if entry["face"] == "middle" else f"{entry['face']} face")
            shown.line(f"{entry['quote']}{': ' + ', '.join(at) if at else ''}", entry["quote"])
            if entry["known"] == "figure":
                shown.flag("place_in_figure", f"{entry['quote']} is marked only on a figure. Where is it?", "missing")
            for axis in ("x", "y", "z"):
                digits = number(entry[axis]) if entry[axis].strip() else None
                if digits is not None and not writes(self.statement, entry[axis]):
                    self.refuse(f"the place {entry['quote']!r}: the statement does not write {axis} = {entry[axis]}")
                elif digits is not None and digits != 0 and not entry["unit"].strip():
                    self.unitless.append(f"place {entry['quote']}")
            kept.append(dict(entry))
        self.setup["places"] = kept
        self._origin(kept, shown)
        if not kept:
            shown.line("No place is named, so I report the largest value and where it is")

    def _origin(self, kept: list[dict[str, Any]], shown: Shown) -> None:
        """Where x, y and z are measured from. A place written as a number needs it; words such as the center or an edge do not."""
        raw, words = self.raw["origin"], {"corner": "a corner of the plate", "center": "the middle of the plate"}
        if raw["along"] != "not_said" or raw["height"] != "not_said":
            self.quoted(raw["quote"], "where x, y and z are measured from")
        along, height = self.choices.get("origin") or raw["along"], raw["height"]
        written = lambda *axes: any(number(p[a]) is not None or "/" in p[a] for p in kept for a in axes if p[a].strip())  # noqa: E731
        if along in words:
            shown.line(f"x and y are measured from {words[along]}", raw["quote"] if along == raw["along"] else "")
        elif written("x", "y"):
            options = [("corner", "From a corner"), ("center", "From the middle")]
            if along == "other":
                shown.flag("origin_other", f"x and y are measured from this: {raw['quote']}. Is that a corner or the middle?", key="origin", options=options)
            else:
                below = any((number(p[a]) or 0) < 0 for p in kept for a in ("x", "y") if p[a].strip())
                along = "center" if below else "corner"
                shown.flag("origin_assumed", f"The statement does not say where x and y start. I take {words[along]}"
                           f"{', since a value is negative' if below else ''}.", "assumed", key="origin", options=options)
        if height != "not_said":
            shown.line(f"z is measured from the {height} of the thickness", raw["quote"])
        elif written("z"):
            shown.flag("height_assumed", "The statement does not say where z starts. I take the middle of the thickness, positive up.", "assumed")
        self.setup["origin"] = {"along": along if along in words else "", "height": "middle" if height == "not_said" else height}

    def asks(self) -> None:
        shown = self.shown["asks"]
        kept = []
        for entry in self.raw["asks"]:
            self.quoted(entry["quote"], "what is asked")
            by = f", by {entry['method']}" if entry["method"].strip() else ""
            safety = entry.get("safety", "").strip()
            if safety and (number(safety) is None or not writes(self.statement, safety)):
                self.refuse(f"what is asked: the statement does not write the factor of safety {safety}")
            by += f", with a factor of safety of {safety}" if safety else ""
            at = f", {entry['place']}" if entry["place"].strip() else ""
            in_ = f", in {entry['unit']}" if entry["unit"].strip() else ""
            how = {"plot": "Plot of ", "compare": "Comparison of ", "find_load": "Load to find: ", "yes_no": "Yes or no: "}.get(entry["how"], "")
            of = "" if entry["component"] in ("all", "not_said") else f" {entry['component']}"
            text = "how far the result can be trusted" if entry["quantity"] == "reliability" else f"{how}{entry['quantity'].replace('_', ' ')}{of}{at}{by}{in_}"
            shown.line(text[0].upper() + text[1:], entry["quote"])
            kept.append(dict(entry))
        for quote in self.raw["given_answers"]:
            self.quoted(quote, "a given answer")
            shown.line(f"Given to check against: {quote}", quote)
        self.setup["asks"] = kept
        for entry in self.raw["measured"]:
            self.quoted(entry["quote"], "what was measured")
        self.setup["measured"] = [] if kept else [dict(entry) for entry in self.raw["measured"]]
        if not kept:
            named = list(dict.fromkeys(e["quantity"].replace("_", " ") for e in self.raw["measured"] if e["quantity"] != "other"))
            offered = f"what it reports: {', '.join(named)}" if named else self._offered()
            shown.flag("nothing_asked", f"The statement asks for nothing. I propose {offered}.", "assumed")
            self.setup["proposed_asks"] = offered

    def _offered(self) -> str:
        loads = self.setup.get("loads", [])
        if any(e["quantity"] == "pressure" or (e["quantity"] == "force" and e["component"] == "z") for e in loads):
            return "the largest deflection and the ply stresses"
        if self.plate and any(e["sense"] in ("compression", "shear") for e in loads):
            return "the buckling load and the ply stresses"
        return "the ply stresses and the first ply to fail"

    def material(self) -> None:
        shown = self.shown["material"]
        kept = []
        for entry in self.raw["material"]:
            self.quoted(entry["quote"] or entry["name"], "the material", needed=entry["given"] != "not_given")
            if entry["name"] or not entry["properties"]:
                shown.line(f"{'Core: ' if entry['of'] == 'core' else ''}{entry['name'] or 'Material'}", entry["quote"] or entry["name"])
            unsaid = "" if entry["name"] else entry["quote"]  # the words of a material with no name go with its first property
            sizes: dict[str, dict[str, Any]] = {}
            for p in entry["properties"]:
                if p["role"] == "F12":
                    self._f12(p, shown)
                    continue
                if p["role"] in ("density", "other") and p["unit"].strip() and unit(p["unit"].strip()) is None:
                    shown.line(f"{p['role']} {p['value']} {p['unit']}", "")  # nothing static needs it, so its unit is not asked about
                    continue
                got = self.quantity(p, p["role"], "material", needed=entry["of"] == "ply" and p["role"] not in ("nu12", "density", "other"))
                if got is None:
                    continue
                shown.line(f"{SYMBOLS.get(p['role'], p['role'])} {p['value']} {p['unit']}".rstrip(), unsaid)
                unsaid = ""
                if entry["of"] == "ply":
                    self._usual(p, got, entry["sheet"], shown)
                sizes[p["role"]] = {"text": got.text, "si": str(got.value if p["role"] == "nu12" else got.si) if p["role"] == "nu12" or got.si is not None else None}
            held = self._held(entry, shown) if entry["of"] == "ply" and entry["given"] in ("elsewhere", "name_only") else None
            if entry["of"] == "ply" and entry["given"] == "words" and self.plate:
                self._through_shear(entry, sizes, shown)
            kept.append({"name": entry["name"], "of": entry["of"], "given": entry["given"], "sheet": entry["sheet"], "library": held, "sizes": sizes,
                         "properties": [{k: p[k] for k in ("role", "value", "unit")} for p in entry["properties"]]})
        self.setup["material"] = kept
        if "f12" not in self.setup and any(entry.get("criterion") == "tsai_wu" for entry in self.raw["asks"]):
            taken = "0" if self.choices.get("f12") == "0" else "-0.5"
            self.setup["f12"] = taken
            shown.flag("f12_assumed", f"Tsai-Wu needs an interaction term f12*, and the statement gives none. I take {taken}, "
                       + ("as picked." if self.choices.get("f12") else "the usual assumption."), "assumed", key="f12", options=[("-0.5", "f12* = -0.5"), ("0", "f12* = 0")])
        if all(m["given"] == "not_given" for m in kept if m["of"] == "ply"):
            shown.flag("material_missing", "No material is in the words. Which one is it?", "missing")

    def _f12(self, p: dict[str, Any], shown: Shown) -> None:
        """Tsai-Wu's interaction term, which the setup takes as a share of its bound: a plain number between -1 and 1."""
        value = number(p["value"])
        if value is None or not writes(self.statement, p["value"]):
            self.refuse(f"F12: the statement does not write the number {p['value']}")
            return
        shown.line(f"{SYMBOLS['F12']} {p['value']} {p['unit']}".rstrip(), "")
        if p["unit"].strip() or not -1 < value < 1:
            shown.flag("property_odd", f"The interaction term {p['value']} {p['unit']}".rstrip() + " is not a plain number between -1 and 1. What is f12*, the term as a "
                       "share of its bound?")
            return
        self.setup["f12"] = str(value)

    def _held(self, entry: dict[str, Any], shown: Shown) -> str | None:
        """The library's material a name alone stands for, by its letters and digits: one, a choice of several, or none."""
        found = self._library(entry)
        pick = self.choices.get("material")
        chosen = next((row for row in found if row["Id"] == pick), found[0] if len(found) == 1 else None)
        name = entry["name"] or "the material"
        if chosen is not None:
            shown.flag("material_by_name", f"The properties of {name} are not in the words. I take {chosen['Name']} from the library.", "assumed")
            return chosen["Id"]
        if found:
            shown.flag("material_which", f"The library holds {len(found)} materials that {name} may be. Which one is it?", key="material",
                       options=[(row["Id"], row["Name"]) for row in found])
        elif entry["given"] == "elsewhere":
            shown.flag("material_elsewhere", f"The properties of {name} are in a table or a source I do not have.", "missing")
        else:
            shown.flag("material_by_name", f"Only the name {name} is given, and the library "
                       f"{'holds that name only as a ' + ('tape' if WOVEN.search(name + ' ' + entry['quote']) else 'fabric') if library_named(entry['name']) else 'does not hold it'}. "
                       "What are its E1, E2, G12 and ν12?", "missing")
        return None

    def _through_shear(self, entry: dict[str, Any], sizes: dict[str, dict[str, Any]], shown: Shown) -> None:
        """G13 and G23, which a plate's shear through the thickness needs, by the usual estimate when the statement leaves them out."""
        lacks = [role for role in ("E1", "E2", "G12", "nu12") if role not in sizes]
        if lacks:
            shown.flag("property_missing", f"{' and '.join(lacks)} of {entry['name'] or 'the material'} {'is' if len(lacks) == 1 else 'are'} not in the words. "
                       f"What {'is it' if len(lacks) == 1 else 'are they'}?", "missing")
            return
        made = []
        if "G13" not in sizes:
            sizes["G13"] = {"text": sizes["G12"]["text"], "si": sizes["G12"]["si"]}
            made.append("G13 = G12")
        if "G23" not in sizes and sizes["E2"]["si"] is not None:
            of = "G12" if entry["sheet"] else "E2"
            third = Decimal(sizes[of]["si"]) / (1 if entry["sheet"] else 3) if sizes[of]["si"] is not None else None
            sizes["G23"] = {"text": "", "si": None if third is None else str(third)}
            made.append("G23 = G12" if entry["sheet"] else "G23 = E2/3")
        if made:
            shown.flag("shear_assumed", f"The statement does not give {' and '.join(m.split(' ')[0] for m in made)}. I take {' and '.join(made)}, the usual estimate.", "assumed")

    def _usual(self, p: dict[str, Any], got: Quantity, sheet: bool, shown: Shown) -> None:
        limits = MODULUS.get(p["role"])
        odd = ""
        if limits and not sheet and got.si is not None and got.known is not None and got.known.measures == "pressure" and got.si != 0 and not limits[0] <= got.si <= limits[1]:
            odd = f"{p['role']} of {got.text} is outside what a ply has. Was a power of ten or a unit lost?"
        if p["role"] == "nu12" and not Decimal(-1) < got.value < Decimal("1"):
            odd = f"A Poisson's ratio of {got.text} is not usual for a ply. Was a decimal point lost?"
        if odd:
            shown.flag("property_odd", odd)
            self.shown["units"].flag("property_odd", odd)

    def units(self) -> None:
        shown, raw = self.shown["units"], self.raw["system"]
        if raw["name"] != "not_said":
            self.quoted(raw["quote"], "the unit system")
            shown.line(f"The statement is in {raw['name']} units", raw["quote"])
        names = dict.fromkeys(self.unitless)
        if names:
            words = ", ".join(names)
            if raw["name"] == "not_said":
                shown.flag("no_unit", f"No unit is given for: {words}. Which is it?", "missing")
            else:
                shown.flag("no_unit", f"No unit is given for: {words}. I take the statement's {raw['name']} units.", "assumed")
        if self.systems == {"SI", "US"}:
            shown.line("SI and US units are both used; each value keeps its own and is converted where it is set up")
        self.setup["system"] = raw["name"] if raw["name"] != "not_said" else (next(iter(self.systems)) if len(self.systems) == 1 else "")
        if not self.systems and not shown.lines and not shown.flags:
            shown.flag("no_unit", "No unit is in the words. Which units are these?", "missing")

    def marks(self) -> None:
        """What the statement leaves to a figure or a table, its families of cases, and what looks wrong as printed."""
        for entry in self.raw["elsewhere"]:
            self.about = entry["field"]
            self.quoted(entry["quote"], f"where the {SHOWN[entry['field']].lower()} is given", needed=False)
            words = f"{entry['what'][:1].upper()}{entry['what'][1:]} is not in the words: the statement leaves it to a figure, a table or a source I do not have."
            self.shown[entry["field"]].flag("elsewhere", words, "missing" if not self.shown[entry["field"]].lines else "check")
        seen: dict[str, list[str]] = {}
        for entry in self.raw["cases"]:
            self.about = entry["field"]
            self.quoted(entry["quote"], "a case")
            seen.setdefault(entry["field"], []).append(entry["quote"])
        for name, quotes in seen.items():
            if not any(f["code"] == "several" for f in self.shown[name].flags):
                self.shown[name].flag("several", f"The statement gives several cases: {'; '.join(quotes)}. Which one should I set up?")
        for entry in self.raw["doubts"]:
            self.about = entry["field"]
            self.quoted(entry["quote"], "a doubt")
            other = f" It may be meant as {entry['other']}." if entry["other"].strip() else ""
            self.shown[entry["field"]].flag("doubt", f"{entry['quote']}: {WHY_WORDS[entry['why']]}.{other}")


def _row_ply(row: dict[str, Any]) -> Decimal:
    return Decimal(str(row["Ply thickness (mm)"])).quantize(Decimal("0.00001")).normalize()


def _bare_name(name: str) -> str:
    """A material's letters and digits with the words of its weave or its tape left out, so that two of one fibre and resin are alike."""
    return _LETTERS.sub("", TAPE.sub(" ", WOVEN.sub(" ", name)).lower())


def library_named(name: str, woven: bool | None = None, both: bool = False) -> list[dict[str, Any]]:
    """The library's materials whose name or id holds the letters and digits of `name`, or the other way round; the exact ones alone when
    there are some. With `woven`, those that are woven, or those that are not; with `both`, near names too, since one of another weave may be
    meant. A row is woven when its E2 is near its E1."""
    asked = _bare_name(name)
    if len(asked) < 4:
        return []
    rows = [(row, [_bare_name(str(row[key])) for key in ("Id", "Name")]) for row in setup_tools.form_definition()["library"]
            if woven is None or (row["E2 (MPa)"] > row["E1 (MPa)"] / 2) == woven]
    exact = [row for row, held in rows if asked in held]
    near = [row for row, held in rows if any(h in asked or asked in h for h in held)]
    return near if both else exact or near


def judge(raw: dict[str, Any], statement: str, choices: dict[str, str] | None = None, last: bool = False) -> tuple[dict[str, Any], list[str]]:
    """The reading an engineer is shown, from the model's fields and the statement, with the engineer's choices taken: each field's
    state, lines and flags, and the setup in one shape for the page; and the reasons it cannot stand, empty when it does. With `last`,
    no try is left: a field that holds words or numbers the statement does not write is marked for the engineer to look at instead."""
    pass_ = _Judge(raw, statement, choices)
    pass_.run()
    if last:
        for about, why in pass_.reasons:
            pass_.shown[about].flag("not_found", f"I could not hold this to the statement's words ({why}). Please check it.")
    fields = {name: {"shown_as": SHOWN[name], **pass_.shown[name].as_dict()} for name in ABOUT}
    needed = [name for name in ABOUT if pass_.shown[name].state in ("missing", "check")]
    return {"schema": SCHEMA, "kind": raw["kind"], "part": raw["part"], "fields": fields,
            "open": needed, "setup": pass_.setup}, [] if last else [why for _, why in pass_.reasons]


# ----------------------------------------------------------------------------------------------- the call

SYSTEM = specialists.agent(AGENT).words[CALL]
NOT_A_PLATE = "The statement is not about a flat plate or a laminate, so there is no plate to read."


def reading_view(statement: str, refused: dict[str, Any] | None = None) -> dict[str, Any]:
    """What the model is shown: the statement; with `refused`, the reading it gave and why it was refused."""
    view: dict[str, Any] = {"statement": statement}
    if refused is not None:
        view["refused"] = {"reading": refused["plan"], "reasons": list(refused["reasons"])}
    return view


def check(raw: dict[str, Any], statement: str, last: bool = False) -> Checked:
    """The reading judged: a step that carries it whole, or the reasons for one more try."""
    if raw["kind"] == "other":
        return Checked(reasons=[NOT_A_PLATE], said=NOT_A_PLATE, final=True)
    shown, reasons = judge(raw, statement, last=last)
    if reasons:
        return Checked(reasons=reasons)
    unsure = len(shown["open"])
    line = "The statement read, field by field" + (f"; {unsure} to look at" if unsure else "")
    return Checked(steps=[_step(1, AGENT, "read_statement", line, quote=raw["part"], change={"raw": raw, "reading": shown})])


ADDED = "The engineer adds:"


def with_added(statement: str, added: list[str]) -> str:
    """A statement with what the engineer said after seeing a reading of it, each on a line of its own, so it is quoted like the rest."""
    return "\n\n".join([statement.strip(), *(f"{ADDED} {words.strip()}" for words in added if words.strip())])


def make_reading(assistant: Any, statement: str, calls: list) -> Planned:
    """The reading of a statement: one call to the model, and one more with the reasons when code refuses what it gave. The second is
    shown whatever code finds in it, with what does not hold marked: an engineer puts one field right faster than they start over."""
    tries = iter((False, True))
    return plan_with(assistant, calls, view=lambda refused: reading_view(statement, refused), schema=schema(),
                     check=lambda raw: check(raw, statement, last=next(tries)), system=SYSTEM, reads=True)


class ReaderWords:
    """What a reading's row keeps of the words its model was given (ADR-0185 amendment 4): the agent's own call stands where a planner
    would, with the agent's version for both."""

    def record(self) -> dict[str, Any]:
        version = specialists.agent(AGENT).version
        return {"planner": AGENT, "planner_version": version, "agents": {AGENT: version}}


WORDS = ReaderWords()


def digest() -> str:
    """What a kept reading was made with: the schema and the reader's words."""
    return hashlib.sha256(json.dumps([schema(), SYSTEM], sort_keys=True).encode("utf-8")).hexdigest()
