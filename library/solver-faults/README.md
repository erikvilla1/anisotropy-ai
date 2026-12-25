# Solver faults

A file here says that a fault in a solver, a mesher or the reading of a result was fixed, and which remembered jobs it touches
(ADR-0222 amendment 4). The change that fixes the fault adds the file in the same pull request.

Because the file ships with the fix, a build that holds the file has the fault fixed. Every part's solve writes the list of files
its build held into its run record. A job closed as verified on a solve that does not list a fault, and that the fault touches, is
pulled back: it stays closed, it is found as a past job by no one, and its owner's page says so, until it is solved again and
closed again by an engineer, or withdrawn. A solve that does not list a fault that touches it cannot be closed on either.

## A fault file

`<id>.json`, named for its id:

```json
{
  "schema": "anisotropy.solver-fault.v1",
  "id": "lower-case-words-joined-by-hyphens",
  "found": "YYYY-MM-DD",
  "what": "One line, 20 to 400 characters: what was wrong and which way the answer erred, as the job's owner reads it.",
  "touches": {"analysis": ["static"], "loads": ["pressure"], "supports": ["clamped"], "part_kinds": ["plate"]},
  "record": "ADR-NNNN amendment N"
}
```

- `what` is shown to a job's owner. Say what was wrong in our solver in plain words. Never say where it was found.
- `touches` narrows which jobs are pulled back, by what a job's model states: the analysis its setup asks, a load's kind (`is`), a
  support's kind (`holds`, or `moved` for a job with a support that moves its edges), and the kind of part our reader names. A job is touched when it has one of the names under every key
  given. Leave a key out to narrow nothing by it; `{}` touches every job. When in doubt, narrow less: a job pulled back wrongly
  costs one more solve, and a job left in memory wrongly is a wrong starting point.
- `record` names the decision record of the fix. It may be left out.

A file is never edited to narrow it after it has merged, and never deleted: a solve lists the faults its build had fixed by id.

The files are held strictly by `api/src/anisotropy_api/solver_faults.py`; `api/tests/test_solver_faults.py`
reads every file here.
