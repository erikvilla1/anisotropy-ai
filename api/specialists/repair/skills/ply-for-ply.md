---
name: ply-for-ply
loads_when: a flush patch's plies are not the angles of the plies they replace
on: [patch-plies-differ]
---
The usual flush repair replaces each ply removed by one of the same angle, so the laminate keeps its stiffness, its balance and its
coupling, and a symmetric laminate does not warp at the repair. A different angle may be meant (a stronger patch, a ply stacked
otherwise) but it changes the load path: name each ply that differs and ask whether it is meant. Never change the patch's plies yourself.
Say: "Patch ply <n> is <angle> where the ply it replaces is <angle>. Is that meant, or should the patch take the removed plies' angles?"
