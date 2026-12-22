"""A layup step's angles counted from x are turned into the page's count from y, the length, and the step says so (ADR-0088 amendment
13), as the chat's rows are (amendment 9). Every statement here is made up for the test."""

from __future__ import annotations

from anisotropy_api import planner
from test_planner import COUPON, PLATE, step


def layup_plan(sentence: str, layup: str, content=PLATE):
    plan = {"steps": [step("layup", layup, value=layup), step("run", "solve it")], "question": None, "unread": []}
    return planner.check_plan(plan, sentence, content)


def test_a_layup_with_zero_along_x_is_turned_and_says_so():
    sentence = "Lay the panel up as [0/45/-45/90]s with 0 along x and solve it."
    checked = layup_plan(sentence, "[0/45/-45/90]s")
    assert checked.ok, checked.reasons
    first = checked.steps[0]
    assert first["change"] == {"action": "layup", "value": "[90/-45/45/0]s"}
    assert first["derived"] == "[0/45/-45/90]s counted from x is [90/-45/45/0]s counted from y, as this page counts"
    assert first["line"].endswith("(" + first["derived"] + ")")


def test_angles_from_the_x_axis_are_turned_on_a_coupon_too():
    checked = layup_plan("A [30/-30]2s coupon, angles from the x axis; solve it.", "[30/-30]2s", COUPON)
    assert checked.ok, checked.reasons
    assert checked.steps[0]["change"]["value"] == "[-60/60/-60/60]s"  # the repeat written out


def test_a_layup_counted_from_the_length_or_named_from_no_axis_is_kept_as_written():
    for sentence in ("Lay the panel up as [0/90]s with 0 along the length and solve it.", "Lay the panel up as [0/90]s and solve it."):
        checked = layup_plan(sentence, "[0/90]s")
        assert checked.ok, checked.reasons
        assert checked.steps[0]["change"] == {"action": "layup", "value": "[0/90]s"} and "derived" not in checked.steps[0]


def test_a_plate_plan_says_where_it_takes_zero_when_the_sentence_does_not():
    """ADR-0088 amendment 24: said once, at the first angles, on a plate; a sentence that names the direction, and a coupon, need no such line."""
    silent = layup_plan("Lay the panel up as [0/90]s and solve it.", "[0/90]s")
    assert silent.steps[0]["line"].endswith("(0° is taken along y, the length: the sentence does not say where it points)")
    for sentence, content in (("Lay the panel up as [0/90]s with 0 along the length and solve it.", PLATE),
                              ("Lay the panel up as [0/90]s with 0 along x and solve it.", PLATE), ("Lay the coupon up as [0/90]s and solve it.", COUPON)):
        checked = layup_plan(sentence, "[0/90]s", content)
        assert checked.ok, checked.reasons
        assert "is taken along" not in checked.steps[0]["line"], sentence
    said = "Set ply 2 to 30 degrees and ply 3 to 60 degrees"
    plies = planner.check_plan({"steps": [step("stack", "Set ply 2 to 30 degrees", key="ply_2", value="30"), step("stack", "ply 3 to 60 degrees", key="ply_3", value="60")],
                                "question": None, "unread": []}, said, PLATE)
    assert plies.ok, plies.reasons
    assert ["is taken along" in s["line"] for s in plies.steps] == [True, False]


def test_a_layup_counted_from_both_axes_is_refused():
    checked = layup_plan("Lay the panel up as [0/90]s with 0 along x; angles from the y axis are also fine. Solve it.", "[0/90]s")
    assert not checked.ok
    assert any("from x and from y" in r for r in checked.reasons)


def test_a_ply_named_by_its_angle_in_an_answer_is_named_in_the_pages_count_when_the_sentence_counts_from_x():
    """ADR-0088 amendment 14: the reader of the result counts ply angles from y, so an answer step's ply named by an angle counted from x
    is turned, the angle as written kept beside it; a sentence counting from y, or naming no axis, keeps the question as written."""
    sentence = ("Lay the panel up as [0/45/-45/90]s with 0 along x and solve it; "
                "report the shear in the lower 45 ply and the stress across the fibres in the 90° plies.")
    plan = {"steps": [step("layup", "[0/45/-45/90]s", value="[0/45/-45/90]s"), step("run", "solve it"),
                      step("answer", "report the shear in the lower 45 ply", question="What is the shear in the lower 45 ply?"),
                      step("answer", "the stress across the fibres in the 90° plies",
                           question="What is the stress across the fibres in the 90° plies at the centre?")],
            "question": None, "unread": []}
    checked = planner.check_plan(plan, sentence, PLATE)
    assert checked.ok, checked.reasons
    asked = [s["question"] for s in checked.steps if s["tool"] == "answer"]
    assert asked == ["What is the shear in the lower -45 ply (45 counted from x)?",
                     "What is the stress across the fibres in the 0° plies (90 counted from x) at the centre?"]
    for kept in ("Lay the panel up as [0/45/-45/90]s with 0 along the length and solve it; report the shear in the lower 45 ply.",
                 "Lay the panel up as [0/45/-45/90]s and solve it; report the shear in the lower 45 ply."):
        plan_y = {**plan, "steps": plan["steps"][:3]}
        checked = planner.check_plan(plan_y, kept, PLATE)
        assert checked.ok, checked.reasons
        assert [s["question"] for s in checked.steps if s["tool"] == "answer"] == ["What is the shear in the lower 45 ply?"]
    assert planner.turned_ply_angles("ply 3 and the 2 mm layer at 30 kPa") == "ply 3 and the 2 mm layer at 30 kPa"
    # a number that is no angle of the sentence's layup counts plies and stays
    assert planner.turned_ply_angles("the outer 2 plies and the 90 plies", planner.layup_angles("[0/90]2s with 0 along x")) == \
        "the outer 2 plies and the 0 plies (90 counted from x)"


def pulled(sentence: str, edge: str, value: str = "[0/90/90/0]", content=PLATE) -> str:
    """The layup a plan enters for a plate pulled on one edge."""
    where = sentence[sentence.lower().index("pull the"):].rstrip(".")
    plan = {"steps": [step("layup", value, value=value), step("force", where, region=edge, sense="tension", value="2", unit="kN")],
            "question": None, "unread": []}
    checked = planner.check_plan(plan, sentence, content)
    assert checked.ok, checked.reasons
    return checked.steps[0]["change"]["value"]


def test_a_layup_counted_from_the_load_follows_the_edge_the_load_pulls():
    """ADR-0088 amendment 22: a plate's load runs across it as well as along it, so 0 degrees along the load is x where x is pulled."""
    for said in ("0° along the load", "0 degrees along the applied load", "the 0° plies along the pull", "0° in the loading direction"):
        assert pulled(f"Use the layup [0/90/90/0] with {said}. Pull the right edge with 2 kN along x.", "Edge-Right") == "[90/0/0/90]", said
        assert pulled(f"Use the layup [0/90/90/0] with {said}. Pull the top edge with 2 kN along y.", "Edge-Top") == "[0/90/90/0]", said


def test_a_layup_written_in_two_ways_is_planned_as_one_case():
    checked = layup_plan("Lay it up as [0/90]s, that is [0/90/90/0], and solve it.", "[0/90]s")
    assert checked.ok, checked.reasons
    assert checked.cases == []
