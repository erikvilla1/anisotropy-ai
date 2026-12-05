# Reading: the three-point bending IM7/8552 coupon, CalculiX 2.22 S8R against the kernel

The reading note of the record with the same name: the first comparison of the flat shell kernel (ADR-0053) with another solver on a coupon that bends. Numbers quoted here are the ones in the record and in our evaluation of plate bending (2026-10-28); the document's own tables are recomputed at every build.

## What the numbers show

- Every judged value agrees with the kernel within the record's 3 % tolerance (floor 2 %); six strain components of the quarter-span element are written nan and not judged (below). The nose that pushes the coupon down 1 mm carries 98.04 N in CalculiX against 97.96 N in the kernel (0.08 %), and each support 49.02 N against 48.98 N; the quarter-span deflection is 0.6781 mm against 0.6770 mm (0.17 %). With the angles counted from the coupon's length (ADR-0065, the deck regenerated on 2026-11-08) the 0-degree plies' fibres run along the span and the coupon is 2.3 times stiffer in bending than the record of 2026-10-28 read (42.58 N at the nose then, the same laminate turned by 90 degrees).
- At the quarter-span element the main stresses of both faces of all eight plies agree: the 0-degree plies' fibre stress (205.8 MPa against 206.4 MPa, 0.3 %), the 90-degree plies' fibre-direction compression (38.5 against 38.8 MPa, 0.8 %), the 45-degree plies' fibre stress within 2.1 %. The bottom face is in tension and the top face in compression, mirror images through the midplane, as a symmetric laminate under pure bending must give, and the two faces on the midplane carry nothing in both solvers.
- The sign conventions hold: the nose moved along -z pushes the coupon down, the supports react upward, and CalculiX's layer order and orientation handling are the ones the conventions file records.

## What explains the differences

- The two element formulations differ: the kernel's four-node MITC4 flat shell with the laminate law and a 5/6 shear correction (the plies' equilibrium since 2026-12-04, below) against CalculiX's eight-node shell expanded to a twenty-node brick with reduced integration and a three-dimensional material law (`plane_stress = true`, so the plies' thickness coupling is removed). Away from the nose they agree to a fraction of a percent on every quantity.
- The six strain components written nan are the face shear strain of the plies along and across the span (plies 2, 4, 5 and 7, both faces off the midplane): the face twist, 3 % of the largest strain, which the two formulations resolve 14 % apart (8.9e-5 in CalculiX against 7.8e-5 in the kernel at the bottom face of ply 2), just above the floor that admits the matching stress component (0.42 against 0.36 MPa under a 206 MPa group). The same component in the 45-degree plies, their largest (-0.0027), agrees within 0.5 %, and every stress agrees. The nan says the value is stated and not judged; what the two elements do with the twist is UNVERIFIED. Under the loading nose, where the line load concentrates and the across-width curvature changes sharply, the element right beside the nose line differs more still on its secondary components; the record holds the quarter-span element only, as the unnotched coupon's record left out its near-grip element (ADR-0049). The evaluation note of 2026-10-28 reports the nose element's numbers for the laminate as it was then counted.
- The printed support and nose totals balance each other to 1e-5 N in CalculiX and to 1e-11 N in the kernel. The under-reporting of shell set totals seen on the pressure detection plate (the conventions file) does not show here: with every node of a support row in the set, the totals are complete.

## Verified, and not

- Verified by this record: the reactions along z, the quarter-span deflection, both faces of all eight plies' stresses and strains in material axes at the quarter-span element, the layer order and orientation handling under bending.
- UNVERIFIED: agreement in the element under the loading nose beyond the main fibre stress; first-ply-failure factors against a solver's failure output (CalculiX prints none); any comparison with Abaqus on this generated coupon (the team has not run it); transverse shear stresses through the thickness, which the shell's law takes as uniform.

## What would settle the open items

Refine the mesh under the nose in both solvers and record the element one row further from the nose line; have the team run the generated Abaqus deck, `three-point-im7-8552-abaqus.inp`, with an S4R shell and export its field reports per our Abaqus export recipe.

## Since 2026-12-04: the shell's transverse shear stiffness from the plies (ADR-0053 amendment 3)

The kernel's transverse shear stiffness of this laminate is now its own, from the plies' equilibrium, in place of 5/6 of the plies' sum: 0.773 of the sum across the coupon and 0.643 along it. Against this S8R result, 28 of the 94 values moved beyond the record's allowance: the nose force went from -0.08 % to -1.24 %, the 45-degree plies' fibre stress at the quarter-span element from -2.1 % to -7.6 %.

To tell which shell is nearer the coupon, it was solved as a layered 3D solid (`fea/tools/three_point_layered_solid.py`, CalculiX 2.21, C3D20 with the plies modelled one by one; 24 by 120 bricks in the plane with one a ply, against 12 by 60 with four a ply, moved no value by more than 0.4 %). On the 94 values, the kernel with the plies' rule is the nearer of the two kernels to the solid on 76; it is more than the record's allowance from the solid on 12, the kernel with 5/6 on 34, and this S8R result on 38. S8R expands each shell into one twenty-node brick through the thickness, whose transverse shear is not the plies' equilibrium; like 5/6, it is stiffer in shear than the layered solid.

| Value | Layered solid | S8R (this record) | Kernel, 5/6 | Kernel, the plies' rule |
| --- | --- | --- | --- | --- |
| Nose force, N | -96.10 | -98.04 | -97.96 | -96.83 |
| Quarter-span deflection, mm | -0.67614 | -0.67815 | -0.67697 | -0.67572 |
| Ply 1 (45 degrees), bottom face, sigma_1, MPa | 65.19 | 69.64 | 68.21 | 64.32 |
| Ply 2 (0 degrees), bottom face, sigma_1, MPa | 204.47 | 205.82 | 206.38 | 206.23 |
| Ply 2 (0 degrees), bottom face, sigma_2, MPa | -3.261 | -2.958 | -3.000 | -3.154 |
| Ply 2 (0 degrees), bottom face, tau_12, MPa | 0.370 | 0.416 | 0.364 | 0.278 |
| Ply 4 (90 degrees), bottom face, sigma_1, MPa | -39.72 | -38.52 | -38.83 | -39.75 |

So the record now leaves 40 more values unjudged (written nan): the 38 where this S8R result is itself more than the record's allowance from the solid, and the 0-degree plies' face in-plane shear stress (2:bottom and its mirror 7:top), a 0.4 MPa component under a 206 MPa group, where the S8R result and the kernel each lie within the allowance of the solid and apart from each other by a little more; its strain was already unjudged. The 54 values still judged agree. The kernel's distance from the solid on the 12 values where it lies beyond the allowance (the 45-degree plies' transverse stress and the -45-degree plies' fibre stress, at a few percent) is the same with either shear stiffness: the two shells differ there from the solid, not the two rules. Of the values judged before, the 0-degree plies' face in-plane shear stress is the one the plies' rule moves away from the solid (from 2 % to 25 % of its small value).
