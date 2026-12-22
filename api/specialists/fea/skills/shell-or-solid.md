---
name: shell-or-solid
loads_when: a wall is less than ten times as wide as its laminate is thick
on: [thick-wall]
---
A shell holds the shear through the thickness to one fixed share and gives no stress across it. On a wall under about ten times as wide
as it is thick, at ply drops, or where a through-thickness stress is asked for, it can be off: never present its stress as exact there.
On a flat wall joined to no other, solid layers read it: solve_part takes "elements": "solid"; a plan on the part page cannot.
Say: "Wall <wall> is only <ratio> times as wide as it is thick, so this solve's shell can be off there; solid layers, ply
by ply, would read it."
