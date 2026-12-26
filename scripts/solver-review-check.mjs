#!/usr/bin/env node
// The rule of ADR-0047 amendment 4: a pull request that changes what computes a result has been reviewed by someone who tried to prove
// it wrong (docs/agents/subagents/solver-reviewer.md), and its description says so on a line of its own:
//
//   Solver review: clear at <commit>          the reviewer's, for the commit reviewed
//   Solver review: not needed - <reason>      the author's, when no number can move; the merge desk reads the reason
//
// "clear" holds for as long as what the pull request changes in the solver files is what was reviewed: main may be merged in and
// anything else may change, but one more changed line in a solver file asks for a new review of that change. In a stack, the pull request
// below is merged as one new commit, and what was reviewed then reads as changing its files too; so it also holds where every solver file
// changed here is, byte for byte, as it was at the commit reviewed.
//
//   node scripts/solver-review-check.mjs --base origin/main        (the description is read from PR_BODY)
//   node scripts/solver-review-check.mjs --base origin/main --files    prints the solver files changed, and nothing else
//
// It reads git only; it needs no install.
import { execFileSync } from "node:child_process";
import { pathToFileURL } from "node:url";

const PACKAGES = ["engine/src/anisotropy_engine/", "fea/src/anisotropy_fea/"];
// Files of those packages that compute nothing a customer is given as a result: words, forms, pages, file handling and records of runs
// in other programs. Every other file counts, a new one too, so a file is left out by a line here and never by being forgotten.
export const NOT_COMPUTING = [
  "engine/src/anisotropy_engine/course_excel.py",
  ...["abaqus", "abaqus_dat", "abaqus_report", "abaqus_summary", "attempts", "audit", "bundle", "calculix_summary", "case_pages", "compare", "enabled", "equivalence",
    "explain", "forms", "intake", "part_files", "part_record", "paths", "preview", "repair_files", "report", "side_by_side", "stopwatch",
    "write_abaqus", "write_ansys", "write_cae_script"].map((name) => `fea/src/anisotropy_fea/${name}.py`),
];
export const computes = (path) => path.endsWith(".py") && !path.endsWith("/__init__.py") && PACKAGES.some((p) => path.startsWith(p)) && !NOT_COMPUTING.includes(path);

const LINE = /^[\s>*-]*Solver review:\s*(.+?)\s*$/gim;
const CLEAR = /^clear at `?([0-9a-f]{7,40})`?\.?$/i;
const EXCUSE = /^not needed\s*[-:—–]+\s*(.{12,})$/i;

// What the description says: the last line that starts "Solver review:" is the one that counts, since a review follows a review.
export function said(body) {
  const lines = [...(body ?? "").replace(/<!--[\s\S]*?-->/g, "").matchAll(LINE)].map((m) => m[1].trim());
  const last = lines.at(-1);
  if (last === undefined) return { kind: "nothing" };
  const clear = last.match(CLEAR);
  if (clear) return { kind: "clear", commit: clear[1] };
  const excuse = last.match(EXCUSE);
  if (excuse) return { kind: "excused", reason: excuse[1].trim() };
  return { kind: "unreadable", line: last };
}

const git = (args, input) => execFileSync("git", args, { encoding: "utf8", input, maxBuffer: 1 << 28, stdio: ["pipe", "pipe", "pipe"] });
const trial = (args) => { try { return git(args).trim(); } catch { return null; } };
const changed = (base, head) => git(["diff", "--name-only", "--no-renames", `${base}...${head}`]).split("\n").filter(computes);
// The change itself, without its line numbers, so that merging main in does not read as a new change.
function mark(base, head) {
  const files = changed(base, head);
  if (!files.length) return "";
  const diff = git(["diff", "--no-renames", `${base}...${head}`, "--", ...files]);
  return git(["patch-id", "--verbatim"], diff).split("\n").filter(Boolean).map((l) => l.split(" ")[0]).join(" ");
}

// Whether each of these files is the same, byte for byte, at both commits: a file that is in only one of them is not.
const same = (commit, files) => trial(["diff", "--quiet", "--no-renames", commit, "HEAD", "--", ...files]) !== null;

export function check(base, body) {
  const files = changed(base, "HEAD");
  if (!files.length) return { ok: true, files, why: "No file that computes a result changed: no solver review needed." };
  const word = said(body);
  if (word.kind === "excused") return { ok: true, files, why: `The description says why no review is needed: “${word.reason}”. The merge desk reads it.` };
  if (word.kind === "unreadable") return { ok: false, files, why: `The description's line “Solver review: ${word.line}” is neither “clear at <commit>” nor “not needed - <reason>”. Nothing else may stand on that line; write a note on the next one.` };
  if (word.kind === "clear") {
    const commit = trial(["rev-parse", "--verify", "--quiet", `${word.commit}^{commit}`]);
    if (!commit || trial(["merge-base", "--is-ancestor", commit, "HEAD"]) === null) return { ok: false, files, why: `The commit reviewed, ${word.commit}, is not in this pull request.` };
    if (mark(base, commit) === mark(base, "HEAD")) return { ok: true, files, why: `Reviewed and clear at ${word.commit}; the solver files are changed as they were then.` };
    if (same(commit, files)) return { ok: true, files, why: `Reviewed and clear at ${word.commit}; every solver file changed here is as it was then.` };
    return { ok: false, files, why: `A solver file changed after the review at ${word.commit}. Ask the reviewer to look at that change alone:\n  git diff ${word.commit} HEAD -- ${files.join(" ")}` };
  }
  return { ok: false, files, why: "No solver review yet. The merge desk starts one when the pull request is handed over (docs/agents/subagents/solver-reviewer.md);"
    + " when nothing blocks, the description gets the line “Solver review: clear at <commit>”. Where no number can move, the author writes"
    + " “Solver review: not needed - <the reason>”." };
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const at = process.argv.indexOf("--base");
  const base = at > 0 ? process.argv[at + 1] : "origin/main";
  if (process.argv.includes("--files")) {
    for (const path of changed(base, "HEAD")) console.log(path);
  } else {
    const { ok, files, why } = check(base, process.env.PR_BODY);
    if (files.length) console.log(`Files that compute a result, changed here:\n${files.map((f) => `  ${f}`).join("\n")}\n`);
    console.log(why);
    process.exit(ok ? 0 : 1);
  }
}
