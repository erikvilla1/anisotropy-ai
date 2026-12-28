"""A model read from a file whose plies soften, followed to failure as its boundary moves (ADR-0105 amendment 2).

The proofs are closed forms on strips written here as decks, every value invented: a strip of 0 degree plies free to narrow
breaks at its fibre strength times its section, whatever way the file states the move (a displacement, a displacement along an
amplitude, a velocity over an explicit step's time) and whatever system it is written in; Hashin's matrix compression with the
file's transverse shear strength is its whole form; the matrix energies are the file's by mode. The committed fixture is a deck
as a pre-processor writes one, with everything such a file carries that a slow pull does not use."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from test_facet_damage import CARBON, PLY
from test_facet_softening import pulled_strip

from anisotropy_fea.abaqus_reader import parse_deck
from anisotropy_fea.facet_damage import hashin_ratios
from anisotropy_fea.facet_softening import Energies, characteristic_lengths, soften_to_failure
from anisotropy_fea.imported import FIRST_SOLVE, import_model, read_text
from anisotropy_fea.imported_pull import OUT_OF_PLANE, follow, holds_of, pushed_by_its_moves, shell_of, softens
from anisotropy_fea.mesh import mesh_from_deck
from anisotropy_fea.model import Amplitude, DeckError
from anisotropy_fea.part_damage import ONE_PLACE_HIGH

FIXTURE = Path(__file__).parent / "fixtures" / "imported-pull" / "strip-hashin-explicit.inp"
LENGTH, WIDTH, PLY_MM = 60.0, 12.0, 0.2  # the strips written here, mm
E1, E2, NU, G12 = 130000.0, 8000.0, 0.28, 4500.0  # MPa, invented
XT, XC, YT, YC, SL, ST = 1900.0, 1100.0, 55.0, 190.0, 80.0, 60.0  # MPa, invented
GF, GM = 90.0, 1.2  # N/mm, invented: long enough softenings for 3 mm elements
MOVE = 1.5  # mm

STATIC = "*Static\n0.1, 1., 1e-05, 0.1"
HELD_FREE = "*Boundary\nHeld, 1, 1\nCorner, 2, 2"  # free to narrow: one state all over the strip
HELD_CLAMPED = "*Boundary\nHeld, ENCASTRE"


def strip(angles=(0.0, 0.0, 0.0, 0.0), along: int = 20, across: int = 4, material: str | None = None, held: str = HELD_FREE,
          procedure: str = STATIC, moved: str = f"*Boundary\nPulled, 1, 1, {MOVE}", before: str = "", extra: str = "",
          loads: str = "") -> str:
    """A strip as a deck: `along` by `across` four-node shells, the plies listed bottom first, held at x = 0 and moved at its end."""
    lines = ["*Heading", "a strip written for a test, every value invented", "*Part, name=Strip", "*Node"]
    for j in range(across + 1):
        for i in range(along + 1):
            lines.append(f"{j * (along + 1) + i + 1}, {LENGTH * i / along:g}, {WIDTH * j / across:g}, 0.")
    lines.append("*Element, type=S4R")
    for j in range(across):
        for i in range(along):
            a = j * (along + 1) + i + 1
            lines.append(f"{j * along + i + 1}, {a}, {a + 1}, {a + along + 2}, {a + along + 1}")
    lines += ["*Elset, elset=All, generate", f"1, {along * across}, 1", "*Shell Section, elset=All, composite"]
    lines += [f"{PLY_MM}, 3, Tape, {angle:g}" for angle in angles]
    lines += ["*End Part", "*Assembly, name=Assembly", "*Instance, name=Strip-1, part=Strip", "*End Instance",
              "*Nset, nset=Held, instance=Strip-1, generate", f"1, {across * (along + 1) + 1}, {along + 1}",
              "*Nset, nset=Pulled, instance=Strip-1, generate", f"{along + 1}, {(across + 1) * (along + 1)}, {along + 1}",
              "*Nset, nset=Corner, instance=Strip-1", "1,", extra, "*End Assembly", before, "*Material, name=Tape",
              material if material is not None else
              f"*Damage Initiation, criterion=HASHIN\n{XT}, {XC}, {YT}, {YC}, {SL}, {ST}\n*Damage Evolution, type=ENERGY\n{GF}, {GF}, {GM}, {GM}",
              "*Elastic, type=LAMINA", f"{E1}, {E2}, {NU}, {G12}, {G12}, 3000.", held,
              "*Step, name=Pull", procedure, moved, loads, "*End Step"]
    return "\n".join(line for line in lines if line) + "\n"


def brought(text: str, units: str = "mm-MPa") -> dict:
    return import_model(text.encode("utf-8"), "strip.inp", units)


def pull_of(answer: dict) -> dict:
    assert answer["state"] == "solved", answer["problem"]
    return answer["pull"]["progressive"]["moved"][0]


AREA = WIDTH * 4 * PLY_MM
RAMP = "*Amplitude, name=Ramp\n0., 0., 1., 1."
WAYS = {
    "a displacement in a static step": {},
    "a displacement along a ramp": {"before": RAMP, "moved": f"*Boundary, amplitude=Ramp\nPulled, 1, 1, {MOVE}"},
    "a ramp that ends at half the step's time": {"before": "*Amplitude, name=Ramp\n0., 0., 0.5, 1.",
                                                 "moved": f"*Boundary, amplitude=Ramp\nPulled, 1, 1, {MOVE}"},
    "a ramp cut short by the step's end": {"before": "*Amplitude, name=Ramp, definition=TABULAR\n0., 0., 2., 2.",
                                           "moved": f"*Boundary, amplitude=Ramp\nPulled, 1, 1, {MOVE}"},
    "a smooth step in an explicit step": {"before": "*Amplitude, name=Smooth, definition=SMOOTH STEP\n0., 0., 0.2, 1.",
                                          "procedure": "*Dynamic, Explicit\n, 0.2", "moved": f"*Boundary, amplitude=Smooth\nPulled, 1, 1, {MOVE}"},
    "a velocity over an explicit step": {"procedure": "*Dynamic, Explicit\n, 0.3", "moved": f"*Boundary, type=VELOCITY\nPulled, 1, 1, {MOVE / 0.3}"},
    "a velocity along a ramp": {"before": "*Amplitude, name=Ramp\n0., 0., 0.4, 1.", "procedure": "*Dynamic, Explicit\n, 0.4",
                                "moved": f"*Boundary, type=VELOCITY, amplitude=Ramp\nPulled, 1, 1, {MOVE / 0.2}"},
}


@pytest.mark.parametrize("way", sorted(WAYS))
def test_a_strip_of_0_degree_plies_breaks_at_its_fibre_strength_however_the_file_states_the_move(way):
    """Free to narrow, the strip is in one state: it carries E1 times its section over its length until its fibres reach their
    strength, and no more. The move the file comes to is the same 1.5 mm in each way of stating it."""
    answer = brought(strip(**WAYS[way]))
    pull = pull_of(answer)
    assert pull["support"] == "Pulled" and pull["along"] == [1.0, 0.0, 0.0]
    assert pull["stated_move_mm"] == pytest.approx(MOVE, rel=1e-9)
    assert pull["start_stiffness_n_per_mm"] == pytest.approx(E1 * AREA / LENGTH, rel=2e-3)
    assert pull["largest_force_n"] == pytest.approx(XT * AREA, rel=5e-3)
    assert pull["at_move_mm"] == pytest.approx(XT / E1 * LENGTH, rel=5e-3)
    assert pull["first_failure"]["force_n"] == pytest.approx(XT * AREA, rel=5e-3)
    said = answer["pull"]["progressive"]
    assert [stage["what"] for stage in said["stages"]] == ["the largest force", "fibre tension begins in the 0 degree plies"]
    assert pull["curve"][0] == {"move_mm": 0.0, "force_n": 0.0} and pull["curve"][-1]["force_n"] < 0.5 * pull["largest_force_n"]


def test_a_model_pushed_to_failure_says_its_buckling_was_not_checked_and_a_pulled_one_does_not():
    said = "whether it buckles before its plies fail was not checked"
    pushed, pulled = (brought(strip(moved=f"*Boundary\nPulled, 1, 1, {move}")) for move in (-MOVE, MOVE))
    assert pushed["pull"]["progressive"]["first_fibre_failure"]["mode"] == "fibre compression"
    assert said in pushed["pull"]["checks"][0]["says"] and said not in pulled["pull"]["checks"][0]["says"]


@pytest.mark.parametrize("held", [HELD_FREE, HELD_CLAMPED], ids=["free to narrow", "clamped"])
@pytest.mark.parametrize("angles", [(30, -30, -30, 30), (20, -20, -20, 20), (40, -40, -40, 40), (45, -45, -45, 45), (90, 90, 90, 90), (0, 30, -30, 0)],
                         ids=lambda a: "/".join(map(str, a)))
def test_a_model_is_said_to_be_pushed_by_its_own_moves_and_not_by_how_its_plies_fail(angles, held):
    """In plies at 20 to 40 degrees the matrix is crushed in a pulled strip and opened in a pushed one, so its mode says the opposite."""
    clamp = "" if held == HELD_FREE else "\nPulled, 2, 6, 0."
    for move in (MOVE, -MOVE):
        text = strip(angles, held=held, moved=f"*Boundary\nPulled, 1, 1, {move}{clamp}")
        deck = read_text(text, "mm-MPa", "strip.inp")[0]
        mesh = mesh_from_deck(deck, shell=True)
        shell, row = shell_of(mesh)
        stated = {(node, dof): 0.0 for node in range(shell.node_count) for dof in OUT_OF_PLANE} | holds_of(deck, mesh, row)[0]
        assert pushed_by_its_moves(shell, stated) == (move < 0)


def test_the_same_numbers_read_in_inches_and_psi_are_that_strip_in_those_units():
    """A deck carries no units: the same file stated in inches and psi is a strip 25.4 times as large of a material 6,895 times as
    weak, and it breaks at the same number of pounds as the first did of newtons. The answer is in N and mm, with the file's units
    named beside to show it in."""
    metric, inch = brought(strip()), brought(strip(), "in-psi")
    assert metric["pull"]["shown_in"] is None and inch["pull"]["shown_in"] == {"force": "lbf", "length": "in"}
    a, b = pull_of(metric), pull_of(inch)
    lbf, inch_mm = 4.4482216152605, 25.4
    assert b["largest_force_n"] / lbf == pytest.approx(a["largest_force_n"], rel=1e-4)
    assert b["at_move_mm"] / inch_mm == pytest.approx(a["at_move_mm"], rel=1e-4)
    assert b["start_stiffness_n_per_mm"] * inch_mm / lbf == pytest.approx(a["start_stiffness_n_per_mm"], rel=1e-4)
    energy = inch["pull"]["progressive"]["fracture_energies"][0]  # a stress times a length: psi in = lbf/in, in kJ/m^2
    assert energy["fibre_tension_kj_m2"] == pytest.approx(GF * lbf / 0.0254 / 1e3, rel=1e-9)


def test_the_committed_file_is_read_whole_and_what_a_slow_pull_does_not_use_is_named():
    deck, warned = read_text(FIXTURE.read_text(encoding="utf-8"), "mm-MPa", FIXTURE.name)
    assert not warned and softens(deck)
    damage = deck.materials["Invented-Tape"].hashin
    assert (damage.Xt, damage.Xc, damage.Yt, damage.Yc, damage.SL, damage.ST) == pytest.approx((2100e6, 1300e6, 60e6, 200e6, 85e6, 70e6))
    assert damage.energies == pytest.approx((120e3, 90e3, 1.5e3, 2.5e3))  # N/mm is kJ/m^2
    step = deck.steps[0]
    assert (step.procedure, step.time) == ("explicit", 1.5)
    moved = [b for b in step.boundaries if b.value != 0.0]
    assert len(moved) == 1 and moved[0].value == pytest.approx(3e-3) and moved[0].velocity == pytest.approx(2e-3)  # 2 mm/s for 1.5 s
    skipped = " ".join(deck.ignored_keywords)
    for words in ("*section controls", "*damage stabilization", "*density", "*bulk viscosity", "the mass and the rate of *dynamic, explicit"):
        assert words in skipped
    reading = import_model(FIXTURE.read_bytes(), FIXTURE.name, "mm-MPa")["reading"]
    assert reading["procedure"] == "explicit" and reading["materials"] == [{"name": "Invented-Tape", "kind": "lamina", "strengths": True, "softens": True}]
    assert reading["moves"] == [{"set": "Pulled", "dof": 1, "move": pytest.approx(3.0), "amplitude": None, "velocity": pytest.approx(2.0), "over": 1.5}]


def test_the_committed_file_is_followed_to_failure_and_says_what_its_one_mesh_cannot():
    """A clamped quasi-isotropic strip: the 90 degree plies crack first, then the 45s, and the 0 degree fibres end the rise. The
    explicit step with its velocity answers what the same model answers as a static step moved 3 mm."""
    answer = import_model(FIXTURE.read_bytes(), FIXTURE.name, "mm-MPa")
    json.dumps(answer)  # JSON-ready
    pull, said = pull_of(answer), answer["pull"]["progressive"]
    assert said["law"] == "crack band" and said["raised"] == "moves"
    reaction = answer["fields"]["summary"]["reaction"]  # the first solve, by the plate kernel, at the whole move with no ply failed
    assert reaction["set"] == "the moved region" and reaction["dof"] == 1
    assert pull["start_stiffness_n_per_mm"] * pull["stated_move_mm"] == pytest.approx(abs(reaction["value"]), rel=1e-3)
    order = [stage["what"] for stage in said["stages"]]
    begins = [what for what in order if "has begun over half of" not in what]
    assert begins[:5] == ["matrix tension begins in the 90 degree plies", "matrix tension begins in the 45 degree plies",
                         "matrix tension begins in the -45 degree plies", "the largest force", "fibre tension begins in the 0 degree plies"]
    # a crack that begins at a grip's corner has spread over its ply before the next plies' has, at a larger force (ADR-0205 amendment 6)
    assert order.index("matrix tension begins in the 90 degree plies") < order.index("matrix tension has begun over half of the 90 degree plies") \
        < order.index("matrix tension has begun over half of the 45 degree plies") < order.index("the largest force")
    assert 0.5 < pull["at_move_mm"] < pull["stated_move_mm"] and pull["first_failure"]["force_n"] < pull["largest_force_n"]
    # the plies are numbered as the file lists them, bottom first: [45/0/-45/90]s has its 90s at 4 and 5
    assert {e["ply"] for e in said["events"] if e["angle_degrees"] == 90.0} == {4, 5}
    assert {e["ply"] for e in said["events"] if e["angle_degrees"] == 0.0 and e["mode"] == "fibre tension"} == {2, 7}
    assert answer["pull"]["regions"] == [{"id": "All", "walls": ["All"], "plies": [
        {"angle_degrees": a, "material": "Invented-Tape"} for a in (45.0, 0.0, -45.0, 90.0, 90.0, -45.0, 0.0, 45.0)]}]
    # one mesh, the file's: never said settled
    check = answer["pull"]["checks"][0]
    assert said["ultimate_settled"] is False and check["settled"] is False and check["passed"] is True
    assert "the file's own mesh alone" in check["says"] and "the file's own mesh alone" in said["says"]
    assert "The model starts at a stiffness" in said["says"] and "part" not in said["says"] + check["says"]  # a file's model, not a part
    assert answer["pull"]["first_solve"] == FIRST_SOLVE
    assert said["fracture_energies"] == [{"material": "Invented-Tape", "fibre_tension_kj_m2": 120.0, "fibre_compression_kj_m2": 90.0,
                                          "matrix_tension_kj_m2": pytest.approx(1.5), "matrix_compression_kj_m2": pytest.approx(2.5), "from": "the file"}]
    text = FIXTURE.read_text(encoding="utf-8")
    static = text.replace("*Dynamic, Explicit\n, 1.5\n*Bulk Viscosity\n0.06, 1.2\n*Boundary, type=VELOCITY\nPulled, 1, 1, 2.",
                          "*Static\n*Boundary\nPulled, 1, 1, 3.")
    assert static != text
    same = pull_of(brought(static))
    assert same["curve"] == pull["curve"]


def test_the_pages_fixture_is_the_packages_answer_to_the_committed_file_today():
    """tests/fixtures/studio-import-pull is what the page's tests show of a model followed to failure (rewrite it with `uv run python
    tools/studio_tool.py import tests/fixtures/imported-pull/strip-hashin-explicit.inp --units mm-MPa --out
    ../tests/fixtures/studio-import-pull`, then remove its timings.json and summary.json)."""
    folder = Path(__file__).parents[2] / "tests" / "fixtures" / "studio-import-pull"
    kept = {name: json.loads((folder / f"{name}.json").read_text(encoding="utf-8")) for name in ("import", "preview", "fields", "explanation", "pull")}
    answer = import_model(FIXTURE.read_bytes(), FIXTURE.name, "mm-MPa")
    without_digest = lambda head: {**head, "reading": {k: v for k, v in head["reading"].items() if k != "sha256"}}  # noqa: E731
    assert without_digest(kept["import"]) == without_digest({key: answer[key] for key in ("state", "name", "units", "problem", "reading")})
    assert set(kept["fields"]) == set(answer["fields"]) and set(kept["fields"]["summary"]) == set(answer["fields"]["summary"])
    assert kept["preview"]["mesh"] == answer["preview"]["mesh"] and kept["preview"]["loads"] == answer["preview"]["loads"]
    mine, theirs = kept["pull"], answer["pull"]
    assert set(mine) == set(theirs) and set(mine["progressive"]) == set(theirs["progressive"])
    for key in ("regions", "shown_in", "first_solve", "analysis"):
        assert mine[key] == theirs[key], key
    assert mine["progressive"]["says"] == theirs["progressive"]["says"] and mine["checks"] == theirs["checks"]
    assert [s["what"] for s in mine["progressive"]["stages"]] == [s["what"] for s in theirs["progressive"]["stages"]]
    a, b = mine["progressive"]["moved"][0], theirs["progressive"]["moved"][0]
    assert [p["force_n"] for p in a["curve"]] == pytest.approx([p["force_n"] for p in b["curve"]], rel=1e-6)
    assert [p["move_mm"] for p in a["curve"]] == pytest.approx([p["move_mm"] for p in b["curve"]], rel=1e-6)


def test_hashins_matrix_compression_takes_the_files_transverse_shear_strength():
    """With ST the mode is Hashin's whole form; at ST half of F2c it is the quadratic one the kernel has without it; pressed across
    the fibres alone a ply fails at F2c whatever ST."""
    s = CARBON.strengths
    stress = np.array([[0.0, -s.F2c, 0.0], [0.0, -0.6 * s.F2c, 0.5 * s.F6], [30e6, 30e6, 20e6]])
    plain = hashin_ratios(stress, s)
    assert np.array_equal(hashin_ratios(stress, s, s.F2c / 2), plain)
    for across in (0.35 * s.F2c, 0.8 * s.F2c):
        found = hashin_ratios(stress, s, across)
        assert np.array_equal(found[:, :3], plain[:, :3]) and found[2, 3] == np.inf  # the other modes, and tension across, are untouched
        assert found[0, 3] == pytest.approx(1.0, rel=1e-12)
        s2, t12 = found[1, 3] * stress[1, 1], found[1, 3] * stress[1, 2]
        index = (s2 / (2 * across)) ** 2 + ((s.F2c / (2 * across)) ** 2 - 1) * s2 / s.F2c + (t12 / s.F6) ** 2
        assert index == pytest.approx(1.0, rel=1e-12)
    assert hashin_ratios(stress, s, 0.35 * s.F2c)[1, 3] > plain[1, 3] > hashin_ratios(stress, s, 0.8 * s.F2c)[1, 3]


def test_matrix_energies_stated_by_mode_are_matrix_tensions_whatever_its_shear():
    """A strip of plies at 60 degrees either way cracks in matrix tension with shear in it, in every element. Stated for the crack's
    opening and sliding, the energy it takes lies between the two; stated by mode, as a file states them, it is the first's."""
    took = {}
    for by_mode in (False, True):
        shell, stacks, held, _ = pulled_strip(1e-3, end_move=4e-4, angles=(60, -60, -60, 60))
        energies = Energies(400e3, 400e3, 300.0, 800.0, by_mode=by_mode)
        found = soften_to_failure(shell, stacks, [[energies] * 4, [energies] * 4], held)
        assert found.stopped == "traced"
        # per unit of crack area: a crack at 60 degrees through a square's middle opens over 2 / (cos 60 + sin 60 + sin 60 - cos 60)
        # of its side (Oliver's length), so each square carries sin 60 of its side of crack
        took[by_mode] = found.dissipated / (np.sin(np.radians(60)) * float(characteristic_lengths(shell).sum()) * 4 * PLY)
    assert took[True] == pytest.approx(300.0, rel=0.02)
    assert 1.5 * 300.0 < took[False] < 800.0


def test_an_amplitude_is_read_at_the_steps_end_and_its_area_moves_a_velocity():
    ramp = Amplitude(name="r", points=((0.0, 0.0), (1.0, 1.0), (3.0, 2.0)), line=1)
    smooth = Amplitude(name="s", points=((0.0, 0.0), (2.0, 1.0)), smooth=True, line=1)
    assert [ramp.at(t) for t in (-1.0, 0.5, 1.0, 2.0, 9.0)] == pytest.approx([0.0, 0.5, 1.0, 1.5, 2.0])
    assert [smooth.at(t) for t in (0.0, 1.0, 2.0, 5.0)] == pytest.approx([0.0, 0.5, 1.0, 1.0])
    assert smooth.at(0.5) == pytest.approx(0.25**3 * (10 - 15 * 0.25 + 6 * 0.25**2))
    assert ramp.area(3.0) == pytest.approx(0.5 + 3.0) and ramp.area(4.0) == pytest.approx(5.5) and ramp.area(0.5) == pytest.approx(0.125)
    assert smooth.area(2.0) == pytest.approx(1.0, rel=1e-9) and smooth.area(3.0) == pytest.approx(2.0, rel=1e-9)  # a smooth step's area is its chord's
    assert ramp.rises(3.0) and smooth.rises(1.0)
    assert not Amplitude(name="f", points=((0.0, 0.0), (1.0, 1.0), (2.0, 0.5)), line=1).rises(2.0)
    assert not Amplitude(name="h", points=((0.0, 0.2), (1.0, 1.0)), line=1).rises(1.0)


EXPLICIT = "*Dynamic, Explicit\n, 0.3"


@pytest.mark.parametrize(("change", "words"), [
    ({"material": f"*Damage Initiation, criterion=HASHIN, alpha=1.\n{XT}, {XC}, {YT}, {YC}, {SL}, {ST}"}, "alpha=1. (shear in the fibre tension mode) is not supported"),
    ({"material": "*Damage Initiation, criterion=MAXS\n1., 1., 1."}, "criterion 'MAXS' is not supported; HASHIN"),
    ({"material": f"*Damage Initiation, criterion=HASHIN\n{XT}, {XC}, {YT}, {YC}, {SL}"}, "takes one line `Xt, Xc, Yt, Yc, SL, ST`"),
    ({"material": f"*Damage Initiation, criterion=HASHIN\n{XT}, {XC}, {YT}, {YC}, {SL}, {ST}\n*Damage Evolution, type=DISPLACEMENT\n0.1, 0.1, 0.1, 0.1"},
     "type 'DISPLACEMENT' is not supported; ENERGY"),
    ({"material": f"*Damage Initiation, criterion=HASHIN\n{XT}, {XC}, {YT}, {YC}, {SL}, {ST}\n*Damage Evolution, type=ENERGY, softening=EXPONENTIAL\n1., 1., 1., 1."},
     "softening 'EXPONENTIAL' is not supported; LINEAR"),
    ({"material": "*Damage Evolution, type=ENERGY\n1., 1., 1., 1."}, "*Damage Evolution must follow the *Damage Initiation it belongs to"),
    ({"before": "*Section Controls, name=EC-1, max degradation=0.5"}, "max degradation=0.5 is not supported"),
    ({"moved": f"*Boundary, amplitude=Nowhere\nPulled, 1, 1, {MOVE}"}, "names the amplitude 'Nowhere', which the deck does not define"),
    ({"before": "*Amplitude, name=Back\n0., 0., 0.5, 1., 1., 0.4", "moved": f"*Boundary, amplitude=Back\nPulled, 1, 1, {MOVE}"},
     "does not start at nothing and only rise"),
    ({"before": "*Amplitude, name=Back\n0., 1., 1., -1.", "procedure": EXPLICIT, "moved": "*Boundary, type=VELOCITY, amplitude=Back\nPulled, 1, 1, 5."},
     "turns the velocity back"),
    ({"before": "*Amplitude, name=Wave, definition=PERIODIC\n1, 1., 0., 0.\n0., 1.", "moved": f"*Boundary, amplitude=Wave\nPulled, 1, 1, {MOVE}"},
     "definition 'PERIODIC' is not supported"),
    ({"procedure": EXPLICIT}, "in a *Dynamic, Explicit step a boundary that moves needs an amplitude or a velocity"),
    ({"moved": "*Boundary, type=VELOCITY\nPulled, 1, 1, 5."}, "type=VELOCITY is read in a *Dynamic, Explicit step"),
    ({"procedure": "*Dynamic\n0.01, 1."}, "*Dynamic without EXPLICIT (an implicit dynamic step) is not supported"),
    ({"procedure": EXPLICIT, "moved": "*Boundary, type=VELOCITY\nPulled, 1, 1, 5.", "loads": "*Cload\nCorner, 2, 1."},
     "a force or a pressure in a *Dynamic, Explicit step is not supported"),
])
def test_what_the_reader_does_not_take_of_damage_amplitudes_and_explicit_steps_is_refused_with_its_line(change, words):
    answer = brought(strip(**change))
    assert answer["state"] == "refused" and words in answer["problem"]["message"], answer["problem"]
    assert answer["problem"]["line"] is not None


COUPLED = ("*Node\n9001, 60., 6., 0.\n*Nset, nset=Ref\n9001,\n*Surface, type=NODE, name=End\nPulled, 1.\n"
           "*Coupling, constraint name=Grip, ref node=Ref, surface=End\n*Kinematic")


@pytest.mark.parametrize(("change", "words"), [
    ({"loads": "*Cload\nPulled, 1, 10."}, "it loads the model by forces or pressures"),
    ({"moved": ""}, "no boundary of it moves"),
    ({"moved": f"*Boundary\nPulled, 1, 1, {MOVE}\nPulled, 2, 4\nPulled, 6, 6\nPulled, 5, 5, 0.01", "held": HELD_CLAMPED}, "a boundary turned through an angle is not followed to failure"),
    ({"extra": COUPLED, "moved": f"*Boundary\nRef, 1, 1, {MOVE}\nRef, 4, 6", "held": HELD_CLAMPED}, "is left free in some direction"),
])
def test_a_softening_model_that_cannot_be_followed_is_read_and_drawn_and_says_why(change, words):
    answer = brought(strip(**change))
    assert answer["state"] == "read" and words in answer["problem"]["message"], answer["problem"]
    assert answer["preview"] is not None and "pull" not in answer


@pytest.mark.parametrize("held", [
    "*Boundary\nHeld, XSYMM\nCorner, 2, 2",
    "*Boundary\nHeld, 1, 1\nHeld, 5, 6\nCorner, 2, 2",
    "*Boundary\nHeld, 1, 6\nCorner, YSYMM",
])
def test_a_softening_model_cut_at_a_symmetry_plane_is_read_and_drawn_and_not_followed(held):
    """A break along the cut would take its energy twice (ADR-0205 amendment 9), whether the file names the cut or numbers it."""
    answer = brought(strip(held=held))
    said = json.dumps(answer)
    assert "cuts the model at a symmetry plane" in said and "would read too strong" in said and answer.get("pull") is None


def test_a_file_whose_break_starts_at_a_hole_or_a_notch_says_its_largest_force_may_read_high_and_an_even_strip_does_not():
    """ADR-0205 amendment 10: elements left out of the middle of a strip make a hole, those left out of its edge a notch."""
    def without(gone: set[int], a_section_each: bool = False) -> dict:
        lines, inside = [], False
        for line in strip(across=6, along=30).splitlines():
            inside = line.startswith("*Element") or (inside and not line.startswith("*"))
            if not (inside and line[0].isdigit() and int(line.split(",")[0]) in gone):
                lines.append(line)
        text = "\n".join(lines).replace("*Elset, elset=All, generate\n1, 180, 1", "*Elset, elset=All\n" + "\n".join(
            f"{n}," for n in range(1, 181) if n not in gone))
        if a_section_each:  # as some programs write a laminate
            begins, ends = text.index("*Elset, elset=All"), text.index("*End Part")
            layers = "\n".join(line for line in text[begins:ends].splitlines() if "Tape" in line)
            text = text[:begins] + "".join(f"*Elset, elset=E{n}\n{n},\n*Shell Section, elset=E{n}, composite\n{layers}\n"
                                           for n in range(1, 181) if n not in gone) + text[ends:]
        return brought(text)["pull"]

    for gone in ({75, 76}, {15}):
        pull = without(gone)
        said, check = pull["progressive"], next(c for c in pull["checks"] if c["name"] == "ultimate load")
        assert said["break_starts_at_one_place"] is True and said["may_read_high_measured_percent"] == round(100 * ONE_PLACE_HIGH)
        assert not said["ultimate_settled"] and not said["mesh_settled"]
        for words in (said["says"], check["says"]):
            assert words.count("may read high, by about 70 % on one plate checked and maybe more on others") == 1 and "had settled" not in words
    assert without({75, 76}, a_section_each=True)["progressive"]["break_starts_at_one_place"] is True
    even = without(set())
    assert even["progressive"]["break_starts_at_one_place"] is False and "may read high" not in json.dumps(even)


def test_a_ply_without_energies_beside_ones_that_soften_is_refused_by_name():
    text = strip().replace("*Shell Section, elset=All, composite\n0.2, 3, Tape, 0", "*Shell Section, elset=All, composite\n0.2, 3, Plain, 0")
    text = text.replace("*Material, name=Tape", f"*Material, name=Plain\n*Elastic, type=LAMINA\n{E1}, {E2}, {NU}, {G12}, {G12}, 3000.\n"
                                                 f"*Fail Stress\n{XT}, {XC}, {YT}, {YC}, {SL}\n*Material, name=Tape")
    answer = brought(text)
    assert answer["state"] == "read" and "material 'Plain' states no damage with fracture energies" in answer["problem"]["message"]


def test_a_grip_moved_through_its_coupling_pulls_as_the_same_nodes_moved_themselves():
    """A reference node held in all six directions and moved along x carries its coupled end as a rigid body: the end's nodes then
    move as they do when the file moves them itself and holds their other directions."""
    through = pull_of(brought(strip(angles=(45.0, 0.0, -45.0, 90.0, 90.0, -45.0, 0.0, 45.0), extra=COUPLED, held=HELD_CLAMPED,
                                    moved=f"*Boundary\nRef, 1, 1, {MOVE}\nRef, 2, 6")))
    direct = pull_of(brought(strip(angles=(45.0, 0.0, -45.0, 90.0, 90.0, -45.0, 0.0, 45.0), held=HELD_CLAMPED,
                                   moved=f"*Boundary\nPulled, 1, 1, {MOVE}\nPulled, 2, 6")))
    assert through["support"] == "End" and direct["support"] == "Pulled"
    assert [p["force_n"] for p in through["curve"]] == pytest.approx([p["force_n"] for p in direct["curve"]], rel=1e-9)


def test_damage_that_only_begins_gives_the_plies_their_strengths_and_nothing_is_followed():
    """`*Damage Initiation` without an evolution softens nothing: its strengths are the ply's, the model is solved once, and its
    first ply failure is judged by them."""
    begins = f"*Damage Initiation, criterion=HASHIN\n{XT}, {XC}, {YT}, {YC}, {SL}, {ST}"
    answer = brought(strip(material=begins))
    stated = brought(strip(material=f"*Fail Stress\n{XT}, {XC}, {YT}, {YC}, {SL}"))
    assert answer["state"] == stated["state"] == "solved" and "pull" not in answer
    assert answer["reading"]["materials"][0] == {"name": "Tape", "kind": "lamina", "strengths": True, "softens": False}
    assert answer["preview"]["material"]["strengths"] == stated["preview"]["material"]["strengths"] == {
        "F1t": XT, "F1c": XC, "F2t": YT, "F2c": YC, "F6": SL}
    assert answer["fields"]["summary"]["fpf"]["max_stress"]["factor"] == pytest.approx(stated["fields"]["summary"]["fpf"]["max_stress"]["factor"], rel=1e-12)
    assert answer["fields"]["summary"]["fpf"]["max_stress"]["factor"] == pytest.approx(XT / E1 * LENGTH / MOVE, rel=2e-3)


def test_a_model_moved_along_x_answers_with_its_moved_boundarys_reaction():
    """Held along y at both ends and moved along x, a model is not a coupon pulled along y that carries nothing: its answer is the
    force on the boundary that moves, along its move."""
    summary = brought(strip(material=f"*Fail Stress\n{XT}, {XC}, {YT}, {YC}, {SL}", held=HELD_CLAMPED,
                            moved=f"*Boundary\nPulled, 1, 1, {MOVE}\nPulled, 2, 6"))["fields"]["summary"]
    assert summary["applied"]["control"] == "displacement" and summary["applied"]["dof"] == 1 and summary["applied"]["value"] == pytest.approx(MOVE)
    assert summary["reaction"]["set"] == "the moved region" and summary["reaction"]["dof"] == 1
    assert abs(summary["reaction"]["value"]) == pytest.approx(E1 * AREA / LENGTH * MOVE, rel=0.02)  # clamped ends stiffen it a little


def test_an_explicit_step_without_damage_is_the_static_solve_of_the_same_move():
    material = f"*Fail Stress\n{XT}, {XC}, {YT}, {YC}, {SL}"
    slow = brought(strip(material=material, procedure="*Dynamic, Explicit\n, 0.5", moved=f"*Boundary, type=VELOCITY\nPulled, 1, 1, {MOVE / 0.5}"))
    static = brought(strip(material=material))
    assert slow["state"] == static["state"] == "solved" and slow["reading"]["procedure"] == "explicit"
    assert slow["fields"]["summary"]["reaction"]["value"] == pytest.approx(static["fields"]["summary"]["reaction"]["value"], rel=1e-9)


def test_a_reader_error_names_the_line_of_a_wrong_damage_value():
    with pytest.raises(DeckError, match=r"line \d+: every fracture energy of \*Damage Evolution must be above zero"):
        parse_deck(strip(material=f"*Damage Initiation, criterion=HASHIN\n{XT}, {XC}, {YT}, {YC}, {SL}, {ST}\n*Damage Evolution, type=ENERGY\n1., 0., 1., 1."))
    assert follow is not None
