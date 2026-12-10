---
name: reading-a-ply-result
loads_when: the first ply fails in its matrix, or the stated loads already pass first-ply failure
on: [matrix-first, fails-at-load]
---
A strength ratio R is the factor on all the stated loads together, kept in proportion, at which the first ply reaches the criterion;
below 1 the stated loads already pass it. It is first-ply failure from a linear answer: not the laminate's last load, and silent on
buckling, fatigue, holes and the edges of the part. Plies are counted from the bottom face, each named by its angle. When the first
ply fails in its matrix (transverse tension, transverse compression or in-plane shear), it cracks between its fibres: the plies whose
fibres run along the load still carry it, so the laminate usually takes more load, at a lower stiffness; past that point a progressive
failure analysis answers, not this one. A fibre failure first (longitudinal tension or compression) is close to the laminate's last
load. Never call a matrix crack the laminate breaking, and never call R a safety factor without the engineer's knock-downs.
Say: "Ply <n> (<angle> degrees, counted from the bottom) fails first by <criterion> at R = <ratio>, in <mode>: <what it means>. This is
first-ply failure on the stated loads, not the laminate's last load."
