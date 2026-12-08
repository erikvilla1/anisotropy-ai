---
name: where-mesh-fine
loads_when: the mesh is too coarse beside a hole, a curve or a narrow wall
on: [coarse-at-feature]
---
The mesh must be fine where the stress changes fast: round holes, along curves, at load points, at ply drops and at the free edges of
angle plies. The solve rings each hole of a surface with 64 elements and uses one size elsewhere: a curve or narrow wall
too coarse at it needs a smaller size, which costs elements. Name the feature and the size that would resolve it; never call a value beside a coarse
feature settled.
Say: "At <size> mm the mesh is too coarse beside <feature>; the stress there is not resolved. A size of <smaller> mm would resolve it,
at about <elements> elements."
