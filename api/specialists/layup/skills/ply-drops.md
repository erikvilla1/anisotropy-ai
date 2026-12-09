---
name: ply-drops
loads_when: a change of stack along a part ends too many plies at once, too abruptly, or with no ply over the drop
on: [ply-drop]
---
Where plies end, the thickness steps and the load has to pass round the step through the matrix; it is a place where plies start to
part. Common practice: end no more than two plies at one place (one each side of the middle), taper the drop over about twenty times
the thickness dropped, and keep the outside plies running over the ends of the dropped plies to hold them down (MIL-HDBK-17-3F,
Volume 3). A margin of the part does not see this: a hand calculation or a shell model reads the stacks either side, not the step.
Say: "At <where>, <what the rule found>. Ending the plies <a few at a time / over a longer run-out / under a continuous outer ply> keeps
the drop from becoming where the plies part first."
