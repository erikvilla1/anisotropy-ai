"""A stored result's value at a place named in words (ADR-0181): a point, a height through the laminate, a line, a hole's edge and the
concentration factor at a hole, read from the result as written and never solved again.

The points are checked on a small mesh whose fields are made here, so every answer is known by hand: a displacement that is linear in x
and y is interpolated exactly, a point on a node four elements share takes their mean, a point off the model says how far off it is,
and a height is placed on the plies by their thicknesses. The hole is checked on the public orthotropic open-hole coupon of the
Lekhnitskii regression test (`tests/test_lekhnitskii_hole.py`), solved by the product's path: on its default mesh the concentration
factor is within 3 % of the closed form's (the coupon's own answer at the edge is 1.9 % low there).
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from anisotropy_fea.mesher import gmsh_available
from anisotropy_fea.places import PlaceError, answer, main, value_at

needs_gmsh = pytest.mark.skipif(gmsh_available() is None,
                                reason="Gmsh is not available: from fea/ run `uv sync --extra mesh` (on Linux also apt install libglu1-mesa)")


def small(faces: bool = True) -> dict:
    """Four 10 mm square elements, 20 by 20 mm, corner at the origin; four plies of 0.25 mm. The displacement is 1 + 0.01 x + 0.02 y
    along x; each element's laminate stress along y is 10 times its number (10 to 40 MPa); each ply's stress along the fibres is 100
    times the ply's number on its bottom face and 100 times it plus 50 on its top."""
    nodes = [[x, y] for y in (0.0, 10.0, 20.0) for x in (0.0, 10.0, 20.0)]
    quads = [[0, 1, 4, 3], [1, 2, 5, 4], [3, 4, 7, 6], [4, 5, 8, 7]]
    centroids = [[5.0, 5.0], [15.0, 5.0], [5.0, 15.0], [15.0, 15.0]]
    u = [[1 + 0.01 * x + 0.02 * y, 0.0] for x, y in nodes]
    ply = [[[[100.0 * k, 0.0, 0.0], [100.0 * k + 50.0, 0.0, 0.0]] if faces else [100.0 * k, 0.0, 0.0] for k in (1, 2, 3, 4)] for _ in quads]
    return {"units": "mm-MPa", "labels": {"length": "mm", "stress": "MPa", "force": "N"}, "kernel": "shell" if faces else "membrane",
            "mesh": {"nodes": nodes, "quads": quads, "node_labels": [f"P.{k + 1}" for k in range(9)], "element_labels": [f"P.{k + 1}" for k in range(4)],
                     "node_sets": {"Edge-Left": [0, 3, 6]}, "element_sets": {}, "plies": 4, "angles": [0.0, 90.0, 90.0, 0.0],
                     "faces": ["bottom", "top"] if faces else None, "ply_thickness": [0.25] * 4},
            "nodal": {"displacement": u, "magnitude": [abs(v[0]) for v in u]},
            "element": {"centroids": centroids, "laminate_stress": [[0.0, 10.0 * (k + 1), 0.0] for k in range(4)],
                        "ply": {"stress_12": ply, "stress_xy": ply, "strain_12": ply}},
            "summary": {}}


def one(fields: dict, place: dict, quantity: str) -> dict:
    answers = value_at(fields, place, quantity)
    assert len(answers) == 1
    return answers[0]


def test_a_displacement_is_interpolated_at_the_point_by_the_elements_shape_functions():
    f = small()
    for x, y in [(3.0, 7.0), (12.5, 17.25), (20.0, 0.0)]:
        got = one(f, {"point": [x, y]}, "U1")
        assert got["value"] == pytest.approx(1 + 0.01 * x + 0.02 * y, abs=1e-12)
        assert "shape functions" in got["method"] and got["unit"] == "mm" and "x from 0 to 20" in got["frame"]


def test_a_point_several_elements_share_takes_their_mean_and_lists_each():
    f = small()
    middle = one(f, {"point": "centre"}, "laminate_sigma_y")  # the node all four share
    assert middle["value"] == pytest.approx(25.0) and middle["values"] == [10.0, 20.0, 30.0, 40.0]
    assert [e["element"] for e in middle["elements"]] == ["P.1", "P.2", "P.3", "P.4"] and "mean of 4 elements" in middle["method"]
    edge = one(f, {"point": {"middle_of": "Edge-Left"}}, "laminate_sigma_y")  # (0, 10): two elements share it
    assert edge["value"] == pytest.approx(20.0) and edge["values"] == [10.0, 30.0] and "the middle of Edge-Left" in edge["place"]
    inside = one(f, {"point": [12.0, 3.0]}, "laminate_sigma_y")
    assert inside["value"] == 20.0 and "read at its centroid 3.606 mm away" in inside["method"]


def test_the_middle_of_an_edge_named_by_its_coordinate_is_halfway_along_it():
    # ADR-0181 amendment 4: "halfway along the edge at x = 0" is read with no set name and no coordinate along the edge written
    f = small()
    left = one(f, {"point": {"edge_middle": {"x": 0}}}, "laminate_sigma_y")  # (0, 10): the same two elements as Edge-Left's middle
    assert left["value"] == pytest.approx(20.0) and left["values"] == [10.0, 30.0] and "halfway along the edge at x = 0 mm, (0, 10) mm" in left["place"]
    top = one(f, {"point": {"edge_middle": {"y": 20}}}, "U1")  # (10, 20)
    assert top["value"] == pytest.approx(1 + 0.01 * 10 + 0.02 * 20, abs=1e-12)
    for edge, words in [({"x": 7}, "x = 7 mm is no edge of this model, whose x runs from 0 to 20 mm"),
                        ({"x": 0, "y": 0}, "an edge is named by the one coordinate it lies at"), ({"z": 0}, "an edge is named by")]:
        with pytest.raises(PlaceError, match=re.escape(words)):
            value_at(f, {"point": {"edge_middle": edge}}, "U1")


def test_a_place_written_in_another_length_unit_is_read_in_the_models_own():
    # ADR-0181 amendment 8: a question's "12.7 mm" on a model in inches, or "1 cm" on one in mm, is the same point
    f = small()
    assert one(f, {"point": [1.0, 0.5], "unit": "cm"}, "U1")["value"] == pytest.approx(1 + 0.01 * 10 + 0.02 * 5, abs=1e-12)
    assert "(0, 10) mm" in one(f, {"point": {"edge_middle": {"x": 0.0}}, "unit": "in"}, "laminate_sigma_y")["place"]
    inches = {**f, "labels": {**f["labels"], "length": "in"}}
    assert one(inches, {"point": [127.0, 254.0], "unit": "mm"}, "U1")["value"] == pytest.approx(1 + 0.01 * 5 + 0.02 * 10, abs=1e-12)
    with pytest.raises(PlaceError, match="the lengths are mm, cm, m or in"):
        value_at(f, {"point": [1.0, 1.0], "unit": "furlong"}, "U1")


def test_a_point_off_the_model_says_how_far_its_nearest_element_is():
    got = one(small(), {"point": [25.0, 5.0]}, "laminate_sigma_y")
    assert got["value"] == 20.0 and got["off"] == pytest.approx(10.0) and "no element holds the point" in got["method"]


def test_a_height_is_placed_on_the_plies_by_their_thicknesses_and_an_interface_gives_both_faces():
    f = small()
    top = one(f, {"point": [5.0, 5.0], "through": {"z": "top"}}, "S11")
    assert top["value"] == 450.0 and top["ply"].startswith("the top surface (ply 4, top face)")
    quarter = one(f, {"point": [5.0, 5.0], "through": {"z": 0.25}}, "S11")  # h/4 of a 1 mm laminate: between ply 3 and ply 4
    assert quarter["value"] is None and quarter["values"] == [350.0, 400.0] and "between ply 3 and ply 4: both faces" in quarter["ply"]
    below = one(f, {"point": [5.0, 5.0], "through": {"z": 0.25, "side": "below"}}, "S11")
    assert below["value"] == 350.0 and below["ply"].endswith("ply 3, top face")
    within = one(f, {"point": [5.0, 5.0], "through": {"z": -0.125}}, "S11")  # the middle of ply 2: halfway between its faces
    assert within["value"] == pytest.approx(225.0) and "straight line" in within["method"]
    named = one(f, {"point": [5.0, 5.0], "through": {"ply": 2, "face": "bottom"}}, "S11")
    assert named["value"] == 200.0 and named["axes"].startswith("the ply's fibre axes")


def test_a_height_as_a_share_of_the_thickness_is_placed_as_its_height_in_millimetres():
    f = small()  # four plies of 0.25 mm: h = 1 mm
    quarter = one(f, {"point": [5.0, 5.0], "through": {"fraction": 0.25, "side": "below"}}, "S11")  # z = h/4, the ply just below
    assert quarter["value"] == 350.0 and quarter["ply"].startswith("z = 0.25 mm (0.25 of the thickness h)") and quarter["ply"].endswith("ply 3, top face")
    top = one(f, {"point": [5.0, 5.0], "through": {"fraction": 0.5}}, "S11")  # z = h/2, the top surface
    assert top["value"] == 450.0 and top["ply"].endswith("the top surface (ply 4, top face)") and "straight line" not in top["method"]
    assert one(f, {"point": [5.0, 5.0], "through": {"fraction": -0.5}}, "S11")["value"] == 100.0  # z = -h/2, the bottom surface
    mid = one(f, {"point": [5.0, 5.0], "through": {"fraction": 0}}, "S11")  # the mid-plane: between ply 2 and ply 3
    assert mid["values"] == [250.0, 300.0] and "between ply 2 and ply 3: both faces" in mid["ply"]
    assert one(f, {"point": [5.0, 5.0], "through": {"fraction": -0.125}}, "S11")["value"] == pytest.approx(225.0)  # the middle of ply 2
    with pytest.raises(PlaceError, match="0.6 times the thickness is outside the laminate"):
        value_at(f, {"point": [5.0, 5.0], "through": {"fraction": 0.6}}, "S11")
    bare = small()
    bare["mesh"]["ply_thickness"] = None
    with pytest.raises(PlaceError, match="does not say its plies' thicknesses"):
        value_at(bare, {"point": [5.0, 5.0], "through": {"fraction": 0.25}}, "S11")


def test_a_ply_named_with_a_height_is_that_ply_at_that_height_which_must_lie_in_it():
    f = small()
    on_top = one(f, {"point": [5.0, 5.0], "through": {"ply": 3, "fraction": 0.25}}, "S11")  # h/4 is ply 3's top face
    assert on_top["value"] == 350.0 and on_top["ply"].endswith("ply 3, top face")
    on_bottom = one(f, {"point": [5.0, 5.0], "through": {"ply": 4, "z": 0.25}}, "S11")  # and ply 4's bottom face
    assert on_bottom["value"] == 400.0 and on_bottom["ply"].endswith("ply 4, bottom face")
    inside = one(f, {"point": [5.0, 5.0], "through": {"ply": 2, "z": -0.125}}, "S11")
    assert inside["value"] == pytest.approx(225.0) and "inside ply 2" in inside["ply"]
    assert one(f, {"point": [5.0, 5.0], "through": {"ply": 4, "z": "top"}}, "S11")["value"] == 450.0
    with pytest.raises(PlaceError, match=r"z = 0.25 mm \(0.25 of the thickness h\) is not in ply 1, which runs from z = -0.5 to -0.25 mm"):
        value_at(f, {"point": [5.0, 5.0], "through": {"ply": 1, "fraction": 0.25}}, "S11")


def test_a_membrane_ply_has_one_value_through_its_thickness_and_a_membrane_result_no_bending():
    f = small(faces=False)
    assert one(f, {"point": [5.0, 5.0], "through": {"ply": 3, "face": "top"}}, "S11")["value"] == 300.0
    with pytest.raises(PlaceError, match="membrane solve, loaded in its plane, so it holds no bending moment"):
        value_at(f, {"point": [5.0, 5.0]}, "M_x")


@pytest.mark.parametrize(("place", "quantity", "words"), [
    ({"point": [5.0, 5.0]}, "S11", "is a ply's: name the ply"),
    ({"point": [5.0, 5.0], "through": {"ply": 1}}, "laminate_sigma_y", "the whole laminate's, one value through the thickness"),
    ({"point": [5.0, 5.0], "through": {"ply": 5}}, "S11", "has 4 plies"),
    ({"point": [5.0, 5.0], "through": {"z": 0.6}}, "S11", "outside the laminate"),
    ({"point": {"middle_of": "Edge-Right"}}, "U1", "there is no set 'Edge-Right'"),
    ({"point": [5.0, 5.0]}, "S13", "does not hold the ply transverse shear stress"),
    ({"point": [5.0, 5.0]}, "Kt2", "not a quantity a place is read for"),
    ({"hole_edge": {}, "angles_deg": [0]}, "tangential", "this model's sets name no hole"),
])
def test_a_place_or_quantity_the_result_cannot_answer_is_refused_with_its_reason(place, quantity, words):
    with pytest.raises(PlaceError, match=words):
        value_at(small(), place, quantity)


def test_the_command_answers_as_json_and_refuses_in_words(tmp_path, capsys):
    path = tmp_path / "fields.json"
    path.write_text(json.dumps(small(faces=False)))
    assert main([str(path), "--place", json.dumps({"point": [3, 7]}), "--quantity", "U1"]) == 0
    assert json.loads(capsys.readouterr().out)["answers"][0]["value"] == pytest.approx(1.17)
    assert main([str(path), "--place", json.dumps({"point": [3, 7]}), "--quantity", "M_x"]) == 0
    assert "holds no bending moment" in json.loads(capsys.readouterr().out)["refused"]


def test_a_place_not_written_as_one_is_refused_in_words_not_by_a_trace():
    assert "a place is an object" in answer(small(), [3, 7], "U1")["refused"]
    assert answer(small(), {"point": {"node": "P.99"}}, "U1")["refused"] == "there is no node P.99 in this model"
    assert "not written as a place is read here (KeyError: 'to')" in answer(small(), {"line": {"from": [0, 0]}}, "U1")["refused"]
    assert answer(small(), {"point": [3, 7]}, "U1")["answers"][0]["value"] == pytest.approx(1.17)


def test_the_studio_tool_reads_a_place_as_the_api_asks_it(tmp_path):
    """The API asks `studio_tool.py place` (ADR-0181): the answers on stdout, a refusal in words, an unreadable file stopped with the reason."""
    path = tmp_path / "fields.json"
    path.write_text(json.dumps(small()))
    tool = Path(__file__).parents[1] / "tools" / "studio_tool.py"

    def place(fields: Path, where: str, quantity: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(tool), "place", str(fields), "--place", where, "--quantity", quantity],
                              capture_output=True, text=True, encoding="utf-8")

    done = place(path, json.dumps({"point": "centre"}), "laminate_sigma_y")
    assert done.returncode == 0 and json.loads(done.stdout)["answers"][0]["value"] == pytest.approx(25.0)
    refused = place(path, json.dumps({"point": [5, 5]}), "S11")
    assert refused.returncode == 0 and "is a ply's: name the ply" in json.loads(refused.stdout)["refused"]
    missing = place(tmp_path / "none.json", json.dumps({"point": [5, 5]}), "U1")
    assert missing.returncode == 1 and "the result or the place cannot be read" in missing.stderr


# ---------------------------------------------------------------------------------------------------------------- a hole

@pytest.fixture(scope="module")
def hole_result(tmp_path_factory):
    """The public orthotropic open-hole coupon (axis 1 along the pull) solved by the product's path, as its fields."""
    if gmsh_available() is None:
        pytest.skip("Gmsh is not available")
    sys.path.insert(0, str(Path(__file__).parents[1] / "tools"))
    from lekhnitskii_hole import NOMINAL, coupon_values, kt, pull_constants

    from anisotropy_fea.abaqus_reader import read_deck
    from anisotropy_fea.femodel import build_model
    from anisotropy_fea.fields import field_data
    from anisotropy_fea.intake import FORM_VERSION, check_form, designation_for, read_values, spec_from_values
    from anisotropy_fea.kernel import solve_deck
    from anisotropy_fea.tension_input import complete_tension
    from anisotropy_fea.units import deck_units_of
    from anisotropy_fea.write_abaqus import write_abaqus

    folder = tmp_path_factory.mktemp("hole")
    completed, _ = complete_tension(coupon_values(0.0))
    (folder / "values.json").write_text(json.dumps({"form_version": FORM_VERSION, **completed}), encoding="utf-8")
    checked = check_form(read_values(folder / "values.json"))
    spec = spec_from_values(checked, designation_for(checked, folder / "none"), "values.json")
    (folder / "deck.inp").write_text(write_abaqus(build_model(spec)), encoding="utf-8")
    deck = read_deck(folder / "deck.inp", deck_units_of(spec.units))
    return field_data(deck, solve_deck(deck), spec.units), kt(**pull_constants(**NOMINAL, angle=0.0))


@needs_gmsh
def test_the_concentration_factor_at_a_hole_is_within_three_percent_of_lekhnitskiis_on_the_products_mesh(hole_result):
    """On the product's 2 mm mesh this coupon's own answer at the edge reads 1.9 % below the closed form's Kt S, and the finest meshes
    settle about 1 % above it (the regression test's study); the reading here is 2.3 % below on the same mesh."""
    fields, closed = hole_result
    got = one(fields, {"concentration": {}}, "tangential")
    assert got["quantity"] == "Kt" and abs(got["value"] / closed - 1) < 0.03, (got["value"], closed)
    assert "over its gross section, 100 mm across the pull times 1 mm thick" in got["method"]
    peak = re.search(r"is (-?[\d.]+) degrees from the load direction \(y\)", got["method"])
    assert peak and abs(abs(float(peak.group(1))) - 90) < 360 / 64, got["method"]  # beside the hole, within one of its 64 columns of 90


@needs_gmsh
def test_the_edge_and_the_line_out_from_a_hole_agree_with_each_other_and_with_the_shape_of_the_field(hole_result):
    fields, _ = hole_result
    edge = value_at(fields, {"hole_edge": {}, "angles_deg": [0, 45, 90, -90]}, "tangential")
    assert edge[0]["value"] < 0 < edge[1]["value"] < edge[2]["value"]  # compressed on the pull's axis, the peak beside the hole
    assert edge[2]["value"] == pytest.approx(edge[3]["value"], rel=0.01)  # the two sides alike
    line = value_at(fields, {"from_hole": {"angle_deg": 90}, "radii": [1, 2, 5]}, "laminate_sigma_y")
    assert line[0]["value"] == pytest.approx(edge[2]["value"], rel=0.005)  # across the pull, sigma_y is the tangential stress (each column turned at its own angle)
    assert line[0]["value"] > line[1]["value"] > line[2]["value"] > 0


@needs_gmsh
def test_the_stress_along_and_across_the_load_is_the_models_own_component_by_the_axis_it_is_pulled_along(hole_result):
    """ADR-0181 amendment 1: the coupon is pulled along y, so the stress along the load is σy and across it σx, at the same elements."""
    fields, _ = hole_result
    place = {"from_hole": {"angle_deg": 90}, "radii": [1, 1.5, 3]}
    assert value_at(fields, place, "laminate_sigma_load") == value_at(fields, place, "laminate_sigma_y")
    assert value_at(fields, place, "laminate_sigma_across_load") == value_at(fields, place, "laminate_sigma_x")
    with pytest.raises(PlaceError, match="laminate_sigma_load"):
        value_at(fields, place, "sigma_load")


PAGE_FIXTURE = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "places" / "open-hole-answers.json"


def _pinned(today, pinned, where="") -> list[str]:
    """Where today's answer differs from the pinned one: numbers within a millionth, everything else exactly."""
    if isinstance(today, dict) and isinstance(pinned, dict):
        return [d for k in sorted(set(today) | set(pinned)) for d in _pinned(today.get(k), pinned.get(k), f"{where}.{k}")]
    if isinstance(today, list) and isinstance(pinned, list) and len(today) == len(pinned):
        return [d for i, (a, b) in enumerate(zip(today, pinned, strict=True)) for d in _pinned(a, b, f"{where}[{i}]")]
    if isinstance(today, float) and isinstance(pinned, (int, float)):
        return [] if today == pytest.approx(pinned, rel=1e-6, abs=1e-9) else [f"{where}: {today!r}, pinned {pinned!r}"]
    return [] if today == pinned else [f"{where}: {today!r}, pinned {pinned!r}"]


@needs_gmsh
def test_the_pages_fixture_is_what_the_reader_answers_today_on_the_public_open_hole_coupon(hole_result):
    """tests/fixtures/places/open-hole-answers.json is what the chat's place answers are tested with (tests/place-answer.test.ts): the
    reader's own answers, as the API returns them, on the public orthotropic open-hole coupon. Rewrite it with
    ANISOTROPY_WRITE_FIXTURES=1 uv run --extra mesh pytest tests/test_places.py -k fixture  after a change to what the reader writes."""
    fields, _ = hole_result
    asked = {
        "concentration": ({"concentration": {}}, "tangential"),
        "line": ({"from_hole": {"angle_deg": 90, "zero": "load"}, "radii": [1, 1.5, 2, 3]}, "laminate_sigma_load"),
        "edge": ({"hole_edge": {"zero": "load"}, "angles_deg": [0, 45, 90]}, "tangential"),
        "point": ({"point": [10, 125]}, "U"),
        "refused": ({"point": [10, 125], "through": {"ply": 99}}, "S11"),
    }
    made = {name: {"job_id": "job-public-open-hole", "quantity": quantity, **answer(fields, place, quantity)} for name, (place, quantity) in asked.items()}
    made = {name: {"answers": [], "refused": None, **body} for name, body in made.items()}
    if os.environ.get("ANISOTROPY_WRITE_FIXTURES") == "1":
        PAGE_FIXTURE.parent.mkdir(parents=True, exist_ok=True)
        PAGE_FIXTURE.write_text(json.dumps({"about": "The places reader's answers (ADR-0181), as POST /v1/coupon-jobs/{job_id}/at returns them, "
                                                     "on the public orthotropic open-hole coupon of fea/tests/test_places.py; written by its fixture "
                                                     "test", **made}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    pinned = json.loads(PAGE_FIXTURE.read_text(encoding="utf-8"))
    assert _pinned(made, {k: v for k, v in pinned.items() if k != "about"}) == []


HOLE_PAGE = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "studio-open-hole" / "fields.json.gz"


@needs_gmsh
def test_the_open_hole_page_the_question_banks_ask_on_is_the_products_own_result(tmp_path):
    """tests/fixtures/studio-open-hole/fields.json.gz is the result the question banks ask a value at a place of (page "hole-results",
    tests/assistant-questions/harness.ts): a public IM7/8552 [0/90]s open-hole coupon, 150 by 36 mm with a 6 mm hole, as the tension
    screen sends it and the product solves it, kept small. Rewrite it with  ANISOTROPY_WRITE_FIXTURES=1 uv run --extra mesh pytest
    tests/test_places.py -k page_the_question  after a change to the coupon's mesh or to what the fields hold."""
    import gzip

    from anisotropy_fea.abaqus_reader import read_deck
    from anisotropy_fea.femodel import build_model
    from anisotropy_fea.fields import field_data
    from anisotropy_fea.intake import FORM_VERSION, check_form, designation_for, read_values, spec_from_values
    from anisotropy_fea.kernel import solve_deck
    from anisotropy_fea.tension_input import complete_tension
    from anisotropy_fea.units import deck_units_of
    from anisotropy_fea.write_abaqus import write_abaqus

    completed, _ = complete_tension({"input": "tension", "test": "open-hole tension", "library": "im7-8552", "angles": [0, 90], "symmetric": "yes",
                                     "length": 150.0, "width": 36.0, "tab_length": 25.0, "hole_diameter": 6.0, "element_size": 6.0})
    (tmp_path / "values.json").write_text(json.dumps({"form_version": FORM_VERSION, **completed}), encoding="utf-8")
    checked = check_form(read_values(tmp_path / "values.json"))
    spec = spec_from_values(checked, designation_for(checked, tmp_path / "none"), "values.json")
    (tmp_path / "deck.inp").write_text(write_abaqus(build_model(spec)), encoding="utf-8")
    deck = read_deck(tmp_path / "deck.inp", deck_units_of(spec.units))
    fields = field_data(deck, solve_deck(deck), spec.units)
    if os.environ.get("ANISOTROPY_WRITE_FIXTURES") == "1":
        HOLE_PAGE.parent.mkdir(parents=True, exist_ok=True)
        HOLE_PAGE.write_bytes(gzip.compress(json.dumps(fields, separators=(",", ":")).encode("utf-8"), mtime=0))
    pinned = json.loads(gzip.decompress(HOLE_PAGE.read_bytes()))
    assert pinned["mesh"]["element_count"] == fields["mesh"]["element_count"] and pinned["mesh"]["angles"] == [0.0, 90.0, 90.0, 0.0]
    assert "Hole" in pinned["mesh"]["node_sets"]
    today, then = (one(f, {"concentration": {}}, "tangential")["value"] for f in (fields, pinned))
    assert today == pytest.approx(then, rel=1e-6)


def sheared(middles: bool = True) -> dict:
    """`small` with a shear through the thickness made by hand: in every element ply k carries tau_xz = 10 k on its bottom face, 10 k + 20
    on its top and, where the result keeps them, 10 k + 30 at its mid-height (a parabola, not the faces' straight line through 10 k + 10);
    tau_yz is a tenth of it. A result written before the middles were kept has none."""
    f = small()
    faces = [[[[10.0 * k, 1.0 * k], [10.0 * k + 20.0, 1.0 * k + 2.0]] for k in (1, 2, 3, 4)] for _ in range(4)]
    f["element"]["ply"]["transverse_shear_xy"] = faces
    f["element"]["ply"]["transverse_shear_12"] = faces
    if middles:
        mid = [[[10.0 * k + 30.0, 1.0 * k + 3.0] for k in (1, 2, 3, 4)] for _ in range(4)]
        f["element"]["ply"]["transverse_shear_xy_mid"] = mid
        f["element"]["ply"]["transverse_shear_12_mid"] = mid
    return f


def test_a_shear_inside_a_ply_is_read_on_its_parabola_through_the_faces_and_the_middle():
    """ADR-0181 amendment 6: the plies' equilibrium makes the shear through the thickness quadratic in each ply, so a height inside a ply
    is read on the parabola through its faces and its middle. Ply 2 spans z = -0.25 to 0; its faces hold 20 and 40, its middle 50."""
    f = sheared()
    middle = one(f, {"point": [5.0, 5.0], "through": {"z": -0.125}}, "tau_xz")
    assert middle["value"] == pytest.approx(50.0) and "parabola" in middle["method"] and "parabola" in middle["ply"]
    quarter = one(f, {"point": [5.0, 5.0], "through": {"z": -0.1875}}, "tau_xz")  # a quarter of the way up ply 2: s = 1/4
    assert quarter["value"] == pytest.approx(20.0 * 0.75 * 0.5 + 50.0 * 0.75 + 40.0 * 0.25 * -0.5)
    assert one(f, {"point": [5.0, 5.0], "through": {"z": -0.125}}, "tau_yz")["value"] == pytest.approx(5.0)
    assert one(f, {"point": [5.0, 5.0], "through": {"ply": 2, "face": "top"}}, "tau_xz")["value"] == pytest.approx(40.0)  # a face as before
    assert "straight line" in one(f, {"point": [5.0, 5.0], "through": {"z": -0.125}}, "S11")["method"]  # an in-plane stress is linear


def test_a_result_without_the_middles_reads_a_shear_inside_a_ply_on_the_straight_line_and_says_so():
    within = one(sheared(middles=False), {"point": [5.0, 5.0], "through": {"z": -0.125}}, "tau_xz")
    assert within["value"] == pytest.approx(30.0) and "straight line" in within["method"] and "parabola" not in within["method"]
