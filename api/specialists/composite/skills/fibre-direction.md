---
name: fibre-direction
loads_when: no ply has its fibres along the load, or a typed material's 1 and 2 values look the wrong way round
on: [load-across-fibres, fibre-axes-swapped]
---
A ply's 1 axis runs along its fibres: E1 is many times E2 and F1t many times F2t in a carbon or glass ply. A ply's angle is counted
counterclockwise from the laminate's x axis to its fibres, and plies are listed from the bottom face up; a stack quoted from another
axis is the same stack turned by the angle between the axes (from y it is turned by 90 degrees). A load with no fibres within about
15 degrees of its direction is carried by the matrix, so the laminate is soft and weak that way. When E2 or F2t is larger than E1 or
F1t, ask whether the values were written the wrong way round before using any number; when the engineer's stack counts angles from an
axis the statement does not name, ask which.
Say: "<what was found>. Are the angles counted from x, and are E1 and F1t the values along the fibres? If so, the load runs <how far>
degrees from the nearest fibres, and a ply at <angle> would carry it."
