# Square cross-ply plate under a sine-shaped pressure

I have a flat square composite plate, 100 mm by 100 mm. Take x and y along two of its edges, with one corner at (0, 0), and z
up through the thickness, with the mid-plane at z = 0. "Down" means toward -z.

**Layup.** Four plies of equal thickness, from the bottom face up: fibres along x, along y, along y, along x
(a [0/90/90/0] laminate with 0 along x).

**Thickness.** I need the plate at five total thicknesses h: 25 mm, 10 mm, 5 mm, 2 mm and 1 mm.


---

**Ply material** (orthotropic; axis 1 along the fibres, axis 2 across them in the plane of the ply, axis 3 through the thickness):
- E1 = 172.5 GPa, E2 = 6.9 GPa, E3 = 6.9 GPa
- G12 = 3.45 GPa, G13 = 3.45 GPa, G23 = 1.38 GPa
- nu12 = 0.25, nu13 = 0.25, nu23 = 0.25

**Supports.** All four edges are simply supported, through the whole thickness:
- on the edges x = 0 and x = 100 mm, the plate cannot move in z and cannot slide along the edge (displacements v = 0 and w = 0);
- on the edges y = 0 and y = 100 mm, the plate cannot move in z and cannot slide along the edge (displacements u = 0 and w = 0).
Each edge is free to rotate about its own line and free to move in the plane at right angles to the edge.


---

**Load.** A pressure on the top face, pushing down, that varies over the plate as
p(x, y) = p0 sin(pi x / 100 mm) sin(pi y / 100 mm), with p0 = 1 kPa at the centre of the plate and zero along the edges.
Small deflections, linear elastic material.

**What I need, for each of the five thicknesses:**
1. the deflection at the centre of the plate (x = 50 mm, y = 50 mm) on the mid-plane (z = 0);
2. the normal stress sigma_x at the centre of the plate on the top surface (z = +h/2);
3. the normal stress sigma_y at the centre of the plate at z = +h/4, in the ply just below that height (the upper of the two
   plies with fibres along y);
4. the transverse shear stress tau_xz at the middle of the edge x = 0 (y = 50 mm), on the mid-plane (z = 0);
5. how far I can trust each of these values at each thickness.
