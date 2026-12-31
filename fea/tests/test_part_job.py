"""A part's solve as a job (ADR-0170): `python -m anisotropy_fea.part_job` run as the API's job runs it, on the strip the solve's own tests
draw (`test_part_solve.py`). Its part-result is the one `part_solve.solve` answers for the same request; its progress names the stages as
they end; a refusal is the solve's own sentence; a part larger than a hosted job takes, fewer elements for a thicker laminate, is refused
before it is meshed, or before CalculiX once its mesh is counted, and a default size past it is made larger to stay within it; and a
stop names no folder of the machine. The tests that mesh skip when Gmsh is missing and the one that
solves when CalculiX is.
"""

from __future__ import annotations

import json
import subprocess
import sys

import pytest
from part_library import skin_panel_surface
from test_part_solve import CROSS_PLY, clamped, clamped_wing, needs_ccx, needs_gmsh, part, parts, pulled, setup  # noqa: F401  parts is the fixture
from test_plate_step import Drawn

from anisotropy_fea import part_job, part_settle, part_shell, part_solve
from anisotropy_fea.calculix import CalculixError
from anisotropy_fea.part_beam import implied_stiffness
from anisotropy_fea.part_field import FILE as FIELD_FILE
from anisotropy_fea.part_field import OUTPUT_KEY as FIELD_KEY
from anisotropy_fea.part_files import ABAQUS_FILE, ANSYS_FILE
from anisotropy_fea.part_job import EARLY, EARLY_KEY, MOST_ELEMENTS, OUTPUT_KEY, REPORT, STAGES, main, read_request
from anisotropy_fea.stopwatch import PIECES, pieces, reset, timed
from anisotropy_fea.part_settle import DISPLACEMENT_CHECK
from anisotropy_fea.part_map import read_part_map
from anisotropy_fea.part_shell import SOLVER
from anisotropy_fea.part_solve import MESH_CHECK, SCHEMA, PartSolveRefused, most_elements_for, solve, too_many_elements


def request(tmp_path, drawn: dict, stated: dict, **more) -> tuple:
    """The job's folder as the API leaves it: the strip's STEP file as `part.step` and request.json beside it."""
    path, mapped = part(drawn, "strip")
    folder = tmp_path / "input"
    folder.mkdir(exist_ok=True)
    (folder / "part.step").write_bytes(path.read_bytes())
    (folder / "request.json").write_text(json.dumps({"step": "part.step", "part_map": mapped, "setup": stated, **more}), encoding="utf-8")
    return folder / "request.json", path, mapped


def arguments(tmp_path, file) -> list[str]:
    return [str(file), "--out", str(tmp_path / "model"), "--result", str(tmp_path / "outcome.json"), "--progress", str(tmp_path / "progress.json")]


def read(path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def bent_strip() -> dict:
    return setup(["W1"], CROSS_PLY, clamped(("W1", "E4")), pulled((0, 0, 1), ("W1", "E2")))


def untimed(answer: dict) -> dict:
    """A part-result without the seconds it took, its studies' included, which no two runs share."""
    def plain(value):
        if isinstance(value, dict):
            return {key: plain(item) for key, item in value.items() if key != "seconds"}
        return [plain(item) for item in value] if isinstance(value, list) else value
    return plain(answer)


@needs_gmsh
@needs_ccx
def test_the_job_writes_the_part_result_the_solve_answers_and_its_stages_as_they_end(parts, tmp_path):  # noqa: F811  the fixture, by name
    file, path, mapped = request(tmp_path, parts, bent_strip(), element_size_mm=10.0)
    done = subprocess.run([sys.executable, "-m", "anisotropy_fea.part_job", *arguments(tmp_path, file)], capture_output=True, text=True,
                          timeout=300)
    assert done.returncode == 0, done.stdout + done.stderr
    outcome = read(tmp_path / "outcome.json")
    assert outcome["status"] == "done" and outcome["coupon"] is None and outcome["attempt"] is None and outcome["documents"] is None
    assert outcome["outputs"] == {OUTPUT_KEY: str((tmp_path / "model" / REPORT).resolve()),  # with the model as Abaqus and Ansys files (ADR-0180)
                                  "abaqus_model": str((tmp_path / "model" / ABAQUS_FILE).resolve()),
                                  "ansys_model": str((tmp_path / "model" / ANSYS_FILE).resolve()),
                                  FIELD_KEY: str((tmp_path / "model" / FIELD_FILE).resolve())}  # and the result field (ADR-0223)
    assert outcome["repeatable"] is True, "every file written and the second solver's check run: an identical solve may take this one (ADR-0234)"
    assert (tmp_path / "model" / ABAQUS_FILE).read_text(encoding="ascii").startswith("*Heading")
    assert (tmp_path / "model" / ANSYS_FILE).read_text(encoding="ascii").count("SECDATA,") == len(CROSS_PLY)
    written = read(tmp_path / "model" / REPORT)
    direct = part_settle.settle(path, mapped, bent_strip(), element_size_mm=10.0, most_elements=MOST_ELEMENTS).answer
    assert direct["solver"]["name"] == SOLVER  # our shell answers a part with no hole (ADR-0182 amendment 4)
    *checks, twin = written["checks"]  # the solve's own answer, and CalculiX's check of it on the same mesh last among its checks
    *solves, buckles = checks  # and before the twin, whether the strip buckles before its plies fail (ADR-0202 amendment 7)
    assert buckles["name"] == "buckling" and buckles["passed"] and buckles["run"] and buckles["factor"] is None and not buckles["first"]
    standing = written.pop("standing")  # the checks read into one standing, last (ADR-0186 amendment 1)
    direct["implied_stiffness"] = implied_stiffness(direct, mapped, bent_strip())  # and the EI its deflection implies (ADR-0198 amendment 6)
    assert written["implied_stiffness"]["formula"] == "F L^3 / (3 delta)"
    assert written["schema"] == SCHEMA and untimed({**written, "checks": solves}) == untimed(direct)
    verdicts = {c["name"]: c["verdict"] for c in standing["checks"]}
    assert standing["schema"] == "anisotropy.part-standing.v1" and verdicts["second solver"] == "pass"
    # the answer is the finest mesh the displacement's study solved (ADR-0182 amendment 10, below: 48 rows across the 20 mm strip), where
    # the root's lowest ratio lies clear of the clamp's corner; at 10 mm, two elements across, it lies in an element touching it and is
    # not trusted (test_part_standing)
    assert verdicts["singular point"] == "pass", standing
    assert standing["governing"]["ratio"] == min(w["lowest_strength_ratio"] for w in written["walls"])
    assert twin["name"] == "twin" and twin["passed"] and twin["displacement"] < 0.01 and "CalculiX" not in twin["says"] + twin["not_compared"]
    # the answer as it stood before the second solver's check, a file of its own the progress lists from the twin stage on and the
    # outcome never does (ADR-0170 amendment 3): the same numbers, no twin check and no standing
    early = read(tmp_path / "model" / EARLY)
    assert early == {**written, "checks": checks} and "standing" not in early
    assert read(tmp_path / "progress.json")["outputs"] == {EARLY_KEY: str((tmp_path / "model" / EARLY).resolve())}
    assert EARLY_KEY not in outcome["outputs"]
    # the whole mesh refined until the displacement settled (ADR-0182 amendment 10): 10 mm, then 6.67 and 4.44 mm, the 20 mm strip laid
    # in 22, 32 and 48 rows across (theory Section 20.10), so elements lie more than 2 from its free edges and are compared, and the
    # mesh check counts it 48 elements across, its depth at the clamp's corner in its rows' length across, not the size's
    settled = next(c for c in checks if c["name"] == DISPLACEMENT_CHECK)
    assert settled["passed"] and [m["rows"] for m in settled["meshes"]] == [22, 32, 48], settled["says"]
    assert "and its ply stresses away from supports, forces, joints and free edges within " in twin["says"]
    assert written["mesh"]["rows_across"] == {"W1": 48} and next(c for c in checks if c["name"] == MESH_CHECK)["passed"]
    lowest = min(written["walls"], key=lambda wall: wall["lowest_strength_ratio"])
    assert outcome["message"] == outcome["result"] == (
        f"Solved: the lowest strength ratio is {lowest['lowest_strength_ratio']:.4g} (max_stress) on wall W1, ply {lowest['ply']}; the largest "
        f"displacement is {written['displacement']['largest_mm']:.4g} mm on wall W1")
    assert outcome["summary"] == {"elements": 2208, "nodes": written["mesh"]["nodes"], "walls": 1, "element_size_mm": 4.44444,
                                  "seconds": written["seconds"], "round_a_hole": 64}
    progress = read(tmp_path / "progress.json")
    assert list(STAGES) == ["check", "mesh", "solve", "read", "settle", "refine", "study", "cases", "twin"]
    assert progress["stage"] is None and progress["done"] == ["check", "mesh", "solve", "read", "refine", "twin"], "a part with no hole has no holes' study"
    stages = {"check_s", "mesh_s", "solve_s", "read_s", "refine_s", "twin_s"}
    assert stages <= set(progress["timings"]) and set(progress["timings"]) - stages <= set(PIECES)
    spent = {piece: seconds for piece, seconds in progress["timings"].items() if piece in PIECES}  # what the stages' seconds went on
    assert {"geometry_mesh_s", "assemble_s", "equation_solve_s", "read_answer_s", "corner_check_s", "buckling_beside_s", "calculix_deck_s",
            "calculix_run_s", "calculix_read_s", "twin_compare_s", "standing_s", "model_files_s", "result_field_s"} == set(spent) == set(PIECES)
    assert all(seconds >= 0.0 for seconds in spent.values()) and sum(spent.values()) <= outcome["seconds"] + 0.1 * len(spent)
    assert all(piece.endswith("_s") for piece in PIECES), "the page's steps leave out a timing whose name ends _s"
    # the job in derived numbers (ADR-0170 amendment 4, `part_record`): in the outcome, never among the outputs a job files
    record = outcome["record"]
    assert record["schema"] == "anisotropy.part-job-record.v1" and "record" not in outcome["outputs"]
    assert record["part"]["walls"] == 1 and record["part"]["narrowest_span_mm"] == 20.0 and record["part"]["holes"] == 0
    assert record["layup"]["plies_most"] == len(CROSS_PLY) and record["layup"]["angle_share"]["other"] == 0.0
    assert record["mesh"]["asked_size_mm"] == 10.0 and record["mesh"]["answered_size_mm"] == 4.44444 and record["mesh"]["elements"] == 2208
    assert record["mesh"]["elements_across_narrowest"] == round(20.0 / 4.44444, 4)
    assert record["study"]["settled"] and [m["elements"] for m in record["study"]["meshes"]] == [m["elements"] for m in settled["meshes"]]
    assert record["checks"]["twin"] is True and record["standing"] == standing.get("verdict")
    assert record["solver"] == {"name": SOLVER, "factors": "superlu"} and record["timings"] == progress["timings"]
    assert "im7" not in json.dumps(record).lower() and "W1" not in json.dumps(record), "no material and no wall is named"


@needs_gmsh
@needs_ccx
def test_a_part_with_a_hole_is_answered_by_our_shell_its_rings_refined_and_then_checked_by_the_twin_on_that_mesh(tmp_path):
    """A part with a hole is answered by our shell since its rings round a hole are refined until the answer settles (ADR-0182
    amendment 8): the skin panel drilled 10 and 16 mm, clamped at one end and pulled at the other, is solved by our shell, its rings
    refined (the `settle` stage), and CalculiX then solves the mesh the answer settled on as its twin (the `twin` stage)."""
    folder = tmp_path / "input"
    folder.mkdir()
    step = Drawn(folder).write(skin_panel_surface, "part.step")
    mapped = read_part_map(step)
    stated = setup(["W1"], CROSS_PLY, clamped(("W1", "E4")), pulled((1000, 0, 0), ("W1", "E2")))
    (folder / "request.json").write_text(json.dumps({"step": "part.step", "part_map": mapped, "setup": stated, "element_size_mm": 8.0}),
                                         encoding="utf-8")
    assert main(arguments(tmp_path, folder / "request.json")) == 0
    written = read(tmp_path / "model" / REPORT)
    assert written["solver"]["name"] == SOLVER and written["mesh"]["element"] == part_shell.ELEMENT
    checks = {check["name"]: check for check in written["checks"]}
    study, twin = checks[part_solve.HOLE_CHECK], checks["twin"]
    assert len(study["series"]) >= 3 and study["series"][0]["round"] == part_solve.ROUND_A_HOLE, study["says"]
    assert twin["passed"], twin["says"]
    assert read(tmp_path / "progress.json")["done"] == ["check", "mesh", "solve", "read", "settle", "refine", "twin"]
    assert read(tmp_path / "outcome.json")["summary"]["round_a_hole"] == study["series"][-1]["round"], "the twin solved the settled mesh"


@needs_gmsh
@needs_ccx
def test_a_request_that_asks_for_a_mesh_study_is_solved_on_three_meshes_and_its_answer_carries_the_study(tmp_path):
    """ADR-0189: `"mesh_study": true` solves the skin panel at 8, 5.33 and 3.56 mm in place of the holes' own study (the `study` stage,
    not `settle`); the answer is the finest mesh's, with the study as `mesh_study`, its standing has a `mesh study` line, and the
    outcome's summary counts the meshes."""
    folder = tmp_path / "input"
    folder.mkdir()
    step = Drawn(folder).write(skin_panel_surface, "part.step")
    mapped = read_part_map(step)
    stated = setup(["W1"], CROSS_PLY, clamped(("W1", "E4")), pulled((1000, 0, 0), ("W1", "E2")))
    (folder / "request.json").write_text(json.dumps({"step": "part.step", "part_map": mapped, "setup": stated, "element_size_mm": 8.0,
                                                     "mesh_study": True}), encoding="utf-8")
    assert main(arguments(tmp_path, folder / "request.json")) == 0
    written = read(tmp_path / "model" / REPORT)
    study = written["mesh_study"]
    assert study["schema"] == "anisotropy.part-mesh-study.v1" and len(study["meshes"]) == 3
    assert [round(m["element_size_mm"], 3) for m in study["meshes"]] == [8.0, 5.333, 3.556]
    assert written["mesh"]["elements"] == study["meshes"][-1]["elements"]
    # the panel has holes, which our own shell answers since ADR-0182 amendment 8: its twin solves the finest mesh after the study
    assert read(tmp_path / "progress.json")["done"] == ["check", "mesh", "solve", "read", "study", "twin"]
    line = next(c for c in written["standing"]["checks"] if c["name"] == "mesh study")
    assert line["says"].startswith("a mesh study on 3 meshes: the lowest strength ratio ")
    assert read(tmp_path / "outcome.json")["summary"]["meshes"] == 3


@needs_gmsh
def test_a_refusal_is_the_solves_own_sentence_and_no_part_result_is_written(parts, tmp_path):  # noqa: F811  the fixture, by name
    stated = bent_strip()
    stated["supports"][0]["on"] = [{"wall": "W1", "edge": "E9"}]
    file, _, _ = request(tmp_path, parts, stated)
    assert main(arguments(tmp_path, file)) == 2
    outcome = read(tmp_path / "outcome.json")
    assert outcome["status"] == "refused" and outcome["outputs"] == {} and outcome["result"] is None and outcome["summary"] is None
    assert outcome["message"] == "The setup is not ready to solve: S1 names edge E9 of W1, which has no such edge: its edges are E1, E2, E3 and E4"
    assert not (tmp_path / "model" / REPORT).exists()
    assert read(tmp_path / "progress.json")["done"] == ["check"]


@needs_gmsh
def test_a_part_larger_than_a_hosted_job_takes_is_refused_before_it_is_meshed(parts, tmp_path):  # noqa: F811  the fixture, by name
    """The strip's 4000 mm2 at 0.3 mm would take 44,445 elements, past the job's 30,000 for its 8 plies: refused at the check, never
    meshed, in the words the solve uses for a model too large; at 5 mm, with a ceiling of 100, the same."""
    file, _, _ = request(tmp_path, parts, bent_strip(), element_size_mm=0.3)
    assert MOST_ELEMENTS == 30_000
    assert main(arguments(tmp_path, file)) == 2
    outcome = read(tmp_path / "outcome.json")
    assert outcome["status"] == "refused" and outcome["message"] == (
        "At 0.3 mm the part's surfaces would take about 44,445 elements, and a solve here takes at most 30,000: give a larger element size")
    assert read(tmp_path / "progress.json")["done"] == ["check"], "refused before the mesh"
    file, _, _ = request(tmp_path, parts, bent_strip(), element_size_mm=5.0)
    assert main([*arguments(tmp_path, file), "--most", "100"]) == 2
    assert read(tmp_path / "outcome.json")["message"] == (
        "At 5 mm the part's surfaces would take about 160 elements, and a solve here takes at most 100: give a larger element size")


@needs_gmsh
def test_a_thicker_laminate_takes_fewer_elements_and_is_told_so(parts, tmp_path):  # noqa: F811  the fixture, by name
    """The ceiling is stated for 8 plies; 32 take 12,993, as many as CalculiX's estimated memory allows at 30,000 of 8. The strip at
    0.5 mm, about 16,000 elements, is within the ceiling with its 8 plies and past it with 32, refused at the check in words that name
    its plies."""
    thick = setup(["W1"], CROSS_PLY * 4, clamped(("W1", "E4")), pulled((0, 0, 1), ("W1", "E2")))
    file, _, _ = request(tmp_path, parts, thick, element_size_mm=0.5)
    assert main(arguments(tmp_path, file)) == 2
    assert read(tmp_path / "outcome.json")["message"] == (
        "At 0.5 mm the part's surfaces would take about 16,000 elements, and a solve here takes at most 12,993 elements of 32 plies: give "
        "a larger element size")
    assert read(tmp_path / "progress.json")["done"] == ["check"], "refused before the mesh"


def test_the_ceiling_is_stated_for_eight_plies_and_lowered_for_more_as_calculixs_memory_grows():
    """CalculiX's memory an element grows as a + b plies + c plies^2 (`calculix.TWIN_MEMORY_FIT`), which the part solves measured for
    ADR-0170 follow: the most for thicker laminates keeps the estimate at the ceiling's, and a part of two layups weighs each by its area."""
    assert most_elements_for(30_000, [2]) == most_elements_for(30_000, [8]) == most_elements_for(30_000, [4, 8], [1, 3]) == 30_000
    assert [most_elements_for(30_000, [plies]) for plies in (16, 32, 64)] == [23_460, 12_993, 4_853]
    assert most_elements_for(30_000, [8, 16], [2000.0, 2000.0]) == 26_323  # between 8 plies' and 16's
    assert str(too_many_elements(27_000, 26_323, 1.2, about=True, plies=[8, 16])) == (
        "At 1.2 mm the part's surfaces would take about 27,000 elements, and a solve here takes at most 26,323 elements of layups of 8 to "
        "16 plies: give a larger element size")


@needs_gmsh
def test_a_mesh_that_holds_more_than_the_ceiling_is_refused_before_calculix(parts):  # noqa: F811  the fixture, by name
    """At 6 mm the strip's area holds 112 elements, and the mesh, whole elements across its 20 mm and along its 200 mm, holds 136."""
    path, mapped = part(parts, "strip")
    stages = []
    with pytest.raises(PartSolveRefused) as caught:
        solve(path, mapped, bent_strip(), element_size_mm=6.0, most_elements=120, on_stage=stages.append)
    assert str(caught.value) == "At 6 mm the part's surfaces take 136 elements, and a solve here takes at most 120: give a larger element size"
    assert stages == ["check", "mesh"], "CalculiX never started"


class Meshed(Exception):
    """Raised where the solve would put on its loads and start its shell, ours or CalculiX's, once its mesh has passed the ceiling."""


def meshed_models(monkeypatch) -> list:
    """The models the solve meshes and passes to its shell, which then stop it: a test of the mesh and its ceiling without a solve. The
    shell is ours (`part_shell.solve_model`) or, for a part with a hole, CalculiX's, which starts with its loads."""
    models = []

    def stop(model, *_):
        models.append(model)
        raise Meshed

    monkeypatch.setattr(part_solve, "applied_forces", stop)
    monkeypatch.setattr(part_shell, "solve_model", stop)
    return models


@needs_gmsh
def test_the_wings_default_size_is_made_larger_to_stay_within_the_jobs_ceiling_and_says_so(tmp_path, monkeypatch):
    """The product's wing at its rule's size, 7.4 mm (4 across its narrowest wall), would take about 35,347 elements, past the job's
    30,000. With no size asked for, the size is made larger, to 8.5 mm, a tenth under the ceiling by its area; its mesh holds 28,464
    and passes the ceiling, and the sentence says so. Asked for 7.4 mm, the solve refuses it as before. The solve is stopped where
    CalculiX would start: a mesh of 28,464 takes minutes to solve, and the strip's test below solves a grown size."""
    step = tmp_path / "wing.step"
    mapped, stated = clamped_wing(step)
    models, stages = meshed_models(monkeypatch), []
    with pytest.raises(Meshed):
        solve(step, mapped, stated, most_elements=MOST_ELEMENTS, on_stage=stages.append)
    (model,) = models
    assert stages == ["check", "mesh"] and model.element_size_mm == 8.5 and model.mesh.elements.shape[0] == 28_464 <= MOST_ELEMENTS
    assert model.size_rule == (
        "the part's 1.93556e+06 mm2 over about 2000 elements, and at least 4 across its narrowest wall (29.7068 mm), to two figures, gave "
        "7.4 mm and about 35,347 elements; the size was made larger to stay within the 30,000 elements a solve here takes, to 8.5 mm, so "
        "the narrowest wall is 3.5 elements across")
    with pytest.raises(PartSolveRefused) as caught:
        solve(step, mapped, stated, element_size_mm=7.4, most_elements=MOST_ELEMENTS)
    assert str(caught.value) == ("At 7.4 mm the part's surfaces would take about 35,347 elements, and a solve here takes at most 30,000: "
                                 "give a larger element size")


@needs_gmsh
@needs_ccx
def test_a_default_size_made_larger_for_the_ceiling_is_solved_and_its_result_says_why(parts, tmp_path):  # noqa: F811  the fixture
    """The strip's rule gives 1.4 mm, about 2,041 elements. Under a ceiling of 1,000 and with no size asked for, the job makes it 2.1 mm
    and solves it, and the part-result says where its size came from."""
    file, _, _ = request(tmp_path, parts, bent_strip())
    assert main([*arguments(tmp_path, file), "--most", "1000"]) == 0
    mesh = read(tmp_path / "model" / REPORT)["mesh"]
    assert mesh["element_size_mm"] == 2.1 and mesh["elements"] <= 1000
    assert mesh["element_size_from"] == (
        "the part's 4000 mm2 over about 2000 elements, and at least 4 across its narrowest wall (20 mm), to two figures, gave 1.4 mm and "
        "about 2,041 elements; the size was made larger to stay within the 1,000 elements a solve here takes, to 2.1 mm, so the narrowest "
        "wall is 9.5 elements across")


@needs_gmsh
def test_without_a_ceiling_or_within_it_the_default_size_is_the_rules(parts, monkeypatch):  # noqa: F811  the fixture, by name
    """The studio tool's solve, run locally, has no ceiling: the strip keeps its rule's 1.4 mm and its sentence, as it does under a
    ceiling its count is within. A size grown for a thicker laminate's lower ceiling names its plies."""
    path, mapped = part(parts, "strip")
    rule = "the part's 4000 mm2 over about 2000 elements, and at least 4 across its narrowest wall (20 mm), to two figures"
    models = meshed_models(monkeypatch)
    for most in (None, MOST_ELEMENTS):
        with pytest.raises(Meshed):
            solve(path, mapped, bent_strip(), most_elements=most)
    assert [(model.element_size_mm, model.size_rule) for model in models] == [(1.4, rule), (1.4, rule)]
    assert part_solve.size_within_ceiling(mapped, 1_500, [32]) == (1.8, (
        f"{rule}, gave 1.4 mm and about 2,041 elements; the size was made larger to stay within the 1,500 elements of 32 plies a solve here "
        "takes, to 1.8 mm, so the narrowest wall is 11 elements across"))


def test_a_part_whose_grown_size_leaves_its_narrowest_wall_under_two_elements_across_is_refused(parts):  # noqa: F811  the fixture
    """A size made larger for the ceiling is never so large that the narrowest wall has fewer than two elements across, which could not
    bend it: the strip, 20 mm wide, held to 30 elements would need 13 mm elements, so it is refused in words that say why."""
    _, mapped = part(parts, "strip")
    assert part_solve.size_within_ceiling(mapped, 50)[0] == 9.4  # 20 mm across 9.4 mm elements: two across, kept
    with pytest.raises(PartSolveRefused, match=r"too large to solve here: within the 30 elements a solve here takes, the element size "
                       r"would be 13 mm, and its narrowest wall \(20 mm\) would be fewer than 2 elements across"):
        part_solve.size_within_ceiling(mapped, 30)


def test_the_request_names_its_step_file_by_its_name_alone_in_its_own_folder(tmp_path):
    (tmp_path / "part.step").write_text("ISO-10303-21;", encoding="utf-8")
    file = tmp_path / "request.json"
    for named, said in (("part.step", None), ("../part.step", "by the file's name alone"), (str(tmp_path / "part.step"), "by the file's name alone"),
                        ("other.step", "is not there")):
        file.write_text(json.dumps({"step": named, "part_map": {}, "setup": {}, "element_size_mm": 4}), encoding="utf-8")
        if said is None:
            assert read_request(file) == (tmp_path / "part.step", {}, {}, 4)
        else:
            with pytest.raises(PartSolveRefused, match=said):
                read_request(file)
    file.write_text("not json", encoding="utf-8")
    with pytest.raises(PartSolveRefused, match="The request is not a JSON file"):
        read_request(file)


@pytest.mark.parametrize("fault, said", [
    (CalculixError("CalculiX not found: set ANISOTROPY_CCX; looked in /srv/jobs/1234/model"), "CalculiX is not installed where this job ran"),
    (RuntimeError("could not open /srv/jobs/1234/input/part.step"), "the solve stopped on a fault of its own (RuntimeError)"),
    (part_job.OutOfTime(), "ran out of time before the part had broken, so it has no breaking load. Run it again, or with larger elements if it ends so twice"),
])
def test_a_run_this_machine_cannot_finish_stops_in_words_that_name_no_folder(tmp_path, monkeypatch, fault, said):
    (tmp_path / "part.step").write_text("ISO-10303-21;", encoding="utf-8")
    file = tmp_path / "request.json"
    file.write_text(json.dumps({"step": "part.step", "part_map": {}, "setup": {}}), encoding="utf-8")

    def stops(*_args, **_kwargs):
        raise fault

    monkeypatch.setattr(part_job, "settle", stops)
    assert main(arguments(tmp_path, file)) == 2
    outcome = read(tmp_path / "outcome.json")
    assert outcome["status"] == "stopped" and said in outcome["message"] and "/" not in outcome["message"] and not outcome["outputs"]
    assert outcome["repeatable"] is False  # no such run stands for the next one


@pytest.mark.parametrize(("more", "called"), [
    ({"sweep": {"what": "total_thickness", "walls": ["W1"], "values": [1, 2]}}, "solve_cases"), ({"sweep": {"what": "size"}}, "solve_study"),
    ({"mesh_study": True}, "study"), ({}, "settle")])
def test_a_job_of_several_solves_keeps_them_on_one_kind_of_mesh(tmp_path, monkeypatch, more, called):
    """The elements along a ply's fibres take most of a job's time for one solve (ADR-0205 amendment 13): a job of several solves asks
    each of them for rings, a job of one does not."""
    (tmp_path / "part.step").write_text("ISO-10303-21;", encoding="utf-8")
    file, asked = tmp_path / "request.json", []
    file.write_text(json.dumps({"step": "part.step", "part_map": {}, "setup": {}, **more}), encoding="utf-8")

    def solved(*_args, in_rings=None, until=None, **_kwargs):
        asked.append(in_rings)
        assert until is not None  # every solve of a job knows when the job's time runs out
        raise PartSolveRefused("enough")

    monkeypatch.setattr(part_job, "solve", solved)
    monkeypatch.setattr(part_job, "settle", lambda *args, solve_at=None, **kwargs: (solve_at or solved)(*args, **kwargs))
    for name in {"solve_cases", "solve_study", "study"} - {called}:
        monkeypatch.setattr(part_job, name, None)
    if called in ("solve_cases", "solve_study", "study"):
        monkeypatch.setattr(part_job, called, lambda *args, solve_at, **_: solve_at(*args))
    assert main(arguments(tmp_path, file)) in (1, 2)
    assert asked == [None if called == "settle" else part_job.IN_TURN]


def test_the_headline_of_a_solve_with_no_strength_ratio_says_why():
    """A part whose plies state no strengths is solved for its displacements (ADR-0169 amendment 4): the headline says why no ratio."""
    from anisotropy_fea.part_job import headline
    answer = {"walls": [{"id": "W1", "lowest_strength_ratio": None}], "displacement": {"largest_mm": 1.5, "wall": "W1"},
              "strength_ratios_missing": "M1 states no strengths, so its plies have no strength ratio"}
    assert headline(answer) == ("Solved: the largest displacement is 1.5 mm on wall W1; M1 states no strengths, so its plies have no "
                                "strength ratio")
    assert headline({**answer, "strength_ratios_missing": None}).endswith("; no ply is stressed")


def test_a_piece_inside_another_is_the_outer_ones_and_a_name_that_is_no_piece_is_refused():
    reset()
    with timed("corner_check_s"):
        with timed("assemble_s"):  # one more solve's assembly: the check's seconds, counted once
            pass
    with timed("model_files_s"):
        pass
    assert list(pieces()) == ["corner_check_s", "model_files_s"] and all(seconds >= 0.0 for seconds in pieces().values())
    with pytest.raises(ValueError, match="No piece 'lunch_s'"):
        with timed("lunch_s"):
            pass
    reset()
    assert pieces() == {}


@pytest.mark.parametrize("why, kept", [("it did not finish within its time on this mesh", False), ("it stopped on a fault of its own", False),
                                       ("it is not installed where this ran", False), ("the mesh has more elements than it takes here", True)])
def test_a_solve_stands_for_an_identical_one_only_when_its_checks_would_end_the_same_again(why, kept):
    """ADR-0234: a second solver's check cut short by this run or this machine may well end otherwise the next time; one left out for the
    part's own reason will not."""
    from anisotropy_fea.part_shell import THIS_RUNS_OWN, twin_not_run

    assert (twin_not_run(why)["why"] not in THIS_RUNS_OWN) is kept


@needs_gmsh
@pytest.mark.parametrize("fault", (False, True))
def test_a_pressed_strip_is_answered_with_whether_it_buckles_first_and_a_fault_there_is_said_not_hidden(tmp_path, parts, monkeypatch, fault):  # noqa: F811
    """ADR-0202 amendment 7: the job finds the lowest buckling factor beside the answer, and where that cannot run the answer says so,
    and another run of the same request is not taken to end the same."""
    if fault:
        monkeypatch.setattr(part_job, "put_beside", lambda *_: 1 / 0)
    file, _, _ = request(tmp_path, parts, setup(["W1"], CROSS_PLY, clamped(("W1", "E4")), pulled((-100, 0, 0), ("W1", "E2"))), element_size_mm=10.0)
    assert main(arguments(tmp_path, file)) == 0
    written, outcome = read(tmp_path / "model" / REPORT), read(tmp_path / "outcome.json")
    check, = (c for c in written["checks"] if c["name"] == "buckling")
    if fault:
        assert check["run"] is False and check["why"] == part_shell.OWN_FAULT and "was not checked" in check["says"]
        assert outcome["repeatable"] is False
        return
    # Euler's load of a strip clamped at one end, its width over the bending compliance d11
    assert check["run"] and check["first"] and check["factor"] < 1 < check["strength"]
    assert outcome["message"].endswith(f"it buckles first, at {check['factor']:.3g} times the loads")
    assert written["standing"]["opening"].startswith("It buckles first") and outcome["repeatable"] is not False
