"""The twin's stiff normal (ADR-0030 amendment 11): on a membrane run CalculiX writes E3, G13 and G23 a million times E2 and G12 and
nu13 = nu23 = 0, so its normal stays straight as in our kernel, and no compared quantity reads its out-of-plane stresses or strains.
The CalculiX runs show the twin agreeing with the kernel like for like, and still catching a seeded fault as the stated twin does."""

import numpy as np
import pytest

from anisotropy_fea import paths
from anisotropy_fea.calculix import find_ccx, parse_dat, run_calculix
from anisotropy_fea.compare import COMPARED, DAT_COMPONENTS, IN_PLANE, NOT_COMPARED, compare_record, load_conventions, reference_quantities, sha256_of
from anisotropy_fea.femodel import build_model
from anisotropy_fea.frd import Frd, frd_peaks, von_mises_in_plane
from anisotropy_fea.spec import load_spec, parse_spec, to_si
from anisotropy_fea.units import deck_units_of
from anisotropy_fea.write_abaqus import write_abaqus
from anisotropy_fea.write_calculix import STIFF_NORMAL_MARK, LargeDisplacement, stiff_normal, write_calculix

needs_ccx = pytest.mark.skipif(find_ccx() is None, reason="CalculiX not found (docs/installation-fea-tools.md)")
D3039 = paths.FEA / "checks" / "d3039-im7-8552" / "d3039-im7-8552.toml"
FIXTURES = paths.FEA / "tests" / "fixtures"


def coupon(angles=None, order: int = 2, normal: str = "stiff", **mesh):
    """ASTM D3039's coupon of fea/checks with another layup (the lower half of a symmetric one), mesh or normal."""
    spec = load_spec(D3039)
    calculix = spec.output.calculix.model_copy(update={"normal": normal})
    return spec.model_copy(update={"mesh": spec.mesh.model_copy(update={"element_order": order, **mesh}),
                                   "layup": spec.layup.model_copy(update={"angles": angles or spec.layup.angles}),
                                   "output": spec.output.model_copy(update={"calculix": calculix})})


def test_a_membrane_run_writes_a_stiff_normal_and_says_so():
    model = build_model(coupon())
    assert stiff_normal(model)
    text = write_calculix(model)
    assert "*ELASTIC, TYPE=ENGINEERING CONSTANTS\n162095.744, 8963.184481, 8963184481., 0.316, 0., 0., 4688.434959, 4688434959.\n4688434959., 293." in text
    mark = next(line for line in text.splitlines() if line.startswith(STIFF_NORMAL_MARK))
    assert mark.startswith(f"{STIFF_NORMAL_MARK} E3 = 1000000 E2, G13 = G23 = 1000000 G12, nu13 = nu23 = 0, in place of the stated E3 8963.184481, "
                           "G13 4688.43, G23 2987.73, nu13 0., nu23 0., so the twin keeps the normal straight")
    assert "(zz, xz, yz) mean nothing and are never compared" in mark


def test_the_stated_normal_is_kept_where_the_spec_does_not_ask_and_off_membrane_runs():
    """A spec that does not say keeps the stated constants, so the committed check records keep the decks they were made from; a
    large-displacement run, an isotropic coupon and a bending coupon keep them whatever the spec asks."""
    stated = load_spec(D3039)
    assert stated.output.calculix.normal == "stated"
    order2 = stated.model_copy(update={"mesh": stated.mesh.model_copy(update={"element_order": 2})})
    assert STIFF_NORMAL_MARK not in write_calculix(build_model(order2))
    model = build_model(coupon())
    assert not stiff_normal(model, LargeDisplacement()) and STIFF_NORMAL_MARK not in write_calculix(model, large=LargeDisplacement())
    for name in ("d638-type-i-plastic", "three-point-im7-8552"):
        spec = load_spec(paths.spec_path(name))
        asked = spec.model_copy(update={"mesh": spec.mesh.model_copy(update={"element_order": 2}),
                                        "output": spec.output.model_copy(update={"calculix": spec.output.calculix.model_copy(update={"normal": "stiff"})})})
        assert not stiff_normal(build_model(asked)), name


def test_no_compared_quantity_reads_an_out_of_plane_component():
    """By name: the record reads xx, yy and xy alone. By value: scaling zz, xz and yz of every printed point by a thousand changes no
    number of the record (the fixture is a stated-normal run; a stiff normal's out-of-plane values are larger, and no more read)."""
    assert set(COMPARED) | set(NOT_COMPARED) == set(DAT_COMPONENTS) and not set(COMPARED) & set(NOT_COMPARED)
    assert [DAT_COMPONENTS[i] for i in IN_PLANE] == ["xx", "yy", "xy"]
    model = build_model(to_si(parse_spec((FIXTURES / "small-coupon-spec.toml").read_text(encoding="utf-8"), source_path="small-coupon-spec.toml")))
    conventions = load_conventions(paths.CONVENTIONS)
    text = (FIXTURES / "small-coupon-ccx.dat.txt").read_text(encoding="utf-8")
    before = reference_quantities(model, parse_dat(text), conventions)
    dat = parse_dat(text)
    out_of_plane = [DAT_COMPONENTS.index(c) for c in NOT_COMPARED]
    scaled = 0
    for block in dat.blocks:
        if block.quantity in ("stresses", "strains"):
            assert block.values.shape[1] == len(DAT_COMPONENTS)
            block.values[:, out_of_plane] *= 1000.0
            scaled += 1
    assert scaled >= 2
    assert reference_quantities(model, dat, conventions) == before


def test_the_viewer_peaks_of_a_stiff_normal_leave_the_out_of_plane_stresses_out():
    stress = {1: (100.0, 20.0, 5000.0, 10.0, 3000.0, 2000.0), 2: (300.0, 0.0, 0.0, 0.0, 0.0, 0.0)}
    frd = Frd(nodes={1: (0.0, 0.0, 0.0), 2: (1.0, 0.0, 0.0)}, stress=stress, displacement={}, elements={})
    assert frd_peaks(frd)["mises_max_node"] == 1  # the three-dimensional invariant: node 1's out-of-plane stresses dominate
    peaks = frd_peaks(frd, in_plane=True)
    assert peaks["mises_max_node"] == 2 and peaks["mises_max"] == 300.0 and peaks["mises"].startswith("in-plane")
    assert von_mises_in_plane(stress[1]) == pytest.approx(np.sqrt(100 ** 2 - 100 * 20 + 20 ** 2 + 3 * 10 ** 2))


# --------------------------------------------------------------------------------------------- CalculiX runs

BLOCKED = [45, 45, -45, -45, 90, 90]  # [45_2/-45_2/90_2]s: blocks of +45 and -45, where the stated twin's plies relax at the free edges
FAULTS = {"sign": [-45, 45, -45, -45, 90, 90],  # one +45 written as -45 (and its mirror): the laminate is no longer balanced
          "swap": [45, -45, 45, -45, 90, 90]}  # the second and third plies swapped: the same A matrix, other plies at plies 2 and 3


@pytest.fixture(scope="module")
def twins(tmp_path_factory):
    """The blocked coupon's twin with the stated and the stiff normal, run once each: (deck, expected tables) by normal."""
    out = {}
    conventions = load_conventions(paths.CONVENTIONS)
    for normal in ("stated", "stiff"):
        folder = tmp_path_factory.mktemp(normal)
        model = build_model(coupon(BLOCKED, normal=normal))
        deck = folder / "twin.inp"
        deck.write_text(write_calculix(model), encoding="utf-8")
        result = run_calculix(deck, workdir=folder)
        assert result.returncode == 0 and result.errors == () and result.warnings == ()
        out[normal] = (deck, reference_quantities(model, parse_dat(result.dat_text), conventions))
    return out


def disagreements(tmp_path, twin, kernel_angles) -> tuple[list, float]:
    """The comparisons that differ at the record's tolerance and today's floor (3 %, 0.02), and the top grip's reaction against
    CalculiX's, for our kernel run on `kernel_angles` against a twin run on the blocked layup."""
    deck, expected = twin
    kernel = tmp_path / "kernel.inp"
    kernel.write_text(write_abaqus(build_model(coupon(kernel_angles, order=1))), encoding="utf-8")
    solver = {"name": "calculix", "version": "2.21", "element_type": "S8R", "run_by": "test", "run_date": "today", "machine": "test", "source": "dat"}
    record = {"title": "seeded", "units": deck_units_of(load_spec(D3039).units), "spec": "none", "deck_kernel": kernel.name,
              "deck_reference": str(deck), "deck_kernel_sha256": sha256_of(kernel), "deck_reference_sha256": sha256_of(deck), "solver": solver,
              "expected": {"tolerance": 0.03, "floor": 0.02, **expected}, "_dir": str(tmp_path)}
    comparisons, problems = compare_record(record)
    assert problems == [] and len(comparisons) > 100
    [rf] = [c for c in comparisons if c.key == "rf[Grip-Top][1]"]
    return [c for c in comparisons if abs(c.engine - c.expected) > c.allowed], rf.engine / rf.expected - 1.0


@needs_ccx
def test_the_stiff_normal_twin_agrees_with_the_kernel_like_for_like(twins, tmp_path):
    """The same layup on both sides. The stated twin is softer by the free-edge relaxation our membrane kernel has not got (4.4 % in the
    reaction on 2026-12-02, and some numbers differ); the stiff twin agrees in every number, the reaction within 0.1 %."""
    stated, gap = disagreements(tmp_path, twins["stated"], BLOCKED)
    assert stated and gap > 0.03
    stiff, gap = disagreements(tmp_path, twins["stiff"], BLOCKED)
    assert stiff == [] and abs(gap) < 0.001


@needs_ccx
@pytest.mark.parametrize("fault", sorted(FAULTS))
@pytest.mark.parametrize("normal", ["stated", "stiff"])
def test_a_seeded_fault_on_the_kernel_side_is_flagged_by_either_twin(twins, tmp_path, fault, normal):
    """A twin that agrees with everything is worse than one that warns too much: a ply sign or a stacking order written wrong on our
    side alone is flagged by the stiff twin as by the stated one. The swap leaves the A matrix and the reaction as they were and is
    found by the plies' own stresses."""
    found, _ = disagreements(tmp_path, twins[normal], FAULTS[fault])
    groups = {c.key.split("[")[0] for c in found}
    assert len(found) >= 20 and "ply_stress_local" in groups
    if fault == "sign":
        assert "rf" in groups


@needs_ccx
@pytest.mark.parametrize("angles", [[45, 0, -45, 90, 45, 0, -45, 90, 0, 90], [45, -45, 0, 45, -45, 90, 45, -45, 0, 90, 45, -45]], ids=["20-plies", "24-plies"])
def test_a_coupon_of_twenty_or_twenty_four_plies_runs_cleanly_with_the_stiff_normal(tmp_path, angles):
    model = build_model(coupon(angles, nx=4, y_seeds=[4, 4, 2, 4, 4]))
    deck = tmp_path / "twin.inp"
    deck.write_text(write_calculix(model), encoding="utf-8")
    assert STIFF_NORMAL_MARK in deck.read_text(encoding="utf-8")
    result = run_calculix(deck, workdir=tmp_path)
    assert result.returncode == 0 and result.errors == () and result.warnings == ()
    expected = reference_quantities(model, parse_dat(result.dat_text), load_conventions(paths.CONVENTIONS))
    local = next(iter(expected["ply_stress_local"].values()))
    assert sorted(local, key=int) == [str(k) for k in range(1, 2 * len(angles) + 1)]
