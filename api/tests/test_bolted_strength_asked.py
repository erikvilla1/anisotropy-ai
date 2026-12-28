"""Another strength asked for with no value is asked about, whatever the part is called; and a word for a part, in a message that states the whole joint,
is that joint's own plate (ADR-0236 amendment 16)."""

import pytest
from test_bolted_new_material import JOINT, planned, said, step

from anisotropy_api import material_words
from anisotropy_api.bolted_planner import check_bolted_plan, worked

LOAD = [said("applied.load", 250, "N/mm")]
CALLED = ("fitting", "panel", "part", "piece", "end", "half", "side", "section", "splice", "wall", "link", "block")
NOT_IN_THE_CODE = ("gusset", "longeron", "tongue", "yoke", "cleat", "shackle", "wing-skin", "housing", "coupler", "bulkhead", "gudgeon", "tailpiece")
PARTS = ("lug", "clevis", "flange", "bracket", "rib", "spar", "stringer", "frame")


@pytest.mark.parametrize("part", CALLED + NOT_IN_THE_CODE)
@pytest.mark.parametrize("change", ["Use a low strength {}.", "Use a high strength {}.", "Use a lower-strength {}.", "Use the higher strength {}.", "Use a {} of lower strength.", "Use a {} with less strength.",
                                    "The {} has a lower strength now.", "Use a {} with a lower bearing strength."])
def test_another_strength_and_no_value_is_asked_about_whatever_the_part_is_called(part, change):
    assert planned(f"{change.format(part)} The load is 250 N/mm.", LOAD).asking


def test_a_lower_strength_part_is_not_taken_for_the_one_of_that_name():
    table = JOINT | {"members": {"inner": JOINT["members"]["inner"] | {"name": "7075 lug"}, "outer": JOINT["members"]["outer"] | {"name": "high strength steel"}}}
    assert planned("Use a lower strength lug, 5 mm thick, in the middle.", [said("members.inner.thickness", 5, "mm")], table=table).asking
    assert planned("Use low strength steel for the outer plates. The load is 250 N/mm.", LOAD, table=table).asking
    assert planned("The high strength steel plates stay. The load is 250 N/mm.", LOAD, table=table).ok


@pytest.mark.parametrize("words", ["Is a higher strength needed?", "What does a higher strength give?", "Which of the plates has a lower strength?", "Is the lower strength in bearing or in tension?",
                                   "What is the low strength limit here?", "What lower strength would still hold?", "Does the low strength of the plates matter?"])
def test_a_question_about_strength_names_no_other_part(words):
    assert not material_words.named(words)
    assert planned(f"{words} The load is 250 N/mm.", LOAD).ok


@pytest.mark.parametrize("words", ["Lay out the bolts.", "The overlap is 60 mm.", "The gust load is higher.", "The dynamic load is higher.", "A slot is cut in the plate.", "The notch sits at the edge.", "The plate has a groove.", "The plates taper to the end.",
                                   "The load is offset by 20 mm.", "The load is 9 kN, with a spacer plate 60 mm wide.", "Each bolt is preloaded to 12 kN.", "The bolt nearest the end carries 12 kN.", "Does the row nearest to the free edge fail first?", "Lay the bolts out again.", "The bolts are laid out in 2 rows.", "The bolts carry 9 kN apiece."])
def test_a_cut_a_taper_a_layout_or_a_kind_of_load_names_no_material(words):
    assert not material_words.named(words)


@pytest.mark.parametrize("words", ["Take the slotted plate, 5 mm.", "The middle plate is now the notched one, 5 mm.", "Swap the outer plate for the tapered one, 5 mm.", "Use the slot plate, 5 mm.", "Replace the middle plate with a spacer.", "Replace the middle plate, with a spacer 5 mm thick.",
                                   "Make the middle plate from the spacer, 5 mm.", "Use the overlap material for the middle plate.", "The outer plates are hand laid now, 5 mm thick.", "The outer plates are laid up, 5 mm thick.", "The middle plate is a hand lay-up now.", "The outer plates are the nearest we have, 5 mm thick.", "Use a taper stock."])
def test_another_plate_called_by_its_shape_is_still_asked_about(words):
    assert material_words.named(words)


@pytest.mark.parametrize(("change", "stated"), [("The outer plates have a lower bearing strength, 300 MPa.", said("members.outer.bearing_strength", 300, "MPa")), ("Use bolts of higher strength, 700 MPa in shear.", said("bolt.shear_strength", 700, "MPa"))])
def test_a_strength_given_with_its_value_is_taken_and_not_asked_about(change, stated):
    assert planned(change, [stated]).ok


# The whole joint in one message, each plate called by what it is a part of. It fails at 288 N/mm.
INNER, OUTER = "members.inner.", "members.outer."
TOLD = ("A metal {p} 4 mm thick (modulus 70 GPa, tension strength 450 MPa, bearing strength 600 MPa) is held in double shear between two metal {q}s 3 mm thick each (modulus 200 GPa, tension strength 900 MPa, bearing strength 1200 MPa). "
        "There are 2 rows of 8 mm bolts 40 mm apart, modulus 200 GPa, shear strength 600 MPa, pitch 40 mm, edge distance 24 mm, 200 mm wide. The load is 250 N/mm.")
VALUES = [said("shear", "double"), said(INNER + "material", "metal"), said(INNER + "thickness", 4, "mm"), said(INNER + "modulus", 70, "GPa"), said(INNER + "tension_strength", 450, "MPa"), said(INNER + "bearing_strength", 600, "MPa"),
          said(OUTER + "material", "metal"), said(OUTER + "thickness", 3, "mm"), said(OUTER + "modulus", 200, "GPa"), said(OUTER + "tension_strength", 900, "MPa"), said(OUTER + "bearing_strength", 1200, "MPa"),
          said("bolt.diameter", 8, "mm"), said("bolt.modulus", 200, "GPa"), said("bolt.shear_strength", 600, "MPa"), said("rows.count", 2), said("rows.all.spacing", 40, "mm"), said("layout.pitch", 40, "mm"), said("layout.edge_distance", 24, "mm"), said("layout.width", 200, "mm"),
          said("applied.load", 250, "N/mm")]


def whole(p, q, ask, tool, table, **args):
    told = TOLD.format(p=p, q=q)
    out = check_bolted_plan({"steps": [step("describe", told, stated=VALUES, whole=True), step(tool, ask, question=ask, **args)], "question": None, "unread": []}, f"{told} {ask}", table)
    return out, worked(table, [dict(each, state="planned") for each in out.steps]) if out.ok else None


@pytest.mark.parametrize("table", [{}, JOINT])
@pytest.mark.parametrize("part", PARTS)
def test_a_comparison_that_calls_a_plate_by_its_part_keeps_its_strengths(part, table):
    moduli = [said(INNER + "modulus", value, "GPa") for value in (70, 72, 74)]
    for words in (f"a {part} modulus of", f"the {part}'s modulus at"):
        _, found = whole(part, "outer plate", f"Compare {words} 70, 72 and 74 GPa.", "compare", table, stated=moduli)
        assert [round(row["failure"]["load"], 3) for row in found["compared"][2]["rows"]] == [288.0] * 3
    _, other = whole(part, "outer plate", f"Compare a titanium {part} modulus of 70, 72 and 74 GPa.", "compare", table, stated=moduli)
    assert all("the bearing strength of the middle plate" in row["asks"] for row in other["compared"][2]["rows"])  # another material: the plate's strengths are not its own, and are asked for


@pytest.mark.parametrize("table", [{}, JOINT])
@pytest.mark.parametrize("part", PARTS)
def test_options_named_by_size_and_part_keep_the_strengths_and_another_material_asks(part, table):
    many = part if part == "clevis" else f"{part}s"
    ask = f"Would 2 mm {many} hold it, or 3 mm {many}?"
    options = lambda kind: [{"name": f"{size} mm {kind}{many}", "stated": [said(OUTER + "thickness", size, "mm")]} for size in (2, 3)]  # noqa: E731
    _, found = whole("middle plate", part, ask, "design", table, cases=options(""))
    assert found["missing"] == [] and found["report"]["failure"]["load"] == pytest.approx(288)
    for kind in ("titanium ", "low strength ", "cast "):
        named = f"Would 2 mm {kind}{many} hold it, or 3 mm {kind}{many}?"
        out, asked = whole("middle plate", part, named, "design", table, cases=options(kind))
        assert out.asking or asked["missing"], kind


@pytest.mark.parametrize("part", PARTS)
def test_on_a_joint_that_stood_before_the_same_option_is_still_asked_about(part):
    many = part if part == "clevis" else f"{part}s"
    ask = f"Design the splice for 250 N/mm: 2 mm {many} or 3 mm {many}."
    cases = [{"name": f"{size} mm {many}", "stated": [said(OUTER + "thickness", size, "mm")]} for size in (2, 3)]
    out = check_bolted_plan({"steps": [step("design", ask, question=ask, cases=cases)], "question": None, "unread": []}, ask, JOINT)
    assert out.asking or worked(JOINT, [dict(each, state="planned") for each in out.steps])["missing"]
