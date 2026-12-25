"""The formula of a bonded joint in letters (ADR-0184 amendment 38): values put in the letters of the formula an engineer is shown give what the
solver answers for the same joint, for a lap, a doubler, a joint with an adherend on each face, a shear load, a temperature change and transverse
shear; the anchor, which the solver has no joint for, satisfies its own equation and ends. Every joint here is our own."""

import math
import re

import pytest

from anisotropy_engine.joint import MissingValues, describe_joint, joint_from_dict, joint_report
from anisotropy_engine.joint_formula import SYMBOLS, adherend_shear_effect, joint_formula, symbol, symbol_in

ALL = {"load": "Nx", "half_length": "c", "load_in.modulus": "E1", "load_in.thickness": "t1", "load_out.modulus": "E2", "load_out.thickness": "t2",
       "adhesive.shear_modulus": "Ga", "adhesive.thickness": "ta"}
VALUES = {"N_{x}": 220.0, "c": 14.0, "E_{1}": 72000.0, "t_{1}": 2.4, "E_{2}": 110000.0, "t_{2}": 1.1, "G_{a}": 900.0, "t_{a}": 0.25}


def worked(formula: dict, x: float, given: dict[str, float] = VALUES) -> dict[str, float]:
    """The trees the formulas are written from, worked at x: λ from its own formula, then what is defined beside it."""
    trees, known = formula["trees"], dict(given)
    if "k" in trees["extra"]:
        known["k"] = trees["extra"]["k"].value(known)
    known[r"\lambda"] = math.sqrt(trees["lambda_squared"].value(known))
    known |= {name: ex.value(known) for name, ex in trees["extra"].items() if name != "k"}
    known["x"] = x
    known[trees["force"].tex] = trees["load_out"].value(known)
    return {"load_out": known[trees["force"].tex], "load_in": trees["load_in"].value(known), "shear": trees["shear"].value(known), "peak": trees["peak"].value(known)}


def table(places: list[float], **changed) -> dict:
    return {"units": "mm-MPa", "adherends": {"load_in": {"modulus": 72000}, "load_out": {"modulus": 110000}}, "steps": [{"length": 28, "load_in_thickness": 2.4, "load_out_thickness": 1.1}],
            "adhesives": [{"shear_modulus": 900, "thickness": 0.25}], "applied": {"load": 220}, "stations": {"at": [{"x": x} for x in places]}, **changed}


PLACES = [0.0, 3.0, 11.0, 14.0, 25.0, 28.0]


@pytest.mark.parametrize("name, options, letters, joint", [
    ("lap", {}, {}, {}),
    ("lap", {}, {"load_out.modulus": "E1", "load_out.thickness": "t1"}, {"adherends": {"load_in": {"modulus": 72000}, "load_out": {"modulus": 72000}}, "steps": [{"length": 28, "load_in_thickness": 2.4, "load_out_thickness": 2.4}]}),
    ("lap", {}, {"load_out.modulus": "E1"}, {"adherends": {"load_in": {"modulus": 72000}, "load_out": {"modulus": 72000}}}),
    ("doubler", {}, {}, {"doubler": "load_out"}),
    ("doubler", {}, {"load_out.thickness": "t1"}, {"doubler": "load_out", "steps": [{"length": 28, "load_in_thickness": 2.4, "load_out_thickness": 2.4}]}),
    ("lap", {"middle": "load_in"}, {}, {"middle": "load_in"}),
    ("lap", {"middle": "load_out"}, {}, {"middle": "load_out"}),
    ("doubler", {"middle": "load_in"}, {}, {"doubler": "load_out", "middle": "load_in"})])
def test_values_put_in_the_letters_give_what_the_solver_answers(name, options, letters, joint):
    formula = joint_formula(name, ALL | letters, **options)
    report = joint_report(joint_from_dict(table(PLACES, **joint)))
    state = report["adhesives"][0]["at_load"]
    bonds = 2 if options.get("middle") else 1  # the report's loads are the whole joint's, the formula's one bond's
    for x, place in zip(PLACES, state["places"], strict=True):
        got = worked(formula, x - 14)
        assert got["shear"] == pytest.approx(place["shear"], rel=1e-9, abs=1e-9)
        assert got["load_out"] * bonds == pytest.approx(place["load_out_force"], rel=1e-9, abs=1e-6)
        assert got["load_in"] * bonds == pytest.approx(place["load_in_force"], rel=1e-9, abs=1e-6)
    if name == "doubler" or "load_out.thickness" in letters:  # an unlike lap's largest is at the end its two stiffnesses say, tested below
        assert got["peak"] == pytest.approx(abs(state["peak_shear"]["value"]), rel=1e-9)


def test_an_unlike_laps_two_ends_are_given_and_the_larger_is_said_by_the_adherends_stiffness():
    formula = joint_formula("lap", ALL)
    known = dict(VALUES)
    known[r"\lambda"] = math.sqrt(formula["trees"]["lambda_squared"].value(known))
    known |= {name: ex.value(known) for name, ex in formula["trees"]["extra"].items()}
    start, end = (ex.value(known) for ex in formula["trees"]["ends"].values())
    state = joint_report(joint_from_dict(table([0.0, 28.0])))["adhesives"][0]["at_load"]
    assert [start, end] == pytest.approx([place["shear"] for place in state["places"]])
    assert end > start and 110000 * 1.1 < 72000 * 2.4, "the load-in adherend is the stiffer, so the far end works the hardest"
    assert "$x = -c$, where the load comes in, when $E_{2}\\,t_{2} > E_{1}\\,t_{1}$, and at $x = c$ when it is smaller" in formula["peak"]
    assert not any(result["label"].startswith("Largest") for result in formula["results"])


def test_the_other_axis_the_other_end_and_a_whole_length_are_the_same_joint():
    turned = joint_formula("lap", ALL | {"length": "L"} | {"half_length": ""}, origin="start")
    plain = joint_formula("lap", ALL)
    for x in PLACES:
        assert worked(turned, x, VALUES | {"L": 28.0}) == pytest.approx(worked(plain, x - 14))
    back = joint_formula("lap", ALL, load_at="end")
    for x in PLACES:
        there, here = worked(back, 14 - x), worked(plain, x - 14)
        assert there["load_out"] == pytest.approx(here["load_out"]) and there["shear"] == pytest.approx(-here["shear"])
    twice = joint_formula("doubler", ALL | {"length": "2c", "half_length": ""}, origin="start")
    assert worked(twice, 3.0) == pytest.approx(worked(joint_formula("doubler", ALL), 3.0 - 14))


def test_a_shear_load_a_temperature_change_and_transverse_shear_are_the_solvers():
    sheared = joint_report(joint_from_dict(table(PLACES, adherends={"load_in": {"shear_modulus": 27000}, "load_out": {"shear_modulus": 41000}}, applied={"shear": 60})))["adhesives"][0]["at_load"]
    formula = joint_formula("lap", ALL | {"load": "Nxy", "load_in.modulus": "G1", "load_out.modulus": "G2"}, loading="shear")
    given = VALUES | {"N_{xy}": 60.0, "G_{1}": 27000.0, "G_{2}": 41000.0}
    assert max(abs(worked(formula, x - 14, given)["shear"]) for x in (0.0, 28.0)) == pytest.approx(abs(sheared["peak_shear"]["value"]), rel=1e-9)
    warm = {"adherends": {"load_in": {"modulus": 72000, "thermal_expansion": 23e-6}, "load_out": {"modulus": 110000, "thermal_expansion": 9e-6}}, "temperature": {"change": -120}}
    for name, more in (("lap", {}), ("doubler", {"doubler": "load_out"})):
        state = joint_report(joint_from_dict(table(PLACES, **warm, **more)))["adhesives"][0]["at_load"]
        formula = joint_formula(name, ALL | {"temperature_change": "ΔT", "load_in.expansion": "α1", "load_out.expansion": "α2"})
        given = VALUES | {r"\Delta T": -120.0, r"\alpha_{1}": 23e-6, r"\alpha_{2}": 9e-6}
        for x, place in zip(PLACES, state["places"], strict=True):
            got = worked(formula, x - 14, given)
            assert (got["shear"], got["load_out"], got["load_in"]) == (pytest.approx(place["shear"], abs=1e-9), pytest.approx(place["load_out_force"], abs=1e-6), pytest.approx(place["load_in_force"], abs=1e-6))
    thick = table(PLACES, adherends={"load_in": {"modulus": 72000, "transverse_shear_modulus": 4100}, "load_out": {"modulus": 110000, "transverse_shear_modulus": 3300}})
    state = joint_report(joint_from_dict(thick))["adhesives"][0]["at_load"]
    formula = joint_formula("lap", ALL | {"load_in.transverse_modulus": "G13", "load_out.transverse_modulus": "G23"})
    for x, place in zip(PLACES, state["places"], strict=True):
        assert worked(formula, x - 14, VALUES | {"G_{13}": 4100.0, "G_{23}": 3300.0})["shear"] == pytest.approx(place["shear"], rel=1e-9)


@pytest.mark.parametrize("load_at", ["start", "end"])
def test_an_anchor_satisfies_its_own_equation_and_its_ends(load_at):
    formula, h = joint_formula("anchor", ALL, load_at=load_at), 1e-3
    at = lambda x: worked(formula, x)  # noqa: E731
    pulled, free = (-14.0, 14.0) if load_at == "start" else (14.0, -14.0)
    assert (at(pulled)["load_out"], at(pulled)["load_in"]) == (pytest.approx(-220), pytest.approx(220)) and at(free)["load_out"] == pytest.approx(0, abs=1e-9)
    squared = VALUES["G_{a}"] / VALUES["t_{a}"] * (1 / (72000 * 2.4) + 1 / (110000 * 1.1))
    for x in (-9.0, 0.0, 6.0):
        assert (at(x + h)["load_out"] - 2 * at(x)["load_out"] + at(x - h)["load_out"]) / h**2 == pytest.approx(squared * at(x)["load_out"], rel=1e-4)
        assert (at(x + h)["load_out"] - at(x - h)["load_out"]) / (2 * h) == pytest.approx(at(x)["shear"], rel=1e-6)
    assert at(0)["peak"] == pytest.approx(abs(at(pulled)["shear"])) and abs(at(free)["shear"]) < abs(at(0)["shear"]) < at(0)["peak"]


def test_a_formula_has_the_statements_letters_and_says_which_are_ours():
    formula = joint_formula("doubler", {"load_in.thickness": "t", "load_out.thickness": "t", "load": "Nx", "load_out.force": "No", "adhesive.shear_modulus": "G_a", "adhesive.thickness": "t_a"},
                            {"load_in": "the panel"}, alike="modulus")
    assert formula["results"][0] == {"label": "Load in the doubler", "latex": [r"N_{o}(x) = \tfrac{N_{x}}{2}\,\left(1 - \frac{\cosh{\lambda x}}{\cosh{\lambda c}}\right)"]}
    assert r"\lambda^2 = \frac{2\,G_{a}}{E\,t\,t_{a}}" in formula["results"][-1]["latex"]
    ours = {row["latex"]: row["what"] for row in formula["given"] if row["ours"]}
    assert ours["E"] == "each adherend's modulus" and ours["c"] == "half the bond's length" and "t" not in ours
    assert [row["latex"] for row in formula["given"]].count("t") == 1
    text = " ".join([formula["lead"], formula["peak"], formula["why"], *formula["notes"], *(step["text"] for step in formula["steps"])])
    assert "the panel" in text and "load-in" not in text and not re.search(r"\d", text.replace("x = 0", ""))


LETTERS = [  # (load, half length, moduli, thicknesses, adhesive's modulus and thickness), each with a letter our usual ones would also be
    ("Np", "L", ("Ep", "Er"), ("tp", "tr"), ("Ga", "ta")), ("Nr", "c", ("Ep", "Er"), ("tp", "tr"), ("Ga", "ta")), ("N1", "a", ("E1", "E2"), ("t1", "t2"), ("G", "h")),
    ("P", "l", ("Ex", "Ey"), ("tx", "ty"), ("Gc", "tc")), ("Fp", "N", ("Ep", "Er"), ("hp", "hr"), ("μ", "η")), ("Ni", "x", ("E", "Y"), ("t", "h"), ("k", "s")),
    ("No", "λ", ("Ei", "Eo"), ("ti", "to"), ("Ga", "ta"))]


@pytest.mark.parametrize("ends, options", [("lap", {}), ("doubler", {}), ("doubler", {"middle": "load_in"}), ("anchor", {})])
@pytest.mark.parametrize("letters", LETTERS, ids=lambda one: one[0])
def test_no_letter_stands_for_two_things_whatever_letters_the_statement_uses(ends, options, letters):
    """The load on a plate p is often N_p, which is also what the load the plate carries would be called: the load carried then has another letter."""
    load, half, (e1, e2), (t1, t2), (g, t) = letters
    stated = dict(zip(ALL, (load, half, e1, t1, e2, t2, g, t), strict=True))
    formula, plain = joint_formula(ends, stated, **options), joint_formula(ends, ALL, **options)
    shown = [row["latex"] for row in formula["given"]]
    assert len(set(shown)) == len(shown) and not set(shown) & {"x", r"\lambda"} - {symbol(half).latex()}
    here, slope = (re.search(pattern, formula["results"][n]["latex"][0])[1] for pattern, n in ((r"\((.+?)\) = ", 2), (r"^(.+?)\^2 = ", -1)))
    assert here not in shown and slope not in shown
    values = {symbol(stated[key]).tex: VALUES[symbol(letter).tex] for key, letter in ALL.items()}
    values[slope] = math.sqrt(formula["trees"]["lambda_squared"].value(values))
    for x in (-9.0, 2.0):
        known = values | {here: x}
        known |= {name: ex.value(known) for name, ex in formula["trees"]["extra"].items()}
        known[formula["trees"]["force"].tex] = formula["trees"]["load_out"].value(known)
        there = worked(plain, x)
        assert {part: formula["trees"][part].value(known) for part in ("load_in", "load_out", "shear", "peak")} == pytest.approx(there)


def test_a_letter_of_ours_is_none_the_statement_writes_and_one_letter_is_never_stated_as_two_things():
    formula = joint_formula("lap", {"load": "Nx"}, taken="A joint of width c carries Nx; its bolts have a pitch t_a. Find its shear stress tau_a along x.")
    ours = {row["what"]: row["latex"] for row in formula["given"] if row["ours"]}
    assert (ours["half the bond's length"], ours["the adhesive's thickness"], ours["the adhesive's shear stress"]) == ("h", "t_{adh}", r"\tau_{a}")
    with pytest.raises(ValueError, match="a letter stands for one"):
        joint_formula("lap", {"load_in.thickness": "t", "adhesive.thickness": "t"})
    whole = joint_formula("lap", ALL | {"load_in.force": "Nx"})  # the whole load, stated again as what one adherend carries
    assert whole["results"][1]["latex"][0].startswith("N_{1}(x) = ")


def test_a_joint_with_a_part_on_each_face_says_whose_load_is_given_and_several_parts_are_said_as_several():
    formula = joint_formula("anchor", ALL, {"load_in": "the central bar", "load_out": "two straps on its faces"}, middle="load_in")
    assert [result["label"] for result in formula["results"][:2]] == ["Load in the two straps on its faces, on one face", "Load in half of the central bar"]
    text = " ".join([formula["lead"], formula["peak"], formula["why"], *(step["text"] for step in formula["steps"]), *(row["what"] for row in formula["given"])])
    assert "the two straps on its faces are held" in text and "the two straps on its faces gain over" in text and "the two straps on its faces' thickness" in text
    single = joint_formula("doubler", ALL, {"load_in": "the truss", "load_out": "the patch"})
    assert "The patch ends at both ends of the bond, so it carries nothing there, and the truss carries" in " ".join(step["text"] for step in single["steps"])


def test_letters_are_read_as_they_are_written_and_nothing_else_is():
    assert [symbol(w).latex() for w in ("Eo", "E_o", "E_{o}", "tau_a", "τa", "2t", "ΔT", "Delta T", "ℓ", "Gxyo")] == \
        ["E_{o}", "E_{o}", "E_{o}", r"\tau_{a}", r"\tau_{a}", "2t", r"\Delta T", r"\Delta T", r"\ell", "G_{xyo}"]
    for wrong in ("10 Msi", r"\input{x}", "E+t", "", "the modulus"):
        with pytest.raises(ValueError):
            symbol(wrong)
    sentence = "Adherends of moduli E_o and Ei, thickness to and t_i, over a length 2c; find tau_a for a change ΔT."
    assert all(symbol_in(w, sentence) for w in ("Eo", "E_i", "to", "ti", "c", "2c", "τa", "ΔT")) and not any(symbol_in(w, sentence) for w in ("Ga", "E", "t", "Nx"))
    with pytest.raises(ValueError, match="not a letter a formula takes"):
        joint_formula("lap", {"width": "w"})
    with pytest.raises(ValueError, match="ends is one of"):
        joint_formula("scarf")
    with pytest.raises(ValueError, match="temperature change"):
        joint_formula("anchor", {"temperature_change": "ΔT"})
    assert set(ALL) <= set(SYMBOLS)


# ------------------------------------------------------------------------- what the adherends' shear does, with values missing (amendment 41)

SHEARING = {"units": "mm-MPa", "adherends": {"load_in": {"transverse_shear_modulus": 3900, "name": "skin"}, "load_out": {"transverse_shear_modulus": 5200}},
            "steps": [{"load_in_thickness": 3.2, "load_out_thickness": 1.8}], "adhesives": [{"shear_modulus": 820, "thickness": 0.18}]}


@pytest.mark.parametrize("more", [{}, {"middle": "load_in"}, {"middle": "load_out"}, {"doubler": "load_out"}, {"doubler": "load_out", "middle": "load_in"}, {"transverse": {"share": 0.5}}])
@pytest.mark.parametrize("moduli", [(70000, 70000), (130000, 21000)])
def test_the_ratio_a_long_bond_gives_is_the_solvers_for_any_modulus_load_and_length(more, moduli):
    told = adherend_shear_effect(SHEARING | more)
    whole = SHEARING | more | {"adherends": {side: row | {"modulus": modulus} for (side, row), modulus in zip(SHEARING["adherends"].items(), moduli, strict=True)},
                               "steps": [SHEARING["steps"][0] | {"length": 160}], "applied": {"load": 310}}
    solved = joint_report(joint_from_dict(whole))["adhesives"][0]["transverse"]
    assert told["ratio"] == pytest.approx(solved["with"]["ratio"], rel=1e-6)
    assert f"{solved['with']['ratio']:.4g}" in told["lead"] and f"{solved['other']['ratio']:.4g}" in told["why"]
    assert f"a factor of {1 / told['ratio']:.4g}, or {100 * (1 - told['ratio']):.3g} % lower" in told["lead"]


def test_a_bond_five_times_its_transfer_length_is_long_and_a_shorter_one_gains_less():
    adherends = {side: row | {"modulus": 70000} for side, row in SHEARING["adherends"].items()}
    transfer = math.sqrt((0.18 / 820 + (3.2 / 3900 + 1.8 / 5200) / 3) / (1 / (70000 * 3.2) + 1 / (70000 * 1.8)))  # 1/λ with that shear

    def solved(length: float) -> float:
        whole = SHEARING | {"adherends": adherends, "steps": [SHEARING["steps"][0] | {"length": length}], "applied": {"load": 310}}
        return joint_report(joint_from_dict(whole))["adhesives"][0]["transverse"]["with"]["ratio"]
    ratio = adherend_shear_effect(SHEARING)["ratio"]
    assert solved(5 * transfer) == pytest.approx(ratio, rel=0.02)
    assert solved(2 * transfer) > ratio * 1.1


@pytest.mark.parametrize("table_, key", [("steps", "load_in_thickness"), ("adhesives", "thickness"), ("adhesives", "shear_modulus")])
def test_a_value_the_ratio_needs_and_nobody_stated_gives_no_ratio(table_, key):
    assert adherend_shear_effect(SHEARING | {table_: [{k: v for k, v in SHEARING[table_][0].items() if k != key}]}) is None
    assert adherend_shear_effect(SHEARING | {"adherends": {"load_in": {}, "load_out": {"transverse_shear_modulus": 5200}}}) is None
    assert adherend_shear_effect(SHEARING | {"steps": SHEARING["steps"] * 2}) is None  # each step has a ratio of its own


def test_a_joint_with_values_missing_says_what_is_stated_so_far():
    stated = [{"path": "steps.1.load_in_thickness", "value": 3.2, "unit": "mm"}, {"path": "adhesives.1.shear_modulus", "value": 820.0, "unit": "MPa"}]
    with pytest.raises(MissingValues) as told:
        describe_joint({}, stated, True)
    assert told.value.table["steps"] == [{"load_in_thickness": 3.2}] and told.value.missing
