/**
 * The studio's guided chat (ADR-0055): the order of its questions, the words it reads out of a typed message, and the laminate
 * notation it understands. It only fills the same form rows the full form fills; nothing here judges a value or computes a result:
 * `intake.check_form` does, through the setup check (ADR-0001, ADR-0003). A message that names nothing it can read changes nothing.
 */
import { angleReference, setsOwnAxes, turnedFromX } from "./angle-axis";
import { calledSymmetric, firstLayup, LAYUP_WRITTEN, writeTheMirror } from "./layup-notation";
import {
  BENDING_TESTS, blankForm, DEFAULT_UNITS, DOGBONE_KEYS, fieldByKey, fields, FOUR_POINT_TEST, isIsotropic, labelFor, libraryConstantsIn, libraryOptions, OPEN_HOLE_TEST, PLATE_TEST, PLY_KEYS,
  STANDARDS, standardOf, STRAIN_KEYS, UNIT_SYSTEMS, unitLabels, unitsOf, unitWords, type StudioForm,
} from "./studio-form";
import { TOW_TEST } from "./studio-tow";

export type ChatStep = "test" | "material" | "shear" | "layup" | "geometry" | "loading" | "name" | "review";
export const STEP_ORDER: ChatStep[] = ["test", "material", "shear", "layup", "geometry", "loading", "name", "review"];

/** What each test is, in an engineer's words, for the first question. */
export const TEST_CHOICES: { test: string; title: string; detail: string }[] = [
  { test: "unnotched tension", title: "Unnotched tension", detail: "a plain strip pulled, as in ASTM D3039" },
  { test: OPEN_HOLE_TEST, title: "Open-hole tension", detail: "a strip with a centre hole pulled, as in ASTM D5766" },
  { test: "unnotched compression", title: "Unnotched compression", detail: "a plain strip pushed" },
  { test: "in-plane shear", title: "In-plane shear", detail: "a ±45 strip pulled, as in ASTM D3518" },
  { test: "three-point bending", title: "Three-point bending", detail: "a beam on two supports, pushed at mid-span" },
  { test: FOUR_POINT_TEST, title: "Four-point bending", detail: "a beam on two supports, pushed by two noses" },
];

/** Layups offered as one click; the notation is the one the chat reads, so a click and the same words typed are the same. */
export const LAYUP_CHOICES: { notation: string; title: string }[] = [
  { notation: "[45/0/-45/90]s", title: "Quasi-isotropic" },
  { notation: "[0/90]2s", title: "Cross-ply" },
  { notation: "[45/-45]2s", title: "±45 (shear)" },
  { notation: "[0]8", title: "Unidirectional, fibres along the load" },
];

/** The library materials offered first; the rest are one menu away. */
export const COMMON_MATERIALS = ["im7-8552", "as4-8552", "t650-5320-1", "x840-z60-pw"];

export const isBending = (form: StudioForm) => BENDING_TESTS.includes(form.test);
const filled = (form: StudioForm, key: string) => (form[key] ?? "").trim() !== "";

/** The plies as typed, bottom first, stopping at the first empty row. */
export function pliesOf(form: StudioForm): string[] {
  const plies: string[] = [];
  for (const key of PLY_KEYS) {
    const value = (form[key] ?? "").trim();
    if (!value) break;
    plies.push(value);
  }
  return plies;
}

/** The layup in the usual bracket notation, from the rows: [45/0/-45/90]s. */
export function layupNotation(form: StudioForm): string {
  const plies = pliesOf(form);
  if (!plies.length) return "";
  return `[${plies.join("/")}]${form.symmetric === "yes" ? "s" : ""}`;
}

/** The library's in-plane shear and transverse moduli in the coupon's units, for the tape estimate of G13 and G23; the numbers are
 * the engine's, written per system into the form definition (the page converts nothing). */
export function libraryConstants(id: string, units: string = DEFAULT_UNITS): { G12: number; E2: number } | null {
  const constants = libraryConstantsIn(id, units);
  return constants ? { G12: constants.G12, E2: constants.E2 } : null;
}

/** The library material's ply thickness in the coupon's units; null when the record gives none or the material is not in the library. */
export function libraryThickness(form: StudioForm): number | null {
  return form.library ? libraryConstantsIn(form.library, unitsOf(form))?.ply_thickness ?? null : null;
}

/** The steps of the tension screen's chat (ADR-0090): the material and the layup, the size only under no standard, then the review; the
 * software chooses every other row. */
export const SIMPLE_STEPS: ChatStep[] = ["material", "layup", "geometry", "review"];

/** The rows a step needs before the chat moves on; the setup check still judges them all. `simple` is the tension screen's chat. */
export function missingIn(step: ChatStep, form: StudioForm, simple = false): string[] {
  const need = (keys: string[]) => keys.filter((key) => !filled(form, key));
  if (simple && !SIMPLE_STEPS.includes(step)) return [];
  if (simple && step === "geometry") {
    // a bending coupon is under no standard and has no tabs: its length, width and span are the engineer's (ADR-0089 amendment 10)
    if (isBending(form)) return need(["length", "width", "span"]);
    return (form.test ?? "").trim() && (form.standard ?? "").trim() === "none" ? need(["length", "width", "tab_length"]) : [];
  }
  switch (step) {
    case "test": return need(["test", ...((standardOf(form)?.variant_words.length ?? 0) > 0 ? ["specimen"] : [])]);
    case "material":
      if (isIsotropic(form)) return need(["thickness", "own_name", "own_E", "own_nu", "own_source"]); // a plastic: one material, no plies (ADR-0075)
      if (filled(form, "library")) return [];
      // the tension screen's package names and sources an own material given by its constants alone (ADR-0090 amendment 3); the full form asks
      return need(simple ? ["own_E1", "own_E2", "own_G12", "own_nu12"] : ["own_name", "own_E1", "own_E2", "own_G12", "own_nu12", "own_source"]);
    case "shear": return isIsotropic(form) ? [] : need(["G13", "G23"]);
    case "layup": return isIsotropic(form) ? [] : [...need(["ply_1", "symmetric"]), ...(libraryThickness(form) === null ? need(["ply_thickness"]) : [])];
    case "geometry": {
      const keys = ["length", "width", "size_from"];
      if (isBending(form)) keys.push("span", "overhang", ...(form.test === FOUR_POINT_TEST ? ["load_span"] : []));
      else if (form.test !== PLATE_TEST) keys.push("tab_length"); // a plate may have no tabs: its regions are its edges and its face (ADR-0054)
      if (form.test === OPEN_HOLE_TEST) keys.push("hole_diameter");
      keys.push(...(standardOf(form)?.needs ?? []).filter((key) => STRAIN_KEYS.includes(key))); // D3039 counts the gauge length (ADR-0072)
      return need(keys);
    }
    case "loading": return form.test === PLATE_TEST ? [] : need(["control", "value"]); // a plate lists its loads over regions, with no loading rows
    case "name": return need(["filled_by"]);
    case "review": return [];
  }
}

/** The first step with something missing, or the review; `simple` walks the tension screen's steps only. */
export function nextStep(form: StudioForm, simple = false): ChatStep {
  for (const step of simple ? SIMPLE_STEPS : STEP_ORDER) if (missingIn(step, form, simple).length) return step;
  return "review";
}

/** The step that asks for a row, so a blocked check item can send the engineer back to it; null when only the full form has it. */
export function stepOfKey(key: string): ChatStep | null {
  if (["test", "standard", "specimen", "units"].includes(key)) return "test";
  if (key === "library" || key.startsWith("own_")) return "material";
  if (["G13", "G23"].includes(key)) return "shear";
  if (PLY_KEYS.includes(key) || ["symmetric", "ply_thickness"].includes(key)) return "layup";
  if (["material_kind", "thickness"].includes(key)) return "material"; // what the coupon is made of: plies, or one isotropic material (ADR-0075)
  if (["length", "width", "tab_length", "size_from", "span", "overhang", "load_span", "hole_diameter", ...STRAIN_KEYS, ...DOGBONE_KEYS].includes(key)) return "geometry";
  if (["control", "value"].includes(key)) return "loading";
  if (key === "filled_by") return "name"; // who runs it; the codes in the coupon's name are derived (ADR-0038 amendment 1), overrides on the form
  if (["criteria", "f12_star", "element_size", "grips", "region", "date", "notes"].includes(key)) return "review";
  return null;
}

/** The label the chat uses for a row, with the unit of the coupon's system: the form's label, shorter where the form's is written for
 * the spreadsheet. */
export function labelOf(key: string, units: string = DEFAULT_UNITS): string {
  const u = unitLabels(units);
  const chat: Record<string, string> = {
    length: `Length, tabs included (${u.length})`, tab_length: `Tab length (${u.length}, 0 for none)`, overhang: `Overhang past each support (${u.length})`,
    load_span: `Loading-nose span (${u.length})`, size_from: "Where the size comes from", ply_thickness: `Cured ply thickness (${u.length})`,
    material_code: "Material code for the coupon's name, e.g. IM7", value: "Amount", own_name: "Material name (no spaces)", own_nu12: "ν12",
    own_source: "Source of these numbers",
  };
  if (chat[key]) return chat[key];
  const field = fieldByKey[key];
  if (!field) return key;
  return labelFor(field, units).replace(/^Own material: /, "");
}

/** The rows whose numbers carry a unit, element size apart (it has a default in every system): what a change of units clears. */
export const DIMENSIONED_KEYS: string[] = fields.filter((f) => f.unit !== null && f.key !== "element_size").map((f) => f.key);
/** The dimensioned rows the engineer has stated: filled, and not at the form's own default (an overhang of 0 is 0 in every system). */
export const statedDimensioned = (form: StudioForm): string[] =>
  DIMENSIONED_KEYS.filter((key) => filled(form, key) && form[key].trim() !== String(fieldByKey[key].default ?? ""));

/** The unit system a message names, by its words; null when it names none. A bare "in" is not read as inches: too common a word. */
export function unitsNamed(text: string): string | null {
  const t = ` ${text.toLowerCase()} `;
  if (/\bin-ksi\b|\bksi\b/.test(t)) return "in-ksi";
  if (/\bin-psi\b|\bpsi\b|\bimperial\b|\bus (customary )?units\b|\binch(es)?\b|\bpounds?\b|\blbf\b|\blbs?\b/.test(t)) return "in-psi";
  if (/\bm-pa\b|\bmet(re|er)s?\b|\bpascals?\b|\bsi units\b/.test(t)) return "m-Pa";
  if (/\bmm-mpa\b|\bmillimet(re|er)s?\b|\bmpa\b|\bmetric\b/.test(t)) return "mm-MPa";
  return null;
}

/** The words `unitsNamed` reads a system by. */
const SYSTEM_WORD = String.raw`(?:in-ksi|ksi|in-psi|psi|imperial|us\s+(?:customary\s+)?units|inch(?:es)?|pounds?|lbf|lbs?|m-pa|met(?:re|er)s?|pascals?|si\s+units|mm-mpa|millimet(?:re|er)s?|mpa|metric)`;
/** A verb of switching with the system a few words after it: "switch to inches", "change the units to psi", "work in US units". */
const SWITCHES = new RegExp(String.raw`\b(?:switch|use|restate|change|convert|work|state)\b(?:\s+[^\s\d]+){0,4}?\s+${SYSTEM_WORD}\b`, "i");

/** "switch to inches", "use psi", "restate in m-Pa": a request to change the system, which clears the dimensioned rows. It is short: the
 * verb names the system a few words after it, with a number at most. A setup stated with a unit in it ("Use IM7/8552 at 100 MPa, a 300 mm
 * by 25 mm strip", a long statement that says "change" anywhere) is not one, and is read into rows (ADR-0055 amendment 4). */
export const isSwitchRequest = (text: string): boolean =>
  unitsNamed(text) !== null && SWITCHES.test(text) && (text.match(/\d+(?:\.\d+)?/g) ?? []).length <= 1;

/** The form restated in another system: the Units row set, every filled dimensioned row cleared (a number typed in mm is not a number in
 * inches, and the page converts nothing), the element size back to the system's default (a plate's back to the software's choice, ADR-0089 amendment 12). Returns the rows cleared, by key. */
export function switchUnits(form: StudioForm, units: string): { form: StudioForm; cleared: string[] } {
  if (!UNIT_SYSTEMS.includes(units)) return { form, cleared: [] };
  const cleared = statedDimensioned(form);
  const next: StudioForm = { ...form, units, element_size: form.test === PLATE_TEST ? "" : blankForm(units).element_size };
  for (const key of cleared) next[key] = "";
  return { form: next, cleared };
}

/** The laminate notation: [45/0/-45/90]s, [0/90]2s, [±45]3, [0_2/90]s, [0/45/-45/90]; repeat counts and ± expand, s marks the lower half. */
export function parseLayup(text: string): { plies: number[]; symmetric: boolean } | null {
  const match = new RegExp(LAYUP_WRITTEN.source, "i").exec(text);
  return match && !halfInDoubt(match, text) ? layupOf(match, PLY_KEYS.length) : null;
}

/** The most plies a layup is read with before its mirror when it is only counted, as the API's `setup_tools.MOST_LAYUP_PLIES`. */
const MOST_LAYUP_PLIES = 500;

/** A layup written with no s and called symmetric, whose plies as listed are not: half of the stack, or a word about something else. */
function halfInDoubt(match: RegExpExecArray | RegExpMatchArray, text: string): boolean {
  if (match[3] || !calledSymmetric(text.slice((match.index ?? 0) + match[0].length))) return false;
  const plies = layupOf(match, MOST_LAYUP_PLIES)?.plies ?? [];
  return plies.join("/") !== [...plies].reverse().join("/");
}

/** A count on the line or below it: "2", "₂". */
const counted = (written: string): number => Number(written.replace(/[₀-₉]/g, (c) => String(c.charCodeAt(0) - 0x2080)));

function layupOf(match: RegExpExecArray | RegExpMatchArray, most: number): { plies: number[]; symmetric: boolean } | null {
  const plies: number[] = [];
  for (const raw of match[1].split(/[\/,\s]+/).filter(Boolean)) {
    const token = /^(±|\+-|\+\/-|-\+|∓)?\s*([+-]?\d+(?:\.\d+)?)(?:_?(\d+)|([₀-₉]+))?$/.exec(raw.trim());
    if (!token) return null;
    const angle = Number(token[2]);
    const count = token[3] || token[4] ? counted(token[3] ?? token[4]) : 1;
    const group = token[1] ? (token[1] === "-+" || token[1] === "∓" ? [-angle, angle] : [angle, -angle]) : [angle];
    for (let i = 0; i < count; i++) plies.push(...group.map((a) => (Object.is(a, -0) ? 0 : a)));
  }
  const repeat = match[2] ? counted(match[2]) : 1;
  const all = Array.from({ length: repeat }, () => plies).flat();
  if (!all.length || all.length > most) return null;
  return { plies: all, symmetric: match[3] !== undefined };
}

/** Each layup a message writes whole, where it writes it: the API's finding (`setup_tools.LAYUP_WRITTEN` read by `layup_parts`), so a
 * layup longer than the form's rows still counts. */
function layupsAt(text: string): { written: string; key: string; start: number; end: number }[] {
  const out: { written: string; key: string; start: number; end: number }[] = [];
  for (const found of text.replace(/−/g, "-").matchAll(LAYUP_WRITTEN)) {
    const layup = layupOf(found, MOST_LAYUP_PLIES);
    if (!layup) continue;
    const start = found.index ?? 0;
    out.push({ written: found[0].replace(/\s+/g, ""), key: (layup.symmetric ? [...layup.plies, ...[...layup.plies].reverse()] : layup.plies).join("/"), start, end: start + found[0].length });
  }
  return out;
}

/** Each layup a message writes whole, once each and in the message's order, as written ("[0/90]2s"). One written again in another way
 * ("[0/90]s, that is [0/90/90/0]") builds the same plies and is the same layup (ADR-0144 amendment 30). */
export function writtenLayups(text: string): string[] {
  const seen = new Set<string>();
  return layupsAt(text).filter((l) => !seen.has(l.key) && seen.add(l.key)).map((l) => l.written);
}

/** Words that change one layup into another rather than state two: between the two ("from [0/90]2s to [45/-45]2s", "[0/90]2s → [45/-45]2s",
 * "replace [0/90]2s with [45/-45]2s"), or just before one ("[45/-45]2s instead of [0/90]2s"). The API's planner reads them the same
 * (`planner.LAYUP_CHANGED`). */
const CHANGED_TO = /^\s*(?:to|into|with|by|→|->|=>)\s*$/i;
const INSTEAD_OF = /\b(?:instead\s+of|rather\s+than|in\s+place\s+of)\s*$/i;

/** The layups of a message that states several cases (ADR-0144 amendment 13): two or more written whole and none changed into another, in
 * whatever words they are listed ("for each layup", "for all three", "layups a to d", a table), the rule by which the API's planner asks
 * a model to list the cases (`planner.unlisted_cases_reason`). Empty for anything else: one layup, or one changed into another. */
export function caseLayups(text: string): string[] {
  const at = layupsAt(text);
  const plain = text.replace(/−/g, "-");
  const changed = at.some((l, i) => (i > 0 && CHANGED_TO.test(plain.slice(at[i - 1].end, l.start)))
    || INSTEAD_OF.test(plain.slice(Math.max(0, l.start - 24), l.start)));
  const written = writtenLayups(text);
  return !changed && written.length >= 2 ? written : [];
}

/** What the page's own readers say of a message of several cases: no layup is read, since the coupon holds one at a time and the first is
 * not the engineer's choice (ADR-0144 amendment 13). Where a model reads, such a message is planned one case at a time instead. */
export function casesNote(text: string): string | null {
  const layups = caseLayups(text);
  if (!layups.length) return null;
  return `Layups not read: ${layups.join(", ")}, each its own case. This coupon holds one layup at a time: give the one to set up first, `
    + "run it, then give the next.";
}

/** A layup as written, whole, with or without its brackets: "[0/90]2s", "0/90/90/0", "0, 45, -45, 90" (the plies listed bottom first,
 * none mirrored). The same reading as the API's `setup_tools.layup_parts`, which keeps a model's proposed layup only when it reads it, so a
 * layup the API keeps is one the page applies (ADR-0088 amendment 7). Null for anything else, and past the form's ply rows. */
export function parseWrittenLayup(text: string): { plies: number[]; symmetric: boolean } | null {
  const written = text.trim().replace(/−/g, "-");
  if (!written) return null;
  const bracketed = written.startsWith("[") ? written : `[${written}]`;
  const whole = new RegExp(`^${LAYUP_WRITTEN.source}$`, "i").test(bracketed);
  return whole ? parseLayup(bracketed) : null;
}

/** The rows a layup fills: every ply row, the ones past the stack cleared. */
export function layupRows(layup: { plies: number[]; symmetric: boolean }): StudioForm {
  const rows: StudioForm = { symmetric: layup.symmetric ? "yes" : "no" };
  PLY_KEYS.forEach((key, i) => { rows[key] = i < layup.plies.length ? String(layup.plies[i]) : ""; });
  return rows;
}

const NUM = String.raw`(\d+(?:\.\d+)?|\.\d+)`;
/** A load keeps a typed minus sign, so the setup check refuses it rather than the chat quietly dropping it (ADR-0003). */
const SIGNED = String.raw`(-?(?:\d+(?:\.\d+)?|\.\d+))`;
const squash = (s: string) => s.toLowerCase().replace(/[^a-z0-9]/g, "");

/** The words a typed number carries its unit in, per system: a length ("250 mm", "10 in", 10"), and a force with its thousandfold. */
const LENGTH_WORDS: Record<string, string> = {
  "mm-MPa": String.raw`mm|millimet(?:re|er)s?`, "m-Pa": String.raw`met(?:re|er)s?|m`, "in-psi": String.raw`in|inch|inches|"`, "in-ksi": String.raw`in|inch|inches|"`,
};
const FORCE_WORDS: Record<string, string> = {
  "mm-MPa": "kn|kilonewtons?|n|newtons?", "m-Pa": "kn|kilonewtons?|n|newtons?", "in-psi": "kips?|lbf|lbs?", "in-ksi": "kips?|lbf|lbs?",
};
const THOUSANDS = /^(kn|kilonewtons?|kips?)$/;

/** Every length and force unit a typed number may carry, of either system, the SI ones first. A bare "in" is inches only where it ends
 * the number's phrase (before punctuation, the end, a size's "x", a length word or what it measures: "0.0072 in.", "0.25 in thick", "10 in
 * x 1 in", "a 10 x 1 in strip", "a 0.04 in pull"), since "in" is too common a word ("4 in the middle", "45 in ply 3"). */
const SI_UNIT = String.raw`mm|millimet(?:re|er)s?|cm|centimet(?:re|er)s?|met(?:re|er)s?|m|kn|kilonewtons?|newtons?|n`;
const US_UNIT = String.raw`inch(?:es)?|"|in(?=\s*(?:[.,;:)]|$|x\b|×|by\b|thick|wide|long|deep|diameter|dia\b|holes?|tabs?|span|per\s+ply|strips?|coupons?|specimens?|panels?|plates?|apart|radius|fillets?|elements?|mesh|of\s+(?:travel|stroke|displacement|extension|deflection|tab)|(?:pull|push|travel|stroke|displacement|extension|deflection)\b))|ft|feet|foot|kips?|lbf|lbs?`;
export const isUsUnits = (units: string): boolean => units.startsWith("in-");
const isSiUnit = (unit: string): boolean => new RegExp(`^(?:${SI_UNIT})$`, "i").test(unit.trim());
/** Whether a unit as typed is one the coupon's numbers are read in: its own length or force, never another of the same quantity. */
const isOwnUnit = (unit: string, units: string): boolean =>
  new RegExp(`^(?:${LENGTH_WORDS[units] ?? LENGTH_WORDS[DEFAULT_UNITS]}|${FORCE_WORDS[units] ?? FORCE_WORDS[DEFAULT_UNITS]})$`, "i").test(unit.trim());

const TYPED_NUMBER = String.raw`-?(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+)`;
const TYPED_UNIT = String.raw`(?:${SI_UNIT}|${US_UNIT})(?![a-z0-9])`;

/** The lengths and forces a message writes, each with its unit as typed, in order: "250 x 25 mm" is one, its first number taking the unit
 * after the second. */
function typedValues(text: string): { found: string; index: number; first?: string; unit: string }[] {
  const pattern = new RegExp(String.raw`(?<![\w.])(?:${TYPED_NUMBER}\s*(${TYPED_UNIT})?\s*(?:x|×|by)\s*)?${TYPED_NUMBER}\s*(${TYPED_UNIT})`, "gi");
  return [...text.matchAll(pattern)].map((m) => ({ found: m[0], index: m.index ?? 0, first: m[1], unit: m[2] }));
}

/** The numbers a message writes with a length or force unit other than the coupon's own, each as typed, and the text with them blanked
 * out: inches in a coupon stated in mm, and also centimetres or metres in one stated in mm, millimetres in one stated in m, feet in one
 * stated in inches. The page converts nothing (ADR-0001, ADR-0061), so such a number is never read as if it were in the coupon's units
 * ("56 mm" never becomes 56 of anything else): it is left unread and the chat says so (ADR-0061 amendments 1 and 2). `across` says one of
 * them is in the other system than the coupon's, where a switch of system is the other way on. */
export function otherSystemValues(text: string, units: string = DEFAULT_UNITS): { values: string[]; text: string; across: boolean; allAcross: boolean } {
  const values: string[] = [];
  const systems: boolean[] = [];
  const blank = (found: string, unit: string) => {
    values.push(found.replace(/\s+/g, " ").trim());
    systems.push(isSiUnit(unit) === isUsUnits(units));
    return " ".repeat(found.length);
  };
  let out = text;
  for (const typed of typedValues(text).reverse()) {
    let replaced = typed.found;
    if (typed.first && isOwnUnit(typed.first, units) !== isOwnUnit(typed.unit, units)) {
      // "250 mm x 1 in": two values, each judged by its own unit
      const pieces = typedValues(typed.found.replace(/\s*(?:x|×|by)\s*(?=[-\d.])/i, (sep) => " ".repeat(sep.length)));
      for (const piece of pieces.reverse())
        if (!isOwnUnit(piece.unit, units))
          replaced = replaced.slice(0, piece.index) + blank(piece.found, piece.unit) + replaced.slice(piece.index + piece.found.length);
    } else if (!isOwnUnit(typed.unit, units)) replaced = blank(typed.found, typed.unit);
    out = out.slice(0, typed.index) + replaced + out.slice(typed.index + typed.found.length);
  }
  values.reverse();
  systems.reverse();
  return { values, text: out, across: systems.some(Boolean), allAcross: systems.length > 0 && systems.every(Boolean) };
}

/** The unit system a message's own lengths and forces are in, so that a strength written in ksi does not restate a coupon whose sizes are
 * in mm (ADR-0061 amendment 2). Lengths and forces all SI: the SI system the message names, else the coupon's own where it is SI, else
 * mm-MPa; all US the same way. Both: null, the coupon's own system kept, and nothing guessed from which are more; the numbers of the other
 * system are left unread and said, or read with their units where a model reads. No length or force: the system the message names. */
export function statedSystem(text: string, current: string = DEFAULT_UNITS): string | null {
  const units = typedValues(text).flatMap((v) => (v.first ? [v.first, v.unit] : [v.unit]));
  const si = units.some(isSiUnit);
  const us = units.some((unit) => !isSiUnit(unit));
  const named = unitsNamed(text);
  if (si && us) return null;
  if (si) return named !== null && !isUsUnits(named) ? named : !isUsUnits(current) ? current : "mm-MPa";
  if (us) return named !== null && isUsUnits(named) ? named : isUsUnits(current) ? current : "in-psi";
  return named;
}

/** A material's property with its value, not a test asked for: "in-plane shear 13.22 ksi", "compressive strength = 1500 MPa", "tensile
 * modulus of 160 GPa", "shear modulus G12 = 0.68 Msi". Shear, or a test's word with a word of a property, followed by a stress is a
 * property, so the test is read from the rest; "the tension modulus of three laminates" and "a compression test at 100 MPa" still name
 * their tests (ADR-0061 amendment 2). */
const PROPERTY_WORD = String.raw`(?:strength|modulus|moduli|stiffness|allowable|stress|ultimate|failure|limit)`;
const PROPERTY_VALUE = new RegExp(String.raw`(?:(?:in[\s-]?plane\s+|interlaminar\s+)?shear(?:\s+${PROPERTY_WORD})*`
  + String.raw`|(?:(?:transverse|longitudinal)\s+)?(?:compressi(?:ve|on)|tensile|tension|flexural|bending)(?:\s+${PROPERTY_WORD})+)`
  + String.raw`(?:\s*\([^)]{0,12}\))?(?:\s+[a-z]\w{0,5}(?=\s*[=:]))?\s*(?:of|=|:|is|≈|~)?\s*-?(?:\d+(?:\.\d+)?|\.\d+)\s*(?:[kmg]?pa|psi|ksi|msi)\b`, "gi");

/** Whether a message states a hole through its coupon: "a 6 mm hole", "hole diameter 5 mm", "Ø6"; not "no hole" or "without a hole". */
const holed = (text: string) => /\bholes?\b|[øØ]\s*\d/.test(text.replace(/\b(?:no|without(?:\s+an?)?|free\s+of)\s+holes?\b|\bhole[\s-]?free\b/g, " "));

/** What a beam rests on in a bending test, by the names engineers give them. */
const SUPPORTS = String.raw`(?:supports?|rollers?|pins?|knife[\s-]?edges?|cylinders?|anvils?)`;
/** Whether a message states a beam on two supports a distance apart, which is the three-point bending test however it is named: "a span
 * of 88 mm", "two rollers 64 mm apart", "simply supported over 88 mm". Two loading noses make it four-point bending, which is named or asked. */
const onSupports = (text: string) => new RegExp(String.raw`\bspan\b|\b${SUPPORTS}\b[^.;]{0,80}?\bapart\b|\bsupported\s+(?:over|across)\s+\d`).test(text)
  && !/\b(?:two|2)\s+(?:loading\s+)?noses\b|\bloading\s+noses\b|\bload(?:ing)?[\s-]+span\b/.test(text);

/** The test a message states without naming it, for a coupon with no test yet: a beam on two supports a distance apart is bent at three
 * points, and a strip pulled is the tension test, with a hole the open-hole one. A coupon that has its test keeps it: "pull it 1 mm" or
 * "span 64" changes a load or a size, not the test. */
export function impliedTest(text: string): string | null {
  const t = ` ${text.toLowerCase().replace(PROPERTY_VALUE, (found) => " ".repeat(found.length))} `;
  if (onSupports(t)) return "three-point bending";
  if (/\bpull(?:s|ed|ing)?\b/.test(t) && !/\bpush(?:es|ed|ing)?\b|\bcompress/.test(t)) return holed(t) ? OPEN_HOLE_TEST : "unnotched tension";
  return null;
}

/** A coupon stated anew: "a tension coupon", "need a strip"; "the coupon", "this specimen" is the one held. */
const NEW_COUPON = /(?<!\b(?:the|this|that|my|our|its|same)\s+(?:\S+\s+){0,2})\b(?:coupons?|specimens?|strips?|samples?)\b/;
/** The plain test in its other words: "plain tension test", "ordinary tensile", "a tension test instead", "go back to tension". */
const PLAIN_TEST = /\b(?:plain|ordinary|standard|normal|simple|regular|basic|straight|smooth)\s+(?:\S+\s+)?(?:tension|tensile)\b|\b(?:tension|tensile)\s+(?:tests?|testing)?\s*instead\b|\b(?:back|over|switch|change)\s+to\s+(?:an?\s+|the\s+)?(?:tension|tensile)\b(?!\s*(?:of\b|\d))/;
/** Whether a message that says tension names the plain tension test, for a coupon that has the test `held`. Beside a hole it does by
 * "unnotched", "no hole", D3039 or a change to a tension test: "tensile load 12 kN" and "change the tension to 12 kN" speak of the pull an
 * open-hole coupon has, and once took the hole out of the run. A message that states a coupon anew, by a coupon or a strip, a layup or a
 * length and a width, is the plain one. A bent strip is not pulled, so there it does, except by the stress, the strain or the face it speaks
 * of ("tensile stress at the bottom"). */
function namesPlainTension(text: string, held: string, rows: StudioForm): boolean {
  if (/\bun-?notched\b|\bunt\b|d3039|\b(?:no|without(?:\s+(?:an?|the))?|remove\s+the|take\s+out\s+the)\s+holes?\b|\bhole[\s-]?free\b/.test(text)) return true;
  if (PLAIN_TEST.test(text)) return true;
  if (held !== OPEN_HOLE_TEST) return /\b(?:tension|tensile)\b(?!\s+(?:stress(?:es)?|strains?|side|face|surface|zone)\b)/.test(text);
  if ("ply_1" in rows || ("length" in rows && "width" in rows) || NEW_COUPON.test(text)) return true;
  return /\b(?:make|turn|change|switch|set|convert)\s+(?:(?:it|this|that|(?:the\s+)?(?:test|coupon|setup))\s+(?:back\s+)?(?:be\s+|to\s+|into\s+)?|(?:back\s+)?(?:to|into)\s+)(?:an?\s+|the\s+)?(?:plain\s+|simple\s+|standard\s+|straight\s+)?(?:tension|tensile)(?:\s+(?:test|coupon|specimen|strip)\b|\s*(?:[.,;!?]|$|and\b|with\b|instead\b))/.test(text);
}
/** The rows read, less a tension test that only a load's or a stress's word named, on a coupon that has its test. Kept or
 * changed, it is always said (`said`), so a wording read the wrong way is seen before a run. */
function keepsItsTest(form: StudioForm, text: string, read: { rows: StudioForm; understood: string[] }): { rows: StudioForm; understood: string[]; said: string | null } {
  const held = (form.test ?? "").trim();
  if (read.rows.test !== "unnotched tension" || (held !== OPEN_HOLE_TEST && held !== "three-point bending")) return { ...read, said: null };
  // the hole the setup holds after the message: a size given with a test that takes no hole is not kept (amendment 44), and a change of units clears the one held
  const { test, ...rows } = read.rows, plain = namesPlainTension(text.toLowerCase(), held, read.rows), had = ((plain ? undefined : read.rows.hole_diameter) ?? form.hole_diameter ?? "").trim(), hole = had ? `${had} ${unitLabels(unitsOf(form)).length} hole` : "";
  if (plain) return { ...read, said: held === OPEN_HOLE_TEST ? `The ${hole || "hole"} is now left out of the run. Say “open-hole tension” to put it back.` : null };
  return { rows, understood: read.understood.filter((line) => line !== `test: ${test}`), said: held === OPEN_HOLE_TEST
    ? `Test kept: open-hole tension${hole ? `, ${hole}` : ""}. Say “unnotched tension” for the coupon without the hole.`
    : "Test kept: three-point bending. Say “unnotched tension” for a coupon that is pulled." };
}

/** Whether a message changes the setup, or names a test the setup keeps instead: neither is a run of the setup as it stands. */
export function changesSetup(form: StudioForm, text: string): boolean {
  const { rows, understood } = applyMessage(form, text);
  return Object.entries(rows).some(([key, value]) => (form[key] ?? "") !== value) || (!understood.length && namesATest(form, text));
}
/** Whether a message names a test that is said back, kept or taken (`keepsItsTest`). */
export const namesATest = (form: StudioForm, text: string): boolean => keepsItsTest(form, text, readMessage(text, unitsOf(form), form.test === PLATE_TEST)).said !== null;

/** What a typed message states, as form rows, with a few words for each thing understood; the numbers are read in the coupon's units
 * (mm-MPa unless another is given); `onPlate` is whether the setup it is said to is a plate, unless it names a test. Unknown words are left
 * alone. */
export function readMessage(text: string, units: string = DEFAULT_UNITS, onPlate = false): { rows: StudioForm; understood: string[] } {
  const rows: StudioForm = {};
  const understood: string[] = [];
  const t = ` ${otherSystemValues(text.toLowerCase(), units).text} `; // a number in the other system's units is not read (ADR-0061 amendment 1)
  const set = (key: string, value: string, words: string) => { rows[key] = value; understood.push(words); };
  const u = unitLabels(units);
  const L = `(?:${LENGTH_WORDS[units] ?? LENGTH_WORDS[DEFAULT_UNITS]})`;
  const F = FORCE_WORDS[units] ?? FORCE_WORDS[DEFAULT_UNITS];

  const asked = t.replace(PROPERTY_VALUE, (found) => " ".repeat(found.length)); // a strength's name is no test asked for
  const test = /\btows?\b|d4018|fib(?:re|er)\s+tow/.test(asked) ? TOW_TEST // the fibre tow test (ADR-0074): its rows are the tow panels'
    : /open[\s-]?hole|\boht\b|d5766|c1869|(?<![\w-])notched\s+(?:tension|tensile)/.test(asked) ? OPEN_HOLE_TEST
    : /four[\s-]?point|4[\s-]?point|\b4pb\b/.test(asked) ? FOUR_POINT_TEST
    : /three[\s-]?point|3[\s-]?point|\b3pb\b|d7264|d790|\bflexur(?:e|al)\s+test/.test(asked) ? "three-point bending"
    : /compress|d6641|d3410|d695/.test(asked) ? "unnotched compression"
    : /in[\s-]?plane shear|\bshear test|d3518|\biplss?\b/.test(asked) ? "in-plane shear"
    : /\bplate\b/.test(asked) ? PLATE_TEST
    // a strip pulled with a hole through it is the open-hole test, however its test is named; one said to be unnotched stays plain
    : /tension|tensile|d3039|\bunt\b/.test(asked) ? (holed(asked) && !/unnotched/.test(asked) ? OPEN_HOLE_TEST : "unnotched tension") : "";
  if (test) set("test", test, `test: ${test}`);
  // a standard of our list by its short name (d3039, c1869): the row takes the listed designation, or nothing for one we do not check (ADR-0072)
  const code = /\b(?:astm\s*)?([cd]\d{4}m?)\b/i.exec(text)?.[1].toLowerCase();
  const listed = code ? STANDARDS.find((p) => p.aliases.includes(code)) : undefined;
  if (listed) set("standard", listed.designation, `standard: ${listed.designation}`);

  const squashed = squash(text);
  const material = [...libraryOptions].sort((a, b) => b.id.length - a.id.length)
    .find((m) => squashed.includes(squash(m.id)) || squashed.includes(squash(m.name)));
  if (material) set("library", material.id, `material: ${material.name}`);

  // a message of several cases reads none of its layups (ADR-0144 amendment 13): the first is not the one the engineer chose
  const layup = caseLayups(text).length ? null : parseLayup(text);
  const first = layup || caseLayups(text).length ? null : firstLayup(text);
  if (first?.readable && calledSymmetric(text.slice(first.index + first.words.length)) && parseLayup(first.words))
    understood.push(`layup: ${first.words.replace(/\s+/g, "")} not set: ${writeTheMirror(first.words.replace(/\s+/g, ""))}`);
  if (layup) {
    // angles counted from x are turned into the page's count from y; from both axes, or from axes of the message's own unnamed, the layup
    // is not set and the message is asked (ADR-0088 amendment 9)
    const written = text.match(new RegExp(LAYUP_WRITTEN.source, "i"))?.[0].replace(/\s+/g, "");
    const count = `${layup.plies.length * (layup.symmetric ? 2 : 1)} plies`;
    const reference = angleReference(text, test ? test === PLATE_TEST : onPlate);
    if (reference === "both" || (reference === null && setsOwnAxes(text)))
      understood.push(`layup: ${written} not set: say whether its angles count from x or from y (this page counts them from y, along the length)`);
    else if (reference === "x") {
      const turned = { ...layup, plies: layup.plies.map(turnedFromX) };
      Object.assign(rows, layupRows(turned));
      understood.push(`layup: ${written} from x, turned by 90° to this page's count from y, along the length: [${turned.plies.join("/")}]${turned.symmetric ? "s" : ""} (${count})`);
    }
    else {
      Object.assign(rows, layupRows(layup));
      understood.push(`layup: ${written} (${count})`);
    }
  }

  // a dog-bone's narrow section, fillets and outer radius (ADR-0075), and the strain measurement: read before the coupon's size, so that
  // "narrow section 13 x 57 mm" is not the coupon's width and length
  const narrow = new RegExp(`narrow(?:\\s*section)?\\s*(?:of|=|:|is)?\\s*${NUM}\\s*${L}?\\s*(?:x|×|by)\\s*${NUM}\\s*${L}?`).exec(t);
  let rest = t;
  if (narrow) {
    const [a, b] = [Number(narrow[1]), Number(narrow[2])];
    set("narrow_width", String(Math.min(a, b)), `narrow width ${Math.min(a, b)} ${u.length}`);
    set("narrow_length", String(Math.max(a, b)), `narrow length ${Math.max(a, b)} ${u.length}`);
    rest = t.replace(narrow[0], " ".repeat(narrow[0].length));
  }
  const named = (pattern: string) => new RegExp(pattern).exec(rest)?.slice(1).find(Boolean);
  const NAMED = String.raw`\s*(?:of|=|:|is)?\s*`;
  const readOne = (key: string, words: string, pattern: string) => {
    const value = rows[key] === undefined ? named(pattern) : undefined;
    if (value) set(key, value, `${words} ${value} ${u.length}`);
  };
  readOne("narrow_width", "narrow width", `narrow(?:\\s*section)?\\s*width${NAMED}${NUM}|${NUM}\\s*${L}?\\s*narrow(?:\\s*section)?\\s*width|narrow(?:\\s*section)?${NAMED}${NUM}\\s*${L}?\\s*wide`);
  readOne("narrow_length", "narrow length", `narrow(?:\\s*section)?\\s*length${NAMED}${NUM}|${NUM}\\s*${L}?\\s*narrow(?:\\s*section)?\\s*length|narrow(?:\\s*section)?${NAMED}${NUM}\\s*${L}?\\s*long`);
  readOne("radius", "fillet radius", `fillets?(?:\\s*radius)?${NAMED}${NUM}|${NUM}\\s*${L}?\\s*fillets?`);
  readOne("outer_radius", "outer radius", `outer\\s*radius${NAMED}${NUM}|${NUM}\\s*${L}?\\s*outer\\s*radius`);
  const device = /extensometer/.test(t) ? "extensometer" : /strain\s*ga(?:u|)ge/.test(t) ? "strain gauge" : "";
  if (device) set("strain_device", device, `strain measured by ${device === "extensometer" ? "an extensometer" : "a strain gauge"}`);
  readOne("strain_length", "gauge length", `ga(?:u|)ge\\s*length${NAMED}${NUM}|${NUM}\\s*${L}?\\s*ga(?:u|)ge\\s*length|${NUM}\\s*${L}\\s*extensometer|extensometer${NAMED}${NUM}\\s*${L}|${NUM}\\s*${L}\\s*strain\\s*ga(?:u|)ge|strain\\s*ga(?:u|)ge${NAMED}${NUM}\\s*${L}`);

  const size = new RegExp(`${NUM}\\s*${L}?\\s*(?:x|×|by)\\s*${NUM}\\s*${L}`).exec(rest);
  if (size) {
    const [a, b] = [Number(size[1]), Number(size[2])];
    set("length", String(Math.max(a, b)), `length ${Math.max(a, b)} ${u.length}`);
    set("width", String(Math.min(a, b)), `width ${Math.min(a, b)} ${u.length}`);
  }
  // the size in plain words (ADR-0055 amendment 4): "250 mm long and 25 mm wide", "a length of 200 mm", "width 30 mm"; not a narrow
  // section's, a tab's or a hole's, which are read above
  const NOT_PART = String.raw`(?<!(?:narrow|section|tabs?|hole|fillet|gauge|gage)[^,.;]{0,24})`;
  if (!/\bnarrow\b/.test(t)) { // a dog-bone's sizes are its narrow section's as often as its own: only "x by y" reads them there
    readOne("length", "length", `${NOT_PART}(?<![\\w.])${NUM}\\s*${L}\\s*long\\b(?!\\s*tabs?)|${NOT_PART}\\blength${NAMED}${NUM}\\s*${L}`);
    readOne("width", "width", `${NOT_PART}(?<![\\w.])${NUM}\\s*${L}\\s*wide\\b|${NOT_PART}\\bwidth${NAMED}${NUM}\\s*${L}`);
  }
  const single = named;
  const tab = /no tabs?|without tabs?|tabless/.test(t) ? "0" : single(`${NUM}\\s*${L}\\s*tabs?|tabs?\\s*(?:of|=|:)?\\s*${NUM}`);
  if (tab !== undefined) set("tab_length", tab, tab === "0" ? "no tabs" : `${tab} ${u.length} tabs`);
  const hole = single(`${NUM}\\s*${L}\\s*(?:diameter\\s*)?hole|hole\\s*(?:diameter\\s*)?(?:of|=|:|ø)?\\s*${NUM}|[øØ]\\s*${NUM}`);
  if (hole) set("hole_diameter", hole, `hole ${hole} ${u.length}`);
  // the supports' distance in plain words too (ADR-0055 amendment 4): "two supports 80 mm apart", "rollers 60 mm apart", "pins 64 mm apart",
  // "simply supported over 88 mm"
  // "N mm span" is not read where the number is already a named size's: in "ply thickness 0.25 mm span 88 mm" the span is 88
  const SIZED = String.raw`(?<!(?:thickness|(?:each|per|every)\s+ply|width|length|diameter)\s*(?:of|=|:|is)?\s*)`;
  const span = single(`(?:support\\s*)?span\\s*(?:of|=|:)?\\s*${NUM}|${SIZED}(?<![\\w.])${NUM}\\s*${L}\\s*(?:support\\s*)?span|${SUPPORTS}\\b[^.;]{0,80}?\\b${NUM}\\s*${L}\\s*apart\\b|supported\\s+(?:over|across)\\s+${NUM}\\s*${L}`);
  if (span) set("span", span, `span ${span} ${u.length}`);
  // a ply's thickness however it is put: "0.2 mm per ply", "ply thickness 0.2 mm", "0.25 mm plies", "plies 0.15 mm thick", "each ply 0.25 mm"
  const thickness = single(`${NUM}\\s*${L}\\s*(?:thick\\s*)?(?:(?:per|each)\\s*)?(?:ply|plies)\\b|ply\\s*thickness\\s*(?:of|=|:)?\\s*${NUM}`
    + `|(?:each|every|per)?\\s*\\b(?:ply|plies)\\s*(?:of|are|is|=|:|at)?\\s*${NUM}\\s*${L}`);
  if (thickness) set("ply_thickness", thickness, `ply thickness ${thickness} ${u.length}`);

  const force = forceOf(t, F, L, rows.width);
  const travel = single(`${SIGNED}\\s*${L}\\s*(?:of\\s*)?(?:displacement|pull(?:ed)?|push(?:ed)?|stroke|travel|deflection|extension)|(?:displacement|pull(?:ed)?|push(?:ed)?|stroke|travel|deflection|extension|displaced?)\\s*(?:of|by|=|:)?\\s*${SIGNED}\\s*${L}`);
  if (travel) { rows.control = "displacement"; set("value", travel, `${travel} ${u.length} displacement`); }
  else if (force) {
    rows.control = "force";
    const line = force.per === undefined ? ""
      : ` (${force.per} ${u.force} per ${u.length} of width${force.across ? ` times the ${force.across} ${u.length} width` : ", the total written"})`;
    set("value", String(force.amount), `${force.amount} ${u.force} force${line}`);
  }
  return { rows, understood };
}

/** The force a message states (ADR-0055 amendment 4). A force per unit of width ("3 N per mm", "5 N/mm") is a line load, not
 * the force: the total the message writes beside it ("45 N in total") is taken, or else the line load times the width it states; with
 * neither, no force is read, rather than a total a width too small. `per` (and `across`, the width it was multiplied by) say a line load
 * was turned into the total. */
function forceOf(t: string, F: string, L: string, width: string | undefined): { amount: number; per?: number; across?: number } | null {
  const amountOf = (value: string, unit: string) => (THOUSANDS.test(unit) ? Number((Number(value) * 1000).toPrecision(12)) : Number(value));
  const PER = new RegExp(String.raw`^\s*(?:per|/|an?|(?:for\s+)?(?:every|each))\s*(?:${L}|unit)\b`); // "for every mm" too (ADR-0088 am. 11)
  const TOTAL_AFTER = /^\s*(?:in\s+(?:total|all)|total(?:led)?|overall|altogether|all\s+told)\b/;
  const TOTAL_BEFORE = /(?:\btotal(?:\s+(?:force|load))?|\bin\s+all)\s*(?:of|is|=|:)?\s*$/;
  const found = [...t.matchAll(new RegExp(`${SIGNED}\\s*(${F})\\b`, "g"))].map((m) => {
    const after = t.slice((m.index ?? 0) + m[0].length);
    const before = t.slice(Math.max(0, (m.index ?? 0) - 24), m.index ?? 0);
    return { amount: amountOf(m[1], m[2]), per: PER.test(after), total: TOTAL_AFTER.test(after) || TOTAL_BEFORE.test(before) };
  });
  const line = found.find((f) => f.per);
  if (!line) return found.length ? { amount: found[0].amount } : null;
  const total = found.find((f) => f.total && !f.per);
  if (total) return { amount: total.amount, per: line.amount };
  const across = Number(width);
  if (width && Number.isFinite(across) && across > 0)
    return { amount: Number((line.amount * across).toPrecision(12)), per: line.amount, across };
  return null;
}

/** How much "finer" and "coarser" change the element size (ADR-0088 amendment 2): half and twice. The engineer sees the size before and
 * after, and the setup check judges the mesh that follows. */
export const FINER = 0.5;
export const COARSER = 2;

/** The mesh as a message states it (ADR-0088 amendment 2): an element size written with its number ("2 mm elements", "element size 1.5",
 * "mesh of 3 mm"), or a step from the size the form holds, "finer" for half and "coarser" for twice. A written size wins over a step. With
 * no size on the form a step has nothing to start from, and `note` says so. Null when the message says nothing about the mesh. */
export function readMesh(text: string, form: StudioForm): { rows: StudioForm; understood: string[]; note: string | null } | null {
  const units = unitsOf(form);
  const u = unitLabels(units);
  const L = `(?:${LENGTH_WORDS[units] ?? LENGTH_WORDS[DEFAULT_UNITS]})`;
  const t = ` ${text.toLowerCase()} `;
  // a question about the mesh is not an edit of it ("would a finer mesh change this?"); "can you make it finer?" is a request
  if (/^\s*(?:why|what|where|which|how|would|should|does|do|did|is|are|will)\b/i.test(text) || (/\?\s*$/.test(text) && !/^\s*(?:can|could|please)\b/i.test(text))) return null;
  const written = new RegExp(`\\belement\\s*(?:size|length)s?\\s*(?:of|=|:|is|to|at)?\\s*${NUM}`).exec(t)
    ?? new RegExp(`\\bmesh(?:\\s*size)?\\s*(?:of|=|:|is|to|at)?\\s*${NUM}`).exec(t)
    ?? new RegExp(`${NUM}\\s*${L}\\s*(?:elements?|mesh)\\b`).exec(t)
    // Abaqus's words for the same size (ADR-0110): "seed 2 mm", "global seed of 1.5", "approximate global size 3", "seed the part at 2"
    ?? new RegExp(`\\b(?:approximate\\s+)?(?:global\\s+)?(?:seed(?:s|ing)?|global\\s+size)(?:\\s+(?:size|the\\s+(?:part|mesh|model|edges?|coupon|plate)))?\\s*(?:of|=|:|is|to|at|with)?\\s*${NUM}`).exec(t);
  if (written && Number(written[1]) > 0) {
    const size = String(Number(written[1]));
    return { rows: { element_size: size }, understood: [`element size ${size} ${u.length}`], note: null };
  }
  const finer = /\b(?:finer|refine[sd]?|refining|denser|smaller elements|more elements|twice as fine|hal(?:f|ve) the (?:mesh|element)(?: size)?)\b/.test(t);
  const coarser = /\b(?:coarser|coarsen(?:s|ed)?|coarsening|bigger elements|larger elements|fewer elements|twice as coarse|double the (?:mesh|element)(?: size)?)\b/.test(t);
  if (finer === coarser) return null; // neither, or both: nothing is guessed
  const now = Number((form.element_size ?? "").trim());
  if (!(form.element_size ?? "").trim() || !Number.isFinite(now) || now <= 0) {
    return { rows: {}, understood: [], note: `No element size is stated yet, so there is nothing to make ${finer ? "finer" : "coarser"}. State one, for example “2 ${u.length} elements”.` };
  }
  const size = String(Number((now * (finer ? FINER : COARSER)).toPrecision(4)));
  return { rows: { element_size: size }, understood: [`element size ${size} ${u.length} (${finer ? "half of" : "twice"} ${now} ${u.length})`], note: null };
}

/** A message applied to the form: read in the coupon's system, or in the one its lengths and forces are in (`statedSystem`) when nothing
 * dimensioned is stated yet or the message asks to switch (which clears the dimensioned rows, named in `note`); a message in another
 * system while rows are filled changes nothing and says why, so no number is read in the wrong units (ADR-0003). A message that mixes the
 * two systems keeps the coupon's, and its numbers in other units are left unread and said (ADR-0061 amendment 2). */
/** One ply's angle stated by its number: "change ply 3 to 30 degrees", "ply 2 = -45°", "ply 3 at 30°" (ADR-0121 amendment 5). Only a ply
 * the layup holds is read, never a layup's notation; in a symmetric layup ply 6 of 8 is the mirror of ply 3 and fills its row. */
const PLY_ANGLE = [
  /\bply\s*#?\s*(\d{1,2})(?:'s)?(?:\s+angle)?\s*(?:to|=|:|->|→)\s*([+\-−]?\d+(?:\.\d+)?)(?![\d.])(?!\s*(?:mm|in|m|n|kn|lbf|mpa|psi|ksi)\b)/i,
  /\bply\s*#?\s*(\d{1,2})\s+(?:at\s+|is\s+)?([+\-−]?\d+(?:\.\d+)?)\s*(?:°|deg(?:rees?|s)?\b)/i,
];
export function readPlyAngle(text: string, form: StudioForm): { rows: StudioForm; understood: string[] } | null {
  if (/\[/.test(text)) return null; // a layup's notation states every ply
  const match = PLY_ANGLE.map((pattern) => pattern.exec(text)).find((m): m is RegExpExecArray => m !== null);
  if (!match) return null;
  const plies = pliesOf(form);
  const count = plies.length * (form.symmetric === "yes" ? 2 : 1);
  const n = Number(match[1]);
  const angle = Number(match[2].replace("−", "-"));
  if (!Number.isFinite(angle) || Math.abs(angle) > 90 || n < 1 || n > count) return null;
  const row = n <= plies.length ? n : count + 1 - n;
  const value = String(angle);
  const mirror = form.symmetric === "yes" ? ` and its mirror, ply ${count + 1 - row}` : "";
  return { rows: { [`ply_${row}`]: value }, understood: [`ply ${row}: ${value}°${mirror}`] };
}

/** A standard the message names that is not in our list ("use ASTM D5766", "use ASTM D7264"): said, since the coupon then runs under no
 * standard (ADR-0089 amendments 9 and 10); the test it names is read as any test is. */
function unlistedStandard(text: string): string | null {
  const code = /\b(?:astm\s*)?([cd]\d{4}m?)\b/i.exec(text)?.[1].toLowerCase();
  if (!code || STANDARDS.some((p) => p.aliases.includes(code))) return null;
  const test = readMessage(text).rows.test;
  const runs = test === OPEN_HOLE_TEST || test === "three-point bending" ? ", so the coupon runs under no standard" : "";
  return `ASTM ${code.toUpperCase().replace(/M$/, "")} isn't in our list of standards yet${runs}.`;
}

export function applyMessage(form: StudioForm, text: string): { rows: StudioForm; understood: string[]; note: string | null } {
  const current = unitsOf(form);
  const named = isSwitchRequest(text) ? unitsNamed(text) : statedSystem(text, current);
  if (named === null || named === current) {
    const read = keepsItsTest(form, text, readMessage(text, current, form.test === PLATE_TEST));
    // a coupon with no test yet takes the test its statement makes without naming it (the rewording bank, ADR-0121 amendment 18)
    const implied = read.rows.test || (form.test ?? "").trim() ? null : impliedTest(text);
    if (implied) { read.rows.test = implied; read.understood.unshift(`test: ${implied}`); }
    const mesh = readMesh(text, form); // the mesh is read against the form: "finer" starts from the size it holds (ADR-0088 amendment 2)
    const ply = readPlyAngle(text, form);
    return { rows: { ...read.rows, ...mesh?.rows, ...ply?.rows }, understood: [...read.understood, ...(mesh?.understood ?? []), ...(ply?.understood ?? [])],
      note: [read.said, mesh?.note ?? unlistedStandard(text) ?? [otherSystemNote(text, current), casesNote(text)].filter(Boolean).join(" ")].filter(Boolean).join(" ") || null };
  }
  const stated = statedDimensioned(form);
  if (stated.length && !isSwitchRequest(text)) {
    return { rows: {}, understood: [], note: `That names ${unitWords(named)}, but this coupon is stated in ${unitWords(current)}. Say “switch to ${unitWords(named)}” `
      + `to restate it (its ${stated.length} dimensioned row${stated.length === 1 ? "" : "s"} would be cleared), or type the values in ${unitWords(current)}.` };
  }
  const switched = switchUnits(form, named);
  const read = keepsItsTest(switched.form, text, readMessage(text, named, form.test === PLATE_TEST));
  const rows: StudioForm = { units: named, element_size: switched.form.element_size, ...Object.fromEntries(switched.cleared.map((key) => [key, ""])), ...read.rows };
  const labels = switched.cleared.map((key) => labelOf(key, current).replace(/ \(.*\)$/, ""));
  const cleared = switched.cleared.length ? `Now stated in ${unitWords(named)}; cleared ${labels.join(", ")}: give them again in ${unitWords(named)}.` : null;
  const note = [read.said, cleared, otherSystemNote(text, named), casesNote(text)].filter(Boolean).join(" ") || null;
  return { rows, understood: [`units: ${unitWords(named)}`, ...read.understood], note };
}

/** What the chat says of numbers typed in a unit other than the coupon's own (ADR-0061 amendments 1 and 2): which were not read, and the
 * ways on: in the coupon's units, or, for a number of the other system, a switch of system. */
export function otherSystemNote(text: string, units: string): string | null {
  const { values, across, allAcross } = otherSystemValues(text, units);
  if (!values.length) return null;
  const other = isUsUnits(units) ? "mm-MPa" : "in-psi";
  const listed = [...new Set(values)];
  const which = allAcross ? ` (${isUsUnits(units) ? "SI" : "US"} units)` : "";
  const way = across ? `, or say “switch to ${unitWords(other)}” to restate the coupon` : "";
  return `Not read: ${listed.join(", ")}${which}. This coupon is stated in ${unitWords(units)}, and the page converts `
    + `nothing: give ${listed.length === 1 ? "it" : "them"} in those units${way}.`;
}

/** The example sizes, loads and nose travels the chat offers as one click, per system: stated figures, not conversions. */
export const SIZE_CHIPS: Record<string, { words: string; rows: StudioForm }> = {
  "mm-MPa": { words: "250 × 25 mm, 56 mm tabs (the example's size)", rows: { length: "250", width: "25", tab_length: "56", size_from: "the public IM7/8552 example" } },
  "m-Pa": { words: "0.25 × 0.025 m, 0.056 m tabs (the example's size)", rows: { length: "0.25", width: "0.025", tab_length: "0.056", size_from: "the public IM7/8552 example" } },
  "in-psi": { words: "10 × 1 in, 2.2 in tabs (ASTM D3039 proportions)", rows: { length: "10", width: "1", tab_length: "2.2", size_from: "the proportions of ASTM D3039" } },
  "in-ksi": { words: "10 × 1 in, 2.2 in tabs (ASTM D3039 proportions)", rows: { length: "10", width: "1", tab_length: "2.2", size_from: "the proportions of ASTM D3039" } },
};
/** The same for an open-hole coupon (ADR-0089 amendment 9): the proportions of ASTM D5766, a 36 mm strip with a 6 mm hole, as stated figures. */
export const OPEN_HOLE_SIZE_CHIPS: Record<string, { words: string; rows: StudioForm }> = {
  "mm-MPa": { words: "300 × 36 mm, 50 mm tabs, 6 mm hole (ASTM D5766 proportions)",
    rows: { length: "300", width: "36", tab_length: "50", hole_diameter: "6", size_from: "the proportions of ASTM D5766" } },
  "m-Pa": { words: "0.3 × 0.036 m, 0.05 m tabs, 0.006 m hole (ASTM D5766 proportions)",
    rows: { length: "0.3", width: "0.036", tab_length: "0.05", hole_diameter: "0.006", size_from: "the proportions of ASTM D5766" } },
  "in-psi": { words: "12 × 1.5 in, 2 in tabs, 0.25 in hole (ASTM D5766 proportions)",
    rows: { length: "12", width: "1.5", tab_length: "2", hole_diameter: "0.25", size_from: "the proportions of ASTM D5766" } },
  "in-ksi": { words: "12 × 1.5 in, 2 in tabs, 0.25 in hole (ASTM D5766 proportions)",
    rows: { length: "12", width: "1.5", tab_length: "2", hole_diameter: "0.25", size_from: "the proportions of ASTM D5766" } },
};
/** The size chip of the coupon's test: an open-hole coupon's has its hole. */
export const sizeChipOf = (form: StudioForm, units: string) => (form.test === OPEN_HOLE_TEST ? OPEN_HOLE_SIZE_CHIPS : SIZE_CHIPS)[units];
export const LOAD_CHIPS: Record<string, { words: string; control: string; value: string }[]> = {
  "mm-MPa": [{ words: "Displacement 1 mm", control: "displacement", value: "1" }, { words: "Displacement 0.5 mm", control: "displacement", value: "0.5" },
             { words: "Force 10 kN", control: "force", value: "10000" }],
  "m-Pa": [{ words: "Displacement 0.001 m", control: "displacement", value: "0.001" }, { words: "Displacement 0.0005 m", control: "displacement", value: "0.0005" },
           { words: "Force 10 kN", control: "force", value: "10000" }],
  "in-psi": [{ words: "Displacement 0.04 in", control: "displacement", value: "0.04" }, { words: "Displacement 0.02 in", control: "displacement", value: "0.02" },
             { words: "Force 2000 lbf", control: "force", value: "2000" }],
  "in-ksi": [{ words: "Displacement 0.04 in", control: "displacement", value: "0.04" }, { words: "Displacement 0.02 in", control: "displacement", value: "0.02" },
             { words: "Force 2000 lbf", control: "force", value: "2000" }],
};
export const PUSH_CHIPS: Record<string, string[]> = { "mm-MPa": ["1", "2", "5"], "m-Pa": ["0.001", "0.002", "0.005"], "in-psi": ["0.04", "0.08", "0.2"], "in-ksi": ["0.04", "0.08", "0.2"] };

/** The coupon in a line, for the summary card: only what is stated, in the units it is stated in. */
export function couponLines(form: StudioForm): [string, string][] {
  const material = form.library ? libraryOptions.find((m) => m.id === form.library)?.name ?? form.library : form.own_name;
  const plies = pliesOf(form);
  const count = plies.length * (form.symmetric === "yes" ? 2 : 1);
  const units = unitsOf(form);
  const u = unitLabels(units);
  const size = form.length && form.width ? `${form.length} × ${form.width} ${u.length}` : "";
  const extra = isBending(form)
    ? [form.span && `span ${form.span} ${u.length}`, form.test === FOUR_POINT_TEST && form.load_span && `noses ${form.load_span} ${u.length} apart`].filter(Boolean).join(", ")
    : [form.tab_length && (form.tab_length === "0" ? "no tabs" : `${form.tab_length} ${u.length} tabs`), form.test === OPEN_HOLE_TEST && form.hole_diameter && `Ø${form.hole_diameter} ${u.length} hole`].filter(Boolean).join(", ");
  const load = form.value ? (form.control === "force" ? `${form.value} ${u.force} force` : `${form.value} ${u.length} ${isBending(form) ? "nose travel" : "displacement"}`) : "";
  return [
    ["Units", unitWords(units)],
    ["Test", form.test],
    ["Material", material ?? ""],
    ["Layup", plies.length ? `${layupNotation(form)}, ${count} plies` : ""],
    ["Size", [size, extra].filter(Boolean).join(", ")],
    ["Load", load],
  ];
}
