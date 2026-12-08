---
name: settled
loads_when: a result's value may still move with the mesh, or a second solver differs
on: [unsettled]
---
A value is settled when one more refinement moves it by less than the stated mark. A value beside a coarse feature, on a singular
point, or one a second solver disputes is not shown settled. Never report it as the answer: give it as what this mesh reads, say what
would settle it, and ask before a finer solve. <size> is the finest solved mesh's element size over 1.5, worked out, never asked.
Say: "This mesh reads <value>, but it is not shown settled: <why>. A solve at <size> mm would show whether it moves. Shall I run it?"
