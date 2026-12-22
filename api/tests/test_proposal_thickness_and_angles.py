"""A laminate's total thickness and ply angles counted from another axis (ADR-0088 amendment 9): the source guard splits a total
thickness over the plies the layup builds, reads a bare value as the answer to the chat's own question, turns angles counted from x into
the page's count from y (ADR-0065) and asks where the message sets its own axes and names none. Made-up problems; nothing calls a model."""

import itertools
import random

import numpy as np
import pytest

from anisotropy_api.assistant import PROPOSE_SYSTEM
from anisotropy_api.proposals import angle_reference, source_guard, thickness_is_total, turned_from_x
from anisotropy_api.schemas import ProposalRequest

ROWS = [
    {"key": "layup", "label": "Layup", "kind": "notation"},
    {"key": "ply_thickness", "label": "Ply thickness (mm)", "kind": "numbers", "unit": "mm", "positive": True},
    *({"key": f"ply_{i}", "label": f"Ply {i} angle", "kind": "angle"} for i in range(1, 9)),
    {"key": "width", "label": "Width (mm)", "kind": "number", "unit": "mm"},
]
INCH_ROWS = [{**row, "label": "Ply thickness (in)", "unit": "in"} if row["key"] == "ply_thickness" else row for row in ROWS]


def proposal(key, value, unit, quote):
    return {"key": key, "value": value, "unit": unit, "quote": quote}


def kept(message, proposals, form=None, asked=None, rows=ROWS, question=None):
    return source_guard({"proposals": list(proposals), "conditions": [], "question": question, "unread": []}, message, rows, [],
                        form or {}, asked)


def rows_of(out):
    return {p["key"]: (p["value"], p.get("over_plies"), p.get("from_axis")) for p in out.proposals}


# --------------------------------------------------------------------------------------------------------- a total thickness

@pytest.mark.parametrize("quote", ["total thickness 2 mm", "a laminate thickness of 2 mm", "h = 2 mm", "a 2 mm thick laminate",
                                   "the panel is 2 mm thick", "the overall thickness is 2 mm"])
def test_a_total_thickness_the_words_call_so_is_split_over_the_plies_the_layup_beside_it_builds(quote):
    message = f"A [0/90]2s laminate, {quote}."
    out = kept(message, [proposal("layup", "[0/90]2s", None, "[0/90]2s"), proposal("ply_thickness", "2", "mm", quote)])
    assert out.dropped == [] and rows_of(out)["ply_thickness"] == ("0.25", 8, None)
    p = next(p for p in out.proposals if p["key"] == "ply_thickness")
    assert (p["written_value"], p["written_unit"]) == ("2", "mm")  # the total as written, beside the ply's


@pytest.mark.parametrize("quote", ["plies 0.125 mm thick", "a ply thickness of 0.125 mm", "0.125 mm per ply", "0.125 mm thick"])
def test_one_plys_thickness_stays_as_written(quote):
    out = kept(f"A [0/90]2s laminate, {quote}.", [proposal("ply_thickness", "0.125", "mm", quote)])
    assert rows_of(out) == {"ply_thickness": ("0.125", None, None)}


def test_a_total_takes_the_coupons_own_layup_or_the_count_the_message_states_and_converts_its_unit():
    on_form = kept("The laminate is 3 mm thick in all.", [proposal("ply_thickness", "3", "mm", "The laminate is 3 mm thick")],
                   form={"layup": "[0/45/-45/90]s"})
    assert rows_of(on_form)["ply_thickness"] == ("0.375", 8, None)
    counted = kept("Six plies of equal thickness, total thickness 1.5 mm.", [proposal("ply_thickness", "1.5", "mm", "total thickness 1.5 mm")])
    assert rows_of(counted)["ply_thickness"] == ("0.25", 6, None)
    thirds = kept("A [0/90/0] strip, total thickness 1 mm.", [proposal("layup", "[0/90/0]", None, "[0/90/0]"),
                                                             proposal("ply_thickness", "1", "mm", "total thickness 1 mm")])
    assert rows_of(thirds)["ply_thickness"] == ("0.333333333", 3, None)
    inches = kept("A [0/90]s laminate, total thickness 0.08 in.", [proposal("layup", "[0/90]s", None, "[0/90]s"),
                                                                 proposal("ply_thickness", "0.08", "in", "total thickness 0.08 in")], rows=INCH_ROWS)
    assert rows_of(inches)["ply_thickness"] == ("0.02", 4, None)


def test_a_total_with_no_count_of_plies_or_a_count_the_layup_does_not_build_is_dropped_with_the_reason():
    alone = kept("total thickness 2 mm", [proposal("ply_thickness", "2", "mm", "total thickness 2 mm")])
    assert alone.proposals == [] and alone.dropped == [{"key": "ply_thickness", "reason": "2 mm is the laminate's total thickness: each ply's is "
                                                        "that over the count of plies, and no layup is given; give the layup, or one ply's thickness"}]
    other = kept("Five plies, total thickness 2 mm.", [proposal("ply_thickness", "2", "mm", "total thickness 2 mm")], form={"layup": "[0/90]s"})
    assert other.proposals == [] and other.dropped == [{"key": "ply_thickness", "reason": "2 mm is the laminate's total thickness, the layup "
                                                        "builds 4 plies and the message says 5"}]


def test_a_bare_value_answering_the_chats_question_for_the_total_is_the_total():
    asked = "Which total thickness h should this run use: 6 or 12 mm (each ply a sixth of that)?"
    out = kept("6 mm", [proposal("ply_thickness", "6", "mm", "6 mm")], form={"layup": "[0/60/-60]s"}, asked=asked)
    assert rows_of(out)["ply_thickness"] == ("1", 6, None)
    assert thickness_is_total("6 mm", asked)
    assert not thickness_is_total("6 mm", "What is the ply thickness, or the total thickness?")  # the ply's is asked for first
    assert not thickness_is_total("6 mm", None) and not thickness_is_total("plies 0.2 mm thick", asked)


def test_a_question_for_one_of_several_total_thicknesses_in_the_plural_asks_for_the_total():
    """The chat's own question names the totals in the plural ("five total thicknesses"): the bare answer is the laminate's total, split
    over the plies the coupon's layup builds, never each ply's thickness."""
    asked = "Five total thicknesses are given (25, 10, 5, 2 and 1 mm); which one should this model use?"
    out = kept("25 mm", [proposal("ply_thickness", "25", "mm", "25 mm")], form={"layup": "[90/0/0/90]"}, asked=asked)
    assert rows_of(out)["ply_thickness"] == ("6.25", 4, None)
    assert thickness_is_total("25 mm", "Which of the plate thicknesses h, 25 or 10 mm, comes first?")
    assert not thickness_is_total("0.125 mm", "Which of the ply thicknesses, 0.125 or 0.25 mm, should it use?")


def test_the_request_carries_the_chats_question_and_the_model_is_told_what_it_is():
    request = ProposalRequest(product="coupon", message="6 mm", rows=[ROWS[1]], asked="Which total thickness should this run use?")
    assert request.asked == "Which total thickness should this run use?"
    assert ProposalRequest(product="coupon", message="6 mm", rows=[ROWS[1]]).asked is None
    assert "When asked is given, it is the question the workspace asked last" in PROPOSE_SYSTEM


# --------------------------------------------------------------------------------------------------------- ply angles from x

@pytest.mark.parametrize("message, axis", [
    ("[0/90]s with 0 along x", "x"), ("angles are measured from the x axis", "x"), ("ply angles relative to the x-axis", "x"),
    ("0° along the width", "x"), ("0 deg along y", "y"), ("0° along the length", "y"), ("orientations from y", "y"),
    ("0 along the load", "y"), ("0 along x, and the angles from y", "both"), ("[0/90]s", None), ("the edge x = 0 is held", None),
    ("x runs along the length, with 0 along x", "y"), ("fibres along x, then along y", None),
])
def test_the_axis_a_message_counts_its_angles_from(message, axis):
    assert angle_reference(message) == axis


# the way a plate's load runs, and a coupon's, which is always its length (ADR-0088 amendment 22); the page's table is the same
# (tests/angle-axis.test.ts)
@pytest.mark.parametrize("message, plate, axis", [
    ("[0/90]s, 0 along the load; pull the right edge with 2 kN", True, "x"),
    ("[0/90]s, 0 along the load; pull the top edge with 2.5 kN and clamp the left edge", True, "y"),
    ("[0/90]s, 0° along the load; the right edge is held and the top edge is pulled", True, "y"),
    ("[0/90]s, 0° in the loading direction, stretched widthwise", True, "x"),
    ("[0/90]s with the 0° plies along the pull; a load of 3 kN acts on the edge x = 300 mm", True, "x"),
    ("[0/90]s, 0 along the load, pressed with 2 kPa", True, "y"),
    ("0 along the load; pull the right edge with 2 kN and the top edge with 1 kN", True, "both"),
    ("x runs along the load, 0 along x; pull the right edge with 2 kN", True, "x"),
    ("x runs along the load, 0 along x; pull the top edge with 2 kN", True, "y"),
    ("x runs along the length, 0 along the load, pulled along y", True, "x"),
    ("pull the top edge with 2 kN with 0 degrees along x", True, "x"),
    ("[0/90]s, 0 along the load, pull the right end with 2 kN", False, "y"),
    ("[0/90]s, 0 along x, pulled along x with 2 kN", False, "y"),
    ("[0/90]s, 0 along x, pulled with 2 kN", False, "x"),
])
def test_zero_along_the_load_is_the_way_the_load_runs(message, plate, axis):
    assert angle_reference(message, plate) == axis


@pytest.mark.parametrize("stated, page", [(0, 90), (90, 0), (45, -45), (-45, 45), (30, -60), (-30, 60), (60, -30), (15, -75)])
def test_an_angle_from_x_is_the_page_angle_whose_fibre_lies_there(stated, page):
    from decimal import Decimal

    assert turned_from_x(Decimal(stated)) == Decimal(page)


def test_a_layup_and_ply_angles_counted_from_x_are_turned_and_marked_so_the_card_says_it():
    message = "A [0/45/90]2 plate, 150 mm wide, with its ply angles measured from the x axis; ply 2 at 30 degrees."
    out = kept(message, [proposal("layup", "[0/45/90]2", None, "[0/45/90]2"), proposal("ply_2", "30", None, "ply 2 at 30 degrees"),
                         proposal("width", "150", "mm", "150 mm wide")])
    assert out.dropped == []
    assert rows_of(out) == {"layup": ("[90/-45/0/90/-45/0]", None, "x"), "ply_2": ("-60", None, "x"), "width": ("150", None, None)}
    p = next(p for p in out.proposals if p["key"] == "layup")
    assert p["written_value"] == "[0/45/90]2"  # as written, beside the page's


def test_a_mirrored_layup_keeps_its_mirror_when_turned_and_angles_from_y_or_unnamed_are_copied():
    mirrored = kept("[0/90]2s, 0 along x", [proposal("layup", "[0/90]2s", None, "[0/90]2s")])
    assert rows_of(mirrored) == {"layup": ("[90/0/90/0]s", None, "x")}
    for message in ("[0/90]2s, 0 along the length", "[0/90]2s coupon pulled to 1 mm"):
        assert rows_of(kept(message, [proposal("layup", "[0/90]2s", None, "[0/90]2s")])) == {"layup": ("[0/90]2s", None, None)}


def test_angles_from_both_axes_are_dropped_and_own_axes_with_no_reference_are_asked_about():
    both = kept("[0/30]s with 0 along x; angles from y", [proposal("layup", "[0/30]s", None, "[0/30]s")])
    assert both.proposals == [] and both.dropped == [{"key": "layup", "reason": "the message counts the ply angles from x and from y: say which one"}]
    own = kept("Take x along the short edge and y along the long one. Layup [0/30/60].", [proposal("layup", "[0/30/60]", None, "[0/30/60]")])
    assert own.proposals == [] and own.dropped[0]["key"] == "layup" and "does not say which one the ply angles count from" in own.dropped[0]["reason"]
    assert own.question == ("Do your ply angles count from x or from y? This page counts them from y, along the length, so an angle from x "
                            "is turned by 90 degrees.")
    model_asked = kept("Take x along the short edge. Layup [0/30/60].", [proposal("layup", "[0/30/60]", None, "[0/30/60]")],
                       question="Which edge is held?")
    assert model_asked.question == "Which edge is held?"  # the model's own question stands; the reason is listed


# -------------------------------------------------------------------- the property: a turned layup is the stated laminate, a copy is not

E1, E2, G12, NU12 = 140e3, 9e3, 4.5e3, 0.3  # a made-up ply, MPa


def _qbar(theta_deg):
    """The ply's in-plane stiffness turned to the laminate's x axis, the fibre at theta from x (classical laminate theory)."""
    nu21 = NU12 * E2 / E1
    d = 1 - NU12 * nu21
    q11, q22, q12, q66 = E1 / d, E2 / d, NU12 * E2 / d, G12
    c, s = np.cos(np.radians(theta_deg)), np.sin(np.radians(theta_deg))
    t = np.array([[c * c, s * s, 2 * c * s], [s * s, c * c, -2 * c * s], [-c * s, c * s, c * c - s * s]])
    r = np.diag([1, 1, 2])
    q = np.array([[q11, q12, 0], [q12, q22, 0], [0, 0, q66]])
    return np.linalg.inv(t) @ q @ r @ t @ np.linalg.inv(r)


def _abd(fibres_from_x, ply=0.2):
    n = len(fibres_from_x)
    z = np.linspace(-n * ply / 2, n * ply / 2, n + 1)
    a, b, d = np.zeros((3, 3)), np.zeros((3, 3)), np.zeros((3, 3))
    for k, theta in enumerate(fibres_from_x):
        qb = _qbar(theta)
        a += qb * (z[k + 1] - z[k])
        b += qb * (z[k + 1] ** 2 - z[k] ** 2) / 2
        d += qb * (z[k + 1] ** 3 - z[k] ** 3) / 3
    return np.block([[a, b], [b, d]])


def test_on_unsymmetric_stacks_the_turned_layup_has_the_stated_stiffness_and_a_silent_copy_does_not():
    rng = random.Random(9)
    angles = [-75, -60, -45, -30, -15, 0, 15, 30, 45, 60, 75, 90]
    differs = 0
    for _ in range(200):
        stated = [rng.choice(angles) for _ in range(rng.randint(2, 8))]
        if stated == stated[::-1]:
            continue  # unsymmetric stacks only
        layup = "[" + "/".join(str(a) for a in stated) + "]"
        out = kept(f"{layup}, with 0 along x", [proposal("layup", layup, None, layup)])
        page = [int(a) for a in out.proposals[0]["value"].strip("[]").split("/")]
        truth = _abd(stated)                                  # the fibres as the message states them, from x
        turned = _abd([a + 90 for a in page])                 # the page's angles, whose fibre lies at the angle plus 90 from x
        copied = _abd([a + 90 for a in stated])               # the stated angles copied as if counted from y
        assert np.allclose(turned, truth, rtol=1e-12, atol=1e-6), layup
        if not np.allclose(copied, truth, rtol=1e-6, atol=1e-3):
            differs += 1
    assert differs > 150  # a silent copy changes the stiffness of almost every stack


def test_a_stack_of_every_pair_of_angles_turns_back_to_its_fibres():
    for first, second in itertools.product([0, 30, 45, 60, 90, -30, -45, -60], repeat=2):
        out = kept(f"[{first}/{second}] with 0 along x", [proposal("layup", f"[{first}/{second}]", None, f"[{first}/{second}]")])
        page = [int(a) for a in out.proposals[0]["value"].strip("[]").split("/")]
        assert [(a + 90 - s) % 180 for a, s in zip(page, (first, second))] == [0, 0]


@pytest.mark.parametrize(("message", "quote"), [("The laminate is 2 mm thick in total.", "2 mm thick"),
                                                ("The laminate is 2 mm thick in total.", "2 mm thick in total"),
                                                ("Make it 2 mm thick overall, same layup.", "2 mm thick"),
                                                ("A panel of 2 mm total, quasi-isotropic.", "2 mm"),
                                                ("The stack comes to a total of 2 mm.", "a total of 2 mm")])
def test_a_total_said_in_the_clause_around_the_quote_is_the_total(message, quote):
    out = kept(message, [proposal("ply_thickness", "2", "mm", quote)], form={"layup": "[0/45/-45/90]s"})
    assert out.dropped == [] and rows_of(out)["ply_thickness"] == ("0.25", 8, None)


@pytest.mark.parametrize(("message", "quote"), [("Plies 0.125 mm thick, total thickness 1 mm.", "0.125 mm thick"),
                                                ("0.125 mm thick each ply; the force in total is 2 kN.", "0.125 mm thick"),
                                                ("Use 0.125 mm thick plies.", "0.125 mm thick")])
def test_a_total_said_in_another_clause_or_beside_one_plys_words_leaves_the_ply_thickness_as_written(message, quote):
    out = kept(message, [proposal("ply_thickness", "0.125", "mm", quote)], form={"layup": "[0/45/-45/90]s"})
    assert rows_of(out)["ply_thickness"] == ("0.125", None, None)
