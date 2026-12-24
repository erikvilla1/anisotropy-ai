"""The formula of a bonded joint in letters (ADR-0184 amendment 38): values put in the letters of the formula an engineer is shown give what the
solver answers for the same joint, for a lap, a doubler, a joint with an adherend on each face, a shear load, a temperature change and transverse
shear; the anchor, which the solver has no joint for, satisfies its own equation and ends. Every joint here is our own."""

import math
import re

import pytest

from anisotropy_engine.joint import joint_from_dict, joint_report
from anisotropy_engine.joint_formula import SYMBOLS, joint_formula, symbol, symbol_in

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
