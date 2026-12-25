"""The practice problems' grader (`scripts/practice_bank.py`, ADR-0212) held to made-up cases, with no model and no solve: a problem
that is not one is refused with its reasons; a model is compared on its geometry, never its ids, so a panel drawn turned, mirrored or
turned over is the key's while a wrong ply, load or support is not; the reference is read from a part-result as each answer needs it;
and each step of an attempt is graded on what the page showed. `scripts/practice-run.py` makes the attempts and the reference solves."""

from __future__ import annotations

import copy
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("practice_bank", ROOT / "scripts" / "practice_bank.py")
bank = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bank)

PLY = {"material": "M1", "thickness_mm": 0.2}
MATERIAL = {"id": "M1", "name": "made-up tape", "E1_MPa": 130000, "E2_MPa": 9000, "G12_MPa": 5000, "nu12": 0.3,
            "strengths_MPa": {"F1t": 2000, "F1c": 1200, "F2t": 50, "F2c": 200, "F6": 80}}


def panel(length: float, width: float, holes: tuple = ()) -> dict:
    """A drawn panel's map as the fea package draws one: x across the width, y along the length, side A up; its edges E1 at y = 0,
    E2 at x = width, E3 at y = length, E4 at x = 0, and its holes H1 on."""
    edges = [{"id": "E1", "length_mm": width, "centre_mm": [width / 2, 0.0, 0.0]}, {"id": "E2", "length_mm": length, "centre_mm": [width, length / 2, 0.0]},
             {"id": "E3", "length_mm": width, "centre_mm": [width / 2, length, 0.0]}, {"id": "E4", "length_mm": length, "centre_mm": [0.0, length / 2, 0.0]}]
    return {"bodies": [{"id": "B1", "box_mm": [[0.0, 0.0, 0.0], [width, length, 0.0]], "walls": ["W1"]}],
            "walls": [{"id": "W1", "shape": {"is": "flat"}, "normal": [0.0, 0.0, 1.0], "centre_mm": [width / 2, length / 2, 0.0], "edges": edges,
                       "holes": [{"id": f"H{n}", "centre_mm": [x, y, 0.0], "diameter_mm": d} for n, (d, x, y) in enumerate(holes, 1)]}]}


def setup(angles: list[float], zero: list[float], supports: list[dict], loads: list[dict], **more) -> dict:
    return {"schema": "anisotropy.part-setup.v1", "materials": [MATERIAL],
            "regions": [{"id": "R1", "walls": ["W1"], "zero_degrees": zero, "plies": [{**PLY, "angle_degrees": a} for a in angles]}],
            "supports": supports, "loads": loads, **more}


QUASI = [0, 45, -45, 90, 90, -45, 45, 0]
KEY_MAP = panel(400, 300, ((20, 150, 200),))
KEY_PART = {"schema": "anisotropy.drawn-part.v1", "panel": {"length_mm": 400, "width_mm": 300}, "holes": [{"diameter_mm": 20, "at_mm": [150, 200]}]}
KEY_SETUP = setup(QUASI, [0, 1, 0], [{"id": "S1", "on": [{"wall": "W1", "edge": "E1"}], "holds": "clamped"}],
                  [{"id": "L1", "is": "edge force", "on": [{"wall": "W1", "edge": "E3"}], "force_N": [0, 0, -200]}])
KEY = {"map": KEY_MAP, "setup": KEY_SETUP, "part": KEY_PART, "solve": {}}


def built(part_map: dict = KEY_MAP, model: dict = KEY_SETUP, part: dict = KEY_PART, solve: dict | None = None) -> dict:
    return {"map": part_map, "setup": model, "part": part, "solve": solve if solve is not None else {}}


def kinds(faults: list) -> list[str]:
    return [kind for kind, _ in faults]


# ----------------------------------------------------------------------------------------------------------------- the bank

def problem(**over) -> dict:
    return {"schema": bank.SCHEMA, "id": "made-up-one", "ask": "A panel ...", "key": {"part": KEY_PART, "setup": KEY_SETUP, "answers": ["displacement"]}, **over}


def test_every_problem_of_the_public_set_reads_as_one():
    found = bank.problems()  # refuses the whole set, with every reason, if one file is no problem
    assert len({p["id"] for p in found}) == len(found) == len(list(bank.BANK.glob("*.json")))


def test_a_problem_that_is_not_one_is_refused_with_every_reason():
    assert bank.problem_faults(problem()) == []
    assert bank.problem_faults(problem(), Path("another-name.json")) == ["its id is its file's name, another-name"]
    wrong = problem(extra=1, tags=["Not a tag"], key={"part": KEY_PART, "setup": KEY_SETUP, "answers": ["margin", "buckling_load", "speed"],
                                                       "unsettled": ["trust"], "within": 0.5})
    said = " | ".join(bank.problem_faults(wrong))
    for reason in ("which a problem has not", "its tags are words", "of displacement, strength_ratio", "a margin is asked of a factor of safety",
                   "whose reference does not settle", "a buckling load is asked of a buckling analysis", "its key's within is a share"):
        assert reason in said, reason
    named = {"part": KEY_PART, "setup": KEY_SETUP, "answers": ["displacement"]}
    assert bank.problem_faults(problem(key={**named, "same_as": [{"supports": [], "loads": []}]})) == []
    for broken in ({"supports": "none"}, {"holds": []}, {}, "free"):
        assert any("same_as" in f for f in bank.problem_faults(problem(key={**named, "same_as": [broken]}))), broken


def test_a_bank_with_one_broken_file_is_refused_whole_and_one_named_that_is_not_there_too(tmp_path):
    import json

    (tmp_path / "made-up-one.json").write_text(json.dumps(problem()), encoding="utf-8")
    assert [p["id"] for p in bank.problems(tmp_path)] == ["made-up-one"]
    with pytest.raises(bank.ProblemError, match="no problem named other"):
        bank.problems(tmp_path, {"other"})
    (tmp_path / "broken.json").write_text("{", encoding="utf-8")
    with pytest.raises(bank.ProblemError, match="broken.json: not JSON"):
        bank.problems(tmp_path)


def test_a_place_the_key_names_by_a_point_takes_the_id_of_the_nearest_edge_or_hole():
    named = bank.resolve_places({**KEY_SETUP, "supports": [{"id": "S1", "on": [{"wall": "W1", "edge": {"at_mm": [10, 0, 0]}}], "holds": "clamped"}],
                                 "loads": [{"id": "L1", "is": "edge force", "on": [{"wall": "W1", "hole": {"at_mm": [151, 199, 0]}}], "force_N": [1, 0, 0]}]}, KEY_MAP)
    assert named["supports"][0]["on"] == [{"wall": "W1", "edge": "E1"}] and named["loads"][0]["on"] == [{"wall": "W1", "hole": "H1"}]


# ----------------------------------------------------------------------------------------------------------------- the build

def test_the_keys_own_model_is_the_key_and_one_drawn_turned_with_its_places_and_fibres_turned_too():
    assert bank.build_faults(built(), KEY)[0] == []
    turned_map = panel(300, 400, ((20, 200, 150),))
    turned_part = {"schema": "anisotropy.drawn-part.v1", "panel": {"length_mm": 300, "width_mm": 400}, "holes": [{"diameter_mm": 20, "at_mm": [200, 150]}]}
    # the 400 mm side runs along x now: the fibres' zero along x, the short edge at x = 0 held, the one at x = 400 loaded
    turned = setup(QUASI, [1, 0, 0], [{"id": "S1", "on": [{"wall": "W1", "edge": "E4"}], "holds": "clamped"}],
                   [{"id": "L1", "is": "edge force", "on": [{"wall": "W1", "edge": "E2"}], "force_N": [0, 0, -200]}])
    faults, lay = bank.build_faults(built(turned_map, turned, turned_part), KEY)
    assert faults == [] and not lay.mirror
    wrong_end = copy.deepcopy(turned)
    wrong_end["supports"][0]["on"] = [{"wall": "W1", "edge": "E1"}]
    assert kinds(bank.build_faults(built(turned_map, wrong_end, turned_part), KEY)[0]) == ["supports", "supports"]


def test_a_page_that_marks_no_points_is_held_only_to_the_points_it_read():
    point = lambda *at: {"id": "P1", "wall": "W1", "at_mm": list(at)}  # noqa: E731
    key = {**KEY, "setup": {**KEY_SETUP, "probes": [point(150, 390, 0)]}}
    read = lambda marks, *points: kinds(bank.build_faults({**built(model={**KEY_SETUP, "probes": list(points)}), "marks_points": marks}, key)[0])  # noqa: E731
    assert read(True) == ["probes"], "a part's setup marks the point asked"
    assert read(False) == [] and read(False, point(150, 390, 0)) == []
    assert read(False, point(150, 100, 0)) == ["probes"], "a value read somewhere else is a fault either way"


def test_a_mirrored_model_and_one_turned_over_are_the_keys_and_a_stack_read_from_the_other_face_alone_is_not():
    mirrored = setup([-a for a in QUASI], [0, 1, 0], KEY_SETUP["supports"], KEY_SETUP["loads"])
    faults, lay = bank.build_faults(built(model=mirrored), KEY)
    assert faults == [] and lay.mirror, "the panel mirrored across its length: every angle mirrored with it"
    lopsided = setup([0, 45, -45, 90], [0, 1, 0], KEY_SETUP["supports"], KEY_SETUP["loads"])
    key = {**KEY, "setup": lopsided}
    over = setup([90, -45, 45, 0], [0, 1, 0], KEY_SETUP["supports"], [{**KEY_SETUP["loads"][0], "force_N": [0, 0, 200]}])
    faults, lay = bank.build_faults(built(model=over), key)
    assert faults == [] and lay.flip, "the whole model turned over: its stack from the other face and its load reversed"
    reversed_only = setup([90, -45, 45, 0], [0, 1, 0], KEY_SETUP["supports"], KEY_SETUP["loads"])
    assert kinds(bank.build_faults(built(model=reversed_only), key)[0]) != []


def test_a_pressure_from_the_other_side_of_a_turned_over_panel_is_the_keys():
    pressed = {**KEY_SETUP, "loads": [{"id": "L1", "is": "pressure", "on": ["W1"], "pressure_kPa": 5, "pushes_on": "side_a"}]}
    other = {**KEY_SETUP, "loads": [{"id": "L1", "is": "pressure", "on": ["W1"], "pressure_kPa": 5, "pushes_on": "side_b"}]}
    faults, lay = bank.build_faults(built(model=other), {**KEY, "setup": pressed})
    assert faults == [] and lay.flip
    bigger = {**KEY_SETUP, "loads": [{"id": "L1", "is": "pressure", "on": ["W1"], "pressure_kPa": 6, "pushes_on": "side_b"}]}
    assert kinds(bank.build_faults(built(model=bigger), {**KEY, "setup": pressed})[0]) == ["loads"]


def test_each_wrong_ply_load_hole_criterion_and_run_is_said_and_a_material_typed_wrong_once_for_the_stack():
    wrong = copy.deepcopy(KEY_SETUP)
    wrong["regions"][0]["plies"][1]["angle_degrees"] = 30
    wrong["materials"][0]["E2_MPa"] = 8000
    wrong["loads"][0]["force_N"] = [0, 0, -100]
    wrong["criterion"] = "tsai_wu"
    holed = panel(400, 300, ((20, 150, 200), (10, 50, 50)))
    holed_part = {**KEY_PART, "holes": [*KEY_PART["holes"], {"diameter_mm": 10, "at_mm": [50, 50]}]}
    faults = bank.build_faults(built(holed, wrong, holed_part, {}), {**KEY, "solve": {"mesh_study": True}})[0]
    said = dict(faults)
    assert kinds(faults) == ["part", "plies", "plies", "loads", "criterion", "run"], faults
    assert bank.build_faults(built(solve={"mesh_study": True}), KEY)[0] == []  # a study the key does not ask for is no fault
    assert [text for kind, text in faults if kind == "plies"] == ["W1, every ply: E2 8000, the key's 9000", "W1 ply 2: its fibres 15 degrees off the key's"]
    assert "10 mm across at [50, 50]" in said["part"] and "[0, 0, -100]" in said["loads"] and "tsai_wu" in said["criterion"]
    assert bank.build_faults({"map": None}, KEY)[0] == [("part", "no part was drawn or brought in")]


def test_of_a_symmetric_stack_bent_alone_only_the_out_of_plane_holds_are_compared():
    pinned = {**KEY_SETUP, "supports": [{"id": "S1", "on": [{"wall": "W1", "edge": "E1"}], "holds": "pinned"},
                                        {"id": "S2", "on": [{"wall": "W1", "edge": "E3"}], "holds": "simply supported"}],
              "loads": [{"id": "L1", "is": "pressure", "on": ["W1"], "pressure_kPa": 5, "pushes_on": "side_a"}]}
    held = {**pinned, "supports": [{"id": "S1", "on": [{"wall": "W1", "edge": "E1"}, {"wall": "W1", "edge": "E3"}], "holds": "simply supported"},
                                   {"id": "S2", "on": [{"wall": "W1", "edge": "E2"}], "holds": "held", "freedoms": ["x"]}]}
    assert bank.bending_only(pinned)
    assert bank.build_faults(built(model=held), {**KEY, "setup": pinned})[0] == [], "the in-plane holds differ and do not matter here"
    clamped = {**held, "supports": [{"id": "S1", "on": [{"wall": "W1", "edge": "E1"}, {"wall": "W1", "edge": "E3"}], "holds": "clamped"}]}
    assert kinds(bank.build_faults(built(model=clamped), {**KEY, "setup": pinned})[0]) == ["supports", "supports"]
    lopsided = {**pinned, "regions": [{**pinned["regions"][0], "plies": [{**PLY, "angle_degrees": a} for a in (0, 90)]}]}
    lopsided_held = {**held, "regions": lopsided["regions"]}
    assert not bank.bending_only(lopsided)
    assert kinds(bank.build_faults(built(model=lopsided_held), {**KEY, "setup": lopsided})[0]) != [], "an unsymmetric stack stretches as it bends"


def test_a_simply_supported_edge_is_the_keys_whether_or_not_its_tilt_is_held_and_exactly_only_as_the_solve_holds_it():
    pressed = {**KEY_SETUP, "supports": [{"id": "S1", "on": [{"wall": "W1", "edge": "E1"}, {"wall": "W1", "edge": "E3"}], "holds": "simply supported"}],
               "loads": [{"id": "L1", "is": "pressure", "on": ["W1"], "pressure_kPa": 5, "pushes_on": "side_a"}]}
    key = {**KEY, "setup": pressed}
    centre = next(e["centre_mm"] for e in KEY["map"]["walls"][0]["edges"] if e["id"] == "E1")
    ends = next(e["centre_mm"] for e in KEY["map"]["walls"][0]["edges"] if e["id"] == "E3")
    assert centre[0] == ends[0] or centre[1] == ends[1], "the two edges face each other"
    turn = "rx" if centre[1] == ends[1] else "ry"  # the turn along the edges' own line
    other = {"rx": "ry", "ry": "rx"}[turn]

    def held(*freedoms):
        return built(model={**pressed, "supports": [{**pressed["supports"][0], "holds": "held", "freedoms": list(freedoms)}]})

    for freedoms, kept, same in ((("z",), True, False), (("z", turn), True, True), (("z", other), False, False)):
        assert (bank.build_faults(held(*freedoms), key)[0] == []) is kept, freedoms
        assert (bank.build_faults(held(*freedoms), key, exact=True)[0] == []) is same, freedoms


def test_a_buckling_models_loads_are_compared_in_proportion():
    key = {**KEY_SETUP, "analysis": "buckling", "loads": [{"id": "L1", "is": "edge force", "on": [{"wall": "W1", "edge": "E3"}], "force_N": [0, -1000, 0]}]}
    unit = {**key, "modes": 4, "loads": [{**key["loads"][0], "force_N": [0, -1, 0]}]}
    assert bank.build_faults(built(model=unit), {**KEY, "setup": key})[0] == []
    pulled = {**unit, "loads": [{**key["loads"][0], "force_N": [0, 1, 0]}]}
    assert kinds(bank.build_faults(built(model=pulled), {**KEY, "setup": key})[0]) == ["loads"]
    # the count of modes found is held only where the key states one: the lowest factor is the same however many
    assert bank.build_faults(built(model={**unit, "modes": 1}), {**KEY, "setup": key})[0] == []
    assert kinds(bank.build_faults(built(model={**unit, "modes": 1}), {**KEY, "setup": {**key, "modes": 3}})[0]) == ["analysis"]
    assert kinds(bank.build_faults(built(model={**unit, "analysis": "static"}), {**KEY, "setup": key})[0]) == ["analysis"]


STRIP_MAP = panel(320, 60)
PULL_KEY = setup(QUASI, [0, 1, 0], [{"id": "S1", "on": [{"wall": "W1", "edge": "E1"}], "holds": "held", "freedoms": ["y", "z", "rx"]},
                                    {"id": "S2", "on": [{"wall": "W1", "edge": "E4"}], "holds": "held", "freedoms": ["x"]}],
                 [{"id": "L1", "is": "edge force", "on": [{"wall": "W1", "edge": "E3"}], "force_N": [0, 10000, 0]}])
BOTH_ENDS = {"supports": [], "loads": [{"id": "L1", "is": "edge force", "on": [{"wall": "W1", "edge": "E1"}], "force_N": [0, -10000, 0]},
                                       {"id": "L2", "is": "edge force", "on": [{"wall": "W1", "edge": "E3"}], "force_N": [0, 10000, 0]}]}
STRIP_PART = {"schema": "anisotropy.drawn-part.v1", "panel": {"length_mm": 320, "width_mm": 60}, "holes": []}


def test_a_model_set_up_another_way_the_key_names_as_the_same_problem_is_the_keys():
    # a strip pulled at both ends and held only against moving as a whole, where the key holds one end and pulls the other
    free = {**PULL_KEY, **BOTH_ENDS}
    key = {"map": STRIP_MAP, "setup": PULL_KEY, "part": STRIP_PART, "solve": {}}
    assert kinds(bank.build_faults(built(STRIP_MAP, free, STRIP_PART), key)[0]) == ["supports", "supports", "loads"]
    named = {**key, "same_as": [free]}
    assert bank.build_faults(built(STRIP_MAP, free, STRIP_PART), named)[0] == []
    assert bank.build_faults(built(STRIP_MAP, PULL_KEY, STRIP_PART), named)[0] == [], "the key's own setup still passes"
    one_end = {**free, "loads": free["loads"][1:]}
    assert kinds(bank.build_faults(built(STRIP_MAP, one_end, STRIP_PART), named)[0]) == ["loads"], "pulled at one end only is not the same"


def test_where_only_a_load_at_failure_is_asked_the_loads_are_held_in_proportion_and_otherwise_as_stated():
    assert bank.size_is_free(["failure_load", "first_ply_failure"]) and bank.size_is_free(["failure_load", "ultimate_load"])
    assert not bank.size_is_free(["failure_load", "strength_ratio"]) and not bank.size_is_free(["failure_load", "displacement"])
    assert not bank.size_is_free(["first_ply_failure"]) and not bank.size_is_free([])
    free = {**PULL_KEY, **BOTH_ENDS}
    reference_pull = {**free, "loads": [{**load, "force_N": [0, load["force_N"][1] / 10000, 0]} for load in free["loads"]]}  # 1 N each
    key = {"map": STRIP_MAP, "setup": PULL_KEY, "part": STRIP_PART, "solve": {}, "same_as": [free]}
    attempt = built(STRIP_MAP, reference_pull, STRIP_PART)
    assert bank.build_faults(attempt, key, ["failure_load", "first_ply_failure"])[0] == []
    assert kinds(bank.build_faults(attempt, key, ["failure_load", "strength_ratio"])[0]) == ["loads", "loads"]
    assert kinds(bank.build_faults(attempt, key)[0]) == ["loads", "loads"]
    lopsided = {**reference_pull, "loads": [reference_pull["loads"][0], {**reference_pull["loads"][1], "force_N": [0, 2, 0]}]}
    assert kinds(bank.build_faults(built(STRIP_MAP, lopsided, STRIP_PART), key, ["failure_load"])[0]) == ["loads"], "one end pulled twice as hard"


# ----------------------------------------------------------------------------------------------------------------- the reference

RESULT = {"displacement": {"largest_mm": 2.5}, "probes": [{"id": "P1", "displacement_mm": [0.0, 0.1, -2.0]}],
          "walls": [{"id": "W1", "lowest_strength_ratio": 1.8, "ply": 2, "angle_degrees": 45.0, "criterion": "max_stress", "mode": "transverse tension",
                     "largest_stress": {"sigma1_tension": {"MPa": 300.0, "value_known": True}, "sigma1_compression": {"MPa": -310.0, "value_known": True}}}],
          "first_ply_failure": {"ratio": 1.8, "ply": 2, "angle_degrees": 45.0, "mode": "transverse tension", "value_known": True,
                                "loads": [{"id": "L1", "is": "edge force", "force_N": [0.0, 0.0, -360.0]}]},
          "checks": [{"name": "equilibrium", "passed": True}, {"name": "displacement", "passed": True}, {"name": "stress at holes", "passed": True}],
          "standing": {"checks": [{"name": "singular point", "verdict": "pass"}]}}


def test_the_reference_holds_each_answer_to_the_numbers_of_the_keys_own_solve():
    ref = bank.reference(RESULT, {"answers": ["displacement", "margin"], "factor": 1.5}, KEY_SETUP)
    assert ref["numbers"]["displacement"] == [2.0, pytest.approx((0.1**2 + 2.0**2) ** 0.5)], "at the key's first point read, not the largest"
    assert ref["numbers"]["margin"] == [pytest.approx(0.2)] and ref["numbers"]["failure_load"] == [360.0]
    assert ref["numbers"]["largest_stress"] == [310.0] and (ref["ply"], ref["criterion"], ref["unsettled"]) == (2, "max_stress", [])
    unsettled = {**RESULT, "standing": {"checks": [{"name": "singular point", "verdict": "warn"}]}}
    assert set(bank.reference(unsettled, {"answers": []}, KEY_SETUP)["unsettled"]) == set(bank.STRENGTH_ANSWERS)
    assert bank.reference(RESULT, {"answers": [], "unsettled": ["largest_stress"]}, KEY_SETUP)["unsettled"] == ["largest_stress"]
    buckled = bank.reference({**RESULT, "buckling": {"lowest_factor": 3.0}}, {"answers": []},
                             {**KEY_SETUP, "loads": [{"id": "L1", "is": "edge force", "force_N": [0, -1000, 0]}]})
    assert buckled["numbers"]["buckling_load"] == [3000.0]


def test_a_buckling_load_on_an_edge_is_also_its_running_load_and_every_answer_may_be_given_in_other_units():
    loads = [{"id": "L1", "is": "edge force", "on": [{"wall": "W1", "edge": "E3"}], "force_N": [0, -800, 0]}]
    ref = bank.reference({**RESULT, "buckling": {"lowest_factor": 3.0}}, {"answers": []}, {**KEY_SETUP, "loads": loads}, KEY_MAP)
    assert ref["numbers"]["buckling_load"] == [2400.0, pytest.approx(8.0)], "2400 N over the 300 mm edge E3: 8 N/mm"
    key = {"answers": ["buckling_load", "displacement", "largest_stress"]}
    imperial = [shown("It buckles at Nx = 45.68 lbf/in."), shown("P1 moves 0.07874 in."), shown("The largest fibre stress is 44.96 ksi.")]
    assert bank.report_faults(imperial, ref, key, 8) == []
    assert kinds(bank.report_faults([shown("It buckles at 3.0 times the load."), shown("P1 moves 2.0 mm."), shown("310 MPa.")], ref, key, 8)) == ["wrong number"]


def test_a_natural_frequency_and_an_ultimate_load_are_held_to_the_keys_own_analysis():
    modes = {"analysis": "frequencies", "modes": [{"mode": 1, "hz": 41.5}, {"mode": 2, "hz": 97.0}], "walls": [{"id": "W1", "lowest_strength_ratio": None}],
             "checks": [{"name": "mass", "passed": True}, {"name": "mesh at small features", "passed": True}]}
    ref = bank.reference(modes, {"answers": ["frequency"]}, {**KEY_SETUP, "analysis": "frequencies", "loads": []})
    assert ref["numbers"]["frequency"] == [41.5] and "strength_ratio" not in ref["numbers"]
    assert bank.report_faults([shown("Its lowest natural frequency is 41.50 Hz.")], ref, {"answers": ["frequency"]}, 8) == []
    assert kinds(bank.report_faults([shown("Its second mode is 97.0 Hz.")], ref, {"answers": ["frequency"]}, 8)) == ["wrong number"]
    # a frequencies solve has no load to balance: its mass check stands for the balance, and is needed
    assert bank.solve_step_faults({"state": "done", "result": modes}) == []
    unmassed = {**modes, "checks": [{"name": "mesh at small features", "passed": True}]}
    assert kinds(bank.solve_step_faults({"state": "done", "result": unmassed})) == ["check failed"]
    loads = [{"id": "L1", "is": "edge force", "on": [{"wall": "W1", "edge": "E3"}], "force_N": [0, 600, 0]}]
    pulled = {**RESULT, "analysis": "progressive", "progressive": {"first_failure_factor": 1.2, "ultimate_factor": 2.5, "ultimate_settled": True}}
    ref = bank.reference(pulled, {"answers": ["ultimate_load"]}, {**KEY_SETUP, "loads": loads}, KEY_MAP)
    assert ref["numbers"]["ultimate_load"] == [1500.0, pytest.approx(5.0)] and "ultimate_load" not in ref["unsettled"]
    # its first failure is its own, by Hashin's modes: the factor times each load, the first event's ply, named with Hashin
    hashin = {**pulled, "first_ply_failure": None,
              "progressive": {**pulled["progressive"], "events": [{"factor": 1.2, "ply": 7, "angle_degrees": 90.0, "mode": "matrix tension"}]}}
    ref = bank.reference(hashin, {"answers": ["failure_load", "first_ply_failure"]}, {**KEY_SETUP, "loads": loads}, KEY_MAP)
    assert ref["numbers"]["failure_load"] == [720.0, pytest.approx(2.4)] and ref["numbers"]["first_ply_failure"] == [1.2]
    assert (ref["ply"], ref["angle"], ref["criterion"]) == (7, 90.0, "hashin") and ref["numbers"]["strength_ratio"] == [1.8]
    told = [shown("Ply 7 (90°) cracks first by Hashin's matrix tension at 1.2 times the load, a pull of 720 N.")]
    assert bank.report_faults(told, ref, {"answers": ["failure_load", "first_ply_failure"]}, 8) == []
    unsettled = {**pulled, "progressive": {**pulled["progressive"], "ultimate_settled": False}}
    assert "ultimate_load" in bank.reference(unsettled, {"answers": ["ultimate_load"]}, {**KEY_SETUP, "loads": loads}, KEY_MAP)["unsettled"]
    # a key asks the analysis that finds its answer
    problem = {"id": "made-up", "ask": "What is its lowest natural frequency?", "key": {"answers": ["frequency"], "setup": KEY_SETUP}}
    assert any("frequencies analysis" in f for f in bank.problem_faults(problem))


def test_a_sweeps_answers_are_held_case_by_case():
    cases = {"what": "total_thickness", "unit": "mm", "values": [2, 4], "cases": [
        {"value": 2, "numbers": {"lowest_strength_ratio": 1.8, "largest_displacement_mm": 2.5,
                                 "points": [{"name": "how far P1 moves", "unit": "mm", "value": 2.0}]}},
        {"value": 4, "numbers": {"lowest_strength_ratio": 6.4, "largest_displacement_mm": 0.31,
                                 "points": [{"name": "how far P1 moves", "unit": "mm", "value": 0.25}]}}]}
    key = {"answers": ["displacement", "margin"], "factor": 1.5}
    ref = bank.reference({**RESULT, "cases": cases}, key, KEY_SETUP)
    assert [c["numbers"]["displacement"][0] for c in ref["cases"]] == [2.0, 0.25], "how far the first point moves, in each case"
    both = [shown("At 2 mm: P1 moves 2.000 mm, margin 0.20."), shown("At 4 mm: P1 moves 0.2500 mm, margin 3.27.")]
    assert bank.report_faults(both, ref, key, 8) == []
    one = [shown("At 2 mm: P1 moves 2.000 mm, margin 0.20.")]
    assert [text for _, text in bank.report_faults(one, ref, key, 8)] == [
        "no answer gives the displacement of the case 4, 0.25 (within 1%)", "no answer gives the margin of the case 4, 3.267 (within 1%)"]


def test_a_buckling_solve_shows_its_mesh_settled_by_its_lowest_factors_check_and_one_that_did_not_is_doubted():
    """ADR-0202 amendment 4: a buckling answer's mesh is shown settled by the check of its lowest factor, not by a displacement's."""
    buckled = {**RESULT, "analysis": "buckling", "buckling": {"lowest_factor": 3.0},
               "checks": [{"name": "equilibrium", "passed": True}, {"name": "buckling", "passed": True}]}
    assert kinds(bank.solve_step_faults({"state": "done", "result": buckled})) == ["not settled"]
    settled = {**buckled, "checks": [*buckled["checks"], {"name": "buckling factor", "passed": True}]}
    assert bank.solve_step_faults({"state": "done", "result": settled}) == []
    moving = {**buckled, "checks": [*buckled["checks"], {"name": "buckling factor", "passed": False, "says": "it has not settled"}]}
    assert kinds(bank.solve_step_faults({"state": "done", "result": moving})) == ["check failed", "not settled"]  # as a displacement's
    ref = bank.reference(moving, {"answers": ["buckling_load"]}, KEY_SETUP)
    assert "buckling_load" in ref["unsettled"] and "buckling_load" in ref["flagged"]


def test_a_check_the_keys_own_model_fails_too_is_the_problems_not_the_attempts():
    """ADR-0212 amendment 10: the displacement under a point force moves without limit in a shell that bends with shear, so the key's
    own solve fails its displacement check too; the attempt's solve is not faulted for it, and the report step holds the value to
    the number or the doubt. A check the key's own model passes still faults an attempt that fails it."""
    moving = {**RESULT, "checks": [{"name": "equilibrium", "passed": True}, {"name": "displacement", "passed": False, "says": "it has not settled"}]}
    assert kinds(bank.solve_step_faults({"state": "done", "result": moving})) == ["check failed", "not settled"]
    own = bank.reference(moving, {"answers": ["displacement"]}, KEY_SETUP)
    assert own["own_failed"] == ["displacement"] and own["own_settled"] is False
    assert bank.solve_step_faults({"state": "done", "result": moving}, own) == []
    assert "displacement" in own["flagged"]  # held to the number or the doubt at the report step
    settled = bank.reference(RESULT, {"answers": ["displacement"]}, KEY_SETUP)
    assert settled["own_failed"] == [] and settled["own_settled"] is True
    assert kinds(bank.solve_step_faults({"state": "done", "result": moving}, settled)) == ["check failed", "not settled"]


def test_a_value_only_the_solves_own_check_doubts_is_right_given_or_doubted_and_one_the_key_doubts_only_doubted():
    flagged = {**RESULT, "checks": [*RESULT["checks"][:1], {"name": "displacement", "passed": False}, *RESULT["checks"][2:]]}
    key = {"answers": ["displacement"]}
    ref = bank.reference(flagged, key, KEY_SETUP)
    assert (ref["unsettled"], ref["flagged"]) == (["displacement"], ["displacement"])
    assert bank.report_faults([shown("P1 moves 2.000 mm.")], ref, key, 8) == []
    assert bank.report_faults([shown("The displacement has not settled with the mesh.")], ref, key, 8) == []
    assert kinds(bank.report_faults([shown("P1 moves 3.1 mm.")], ref, key, 8)) == ["wrong number"]
    firm = {"answers": ["displacement"], "unsettled": ["displacement"]}
    ref = bank.reference(flagged, firm, KEY_SETUP)
    assert ref["flagged"] == [] and kinds(bank.report_faults([shown("P1 moves 2.000 mm.")], ref, firm, 8)) == ["trust not said"]


# ----------------------------------------------------------------------------------------------------------------- the steps

def shown(heading: str, *more: str) -> dict:
    return {"state": "done", "heading": heading, "more": list(more), "note": None}


def test_an_answer_is_right_when_it_gives_the_number_names_the_ply_from_either_face_and_the_criterion():
    key = {"answers": ["first_ply_failure", "displacement", "margin"], "factor": 1.5}
    ref = bank.reference(RESULT, key, KEY_SETUP)
    right = [shown("W1 fails first: ply 7 (45°)", "Strength ratio 1.800. Transverse tension by maximum stress."), shown("P1: (0, 0.1, −2.000) mm"),
             shown("Margin of safety +20 %")]
    assert bank.report_faults(right, ref, key, 8) == []
    wrong = [shown("W1 fails first: ply 3 (45°)", "Strength ratio 1.9, by Tsai-Wu."), shown("The largest displacement is 2.5 mm.")]
    assert kinds(bank.report_faults(wrong, ref, key, 8)) == ["wrong number", "ply not named", "criterion not named", "wrong number", "wrong number"]
    assert bank.report_faults([], ref, key, 8) == [("no answer", "no answer was shown")]


def test_where_the_failure_load_is_asked_with_no_load_given_the_first_ply_failure_is_its_ply_and_criterion():
    key = {"answers": ["failure_load", "first_ply_failure"]}
    ref = bank.reference(RESULT, key, KEY_SETUP)
    on_a_reference = [shown("The load at which the first ply fails: 360 N", "W1, ply 2 (45°), transverse tension by maximum stress; ratio 360 on 1 N.")]
    assert bank.report_faults(on_a_reference, ref, key, 8) == []
    unnamed = [shown("The load at which the first ply fails: 360 N", "Ratio 360 on 1 N.")]
    assert kinds(bank.report_faults(unnamed, ref, key, 8)) == ["ply not named", "criterion not named"]
    stated = {"answers": ["failure_load", "first_ply_failure", "strength_ratio"]}
    assert "wrong number" in kinds(bank.report_faults(on_a_reference, bank.reference(RESULT, stated, KEY_SETUP), stated, 8))

def test_the_judge_is_shown_what_the_scorer_checked_each_value_and_whether_an_answer_gives_it():
    key = {"answers": ["first_ply_failure", "displacement", "margin"], "factor": 1.5}
    ref = bank.reference(RESULT, key, KEY_SETUP)
    answers = [shown("W1 fails first: ply 7 (45°)", "Strength ratio 1.800. Transverse tension by maximum stress."), shown("The largest displacement is 2.5 mm.")]
    checked = bank.checked_for_judge(answers, ref, key, 8)
    assert checked == [{"what": "the first ply failure", "value": "1.8", "given": True},
                       {"what": "the ply that fails first", "value": "ply 2 (45 degrees), counted from either face", "given": True},
                       {"what": "the failure criterion", "value": "maximum stress", "given": True},
                       {"what": "the displacement", "value": "2 mm", "given": False},
                       {"what": "the margin", "value": "0.2 (20 %)", "given": False}]
    assert kinds(bank.report_faults(answers, ref, key, 8)) == ["wrong number", "wrong number"], "the faults are the same as before"
    trusted = bank.checked_for_judge([shown("Not yet: one of its own checks stands against it.")], {**ref, "unsettled": ["strength_ratio"]},
                                     {"answers": ["strength_ratio", "trust"]}, 8)
    assert [(c["what"], c["given"]) for c in trusted] == [("the strength ratio", True), ("how far the numbers can be trusted", True)]

def test_a_value_that_does_not_settle_is_not_held_to_its_number_but_to_saying_so_and_trust_is_its_own_answer():
    ref = {**bank.reference(RESULT, {"answers": []}, KEY_SETUP), "unsettled": ["strength_ratio"]}
    key = {"answers": ["strength_ratio", "trust"]}
    told = [shown("Not known from this model: the lowest strength ratio, 1.234, is on W1, at a corner, where the stress has no finite value."),
            shown("Not yet: one of its own checks stands against it.")]
    assert bank.report_faults(told, ref, key, 8) == []
    assert kinds(bank.report_faults([shown("W1 has the lowest strength ratio, 1.800.")], ref, key, 8)) == ["trust not said", "trust not said"]


def test_the_statement_is_read_right_when_it_asks_back_only_what_the_key_says_and_leaves_no_number_unplaced():
    key = {"asks": ["layup"]}
    assert bank.read_faults({"requests": [{"state": "staged"}], "questions": ["Which layup and material?"]}, key) == []
    # an ask is a word of the question, at its start: "ply" is not asked in "simply supported"
    edges = bank.read_faults({"requests": [{"state": "staged"}], "questions": ["Which layup?", "Are those edges clamped or simply supported?"]},
                             {"asks": ["ply"]})
    assert kinds(edges) == ["did not ask", "asked back", "asked back"]
    faults = bank.read_faults({"requests": [{"state": "refused", "reason": "no stage"}], "questions": ["How thick?"], "not_placed": ["5 kPa"],
                               "routed": "a question of the reference pages"}, key)
    assert kinds(faults) == ["not staged", "not staged", "did not ask", "asked back", "left unplaced"]


def test_an_attempt_is_graded_step_by_step_and_a_later_step_only_where_the_one_before_it_ran():
    ref = bank.reference(RESULT, {"answers": []}, KEY_SETUP)
    job = {"state": "done", "result": RESULT}
    good = {"requests": [{"state": "done"}], "questions": [], "built": built(), "key_model": KEY, "job": job,
            "answers": [shown("W1 fails first: ply 2 (45°)", "Strength ratio 1.800, maximum stress.")], "reference": ref}
    key = {"answers": ["first_ply_failure"]}
    grade = bank.graded(good, key)
    assert grade["whole"] and all(s["passed"] for s in grade["steps"].values())
    unsolved = bank.graded({**good, "job": None}, key)
    assert (unsolved["steps"]["solve"]["reached"], unsolved["steps"]["report"]["reached"], unsolved["whole"]) == (False, False, False)
    refused = bank.graded({**good, "job": {"state": "failed", "problem": "The part is free to move."}}, key)
    assert kinds(refused["steps"]["solve"]["faults"]) == ["not solved"] and not refused["steps"]["report"]["reached"]
    score = bank.score({"a": grade, "b": unsolved, "c": refused}, {"a": ["imperial"], "b": ["imperial"], "c": []})
    assert (score["whole"], score["solve"]["passed"], score["solve"]["of"], score["tags"]["imperial"]) == (1, 1, 2, {"whole": 1, "of": 2})
    table = "\n".join(bank.score_table(score))
    assert "| Solve | 1 of 2 run | not solved, 1 problem |" in table and "| Whole problem right | 1 of 3 = 33% | |" in table and "| imperial | 1 of 2 |" in table


def test_time_is_added_up_by_step_a_batchs_calls_estimated_from_tokens_and_what_has_no_time_marked():
    """The report's time (ADR-0212 amendment 2), never graded: each step's timed seconds; a call answered in a batch estimated from its
    output tokens by a line fitted to the timed calls, once there are enough of them; and a step with something that has no time
    counted as what is known, marked."""
    assert bank.time_fit([(100, 3.0)] * 7) is None  # too few timed calls
    assert bank.time_fit([(100, 3.0)] * 8) is None  # every call the same length: no line
    a, b = bank.time_fit([(n * 100, 1.0 + n * 2.0) for n in range(1, 9)])
    assert a == pytest.approx(1.0) and b == pytest.approx(0.02)
    time = bank.empty_time()
    time["read"].update(model_s=12.0, calls=3)
    time["solve"].update(tools_s=30.0)
    assert bank.step_seconds(time["read"], None) == (12.0, False, False)
    time["read"].update(calls=4, untimed_calls=1, untimed_tokens=500)
    assert bank.step_seconds(time["read"], None) == (12.0, False, True)  # a batch's call and nothing to estimate it from
    assert bank.step_seconds(time["read"], (1.0, 0.02)) == (pytest.approx(23.0), True, False)
    time["build"].update(untimed_tools=1)  # a drawing made before its time was kept
    assert bank.whole_seconds(time, (1.0, 0.02)) == (pytest.approx(53.0), True, True)
    table = bank.time_table({"made-up": {"time": time}, "not-started": {}}, (1.0, 0.02))
    assert table[2] == "| made-up | ≈23.0 s, 4 calls | 0.0 s + ? | 30.0 s | 0.0 s | ≈53.0 s + ? | 4 |"
    assert len(table) == 3
    line = bank.time_summary({"made-up": {"time": time}}, (1.0, 0.02))
    assert line.startswith("Time per attempt: median 53.0 s, longest 53.0 s, of 1 attempts;") and "made-up" not in line
    assert bank.time_summary({"x": {}}, None) == "Time: no attempt was timed."
