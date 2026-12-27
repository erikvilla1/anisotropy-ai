"""A laminate stated in values (ADR-0247): what its answers are held to. Closed forms of a single ply, a cross-ply and an angle-ply are written out here, and a
laminate of many angles is held to the engine's own Sections 1 to 7 worked apart. What nobody stated moves no number that is given."""

import math

import numpy as np
import pytest

from anisotropy_engine.engineering import engineering_constants
from anisotropy_engine.failure import first_ply_failure
from anisotropy_engine.joint import MissingValues
from anisotropy_engine.lamina import Lamina, Strengths
from anisotropy_engine.laminate import Ply
from anisotropy_engine.plies import plies_left, plies_report
from anisotropy_engine.plies_description import compare_plies, describe_plies, plies_words
from anisotropy_engine.response import Loads

E1, E2, G12, NU12 = 142e3, 9.4e3, 5.1e3, 0.31
ELASTIC = {"E1": E1, "E2": E2, "G12": G12, "nu12": NU12}
STRENGTHS = {"F1t": 2150.0, "F1c": 1280.0, "F2t": 57.0, "F2c": 205.0, "F6": 88.0}
NU21 = NU12 * E2 / E1
Q = 1 - NU12 * NU21
Q11, Q22, Q12 = E1 / Q, E2 / Q, NU12 * E2 / Q


def table(layup="[0/90]s", **rows):
    laminate = {"layup": layup, "ply_thickness": 0.14, **ELASTIC, **rows.pop("laminate", {})}
    return {"units": "mm-MPa", "laminate": {k: v for k, v in laminate.items() if v is not None}, **rows}


def faces(report):
    return {ply["angle"]: ply["faces"][0]["stress_12"] for ply in report["plies"]}


# ---- closed forms

def test_a_cross_ply_pulled_along_a_fibre():
    """Half the plies at 0 and half at 90, all at one strain and free to contract: the two moduli and each ply's share by hand."""
    report = plies_report(table(strip={"width": 20}, applied={"force": 6000}))
    a11, a12 = (Q11 + Q22) / 2, Q12
    Ex = a11 - a12**2 / a11
    stress = 6000 / (20 * 4 * 0.14)
    eps = stress / Ex
    across = -eps * a12 / a11
    assert report["constants"]["Ex"] == pytest.approx(Ex / 1e3) and report["constants"]["nu_xy"] == pytest.approx(a12 / a11) and report["constants"]["Gxy"] == pytest.approx(G12 / 1e3)
    assert report["strain"]["eps"][:2] == pytest.approx([eps, across]) and report["section"] == {"gross": pytest.approx(stress), "net": None}
    assert faces(report)[0][:2] == pytest.approx([Q11 * eps + Q12 * across, Q12 * eps + Q22 * across]) and faces(report)[90][:2] == pytest.approx([Q11 * across + Q12 * eps, Q12 * across + Q22 * eps])
    assert report["even"] and report["symmetric"] and report["force"] == pytest.approx(6)


@pytest.mark.parametrize("angle", [0, 20, 45, 70, 90])
def test_a_ply_at_an_angle_needs_no_modulus_for_its_stress(angle):
    """A single ply under a stress carries it whatever its moduli: the rotation of the stress alone, and its strength ratio by maximum stress."""
    data = {"units": "mm-MPa", "laminate": {"layup": [angle], **STRENGTHS}, "applied": {"sx": 40}}
    assert plies_left(data, ["stress", "strength"]) == [] and plies_left(data, ["strain"]) != []
    report, c, s = plies_report(data), math.cos(math.radians(angle)), math.sin(math.radians(angle))
    state = [40 * c * c, 40 * s * s, -40 * s * c]
    assert faces(report)[angle] == pytest.approx(state, abs=1e-6)
    ratio = min(limit / abs(value) for value, limit in zip(state, (2150, 57, 88), strict=True) if abs(value) > 1e-9)
    assert report["strength"]["ratio"] == pytest.approx(ratio) and report["constants"]["Ex"] is None


@pytest.mark.parametrize("angle", [30, 45, 60])
def test_an_angle_plys_modulus_and_shear(angle):
    """A ±θ laminate's own plies share every strain, so its reduced stiffness is one ply's with the shear coupling gone."""
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    b11 = Q11 * c**4 + 2 * (Q12 + 2 * G12) * s**2 * c**2 + Q22 * s**4
    b22 = Q11 * s**4 + 2 * (Q12 + 2 * G12) * s**2 * c**2 + Q22 * c**4
    b12 = (Q11 + Q22 - 4 * G12) * s**2 * c**2 + Q12 * (s**4 + c**4)
    b66 = (Q11 + Q22 - 2 * Q12 - 2 * G12) * s**2 * c**2 + G12 * (s**4 + c**4)
    found = plies_report(table(f"[±{angle}]s"))["constants"]
    assert [found[k] * 1e3 for k in ("Ex", "Ey", "Gxy")] == pytest.approx([b11 - b12**2 / b22, b22 - b12**2 / b11, b66]) and found["nu_xy"] == pytest.approx(b12 / b22)


def test_the_stress_a_cure_leaves_in_a_cross_ply():
    """No load: the forces of the 0 and the 90 plies balance, and each ply's stress along x is the other's upside down."""
    data = table(laminate={"alpha1": 0.2e-6, "alpha2": 27e-6}, temperature={"cure": 175, "service": 25})
    report = plies_report(data)
    dT, d = -150, (27e-6 - 0.2e-6)
    # equal strains e in both directions; each ply's free strain is alpha dT, and the two plies' stresses along x add to nought
    e = ((Q11 + Q12) * 0.2e-6 + (Q22 + Q12) * 27e-6) * dT / (Q11 + 2 * Q12 + Q22)
    s1 = Q11 * (e - 0.2e-6 * dT) + Q12 * (e - 27e-6 * dT)
    assert report["temperature_change"] == pytest.approx(-150) and faces(report)[0][0] == pytest.approx(s1) and faces(report)[0][1] == pytest.approx(-s1) and d > 0
    assert "the stress left by the cure" not in report["not_checked"]


# ---- the net section, and the hole

def test_a_hole_takes_its_width_out_of_the_section_that_fails():
    """The same laminate with a hole a quarter of its width fails at three quarters of the load, at the same stress over the width left."""
    whole = plies_report(table(laminate=STRENGTHS, strip={"width": 24}))["strength"]
    holed = plies_report(table(laminate=STRENGTHS, strip={"width": 24, "hole": 6}))["strength"]
    assert holed["force"] == pytest.approx(0.75 * whole["force"]) and holed["stress"] == pytest.approx(whole["stress"]) and holed["gross_stress"][0] == pytest.approx(0.75 * whole["stress"][0]) and holed["section"] == "net"
    far, net = (plies_report(table(laminate=STRENGTHS, strip={"width": 24, "hole": 6}, applied={"force": 5000, **own})) for own in ({}, {"section": "net"}))
    assert faces(net)[0][0] == pytest.approx(faces(far)[0][0] / 0.75), "the plies' stress is the net section's only where it is so stated"
    assert net["strength"]["ratio"] == pytest.approx(far["strength"]["ratio"]) and net["section"] == {key: pytest.approx(value) for key, value in far["section"].items()}


def test_the_peak_at_a_hole_is_three_in_a_laminate_alike_every_way():
    report = plies_report(table("[0/45/-45/90]s", strip={"hole": 5}))
    assert report["hole"] == {"wide": pytest.approx(3, rel=1e-6), "strip": None}
    assert plies_report(table("[0/45/-45/90]s", strip={"hole": 5, "width": 500}))["hole"]["strip"] == pytest.approx(3, rel=0.01)


# ---- the first ply, and after it

@pytest.mark.parametrize("criterion", ["max_stress", "max_strain", "tsai_hill", "tsai_wu"])
def test_the_ratio_is_one_at_the_load_it_gives(criterion):
    report = plies_report(table("[0/45/-45/90]s", laminate=STRENGTHS, strip={"width": 25}, applied={"force": 9000}, check={"criterion": criterion, **({"f12_star": -0.3} if criterion == "tsai_wu" else {})}))["strength"]
    assert report["ratio"] * 9 == pytest.approx(report["force"]) and report["criterion"] == criterion and report["index"] is not None
    again = plies_report(table("[0/45/-45/90]s", laminate=STRENGTHS, strip={"width": 25}, applied={"force": report["force"] * 1e3}, check={"criterion": criterion, **({"f12_star": -0.3} if criterion == "tsai_wu" else {})}))["strength"]
    assert again["ratio"] == pytest.approx(1) and again["index"] == pytest.approx(1)


def test_a_laminate_of_many_angles_is_sections_1_to_7_worked_apart():
    angles = [10, -35, 50, 90, 0, 25]
    ply = Lamina(E1=E1 * 1e6, E2=E2 * 1e6, G12=G12 * 1e6, nu12=NU12, strengths=Strengths(**{k: v * 1e6 for k, v in STRENGTHS.items()}))
    plies = [Ply(material=ply, angle_deg=a, thickness_m=0.14e-3) for a in angles]
    loads = Loads(Nx=120e3, Ny=-30e3, Nxy=18e3)
    report = plies_report(table(angles, laminate=STRENGTHS, applied={"Nx": 120, "Ny": -30, "Nxy": 18}))
    apart = first_ply_failure(plies, loads, "max_stress")
    assert report["strength"]["ratio"] == pytest.approx(apart.strength_ratio) and report["strength"]["ply"] == apart.governing.ply_index + 1
    assert report["constants"]["Ex"] * 1e9 == pytest.approx(engineering_constants(plies).Ex) and not report["even"] and not report["symmetric"]
    assert any("not symmetric" in line for line in report["assumptions"])


def test_after_a_cross_plys_first_crack_its_fibres_carry_the_load_alone():
    """The 90 plies crack and keep nothing along the load, so the 0 plies end it at their strength over half the thickness."""
    report = plies_report(table(laminate=STRENGTHS, strip={"width": 20}))
    last = report["last"]
    assert last["after_first"] and last["steps"][0]["angles"] == [90] and last["stress"][0] == pytest.approx(2150 / 2, rel=2e-3) and last["force"] == pytest.approx(last["stress"][0] * 20 * 0.56 / 1e3)
    alone = plies_report(table("[0]4", laminate=STRENGTHS))
    assert not alone["last"]["after_first"] and alone["strength"]["stress"][0] == pytest.approx(2150) and alone["strength"]["mode"] == "longitudinal tension"


# ---- only what an answer needs

@pytest.mark.parametrize("absent, asks, left", [
    (["G12"], ["strain", "stress"], []), (["G12"], ["matrices"], ["the ply's shear modulus"]), (["ply_thickness"], ["stress", "strain", "stiffness"], []), (["ply_thickness"], ["matrices"], ["the ply's thickness"]),
    (["E2"], ["strain"], ["the ply's modulus across its fibres"]), (["E1", "nu12"], ["stiffness"], ["the ply's modulus along its fibres", "the ply's Poisson's ratio"])])
def test_only_what_moves_the_answer_is_asked_for(absent, asks, left):
    data = table(laminate=dict.fromkeys(absent), applied={"sx": 100})
    assert plies_left(data, asks) == left
    if not left:
        full, some = plies_report(table(applied={"sx": 100})), plies_report(data)
        assert some["unstated"] and some["strain"]["eps"] == pytest.approx(full["strain"]["eps"]) and faces(some)[0] == pytest.approx(faces(full)[0])


def test_what_no_value_stands_in_place_of_is_asked_for():
    assert plies_left(table(), ["strain"]) == ["the load"] and plies_left(table(), ["hole"]) == ["the hole's diameter"]
    assert plies_left(table(applied={"force": 100}), ["strain"]) == ["the width the force acts on"]
    assert plies_left(table(), ["strength"]) == ["the ply's strengths: along and across its fibres in tension and in compression, and in shear"]
    assert plies_left({"units": "mm-MPa"}, ["whole"]) == ["the layup"]
    with pytest.raises(MissingValues):
        plies_report({"units": "mm-MPa"})
    held = plies_report(table(laminate={"F1t": 2150, "F2t": 57}, applied={"sx": 100}))
    assert held["strength"]["mode"] == "transverse tension" and set(held["strength"]["unstated"]) <= {"F1c", "F2c", "F6"}


GLASS = {"E1": 41e3, "E2": 10.6e3, "G12": 4.3e3, "nu12": 0.27, "F1t": 1040.0, "F1c": 640.0, "F2t": 29.0, "F2c": 125.0, "F6": 68.0}


@pytest.mark.parametrize("absent", [["E2"], ["E1"], ["E2", "G12"], ["G12", "nu12"]])
@pytest.mark.parametrize("ask", ["strength", "last"])
def test_a_strength_is_not_given_where_another_way_to_fail_could_be_the_least_at_the_real_value(absent, ask):
    """Glass across its fibres is stiffer beside its fibres than either value standing in for it, and cracks there first; the shear, which needs no modulus, is
    the least at both. The stress that moves is asked for, and nothing is given."""
    full = plies_report(table(laminate=GLASS, applied={"sx": 90, "sxy": 52}))
    assert full["strength"]["mode"] == "transverse tension" and full["strength"]["holds"] is False
    data = table(laminate=GLASS | dict.fromkeys(absent), applied={"sx": 90, "sxy": 52})
    left, found = plies_left(data, [ask]), plies_report(data)[ask]
    if absent == ["G12", "nu12"]:
        assert left == ["the ply's Poisson's ratio"] and found is None
    else:
        assert left and "the ply's shear modulus" not in left and found is None


@pytest.mark.parametrize("criterion", ["max_stress", "max_strain", "tsai_hill", "tsai_wu"])
def test_a_load_given_with_values_left_out_is_the_one_with_them_stated(criterion):
    """100 made-up laminates, each worked with values left out and whole: what is given is the same, or at most the one given, and never said to hold wrongly."""
    draw, given = np.random.default_rng(20), 0
    for _ in range(100):
        ply = {"E1": 1e5, "E2": 1e5 * draw.uniform(0.04, 1), "G12": 1e5 * draw.uniform(0.03, 0.3), "nu12": draw.uniform(0.04, 0.38), "F1t": 1000.0, "F1c": draw.uniform(400, 1200), "F2t": draw.uniform(30, 400),
               "F2c": draw.uniform(100, 500), "F6": draw.uniform(40, 120)}
        layup = ["[0/90]s", "[0/45/-45/90]s", "[45/-45]s", "[0]4", "[30/-30]s", "[0/45/90]"][draw.integers(6)]
        absent = [str(key) for key in draw.choice(["E1", "E2", "G12", "nu12"], draw.integers(1, 3), replace=False)]
        if criterion != "tsai_wu" and draw.random() < 0.3:
            absent += [str(key) for key in draw.choice(["F1t", "F2t", "F2c", "F6"], 2, replace=False)]
        rows = {"applied": {"sx": draw.uniform(-200, 200), "sxy": draw.uniform(0, 80) * draw.integers(2)}, "check": {"criterion": criterion}}
        if draw.random() < 0.4:  # cooled as well, and pushed along y or not
            ply |= {"alpha1": -0.3e-6, "alpha2": 28e-6}
            rows |= {"temperature": {"change": -draw.uniform(20, 200)}, "applied": rows["applied"] | {"sy": draw.uniform(-200, 0) * draw.integers(2)}}
        some, full = (plies_report(table(layup, laminate=stated, **rows))["strength"] for stated in (ply | dict.fromkeys(absent), ply))
        if some is None:
            continue
        given += 1
        assert some["ratio"] >= full["ratio"] * (1 - 1e-6) if some["at_most"] else some["ratio"] == pytest.approx(full["ratio"], rel=1e-5)
        assert full["holds"] or not some["holds"]
    assert given >= 4


@pytest.mark.parametrize("applied, stress", [({"Nx": 100}, True), ({"Mx": 10}, False)])
def test_a_load_per_width_is_not_said_to_hold_where_the_thickness_is_not_stated(applied, stress):
    """Both values that stand for the thickness carry it, and a thin ply would not: the stress it fails at stands, and whether it holds is asked about."""
    data = table("[0]4", laminate=STRENGTHS | {"ply_thickness": None}, applied=applied)
    found = plies_report(data)["strength"]
    assert plies_left(data, ["strength"]) == ["the ply's thickness"] and (found is not None) is stress
    assert not stress or found["stress"][0] == pytest.approx(2150) and found["ratio"] is None and found["holds"] is None


def test_a_strength_not_stated_leaves_the_load_at_most_and_never_says_it_holds():
    """A cross-ply with only its fibres' strength: the 90 plies crack at less, so the load given is the most it can be."""
    for own in ({"F1t": 2150}, {"F1t": 2150, "F2c": 205}):
        found = plies_report(table(laminate=own, applied={"sx": 400}))
        assert found["strength"]["at_most"] and found["strength"]["ratio"] > 1 and found["strength"]["holds"] is None and "F2t" in found["strength"]["unstated"]
        assert any("across the fibres in tension" in line for line in found["not_checked"])
    assert plies_report(table(laminate={"F1t": 2150}, applied={"sx": 1500}))["strength"]["holds"] is False
    # a ply that would have cracked passes its load on, which can raise the last load as well as lower it: it is not given, and the strengths are asked for
    alone = table(laminate={"F1t": 2150}, applied={"sx": 400})
    assert plies_report(alone)["last"] is None and "the ply's strength across the fibres in tension" in plies_left(alone, ["last"]) and plies_left(alone, ["strength"]) == []
    whole = plies_report(table(laminate=STRENGTHS, applied={"sx": 200}))["strength"]
    assert whole["holds"] is True and not whole["at_most"]


def test_a_strength_the_answer_cannot_do_without_is_asked_for():
    """Tsai-Hill's cross term takes the strength along the fibres, so a load without it is neither the load nor the most it can be; and plies under shear say nothing of a strength in tension."""
    hill = {"applied": {"sx": 100}, "check": {"criterion": "tsai_hill"}}
    assert plies_left(table([30], laminate={"F2t": 57, "F6": 88}, **hill), ["strength"]) == ["the ply's strength along the fibres in tension"]
    assert plies_report(table([30], laminate={"F2t": 57, "F6": 88}, **hill))["strength"] is None and plies_left(table([30], laminate={"F1t": 2150, "F2t": 57, "F6": 88}, **hill), ["strength"]) == []
    assert "the ply's strength in shear" in plies_left(table(laminate={"F1t": 2150}, applied={"sxy": 40}), ["strength"])


def test_a_hole_with_no_width_is_asked_about_and_never_said_to_hold():
    data = table(laminate=STRENGTHS, strip={"hole": 6}, applied={"Nx": 60})
    assert all(plies_left(data, [ask]) == ["the strip's width, for the section beside the hole"] for ask in ("strength", "last", "section")) and plies_left(data, ["stress"]) == []
    found = plies_report(data)
    assert found["strength"]["at_most"] and found["last"]["at_most"] and found["strength"]["holds"] is None and any("no width is stated" in line for line in found["not_checked"])
    # stated beside the hole, the stress is the section's own, and what the whole width carries is not known
    beside = table(laminate=STRENGTHS, strip={"hole": 6}, applied={"sx": 100, "section": "net"})
    found = plies_report(beside)
    assert plies_left(beside, ["strength"]) == [] and found["strength"]["holds"] is True and found["strength"]["section"] == "net"
    assert found["section"] == {"gross": None, "net": pytest.approx(100)} and found["load"] is None and found["strength"]["load"] is None and found["strength"]["gross_stress"] is None


def test_a_temperature_change_that_breaks_a_ply_alone_leaves_no_load():
    found = plies_report(table(laminate=STRENGTHS | {"alpha1": -0.2e-6, "alpha2": 27e-6}, applied={"sx": 80}, temperature={"change": -400}))
    assert found["strength"]["ratio"] == 0 and found["strength"]["temperature_alone"] and found["strength"]["holds"] is False and found["strength"]["stress"] == [0, 0, 0]
    assert any("temperature change alone" in line for line in found["assumptions"])


@pytest.mark.parametrize("size", [1e-6, 1, 1e4])
def test_the_strength_is_the_same_however_small_or_large_the_load_stated(size):
    found = plies_report(table(laminate=STRENGTHS, applied={"Nx": size}))
    assert found["strength"]["ratio"] * size == pytest.approx(plies_report(table(laminate=STRENGTHS))["strength"]["load"][0]) and found["last"] is not None
    assert plies_report(table(laminate={"F6": 88}, applied={"Nx": size}))["strength"] is None, "no strength it is loaded towards is stated"


def bent_strains(layup, moment, dead=()):
    """The strain at the top face of a laminate bent by a moment of its own, its plies in `dead` keeping only what lies along their fibres."""
    t, half, D = 0.14, len(layup) / 2, np.zeros((3, 3))
    for n, angle in enumerate(layup):
        c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        turn = np.array([[c * c, s * s, c * s], [s * s, c * c, -c * s], [-2 * c * s, 2 * c * s, c * c - s * s]])
        own = np.diag([E1, 1e-3, 1e-3]) if n in dead else np.array([[Q11, Q12, 0], [Q12, Q22, 0], [0, 0, G12]])
        D += turn.T @ own @ turn * (((n + 1 - half) * t) ** 3 - ((n - half) * t) ** 3) / 3
    return np.linalg.solve(D, np.array(moment, dtype=float)) * half * t


@pytest.mark.parametrize("layup, moment", [([90] * 4, "Mx"), ([90] * 4, "Mxy"), ([0] * 4, "Mxy"), ([0] * 4, "Mx"), ([45, -45, -45, 45], "Mx")])
def test_a_laminate_bent_until_nothing_holds_it_ends_at_its_first_ply(layup, moment):
    """The middle of a bent laminate does not stretch, so its outer faces say when nothing carries: one direction of plies, all cracked or all broken, has no more load to give."""
    after = bent_strains(layup, [moment == key for key in ("Mx", "My", "Mxy")], range(4))
    assert layup == [0] * 4 and moment == "Mx" or np.max(np.abs(after)) > 0.2, "cracked, it folds under a moment of 1"
    report = plies_report(table(layup, laminate=STRENGTHS, applied={moment: 5}))
    assert report["last"]["ratio"] == pytest.approx(report["strength"]["ratio"]) and not report["last"]["after_first"]


def test_a_cross_ply_bent_carries_past_its_cracks_and_no_further_than_its_fibres():
    """[90/0/0/90] under Mx, as weak across its fibres pushed as pulled: the outer plies crack, and the two inner ones carry the moment alone over their own depth."""
    last = plies_report(table("[90/0]s", laminate=STRENGTHS | {"F2c": 57.0}, applied={"Mx": 5}))["last"]
    assert last["after_first"] and last["load"][3] == pytest.approx(1280 * (2 * 0.14) ** 2 / 6, rel=1e-3)


@pytest.mark.parametrize("criterion", ["max_stress", "max_strain", "tsai_hill"])
def test_a_strength_a_ply_is_loaded_towards_by_the_cooling_alone_is_named(criterion):
    """Cooled, the plies are pulled across their fibres before any load, and the push takes that away: the strength they could have cracked at first is not stated."""
    rows = {"applied": {"sx": -150, "sy": -150}, "temperature": {"change": -300}, "check": {"criterion": criterion}}
    ply = STRENGTHS | {"alpha1": -0.3e-6, "alpha2": 28e-6}
    assert plies_report(table(laminate=ply, **rows))["strength"]["ratio"] == 0
    without = table(laminate=ply | {"F2t": None}, **rows)
    found = plies_report(without)
    if criterion == "tsai_hill":
        assert found["strength"] is None and plies_left(without, ["strength"]) == ["the ply's strength across the fibres in tension"]
        return
    assert found["strength"]["unstated"] == ["F2t"] and found["strength"]["at_most"] and found["strength"]["holds"] is None and found["strength"]["others"] == []
    assert any("across the fibres in tension" in line for line in found["not_checked"])


def test_a_load_or_a_temperature_that_cannot_be_worked_gives_no_strength():
    for rows in ({"applied": {"sx": 80}, "temperature": {"change": -150}}, {"applied": {"force": -5000}}):
        found = plies_report(table(laminate=STRENGTHS, **rows))
        assert found["strength"] is None and found["last"] is None and plies_left(table(laminate=STRENGTHS, **rows), ["strength"])


def test_the_peak_at_a_hole_is_for_a_load_along_x_alone():
    holed = {"hole": 6, "width": 60}
    along = plies_report(table("[90]4", strip=holed, applied={"sx": -100}))
    assert along["hole"] == plies_report(table("[90]4", strip=holed))["hole"] and along["hole"]["wide"] and any("for a load along x" in line for line in along["assumptions"])
    for applied in ({"sy": 100}, {"sxy": 100}, {"sx": 100, "sy": 100}, {"ex": 0.001, "ey": 0.0}, {"Nx": 50, "Mx": 1}, {"direction": "shear"}, {"direction": "tension_across"}):
        found = plies_report(table("[90]4", strip=holed, applied=applied))
        assert found["hole"] is None and any("not along x alone" in line for line in found["not_checked"]), applied


# ---- strains, units and refusals

def test_one_strain_is_a_pull_and_two_hold_the_laminate():
    pulled = plies_report(table(applied={"ex": 0.004}))
    assert pulled["stress"][0] == pytest.approx(0.004 * pulled["constants"]["Ex"] * 1e3) and pulled["stress"][1] == pytest.approx(0, abs=1e-9)
    held = plies_report(table(applied={"ex": 0.004, "ey": 0.0}))
    assert held["stress"][0] == pytest.approx(0.004 * (Q11 + Q22) / 2) and held["stress"][1] == pytest.approx(0.004 * Q12)


def test_the_same_laminate_in_inches_and_pounds():
    metric = table("[0/45/-45/90]s", laminate=STRENGTHS, strip={"width": 25.4, "hole": 6.35}, applied={"force": 8000})
    other = describe_plies(metric, [{"path": "units", "value": "US", "unit": None}])
    one, two = plies_report(metric), plies_report(other)
    assert two["units"]["stress"] == "ksi" and two["force"] == pytest.approx(8000 / 4.4482216) and two["strength"]["ratio"] == pytest.approx(one["strength"]["ratio"]) and two["strain"]["eps"] == pytest.approx(one["strain"]["eps"])


@pytest.mark.parametrize("rows, words", [({"strip": {"width": 5, "hole": 5}}, "as wide as the strip"), ({"check": {"factor": 0.5}}, "1 or more"), ({"check": {"f12_star": 1.2}}, "between -1 and 1"), ({"check": {"criterion": "puck"}}, "one of"),
                                         ({"laminate": {"eps2t": 0.5}}, "a ratio"), ({"applied": {"sx": 80, "direction": "compression"}}, "a direction alone")])
def test_a_table_that_is_no_laminate_is_refused(rows, words):
    with pytest.raises(ValueError, match=words):
        plies_report(table(**rows))


# ---- a description, and one value varied

def said(path, value, unit=None):
    return {"path": path, "value": value, "unit": unit}


def told(table):
    """The loads a table holds with their signs, and the ones whose way is still to be said."""
    applied = table.get("applied", {})
    return {key: value for key, value in applied.items() if key not in ("section", "open", "direction")}, set(applied.get("open") or [])


WHICH = "which way the load along {} acts, a pull or a push"


def test_a_sign_changes_only_by_a_message_that_names_the_load_or_answers_the_question():
    """Loads of one kind, noughts among them, and directions, over one to five messages in any order. After each message: a load settled keeps its sign and size
    unless it is named; a positive one is a pull only if its own message says so or nothing but pulls was ever spoken of; what is open gives no strength and is asked for."""
    draw, seen, asked = np.random.default_rng(47), 0, 0
    kinds = [(("Nx", "Ny", "Nxy", "Mx"), "N/mm"), (("sx", "sy", "sxy"), "MPa"), (("ex", "ey", "gxy"), None), (("force",), "kN")]
    ways = ["tension", "compression", "shear", "tension_across", "compression_across"]
    for _ in range(1500):
        keys, unit = kinds[draw.integers(4)]
        now, other = table(laminate=STRENGTHS, strip={"width": 25}), False  # whether anything but a pull was spoken of
        for _message in range(draw.integers(1, 6)):
            named = {key: float(draw.choice([0, 5, 60, 900, 5, 60, 900, -60])) for key in keys if draw.random() < 0.4}
            way = str(draw.choice(ways)) if draw.random() < 0.4 else None
            entries = [said(f"applied.{key}", value / (1e5 if unit is None else 1), "N*mm/mm" if key == "Mx" else unit) for key, value in named.items()] + ([said("applied.direction", way)] if way else [])
            if not entries:
                continue
            (before, open_before), entries = told(now), [entries[k] for k in draw.permutation(len(entries))]
            try:
                now = describe_plies(now, entries)
            except ValueError:
                continue  # refused, and what was held stays
            after, open_now = told(now)
            for key in set(before) - set(named) - (open_before if way else set()):
                assert after[key] == before[key] and (key in open_now) == (key in open_before), (before, entries, after)
            along = {key for key, value in named.items() if value and key[-1] == "x" and key != "Mx" or key == "force" and value}
            for key in {key for key, value in named.items() if value and key not in ("Mx", "Nxy", "sxy", "gxy")}:
                across, value = key[-1] == "y", named[key]
                mine = way in (("tension_across", "compression_across") if across else ("tension", "compression")) or across and not along and way in ("tension", "compression")
                if value < 0 or mine and way.startswith("compression"):
                    assert after[key] < 0 and key not in open_now, (before, entries, after)
                else:
                    assert after[key] > 0
                    assert mine or key in open_now or not other and way in (None, "tension", "tension_across"), (before, entries, after, open_now)
            other = other or way in ("compression", "compression_across", "shear") or any(value < 0 for key, value in named.items() if key not in ("Mx", "Nxy", "sxy", "gxy"))
            seen += 1
            if open_now and draw.random() < 0.2:
                asked += 1
                assert plies_left(now, ["strength"]) == [WHICH.format(axis) for axis in sorted({"y" if key[-1] == "y" else "x" for key in open_now})] and plies_report(now)["strength"] is None
    assert seen > 1500 and asked > 50


def test_which_way_a_load_acts_is_asked_and_answered():
    """The five orders of words that three reviews found worked as the wrong load: each is asked about, and the answer gives what the whole message gives."""
    push = describe_plies(table([90] * 4, laminate=STRENGTHS), [said("applied.direction", "compression"), said("applied.Ny", 700, "N/mm")])
    assert told(push) == ({"Ny": -700}, set())
    more = describe_plies(push, [said("applied.Nx", 5, "N/mm")])
    assert told(more) == ({"Ny": -700, "Nx": 5}, {"Nx"}) and plies_left(more, ["strength"]) == [WHICH.format("x")]
    assert "not said" in plies_words(more, [said("applied.Nx", 5, "N/mm")])[0]
    assert told(describe_plies(more, [said("applied.direction", "tension")])) == ({"Ny": -700, "Nx": 5}, set()) and told(describe_plies(more, [said("applied.direction", "compression")])) == ({"Ny": -700, "Nx": -5}, set())
    later = describe_plies(describe_plies(table(), [said("applied.direction", "compression")]), [said("applied.Nx", 700, "N/mm"), said("applied.Nxy", -5, "N/mm")])
    assert told(later) == ({"Nx": 700, "Nxy": -5}, {"Nx"}) and told(describe_plies(later, [said("applied.direction", "compression")])) == ({"Nx": -700, "Nxy": -5}, set())
    both = describe_plies(table(), [said("applied.direction", "compression"), said("applied.Nx", 100, "N/mm"), said("applied.Ny", 60, "N/mm")])
    assert told(both) == ({"Nx": -100, "Ny": 60}, {"Ny"}) and told(describe_plies(both, [said("applied.Nx", 0, "N/mm")])) == ({"Ny": 60}, {"Ny"})
    assert told(describe_plies(describe_plies(table(), [said("applied.direction", "shear")]), [said("applied.sxy", 30, "MPa")])) == ({"sxy": 30}, set())
    # nothing but pulls spoken of: a number is a pull, and no question is asked
    assert told(describe_plies(table(applied={"force": 5000}), [said("applied.force", 7, "kN")])) == ({"force": 7000}, set())
    # loads compared one by one under a push: which way each acts is what the row lacks
    rows = compare_plies(push, "applied.Ny", [300, -300])["rows"]
    assert rows[0]["strength"] is None and rows[0]["lacks"] == [WHICH.format("y")] and rows[1]["strength"]["ratio"] and rows[1]["lacks"] == []


def test_a_push_taken_off_leaves_no_pull():
    """Once a push was spoken of, a strength with no load left is asked about: it is another in tension, 1.7 times higher here."""
    held = table([0] * 4, laminate=STRENGTHS)
    for way, key in (("compression", "Nx"), ("compression_across", "Ny"), ("shear", "Nxy")):
        off = describe_plies(describe_plies(held, [said("applied.direction", way), said(f"applied.{key}", 300, "N/mm")]), [said(f"applied.{key}", 0, "N/mm")])
        for ask in ("strength", "last"):
            assert plies_left(off, [ask]) == ["which way the strength is wanted, in tension, in compression or in shear"] and plies_report(off)[ask] is None
        assert plies_left(off, ["stiffness"]) == [] and plies_report(off)["constants"]["Ex"]
        assert plies_report(describe_plies(off, [said("applied.direction", "compression")]))["strength"]["stress"][0] == pytest.approx(-1280)
    # cooled as well, the first ply's strength is the temperature's own; the last load leaves the temperature out, and is asked about
    cooled = table(laminate=STRENGTHS | {"alpha1": -0.3e-6, "alpha2": 28e-6}, temperature={"change": -100})
    off = describe_plies(describe_plies(cooled, [said("applied.direction", "compression"), said("applied.Nx", 300, "N/mm")]), [said("applied.Nx", 0, "N/mm")])
    assert plies_report(off)["strength"]["temperature_change"] and plies_report(off)["last"] is None and plies_left(off, ["strength"]) == [] and "which way" in plies_left(off, ["last"])[0]
    assert plies_report(cooled)["last"]["stress"][0] > 0
    pulled = describe_plies(describe_plies(held, [said("applied.Nx", 300, "N/mm")]), [said("applied.Nx", 0, "N/mm")])
    assert plies_report(pulled)["strength"]["stress"][0] == pytest.approx(2150), "nothing but a pull was spoken of"


@pytest.mark.parametrize("first, then", [(("Nx", -900, "N/mm"), ("sx", 0, "MPa")), (("Nx", -900, "N/mm"), ("force", 0, "kN")), (("Nx", 1600, "N/mm"), ("sy", 0, "MPa")), (("ex", -0.009, None), ("Nx", 0, "N/mm"))])
def test_a_nought_of_another_way_drops_no_load(first, then):
    with pytest.raises(ValueError, match="to take it off|held at strains"):
        describe_plies(describe_plies(table(), [said(f"applied.{first[0]}", *first[1:])]), [said(f"applied.{then[0]}", *then[1:])])


def test_a_strain_of_nought_is_used_or_asked_about_and_never_dropped():
    cooled = table(laminate=STRENGTHS | {"alpha1": 0.0, "alpha2": 3e-5}, applied={"ey": 0, "direction": "compression"}, temperature={"change": -100})
    size = "the size of the load{}, as a strain beside the one held at nought"
    assert plies_left(cooled, ["strength"]) == [size.format(" in compression")] and plies_left(cooled, ["stiffness"]) == [] and plies_report(cooled)["constants"]["Ex"]
    alone = describe_plies(table(laminate=STRENGTHS), [said("applied.ey", 0)])
    assert plies_left(alone, ["strength"]) == [size.format("")] and plies_report(alone)["strength"] is None
    for first, then in (([said("applied.ey", 0)], [said("applied.Nx", 700, "N/mm")]), ([said("applied.Nx", 700, "N/mm")], [said("applied.ey", 0)]), ([said("applied.ex", 0.002), said("applied.ey", 0.001)], [said("applied.Nx", 700, "N/mm")])):
        with pytest.raises(ValueError, match="held at strains"):
            describe_plies(describe_plies(table(), first), then)


@pytest.mark.parametrize("first, then", [([said("applied.ex", 0.011)], [said("applied.ey", 0)]), ([said("applied.ey", 0)], [said("applied.ex", 0.011)])])
def test_a_strain_of_nought_holds_the_laminate_whenever_it_is_said(first, then):
    now = describe_plies(describe_plies(table("[0]4", laminate=GLASS), first), then)
    held = plies_report(now)
    assert held["stress"][1] == pytest.approx(0.27 * 10.6e3 / (1 - 0.27**2 * 10.6 / 41) * 0.011) and held["strength"]["mode"] == "transverse tension" and held["strength"]["holds"] is False


def test_a_load_stated_takes_the_place_of_one_of_another_way():
    held = describe_plies(table(strip={"width": 20}), [said("applied.force", 5, "kN"), said("applied.direction", "compression")])
    assert told(held) == ({"force": -5000}, set())
    assert told(describe_plies(held, [said("applied.ex", 3000, "microstrain"), said("applied.direction", "tension")])) == ({"ex": pytest.approx(0.003)}, set())
    both = [said("applied.sx", 80, "MPa"), said("applied.sy", 30, "MPa"), said("applied.direction", "compression")]
    assert told(describe_plies(table(), both)) == ({"sx": -80, "sy": 30}, {"sy"}) and told(describe_plies(table(), both[1:])) == ({"sy": -30}, set())
    assert told(describe_plies(table(), [said("applied.sx", -80, "MPa"), both[1]])) == ({"sx": -80, "sy": 30}, set()), "both written with their signs"
    with pytest.raises(ValueError, match="one way"):
        describe_plies(held, [said("applied.force", 5, "kN"), said("applied.sx", 5, "MPa")])
    assert "force -5 kN" in "; ".join(plies_words(held, [said("applied.force", 5, "kN")]))


@pytest.mark.parametrize("first, then", [
    ([said("applied.sx", 80, "MPa")], [said("applied.direction", "shear")]), ([said("applied.sx", 80, "MPa")], [said("applied.direction", "compression")]), ([], [said("applied.direction", "tension_across"), said("applied.force", 32, "kN")]),
    ([said("applied.Mx", 10, "N*mm/mm")], [said("applied.direction", "compression")]), ([said("applied.direction", "compression")], [said("applied.Mx", 10, "N*mm/mm")]),
    ([said("applied.direction", "compression")], [said("applied.sxy", 30, "MPa")]), ([], [said("applied.direction", "tension"), said("applied.sx", -80, "MPa")])])
def test_a_direction_that_no_load_of_its_message_takes_is_refused(first, then):
    with pytest.raises(ValueError, match="said to act|does not act so|together with the size"):
        describe_plies(describe_plies(table(), first), then)


def test_tsai_wu_takes_all_five_strengths_and_a_comparison_says_what_a_row_lacks():
    data = table([0] * 4, laminate=GLASS | {"F1c": None}, applied={"sx": 600, "sy": -100})
    hill, wu = compare_plies(data, "check.criterion", ["max_stress", "tsai_wu"])["rows"]
    assert hill["strength"]["ratio"] and hill["lacks"] == [] and wu["strength"] is None and wu["lacks"] == ["the ply's strength along the fibres in compression, which Tsai-Wu takes"]
    assert plies_report(data | {"check": {"criterion": "tsai_wu"}})["strength"] is None


@pytest.mark.parametrize("layup, applied", [([60] * 4, {"sx": 50}), ([90] * 4, {"sx": 100, "sy": 50})])
def test_a_criterion_that_nothing_reaches_is_left_out_and_does_not_stop_the_report(layup, applied):
    found = plies_report(table(layup, laminate={"F1t": 2150, "F1c": 1280}, applied=applied))
    assert found["constants"]["Ex"] and found["strength"]["at_most"] and found["strength"]["holds"] is None and "F2t" in found["strength"]["unstated"]
    alone = plies_report(table([0] * 4, laminate=STRENGTHS | {"alpha1": 0.0, "alpha2": 3e-5}, temperature={"change": -100}))
    assert alone["constants"]["Ex"] and alone["strength"] is None, "plies that all shrink alike hold no stress"


def test_strengths_kept_beside_a_new_modulus_are_said_to_be():
    held, change = table(laminate=STRENGTHS), [said("laminate.E1", 45, "GPa"), said("laminate.G12", 4, "GPa")]
    assert "the strengths as stated before" in plies_words(describe_plies(held, change), change)[0]
    both = [*change, said("laminate.E2", 11, "GPa")]
    assert "as stated before" not in plies_words(describe_plies(held, both), both)[0]


def test_a_load_of_nought_leaves_the_direction_that_is_asked():
    assert describe_plies(table(applied={"sx": 80}), [said("applied.sx", 0, "MPa"), said("applied.direction", "shear")])["applied"]["direction"] == "shear"
    assert "applied" not in describe_plies(table(applied={"sx": 80}), [said("applied.sx", 0, "MPa")])


def test_a_layup_of_fewer_plies_keeps_the_plys_thickness():
    held = table("[0/90]2s", laminate=STRENGTHS | {"ply_thickness": None, "thickness": 2.0}, applied={"Nx": 400})
    fewer = describe_plies(held, [said("laminate.layup", "[0/90]s")])
    assert "thickness" not in fewer["laminate"] and fewer["laminate"]["ply_thickness"] == pytest.approx(0.25) and plies_report(fewer)["strength"]["ratio"] == pytest.approx(plies_report(held)["strength"]["ratio"] / 2)
    assert describe_plies(held, [said("laminate.layup", "[45/-45]2s")])["laminate"]["thickness"] == 2.0
    assert describe_plies(held, [said("laminate.layup", "[0/90]s"), said("laminate.thickness", 2.4, "mm")])["laminate"]["thickness"] == 2.4
    rows = compare_plies(held, "laminate.layup", ["[0/90]2s", "[0/90]s"])["rows"]
    assert rows[1]["strength"]["ratio"] == pytest.approx(rows[0]["strength"]["ratio"] / 2)


def test_another_ply_leaves_the_strengths_of_the_one_there_was():
    held = table(laminate=STRENGTHS | {"name": "carbon", "alpha1": 0.0, "alpha2": 3e-5, "eps1t": 0.015}, applied={"sx": 60})
    moduli = [said("laminate.E1", 41, "GPa"), said("laminate.E2", 10.6, "GPa")]
    kept = {"layup", "ply_thickness"}
    for entries in ([said("laminate.name", "E-glass"), *moduli], moduli):
        now = describe_plies(held, entries)
        assert set(now["laminate"]) - {"name"} == kept | {"E1", "E2"} and now["laminate"].get("name") != "carbon" and plies_left(now, ["strength"]) and plies_report(now)["strength"] is None
    assert set(describe_plies(held, [said("laminate.name", "E-glass")])["laminate"]) == kept | {"name"}
    library = {"units": "mm-MPa", "laminate": {"layup": "[0/90]s", "library": "a carbon ply"}}
    assert set(describe_plies(library, [said("laminate.name", "E-glass")])["laminate"]) == {"layup", "name"}
    # one value changed, a word that says no material, and moduli that complete the ply are the same ply
    assert describe_plies(held, [said("laminate.E2", 9, "GPa")])["laminate"]["F2t"] == 57 and describe_plies(held, [said("laminate.name", "the carbon plies")])["laminate"]["F2t"] == 57
    assert describe_plies(table(laminate=STRENGTHS | {"E2": None}), [said("laminate.E1", 142, "GPa"), said("laminate.E2", 9, "GPa")])["laminate"]["F2t"] == 57


def test_a_hole_of_nought_takes_the_hole_away():
    assert describe_plies(table(strip={"width": 20, "hole": 5}), [said("strip.hole", 0, "mm")])["strip"] == {"width": 20}


def test_two_layups_side_by_side():
    rows = compare_plies(table(applied={"sx": 200}), "laminate.layup", ["[0/90]s", "[0/0/90]s", "[0/90"])["rows"]
    assert rows[1]["Ex"] > rows[0]["Ex"] and rows[0]["peaks"][0] == pytest.approx(faces(plies_report(table(applied={"sx": 200})))[0][0]) and "refused" in rows[2]
    assert np.isfinite(rows[0]["strain"])
