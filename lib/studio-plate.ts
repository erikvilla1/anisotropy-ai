/**
 * A plate's supports, loads and regions in the studio (ADR-0054): the lists the engineer builds by clicking regions on the model or by typing,
 * kept as the values object the API checks (`intake.plate_lists`). The region names are the package's: the four edges, the hole's ring when
 * there is a hole, the whole face, the tabs when there are tabs, and the boxes the engineer draws. Nothing here judges a value beyond its
 * shape: `intake.check_form` and the spec refuse by name, through the setup check.
 */
import { formDefinition, unitLabels, unitsOf, type StudioForm } from "./studio-form";

export type PlateSupport = { region: string; dofs: number[]; value: string };
type PlateForce = { region: string; kind: "force"; dof: number; total: string };
/** How a pressure is spread over its area (ADR-0054 amendment 2): uniform, or a double half-sine with the value at the area's middle. A
 * uniform pressure carries no `distribution`, so the lists of every plate made before keep their shape. */
export type PressureDistribution = "uniform" | "sine";
export const DISTRIBUTIONS: PressureDistribution[] = ["uniform", "sine"];
type PlatePressure = { region: string; kind: "pressure"; pressure: string; distribution?: PressureDistribution };
export type PlateLoad = PlateForce | PlatePressure;
export type PlateRegion = { name: string; x0: string; x1: string; y0: string; y1: string };
export type PlateLists = { supports: PlateSupport[]; loads: PlateLoad[]; regions: PlateRegion[] };

export const PLATE_TEST = formDefinition.plate?.test ?? "plate";
export const DOF_WORDS: Record<number, string> = Object.fromEntries(Object.entries(formDefinition.plate?.dofs ?? {}).map(([k, v]) => [Number(k), v]));
const EDGES: string[] = formDefinition.plate?.edges ?? ["Edge-Bottom", "Edge-Top", "Edge-Left", "Edge-Right"];
const AREAS: string[] = formDefinition.plate?.areas ?? ["Face"];
const NUMBER = /^[+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?$/i;

export function emptyPlate(): PlateLists {
  return { supports: [], loads: [], regions: [] };
}

/** The regions a plate's supports and loads may name, from what the form states and the boxes drawn: edges first, then areas. */
export function regionOptions(form: StudioForm, lists: PlateLists): { name: string; kind: "edge" | "area" }[] {
  const hole = (form.hole_diameter ?? "").trim() !== "";
  const tabs = Number(form.tab_length) > 0;
  const edges = [...EDGES, ...(hole ? formDefinition.plate?.with_hole ?? ["Hole"] : [])];
  const areas = [...AREAS, ...(tabs ? formDefinition.plate?.with_tabs ?? ["Tab-Bottom", "Tab-Top"] : []), ...lists.regions.map((r) => r.name).filter(Boolean)];
  return [...edges.map((name) => ({ name, kind: "edge" as const })), ...areas.map((name) => ({ name, kind: "area" as const }))];
}

const parse = (text: string): number | string => (NUMBER.test(text.trim()) ? Number(text) : text.trim());

/** The lists as the API takes them: numbers parsed, blank values left out so the check names the row. */
export function plateValues(lists: PlateLists): Record<string, unknown[]> {
  const supports = lists.supports.map((s) => ({ region: s.region, dofs: s.dofs, ...(s.value.trim() ? { value: parse(s.value) } : {}) }));
  const loads = lists.loads.map((l) => l.kind === "pressure" ? { region: l.region, pressure: parse(l.pressure), ...spread(l) } : { region: l.region, dof: l.dof, total: parse(l.total) });
  const regions = lists.regions.map((r) => ({ name: r.name.trim(), x0: parse(r.x0), x1: parse(r.x1), y0: parse(r.y0), y1: parse(r.y1) }));
  return { supports, loads, regions };
}

/** A pressure's distribution as the values and the lists write it: nothing for a uniform one. */
export function spread(load: { distribution?: unknown }): { distribution?: PressureDistribution } {
  const d = typeof load.distribution === "string" ? load.distribution.trim() : "";
  return d && d !== "uniform" && (DISTRIBUTIONS as string[]).includes(d) ? { distribution: d as PressureDistribution } : {};
}

/** The words of a sine pressure after its value, as the setup check and the API's setup tools write them. */
export const SINE_WORDS = " at its middle, falling as a double half-sine to nothing on its sides";

/** The lists read back from a coupon's values (`GET /v1/coupons/{name}/values`), as text rows. */
export function plateFromValues(values: Record<string, unknown>): PlateLists {
  const text = (v: unknown) => (v === null || v === undefined ? "" : String(v));
  const supports = Array.isArray(values.supports) ? (values.supports as Record<string, unknown>[]).map((s) => ({
    region: text(s.region), dofs: Array.isArray(s.dofs) ? (s.dofs as number[]).map(Number) : [], value: s.value ? text(s.value) : "" })) : [];
  const loads = Array.isArray(values.loads) ? (values.loads as Record<string, unknown>[]).map((l): PlateLoad => "pressure" in l
    ? { region: text(l.region), kind: "pressure", pressure: text(l.pressure), ...spread(l) }
    : { region: text(l.region), kind: "force", dof: Number(l.dof ?? 3), total: text(l.total) }) : [];
  const regions = Array.isArray(values.regions) ? (values.regions as Record<string, unknown>[]).map((r) => ({
    name: text(r.name), x0: text(r.x0), x1: text(r.x1), y0: text(r.y0), y1: text(r.y1) })) : [];
  return { supports, loads, regions };
}

/** The named regions an element touches, from the preview's sets: the areas that hold it, then the edges it has nodes on. */
export function regionsOfElement(element: number, quads: number[][], nodeSets: Record<string, number[]>, elementSets: Record<string, number[]>,
  options: { name: string; kind: "edge" | "area" }[]): { name: string; kind: "edge" | "area" }[] {
  const corners = new Set(quads[element] ?? []);
  const out: { name: string; kind: "edge" | "area" }[] = [];
  for (const option of options) {
    if (option.kind === "area") {
      const members = elementSets[option.name];
      const nodes = nodeSets[option.name];
      // the region holds the element, or (a box too small for a centroid) one of its corner nodes
      if (option.name === "Face" || (members && members.includes(element)) || (nodes && [...corners].some((n) => nodes.includes(n)))) out.push(option);
    } else {
      const members = nodeSets[option.name];
      if (members && [...corners].filter((n) => members.includes(n)).length >= 2) out.push(option);
    }
  }
  return out;
}

/** The plate's own regions, with no box the engineer drew: what a message may hold or load (ADR-0101). */
export const ownRegions = (form: StudioForm): { name: string; kind: "edge" | "area" }[] => regionOptions(form, emptyPlate());

/** The plate's own regions the clicked element belongs to, from the mesh shown (a preview's or a result's); none with nothing clicked. */
export function regionsHere(element: number | null, mesh: { quads: number[][]; node_sets: Record<string, number[]>; element_sets: Record<string, number[]> } | null,
  form: StudioForm): { name: string; kind: "edge" | "area" }[] {
  if (element === null || !mesh || element < 0 || element >= mesh.quads.length) return [];
  return regionsOfElement(element, mesh.quads, mesh.node_sets, mesh.element_sets, ownRegions(form));
}

/** The lists with one support added for a region: both in-plane directions and z, the usual start of a fixed edge. */
export function withSupport(lists: PlateLists, region: string): PlateLists {
  return { ...lists, supports: [...lists.supports, { region, dofs: [1, 2, 3], value: "" }] };
}

/** The lists with one load added for a region: a pressure on an area, a force along z on an edge, its value left for the engineer. */
export function withLoad(lists: PlateLists, region: string, kind: "edge" | "area"): PlateLists {
  const load: PlateLoad = kind === "area" ? { region, kind: "pressure", pressure: "" } : { region, kind: "force", dof: 3, total: "" };
  return { ...lists, loads: [...lists.loads, load] };
}

/** One sentence per entry, for the panel's summary and the tests. */
export function plateWords(lists: PlateLists): string[] {
  const dof = (d: number) => DOF_WORDS[d] ?? `dof ${d}`;
  return [
    ...lists.supports.map((s) => `${s.region} holds ${s.dofs.map(dof).join(", ")}${s.value.trim() ? ` at ${s.value.trim()}` : ""}`),
    ...lists.loads.map((l) => l.kind === "pressure" ? `${l.region} under a pressure of ${l.pressure.trim() || "?"} MPa${l.distribution === "sine" ? SINE_WORDS : ""}`
      : `${l.region} loaded by ${l.total.trim() || "?"} N along ${dof(l.dof)}`),
    ...lists.regions.map((r) => `box ${r.name.trim() || "?"}: x ${r.x0}..${r.x1}, y ${r.y0}..${r.y1} mm`),
  ];
}

/** What a plate's shape still waits for, in a sentence (ADR-0101 amendment 1): the plate is drawn to be clicked before it is held or loaded. */
export function shapeWords(shape: ("supports" | "loads")[]): string {
  const held = !shape.includes("supports"), loaded = !shape.includes("loads");
  if (!held && !loaded) return "Nothing is held or loaded yet. This is the plate's shape: it cannot be solved until it is held and loaded.";
  return held ? "No load yet. The plate cannot be solved until it is loaded." : "Nothing is held yet. The plate cannot be solved until it is held.";
}

/** Whether a message reads as an edit of a plate, not as a person's name (ADR-0101 amendment 1): it names an action on a region, a kind of
 * region, a load, or the place clicked. The assistant's open question "Who is running it?" takes a typed name, and on a plate "hold this
 * edge" must not become one. */
export function namesPlateEdit(text: string): boolean {
  return /\b(?:hold|held|fix|fixed|clamp|clamped|pin|pinned|support|supported|load|loaded|press|pressure|pull|push|force|tension|compression|edges?|face|hole|tabs?|here|this|that)\b/i.test(text);
}

/** Where a hold, a move or a load of a plate's region is put, said in the line of every one of them, so a message that meant a part of the
 * region reads that it was not (ADR-0101 amendment 20): ", on the whole left edge (350 mm)". As `on_whole` in the API's `setup_tools.py`. */
export function onWhole(region: string, form: StudioForm | null = null): string {
  const [what, side] = [region.split("-")[0], region.slice(region.indexOf("-") + 1).toLowerCase()];
  if (/^Edge-(?:Left|Right|Top|Bottom)$/.test(region)) {
    const length = (form?.[side === "left" || side === "right" ? "length" : "width"] ?? "").trim();
    return `, on the whole ${side} edge${form && length ? ` (${length} ${unitLabels(unitsOf(form)).length})` : ""}`;
  }
  if (what === "Tab") return `, on the whole ${side} tab`;
  return region === "Face" ? ", on the whole face" : region === "Hole" ? ", all around the hole" : ", on this box alone";
}
