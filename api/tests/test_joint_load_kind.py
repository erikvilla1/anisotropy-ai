"""The kind of the load a bond is asked to carry (ADR-0184 amendment 60): along the joint, or a shear in its plane. A limit is of the load it was worked under, so a load of the
other kind is refused beside it, and one whose kind the words leave open is asked. The plans are written by hand, with the load under `design.load` as a model writes it."""

import re
import time

import pytest
from anisotropy_api import joint_planner as jp
from anisotropy_api.joint_load_kind import settled
from anisotropy_engine.joint import joint_from_dict, joint_report
from anisotropy_engine.joint_design import BOTH_LOADS
from test_joint_words import said

FIRST = "Two aluminium plates, each 3 mm thick with E = 70 GPa and G = 26 GPa, are lapped and glued with 0.2 mm of epoxy; its shear modulus is 1200 MPa and its shear strength 35 MPa"
LAP = FIRST + ". Each breaks at 310 MPa in tension. "
STATED = [said(f"adherends.{side}.{key}", *value) for side in ("load_in", "load_out") for key, value in (("modulus", (70, "GPa")), ("shear_modulus", (26, "GPa")), ("tension_strength", (310, "MPa")))]
STATED += [said(f"steps.1.{side}_thickness", 3, "mm") for side in ("load_in", "load_out")]
STATED += [said("adhesives.1.shear_modulus", 1200, "MPa"), said("adhesives.1.thickness", 0.2, "mm"), said("adhesives.1.shear_strength", 35, "MPa")]
FACTOR = "Use a factor of safety of 1.4. "


def laid(words, own=(), asked=None, unit="N/mm", factor=False, back=None, path="design.load"):
    """The plan checked: the lap with the loads `own` on it, and a layout that is asked to carry `asked`."""
    message = LAP + (FACTOR if factor else "") + words
    question = [part for part in re.split(r"(?<=[.?!])\s+", message) if part.endswith("?")][-1]
    if back:
        message += f" {back[1]}"
    step = lambda tool, quote, **args: {"tool": tool, "quote": quote, "args": {"stated": [], "whole": None, "question": None, "asks": None, "form": None, "between": None, "cases": None} | args}  # noqa: E731
    stated = [*STATED, *(said(f"applied.{key}", value, "N/mm") for key, value in own), *([said("safety.factor", 1.4)] if factor else [])]
    asks = [said(path, one, unit) for one in (asked if isinstance(asked, list) else [asked]) if one is not None]
    return jp.check_joint_plan({"steps": [step("describe", FIRST, stated=stated, whole=True), step("design", question, question=question, stated=asks)], "question": None, "unread": []}, message, {}, [back] if back else None)


def found(out):
    assert out.ok and not out.asking, (out.reasons, out.asking)
    return next(step["change"]["found"] for step in out.steps if step["tool"] == "design")


def limit(overlap, kind, load=10):
    """The engine's own limit of the lap with its overlap stated, under one load alone."""
    side = {"modulus": 70000, "shear_modulus": 26000, "tension_strength": 310}
    return joint_report(joint_from_dict({"units": "mm-MPa", "adherends": {"load_in": side, "load_out": side}, "steps": [{"length": overlap, "load_in_thickness": 3, "load_out_thickness": 3}],
                                         "adhesives": [{"shear_modulus": 1200, "thickness": 0.2, "shear_strength": 35}], "applied": {kind: load}}), bending=False)["adhesives"][0]["elastic_limit_load"]


BOTH = [  # a shear on the joint and a pull asked of the bond, then the other way round
    ("It carries an in-plane shear of 90 N/mm. What overlap carries a pull of 90 N/mm as well?", "shear", 90, 90),
    ("It carries an in-plane shear of 60 N/mm. What overlap carries a pull of 150 N/mm?", "shear", 60, 150),
    ("A shear flow of 40 N/mm runs through it. Which lap length takes 170 N/mm in tension?", "shear", 40, 170),
    ("The skin shears it with 55 N/mm. How long must the lap be for a tensile load of 140 N/mm?", "shear", 55, 140),
    ("Nxy is 70 N/mm. How much overlap do I need to pull it with 120 N/mm?", "shear", 70, 120),
    ("It is loaded in shear by 45 N/mm. What overlap survives 160 N/mm along the joint?", "shear", 45, 160),
    ("It carries an in-plane shear of 60 N/mm. What overlap carries a push of 150 N/mm?", "shear", 60, 150),
    ("It carries an in-plane shear of 60 N/mm. What overlap carries 150 N/mm of pull?", "shear", 60, 150),
    ("It carries an in-plane shear of 60 N/mm. What overlap carries an axial load of 150 N/mm?", "shear", 60, 150),
    ("It is pulled with 90 N/mm. What overlap carries an in-plane shear of 90 N/mm as well?", "load", 90, 90),
    ("It is pulled with 60 N/mm. What overlap carries an in-plane shear of 150 N/mm?", "load", 60, 150),
    ("It carries 40 N/mm in tension. Which lap length takes a shear flow of 170 N/mm?", "load", 40, 170),
    ("The load along the joint is 55 N/mm. How long must the lap be for 140 N/mm of in-plane shear?", "load", 55, 140),
    ("Nx is 70 N/mm. How much overlap do I need for an Nxy of 120 N/mm?", "load", 70, 120),
    ("It is pulled with 45 N/mm. What overlap survives being sheared in its plane with 160 N/mm?", "load", 45, 160),
    ("A pull of 60 N/mm acts on it. What overlap carries a shear flow of 150 N/mm?", "load", 60, 150)]


@pytest.mark.parametrize("factor", [False, True])
@pytest.mark.parametrize("words, kind, own, asked", BOTH)
def test_a_load_of_each_kind_is_never_laid_out_for_one_alone(words, kind, own, asked, factor):
    out = laid(words, [(kind, own)], asked, factor=factor)
    assert not out.steps and not out.asking and any(BOTH_LOADS in reason for reason in out.reasons), (out.reasons, out.asking)


@pytest.mark.parametrize("words, own, asked", [
    ("What overlap carries a pull of 130 N/mm and an in-plane shear of 80 N/mm?", [], [130, 80]),
    ("What overlap carries 130 N/mm of pull and 80 N/mm of shear?", [], [130, 80]),
    ("It carries a pull of 130 N/mm and an in-plane shear of 130 N/mm. What overlap should I use?", [("load", 130)], None),  # the plan states one of the two equal loads
    ("It carries a pull of 130 N/mm and an in-plane shear of 130 N/mm. What overlap should I use?", [("shear", 130)], None),
    ("It takes 130 N/mm in tension and in shear. What overlap should I use?", [("load", 130)], None), ("It sees an in-plane shear and a pull of 130 N/mm each. What overlap should I use?", [("shear", 130)], None),
    ("It carries an in-plane shear of 130 N/mm. What overlap carries a pull of 130 N/mm as well?", [], 130)])
def test_both_in_one_message_are_refused_whatever_the_plan_leaves_out(words, own, asked):
    out = laid(words, own, asked)
    assert not out.steps and any(BOTH_LOADS in reason for reason in out.reasons), (out.reasons, out.asking)


@pytest.mark.parametrize("words, own", [
    ("What overlap carries a shear of 120 N/mm in the plane of the sheets?", []), ("What overlap carries Nxy = 120 N/mm?", [("shear", 120)]), ("The web of the spar is sheared by 120 N/mm. What overlap carries 120 N/mm?", []), ("Which lap length takes 120 N/mm of in-plane shear?", []),
    ("It carries an in-plane shear of 120 N/mm. What overlap carries that 120 N/mm?", [("shear", 120)]), ("How long must the lap be for a shear flow of 120 N/mm?", [])])
@pytest.mark.parametrize("path", ["design.load", "design.shear"])
def test_a_shear_asked_is_held_against_the_limit_in_shear(words, own, path):
    out = laid(words, own, 120, path=path)
    design = found(out)
    assert design["need"]["kind"] == "shear" and jp.described({}, out.steps)["applied"] == {"shear": 120}
    assert design["chosen"]["load"] == pytest.approx(limit(design["chosen"]["overlap"], "shear"), rel=1e-3)
    assert "120 N/mm of in-plane shear" in out.steps[-1]["line"]


@pytest.mark.parametrize("words", ["What overlap carries a pull of 120 N/mm?", "What overlap carries 120 N/mm?", "How long must this single lap shear joint be to carry 120 N/mm?", "Which overlap takes 120 N/mm in tension?",
                                   "What overlap carries 120 N/mm before it fails in shear?", "How long must the lap be so that the shear stress stays below its strength at 120 N/mm?", "What overlap carries 120 N/mm with the glue in shear?",
                                   "The paste takes 35 MPa in shear. What overlap carries 120 N/mm?", "How long must it be to not shear off at 120 N/mm?"])
@pytest.mark.parametrize("path", ["design.load", "design.shear"])
def test_a_pull_asked_is_held_against_the_limit_along_the_joint(words, path):
    out = laid(words, [], 120, path=path)
    design = found(out)
    assert design["need"]["kind"] == "load" and "applied" not in jp.described({}, out.steps)
    assert design["chosen"]["load"] == pytest.approx(limit(design["chosen"]["overlap"], "load"), rel=1e-3)


OPEN = ["It carries an in-plane shear of 60 N/mm. What overlap carries 150 N/mm?", "It carries an in-plane shear of 60 N/mm. What overlap holds a load of 150 N/mm?"]


@pytest.mark.parametrize("words", OPEN)
def test_a_load_whose_kind_the_words_leave_open_is_asked(words):
    out = laid(words, [("shear", 60)], 150)
    assert not out.steps and out.asking == 'Is the 150 N/mm asked of the bond a load along the joint or a shear load in its plane? Answer "along" or "shear".'
    assert found(laid(words, [("shear", 60)], 150, back=(out.asking, "Shear.")))["need"]["kind"] == "shear"
    assert any(BOTH_LOADS in reason for reason in laid(words, [("shear", 60)], 150, back=(out.asking, "along")).reasons)
    assert any(BOTH_LOADS in reason for reason in laid(words, [("shear", 60)], 150, back=(out.asking, "It is a pull, not a shear.")).reasons)
    assert laid(words, [("shear", 60)], 150, back=(out.asking, "I don't know")).asking == out.asking


@pytest.mark.parametrize("words", ["What overlap carries a sideways load of 150 N/mm?", "What overlap carries 150 N/mm, pulled and sheared at once?"])
def test_a_load_that_is_neither_or_both_is_asked(words):
    assert "along the joint or a shear load" in (laid(words, [], 150).asking or "")


PULLED = [  # a pull shears its bond, and a shear said of the bond, or as the way the joint gives way, is that pull (the review's K1 and K2)
    "The plates are pulled, so the bond carries {n} in shear. What overlap do I need?", "It is pulled with {n}, so the glue carries {n} in shear. What overlap do I need?", "The pull is {n}. The glue has to carry that {n} in shear. What overlap do I need?",
    "Pulling with {n} shears the epoxy. What overlap do I need?", "The epoxy has to pass on {n} in shear. What overlap do I need?", "What overlap do I need so that it doesn't shear off under {n}?", "The bond must not shear before {n}. What overlap do I need?",
    "What overlap keeps the lap from shearing at {n}?", "{n} has to go across the glue in shear. What overlap do I need?", "How long should the lap be if the glue must take {n} of shear?", "The bonded area must resist a shear force of {n}. What overlap do I need?",
    "The interface carries {n} of shear. What overlap do I need?", "The tension of {n} is passed on in shear. What overlap do I need?", "The lap is loaded in shear by a pull of {n}. What overlap do I need?", "It must not let go in shear below {n}. What overlap do I need?",
    "What overlap carries a pull of {n} in shear?", "What overlap lets the glue carry a shear of {n}?", "What overlap carries {n} of shear in the glue?", "The bond is loaded in shear. What overlap carries {n}?", "The glue is loaded in shear by 45 N/mm. What overlap carries {n}?",
    "What overlap do I need for the paste to hold {n} in shear?", "The joint is not racked, it is pulled at {n}. What overlap do I need?", "It is only pulled, at {n}, with no shear in its plane. What overlap do I need?",
    "The skin tension of {n} goes over in shear. What overlap do I need?", "The skins shear apart at {n}. What overlap do I need?", "The panel shears off at {n}. What overlap do I need?"]


@pytest.mark.parametrize("words", PULLED)
def test_a_shear_of_the_bond_is_the_pull_that_gives_it(words):
    out = laid(words.format(n="120 N/mm"), [], 120)
    design = found(out)
    assert design["need"]["kind"] == "load" and design["chosen"] == found(laid("What overlap carries a pull of 120 N/mm?", [], 120))["chosen"]
    assert not laid(words.format(n="120 N/mm"), [("shear", 120)]).steps or "{n}" in words.rsplit(". ", 1)[-1]  # the plan that calls it a shear in the plane is sent back


@pytest.mark.parametrize("words", ["What overlap carries 120 N/mm in shear?", "What overlap carries a shear load of 120 N/mm?", "The lap has to transfer 120 N/mm in shear. What overlap do I need?", "The lap is subjected to shear, 120 N/mm. What overlap do I need?",
                                   "Design shear: 120 N/mm. What overlap do I need?", "It is pulled with 60 N/mm and carries 120 N/mm in shear. What overlap do I need?", "The seam load is 120 N/mm, parallel to the seam. What overlap do I need?",
                                   "The skin transfers 120 N/mm into the flange in shear. What overlap do I need?", "The panel strap carries 120 N/mm in shear. What overlap do I need?", "The skin joint takes 120 N/mm in shear. What overlap do I need?",
                                   "The adhesive between skin and rib carries 120 N/mm in shear. What overlap do I need?", "What overlap carries 120 N/mm of shear from the skin?",
                                   "What overlap takes 120 N/mm both in tension and in shear?", "It takes 120 N/mm in tension and in shear. What overlap do I need?", "It sees an in-plane shear and a pull of 120 N/mm each. What overlap do I need?"])
def test_a_shear_of_no_one_part_is_asked(words):
    out = laid(words, [], 120)
    assert not out.steps and "along the joint or a shear load in its plane?" in (out.asking or ""), (out.reasons, out.asking)
    assert found(laid(words, [], 120, back=(out.asking, "along")))["need"]["kind"] == "load" and found(laid(words, [], 120, back=(out.asking, "a shear in its plane")))["need"]["kind"] == "shear"
    assert any(BOTH_LOADS in reason for reason in laid(words, [], 120, back=(out.asking, "Both.")).reasons)


@pytest.mark.parametrize("words", [
    "The panel is sheared at 120 N/mm. What overlap do I need?", "The web's shear is 120 N/mm. What overlap do I need?", "The panels rack at 120 N/mm. What overlap do I need?", "Torsion gives the skin a shear flow of 120 N/mm. What overlap do I need?",
    "The bond has to pass the web's shear flow of 120 N/mm. What overlap do I need?", "The adhesive carries an in-plane shear of 120 N/mm. What overlap do I need?", "The load is 120 N/mm (in-plane shear). What overlap do I need?", "Shear flow: 120 N/mm, no pull. What overlap do I need?",
    "The sheets are sheared in their plane by 120 N/mm. What overlap do I need?", "The skin takes 120 N/mm in shear. What overlap do I need?",
    "A shear flow of 120 N/mm runs along the joint. What overlap do I need?", "Along the lap runs an in-plane shear of 120 N/mm. What overlap do I need?"])
def test_a_shear_said_of_the_sheets_is_one_in_the_plane(words):
    assert found(laid(words, [], 120))["need"]["kind"] == "shear"
    assert laid(words, [("shear", 120)]).steps and not laid(words, [("load", 120)]).steps  # the plan that calls it a pull is sent back


@pytest.mark.parametrize("words", ["What overlap carries another 95 N/mm?", "What overlap carries 95 N/mm more?", "What overlap carries 95 N/mm on top of it?", "What overlap carries a load of 95 N/mm as well?", "The second load is 95 N/mm. What overlap carries it?"])
def test_a_load_on_top_of_an_equal_one_is_not_held_against_the_first_alone(words):
    words = "It carries an in-plane shear of 95 N/mm. " + words
    out = laid(words, [("shear", 95)], 95)
    assert not out.steps and "along the joint or a shear load" in out.asking
    assert any(BOTH_LOADS in reason for reason in laid(words, [("shear", 95)], 95, back=(out.asking, "along")).reasons)
    assert "come on top of the load" in laid(words, [("shear", 95)], 95, back=(out.asking, "shear")).asking


def test_another_pull_beside_an_equal_one_asks_for_the_whole_load():
    words = "It is pulled with 95 N/mm. What overlap carries another 95 N/mm?"
    out = laid(words, [("load", 95)], 95)
    assert not out.steps and "come on top of the load" in out.asking and laid(words, [("load", 95)]).asking == out.asking
    assert found(laid(words, [], 95, back=(out.asking, "It is the whole load.")))["need"]["load"] == 95
    assert found(laid(words, [], 190, back=(out.asking, "The whole load is 190 N/mm.")))["need"]["load"] == 190
    assert laid(words, [("load", 95)], 95, back=(out.asking, "Yes, on top.")).asking == out.asking


HARMLESS = ["Interlaminar shear is not a concern. ", "In-plane shear can be neglected. ", "The glue is loaded in shear. ", "The adhesive carries the load in shear. ", "No shear load acts on it. ", "There is no in-plane shear. ", "The in-plane shear is zero. ", "Nxy is zero. ", "Ignore any in-plane shear. ", "The shear flow in the adhesive peaks at the ends. ",
            "The shear force in the glue balances the pull. ", "The joint is loaded in tension, so the bond is loaded in shear. ", "The transverse strength is 40 MPa. ", "The load is uniform across the width. ", "The laminate does not twist. ", "Give the peak shear too. "]


@pytest.mark.parametrize("words", [*(one + "What overlap carries 120 N/mm?" for one in HARMLESS), "With no in-plane shear, what overlap carries 120 N/mm?", "What overlap carries 120 N/mm by shear in the adhesive?", "What overlap carries 120 N/mm, and what is the peak shear there?"])
def test_a_shear_that_is_no_load_on_the_joint_asks_nothing(words):
    """A pull puts its glue in shear, and a shear may be said not to be there: the load is laid out for as before (question 4 of the review, VR-506)."""
    assert settled_as(words) == "design.load"


@pytest.mark.parametrize("words", [
    "The adhesive carries a shear flow of 60 N/mm. What overlap carries 120 N/mm?", 
    "There is no in-plane shear above 60 N/mm. What overlap carries 120 N/mm?", "Ignore the in-plane shear of 60 N/mm. What overlap carries 120 N/mm?", "No shear load acts on it but a shear flow of 60 N/mm. What overlap carries 120 N/mm?", "The in-plane shear is 0.5 kN/m. What overlap carries 120 N/mm?",
    "The average shear is 60 N/mm. What overlap carries 120 N/mm?", "The maximum in-plane shear is 60 N/mm. What overlap carries 120 N/mm?", "It is loaded by shear. What overlap carries 120 N/mm?", "What overlap carries a transverse load of 120 N/mm?"])
def test_a_shear_about_that_may_be_the_joints_is_never_passed_over(words):
    assert settled_as(words) != "design.load"


def settled_as(words):
    limits, doubt = settled([{"path": "design.load", "value": 120.0, "unit": "N/mm"}], LAP + words, {}, [])
    return "asked" if doubt else limits[0]["path"]


PULLED = ["a pull of {n}", "{n} in tension", "an axial load of {n}", "Nx = {n}"]
SHEARED = ["a shear of {n}", "{n} in shear", "a shear load of {n}", "{n} of shear", "an in-plane shear of {n}", "a shear flow of {n}", "Nxy = {n}"]
FRAMES = ["It carries {x} and {y}.", "It carries {x}. It also carries {y}.", "Loads: {x}; {y}.", "It carries {x}, and the web adds {y}."]


@pytest.mark.parametrize("frame", FRAMES)
@pytest.mark.parametrize("sheared", SHEARED)
def test_a_pull_and_a_shear_of_one_size_are_never_laid_out_for_one_alone(sheared, frame):
    """One number for two loads, and a plan that states one of them: asked, or refused where both are named plainly, never laid out in silence (the second review of the factor)."""
    for pulled in PULLED:
        for x, y in ((pulled, sheared), (sheared, pulled)):
            words = frame.format(x=x.format(n="120 N/mm"), y=y.format(n="120 N/mm")) + " What overlap do I need?"
            for own, asked in (([("load", 120)], None), ([("shear", 120)], None), ([], 120)):
                out = laid(words, own, asked, factor=True)
                assert not out.ok or out.asking, (words, own)


@pytest.mark.parametrize("words", [
    "It must hold 120 N/mm. It must hold 120 N/mm in shear too.", "Sized for tension (120 N/mm) and shear (120 N/mm).", "It carries 120 N/mm and an in-plane shear of 120 N/mm.", "From the bending comes 120 N/mm. From the torque comes 120 N/mm of shear.",
    "A pull of 120 N/mm acts with an equal shear.", "Tension is 120 N/mm; the shear has the same value.", "Tension is 120 N/mm, as is the shear.", "Its end load is 120 N/mm, its shear load too.", "Shear and tension are 120 N/mm.", "It is pulled and sheared, 120 N/mm each.",
    "It needs to survive 120 N/mm tensile, 120 N/mm shear.", "It holds 120 N/mm when pulled and 120 N/mm when sheared.", "The wind pulls at 120 N/mm. The weight shears at 120 N/mm.", "Loaded by 120 N/mm tension and by 120 N/mm transverse shear.", "Two loads of 120 N/mm, one a pull, the other a shear."])
def test_a_second_load_of_the_same_size_is_never_passed_over(words):
    for own, asked in (([("load", 120)], None), ([("shear", 120)], None), ([], 120)):
        out = laid(words + " What overlap do I need?", own, asked)
        assert not out.ok or out.asking, own


@pytest.mark.parametrize("words", [
    "The lap is pulled with 120 N/mm and there is no in-plane shear in it.", "The lap is pulled with 120 N/mm and no shear flow runs through it.", "The lap is pulled with 120 N/mm rather than sheared in its plane.", "The lap is pulled with 120 N/mm, not loaded in in-plane shear.",
    "The lap is pulled with 120 N/mm and is not subjected to in-plane shear.", "The lap is pulled with 120 N/mm and has neither shear flow nor bending.", "With no in-plane shear about, the lap is pulled with 120 N/mm.", "The pull is 120 N/mm. No in-plane shear needs to be looked at.",
    "The strap is pulled with 120 N/mm and the shear flow into the second sheet follows from that.", "The sheets of the racking system are pulled with 120 N/mm.", "The lap is pulled with 120 N/mm, so it works in shear.", "A lap in shear, pulled with 120 N/mm.", "The pull of 120 N/mm, passed on in shear, loads the second sheet.",
    "The strips are pulled with 120 N/mm. The bond carries 120 N/mm in shear.", "Tension of 120 N/mm. Shear is all the paste sees.", "Axial load of 120 N/mm on a lap shear joint.", "The end load is 120 N/mm. The skin next door carries the racking."])
def test_a_shear_denied_or_told_of_the_pull_leaves_the_pull_as_it_is(words):
    """A plan that rightly states the pull is not refused for a word of shear with no number on it, and a shear said not to be there is none."""
    for own, asked in (([("load", 120)], None), ([], 120)):
        plain = found(laid("The lap is pulled with 120 N/mm. What overlap do I need?", own, asked))["chosen"]
        assert found(laid(words + " What overlap do I need?", own, asked))["chosen"] == plain
    assert not laid(words + " What overlap do I need?", [("shear", 120)]).ok


@pytest.mark.parametrize("words", ["The glue sees in-plane shear when we pull with 120 N/mm.", "The strap is pulled with 120 N/mm, and the shear flow from one sheet to the other is the same 120 N/mm."])
def test_a_word_of_the_other_kind_asks_at_most(words):
    out = laid(words + " What overlap do I need?", [("load", 120)])
    assert "along the joint or a shear load in its plane" in out.asking
    assert found(laid(words + " What overlap do I need?", [("load", 120)], back=(out.asking, "along")))["chosen"]["overlap"]


@pytest.mark.parametrize("words", ["It isn't pulled; it carries 120 N/mm of in-plane shear.", "It carries no load except an in-plane shear of 120 N/mm.", "Its in-plane shear is not more than 120 N/mm.", "It has no shear flow other than 120 N/mm from the web.", "It is not pulled but sheared in its plane with 120 N/mm."])
def test_a_shear_beside_a_denial_is_still_one(words):
    assert found(laid(words + " What overlap do I need?", [], 120))["need"]["kind"] == "shear"
    assert not laid(words + " What overlap do I need?", [("load", 120)]).ok


@pytest.mark.parametrize(("answer", "ends"), [("along", "laid"), ("one load", "laid"), ("it is the same load", "laid"), ("both", "refused"), ("two loads", "refused"), ("a pull and a shear", "refused"), ("shear", "refused"), ("yes", "asked")])
def test_the_answer_to_one_load_or_two_leads_on(answer, ends):
    words = "It carries a pull of 120 N/mm and a shear of 120 N/mm. What overlap do I need?"
    for own, asked in (([("load", 120)], None), ([], 120)):
        first = laid(words, own, asked)
        assert first.asking == 'Is the 120 N/mm said twice one load along the joint or a shear load in its plane, or are they two loads at once? Answer "along", "shear" or "both".'
        out = laid(words, own, asked, back=(first.asking, answer))
        assert ("asked" if out.asking else "laid" if out.ok else "refused") == ends, (out.reasons, out.asking)


@pytest.mark.parametrize("words", [
    "The bond carries 120 N/mm of shear and 120 N/mm of tension.", "The adhesive sees a shear of 120 N/mm and a tension of 120 N/mm.", "The bond has to take a shear of 120 N/mm. It also has to take a pull of 120 N/mm.", "The bond holds a shear load of 120 N/mm, and it holds a pull of 120 N/mm.",
    "Shear, 120 N/mm, and tension, 120 N/mm, act on it.", "It must resist 120 N/mm from the tension and 120 N/mm from the shear.", "Shear flow (120 N/mm), pull (120 N/mm).", "The bond carries shear (120 N/mm) and tension (120 N/mm).", "The adhesive sees a shear of 120 N/mm and an end load of 120 N/mm.", "It is pulled with 120 N/mm. Do not ignore the shear flow of 120 N/mm.", "It is pulled with 120 N/mm. Never neglect the in-plane shear, which is 120 N/mm.",
    "It is pulled with 120 N/mm. The shear cannot be ignored; it is 120 N/mm in the plane."])
def test_a_shear_before_a_pull_and_one_not_to_be_ignored_are_loads_of_their_own(words):
    """The bond's own shear is the pull that gives it, unless a pull of its own number is said of the same bond (limits 1 and 2 of the third review)."""
    for own, asked in (([("load", 120)], None), ([("shear", 120)], None), ([], 120)):
        out = laid(words + " What overlap do I need?", own, asked, factor=True)
        assert not out.ok or out.asking, own


@pytest.mark.parametrize("words", [
    "The bond carries 120 N/mm in shear and the strips carry 120 N/mm in tension.", "The bond sees 120 N/mm of shear, which comes from the 120 N/mm pull.", "The glue takes 120 N/mm in shear, and that is the pull of 120 N/mm.", "Ignore in-plane shear; it is pulled with 120 N/mm.", "The in-plane shear can be neglected, the pull is 120 N/mm.",
    "The strips are pulled and the bond is sheared; it is 120 N/mm."])
def test_the_bonds_shear_beside_the_pull_of_the_sheets_is_one_load(words):
    for own, asked in (([("load", 120)], None), ([], 120)):
        assert found(laid(words + " What overlap do I need?", own, asked))["chosen"] == found(laid("The lap is pulled with 120 N/mm. What overlap do I need?", own, asked))["chosen"]


@pytest.mark.parametrize("shear", ["The adhesive carries 120 N/mm in shear", "The glue is sheared by 120 N/mm"])
@pytest.mark.parametrize("pull, two", [
    (" when the lap is pulled with 120 N/mm.", False), ("; the lap is pulled with 120 N/mm.", False), (". The joint carries a tensile load of 120 N/mm.", False), (". It is pulled with 120 N/mm.", False), (" when the sheets are pulled with 120 N/mm.", False),
    (", with the lap pulled at 120 N/mm.", False), (". The lap is also pulled with 120 N/mm.", True), (". The joint is pulled with 120 N/mm too.", True), (", and the lap is pulled with 120 N/mm as well.", True), (" plus a pull of 120 N/mm on the joint.", True), (". In addition the joint carries a tension of 120 N/mm.", True),
    (". The bond is pulled with 120 N/mm.", True), (" with a pull of 120 N/mm.", True)])
def test_a_pull_of_the_lap_is_the_one_that_shears_its_glue_unless_a_word_adds_it(shear, pull, two):
    """The "with" of "pulled with" was taken for a word that adds a load, and a pull of the lap as said of the bond, so one load was asked about as two (VR-1061)."""
    for own, asked in (([("load", 120)], None), ([], 120)):
        out = laid(shear + pull + " What overlap do I need?", own, asked)
        assert ("two loads at once" in (out.asking or "")) is two, out.asking


@pytest.mark.parametrize("run", ["the load it also has to take ", "it is ", "and with ", "shear with ", "the pull of the bond ", "in addition to that ", "a further load as well as ", "of , "])
def test_the_time_to_read_a_shear_and_a_pull_does_not_double_with_each_word(run):
    """A pattern that could match the space between two words in two ways took twice as long for each word more, and 200 characters held the server (VR-1060)."""
    from anisotropy_api.joint_load_kind import _of_the_bond_too

    start = time.process_time()
    for more in ("reaching ", ""):
        _of_the_bond_too(" of shear and " + run * 1000 + more, " of tension here.")
    laid("The bond carries 140 N/mm of shear and " + run * 12 + "reaching 140 N/mm of tension here. What overlap do I need?", (), 140)
    assert time.process_time() - start < 5


def test_no_pattern_of_the_load_shares_one_run_of_spaces_out_in_many_ways():
    """A shear, a thousand spaces and a word took 6 s, and four thousand held the server."""
    from anisotropy_api import joint_load_kind

    for name, pattern in vars(joint_load_kind).items():
        if isinstance(pattern, re.Pattern):
            start = time.process_time()
            pattern.match(" " * 4000 + "~")
            assert time.process_time() - start < 0.5, name
    start = time.process_time()
    laid("It is pulled with 140 N/mm. The shear" + " " * 1000 + "is of no concern. What overlap do I need?", (), 140)
    assert time.process_time() - start < 4
