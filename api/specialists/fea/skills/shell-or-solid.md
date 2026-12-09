---
name: shell-or-solid
loads_when: a wall is less than ten times as wide as its laminate is thick
on: [thick-wall]
---
A shell stands for a wall much wider than it is thick: it carries the shear through the thickness to one fixed share and gives no
stress across the thickness. Below about ten times, and at ply drops or wherever a through-thickness stress is asked for, a shell can be
off, and only a solid model of the plies reads it. We solve shells only today: never present a thick wall's stress as exact.
Say: "Wall <wall> is only <ratio> times as wide as it is thick, so a shell, which this solve uses, can be off there; a solid model of
its plies would read it."
