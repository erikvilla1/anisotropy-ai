/** How long the live site takes to follow a plate with a hole to failure (ADR-0241 amendment 3): two made-up plates, one after the other,
 * each sent as its page sends it, a STEP file, its map and a ready setup. No page is opened and no model is asked. Only times, sizes and the
 * answer's own words are printed: the log of a public repository is public.
 *
 *   npx tsx scripts/batch/plate-times.ts [--site https://anisotropy.dev]
 */
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { tokenHeaders } from "../site-check/session";
import { MODELS_OFF } from "../site-check/routes";
import { personOf, runName } from "./run";
import { BATCH_HEADER } from "./visit";

const MATERIAL = "im7-8552", PLY_MM = 0.131, EVERY_MS = 5000, AT_MOST_MS = 20 * 60_000;
type Plate = { name: string; file: string; angles: number[]; force: number };
/** Both as timed on two processors of another machine on 2026-12-28 (ADR-0205 amendment 13). */
export const PLATES: Plate[] = [
  { name: "pressed, [0/90]4s, 150 x 100 mm, hole 25 mm", file: "pressed-150x100-hole-25.step", angles: [0, 90, 0, 90, 0, 90, 0, 90, 90, 0, 90, 0, 90, 0, 90, 0], force: -20960 },
  { name: "pulled, [0]8, 200 x 50 mm, hole 10 mm", file: "pulled-200x50-hole-10.step", angles: Array<number>(8).fill(0), force: 5240 },
];

type Edge = { id: string; centre_mm: number[] };
type Map = { walls: { id: string; edges: Edge[] }[] };

/** The plate's setup on its map: held along the short edge at the least x, loaded along the one at the most, followed to failure. */
export function setupOf(map: Map, plate: Pick<Plate, "angles" | "force">): Record<string, unknown> {
  const wall = map.walls[0], along = [...wall.edges].sort((a, b) => a.centre_mm[0] - b.centre_mm[0]);
  const on = (edge: Edge) => [{ wall: wall.id, edge: edge.id }];
  return {
    schema: "anisotropy.part-setup.v1", analysis: "progressive", law: "crack band",
    regions: [{ id: "R1", walls: [wall.id], zero_degrees: [1, 0, 0], plies: plate.angles.map((angle_degrees) => ({ material: MATERIAL, angle_degrees, thickness_mm: PLY_MM })) }],
    supports: [{ id: "S1", on: on(along[0]), holds: "held", freedoms: ["x", "y", "z", "rx", "ry", "rz"] }],
    loads: [{ id: "L1", is: "edge force", on: on(along[along.length - 1]), force_N: [plate.force, 0, 0] }],
  };
}

type Job = { job_id: string; state: string; message?: string | null; problem?: string | null;
  result?: { progressive?: { elements_along_fibres?: boolean; not_along_fibres_because?: string | null; ultimate_factor?: number | null; may_read_high_measured_percent?: number | null } } | null };

/** One line of the log: how long the plate waited and ran, and whether its elements stayed along the fibres. */
export function lineOf(name: string, job: Job, waited: number, ran: number): string {
  const found = job.result?.progressive;
  const said = job.state !== "done" || !found ? `${job.state}: ${job.problem ?? job.message ?? "no word why"}`
    : `${found.elements_along_fibres ? "new mesh" : `old mesh, since ${found.not_along_fibres_because ?? "no reason given"}`}; breaks at ${found.ultimate_factor} times its load; may read high by ${found.may_read_high_measured_percent} %`;
  return `${name}: waited ${Math.round(waited)} s, ran ${Math.round(ran)} s; ${said}`;
}

/** What every request carries: the sign-in, the made-up person, the word that no model is asked, and who sends it, which the API requires. */
export const headersOf = (token: Record<string, string>, person: string): Record<string, string> =>
  ({ "Content-Type": "application/json", "X-Anisotropy-Actor": "test", ...token, ...MODELS_OFF, [BATCH_HEADER]: person });

async function main(): Promise<void> {
  const at = process.argv.indexOf("--site"), site = at > 0 ? process.argv[at + 1] : "https://anisotropy.dev";
  const token = tokenHeaders(process.env.CF_ACCESS_CLIENT_ID, process.env.CF_ACCESS_CLIENT_SECRET);
  if (!Object.keys(token).length) throw new Error("no sign-in: set CF_ACCESS_CLIENT_ID and CF_ACCESS_CLIENT_SECRET");
  const run = runName();
  let missed = 0;
  for (const [i, plate] of PLATES.entries()) {
    const headers = headersOf(token, personOf(run, i));
    // only the path and the status of a refusal are said, never the request, whose headers are the sign-in
    const ask = async (path: string, body?: unknown): Promise<unknown> => {
      const answer = await fetch(`${site}/api/v1/${path}`, { method: body ? "POST" : "GET", headers, body: body ? JSON.stringify(body) : undefined, redirect: "manual", signal: AbortSignal.timeout(100_000) })
        .catch(() => { throw new Error(`${path.split("/")[0]} did not answer`); });
      if (!answer.ok) throw new Error(`${path.split("/")[0]} answered ${answer.status}`);
      return answer.json();
    };
    try {
      const file_base64 = readFileSync(join(dirname(fileURLToPath(import.meta.url)), "plates", plate.file)).toString("base64");
      const { map: part_map } = (await ask("part-maps", { file_base64 })) as { map?: Map };
      if (!part_map) throw new Error("the site did not read the plate's file");
      const asked = Date.now();
      let job = (await ask("part-solves", { file_base64, part_map, setup: setupOf(part_map, plate) })) as Job, taken: number | null = null;
      while (["queued", "running"].includes(job.state)) {
        if (Date.now() - asked > AT_MOST_MS) throw new Error("no answer in 20 minutes");
        await new Promise((done) => setTimeout(done, EVERY_MS));
        job = (await ask(`part-solves/${encodeURIComponent(job.job_id)}`)) as Job;
        if (job.state !== "queued") taken ??= Date.now();
      }
      const from = taken ?? asked;
      if (job.state !== "done") missed += 1;
      console.log(lineOf(plate.name, job, (from - asked) / 1000, (Date.now() - from) / 1000));
    } catch (error) {
      missed += 1;
      console.log(`${plate.name}: ${error instanceof Error ? error.message : "failed"}`);
    }
  }
  if (missed) process.exitCode = 1;
}

if (process.argv[1]?.replace(/\\/g, "/").endsWith("scripts/batch/plate-times.ts")) {
  main().catch((error: unknown) => { console.error(error instanceof Error ? error.message : String(error)); process.exit(1); });
}
