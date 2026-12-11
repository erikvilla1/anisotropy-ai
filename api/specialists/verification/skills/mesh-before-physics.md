---
name: mesh-before-physics
loads_when: the value held against a target is not shown settled on the mesh, no mesh study has run, or it sits on a singular point
on: [study-not-run, not-settled, at-a-singular-point]
---
A value the mesh still moves cannot be held against a target: the gap may be the mesh's. Show it settled first, by the mesh study or
the solve's own refinement, and give the error estimated left beside the gap. A value at a point with no finite value (a point force,
the end of a held edge, a sharp corner) never settles: it is not known from this model, and the target must be read a stated distance
away instead. A mesh study is a check of the model, so it may be offered whatever the target is; refining until a number agrees is not.
Say: "<the value> is not shown settled: <why>. <the one step: a mesh study, or where else to read>."
