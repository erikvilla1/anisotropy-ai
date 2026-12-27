"""A setting that is a choice and not a number goes in only where the answer says it, and every bolt carrying the same only where the message does (ADR-0248, VR-201)."""

import pytest
from anisotropy_engine import joint as joints
from anisotropy_engine.bolted import _GROUPS, bolted_kind

from anisotropy_api.direct import Answer, Direct
from anisotropy_api.direct_choices import BOLTED, BONDED, NO_CONCENTRATION, says_alike
from test_direct import BONDED as LAP
from test_direct import stated

ROWS = ("Two plates 5 mm thick and 72 mm wide are joined by 6 rows of 2 bolts of 12 mm in single shear, with holes of 12 mm. The rows are 60 mm apart. The bolts have a shear strength of 660 MPa "
        "and E = 200 GPa. Both plates have E = 70 GPa and a bearing strength of 900 MPa. The joint carries 90 kN. {}What is the margin of safety for the bolts?")
ROWS_IN = ("units mm-MPa; shear single; rows.count 6; rows.all.bolts 2; rows.all.spacing 60 mm; layout.width 72 mm; applied.force 90 kN; members.all.modulus 70 GPa; bolt.modulus 200 GPa; "
           "members.all.thickness 5 mm; members.all.bearing_strength 900 MPa; bolt.diameter 12 mm; bolt.hole_diameter 12 mm; bolt.shear_strength 660 MPa")
MARGIN = [{"quote": "What is the margin of safety for the bolts", "rows": ["s1.bolt_shear_margin"]}]
ONE = ("Two plates 5 mm thick and 100 mm wide are joined by 4 bolts of 10 mm in one row in single shear, with holes of 10 mm, 25 mm from the plates' ends. The bolts have a shear strength of 600 MPa. Both plates "
       "have a bearing strength of 900 MPa and a tension strength of 450 MPa. The joint carries 40 kN. What is the margin of safety for tension across the holes?")
ONE_IN = ("units mm-MPa; shear single; rows.count 1; rows.1.bolts 4; layout.width 100 mm; layout.edge_distance 25 mm; applied.force 40 kN; members.all.thickness 5 mm; members.all.bearing_strength 900 MPa; "
          "members.all.tension_strength 450 MPa; bolt.diameter 10 mm; bolt.hole_diameter 10 mm; bolt.shear_strength 600 MPa")


def answered(message: str, entries: str, quote: str, row: str, kind: str = "bolted_joint") -> tuple[Direct, str]:
    direct = Direct(message)
    found = direct.solve(kind, stated(entries))
    assert "rows" in found, found
    answer = direct.reply([{"quote": quote, "rows": [row]}])
    assert isinstance(answer, Answer), answer
    return direct, answer.text


def test_every_choice_the_solvers_take_is_known_here():
    """Built from the solvers' own lists, so that a choice added there fails here until it is said in the answer."""
    paths = {f"{table}.{key}" for table, keys in _GROUPS.items() if table not in ("members", "rows") for key, kind in keys.items() if isinstance(kind, tuple)}
    paths |= {f"members.{side}.{key}" for side in ("inner", "outer", "all") for key, kind in _GROUPS["members"].items() if isinstance(kind, tuple)} | {"shear", "kind"}
    assert not [key for key, kind in _GROUPS["rows"].items() if isinstance(kind, tuple)]
    assert set(BOLTED) == paths
    assert all(set(BOLTED[path]) == set(bolted_kind(path)) for path in paths)
    words = {key for table in ("adherends", "steps", "adhesives") for key, kind in joints._keys(table).items() if kind in ("face", "criterion")}
    assert words == {"plies_dropped_at"} and joints.CHECK_KEYS["criterion"] == "criterion"
    assert set(BONDED) == {"middle", "doubler", "check.criterion", "axis.from", "adherends.load_in.plies_dropped_at", "adherends.load_out.plies_dropped_at"}
    assert set(BONDED["check.criterion"]) == set(joints.JOINT_CRITERIA) and set(BONDED["middle"]) == set(joints.MIDDLES) and set(BONDED["doubler"]) == {joints.DOUBLER}
    assert set(BONDED["axis.from"]) == set(joints.AXIS_ENDS) and set(BONDED["adherends.load_in.plies_dropped_at"]) == set(joints.DROPPED_AT)


@pytest.mark.parametrize("words", ["", "Do not take the rows as sharing the load equally. ", "The rows share the load by their stiffness. ", "The first row carries the most. ", "The bolts in each row share the load equally. ",
                                   "The rows are equally spaced and carry the load. ", "Do the bolts share the load equally? ", "The bolts of a row carry the same load. ", "The rows do not carry equal loads. "])
def test_every_bolt_alike_is_refused_where_the_message_does_not_say_it(words):
    refused = Direct(ROWS.format(words)).solve("bolted_joint", stated(ROWS_IN + "; stiffness.method equal"))
    assert "rows" not in refused and "carry the same load" in refused["refused"][0]
    direct, text = answered(ROWS.format(words), ROWS_IN, MARGIN[0]["quote"], "s1.bolt_shear_margin")
    assert direct.rows["s1.bolt_shear_margin"].value == pytest.approx(4.535, abs=2e-3) and "carry the same" not in text


@pytest.mark.parametrize("words", ["The bolts share the load equally. ", "Assume all the bolts carry the same load. ", "The load is shared equally between the rows. ", "The 90 kN is divided evenly among all 12 bolts. "])
def test_every_bolt_alike_goes_in_where_the_message_says_it_and_the_answer_does_too(words):
    direct, text = answered(ROWS.format(words), ROWS_IN + "; stiffness.method equal", MARGIN[0]["quote"], "s1.bolt_shear_margin")
    assert direct.rows["s1.bolt_shear_margin"].value == pytest.approx(660 * 113.0973 * 12 / 90000 - 1, rel=1e-4)
    assert "all 12 bolts together, each bolt taken to carry the same." in text


@pytest.mark.parametrize(("words", "said"), [("The joint carries 90 kN with 6 equally spaced rows of bolts.", False), ("The bolts carry 90 kN and the plates take the same load.", False), ("The bolts have the same diameter and carry 90 kN.", False),
                                             ("The bolts carry the same load as in the last test.", False), ("I am not sure whether the rows share the load equally.", False), ("Equal load sharing between the bolts is assumed.", True),
                                             ("Is it safe, assuming the bolts share the load equally?", True), ("The bolts share the load equally. The rows do not share it by stiffness.", False), ("The rivets are evenly loaded.", True), ("Each row takes an equal share.", True)])
def test_what_says_that_the_bolts_carry_the_same(words, said):
    assert says_alike(words) is said


def test_a_result_with_no_stress_concentration_counted_says_so_on_its_line():
    quote = "What is the margin of safety for tension across the holes"
    usual, plain = answered(ONE, ONE_IN, quote, "s1.net_section_inner_margin")
    bare, text = answered(ONE, ONE_IN + "; concentration.method none", quote, "s1.net_section_inner_margin")
    assert usual.rows["s1.net_section_inner_margin"].value < bare.rows["s1.net_section_inner_margin"].value == pytest.approx(450 * (100 - 40) * 5 / 40000 - 1)
    assert NO_CONCENTRATION in next(line for line in text.split("\n") if line.startswith("Margin of safety")) and NO_CONCENTRATION not in plain
    assert NO_CONCENTRATION in bare.rows["s1.first_total"].name and "method none" not in text


@pytest.mark.parametrize("path", ["stiffness.method half_joint", "stiffness.method whole_joint", "stiffness.constants riveted_metal", "stiffness.constants bolted_composite", "concentration.method width_only", "kind patch", "members.all.material composite", "members.inner.material metal"])
def test_a_choice_that_can_move_a_number_is_said_in_the_text(path):
    message, entries = ROWS.format("The plates are metal. "), ROWS_IN
    if "half" in path:
        message, entries = message.replace("single", "double"), entries.replace("shear single", "shear double")
    key, _, value = path.partition(" ")
    _, text = answered(message, f"{entries}; {path}", MARGIN[0]["quote"], "s1.bolt_shear_margin")
    assert BOLTED[key][value] in text


def test_a_stiffness_matrix_and_the_place_measured_from_move_no_result():
    results = []
    for more in ("", "; stiffness.held first_inner", "; kind joint"):
        direct = Direct(ROWS.format(""))
        direct.solve("bolted_joint", stated(ROWS_IN + more))
        results.append({key: row.value for key, row in direct.rows.items()})
    assert results[0] == results[1] == results[2]


def test_a_double_lap_is_worked_only_where_the_message_names_it():
    message = ("Two aluminium straps, each 30 mm wide and 2 mm thick, overlap by 25 mm and are bonded with a 0.2 mm film whose shear modulus is 900 MPa and strength 40 MPa; aluminium E = 70 GPa. The joint carries 6 kN. "
               "What is the peak shear stress in the adhesive?")
    asked = Direct(message).solve("bonded_joint", stated("middle load_in; " + LAP))
    assert "rows" not in asked and "whether one bond" in asked["needs"]
    _, text = answered(message.replace("and are bonded", "in a double lap and are bonded"), "middle load_in; " + LAP, "What is the peak shear stress in the adhesive", "s1.peak_shear", "bonded_joint")
    assert "Worked as a double lap" in text and "both bonds together" in text


STRAPS = ("Two aluminium straps, each 30 mm wide and 2 mm thick, overlap by 25 mm and are bonded with a 0.2 mm film whose shear modulus is 900 MPa and strength 40 MPa; aluminium E = 70 GPa. The joint carries 6 kN. {}"
          "What is the peak shear stress in the adhesive?")
ONE_BOND = "one bond between the two parts, as in a single lap"


@pytest.mark.parametrize("more", ["", "It is a lap joint. ", "The strength is from single-lap shear tests. ", "It is not a double lap. ", "Each strap is a single piece. ", "Both faces are grit blasted. "])
def test_a_lap_named_neither_is_worked_as_one_bond_and_the_answer_says_so(more):
    named, said = answered(STRAPS.format("The joint is a single lap. "), LAP, "What is the peak shear stress in the adhesive", "s1.peak_shear", "bonded_joint")
    direct, text = answered(STRAPS.format(more), LAP, "What is the peak shear stress in the adhesive", "s1.peak_shear", "bonded_joint")
    assert direct.rows["s1.peak_shear"].value == named.rows["s1.peak_shear"].value
    assert ONE_BOND in text and "Counted as one bond, a single lap. If two bonds share the load" in text and ONE_BOND not in said


@pytest.mark.parametrize("more", ["It is a lap joint. A double lap is for the next bay. ", "It is a single lap, and the next one a double lap. ", "It is a single or double lap. ", "It is not a single lap. "])
def test_a_lap_spoken_of_as_both_or_denied_to_be_a_single_one_is_asked_about_in_the_solver(more):
    asked = Direct(STRAPS.format(more)).solve("bonded_joint", stated(LAP))
    assert "rows" not in asked and "whether one bond" in asked["needs"]


def test_a_value_the_solver_lacks_is_asked_for_without_the_number_of_bonds():
    without = "; ".join(one for one in LAP.split("; ") if not one.startswith("steps.1.length"))
    message = STRAPS.replace("overlap by 25 mm and are", "are")
    assert "whether one bond" not in Direct(message.format("")).solve("bonded_joint", stated(without))["needs"]
    assert "whether one bond" in Direct(message.format("It is a single or double lap. ")).solve("bonded_joint", stated(without))["needs"]


def test_a_strength_left_out_stands_on_the_line_of_the_load_it_could_lower():
    message = "Two plates 10 mm thick are joined by 4 rivets in one row in single shear. {}The rivets are 6 mm in diameter. The plates have a bearing strength of 600 MPa. What load can the joint carry?"
    entries = "units mm-MPa; shear single; rows.count 1; rows.all.bolts 4; members.all.thickness 10 mm; members.all.bearing_strength 600 MPa; bolt.diameter 6 mm"
    direct, text = answered(message.format(""), entries, "What load can the joint carry", "s1.first_total")
    line = next(one for one in text.split("\n") if one.startswith("Load at which"))
    assert direct.rows["s1.first_total"].value == pytest.approx(144000) and "the bolts' shear is not checked, as their shear strength is not stated" in line
    direct, text = answered(message.format("The rivets have a shear strength of 200 MPa. "), entries + "; bolt.shear_strength 200 MPa", "What load can the joint carry", "s1.first_total")
    assert direct.rows["s1.first_total"].value == pytest.approx(22619, abs=1) and "not stated" not in next(one for one in text.split("\n") if one.startswith("Load at which"))


def test_a_count_from_a_load_with_a_strength_left_out_says_it_may_be_more():
    message = "Two plates 10 mm thick are joined by rivets in single shear. The rivets are 6 mm in diameter. The plates have a bearing strength of 600 MPa. How many rivets are needed to carry 100 kN?"
    direct = Direct(message)
    found = direct.solve("bolted_joint", stated("units mm-MPa; shear single; members.all.thickness 10 mm; members.all.bearing_strength 600 MPa; bolt.diameter 6 mm; applied.force 100 kN"))
    assert "rows" in found, found
    made = direct.step("count", {"needed": "100 kN", "each": "s1.least_per_bolt"})
    assert "rows" in made, made
    text = direct.reply([{"quote": "How many rivets are needed to carry 100 kN", "rows": ["s2.count"]}]).text
    line = next(one for one in text.split("\n") if one.startswith("Number needed, at least"))
    assert "the bolts' shear is not checked, as their shear strength is not stated" in line and line.endswith(": 3")
