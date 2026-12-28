/**
 * The one model tree (ADR-0206 amendment 4): a model listed as groups of rows, whatever kind of problem it is. A group is there only
 * when the model holds something of it, every row says where its value came from, a change an agent proposes and nobody approved yet is
 * a row of its own (drawn dashed), and what a solve still needs is listed in words. `partTree` reads a part's map, setup and check into
 * it; a reader for each other record follows. Nothing here computes a result (ADR-0001). Pure, so `tests/one-tree.test.ts` holds it.
 */
import { inchesFirst } from "./part-inches";
import { setupRows, wallList } from "./part-page";
import { REBUILT_WITHIN_MM, rebuiltAxes } from "./rebuilt-part";
import type { PartCheck, PartMap, PartSetup, Plan, PlanStep } from "./studio-api";
import { limitWords, type SizeLimits } from "./size-limits";

/** Where a row's value came from: the engineer's own words, the file brought, an agent's proposal, or a written rule of ours. */
export type RowSource = "said" | "file" | "agent" | "rule";
export const SOURCE_WORDS: Record<RowSource, string> = { said: "you said", file: "from the file", agent: "agent", rule: "our rule" };

/** The groups, in the order a model is built and read: solver-neutral, the same for every kind of problem. */
export const TREE_GROUPS = ["geometry", "design", "damage", "materials", "layups", "connections", "supports", "loads", "reads", "analysis", "mesh", "record"] as const;
export type TreeGroupId = (typeof TREE_GROUPS)[number];
export const GROUP_TITLES: Record<TreeGroupId, string> = { geometry: "Geometry", design: "Design", damage: "Damage", materials: "Materials", layups: "Layups", connections: "Connections",
  supports: "Supports",
  loads: "Loads", reads: "Points read", analysis: "Analysis", mesh: "Mesh", record: "Record" };

export type TreeRow = {
  /** the model's own id of the thing (W1, R1, S1), or a name of ours for a row the model does not number */
  id: string;
  /** shown before the label when the model numbers the thing */
  numbered: boolean;
  label: string; value: string; detail: string | null;
  source: RowSource;
  /** the engineer's words the value was read from, when it was */
  quote: string | null;
  /** true while an agent proposes it and nobody approved it: not part of the model yet */
  proposed: boolean;
};
export type TreeGroup = { id: TreeGroupId; title: string; caption: string | null; says: string | null; rows: TreeRow[] };
export type OneTree = { groups: TreeGroup[]; needed: string[] };

/** The groups that hold a row, in the one order: what every reader ends with. */
export function groupsOf(found: Partial<Record<TreeGroupId, TreeRow[]>>, about: Partial<Record<TreeGroupId, { caption?: string | null; says?: string | null }>> = {}): TreeGroup[] {
  return TREE_GROUPS.filter((id) => found[id]?.length)
    .map((id) => ({ id, title: GROUP_TITLES[id], caption: about[id]?.caption ?? null, says: about[id]?.says ?? null, rows: found[id]! }));
}

/** A row of the model as it stands (not proposed), with no words quoted. */
export const modelRow = (id: string, label: string, value: string, source: RowSource, detail: string | null = null, numbered = false): TreeRow =>
  ({ id, numbered, label, value, detail, source, quote: null, proposed: false });

/** A description written as tables of values (a wing's, a repair's), and every value it holds by its path ("steps.count",
 * "skin.zones.0.start"), in the description's order: a table inside a table or a list is walked, a list of plain values is one value. */
export type Described = string | number | boolean | Described[] | { [key: string]: Described };
const isTableValue = (value: Described | undefined): value is { [key: string]: Described } => typeof value === "object" && value !== null && !Array.isArray(value);
export function leavesOf(table: { [key: string]: Described }, under = ""): [string, Described][] {
  return Object.entries(table).flatMap(([key, value]): [string, Described][] => {
    const path = under ? `${under}.${key}` : key;
    if (isTableValue(value)) return leavesOf(value, path);
    if (Array.isArray(value) && value.some(isTableValue)) return value.flatMap((entry, i) => (isTableValue(entry) ? leavesOf(entry, `${path}.${i}`) : [[`${path}.${i}`, entry] as [string, Described]]));
    return value === undefined ? [] : [[path, value]];
  });
}

/** Where each thing of the setup came from, by its id (R1, S1, L1, P1, M1, `criterion`). */
export type Sources = Record<string, { source: RowSource; quote: string | null }>;

const GROUP_OF_ACTION: Record<string, TreeGroupId> = { material: "materials", layup: "layups", bond: "connections", hold: "supports", free: "supports", force: "loads",
  "point force": "loads", moment: "loads", pressure: "loads", acceleration: "loads", unload: "loads", probe: "reads", criterion: "analysis" };

type Effect = { made: string[]; changed: string[] };
function effectOf(step: PlanStep): Effect {
  const effect = (step.change as { effect?: { made?: unknown; changed?: unknown } } | null)?.effect;
  const ids = (v: unknown): string[] => (Array.isArray(v) ? v.filter((x): x is string => typeof x === "string") : []);
  return { made: ids(effect?.made), changed: ids(effect?.changed) };
}

/** A step's source: the engineer's words when the step quotes them, else the agent that wrote it. */
const stepSource = (step: PlanStep): { source: RowSource; quote: string | null } => (step.quote ? { source: "said", quote: step.quote } : { source: "agent", quote: null });

/** Two sentences that set one thing, in order: written so that “…” round it reads “the first”, then “the second”. */
const thenWords = (before: Sources[string] | undefined, now: Sources[string]): Sources[string] => {
  if (before?.source !== "said" || !before.quote || !now.quote) return now;
  return before.quote.endsWith(now.quote) ? before : { source: "said", quote: `${before.quote}”, then “${now.quote}` }; // one sentence can take two steps
};

/** The sources once a plan is approved: each thing a step made takes the step's source; a thing a step only took walls or edges from
 * keeps its own; a layup whose plies or material a later sentence changed has that sentence after the one that made it. Things no longer in the setup are dropped by `partTree`, which lists the setup alone. */
export function sourcesAfter(before: Sources, plan: Plan): Sources {
  const after = { ...before };
  for (const step of plan.steps) {
    if (!step.change) continue;
    const from = stepSource(step);
    for (const id of effectOf(step).made) after[id] = from;
    if (step.change.action === "add_plies" || step.change.action === "change_material") for (const id of effectOf(step).changed) after[id] = thenWords(after[id], from);
    if (step.change.action === "criterion") after.criterion = from;
  }
  return after;
}

/** The sources once a layup an agent designed is taken: every region is the agent's. */
export function sourcesDesigned(before: Sources, setup: PartSetup): Sources {
  const after = { ...before };
  for (const region of setup.regions) after[region.id] = { source: "agent", quote: null };
  return after;
}

/** The rows the plans still waiting for an approval would add, by group: one a step that changes the model, in the plan's own line. */
export function proposedRows(plans: readonly Plan[]): Partial<Record<TreeGroupId, TreeRow[]>> {
  const rows: Partial<Record<TreeGroupId, TreeRow[]>> = {};
  for (const plan of plans) {
    if (plan.state !== "proposed") continue;
    for (const step of plan.steps) {
      const group = typeof step.change?.action === "string" ? GROUP_OF_ACTION[step.change.action] : undefined;
      if (!group) continue;
      const made = effectOf(step).made;
      (rows[group] ??= []).push({ id: made.length ? made.join(", ") : `step ${step.n}`, numbered: made.length > 0, label: "Proposed", value: step.line, detail: null,
        ...stepSource(step), proposed: true });
    }
  }
  return rows;
}

export type PartModel = {
  map: PartMap; setup: PartSetup; check: PartCheck | null;
  /** the file's name as the page shows it, and whether the part was drawn from the engineer's words (ADR-0206) and not brought */
  fileName: string | null; drawn: boolean;
  sources: Sources; proposals: readonly Plan[];
  /** the library design the part is (ADR-0215), with its named sizes as this part has them; `proposed` while nobody accepted it */
  design?: TreeDesign | null;
  /** damage stated on a wall and the patch solved for it (ADR-0237), and the damage a plan still waiting proposes */
  damage?: readonly TreeRow[];
  /** whether the engineer writes in inches, so the part's own line says them first (ADR-0237 amendment 8) */
  inches?: boolean;
};
/** A library design on a model, as the tree lists it: its name, each named size with what it is and whether the file's shape gave
 * its value, and whether it still waits for the engineer's word. */
export type TreeDesign = {
  name: string; proposed: boolean; sizes: readonly { name: string; role: string; value: number; unit: string; measured: boolean }[];
  /** `file`: no design of the library, the part rebuilt from its own file as named sizes (ADR-0226); the library's otherwise */
  from?: "library" | "file"; notes?: readonly string[];
  /** what the engineer lets change of the sizes (ADR-0224 amendment 1), on the model's own design; null or absent until they say */
  limits?: SizeLimits | null;
};

/** The library design a part is, in a sentence or two (ADR-0215): proposed, with how many of its named sizes the file's shape gave;
 * or the part's own, with what a sentence can do with it. */
export function designWords(design: TreeDesign): string {
  if (design.from === "file") {
    // the part rebuilt from the engineer's own file (ADR-0226): every size is read off it, and its drawing was checked against it
    const all = design.sizes.length;
    const notes = (design.notes ?? []).map((note) => ` ${note}`).join("");
    // taken, the part moves onto that drawing, laid in the description's own axes, what was set up on the file going with it (amendment 1)
    return design.proposed
      ? `No design of the library is this part, so the CAD agent rebuilt it from your file as ${all} named size${all === 1 ? "" : "s"} and drew it again: the drawing is your part to within ${REBUILT_WITHIN_MM} mm.${notes} Use them and the part is that drawing from here on, in its own axes: ${rebuiltAxes(design.sizes.map((size) => size.name))}.`
      : `This part is your file, rebuilt as ${all} named size${all === 1 ? "" : "s"}. Name a size and its new value to change it: the part is drawn again, and what you set up on it is carried over or said where it cannot be.`;
  }
  if (!design.proposed) {
    return `This part is the library's ${design.name}. Name a size and its new value to change it: the part is drawn again and what you set up on it is carried over.`;
  }
  const all = design.sizes.length, read = design.sizes.filter((size) => size.measured).length, rest = all - read;
  const sizes = read === all ? (all === 1 ? "Its one named size is read off your file" : `All ${all} of its named sizes are read off your file`)
    : read === 0 ? "None of its named sizes could be read off your file: they are proposed as the design has them"
    : `${read} of its ${all} named sizes ${read === 1 ? "is" : "are"} read off your file; the other ${rest === 1 ? "is proposed as the design has it" : `${rest} are proposed as the design has them`}`;
  return `It reads as the library's ${design.name}. ${sizes}.`;
}

const SIZE_UNITS: Record<string, string> = { mm: " mm", degrees: "°", count: "", percent: " %" };
/** A named size's value as the tree says it: at most four decimals, no trailing zeros, with its unit. */
export const sizeWords = (value: number, unit: string): string => `${Number(value.toFixed(4))}${SIZE_UNITS[unit] ?? ` ${unit}`}`;

/** Where each named size of a design came from as a model keeps it, by the size's own name: read off the file's shape, or the
 * design's own value, the agent's to state. */
export function sizeSources(design: Pick<TreeDesign, "sizes">): Sources {
  return Object.fromEntries(design.sizes.map((size) => [size.name, { source: size.measured ? "file" as const : "agent" as const, quote: null }]));
}

/** The rows of a model's library design: the design by its name, then each named size, by what it is. Proposed, a size says what
 * the file's shape gave; the model's own, where the model's sources say it came from (the engineer's words, the file, the agent),
 * and a size that is the agent's stays drawn as a proposal. */
export function designRows(design: TreeDesign | null | undefined, sources: Sources = {}): TreeRow[] {
  if (!design) return [];
  const proposed = design.proposed;
  const offered = sizeSources(design);
  return [
    { id: "design", numbered: false, label: "This part is", value: design.name, detail: null, source: "agent", quote: null, proposed },
    ...design.sizes.map((size): TreeRow => ({ id: size.name, numbered: false, label: capital(size.role), value: sizeWords(size.value, size.unit),
      detail: proposed ? null : limitWords(design.limits?.[size.name], size.unit),
      // a rebuilt part's sizes are the agent's finding until the engineer takes them (ADR-0226); taken, they are the file's
      ...(proposed ? (design.from === "file" ? { source: "agent" as const, quote: null } : offered[size.name]) : sources[size.name] ?? { source: "agent" as const, quote: null }),
      // a size nobody gave and no file shows is the design's own value: it stays a proposal on the model (ADR-0215)
      proposed: proposed || (sources[size.name]?.source ?? "agent") === "agent" })),
  ];
}

const capital = (text: string): string => text.charAt(0).toUpperCase() + text.slice(1);
const NONE_STATED = " (none stated)";

/** What a solve still needs: the check's own problems once a check ran, else what the setup plainly lacks. */
function needed(model: PartModel): string[] {
  const { map, setup, check } = model;
  if (check && check.state !== "ready" && check.problems.length) return check.problems.map((p) => p.says);
  if (check?.state === "ready") return [];
  const out: string[] = [];
  const laid = new Set(setup.regions.flatMap((r) => r.walls));
  const bare = map.walls.map((w) => w.id).filter((id) => !laid.has(id));
  if (bare.length) out.push(bare.length === map.walls.length ? "A layup on the walls" : `A layup on ${wallList(bare)}`);
  if (!setup.supports.length) out.push("A support");
  if (!setup.loads.length) out.push("A load");
  return out;
}

/** Walls bonded face to face (the setup's `connections`, ADR-0204) as rows: the wall bonded to and the wall bonded on it, and the
 * adhesive between them in its own values, or that none is stated. An entry that is not a bond of two walls is left out. */
export function bondRows(setup: PartSetup): Pick<TreeRow, "id" | "numbered" | "label" | "value" | "detail">[] {
  const listed = Array.isArray(setup.connections) ? setup.connections : [];
  const rows: Pick<TreeRow, "id" | "numbered" | "label" | "value" | "detail">[] = [];
  for (const entry of listed) {
    if (typeof entry !== "object" || entry === null) continue;
    const { id, walls, adhesive, name } = entry as { id?: unknown; walls?: unknown; adhesive?: unknown; name?: unknown };
    if (typeof id !== "string" || !Array.isArray(walls) || walls.length !== 2 || !walls.every((w) => typeof w === "string")) continue;
    const glue = typeof adhesive === "object" && adhesive !== null ? adhesive as { name?: unknown; thickness_mm?: unknown; shear_modulus_mpa?: unknown } : null;
    const number = (v: unknown): string | null => (typeof v === "number" && Number.isFinite(v) ? String(Number(v.toPrecision(6))) : null);
    const parts = glue ? [typeof glue.name === "string" && glue.name.trim() ? glue.name.trim() : "adhesive",
      number(glue.thickness_mm) ? `${number(glue.thickness_mm)} mm thick` : null, number(glue.shear_modulus_mpa) ? `shear modulus ${number(glue.shear_modulus_mpa)} MPa` : null] : [];
    rows.push({ id, numbered: true, label: typeof name === "string" && name.trim() ? name.trim() : "Bonded", value: `${walls[1]} on ${walls[0]}`,
      detail: glue ? `Through ${parts.filter(Boolean).join(", ")}` : "No adhesive stated: the walls move as one" });
  }
  return rows;
}

/** A part's model as the one tree: the walls as the file was read (or as the part was drawn from the engineer's words), then what the
 * approved plans left, each with its source, then each change proposed and not approved. The words of a row are `setupRows`' own, so
 * every row of the tree before still appears. */
export function partTree(model: PartModel): OneTree {
  const { map, setup, check, sources, drawn } = model;
  const rows = setupRows(setup, check);
  const from = (id: string): Pick<TreeRow, "source" | "quote" | "proposed"> => ({ ...(sources[id] ?? { source: "agent" as const, quote: null }), proposed: false });
  const shape: RowSource = drawn ? "said" : "file";
  const stated = Boolean(setup.criterion);
  const ruled = !stated && Boolean(check?.criterion);
  const found: Record<TreeGroupId, TreeRow[]> = {
    geometry: map.walls.map((w) => ({ id: w.id, numbered: true, label: w.name ?? "", value: capital(w.role.is), detail: null, source: shape, quote: null, proposed: false })),
    design: designRows(model.design, sources), damage: [...(model.damage ?? [])],
    materials: rows.materials.map((m) => ({ id: m.id, numbered: true, label: m.name, value: m.constants, detail: null, ...from(m.id) })),
    layups: rows.regions.map((r) => ({ id: r.id, numbered: true, label: r.walls, value: r.layup, detail: r.detail, ...from(r.id) })),
    connections: bondRows(setup).map((b) => ({ ...b, ...from(b.id) })),
    supports: rows.supports.map((s) => ({ id: s.id, numbered: true, label: s.holds, value: s.on, detail: null, ...from(s.id) })),
    loads: rows.loads.map((l) => ({ id: l.id, numbered: true, label: l.is, value: l.on, detail: null, ...from(l.id) })),
    reads: rows.probes.map((p) => ({ id: p.id, numbered: true, label: "Point read", value: p.on, detail: null, ...from(p.id) })),
    analysis: stated || ruled ? [{ id: "criterion", numbered: false, label: "Criterion", value: ruled ? rows.criterion.replace(NONE_STATED, "") : rows.criterion, detail: null,
      ...(ruled ? { source: "rule" as const, quote: null, proposed: false } : from("criterion")) }] : [],
    mesh: [], record: [],
  };
  const proposed = proposedRows(model.proposals);
  const groups: TreeGroup[] = [];
  for (const id of TREE_GROUPS) {
    const all = [...found[id], ...(proposed[id] ?? [])];
    if (!all.length) continue;
    groups.push({ id, title: GROUP_TITLES[id], caption: id === "geometry" ? model.fileName ?? "The part" : null,
      says: id === "geometry" ? `${inchesFirst(capital(map.kind.says), model.inches === true)}.` : null, rows: all });
  }
  return { groups, needed: needed(model) };
}

/** The words beside a row for its source: an agent's row says whether it still waits for the engineer's word. */
export function sourceWords(row: Pick<TreeRow, "source" | "proposed">): string {
  if (row.proposed) return row.source === "said" ? "you said, proposed" : "agent proposes";
  return row.source === "agent" ? "agent, approved" : SOURCE_WORDS[row.source];
}
