"""A joint stated in full and another one in the same message (ADR-0184 amendment 49): asked about where the words say that something differs and give no value, and never
because a word of a long statement is unknown. Statements, plans and values are made up."""

import re

import pytest
from test_joint_new_material import planned, said, step

LAP = ("A single lap of steel plates, both 200 GPa and 400 MPa in tension, 3 mm thick, 60 mm overlap, bonded with an adhesive of 900 MPa shear modulus, 0.2 mm thick, "
       "30 MPa shear strength and 0.6 plastic strain, carrying 100 N/mm.")


def lap(modulus=(200, 200), strength=400, unit="GPa", stress="MPa", size="mm", thick=(3, 3), glue=(900, "MPa", 0.2, 30), load=(100, "N/mm"), steps=(60,), length="length"):
    """A description's values, as the planner writes them."""
    sides = ("load_in", "load_out")
    return [*(said(f"adherends.{side}.modulus", value, unit) for side, value in zip(sides, modulus, strict=True)), *(said(f"adherends.{side}.tension_strength", strength, stress) for side in sides),
            *(said(f"steps.{n}.{side}_thickness", value, size) for n in range(1, len(steps) + 1) for side, value in zip(sides, thick, strict=True)),
            *(said(f"steps.{n}.{length}", value, size) for n, value in enumerate(steps, 1)),
            said("adhesives.1.shear_modulus", glue[0], glue[1]), said("adhesives.1.thickness", glue[2], size), said("adhesives.1.shear_strength", glue[3], stress),
            *([said("applied.load", *load)] if load else [])]


BASE = [*lap(), said("adhesives.1.plastic_strain", 0.6)]
L80 = said("steps.1.length", 80, "mm")
W = "What load does it fail at, and what load does "


def beside(words, *cases):
    return planned(f"{LAP} {words}", step("describe", LAP, stated=BASE, whole=True),
                   step("cases", words, question=words, asks="failure", cases=[{"name": None, "stated": []}, *({"name": name, "stated": stated} for name, stated in cases)]), table={})


@pytest.mark.parametrize("words, said_of", [
    ("the same lap in brass with an 80 mm overlap", "brass"), ("a second lap of brass plates with an 80 mm overlap", "brass"), ("the same lap with 7075-T6 plates and an 80 mm overlap", "7075-T6"),
    ("the same lap glued with an epoxy film and an 80 mm overlap", "epoxy film"), ("the same lap with a stronger adhesive and an 80 mm overlap", "stronger adhesive"),
    ("the same lap with a thinner glue line and an 80 mm overlap", "thinner"), ("the same lap with a different adhesive and an 80 mm overlap", "different adhesive")])
def test_another_joint_said_to_differ_is_asked_for_the_value_that_no_case_states(words, said_of):
    out = beside(f"{W}{words} fail at?", ("80 mm overlap", [L80]))
    assert not out.ok and not out.steps and said_of in (out.asking or ""), (out.reasons, out.asking)


@pytest.mark.parametrize("words", ["A second lap is the same but of brass, 80 mm long. What load does each fail at?", "A second lap has an 80 mm overlap. Its plates are brass. What load does each fail at?",
                                   "Compare it with the same lap over 80 mm and with a brass lap: what does each carry?"])
def test_the_second_joint_may_have_a_sentence_of_its_own(words):
    out = beside(words, ("80 mm", [L80]))
    assert not out.ok and "brass" in (out.asking or ""), (out.reasons, out.asking)


def test_a_second_joint_that_no_step_works_is_asked_about():
    words = "The second lap is the same but in brass."
    asked = "What load does it fail at?"
    out = planned(f"{LAP} {words} {asked}", step("describe", LAP, stated=BASE, whole=True), step("answer", asked, question=asked, asks="failure"), table={})
    assert not out.ok and "brass" in (out.asking or ""), (out.reasons, out.asking)


@pytest.mark.parametrize("words", [
    f"{W}the same lap with an 80 mm overlap fail at?", f"{W}the same steel lap over 80 mm fail at?", "A second lap, for the boat's hull, has an 80 mm overlap. What load does each fail at, and where would failure initiate?",
    "Compare it with an 80 mm overlap for the homework cutout. What does each carry?", "A second lap has an 80 mm overlap. Compare the results with Abaqus. What load does each fail at?",
    "Type B has an 80 mm overlap (marine variant). What load does each type fail at?"])
def test_a_word_is_not_asked_about_because_it_is_unknown(words):
    out = beside(words, ("80 mm", [L80]))
    assert out.ok, (out.reasons, out.asking)


def after(words, *cases, asked=None):
    """The joint in full, then words with only an answer step for them, or with cases as well."""
    question = next((part for part in reversed(re.split(r"(?<=[.?;])\s+", words)) if part.endswith("?")), FAILS)
    sent = f"{LAP} {words if '?' in words else f'{words} {FAILS}'}"
    last = step("cases", words, question=words, asks="failure", cases=[{"name": None, "stated": []}, *({"name": name, "stated": stated} for name, stated in cases)]) if cases else step("answer", question, question=question, asks="failure")
    return planned(f"{sent} {asked[1]}" if asked else sent, step("describe", LAP, stated=BASE, whole=True), last, table={}, **({"asked": asked} if asked else {}))


FAILS = "What load does it fail at?"


@pytest.mark.parametrize("words, said_of", [
    ("What would the failure load be in brass?", "brass"), ("Now swap the steel for brass.", "brass"), ("And for brass plates?", "brass"), ("What load does it fail at? Then do brass.", "brass"),
    ("What load does it fail at? A colleague made theirs in brass; what does theirs carry?", "brass"), ("Joint B is brass. What load does each fail at?", "brass"), ("Joint B: brass, 80 mm. What load does each fail at?", "brass"),
    ("Would brass do better?", "brass"), ("Brass instead?", "Brass"), ("Lap 2 uses brass.", "brass"), ("The plates are now brass.", "brass"), ("We could also use bronze.", "bronze"), ("Option 2: titanium.", "titanium"),
    ("Is titanium stronger here?", "titanium"), ("How strong is it if the plates are replaced with carbon fibre?", "carbon"), ("Sorry, I meant magnesium for the plates.", "magnesium")])
def test_a_material_named_past_the_joints_own_statement_is_asked_about_whatever_words_lead_to_it(words, said_of):
    out = after(words)
    assert not out.ok and not out.steps and f"“{said_of}" in (out.asking or ""), (out.reasons, out.asking)


@pytest.mark.parametrize("words, name", [("Joint B: brass, 80 mm. What load does each fail at?", "Joint B"), ("Brass version: 80 mm overlap. What load does each fail at?", None)])
def test_a_case_that_leaves_out_the_material_its_words_name_is_asked_about(words, name):
    out = after(words, (name, [L80]))
    assert not out.ok and "rass”" in (out.asking or ""), (out.reasons, out.asking)


@pytest.mark.parametrize("words", [
    "The plates are 4130. What load does it fail at?", "Both plates are normalized 4130 steel.", "The adhesive is FM 300.", "It is for the wing of a Cessna.", "What load does it fail at by Volkersen's theory?", "Does it carry twice the load?",
    "Will it hold three times the load?", "What load does it fail at? Thanks, Maria.", "The steel is hot rolled.", "Is the steel strong enough? What load does it fail at?", "What load does the steel lap fail at?", "We will test it on an Instron machine.",
    "Room temperature, dry.", "The lap was made by Boeing in Seattle.", "What load does it fail at, and where would cracking initiate?", "What load does it fail at according to MIL-HDBK-17?",
    "Work in SI units. What load does it fail at?", "What load does it fail at? Take 3/lambda for the elastic zone."])
def test_words_past_the_joints_own_statement_that_name_no_other_joint_are_not_asked_about(words):
    out = after(words)
    assert out.ok, (out.reasons, out.asking)


@pytest.mark.parametrize("words, load", [("What if the load is three times as high?", "load is three times as high"), ("At half the load, does it hold?", "half the load"), ("Double the load. Is it still fine?", "Double the load"),
                                         ("A second lap carries twice the load. What load does each fail at?", "twice the load")])
def test_another_load_said_as_so_many_times_the_first_is_asked_for_with_its_unit(words, load):
    out = after(words)
    assert not out.ok and f"“{load}”" in (out.asking or "") and out.asking.endswith("What is the load there, with its unit?"), (out.reasons, out.asking)


def test_a_material_the_engineer_does_not_know_is_not_asked_for_again_in_the_same_words():
    words = "What would the failure load be in brass?"
    first = after(words).asking
    unknown = after(words, asked=(first, "I don't know."))
    assert not unknown.ok and unknown.asking != first and "the first alone" in unknown.asking
    alone = after(words, asked=(unknown.asking, "The first alone."))
    assert alone.ok, (alone.reasons, alone.asking)


# Long statements told as engineers write them: headings, symbols, places of a drawing, each value in the message. Each stands with the plan that states it, with no question.
TYPES = """Work this with shear lag. The core of the splice is a pair of G10 plates (the inner adherend) butted together under straps on both faces, thicker in one type than in the other.
Geometry:
Type P: outer to = 0.09 in; Type Q: outer to = 0.16 in; inner ti = 0.18 in; c = 1.4 in on each side.
Data Used:
Adherends - G10 sheet, Ei = Eo = 2.9 Msi, good for 41 ksi. Adhesive: Ga = 0.13 Msi, 4.2 ksi in shear, ta = 0.007 in.
(a) What pull Nx breaks each of the two different configurations (Types P and Q)?
(b) Now take outer adherends with to = 0.03 in over the same 0.18 in G10 plates. What load breaks it, and where would cracking initiate? The G10 plates count too."""
STEPS = """Root fitting trade.
A steel fitting meets a carbon/epoxy skin. The part flying now has a non-stepped joint; alternatively, a 2-step-lap joint may be cut, with a first step of 0.6 in and a second of 0.65 in where the steel is 0.11 in.
Non-Stepped Joint
to = 0.22 in, ti = 0.17 in, c = 1.25 in
Stiffness and Glue Layer:
Eo = 13 Msi (carbon/epoxy), Ei = 29 Msi (steel), both 90 ksi, Ga = 0.11 Msi, ta = 0.006 in, 5.1 ksi in shear
(a) List Dok and No2 for every step.
(b) Find the pull that breaks each, that is (Pxmax)stepped and (Pxmax)non-stepped. What does the step-lap joint gain versus the plain one?"""
PATCH = """Porthole patch. The skin is torn right through and 0.05 in thick; the shortest layer ends 1.6 in from the porthole edge.
Skin: 2.4 Msi, 29 ksi. Patch: 2.6 Msi, 33 ksi. Adhesive: 0.12 Msi, 0.006 in, 3.8 ksi in shear. The patch is 0.04 in thick over a bond of 2.2 in.
(a) What load does it fail at?
(b) What load does it fail at with one more ply at the bottom (3rd ply next to torn skin), which makes the patch is 0.05 in thick at each side of the porthole?"""
LIST = """Design a bonded patch for a glass/epoxy sheet, 0.06 in thick, 4.0 Msi, 47 ksi, that carries 900 lbf/in. The adhesive has 0.11 Msi, 0.008 in and 4.4 ksi in shear.
Repair plies: E-glass wet layup, 0.009 in per ply. Laminates: all 0 deg: 3.3 Msi, 52 ksi; half at 45 deg: 2.7 Msi, 37 ksi; all 45 deg: 2.1 Msi, 14 ksi."""


def us(**given):
    return lap(**{"unit": "Msi", "stress": "ksi", "size": "in", "load": None, "length": "half_length"} | given)


def plan_types():
    a, b = "What pull Nx breaks each of the two different configurations (Types P and Q)?", "What load breaks it, and where would cracking initiate?"
    outer = lambda value: [said("steps.1.load_out_thickness", value, "in")]  # noqa: E731
    return TYPES, [step("describe", TYPES[TYPES.index("The core"):TYPES.index("(a)")].strip(), stated=[*us(modulus=(2.9, 2.9), strength=41, glue=(0.13, "Msi", 0.007, 4.2), thick=(0.18, 0.09), steps=(1.4,)), said("middle", "load_in")], whole=True),
                   step("cases", a, question=a, asks="failure", cases=[{"name": "Type P", "stated": []}, {"name": "Type Q", "stated": outer(0.16)}]),
                   step("cases", b, question=b, asks="failure", cases=[{"name": None, "stated": []}, {"name": "to = 0.03 in", "stated": outer(0.03)}])]


def plan_steps():
    ask = "Find the pull that breaks each, that is (Pxmax)stepped and (Pxmax)non-stepped. What does the step-lap joint gain versus the plain one?"
    return STEPS, [step("describe", STEPS[STEPS.index("Non-Stepped"):STEPS.index("(a)")].strip(), stated=us(modulus=(29, 13), strength=90, glue=(0.11, "Msi", 0.006, 5.1), thick=(0.17, 0.22), steps=(1.25,)), whole=True),
                   step("cases", ask, question=ask, asks="failure", cases=[{"name": "Non-Stepped Joint", "stated": []}, {"name": "2-step-lap joint", "stated": [said("steps.1.half_length", 0.6, "in"), said("steps.2.half_length", 0.65, "in"), said("steps.2.load_in_thickness", 0.11, "in"), said("steps.2.load_out_thickness", 0.22, "in")]}])]


def plan_patch():
    ask = PATCH[PATCH.index("(b) ") + 4:]
    return PATCH, [step("describe", PATCH[:PATCH.index("(a)")].strip(), stated=[*us(modulus=(2.4, 2.6), glue=(0.12, "Msi", 0.006, 3.8), thick=(0.05, 0.04), steps=(2.2,), length="length")[:2], said("adherends.load_in.tension_strength", 29, "ksi"),
                                                                                said("adherends.load_out.tension_strength", 33, "ksi"), *us(glue=(0.12, "Msi", 0.006, 3.8), thick=(0.05, 0.04), steps=(2.2,), length="length")[4:]], whole=True),
                   step("cases", ask, question=ask, asks="failure", cases=[{"name": None, "stated": []}, {"name": "one more ply at the bottom", "stated": [said("steps.1.load_out_thickness", 0.05, "in")]}])]


def test_a_joint_of_two_types_with_a_repeated_laminate_and_a_place_of_failure_is_not_asked_about():
    message, steps = plan_types()
    out = planned(message, *steps, table={})
    assert out.ok or not out.asking, (out.reasons, out.asking)
    assert out.ok, out.reasons


def test_headings_and_symbols_of_a_long_statement_are_no_materials():
    message, steps = plan_steps()
    out = planned(message, *steps, table={})
    assert out.ok, (out.reasons, out.asking)


def test_a_ply_next_to_the_skin_is_a_place_and_no_likeness():
    message, steps = plan_patch()
    out = planned(message, *steps, table={})
    assert out.ok, (out.reasons, out.asking)


def test_a_heading_over_a_list_of_laminates_does_not_say_that_both_adherends_have_each():
    from anisotropy_api import joint_materials
    described = [said("adherends.load_in.modulus", 4.0, "Msi") | {"value": 4.0}]
    options = [{"name": name, "stated": [{"path": "adherends.load_out.modulus", "value": value, "unit": "Msi"}]} for name, value in (("all 0 deg", 3.3), ("half at 45 deg", 2.7), ("all 45 deg", 2.1))]
    table = joint_materials.sketched(described)
    assert joint_materials.one_of_both_in(options, LIST, table, described) is None
    both = LIST.replace("Laminates: all 0 deg:", "Make both laminates")
    assert joint_materials.one_of_both_in(options, both, table, described) is not None
