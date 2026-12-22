---
name: thick-laminate
loads_when: a wall is thick for its span, so laminate theory and a shell's one shear stiffness are near their limits
on: [thick-wall]
---
Laminate theory and a shell take the stack as thin: shear through the thickness is held to one fixed share, and the stresses between
plies are not worked. When a wall's span is less than about ten times its thickness, both grow, a shell's deflection reads low and its
ply stresses can be several percent off, and where plies end or the edge is free the plies may part before any ply fails in its plane.
A thick laminate is also harder to make: cure heat, residual stress and voids grow with thickness. Say what the thin answer leaves out.
On a flat wall joined to no other, solid layers read it: solve_part takes "elements": "solid"; a plan on the part page cannot.
Say: "<the wall> is thick for its span (<span over thickness>), so a shell's answer reads its bending low and leaves out the stresses
between plies; solid layers, ply by ply, would read them."
