"""A stepped patch repair's bond followed until it lets go (ADR-0140): the model built from the repair, held four ways, and
the answer read from its path.

- Its elements, load and holds are the elastic solve's: on CalculiX's own model, this package's plane elements return
  CalculiX's strains.
- Its pairs are the stepped lap's adhesive: held to the lap's assumptions, the bond first softens at the load of the lap's
  closed form (fea/checks/repair_cases/, worked without the engine in engine/validation/closed_forms.py).
- With the bond whole, the patch carries what it carries in CalculiX's slice, where the adhesive is solid elements.
- A coarser mesh gives the same loads.
- Where the patch's plies may part (ADR-0200), asked for by the plies' run, the slice is split along every length the engine
  gives and paired there with no gap, and the rest of the model is the same.

The path follower itself is held to exact fracture answers in test_bond_solver.py."""

import importlib.util
import json
import tomllib
from pathlib import Path

import numpy as np
import pytest

from anisotropy_engine.repair import regions as repair_regions
from anisotropy_engine.repair import interfaces, repair_from_dict, resin_stiffness
from anisotropy_engine.repair.description import DELAMINATION_PENALTY
from anisotropy_fea.bond_solver import element_strains
from anisotropy_fea.calculix import find_ccx
from anisotropy_fea.repair_bond import (
    FINE_PER_BONDLINE, LET_GO_FALL, PLANE, REPORT, BondRunError, bond_answer, bond_law, bond_report, build_bond_model, elastic_slice, follow_bond,
    headline, interface_law, main, run_bond,
)
from anisotropy_fea.repair_model import build_slice_model, run_slice_model, slice_answer

ROOT = Path(__file__).parents[2]
ENGINE = ROOT / "engine"
EXAMPLE = ENGINE / "examples" / "example-patch-repair.toml"
STRIP = ENGINE / "validation" / "patch_repair_cases" / "constructed-external-strip-patch-of-another-material.toml"
THROUGH = ENGINE / "validation" / "patch_repair_cases" / "constructed-cross-ply-patch-through-every-ply.toml"
HELD = ROOT / "fea" / "checks" / "repair_cases" / "constructed-external-strip-held-to-the-stepped-laps-assumptions.toml"
BOND = {"adhesive.peel_strength": 40.0, "adhesive.peel_energy": 0.5, "adhesive.shear_energy": 2.0}  # round numbers of our own, beside a case's shear strength
SOLVE = {"parent.nu23": 0.4, "patch.nu23": 0.4, "adhesive.poisson": 0.35}  # what the engine's cases leave out and a solve needs
MM, MPA, PER_MM = 1e-3, 1e6, 1e3
needs_ccx = pytest.mark.skipif(find_ccx() is None, reason="CalculiX not found: set ANISOTROPY_CCX or put ccx on PATH (docs/installation-fea-tools.md)")


def table(path: Path = EXAMPLE, **changes) -> dict:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    data.pop("expected", None)
    data.pop("solve", None)
    for where, value in changes.items():
        name, key = where.split(".")
        if value is None:
            data[name].pop(key)
        elif name in data and (name != "patch" or "E1" in data[name]):  # a patch of the laminate's material states no constants of its own
            data[name][key] = value
    return data


def stated(path: Path = EXAMPLE, **changes):
    return repair_from_dict(table(path, **changes))


@pytest.fixture(scope="module")
def example():
    return run_bond(stated()[0])


# ---------------------------------------------------------------- the model


def test_the_bond_is_refused_without_its_six_numbers():
    bare, _ = stated(**{"adhesive.peel_strength": None, "adhesive.shear_energy": None, "parent.nu23": None})
    with pytest.raises(BondRunError, match="needs the laminate ply's constants through the thickness.*; the bond's peel strength; the bond's fracture energy in shear"):
        build_bond_model(bare)
    # 30 MPa on a bondline of 1000 MPa and 0.1 mm holds 0.045 N/mm when it reaches its strength
    weak, _ = stated(**{"adhesive.shear_energy": 0.04})
    with pytest.raises(BondRunError, match="shear energy is under the energy it holds when it reaches its shear strength: it must be above 45 J/m\\^2"):
        build_bond_model(weak)
    with pytest.raises(BondRunError, match="hold must be one of"):
        build_bond_model(stated()[0], hold="nowhere")
    # a refusal states its numbers in the repair file's units (ADR-0140 amendment 3): a fracture energy is a force per length there
    with pytest.raises(BondRunError, match="shear energy is under the energy it holds when it reaches its shear strength: it must be above 0.045 N/mm"):
        build_bond_model(weak, units="mm-MPa")
    with pytest.raises(BondRunError, match="it must be above 0.257 lb/in"):
        build_bond_model(weak, units="US")
    with pytest.raises(BondRunError, match="units must be one of"):
        build_bond_model(stated()[0], units="furlongs")


def test_the_law_is_the_adhesives_stiffness_over_the_bondlines_thickness_with_its_strengths_and_energies():
    law = bond_law(stated()[0])
    assert law.shear_stiffness == pytest.approx(1000e6 / 0.1e-3)
    modulus = 2 * 1000e6 * 1.35  # E = 2 G (1 + nu); kept from straining in its plane it is E (1 - nu) / ((1 + nu) (1 - 2 nu))
    assert law.peel_stiffness == pytest.approx(modulus * 0.65 / (1.35 * 0.30) / 0.1e-3)
    assert (law.shear_strength, law.peel_strength, law.shear_energy, law.peel_energy) == pytest.approx((30e6, 40e6, 2000.0, 500.0))
    assert law.final_slip == pytest.approx(0.1333e-3, rel=1e-3) and law.final_opening == pytest.approx(0.025e-3)


def test_the_models_pairs_are_the_flat_bondline_and_its_load_is_one_newton_per_metre():
    repair, _ = stated()
    built = build_bond_model(repair)
    model, mesh = built.model, built.mesh
    assert not any(mesh.regions[index].kind == "adhesive" for index in mesh.region)  # the adhesive is the pairs, not elements
    assert [stretch.name for stretch in built.stretches] == ["Adhesive on the floor", "Adhesive on the ledge of step 3", "Adhesive on the ledge of step 2",
                                                             "Adhesive on the ledge of step 1", "Adhesive under the cover plies"]
    # each ledge's bond is its 12.5 mm less the bondline's width under the cut face at its end; the cover's overlap is whole
    lengths = [model.weight[stretch.pairs].sum() / MM for stretch in built.stretches]
    assert lengths == pytest.approx([12.4, 12.4, 12.4, 12.4, 12.5], rel=1e-9) and built.bond_length_m == pytest.approx(62.1 * MM)
    assert np.array_equal(np.sort(np.concatenate([stretch.pairs for stretch in built.stretches])), np.arange(len(model.weight)))
    # a pair is a node of the laminate's and the node above it on the patch's side, one bondline higher
    under, over = model.nodes[model.under], model.nodes[model.over]
    assert under[:, 0] == pytest.approx(over[:, 0], abs=1e-12) and over[:, 1] - under[:, 1] == pytest.approx(0.1 * MM, rel=1e-9)
    for stretch in built.stretches:
        assert np.all(np.diff(built.pair_r_m[stretch.pairs]) > 0)
    assert built.end_load[0::2].sum() == pytest.approx(1.0) and not built.end_load[1::2].any()
    assert built.fine_m <= 0.1 * MM / FINE_PER_BONDLINE


@needs_ccx
@pytest.mark.parametrize("options", [{}, {"cut_faces": "bonded"}], ids=["open", "bonded"])
def test_on_calculixs_own_model_our_plane_elements_return_calculixs_strains(options):
    """The elastic slice of ADR-0132, solved twice on the same nodes and elements: by CalculiX, and by the plane elements,
    the load and the holds the bond's model is made of. CalculiX prints seven figures."""
    repair, load = stated()
    model = build_slice_model(repair, load, **options)
    theirs, ours = run_slice_model(model), elastic_slice(model)
    assert np.abs(ours.strain - theirs.strain).max() < 2e-6 * np.abs(theirs.strain).max()
    assert np.abs(ours.stress - theirs.stress).max() < 2e-6 * np.abs(theirs.stress).max()
    a, b = slice_answer(model, theirs), slice_answer(model, ours)
    assert b.elastic_limit_load == pytest.approx(a.elastic_limit_load, rel=1e-6) and b.peak_peel.value_pa == pytest.approx(a.peak_peel.value_pa, rel=1e-6)


def test_held_to_the_laps_assumptions_the_bond_first_softens_at_the_laps_elastic_limit_load():
    """The stepped lap of ADR-0130 is rods joined by springs in shear. With every Poisson's ratio zero, the plies all but
    rigid in shear through their thickness and no node free to move through the thickness, the bond's model is that, and its
    pairs are the lap's springs exactly: the load at which the first pair reaches the shear strength is the closed form's
    elastic limit load, and the shear stress at the bond's outer end is the closed form's."""
    case = tomllib.loads(HELD.read_text(encoding="utf-8"))
    expected = case["expected"]
    repair, load = stated(HELD, **BOND)
    built = build_bond_model(repair, hold="everywhere")
    path, _ = follow_bond(built, steps=1)
    assert path.onset_load / PER_MM == pytest.approx(expected["elastic_limit_load"], rel=1e-4)
    first = path.points[0]
    _, slip = built.model.jumps(first.displacement / first.load)  # per newton per metre, the bond whole
    shear = -built.law.shear_stiffness * slip * load
    (stretch,) = built.stretches
    assert built.pair_r_m[stretch.pairs][[0, -1]] == pytest.approx([10 * MM, 55 * MM])  # from the hole's edge to the patch's
    assert shear[stretch.pairs][0] / MPA == pytest.approx(expected["peak_shear"], rel=1e-4)
    assert shear[stretch.pairs][-1] / MPA == pytest.approx(expected["shear_at_ends"][0][0], rel=1e-4)
    assert not np.abs(built.model.jumps(first.displacement)[0]).max() > 0  # nothing peels when nothing moves through the thickness


@pytest.mark.parametrize("bondline", [0.5, 0.9])
def test_a_bondline_thicker_than_a_ply_is_one_bond_through_its_whole_thickness(bondline):
    """The grid gives a bondline thicker than a ply more than one element through its thickness (here three and five, on
    plies of 0.2 mm). The bond is the whole stack: its pairs join the laminate's top to the patch's bottom, one bondline
    apart, and held to the lap's assumptions it first softens at the load of the lap's closed form for that bondline, worked
    without the engine (ADR-0140 amendment 3). Before, such a repair was refused as having no flat bondline."""
    spec = importlib.util.spec_from_file_location("closed_forms", ENGINE / "validation" / "closed_forms.py")
    closed_forms = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(closed_forms)
    case = tomllib.loads(HELD.read_text(encoding="utf-8"))
    case["adhesive"]["thickness"] = bondline
    expected = closed_forms.external_patch_repair(case)
    repair, _ = stated(HELD, **BOND, **{"adhesive.thickness": bondline})
    built = build_bond_model(repair, hold="everywhere")
    under, over = built.model.nodes[built.model.under], built.model.nodes[built.model.over]
    assert under[:, 0] == pytest.approx(over[:, 0], abs=1e-12) and over[:, 1] - under[:, 1] == pytest.approx(bondline * MM, rel=1e-9)
    assert built.bond_length_m == pytest.approx(45 * MM, rel=1e-9)  # from the hole's edge to the patch's, as with a thin bondline
    path, _ = follow_bond(built, steps=1)
    assert path.onset_load / PER_MM == pytest.approx(expected["elastic_limit_load"], rel=1e-4)


def test_a_panel_too_short_round_its_repair_is_refused_before_the_path_is_followed(monkeypatch):
    """The far-field check needs only the elastic state, so it is made before the path (ADR-0140 amendment 3): the run asks
    for one state, and refuses, where before it followed the whole path first."""
    import anisotropy_fea.repair_bond as module

    asked = []
    follow = module.follow

    def counted(model, *, steps, **options):
        asked.append(steps)
        return follow(model, steps=steps, **options)

    monkeypatch.setattr(module, "follow", counted)
    short, _ = stated(**{"parent.layup": [0, 90, 90, 0], "steps.count": 2, "steps.length": 5.0, "damage.diameter": 8.0, "cover.overlap": 1.0,
                         "panel.length": 34.0, "panel.width": 60.0})
    with pytest.raises(BondRunError, match="the panel is too short around the repair for this model; give a longer panel"):
        run_bond(short)
    assert asked == [1]


def test_a_run_out_of_its_time_is_read_as_far_as_it_was_followed_and_says_so(example):
    """A run given less time than its path takes is not lost (ADR-0140 amendment 4): the path ends at the first state
    reached after its time, says it ended by "time", names no load at which the bond lets go, and keeps the onset."""
    short = run_bond(stated()[0], seconds=0.0)
    assert short.ended == "time" and short.let_go is None and len(short.path.points) == 2
    assert short.onset.load == pytest.approx(example.onset.load, rel=1e-12)
    assert short.largest.load == pytest.approx(short.onset.load, rel=1e-2) and short.largest.load < example.let_go.load  # one step from the first state
    report = bond_report(short, "mm-MPa")
    assert report["ended"] == "time" and report["let_go"] is None
    assert headline(report).endswith("the path was not followed to a load at which the bond lets go: the time the run was given came first")
    assert example.ended == "let_go" and run_bond(stated()[0], seconds=3600.0).ended == "let_go"


def test_a_slice_larger_than_the_run_takes_is_refused_before_it_is_meshed(monkeypatch):
    """With a limit on its elements (the page's, ADR-0140 amendment 4) a slice past it is refused in words that say what
    makes it large: one far past it before the mesh is made, one a little past it once its elements are counted."""
    import anisotropy_fea.repair_bond as module

    meshed = []
    slice_mesh = module.slice_mesh
    monkeypatch.setattr(module, "slice_mesh", lambda *args, **options: meshed.append(1) or slice_mesh(*args, **options))
    with pytest.raises(BondRunError, match=r"The slice would have more than 320,000 elements, and the bond's run takes at most 100\. .*lengthen the steps or shorten the panel"):
        build_bond_model(stated(**{"panel.length": 1.0e6})[0], most_elements=100)
    assert meshed == []
    with pytest.raises(BondRunError, match=r"The slice would have 3,045 elements, and the bond's run takes at most 3,000\."):
        build_bond_model(stated()[0], most_elements=3000)
    assert meshed == [1]
    assert len(build_bond_model(stated()[0], most_elements=3045).model.elements) == 3045


@needs_ccx
def test_over_a_pocket_filled_with_resin_the_bond_is_pairs_too_and_the_patch_carries_what_calculix_gives():
    """ADR-0199: the adhesive over a pocket's resin is a flat bond like the floor's: its pairs join the resin's top to the
    patch, and with the bond whole the patch carries what it carries in CalculiX's slice, the resin solved there too."""
    data = table()
    data["pocket"] = {"fill": "resin", "E": 3800.0, "nu": 0.35}
    repair, load = repair_from_dict(data)
    built = build_bond_model(repair)
    model, mesh = built.model, built.mesh
    assert [stretch.name for stretch in built.stretches] == ["Adhesive over the resin", "Adhesive on the ledge of step 3", "Adhesive on the ledge of step 2",
                                                             "Adhesive on the ledge of step 1", "Adhesive under the cover plies"]
    # over the resin the bond runs to the open face's edge, where the resin under it ends, as the floor's bond ends under a cut
    # face's adhesive; each ledge's is its 12.5 mm less the bondline's width under the cut face at its end
    lengths = [model.weight[stretch.pairs].sum() / MM for stretch in built.stretches]
    assert lengths == pytest.approx([12.4, 12.4, 12.4, 12.4, 12.5], rel=1e-9) and built.bond_length_m == pytest.approx(62.1 * MM)
    over = built.stretches[0].pairs
    floor = repair.thickness_m - repair.depth_m
    assert model.nodes[model.under[over], 1] == pytest.approx(floor + repair.group_thickness_m, rel=1e-12)  # on the resin's top
    resin = np.array([mesh.regions[index].kind == "resin" for index in mesh.region])
    assert resin.any() and np.allclose(built.solid[next(i for i, part in enumerate(mesh.regions) if part.kind == "resin")],
                                       resin_stiffness(repair.pocket))
    theirs = slice_answer(*(lambda model: (model, run_slice_model(model)))(build_slice_model(repair, load)))
    path, _ = follow_bond(built, steps=1)
    first = path.points[0]
    strain = element_strains(model.nodes, model.elements, first.displacement * load / first.load)
    stress = np.empty(len(strain))
    for index, matrix in enumerate(built.solid):
        rows = mesh.region == index
        stress[rows] = strain[rows] @ matrix[0, PLANE] + matrix[0, 1] * built.width[rows] * load
    kinds = np.array([part.kind for part in mesh.regions])[mesh.region]
    rows = np.isin(kinds, ("patch", "cover"))
    height = np.diff(mesh.z_lines_m)[mesh.cell[:, 1]]
    patch = np.bincount(mesh.cell[rows, 0], weights=(stress * height)[rows], minlength=len(mesh.r_lines_m) - 1)
    stations = (mesh.r_lines_m[:-1] + mesh.r_lines_m[1:]) / 2
    for middle in (6.25, 18.75, 31.25, 43.75, 56.25):
        ours, want = np.interp(middle * MM, stations, patch), np.interp(middle * MM, theirs.stations_m, theirs.patch_force)
        assert abs(ours - want) < 0.003 * load, middle


@needs_ccx
def test_with_the_bond_whole_the_patch_carries_what_it_carries_in_calculixs_slice():
    """Pairs in place of the adhesive's elements leave the load's path as it was. Midway along every step the patch's force
    is CalculiX's within a third of a percent of the load. At a step's end the two differ, as they should: a solid adhesive's
    shear stress falls to nothing at its free end, a pair's is largest there."""
    repair, load = stated()
    theirs = slice_answer(*(lambda model: (model, run_slice_model(model)))(build_slice_model(repair, load)))
    built = build_bond_model(repair)
    path, _ = follow_bond(built, steps=1)
    first = path.points[0]
    displacement = first.displacement * load / first.load
    mesh, model = built.mesh, built.model
    strain = element_strains(model.nodes, model.elements, displacement)
    stress = np.empty(len(strain))
    for index, matrix in enumerate(built.solid):
        rows = mesh.region == index
        stress[rows] = strain[rows] @ matrix[0, PLANE] + matrix[0, 1] * built.width[rows] * load
    kinds = np.array([part.kind for part in mesh.regions])[mesh.region]
    rows = np.isin(kinds, ("patch", "cover"))
    height = np.diff(mesh.z_lines_m)[mesh.cell[:, 1]]
    patch = np.bincount(mesh.cell[rows, 0], weights=(stress * height)[rows], minlength=len(mesh.r_lines_m) - 1)
    stations = (mesh.r_lines_m[:-1] + mesh.r_lines_m[1:]) / 2
    for middle in (6.25, 18.75, 31.25, 43.75, 56.25):
        ours, want = np.interp(middle * MM, stations, patch), np.interp(middle * MM, theirs.stations_m, theirs.patch_force)
        assert abs(ours - want) < 0.003 * load, middle
    assert abs(np.interp(6.25 * MM, stations, patch) / load - 0.534) < 0.005  # over the floor the patch carries a little over half the load


# ---------------------------------------------------------------- the example repair followed until its bond lets go


def test_the_example_repairs_bond_softens_over_a_third_of_its_length_and_then_lets_go(example):
    """The mesh study behind the numbers is in ADR-0140: over eight meshes the load at which the bond lets go stays within
    0.3 % and the load of first softening settles within 0.5 % from a quarter of the bondline's thickness beside each edge
    (0.6 % since each pair's slip takes its bondline's turn, amendment 5, which moved it from 182.8 N/mm)."""
    answer = example
    assert answer.ended == "let_go" and answer.let_go is not None
    assert answer.onset.load / PER_MM == pytest.approx(209.0, abs=1.5)
    stretch = answer.stretch_of(answer.onset_pair)
    # the first point to soften is the outer end of the second step's ledge, in shear, the bond pressed together there
    assert stretch.name == "Adhesive on the ledge of step 2" and answer.built.pair_r_m[answer.onset_pair] / MM == pytest.approx(37.35, abs=0.05)
    assert abs(answer.onset.shear_pa[answer.onset_pair]) == pytest.approx(30e6, rel=1e-6) and answer.onset.peel_pa[answer.onset_pair] < 0
    assert answer.let_go.load / PER_MM == pytest.approx(1321.0, abs=7.0)
    assert answer.let_go.load > 6 * answer.onset.load  # first softening is far below the load the bond takes
    assert answer.softening_m(answer.let_go) / MM == pytest.approx(18.7, abs=0.6) and answer.parted_m(answer.let_go) == 0.0
    assert answer.softening_m(answer.onset) == 0.0 and answer.onset.spent == 0.0 and answer.let_go.spent > 0
    assert answer.largest.load == answer.let_go.load and answer.last.load < (1 - LET_GO_FALL) * answer.let_go.load
    # nowhere is the bond over its strengths
    for state in (answer.onset, answer.let_go, answer.last):
        over = (np.maximum(state.peel_pa, 0) / 40e6) ** 2 + (state.shear_pa / 30e6) ** 2
        assert over.max() < 1 + 1e-6
    assert answer.far_field_error < 1e-6 and answer.equilibrium_error < 1e-8
    assert answer.loads[0] == 0.0 and answer.end_movements_m[0] == 0.0 and len(answer.loads) == len(answer.path.points) + 1
    # up to the onset the end moves in proportion to the load
    assert answer.end_movements_m[1] / answer.loads[1] == pytest.approx(answer.onset.end_movement_m / answer.onset.load, rel=1e-9)


def test_a_coarser_mesh_gives_the_same_loads(example):
    coarse = run_bond(stated()[0], fine_m=0.1 * MM)  # the bondline's thickness beside each edge, four times the usual
    assert len(coarse.built.model.weight) < 0.8 * len(example.built.model.weight)
    assert coarse.let_go.load == pytest.approx(example.let_go.load, rel=0.005)
    assert coarse.onset.load == pytest.approx(example.onset.load, rel=0.04)
    assert coarse.softening_m(coarse.let_go) == pytest.approx(example.softening_m(example.let_go), rel=0.05)


def test_the_report_is_in_the_files_units_and_says_what_the_load_is_not(example):
    report = bond_report(example, "mm-MPa")
    json.dumps(report)  # plain numbers and words only
    assert report["units"] == {"length": "mm", "stress": "MPa", "force": "N/mm", "energy": "N/mm", "stiffness": "MPa/mm"}
    assert report["law"]["shear_stiffness"] == pytest.approx(1e4) and report["law"]["peel_energy"] == pytest.approx(0.5)
    assert report["law"]["final_slip"] == pytest.approx(0.1333, rel=1e-3) and report["law"]["onset_slip"] == pytest.approx(0.003)
    assert report["model"]["pairs"] == len(example.built.model.weight) and report["model"]["bond_length"] == pytest.approx(62.1)
    assert report["onset"]["part"] == "Adhesive on the ledge of step 2" and report["onset"]["step"] == 2 and abs(report["onset"]["shear"]) == pytest.approx(30.0)
    assert report["let_go"]["load"] == pytest.approx(example.let_go.load / PER_MM) and report["let_go"]["parted_length"] == 0.0
    lines = report["let_go"]["lines"]
    assert [line["name"] for line in lines] == [stretch.name for stretch in example.built.stretches]
    assert sum(line["softening_length"] for line in lines) == pytest.approx(report["let_go"]["softening_length"])
    assert all(len(line["r"]) == len(line["shear"]) == len(line["peel"]) == len(line["damage"]) for line in lines)
    curve = report["curve"]
    assert curve["load"][0] == 0.0 and max(curve["load"]) == pytest.approx(report["let_go"]["load"])
    assert len(curve["end_movement"]) == len(curve["damaged_length"]) == len(curve["parted_length"]) == len(curve["load"])
    assert curve["damaged_length"][0] == 0.0 and np.all(np.diff(curve["damaged_length"]) >= 0), "damage is never undone"
    assert report["let_go"]["damaged_length"] == pytest.approx(report["let_go"]["softening_length"] + report["let_go"]["parted_length"])
    assert curve["damaged_length"][-1] == pytest.approx(report["last"]["damaged_length"])
    assert report["ended"] == "let_go" and report["last"]["most_damaged"]["damage"] > 0.9
    line = headline(report)
    assert line.startswith("The bond first softens at 209 N/mm") and "in this model it lets go at 13" in line
    assert line.endswith("Not the repair's strength: the plies are not checked for damage")
    inch = bond_report(example, "psi")
    assert inch["let_go"]["load"] == pytest.approx(report["let_go"]["load"] / 0.175126835, rel=1e-6) and inch["units"]["energy"] == "lb/in"
    with pytest.raises(BondRunError, match="units must be one of"):
        bond_report(example, "furlongs")


def kept_run(name: str) -> dict:
    return json.loads((ROOT / "tests" / "fixtures" / "repair" / f"{name}-bond.json").read_text(encoding="utf-8"))


def same_run(kept: dict, report: dict) -> None:
    """The run the page's tests draw (tests/fixtures/repair/, written by scripts/repair-choices.py) is what the solver gives today:
    the model and the law to the last figure, the loads to the digits the page prints. The path's states are not counted: a
    step that settles in one more iteration on another machine moves them."""
    for key in ("elements", "nodes", "pairs", "bond_length", "element_size", "fine_size"):
        assert kept["report"]["model"][key] == pytest.approx(report["model"][key], rel=1e-9), key
    assert kept["report"]["law"] == pytest.approx(report["law"], rel=1e-9) and kept["report"]["units"] == report["units"]
    assert kept["report"]["onset"]["load"] == pytest.approx(report["onset"]["load"], rel=1e-6) and kept["report"]["onset"]["part"] == report["onset"]["part"]
    assert kept["report"]["let_go"]["load"] == pytest.approx(report["let_go"]["load"], rel=1e-3)
    assert kept["report"]["let_go"]["softening_length"] == pytest.approx(report["let_go"]["softening_length"], rel=0.02)
    assert kept["report"]["ended"] == report["ended"] and kept["run_id"] is None
    assert kept["headline"].split(";")[0] == headline(report).split(";")[0]


def test_the_examples_run_the_pages_tests_draw_is_what_the_solver_gives(example):
    same_run(kept_run("example"), bond_report(example, "mm-MPa"))


def test_the_external_examples_run_the_pages_tests_draw_is_what_the_solver_gives_and_a_coarser_mesh_agrees():
    """The patch bonded on top over a hole: the bond softens first at the patch's edge and lets go with two thirds of it softening."""
    repair = stated(ENGINE / "examples" / "example-external-patch-repair.toml")[0]
    answer = run_bond(repair)
    report = bond_report(answer, "mm-MPa")
    same_run(kept_run("external"), report)
    assert report["onset"]["part"] == "Adhesive under the patch" and report["onset"]["r"] == pytest.approx(52.5)
    assert report["onset"]["load"] == pytest.approx(170.7, abs=1.5) and report["let_go"]["load"] == pytest.approx(866.9, abs=5.0)
    coarse = run_bond(repair, fine_m=0.1 * MM)
    assert coarse.let_go.load == pytest.approx(answer.let_go.load, rel=0.005) and coarse.onset.load == pytest.approx(answer.onset.load, rel=0.04)


def test_a_path_that_ends_before_the_load_falls_says_so():
    built = build_bond_model(stated()[0], fine_m=0.1 * MM)
    path, seconds = follow_bond(built, steps=3)
    answer = bond_answer(built, path, seconds)
    assert answer.let_go is None and answer.ended == "steps" and answer.largest.load == path.peak.load
    line = headline(bond_report(answer, "mm-MPa"))
    assert "lets go" not in line.split(";")[0] and "the largest load reached is" in line and "the run's limit of steps came first" in line


@pytest.mark.parametrize("path, softens_at, lets_go", [(STRIP, 204.7, 602.7), (THROUGH, 50.0, 312.2)], ids=["external", "through"])
def test_the_other_kinds_of_repair_are_followed_too(path, softens_at, lets_go):
    """A strip patch bonded on top over a hole, whose bond parts first at the hole's edge, and a flush patch through every
    ply. The loads are this model's own, kept so that a change to it shows."""
    answer = run_bond(stated(path, **SOLVE, **BOND)[0])
    assert answer.ended == "let_go"
    assert answer.onset.load / PER_MM == pytest.approx(softens_at, rel=0.01) and answer.let_go.load / PER_MM == pytest.approx(lets_go, rel=0.01)
    assert answer.equilibrium_error < 1e-8


# ---------------------------------------------------------------- the command line


def test_the_command_follows_a_repair_file_and_keeps_the_report(tmp_path, capsys):
    source = tmp_path / "repair.json"
    source.write_text(json.dumps(table()), encoding="utf-8")
    assert main([str(source), "--fine", "0.1", "--out", str(tmp_path / "out")]) == 0
    printed = capsys.readouterr().out
    assert "Example stepped patch repair" in printed and "pairs along 62.1 mm of bond" in printed
    assert "in this model it lets go at 13" in printed and "Not the repair's strength" in printed
    assert "Adhesive on the ledge of step 2" in printed and "When the run stops" in printed
    report = json.loads((tmp_path / "out" / REPORT).read_text(encoding="utf-8"))
    assert report["headline"].startswith("The bond first softens at") and report["let_go"]["load"] == pytest.approx(1326.0, abs=10.0)


def test_the_command_refuses_a_repair_without_the_bonds_numbers(tmp_path, capsys):
    source = tmp_path / "repair.json"
    source.write_text(json.dumps(table(**{"adhesive.peel_energy": None})), encoding="utf-8")
    assert main([str(source)]) == 2
    assert capsys.readouterr().out.strip() == "refused: To follow the bond until it lets go the repair needs the bond's fracture energy in peel"


def test_the_command_refuses_a_pushed_repair(tmp_path, capsys):
    source = tmp_path / "repair.json"
    source.write_text(json.dumps(table(**{"applied.load": -100.0})), encoding="utf-8")
    assert main([str(source)]) == 2
    assert capsys.readouterr().out.startswith("refused: To follow the repair to its end the run needs a pull, since this run follows a pull alone")


def test_a_strips_bond_model_strains_across_the_width_as_the_elastic_solve_does_station_by_station():
    """ADR-0132 amendment 3: the bond's model takes each station's width strain from its stack with the adhesive in it, as
    the elastic solve's model does; the two meshes differ, the stretches between the rectangles' edges do not."""
    data = table()
    data["patch"], data["panel"] = {"shape": "strip"}, {**data["panel"], "width": 26.0}
    repair, load = repair_from_dict(data)
    built, model = build_bond_model(repair), build_slice_model(repair, load)

    def by_station(mesh, width) -> dict[float, float]:  # each column's middle, and its width strain under a load of 1 N/m
        centre = (mesh.r_lines_m[mesh.cell[:, 0]] + mesh.r_lines_m[mesh.cell[:, 0] + 1]) / 2
        return dict(zip(centre.tolist(), width.tolist()))

    bond, solved = by_station(built.mesh, built.width), by_station(model.mesh, model.width / load)
    edges = sorted({edge for part in repair_regions(repair) for edge in (part.r0, part.r1)})
    for low, high in zip(edges[:-1], edges[1:]):  # one width strain for each stretch, the same in both models
        ours = {value for r, value in bond.items() if low < r < high}
        theirs = {value for r, value in solved.items() if low < r < high}
        assert len(ours) == 1 and len(theirs) == 1 and next(iter(ours)) == pytest.approx(next(iter(theirs)), rel=1e-9), (low, high)
    assert built.width.min() < built.far.strain_width * 1.01 < built.width.max(), "the stretches are not all the far field's"


PARTING = {"between": "plies", "peel_stiffness": 1e6, "shear_stiffness": 1e6, "peel_strength": 60.0, "shear_strength": 90.0, "peel_energy": 0.3,
           "shear_energy": 1.0}


def test_where_the_patchs_plies_may_part_the_slice_is_split_and_paired_along_every_length_the_engine_gives():
    """ADR-0200: each node along a length where two of the patch's plies lie one on the other has a twin, the ply under keeps
    the node and the ply over takes the twin, and the two are a pair with no gap, weighted as a bond's pairs are. The lengths
    add up to the engine's, the bond's pairs are the same, and the bond's own run asks for none of it."""
    repair, _ = repair_from_dict({**table(), "delamination": PARTING})
    plain, split = build_bond_model(repair), build_bond_model(repair, delamination=True)
    assert not plain.interfaces and len(plain.model.weight) == len(split.model.weight[split.bond])
    model = split.model
    lengths = {one.name: one.length for one in interfaces(repair)}
    assert [stretch.name for stretch in split.interfaces] == list(lengths)
    for stretch in split.interfaces:
        assert model.weight[stretch.pairs].sum() == pytest.approx(lengths[stretch.name], rel=1e-12)
        under, over = model.under[stretch.pairs], model.over[stretch.pairs]
        assert np.array_equal(model.nodes[under], model.nodes[over]) and not np.intersect1d(under, over).size
        middle = model.nodes[model.elements][:, :4, 1].mean(axis=1)
        z = model.nodes[under[0], 1]
        assert (middle[np.isin(model.elements, under).any(axis=1)] < z).all() and (middle[np.isin(model.elements, over).any(axis=1)] > z).all()
    assert split.bond_length_m == pytest.approx(plain.bond_length_m, rel=1e-12) and split.interface_length_m == pytest.approx(sum(lengths.values()))
    assert len(model.nodes) - len(plain.model.nodes) == len(np.unique(model.over[~split.bond]))
    # the patch's middle is held along the load on both sides of every split, as the slice's middle always is
    middle = np.flatnonzero(model.nodes[:, 0] < 1e-12)
    assert np.isin(2 * middle, model.fixed).all() and np.isin(model.over[~split.bond][model.nodes[model.over[~split.bond], 0] < 1e-12], middle).all()


def test_held_stiffly_together_the_split_slice_answers_as_the_whole_one():
    """With the law between the plies stiff and strong beyond anything else in the slice, its elastic answer is the whole
    slice's: the twin nodes move as one and the bond's first softening is at the same load."""
    stiff = {**PARTING, "peel_stiffness": 1e10, "shear_stiffness": 1e10, "peel_strength": 1e5, "shear_strength": 1e5, "peel_energy": 1e4,
             "shear_energy": 1e4}
    repair, _ = repair_from_dict({**table(), "delamination": stiff})
    plain, split = build_bond_model(repair), build_bond_model(repair, delamination=True)
    whole, parted = (follow_bond(built, steps=1)[0] for built in (plain, split))
    assert parted.onset_load == pytest.approx(whole.onset_load, rel=1e-6)
    unit_whole, unit_split = (path.points[0].displacement / path.points[0].load for path in (whole, parted))
    assert plain.end_load @ unit_whole == pytest.approx(split.end_load @ unit_split, rel=1e-6)
    model = split.model
    twins = ~split.bond
    assert np.abs(unit_split[2 * model.over[twins]] - unit_split[2 * model.under[twins]]).max() < 1e-6 * np.abs(unit_split).max()


def test_left_out_the_stiffness_between_the_plies_is_set_from_them_and_takes_almost_nothing_of_the_slices_stiffness():
    """ADR-0200 amendment 1: a law that leaves its two stiffnesses out is given fifty times the plies' modulus through their
    thickness over a ply's thickness, in peel, and their shear modulus through it, in shear (Turon et al., NASA/TM-2005-213547,
    eq. 13). The slice split along its lines on that law is as stiff as the whole slice within a part in ten thousand, and ten
    times stiffer moves it less again."""
    law = {key: value for key, value in PARTING.items() if "stiffness" not in key}
    repair, _ = repair_from_dict({**table(), "delamination": law})
    plies = repair.patch_material
    expected = (DELAMINATION_PENALTY * plies.through.E3 / plies.ply_thickness_m, DELAMINATION_PENALTY * plies.through.G13 / plies.ply_thickness_m)
    assert repair.delamination_stiffness() == pytest.approx(expected, rel=1e-12)
    given = interface_law(repair)
    assert (given.peel_stiffness, given.shear_stiffness) == pytest.approx(expected, rel=1e-12)

    def compliance(built):
        point = follow_bond(built, steps=1)[0].points[0]
        return built.end_load @ (point.displacement / point.load)

    whole = compliance(build_bond_model(repair))
    split = compliance(build_bond_model(repair, delamination=True))
    stiffer, _ = repair_from_dict({**table(), "delamination": {**law, "peel_stiffness": 10 * expected[0] / 1e9, "shear_stiffness": 10 * expected[1] / 1e9}})
    split_stiffer = compliance(build_bond_model(stiffer, delamination=True))
    assert 0 < split / whole - 1 < 1e-4 and 0 < split_stiffer / whole - 1 < (split / whole - 1) / 5
