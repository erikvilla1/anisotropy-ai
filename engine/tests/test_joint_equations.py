"""What a bonded joint's answer gives of its working (ADR-0238): each step's constants and the equations the loads between the steps are solved from,
the load at a shear strain the engineer states, what a longer overlap could add, and the shear stress over its average. Checked against closed forms
and equations written here, not the engine's."""

import math

import numpy as np
import pytest

from anisotropy_engine.joint import MissingValues, describe_joint, described_words, joint_from_dict, joint_report

STEPPED = {"units": "psi", "adherends": {"load_in": {"name": "titanium fitting", "modulus": 16e6}, "load_out": {"name": "carbon skin", "modulus": 9.5e6}},
           "steps": [{"length": 0.8, "load_in_thickness": 0.20, "load_out_thickness": 0.06}, {"length": 1.1, "load_in_thickness": 0.12, "load_out_thickness": 0.14},
                     {"length": 0.7, "load_in_thickness": 0.07, "load_out_thickness": 0.19}, {"length": 0.9, "load_in_thickness": 0.04, "load_out_thickness": 0.24}],
           "adhesives": [{"shear_modulus": 90000, "thickness": 0.008, "shear_strength": 4200}], "applied": {"load": 1100}}
LAP = {"units": "mm-MPa", "adherends": {"load_in": {"modulus": 70000}, "load_out": {"modulus": 70000}},
       "steps": [{"length": 40, "load_in_thickness": 2, "load_out_thickness": 2}],
       "adhesives": [{"shear_modulus": 800, "thickness": 0.2, "shear_strength": 35, "plastic_strain": 0.4}]}


def adhesive(data: dict, **changed) -> dict:
    return joint_report(joint_from_dict(data | changed))["adhesives"][0]


def test_each_steps_constants_and_the_equations_are_the_ones_written_by_hand():
    found = adhesive(STEPPED)["equations"]
    E_i, E_o, G, eta, N = 16e6, 9.5e6, 90000.0, 0.008, 1100.0
    lam, shared = [], []
    for step, row in zip(STEPPED["steps"], found["constants"], strict=True):
        s_i, s_o = E_i * step["load_in_thickness"], E_o * step["load_out_thickness"]
        lam.append(math.sqrt(G / eta * (1 / s_i + 1 / s_o)))
        shared.append(N * s_o / (s_i + s_o))
        assert (row["lambda"], row["long_load"]) == pytest.approx((lam[-1], shared[-1]), rel=1e-9)
    # with the hyperbolic functions of each step written out: the shear stress at the end of one step is the one at the start of the next
    matrix, right = np.zeros((3, 3)), np.zeros(3)
    u = [at * step["length"] for at, step in zip(lam, STEPPED["steps"], strict=True)]
    for k in range(3):
        matrix[k, k] = lam[k] / math.tanh(u[k]) + lam[k + 1] / math.tanh(u[k + 1])
        if k:
            matrix[k, k - 1] = -lam[k] / math.sinh(u[k])
        if k < 2:
            matrix[k, k + 1] = -lam[k + 1] / math.sinh(u[k + 1])
        right[k] = lam[k] * math.tanh(u[k] / 2) * shared[k] + lam[k + 1] * math.tanh(u[k + 1] / 2) * shared[k + 1]
    right[2] += lam[3] / math.sinh(u[3]) * N
    for k, row in enumerate(found["rows"]):
        assert row["after_step"] == k + 1 and row["value"] == pytest.approx(right[k], rel=1e-9)
        assert {term["number"]: term["times"] for term in row["terms"]} == pytest.approx({n + 2: matrix[k, n] for n in range(3) if abs(n - k) < 2}, rel=1e-9)
    assert found["loads"] == pytest.approx([0, *np.linalg.solve(matrix, right), N], rel=1e-9, abs=1e-9) and found["load"] == pytest.approx(N)
    assert found["loads"] == pytest.approx([b["load_out_force"] for b in adhesive(STEPPED)["at_load"]["boundaries"]], rel=1e-12, abs=1e-9)
    assert [row["x"] for row in found["rows"]] == pytest.approx([0.8, 1.9, 2.6])


def test_the_equations_are_of_the_elastic_bond():
    one = adhesive(LAP, applied={"load": 250})["equations"]  # one step has its constants and nothing to solve
    assert one["rows"] == [] and one["loads"] == pytest.approx([0, 250]) and len(one["constants"]) == 1
    limit = adhesive(LAP)["elastic_limit_load"]
    assert adhesive(LAP)["equations"]["load"] == pytest.approx(limit)  # with no load stated, and past the elastic limit, they are the limit's
    assert adhesive(LAP, applied={"load": -1.2 * limit})["equations"]["load"] == pytest.approx(-limit)


def test_the_load_at_a_stated_strain_is_the_closed_form_of_a_yielded_lap():
    # a balanced lap yields alike at both ends: with d the elastic middle and tau held at tp past it, the strain at the end is
    # ge (1 + lam (L - d)/2 tanh(lam d/2)... ) written here from the parabola of the yielded zone, and the load is the stress added up
    G, eta, tp, E, t, L = 800.0, 0.2, 35.0, 70000.0, 2.0, 40.0
    lam, elastic = math.sqrt(G / eta * 2 / (E * t)), tp / G
    strain = elastic + 0.25 * 0.4

    def end(d: float) -> float:
        zone = (L - d) / 2
        slope = lam * math.tanh(lam * d / 2)  # of the strain over the elastic one, where the elastic middle meets the yielded end
        return elastic * (1 + slope * zone + (lam * zone) ** 2 / 2)

    low, high = 1e-6, L
    for _ in range(200):
        middle = (low + high) / 2
        low, high = (middle, high) if end(middle) > strain else (low, middle)
    load = tp * (L - low) + 2 * tp / lam * math.tanh(lam * low / 2)
    glue = LAP["adhesives"][0]
    for stated in ({"design_share": 0.25}, {"design_strain": strain}):
        found = adhesive(LAP, adhesives=[glue | stated], applied={"load": 300, "width": 25})
        design = found["design"]
        assert design["load"] == pytest.approx(load, rel=1e-8) and design["strain"] == pytest.approx(strain, rel=1e-12) and design["share"] == pytest.approx(0.25)
        assert design["over_limit"]["factor"] == pytest.approx(load / found["elastic_limit_load"], rel=1e-8) and design["reserve"]["factor"] == pytest.approx(load / 300, rel=1e-8)
        assert design["total"] == pytest.approx(25 * load, rel=1e-8) and design["state"]["peak_strain"]["value"] == pytest.approx(strain, rel=1e-9)
        assert [zone["length"] for zone in design["state"]["yielded"]] == pytest.approx([(L - low) / 2] * 2, rel=1e-6)
        assert found["elastic_limit_load"] < design["load"] < found["failure_load"]


def test_a_stated_strain_below_the_elastic_one_is_a_share_of_the_elastic_limit():
    glue = {key: value for key, value in LAP["adhesives"][0].items() if key != "plastic_strain"}
    found = adhesive(LAP, adhesives=[glue | {"design_strain": 0.5 * 35 / 800}])
    assert found["design"]["load"] == pytest.approx(found["elastic_limit_load"] / 2, rel=1e-12) and found["design"]["share"] is None


@pytest.mark.parametrize(("stated", "says"), [
    ({"design_strain": 0.1, "design_share": 0.2}, "is stated once"), ({"design_share": 1.2}, "share of its plastic strain from 0 to 1"),
    ({"design_strain": 0.9}, "is above the strain it fails at"), ({"design_strain": -0.1}, "design strain")])
def test_a_strain_that_cannot_be_reached_is_refused(stated, says):
    with pytest.raises(ValueError, match=says):
        joint_from_dict(LAP | {"adhesives": [LAP["adhesives"][0] | stated]})


def test_a_longer_overlap_adds_no_more_than_the_long_bonds_closed_form():
    # two ends, each with the strain energy of the adhesive to failure: P = 2 sqrt(eta tp (ge / 2 + gp) E t) for a balanced lap
    G, eta, tp, stiff = 800.0, 0.2, 35.0, 70000.0 * 2
    whole = lambda plastic: 2 * math.sqrt(eta * tp * (tp / G / 2 + plastic) * stiff)  # noqa: E731
    glue = LAP["adhesives"][0] | {"design_share": 0.25}
    longer = adhesive(LAP, adhesives=[glue], steps=[LAP["steps"][0] | {"length": 200}])
    assert longer["long_bond"] == pytest.approx({"failure": whole(0.4), "design": whole(0.1)}, rel=1e-9)
    assert longer["failure_load"] == pytest.approx(longer["long_bond"]["failure"], rel=1e-6) and longer["design"]["load"] == pytest.approx(longer["long_bond"]["design"], rel=1e-6)
    short = adhesive(LAP, adhesives=[glue], steps=[LAP["steps"][0] | {"length": 25}])
    assert short["failure_load"] < short["long_bond"]["failure"]
    assert "long_bond" not in adhesive(LAP, doubler="load_out") and "long_bond" not in adhesive(STEPPED | {"adhesives": [STEPPED["adhesives"][0] | {"plastic_strain": 0.3}]})


def test_the_shear_stress_over_its_average_with_the_adherends_shear_and_without():
    sides = {side: {"modulus": 70000, "transverse_shear_modulus": 4000} for side in ("load_in", "load_out")}
    found = adhesive(LAP, adherends=sides, applied={"load": 175})["transverse"]
    G, eta, E, t, L = 800.0, 0.2, 70000.0, 2.0, 40.0
    for name, share in (("without", 0.0), ("with", 1 / 3), ("other", 1 / 4)):
        lam = math.sqrt(2 / (E * t) / (eta / G + share * 2 * t / 4000))
        for row in found["profile"]:
            assert row[name] == pytest.approx(lam * L / 2 * math.cosh(lam * (row["x"] - L / 2)) / math.sinh(lam * L / 2), rel=1e-9)
        assert max(row[name] for row in found["profile"]) == pytest.approx(found[name]["over_average"], rel=1e-9)
    assert "profile" not in adhesive(LAP, adherends=sides | {"load_in": sides["load_in"] | {"thermal_expansion": 2e-5}, "load_out": sides["load_out"] | {"thermal_expansion": 1e-6}},
                                     temperature={"change": -30})["transverse"]


def test_a_sentence_states_the_strain_and_the_engine_works_it_out():
    joint = describe_joint(LAP, [{"path": "adhesives.1.design_share", "value": 0.25, "unit": None}])
    assert joint["adhesives"][0]["design_share"] == 0.25 and described_words(joint, [{"path": "adhesives.1.design_share", "value": 0.25, "unit": None}]) == \
        ["adhesive 1: its load at the elastic strain and 0.25 of the plastic one"]
    percent = [{"path": "adhesives.all.design_strain", "value": 12, "unit": "%"}]
    assert describe_joint(LAP, percent)["adhesives"][0]["design_strain"] == 0.12 and described_words(describe_joint(LAP, percent), percent) == ["every adhesive: its load at a shear strain of 12 %"]
    with pytest.raises((ValueError, MissingValues), match="plastic strain is stated with it"):
        describe_joint({**LAP, "adhesives": [{"shear_modulus": 800, "thickness": 0.2, "shear_strength": 35}]}, [{"path": "adhesives.1.design_share", "value": 0.25, "unit": None}])
