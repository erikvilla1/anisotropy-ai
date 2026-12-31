"""A part's solve as a job (ADR-0170): the solve of ADR-0169 (`part_solve.solve`), run in a process of its own the way a wing's check
is (ADR-0119), so the API can start it, follow its stage and read its answer when it ends.

    python -m anisotropy_fea.part_job request.json --out DIR --result outcome.json --progress progress.json [--most N]

`request.json` is {"step": the STEP file's name, a file in the request's own folder, "part_map": the file's part map, "setup": the setup
(`anisotropy.part-setup.v1`), and optionally "element_size_mm" and "mesh_study": true}, as the studio tool's `part-solve` takes it: the file is named by its
name alone, so a request reaches no other file. The job writes DIR/part-result.json, the part-result (`anisotropy.part-result.v1`),
with the model it solved beside it as an Abaqus and an Ansys input file (`part_files`, ADR-0180: `abaqus_model` and `ansys_model` among
the outputs; left out, with the cause on the console, if a file cannot be written) and its result field, each element's and node's
values on the mesh the answer came from (`part_field`, ADR-0223: `result_field` among the outputs, left out the same way), and like the
wing's check its progress after every
stage (`STAGES`: the map and the setup checked, the mesh, the solve, the answer read, and the second solver's check) and its outcome at
the end: `done` with the files, `refused` with the solve's own sentence
(`part_solve.PartSolveRefused`, which never states a path or the kernel's words, a CalculiX failure included), or `stopped` when this
machine could not solve the part (no Gmsh, no CalculiX, a fault of ours), in words that name no folder; the cause goes to the console.

The part is answered by the shell `part_solve.answering_shell` names (ADR-0182 amendment 4): our own (`part_shell`), a part with a hole
too (amendment 8). When ours answers, CalculiX solves the same mesh as its twin once the answer is written
(`part_shell.second_solver_check`, the stage `twin`), and the answer's checks gain the twin check: passed, failed, or not run with
why; a part's natural frequencies, and a buckling answer's factors beside its static twin, are checked by CalculiX's frequency or
buckle step on the same mesh (`part_modes.modes_twin_check`, ADR-0202 amendment 2). The answer stands whatever the twin does, and a
job that stops during the twin leaves the answer written. Before the twin starts the job tells the answer as it stands: a file of its
own (`EARLY`) that its progress lists from then on (`EARLY_KEY`, ADR-0170 amendment 3), for whoever follows the job to show. Last, the answer's
checks are read into one standing (`part_standing`, ADR-0186 amendment 1), `standing` in the part-result, that every answer about the
result opens with: whether it is to be trusted, its governing value, and each check's verdict; an answer whose standing cannot be read
is written without one.

A part whose surfaces would take more than `MOST_ELEMENTS` elements at the element size, fewer for laminates of more than 8 plies
(`part_solve.most_elements_for`), is refused before it is meshed, in the solve's own words (give a larger element size), and one whose
mesh holds more is refused before it is solved. A part with a hole is then solved again with its holes' rings refined until its
answer settles (`part_hole_study.settle`, ADR-0169 amendment 6, ADR-0182 amendment 8: the `settle` stage), within the same ceiling.
A part our shell answers is then solved again with its whole mesh refined until its displacement settles (`part_settle.settle`,
ADR-0182 amendment 10: the `refine` stage), within the same ceiling, and its twin solves the mesh the answer came from, the finest.
The study of the whole mesh refines a part's buckling too, until its lowest buckling factor settles (ADR-0202 amendment 4); a part's
natural frequencies and its plies followed to failure keep the one mesh (ADR-0202, ADR-0205), and a mesh study settles them. A request that asks for a mesh study (`"mesh_study": true`, ADR-0189) is
solved instead on three meshes, each finer everywhere by one factor (`part_mesh_study.study`: the `study` stage), within the same
ceiling; the answer is the finest mesh's, with the study as its `mesh_study`. A request with a sweep (`"sweep"`, ADR-0171 amendment 7)
is solved once for each of its values, each as any setup is (`part_cases.solve_cases`: the `cases` stage); the answer is the first
case's, with every case's numbers as its `cases`. A setup with its own load cases (ADR-0169 amendment 13) is solved once for each
(`part_cases.solve_load_cases`, the same stage); the answer is the governing case's, with every case beside it as its `load_cases`,
and the twin, the standing and the files are that case's. Nothing here computes a result: `part_solve`, `part_shell` and the studies do.
A done job's outcome also says whether the same request would end the same again (`repeatable`, ADR-0234), and holds its `record` (`part_record.record_of`, ADR-0170 amendment 4): the part, the mesh that answered and the
seconds in derived numbers, for what a later job can learn from it; never among the outputs, and stored nowhere by the service.
"""

from __future__ import annotations

import argparse
import json
import time
import traceback
from collections.abc import Callable
from functools import partial
from pathlib import Path

from .calculix import CalculixError
from .part_files import write_files
from .part_beam import implied_stiffness
from .part_beside import not_found, put_beside
from .part_cases import CASES_STAGE, all_loads, case_setup, has_load_cases, load_case_setups, solve_cases, solve_load_cases
from .part_damage import NOT_ENDED, one_place_reads_high
from .part_field import OUTPUT_KEY as FIELD_KEY
from .part_field import write_field
from .part_hole_study import SETTLE_STAGE
from .part_mesh_study import STUDY_STAGE, study
from .part_pressed import CHECK as BUCKLES
from .part_pressed import JUDGED
from .part_record import record_of
from .part_modes import BUCKLING_TWIN, modes_twin_check
from .part_settle import BUCKLING_CHECK, DISPLACEMENT_CHECK, REFINE_STAGE, rows_at, settle
from .part_shell import OWN_FAULT, SOLVER, THIS_RUNS_OWN, second_solver_check, twin_not_run
from .part_size_study import solve_study
from .part_solve import HOLE_CHECK, IN_TURN, MESH_CHECK, OutOfTime, PartSolveRefused, Solved, solve
from .part_standing import standing_of
from .stopwatch import pieces, reset, timed
from .wing_shape import ShapeError

STAGES = ("check", "mesh", "solve", "read", SETTLE_STAGE, REFINE_STAGE, STUDY_STAGE, CASES_STAGE, "twin")  # what `part_solve.solve`
# tells as it goes (`on_stage`), then the study of a part's holes (`part_hole_study.settle`, ADR-0182 amendment 8), which a part with no
# hole never reaches, then the study of a part's displacement (`part_settle.settle`, amendment 10), or the mesh study when the request
# asks for one (`part_mesh_study.study`, ADR-0189); a request with a sweep solves its cases after the first (`part_cases.solve_cases`,
# ADR-0171 amendment 7: the `cases` stage); then the second solver's check of a part our shell answers
REPORT = "part-result.json"
OUTPUT_KEY = "part_result"  # the key the outcome lists the part-result under, as a wing's check lists its report
EARLY = "part-result-early.json"
RECORD_KEY = "record"  # the outcome's key for the job in derived numbers (`part_record`, ADR-0170 amendment 4)
EARLY_KEY = "part_result_early"  # the key the progress lists the answer under while a second solver still checks it (ADR-0170
# amendment 3): the part-result as the solve left it, with no second solver's check and no standing yet. The outcome never lists it
# The most elements a part's solve takes as a hosted job, for laminates of 8 plies or fewer; thicker ones take fewer
# (`part_solve.most_elements_for`: 23,460 of 16 plies, 12,993 of 32, 4,853 of 64; ADR-0064 amendment 6). A solver container has
# 8 GiB (standard-3, ANISOTROPY_SOLVER_MEMORY_GIB in wrangler.jsonc), holds the API's own process beside the job, and runs one job, which the queue stops
# after 12 minutes (worker/solver-queue.ts, JOB_TIMEOUT_MS). Measured on a 200 mm square plate, pinned, under a pressure (ADR-0170):
# 8 plies took 4.5 GiB and 108 s at 25,600 elements, 6.4 GiB and 163 s at 35,344, 7.2 GiB and 180 s at 40,000; 32 plies 9.8 GiB at
# 25,600. The memory runs out long before the time. 30,000 of 8 plies come to about 5.4 GiB, leaving 2.6 GiB; 35,000 would leave 1.6,
# and less once the API's process is counted. A first choice, to be revised from the hosted jobs' peak memory (jobs.peak_memory_bytes).
MOST_ELEMENTS = 30_000
# A part followed to failure is stopped for good once its job has run this long (s): the queue stops a job after 12 minutes and its answer is
# then lost, and what comes after the solve needs its own time. A safety stop, for a machine far slower than the work limits were set on
# (`part_solve.ALONG_WORK`, `part_settle.PULL_STOP_WORK`): it gives no load, never another one (ADR-0205 amendment 14)
FOLLOWED_S = 640.0
OUT_OF_TIME = ("The solve ran out of time before the part had broken, so it has no breaking load. Run it again, or with larger elements if it "
               "ends so twice")


def read_request(path: Path) -> tuple[Path, dict, dict, object]:
    """The request's STEP file, part map, setup and element size (None when it names none). Refused, in a plain sentence, when the request
    is not JSON or lacks one of the three, or names its STEP file by anything but its name in the request's own folder, or that file is
    not there. The map, the setup and the size are the solve's to judge."""
    try:
        request = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        raise PartSolveRefused("The request is not a JSON file") from None
    if not isinstance(request, dict) or not {"step", "part_map", "setup"} <= set(request) or not isinstance(request["step"], str):
        raise PartSolveRefused("The request names the STEP file (step), its part map (part_map) and the setup (setup)")
    if Path(request["step"]).name != request["step"] or request["step"] in ("", ".", ".."):
        raise PartSolveRefused("The request names its STEP file by the file's name alone, in the request's own folder")
    step = path.parent / request["step"]
    if not step.is_file():
        raise PartSolveRefused("The request's STEP file is not there")
    return step, request["part_map"], request["setup"], request.get("element_size_mm")


def study_asked(path: Path) -> bool:
    """Whether the request asks for a mesh study (`"mesh_study": true`, ADR-0189); read after `read_request` has read it whole."""
    return json.loads(path.read_text(encoding="utf-8")).get("mesh_study") is True


def sweep_asked(path: Path) -> dict | None:
    """The request's sweep (`"sweep"`, ADR-0171 amendment 7), or None; read after `read_request` has read it whole. A request that asks
    for a sweep and a mesh study is refused: the study solves three meshes of each case, past one job's ceiling."""
    request = json.loads(path.read_text(encoding="utf-8"))
    if request.get("sweep") is None:
        return None
    if request.get("mesh_study") is True:
        raise PartSolveRefused("A request asks for a mesh study or a sweep of cases, not both: run the study on one case")
    if has_load_cases(request.get("setup")):
        raise PartSolveRefused("A request asks for a sweep of a setup with load cases: sweep one case's setup, or solve the cases")
    return request["sweep"]


def headline(answer: dict) -> str:
    """`_headline`, and where the part buckles before its plies fail, that first (ADR-0202 amendment 7)."""
    found = next((c for c in answer.get("checks") or [] if c.get("name") == BUCKLES), None)
    if not (found or {}).get("first") or answer.get("analysis", "static") not in JUDGED:
        return _headline(answer)
    of = "the loads" if found.get("case") is None else f"load case {found['case']}"
    return f"{_headline(answer)}; it buckles first, at {'no more than ' if found.get('settled') is False else ''}{found['factor']:.3g} times {of}"


def _headline(answer: dict) -> str:
    """The part-result in one line, for the outcome and the run record: the lowest strength ratio and its wall, and the largest
    displacement; and, when the mesh is too coarse beside a small feature, the walls whose ratio can read high (ADR-0169
    amendment 3); and the walls whose stress at the holes is not known from this mesh, past those the mesh check named (ADR-0169
    amendment 6); and, when the displacement has not settled, the error the study estimates is left in it, or that it is not known from
    this mesh, or, where its walls' joints moved it as the mesh was refined, that it is not known to better than how the part's corners
    are modelled (ADR-0182 amendment 10)."""
    found = answer.get("size_study")
    if isinstance(found, dict):  # a study of a size (ADR-0224): how many samples, the pick, then the sample answered's own line
        unit = f" {found['unit']}" if found.get("unit") else ""
        solved = sum(1 for sample in found["samples"] if sample["solved"])
        if found.get("best") is not None:
            best = found["samples"][found["best"]]
            said = f"the lightest that passes its rules is {best['value']:.4g}{unit}, {best['numbers']['mass_g']:.4g} g"
        else:
            said = "no sample passes its rules"
        shown = found["samples"][found["shown"]]
        return (f"Studied {found['size']} at {len(found['samples'])} values, {solved} solved: {said}. At {shown['value']:.4g}{unit}: "
                f"{_headline({key: value for key, value in answer.items() if key != 'size_study'})}")
    if answer.get("analysis") == "frequencies":  # ADR-0202
        hz = ", ".join(f"{mode['hz']:.4g}" for mode in answer["modes"])
        return f"Solved: the lowest natural frequencies are {hz} Hz"
    if answer.get("analysis") == "buckling":  # the static answer's line, and its lowest buckling factor (ADR-0202 amendment 1), and
        # where it has not settled as the mesh was refined, the error left, or that it is not known from this mesh (amendment 4)
        lowest = (answer.get("buckling") or {}).get("lowest_factor")
        said = (f"the lowest buckling factor is {lowest:.4g}" if lowest is not None
                else "the loads as stated do not buckle it: they pull more than they press")
        moving = next((check for check in answer.get("checks") or [] if check.get("name") == BUCKLING_CHECK and not check.get("passed")), None)
        if moving is not None:
            said += ("; it is not known to better than how the part's corners are modelled"
                     if moving.get("corners") and not moving["corners"].get("passed")
                     else "; it is not known from this mesh" if moving.get("left") is None
                     else f"; it has not settled: about {100 * moving['left']:.2g} % may remain")
        return f"{_headline({**answer, 'analysis': 'static'})}; {said}"
    if answer.get("analysis") == "progressive":  # the static answer's line, and its plies followed to failure (ADR-0205)
        found = answer.get("progressive") or {}
        first, ultimate = found.get("first_failure_factor"), found.get("ultimate_factor")
        pull = (found.get("moved") or [None])[0] if found.get("raised") == "moves" else None
        if pull is not None and first is not None and pull.get("largest_force_n") is not None:  # pulled by its supports (amendment 3)
            carries = "largest force until the solve stopped, short of the break, is" if found.get("stopped") in NOT_ENDED else "part carries at most"
            said = (f"pulled by {pull['support']}, the first ply fails at a move of {pull['first_failure']['move_mm']:.4g} mm and the "
                    f"{carries} {pull['largest_force_n']:.5g} N, at {pull['at_move_mm']:.4g} mm")
        else:
            said = ("no ply failed" if first is None else f"the first ply fails at {first:.4g} times the loads"
                    + ("" if ultimate is None else f" and the part carries at most {ultimate:.4g} times them"))
        if found.get("break_starts_at_one_place") and first is not None:
            said += f"; {one_place_reads_high(found['may_read_high_measured_percent'], found.get('not_along_fibres_because'))}"
        return f"{_headline({**answer, 'analysis': 'static'})}; {said}"
    if answer.get("core_shear"):  # the plies' line, and the cores' shear (ADR-0169 amendment 14)
        rows = answer["core_shear"]
        rated_cores = [row for row in rows if row.get("strength_ratio") is not None]
        row = (min(rated_cores, key=lambda r: r["strength_ratio"]) if rated_cores
               else max(rows, key=lambda r: r["largest_shear_MPa"]))
        said = (f"the core's lowest shear strength ratio is {row['strength_ratio']:.4g} on wall {row['wall']}" if rated_cores
                else f"the core's largest shear is {row['largest_shear_MPa']:.4g} MPa on wall {row['wall']}, with no strength to rate it")
        return f"{_headline({**answer, 'core_shear': None})}; {said}"
    rated = [wall for wall in answer["walls"] if wall.get("lowest_strength_ratio") is not None]
    displaced = f"the largest displacement is {answer['displacement']['largest_mm']:.4g} mm on wall {answer['displacement']['wall']}"
    moving = next((check for check in answer.get("checks") or [] if check.get("name") == DISPLACEMENT_CHECK and not check.get("passed")), None)
    if moving is not None:
        displaced += ("; the displacement is not known to better than how the part's corners are modelled"
                      if moving.get("corners") and not moving["corners"].get("passed")
                      else "; the displacement is not known from this mesh" if moving.get("left") is None
                      else f"; the displacement has not settled: about {100 * moving['left']:.2g} % may remain")
    if not rated:
        missing = answer.get("strength_ratios_missing")
        return f"Solved: {displaced}; {missing}" if missing else f"Solved: {displaced}; no ply is stressed"
    lowest = min(rated, key=lambda wall: wall["lowest_strength_ratio"])
    coarse = next((check for check in answer.get("checks") or [] if check.get("name") == MESH_CHECK and not check.get("passed")), None)
    walls = coarse.get("walls") or [] if coarse else []
    holes = next((check for check in answer.get("checks") or [] if check.get("name") == HOLE_CHECK and not check.get("passed")), None)
    unsettled = [wall for wall in (holes.get("walls") or [] if holes else []) if wall not in walls]  # a wall named once
    return (f"Solved: the lowest strength ratio is {lowest['lowest_strength_ratio']:.4g} ({lowest['criterion']}) on wall {lowest['id']}, "
            f"ply {lowest['ply']}; {displaced}"
            + (f"; the mesh is too coarse beside a small feature, so the strength ratio of wall{'s' if len(walls) > 1 else ''} "
               f"{', '.join(walls)} can read high" if coarse else "")
            + (f"; the stress at the holes of wall{'s' if len(unsettled) > 1 else ''} {', '.join(unsettled)} is not known from this mesh"
               if unsettled else ""))


def solve_again(step: Path, part_map: dict, setup: dict, solved: Solved, most: int) -> Callable[[float], Solved]:
    """The answer's own loads, every load case of a setup that has them, solved again as a static setup with elements of a size, mm, its
    holes' rings kept and its narrow walls' rows laid as the study of the displacement lays them: what `part_beside.put_beside` asks
    where that study solved no such mesh."""
    cases = load_case_setups(setup) if has_load_cases(setup) else None
    static = {key: value for key, value in (setup if cases is None else all_loads(setup)).items()
              if key not in ("analysis", "modes", "law", "fracture_energies")}
    model = solved.model

    def again(size: float) -> Solved:
        return solve(step, part_map, static, size, most_elements=most, round_a_hole=model.round_a_hole, load_cases=cases,
                     across=rows_at(size, model.element_size_mm, model.across), size_rule="a mesh of its own, for the part's buckling")

    return again


def in_turn(*args, until: float | None = None, **kwargs) -> Solved:
    """One of the solves of a job that solves the part several times over: every one on elements in rings (`part_solve.IN_TURN`), so that
    each has its time and they are compared on one kind of mesh."""
    return settle(*args, solve_at=partial(solve, in_rings=IN_TURN, until=until), **kwargs)


def _write(path: Path, payload: dict) -> None:
    """A JSON file written whole: to a neighbour first, then moved into place, so a reader never sees half of it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_name(path.name + ".draft")
    draft.write_text(json.dumps(payload, indent=1), encoding="utf-8")
    draft.replace(path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m anisotropy_fea.part_job",
                                     description="Solve a part's surfaces from its STEP file, part map and setup, as a job (ADR-0170, ADR-0182).")
    parser.add_argument("request", type=Path, help="request.json: {step, part_map, setup, element_size_mm?}, the STEP file beside it")
    parser.add_argument("--out", type=Path, required=True, help="folder for part-result.json")
    parser.add_argument("--result", type=Path, required=True, help="the outcome, written at the end")
    parser.add_argument("--progress", type=Path, required=True, help="the stage, rewritten after every step")
    parser.add_argument("--most", type=int, default=MOST_ELEMENTS, help=f"refuse a part of more elements than this, fewer past 8 plies (default {MOST_ELEMENTS:,})")
    args = parser.parse_args(argv)
    began = time.monotonic()
    until = time.perf_counter() + FOLLOWED_S
    reset()  # the pieces timed are this job's alone
    done: list[str] = []
    timings: dict[str, float] = {}
    clock: dict = {"stage": None, "at": began}
    early: dict[str, str] = {}  # the answer before the second solver's check, once written: what the progress lists from then on

    def progress(stage: str | None) -> None:
        now = time.monotonic()
        if clock["stage"] is not None:
            done.append(clock["stage"])
            timings[f"{clock['stage']}_s"] = round(now - clock["at"], 1)
        clock.update(stage=stage, at=now)
        _write(args.progress, {"stage": stage, "done": list(done), "stages": list(STAGES), "outputs": dict(early), "coupon": None, "attempt": None,
                               "timings": {**timings, **pieces()}})  # the stages' seconds, then what they were spent on (`stopwatch`)

    def end(status: str, message: str, outputs: dict | None = None, summary: dict | None = None, record: dict | None = None,
            repeatable: bool = False) -> int:
        progress(None)
        if record is not None:
            record["timings"] = {**timings, **pieces()}  # every stage has ended by now
        _write(args.result, {"status": status, "message": message, "result": message if status == "done" else None, "coupon": None,
                             "attempt": None, "outputs": outputs or {}, "documents": None, "seconds": round(time.monotonic() - began, 1),
                             "summary": summary, "repeatable": repeatable, **({RECORD_KEY: record} if record is not None else {})})
        print(f"{status}: {message}", flush=True)
        return 0 if status == "done" else 2

    progress(None)
    try:
        step, part_map, setup, size = read_request(args.request)
        found = cases = load_cases = size_study = None
        sample_fields: dict = {}
        swept, asked = sweep_asked(args.request), setup  # `asked`: the setup whose loads the answer is to, every load case of them
        if has_load_cases(setup):  # each case its own setup (ADR-0169 amendment 13); the governing one's setup from here on
            if study_asked(args.request):
                raise PartSolveRefused("A request asks for a mesh study of a setup with load cases: study one case's setup")
            solved, setup, load_cases = solve_load_cases(step, part_map, setup, size, most_elements=args.most, on_stage=progress, solve_at=partial(solve, until=until))
        elif isinstance(swept, dict) and swept.get("what") == "size":  # the part drawn and solved at each size listed (ADR-0224): the
            # sample answered is the lightest that passes, and the second solver, the standing and the files are that sample's
            solved, own, size_study, sample_fields = solve_study(step, part_map, setup, swept, size, most_elements=args.most,
                                                                on_stage=progress, out=args.out, solve_at=partial(in_turn, until=until))
            step, part_map, setup = own["step"], own["part_map"], own["setup"]
            asked = setup
        elif swept is not None:
            solved, cases = solve_cases(step, part_map, setup, swept, size, most_elements=args.most, on_stage=progress,
                                        solve_at=partial(in_turn, until=until))
            asked = case_setup(setup, cases, cases["values"][0])  # the answer is the first case's
        elif study_asked(args.request):
            solved, found = study(step, part_map, setup, size, most_elements=args.most, on_stage=progress,
                                  solve_at=partial(solve, in_rings=IN_TURN, until=until))
        else:
            solved = settle(step, part_map, setup, size, most_elements=args.most, on_stage=progress, solve_at=partial(solve, until=until))
    except OutOfTime:  # no load of another mesh in its place (ADR-0205 amendment 14)
        return end("stopped", OUT_OF_TIME)
    except PartSolveRefused as error:  # the solve's own sentence: what the request, the setup or the part does not allow
        return end("refused", str(error))
    except CalculixError as error:  # `solver_refusal` keeps only a solver that is not there as this error
        print(f"CalculiX could not be run: {error}", flush=True)
        return end("stopped", "The part could not be solved here: CalculiX is not installed where this job ran")
    except ShapeError as error:  # Gmsh not installed (a refusal is a PartSolveRefused, caught above)
        print(f"Gmsh could not be run: {error}", flush=True)
        return end("stopped", "The part could not be meshed here: Gmsh is not installed where this job ran")
    except Exception as error:  # a fault of ours or the machine's: the cause goes to the console, the outcome names no folder
        traceback.print_exc()
        return end("stopped", f"The part could not be solved: the solve stopped on a fault of its own ({type(error).__name__})")
    answer = solved.answer
    if found is not None:
        answer["mesh_study"] = found
    if cases is not None:  # the first case's answer, whole, and every case's numbers beside it (ADR-0171 amendment 7)
        answer["cases"] = cases
    if size_study is not None:  # the sample answered, whole, with every sample of the study beside it (ADR-0224)
        answer["size_study"] = size_study
    if load_cases is not None:  # the governing case's answer, whole, and every case beside it (ADR-0169 amendment 13)
        answer["governing_case"] = load_cases["governing"]
        answer["load_cases"] = load_cases["cases"]
    try:  # a strip in bending: the EI its deflection implies (ADR-0198 amendment 6); a solve this cannot be worked for is still a solve
        implied = implied_stiffness(answer, part_map, setup)
    except Exception:
        traceback.print_exc()
        implied = None
    if implied is not None:
        answer["implied_stiffness"] = implied
    if answer.get("analysis", "static") in JUDGED and answer["solver"]["name"] == SOLVER:  # whether it buckles before its plies fail
        try:
            with timed("buckling_beside_s"):
                put_beside(solved, solve_again(step, part_map, asked, solved, args.most))
        except Exception:  # a fault of the check's own: the answer stands, and says its buckling was not checked
            traceback.print_exc()
            not_found(answer, OWN_FAULT)
    report = args.out / REPORT
    _write(report, answer)
    if answer.get("analysis") == "frequencies" or answer["solver"]["name"] == SOLVER:  # a second solver checks this answer next, for
        # most of the job's time on a large mesh: the answer as it stands is told now, a file of its own that is never written again
        _write(args.out / EARLY, answer)
        early[EARLY_KEY] = str((args.out / EARLY).resolve())
    if answer.get("analysis") == "frequencies":  # CalculiX's frequency step on the same mesh (ADR-0202 amendment 2)
        progress("twin")
        try:
            answer["checks"].append(modes_twin_check(solved))
        except Exception:
            traceback.print_exc()
            answer["checks"].append(twin_not_run(OWN_FAULT))
    elif answer["solver"]["name"] == SOLVER:  # our shell answered: CalculiX checks it on the same mesh (ADR-0182 amendment 4)
        progress("twin")
        static = {key: value for key, value in setup.items() if key not in ("analysis", "modes")}  # a buckling solve's static answer
        try:
            answer["checks"].append(second_solver_check(solved, step, part_map, static, args.most))
        except Exception:  # a fault of the twin's own: the answer stands, and the check says it was not run
            traceback.print_exc()
            answer["checks"].append(twin_not_run(OWN_FAULT))
        if answer.get("analysis") == "buckling":  # and CalculiX's buckle step checks the factors (ADR-0202 amendment 2)
            try:
                answer["checks"].append(modes_twin_check(solved))
            except Exception:
                traceback.print_exc()
                answer["checks"].append({**twin_not_run(OWN_FAULT), "name": BUCKLING_TWIN})
    with timed("standing_s"):
        standing = standing_of(answer, part_map, setup)  # the answer's own checks read into one standing (ADR-0186 amendment 1)
    if standing is not None:
        answer["standing"] = standing
    _write(report, answer)
    outputs = {OUTPUT_KEY: str(report.resolve())}
    # whether the next solve of the same request would end the same, so that this one may stand for it (ADR-0234): every file written and
    # every check run, or not run for the part's own reason
    repeatable = standing is not None and not any(check.get("run") is False and check.get("why") in THIS_RUNS_OWN for check in answer["checks"])
    try:  # the model as an Abaqus and an Ansys file (ADR-0180): a solve whose files cannot be written is still a solve
        with timed("model_files_s"):
            outputs.update({key: str(path.resolve()) for key, path in write_files(solved, args.out).items()})
    except Exception:
        traceback.print_exc()
        repeatable = False
    try:  # each element's and node's values for the page's 3D view (ADR-0223): a solve whose field cannot be written is still a solve
        shown = size_study["samples"][size_study["shown"]] if size_study is not None else None
        with timed("result_field_s"):
            outputs[FIELD_KEY] = str(write_field(solved, args.out, shows=None if shown is None else {
                "swept": "size", "size": size_study["size"], "value": shown["value"], "unit": size_study["unit"]}).resolve())
    except Exception:
        traceback.print_exc()
        repeatable = False
    outputs.update({key: str(path.resolve()) for key, path in sample_fields.items()})  # each sample's, for the study's slider
    summary = {"elements": answer["mesh"]["elements"], "nodes": answer["mesh"]["nodes"], "walls": len(answer["walls"]),
               "element_size_mm": answer["mesh"]["element_size_mm"], "seconds": answer["seconds"], "round_a_hole": solved.model.round_a_hole,
               **({"meshes": len(found["meshes"]), "settled": found["settled"]} if found is not None else {}),
               **({"cases": len(cases["cases"])} if cases is not None else {}),
               **({"samples": len(size_study["samples"]), "best": size_study["best"]} if size_study is not None else {}),
               **({"load_cases": len(load_cases["cases"]), "governing_case": load_cases["governing"]} if load_cases is not None else {})}
    try:  # the job in derived numbers, for what a later job can learn from it (amendment 4): a solve with no record is still a solve
        record = record_of(part_map, setup, answer, {}, asked_size_mm=size if isinstance(size, (int, float)) else None)
    except Exception:
        traceback.print_exc()
        record = None
    return end("done", headline(answer), outputs, summary, record, repeatable)


if __name__ == "__main__":
    raise SystemExit(main())
