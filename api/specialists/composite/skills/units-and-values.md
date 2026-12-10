---
name: units-and-values
loads_when: a typed constant or a ply thickness lies outside the span a ply's values have
on: [values-unlikely]
---
A ply's values fall in known spans: E1 from a few GPa (aramid, glass across) to about 700 GPa (ultra-high-modulus carbon), E2 and G12
a few GPa, nu12 between 0 and 0.5, strengths from tens to a few thousand MPa, a ply 0.02 to about 1.5 mm thick. A value outside
almost always means a unit slipped: MPa written for GPa, inches for millimetres, ksi for MPa, psi for Pa. Never correct it silently and
never solve on with it: name the value as it was read, the span, and the factor that would bring it in, and ask. Each value keeps the
unit it was written in; the answer is given in the units asked for, with the unit beside every number.
Say: "<name> was read as <value> <unit>, outside what a ply's <name> is (<span>). It would fit if it were <factor>: which did you
mean?"
