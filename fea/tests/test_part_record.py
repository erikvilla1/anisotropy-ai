"""A solved part's job in derived numbers (ADR-0170 amendment 4): what the record holds and what it never holds."""

import json

from anisotropy_fea.part_record import SCHEMA, family, layup_of, record_of, shape_of, study_of

PLY = {"material": "made-up-tape", "thickness_mm": 0.2}
MAP = {"kind": {"is": "bent strip"}, "axes": [{"size_mm": 400.0}, {"size_mm": 60.0}, {"size_mm": 30.0}],
       "walls": [{"id": "W1", "size_mm": [400.0, 60.0], "shape": {"is": "flat"}, "holes": [{"id": "H1"}], "area_mm2": 24000.0, "centre_mm": [1.0, 2.0, 3.0]},
                 {"id": "W2", "size_mm": [400.0, 30.0], "shape": {"is": "cylinder"}, "holes": [], "area_mm2": 12000.0}],
       "wall_joins": [{"wall": "W1", "with": "W2", "angle_degrees": 89.6}]}
SETUP = {"regions": [{"id": "R1", "name": "skin", "plies": [{**PLY, "angle_degrees": a} for a in (0, 45, -45, 90, 90, -45, 45, 0)]},
                     {"id": "R2", "name": "web", "plies": [{**PLY, "angle_degrees": a} for a in (0, 30, 0)]}],
         "supports": [{"id": "S1", "on": ["W1.E1"], "holds": "clamped"}], "loads": [{"id": "L1", "is": "pressure", "on": ["W1"], "pressure_kPa": 3.0}],
         "probes": [{"id": "P1", "wall": "W1", "at_mm": [5.0, 5.0, 0.0]}], "criterion": "max_stress"}
ANSWER = {"mesh": {"element": "MITC4", "element_size_mm": 5.0, "elements": 1200, "quality": {"poor": 0}},
          "checks": [{"name": "mesh", "passed": True},
                     {"name": "displacement", "passed": True, "settled": True, "left": 0.002, "order": 1.7, "coarser": True, "at_the_limit": False,
                      "meshes": [{"size_mm": 11.25, "elements": 240, "seconds": 0.2, "largest_mm": 1.0}, {"size_mm": 5.0, "elements": 1200, "seconds": 0.9}],
                      "solves": [{}, {}, {}], "corners": {"solved_again": False, "tie_share": 1e-19}}],
          "solver": {"name": "our shell"}, "seconds": 2.5, "standing": {"verdict": "pass"},
          "walls": [{"id": "W1", "lowest_strength_ratio": 3.1, "at_mm": [1.0, 2.0, 3.0]}]}


def test_an_angle_is_counted_by_its_size_and_any_other_is_other():
    assert [family(a) for a in (0, 180, 45, -45, 135, 90, -90, 30, 60.4, 44.6)] == ["0", "0", "45", "45", "45", "90", "90", "other", "other", "45"]


def test_the_layups_are_counted_not_named():
    layup = layup_of(SETUP["regions"])
    assert layup == {"regions": 2, "plies_least": 3, "plies_most": 8, "thickness_least_mm": 0.6, "thickness_most_mm": 1.6,
                     "angle_share": {"0": round(0.8 / 2.2, 4), "45": round(0.8 / 2.2, 4), "90": round(0.4 / 2.2, 4), "other": round(0.2 / 2.2, 4)},
                     "symmetric": True}
    assert layup_of([{"plies": [{**PLY, "angle_degrees": a} for a in (0, 90)]}])["symmetric"] is False
    assert layup_of([{"id": "R1"}]) == {"regions": 1}


def test_the_shape_is_counts_and_sizes():
    assert shape_of(MAP) == {"kind": "bent strip", "walls": 2, "flat_walls": 1, "joins": 1, "join_angles_degrees": [90], "holes": 1,
                             "longest_mm": 400.0, "narrowest_span_mm": 30.0, "area_mm2": 36000.0}
    assert shape_of({})["walls"] == 0 and shape_of({})["narrowest_span_mm"] is None


def test_the_record_ties_the_answering_mesh_to_the_part_and_names_nothing():
    record = record_of(MAP, SETUP, ANSWER, {"mesh_s": 0.4, "equation_solve_s": 1.1}, asked_size_mm=None)
    assert record["schema"] == SCHEMA
    assert record["ratios"] == {"span_over_thickness": 18.75, "longest_over_span": round(400.0 / 30.0, 4)}
    assert record["mesh"] == {"element": "MITC4", "asked_size_mm": None, "answered_size_mm": 5.0, "elements": 1200,
                              "elements_across_narrowest": 6.0, "size_over_thickness": 3.125, "poor_elements": 0}
    assert record["study"] == study_of(ANSWER["checks"][1]) and record["study"]["meshes"][0] == {"size_mm": 11.25, "elements": 240, "seconds": 0.2}
    assert record["study"]["coarser"] is True and record["study"]["solves"] == 3 and record["study"]["corners_solved_again"] is False
    assert record["setup"] == {"supports": ["clamped"], "loads": ["pressure"], "probes": 1, "criterion": "max_stress", "analysis": "static"}
    assert record["checks"] == {"mesh": True, "displacement": True} and record["standing"] == "pass" and record["seconds"] == 2.5
    assert record["timings"] == {"mesh_s": 0.4, "equation_solve_s": 1.1} and record["solver"]["name"] == "our shell"
    text = json.dumps(record)
    for kept_out in ("made-up-tape", "W1", "W2", "R1", "skin", "web", "S1", "L1", "P1", "H1", "at_mm", "centre_mm", "pressure_kPa", "lowest_strength_ratio"):
        assert kept_out not in text, kept_out


def test_an_answer_with_no_study_and_no_checks_still_has_a_record():
    record = record_of(MAP, {"regions": []}, {"mesh": {"element_size_mm": 5.0}}, {})
    assert record["study"] is None and record["checks"] == {} and record["standing"] is None and record["layup"] == {"regions": 0}
    assert record["mesh"]["size_over_thickness"] is None and record["mesh"]["elements_across_narrowest"] == 6.0


def test_records_are_gathered_from_done_jobs_outcomes_a_line_each(tmp_path):
    from anisotropy_fea.part_record import gathered, main

    record = record_of(MAP, SETUP, ANSWER, {"mesh_s": 0.4})
    for name, outcome in (("a", {"status": "done", "record": record}), ("b", {"status": "stopped", "record": record}),
                          ("c", {"status": "done"}), ("d", {"status": "done", "record": {"schema": "another"}})):
        (tmp_path / name).mkdir()
        (tmp_path / name / "outcome.json").write_text(json.dumps(outcome), encoding="utf-8")
    (tmp_path / "e").mkdir()
    (tmp_path / "e" / "outcome.json").write_text("not json", encoding="utf-8")
    assert gathered(tmp_path) == [record]
    assert main([str(tmp_path), "--out", str(tmp_path / "records.jsonl")]) == 0
    assert [json.loads(line) for line in (tmp_path / "records.jsonl").read_text(encoding="utf-8").splitlines()] == [record]
