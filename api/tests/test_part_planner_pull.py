"""A part pulled to failure, planned from words (ADR-0171 amendment 31): a move step states a support that moves its edges a set
distance, a progressive step follows the plies to failure in place of the solve, and the fracture energies the sentence writes are
read by fixed patterns, never by the model. Sentences and values made up here, on the bank's made-up panel."""

from __future__ import annotations

import copy

import pytest
from test_part_planner import checked, plan, step

from anisotropy_api import part_planner as pp

LAYUP = "Lay up IM7/8552 [0/45/-45/90]s on all walls"
PULL = "grip the end at x = 200 and pull it 4 mm along x"
ASK = "find the peak load and the load-displacement curve"
TAPE = ("a carbon tape with E1 = 21 Msi, E2 = 1.4 Msi, G12 = 0.8 Msi, nu12 = 0.3, F1t = 350 ksi, F1c = 200 ksi, F2t = 7 ksi, "
        "F2c = 30 ksi and F6 = 12 ksi")
TAPE_VALUES = [{"what": what, "text": text} for what, text in (
    ("E1", "E1 = 21 Msi"), ("E2", "E2 = 1.4 Msi"), ("G12", "G12 = 0.8 Msi"), ("nu12", "nu12 = 0.3"), ("F1t", "F1t = 350 ksi"),
    ("F1c", "F1c = 200 ksi"), ("F2t", "F2t = 7 ksi"), ("F2c", "F2c = 30 ksi"), ("F6", "F6 = 12 ksi"))]
ENERGIES = "Its fracture energies are Gft = 480 lbf/in, Gfc = 480 lbf/in, Gmt = 1.6 lbf/in and Gmc = 1.6 lbf/in."
LBF_IN = 4.4482216152605 / 0.0254 / 1000  # 1 lbf/in in kJ/m^2


def pulled(move: dict | None = None, pull: str = PULL, ask: str = ASK):
    sentence = f"{LAYUP}, clamp the end at x = 0, {pull}, and {ask}"
    given = {"edges": ["end-x-high"], "holds": "clamped", "value": "4", "unit": "mm", "direction": "+x"} | (move or {})
    return checked(plan(step("layup", LAYUP, walls=["all"], material="im7-8552", layup="[0/45/-45/90]s"),
                        step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped"),
                        step("move", pull, **given), step("progressive", ask)), sentence)


def in_inches(more: str = ENERGIES, move: dict | None = None, grip: str = "clamp the end at x = 200 and pull it 0.12 in along x", unread=()):
    asked = "What is the peak load and when does the first damage begin?"
    sentence = (f"The panel is {TAPE}. Lay up [0/45/-45/90]s of it on all walls, each ply 0.006 in thick, clamp the end at x = 0, "
                f"{grip}. {more} {asked}")
    given = {"edges": ["end-x-high"], "holds": "clamped", "value": "0.12", "unit": "in", "direction": "+x"} | (move or {})
    return checked(plan(step("material", TAPE, quantities=TAPE_VALUES),
                        step("layup", "Lay up [0/45/-45/90]s of it on all walls, each ply 0.006 in thick", walls=["all"], material="stated",
                             layup="[0/45/-45/90]s", value="0.006", unit="in"),
                        step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped"),
                        step("move", grip, **given), step("progressive", "What is the peak load"),
                        step("answer", asked, question=asked), unread=unread), sentence)


def test_a_grip_that_pulls_an_end_is_a_support_that_moves_and_the_plies_are_followed_to_failure_in_place_of_the_solve():
    out = pulled()
    assert out.ok and out.question is None, out.reasons
    assert [s["tool"] for s in out.steps] == ["layup", "hold", "move", "check", "solve"]
    move, solve = out.steps[2], out.steps[4]
    assert move["change"] | {"effect": None} == {"action": "move", "on": [{"wall": "W1", "edge": "E2"}], "holds": "clamped",
                                                 "moves_mm": [4.0, 0.0, 0.0], "written": "4 mm", "effect": None}
    assert move["line"] == ("A move of 4 mm pulling (+x) on the end at x = 200 mm: 1 edge of W1, clamped beside it: every other "
                            "translation and every turn held there")
    # the page sends the setup with what the step adds; a library material with published energies needs none stated
    assert solve["analysis"] == "progressive" and solve["progressive"] == {"setup": {"analysis": "progressive", "law": "crack band"},
                                                                          "shown_in": None}
    assert solve["line"].startswith("Pull the part to failure by its support that moves: the force against the move from rest")
    assert "on three meshes to say whether the largest force has settled. Each ply fails by Hashin's modes and softens" in solve["line"]
    assert "the library's published energies for its material" in solve["line"] and "no delamination between plies" in solve["line"]
    made, _ = pp.change_part_setup({"schema": "anisotropy.part-setup.v1"}, [s["change"] for s in out.steps[:3]])
    assert made["supports"][1] == {"id": "S2", "on": [{"wall": "W1", "edge": "E2"}], "holds": "clamped", "moves_mm": [4.0, 0.0, 0.0]}
    assert "loads" not in made or made["loads"] == []


def test_the_model_is_shown_a_support_that_moves_and_the_two_steps_by_their_words():
    out = pulled()
    made, _ = pp.change_part_setup({"schema": "anisotropy.part-setup.v1"}, [s["change"] for s in out.steps[:3]])
    assert pp._setup_view(made)["supports"][1]["moves_mm"] == [4.0, 0.0, 0.0]
    assert "moves_mm" not in pp._setup_view(made)["supports"][0]
    assert "move" in pp.TOOLS and "progressive" in pp.RUNS and pp.TOOLS.index("move") == pp.TOOLS.index("hold") + 1
    assert "copy them in no step" in pp.TOOL_WORDS["progressive"][0] and set(pp.TOOL_WORDS["move"][1]) == {
        "edges", "walls", "holds", "freedoms", "value", "unit", "direction"}


@pytest.mark.parametrize(("move", "pull", "reason"), [
    ({"direction": "-x"}, PULL, "step 3: the sentence pulls on the end, and the step's move points along -x"),
    ({"value": "5"}, PULL, "step 3: 5 is not a number the sentence writes"),
    ({"unit": "in"}, PULL, "step 3: the sentence writes 4 mm, and the step gives it in in"),
    ({"unit": None}, PULL, "step 3: the sentence writes 4 mm, and the step gives it with no unit"),
    ({"holds": "simply supported"}, PULL, "step 3: edges moved a set distance are clamped, pinned or held in chosen freedoms"),
    ({"holds": "pinned"}, PULL, "step 3: the sentence does not say the moved edges are pinned"),
    ({"holds": "held", "freedoms": ["y"]}, PULL, "step 3: the edges move along x, so the support holds x: its freedoms name it"),
    ({"holds": "held", "freedoms": ["x", "y"]}, PULL, "step 3: the words do not say which other freedoms the moved edges are held in"),
    ({}, "clamp the end at x = 200 and hold it 4 mm from the wall along x", "step 3: the sentence moves no edge a set distance"),
    ({}, "clamp the end at x = 200 and pull it 4 mm along x, free to narrow",
     "step 3: the words leave the moved edges free to narrow or to slide, and a clamp holds every translation"),
    ({"edges": ["hole-W1-H1"]}, PULL, None),
])
def test_a_move_is_the_sentences_own_in_its_distance_its_unit_its_direction_and_how_its_edges_are_held(move, pull, reason):
    out = pulled(move, pull)
    assert not out.ok and out.steps == [], out.steps
    if reason is not None:
        assert any(r.startswith(reason) for r in out.reasons), out.reasons


def test_an_end_only_moved_or_left_free_to_narrow_is_held_along_its_move_alone():
    out = pulled({"holds": "held", "freedoms": ["x"]}, "pull the end at x = 200 by 4 mm along x, free to narrow")
    assert out.ok, out.reasons
    assert out.steps[2]["change"]["holds"] == "held" and out.steps[2]["change"]["freedoms"] == ["x"]
    assert out.steps[2]["line"].endswith("held along x alone; free along y and z and to turn about x, y and z")
    assert pulled({"holds": "held", "freedoms": ["x"]}, "displace the end at x = 200 by 4 mm along x").ok
    pushed = pulled({"direction": "-x"}, "clamp the end at x = 200 and push it 4 mm along x")
    assert pushed.ok and pushed.steps[2]["change"]["moves_mm"] == [-4.0, 0.0, 0.0] and "pushing (-x)" in pushed.steps[2]["line"]


def test_a_progressive_step_stands_on_the_sentences_own_words_for_a_failure_past_the_first_ply():
    out = pulled(ask="solve")
    assert not out.ok and "step 4: the sentence asks for no failure past the first ply" in out.reasons[0]
    for words in ("its ultimate load", "the peak force", "progressive failure", "pull it to final failure", "the force-displacement curve",
                  "the load versus displacement", "pull it until it breaks", "its damage evolution", "the maximum load"):
        assert pp.PROGRESSIVE_ASKED.search(words), words
    for words in ("the load at which the first ply fails", "its failure load", "the strength ratio", "how far the end moves under load"):
        assert not pp.PROGRESSIVE_ASKED.search(words), words


def test_energies_written_in_pounds_per_inch_are_read_by_the_server_converted_and_given_to_the_plies_material():
    out = in_inches(unread=[{"quote": ENERGIES, "reason": "not_offered"}])
    assert out.ok and out.question is None, out.reasons
    assert out.unread == [], "what the server read itself is not listed as not read"
    assert [s["tool"] for s in out.steps] == ["material", "layup", "hold", "move", "check", "solve", "answer"]
    assert out.steps[3]["change"]["moves_mm"] == [pytest.approx(3.048), 0.0, 0.0] and out.steps[3]["change"]["written"] == "0.12 in"
    assert out.steps[3]["line"].startswith("A move of 0.12 in (3.048 mm) pulling (+x) on the end at x = 200 mm")
    follows = out.steps[5]["progressive"]
    assert follows["shown_in"] == {"force": "lbf", "length": "in"}
    assert follows["setup"]["law"] == "crack band" and len(follows["setup"]["fracture_energies"]) == 1
    stated = follows["setup"]["fracture_energies"][0]
    assert stated["material"] == "M1"
    assert stated["fibre_tension_kj_m2"] == stated["fibre_compression_kj_m2"] == pytest.approx(480 * LBF_IN, rel=1e-12)
    assert stated["matrix_mode_one_kj_m2"] == stated["matrix_mode_two_kj_m2"] == pytest.approx(1.6 * LBF_IN, rel=1e-12)
    line = out.steps[5]["line"]
    assert "; forces also in lbf and moves in inches. " in line
    assert "as the sentence writes them: fibre tension 480 lbf/in (84.0609 kJ/m^2), fibre compression 480 lbf/in (84.0609 kJ/m^2)" in line
    assert "matrix tension (mode I) 1.6 lbf/in (0.280203 kJ/m^2), matrix shear (mode II) 1.6 lbf/in (0.280203 kJ/m^2)" in line


def test_a_pull_of_a_material_with_no_energies_known_asks_for_them_once_in_the_servers_words_and_keeps_the_steps_read():
    out = in_inches("")
    assert out.ok and [s["tool"] for s in out.steps] == ["material", "layup", "hold", "move"]
    assert out.question == ("Following the plies to failure softens each ply by its fracture energies, and none are known for the stated "
                            "ply material. What are its four fracture energies, each with its unit (kJ/m^2, J/m^2, N/mm or lbf/in): "
                            "fibre tension, fibre compression, matrix tension (mode I) and matrix shear (mode II)?")
    some = in_inches("Its fracture energies are Gft = 480 lbf/in and Gfc = 480 lbf/in.")
    assert some.question == ("The sentence gives the fracture energy of fibre tension and fibre compression and not of matrix tension "
                             "(mode I) and matrix shear (mode II): a ply softens by all four. What are they, with their unit (kJ/m^2, "
                             "J/m^2, N/mm or lbf/in)?")
    twice = in_inches(ENERGIES + " Take Gft = 600 lbf/in.")
    assert twice.question.startswith("The sentence writes the fibre tension fracture energy more than once, with different values: which")


@pytest.mark.parametrize(("written", "read"), [
    ("Gft = 81.5 kJ/m^2, Gfc = 106.3 kJ/m², GIc = 0.2774 N/mm and GIIc = 0.7879 N/mm", (81.5, 106.3, 0.2774, 0.7879)),
    ("fracture energies: fibre tension 80, fibre compression 100, matrix tension 0.3 and matrix shear 0.8 kJ/m^2", (80.0, 100.0, 0.3, 0.8)),
    ("G_ft 90 N/mm; G_fc 110 N/mm; mode I fracture toughness 280 J/m2; mode II fracture toughness 790 J/m^2", (90.0, 110.0, 0.28, 0.79)),
    ("longitudinal tensile fracture energy of 92 kJ/m2, longitudinal compressive fracture energy of 80 kJ/m2, transverse tensile "
     "fracture energy of 0.25 kJ/m2 and transverse shear fracture energy of 0.75 kJ/m2", (92.0, 80.0, 0.25, 0.75)),
    ("G1t = 500 lb/in, G1c = 450 lb/in, G2t = 1.5 in-lbf/in^2, G2c = 4 in·lb/in²", (500 * LBF_IN, 450 * LBF_IN, 1.5 * LBF_IN, 4 * LBF_IN)),
    ("GIIc = 0.79 N/mm, which is a mode II fracture toughness of 790 J/m^2", (None, None, None, 0.79)),
    # said once for more than one way of failing (ADR-0171 amendment 32)
    ("fracture energies 480 lbf/in for the fibre in tension and in compression and 1.6 lbf/in for the matrix in tension and in compression",
     (480 * LBF_IN, 480 * LBF_IN, 1.6 * LBF_IN, 1.6 * LBF_IN)),
    ("fibre tension and compression 90 kJ/m2, matrix tension and compression 0.4 kJ/m2", (90.0, 90.0, 0.4, 0.4)),
    ("fiber fracture energy 90 N/mm in both tension and compression, matrix fracture energy 0.4 N/mm in both tension and compression", (90.0, 90.0, 0.4, 0.4)),
    ("fracture energies of 90 and 70 kJ/m2 for the fibre in tension and compression and 0.3 and 0.9 kJ/m2 for the matrix in tension and shear",
     (90.0, 70.0, 0.3, 0.9)),
    ("90 kJ/m2 in fibre tension, 70 kJ/m2 in fibre compression, 0.3 kJ/m2 in matrix tension and 0.9 kJ/m2 in matrix compression", (90.0, 70.0, 0.3, 0.9)),
    ("the fibre has 90 kJ/m^2 in tension and 70 kJ/m^2 in compression; the matrix has 300 J/m^2 in tension and 900 J/m^2 in compression",
     (90.0, 70.0, 0.3, 0.9)),
    ("fibre tension 90 kJ/m2, fibre compression 70 kJ/m2, matrix tension 300 J/m2, matrix compression 900 J/m2", (90.0, 70.0, 0.3, 0.9)),
])
def test_the_four_energies_are_read_by_their_labels_with_a_unit_of_their_own_or_of_their_list(written, read):
    found, reasons = pp.stated_energies(written)
    assert not reasons
    assert [found[key][2] if key in found else None for key in pp.ENERGY_LABELS] == [None if v is None else pytest.approx(v, rel=1e-9) for v in read]


@pytest.mark.parametrize("written", [
    "G12 = 5.3 GPa and G13 = 5.3 GPa", "longitudinal tensile strength 2326 MPa, transverse tensile strength 62 MPa", "F1t = 2326 MPa",
    "Gft = 81.5 with no unit", "the fibre tension is 2 kN and the matrix shear is 3 kN", "mode 1 at 12 Hz and mode 2 at 31 Hz",
    "a shear of 80 lbf/in^2 and G1c = 100 psi", "strengths of 2300 and 1400 MPa for the fibre in tension and compression",
    "the fibre tension and compression strengths are 2300 and 1400 MPa",
    "pull it at 100 N/mm for the fibre in tension", "100 N/mm of matrix compression on the end"])
def test_a_modulus_a_strength_or_a_number_with_no_energys_unit_is_no_fracture_energy(written):
    assert pp.stated_energies(written) == ({}, [])


def test_loads_raised_to_the_ultimate_load_take_the_ply_discount_unless_the_sentence_asks_the_plies_softened():
    def raised(ask: str):
        sentence = f"Lay up IM7/8552 [0/90]2s on all walls, clamp the end at x = 0, pull the end at x = 200 with 2 kN and {ask}"
        return checked(plan(step("layup", "Lay up IM7/8552 [0/90]2s on all walls", walls=["all"], material="im7-8552", layup="[0/90]2s"),
                            step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped"),
                            step("force", "pull the end at x = 200 with 2 kN", edges=["end-x-high"], value="2", unit="kN", direction="+x"),
                            step("progressive", ask)), sentence)

    out = raised("find the ultimate load")
    assert out.ok and out.steps[-1]["progressive"] == {"setup": {"analysis": "progressive"}, "shown_in": None}, out.reasons
    assert out.steps[-1]["line"].startswith("Raise the loads until the part can carry no more: the factor on them at the first ply")
    assert "is discounted where it failed (a ply discount), so the ultimate load can hang on the element size" in out.steps[-1]["line"]
    soft = raised("find the ultimate load with the plies softened by their fracture energies")
    assert soft.ok and soft.steps[-1]["progressive"]["setup"] == {"analysis": "progressive", "law": "crack band"}
    assert "softens by its fracture energy over its element's size (a crack band)" in soft.steps[-1]["line"]


def test_a_force_beside_a_move_is_asked_back_in_the_checks_words_and_a_plan_follows_the_part_to_failure_once():
    sentence = f"{LAYUP}, clamp the end at x = 0, {PULL}, pull the end at x = 200 with 2 kN along x as well, and {ASK}"
    raw = plan(step("layup", LAYUP, walls=["all"], material="im7-8552", layup="[0/45/-45/90]s"),
               step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped"),
               step("move", PULL, edges=["end-x-high"], holds="clamped", value="4", unit="mm", direction="+x"),
               step("force", "pull the end at x = 200 with 2 kN along x as well", edges=["end-x-high"], value="2", unit="kN", direction="+x"),
               step("progressive", ASK))
    out = checked(raw, sentence)
    assert out.ok and out.question.startswith("The setup is not ready to follow its plies to failure: a progressive failure analysis "
                                              "raises the loads, or the moves of the supports that move, not both together")
    again = copy.deepcopy(raw)
    again["steps"].append(step("solve", ASK))
    twice = checked(again, sentence)
    assert not twice.ok and "a progressive step solves the part and then follows its plies to failure" in twice.reasons[0]


# --------------------------------------------------------------- a ply's constants as engineers write them (ADR-0171 amendment 33)

MODULI = "E1 = 125 GPa, E2 = 8 GPa, G12 = 4.5 GPa, nu12 = 0.33"
FIVE = ("F1t", "F1c", "F2t", "F2c", "F6")
MADE_UP = dict(zip(FIVE, (1900.0, 1150.0, 52.0, 185.0, 81.0)))


def read_strengths(written: str, copies: tuple[str, ...]):
    """The strengths a material step reads from its copies of a sentence, or why it reads none."""
    given = [{"what": what, "text": text} for what, text in zip(("E1", "E2", "G12", "nu12"), MODULI.split(", "))]
    given += [{"what": what, "text": text} for what, text in zip(FIVE, copies)]
    out = pp._material({"quantities": given}, f"A tape with {MODULI}. {written}", pp.Typed())
    return (out.change or {}).get("material", {}).get("strengths_MPa"), out.reasons


@pytest.mark.parametrize(("written", "copies"), [
    ("Strengths 1900 MPa fibre tension, 1150 MPa fibre compression, 52 MPa matrix tension, 185 MPa matrix compression, 81 MPa in-plane shear.",
     ("1900 MPa fibre tension", "1150 MPa fibre compression", "52 MPa matrix tension", "185 MPa matrix compression", "81 MPa in-plane shear")),
    ("1.9 GPa for fibre tension, 1.15 GPa for fibre compression, 52 MPa for matrix tension, 185 MPa for matrix compression, 81 MPa in shear",
     ("1.9 GPa for fibre tension", "1.15 GPa for fibre compression", "52 MPa for matrix tension", "185 MPa for matrix compression", "81 MPa in shear")),
    ("Strengths in MPa: Xt 1900, Xc 1150, Yt 52, Yc 185, S 81. Plies 0.2 mm.", ("Xt 1900", "Xc 1150", "Yt 52", "Yc 185", "S 81")),
    ("Strengths (MPa): 1900 fibre tension, 1150 fibre compression, 52 matrix tension, 185 matrix compression, 81 shear.",
     ("1900 fibre tension", "1150 fibre compression", "52 matrix tension", "185 matrix compression", "81 shear")),
    ("Xt = 1900, Xc = 1150, Yt = 52, Yc = 185, S12 = 81, all in MPa.", ("Xt = 1900", "Xc = 1150", "Yt = 52", "Yc = 185", "S12 = 81")),
    ("Longitudinal tensile strength (Xt) 1900 MPa, longitudinal compressive strength (Xc) 1150 MPa, transverse tensile strength (Yt) 52 MPa, "
     "transverse compressive strength (Yc) 185 MPa, shear strength (S) 81 MPa.",
     ("Longitudinal tensile strength (Xt) 1900 MPa", "longitudinal compressive strength (Xc) 1150 MPa", "transverse tensile strength (Yt) 52 MPa",
      "transverse compressive strength (Yc) 185 MPa", "shear strength (S) 81 MPa")),
    ("Xt/Xc = 1900/1150 MPa, Yt/Yc = 52/185 MPa, F12 = 81 MPa",
     ("Xt/Xc = 1900/1150 MPa", "Xt/Xc = 1900/1150 MPa", "Yt/Yc = 52/185 MPa", "Yt/Yc = 52/185 MPa", "F12 = 81 MPa")),
    # with nothing between them, each number belongs to the name after it as the first one's does
    ("Strengths 1900 MPa fibre tension 1150 MPa fibre compression 52 MPa matrix tension 185 MPa matrix compression 81 MPa shear",
     ("1900 MPa fibre tension", "1150 MPa fibre compression", "52 MPa matrix tension", "185 MPa matrix compression", "81 MPa shear")),
])
def test_a_plys_strengths_are_read_name_first_or_value_first_with_their_unit_said_beside_them_or_once(written, copies):
    read, reasons = read_strengths(written, copies)
    assert read == pytest.approx(MADE_UP), reasons


def test_a_copy_that_gives_a_name_its_neighbours_number_or_no_unit_is_refused():
    run = "Strengths 1900 MPa fibre tension 1150 MPa fibre compression 52 MPa matrix tension 185 MPa matrix compression 81 MPa shear"
    copies = ["1900 MPa fibre tension", "1150 MPa fibre compression", "52 MPa matrix tension", "185 MPa matrix compression", "81 MPa shear"]
    read, reasons = read_strengths(run, ("fibre tension 1150 MPa", *copies[1:]))
    assert read is None and "which the sentence writes for another constant" in reasons[0]
    read, reasons = read_strengths("Xt 1900, Xc 1150, Yt 52, Yc 185, S 81.", ("Xt 1900", "Xc 1150", "Yt 52", "Yc 185", "S 81"))
    assert read is None and "with the unit the sentence writes" in reasons[0]
    read, reasons = read_strengths("Loads in MPa are not given. Xt 1900, Xc 1150, Yt 52, Yc 185, S 81.", ("Xt 1900", "Xc 1150", "Yt 52", "Yc 185", "S 81"))
    assert read is None, "a unit another sentence says is not the list's"
    assert all(one.what != "F6" for one in pp._constants_written("[0/90]s 12 plies, the ply's 3 mm")), "the s of a layup is no strength"


@pytest.mark.parametrize("written", [
    "Fracture energies in kJ/m2: fibre tension 90, fibre compression 70, matrix tension 0.3, matrix compression 0.9.",
    "Fracture energies (kJ/m^2): 90 fibre tension, 70 fibre compression, 0.3 matrix tension, 0.9 matrix compression.",
    "Fracture energies: fibre tension 90, fibre compression 70, matrix tension 0.3, matrix compression 0.9, all in N/mm.",
])
def test_fracture_energies_take_the_unit_said_once_for_their_list(written):
    found, reasons = pp.stated_energies(f"Strengths in MPa: Xt 1900, Xc 1150. {written} Pull it 5 mm.")
    assert not reasons and [found[key][2] for key in pp.ENERGY_LABELS] == pytest.approx([90.0, 70.0, 0.3, 0.9])


@pytest.mark.parametrize("ends", [
    "both ends may contract across the width", "the width is unrestrained", "nothing restrains the width", "it can slide sideways",
    "the grips do not stop it from narrowing", "with no lateral restraint", "not held across the width", "allow the strip to neck"])
def test_an_end_left_free_across_its_width_is_held_along_the_pull_alone_and_never_clamped(ends):
    words = f"pull the end at x = 200 by 4 mm along x, {ends}"
    assert pulled({"holds": "held", "freedoms": ["x"]}, words).ok
    clamped = pulled(pull=f"grip the end at x = 200, pull it 4 mm along x, {ends}")
    assert not clamped.ok and any("free to narrow or to slide" in r for r in clamped.reasons), clamped.steps


@pytest.mark.parametrize("words", ["clamp the plate, the sides are free", "clamp it with its transverse edges free", "clamp the end, the lateral edges are free"])
def test_free_edges_of_a_plate_leave_no_width_free(words):
    assert not pp.FREE_TO_NARROW.search(words)


@pytest.mark.parametrize(("written", "copies"), [
    ("Tensile strength 1900 MPa along the fibres and 52 MPa across them, compressive strength 1150 MPa along the fibres and 185 MPa across them, "
     "shear strength 81 MPa.",
     ("Tensile strength 1900 MPa along the fibres", "compressive strength 1150 MPa along the fibres", "52 MPa across them", "185 MPa across them", "shear strength 81 MPa")),
    ("Fiber direction strength: 1900 MPa tension, 1150 MPa compression. Transverse strength: 52 MPa tension, 185 MPa compression. Shear strength 81 MPa.",
     ("Fiber direction strength: 1900 MPa tension", "1150 MPa compression", "Transverse strength: 52 MPa tension",
      "Transverse strength: 52 MPa tension, 185 MPa compression", "Shear strength 81 MPa")),
    ("Strengths (MPa): fibre tension 1900, compression 1150; matrix tension 52, compression 185; shear 81.",
     ("fibre tension 1900", "compression 1150", "matrix tension 52", "compression 185", "shear 81")),
    ("Strengths in MPa: tension 1900 longitudinal, 52 transverse; compression 1150 longitudinal, 185 transverse; shear 81.",
     ("1900 longitudinal", "1150 longitudinal", "52 transverse", "185 transverse", "shear 81")),
    ("In tension the strength is 1900 MPa along the fibres and 52 MPa across them. In compression the strength is 1150 MPa along the fibres and 185 MPa "
     "across them. Shear strength 81 MPa.",
     ("1900 MPa along the fibres", "1150 MPa along the fibres", "52 MPa across them", "185 MPa across them", "Shear strength 81 MPa")),
])
def test_a_strength_whose_name_is_split_about_its_value_is_read_where_the_sentence_writes_it(written, copies):
    """ADR-0171 amendment 35: half of the name is said once for a list, and the other half beside each value."""
    read, reasons = read_strengths(written, copies)
    assert read == pytest.approx(MADE_UP), reasons
    swapped = (copies[0], copies[3], copies[2], copies[1], copies[4])
    if copies[1] not in copies[3]:
        assert read_strengths(written, swapped)[0] is None, "a copy that holds another strength's number is not taken"


def test_moduli_split_by_direction_are_read_and_a_shear_modulus_or_another_things_strength_is_not():
    read = {one.what: (float(one.number), one.unit) for one in pp._constants_written(
        "modulus 125 gpa along the fibres and 8 gpa across them, shear modulus 4.5 gpa. fracture energies: fibre 90 kj/m2 in tension, 70 in compression.")}
    assert read == {"E1": (125.0, "GPa"), "E2": (8.0, "GPa"), "G12": (4.5, "GPa")}
    assert pp._constants_written("a strip in tension 200 mm long, strength unknown, pulled along the fibres 5 mm") == ()


@pytest.mark.parametrize(("written", "values"), [
    ("Fracture energies: fibre 90 kJ/m2 in tension and 70 kJ/m2 in compression, matrix 0.3 kJ/m2 in tension and 0.9 kJ/m2 in compression.", (90, 70, 0.3, 0.9)),
    ("Fracture energy in tension: 90 kJ/m2 for the fibres and 0.3 kJ/m2 for the matrix; in compression: 70 kJ/m2 for the fibres and 0.9 kJ/m2 for the matrix.",
     (90, 70, 0.3, 0.9)),
    ("Toughness (kJ/m2): fibre tension 90, compression 70; matrix tension 0.3, compression 0.9.", (90, 70, 0.3, 0.9)),
    ("Fracture energies 90 kJ/m2 for the fibre and 0.3 kJ/m2 for the matrix, the same in tension and compression.", (90, 90, 0.3, 0.3)),
])
def test_a_toughness_whose_name_is_split_about_its_value_is_read(written, values):
    found, reasons = pp.stated_energies(f"Strengths in MPa: Xt 1900, Xc 1150. {written} Pull it 5 mm.")
    assert not reasons and [found[key][2] for key in pp.ENERGY_LABELS] == pytest.approx(values)


def test_words_that_say_only_how_the_end_is_moved_ask_for_no_step_beside_the_move():
    """ADR-0171 amendment 34: "load it in stroke control" is the move; a load the plan leaves out is still named."""
    def told(how: str):
        damage = "Carry the damage through to separation"
        given = {"edges": ["end-x-high"], "holds": "clamped", "value": "4", "unit": "mm", "direction": "+x"}
        return checked(plan(step("layup", LAYUP, walls=["all"], material="im7-8552", layup="[0/45/-45/90]s"),
                            step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped"),
                            step("move", PULL, **given), step("progressive", damage)), f"{LAYUP}. {how}: clamp the end at x = 0, {PULL}. {damage}.")

    out = told("Load it in stroke control")
    assert out.ok and [s["tool"] for s in out.steps] == ["layup", "hold", "move", "check", "solve"], out.reasons
    assert "Load it with 3 kN" in " ".join(told("Load it with 3 kN").reasons)
