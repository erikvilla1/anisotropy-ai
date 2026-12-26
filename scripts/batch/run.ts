/** A set of problems solved at once on the site (ADR-0241):
 *
 *   npx tsx scripts/batch/run.ts --problems set.json [--site https://anisotropy.dev] [--at-once 20] [--ai on|off] [--minutes 20]
 *     [--missed batch-out/results.json] [--out batch-out] [--pictures on|off]
 *
 * One browser session a problem, on the pages a customer uses. The site's sign-in comes from CF_ACCESS_CLIENT_ID and
 * CF_ACCESS_CLIENT_SECRET; a private copy's from BATCH_SIGN_IN (its own sign-in token). Written to the output folder: faults.md (one list),
 * results.json, and visits/ with each problem's whole conversation, calls and pictures. In the clear on the screen are counts and times
 * only, since a workflow's log is public and the problems may not be. */
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { chromium } from "@playwright/test";
import { tokenHeaders } from "../site-check/session";
import { LEFT_TO_OTHERS, SOLVER_POOL } from "../../worker/solver-queue";
import { faultList, faultsOf, summaryOf, type Woken } from "./faults";
import { judge, type Judged } from "./judge";
import { missedOf, readProblems, type Problem } from "./problem";
import { BATCH_HEADER, visit, type Site } from "./visit";

export { LEFT_TO_OTHERS }; // the solvers a set always leaves to the people on the site
export const AT_ONCE_MOST = SOLVER_POOL - LEFT_TO_OTHERS;

export type Options = { problems: string; site: string; atOnce: number; ai: boolean; minutes: number; missed: string | null; out: string; pictures: boolean };

export function options(args: readonly string[]): Options {
  const known = ["problems", "site", "at-once", "ai", "minutes", "missed", "out", "pictures"], given = new Map<string, string>();
  for (let i = 0; i < args.length; i += 2) {
    const name = args[i].replace(/^--/, "");
    if (!args[i].startsWith("--") || !known.includes(name) || args[i + 1] === undefined) throw new Error(`not understood: ${args[i]}`);
    given.set(name, args[i + 1]);
  }
  const whole = (name: string, or: number, most: number) => {
    const n = Number(given.get(name) ?? or);
    if (!Number.isInteger(n) || n < 1 || n > most) throw new Error(`--${name} is a whole number from 1 to ${most}`);
    return n;
  };
  const onOff = (name: string, or: "on" | "off") => {
    const said = given.get(name) ?? or;
    if (said !== "on" && said !== "off") throw new Error(`--${name} is on or off`);
    return said === "on";
  };
  const problems = given.get("problems");
  if (!problems) throw new Error("--problems names the file of the set");
  const site = new URL(given.get("site") ?? "https://anisotropy.dev");
  return { problems, site: site.origin, atOnce: whole("at-once", Math.min(20, AT_ONCE_MOST), AT_ONCE_MOST), ai: onOff("ai", "on"), minutes: whole("minutes", 20, 60),
    missed: given.get("missed") || null, out: given.get("out") ?? "batch-out", pictures: onOff("pictures", "on") };
}

/** Runs `work` on every item, `size` of them at any time; the results keep the items' order. */
export async function atOnce<T, R>(items: readonly T[], size: number, work: (item: T, index: number) => Promise<R>): Promise<R[]> {
  const results: R[] = new Array(items.length);
  let next = 0;
  await Promise.all(Array.from({ length: Math.min(size, items.length) }, async () => {
    while (next < items.length) { const i = next++; results[i] = await work(items[i], i); }
  }));
  return results;
}

/** How long a set waits for its solvers before it begins with those that are ready. */
export const WAKE_WITHIN_MS = 90_000;

/** The set's solvers are woken before its first problem is asked (ADR-0241 amendment 2). The platform readies sleeping solvers a few at
 * a time, so of many jobs filed at once the later ones waited over a minute for a solver (the second set on the live site, 2026-12-26).
 * `ask` asks the site for `wanted` solvers and says how many are awake and free, or null where the site has none to wake (a private
 * copy runs its own jobs); it is asked again every `pause` until all are, or `within` has passed. An ask that fails is asked again. */
export async function wakeSolvers(ask: () => Promise<number | null>, wanted: number, within = WAKE_WITHIN_MS, pause = 5000,
  clock: () => number = Date.now, rest: (ms: number) => Promise<void> = (ms) => new Promise((done) => setTimeout(done, ms))): Promise<Woken | null> {
  const from = clock();
  let free = 0;
  for (;;) {
    let said: number | null | undefined;
    try { said = await ask(); } catch { said = undefined; }
    if (said === null) return null;
    if (said !== undefined) free = said;
    if (free >= wanted || clock() - from >= within) return { wanted, free: Math.min(free, wanted), seconds: (clock() - from) / 1000 };
    await rest(pause);
  }
}

/** One ask of the site for `wanted` solvers, as the set's own made-up person number 00: the answer's `free`, null when the site wakes
 * none or does not count them. Only the status of a refusal is said, never the request, whose headers are the sign-in. */
export async function askForSolvers(site: Pick<Site, "origin" | "token" | "headers">, run: string, wanted: number): Promise<number | null> {
  const answer = await fetch(`${site.origin}/api/v1/wake?solvers=${wanted}`, { method: "POST", headers: { ...site.token, ...site.headers, [BATCH_HEADER]: `${run}-00` },
    redirect: "manual", signal: AbortSignal.timeout(100_000) });
  if (!answer.ok) throw new Error(`the wake-up's answer was ${answer.status}`);
  const said = (await answer.json()) as { waking?: unknown; free?: unknown };
  return said.waking === true && typeof said.free === "number" ? said.free : null;
}

/** The run's own short name, in every made-up person's address: letters and digits alone (api/src/anisotropy_api/access.py). */
export const runName = (at = Date.now()) => `b${Math.floor(at / 1000).toString(36)}`;
export const personOf = (run: string, index: number) => `${run}-${String(index + 1).padStart(2, "0")}`;

async function main(): Promise<void> {
  const o = options(process.argv.slice(2));
  const all = readProblems(o.problems);
  const before = o.missed ? (JSON.parse(readFileSync(o.missed, "utf-8")) as { results: Judged[] }).results : null;
  const problems: Problem[] = before ? missedOf(all, before) : all;
  if (!problems.length) { console.log("Every problem was right the last time: nothing to ask."); return; }
  const visits = join(o.out, "visits");
  mkdirSync(visits, { recursive: true });
  const token = tokenHeaders(process.env.CF_ACCESS_CLIENT_ID, process.env.CF_ACCESS_CLIENT_SECRET), signIn = process.env.BATCH_SIGN_IN?.trim();
  if (!Object.keys(token).length && !signIn) throw new Error("no sign-in: set CF_ACCESS_CLIENT_ID and CF_ACCESS_CLIENT_SECRET, or BATCH_SIGN_IN for a private copy");
  const site: Site = { origin: o.site, token, headers: signIn ? { "cf-access-jwt-assertion": signIn } : {}, ai: o.ai, minutes: o.minutes, pictures: o.pictures ? visits : null };
  const run = runName(), began = Date.now();
  console.log(`${problems.length} problems, ${Math.min(o.atOnce, problems.length)} at once, the AI ${o.ai ? "on" : "off"}, as ${run}`);
  const solvers = Math.min(o.atOnce, problems.length);
  const woken = solvers > 1 ? await wakeSolvers(() => askForSolvers(site, run, solvers), solvers) : null;
  if (woken) console.log(`${woken.free} of ${woken.wanted} solvers awake and free after ${Math.round(woken.seconds)} s`);
  const browser = await chromium.launch({ channel: process.env.BROWSER_CHANNEL || undefined, executablePath: process.env.BROWSER_PATH || undefined, args: ["--disable-3d-apis", "--disable-dev-shm-usage"] });
  let done = 0;
  const results = await atOnce(problems, o.atOnce, async (problem, i) => {
    const seen = await visit(browser, site, problem, personOf(run, i)), judged = judge(problem, seen);
    writeFileSync(join(visits, `${problem.id}.json`), JSON.stringify(seen, null, 1));
    console.log(`${++done} of ${problems.length} done after ${Math.round((Date.now() - began) / 1000)} s: ${judged.mark}${judged.step ? `, ${judged.step}` : ""}`);
    return judged;
  });
  await browser.close();
  const seconds = (Date.now() - began) / 1000;
  const summary = summaryOf(results, seconds);
  // a rerun of the misses keeps the marks of those it did not ask, so the next rerun knows them too
  const kept = before ? before.filter((b) => all.some((p) => p.id === b.id) && !results.some((r) => r.id === b.id)) : [];
  writeFileSync(join(o.out, "results.json"), JSON.stringify({ run, site: o.site, ai: o.ai, summary, woken, faults: faultsOf(results), results: [...kept, ...results] }, null, 1));
  const list = faultList(`Problems solved at once, ${new Date(began).toISOString().slice(0, 16).replace("T", " ")} UTC`, results, seconds, woken);
  writeFileSync(join(o.out, "faults.md"), list);
  console.log(`\n${list}`); // the list is the run's result, so it stands in the log too: not every reader can open a run's files
  console.log(JSON.stringify({ ...summary, woken }));
  if (results.every((r) => r.mark === "crashed" && r.step === "opening the page")) throw new Error("no problem reached the site, so nothing was tried");
}

if (process.argv[1]?.replace(/\\/g, "/").endsWith("scripts/batch/run.ts")) {
  main().catch((error: unknown) => { console.error(error instanceof Error ? error.message : String(error)); process.exit(1); });
}
