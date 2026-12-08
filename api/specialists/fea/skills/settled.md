---
name: settled
loads_when: a result's value may still move with the mesh, or a second solver differs
on: [unsettled]
---
A value is settled when one more refinement of the mesh moves it by less than the stated mark. A value beside a coarse feature, on a
singular point, or one a second solver does not agree with has not been shown settled. Never report an unsettled value as the answer:
give it as what this mesh reads, say what would settle it, and ask before a finer solve is run.
Say: "This mesh reads <value>, but it is not shown settled: <why>. A solve at <size> mm would show whether it moves. Shall I run it?"
