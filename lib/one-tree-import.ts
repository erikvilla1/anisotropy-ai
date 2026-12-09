/**
 * A model brought in as a file (ADR-0105) read into the one tree (ADR-0206 amendment 5): every line the imported model's tabs show
 * (`importedLines` and the tabs' own lists, ADR-0111 amendment 1) is a row from the file, in the reader's own words. Nothing is computed
 * here (ADR-0001).
 */
import { appliedOf } from "./applied";
import { importedLines } from "./model-tree";
import { formatNumber } from "./number-format";
import { groupsOf, modelRow as row, type OneTree, type TreeGroupId, type TreeRow } from "./one-tree";
import type { ImportedModel } from "./studio-api";
import { unitWords } from "./studio-form";

const count = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
const printed = (value: number) => formatNumber(value, { zeros: false });

/** The imported model as the one tree; no group while the file is not read. What the file holds and was left out is listed under Record. */
export function importTree(model: ImportedModel): OneTree {
  const reading = model.reading;
  if (!reading) return { groups: [], needed: model.problem ? [model.problem.message] : [] };
  const lines = importedLines(reading);
  const length = reading.unit_labels.length ?? "";
  const applied = model.preview ? appliedOf(model.preview) : null;
  const found: Partial<Record<TreeGroupId, TreeRow[]>> = {
    geometry: [row("parts", "Parts and instances", lines.geometry, "file"),
      row("sets", "Sets", `${count(reading.node_sets, "node set")}, ${count(reading.element_sets, "element set")}`, "file")],
    materials: reading.materials.map((m, i) => row(`M${i + 1}`, m.name,
      `${m.kind === "lamina" ? "A ply material" : m.kind ?? "Stated"}${m.kind === "lamina" && !m.strengths ? " (no strengths)" : ""}`, "file", null, true)),
    layups: reading.sections.length
      ? reading.sections.map((s, i) => row(`R${i + 1}`, reading.layup && reading.sections.length === 1 ? reading.layup : s.element_set,
        `${printed(s.thickness)} ${length} thick, ${count(s.plies, "ply", "plies")} of ${s.materials.join(", ")}${s.rotation_deg ? `, turned ${printed(s.rotation_deg)}°` : ""}`, "file", null, true))
      : [],
    supports: [...(applied?.conditions ?? []).map((c, i) => row(`S${i + 1}`, c.set, c.words, "file", null, true)),
      row("boundaries", "In the file", lines.conditions, "file")],
    loads: [...(applied?.loads ?? []).map((l, i) => row(`L${i + 1}`, l.set, l.words, "file", null, true)),
      row("loads", "In the file", lines.loads, "file")],
    analysis: [row("step", reading.step ?? "No step named", lines.step, "file")],
    mesh: [row("mesh", "Elements and nodes", lines.mesh, "file",
      Object.entries(reading.element_types).map(([type, n]) => `${n} ${type}`).join(", ") || null)],
    record: [row("file", "File", model.name, "file"), row("units", "Units the file is written in", unitWords(model.units), "said"),
      ...(reading.skipped.length ? [row("skipped", "Left out", count(reading.skipped.length, "keyword"), "rule", reading.skipped.join(", "))] : [])],
  };
  return { groups: groupsOf(found), needed: model.state === "read" && model.problem ? [model.problem.message] : [] };
}
