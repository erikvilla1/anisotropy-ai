"""Made-up problems for the direct answers as a whole (ADR-0248), each with the calls that answer it written by hand and its numbers worked by our own formulas.

In a message, <name|words with {name}> marks the words that state a value, so that a test can take them out. Every other place writes a value as {name}."""

import math
from dataclasses import dataclass, field
from typing import Any, Callable

from own_formulas import bent, bent_limit, shear_lag

LB, IN = 4.4482216152605, 25.4
UNITS = {"mm": 1, "in": IN, "N": 1, "kN": 1000, "lb": LB, "kip": 1000 * LB, "MPa": 1, "GPa": 1000, "ksi": 1000 * LB / IN**2, "Msi": 1e6 * LB / IN**2, "psi": LB / IN**2,
         "N/mm": 1, "kN/m": 1, "N/m": 0.001, "lb/in": LB / IN, "1/mm": 1, "1/in": 1 / IN, None: 1, "": 1}


@dataclass(frozen=True)
class Problem:
    name: str
    message: str
    values: dict[str, tuple[float, str]]
    parts: list[dict[str, Any]]
    owed: Callable[[dict[str, float]], dict[str, float]]  # every number the answer may show, by the id of its row; a value that is not there raises KeyError
    kind: str | None = None
    entries: str = ""
    steps: tuple[tuple[str, dict[str, str]], ...] = ()
    changed: dict[str, float] = field(default_factory=dict)  # a second value for a name, where one and a quarter times the first is no value for it
    bare: tuple[tuple[str, str], ...] = ()  # (the row the factor belongs in, the row without it)


def lap(v, *, half=1.0, one_side=True):
    """The rows of a bond of one step. `half`: a double lap's own two bonds share the load, each on half of the middle part."""
    out = {}
    gi, go = v["ei"] * v["ti"] * half, v["eo"] * v["to"]
    lam, start, end = shear_lag(gi, go, v["L"], v["G"], v["eta"])
    peak = max(start, end) * half
    out["s1.step1_exponent"] = lam
    if "p" in v or "F" in v:
        p = v["p"] if "p" in v else v["F"] / v["b"]
        out |= {"s1.load": p, "s1.peak_shear": p * peak, "s1.average_shear": p * half / v["L"], "s1.peak_over_average": peak * v["L"] / half, "s1.shear_at_start": p * start * half,
                "s1.shear_at_end": p * end * half, "s1.stress_load_in": p / v["ti"], "s1.stress_load_out": p * half / v["to"]}
        if one_side:
            shape = (v["ti"], v["ei"], v["to"], v["eo"], v["L"], v["G"], v["eta"], 3 * v["G"])
            tau, peel, skin_in, skin_out = bent(p, *shape)
            out |= {"s1.bent_peak_shear": tau, "s1.bent_peel": peel, "s1.bent_stress_load_in": skin_in, "s1.bent_stress_load_out": skin_out}
    if "S" in v:
        limits = {"s1.limit": v["S"] / peak}
        if one_side:
            limits["s1.bent_limit"] = bent_limit(v["S"], v["ti"], v["ei"], v["to"], v["eo"], v["L"], v["G"], v["eta"], 3 * v["G"])
        for name, limit in limits.items():
            out[f"{name}_load"] = limit
            if "b" in v:
                out[f"{name}_total"] = limit * v["b"]
            if "s1.load" in out:
                out |= {f"{name}_reserve_factor": limit / out["s1.load"], f"{name}_margin": limit / out["s1.load"] - 1}
    return out


def bolts(v, *, planes=1, rows=1):
    """The rows of a bolted joint whose bolts are all alike and share the load alike. The middle plate of a double shear joint takes the whole of a bolt's load in bearing."""
    out, area = {}, math.pi * v["d"] ** 2 / 4
    n = v["n"] * rows if "n" in v else 1
    ways = {"bolt_shear": (v.get("Ss"), planes * area), "bearing_inner": (v.get("Si"), v["d"] * v["ti"]), "bearing_outer": (v.get("So"), v["d"] * v["to"] * planes)}
    least = min((s * a, way) for way, (s, a) in ways.items() if s)
    out |= {"s1.least_per_bolt": least[0], "s1.first_total": least[0] * n, "s1.first": least[1]}
    load = v["F"] if "F" in v else v["f"] * n if "f" in v else None
    factor = v.get("FS", 1)
    out |= {"s1.allowed_total": least[0] * n / factor}
    for way, (strength, on) in ways.items():
        if load:
            out |= {f"s1.{way}_stress": load / n / on, "s1.load_total": load, "s1.bolt_load": load / n}
        if strength:
            out |= {f"s1.{way}_total": strength * on * n, f"s1.{way}_per_bolt": strength * on}
            if load:
                out |= {f"s1.{way}_reserve_factor": strength * on * n / load / factor, f"s1.{way}_margin": strength * on * n / load / factor - 1}
    if load:
        out |= {"s1.bolt_shear": load / n / planes / area, "s1.inner_bearing": out["s1.bearing_inner_stress"], "s1.outer_bearing": out["s1.bearing_outer_stress"]}
    return out


def _with(rows, v, row, bent_row, name, of):
    """A step's row on a result, and the same on the one beside it."""
    return {f"s2.{name}": of(rows[row]), f"s2.{name}_of_{bent_row.replace('.', '_')}": of(rows[bent_row])} if row in rows else {}


def bonded_margin(v):
    rows = lap(v)
    if "FS" not in v:
        return rows
    return rows | _with(rows, v, "s1.limit_reserve_factor", "s1.bent_limit_reserve_factor", "margin", lambda r: r / v["FS"] - 1)


def bonded_double(v):
    rows = lap(v, half=0.5, one_side=False)
    return rows if "FS" not in v else rows | {"s2.allowed": rows["s1.limit_total"] / v["FS"]}


def bonded_width(v):
    if any(one not in v for one in ("ti", "to", "ei", "eo", "eta", "G")):  # what is asked is the average and the whole load, which need none of these
        return {"s1.average_shear": v["q"] / v["L"], "s2.total": v["q"] * v["w"]}
    rows = lap({**v, "p": v["q"]}, one_side=True)
    return rows | {"s2.total": v["q"] * v["w"]}


def rivet_count(v):
    rows = bolts(v)
    per = rows["s1.least_per_bolt"]
    return rows | {"s2.count": math.ceil(v["F"] * v.get("FS", 1) / per - 1e-9)}


def share_of(v):
    return {"s1.share": v["F"] / v["n"]}


LAP_ENTRIES = ("adherends.load_in.modulus {ei}; adherends.load_out.modulus {eo}; steps.count 1; steps.1.length {L}; steps.1.load_in_thickness {ti}; steps.1.load_out_thickness {to}; "
               "adhesives.count 1; adhesives.1.shear_modulus {G}; adhesives.1.thickness {eta}")
PLATES = "members.inner.thickness {ti}; members.inner.bearing_strength {Si}; members.outer.thickness {to}; members.outer.bearing_strength {So}; bolt.diameter {d}; bolt.shear_strength {Ss}"

PROBLEMS = [
    Problem(
        "a single lap of unlike metals, its peak and its margin with a factor",
        "A steel strap <ti|{ti} thick> is bonded in a single lap to an aluminium strap <to|{to} thick>. <L|The overlap is {L} long.> <b|Both straps are {b} wide.> <eta|The film is {eta} thick.> "
        "<G|The film's shear modulus is {G}.> <S|The film's shear strength is {S}.> <ei|The steel has E = {ei}.> <eo|The aluminium has E = {eo}.> <F|The joint is pulled with {F}.> "
        "What is the peak shear stress in the film? What is its margin of safety<FS| with a factor of safety of {FS}>?",
        {"ti": (1.6, "mm"), "to": (3, "mm"), "L": (40, "mm"), "b": (32, "mm"), "eta": (0.15, "mm"), "G": (1.2, "GPa"), "S": (55, "MPa"), "ei": (205, "GPa"), "eo": (71, "GPa"), "F": (4.8, "kN"),
         "FS": (1.4, "")},
        [{"quote": "What is the peak shear stress in the film", "rows": ["s1.peak_shear"]}, {"quote": "What is its margin of safety< with a factor of safety of {FS}>", "rows": ["s2.margin"]}],
        bonded_margin, "bonded_joint", LAP_ENTRIES + "; adhesives.1.shear_strength {S}; applied.force {F}; applied.width {b}",
        (("margin", {"reserve_factor": "s1.limit_reserve_factor", "factor": "{FS}"}),), bare=(("s2.margin", "s1.limit_margin"),)),
    Problem(
        "a double lap in inches, the load it carries with a factor",
        "A titanium plate <ti|{ti} thick> stands between two aluminium straps<to|, each {to} thick>, and is bonded to both. <L|The bond runs {L} along the load on each side of the plate.> "
        "<b|The joint is {b} wide.> <eta|Each bondline is {eta} thick.> <G|The adhesive has a shear modulus of {G}.> <S|The adhesive has a shear strength of {S}.> <ei|Titanium: E = {ei}.> "
        "<eo|Aluminium: E = {eo}.> What load can the joint carry<FS| with a factor of safety of {FS}>?",
        {"ti": (0.2, "in"), "to": (0.125, "in"), "L": (1.75, "in"), "b": (3, "in"), "eta": (0.008, "in"), "G": (65, "ksi"), "S": (5.2, "ksi"), "ei": (16.5, "Msi"), "eo": (10.3, "Msi"), "FS": (2.5, "")},
        [{"quote": "What load can the joint carry< with a factor of safety of {FS}>", "rows": ["s2.allowed"]}],
        bonded_double, "bonded_joint", "middle load_in; " + LAP_ENTRIES + "; adhesives.1.shear_strength {S}; applied.width {b}",
        (("allowed", {"of": "s1.limit_total", "factor": "{FS}"}),), bare=(("s2.allowed", "s1.limit_total"),)),
    Problem(
        "a lap under a load for each unit of width, and the whole load of it",
        "Two carbon laminates are bonded in a single lap. <ti|The upper laminate is {ti} thick.> <to|The lower laminate is {to} thick.> <ei|The upper laminate has a modulus of {ei} along the load.> "
        "<eo|The lower laminate has a modulus of {eo} along the load.> <L|The overlap is {L}.> <eta|The bondline is {eta} thick.> <G|The adhesive's shear modulus is {G}.> <q|The upper laminate is pulled with {q}.> "
        "<w|The lap is {w} wide.> What is the average shear stress in the adhesive? What is the total load on the lap?",
        {"ti": (2.4, "mm"), "to": (3.6, "mm"), "ei": (62, "GPa"), "eo": (48, "GPa"), "L": (30, "mm"), "eta": (0.25, "mm"), "G": (780, "MPa"), "q": (150, "N/mm"), "w": (85, "mm")},
        [{"quote": "What is the average shear stress in the adhesive", "rows": ["s1.average_shear"]}, {"quote": "What is the total load on the lap", "rows": ["s2.total"]}],
        bonded_width, "bonded_joint", LAP_ENTRIES + "; applied.load {q}; applied.width {w}", (("total", {"per_width": "{q}", "width": "{w}"}),)),
    Problem(
        "bolts in one row in single shear, the margin with a factor",
        "Two plates are joined in single shear by <n|{n} bolts in one row>. <d|The bolts are {d} in diameter and fill their holes.> <ti|The upper plate is {ti} thick.> <to|The lower plate is {to} thick.> "
        "<Ss|The bolts have a shear strength of {Ss}.> <Si|The upper plate has a bearing strength of {Si}.> <So|The lower plate has a bearing strength of {So}.> <F|The joint carries {F}.> "
        "What is the margin of safety in shear of the bolts<FS| with a factor of safety of {FS}>?",
        {"n": (5, ""), "d": (8, "mm"), "ti": (4.5, "mm"), "to": (6, "mm"), "Ss": (410, "MPa"), "Si": (640, "MPa"), "So": (520, "MPa"), "F": (38, "kN"), "FS": (1.6, "")},
        [{"quote": "What is the margin of safety in shear of the bolts< with a factor of safety of {FS}>", "rows": ["s1.bolt_shear_margin"]}],
        bolts, "bolted_joint", "shear single; " + PLATES + "; rows.count 1; rows.1.bolts {n}; applied.force {F}; safety.factor {FS}", changed={"n": 7}),
    Problem(
        "bolts in double shear in inches, the load the joint carries with a factor",
        "A steel lug plate <ti|{ti} thick> passes between two side plates<to|, each {to} thick>, held by <n|{n} bolts in a single row> in double shear. <d|The bolts have a diameter of {d}.> "
        "<Ss|Their shear strength is {Ss}.> <Si|The lug plate's bearing strength is {Si}.> <So|The side plates' bearing strength is {So}.> What load can the joint carry<FS| with a factor of safety of {FS}>?",
        {"ti": (0.5, "in"), "to": (0.3125, "in"), "n": (3, ""), "d": (0.375, "in"), "Ss": (75, "ksi"), "Si": (110, "ksi"), "So": (85, "ksi"), "FS": (2, "")},
        [{"quote": "What load can the joint carry< with a factor of safety of {FS}>", "rows": ["s1.allowed_total"]}],
        lambda v: bolts(v, planes=2), "bolted_joint", "units US; shear double; " + PLATES + "; rows.count 1; rows.1.bolts {n}; safety.factor {FS}", changed={"n": 5},
        bare=(("s1.allowed_total", "s1.first_total"),)),
    Problem(
        "how many rivets a splice needs",
        "A riveted lap joins an upper sheet to a lower one in single shear. <d|The rivets are {d} in diameter.> <Ss|The rivets are good for {Ss} in shear.> <ti|The upper sheet is {ti} thick.> "
        "<to|The lower sheet is {to} thick.> <Si|The upper sheet is good for {Si} in bearing.> <So|The lower sheet is good for {So} in bearing.> "
        "How many rivets are needed to carry <F|{F}><FS| with a factor of safety of {FS}>?",
        {"d": (4.8, "mm"), "Ss": (260, "MPa"), "ti": (1.8, "mm"), "to": (2.2, "mm"), "Si": (430, "MPa"), "So": (390, "MPa"), "F": (17.5, "kN"), "FS": (1.5, "")},
        [{"quote": "How many rivets are needed to carry <{F}>< with a factor of safety of {FS}>", "rows": ["s2.count"]}],
        rivet_count, "bolted_joint", "shear single; " + PLATES + "; applied.force {F}; safety.factor {FS}",
        (("count", {"needed": "{F}", "each": "s1.least_per_bolt", "factor": "{FS}"}),)),
    Problem(
        "a load given for each bolt",
        "Two straps are joined in single shear by <n|{n} bolts in one row>. <f|Each bolt carries {f}.> <d|The bolts are {d} in diameter.> <ti|The upper strap is {ti} thick.> <to|The lower strap is {to} thick.> "
        "<Ss|The bolts' shear strength is {Ss}.> <Si|The upper strap's bearing strength is {Si}.> <So|The lower strap's bearing strength is {So}.> What is the shear stress in the bolts?",
        {"n": (6, ""), "f": (3.4, "kN"), "d": (5, "mm"), "ti": (2, "mm"), "to": (3.2, "mm"), "Ss": (350, "MPa"), "Si": (610, "MPa"), "So": (480, "MPa")},
        [{"quote": "What is the shear stress in the bolts", "rows": ["s1.bolt_shear"]}],
        bolts, "bolted_joint", "shear single; " + PLATES + "; rows.count 1; rows.1.bolts {n}; rows.all.bolt_load {f}", changed={"n": 8}),
    Problem(
        "a strength over a stress, with a factor",
        "<S|A bar has a yield strength of {S}.> <s|It is stressed to {s}.> What is its margin of safety<FS| with a factor of safety of {FS}>?",
        {"S": (276, "MPa"), "s": (120, "MPa"), "FS": (1.5, "")},
        [{"quote": "What is its margin of safety< with a factor of safety of {FS}>", "rows": ["s1.margin"]}],
        lambda v: {"s1.margin": v["S"] / v["s"] / v.get("FS", 1) - 1}, steps=(("margin", {"strength": "{S}", "stress": "{s}", "factor": "{FS}"}),)),
    Problem(
        "a load shared by pins, in pounds",
        "<F|A bracket carries {F}.> <n|{n} pins share it equally.> What is the load on each pin?",
        {"F": (5400, "lb"), "n": (9, "")}, [{"quote": "What is the load on each pin", "rows": ["s1.share"]}], share_of, steps=(("share", {"total": "{F}", "count": "{n}"}),), changed={"n": 12}),
    Problem(
        "a shear modulus from a modulus and a Poisson's ratio",
        "<E|A resin has a modulus of {E}.> <nu|Its Poisson's ratio is {nu}.> What is its shear modulus?",
        {"E": (3.4, "GPa"), "nu": (0.36, "")}, [{"quote": "What is its shear modulus", "rows": ["s1.shear_modulus"]}],
        lambda v: {"s1.shear_modulus": v["E"] / 2 / (1 + v["nu"])}, steps=(("shear_modulus", {"modulus": "{E}", "poisson": "{nu}"}),), changed={"nu": 0.42}),
]
