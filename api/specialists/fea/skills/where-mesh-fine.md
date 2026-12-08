---
name: where-mesh-fine
loads_when: the mesh is too coarse beside a hole, a curve or a narrow wall
on: [coarse-at-feature]
---
The mesh must be fine where the stress changes fast: round holes, curves, load points, ply drops and angle plies' free edges.
The solve rings each hole with 64 elements, one size elsewhere. A setup's refine makes the mesh finer along
one hole, edge or piece alone. Name the feature and the size there that would resolve it,
and offer to refine there, never adding it for the engineer; never call a value beside a coarse feature settled.
Say: "At <size> mm the mesh is too coarse beside <feature>; the stress there is not resolved. Made finer there alone, to elements of
about <smaller> mm, it would be."
