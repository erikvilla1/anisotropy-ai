"""One shell solved again as its laminates change (`facet_steps`, ADR-0205 amendment 6): every step's answer is the direct solve's,
with walls tied and glued and an edge held in axes of its own, and a run of many small steps does not factor at each."""

from __future__ import annotations

from dataclasses import replace
from itertools import count

import numpy as np
import pytest
from test_facet_glue import doubled_strip
from test_facet_shell import grid, isotropic
from test_facet_softening import ENERGIES, pulled_strip

from anisotropy_fea.facet_shell import DOFS, FacetShell, solve_facet
from anisotropy_fea.facet_softening import soften_to_failure
from anisotropy_fea.facet_steps import SteppedShell, TooMuchWork
from anisotropy_fea.factoring import CHOLMOD, REPAIR_SWITCH, SUPERLU, cholmod_module
from anisotropy_fea.mesh import KernelError

FIELDS = ("displacement", "reaction", "strain", "curvature", "shear_strain", "section_force", "moment", "shear_force")


def alike(ours, theirs) -> None:
    for name in FIELDS:
        a, b = getattr(ours, name), getattr(theirs, name)
        assert np.abs(a - b).max() <= 1e-7 * max(np.abs(b).max(), 1e-30) or np.abs(b).max() < 1e-9 * scale_of(theirs, name), name


def scale_of(solution, name: str) -> float:
    """The largest of the fields of one kind, so that one which is zero but for rounding is measured beside its fellows."""
    kinds = {"reaction": ("reaction",), "displacement": ("displacement",), "strain": ("strain",), "shear_strain": ("strain",),
             "curvature": ("curvature", "strain"), "section_force": ("section_force",), "moment": ("section_force",), "shear_force": ("section_force",)}
    return max(float(np.abs(getattr(solution, k)).max()) for k in kinds[name])


def weakened(shell: FacetShell, elements: list[int], share: float) -> FacetShell:
    """The shell with some elements' laminates at a share of their stiffness, each its own section."""
    sections, section_of = list(shell.sections), np.array(shell.section_of)
    for element in elements:
        whole = shell.sections[shell.section_of[element]]
        sections.append(replace(whole, A=share * whole.A, B=share * whole.B, D=share * whole.D, H=share * whole.H))
        section_of[element] = len(sections) - 1
    return replace(shell, sections=tuple(sections), section_of=section_of)


@pytest.fixture(autouse=True, params=[SUPERLU, pytest.param(CHOLMOD, marks=pytest.mark.skipif(cholmod_module() is None, reason="scikit-sparse is not installed"))])
def library(request, monkeypatch):
    """Every test here with each of the libraries a run may take its factors by (`factoring`)."""
    monkeypatch.setenv(REPAIR_SWITCH, request.param)


def test_each_step_of_a_pulled_strip_is_the_direct_solve():
    shell, _, held, _ = pulled_strip(1e-3)
    steps = SteppedShell(held)
    count = shell.element_count
    for k, share in enumerate((1.0, 0.8, 0.3, 1e-3, 1e-3, 0.6)):
        now = weakened(shell, [(7 * k + 3) % count, (11 * k + 5) % count], share)
        alike(steps.solve(now), solve_facet(now, dict(held)))


def test_many_small_steps_keep_the_factors_and_stay_the_direct_solve():
    shell, _, held, _ = pulled_strip(0.5e-3)
    steps = SteppedShell(held)
    for share in np.linspace(1.0, 0.5, 25):
        now = weakened(shell, [40, 41], float(share))
        last = steps.solve(now)
    alike(last, solve_facet(now, dict(held)))
    assert steps.factored == 1 and steps.iterations <= 2 * 25  # one correction a solve, or two


def test_the_work_of_a_run_is_counted_and_never_timed(monkeypatch):
    """The same steps take the same work on every machine: no clock moves it, it grows with every solve, and a run given less than
    it takes is stopped, at the same place each time (ADR-0205 amendment 14)."""
    shell, _, held, _ = pulled_strip(1e-3)

    def run() -> list[float]:
        steps, taken = SteppedShell(held), []
        for k in range(12):
            steps.solve(weakened(shell, [k], 0.5 ** (k + 1)))
            taken.append(steps.work)
        return taken

    first = run()
    ticks = count(0.0, 1e6)  # a clock on which every step takes days
    monkeypatch.setattr("time.perf_counter", lambda: next(ticks))
    assert run() == first and all(b > a for a, b in zip(first, first[1:]))


def test_a_run_past_its_work_is_stopped_where_it_was_the_last_time():
    shell, stacks, held, _ = pulled_strip(1e-3)
    energies = [[ENERGIES] * len(stack) for stack in stacks]
    whole = soften_to_failure(shell, stacks, energies, held)
    assert whole.work > 0 and soften_to_failure(shell, stacks, energies, held, most_work=whole.work).ultimate_factor == whole.ultimate_factor
    stopped = []
    for _ in range(2):
        with pytest.raises(TooMuchWork) as over:
            soften_to_failure(shell, stacks, energies, held, most_work=0.5 * whole.work)
        stopped.append(over.value.work)
    assert stopped[0] == stopped[1] and 0.5 * whole.work < stopped[0] < whole.work


def test_a_step_that_changes_a_large_part_is_factored_again_and_small_ones_after_it_are_not():
    shell, _, held, _ = pulled_strip(0.5e-3)
    steps, count = SteppedShell(held), shell.element_count
    steps.solve(shell)
    for part, factored in ((range(0, count, 3), 2), ([7], 3), ([7, 9], 3)):
        now = weakened(shell, list(part), 0.4)
        alike(steps.solve(now), solve_facet(now, dict(held)))
        assert steps.factored == factored


def test_elements_broken_through_and_changed_again_stay_the_direct_solve():
    """Elements at a millionth of their stiffness, all but free, then others, then the first made whole: the largest change the last
    factors are asked to carry."""
    shell, _, held, _ = pulled_strip(1e-3)
    steps, across = SteppedShell(held), [k for k in range(shell.element_count) if abs(shell.nodes[shell.elements[k], 0].mean() - shell.nodes[:, 0].mean()) < 1e-3]
    for some, share in ((across[:3], 1e-6), (across[:6], 1e-6), (across[2:5], 1e-3), (across[:1], 1.0)):
        now = weakened(shell, some, share)
        alike(steps.solve(now), solve_facet(now, dict(held)))


def test_freedoms_no_load_reaches_are_left_out_until_a_ply_of_one_side_softens():
    """A flat strip pulled in its plane does not bend while its laminate is the same from both sides, and bends once an element's is not."""
    shell, _, held, _ = pulled_strip(1e-3)
    steps = SteppedShell(held)
    alike(steps.solve(weakened(shell, [40], 0.5)), solve_facet(weakened(shell, [40], 0.5), dict(held)))
    assert 0 < steps.moving.sum() <= steps.moving.size / 2
    whole = shell.sections[shell.section_of[41]]
    of = np.array(shell.section_of)
    of[41] = len(shell.sections)
    now = replace(shell, sections=(*shell.sections, replace(whole, A=0.8 * whole.A, B=1e-4 * whole.A)), section_of=of)
    alike(steps.solve(now), solve_facet(now, dict(held)))
    assert steps.moving.sum() > steps.moving.size / 2 and np.abs(steps.solve(now).displacement[:, 2]).max() > 0


def test_walls_glued_together_step_as_they_solve():
    shell, held, forces, glued = doubled_strip(6, levers=True)[:4]
    steps = SteppedShell(held, forces, glued=glued)
    for share in (1.0, 0.5, 0.05):
        now = weakened(shell, [4, 5, shell.element_count - 2], share)
        alike(steps.solve(now), solve_facet(now, dict(held), forces, glued=glued))


def test_an_edge_held_in_its_own_axes_steps_as_it_solves():
    """A plate pressed on its face, one edge held along its own normal turned 30 degrees in the plane."""
    nodes, elements, index = grid(6, 4, lambda s, t: (0.06 * s, 0.04 * t, 0.0))
    shell = FacetShell(nodes=nodes, elements=elements, section_of=np.zeros(len(elements), int), sections=(isotropic(70e9, 0.3, 1e-3),),
                       reference=np.array([1.0, 0.0, 0.0]))
    held = {(index(0, j), dof): 0.0 for j in range(5) for dof in range(DOFS)}
    c, s = np.cos(np.pi / 6), np.sin(np.pi / 6)
    axes = {index(6, j): np.array([[c, s, 0.0], [-s, c, 0.0], [0.0, 0.0, 1.0]]) for j in range(5)}
    held |= {(node, dof): 1e-6 if dof == 0 else 0.0 for node in axes for dof in (0, 2)}
    pressure = np.full(len(elements), 2e3)
    steps = SteppedShell(held, pressure=pressure, axes=axes)
    for share in (1.0, 0.4, 0.01):
        now = weakened(shell, [8, 13], share)
        alike(steps.solve(now), solve_facet(now, dict(held), pressure=pressure, axes=axes))


def test_a_shell_that_may_move_as_a_rigid_body_is_refused():
    shell, _, held, _ = pulled_strip(1e-3)
    with pytest.raises(KernelError):
        SteppedShell({key: value for key, value in held.items() if key[1] != 1}).solve(shell)
