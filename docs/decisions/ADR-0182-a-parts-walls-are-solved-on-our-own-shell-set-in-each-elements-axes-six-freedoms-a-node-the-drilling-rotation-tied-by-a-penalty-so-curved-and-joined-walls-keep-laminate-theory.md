# ADR-0182: A part's walls are solved on our own shell set in each element's axes, with six freedoms a node and the drilling rotation tied by a penalty, so curved and joined walls keep laminate theory

- Status: Proposed; every ply's faces and their strength ratios at the Gauss points, amendment 1; the part flow's mesh solved on it beside CalculiX, behind the studio tool's switch, amendment 2
- Date: 2026-12-07
- Decided by: Founder, 2026-12-07 ("Start building now", on the card "Decide how far to go on the solver that answers for customer parts", whose options were a plan only, keeping the warning only, or building now) | Drafted by: Claude Code
- Related: [ADR-0053](ADR-0053-plate-bending-by-an-mitc4-flat-shell-with-five-dofs-on-the-laminates-a-b-d-and-transverse-shear-stiffness.md) (the flat MITC4 shell this sets in space), [ADR-0067](ADR-0067-we-build-on-open-source-solvers-our-kernel-stays-the-fast-path-for-flat-linear-laminates-and-new-physics-comes-from-calculix-under-our-composite-layer.md) (a new element type in the kernel needs its own record: this is it), [ADR-0169](ADR-0169-a-parts-surfaces-are-solved-in-calculix-as-composite-shells-on-a-mesh-cut-where-they-meet-the-plies-stacked-from-side-a-and-each-support-reaction-taken-from-the-elements-forces.md) (the part's walls in CalculiX today), `fea/src/anisotropy_fea/facet_shell.py`, `fea/tests/test_facet_shell.py`, `fea/docs/theory.md` Section 19
- Area: fea

## Context

- A part's walls are solved in CalculiX as composite S8R shells (ADR-0169). CalculiX expands each shell into a 20-node brick through the laminate, and the plies of that brick are free to slide against each other.
- In walls with plies at an angle, beside holes and free edges, the expanded shell's ply stresses depart from laminate theory by a tenth or more (the measurement behind ADR-0169 amendment 7, pull request 388). Reading the shells another way, from their resultants or their mid-surface strains, does not remove it: the departure is in the displacement field.
- Our own MITC4 shell (`shell.py`, ADR-0053) is laminate theory by construction, every ply sharing one mid-surface's strain and curvature. But it solves only a flat plate in the plane z = 0, with five dofs a node and no rotation about the normal.
- ADR-0067 keeps our kernel to flat plates and asks a record for any new element type, saying why CalculiX cannot provide it. CalculiX's composite shell is the expanded brick above. Its alternatives each depart from laminate theory in another way (Options 2 to 4).

## Options considered

1. **Our own shell set in each element's axes (chosen).** The flat shell's element, unchanged in its plane, turned into each element's own axes; six dofs a node; the rotation about the normal tied to the membrane's in-plane rotation by a penalty; a rigid link for a warped element. Curved walls become flat facets. Laminate theory by construction, the solver in our hands, and a check it already has: on a flat plate it is the flat shell. It costs a multi-slice build, and the four-node element needs a finer mesh than an eight-node one beside a peak (how much finer is not measured yet).
2. **One equivalent orthotropic layer per region in CalculiX**, A exact, the plies by laminate theory from the mid-surface. One layer cannot slide, but D comes out wrong for most stacks, so a wall's bending is wrong. Rejected.
3. **A brick or more per ply in CalculiX.** Resolves the physical free-edge effect, which is not the laminate theory the product states, at the highest cost. Rejected in ADR-0169 amendment 5.
4. **CalculiX's shell with a stiff normal** (the coupon twin's penalty, ADR-0030 amendment 11). It matched a pulled panel but failed its own force balance on the plate with a hole and on the library wing. Rejected.
5. **Keep the warning only** (ADR-0169 amendment 7): customers are told, not given the right answer. Not chosen by the founder.

The drilling rotation itself had three choices:

- **The Hughes and Brezzi penalty at a hundredth of A66 (chosen).** Ties the rotation to the membrane's own rotation, so a rigid rotation costs nothing and the element keeps exactly six rigid motions.
- **The penalty at A66**, Hughes and Brezzi's own value (G h for a homogeneous sheet). Stiffened a sheet pulled beside a hole by 0.2 % against the membrane kernel and read the pinched hemisphere 33 % stiff at 8 by 8. Rejected.
- **A small spring on the rotation alone** (as some commercial codes add). Ties nothing to the membrane, so a wall meeting another at an angle is joined only through the other's bending. Rejected.

## Decision

- `fea/src/anisotropy_fea/facet_shell.py` solves four-node elements anywhere in space, six dofs a node in the global axes (Abaqus dofs 1 to 6).
- Each element's axes: e3 along the cross product of its diagonals, e1 the laminate's reference direction (the wall's 0 degree direction) projected onto its plane, e2 = e3 x e1. The laminate law applies in these axes as the engine states it.
- In its plane the element is the flat shell's (`shell.shell_rows_all`), unchanged. A warped element's corners are joined to its plane by rigid links; one warped past a tenth of its shorter diagonal is refused.
- The drilling rotation is tied to the membrane's in-plane rotation by the Hughes and Brezzi penalty, `DRILLING` = 0.01 of the laminate's A66, at the four Gauss points.
- Loads are nodal forces and moments, tractions and pressures (consistent nodal forces). Supports hold any of a node's six dofs. Reactions, moments included, are K u - f at the held dofs.
- This record builds the kernel. The part flow still answers from CalculiX: moving it onto this shell is the later slices' work (the plan sent to the founder on 2026-12-07), and the switch that changes the part's answer comes to the founder before it merges.

## Why (evidence)

All from `cd fea && uv run pytest -q tests/test_facet_shell.py` (20 passed, 2026-12-07); the figures measured are in each test's docstring.

- Every committed flat shell case (the Navier plates, the cantilever strip, the bending patch) gives the flat kernel's displacements, rotations and moments to 1e-9.
- The Kirsch case's sheet, its bending dofs held, reads the membrane kernel's section forces within 1e-4 (2.3e-5 measured; 2.2e-3 with the penalty at A66).
- MacNeal and Harder's standard problems (Finite Elem. Anal. Des. 1, 1985, 3-20): the Scordelis-Lo roof reads their 0.3024 within 1 % at 32 by 32 on the quarter (0.995), and the pinched hemisphere their 0.094 within 1 % (0.992).
- A [55/-55]s tube under an inside pressure and its end load carries the polygon's hoop force, p R cos(pi/m), and the end load over its perimeter to 1e-9, with no shear and no moment.
- A tube clamped at one end, isotropic and [0/90]s, bends there as the axisymmetric shear-deformable closed form within 0.5 % of the end moment (0.3 % and 0.04 %).
- A square box beam reads thin-walled beam theory's tip deflection and top-wall force within 0.5 % at 160 by 16 (0.24 % and 0.17 %); turned to an arbitrary orientation in space it reads the same to 1e-9.
- A tenth or ten times the drilling penalty moves the roof, the hemisphere and the beam by 0.3 % or less.

## Consequences

- Easier: the part's walls can be solved on laminate theory everywhere, in our own code, in seconds, with reactions and moments from the solve itself. The flat shell's checks carry over.
- Harder: the four-node membrane bends stiffly in its own plane, so a web bent in its plane needs several elements across its depth (the box beam read 0.7 % stiff at 8 across). The mesh rule beside holes and tight curves has to be measured again for this element. A facet is a chord, so a curved wall's hoop force is cos(pi/m) of the circle's (0.48 % low at 32 round).
- We now maintain a shell element in space. CalculiX stays the verification twin.
- The product's AI reads none of this until the switch: the theory's sections that name `facet_shell.py` are the page search's subject "our-shell", which no chat searches (`api/src/anisotropy_api/theory.py`), so a coupon's or a part's question finds what it found before. The switch moves them into the part's search.

## How we will know it was wrong

- A part solved on this shell and in CalculiX disagrees, away from holes and free edges, by more than 1 % on a wall's resultants, or the twin check finds a case where ours is the one that departs from laminate theory or a closed form.
- The mesh this element needs beside a hole, for the stress within 1 %, makes a part's solve slower than CalculiX's at the same accuracy.
- An answer depends on `DRILLING` by more than 0.3 % on a mesh the part flow uses.

## Amendment 1, 2026-12-07 (every ply's faces and their strength ratios from our shell)

**Context.** The part's answer is each wall's lowest strength ratio and where it lies, read on both faces of every ply (ADR-0169). Our shell gives each element's membrane strain and curvature; the plies' stresses have to be read from them at chosen points.

**Options.** At the element's centroid, as the flat kernel reads a plate: one point an element, half an element from every edge, so a peak beside a hole is read further from it. At the corners, extrapolated: the bilinear element's strains are least accurate there. At the 2 by 2 Gauss points (chosen): where the bilinear element's strains are the most accurate, four points an element, the same count and order the part's solve reads CalculiX's, so its layup design groups the faces under one point as before.

**Decision.** `facet_ply_faces` reads both faces of every ply at the four Gauss points, through the engine's `ply_surface_arrays`, and `facet_strength_ratios` gives each face the engine's ratio. Plies given for a section must give back the A, B and D it was solved with. The part flow does not use them yet. Theory Section 19.5.

**Evidence.** `cd fea && uv run pytest -q tests/test_facet_plies.py`: 4 passed. A uniform state turned in space gives every face the engine's `ply_surfaces` to 1e-10 and the lowest ratio its `first_ply_failure`; the [55/-55]s tube under pressure gives laminate theory of its forces to 1e-9; every point of a bent unsymmetric tube is laminate theory of its own resultants to 1e-8.

## Amendment 2, 2026-12-07 (the part flow's mesh solved on our shell, behind a switch)

**Context.** The part flow (ADR-0169) meshes a part, puts on its loads and supports and reads its answer in CalculiX's terms: eight-node S8R elements, loads as their nodal forces, reactions from the expanded bricks. To compare the two shells, and later to switch, our shell has to solve the same part from the same mesh and answer in the same part-result, while the product keeps answering from CalculiX.

**Options.** A mesh of our own, four-node elements straight from Gmsh: the twin would then compare two meshes as well as two shells. Our shell on the part flow's own mesh (chosen): `build_model` adds the middle nodes after the corners, so the corners are the same quadrilaterals, in the same order, and the comparison is shell against shell. A `solver` argument on `part_solve.solve`: the switch would be one argument, but the part flow's module is being changed by open work (the hole study, the edge plies' warning), and nothing the product runs may change before the switch; a module of its own that reads the part flow's model keeps the switch a line in the slice that makes it.

**Decision.** `part_shell.solve_on_our_shell` solves the part flow's mesh on our shell and answers its part-result, `solver.name` "our shell" and element "MITC4". Loads go on the corners: an edge force half to each end of each element edge, a point force by the bilinear shape functions at the place the part flow finds, a pressure as Section 19.4's consistent forces. A clamped node is held in six freedoms, a pinned one in three. A support's force and moment are the solve's reactions, and the answer's checks are its balance of forces and moments to 1e-9 and the mesh beside small features; there is no printed reaction to compare with. Each element's fibre axes follow its own plane rather than its orientation group's mean normal (within a degree of each other, `ANGLE_STEP_DEG`). A wall nothing stresses has no strength ratio, where CalculiX's roundoff gives one in the tens of millions. The element ceiling is CalculiX's and is not applied: ours is set with the switch. The studio tool's `part-solve --shell ours` runs it; no request of the API asks for it, and the theory's Section 20, like Section 19, is the subject "our-shell", which no chat searches. Theory Section 20.

**Evidence.** `cd fea && uv run pytest -q tests/test_part_shell.py`: 14 passed (17 s). The part flow's own closed forms on our shell: the strip's cantilever within 0.02 %, the pulled unsymmetric strip's ply faces within 0.05 % free edges included, Navier's plate within 0.04 %, the tube's hoop force 0.17 % low on average, every support's force and moment to roundoff. Beside CalculiX on the product's example wing, one mesh: displacements within 0.34 % of the largest at 30 mm (2,709 elements) and 0.09 % at 15 mm (9,600); 200 mm out from the root, half the ply faces within 0.23 % of the largest stress (0.09 % at 15 mm). Near the root and where a rib meets a skin the two differ by up to a third in a strength ratio, both moving with the mesh: no evidence yet which is right there (slice 4). Our solve took 2.6 s at 15 mm against CalculiX's 21.5 s on the same container.
