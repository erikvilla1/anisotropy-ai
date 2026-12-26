#!/usr/bin/env node
// Which of these pull requests may be merged together, one right after the other, so that main is tested and deployed once for all of
// them (ADR-0047 amendment 5, the merge desk's rule 11).
//
//   node scripts/small-fixes.mjs 101 102 103        in the order they became ready
//
// It asks GitHub through `gh api` and merges nothing. What it cannot know, the merge desk does: that each is a fix, tests or words and
// needs no yes of the founder's, and that its checks are green on its final head.
import { execFileSync } from "node:child_process";
import { pathToFileURL } from "node:url";
import { computes } from "./solver-review-check.mjs";

export const MOST = 4, LINES = 150;
const isDocument = (path) => path.endsWith(".md");
// What every other change goes by: the checks themselves and the standing rules.
const isRule = (path) => path === "AGENTS.md" || path.startsWith(".github/");

// Why a pull request goes alone, or null. `files` are GitHub's: filename, additions, deletions.
export function alone({ base, draft, files }) {
  if (draft) return "it is a draft";
  if (base !== "main") return `its base is ${base}`;
  if (files.length >= 100) return "it changes a hundred files or more";
  const solver = files.find((f) => computes(f.filename));
  if (solver) return `it changes ${solver.filename}, which computes a result`;
  const rule = files.find((f) => isRule(f.filename));
  if (rule) return `it changes ${rule.filename}, a rule or a check everything else goes by`;
  const lines = files.filter((f) => !isDocument(f.filename)).reduce((sum, f) => sum + f.additions + f.deletions, 0);
  return lines >= LINES ? `it changes ${lines} lines outside the documents (under ${LINES} may go together)` : null;
}

// The first group: up to four that edit no file in common, in the order given. The rest wait for the next one.
export function group(pulls) {
  const taken = [], left = [], by = new Map();
  for (const pull of pulls) {
    const why = alone(pull);
    const shared = pull.files.find((f) => by.has(f.filename));
    if (why) left.push({ number: pull.number, why: `alone: ${why}` });
    else if (shared) left.push({ number: pull.number, why: `next group: it edits ${shared.filename}, as #${by.get(shared.filename)} does` });
    else if (taken.length === MOST) left.push({ number: pull.number, why: `next group: this one has its ${MOST}` });
    else {
      taken.push(pull.number);
      for (const f of pull.files) by.set(f.filename, pull.number);
    }
  }
  return { taken, left };
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const numbers = process.argv.slice(2).map((n) => n.replace(/^#/, ""));
  if (!numbers.length || numbers.some((n) => !/^\d+$/.test(n))) {
    console.log("node scripts/small-fixes.mjs 101 102 103");
    process.exit(2);
  }
  const repo = execFileSync("git", ["remote", "get-url", "origin"], { encoding: "utf8" }).trim().replace(/\.git$/, "").split(/[/:]/).slice(-2).join("/");
  const api = (path) => JSON.parse(execFileSync("gh", ["api", `repos/${repo}/pulls/${path}`], { encoding: "utf8", maxBuffer: 1 << 28 }));
  const { taken, left } = group(numbers.map((n) => {
    const pull = api(n);
    return { number: Number(n), base: pull.base.ref, draft: pull.draft, files: api(`${n}/files?per_page=100`) };
  }));
  console.log(taken.length ? `Together, in this order: ${taken.map((n) => `#${n}`).join(", ")}` : "None may go together.");
  for (const { number, why } of left) console.log(`#${number} ${why}`);
}
