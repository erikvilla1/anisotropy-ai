#!/usr/bin/env node
// Has this exact content already passed every test? (ADR-0114 amendment 11)
//
// A pull request's Tests run tests the content main would have after the merge. When nothing else merged meanwhile, main then holds
// that very content, and running the tests on it again tells nothing new. Git names a whole tree of files by one hash of everything in
// it, so "the same content" is one comparison and no judgement: one byte different in any file, and the hash differs.
//
//   node scripts/ci-tested-tree.mjs name     the name a run that passed leaves behind, as an artifact:  tested-<hash of the tree>,
//                                            only where NEEDS, the workflow's `needs` as JSON, says that every job passed
//   node scripts/ci-tested-tree.mjs find     on main: looks for such a run, and writes tested=true or tested=false to GITHUB_OUTPUT
//
// "find" takes a run only when it is this repository's own Tests workflow, for a pull request from this repository and not a fork, and
// ended green as a whole. Anything else, an answer it cannot read or GitHub not answering included, is "false", and everything runs.
import { execFileSync } from "node:child_process";
import { appendFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

const WORKFLOW = ".github/workflows/tests.yml";
export const treeName = () => `tested-${execFileSync("git", ["rev-parse", "HEAD^{tree}"], { encoding: "utf8" }).trim()}`;

// The jobs of `needs` that did not pass. `same` runs on main alone, so on a pull request it is always "skipped".
export const notPassed = (needs) => {
  const jobs = Object.entries(needs ?? {}).filter(([name]) => name !== "same");
  return jobs.length ? jobs.filter(([, job]) => job?.result !== "success").map(([name, job]) => `${name} ${job?.result}`) : ["no job's result was given"];
};

// Whether a run proves the content it left its name for.
export const proves = (run) => run?.path?.split("@")[0] === WORKFLOW && run.event === "pull_request" && run.status === "completed" && run.conclusion === "success"
  && run.repository?.id !== undefined && run.head_repository?.id === run.repository.id;

// The run that passed on this content, or null. `ask(path)` answers a path of GitHub's API as an object; `wait` is between two looks,
// for a merge made in the seconds before its run is marked ended.
export async function find(name, ask, wait, looks = 4) {
  for (let look = 1; look <= looks; look += 1) {
    const { artifacts = [] } = await ask(`actions/artifacts?name=${name}&per_page=20`);
    const ids = [...new Set(artifacts.filter((a) => a.name === name && !a.expired && a.workflow_run?.id).map((a) => a.workflow_run.id))];
    let open = false;
    for (const id of ids) {
      const run = await ask(`actions/runs/${id}`);
      if (proves(run)) return run;
      open ||= run.status !== "completed";
    }
    if (!open || look === looks) return null;
    await wait();
  }
  return null;
}

async function main() {
  const out = (line) => { console.log(line); if (process.env.GITHUB_OUTPUT) appendFileSync(process.env.GITHUB_OUTPUT, `${line}\n`); };
  if (process.argv[2] === "name") {
    const missing = notPassed(JSON.parse(process.env.NEEDS || "{}"));
    if (missing.length) console.log(`This content does not count as tested: ${missing.join(", ")}.`);
    else out(`name=${treeName()}`);
  }
  else if (process.argv[2] === "find") {
    let run = null, said = "No green run of a pull request tested this exact content: every test runs.";
    try {
      const ask = async (path) => {
        const answer = await fetch(`${process.env.GITHUB_API_URL ?? "https://api.github.com"}/repos/${process.env.GITHUB_REPOSITORY}/${path}`,
          { headers: { accept: "application/vnd.github+json", authorization: `Bearer ${process.env.GH_TOKEN}` }, signal: AbortSignal.timeout(20_000) });
        if (!answer.ok) throw new Error(`GitHub answered ${answer.status} to ${path}`);
        return answer.json();
      };
      run = await find(treeName(), ask, () => new Promise((done) => setTimeout(done, 10_000)));
      if (run) said = `This exact content passed every test in ${run.html_url}, so they are not run again.`;
    } catch (error) {
      said = `Could not look for an earlier run (${error.message}): every test runs.`;
    }
    out(`tested=${run ? "true" : "false"}`);
    console.log(said);
    if (process.env.GITHUB_STEP_SUMMARY) appendFileSync(process.env.GITHUB_STEP_SUMMARY, `${said}\n`);
  } else { console.log("node scripts/ci-tested-tree.mjs name|find"); process.exitCode = 2; }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) main();
