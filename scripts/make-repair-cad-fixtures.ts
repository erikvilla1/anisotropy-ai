/** Writes tests/fixtures/cad/repair.json, the repair's CAD page tests' answers of the repair's shape routes (ADR-0151, ADR-0157), from a
 * running API on 127.0.0.1:8000: the shape of the page's two examples (the flush one, and the flush one made a patch bonded on top as the
 * page's Template step makes it), each change the tests make, and the shape of each repair a change leaves. Run from the repository root,
 * with the API running:
 *
 *     npx tsx scripts/make-repair-cad-fixtures.ts
 */
import { writeFileSync } from "node:fs";
import { EXAMPLE_REPAIR, withKind, type RepairDescription } from "../lib/repair";

const API = "http://127.0.0.1:8000";
const headers = { "Content-Type": "application/json", "X-Anisotropy-Actor": "studio" };

async function post(path: string, body: unknown): Promise<Record<string, unknown>> {
  const answer = await fetch(`${API}${path}`, { method: "POST", headers, body: JSON.stringify(body) });
  if (!answer.ok) throw new Error(`${path}: ${answer.status} ${await answer.text()}`);
  return (await answer.json()) as Record<string, unknown>;
}

const flush = EXAMPLE_REPAIR;
const external = withKind(EXAMPLE_REPAIR, "external");
// steps of their own lengths, widest first, under cover plies of a sheet of their own (ADR-0131 amendment 3): read after the changes' repairs
const steps = flush.steps as RepairDescription, cover = flush.cover as RepairDescription;
const ledged: RepairDescription = { ...flush, steps: { ...steps, length: [15, 11, 13] },
  cover: { ...cover, name: "Typed sheet", E1: 70000, E2: 70000, G12: 27000, nu12: 0.3, ply_thickness: 0.1 } };
const cases: { name: string; repair: RepairDescription; changes: unknown[] }[] = [
  { name: "panel-longer", repair: flush, changes: [{ action: "set", size: "panel_length", value: 400 }] },
  { name: "two-steps", repair: flush, changes: [{ action: "add_steps", count: 2 }] },
  { name: "thick-bondline", repair: flush, changes: [{ action: "set", size: "bondline", value: 0.2, unit: "mm" }] },
  { name: "strip", repair: external, changes: [{ action: "feature", feature: "strip", on: true }] },
  { name: "flush-strip", repair: flush, changes: [{ action: "feature", feature: "strip", on: true }] },
  { name: "hole-dragged", repair: flush, changes: [{ action: "set", size: "damage", value: 30 }] },
  { name: "steps-slid", repair: flush, changes: [{ action: "set", size: "step_length", value: 16 }] },
  { name: "steps-slid-on", repair: flush, changes: [{ action: "set", size: "step_length", value: 18.5 }] },
];

async function main() {
  const reads: { repair: RepairDescription; shape: Record<string, unknown> }[] = [];
  for (const repair of [flush, external]) reads.push({ repair, shape: await post("/v1/repairs/shape-map", { repair }) });
  const previews = [];
  for (const c of cases) {
    const answer = await post("/v1/repairs/shape-changes", { repair: c.repair, changes: c.changes });
    previews.push({ ...c, answer });
    if (answer.ok) reads.push({ repair: answer.repair as RepairDescription, shape: await post("/v1/repairs/shape-map", { repair: answer.repair }) });
    console.log(c.name, answer.ok, (answer.judged as { state: string }).state, answer.done);
  }
  reads.push({ repair: ledged, shape: await post("/v1/repairs/shape-map", { repair: ledged }) });
  writeFileSync("tests/fixtures/cad/repair.json", `${JSON.stringify({
    about: "Answers of the API (ADR-0151) for the repair's CAD page tests (ADR-0157): the shape of each repair the tests hold, and each change they make; "
      + "written by scripts/make-repair-cad-fixtures.ts from a running API; write them again when the API's answers change",
    reads, previews,
  }, null, 1)}\n`);
}

void main();
