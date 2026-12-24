"""A confirmed reading made into a plate's setup and its plan (ADR-0233): the page's rows, supports, loads and places from the reading's
fields, by code alone; what stops it, said before anything runs; and the routes that read, choose and confirm. The statements are made up."""

from __future__ import annotations

import copy
import json

import pytest
from sqlalchemy import text

from anisotropy_api import planner, reading_setup, setup_tools
from anisotropy_api.main import app
from anisotropy_api.statement_reader import judge
from conftest import needs_test_database
from statement_readings import FULL, ask, full, layup, load, material, place, ply, reading, size, support
from test_planner import planning, scripted  # noqa: F401  (the fixture)
from test_planner_kinds import contract

MAT = " E1 = 140 GPa, E2 = 10 GPa, G12 = 5 GPa, v12 = 0.3."
PROPERTIES = full()["material"]
ALONG_X = {"along": "x", "positive": "not_said", "quote": "0° along x"}
SINE = ("A square laminate 300 mm x 300 mm, [0/90/90/0], each ply 0.25 mm thick, 0° along x, origin at the corner. All edges are simply supported and "
        "cannot slide along themselves. A pressure q0 sin(pi x/a) sin(pi y/b) with q0 = 1 kPa presses down. Find the deflection at the center and "
        "sigma_x at (a/2, 100 mm) on the top face." + MAT)
PULLED = ("A plate 200 mm long in x and 100 mm wide, [45/-45]s, plies 0.2 mm thick, 0° along x, is pulled by Nx = 50 N/mm on its ends. "
          "Find sigma_1 in ply 1 at the center." + MAT)


def sine(**more):
    return reading(**{
        "sizes": [size("length", "300", "mm", "300 mm x 300 mm", axis="x"), size("width", "300", "mm", "300 mm x 300 mm", axis="y"),
                  size("ply_thickness", "0.25", "mm", "each ply 0.25 mm thick")],
        "layups": [layup("[0/90/90/0]")], "zero": ALONG_X, "material": PROPERTIES,
        "supports": [support("all_edges", "All edges are simply supported", word="simply supported", normal="free", along="held")],
        "loads": [load("pressure", "1", "kPa", "q0 = 1 kPa", component="z", shape="sine", sense="down")],
        "asks": [ask("deflection", "Find the deflection at the center", place="at the center"),
                 ask("stress", "sigma_x at (a/2, 100 mm) on the top face", component="x", place="at (a/2, 100 mm) on the top face")],
        "places": [place("at the center", x="center", y="center"), place("at (a/2, 100 mm) on the top face", x="a/2", y="100", unit="mm", face="top")],
        "origin": {"along": "corner", "height": "not_said", "quote": "origin at the corner"}, **more})


def pulled(**more):
    return reading(**{
        "sizes": [size("length", "200", "mm", "200 mm long in x", axis="x"), size("width", "100", "mm", "100 mm wide"),
                  size("ply_thickness", "0.2", "mm", "plies 0.2 mm thick")],
        "layups": [layup("[45/-45]s", "[45/-45]_s")], "zero": ALONG_X, "material": PROPERTIES,
        "loads": [load("force_per_length", "50", "N/mm", "Nx = 50 N/mm", component="x", on="edges", sense="tension")],
        "asks": [ask("ply_stress", "Find sigma_1 in ply 1 at the center", component="11", place="in ply 1 at the center")],
        "places": [place("in ply 1 at the center", x="center", y="center", ply="1")], **more})


def built(raw, statement, **choices):
    shown, reasons = judge(raw, statement, choices)
    assert reasons == []
    return reading_setup.built(shown, choices)


def held(made) -> dict[str, list[int]]:
    return {s["region"]: s["dofs"] for s in made.content["plate"]["supports"]}


# ------------------------------------------------------------------------------------------------- the setup

def test_a_whole_statement_is_set_up_on_the_pages_axes():
    made = built(full(), FULL)
    assert made.ready and made.left == []
    form = made.content["form"]
    assert (form["width"], form["length"], form["units"]) == ("400", "200", "mm-MPa"), "x is the page's x, across the width"
    assert [form[f"ply_{n}"] for n in range(1, 9)] == ["90", "-45", "45", "0", "0", "45", "-45", "90"]
    assert (form["ply_thickness"], form["own_E1"], form["own_G12"], form["own_nu12"]) == ("0.125", "140000", "5000", "0.3")
    assert held(made) == {"Edge-Left": [3], "Edge-Right": [3], "Edge-Bottom": [3], "Edge-Top": [3], "Corner-A": [1, 2], "Corner-B": [2]}
    assert made.content["plate"]["loads"] == [{"region": "Face", "kind": "pressure", "pressure": "0.002"}]
    assert planner.run_values(made.content, False)["input"] == "plate"


def test_a_ply_angle_is_turned_from_x_to_y_as_the_page_counts_it():
    # 30 degrees from x towards y is 60 degrees from y back towards x
    raw = pulled(layups=[layup("[30]")])
    made = built(raw, PULLED.replace("[45/-45]s", "[30]"))
    assert made.content["form"]["ply_1"] == "-60"
    clockwise = pulled(layups=[layup("[30]")], zero={"along": "x", "positive": "clockwise", "quote": "positive clockwise from x"})
    other = built(clockwise, PULLED.replace("[45/-45]s", "[30]").replace("0° along x", "0° along x, positive clockwise from x"))
    assert other.content["form"]["ply_1"] == "60"


def test_an_edge_that_cannot_slide_holds_its_tilt_and_leaves_no_corner_to_hold():
    made = built(sine(), SINE)
    assert held(made) == {"Edge-Left": [2, 3, 4], "Edge-Right": [2, 3, 4], "Edge-Bottom": [1, 3, 5], "Edge-Top": [1, 3, 5]}
    assert made.content["plate"]["regions"] == []
    assert made.content["plate"]["loads"][0]["distribution"] == "sine"
    middle = built(sine(), SINE, through="no")
    assert held(middle)["Edge-Left"] == [2, 3]


def test_the_card_draws_the_plate_on_the_statements_own_axes():
    drawn = reading_setup.card(judge(sine(), SINE)[0])["picture"]
    assert (drawn["x"], drawn["y"], drawn["ratio"], drawn["zero"], drawn["hole"]) == ("300 mm", "300 mm", 1.0, "x", False)
    assert set(drawn["edges"].values()) == {"supported"} and drawn["plies"] == ["0", "90", "90", "0"]
    assert drawn["loads"] == [{"quantity": "pressure", "component": "z", "on": "face", "sense": "down", "shape": "sine"}]
    raw = full()
    raw["sizes"] = raw["sizes"][2:]
    assert reading_setup.card(judge(raw, FULL)[0])["picture"] is None


def test_a_place_and_what_to_read_there_go_to_the_page_in_its_own_terms():
    made = built(sine(), SINE)
    assert [a["read"] for a in made.answers] == [
        {"place": {"point": "centre"}, "quantity": "U3"},
        {"place": {"point": [150.0, 100.0], "through": {"z": "top"}}, "quantity": "sigma_x"}]
    assert [a["question"] for a in made.answers] == ["What is the deflection at the center?", "What is σx at (a/2, 100 mm) on the top face?"]


def test_a_place_measured_from_the_middle_is_moved_and_one_off_the_plate_is_asked_about():
    stated = SINE.replace("origin at the corner", "origin at the center").replace("(a/2, 100 mm)", "(0, 100 mm)")
    said = {"places": [place("at (0, 100 mm) on the top face", x="0", y="100", unit="mm", face="top")],
            "asks": [ask("stress", "sigma_x at (0, 100 mm) on the top face", component="x", place="at (0, 100 mm) on the top face")]}
    made = built(sine(**said, origin={"along": "center", "height": "not_said", "quote": "origin at the center"}), stated)
    assert made.answers[0]["read"]["place"]["point"] == [150.0, 250.0]
    off = built(sine(**{**said, "places": [place("at (0, 100 mm) on the top face", x="0", y="300", unit="mm", face="top")]},
                     origin={"along": "center", "height": "not_said", "quote": "origin at the center"}), stated)
    assert off.content is None and "outside the plate" in off.needs[0]["words"]


def test_a_plate_pulled_with_no_support_said_is_held_only_against_drifting():
    shown, _ = judge(pulled(), PULLED)
    assert [f["code"] for f in shown["fields"]["supports"]["flags"]] == ["edges_free"] and shown["fields"]["supports"]["state"] == "assumed"
    made = reading_setup.built(shown)
    assert held(made) == {"Corner-A": [1, 2, 3], "Corner-B": [2, 3], "Corner-C": [3]}, "six holds, the fewest that stop a drift"
    assert [(p["region"], p["dof"], p["total"]) for p in made.content["plate"]["loads"]] == [("Edge-Left", 1, "-5000"), ("Edge-Right", 1, "5000")]
    assert made.answers == [{"question": "What is σ1 in ply 1 at the center?", "quote": "Find sigma_1 in ply 1 at the center",
                             "read": {"place": {"point": "centre", "through": {"ply": 1}}, "quantity": "S11"}}]


def test_how_far_a_result_can_be_trusted_is_one_question_whatever_the_words():
    words = "Is the theory good enough for these proportions? What error would you put on it?"
    raw = sine(asks=[ask("deflection", "Find the deflection at the center", place="at the center"),
                     ask("reliability", "Is the theory good enough for these proportions", how="yes_no"), ask("reliability", "What error would you put on it")])
    made = built(raw, f"{SINE} {words}")
    assert [(a["question"], a["quote"], a["read"] is None) for a in made.answers[1:]] == [
        ("Can this result be trusted?", "Is the theory good enough for these proportions", True),
        ("How far can this result be trusted?", "What error would you put on it", True)] and made.left == []


def _asked(quantity: str, words: str, places: list, component: str = "not_said") -> list[tuple[str, dict | None]]:
    """The answers a sine plate plans for one ask at `words`, with these places in the statement."""
    quote = f"Find it {words}"
    stated = SINE + " " + quote + ". " + ". ".join(p["quote"] for p in places) + "."
    made = built(sine(asks=[ask(quantity, quote, component=component, place=words)], places=places), stated)
    return [(a["question"], a["read"] and a["read"]["place"]) for a in made.answers]


MIDDLES = [place("at the centre on the top face", x="center", y="center", face="top"),
           place("at the centre at the lower face of ply 2", x="center", y="center", ply="2", face="bottom"),
           place("at the centre of the edge x = 0", x="low", y="center", face="top")]


def test_the_plain_middle_is_the_plates_own_and_is_answered_once():
    assert _asked("deflection", "at the centre", MIDDLES) == [("What is the deflection at the centre?", {"point": "centre"})]
    both = _asked("stress", "at the centre", MIDDLES, "x")
    assert [at["point"] for _, at in both] == ["centre", "centre"] and [at["through"] for _, at in both] == [{"z": "top"}, {"ply": 2, "face": "bottom"}]
    plain = [place("the center", x="center", y="center", z="center"), *MIDDLES]
    assert _asked("stress", "at the centre", plain, "x") == [("What is σx at the center?", {"point": "centre", "through": {"z": "mid"}})]


def test_a_place_is_not_taken_for_one_whose_number_only_begins_alike():
    near = [place("x = 1", x="1", y="center", unit="mm", face="top"), place("x = 10", x="10", y="center", unit="mm", face="top")]
    assert [at["point"][0] for _, at in _asked("stress", "on the line x = 10", near, "x")] == [10.0]


def test_a_pulled_plates_buckling_still_asks_how_its_edges_are_held():
    raw = pulled(asks=[ask("buckling_load", "Find sigma_1 in ply 1 at the center")], places=[])
    assert "supports_missing" in [f["code"] for f in judge(raw, PULLED)[0]["fields"]["supports"]["flags"]]


def test_a_load_on_an_edge_whose_other_end_is_held_pulls_the_free_one_alone():
    statement = PULLED.replace("is pulled", "is clamped at its left edge and is pulled")
    made = built(pulled(supports=[support("x_low", "clamped at its left edge", rotation="held", normal="held", along="held", word="clamped")]), statement)
    assert held(made) == {"Edge-Left": [1, 2, 3, 4, 5]}
    assert [(p["region"], p["total"]) for p in made.content["plate"]["loads"]] == [("Edge-Right", "5000")]


def test_a_stress_is_turned_into_its_force_and_a_shear_goes_round_the_four_edges():
    stress = built(pulled(loads=[load("stress", "50", "MPa", "Nx = 50 MPa", component="x", on="edges", sense="compression")]),
                   PULLED.replace("50 N/mm", "50 MPa"))
    assert [p["total"] for p in stress.content["plate"]["loads"]] == ["4000", "-4000"]  # 50 MPa × 100 mm × 0.8 mm, pushed in
    shear = built(pulled(loads=[load("force_per_length", "50", "N/mm", "Nx = 50 N/mm", component="xy", on="edges")]), PULLED)
    assert {(p["region"], p["dof"]): p["total"] for p in shear.content["plate"]["loads"]} == {
        ("Edge-Left", 2): "-5000", ("Edge-Right", 2): "5000", ("Edge-Bottom", 1): "-10000", ("Edge-Top", 1): "10000"}


def test_inches_and_pounds_stay_in_them():
    statement = ("A panel 10 in x 5 in of [0/90]s, plies 0.01 in thick, 0° along x, carries Nx = 20 lb/in. Find the largest deflection. "
                 "E1 = 20 Msi, E2 = 1.5 Msi, G12 = 0.8 Msi, v12 = 0.3.")
    made = built(reading(
        sizes=[size("length", "10", "in", "10 in x 5 in", axis="x"), size("width", "5", "in", "10 in x 5 in", axis="y"),
               size("ply_thickness", "0.01", "in", "plies 0.01 in thick")],
        layups=[layup("[0/90]s", "[0/90]_s")], zero=ALONG_X, asks=[ask("deflection", "Find the largest deflection")],
        loads=[load("force_per_length", "20", "lb/in", "Nx = 20 lb/in", component="x", on="edges")],
        material=[material("", "words", ("E1", "20", "Msi"), ("E2", "1.5", "Msi"), ("G12", "0.8", "Msi"), ("nu12", "0.3", ""), quote="E1 = 20 Msi")]), statement)
    form = made.content["form"]
    assert (form["units"], form["width"], form["ply_thickness"], form["own_E1"], form["own_G12"]) == ("in-psi", "10", "0.01", "20000000", "800000")
    assert made.content["plate"]["loads"][1]["total"] == "100"


def test_plies_with_a_thickness_each_keep_it_and_a_long_mirrored_stack_is_set_by_its_half():
    statement = PULLED.replace("[45/-45]s, plies 0.2 mm thick", "from the bottom 45 of 0.1 mm, -45 of 0.2 mm and 0 of 0.3 mm")
    raw = pulled(layups=[layup("from the bottom 45 of 0.1 mm, -45 of 0.2 mm and 0 of 0.3 mm", "", form="list", first="bottom",
                               first_quote="from the bottom", plies=[ply("45", "0.1", "mm"), ply("-45", "0.2", "mm"), ply("0", "0.3", "mm")])])
    raw["sizes"] = raw["sizes"][:2]
    made = built(raw, statement)
    assert made.content["form"]["ply_thickness"] == "0.1, 0.2, 0.3"
    long = built(pulled(layups=[layup("[45/-45]10s", "[45/-45]_10s")]), PULLED.replace("[45/-45]s", "[45/-45]10s"))
    assert long.ready and long.content["form"]["symmetric"] == "yes" and long.content["form"]["ply_20"] != ""


# ------------------------------------------------------------------------------------------------- what stands in its way

def test_what_is_missing_is_asked_before_anything_is_set_up():
    raw = full()
    raw["loads"] = []
    made = built(raw, FULL)
    assert made.content is None and not made.ready
    assert made.needs == [{"field": "loads", "words": "No load is in the words. What acts on the plate?"}]


def test_a_pressed_plate_its_supports_leave_loose_is_not_solved():
    raw = sine(supports=[support("x_low", "All edges are simply supported", word="simply supported", normal="free", along="free")])
    made = built(raw, SINE)
    assert made.content is None and "tip or fall away" in made.needs[0]["words"]


def test_a_load_the_page_does_not_take_is_said():
    made = built(sine(loads=[load("pressure", "1", "kPa", "q0 = 1 kPa", component="z", shape="uniform", on="patch")]), SINE)
    assert made.content is None and made.cannot == ["The plate's page does not take a pressure on a part of the face yet."]


def test_what_the_page_does_not_answer_is_left_out_by_name():
    made = built(sine(asks=[ask("deflection", "Find the deflection at the center"), ask("frequency", "sigma_x at (a/2, 100 mm)")]), SINE)
    assert made.ready and made.left == ["the natural frequency"] and [a["question"] for a in made.answers] == ["What is the largest deflection?"]


def test_the_plan_checks_runs_and_answers_and_names_what_to_read():
    steps = reading_setup.steps_of(built(sine(), SINE))
    assert [s["tool"] for s in steps] == ["check", "run", "qa", "answer", "answer"] and [s["n"] for s in steps] == [1, 2, 3, 4, 5]
    assert steps[3]["read"] == {"place": {"point": "centre"}, "quantity": "U3"} and "read" not in steps[0]


@pytest.mark.parametrize(("written", "share"), [("a/2", "0.5"), ("3b/4", "0.75"), ("-h/2", "-0.5"), ("h", "1"), ("0.25a", "0.25"), ("120", None), ("a/0", None)])
def test_a_place_written_as_a_share_of_a_side(written, share):
    got = reading_setup._share(written)
    assert got is None if share is None else str(got) == share


def sheared(statement=("A panel 10 in x 5 in of [0/90]s, plies 0.01 in thick, 0° along x, carries a shear flow Nxy = 20 lb/in. Find tau_xy at "
                       "the center. E1 = 20 Msi, E2 = 1.5 Msi, G12 = 0.8 Msi, v12 = 0.3.")):
    return built(reading(
        sizes=[size("length", "10", "in", "10 in x 5 in", axis="x"), size("width", "5", "in", "10 in x 5 in", axis="y"),
               size("ply_thickness", "0.01", "in", "plies 0.01 in thick")],
        layups=[layup("[0/90]s", "[0/90]_s")], zero=ALONG_X,
        loads=[load("force_per_length", "20", "lb/in", "Nxy = 20 lb/in", component="xy", on="edges")],
        asks=[ask("stress", "Find tau_xy at the center", component="xy", place="at the center")], places=[place("at the center", x="center", y="center", face="top")],
        material=[material("", "words", ("E1", "20", "Msi"), ("E2", "1.5", "Msi"), ("G12", "0.8", "Msi"), ("nu12", "0.3", ""), quote="E1 = 20 Msi")]), statement)


def test_the_setups_the_fea_package_solves_are_the_ones_made_here():
    """`fea/tests/test_confirmed_reading.py` solves these and holds the answers to closed forms, so the words' meaning is checked to the end."""
    made = {"sine": built(sine(), SINE), "shear": sheared()}
    assert all(m.ready for m in made.values())
    contract("reading-solved.json", {name: {"values": planner.run_values(m.content, False), "reads": [a["read"] for a in m.answers]} for name, m in made.items()})


# ------------------------------------------------------------------------------------------------- the routes

READINGS = "/v1/workspace/readings"


@needs_test_database
def test_a_statement_is_read_chosen_in_and_confirmed_into_a_project_and_its_plan(planning, monkeypatch):  # noqa: F811
    model = scripted(monkeypatch, sine())
    assert planning.client.get("/v1/workspace/assistant").json()["readings"] is True
    body = planning.client.post(READINGS, json={"statement": SINE}).json()
    assert body["state"] == "proposed" and body["card"]["ready"] is True and body["statement"] == SINE and body["requests_left"] == 29
    assert body["card"]["fields"]["layup"]["lines"] and "raw" not in body["card"]
    contract("reading-proposed.json", body)
    one = f"{READINGS}/{body['id']}"
    chosen = planning.client.post(f"{one}/choices", json={"choices": {"through": "no"}}).json()
    assert chosen["card"]["choices"] == {"through": "no"} and len(model.asked) == 1, "a choice asks no model"
    done = planning.client.post(f"{one}/confirm", json={}).json()
    contract("reading-confirmed.json", done)
    project = planning.client.get(f"/v1/projects/{done['project']}").json()
    assert project["name"] == "Plate 300 × 300 mm" and project["kind"] == "fea"
    assert {s["region"]: s["dofs"] for s in project["content"]["plate"]["supports"]}["Edge-Left"] == [2, 3]
    plan = planning.client.get(f"/v1/projects/{done['project']}/plans/{done['plan']}").json()
    assert (plan["state"], plan["kind"], plan["ask"]) == ("proposed", "plate", SINE)
    assert plan["base"] == done["base"] == setup_tools.content_digest(project["content"])
    assert plan["steps"][3]["read"]["quantity"] == "U3" and "read" not in plan["steps"][0]
    again = planning.client.post(f"{one}/confirm", json={}).json()
    assert (again["project"], again["plan"]) == (done["project"], done["plan"])
    assert planning.client.post(f"{one}/choices", json={"choices": {"through": "yes"}}).status_code == 409


@needs_test_database
def test_a_reading_with_something_open_is_not_confirmed_and_the_engineers_words_are_read_with_it(planning, monkeypatch):  # noqa: F811
    raw = copy.deepcopy(sine())
    raw["supports"] = []
    model = scripted(monkeypatch, raw, sine())
    body = planning.client.post(READINGS, json={"statement": SINE}).json()
    assert body["card"]["ready"] is False and body["card"]["needs"][0]["field"] == "supports"
    contract("reading-open.json", body)
    refused = planning.client.post(f"{READINGS}/{body['id']}/confirm", json={})
    assert refused.status_code == 422 and "How are they?" in refused.json()["detail"]
    planning.client.post(READINGS, json={"statement": SINE, "added": ["all edges are simply supported"]})
    assert "The engineer adds: all edges are simply supported" in json.dumps(model.asked[1]["messages"], ensure_ascii=False)
    with planning.engine.connect() as connection:
        assert connection.execute(text("SELECT count(*) FROM projects")).scalar_one() == 0


@needs_test_database
def test_a_statement_of_no_plate_is_refused_and_with_no_model_nothing_is_read(planning, monkeypatch):  # noqa: F811
    assert planning.client.post(READINGS, json={"statement": SINE}).json()["state"] == "unavailable"
    assert planning.client.get("/v1/workspace/assistant").json()["readings"] is False
    scripted(monkeypatch, reading(kind="other"), reading(kind="other"))
    body = planning.client.post(READINGS, json={"statement": "Design a bracket"}).json()
    assert body["state"] == "refused" and body["card"] is None and app.state.assistant is not None


def test_the_units_are_said_in_one_line_on_the_card():
    lines = reading_setup.card(judge(full(), FULL)[0])["fields"]["units"]["lines"]
    assert lines == [{"text": "Lengths in mm, pressure and stiffness in kPa and GPa", "quote": ""}]


def test_a_side_named_by_its_axis_goes_to_that_axis_whatever_word_names_it():
    statement = "A plate 420 mm long (x) and 210 mm wide (y), [0/90]s, plies 0.2 mm thick, clamped all round, under 2 kPa. Find the deflection." + MAT
    made = built(reading(
        sizes=[size("length", "420", "mm", "420 mm long (x)", axis="x"), size("width", "210", "mm", "210 mm wide (y)", axis="y"),
               size("ply_thickness", "0.2", "mm", "plies 0.2 mm thick")],
        layups=[layup("[0/90]s", "[0/90]_s")], supports=[support("all_edges", "clamped all round", rotation="held", word="clamped")],
        loads=[load("pressure", "2", "kPa", "under 2 kPa", component="z")], asks=[ask("deflection", "Find the deflection")], material=PROPERTIES), statement)
    assert made.ready and (made.content["form"]["width"], made.content["form"]["length"]) == ("420", "210"), "the page's x is its width"
