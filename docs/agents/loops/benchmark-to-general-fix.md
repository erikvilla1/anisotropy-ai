# Loop: from a benchmark to a general fix

A benchmark is a published problem with a known answer. It is not a goal to reach. It is a question we put to the product: can the software, used as a customer uses it, with its own AI doing the work, solve this? When the answer is no, the benchmark has shown an ability the product lacks, and development builds that ability for every customer's part. The benchmark is then asked again.

The founder's rule, 2026-12-08 (ADR-0047 amendment 2 quotes his words): when the benchmark agents cannot solve a benchmark through the product's AI, development happens so that it can, and nothing is hard-coded, because we are building a dynamic AI system that can meet any customer's need within composites.

## The roles

| Role | File | Its part in the loop |
| --- | --- | --- |
| Benchmark researcher | `subagents/benchmark-researcher.md` | Chooses the problem, freezes the brief, checks the record and the report, keeps the findings list |
| Benchmark runner | `subagents/benchmark-runner.md` | Examines the product on one benchmark and writes the run record |
| FEA solver developer | `subagents/fea-solver-developer.md` | Builds a missing ability of the solvers or of how a result is read |
| CAD developer | `subagents/cad-developer.md` | Builds a missing ability to state or read a shape |
| Agent developer | `subagents/agent-developer.md` | Builds a missing ability of the product's AI: a tool, its description, a rule |
| Answer checker | `subagents/answer-checker.md` | Checks with the real model what a fix changed in the AI's answers |
| Merge desk | `subagents/merge-desk.md` | Merges and ships the fix |
| Report writer | `subagents/report-writer.md` | Writes the private report of the run |

## The steps

1. **Freeze.** The researcher confirms the source and freezes the brief: reference, inputs, compared points, pass marks. Nothing in it changes because of a result.
2. **State it as a customer.** The runner writes the problem in plain engineering words, with a STEP file where the shape needs one. It is frozen too.
3. **Examine.** The runner gives the statement to the product's AI, through the product, and lets it set up, solve and report. The runner answers a question only with facts from the statement and corrects nothing.
4. **Control.** The runner sets the same problem by hand on a customer's route. This tells a mistake of the AI apart from a fault of a solver, a mesher or a reader.
5. **Compare and record.** The model the AI built against the frozen inputs; its numbers against the reference; what it told the customer. Each attempt goes in the run record with its reason.
6. **Diagnose.** If any of the three is wrong, the runner and the researcher find what the product lacked and say it as a general ability, without the benchmark in it: "a support on an edge cannot be held in chosen directions", not "the plate of this benchmark needs its edge held". The fault gets a row in the findings list.
7. **Build.** The developer role that owns that ability builds it, under the rule below, proves it on cases of its own, and hands the pull request to the merge desk. This is the build-and-ship loop, `build-and-ship.md`.
8. **Ship.** The merge desk merges and deploys. The findings row changes state.
9. **Examine again.** A new iteration at the new commit, recorded with what changed. Back to step 3.

## When the loop stops

- **Passed and solved by our AI.** The product's AI set the model up correctly, the numbers are inside the marks on a settled mesh, and it told the customer the compared values. The researcher checks the record, the report writer writes it, the founder receives it.
- **Cannot reach, with the reason shown.** The theory in use does not hold for this problem (a shell on a thick plate, for example) and the product says so to the customer. This is a stated limit of validity. It is recorded as such and never as a pass. Whether to build the physics that would reach it is the founder's decision.
- **Three fixes of one fault did not mend it.** Each counts once the benchmark was examined again at step 9 and the same fault was still there. The loop stops on that fault, and the founder is told what was tried, what each try showed and what is thought to be missing. Work on other faults goes on. A fourth try needs his word.
- **The spend limit is reached.** Paid examinations keep to the limits the founder set for testing (ADR-0121); at the limit the loop waits.
- **The founder decides to stop or pause.**

A loop does not stop because a result looks close, and it does not stop at a passing control: a control passing while the AI fails is the finding that the AI lacks something.

## The rule: nothing is hard-coded

A fix exists for every customer's part or it does not exist. Each of these is hard-coding, and none is allowed:

- A branch, a special case or a default in code that depends on a benchmark's name, its numbers, its shape, its material or the wording of its statement.
- A constant, a tolerance or a mesh setting chosen because it brings this one result nearer the reference. A setting changes only to a value that is right for every model.
- A reference value, a pass mark, a source's name or a benchmark's id anywhere the product's AI can read: an agent's file, a prompt, a tool's description, a question bank, a reference page.
- A sentence, an example or a hint added to an agent's words that was written from a benchmark's statement.
- A template, a reader rule or a shape tool that fits one benchmark's geometry and no other.
- The runner doing the AI's job: filling a form, editing its plan, or calling a solve with values of its own, and counting the result.

What a general fix looks like:

- It is stated without the benchmark: a kind of support, load, joint, wall, material input, result or question the product could not handle and now can.
- It takes every input its theory covers and refuses the rest with a reason an engineer can read.
- It is proved on cases it was not written from: closed forms, constructed cases, made-up parts. The benchmark is asked again only after that.
- Its tests and documents in this repository hold made-up or public cases only.

`tests/agent-files.test.ts` fails the build if a benchmark is named in what the product's AI reads.

## Nothing is tuned to match

A miss is diagnosed, never adjusted away. The inputs and the marks are frozen. A study of a setting records every value tried and why; a setting is kept only if it is right across problems it was not chosen on. If the diagnosis finds no fault and no limit, the miss stands in the record as a miss.

## What stays private

This repository is public. The sources, the reference values, the pass marks, the records, the transcripts, the reports, the findings list and anything from a run in a licensed program stay in the project's private files, `/mnt/project-files/benchmarks/` (ADR-0133, ADR-0042). A problem statement and its STEP file may enter the repository for the "Benchmark run" workflow (ADR-0179). A passed case may become a permanent test with public numbers only (ADR-0166).
