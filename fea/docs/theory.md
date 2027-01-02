# Finite element theory

This file states every equation the finite element layer uses and names the function that computes it (ADR-0029, ADR-0053). The element formulation follows K.-J. Bathe, *Finite Element Procedures*, 2nd edition (2014), Chapter 5 (formulation and calculation of isoparametric finite element matrices, and the mixed-interpolated plate elements); the plate theory follows J. M. Whitney, *Structural Analysis of Laminated Anisotropic Plates* (1987), Chapters 5 and 10; the laminate stiffness comes from the engine ([engine theory](../../engine/docs/theory.md), laminate stiffness). The kernels work in SI units throughout; a deck's units are converted once on entry (ADR-0002).

## Conventions

- The laminate x axis is the deck's global x axis, and the engine's ply angle is counted from it, counterclockwise, as in ADR-0004. A coupon states its ply angles from its length axis, global y (ADR-0065): the load axis in tension and compression, the span in bending, the length of a plate, so a stated 0-degree ply has its fibres along the pull. A spec's `fibre_angles` are therefore its stated angles plus 90 degrees, brought into (-90, 90]; the deck we write carries the stated angles on its layer lines under an `*Orientation` whose local direction 1 is +y. Our deck reader accepts any right-handed frame in the plate's plane (a unit `a` in the x-y plane, `b` the normal crossed with `a`, a rotation about axis 3 only) and records the angle from global x to local 1 as the section's `rotation_deg`; the engine ply of a layer is at the layer angle plus that rotation (`model.fibre_angles`), and every label prints the layer angle as the deck states it (`Section.angles_deg`). A deck without an orientation counts from x, as the hand-made check decks do.
- In the membrane kernel (the sections from what the membrane model represents to first-ply failure) each node has two degrees of freedom, $`u`$ along x and $`v`$ along y, Abaqus dofs 1 and 2; there are no out-of-plane or rotational degrees of freedom. The flat shell kernel (the flat shell section below) adds $`w`$ along z and the rotations $`\theta_x`$, $`\theta_y`$ about the x and y axes, Abaqus dofs 3 to 5; the drilling rotation, dof 6, is never carried.
- Strain is the membrane (midplane) strain $`\boldsymbol{\varepsilon} = [\varepsilon_x, \varepsilon_y, \gamma_{xy}]^T`$ with engineering shear; the shell adds the curvature $`\boldsymbol{\kappa}`$ and the transverse shear strain $`\boldsymbol{\gamma} = [\gamma_{xz}, \gamma_{yz}]^T`$, engineering too.
- Section forces are resultants per unit width, $`\mathbf{N} = [N_x, N_y, N_{xy}]^T`$ in N/m, what Abaqus reports as SF; the shell adds the moments $`\mathbf{M}`$ in N (Abaqus SM) and the transverse shear forces $`\mathbf{Q}`$ in N/m.
- A uniform pressure is positive against the element normal, which is $`+z`$ for counterclockwise nodes: a positive pressure presses on the top face and pushes the plate toward $`-z`$. A deck states it in its solver's own sign (Section 8).
- Element nodes are listed counterclockwise, as Abaqus S4-family elements list them.

## 1. What the membrane model represents, and when it refuses

Classical laminate theory couples membrane and bending through $`\mathbf{B}`$: $`\mathbf{N} = \mathbf{A}\boldsymbol{\varepsilon} + \mathbf{B}\boldsymbol{\kappa}`$. For a symmetric layup $`\mathbf{B} = \mathbf{0}`$, so an in-plane problem with no transverse load and no prescribed rotation has the trivial bending solution and reduces to plane stress of a plate with stiffness $`\mathbf{A}`$. The kernel therefore requires

```math
\lVert \mathbf{B} \rVert \le 10^{-9}\, \lVert \mathbf{A} \rVert\, h ,
```

with $`h`$ the laminate thickness, and refuses a section whose layup breaks it; the plies and $`\mathbf{A}`$ of a section are computed by `section_stiffness`, which calls the engine's `abd_matrices`.

<!-- code: section_stiffness -->

The flat arrays the kernel works on, the nodes of every instance followed by the assembly's reference nodes, each element's node indices and its section, are computed by `mesh_from_deck`.

<!-- code: mesh_from_deck -->

The reference solver is not a membrane. CalculiX expands a composite S8R shell into one twenty-node brick with the layers as integration-point materials, and its law is three-dimensional: the ply's thickness strain is $`\varepsilon_{33} = -\nu_{13}\sigma_{11}/E_1 - \nu_{23}\sigma_{22}/E_2 + \sigma_{33}/E_3`$. Plies at different angles want different $`\varepsilon_{33}`$ under the same in-plane state, but one brick has one quadratic displacement across the whole thickness, so the difference is taken up by a through-thickness stress $`\sigma_{33}`$ that feeds back into $`\sigma_{11}`$ and $`\sigma_{22}`$. Plane stress has no such term. A CalculiX deck meant to be compared with the kernel, or with an Abaqus LAMINA model, therefore states `plane_stress = true`, which writes $`\nu_{13} = \nu_{23} = 0`$ and makes the brick's in-plane response the plane-stress one; $`E_3`$, $`G_{13}`$ and $`G_{23}`$ stay as stated (ADR-0030, amendment 1).

## 2. The bilinear quadrilateral (`membrane.py`)

In natural coordinates $`(\xi, \eta) \in [-1, 1]^2`$ the four nodes sit at $`(\xi_i, \eta_i) = (-1, -1), (1, -1), (1, 1), (-1, 1)`$, counterclockwise. The shape functions (Bathe Eq. 5.18 for the two-dimensional case), computed by `shape_functions`:

```math
N_i(\xi, \eta) = \tfrac14 (1 + \xi_i \xi)(1 + \eta_i \eta), \qquad i = 1, \dots, 4 .
```

<!-- code: shape_functions -->

Their derivatives with respect to the natural coordinates, computed by `shape_derivatives`:

```math
\frac{\partial N_i}{\partial \xi} = \tfrac14 \xi_i (1 + \eta_i \eta), \qquad
\frac{\partial N_i}{\partial \eta} = \tfrac14 \eta_i (1 + \xi_i \xi).
```

<!-- code: shape_derivatives -->

The geometry is interpolated with the same functions, $`x = \sum_i N_i x_i`$, $`y = \sum_i N_i y_i`$, so the Jacobian of the map from natural to physical coordinates, computed by `jacobian`, is

```math
\mathbf{J} = \begin{bmatrix} \partial x / \partial \xi & \partial y / \partial \xi \\ \partial x / \partial \eta & \partial y / \partial \eta \end{bmatrix}
= \begin{bmatrix} \partial N_i / \partial \xi \\ \partial N_i / \partial \eta \end{bmatrix} \begin{bmatrix} x_i & y_i \end{bmatrix}.
```

<!-- code: jacobian -->

Physical derivatives follow from $`[\partial N_i / \partial x,\ \partial N_i / \partial y]^T = \mathbf{J}^{-1} [\partial N_i / \partial \xi,\ \partial N_i / \partial \eta]^T`$, and the strain-displacement matrix for the element displacement vector $`\mathbf{u}_e = [u_1, v_1, \dots, u_4, v_4]^T`$ is

```math
\boldsymbol{\varepsilon} = \mathbf{B}\,\mathbf{u}_e, \qquad
\mathbf{B} = \begin{bmatrix}
\partial N_1 / \partial x & 0 & \cdots & \partial N_4 / \partial x & 0 \\
0 & \partial N_1 / \partial y & \cdots & 0 & \partial N_4 / \partial y \\
\partial N_1 / \partial y & \partial N_1 / \partial x & \cdots & \partial N_4 / \partial y & \partial N_4 / \partial x
\end{bmatrix},
```

computed by `strain_displacement`, which also returns $`\det \mathbf{J}`$ and refuses an element where $`\det \mathbf{J} \le 0`$ at an integration point (nodes listed clockwise, or a degenerate shape).

<!-- code: strain_displacement -->

The element stiffness is the plane-stress integral with the laminate membrane stiffness in place of a thickness times a material matrix (Bathe Eq. 5.27 with $`\mathbf{C} \to \mathbf{A}`$ and unit thickness, since $`\mathbf{A}`$ already integrates through the thickness), evaluated with the 2 by 2 Gauss rule, points $`\pm 1/\sqrt{3}`$ and unit weights (Bathe Section 5.5.3):

```math
\mathbf{k} = \int_{-1}^{1}\!\int_{-1}^{1} \mathbf{B}^T \mathbf{A}\, \mathbf{B}\, \det\mathbf{J}\; d\xi\, d\eta
\approx \sum_{g=1}^{4} w_g\, \mathbf{B}_g^T \mathbf{A}\, \mathbf{B}_g\, \det\mathbf{J}_g ,
```

computed by `element_stiffness`. The integration is exact for a rectangular element. $`\mathbf{k}`$ is symmetric and has exactly three zero eigenvalues, the two translations and the rotation.

<!-- code: element_stiffness -->

## 3. Constraints and assembly

Degrees of freedom are numbered $`2i`$ and $`2i + 1`$ for node $`i`$. A kinematic coupling with the reference node's rotations fixed makes every coupled node translate with the reference node:

```math
u_s = u_r, \qquad v_s = v_r \quad \text{for every coupled node } s,
```

so each coupled dof is aliased to the reference dof before assembly and the reference node's reaction is the sum over the coupled region, as Abaqus reports RF at a reference node. Prescribed displacements from `*Boundary` on dofs 1 and 2 and concentrated loads from `*Cload` are collected on the aliased (reduced) dofs; two prescriptions that reach the same reduced dof with different values are refused, as is a node that belongs to no element and drives no coupling. All of this is computed by `constraint_map`.

<!-- code: constraint_map -->

The global stiffness is the sum of the element matrices scattered through the reduced dof numbers, stored sparse, computed by `assemble`:

```math
\mathbf{K} = \sum_e \mathbf{L}_e^T \mathbf{k}_e \mathbf{L}_e .
```

<!-- code: assemble -->

## 4. Solution and reactions

With dofs partitioned into free ($`f`$) and prescribed ($`p`$), the linear system $`\mathbf{K}\mathbf{u} = \mathbf{f}`$ gives

```math
\mathbf{K}_{ff}\, \mathbf{u}_f = \mathbf{f}_f - \mathbf{K}_{fp}\, \mathbf{u}_p ,
```

solved by a sparse LU factorization; a singular $`\mathbf{K}_{ff}`$ means a free rigid-body motion or a disconnected region and is refused. The reactions are the residual at the prescribed dofs,

```math
\mathbf{r} = \mathbf{K}\mathbf{u} - \mathbf{f} ,
```

reported at the representative node of each prescribed dof (the reference node for a coupled region) and zero elsewhere; the residual at free dofs is roundoff and is returned so a test can bound it. In equilibrium the sum of all reactions equals minus the applied loads. The solve is computed by `solve_membrane`.

<!-- code: solve_membrane -->

## 5. Recovery

The membrane strain of an element is $`\boldsymbol{\varepsilon} = \mathbf{B}(\xi, \eta)\, \mathbf{u}_e`$. It is evaluated at the centroid $`(0, 0)`$, which is where a reduced-integration S4R element carries its single in-plane integration point, and at the four Gauss points; both are computed by `element_strains`. Because the model is a membrane, the midplane strain is the strain at every through-thickness position (Abaqus SE).

<!-- code: element_strains -->

The section forces are $`\mathbf{N} = \mathbf{A}\boldsymbol{\varepsilon}`$ at the centroid, computed by `section_forces`.

<!-- code: section_forces -->

The stress of the laminate as one material is the section force over the section's whole thickness $`h`$, in the model's axes:

```math
\bar{\boldsymbol{\sigma}} = \frac{\mathbf{N}}{h} = \frac{1}{h} \sum_k \int_{z_{k-1}}^{z_k} \boldsymbol{\sigma}_{xy}^{(k)}\, dz .
```

It is the mean of the plies' stresses through the thickness, what a test reports as load over area, and it is computed by `laminate_stress`. No single ply carries it, and a moment adds nothing to it, so a plate that only bends has none; the plies' own stresses (section 6) and the first-ply-failure check (section 7) judge the laminate, not this mean.

<!-- code: laminate_stress -->

## 6. Ply stresses in material axes

A membrane state has no curvature, so every ply of an element carries the element's strain $`\boldsymbol{\varepsilon}`$. Each ply's stress in laminate axes and its strain and stress in material axes follow from the engine's ply recovery with $`\boldsymbol{\kappa} = \mathbf{0}`$ ([engine theory](../../engine/docs/theory.md), response to loads, ply surface recovery):

```math
\boldsymbol{\sigma}_{xy}^{(k)} = \bar{\mathbf{Q}}^{(k)} \boldsymbol{\varepsilon}, \qquad
\boldsymbol{\varepsilon}_{12}^{(k)} = \mathbf{T}_\varepsilon(\theta_k)\, \boldsymbol{\varepsilon}, \qquad
\boldsymbol{\sigma}_{12}^{(k)} = \mathbf{T}_\sigma(\theta_k)\, \boldsymbol{\sigma}_{xy}^{(k)} ,
```

with the bottom and top faces of a ply equal, so one value per ply is kept, bottom ply first. This is computed by `element_ply_states`, which calls the engine's `ply_surfaces`. Abaqus writes three section points per layer (Simpson); in a membrane state all three equal this one value, which is itself a check on a comparison.

<!-- code: element_ply_states -->

The von Mises stress of a ply's in-plane state, $`\sigma_\mathrm{M} = \sqrt{\sigma_1^2 - \sigma_1\sigma_2 + \sigma_2^2 + 3\tau_{12}^2}`$, is an invariant, the same in material or laminate axes, and is what Abaqus reports as S-Mises at a shell section point. It is computed by `ply_mises` for comparison records only; the engine's failure criteria, not Mises, judge a ply.

<!-- code: ply_mises -->

The other invariants Abaqus prints at a shell section point are taken from the same plane state, with the stress through the thickness zero. The in-plane principal stresses are $`\sigma_\mathrm{I,II} = \tfrac{1}{2}(\sigma_1 + \sigma_2) \pm \sqrt{\tfrac{1}{4}(\sigma_1 - \sigma_2)^2 + \tau_{12}^2}`$; with the zero beside them they are ordered as the maximum, middle and minimum principal stresses. Tresca is the largest of the three less the smallest, so it reaches the zero when both in-plane principals have the same sign, and the pressure is $`p = -\tfrac{1}{3}(\sigma_1 + \sigma_2)`$. They are computed by `ply_invariants` as comparison quantities beside Mises (ADR-0066 amendment 2), never as a ply's failure; Abaqus 2025 orders them the same way at a shell section point, the zero among them, and its Tresca, pressure and Mises at a layer are these (`fea/checks/abaqus-conventions.toml`).

<!-- code: ply_invariants -->

## 7. First-ply failure

The strength ratio $`R`$ of a ply is the factor on its stress at which the chosen criterion is met; the engine defines it for maximum stress, maximum strain, Tsai-Hill and Tsai-Wu ([engine theory](../../engine/docs/theory.md), failure) and exposes the per-face dispatch as `face_strength_ratio`, which the kernel calls with the ply's stress as the scaled part and nothing held. Over the mesh the smallest ratio is the first-ply-failure factor: the problem is linear, so the applied displacement or load multiplied by this factor fails that ply of that element first,

```math
\lambda_{\mathrm{FPF}} = \min_{e,\,k} R^{(e,k)} ,
```

computed by `strength_ratios`, which also returns every ratio and governing mode and the element and ply that govern. Identical plies in a uniform state tie exactly; ratios within a relative $`10^{-9}`$ of the minimum count as tied and the first element in deck order, then the bottom-most ply, is reported, so the location is decided by position and not by roundoff. The Tsai-Wu interaction term $`f_{12}^*`$ comes from the deck's `*Fail Stress` sixth value when every material states the same one, computed by `deck_f12_star`; without it Tsai-Wu is refused, as the engine refuses it (ADR-0021). Maximum strain is refused when no strain limits exist, since an Abaqus deck carries none. First-ply failure is the onset of damage in one ply, not the coupon's ultimate strength.

<!-- code: strength_ratios, deck_f12_star -->

A centroid lies half an element in from the model's edge, so where the stress rises toward a free edge, as it does beside a hole, every centroid reads below the edge and the smallest ratio over the centroids finds the first ply to fail too late. The answer is therefore also read at the free edges (ADR-0085 amendment 2). An element side lies on a free edge when no other element shares it and no support, load or coupling acts on either of its nodes, computed by `acted_on` and `sides_of`. Behind such a side stands a column of elements: the element, the element across its opposite side, and the one across that one's. With $`d_1 < d_2 < d_3`$ the distances of their centroids from the side, measured along its inward normal, each component of the strain (and of the curvature in a shell state) is carried to the middle of the side by the quadratic through the three centroid values,

```math
\boldsymbol{\varepsilon}_{\mathrm{edge}} = \sum_{i=1}^{3} w_i\,\boldsymbol{\varepsilon}^{(i)}, \qquad w_i = \prod_{j \neq i} \frac{-d_j}{d_i - d_j} ,
```

with the weights computed by `carried_weights`; a column of two elements is carried by the straight line through them. This is the reading of a peak at a hole that the three ligament centroids nearest the hole give when carried to $r = R$. A strain constant or linear along the column is carried unchanged, so an edge under a uniform state reads what its centroids read. The strain is carried, not the stress, so each ply's stress at the edge follows from that strain through the same laminate as at a centroid (Section 6) and the criterion means there what it means at a centroid. A side is read only where the field is smooth: its column holds elements of the side's own laminate alone, none of them has a node a support, load or coupling acts on, and none is clamped inside a grip. A held or loaded edge, and a free edge beside one, whose stress grows as the mesh is refined, is read at the centroids as before. The points and their ply states are computed by `edge_states`; each point's strength ratios, by the same engine call a centroid takes, are computed by `edge_strength_ratios`. The first ply to fail moves to an edge point only where that point reads lower than every centroid by more than the tie tolerance, so a model whose edges carry what their centroids carry keeps its answer; ties among edge points go by position, the first point, the bottom-most ply, the bottom face. This is computed by `at_edges`, which the answer over the gauge section reads among the gauge elements' points alone. The element named is the one whose side it is, and the position given is the middle of that side. The element fields keep their centroid values, the quantity the reference solvers print at an element, and the validation cases compare those.

A plate's held edge is read the same way where its supports hold the edge's rotation across it, as a clamped edge does (ADR-0108 amendment 7). Under a pressure or a moment the bending moment peaks at such an edge, where the support sets the slope, and falls away from it within a fraction of the span, so the first row's centroids read it half an element in: about 44 % low on 25 mm elements of a 200 mm clamped square, where the closed form gives the edge moment $M = 0.0513\,q\,a^2$ for Poisson's ratio 0.3 (Timoshenko and Woinowsky-Krieger, *Theory of Plates and Shells*, 2nd ed., Table 35). A side whose two nodes are held out of the plane and in the rotation about the side's own line is read for the element beside it that the supports do not hold at all four corners, with the strain and the curvature carried there from the column behind it by the weights above. The support's own line and a symmetry plane do not stop a column; a node another support holds out of the plane or pins in its plane does, so beside a corner where two held edges meet the centroids are read as before, and a side beside a node where a held edge ends at a free one is not read. A simply supported edge, free to turn across itself, carries no moment across it and is not read. A plate loaded in its plane keeps its centroid reading at its held edges: the stress where such an edge ends has no single value and its field reaches along the edge. The points are computed by `held_states` and `merged`, which joins them to the free edges' points.

<!-- code: acted_on, sides_of, carried_weights, edge_states, edge_strength_ratios, at_edges, held_states, merged -->

A bending coupon's loading nose is read the same way (ADR-0085 amendment 4). Its line runs across the strip inside the model, where the bending moment peaks in a kink: the moment is linear in the distance from each support, $`M(y) = \tfrac{1}{2}F\,y`$ up to the nose of a three-point coupon, so a centroid half an element $`h`$ from the line reads $`M`$ short by $`\tfrac{1}{2}F\,\tfrac{h}{2}`$, a fraction $`h/(2a)`$ of the peak with $`a`$ the distance from a support to the nose, and the smallest ratio over the centroids finds the first ply to fail late, on the unsafe side; refining closes that fraction at the first order only. Every element side whose two nodes lie on a nose's node set is read once for each element that shares it, from the column behind it on that element's side of the line, by the same weights as a free side. The moment is linear along each column, so the line's value is carried there unchanged from either side. The nose's own nodes, which its load or its travel acts on, do not stop a column; a support's do, as at a free edge. These points join the free-edge points: the strength check, the working and the answer read them as they read an edge's, and the largest ply stresses on the line, each in its own fibre axes with tension and compression apart, are given beside the centre-line readings. On a constructed [0/90/0] strip (plies 0.25, 0.5 and 0.25 mm, 60 by 10 mm on a 40 mm span, 50 N, `fea/tests/test_three_point_bending.py`) the line reads the largest $`\sigma_1`$ within 0.5 % of laminated beam theory on the screen's 1.25 mm elements, 0.5 % above it at the free edges, where the strip's free width lets it curve across, and the factor by maximum stress within 0.5 % of $`F_{1c}`$ over the beam's top-face stress, where the centroids alone read it 2.7 % late. Under a set travel the nose holds the deflection even across the width, so the strip is no free-width beam there and its largest stress is the centre line's. The points, for the noses a bending coupon's deck names, joined to the free edges' for the answer, are computed by `line_states`, `nose_sets`, `merged` and `answer_edges`; the largest stresses on the line are computed by `nose_line_extremes`.

<!-- code: line_states, merged, nose_sets, answer_edges, nose_line_extremes -->

The answer a result gives is read from these factors (ADR-0085). By each criterion a ply fails at the applied loading when its factor is at most one, the failure index $`1/\lambda_{\mathrm{FPF}}`$ having reached one; otherwise the loading at first-ply failure is the factor times what is applied, and the force the grip carries then is the factor times its reaction, since every quantity of a linear model scales with the loading (a plate's every load together),

```math
u_{\mathrm{FPF}} = \lambda_{\mathrm{FPF}}\,u_{\mathrm{applied}}, \qquad F_{\mathrm{FPF}} = \lambda_{\mathrm{FPF}}\,F_{\mathrm{reaction}} ,
```

computed by `answer_of`. The answer is read over the gauge section when the coupon has one, since a test coupon is accepted when it breaks there. The gauge section is read where the mesh does not set the value (ADR-0108): the elements of the `Gauge` set whose centroid is at least a stand-off $s = \tfrac{1}{4}\min(W, L_g)$ from each tab line, with $W$ the coupon's width and $L_g$ the length between the tab lines, computed by `gauge_reading`. A tab line is the innermost row of the nodes a grip moves as one body, whether its coupling is moved a set distance or pushed by a force (ADR-0108 amendment 1). The corner where a tab line meets a free edge is a point where the model's stress has no finite value, so an element beside it reads higher on every finer mesh; a quarter width is past the zone where that corner sets the smallest strength ratio, and the convergence study of Section 6.4 reports on every run whether the gauge factor has settled. A failure that comes earlier at the clamped edge of a grip or inside the stand-off, where the stress grows as the mesh is refined, is reported beside the answer, never as the answer. A coupon without a gauge section, a plate or a bending coupon, is answered over the whole model, the smallest factor of every element and ply (ADR-0108 amendment 6). A plate has no gauge section and no grips, unless it has two tab regions with a gauge section between them and its supports hold every node of both along the pull, when it is read as a coupon (ADR-0108 amendment 5). A plate without grips marks the whole model's first failures and ply peaks whose element has a held node, a node that the supports on one region hold in both directions in the plane, or across it where the plate bends, fixed or moved by a set amount, on an edge or inside the plate (a pad, the rim of a hole); two regions that hold the same node one direction each hold it too, so long as a neighbour along an element's side is held in both, as an edge held along it by one support and across it by another is (a [0]s strip so clamped reads 2.1183 on 6.25 mm elements, as when one support clamps it); off the plate's edges one direction is enough, since no symmetry plane lies inside a plate (a pad held along $y$ alone, below); a symmetry plane, held in one direction alone, and the corner where two meet are not held. The nodes are computed by `held_nodes`. The fields list the elements with a held node and those beside a point where a held edge meets a free one (`mesh.touching_held`, `mesh.at_held_corners`) for a plate without grips alone, so the page and the MCP server tell such a plate from a coupon by that mark and never take its node sets named for grips as grips. Such an element reads its stress half an element in from where the support sets it, so the value changes as the mesh is refined: at the middle of a clamped edge under pressure it is finite and read low on a coarse mesh (a 200 mm square [45/0/-45/90]s clamped all round under 0.03 MPa: a Tsai-Hill factor of 3.8691, 3.2575, 2.9826 and 2.8449 on 12.5, 6.25, 3.125 and 1.5625 mm elements, each step about half the one before). A plate answered in such an element is said to fail first at a held edge, with the advice to solve again on smaller elements before relying on it. On a plate loaded in its plane, a point where a held edge meets a free one has a stress with no finite value, as a tab line has, and an element with that point as a corner is marked apart: its factor keeps falling as the mesh is refined (a plate 200 mm wide and 179 mm long, clamped along its bottom edge and pulled with 110 kN along its length, fails first there with a Tsai-Hill factor of 0.7056 on 2.5 mm and 0.6688 on 2 mm elements), so the number depends on the mesh and how the real support holds the plate decides it, which the answer says in place of the advice. A plate is loaded in its plane when its loads and supports say so: a force along $x$ or $y$ on a node free to move that way, or a support that moves it a set amount along $x$ or $y$, whatever else acts on it. It is read from the deck, never from the solve, so it is the same on every mesh; a share of bending against stretching read from the solve was read at the corner itself, where the stress has no single value, and changed with the mesh (ADR-0108 amendment 6, the fifth review). The membrane stress where a held edge ends at a free one has no finite value whatever bending is added: the strip clamped at one end and pulled by 10 kN, with 0.3 N across its top edge besides, reads 1.6020, 1.4504, 1.2705 and 1.0900 on 4.2, 2.1, 1.05 and 0.525 mm elements, each halving taking more than the one before. An unsymmetric layup pulled in its plane is read the same way: a [0/90/0/90] strip, which bends as it stretches, reads 0.5692, 0.5678, 0.5648 and 0.5594 on those meshes, the steps small but each about twice the one before. So is a plate whose shape is followed (ADR-0142): the strip pulled by 20 kN reads 0.8195, 0.7897 and 0.7629 on 4.2, 3.125 and 2.5 mm elements at its clamped corner. A plate loaded only out of its plane, by a pressure, a force along $z$, a moment, a move along $z$ or a set rotation, is not, followed or not, and its first failure there settles (a 200 mm square clamped along one edge under 0.003 MPa: 1.4383, 1.3355 and 1.2802 on 12.5, 6.25 and 3.125 mm elements; followed and clamped along two opposite edges under 0.03 MPa: 5.9723, 4.5977 and 3.8165 on 25, 12.5 and 6.25 mm). It is computed by `loaded_in_plane`. Along each edge a held run is a row of neighbouring nodes that hold a direction in the plane, $x$ or $y$, fixed or moved by a set amount. A run ends in the middle of an edge where the next node does not hold a direction the run holds, the end of a held stretch. At a corner of the plate it ends only where the run holds both $x$ and $y$ and the next node along the other edge holds neither: a clamped edge that ends at a free one. Where a clamped edge meets a symmetry plane, an edge held across itself alone, the clamp goes on across the plane. Where an edge held in one direction (a roller, a symmetry plane, an edge moved along one direction) ends at a free edge, the stress is finite: a strip held so at both ends and stretched reads the same factor, 3.8383, over the whole model on 5 and on 2.5 mm elements. Where two held edges meet they hold the corner together. A node held alone, a point that stops the plate sliding, starts no run. The runs and their ends are computed by `held_runs`. A convex corner of a region held inside the plate, a corner of a held pad, is such a point too: the plate round it is held on both sides of a wedge of three quarters of a turn, and its first failure there keeps falling with the mesh (a 200 mm square clamped along its bottom and over a 20 mm pad, pulled by 80 kN: 0.9392, 0.7653 and 0.6105 on 10, 5 and 2.5 mm elements; the pad held along $y$ alone: 0.7565, 0.6080 and 0.4843 on 5, 2.5 and 1.25 mm). The rim of a held hole has no such corner, its stress is finite and settles (the same square held round a 20 mm hole: 0.6141, 0.6147 and 0.6149), and it is read at a held edge. The corners are the nodes off the plate's edges, held in its plane in one direction or both, where the elements held at all four corners that meet there turn through less than half a turn, computed by `held_region_corners`. The elements with an end as a corner are computed by `elements_at_held_corners`; on a plate loaded only out of its plane there are none, its stress at such a point being finite. A plate pulled square to a clamped edge was for a time read away from its held corners (ADR-0108 amendments 2, 4 and 5); that reading is withdrawn (amendment 6), since its answer was set by where the stand-off was taken and could lie far from the element that fails first, and the whole model's smallest factor is the answer again, marked where it is read. The basis and its earliest criterion, and the largest ply stresses on the same basis, each ply's in its fibre axes with tension and compression apart, are computed by `verdict_of` and `ply_extremes`.

<!-- code: gauge_reading, held_nodes, loaded_in_plane, held_runs, held_region_corners, elements_at_held_corners, answer_of, verdict_of, ply_extremes -->

An open-hole coupon's answer is read beside its hole, where the mesh round the hole sets how closely the peak is resolved. Its default rows (ADR-0030 amendment 10) were measured on laminates whose stress beside the hole peaks at most 4.219 times the far stress, the Lekhnitskii regression's own case, which reads 1.9 % under on the product's 2 mm elements. A sharper peak is read lower still: a [0/90]2s laminate of IM7/8552, whose peak is 5.458, reads 6.95 % under on the tool's coupon at 2 mm. The peak of an infinite plate of the coupon's laminate pulled along $`p`$, with $`q`$ across it, is Lekhnitskii's (Yeh, NASA CR-179435),

```math
K_t = 1 + \sqrt{2\left(\sqrt{E_p/E_q} - \nu_{pq}\right) + E_p/G_{pq}} ,
```

with the laminate's moduli from its in-plane compliance under force per width times its thickness, computed by `hole_peak`. It is 3 for a laminate stiff alike every way in its plane. Where it is past 4.219, no ply fails at the applied loading and the hole's rows were not studied as below (a solve outside a coupon run), the answer is not known from this mesh: the factor can read high (ADR-0030 amendment 12). A ply that fails still fails, the peak being read low.

<!-- code: hole_peak -->

A coupon run does not rely on that bound: it refines the rows round the hole until its answer settles (ADR-0030 amendment 13). Our kernel solves the coupon with its rows as built, then with every row 1.5 times as many, the nodes round the hole kept odd or even per quarter as built (so the peak is read at the same kind of point at every step) and the rings' growth $`g`$ eased to $`g^{n_0/n}`$ (so $`n`$ rings keep the span of the $`n_0`$ built). A mesh's size is $`h = (N_\theta N_r)^{-1/2}`$, with $`N_\theta`$ the nodes round the hole and $`N_r`$ the rings. From the last three answers $`a_1, a_2, a_3`$ on sizes $`h_1 > h_2 > h_3`$, with $`r_{32} = h_1/h_2`$, $`r_{21} = h_2/h_3`$ and the steps $`d_1 = a_2 - a_1`$ and $`d_2 = a_3 - a_2`$ of one sign, the order the series shows solves (Celik et al. 2008, for the uneven steps whole rows make)

```math
p = \frac{1}{\ln r_{21}} \left| \ln\left|\frac{d_1}{d_2}\right| + \ln\frac{r_{21}^{\,p} - 1}{r_{32}^{\,p} - 1} \right| ,
```

computed by `observed_order`, and the error left in $`a_3`$ is the grid convergence index

```math
e = \frac{F_s\,|d_2|}{\left(r_{21}^{\,q} - 1\right)|a_3|} ,
```

computed by `estimate`. Without its factor of safety it is Richardson's extrapolation. The order $`q`$ and the factor $`F_s`$ take the form reported for Roache's grid convergence index and its later variants, 1.25 where the order the series shows confirms the formal one and 3 where it does not, the order never above the formal one; the window of a tenth and the floor of 0.5 are our reading of a secondary account, not yet checked against the source (ADR-0030 amendment 13), and the rule stands here on the amendment's regression cases and the watch row: where $`|p - p_f| \le 0.1\,p_f`$, with $`p_f = 2`$ the formal order of the edge read (the bilinear element's centre, second order on the O-grid's even rows, carried to the edge by a quadratic), $`q = p_f`$ and $`F_s = 1.25`$; otherwise $`q = \min(\max(0.5, p), p_f)`$ and $`F_s = 3`$. This is computed by `order_and_safety`. An order above the elements' own is shown by chance, when one step shrinks, and taken as it is it makes the estimate too small, so it is never used. The rule is watched on every run: where the series from the rows as built has four meshes or more, the estimate made from each three in a row is set against the step the next mesh made, $`|a_4 - a_3| / |a_3|`$, which is the least the error in $`a_3`$ can be when the series moves one way. An estimate under it is recorded as a warning in the run's checks. This is computed by `watch`. The answer has settled when the steps are of one sign, $`p > 0`$ and $`e`$ is under 0.5 %. Where the next rows would pass the 40,000-element limit, the three meshes are the largest rows that fit and those rows divided by 1.5 and by 2.25. The series is computed by `settle`. A series that does not settle leaves the answer not known from this mesh, unless a ply fails and every finer mesh lowered the factor, which is checked by `hole_not_known`; the answer, the fields and the model files are on the last rows of the series.

<!-- code: settle, observed_order, estimate, order_and_safety, watch, hole_not_known -->

With no failure criterion the run has no factor, and its stresses beside the hole read as low on the rows as built as the factor reads high there, so the same series, estimate and mark settle the peak stress at the hole instead (ADR-0030 amendment 14). That stress is the laminate's stress along the hole's edge, the mean of its plies' stresses through the thickness, $`\bar{\sigma} = \frac{1}{h}\sum_k t_k \tfrac{1}{2}(\sigma^{(k)}_{\text{bottom}} + \sigma^{(k)}_{\text{top}})`$ in the laminate's axes, at the free-edge points inside the coupon's outline, with each ply's stress from the strain carried to the edge as the strength check reads it. A free edge carries no stress across it, so the stress along it is the principal stress of $`\bar{\sigma}`$ of the larger magnitude, $`\tfrac{1}{2}(\bar{\sigma}_x + \bar{\sigma}_y) \pm \sqrt{\tfrac{1}{4}(\bar{\sigma}_x - \bar{\sigma}_y)^2 + \bar{\tau}_{xy}^2}`$, and the peak is the largest in magnitude over those points. On the ligament it is the stress along the pull, $`K_t S`$ in Lekhnitskii's solution. It is read for every open-hole coupon, whether or not it names a standard. This is computed by `hole_edge_stress`.

<!-- code: hole_edge_stress -->

The series refines the rows and holds the ringed square's extent and the plate's elements beyond it as built, so its estimate cannot see an error they make (ADR-0030 amendment 15). On elements large against the hole the stress just beyond the square is read coarsely, and the answer settles away from the closed form: on the Lekhnitskii regression's coupon (Section 7) with axis 1 across the pull and elements of 5 mm, twice the hole's radius, the rows on a ring of 2 radii settle R at 3.5315 within an estimated 0.48 %, 1.4 % above the 3.4833 a ring of 6 radii gives at the largest rows the limit allows. So a settled answer is solved once more on its rows with the square's half-side, in hole radii, $`\rho' = \min(2\rho, \rho_{\max})`$, where $`\rho_{\max} = \big(\min(W/2,\ L/2 - L_t) - h_e\big)/R`$ leaves a row of the plate's elements of size $`h_e`$ between the square and the plate's side or a grip's tab. The nodes round the hole and the rings are kept, and so is the first ring's thickness along the axes through the hole, $`t_1 = (\rho - 1)\,R\,(g - 1)/(g^{n} - 1)`$ for $`n`$ rings of growth $`g`$: the wider ring's growth $`g'`$ solves $`(g'^{n} - 1)/(g' - 1) = \tfrac{\rho' - 1}{\rho - 1}\,(g^{n} - 1)/(g - 1)`$, so the check moves the ring alone and its elements are as many, the plate's beyond it fewer. Where the answer moves by no more than the mark, 0.5 %, it stands. Otherwise the series begins again from the rows as built on the wider ring, which is checked in turn, at most three times, from the default 2 radii to 16. A ring the plate lets widen by less than a quarter reaches its side, and nothing beyond it is left to check. An answer a wider ring still moves after the third check, or whose wider ring would pass the element limit, is not known from this mesh, unless a ply fails and every finer mesh and the wider ring lowered the factor. On the coupon above the check moves R 1.1 %, the series on 4 radii settles at 3.4881, and a ring of 8 radii moves that 0.09 %; with axis 1 along the pull, 0.98 % and then 0.09 %, settling at 0.78267. On the product's 2 mm elements, 0.8 of the hole's radius, the check moves R 0.15 % and 0.16 % and the ring stays as built. The run's spec, answer, fields and model files are on the ring used; the twin keeps the ring as built with the rows. The wider ring is computed by `with_ring` and `widest_ring`, and the check is part of `settle`.

<!-- code: with_ring, widest_ring -->

A bending coupon's mesh is refined the same way, the whole mesh at once (ADR-0030 amendment 16). Our kernel solves the strip as built, then with an element size 1.5 times smaller, and so on, each mesh laid as the form lays one from a size: as many columns across the width, and rows in each span between the support and nose lines, as the size goes into each, to the nearest whole, a half rounded up so a symmetric strip keeps a mesh symmetric about its nose. This is computed by `counts` and `mesh_at`. A mesh's size is $`h = N^{-1/2}`$ with $`N`$ its elements. Two quantities are settled by the rule above, each by its own estimate: the answer (the verdict's factor, or with no criterion the largest $`\sigma_1`$ on the nose's line), and how the strip bends (the deflection under the nose, or under a nose moved by a set travel the force the noses carry, computed by `bend_of`). The formal order the rule compares a series with is stated per quantity in one table: 2 at a hole's edge, 2 for the deflection under a nose and the force on it, which are the bilinear element's displacements and their reactions, and none for the answer on a nose's line, nor for any quantity no one has shown an order for. The answer has none because it is the largest reading over the points on the line, and on every strip measured that point lies within about a millimetre of a free side, inside the layer about the laminate's thickness wide where the plate's edge bends it; as the mesh is refined the point moves within that layer, so the order three meshes show is chance. A quantity with no formal order always takes the unsure branch: $`q = \min(\max(0.5, p), 2)`$ and $`F_s = 3`$. Such a quantity may also close by turns, from either side. Where its last step turns back and is shorter than the one before, $`-1 < d_2/d_1 < 0`$, and four answers or more are solved, its error left is three times the whole range of the last three,

```math
e = \frac{3\left(\max(a_1, a_2, a_3) - \min(a_1, a_2, a_3)\right)}{|a_3|} ,
```

computed by `oscillating`: the wider of two published bounds for a series that does not move one way, half the range with no factor (Stern et al. 2001) and three times the largest difference among the solutions (Eça and Hoekstra), both our reading of secondary accounts, not yet checked against the sources. Three answers cannot show where an oscillation turns, so they give no estimate; nor does a turn as long as the step before or longer, and a quantity with a formal order that turns, as a hole's edge may, is refined again as before. The estimates of both quantities are computed by `estimates`; the mesh has settled when both are under 0.5 %, and the run's answer, its fields and the model it downloads are on the last mesh, its columns and rows written into the spec in place of the size, computed by `with_mesh`. CalculiX checks our kernel on the mesh as built. A study that does not settle within 40,000 elements leaves the answer not known from this mesh, unless a ply fails and every finer mesh lowered the factor, which is checked by `bend_not_known`.

<!-- code: counts, mesh_at, bend_of, oscillating, estimates, with_mesh, bend_not_known -->

A plate loaded only out of its plane has its mesh refined the same way (ADR-0030 amendment 17); whether a plate is so loaded, with no force and no moved support along its plane, is checked by `out_of_plane`. Each mesh is laid as the form lays one from a size, as many columns and rows as the size goes into the width and the length, each to the nearest even count so a node line runs through the plate's middle, and where a count near it keeps every drawn region's sides on node lines, that count, computed by `nearest`. Two quantities are settled by the rule above: the answer over the whole plate, read at its element centroids, its free edges and its held edges as the run reads it (or with no criterion the largest $`\sigma_1`$ over the same points), and the largest deflection, the nodes' largest $`|w|`$, both computed by `answer_and_deflection`. A largest $`\sigma_1`$ reached at several points to within round-off ($`10^{-9}`$ of it; a plate bent alike both ways has four equal centroids round its middle) is named at the one nearest the plate's middle, then the lowest $`y`$, then the lowest $`x`$, so every machine names the same place. The deflection closes at the bilinear element's second order, 1.97 and 1.98 on the two plates measured whose stress is regular; the answer has no formal order. At a corner where two simply supported edges meet, on a laminate whose bending and twisting are coupled ($`D_{16}`$ or $`D_{26}`$ not zero), the plate model's stress has no finite value: the answer is read beside that corner on every mesh and falls without end, at an order near 0.4, while the deflection settles (ADR-0108 amendment 8). The corners of the supports are found from the deck (a plate corner held out of its plane, an end of a held run, a convex corner of a held region), computed by `corner_nodes`; an answer read beside one on the last three meshes that moves toward failure at each step is a corner that grows, checked by `at_a_corner`. Its answer is not known from this model, failing or not, and elsewhere a study that does not settle is read as a bending coupon's, which is checked by `plate_not_known`.

<!-- code: out_of_plane, nearest, answer_and_deflection, corner_nodes, at_a_corner, plate_not_known -->

The working behind the answer (ADR-0103) is this chain written out for the first ply to fail by maximum stress and by Tsai-Hill, on the answer's basis: the ply's strain in its fibre axes, its stress as $`\boldsymbol{\sigma} = \mathbf{Q}\,\boldsymbol{\varepsilon}`$ with the engine's reduced stiffness, the criterion's ratio, and the loading at first-ply failure. Each step holds its formula, the formula with the values in place and the result; values are put in to six significant figures and results are written to four, so a step repeated by hand meets its result. It is no second calculation of the answer. A chain is written only when the stiffness times the stored strain gives the stored stress and the engine's criterion, called again on that stress, gives the stored factor, each to a relative $`10^{-9}`$; this is checked by `working_of`. A stress that is zero to roundoff is written as zero and sets no limit.

<!-- code: working_of -->

## 8. The flat shell: bending, transverse shear and pressure (`shell.py`)

The membrane of the sections above stays the kernel for the in-plane coupons; every result it gives is pinned by the cases and records above. A deck that bends, carries a pressure, prescribes or loads a degree of freedom out of the plane, or has an unsymmetric layup goes to the flat shell of this section (ADR-0053), which keeps the same mesh, the same four-node element and the same engine laminate law. Which kernel a deck gets is computed by `needs_shell`, the dispatch is computed by `solve_deck`, and what the membrane refuses when it is asked directly is checked by `membrane_limits`.

<!-- code: needs_shell, solve_deck, membrane_limits -->

### 8.1 Kinematics and the laminate law

Each node carries five degrees of freedom, $`u, v, w, \theta_x, \theta_y`$: the translations along x, y, z and the rotations about the x and y axes, Abaqus dofs 1 to 5. The drilling rotation, dof 6, has no stiffness in a flat plate and is dropped (a boundary on it is noted, a load on it refused). The displacement through the thickness is that of the first-order shear deformation theory (Whitney, *Structural Analysis of Laminated Anisotropic Plates*, 1987, Eq. 10.1, written with the rotations about the axes, $`\psi_x = \theta_y`$ and $`\psi_y = -\theta_x`$):

```math
u(x, y, z) = u_0 + z\,\theta_y, \qquad v(x, y, z) = v_0 - z\,\theta_x, \qquad w(x, y, z) = w ,
```

so the in-plane strain is $`\boldsymbol{\varepsilon} = \boldsymbol{\varepsilon}_0 + z\,\boldsymbol{\kappa}`$ with the membrane strain of the bilinear quadrilateral and the curvatures (Whitney Eqs. 10.2 and 10.3)

```math
\boldsymbol{\kappa} = \begin{bmatrix} \kappa_x \\ \kappa_y \\ \kappa_{xy} \end{bmatrix}
= \begin{bmatrix} \partial \theta_y / \partial x \\ -\,\partial \theta_x / \partial y \\ \partial \theta_y / \partial y - \partial \theta_x / \partial x \end{bmatrix},
\qquad
\boldsymbol{\gamma} = \begin{bmatrix} \gamma_{xz} \\ \gamma_{yz} \end{bmatrix}
= \begin{bmatrix} \partial w / \partial x + \theta_y \\ \partial w / \partial y - \theta_x \end{bmatrix}
```

the transverse shear strains (Whitney Eq. 10.4), constant through the thickness. The section forces follow the engine's laminate law with $`\mathbf{B}`$ kept ([engine theory](../../engine/docs/theory.md), laminate stiffness; Whitney Eq. 10.5) and the shear law of Whitney Eqs. 10.6 and 10.7:

```math
\mathbf{N} = \mathbf{A}\boldsymbol{\varepsilon}_0 + \mathbf{B}\boldsymbol{\kappa}, \qquad
\mathbf{M} = \mathbf{B}\boldsymbol{\varepsilon}_0 + \mathbf{D}\boldsymbol{\kappa}, \qquad
\mathbf{Q} = \mathbf{H}\boldsymbol{\gamma}, \qquad
\mathbf{H}^{-1} = \int_{-h/2}^{h/2} \mathbf{T}(z)^{\mathsf{T}}\, \mathbf{C}(z)^{-1}\, \mathbf{T}(z)\, dz , \qquad
\mathbf{C} = \begin{bmatrix} \bar{Q}_{55} & \bar{Q}_{45} \\ \bar{Q}_{45} & \bar{Q}_{44} \end{bmatrix}_k ,
```

with $`\bar{Q}_{55} = G_{13} c^2 + G_{23} s^2`$, $`\bar{Q}_{44} = G_{13} s^2 + G_{23} c^2`$, $`\bar{Q}_{45} = (G_{13} - G_{23})\, c\, s`$ for a ply at angle $`\theta`$ ($`c = \cos\theta`$, $`s = \sin\theta`$), the ply's transverse shear stiffness in the laminate axes, computed by `ply_shear_moduli`, and $`\mathbf{T}(z)`$ the shear stress through the thickness per unit shear force of Section 8.6, $`\boldsymbol{\tau}(z) = \mathbf{T}(z)\,\mathbf{Q}`$ (ADR-0053 amendment 3). The shell's shear energy per unit area, $`\tfrac12 \mathbf{Q}^{\mathsf{T}}\mathbf{H}^{-1}\mathbf{Q}`$, is so that of its plies carrying the shear that their equilibrium gives when the plate bends about each axis in turn, the shear correction of Whitney (J. Appl. Mech. 40, 1973, 302-304) taken over both directions. $`\mathbf{T}`$ is quadratic through each ply, so three Gauss points a ply integrate it exactly. A homogeneous plate carries the parabolic shear and gets $`\mathbf{H} = \tfrac56 G h\,\mathbf{I}`$, Reissner's value; a laminate gets its own factor, which for a cross-ply laminate of plies much stiffer along the fibre than in transverse shear lies well below 5/6 and differs between the two directions. With it the first-order deflection of a thick cross-ply plate comes much nearer the elasticity solution than with 5/6, while the bending stress on the faces, which the theory takes as linear through the thickness, does not; the laminates and spans measured are in ADR-0053 amendment 3. Until 2026-12-04 every laminate took $`k = 5/6`$ of $`\sum t_k \mathbf{C}_k`$ (Whitney Section 10.4 lists 5/6, $`\pi^2/12`$ and 2/3 as the values in use). A section that states `*Transverse Shear Stiffness` keeps its own $`K_{11}, K_{22}, K_{12}`$, turned from the section's local axes to the laminate's as $`\mathbf{H} = \mathbf{R}^{\mathsf{T}}\mathbf{K}\mathbf{R}`$, and the Abaqus and Ansys files we write state ours (`*Transverse Shear Stiffness`, `SECCONTROL`), so another program solves the shell we solve. While a section states it, Abaqus gives no estimate of the shear stress between the plies (`TSHR13`, `TSHR23`); the Abaqus file says so beside it, and that commenting the two lines out lets Abaqus compute its own stiffness from the plies, which its documentation calls a less accurate approximation for plies not symmetric about the midsurface (Elements Guide, "Shell Section Behavior"). $`\mathbf{M}`$ is the moment per unit width in N and $`\mathbf{Q}`$ the transverse shear force per unit width in N/m. A lamina must state $`G_{13}`$ and $`G_{23}`$; an isotropic material takes both equal to $`G`$. The plies' stiffness and the section's are computed by `shear_stiffness_of_plies` and `transverse_shear_stiffness`, and the section with $`\mathbf{A}`$, $`\mathbf{B}`$, $`\mathbf{D}`$ and $`\mathbf{H}`$ is computed by `shell_section_stiffness`.

<!-- code: ply_shear_moduli, shear_stiffness_of_plies, transverse_shear_stiffness -->

<!-- code: shell_section_stiffness -->

### 8.2 The MITC4 element

The element is the bilinear quadrilateral of the membrane with the five dofs per node, and the element dof vector is $`\mathbf{u}_e = [u_1, v_1, w_1, \theta_{x1}, \theta_{y1}, \dots, \theta_{y4}]^T`$. With the physical derivatives $`\partial N_i / \partial x`$ and $`\partial N_i / \partial y`$ of the bilinear quadrilateral, the membrane strain is $`\boldsymbol{\varepsilon}_0 = \mathbf{B}_m \mathbf{u}_e`$ and the curvature $`\boldsymbol{\kappa} = \mathbf{B}_b \mathbf{u}_e`$, with the rows of $`\mathbf{B}_m`$ computed by `membrane_rows` and the rows of $`\mathbf{B}_b`$ computed by `bending_rows`:

```math
\mathbf{B}_{b,i} = \begin{bmatrix} 0 & 0 & 0 & 0 & \partial N_i / \partial x \\ 0 & 0 & 0 & -\partial N_i / \partial y & 0 \\ 0 & 0 & 0 & -\partial N_i / \partial x & \partial N_i / \partial y \end{bmatrix}.
```

<!-- code: membrane_rows -->

<!-- code: bending_rows -->

A displacement-based bilinear plate element locks as the plate gets thin, because the bilinear $`w`$ cannot make $`\boldsymbol{\gamma}`$ vanish while bending. The MITC4 element of Bathe and Dvorkin (K.-J. Bathe, *Finite Element Procedures*, 2nd ed., 2014, Chapter 5, the mixed-interpolated plate elements) interpolates the transverse shear strains from their values at the edge midpoints instead. In natural coordinates the covariant shear strains of the bilinear fields are

```math
\gamma_\xi = \frac{\partial w}{\partial \xi} + \frac{\partial x}{\partial \xi}\theta_y - \frac{\partial y}{\partial \xi}\theta_x, \qquad
\gamma_\eta = \frac{\partial w}{\partial \eta} + \frac{\partial x}{\partial \eta}\theta_y - \frac{\partial y}{\partial \eta}\theta_x ,
```

computed by `covariant_shear_rows` at a point. The assumed field takes $`\gamma_\xi`$ at the midpoints A $`(0, 1)`$ and C $`(0, -1)`$ and $`\gamma_\eta`$ at D $`(1, 0)`$ and B $`(-1, 0)`$, and interpolates each linearly across the element,

```math
\gamma_\xi(\xi, \eta) = \tfrac12 (1 + \eta)\, \gamma_\xi^A + \tfrac12 (1 - \eta)\, \gamma_\xi^C, \qquad
\gamma_\eta(\xi, \eta) = \tfrac12 (1 + \xi)\, \gamma_\eta^D + \tfrac12 (1 - \xi)\, \gamma_\eta^B ,
```

and the Cartesian strains follow from $`[\gamma_\xi, \gamma_\eta]^T = \mathbf{J}\,[\gamma_{xz}, \gamma_{yz}]^T`$ with the Jacobian of the bilinear quadrilateral. The rows of the resulting $`\mathbf{B}_s`$, $`\boldsymbol{\gamma} = \mathbf{B}_s \mathbf{u}_e`$, are computed by `shear_rows`. On a pure bending field $`w = -\kappa x^2 / 2`$, $`\theta_y = \kappa x`$, the tied strains vanish at every point, which the displacement-based element cannot do.

<!-- code: covariant_shear_rows -->

<!-- code: shear_rows -->

The element stiffness, with the 2 by 2 Gauss rule of the bilinear quadrilateral and the laminate matrices of the shell's kinematics and laminate law above, is computed by `element_stiffness_shell`:

```math
\mathbf{k}_e = \sum_{g} w_g\, \det \mathbf{J}_g \left( \mathbf{B}_m^T \mathbf{A} \mathbf{B}_m + \mathbf{B}_m^T \mathbf{B} \mathbf{B}_b + \mathbf{B}_b^T \mathbf{B} \mathbf{B}_m + \mathbf{B}_b^T \mathbf{D} \mathbf{B}_b + \mathbf{B}_s^T \mathbf{H} \mathbf{B}_s \right).
```

It is symmetric and has exactly six zero eigenvalues: three translations, the two tilts and the in-plane rotation; no spurious mode.

<!-- code: element_stiffness_shell -->

A uniform pressure $`p`$ on an element (`*Dload` with the P label) becomes the consistent nodal forces on $`w`$, computed by `pressure_loads`:

```math
f_{w,i} = -\,p \sum_g w_g\, \det \mathbf{J}_g\, N_i(\xi_g, \eta_g) ,
```

the sign being positive against the element normal, which is $`+z`$ for counterclockwise nodes: the pressure presses on the top face, as Abaqus's `*Dsload` P on a shell's SPOS face does. The P label of `*Dload` on a shell element is positive along the normal in Abaqus and in CalculiX alike (Abaqus 2025, ADR-0053 amendment 1; CalculiX, run on 2026-10-28, `fea/checks/calculix-conventions.toml`, `pressure_direction`), so both decks write $`-p`$ and the deck reader takes a `*Dload` P as $`-p`$.

<!-- code: pressure_loads -->

### 8.3 Constraints, assembly and solution

Degrees of freedom are numbered $`5i`$ to $`5i + 4`$ for node $`i`$. A kinematic coupling aliases every coupled dof the coupling names (dofs 1 to 5; dof 6 is dropped) to the reference node's, so a coupled edge translates and tilts with its reference node and the reference node's reaction carries the summed forces and moments. Prescribed values on dofs 1 to 5, concentrated loads on dofs 1 to 5 (forces in N, moments in N m) and the pressure forces are collected on the reduced dofs, with the same conflict and detachment refusals as the membrane's constraints and assembly; all of this is computed by `constraint_map_shell`, and the sparse global stiffness is computed by `assemble_shell`. The partition, the singularity checks and the reactions as the residual at the prescribed dofs are those of the membrane's solution. $`\mathbf{K}_{ff}`$ is symmetric and positive definite once the plate is held, so its sparse LU factors are taken with the ordering for a symmetric pattern and each pivot kept on the diagonal (SuperLU's symmetric mode, ADR-0073 amendment 2), which fills the factors less than the general ordering; they are computed by `factor_stiffness`. Every element's rows and stiffness are formed at once on stacked arrays, by the operations of the single-element functions above in the same order (ADR-0073 amendment 2). A plate whose translation along z or whose tilts are nowhere held is refused with that message. The solve is computed by `solve_shell`.

<!-- code: constraint_map_shell -->

<!-- code: assemble_shell -->

<!-- code: factor_stiffness -->

<!-- code: solve_shell -->

### 8.4 Recovery with faces

At every element's centroid the membrane strain, the curvature and the transverse shear strain are $`\mathbf{B}_m \mathbf{u}_e`$, $`\mathbf{B}_b \mathbf{u}_e`$ and $`\mathbf{B}_s \mathbf{u}_e`$, computed by `element_states`; the section forces, moments and shear forces follow from the shell's laminate law above. Because the curvature is not zero, each ply's strain differs between its bottom and top face, $`\boldsymbol{\varepsilon}(z) = \boldsymbol{\varepsilon}_0 + z\,\boldsymbol{\kappa}`$, so the ply recovery of the membrane (ply stresses in material axes) keeps both faces of every ply (the engine's `ply_surfaces` with the element's curvature) and the strength ratios of first-ply failure are evaluated on each face; the first ply to fail is named with its face, and ties are broken by element, then ply, then the bottom face. A membrane state keeps one value per ply as before.

<!-- code: element_states -->

### 8.5 A pressure that changes over the plate

A plate's pressure may vary over its region as a double half-sine (ADR-0054 amendment 2): over the region's rectangle $`x_0 \le x \le x_1`$, $`y_0 \le y \le y_1`$,

```math
p(x, y) = p_0 \sin\frac{\pi (x - x_0)}{x_1 - x_0} \sin\frac{\pi (y - y_0)}{y_1 - y_0} ,
```

$`p_0`$ at the middle and nothing on its sides. Each element carries the mean of $`p`$ over its own area, by the same bilinear map and three by three Gauss points, $`\bar p_e = \sum_g w_g \det\mathbf{J}_g\, p(x_g, y_g) / \sum_g w_g \det\mathbf{J}_g`$, computed by `element_means` and `pressure_definition`; the deck writes one `*Dload` line per element, and each element's pressure then becomes nodal forces as in Section 8.2. So the total force is the integral of the sine within the Gauss rule's error, $`4 p_0 (x_1 - x_0)(y_1 - y_0)/\pi^2`$ over a whole plate, and on a structured mesh it is the deck the cross-ply Navier case writes (`plate-ss-cross-ply-sinusoidal-navier`, its element averages in closed form): the plate stated with the sine reproduces that case's deflection to $`10^{-8}`$ (`tests/test_varying_pressure.py`). Between elements the load is a staircase of element means, which converges to the sine as the mesh is refined.

<!-- code: element_means, pressure_definition -->

### 8.6 The shear stress through the thickness

The shell's transverse shear strain is constant through the thickness, so its constitutive shear stress, a ply's $`G_{13}`$ or $`G_{23}`$ times that strain, steps from ply to ply and is not zero on the free faces: it is not the stress between the plies. Each ply's shear stress through the thickness, and so the interlaminar shear stress at each interface between two plies, is taken instead from the equilibrium of the plies, $`\partial \tau_{xz}/\partial z = -(\partial \sigma_x/\partial x + \partial \tau_{xy}/\partial y)`$ and $`\partial \tau_{yz}/\partial z = -(\partial \tau_{xy}/\partial x + \partial \sigma_y/\partial y)`$, with the in-plane stress of a ply $`\bar{\mathbf{Q}}(z)(\mathbf{b} + z\,\mathbf{d})`$ times the moments' gradient ($`\mathbf{b}`$, $`\mathbf{d}`$ the blocks of the inverse of the ABD matrix) and the plate taken to bend cylindrically about each axis, $`\partial\mathbf{M}/\partial x = (Q_x, 0, 0)`$ and $`\partial\mathbf{M}/\partial y = (0, Q_y, 0)`$, the in-plane forces constant (Rolfes and Rohwer, 1997; the estimate Abaqus and Nastran print for a composite shell). With $`\mathbf{F}(z) = \int_{-h/2}^{z} \bar{\mathbf{Q}}(\zeta)(\mathbf{b} + \zeta\,\mathbf{d})\, d\zeta`$,

```math
\tau_{xz}(z) = -\left(F_{11}\, Q_x + F_{32}\, Q_y\right) , \qquad \tau_{yz}(z) = -\left(F_{31}\, Q_x + F_{22}\, Q_y\right) ,
```

quadratic through each ply and continuous across the interfaces. It is zero on the bottom face by construction and on the top face because $`\mathbf{F}(h/2) = \mathbf{A}\mathbf{b} + \mathbf{B}\mathbf{d} = \mathbf{0}`$, and it integrates to the shear forces because $`\int z\,\bar{\mathbf{Q}}(\mathbf{b} + z\,\mathbf{d})\,dz = \mathbf{B}\mathbf{b} + \mathbf{D}\mathbf{d} = \mathbf{I}`$. Each element's stresses on both faces of every ply, in the laminate axes and turned to the ply's fibre axes as $`\tau_{13} = c\,\tau_{xz} + s\,\tau_{yz}`$, $`\tau_{23} = -s\,\tau_{xz} + c\,\tau_{yz}`$ ($`S_{13}`$ and $`S_{23}`$), from factors at the interfaces fixed once per section, are computed by `shear_through_thickness` and `transverse_shear_stresses`. Cylindrical bending leaves out the part of the shear force carried by the twisting moment's gradient, $`\partial M_{xy}/\partial y`$ in $`Q_x`$, which loads the plies by their shear stiffness rather than their bending stiffness. Along the outer plies' fibres that is a few percent, but across them, where the twisting moment carries much of the shear force, it is not: on the simply supported cross-ply plate of the closed forms, the shear at its midplane across the outer plies' fibres read 12.9 and 13.7 % above three-dimensional elasticity on 16 and 32 elements a side, not closing as the mesh is refined. So the moments' gradients are taken from the solve itself (ADR-0053 amendment 10): at each element's centroid the slopes of the least-squares plane through the moments $`\mathbf{M} = (M_x, M_y, M_{xy})`$ at the centroids of the element and of every element of its section sharing a node with it, $`\mathbf{G} = [\partial\mathbf{M}/\partial x,\ \partial\mathbf{M}/\partial y]`$, computed by `moment_gradients`. The plies' equilibrium with them is

```math
\tau_{xz}(z) = -\left((\mathbf{F}\,\partial_x\mathbf{M})_1 + (\mathbf{F}\,\partial_y\mathbf{M})_3\right) , \qquad \tau_{yz}(z) = -\left((\mathbf{F}\,\partial_x\mathbf{M})_3 + (\mathbf{F}\,\partial_y\mathbf{M})_2\right) ,
```

which integrates to $`(\partial_x M_x + \partial_y M_{xy},\ \partial_x M_{xy} + \partial_y M_y)`$ and is the cylindrical estimate above when $`\mathbf{G}`$ is $`(Q_x, 0, 0)`$ and $`(0, Q_y, 0)`$. Whatever of the element's own shear forces lies beyond that integral is shared by cylindrical bending, so the stress always integrates to the element's shear forces; an element whose neighbours do not span the plane, a strip one element wide, gets $`\mathbf{G} = \mathbf{0}`$ and the cylindrical estimate alone. $`\mathbf{F}`$ at the interfaces and at each ply's mid-height is computed by `shear_integrals`, and the stress is computed by `shear_of_gradients`. It closes on three-dimensional elasticity as the mesh is refined (ADR-0053 amendment 10). Since it is quadratic in each ply, each element also keeps every ply's mid-height value, and a height inside a ply is read on the parabola through its faces and its middle (ADR-0181 amendment 6). Like every element value it is read at the element's centroid, half an element from an edge.

Cylindrical bending is bending about two lines, so the factors depend on which two. They are evaluated once per laminate, in its own axes, the 0 degree direction of the layup as stated (the deck's orientation, or the coupon's length), and turned to the global axes as $`\mathbf{T} = \mathbf{R}^{\mathsf{T}}\mathbf{T}_{own}\mathbf{R}`$ and $`\mathbf{H} = \mathbf{R}^{\mathsf{T}}\mathbf{H}_{own}\mathbf{R}`$ (Section 8.1's stiffness), with $`\mathbf{R} = \begin{bmatrix} c & s \\ -s & c \end{bmatrix}`$ for the orientation's angle from global $`x`$, computed by `own_axes` (ADR-0053 amendment 7). Evaluated in axes 45 degrees from its own, a cross-ply laminate gets a markedly different $`H_{yy}`$ (ADR-0053 amendment 7), and until 2026-12-09 a deck's part turned in its plane by anything but a quarter turn was evaluated in the assembly's axes: a thick cross-ply cantilever turned 45 degrees moved 1.1 % more than unturned. A quarter turn bends about the same two lines and changes nothing. The laminate's own axes are a convention of the rule, not a property of the laminate: a rule free of any frame, built from cylindrical bending along every direction and kept to its mean and second harmonic, was tried on 2026-12-09 and failed its pre-registered check, reading the deflection of a clamped antisymmetric [30/-30]2 plate 4.4 and 6.7 points further from one solid element per ply than this rule, at spans of ten and five thicknesses, because it drops the fourth harmonic of that bending's compliance, 2 to 7 % of its mean on the laminates measured.

<!-- code: shear_through_thickness, transverse_shear_stresses, own_axes, moment_gradients, shear_integrals, shear_of_gradients -->

### 8.7 How thick a laminate is for a shell

The shell is first-order: each ply's in-plane strain is linear through the thickness and the shear strain through it constant. Elasticity departs from that as the shear through the thickness takes a larger part in the plate's deformation, which grows with the thickness over the span and with the plies' stiffness along the fibre over their transverse shear stiffness. How large that part is in a solved result is read from its own energy, the shear's over the bending's, summed over the elements at their centroids with each element's area $`A_e`$:

```math
\Phi = \frac{\sum_e (\gamma_{xz} Q_x + \gamma_{yz} Q_y)_e\, A_e}{\sum_e (\kappa_x M_x + \kappa_y M_y + \kappa_{xy} M_{xy})_e\, A_e} ,
```

computed by `ShellSolution.shear_share`, and none where bending and shear together store under a hundredth of the energy, the rest stretching. Under a load shaped as a simply supported plate's first mode it is the shear's deflection over the bending's: for a square plate of one material $`\Phi = \pi^2 (h/a)^2 / (3 (1 - \nu) k)`$, 5.6 $`(h/a)^2`$ with $`\nu = 0.3`$ and $`k = 5/6`$; a cross-ply laminate of plies much stiffer along the fibre than in transverse shear has a coefficient more than ten times larger on a thin plate, the shell element reading it from its own energies. Above $`\Phi = 0.05`$ the laminate is said to be thick for a shell (ADR-0053 amendment 5): on the cross-ply plates measured there, the face's bending stress falls below the elasticity solution by roughly a fifth of $`\Phi`$, so 0.05 is about a percent.

<!-- code: ShellSolution.shear_share -->

On a thick laminate the line also says what the shell's one shear stiffness cannot follow. The plies' rule (Sections 8.1 and 8.6) with the plate bent cylindrically along a direction $`\mathbf{n}`$ gives a shear flexibility $`c(\mathbf{n})`$ with harmonics 0, 2, 4 and 6 of its angle; a stiffness $`\mathbf{H}`$ keeps only the first two, $`\mathbf{n}^{\mathsf{T}}\mathbf{H}^{-1}\mathbf{n}`$, so the fourth and sixth are the shell element's own uncertainty in any axes. Their largest sum over the mean, from 24 directions, is computed by `shear_direction_spread` and `section_shear_spread`; its largest over the sections is computed by `direction_spread`. It is none for one material, 5.3 % for [0/90]s and 9.9 % for [0/45/-45/90]s of IM7. From 1 % the shell's thickness line adds that figure, as the share of the shear's part of the answer that is uncertain. A frame-free rule meant to remove it did worse on a clamped angle-ply (ADR-0053 amendment 7).

<!-- code: shear_direction_spread, section_shear_spread, direction_spread -->

## 9. The quantities of a test standard (`test_quantities.py`)

A coupon that names a test standard, or states a strain measurement, gets the numbers the standard reduces a test to (ADR-0072), each from the solved model by the standard's own formula. The cross-section the standards divide by disregards a hole, computed by `gross_area`, and through the hole of an open-hole coupon it is the net section, computed by `net_area`:

```math
A = w\,h \quad\text{(D3039 §11.2.2, C1869 Eq. 2)}, \qquad A_{\mathrm{NS}} = (w - D)\,h \quad\text{(C1869 Eq. 5)} ,
```

with $`h`$ the plies times the ply thickness. The stress is the force the coupon carries along its length over that area, computed by `engineering_stress` (D3039 Eq. 6, C1869 Eq. 1); the force is the moving grip's reaction under a displacement and the applied total under a force. The strain measurement is modelled by two nodes on the coupon's centre line at its two ends, $`y = L/2 \mp L_g/2`$, where the form's mesh puts a node row; its strain is their change of distance over their distance, computed by `extensometer_strain` (D3039 Eq. 7):

```math
\varepsilon = \frac{v_{\mathrm{top}} - v_{\mathrm{bottom}}}{y_{\mathrm{top}} - y_{\mathrm{bottom}}} .
```

The chord modulus between the strains $`\varepsilon_1 = 1000`$ and $`\varepsilon_2 = 3000`$ microstrain (D3039 Table 3, Eq. 8) is computed by `chord_modulus`. The model is linear, so the stress at a strain is the solved stress scaled by the ratio of the strains, and the chord equals $`\sigma/\varepsilon`$ whatever the range; the stresses and forces at the two ends are reported for the laboratory's load range. Poisson's ratio is minus the transverse strain over the longitudinal one, computed by `poisson_ratio` (D3039 Eq. 9), the transverse strain from the edge nodes across the width at mid-length; an open-hole coupon has none, its mid-length section being the hole's:

```math
E^{\mathrm{chord}} = \frac{\sigma(\varepsilon_2) - \sigma(\varepsilon_1)}{\varepsilon_2 - \varepsilon_1}, \qquad \nu = -\frac{\varepsilon_t}{\varepsilon_l} .
```

ASTM D638 reduces the same record by the same formulas in its own words, the standard's words computed by `reduction_of` from the standard the coupon names (ADR-0075): its modulus of elasticity is the slope of the initial straight line over any segment of it (§11.4), read here between $`\varepsilon_1 = 500`$ and $`\varepsilon_2 = 2500`$ microstrain, the axial strains of its A3.9.8; its area is the least original cross-section (§11.2), on a dog-bone the narrow section's width times the thickness; its Poisson's ratio is A3.10's, the same ratio. On a linear model the slope is $`\sigma/\varepsilon`$ whichever standard reads it. Both are set beside the laminate's $`E_y`$ and $`\nu_{yx}`$ from the engine's ABD, where the coupon's length is $`y`$ (ADR-0065); for an isotropic material these are its own $`E`$ and $`\nu`$. The first-ply-failure factor of the first-ply failure section scales the force, the stresses and the strain to the load at which the first ply fails; that stress on the gross and the net area is a first-ply-failure stress, never the ultimate strength the standards take at a test's maximum force (D3039 Eq. 5, C1869 Eq. 3 and 4), which a linear model does not reach. The block, in the stated units, is computed by `method_summary`.

<!-- code: gross_area, net_area, engineering_stress, extensometer_strain, chord_modulus, poisson_ratio, reduction_of, method_summary -->

## 10. The wing in CalculiX (`wing_model.py`)

The wing generator's finite element check (ADR-0117) builds a CalculiX model of a whole half wing from the same description as its hand calculation (the engine's theory, "Wing analysis"). CalculiX solves it; this package writes the deck, puts the loads on and reads the plies' stresses back through the engine's strength ratios, so every margin is still the engine's (ADR-0001, ADR-0067).

### 10.1 The model

The shape's quadrilateral shell mesh (ADR-0116) becomes eight-node S8R shells, CalculiX's only composite shell (ADR-0030), each carrying its part's whole layup as layers: the face plies, the core, the face plies again. CalculiX 2.21 in the solver image stops on a section of more than 13 layers when, as here, it prints the stresses in the layers' own axes (it keeps an element's point coordinates in a table of 27 points, ADR-0030 amendment 9), so a longer stack has its neighbouring plies of one angle joined into one layer of their summed thickness, the same stiffness with its stresses read at two points through the pair (ADR-0117 amendment 1). A skin's and a web's 0 degree direction is the span and a rib's is the chord; a ply at $`\theta`$ turns from it about the element's normal. The skins are curved, so the elements are grouped by the direction of their normal in steps of 2 degrees and each group gets its own orientation, which keeps every fibre within one degree of where it should lie; the groups are computed by `orientation_groups`. The ply's out-of-plane constants follow ADR-0090 ($`E_3 = E_2`$, $`G_{13} = G_{12}`$, $`G_{23} = E_2/3`$, $`\nu_{13} = \nu_{23} = 0`$); the core takes a thousandth of its stated moduli in its plane, since it carries no load there: a honeycomb, stiff through its thickness and in shear across it, has next to nothing in it.

A section with a core takes other transverse shear moduli (ADR-0117 amendment 4). CalculiX expands a composite shell into one brick through the thickness, whose layers share one transverse shear strain, so their stiffnesses add side by side: with each layer's own moduli the stiff plies would carry nearly all of the shear and the section would be many times too stiff. In a sandwich the layers carry one force one after another, and the soft core gives nearly all of the flexibility. The section's own stiffness is the plies' equilibrium's, $`\mathbf{H}`$ of Section 8.6, as our own shell takes it, its core an isotropic one of its shear modulus; over the thickness $`h`$ it is computed by `core_transverse`. Every layer of the section, at its angle $`\theta_k`$ with $`\mathbf{R}_k`$ the turn into its fibre axes, is then written with

```math
\begin{bmatrix} G_{13} & \\ & G_{23} \end{bmatrix}_k = \mathrm{diag}\left(\mathbf{R}_k\,\frac{\mathbf{H}}{h}\,\mathbf{R}_k^T\right),
```

computed by `layer_transverse`, so that the layers side by side add up to $`\mathbf{H}`$. The off-diagonal term, which a turned layer has no place for, is left out; it is nothing where $`\mathbf{H}`$ is the same in both directions, which is nearly so for a core of one shear modulus. A section without a core keeps its plies' own moduli.

<!-- code: core_transverse, layer_transverse -->

The skins run round the whole airfoil, as the shape draws them, or only between the spars (`skins = "box"`), the hand calculation's box. The root is clamped: every node at $`y = 0`$ in all six freedoms.

### 10.2 The loads by superposition

The model is solved once for each of four load patterns: the hand calculation's spanwise lift for 1 N on the half wing, a uniform pitching moment of 1 N·m per metre, and the aileron's lift and moment of 1 N and 1 N·m per metre over its span. The spanwise lift is Schrenk's, the mean of a uniform and an elliptical load, computed by `schrenk_lift`:

```math
\ell(y) = \frac12\left(\frac{4}{\pi L}\sqrt{1 - (y/L)^2} + \frac1L\right) ,
```

with $`L`$ the half span. Across the chord, the load on a strip from $`x_0`$ to $`x_1`$ (the airfoil's ends, or the spars' for the box) is linear, with its resultant $`\ell`$ at the aerodynamic center $`x_{ac}`$ and its moment $`m`$ about it, nose up positive; with $`w = x_1 - x_0`$ and $`\bar x = (x_0 + x_1)/2`$, computed by `strip_pressure`:

```math
p(x) = \frac{\ell}{w} + \beta\,(x - \bar x), \qquad \beta = \frac{12\left[\ell\,(x_{ac} - \bar x) - m\right]}{w^3} .
```

Half of it goes on each skin, as consistent nodal forces $`f_i = \tfrac12\int N_i\,p\,dA`$ over each element's plan area with a three-point Gauss rule (twelve by twelve cells where an element straddles the aileron's end), computed by `load_patterns`. A flight case is then the sum of the four solutions with the hand calculation's factors, computed by `case_factors`:

```math
\mathbf{u} = \tfrac12 n W\,\mathbf{u}_{\ell} + q c^2 c_m\,\mathbf{u}_m + q c\,\Delta c_l\,\mathbf{u}_{a\ell} + q c^2\,\Delta c_m\,\mathbf{u}_{am} ,
```

and the stresses likewise. The wing's own weight is left out, as in the hand calculation.

<!-- code: orientation_groups, schrenk_lift, strip_pressure, load_patterns, case_factors -->

### 10.3 Margins, deflection and twist

The tip twist is the difference of the two webs' vertical displacements at the tip over their distance, $`\theta = (w_f - w_r)/(x_r - x_f)`$, and the tip deflection is read at the shear center between them. Each ply's stresses at every integration point, printed by CalculiX in the ply's own axes, go through the engine's strength ratio by the envelope's criterion. The clamp is singular: it stops the plies' Poisson contraction and the box's warping, and the root's stresses keep rising as the mesh is refined (Saint-Venant). The checks are therefore read outboard of a root zone one web height long, the deeper web's, computed by `root_zone`, and the root's own values are kept beside them; the cases' tip deflection, twist and lowest ratios of the skins', webs' and ribs' plies are computed by `fe_cases`.

<!-- code: root_zone, fe_cases -->

A core's shear is read from the shear force the shell carries (ADR-0117 amendment 4), not from the stress CalculiX prints in the core's layer, which is the core's share were the layers side by side. The force across the section at each of an element's four places in its plane is the sum of its layers' printed shears turned from their fibre axes, whatever share each was given, computed by `shear_forces`:

```math
\mathbf{Q} = \sum_k t_k\,\mathbf{R}_k^T \begin{bmatrix} \tau_{13} \\ \tau_{23} \end{bmatrix}_k .
```

The stress in the core is then the plies' equilibrium's of Section 8.6, $`\boldsymbol\tau(z) = \mathbf{T}(z)\,\mathbf{Q}`$, about $`Q/d`$ with $`d`$ the distance between the faces' middles, and its size $`\sqrt{\tau_{xz}^2 + \tau_{yz}^2}`$ at five heights of the core is computed by `core_shear`. A skin's core is sheared most along the line where it meets a web or a rib, an edge of elements where no stress is printed, so the force is also carried linearly from an element's four places to its corners. The core's strength ratio is its shear strength over the largest of these, one check beside the plies'. A core without a shear strength has no ratio, and the answer says it is not checked. Each place and corner is read by where it lies itself: none in the root zone counts outboard of it, and none is read within three thicknesses of the section of a point where a web crosses a rib under a skin; those points, the nodes that a skin, a web and a rib all hold, are computed by `crossings`. There the lines that hold the skin meet and the shear beside the point grows without end as the elements get smaller (0.74, 0.83, 0.85 and 0.97 MPa on 20, 10, 5 and 2.5 mm elements on one straight wing), so the answer says the core there is not judged. Away from those points the largest stress on that wing is 0.69, 0.74, 0.75 and 0.76 MPa on 40, 20, 10 and 5 mm; on a thin core of 1,000 MPa it rises by 23 %, the most seen on eight wings, so a margin on the core below 0.4 is said not to be shown to hold. Whether the thin faces wrinkle on the core, dimple into its cells, crush it or come off it is not checked, and the answer says so.

<!-- code: shear_forces, crossings, core_shear -->

### 10.4 Panel buckling

Each skin and web panel between two ribs buckles as a flat plate simply supported on its four edges, under its in-plane loads in the model. Each element's resultants in the ply axes of its layup ($`x`$ the 0 degree direction) are every layer's stress turned from its fibre axes at $`\theta_k`$ and summed over the layers' thicknesses $`t_k`$, with $`c = \cos\theta_k`$ and $`s = \sin\theta_k`$, computed by `element_loads`:

```math
\begin{aligned}
N_x &= \sum_k t_k\,(\sigma_1 c^2 + \sigma_2 s^2 - 2\tau_{12} s c), \qquad N_y = \sum_k t_k\,(\sigma_1 s^2 + \sigma_2 c^2 + 2\tau_{12} s c),\\
N_{xy} &= \sum_k t_k\,\big[(\sigma_1 - \sigma_2)\,s c + \tau_{12}\,(c^2 - s^2)\big] .
\end{aligned}
```

A panel is judged under its loads where its buckle may stand, each the area-weighted mean over the elements of a stretch of the bay, and the lowest factor governs. The bay is cut along the span into the fewest equal stretches no longer than a given size, computed by `stretches`; the sizes and the waves each allows are computed by `panel_readings`. The first size is the panel's width $`b`$, under which it may buckle in any wave. Then come $`b/\sqrt2, b/2, \dots`$ down to one row of elements, each allowing half-waves up to $`\sqrt2`$ times itself: a panel on a soft core, or one whose plies resist twist most, loses little by buckling in shorter waves and does so where the load is largest, and a half-wave is worked by the steep part at its loaded end. Its factor there is the panel's own, times the ratio by which an endless plate's rises when its half-waves are held from the bay's length to that one, and at most the core's crimping: so the ribs at the ends of a short bay still hold it, and a load alike all along the bay gives the bay's own factor. The mean over the whole bay is not that load: without ribs the bay is the span, and a lift's bending moment has a mean of a third of the root's. Against the exact series of a pressed plate whose load falls as $`(1 - x/L)^2`$, on spans of 3 to 22 widths, with ribs and without, for four laminates stiff in shear and on cores down to a fifth of the panel's own load, they read 0.82 to 1.03 of the exact load, the low end on plies along the span; the bay's mean read up to 2.9 times it, and stretches of a panel's width alone up to 1.39 on a soft core. Solid skins pressed and sheared together read down to about 0.7. The product's elements of 40 mm are coarser than a buckle on a very soft core: on a panel 180 mm wide their first row's mean reads up to 6 % high on a span of 3 widths, 3 % on 6 and 1 % on 11, and 13 % on a wing of 2 widths solved so; where the buckle that governs is under two elements long the answer says so and to go by the lower of the two margins.

A panel's buckling factor, computed by `panel_factor`, is the engine's Ritz double sine series with the laminate's $`D_{16}`$ and $`D_{26}`$ kept (engine theory, Section 8) up to five widths, or five of its own half-waves $`b\,(D_{11}/D_{22})^{1/4}`$ where those are shorter, and past that the endless plate of the same section ("A long plate"), at or below the finite one. Both take the shear stiffness of its core where it has one, which on a light foam lowers the load many times (the same section, "A soft core"; ADR-0117 amendments 4 and 5). Under each of the cases that bend the wing hardest up and down (both maneuver corners at a load factor bend it equally and differ in torsion, so both are taken), the panel that buckles first is computed by `panel_buckling`, and its margin is the factor over the ultimate factor less one.

CalculiX's own eigenvalue buckling (`*BUCKLE`) is not used for the wing. On a flat plate alone it gives the closed form within 1 %, but on the joined skins, webs and ribs of the example wing with a $`[45/-45/0]_s`$ web its first four modes, from 2.26 times limit load, were each mostly the wing's own static deflection and none a web buckle, while a large-deflection static solution of the same model (`NLGEOM`) buckled the root bay's front web at about 1.6 (ADR-0117).

The panel check is not a lower bound for a web. The mean load leaves out the web's own bending stress, spanwise compression along one edge in a lift case, and on that wing it put the root bay's web at 1.82 times limit load, 8 to 14 % above the large-deflection solution's 1.60 to 1.68; the skins' firmer hold on the web's edges, which the simple supports leave out, did not make up for it. A web's margin therefore stands on the hand calculation's check (engine theory, Section 13, "Checks of every case"), which put the same web at 1.09.

<!-- code: element_loads, stretches, panel_readings, panel_factor, panel_buckling -->

### 10.5 The wing as a beam, and flutter

Two of the static solutions give the wing's torsion stiffness and shear center. A uniform moment of 1 N·m per metre twists the tip by $`\theta_m = L^2/(2GJ)`$. The lift pattern acts at the aerodynamic center, a distance $`e`$ ahead of the shear center, so it twists the tip nose up by $`\theta_\ell = e\,M_{root}/GJ`$, with $`M_{root} = \int_0^L \ell\,y\,dy`$ its root bending moment. Hence

```math
GJ = \frac{L^2}{2\,\theta_m}, \qquad x_{sc} = x_{ac} + \frac{\theta_\ell\,GJ}{M_{root}} .
```

The mass per unit span, its center $`x_{cg}`$ and its moment of inertia about the shear center come from every element's area times its layup's areal mass, $`\rho_A = t_f\,\rho_f + t_c\,\rho_c`$ (the structure only: no fuel, systems or paint); together with $`GJ`$ and $`x_{sc}`$ they are computed by `fe_section`. The vibration modes are CalculiX's `*FREQUENCY` step on the same model; a mode is called bending, torsion or fore and aft by what its two webs do at the tip, and local when the tip hardly moves. The first bending and first torsion modes, the shear center as the elastic axis and the mass properties make the typical section of the engine's flutter estimate (engine theory, "Flutter estimate"), computed by `typical_section`:

```math
a = \frac{x_{sc} - b}{b}, \qquad x_\theta = \frac{x_{cg} - x_{sc}}{b}, \qquad r^2 = \frac{I_{sc}}{m\,b^2}, \qquad b = \frac c2 .
```

<!-- code: fe_section, typical_section -->

### 10.6 What the tests check

Each load pattern sums to its stated lift and moment, and a strip's linear load has its resultant and its moment about the aerodynamic center; the box keeps only what lies between the spars, and every orientation group holds one layup whose elements face its normal; on a coarse box the bending and torsion stiffness meet an independent thin-walled beam of the same walls within 5 % and 7 % (1.5 % and 4 % at 40 mm elements), and the hand calculation's section (ADR-0115 amendment 3) meets that beam within 1 % and the model's shear center within 2 % (0.2 % at 40 mm); every case deflects the way the hand calculation's does and as far within 10 % (2 % at 40 mm), the panel that buckles is the compressed skin within 35 % of the hand calculation's skin buckling, the first mode is bending within 5 % of the hand calculation's frequency (0.3 % at 40 mm) and a torsion mode follows; the k method of the flutter estimate meets an independent p-k solution with Theodorsen's exact function, written in the test, within 1 % (`test_wing_model.py`). A cantilever strip of cored skin, 60 mm long, written by the wing model's own deck, deflects as a beam that bends and shears within 3 % for cores of 1 and 40 MPa shear modulus under 0/90 faces and as our own shell under $`\pm 45`$ ones; its force across the section is the load over its width within 2 % and its core's stress beam theory's within 5 %; the same solve read with a foam core buckles its panels at no more than the foam's crimping load (`test_wing_core.py`, `test_wing_model.py`). With spar caps, the capped box's bending and torsion stiffness meet the hand calculation's section within 2 % and 5 % and its shear center within 0.5 mm (0.3 %, 4.3 % and 0.34 mm at 40 mm, where the plain box gives 2.0 %, 4.2 % and 0.22 mm), and with zones every case deflects as the hand calculation's within 2 % (`test_wing_model.py`); each face of the shape carries its name, stack, offset and area, and the STEP file reads them back (`test_wing_shape.py`).

### 10.7 Spar caps and zones: faces of one layup on one surface

With spar caps or zones along the span (ADR-0125), a skin or a web is several faces, each of one layup: the shape cuts each skin at the caps' four edges and every face where its own stack changes along the span. All the skin and cap faces lie on one surface, the reference, at a depth $`r`$ inside the airfoil: half the thickness of the caps at the root, or of the skin at the root without caps. A face of thickness $`t`$ has its mid-surface at $`t/2`$ inside the airfoil, as the hand calculation places it, so its shells are offset by CalculiX's `OFFSET`, the nodes' surface lying $`o\,t`$ from the mid-surface along the outward normal, as in Abaqus:

```math
o = \frac{t/2 - r}{t}
```

A skin thicker than the caps has $`o > 0`$, its mid-surface deeper than the nodes; a stretch of cap thinner than the root's has $`o < 0`$. The webs run between the reference surfaces, the caps' mid-surfaces at the root, as the hand calculation's do; webs and ribs have no offset. Within one face the offset changes nothing (CalculiX ties each shell node to the mean of the expanded nodes); where two faces of different offset or thickness meet, CalculiX joins them with a knot, a rigid link that keeps the step between their mid-surfaces, the step the hand calculation joins with a wall that carries shear but no spanwise load. Each face's stack and offset make a shell section of its own, computed by `shell_sections`; a cap's plies count with the skin's in the checks.

The box (`skins = "box"`) keeps each cap whole, its outer half too, as the hand calculation counts it, and no skin outside the webs; the box's airload spreads from the front cap's fore edge to the rear cap's aft edge. A skin panel buckles between the caps' inner edges, and a rib bay that a zone's edge crosses is a panel per stretch, each of its own layup with the bay's length.

<!-- code: shell_sections -->

## 11. The repair's slice in CalculiX (`repair_model.py`)

A stepped patch repair's slice (the engine's theory, Section 17) is solved in CalculiX in its elastic state under the load (ADR-0132). The slice is one half of the cut along the load through the repair's middle, $`r`$ from the middle outward and $`z`$ up from the laminate's bottom face, every ply and every piece of adhesive a rectangle of its own. This package writes the deck and reads the result; every stiffness in the deck and every ply stress in the answer is the engine's (the engine's theory, Section 18; ADR-0001, ADR-0067). The solve adds to the hand calculation of the stepped lap (the engine's theory, Section 16) what that leaves out: the bondline's peel stress, the bending of the patch where it takes load, the adherends' shear through their thickness, and the stresses of each ply where a step ends.

### 11.1 The model

**Mesh.** The grid of `repair_shape.py`'s `slice_mesh`, graded along $`r`$: the elements beside every end of every rectangle (a step's end, a cut, the patch's edge, the hole's edge) are an eighth of the bondline's thickness long, each next one 1.3 times longer, up to an eighth of the step length. Through the thickness there are two elements in the bondline and one in each ply. Each four-node cell becomes an eight-node plane element with reduced integration (CalculiX's CPE8R) by a node at the middle of every edge.

**Materials.** Each ply is an orthotropic solid turned to its angle, and the adhesive an isotropic one, as is a pocket's resin (ADR-0199); a rectangle's stiffness in the slice's axes is computed by `region_stiffness`. The deck holds the nine terms CalculiX's `*ELASTIC, TYPE=ORTHO` takes. A turned ply has four more, which tie its shear in the laminate's plane and across the width to the rest; the slice has neither of those two shear strains, so they make no stress in the slice's plane, and the engine puts them back when it works out the ply's own stresses (Section 11.2).

**Across the width.** A plane-strain element has no strain across the width, which would hold the laminate from its Poisson contraction and put a stress across the width into every ply that the panel does not have. The slice is instead given the strain across the width the laminate has far from the repair, $`\varepsilon_y^{\infty}`$ of the engine's far field: every material gets a thermal expansion of $`-1`$ across the width and none in the plane, and the whole slice a temperature $`T = \varepsilon_y^{\infty}`$. The strain that makes stress across the width is the total less the thermal one,

```math
\varepsilon_y - \alpha_y T = 0 - (-1)\,\varepsilon_y^{\infty} = \varepsilon_y^{\infty} ,
```

everywhere in the slice. Far from the repair every ply's stress is then the laminate theory's, and the plies' stresses across the width cancel.

**Across the width of a strip.** A round repair sits in a wide panel, and the laminate round it holds it to the far field's strain across the width. A strip runs across the panel's whole width (a flush strip of the engine's description, or a strip patch), so nothing beside it holds it: each station of the slice, a column of elements at one $`r`$, contracts as its own stack does. With $`\bar{Q}^{(e)}`$ each element's stiffness in the plane of the plies, free through its thickness (the engine's theory, Section 18), $`h_e`$ its height and $`N`$ the load per unit width the station carries,

```math
a_{ij} = \sum_e \bar{Q}_{ij}^{(e)} h_e , \qquad \varepsilon_x = \frac{N}{a_{11} - a_{12}^2 / a_{22}} , \qquad \varepsilon_y = -\frac{a_{12}}{a_{22}}\,\varepsilon_x ,
```

the far field's own rule for a laminate's plies, so a station of laminate alone has $`\varepsilon_y^{\infty}`$ (taken as exactly that when the two agree within $`10^{-9}`$). The adhesive is in its station's stack. Every ply of a station is held to its one strain across the width, as a laminate's plies are: a ply free on its own would let a 45° ply contract past a 0° one beside it and make the laminate softer than laminate theory. Each material is split by the strains across the width of its elements; the slice takes the temperature $`T = 1`$ and each split the expansion $`-\varepsilon_y`$ of its own. Each element's strain across the width, the condition a report names, the split and the temperature with its expansions are computed by `width_strains`, `across`, `width_groups` and `width_load`. A strip's stations then carry no force across the width in sum; a round repair's slice is as before.

<!-- code: width_strains, across, width_groups, width_load -->

**Supports and load.** The middle is a plane of symmetry: no movement along $`r`$ there. The laminate's bottom face is held flat: no movement along $`z`$. The load is put on the panel's end as each ply's far-field stress $`\sigma_x^{(k)}`$, so the end is the laminate theory's and their sum is the load $`N`$ per unit width.

**The cut faces.** In a flush repair the adhesive also lies up each cut face, a butt joint one bondline wide between the end of a laminate ply and the patch ply that fills its place; whether a rectangle is one is computed by `is_cut_face`. By default those elements are left out (`cut_faces = "open"`): the butt joint carries nothing, as the hand calculation takes it and as a joint in tension across a thin layer of adhesive is the first thing to crack. With `cut_faces = "bonded"` they are solved as bonded and the mean stress across each is reported. A pocket filled with resin (ADR-0199) has no adhesive up its cut face: its resin is cast against the cut, and the resin's last bondline's width against the face is a rectangle of its own, read as the adhesive's are: left out unless the cut faces are bonded. The resin rests on the plies under it in both readings. Its share along the load is of the order of its modulus over the laminate's, and the answer reports it. The model is computed by `build_slice_model`.

<!-- code: region_stiffness, is_cut_face, build_slice_model -->

### 11.2 What is read back

CalculiX prints the stress and the strain at every integration point; each element's mean is taken, in the slice's axes, with CalculiX's tensor shear strain doubled to the engineering one, computed by `read_results`. Every quantity below is a sum or a mean of those over the elements of one column of the grid, a station $`r`$, with $`\Delta z`$ an element's height.

A bond is a flat stretch of adhesive with the patch or the cover plies on it and the laminate, or a pocket's resin, under it. The corner of adhesive under a cut face or over one joins nothing and is not read. The force per unit width along the load in a set of parts (the patch with the cover plies, the laminate, the adhesive, and a pocket's resin), and at each station of a bond of thickness $`\eta`$ the adhesive's shear stress and its peel stress, are

```math
P(r) = \sum \sigma_x\,\Delta z, \qquad \bar\tau(r) = -\frac{1}{\eta}\sum \tau_{xz}\,\Delta z, \qquad \bar\sigma_{\text{peel}}(r) = \frac{1}{\eta}\sum \sigma_z\,\Delta z
```

The shear stress is positive when it passes tension into the patch: between the patch's edge at $`R`$ and a station, $`\int_r^R \bar\tau\,dr`$ is the force the patch carries there. The peel stress is positive when it pulls the patch off. Both are means through the bondline's thickness, and no single point's value is reported: the stress at the corner where a step ends has no upper bound in an elastic solution.

Where a bond ends at a square corner the mean through the thickness is itself steep within one bondline's thickness of the corner. On a laminate cut through, with its cut faces open, the peel stress read at 0.1, 0.5 and 1 bondline's thickness from the corner was 39, 18 and 5 MPa, the same on meshes from 8 to 64 elements to the bondline's thickness, so the value at the last station follows the mesh. The largest shear and the largest peel stress are therefore each the largest mean over a length $`\eta`$ of one bond, a square of adhesive:

```math
\tau_{\max} = \max_s \left| \frac{1}{\eta} \int_s^{s+\eta} \bar\tau\,dr \right|, \qquad \sigma_{\text{peel},\max} = \max_s \frac{1}{\eta} \int_s^{s+\eta} \bar\sigma_{\text{peel}}\,dr
```

The stresses are constant over each column of elements, so the mean over a moving length changes at a constant rate between the positions where one of its ends meets a column's end, and the largest is at one of those positions, computed by `BondLine.largest_mean`. These two settle: from 8 to 64 elements to the bondline's thickness, over seven solved repairs, the largest shear stress moved by 0.6 % at most and the largest peel stress by 1.7 % at most, that one beside the open cut face above (ADR-0132). The length $`\eta`$ is a choice: at a patch's free edge, where the mean through the thickness does settle at the last station, the square's mean is about a quarter below that value.

Each ply's strains are averaged through its thickness at every station, the far-field width strain is put with them, and the engine turns them into the ply's stresses in its own axes (the engine's theory, Section 18). $`\sigma_1`$, $`\sigma_2`$ and $`\tau_{12}`$ go to the engine's strength ratio by maximum stress or Tsai-Hill (the engine's theory, Section 5), and a ply's weakest station is kept.

Three loads follow, each the applied load scaled, since the solution is linear. With $`\tau_p`$ the adhesive's shear strength, $`\sigma_p`$ the bond's peel strength when the description states one, and $`R_k`$ ply $`k`$'s lowest strength ratio:

```math
N_{\text{shear}} = N\,\frac{\tau_p}{\tau_{\max}}, \qquad N_{\text{peel}} = N\,\frac{\sigma_p}{\sigma_{\text{peel},\max}}, \qquad N_{\text{ply}} = N\,\min_k R_k
```

The lowest of the three is what happens first as the load grows. $`N_{\text{shear}}`$ is the load at the adhesive's elastic limit and not the repair's strength: a ductile adhesive yields there and carries more. The patch's force at each boundary of the stepped lap is read beside the hand calculation's. The answer is computed by `slice_answer`, and the same answer as plain numbers in a unit system is computed by `slice_report`.

<!-- code: read_results, BondLine.largest_mean, slice_answer, slice_report -->

### 11.3 Checks made on every solve

A solve is refused unless all three hold. CalculiX's stress in every element equals the engine's stiffness times CalculiX's strain, so the materials solved are the ones the answer is worked out with: within $`10^{-6}`$ of the largest product of a stiffness and a strain in its kind of part (the laminate, the patch, the cover plies, the adhesive). The products are the terms a stress is the sum of. For a ply they are the size of its largest stress; in a nearly incompressible adhesive, where they cancel, they are the size that the digits CalculiX prints of a strain can be held to. At every station the forces in the patch, the laminate and the adhesive (and a pocket's resin) add up to the load within $`10^{-4}`$ of it. Midway between the repair and the panel's end, every ply's strain along the load is the far field's within 1 %; a panel too short for that is refused with those words. A slice of more than 40,000 elements is refused before it is solved, with what makes it large: its elements are an eighth of a step long over half the panel's length. The solve itself, CalculiX run on the deck and its result read, is computed by `run_slice_model`.

<!-- code: run_slice_model -->

### 11.4 Against the hand calculation

The stepped lap assumes that each adherend strains alike through its thickness and that nothing moves through the thickness. The model is brought to those assumptions by three changes: every node is held from moving along $`z`$ (`hold = "everywhere"`), every Poisson's ratio is zero, and the plies' shear moduli through the thickness are ten thousand times their in-plane one. It then returns the lap's closed form for a strip patch bonded on top (case `constructed-external-strip-held-to-the-stepped-laps-assumptions` of `fea/checks/repair_cases/`, its numbers worked without the engine by `external_patch_repair` in `engine/validation/closed_forms.py`): the patch's force at every boundary within 0.5 % of the load and the adhesive's shear stress along the whole bondline within 0.5 % of its peak (0.16 % and 0.23 % on 2,744 elements), with no peel stress; its largest shear stress, a mean over a square, is the closed form's curve averaged over the same length within 0.5 %.

With the bottom face alone held, the answer differs from the lap's where the lap's assumptions do not hold. On that strip patch with its real constants the patch's forces at the boundaries stay within a tenth of the load of the lap's, but the largest shear stress, at the hole's edge, is about 0.6 of the lap's: the patch bends where it takes the whole load and its plies shear through their thickness, which spreads the transfer. The bondline is pressed together at the hole's edge and pulled apart at the patch's tip. On the flush example repair with its cut faces open, the patch's forces are within a hundredth of the load of the lap's and the largest shear stress, on the same ledge, is 0.91 of it. With its deepest step filled with resin (ADR-0199) the patch's forces stay within a hundredth of the load of the lap's, whose last stretch shears the resin in series with the adhesive and leaves out the resin's own stretch. The lap's own largest is the value at one point of its curve; averaged over the same square it would be a few percent lower.

### 11.5 What the slice is not

The slice is the strip through the repair's middle, of unit width. It does not hold the laminate beside a hole narrower than the panel, which carries load past the hole, nor the load that flows around a round repair; both need the panel in three dimensions. It is elastic: past the adhesive's elastic limit and past the first ply's strength it says nothing. The laminate's bottom face is held flat, as a panel on its structure nearly is; a strip gripped at its ends and free to bend is the slice of Section 11.7. A round repair on a panel free to bend is not solved: its panel bends in three dimensions. The strain across the width is the far field's everywhere, and the laminate is kept from shearing in its plane, so a laminate that is not balanced is stiffer here than free.

### 11.6 The same slice in Abaqus and in Ansys

The model of Section 11.1 is also written for two other solvers, node for node and element for element (ADR-0132 amendment 1). The two files check the solver and the way the model is stated to it; they share the model's assumptions, so they say nothing about those. This package runs neither program: it writes the files and reads what the programs wrote.

**Abaqus.** The input file holds the same eight-node elements (CPE8R), each material as `*Elastic, type=ORTHOTROPIC` with the nine terms of the CalculiX deck in an orientation that is the global axes, the expansion of $`-1`$ across the width with the temperature $`\varepsilon_y^{\infty}`$ (a strip's materials split by their own strains across the width, Section 11.1), the supports, and the load as `*Dload` P2 on the elements of the panel's end. It asks for the stresses and the strains at every integration point and for the reaction on the middle. The file is computed by `abaqus_file`.

**Ansys.** The Mechanical APDL input file holds the same elements as PLANE183 in plane strain, $`x`$ along the load, $`y`$ through the thickness and $`z`$ across the width. Mechanical APDL takes an orthotropic material by its engineering constants, so each material is stated by the nine constants of the same nine terms. With $`\mathbf{S}`$ the inverse of the three by three block of the stiffness that ties the three direct strains, in the order $`x, y, z`$,

```math
E_x = \frac{1}{S_{11}}, \quad E_y = \frac{1}{S_{22}}, \quad E_z = \frac{1}{S_{33}}, \qquad
\nu_{xy} = -\frac{S_{21}}{S_{11}}, \quad \nu_{yz} = -\frac{S_{32}}{S_{22}}, \quad \nu_{xz} = -\frac{S_{31}}{S_{11}} ,
```

and the three shear moduli are the three shear terms themselves. They are computed by `engineering_constants`. The width strain is an expansion along $`z`$ and a uniform temperature, as in Section 11.1, and the load a pressure on face 2 of the elements of the panel's end. The file itself writes a table of every element's stresses and elastic strains, each the mean of the element's four integration points. The file is computed by `ansys_file`.

**Reading back.** What Abaqus printed and the table the Ansys file wrote are turned into the same element means CalculiX gives, computed by `read_abaqus` and `read_ansys`; each goes through the refusal of Section 11.3 (the program's stress is the engine's stiffness times the program's own strain) and then through the reading of Section 11.2, unchanged. Abaqus prints four or five figures and Mechanical APDL keeps an element table to seven, so the refusals are set to those figures: $`10^{-3}`$ of the largest stress for Abaqus, $`10^{-5}`$ for Ansys, and Ansys's elastic strain across the width must be the slice's own (the far field's, or a strip station's) within $`10^{-6}`$ of it. Every reported number of the two answers, side by side with CalculiX's, and the largest gap in any element's stress and at any station of a bond, are computed by `compare_answers`.

<!-- code: abaqus_file, engineering_constants, ansys_file, read_abaqus, read_ansys, compare_answers -->

### 11.7 A strip gripped at its ends (`repair_grips.py`)

A coupon in a test machine is a strip gripped at its two ends and pulled (ADR-0195). A patch on one side, or a flush repair's cover plies, moves the strip's neutral axis off the line the grips pull along, so the load bends it, and the pull straightens it again. A repair that states `[panel] held = "ends"` (a strip only) is solved so, the panel's length being its free length between the grips.

**Supports and load.** The middle is a plane of symmetry, as before. The bottom face is free. The panel's end is the grip's edge: its nodes (computed by `grip_nodes`) are held from moving through the thickness and move along the load as one, so the grip holds the end straight and square; the load $`N`$ per unit width is one force on that movement, and each ply at the end takes its share by its stiffness.

**The pull's stiffening.** A solid that carries a stress $`\mathbf{S}^0`$ and turns carries its stress round with it. To first order in the turn this adds to the solids' matrix the initial-stress (geometric) matrix, for each movement alike,

```math
\mathbf{K}_\sigma = \sum_e \sum_{p} w_p \, \mathbf{G}_p^{\mathsf T} \begin{bmatrix} S^0_{xx} & S^0_{xz} \\ S^0_{xz} & S^0_{zz} \end{bmatrix} \mathbf{G}_p ,
```

with $`\mathbf{G}_p`$ the shape functions' derivatives along $`x`$ and $`z`$ at integration point $`p`$ and $`w_p`$ its area weight, computed by `stress_stiffness`; the displacement's gradient and the stress at every integration point are computed by `point_gradients` and `point_stresses`. $`\mathbf{S}^0`$ is the stress of the slice held flat (Section 11.1) under a load $`N_0`$, the stress the pull leaves before the strip bends, computed by `flat_stress`. It grows with the load, so the gripped strip under $`N`$ solves

```math
\left(\mathbf{K} + \frac{N}{N_0}\,\mathbf{K}_\sigma\right)\mathbf{u} = \frac{N}{N_0}\,\mathbf{f}_0 ,
```

with $`\mathbf{f}_0`$ the load on the grip less the width strain's forces, on the movements left free and the grip's as one; the matrices are computed by `gripped_slice`. The answer does not grow in proportion to the load.

**What is read.** The answer is read as in Section 11.2, from each element's strains and the engine's stiffness. The force a cut across the slice carries along the load is the stress along the load plus the stress turned with the element, the stiffening's own share,

```math
P_{x}(r) = \sum \left( \sigma_x + \frac{N}{N_0}\left( S^0_{xx}\,\frac{\partial u_x}{\partial x} + S^0_{xz}\,\frac{\partial u_x}{\partial z} \right) \right) \Delta z ,
```

computed by `along_load`; the forces then add up to the load at every station. Midway between the repair and the grip a bent strip's strain is not the far field's: there the strain along the load must lie on one straight line through the thickness, a stretch and a curvature fitted to the plies' strains weighed by their heights, within 1 % of the far-field strain, so that the section is plane as laminate theory's is, computed by `laminate_strain`. The deflection reported is the middle's movement through the thickness on the bottom face.

**The limit loads.** Each of the three loads of Section 11.2 is where its stress reaches its strength, $`v(N) = 1`$ with $`v`$ the strength over the stress (for a ply, its lowest strength ratio). Each is found by solving again: from the load at which the stress would reach the strength if it grew with the load, each next load moves $`\ln N`$ by $`-\ln v`$ over the slope of $`\ln v`$ against $`\ln N`$ between the last two solves (1 at first), until $`|\ln v| < 10^{-5}`$, computed by `gripped_limits`. The whole answer is computed by `gripped_answer`.

**The twin.** CalculiX solves the same mesh following the strip's turns (`*STEP, NLGEOM`, the grip's nodes tied by `*EQUATION`, one `*CLOAD`). It prints the stress in the turned element, Cauchy's $`\boldsymbol{\sigma}`$, and the Lagrange strain $`\mathbf{E}`$. With $`\mathbf{F} = \mathbf{I} + \nabla\mathbf{u}`$ from the printed movements at each integration point and $`J = \det\mathbf{F}`$, the stress in the element's axes before it turned is

```math
\mathbf{S} = J\,\mathbf{F}^{-1}\boldsymbol{\sigma}\,\mathbf{F}^{-\mathsf T} ,
```

which a solid answers by $`\mathbf{S} = \mathbf{C}\,\mathbf{E}`$, held within $`10^{-3}`$ of the largest product of a stiffness and a strain; the force along the load on a cut is the first row of $`\mathbf{F}\mathbf{S}`$. Across the width nothing turns. How far the twin's largest shear, largest peel and deflection are from ours is computed by `twin_differences`. On the example repair made a strip 26 mm wide and gripped, at 100 N/mm, the two are 0.11 %, 0.17 % and 0.12 % apart.

**The bond and the plies.** The bond followed to failure (Section 12) and the plies carried to failure (Section 13) hold the strip the same way: the grip's movements tied, the stiffening per unit of load factor from the held-flat stress of the unit load, added at each state's load factor. Their stiffening is the turning part of $`\mathbf{K}_\sigma`$ alone (ADR-0195 amendment 1), for the movements through the thickness $`u_z`$ and the stress along the load,

```math
\mathbf{K}_t = \sum_e \sum_p w_p \, \mathbf{g}_p^{\mathsf T}\, S^0_{xx}\, \mathbf{g}_p , \qquad \mathbf{g}_p = \partial \mathbf{N}/\partial x ,
```

computed by `turning_stiffness`: the pull's resistance to bending, von Kármán's $`\tfrac12 (\partial u_z/\partial x)^2`$ to first order. The rest of $`\mathbf{K}_\sigma`$ resists stretching with $`\mathbf{S}^0`$, the stress of the strip before any damage. While every ply is whole that is a part of the order of the strain. Where the plies break it goes on carrying load through the break: with it a plain strip whose plies had broken through still held every load tried. The turning part puts no force along the load, so what a cut carries along it is the plies' stress alone, and with no plies left there it carries nothing; the plain $`[0/90]_s`$ strip of the tests then comes apart gripped at the load it does held flat, within a tenth of a percent (`tests/test_repair_plies.py`). The energy that leads the path is worked out as for a stiffness that does not change with the load: with the stiffening it is the size of a step, no longer exactly the energy the bond spends; every state reached is in equilibrium.

**A bond's slip as its bondline turns.** The bond's pairs (Section 12.2) stand a bondline's thickness $`t`$ apart, the laminate's node under the patch's. The adhesive's shear strain is $`\gamma = \partial u_x/\partial z + \partial u_z/\partial x`$, so a bondline that turns by $`\theta`$ without straining moves its two faces apart along it by $`-\theta t`$ and strains nothing. A pair's slip is therefore taken as

```math
s = u_x^{\text{over}} - u_x^{\text{under}} + t\,\frac{\partial \bar u_z}{\partial x} ,
```

with $`\bar u_z`$ the mean of the two faces' movements across the bondline, its slope from the quadratic edge each face's three nodes make, weighed over the edges a pair stands for as its weight is (computed by `bondline_turn`). The pair's forces are the slip's row times its traction, and its stiffness the law's slopes between the rows of the opening and of this slip. A gripped strip turns as it bends: without the slope its bond slid as it turned, and the bond's model bent the example strip at 100 N/mm 0.0513 mm against the slice's 0.0975 mm; with it, 0.0968 mm. What is left is not traced; pairs carry no stress along the bondline, which the slice's solid adhesive does. A slice held flat turns little, but the ends of its ledges do: there the slope moves the bond's first softening (on the example, from 182.8 to 209.0 N/mm), and the load at which it lets go hardly (1,330.5 to 1,320.8 N/mm).

**What it leaves out.** The width strain is each station's own and the same through the thickness: a narrow strip's curl across its width as it bends is not modelled. The stiffening is linear in the turn: past small turns the twin measures what it leaves out. A strip pressed between its grips may buckle and is not solved.

<!-- code: grip_nodes, stress_stiffness, turning_stiffness, point_gradients, point_stresses, flat_stress, gripped_slice, along_load, laminate_strain, gripped_limits, gripped_answer, twin_differences, bondline_turn -->

**A gripped strip read as its test reads it.** A coupon's test reads the strain over a gauge on one of its faces, an extensometer's or a strain gauge's, and gives the load over the laminate's cross-section against it (ADR-0196). A gripped strip may state a gauge of length $`L_g`$, centred on the repair, on its back face (the laminate's bottom) or its front (the highest solid there that is not adhesive). The middle is a plane of symmetry, so the gauge's two ends move apart by twice the movement along the load at $`r = L_g/2`$ on that face, read on the element's edge there by its three nodes' quadratic shapes $`N(\xi) = (\xi(\xi-1)/2,\ 1-\xi^2,\ \xi(\xi+1)/2)`$:

```math
\varepsilon_g = \frac{2}{L_g} \sum_{i=1}^{3} N_i(\xi)\, u_{x,i} ,
```

one row times the movements (computed by `gauge_row`). The modulus a test reads is a chord between two of the gauge's strains, $`\varepsilon_1 = 0.1\,\%`$ and $`\varepsilon_2 = 0.3\,\%`$ (the range ASTM D3039 gives a tensile chord modulus, UNVERIFIED against the standard's own text), the load per unit width $`N`$ over the laminate's thickness $`h`$:

```math
E_{\text{chord}} = \frac{(N_2 - N_1)/h}{\varepsilon_2 - \varepsilon_1} ,
```

each $`N_k`$ the load at which the gauge reads $`\varepsilon_k`$, found by solving again as a limit load is, since the pull straightens the strip and the strain does not grow in proportion to the load (computed by `gauge_reading`). On the example made a strip 26 mm wide, its 50 mm gauge reads 0.1117 % on the back face and 0.1042 % on the front under 100 N/mm, chord moduli 63,150 and 63,700 MPa; CalculiX's large-rotation solve reads the same strain from its own movements within 0.07 % on either face. The bond's and the plies' runs read the same row on their own movements at every state they hold (`RepairBondModel.gauge_strain`), within 0.6 % of the slice's while the bond is whole (its adhesive pairs against the slice's solids), so their load against the gauge's strain is the curve a test draws.

<!-- code: gauge_row, gauge_reading -->

## 12. A repair's bond followed to failure (`repair_bond.py`)

The slice of Section 11 is elastic, and stops where the adhesive first reaches a strength. Here the same slice is solved with a bond that softens and parts, along its whole load path, by a plane solver of this package (`bond_solver.py`; ADR-0140). The answer is the load at which the bond first softens and the load at which it lets go in this model. Every ply stays elastic, so neither is the repair's strength.

### 12.1 The bond's law

A point of the bond has an opening $`\delta_n`$, positive when its two faces part, and a slip $`\delta_s`$ along the bond. Six numbers make its law: a stiffness, a strength and a fracture energy in peel ($`K_n`$, $`\sigma_c`$, $`G_{Ic}`$) and in shear ($`K_s`$, $`\tau_c`$, $`G_{IIc}`$). One number, the damage $`d`$ from 0 to 1, lowers both stiffnesses:

```math
t_n = (1 - d)\,K_n\,\delta_n \quad (\delta_n > 0), \qquad t_n = K_n\,\delta_n \quad (\delta_n \le 0), \qquad t_s = (1 - d)\,K_s\,\delta_s
```

A point pressed together carries the pressure with its whole stiffness. With $`\langle\delta_n\rangle`$ the opening when positive and zero otherwise, the size of the movement is $`\delta = \sqrt{\langle\delta_n\rangle^2 + \delta_s^2}`$ and its direction $`c_n = \langle\delta_n\rangle/\delta`$, $`c_s = |\delta_s|/\delta`$. Along that direction the point starts to soften at $`\delta_0`$ and has parted at $`\delta_f`$:

```math
\delta_0 = \left[\left(\frac{K_n c_n}{\sigma_c}\right)^2 + \left(\frac{K_s c_s}{\tau_c}\right)^2\right]^{-1/2}, \qquad
\delta_f = \frac{2}{\delta_0}\left[\frac{K_n c_n^2}{G_{Ic}} + \frac{K_s c_s^2}{G_{IIc}}\right]^{-1}
```

The first is the stresses, each over its strength and squared, adding to one. The second makes the energy spent along that direction, peel's share over $`G_{Ic}`$ plus shear's over $`G_{IIc}`$, add to one when the point parts. Between the two the stress falls in a straight line:

```math
d = \max\left(d_{\text{before}},\ \frac{\delta_f\,(\delta - \delta_0)}{\delta\,(\delta_f - \delta_0)}\right) \quad (\delta > \delta_0)
```

Damage only grows; unloaded, a point returns along a straight line to nothing. In pure peel the law is a triangle of height $`\sigma_c`$ that ends at $`2 G_{Ic}/\sigma_c`$, and in pure shear one of height $`\tau_c`$ that ends at $`2 G_{IIc}/\tau_c`$. A law whose fracture energy is below the elastic energy it holds at its strength, $`\sigma_c^2/2K_n`$ or $`\tau_c^2/2K_s`$, is refused. The stresses and the damage are computed by `BondLaw.traction`.

<!-- code: BondLaw.traction -->

### 12.2 The model

The grid, the eight-node elements with four integration points, the holds, the strain across the width and the load on the panel's end are those of Section 11.1. Two things differ. Along every flat bond the adhesive's elements are left out, and each node on the laminate's side (or on a pocket's resin, ADR-0199) is paired with the node over it on the patch's side, one bondline higher. Where the bondline is thicker than a ply the grid gives it more than one element through its thickness; the bond is the whole stack, from the laminate's top to the patch's bottom. A pair is one integration point of the bond, weighted by Simpson's rule along each element's edge (a sixth, four sixths and a sixth of the edge for its two corners and its middle). Its law has the adhesive's stiffness over the bondline's thickness $`\eta`$, computed by `bond_law`:

```math
K_s = \frac{G}{\eta}, \qquad K_n = \frac{\lambda + 2G}{\eta}, \qquad \lambda = \frac{2G\nu}{1 - 2\nu}
```

with the adhesive's two strengths and two fracture energies as the repair states them. The peel stiffness is that of a layer kept from straining in its own plane, as a thin adhesive between stiff plies is. The bondline's thickness stays in the mesh as the gap between the two nodes of a pair. The cut faces carry nothing, as in Section 11's default. The elements beside each edge are a quarter of the bondline's thickness long.

The load is not given. Every nodal force and the strain across the width are those of one newton per metre of width, times a load factor $`\lambda_N`$ the path finds, so the factor is the load per unit width. The model is computed by `build_bond_model`; the solids' stiffness matrix is computed by `solid_stiffness`.

<!-- code: bond_law, build_bond_model, solid_stiffness -->

### 12.3 The path

With $`\mathbf{K}`$ the solids' stiffness, $`\mathbf{f}_b(\mathbf{u}, d)`$ the bond's forces and $`\mathbf{F}`$ the unit load, each state satisfies

```math
\mathbf{K}\,\mathbf{u} + \mathbf{f}_b(\mathbf{u}, d) = \lambda_N\,\mathbf{F}
```

Up to the first pair at onset the answer is one linear solve, scaled. From there a step of load alone cannot be relied on: where the bond sheds load faster than the rest takes it up, the load must fall, and where the solids hold more energy than the bond can spend, the load and the end's movement both fall back. So the load factor is made an unknown of the step, and the step is given the energy $`\Delta W`$ the bond is to spend in it. For a law that unloads to the origin, the energy spent between a state $`(\mathbf{u}_0, \lambda_0)`$ and the next is

```math
\Delta W = \tfrac{1}{2}\left[\lambda_0\,\mathbf{F}\cdot(\mathbf{u} - \mathbf{u}_0) - (\lambda_N - \lambda_0)\,\mathbf{F}\cdot\mathbf{u}_0\right]
```

which is solved with the equilibrium equations by Newton's method, the damage of the step's start in the tangent. A step that must spend energy cannot stall at a peak or on a snap-back, and nothing is added to the equations to get through. The first steps after onset are steps of load, while the bond spends little; where nothing is softening, because what was has parted and nothing else has begun, the load leads again until something does. The step's energy grows when Newton converges quickly and is cut back when it does not. The path is computed by `follow`.

For a repair the path is followed until the load has fallen 10 % below the largest it reached, or the whole bond has parted, or 1,500 steps are taken. The load at which the bond lets go is the first peak after which the load falls by 5 % of it before rising above it again, computed by `Path.first_peak`; a path that ends before such a fall reports none and says why. The repair's path is computed by `follow_bond`.

<!-- code: follow, Path.first_peak, follow_bond -->

### 12.4 What is read back

At the load of first softening and at the load at which the bond lets go: the pair where it began, with its place and the part of the bond it is on, and its peel and shear stress there; the length of bond softening ($`0 < d < 1`$) and parted ($`d = 1`$), as sums of the pairs' weights; the largest shear and peel stress on each stretch of the bond; and the movement of the panel's end, $`\mathbf{F}\cdot\mathbf{u}`$ over the load. The curve of the path gives, state by state, the load, the end's movement and the length of bond past its strength. The answer is computed by `bond_answer`; the report in the file's units is computed by `bond_report`.

Two checks are made on every run, as on the elastic solve: midway between the repair and the panel's end every ply's strain along the load is the far field's within 1 %, and at every station the forces in the plies add up to the load within $`10^{-4}`$ of it. The first reads the elastic state alone, so it is made before the path is followed, and a panel too short round its repair is refused in the time of one solve. A run may be given a time: the path then ends at the first state reached after it and is read like any path that ended before the load fell, with its onset and the largest load reached, and with no load at which the bond lets go.

<!-- code: bond_answer, bond_report -->

### 12.5 What the run leaves out

The run follows a pull. A repair whose stated load is a push is refused, since under a push its plies can crush and its panel can buckle, and the slice, held flat, shows neither (ADR-0141 amendment 11).

Every ply is elastic. A ply that reaches a strength before the bond lets go, or a laminate that splits between its plies at a ledge, is not seen, and from that load on the answer would change; the solved slice of Section 11 gives the first ply's load to set beside it. The law is two straight lines: an adhesive that yields at a steady stress before it softens has a plateau the law leaves out, which matters most where the bond is short against its softening zone. The energies add in a straight line; a rule fitted to mixed-mode tests is not used. The cut faces carry nothing. The slice is the strip of Section 11.5, held flat, with no load flowing round the repair. Fatigue, heat, moisture, cure stress and a flaw in the bond are left out. The numbers move with the adhesive's two strengths and two fracture energies as stated, which a datasheet seldom gives.

## 13. A repair's plies damaged beside its bond (`repair_plies.py`)

Section 12 follows the bond with every ply elastic, so a repair whose plies fail first is not caught. Here every ply may damage too (`ply_damage.py`; ADR-0141), and the answer is the load the slice carries with both able to fail. For the example repair that load is below the load at which its bond alone lets go, which is why the slice exists.

### 13.1 A ply's two cracks

In a ply's own axes, 1 along the fibres, 2 across them in the ply, 3 through its thickness, two cracks are followed. A **fibre break**, whose plane's normal is 1, begins where

```math
E_1\,\varepsilon_1 = F_{1t} \quad \text{(pulled apart)}, \qquad -E_1\,\varepsilon_1 = F_{1c} \quad \text{(crushed)}
```

and a **matrix crack**, whose normal is 2, where

```math
\left(\frac{E_2\,\langle\varepsilon_2\rangle}{F_{2t}}\right)^2 + \left(\frac{G_{12}\,\gamma_{12}}{F_6}\right)^2 = 1
```

with $`\langle\varepsilon_2\rangle`$ the strain across the fibres when it is positive and zero otherwise, so a crack pressed shut does not begin. Each crack has a damage $`d`$ from 0 to 1, which lowers the terms of the ply's compliance $`\mathbf{S}`$ that its own plane carries: $`S_{11}`$ and the shears 12 and 13 for a fibre break, $`S_{22}`$ and the shears 12 and 23 for a matrix crack. Each is divided by what is left of it:

```math
S_{11} \rightarrow \frac{S_{11}}{1 - d_f}, \qquad S_{22} \rightarrow \frac{S_{22}}{1 - d_m}, \qquad
G_{13} \rightarrow (1 - d_f)\,G_{13}, \qquad G_{23} \rightarrow (1 - d_m)\,G_{23}, \qquad G_{12} \rightarrow (1 - d_f)(1 - d_m)\,G_{12}
```

So a ply pulled along one axis alone carries $`(1 - d)`$ of its elastic stress there, and the stiffness stays one an elastic solid may have. Which way a crack is loaded is read from the stress on it, which has one sign whichever stiffness it is given: a crack pressed shut carries the pressure with the whole stiffness, and only $`S_{22}`$ changes with the sign. Damage only grows. The stiffness and the stresses are computed by `PlyDamage.stiffness` and `PlyDamage.stress`.

<!-- code: PlyDamage.stiffness, PlyDamage.stress -->

**A woven ply** (ADR-0197) has fibres both ways, its warp along 1 and its weft along 2, so a crack along its warp is held shut by the weft. Its weft breaks as its warp does: it begins when $`E_2 \varepsilon_{22}`$ reaches the weft's tensile strength $`F_{2t}`$, or $`-E_2 \varepsilon_{22}`$ its compressive one $`F_{2c}`$, softens over the weft's own fracture energy in the band of a crack whose normal is 2, and lowers $`S_{22}`$, $`S_{44}`$ and $`S_{66}`$ as the warp's break lowers $`S_{11}`$, $`S_{55}`$ and $`S_{66}`$. Its crack between warp and weft only slides: the matrix crack's law with no opening, beginning when $`G_{12}|\gamma_{12}|`$ reaches $`F_6`$, spending the shear energy, and lowering $`S_{66}`$ alone. A woven ply's weft breaks, and how near each of an element's five damages is to growing, are computed by `PlyDamage.damage` and `PlyDamage.nearness_each`.

<!-- code: PlyDamage.damage, PlyDamage.nearness_each -->

### 13.2 The band a crack softens in

After onset the stress falls in a straight line with the strain. A matrix crack is the bond's own law of Section 12.1 with the strain times a width $`b`$ as the opening and the slip, the stiffnesses $`E_2/b`$ and $`G_{12}/b`$, and the ply's two matrix energies; a fibre break is that law in one direction. The width $`b`$ is what makes the answer the same on any mesh: a crack spends

```math
\int \sigma \,\mathrm{d}\varepsilon \cdot b = G_c
```

per unit of its own area, so the strain at which the stress reaches nothing is set from $`b`$ and a wider band softens over less strain (the crack band of Bažant and Oh, 1983). The band is one element wide, cut at the ply's angle $`\theta`$: with $`\ell`$ the element's length along the load,

```math
b_f = \ell\,|\cos\theta| \quad \text{(a fibre break)}, \qquad b_m = \ell\,|\sin\theta| \quad \text{(a matrix crack)}
```

An element damages as one, so its four integration points cannot soften apart and spend the energy twice over. A break (the fibres', or a woven ply's weft's) begins when the most strained of its integration points reaches the strength, not its mean strain: beside the tip of a cut that ends on an element's edge, as the slice's cuts and ply ends do, the elements the break runs into touch the tip only at a corner, and their mean strain reads it low. At that load the element's mean strain is $`s`$ of the strain at the strength, $`s \le 1`$ (1 in an even field). The load is raised by steps, so the break is found at a load past that one; the element strained in the same shape at both, $`s`$ is the mean strain over the most strained point's at the load found (ADR-0141 amendment 8), and does not depend on the step. From there its stress along the break falls with its mean strain $`r`$ (over the strain at the strength) on a line from $`sX`$ at $`r = s`$ to nothing at $`r = m/s`$, $`m`$ the band's ratio of the law above:

```math
\frac{\sigma}{X} = \frac{s\,(m' - r)}{m' - s}, \qquad m' = \frac{m}{s}, \qquad d = 1 - \frac{s\,(m' - r)}{(m' - s)\,r}
```

The area under the line, $`\tfrac12 s\,m'\,X\varepsilon_X = \tfrac12 m\,X^2/E`$, is the same for every $`s`$, so the element spends the break's energy over its band whatever its onset; with $`s = 1`$ it is the line above. Read at the most strained point alone, damage and all, the element would soften on a strain its stress does not follow and spend less than the energy, the less as the mesh is refined; read at the mean alone, the cut runs late. The line still falls, so the band still softens, where $`m > s^2`$, which the bound below ($`m > 1`$) keeps for every $`s`$. A break is one element wide along the load: none begins in an element beside one already softening in the same way, and of two neighbours along the load that would begin at the same turn only the more strained does (the first in the model's order where they are strained alike, as the two columns either side of a cut's tip are). Otherwise both columns beside the tip soften and the energy is spent twice. A matrix crack is not yet held to one band and is read at the mean.

A centre cut of length $`2a`$ in a plate of one ply, its fibre break carrying the energy $`G_c`$, runs at a load that comes down to the one fracture mechanics gives,

```math
\sigma_c = \sqrt{\frac{E\,G_c}{\pi a}}\;\Big/\sqrt{\sec\frac{\pi a}{2 w}}
```

with $`2w`$ the plate's width (Feddersen's factor), as the mesh is refined: about a quarter above it with elements half the length $`E G_c/X^2`$, a twentieth above it with elements an eighth of it. The load at which a break first begins at a cut's tip falls with the mesh without end, the strain at a sharp tip having no finite value, so the run never gives it as a load (Section 13.4).

A crack whose plane holds the load's direction cannot form in a slice along the load and is not followed: the matrix crack of a 0° ply, the fibre break of a 90° ply.

A crack softens only where its fracture energy is above the energy the ply holds when it reaches its strength, which bounds the band and so how long an element may be:

```math
\ell \le \frac{2\,G_c\,E}{X^2}
```

for each of the four cracks of each material, with $`E`$ the modulus and $`X`$ the strength of that crack. A model whose elements are longer is refused in words. The run takes two fifths of the smallest bound, because an element near the bound softens over almost no strain and the load the slice holds then falls far below where a finer mesh puts it. The bound and the band are computed by `longest_element` and `PlyDamage.setup`. The points' strains, the onset and the line are computed by `PlyDamage.own_points` and `PlyDamage.damage_and_onsets`, and the one band is computed by `PlyDamage.one_band`.

<!-- code: longest_element, PlyDamage.setup, PlyDamage.own_points, PlyDamage.one_band, PlyDamage.damage_and_onsets -->

**How far a load set by a break may still move (ADR-0141 amendment 7).** At a sharp corner the load a break sets closes as the elements shrink, slowly and by no order known in advance. Three meshes, each with elements a step shorter, give the grid convergence index of the coupon's hole study (Celik et al. 2008): with the loads $`a_1, a_2, a_3`$ coarsest first, the steps $`d_1 = a_2 - a_1`$ and $`d_2 = a_3 - a_2`$ and the refinement ratio $`r`$, the order $`p`$ the meshes show, held between 0.5 and 2, and a factor of safety of 3, the share of the last load that may still move is

```math
\frac{3\,|d_2|}{(r^{p} - 1)\,|a_3|}
```

and never less than the gap between the load held and the load not held, which is as finely as the run finds a load. Where the steps grow, or turn back on three meshes, the meshes do not say how far it may move. A mesh whose run was stopped before it had found its load is left out of the steps, and then none are judged: the load it had reached is not that mesh's load (ADR-0141 amendment 16). On a constructed sharp centre cut in one 0° ply (loads over fracture mechanics 1.247, 1.110 and 1.053 with the elements halved each time, closing at about 0.985) the index is 11.6 % where 6.9 % is left; on the same cut made as a broken column it is 0.6 % where 0.3 % is left. The estimate is computed by `study_estimate` and `estimate_words`, on the hole study's own index.

<!-- code: study_estimate, estimate_words -->

**The bond's crack in long elements (ADR-0141 amendment 10).** The elements above are sized for the plies. The bond, too, softens over a length at its crack's end, and a thin or brittle one over a far shorter length than a ply. As one modulus of the solids beside it, $`E`$ (through the thickness for a crack pulled open, the shear modulus $`G_{13}`$ or $`G_{23}`$ in the slice's plane for one that slides), times the opening it softens through over its strength $`\sigma`$, with $`k`$ its stiffness and $`G`$ its energy,

```math
\ell_s = \frac{E}{\sigma} \left( \frac{2G}{\sigma} - \frac{\sigma}{k} \right)
```

Followed along two made-up bonds, the crack's end softened over about 0.7 of the shorter $`\ell_s`$. In an element longer than that the crack stops at the element's edge, held by the mesh and not by the bond, and the load reads high. A long crack runs at a load its energy sets and not its strength, so where a pair's element is longer than a fifth of $`\ell_s`$ (`RUNNING`), its strength is lowered until it is a fifth, and $`G`$ and $`k`$ are kept (Turon, Dávila, Camanho and Costa 2007):

```math
\sigma' = \sqrt{\frac{2G}{h / (0.2\,E) + 1/k}} \le \sigma
```

with $`h`$ the longer element beside the pair. The elements beside every edge, where a crack begins, are a quarter of the bondline long and keep the bond's own strength in most bonds. The same is done between the patch's plies where they may part. This is computed by `softening_length`, `running_strength`, `pair_lengths` and `running_laws`.

<!-- code: softening_length, running_strength, pair_lengths, running_laws -->

### 13.3 How the load is carried

The slice, the bond, the holds and the strain across the width are Section 12.2's, with the load on the panel's end alone: the stress the width strain makes is the plies' own now and moves with their damage. The panel's end moves as one. Section 12.2 puts on each ply's face the stress that ply carries far from a repair in the whole laminate, which is right while every ply is elastic; but the share left on the face of a ply that has since cracked through would be held by nothing. So the movements along the load of the nodes on the end are tied to one unknown, $`u_x = u_{end}`$ on $`x = L/2`$, which takes the sum of their loads, and each ply there carries what its stiffness, with its damage, gives it at that movement. The path of Section 12.3 cannot be used, because dozens of plies reach their strength in one step and its Newton iterations pass between two states without settling. Instead a load is held and the damage let grow until it stops. Under a load $`\lambda_N`$, from a damage $`d`$, each turn solves the slice as an elastic body with the stiffness that damage leaves,

```math
\mathbf{K}(d)\,\mathbf{u} = \lambda_N\,\mathbf{F}(d)
```

and every element and every pair then takes the damage of the strains found, never less than it had. Where the damage stops growing, the state is one the slice can rest in under that load, which is what carrying a load means; where the movement runs away, the slice cannot hold it. The load is raised from the first softening of anything, bond or ply, by 15 % while the slice holds it and the whole panel can (below), and then halved in until the load held and the load not held are within half a percent of each other. The holding of one load and the raising of it are computed by `Holder.hold` and `largest_load`.

From one turn to the next few elements change. An element's stiffness, its share of its station's sums (below) and its terms of $`\mathbf{K}`$ are kept, and worked again only where the damage and the crack's way they are found from differ from the last turn's (ADR-0141 amendment 16). Each is the element's own, so what is kept is what would be worked out, to the last bit; $`\mathbf{K}`$ is summed whole and factored anew at every turn.

<!-- code: Holder.hold, largest_load -->

Nothing pulls a repaired panel across its width, so a strip, the panel without its repair, and a round repair's panel past its patch are each free that way, station by station (Section 12.2), and as their plies are damaged and yield a station narrows more under the same pull. So there each station's strain across the width follows its own stack with its damage (ADR-0141 amendments 4 and 12). With $`a_{ij}`$ the sums over the station's plies of their stiffnesses free through their thickness, with their damage, times their heights, and $`p_i`$ those of the stress its plastic shear strain takes out (Section 13.6), the in-plane shear held at none as a balanced laminate's,

```math
a_{11}\,\varepsilon_x + a_{12}\,\varepsilon_y = \lambda_N + p_x, \qquad a_{12}\,\varepsilon_x + a_{22}\,\varepsilon_y = p_y
```

and the width strain the run uses is the undamaged one plus the change in $`\varepsilon_y`$ from the undamaged stack to the damaged, so that with no damage nothing moves. A round patch lies in a panel that runs past it on both sides and holds it, so the stations under it take the change of that panel: the mean, over its length past the patch, of its stations' changes. Where that panel is whole a round repair keeps the undamaged width strain, as before; where its plies crack all along, the patch narrows with it. The change is found at every turn of a hold, in the strains the damage grows by and in the load of each solve. A strip of ±45° plies alone, pulled past yield, then returns its plies' stated shear law within 1e-4 (held at the undamaged width strain it read 0.37 of the law's shear strain at 184 MPa), and a $`[0/45/-45/90]_s`$ strip held while all its plies are whole matches laminate theory with each 45° ply's secant shear modulus within 1e-6 (`tests/test_repair_plies.py`). Statics then bounds what plies at ±45° alone may carry, whatever is bonded on them. With no force across the width, the stress along each ply's shear is half the stress along the load, so $`N \leq 2 F_6 t`$ (`tests/test_repair_plies_bounds.py`); held to the undamaged width strain a round repair in them read twice that. It is computed by `PlyDamage.width_now`.

<!-- code: PlyDamage.width_now -->

**The whole panel** (ADR-0141 amendment 13). The slice does not see how much of the panel's width $`W`$ its hole takes. Where a thin round patch covers a large hole, the panel beside the hole has to carry what the patch does not, and in plies at an angle it can part along one straight line, from side to side through the hole, at a load the slice still carries. Statics alone gives that load. Let the line's normal $`\mathbf{n}`$ and a movement $`\mathbf{v}`$ of one half of the panel against the other be any two directions in the plane, $`v_x > 0`$. The stresses on the line do the work the load does, and no ply's stress is past its strengths, so with $`t_k`$ the thickness of each ply the line crosses and $`s`$ the length along it

```math
N\,W\,v_x \;\leq\; \int \sum_k t_k(s)\, w_k(\mathbf{n}, \mathbf{v})\, ds, \qquad
w = F_1\,|n_1 v_1| + \sqrt{(F_{2t}\,n_2 v_2)^2 + \big(F_6\,(n_1 v_2 + n_2 v_1)\big)^2}
```

with $`\mathbf{n}`$ and $`\mathbf{v}`$ in the ply's own axes, $`F_1`$ the fibres' tensile or compressive strength by the sign of $`n_1 v_1`$, and the root the matrix crack's own law of Section 13.1. A crack pressed shut ($`n_2 v_2 < 0`$) gives $`F_{2c}\,|n_2 v_2| + F_6\,|n_1 v_2 + n_2 v_1|`$, and a woven ply, whose weft and shear break apart from each other, $`F_2\,|n_2 v_2| + F_6\,|n_1 v_2 + n_2 v_1|`$. It is computed by `ply_work`. The adhesive in the line's way, and a pocket's resin, which states no strength and is given the adhesive's, take von Mises's strength in plane stress with their shear strength $`k`$, $`k \sqrt{|\mathbf{v}|^2 + 3 (\mathbf{n}\cdot\mathbf{v})^2}`$, computed by `resin_work`. The plies at each distance from the middle are the slice's own mesh's, and the laminate's past it.

Every line and every movement gives a load the panel cannot pass, whatever way the load finds round the hole and whatever the bond does. The least of them, over lines through the hole's middle that leave by the panel's two sides within its length, is computed by `panel_slip`. The run tries no load past it: where the slice still carries that load, the answer is the panel's, and says so. It is a bound from above, so the panel may hold less. For $`m`$ plies at ±45° with a hole of diameter $`d`$ under a round patch of $`p`$ plies at ±45°, $`D`$ across, it is $`2 F_6 t\,[m - (m d - p D)/(\sqrt{2}\,W)]`$, the bond a line of no thickness that carries nothing along the panel: 189.0 N/mm for eight plies of IM7/8552, a hole of 60 mm, two patch plies 90 mm across and a panel of 91 mm, where the slice alone carried 262 and a plane solve of the whole panel, its shear capped at $`F_6`$, 188. For the laminates with fibres along the load in the examples it lies far above what the slice carries. A strip, whose slice is the same all across the panel, has no such line, and neither does the panel without its repair.

<!-- code: ply_work, resin_work, panel_slip -->

### 13.4 What is read back

The load at which anything first softens and what it was; the largest load the slice holds and the smallest it does not, so the load it carries lies between them; what had failed at the largest load held, as lengths of bond past its strength and parted and as counts of elements broken across the fibres, crushed or cracked along them with the worst one's place; and the loads held in order with the movement of the panel's end. One check is made on every run: at the largest load held the plies' forces along the load add up to the load at every station within $`10^{-3}`$ of it. A mesh study, the same repair on meshes each four fifths of the one before, is run beside the answer and its spread reported with the load. The answer, the study and the report in the file's units are computed by `run_plies`, `mesh_study` and `plies_report`.

<!-- code: run_plies, mesh_study, plies_report -->

**The order in which it fails** (ADR-0141 amendment 2). Five firsts are followed as the load is raised: the bond softens, a ply cracks along its fibres, the bond parts, a ply's fibres break, and a ply's fibres are crushed. The first softening of anything is given at its own load, the run's onset: a ply's element, or the bond's pair whose law's index is highest just under it. Every other first is given at the first load held at which it shows, after the load held before it (not below the onset), at the element most damaged that way or, for the bond, at its most damaged pair or its first parted one. No load is solved for it alone, so a first is known to lie between those two loads, up to 15 % apart while the load is raised and within the closing half percent near the end. A first that shows only at the load the slice does not hold is not given, since that load leaves no state that rests. The order is computed by `failure_order`.

<!-- code: failure_order -->

Where the bond first parts before the largest load held, the patch starts to come off there, a repair's own design point, so the run says so beside the load it carries: the two loads held the parting lies between, and how much of the bond has parted at the largest load held; where all of it has parted, that load is what the panel carries at its cut with the patch off, not the repair's (ADR-0141 amendment 5). It is computed by `patch_off_words`.

<!-- code: patch_off_words -->

Four things keep the loads from being settled values, and the run counts them at the largest load held and says them beside the load (ADR-0141 amendments 6 and 10). Matrix cracks that soften side by side in neighbouring elements along the load each spend the crack's energy, where one crack would spend it once, so the loads move with the mesh: a matrix crack is not yet held to one band. And a break that has run from small elements into ones more than twice as large can be held back by them, since a tip read in a larger element reads its strain lower, and the load then reads high. And where a break had begun by the largest load held, that load is what the mesh gives, not a settled value: a break's load comes down as the mesh is refined, the more slowly the longer the elements are against the length $`E G_c / X^2`$ over which it spends its energy, and the run gives the largest such ratio where the break ran. And where a stretch of the bond that has begun to soften has elements too long for its crack at the bond's own strength (Section 13.2), the run gives the smallest share of that strength used, and calls the load what this mesh gives. They are computed by `unsettled` and `unsettled_words`.

<!-- code: unsettled, unsettled_words -->

The slice is half of the repair, cut at its middle, where it is held along the load as a plane of symmetry. That is exact until a break across the fibres, or across a woven ply's weft, begins. A break on the cut is one with its mirror image, and the half would charge it the whole fracture energy on each side. A break away from the cut, as at the hole's edge, has a twin on the other side, and the half would break both at once, which holds more than one break alone: two springs in a row that soften alike share the movement, and where one is weaker it softens and the other lets go. So from the last load held before the first such break, wherever it begins, the run goes on in the whole slice, the half with its mirror image joined on at the cut, beginning with the half's damage on both sides (ADR-0141 amendment 16). There a break on the cut runs in one column of elements on one side of it and spends its energy once. The image's strengths, of fibres, matrix, shear and weft, are 0.1 % lower than the half's, since no real repair has two sides exactly alike: this settles which of two equal breaks runs. Its stiffnesses, its fracture energies and the bond are the half's. The state is told on the half's own elements, the more damaged of an element and its image. A run made before this says beside its load that it may be too high (amendment 15). They are computed by `whole_slice` and `middle_break_words`.

<!-- code: whole_slice, middle_break_words -->

Where the first softening, or a first in the order, is a break (the fibres' or a woven ply's weft's), the run says where it is and that the load it begins at is not known from this model: a break begins where its most strained point reaches the strength (Section 13.2), and at a corner or the end of a cut that strain grows as the mesh is refined, so the load falls with the mesh without a limit. The load the slice carries is still given; a break's place in the order only says it had begun by the load held at which it was first seen. The words are `BREAK_BEGINS_WORDS`, and a break's entries in the order (`failure_order`) carry `known` false.

### 13.5 The patch's plies parting from each other

Where the repair says the patch's plies may part (ADR-0200), the slice is cut along every line the engine gives for it (`engine/docs/theory.md`, Section 17): between every two of the patch's plies and cover plies that lie one on the other, or only between groups. Every node on such a line gets a twin; the elements above the line take the twins, the elements below keep the nodes, and each node and its twin are a pair as the bond's are (Section 12.2), with no gap between them and Simpson's weights along each element's edge. A line's last node, where it ends, is split as well and held by its own pair. The pairs of the plies follow the law the repair states, its stiffness in peel and in shear as stated or, left out, fifty times the plies' modulus through their thickness, and their shear modulus through it, over the thickness beside the line (`engine/docs/theory.md`, Section 17; ADR-0200 amendment 1); the bond's pairs follow the adhesive's. One model holds both, each pair on its own law: the six numbers of the law are kept as arrays, one value a pair, and the index, the tractions and the damage of Section 12.1 are worked pair by pair. The cut, the law and the laws for each pair are computed by `split_interfaces`, `interface_law` and `PairLaws`.

<!-- code: split_interfaces, interface_law, PairLaws -->

A law stiff enough leaves the two sides as one until they soften: on a small repair with a cover ply, its plies on a law far stiffer and stronger than anything else in the slice, the run holds the same loads within a tenth of a percent and fails in the same order as the run without lines (`tests/test_repair_plies.py`). The pairs are counted apart from the bond's: what had failed lists the length of those lines softening and parted, the first softening may be the plies parting, and the order follows two more firsts, the plies first softening between two of them and first parting. A line ends where the shorter of its two plies ends, which is a corner of the slice; the stress there grows as the mesh is refined, so the load at which the plies first soften moves with the mesh, as the bond's onset does (on the example, 78.9, 79.6, 78.2 and 77.2 N/mm on four meshes each a fifth finer), and the page says it is not a settled value; how far they part under a load is set by their fracture energies. In `tests/test_ply_damage.py` a lap whose two halves follow two laws holds until the stronger half's crack runs, at $`P = 2\sqrt{G S}`$ with $`G`$ that half's fracture energy and $`S`$ a strip's stiffness along the pull, within half a percent; in `tests/test_bond_solver.py` the same two laws followed along the path part each half at the load its own energy gives, within a tenth of a percent.

A crack held at one load spreads from pair to pair over turns, and a crack between plies may run a long way before it stops. A hold cut off before it stops reads a load the slice holds as one it does not: on the example repair with lines between every two plies and a law made up for it, holds of 400 turns gave at least 1,067 N/mm where holds of 1,200 found 1,122 N/mm held and 1,127 not, the slice coming apart (loads from before ADR-0141 amendment 8, which moves them a little). So the repair's run holds each load for one turn a pair, and never fewer than 1,000 (400 before ADR-0141 amendment 4, when plies that yield in shear slowed some holds past it; the page's time still bounds the whole run): the example's 1,477 pairs give 1,477 turns, and its run then holds 1,122 N/mm and not 1,127, the slice coming apart, in 1,362 solves; without lines the example's run is unchanged, solve for solve. A hold that still runs out of turns with its damage growing is no finding about its load: the run then says the slice carries at least the load held.

A crack at the point of closing may open under one way and close under the other, turn after turn, while nothing grows. Where the ways come back to those of two turns before, the damage grows under neither and the movement under the load is the same in both within 1 % (`FLIP_TOLERANCE`), the hold ends held, in the state whose ways its answer was solved with; the run counts such holds and the page gives their number (ADR-0141 amendment 4). Where the two differ by more, the hold turns on, and runs out of turns as any hold that does not settle.

Plies that slip over each other can relieve the bond, so a slice whose plies may part can hold more than one whose plies are whole. The method makes no load up: when a crack runs along a glued stack held flat, the energy it frees over a unit length is

```math
\mathcal{G} = \frac{N^2}{2} \left( \frac{1}{S_\text{stack}} - \frac{1}{S_\text{both}} \right)
```

with $`N`$ the pull per unit width and $`S`$ the stiffness along the pull of the stack alone and of the stack with the strip under it, and at the load held it is the glue's fracture energy where the layers are whole, and no more than the glue's and what the plane between the layers spends as the crack passes where they slip (`tests/test_ply_damage.py`). But the extra load rests on the law stated between the plies. So a repair whose patch's plies may part is carried twice (ADR-0200 amendment 2): with them whole, then with them free to part up to the load the first held, and the lower of the two loads is given, with the state of the slice it is of. The load at which the patch starts to come off is the lower of the two runs' as well, since neither run is always the lower for it. It is computed by `run_lower` and `patch_off`.

<!-- code: run_lower, patch_off -->

### 13.6 A ply whose shear yields and softens

A fabric's resin carries its in-plane shear on a curve, not a line: it yields, hardens and softens long before any crack runs, and a ply kept linear there carries more than it can. A ply may say so (ADR-0203), in the form of Johnson's model of fabrics (Johnson, 2001) that Abaqus offers as its ply fabric material. The ply's effective shear stress is the undamaged one,

```math
\tilde\tau = G_{12}\,(\gamma_{12} - \gamma_p)
```

with $`\gamma_p`$ the plastic part of the engineering shear strain. It yields where $`|\tilde\tau|`$ reaches

```math
\sigma_y = \sigma_{y0} + C\,\bar\varepsilon_p^{\,n}
```

with $`\bar\varepsilon_p`$ the plastic strain so far as the tensor's shear, half of $`|\gamma_p|`$ summed; on yielding $`\gamma_p`$ grows until $`|\tilde\tau|`$ is on $`\sigma_y`$ again, the one $`\Delta\bar\varepsilon_p`$ with $`|\tilde\tau_{trial}| - 2 G_{12} \Delta\bar\varepsilon_p = \sigma_{y0} + C (\bar\varepsilon_p + \Delta\bar\varepsilon_p)^n`$, found by halving since the left side falls and the right rises as it grows. Its shear damage begins where $`|\tilde\tau|`$ reaches $`S`$ and grows as

```math
d_{12} = \min\big(\alpha \ln r,\ d_{max}\big), \qquad r = \max_{\text{so far}} \frac{|\tilde\tau|}{S}
```

and the shear the ply carries is $`(1 - d_{12})\,\tilde\tau`$, times what any crack leaves of it. Its six numbers are stated, none derived, in two groups each stated whole or left out: the yield ($`\sigma_{y0}, C, n`$) and the damage ($`S, \alpha, d_{max}`$). A ply with only the yield never softens, one with only the damage never yields (ADR-0203 amendment 1). The plastic strain enters the solve as a strain of its own, as the width strain does: each turn solves the slice with the stiffness the damage leaves and the stress $`G_{12}(1 - d_{12})\gamma_p`$ taken out of each element, and each element then takes the plastic strain and the shear damage of the strains found. Neither falls. A matrix crack, or a woven ply's crack in shear, slides by the elastic part $`\gamma_{12} - \gamma_p`$ with the stiffness $`(1 - d_{12})G_{12}`$, so it begins where the shear the ply carries reaches $`F_6`$. A load is held until neither the damage nor the plastic strain grows: the effective stress within the tolerance of the stress at which it would yield further, and of $`S e^{d_{12}/\alpha}`$ while $`d_{12}`$ is below its largest. The first softening may be the ply's shear softening or yielding, and the order follows both; what had failed counts the elements that have yielded and softened, none of them "through". A ply that states no such law is followed as before, with five damages an element; with it, every element carries eight. The law and its state are computed by `PlyDamage.shear_state` and `PlyDamage.plastic_stress`.

<!-- code: PlyDamage.shear_state, PlyDamage.plastic_stress -->

Sheared along a rising path, a ply follows its law worked by hand from the effective stress, $`\gamma = \tilde\tau/G + 2((\tilde\tau - \sigma_{y0})/C)^{1/n}`$ and $`(1 - d_{12})\tilde\tau`$, within two parts in a million; a 45° bar pulled and held across its width, whose fibres and the direction across them each carry $`E\varepsilon/2`$ and whose shear strain is the strain along it, is held at the strain $`P = (E_1 + E_2)\varepsilon/4 + \tau(\varepsilon)`$ gives, within a part in ten thousand (`tests/test_ply_damage.py`). A law stated far above any shear the slice reaches gives the run without it, the same loads within a tenth of a percent and the same order (`tests/test_repair_plies.py`).

### 13.7 The panel without its repair

A repair is judged against the panel it mends: the run carries the same panel with no repair too, first, so the load the repair carries can be given as a share of the panel's (ADR-0141 amendment 3). Its slice is the laminate's plies whole from the middle to the panel's end, none cut and nothing bonded on, meshed, loaded and read as the repair's: each ply's cracks, its fibre breaks and its shear law are the repair's, and the load is raised until it cannot be held. Pulled evenly, a strip's plies reach a fibre's strength along its whole length at once, and a band of one element along it does not soften alone where every element is the same: so its fibres, a woven ply's warp and weft, may break only across the middle column, where the half slice's band lies by symmetry, and the strip comes apart there as a coupon breaks across one section. There a broken fibre carries nothing at once (ADR-0141 amendment 12): the strip is long, and what it gives back as it unloads, about $`F_{1t}^2 L / 2 E_1`$ per unit area of the section, is far above the fracture energy, so no softening is seen under a load that is held. Softened over its energy in the one column that may break, the break was held back by the whole columns beside it and the load read 13 to 20 % high, more on a finer mesh. The load is now the one at which the first fibres reach their strength with the plies beside them cracked as they are, on any mesh. A repair's own panel does the same past midway from the patch to its end, where it is strained evenly, so no repair is said to carry more than its panel. Its cracks along the fibres and its shear may grow anywhere. A strip gripped at its ends is carried held flat on its back face: with nothing bonded on, a symmetric laminate pulled does not bend, so the two are the same strip; an unsymmetric laminate gripped at its ends is not carried without its repair. Its rectangles are the engine's (`unrepaired_regions`, `engine/docs/theory.md` Section 17); the slice and the fibres that may break are computed by `build_plies_model`.

<!-- code: build_plies_model -->

A gripped strip's gauge is read in both runs with the plies' own laws, as its test reads it: the load at which the gauge reads each of two strains is held from no damage, and the chord modulus is the change of the load over the laminate's thickness over the change of strain (ADR-0196's strains). It is computed by `gauge_chord`.

<!-- code: gauge_chord -->

On a $`[0/90]_s`$ strip held flat and gripped with a gauge, the panel without its repair first cracks at the first ply failure of the laminate solver by maximum strain (each limit a strength over its modulus, as the run's cracks begin), and its gauge reads laminate theory's modulus, both within a part in a million (`tests/test_repair_plies.py`), so the product gives one answer for one coupon.

### 13.8 What the run leaves out

A push is refused, as in Section 12.5: the run follows a pull alone. So is a laminate that is not balanced (ADR-0141 amendment 12). Every slice of a repair keeps the laminate from shearing in its plane, which a balanced laminate does by itself (the hand calculation lets it shear); one with more plies at an angle than at its opposite would need a shear force along the panel's sides that nothing gives, and shears instead. Kept from it, plies all at 45° read 70 % stiffer and stronger than they are. A laminate counts as unbalanced where that keeps it more than 1 % stiffer, $`(A_{11} - A_{12}^2 / A_{22})\, a_{11} > 1.01`$ with $`\mathbf{a} = \mathbf{A}^{-1}`$; the elastic answers say it beside them. An unbalanced patch on a balanced laminate is carried: the laminate round it holds it.

A pocket's resin (ADR-0199) stays elastic: it is not a ply, no strength of it is stated, and the plies' counts leave it out. The laminate's own plies never part from each other, so a laminate that splits between its plies at a ledge is not seen, and the patch's plies part only where the repair says they may. A ply crushing across its fibres is not followed ($`F_{2c}`$ is unused). A ply's shear yields and softens only where its repair says, and only in the run that follows the plies: the hand calculation, the elastic solve and the bond run keep it linear, and no ply's shear unloads along any line but its own. Nothing saturates matrix cracking, so where the panel's far field itself cracks the number of cracked elements grows with the mesh; the mesh study is what says whether a load may be read, and a repair whose load does not settle has none to report. What the slice leaves out it still leaves out: the cut faces carry nothing, the slice is held flat, no load flows round the repair, and fatigue, heat, moisture and cure stress are absent. The load carried is "the load the repair carries in this model", never its strength: no test of a repair has been compared.

### 13.9 The load from its low to its high, where a value was not measured

Where the repair states a low and a high for a value nobody measured, such as an adhesive's fracture energy, the load is worked at both (ADR-0141 amendment 14). Beside the repair as stated, $`P_s`$, the same repair is carried with each such value alone at its low and alone at its high, which finds the end at which it holds less: a thicker bond can lower the load as a weaker one does, so that end is never assumed. Where two or more have a range, it is then carried at every combination of their ends, up to 16, since the end at which one value holds less can change with another: a weak adhesive holds less between strong fibres and a strong one between weak fibres. Those at the ends found to hold less go first. Every run is on elements no longer than the stated one's, so a load does not move because its mesh was coarser. The low load is the lowest of the runs made, not a bound on what the ranges allow, and the high load the highest, whichever values gave it, since a weaker value can hold more. The values decide the load where

```math
\frac{P_\text{high} - P_\text{low}}{P_s} > 0.05
```

and the low load is then the one to go by until the value is measured; of several values, the one that moves the load most on its own is named. A run at the ends that hold less counts even where its time ended it, as the least they are known to hold; unless every one of those runs was carried no low load is given. A combination of the ends that was not carried, or was cut below the low load, is counted and said to be one that may hold less. Only the lows and the highs are carried, and a value between them may hold less. The earliest load at which the patch starts to come off, and the earliest first softening, are taken over every run. Two runs go at a time, within the one time the job is given. The ends, the runs, the loads and the words that say them are computed by `at_ends`, `corners`, `together`, `range_of` and `range_words`.

<!-- code: at_ends, corners, together, range_of, range_words -->

## 14. A plate followed as its shape changes (`large_displacement.py`)

Everything above writes equilibrium on the shape the plate had before the load: twice the load gives twice the deflection. That holds while the deflection is small beside the thickness. A thin plate pressed until it deflects by its own thickness has become a shallow dish, and a dish carries pressure by stretching as well as by bending; it is stiffer than the flat plate was, and the stiffer the further it goes. A solve that follows the shape as it changes sees this. Abaqus calls the switch NLGEOM, Ansys NLGEOM,ON or "large deflection".

Our kernel does not follow the shape. A followed plate is solved by CalculiX alone (ADR-0142, under ADR-0067): this package writes the plate's eight-node twin with the step `*STEP, NLGEOM` and reads the answer back. No number of this section is computed twice by programs of ours, so what stands behind it is the set of problems with exact or published answers in Section 14.5.

### 14.1 What the solver does

CalculiX describes the deformed plate from the shape it had first (its manual calls this the total Lagrangian approach). With $`\mathbf{F}`$ the gradient of the deformed positions over the first ones, the strain is the Lagrangian strain

```math
\mathbf{E} = \tfrac{1}{2}\left(\mathbf{F}^T \mathbf{F} - \mathbf{I}\right) ,
```

which a rigid turn leaves at zero however large the turn, and which for a line stretched to $`\lambda`$ times its length is $`(\lambda^2 - 1)/2`$. The stress that goes with it is the second Piola-Kirchhoff stress $`\mathbf{S}`$, a force on the first area carried back to the first axes, and the material law is the small-strain one with the same constants,

```math
\mathbf{S} = \mathbf{C}\,\mathbf{E} ,
```

for a ply the $`\bar{\mathbf{Q}}`$ of Section 6 (CalculiX's manual, `*ELASTIC`: "S is the second Piola-Kirchhoff stress and E is the Lagrange deformation tensor"). The force that crosses a first area is $`\mathbf{F}\,\mathbf{S}`$ on it. Equilibrium on the deformed shape is no longer linear in the displacements, so the load is raised from nothing in increments, each solved by Newton's method; CalculiX sizes the increments itself from the first one, which the deck states as a fraction of the load, and the deck names the fractions of the load at which the answer is printed. The step is written by `write_calculix` when it is given a `LargeDisplacement`; the solve and the history, one level per fraction of the load, are computed by `follow` and `read_history`.

<!-- code: follow, read_history -->

### 14.2 The stretch rule

A strip of stretching stiffness $`EA`$ pulled to $`(1 + e)`$ times its length with its sides free has $`E = e + e^2/2`$ along it, $`S = EA\,(e + e^2/2)`$ over its first area, and pulls on its end with $`S`$ times the stretch:

```math
F = EA\,e\,\left(1 + \tfrac{e}{2}\right)(1 + e) .
```

The small-strain law gives $`EA\,e`$. The factor $`(1 + e)(1 + e/2)`$ is 1.021 at a strain of 1.4 % and 1.055 at 3.6 %, whatever the Poisson's ratio and whatever the layup. It is a property of the law $`\mathbf{S} = \mathbf{C}\,\mathbf{E}`$ and not of the material: a law that keeps the same constants between the true stress and the logarithmic strain, on a section that thins as it stretches, gives the factor $`\ln(1+e)/\big(e\,(1+e)\big)`$, which is 0.979 and 0.948 at the same strains. The two agree with each other and with the small-strain law as $`e \to 0`$, and nothing in a ply's elastic constants says which a ply follows at 3 %. For this reason a tension coupon is not offered with the shape followed: it stretches and does not turn, the only thing the switch would change is this factor, and at the strain of a carbon ply's first failure the choice of law moves the force by two percent either way.

Where a plate bends, the choice matters far less. The two faces of a bent section stretch and shorten by like amounts, the factor above one on the stretched face meets a factor below one on the shortened face, and to the first order the moment is unchanged: the bent strips of Section 14.5 reach a strain of 2 % at their clamp, turn by more than a radian, and follow the elastica within 0.1 %. The rule leaves one small mark on bending: summed over the section of a strip bent to the curvature $`\kappa`$ under an axial force $`N`$, the force of each line to the second order gives $`N = EA\,e_0 + \tfrac{3}{2} EI\,\kappa^2`$, so the middle of a strip bent under no axial force shortens by $`e_0 = -3\,EI\,\kappa^2 / (2\,EA)`$. The bent strips of Section 14.5 show it.

### 14.3 What is printed, and what a ply's stress is read from

At each integration point CalculiX prints the Lagrangian strain $`\mathbf{E}`$, in the axes the plate had before the load, and the true (Cauchy) stress, the force on the deformed area, in the fixed global axes (its manual, `*EL PRINT`). The printed place of a point is the place it had first. In a strip whose section has turned by seventy degrees the printed strain along the strip is still the strain along the strip, $`\pm z\kappa`$, while the printed stress has the strip's own stress spread over its $`yy`$, $`zz`$ and $`yz`$ components, because the strip no longer lies along $`y`$.

A ply's stress in its own axes is therefore read from the strain: $`\mathbf{E}`$ turned into the ply's axes (the turn of Section 6, by the ply's angle in the first shape), times the ply's stiffness. That is the ply's $`\mathbf{S}`$, which differs from its true stress by terms of the order of the strain itself (under 1 % in the plate of Section 14.5, 2 % at the clamp of its bent strips), and it needs no knowledge of how far the section has turned. The reading of one quantity of one level, in the units a case states its plate in, is computed by `reading_of`.

<!-- code: reading_of -->

### 14.4 What the loads do

Detected by running CalculiX 2.21 on a strip bent far (`tests/test_large_displacement.py`). A force keeps the direction it was given: the reaction at the clamp of a strip bent by an end force along $`z`$ stays along $`z`$. A pressure stays square to the plate where the plate now lies: on the same strip under a pressure $`p`$ the reaction is the pressure on the chord from the clamp to the tip, turned a quarter, $`p\,b\,w`$ along the strip and $`p\,b\,(L + v)`$ across it with $`w`$ and $`v`$ the tip's displacements, within 1 %. A displacement or a rotation given to a support is reached in the same fractions as the loads. The same plate under a part of everything that loads it is computed by `under`.

<!-- code: under -->

### 14.5 The problems CalculiX is held to

Five cases in `fea/checks/large_displacement_cases/`, each a plate with the fractions of its load to read and what is expected there; `fea/tools/large_deflection_closed_forms.py` works every expected number without this package and writes the cases, and `tests/test_large_displacement.py` runs CalculiX on each. The differences below are CalculiX 2.21's on the meshes of the cases.

| Case | What is exact or published | Read | Largest difference |
| --- | --- | --- | --- |
| A clamped square plate under pressure, deflected up to 1.9 thicknesses | NACA Report 740 (Levy, 1942), Table 5: nine pressures, by a Fourier series solution of von Karman's equations whose error the report puts below 2 % | centre deflection | 0.2 % at the first row, rising to 2.0 % at the last |
| A cantilever strip with $`\nu = 0`$ bent by an end force until its tip stands at 0.81 of its length | the elastica, $`\theta'' = -\alpha\cos\theta`$ with $`\alpha = PL^2/EI`$ up to 10 | the tip's two displacements; the strain along the strip at the lowest and highest integration points below mid-length | 0.09 %, 0.21 %; 0.13 % |
| The same strip as a [0/90]s laminate, $`EI = b/d`$ by plain laminate theory | the elastica | the same | 0.10 %, 0.21 %; 0.09 % |
| An isotropic strip stretched 3 % with its sides free | the stretch rule of Section 14.2 | the force on the moved end, at half the pull and at the whole | 0.00001 % |
| A [0/90]s strip stretched 3 % with its sides free, $`EA = b/a`$ | the stretch rule | the same | 0.0015 %, which is the layered bricks' free sides and is there without the shape followed too |

The plate's difference from the report grows with the deflection and does not move with the mesh (2.11 % on 8 elements a side, 2.03 % on 16, 2.02 % on 32 at the last row), so it lies between the report's series and the model and not in the mesh; the case's tolerance is 2.5 %. The report's stresses are not compared: at the plate's centre CalculiX's membrane stress is about a tenth above the report's and its bending stress about a tenth below, their sum 3 % below, and which of the two is nearer has not been settled (ADR-0142). The strain of the bent strips is the check of what Section 14.3 says is printed: it is compared with $`\big((1 + e_0 - z\kappa)^2 - 1\big)/2`$, the middle's $`e_0`$ from the force along the strip and the shortening of Section 14.2.

**The small-load check.** Each case is also solved under a thousandth of its load with the shape followed, and compared with CalculiX's linear solve of the same deck and with our kernel's linear solve of the same plate. With the shape followed the deflections differ from the linear ones by 1 to 2 parts in 100,000 and the stretched strips' forces by $`1.5\,e`$, 4.5 parts in 100,000; our kernel's deflection differs by 0.25 % on the plate, whose element is another, and by 0.01 % on the strips, and its force on the stretched strips is CalculiX's within the 0.0015 % of the laminate's free sides. So the followed solve and the linear ones are one solve at small loads, and the cases above are where they part.

### 14.6 What this leaves out

A load past which a plate snaps or buckles cannot be passed: the load is raised and never lowered, so the run ends at the last load it could hold and says which. The material stays elastic and each ply whole. Strains of several percent are outside what the law of Section 14.1 can be trusted for (CalculiX's manual says of it that it "does not lead to a physically sensible material law" under large compression), which is one more reason the tension coupon is left as it is. A whole plate's plies and failure under a followed solve are Sections 14.7 to 14.10, and what those leave out is Section 14.11.

### 14.7 The whole plate, read from what CalculiX prints

Sections 14.1 to 14.6 read a history at a few probes. A plate an engineer solves with nonlinear geometry on (`[analysis] large_displacement = true` in its spec) is read whole. The same eight-node twin is written with the step of Section 14.1 and ten levels of the load, a tenth of it apart; at each level CalculiX prints the displacement of every node, the reaction at every held node, and the Lagrangian strain with its first place at every integration point of every element. Nothing else of CalculiX's is used, and no stress of its own: Section 14.3 says why. The printed file of a fine plate runs to a hundred megabytes, so it is read one block at a time. The solve is computed by `follow_plate`; the levels it reads are computed by `read_plate`, and the blocks of the printed file, one at a time, are computed by `printed_blocks`.

<!-- code: follow_plate, read_plate, printed_blocks -->

A plate is taken only if CalculiX can solve it in the time a run is given: the count of elements times plies is held to 10,000, and a plate past it is refused before any mesh is made, in words that say what to change. Any number of plies is taken: the deck prints no point coordinates, which CalculiX 2.21 cannot give for more than three layers and stops on from 14, and each point's height is read from its number (ADR-0030 amendment 9). The words are computed by `why_not`. The two models of a plate that passes, the eight-node twin CalculiX solves and the four-node mesh of our own kernel on the same corner nodes, are computed by `frame_of`.

<!-- code: why_not, frame_of -->

### 14.8 From the strains to the laminate

**The line in the height.** CalculiX expands a layered shell into bricks, one layer of them a ply, and prints the strain at their integration points. In each element, for each of $`E_{xx}`$, $`E_{yy}`$ and $`E_{xy}`$, the straight line through all the element's points over their height $`z`$ is taken by least squares:

```math
E(z) \approx \varepsilon^0 + z\,\kappa , \qquad \kappa = \frac{\sum (z - \bar z)\,E}{\sum (z - \bar z)^2} , \qquad \varepsilon^0 = \bar E - \kappa\,\bar z ,
```

with the shear doubled, as a laminate's law takes it. $`\varepsilon^0`$ and $`\kappa`$ are the strain of the middle of the plate and its curvature, one of each per element, the same two quantities our own shell hands to the laminate (Section 6). How far the element's centre strain at each height lies from its line is kept with every level, over the largest such strain of the plate: 0.0003 on the clamped plate of Section 14.10, so the strain is straight in the height as plain laminate theory takes it to be. The transverse shear strains $`E_{xz}`$ and $`E_{yz}`$ are not put on a line; each ply keeps the mean of its own points. The reduction is computed by `through_the_height`.

<!-- code: through_the_height -->

**The plies.** From $`\varepsilon^0`$ and $`\kappa`$ on, the followed plate is read exactly as our kernel's own solve is: each ply's strain at its bottom and top, turned into the ply's axes, times the ply's stiffness, and the failure criteria on that stress (Section 6, `recovery.py`). The stress so read is the ply's second Piola-Kirchhoff stress, the force on the ply's first area in the axes the ply has carried along as it turned, which is the stress a strength measured on a flat coupon is set against; it differs from the true stress by terms of the order of the strain. The section forces and moments are the laminate's $`\mathbf{A}`$, $`\mathbf{B}`$ and $`\mathbf{D}`$ on $`\varepsilon^0`$ and $`\kappa`$; the shear forces are each ply's shear stiffness times its own shear strain, summed.

**The rotations.** A shell node of CalculiX carries no rotation after the expansion. The two rotations our shell carries are taken as the slope of the deflected middle, $`\theta_x = \partial w/\partial y`$ and $`\theta_y = -\partial w/\partial x`$, from the eight-node element's own shape functions at each corner, the mean over the elements that share it. The shape function derivatives are computed by `serendipity_derivatives` and the slopes are computed by `midplane_slopes`. One level put together as a solution of our flat shell, so that everything that reads our kernel's solve reads CalculiX's, is computed by `shell_solution`.

<!-- code: serendipity_derivatives, midplane_slopes, shell_solution -->

### 14.9 The reaction at the supports

CalculiX prints as a held node's reaction the force the plate puts on it. A load put straight onto a held direction of a node never enters the plate and is not in that number: the supports of a clamped plate of 20 by 20 elements under a pressure print 96.6 % of the pressure's whole force, the missing 3.4 % being the share of the pressure that falls on the edge nodes (seen on CalculiX 2.21). An eight-node element spreads a uniform pressure $`p`$ over its area $`A`$ as

```math
f_\text{corner} = -\tfrac{1}{12}\,p\,A , \qquad f_\text{midside} = \tfrac{1}{3}\,p\,A ,
```

four of each summing to $`pA`$. The share that lands on held directions is added to the printed reaction, a midside node's reaction shared between the two corners it lies between, and the supports then carry the load applied at every level within 0.2 %. The share is taken on the shape the plate had first, which is exact for a held edge that has not moved and leaves out the turn of the pressure on an edge that is free to rotate. It is computed by `loads_on_held_nodes`.

<!-- code: loads_on_held_nodes -->

### 14.10 An answer that does not scale

Under a linear solve every stress is proportional to the load, so a ply with $`f = 1/R`$ at the loads applied reaches its limit at $`R`$ times them (Section 6). A followed plate is not proportional: a tenth more load moves it less than the tenth before, and the stretching of its middle grows with about the square of the deflection. $`R`$ is still written, as one over $`f`$ at the loads applied, and says how near the ply is; $`R`$ times the loads is no longer where the ply gives way, so no loading at first-ply failure is worked from it.

What is written instead is what the solve passed through: $`f`$ of each criterion at every level. If it reaches one before the whole load, the share of the load where it does is taken on the straight line between the two levels around it,

```math
\lambda^\ast = \lambda_i + (\lambda_{i+1} - \lambda_i)\,\frac{1 - f_i}{f_{i+1} - f_i} ,
```

from $`f = 0`$ at no load for the first level, and the two levels are named with it. If it stays below one, the plate holds at the loads applied and no load at failure is given. The crossing is computed by `crossing`. The fields the page reads, with the levels, the load against the largest displacement, $`f`$ at each level and our own kernel's linear answer on the same plate, are computed by `followed_fields`, and the two files of a run are computed by `write_followed`.

<!-- code: crossing, followed_fields, write_followed -->

**Where it is read.** $`f`$ of every level is read where the answer is read (Section 7), so the last level's $`f`$ is the answer's own. A plate with a gauge section between two held tab regions is read over the gauge section's elements, the same at every level (`followed_fields`); a load at failure there is placed on those levels, and the grip edge's own, on the whole model's levels, is reported apart as a failure index. Any other followed plate is read over the whole model, as a linear plate is (ADR-0108 amendment 6), and its first failure is marked as a linear plate's is (Section 7): a followed plate pulled in its plane and clamped along an edge that ends at a free one is answered at that corner, where the number rises as the mesh is refined (a failure index of 1.2203 on 4.2 mm elements and 1.2663 on 3.125 mm, a 25 by 250 mm strip under 20 kN), and the answer says that it depends on the mesh.

**The linear answer beside it.** Our kernel solves the same plate linear in the same run. It is not a check of the followed answer; it is the straight line the curve is drawn against, and the number that says what following the shape changed. At a thousandth of the load the two are one plate (`test_under_a_small_load_the_followed_plate_is_our_kernels_linear_plate`, an unsymmetric laminate so that bending and stretching are coupled: deflection within 2 %, moments within 4 % at the worst element of 256, the two elements being different ones).

### 14.11 When following the shape matters, and what it leaves out

Every shell result, linear or followed, states its largest displacement out of the plate's plane over the thinnest laminate's thickness. A clamped 200 mm square [45/0/-45/90]s plate of IM7/8552, 1.463 mm thick, under 0.03 MPa shows the size of the effect:

| Share of the load | Linear deflection over thickness | Followed over linear |
| --- | --- | --- |
| 10 % | 0.25 | 0.97 |
| 20 % | 0.50 | 0.90 |
| 50 % | 1.24 | 0.70 |
| 100 % | 2.48 | 0.51 |

A linear deflection of half the thickness is a tenth too large on this plate, and past it the gap widens quickly. A linear plate past a ratio of 0.5 therefore says so in its explanation and names the switch. The ratio and the mark are written into the summary by `field_data`.

One solver gives the followed answer, and the cases of Section 14.5 are deflections and bent strips: no ply stress of a followed plate has a published value behind it. A plate that is exactly flat under loads in its own plane does not buckle in this solve, there being nothing to start it leaving its plane; a buckling load is not found. The levels are a tenth of the load apart, so a failure load is placed within a tenth and then by a straight line. The share of a pressure on held nodes is taken on the first shape. No mesh study is made of a followed run. On the plate above the largest displacement is 1.855, 1.857 and 1.857 mm on 8, 16 and 32 elements a side. The largest failure index, in the element beside the clamped edge, is 0.126, 0.186 and 0.227, and at the centre 0.107, 0.110 and 0.110: a ply's stress is one value per element, the bending is steepest at the edge itself, and the element's value there climbs as the element shrinks. The further a plate deflects, the narrower the strip beside a clamp where it still bends: under fifty times the pressure the value beside the edge is 1.14, 1.78 and 2.54 on the same meshes. The deflection of a coarse plate can be relied on; the value beside a held edge cannot, and the page says so. Meshes past 10,000 elements times plies are refused. The tension coupon and the other pulled or bent coupons stay linear (Section 14.2).

## 15. A part's surfaces solved in CalculiX (`part_solve.py`)

A part read from a STEP file into a part map (ADR-0167) names its walls and their edges; a setup gives every wall a layup and puts supports on edges and loads on edges and walls. This section solves a part whose walls are drawn as surfaces at their mid-thickness (ADR-0169); a part drawn as solids is refused, solids being solved in a later slice. The setup is first checked against the map by ADR-0168's check (`part_setup.check_part_setup`), and one it does not answer ready is refused with its problems. Lengths at the boundary are millimetres, forces newtons, pressures kilopascals and angles degrees; the model is built in SI and the deck written in millimetres, newtons and megapascals.

### 15.1 The mesh

The file is read again as the map read it, and every wall's face is held to the map's area and every edge's curves to its length, so a map of another file is refused rather than guessed at. The surfaces are cut where they meet (an OpenCASCADE fragment), so a tee, a crossing or two surfaces that only touch edge to edge share their nodes along the seam and no tie is needed. Gmsh meshes quadrilaterals, the first of four ways that gives them well shaped (a minimum scaled Jacobian above 0.1) and about as many as the area holds at the size (between half and twice); they are promoted to eight-node S8R shells with straight edges, CalculiX's only composite shell (ADR-0030). The meshed, oriented model is computed by `build_model`. Without a size in the request the element size is the part's area over 2000 elements, at most a quarter of its narrowest wall, kept to two figures rounded down; it is computed by `default_element_size`. A solve held to a ceiling on its elements, as a hosted job is, makes that size larger when its count would pass the ceiling: to the smallest size of two figures, rounded up, whose count, the area over the size squared, is a tenth under it, since a mesh holds a few percent more; the narrowest wall may then have fewer than four elements across, and the result says how many, and a size that would leave it fewer than two refuses the part as too large to solve here (ADR-0169 amendment 1). It is computed by `size_within_ceiling`. A size the request gives is never changed. A solve given a ceiling on its elements, as a hosted job is (ADR-0170), refuses a part whose area over the square of the element size passes it before the part is meshed, and a mesh that holds more before CalculiX is started; the count before the mesh is computed by `expected_elements`. The ceiling is stated for laminates of 8 plies or fewer. CalculiX's memory for an element grows as $`a + b\,n + c\,n^2`$ with its $`n`$ plies (`calculix.TWIN_MEMORY_FIT`, ADR-0064 amendment 5), and over $`N`$ elements as $`N^{1+d}`$, so a part of thicker laminates takes $`N_{\max}\,(w_8 / \bar w)^{1/(1+d)}`$ elements, where $`w_8`$ is an element's weight at 8 plies and $`\bar w`$ its walls' weights averaged over their areas, or over the elements once meshed; it is computed by `most_elements_for`.

<!-- code: build_model, default_element_size, expected_elements, most_elements_for, size_within_ceiling -->

### 15.2 Plies, side A and the order of the layers

Every element's nodes are ordered so that its normal $`\mathbf{n}`$ points out of its wall's side A, the side the map names. The setup lists a wall's $`N`$ plies from side A to side B. CalculiX stacks a composite shell's layers from the element's $`-\mathbf{n}`$ face to its $`+\mathbf{n}`$ face, and the engine lists plies from its bottom face up with $`z`$ along $`\mathbf{n}`$ (ADR-0004), so both take the setup's list reversed:

```math
\text{layer } k \text{ of CalculiX} = \text{ply } k \text{ of the engine} = \text{ply } N + 1 - k \text{ of the setup}, \qquad k = 1, \dots, N ,
```

with the angles unchanged; the engine takes its list from `part_setup.engine_plies`, the function the setup's check uses. The deck, one composite section per group of elements of one orientation with its layers so listed, is computed by `write_deck`.

<!-- code: write_deck -->

Each ply material's out-of-plane constants follow ADR-0090, $`E_3 = E_2`$, $`G_{13} = G_{12}`$, $`G_{23} = E_2/3`$ and $`\nu_{13} = \nu_{23} = 0`$, except that a material of the setup's own may state $`G_{13}`$ and $`G_{23}`$, each of which then replaces the rule's (ADR-0168 amendment 3). A shell's transverse shear stiffness rests on them (Section 4), so a thick wall's deflection does too: on a simply supported square cross-ply plate ten thicknesses across, $`G_{23} = E_2/3`$ in place of a stated $`0.2\,E_2`$ makes our shell's centre deflection 13 % smaller. The pair a ply is solved with is computed by `out_of_plane`.

<!-- code: out_of_plane -->

### 15.3 The fibre directions

A region states a 0 degree direction $`\mathbf{z}_0`$ in global axes. On an element of normal $`\mathbf{n}`$ it is projected onto the element's plane, and a ply at $`\theta`$ turns from it about $`\mathbf{n}`$:

```math
\mathbf{e}_0 = \frac{\mathbf{z}_0 - (\mathbf{z}_0 \cdot \mathbf{n})\,\mathbf{n}}{\lVert \mathbf{z}_0 - (\mathbf{z}_0 \cdot \mathbf{n})\,\mathbf{n} \rVert} , \qquad \mathbf{e}_1 = \cos\theta\,\mathbf{e}_0 + \sin\theta\,(\mathbf{n} \times \mathbf{e}_0) , \qquad \mathbf{e}_2 = \mathbf{n} \times \mathbf{e}_1 .
```

A wall where $`|\mathbf{z}_0 \cdot \mathbf{n}| > \cos 10^\circ`$ at any element is refused by name: there the projection is too short to give a direction. Elements of one region whose normals agree within 1 degree share one orientation, the projection on the first of them, as the wing's curved skins do (Section 10), so a fibre lies within a degree of where the rule puts it. The groups are computed by `orientation_groups`.

<!-- code: orientation_groups -->

### 15.4 Supports and loads

A clamped edge holds its nodes' three translations and three rotations, a pinned edge the three translations. A held edge holds only the freedoms it names, of $`u_x, u_y, u_z`$ and the rotations $`\theta_x, \theta_y, \theta_z`$ about the part's axes: a roller under a panel holds $`u_z`$ alone, and leaves the panel free to slide and turn in its plane. A symmetry plane whose normal is the axis $`i`$ holds the translation along $`i`$ and the rotations about the other two axes, $`u_i = \theta_j = \theta_k = 0`$, since a mirror image's mid-surface cannot cross the plane and its slope across the plane is zero there: a quarter of a plate, its two cut edges held so, deflects as the whole plate does (ADR-0193). A simply supported edge holds, at each node, the displacement along the wall's normal $`\mathbf{n}`$ and along the edge's tangent $`\mathbf{t}`$, and the rotation about the wall's in-plane normal to the edge, $`\mathbf{t} \times \mathbf{n}`$: every point through the laminate's thickness keeps its place along the edge and out of the plane, while the edge turns about its own line and slides across it in the wall's plane. These are the edges of Navier's plate in first-order theory, $`v_0 = w_0 = \phi_y = 0`$ and $`N_x = M_x = 0`$ on $`x = 0, a`$ (Reddy, *Mechanics of Laminated Composite Plates and Shells*, 2nd ed., Section 7.3), and the shell's reading of a solid plate whose edge faces are held along the edge and out of the plane through the whole thickness. The tangent at a node is the quadratic edge segment's own derivative there, averaged over the segments that meet at it, made square to $`\mathbf{n}`$, the mean of the wall's element normals at the node. A node on several supports' edges is held in every direction any of them holds: the held displacements' and rotations' directions are each spanned by an orthonormal basis, and the node is held along axes whose first ones span them, the part's own where each held direction lies along one of its axes, so that a node is held in every freedom any of its supports names, whatever their kinds (a roller that stops one displacement, a pinned edge that meets a symmetry plane). Held in two directions, the free one comes first, so the freedoms are the second and third displacements and the first rotation; in three, the held rotations' directions come first. The freedoms a support names, the held directions and the hold are computed by `held_freedoms`, `held_directions` and `node_hold`. A support may also move its edges: each translation it holds is set to the value it states, $`u_i = \bar{u}_i`$, in place of zero, as a displacement boundary condition does, and with no load stated that move is the part's load (ADR-0193 amendment 2). The values are written to the solver after the held zeros, so they replace them on that support's own nodes; they are computed by `moved_lines`.

CalculiX holds a node's freedom in the part's own axes at the node's place on the mid-surface, but a freedom in a node's own axes (a `*TRANSFORM`, or an equation) at the mean of the two faces of the brick it expands the shell into, leaving the brick's middle free to move through the thickness. On an IM7/8552 [0/90/0/90]s square plate under a uniform pressure, simply supported and drawn turned in space, this added 15 % to the centre's deflection at a span of four thicknesses, 1.1 % at ten, 0.09 % at twenty and 0.002 % at fifty, against the same plate drawn along the axes (16 by 16 elements, CalculiX 2.21); drawn along the axes with a transform it equals itself turned to the digit, so the transform holds the right directions and turning. An edge held in its own axes is therefore said in the answer, and the check fails where the wall's laminate is thicker than a tenth of that edge's length. Such a transform turns the node's loads with its supports, so a force $`\mathbf{F}`$ or a couple at a node held along the axes $`\mathbf{a}_1, \mathbf{a}_2, \mathbf{a}_3`$ is written as its components $`F_i = \mathbf{a}_i \cdot \mathbf{F}`$; they are computed by `loads_as_read` (ADR-0169 amendment 24). A support puts no force along a direction it leaves free, so the size of a reaction $`\mathbf{R}`$ along its node's free directions, $`\big(\sum_i (\mathbf{a}_i \cdot \mathbf{R})^2\big)^{1/2}`$ over the free $`i`$, is a load that acted otherwise than stated. A couple is counted only at a node a load put a couple on: at a node two walls share, CalculiX reads the turnings along the part's axes even where the node has its own, so the support itself puts a couple about the free direction there. Where these sizes over the supports' nodes add up to more than $`10^{-4}`$ of the forces added up, the answer's balance fails. They are computed by `along_free` (ADR-0169 amendment 25).

A simple support free in the wall's plane (ADR-0169 amendment 18) holds, at each node, the displacement along $`\mathbf{n}`$ and the rotation about $`\mathbf{t} \times \mathbf{n}`$, and leaves free both displacements in the wall's plane, the rotation about the edge and the drilling rotation: on an edge along $`y`$ of a wall lying in $`x`$ and $`y`$, $`w_0 = \theta_x = 0`$, which with $`M_x = N_x = N_{xy} = 0`$ is the edge of a plate's buckling charts, free to draw in and to widen as it is squeezed. Holding $`w_0`$ alone leaves $`\theta_x`$ free; in first-order theory that edge is softer, and a square plate squeezed along $`x`$ reads its buckling load 0.6 % low at a width of 100 thicknesses and 1.7 % low at 50, falling only slowly as the mesh is refined, where the edge held in $`\theta_x`$ too settles within 0.2 %. Held alone, it is held along the part's axes where $`\mathbf{n}`$ and $`\mathbf{t} \times \mathbf{n}`$ lie along them, the first displacement and the second or third rotation; otherwise in the node's own axes $`(\mathbf{n}, \mathbf{r}, \mathbf{n} \times \mathbf{r})`$ with $`\mathbf{r}`$ the held rotation's direction, the first displacement and the second rotation. A rotation lies across $`\mathbf{n}`$ where $`|\mathbf{r} \cdot \mathbf{n}| < 10^{-4}`$. On a curved wall the rotation it holds couples with the slide along an edge the wall curves along ($`\theta_s - v/R`$ in a cylinder's first-order theory), so the edge cannot slide: the setup refuses it there, and a curved panel's edge is simply supported. CalculiX holds one displacement in a node's own axes at its brick's faces, where the edge then takes load in the wall's plane (a square panel turned in space and squeezed put 12 % of its supports' force on the holds of the whole part, and failed its equilibrium), so a part held so in a node's own axes is answered by our own shell (Section 19), which holds a node in its own axes. Whether a part has such a hold is computed by `one_held_own`.

<!-- code: held_freedoms, held_directions, node_hold, moved_lines, loads_as_read, along_free, one_held_own -->

An edge force $`\mathbf{F}`$ is spread evenly over the listed edges' total length $`L`$: an element edge of length $`\ell`$ between its corner nodes $`a`$, $`b`$ and its middle node $`m`$ gets the consistent forces of a uniform line load,

```math
\mathbf{f}_a = \mathbf{f}_b = \tfrac{1}{6}\,\frac{\ell}{L}\,\mathbf{F} , \qquad \mathbf{f}_m = \tfrac{4}{6}\,\frac{\ell}{L}\,\mathbf{F} .
```

A pressure $`p`$ on side A pushes toward side B, along $`-\mathbf{n}`$, and one on side B along $`+\mathbf{n}`$. Its nodal forces are the integral of each shape function times the pressure over the element's mid-surface, by three by three Gauss points, $`\mathbf{f}_a = \int N_a\, (\mp p)\, \mathbf{n}\, dA`$. Every load goes to CalculiX as these nodal forces (`*CLOAD`), so the load it solves is the load the answer states and the reactions balance it (Section 15.6). CalculiX's own shell pressure (`*DLOAD` P) did not: on the product's example wing, whose lower skin carries 0.5 kPa, 422.75 N over its mid-surface, it put on 422.40 N, and the supports balanced the stated load only to 1.3e-5 of the forces added up (ADR-0169). The nodal forces of every load, a pressure's among them, are computed by `applied_forces` and `consistent_pressure`.

A pressure may instead be shaped as a sine: its value $`p_0`$ at the middle of the walls it presses, falling as a double half-sine to nothing on their sides,

```math
p = p_0 \sin(\pi s) \sin(\pi t) , \qquad s = \frac{(\mathbf{x} - \mathbf{x}_0) \cdot \mathbf{e}_1}{\ell_1} , \quad t = \frac{(\mathbf{x} - \mathbf{x}_0) \cdot \mathbf{e}_2}{\ell_2} ,
```

with $`\mathbf{e}_1`$ the first wall's length (the map's `along`), $`\mathbf{e}_2 = \mathbf{n} \times \mathbf{e}_1`$, and $`\mathbf{x}_0`$, $`\ell_1`$, $`\ell_2`$ the corner and the sides of the walls' extent along them, measured on their nodes. Its walls are flat and lie in one plane, as a plate's load does; the pressure is taken at each of the element's Gauss points, so the sine is resolved within each element. On a rectangle it adds up to $`4 p_0 \ell_1 \ell_2 / \pi^2`$. Computed by `sine_shape`.

<!-- code: applied_forces, consistent_pressure, sine_shape -->

An acceleration $`\mathbf{a}`$ of the part's own mass, gravity among them, loads each element of its walls by a force per area of mid-surface, its region's mass per area times the acceleration, $`\mathbf{t} = \big(\sum_k \rho_k t_k\big)\,\mathbf{a}`$ over the plies' densities $`\rho_k`$ and thicknesses $`t_k`$ (ADR-0193 amendment 1). Its nodal forces are $`\mathbf{f}_a = \int N_a\, \mathbf{t}\, dA`$ by the same Gauss points, so on a flat wall square to the acceleration they are the forces of a pressure $`\sum_k \rho_k t_k\,|\mathbf{a}|`$, and in all they are the walls' mass times $`\mathbf{a}`$. The load needs every ply's density, from the library or the setup. The load per area and its nodal forces are computed by `acceleration_traction` and `consistent_traction`.

<!-- code: acceleration_traction, consistent_traction -->

An edge moment $`\mathbf{M}`$, a couple in the part's axes, is spread over its edges' length as an edge force is, onto the nodes' rotations: $`\mathbf{m}_a = \mathbf{m}_b = \tfrac{1}{6}\,\frac{\ell}{L}\,\mathbf{M}`$ and $`\mathbf{m}_m = \tfrac{4}{6}\,\frac{\ell}{L}\,\mathbf{M}`$ (ADR-0193 amendment 3). It adds no force, and its moment is the same about any point, so the supports' moments balance the loads' moments with it added. A cantilever strip bent by a moment on its tip bends into a circle of curvature $`d_{11} M / b`$ over its width $`b`$.

A point force $`\mathbf{F}`$ at a point $`\mathbf{p}`$ of a wall goes on the element of that wall whose mid-surface comes nearest the point. Its place $`(\xi, \eta)`$ in the element is found by Gauss-Newton steps on the element's map, kept within $`[-1, 1]^2`$,

```math
\mathbf{x}(\xi, \eta) = \sum_{a=1}^{8} N_a(\xi, \eta)\, \mathbf{X}_a , \qquad \begin{pmatrix} \Delta\xi \\ \Delta\eta \end{pmatrix} = \arg\min \left\lVert \mathbf{J} \begin{pmatrix} \Delta\xi \\ \Delta\eta \end{pmatrix} - \big(\mathbf{p} - \mathbf{x}(\xi, \eta)\big) \right\rVert , \qquad \mathbf{J} = \left[ \frac{\partial \mathbf{x}}{\partial \xi} \;\; \frac{\partial \mathbf{x}}{\partial \eta} \right] ,
```

and each of its eight nodes gets $`\mathbf{f}_a = N_a(\xi, \eta)\,\mathbf{F}`$. Since $`\sum_a N_a = 1`$ and $`\sum_a N_a \mathbf{X}_a = \mathbf{x}(\xi, \eta)`$, the forces add up to $`\mathbf{F}`$ and their moment about any point is $`\mathbf{x} \times \mathbf{F}`$, the force's at its place. The point must lie within half the wall's laminate thickness and a tenth of the element size of $`\mathbf{x}(\xi, \eta)`$, or the solve is refused before it runs: a point on the laminate's face is half its thickness off the mid-surface, and a curved wall's straight-edged element stands up to $`h^2 / 8R`$ off the surface drawn, under $`h/10`$ where $`R \ge 1.25\,h`$. A probe, a point where the displacement is read, is placed the same way, and its displacement is $`\mathbf{u} = \sum_a N_a(\xi, \eta)\, \mathbf{u}_a`$ from its element's nodes. The places are computed by `place_on_wall` and `probe_places`.

<!-- code: place_on_wall, probe_places -->

### 15.5 The stress on a ply's faces, and its strength ratio

CalculiX prints each layer's stress at two levels, $`\zeta = \mp 1/\sqrt{3}`$ of the layer's half-thickness from its middle, under each of four in-plane points, in global axes (no COORD and no local axes, which stop CalculiX 2.21 on 14 layers or more, ADR-0030 amendment 9). The stress varies linearly through a layer, so the two levels give each face exactly:

```math
\boldsymbol{\sigma}_\text{bottom, top} = \frac{\boldsymbol{\sigma}_- + \boldsymbol{\sigma}_+}{2} \mp \frac{\sqrt{3}}{2}\,(\boldsymbol{\sigma}_+ - \boldsymbol{\sigma}_-) .
```

Each face's stress is turned into the ply's axes, $`\sigma_1 = \mathbf{e}_1 \cdot \boldsymbol{\sigma}\,\mathbf{e}_1`$, $`\sigma_2 = \mathbf{e}_2 \cdot \boldsymbol{\sigma}\,\mathbf{e}_2`$, $`\tau_{12} = \mathbf{e}_1 \cdot \boldsymbol{\sigma}\,\mathbf{e}_2`$, and its strength ratio $`R`$ is the engine's (`failure.scaled_strength_ratios`, Section 7): the factor on every load at which the criterion is reached, 1 at first-ply failure. A ply is checked at its faces, where the engine's laminate check reads it; the two levels lie 21 % of a ply's thickness inside them, so in bending a ratio read there, as the wing reads its own (Section 10), would miss part of the outer face's stress. Each wall's governing point is its lowest $`R`$ (`lowest_strength_ratio`), stated with its ply counted from side A, the ply's angle, its place and its mode. The faces and the answer are computed by `ply_faces` and `read_answer`.

<!-- code: ply_faces, read_answer -->

A probe reads the laminate through its thickness at its place (ADR-0198). Its element's four in-plane points lie at $`\xi, \eta = \pm 1/\sqrt{3}`$ on both shells, so every ply face's stress at the probe's place is the bilinear field through them,

```math
\boldsymbol{\sigma}(\xi, \eta) = \sum_{p=1}^{4} \tfrac{1}{4}\,(1 + s_p \sqrt{3}\,\xi)(1 + t_p \sqrt{3}\,\eta)\,\boldsymbol{\sigma}_p ,
```

$`s_p, t_p = \pm 1`$ the point's signs: the value at a point where the probe stands on one, and exact on a stress that varies linearly across the element. The strength ratio there is the criterion's on that stress, never a blend of the points' ratios. The laminate's force and moment per width follow from the faces, each face's stress turned from its ply's fibre axes into the wall's 0 and 90 degree directions, the stress linear through a ply between its faces at $`z_b`$ and $`z_t`$, $`t = z_t - z_b`$:

```math
\mathbf{N} = \sum_k t_k\,\frac{\boldsymbol{\sigma}_b + \boldsymbol{\sigma}_t}{2}, \qquad
\mathbf{M} = \sum_k \frac{t_k}{6}\left[\boldsymbol{\sigma}_b (2 z_b + z_t) + \boldsymbol{\sigma}_t (z_b + 2 z_t)\right] .
```

A cantilever strip under a force on its tip reads $`M_x = F(L - x)/b`$ at the probe and every ply's stress as laminate theory gives it under that moment, on both shells; probes across the skin panel's middle sum to its pull within 1 % (`test_part_probes.py`). The reading is computed by `probe_reading`.

<!-- code: probe_reading -->

A probe may name heights through the thickness (ADR-0198 amendment 4), each a share of the thickness $`s \in [-\tfrac12, \tfrac12]`$ or a length, out of side A from the middle. Inside ply $`k`$, between its faces at $`z_b`$ and $`z_t`$, the in-plane stress of a shell is linear in $`z`$, so it is read as $`\boldsymbol{\sigma}(z) = (1-t)\,\boldsymbol{\sigma}_b + t\,\boldsymbol{\sigma}_t`$ with $`t = (z - z_b)/(z_t - z_b)`$, in the fibre axes and, turned by $`T(-\theta)`$, in the wall's 0 and 90 degree directions; on an interface both plies are given, the in-plane stress jumping between them. On our shell the transverse shear there follows from the element's shear forces $`Q_x, Q_y`$ at its middle by the plies' equilibrium in cylindrical bending (Section 8.6, `shear_through_thickness`): $`\boldsymbol{\tau}(z) = -\left[\int_{-h/2}^{z} \bar{\mathbf{Q}}(\zeta)\,(\mathbf{b} + \zeta\,\mathbf{d})\,d\zeta\right] \mathbf{Q}`$, zero on both free faces and the same on both sides of an interface. A cantilever strip of eight cross plies reads, at seventeen heights two to a ply, a shear whose integral through the thickness is the tip force over the width within 2 %, and at its middle the value of the integral over the lower half worked by hand. The heights are computed by `_at_height`.

<!-- code: _at_height -->

A path (ADR-0198 amendment 1) is a straight line on a wall read the same way at $`n`$ points evenly spaced along it, $`\mathbf{x}_k = \mathbf{a} + \tfrac{k}{n-1}(\mathbf{b} - \mathbf{a})`$, each placed as a probe is. A point no element of the wall comes within a probe's reach of, in a hole or past an edge, is read as off the wall. Along a cantilever under a tip force its moment per width falls as $`F(L - x)/b`$ and its deflection follows $`F x^2 (3L - x)/6EI`$ (`test_part_paths.py`). The points and what they read are computed by `path_places` and `path_reading`.

<!-- code: path_places, path_reading -->

Each wall's answer also names its places of low ratio and how much of it is highly stressed (ADR-0198 amendment 2): its lowest, then the lowest of its elements' own lowest ratios (every ply face under their four points) at least three element sizes from every place already named, up to five; and the share of its area, each element's $`A_e = \tfrac{1}{2}\lVert (\mathbf{x}_3 - \mathbf{x}_1) \times (\mathbf{x}_4 - \mathbf{x}_2) \rVert`$, whose lowest ratio is below 1, 1.5, 2 and 3, and within 1.1, 1.5 and 2 times the wall's lowest. A small share within 1.5 times its lowest marks a local peak, a hole's or a corner's; a large one a broadly stressed wall (`test_part_hot_spots.py`). They are computed by `wall_hot_spots`.

<!-- code: wall_hot_spots -->

Each wall's answer also gives its largest ply stresses and the face at its lowest ratio, and the part's the loads at first ply failure (ADR-0198 amendment 3), what an analyst reads off envelope plots of $`\sigma_1`$, $`\sigma_2`$ and $`\tau_{12}`$ and a probe at the critical point. Over every ply face the wall reads (under its elements' points, and at its holes' and free edges' own corners), `largest_stress` names the largest $`\sigma_1 > 0`$ and $`\sigma_1 < 0`$, $`\sigma_2 > 0`$ and $`\sigma_2 < 0`$, and the largest $`|\tau_{12}|`$ with its sign, each with its ply, face, place and hole; a stress under $`10^{-6}`$ of the wall's largest is the solve's rounding and names none. A face within 1.5 element sizes of a point force, an end of the held edges (all supports' edges taken together, a symmetry plane's own ends none) or a joint at an angle has no finite value in the model, so its `value_known` is false: there the number is the mesh's, and grows as it is refined. A face lies toward side A when it is the higher of its ply's two faces along the normal out of side A. `lowest_face` is the face at the wall's lowest ratio, with its height and $`[\sigma_1, \sigma_2, \tau_{12}]`$. A linear static answer scales with its loads, so with $`R`$ the part's lowest ratio, every load and every support's movement times $`R`$ is the load at which its first ply reaches its criterion, `first_ply_failure`; it is the onset of damage, not the part's failure, and a frequencies or buckling answer has none. A strip pulled by its end and free to narrow reads laminate theory's plies' stresses and lowest ratio to $`10^{-3}`$ on both shells, and the failing face times $`R`$ reaches $`F_{2t}`$ to $`10^{-4}`$ (`test_part_wall_stresses.py`). Tsai-Wu takes the setup's interaction term $`f_{12}^* = f_{12} / \sqrt{f_{11} f_{22}}`$, strictly between $`-1`$ and $`1`$. They are computed by `wall_stresses`, `singular_places` and `first_ply_failure`.

<!-- code: wall_stresses, singular_places, first_ply_failure -->

### 15.6 The supports' reactions

CalculiX expands each S8R shell into a twenty-node brick through the laminate's thickness along each node's normal (the mean of the elements' normals at the node; elements whose normals differ by 20 degrees or more get their own, a knot), holds a clamped node's turning through the brick's nodes above and below it, and prints no reaction moment for a composite shell's node. The forces each element puts on the brick nodes at a support are therefore worked out from its printed stresses, by the brick's own reduced integration, two by two points in the plane and two through each layer:

```math
\mathbf{f}_a = \sum_\text{points} w\,\det\mathbf{J}\;\boldsymbol{\sigma}\,\nabla N_a ,
```

with $`N_a`$ the brick's shape functions and $`w`$ the point's weight. A held node's reaction is the sum of $`\mathbf{f}_a`$ over its brick nodes less the loads put straight onto it, which never pass through the elements; its share of the support's moment adds $`\sum (\mathbf{X}_a - \mathbf{x}) \times \mathbf{f}_a`$ about the node. Each support states its force and its moment about the length-weighted middle of its edges. On a flat edge, and on a pinned one, these forces agree with CalculiX's printed reactions to a part in a million or better. On a clamped curved edge they do not: CalculiX's printed reactions there miss the loads (a clamped tube 40 mm across, its free end pushed sideways: by 3 %, 1.6 % and 0.9 % of the load on 10, 5 and 2.5 mm elements), while these forces balance them to a part in a hundred million, so these are stated and the difference is reported as a check. The node normals, the brick forces and the reactions with their checks are computed by `node_normals`, `expanded_node_forces` and `support_reactions`.

<!-- code: node_normals, expanded_node_forces, support_reactions -->

### 15.7 A sheet loaded in its plane

A part is a sheet loaded in its plane when every element's normal lies along one axis of the drawing and every node in one plane across it, every load is an edge force or a point force in that plane (its part across it at most $`10^{-9}`$ of it; a pressure pushes across), and every region's plies read the same from either side about the middle, in material, angle and thickness, so $`\mathbf{B} = 0`$ and nothing in it bends; this is checked by `membrane_axis` (ADR-0169 amendment 5). Under in-plane forces alone such a laminate has no curvature, and laminate theory gives every ply the mid-surface strain $`\boldsymbol{\varepsilon}^0`$. The sheet is then solved as one plane-stress layer of the region's thickness $`t`$ whose stiffness is the laminate's in-plane stiffness over its thickness, in the region's 0 degree axes:

```math
\mathbf{Q}^\text{layer} = \frac{\mathbf{A}}{t} , \qquad \boldsymbol{\sigma} = \mathbf{Q}^\text{layer}\,\boldsymbol{\varepsilon}^0 , \qquad \boldsymbol{\varepsilon}^0 = \left(\mathbf{Q}^\text{layer}\right)^{-1} \boldsymbol{\sigma} ,
```

with $`A_{16}`$ and $`A_{26}`$ whole, so an unbalanced laminate stretches and shears together as it does by laminate theory. $`\mathbf{Q}^\text{layer}`$ is computed by `plane_stiffness`. The deck turns the drawing's axes so the sheet lies in CalculiX's $`x`$-$`y`$ plane and writes eight-node plane-stress elements (CPS8R) with an anisotropic material of $`\mathbf{Q}^\text{layer}`$ and each group's orientation as the shell deck's (Section 15.3); supports hold the two movements in the plane, and the loads are the same nodal forces (Section 15.4). It is computed by `write_plane_deck`. CalculiX prints the layer's stress at two levels under each of the four in-plane points, which are the same; their mean, turned into the region's axes, gives $`\boldsymbol{\varepsilon}^0`$, and each ply's stress on its faces is the engine's laminate theory on that strain with no curvature (`response.ply_surface_arrays`). The faces are computed by `plane_faces`. Walls in one plane with layups or thicknesses of their own are each their own layer, joined where they meet: what crosses the join is the force per length $`t\,\boldsymbol{\sigma}`$, the laminate's $`\mathbf{N}`$. The supports' reactions are the elements' forces at the held nodes, $`\mathbf{f}_a = \sum_\text{points} w\,t\,\det\mathbf{J}\;\boldsymbol{\sigma}\,\nabla N_a`$ over the two by two in-plane points, less the loads put straight on them, compared with CalculiX's printed reactions as in Section 15.6; they are computed by `plane_node_forces`. A fifth check states the largest movement across the plane over the largest in it; the plane elements have no movement across the plane, so it is zero by construction and only guards the axes' turning: the guard is the rule. It is computed by `plane_check`. A part that is not such a sheet, an unsymmetric laminate pulled or any sheet under a pressure among them, is solved as shells.

<!-- code: membrane_axis, plane_stiffness, write_plane_deck, plane_faces, plane_node_forces, plane_check -->

The shells are not used for such a sheet because CalculiX expands an S8R shell into one twenty-node brick through the laminate's thickness, quadratic through it: at a free edge, a hole's among them, a wall with plies other than 0 and 90 degrees lets those plies move against each other through the thickness, and each ply's stress there departs from laminate theory by a tenth or more, more as the elements shrink (ADR-0169 amendment 5). A real angle-ply laminate does have a free-edge effect within about one thickness of the edge, so laminate theory is not the physical truth there either; one brick through the laminate does not resolve it, so its answer is neither. The claim here is only that the layer reads laminate theory, which is what the part flow states it solves.

### 15.8 The elements round a hole, and the stress at its edge

Every hole is meshed with elements along its edge of $`h_\text{hole} = \pi d / 64`$ for a hole of narrowest span $`d`$ (`ROUND_A_HOLE`, 64 round a round hole, the rule of Section 15.9), computed by `ring_edge`, and the elements grow from there by a tenth of their distance $`r`$ from the hole to the solve's size $`h_0`$, $`h(r) = \min(h_\text{hole} + 0.1\,r,\; h_0)`$ (Gmsh distance and threshold fields), the distance measured to at least four points an element along the hole's edge, so the size between them is the ring's own. Next to the hole its first elements lie in layers of quadrilaterals along its edge, the first as deep as the edge's elements are long and each 1.1 times as deep as the last, as far as the grading would reach and six at most (Gmsh's boundary layer), as the coupon's rows round its hole are laid; how many is computed by `ring_layers`. A ring laid freely put the quadrilaterals at a hole differently on each mesh, and the stress read at its edge moved by up to half a percent from one count round it to the next, either way; in layers each finer ring is laid as the last and the series moves one way (ADR-0169 amendment 6). Where the mesher cannot lay the layers well, the ring is laid freely. The elements this adds are counted before the mesh, for the ceiling (ADR-0170), by integrating $`1/h^2`$ over the graded band, a band of the hole's perimeter $`P`$ and width $`w = (h_0 - h_\text{hole})/g`$ with $`g = 0.1`$:

```math
n_\text{ring} \approx \frac{1}{g}\left[\left(P - \frac{2\pi h_\text{hole}}{g}\right)\left(\frac{1}{h_\text{hole}} - \frac{1}{h_0}\right) + \frac{2\pi}{g}\,\ln\frac{h_0}{h_\text{hole}}\right] - \frac{P\,w + \pi w^2}{h_0^2} ,
```

computed by `ring_elements`. The stress beside a hole is highest at its edge and falls fast away from it, and the in-plane points lie a fifth of an element inside; so each ply face's stress is also taken to the corners of the elements that lie on a hole, by the bilinear fit through its four points, $`\boldsymbol{\sigma}_c = \sum_p T_{cp}\,\boldsymbol{\sigma}_p`$, where $`T`$ evaluates at the corners $`(\pm 1, \pm 1)`$ the bilinear function through the points at $`(\pm 1/\sqrt{3}, \pm 1/\sqrt{3})`$, and the values of the elements that share a corner are averaged, as a solver's nodal stress is. An element with a node a support holds or a load acts on is not read so, since there the stress grows as the mesh is refined. A wall's lowest strength ratio is the least of the points' and the hole edges', and the answer names the hole when it is the edge's. It is computed by `hole_edge_faces`. The coupon's own kernel reads a free edge to the same end another way (ADR-0085 amendment 2): it carries the strain from the centroids of three elements in the column behind each free side, by a quadratic; its O-grid has such columns and one point to an element, while the part's free mesh has no columns and CalculiX gives four points in each element. On a quasi-isotropic plate 1500 by 250 mm with a 10 mm hole, pulled, the edge read −0.28, −0.07, −0.03 and −0.03 % from Kirsch's closed form by laminate theory, with the isotropic finite-width factor, at 64, 128, 256 and 512 elements round the hole in layers, and the points 2.2, 1.1, 0.57 and 0.28 % above it (`fea/tests/test_part_solve.py`).

<!-- code: ring_edge, ring_layers, ring_elements, hole_edge_faces -->

### 15.9 What it leaves out

Solid walls, sandwich cores and laminates offset from the drawn surface are refused or not yet offered. The solve is linear and static: no large displacement (Section 14), no buckling, no temperature, no contact. No mesh study is made but round the holes of a flat sheet (Section 15.10); the size and where it came from are stated. Away from its holes the mesh is one size everywhere, so a tight curve or a narrow wall gets the solve's element however small it is; the answer's last check (`small_features`, ADR-0169 amendment 3) names each one whose elements are too few to trust the stress beside it, by rules on the mesh alone: at least 64 elements round a round hole (the fewest the open-hole coupon's own mesh study measured to read the peak beside a hole within 1 % of the far-field stress, ADR-0030 amendment 10), an element no longer along any other hole's edge than a round hole of its narrowest span takes, no element spanning more than 360/32 degrees of a curved wall's turn at its tightest radius, and at least 2 elements across every wall, at its narrowest and where its lowest strength ratio lies (Section 20.7); and it names the walls whose strength ratio can then read high. A ply's strength ratio is read at the in-plane integration points, a little inside an element's edges, so beside a clamped edge it is read about a fifth of an element from the edge; only at a hole's edge is it also taken to the edge (Section 15.8).

### 15.10 The rings round a flat sheet's holes refined until its answer settles

How closely 64 elements round a hole read the stress beside it depends on how sharply the laminate's stress peaks there, and no one count is right for every laminate (ADR-0169 amendment 6). The peak over the far stress of a laminate pulled along its axis $`x`$ is Lekhnitskii's for an infinite plate of its in-plane moduli, $`1 + \sqrt{2(\sqrt{E_x/E_y} - \nu_{xy}) + E_x/G_{xy}}`$ (Section 7): 3 for a laminate stiff alike every way in its plane, 5.458 for [0/90]2s of IM7/8552 along a fibre. A wall's load beside a hole has no one direction known ahead, so a laminate's peak is the largest over pulls along every direction in its plane, a degree apart, the laminate turned to each; for a laminate not orthotropic in the turned axes the formula is an approximation. It is computed by `laminate_peak`. 64 elements round a hole in layers are measured to read the lowest ratio beside it within 1 % of a refined mesh up to a peak of 4.2655 (`PEAK_MEASURED`, a laminate of our own at its sharpest; ADR-0169 amendment 6). On one mesh, a wall with a hole whose laminate peaks past it, or a mesh with another count round its holes, is not known from that mesh, since a peak read low reads a ratio high, unless a ply fails all the same; this is checked by `hole_peaks`.

A part solved as one layer in its plane (Section 15.7) whose walls with a hole have a strength ratio is not left at one mesh. It is solved with 64 elements round every hole, then 1.5 times as many, and so on, the element size elsewhere kept as the first solve's. Where the setup refines a hole (`refine`) past 64 round, the series starts at the count the first mesh has round its holes, the largest over them: the stated size holds a ring until the study's own is finer, so a series begun at 64 would mesh its first counts alike and read them as an answer that does not move one way (ADR-0169 amendment 11); the check gives the counts meshed. The answer refined is $`a`$, the lowest strength ratio of the walls with a hole, the number the answer states. From the last three, the error left in the last is estimated by the coupon's rule (Section 6.4, `estimate` and `order_and_safety`), with $`h`$ the edge's element, $`\pi d / n`$ at $`n`$ round: the formal order is 2 here as there, eight-node elements' stress at their points and carried to their corners closing at second order as they shrink. The answer has settled when the three move one way and the estimate is under 0.5 %. A series that turns twice in a row, four solves each moving the other way from the last, stops and is not known from this mesh: it moves within the mesh's own noise, and its spread is stated (`SWINGS`, fixed before the study's evidence was measured with it); this is checked by `swinging`. A series not settled in six meshes, 64 to 486 round (`MOST_MESHES`), stops there and is not known from this mesh: a cost limit, set after the amendment's sixteen studies were seen, of which every one that settled did so within five; it can only end in not known, never in a false settled, so it is no evidence of accuracy. Where the next count would pass the solve's ceiling, the three that end at the largest count that fits are solved, a mesh's elements estimated before it is made (Section 15.1) times the most the meshes so far held over their estimates, and a mesh that passes the ceiling though its estimate fitted ends the series below it. A series that has not settled when the ceiling stops it, or a part that cannot be meshed finer, is not known from this mesh, and its series is shown, never its last value as the answer; a ply that fails at every finer mesh lower fails all the same. The answer is the last solve's, with the series, the estimate and whether it settled in its check `stress at holes`. The study is computed by `settle`, in `part_hole_study`. A part with a hole answered by our shell is refined the same way (Section 20.9, ADR-0182 amendment 8), its hole's edge read from the sides along it, whose stretch closes at second order too.

A part solved as shells keeps its one mesh: elements much smaller than the laminate's thickness change what its expanded shells read (Section 15.7), so its series would not settle on laminate theory's answer.

The mesher smooths a ring laid in layers in an order that changes from run to run, so a repeat of a solve can be another mesh and its answer about a part in 100,000 apart; unsmoothed the ring repeats to the bit but its meshes are rougher, and more series swing. Only a part whose plies are followed to failure is meshed the same at every run (ADR-0205 amendment 14, Section 19.14). The answer names the mesh it came from by the first 16 hex digits of the SHA-256 of its nodes' coordinates and its elements' nodes, computed by `mesh_digest`.

<!-- code: laminate_peak, hole_peaks, swinging, mesh_digest -->

### 15.11 A wall solved as shells with plies at an angle, beside its holes and free edges

A part that CalculiX answers (a part with a hole, Section 20.8) and that is not a sheet loaded in its plane (Section 15.7) is solved as CalculiX's shells: a flat sheet with a hole under a pressure, a curved wall with a hole and an unsymmetric laminate among them. Our own shell, which answers a part with no hole, stresses each ply by laminate theory from the point's strain and curvature (Section 20), so its plies do not move against each other and its answer carries no such sentence. In CalculiX's shells each wall is one brick through the laminate's thickness, and beside a free edge, a hole's among them, a wall with plies at angles other than 0 and 90 degrees lets those plies move against each other through the thickness, so each ply's stress there departs from laminate theory, by a tenth or more on the parts measured and more as the elements shrink (ADR-0169 amendments 5 and 7). A real angle-ply laminate has a free-edge effect of its own within about one thickness of the edge, which laminate theory leaves out; one brick through the laminate does not resolve it, so the shells' answer there is neither laminate theory's nor the physical one, and only its departure from laminate theory, what the part flow states it solves, is claimed. The answer names each such wall: one whose laminate has a ply at other than 0 and 90 degrees (beyond $`10^{-6}`$ degrees, `SQUARE_PLY_DEG`), with a hole, or with an edge that meets no other wall and that no support holds; and it says that beside them each ply's stress can differ from laminate theory by a tenth or more. It names no direction, since the parts measured are no proof of a side, and leaves the verdict as it is. A laminate of 0 and 90 degree plies alone is not named: at the 64 elements round a hole the shells are solved with, the skin panel's [0/90/0/90]s, pulled, read 1.6 % from the layer, against 11.7 to 16.1 % for the laminates with plies at an angle; it departs too on finer meshes, 6.0 % at 256 round, which the shells are not solved with. It is computed by `edge_plies`.

<!-- code: edge_plies -->

### 15.12 A wall solved as solid layers (`part_solid.py`, ADR-0201)

A shell takes the stress through the thickness to be nil, and its transverse shear to be of a set shape, which lets one element span the whole laminate. A thick laminate, a short span, and the stresses the plies pass between them (the interlaminar shear tau_xz, tau_yz and the peel sigma_zz, where delamination starts) need the wall built as a solid: each ply its own layer of twenty-node bricks (C3D20R) stacked along the normal, as an analyst models it with C3D20R in Abaqus or SOLID186 layered in Ansys. A setup asks for it with `"elements": "solid"`.

Each eight-node quadrilateral of the shell mesh becomes n bricks for its n plies. Its in-plane nodes are copied to the 2n + 1 levels z_0 < z_1 < ... < z_2n (each ply's lower face, middle and upper face, side B first, the laminate centred on the mid-surface); a brick's twenty nodes are its element's eight at its ply's lower and upper faces and its four corners at the ply's middle. Each ply's bricks take its material in its fibre axes, the out-of-plane constants by the shells' rule (E3 = E2, G13 = G12, G23 = E2 / 3, nu13 = nu23 = 0), so with no Poisson coupling through the thickness a thin wall answers laminate theory.

Loads go on as consistent nodal forces, f_a = integral of N_a t dA (or dV), with the eight serendipity functions on a face or the twenty on a brick, three Gauss points each way: an edge force as a uniform traction over the edge's faces through the whole thickness, a pressure on its side's face, a point force on the side A face, an acceleration as rho a through every brick.

A support holds translations, a node having no turns. Those it holds are held on the middle level z_n, the line a pin holds; where an edge's middle node has no node there (n odd, z_n the middle of a ply), the mean of the two faces beside it is held by the equation u(z_(n-1)) + u(z_(n+1)) = 2 u_held. A held turn about the axis a would move each line through the thickness along a x n, so that translation, which the support must hold, is held at every level: a clamp holds every level, a symmetry plane its normal translation at every level.

A C3D20R's eight points lie at +-1/sqrt 3 of its half-size each way, xi counted first, then eta, then zeta. Its displacement is quadratic through the ply, so its stress is linear there, and the two levels of points give the ply's faces exactly:

sigma(face) = sigma_mid -+ (sigma_upper - sigma_lower) / (2 / sqrt 3), sigma_mid the mean of the two levels.

Each face's stress, printed in the part's axes, is turned into the ply's fibre axes, and the strength ratio, the probes, the paths and the low places are read from it as on a shell (15.5). At an interface the two plies' faces meet at one height; their stress tensors' mean, turned into the wall's axes (x its 0 degree direction, y its 90, z its normal), gives tau_xz = x . sigma . z, tau_yz = y . sigma . z and sigma_zz = z . sigma . z. A probe reads them at every interface at the middle of its element, the mean of the element's four points, and not by the bilinear field it reads a face by: where these stresses change along the wall, near a support or a load, a reduced-integration brick's four points swing about the true value by a spurious slope across it, which on a clamped strip with bricks 13.7 plies long gave 2.5 times the beam's shear at one point and half of it at the next, and the mean of the four cancels it; each wall states its largest of each, read at element middles the same way, and its largest away from supports, loads and free edges. A peak beside them is a singular point: the result marks it `value_known` false, its number being the mesh's. A clamp through the plies and a free edge both concentrate the stresses between plies, which rise as the mesh is refined there. Away is a length of the laminate, never of the mesh, so that a value away from them is one a finer mesh settles on, and the result prints it (`away_means_mm`). From a support or a load, away means beyond 6 decay lengths h / pi sqrt(E1 / G13), the decay of Saint-Venant end effects in an orthotropic strip (Horgan), which leaves e^-6 of a disturbance. From a free edge, it means beyond 2 laminate thicknesses, twice the width of the free-edge layer (Pipes and Pagano). An element is near when any part of it lies within that distance.

The laminated beam gives the check. Under a shear force V on a strip of width b bending about its width, the bending stress per unit moment is sigma_x(z) = (Q-bar(z) (d . [1, 0, 0]))_x z, and equilibrium d tau_xz / dz = - d sigma_x / dx gives

tau_xz(z) = (V / b) integral from -h/2 to z of sigma_x(zeta) d zeta,

which the solid meets at mid-span within 1 % with bricks 13.7 times as long as their ply is thick, and within 1.2 % at 27 and at 55. Near a support the reading settles more slowly. On the same strip, solved with bricks 27, 13.7 and 6.8 plies long (5, 2.5 and 1.25 mm), the mid-plane shear just past the away length (16 to 20 mm from the clamp) moved by up to 1.6 % from 13.7 to 6.8 and up to 3.5 % from 27 to 6.8, and the three sizes do not yet converge there at a steady rate, so it is not settled to 1 %; from 30 mm on they agree within 1 %. The result's check `bricks through the plies` warns past 15 and says in plain words what passing buys: about 1 % where these stresses change slowly; just past the away length they have not settled, and the error there is 2 % or more, so a value there needs a second solve at half the size. The displacements and the plies' own stresses still stand there.

The bricks, their holds, their faces and the stresses between plies are computed by `solid_model`, `solid_holds`, `solid_faces`, `between_plies`, `interlaminar` and `element_beside`.

<!-- code: solid_model, solid_holds, solid_faces, between_plies, interlaminar, element_beside -->

## 16. A part's layup designed for its loads (`part_design.py`)

A part solved as in Section 15 is designed here: which stack of one ply material of the engine's library, at the angles allowed, each region should have so that its lowest strength ratio is at least a target the engineer states (ADR-0173). The method is the fully stressed design loop of aerostructures sizing: solve, take each wall's force and moment resultants, size each region's stack to them by laminate theory, and solve again, because a stiffer region draws more load. The last solve verifies what it solved.

### 16.1 A wall's resultants

At each of an element's four in-plane points the solve gives every ply's stress on both its faces in the ply's fibre axes (Section 15.5). Each is turned back into the element's own axes, $`x`$ along its 0 degree direction $`\mathbf{e}_0`$ and $`y = \mathbf{n} \times \mathbf{e}_0`$, by the engine's transformation of minus the ply's angle, $`\boldsymbol{\sigma}_{xy} = \mathbf{T}_\sigma(-\theta)\,\boldsymbol{\sigma}_{12}`$. With $`z`$ the height along the normal out of side A from the mid-surface, the engine's $`z`$ for the plies listed side B first (Section 15.2), a ply between $`z_b`$ and $`z_t`$, $`t = z_t - z_b`$, whose stress varies linearly from $`\boldsymbol{\sigma}_b`$ to $`\boldsymbol{\sigma}_t`$ adds exactly

```math
\mathbf{N} \mathrel{+}= \frac{t}{2}\,(\boldsymbol{\sigma}_b + \boldsymbol{\sigma}_t) , \qquad \mathbf{M} \mathrel{+}= \frac{t}{6}\,\big[\boldsymbol{\sigma}_b\,(2 z_b + z_t) + \boldsymbol{\sigma}_t\,(z_b + 2 z_t)\big] ,
```

$`\mathbf{N} = [N_x, N_y, N_{xy}]`$ in N/m and $`\mathbf{M} = [M_x, M_y, M_{xy}]`$ in N m/m, the engine's loads. The resultants at every point of every element are computed by `resultants`.

On our own shell (Section 20) a part's answer reads its lowest ratio at its edges as well, carried there from the elements behind them: at a free edge's corners (Section 20.5), along a hole's sides (Section 20.9) and along a clamped edge's sides (Section 20.13). Each place read so has its plies' faces too, and its resultants are taken the same way, each a row of its own after the elements' points, so a layup is sized on the readings that verify it (ADR-0173 amendment 1). On a strip clamped at its root and bent, the root's edge carries the beam's moment there, which the four points read a fifth of an element in: sized at the points alone, its chosen stack read 6.6 % higher than its verifying solve.

<!-- code: resultants -->

### 16.2 The family of stacks

A design's stacks are of its material and ply thickness, at angles of 0, +45, −45 and 90 degrees or the subset it allows, +45 and −45 together. Each is symmetric, written by its half from side A to the middle, and balanced, +45 and −45 in pairs. One stacking rule makes the half from its counts of 0 degree plies, ±45 pairs and 90 degree plies: a +45/−45 pair on the outside when it has one, then the rest, a pair counted as one, each placed at the angle furthest behind its even share of those placed so far, a tie to 0 before ±45 before 90. The half stack is computed by `half_stack`. A stack is kept when the engine's design rules of ADR-0123 are met at their default limits: at least 10 % of the plies at each angle allowed, at most 4 plies of one angle in a row, balance and symmetry; it is checked by `rules_met`. The stacks of up to the most plies allowed, fewest first, are computed by `candidate_stacks`.

<!-- code: half_stack, rules_met, candidate_stacks -->

### 16.3 A stack's lowest ratio on a region's resultants

For a stack and the resultants at a point, laminate theory gives the mid-plane strains and curvatures and from them every ply face's stress (engine Sections 4 and 5),

```math
\begin{bmatrix} \boldsymbol{\varepsilon}^0 \\ \boldsymbol{\kappa} \end{bmatrix} = \begin{bmatrix} \mathbf{A} & \mathbf{B} \\ \mathbf{B} & \mathbf{D} \end{bmatrix}^{-1} \begin{bmatrix} \mathbf{N} \\ \mathbf{M} \end{bmatrix} , \qquad \boldsymbol{\sigma}_{12}(z) = \mathbf{T}_\sigma(\theta)\,\bar{\mathbf{Q}}\,(\boldsymbol{\varepsilon}^0 + z\,\boldsymbol{\kappa}) ,
```

and the stack's ratio at the point is the lowest of its ply faces' strength ratios by the setup's criterion: the engine's first-ply failure of that point's loads. The ABD matrix is inverted once per stack, and every point of a region is taken at once through the engine's vectorised `ply_surface_arrays` and `scaled_strength_ratios`; the ratios, with the ply and face where each lies, are computed by `stack_ratios`. For the layup the solve solved, this gives the solve's own ratio at every point of a strip to a part in a hundred thousand, the clamp included: there the resultants carry the whole state its plies see. On the product's example wing a region's lowest ratio agrees to 5 parts in a hundred thousand on its skins and to about 1 % on its ribs: the sizing reads laminate theory, and the last solve, not the sizing, verifies the design.

<!-- code: stack_ratios -->

### 16.4 A region's choice

With one material and one ply thickness, fewer plies weigh less. A region takes the stack of fewest plies whose lowest ratio over all its points reaches the target, a tie going to the higher ratio; when none does, the strongest, a tie going to the fewer plies. A stack's lowest ratio over a few points is never below its lowest over them all, so each stack is first tried at a screen of points (the solve's 32 weakest in the region, each resultant's largest and least, and every point where a stack tried everywhere was weakest): one below the target there is dropped exactly, and the others are tried everywhere, the most promising first, until none left could beat the best found. The choice is computed by `size_region`.

<!-- code: size_region -->

### 16.5 The rounds

The part is meshed once, at an element size that suits the thickest stack allowed: a hosted solve takes fewer elements of thicker laminates (Section 15.1), and every round is solved on that mesh with its own plies, so the rounds differ only in their layups. Round $`k`$ solves the layups chosen in round $`k - 1`$ (round 1 the setup's own), takes the resultants and sizes every region to design. When no region's choice differs from the layup it solved, that solve verifies the design. After three sizings the last choice is solved once more and verifies it, the layups said not to have settled. A hosted design is held to a time as well, and starts no third or later solve that its longest solve so far, and a fifth of it, would take past that time; the last solve made then verifies the layups it solved. The design is `designed` only when every designed region's lowest ratio in the verifying solve, the solve's own, reaches the target; otherwise it fell short, and each region that does is named with why: no stack within the plies allowed reaches the target, the layups had not settled, or the solve's ply stresses differ from laminate theory's on its own resultants. The design and the request it reads are computed by `design_part` and `read_design`.

<!-- code: design_part, read_design -->

### 16.6 What it leaves out

One material and one ply thickness per design, and one layup per region: no ply drops within a region, nor a taper between regions. One stacking per count of each angle, by the rule of Section 16.2, not every order of the plies. The strength ratio alone: no buckling, stiffness, displacement or frequency is a target, and a region thinner than its start may buckle where it did not. The fully stressed loop settles on a layup each of whose regions is sized to the loads it carries, which in a part whose regions share their loads is not proven the lightest. The rounds' mesh is not refined, and the element size and where it came from are stated; a part with a hole has its verifying solve refined round each hole until its answer settles (Section 20.9), time allowing. A candidate is sized on the resultants of the stack the round solved, so at a hole on that stack's concentration, not its own: on the public skin panel the design takes 12 plies where 10 reach the target in their own solve. A region whose lowest ratio lies beside a point where the model's stress has no finite value, a point force, where a support ends, where walls meet at a held edge or at a corner of one (Section 20.13), is sized and verified on that reading, which falls as the mesh is refined: the design says the region's lowest strength ratio is not known from this model there.

## 17. A repair on any wall of a part (`part_repair.py`)

A part solved as in Section 15 is given a repair here: the engine's stepped patch repair (engine Section 17), flush in a stepped cut or an external patch bonded on top over a hole, cut from one wall's own layup and worked by hand at the load that wall has where the repair goes (ADR-0175). The part is solved once, as it is set up and without the repair, on the mesh a layup design solves its first round on (Section 16.5): at most 30,000 elements of 8 plies, fewer of thicker laminates, with CalculiX stopped at 600 s. Everything below is read from that one solve.

### 17.1 The site

A site written as a point in the part's own frame is taken to the nearest point of the wall's meshed mid-surface. An element's sides are straight, its middle nodes halfway along them, so each element is taken as the two triangles of its corners; the nearest point of a triangle is the point's projection on the triangle's plane when that lies inside it, and otherwise the nearest point of its three sides. The nearest point over all of the wall's triangles is computed by `closest_on_triangles` and `site_on_wall`. A point farther from the mid-surface than the larger of 5 mm and one element is refused, with that distance and the nearest point, so a point read off either face of the wall, half a laminate away, is taken, and a point on another wall is not mistaken for this one. The tolerance is computed by `point_tolerance_mm`.

A site asked for at the wall's lowest strength ratio is the point of a ply face where the solve's ratio is lowest (Section 15.5), taken back to the mid-surface along its element's normal $`\mathbf{n}`$ out of side A by its height $`h`$ above it,

```math
\mathbf{x}_\text{site} = \mathbf{x}_\text{face} - h\,\mathbf{n} ,
```

and the ratio is stated with the site. It is computed by `lowest_ratio_site`.

<!-- code: closest_on_triangles, site_on_wall, point_tolerance_mm, lowest_ratio_site -->

### 17.2 How far the repair reaches

The repair's reach $`R`$ from its middle is the engine's: the edge of its cover plies, or its widest cut where it has none. A flush repair of $`n`$ steps of length $`L`$ over damage of diameter $`d`$ is cut to $`d/2 + (n - 1) L`$ at its top face, and an external patch's longest plies reach $`d/2 + o + (n - 1) L`$ past its middle, $`o`$ the patch's overlap; a cover's overlap adds to either. The repair file's panel is a square of side $`P`$, the smallest whole 10 mm at or above twice the repair's width, $`4R`$, computed by `panel_side_mm`. A strip patch is a band across that panel's whole width, so it reaches to the band's corners,

```math
R_\text{strip} = \sqrt{R^2 + (P/2)^2} ,
```

computed by `repair_reach_mm`. The request is read, and refused in words, before anything is meshed: the wall must lie in a region of one library material and one ply thickness, the engine's repair having one parent laminate; the repair is given to the engine cut along the wall's 0 degree direction, so every check of the engine's that does not depend on the load's direction refuses it there in the engine's words; and a repair wider than the wall at its narrowest is refused. It is checked by `read_repair`.

<!-- code: panel_side_mm, repair_reach_mm, read_repair -->

### 17.3 Whether it lies on its wall

The repair must lie on its wall: the nearest of the wall's edges, of its holes' edges and of the lines where another wall joins it must be at least $`R`$ from the site. The edges and holes are measured on the file's own curves, each curve's point nearest the site found by the CAD kernel that read the part (OpenCASCADE, through Gmsh), with the walls each edge meets as the part map has them; this is computed by `nearest_map_edge`. A joint inside the wall is found on the mesh: the part is meshed conforming along every seam (Section 15.1), so a node of the wall that another wall's elements also hold lies on a joint, and a side of the wall's elements whose three nodes another wall holds is a piece of the joint's line. Each side, corner to middle to corner, is two straight pieces, and a node another wall touches off any such side is a point of a joint. The wall's boundary is found the same way, the sides only one of its elements has, when the map gives the wall neither an edge nor a hole. The nearest is computed by `nearest_line`. Every distance is a straight line from the site, which across a curved wall is never longer than the way along it, so a repair is refused, never let through, by the curvature. A repair that does not lie on its wall is refused in words naming the nearest line, the wall it meets, its distance and the reach: a repair across a joint is not one this check makes, the engine's repair being one flat laminate.

<!-- code: nearest_map_edge, nearest_line -->

### 17.4 The load at the repair

A wall's resultants (Section 16.1) are $`\mathbf{N} = [N_x, N_y, N_{xy}]`$ at each in-plane point of its elements, in the element's own axes: $`x`$ along its 0 degree direction $`\mathbf{e}_0`$ and $`y = \mathbf{n} \times \mathbf{e}_0`$. Their principal in-plane running loads and the first one's direction from $`x`$, positive about $`\mathbf{n}`$, are

```math
N_{1,2} = \frac{N_x + N_y}{2} \pm \sqrt{\Big(\frac{N_x - N_y}{2}\Big)^2 + N_{xy}^2} , \qquad \theta_1 = \tfrac{1}{2} \operatorname{atan2}(2 N_{xy},\, N_x - N_y) ,
```

$`N_2`$ lying square to it. A point's load is the one of larger size, signed, tension positive, at $`\theta_1`$ or $`\theta_1 + 90°`$ taken to $`(-90°, 90°]`$; the other is the load across it. They are computed by `principal_loads`; the engine's transformation to that direction, $`\mathbf{T}_\sigma(\theta)\,\mathbf{N}`$, gives $`[N_1, N_2, 0]`$. The load at the repair is the largest in size of the loads at the wall's points within $`R`$ of the site, with its direction, the load across it, the resultants $`\mathbf{N}`$ and $`\mathbf{M}`$ at its point and how many points lay within the reach. It is computed by `load_at_site`. The largest within the reach is taken, and neither the load at the site's one point nor its mean over the reach, so that a load rising toward an edge, a hole or a joint under the repair is not averaged away; and along the principal direction, not the wall's 0 degree direction, so that the engine's lap, which takes one running load along its $`x`$, is given the largest running load there is.

<!-- code: principal_loads, load_at_site -->

### 17.5 The wall's stack in the load's axes

The setup lists a region's plies from side A to side B, each at an angle $`\alpha`$ from the region's 0 degree direction about the normal out of side A (Sections 15.2 and 15.3). The engine's repair lists its laminate from the lowest ply up and cuts its top plies, or bonds its patch on top, its angles taken from $`x`$, the load's direction, positive about its upward normal (engine Section 17, ADR-0004). Cut from side A, the upward normal is side A's: the list is the setup's reversed, and a ply at $`\alpha`$ lies at $`\alpha - \theta`$ from the load. Cut from side B, the upward normal is side A's turned over, so seen from it every angle turns the other way: the list is the setup's own order, and a ply lies at $`\theta - \alpha`$. With $`s = +1`$ cut from side A and $`-1`$ from side B,

```math
\alpha' = \operatorname{wrap}\big(s\,(\alpha - \theta)\big) , \qquad \operatorname{wrap}(a) = a - 180°\,\Big\lceil \frac{a - 90°}{180°} \Big\rceil ,
```

wrap taking an angle to $`(-90°, 90°]`$, as a ply's direction is the same turned half a turn. A cover's or an external patch's angles, written in the wall's own axes, turn the same way and keep their order. The angles and the stack are computed by `turned` and `stack_in_load_axes`. Under the same resultants written in each laminate's own axes, the turned stack gives every ply face of the wall the engine's laminate theory's stress in its fibre axes, its shear of the other sign cut from side B, whose fibre axes are turned over with it (`test_part_repair.py`).

<!-- code: turned, stack_in_load_axes -->

### 17.6 The repair worked by hand

The repair file is the engine's, the repair page's own, in millimetres and megapascals: the wall's library material and dataset at the setup's ply thickness, its stack in the load's axes, the damage, the steps, the cover or the patch turned the same way, the adhesive as written, the square panel and, as its stated load, the load at the repair in N/mm, negative where it compresses the wall, with a title and source that say it was cut from the part's wall and name no file. It is computed by `repair_file`. The engine reads it back, checking it as it checks any repair file, and works it by hand at that load: its elastic stepped lap (engine Section 16) gives the adhesive's largest shear stress and where it lies, and the elastic limit load, the running load at which that shear reaches the adhesive's shear strength. The adhesive stays elastic at the wall's load when that load's size is below its elastic limit load. The lap is linear, so a compressive load gives the shear of a tensile load of the same size with its sign changed: it is said to be compressive, the wall's buckling at the repair is not checked, and the file keeps the load's sign, so that no run which follows a tensile load to the repair's end answers for it. The whole, from the solve to the answer, is computed by `repair_part`. The repair's strength is not given: the adhesive yields before it fails.

<!-- code: repair_file, repair_part -->

### 17.7 What it leaves out

The part is not solved again with the repair in it, so the repair's own stiffness neither draws load to the site nor sheds it. The load across the principal direction, the wall's bending at the repair and its shear across the thickness are not in the repair's laminate; the wall is taken flat at the repair; the lap is worked by hand and is elastic. A repair across a joint, on a wall whose region has more than one ply material or thickness, or with a patch of another material, is refused. The engine's repair is then the repair page's: its slice, sweeps and followed bond (Sections 11 to 13) are run there, not here.

## 18. A stored result read at a place (`places.py`)

A result as the solve stored it (`fields.field_data`) is read at a place named in words: a point, a height through the laminate, points along a line or out from a hole, a hole's edge, and the stress concentration factor at a hole (ADR-0181). Nothing is solved again; every value is one the solve stored, interpolated, averaged or extrapolated by the rules below, and says which.

### 18.1 A point in an element

A point $`\mathbf{x}`$ lies in the four-node element whose corners $`\mathbf{x}_i`$ map its natural coordinates $`(\xi, \eta)`$ onto it,

```math
\mathbf{x} = \sum_{i=1}^{4} N_i(\xi, \eta)\,\mathbf{x}_i , \qquad N_i = \tfrac14 (1 + \xi_i \xi)(1 + \eta_i \eta) ,
```

solved for $`(\xi, \eta)`$ by Newton's method from the element's middle; the point lies in the element when $`|\xi|, |\eta| \le 1`$ to within $`10^{-7}`$, so a point on a side or a corner lies in every element that shares it. This is computed by `shape` and `Grid.place`. A nodal quantity, a displacement, is interpolated with the same $`N_i`$. An element quantity is stored at the element's centroid, so it is taken as the element's own; at a point several elements share, it is their mean, each listed. A point in no element is answered from the element whose centroid is nearest, with that distance. This is computed by `value_at_point`.

### 18.2 A height through the laminate

The plies' faces lie at heights $`z_0 = -h/2`$ and $`z_k = z_{k-1} + t_k`$ from the mid-plane, $`t_k`$ ply $`k`$'s thickness counted from the bottom and $`h`$ their sum. A height on a face between plies $`k`$ and $`k + 1`$ gives ply $`k`$'s top face and ply $`k + 1`$'s bottom face, both, unless a side is named. A height inside ply $`k`$ of a shell, whose stress varies linearly between its faces, gives

```math
\sigma(z) = (1 - s)\,\sigma_\text{bottom} + s\,\sigma_\text{top} , \qquad s = \frac{z - z_{k-1}}{t_k} ;
```

a membrane ply has one value through its thickness. This is computed by `ply_edges` and `through`.

### 18.3 A hole's edge

An element value lies half an element in from a hole's edge, where the stress is lower than at the edge. So for each element on the edge the value is read at the centroids of the elements out along the radius through its centroid, nearest first, and the quadratic through the three of them, in the distance $`r - R`$ from the edge, is taken at $`r = R`$. The tangential stress at a centroid at polar angle $`\phi`$ from $`x`$ is

```math
\sigma_\theta = \sigma_x \sin^2\phi + \sigma_y \cos^2\phi - 2\,\tau_{xy} \sin\phi \cos\phi ,
```

from the laminate stress (the mean through the thickness) or from one ply's stress in the model's axes at one face. Each column keeps its angle from the load's axis; a value at another angle is taken in proportion between the two columns either side. This is computed by `edge_columns`.

### 18.4 The stress concentration factor

The far-field stress of a plate pulled in its plane is the force it carries over its gross section,

```math
S = \frac{|F|}{W\,h} ,
```

$`F`$ the reaction stored with the result, $`W`$ the plate's width across the pull and $`h`$ its thickness. It is computed by `far_field`. The stress concentration factor is the largest tangential stress on the edge (Section 18.3) over $`S`$. On the open-hole coupon's default mesh it lies within 3 % of Lekhnitskii's closed form (`test_places.py`).

<!-- code: shape, Grid.place, value_at_point, ply_edges, through, edge_columns, far_field -->
## 19. Our shell on walls in space (`facet_shell.py`)

The flat shell of Section 8 solves a plate in the plane z = 0. A part's walls are curved, and they meet at angles. This section sets the same element in each element's own axes, so a curved wall drawn as flat four-node pieces (facets) and walls that meet at an angle are solved on the laminate's own $`\mathbf{A}`$, $`\mathbf{B}`$, $`\mathbf{D}`$ and $`\mathbf{H}`$ (ADR-0182). Every ply shares one mid-surface's strain and curvature, which is laminate theory as the engine states it.

### 19.1 Each element's axes

An element's normal $`\mathbf{e}_3`$ lies along the cross product of its diagonals, $`(\mathbf{x}_3 - \mathbf{x}_1) \times (\mathbf{x}_4 - \mathbf{x}_2)`$, so its nodes are listed counterclockwise about it. Its $`\mathbf{e}_1`$ is the laminate's reference direction, the wall's 0 degree direction, projected onto the plane normal to $`\mathbf{e}_3`$, and $`\mathbf{e}_2 = \mathbf{e}_3 \times \mathbf{e}_1`$. The engine states the laminate law in the laminate's axes, so in these axes it applies as it stands. The element's plane passes through the mean of its four corners. A warped element's corners lie at heights $`z_i`$ off it, $`+h, -h, +h, -h`$ for the diagonals' normal, and an element whose corners lie farther off than a tenth of its shorter diagonal is refused. The axes, the corners in them and the heights are computed by `element_frames`, and each element's section is computed by `facet_sections`.

<!-- code: element_frames, facet_sections -->

### 19.2 Six freedoms, the rigid link and the turn

Every node carries six dofs in the global axes, the translations $`u_x, u_y, u_z`$ and the rotations $`\theta_x, \theta_y, \theta_z`$ (Abaqus dofs 1 to 6). An element turns each node's translation and rotation into its own axes with the rotation $`\mathbf{R}`$ whose rows are $`\mathbf{e}_1, \mathbf{e}_2, \mathbf{e}_3`$. It then joins each corner to its point in the plane by a rigid link, $`\mathbf{u}_{\text{plane}} = \mathbf{u} + \boldsymbol{\theta} \times (\mathbf{x}_{\text{plane}} - \mathbf{x})`$, which in the element's axes is

```math
u_{\text{plane}} = u - z_i\,\theta_y, \qquad v_{\text{plane}} = v + z_i\,\theta_x ,
```

MacNeal's correction for a warped four-node element, so a rigid motion of the corners is a rigid motion of the plane. Both together are $`\mathbf{L} = \mathbf{W}\mathbf{T}`$, computed by `facet_links`; the matrix $`\mathbf{P}`$ that picks the flat shell's five dofs of each corner out of the six is computed by `plate_to_element`.

<!-- code: facet_links, plate_to_element -->

### 19.3 The drilling rotation

<!-- also: how firmly walls are joined, why a joint between two walls holds the same at every mesh, where two walls meet, a fold, the fold's grip, drilling penalty, how rotations are joined inside a curved wall, the tie inside a curved wall, a curved wall's tie sized by its curvature -->

In a flat plate the rotation about the normal, the drilling rotation, has no stiffness. Where walls meet at an angle it is another wall's bending rotation, so it must be carried. It is tied to the membrane's own in-plane rotation $`\omega = \tfrac12 (\partial v / \partial x - \partial u / \partial y)`$ by the penalty of Hughes and Brezzi (Comput. Methods Appl. Mech. Engrg. 72, 1989, 105-121), the energy

```math
\Pi_d = \frac{\gamma}{2} \int_{A_e} \left(\theta_z - \omega\right)^2 dA , \qquad \gamma = 0.01\, \bar{A}_{66} , \quad \bar{A}_{66} = \frac{A_{11} + A_{22} - 2 A_{12} + 4 A_{66}}{8} ,
```

at the element's four Gauss points, with the row of $`\theta_z - \omega`$ computed by `drilling_rows_all`. $`\bar{A}_{66}`$ is the laminate's in-plane shear stiffness averaged over every direction in its plane, computed by `shear_mean`: the same however the laminate's 0 degree direction is stated, and an isotropic sheet's own $`A_{66}`$. Taken first as $`A_{66}`$ in the stated axes, the same plies stated as [0/90]s or as [45/-45]s were tied eight times apart (ADR-0182 amendment 13, Section 20.12). A rigid rotation makes it vanish, so the element keeps exactly six zero-energy motions. $`\gamma`$ is a numerical device. Hughes and Brezzi's own value, $`G h`$ for a homogeneous sheet ($`A_{66}`$), stiffened a sheet pulled beside a hole by 0.2 % against the membrane kernel and read the pinched hemisphere 33 % stiff at 8 by 8 elements. A hundredth of it keeps the sheet within $`3 \times 10^{-5}`$ of the membrane kernel, and ten times more or less moves the curved and folded checks below by 0.3 % or less. It cannot be made small: at $`10^{-4} A_{66}`$ the Scordelis-Lo roof reads 1.6 % soft at 32 by 32 elements and at $`10^{-5} A_{66}`$ 5.2 %, more as the elements shrink, the facets' folds going slack, while the hemisphere hardly moves. So a change to the tie is swept on the curved and the folded cases together, the roof, the hemisphere, a twisted beam, an isotropic box, and a laminated box under a corner force and under a torque, never on one kind alone.

Where walls meet, a node's tie grows with $`\gamma`$ times the area of the elements beside it and the other wall's bending with $`D`$, so at a fixed $`\gamma`$ a joint loosens as the elements shrink, and a series of meshes drifts from a stiff joint toward a slack one (Section 20.11). So beside a fold the tie keeps its grip (ADR-0182 amendment 11):

```math
\gamma = \beta\, \frac{\bar{D}}{A_e}, \quad \bar{D} = \frac{3 D_{11} + 3 D_{22} + 2 D_{12} + 4 D_{66}}{8} \quad \text{on an element with a node where two elements' planes lie more than } 20^\circ \text{ apart}, \qquad \beta = 0.01 ,
```

$`A_e`$ the element's area. $`\bar{D}`$ is the mean over every direction in the wall's plane of the bending stiffness along it, $`D_{11}`$ turned, so a fold holds the same plies alike however the laminate's 0 degree direction is stated; it is computed by `rotational_mean`. Taken first as $`(D_{11} + D_{22})/2`$, which changes when the same plies are stated turned (a [0/90]s and the same plies stated as [-45/45]s held a fold differently), it was replaced on review; on the laminated box below the answers moved by 0.01 % or less. The elements beside a fold are computed by `fold_elements`: a node is on a fold where the normals of two elements that share it lie more than 20 degrees apart, whichever way they point, so a joint between walls is one and a curved wall's facets are not (the curved checks' facets turn 11 degrees between neighbours at their coarsest, 16 across a corner). A node's grip is then $`\beta`$ times the bending stiffness, as the other wall's bending at the node is, both whatever the element's size, so the fold holds the same at every mesh. $`\beta`$ is not a numerical device but a model parameter, how firmly a fold holds: on the laminated box of Section 20.11, refined from 7.5 to 2.22 mm, the series settles for $`\beta`$ from 0.001 to 0.03, each at its own value, the box's twist under its corner force about 0.0077 at 0.001 and 0.0076 at 0.03, and from 0.1 up it drifts again, by 0.07 % a step at 1. Bricks through the box's plies (Section 20.11) put the real fold's firmness on how the corner is built, so no reference picks $`\beta`$; Settled, the twist under the corner force is 0.007744, 0.007710 and about 0.00766 at 0.003, 0.01 and 0.03 (at 0.03 its finest mesh, the series turning back), +0.44 % and -0.60 % about 0.01's, under the torque within 0.2 %, and the largest displacement 1.1650, 1.1629 and 1.1598 mm. Any $`\beta`$ in that range is defensible, and across it the closed box's twist moves by about 1 %, its sensitivity to this parameter, inside the 5 % that how the corner is built leaves (Section 20.11). 0.01 is taken, the smallest value at which every quantity of the box closes at order 2 or better, the four-node element's own, under the corner force (order 2.6 on the twist) and under the torque; an order far above 2 (4.5 on the largest displacement, 5.2 on the torque's twist) marks a series about to turn, as it does at 0.03, so the order alone does not pick $`\beta`$. It was first found by meeting CalculiX's expanded shell, within 0.2 % on both, so on folds between walls of off-axis plies CalculiX's agreement is no independent evidence (Section 20.6). The curved checks have no fold, so the grip is not in them: MacNeal and Harder's twisted beam, 12 by 1.1, twisted 90 degrees, reads within 0.2 % of their values at 0.0032 thick and 2.5 % to 3.2 % soft at 0.32 (0.29 of its width) on 12 by 2 to 96 by 16 elements, whatever the grip. That 3 % is our shell's, an open item: quadratic bricks in CalculiX, two and four through the thickness, read the thick beam within 0.05 % of MacNeal and Harder's values and CalculiX's expanded shell within 0.4 %. It is not the flat facets' warp, which halves with each refinement (from 2.4 % to 0.3 % of an element's size) while the 3 % stays, nor the transverse shear (a thousand times stiffer moves it 0.4 %). It is the penalty inside the walls: where a wall's normal turns along it, by a twist or a curvature $`k`$, a node's rotation about one element's normal is part of its neighbour's bending rotation, so $`\gamma`$ enters the wall's bending as a stiffness of its own that stays as the elements shrink, and the wall reads soft by about $`D k^2 / \gamma`$, here $`E t^2 k^2 / (12 (1 - \nu^2) G \beta)`$, $`3.7 \times 10^{-4} / \beta`$ at $`t k = 0.042`$. At 96 by 16 elements the beam reads 33 %, 3.2 % and 0.18 % soft and 0.13 % stiff at 0.001, 0.01, 0.1 and 1 times $`A_{66}`$, nearing the bricks as the tie firms and the elements shrink; at 48 by 8, twisted 4.5, 22.5, 45 and 90 degrees, 0.05 %, 0.25 %, 0.85 % and 3.2 % soft against the bricks, as the twist squared. A quarter circle of the same strip, radius 7.64 (the same $`t k`$), pushed along its axis, reads 1.1 % soft refined to 192 by 32 elements at a hundredth of $`A_{66}`$ and within 0.2 % from a tenth up, while at 24 by 4 a firmer tie locks (0.93 of the bricks at ten times). The thin beam's $`t k`$ is a hundred times smaller, the hemisphere's ten and the roof's four. The thick-wall warning of Section 20 does not fire on the beam (the shear through its thickness stores 0.11 % to 0.19 % of its bending energy, the mark 5 %): it watches that shear, not a wall's thickness beside its curvature. On a part CalculiX's expanded shell has no such tie, so the twin check sees the difference where it passes 1 %; the displacement study cannot, the difference not changing with the mesh. Since ADR-0182 amendment 15 the tie inside a curved wall is raised to hold that softening near a fixed share (below). The isotropic box beam below reads 0.9962, 0.9982 and 0.9993 of beam theory at 2, 4 and 16 elements across, at any $`\beta`$ from 0.01 to 10. The element stiffness in the global axes,

```math
\mathbf{k}_e = \mathbf{L}^{\mathsf{T}} \left( \mathbf{P}^{\mathsf{T}} \mathbf{k}_{\text{plate}} \mathbf{P} + \sum_g w_g \det\mathbf{J}_g\, \gamma\, \mathbf{B}_d^{\mathsf{T}} \mathbf{B}_d \right) \mathbf{L} ,
```

with $`\mathbf{k}_{\text{plate}}`$ the flat shell's of Section 8.2 on the corners in the plane, less the membrane's incompatible modes condensed out of it (Section 19.7), is computed by `element_stiffness_facet`.

Inside a curved wall the tie is sized by the wall's curvature (ADR-0182 amendment 15). The softening it lets go is about $`\bar{D} k^2 / \gamma`$ of the membrane's share, so away from a fold

```math
\gamma = c\, \bar{A}_{66}, \qquad c = \max\!\left(0.01,\ \min\!\left(\frac{\bar{D} k^2}{s\, \bar{A}_{66}},\ \frac{a}{\phi^2},\ 0.1\right)\right), \qquad s = 0.005, \quad a = 3.7 \times 10^{-4} ,
```

with $`k`$ the element's largest turn per length to an edge-neighbour across no fold, the angle $`\phi`$ between their normals over the distance between their centres, and $`\phi`$ that angle, computed by `element_bends` and `smooth_neighbours`. A flat wall keeps 0.01 exactly. $`s`$ is the share of softening let stand: on the thick twisted beam at 48 by 8 the shell reads 0.42 % larger than with a firm tie, against 3.29 % at 0.01, and the quarter circle lets go 0.13 % against 0.95 %. It sits at the upper edge of a plateau by design, since the softening is held near $`s`$: at 0.0025, 0.005 and 0.01 the beam reads 1.0015, 1.0026 and 1.0070 of the published value at 48 by 8 and the [45/-45] panel at $`t/R`$ 0.05 pushed along its axis 1.0008, 1.0008 and 1.0019 of the bricks. The ceiling $`a / \phi^2`$ keeps a coarse facet, whose own turn a firm tie would hold against the membrane's rigid rotation, from locking (the quarter circle at 24 by 4 read 0.93 of the bricks at ten times the tie); $`a`$ sits where only the coarsest beam, 12 by 2 (7.5 degrees between elements), feels it: 1.0252, 1.0107 and 1.0034 at 1.85, 3.7 and $`7.4 \times 10^{-4}`$, every other case unchanged. 0.1 is where the curved checks stop moving. The rule is derived from the softening's form and shaped on the thick twisted beam, the quarter circle and the cylindrical panels of Section 20.12; held out, a pinched cylinder, a closed laminated tube at $`t/R`$ 0.08 under a pressure and a torque, a doubly curved laminated panel and a cylindrical panel of a new layup moved by at most 0.22 percentage points against bricks, toward or away: they show it does no harm, and, the tie barely acting in most of them, are weak evidence of benefit. The roof, the hemisphere and the thin beam read as before to the last digit; the folds are untouched.

An element whose plies have cracked keeps of its tie what its laminate keeps of its least shear stiffness (ADR-0205 amendment 13),

```math
\gamma \leftarrow \gamma\, \frac{\min_\varphi A_{66}(\varphi)}{\min_\varphi A_{66}^0(\varphi)}, \qquad \min_\varphi A_{66}(\varphi) = \bar{A}_{66} - \frac{1}{8}\sqrt{(A_{11} + A_{22} - 2 A_{12} - 4 A_{66})^2 + 16\,(A_{16} - A_{26})^2} ,
```

$`A^0`$ the whole laminate's and $`\varphi`$ any direction in the plane, computed by `least_shear`. $`\bar{A}_{66}`$ alone does not fall when the plies split along their fibres, since it is mostly the fibres' own stiffness. A row of elements split through turns as its two sides slide by $`\delta`$, $`\omega = \delta / 2h`$ in a row $`h`$ high, and a tie that is not let go carries a load across it that grows with $`\delta / h`$: a sheet of 0 and 90 degree plies whose middle row, 0.1 mm high, was split through still held 0.53 of its force, and holds under 0.001 of it now (`fea/tests/test_facet_softening.py`). Beside a fold the tie is the joint's and stays.

<!-- code: drilling_rows_all, shear_mean, least_shear, rotational_mean, fold_elements, smooth_neighbours, element_bends, element_stiffness_facet -->

### 19.4 Loads, supports and the solve

A uniform force per unit area $`\mathbf{t}`$ on an element becomes the consistent nodal forces $`\mathbf{f}_i = \mathbf{t} \sum_g w_g \det\mathbf{J}_g N_i`$ over its plane, computed by `facet_traction_loads`. A pressure is the traction $`-p\,\mathbf{e}_3`$: positive, it presses on the face the normal points out of, as the flat shell's does, computed by `facet_pressure_loads`. Nodal forces and moments are given in the global axes. A support holds any of a node's six dofs at a value. The global stiffness is assembled in chunks of elements, computed by `assemble_facet`, and each element's dofs are computed by `facet_dofs`. Translations and rotations differ in units by the square of a length, so each free dof is scaled by its own stiffness before the factors are taken, and a pivot that vanishes against the largest means a wall that can move as a rigid body. The reactions are $`\mathbf{K}\mathbf{u} - \mathbf{f}`$ at the held dofs, moments included. The membrane strain, the curvature and the transverse shear strain at any point of every element, in its axes, are the flat shell's rows on $`\mathbf{L}\mathbf{u}_e`$, computed by `facet_states`, and the section forces follow from the laminate law. The solve is computed by `solve_facet`.

<!-- code: facet_traction_loads, facet_pressure_loads, assemble_facet, facet_dofs, facet_states, solve_facet -->

### 19.5 Every ply's faces and their strength ratios

Each ply's stress is read on both its faces at the element's four Gauss points, $`(\pm 1/\sqrt3, \pm 1/\sqrt3)`$ with $`\xi`$ counted first, where the bilinear element's strains are the most accurate and where the part's solve reads CalculiX's. At each point the membrane strain and the curvature in the element's axes, which are its laminate's, are put through its section's plies by the engine's laminate theory (`ply_surface_arrays`, the operations of `ply_surfaces`):

```math
\boldsymbol{\varepsilon}(z) = \boldsymbol{\varepsilon}_0 + z\,\boldsymbol{\kappa}, \qquad \boldsymbol{\sigma}_{xy} = \bar{\mathbf{Q}}_k\, \boldsymbol{\varepsilon}(z), \qquad \boldsymbol{\sigma}_{12} = \mathbf{T}_\sigma(\theta_k)\, \boldsymbol{\sigma}_{xy}
```

at the ply's bottom and top faces $`z_k`$ and $`z_{k+1}`$, the plies counted from the face the normal points away from, as the engine counts them. Every ply shares the one mid-surface's strain and curvature, so no ply slides against another. A face lies at the point of the element's corners' bilinear map plus its height along the normal. The plies given for a section must give back the $`\mathbf{A}`$, $`\mathbf{B}`$ and $`\mathbf{D}`$ it was solved with, so a stress is never read on another laminate. Given the curvature recovered at each element's corners (Section 19.8), the curvature at a point is theirs taken by the element's shape functions, in place of the element's own. The faces are computed by `facet_ply_faces`. Each face's strength ratio $`R`$, the factor every load may be multiplied by before the criterion is reached, is the engine's (`scaled_strength_ratios`), material by material; a ply whose material states no strengths has none. They are computed by `facet_strength_ratios`.

<!-- code: facet_ply_faces, facet_strength_ratios -->

### 19.6 What the facets give up

A facet is a chord of the curved wall. A tube of $`m`$ facets round it under a pressure carries the hoop force of the polygon, $`p R \cos(\pi / m)`$, which is 0.12 % below $`p R`$ at 64 facets round and 0.48 % at 32; a tube clamped at one end reads its bending there within 0.35 % of the end moment at 32 round and 2 % at 16. A bilinear membrane bends in its own plane stiffly; the incompatible modes of Section 19.7 take that away. This section is the kernel only: Section 20 solves a part's walls with it, CalculiX's shells (Section 15) the twin that checks it.

### 19.7 A membrane that bends in its own plane

A bilinear element cannot bend in its own plane without shearing: its $`u`$ is linear along each edge, so the curvature of a beam bent in the plane appears as a shear strain that resists it. A web bent in its plane read stiff by a tenth (quasi-isotropic) to a half ([±45]) at two elements across its depth, and a box beam's side walls 9.6 % stiff at two. The membrane therefore carries the four incompatible modes of Wilson and Taylor, displacements inside the element that vanish at its corners,

```math
u = \ldots + a_1 (1 - \xi^2) + a_2 (1 - \eta^2), \qquad v = \ldots + a_3 (1 - \xi^2) + a_4 (1 - \eta^2),
```

with Taylor's correction (Taylor, Beresford and Wilson, Int. J. Numer. Meth. Engng 10, 1976, 1211-1219): their strain $`\mathbf{G}\mathbf{a}`$ is taken by the Jacobian $`\mathbf{J}_0`$ at the element's middle and scaled by $`\det\mathbf{J}_0 / \det\mathbf{J}`$, so over the element it adds up to nothing and a state of constant strain is still carried exactly, on a distorted element too (the patch test, which the modes as first written fail). The rows $`\mathbf{G}`$ are computed by `incompatible_rows_all`. The modes are the element's own: with

```math
\mathbf{k}_{aa} = \sum_g w_g \det\mathbf{J}_g\, \mathbf{G}^{\mathsf{T}} \mathbf{A} \mathbf{G}, \qquad \mathbf{k}_{au} = \sum_g w_g \det\mathbf{J}_g \left( \mathbf{G}^{\mathsf{T}} \mathbf{A} \mathbf{B}_m + \mathbf{G}^{\mathsf{T}} \mathbf{B} \mathbf{B}_b \right),
```

the last term an unsymmetric laminate's coupling of the modes' stretch to the element's curvature, they are $`\mathbf{a} = -\mathbf{k}_{aa}^{-1} \mathbf{k}_{au} \mathbf{u}_e`$, the plate's stiffness is $`\mathbf{k}_{\text{plate}} - \mathbf{k}_{au}^{\mathsf{T}} \mathbf{k}_{aa}^{-1} \mathbf{k}_{au}`$, and the membrane strain at any point is $`\mathbf{B}_m \mathbf{u}_e + \mathbf{G}\mathbf{a}`$ (Section 19.4). Both are computed by `incompatible_stiffness`. The drilling penalty of Section 19.3 ties $`\theta_z`$ to the rotation of the corners' own displacements; the modes, inside the element, are not in it. A rectangle now bends in its plane as elasticity does: one element across a [±45] web reads its end's movement within 0.6 % and two within 0.15 %, all of it the drilling penalty's (at a thousandth of it, 0.06 %); a box beam's side walls at two across read 0.4 %, and the Scordelis-Lo roof 0.998 and 0.997 at 16 and 32 by 32 where the bilinear membrane read 0.989 and 0.995. The flat kernels keep the bilinear membrane, so a flat sheet pulled in its plane is another element's answer by up to 0.7 % beside a hole; with the modes off the two are the same element (ADR-0182 amendment 3).

<!-- code: incompatible_rows_all, incompatible_stiffness -->

### 19.8 The curvature recovered at the nodes

<!-- also: moment at a point, moment along a wall, root of a clamped wall, recovered, recovery -->

The element's curvature comes from its rotations, bilinear over it (Section 8): $`\kappa_x = \partial \beta_x / \partial x`$ changes across the element but not along it, and $`\kappa_y`$ along it but not across. A moment that changes along a wall, as it does wherever a force bends a wall away from its support, is therefore read at a Gauss point as at the element's middle, and at a corner half an element's change of moment off. Where the moment is largest, at a support, the stress reads low and the strength ratio high, on the unsafe side. The element's own curvature is most accurate at its middle, so the curvature at the nodes is recovered from the middles by the superconvergent patch recovery of Zienkiewicz and Zhu (Int. J. Numer. Meth. Engng 33, 1992, 1331-1364). A node's patch is the elements of one wall and one laminate that meet there; the curvature jumps where the laminate or the wall does, so no patch crosses either. In the patch's own axes, $`\mathbf{e}_3`$ along the sum of its elements' normals and $`\mathbf{e}_1`$ along the sum of their $`x`$ axes on that plane, each element's middle value is turned into those axes and a plane is fitted through them by least squares, each component apart:

```math
\kappa_i(\mathbf{x}) = a_i + b_i\,\frac{(\mathbf{x} - \mathbf{x}_n) \cdot \mathbf{e}_1}{h} + c_i\,\frac{(\mathbf{x} - \mathbf{x}_n) \cdot \mathbf{e}_2}{h}, \qquad \min_{a_i, b_i, c_i} \sum_{e} \left( \kappa_i(\mathbf{x}_e) - \kappa_{i,e} \right)^2,
```

the sum over the patch's elements $`e`$ with middles $`\mathbf{x}_e`$, $`h`$ the farthest middle from the node $`\mathbf{x}_n`$. The node's value is $`a_i`$, turned back into each element's axes. A patch whose middles do not span a plane, fewer than three or all on a line, as at a free edge's node or a support's, takes the mean of its neighbouring patches' planes carried to it; where no neighbour's does, a line through its middles if they lie on one, and their mean if not. A curvature linear in space comes back exactly at every node, on distorted elements turned in space and round a tube. The faces of Section 19.5 are read with it, the curvature at each point taken from the element's four corners by its shape functions. The membrane strain stays the element's own: its incompatible modes let it change along each direction (Section 19.7). The recovery is computed by `recovered_curvature`. On a strip clamped and pushed at its end the elements' own curvature is the beam's at their middles (1e-9) and the recovered one is the beam's at every node; the part flow's strip reads its moment at each Gauss point within 0.25 % of the beam's there, where it read the moment of its element's middle (ADR-0182 amendment 5).

<!-- code: recovered_curvature -->

### 19.9 Mass and natural frequencies (`facet_modes.py`)

<!-- also: vibration, modal analysis, eigenfrequency, resonance, mode shape, mass matrix, rotary inertia, effective mass -->

A point at height $`z`$ off the mid-plane moves $`u + z\,\theta_y`$, $`v - z\,\theta_x`$ and $`w`$ (Section 19.2), so a laminate's kinetic energy per area, integrated through its plies, is

```math
T = \tfrac12 \left[ I_0 (\dot u^2 + \dot v^2 + \dot w^2) + 2 I_1 (\dot u\,\dot\theta_y - \dot v\,\dot\theta_x) + I_2 (\dot\theta_x^2 + \dot\theta_y^2) \right],
\qquad (I_0, I_1, I_2) = \sum_k \rho_k \int_{z_k}^{z_{k+1}} (1, z, z^2)\,dz,
```

with $`\rho_k`$ each ply's density; $`I_1`$ is zero where the mass is symmetric about the middle. Each field is the element's bilinear interpolation of its corners, so the element's mass is $`\int N_i N_j`$ times those terms over its plane, by the 2 by 2 Gauss rule, which integrates it exactly on a parallelogram. The rotation about the normal takes $`I_2`$ too, so every free freedom has mass; a plate's modes do not move it. The element's mass is turned into the global axes by the links of its stiffness (Section 19.2). The inertias are computed by `section_inertia`, and the element's mass is computed by `element_mass_facet`. The lowest modes solve $`\mathbf{K}\boldsymbol\phi = \omega^2 \mathbf{M}\boldsymbol\phi`$ on the free freedoms by shift and invert about zero (ARPACK), each freedom scaled by its own stiffness as the static solve scales it; a part that can move as a rigid body has a zero frequency and is refused. Each mode's effective mass along an axis is $`(\boldsymbol\phi^T \mathbf{M}\mathbf{r})^2 / (\boldsymbol\phi^T \mathbf{M}\boldsymbol\phi)`$, $`\mathbf{r}`$ a unit translation of every node that way, the supports' too: the mass a shake of the supports that way moves in that mode. Over all the modes they add up to the part's mass. They are computed by `natural_modes`.

<!-- code: section_inertia, element_mass_facet, natural_modes -->

A simply supported [0/90/90/0] square plate 200 mm wide and 0.5 mm thick vibrates at laminated plate theory's Navier frequencies, $`\omega_{mn} = \pi^2 \sqrt{(D_{11} (m/a)^4 + 2 (D_{12} + 2 D_{66}) (m/a)^2 (n/b)^2 + D_{22} (n/b)^4) / I_0}`$: its first at 64.77, 64.36 and 64.26 Hz on 12, 24 and 48 elements a side against 64.23 Hz, converging at the second order, and its fourth 1.7 % high at 24 (8 elements across each of its half waves). A cantilever strip 200 by 20 mm vibrates first at a beam's $`1.8751^2 \sqrt{EI / (m L^4)} / (2\pi)`$ with $`EI = b / d_{11}`$ within 1 %, and that mode carries 61.3 % of its mass when its root is shaken across it, as a beam's first mode does (`fea/tests/test_facet_modes.py`).

### 19.10 Buckling (`facet_modes.py`)

<!-- also: linear buckling, eigenvalue buckling, buckling load factor, critical load, geometric stiffness, stress stiffening, Euler buckling -->

A wall carrying membrane forces $`\mathbf{N} = (N_x, N_y, N_{xy})`$ in its plane stores, as it bends sideways, the work of those forces over the turn of its fibres:

```math
U_G = \tfrac12 \int_A \nabla w^T \begin{bmatrix} N_x & N_{xy} \\ N_{xy} & N_y \end{bmatrix} \nabla w \, dA ,
```

and likewise for its in-plane displacements $`u`$ and $`v`$. Its matrix is the geometric stiffness $`\mathbf{K}_G`$ of the forces a linear static solve leaves in the walls; a press softens the wall and a pull stiffens it. The loads times a factor $`\lambda`$ buckle the part where $`(\mathbf{K} + \lambda \mathbf{K}_G)\boldsymbol\phi = 0`$ has a solution $`\boldsymbol\phi \neq 0`$, its shape. Each element's forces are its centroid's (Section 19.4), its gradients its bilinear functions' at the 2 by 2 Gauss points, and it is turned into the global axes by the links of its stiffness (Section 19.2), its rows the $`u`$, $`v`$ and $`w`$ of its plane. The element's geometric stiffness is computed by `element_geometric_facet`. The factors solve $`\mathbf{K}_G \boldsymbol\phi = \mu \mathbf{K} \boldsymbol\phi`$ for the largest $`|\mu|`$ (ARPACK, $`\mathbf{K}`$ factored once, each freedom scaled by its own stiffness), with $`\lambda = -1/\mu`$: a negative $`\mu`$ is a factor of the loads as stated, the lowest first, and a positive one a factor of the loads reversed, a load that may come either way buckling the part at the lower of the two. Where the loads both press and pull, a search that holds a factor of the loads as stated widens until it holds as many as were asked for, or 80 of either sign. Where a pull dominates, every one it holds can be the loads reversed, however wide, and none of them says whether the loads as stated buckle the part (ADR-0202 amendment 6). The stiffness with the loads on it does: $`\mathbf{K} + \lambda \mathbf{K}_G`$ has as many negative eigenvalues as there are factors below $`\lambda`$, and as many negative pivots (Sylvester's law of inertia), so it is positive definite exactly where none has been passed. It is asked at 1000 times the loads, or 1000 times the lowest factor of the loads reversed where that is more; where it is positive definite there is no factor up to there, and the answer says so. Otherwise the same question, asked at factors halved in by their logarithms, closes on the lowest to within a ratio of 1.4, and from a $`\sigma`$ just under it $`\mathbf{K}_G \boldsymbol\phi = \nu (\mathbf{K} + \sigma \mathbf{K}_G) \boldsymbol\phi`$ is solved, $`\nu = -1 / (\lambda - \sigma)`$: the lowest factor's $`|\nu|`$ is then over $`1 / 0.4 \sigma`$, and every reversed one's under $`1 / \sigma`$. The question is computed by `positive_definite` and the factors are computed by `buckling_modes`. A factor is linear buckling's: the load at which a perfectly straight part would buckle, an upper bound for a real one, much above it for a curved shell, which is sensitive to its imperfections.

<!-- code: element_geometric_facet, positive_definite, buckling_modes -->

A simply supported [0/90/90/0] square plate 200 mm wide and 0.5 mm thick, pressed along x, buckles at laminated plate theory's $`N_{cr} = \pi^2 / b^2 \min_m [D_{11} (m b / a)^2 + 2 (D_{12} + 2 D_{66}) + D_{22} (a / (m b))^2]`$: 2.5, 0.59, 0.37 and 0.13 % high on 8, 16, 20 and 32 elements a side, converging at the second order, its second mode (two half waves) 1.5 % high at 20; a plate twice as long, on 40 by 20, 0.42 % high. A strip 200 by 20 mm clamped at one end and pressed along its length at the other buckles at Euler's $`P_{cr} = \pi^2 EI / (4 L^2)`$ with $`EI = b / d_{11}`$, 0.44, 0.13 and 0.05 % high on 10, 20 and 40 elements along it; pulled, it buckles at no factor of its loads, only of the loads reversed (`fea/tests/test_facet_buckling.py`).

### 19.11 Walls bonded face to face (`facet_shell.py`)

<!-- also: tie, tied contact, bonded contact, doubler, shell to shell tie, multi-point constraint, MPC, rigid offset, shell offset -->

Two walls bonded face to face are drawn each at its own mid-surface, the distance $`d`$ between them half the two laminates' thicknesses (ADR-0204). Each node of the wall bonded on is tied to the point under it on the other's element, its foot, at the element's place $`(\xi, \eta)`$, with the bilinear weights $`w_i`$ of its four corners there: the node moves with that point and the rigid lever $`\mathbf{d}`$ from the foot to it, and turns as the point turns,

```math
\mathbf{u}_s = \sum_i w_i (\mathbf{u}_i + \boldsymbol\theta_i \times \mathbf{d}), \qquad \boldsymbol\theta_s = \sum_i w_i \boldsymbol\theta_i ,
```

as Abaqus's tie between two shells (its rotations tied, its offset kept) and Ansys's bonded contact by constraint equations join them. The lever carries the offset's moment: a force on one wall's mid-surface reaches the other with the moment of the distance between them. The tied node's freedoms are not solved for: with $`\mathbf{u} = \mathbf{T}\mathbf{u}_k`$, $`\mathbf{u}_k`$ the freedoms kept, the solve is of $`\mathbf{T}^T\mathbf{K}\mathbf{T}\,\mathbf{u}_k = \mathbf{T}^T\mathbf{f}`$, a held freedom's reaction is $`\mathbf{T}^T(\mathbf{K}\mathbf{u} - \mathbf{f})`$ there (what it carries for the nodes tied to it too), and the modes and the buckling factors take $`\mathbf{T}^T\mathbf{M}\mathbf{T}`$ and $`\mathbf{T}^T\mathbf{K}_G\mathbf{T}`$ the same way. A tied node cannot be held: the wall it is bonded to is. The map is computed by `tie_transform` and `tied_space`.

A node held in its own axes (ADR-0169 amendment 18) is solved in them: with $`\mathbf{Q}`$ the node's axes as rows, its displacements and rotations in the part's axes are $`\mathbf{u} = \mathbf{Q}^T \mathbf{u}'`$, so a block $`\mathbf{R}`$ of $`\mathbf{Q}^T`$ for its translations and its rotations, the identity at every other node, maps the freedoms solved for onto the part's, $`\mathbf{T} = \mathbf{T}_{tie} \mathbf{R}`$ over the kept freedoms. A held freedom is then the node's own, and its reaction, found in the node's axes, is turned back into the part's by $`\mathbf{R}`$. A tied node is never held, so the two never meet at a node. The block is computed by `own_axes_transform`.

<!-- code: tie_transform, tied_space, own_axes_transform -->

Two strips of [0/90/0/90]s and [45/−45/0/0] IM7, 200 by 20 mm, bonded along their whole length on meshes that match, are the one strip of both stacks within 0.1 % at the tip, pulled, bent or both (each wall keeps its own transverse shear, the one strip the stack's), and vibrate and buckle as it does within 0.2 and 0.5 %. The meshes must match, node over node: a wall tied to a wall half as fine (two of its elements over each of the other's) bends 27 % too stiff, because between the coarser wall's nodes the finer cannot bend with its transverse shear near zero; tied to a wall about as fine whose nodes do not match, it errs up to 1.8 % at 20 elements along, less as both are refined (0.77, 0.23 and 0.07 % at 20, 40 and 80), and tied to one twice as fine, within 0.3 % (`fea/tests/test_facet_ties.py`).

### 19.12 Walls bonded through an adhesive layer (`facet_shell.py`)

<!-- also: adhesive layer, cohesive layer, bondline, film adhesive, peel stress, adhesive shear stress, shear lag, Volkersen, beam on elastic foundation -->

Walls bonded through an adhesive of thickness $`t`$, shear modulus $`G`$ and Poisson's ratio $`\nu`$ are drawn half their thicknesses and the layer's apart, and each node of the wall bonded on is held to the point under it by springs instead of a tie (ADR-0204 amendment 1). Each side's point is carried to the layer's middle by its wall's turn, at the levers $`r_s = h_s/2 + t/2`$ and $`r_m = h_m/2 + t/2`$ along the normal $`\mathbf{n}`$ from the wall under it, so the two faces move apart by

```math
\boldsymbol\delta = \big(\mathbf{u}_s - r_s\,\boldsymbol\theta_s \times \mathbf{n}\big) - \sum_i w_i \big(\mathbf{u}_i + r_m\,\boldsymbol\theta_i \times \mathbf{n}\big),
```

which is nothing in a rigid motion, and the layer passes the stress $`\boldsymbol\sigma = \big[k_t(\mathbf{I} - \mathbf{n}\mathbf{n}^T) + k_n\mathbf{n}\mathbf{n}^T\big]\boldsymbol\delta`$ with $`k_t = G/t`$ along the faces and $`k_n = (\lambda + 2G)/t`$, $`\lambda = 2G\nu/(1-2\nu)`$, across them (the modulus kept from spreading by the walls, as the repair's bond law, Section 12.1). With $`\boldsymbol\delta = \mathbf{B}\mathbf{q}`$ on the node's six freedoms and its four corners', each node adds $`A\,\mathbf{B}^T\mathbf{k}\mathbf{B}`$ to the stiffness, $`A`$ its share of the bonded area; the modes and buckling solves add it to $`\mathbf{K}`$, the layer's mass left out. The springs and the layer's stress are computed by `assemble_glue` and `glue_stresses`.

<!-- code: assemble_glue, glue_stresses -->

Two doublers on the faces of a pulled strip, the levers zero as in Volkersen's shear lag, carry the load in as $`\tau = A\sinh\omega x`$ with $`\omega^2 = (G/t)(1/E_d t_d + 2/E_s t_s)`$: the peak is 1.7, 0.44 and 0.11 % off at 20, 40 and 80 elements over a doubler, about $`0.12(\omega h)^2`$. A doubler bent at its end, on a strip held still, peels its layer as Hetényi's beam on an elastic foundation, $`\sigma = 2M_0\lambda^2`$ with $`\lambda^4 = k_n/4D`$: 1.9 and 0.5 % off at $`\lambda h`$ of 0.19 and 0.1, about $`0.5(\lambda h)^2`$. Made very stiff, the layer holds the faces together but not the walls' turns, and bonds as the tie of Section 19.11 within 0.5 % when the walls' transverse shear is stiff; with the plies' own it bends 2.7 % more, each wall shearing apart near the held end (`fea/tests/test_facet_glue.py`).

### 19.13 Plies that fail one after another (`facet_damage.py`)

<!-- also: progressive failure, progressive damage, ply discount, ultimate load, last ply failure, Hashin damage onset, failure after the first ply -->

With the loads as stated scaled by one factor $`\lambda`$, a ply face's stress is $`\lambda\boldsymbol\sigma`$, so each of Hashin's (1980) four indices in the ply's fibre axes, quadratic in the stress, reaches one at $`\lambda = 1/\sqrt{f}`$:

```math
f_{ft} = \Big(\frac{\sigma_1}{F_{1t}}\Big)^2, \quad f_{fc} = \Big(\frac{\sigma_1}{F_{1c}}\Big)^2, \quad f_{mt} = \Big(\frac{\sigma_2}{F_{2t}}\Big)^2 + \Big(\frac{\tau_{12}}{F_6}\Big)^2, \quad f_{mc} = \Big(\frac{\sigma_2}{F_{2c}}\Big)^2 + \Big(\frac{\tau_{12}}{F_6}\Big)^2,
```

fibre tension where $`\sigma_1 \ge 0`$ and compression where it is below, matrix tension where $`\sigma_2 \ge 0`$ and compression where it is below (Abaqus's form with $`\alpha = 0`$ and a transverse shear strength of $`F_{2c}/2`$, which leaves the compression mode its quadratic part alone). This is computed by `hashin_ratios`. The loads rise to the lowest factor at which an intact mode of any ply of any element is reached, over the ply's two faces at the element's four points; every mode reached there fails in its elements, and the ply keeps $`10^{-3}`$ of its $`E_2`$, $`G_{12}`$ and $`\nu_{12}`$ after a matrix failure and of all four after a fibre one (the ply discount), its strengths kept so a cracked ply may still break. The element's laminate is formed again from its plies as they are, and its transverse shear stiffness falls with the trace of its in-plane $`\mathbf{A}`$. The part is solved again at the same factor: what the load passed on by the failure brings to failure fails too, until nothing more does, and then the loads rise again. It stops where the work of the loads at the factor one, $`\mathbf{f}\cdot\mathbf{u}`$, has grown ten times since the start (a load path broken), where the solve finds the part free to move, where no ply is left to fail, or after 400 solves; the factor it stopped at is the ultimate load's. This is computed by `progressive_failure`. A strip in one state everywhere fails as laminate theory's ply discount says: [0/90/90/0], [0/45/-45/90]s and [±45]s, pulled and pressed, every failure's factor, ply and mode equal to 1e-6 the hand laminate's, written in the test on its own (`fea/tests/test_facet_damage.py`). A failure is smeared over its element, so where the stress peaks the path and the ultimate load depend on the element size.

Where a ply states its own transverse shear strength $`S_T`$, as a model read from a file may (ADR-0205 amendment 5), matrix compression is Hashin's whole form,

```math
f_{mc} = \Big(\frac{\sigma_2}{2S_T}\Big)^2 + \Big[\Big(\frac{F_{2c}}{2S_T}\Big)^2 - 1\Big]\frac{\sigma_2}{F_{2c}} + \Big(\frac{\tau_{12}}{F_6}\Big)^2,
```

linear and quadratic in the stress, so the factor it is reached at is the positive root of $`a\lambda^2 + b\lambda = 1`$, $`\lambda = 2/(b + \sqrt{b^2 + 4a})`$, with $`a`$ the two squares and $`b`$ the middle term at the loads as stated. With $`S_T = F_{2c}/2`$ the middle term is nothing and the form above is left.

<!-- code: hashin_ratios, progressive_failure -->

### 19.14 Plies that soften by their fracture energies (`facet_softening.py`)

<!-- also: crack band, fracture energy, damage evolution, softening, splitting along the fibres, elements along the fibres, mesh objective, characteristic length, Bazant and Oh, Lapczyk and Hurtado, ultimate load that settles -->

A ply discount drops a ply's stiffness at once over its whole element, so a failure that begins at a peak of stress gathers into the elements there and the load the part carries falls as they shrink (Section 20.13). Here each of Hashin's four modes, once reached, softens the ply until the energy it has released per unit of crack area is the mode's fracture energy $`G`$, the softening spread over the element's length $`L`$ across the mode's crack (Bažant and Oh's crack band, as Abaqus's damage evolution for Hashin's modes, Lapczyk and Hurtado 2007). The length is Oliver's (1989), the distance a crack through the element's middle opens over: $`L = 2A / (|\mathbf d_1\cdot\mathbf c| + |\mathbf d_2\cdot\mathbf c|)`$, $`A`$ the element's area, $`\mathbf d_1`$ and $`\mathbf d_2`$ its diagonals and $`\mathbf c`$ the unit vector along the crack, which runs across the ply's fibres in a fibre mode and along them in a matrix mode (ADR-0205 amendment 12). On a square straight to the crack it is the side, and on one turned 45 degrees the diagonal; the square root of the area, used before, charged the turned one 1.41 times the energy of the crack it carries. This is computed by `band_widths`. Each element's ply is read at its middle at the element's centroid, in its fibre axes, with the stress it would carry undamaged; each mode has an equivalent displacement and stress ($`\gamma_{12}`$ the engineering shear strain, $`\langle x\rangle`$ the positive part):

```math
\delta_{ft} = L\langle\sigma_1\rangle / E_1,\ \sigma_{ft} = \langle\sigma_1\rangle, \qquad \delta_{mt} = L\sqrt{\langle\varepsilon_2\rangle^2 + \gamma_{12}^2},\ \sigma_{mt} = \frac{L\,(\langle\sigma_2\rangle\langle\varepsilon_2\rangle + \tau_{12}\gamma_{12})}{\delta_{mt}},
```

and the compression modes the same with $`-\sigma_1`$, $`-\varepsilon_2`$, $`-\sigma_2`$. A fibre mode's displacement takes the effective stress over $`E_1`$, which is $`\varepsilon_1 + \nu_{12}\sigma_2/E_1`$, so that a ply pulled sideways too softens from its strength and not from $`\nu_{12}\sigma_2`$ under it (ADR-0205 amendment 12). This is computed by `ply_strains` and `equivalent`; the strains and stresses of all points of one ply together are computed by `read_plies`. At onset, index $`f`$, $`\delta_0 = \delta/\sqrt f`$ and $`\sigma_0 = \sigma/\sqrt f`$; the mode is gone at $`\delta_f = 2G/\sigma_0`$, on the straight softening line whose damage at $`\delta`$ is

```math
d = \frac{\delta_f\,(\delta - \delta_0)}{\delta\,(\delta_f - \delta_0)}, \qquad \frac{\delta}{\delta_0} = x(d) = \frac{\rho}{\rho - d\,(\rho - 1)}, \quad \rho = \frac{\delta_f}{\delta_0}, \qquad W(d) = \int_0^d x^2\,\mathrm d d' = \frac{\rho}{\rho - 1}\,\bigl(x(d) - 1\bigr),
```

$`W`$ the energy the line has released by $`d`$ over $`\sigma_0\delta_0/2`$ per unit of crack area ($`W(1) = \rho`$, that is $`G`$). This is computed by `reach_of` and `line_energy`. In a matrix mode $`G`$ mixes the mode I and mode II energies by the share of its work the shear takes. The ply keeps $`E_1(1-d_f)`$, $`E_2(1-d_m)`$, $`G_{12}(1-d_s)`$ and $`\nu_{12}(1-d_f)`$, $`d_f`$ and $`d_m`$ the larger of each pair's modes and $`1-d_s`$ the product of the four modes' $`1-d`$ (Abaqus's damaged stiffness), never less than $`10^{-6}`$ of each. This is computed by `softened`. The stress the modes are read with is Abaqus's effective stress, the damaged stiffness's stress over what each modulus keeps, so that a fibre crack's opening pulls nothing across through the Poisson's ratio it lost. This is computed by `effective_stress`. An element longer than $`L\,\delta_f/\delta_0`$ would snap back: its mode fails at once, as a ply discount, and the answer names the longest element that would soften. A mode reached with no opening of its own fails at once too (ADR-0205 amendment 7): a ply held from narrowing by the plies across it reaches matrix tension by $`\sigma_2 > 0`$ while $`\varepsilon_2 < 0`$ and $`\gamma_{12} = 0`$, so its $`\delta`$ at onset is the solve's rounding and no line can be drawn from it; an onset with $`\delta \le 10^{-9}\,L\,\lVert\varepsilon\rVert`$ is taken as such.

The damage comes in teeth, as a sequentially linear analysis does (Rots and Invernizzi): tooth $`i`$ leaves a fibre mode $`1 - d_i = 0.8^i`$ of its stiffness and a matrix mode $`0.3^i`$, and the last tooth, the one that would leave $`10^{-3}`$ or less, leaves $`10^{-6}`$ (31 and 6 teeth). What a broken ply keeps, $`r`$ of $`E_1`$, pulls $`r E_1 w / L`$ across its open crack, $`w`$ the opening: with $`r = 10^{-3}`$ that grew as the crack ran and as the elements shrank, and a 5 mm centre crack read up to 38 % over fracture mechanics by the time it had grown 2 mm in elements of 0.05 mm (ADR-0205 amendment 12); from $`10^{-5}`$ down the load no longer depends on it. The part is linear at any fixed damage, so each step solves it once at its loads (or moves) as stated and finds the factor $`\lambda`$ on them at which the next tooth is reached anywhere: a fresh mode at Hashin's onset, a softening one where $`\delta`$ reaches the place set for its next tooth. Every fibre tooth reached within 0.2 % of that factor is taken, and every matrix tooth within 3 %, and the part solved again (taking fibre teeth within 1 or 3 % halves the solves but puts the centre crack up to 5 and 7 % off; matrix cracks spread over many elements and do not set the ultimate load alone); there are no iterations, so nothing can settle while a crack is still running. A fibre crack starts along one line across the fibres (ADR-0205 amendment 2): of the elements that reach a fibre mode for the first time in a step, only those whose centres lie within half the first one's length of the plane through it across its ply's fibres start, and the rest follow as the crack loads them. A part in one state all over reaches the mode in every element together; softened all together, one row behind another along the fibres, nothing would unload and the softening would be spread over the part instead of gathered into a crack. The energy the part gives up at a step, its moves held (under loads, $`C`$ the compliance $`\mathbf f\cdot\mathbf u_1`$ before and $`C'`$ after),

```math
\Delta\Pi = \tfrac12\,\lambda^2\,C\,(1 - C/C'),
```

is shared among the teeth taken as each would release it at a held strain, $`x^2\,\Delta d`$, and each mode's next tooth is placed where, released in the same proportion, its energy reaches $`W`$ at that tooth's damage; the last tooth takes the rest of $`G`$. A tooth is never placed above 0.999 of the mode's stress at onset, $`x \le 0.999/(1-d)`$ (ADR-0205 amendment 2): a softening mode does not carry its strength again. Where nothing unloads into the mode the energy alone places the next tooth higher, the more so the shorter the element against $`L\,\delta_f/\delta_0`$: a strip of 0 degree plies under a force, its elements a tenth of that length, read 779.5 N/mm where its strength is 600, and reads 600 with the two rules of this amendment. Teeth placed on the line itself release more than $`G`$ (about 20 % more with teeth of 0.6 and 9 % with teeth of 0.8 on a pulled strip, as a bar in series with the rest of the strip says to the digit), because the rest of the part unloads into the band as it softens at a held move. A strip pulled through one weak row takes its fibres' fracture energy times its section to 0.1 % on elements of 1 and 0.5 mm and teeth of 0.6 and 0.8, its force halves at the same move on both meshes, and its peak is its strength (`fea/tests/test_facet_softening.py`).

The load a part breaks at is not the curve's highest tooth where a break grows (ADR-0205 amendment 12): each new element of a break needs a peak of load, which is the mesh's and shrinks with it. The load that does the same work over one step of the break is not,

```math
P_b = \sqrt{\frac{2\sum_i \Delta\Pi_i}{\sum_i (C_{i+1} - C_i)}},
```

the sums over the curve's points from where an element's fibres begin to break to where the next one's beside it do, and at least until the cracks have taken the energy of all the fibres that began with it: a laminate's plies break through one element together. The next need not begin beside it. Where matrix cracks and crushing spread round a hole the break goes on at another place, and only the energy says when the step is over. The cracks' work goes to every end of the break that runs, whether or not they began together: such a step takes the energy of one element of every other end that began inside it as well, and is not over before an end still running as it began, so that every end that runs goes on by one element. Two fibre modes of one ply within $`E_1 G/X^2`$ of each other are one end, further on. Over one end's energy alone it would be half a step, read near its peak, and the load too high. A step the run ends inside is not read. A fibre break that begins by itself is read at the load it begins at: none begun before it within $`E_1 G/X^2`$, $`X`$ the fibres' strength, and no end begun before it still running. A break that begins far off while another runs meets a load that rises and falls with the other's teeth, and what it begins at is one of those peaks. A load at which every fibre break begun rests, none going on for now, is one the part holds, and it is read too; where the plies split as it is held, the split's own teeth stand over it, so it is read by the same work over the energy of the matrix cracks that began last, never over the point's own load, and not at all where the run ends inside that step (ADR-0205 amendment 13). The largest of these, and of the loads before any fibre broke, is the load. This is computed by `breaking_load`, `split_load`, `steps_over`, `same_end`, `begun_inside`, `energy_begun` and `same_work`. A tooth stands over the straight line it follows, so the row of elements beside a break, on the same fibres, reads more stress than the break passes: a fibre mode begins there at 1.05 times its strength, or row after row would spend its energy on one crack. This is computed by `on_its_fibres`.

Under loads the damage the answer reads is the state where that load is read; the part has given way once, its fibres breaking, a fibre mode's tooth is reached only below 0.8 of the largest tooth, or the load $`P_b`$ over the last steps, as many as took the energy of the last fibres to begin, is under 0.8 of it (a crack's teeth dip the load a little as it runs, and a part under its loads does not follow its curve back up from a deep fall), or once it is ten times softer than at the start. Matrix cracks alone dip the curve too as they run across a ply, but they stop where the fibres still carry the loads and the curve rises again: on the skin panel, stopping at their dips gave 9.5 to 10 times its load where its fibres break at about 14. One matrix tooth far down does not end the run either: a ply crushed across its fibres cracks again at next to no load, for next to no energy, and the loads climb on. The fall by its work is computed by `fallen`. A mode first reached on a dip, as cracks run on at the load the part holds, is listed at that load. Under a support's moves alone the force is the one the moves work against, $`P = \lambda\,\mathbf r_1\cdot\bar{\mathbf u}`$ over the stated moves $`\bar{\mathbf u}`$ ($`\mathbf r_1`$ the reactions of the solve at the moves as stated), and the ultimate is the move at the largest force. The curve is followed until one of three ends (ADR-0205 amendment 2). The part is ten times softer than at the start and every crack started has opened. It is then in two, unless plies still whole hold more than half of the work $`\mathbf r_1\cdot\bar{\mathbf u}`$: all of $`\int \boldsymbol\varepsilon^{\mathsf T}\bar{\mathbf Q}\,\boldsymbol\varepsilon\,dV`$ in a ply no crack has begun in, and $`\int E_1 \varepsilon_1^2\,dV`$ in one only its matrix has cracked. An unsymmetric laminate whose cracked plies leave the load to plies off its middle bends, ten times softer and not in two, past what small displacements follow, and the run says so in place of a largest force (amendment 8, computed by `unbroken_share`; the next end is read the same way). Or it is that soft, the cracks that ran in the last step have opened, and the next tooth would be reached only by moving the supports further than they have been: the cracks left part open in what unloaded are not opened by pulling the broken part on by its plies' residual stiffness, which is a device of the solve and carries nothing (followed on, a cross ply strip with one weaker row read the stronger rows' strength at 26 times the move). Or, with fibres breaking, the curve has turned back under the move of its largest force and the force is under half the largest (`fell`, which a caller may set): the cracks run with the supports held, as in a test machine that holds its grip, and the rest of the fall is not followed. Matrix cracks dip the force and never end the run alone. A laminate strip free to narrow, pulled by its grip, cracks and breaks at laminate theory's moves and forces on two meshes (the first crack to $`10^{-4}`$, the largest force to $`10^{-3}`$), and the same strip under a force carries the same largest force; with grips that hold its width its fibres break at the grips' corners a few per cent sooner, a value that moves with the mesh as any corner's does (`fea/tests/test_facet_softening.py`). A sharp centre crack across the fibres of a wide plate, its process zone ($`E'G/\sigma_0^2`$, about 0.6 mm, $`E'`$ the orthotropic plate's crack-opening modulus) over several elements, breaks at the load of a line crack whose breaking zone softens in the same straight line (Barenblatt; Dugdale; worked apart from the solver, no elements): of what linear elastic fracture mechanics gives a sharp crack (Sih, Paris and Irwin's orthotropic $`G = \pi a\sigma^2 C`$ with the secant width correction) that is 0.976 at half-length 5 mm and 0.994 at 20 mm, and the crack band reads 0.967, 0.972 and 0.976 on elements of 0.2, 0.1 and 0.05 mm, and 0.991 and 0.995 on elements of 0.2 and 0.1 mm. As the crack grows in even elements the load falls, and at each step is within 0.8 % of fracture mechanics for the crack as long as it then is; where it has run on into elements more than twice as large it is up to 4.6 % over that, by when it is under the largest load, which is the one read (`fea/tests/test_facet_softening.py`). The secant iterations this replaced settled while the crack's front crept on an element an iteration, and gave 2.8 times that load. The first ply failure is Hashin's over the ply's two faces at the element's four points, as Section 19.13 reads it; a ply softens from where its element's middle reaches a mode, at or above it. A strip in one state everywhere, its plies softening by the published energies, gives way within 0.6 % of laminate theory's last ply failure (`fea/tests/test_part_progressive.py`). This is computed by `soften_to_failure`.

A ply loaded along its fibres splits along them from a hole's side, and a crack band follows the split only where a row of elements lies along it (ADR-0205 amendment 13). A flat wall whose plies' fibres all lie along or across one direction, with a hole or a notch that cuts them, is therefore meshed in rows along that direction, if a ply of it is weaker across its fibres or in shear than half its fibres' strength, so that it can split. At each tip, where the edge reaches furthest across the fibres with radius $`R`$, one row has its middle at $`0.975\,R`$, where a split runs at the least load. The rows beside a tip are $`h`$ high,

```math
h = \min\bigl(\max(0.035\,R,\ 0.1\,\ell),\ 0.275\,\ell\bigr), \qquad \ell = \min\left(\frac{2G_I E_2}{F_{2t}^2},\ \frac{2G_{II}G_{12}}{F_6^2}\right),
```

$`\ell`$ the shortest length a split of the plies softens over, and no more than the element size asked for. The elements there are $`2h`$ long, and those over the tip lie right over those of the line above it. Away from the tips each element along the rows is 10 % longer than the one before, up to the least of the element size asked for, $`1.5\,\ell`$ and $`12\,h`$, and each row 15 % higher, up to that size: a split that runs there is under way, and its band need no longer be fine enough to start it. A line of the rows that would pass a corner of the wall's outline within a quarter of a strip is moved to the corner, so that no element is squeezed between the two (`_at_corners`). This is computed by `rows_of`, `reaches`, `split_length` and `lay`. A split sheared along the rows takes the plies' sliding energy per unit of split. A ply across the rows has its own crack across them, over which $`L`$ is the element's length and not its height, so the shear's share of its energy is multiplied by $`L/h`$ there: elements three times as long as high would charge the split a third too little. This is computed by `longer_than_high`. In such walls a matrix mode leaves $`0.6^i`$ of its stiffness in place of $`0.3^i`$, and only the matrix teeth within 1 % of the lowest factor are taken with it: two or three rows beside a hole reach their strength within a few per cent of the load, and the split keeps to the row that softens first. For the same reason a split begins at 1.1 times its strength in the rows beside a tip that are not its own. This is computed by `harder`. A run on such a mesh has given way once the load that does the work of its last 100 steps, $`\sqrt{2\sum E_i/\sum\Delta C_i}`$ with $`E_i`$ the energy step $`i`$ gave up and $`\Delta C_i`$ the compliance it added (`worked_at`), and the load now are both under 0.7 of the largest: the splits have run off, and the rest of the fall is not followed. Where the part cannot be meshed so, or a job's solve on such a mesh has taken more work than it is given, it is meshed in rings round its holes, and the answer says why and that the load may read high. Only a plate of a kind held against an independent calculation (`of_a_checked_kind`) is said to read within 5 %.

Each step changes the laminates of the few elements a crack runs through, so the steps are not solved afresh (ADR-0205 amendment 6). The stiffness of the elements that changed is formed again and the difference added, and the equations are solved with the last factors and that difference (Woodbury's formula). With $`\mathbf K_0`$ the stiffness last factored, $`S`$ the freedoms whose stiffness has changed since and which a load has reached, $`\mathbf D`$ the change of the stiffness there and $`\mathbf G`$ the part of $`\mathbf K_0^{-1}`$ at $`S`$, the solution of $`(\mathbf K_0 + \mathbf D)\,\mathbf x = \mathbf r`$ is

```math
\mathbf x = \mathbf K_0^{-1}(\mathbf r - \mathbf D\,\mathbf y), \qquad (\mathbf 1 + \mathbf G\,\mathbf D)\,\mathbf y = \bigl(\mathbf K_0^{-1}\mathbf r\bigr)_S ,
```

one substitution a step, and one more for each freedom the first time it is met, for its column of $`\mathbf G`$. The answer is put back into the equations and corrected until the residual is $`10^{-12}`$ of the loads', about what a direct solve leaves. The stiffness is factored again past 6 corrections, and before that where one solve costs more than the solves since the last factorisation did on average, that factorisation's own cost, about 40 substitutions, counted with them (`FACTOR_WORTH`). Under moves, once fibres are breaking and the force has stayed under its largest for as many steps as reaching it took, 300 at least, the run asks whether it still falls (ADR-0205 amendment 12). Where the largest of its last 32 teeth is over 0.9 of the largest force it hangs, and the run ends: the break has spread over many rows of elements, which elements much shorter than about a third of the fibres' snap-back length allow, and the largest force is said to be at least the one found. Where it falls it is followed until it is under 0.8 of the largest, for three times as many steps at most. This is computed by `SteppedShell`.

A run is stopped by the work it has taken and never by the clock, so that one part has one load however busy the machine is (ADR-0205 amendment 14). With $`n_e`$ elements of $`p`$ plies, $`f`$ the freedoms factored and $`s`$ those at $`S`$, its work after $`N`$ solves is counted as

```math
w = 1.5\times10^{-3}\,n_e + N\,n_e\,(4.5 + 0.4\,p)\times10^{-6} + f\,(0.1\,n_s + 0.12\,n_c + 50\,n_f)\times10^{-6} + 0.14 \sum (s/1000)^3 ,
```

$`n_s`$ the substitutions, $`n_c`$ the columns of $`\mathbf G`$ and $`n_f`$ the factorisations. The shares were fitted to 13 runs of plates of 3,120 to 22,400 elements, and one unit is about a second of one processor with nothing beside it. On elements laid along the fibres a run has 330 units, and past them the part is meshed in rings. A run past its work raises `TooMuchWork`. The matrix arithmetic is held to one processor (`one_processor`), which is quicker for blocks this small and takes the sums in one order however many processors there are.

The rings' mesh is the same at every run as well. Gmsh smooths a mesh in an order of its nodes that changes from process to process, which leaves them up to 3 millionths of a metre apart; the cracks then come in another order, and the load moved by up to 3 % on a plate 36 mm wide with a hole of 6 mm. So a part whose plies are followed is meshed without that smoothing, its nodes numbered by where they lie, moved in that order by Gmsh's relocation and rounded to a nanometre; walls laid in rows along their fibres are left as they are laid. This is computed by `_smoothed_in_order`.

<!-- code: SteppedShell, _smoothed_in_order -->

Fracture energies may instead be stated for Hashin's four modes, as a file's damage evolution states them (`Energies.by_mode`, ADR-0205 amendment 5): matrix tension then takes its own energy whatever share of its work the shear does, in place of the mix of the opening and sliding energies, and matrix compression takes the fourth.

<!-- code: ply_strains, effective_stress, equivalent, read_plies, softened, reach_of, line_energy, soften_to_failure, unbroken_share, band_widths, breaking_load, split_load, steps_over, same_end, begun_inside, energy_begun, fallen, same_work, on_its_fibres, longer_than_high, rows_of, reaches, split_length, lay, harder -->

## 20. A part's walls solved on our own shell (`part_shell.py`)

Section 15's mesh solved by Section 19's shell instead of CalculiX's, and answered in the same part-result. Since the switch (Section 20.8, ADR-0182 amendment 4) a part's answer comes from this shell, except a part with a hole, which CalculiX answers (Section 15); CalculiX solves the same mesh as the twin that checks the answer (Section 20.6).

### 20.1 The mesh and the laminates

The part's mesh is Section 15.1's: quadrilaterals of the element size, cut where walls meet, each listed counterclockwise about its normal out of its wall's side A. Section 15 promotes them to eight-node elements by adding a node at the middle of each edge, after the corner nodes; our shell takes the corners alone, so its elements are the same quadrilaterals and its $`z`$ points out of side A, as the engine's does for the plies listed side B first (Section 15.2). A region's laminate is its plies' $`\mathbf{A}`$, $`\mathbf{B}`$ and $`\mathbf{D}`$ from the engine and $`\mathbf{H}`$ from the plies' equilibrium (Section 4), with the out-of-plane constants Section 15.2 writes for CalculiX, $`G_{13} = G_{12}`$ and $`G_{23} = E_2 / 3`$ or as the setup's own material states them. Each element's $`x`$ axis is its region's 0 degree direction projected onto that element's own plane (Section 19.1), so a fibre lies where the rule of Section 15.3 puts it at every element rather than at its orientation group's mean normal. The model is computed by `our_shell`, and a region's laminate is computed by `section_of`.

<!-- code: our_shell, section_of -->

### 20.2 Loads and supports

Every load becomes nodal forces on the corners. An edge force is spread over its edges' whole length, half of each element edge's share to each of its ends. A point force goes on the element that holds its point (Section 15.4), each corner taking its bilinear shape function there,

```math
N_1 = \tfrac14 (1 - \xi)(1 - \eta), \quad N_2 = \tfrac14 (1 + \xi)(1 - \eta), \quad N_3 = \tfrac14 (1 + \xi)(1 + \eta), \quad N_4 = \tfrac14 (1 - \xi)(1 + \eta),
```

which is the point Section 15 finds, since an eight-node element with straight edges and its middle nodes halfway maps $`(\xi, \eta)`$ to the same place. The forces add up to the force, and their moment is the force's at its point. A pressure is Section 19.4's consistent forces over each element's plane, pushing toward side B when it pushes on side A. Each load states the total it put on. The nodal forces are computed by `our_loads`, and the shape functions are computed by `bilinear`. A clamped node is held in all six freedoms, a pinned node in its three translations, in the global axes; a node of a simply supported edge of either kind in the freedoms Section 15.4 chooses, in the part's axes or in its own; a node on two supports' edges takes the stronger hold and is counted with the first support that lists it, as Section 15 counts it, but for a node of a support that moves its edges: where every other support at it holds none of the translations the move sets, it is counted with the moving support whichever is listed first and takes its move, as the corner where a symmetry edge meets a moved end must (ADR-0193 amendment 6). The holds are computed by `our_holds`.

<!-- code: our_loads, bilinear, our_holds -->

### 20.3 The solve and its answer

The shell is solved as Section 19.4 says, computed by `solve_on_our_shell`, and once meshed and checked by `solve_model`, which the part flow's solve calls when our shell answers; a part its supports leave free, or an element too warped for a flat element, is refused in Section 15's plain words, computed by `solve_refusal`. Each middle node of Section 15's mesh moves as the mean of its edge's two corners, as the bilinear element moves along its edge, so whatever reads a part's solve reads this one. Every ply's faces are read at each element's four Gauss points (Section 19.5), with the curvature recovered across the elements of one wall and one laminate (Section 19.8), and given in Section 15.5's form: the plies counted from side A, a ply's bottom face (side B's) before its top. A wall's lowest strength ratio, its ply, its place and its mode are read as in Section 15.5, at its Gauss points, at its free edges (Section 20.5) and at its clamped edges (Section 20.13); a wall nothing stresses has none. The answer is computed by `read_our_answer`.

A support's force and moment come from the solve itself: the reactions $`\mathbf{K}\mathbf{u} - \mathbf{f}`$ at its held freedoms, the loads put straight onto a held node already taken off,

```math
\mathbf{F} = \sum_{n} \mathbf{R}_n, \qquad \mathbf{M} = \sum_{n} \left[ (\mathbf{x}_n - \mathbf{c}) \times \mathbf{R}_n + \mathbf{C}_n \right],
```

with $`\mathbf{R}_n`$ and $`\mathbf{C}_n`$ the reaction force and couple at node $`n`$ and $`\mathbf{c}`$ the middle of the support's edges. There is no expanded brick to integrate (Section 15.6) and no printed reaction to compare with: the supports balance the loads' forces and their moments about the part's middle to $`10^{-7}`$ of the forces and moments added up, roundoff (Section 20.11: $`10^{-9}`$ before meshes were refined past a wall's thickness), or the check says by how much they do not. The reactions are computed by `our_reactions`.

<!-- code: solve_on_our_shell, solve_model, solve_refusal, read_our_answer, our_reactions -->

### 20.4 Beside CalculiX

The product's example wing, clamped at its root under 0.5 kPa of lift on its lower skin, solved by both on one mesh and compared by the twin check (Section 20.6): at 30 mm elements (2,709) every node moves as CalculiX's within 0.20 % of the largest movement, and at 15 mm (9,600) within 0.056 % (0.34 % and 0.09 % with the bilinear membrane). Away from supports, joints and free edges the ply faces' stresses agree within 0.23 % of the largest at the median (0.071 % at 15 mm), 1.1 % at the 95th percentile (0.27 %) and 4.5 % at the most (1.7 %); with the element's own curvature, before it was recovered (Section 19.8), they agreed within 0.22 % (0.080 %), 1.1 % (0.41 %) and 6.2 % (2.4 %). Each skin's and spar's lowest strength ratio lies at the clamped root where a skin meets a spar and reads 3 % to 6 % higher on ours at both sizes, both falling as the mesh is refined, which a support's corner does; where a rib meets a skin ours reads 15 % to 22 % higher at 30 mm and 7 % to 8 % at 15 mm (Section 20.8). Our solve took 2.6 s at 15 mm, against CalculiX's 21.5 s, on the same computer; meshing and reading take the same few seconds for both.

### 20.5 The stress at a free edge

A wall's stress peaks at its free edges: at a hole's edge, where the load turns round the hole, and at the edge of a web bent in its own plane. The Gauss points lie a fifth of an element inside the edge (at $`1/\sqrt3`$ of the half-length from the middle), so read there the peak is low and the strength ratio high, on the unsafe side: 74 % high for a web one element deep, 3.7 % at a quasi-isotropic hole with 64 elements round it and 11.6 % at a cross-ply one with 128. So each element with a corner on a free edge, a side no other element shares, is also read at that corner: its own strain there, the incompatible modes' included, and the curvature recovered at the corner (Section 19.8), through its plies as in Section 19.5, and the elements of one laminate that meet at the node averaged, as a solver's nodal stress is. The free edges' nodes are computed by `free_edge_nodes`, and the faces at them are computed by `edge_faces`. An element with a node a support holds or a force is put on is not read there: at a support's corner or a force's point the stress grows as the mesh is refined. A wall's lowest strength ratio is the lower of its Gauss points' and its free edges'; read at an edge, the answer says so (`at_free_edge`) and names the hole when the edge is one of the map's holes, a node of the hole's wall within the hole's span of its centre (`at_hole_edge`), which is computed by `hole_of`.

<!-- code: free_edge_nodes, edge_faces, hole_of -->

At a hole's edge the corner's own strain closes on the edge's stress only at first order as the hole's ring is refined (Section 20.9), so since ADR-0182 amendment 8 a hole's edge is read from the sides along it instead. A free edge carries no force and no moment across it: with $`n`$ across the edge and $`t`$ along it, $`N_{nn} = N_{nt} = M_{nn} = M_{nt} = 0`$, so the laminate's state at the edge is one force per length and one moment along it, $`\mathbf{N} = N_{tt}\,\boldsymbol{\tau}`$ and $`\mathbf{M} = M_{tt}\,\boldsymbol{\tau}`$ with $`\boldsymbol{\tau} = (c^2,\ s^2,\ cs)`$, $`c`$ and $`s`$ the cosine and sine of the side's direction in its element's axes. $`M_{nt} = 0`$ holds in the first-order shear theory our shell solves (Section 8) and on the laminate's edge face, where no shear acts; classical plate theory moves it into its edge shear force instead. A side from node $`a`$ to node $`b`$, of length $`L`$ and direction $`\mathbf{t}`$ on an element of normal $`\mathbf{n}`$, gives two of the laminate's strains from its nodes' displacements $`\mathbf{u}`$ and rotations $`\boldsymbol{\theta}`$: the stretch along it and the curvature along it, the turn of the normal $`\boldsymbol{\theta} \times \mathbf{n}`$ from end to end,

```math
\varepsilon_{tt} = \frac{(\mathbf{u}_b - \mathbf{u}_a)\cdot(\mathbf{x}_b - \mathbf{x}_a)}{L^2},\qquad
\kappa_{tt} = \frac{\mathbf{t}\cdot\big((\boldsymbol{\theta}_b - \boldsymbol{\theta}_a)\times\mathbf{n}\big)}{L}.
```

With $`\begin{bmatrix}\mathbf{a} & \mathbf{b}\\ \mathbf{b}' & \mathbf{d}\end{bmatrix} = \begin{bmatrix}\mathbf{A} & \mathbf{B}\\ \mathbf{B} & \mathbf{D}\end{bmatrix}^{-1}`$ in the element's axes,

```math
\begin{bmatrix}\varepsilon_{tt}\\ \kappa_{tt}\end{bmatrix} =
\begin{bmatrix}\boldsymbol{\tau}^{\mathsf T}\mathbf{a}\boldsymbol{\tau} & \boldsymbol{\tau}^{\mathsf T}\mathbf{b}\boldsymbol{\tau}\\
\boldsymbol{\tau}^{\mathsf T}\mathbf{b}'\boldsymbol{\tau} & \boldsymbol{\tau}^{\mathsf T}\mathbf{d}\boldsymbol{\tau}\end{bmatrix}
\begin{bmatrix}N_{tt}\\ M_{tt}\end{bmatrix},\qquad
\boldsymbol{\varepsilon}^0 = \mathbf{a}\boldsymbol{\tau}N_{tt} + \mathbf{b}\boldsymbol{\tau}M_{tt},\quad
\boldsymbol{\kappa} = \mathbf{b}'\boldsymbol{\tau}N_{tt} + \mathbf{d}\boldsymbol{\tau}M_{tt},
```

and the plies' faces at the side's middle follow as in Section 19.5. The faces at a hole's sides are computed by `hole_edge_faces`: a side is a hole's when both its ends lie on that hole (`hole_of`), and a side with an end held or a force on it is not read. The rest of a wall's free edges keep their corners' reading. The nodes' displacements and rotations close at second order as the ring is refined, and so does the stretch of a side between them: on the open-hole plate of Section 20.9, [0/45/0/-45]s pulled in its plane read its lowest ratio at 64 elements round the hole 4.1 % above Lekhnitskii's closed form at its corners and 1.0 % above from its sides; [0/90]2s bent, 24 % and 4.9 % above what finer meshes settle on.

<!-- code: hole_edge_faces -->

### 20.6 The twin check

<!-- also: second solver, checked, check, agree, agrees -->

Our shell and CalculiX's are solved on one mesh (the part's job, once our answer is written, and the studio tool's `part-solve --shell twin`) and compared: the second solver's check of a part's answer, the largest difference of the nodes' displacements over CalculiX's largest movement, and every ply face's stress at the same Gauss point, the faces matched by element, point, ply and face (computed by `face_keys`), the largest component's difference over CalculiX's largest stress. The stresses are compared away from the features where the two shells differ by design, two elements or more from a node a support holds, a node a force is put on, a node two walls share and a node on a free edge (computed by `near_features`). At a support's corner and a force's point the stress grows with the mesh. CalculiX joins walls through its expanded bricks and ours through rigid links and the drilling penalty, beside a fold its grip (Section 19.3). That grip was first found by meeting CalculiX's expanded shell on a box of off-axis plies, so on folds between such walls the check's agreement is no independent evidence of how firmly they are joined; it remains a check of everything else. Beside a free edge CalculiX's expanded shell departs from laminate theory where plies lie at an angle (Section 20.7). The check passes when the displacements are within 1 % and the 95th percentile of the stresses within 5 %; it is computed by `twin_check`. Its sentences name no tool: what it found, and where the two are not compared and why, in the words of the edge plies' warning (ADR-0169 amendment 7), so a difference beside a free edge is never read as a fault of the answer. Where every element lies within two of a feature it compares the displacements alone and says so. In the part's job CalculiX solves our answer's mesh and setup, nothing meshed again, and the check joins the answer's checks; where CalculiX cannot solve it there (not installed, out of time, a mesh past its ceiling), the check says it was not run and why, never as a pass, and the answer stands. That is computed by `second_solver_check` and `twin_not_run`. On the example wing at 30 mm it reads 0.20 % on the displacements (0.34 % with the bilinear membrane) and 0.23 %, 1.1 % and 4.5 % at the median, the 95th percentile and the largest of 15,360 faces.

<!-- code: near_features, face_keys, twin_check, second_solver_check, twin_not_run -->

A wall thick for a shell is not compared either (ADR-0182 amendment 7). CalculiX's composite shell is one twenty-node brick through the laminate, and it is stiffer in the shear through the thickness than the first-order theory our shell keeps (Section 8), more so as that shear takes a larger part in the bending. How large a part is read from our own solve, as a coupon's is (Section 8.7): the energy stored in that shear over the energy stored in bending, summed over a wall's elements at their centroids, and over the whole part, computed by `shear_shares`. A wall whose share is 0.05 or more, the limit past which the coupon's result says its laminate is thick for a shell (ADR-0053 amendment 5), has its ply stresses left out of the comparison; a part whose own share is 0.05 or more has its displacements left out; and a part with nothing left to compare is said not checked, with why. A [0/90/0/90]s IM7/8552 plate clamped on its four edges under a pressure, 20 elements across, measured:

| Thicknesses across | Share | Our largest deflection over the second solver's |
|---|---|---|
| 100 | 0.020 | -0.08 % |
| 40 | 0.12 | +1.3 % |
| 20 | 0.47 | +5.2 % |
| 10 | 1.79 | +13.8 % |
| 5 | 6.7 | +21.2 % |

Our shell there is the plate's first-order shell, its shear stiffness through the thickness from the plies' equilibrium (Section 8); the second solver's brick bends less as the share grows, so the twin would have failed on the plates 40 thicknesses across and thicker and blamed the answer. The example wing's inner ribs, bent across their 47 mm depth, store 17 % and are not compared; its skins and spars mostly stretch and have no share.

<!-- code: shear_shares -->

### 20.7 The mesh our shell needs

Measured against closed forms, at the part flow's own rule (Section 15's mesh check: 64 elements round a hole, 32 to a full turn of a curve, 2 across a wall):

- A hole. A 10 mm hole in a sheet 200 mm square, pulled along x, a quarter by symmetry, IM7/8552 plies 0.18288 mm thick, rings growing 1.1 times outward from square elements at the edge. The lowest strength ratio round the edge, read at the edge, against Lekhnitskii's stresses round an infinite sheet's hole put through the engine's plies (`tools/lekhnitskii_hole.py`; "+" reads high, on the unsafe side; the finite sheet adds about 0.25 %):

| Laminate | Peak hoop stress over the applied | 32 round | 64 round | 128 round | 256 round |
|---|---|---|---|---|---|
| [45/0/-45/90]s | 3.0 | +0.4 % | -1.0 % | -1.1 % | -1.0 % |
| [±45]2s | 3.2 | -0.2 % | -0.1 % | -0.5 % | -0.8 % |
| [0/45/0/-45]s | 3.5 | +15.2 % | +6.8 % | +3.1 % | +1.2 % |
| [0/90]2s | 5.5 | +21.5 % | +7.8 % | +1.8 % | -0.4 % |
| [0]8 | 7.5 | +97 % | +51 % | +30 % | +17 % |

  At 64 round the edge reads within about 1 % where the peak is 3.2 times the applied stress or less; a sharper peak takes more elements, and a unidirectional sheet's more than a part's mesh holds. CalculiX's expanded shell on the same meshes, read at its Gauss points, read the quasi-isotropic hole 8.6 % low at 64 round and 20 % low at 256, and the [0/45/0/-45]s 30 % and 59 % low: it departs from laminate theory as the mesh is refined, its expanded brick letting the angle plies slide against each other at the hole. It read the cross-ply 24.7 % high at 64 and 2.8 % high at 256.
- A curve. 32 elements to a full turn read a tube's hoop force 0.48 % low (the polygon's $`\cos(\pi / m)`$) and its bending at a clamp within 0.35 % of the end moment; 16 read 1.9 % and 2 %.
- A wall bent in its own plane. One element across is enough for its stiffness (within 0.6 %, Section 19.7) and, read at the edge, for its stress (within 0.6 %); two across read a box beam's side walls 0.4 % flexible against 9.6 % with the bilinear membrane.

So the part flow's rule holds for our shell at curves and across walls, and at a hole whose peak is not much sharper than a quasi-isotropic laminate's. A sharper peak needs its hole's rings refined until the answer settles, by the open-hole coupon's rule (ADR-0030 amendment 13), which runs on our shell since ADR-0182 amendment 8, its hole's edge read from the sides along it (Sections 20.5 and 20.9). The table above reads each hole at its elements' corners, as our shell did before.

What our shell does not do yet, or has not been measured to do:

- A hole whose peak is sharper than 3.2 times the applied stress, at the part flow's 64 elements round, read at the corners: it reads 7 % to 51 % high, on the unsafe side (the table above). Read from the sides and refined, Section 20.9.
- A curved wall coarser than 32 elements to a turn: 16 read a tube's hoop force 1.9 % low and 8 read it 7.6 % low.
- A thick laminate: the element is the flat shell's first-order shear deformable one (Section 8), with $`\mathbf{H}`$ from the plies' equilibrium; how far it departs from three-dimensional elasticity as a wall thickens has not been measured on this shell.
- An unsymmetric laminate where walls meet at an angle: the rigid links and the drilling penalty carry a joint, and $`\mathbf{B}`$ couples stretch and bending on either side of it; a joint of unsymmetric walls has not been checked against a closed form or a finer model.
- A support's corner, a force's point and a joint between walls: the stress there changes with the mesh in both shells, and no mesh settles it.

A wall is as deep as its outline at each place, not only at its narrowest. A wing's rib is 47 mm deep at its thickest, but behind the rear spar the skins close on it towards the trailing edge, and the example wing's ribs have their lowest strength ratio there, where they are 5 to 9 mm deep: under one element at the part flow's 8.5 mm, though 5.5 elements across their narrowest. Our four-node shell has no room there to bend across the wall, and its ratio there moved with the mesh, 66.8 at 8.5 mm and 80.3 at 6 mm on the first rib, where CalculiX's eight-node shell read 75.3 and 77.7: ours 11 % below CalculiX's at 8.5 mm and 3 % above at 6 mm. So the mesh check also measures each wall's depth where its lowest ratio lies, computed by `wall_depth`: the diameter of the widest circle inside the wall that holds the middle of the element nearest that place, its centres a quarter of an element apart through the elements around it, each circle as wide as its centre's distance to the wall's edge (an edge of the wall's elements that no other of them shares, free or joined to another wall). In a strip it is the strip's width, at a corner of a wide wall about three elements, in a rib's tail the depth between the skins. A wall less than 2 elements deep there is named, as a wall too narrow overall is ("W6 is 0.59 elements across where its lowest strength ratio lies (5 mm), and bending across a wall takes 2"), and its ratio is said to be able to read high.

<!-- code: wall_depth -->

At 30 mm a rib is 1.6 elements across its 47 mm and was already named; at 15 mm, 3.1 across, its tail is under one element deep and is now named too, where its lowest ratio read 7 % to 8 % above CalculiX's. A wall that narrows to a point, as a rib's tail does, is shallower than any mesh near its tip, so a rib whose lowest ratio lies at its tip is named at every size; the wing's lowest ratio, at its clamped root, is not one of them.

### 20.8 The switch

<!-- also: which solver answers a part, memory, ceiling, elements a solve takes -->

A part's answer comes from our shell (ADR-0182 amendment 4): the part flow's solve, its job, its layup design and its repair solve the mesh of Section 15 on it, with every check and refusal of Section 15 before the solve. A part whose map has a hole was answered by CalculiX's composite shell until its hole's rings were refined until the answer settles on our shell: since amendment 8 our shell answers it too (Section 20.9), by one rule for that, the open-hole coupon's (ADR-0030 amendment 13), not a second. Which shell answers is computed by `answering_shell`. The job then solves the same mesh in CalculiX as the twin (Section 20.6), the mesh the answer settled on for a part with a hole, so the answer's checks are its balance, its mesh beside small features and the second solver's agreement. The Abaqus and Ansys files of a solved part (ADR-0180) state CalculiX's eight-node model, its loads as that deck's nodal forces, whichever shell answered: our shell puts the loads on the corners alone, which on an eight-node element is another load.

<!-- code: answering_shell -->

The ceiling on a solve's elements stays CalculiX's, 30,000 for 8 plies and fewer for more (Section 15, ADR-0170), so the mesh, and so the answer's places, do not change with the switch and the twin can solve it. Our solve takes less memory, and none more for more plies. On the 200 mm plate pinned under a pressure (ADR-0170's case) on the same container:

| Elements | Plies | Our solve, peak memory | Our solve, time | CalculiX, peak memory (ADR-0170) |
|---|---|---|---|---|
| 25,600 | 8 | 3.3 GiB | 34 s | 4.5 GiB |
| 30,284 | 8 | 3.4 GiB | 22 s | about 5.4 GiB at 30,000 |
| 25,600 | 32 | 3.5 GiB | 58 s | 9.8 GiB |
| 62,500 | 8 | 8.0 GiB | 72 s | not run |

A ceiling of its own for our shell, past CalculiX's, would leave the twin unable to solve the mesh; it is a later choice.

Bending read at the point. Our shell's own curvature is constant along each element of a strip, so a moment that changes along a wall was read at each element's middle, and where it is largest, at a support, the strength ratio read about half an element's change of moment high, on the unsafe side. With the curvature recovered at the nodes (Section 19.8, ADR-0182 amendment 5) the [0/90/0/90]s strip clamped and bent reads 0.9995, 0.9832 and 0.9710 of the free beam's ratio at its root at 10, 5 and 2.5 mm, against CalculiX's 0.9879, 0.9755 and 0.9699 at the same points: 1.2 %, 0.8 % and 0.1 % above, where the element's own curvature read 1.0070, 0.9872 and 0.9768, 1.9 %, 1.2 % and 0.7 % above. Both fall as the mesh is refined: the clamp also holds the strip's bending across. On the example wing the twin's stresses away from features agree more closely (Section 20.4), and in the ribs' tails at 15 mm, where the skins close on them, the ribs' lowest ratios read 7 % to 8 % above CalculiX's (the tip rib's 0.3 % below), where they read 38 % to 39 % above (7 % at the tip); a tail that shallow is named by the mesh check (Section 20.7). Two places it does not settle. The skins' and spars' lowest ratios lie at the clamped root where a skin meets a spar, a support's corner and a joint at once, and read 3 % to 6 % above CalculiX's at 30 and 15 mm, 4 % to 7 % before; each shell's falls as the mesh is refined (the top skin's 26.2 to 24.2 on CalculiX's, 27.3 to 25.5 on ours). And at 30 mm a rib is 1.6 elements across, too few to fit a moment's change across it, so its lowest ratio reads 15 % to 22 % above CalculiX's, as it did; the mesh check names it.

### 20.9 A hole's rings on our shell

<!-- also: holes on our shell, settle study, refined round a hole, one mesh at a hole, why a hole's answer was refined -->

A part with a hole is answered by our shell (ADR-0182 amendment 8), its hole's edge read from the sides along it (Section 20.5) and its holes' rings refined until the answer settles by the study of Section 15 (ADR-0169 amendment 6): 64 elements round every hole, then 1.5 times as many, until the last three move one way and the error left in the last, by the open-hole coupon's estimate (ADR-0030 amendment 13), is under 0.5 %, at most six meshes and within the solve's ceiling. The study takes our shell as it takes one plane-stress layer: our shell holds the laminate's $`\mathbf{ABD}`$ whole, with no brick through its thickness, so elements much smaller than the laminate's thickness read it as laminate theory does, where CalculiX's expanded shell departs from it (Section 20.7) and is not refined. A job then solves the mesh the answer settled on in CalculiX as the twin (Section 20.6); its stresses beside the holes, within two elements of a free edge, are not compared.

Measured on the open-hole plate of our own (1500 by 250 mm, a 10 mm hole at its middle, eight plies of IM7/8552 of 0.18288 mm, maximum stress), the study on our shell, 2026-12-08. Pulled: clamped at one end and pulled at 100 MPa at the other, each laminate along its 0 degree direction or at the angle named, the direction where it peaks most. Bent: pinned at both ends under a pressure, the hole at mid-span where the moment is largest. "64 round" is the lowest ratio at 64 round against the refined answer, the settled one or, where the series swung, the finest; "+" reads high, on the unsafe side. A series that swung moved up and down by the share given over its last four meshes. Lekhnitskii's closed form, for an infinite plate, is given for a laminate pulled along an axis of its symmetry:

| Laminate, pull | Peak | Pulled, 64 round | Pulled, meshes | Pulled, settled against the closed form | Bent, 64 round | Bent, meshes |
|---|---|---|---|---|---|---|
| [45/-45]2s | 1.897 | +0.13 % | settled at 324 (5) | -0.21 % | +0.55 % | settled at 144 (3) |
| [45/90/-45/90]s | 2.314 | +0.25 % | swung by 0.14 % (5) | -0.14 % at the finest | +0.10 % | swung by 0.19 % (4) |
| [45/0/-45/90]s | 3 | +0.58 % | settled at 144 (3) | +0.02 % | +0.26 % | settled at 144 (3) |
| [0/45/-45/90/0/90]s | 3.395 | +0.97 % | settled at 144 (3) | +0.15 % | +0.70 % | settled at 144 (3) |
| [0/45/-45/90/45/-45]s, 45 degrees off | 3.395 | +0.97 % | settled at 144 (3) | | +0.22 % | settled at 144 (3) |
| [0/45/-45/90/0]s | 3.454 | +0.96 % | settled at 144 (3) | +0.15 % | +0.78 % | settled at 144 (3) |
| [0/45/0/-45]s | 3.502 | +0.94 % | settled at 144 (3) | +0.03 % | +0.50 % | swung by 0.24 % (5) |
| [0/60/0/-60]s | 3.576 | +0.86 % | settled at 144 (3) | +0.03 % | +1.58 % | swung by 1.6 % (4) |
| [0/45/0/-45]s, 24 degrees off | 3.635 | +0.96 % | settled at 216 (4) | | +1.07 % | settled at 144 (3) |
| [45/90/-45/90]s, 66 degrees off | 3.635 | +0.91 % | settled at 216 (4) | | +0.28 % | settled at 216 (4) |
| [0/30/0/-30]s | 4.105 | +1.55 % | swung by 1.6 % (4) | +0.15 % at the finest | +1.00 % | settled at 144 (3) |
| [0/30/0/-30]s, 18 degrees off | 4.265 | +1.25 % | settled at 144 (3) | | -0.05 % | settled at 216 (4) |
| [0/30/0/-30]s, 19 degrees off | 4.2655 | +1.03 % | swung by 0.15 % (6) | | -0.04 % | settled at 324 (5) |
| [0/90]2s | 5.458 | +6.74 % | settled at 486 (6) | +0.19 % | +4.70 % | settled at 324 (5) |

Every answer that settled pulled lies within 0.21 % of the closed form. Three series of fourteen swung each way, all but two within 0.25 %, and say not known from this mesh, as a series on the plane-stress layer does (Section 15.10); none stopped at six meshes unsettled. A study took 5 to 19 s; one mesh at 64 round takes about 1.5 s. The plane-stress layer on the same plate (Section 15, ADR-0169 amendment 6) read every laminate up to 4.2655 within 0.40 % at 64 round, low; our shell reads it high by up to 1 % there, and the study takes it the rest of the way.

One mesh is trusted at a hole only for a laminate whose sharpest peak, the largest over every direction of pull (`laminate_peak`), is within the 3.4538 that 64 round on our shell is measured to read within 1 %, pulled and bent: the sharpest peak of [0/45/-45/90/0]s, which read 0.96 % and 0.78 % high, the sharpest of the table's laminates within 1 % (the next, [0/60/0/-60]s at 3.576, read 1.58 % high bent), measured on this ring and reading and equal to the free ring's withdrawn bound of ADR-0169 amendment 5 only because the same laminate set both. Past it the answer's check of the stress at holes (Section 15's `hole_peaks`, given the bound) says its strength ratio is not known from this mesh. A repair solves one mesh, so a hole of a laminate past 3.4538 is said not known there; a job's study replaces that check with its own. A layup design (Section 16) sizes its rounds on one mesh and then refines its verifying solve round each hole by the same study, its first mesh the verifying solve, so the target is judged on the finest mesh's ratio; a design with no time left for the study keeps the one mesh's check, and a design whose check fails says that the stress at those holes is not known from its mesh. On the public skin panel, designed to a strength ratio of 12 from [0/90]2s, the verifying solve of [45/-45/0/0/90/0]s settles at 216 round, 15.88, in 15.7 s in all.

What is not measured yet: a hole in a curved wall; a hole near a joint, a support or another hole, where the rings of two features meet; an unsymmetric laminate at a hole; and a slot or a rectangle, whose corners concentrate the stress more sharply than a round hole does and may not settle.

### 20.10 Walls bent across their span: rows across a narrow wall

<!-- also: closed box, racking, a box with no ribs twisted, rows across a narrow wall, elements across a wall, narrow walls laid in rows -->

A closed box with no ribs whose covers are unbalanced, pushed up at one corner of its tip, twists, and its covers, coupled in shear and extension, shear opposite ways along the span, so its section racks into a parallelogram. Nothing but its walls resists the rack: each bends across its span, the box's section a portal frame of four members, the thin webs the softest. On our box of 810 by 300 by 60 mm, webs of four [±45] plies, the rack at the tip is about twice the twist, and our shell read the twist 1.74 % below CalculiX's on the same 14 mm mesh, 2.82 % at 20 mm; the gap fell as $`1/n^2`$ with the elements $`n`$ down the webs (34/n² % and a remainder), not with the elements along the span or across the covers.

The law. Our element bent across a wall, the wall's curvature along it held to none (cylindrical bending), is a beam of $`n`$ linear elements, each with one shear strain, taken at its middle (the MITC4 element's assumed shear, Section 8.2). At its nodes that beam is the exact Timoshenko beam with the shear flexibility of each element lessened by $`h^2 / (12 D)`$, $`h`$ the element's length and $`D`$ the wall's bending stiffness across it, so the moved edge's stiffness, both edges' rotations held, is high by

```math
\frac{1}{(1 + \Phi)\,n^2 - 1} \le \frac{1}{n^2 - 1}, \qquad \Phi = \frac{12 D_{22}}{H_{22} b^2},
```

$`b`$ the wall's span: 6.7 % at the 4 elements across a wall the part flow's size gives (`ACROSS_NARROWEST`, Section 15), 1.6 % at 8, 0.23 % at 21. The same beam clamped at both edges under a pressure reads its middle $`4/(n^2 - 4)`$ stiff (0.92 % at 21), and a cantilever with a force at its end $`1/(4n^2 - 1)`$ (0.06 %). A structure each of whose parts is at most a share too stiff is at most that share too stiff as a whole, its stiffness the sum of its parts'; on the box above the twist moves by about a third of a change in the webs' bending stiffness across them with [±45] plies, and by about half with [±60].

The count. The rows across a narrow wall are the fewest whose error by the law is under a quarter of the 1 % pass mark, a sway with both edges' rotations held, the rack's: $`n^2 - 1 > 400`$, so $`n = 21`$ (`ACROSS_OURS`, 0.227 %; 20 give 0.251 %). Our shell lays every four-sided piece of a wall narrower than 21 elements of the size in rows across its narrowest span (ADR-0182 amendment 9): 21 rows across its short sides, more where the piece is wider than the wall's narrowest span, and the size's count along its long sides; each count is made even, because Gmsh gives every free curve beside a surface it meshes in quadrilaterals an even count, and a piece round a laid one closes in quadrilaterals only if its own count is even too, so 22 rows in practice. Gmsh then meshes the piece as a grid (a transfinite surface) and the pieces round it freely. Computed by `_lay_across` and `narrow_floor`.

<!-- code: _lay_across, narrow_floor, _element_across -->

Measured. A strip 60 mm wide in cylindrical bending, one long edge moved out of its plane, both rotations held (`test_facet_shell.py`), against the law, stiff by:

| Laminate | 4 across | 8 across | 12 across | 21 across | The law |
|---|---|---|---|---|---|
| isotropic, 0.73 mm | 6.663 % | 1.587 % | 0.699 % | 0.227 % | 6.667, 1.587, 0.699, 0.227 % |
| [45/-45]s | 6.615 % | 1.547 % | 0.663 % | 0.194 % | |
| [60/-60]s | 6.627 % | 1.565 % | 0.680 % | 0.210 % | |
| [0/90]s | 6.656 % | 1.585 % | 0.698 % | 0.227 % | |
| 14 plies, unbalanced and unsymmetric | 6.426 % | 1.529 % | 0.671 % | 0.215 % | |

Every strip reads under the law; the laminates' transverse shear lowers it. On the boxes, our shell beside CalculiX's on the same mesh, which has settled within 0.1 % on every mesh tried, its eight-node shell bending quadratically across a wall:

| Box (no ribs, unbalanced 14-ply covers) | Size | At the size alone | Rows across |
|---|---|---|---|
| 810 by 300 by 60 mm, [±45]s webs | 14 mm | -1.74 % | -0.74 % |
| the same, [±60]s webs | 14 mm | -4.08 % (4 down the webs, a grid) | -1.07 % |
| 400 by 150 by 30 mm, [±45]s webs (`test_part_shell.py`) | 7.5 mm (the part's default) | -6.19 % | -1.76 % |
| the same | 3.75 mm, 22 and 42 rows | | -1.18 %, -0.83 % |
| the same | 7.5 mm, 42 rows | | -0.98 % |

The rows take out the error across the walls; what is left falls as the elements along the walls shrink too, toward about 0.6 % below CalculiX's that no refinement in any direction closed on the larger box (its twist settled near 0.02993 in our shell and 0.03010 to 0.03012 in CalculiX's): not the mesh, and not tuned. Transverse shear stiffness moves the twist the wrong way to explain it; at five rows down the webs a tenth of the drilling penalty or ten times it moves it by 0.05 % and 0.12 %, but on the rows' finer elements it is how the drilling penalty ties the walls at the folds that holds it (Section 20.11). These were measured before the folds' grip of Section 19.3, which holds a fold the same at every mesh. On the shorter box the rack decays from the clamped root over a length its elements along the walls must also resolve. So the rows are a floor, not the proof that an answer has settled.

What it costs and where it does not reach. The 400 by 150 by 30 mm box takes 4,752 elements laid against 2,592, its solve 2.1 s against 0.9 s. A solve under a ceiling lays fewer rows where 21 do not fit, down to 4, or none. A piece with a hole, more than four sides or a side not straight is meshed at the size alone, and so is one whose short sides a piece with a curved side shares: Gmsh could not mesh the example wing's rib noses, between two splines, round a spar laid in rows, nor its skins round a rib laid so; the example wing is meshed as before, its walls in the size's elements. The answer's mesh lists each wall laid and its rows (`rows_across`). The mesh check (Sections 15 and 20.7) counts a laid wall as its rows across, and its depth where its lowest strength ratio lies in the length across of the element nearest there, computed by `_element_across`: in the size, a strip's corner at a clamp read under 2 elements deep and was named, though 22 rows lie across it. Where the rows cannot be meshed in well-shaped quadrilaterals the walls are meshed at the size alone, and the answer lists none. CalculiX's own mesh, when it answers or as the twin's own, is not laid. A wall pressed between two held edges, as a cover under a pressure between two webs, reads 0.92 % stiff at 21 by the law, nearly the whole mark and not a quarter of it, so the rows do not clear that case and only a settle estimate of the displacement can (Section 20.11); and a curved or holed wall bent across its span has no rows. What is left against CalculiX's twist is how our shell joins the walls at the box's corners (Sections 19.3 and 20.11), which the mesh does not decide. Not measured yet: a box with ribs and a box whose walls have holes.

### 20.11 The displacement as the whole mesh is refined

<!-- also: displacement settled, displacement not settled, displacement study, refine the whole mesh, error left in the displacement, displacement under a point force, why a closed box converges slowly, displacement not known to better than the corners, how the corners are modelled, joints between walls loosen as the mesh is refined, how firmly walls are joined, the fold's grip, how the real corner is built, a closed box that distorts, model-form uncertainty of a box, why how the corners are built makes a closed box's twist uncertain, why the finest mesh was not solved again for the corners, the corners' check with no second solve, why the part was answered by the mesh it was first solved on, coarser meshes solved first, why the mesh was not refined, a steady answer, buckling factor settled, buckling load not settled, is the buckling load mesh converged -->

How fast our shell's displacement closes as its elements shrink depends on the part, and the rows of Section 20.10 are a floor under it, not its proof. So a part our shell answers is solved again with its whole mesh refined (ADR-0182 amendment 10): the element size over 1.5 and the rows across its narrow walls times 1.5 at each step, the elements round a hole as Section 20.9's study left them, until the displacement settles by the open-hole coupon's estimate (Section 15, ADR-0030 amendment 13) under 0.5 %, within four meshes and the solve's ceiling. A wall is laid in rows where it is narrower than the rows times the size, which the two keep, so the same walls are laid at every step. Where the next mesh would pass the ceiling the last three solved are judged, or, before three are or where those three have not settled and a finer mesh fits, the three ending at the finest that fits, going coarser (ADR-0182 amendment 17). The answer is the last mesh's of the three judged, a job's twin solves that mesh, and the Abaqus and Ansys files offered beside the answer state it.

The coarser meshes first (ADR-0182 amendment 19). The rule needs three meshes, and it does not need them finer than the answer's: with the elements' size $`h`$ times 1.5 and 2.25 the two coarser meshes hold about $`1/2.25`$ and $`1/5.06`$ of the answer's elements, 0.64 of its work together, where the two finer ones hold 2.25 and 5.06 times as many, 7.3 times its work before the equations' own growth. So the series starts two steps coarser, the rows across narrow walls over 1.5 a step, and the answer's own mesh is its third. It ends there, and the part's answer is the mesh it was first solved on, when two things hold. The displacement's estimate on those three is under the mark, the same estimate as before, stating the error left in the answer's own mesh. And the answer is steady: its mesh check passes (Sections 15 and 20.7), no wall's lowest strength ratio lies within the standing's reach of a singular point (a reach counted in elements, so a finer mesh can read it clear of the point), and every wall's lowest strength ratio is within 0.5 % of the one the mesh before it read. The second is no estimate of the stress; it keeps a series from ending early where the stress still moves with the mesh or a finer mesh's could be trusted where this one's cannot, as beside a held joint, where the displacement settles long before the stress does. Where either fails the series goes on finer exactly as before, and from the third mesh at the answer's size or finer, the size the study always ended on, the displacement alone decides as it always did: the three judged, the estimate and the answer are then the ones the study gave before, at the cost of the two coarser solves. A mesh the mesher refuses coarser is left out and the series starts where it can. The corners' check then compares the answer's mesh with its tie as on the coarsest of the three, as it did. Limits: a strength ratio is still not estimated by this study (the holes' study and the mesh check speak for it, Sections 20.7 and 20.9); a part answered on its first mesh carries an error left of up to the mark where the finer answer's was often a tenth of it. Measured on five parts of our own, 2026-12-12: three flat panels of 16 plies, one with a hole, settled on the coarser three (error left 0.20 %, 0.31 % and 0.06 %) and were answered on 2,244, 2,160 and 5,700 elements where the study had ended on 10,804, 21,684 and 14,204; their largest displacement differs from the finer answer's by 0.03 %, 0.06 % and 0.002 %, their lowest strength ratio by 0.02 %, 0.16 % and 0.13 %. A 32-ply panel under pressure did not settle on the coarser three (0.64 % left); a channel of three walls clamped at one end did not either (1.6 %) and, settled one mesh finer, was not steady, its lowest ratios at the held joint 6 % to 7 % from the mesh before; both were refined to the same three meshes and the same answer as before, to every figure. Computed by `settle` and `steady` in `part_settle.py`.

What is judged is each probe's displacement and the largest displacement more than two of the series' coarsest elements from every point force, each with its error left as a share of that largest, so a probe that barely moves is judged against what the part moves. A shell that bends with shear through its thickness (Section 8) carries a point force with a displacement that grows as $`\ln(1/r)`$ toward the point, its shear part $`-P \ln r / (2\pi \kappa G h)`$ in an isotropic plate, so the displacement under the force grows without limit as the elements shrink and is the mesh's, while at any stated distance from it the displacement has a value the series closes on; two elements of the coarsest mesh take out the elements that hold the force's point and those round them. Where the three of a quantity turn back, it is settled only when its steps are so small that the most the estimate would give from them, at its least order of 0.5 and its larger factor of safety of 3, is under the mark. Computed by `largest_away`, `share_estimate` and `judged`.

<!-- code: largest_away, share_estimate, judged, steady -->

The corners. Beside a fold our shell's tie keeps its grip (Section 19.3, ADR-0182 amendment 11), so a joint between walls is the same at every mesh; a joint the fold finder does not see, whose walls meet at less than 20 degrees, takes the penalty per area, which loosens it as the elements shrink, and then the meshes judged differ in their joints as well as their size, and the estimate is no measure of the mesh's error. So the finest mesh is solved once more with the penalty per area times the square of the first judged size over the finest, which holds such a joint as firmly as on the first; where that moves the largest displacement, read as above, more than 0.5 %, the check does not pass, states no error left, keeping the series' estimate beside it, and says the displacement is not known to better than how the part's corners are modelled. A part whose joints are all folds, or that has none, is hardly moved by it. Computed by `corner_check` and `joined`.

Where the tie holds nothing, the finest mesh is not solved again (ADR-0182 amendment 18). Let $`\mathbf{K}`$ be the elements' stiffness as solved, $`\mathbf{u}`$ the solution, and $`\Delta\mathbf{K}`$ what the stiffness gains when the penalty per area is raised as the check raises it (nothing beside a fold, whose grip is its own; nothing where a curved wall's tie already stands above the raised penalty). The same loads on the firmer shell move the solution by $`\Delta\mathbf{u} = -(\mathbf{K} + \Delta\mathbf{K})^{-1} \Delta\mathbf{K}\,\mathbf{u}`$. Both matrices are symmetric and no direction has negative energy in either, so $`\mathbf{K} + \Delta\mathbf{K}`$ is no smaller than $`\mathbf{K}`$ or $`\Delta\mathbf{K}`$, and

```math
\Delta\mathbf{u}^T \mathbf{K}\, \Delta\mathbf{u} \le \mathbf{u}^T \Delta\mathbf{K}\, \mathbf{u}, \qquad \eta = \sqrt{\frac{\mathbf{u}^T \Delta\mathbf{K}\, \mathbf{u}}{\mathbf{u}^T \mathbf{K}\, \mathbf{u}}} = \sqrt{\frac{\sum_e \Delta\gamma_e \int_e (\theta_z - \omega)^2 \, dA}{\sum_e \mathbf{u}_e^T \mathbf{k}_e \mathbf{u}_e}}
```

with $`\theta_z - \omega`$ the rotation about an element's normal less its membrane's own rotation (Section 19.3) and $`\Delta\gamma_e`$ the tie's gain there. $`\eta`$ bounds how far the second solve could move the first, as a share in the energy norm, and costs no solve. It is a bound on the energy norm, not on the largest displacement, so it is used only at round-off: at $`\eta \le 10^{-9}`$ the check passes with nothing solved again and says the tie carries nothing; above it the mesh is solved again as before. Limits: the bound takes the loads as forces; with supports that move, it is the same statement on the freedoms left free. Measured on parts of our own: four flat panels bent out of their plane, with and without a hole, $`3 \times 10^{-20}`$ to $`9 \times 10^{-19}`$ where the second solve had moved the largest displacement by $`2 \times 10^{-13}`$ to $`9 \times 10^{-12}`$; a folded channel under a tip load $`3 \times 10^{-3}`$ to $`6 \times 10^{-3}`$, its second solve $`1.3 \times 10^{-5}`$; a strip kinked by 5 degrees at its middle, its tie five times firmer, bound $`6.9 \times 10^{-3}`$ and moved $`2.7 \times 10^{-3}`$ in the energy norm. Computed by `tie_share` and `tie_share_of`.

<!-- code: corner_check, joined, tie_share, tie_share_of -->

A part's buckling (Section 20.15) is refined the same way (ADR-0202 amendment 4): the same series of whole meshes, the two coarser first, the same ceiling, the same four meshes at most and the same rule, but what is judged is the lowest buckling factor, and the lowest of the loads reversed where all three meshes found one, each against itself. A factor is an eigenvalue $`\lambda`$ of $`(\mathbf{K} + \lambda \mathbf{K}_G)\boldsymbol{\phi} = 0`$, and the error of a conforming element's eigenvalue is the square of its mode's error in the energy norm (Strang and Fix), which a bilinear element closes at order 1, so the factor closes at order 2 and the estimate takes that order where the series shows it. The factor alone decides where the series ends, from the answer's own mesh on: it is what a buckling answer asks, and the static answer beside it keeps its own checks. The corners' check asks the same of the factor: a firmer tie stiffens the mode, its factor rising by $`\eta_\phi^2`$ of itself at most by the Rayleigh quotient of mode 1's shape $`\boldsymbol{\phi}`$ ($`\eta_\phi`$ the bound above with $`\boldsymbol{\phi}`$ for $`\mathbf{u}`$), and moves the membrane forces the factor is found on by the static solution's $`\eta`$; where both are at round-off nothing is solved again, otherwise the finest mesh is, and a lowest factor that moves past the mark is not known to better than how the part's corners are modelled. Measured on six published flat panels, 2026-12-15, the answer's mesh 2.5 mm on panels 100 mm deep (`fea/tests/test_buckling_cases.py`): the factor falls as the mesh is refined, at an order of 1.5 to 1.8 on the coarser meshes and 2.00 to 2.02 on the finest three, 2.5, 1.67 and 1.11 mm. A simply supported square pressed along its length settled on the two coarser meshes and its own (0.22 % left, answered on 1,600 elements); webs in shear, simply supported or clamped, a skin in compression and shear and a carbon-epoxy web clamped in shear settled two steps finer, on 8,100 elements, 0.13 % to 0.32 % left, each in 11 to 13 s with every mesh; their factors there lie 0.36 %, 0.68 %, 0.47 % and 1.31 % below the printed loads, where at 2.5 mm they lay from 0.07 % above to 0.29 % below them: the last, the carbon-epoxy web of NASA TN D-7996, is still within its mark of 1.5 %, and the clamped webs settle below the printed limits as Section 20.15 says of the longer one. A flange hinged at its base with a free tip moves 0.04 % a step without its steps shrinking, a free edge's layer that our shell resolves only with elements thinner than the plate; the rule's bound for steps that do not shrink, at its least order and larger factor of safety, puts 0.49 % on it, under the mark, and it was answered on its own mesh, 0.08 % above the 1.11 mm mesh's factor. Its corners' check solved nothing again on any of the six: their tie shares were $`10^{-15}`$ to $`2 \times 10^{-13}`$. Computed by `judged_factors`, `factor_check` and `factor_corner_check`.

<!-- code: judged_factors, factor_check, factor_corner_check -->

A part pulled to failure by a support that moves (Section 20.19) is solved on the two coarser meshes as well (ADR-0205 amendment 4), and what is judged is its largest force and the move it is at, each against itself by the same rule. Where the break starts at one place, in a wall not loaded evenly before any ply failed, meshes that agree settle nothing: what is wrong in the softening itself raises the force on each alike, as an element longer across the crack than the square root of its area did when it was charged by that (Section 19.14), and the answer says so (ADR-0205 amendment 10). A crack band takes each crack's energy whatever the element's size, so the softening does not hang on the mesh; where the break begins can. A mesh counts only where its elements are short enough for its plies to soften in where the failure gathers: one that fails them at once answers as a ply discount does, so it is left out and said, and the series goes finer in its place, two meshes at most, and a third where the answer's own elements were too long and its break does not start at one place. A finer mesh is started only where it is expected to end within 430 units of work (Section 19.14) with those before it and is stopped at 500; either is said (ADR-0205 amendments 12 and 14). The answer is the finest of the three judged. Where the force has not settled, the check names the place its fibres first break at where that lies within 1.5 elements of an end of a held edge, a point whose stress has no value in the model, so that the break begins earlier on every finer mesh; and it says where the fibres first broke before the largest force, since the rise after it grows as the elements shrink (Section 19.14). The strip of Section 20.19, free to narrow, reads 36,587.7 N on elements of 3.33, 2.22 and 1.48 mm; clamped at both ends it reads 36,526, 36,485 and 36,422 N, within 0.29 % of one another, falling by steps that do not shrink, and is said not settled. The series is computed by `settle_pull`, `judged_pull` and `pull_study`: the series, the estimate and the check's words. The standing's check of a linear answer (ADR-0186 amendment 7) compares the largest displacement out of the walls' own surface, $`\max_e \max_{n \in e} |u_n \cdot \hat{n}_e|`$ with $`\hat{n}_e`$ the unit cross product of element $`e`$'s diagonals, with half its wall's laminate thickness, so a part stretched in its own plane is not said to stiffen. This is computed by `out_of_plane_most`.

<!-- code: settle_pull, judged_pull, pull_study, out_of_plane_most -->

A part's holes keep their study: its check is carried to the finest mesh, which reads them with the same elements round each hole and finer ones beyond, and says the holes' answer is not known from this mesh where the finest reads a hole's lowest ratio more than 0.5 % from the settled one. On the open-hole plate of Section 20.9, pulled ([0/45/0/-45]s) and bent ([0/90]2s), the finest moved it by 0.04 % and 0.003 %.

Measured, 2026-12-08, within a job's ceiling of 30,000 elements (26,115 for the box's 14-ply covers):

| Part | Meshes: size, rows | Largest displacement | Order | Error left | |
|---|---|---|---|---|---|
| A plate 200 mm square, [0/90]2s, pinned under a pressure | 4.4, 2.93, 1.96 mm | 5.2072, 5.2096, 5.2115 mm | 0.57 | 0.42 % | settled |
| The open-hole plate pulled, [0/45/0/-45]s | 13, 8.67, 5.78 mm | 1.6883, 1.6884, 1.6884 mm | 1.3 | 0.011 % | settled |
| The open-hole plate pinned under 1 kPa, [0/90]2s (linear, so large) | 13, 8.67, 5.78 mm | 2254.35, 2254.49, 2254.56 mm | 1.9 | 0.003 % | settled |
| The 400 by 150 by 30 mm box of Section 20.10, clamped at one end, 100 N up at a tip corner | 7.5, 5, 3.33 mm; 22, 32, 48 rows | 1.1536, 1.1564, 1.1578 mm, 15 mm clear of the force | 1.6 | 0.41 %; the corners' check moves the finest by less than 0.01 % | settled |

Before the fold's grip, with the penalty per area at the folds, the same study read the box's largest displacement 1.1466, 1.1504 and 1.1535 mm, closing at order 0.45, and its twist moved +0.62 % and +0.51 % a step against CalculiX's on its own mesh (-1.76, -1.12, -0.70 %). A solid check of the same box, clamped and loaded the same way, found both the slow closing and what Section 20.10 left against CalculiX to be how our shell joined the walls at the box's corners. With one layer per wall, isotropic or lying along the box, our shell closed at order 1.2 to 2.2 and met CalculiX's within 0.04 %; with the covers' layer at 30 degrees and the webs' at 45 it closed at order 0.3 and read 2.2 % to 3.6 % below. Quadratic bricks, two through each wall 0.5 mm thick, land within 0.3 % of both shells, and show no sign that the clamped corners are singular. At a fold one wall's rotation about its normal is the other wall's bending rotation, and the penalty per area tied it to the first wall's own rotation in its plane over the elements beside the fold, a tie that loosened as the elements shrank, so the series drifted from a stiff joint toward a slack one; on this box it was the covers' tie. With the fold's grip the box's twist steps +0.43 %, +0.22 % and +0.08 % from 7.5 to 2.22 mm (order 2.6) and meets CalculiX's within 0.58 %, 0.15 %, 0.05 % and 0.12 %; twisted by a pure torque, a shear flow round the tip's section, it steps -0.13 %, -0.06 % and -0.005 % and meets CalculiX's within 0.05 %.

How the real corner is built. Bricks through the box's own plies, one quadratic brick to a ply with the shells' out-of-plane rule, settle within 0.2 % as the walls are refined across them, but where two walls meet one of them must fill the block they share, and that choice moves the twist further than any joint of a shell. With the block made of the covers' plies the twist under the corner force reads 4.6 % above CalculiX's, made of the webs' plies 5.4 % below, and every shell joint lies between them. The block's plies are soft across their thickness: stiffening only their E3, G13 and G23 a hundredfold stiffens the twist 19 % and 6 %. A force at a corner of a box with no rib distorts its section, and the frame of its corners carries that, through the block. Under the pure torque the two builds still differ by 3 % at the tip and 5 % half way along, since the covers' unbalanced plies couple their shear to their stretch, so the torque bends and distorts the box all along it; both shells read 2 % to 8 % below the bricks there. With cross-ply walls, which the torque does not distort, the two builds lie within 0.5 % and the bricks read 3.5 % stiffer than both shells, which meet each other within 0.01 %: the block's own size, which a shell's joint on a line leaves out. So a closed section whose loads or whose walls' coupling distort it is known from a shell to about 5 % either way, whichever joint the shell takes, since how the real corner is built is in no shell model; one that is not distorted, to a few percent. That is a model-form uncertainty, which the mesh does not decide; it is not stated on the page.

Why the box closed slowly, before the fold's grip. The twist's step at each refinement, on the same box, one thing altered at a time:

| Case | Steps | Order |
|---|---|---|
| A point force at a tip corner, the end clamped (as above) | +0.62 %, +0.51 % | 0.47 |
| The force spread along the web's tip edge | about the same | 0.44 |
| A pure torque, a shear flow round the tip's section, the end clamped | -0.21 %, -0.19 % | |
| The pure torque, the end free to warp (held across and out of the walls, along them at the four mid-edges only) | -0.03 %, -0.03 % | settled |
| The point force, elements along the walls graded toward both ends (ends about 1 mm, 1.5 times the elements along) | +0.43 %, +0.27 % | 1.1 |
| Graded harder (ends 0.43 mm, twice the elements along) | +0.51 %, +0.45 % | 0.3 |
| The rows graded toward the walls' junctions as well | little change | |

Twisted by a pure torque with its held end free to warp, the box settles at once: the element and the rows across its walls are sound, and the slow part is the clamped end, which holds the walls from warping, under a point force; the tip's free edges come next. It is no thin layer at the edges, since grading harder made it worse. With the end free to warp the walls are not bent in their own plane, and the folds' tie carries little; the guess that the clamped corners are singular is not borne out by the bricks. No grading is shipped: one helps a coarse mesh, and its stronger form is worse.

What the page says. Settled, nothing beside the answer, and the series under the details. Not settled with an estimate, the value with the error left beside it ("The displacement has not settled: about 3.6 % may remain"), said to be rough where the series closes at an order below 1, since the estimate then takes the order the series shows, held to at least 0.5, with a factor of safety of 3. With no estimate, not known from this mesh. Where the corners' check moved it, not known to better than how the part's corners are modelled, with no error left. The strength's verdict is the strength ratio's, not the displacement's.

What it costs. The box's study took 29 s beyond its first solve, two solves of about 7 and 22 s, and its corners' check 21 s more (the plate's 5.4 s); a part at its default size of about 2,000 elements reaches about 23,000 at its fourth mesh. On the finest meshes the reactions balance the loads to 1.6e-9 on a 20 mm strip laid in 48 rows 0.42 mm wide, a third of its thickness, round-off of a stiffness whose elements are long and thin; the balance check takes $`10^{-7}`$ (it took $`10^{-9}`$ on the answer's own meshes).

Not reached: a part CalculiX's shells or one plane-stress layer answer; a layup design's and a repair's solves, which judge strength and keep their meshes; the studio tool's solve, one mesh. Not measured yet: a curved wall, a box with ribs, a part whose series is held by the ceiling at its first mesh.

### 20.12 Walls that curve tightly for their thickness

<!-- also: curved walls, a wall that curves tightly for its thickness, a twisted wall reads soft, the tie inside a curved wall, the displacement may read large, a thick curved wall, a wall laid at an angle to a curve, curved walls check -->

Inside a wall the tie of Section 19.3 holds each node's rotation about an element's normal to the turn of the element's sides, by $`\gamma = 0.01 \bar{A}_{66}`$. Where the wall's normal turns along it, by a curvature or a twist, that rotation is part of the neighbour's bending, so the tie enters the wall's bending as a stiffness of its own that stays as the elements shrink, and the wall reads soft, its displacement large. Bricks through the plies read as our shell does with a firm tie, a hundred times this one. How much it lets go depends on how tightly the wall curves for its thickness and on how stiff its laminate is in its plane's shear against its bending. The study of the displacement (Section 20.11) cannot see it, since it does not change with the mesh; the twin check (Section 20.6) can, CalculiX's expanded shell having no such tie, where the difference passes 1 %.

So every answer of our shell estimates it (ADR-0182 amendment 12). On each element the wall's curvature $`\mathbf{b}`$ in the element's axes is found from its neighbours across its sides, the turn of their normals over the distance between their centres in the element's plane, $`\Delta\mathbf{n} = -\mathbf{b}\,\Delta\mathbf{r}`$, by least squares; a neighbour across a fold (Section 19.3) is left out, a fold's joint being the fold's grip's own question. A drilling rotation $`\theta_n`$ left free adds $`\theta_n \boldsymbol{\beta}`$ to the element's curvatures, $`\boldsymbol{\beta} = (b_{12},\; -b_{12},\; b_{22} - b_{11})`$, so of the element's energy the tie lets go, per unit area,

```math
\Delta = \frac{(\boldsymbol{\beta} \cdot \mathbf{M})^2}{\gamma + \boldsymbol{\beta}^T \mathbf{D}\, \boldsymbol{\beta}}
```

nothing where the wall turns alike every way, a sphere, or bends only along its curve. Its sum over the elements, over twice the part's strain energy, estimates how much larger the displacement reads than with a firm tie. It is computed by `tie_softening`, with each element's tie computed by `drilling_tie`. The answer's check `curved walls` passes within 1 % (`CURVED_MARK`) and otherwise names the walls that let go a fifth or more of it and says the displacement may read that much large, an estimate the second solver's check measures; it is computed by `curved_walls_check`. It warns and changes no number: the strength ratios and the verdict stand, as beside the study of the displacement.

<!-- code: tie_softening, drilling_tie, curved_walls_check -->

Measured, 2026-12-08: how much larger our shell reads than with a firm tie, $`\gamma = A_{66}`$, on 64 by 64 elements, with the tie inside the walls as first stated, $`0.01 A_{66}`$ in the laminate's stated axes (amendment 12), and as it is since amendment 13, $`0.01 \bar{A}_{66}`$, with the estimate of the second. Each cylindrical panel is eight plies of the library's IM7/8552 (1.46 mm), a 60 degree arc as long as it is wide, its radius $`R`$ from its $`t/R`$; under a pressure its four edges are clamped, under an edge force (along the axis or along the radius) one straight edge is clamped and the force spread along the other. One quadratic brick to a ply in CalculiX, with the shell's own rule through the thickness, reads within 0.7 % of the firm tie in each case, and 1.3 % on a clamped panel under a pressure.

| Wall | $`t/R`$ | Under | Reads larger, $`0.01 A_{66}`$ as stated | Reads larger, $`0.01 \bar{A}_{66}`$ | Estimate |
|---|---|---|---|---|---|
| [0/90/0/90]s, its 0 along the axis | 0.05 | an edge force along the axis (the most) | 0.70 % | 0.15 % | 0.14 % |
| [45/-45/45/-45]s | 0.05 | along the axis (the most) | 1.00 % | 1.76 % | 1.68 % |
| | 0.05 | a pressure | 0.20 % | 0.31 % | 0.13 % |
| The same plies stated as [0/90/0/90]s, its 0 at 45 degrees to the axis | 0.02 | along the axis | 1.68 % | 0.34 % | 0.35 % |
| | 0.05 | along the axis | 8.11 % | 1.66 % | 1.68 % |
| | 0.05 | a pressure | 1.01 % | 0.23 % | 0.13 % |
| | 0.05 | along the radius | 0.71 % | 0.15 % | 0.16 % |
| MacNeal and Harder's twisted beam, 0.32 thick, 48 by 8 elements | $`t k`$ 0.042 | a force across its tip | 3.3 % | 3.3 % | 3.2 % |
| A quarter circle of the same strip, radius 7.64, 48 by 8 elements | 0.042 | a force along its axis | 0.95 % | 0.95 % | 0.95 % |
| The product's example wing, 30, 15 and 7.5 mm elements | | its loads | | | under 0.01 % |

At $`t/R`$ 0.005 to 0.02 every stated [0/90] and [45/-45] panel reads 0.38 % large or less with either tie, the most where the firm tie locks. The estimate follows each case's own share, up to a fifth low where the tie lets go most and half low or more on the clamped panels under a pressure, so it is a warning, not a bound: the twin check is the measure. On the clamped [45/-45] panels under a pressure the firm tie reads up to 0.38 % below ours, and below the bricks: the firm tie locking, not ours letting go, which the estimate does not count. With $`A_{66}`$ taken in the axes the laminate is stated in, the same plies stated as [0/90]s at 45 degrees to a curve had an $`A_{66}`$ eight times smaller than stated as [45/-45], and let go 8.1 % against 1.0 %; with $`\bar{A}_{66}`$ the two statements read 1.66 % and 1.76 %, the 0.1 % between them from the plies' rule for the shear through the thickness, which is not a tensor (Section 19.3). An isotropic wall's $`\bar{A}_{66}`$ is its $`A_{66}`$, so the twisted beam and the quarter circle read as before. A wall of [45/-45] plies on a radius twenty times its thickness let go most, about 1.8 %, and the check said so; the tie's size was an open item until amendment 15.

Since ADR-0182 amendment 15 the tie inside a curved wall is sized by its curvature (Section 19.3), and the estimate uses that tie. Against the bricks on 64 by 64 elements, before and after: the [45/-45] panel at $`t/R`$ 0.05 pushed along its axis 1.0165 and 1.0008, the [0/90] plies stated at 45 degrees to it 1.0199 and 1.0042, under a pressure 1.0090 and 1.0068 and 1.0085 and 1.0064; every other panel at $`t/R`$ 0.02 and 0.05 moves 0.17 % or less. The thick twisted beam's estimate falls from 3.2 % to 0.45 % at 48 by 8, inside the mark; at 12 by 2, where the turn's ceiling holds the tie, it is 1.5 % and the check still says so. On the product's example wing 1,056 of 36,456 elements, on the curved skins, are raised, by 2.2 times at the most, and its largest displacement and lowest strength ratio read the same to six figures. Nothing else in the solve weighs a wall's thickness beside its curvature: the warning for a wall thick for a shell (Section 20.6) watches the shear through the thickness, which the twisted beam keeps under 0.2 % of its bending energy.

### 20.13 The stress at a clamped edge

<!-- also: clamped edge, held edge, the stress at a clamped root, the stress at a support, not known from this model, a ratio that keeps changing with the mesh, where walls meet at a held edge, a point where the stress has no single value, a singular point, a wing's root, a clamped hole -->

The moment across a clamped edge peaks at the edge, as a free edge's stress does (Section 20.5), and falls within a fraction of the span. Read at the Gauss points, a fifth of an element in, a wall's lowest strength ratio there reads high, on the unsafe side: on a square clamped on its four edges under a pressure, against the moment at the middle of an edge, $`M = 0.0513\, q a^2`$ (Timoshenko and Woinowsky-Krieger, Table 35), 12.7 % low in stress at 8 elements a side and 4.0 % at the part flow's size, 46. So since ADR-0182 amendment 14 a clamped edge is read at the edge as the plate's free and clamped edges are (ADR-0085 amendment 2, ADR-0108 amendment 7). A side on a wall's own edge, one no other element of the same wall shares (computed by `wall_sides`, so a skin's root that a rib runs along is still the skin's edge), both of whose nodes hold all six freedoms, is read at its middle: the membrane strain and the curvature at the middles of the column of elements behind it (the element, the element across its opposite side, and the next, of one wall and one laminate), each turned into the first element's axes, are carried to the side by the polynomial through them at their depths $`d_i`$ behind it,

```math
\mathbf{e}(0) = \sum_i w_i\, \mathbf{e}_i, \qquad w_i = \prod_{j \ne i} \frac{-d_j}{d_i - d_j},
```

1.875, -1.25 and 0.375 for three middles evenly spaced. The middle is where the bilinear element reads its strain best, so the reading closes at second order. On a free mesh a column can bend and its middles crowd: the example wing's skin at 30 mm has one whose middles lie 11.96, 29.02 and 29.15 mm in, weighed 2.9, -151.9 and 150.0, which multiplies their differences a hundredfold. So a column is cut to the middles that each lie at least the first's depth further in than the one before, with weights whose sizes add to at most 5 (`CARRIED_MOST`; 3.5 for three evenly spaced, 2 for two); one middle carries nothing, and the side is not read. The weights are computed by `held_weights`, the states at the sides are computed by `held_edge_states`, and the plies' faces there, as in Section 19.5, are computed by `held_edge_faces`. A wall's lowest strength ratio is the lowest of its Gauss points', its free edges' and its clamped edges'; read at a clamped edge, the answer says so (`at_held_edge`).

<!-- code: wall_sides, held_weights, held_edge_states, held_edge_faces -->

At some points of a clamped edge the model's stress has no single value: it has no finite limit there, and read nearer as the mesh is refined it keeps growing. Four are found, computed by `held_edge_nodes`: the corners of the element a point force goes on ("point force"); where a clamp ends beside a node of the wall's edge it does not hold, the edge running on free ("support end"); where another wall meets the clamped edge and does not run along it, as a spar meets a skin's root ("held joint"); and where clamped edges meet at a corner, their tangents turning more than `FOLD_DEGREES` ("held corner"), where no column runs in square to both. Their nodes are not read at the edge, and no column passes through an element beside one. A wall's lowest strength ratio on an element beside one is kept where it lies, read as before, and the answer says it is not known from this model (`not_known`, naming the kind of point and, at a held joint, the walls that meet there): it depends on the mesh, and the real support, joint or load decides it. On the example wing clamped at its root, the skins' and the front spar's lowest lie where the spar meets the skins at the root; the lower skin's reads 20.41, 18.96 and 17.39 at 30 mm, 15 mm and the part flow's size. The page says which walls' lowest are not known from this model and gives the lowest elsewhere.

<!-- code: held_edge_nodes -->

A strength read at a clamped edge, root or hole is less certain than one read away from it: the moment there is a perfectly rigid clamp's, and a real support gives a little. The page keeps the number and the verdict and says so beside them (ADR-0182 amendment 21).

Measured, 2026-12-08, against a closed form and against CalculiX's quadratic bricks, one through each ply, with the plies' out-of-plane rule $`E_3 = E_2`$, $`G_{13} = G_{12}`$, $`G_{23} = E_2/3`$, $`\nu_{13} = \nu_{23} = 0`$, their moments across the edge from the clamped face's reactions (`tools/clamped_plate_layered_solid.py`):

| Case | Mesh | At the Gauss points | At the edge |
|---|---|---|---|
| A 200 mm square of 2 mm, isotropic, clamped under 30 kPa: the face stress at an edge's middle against Timoshenko's 92.34 MPa | 8 a side (25 mm) | -12.7 % | +1.9 % |
| | 46 a side (the part flow's) | -4.0 % | +0.1 % |
| The same square on a regular grid | 8, 12, 18, 28, 42 and 64 a side | | -2.15, -0.21, +0.19, +0.18, +0.12 and +0.08 % |
| IM7/8552 [45/0/-45/90]s of 0.25 mm, the same square, Tsai-Hill: the lowest ratio along an edge against the bricks' 4.9264 (48 by 48 bricks graded to 0.25 mm at the edge) | 8 a side | +43.7 % | within 0.7 % |
| | 46 a side | +6.5 % | +0.24 % |
| | 28 and 64 a side, a regular grid | | +0.91 % and -0.22 % |
| The same plies turned a quarter, against the bricks' 6.4656 | 28 and 64 a side, a regular grid | | -0.20 % and -0.50 % |

The last digits on the grid are within the three figures of Timoshenko's coefficient. On the strip of the part flow's tests clamped at one end and pushed at the other, the root is read at 37.27, 37.20 and 37.23 at 10, 5 and 2.5 mm elements, 2.0 % below the engine's beam held flat across its width ($`M_y = D_{12} M_x / D_{11}`$): the clamp holds the strip's bending across, so the moment peaks 2.1 % above $`F L / b`$ at mid-width and falls 3.1 % below at the sides nearest its edges, adding up over the width to $`F L`$. CalculiX's expanded shell reads that root at its first Gauss point, 1.9 % and 1.1 % above ours at 10 and 5 mm.

### 20.14 A part's natural frequencies (`part_modes.py`)

<!-- also: vibration of a part, modal analysis of a part, frequencies setup, resonance of a panel -->

A setup's `"analysis": "frequencies"` (ADR-0202) finds the part's lowest `modes` natural frequencies, 6 unless it says, with its supports held and no load on it, on our shell whichever shell would answer the part under loads (Section 20.8): the mesh, the laminates and the holds of a static solve, each region's mass from its plies' densities (Section 19.9). The setup's check refuses a frequencies setup with a load (a load that stiffens the part is not taken yet), a support that moves, probes or paths, solid walls, or a wall whose mass is not known. Each mode answers its frequency, where its shape moves most (the wall, the place, and across the wall or in its plane, its largest motion within 45 degrees of the wall's normal or not) and its share of the part's mass along x, y and z; the answer adds how much of the mass the modes found cover. A mode's shape has no size of its own, so it has no stress: no strength ratio, no singular point and no linear check, and its standing opens with the lowest frequency. Its checks: the mass its modes move is the walls' mass per area times their area, and the mesh beside small features. The second solver (ADR-0202 amendment 2) solves the same mesh with CalculiX's composite shells in a `*FREQUENCY` step, each material with its density, and its frequencies must agree with ours mode by mode within 3 %. No Abaqus or Ansys file of a frequency step is written yet. The answer is computed by `solve_modes`. The cantilever strip of the part flow, 200 by 20 mm of the cross-ply at 2.5 mm, vibrates first at the beam's frequency within 1 %, moving most across the wall at its tip, with 61.3 % of its mass in a shake across it; its second bending mode is the beam's within 2 % and carries 18.9 %, its third 6.5 %, as a beam's do, and between them lie a twist, which carries none, and a bend in its plane, which carries 62.7 % of the mass along its width. At 5 mm CalculiX's frequencies are ours within 0.1 % on its bends and 1.3 % on its twist (`fea/tests/test_part_modes.py`). The twin's reading of CalculiX's printed frequencies is computed by `read_frequencies`, and the comparison is computed by `modes_twin_check`.

<!-- code: solve_modes, read_frequencies, modes_twin_check -->

### 20.15 A part's buckling (`part_modes.py`)

<!-- also: buckling of a part, buckling setup, buckling load factor of a panel, will it buckle, critical load of a part -->

A setup's `"analysis": "buckling"` (ADR-0202 amendment 1) solves its loads on our shell, whichever shell would answer the part under loads, with the answer a static solve gives (Section 20.3), and on the membrane forces that solve leaves in the walls finds the lowest `modes` factors, 4 unless it says, that the loads times each would buckle the part at (Section 19.10). Each mode answers its factor and where its shape moves most, as a natural mode does (Section 20.9); the answer adds the lowest factor, or none where the loads as stated pull more than they press, with the factor up to which there is none (ADR-0202 amendment 6), and the lowest factor of the loads reversed where the search found one. Its own check, `buckling`, passes where the lowest factor is above 1; at or below 1 the part buckles before its loads are reached, so the stresses and displacements answered for the full loads do not stand, and its standing fails it. A moving support's moves are part of the loads the factor multiplies, and a pressure is taken as it acts on the flat part, not as it follows the part's turn. The second solver checks the static answer the factors are read on, and CalculiX's `*BUCKLE` step on the same mesh checks the factors themselves, mode by mode within 3 % (ADR-0202 amendment 2). CalculiX's buckle step, as measured, finds the factors nearest 1, not the lowest: on the panel pressed at 14 times its buckling load it missed the two lowest. So it solves the loads times our lowest factor and a tenth and a hundredth of that (ADR-0202 amendment 3). The run at our lowest factor's loads, whose factors lie near 1, gives the modes compared with ours, each as it found it however close two lie; the runs at the smaller loads add only a factor below that run's lowest, each such mode once, so a mode below ours that our solve missed is found there and fails the check. Their factors above it are not taken: far from 1 its search does not settle them (a shear web twice as long as deep came back 9.90 for its third mode at our factor's loads and 11.28 at a tenth of them), and joining factors found within 0.5 % as one mode had joined that web's two lowest, 0.4 % apart, and failed a right answer. The twin's factors are computed by `twin_factors`. No Abaqus or Ansys file of a buckle step is written yet. The answer is computed by `solve_buckling`. A job refines the whole mesh until the lowest factor settles (Section 20.11, ADR-0202 amendment 4), and the check `buckling factor` says whether it did, the error left, or that it is not known from this mesh; a solve not refined so, a mesh study's or one solved directly, is one mesh's, and its standing says the factor was not checked. The cantilever strip of the part flow, 200 by 20 mm of the cross-ply, pressed along its length at its free edge, buckles at Euler's load within 0.03 % at 5 and at 2.5 mm, moving most across the wall at its tip, its next two modes at 8.98 and 24.8 times it as a column's are at 9 and 25; pressed at twice Euler's load its factor is 0.5 and the standing fails it; pulled, its only factor is that of the loads reversed. CalculiX's factors are ours within 0.3 % on the strip and 0.53 % on the panel's four lowest, pressed at 20 times Euler's load the scaled buckle steps still find the two lowest, 0.05 and 0.45, and handed an answer that left the lowest out the twin fails it (`fea/tests/test_part_buckling.py`). The reading of CalculiX's printed factors is computed by `read_buckling_factors`.

Nineteen idealized aerospace panels in `fea/checks/buckling_cases/` each buckle at a load printed in a public NACA or NASA report (ADR-0202 amendment 3): skin panels simply supported, or with clamped sides, under compression (NACA TN 3781, Report 733); spar webs simply supported or clamped in shear (TN 1222, TN 1559); outstanding flanges with a hinged or a clamped base and a free tip (Report 734); compression and shear together (TN 1223); carbon-epoxy webs of unidirectional plies (NASA TN D-7996); and a metal panel with six blade stiffeners under compression, shear and both (NASA TP-2215, against EAL's factors). On panels 100 mm deep and 1 mm thick at 2.5 mm, compression is within 0.15 % of the printed values, which are exact, and shear, alone or with compression, from 0.61 % below to 0.31 % above them, whose own error the reports put at about 1 to 1.5 %; the blade-stiffened panel at 12.7 mm is 0.70 to 1.19 % below EAL, and 0.69 % below VIPASA in compression (`fea/tests/test_buckling_cases.py`). How a case is held decides its factor as much as the solver does. A simply supported edge holds the motion out of the wall and the turn along the edge, as the plate theory's does; holding the motion out of the wall alone leaves this shell, whose turns are its own, a softer edge: a square plate pressed along its length reads 0.6 % low at b / t = 100 and 1.7 % at 50 at 2.5 mm, lower still as the mesh is refined, and CalculiX's shells read the same. The panel's own plane is held only against moving as a whole, so the balanced edge loads leave the uniform membrane forces the printed loads are worked on; a hold that stops the panel widening under compression presses it across, and on the blade-stiffened panel a hold of the blades' sideways motion at its ends took the compression factor from 0.964 to 0.711, where with Poisson's ratio 0 both holds give 0.97. A clamped web twice as long as deep in shear reads 0.53 % below the printed 10.34 at 2.5 mm and 1.0 % below at 1.25 mm, and CalculiX 1.2 % below on the 2.5 mm mesh: both lie below the report's lower limit, 10.32, still within the mark of 1.5 %.

<!-- code: solve_buckling, read_buckling_factors, twin_factors -->

### 20.16 Walls bonded face to face in a part (`part_solve.py`)

<!-- also: doubler on a skin, bonded doubler, patch over a hole, flange bonded to a skin, connections setup, bonded walls -->

A setup's `connections` state walls bonded face to face, the wall bonded to and the wall bonded on it (ADR-0204), which the check holds to two flat, parallel surfaces half their layups' thicknesses apart within 5 %. The surfaces are cut with a copy of each laid on the other, so each holds the other's outline, a copy's piece on no wall (over a hole, past an edge) taken away; each piece of the wall bonded on over a piece of the other of the same shape is meshed as that piece is, node over node, so every tie is a node on a node (Section 19.11). The overlap is computed by `bonded_ties`: a node whose foot falls on no element (over a hole of the wall under it, past its edge) is left free. Where the bond ends, at a tied node of the bonded wall's outline or beside a free one, a rigid bond passes the load across in a peak an adhesive's give would spread: there a ply's stress is not known from one mesh (Section 20.3's singular places), and the twin leaves it out. CalculiX ties the faces that face each other (`*TIE` between element faces), through its expanded bricks: their faces' translations alone, so its bonded walls turn apart by their own shear and bend a little softer. The tie it is given is computed by `tie_lines`. On a strip doubled along its length, bent at its tip, the walls as solid layers (Section 15.12's bricks) give 3.721 mm, our bonded pair 3.694 mm, 0.7 % short as the one shell of the stack is, and CalculiX's 3.793 mm, 1.9 % past; the twin compares a bonded part's displacements within 3 % and its stresses as any part's. The bond is in the answer's `connections`, each with its area, its nodes tied and left free and whether it was meshed alike, computed by `bonds_answer`. A strip with a doubler along its length is the one strip of both stacks, loaded at its middle with the moment of the force's offset, within 0.2 %, and vibrates at its frequencies within 0.3 %; a doubler over the strip's middle carries its stiffness's share of a pull there and none past its ends; one past the strip's end is bonded over its first half; CalculiX's twin passes, and its frequencies and buckling factors of the doubler over the middle are ours within 1.8 and 1.3 % (`fea/tests/test_part_bonded.py`).

<!-- code: bonded_ties, tie_lines, bonds_answer -->

### 20.17 Walls bonded through an adhesive in a part (`part_solve.py`, `part_shell.py`)

<!-- also: doubler adhesive, bondline stresses, adhesive peel at the doubler end, adhesive margin, mesh fine enough for the adhesive peak -->

A bonded connection with an `adhesive` is meshed as a rigid bond is, node over node, and each tie becomes the springs of Section 19.12 with the node's share of its wall's elements bonded all round; this is computed by `adhesive_layers`. The answer gives the layer's largest shear, peel and press with their places, and whether the elements there hold each peak: within $`0.4/\omega`$ of the shear lag, $`\omega^2 = (G/t)(1/A_1 + 1/A_2)`$, and $`0.2/\lambda`$ of the peel, $`\lambda^4 = k_n(1/D_1 + 1/D_2)/4`$, from each wall's softest in-plane and bending stiffness, so each peak within about 2 %; with the adhesive's strengths, the factor on the loads that brings the layer to one first. This is computed by `layer_answers`. A glued bond's ends are not singular places. For a 0.2 mm film of $`G`$ = 800 MPa between IM7/8552 walls of 1.46 and 0.73 mm the peel needs elements of 0.13 mm at the doubler's ends. The layer's thickness moves the doubler off the skin: a one-sided doubler over a strip's middle, pulled at the skin's mid-surface, takes about 1 % less of the load for each 0.01 mm, a fifth less through 0.2 mm; a 0.01 mm layer at the stiffest modulus carries as the rigid bond within 1.5 %. CalculiX's twin solves the layer as one twenty-node brick through it under each element, its faces' nodes tied to both shells' faces; this is computed by `adhesive_brick_lines`. Eight-node bricks hold the layer too stiff, their linear faces tied to the shells' quadratic ones (11, 4.5 and 1.4 % stiffer at 5, 2.5 and 1.25 mm); the twenty-node bricks are ours within 0.5 % at 2.5 mm and 1.1 % at 5 mm, the plies' stresses within 0.11 % at 95 % of faces, the frequencies within 1.6 % and the buckling factors within 0.85 % (`fea/tests/test_part_glued.py`).

<!-- code: adhesive_layers, layer_answers, adhesive_brick_lines -->

### 20.18 A part's plies followed to failure (`part_damage.py`)

<!-- also: progressive failure of a part, ultimate load of a panel, what load does it finally carry, ply failure after the first, last ply failure, failure path -->

A setup's `"analysis": "progressive"` (ADR-0205) solves its loads on our shell, whichever shell would answer the part under loads, with the answer a static solve gives (Section 20.3), then follows its plies to failure as the loads rise (Section 19.13). The answer adds the factor on the loads at the first ply failure, by Hashin, and at the ultimate load, why it stopped, the first 60 failures in order (the factor, the walls, the ply counted from side A, its angle, the mode, how many elements and where the first lies, and whether it spread at a constant load), and the largest displacement at each factor. Where every failure took its whole wall section at once the state was the same everywhere, and the ultimate load is the laminate's, whatever the mesh: the strip of the part flow, pulled and pressed free to narrow, fails ply by ply as laminate theory's ply discount says on elements of 2.5, 5 and 10 mm (`fea/tests/test_part_progressive.py`). Where the failure began at a peak of stress it gathers into the elements there, and a ply discount has no length of its own, so the ultimate load falls as those elements shrink: the skin panel pulled at its free end first fails at the 16 mm hole's edge, in its 90 degree plies by matrix tension, at 6.75, 6.52 and 6.37 times its load with its rings' own elements (about 0.8 mm) and with elements of 0.5 and 0.35 mm round both holes, as the hole's peak is resolved, and gives way at 13.39, 11.39 and 11.75 times: an ultimate load that follows no trend as the elements shrink. The answer then says the ultimate load is not settled, only on this mesh, and that the first ply failure is the number to use; its check `ultimate load` warns. The answer is computed by `solve_progressive`.

<!-- code: solve_progressive -->

### 20.19 A part's plies softened by their fracture energies (`part_damage.py`)

<!-- also: crack band in a part, fracture energies of a ply material, ultimate load that settles, mesh objective ultimate load, published fracture energies IM7/8552 -->

A progressive setup's `"law": "crack band"` (ADR-0205 amendment 1), or fracture energies stated in its `fracture_energies`, follows the part's plies to failure as Section 19.14 softens them; the default stays the ply discount (Section 20.13). Each ply takes the energies the setup states for its material, else the published ones of a library material (IM7/8552: 81.5, 106.3, 0.277 and 0.788 kJ/m² for fibre tension and compression and matrix modes I and II, Camanho, Maimí and Dávila 2007, Tables 3 and 5); a material with neither is refused in words. This is computed by `energies_of`. The answer gives the law, the energies used and where they came from, the first ply failure, the ultimate load and the state at it: for each section's ply and mode the factor where its first element's middle reached it, the walls, how many elements and how many softened through, and where the first lies; the energy the cracks took; the elements longer than their ply could soften in and the size that would (`element_needed_mm`). The ultimate load is settled only where no such element failed at once short of its whole wall section and no matrix crack gathered into part of a section: the matrix modes' coarse teeth (0.3, within 3 %) moved the panel's ultimate load by −3.0 % to +1.2 % as they were refined on its two coarsest meshes, not one way, and the finest read lowest, so wherever a matrix crack gathers the answer says the ultimate load may read high by a few per cent whatever the mesh (3 % on this one panel, `MATRIX_TEETH_HIGH`, a measurement and not a bound). This is computed by `crack_band_answer`. A strip in one state gives way within 0.6 % of laminate theory's last ply failure. As solved before ADR-0205 amendment 12 and not since, the skin panel pulled at its free end gives way at 14.81, 13.95 and 13.65 times its load with hole elements of about 0.8, 0.5 and 0.35 mm and an 8 mm far field, and at 13.48 times with 0.5 mm at the holes and 2 mm elsewhere: falling by 5.8 % then 2.1 % as the hole's elements shrink, where the ply discount's fell from 13.39 to 11.39 and turned to 11.75. The matrix modes of IM7/8552 soften only in elements up to about 0.88 mm, so where their cracks reach larger ones the ultimate load still hangs on the mesh and the answer says so, with the size it needs. Each run took 773 to 1,155 solves. It is not answered on a part cut at a symmetry plane (ADR-0205 amendment 9): a break along the cut lies half in the mirror image, and the row of elements on the cut would be charged its whole energy where its share is half.

<!-- code: energies_of, crack_band_answer -->

With no load and a support that moves its edges (ADR-0205 amendment 3) the moves are raised instead of the loads, as Section 19.14 follows a part pulled by its supports. A moved support $`s`$ moves by $`\lambda m_s`$ at the factor $`\lambda`$, $`m_s`$ its stated move, and the force it puts on the part along its move is $`P_s = \sum_{n \in s} R_n \cdot m_s / |m_s|`$, the reactions $`R_n`$ at its own nodes, positive where it does work on the part. Its curve is $`(\lambda |m_s|, P_s)`$ at each step, from the part at rest. The part is linear up to its first tooth, so the stiffness it starts at is $`P_s / (\lambda |m_s|)`$ there, and the first ply failure, by Hashin at the worst point of a ply, is at the move $`\lambda_1 |m_s|`$ and that stiffness times it. The largest force is at the step where the work of the moves, $`\lambda \sum_s P_s |m_s|`$, is largest. This is computed by `pulls_of`. The stages are each mode of each ply angle where it first begins, in the order of the curve's points, since a curve that turns back is not ordered by its factors; what begins at the point of the largest force is what ends its rise. This is computed by `stages_of`. A mode begins at a peak of stress, such as a grip's corner, at a force that falls as the mesh is refined; where it has begun over half of its ply is a stage of its own (ADR-0205 amendment 6), and that is where a test's curve bends. Where no element size is stated, a pull's is $`0.42 \min 2 G E_1 / X^2`$ over its plies' two fibre modes, the length past which a fibre crack's line snaps back, not under the size a part takes by itself nor over a fourth of its narrowest wall, so that its mesh and the two coarser ones it is judged on all soften and a break gathers into one row. The size is computed by `pull_element_size`. The rows the walls are laid in are computed by `pull_rows`. The check passes where the run went on past the largest force, so that it is the part's and not only the largest so far (`pulled_check`). The part flow's strip $`[0/90/0/90]_s`$ of IM7/8552, free to narrow and pulled by its end, answers laminate theory's stiffness, first crack and largest force on elements of 5 and 2.5 mm: 12,306.5 N/mm, 17,678.5 N at 1.43651 mm and 36,587.7 N at 3.13834 mm, each to five figures.

<!-- code: pulls_of, stages_of, pull_element_size, pull_rows -->

A model read from a file whose plies state Hashin's strengths and fracture energies and whose boundaries move (ADR-0105 amendment 2) is followed the same way on the file's own mesh, each ply with the file's strengths and its energies by mode (Section 19.14). A boundary's move is what the file's step ends at, of time $`T`$: $`u\,a(T)`$ for a displacement $`u`$ along an amplitude $`a`$, $`vT`$ for a velocity $`v`$, and $`v\int_0^T a\,dt`$ for a velocity along an amplitude, the integral by Simpson's rule on 64 pieces between the amplitude's points; an explicit dynamic step is solved without mass, as the slow pull it states. A node coupled to a reference node follows it as a rigid body, $`\mathbf{u} = \mathbf{u}_r + \boldsymbol\theta_r \times (\mathbf{x} - \mathbf{x}_r)`$, in the directions the coupling names, so the reference node must be held or moved in all six. The largest force is read on that one mesh and is said not to be settled. The holds and the integral are computed by `holds_of` and `Amplitude.area`.

<!-- code: holds_of, Amplitude.area -->

A file's part of continuum shells, one element through the thickness (ADR-0105 amendment 3), is the shell on its mid-surface. An element lists its bottom face's four nodes and then its top face's, and its plies are stacked from the bottom to the top along the element direction the section states (the third unless it says otherwise). Each node $`b`$ of the bottom face has one node $`t`$ across the thickness; the pair becomes the node at $`\tfrac12(x_b + x_t)`$, and the thickness is $`h = z_t - z_b`$, the same everywhere on a flat plate. The section's layer thicknesses $`t_k`$ are relative for these elements, so ply $`k`$ is $`h\,t_k / \sum t`$ thick. A shell's normal stays straight and does not stretch, so the two faces move as $`u_{t,b} = u \pm \tfrac{h}{2}\theta`$: both held along x with the same value hold $`u`$ and the turn $`\theta_y`$, both along y hold $`v`$ and $`\theta_x`$, and one face held alone would be a line support off the mid-surface, which is refused. Forces $`F_b`$ and $`F_t`$ along x or y are the force $`F_b + F_t`$ and the moment $`\tfrac{h}{2}(F_t - F_b)`$ on the mid-surface; equal ones are read and unequal ones refused, since the model is solved in its plane. A pressure $`p`$ on a side face is the force per length $`p\,h`$ on the mid-surface's edge. The mid-surface and what the file states on it are computed by `mid_surface` and `_PartBuilder.collapse`.

<!-- code: mid_surface, _PartBuilder.collapse -->

### 20.20 A part held as a whole where no load pushes it (`part_rigid.py`)

<!-- also: panel resting on beams, simply supported on two edges, rigid body motion, moves without bound, singular stiffness, least restraint, 3-2-1 support, statically determinate hold -->

A part's supports may leave it free to move as a whole: a panel simply supported on its two long edges slides across them in its plane, and one on rollers along them is free to slide two ways and turn in its plane. Its stiffness is then singular. Where no load does work in such a motion, the part is in equilibrium in it with no support, and holding it there changes nothing; ADR-0169 amendment 10 holds it at the fewest points that stop each such motion.

The six motions of the whole part are a translation $`t`$ and a turning $`\omega`$ about the middle $`c`$ of its nodes' box, written as $`q = (t, \omega L)`$ with $`L`$ the box's diagonal, so that both halves are lengths. A node at $`x`$ held along a unit direction $`a`$ stops them by $`a \cdot (t + \omega \times (x - c)) = [a, ((x - c)/L) \times a] \cdot q`$, and a turning held about $`a`$ by $`[0, a/L] \cdot q`$. The motions the held freedoms leave free are the null space of these rows. The loads' work in a free motion $`q`$ is $`[F, M/L] \cdot q`$, with $`F`$ their resultant force and $`M`$ their resultant moment about $`c`$: each pressure and acceleration summed over its elements at their middles, an edge force at its segments' middles weighted by their lengths, a point force at its point, an edge moment as stated. Where that work is within $`10^{-6}`$ of the loads' own size in every free motion, each is held in turn at the corner node and axis of the part whose row stops most of what is still free, a node a support already holds first among equals. Each hold stops one more motion and no more than are free, so the holds are statically determinate: the loads, doing no work in the motions they stop, put no force on them, and no stress changes. Where a load does work in a free motion, nothing is held, and the part is refused as moving without bound under it. A static solve, plies followed to failure and buckling are held so (buckling since ADR-0169 amendment 18): a flat panel simply supported free in its plane is free to slide and turn in it, its buckle moves it out of its plane, and where it is held in its plane does not change its factor. A part held nowhere is not buckled, and a part's natural modes keep the supports as stated. The answer's check `held as a whole` names each point and axis. Computed by `rigid_holds`, `held_whole` and `held_check`.

<!-- code: rigid_holds, held_whole, held_check -->

A part pulled by a support that moves, with no load on it (ADR-0169 amendment 20). A moved support sets the freedoms it holds to values $`d`$ and pushes the part in those freedoms alone; a free motion is one no held row stops, so the supports' forces do no work in it, and every free motion is held as above with no test of work. A coupon whose grips hold each end along the pull alone is free to slide across the pull, to lift, and to turn about the pull and about its width: it is held across the pull at one corner and out of its plane at three, and it stretches in the one state laminate theory gives. Where one motion of the whole part meets every held row at its set value, $`\min_q \lVert R q - d \rVert \le 10^{-9} \lVert d \rVert`$ with $`R`$ the held rows, the part follows its supports unstrained (moved at one end and held nowhere else, or moved alike at both ends): there is no force to answer, and the solve refuses it in words. Checked by `carried_whole`.

<!-- code: carried_whole -->

A free turn the moves act on (ADR-0169 amendment 21). The rows above are a motion's first order. A turn $`\omega`$ of the whole part by a small angle $`\theta`$ moves a point at $`r`$ from the centre by $`\theta\, \omega \times r + \tfrac{1}{2} \theta^2\, \omega \times (\omega \times r)`$: beyond its first share, the part's ends come nearer along the line between them. A freedom held along $`a`$ cannot follow, so it is changed by $`\theta^2 g`$ with $`g = \tfrac{1}{2}\, a \cdot (\omega \times (\omega \times r)) = \tfrac{1}{2} [(\omega \cdot r)(\omega \cdot a) - (a \cdot r)\, \omega \cdot \omega]`$, a quadratic form in the free motions; a held turning is not changed, since a turn about one axis keeps its rotation vector. Only what no motion of the whole part can give back strains it: $`g`$ and the set values $`d`$ are each taken with their least-squares fit by the rows removed, $`\bar g`$ and $`\bar d`$. The part's strain energy is a positive quadratic form $`\tfrac{1}{2} v^T S v`$ of such values, so with the turn it is that of $`\bar d - \theta^2 \bar g`$, and changes by $`-\theta^2\, \bar d^T S \bar g`$. Where $`\bar g = \kappa\, \bar d / |\bar d|`$ for every pair of free motions, the sign of the form $`\kappa`$ decides whatever $`S`$ is: no positive direction (a pull, which a turn would stretch more), the turn costs energy and holding it changes nothing; a positive one (a push, which a turn relieves), the part swings away at no load and is refused. Where $`\bar g`$ is nothing the turn does not matter, and where it is neither, the sign hangs on $`S`$ and the part is refused. A buckling factor is found only where $`\bar g`$ is nothing for every free motion. The reason a part's free motions may not be held is computed by `turned_by_moves`.

<!-- code: turned_by_moves -->

Where $`\bar g`$ is neither nothing nor a multiple of $`\bar d`$, the solved part answers (ADR-0169 amendment 22). The supports put forces $`f_k`$ on the part at $`r_k`$, which balance one another, and $`\bar d^T S`$ is those forces along the held freedoms; so the energy the turn releases is the forces' work in its second-order motion, $`\theta^2 \sum_k f_k \cdot \tfrac{1}{2}\, \omega \times (\omega \times r_k) = \theta^2\, \omega^T M \omega`$ with $`M = \tfrac{1}{2} \sum_k [\mathrm{sym}(f_k r_k^T) - (f_k \cdot r_k) I]`$. For a strip pulled by $`P`$ over a length $`L`$, $`M = -\tfrac{1}{2} P L (I - e e^T)`$ with $`e`$ along the pull: every turn of the pull's line costs energy, and pushed, releases it. A part is refused where $`M`$ has a positive direction among its free turns beyond $`10^{-6}`$ of $`\sum_k |f_k| |r_k|`$; a pull followed to failure is read at every step up to its largest force. Whether a free turn releases energy under the supports' forces is computed by `turned_by_forces`.

<!-- code: turned_by_forces -->

A free motion is a turn only where its turning half $`\omega L`$ is more than $`10^{-8}`$ of the motion (ADR-0169 amendment 23): a part free only to slide has a turning half of rounding's size, and a slide changes nothing at the held freedoms. The turning halves judged are computed by `turning`.

<!-- code: turning -->

### 20.21 The bending stiffness a strip's deflection implies (`part_beam.py`)

For a flat strip held at its ends and loaded normal to itself, the EI of a uniform beam with the strip's length L, supports and loads that deflects as the solved strip does, at the same place:

`EI = w_1(s) / w(s)`,

with `w_1(s)` the deflection at the station s of the beam of EI = 1 and `w(s)` the strip's. Computed by `implied_stiffness`. The beam is solved by two-node elements of cubic deflection, with a node at each force, at each end moment and at s, and a uniform load's work-equivalent end forces `q h / 2` and moments `± q h² / 12`; its nodal deflections are then exact for a uniform beam (Cook, Malkus, Plesha and Witt, Concepts and Applications of Finite Element Analysis, 4th ed., Sections 2.3 and 2.5). The textbook's cases follow (Gere and Goodno, Mechanics of Materials, 8th ed., Appendix H): `F L³ / (3 δ)`, `M L² / (2 δ)` and `F L³ / (8 δ)` at the tip of a cantilever under an end force, an end moment and a load spread evenly; `F L³ / (48 δ)` and `5 F L³ / (384 δ)` at the middle of a simple span under a force there and a spread load; `F L³ / (192 δ)` and `F L³ / (384 δ)` at the middle of one clamped at both ends.

It is an apparent stiffness. The strip's transverse shear is counted as bending, which lowers it. A strip wide for its length cannot curve freely across its width, which raises it from `b / d11` toward `b D11`, with b the width and d the inverse of the laminate's ABD. A laminate that couples bending with twist or stretching is given the EI of its deflection alone.

Units: mm, N and N mm in, N mm² out. Checked in `tests/test_part_beam.py` against each closed form, and a solved cross-ply strip against `b / d11`.
<!-- code: implied_stiffness -->

### 20.22 A damaged part and a round stepped patch (`damaged_part.py`, `site_mesh.py`)

<!-- also: open hole strength, point stress criterion, residual strength of a damaged panel, load a damaged part can still carry, step patch, scarf repair, repaired panel strength -->

A part with a round place of damage on one flat wall is solved undamaged, damaged and repaired under the same loads (ADR-0237). The place is left out of the part's own mesh (Section 15) and filled with circles of elements that join it node for node on the place's rim: rows that start short at each end of a step, and beside a hole rows whose middles lie on the distance the fibres are read at. The place's mesh is computed by `lay`.

<!-- code: lay -->

**The plies.** Damage through the wall leaves a hole. Damage some plies deep leaves the plies under it on their own middle, off the wall's drawn surface, so the load through them bends the wall there. The patch is a second layer of elements over the first, its plies those cut out of each step, on the plies left under it, glued through the adhesive as in Section 19.12 with $`k_t = G/t`$ and $`k_n = 2G(1+\nu)/t`$. A place meshed with no damage in it gives back the plain solve's displacements within 0.2 %. Each state's circles and their plies are computed by `rings_of`.

<!-- code: rings_of -->

**The first row at a step's end.** Where a step ends the load moves from one mid-surface to another, so the plies left under it and those laid over it bend, and the adhesive that holds them together straightens them again as a beam on an elastic foundation,

```math
\ell = \left(\frac{4 D}{k_n}\right)^{1/4},
```

$`D`$ the stack's bending stiffness, free to stretch, in its softest direction, and never more than its thickness. For a single ply it is about that. The first row is $`\ell/20`$ deep for the thinner of the two stacks, a twentieth of a stack's thickness where no adhesive holds it, and 0.4 mm at most, where the adhesive's shear is settled. A stress that falls as $`e^{-x/\ell}`$ is then read at the first element's middle within 2.5 % of its value at the end. Within a stack's thickness of a step's end plates cannot follow the stress through the plies, and a load read there is said to be an estimate: solids gave up to 1.9 times the plates' stress across a ply's fibres with up to two plies a step, and up to 3.3 times with four. Each answer is checked: the state is solved once more with those first rows half as long, and a load its linear solve moves by more than 3 % is said not to have settled. These are computed by `end_length`, `beside_step` and `settle_check`.

<!-- code: end_length, beside_step, settle_check -->

**The walls' own pull.** A thin wall pulled in its plane straightens as it deflects, and one pushed bends more, which a linear solve leaves out. Each state is solved with the geometric stiffness of its own in-plane forces (Section 19.10), of the deflection $`w`$ out of the wall's plane alone, as von Karman's plate has it:

```math
\big(\mathbf{K} + \lambda\,\mathbf{K}_G^{w}(\mathbf{N})\big)\,\mathbf{u} = \mathbf{f},
```

$`\mathbf{N}`$ the forces of the linear solve at the loads as stated and $`\lambda`$ the factor on the loads the state carries. That factor is read from the solution itself, so the two are brought together: each solve's factor is the next one's $`\lambda`$ until they agree within 2 %, the middle of what the solves have bracketed where one would leave it. Where $`\mathbf{K} + \lambda\mathbf{K}_G^{w}`$ is not positive definite the walls have buckled under the load tried. The state carries its buckling load (Section 20.15) when its fibres still hold at 95 % of it. This is computed by `load_carried`.

<!-- code: load_carried -->

**What a state carries.** The first fibres to break: in a ply's own axes, the least of $`F_{1t}/\sigma_1`$ or $`F_{1c}/|\sigma_1|`$ over both faces of every ply at each element's middle, and for a woven ply the same across. Beside a hole the elastic stress peaks at the edge and a laminate does not fail there, so the fibres are read $`d_0`$ = 0.75 mm from it, Whitney and Nuismer's point stress rule put on each ply's fibres (Camanho, Maimí and Dávila 2007, NTRS 20070035071, eq. 12): the laminate's load along the edge there, $`N_{tt}`$ with its moment, put on the laminate by itself. The $`d_0`$ is that report's, measured on one hole size of an IM7/8552 laminate; it is an assumption for any other, and a request may state its own. A solved quasi-isotropic plate six diameters wide comes to the report's formula within 1 %, and to its tests at 2, 4, 6, 8 and 10 mm within +15, +5, 0, +7.5 and +2 %. The rule reads small holes high.

A laminate whose load no fibres hold, as $`[\pm 45]`$ pulled along 0, carries its first failure and no more. It is told by cracking every ply's matrix, 1 % of $`E_2`$ and $`G_{12}`$ kept: the laminate then gives more than twice as much under the load, or its fibres take more than 1.25 times the stress. The three are computed by `beside_holes`, `fibres_along_edge` and `held_by_matrix`.

<!-- code: beside_holes, fibres_along_edge, held_by_matrix -->

**Where damage starts.** The first ply to reach the setup's criterion or, under a patch, the adhesive to reach its shear strength, its elastic limit, $`\tau = |\boldsymbol\sigma_t|`$ at the layer's nodes. What the adhesive takes past that limit is not worked, so a repaired part's load lies between the elastic limit and the load its fibres break at.

**The patch suggested.** For damage of $`n`$ plies and radius $`a`$, step $`k`$ of $`m`$, counted from the widest, is cut to the radius $`a + (m-k)\,l`$, $`l`$ the step's length, and the patch is $`2a + 2(m-1)\,l`$ across. Without a stated value, $`m = n`$ up to 20 plies and more plies to a step past that, and $`l`$ is the shortest of 6, 8, 10, 12.5, 15, 20 and 25 mm at which the slice along the principal load, as the stepped lap of the engine's theory page (Section 16), has 95 % of the elastic limit of the longest that fits within 90 % of the way to the wall's nearest edge, hole or joint. With every node held flat, as the slice holds the wall, the solved patch's peak shear comes to the slice's within 3 %. The suggestion is computed by `suggested_patch`, on the slice's limit computed by `hand_limit`.

<!-- code: suggested_patch, hand_limit -->

**A pressure** is worked while the undamaged wall leaves its plane by less than half its thickness at the load it carries. Past that a wall held at its edges carries by stretching, which none of these solves follow, and the part is refused.

A published panel (DOT/FAA/TC-24/38, Section 2.2.2: 40 by 24 in, 19 plies, a 3.50 in hole, a stepped patch 12.00 in across), with the library's IM7/8552 for its material, which the report does not give: damaged, its fibres break at 5,580 microstrain, where the report puts notched structure at 4,000 to 6,000; repaired, the adhesive reaches its elastic limit at 4,900 and the fibres break at 11,070, and the panel broke at 7,777. All of it is checked in `fea/tests/test_damaged_part.py`.

Not in it: damage at an edge, a support or a load, on a curved wall or in two places; plies that part round the damage; the load the bond lets go at; fatigue, moisture and temperature.

### 20.23 A wall in compression, its buckling not checked (`part_pressed.py`)

<!-- also: buckling not checked, wall in compression, compression of a part, does a pushed part buckle, membrane force of a wall, warning on a pushed part -->

A static answer and a part's plies followed to failure judge plies alone, and a thin wall in compression may bend away long before a ply reaches its strength. Each says so where its loads compress a wall (ADR-0202 amendment 5). A wall's force in its own plane is its plies' stresses added through the thickness, in its region's axes,

```math
\mathbf{N} = \sum_k \mathbf{T}^{-1}(\theta_k)\,\bar{\boldsymbol\sigma}_k\,t_k ,
```

and the most compression it takes in any direction is the smaller principal value,

```math
N_{min} = \frac{N_x + N_y}{2} - \sqrt{\left(\frac{N_x - N_y}{2}\right)^2 + N_{xy}^2} .
```

It is below zero under shear too, which compresses along one diagonal. It is read against the wall's mean force, the root of the mean square of its larger principal value over its area. A wall counts as compressed where $`-N_{min}`$ is more than three tenths of that over more than a twentieth of its area, or more than a tenth of it over more than a third. A pulled wall has compression beside a hole and near a grip, which these limits leave out: a strip 36 mm wide pulled past a hole of 24 mm has compression past three tenths over 4 % of its area. A wall whose mean force makes less than a thousandth of its largest ply stress only bends, and is not counted. The limits decide whether a sentence is said; they enter no stress, ratio or load. An input file followed to failure is read by the same limits on the forces its moves make before any ply fails. The factor itself is found beside the answer where our shell holds its solution (Section 20.24), or by Section 20.15, asked for as its own analysis. The force per width at each place is computed by `membrane_forces`, the walls that count as compressed are computed by `pressed_walls`, and which sentence follows is computed by `not_checked`.

<!-- code: membrane_forces, pressed_walls, not_checked -->

A strip 20 mm wide pushed by 100 N reads $`N_x = -5000`$ N/m in the middle, its force over its width, at any ply angles, and is named; pulled, or bent out of its plane, it is not (`fea/tests/test_part_pressed.py`).

### 20.24 Whether a part buckles before its plies fail (`part_beside.py`)

<!-- also: buckling beside a static answer, which comes first buckling or ply failure, local buckling, wrinkling of a pulled sheet, buckling before strength -->

A static answer gives the strength ratio its first ply fails at, and a part's plies followed to failure the largest factor they carry; call either $`L`$. The solution already holds the stiffness and the membrane forces of Section 19.10, so beside such an answer on our shell the lowest factor $`\lambda_1`$ on its loads that buckles the part is found and set against $`L`$ (ADR-0202 amendment 7). It is asked for up to $`10L`$, or to ten times the loads where $`L`$ is under one: $`\mathbf{K} + 10L\,\mathbf{K}_G`$ positive definite shows there is none, by one factorization. Otherwise the lowest is closed in on by the same question, as Section 20.15 does, to within a ratio of 1.4, and found from just under it. Where the same loads on another mesh gave a factor $`\lambda_c`$, two factorizations show whether the lowest lies between $`\lambda_c/1.4`$ and $`\lambda_c`$ and stand for the closing in; where it does not, they still say on which side of them to look. Every step is one factorization, so the time a search takes is known however far apart the two meshes' factors lie.

Where $`\lambda_1 \le L`$ the part buckles first, and the answer says so before its strength: past $`\lambda_1`$ it bends out of its shape, which a linear answer does not follow. It may carry more once it has buckled, as a pulled sheet wrinkled beside a hole does.

A mesh is too stiff in a wave its elements are too long for, and gives that wave's factor high or not at all. A wall under a force $`N_n`$ per width along a direction $`n`$, below zero where it presses, buckles by itself in no wave shorter than the half length $`h`$ with

```math
-\lambda N_n = \frac{D_n (\pi/h)^2}{1 + D_n (\pi/h)^2 / H_n} ,
```

$`D_n`$ its bending stiffness along $`n`$ with the forces in its plane free ($`\mathbf{D} - \mathbf{B}\mathbf{A}^{-1}\mathbf{B}`$) and $`H_n`$ its transverse shear stiffness: bending into a shorter one costs more than the load gives, whatever holds its edges. An element is pressed along $`n`$ within $`\tfrac12 \arccos(m/r)`$ of the direction of its least force, $`m`$ and $`r`$ the centre and the radius of its forces' circle: 90° either side where it is pressed every way, and 2.3° in a wall pulled at 100 N/mm and sheared at 4, which buckles all the same if it is thin. With $`h`$ two of the element's lengths along $`n`$, this gives each element a factor, and the lowest of them over the elements and the directions, $`\lambda_r`$, 35 directions spread over those the element is pressed along, is the factor up to which the mesh holds every wave the part can buckle in. The element takes a wave of $`m`$ elements to its half length $`(\tan x / x)^2`$ times too stiff, $`x = \pi / 2m`$ (its rotation is tied to the slope between its nodes): 11 % on four of them, 1.62 times on two, and without limit on one, where the mesh cannot show the wave at all. So where no factor is found the part is cleared only where $`\lambda_r \ge \max(1, L)`$, and a factor found is taken as the lowest only where $`\lambda_r \ge \lambda_1`$.

The same loads on two coarser meshes, those of Section 20.11's study where it solved them, give the share $`e`$ of $`\lambda_1`$ left in it by the rule that settles a part's own buckling (order 2), and the part's plies are said to fail first where

```math
\lambda_1\,(1 - e) > \max(1, L) ,
```

or where $`\lambda_1`$ is more than twice that with $`\lambda_r`$ above it. Where $`\lambda_r`$ or $`e`$ does not decide, or $`e`$ is over 0.05 in a factor that comes first, the loads are solved again with smaller elements, for this question alone, up to 12,000 of them and until four minutes have gone by; a load case not reached by then is said not to be known. What is then still not shown is said: the factor is no more than $`\lambda_1`$, or which comes first is not known.

With load cases $`L`$ is the lowest of the cases', since the part has failed at the first of them, and each case's $`\lambda_1`$ is set against it; the one that buckles lowest is named. No stress, displacement, ratio or load of the answer changes. $`\lambda_1`$ is linear buckling's: a real part, not perfectly straight, can buckle lower. Walls solved in CalculiX or as solid layers keep Section 20.23's words. The factor the plies carry is computed by `carries`, the lowest buckling factor is computed by `lowest_factor`, the factor a mesh holds every wave to is computed by `reach`, and which of the two comes first is computed by `judge`.

<!-- code: carries, lowest_factor, reach, judge -->

A cross-ply panel of 500 by 100 mm and 0.5 mm, pulled along and pressed a tenth as much across, buckles where laminated plate theory puts it within 3 %, and a panel of 20 by 10 mm and 1 mm buckles a third above its first ply failure and is cleared on three meshes and not on one. A panel of 300 by 300 mm pulled and sheared, solved with elements longer than half its wave, gives the fine mesh's factor within 5 % (`fea/tests/test_part_beside.py`).

## 21. A part's mesh study (`part_mesh_study.py`)

An analyst asked whether a result can be trusted solves the model again on finer meshes and looks at whether its numbers stop moving (ADR-0189, slice F2b of the FEA agent). The part is solved on its own mesh, at element size $`h_1`$ with $`n_1`$ elements round each hole, then at $`h_1/r`$ with $`r\,n_1`$ round, then at $`h_1/r^2`$ with $`r^2 n_1`$, $`r = 1.5`$ as the coupon's rows step (Section 6.4), so the whole mesh shrinks by one factor; a refinement the setup states is kept. Two numbers are followed: the lowest strength ratio of the part and the largest displacement. Each series of three is judged by the coupon's rule (`estimate` and `order_and_safety`, Section 6.4), with $`h`$ the element size: settled when the three move one way and the error estimated left in the last is under 0.5 %. A series whose steps grow as the mesh shrinks, or shrink at an order $`p < 1`$, half the elements' own, is not settling: a stress at a singular point grows as $`h^{-\lambda}`$ with $`0 < \lambda < 1`$ (a point force's, a held edge's end), so its ratio's steps shrink at the order $`\lambda`$ or grow, and it is said so in place of an estimate. This is computed by `followed`. The study stops where the next mesh would pass the solve's ceiling (Section 15.1) or cannot be made, and with fewer than three meshes estimates nothing. Where the part is answered on CalculiX's expanded shells (not a flat sheet solved as one layer in its plane) and the finest element is smaller than the thickest laminate, the study says part of the change may be the shells' (Section 15.7). The study is computed by `study`.

<!-- code: study, followed -->

Every value a solve reads at a point is followed the same way (ADR-0189 amendment 2): how far each point moves, and at each height asked through it (Section 15.5) each ply's $`\sigma_x, \sigma_y, \tau_{xy}`$ in the wall's 0 and 90 degree directions and $`\tau_{xz}, \tau_{yz}`$, each judged by the same rule, in the shape the plate page's study shares (its name, where it is, its unit, its values, the estimate, settled, singular, the error left, and a sentence). A stress under 1 % of the largest read at its height on the finest mesh is small: its relative change says nothing of the values that matter there, so it is given and not judged. Beside the mesh the study lists what the model itself leaves out: the transverse shear is an estimate in cylindrical bending, and the second solver's check where it ran. This is computed by `point_numbers` and `model_limits`.

<!-- code: point_numbers, model_limits -->

The skin panel of [0/90]2s, clamped at one end and pulled 2000 N at the other, on 2.8, 1.867 and 1.244 mm (4,360, 8,114 and 15,366 elements, 17.5 s in all): the largest displacement reads 0.04847, 0.04848 and 0.04848 mm and settles at order 2.01, the error left estimated at 0.0064 %; the lowest strength ratio reads 6.232, 6.169 and 6.12 and closes at order 0.61, the clamped edge's ends, and is said not settling. Pushed down 200 N at one point instead, the displacement settles and the ratio turns back (0.7328, 0.7286, 0.7336).

## 22. The shape of a part's elements (`part_mesh_quality.py`)

An element far from a square reads its stresses less well, so an analyst looks at the elements' shapes before reading an answer (ADR-0190, slice F2c of the FEA agent). For each quadrilateral, with corners $`\mathbf{x}_1 \ldots \mathbf{x}_4`$ (its first four nodes) and sides $`\mathbf{s}_k = \mathbf{x}_{k+1} - \mathbf{x}_k`$, the corner angle at $`k`$ is $`\theta_k = \arccos\big(\mathbf{s}_k \cdot (-\mathbf{s}_{k-1}) / (|\mathbf{s}_k|\,|\mathbf{s}_{k-1}|)\big)`$, taken in three dimensions so that a shell's element on a curved wall is measured as it lies, and its aspect ratio is $`\max_k |\mathbf{s}_k| / \min_k |\mathbf{s}_k|`$. An element is flagged when a corner is under 10 or over 160 degrees or its aspect ratio passes 10, the common pre-processor limits for a quadrilateral. A wall's lowest strength ratio lies beside a flagged element when it is within 1.5 of that element's longest sides of its centre: in it, or in one touching it. The solve's mesher already refuses any corner nearly flat (Section 15), so a flagged element is rare; the measure is reported for every mesh. Computed by `measures` and `mesh_quality`.

<!-- code: measures, mesh_quality -->

The skin panel's mesh, at 2.8 mm with 64 elements round each hole (4,360 elements), has corners between 48.6 and 135 degrees and sides at most 2.58 to 1: every element within the limits.

## 23. A bonded single-lap joint solved in CalculiX (`lap_joint.py`)

The hand-worked joint (ADR-0184, the engine's theory Section 16) shears the adhesive alone. In a single lap the load path is offset by an adherend's thickness plus the bondline's, so the adherends bend, the overlap turns under load and the adhesive is pulled apart (peel) at the overlap's ends (Goland and Reissner, J. Appl. Mech. 11, 1944, A17-A27). This model keeps the three (ADR-0194).

### 23.1 The model

The lower adherend runs from $`c - L_l`$ to $`c`$ along $`x`$, the upper from $`0`$ to $`L_u`$, both across the width $`b`$; the overlap is $`0 \le x \le c`$. Each adherend is an eight-node shell (S8R) on its mid-surface: $`z = t_l/2`$ and $`z = t_l + t_a + t_u/2`$. A laminate is listed bottom first with each ply's angle from $`x`$ (ADR-0004); an isotropic adherend is one material and a thickness. The adhesive is twenty-node bricks (C3D20, full integration), `layers` of them through $`t_a`$, on the overlap's plan mesh, which is the shells' own.

CalculiX solves a shell as a brick through its thickness, so a shell's bottom face (S1) and top face (S2) lie at the adherend's surfaces. The adhesive's bottom nodes are tied to the lower adherend's top face and its top nodes to the upper adherend's bottom face (`*TIE`). Every tied node sits on a node of the face it is tied to, so the tie makes the two move as one there; the lever from a shell's mid-surface to its face is the brick's, which is what bonded contact with the shell's thickness effect does in other programs.

### 23.2 Supports, load and the step

The lower adherend's far end is clamped (all six freedoms) or pinned (its line held in $`x, y, z`$). The upper adherend's far end carries a force per unit width $`q`$ along $`+x`$ that keeps its direction, put on the edge's nodes as a quadratic edge does: $`1/6, 2/3, 1/6`$ of each element's $`q\,\Delta y`$. That end is free or guided (held in $`z`$). Pinned with free is a mechanism and is refused.

A linear solve answers only at small loads: the joint's bending length $`\sqrt{D/q}`$ is often shorter than the adherends, so the offset's moment is relieved as the joint turns toward the load's line. With `large` the step is `*STEP, NLGEOM` (Section 14), the load raised in increments CalculiX sizes.

### 23.3 What is read

The loaded edge's middle node at every increment, the held end's total force, and the adhesive's nodal stresses at the last increment along the width's centre line (the node row nearest $`y = b/2`$ with the midside nodes along $`x`$) at its bottom face, mid-thickness and top face. CalculiX extrapolates a brick's integration-point stresses to its nodes and averages between the bricks that share a node; the values are Cauchy stresses in global axes. Peel is $`\sigma_{zz}`$ and shear $`\sigma_{xz}`$ in global axes. In the bondline's own axes, turned by the angle $`\theta`$ of the deformed mid-surface at that station (the slope of its nodes' deformed positions),

$$\sigma_{nn} = \sigma_{xx}\sin^2\theta + \sigma_{zz}\cos^2\theta - 2\sigma_{xz}\sin\theta\cos\theta, \qquad \tau_{tn} = (\sigma_{xx} - \sigma_{zz})\sin\theta\cos\theta + \sigma_{xz}(\cos^2\theta - \sin^2\theta).$$

At the overlap's square ends the elastic stresses are singular, so a peak at an end node grows as the mesh is refined; a value away from the ends, and the shape along the overlap, settle.

### 23.4 Checked

The tied shells against the same joint with every body meshed as bricks (four through each adherend, their faces sharing the adhesive's nodes): the loaded end's displacement and the adhesive's peel and shear along the centre line at mid-thickness (at the faces the brick model's nodal values mix the adhesive's and the adherend's stresses, so they are not compared). Equilibrium: the held end's force is the load, and the shear stress added up over each face of the adhesive (`bond_force`, its eight nodes interpolated as the brick does, 3 by 3 Gauss points) is the load less what the adhesive's ends carry. Under a ten-thousandth of its load a followed solve is the linear one. See Checks.


## 24. A stepped-lap bonded joint solved in CalculiX as solid bricks (`joint_solid.py`)

The hand-worked joint (ADR-0184, the engine's theory Section 16) shears the adhesive alone, evenly through its thickness, and stretches the adherends. It gives no peel, nothing through the bondline's thickness and nothing across the width. This model builds the same stated joint in three dimensions so that those can be seen and the hand answer checked (ADR-0231).

**The model.** $`x`$ runs along the joint from its start, as the table's; $`y`$ across the width $`b`$; $`z`$ through the thickness from the load-out adherend's lower face. In step $`k`$ the load-out adherend fills $`0 \le z \le t_{o,k}`$, the adhesive $`t_{o,k} \le z \le t_{o,k} + t_a`$ and the load-in adherend $`t_{o,k} + t_a \le z \le t_{o,k} + t_a + t_{i,k}`$. Each adherend runs on alone beyond the joint. The three regions are twenty-node bricks with reduced integration (C3D20R), each isotropic, sharing their nodes where they meet: a perfect bond. The adhesive's Young's modulus is $`E_a = 2 G_a (1 + \nu_a)`$ from the table's shear modulus and a stated Poisson's ratio.

Where a step ends, the load-in adherend's ply end stops $`t_a`$ short of the riser, so the step faces carry nothing and the load crosses the treads, as the hand model takes it. Along $`x`$ a brick is `end_size` long at each end of every step and each next one `growth` times longer up to `largest`; the adhesive has `layers` bricks through $`t_a`$.

**Supports and load.** $`u_z = 0`$ on $`z = 0`$: half of a joint that is the same on both sides of that face, or a joint backed against bending. $`u_x = 0`$ on the load-out adherend's far end face and $`u_y = 0`$ on its mid-width line. The load-in adherend's end face carries the uniform traction $`N / t_{i,1}`$, which adds up to the load per unit width $`N`$.

A double lap stated whole is solved as its half: $`z = 0`$ is the plane through the middle of the adherend between the other two, that adherend's half thickness fills the lattice up to the bond, and $`N`$ is half the joint's load. Where it is the load-in adherend that lies in the middle, the joint is built turned end for end, $`x \to L - x`$ with the two adherends' parts exchanged, solved as above, and its answer turned back (`SolidJoint.turned`, `turned_back`); the shear is positive read from either end.

**What is read.** At every column of adhesive bricks along $`x`$: the shear $`-\tau_{xz}`$ and the peel $`\sigma_z`$ averaged over the column's integration points through the bondline and across the width, each brick weighed by its width times its thickness, with the extremes at any one point. The mean shear added up along the bond, $`b \sum \bar\tau \, \Delta x`$, is the load less what crosses the adhesive's ends pressed on the risers, a few parts in a hundred; the report states the difference.

At a square corner where a tread meets a riser or the bond ends, the elastic stress has no finite value: the largest value at a point rises with every refinement. It is reported apart from the column means, which do settle.

**The hand model's assumptions on the same bricks.** The hand model (ADR-0130) is $`\tau = G_a (u_i - u_o)/t_a`$ with each adherend a bar, $`N_o' = \tau`$. The solid becomes that model when every node has $`u_y = u_z = 0`$, each adherend has $`\nu = 0`$ and $`G_{xz} = 1000\,E`$, so that $`u_x`$ is the same at every height of it, and the adhesive has $`G_{xz} = G_a`$ with $`E_x = 10^{-6} G_a`$, so that it carries shear alone. With each tread bonded to within $`t_a/20`$ of its riser, the solid's shear at a station is held to the hand model's within 1 % of the largest hand shear, and the load passed to the load-out adherend up to each step boundary, $`b \sum \bar\tau\,\Delta x`$, within 1 % of the load. A place is read as Section 24.5 reads it.

**When the values have settled.** The joint is solved with bricks of sizes $`h_1 > h_2 > h_3`$, each time with the bricks' length at a step's ends, the longest brick, the bricks through the adhesive and the bricks across the width refined together by 1.5, the first two steps coarser than the size asked for (`joint_settle.py`). Each value read is estimated on the last three by the rule that settles a part's displacement (Section 20.11), its error left a share of the bond's largest mean shear, and has settled under 0.5 %. None of the joint's quantities has a formal order shown, so each takes the rule's cautious branch.

Judged: the mean shear at each step's quarter points and middle; the largest mean shear in each half of each step, which peaks just inside the bond's end and falls to nothing at it; and the adhesive's largest shear and peel at one integration point. The last two sit at a square corner, where the elastic stress grows without limit as the bricks shrink, so they are expected not to settle and are then said to be not known from this model.

**Set beside the hand answer.** The whole check is three things kept apart (`joint_check.py`): the bricks under the hand answer's assumptions agree with it, or nothing after is read; the joint as stated is solved and each value judged as above; and at both ends and the quarter points of every step the hand shear $`\tau_h`$ stands beside the bricks' mean shear $`\bar\tau`$, with $`(\bar\tau - \tau_h)/\max|\tau_h|`$. Inside a step this is small. At the bond's free ends it is not, and it is not an error of either: the hand answer puts its peak at the end, where a free face carries no shear.

A place $`x`$ is read on the parabola $`a + b t + c t^2`$, $`t = x - x_0`$, whose mean over each of the three nearest columns of the place's step is that column's mean shear: over a column from $`l`$ to $`r`$ the parabola's mean is $`a + b (l + r)/2 + c (l^2 + l r + r^2)/3`$, three equations for $`a, b, c`$.

## Checks

Each check below is a test in `fea/tests/`, in the file named after it; the tests run on every change to our code, and their output is not printed here.

- Shape functions sum to one and take the value one at their own node; their derivatives sum to zero; $`\mathbf{B}`$ on the unit square matches hand values (`test_membrane_element.py`).
- A uniform strain field is recovered exactly from nodal displacements at every Gauss point of a skewed element (`test_membrane_element.py`).
- $`\mathbf{k}`$ is symmetric with three zero eigenvalues; rigid translations and rotation give zero force; clockwise and bow-tie elements are refused (`test_membrane_element.py`).
- Engine equality (validation cases `patch-1x1-im7-engine-equality`, `patch-2x2-im7-engine-equality`, `patch-1x1-cload-im7-engine-equality`): one element of a 25 by 100 mm IM7/8552 [0/30/-30/30/0]s coupon under prescribed edge displacement reproduces the engine's midplane strain, section force and reaction to a relative 1e-12, and generated 2 by 2, 4 by 8 and 3 by 5 meshes carry the same uniform state to a relative 1e-11; under edge load the coupon reproduces the engine's forward solve (`test_membrane_solve.py`).
- Isotropic closed forms (`isotropic-uniaxial-plane-stress`, `isotropic-simple-shear`): $`\varepsilon_x = -\nu\varepsilon_y`$, $`N_y = E h \varepsilon_y`$; $`N_{xy} = G h \gamma_{xy}`$ (`test_membrane_solve.py`).
- A coupled edge driven by a reference node gives the same displacements as the same edge prescribed node by node, and the reference node's reaction equals the summed edge reactions (`test_membrane_solve.py`).
- The gripped test coupon of 2 by 8 elements: reactions in equilibrium, top and bottom reference reactions equal and opposite; refined to 4 by 16 and 8 by 32 elements, its reaction does not grow and converges (`test_membrane_solve.py`).
- Ply stresses in material axes equal the engine's `ply_surfaces` on the uniform cases for all ten plies; the first-ply-failure factor, governing ply and mode equal the engine's `first_ply_failure` for maximum stress, Tsai-Hill and Tsai-Wu; the factor halves when the imposed displacement doubles; in the gripped 2 by 8 test coupon the first ply to fail sits within two element rows of a grip, a property of that test deck and not of every coupon; missing strengths, strain limits or $`f_{12}^*`$ are refused by name (`test_recovery.py`).
- The shell element: its strain rows match hand values on the unit square; $`\mathbf{k}_e`$ is symmetric with exactly six zero eigenvalues on a rectangle and on a skewed quadrilateral; the three rigid translations and three rigid rotations give no strain and no force; a pure bending field is carried with constant curvature and zero transverse shear at every point, and its nodal forces are the edge moments; pressure loads are consistent and sum to the load; a clockwise element is refused (`test_shell_element.py`).
- Engine equality under bending (validation case `bend-1x1-im7-engine-equality`): one unsymmetric IM7/8552 [0/30/-30/90] element under a prescribed uniform curvature reproduces the engine's $`\mathbf{N} = \mathbf{B}\boldsymbol{\kappa}`$, $`\mathbf{M} = \mathbf{D}\boldsymbol{\kappa}`$, both faces of every ply and the first-ply-failure factor, ply, face and mode to a relative 1e-12 (`test_shell_solve.py`).
- The shell reproduces the membrane on a symmetric in-plane deck, and through a kinematic coupling on the gripped coupon, to 1e-12 and 1e-10; the dispatch sends the in-plane decks to the membrane and a bending, pressure or unsymmetric deck to the shell; a plate free to move out of its plane and a load on the drilling rotation are refused by name; an unsymmetric layup under tension is refused by the membrane and solved, bending, by the shell (`test_shell_solve.py`).
- Closed forms (cases `plate-ss-isotropic-uniform-pressure-navier`, `plate-ss-isotropic-thin-no-locking`, `plate-ss-cross-ply-sinusoidal-navier`, `strip-cantilever-tip-load-timoshenko`): the simply supported isotropic square plate under uniform pressure reproduces Whitney's Navier series with transverse shear deformation within 0.5 % on 16 by 16 elements, and does so unchanged when the plate is a thousand times thinner than wide, where a displacement-based bilinear element would lock; the simply supported IM7/8552 [0/90]s plate under a sinusoidal pressure reproduces the one-term solution, both faces of every ply included, within 1 % on 32 by 32 elements; the cantilever strip with $`\nu = 0`$ reproduces the Timoshenko beam's tip deflection, shear part included, within 0.02 % and its tip rotation, root moment and shear force to 1e-9 (`test_fe_validation_cases.py`; the closed forms themselves are checked in `test_plate_closed_forms.py` against the tabulated 0.00406 coefficient, the Kirchhoff limit and the plate equation).

- The quantities of a test standard: the formulas reproduce hand values; on the public IM7/8552 coupon under ASTM D3039 the extensometer's chord modulus and Poisson's ratio meet the laminate's $`E_y`$ and $`\nu_{yx}`$ from the engine within a relative 1e-4, the open hole's net area and ratios follow its geometry, and the stated units convert the area and the modulus (`test_test_quantities.py`).
- The repair's slice in CalculiX (Section 11): the graded mesh has a line of nodes on every edge of every rectangle, fine elements beside it, no element much longer than its neighbour and the description's areas; the deck has one material for each ply angle and the adhesive, the far-field width strain as its temperature and the far-field stresses on its end, summing to the load; on a strip patch, the flush example and the example with bonded cut faces the forces add up at every station and, well outside the repair, every ply's stress is the laminate theory's with nothing through the thickness and nothing across the width in sum; held to the lap's assumptions the model returns the lap's closed form (case `constructed-external-strip-held-to-the-stepped-laps-assumptions`, Section 11.4); a patch bonded on top carries the whole load at the hole's edge, what its bondline's shear passes to it is the load within 1 %, it is pressed on at the hole's edge and pulled off at its tip; twice the load doubles every stress and compression changes every sign; the largest mean over a length of bond is found exactly on a bond worked by hand; elements half as long beside the edges change the largest shear stress by less than 0.5 %, the largest peel stress by less than 1 % and the patch's forces by less than 0.2 % on the strip patch and on the flush example, where the value at a bond's last station beside an open cut face grows by more than a fifth; on the flush example the adhesive's elastic limit comes before the first ply, which reaches its transverse tensile strength inside the repair at a lower load than a 90° ply does far from it; bonded cut faces take load off the ledges, so leaving them open is the lower reading; what a solve lacks is refused in words (`test_repair_model.py`).
- A repair's bond followed to failure (Section 12). The law alone: along any direction it peaks on the onset line and spends the failure line's energy; damage only grows; a pressed bond carries the pressure whole. The plane elements return an even stress and balance a stress inside them. Cases with exact answers: a block pulled off its bond reaches the strength times the length and spends the energy times the length, through a snap-back; the peel test's load is beam theory's within 2 % while the crack grows; the shear test's largest load is 7.8 % under beam theory's at 60 MPa, as the softening zone ahead of a crack of finite strength makes it, and is the one MOOSE gives for the same model within 0.3 % (729.5 N; the input file and the curve are in `fea/checks/bond_cases/`); a patch pulled off a strip held flat runs at the load its energy gives, $`\sqrt{2 G_c S_a (S_a + S_b)/S_b}`$, within 0.5 %, and between the two pure answers with unequal numbers (`test_bond_solver.py`). On the repair: on CalculiX's own nodes and elements the plane elements return CalculiX's strains; held to the stepped lap's assumptions the bond first softens at the lap's elastic limit load, and so does one with a bondline two and a half and four and a half plies thick; a refusal states its numbers in the repair file's units; a panel too short is refused before the path is followed; with the bond whole the patch carries midway along every step what it carries in CalculiX's slice within a third of a percent of the load; the example softens over a third of its bond and then lets go, and a mesh four times coarser beside each edge gives the same two loads; a path that ends before the load falls says so; a repair without the six numbers is refused in words (`test_repair_bond.py`).
- A repair's plies damaged beside its bond (Section 13). The law alone: it peaks at the strength, the stress integrated over the strain times the band's width is the fracture energy within a thousandth, damage only grows, and a crack pressed shut carries the pressure whole. A bar of one ply with a weak element breaks at that element's strength with 10, 20, 40 and 80 elements along it, for a 0° ply and a 90° ply, which is what the crack band is for. A cross-ply strip's first ply failure is laminate theory's, written out in the check, and the load it carries lies between the whole laminate's at the fibre's onset strain and its 0° plies' alone. A crack whose plane holds the load is not followed; an element too long to soften in is refused in words (`test_ply_damage.py`). On a repair: the element is cut to what a crack can soften in; a repair without the plies' strengths or fracture energies is refused with the list; the plies' forces add up to the load at every station; and on the example of a patch bonded over a hole, where the bond is the only way across, the load at which Section 12's own path method has the bond let go lies between the load this method holds and the load it does not, although the two share nothing past onset (`test_repair_plies.py`).
- A plate followed as its shape changes (Section 14). The writer adds the step only when asked, prints at the fractions named and changes nothing else of the deck; a step that cannot be followed is refused. The exact answers are checked on their own: the elastica gives the printed tables' tips at $`PL^2/EI`$ = 1, 2, 5 and 10 and the small-deflection beam at a thousandth; the laminate strip's stiffnesses by hand are the engine's; the cases in the repository are what the tool writes and hold the report's table. CalculiX is held to every case of Section 14.5 at every fraction of the load, and under a thousandth of the load to its own linear solve and to our kernel's; the stretched strip's force over the linear one is the rule's factor; a pressure stays square to a strip bent far and a force keeps its direction; a history is read by the fraction of the load and keeps the levels a stopped run reached (`test_large_displacement.py`). The CalculiX runs are skipped where CalculiX is not installed.
- The repair's slice for Abaqus and Ansys (Section 11.6): the Abaqus file holds the deck's nodes, elements, stiffness terms, supports, temperature and load, and solved by CalculiX, which reads the same keywords, it gives the deck's answer; the Ansys file's engineering constants give back the stiffness terms by an inverse written in the test, and its blocks hold the model's nodes, elements, materials, supports and load; stand-in output in each program's wording and figures is read back as the same answer, and a table with a row missing, of another model, with stresses that are not the stiffness times the strains, or with another width strain is refused (`test_repair_files.py`). Neither program runs in the tests.
- A part's surfaces solved in CalculiX (Section 15), each against a closed form the engine computes: a [0/90/0/90]s strip clamped at one end and bent by a force at the other deflects as $`F L^3 d_{11} / (3b)`$ within 0.5 % (0.03 % on 5 mm elements), and at mid-span every ply face's strength ratio is the engine's first-ply failure of the moment there to 0.5 % (3e-7), the lowest, at the clamp, just below the free strip's; an unsymmetric, unbalanced [45/0/-30/90] strip pulled has every ply face's stress in its fibre axes within 1 % of laminate theory (0.53 %) away from the clamp and the free edges, and twists at the engine's $`\kappa_{xy}`$ within 1 % (0.05 %), with side A up and turned over; a [0/90] strip pulled bends toward its 0 degree ply's side by the engine's coupling, $`w = -b_{11} N_x L^2 / 2`$, within 1 % (0.004 %), and the other way when side A is turned over in the map; a [0/90/0/90]s plate pinned on its four edges deflects under a pressure on either side as Navier's series within 1 % (0.29 % on 10 mm elements), away from the side pushed; an unsymmetric [0/90] plate simply supported on its four edges deflects as Navier's series of laminate theory with its A, B and D within 1 % (0.003 %), sliding across its edges, and a [0/90/0/90]s plate drawn turned in space, held in each edge's own axes, as drawn flat to 1e-6 (`test_part_simple_support.py`); the [0/90/0/90]s plate simply supported under a sine pressure deflects as Navier's one term within 1 % (0.12 %, the plate's transverse shear), its pressure adding up to $`4 p_0 a^2 / \pi^2`$ to 1e-6, and drawn as two surfaces side by side it takes one sine over both (`test_part_sine_pressure.py`); a stiffener's web standing on a skin shares every node of the seam with it and carries a load into the skin's clamp. Every answer balances its supports' forces and moments against its loads' to 1e-6 of the forces and moments added up. A part drawn as solids, a 0 degree direction within 10 degrees of a wall's normal, an edge the map does not have, a map of another file, a part its supports leave free and a criterion the setup cannot feed are refused in plain words (`test_part_solve.py`). The CalculiX runs are skipped where CalculiX is not installed.

- A part's layup designed for its loads (Section 16): a strip clamped at one end and bent by a force at its tip has resultants $`M_x = -F(L - x)/b`$, and pulled $`N_x = F/b`$, within 0.5 % at every point between a tenth and nine tenths of its length; laminate theory on a point's resultants gives the solved layup the solve's own ratio there to 1e-5; a stack's vectorised ratio is the engine's `first_ply_failure` of each row's loads to 1e-9, with its ply and face, for maximum stress and Tsai-Hill, symmetric, unsymmetric and two-material stacks; a region's choice, most stacks tried at a few points only, is the one found by giving every stack of the family every point, for targets met and not; every stack of the family is symmetric, balanced and within the engine's design rules; the bent strip is designed to the count of plies a hand sizing with the engine gives at its root moment, the lightest that reaches the target while none of two fewer does, and settles on its second solve; held to too few plies it falls short and says why; the loop stops after its last sizing and at its time, and the last solve verifies what it solved; the designed setup is ready by the setup's check and solves to the answer's own part-result; the element size suits the thickest stack allowed; the job's command writes its stages, and its refusals are plain sentences (`test_part_design.py`). The CalculiX runs are skipped where CalculiX is not installed.

- A repair on any wall of a part (Section 17): an unsymmetric, unbalanced [0/30/-60/90/45] wall stretched and bent in its own axes, its stack turned into its principal load's axes (20.6 degrees off its 0 degree direction) and cut from side A or side B, gives every ply face the engine's laminate theory's stress in its fibre axes and the engine's first-ply failure to 1e-9, while the other side's turn or the other order misses by 15 % or more; a turned ply lies along the same fibre in space; the engine's flush repair cuts the plies of the side cut from and an external patch comes back turned as the wall; the principal loads are the eigenvalues of the running load and the engine's transformation turns the load onto them; the engine's lap gives the same elastic limit load for a load of either sign; the site is the nearest point of the wall's mesh, and a joint is found where another wall shares the wall's nodes; a strip 300 by 60 mm clamped at one end and pulled at the other, its fibres 30 degrees off its length, gives the repair at its middle the bar's running load $`F/b`$ within 1 % (0.13 % on 5 mm elements) at -30 degrees from its 0 degree direction within half a degree, and the engine's elastic limit load of the repair a hand cuts within 0.5 %; pushed, the load is compressive and said so, and the file states its size; a repair across the web of the library's stiffened skin, past a hole's edge or a free edge of its skin panel, or at the clamp of the strip, where the strip is weakest, is refused naming the line, and a point 9 mm off the panel with its distance; a cross-ply plate pinned on its four edges under a pressure is repaired where the solve's ratio is lowest; the job's command writes its stages; a request that is not a repair, or a wall of two materials or thicknesses, is refused in plain words; and on the product's example wing at 30 mm elements the example repair on the lower skin fits, in tension along its span, and beside the front spar is refused naming it (`test_part_repair.py`). The CalculiX runs are skipped where CalculiX is not installed.

- Our shell on walls in space (Section 19): a warped element turned anywhere in space is symmetric with exactly six zero eigenvalues, and the three translations and three rigid rotations give no force; a pressure and a traction add up to their force; a too warped element and a reference direction along the normal are refused; every committed flat shell case solved in the plane gives the flat kernel's displacements, rotations and moments to 1e-9; the Kirsch case's sheet, its bending held, reads the membrane kernel's section forces within 1e-4 (2.3e-5) with the incompatible modes off and within 0.7 % with them on; a linear field on a sheet of five distorted elements is carried exactly by the membrane with its modes, which the modes without Taylor's correction miss; a web bent in its own plane by a couple reads elasticity's movement within 0.6 % at one element across and 0.2 % at two, quasi-isotropic, cross-ply and [±45], where the bilinear membrane is stiffer; MacNeal and Harder's Scordelis-Lo roof reads 0.3024 within 1 % at 32 by 32 elements on the quarter (0.997) and their pinched hemisphere 0.094 within 1 % (0.994); a [55/-55]s tube under an inside pressure and its end load carries the polygon's hoop force and the end load over its perimeter to 1e-9, with no shear or moment; a tube clamped at one end bends there as the shear-deformable closed form within 0.5 % of the end moment, isotropic and cross-ply; a box beam reads thin-walled beam theory's deflection and top-wall force within 0.2 % at 160 by 16 and within 0.5 % at 20 by 2, and the same to 1e-9 turned in space; a tenth or ten times the drilling penalty moves the roof, the hemisphere and the beam by 0.3 % or less; the elements beside the box beam's four corners, and no others, are found beside a fold, and none of the hemisphere's at 8 by 8; a tenth or ten times the folds' grip leaves the roof and the hemisphere as they were, to the last digit; the box beam's [0/90/90/0] walls and the same plies stated as [-45/45/45/-45], their shear through the thickness turned as a tensor, sag alike to $`10^{-9}`$ (the plies' rule for that shear, Section 8.1, is not a tensor: the two statements' $`\mathbf{H}`$ differ by 9.7 % in their trace, an open item); a strip bent across its width, one edge moved and both rotations held, is stiff by 80 to 100 % of $`1/(n^2 - 1)`$ at 4 and 21 elements across, never more, four laminates (Section 20.10); the thick twisted beam reads 3.3 % larger with the shipped tie than with a firm one and the estimate of what the tie lets go is within 5 % of that; it reads 0.95 % on the quarter circle pushed along its axis, and nothing on the quarter circle pushed along its radius or on the thin beam (Section 20.12); a curved panel of [0/90/0/90]s plies and the same plies stated as [-45/45/-45/45]s from a zero turned 45 degrees, their shear through the thickness turned as a tensor, move alike to $`10^{-9}`$ and let go alike, where $`A_{66}`$ in the stated axes read them 0.63 % apart (Section 19.3); a shell held nowhere is refused (`test_facet_shell.py`).
- Every ply's faces from our shell (Section 19.5): a uniform mid-surface strain and curvature on an unsymmetric, unbalanced stack in a skewed patch turned anywhere in space gives every face of every ply at every point the engine's `ply_surfaces` to 1e-10, the faces at their heights off the plane, and the lowest strength ratio, its ply and its face the engine's `first_ply_failure`; the [55/-55]s tube under pressure gives every face laminate theory of the polygon's forces to 1e-9 and its first-ply failure to 1e-9; every point of an unsymmetric tube bent at its clamp is laminate theory of its own resultants to 1e-8; another laminate than the one solved is refused, and a ply with no strengths has no ratio (`test_facet_plies.py`).
- A part's walls solved on our own shell (Section 20), held to the same closed forms as Section 15's checks: the [0/90/0/90]s strip clamped and bent deflects as $`F L^3 d_{11} / (3b)`$ within 0.2 % (0.02 % on 5 mm elements) and its clamp holds the force and its moment to roundoff; a point force between nodes goes on its element's four corners with the force's sum and moment, and the tip and a probe inside an element read the cantilever within 0.3 %; the unsymmetric, unbalanced [45/0/-30/90] strip pulled has every ply face within 0.2 % of laminate theory, free edges included, and twists at the engine's rate within 1 %, side A up and turned over; the [0/90] strip bends toward side A by the engine's coupling within 1 %; the plate pinned under a pressure deflects as Navier's series within 0.3 % (0.04 %), away from the side pushed; the stiffener's web carries its load and moment into the skin's clamp to roundoff; a tube clamped at one end under 1 MPa inside carries $`pR`$ within 0.5 % on average and 2 % at every point of its free mesh, read back from the ply faces by Section 16's rule; a material with no strengths is solved and has no ratio; a part free to turn is refused in Section 15's words; the studio tool's switch solves a part where no CalculiX is installed; a hole in a wide sheet is read at its edge within 1.5 % of Lekhnitskii's closed form at 64 elements round (quasi-isotropic) and 2.5 % at 128 (cross-ply), where its Gauss points read 3 % and 10 % high; a [±45] web one element deep bent in its plane is read at its free edge within 0.8 % of elasticity, where its Gauss points read 70 % high; a shell's free edges are the sides no other element shares; the skin panel's lowest ratio lies at its 16 mm hole's edge and the answer names the hole; the product's example wing passes the twin check against CalculiX on one mesh, as Section 20.4 says; the studio tool's `--shell twin` writes CalculiX's answer and the twin check; and a rib-less box with unbalanced covers, twisted, lays its four narrow walls in 22 rows and reads the twist within 2 % below CalculiX's (1.76 %), where at the size alone it reads 5 % to 7 % below (6.19 %), CalculiX's own mesh not laid (Section 20.10); refined whole, the same box's largest displacement moves 0.33 % and 0.27 % a step at order 0.45 and is said not settled with about 3.6 % left, rough, where a plate pinned under a pressure settles (Section 20.11); the curved walls' check fails on the thick twisted beam, naming it, at about 3.2 %, and passes on the thin one and on a flat strip, which lets go nothing (Section 20.12). Every answer balances its loads to $`10^{-7}`$, round-off on the finest meshes (`test_part_shell.py`). The study of the displacement stops, says and carries a part's holes as Section 20.11 says on stand-ins for the solve (`test_part_settle.py`). The comparison with CalculiX is skipped where CalculiX is not installed.

- A bonded single-lap joint solved in CalculiX (Section 23): every adhesive face node sits on a node of the shell face it is tied to, the shells on their mid-surfaces; the edge load is spread 1/6, 2/3, 1/6 element by element and adds up to the force; the deck lists each laminate bottom first with an orientation per angle, the two ties, the held and loaded ends and, followed, a second one-increment step that writes the result file; a mechanism, an unknown end, an overlap longer than an adherend, plies with a modulus, a ply material not stated, an unknown key or unit system and too many elements are refused in words. Solved, an aluminium joint's loaded end moves as the same joint meshed in bricks throughout within 1 %, and its adhesive's peel and shear at mid-thickness are the brick model's within 3 % of the largest at every station, ends included (1 % in the mean square); the held end's force is the load to 1e-6 and the shear over each adhesive face is the load within 2 %; peel pulls the adhesive apart at both ends and is a fifth of that or less in the middle; under a ten-thousandth of its load a followed solve is the linear one within 0.2 %, and at its full load turning toward the load's line bends the joint less and peels it less than the linear solve says (`test_lap_joint.py`). The CalculiX runs are skipped where CalculiX is not installed.
- A stepped-lap bonded joint solved in CalculiX as solid bricks (Section 24): the bricks are the stated length at both ends of a step and grow between; the adhesive is a region of its own on every tread with the stated bricks through it; a ply end and its tread's adhesive stop one bondline short of the riser, or a stated gap; every node is used and the regions share their nodes; the deck holds three materials with the adhesive's modulus 2G(1 + nu), the three supports and the pull over the load-in adherend's first thickness; a Poisson's ratio of 0.5, no width, no load, too many bricks, a joint whose load-out adherend thins along it, a step with a modulus of its own and a step too short are refused in words. Solved, a made-up joint of three steps holds the load at its held end to 1e-6, its bond's mean shear adds up to the load within 0.1 %, the shear inside every step is the hand-worked answer's within 5 % of the largest hand shear, peel is largest at a step's end and a fifth of that or less mid-step, a mesh twice as fine leaves the shear inside the steps within 3 %, and under the hand model's assumptions the shear at every step's ends and quarter points is the hand model's within 0.5 % of its largest and the load passed at every step boundary within 0.2 % of the load, for three steps and for one (`test_joint_solid.py`). Refined (Section 24.5): a step coarser makes every size larger and every count smaller together; the series is three meshes ending at the one asked for; every value judged is listed with its place and its value on every mesh; inside the steps the shear moves under 2 % on a coarse series' last refinement; the peel at a single point rises with every refinement and is never said to have settled; a series the ceiling of bricks stops says so (`test_joint_settle.py`). The CalculiX runs are skipped where CalculiX is not installed.

- The shape of a part's elements (Section 22): a square's corners are 90 degrees and its sides 1 to 1, turned anywhere in space; a strip 20 to 1 and a rhombus with an 8 degree corner are flagged; a corner lifted out of the plane is measured along the sides as they lie; a wall's lowest strength ratio in or beside a flagged element is named and one further off is not; the skin panel's mesh with its rings has no flagged element (`test_part_mesh_quality.py`). The standing reads the measure as its `mesh quality` line (`test_part_standing.py`).
- A damaged part and its patch (`test_damaged_part.py`): open holes against a published rule's own formula and its tests; the round patch, kept flat, against the stepped lap by hand; a pushed plate against its own buckling solve; a place with no damage in it against the plain solve; a part against its mirror; and a published panel's failure between the two loads its answer gives.

## Not modeled yet

- An `*Orientation` out of the plate's plane, rotated about axis 1 or 2, or with `b` not the normal crossed with `a` (in-plane right-handed frames are read since ADR-0065)
- Triangles, higher-order shells, solids, membranes (M3D4)
- Distributed loads other than a uniform pressure per element (surface tractions, gravity, line loads by `*Dload`); thermal strain
- The interlaminar normal stress (peel, $`\sigma_z`$) and the stresses at a free edge; the shell's interlaminar shear stress through the thickness is read from the plies' equilibrium under cylindrical bending (Section 8.6), which leaves out the part the twisting moment's gradient carries
- Abaqus-style failure indices (MSTRS, TSAIH, TSAIW) as numbers to compare against
- For plies followed to failure (Sections 19.13, 19.14, 20.18 and 20.19): delamination, the failure past a buckling load, a mesh study of the ultimate load of a part under loads (a part pulled by a support that moves is solved on three meshes, Section 20.11), a ply that softens where the setup asks for the ply discount (the discount is at once; the crack band softens it over its fracture energy, Section 20.19), and CalculiX following the same path
- A followed solve of our own: a plate followed as its shape changes is CalculiX's answer alone (Section 14); a ply's stresses and first failure under it; the tension coupon with the shape followed (Section 14.2); a load past which a plate snaps
- Eigenvalue buckling of the wing model's joined shells (CalculiX's `*BUCKLE` misses a wing web's buckle; the wing's panels are flat Ritz plates on the model's mean loads, Section 10.4; a part's joined walls buckle on our shell, Section 20.15); a web panel's buckling under its own bending stress; buckling of a curved panel; the load after buckling and a flange's crippling (a followed solve with the plies or the metal yielding); a support that acts on the buckled shape alone, so that an edge is kept in its plane against the buckle without taking the prebuckling forces, as NASA TP-2215's programs treat a panel's ends
- For walls bonded through an adhesive in a part (Section 20.17): the adhesive yielding or softening past its strength (a cohesive law), its mass, a bond on curved walls, and the peaks refined for the user (the answer names the size)
- For a damaged part and its round patch (Section 20.22): damage at an edge, under a support or a load, on a curved wall or in two places; plies that part round the damage; the adhesive past its elastic limit and the load the bond lets go at; a wall that carries by stretching under a pressure; fatigue, moisture and temperature
- For a repair on a part's wall (Section 17): the part solved again with the repair in it (done for a damaged part, Section 20.22); the load across the principal direction, the wall's bending and its curvature in the repair's laminate; a repair across a joint; a patch of another material; the wall's buckling at a compressive repair
- For a repair's slice (Section 11): a panel free to bend under a one-sided patch (a large-deflection solution); a yielding adhesive (the followed bond of Section 12 softens in two straight lines, with no plateau); damage in the plies while the bond is followed, and a bond on the cut faces; the laminate beside a hole narrower than the panel and the load that flows around a round repair (the panel in three dimensions); a slice free to shear in the laminate's plane (generalized plane strain); thermal mismatch from the cure
