"""A model reads a loose question about a result into a fixed request (ADR-0100): what the model is shown, the schema it answers in, the
guard on each way a reading can go wrong, the Claude writer behind a stand-in client, and the endpoint. Nothing here calls a model, and
nothing here holds a value of a result."""

import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from anisotropy_api.assistant import QUESTION_SYSTEM, ClaudeAssistant, TemplateAssistant
from anisotropy_api.main import app
from anisotropy_api.result_questions import QUANTITIES, fibres_of, model_view, question_guard, question_schema
from anisotropy_api.settings import DATABASE_VARIABLE, RECORDING_VARIABLE

from conftest import TEST_URL, needs_test_database, instructions

ANGLES = [45, 0, -45, 90, 90, -45, 0, 45]
PLIES = [{"ply": i + 1, "angle": float(a)} for i, a in enumerate(ANGLES)]
OFFERED = list(QUANTITIES)


def view_of(message, gauge=True, picked=False):
    return model_view(message, OFFERED, PLIES, gauge, picked)


def answer(kind="extreme", quantities=("S12",), plies=(), element=None, here=False, sense="magnitude", region="default", question=None):
    return {"kind": kind, "quantities": list(quantities), "plies": list(plies), "element": element, "here": here, "sense": sense, "region": region,
            "question": question}


def kept(message, raw, **offer):
    return question_guard(raw, message, view_of(message, **offer))


# --------------------------------------------------------------------------------------------- what the model sees and answers in

def test_the_model_is_shown_the_message_and_the_offer_and_no_result():
    view = view_of("where is the shear highest?", picked=True)
    assert set(view) == {"message", "quantities", "plies", "regions", "element_clicked", "places", "place_quantities"}
    assert [q["key"] for q in view["quantities"]] == OFFERED and all(q["words"] for q in view["quantities"])
    assert view["plies"][1] == {"ply": 2, "angle": 0.0, "fibres": "along y, the length"} and view["element_clicked"] is True
    assert [r["key"] for r in view["regions"]] == ["default", "gauge", "whole"]
    assert [r["key"] for r in view_of("x", gauge=False)["regions"]] == ["default", "whole"]  # no gauge section, none on offer


def test_each_ply_is_shown_where_its_fibres_lie_counted_from_the_length_as_the_page_counts():
    """The page counts a ply's angle from y, the length (ADR-0065); a ply named by its fibres' direction is read from these words, never
    from an angle the model counts from x (ADR-0100 amendment 4)."""
    view = model_view("the stress in the top ply with fibres along y", OFFERED, [{"ply": 1, "angle": 90.0}, {"ply": 2, "angle": 0.0},
                                                                                {"ply": 3, "angle": 0.0}, {"ply": 4, "angle": 90.0}], True, False)
    assert [p["fibres"] for p in view["plies"]] == ["along x, the width", "along y, the length", "along y, the length", "along x, the width"]
    assert fibres_of(45.0) == "at 45 degrees from y, the length, turned counterclockwise"
    assert fibres_of(135) == fibres_of(-45) == "at 45 degrees from y, the length, turned clockwise"
    assert fibres_of(-90) == fibres_of(270) == "along x, the width"
    assert fibres_of("?") == "at an angle the page could not read"
    assert "counts from y, the length" in QUESTION_SYSTEM and "never an angle counted from x" in QUESTION_SYSTEM


def test_the_schema_holds_names_on_offer_and_whole_numbers_only():
    schema = question_schema(["S11", "E22"], ["default", "whole"])
    properties = schema["properties"]
    assert schema["additionalProperties"] is False and sorted(schema["required"]) == sorted(properties)
    assert properties["quantities"]["items"]["enum"] == ["S11", "E22"] and properties["region"]["enum"] == ["default", "whole"]
    assert properties["plies"]["items"] == {"type": "integer"} and properties["kind"]["enum"] == ["values", "extreme", "failure", "place", "none"]
    # nowhere a decimal number or free text but the question back, which the guard reads
    assert [name for name, p in properties.items() if p.get("type") == "number"] == []
    assert [name for name, p in properties.items() if p.get("type") == "string" and "enum" not in p] == []


def test_a_shells_shear_through_the_thickness_is_offered_in_words_and_kept_when_read():
    """S13 and S23 (ADR-0053 amendment 2): offered with words that say they are between the plies and in the ply's own axes, and a
    reading of "interlaminar shear" as both is kept, in the offer's order; the page offers them only for a shell solved since."""
    words = {q["key"]: q["words"] for q in view_of("interlaminar shear at element 12")["quantities"]}
    assert "through the thickness" in words["S13"] and "τ₁₃" in words["S13"] and "τ₂₃" in words["S23"]
    reading = kept("interlaminar shear at element 12", answer(kind="values", quantities=("S23", "S13"), element=12, sense=None))
    assert reading.request["quantities"] == ["S13", "S23"] and reading.request["element"] == 12


def test_the_laminate_axes_are_offered_by_their_own_names_and_the_fibre_axes_claim_no_mapping_to_them():
    """ADR-0066 amendment 4: τxz is the laminate axes' SXZ. The words for S13 and S23 say they are the ply's fibre axes and point to SXZ and
    SYZ, and name no angle on which they would be τxz: the page counts angles from the length axis y, so on a 0° ply τ₁₃ is τyz and τ₂₃ is
    −τxz. A reading of "τxz" as SXZ is kept."""
    view = model_view("τxz in ply 2 at element 12", ["S11", "S13", "S23", "SX", "SY", "SXY", "SXZ", "SYZ"], [{"ply": 1, "angle": 90}, {"ply": 2, "angle": 0}],
                      gauge=False, picked=False)
    words = {q["key"]: q["words"] for q in view["quantities"]}
    assert "τxz" in words["SXZ"] and "laminate axes" in words["SXZ"] and "τyz" in words["SYZ"] and "σx" in words["SX"]
    assert "fibre axes" in words["S13"] and "SXZ" in words["S13"] and "0°" not in words["S13"] + words["S23"]
    reading = question_guard({"kind": "values", "quantities": ["SXZ"], "plies": [2], "element": 12, "here": False, "sense": None,
                              "region": "default", "place": None, "question": None}, "τxz in ply 2 at element 12", view)
    assert reading.request["quantities"] == ["SXZ"] and reading.request["plies"] == [2]


# --------------------------------------------------------------------------------------------- the guard

def test_a_reading_inside_the_offer_is_kept_in_the_offers_order():
    read = kept("wher is teh shear highest in the gage?", answer(quantities=("S12",), region="gauge"))
    assert read.request == {"kind": "extreme", "quantities": ["S12"], "plies": [], "element": None, "here": False, "sense": "magnitude", "region": "gauge"}
    assert read.dropped == [] and read.question is None
    load = kept("which ply carries the most load?", answer(quantities=("S11",)))
    assert load.request["quantities"] == ["S11"] and load.request["region"] == "default"
    compare = kept("compare the 0° and 90° plies", answer(quantities=("S12", "S11", "S22"), plies=(7, 2, 4, 5, 2), sense="magnitude"))
    assert compare.request["quantities"] == ["S11", "S22", "S12"] and compare.request["plies"] == [2, 4, 5, 7]
    outer = kept("how stressed are the outer plies along the fibres?", answer(quantities=("S11",), plies=(1, 8)))
    assert outer.request["plies"] == [1, 8], "a ply named by its position needs no number in the message"


def test_an_element_is_kept_only_when_the_message_writes_it_and_here_only_without_one():
    at = kept("transvers strain in layer 3 at elem 40 please", answer(kind="values", quantities=("E22",), plies=(3,), element=40, sense=None))
    assert at.request == {"kind": "values", "quantities": ["E22"], "plies": [3], "element": 40, "here": False, "sense": None, "region": "default"}
    here = kept("and the fibre stress right here?", answer(kind="values", quantities=("S11",), here=True, sense=None), picked=True)
    assert here.request["here"] is True and here.request["element"] is None
    both = kept("stress at element 12 here", answer(kind="values", quantities=("S11",), element=12, here=True, sense=None))
    assert both.request["element"] == 12 and both.request["here"] is False
    invented = kept("stress at the middle of the coupon", answer(kind="values", quantities=("S11",), element=125, sense=None))
    assert invented.request is None and invented.dropped == ["the element named is not a number the message writes"]


@pytest.mark.parametrize("raw, reason", [
    (answer(kind="summary"), "not a kind of request"),
    (answer(quantities=()), "no quantity on offer is named"),
    (answer(quantities=("S12", "S33")), "not on offer"),
    (answer(plies=(9,)), "plies do not hold"),
    (answer(plies=(0,)), "plies do not hold"),
    (answer(plies=(2.5,)), "plies do not hold"),
    (answer(plies=(True,)), "plies do not hold"),
    (answer(kind="values", element=-3, sense=None), "not a number the message writes"),
    (answer(kind="values", element="12", sense=None), "not a number the message writes"),
    (answer(sense=None), "names no end"),
    (answer(sense="average"), "names no end"),
    (answer(region="Tab-Top"), "not a region on offer"),
])
def test_a_reading_outside_the_offer_is_dropped_with_its_reason(raw, reason):
    read = kept("where is the shear highest?", raw)
    assert read.request is None and len(read.dropped) == 1 and reason in read.dropped[0]


def test_the_gauge_section_is_a_region_only_where_the_model_has_one():
    assert kept("largest shear in the gauge", answer(region="gauge"), gauge=False).request is None
    assert kept("largest shear in the gauge", answer(region="gauge"), gauge=True).request["region"] == "gauge"


def test_none_is_no_request_and_a_question_back_may_hold_only_the_messages_numbers():
    setup = kept("make it [0/90]2s", answer(kind="none", quantities=(), sense=None))
    assert setup.request is None and setup.dropped == [] and setup.question is None
    unclear = kept("what about ply 4?", answer(kind="none", quantities=(), sense=None, question="Which quantity in ply 4: stress or strain?"))
    assert unclear.request is None and unclear.question == "Which quantity in ply 4: stress or strain?"
    stray = kept("what about ply 4?", answer(kind="none", quantities=(), sense=None, question="Do you mean the 1182 MPa in ply 2?"))
    assert stray.question is None and "numbers the message does not" in stray.dropped[0] and "1182" in stray.dropped[0]
    assert kept("x", answer(kind="none", quantities=(), sense=None, question="why " * 200)).dropped == ["the question back is too long"]


def test_a_question_of_failure_is_kept_as_its_kind_alone_whatever_else_the_model_wrote():
    """ADR-0100 amendment 1: which ply fails first is the package's own answer, so the request names nothing; a quantity, a ply, an
    element or a region the model wrote beside it does not go with it."""
    bare = {"kind": "failure", "quantities": [], "plies": [], "element": None, "here": False, "sense": None, "region": "default"}
    asked = kept("what is the the ply that fails", answer(kind="failure", quantities=(), sense=None))
    assert asked.request == bare and asked.dropped == [] and asked.question is None
    loaded = kept("which layer goes first", answer(kind="failure", quantities=("S11", "S22"), plies=(4, 99), element=120, here=True, sense="magnitude", region="whole"))
    assert loaded.request == bare and loaded.dropped == []
    assert "'failure'" in QUESTION_SYSTEM and "never an 'extreme'" in QUESTION_SYSTEM


def test_the_reader_is_told_a_plys_load_is_its_fibre_stress_by_size_and_a_threshold_asks_for_one_quantity():
    """The real-model check of 2026-12-05: "which ply carries the most load?" was read as the most tensile, and "is ply 2 above 1000
    MPa?" as all three ply stresses, so the page could not answer yes or no (criterion 1). The instructions say both, and that a ply's
    tension with no direction named is read along and across its fibres."""
    assert "how much load a ply carries, and only that, is its stress along the fibres, by its size whatever its sign" in QUESTION_SYSTEM
    assert "asks for the one quantity it names, and when it names no quantity, for the stress along the fibres" in QUESTION_SYSTEM
    # the re-check: "where does the 90 ply see the most tension" read the fibres' stress alone, compressed in a 90 ply; it is both
    assert "a ply's tension or compression with no direction named is both S11 and S22, sense 'largest' for tension" in QUESTION_SYSTEM



def test_the_reader_is_told_a_stress_along_the_laminates_x_axis_in_plies_named_by_angle_is_an_extreme_of_sx_over_them():
    """ADR-0066 amendment 4, the real-model check of 2026-12-08: "the stress along the laminate x axis in the 45 degree plies" was read
    as no question of the results, and the proposals reader said it could not be set. The instructions now say that a stress along the
    laminate's x or y axis is SX or SY, never the fibres', and that a quantity in plies named with no element or place is an extreme over
    them; that reading is kept."""
    assert "a stress named along the laminate's x or y axis, in x or in y, or in the laminate axes" in QUESTION_SYSTEM
    assert "the laminate's axes and never the fibres' S11, S22 or S12" in QUESTION_SYSTEM
    assert "a quantity in some plies with no element or place named (the stress along x in the 45 degree plies)" in QUESTION_SYSTEM
    asked = kept("the stress along the laminate x axis in the 45 degree plies", answer(quantities=("SX",), plies=(1, 8), sense="magnitude"))
    assert asked.request is not None and asked.dropped == []
    assert asked.request["kind"] == "extreme" and asked.request["quantities"] == ["SX"] and asked.request["plies"] == [1, 8]

def test_the_endpoint_returns_a_question_of_failure(monkeypatch):
    stub = StubClient(json.dumps(answer(kind="failure", quantities=(), sense=None)))
    monkeypatch.setattr(app.state, "assistant", ClaudeAssistant("claude-opus-5-5", client=stub), raising=False)
    body = client.post("/v1/workspace/result-questions", json={**REQUEST, "message": "which layer goes first"}).json()
    assert body["request"] == {"kind": "failure", "quantities": [], "plies": [], "element": None, "here": False, "sense": None, "region": "default",
                               "place": None, "quantity": None}
    assert body["dropped"] == [] and body["writer"] == "anthropic"


# --------------------------------------------------------------------------------------------- the writers

class StubClient:
    """What the Claude writer calls: `client.beta.messages.create(...)`; answers with the text given, or with a stop reason."""

    def __init__(self, text="", stop_reason="end_turn"):
        self.calls = []
        reply = SimpleNamespace(stop_reason=stop_reason, model="claude-stub", content=[SimpleNamespace(type="text", text=text)])
        outer = self

        class Messages:
            def create(self, **kwargs):
                outer.calls.append(kwargs)
                return reply

        self.beta = SimpleNamespace(messages=Messages())


def test_the_claude_writer_asks_in_the_schema_and_returns_its_answer_unjudged():
    raw = answer(quantities=("S12",))
    stub = StubClient(json.dumps(raw))
    view = view_of("where is the shear highest?")
    schema = question_schema(OFFERED, ["default", "gauge", "whole"])
    reading = ClaudeAssistant("claude-opus-5-5", client=stub).read_question(view, schema)
    assert reading.raw == raw and reading.writer == "anthropic" and reading.model == "claude-opus-5-5" and reading.reason is None
    [call] = stub.calls
    assert call["output_config"] == {"effort": "low", "format": {"type": "json_schema", "schema": schema}}
    assert instructions(call) == QUESTION_SYSTEM and "never write a value of a result" in instructions(call) and call["max_tokens"] == 1000
    assert json.loads(call["messages"][0]["content"]) == view


@pytest.mark.parametrize("stub, reason", [
    (StubClient("", stop_reason="refusal"), "declined"),
    (StubClient('{"kind": ', stop_reason="max_tokens"), "cut short"),
    (StubClient("The shear is highest in ply 1."), "not the JSON asked for"),
])
def test_a_model_that_does_not_answer_in_the_schema_reads_nothing(stub, reason):
    reading = ClaudeAssistant("m", client=stub).read_question(view_of("x"), question_schema(OFFERED, ["default"]))
    assert reading.raw is None and reading.writer == "template" and reason in reading.reason and "stands" not in reading.reason


def test_the_template_reads_nothing():
    assert TemplateAssistant().read_question(view_of("max s11"), {}).raw is None


# --------------------------------------------------------------------------------------------- the endpoint

client = TestClient(app, headers={"X-Anisotropy-Actor": "studio"})  # no lifespan: nothing recorded
REQUEST = {"message": "which ply carries the most load?", "quantities": OFFERED, "plies": PLIES, "gauge": True, "picked": False}


def test_with_no_model_nothing_is_read(monkeypatch):
    monkeypatch.setattr(app.state, "assistant", TemplateAssistant(), raising=False)
    body = client.post("/v1/workspace/result-questions", json=REQUEST).json()
    assert body == {"run_id": None, "writer": "template", "model": None, "request": None, "question": None, "dropped": [], "reason": None}


def test_the_endpoint_returns_the_request_the_guard_keeps_and_the_model_saw_the_offer_alone(monkeypatch):
    stub = StubClient(json.dumps(answer(quantities=("S11",), sense="magnitude")))
    monkeypatch.setattr(app.state, "assistant", ClaudeAssistant("claude-opus-5-5", client=stub), raising=False)
    body = client.post("/v1/workspace/result-questions", json=REQUEST).json()
    assert body["writer"] == "anthropic" and body["model"] == "claude-opus-5-5" and body["dropped"] == [] and body["question"] is None
    assert body["request"] == {"kind": "extreme", "quantities": ["S11"], "plies": [], "element": None, "here": False, "sense": "magnitude", "region": "default",
                               "place": None, "quantity": None}
    seen = json.loads(stub.calls[0]["messages"][0]["content"])
    assert seen == view_of(REQUEST["message"])
    assert stub.calls[0]["output_config"]["format"]["schema"]["properties"]["region"]["enum"] == ["default", "gauge", "whole"]


def test_a_reading_the_guard_drops_comes_back_with_its_reason_and_no_request(monkeypatch):
    stub = StubClient(json.dumps(answer(kind="values", quantities=("S11",), element=125, sense=None)))
    monkeypatch.setattr(app.state, "assistant", ClaudeAssistant("m", client=stub), raising=False)
    body = client.post("/v1/workspace/result-questions", json={**REQUEST, "message": "stress in the middle?"}).json()
    assert body["request"] is None and body["dropped"] == ["the element named is not a number the message writes"]
    monkeypatch.setattr(app.state, "assistant", ClaudeAssistant("m", client=StubClient("", stop_reason="refusal")), raising=False)
    declined = client.post("/v1/workspace/result-questions", json=REQUEST).json()
    assert declined["writer"] == "template" and declined["request"] is None and "declined" in declined["reason"]


@pytest.mark.parametrize("change, where", [
    ({"message": ""}, "message"),
    ({"quantities": ["S11", "S33"]}, "quantities"),
    ({"quantities": ["S11", "S11"]}, "offered once"),
    ({"quantities": []}, "quantities"),
    ({"plies": [{"ply": 2, "angle": 0.0}]}, "numbered from 1"),
    ({"plies": []}, "plies"),
    ({"picked": "yes"}, "picked"),
    ({"results": {"S11": [1182.0]}}, "results"),
])
def test_a_malformed_offer_is_refused_and_a_result_cannot_be_sent(change, where, monkeypatch):
    monkeypatch.setattr(app.state, "assistant", TemplateAssistant(), raising=False)
    refused = client.post("/v1/workspace/result-questions", json={**REQUEST, **change})
    assert refused.status_code == 422 and where in json.dumps(refused.json())
    assert TestClient(app).post("/v1/workspace/result-questions", json=REQUEST).status_code == 422  # the actor is required


@pytest.fixture
def recording(empty_runs, monkeypatch):
    monkeypatch.setenv(RECORDING_VARIABLE, "on")
    monkeypatch.setenv(DATABASE_VARIABLE, TEST_URL)
    with TestClient(app, headers={"X-Anisotropy-Actor": "studio"}) as recorded:
        yield recorded


@needs_test_database
def test_a_reading_is_recorded_with_the_model_that_read_it(recording, monkeypatch):
    stub = StubClient(json.dumps(answer(quantities=("S11",))))
    monkeypatch.setattr(app.state, "assistant", ClaudeAssistant("claude-opus-5-5", client=stub), raising=False)
    body = recording.post("/v1/workspace/result-questions", json=REQUEST).json()
    run = recording.get(f"/v1/runs/{body['run_id']}").json()
    assert run["endpoint"] == "/v1/workspace/result-questions" and run["inputs"]["message"] == REQUEST["message"]
    assert run["llm_provider"] == "anthropic" and run["llm_model_version"] == "claude-opus-5-5"
    assert run["response"]["request"]["quantities"] == ["S11"]


# --------------------------------------------------------------------------------------------- a value at a place (ADR-0181 amendment 1)

def place(at, quantity="stress_along_load", x=None, y=None, to_x=None, to_y=None, distances=(), radii=(), edge=False, direction=None, angles=(),
          ply=None, face=None, height=None, side=None):
    return {"at": at, "x": x, "y": y, "to_x": to_x, "to_y": to_y, "distances": list(distances), "radii": list(radii), "edge": edge,
            "direction": direction, "angles": list(angles), "quantity": quantity, "ply": ply, "face": face, "height": height, "side": side}


def at_place(message, where, hole=True):
    raw = {**answer(kind="place", quantities=(), sense=None), "place": where}
    return question_guard(raw, message, model_view(message, OFFERED, PLIES, True, False, hole))


def test_a_model_with_a_hole_is_offered_the_holes_places_and_the_tangential_stress():
    holed, plain = model_view("x", OFFERED, PLIES, True, False, True), model_view("x", OFFERED, PLIES, True, False)
    assert [p["key"] for p in holed["places"]] == ["point", "centre", "edge_middle", "line", "from_hole", "hole_edge", "concentration"]
    assert [p["key"] for p in plain["places"]] == ["point", "centre", "edge_middle", "line"]
    assert "tangential" in [q["key"] for q in holed["place_quantities"]] and "tangential" not in [q["key"] for q in plain["place_quantities"]]
    schema = question_schema(OFFERED, ["default"], True)["properties"]["place"]["anyOf"][0]
    assert schema["properties"]["at"]["enum"] == ["point", "centre", "edge_middle", "line", "from_hole", "hole_edge", "concentration"]
    assert sorted(schema["required"]) == sorted(schema["properties"]) and schema["additionalProperties"] is False
    assert question_schema(OFFERED, ["default"])["properties"]["place"]["anyOf"][0]["properties"]["at"]["enum"] == ["point", "centre", "edge_middle", "line"]
    # every number of a place is a string the guard reads against the message; none is a number the model computes
    assert [k for k, p in schema["properties"].items() if p.get("type") == "number"] == []


def test_a_place_in_words_is_kept_as_the_fea_packages_own_place_with_every_number_the_messages():
    kt = at_place("what's the stress concentration factor at the hole", place("concentration", quantity="stress_along_load"))
    assert kt.request["place"] == {"concentration": {}} and kt.request["quantity"] == "tangential" and kt.request["kind"] == "place"
    line = at_place("stress along the load across the width at the hole edge and at 2 and 4 radii from its centre",
                    place("from_hole", radii=("2", "4"), edge=True, direction="across_load"))
    assert line.request["place"] == {"from_hole": {"angle_deg": 90.0, "zero": "load"}, "radii": [1.0, 2.0, 4.0]}
    assert line.request["quantity"] == "laminate_sigma_load" and line.dropped == []
    edge = at_place("hoop stress round the hole at 0, 30, 60 and 90 deg from the pull",
                    place("hole_edge", quantity="tangential", angles=("0", "30", "60", "90")))
    assert edge.request["place"] == {"hole_edge": {"zero": "load"}, "angles_deg": [0.0, 30.0, 60.0, 90.0]}
    point = at_place("how far does it move at x = 10, y = 125?", place("point", quantity="displacement", x="10", y="125"), hole=False)
    assert point.request["place"] == {"point": [10.0, 125.0]} and point.request["quantity"] == "U"
    ply = at_place("S11 in ply 2 on the line from (0, 0) to (0, 250), at 50 and 100 mm",
                   place("line", quantity="S11", x="0", y="0", to_x="0", to_y="250", distances=("50", "100"), ply=2, face="top"), hole=False)
    assert ply.request["place"] == {"line": {"from": [0.0, 0.0], "to": [0.0, 250.0]}, "at": [50.0, 100.0], "through": {"ply": 2, "face": "top"}}
    assert ply.request["plies"] == [2] and ply.request["quantity"] == "S11"


def test_a_plates_value_at_its_centre_or_a_point_and_a_height_through_the_thickness_is_kept_in_the_fea_packages_words():
    # ADR-0181 amendment 2: a plate is asked of at its centre and at heights through its thickness
    w = at_place("how much does the plate deflect at its centre, mid-plane z = 0", place("centre", quantity="deflection", height="0"), hole=False)
    assert w.request["place"] == {"point": "centre"} and w.request["quantity"] == "U3" and w.request["plies"] == [] and w.dropped == []
    top = at_place("sigma_x at the middle on the top face of the laminate, z = +h/2", place("centre", quantity="sigma_x", height="+h/2"), hole=False)
    assert top.request["place"] == {"point": "centre", "through": {"fraction": 0.5}} and top.request["quantity"] == "sigma_x"
    below = at_place("sigma_y in the middle at z = h/4, the lower ply's side",
                     place("centre", quantity="sigma_y", height="h/4", side="below"), hole=False)
    assert below.request["place"] == {"point": "centre", "through": {"fraction": 0.25, "side": "below"}}
    edge = at_place("tau_xz at x = 0, y = 80 where z = 0",
                    place("point", quantity="tau_xz", x="0", y="80", height="0"), hole=False)
    assert edge.request["place"] == {"point": [0.0, 80.0], "through": {"z": 0.0}} and edge.request["quantity"] == "tau_xz"
    named = at_place("σy in ply 3 at z = h/4 at x = 30, y = 70", place("point", quantity="sigma_y", x="30", y="70", ply=3, height="h/4", side="below"), hole=False)
    assert named.request["place"] == {"point": [30.0, 70.0], "through": {"ply": 3, "fraction": 0.25}} and named.request["plies"] == [3]
    words = at_place("τyz at the centre, bottom surface", place("centre", quantity="tau_yz", height="bottom"), hole=False)
    assert words.request["place"] == {"point": "centre", "through": {"z": "bottom"}}
    mm = at_place("S13 at x = 20, y = 30 at 1.5 mm below the mid-plane", place("point", quantity="S13", x="20", y="30", height="-1.5"), hole=False)
    assert mm.request["place"] == {"point": [20.0, 30.0], "through": {"z": -1.5}}
    share = at_place("sigma_x in the centre at z = -3h/8", place("centre", quantity="sigma_x", height="-3h/8"), hole=False)
    assert share.request["place"]["through"] == {"fraction": -0.375}


def test_the_middle_of_an_edge_named_by_its_coordinate_is_read_with_no_coordinate_along_it():
    # ADR-0181 amendment 4: an edge's midpoint is the fea package's to find; the model copies only the coordinate the edge lies at
    shear = at_place("txz in ply 2 at the midpoint of the edge y = 0, its top face",
                     place("edge_middle", quantity="tau_xz", y="0", ply=2, face="top"), hole=False)
    assert shear.request["place"] == {"point": {"edge_middle": {"y": 0.0}}, "through": {"ply": 2, "face": "top"}} and shear.dropped == []
    far = at_place("how far does the plate deflect halfway along the edge at x = 240 mm", place("edge_middle", quantity="deflection", x="240"),
                   hole=False)
    assert far.request["place"] == {"point": {"edge_middle": {"x": 240.0}}} and far.request["quantity"] == "U3"
    for where, reason in [(place("edge_middle", quantity="deflection", x="0", y="0"), "not by both"),
                          (place("edge_middle", quantity="deflection"), "the one coordinate it lies at"),
                          (place("edge_middle", quantity="deflection", x="35"), "the coordinates hold 35")]:
        refused = at_place("the deflection halfway along the edge at x = 0", where, hole=False)
        assert refused.request is None and any(reason in d for d in refused.dropped), refused.dropped


def test_a_place_and_a_height_written_with_their_length_unit_go_with_that_unit_for_the_reader_to_take_into_the_models():
    # ADR-0181 amendment 8: "-0.05 in", "16 in" are read with their unit; the fea package's reader turns them into the model's own
    below = at_place("sigma_x at the middle at z = -0.05 in, the layer above that height",
                     place("centre", quantity="sigma_x", height="-0.05 in"), hole=False)
    assert below.request["place"] == {"point": "centre", "through": {"z": -0.05}, "unit": "in"} and below.dropped == []
    side = at_place("tau_yz at mid-height halfway along the edge at y = 16 in", place("edge_middle", quantity="tau_yz", y="16 in", height="mid"),
                    hole=False)
    assert side.request["place"] == {"point": {"edge_middle": {"y": 16.0}}, "through": {"z": "mid"}, "unit": "in"}
    mixed = at_place("S11 at x = 4 in, y = 30 mm", place("point", quantity="S11", x="4 in", y="30 mm", ply=1), hole=False)
    assert mixed.request is None and "write them in one unit" in mixed.dropped[0]


@pytest.mark.parametrize("message, where, reason", [
    ("sigma_x in the centre at z = h/4", place("centre", quantity="sigma_x", height="h/2"), "the height holds 2"),
    ("sigma_x in the centre at z = h", place("centre", quantity="sigma_x", height="h"), "outside the laminate"),
    ("sigma_x in the centre at the quarter height", place("centre", quantity="sigma_x", height="quarter"), "is not a height"),
    ("sigma_x in the centre at 2 mm", place("centre", quantity="sigma_x", height="3"), "the height holds 3"),
    ("stress along the load at x = 5, y = 5, z = h/4", place("point", x="5", y="5", height="h/4"), "the laminate's stress is the mean"),
    ("tau_xz at the centre", place("centre", quantity="tau_xz"), "no ply or height through the thickness is named"),
])
def test_a_height_the_message_does_not_write_or_cannot_place_is_dropped_with_its_reason(message, where, reason):
    read = at_place(message, where, hole=False)
    assert read.request is None and len(read.dropped) == 1 and reason in read.dropped[0], read.dropped


@pytest.mark.parametrize("message, where, hole, reason", [
    ("stress across the width at 1.5 radii", place("from_hole", radii=("2",), direction="across_load"), True, "the multiples of the radius hold 2"),
    ("hoop stress at 45 degrees", place("hole_edge", quantity="tangential", angles=("45", "135")), True, "the angles hold 135"),
    ("the concentration factor", place("concentration"), False, "'concentration' is not a place on offer"),
    ("sigma 1 at x = 5, y = 5", place("point", quantity="S11", x="5", y="5"), False, "a ply's stress is asked for and no ply or height"),
    ("stress along the load in ply 3 at x = 5, y = 5", place("point", x="5", y="5", ply=3), False, "the laminate's stress is the mean"),
    ("hoop stress at 2 radii", place("from_hole", quantity="tangential", radii=("2",), direction="across_load"), True, "on the hole's edge"),
    ("stress at 2 radii from the hole", place("from_hole", radii=("2",)), True, "neither across the load nor along it"),
    ("stress at x = five", place("point", x="five", y="5"), False, "'five' is not a number for the coordinates"),
    ("stress in ply 9 at x = 5, y = 5", place("point", quantity="S11", x="5", y="5", ply=9), False, "the laminate's 8 plies do not hold"),
])
def test_a_place_outside_the_offer_or_with_a_number_the_message_does_not_write_is_dropped_with_its_reason(message, where, hole, reason):
    read = at_place(message, where, hole)
    assert read.request is None and len(read.dropped) == 1 and reason in read.dropped[0], read.dropped
    assert at_place("stress somewhere", None).dropped == ["the message asks for a value at a place but names no place"]


def test_the_endpoint_offers_a_holes_places_and_returns_the_place_the_guard_keeps(monkeypatch):
    raw = {**answer(kind="place", quantities=(), sense=None), "place": place("concentration", quantity="tangential")}
    stub = StubClient(json.dumps(raw))
    monkeypatch.setattr(app.state, "assistant", ClaudeAssistant("claude-opus-5-5", client=stub), raising=False)
    body = client.post("/v1/workspace/result-questions", json={**REQUEST, "message": "whats the Kt of the hole", "hole": True}).json()
    assert body["request"] == {"kind": "place", "quantities": [], "plies": [], "element": None, "here": False, "sense": None, "region": "default",
                               "place": {"concentration": {}}, "quantity": "tangential"}
    seen = json.loads(stub.calls[0]["messages"][0]["content"])
    assert [p["key"] for p in seen["places"]][-1] == "concentration"
    assert "concentration" in stub.calls[0]["output_config"]["format"]["schema"]["properties"]["place"]["anyOf"][0]["properties"]["at"]["enum"]
