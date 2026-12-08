# A composite box under a load at one corner

I have a small carbon-fibre box beam, built as a wing box test article, and I want to know how far its tip moves under a
load at one corner. The shape is in `wing-box.step`: the mid-surfaces of its four panels, in millimetres.

**Shape.** A rectangular box 32 in long. x runs along the length from the root (x = 0) to the tip (x = 32 in), y across
it and z up. Two flat covers, each 14 in wide (y from -7 to +7 in), their mid-surfaces 2.27 in apart (z = -1.135 in and
z = +1.135 in). Two flat webs join the covers at y = -6 in (the trailing-edge web) and y = +6 in (the leading-edge web),
so each cover runs 1 in past each web. The ends of the box are open.

**Material.** Unidirectional IM7 carbon fibre in VR56-19 epoxy resin, one ply's properties:
E11 = 20.1 Msi, E22 = 1.47 Msi, G12 = 0.64 Msi, nu12 = 0.31.

**Layups.** Ply angles are measured from the x direction. On both covers, positive turns from +x towards +y as seen
from above (looking down the -z direction). On each web, the angle is seen from outside the box: on the trailing-edge
web (y = -6 in) positive turns from +x towards +z, on the leading-edge web (y = +6 in) from +x towards -z.

- Upper cover: 14 plies, 0.086 in thick in total, [35/90/35/45/90/45/90]s.
- Lower cover: 14 plies, 0.086 in thick in total, [35/90/35/45/90/45/90]s. Seen from above, its angled plies run the
  same way as the upper cover's.
- Each web: 4 plies, 0.050 in thick in total, [+45/-45/-45/+45].

**Support.** The root end is clamped: every edge of every panel at x = 0 is fully fixed.

**Loads.** Two separate load cases, each a single force of 100 lbf pointing up (+z), static:

1. At the bottom trailing-edge corner, where the lower cover meets the trailing-edge web (y = -6 in, z = -1.135 in),
   31.6 in from the root.
2. At the bottom leading-edge corner, where the lower cover meets the leading-edge web (y = +6 in, z = -1.135 in),
   31.6 in from the root.

**What I need, for each load case.** The vertical (z) displacement, in inches, of the upper cover at the tip directly
above each web: at (x, y, z) = (32, -6, +1.135) in and (32, +6, +1.135) in. And the tip twist in radians: the
leading-edge point's displacement minus the trailing-edge point's, divided by the 12 in between them.
