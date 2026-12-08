---
name: singular-points
loads_when: a result's lowest strength ratio sits on a point force, the corner of a support or a sharp joint
on: [peak-at-singular-point]
---
The stress there is not a property of the part: it grows each time the mesh is refined. Do not refine to chase it. Read the value a
short distance away (about one laminate thickness) and say so, or ask for the real corner radius, the real bearing area of the load,
or how the support really holds the part.
Say: "The lowest strength ratio sits at <place>, a point the model makes sharper than the part is, so its value is the mesh's. Give
me <the real radius / the area the load acts on / how it is held> to read the part itself there."
