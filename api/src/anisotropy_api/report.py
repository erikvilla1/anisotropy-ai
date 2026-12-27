"""The Report agent (ADR-0192): a report of how a project's model was analysed, written from the project's runs, every number in it
checked against the record those runs make.

Code makes the record and the model writes the words:

- The record (`Record`) is code's alone. For a wing it is the description as the project keeps it, the engine's hand calculation of that
  wing worked again here (the engine gives the same numbers for the same wing, and the report's own run keeps them), and the project's
  latest finite element check of that same wing, read from its job, never run again. Each value is a fact with an id, a label and the
  value as the report prints it; the verdict is the engine's, in the words the wing page gives it; the limits are code's sentences.
  For a coupon or a plate (amendment 2) it is the setup as the project keeps it and the fact sheet of the project's latest finished
  run of that setup, read from its job, the verdict in the coupon page's words.
- The model is shown the record, the sections of our theory pages on offer for the kind of project (an id, a title and their first
  lines), and the five sections a report has. It writes the words of each section and chooses, by id, the theory its method rests
  on and the facts each section shows as a table. It writes no equation (code places each chosen section's equations, from the theory
  page itself), no table value (code fills each row from the record), no verdict (code places the engine's) and no limit (code places
  the record's at the head of the limits, so no report leaves one out).
- The checks read every word it wrote (`check_report`): each number is a fact's at the precision written; no equation, no code, no
  program's name; no sentence states a verdict in words of its own, and none calls the design safe; the method rests on one theory
  section at least; the results show every key fact. What code can settle of the layout it settles and refuses nothing for: a row
  shown twice is kept in one place, and theory named outside the method is taken out (`tidied`). A report that fails the checks is
  asked for once more with the reasons; failing again, the template's report stands (`template_report`), written by code from the
  record alone, with the reasons kept.

Nothing here calls a route, the database or a solver: the API's routes gather the record's inputs and keep the report (`main.py`).
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass, field
from typing import Any

from . import specialists, theory
from .planner import _billed, reason_of
from .verdict_guard import APPROVAL

KINDS = ("wing", "coupon", "plate")  # the kinds of project a report is written for today (ADR-0192; a coupon and a plate since amendment 2)
SECTIONS = (("problem", "The problem"), ("method", "How it was analysed"), ("results", "Results"), ("checks", "Checks"),
            ("limits", "Limits"))
KEYS = tuple(key for key, _ in SECTIONS)
PARTS = ("problem", "results", "checks")  # where a fact belongs in the record
MAX_PARAGRAPHS = 3
MAX_PARAGRAPH = 600
MAX_ROWS = 28  # a wing's problem holds about twenty facts, more with spar caps in zones
MAX_THEORY = 4
THEORY_LINES = 320  # the characters of a theory section's opening the model is shown
CALL = "write"  # the Report agent's own call: its words in its file under `## write`
AGENT = "report"
PROGRAMS = re.compile(r"\b(?:calculix|abaqus|ansys|prepomax|nastran|gmsh)\b", re.IGNORECASE)
# What writes an equation, or a piece of one, instead of quoting the theory pages: an equals sign, a symbol of TeX, a power or an index.
EQUATION = re.compile(r"[=$\\^_{}]|\b[a-z]\s*/\s*\d", re.IGNORECASE)
# What names our code: a backtick, a file, a path of the repository, a name written with underscores, a decision record.
CODE = re.compile(r"`|\b\w+\.(?:py|ts|tsx|js|toml|json|md|inp|frd|dat|cdb|csv)\b|\b(?:api|engine|fea|lib|src|tests|docs)/|\b[a-z]+_[a-z0-9_]+\b"
                  r"|\badr[- ]?\d", re.IGNORECASE)
# A sentence that judges the result in words of its own: the verdict is the engine's, placed by code, and quoted only as it is written. A
# word of passing or failing anywhere, or the whole said to hold; how a support holds the root, or a ply's failure by a criterion, is no
# verdict.
VERDICT = re.compile(r"\b(?:pass|passes|passed|passing|fails|failed|adequate|acceptable|sufficient)\b"
                     r"|\b(?:wing|design|structure|part|laminate|box|it|case|cases|coupon|coupons|plate|plates|specimen|specimens|panel|panels)\b"
                     r"[^.;:!?]{0,40}?\b(?:holds|survives|withstands)\b",
                     re.IGNORECASE)
_SENTENCE = re.compile(r"(?<=[.!?])\s+")
# a span in quotation marks: a sentence may quote the verdict or a limit inside sentences of its own words (the bank's first run, 2026-12-08)
QUOTED = re.compile(r"“([^”]*)”|\"([^\"]*)\"")
MIN_QUOTED_WORDS = 3  # a quote is of a sentence's words, never a lone verdict word lifted out of one
# A number as written, a sign with it, as the chat's number guard reads one once PR 473 lands (`assistant.NUMBER` there): not the digits
# of a name (W1, IM7, Coupon-1.1068) or of a version (1.2.3); one that ends a sentence, just before its full stop, is read, and the second
# number of a range ("0.25-0.65").
WRITTEN = re.compile(r"(?<![\w.])(?<![A-Za-z_][-+])[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?(?!\w)(?!\.\d)")
# Words that never reach a customer's screen, as `BANNED_TERMS` in lib/studio-copy.ts lists them, by its labels (held equal by the tests):
# a report is read by the customer, so its words are held to the page's list.
BANNED: dict[str, re.Pattern[str]] = {
    "Anthropic": re.compile(r"anthropic", re.IGNORECASE), "Claude": re.compile(r"\bclaude\b", re.IGNORECASE),
    "Abaqus": re.compile(r"abaqus", re.IGNORECASE), "PrePoMax": re.compile(r"prepomax", re.IGNORECASE),
    "CalculiX": re.compile(r"calculix|\bccx\b", re.IGNORECASE), "SPOOLES": re.compile(r"spooles", re.IGNORECASE),
    ".py": re.compile(r"\.py\b", re.IGNORECASE), ".toml": re.compile(r"\.toml\b", re.IGNORECASE),
    "the founder": re.compile(r"\bthe founder\b", re.IGNORECASE), "for the team": re.compile(r"\bfor the team\b", re.IGNORECASE),
    "free solver": re.compile(r"\bfree solver\b|\bsolver is free\b", re.IGNORECASE),
    "our engine": re.compile(r"\bour (engine|kernel)\b", re.IGNORECASE), "engine": re.compile(r"\bengines?\b", re.IGNORECASE),
    "decks": re.compile(r"\bdecks\b", re.IGNORECASE), "case runner": re.compile(r"\bcase runner\b", re.IGNORECASE),
    "ADR number": re.compile(r"\bADR-\d{4}\b"), "environment variable": re.compile(r"\bNEXT_PUBLIC_|\bANISOTROPY_[A-Z_]+\b"),
    "endpoint": re.compile(r"/v1/"), "API": re.compile(r"\bAPI\b"), "Worker": re.compile(r"\bWorker\b"),
    "jobs table": re.compile(r"\bjobs? table\b", re.IGNORECASE), "run records": re.compile(r"\brun records?\b", re.IGNORECASE),
    "database": re.compile(r"\bdatabases?\b", re.IGNORECASE), "set name": re.compile(r"\bGrip-(?:Top|Bottom)\b"),
}


def banned_in(text: str) -> list[str]:
    """The banned terms a text holds, by label; empty when it is fit to show (`bannedIn` in lib/studio-copy.ts)."""
    return [label for label, pattern in BANNED.items() if pattern.search(text)]


def _plain(text: str) -> str:
    """Text as the checks compare it: one kind of minus, no thousands separator, one space, lower case."""
    t = text.replace("−", "-").replace("–", "-").replace(" ", " ").replace(" ", " ")
    t = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", t)
    return re.sub(r"\s+", " ", t).strip().lower()


# ----------------------------------------------------------------------------------------------------------------------- the record

@dataclass(frozen=True)
class Fact:
    """One value of the record: its id, where it belongs (`PARTS`), what it is, and the value as the report prints it, with the number
    it was printed from when it is one. A key fact is one the results may not leave out."""

    id: str
    part: str
    label: str
    shown: str
    value: float | None = None
    unit: str = ""
    key: bool = False

    def listed(self) -> dict[str, Any]:
        return {"id": self.id, "part": self.part, "label": self.label, "shown": self.shown, "value": self.value, "unit": self.unit,
                "key": self.key}


@dataclass(frozen=True)
class Record:
    """What a report may say: the facts, the engine's verdict in its own sentences, code's sentences on the limits, the theory sections on
    offer by id, and the runs it was read from (what each is, and its version or job)."""

    kind: str
    title: str
    facts: tuple[Fact, ...]
    verdict: tuple[str, ...]
    limits: tuple[str, ...]
    theory: tuple[str, ...]
    runs: tuple[dict[str, Any], ...] = ()

    def fact(self, fact_id: str) -> Fact:
        return next(f for f in self.facts if f.id == fact_id)

    @property
    def ids(self) -> tuple[str, ...]:
        return tuple(f.id for f in self.facts)

    def listed(self) -> dict[str, Any]:
        return {"kind": self.kind, "title": self.title, "facts": [f.listed() for f in self.facts], "verdict": list(self.verdict),
                "limits": list(self.limits), "theory": list(self.theory), "runs": list(self.runs)}

    @property
    def digest(self) -> str:
        return hashlib.sha256(json.dumps(self.listed(), sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()

    def numbers(self) -> list[float]:
        """Every number the record holds: each fact's value, and each number written in a fact's label or printed value, in a verdict
        sentence or a limit's. A report may write these and no other."""
        found = [f.value for f in self.facts if f.value is not None and math.isfinite(f.value)]
        texts = [t for f in self.facts for t in (f.label, f.shown)] + list(self.verdict) + list(self.limits)
        for text in texts:
            found.extend(float(t) for t in WRITTEN.findall(_plain(text)))
        return found


def unit_text(label: str) -> str:
    """An engine unit label as a page prints it (`unitText` in lib/wing.ts): "N*m^2" as "N·m²"."""
    return label.replace("*", "·").replace("^2", "²").replace("^3", "³")


def _fixed(value: float, decimals: int) -> str:
    text = f"{value:.{decimals}f}"
    return "0" if decimals == 0 and text == "-0" else text


def _sig(value: float, digits: int = 4) -> str:
    """A value to a few significant digits, as the wing page prints one (`shown` in lib/wing.ts), with no thousands separator."""
    if value == 0:
        return "0"
    text = f"{float(f'{value:.{digits}g}'):f}".rstrip("0").rstrip(".")
    return text


def _margin(value: float) -> str:
    return f"{value:+.3f}"


def _angle(value: float) -> str:
    return _fixed(value, 0) if float(value).is_integer() else f"{value:g}"


def _layup(half_stack: list[float]) -> str:
    return "[" + "/".join(_angle(a) for a in half_stack) + "]s"


def _percent(fraction: float) -> str:
    return _sig(100 * fraction, 3)


CRITERIA = {"max_stress": "maximum stress", "max_strain": "maximum strain", "tsai_hill": "Tsai-Hill", "tsai_wu": "Tsai-Wu"}
CHECK_WORDS = {"skin plies": "Skin strength", "spar plies": "Spar web strength", "skin buckling": "Skin buckling", "web buckling": "Web buckling"}
CHECK_NAMES = tuple(CHECK_WORDS)
RULE_PARTS = {"skin": "skin", "spar": "spar web", "cap": "spar cap", "rib": "rib"}  # a design rule's layup (`wing_rules` in the engine)


def _where(check: dict[str, Any], length: str) -> str:
    """Where a hand check governs, in the page's words (`whereWords` in lib/wing.ts), with no thousands separator."""
    parts = []
    if check.get("member"):
        parts.append(str(check["member"]))
    station = check.get("station")
    if station is not None:
        parts.append("at the root" if station == 0 else f"{_sig(station, 3)} {length} from the root")
    if check.get("ply_angle") is not None:
        parts.append(f"{_angle(check['ply_angle'])}° ply")
    if check.get("mode"):
        parts.append(str(check["mode"]).replace("_", " "))
    return ", ".join(parts)


def _fe_where(where: dict[str, Any], length: str) -> str:
    parts = []
    if where.get("part"):
        parts.append(str(where["part"]).lower())
    if where.get("station") is not None:
        parts.append(f"{_sig(where['station'], 3)} {length} from the root")
    if where.get("ply_angle") is not None:
        parts.append(f"{_angle(where['ply_angle'])}° ply")
    if where.get("mode") and where.get("mode") != where.get("check"):
        parts.append(str(where["mode"]).replace("_", " "))
    return ", ".join(parts)


def _airfoil(value: Any) -> str:
    if isinstance(value, str) and value.lower().startswith("naca-"):
        return "NACA " + value[5:]
    if isinstance(value, dict) and value.get("name"):
        return str(value["name"])
    return "an outline of points the engineer gave"


def _core(name: Any) -> str:
    return " ".join(word.capitalize() if word.isalpha() else word.upper() for word in str(name).replace("_", "-").split("-"))


def _check_margins(check: dict[str, Any]) -> list[tuple[str, float]]:
    """What a wing's finite element check found besides its plies' margins: its core's lowest margin in shear and its panels' lowest in
    buckling, each where the check has one (ADR-0117 amendment 4)."""
    core = [c["core"] for c in check.get("cases") or [] if c.get("core") is not None]
    panels = [(b["margin_ultimate"], str(b.get("part") or "panel").lower()) for b in check.get("buckling") or [] if b.get("margin_ultimate") is not None]
    return ([("core shear", min(core))] if core else []) + ([(f"{min(panels)[1]} buckling", min(panels)[0])] if panels else [])


def wing_verdict(report: dict[str, Any], check: dict[str, Any] | None = None) -> tuple[str, ...]:
    """The engine's verdict on a wing in the wing page's words (`answerWords` in lib/wing.ts): passes or fails the cases run, and the lowest
    margin with where it is, on which strengths, in which case. A finite element check that finds a margin under nothing where the hand
    calculation finds none comes first, as on the page (`feShort`)."""
    cases = report.get("cases") or []
    governing = report.get("governing")
    if not cases or not governing:
        return ("No case could run yet.",)
    ran = len(cases)
    failing = sum(1 for c in cases if any((c["checks"][n].get("margin_ultimate") or 0) < 0 for n in CHECK_NAMES if n in c["checks"]))
    plural = "s" if ran != 1 else ""
    fe = (check or {}).get("lowest") or {}
    short = [] if fe.get("margin_ultimate") is None else [(CHECK_WORDS.get(fe.get("check", ""), str(fe.get("check") or "strength")).lower(), fe["margin_ultimate"])]
    what, least = min([*short, *_check_margins(check or {}), ("", 0.0)], key=lambda found: found[1])
    first = (f"Fails in the finite element check: {what} {_margin(least)}.",) if least < 0 and report.get("passes") else ()
    said = f"By hand, passes the {ran} case{plural} run." if first else f"Passes the {ran} case{plural} run." if report.get("passes") else f"Fails {failing} of the {ran} case{plural} run."
    case = next((c for c in cases if c["number"] == governing["case"] and c["altitude"] == governing["altitude"]), None)
    check = None if case is None else case["checks"].get(governing["check"])
    basis = (report.get("material") or {}).get("strength_basis")
    strengths = {"B-basis": "B-basis strengths", "mean": "test-mean strengths, not design values"}.get(basis or "", "the strengths typed in")
    where = "" if check is None else f", {_where(check, (report.get('units') or {}).get('length', 'm'))}"
    detail = (f"Lowest margin {_margin(governing['margin_ultimate'])} on {strengths}: {CHECK_WORDS.get(governing['check'], governing['check']).lower()}"
              f"{where}, case {governing['case']} ({governing['label']}).")
    return (*first, said, detail)


def wing_theory(checked: bool) -> tuple[str, ...]:
    """The theory sections a wing's report may rest on, by id: the wing's hand calculation, the failure criteria, the laminate's
    constants and its design rules; with a finite element check, the wing's shell model too. The ids are the theory pages' own."""
    wanted = [s.id for s in theory.sections() if s.subject == "wing" and (checked or s.source != "fea")]
    wanted += [s.id for s in theory.sections() if s.id in ("engine:5-failure", "engine:6-laminate-engineering-constants",
                                                            "engine:14-design-rules-of-a-stack")]
    return tuple(dict.fromkeys(wanted))


def wing_record(wing: dict[str, Any], report: dict[str, Any], check: dict[str, Any] | None, *, engine_version: str,
                check_run: dict[str, Any] | None = None) -> Record:
    """A wing's record: its description as the project keeps it, the engine's hand calculation of it (`wing_report`, worked by the
    caller from that description), and its finite element check's report when the project holds one of this same wing (`check`)."""
    units = report.get("units") or {}
    length, thickness, mass, deflection = units.get("length", "m"), units.get("thickness", "mm"), units.get("mass", "kg"), units.get("deflection", "mm")
    facts: list[Fact] = []

    def add(fact_id: str, part: str, label: str, shown: str, value: float | None = None, unit: str = "", key: bool = False) -> None:
        facts.append(Fact(fact_id, part, label, shown, None if value is None else float(value), unit_text(unit), key))

    geometry, envelope = wing.get("geometry") or {}, wing.get("envelope") or {}
    add("half_span", "problem", "Half span", _sig(geometry["half_span"]), geometry["half_span"], length)
    add("chord", "problem", "Chord", _sig(geometry["chord"]), geometry["chord"], length)
    add("airfoil", "problem", "Airfoil", _airfoil(geometry.get("airfoil")))
    add("front_spar", "problem", "Front spar, as a share of the chord", _sig(geometry["front_spar"]), geometry["front_spar"])
    add("rear_spar", "problem", "Rear spar, as a share of the chord", _sig(geometry["rear_spar"]), geometry["rear_spar"])
    if geometry.get("rib_spacing") is not None:
        add("rib_spacing", "problem", "Rib spacing", _sig(geometry["rib_spacing"]), geometry["rib_spacing"], length)
    elif geometry.get("ribs"):
        add("ribs", "problem", "Ribs", str(len(geometry["ribs"])), len(geometry["ribs"]))
    material = report.get("material") or {}
    add("material", "problem", "Ply material", str(material.get("name") or (wing.get("material") or {}).get("library", "")))
    if material.get("strength_basis"):
        add("strength_basis", "problem", "Strengths", str(material["strength_basis"]))
    skin = wing.get("skin") or {}
    add("skin_layup", "problem", "Skin layup", _layup(skin.get("half_stack") or []))
    if skin.get("core_thickness"):
        add("skin_core", "problem", "Skin core", f"{_sig(skin['core_thickness'])} {thickness} {_core(skin.get('core', ''))}".strip(),
            skin["core_thickness"])
    add("spar_layup", "problem", "Spar web layup", _layup((wing.get("spar") or {}).get("half_stack") or []))
    if wing.get("rib"):
        add("rib_layup", "problem", "Rib layup", _layup(wing["rib"].get("half_stack") or []))
    caps = wing.get("spar_caps")
    if caps:
        add("cap_width_front", "problem", "Front spar cap width", _sig(caps["front_width"]), caps["front_width"], length)
        add("cap_width_rear", "problem", "Rear spar cap width", _sig(caps["rear_width"]), caps["rear_width"], length)
        zones = caps.get("zones") or []
        edges = sorted({0.0, *(z["end"] for z in zones)})
        stretches = [(z["start"], z["end"], z["half_stack"]) for z in zones]
        last = edges[-1] if zones else 0.0
        if last < 1.0:
            stretches.append((last, 1.0, caps["half_stack"]))
        for n, (start, end, stack) in enumerate(stretches, 1):
            span = (f"from the root to {_percent(end)} % of the span" if start == 0 and end < 1 else
                    f"from {_percent(start)} % of the span to the tip" if end >= 1 and start > 0 else
                    "along the whole span" if start == 0 else f"from {_percent(start)} % to {_percent(end)} % of the span")
            add(f"cap_layup_{n}", "problem", f"Spar cap layup, {span}", _layup(stack))
    cases = report.get("cases") or []
    add("cases", "problem", "Flight cases worked", str(len(cases)), len(cases))
    add("ultimate_factor", "problem", "Ultimate factor", _sig(envelope["ultimate_factor"]), envelope["ultimate_factor"])
    if envelope.get("proof_factor") is not None:
        add("proof_factor", "problem", "Proof factor", _sig(envelope["proof_factor"]), envelope["proof_factor"])
    add("criterion", "problem", "Ply failure criterion", CRITERIA.get(str(envelope.get("criterion")), str(envelope.get("criterion"))))
    add("load_factor_positive", "problem", "Positive load factor", _sig(envelope["positive_load_factor"]), envelope["positive_load_factor"])
    add("load_factor_negative", "problem", "Negative load factor", _sig(envelope["negative_load_factor"]), envelope["negative_load_factor"])
    add("gross_weight", "problem", "Gross weight", _sig(envelope["gross_weight"]), envelope["gross_weight"], units.get("force", "N"))
    altitudes = envelope.get("altitudes") or []
    add("altitudes", "problem", "Altitudes", " and ".join(_sig(a) for a in altitudes) + f" {units.get('altitude', 'm')}")

    governing = report.get("governing")
    if governing:
        case = next((c for c in cases if c["number"] == governing["case"] and c["altitude"] == governing["altitude"]), None)
        check_g = None if case is None else case["checks"].get(governing["check"])
        add("lowest_margin", "results", "Lowest margin at ultimate load, by hand", _margin(governing["margin_ultimate"]), governing["margin_ultimate"],
            key=True)
        add("lowest_where", "results", "Where the lowest margin is, by hand",
            f"{CHECK_WORDS.get(governing['check'], governing['check']).lower()}{'' if check_g is None else ', ' + _where(check_g, length)}, "
            f"case {governing['case']} ({governing['label']})", key=True)
        if check_g is not None and check_g.get("strength_ratio") is not None:
            add("strength_ratio", "results", "Strength ratio of that ply at limit load; the lowest margin is this ratio divided by the ultimate factor, minus one", _fixed(check_g["strength_ratio"], 3), check_g["strength_ratio"])
    for name in CHECK_NAMES:
        found = [c["checks"][name]["margin_ultimate"] for c in cases if name in c["checks"] and c["checks"][name].get("margin_ultimate") is not None]
        if found:
            add(f"lowest_{name.replace(' ', '_')}", "results", f"Lowest margin, {CHECK_WORDS[name].lower()}, by hand", _margin(min(found)), min(found))
    design = report.get("design") or {}
    if design.get("mass") is not None:
        add("mass", "results", "Mass of one side's walls", _fixed(design["mass"], 3), design["mass"], mass, key=True)
    deflections = [c["tip_deflection"] for c in cases if c.get("tip_deflection") is not None]
    if deflections:
        add("tip_deflection", "results", "Largest tip deflection, by hand", _fixed(max(deflections), 1), max(deflections), deflection)
    if design.get("first_bending_frequency") is not None:
        add("first_bending_frequency", "results", "First bending frequency, by hand", _fixed(design["first_bending_frequency"], 2),
            design["first_bending_frequency"], "Hz")
    aero = report.get("aeroelastic") or {}
    for name, label in (("divergence_speed", "Divergence speed, by hand"), ("reversal_speed", "Aileron reversal speed, by hand")):
        value = aero.get(name)
        if value is not None and math.isfinite(value):
            add(name, "results", label, _fixed(value, 1), value, units.get("speed", "m/s"))

    limits: list[str] = []
    runs: list[dict[str, Any]] = [{"what": "hand calculation", "engine_version": engine_version}]
    if check is not None:
        model = check.get("model") or {}
        add("fe_elements", "results", "Shell elements of the finite element model", str(model.get("elements")), model.get("elements"))
        if model.get("element_size") is not None:
            add("fe_element_size", "results", "Element size", _sig(model["element_size"]), model["element_size"], thickness)
        fe, hand, root = check.get("lowest") or {}, check.get("lowest_hand") or {}, check.get("lowest_root") or {}
        zone = check.get("root_zone")
        if fe.get("margin_ultimate") is not None:
            add("fe_lowest", "results", "Lowest margin by the finite element model, away from the clamped root", _margin(fe["margin_ultimate"]),
                fe["margin_ultimate"], key=True)
            add("fe_lowest_where", "results", "Where the model's lowest margin is",
                f"{CHECK_WORDS.get(fe.get('check', ''), fe.get('check', '')).lower()}, {_fe_where(fe, length)}, case {fe.get('case')} ({fe.get('label')})")
        for key, (what, margin) in zip(("fe_core", "fe_buckling"), [
                next((found for found in _check_margins(check) if (found[0] == "core shear") == core), (None, None)) for core in (True, False)]):
            if margin is not None:
                add(key, "results", f"Lowest margin by the model, {what}", _margin(margin), margin)
        if hand.get("margin_ultimate") is not None:
            add("fe_lowest_hand", "results", "Lowest margin by hand, read from the same distance out", _margin(hand["margin_ultimate"]),
                hand["margin_ultimate"], key=True)
        if zone is not None:
            add("fe_root_zone", "results", "Distance from the root both are read from", _sig(zone, 3), zone, length)
        # since the wing check reports its settle check (ADR-0117 amendment 2): the root's own margin has no finite value in the model,
        # and the lowest past the root zone is said settled only at the one settle rule's mark, as the wing page says it (`feWords`)
        settle = check.get("settle") if isinstance(check.get("settle"), dict) else None
        unknown = settle is not None or bool(root.get("not_known"))
        if unknown:
            add("fe_root", "results", "Lowest margin by the model at the clamped root itself", "not known from this model")
        elif root.get("margin_ultimate") is not None:
            add("fe_root", "results", "Lowest margin by the model at the clamped root itself", _margin(root["margin_ultimate"]), root["margin_ultimate"])
        if settle is not None:
            sizes, margins = settle.get("element_sizes") or [], settle.get("margins") or []
            if settle.get("settled"):
                said = "settled"
            elif settle.get("left") is None or settle.get("left_margin") is None:
                said = f"not settled: the meshes move it both ways, by up to {_sig(max(margins) - min(margins), 2)}" if margins else "not settled"
            else:
                said = f"not settled: about {_sig(100 * settle['left'], 2)} % may remain, {_sig(settle['left_margin'], 2)} in margin"
            add("fe_settled", "results", "Whether the model's lowest margin has settled as the mesh is refined", said, key=True)
            if sizes and len(sizes) == len(margins):
                add("fe_meshes", "results", "Element sizes of the meshes compared", ", ".join(_sig(x, 3) for x in sizes), None, thickness)
                add("fe_mesh_margins", "results", "The model's lowest margin on each mesh, coarsest first", ", ".join(_margin(m) for m in margins))
        beam = check.get("beam") or {}
        for name, label, unit, decimals in (("shear_center", "Shear centre from the leading edge", length, 4),
                                            ("torsion_stiffness", "Torsion stiffness", units.get("stiffness", "N*m^2"), 0),
                                            ("first_bending_frequency", "First bending frequency", "Hz", 2)):
            pair = beam.get(name) or {}
            if pair.get("hand") is not None and pair.get("fe") is not None:
                add(f"{name}_hand", "checks", f"{label}, by hand", _fixed(pair["hand"], decimals), pair["hand"], unit)
                add(f"{name}_fe", "checks", f"{label}, by the finite element model", _fixed(pair["fe"], decimals), pair["fe"], unit)
        divergence = check.get("divergence_speed") or {}
        if divergence.get("hand") is not None and divergence.get("fe") is not None:
            add("divergence_hand", "checks", "Divergence speed, by hand", _fixed(divergence["hand"], 1), divergence["hand"], units.get("speed", "m/s"))
            add("divergence_fe", "checks", "Divergence speed, with the finite element model's stiffness", _fixed(divergence["fe"], 1), divergence["fe"],
                units.get("speed", "m/s"))
        if zone is not None and unknown:
            roots = settle.get("root_margins") if settle else None
            limits.append(f"Closer to the root than {_sig(zone, 3)} {length}, the finite element model has no settled value: it holds the root "
                          "fully clamped, where the stress has no finite value, so the root's own margin is not known from this model"
                          + (f". Its lowest there falls as the mesh is refined ({', '.join(_margin(m) for m in roots)})" if roots else "")
                          + "; a real root gives a little.")
            if fe.get("on_line"):
                limits.append(f"The model's lowest margin is on the line {_sig(zone, 3)} {length} out, one web height from the root, which "
                              "governs: the stresses rise toward the clamp.")
        elif zone is not None and root.get("margin_ultimate") is not None:
            limits.append(f"The finite element model holds the root fully clamped, which raises the stresses within about one web height of it "
                          f"({_sig(zone, 3)} {length}); at the root itself the model reads {_margin(root['margin_ultimate'])}. A real root gives a little.")
        runs.append({"what": "finite element check", **(check_run or {})})
    else:
        limits.append("No finite element check of this wing is among the project's runs, so its results are the hand calculation's alone.")
    # what the answer leaves out, a sentence each (ADR-0117 amendments 3 and 4): what the model leaves out where it ran, else the hand's
    left = report.get("not_checked") if check is None or "not_checked" not in check else check["not_checked"]
    limits += [str(words) for words in left or []]
    unmet = [r for r in report.get("rules") or [] if r.get("met") is False]
    add("rules_not_met", "checks", "Design rules not met, counted once for each layup, stretch and ply drop", str(len(unmet)), len(unmet))
    for words in dict.fromkeys(str(r.get("words")) for r in unmet):  # each rule once, with the layups it is not met by and how often
        found = [r for r in unmet if str(r.get("words")) == words]
        parts = list(dict.fromkeys(RULE_PARTS.get(str(r.get("part")), str(r.get("part"))) for r in found))
        times = "" if len(found) == 1 else f", {len(found)} times over their stretches and ply drops"
        named = parts[0] if len(parts) == 1 else f"{', '.join(parts[:-1])} and {parts[-1]}"
        limits.append(f"Design rule not met by the {named} layup{'s' if len(parts) > 1 else ''}{times}: {words}")
    not_run = report.get("not_run") or []
    if not_run:
        add("cases_not_run", "checks", "Flight cases not worked, for want of a value", str(len(not_run)), len(not_run))
    if material.get("strength_basis") == "mean":
        limits.append("The strengths are the material's test means, not design values, so every margin here is on mean strengths.")
    limits.append("The box between the spars is worked as one closed thin-walled cell; the skin ahead of the front spar and behind the rear "
                  "spar carries no load in the hand calculation.")
    return Record(kind="wing", title=str(wing.get("title") or "Untitled wing"), facts=tuple(facts), verdict=wing_verdict(report, check),
                  limits=tuple(limits), theory=wing_theory(check is not None), runs=tuple(runs))


# ----------------------------------------------------------------------------------------------------------------------- a coupon, a plate

CRITERION_NAMES = {"max_stress": "Maximum stress", "max_strain": "Maximum strain", "tsai_hill": "Tsai-Hill", "tsai_wu": "Tsai-Wu"}
# the engine's governing modes in short words, as the coupon page says them (`MODE_SHORT` in lib/studio-answer.ts)
MODE_SHORT = {"longitudinal tension": "tension along the fibres", "longitudinal compression": "compression along the fibres",
              "transverse tension": "tension across the fibres", "transverse compression": "compression across the fibres",
              "in-plane shear": "in-plane shear", "interactive": "the combined stresses", "none": "no stress"}
# a first failure at a plate's held edge or region, in the page's words (`HELD_CORNER_WORDS`, `HELD_EDGE_WORDS` in lib/studio-answer.ts)
HELD_CORNER_WORDS = ("where a held edge meets a free one: the stress there has no single value and keeps changing with the mesh, so this "
                     "number depends on the mesh and the real support decides")
HELD_EDGE_WORDS = "the stress changes as the mesh is refined: solve again with a smaller element size before relying on it"
# the second solver's check in the product's brief words (`verificationLine` in lib/studio-copy.ts, brief): no count, no program named
FOLLOWED_CHECK = ("Nonlinear geometry: one solver gives this answer, checked against published large-deflection problems. No second "
                  "solver checks it.")
NOT_RUN = "the second solver's check not run: "
AGREE = re.compile(r"(\d+)\s+of\s+(\d+)\s+recorded values agree")
EXTREMES = (("S11", "tension", "Largest tension along the fibres"), ("S11", "compression", "Largest compression along the fibres"),
            ("S22", "tension", "Largest tension across the fibres"), ("S22", "compression", "Largest compression across the fibres"),
            ("S12", "largest", "Largest in-plane shear"))
SIZES = (("length", "Length"), ("width", "Width"), ("tab_length", "Tab length"), ("hole_diameter", "Hole diameter"))
DIGITS = 4


def number(value: float) -> str:
    """A value as the coupon page prints it, in plain ASCII: four significant figures without trailing zeros, plain digits from 0.001 up
    to a million and an exponent outside, the site's one number rule (`number` in fea/src/anisotropy_fea/explain.py, lib/number-format.ts)."""
    if value == 0 or not math.isfinite(value):
        return f"{value:g}"
    rounded = float(f"{value:.{DIGITS - 1}e}")
    if 1e-3 <= abs(rounded) < 1e6:
        text = f"{rounded:.{DIGITS}g}"
        return text if "e" not in text else f"{rounded:f}".rstrip("0").rstrip(".")
    mantissa, exponent = f"{value:.{DIGITS - 1}e}".split("e")
    return f"{mantissa.rstrip('0').rstrip('.')}e{int(exponent):+03d}"


def held_sentence(at_corner: bool, subject: str = "The first failure") -> str:
    return f"{subject} is {HELD_CORNER_WORDS}." if at_corner else f"{subject} is at a held edge, where {HELD_EDGE_WORDS}."


def second_solver(result: str | None, first_nodes: int | None = None) -> str | None:
    """What the product says of the run's second-solver check, in its brief words, from the job's result line: checked, differs, not
    checked or, with nonlinear geometry, one solver's; None where the line says nothing of one. On the first mesh round a hole when the
    hole's mesh was refined after it (`verificationOf`)."""
    if not result:
        return None
    if result.startswith("nonlinear geometry"):
        return FOLLOWED_CHECK
    if result.startswith(NOT_RUN):
        return "Not checked by a second solver."
    counted = AGREE.search(result)
    if not counted:
        return None
    agree, of = int(counted.group(1)), int(counted.group(2))
    if first_nodes is None:
        line = "Checked by a second solver" if agree == of > 0 else "A second solver differs on some values: treat this result with care"
    else:  # the mesh goes before "differs", never between "differs on" and what differs
        mesh = f"the first mesh round the hole ({first_nodes} nodes)"
        line = (f"Checked by a second solver on {mesh}, not the finer one the answer is on" if agree == of > 0
                else f"A second solver, run on {mesh} and not the finer one the answer is on, differs on some values: treat this result with care")
    return line + "."


def hole_not_settled(facts: dict[str, Any]) -> str:
    meshes = f"{facts['hole_meshes']} meshes, from {facts['hole_first_nodes']} to {facts['hole_nodes']} nodes round it"
    return (f"The mesh round the hole was refined to the finest the element limit allows ({meshes}) and the answer did not settle, "
            + ("so whether the coupon holds is not known from this mesh." if facts.get("hole_not_known") else
               "but a ply fails and each finer mesh lowered R, so it fails all the same."))


def coupon_verdict(facts: dict[str, Any]) -> tuple[str, ...]:
    """The answer a coupon's or a plate's result leads with, in the page's words (`answerStat` in lib/studio-answer.ts): holds, fails
    or not known yet, with R (or, with nonlinear geometry, the failure index), by which criterion, which ply and where it is read; then
    an earlier failure outside that basis, why the answer is not known, and a first failure at a held edge, each where there is one."""
    if facts.get("isotropic"):
        return ("The material is isotropic: its yield and failure are not modelled yet, so no failure is reported.",)
    earliest = facts.get("earliest")
    if not facts.get("criteria") or earliest not in facts["criteria"]:
        return ("No failure criterion was chosen, so first-ply failure is not reported.",)
    followed, not_known = bool(facts.get("followed")), bool(facts.get("hole_not_known"))
    verdict = "Not known yet" if not_known else "Fails" if facts[f"{earliest}_fails"] else "Holds"
    measure = f"failure index {number(facts[f'{earliest}_index'])}" if followed else f"R = {number(facts[f'{earliest}_factor'])}"
    said = [f"{verdict}, {measure}.",
            f"{CRITERION_NAMES.get(earliest, earliest)}, ply {facts[f'{earliest}_ply']} · {number(facts[f'{earliest}_angle'])}°, "
            f"{facts['basis']}{', nonlinear geometry' if followed else ''}."]
    if "outside_criterion" in facts:
        where = ("At a grip edge" if facts.get("outside_touches_grip") else "Beside a tab line" if facts.get("outside_near_tab")
                 else f"Outside {facts['basis']}")
        singular = facts.get("outside_touches_grip") or facts.get("outside_near_tab")
        value = f"failure index {number(facts['outside_index'])}" if followed and "outside_index" in facts else f"R = {number(facts['outside_factor'])}"
        said.append(f"{where} {value}" + (", reported apart: stress there grows with a finer mesh." if singular else ", reported apart."))
    if not_known:
        if "hole_settled" in facts:
            said.append(hole_not_settled(facts))
        elif facts.get("hole_peak_beyond"):
            said.append(f"Beside the hole this laminate's stress peaks at {number(facts['hole_peak'])} times the far stress, past the "
                        f"{number(facts['hole_peak_measured'])} the mesh round the hole is measured for: a peak this sharp is read low, so R "
                        "can read high.")
    if facts.get(f"{earliest}_touches_held"):
        said.append(held_sentence(bool(facts.get(f"{earliest}_at_held_corner"))))
    return tuple(said)


THEORY_IDS = {
    "membrane": ("fea:1-what-the-membrane-model-represents-and-when-it-refuses", "fea:2-the-bilinear-quadrilateral",
                 "fea:4-solution-and-reactions"),
    "shell": ("fea:8-the-flat-shell-bending-transverse-shear-and-pressure",
              "fea:8-the-flat-shell-bending-transverse-shear-and-pressure-8-1-kinematics-and-the-laminate-law",
              "fea:8-the-flat-shell-bending-transverse-shear-and-pressure-8-2-the-mitc4-element",
              "fea:8-the-flat-shell-bending-transverse-shear-and-pressure-8-4-recovery-with-faces",
              "fea:8-the-flat-shell-bending-transverse-shear-and-pressure-8-7-how-thick-a-laminate-is-for-a-shell"),
    "plies": ("fea:6-ply-stresses-in-material-axes", "fea:7-first-ply-failure", "engine:5-failure", "engine:6-laminate-engineering-constants"),
    "standard": ("fea:9-the-quantities-of-a-test-standard",),
    "followed": ("fea:14-a-plate-followed-as-its-shape-changes", "fea:14-a-plate-followed-as-its-shape-changes-14-1-what-the-solver-does",
                 "fea:14-a-plate-followed-as-its-shape-changes-14-10-an-answer-that-does-not-scale"),
}


def coupon_theory(kind: str, facts: dict[str, Any]) -> tuple[str, ...]:
    """The theory a coupon's or a plate's report may rest on, by id: a coupon pulled in its plane as a membrane, a plate as a flat shell
    (and its shape followed, with nonlinear geometry); each ply's stresses and their failure; a test standard's quantities where the
    result has them. Only the ids the theory pages hold."""
    groups = ["shell" if kind == "plate" else "membrane", "plies"]
    if "tm_stress" in facts:
        groups.append("standard")
    if facts.get("followed"):
        groups.append("followed")
    known = {s.id for s in theory.sections()}
    return tuple(i for g in groups for i in THEORY_IDS[g] if i in known)


def _parsed(text: Any) -> float | None:
    try:
        value = float(str(text).strip())
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def coupon_record(kind: str, setup: dict[str, Any], facts: dict[str, Any], *, result: str | None, materials: dict[str, str], title: str,
                  run: dict[str, Any] | None = None) -> Record:
    """A coupon's or a plate's record: its setup as the project keeps it (`setup_tools.read_setup`), and the fact sheet its latest
    finished run of that same setup wrote (`explanation`, every value already printed to the page's digits), with that run's result
    line for its second solver's check. Nothing is computed here but how each value is printed."""
    facts_out: list[Fact] = []
    length, force, stress = facts.get("length_unit", "mm"), facts.get("force_unit", "N"), facts.get("stress_unit", "MPa")

    def add(fact_id: str, part: str, label: str, shown: str, value: float | None = None, unit: str = "", key: bool = False) -> None:
        facts_out.append(Fact(fact_id, part, label, shown, None if value is None else float(value), unit, key))

    def value(fact_id: str, part: str, label: str, name: str, unit: str = "", key: bool = False) -> None:
        if facts.get(name) is not None:
            add(fact_id, part, label, number(float(facts[name])), facts[name], unit, key)

    # the problem
    add("test", "problem", "Test", str(setup.get("test") or facts.get("test") or kind))
    if facts.get("standard"):
        add("standard", "problem", "Test standard", str(facts["standard"]))
    material = setup.get("material")
    add("material", "problem", "Ply material", materials.get(str(material), "the engineer's own material" if material == "own material"
                                                                  else str(material or "not chosen")))
    add("layup", "problem", "Layup, bottom ply first", str(facts.get("layup") or ""))
    for name, label in SIZES:
        written = (setup.get("size") or {}).get(name)
        if written:
            add(name, "problem", label, str(written), _parsed(written), length)
    if setup.get("element_size"):
        add("element_size", "problem", "Element size", str(setup["element_size"]), _parsed(setup["element_size"]), length)
    if kind == "plate":
        for n, line in enumerate(setup.get("held") or [], 1):
            add(f"held_{n}", "problem", "Held", str(line))
        for n, line in enumerate(setup.get("loaded") or [], 1):
            add(f"loaded_{n}", "problem", "Loaded", str(line))
    else:
        add("loading", "problem", "Loading", f"{facts['control']} of {number(float(facts['applied']))} {facts['applied_unit']} "
                                              f"{facts.get('applied_direction', '')}".strip(), facts["applied"])
    criteria = list(facts.get("criteria") or [])
    add("criteria", "problem", "Ply failure criteria", ", ".join(CRITERION_NAMES.get(c, c) for c in criteria) or "none chosen")

    # the results
    followed = bool(facts.get("followed"))
    value("reaction", "results", f"Reaction at {facts.get('reaction_set', 'the grip')}, {facts.get('reaction_sense') or facts.get('sense', '')}".rstrip(", "), "reaction", force,
          key=True)
    value("max_displacement", "results", "Largest displacement", "max_displacement", length, key=True)
    earliest = facts.get("earliest")
    if criteria and earliest in criteria and not facts.get("isotropic"):
        name = CRITERION_NAMES.get(earliest, earliest)
        if followed:
            value("first_ply", "results", f"Failure index at the applied loading, {name}, in {facts['basis']}", f"{earliest}_index", key=True)
        else:
            value("first_ply", "results", f"Load factor R at first-ply failure, {name}, in {facts['basis']}", f"{earliest}_factor", key=True)
        mode = MODE_SHORT.get(str(facts.get(f"{earliest}_mode")), str(facts.get(f"{earliest}_mode")))
        add("first_ply_where", "results", "Where the first ply fails",
            f"ply {facts[f'{earliest}_ply']} at {number(facts[f'{earliest}_angle'])}°, by {mode}, {facts.get(f'{earliest}_place', '')}".rstrip(", "),
            key=True)
        if followed:
            value("first_ply_share", "results", "Share of the applied loading where the first ply reaches its limit", f"{earliest}_percent_at_failure", "%")
        elif not facts.get("every_load"):
            value("first_ply_applied", "results", f"Applied {facts['control']} at first-ply failure", f"{earliest}_applied_at_failure",
                  str(facts.get("applied_unit", "")))
            if facts.get("control") != "force":
                value("first_ply_reaction", "results", "Reaction at first-ply failure", f"{earliest}_reaction_at_failure", force)
        for criterion in criteria:
            if criterion != earliest:
                other = CRITERION_NAMES.get(criterion, criterion)
                if followed:
                    value(f"index_{criterion}", "results", f"Failure index at the applied loading, {other}", f"{criterion}_index")
                else:
                    value(f"factor_{criterion}", "results", f"Load factor R at first-ply failure, {other}", f"{criterion}_factor")
    # where these are read: a sheet without a criterion names it apart (`ext_basis`); an older one is put right first (`older_runs`)
    place = facts.get("ext_basis") or (facts.get("basis") if criteria else None)
    for component, pick, words in EXTREMES:
        key_name = f"ext_{component}_{pick}"
        if facts.get(key_name) is not None:
            value(key_name, "results", f"{words}{f' in {place}' if place else ''}, ply {facts.get(f'{key_name}_ply')} at {number(facts.get(f'{key_name}_angle') or 0)}°",
                  key_name, stress)
    if facts.get("gauge_stand_off") is not None:
        value("gauge_stand_off", "results", "Distance inside each tab line the gauge section is read from", "gauge_stand_off", length)
    if "tm_stress" in facts:
        area = str(facts.get("tm_area_name", "area"))
        value("tm_stress", "results", f"Stress at the applied loading, over the {area}", "tm_stress", stress)
        value("tm_fpf_stress", "results", f"Stress at first-ply failure, over the {area}", "tm_fpf_stress", stress)
        value("tm_modulus", "results", f"{str(facts.get('tm_modulus_name', 'modulus')).capitalize()}, from the model", "tm_modulus",
              str(facts.get("modulus_unit", "")))
        value("tm_poisson", "results", "Poisson's ratio, from the model", "tm_poisson")
    if "deflection_ratio" in facts:
        value("deflection_ratio", "results", "Largest deflection, in times the plate's thickness", "deflection_ratio")
    if followed:
        value("followed_levels", "results", "Load levels the plate's shape was followed through", "followed_levels")

    # the checks
    line = second_solver(result, facts.get("hole_first_nodes") if "hole_settled" in facts else None)
    add("second_solver", "checks", "Second solver", line or "No second solver's check is recorded for this run.")
    if "hole_settled" in facts:
        meshes = f"{facts['hole_meshes']} meshes, from {facts['hole_first_nodes']} to {facts['hole_nodes']} nodes round it"
        add("hole_mesh", "checks", "Mesh round the hole",
            f"refined until the answer settled over {meshes}, within an estimated {number(facts['hole_left'])} %" if facts["hole_settled"]
            else f"did not settle over {meshes}", facts.get("hole_left"))
    elif facts.get("hole_peak") is not None:
        value("hole_peak", "checks", "Stress peak beside the hole, in times the far stress", "hole_peak")
        value("hole_peak_measured", "checks", "Largest peak the mesh round the hole is measured for", "hole_peak_measured")
    if "tm_modulus_theory" in facts and facts.get("tm_modulus") is not None:
        value("tm_modulus_theory", "checks", "Modulus by laminate theory", "tm_modulus_theory", str(facts.get("modulus_unit", "")))
    if facts.get("tm_poisson_theory") is not None and facts.get("tm_poisson") is not None:
        value("tm_poisson_theory", "checks", "Poisson's ratio by laminate theory", "tm_poisson_theory")
    if followed:
        value("followed_linear", "checks", "Largest displacement by a linear solve of the same plate", "followed_linear_displacement", length)
        if facts.get("followed_change_percent") is not None:
            add("followed_change", "checks", "The followed answer's largest displacement against the linear solve's",
                f"{number(facts['followed_change_percent'])} % {facts.get('followed_change', '')}".strip(), facts["followed_change_percent"])

    # the limits
    limits: list[str] = []
    if criteria and earliest in criteria and not facts.get("isotropic"):
        if followed:
            limits.append("The failure index is at the applied loading, 1 or more fails; with nonlinear geometry the answer does not scale with "
                          "the load, so no load factor is given. No ply damage is modelled, so the stresses at the applied loading are those "
                          "of a laminate with every ply whole.")
        else:
            limits.append("R is the load factor at first-ply failure, the onset of damage. The analysis is linear, so R scales the loading as "
                          "applied, and no ply damage is modelled: past the first ply's failure the stresses are those of a laminate with "
                          "every ply whole.")
        if facts.get(f"{earliest}_touches_grip"):
            limits.append("The first failure is in an element that touches a gripped tab, where the stress is not expected to settle as the "
                          "mesh is refined: read it as first damage at the grip.")
    if "deflection_ratio" in facts:
        limits.append(f"The plate's largest deflection is {number(facts['deflection_ratio'])} times its thickness of "
                      f"{number(facts['deflection_thickness'])} {length}. Past about half the thickness a linear solve overstates the "
                      "deflection; following the plate's shape as the load rises gives the truer answer.")
    if "shear_share_percent" in facts or "shear_share_times" in facts:
        share = (f"{number(facts['shear_share_percent'])} %" if "shear_share_percent" in facts else f"{number(facts['shear_share_times'])} times")
        ratio = facts["shear_share_percent"] / 100.0 if "shear_share_percent" in facts else facts["shear_share_times"]
        off = "tens of percent" if ratio >= 1.5 else "ten percent or more" if ratio >= 0.5 else "several percent"  # as fea's explain.off_by
        limits.append(f"The laminate is thick for a shell: the shear through its thickness stores {share} as much energy as its bending, above "
                      f"{number(facts['shear_share_limit_percent'])} %. A shell keeps each ply's in-plane stress straight through its "
                      f"thickness, so on a laminate this thick its stresses can be off by {off}; a model with each ply as a solid "
                      "is the check.")
        if "shear_spread_percent" in facts:
            limits.append("The shell carries the shear through the thickness in one stiffness, taken in the laminate's own axes; this laminate's "
                          f"plies change their shear flexibility with direction by up to {number(facts['shear_spread_percent'])} % more than one "
                          "stiffness can follow, so the shear's part of the answer is uncertain by about that much.")
    if facts.get("ext_note"):  # an older run without a criterion: where else a stress is higher was not kept
        limits.append(str(facts["ext_note"]))
    higher = [f"{words[0].lower()}{words[1:]} is {number(facts[f'whole_{c}_{pick}'])} {stress}, at element {facts.get(f'whole_{c}_{pick}_element')}"
              for c, pick, words in EXTREMES if abs(facts.get(f"whole_{c}_{pick}") or 0.0) > abs(facts.get(f"ext_{c}_{pick}") or 0.0)]
    if higher and not criteria:  # with a criterion the report says where a ply fails earlier outside the gauge section
        limits.append(f"Outside {place or 'the gauge section'} a stress is higher: {'; '.join(higher)}. At the clamped edge of a grip a stress grows as "
                      "the mesh is refined.")
    if line and not line.startswith("Checked by a second solver"):
        limits.append(line)
    limits.append("The material's strengths and stiffnesses are the material library's values as the run read them." if material != "own material"
                  else "The material's strengths and stiffnesses are the values the engineer typed in.")
    return Record(kind=kind, title=title or str(facts.get("designation") or f"Untitled {kind}"), facts=tuple(facts_out),
                  verdict=coupon_verdict(facts), limits=tuple(limits), theory=coupon_theory(kind, facts),
                  runs=({"what": "finite element analysis", **(run or {})},))


# ----------------------------------------------------------------------------------------------------------------------- the theory

def section(section_id: str) -> theory.Section:
    return next(s for s in theory.sections() if s.id == section_id)


def cited(found: theory.Section) -> str:
    """How a report names a theory section: the page and the section, with no program named (a section about how a program is used
    is named for the finite element model)."""
    title = PROGRAMS.sub("the finite element model", found.title).replace("in the finite element model", "as a finite element model")
    return f"{found.document}, {title}"


def equations(found: theory.Section) -> list[str]:
    """The equations a theory section prints, as its page writes them (TeX between ```math lines)."""
    return [block.strip() for block in re.findall(r"```math\n(.*?)\n```", found.text, re.DOTALL)]


def _opening(found: theory.Section) -> str:
    text = re.sub(r"```math.*?```", " ", found.shown, flags=re.DOTALL)
    text = re.sub(r"\$`([^`]*)`\$", r"\1", text)
    text = re.sub(r"\s+", " ", PROGRAMS.sub("the solver", text)).strip()
    return text[:THEORY_LINES].rsplit(" ", 1)[0] + ("…" if len(text) > THEORY_LINES else "")


# ----------------------------------------------------------------------------------------------------------------------- the call

def words() -> str:
    """What the model is given as its instructions: the Report agent's words for its call, then the shared rules every writer ends with."""
    return " ".join([specialists.agent(AGENT).words[CALL], specialists.rule("voice"), specialists.rule("decides")])


def view(record: Record, asked: str | None = None, refused: dict[str, Any] | None = None) -> dict[str, Any]:
    """What the model is shown: what the engineer asked of the report in their own words, if anything; the kind of project, the facts
    by id with their labels and printed values, the verdict and the limits in code's sentences, the theory sections on offer (an id, a
    name and their opening), and the sections a report has. Nothing of who asked, and neither the project's name nor the title of its
    model; with a report of its own that was refused, that report and the reasons."""
    shown: dict[str, Any] = {
        "asked": (asked or "").strip() or None,
        "project": record.kind,
        "sections": [{"key": key, "heading": heading} for key, heading in SECTIONS],
        "facts": [{"id": f.id, "part": f.part, "label": f.label, "value": f.shown + (f" {f.unit}" if f.unit else ""), "key": f.key}
                  for f in record.facts],
        "verdict": list(record.verdict),
        "limits": list(record.limits),
        "theory": [{"id": s.id, "name": cited(s), "opens": _opening(s), "equations": len(equations(s))} for s in map(section, record.theory)],
    }
    if refused is not None:
        shown["refused"] = refused
    return shown


def schema(record: Record) -> dict[str, Any]:
    entry = {"type": "object", "additionalProperties": False, "required": ["key", "paragraphs", "theory", "rows"],
             "properties": {"key": {"type": "string", "enum": list(KEYS)},
                            "paragraphs": {"type": "array", "items": {"type": "string"}},
                            "theory": {"type": "array", "items": {"type": "string", "enum": list(record.theory)}},
                            "rows": {"type": "array", "items": {"type": "string", "enum": list(record.ids)}}}}
    return {"type": "object", "additionalProperties": False, "required": ["sections"],
            "properties": {"sections": {"type": "array", "items": entry}}}


@dataclass
class Checked:
    """What the checks make of a report: its sections when it is kept, and why it cannot be."""

    sections: list[dict[str, Any]] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.reasons


def _close(written: float, values: list[float], token: str) -> bool:
    mantissa, _, exponent = token.lower().lstrip("+-").partition("e")
    decimals = len(mantissa.split(".")[1]) if "." in mantissa else 0
    allowed = 0.5 * 10.0 ** (-decimals) * (10.0 ** int(exponent) if exponent else 1.0)
    return any(abs(written - v) <= allowed + 1e-12 * abs(v) for v in values) or any(abs(abs(written) - abs(v)) <= allowed for v in values
                                                                                     if not token.startswith(("+", "-")))


def stray(text: str, record: Record) -> list[str]:
    """The numbers the text writes that the record does not hold, as written: each is held to a fact at the precision it is written
    (+1.114 is +1.1144, 0.05 is 0.051), and a number written with no sign may be a negative fact's size ("a margin 0.221 below zero")."""
    values = record.numbers()
    return list(dict.fromkeys(t for t in WRITTEN.findall(_plain(text)) if not _close(float(t), values, t)))


def unquoted(text: str, record: Record) -> str:
    """The text less every span it quotes from the verdict or the limits in quotation marks, word for word but for a full stop, and
    of at least `MIN_QUOTED_WORDS` words: such a quote is the engine's words, not a judgement of the model's own."""
    said = [_plain(s) for s in record.verdict + record.limits]

    def kept(found: re.Match[str]) -> str:
        span = _plain(found.group(1) if found.group(1) is not None else found.group(2)).strip().rstrip(".").strip()
        quoted = len(span.split()) >= MIN_QUOTED_WORDS and any(span in s for s in said)
        return "the verdict" if quoted else found.group(0)

    return QUOTED.sub(kept, text)


def _sentence_reasons(sentence: str, record: Record) -> list[str]:
    reasons = []
    approval = APPROVAL.search(sentence)
    if approval:
        reasons.append(f"it calls the design “{approval.group(0)}”, which no analysis here decides: the engineer does")
    judged = VERDICT.search(sentence)
    if judged and not any(_plain(sentence).rstrip(".") in _plain(said) for said in record.verdict + record.limits):
        reasons.append(f"“{sentence[:80]}” judges the result in words of its own (“{judged.group(0)}”): the verdict is the engine's, "
                       "placed by code, and a sentence may only quote it, word for word in quotation marks")
    return reasons


def _paragraph_reasons(text: Any, where: str, record: Record) -> list[str]:
    if not isinstance(text, str) or not text.strip():
        return [f"{where} has an empty paragraph"]
    reasons = []
    if len(text) > MAX_PARAGRAPH or "\n" in text.strip():
        reasons.append(f"{where} has a paragraph longer than {MAX_PARAGRAPH} characters, or of more than one line")
    numbers = stray(text, record)
    if numbers:
        reasons.append(f"{where} writes {', '.join(numbers)}, which the record does not hold")
    bare = unquoted(text.strip(), record)  # the verdict quoted is the product's words: a coupon's holds "R = 1.032" (amendment 2)
    if EQUATION.search(bare):
        reasons.append(f"{where} writes an equation or a piece of one (“{EQUATION.search(bare).group(0)}”): equations come only from the "
                       "theory sections it names")
    code = CODE.search(text)
    if code:
        reasons.append(f"{where} names code (“{code.group(0)}”): a report names no file, path, name of a variable or decision record")
    program = PROGRAMS.search(text)
    if program:
        reasons.append(f"{where} names a program (“{program.group(0)}”): call it the finite element model or the reference solver")
    banned = [b for b in banned_in(text) if not (program and b in ("CalculiX", "Abaqus", "PrePoMax"))]
    if banned:
        reasons.append(f"{where} says {', '.join(banned)}, words a customer's page never shows: say the hand calculation, the finite "
                       "element model or the analysis")
    for sentence in (s.strip() for s in _SENTENCE.split(bare) if s.strip()):
        reasons += [f"{where}: {r}" for r in _sentence_reasons(sentence, record)]
    return reasons


def tidied(listed: list[dict[str, Any]], record: Record) -> list[dict[str, Any]]:
    """A report's sections with what code settles of their layout settled, not refused (the bank's second real-model run, 2026-12-08:
    every first report was refused for one of these two): a row is shown once, in the section of its fact's part when that section
    shows it, else in the first that does; only the method names theory, so theory named anywhere else is taken out. A row the record
    does not hold is left for the checks to refuse."""
    def listed_of(entry: dict[str, Any], name: str) -> list[Any]:
        found = entry.get(name)
        return found if isinstance(found, list) else []

    showing: dict[str, list[str]] = {}
    for entry in listed:
        for row in listed_of(entry, "rows"):
            if isinstance(row, str) and row in record.ids:
                showing.setdefault(row, []).append(entry["key"])

    def home(row: str) -> str:
        part = record.fact(row).part
        return part if part in showing[row] else showing[row][0]

    out = []
    for entry in listed:
        rows = [r for r in listed_of(entry, "rows") if not (isinstance(r, str) and r in record.ids) or home(r) == entry["key"]]
        out.append({"key": entry["key"], "paragraphs": listed_of(entry, "paragraphs"),
                    "theory": listed_of(entry, "theory") if entry["key"] == "method" else [],
                    "rows": [r for i, r in enumerate(rows) if not isinstance(r, str) or r not in rows[:i]]})
    return out


def check_report(raw: dict[str, Any], record: Record) -> Checked:
    """The model's report read by code (the header's rules): the five sections in their order, each with at most `MAX_PARAGRAPHS`
    paragraphs and `MAX_ROWS` rows; every number a fact's; no equation, code, program or verdict of its own; the method resting on one
    to `MAX_THEORY` sections of the theory on offer; rows only of facts the record holds; and the results showing every key fact. A row
    shown twice and theory named outside the method are taken out first (`tidied`). What is kept is the model's words, the theory ids
    and the fact ids, never a value of its own."""
    found = Checked()
    listed = raw.get("sections")
    listed = listed if isinstance(listed, list) else []
    keys = [s.get("key") if isinstance(s, dict) else None for s in listed]
    if keys != list(KEYS):
        found.reasons.append(f"its sections are {', '.join(map(str, keys)) or 'none'}; a report has {', '.join(KEYS)}, once each, in that order")
        return found
    for key, entry in zip(KEYS, tidied(listed, record)):
        heading = dict(SECTIONS)[key]
        paragraphs, ids, rows = entry["paragraphs"], entry["theory"], entry["rows"]
        if len(paragraphs) > MAX_PARAGRAPHS:
            found.reasons.append(f"“{heading}” has {len(paragraphs)} paragraphs; a section has {MAX_PARAGRAPHS} at most")
        for text in paragraphs[:MAX_PARAGRAPHS]:
            found.reasons += _paragraph_reasons(text, f"“{heading}”", record)
        unknown = [str(i) for i in ids if i not in record.theory]
        if unknown:
            found.reasons.append(f"“{heading}” names theory not on offer: {', '.join(unknown)}")
        if key == "method" and not 1 <= len(ids) <= MAX_THEORY:
            found.reasons.append(f"the method rests on {len(ids)} theory sections; it names 1 to {MAX_THEORY} of those on offer")
        if len(set(map(str, ids))) != len(ids):
            found.reasons.append(f"“{heading}” names one theory section twice")
        bad = [str(r) for r in rows if r not in record.ids]
        if bad:
            found.reasons.append(f"“{heading}” shows rows the record does not hold: {', '.join(bad)}")
        if len(rows) > MAX_ROWS:
            found.reasons.append(f"“{heading}” shows {len(rows)} rows; a section shows {MAX_ROWS} at most")
        if key == "results":
            missing = [f.id for f in record.facts if f.key and f.id not in rows]
            if missing:
                found.reasons.append(f"the results leave out {', '.join(missing)}: a report shows every key result in its results")
        if not paragraphs and not rows and not ids and key != "limits":
            found.reasons.append(f"“{heading}” is empty")
        found.sections.append({"key": key, "paragraphs": [p.strip() for p in paragraphs if isinstance(p, str)], "theory": list(ids),
                               "rows": list(rows)})
    if not found.ok:
        found.sections = []
    return found


def template_report(record: Record) -> list[dict[str, Any]]:
    """The report code writes from the record alone, with no model: each part's facts as its table, the theory a report of this kind
    rests on; the limits are code's sentences, which every report shows (`shown`). It passes `check_report`, so it stands wherever the
    model's cannot."""
    method = [s for s in TEMPLATE_THEORY.get(record.kind, ()) if s in record.theory][:MAX_THEORY]
    by_part = {part: [f.id for f in record.facts if f.part == part and f.key] + [f.id for f in record.facts if f.part == part and not f.key]
               for part in PARTS}  # key facts first, so a part longer than a table still shows every one
    return [{"key": "problem", "paragraphs": [], "theory": [], "rows": by_part["problem"][:MAX_ROWS]},
            {"key": "method", "paragraphs": [], "theory": method, "rows": []},
            {"key": "results", "paragraphs": [], "theory": [], "rows": by_part["results"][:MAX_ROWS]},
            {"key": "checks", "paragraphs": [], "theory": [], "rows": by_part["checks"][:MAX_ROWS]},
            {"key": "limits", "paragraphs": [], "theory": [], "rows": []}]


TEMPLATE_THEORY = {"wing": ("engine:13-wing-section", "engine:13-wing-checks-of-every-case", "engine:5-failure",
                            "fea:10-the-wing-in-calculix-10-3-margins-deflection-and-twist"),
                   "coupon": ("fea:1-what-the-membrane-model-represents-and-when-it-refuses", "fea:7-first-ply-failure", "engine:5-failure",
                              "fea:9-the-quantities-of-a-test-standard"),
                   "plate": ("fea:8-the-flat-shell-bending-transverse-shear-and-pressure", "fea:7-first-ply-failure", "engine:5-failure",
                             "fea:14-a-plate-followed-as-its-shape-changes")}


@dataclass
class Written:
    """A report as written: its sections, who wrote them, and when the model's were set aside, why."""

    sections: list[dict[str, Any]]
    writer: str
    model: str | None
    withheld: bool = False
    reason: str | None = None


def write(assistant: Any, record: Record, calls: list, asked: str | None = None) -> Written:
    """The report of a record, with what the engineer asked of it (`asked`): the model's, checked, asked once more with the reasons
    when its first fails the checks; the template's when no model answered (with why, when one was asked) or its second report failed
    them too (`withheld`, with the reasons). Every call made is added to `calls`."""
    system, shape = words(), schema(record)
    reading = _billed(calls, assistant.report(view(record, asked), shape, system))
    if reading.raw is None:
        return Written(template_report(record), "template", None, reason=reading.reason)
    checked = check_report(reading.raw, record)
    if not checked.ok:
        again = _billed(calls, assistant.report(view(record, asked, {"report": reading.raw, "reasons": checked.reasons}), shape, system))
        if again.raw is not None:
            reading, checked = again, check_report(again.raw, record)
    if not checked.ok:
        return Written(template_report(record), "template", None, withheld=True, reason=reason_of(checked.reasons))
    return Written(checked.sections, reading.writer, reading.model)


# ----------------------------------------------------------------------------------------------------------------------- as shown

def shown(record: Record, sections: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """A report's sections as a page shows them, and as the report keeps them, so it reads as it was written whatever the theory pages
    say later: the heading; the engine's verdict first in the results; the record's limits first in the limits, in code's sentences,
    so no report leaves one out however short it is asked to be; the words; each theory section named with its equations as its page
    prints them; each row with its label and value from the record."""
    out = []
    for entry in sections:
        key = entry["key"]
        out.append({"key": key, "heading": dict(SECTIONS)[key],
                    "verdict": list(record.verdict) if key == "results" else [],
                    "stated": list(record.limits) if key == "limits" else [],
                    "paragraphs": list(entry["paragraphs"]),
                    "theory": [{"id": s.id, "cited": cited(s), "equations": equations(s)} for s in map(section, entry["theory"])],
                    "rows": [{"id": f.id, "label": f.label, "value": f.shown, "unit": f.unit} for f in map(record.fact, entry["rows"])]})
    return out


def numbers_shown(record: Record, sections: list[dict[str, Any]]) -> list[str]:
    """Every number a report shows that the record does not hold: none, for a report `check_report` kept or the template wrote. The
    routes ask this of every report before it is kept, so a report with a stray number is never stored, whoever wrote it."""
    texts = [p for s in sections for p in s["paragraphs"]] + [f.shown for s in sections for f in map(record.fact, s["rows"])]
    return [t for text in texts for t in stray(text, record)]

