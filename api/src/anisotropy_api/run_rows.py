"""What a coupon's setup holds that its run does not take (ADR-0144 amendment 43).

A setup keeps every row of the form, and a run is sent only some of them: the coupon workspace sends its own few rows and leaves the rest
to the software, and a library material goes without the constants of an own one. A row outside those is shown on the page and never used,
so a changed strength of 1,800 MPa stood on the card while the run took the library's. `not_used` compares the two, row by row, and is the
one place that does: the planner, an approval and the setup-changes routes refuse a change it names (`refusals`), each with the reason in
the same words (`why_not`), and anything that shows what a run uses reads it.

    values = planner.run_values(content, every)
    not_used(setup_tools.form_of(content), values, ["own_F1t"])   # [NotUsed(key="own_F1t", label="Own material: F1t (MPa)", held="1800", sent=None)]

`another_case` names a whole setup the workspace does not run yet, which its run would take for a plain pulled strip: a plan's run of it
stops and asks which test to run.

Pure: it reads the form and the values, and starts, changes and converts nothing.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from . import setup_tools

# Rows that say who, when or where from, or name a thing in a model's file: no answer rests on them, so a run without them loses nothing
SAYS_ONLY = frozenset({"filled_by", "date", "notes", "size_from", "team_model", "test_data", "material_code", "layup_code", "tab_material", "own_name", "own_source"})
# What a run takes where its values leave the row unsaid, beside the defaults that depend on the units (`_unsaid`)
UNSAID = {"test": setup_tools.DOGBONE_TEST, "material_kind": "plies", "criteria": "all"}
UNSAID_DEFAULTS = ("element_size", "overhang")  # left out while they are the blank form's own


@dataclass(frozen=True)
class NotUsed:
    """A row the setup holds and the run does not take as held: what the setup says, and what the values send (None when nothing)."""

    key: str
    label: str
    held: str
    sent: Any = None


def _unsaid(key: str, form: dict[str, str]) -> str | None:
    """The value a run takes for a row its values leave out, where that is known: anything else left out is the software's own to choose."""
    if key == "units":
        return str(setup_tools.form_definition()["units"])
    if key in UNSAID_DEFAULTS:
        f = setup_tools._field(key) or {}
        default = (f.get("defaults") or {}).get(setup_tools.units_of(form), f.get("default"))
        return None if default is None else str(default)
    if key == "standard" and form.get("test") in setup_tools.BENDING_TESTS:
        return "none"  # a bending coupon is run under no standard, so its values name none
    return UNSAID.get(key)


def same(held: str, taken: Any) -> bool:
    """Whether a row's text and a value are one: as numbers where both are, else as words."""
    if taken is None:
        return False
    if held == str(taken).strip():
        return True
    try:
        return Decimal(held) == Decimal(str(taken).strip())
    except InvalidOperation:
        return False


def not_used(form: dict[str, str], values: dict[str, Any], keys: Iterable[str] | None = None) -> list[NotUsed]:
    """The rows of `keys` (every row the form holds when None) that the setup holds and a run of `values` does not take as held, in the
    order given. A blank row holds nothing, and a row of `SAYS_ONLY` or a name in a model's file decides no answer: neither is listed."""
    out = []
    for key in dict.fromkeys(form if keys is None else keys):
        held = str(form.get(key) or "").strip()
        f = setup_tools._field(key)
        if not held or f is None or key in SAYS_ONLY or key.startswith("name_"):
            continue
        sent = values.get(key)
        if same(held, sent if key in values else _unsaid(key, form)):
            continue
        label = (f.get("labels") or {}).get(setup_tools.units_of(form), f["label"])
        out.append(NotUsed(key, label, held, sent))
    return out


def why_not(row: NotUsed, form: dict[str, str]) -> str:
    """Why a run does not take a row a change sets, in the words every door says it with: an own constant beside a library material, whose
    own values the run takes, or a row this coupon's run leaves to the software."""
    material = setup_tools.library().get(str(form.get("library") or "").strip())
    if material and row.key.startswith("own_"):
        return (f"the coupon's material is {material} from the library, and a run takes the library's own values for it, so {row.label} would not be in it: "
                "it is used only with a whole ply of the engineer's own, its E1, E2, G12 and nu12, in place of the library material")
    return f"a run of this coupon does not take {row.label}, so the change would be shown and never used"


def another_case(form: dict[str, str]) -> str | None:
    """What a coupon's setup is that a run of it would not be, where the workspace does not offer it yet: its test, one isotropic material or
    a dog-bone, as the page's `hiddenItem` names them. A project kept from before such a test was hidden still holds it, and a run would
    pull a straight strip of plies in its place. None for a coupon the workspace runs."""
    offered = setup_tools.form_definition().get("enabled") or {}
    test = str(form.get("test") or "").strip()
    if test and test not in offered.get("tests", ()):
        return f"{'an' if test[0] in 'aeiou' else 'a'} {test} coupon"
    if str(form.get("material_kind") or "").strip() not in ("", *offered.get("material_kinds", ())):
        return "a coupon of one isotropic material"
    if not offered.get("dogbone") and any(str(form.get(key) or "").strip() for key in setup_tools.DOGBONE_KEYS):
        return "a dog-bone coupon"
    return None


def refusals(form: dict[str, str], values: dict[str, Any], changes: list[Any]) -> list[dict[str, Any]]:
    """The changes, by their place in the list from 1, whose rows a run of the setup they made (`form`, sent as `values`) would not take as
    set: a row by its key, a layup by its plies and Symmetric. As `change_setup` lists the changes it refuses; empty when a run takes all."""
    place: dict[str, int] = {}
    for index, change in enumerate(changes, start=1):
        if change.get("action") == "row":
            place[str(change.get("key"))] = index
        elif change.get("action") == "layup":
            place.update(dict.fromkeys((*setup_tools._ply_keys(), "symmetric"), index))
    found = not_used(form, values, place)
    return [{"change": place[n.key], "reason": why_not(n, form)} for n in sorted(found, key=lambda n: place[n.key])]
