"""What a setup holds that its run does not take (ADR-0144 amendment 43): `run_rows.not_used` against the values the page sends."""

import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from anisotropy_api import main, planner, setup_tools
from anisotropy_api.main import app
from anisotropy_api.run_rows import another_case, not_used, refusals
from anisotropy_api.settings import ALL_TESTS_VARIABLE, RECORDING_VARIABLE

FORM = {"test": "unnotched tension", "units": "mm-MPa", "length": "250", "width": "25", "library": "im7-8552", "ply_1": "0", "ply_2": "90",
        "symmetric": "yes", "control": "displacement", "value": "1", "filled_by": "A. Engineer", "notes": "for the north site"}
OWN = {**{k: v for k, v in FORM.items() if k != "library"}, "own_E1": "150000", "own_E2": "9000", "own_G12": "5000", "own_nu12": "0.3"}


def missed(form, keys=None, every=False):
    return [(n.key, n.held, n.sent) for n in not_used(form, planner.run_values({"form": form, "plate": None}, every), keys)]


def test_a_setup_the_run_takes_whole_has_nothing_left_out():
    assert missed(FORM) == [] and missed(OWN) == []
    assert missed({**OWN, "own_F1t": "1800"}) == []


def test_an_own_constant_beside_a_library_material_is_not_used():
    assert missed({**FORM, "own_F1t": "1800", "width": "30"}) == [("own_F1t", "1800", None)]
    assert missed({**FORM, "own_F1t": "1800"}, ["width"]) == []  # only the rows asked about
    found = not_used({**FORM, "own_F1t": "1800"}, planner.run_values({"form": {**FORM, "own_F1t": "1800"}, "plate": None}, False))
    assert found[0].label == "Own material: F1t (MPa)"


@pytest.mark.parametrize("key, value", [("narrow_width", "12"), ("strain_length", "50"), ("mesh_nx", "40"), ("grips", "coupling"), ("criteria", "tsai-wu"),
                                        ("test", "four-point bending"), ("material_kind", "isotropic")])
def test_a_row_the_coupon_screen_leaves_to_the_software_is_not_used(key, value):
    assert (key, value, None) in missed({**FORM, key: value})


def test_what_a_run_takes_unsaid_is_not_a_difference():
    """The blank form's units, element size and overhang, the pulled coupon, its plies and every criterion go unsaid and are what is run."""
    assert missed({**FORM, "element_size": "2.0", "criteria": "all", "material_kind": "plies"}) == []
    assert missed({**FORM, "test": "three-point bending", "span": "100", "overhang": "0", "standard": "none"}) == []
    assert missed({**FORM, "test": "three-point bending", "span": "100", "standard": "ASTM D3039/D3039M-17"}, ["standard"]) != []
    assert missed({**FORM, "element_size": "1.5", "width": "25.0"}) == []  # sent, and one number however it is written


def test_a_value_sent_otherwise_than_held_is_named_with_what_was_sent():
    values = {**planner.run_values({"form": FORM, "plate": None}, False), "width": 20}
    assert [(n.key, n.held, n.sent) for n in not_used(FORM, values)] == [("width", "25", 20)]


def test_every_row_a_form_can_hold_is_judged_and_none_raises():
    """With every test offered the form sends each row it shows, so nothing it shows is left out."""
    for f in setup_tools._fields():
        form = {**FORM, f["key"]: (f.get("words") or ["1"])[0]}
        not_used(form, planner.run_values({"form": form, "plate": None}, False))
        if setup_tools._visible(f["key"], form):
            assert missed(form, [f["key"]], every=True) == [], f["key"]


# ---------------------------------------------------------------------------------- a plan's change that no run would take is stopped

def step(tool, quote, **given):
    return {"tool": tool, "args": {name: given.get(name) for name in planner.ARGS}, "quote": quote}


def checked(ask, *steps, form=FORM, every=False):
    return planner.check_plan({"steps": list(steps), "question": None, "unread": []}, ask, {"form": form, "plate": None}, every=every)


def test_one_strength_of_your_own_on_a_library_material_is_stopped_and_asked_about():
    """The evidence case: 1,800 MPa stood on the card and the run took the library's F1t. With the run or without it, the plan is stopped."""
    ask = "Set F1t to 1800 MPa and run it"
    change = step("material", "Set F1t to 1800 MPa", key="own_F1t", value="1800", unit="MPa")
    for steps in ((change, step("run", "run it")), (change,)):
        found = checked(ask, *steps)
        assert not found.ok and any("library's own values" in r for r in found.reasons), found.reasons
        assert "F1t of 1800 MPa would not be used" in found.asking and "E1, E2, G12 and nu12" in found.asking
    assert checked(ask, change, step("run", "run it"), form=OWN).ok  # an own ply takes it


def test_a_whole_ply_of_your_own_takes_the_library_materials_place_and_every_value_reaches_the_run():
    ask = "Use my own ply, E1 140 GPa, E2 8 GPa, G12 4 GPa, nu12 0.31, and run it"
    given = [("own_E1", "E1 140 GPa", "140", "GPa"), ("own_E2", "E2 8 GPa", "8", "GPa"), ("own_G12", "G12 4 GPa", "4", "GPa"), ("own_nu12", "nu12 0.31", "0.31", None)]
    found = checked(ask, *(step("material", q, key=k, value=v, unit=u) for k, q, v, u in given), step("run", "run it"), form={**FORM, "own_F1t": "2400"})
    assert found.ok, found.reasons
    made = setup_tools.change_setup({"form": {**FORM, "own_F1t": "2400"}, "plate": None}, [s["change"] for s in found.steps if s.get("change")])
    values = planner.run_values(made.content, False)
    assert "library" not in values and "own_F1t" not in values, "the strength kept from an earlier ply is not this one's"
    assert (values["own_E1"], values["own_E2"], values["own_G12"], values["own_nu12"]) == (140000, 8000, 4000, 0.31)


def test_another_whole_ply_of_your_own_keeps_no_strength_of_the_ply_before():
    ask = "Use my own ply, E1 40 GPa, E2 9 GPa, G12 5 GPa, nu12 0.3, and run it"
    steps = [step("material", q, key=k, value=v, unit=u) for k, q, v, u in
             [("own_E1", "E1 40 GPa", "40", "GPa"), ("own_E2", "E2 9 GPa", "9", "GPa"), ("own_G12", "G12 5 GPa", "5", "GPa"), ("own_nu12", "nu12 0.3", "0.3", None)]]
    for held, left in ((OWN, ""), ({**OWN, "own_E1": "40000"}, "2400")):  # another ply; the ply it holds, said again
        content = {"form": {**held, "own_F1t": "2400"}, "plate": None}
        found = checked(ask, *steps, step("run", "run it"), form=content["form"])
        assert found.ok, found.reasons
        made = setup_tools.change_setup(content, [s["change"] for s in found.steps if s.get("change")])
        assert made.content["form"].get("own_F1t", "") == left

def test_a_row_the_run_leaves_to_the_software_is_not_offered_and_is_stopped():
    offered = {r["key"] for r in planner.offered_rows({"form": FORM, "plate": None})}
    assert not offered & {"narrow_width", "strain_length", "tab_thickness", "criteria", "grips", "mesh_nx", "hole_radial", "material_kind"}
    assert {"width", "library", "own_F1t", "G13", "hole_diameter", "span", "element_size", "ply_1", "test"} <= offered
    assert "narrow_width" in {r["key"] for r in planner.offered_rows({"form": FORM, "plate": None}, every=True)}
    ask = "Set the narrow width to 12 mm and run it"
    change = step("size", "Set the narrow width to 12 mm", key="narrow_width", value="12", unit="mm")
    assert not checked(ask, change, step("run", "run it")).ok
    assert checked(ask, change, step("run", "run it"), every=True).ok  # there the run takes it


# ------------------------------------------------------------------------ the same stop where typed changes come in with no planner

@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv(RECORDING_VARIABLE, "off")
    monkeypatch.delenv(ALL_TESTS_VARIABLE, raising=False)
    with TestClient(app, headers={"X-Anisotropy-Actor": "assistant"}) as made:
        yield made


def previewed(client, *changes, form=FORM):
    answered = client.post("/v1/workspace/setup-changes", json={"content": {"form": form, "plate": {}}, "changes": list(changes)})
    assert answered.status_code == 200, answered.text
    return answered.json()


def row(key, value, **more):
    return {"action": "row", "key": key, "value": value, **more}


def test_an_outside_tool_is_told_that_an_own_strength_would_not_be_run(client):
    """The evidence case through the other door: the preview answered "1,800 MPa set", and the run took the library's F1t."""
    body = previewed(client, row("width", "30"), row("own_F1t", "1800", unit="MPa"))
    assert not body["ok"] and body["done"] == [] and [r["change"] for r in body["refused"]] == [2]
    assert "a run takes the library's own values for it, so Own material: F1t (MPa) would not be in it" in body["refused"][0]["reason"]
    assert "own_F1t" not in body["content"]["form"] and body["content"]["form"]["width"] == "25", "every change, or none"
    assert not previewed(client, row("own_F1t", "1800"), form={**FORM, "own_F1t": "1800"})["ok"], "set to what it holds, it is still not run"
    assert previewed(client, row("own_F1t", "1800"), form=OWN)["ok"]  # an own ply takes it


def test_a_row_left_to_the_software_is_refused_and_what_the_run_takes_is_not(client):
    body = previewed(client, row("narrow_width", "12"))
    assert not body["ok"]
    assert "the change would be shown and never used" in previewed(client, row("criteria", "tsai-wu"))["refused"][0]["reason"]
    assert previewed(client, row("width", "30"), row("element_size", "1.5"), row("library", ""))["ok"]
    for layup in ("[45/0/-45/90]s", "[45/0/-45/90/0]"):  # a plan's layup, in the approval's comparison: its plies and Symmetric are sent
        made = setup_tools.change_setup({"form": FORM, "plate": None}, [{"action": "layup", "value": layup}])
        assert made.ok and refusals(made.content["form"], planner.run_values(made.content, False), [{"action": "layup", "value": layup}]) == []


def test_a_whole_own_ply_is_taken_once_the_library_material_is_left_blank(client):
    ply = [row("own_E1", "140000"), row("own_E2", "8000"), row("own_G12", "4000"), row("own_nu12", "0.31")]
    assert [r["change"] for r in previewed(client, *ply)["refused"]] == [1, 2, 3, 4]
    body = previewed(client, row("library", ""), *ply)
    assert body["ok"] and planner.run_values(body["content"], False)["own_E1"] == 140000


def test_with_every_test_on_the_run_takes_each_row_shown(client, monkeypatch):
    monkeypatch.setattr("anisotropy_api.main._every_test", lambda request: True)
    assert previewed(client, row("criteria", "tsai-wu"))["ok"]


def test_a_plates_rows_reach_its_run():
    """Every row a plate shows and a change sets is sent as set, so this stop refuses no plate its change."""
    form = {"test": "plate", "units": "mm-MPa", "length": "250", "width": "100", "library": "im7-8552", "ply_1": "0", "ply_2": "90", "symmetric": "yes"}
    content = {"form": form, "plate": {"supports": [], "loads": [], "regions": []}}
    for offer in planner.offered_rows(content):
        if offer["key"].startswith("own_"):
            continue  # beside a library material the package's check refuses the two together, in words
        value = {"number": "2", "choice": (offer.get("choices") or [""])[-1]}.get(offer["kind"], "2")
        made = setup_tools.change_setup(content, [row(offer["key"], value)])
        if made.ok:
            assert refusals(made.content["form"], planner.run_values(made.content, False), [row(offer["key"], value)]) == [], offer["key"]


# ----------------------------------------------------------------------------------------- a whole setup the workspace does not run yet

LOAD = ("Pull it at 0.5 mm and run it", ("setting", "0.5 mm", {"key": "value", "value": "0.5", "unit": "mm"}), ("run", "run it", {}))
KEPT_FROM_BEFORE = [({"test": "four-point bending", "span": "60", "load_span": "20", "overhang": "10"}, "a four-point bending coupon", "Which test should it run"),
                    ({"test": "unnotched compression"}, "an unnotched compression coupon", "Which test should it run"),
                    ({"test": "in-plane shear"}, "an in-plane shear coupon", "Which test should it run"),
                    ({"material_kind": "isotropic", "own_E": "70000", "own_nu": "0.3"}, "a coupon of one isotropic material", "Start a new coupon with its plies"),
                    ({"narrow_width": "13", "radius": "76"}, "a dog-bone coupon", "Start a new coupon with its plies")]


def planned(form, ask, *steps, every=False):
    raw = {"steps": [{"tool": tool, "args": {name: given.get(name) for name in planner.ARGS}, "quote": quote} for tool, quote, given in steps], "question": None, "unread": []}
    return planner.check_plan(raw, ask, {"form": form, "plate": None}, every=every)


@pytest.mark.parametrize("rows, named, then", KEPT_FROM_BEFORE, ids=[k[1] for k in KEPT_FROM_BEFORE])
def test_a_plan_does_not_run_a_plain_strip_for_a_setup_of_another_kind(rows, named, then):
    """Changing the load alone passed every check, and the answer was a pulled strip's."""
    held = planned({**FORM, "standard": "none", **rows}, *LOAD)
    assert held.question and not held.steps and not held.reasons, held.reasons
    assert f"This setup is {named}, which this workspace does not run yet" in held.question and then in held.question
    ran = planned({**FORM, "standard": "none"}, *LOAD)
    assert ran.question is None and [s["tool"] for s in ran.steps if s["tool"] in ("setting", "run")] == ["setting", "run"], ran.reasons


def test_such_a_setup_runs_once_its_test_is_one_offered_or_every_test_is_on():
    four = {**FORM, "standard": "none", **KEPT_FROM_BEFORE[0][0]}
    ask = "Make it an unnotched tension test and run it"
    made = planned(four, ask, ("setting", "unnotched tension", {"key": "test", "value": "unnotched tension"}), ("run", "run it", {}))
    assert made.question is None and not made.reasons and "run" in [s["tool"] for s in made.steps]
    assert planned(four, *LOAD, every=True).question is None
    kept = planned(four, "Pull it at 0.5 mm", LOAD[1])
    assert kept.question is None and not kept.reasons, "a change alone runs nothing"


def test_only_a_setup_the_workspace_runs_has_no_other_case():
    for test in ("", *setup_tools.coupon_tests()):
        assert another_case({**FORM, "test": test}) is None
    assert another_case({**FORM, "material_kind": "plies"}) is None


def test_a_plan_kept_from_before_stops_at_its_check():
    """An approval of a plan made before plans asked: nothing is checked or started for a pulled strip in its place."""
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(settings=SimpleNamespace(all_tests=False))))
    steps = [{"n": 1, "tool": "check", "state": "planned", "note": None}, {"n": 2, "tool": "run", "state": "planned", "note": None}]
    content = {"form": {**FORM, "test": "four-point bending"}, "plate": None}
    assert main._check_and_run(request, "studio", None, None, steps, content, None, None) == (None, None)
    assert steps[0]["state"] == "failed" and "four-point bending coupon" in steps[0]["note"] and steps[1]["state"] == "skipped"


# ----------------------------------------------------------------------------------------- the page's own reading is held to the same

PAGE = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "setup-tools" / "run-rows.json"


def test_the_page_compares_a_setup_with_its_run_as_this_does():
    """`tests/run-rows.test.ts` holds the page's `notUsed` to these: every row of the form, on each coupon the workspace offers and a plate."""
    base = {k: v for k, v in FORM.items() if k not in ("filled_by", "notes")}
    forms = {"library": base, "own": {k: v for k, v in OWN.items() if k not in ("filled_by", "notes")}, "blank test": {k: v for k, v in base.items() if k != "test"},
             "open hole": {**base, "test": "open-hole tension", "hole_diameter": "6"}, "bending": {**base, "test": "three-point bending", "span": "100", "standard": "none"},
             "inches": {**base, "units": "in-ksi", "length": "10", "width": "1"}, "plate": {**base, "test": "plate"}}
    cases = []
    for name, form in forms.items():
        for f in setup_tools._fields():
            for value in (f.get("words") or ["7", str(f.get("default") or "3.5")]):
                held = {**form, f["key"]: value}
                if f["key"] in ("test", "units") and name == "plate":
                    continue
                every = [n.key for n in not_used(held, planner.run_values({"form": held, "plate": None}, False))]
                cases.append([name, f["key"], value, every])
    ours = {"forms": forms, "cases": cases}
    if os.environ.get("ANISOTROPY_WRITE_FIXTURES") == "1":
        rows = ",\n".join("  " + json.dumps(c, ensure_ascii=False) for c in cases)
        PAGE.write_text(f'{{\n "forms": {json.dumps(forms, ensure_ascii=False)},\n "cases": [\n{rows}\n ]\n}}\n', encoding="utf-8")
    assert json.loads(PAGE.read_text(encoding="utf-8")) == ours, "run this test with ANISOTROPY_WRITE_FIXTURES=1 if the change is meant"
