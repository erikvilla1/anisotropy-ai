"""A model reads a loose question about a result into a fixed request (ADR-0100). The page offers what a question may name: the
quantities of its probe table, the plies with their angles, the regions, and whether an element is clicked. The model answers in a schema
that holds a kind, quantities and regions from those on offer, ply numbers, an element number and an end ("largest"); it holds no number
of a result, and the model is shown none. The guard here keeps the reading only when it stays inside the offer and the engineer's own
words hold the element it names. The page then runs the request on the results it shows (`lib/result-question.ts`), so every value the
engineer reads is one the solver wrote (ADR-0001).

The guard:
- the kind is one of values, extreme, failure, none; "none" is no request (the message is the setup's, or not about the results);
- "failure" (amendment 1) asks which ply fails first, whether the coupon fails or at what loading: it names no quantity, ply, element
  or region, and whatever of those the model wrote is dropped; the page answers with the package's own first-ply failure;
- the quantities are among those offered, each once, at least one;
- a ply is a whole number the laminate holds (plies may be named by angle or by position, so the message need not write the number;
  the page shows which plies it read);
- an element is a whole number the message writes: an element is only ever named by its number, or by a click ("here");
- an extreme names its end, and its region is one on offer;
- a question back may hold only numbers the message holds;
- "place" (ADR-0181 amendment 1) asks for a value at a place named in words: a point, points along a line, points out from a hole, points
  on a hole's edge, or a hole's stress concentration factor. Every coordinate, distance, multiple of the radius and angle is a number the
  message writes; a hole's place only on a model with a hole; a ply's quantity with a ply the laminate holds, the laminate's without one.
  The guard writes the place in the fea package's own words (`anisotropy_fea.places`), and the API's reader answers it from the run's
  stored result (`POST /v1/coupon-jobs/{job_id}/at`), so the model never sees a value here either.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from .numbers_read import whole_numbers
from .proposals import MAX_QUOTE, _decimal, _written, numbers_written

# The probe table's columns (lib/result-question.ts RESULT_ORDER: the fibre axes', then the laminate axes'), each in the words the model reads.
QUANTITIES: dict[str, str] = {
    "S11": "ply stress along the fibres, σ₁",
    "S22": "ply stress across the fibres, σ₂",
    "S12": "ply in-plane shear stress, τ₁₂",
    "Mises": "ply von Mises stress (a comparison quantity, not a composite failure criterion)",
    "Tresca": "ply Tresca stress (a comparison quantity)",
    "Max. Principal": "largest principal stress of the ply",
    "Mid. Principal": "middle principal stress of the ply",
    "Min. Principal": "smallest principal stress of the ply",
    "Pressure": "pressure stress of the ply",
    "E11": "ply strain along the fibres, ε₁",
    "E22": "ply strain across the fibres, ε₂",
    "E12": "ply engineering shear strain, γ₁₂",
    "S13": "ply shear stress through the thickness along the ply's own fibres, τ₁₃ (a shell's, between the plies, in the ply's fibre axes; "
           "τxz is SXZ)",
    "S23": "ply shear stress through the thickness across the ply's own fibres, τ₂₃ (a shell's, between the plies, in the ply's fibre axes; "
           "τyz is SYZ)",
    # the same ply in the laminate axes x and y, which do not turn with the ply (ADR-0066 amendment 4): what a drawing's x and y name
    "SX": "ply stress along the laminate's x axis, σx (the laminate axes, not the fibres)",
    "SY": "ply stress along the laminate's y axis, σy (the laminate axes, not the fibres)",
    "SXY": "ply in-plane shear stress in the laminate axes, τxy",
    "SXZ": "ply shear stress through the thickness on a face normal to x, τxz, in the laminate axes (a shell's, between the plies)",
    "SYZ": "ply shear stress through the thickness on a face normal to y, τyz, in the laminate axes (a shell's, between the plies)",
}
REGIONS: dict[str, str] = {
    "default": "no region named: the gauge section where the model has one, else the whole model",
    "gauge": "the gauge section, away from the grips",
    "whole": "the whole model, the grips' clamped edges included",
}
KINDS = ("values", "extreme", "failure", "place", "none")
SENSES = ("largest", "smallest", "magnitude")
MAX_PLIES = 200
# A place in words (ADR-0181 amendment 1), each kind as the model reads it; the hole's three only on a model with a hole.
PLACES: dict[str, str] = {
    "point": "one point, at the x and y the message writes, each with its length unit when the message writes one (\"12 in\")",
    "centre": "the centre of the model, its middle in plan, when the message names the centre or middle with no coordinates",
    "edge_middle": "the middle of one straight edge of the model, the edge the message places by the one coordinate it lies at (halfway "
                   "along the edge at x = 0, or the midpoint of the edge at y = 120 mm): that number in x or in y, the other null",
    "line": "points along a straight line from (x, y) to (to_x, to_y), at the distances from its start the message writes",
    "from_hole": "points out from the hole's centre on a line across the load or along it, at the multiples of the hole's radius the "
                 "message writes, and on the hole's edge itself when it names the edge",
    "hole_edge": "points on the hole's edge, at the angles from the load direction the message writes",
    "concentration": "the stress concentration factor at the hole: the largest stress along its edge over the far-field stress",
}
HOLE_PLACES = ("from_hole", "hole_edge", "concentration")
# What a place is read for: the model's key, the fea package's name, the words the model reads, and whether it is a ply's.
PLACE_QUANTITIES: dict[str, tuple[str, str, bool]] = {
    "stress_along_load": ("laminate_sigma_load", "the laminate's stress along the load, the mean through its thickness", False),
    "stress_across_load": ("laminate_sigma_across_load", "the laminate's stress across the load, the mean through its thickness", False),
    "shear_stress": ("laminate_tau_xy", "the laminate's in-plane shear stress, the mean through its thickness", False),
    "tangential": ("tangential", "the stress along the hole's edge (the tangential or hoop stress), the mean through the thickness unless "
                                 "a ply is named; on the hole's edge only", False),
    "S11": ("S11", "a ply's stress along its fibres, σ₁ (name the ply)", True),
    "S22": ("S22", "a ply's stress across its fibres, σ₂ (name the ply)", True),
    "S12": ("S12", "a ply's in-plane shear stress, τ₁₂ (name the ply)", True),
    "displacement": ("U", "how far the model moves there, the displacement's size", False),
    # a plate's values at a place and height (ADR-0181 amendment 2): its deflection, and a ply's stresses in the model's axes x, y and z
    "deflection": ("U3", "how far the model moves out of its plane there, along z: the deflection w", False),
    "sigma_x": ("sigma_x", "a ply's normal stress along the model's x axis, σx (name the ply or a height through the thickness)", True),
    "sigma_y": ("sigma_y", "a ply's normal stress along the model's y axis, σy (name the ply or a height through the thickness)", True),
    "tau_xy": ("tau_xy", "a ply's in-plane shear stress in the model's axes, τxy (name the ply or a height through the thickness)", True),
    "tau_xz": ("tau_xz", "a ply's shear stress through the thickness on a face normal to x, τxz, in the model's axes (name the ply or "
                         "a height)", True),
    "tau_yz": ("tau_yz", "a ply's shear stress through the thickness on a face normal to y, τyz, in the model's axes (name the ply or "
                         "a height)", True),
    "S13": ("S13", "a ply's shear stress through the thickness along its fibres, τ₁₃ (name the ply or a height)", True),
    "S23": ("S23", "a ply's shear stress through the thickness across its fibres, τ₂₃ (name the ply or a height)", True),
}
# The words that place a height through the laminate (ADR-0181 amendment 2), and the side of an interface between two plies.
HEIGHT_WORDS = ("top", "bottom", "mid")
SIDES = ("below", "above")
# A height written as a share of the thickness: "h/4", "-h/2", "3h/8", "0.25h", "+t/4" (h or t the whole thickness).
SHARE = re.compile(r"^\s*([+-])?\s*(\d+(?:\.\d+)?)?\s*\*?\s*[hHtT]\s*(?:/\s*(\d+(?:\.\d+)?))?\s*$")
# A height written as a length from the mid-plane: "0", "+2.5", "-1.25 mm", "-0.03 in" (ADR-0181 amendment 8).
HEIGHT_MM = re.compile(r"^\s*([+-])?\s*(\d+(?:\.\d+)?)\s*(mm|cm|m|in|inch|inches|\")?\s*$")
# A coordinate or distance written with its length unit ("12 in", "420 mm"): the unit goes with the place, and the reader takes it into
# the model's own unit (ADR-0181 amendment 8); a bare number is in the model's unit.
LENGTH = re.compile(r"^\s*([+-]?\d+(?:\.\d+)?)\s*(mm|cm|m|in|inch|inches|\")?\s*$")
UNIT_NAMES = {"mm": "mm", "cm": "cm", "m": "m", "in": "in", "inch": "in", "inches": "in", '"': "in"}
MOVES = ("displacement", "deflection")  # a shell moves as one through its thickness: a height asked with it changes nothing
DIRECTIONS = ("across_load", "along_load")
FACES = ("top", "bottom")
MAX_PLACE_POINTS = 64  # as the API's place request (`schemas.MAX_PLACE_POINTS`)


def place_quantities(hole: bool) -> list[str]:
    """The quantities a place is read for on this model: the tangential stress only where it has a hole."""
    return [key for key in PLACE_QUANTITIES if hole or key != "tangential"]


def place_schema(hole: bool) -> dict[str, Any]:
    """A place as the model writes it: its kind from those on offer, every number as a string copied from the message."""
    text, texts = {"anyOf": [{"type": "string"}, {"type": "null"}]}, {"type": "array", "items": {"type": "string"}}
    return {
        "type": "object",
        "properties": {
            "at": {"type": "string", "enum": [k for k in PLACES if hole or k not in HOLE_PLACES]},
            "x": text, "y": text, "to_x": text, "to_y": text, "distances": texts, "radii": texts, "edge": {"type": "boolean"},
            "direction": {"anyOf": [{"type": "string", "enum": list(DIRECTIONS)}, {"type": "null"}]}, "angles": texts,
            "quantity": {"type": "string", "enum": place_quantities(hole)},
            "ply": {"anyOf": [{"type": "integer"}, {"type": "null"}]},
            "face": {"anyOf": [{"type": "string", "enum": list(FACES)}, {"type": "null"}]},
            "height": text,
            "side": {"anyOf": [{"type": "string", "enum": list(SIDES)}, {"type": "null"}]},
        },
        "required": ["at", "x", "y", "to_x", "to_y", "distances", "radii", "edge", "direction", "angles", "quantity", "ply", "face",
                     "height", "side"],
        "additionalProperties": False,
    }


def question_schema(quantities: list[str], regions: list[str], hole: bool = False) -> dict[str, Any]:
    """The model's answer: names from those on offer, whole numbers for plies and an element, a place in words, and no other field."""
    return {
        "type": "object",
        "properties": {
            "kind": {"type": "string", "enum": list(KINDS)},
            "quantities": {"type": "array", "items": {"type": "string", "enum": list(quantities)}},
            "plies": {"type": "array", "items": {"type": "integer"}},
            "element": {"anyOf": [{"type": "integer"}, {"type": "null"}]},
            "here": {"type": "boolean"},
            "sense": {"anyOf": [{"type": "string", "enum": list(SENSES)}, {"type": "null"}]},
            "region": {"type": "string", "enum": list(regions)},
            "place": {"anyOf": [place_schema(hole), {"type": "null"}]},
            "question": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        },
        "required": ["kind", "quantities", "plies", "element", "here", "sense", "region", "place", "question"],
        "additionalProperties": False,
    }


def fibres_of(angle: Any) -> str:
    """Where a ply's fibres lie, in words: the page counts a ply's angle from y, the length (ADR-0065), so 0 is along y and 90 along x.
    The model reads a ply named by the direction of its fibres ("the ply with fibres along y") from these words, never from a count of
    its own (ADR-0100 amendment 4)."""
    try:
        a = Decimal(str(angle))
    except ArithmeticError:
        return "at an angle the page could not read"
    a = (a + 90) % 180 - 90  # a fibre has no arrow: into [-90, 90)
    if a == 0:
        return "along y, the length"
    if a == -90:
        return "along x, the width"
    return f"at {_written(abs(a))} degrees from y, the length, turned {'counterclockwise' if a > 0 else 'clockwise'}"


def model_view(message: str, quantities: list[str], plies: list[dict[str, Any]], gauge: bool, picked: bool, hole: bool = False) -> dict[str, Any]:
    """What the model may see: the message, the quantities and regions on offer in words, the plies with their angles, whether an
    element is clicked, and the places a value may be read at (a hole's only where the model has one). No result, no file, no name, note
    or source (R-11), no size of the model, and no region the engineer named."""
    regions = [key for key in REGIONS if key != "gauge" or gauge]
    return {"message": whole_numbers(message), "quantities": [{"key": key, "words": QUANTITIES[key]} for key in quantities],
            "plies": [{"ply": int(p["ply"]), "angle": p["angle"], "fibres": fibres_of(p["angle"])} for p in plies],
            "regions": [{"key": key, "words": REGIONS[key]} for key in regions], "element_clicked": bool(picked),
            "places": [{"key": key, "words": words} for key, words in PLACES.items() if hole or key not in HOLE_PLACES],
            "place_quantities": [{"key": key, "words": PLACE_QUANTITIES[key][1]} for key in place_quantities(hole)]}


@dataclass
class KeptQuestion:
    request: dict[str, Any] | None = None
    question: str | None = None
    dropped: list[str] = field(default_factory=list)


def _whole(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def question_guard(raw: dict[str, Any], message: str, view: dict[str, Any]) -> KeptQuestion:
    """What of the model's reading stands: the request, inside the offer and with an element the message writes, or none with the reasons;
    and a question back that holds only the message's numbers. `raw` is the model's answer as parsed; `view` is what it was shown."""
    kept = KeptQuestion()
    written = [abs(n) for n in numbers_written(whole_numbers(message))]  # as the model was shown it (`model_view`)
    question = raw.get("question")
    if isinstance(question, str) and question.strip():
        stray = [n for n in numbers_written(question) if abs(n) not in written]
        if len(question) > MAX_QUOTE:
            kept.dropped.append("the question back is too long")
        elif stray:
            kept.dropped.append("the question back holds numbers the message does not: " + ", ".join(_written(n) for n in stray))
        else:
            kept.question = question.strip()

    kind = raw.get("kind")
    if kind == "none":
        return kept
    if kind not in KINDS:
        kept.dropped.append(f"{kind!r} is not a kind of request")
        return kept
    if kind == "place":  # a value at a place named in words (ADR-0181 amendment 1), read by the API's reader from the stored result
        place, reason = place_read(raw.get("place"), written, view)
        if place is None:
            kept.dropped.append(reason or "the place is not one on offer")
            return kept
        kept.request = place
        return kept
    if kind == "failure":  # nothing the model names goes with it: the page reads the answer the package wrote (ADR-0100 amendment 1)
        kept.request = {"kind": "failure", "quantities": [], "plies": [], "element": None, "here": False, "sense": None, "region": "default"}
        return kept
    offered = [q["key"] for q in view["quantities"]]
    named = raw.get("quantities") if isinstance(raw.get("quantities"), list) else []
    quantities = [key for key in offered if key in named]
    if not quantities or any(key not in offered for key in named):
        kept.dropped.append("no quantity on offer is named" if not quantities else "a quantity that is not on offer is named")
        return kept
    count = len(view["plies"])
    plies_raw = raw.get("plies") if isinstance(raw.get("plies"), list) else []
    read = [_whole(v) for v in plies_raw[:MAX_PLIES]]
    plies = sorted({p for p in read if p is not None})
    if None in read or any(p < 1 or p > count for p in plies):
        kept.dropped.append(f"a ply is named that the laminate's {count} plies do not hold")
        return kept
    element = _whole(raw.get("element")) if raw.get("element") is not None else None
    if raw.get("element") is not None and (element is None or element < 1 or Decimal(element) not in written):
        kept.dropped.append("the element named is not a number the message writes")
        return kept
    here = raw.get("here") is True and element is None
    if kind == "values":
        kept.request = {"kind": "values", "quantities": quantities, "plies": plies, "element": element, "here": here, "sense": None, "region": "default"}
        return kept
    sense, region = raw.get("sense"), raw.get("region")
    if sense not in SENSES:
        kept.dropped.append("an extreme names no end (largest, smallest or magnitude)")
        return kept
    if region not in [r["key"] for r in view["regions"]]:
        kept.dropped.append(f"{region!r} is not a region on offer")
        return kept
    kept.request = {"kind": "extreme", "quantities": quantities, "plies": plies, "element": None, "here": False, "sense": sense, "region": region}
    return kept


def _numbers(raw: Any, written: list[Decimal], what: str, many: bool, units: set[str] | None = None) -> tuple[list[float] | None, str | None]:
    """The numbers the model copied for a place, each one the message writes, as floats; or why they do not stand. A coordinate or
    distance may carry its length unit as the message writes it ("12 in"): the unit is added to `units`."""
    values = raw if many else [raw]
    if many and not isinstance(raw, list):
        return None, f"the {what} are not a list"
    if len(values) > MAX_PLACE_POINTS:
        return None, f"a place is read at most at {MAX_PLACE_POINTS} {what}"
    out = []
    for value in values:
        number = _decimal_of(value)
        length = LENGTH.match(value.replace("−", "-")) if number is None and units is not None and isinstance(value, str) else None
        if length is not None:
            number = _decimal(length.group(1))
            if length.group(2):
                units.add(UNIT_NAMES[length.group(2)])
        if number is None:
            return None, f"{value!r} is not a number for the {what}"
        if abs(number) not in written:
            return None, f"the {what} hold {_written(number)}, which the message does not write"
        out.append(float(number))
    return out, None


def _decimal_of(value: Any) -> Decimal | None:
    """A number the model wrote as a string, alone: "1.5", "-45"; anything else is none."""
    return _decimal(value) if isinstance(value, str) else None


def place_read(raw: Any, written: list[Decimal], view: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
    """The model's place as a request the page sends to the API's reader: the fea package's place and quantity, and the ply named; or
    none, with why. `written` holds the size of every number the message writes."""
    if not isinstance(raw, dict):
        return None, "the message asks for a value at a place but names no place"
    offered = [p["key"] for p in view.get("places", [])]
    at, quantity = raw.get("at"), raw.get("quantity")
    if at not in offered:
        return None, (f"{at!r} is not a place on offer" if at in PLACES else "the place is not one on offer")
    if at != "concentration" and quantity not in [q["key"] for q in view.get("place_quantities", [])]:
        return None, "the quantity at the place is not one on offer"
    name, _, of_ply = PLACE_QUANTITIES.get(quantity, ("tangential", "", False))
    count = len(view["plies"])
    ply = _whole(raw.get("ply")) if raw.get("ply") is not None else None
    if raw.get("ply") is not None and (ply is None or not 1 <= ply <= count):
        return None, f"a ply is named that the laminate's {count} plies do not hold"
    units: set[str] = set()
    height, why = _height(raw.get("height"), written, units)
    if why:
        return None, why
    if quantity in MOVES:  # the shell's mid-surface moves as the whole thickness does: a ply or height asked with it changes nothing
        ply = height = None
    if at != "concentration":
        if of_ply and ply is None and height is None:
            return None, "a ply's stress is asked for and no ply or height through the thickness is named"
        if (ply is not None or height is not None) and not of_ply and quantity != "tangential":
            return None, ("the laminate's stress is the mean through its thickness, so it is read with no ply or height; ask for a ply's "
                          "stress (σ₁, σ₂, τ₁₂, or σx, σy, τxy in the model's axes) in a ply or at a height")
        if quantity == "tangential" and at != "hole_edge":
            return None, "the tangential stress is read on the hole's edge"
    face = raw.get("face") if raw.get("face") in FACES else None
    side = raw.get("side") if raw.get("side") in SIDES else None
    through: dict[str, Any] | None = None
    if at != "concentration" and height is not None:  # a height, with the ply it lies in when one is named, and the side of an interface
        through = {**({"ply": ply} if ply is not None else {}), **height, **({"side": side} if side and ply is None else {})}
    elif at != "concentration" and ply is not None:
        through = {"ply": ply, **({"face": face} if face else {})}

    def numbers(key: str, what: str, many: bool = True) -> list[float]:
        got, why = _numbers(raw.get(key), written, what, many, units if what in ("coordinates", "distances") else None)
        if got is None:
            raise _Refused(why or what)
        return got

    try:
        if at == "centre":
            place: dict[str, Any] = {"point": "centre"}
        elif at == "point":
            place = {"point": numbers("x", "coordinates", False) + numbers("y", "coordinates", False)}
        elif at == "edge_middle":  # the edge by the one coordinate it lies at; the fea package finds its middle (ADR-0181 amendment 4)
            given = [key for key in ("x", "y") if raw.get(key) is not None]
            if len(given) != 1:
                return None, "an edge is placed by the one coordinate it lies at, x or y, and not by both"
            place = {"point": {"edge_middle": {given[0]: numbers(given[0], "coordinates", False)[0]}}}
        elif at == "line":
            distances = numbers("distances", "distances")
            if not distances:
                return None, "a line names no distance along it"
            place = {"line": {"from": numbers("x", "coordinates", False) + numbers("y", "coordinates", False),
                              "to": numbers("to_x", "coordinates", False) + numbers("to_y", "coordinates", False)}, "at": distances}
        elif at == "from_hole":
            radii = numbers("radii", "multiples of the radius")
            if raw.get("edge") is True:
                radii = [1.0, *[r for r in radii if r != 1.0]]
            if not radii:
                return None, "no multiple of the hole's radius is named, nor its edge"
            if raw.get("direction") not in DIRECTIONS:
                return None, "the line out from the hole is named neither across the load nor along it"
            place = {"from_hole": {"angle_deg": 90.0 if raw["direction"] == "across_load" else 0.0, "zero": "load"}, "radii": radii}
        elif at == "hole_edge":
            angles = numbers("angles", "angles")
            if not angles:
                return None, "no angle on the hole's edge is named"
            place = {"hole_edge": {"zero": "load"}, "angles_deg": angles}
        else:
            place, name = {"concentration": {}}, "tangential"
    except _Refused as refused:
        return None, str(refused)
    if through is not None:
        place["through"] = through
    if len(units) > 1:
        return None, f"the place's lengths are written in {' and '.join(sorted(units))}: write them in one unit"
    if units:
        place["unit"] = units.pop()
    return {"kind": "place", "quantities": [], "plies": [ply] if ply is not None and at != "concentration" else [], "element": None,
            "here": False, "sense": None, "region": "default", "place": place, "quantity": name}, None


class _Refused(ValueError):
    pass


def _height(raw: Any, written: list[Decimal], units: set[str] | None = None) -> tuple[dict[str, Any] | None, str | None]:
    """A height through the laminate as the model copied it from the message (ADR-0181 amendment 2), in the fea package's words: "top",
    "bottom" or "mid" for the surfaces and the mid-plane; a share of the whole thickness ("h/4", "-h/2", "3h/8", "0.25h"); or millimetres
    from the mid-plane ("0", "+2.5"). Every number in it is one the message writes. None when no height is named; else why it does not stand."""
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return None, None
    if not isinstance(raw, str):
        return None, "the height is not written as the message writes it"
    text = raw.strip().replace("−", "-").replace("–", "-")  # a true minus is a minus ("−h/4", "−50 mm")
    if text.lower() in HEIGHT_WORDS:
        return {"z": text.lower()}, None
    share = SHARE.match(text)
    if share:
        sign, times, over = share.groups()
        for number in (times, over):
            if number is not None and abs(Decimal(number)) not in written:
                return None, f"the height holds {number}, which the message does not write"
        fraction = float(Decimal(times or "1") / Decimal(over or "1")) * (-1.0 if sign == "-" else 1.0)
        if not -0.5 <= fraction <= 0.5:
            return None, f"a height of {text} is outside the laminate, which runs from -h/2 to h/2 about its mid-plane"
        return {"fraction": fraction}, None
    millimetres = HEIGHT_MM.match(text)
    if millimetres:
        sign, number, unit = millimetres.groups()
        if abs(Decimal(number)) not in written:
            return None, f"the height holds {number}, which the message does not write"
        if unit and units is not None:
            units.add(UNIT_NAMES[unit])
        return {"z": float(Decimal(number)) * (-1.0 if sign == "-" else 1.0)}, None
    return None, f"{text!r} is not a height through the laminate: write it as h/4, -h/2, a height from the mid-plane with its unit (-0.03 in, 1.5 mm), top, bottom or mid"
