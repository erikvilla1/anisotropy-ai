"""The tools as an MCP client calls them (ADR-0107), in process, against a stand-in for the API that answers with the files the fea
package wrote. Each tool passes on what the API or the result holds; none computes a number."""

import asyncio
import json
import re
from pathlib import Path

import httpx
import pytest
from mcp import Client

from anisotropy_mcp import results
from anisotropy_mcp.api import Api
from anisotropy_mcp.server import INSTRUCTIONS, RESULTS_KEPT, ShapeChange, WingShapeChange, answer_of, build, example_values, form_definition, form_rows
from anisotropy_mcp.server import RepairShapeChange, page_number, repair_working, wing_working
from conftest import SECTIONS, Refused, fixture

VALUES = {"filled_by": "A. Engineer", "date": "2026-11-17", "test": "unnotched tension", "size_from": "an example", "length": 250, "width": 25, "tab_length": 56,
          "angles": [45, 0, -45, 90], "symmetric": "yes", "library": "im7-8552", "G13": 4688.43, "G23": 3000.0, "control": "displacement", "value": 1.0}
FIELDS = fixture("fields.json")
EXPLANATION = fixture("explanation.json")
# the part agent's tools, registered from the shared list first (ADR-0177, `tests/test_part_tools.py`), then the server's own
PART_TOOLS = ["read_part", "check_part_setup", "read_part_model", "solve_part", "study_part_mesh", "design_part_layup", "repair_part_wall", "part_job", "search_part_references"]
TOOLS = [*PART_TOOLS, "list_materials", "material_values", "search_references", "find_designs", "find_past_jobs", "solve_laminate", "describe_coupon_form", "check_setup", "read_plate", "preview_plate_change", "read_shape", "preview_shape_change",
         "solve_coupon", "result_values", "result_extreme", "explain_result",
         "read_wing", "wing_results", "wing_rules", "wing_strengths", "search_wing_references", "preview_wing_change",
         "read_repair", "repair_results", "preview_repair_change", "sweep_repair", "follow_repair_bond", "carry_repair_plies",
         "repair_plies_job", "search_repair_references", "show_working",
         "read_wing_shape", "preview_wing_shape_change", "read_repair_shape", "preview_repair_shape_change",
         "suggest_change", "search_repair_designs", "search_wing_designs", "search_setup_designs"]
EXAMPLE_WING = (Path(__file__).resolve().parents[2] / "engine" / "examples" / "example-wing.toml").read_text(encoding="utf-8")


def test_the_server_offers_its_tools_each_described_and_tells_the_clients_model_the_rules(fake):
    server = build(Api("http://127.0.0.1:8000", transport=httpx.MockTransport(fake)))

    async def listed():
        async with Client(server) as client:
            return (await client.list_tools()).tools

    tools = asyncio.run(listed())
    assert [tool.name for tool in tools] == TOOLS and all(tool.description and len(tool.description) > 60 for tool in tools)
    by_name = {tool.name: tool for tool in tools}
    assert by_name["result_extreme"].input_schema["properties"]["quantities"]["items"]["enum"] == list(results.COLUMNS)
    assert by_name["result_values"].annotations.read_only_hint is True and by_name["solve_coupon"].annotations.read_only_hint is False
    assert by_name["solve_coupon"].annotations.destructive_hint is False and by_name["solve_coupon"].input_schema["required"] == ["values"]
    assert fake.calls == []  # listing the tools asks the API nothing
    for rule in ("Lead with the answer in one short line", "Answer only what was asked", "Never name these tools, a solver program",
                 "comes from a tool result of this server", "four significant figures at most", "When a required row is missing, ask for every missing row",
                 "solve_coupon solves a preview", "is no failure of the coupon", "only from its facts and theory sections", "start no full run",
                 "ask back only for what has no such default", "never by the rows' keys", "show the working of the one that fails first",
                 "pass it as step and show that step alone", "then give the tool's basis_line as it is written", "Say each symbol's meaning in words",
                 "a formula from show_working keeps the numbers as it wrote them",
                 "unit_checked false means the sizes were read in the unit the file states", "Ready, with one thing to confirm:",
                 "net of its holes", "never promise to check later or to report back",
                 "Whenever you give a part's strength ratio, say in one line what it is not"):
        assert rule in INSTRUCTIONS
    assert not re.search(r"calculix|prepomax|abaqus|\bkernel\b", INSTRUCTIONS + "".join(tool.description for tool in tools), re.I)  # ADR-0091
    assert server.instructions == INSTRUCTIONS


def test_the_materials_are_the_apis_marked_with_whether_a_setup_can_name_them(call, fake):
    listed, values, with_dataset, unknown, odd = call(("list_materials", {}), ("material_values", {"material_id": "im7-8552"}),
                                                      ("material_values", {"material_id": "im7-8552", "dataset": "ncamp-im7-8552-2019-rtd-measured-v1"}),
                                                      ("material_values", {"material_id": "nothing-1"}), ("material_values", {"material_id": "../v1/runs"}))
    im7, other = listed["materials"]
    assert im7["material_id"] == "im7-8552" and im7["coupon_library"] is True and im7["ply_thickness_given"] is True and im7["rights"] == "open-publisher"
    assert other["coupon_library"] is False and "ply_thickness_given" not in other  # a second dataset of a material is not on the form
    assert values["E1_pa"] == 158510470169.9406  # 22.99 Msi, NCAMP's normalized mean (ADR-0164) and "dataset_asked" not in values and {v["role"] for v in values["values"]} >= {"F1t", "F2t", "F6"}
    assert with_dataset["dataset_asked"] == "ncamp-im7-8552-2019-rtd-measured-v1"
    assert isinstance(unknown, Refused) and "unknown library material 'nothing-1'" in unknown
    assert isinstance(odd, Refused) and "letters, digits and hyphens" in odd and len(fake.calls) == 4  # an id that is not one never reaches the API
    assert all(headers["x-anisotropy-actor"] == "assistant" for _, _, _, headers in fake.calls)


def test_the_form_is_described_by_its_rows_with_what_this_api_offers_and_an_example_that_names_only_rows(call, fake):
    form, = call(("describe_coupon_form", {}))
    rows = {row["key"]: row for section in form["sections"] for row in section["rows"]}
    assert form["form_version"] == form_definition()["form_version"] and form["tests_offered"] == ["unnotched tension", "open-hole tension", "three-point bending"] and form["symmetric_layups_only"] is True
    assert "unnotched tension coupon" in form["offered"] and form["units"]["default"] == "mm-MPa" and set(form["units"]["systems"]) == {"mm-MPa", "m-Pa", "in-psi", "in-ksi"}
    required = [key for key, row in rows.items() if row["required"]]
    assert required == ["filled_by", "date", "test", "size_from", "length", "width", "angles", "control", "value"]
    assert "ply_1" not in rows and "ply_20" not in rows and "bottom ply first" in rows["angles"]["help"] and "At most 20 entries" in rows["angles"]["help"] and rows["ply_thickness"]["kind"] == "number"
    assert rows["control"]["one_of"] == ["displacement", "force"] and rows["element_size"]["default"] == 2.0 and "G13 = G12" in rows["G13"]["help"]
    assert set(form["example"]) <= set(rows) and form["example"]["library"] == "im7-8552" and "not defaults" in form["example_note"]
    assert form["example"] == example_values(form_definition()) and len(json.dumps(form)) < 25_000
    fake.all_tests = True
    every, = call(("describe_coupon_form", {}))
    assert every["offered"] == "Every test of the form." and "plate" in every["tests_offered"] and every["symmetric_layups_only"] is False
    assert [row["key"] for row in form_rows(form_definition())[0]["rows"]] == ["filled_by", "date", "notes"]


def test_a_setup_is_checked_by_the_api_as_it_was_given_with_the_forms_version(call, fake):
    checked, nothing = call(("check_setup", {"values": VALUES}), ("check_setup", {"values": {}}))
    method, path, body, _ = fake.calls[0]
    assert (method, path) == ("POST", "/v1/coupon-jobs/check") and body == {"values": {"form_version": form_definition()["form_version"], **VALUES}}
    setup = checked["setup"]
    assert setup["state"] == "ready" and setup["designation"] == "IM7-UNT-L1" and setup["blocking"] == [] and setup["not_passed"] == [] and setup["full_run_only"] == []
    assert setup["passed"]["geometry"] == "250 by 25 mm, 56 mm tabs with a node row on each tab line" and "1 mm" in setup["passed"]["load"]
    assert checked["as_read"]["Layup"] == "[45/0/-45/90]s, 8 plies of 0.18288 mm, 1.46304 mm thick"
    assert isinstance(nothing, Refused) and "values is the setup" in nothing and len(fake.calls) == 1
    older, = call(("check_setup", {"values": {**VALUES, "form_version": "0.7"}}))  # a version the caller states is passed on for the API to judge
    assert fake.calls[-1][2]["values"]["form_version"] == "0.7" and older["setup"]["state"] == "ready"


def test_a_preview_of_a_setup_that_asks_for_nonlinear_geometry_says_it_is_a_linear_solve(call, fake):
    """A preview is a linear solve whatever the setup asks (ADR-0142): a plate's shape is followed only by a full run on the page."""
    plain, asked = call(("solve_coupon", {"values": VALUES}), ("solve_coupon", {"values": {**VALUES, "nonlinear_geometry": True}}))
    assert "note" not in plain and fake.calls[-1][2]["values"]["nonlinear_geometry"] is True  # the row goes to the API as given
    assert "this preview is a linear solve" in asked["note"] and "does not scale with the load" in asked["note"]
    assert not re.search(r"calculix|prepomax|abaqus|\bkernel\b", asked["note"], re.I)  # ADR-0091


def test_a_solve_returns_the_packages_answer_and_sentences_and_an_id_never_the_fields(call, fake):
    solved, = call(("solve_coupon", {"values": VALUES}))
    summary = FIELDS["summary"]
    assert fake.calls[0][:2] == ("POST", "/v1/coupon-jobs/live") and fake.calls[0][2]["values"]["angles"] == [45, 0, -45, 90]
    assert solved["solved"] is True and solved["result_id"] == "r1" and "solver" not in solved and "no check by a second solver" in solved["kind"]
    assert not re.search(r"calculix|prepomax|tectonic|\bkernel\b|[A-Z]:\\\\", json.dumps(solved), re.I)  # no program of the machine, nor its path (ADR-0091)
    assert "solver" not in solved["setup"]["passed"] and "document" not in solved["setup"]["passed"]
    first, outside = solved["answer"]["first_ply_failure"], solved["answer"]["verdict"]["outside_earlier"]
    assert {**solved["answer"]["verdict"], "outside_earlier": summary["verdict"]["outside_earlier"]} == summary["verdict"]
    assert {c: {**entry, "element": summary["fpf_gauge"][c]["element"]} for c, entry in first.items()} == summary["fpf_gauge"]
    # every element by its own number, as the page, the working and result_values give it; the package's 182 is its place in a list (ADR-0107 am. 5)
    assert first["tsai_hill"]["element"] == first["max_stress"]["element"] == "183" == FIELDS["summary"]["working"]["criteria"]["tsai_hill"]["element"]
    assert summary["fpf_gauge"]["tsai_hill"]["element"] == 182 and "182" not in json.dumps(solved["answer"])
    assert outside["element"] == "56" and outside["label"] == "Strip-1.56" and summary["verdict"]["outside_earlier"]["element"] == 55
    assert solved["answer"]["first_ply_failure_basis"] == "the gauge section" and solved["answer"]["reaction"] == summary["reaction"]
    assert solved["answer"]["gauge_section_read"] == summary["gauge_reading"] and summary["gauge_reading"]["stand_off"] == 6.25  # ADR-0108
    assert solved["answer"]["first_ply_failure"]["tsai_hill"]["ply"] == 4 and solved["answer"]["applied"] == summary["applied"]
    assert len(solved["sentences"]) == len(EXPLANATION["sentences"]) and solved["coupon"]["layup"] == "[45/0/-45/90]s"
    assert any("PrePoMax" in said for said in EXPLANATION["sentences"])  # the package's aside, cut as the page cuts it
    assert solved["can_be_asked"] == results.offer(FIELDS) and solved["setup"]["blocking"] == []
    assert "element" not in solved and "fields" not in solved and len(json.dumps(solved)) < 12_000  # megabytes stay in the server


def test_a_setup_that_does_not_pass_is_not_solved_and_says_which_rows_to_change(call, fake):
    fake.blocked = True
    blocked, asked = call(("solve_coupon", {"values": {k: v for k, v in VALUES.items() if k != "length"}}), ("result_values", {"result_id": "r1", "element": 1}))
    assert blocked["solved"] is False and "result_id" not in blocked and blocked["setup"]["blocking"] == ["geometry"]
    assert blocked["setup"]["not_passed"] == [{"id": "geometry", "label": "Geometry defined", "state": "missing", "message": "Length (mm): required", "rows": ["Length (mm)"]}]
    assert isinstance(asked, Refused) and "No result 'r1' is held" in asked and "It holds none yet" in asked


def test_questions_about_a_result_are_answered_from_the_result_the_server_holds(call, fake):
    _, values, extreme, no_element, no_ply, no_result = call(
        ("solve_coupon", {"values": VALUES}),
        ("result_values", {"result_id": "r1", "element": 183, "plies": [4], "quantities": ["S22", "S11"]}),
        ("result_extreme", {"result_id": "r1", "quantities": ["S12"], "sense": "largest"}),
        ("result_values", {"result_id": "r1", "element": 9999}),
        ("result_extreme", {"result_id": "r1", "quantities": ["S11"], "plies": [12]}),
        ("result_values", {"result_id": "r7", "element": 1}))
    assert values == results.values_at(FIELDS, 183, [4], ["S11", "S22"]) and values["rows"][0]["values"]["S22"] == FIELDS["element"]["ply"]["stress_12"][182][3][1]
    assert extreme == results.extremes(FIELDS, ["S12"], "largest") and extreme["region"] == "the gauge section"
    assert isinstance(no_element, Refused) and "This model has no element 9999. Its elements are numbered 1 to 250." in no_element
    assert isinstance(no_ply, Refused) and "there is no ply 12" in no_ply
    assert isinstance(no_result, Refused) and "No result 'r7' is held" in no_result and "It holds: r1." in no_result
    assert len(fake.calls) == 1  # one solve; every question after it is read from what the server holds


def test_why_is_answered_from_the_fact_sheet_and_the_theory_sections_the_question_finds(call, fake):
    _, why = call(("solve_coupon", {"values": VALUES}), ("explain_result", {"result_id": "r1", "question": "why does ply 4 fail first?"}))
    method, path, body, _ = fake.calls[-1]
    assert (method, path, body) == ("POST", "/v1/workspace/theory-sections", {"question": "why does ply 4 fail first?"})  # the question alone: no result leaves
    assert why["facts"] == EXPLANATION["facts"] and why["question"] == "why does ply 4 fail first?"
    assert len(why["sentences"]) == len(EXPLANATION["sentences"]) and not any("PrePoMax" in said for said in why["sentences"])
    assert why["theory"] == [{"id": "engine:5-failure", "from": "Laminate theory, 5. Failure", "text": SECTIONS[0]["text"]}]
    assert "name the section" in why["how_to_answer"] and "do not hold" not in why["how_to_answer"]
    fake.sections = []
    _, none = call(("solve_coupon", {"values": VALUES}), ("explain_result", {"result_id": "r1", "question": "zzz qqq?"}))
    assert none["theory"] == [] and "pages do not hold this reason" in none["how_to_answer"] and none["facts"] == EXPLANATION["facts"]


def test_the_working_is_the_packages_formulas_with_the_numbers_put_in(call):
    _, both, one, unknown = call(("solve_coupon", {"values": VALUES}), ("show_working", {"result_id": "r1"}),
                                 ("show_working", {"result_id": "r1", "criterion": "tsai_hill"}), ("show_working", {"result_id": "r1", "criterion": "tsai_wu"}))
    written = FIELDS["summary"]["working"]
    assert both["criteria"] == written["criteria"] and both["basis"] == written["basis"] and both["digits"] == written["digits"]
    assert both["fails_first"] == "tsai_hill" and both["basis_line"] == (
        "Tsai-Hill, factor 1.032 on the applied loading: ply 4 (90°), element 183, in the gauge section, in the preview.")
    assert one["basis_line"] == both["basis_line"]
    assert one["criteria"] == {"tsai_hill": written["criteria"]["tsai_hill"]} and "substituted" in json.dumps(one)
    assert isinstance(unknown, Refused) and "No working for 'tsai_wu'. This result has it for: max_stress, tsai_hill." in unknown


def test_one_step_of_the_working_is_the_one_the_engineer_named_of_the_criterion_that_fails_first(call):
    # "equation for stress" asked through an MCP client got all four steps, as the page did (ADR-0103 amendment 1, ADR-0107 amendment 4)
    _, stress, named, flawed = call(("solve_coupon", {"values": VALUES}), ("show_working", {"result_id": "r1", "step": "stress"}),
                                    ("show_working", {"result_id": "r1", "step": "criterion", "criterion": "max_stress"}),
                                    ("show_working", {"result_id": "r1", "step": "stress", "criterion": "tsai_wu"}))
    written = FIELDS["summary"]["working"]["criteria"]
    assert FIELDS["summary"]["verdict"]["earliest"] == "tsai_hill"
    [chain] = stress["criteria"].values()
    assert list(stress["criteria"]) == ["tsai_hill"] and chain["steps"] == [written["tsai_hill"]["steps"][1]]
    assert chain["steps"][0]["title"] == "The ply's stress from its strain" and chain["ply"] == written["tsai_hill"]["ply"]
    assert "the criterion that fails first" in stress["note"] and stress["whole_working"] == "show_working without step"
    assert named["criteria"]["max_stress"]["steps"] == [written["max_stress"]["steps"][2]] and "fails first" not in named["note"]
    assert stress["basis_line"].startswith("Tsai-Hill, factor 1.032") and "fails first" not in stress["basis_line"]
    # a criterion asked for that does not fail first says which does, so its factor is never taken for the answer (the real run's
    # "show the working for max stress" headed "Max stress governs at R = 1.057")
    assert named["basis_line"] == ("Maximum stress, factor 1.057 on the applied loading: ply 4 (90°), element 183, in the gauge section, "
                                   "in the preview. Tsai-Hill fails first, at a factor of 1.032.")
    assert isinstance(flawed, Refused) and "No working for 'tsai_wu'" in flawed


def test_the_server_holds_the_last_few_results_and_says_so_of_one_it_let_go(call):
    answers = call(*[("solve_coupon", {"values": VALUES})] * (RESULTS_KEPT + 1), ("result_values", {"result_id": "r1", "element": 1}),
                   ("result_values", {"result_id": f"r{RESULTS_KEPT + 1}", "element": 1, "plies": [1], "quantities": ["S11"]}))
    assert [a["result_id"] for a in answers[:RESULTS_KEPT + 1]] == [f"r{i}" for i in range(1, RESULTS_KEPT + 2)]
    assert isinstance(answers[-2], Refused) and f"keeps the last {RESULTS_KEPT} solves" in answers[-2] and "It holds: r2, " in answers[-2]
    assert answers[-1]["rows"][0]["values"]["S11"] == FIELDS["element"]["ply"]["stress_12"][0][0][0]


def test_what_the_api_refuses_the_tool_refuses_in_the_same_words(call, fake):
    fake.refuse = (429, "Every live solver is busy. Try again in a moment.")
    busy, = call(("solve_coupon", {"values": VALUES}))
    assert isinstance(busy, Refused) and busy.endswith("Every live solver is busy. Try again in a moment.")
    fake.refuse = (422, [{"loc": ["body", "values"], "msg": "Input should be a valid dictionary"}])
    odd, = call(("check_setup", {"values": VALUES}))
    assert isinstance(odd, Refused) and "values: Input should be a valid dictionary" in odd


# The wing's tools (ADR-0128): each reads a wing file by its path or `example`, asks the API, and passes on what the engine answered.
WING = fixture("example-answer.json", Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "wing")


def test_a_wing_is_read_from_its_file_or_the_example_and_sent_as_its_text(call, fake, tmp_path):
    kept = tmp_path / "my-wing.toml"
    kept.write_text(EXAMPLE_WING, encoding="utf-8")
    read, by_path = call(("read_wing", {"wing": "example"}), ("read_wing", {"wing": str(kept)}))
    assert read["wing"] == WING["wing"] and "half stack lists the plies from the outside in" in read["note"]
    assert by_path == read
    assert [c[2] for c in fake.calls] == [{"toml": EXAMPLE_WING}, {"toml": EXAMPLE_WING}]
    assert all(c[3]["x-anisotropy-actor"] == "assistant" for c in fake.calls)
    other = tmp_path / "notes.txt"
    other.write_text("x", encoding="utf-8")
    for given in (str(other), str(tmp_path / "missing.toml"), "../../etc/passwd"):
        refused = call(("read_wing", {"wing": given}))[0]
        assert isinstance(refused, Refused) and ("wing file" in refused), refused
    assert len(fake.calls) == 2, "a file that is not a wing file is never sent"


def test_the_results_are_the_reports_values_picked_out_with_their_case_and_place(call):
    found = call(("wing_results", {"wing": "example"}))[0]
    report = WING["report"]
    assert found["passes"] is True and found["cases_run"] == 34 and found["strengths"] == "B-basis"
    printed = round(report["governing"]["margin_ultimate"], 3)  # a margin as the wing page prints it, +0.061
    assert found["governing"] == {**report["governing"], "margin_ultimate": printed} and printed == 0.061
    skin = found["lowest_by_check"]["skin plies"]
    assert skin["margin_ultimate"] == printed and skin["case"] == 6 and skin["member"] == "upper skin"
    tip = max(report["cases"], key=lambda c: abs(c["tip_deflection"]))
    assert found["largest_tip_deflection"] == {"value": tip["tip_deflection"], "case": tip["number"], "label": tip["label"]}
    assert found["design"]["mass"] == report["design"]["mass"] and "stretches" not in found["design"]
    assert found["units"]["mass"] == "kg" and "no ribs" in found["note"]


def test_the_rules_and_the_strengths_are_the_wings_own(call):
    every, skin, caps, strengths = call(("wing_rules", {"wing": "example"}), ("wing_rules", {"wing": "example", "part": "skin"}),
                                        ("wing_rules", {"wing": "example", "part": "cap"}), ("wing_strengths", {"wing": "example"}))
    assert every["limits"] == {"min_percent": 10.0, "max_in_a_row": 4, "drop_ratio": 20.0, "max_dropped": 2} and every["rules"] == WING["report"]["rules"]
    assert {r["part"] for r in skin["rules"]} == {"skin"} and not next(r for r in skin["rules"] if r["rule"] == "ten_percent")["met"]
    assert caps["rules"] == [] and "no such part" in caps["note"]
    material = strengths["material"]
    assert material["strength_basis"] == "B-basis" and material["estimates"] == ["F1c", "F6"] and strengths["stress_unit"] == "MPa"
    assert next(s for s in material["strengths"] if s["role"] == "F1c")["page"] == 46


def test_a_question_finds_the_wings_reference_sections_and_never_a_value_from_them(call, fake):
    found = call(("search_wing_references", {"question": "what ply drop ratio should I use?"}))[0]
    assert fake.calls[-1][2] == {"question": "what ply drop ratio should I use?", "about": "wing", "limit": 3}
    assert found["sections"][0]["from"] == "Design rules for laminates, Ply drops: How long the run-out is"  # the API's own search of the wing's pages
    assert "never from a section" in found["how_to_answer"]


def test_the_one_search_finds_pages_materials_and_worked_examples_each_with_its_source_and_never_a_value(call, fake):
    # the one shelf every agent searches (ADR-0211): the API's own search with about="all", ranked by words alone
    page, material, example, nothing = call(
        ("search_references", {"question": "what does tsai-wu mean"}),
        ("search_references", {"question": "which library material is a glass fabric with a paste adhesive"}),
        ("search_references", {"question": "is there a worked example of a sandwich wing"}),
        ("search_references", {"question": "zzqx"}))
    assert fake.calls[0][2] == {"question": "what does tsai-wu mean", "about": "all", "limit": 4}
    assert page["results"][0]["kind"] == "page"
    assert material["results"][0]["id"] == "materials:7781-ea9396" and material["results"][0]["kind"] == "material"
    assert "never from this text" in material["results"][0]["text"] and "Source: " in material["results"][0]["text"]
    assert any(r["kind"] == "example" and r["id"].startswith("examples:") for r in example["results"])
    for found in (page, material, example):
        assert "never valued" in found["how_to_answer"] and "never the project's" in found["how_to_answer"]
    repair = call(("search_references", {"question": "how was a carbon skin with its hat stiffener cut through repaired and tested"}))[0]
    told = next(r for r in repair["results"] if r["id"] == "worked-repairs:hat-stiffened-panel-splice")  # after the pages (ADR-0242)
    assert told["kind"] == "worked repair example" and "printed page" in told["text"] and "its numbers are at that source" in repair["how_to_answer"]
    assert nothing["results"] == [] and "do not hold it" in nothing["how_to_answer"]
    assert "40. For why, how, what a thing is" in INSTRUCTIONS and "its own search comes first (rules 14, 20, 35)" in INSTRUCTIONS


def test_a_change_is_previewed_never_applied_and_one_the_wing_cannot_take_is_refused_in_the_engines_words(call, fake):
    change = {"action": "add_plies", "part": "skin", "angle": 0, "count": 2, "start": 0, "end": 0.4}
    previewed, caps, odd = call(("preview_wing_change", {"wing": "example", **change}),
                                ("preview_wing_change", {"wing": "example", **change, "part": "spar_caps"}),
                                ("preview_wing_change", {"wing": "example", **change, "count": 1}))
    assert fake.calls[0][2] == {"toml": EXAMPLE_WING, "change": {**change, "placement": "beside"}}
    assert previewed["words"].startswith("Two 0° plies added to the skin from the root to 40 % of the half span")
    assert previewed["applied"] is False and previewed["table_as_changed"]["zones"][0]["end"] == 0.4
    assert previewed["after"]["lowest"]["skin plies"] > previewed["before"]["lowest"]["skin plies"]
    assert previewed["before"]["governing"]["margin_ultimate"] == 0.061 and previewed["after"]["strength_basis"] == "B-basis"
    assert all(round(value, 3) == value for value in previewed["after"]["lowest"].values()), "margins as the wing page prints them"
    assert isinstance(caps, Refused) and caps.endswith(": The wing has no spar caps: add them on the Layup step first.")
    assert isinstance(odd, Refused) and len(fake.calls) == 2, "an odd count is refused before the API is asked"


# The repair's tools (ADR-0136): each reads a repair file by its path or an example's name, asks the API, and passes on what the engine
# and the solved slice answered, every number to the four figures the repair's page prints.
REPAIRS = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "repair"
REPAIR = fixture("example-answer.json", REPAIRS)
EXAMPLE_REPAIR = (Path(__file__).resolve().parents[2] / "engine" / "examples" / "example-patch-repair.toml").read_text(encoding="utf-8")


def test_the_rules_for_a_repair_keep_the_elastic_limit_apart_from_a_strength():
    for rule in ("No tool gives the repair's strength, a failure load, a margin, an allowable or a verdict",
                 'never "the repair carries", "is good for", "restores" or "is strong enough for"', "the engine converts; you never do",
                 "Give the tool's `answer`, then what its `check` says, then its `cautions`, each as written",
                 "never call it a design, a recommendation, a minimum step length or a strength", "A value is never taken from a section"):
        assert rule in INSTRUCTIONS


def test_a_repair_is_read_from_its_file_or_an_example_and_sent_as_its_text(call, fake, tmp_path):
    kept = tmp_path / "my-repair.toml"
    kept.write_text(EXAMPLE_REPAIR, encoding="utf-8")
    read, by_path, on_top = call(("read_repair", {"repair": "example"}), ("read_repair", {"repair": str(kept)}), ("read_repair", {"repair": "example-external"}))
    assert read["repair"] == REPAIR["repair"] and read["kind"] == "flush" and read["sizes"]["repair_diameter"] == 125.0 and read["solve_still_needs"] == []
    assert read["sizes"]["thickness"] == 1.463, "a size as the repair's page prints it, to four figures"
    assert by_path == read and on_top["kind"] == "external"
    assert [c[1] for c in fake.calls] == ["/v1/repairs/analyze"] * 3 and fake.calls[0][2] == {"toml": EXAMPLE_REPAIR} and fake.calls[0][3]["x-anisotropy-actor"] == "assistant"
    for given in ("repair.json", str(tmp_path / "missing.toml")):
        refused = call(("read_repair", {"repair": given}))[0]
        assert isinstance(refused, Refused) and "repair file" in refused, refused
    assert len(fake.calls) == 3, "a file that is not a repair file is never sent"


def test_a_repairs_results_are_the_hand_calculations_and_the_solved_slice_only_when_asked(call, fake):
    hand = call(("repair_results", {"repair": "example"}))[0]
    by_hand = hand["by_hand"]
    assert by_hand["largest_bondline_shear"] == {"value": 12.65, "at": "Ledge of step 1", "end": "inner end"} and by_hand["elastic_limit_load"] == 237.1
    assert by_hand["load"] == 100.0 and by_hand["repair_width"] == 125.0 and hand["units"]["force"] == "N/mm"
    assert by_hand["patch_force_at_the_inner_end_of_each_step"] == {"Cover overlap": 8.649, "Ledge of step 1": 24.69, "Ledge of step 2": 47.56,
                                                                    "Ledge of step 3": 52.24, "Floor": 53.04}
    assert "not the repair's strength" in hand["not_a_strength"] and isinstance(hand["solved_slice"], str)
    assert [c[1] for c in fake.calls] == ["/v1/repairs/analyze"], "the slice is solved only when it is asked for"
    solved = call(("repair_results", {"repair": "example", "solve": True}))[0]["solved_slice"]
    assert fake.calls[-1][1] == "/v1/repairs/solve" and fake.calls[-1][2] == {"toml": EXAMPLE_REPAIR, "cut_faces": "open"}
    assert solved["largest_bondline_shear"] == {"value": 11.55, "r": 37.29, "part": "Adhesive on the ledge of step 2"}
    assert solved["largest_peel_stress"] == {"value": 4.164, "r": 62.45, "part": "Adhesive under the cover plies"}
    assert solved["elastic_limit_load_in_shear"] == 259.8 and solved["first_as_the_load_grows"] == {"what": "adhesive", "load": 259.8}
    assert solved["first_ply"] == {"name": "Laminate ply 6 (-45°)", "mode": "transverse tension", "load": 460.3, "strength_ratio": 4.603}
    assert solved["headline"].endswith("first, the adhesive reaches its elastic limit in shear at 259.8 N/mm")
    text = json.dumps(solved)
    assert not re.search(r"calculix|ccx|CPE8R|abaqus", text, re.I), "the program and its element are not handed to the client's model (ADR-0091)"
    # a slice that cannot be solved leaves the hand calculation whole and says why
    fake.no_solver = True
    kept = call(("repair_results", {"repair": "example", "solve": True}))[0]
    assert kept["by_hand"] == by_hand and kept["solved_slice"] == {"not_solved": "The slice cannot be solved right now. Try again in a minute."}


def test_a_repairs_working_is_each_relation_with_the_reports_numbers_put_in_and_only_when_it_closes(call):
    """ADR-0160 amendment 1: the lines the page's working writes (`repairWorking`, lib/model-working.ts), so a client's model copies
    them rather than working the arithmetic; the bank's page answer holds the same lines."""
    hand, solved = call(("repair_results", {"repair": "example"}), ("repair_results", {"repair": "example", "solve": True}))
    assert hand["working"] == ["Largest shear by hand: τmax 12.6529 MPa under N 100 N/mm, at the inner end of the ledge of step 1; the adhesive's "
                               "shear strength τp 30 MPa.", "Load at the adhesive's elastic limit: N τp / τmax = 100 × 30 / 12.6529 = 237.1 N/mm."]
    assert solved["working"] == [
        "Largest shear in the solved slice: τmax 11.5493 MPa under N 100 N/mm; the adhesive's shear strength τp 30 MPa.",
        "Load at the adhesive's elastic limit: N τp / τmax = 100 × 30 / 11.5493 = 259.8 N/mm.",
        "By hand: τmax 12.6529 MPa, at the inner end of the ledge of step 1; N τp / τmax = 100 × 30 / 12.6529 = 237.1 N/mm.",
        "Peel: N σp / σpeel = 100 × 40 / 4.1636 = 960.7 N/mm.",
        "First ply, laminate ply 6 (−45°): N R = 100 × 4.6031 = 460.3 N/mm.",
        "First as the load grows: the adhesive reaches its elastic limit in shear, at 259.8 N/mm."]
    report, slice_report = REPAIR["report"], fixture("example-solve.json", REPAIRS)["report"]
    moved = {**slice_report, "peel_limit_load": slice_report["peel_limit_load"] * 1.001, "first_ply": None}
    assert repair_working(report, moved, 30.0, 40.0) == solved["working"][:3], "a relation that does not close is not written, nor what comes first without it"
    assert repair_working(report, None, None, 40.0) == [], "no shear strength, no working"
    assert (page_number(1504.436, 4, True), page_number(-1234567.8, 4, True), page_number(0.000123, 6, False)) == ("1,504", "−1.235 × 10⁶", "1.23 × 10⁻⁴")


def test_a_wings_ply_check_names_the_stress_nearest_its_strength_which_need_not_be_the_largest(call):
    """ADR-0160 amendment 1, ADR-0159: the spar's highest stress is the one its mode reads, its in-plane shear, not the larger stress
    along the fibres; the skin's is its compression along the fibres."""
    lowest = call(("wing_results", {"wing": "example"}))[0]["lowest_by_check"]
    spar, skin = lowest["spar plies"], lowest["skin plies"]
    assert spar["mode"] == "in-plane shear" and abs(spar["ply_stress"][0]) > abs(spar["ply_stress"][2])
    assert spar["stress_nearest_its_strength"] == {"value": abs(spar["ply_stress"][2]), "unit": "MPa", "what": "in-plane shear", "symbol": "τ12"}
    assert skin["stress_nearest_its_strength"] == {"value": abs(skin["ply_stress"][0]), "unit": "MPa", "what": "compression along the fibres", "symbol": "σ1"}
    assert "stress_nearest_its_strength" not in lowest["skin buckling"], "a buckling check has no ply stress"
    assert spar["working"] == ["The ply's stresses at limit load: σ1 −76.2191, σ2 16.0247, τ12 −42.5824 MPa.",
                               "Strength ratio by maximum stress: R = F6 / |τ12| = 79.0829 / 42.5824 = 1.857.",
                               "Margin at ultimate load: MS = R / 1.5 − 1 = +0.238; at proof load R / 1.25 − 1 = +0.486."], "the page's words (wingWorking)"
    assert lowest["web buckling"]["working"] == ["Buckling ratio at limit load: R = 3.85938.",
                                                 "Margin at ultimate load: MS = R / 1.5 − 1 = +1.573; at proof load R / 1.25 − 1 = +2.088."]
    check = WING["report"]["cases"][5]["checks"]["skin plies"]
    assert wing_working(check, True, WING["report"], {"ultimate_factor": 1.4, "criterion": "max_stress"}) == [], "a margin that does not close is not worked"
    assert wing_working(check, True, WING["report"], {"ultimate_factor": 1.5, "criterion": "tsai_hill"})[1] == "Strength ratio by Tsai-Hill: R = 1.592."
    assert "stress_nearest_its_strength" in INSTRUCTIONS and "working lines as written" in INSTRUCTIONS


def test_a_change_to_a_repair_is_previewed_never_applied_with_its_unit_as_written(call, fake):
    added, longer, nine, none = call(("preview_repair_change", {"repair": "example", "action": "add_steps", "count": 1}),
                                     ("preview_repair_change", {"repair": "example", "action": "set", "quantity": "step_length", "value": 0.5, "unit": "in"}),
                                     ("preview_repair_change", {"repair": "example", "action": "set_steps", "count": 9}),
                                     ("preview_repair_change", {"repair": "example", "action": "set_steps", "count": 0}))
    assert fake.calls[0][2] == {"toml": EXAMPLE_REPAIR, "change": {"action": "add_steps", "count": 1}}, "only what was stated is sent"
    assert fake.calls[1][2]["change"] == {"action": "set", "quantity": "step_length", "value": 0.5, "unit": "in"}, "the unit goes as written: the engine converts"
    assert added["words"].startswith("Five steps in place of four") and added["applied"] is False
    assert (added["before"]["steps"], added["after"]["steps"], added["after"]["repair_diameter"]) == (4, 5, 150.0)
    assert added["after"]["peak_shear"] == {"value": 12.65, "name": "Ledge of step 1", "end": "end"} and added["after"]["elastic_limit_load"] == 237.1
    assert longer["words"] == "The step length goes from 12.5 mm to 12.7 mm (0.5 in as written)." and longer["after"]["repair_diameter"] == 126.2
    assert isinstance(nine, Refused) and nine.endswith("9 steps of 1 plies remove 9 plies, and the laminate has 8")
    assert isinstance(none, Refused) and len(fake.calls) == 3, "a count below one is refused before the API is asked"


def test_a_sweep_gives_its_answer_its_check_and_its_cautions_and_never_a_strength(call, fake):
    swept = call(("sweep_repair", {"repair": "example", "quantity": "step_length", "start": 3, "end": 25, "unit": "mm", "load": 230, "load_unit": "N/mm"}))[0]
    assert fake.calls[0][1] == "/v1/repairs/sweeps" and fake.calls[0][2]["sweep"] == {"quantity": "step_length", "start": 3, "end": 25, "unit": "mm", "load": 230, "load_unit": "N/mm"}
    assert swept["answer"] == ["The smallest of these whose adhesive is still elastic at 230 N/mm: a step length of 4 mm, the repair 74 mm across. "
                               "Its adhesive reaches its elastic limit at 232.2 N/mm."]
    assert swept["check"]["state"] == "solved" and swept["check"]["holds"] is True and swept["check"]["words"][-1] == "That is at or above the 230 N/mm named: the slice holds the pick."
    assert swept["cautions"][0].startswith("Not the repair's strength") and "not a rule for choosing a step length" in swept["cautions"][1]
    assert swept["pick"] == {"value": 4.0, "steps": 4, "plies_per_step": 1, "repair_diameter": 74.0,
                             "peak_shear": {"value": 12.92, "name": "Ledge of step 1", "end": "end"}, "elastic_limit_load": 232.2, "elastic": True, "current": False}
    assert [row["value"] for row in swept["rows"] if row.get("current")] == [12.5], "the repair as it stands is marked among the rows"
    assert len(swept["rows"]) == 24 and swept["rows"][0]["elastic"] is False and swept["rows"][-1] == {"value": 25.0, "refused": swept["rows"][-1]["refused"]}
    assert swept["applied"] is False and swept["load_named"] == 230 and swept["load_stated"] == 100.0
    text = json.dumps(swept)
    assert not re.search(r"\bmargin|\bsafe\b|strong enough|\bcarries\b|recommend", text, re.I)
    assert not re.search(r"calculix|ccx|abaqus", text, re.I)
    refused = call(("sweep_repair", {"repair": "example", "quantity": "bondline"}))[0]
    assert isinstance(refused, Refused)  # what the API refuses is passed on in its words


def test_the_bond_and_the_plies_are_run_past_the_elastic_limit_and_their_loads_are_never_a_strength(call, fake):
    bond, started, done, odd = call(("follow_repair_bond", {"repair": "example"}), ("carry_repair_plies", {"repair": "example", "finer": 1}),
                                    ("repair_plies_job", {"job_id": "00000000-0000-4000-8000-000000000007"}),
                                    ("repair_plies_job", {"job_id": "../wings/analyze"}))
    assert fake.calls[0][:3] == ("POST", "/v1/repairs/bond", {"toml": EXAMPLE_REPAIR}), "the repair goes as its file, as every repair tool sends it"
    assert bond["headline"].startswith("The bond first softens at 209 N/mm") and bond["let_go"]["load"] == 1321
    assert bond["applied"] is False and bond["not_a_strength"].startswith("The load at which the bond lets go is what the slice carries in this model")
    assert fake.calls[1][:3] == ("POST", "/v1/repairs/plies", {"toml": EXAMPLE_REPAIR, "finer": 1})
    assert started["state"] == "queued" and started["job_id"] == "00000000-0000-4000-8000-000000000007" and "report" not in started
    assert started["follow"].startswith("Call repair_plies_job again")
    assert fake.calls[2][:2] == ("GET", "/v1/repairs/plies/00000000-0000-4000-8000-000000000007")
    assert done["state"] == "done" and done["headline"].startswith("This mesh gives 1159 N/mm in this model and not 1164")
    assert done["load"]["held"] == 1159 and done["load"]["not_held"] == 1164 and done["failed"] and "follow" not in done
    assert done["load"]["apart"] == "0.45 % of the load held" and "spread" not in done["load"], "the bracket in words a reader reads, not a bare fraction"
    assert done["basis"].startswith("Our own solver of the slice through the repair's middle, on one mesh of")
    assert bond["basis"].startswith("Our own solver of the slice through the repair's middle:") and "the plies elastic" in bond["basis"]
    assert done["not_a_strength"].startswith("The largest load held is what the slice carries in this model, not the repair's strength")
    assert isinstance(odd, Refused) and len(fake.calls) == 3, "a job_id that is not one the API gives is refused before the API is asked"
    text = json.dumps([bond, done])
    assert not re.search(r"calculix|ccx|abaqus|\bstrength is\b|\bfails at\b|\bsafe\b", text, re.I)
    assert "follow_repair_bond" in INSTRUCTIONS and "repair_plies_job until it is done, refused or stopped" in INSTRUCTIONS


def test_a_question_finds_the_repairs_reference_sections_and_never_a_value_from_them(call, fake):
    found = call(("search_repair_references", {"question": "why does the shear stress peak at the ends of a step?"}))[0]
    assert fake.calls[-1][2] == {"question": "why does the shear stress peak at the ends of a step?", "about": "repair", "limit": 3}
    assert found["sections"][0]["from"] == "Bonded repairs, Why the shear stress peaks at the ends of a step"
    assert "never from a section" in found["how_to_answer"]


PLATE = fixture("plate-setup.json", Path(__file__).resolve().parent / "fixtures")


def test_a_plate_is_read_with_its_ends_and_sides_as_the_api_reads_it(call, fake):
    read, = call(("read_plate", {"setup": {"form": {**PLATE["setup"]["form"], "length": 250}}}))  # a number given as a row's text
    assert read == PLATE["read"]
    assert {r["name"]: r["role"] for r in read["regions"]}["Edge-Left"] == "side"
    assert fake.calls[-1][2] == {"content": PLATE["setup"]}  # the lists a new plate starts with are sent empty
    assert "Edge-Left and Edge-Right are its long sides" in INSTRUCTIONS and "say which you read and ask" in INSTRUCTIONS


def test_a_plate_change_is_previewed_never_applied_with_the_values_to_solve(call, fake):
    previewed, refused = call(("preview_plate_change", {"setup": PLATE["setup"], "changes": PLATE["changes"]}),
                              ("preview_plate_change", {"setup": PLATE["setup"], "changes": PLATE["refused_changes"]}))
    assert previewed["ok"] and previewed["applied"] is False
    assert previewed["done"] == ["Edge-Bottom: fixed (encastre), on the whole bottom edge (25 mm)",
                                 "Edge-Top: force of 10000 N along y (tension), on the whole top edge (25 mm)"]
    assert previewed["values"]["loads"] == [{"region": "Edge-Top", "dof": 2, "total": 10000}] and previewed["values"]["input"] == "plate"
    assert previewed["setup_after"] == PLATE["preview"]["content"] and previewed["loaded"] == ["Edge-Top: force of 10000 N along y"]
    assert fake.calls[0][2]["changes"] == PLATE["changes"]  # the unit as the engineer wrote it, never converted here
    assert not refused["ok"] and refused["refused"] == [{"change": 2, "reason": "a pressure acts on an area, and Edge-Top is an edge"}]
    assert refused["setup_after"] == PLATE["setup"]  # one refused change makes none


SHAPE = fixture("shape-setup.json", Path(__file__).resolve().parent / "fixtures")


def test_a_shape_is_read_with_the_sizes_the_standard_chose_as_the_api_reads_it(call, fake):
    read, = call(("read_shape", {"setup": SHAPE["setup"]}))
    assert read == SHAPE["read"]
    assert {s["key"]: s["chosen"]["value"] for s in read["sizes"]} == {"length": 250.0, "width": 25.0, "tab_length": 56.0}
    assert fake.calls[-1][1:3] == ("/v1/workspace/shape", {"content": SHAPE["setup"]})
    assert "Never work out a new size yourself" in INSTRUCTIONS and "The thickness is no size here" in INSTRUCTIONS


def test_a_shape_change_is_previewed_never_applied_and_judged_by_the_setup_check(call, fake):
    longer, failing, refused = call(("preview_shape_change", {"setup": SHAPE["setup"], "changes": SHAPE["changes"]}),
                                    ("preview_shape_change", {"setup": SHAPE["setup"], "changes": SHAPE["failing_changes"]}),
                                    ("preview_shape_change", {"setup": SHAPE["setup"], "changes": SHAPE["refused_changes"]}))
    assert longer["ok"] and longer["applied"] is False and longer["done"] == ["Length (mm): blank → 300 (the chosen 250 × 1.2)"]
    assert longer["judged"]["state"] == "pass" and longer["setup_after"]["form"]["length"] == "300"
    assert fake.calls[0][2]["changes"] == SHAPE["changes"]  # the factor as the engineer said it: the API works out the size
    assert failing["ok"] and failing["judged"]["state"] == "fail" and "must be shorter than the length" in failing["judged"]["problems"][0]["message"]
    assert not refused["ok"] and refused["refused"] == [{"change": 1, "reason": "Width (mm) must be above 0; it would be -5"}]
    assert refused["setup_after"] == SHAPE["setup"]  # one refused change makes none


def test_a_shape_change_names_its_action_and_a_known_feature():
    with pytest.raises(ValueError):
        ShapeChange(action="stretch", size="length")
    with pytest.raises(ValueError):
        ShapeChange(action="feature", feature="slot", on=True)
    assert ShapeChange(action="feature", feature="hole", on=True, sizes={"hole_diameter": 6}).model_dump(exclude_none=True) == {
        "action": "feature", "feature": "hole", "on": True, "sizes": {"hole_diameter": 6}}



REPAIR_SHAPE = fixture("repair-shape.json", Path(__file__).resolve().parent / "fixtures")


def test_a_repairs_shape_is_read_from_its_file_as_the_api_reads_it(call, fake):
    read, = call(("read_repair_shape", {"repair": "example"}))
    assert read["kind"] == "flush" and read["judged"]["state"] == "pass" and fake.calls[-1][1] == "/v1/repairs/shape-map"
    assert "toml" in fake.calls[-1][2] and "[steps]" in fake.calls[-1][2]["toml"]  # the file's text, as every repair tool sends it
    assert {s["key"]: s["value"] for s in read["sizes"]}["step_length"] == 12.5
    assert {w["key"]: w["value"] for w in read["worked_out"]}["depth"] == 0.7315  # the engine's number, as the repair's page prints it
    assert read["sizes"] == REPAIR_SHAPE["read"]["example"]["sizes"]  # a size as written is never rounded
    assert "Never work out a new size yourself" in INSTRUCTIONS and "never from your own arithmetic" in INSTRUCTIONS


def test_a_repairs_shape_change_is_previewed_never_applied_and_judged_by_the_engine(call, fake):
    longer, wide = call(("preview_repair_shape_change", {"repair": "example", "changes": [{"action": "scale", "size": "step_length", "factor": 1.2}]}),
                        ("preview_repair_shape_change", {"repair": "example", "changes": [{"action": "set", "size": "step_length", "value": 40, "unit": "mm"}]}))
    assert longer["ok"] and longer["applied"] is False and longer["done"] == ["Step length (mm): 12.5 → 15 (12.5 × 1.2)"]
    assert fake.calls[0][2]["changes"] == [{"action": "scale", "size": "step_length", "factor": 1.2}]  # the factor as said: the API works the size out
    assert longer["judged"]["state"] == "pass" and {s["key"]: s["value"] for s in longer["shape_after"]["sizes"]}["step_length"] == 15.0
    assert wide["ok"] and wide["judged"]["state"] == "fail" and "The repair is 290 mm across" in wide["judged"]["problems"][0]["message"]
    refused, = call(("preview_repair_shape_change", {"repair": "example-external", "changes": [{"action": "add_steps", "count": 1}]}))
    assert not refused["ok"] and "no angle is guessed" in refused["refused"][0]["reason"]


def test_a_repairs_shape_change_names_its_action_and_a_known_feature():
    with pytest.raises(ValueError):
        RepairShapeChange(action="stretch", size="step_length")
    with pytest.raises(ValueError):
        RepairShapeChange(action="feature", feature="slot", on=True)
    assert RepairShapeChange(action="feature", feature="cover", on=True, angles=[45], sizes={"cover_overlap": 10}).model_dump(exclude_none=True) == {
        "action": "feature", "angles": [45.0], "feature": "cover", "on": True, "sizes": {"cover_overlap": 10.0}}

def test_a_plate_tool_needs_a_setup_with_its_rows(call):
    refused, = call(("read_plate", {"setup": {"plate": {}}}))
    assert isinstance(refused, Refused) and "setup is the model as the workspace keeps it" in refused


WING_SHAPE = fixture("wing-shape.json", Path(__file__).resolve().parent / "fixtures")
WING_PREVIEWS = {preview["name"]: preview for preview in WING_SHAPE["previews"]}


def test_a_wings_shape_is_read_with_its_sizes_ribs_and_parts_as_the_api_reads_it(call, fake):
    read, = call(("read_wing_shape", {"wing": "example"}))
    assert fake.calls[-1][1:3] == ("/v1/wings/shape-map", {"toml": EXAMPLE_WING})
    sizes = {s["key"]: s for s in read["sizes"]}
    assert sizes["half_span"]["value"] == 2.0 and sizes["chord"]["label"] == "Chord (m)" and "width" in sizes["chord"]["names"]
    assert sizes["front_spar"]["from_leading_edge"] == 0.1125 and [r["at"] for r in read["ribs"]["ribs"]] == [0, 0.5, 1, 1.5, 2]
    assert read["judged"] == {"state": "pass", "problems": [], "waiting_on": []} and len(read["parts"]["parts"]) == 9
    assert read["summary"]["governing"]["margin_ultimate"] == round(WING_SHAPE["read"]["summary"]["governing"]["margin_ultimate"], 3)
    assert "digest" not in read  # the page's, not the client's model's
    for rule in ("Read the wing's shape with read_wing_shape before changing it", "A wing's length is its half span",
                 "preview_wing_shape_change, every change or none, never applied", "pass its wing_after back as the wing"):
        assert rule in INSTRUCTIONS


def test_a_wing_shape_change_is_previewed_never_applied_and_judged_after(call, fake):
    longer, = call(("preview_wing_shape_change", {"wing": "example", "changes": WING_PREVIEWS["longer"]["changes"]}))
    assert fake.calls[-1][2] == {"toml": EXAMPLE_WING, "changes": [{"action": "scale", "size": "half_span", "factor": 1.2}]}  # the factor as said
    assert longer["ok"] and longer["applied"] is False and longer["done"] == ["Half span (m): 2 → 2.4 (2 × 1.2)"]
    assert longer["judged"]["state"] == "warn" and "below zero" in longer["judged"]["problems"][0]["message"]
    assert longer["before"]["governing"]["margin_ultimate"] > 0 > longer["after"]["governing"]["margin_ultimate"]
    assert longer["wing_after"]["geometry"]["half_span"] == 2.4 and longer["shape_after"]["sizes"][0]["value"] == 2.4
    again, = call(("preview_wing_shape_change", {"wing": longer["wing_after"], "changes": WING_PREVIEWS["longer-then-rib"]["changes"]}))
    assert fake.calls[-1][2]["wing"] == longer["wing_after"] and again["ok"] and again["done"][0].startswith("Rib 3 moved from 1 m")


def test_a_wing_shape_change_the_wing_cannot_take_fails_or_is_refused_in_the_engines_words(call, fake):
    aft, refused, waiting = call(("preview_wing_shape_change", {"wing": "example", "changes": WING_PREVIEWS["rear-spar-far-aft"]["changes"]}),
                                 ("preview_wing_shape_change", {"wing": "example", "changes": WING_PREVIEWS["root-rib"]["changes"]}),
                                 ("preview_wing_shape_change", {"wing": "example", "changes": WING_PREVIEWS["ribs-anew"]["changes"]}))
    assert aft["ok"] and aft["judged"]["state"] == "fail" and aft["judged"]["problems"][0]["item"] == "The hand calculation" and aft["after"] is None
    assert not refused["ok"] and refused["wing_after"] is None and refused["judged"]["state"] == "unchecked"
    assert refused["refused"][0]["reason"].startswith("rib 1 is the root's")
    assert waiting["judged"]["state"] == "incomplete" and "no rib layup" in waiting["judged"]["waiting_on"][0]["message"]
    unknown, = call(("preview_wing_shape_change", {"wing": "example", "changes": [{"action": "set", "size": "chord", "value": 0.61}]}))
    assert isinstance(unknown, Refused) and "not in this stand-in" in unknown  # the API's refusal, in its words


def test_a_wing_shape_change_names_its_action_and_the_ribs_as_its_feature(call, fake):
    with pytest.raises(ValueError):
        WingShapeChange(action="stretch", size="chord")
    with pytest.raises(ValueError):
        WingShapeChange(action="feature", feature="hole", on=True)
    assert WingShapeChange(action="move_rib", rib=3, at=40, unit="%").model_dump(exclude_none=True) == {"action": "move_rib", "rib": 3, "at": 40, "unit": "%"}
    empty, = call(("read_wing_shape", {"wing": {}}))
    assert isinstance(empty, Refused) and "the wing_after a preview returned" in empty and fake.calls == []


SUGGESTION = fixture("answers.json", Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "suggestion")


def test_after_a_result_one_change_is_suggested_with_r_before_and_after_from_the_apis_previews(call, fake):
    held, gone = SUGGESTION["forced"], SUGGESTION["travel"]
    forced, travel = call(("suggest_change", {"setup": held["content"]}), ("suggest_change", {"setup": gone["content"]}))
    assert fake.calls[0][1:3] == ("/v1/workspace/suggestion", {"content": held["content"]})
    assert forced["state"] == "suggested" and forced["applied"] is False and forced["suggestion"]["title"] == "Add two 0° plies"
    assert forced["lowest"] == held["answer"]["lowest"] and forced["suggestion"]["after"] == held["answer"]["suggestion"]["after"]
    assert [t["title"] for t in forced["tried"]] == ["Add two 0° plies", "Turn plies 4 and 5 from 90° to 0°", "Make it 25 % wider"]
    assert forced["tried"][1]["R_after"] is None and "10 %" in forced["tried"][1]["reason"]
    assert travel["state"] == "none" and travel["suggestion"] is None and travel["reason"].startswith("under a set travel the strain is set")
    assert "Never suggest a change of your own" in INSTRUCTIONS and "only a change this tool previewed has a number" in INSTRUCTIONS


def test_an_answer_without_a_criterion_names_no_place_for_a_failure_it_does_not_have():
    summary = {**FIELDS["summary"], "fpf": {}, "fpf_gauge": {}, "verdict": None}
    answer = answer_of(summary)
    assert "first_ply_failure_basis" not in answer and answer["first_ply_failure"] == {}
    assert answer["gauge_section_read"] == summary["gauge_reading"], "the largest stresses are still read there"


def test_a_study_with_a_run_stopped_short_says_its_load_is_not_known() -> None:
    """ADR-0141 amendment 16: a mesh's run stopped by its time held a load, which is not that mesh's load; an older report still carries
    the estimate made from it, and its settled flag."""
    from anisotropy_mcp.server import study_shown

    meshes = [{"element_size": size, "elements": 1000, "held": held, "not_held": None if held == 1152.5 else held + 1, "ended": ended}
              for size, held, ended in ((0.5, 1152.4, "closed"), (0.4, 1152.5, "closed"), (0.32, 1152.5, "time"))]
    study = {"meshes": meshes, "spread": 0.0001, "estimate": {"left": 0.0045, "settled": True}}
    shown = study_shown(study)
    assert shown["spread"] == shown["estimate"] and shown["estimate"].startswith("not known: a mesh's run did not finish")
    closed = study_shown({**study, "meshes": [{**mesh, "ended": "closed"} for mesh in meshes]})
    assert closed["estimate"] == "about 0.45 % of the load on the finest mesh may still move with the mesh"
    assert study_shown(None) is None
