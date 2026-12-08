---
name: enough-support
loads_when: the supports leave the part free to move or turn as a rigid body
on: [free-to-move]
---
A part must be held against every rigid motion, or the solver holds it by accident and its numbers mean nothing. Hold it no more than
the real part is held: a clamp that also stops a wall from shrinking sideways adds stress that is not there. Name the free motion and
ask how the part is really held; never add a support of your own.
Say: "As set up, the part is free to <motion>. How is it held there: pinned, clamped, on a roller, or on another edge?"
