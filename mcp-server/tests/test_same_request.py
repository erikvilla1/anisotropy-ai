"""What the stand-in and the real-model check's grader count as one request (`same_request.py`, ADR-0121): the rules, and the one the API
does not hold itself (`api/tests/test_same_requests.py` holds the rest): a repair's number written as text reaches the API as a number,
since the server's own types read it."""

import json

import pytest

from conftest import FIXTURES
from same_request import number, plain_args, plain_change, plain_changes, plain_setup, same_rows


def test_text_that_is_a_number_is_that_number_and_other_text_stays():
    assert number("95") == 95 and number(" 0.8 ") == 0.8 and number("-30") == -30
    assert number("0.4 m") == "0.4 m" and number("naca-4412") == "naca-4412" and number("nan") == "nan" and number(7) == 7


def test_the_files_own_unit_is_left_out_but_a_spars_place_keeps_its_unit():
    wing = "preview_wing_shape_change"
    assert plain_change({"action": "add_rib", "at": "0.8", "unit": "m"}, wing) == {"action": "add_rib", "at": 0.8}
    assert plain_change({"action": "set", "size": "rib_spacing", "value": "400", "unit": "mm"}, wing) == {"action": "set", "size": "rib_spacing", "value": 400, "unit": "mm"}
    assert plain_change({"action": "set", "size": "rear_spar", "value": 0.3, "unit": "m"}, wing)["unit"] == "m", "a length from the leading edge"
    assert plain_changes([{"action": "feature", "feature": "ribs", "on": True, "sizes": {"rib_spacing": "0.4"}, "unit": "m"}], wing) \
        == [{"action": "feature", "feature": "ribs", "on": True, "sizes": {"rib_spacing": 0.4}}]
    assert plain_change({"action": "set", "size": "tab_length", "value": 200, "unit": "mm"}, "preview_shape_change") == {"action": "set", "size": "tab_length", "value": 200}


def test_a_repair_changes_own_unit_is_left_out_of_its_flat_arguments():
    sent = {"repair": "example", "action": "set", "quantity": "step_length", "value": 40, "unit": "mm"}
    assert plain_args(sent, "preview_repair_change") == {"repair": "example", "action": "set", "quantity": "step_length", "value": 40}


def test_a_setup_is_the_same_on_the_rows_named_and_the_plates_lists():
    held = {"form": {"ply_1": "45", "value": "1", "date": "2026-11-19"}, "plate": {"supports": [], "loads": [], "regions": []}}
    sent = {"form": {"ply_1": "45", "value": "1.0", "date": "2026-11-17", "filled_by": "A. Engineer"}, "plate": {"supports": [], "loads": []}}
    assert same_rows(sent, held, ["ply_1", "value"])
    assert not same_rows(sent, held, ["ply_1", "value", "date"])
    assert not same_rows({**sent, "plate": {"supports": [{"region": "Edge-Bottom"}]}}, held, ["ply_1"])


def test_a_repairs_number_written_as_text_reaches_the_api_as_a_number(call, fake):
    call(("preview_repair_shape_change", {"repair": "example", "changes": [{"action": "set", "size": "step_length", "value": "40", "unit": "mm"}]}),
         ("preview_repair_change", {"repair": "example", "action": "add_steps", "count": "2"}))
    shape, change = (body for _, path, body, _ in fake.calls if path in ("/v1/repairs/shape-changes", "/v1/repairs/changes"))
    assert shape["changes"][0]["value"] == 40 and not isinstance(shape["changes"][0]["value"], str)
    assert change["change"]["count"] == 2 and not isinstance(change["change"]["count"], str)



def test_a_setups_plies_given_as_an_angles_list_reach_the_api_as_the_ply_rows(call, fake):
    # as a client wrote it in the real-model check of 2026-12-02: the plies as check_setup's values name them, not as the workspace keeps them
    written = {"form": {"test": "unnotched tension", "angles": [45, 0, -45, 90], "symmetric": "yes", "library": "im7-8552", "control": "force",
                        "value": "20000"}}
    rows = {"form": {"test": "unnotched tension", "ply_1": "45", "ply_2": "0", "ply_3": "-45", "ply_4": "90", "symmetric": "yes",
                     "library": "im7-8552", "control": "force", "value": "20000"}}
    call(("suggest_change", {"setup": written}), ("suggest_change", {"setup": rows}))
    first, second = (body for _, path, body, _ in fake.calls if path == "/v1/workspace/suggestion")
    assert first == second and first["content"]["form"] == rows["form"]
    assert plain_setup(written) == rows and plain_args({"setup": written}, "suggest_change") == {"setup": rows}
    assert plain_setup({"form": {**rows["form"], "angles": [0]}})["form"]["angles"] == [0]  # the plies twice is no request the API answers alike
    refused = call(("suggest_change", {"setup": {"form": {**rows["form"], "angles": [0, 90]}}}))
    assert "gives the plies twice" in str(refused)

WRITTEN = [  # what a client's model sent in the real-model check of 2026-12-02, and what the API answers it with
    ("preview_shape_change", {"changes": [{"action": "set", "size": "tab_length", "value": 200, "unit": "mm"}]}, '"state":"fail"'),
    ("preview_wing_shape_change", {"wing": "example", "changes": [{"action": "set", "size": "rear_spar", "value": "95", "unit": "%"}]}, '"state":"fail"'),
    ("preview_wing_shape_change", {"wing": "example", "changes": [{"action": "add_rib", "at": "0.8", "unit": "m"}]}, '"ok":true'),
    ("preview_wing_shape_change", {"wing": "example", "changes": [{"action": "move_rib", "rib": 3, "at": 0.8, "unit": "m"}]}, '"ok":true'),
    ("preview_wing_shape_change", {"wing": "example", "changes": [{"action": "feature", "feature": "ribs", "on": True, "sizes": {"rib_spacing": "400"}, "unit": "mm"}]},
     "the ribs are there already: change their spacing, or add, move or remove a rib"),
    ("preview_wing_shape_change", {"wing": "example", "changes": [{"action": "feature", "feature": "ribs", "on": False},
                                                                  {"action": "feature", "feature": "ribs", "on": True, "sizes": {"rib_spacing": "0.4 m"}}]},
     "a rib spacing is a length: give its value"),
]


@pytest.mark.parametrize(("tool", "args", "says"), WRITTEN, ids=[json.dumps(w[1].get("changes"))[:60] for w in WRITTEN])
def test_a_change_as_a_client_wrote_it_is_answered_as_the_api_answers_it(call, tool, args, says):
    if tool == "preview_shape_change":
        args = {"setup": json.loads((FIXTURES / "shape-setup.json").read_text(encoding="utf-8"))["setup"], **args}
    answer = call((tool, args))[-1]
    text = answer if isinstance(answer, str) else json.dumps(answer, ensure_ascii=False, separators=(",", ":"))
    assert "not in this stand-in" not in text and says in text, text[:300]
