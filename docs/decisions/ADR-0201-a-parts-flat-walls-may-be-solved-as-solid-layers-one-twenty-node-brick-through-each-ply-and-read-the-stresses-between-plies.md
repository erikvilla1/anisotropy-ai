# ADR-0201: A part's flat walls may be solved as solid layers, one twenty-node brick through each ply, and read the stresses between plies

- Status: Proposed; slice F3a of the FEA agent (element choice). A solver change: it merges on the founder's word.
- Date: 2026-12-08
- Decided by: Founder, 2026-12-07 (the FEA agent must do what an analyst does in Abaqus or Ansys; order F4, F8, F3, F6, F5, F7) | Drafted by: Claude Code
- Related: ADR-0090 (the plies' out-of-plane constants), ADR-0169 (the part solve), ADR-0182 (our own shell), [ADR-0186](ADR-0186-the-fea-agent-reads-a-parts-whole-model-before-it-acts-its-shape-layups-supports-and-loads-with-a-rigid-body-check-and-what-is-missing.md) (the standing), [ADR-0193](ADR-0193-a-support-may-hold-an-edge-in-chosen-freedoms-alone-or-as-a-symmetry-plane-each-node-held-in-every-freedom-its-supports-name.md) (supports and loads), [ADR-0198](ADR-0198-a-probe-reads-the-laminate-through-its-thickness-every-plys-stress-on-both-faces-its-strength-ratio-the-lowest-and-the-force-and-moment-resultants.md) (probes, paths, low places)
- Area: fea

## Context

- Every part was solved as shells: one element through the laminate, which takes the stress through the thickness to be nil and the transverse shear to have a fixed shape. An analyst picks solid elements when a laminate is thick for its span, or to read the stresses the plies pass between them. The interlaminar shear tau_xz, tau_yz and the peel sigma_zz start delamination at free edges, holes, ply drops and supports. In Abaqus that is C3D20R or a continuum shell, in Ansys SOLID186 layered or SOLSH190.
- The agent could not answer "what is the shear between the plies at this hole?" and had no element to choose.

## Options considered

- A layered solid, one brick through the laminate with a section per ply (Abaqus composite solid, CalculiX's own expansion of a composite shell). Rejected for this slice. Its stresses between plies come from one element's shape through the whole laminate, the shell's limitation again.
- Continuum shells (SC8R, SOLSH190). Not in CalculiX.
- One twenty-node brick (C3D20R) through each ply, stacked on the shell mesh. This was chosen. Each ply has its own quadratic displacement, so the stress is linear through each ply and the interfaces sit on element faces. It is what an analyst builds for interlaminar work, and CalculiX solves it.

## Decision

- A setup may state `"elements": "solid"` (`"shell"` without it). The check (`part_setup`) lists as problems a wall that is not flat, a wall that joins another (a solid at a join needs the connections of slice F5), a moment on edges, and a support that holds turns alone.
- `part_solve.solve` routes such a setup to `part_solid.solve_solid`, in CalculiX whichever shell would answer it.
  - The shell mesh is made as before. Each element becomes one C3D20R per ply, on 2n + 1 levels: the plies' faces and middles, the middles at corner nodes only.
  - Each ply's bricks take its material in its fibre axes (`*SOLID SECTION` with an orientation), with the shells' out-of-plane constants.
  - Loads are consistent nodal forces: edge traction through the thickness, pressure on its side's face, a point force on side A, rho a through every brick.
- Supports hold translations.
  - A support's held translations sit on the middle level. Where an edge's middle node has none there (an odd number of plies), an equation holds the mean of the two faces beside it, tied to a node of its own when the support moves.
  - A held turn about a holds the translation along a x n at every level, and the support must hold that translation. A clamp and a symmetry plane do; a hold that names no such translation is refused by name.
- The result is the part-result as before, with these additions:
  - `mesh.element` C3D20R, `plies_through`, `in_plane_elements`.
  - Every ply's faces from the bricks' two levels of points, the stress being linear through a ply. Strength ratios, probes, paths and low places are read as on a shell.
  - Each probe gains `interfaces`: tau_xz, tau_yz and sigma_zz in the wall's axes between every two plies, read at the middle of the probe's element (the mean of its four in-plane points). Not by the bilinear field a face is read by: near a support or a load a reduced-integration brick's four points swing about the true value by a spurious slope, on the clamped strip up to 2.5 times the beam's shear at one point and half of it at the next, and the mean cancels it. Each wall's largest is read at element middles too.
  - Each wall gains `interlaminar`: the largest of each anywhere, with what it lies `beside` (a support, a load or a free edge). Such a peak is a singular point: it is marked `value_known` false, with why, since its number grows as the mesh is refined. The largest away from them is read beyond lengths of the laminate, never of the mesh, so it is a value a finer mesh settles on. Those lengths are 6 Saint-Venant decay lengths h / pi sqrt(E1 / G13) from a support or a load (Horgan, e^-6 left) and 2 laminate thicknesses from a free edge (Pipes and Pagano), printed as `away_means_mm`.
  - A check `bricks through the plies` warns when the element size passes 15 thinnest-ply thicknesses. The rule and what passing it buys come from this slice's three-size study (below): about 1 % where the stresses between plies change slowly along the wall; just past the away length from a support or a load they have not settled, and since the three sizes still move one way at an order below 1, the error there is 2 % or more, not a known 2 %. The passing check says so in those words and tells the reader to solve again at half the size for a value there. The warning gives the size that passes. The standing shows it and does not count it against the displacements and the plies' own stresses, which bending carries and which stand.
  - There is no second solver and no Abaqus or Ansys file of a solid yet (both say so).
- A solid's ceiling is a quarter of the shells' elements (`SOLID_COSTS`).
- The MCP door's setup words name `elements` and when to ask for it; solve_part says what a solid adds. The page's planner and the part page do not change. The FEA exam gains one question on the panel solved as solid layers.

## Why (evidence)

- `cd fea && uv run --extra mesh pytest -q tests/test_part_solid.py`: 7 passed (2026-12-08). The strip is 200 by 20 mm of IM7/8552.
  - A [0/90/0/90]s cantilever under 1 N on its tip: tip deflection F L^3 d11 / (3 b) within 1 % (measured 0.05 %). Equilibrium holds to 1e-9. The clamp's moment is F L.
  - The same under 100 N at 2.5 mm: tau_xz at every interface at mid-span is the laminated beam's, (V / b) times the integral of sigma_x per unit Mx up to the interface, within 2 % (1 % measured). At 5, 7.5 and 10 mm (27, 41 and 55 ply thicknesses) mid-span stays within 1.2 %. A first reading by the bilinear field read 8.5 % high at 27 and swung between 0.3 and 2.5 times the beam's value near the clamp; the element-middle reading replaced it.
  - Three sizes, read at element middles, mid-plane tau_xz along the middle of the clamped strip under 100 N (the beam's is 4.697 MPa; the away length from the clamp is 16.2 mm):

    | From the clamp | 5 mm (27 plies) | 2.5 mm (13.7) | 1.25 mm (6.8) |
    |---|---|---|---|
    | 16.25 mm | 4.648 | 4.557 | 4.486 |
    | 20 mm | 4.608 | 4.516 | 4.454 |
    | 25 mm | 4.649 | 4.575 | 4.536 |
    | 30 mm | 4.695 | 4.639 | 4.616 |
    | 40 mm | 4.726 | 4.686 | 4.677 |
    | 50 mm | 4.720 | 4.686 | 4.682 |

    Past the away length the step from 2.5 to 1.25 mm is up to 1.6 % and the observed order there is below 1, so the value is not settled to 1 % at any of the three; from 30 mm on the sizes agree within 1 %. Tightening the rule could not buy 1 % there at a size the panel can afford (the 1.25 mm strip is already 20,480 bricks), so the rule stays at 15 and the check states what it buys. Its sizes per brick count: 1,280 bricks 1.6 s, 5,120 9.8 s, 20,480 75 s.
  - The largest tau_xz lies at the clamp, named as beside S1. The largest away from it is the beam's mid-plane value within 2 % (0.1 % measured).
  - A [0/90/0/90/0] strip (odd), pinned on its middle line at both ends under 1 kPa: mid-span deflection 5 p L^4 d11 / 384 within 2 %. The reactions sum to the pressure's force.
  - The same as a cantilever with its tip held in z and pushed 2 mm: the tip force 3 EI delta / L^3 within 2 %. A pinned tip pushed through the odd laminate's tied middle gives the same.
  - Its own weight: tip q L^4 / (8 EI) within 1 %. A point force: deflection one element from it F x^2 (3L - x) / (6 EI) within 2 %.
  - Refusals: a moment on edges, a hold of turns alone, a curved wall, an unknown elements word, and a held turn whose translation is left free.
- The skin panel (200 by 80 mm, two holes, 2 kN pull) solved as solid layers through the API (`api/tests/test_part_designs_api.py -k solid_layers`): 34,880 bricks, 156,899 nodes, about 300 s in CalculiX 2.21 here.
  - Its largest stress between plies lies at the 10 mm hole's free edge (tau_xz 3.5 MPa between plies 3 and 4); away from edges and the loaded ends it is 0.25 MPa.
  - In plane, the probe at its middle reads nearly none.
  - CalculiX's iterative Cholesky solver did not converge on a 20,480-brick strip in 600 s, so the solid keeps the direct solver.

## Consequences

- The agent can choose solid elements and answer questions about delamination, interlaminar shear and peel at a point or a wall's worst place. It can say whether a peak is a singular point and whether the bricks are short enough.
- A solid solve is minutes, not seconds: the panel took five.
- Version 1 does not take curved walls, joins (F5), moments on edges or a second solver, and writes no Abaqus or Ansys file. Each is said by name.

## How we will know it was wrong

- A team's Abaqus or Ansys layered solid whose stresses between plies, away from singular points, differ from ours by more than 5 % on the same mesh: the averaging at interfaces, or the out-of-plane constants, would need revisiting.
- Customers' solid solves refused at the ceiling, or past the solver's time, on parts they need: the ceiling, the solver, or a submodel of the region of interest (slice F5 or later) would be next.
