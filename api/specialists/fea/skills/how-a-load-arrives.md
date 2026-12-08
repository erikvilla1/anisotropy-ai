---
name: how-a-load-arrives
loads_when: a load is a point force
on: [point-force]
---
A force on one point is a singular load: the stress under it rises without limit as the mesh is refined. A real load arrives over an
area: a pad, a bolt's bearing face, a fitting. Spread it over that area as an edge force or a pressure, and read stresses away from the
point. Ask for the area when it is not stated; never invent one.
Say: "<load> acts on one point, so the stress right under it is the mesh's, not the part's. Over what area does it really act: a pad,
a bolt, a fitting?"
