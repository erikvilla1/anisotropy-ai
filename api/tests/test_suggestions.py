"""One suggestion after a result (ADR-0152): the lowest margin read from a result's summary as the chat reads it, the changes the written
rules offer for it, the one whose preview raises R the most, and the route that previews them through the live solver. The rules are
tested on summaries written here and a stand-in preview; the route tests ask the fea package's own kernel through a warm worker, so they
need the fea environment."""

import json
import math
import re
import shutil
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from anisotropy_api import setup_tools
from anisotropy_api import suggestions as rules
from anisotropy_api.coupon_jobs import FEA, studio_command
from anisotropy_api.live import LiveSolver
from anisotropy_api.main import app
from anisotropy_api.settings import ALL_TESTS_VARIABLE, RECORDING_VARIABLE

from test_shape_tools import COUPON, HELD_PLATE, with_form

QUASI = with_form(COUPON, ply_1="45", ply_2="0", ply_3="-45", ply_4="90")
FORCED = with_form(QUASI, control="force", value="20000")
# the page's example coupon (`exampleForm` in lib/studio-form.ts, its rows that are not blank): the question banks' results page
EXAMPLE = {"form": {"date": "2026-11-19", "units": "mm-MPa", "test": "unnotched tension", "standard": "none",
                    "size_from": "the public IM7/8552 check fea/checks/unnotched-im7-8552/", "team_model": "not built yet", "test_data": "none",
                    "length": "250", "width": "25", "tab_length": "56", "overhang": "0", "hole_circumferential": "32", "hole_radial": "6",
                    "hole_ring": "2", "hole_growth": "1.2", "material_kind": "plies", "ply_1": "45", "ply_2": "0", "ply_3": "-45", "ply_4": "90",
                    "symmetric": "yes", "library": "im7-8552", "G13": "4688.43", "G23": "3000", "criteria": "all", "control": "displacement",
                    "value": "1", "element_size": "2", "grips": "coupling", "region": "tabs"},
           "plate": {"supports": [], "loads": [], "regions": []}}


def fpf(ply: int, angle: float, mode: str, factor: float, **more) -> dict:
    return {"factor": factor, "index": 1 / factor, "fails": factor < 1, "ply": ply, "angle": angle, "face": None, "mode": mode,
            "tied_plies": more.pop("tied", [ply]), "label": f"Coupon-1.{more.pop('element', 374)}", "place": "7.1 mm from the nearer tab line", **more}


def summary(rows: dict, *, earliest: str = "tsai_hill", basis: str = "gauge", control: str = "force", followed: bool = False) -> dict:
    table = {"fpf_gauge" if basis == "gauge" else "fpf": rows, **({"fpf": rows} if basis == "gauge" else {})}
    return {"verdict": {"basis": basis, "earliest": earliest, "factor": rows[earliest]["factor"], "fails": rows[earliest]["fails"], "outside_earlier": None},
            "applied": {"control": control, "value": 1.0, "unit": "mm" if control == "displacement" else "N"}, "followed": followed, **table}


# A quasi-isotropic coupon whose 90° plies crack first, by Tsai-Hill and by maximum stress (the shape of a real preview's answer).
CRACKS = summary({"max_stress": fpf(4, 90.0, "transverse tension", 0.8380, tied=[4, 5]), "tsai_hill": fpf(4, 90.0, "interactive", 0.8377, tied=[4, 5])})


# ------------------------------------------------------------------------------------------- the lowest margin

def test_the_lowest_margin_is_the_verdicts_criterion_on_its_basis_with_the_mode_that_drives_it():
    lowest = rules.lowest_margin(CRACKS)
    assert lowest["criterion"] == "tsai_hill" and lowest["name"] == "Tsai-Hill" and lowest["factor"] == 0.8377 and lowest["fails"]
    assert (lowest["ply"], lowest["angle"], lowest["tied_plies"], lowest["element"]) == (4, 90.0, [5], 374)
    assert lowest["mode"] == "interactive" and lowest["driver"] == "transverse tension"  # Tsai-Hill names no mode: maximum stress does
    assert lowest["basis_words"] == "the gauge section" and lowest["measure"] == "factor"


def test_an_interactive_criterion_with_no_mode_beside_it_has_no_driver_and_nonlinear_geometry_is_judged_by_its_index():
    alone = rules.lowest_margin(summary({"tsai_hill": fpf(4, 90.0, "interactive", 1.2)}))
    assert alone["driver"] is None
    other_ply = rules.lowest_margin(summary({"tsai_hill": fpf(4, 90.0, "interactive", 1.2), "max_stress": fpf(1, 45.0, "in-plane shear", 1.3)}))
    assert other_ply["driver"] is None  # a mode of a ply at another angle is not this ply's
    followed = rules.lowest_margin(summary({"max_stress": fpf(1, 0.0, "longitudinal tension", 2.0)}, earliest="max_stress", followed=True))
    assert followed["measure"] == "index" and followed["driver"] == "longitudinal tension"


def test_a_result_with_no_answer_gives_no_lowest_margin():
    assert rules.lowest_margin(None) is None
    assert rules.lowest_margin({"applied": {}}) is None
    assert rules.lowest_margin({"verdict": {"basis": "gauge", "earliest": "tsai_wu"}, "fpf_gauge": {}}) is None


def test_a_rise_is_more_than_one_percent_of_r_or_a_fall_of_the_index():
    before = rules.lowest_margin(CRACKS)
    assert rules.raises(before, {**before, "factor": 0.8377 * 1.0101})
    assert not rules.raises(before, {**before, "factor": 0.8377 * 1.0099})
    index = {**before, "measure": "index", "index": 0.5}
    assert rules.raises(index, {**index, "index": 0.49}) and not rules.raises(index, {**index, "index": 0.4996})


# ------------------------------------------------------------------------------------------- how the part is loaded

def test_the_loading_is_read_from_the_coupons_control_and_the_plates_lists():
    assert rules.loading_of(FORCED, CRACKS) == "force"
    assert rules.loading_of(QUASI, summary(CRACKS["fpf_gauge"], control="displacement")) == "travel"
    assert rules.loading_of(HELD_PLATE, {}) == "force" and rules.pulled_along_its_length(HELD_PLATE, "force")
    pressed = setup_tools.change_setup(HELD_PLATE, [{"action": "unload", "region": "Edge-Top"}, {"action": "pressure", "region": "Face", "value": "0.05"}]).content
    assert rules.loading_of(pressed, {}) == "pressure" and not rules.pulled_along_its_length(pressed, "pressure")
    moved = setup_tools.change_setup(HELD_PLATE, [{"action": "move", "region": "Edge-Top", "dof": 2, "value": "1"}]).content
    assert rules.loading_of(moved, {}) == "travel"
    sideways = setup_tools.change_setup(HELD_PLATE, [{"action": "force", "region": "Edge-Right", "dof": 1, "value": "500"}]).content
    assert not rules.pulled_along_its_length(sideways, "force")  # a force across the width is not spread by a wider plate


# ------------------------------------------------------------------------------------------- the rules

def titles(found) -> list[tuple[str, str | None]]:
    assert not isinstance(found, str), found
    return [(c.title, c.refused) for c in found]


def test_a_ply_that_cracks_across_its_fibres_under_a_force_gets_plies_along_the_load_and_a_wider_part():
    found = rules.candidates(FORCED, rules.lowest_margin(CRACKS), "force")
    assert titles(found) == [("Add two 0° plies", None), ("Turn plies 4 and 5 from 90° to 0°", "it would leave fewer than 10 % of the plies at 90°"),
                             ("Make it 25 % wider", None)]
    add, _, wider = found
    assert add.kind == "plies" and add.changes == [{"action": "row", "key": "ply_5", "value": "0"}]
    assert add.layup == ("[45/0/−45/90]s", "[45/0/−45/90/0]s") and "They go in at the middle of the stack." in add.why
    assert wider.kind == "shape" and wider.changes == [{"action": "scale", "size": "width", "factor": "1.25"}]


def test_fibres_that_fail_get_more_fibres_at_their_angle_in_pm_pairs_and_shear_gets_45_degree_pairs():
    fibres = rules.lowest_margin(summary({"max_stress": fpf(2, 0.0, "longitudinal tension", 0.9, tied=[2, 7])}, earliest="max_stress"))
    assert titles(rules.candidates(FORCED, fibres, "pressure")) == [("Add two 0° plies", None)]  # a pressure on a coupon: no wider part
    angled = with_form(FORCED, ply_1="30", ply_2="-30", ply_3="90", ply_4="0")
    at_30 = rules.lowest_margin(summary({"max_stress": fpf(1, 30.0, "longitudinal tension", 0.9, tied=[1, 8])}, earliest="max_stress"))
    plies = rules.candidates(angled, at_30, "force")[0]
    assert plies.title == "Add four plies at 30° and −30°" and "± pairs" in plies.why
    assert plies.changes == [{"action": "row", "key": "ply_5", "value": "30"}, {"action": "row", "key": "ply_6", "value": "-30"}]
    shear = rules.lowest_margin(summary({"max_stress": fpf(2, 0.0, "in-plane shear", 0.9, tied=[2, 7])}, earliest="max_stress"))
    assert [c.title for c in rules.candidates(FORCED, shear, "force")] == ["Add four plies at 45° and −45°", "Make it 25 % wider"]


def test_with_no_mode_to_go_by_both_directions_are_tried_and_a_plus_minus_ply_is_never_turned_alone():
    alone = rules.lowest_margin(summary({"tsai_hill": fpf(1, 45.0, "interactive", 0.9, tied=[1, 8])}))
    assert [c.title for c in rules.candidates(FORCED, alone, "force")] == ["Add four plies at 45° and −45°", "Make it 25 % wider"]  # along and across are one pair
    across_45 = rules.lowest_margin(summary({"max_stress": fpf(1, 45.0, "transverse tension", 0.9, tied=[1, 8])}, earliest="max_stress"))
    assert not any(c.title.startswith("Turn") for c in rules.candidates(FORCED, across_45, "force"))


def test_a_pressure_puts_plies_on_the_outside_and_a_stack_stated_whole_takes_them_mirrored():
    bending = rules.candidates(with_form(FORCED, ply_1="0", ply_2="90", ply_3="", ply_4=""),
                               rules.lowest_margin(summary({"max_stress": fpf(1, 0.0, "longitudinal tension", 0.9, tied=[1, 4])}, earliest="max_stress")), "pressure")[0]
    assert bending.layup == ("[0/90]s", "[0/0/90]s") and "on the outside" in bending.why
    whole = with_form(FORCED, ply_1="0", ply_2="90", ply_3="90", ply_4="0", symmetric="no")
    found = rules.candidates(whole, rules.lowest_margin(summary({"max_stress": fpf(2, 90.0, "transverse tension", 0.9, tied=[2, 3])}, earliest="max_stress")), "force")
    assert found[0].layup == ("[0/90/90/0]", "[0/90/0/0/90/0]")
    outside = rules._added(["0", "90", "90", "0"], False, [Decimal(45), Decimal(-45)], True)
    assert outside == ["45", "-45", "0", "90", "90", "0", "-45", "45"]


def test_a_change_keeps_the_laminates_shape_and_the_forms_ply_rows():
    rows = rules.MAX_PLY_ROWS
    assert rows == 20 == sum(1 for field in setup_tools._fields() if re.fullmatch(r"ply_\d+", field["key"]))  # the form's own rows
    two = rules.lowest_margin(summary({"max_stress": fpf(2, 90.0, "transverse tension", 0.9, tied=[2, 3])}, earliest="max_stress"))
    turned = [c for c in rules.candidates(with_form(FORCED, ply_3="", ply_4="", ply_1="0", ply_2="90"), two, "force") if c.title.startswith("Turn")]
    assert turned[0].refused == "it would leave every ply at one angle"
    full = with_form(FORCED, **{f"ply_{i}": "0" if i % 2 else "90" for i in range(1, rows + 1)})
    every = rules.candidates(full, rules.lowest_margin(summary({"max_stress": fpf(rows, 90.0, "transverse tension", 0.9, tied=[rows, rows + 1])}, earliest="max_stress")), "force")
    assert every[0].refused == "the form holds 20 ply rows, and this would need 21"
    assert rules.keeps_its_shape([Decimal(a) for a in (0, 90, 45, -45)] * 2, [Decimal(a) for a in (0, 90, 45, -45, 0, 0)] * 2) is None


def test_a_set_travel_an_isotropic_coupon_and_a_result_of_another_setup_get_no_candidate_with_the_reason():
    assert rules.candidates(QUASI, rules.lowest_margin(CRACKS), "travel") == rules.TRAVEL
    iso = with_form(FORCED, material_kind="isotropic")
    assert rules.candidates(iso, rules.lowest_margin(CRACKS), "pressure") == "the material is isotropic: it has no plies to add or turn"
    assert [c.title for c in rules.candidates(iso, rules.lowest_margin(CRACKS), "force")] == ["Make it 25 % wider"]
    other = rules.lowest_margin(summary({"max_stress": fpf(4, 45.0, "transverse tension", 0.9)}, earliest="max_stress"))
    assert rules.candidates(FORCED, other, "force").startswith("the result is not of this setup")
    gap = with_form(FORCED, ply_2="")
    assert rules.candidates(gap, rules.lowest_margin(CRACKS), "pressure") == "the ply rows have a gap: fill them from Ply 1 up first"


# ------------------------------------------------------------------------------------------- the suggestion, on a stand-in preview

def stand_in(answers: dict[str, dict | None]):
    """A preview that answers each setup by its layup and width: `answers` maps "layup|width" to a summary (None: the check stops it)."""
    asked = []

    def preview(content):
        form = setup_tools.form_of(content)
        key = "/".join(form.get(f"ply_{i}", "") for i in range(1, rules.MAX_PLY_ROWS + 1) if form.get(f"ply_{i}")) + "|" + (form.get("width") or "")
        asked.append(key)
        summary_of = answers[key]
        checklist = {"state": "ready" if summary_of else "blocked", "items": [] if summary_of else [{"id": "laminate", "label": "Laminate", "state": "fail", "message": "not symmetric"}],
                     "built": [{"row": "width", "value": 25.0, "reason": "the standard"}]}
        return rules.Previewed(summary_of, checklist)

    return preview, asked


def raised(factor: float, ply: int = 4) -> dict:
    return summary({"max_stress": fpf(ply, 90.0, "transverse tension", factor + 0.001), "tsai_hill": fpf(ply, 90.0, "interactive", factor)})


def test_the_largest_rise_is_offered_with_its_lines_and_every_candidate_tried():
    preview, asked = stand_in({"45/0/-45/90|": CRACKS, "45/0/-45/90/0|": raised(1.4053), "45/0/-45/90|31.25": raised(1.0471)})
    out = rules.suggest(FORCED, preview, parallel=2)
    assert out["state"] == "suggested" and out["previews"] == 3 and len(asked) == 3
    picked = out["suggestion"]
    assert picked["title"] == "Add two 0° plies" and picked["rows"] == [{"action": "row", "key": "ply_5", "value": "0"}]
    assert picked["done"] == ["Ply 5: blank → 0"] and picked["after"]["factor"] == 1.4053 and picked["layup"] == {"before": "[45/0/−45/90]s", "after": "[45/0/−45/90/0]s"}
    assert [(t["title"], t["state"]) for t in out["tried"]] == [("Add two 0° plies", "raises"), ("Turn plies 4 and 5 from 90° to 0°", "refused"),
                                                               ("Make it 25 % wider", "raises")]
    assert out["tried"][2]["after"]["factor"] == 1.0471 and out["lowest"]["factor"] == 0.8377 and out["loading"] == "force"


def test_a_wider_part_is_offered_when_it_rises_most_with_the_arithmetic_of_its_size():
    preview, _ = stand_in({"45/0/-45/90|": CRACKS, "45/0/-45/90/0|": raised(0.84), "45/0/-45/90|31.25": raised(1.0471)})
    picked = rules.suggest(FORCED, preview)["suggestion"]
    assert picked["kind"] == "shape" and picked["done"] == ["Width (mm): blank → 31.25 (the chosen 25 × 1.25)"]
    assert picked["rows"] == [{"action": "row", "key": "width", "value": "31.25"}]


def test_no_rise_a_refusal_by_the_check_an_unsolved_setup_and_no_answer_each_say_so():
    preview, _ = stand_in({"45/0/-45/90|": CRACKS, "45/0/-45/90/0|": raised(0.84), "45/0/-45/90|31.25": None})
    out = rules.suggest(FORCED, preview)
    assert out["state"] == "none" and out["suggestion"] is None and out["reason"] == "none of the changes the rules offer raises R by more than 1 %"
    assert out["tried"][0]["state"] == "no_rise" and out["tried"][2]["reason"] == "the setup check refuses it: Laminate: not symmetric"
    unsolved, _ = stand_in({"45/0/-45/90|": None})
    assert rules.suggest(FORCED, unsolved) | {"seconds": 0} == {
        "state": "unsolved", "lowest": None, "suggestion": None, "tried": [], "reason": "Laminate: not symmetric", "loading": None,
        "digest": setup_tools.content_digest(FORCED), "previews": 1, "seconds": 0}
    no_criterion, _ = stand_in({"45/0/-45/90|": {"applied": {"control": "force"}}})
    assert rules.suggest(FORCED, no_criterion)["state"] == "no_answer"
    travel, asked = stand_in({"45/0/-45/90|": summary(CRACKS["fpf_gauge"], control="displacement")})
    out = rules.suggest(QUASI, travel)
    assert out["state"] == "none" and out["reason"] == rules.TRAVEL and asked == ["45/0/-45/90|"]  # nothing else is previewed


def test_every_candidate_refused_before_a_preview_says_each_reason():
    full = {f"ply_{i}": "0" if i % 2 else "90" for i in range(1, rules.MAX_PLY_ROWS + 1)}
    pressed = setup_tools.change_setup(with_form(HELD_PLATE, **full), [{"action": "unload", "region": "Edge-Top"},
                                                                         {"action": "pressure", "region": "Face", "value": "0.05"}]).content
    fibres = summary({"max_stress": fpf(1, 0.0, "longitudinal tension", 0.9, tied=[1, 2 * rules.MAX_PLY_ROWS])}, earliest="max_stress", basis="whole")
    preview, asked = stand_in({"/".join(full.values()) + "|25": fibres})
    out = rules.suggest(pressed, preview)
    assert out["state"] == "none" and out["previews"] == 1 and len(asked) == 1
    assert out["reason"] == "Add two 0° plies: the form holds 20 ply rows, and this would need 21"


# ------------------------------------------------------------------------------------------- the route, on the fea package's own kernel

needs_fea = pytest.mark.skipif(shutil.which("uv") is None or not (FEA / ".venv").is_dir(),
                               reason="the fea environment is not installed (cd fea && uv sync)")
client = TestClient(app, headers={"X-Anisotropy-Actor": "assistant"})  # no lifespan: nothing is recorded
STAND_IN = FEA.parent / "tests" / "fixtures" / "suggestion" / "answers.json"


@pytest.fixture(scope="module")
def warm(tmp_path_factory):
    live = LiveSolver(studio_command(), tmp_path_factory.mktemp("suggestion") / "live", 1, timeout_s=120.0, wait_s=120.0)
    yield live
    live.close()


@pytest.fixture
def solving(warm, monkeypatch):
    monkeypatch.setenv(RECORDING_VARIABLE, "off")
    monkeypatch.setattr(app.state, "live", warm, raising=False)
    monkeypatch.setattr(app.state, "settings", None, raising=False)
    monkeypatch.delenv(ALL_TESTS_VARIABLE, raising=False)  # a customer: the tension screen's coupon, and a plate on the model tree
    return client


@needs_fea
def test_a_coupon_under_a_force_is_offered_two_0_degree_plies_by_the_kernels_own_previews(solving):
    body = solving.post("/v1/workspace/suggestion", json={"content": FORCED}).json()
    assert body["state"] == "suggested" and body["loading"] == "force" and body["previews"] == 3
    lowest, picked = body["lowest"], body["suggestion"]
    assert (lowest["name"], lowest["ply"], lowest["angle"], lowest["driver"], lowest["basis"], lowest["fails"]) == ("Tsai-Hill", 4, 90.0, "transverse tension", "gauge", True)
    assert picked["title"] == "Add two 0° plies" and picked["rows"] == [{"action": "row", "key": "ply_5", "value": "0"}]
    assert picked["after"]["factor"] > lowest["factor"] * 1.5 and not picked["after"]["fails"]
    assert [t["title"] for t in body["tried"]] == ["Add two 0° plies", "Turn plies 4 and 5 from 90° to 0°", "Make it 25 % wider"]
    wider = body["tried"][2]["after"]["factor"]
    # under a force the stress falls with the width, as the kernel says to within its mesh, which gains elements across the width with it
    assert wider == pytest.approx(lowest["factor"] * 1.25, rel=1e-3)


@needs_fea
def test_a_customers_coupon_under_its_set_travel_gets_no_change_and_the_reason(solving):
    body = solving.post("/v1/workspace/suggestion", json={"content": COUPON}).json()
    assert body["state"] == "none" and body["loading"] == "travel" and body["reason"] == rules.TRAVEL and body["previews"] == 1
    assert body["lowest"]["ply"] == 2 and body["lowest"]["angle"] == 90.0


@needs_fea
def test_a_held_plate_is_offered_a_change_and_says_its_lowest_margin_is_at_a_held_corner(solving):
    body = solving.post("/v1/workspace/suggestion", json={"content": HELD_PLATE}).json()
    assert body["state"] == "suggested" and body["lowest"]["basis"] == "whole" and body["lowest"]["at_held_corner"]
    assert body["suggestion"]["title"] == "Add two 0° plies" and body["suggestion"]["after"]["factor"] > body["lowest"]["factor"]


@needs_fea
def test_the_stand_in_answers_are_the_apis_own(solving):
    """`tests/fixtures/suggestion/answers.json` is what the MCP server's tests and questions and the question banks' page are answered
    with: each must be what the API answers with the kernel's own previews, but for the seconds."""
    held = json.loads(STAND_IN.read_text(encoding="utf-8"))
    assert [held[name]["content"] for name in ("forced", "travel", "plate", "example")] == [FORCED, COUPON, HELD_PLATE, EXAMPLE]
    for name in ("forced", "travel", "plate", "example"):
        body = solving.post("/v1/workspace/suggestion", json={"content": held[name]["content"]}).json()
        answer, kept = {**body, "seconds": None}, {**held[name]["answer"], "seconds": None}
        assert same(answer, kept), (name, answer, kept)


def same(a, b) -> bool:
    """Equal but for the last digits of a float: another machine's BLAS sums in another order (seen on CI, 1e-14 apart)."""
    if isinstance(a, float) or isinstance(b, float):
        return isinstance(a, int | float) and isinstance(b, int | float) and math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12)
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b, strict=True))
    return a == b


def test_without_the_solver_no_change_is_suggested_and_no_folder_is_named(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(app.state, "live", LiveSolver(None, tmp_path / "live", 0), raising=False)
    monkeypatch.setattr(app.state, "settings", None, raising=False)
    answer = client.post("/v1/workspace/suggestion", json={"content": FORCED})
    assert answer.status_code == 503 and answer.json()["detail"] == "The preview could not run here, so no change is suggested. Try again in a minute."
    assert "a suggestion's preview was not solved" in capsys.readouterr().out


def test_the_route_refuses_a_request_with_no_setup_or_no_actor():
    assert client.post("/v1/workspace/suggestion", json={}).status_code == 422
    assert client.post("/v1/workspace/suggestion", json={"content": {"plate": {}}}).status_code == 422
    assert TestClient(app).post("/v1/workspace/suggestion", json={"content": FORCED}).status_code == 422  # no actor
