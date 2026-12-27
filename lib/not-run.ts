/** What the setup on the page says that the result shown was not solved with (ADR-0099 amendment 25). An answer is read from the stored
 * result alone; where the setup was changed since and the change was not run, was refused or could not be worked, the answer says so in
 * one line (`notRunLine`), so nobody reads it as the changed coupon's. Pure: it compares rows and computes no result. */
import { alike, LENGTH_MM, same } from "./named-case";
import { solvedCase } from "./other-case";
import { unitOf } from "./asked-level";
import type { Fields } from "./studio-api";
import { libraryOptions, unitLabels, unitsOf, type StudioForm, type StudioValues } from "./studio-form";

/** The rows that record who, when and what it is called: no change of them changes a result. */
const RECORD = new Set(["form_version", "input", "filled_by", "date", "notes", "material_code", "layup_code", "size_from", "team_model", "test_data", "own_source",
  "name_part", "name_instance", "name_material", "name_layup", "name_section"]);
const SIZE: Record<string, string> = { width: "a width", length: "a length", hole_diameter: "a hole", tab_length: "a tab length", span: "a span", ply_thickness: "a ply thickness", element_size: "an element size" };
const OTHER = "a change made since";

const pliesOf = (rows: StudioForm | StudioValues): number[] => {
  const plies: number[] = [];
  for (let n = 1; rows[`ply_${n}`] !== undefined; n++) { const angle = rows[`ply_${n}`]; if (String(angle).trim()) plies.push(Number(angle)); }
  return rows.symmetric === "yes" ? [...plies, ...[...plies].reverse()] : plies;
};
const libraryName = (id: string | undefined): string | null => (id?.trim() ? libraryOptions.find((m) => m.id === id.trim())?.name ?? id : null);
const plain = (name: string): string => name.toLowerCase().replace(/[^a-z0-9]/g, "");

/** The rows of a setup that differ from the ones a result was solved with, where the page still holds those (`ran`, as `liveKey` wrote them). */
export function changedRows(now: StudioValues, ran: string): string[] {
  const before = JSON.parse(ran) as StudioValues;
  return [...new Set([...Object.keys(now), ...Object.keys(before)])].filter((key) => !RECORD.has(key) && JSON.stringify(now[key]) !== JSON.stringify(before[key]));
}

/** The rows the setup states that the result says otherwise, where the page no longer holds the rows it was solved with, as after a reload:
 * the sizes, plies, material and load the result itself names. The element size is left out: a run refines its mesh. */
function differingRows(form: StudioForm, fields: Fields): string[] {
  const held = solvedCase(fields)!, own = LENGTH_MM[held.unit ?? "mm"] ?? 1, typed = LENGTH_MM[unitLabels(unitsOf(form)).length] ?? 1;
  const stated = (key: string): number | null => (form[key]?.trim() && Number.isFinite(Number(form[key])) ? Number(form[key]) : null);
  const plate = fields.coupon.kind === "plate";
  const sizes = ["width", "length", "hole_diameter", "span", "tab_length", "ply_thickness"].filter((key) => {
    const value = stated(key), has = held.sizes[key];
    if (key === "hole_diameter" && held.noHole) return !!value;
    return value !== null && has !== undefined && !same(value * typed, has * own);
  });
  const plies = pliesOf(form), library = libraryName(form.library), out = [...sizes];
  if (plies.length && held.angles.length > 1 && !alike(plies, held.angles)) out.push("ply_1");
  if (library && held.material && plain(library) !== plain(held.material)) out.push("library");
  const value = stated("value"), label = unitLabels(unitsOf(form)), unit = unitOf(form.control === "force" ? label.force : label.length);
  if (!plate && value !== null && unit && (form.control === "force" || form.control === "displacement")) {
    const loads = held.loads.filter((l) => l.dimension === unit[1]);
    if (loads.length && !loads.some((l) => same(l.base, Math.abs(value) * unit[2]))) out.push("value");
  }
  return out;
}

/** What the setup says that the result shown was not solved with, each in words; none where the setup is the one solved. `ran`: the rows it
 * was solved with, where the page holds them. */
export function notRun(form: StudioForm, now: StudioValues, fields: Fields, ran: string | null): string[] {
  const held = solvedCase(fields)!, own = LENGTH_MM[held.unit ?? "mm"] ?? 1, typed = LENGTH_MM[unitLabels(unitsOf(form)).length] ?? 1;
  // a size put back as the result has it, or stated where the package had chosen the same, is no change
  const asSolved = (key: string): boolean => held.sizes[key] !== undefined && !!form[key]?.trim() && same(Number(form[key]) * typed, held.sizes[key] * own);
  const rows = ran !== null ? changedRows(now, ran).filter((key) => !asSolved(key)) : differingRows(form, fields);
  // a hole typed on a test that takes none is on the page and in no run of it
  if (Number(form.hole_diameter) > 0 && now.hole_diameter === undefined && !rows.includes("hole_diameter") && held.noHole) rows.push("hole_diameter");
  const labels = unitLabels(unitsOf(form)), length = labels.length, value = (key: string): string => (form[key] ?? "").trim();
  const words = new Set<string>();
  for (const key of rows) {
    if (key === "hole_diameter" && !value(key)) words.add("no hole");
    else if (SIZE[key] && value(key)) words.add(`${SIZE[key]} of ${value(key)} ${length}`);
    else if (/^ply_\d+$|^symmetric$/.test(key) && pliesOf(form).length) words.add(`the layup [${pliesOf(form).join("/")}]`);
    else if (key === "library" && libraryName(form.library)) words.add(libraryName(form.library)!);
    else if (key === "value" && value(key) && form.control) words.add(form.control === "force" ? `a load of ${value(key)} ${labels.force}` : `a displacement of ${value(key)} ${length}`);
    else if (key === "test" && value(key)) { if (rows.length === 1) words.add(value(key)); }
    else words.add(OTHER); // a change with no words of its own here is never left out
  }
  return [...words];
}
