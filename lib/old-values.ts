/**
 * Two warnings that stand on a page until the faults behind them are gone (ADR-0144 amendment 42):
 * - a material changed in words while a strength given for the one before stays (`keptAfter`, `stillKept`, `keptWarning`): the bolted joint's,
 *   the bonded joint's and the repair's pages;
 * - the same in a comparison of several materials, each worked with a strength the joint already had (`comparedWarning`);
 * - a coupon's row set in the conversation that the page's run does not send (`notSent`, `notSentWarning`).
 * Each reads what the page holds, so it shows only where it can be true. Pure, so `tests/old-values.test.ts` holds it.
 */
import { ENABLED } from "./enabled-tests";
import { fieldByKey, libraryOptions, type StudioForm, type StudioValues } from "./studio-form";

type Row = Record<string, unknown>;
/** A value that stayed while its material changed: its material's place in the table, its key, the value, and the words that say which
 * material the place holds now, so a later change of it, or an undo, takes the warning away. */
export type KeptValue = { place: string; key: string; value: number; now: string; /** its own material was not stated anew, but another part's was in the same message */ also?: true };
type Described = { change: Record<string, unknown> | null }[];

/** What says which material a place holds. */
const NAMES = ["name", "material", "library", "modulus", "E1"];
/** What belongs to a material and decides the load it carries, in words. */
const STRENGTHS: Record<string, string> = {
  tension_strength: "tension strength", compression_strength: "compression strength", bearing_strength: "bearing strength", shear_strength: "shear strength",
  peel_strength: "peel strength", plastic_strain: "plastic strain", design_strain: "design strain", F1t: "F1t", F1c: "F1c", F2t: "F2t", F2c: "F2c", F6: "F6",
};
/** The one stiffness of a part's material that a message may leave out. Named too where the material got another name or kind, or is one of several. */
const STIFFNESS: Record<string, string> = { modulus: "stiffness", E1: "E1", shear_modulus: "shear modulus" };
const WORDS: Record<string, string> = { ...STRENGTHS, ...STIFFNESS };
const PLACES: Record<string, string> = {
  "members.inner": "the middle or first plate", "members.outer": "the outer or second plate", bolt: "the bolts", "adherends.load_in": "the load-in plate", "adherends.load_out": "the load-out plate",
  adhesive: "the adhesive", parent: "the laminate", patch: "the patch", cover: "the cover plies",
};
const isRow = (v: unknown): v is Row => typeof v === "object" && v !== null && !Array.isArray(v);
const namesOf = (place: string): string[] => (place.startsWith("adhesive") ? [...NAMES, "shear_modulus"] : NAMES);
const valuesHeld = (place: string): string[] => [...Object.keys(STRENGTHS), ...(place.startsWith("adhesive") ? ["shear_modulus"] : ["modulus", "E1"])];
const identity = (place: string, row: Row): string => JSON.stringify(namesOf(place).map((key) => row[key] ?? null));

/** The parts a message may state together: the plates of a joint, or the plies of a repair. */
const groupOf = (place: string): string => (/^(members|adherends)\./.test(place) ? "plates" : ["parent", "patch", "cover"].includes(place) ? "plies" : "");
/** Every part of a group as it stands, so what was said of one of them goes once any of them changes, or the change is undone. */
const together = (held: Map<string, Row>, group: string): string => JSON.stringify([...held].filter(([place]) => groupOf(place) === group));
const pathsOf = (c: Row): string[] => (Array.isArray(c.stated) ? c.stated.flatMap((e: unknown) => (isRow(e) && typeof e.path === "string" ? [e.path] : [])) : []);
const states = (paths: Set<string>, place: string, key: string): boolean => paths.has(`${place}.${key}`) || (place.includes(".") && paths.has(`${place.split(".")[0]}.all.${key}`));

/** Every place of a table that holds a material, by its path as a description writes it. */
function places(table: unknown): Map<string, Row> {
  const out = new Map<string, Row>();
  if (!isRow(table)) return out;
  for (const [name, value] of Object.entries(table)) {
    if (name === "members" || name === "adherends") { if (isRow(value)) for (const [side, row] of Object.entries(value)) if (isRow(row)) out.set(`${name}.${side}`, row); }
    else if (name === "adhesives") { if (Array.isArray(value)) value.forEach((row, n) => { if (isRow(row)) out.set(`adhesives.${n + 1}`, row); }); }
    else if (PLACES[name] && isRow(value)) out.set(name, value);
  }
  return out;
}

/** The values that stay from the material before, once the steps' descriptions left `after`: those of a place whose name, kind or
 * stiffness was stated anew and differs, less what the same message states; and those that stood already (`earlier`) and still do. */
export function keptAfter(before: unknown, after: unknown, steps: Described, earlier: KeptValue[] = []): KeptValue[] {
  const changes = steps.map((s) => s.change).filter((c): c is Record<string, unknown> => isRow(c) && Array.isArray(c.stated));
  // stated anew, nothing stays from before; what a design in the same message says of its plates is held against the joint just stated
  if (changes.some((c) => c.whole === true)) return steps.some((s) => s.change?.action === "design") ? alsoKept(places(after), places(after), new Set(), steps) : [];
  const stated = new Set(changes.flatMap((c) => pathsOf(c)));
  const said = (place: string, key: string) => states(stated, place, key);
  const was = places(before), stood = stillKept(earlier, before).filter((k) => !k.also), out: KeptValue[] = [];
  for (const [place, row] of places(after)) {
    const old = was.get(place);
    if (!old) continue;
    const other = namesOf(place).some((key) => said(place, key) && row[key] !== old[key]);
    const renamed = ["name", "material"].some((key) => said(place, key) && row[key] !== old[key]);
    for (const key of valuesHeld(place)) {
      const value = row[key];
      if (typeof value !== "number" || typeof old[key] !== "number" || said(place, key)) continue;
      if ((key in STRENGTHS ? other : renamed) || stood.some((k) => k.place === place && k.key === key)) out.push({ place, key, value, now: identity(place, row) });
    }
  }
  return [...out, ...alsoKept(was, places(after), stated, steps).filter((k) => !out.some((o) => o.place === k.place && o.key === k.key))];
}

/** The strengths from before of the parts beside one whose material a message states, or of every plate a design names a choice for: the message may
 * have meant them too, or meant one to be like another, and the plan does not say so. Said with that message's answer, not carried on. */
function alsoKept(was: Map<string, Row>, now: Map<string, Row>, stated: Set<string>, steps: Described): KeptValue[] {
  const options = steps.flatMap(({ change: c }) => (isRow(c) && c.action === "design" && Array.isArray(c.options) ? c.options.filter(isRow) : []));
  const anew = (place: string) => namesOf(place).some((key) => states(stated, place, key) && now.get(place)?.[key] !== was.get(place)?.[key]);
  const choices = options.map((o) => new Set(pathsOf(o))), named = options.some((o) => typeof o.name === "string" && o.name.trim() !== "");
  const groups = new Set([...now.keys()].filter((place) => anew(place) || named || choices.some((paths) => namesOf(place).some((key) => states(paths, place, key)))).map(groupOf));
  return [...now].flatMap(([place, row]) => (groupOf(place) === "" || !groups.has(groupOf(place)) ? [] : valuesHeld(place).flatMap((key): KeptValue[] => {
    const value = row[key], given = states(stated, place, key) || (choices.length > 0 && choices.every((paths) => states(paths, place, key)));
    return typeof value === "number" && was.get(place)?.[key] === value && !given ? [{ place, key, value, now: together(now, groupOf(place)), also: true }] : [];
  })));
}

/** Those of the kept values that the table the page holds now still has, beside the same material. */
export const stillKept = (kept: KeptValue[], table: unknown): KeptValue[] => {
  const held = places(table);
  return kept.filter((k) => { const row = held.get(k.place); return row?.[k.key] === k.value && (k.also ? together(held, groupOf(k.place)) : identity(k.place, row)) === k.now; });
};

/** The kept values as the last description left them, of a conversation's plans in the order they were made. */
export const lastKept = (flows: { stage: string; kept?: KeptValue[] }[]): KeptValue[] => flows.findLast((f) => f.stage === "approved" && f.kept)?.kept ?? [];

const listed = (parts: string[]): string => (parts.length < 2 ? parts.join("") : `${parts.slice(0, -1).join(", ")} and ${parts[parts.length - 1]}`);
const STRESS: Record<string, string> = { SI: "MPa", "mm-MPa": "MPa", US: "ksi", psi: "psi" };

const nameOf = (place: string): string => PLACES[place] ?? `adhesive ${place.split(".")[1]}`;
const valuesOf = (kept: { key: string; value: number }[], table: unknown): string => {
  const system = isRow(table) ? String(table.units) : "";
  const unit = (key: string) => (key.endsWith("strain") ? "" : (key === "modulus" || key === "E1" ? { ...STRESS, SI: "GPa", US: "Msi" } : STRESS)[system] ?? "");
  return listed(kept.map((k) => `${WORDS[k.key]} (${k.value}${unit(k.key) ? ` ${unit(k.key)}` : ""})`));
};

/** The warning of a comparison, a line for each material that varies in it: `cases` holds the paths each row states, and every strength the
 * joint already had that a row does not state is the same in that row, whatever its material. */
export function comparedWarning(table: unknown, cases: string[][], joints = false): string[] {
  return [...places(table)].flatMap(([place, row]) => {
    const varied = cases.map((paths) => (key: string) => paths.includes(`${place}.${key}`) || (place.includes(".") && paths.includes(`${place.split(".")[0]}.all.${key}`)))
      .filter((said) => namesOf(place).some(said) || (joints && Object.keys(STRENGTHS).some(said))); // whole joints side by side: a strength of its own is another material's
    const own = valuesHeld(place).flatMap((key) => { const value = row[key]; return typeof value === "number" && varied.some((said) => !said(key)) ? [{ key, value }] : []; });
    if (!own.length) return [];
    return [`This comparison varies ${nameOf(place)}, but uses the ${valuesOf(own, table)} already in the joint. If the rows are different materials, their loads may be wrong and too high. State each one's ${listed(own.map((k) => WORDS[k.key]))}.`];
  });
}

/** The values of a joint that one set beside it does not have, by path: given for another material, they were left behind (ADR-0184 amendment 49), so its row uses none of them. */
export function leftBehind(table: unknown, beside: unknown): string[] {
  const held = places(beside);
  return [...places(table)].flatMap(([place, row]) => { const other = held.get(place); return other ? valuesHeld(place).filter((key) => typeof row[key] === "number" && typeof other[key] !== "number").map((key) => `${place}.${key}`) : []; });
}

/** The warning, a line for each material; empty where nothing stays. */
export function keptWarning(kept: KeptValue[], table: unknown): string[] {
  const still = stillKept(kept, table);
  return [...new Set(still.map((k) => k.place))].map((place) => {
    const mine = still.filter((k) => k.place === place), changed = mine.filter((k) => !k.also), own = changed.length ? changed : mine;
    const name = nameOf(place), values = valuesOf(own, table);
    if (!changed.length) return `${name.charAt(0).toUpperCase()}${name.slice(1)} still ${name.endsWith("s") ? "use" : "uses"} the ${values} from before. If the material there is another one too, the loads given here may be wrong and too high. State its ${listed(own.map((k) => WORDS[k.key]))}.`;
    return `${name.charAt(0).toUpperCase()}${name.slice(1)} changed, but the ${values} from before ${own.length > 1 ? "are" : "is"} still used. If the material is a new one, the loads given here may be wrong and too high. State the new material's ${listed(own.map((k) => WORDS[k.key]))}.`;
  });
}

/** The rows a plan's steps set, in their order, the last value of each. */
export const rowsSet = (steps: Described): StudioForm => Object.fromEntries(steps.flatMap(({ change: c }) =>
  (c?.action === "row" && typeof c.key === "string" && (typeof c.value === "string" || typeof c.value === "number") ? [[c.key, String(c.value)]] : [])));

/** Rows the package fills or the page writes, whose absence from a run changes no answer. */
const NOT_THE_MODELS = new Set(["units", "standard", "own_name", "own_source", "element_size", "overhang", "filled_by"]);
/** The rows set in words that the page holds and its run does not send, as the page's own values for the run are made (`workspaceValues`). */
export function notSent(set: StudioForm, form: StudioForm, values: StudioValues): string[] {
  return Object.keys(set).filter((key) => {
    const text = (set[key] ?? "").trim();
    if (!text || NOT_THE_MODELS.has(key) || (form[key] ?? "").trim() !== text || key in values) return false;
    return key === "test" ? !ENABLED.tests.includes(text) : key === "material_kind" ? !ENABLED.material_kinds.includes(text) : true;
  });
}

/** The warning of those rows; null where every one is sent. */
export function notSentWarning(keys: string[], form: StudioForm): string | null {
  if (!keys.length) return null;
  const said = listed(keys.map((key) => `${(fieldByKey[key]?.label ?? key).replace(/ \([^)]*\)$/, "")} (${(form[key] ?? "").trim()})`));
  const material = libraryOptions.find((m) => m.id === (form.library ?? "").trim())?.name;
  return `The run does not use ${keys.length > 1 ? "these changes" : "this change"}: ${said}. Its results are for the coupon without ${keys.length > 1 ? "them" : "it"}${
    material && keys.some((key) => key.startsWith("own_")) ? `, with the library's own values for ${material}` : ""}, so they may be wrong for what you asked.`;
}
