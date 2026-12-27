"""A repair carried until its plies and its bond cannot hold the load (ADR-0141): the element a crack can soften in, what
the run refuses, the answer's own check, and the same run with the plies kept whole, which must give ADR-0140's loads. And
a patch whose plies may part from each other (ADR-0200): held strongly together it is the same run, and held weakly its
plies part first and the run says where."""

from __future__ import annotations

import copy
import dataclasses
import json
import tomllib
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from anisotropy_engine.repair.description import RepairError
from anisotropy_engine.repair.repair_file import repair_from_dict
from anisotropy_engine.repair.solid import ply_compliance
from anisotropy_fea import repair_plies
from anisotropy_fea.bond_solver import BondModel, softening_length
from anisotropy_fea.ply_damage import Damage, Held, Holder, PlyDamage, largest_load
from anisotropy_fea.repair_bond import build_bond_model, run_bond
from anisotropy_fea.repair_plies import (
    CRACKS,
    BREAK_EVENTS,
    PATCH_BREAK_WORDS,
    EVENTS,
    MESH_STEP,
    OUTPUT_KEY,
    SHORTEN,
    STAGES,
    WHOLE_SETS,
    WITHIN,
    BondRunError,
    patch_breaks,
    build_plies_model,
    estimate_words,
    study_estimate,
    with_earlier,
    failed_table,
    failure_order,
    headline,
    longest_element,
    lower_of,
    main,
    patch_off,
    patch_off_words,
    unsettled,
    unsettled_words,
    plies_report,
    run_lower,
    run_plies,
    what_failed,
    whole_words,
)

EXTERNAL = Path(__file__).parents[2] / "engine" / "examples" / "example-external-patch-repair.toml"

# A small repair of round numbers, so that the whole run takes seconds. The fracture energies are large on purpose: a
# crack softens only in an element short enough for it (`longest_element`), and large energies allow long elements.
SMALL = {
    "title": "A small repair for the tests",
    "units": "mm-MPa",
    "parent": {
        "library": "im7-8552",
        "layup": [0, 90, 90, 0],
        "nu23": 0.45,
        "fibre_tension_energy": 400.0,
        "fibre_compression_energy": 400.0,
        "matrix_tension_energy": 3.0,
        "matrix_shear_energy": 8.0,
    },
    "damage": {"diameter": 8.0},
    "steps": {"count": 2, "length": 5.0},
    "adhesive": {"shear_modulus": 1000.0, "thickness": 0.1, "shear_strength": 30.0, "poisson": 0.35, "peel_strength": 40.0,
                 "peel_energy": 0.5, "shear_energy": 2.0},
    "panel": {"length": 80.0, "width": 60.0},
}


def small(**changes) -> dict:
    case = copy.deepcopy(SMALL)
    for table, values in changes.items():
        case[table] = {**case[table], **values} if isinstance(values, dict) else values
    return case


@pytest.fixture(scope="module")
def answer():
    repair, _ = repair_from_dict(SMALL)
    return run_plies(repair)


def test_the_longest_element_is_the_smallest_bound_of_the_four_cracks() -> None:
    """A crack softens over a band as wide as the element, and its fracture energy must be above the energy the ply holds
    when it reaches its strength, so the element is bounded by 2 G E / X^2 for each crack."""
    repair, _ = repair_from_dict(SMALL)
    lamina = repair.parent_material.lamina
    energies = repair.parent_material.energies
    bounds = {
        "fibre tension": 2 * energies.fibre_tension * lamina.E1 / lamina.strengths.F1t**2,
        "fibre compression": 2 * energies.fibre_compression * lamina.E1 / lamina.strengths.F1c**2,
        "matrix tension": 2 * energies.matrix_tension * lamina.E2 / lamina.strengths.F2t**2,
        "matrix shear": 2 * energies.matrix_shear * lamina.G12 / lamina.strengths.F6**2,
    }
    assert longest_element(repair) == pytest.approx(min(bounds.values()), rel=1e-12)
    assert min(bounds, key=bounds.get) == "matrix shear"  # here the crack slid along the fibres needs the shortest element


def test_the_run_shortens_its_elements_to_what_a_crack_can_soften_in() -> None:
    repair, _ = repair_from_dict(SMALL)
    allowed = SHORTEN * longest_element(repair)
    built = build_plies_model(repair, element_size_m=10 * allowed)
    assert built.element_size_m == pytest.approx(allowed, rel=1e-12)
    asked = 0.5 * allowed
    assert build_plies_model(repair, element_size_m=asked).element_size_m == pytest.approx(asked, rel=1e-12)


def test_a_repair_without_the_plies_fracture_energies_is_refused_with_the_list() -> None:
    case = small()
    for key in ("fibre_tension_energy", "fibre_compression_energy", "matrix_tension_energy", "matrix_shear_energy"):
        case["parent"].pop(key)
    repair, _ = repair_from_dict(case)
    with pytest.raises(BondRunError, match="fracture energies, all of fibre_tension_energy"):
        build_plies_model(repair)


def test_a_repair_without_the_bonds_fracture_energies_is_refused_too(tmp_path) -> None:
    case = small(adhesive={**SMALL["adhesive"]})
    case["adhesive"].pop("shear_energy")
    path = tmp_path / "repair.json"
    path.write_text(json.dumps(case), encoding="utf-8")
    assert main([str(path)]) == 2


def test_a_pushed_repair_is_refused_and_never_answered_with_its_pull_load(tmp_path, capsys) -> None:
    """The run raises a pull whatever the sign stated, so a repair stated under a push was given its pull's load (ADR-0141 amendment 11):
    a coupon crushed at 945 N/mm was said to carry 1,164."""
    path = tmp_path / "repair.json"
    path.write_text(json.dumps({**small(), "applied": {"load": -10.0}}), encoding="utf-8")
    assert main([str(path)]) == 2
    assert capsys.readouterr().out.strip() == ("refused: To follow the repair to its end the run needs a pull, since this run follows a pull alone "
                                               "and the load stated is a push, under which plies can crush and the panel can buckle first")


def test_a_panel_too_short_round_its_repair_is_refused_before_any_load_is_raised() -> None:
    """The elastic slice is held to ADR-0140's far-field check first, so a short panel costs one solve, not the run."""
    repair, _ = repair_from_dict(small(panel={"length": 34.0}))
    with pytest.raises(BondRunError, match="the panel is too short around the repair for this model; give a longer panel"):
        run_plies(repair)


def test_a_refusal_states_its_numbers_in_the_files_units() -> None:
    repair, _ = repair_from_dict(small(adhesive={"shear_energy": 0.04}))
    with pytest.raises(BondRunError, match="it must be above 0.045 N/mm"):
        build_plies_model(repair, units="mm-MPa")


def test_the_answer_holds_a_load_it_does_not_hold_and_what_failed(answer) -> None:
    assert answer.onset > 0
    assert answer.held.load > answer.onset
    assert answer.not_held > answer.held.load
    assert answer.spread == pytest.approx((answer.not_held - answer.held.load) / answer.held.load, rel=1e-12)
    assert answer.spread < 0.01
    assert answer.equilibrium_error < 1e-3  # the plies' forces add up to the load at every station
    assert any("bond" in line or "ply" in line for line in what_failed(answer))
    assert [one.load for one in answer.levels] == sorted(one.load for one in answer.levels)


def test_the_panels_end_moves_as_one_so_a_ply_cracked_through_there_leaves_no_load_on_nothing(answer) -> None:
    """The load on the panel's end is each ply's share far from a repair, in the whole laminate. Left on the plies' faces,
    the share of a 90 degree ply that has cracked through is held by nothing: its face runs away, and the movement of the
    end, and with it the run's test of whether the slice has come apart, reads that and not the slice. So the end is held to
    one movement. Here the 90 degree plies' elements at the end are cracked through by hand, at half the load of first
    softening. With the end free the run would call the slice parted; with it tied the end moves as one, barely further
    than the whole laminate's, and the load is held."""
    built = answer.built
    model = built.model
    assert len(built.end) > 4 and np.all(built.end % 2 == 0)
    assert np.allclose(model.nodes[built.end // 2, 0], model.nodes[:, 0].max())
    at_end = np.isclose(model.nodes[model.elements][:, :, 0].max(axis=1), model.nodes[:, 0].max())
    cracked = at_end & (np.abs(built.angle_deg) == 90.0) & (np.array(built.kind) == "parent")
    assert cracked.any() and not cracked[at_end].all()  # some plies at the end are cracked, and some still carry
    found = {}
    for name, tied in (("free", None), ("tied", built.end)):
        holder = Holder(model, tied=tied)
        whole = holder.begin()
        fibre_tension, fibre_compression, matrix, *weft = (one.copy() for one in whole.plies)  # and the weft's two (ADR-0197)
        matrix[cracked] = 1.0
        load = 0.5 * holder.onset_load
        held = holder.hold(load, Damage(whole.bond, (fibre_tension, fibre_compression, matrix, *weft)), solves=1)
        found[name] = held, held.displacement[built.end] / (load * holder.elastic_movement)
    held, moved = found["free"]  # the fault: the cracked plies' faces move thousands of times what the laminate does
    assert held.why == "parted" and moved.max() > 1000.0 and moved.min() < 1.1
    held, moved = found["tied"]
    assert held.held and held.why == "stopped"
    assert np.ptp(moved) < 1e-9 and 1.0 < moved[0] < 1.02  # one movement, a little more than the whole laminate's
    assert held.movement == pytest.approx(moved[0] * load * Holder(model, tied=built.end).elastic_movement, rel=1e-9)
    # and through the run itself: at every load held the end has moved as far as the load takes the whole laminate, and a
    # little further for what has softened
    whole = answer.levels[0].end_movement_m / answer.levels[0].load  # nothing has softened yet at the first load held
    for level in answer.levels:
        assert whole * level.load * (1 - 1e-6) <= level.end_movement_m < 1.5 * whole * level.load


def test_the_report_is_in_the_files_units_and_says_what_a_crack_can_soften_in(answer) -> None:
    report = plies_report(answer, "mm-MPa")
    assert report["units"]["system"] == "mm-MPa" and report["units"]["length"] == "mm" and report["units"]["stress"] == "MPa"
    assert report["model"]["element_size"] <= report["model"]["longest_element"]
    assert report["load"]["held"] == pytest.approx(answer.held.load / 1e3, rel=1e-12)  # N/m to N/mm
    assert report["onset"]["load"] == pytest.approx(answer.onset / 1e3, rel=1e-12)
    assert "carries" in headline(report) and "not" in headline(report)
    assert report["levels"][0]["load"] == pytest.approx(answer.onset / 1e3, rel=2e-3)


def test_the_run_prints_its_answer_and_keeps_the_report(tmp_path, capsys) -> None:
    path = tmp_path / "repair.json"
    path.write_text(json.dumps(SMALL), encoding="utf-8")
    assert main([str(path), "--out", str(tmp_path)]) == 0
    printed = capsys.readouterr().out
    assert "A small repair for the tests" in printed
    assert "What had failed at" in printed
    report = json.loads((tmp_path / "repair-plies.json").read_text(encoding="utf-8"))
    assert report["headline"].startswith("The slice carries")


def test_what_failed_is_given_as_numbers_too_and_its_words_in_the_files_units(answer) -> None:
    """The page writes its own words from the numbers (ADR-0141 amendment 1); the command's words are in the file's length."""
    report = plies_report(answer, "mm-MPa")
    at = report["at_held"]
    assert at["elements"] == report["model"]["elements"] and at["bond"]["length"] == pytest.approx(report["model"]["bond_length"], rel=1e-12)
    assert at["bond"]["softening"] + at["bond"]["parted"] <= at["bond"]["length"] * (1 + 1e-12)
    assert {row["crack"] for row in at["plies"]} <= {"fibre_tension", "fibre_compression", "matrix"}
    for row in at["plies"]:
        assert 0 <= row["through"] <= row["elements"] <= at["elements"]
        assert row["worst"]["kind"] in ("parent", "patch", "cover") and 0 <= row["worst"]["r"] <= SMALL["panel"]["length"] / 2
    assert report["ended"] == "closed" and report["onset"]["crack"] in ("bond", "fibre", "matrix")
    inch = plies_report(answer, "psi")
    assert all(" mm" not in line for line in inch["failed"]) and any(" in " in line for line in inch["failed"])
    assert inch["at_held"]["bond"]["length"] == pytest.approx(at["bond"]["length"] / 25.4, rel=1e-9)
    line = headline(report)
    assert f"carries {report['load']['held']:.4g} N/mm in this model and not {report['load']['not_held']:.4g}" in line
    assert "per mm" not in line and "strength" not in line


def test_a_hold_whose_time_has_come_says_time_and_finds_nothing() -> None:
    """`Holder.hold` given a time already past ends after one solve, not held, and says "time": no finding about the load."""
    import time

    built = build_plies_model(repair_from_dict(small())[0])
    holder = Holder(built.model)
    late = holder.hold(holder.onset_load * 0.5, holder.begin(), 50, time.perf_counter() - 1.0)
    assert (late.held, late.why, late.solves) == (False, "time", 1)
    assert holder.hold(holder.onset_load * 0.5, holder.begin(), 50, time.perf_counter() + 3600.0).held


def test_a_hold_whose_crack_flips_open_and_closed_with_nothing_growing_ends_held_and_is_counted(monkeypatch) -> None:
    """A crack at the point of closing may open under one way and close under the other, turn after turn. Where the ways come
    back to those of two turns before, the damage grows under neither and the movement is the same in both within
    `FLIP_TOLERANCE`, the hold ends held, keeps the ways its answer was solved with, and the holder counts it; where the two
    movements differ by more, it turns on until its turns run out."""
    import anisotropy_fea.ply_damage as ply_damage

    repair, _ = repair_from_dict(SMALL)
    built = build_plies_model(repair, unrepaired=True)
    first = Holder(built.model, tied=built.end)
    load = 0.5 * first.onset_load
    ways = Holder._ways

    def flipping(self, displacement, factor, damage):  # one element's way turns over every turn, as a closing crack's does
        opened, pulled = ways(self, displacement, factor, damage)
        pulled = (pulled[0].copy(), pulled[1].copy())
        pulled[1][0] = not self._pulled[1][0]
        return opened, pulled

    monkeypatch.setattr(Holder, "_ways", flipping)
    holder = Holder(built.model, tied=built.end)
    held = holder.hold(load, holder.begin(), 50)
    assert held.held and held.flipped and held.why == "stopped" and held.solves == 2 and holder.flips == 1
    assert held.pulled is not None and len(held.pulled) == 2
    monkeypatch.setattr(ply_damage, "FLIP_TOLERANCE", -1.0)
    holder = Holder(built.model, tied=built.end)
    held = holder.hold(load, holder.begin(), 50)
    assert not held.held and held.why == "solves" and holder.flips == 0


def test_a_run_out_of_its_time_answers_with_the_largest_load_it_held(answer, monkeypatch) -> None:
    """ADR-0141 amendment 1. The load being tried when the time comes is dropped. Before any load the slice does not hold was
    found, the answer is a load it holds and no more; after, the bracket as far as it was closed. Before the first softening
    was held there is nothing to answer, and the run is refused."""
    import anisotropy_fea.repair_plies as module

    def timed(limit: int):
        class Timed(Holder):
            calls = 0

            def hold(self, load, damage, solves=200, until=None):
                Timed.calls += 1
                if Timed.calls > limit:
                    return Held(load, False, damage, self.unit, 0.0, 1, "time")
                return super().hold(load, damage, solves, until)
        return Timed

    repair = repair_from_dict(small())[0]
    monkeypatch.setattr(module, "Holder", timed(2))
    early = run_plies(repair, seconds=3600.0)
    assert early.ended == "time" and early.not_held is None and early.spread is None and len(early.levels) == 2
    assert early.onset == pytest.approx(answer.onset, rel=1e-12) and answer.onset < early.held.load < answer.held.load
    report = plies_report(early, "mm-MPa")
    assert report["load"]["not_held"] is None and report["ended"] == "time"
    assert headline(report).startswith(f"The slice carries at least {report['load']['held']:.4g} N/mm in this model: the run's time came before")

    raised = sum(1 for one, after in zip(answer.levels, answer.levels[1:]) if after.load == pytest.approx(one.load * 1.15, rel=1e-9))
    monkeypatch.setattr(module, "Holder", timed(raised + 3))  # the first softening, every rise held, the one not held, one more
    later = run_plies(repair, seconds=3600.0)
    assert later.ended == "time" and later.not_held is not None and later.held.load <= answer.held.load < later.not_held
    assert later.spread > answer.spread
    assert "the run's time came before the two were brought nearer" in headline(plies_report(later, "mm-MPa"))

    monkeypatch.setattr(module, "Holder", timed(0))
    with pytest.raises(BondRunError, match="The run's time came before the slice had been carried to its first softening"):
        run_plies(repair, seconds=3600.0)


def test_a_slice_larger_than_the_run_takes_is_refused_with_what_makes_it_large() -> None:
    repair = repair_from_dict(small())[0]
    elements = len(build_plies_model(repair).model.elements)
    assert len(build_plies_model(repair, most_elements=elements).model.elements) == elements
    with pytest.raises(BondRunError, match=rf"The slice would have {elements:,} elements, and this run takes at most {elements - 1:,}\. For a crack "
                                           r"to soften in them its elements are [0-9.]+ mm long at most, over half the panel's length: shorten the panel"):
        build_plies_model(repair, units="mm-MPa", most_elements=elements - 1)
    with pytest.raises(BondRunError, match=r"The slice would have more than [0-9,]+ elements, and this run takes at most 20\."):
        build_plies_model(repair_from_dict(small(panel={"length": 80000.0, "width": 60.0}))[0], most_elements=20)


def test_as_a_job_the_run_writes_its_stage_and_its_outcome(tmp_path) -> None:
    """ADR-0141 amendment 1: with --result and --progress the command is a job, as a wing's check is (ADR-0119)."""
    path, result, progress = tmp_path / "repair.json", tmp_path / "outcome.json", tmp_path / "progress.json"
    path.write_text(json.dumps(SMALL), encoding="utf-8")
    assert main([str(path), "--out", str(tmp_path / "model"), "--result", str(result), "--progress", str(progress), "--seconds", "600", "--most"]) == 0
    outcome, last = json.loads(result.read_text(encoding="utf-8")), json.loads(progress.read_text(encoding="utf-8"))
    assert outcome["status"] == "done" and outcome["message"].startswith("The slice carries") and outcome["result"] == outcome["message"]
    report = json.loads(Path(outcome["outputs"][OUTPUT_KEY]).read_text(encoding="utf-8"))
    assert report["headline"] == outcome["message"] and report["ended"] == "closed"
    assert last == {"stage": None, "done": list(STAGES), "stages": list(STAGES), "outputs": {}, "coupon": None, "attempt": None}
    # a mesh one step finer, as the page's second run asks
    assert main([str(path), "--out", str(tmp_path / "finer"), "--finer", "1"]) == 0
    finer = json.loads((tmp_path / "finer" / "repair-plies.json").read_text(encoding="utf-8"))
    assert finer["model"]["element_size"] == pytest.approx(MESH_STEP * report["model"]["element_size"], rel=1e-9)
    assert finer["load"]["held"] == pytest.approx(report["load"]["held"], rel=0.05)
    # a repair the run refuses ends the job refused, in the run's words
    path.write_text(json.dumps(small(panel={"length": 34.0})), encoding="utf-8")
    assert main([str(path), "--out", str(tmp_path / "short"), "--result", str(result), "--progress", str(progress)]) == 2
    refused = json.loads(result.read_text(encoding="utf-8"))
    assert refused["status"] == "refused" and "the panel is too short around the repair" in refused["message"] and refused["outputs"] == {}


def test_with_the_plies_kept_whole_the_bonds_own_load_lies_in_the_bracket() -> None:
    """The strongest check of the new method. The example of a patch bonded on top over a hole, where the bond is the only
    way across the hole, so the load at which it lets go is the load the slice can no longer hold. Its own slice and bond,
    on the mesh ADR-0140's run uses, with the plies unable to damage: the load that record's path method gives must lie
    between the load this method holds and the load it does not, although the two share nothing past onset (ADR-0141,
    item 9d).

    On the flush example the two do not meet, and should not: a flush repair leaves four plies running under the patch, so
    once the bond has parted the slice still carries, and ADR-0140's load there is the peak of a path, not a collapse.
    """
    repair, _ = repair_from_dict(tomllib.loads(EXTERNAL.read_text(encoding="utf-8")))
    bond = run_bond(repair)
    built = build_bond_model(repair)
    # the same solids, stated as plies that cannot damage: their stiffness is the bond model's own and the width strain is
    # the plies' own, so this is ADR-0140's model solved the new way
    materials = [repair.parent_material if built.mesh.regions[index].kind == "parent" else repair.patch_material
                 for index in built.mesh.region]
    compliance = np.array([ply_compliance(material.lamina, material.through) for material in materials])
    angles = np.array([built.mesh.regions[index].angle_deg for index in built.mesh.region], dtype=float)
    plies = PlyDamage(compliance, angles, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0,
                      np.zeros(len(built.model.elements), dtype=bool), built.width)
    whole = BondModel(built.model.nodes, built.model.elements, built.model.stiffness, built.model.under, built.model.over,
                      built.model.weight, built.model.law, built.model.fixed, built.end_load, plies=plies, turn=built.model.turn)
    held, failed, holder = largest_load(whole, within=0.004)
    assert holder.onset_load == pytest.approx(bond.onset.load, rel=1e-6)
    assert bond.let_go is not None
    assert held[-1].load <= bond.let_go.load <= failed.load


def test_the_example_repair_carries_less_once_its_plies_may_damage(answer) -> None:
    """What slice 7 is for. For the small repair above the plies decide: the load it carries is below the load at which
    its bond alone would let go."""
    repair, _ = repair_from_dict(SMALL)
    bond = run_bond(repair, element_size_m=answer.built.element_size_m, fine_m=answer.built.built.fine_m)
    assert answer.held.load < bond.largest.load
    assert any("cracked along the fibres" in line for line in what_failed(answer))


def _seen(state, what: str, woven: np.ndarray, own: np.ndarray) -> np.ndarray:
    """Where a state shows a first of the order (ADR-0141 amendment 2); `woven` marks the elements of a woven ply, whose crack
    between warp and weft is "shear" (ADR-0197), and `own` the pairs that are the bond's, the rest being between the patch's
    plies (ADR-0200)."""
    if what in ("bond_softens", "bond_parts", "delamination_softens", "delamination_parts"):
        damage = state.bond[own if what.startswith("bond") else ~own]
        return damage >= 1 if what.endswith("parts") else damage > 0
    return state.crack(what, woven) > 0


def _check_order(answer) -> list[dict]:
    """The order's own rules: the first softening at its own load and place, then each first at the load held at which it is
    first seen, after the load held before (or the onset), where it is worst; each at most once, the loads rising."""
    order, levels, built = failure_order(answer), answer.levels, answer.built
    woven, own = built.plies.woven, built.built.bond
    assert order[0]["what"] == answer.onset_event and order[0]["load"] == answer.onset and order[0]["after"] is None
    assert len({event["what"] for event in order}) == len(order) and all(event["what"] in EVENTS for event in order)
    assert [event["load"] for event in order] == sorted(event["load"] for event in order)
    for event in order[1:]:
        index = next(i for i, state in enumerate(levels) if state.load == event["load"])
        assert _seen(levels[index], event["what"], woven, own).any() and not any(_seen(state, event["what"], woven, own).any() for state in levels[:index])
        assert event["after"] == max(levels[index - 1].load, answer.onset) < event["load"]
        if event["what"] in CRACKS:
            assert event["place"] == built.place(int(np.argmax(levels[index].crack(event["what"], woven))))
    missing = [what for what in EVENTS if what not in {event["what"] for event in order}]
    assert not any(_seen(state, what, woven, own).any() for state in levels for what in missing if what != answer.onset_event)
    return order


def test_the_failure_order_begins_with_a_plys_crack_at_its_own_load_and_follows_each_first_seen(answer) -> None:
    """The small repair's 90 degree ply cracks along its fibres before its bond softens: the order starts there, at the load
    and the element the run's onset gives, and the bond's softening follows between two loads held."""
    order = _check_order(answer)
    assert [event["what"] for event in order][:2] == ["matrix", "bond_softens"]
    assert order[0]["place"] == answer.onset_place and answer.onset_crack == "matrix"
    stretch = next(one for one in answer.built.built.stretches if order[1]["place"]["part"] == one.name)
    assert order[1]["place"]["step"] == stretch.step


def test_a_bond_that_softens_first_is_placed_at_the_pair_nearest_its_strength() -> None:
    """A weak bond softens first: at the run's onset, at the pair whose law's index is highest there, which has softened by
    the next load held; the plies' matrix cracks follow, and no fibre break is held before the slice gives way (a hold after a
    load not held begins from the last load held, so the break that load began is not carried into it)."""
    answer = run_plies(repair_from_dict(small(adhesive={"shear_strength": 10.0, "peel_strength": 12.0}))[0])
    order = _check_order(answer)
    built = answer.built.built
    assert answer.onset_crack == "bond" and order[0]["what"] == "bond_softens"
    assert not answer.levels[0].bond.any() and answer.levels[1].bond[answer.onset_pair] > 0
    assert order[0]["place"]["r"] == pytest.approx(float(built.pair_r_m[answer.onset_pair]), rel=1e-12)
    assert [event["what"] for event in order] == ["bond_softens", "matrix"]


def test_a_load_not_held_leaves_the_ways_of_the_last_load_held(monkeypatch) -> None:
    """A hold that ends not held leaves the cracks' ways (open or closed, pulled or pushed) as they were when it began, so the
    next hold, from the last load held, solves from that load's ways and not from those of a slice that has given way. In the
    weak-bond repair the loads not held change the ways (some cracks open, many plies pulled) before they are put back."""
    from anisotropy_fea import ply_damage

    hold, seen = ply_damage.Holder.hold, []
    def watched(self, load, damage, solves=200, until=None):
        before = (self._open.copy(), tuple(p.copy() for p in self._pulled))
        held = hold(self, load, damage, solves, until)
        if not held.held:
            seen.append(np.array_equal(self._open, before[0]) and all(np.array_equal(a, b) for a, b in zip(self._pulled, before[1])))
        return held
    inner, moved = ply_damage.Holder._hold, []
    def solved(self, load, damage, solves, until):
        before = self._open.copy()
        held = inner(self, load, damage, solves, until)
        if not held.held:
            moved.append(not np.array_equal(self._open, before))
        return held
    monkeypatch.setattr(ply_damage.Holder, "hold", watched)
    monkeypatch.setattr(ply_damage.Holder, "_hold", solved)
    run_plies(repair_from_dict(small(adhesive={"shear_strength": 10.0, "peel_strength": 12.0}))[0])
    assert seen and all(seen) and any(moved)


def test_a_bond_parted_at_a_load_held_is_in_the_order_at_its_first_parted_pair(answer) -> None:
    """When some of the bond has parted at a load the slice holds, the order says so there, at the first pair parted."""
    levels = list(answer.levels)
    bond = levels[-1].bond.copy()
    bond[[3, 5]] = 1.0
    levels[-1] = dataclasses.replace(levels[-1], bond=bond)
    order = _check_order(dataclasses.replace(answer, levels=tuple(levels)))
    parts = next(event for event in order if event["what"] == "bond_parts")
    assert parts["load"] == levels[-1].load and parts["after"] == levels[-2].load
    assert parts["place"]["r"] == pytest.approx(float(answer.built.built.pair_r_m[3]), rel=1e-12)


def test_the_report_gives_the_order_in_the_files_units(answer) -> None:
    report, order = plies_report(answer, "mm-MPa"), failure_order(answer)
    assert len(report["order"]) == len(order)
    for kept, event in zip(report["order"], order):
        assert kept["what"] == event["what"] and kept["load"] == pytest.approx(event["load"] / 1e3, rel=1e-12)
        assert kept["after"] is None if event["after"] is None else kept["after"] == pytest.approx(event["after"] / 1e3, rel=1e-12)
        assert kept["place"]["r"] == pytest.approx(event["place"]["r"] * 1e3, rel=1e-12)
    json.dumps(report)


def test_a_pockets_resin_carries_load_through_the_whole_run_and_never_cracks() -> None:
    """ADR-0199: the resin cast into a pocket is not a ply. It has no strength stated and no crack of a ply's: it stays
    elastic to the end, while the plies around it crack, and the plies' count leaves it out."""
    repair, _ = repair_from_dict({**SMALL, "pocket": {"fill": "resin", "E": 3800.0, "nu": 0.35}})
    built = build_plies_model(repair)
    resin = np.array(built.kind) == "resin"
    assert resin.any() and not built.plies.damages[resin].any() and built.plies.damages[~resin].all()
    answer = run_plies(repair)
    for state in (answer.held, *answer.levels):
        for crack in CRACKS:
            assert not state.crack(crack, built.plies.woven)[resin].any(), crack
    assert any(state.crack(crack, built.plies.woven)[~resin].any() for crack in CRACKS for state in (answer.held,))
    assert failed_table(answer)["elements"] == int((~resin).sum()) and answer.equilibrium_error < 1e-6


# ---------------------------------------------------------------- the patch's plies parting (ADR-0200)

COVERED = {**SMALL, "cover": {"layup": [0], "overlap": 5.0}}
WEAKLY = {"between": "plies", "peel_stiffness": 1e6, "shear_stiffness": 1e6, "peel_strength": 20.0, "shear_strength": 30.0, "peel_energy": 0.2,
          "shear_energy": 0.5}


def test_held_strongly_together_the_patchs_plies_give_the_run_without_them() -> None:
    """Plies that may part, on a law far stiffer and stronger than anything else in the slice, are one solid again: the run
    holds the same loads and fails in the same order as the run of the plies cured together. Its pairs are the only change."""
    plain = run_plies(repair_from_dict(COVERED)[0])
    strong = {"between": "plies", "peel_stiffness": 1e8, "shear_stiffness": 1e8, "peel_strength": 1e4, "shear_strength": 1e4,
              "peel_energy": 1e3, "shear_energy": 1e3}
    held = run_plies(repair_from_dict({**COVERED, "delamination": strong})[0])
    assert held.load == pytest.approx(plain.load, rel=1e-3) and held.not_held == pytest.approx(plain.not_held, rel=1e-3)
    assert [(event["what"], pytest.approx(event["load"], rel=1e-3)) for event in failure_order(held)] == [
        (event["what"], event["load"]) for event in failure_order(plain)]
    assert held.built.built.bond_length_m == pytest.approx(plain.built.built.bond_length_m, rel=1e-12)
    assert len(held.built.model.weight) > len(plain.built.model.weight) and not plain.built.built.interfaces
    assert held.held.plies_softening_m == held.held.plies_parted_m == 0.0


@pytest.fixture(scope="module")
def parting():
    repair, _ = repair_from_dict({**COVERED, "delamination": WEAKLY})
    return run_plies(repair)


def test_held_weakly_together_the_patchs_plies_part_first_and_the_run_says_where(parting) -> None:
    """On a weak law the patch's plies soften from each other before the bond does: the run's first softening is theirs,
    placed on the length between the two plies, and what had failed says how much of that length."""
    built = parting.built.built
    assert [stretch.name for stretch in built.interfaces] == ["Between patch plies 1 and 2", "Between patch ply 2 and cover ply 1"]
    assert parting.onset_event == "delamination_softens" and parting.onset_crack == "delamination"
    assert parting.onset_words.startswith("the patch's plies parting, between ")
    order = _check_order(parting)
    assert order[0]["what"] == "delamination_softens" and order[0]["place"]["part"] in {stretch.name for stretch in built.interfaces}
    assert order[0]["place"]["step"] is None and 0 <= order[0]["place"]["r"] <= max(built.pair_r_m[stretch.pairs].max() for stretch in built.interfaces)
    assert any(event["what"] == "bond_softens" for event in order[1:])
    assert parting.held.plies_softening_m + parting.held.plies_parted_m > 0
    table = failed_table(parting)
    assert table["delamination"]["length"] == pytest.approx(built.interface_length_m) and table["bond"]["length"] == pytest.approx(built.bond_length_m)
    assert any("between the patch's plies" in line for line in what_failed(parting))
    assert parting.equilibrium_error < 1e-3


def test_the_report_of_plies_that_may_part_gives_their_length_and_their_state_in_the_files_units(parting, answer) -> None:
    report = plies_report(parting, "mm-MPa")
    built = parting.built.built
    assert report["model"]["interface_length"] == pytest.approx(built.interface_length_m * 1e3)
    assert report["model"]["bond_length"] == pytest.approx(built.bond_length_m * 1e3)
    assert report["at_held"]["delamination"]["length"] == pytest.approx(built.interface_length_m * 1e3)
    assert all("delamination_parted" in level and "delamination_softening" in level for level in report["levels"])
    assert report["onset"]["crack"] == "delamination" and report["order"][0]["what"] == "delamination_softens"
    plain = plies_report(answer, "mm-MPa")  # a repair whose plies may not part says nothing of it
    assert "interface_length" not in plain["model"] and "delamination" not in plain["at_held"]
    assert not any(key.startswith("delamination") for level in plain["levels"] for key in level)
    assert "delamination_softens" in EVENTS and "delamination_parts" in EVENTS
    json.dumps(report)


def test_where_the_patchs_plies_may_part_the_lower_of_the_two_loads_is_given(answer, parting) -> None:
    """ADR-0200 amendment 2: the repair is carried with its patch's plies whole too, and the lower load is given. Here the plies part
    early and lower it."""
    lower = run_lower(repair_from_dict({**COVERED, "delamination": WEAKLY})[0])
    report = plies_report(lower, "mm-MPa")
    assert lower.whole.built.built.interfaces == () and lower.load < lower.whole.load and lower.why != WHOLE_SETS
    assert lower.load == pytest.approx(parting.load, rel=2 * WITHIN)  # its loads lie between other bounds, each found within WITHIN
    assert report["load"]["whole"]["held"] == pytest.approx(lower.whole.load / 1e3) and report["load"]["whole"]["sets"] is False
    assert "the lower load, with them free to part, is given" in headline(report) and lower.held.plies_softening_m > 0
    plain = plies_report(answer, "mm-MPa")
    assert "whole" not in plain["load"] and whole_words(plain) == ""


def test_no_more_is_given_than_the_repair_holds_with_its_patchs_plies_whole(answer, parting) -> None:
    """ADR-0200 amendment 2: where the slice whose plies may part holds the load of the one whose plies are whole, that load is the
    answer, with that run's load not held; where that run's time came first, both are at least."""
    held, not_held = 0.7 * parting.load, 0.703 * parting.load
    whole = dataclasses.replace(answer, held=dataclasses.replace(answer.held, load=held), not_held=not_held, why="parted", ended="closed")
    repair = parting.built.repair
    capped = run_plies(repair, whole=whole)
    assert (capped.load, capped.not_held, capped.why, capped.ended) == (held, not_held, WHOLE_SETS, "closed")
    assert max(state.load for state in capped.levels) == held and capped.held.plies_softening_m > 0
    given = lower_of(whole, capped)
    report = plies_report(given, "mm-MPa")
    assert given.free is capped and (given.load, given.not_held, given.why) == (held, not_held, "parted")
    assert report["load"]["whole"]["sets"] is True and "this is the load with them whole" in headline(report)
    # the state, the order and the caveats are those of the slice the load is of, whose plies cannot part
    alone = plies_report(whole, "mm-MPa")
    assert all(report[key] == alone[key] for key in ("failed", "at_held", "order", "unsettled", "levels")) and "interface_length" not in report["model"]
    # the other slice softens first, where its patch's plies part: said beside it
    assert report["onset"]["load"] == alone["onset"]["load"] and report["onset"]["beside"]["plies"] == "free"
    assert report["onset"]["beside"]["load"] == pytest.approx(capped.onset / 1e3) and "with the patch's plies free to part it is at" in headline(report)
    timed = dataclasses.replace(whole, not_held=None, why="held", ended="time")
    cut = lower_of(timed, run_plies(repair, whole=timed))
    assert (cut.load, cut.not_held, cut.ended) == (held, None, "time") and "at least" in headline(plies_report(cut, "mm-MPa"))


def _parts_at(run, load, after):
    """A run whose bond is first seen parted at `load`, `after` the load held before it, with nothing else of it changed."""
    none, some = np.zeros_like(run.held.bond), np.zeros_like(run.held.bond)
    some[int(np.flatnonzero(run.built.built.bond)[0])] = 1.0
    states = [dataclasses.replace(run.held, load=one, bond=bond, parted_m=parted) for one, bond, parted in ((after, none, 0.0), (load, some, 1e-4), (900e3, some, 1e-4))]
    return dataclasses.replace(run, onset=1e3, held=states[-1], levels=tuple(states), not_held=905e3, why="parted", ended="closed")


@pytest.mark.parametrize("early", ["whole", "free"])
def test_the_patch_comes_off_at_the_lower_of_the_two_runs_loads_whichever_run_sets_the_load(answer, parting, early) -> None:
    """ADR-0200 amendment 2: neither run's bond is always the first to part, so the load at which the patch starts to come off is the
    lower of the two, between bounds that hold it. Read from one run alone it was up to 35 % above the other's."""
    low, high = (184e3, 211e3), (234e3, 269e3)
    whole, free = (_parts_at(run, *reversed(low if name == early else high)) for run, name in ((answer, "whole"), (parting, "free")))
    for given in (lower_of(whole, free), lower_of(whole, dataclasses.replace(free, held=dataclasses.replace(free.held, load=890e3)))):
        sets = "whole" if given.free is not None else "free"
        given = dataclasses.replace(given, whole=whole) if sets == "free" else given
        off = patch_off(given)
        assert off == {"load": 211e3, "after": 184e3, "plies": early, "sets": sets == early}
        words = headline(plies_report(given, "mm-MPa"))
        assert "The patch starts to come off between 184 and 211 N/mm, where the bond first parts with the patch's plies " + {"whole": "whole", "free": "free to part"}[early] in words
        assert ("in the run that sets it" in words) is (sets != early)
    # the load given between the two the other run's bond was found between: that bond may have parted by it, so it is said
    given = dataclasses.replace(lower_of(whole, dataclasses.replace(free, held=dataclasses.replace(free.held, load=200e3), levels=free.levels[:1])), whole=whole)
    first = {"whole": (211e3, 184e3), "free": (269e3, 234e3)}[early]
    off = patch_off(given)
    assert off is None if first[1] > 200e3 else off == {"load": first[0], "after": first[1], "plies": "whole", "sets": False}
    # a bond that parts only above the load given is no part of that load's story, and a repair carried once has one order
    assert patch_off(dataclasses.replace(lower_of(whole, free), held=dataclasses.replace(whole.held, load=100e3))) is None and patch_off(whole) is None


def test_a_second_run_stopped_short_is_not_said_to_have_found_the_lower_load(answer, parting) -> None:
    """ADR-0200 amendment 2: where the time comes before the slice free to part was found not to hold a load, which of the two loads is
    the lower is not known, and the words say so."""
    free = dataclasses.replace(parting, whole=answer, not_held=None, why="held", ended="time", held=dataclasses.replace(parting.held, load=0.5 * answer.load))
    words = headline(plies_report(lower_of(answer, free), "mm-MPa"))
    assert "at least" in words and "the lower of the two may be higher than the load given" in words and "the lower load, with" not in words


def test_a_repair_carried_twice_warns_where_either_run_breaks_in_the_patch(answer, parting) -> None:
    """The load is the lower of the two runs': the run above it, read high for its break, may be the lower one (ADR-0141 amendment 15)."""
    whole, free = dataclasses.replace(answer, patch_break=False), dataclasses.replace(parting, patch_break=False)
    for breaks in (set(), {"whole"}, {"free"}, {"whole", "free"}):
        one, other = dataclasses.replace(whole, patch_break="whole" in breaks), dataclasses.replace(free, patch_break="free" in breaks)
        for load in (0.5 * answer.load, 1.5 * answer.load):  # the run with its plies free to part sets the load, then the one with them whole
            report = plies_report(lower_of(one, dataclasses.replace(other, whole=one, held=dataclasses.replace(other.held, load=load))), "mm-MPa")
            assert report["load"]["patch_break"] is bool(breaks)
            assert headline(report).count("This load may be too high, by about 11 %") == (1 if breaks else 0)



def test_a_study_does_not_join_runs_from_before_the_lower_load_to_one_after(answer, parting) -> None:
    """ADR-0200 amendment 2: a kept run whose plies were free to part alone gives another load than the lower of two, and the two on
    two meshes would read as a load that moves with the mesh."""
    before = plies_report(parting, "mm-MPa")
    after = plies_report(dataclasses.replace(parting, whole=answer), "mm-MPa")
    after["model"]["element_size"] *= 0.8
    with pytest.raises(RepairError, match="carry the repair again"):
        with_earlier(after, [before])


def test_a_load_is_held_for_a_turn_a_pair_at_the_least_since_a_crack_spreads_from_pair_to_pair(monkeypatch) -> None:
    """ADR-0200: a crack held at one load spreads from pair to pair over turns, so a hold shorter than the pairs it may run
    along cuts it off while it still runs and a load the slice holds reads as not held. A model with more pairs than the run's
    fewest turns is given one turn a pair."""
    given = []

    class Seen(Exception):
        pass

    def hold(self, load, damage, solves=200, until=None):
        given.append((solves, len(self.model.weight)))
        raise Seen

    monkeypatch.setattr(Holder, "hold", hold)
    for table, fewest in ((COVERED, 400), ({**COVERED, "delamination": WEAKLY}, 400), ({**COVERED, "delamination": WEAKLY}, 10)):
        with pytest.raises(Seen):
            run_plies(repair_from_dict(table)[0], solves=fewest)
    (plain, pairs), (split, more), (few, same) = given
    assert pairs < plain == 400 and more == same > pairs
    assert split == max(400, more) and few == same


def test_a_load_whose_hold_ran_out_of_turns_is_no_finding_so_the_load_held_is_a_least(answer) -> None:
    """ADR-0200: when the smallest load not held is one whose damage was still growing as its hold's turns ran out, the run
    found no load the slice cannot hold, and its headline says the load held is a least."""
    report = plies_report(dataclasses.replace(answer, why="solves"), "mm-MPa")
    line = headline(report)
    assert line.startswith(f"The slice carries at least {report['load']['held']:.4g} N/mm in this model: at {report['load']['not_held']:.4g} its damage")
    assert "turns ran out" in line and " and not " not in line
    assert " and not " in headline(plies_report(answer, "mm-MPa"))


# ---------------------------------------------------------------- a ply whose shear yields and softens (ADR-0203)

ANGLED = small(parent={"layup": [0, 45, -45, 0]})
NEVER = {"shear_yield": 1e5, "shear_hardening": 1e3, "shear_hardening_power": 0.5, "shear_damage_onset": 1e5, "shear_damage_rate": 0.3,
         "shear_damage_most": 0.6}
SOFT = {"shear_yield": 30.0, "shear_hardening": 800.0, "shear_hardening_power": 0.5, "shear_damage_onset": 20.0, "shear_damage_rate": 0.3,
        "shear_damage_most": 0.6}


@pytest.fixture(scope="module")
def angled():
    return run_plies(repair_from_dict(ANGLED)[0])


def test_a_shear_law_that_is_never_reached_gives_the_run_without_it(angled) -> None:
    """Stated far above any shear the slice reaches, the plies' shear stays linear: the same loads within a tenth of a percent
    and the same order as the run whose plies state no shear law. Only the state the run keeps is larger."""
    never = run_plies(repair_from_dict(small(parent={"layup": [0, 45, -45, 0], **NEVER}))[0])
    assert len(never.built.plies.begin()) == 8 and len(angled.built.plies.begin()) == 5
    assert never.load == pytest.approx(angled.load, rel=1e-3) and never.not_held == pytest.approx(angled.not_held, rel=1e-3)
    assert [(event["what"], pytest.approx(event["load"], rel=1e-3)) for event in failure_order(never)] == [
        (event["what"], event["load"]) for event in failure_order(angled)]
    assert not never.held.shear_yield.any() and not never.held.shear_softening.any()


@pytest.fixture(scope="module")
def yielding():
    return run_plies(repair_from_dict(small(parent={"layup": [0, 45, -45, 0], **SOFT}))[0])


def test_a_ply_whose_shear_softens_early_softens_first_and_the_slice_gives_more(yielding, angled) -> None:
    """A low shear law in the 45 degree plies: the first softening is their shear's, at the load and place the run says, the
    order has their shear yielding later, what had failed counts them, and the slice stretches more under the same load than
    with linear plies. The fibres along the load set the load both carry, so that hardly moves: it lies within 1 %, about what
    the load's step moves it by here (ADR-0141 amendment 8: 645.9 and 651.1 N/mm with linear plies, 646.8 and 646.6 with these,
    at steps of 15 and 5 %)."""
    assert yielding.onset_event == "shear_softening" and yielding.onset_crack == "shear_softening"
    assert yielding.onset_words.startswith("the shear softening of ") and abs(yielding.onset_place["angle"]) == 45.0
    assert yielding.onset < angled.onset
    order = _check_order(yielding)
    whats = [event["what"] for event in order]
    assert whats[0] == "shear_softening" and "shear_yield" in whats[1:]
    rows = {row["crack"]: row for row in failed_table(yielding)["plies"]}
    assert rows["shear_yield"]["elements"] > 0 and rows["shear_softening"]["elements"] >= rows["shear_yield"]["elements"]
    assert any(line.startswith(f"{rows['shear_softening']['elements']} of the ") and "softened in shear, the worst in" in line for line in what_failed(yielding))
    load = 0.95 * min(yielding.load, angled.load)
    moved, linear = (float(np.interp(load, [one.load for one in run.levels], [one.end_movement_m for one in run.levels])) for run in (yielding, angled))
    assert moved > 1.005 * linear
    assert yielding.load == pytest.approx(angled.load, rel=0.01) and yielding.equilibrium_error < 1e-3
    json.dumps(plies_report(yielding, "mm-MPa"))


def _laminate(repair):
    """The repair's laminate as the laminate solver takes it, each ply's strain limits its strengths over its moduli."""
    from anisotropy_engine.lamina import strain_limits_from_strengths
    from anisotropy_engine.laminate import Ply

    material = repair.parent_material.lamina
    material = material.model_copy(update={"strain_limits": strain_limits_from_strengths(material)})
    return [Ply(material=material, angle_deg=angle, thickness_m=repair.ply_thickness_m) for angle in repair.parent_angles]


def _gripped(**changes) -> dict:
    case = small(**changes)
    case["patch"], case["panel"] = {"shape": "strip"}, {**case["panel"], "width": 26.0, "held": "ends", "gauge": 25.0}
    return case


@pytest.mark.parametrize("case", [SMALL, _gripped()], ids=["held flat", "gripped, with a gauge"])
def test_the_panel_without_its_repair_first_cracks_and_reads_its_gauge_as_laminate_theory_does(case) -> None:
    """The panel with no repair, carried as the repair is: its first softening is the first ply failure the laminate solver
    gives (maximum strain, each limit a strength over its modulus, as the run's cracks begin), and its gauge's chord modulus is
    laminate theory's, both within a part in a million, so the product gives one answer for one coupon. Its fibres break only
    across the middle, and the strip comes apart there."""
    from anisotropy_engine.failure import first_ply_failure
    from anisotropy_engine.response import Loads, midplane_response

    repair, _ = repair_from_dict(case)
    panel = run_plies(repair, unrepaired=True)
    plies = _laminate(repair)
    assert panel.unrepaired and len(panel.built.model.weight) == 0 and panel.built.built.hold == "bottom"
    assert panel.onset == pytest.approx(first_ply_failure(plies, Loads(Nx=1.0), "max_strain").strength_ratio, rel=1e-6)
    assert panel.onset_words.startswith("a crack along the fibres of the laminate, ply 2 at 90 degrees")
    strain, _ = midplane_response(plies, Loads(Nx=1.0))
    if repair.gauge_length_m is None:
        assert panel.chord is None
    else:
        assert panel.chord["modulus"] == pytest.approx(1 / (repair.thickness_m * strain[0]), rel=1e-6)
    breaks = panel.built.plies.breaks
    assert breaks.any() and (panel.built.built.mesh.cell[breaks, 0] == 0).all()
    assert panel.why == "parted" and panel.equilibrium_error < 1e-3


def test_of_elements_level_with_each_other_the_first_is_named() -> None:
    """Two mirrored plies in an even strain are as near their strength as each other, but for a solve's last digits: the first
    of them is named, whichever library solved (ADR-0141 amendment 9). One nearer by more than those digits is named itself."""
    from anisotropy_fea.repair_plies import _first_of_most

    assert _first_of_most(np.array([0.2, 1.0, 0.5, 1.0 + 1e-12])) == 1
    assert _first_of_most(np.array([0.2, 1.0, 0.5, 1.0 + 1e-6])) == 3
    assert _first_of_most(np.zeros(3)) == 0


def test_an_unsymmetric_laminate_gripped_at_its_ends_is_not_carried_without_its_repair() -> None:
    """Held flat, the panel without its repair is what a symmetric strip pulled at its ends is; an unsymmetric one would bend."""
    repair, _ = repair_from_dict(_gripped(parent={"layup": [0, 90, 0, 90]}))
    with pytest.raises(BondRunError, match="not symmetric"):
        build_plies_model(repair, unrepaired=True)


def test_the_report_gives_the_repairs_load_and_modulus_as_shares_of_the_panels_without_it(tmp_path) -> None:
    """With --unrepaired the command carries the panel without its repair first, then the repair, and the report and its line
    give the repair's load and gauge modulus as shares of the panel's, in the file's units."""
    path = tmp_path / "strip.json"
    path.write_text(json.dumps(_gripped()), encoding="utf-8")
    assert main([str(path), "--out", str(tmp_path), "--unrepaired", "--seconds", "600"]) == 0
    report = json.loads((tmp_path / "repair-plies.json").read_text(encoding="utf-8"))
    panel, load = report["unrepaired"], report["load"]
    assert panel["share"] == pytest.approx(load["held"] / panel["held"]) and 0 < panel["share"] < 1
    assert panel["held"] < panel["not_held"] and panel["onset"]["what"].startswith("a crack along the fibres of the laminate")
    assert panel["modulus_share"] == pytest.approx(load["chord"]["modulus"] / panel["modulus"]) and load["chord"]["modulus_unit"] == "MPa"
    assert 50e3 < panel["modulus"] < 150e3  # MPa
    assert report["headline"].endswith(f"in this model; the repair carries {panel['share']:.1%} of it.")
    assert f"The same panel without its repair carries {panel['held']:.4g} N/mm and not {panel['not_held']:.4g}" in report["headline"]


YIELD_ONLY = {"shear_yield": 30.0, "shear_hardening": 800.0, "shear_hardening_power": 0.5}


def _held_states(repair, loads, tolerance=1e-5, hold=None):
    """The panel without its repair held at each load in turn, from the damage the last left: the model, the holder, and each
    load's state (load, damage, displacement). `hold="ends"` grips it at its ends, free to bend, as a repaired strip is."""
    built = build_plies_model(repair, unrepaired=True, hold=hold)
    holder = Holder(built.model, tolerance=tolerance, tied=built.end)
    damage, states = holder.begin(), []
    for load in loads:
        held = holder.hold(load, damage, 3000)
        assert held.held
        damage = held.damage
        states.append((load, damage, held.displacement))
    return built, holder, states


def _shear_of(strain: float) -> float:
    """The shear stress the stated yield law gives at an engineering shear strain, rising (the law's inverse, by halving)."""
    g, y0, c, n = SMALL_G12, 30e6, 800e6, 0.5
    low, high = 0.0, g * strain
    for _ in range(200):
        tau = 0.5 * (low + high)
        reached = tau / g + (2 * ((tau - y0) / c) ** (1 / n) if tau > y0 else 0.0)
        low, high = (tau, high) if reached < strain else (low, tau)
    return tau


SMALL_G12 = repair_from_dict(SMALL)[0].parent_material.lamina.G12


def _strip(layup, hold):
    """The small repair's laminate with the made-up yield law, held flat (`hold=None`), or a strip gripped at its ends."""
    case = small(parent={"layup": layup, **YIELD_ONLY})
    if hold == "ends":
        case["patch"], case["panel"] = {"shape": "strip"}, {**case["panel"], "width": 26.0, "held": "ends"}
    return repair_from_dict(case)[0]


# Gripped at its ends, the strip is stiffened by its pull as it turns and not as it stretches (ADR-0195 amendment 1), so a
# strip pulled evenly, which does not turn, reads as it does held flat but beside the grip, whose edge keeps the plies there
# from thinning as they stretch.
GRIPS = pytest.mark.parametrize("hold", [None, "ends"], ids=["held flat", "gripped at its ends"])


@GRIPS
def test_a_strip_of_plies_at_45_degrees_alone_pulled_returns_the_plies_shear_law(hold) -> None:
    """ADR-0141 amendment 4: a strip is free across its width station by station, and as its plies yield its width strain
    follows them. A [45/-45]s strip pulled is the standard test of a ply's shear: its plies' shear stress is half the stress
    along the strip, and their shear strain the strain along it less the strain across it. Its run returns the stated law,
    the elastic line and then the yield's curve, within the hold's tolerance, held flat and gripped at its ends alike. Held at the
    width strain of the undamaged laminate, as it was before, its plies read 0.37 of the law's shear strain at a shear stress
    of 184 MPa."""
    repair = _strip([45, -45, -45, 45], hold)
    built, holder, states = _held_states(repair, np.linspace(10e3, 80e3, 8), hold=hold)
    plies = built.plies
    assert plies.follows_width and built.built.hold == (hold or "bottom")
    for load, damage, displacement in states:
        own = plies.own_strain(displacement, load, damage.plies, holder._pulled)
        tau, shear = load / repair.thickness_m / 2, float(np.abs(own[:, 5]).mean())
        # pulled evenly: every element alike (gripped, those at the grip's edge differ by a part in 10^4)
        assert np.abs(own[:, 5]).std() < (1e-9 if hold is None else 1e-4) * shear
        assert tau == pytest.approx(_shear_of(shear), rel=1e-4)
    assert np.abs(damage.plies[5]).max() > 0.1 * np.abs(own[:, 5]).max()  # into the yield: more than a tenth of the strain is plastic


@GRIPS
def test_a_strip_of_plies_at_0_90_and_45_degrees_follows_laminate_theory_with_the_45s_secant_stiffness(hold) -> None:
    """Before any ply cracks, a [0/90/45/-45]s strip whose 45s yield strains along the load, and its 45s shear, as laminate
    theory gives them with the 45s' shear modulus their secant one on the stated law at that strain, within a part in a million
    held flat, and gripped at its ends within two parts in ten thousand (measured: 1.5, from the elements at the grip's edge)."""
    from anisotropy_engine.laminate import Ply
    from anisotropy_engine.response import Loads, midplane_response

    repair = _strip([0, 90, 45, -45, -45, 45, 90, 0], hold)
    built, holder, states = _held_states(repair, np.linspace(450e3, 600e3, 4), hold=hold)
    plies, material = built.plies, repair.parent_material.lamina
    for load, damage, displacement in states:
        assert not any(np.any(crack > 0) for crack in plies.five(damage.plies))
        own = plies.own_strain(displacement, load, damage.plies, holder._pulled)
        shear = float(np.abs(own[plies.angle_deg == 45, 5]).mean())
        secant = _shear_of(shear) / shear
        laminate = [Ply(material=material.model_copy(update={"G12": secant}) if abs(angle) == 45 else material, angle_deg=angle,
                        thickness_m=repair.ply_thickness_m) for angle in repair.parent_angles]
        strain, _ = midplane_response(laminate, Loads(Nx=load))
        within = 1e-6 if hold is None else 2e-4
        assert float(own[plies.angle_deg == 0, 0].mean()) == pytest.approx(strain[0], rel=within)
        assert shear == pytest.approx(abs(strain[0] - strain[1]), rel=within)
    assert np.abs(damage.plies[5]).max() > 0  # the 45s have yielded


def test_a_plain_strip_gripped_at_its_ends_breaks_at_the_load_it_does_held_flat() -> None:
    """ADR-0195 amendment 1: a symmetric laminate with nothing bonded on, pulled at its two ends, does not bend, so gripped it
    is the strip held flat and its plies break at the same load, and at that load it comes apart. The stiffening by its pull
    once resisted its stretch too, with the stress it had before any ply broke, and the strip then held every load tried.
    Its plies' forces add up to the load at every station up to the last load held, with nothing else carrying any."""
    repair, _ = repair_from_dict(_gripped())
    loads = {}
    for hold in ("bottom", "ends"):
        built = build_plies_model(repair, unrepaired=True, hold=hold)
        held, failed, _ = largest_load(built.model, tied=built.end, solves=1000)
        assert failed.why == "parted" and failed.load <= 1.005 * held[-1].load
        assert np.allclose(repair_plies._forces_along(built, held[-1]), held[-1].load, rtol=1e-6, atol=0.0)
        loads[hold] = held[-1].load
    assert loads["ends"] == pytest.approx(loads["bottom"], rel=0.005)  # as near as each is found


def test_what_keeps_the_loads_from_being_settled_is_counted_and_said(answer) -> None:
    """ADR-0141 amendment 6: matrix cracks softening side by side in neighbouring elements along the load each spend the crack's
    energy, so the loads move with the mesh; and a break run into elements much larger than those it began in can be held back.
    Counted from the state at the largest load held, and said after the headline."""
    found = unsettled(answer)
    plies, matrix = answer.built.plies, answer.held.matrix
    # the pairs counted by hand from the nodes: an element and the one whose left edge is its right edge
    corners = answer.built.model.elements[:, :4]
    lefts = {tuple(sorted(edge)): k for k, edge in enumerate(corners[:, [3, 0]].tolist())}
    pairs = sum(1 for k, edge in enumerate(corners[:, [1, 2]].tolist())
                if (other := lefts.get(tuple(sorted(edge)))) is not None and matrix[k] > 0 and matrix[other] > 0
                and plies.angle_deg[k] == plies.angle_deg[other])
    assert found["matrix_side_by_side"] == pairs > 0
    assert found["break_path_ratio"] >= 1.0 and found["break_path_coarser"] == (found["break_path_ratio"] > 2.0)
    report = plies_report(answer, "mm-MPa")
    assert report["unsettled"] == found
    assert f"Matrix cracks soften side by side in {pairs:,} pairs" in headline(report) and "not settled values" in headline(report)
    coarse = {"unsettled": {"matrix_side_by_side": 0, "break_path_ratio": 3.2, "break_path_coarser": True}}
    assert unsettled_words(coarse) == ("A break reached elements 3.2 times larger than the smallest it softened in, which can hold a crack "
                                       "back and so read the load high.")
    assert unsettled_words({"unsettled": {"matrix_side_by_side": 0, "break_path_ratio": 1.0, "break_path_coarser": False}}) == ""
    assert unsettled_words({}) == ""


def test_a_load_the_patch_breaks_at_says_it_may_be_too_high(answer) -> None:
    """ADR-0141 amendments 15 and 17: a break of the fibres or a woven ply's weft, anywhere in the patch or in any ply on the cut at
    the repair's middle, is found at the load held; at the one not held only on the cut, since a patch that breaks elsewhere as the
    slice comes apart has not raised the load held. A matrix crack, a break of the laminate elsewhere, and the panel without its repair
    are not it. The load then says it may be too high in the headline, in a study and in a study's join, and the share of
    the panel's load says so too; a report made before it was looked for says nothing."""
    built = answer.built
    first, count = np.flatnonzero(built.built.mesh.cell[:, 0] == 0), len(built.model.elements)
    kind, column_of = np.asarray(built.kind), built.built.mesh.cell[:, 0]
    patch = np.flatnonzero((kind != "parent") & (column_of > 0))  # the first beside the cut, the last at the patch's end
    laminate = np.flatnonzero((kind == "parent") & (column_of > 0))

    def state(place: int, column: int | None, damage: float = 0.01):
        plies = [np.zeros(count) for _ in range(5)]
        if column is not None:
            plies[column][place] = damage
        return SimpleNamespace(damage=SimpleNamespace(plies=tuple(plies)))

    sound = state(0, None)
    five = built.plies.five(state(0, None).damage.plies)
    assert len(five) == 5  # fibres pulled, fibres pushed, matrix, weft pulled, weft pushed
    for column in range(5):
        named = built.plies.five(state(int(first[0]), column).damage.plies)
        breaks = any(named[k][first[0]] > 0 for k in (0, 1, 3, 4))
        assert patch_breaks(built, state(int(first[-1]), column), None) == patch_breaks(built, sound, state(int(first[-1]), column)) == breaks
        for place in (patch[0], patch[len(patch) // 2], patch[-1]):
            assert patch_breaks(built, state(int(place), column), None) == breaks
            assert not patch_breaks(built, sound, state(int(place), column))
        for place in (laminate[0], laminate[-1]):
            assert not patch_breaks(built, state(int(place), column), state(int(place), column))
    assert not patch_breaks(built, sound, None) and not patch_breaks(built, sound, sound)
    snaps = SimpleNamespace(built=built.built, kind=built.kind, plies=SimpleNamespace(five=built.plies.five, snaps=np.ones(count, dtype=bool)))
    for place in (int(first[0]), int(patch[0])):
        assert not patch_breaks(snaps, state(place, 0), state(place, 0))
    held = answer.held
    here = [held.fibre_tension, held.fibre_compression, held.crack("weft_tension", built.plies.woven), held.crack("weft_compression", built.plies.woven)]
    if any((damage[np.r_[first, patch]] > 0).any() for damage in here):
        assert answer.patch_break

    quiet, loud = (plies_report(dataclasses.replace(answer, patch_break=one), "mm-MPa") for one in (False, True))
    assert PATCH_BREAK_WORDS not in headline(quiet) and loud["load"]["patch_break"] is True
    assert headline(loud).count(PATCH_BREAK_WORDS) == 1
    assert "by about 11 % in the worst case found so far and possibly by more" in PATCH_BREAK_WORDS
    assert "in the patch or over the hole" in PATCH_BREAK_WORDS
    panel = {"held": 2 * loud["load"]["held"], "not_held": None, "why": "parted", "share": 0.5}
    assert headline({**loud, "unrepaired": panel}).endswith("carries 50.0% of it, a share as high as that load may be.")
    assert headline({**quiet, "unrepaired": panel}).endswith("carries 50.0% of it.")
    old = {**quiet, "load": {key: value for key, value in quiet["load"].items() if key != "patch_break"}}
    assert headline(old) == headline(quiet)
    older = [{**old, "load": {**old["load"], "middle_break": one}} for one in (False, True)]  # it looked at the middle alone
    assert [PATCH_BREAK_WORDS in headline(one) for one in older] == [False, True]
    coarser = {**loud, "model": {**loud["model"], "element_size": 2 * loud["model"]["element_size"]}}
    joined = with_earlier(quiet, [coarser])
    assert [mesh["patch_break"] for mesh in joined["study"]["meshes"]] == [True, False] and PATCH_BREAK_WORDS in headline(joined)


def test_a_load_a_break_had_begun_by_is_what_this_mesh_gives(answer) -> None:
    """ADR-0141 amendment 6: a break's load comes down to its settled value only as the mesh is refined (the centre-cut check: a
    quarter high with elements half the length E G / X^2, a twentieth at an eighth), so where a break had begun by the largest
    load held the run gives that load as what this mesh gives, may read high, with the largest element-over-length ratio where
    the break ran; a break's first load is never given. Loads where no break had begun keep their words."""
    found = unsettled(answer)
    plies, state = answer.built.plies, answer.held
    broken = (state.fibre_tension > 0) | (state.crack("weft_tension", plies.woven) > 0)
    assert found["break_set"] == bool(broken.any())
    if found["break_set"]:
        spends = plies.fibre_tension_energy * plies._e1 / plies.fibre_tension**2
        assert found["break_band_ratio"] == pytest.approx(float((plies.fibre_band / spends)[broken & ~plies.woven].max()), rel=1e-12) \
            or plies.woven.any()
        report = plies_report(answer, "mm-MPa")
        assert headline(report).startswith("This mesh gives ")
        assert "it may read high by an amount one mesh cannot say" in headline(report)
    words = unsettled_words({"unsettled": {"matrix_side_by_side": 0, "break_path_ratio": 1.0, "break_path_coarser": False,
                                           "break_set": True, "break_band_ratio": 0.178}})
    assert words == ("A break had begun by the largest load held, so that load is what this mesh gives, not a settled value: a break's "
                     "load comes down as the mesh is refined, and it may read high by an amount one mesh cannot say. The break ran through "
                     "elements up to 0.18 of the length over which it spends its energy.")
    order = failure_order(answer)
    for event in order:
        assert event["known"] == (event["what"] not in BREAK_EVENTS)
    assert plies_report(answer, "mm-MPa")["onset"]["known"] == (answer.onset_event not in BREAK_EVENTS)


def test_the_patch_starting_to_come_off_is_said_with_its_load_and_the_bond_parted_at_the_end() -> None:
    """ADR-0141 amendment 5: where the bond first parts before the largest load held, the run says the patch starts to come off
    there, between the two loads held it was found between, and how much of the bond has parted at the largest load held; where
    all of it has, that load is the panel's at its cut with the patch off, not the repair's. Nothing where the bond never parts."""
    report = {"units": {"force": "N/mm", "length": "mm"}, "model": {"bond_length": 62.1},
              "order": [{"what": "bond_softens", "load": 208.0, "after": None}, {"what": "bond_parts", "load": 485.0, "after": 480.0}],
              "levels": [{"bond_parted": 0.0}, {"bond_parted": 20.5}]}
    assert patch_off_words(report) == ("The patch starts to come off between 480 and 485 N/mm, where the bond first parts; at the "
                                       "largest load held 20.5 mm of its 62.1 mm of bond has parted.")
    report["levels"][-1]["bond_parted"] = 62.1
    assert patch_off_words(report).endswith("all of its bond has parted, so that load is what the panel carries at its cut with the patch "
                                            "off, not the repair's.")
    assert patch_off_words({**report, "order": report["order"][:1]}) == ""



def test_a_study_says_how_far_its_load_may_still_move() -> None:
    """ADR-0141 amendment 7: three meshes give an estimate of how far the load held may still move, by the grid convergence index with
    the order the meshes show and a factor of safety of three, never below the gap the load was found within. On a constructed sharp
    centre cut whose load over fracture mechanics reads 1.247, 1.110 and 1.053 with elements halved each time (closing at about 0.985,
    where the same cut made as a broken column of elements settles), the estimate is 11.6 %, more than the 6.9 % left; a series whose
    steps grow is not known; three equal loads have settled; a tight series is bounded by its bracket."""
    found = study_estimate([1.247, 1.110, 1.053], [0.5, 0.25, 0.125], 0.004)
    assert found is not None and found["monotone"] and not found["settled"]
    assert found["left"] == pytest.approx(0.1157, abs=5e-4) and 1.053 * (1 - found["left"]) < 0.985
    assert study_estimate([1.058, 1.041, 1.013], [0.5, 0.25, 0.125], 0.004)["left"] is None
    assert study_estimate([1.0, 1.0, 1.0], [0.5, 0.4, 0.32], 0.004) == {"left": 0.004, "order": None, "order_used": None, "safety": None,
                                                                        "monotone": True, "oscillating": False, "settled": True}
    assert study_estimate([1.0, 1.0], [0.5, 0.4], 0.004) is None
    assert estimate_words(None) == ""
    assert estimate_words(found) == "; about 11.6% of the load may still move with the mesh"
    assert "not known" in estimate_words({"left": None})


def test_a_run_joins_its_coarser_runs_as_the_last_of_a_study() -> None:
    """ADR-0141 amendment 7: a run made as the last of a study (`--earlier`) joins the same repair's runs on coarser meshes, coarsest
    first, as they reported themselves, and says how far its load may still move from the three; runs in other units, or not coarser,
    are refused."""
    def run(size: float, held: float, gap: float = 5.0) -> dict:
        return {"units": {"system": "SI-mm"}, "model": {"element_size": size, "elements": int(1000 / size)}, "load": {"held": held, "not_held": held + gap},
                "ended": "closed"}
    mine = {**run(0.32, 1053.0), "headline": "x"}
    joined = with_earlier(mine, [run(0.5, 1247.0), run(0.4, 1110.0)])
    assert [mesh["held"] for mesh in joined["study"]["meshes"]] == [1247.0, 1110.0, 1053.0] and joined["load"] == mine["load"]
    assert joined["study"]["estimate"]["monotone"] and joined["study"]["estimate"]["left"] > (1053 - 985) / 1053
    assert with_earlier(mine, [run(0.4, 1110.0)])["study"]["estimate"] is None  # two meshes say how far it moved, not how far it may
    with pytest.raises(RepairError, match="other units"):
        with_earlier(mine, [{**run(0.5, 1247.0), "units": {"system": "US"}}, run(0.4, 1110.0)])
    with pytest.raises(RepairError, match="coarser"):
        with_earlier(mine, [run(0.5, 1247.0), run(0.32, 1110.0)])


# ADR-0141 amendment 10: a one-sided patch on a thin sheet whose bond is thin and brittle, invented numbers and nothing of a test or a
# product. Its bond softens over about a quarter of a millimetre, a tenth of the element its plies allow.
BRITTLE = {
    "title": "A thin brittle bond for the tests",
    "units": "mm-MPa",
    "kind": "external",
    "parent": {"library": "im7-8552", "layup": [0, 0], "nu23": 0.45, "fibre_tension_energy": 4000.0, "fibre_compression_energy": 4000.0,
               "matrix_tension_energy": 30.0, "matrix_shear_energy": 80.0},
    "damage": {"diameter": 8.0},
    "steps": {"count": 1, "plies": 2, "length": 5.0},
    "patch": {"layup": [0, 0], "overlap": 30.0, "shape": "strip"},
    "adhesive": {"shear_modulus": 1000.0, "thickness": 0.1, "shear_strength": 40.0, "poisson": 0.35, "peel_strength": 60.0,
                 "peel_energy": 0.15, "shear_energy": 0.15},
    "panel": {"length": 160.0, "width": 60.0},
}


def test_a_thin_brittle_bonds_crack_runs_through_long_elements(monkeypatch) -> None:
    """ADR-0141 amendment 10: the bond softens over far less than an element that suits the plies, so at its own strength its crack
    stops at that element's edge and the slice is said to hold two fifths more than the bond followed alone lets go at; with
    its strength lowered in the long elements and its energy kept, the load is the bond's own within a tenth on the run's own mesh,
    and moves by under 3 % on elements a third as long. One mesh is never given as settled."""
    repair, _ = repair_from_dict(BRITTLE)
    alone = run_bond(repair, element_size_m=5e-4).let_go.load
    own, finer = run_plies(repair), run_plies(repair, element_size_m=1.2e-3)
    assert finer.built.element_size_m < own.built.element_size_m / 25
    assert 0.9 * alone < own.load < 1.02 * alone
    assert own.load == pytest.approx(finer.load, rel=0.03)
    found = unsettled(own)
    assert 0 < found["crack_strength_share"] < 1 and not found["break_set"]
    report = plies_report(own, "mm-MPa")
    assert headline(report).startswith("This mesh gives ") and "not a settled value: a finer mesh says how far it moves" in headline(report)
    monkeypatch.setattr(repair_plies, "RUNNING", 1e9)  # every pair at the bond's own strength, as before
    before = run_plies(repair)
    assert before.load > 1.3 * alone and unsettled(before)["crack_strength_share"] == 1.0


def test_a_pairs_strength_is_lowered_only_in_an_element_long_for_its_crack() -> None:
    """The lowered strength makes the bond's softening length the element's over `RUNNING`, with the bond's energy and stiffness as
    they were; a bond tough enough for its elements keeps its law."""
    built = build_plies_model(repair_from_dict(BRITTLE)[0])
    law, own, lengths = built.model.law, built.built.law, repair_plies.pair_lengths(built.built)
    lines = np.diff(built.built.mesh.r_lines_m)
    assert lengths.min() >= lines.min() * (1 - 1e-9) and lengths.max() <= lines.max() * (1 + 1e-9)
    assert np.array_equal(law.shear_energy, np.full(len(law), own.shear_energy)) and np.array_equal(law.peel_energy, np.full(len(law), own.peel_energy))
    lamina, through = built.repair.parent_material.lamina, built.repair.parent_material.through
    for modulus, stiffness, strength, energy, whole in ((lamina.E2, law.peel_stiffness, law.peel_strength, law.peel_energy, own.peel_strength),
                                                        (through.G13, law.shear_stiffness, law.shear_strength, law.shear_energy, own.shear_strength)):
        lowered = strength < whole * (1 - 1e-12)
        assert lowered.any() and not lowered.all() and strength.max() == pytest.approx(whole, rel=1e-12)
        softens = softening_length(modulus, stiffness, strength, energy)
        assert softens[lowered] == pytest.approx(lengths[lowered] / repair_plies.RUNNING, rel=1e-9)
        assert np.all(softens >= lengths / repair_plies.RUNNING * (1 - 1e-9))
    assert build_plies_model(repair_from_dict(SMALL)[0]).strength_share.min() == 1.0


@pytest.mark.parametrize(("patch", "panel", "hole", "overlap", "tough", "held", "warns"), [
    ([0, 60, -60, 0], [0, 45, -45, 0, 0, -45, 45, 0], 4.5, 25.0, 1, "ends", True),  # breaks at the hole's edges, 2.29 mm out, not on the cut
    ([30, 0, 0, -30], [0, 90, 90, 0], 2.5, 45.0, 5, None, False),  # the panel lets go beside the patch's end, 46 mm out
])
def test_a_patch_that_breaks_at_the_holes_edge_warns_and_a_panel_that_fails_does_not(patch, panel, hole, overlap, tough, held, warns) -> None:
    """ADR-0141 amendment 17, two made-up strips on the run's own mesh and steps. The first read 2 % high with no warning."""
    case = small(parent={"layup": panel, "fibre_tension_energy": 81.5, "fibre_compression_energy": 106.3}, damage={"diameter": hole},
                 adhesive={"shear_strength": 60.0, "peel_strength": 80.0, "peel_energy": 5.0 * tough, "shear_energy": 20.0 * tough})
    case |= {"kind": "external", "patch": {"layup": patch, "overlap": overlap, "shape": "strip"}, "steps": {"count": 1, "length": overlap, "plies": 4},
             "panel": {"length": max(140.0, hole + 2 * overlap + 60), "width": hole + 2 * overlap + 20} | ({"held": held} if held else {})}
    answer = repair_plies.run_plies(repair_from_dict(case)[0])
    assert not (answer.held.fibre_tension[answer.built.built.mesh.cell[:, 0] == 0] > 0).any()  # neither has broken over the middle
    assert answer.patch_break is warns
    assert (PATCH_BREAK_WORDS in headline(plies_report(answer, "mm-MPa"))) is warns
