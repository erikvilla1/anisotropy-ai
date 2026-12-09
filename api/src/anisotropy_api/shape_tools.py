"""A model's shape as CAD sees it (ADR-0148), the first step of making a part in CAD before it is analysed in FEA, for a coupon and a plate.
A coupon's or a plate's shape is already a few rows of its setup (the length, the width, the tabs, a hole), and the fea package draws the
part from them (ADR-0146) and judges them in its setup check. So the shape is read and changed through those rows, and nothing here holds
a geometry of its own or a rule of its own.

- `shape_map`: what the shape is made of, for a reader with no page (the AI among them): each size with its row, its plain names, its unit,
  the form's rule for it and its value as written or as the fea package chose it; the features it may have and which it has; the zones
  the fea section fills with plies; and the sizes of the test standard's own coupons.
- `change_shape`: typed shape changes (set a size, scale it, add to it, turn a feature on or off), compiled into the row changes of
  `setup_tools.change_setup` and made on a copy, every one or none. A relative change is worked here in decimals from the row as written,
  or as the package chose it: no model computes a number (ADR-0001).
- `judged`: what the setup check says about the shape: its problems that name a size row, so a part that cannot be drawn is never applied.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from . import setup_tools
from .setup_tools import HOLE_KEYS, _decimal, _field, _text, _visible, form_definition, form_of, unit_labels, units_of

TEMPLATES = ("coupon", "plate")
SHAPE_ACTIONS = ("set", "scale", "add", "feature")
FEATURE_IDS = ("tabs", "hole", "dog_bone")
MAX_SHAPE_CHANGES = 24
# Every size row a coupon or a plate may have, in the order the part is described: its outline, a dog-bone's narrow section, its tabs, a hole.
SIZE_KEYS = ("length", "width", "tab_length", "narrow_width", "narrow_length", "radius", "outer_radius", "tab_thickness", "tab_bevel", "hole_diameter")
# The sizes the tension screen offers (SIZE_KEYS in lib/tension-screen.ts): a coupon's, where every test is not offered (ADR-0089), and an
# open-hole coupon's hole, offered with it since ADR-0089 amendment 9.
TENSION_SIZE_KEYS = ("length", "width", "tab_length")
OPEN_HOLE_SIZE_KEYS = (*TENSION_SIZE_KEYS, "hole_diameter")
DOGBONE_ROWS = ("narrow_width", "narrow_length", "radius", "outer_radius")
TAB_ROWS = ("tab_thickness", "tab_bevel", "tab_material")
DEGREE_WORDS = ("deg", "degs", "degree", "degrees", "°")
# The words a size is asked by, for a reader of sentences (the page's and the planner's, from slice 2 of the CAD plan). A plate's tab
# length is its tabs' length; a coupon's is the length its grips hold.
NAMES: dict[str, tuple[str, ...]] = {
    "length": ("length", "long", "longer", "shorter", "overall length"),
    "width": ("width", "wide", "wider", "narrower"),
    "tab_length": ("tab length", "grip length", "gripped length"),
    "narrow_width": ("narrow width", "neck width", "narrow section's width"),
    "narrow_length": ("narrow length", "neck length", "narrow section's length"),
    "radius": ("fillet radius", "radius"),
    "outer_radius": ("outer radius",),
    "tab_thickness": ("tab thickness",),
    "tab_bevel": ("tab bevel", "bevel angle", "bevel"),
    "hole_diameter": ("hole diameter", "hole size", "hole"),
}
FEATURE_TITLES = {"tabs": "Tabs", "hole": "Hole", "dog_bone": "Dog-bone outline"}
TAB_PART_NAMES = ("Bottom tab, top face", "Bottom tab, bottom face", "Top tab, top face", "Top tab, bottom face")  # as the STEP file names them (ADR-0146)


def template_of(content: dict[str, Any]) -> str:
    return "plate" if form_of(content).get("test") == setup_tools.plate_test() else "coupon"


def offered(test: str) -> bool:
    """Whether the coupon's test is on the list the workspace offers (`anisotropy_fea.enabled`, carried in the form's definition)."""
    return test in (form_definition().get("enabled") or {}).get("tests", ())


TENSION_TEST = "unnotched tension"
NO_STANDARD = "none"  # the form's word for no standard (`standards.none` in its definition)


def takes_a_hole(form: dict[str, str], every: bool) -> bool:
    """Whether this is a customer's tension coupon that a centre hole makes the open-hole coupon, or that coupon, its hole taken off making
    it the tension coupon again (ADR-0089 amendment 9: open-hole tension is its own test, chosen on the tree or by a hole added in CAD).
    A founder's view, with every test offered, keeps the hole the open-hole test's own (it picks the test on the Test row)."""
    return (not every and offered(setup_tools.OPEN_HOLE_TEST)
            and _text(form.get("test")).strip() in ("", TENSION_TEST, setup_tools.OPEN_HOLE_TEST))


def size_keys(form: dict[str, str], every: bool) -> list[str]:
    """The size rows of this model: a plate's four, or the rows the coupon's test shows (with every test offered) or the tension screen's,
    an offered open-hole coupon's hole among them."""
    plate = form.get("test") == setup_tools.plate_test()
    open_hole = _text(form.get("test")) == setup_tools.OPEN_HOLE_TEST and offered(setup_tools.OPEN_HOLE_TEST)
    keys = SIZE_KEYS if plate or every else OPEN_HOLE_SIZE_KEYS if open_hole else TENSION_SIZE_KEYS
    return [k for k in keys if _visible(k, form) and _field(k) is not None]


def _filled(form: dict[str, str], key: str) -> bool:
    return _text(form.get(key)).strip() != ""


def _rule(f: dict[str, Any]) -> str | None:
    if f.get("above") is not None:
        return f"above {f['above']:g}"
    if f.get("at_least") is not None:
        return f"at least {f['at_least']:g}"
    return None


def _unit(key: str, form: dict[str, str]) -> str:
    f = _field(key) or {}
    return unit_labels(form)[f["unit"]] if f.get("unit") else "deg"


def chosen_sizes(checklist: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    """The sizes the fea package chose where a row was left blank, with its reason (the checklist's `built`, ADR-0090)."""
    built = (checklist or {}).get("built") or []
    return {b["row"]: {"value": b.get("value"), "reason": b.get("reason")} for b in built
            if isinstance(b, dict) and b.get("row") in SIZE_KEYS and isinstance(b.get("value"), (int, float)) and not isinstance(b.get("value"), bool)}


def _feature_state(feature: str, form: dict[str, str], every: bool) -> dict[str, Any] | None:
    """A feature this model's template may have: whether it has it, the rows it adds, the rows it needs to be turned on, and why it is
    fixed when it is. None where the template has no such feature."""
    test = _text(form.get("test"))
    plate = test == setup_tools.plate_test()
    if feature == "tabs":
        if plate:
            on = _decimal(form.get("tab_length")) is not None and _decimal(form.get("tab_length")) > 0
            return {"on": on, "sizes": ["tab_length"], "needs": ["tab_length"], "fixed": None}
        if not every or not _visible("tab_thickness", form):
            return None
        return {"on": _filled(form, "tab_thickness"), "sizes": ["tab_thickness", "tab_bevel"], "needs": ["tab_thickness", "tab_bevel"], "fixed": None}
    if feature == "hole":
        if plate:
            return {"on": _filled(form, "hole_diameter"), "sizes": ["hole_diameter"], "needs": ["hole_diameter"], "fixed": None}
        if takes_a_hole(form, every):  # turned on, the coupon is the open-hole coupon; off, the tension coupon (ADR-0089 amendment 9)
            return {"on": _text(test).strip() == setup_tools.OPEN_HOLE_TEST, "sizes": ["hole_diameter"], "needs": ["hole_diameter"], "fixed": None}
        if every and _visible("hole_diameter", form):
            return {"on": True, "sizes": ["hole_diameter"], "needs": ["hole_diameter"],
                    "fixed": "an open-hole tension coupon always has its hole: choose another test for a coupon without one"}
        return None
    if feature == "dog_bone":
        if not every or not _visible("narrow_width", form):
            return None
        return {"on": any(_filled(form, k) for k in DOGBONE_ROWS), "sizes": list(DOGBONE_ROWS), "needs": ["narrow_width", "narrow_length", "radius"],
                "fixed": None}
    return None


def _standard_sizes(form: dict[str, str], keys: list[str], checklist: dict[str, Any] | None) -> dict[str, Any] | None:
    """The sizes the test standard gives its own coupons, class by class, in this model's units: the standard named, or the one the fea
    package chose. None with no standard."""
    designation = _text(form.get("standard")).strip() or next(
        (str(b.get("value")) for b in (checklist or {}).get("built") or [] if isinstance(b, dict) and b.get("row") == "standard"), "")
    profile = next((p for p in form_definition()["standards"]["profiles"] if p["designation"] == designation), None)
    if profile is None:
        return None
    units = units_of(form)
    classes = []
    for c in profile.get("classes") or []:
        sizes = {k: v for k, v in ((c.get("values") or {}).get(units) or {}).items() if k in keys}
        if sizes:
            classes.append({"class": c.get("label"), "clause": c.get("clause"), "note": c.get("note"), "sizes": sizes})
    return {"standard": designation, "classes": classes} if classes else None


def shape_map(content: dict[str, Any], every: bool = False, checklist: dict[str, Any] | None = None) -> dict[str, Any]:
    """The shape of a coupon or a plate as CAD reads it, in its own units. `checklist` is the setup check of the same setup, when one ran:
    it gives the sizes the package chose for rows left blank. Values are the rows as written or the package's; nothing is computed."""
    form = form_of(content)
    labels = unit_labels(form)
    template = template_of(content)
    keys = size_keys(form, every)
    chosen = chosen_sizes(checklist)
    features = {fid: state for fid in FEATURE_IDS if (state := _feature_state(fid, form, every)) is not None}
    feature_of = {key: fid for fid, state in features.items() for key in state["sizes"]}
    sizes = []
    for key in keys:
        f = _field(key) or {}
        written = _text(form.get(key)).strip()
        sizes.append({"key": key, "label": _label(key, form), "names": list(NAMES.get(key, ())),
                      "value": written or None, "chosen": None if written else chosen.get(key), "unit": _unit(key, form), "rule": _rule(f),
                      "feature": feature_of.get(key)})
    isotropic = form.get("material_kind") == "isotropic"
    zones = ["Coupon" if isotropic else "Laminate"]
    if template == "coupon" and features.get("tabs", {}).get("on"):
        zones += list(TAB_PART_NAMES)
    notes = ["The thickness is not a size here: it comes from the plies, or the material, set in FEA."]
    if "hole" in features:
        notes.append("The hole stays at the centre of the part: it moves with the length and the width.")
    if template == "coupon" and _text(form.get("test")).strip() in setup_tools.BENDING_TESTS:   # a strip on two supports has no grips (ADR-0089 amendment 10)
        noses = "two loading noses push" if _text(form.get("test")).strip() == "four-point bending" else "the loading nose pushes"
        notes.append(f"The strip rests on two supports a span apart and {noses} it down between them; the span is set in FEA, under Boundary "
                     "conditions.")
    elif template == "coupon":
        notes.append("A grip holds one tab length at each end of the coupon; the gauge section is what is left between them.")
    reading: dict[str, Any] = {
        "template": template, "test": _text(form.get("test")).strip() or None, "units": {"system": units_of(form), "length": labels["length"]},
        "sizes": sizes,
        "features": [{"id": fid, "title": FEATURE_TITLES[fid], **state} for fid, state in features.items()],
        "zones": zones, "standard_sizes": _standard_sizes(form, keys, checklist), "notes": notes,
        "digest": setup_tools.content_digest(content),
    }
    if template == "plate":
        reading["regions"] = [o["name"] for o in setup_tools.region_options(form, setup_tools.lists_of(content))]
    return reading


# ----------------------------------------------------------------------------------------------------- changing the shape

@dataclass
class ShapeChanged:
    """What typed shape changes make of a setup: the content after, one line per change, the row changes they were compiled into (what a
    kept project applies), and the changes refused with the reason. A refused change leaves the setup as it was: every change, or none."""

    content: dict[str, Any]
    done: list[str] = field(default_factory=list)
    rows: list[dict[str, Any]] = field(default_factory=list)
    refused: list[dict[str, Any]] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.refused


def _number_text(value: Decimal) -> str:
    return setup_tools._written(value)


def _row_unit(key: str, unit: Any) -> str | None:
    """The unit a row change carries: none for an angle written in degrees, which is the bevel row's own and a pure number to the form."""
    written = _text(unit).strip()
    if (_field(key) or {}).get("unit") is None and written.lower() in DEGREE_WORDS:
        return None
    return written or None


def _in_row_units(key: str, number: Decimal, unit: Any, form: dict[str, str]) -> Decimal | str:
    """An amount converted to the row's own unit, as `change_setup` converts a value."""
    written = _row_unit(key, unit)
    f = _field(key) or {}
    if written is None:
        return number
    if not f.get("unit"):
        return f"{_label(key, form)} is an angle in degrees, not {written}"
    return setup_tools._converted(number, written, unit_labels(form)[f["unit"]])


def _given(key: str, number: Decimal, unit: Any, form: dict[str, str]) -> str | None:
    """What a size given in the other system's unit was given as ("56 mm as given"), for its line (ADR-0061 amendment 2); else None."""
    f = _field(key) or {}
    written = _row_unit(key, unit)
    if written is None or not f.get("unit"):
        return None
    return setup_tools._given(number, written, unit_labels(form)[f["unit"]]).strip(" ()") or None


def _label(key: str, form: dict[str, str]) -> str:
    """A row's label in the model's own unit system, as the page and the setup check name it."""
    f = _field(key) or {}
    return (f.get("labels") or {}).get(units_of(form), f.get("label", key))


def _keeps_rule(key: str, number: Decimal, form: dict[str, str]) -> str | None:
    """The form's own rule for a size row (above 0, or at least 0), checked before the row is set, in the form's words."""
    f = _field(key) or {}
    label = _label(key, form)
    if f.get("above") is not None and number <= Decimal(str(f["above"])):
        return f"{label} must be above {f['above']:g}; it would be {_number_text(number)}"
    if f.get("at_least") is not None and number < Decimal(str(f["at_least"])):
        return f"{label} must be at least {f['at_least']:g}; it would be {_number_text(number)}"
    return None


def _base(key: str, form: dict[str, str], chosen: dict[str, dict[str, Any]]) -> tuple[Decimal, str] | str:
    """The value a relative change starts from: the row as written, else the size the package chose for it."""
    written = _decimal(form.get(key))
    if written is not None:
        return written, _number_text(written)
    picked = chosen.get(key)
    if picked is not None and _text(form.get(key)).strip() == "":
        number = _decimal(repr(float(picked["value"])))
        if number is not None:
            return number, f"the chosen {_number_text(number)}"
    return f"{_label(key, form)} is not set yet: set it to a number first"


def change_shape(content: dict[str, Any], changes: list[dict[str, Any]], every: bool = False,
                 checklist: dict[str, Any] | None = None) -> ShapeChanged:
    """The setup after the shape changes, made in order on a copy. Each change is a dict with `action`, one of `SHAPE_ACTIONS`:

    - set: `size`, `value` (and `unit`): a size row set to a value.
    - scale: `size`, `factor`: the size times a positive factor other than 1 ("20% longer" is 1.2).
    - add: `size`, `value` (and `unit`): a signed amount added to the size ("2 mm shorter" is -2 mm).
    - feature: `feature` (tabs, hole or dog_bone), `on` (true or false), and to turn one on `sizes`, each of its needed rows with a value,
      its lengths in `unit` (or the model's own) and an angle in degrees. Turned off, its rows are left blank (a hole takes its mesh rows
      with it); a coupon's tabs with a material written are not, for that name is the engineer's to clear.

    `checklist` is a setup check of the setup as given, when one ran: a relative change of a row left blank starts from the size the fea
    package chose for it. The model's own units unless a unit is given; another system's is converted by the engine's constants and the
    line says what was given (ADR-0061 amendment 2).
    """
    out = ShapeChanged(content=content)
    if not isinstance(changes, list) or not changes:
        out.refused.append({"change": 0, "reason": "no change was given"})
        return out
    if len(changes) > MAX_SHAPE_CHANGES:
        out.refused.append({"change": 0, "reason": f"at most {MAX_SHAPE_CHANGES} changes at a time; {len(changes)} were given"})
        return out
    form = dict(form_of(content))  # the rows as the changes leave them, change by change
    keys = size_keys(form, every)
    chosen = chosen_sizes(checklist)
    rows: list[dict[str, Any]] = []
    notes: list[str | None] = []  # per row change, what its line adds: the arithmetic of a relative change
    origin: list[int] = []  # per row change, the shape change it was compiled from
    # a hole added to a customer's tension coupon or taken off an open-hole one switches the test (ADR-0089 amendment 9): the shape change
    # that does it, and the test it leaves. The test is no row a change sets (`setup_tools.FIXED_ROWS`), so it is switched here, once.
    switched: tuple[int, str] | None = None

    def put(key: str, text: str, index: int, note: str | None = None) -> None:
        rows.append({"action": "row", "key": key, "value": text})
        notes.append(note)
        origin.append(index)
        form[key] = text

    for index, change in enumerate(changes, start=1):
        def refuse(reason: str, index: int = index) -> None:
            out.refused.append({"change": index, "reason": reason})

        if not isinstance(change, dict) or change.get("action") not in SHAPE_ACTIONS:
            refuse(f"the action must be one of {', '.join(SHAPE_ACTIONS)}")
            continue
        action = change["action"]
        if action == "feature":
            fid = change.get("feature")
            state = _feature_state(fid, form, every) if fid in FEATURE_IDS else None
            if state is None:
                offered = [f for f in FEATURE_IDS if _feature_state(f, form, every) is not None]
                refuse(f"{_text(fid) or 'no feature'} is not a feature of this {template_of({'form': form})}"
                       + (f"; it has {', '.join(offered)}" if offered else "; it has none to turn on or off"))
                continue
            on = change.get("on")
            if not isinstance(on, bool):
                refuse("a feature is turned on (true) or off (false)")
                continue
            title = FEATURE_TITLES[fid].lower()
            if state["fixed"]:
                refuse(state["fixed"])
                continue
            if on == state["on"]:
                refuse(f"the {title} {'are' if fid == 'tabs' else 'is'} already {'there' if on else 'off'}"
                       + (": change its sizes instead" if on else ""))
                continue
            if not on:
                if fid == "tabs" and _filled(form, "tab_material"):  # a name the engineer writes, which no change writes (ADR-0143)
                    refuse("the tabs' material is written on the page: clear Tab material there first, then turn the tabs off")
                    continue
                # a plate's hole takes its mesh rows with it; a coupon's hole the tension coupon keeps them, unseen (ADR-0089 amendment 9)
                mesh_rows = fid == "hole" and not takes_a_hole(form, every)
                cleared = [*state["sizes"], *((k for k in HOLE_KEYS if k != "hole_diameter") if mesh_rows else ())]
                for key in cleared:
                    if _filled(form, key) and _visible(key, form):
                        put(key, "", index)
                if fid == "hole" and takes_a_hole(form, every):  # without its hole the coupon is the tension coupon again
                    switched = (index, TENSION_TEST)
                    form["test"] = TENSION_TEST
                continue
            given = change.get("sizes")
            if not isinstance(given, dict):
                refuse(f"turning on the {title} needs {', '.join(state['needs'])}, each with a value; none is chosen for you")
                continue
            unknown = [k for k in given if k not in state["sizes"]]
            missing = [k for k in state["needs"] if _decimal(given.get(k)) is None]
            if unknown or missing:
                refuse("; ".join([*(f"{k} is not a size of the {title}" for k in unknown),
                                  *([f"turning on the {title} needs {', '.join(missing)}, each with a number; none is chosen for you"] if missing else [])]))
                continue
            if fid == "hole" and takes_a_hole(form, every):  # a hole makes the tension coupon the open-hole coupon, under no standard
                switched = (index, setup_tools.OPEN_HOLE_TEST)
                form["test"] = setup_tools.OPEN_HOLE_TEST
                for key in TENSION_SIZE_KEYS:  # under no standard nothing chooses its size: the size it is drawn with is written
                    if not _filled(form, key) and isinstance(start := _base(key, form, chosen), tuple):
                        put(key, _number_text(start[0]), index)
            for key in state["sizes"]:
                if key not in given:
                    continue
                number = _decimal(given[key])
                if number is None:
                    refuse(f"{key}: {_text(given[key])!r} is not a number")
                    break
                # the change's unit is its lengths': an angle among the sizes (a tab's bevel) is in degrees
                converted = _in_row_units(key, number, change.get("unit") if (_field(key) or {}).get("unit") else None, form)
                if isinstance(converted, str) or (problem := _keeps_rule(key, converted, form)) is not None:
                    refuse(converted if isinstance(converted, str) else problem)
                    break
                put(key, _number_text(converted), index)
            else:
                if not _feature_state(fid, form, every)["on"]:  # a plate's tab length of 0 is no tabs
                    refuse(f"those sizes leave the {title} off")
            continue

        key = change.get("size")
        if key not in keys:
            refuse(f"{_text(key) or 'no size'} is not a size of this {template_of({'form': form})}; its sizes are {', '.join(keys)}")
            continue
        if action == "set":
            number = _decimal(change.get("value"))
            if number is None:
                refuse(f"{_text(change.get('value')) or 'no value'} is not a number")
                continue
            converted = _in_row_units(key, number, change.get("unit"), form)
            if isinstance(converted, str):
                refuse(converted)
                continue
            if (problem := _keeps_rule(key, converted, form)) is not None:
                refuse(problem)
                continue
            put(key, _number_text(converted), index, _given(key, number, change.get("unit"), form))
            continue
        base = _base(key, form, chosen)
        if isinstance(base, str):
            refuse(base)
            continue
        start, start_words = base
        if action == "scale":
            factor = _decimal(change.get("factor"))
            if factor is None or factor <= 0 or factor == 1:
                refuse("a scale is a factor above 0 other than 1: 1.2 is 20% larger, 0.5 half")
                continue
            new = start * factor
            note = f"{start_words} × {_number_text(factor)}"
        else:  # add
            amount = _decimal(change.get("value"))
            if amount is None or amount == 0:
                refuse(f"{_text(change.get('value')) or 'no amount'} is not an amount to add: a number other than 0, negative to take away")
                continue
            converted = _in_row_units(key, amount, change.get("unit"), form)
            if isinstance(converted, str):
                refuse(converted)
                continue
            new = start + converted
            note = f"{start_words} {'+' if converted > 0 else '−'} {_number_text(abs(converted))}"
        new = Decimal(f"{new:.12g}")  # twelve significant figures, as every value the page writes
        if (problem := _keeps_rule(key, new, form)) is not None:
            refuse(problem)
            continue
        put(key, _number_text(new), index, note)

    if out.refused:
        return out
    if not rows:
        out.refused.append({"change": 0, "reason": "these changes leave the shape as it is"})
        return out
    base, switch_rows, switch_done = content, [], []
    if switched is not None:
        index, test = switched
        old = form_of(content)
        changes = {"test": test, **({"standard": NO_STANDARD} if test == setup_tools.OPEN_HOLE_TEST and _text(old.get("standard")).strip() != NO_STANDARD
                                    else {})}
        switch_rows = [{"action": "row", "key": key, "value": value} for key, value in changes.items()]
        blank = {"test": TENSION_TEST, "standard": "the software's choice"}  # a blank test is the tension coupon, its standard chosen for it
        switch_done = [f"{_label(key, old)}: {_text(old.get(key)).strip() or blank[key]} → {value}" for key, value in changes.items()]
        if test == setup_tools.OPEN_HOLE_TEST:  # the hole's rows are an open-hole coupon's: switched first, so they can be set
            base = {**content, "form": {**old, **changes}}
    made = setup_tools.change_setup(base, rows)
    if not made.ok:  # a row the setup's own tool refuses, named by the shape change it was compiled from
        out.refused.extend({"change": origin[r["change"] - 1] if r["change"] >= 1 else 0, "reason": r["reason"]} for r in made.refused)
        return out
    out.content = made.content
    if switched is not None and switched[1] == TENSION_TEST:  # the hole's rows cleared while it was the open-hole coupon, then the test
        out.content = {**made.content, "form": {**form_of(made.content), "test": TENSION_TEST}}
    out.rows = [*switch_rows, *rows]
    out.done = [*switch_done, *(line + (f" ({note})" if note else "") for line, note in zip(made.done, notes))]
    return out


# ----------------------------------------------------------------------------------------------------- what the check says

NOT_THE_PARTS = ("solver", "document")  # check items about this machine, not the model: CalculiX found, the report writable


def judged(checklist: dict[str, Any] | None, content: dict[str, Any], every: bool = False) -> dict[str, Any]:
    """What the setup check says about the shape. `problems`: its items that fail, miss or warn on a size row (by the row's label, as the
    check names rows). `waiting_on`: its items that stop the whole part being built for a reason outside the shape (no material or
    plies yet, a plate with no supports), each with its message. The state:

    - `fail`: a size row fails or is missing: this part cannot be drawn, and a kept project never takes it.
    - `incomplete`: nothing wrong was found with the sizes, but the check stopped before it built the whole part, for `waiting_on`; the
      shape is judged in full once FEA states them. A shape made in CAD before its plies is this.
    - `warn`: the part was built from these sizes, with a warning on one of them.
    - `pass`: the part was built from these sizes (the check's Geometry item passes).
    - `unchecked`: no check ran, which applies nothing.
    """
    if checklist is None:
        return {"state": "unchecked", "problems": [], "waiting_on": []}
    form = form_of(content)
    labels = {_label(k, form) for k in size_keys(form, every)} | {(_field(k) or {}).get("label", k) for k in size_keys(form, every)}
    problems, waiting_on = [], []
    for item in checklist.get("items") or []:
        state = item.get("state")
        if state not in ("fail", "missing", "warn"):
            continue
        named = [row for row in item.get("rows") or [] if row in labels]
        if named:
            problems.append({"item": item.get("label") or item.get("id"), "state": state, "rows": named, "message": item.get("message") or ""})
        elif state != "warn" and item.get("id") not in NOT_THE_PARTS:
            waiting_on.append({"item": item.get("label") or item.get("id"), "message": item.get("message") or ""})
    states = {p["state"] for p in problems}
    geometry = next((item.get("state") for item in checklist.get("items") or [] if item.get("id") == "geometry"), None)
    if states & {"fail", "missing"}:
        state = "fail"
    elif geometry not in ("pass", "warn"):
        state = "incomplete"
    else:
        state = "warn" if "warn" in states or geometry == "warn" else "pass"
    return {"state": state, "problems": problems, "waiting_on": waiting_on}
