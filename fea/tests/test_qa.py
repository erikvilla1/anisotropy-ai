"""The quality checks of a coupon run and its verdict (ADR-0137): the setup items as checks, the second solver's comparison and the mesh
study, each with its layer, id, verdict and evidence, in the words a customer reads."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from anisotropy_fea import paths, qa
from anisotropy_fea.case_pages import record_rows
from anisotropy_fea.report import ComparisonRow, differing, differing_brief, differing_words
from anisotropy_fea.qa import (LAYERS, SETUP, VERDICTS, QAError, bend_check, bend_watch_check, check, hole_check, mesh_check, qa_record, run_checks,
                               run_verdict, watch_check, second_solver_check, setup_checks)

RECORD = paths.FEA / "checks" / "d3039-im7-8552" / "records" / "d3039-im7-8552-calculix.toml"  # a public check record
FORBIDDEN = ("CalculiX", "kernel", "engine", "record", "ADR-")  # what a customer never reads in a check's words (ADR-0091)


def item(id_: str, state: str, message: str = "fine") -> dict:
    return {"id": id_, "label": id_.title(), "state": state, "message": message, "rows": ["Width"], "requirements": []}


def test_each_setup_state_becomes_a_verdict_and_each_item_a_layer():
    states = {"units": "pass", "geometry": "warn", "material": "pending", "laminate": "fail", "load": "missing"}
    checks = setup_checks({"items": [item(k, v) for k, v in states.items()]})
    assert [c["verdict"] for c in checks] == ["pass", "warn", "warn", "block", "block"]
    assert [c["check"] for c in checks] == ["DATA-UNITS", "DATA-GEOMETRY", "DATA-MATERIAL", "DATA-LAMINATE", "DATA-LOAD"]
    assert checks[0]["evidence"] == {"state": "pass", "rows": ["Width"]} and checks[0]["label"] == "Units" and checks[0]["basis"] == "ADR-0002"
    assert all(layer in LAYERS for layer, _, _ in SETUP.values())
    assert setup_checks({"items": [item("something_new", "pass")]})[0]["check"] == "DATA-SOMETHING_NEW"  # a later item still has a row


def test_a_run_without_its_checklist_is_said_so_and_a_state_the_checklist_never_gives_is_refused():
    (only,) = setup_checks(None)
    assert only["verdict"] == "warn" and only["check"] == "DATA-SETUP"
    with pytest.raises(QAError, match="state 'maybe'"):
        setup_checks({"items": [item("units", "maybe")]})


def test_a_check_keeps_to_the_records_layers_and_verdicts():
    with pytest.raises(QAError, match="layer"):
        check("physics-ish", "X", "pass", "X", "")
    with pytest.raises(QAError, match="verdict"):
        check("data", "X", "fail", "X", "")
    assert set(VERDICTS) == {"pass", "warn", "block"}


def test_a_check_is_always_one_the_record_can_keep():
    long = check("data", "X", "warn", "L" * 5000, "M" * 9000, {"a": float("nan"), "b": [1.0, float("inf")], "c": {"d": -float("inf")}})
    assert len(long["label"]) == 4000 and len(long["message"]) == 4000 and long["message"].endswith("…")
    assert long["evidence"] == {"a": None, "b": [1.0, None], "c": {"d": None}}
    json.dumps(long, allow_nan=False)  # what the run writes and the database holds


def test_the_second_solver_check_counts_what_the_record_counts():
    result = second_solver_check(RECORD)
    _, rows, data = record_rows(RECORD)
    agree = sum(r.agrees for r in rows)
    assert result["evidence"]["agree"] == agree and result["evidence"]["compared"] == len(rows)
    assert result["evidence"]["tolerance"] == data["expected"]["tolerance"]
    assert result["verdict"] == ("pass" if agree == len(rows) else "warn") and result["check"] == "FEA-SECOND-SOLVER" and result["layer"] == "fea"
    reaction = result["evidence"]["reaction"]
    assert reaction["difference"] == pytest.approx((reaction["ours"] - reaction["second_solver"]) / abs(reaction["second_solver"]))


def test_no_second_solver_and_no_mesh_study_warn():
    assert second_solver_check(None)["verdict"] == "warn" and second_solver_check(Path("no-such.toml"))["verdict"] == "warn"
    assert mesh_check(None)["verdict"] == "warn"
    not_studied = mesh_check({"studied": False, "reason": "the study covers gripped in-plane coupons"})
    assert not_studied["verdict"] == "warn" and "gripped in-plane" in not_studied["message"]


def test_a_second_solver_that_did_not_finish_is_a_warning_that_says_why_whatever_record_is_on_disk():
    """ADR-0064 amendment 4: CalculiX failing leaves the result standing, with the check open; a record on disk is an earlier attempt's."""
    why = "it was stopped before it finished, most likely because this model needs more memory than its machine has"
    result = second_solver_check(RECORD, not_run=why)
    assert result["verdict"] == "warn" and result["check"] == "FEA-SECOND-SOLVER" and result["evidence"] == {"run": False, "why": why}
    assert result["message"].startswith(f"The second solver's check was not run: {why}. This result is not cross-checked")
    assert not any(re.search(rf"\b{word}\b", result["message"]) for word in FORBIDDEN) and result["basis"] == "ADR-0064"
    checks = run_checks(None, RECORD, {"studied": False, "reason": "a stand-in"}, why)
    assert checks[-2] == result and run_verdict(checks) == "needs engineer"


def hole(settled: bool) -> dict:
    """A study of the rows round an open-hole coupon's hole (ADR-0030 amendment 13), as `hole_study.settle` returns it."""
    series = [{"nodes": n, "rings": r, "elements": e, "factor": f, "growth": 1.0, "seconds": 4.0}
              for n, r, e, f in ((64, 12, 10556, 0.5040), (96, 18, 13052, 0.5017), (144, 27, 17516, 0.5008))]
    return {"applies": True, "solves": series, "series": series, "estimate": {"ratio": 0.4, "order": 2.3, "left": 0.0015 if settled else 0.009,
            "monotone": True}, "settled": settled, "mark": 0.005, "ratio": 1.5, "most": 40000, "at_the_limit": not settled,
            "rows": {"nodes": 144, "rings": 27, "elements": 17516, "growth": 1.04}}


def test_the_check_of_the_hole_says_how_its_ring_was_checked_and_warns_where_a_wider_ring_still_moved_the_answer():
    """ADR-0030 amendment 15: a settled answer is solved again on a ring twice as wide; the check says so, and warns where that ring
    still moved the answer past the mark, or could not be solved within the element limit."""
    def ringed(checks, used=2.0, settled=True):
        return {**hole(True), "settled": settled, "ring": {"built": 2.0, "used": used}, "ring_checks": checks}
    kept = hole_check(ringed([{"ring": 2.0, "wider": 4.0, "move": -0.0015, "held": True}]))
    assert kept["verdict"] == "pass" and kept["message"].endswith(
        "under 0.5 %. A refined ring of 4 hole radii, not 2, moved it 0.15 %.")
    assert kept["evidence"]["ring"] == {"built": 2.0, "used": 2.0, "checks": [{"ring": 2.0, "wider": 4.0, "move": -0.0015, "held": True}]}
    widened = hole_check(ringed([{"ring": 2.0, "wider": 4.0, "move": -0.011, "held": False}, {"ring": 4.0, "wider": 8.0, "move": -0.0009, "held": True}], 4.0))
    assert widened["verdict"] == "pass" and widened["message"].endswith(
        "under 0.5 %. Its refined ring was widened from 2 to 4 hole radii. A refined ring of 8 hole radii, not 4, moved it 0.09 %.")
    moved = hole_check(ringed([{"ring": 2.0, "wider": 4.0, "move": -0.011, "held": False}] * 2 + [{"ring": 8.0, "wider": 16.0, "move": -0.007, "held": False}], 8.0, False))
    assert moved["verdict"] == "warn" and "but a refined ring of 16 hole radii, not 8, still moved it 0.7 %, past 0.5 %." in moved["message"]
    unchecked = hole_check(ringed([{"ring": 2.0, "wider": 4.0, "held": None, "why": "the wider ring passes 40,000 elements"}], settled=False))
    assert unchecked["verdict"] == "warn" and "would pass the element limit (40,000 elements)" in unchecked["message"]
    plate = hole_check(ringed([{"ring": 5.0, "wider": None, "held": True, "why": "the ring reaches the plate's side"}], 5.0))
    assert plate["message"].endswith("Its refined ring reaches the plate's sides, so no wider ring could check it.")


def test_an_open_hole_coupons_rows_are_a_check_and_the_second_solver_says_it_compared_the_first_mesh():
    """ADR-0030 amendment 13: the answer is on the rows the study settled on, the second solver on the rows as built. The check of the
    hole's rows passes when the answer settled and warns when it did not; the second solver's check says which mesh it compared."""
    passed, warned = hole_check(hole(True)), hole_check(hole(False))
    assert passed["verdict"] == "pass" and passed["check"] == "FEA-HOLE-SETTLED" and passed["layer"] == "fea"
    assert passed["message"] == ("The mesh round the hole was refined until the answer settled: 3 meshes, from 64 to 144 nodes round the hole, "
                                 "the error left estimated at 0.15 %, under 0.5 %.")
    assert warned["verdict"] == "warn" and "did not settle within 0.5 %" in warned["message"] and "40,000 elements" in warned["message"]
    assert passed["evidence"]["series"][-1] == {"nodes": 144, "rings": 27, "elements": 17516, "factor": 0.5008}
    assert hole_check(None) is None and hole_check({"applies": False, "why": "no criterion"}) is None
    compared = second_solver_check(RECORD, hole=hole(True))
    plain = second_solver_check(RECORD)
    assert compared["verdict"] == plain["verdict"] and compared["message"].startswith(plain["message"])
    assert compared["message"].endswith("It compared the first mesh round the hole (64 nodes, 12 rings), not the finer one the answer is on "
                                        "(144 nodes, 27 rings); the study of the hole's rows judges that mesh.")
    assert compared["evidence"]["mesh"] == {"compared": {"nodes": 64, "rings": 12}, "answer": {"nodes": 144, "rings": 27}}
    same = {**hole(True), "rows": {"nodes": 64, "rings": 12, "elements": 10556, "growth": 1.1}}
    assert second_solver_check(RECORD, hole=same) == plain  # the answer on the rows as built: nothing to say
    checks = run_checks(None, RECORD, {"studied": False, "reason": "a stand-in"}, hole=hole(False))
    assert [c["check"] for c in checks[-3:]] == ["FEA-SECOND-SOLVER", "FEA-MESH-CONVERGED", "FEA-HOLE-SETTLED"]
    assert [c["check"] for c in run_checks(None, RECORD, None)][-1] == "FEA-MESH-CONVERGED"
    for found in (passed, warned, compared):
        assert not any(re.search(rf"\b{word}\b", found["message"]) for word in FORBIDDEN)


def test_with_no_criterion_the_check_of_the_holes_rows_says_the_peak_stress_at_the_hole_settled_not_the_answer():
    """ADR-0030 amendment 14: with no criterion the study settles the peak stress at the hole, and the check names what settled."""
    peak = {**hole(True), "on": "peak"}
    passed, warned = hole_check(peak), hole_check({**hole(False), "on": "peak"})
    assert passed["verdict"] == "pass" and passed["evidence"]["on"] == "peak" and hole_check(hole(True))["evidence"]["on"] == "factor"
    assert passed["message"].startswith("The mesh round the hole was refined until the peak stress at the hole settled: 3 meshes")
    assert warned["verdict"] == "warn" and "and the peak stress at the hole did not settle within 0.5 %" in warned["message"]
    assert "answer" not in passed["message"] + warned["message"]


def window(estimate: float | None, step: float, nodes: int = 64) -> dict:
    """One window of `hole_study.watch`: three meshes in a row from `nodes` round the hole, and the next."""
    return {"meshes": [{"nodes": nodes, "rings": 12}, {"nodes": nodes * 3 // 2, "rings": 18}, {"nodes": nodes * 9 // 4, "rings": 27}],
            "next": {"nodes": nodes * 27 // 8, "rings": 40}, "estimate": estimate, "step": step, "one_way": True,
            "covered": None if estimate is None else estimate >= step}


def test_the_settle_rule_is_watched_on_a_run_with_four_meshes_or_more():
    """ADR-0030 amendment 13: the factor of safety is measured on the amendment's coupons, not derived, so a run whose study refined the
    hole's rows four times or more records each estimate three meshes in a row made against the step the next mesh made."""
    assert watch_check(hole(True)) is None and watch_check(None) is None  # three meshes: nothing to watch
    covered = watch_check({**hole(True), "safety": 1.5, "watch": [window(0.0231, 0.00654)]})
    assert covered["check"] == "FEA-HOLE-WATCH" and covered["verdict"] == "pass" and covered["layer"] == "fea"
    assert covered["message"] == ("Each estimate three meshes in a row made of the error left covered the step the next mesh made: "
                                  "2.3 % against 0.65 % (from 64 nodes round the hole).")
    assert covered["evidence"]["covered"] and covered["evidence"]["safety"] == 1.5
    assert covered["evidence"]["windows"] == [{"nodes": [64, 96, 144, 216], "estimate": 0.0231, "step": 0.00654, "one_way": True, "covered": True}]
    # a long series from a few nodes round the hole still keeps its evidence to a check's few values (the record refuses over 4,000)
    long = watch_check({**hole(True), "watch": [window(0.1 / k, 0.01 / k, 8 * k) for k in range(1, 11)]})
    assert len(json.dumps(long["evidence"])) < 2000
    short = watch_check({**hole(True), "watch": [window(0.0231, 0.00654), window(0.004, 0.006, 96)]})
    assert short["verdict"] == "warn" and "fell short on this laminate" in short["message"] and "0.4 % against 0.6 % (from 96" in short["message"]
    none = watch_check({**hole(True), "watch": [window(None, 0.001)]})
    assert none["verdict"] == "pass" and "none made an estimate" in none["message"]
    checks = run_checks(None, RECORD, {"studied": False, "reason": "a stand-in"}, hole={**hole(True), "watch": [window(0.0231, 0.00654)]})
    assert [c["check"] for c in checks[-2:]] == ["FEA-HOLE-SETTLED", "FEA-HOLE-WATCH"]
    for found in (covered, short, none):
        assert not any(re.search(rf"\b{word}\b", found["message"]) for word in FORBIDDEN)


def bend(settled: bool, on: str = "factor", how: str = "deflection") -> dict:
    """A study of a bending coupon's mesh (ADR-0030 amendment 16), as `bend_study.settle` returns it."""
    series = [{"size": s, "nx": n, "y_seeds": y, "rows": sum(y), "elements": n * sum(y), "factor": f, "bend": how, "bend_value": b, "seconds": 0.2}
              for s, n, y, f, b in ((1.25e-3, 8, [8, 16, 16, 8], 4.3949, 0.76345), (0.833e-3, 12, [12, 24, 24, 12], 4.3922, 0.76390),
                                    (0.556e-3, 18, [18, 36, 36, 18], 4.3910, 0.76410))]
    mesh = {key: series[-1][key] for key in ("size", "nx", "y_seeds", "rows", "elements")}
    return {"applies": True, "on": on, "bend": how, "solves": series, "series": series, "settled": settled, "left": 0.00074 if settled else 0.009,
            "mark": 0.005, "ratio": 1.5, "most": 40000, "at_the_limit": not settled, "watch": [], "partitions": [0.01, 0.03, 0.05], "mesh": mesh,
            "first": {key: series[0][key] for key in ("size", "nx", "y_seeds", "rows", "elements")}}


def test_a_bending_coupons_mesh_is_a_check_and_the_second_solver_and_mesh_checks_say_which_mesh_they_judge():
    """ADR-0030 amendment 16: the answer is on the mesh the study settled on, the second solver on the mesh as built. The check of the
    strip's mesh passes when the answer and the deflection settled and warns when they did not; the second solver's check says which mesh
    it compared; the mesh check, which the table of quantities does not run on a bending coupon, follows the study."""
    passed, warned = bend_check(bend(True)), bend_check(bend(False))
    assert passed["verdict"] == "pass" and passed["check"] == "FEA-BEND-SETTLED" and passed["layer"] == "fea"
    assert passed["message"] == ("The mesh was refined until the answer and the deflection under the loading nose settled: 3 meshes, from 384 "
                                 "to 1944 elements, the error left estimated at 0.074 %, under 0.5 %.")
    assert warned["verdict"] == "warn" and "did not both settle within 0.5 %" in warned["message"] and "40,000 elements" in warned["message"]
    assert "the force the loading nose carries" in bend_check(bend(True, how="force"))["message"]
    assert bend_check(bend(True, on="peak"))["message"].startswith("The mesh was refined until the largest sigma_1 on the loading nose's line")
    assert bend_check(None) is None and bend_check({"applies": False, "why": "not a bending coupon"}) is None
    compared = second_solver_check(RECORD, bend=bend(True))
    plain = second_solver_check(RECORD)
    assert compared["message"] == plain["message"] + (" It compared the first mesh (384 elements), not the finer one the answer is on (1944 "
                                                      "elements); the study of the mesh judges that one.")
    assert compared["evidence"]["mesh"] == {"compared": {"elements": 384}, "answer": {"elements": 1944}}
    assert second_solver_check(RECORD, bend={**bend(True), "mesh": bend(True)["first"]}) == plain  # settled where it began
    assert mesh_check(None, bend(True))["verdict"] == "pass" and mesh_check(None, bend(False))["verdict"] == "warn"
    assert mesh_check({"studied": False, "reason": "gripped in-plane coupons only"}, bend(True))["evidence"]["bend_study"] is True
    checks = run_checks(None, RECORD, {"studied": False, "reason": "a stand-in"}, bend=bend(True))
    assert [c["check"] for c in checks[-3:]] == ["FEA-SECOND-SOLVER", "FEA-MESH-CONVERGED", "FEA-BEND-SETTLED"]
    watched = {**bend(True), "watch": [{"quantity": "answer", "meshes": [384, 864, 1944], "next": 4374, "estimate": 0.0024, "step": 0.0025,
                                        "one_way": True, "covered": False}]}
    short = bend_watch_check(watched)
    assert short["check"] == "FEA-BEND-WATCH" and short["verdict"] == "warn" and "answer: 0.24 % against 0.25 % (from 384 elements)" in short["message"]
    assert bend_watch_check(bend(True)) is None
    for found in (passed, warned, compared, short):
        assert not any(re.search(rf"\b{word}\b", found["message"]) for word in FORBIDDEN)


def test_the_mesh_check_passes_only_when_every_quantity_settled():
    settled = {"reaction": True, "gauge_strain": True, "plies": True, "peaks": True, "fpf": True, "fpf_gauge": True}
    assert mesh_check({"studied": True, "settled": settled, "settled_below": 0.01})["verdict"] == "pass"
    moving = mesh_check({"studied": True, "settled": {**settled, "peaks": False}, "settled_below": 0.01})
    assert moving["verdict"] == "warn" and "peak fibre stresses" in moving["message"] and "1 %" in moving["message"]
    assert moving["evidence"]["settled"]["peaks"] is False
    assert mesh_check({"studied": True, "settled": {}, "settled_below": 0.01})["verdict"] == "warn"
    # an open-hole coupon's own groups are named in words (ADR-0068 amendment 1)
    hole = mesh_check({"studied": True, "settled": {**settled, "hole_kt": True, "hole_edge": True, "hole_across": False}, "settled_below": 0.01})
    assert hole["verdict"] == "warn" and hole["message"].endswith("the stress across the width beside the hole.")


def test_the_verdict_follows_from_the_checks_alone():
    ok = check("data", "A", "pass", "A", "")
    assert run_verdict([]) == "unchecked" and run_verdict([ok]) == "ready"
    assert run_verdict([ok, check("fea", "B", "warn", "B", "")]) == "needs engineer"
    assert run_verdict([ok, check("fea", "B", "warn", "B", ""), check("data", "C", "block", "C", "")]) == "blocked"


def test_a_runs_record_holds_its_checks_counts_and_verdict_in_a_customers_words():
    checklist = {"items": [item(k, "pass") for k in SETUP]}
    study = {"studied": True, "settled": {"reaction": True}, "settled_below": 0.01}
    record = qa_record(run_checks(checklist, RECORD, study))
    assert len(record["checks"]) == len(SETUP) + 2 and sum(record["counts"].values()) == len(record["checks"])
    assert record["verdict"] == run_verdict(record["checks"]) and record["version"] == 1
    for c in record["checks"][-2:]:  # the words this module writes; the setup items' words are the checklist's own
        assert not any(term in c["message"] or term in c["label"] for term in FORBIDDEN), c


def row(group: str, name: str, component: int, reference: float, kernel: float, allowed: float, ply: int | None = None) -> ComparisonRow:
    key = f"{group}[{name}]" + (f"[{ply}]" if ply is not None else "") + f"[{component}]"
    return ComparisonRow(key, group, name, ply, component, reference, kernel, allowed)


def test_the_values_that_differ_are_named_with_their_size_against_the_largest_compared_beside_them():
    # the B02 benchmark's 50/40/10 laminate: the second solver finds a 6.9 microstrain shear the balanced laminate does not have, beside
    # 7280 microstrain along the coupon; every other value agrees
    rows = [row("strain", "Coupon-1.739", 1, 7.2794e-3, 7.2801e-3, 2e-4), row("strain", "Coupon-1.739", 2, -6.874e-6, 0.0135e-6, 4.37e-6)]
    rows += [row("ply_strain_local", "Coupon-1.739", 2, 6.875e-6 * (-1) ** p, -0.0135e-6 * (-1) ** p, 6.26e-6, ply=p) for p in (1, 3)]
    rows += [row("ply_strain_local", "Coupon-1.739", 0, 1.0429e-2, 1.0430e-2, 3e-4, ply=2)]
    rows += [row("ply_stress_local", "Coupon-1.739", 0, 1151.40, 1151.50, 34.5, ply=1), row("rf", "Grip-Top", 1, 61382.7, 61515.8, 1841.5)]
    (only,) = differing(rows)
    assert (only.quantity, only.name, only.count, only.plies) == ("shear strain", "Coupon-1.739", 3, (1, 3))
    assert only.of_largest == pytest.approx(6.8875e-6 / 7.2801e-3)  # against the laminate strain's largest, the larger of its group and the plies'
    words = differing_words(rows, "mm-MPa")
    assert words == ("The 3 that differ are one quantity: the shear strain at element 739 (2 plies and the laminate), the second solver's "
                     "-6.875 against our 0.0135 microstrain at most, 0.095 % of the largest value compared beside it.")
    assert differing_words([r for r in rows if r.agrees], "mm-MPa") == ""
    # two quantities in two places, a stress converted to the fields' units
    rows.append(row("ply_stress_local", "Coupon-1.12", 1, 5.2, 4.1, 0.69, ply=4))
    words = differing_words(rows, "mm-MPa", "m-Pa")
    assert words.startswith("The 4 that differ are 2 quantities: the shear strain at element 739") and "; the stress across the fibres at element 12 (1 ply), " \
        "the second solver's 5.2e+06 against our 4.1e+06 Pa at most" in words


def test_a_shells_differing_faces_are_counted_in_their_plies_not_called_the_laminate():
    # a thick plate's second solver (a brick per element and ply) differs on the fibre stress of every face but one at its centre element
    rows = [ComparisonRow(f"ply_stress_local[Coupon-1.2017][{p}:{face}][0]", "ply_stress_local", "Coupon-1.2017", p, 0,
                          -0.0087 * (-1) ** (face == "top") * (p - 2.5), -0.0092 * (-1) ** (face == "top") * (p - 2.5), 1e-5, face)
            for p in (1, 2, 3, 4) for face in ("bottom", "top")]
    rows[0] = ComparisonRow(rows[0].key, rows[0].group, rows[0].name, 1, 0, rows[0].kernel, rows[0].kernel, 1e-5, "bottom")
    (only,) = differing(rows)
    assert (only.count, only.plies, only.laminate) == (7, (1, 2, 3, 4), False)
    assert "the stress along the fibres at element 2017 (7 values in 4 plies), the second solver's" in differing_words(rows, "mm-MPa")


def test_a_customer_reads_which_values_differ_and_their_share_of_the_largest_without_counts_or_raw_values():
    # the founder, 2026-12-02: "Name the values in the warning" (ADR-0137 amendment 1); no counts (ADR-0111 amendment 2)
    rows = [row("strain", "Coupon-1.739", 1, 7.2794e-3, 7.2801e-3, 2e-4), row("strain", "Coupon-1.739", 2, -6.874e-6, 0.0135e-6, 4.37e-6)]
    rows += [row("ply_strain_local", "Coupon-1.739", 2, 6.875e-6 * (-1) ** p, -0.0135e-6 * (-1) ** p, 6.26e-6, ply=p) for p in (1, 3)]
    rows += [row("ply_strain_local", "Coupon-1.739", 0, 1.0429e-2, 1.0430e-2, 3e-4, ply=2), row("rf", "Grip-Top", 1, 61382.7, 61515.8, 1841.5)]
    assert differing_brief(rows) == "the shear strain at element 739, at most 0.095 % of the largest strain compared"
    assert differing_brief([r for r in rows if r.agrees]) == ""
    rows += [row("ply_stress_local", "Coupon-1.12", 1, 5.2, 4.1, 0.69, ply=4), row("rf", "Grip-Bottom", 1, -59000.0, -61515.8, 1770.0)]
    words = differing_brief(rows)
    assert words == ("the shear strain at element 739, at most 0.095 % of the largest strain compared; the stress across the fibres at element 12, "
                     "at most 21 % of the largest stress compared; the reaction along y at Grip-Bottom, at most 4.1 % of the largest reaction compared")
    assert not re.search(r"\b\d+ of \d+\b|microstrain|\bMPa\b|\bN\b", words)


def test_a_warning_from_the_second_solver_names_the_values_that_differ_in_a_customers_words(tmp_path, monkeypatch):
    rows = [row("strain", "Coupon-1.739", 1, 7.2794e-3, 7.2801e-3, 2e-4), row("strain", "Coupon-1.739", 2, -6.874e-6, 0.0135e-6, 4.37e-6),
            row("rf", "Grip-Top", 1, 61382.7, 61515.8, 1841.5)]
    record = tmp_path / "coupon-calculix.toml"
    record.write_text("")  # only its presence is read; the rows come from the stand-in below
    monkeypatch.setattr(qa, "record_rows", lambda path: ([], rows, {"units": "mm-MPa", "expected": {"tolerance": 0.03, "floor": 0.02}}))
    result = qa.second_solver_check(record)
    assert result["verdict"] == "warn" and result["evidence"]["agree"] == 2 and result["evidence"]["compared"] == 3
    assert result["message"] == ("2 of 3 compared values agree with the second solver within 3 %. The 1 that differ are one quantity: the shear "
                                 "strain at element 739, the second solver's -6.874 against our 0.0135 microstrain at most, 0.095 % of the largest "
                                 "value compared beside it. An engineer should look at them before this result is used.")
    (entry,) = result["evidence"]["differs"]
    assert entry["quantity"] == "shear strain" and entry["where"] == "Coupon-1.739" and entry["of_largest"] == pytest.approx(6.8875e-6 / 7.2801e-3)
    assert not any(re.search(rf"\b{word}\b", result["message"]) for word in FORBIDDEN)  # "engineer" is a customer's word; "engine" is not
    json.dumps(result, allow_nan=False)
