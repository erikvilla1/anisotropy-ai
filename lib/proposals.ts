/**
 * The model proposes, the engineer confirms (ADR-0088): the rows each chat offers a message to fill, what the model may see of the problem,
 * and the proposals the engineer ticked turned into the rows or the draft. The API's source guard has already kept only values the
 * engineer's own words write; nothing here converts a unit or computes a value (ADR-0001, ADR-0002), and a value enters only once ticked.
 */
import { CONDITIONS, conditionOf } from "./conditions";
import { enabledWords, isRowEnabled } from "./enabled-tests";
import {
  blankOwn, CONSTANT_NAMES, hasCondition, isReportUnits, LOAD_NAMES, REPORT_SYSTEMS, systemUnit, type ConstantName, type Kind, type LaminateDraft,
  type LoadName, type Quantity,
} from "./laminate-chat";
import { asksOfStatement } from "./ask-words";
import { expandLayup } from "./layup";
import { layupNotation, layupRows, parseWrittenLayup, pliesOf, TEST_CHOICES } from "./studio-chat";
import { testsTaking } from "./run-rows";
import { fieldByKey, fields, libraryOptions, PLATE_TEST, PLY_KEYS, unitLabels, unitsOf, type StudioForm } from "./studio-form";
import type { OfferedRow, PlateOffer, Proposal, ProposalAnswer, ProposalRequest, UnreadPart } from "./studio-api";
import { DOF_WORDS, ownRegions, SINE_WORDS, type PlateLists, type PlateLoad } from "./studio-plate";

/** Rows the model never sees: who filled the form in, notes, sources and names, the team's own model and data (R-11). */
const HIDDEN = new Set(["filled_by", "date", "notes", "size_from", "team_model", "test_data", "material_code", "layup_code", "tab_material", "own_name",
  "own_source"]);
const hidden = (key: string) => HIDDEN.has(key) || key.startsWith("name_") || key.startsWith("mesh_") || /^ply_\d+$/.test(key);

/** Why nothing was proposed for a part of the message, in the page's words (ADR-0088 amendment 1). The model names the reason and
 * quotes the engineer; it phrases nothing here. The same words on every page, so no example of one page's rows (amendment 6). */
const UNREAD_WORDS: Record<UnreadPart["reason"], string> = {
  not_offered: "not something you can set here yet",
  no_value: "says what to change but not what to set it to; say that too",
  refers_back: "each message is read on its own, so say the whole change",
  not_read: "a step could not read it as written: set it on the page or say it again, and nothing runs without it",
  past_job: "nothing is copied from a past job, so write out what you want here",
  check_values: "not made yet: the finite element check also needs the width to model and the Poisson's ratio of each adherend and of the adhesive; ask for it with those",
  not_used: "not used in this answer",
  held_already: "taken as what the joint already has",
  no_factor: "not counted in this answer",
  factor_stated: "a factor of safety, not counted",
  fracture_energy: "not used: this calculation takes no fracture energy or toughness",
  no_strengths: "not worked until the strengths and fracture energies of the plies' material are stated: state them on the page, then ask again",
  not_planned: "this plan does not answer it; ask it on its own once this is worked",
};
export type UnreadLine = { quote: string; words: string };
/** The most of an unread quote a card shows: a whole paragraph is known by its opening (ADR-0144 amendment 33). */
const QUOTE_SHOWN = 160;
export const shortened = (quote: string) => quote.length <= QUOTE_SHOWN ? quote : `${quote.slice(0, QUOTE_SHOWN).replace(/\s+\S*$/, "")} …`;
/** A result asked for that no page works out yet: "what load does it fail at, and how?", or the result named with no value beside it. */
const asksResult = (p: UnreadPart): boolean => p.reason === "not_offered" && (asksOfStatement(p.quote) || !/\d/.test(p.quote));
/** What was asked and a plan does not answer, which its card keeps saying once it is approved and done: the answer beside it is not all
 * that was asked (ADR-0144 amendment 33), whether another plan could answer it or none does yet (amendment 35). A value the answer does not
 * use stays too, as does a fracture energy, and a factor of safety it does not count, which changes how the answer is read (ADR-0236 amendment 7). The other lines, a value
 * no page takes among them, are choices to make before the approval. */
export const leftUnanswered = (parts: UnreadPart[]): UnreadPart[] => parts.filter((p) => ["not_planned", "check_values", "not_used", "held_already", "no_factor", "no_strengths", "fracture_energy"].includes(p.reason) || asksResult(p));
/** What is said of a question no page answers yet: it sets nothing, so "set" is not its word (ADR-0144 amendment 35). */
export const NOT_WORKED_OUT = "not worked out here yet, so it is not in the answer";
/** What a conversation says of every part of a message its answer leaves out (ADR-0144 amendment 38): asking is the approval there, so no
 * card has shown them before the answer. A result is not worked out yet, and a value is one the answer does not use. */
export const NOT_USED = "not used in this answer";
export const notAnswered = (parts: UnreadPart[]): UnreadLine[] => unreadLines(parts).map((line, k) => {
  const part = parts[k];
  return part.reason !== "not_offered" || line.words === NOT_USED_THROUGH ? line : { ...line, words: asksResult(part) ? NOT_WORKED_OUT : NOT_USED };
});
/** A ply's properties through the thickness, which no page uses: each ply is taken in plane stress (ADR-0088 amendment 9). The transverse
 * shear moduli G13 and G23 are not among them: a shell takes them. */
const THROUGH_THICKNESS = /(?<![a-z0-9])(?:e3|e33|nu13|nu23|ν13|ν23|v13|v23)(?![a-z0-9])/i;
const IN_PLANE = /(?<![a-z0-9])(?:e1|e2|e11|e22|g12|g13|g23|nu12|ν12|v12)(?![a-z0-9])/i;
export const NOT_USED_THROUGH = "not used: each ply is taken in plane stress, which needs no modulus or Poisson's ratio through the thickness";
export const unreadLines = (parts: UnreadPart[]): UnreadLine[] => parts.map((p) => ({ quote: shortened(p.quote),
  words: p.reason === "not_offered" && THROUGH_THICKNESS.test(p.quote) && !IN_PLANE.test(p.quote) ? NOT_USED_THROUGH
    : p.reason === "not_offered" && asksOfStatement(p.quote) ? NOT_WORKED_OUT : UNREAD_WORDS[p.reason] }));
/** What a card that makes the coupon a plate says of the words it could not set yet (ADR-0088 amendment 9): once the plate is applied the
 * message is read again, and the plate's edges and face take the supports and loads a coupon has no place for. */
export const PLATE_LATER = "read again once you apply the plate: its edges and its face take the supports and loads";
export function plateLater(lines: UnreadLine[], answer: Pick<ProposalAnswer, "proposals">, form: { test?: string }): UnreadLine[] {
  const becomes = form.test !== PLATE_TEST && answer.proposals.some((p) => p.key === "test" && p.value === PLATE_TEST);
  return becomes ? lines.map((l) => (l.words === UNREAD_WORDS.not_offered ? { ...l, words: PLATE_LATER } : l)) : lines;
}

// ----------------------------------------------------------------------------------------------- the coupon

/** The choice rows a coupon message may set, with the form's words as the choices. Units stay with the chat's own switch (ADR-0061). */
const COUPON_CHOICES = ["test", "standard", "specimen", "material_kind", "symmetric", "criteria", "strain_device", "grips", "region"];
/** Number rows the panels hold but a message is not offered: the mesh's own controls and the tab's bevel angle, a pure number in degrees. */
const COUPON_NUMBERS_LEFT = new Set(["value", "hole_ring", "hole_growth", "tab_bevel"]);
const testTitle = (word: string) => word === PLATE_TEST ? PLATE_TITLE : TEST_CHOICES.find((c) => c.test === word)?.title ?? word;
/** The plate as the Test row offers it to the model, and what the row takes where a plate is among its choices (ADR-0088 amendment 9). */
const PLATE_TITLE = "Plate, held and loaded on the edges or the face you name";
export const TEST_TAKES = "the kind of model; a plate is held and loaded where the message says, on its edges or face, such as a plate simply "
  + "supported on its edges under a pressure";

/** What the Ply thickness row takes, said to the model, as the plan's rows say it (ADR-0046 amendment 10, ADR-0088 amendment 4). */
export const PLY_THICKNESS_TAKES = "one thickness for every ply, or one per ply row, bottom first, split by commas; a total thickness is proposed "
  + "as written, quoting the words that call it the total or answering a question asking for it";
/** What the layup row takes, said to the model (ADR-0088 amendment 7): one whole layup as written, and a stack listed whole is not mirrored. */
export const LAYUP_TAKES = "one whole layup as written, bottom ply first: notation such as [0/90]2s, or every ply listed such as 0, 90, 90, 0, which is not symmetric";
/** What the force row takes, said to the model (ADR-0088 amendment 8): a load per unit of width as written, which the API makes the total. */
export const FORCE_TAKES = "the total force; a load given per unit of width is proposed as written with its unit, such as 4 with N/mm, and is multiplied by the width";

/** How a proposal was written, said beside it on the card when the API changed it: a unit converted within its system, a force per unit
 * of width made the total (ADR-0088 amendment 8), a total thickness split over the plies, and angles from x turned into the page's count
 * from y, the length (amendment 9). Undefined when it stands as written. */
export function proposalNote(p: Proposal): string | undefined {
  if (p.from_axis === "x")
    return `your angles count from x (written ${p.written_value}); this page counts them from y, along the length, so each turns by 90°: 0 becomes 90`;
  if (p.over_plies) return `written ${p.written_value} ${p.written_unit ?? p.unit ?? ""}`.trimEnd() + `, the total over ${p.over_plies} plies of equal thickness`;
  if (p.written_unit && p.written_unit !== p.unit) return `written ${p.written_value} ${p.written_unit}${p.across ? ` across the ${p.across} width` : ""}`;
  return undefined;
}

/** An own material's constants in words beside their symbols, so the card says what "F1t" is (criterion 8 of ADR-0121). */
const OWN_WORDS: Record<string, string> = {
  own_E1: "stiffness along the fibres", own_E2: "stiffness across the fibres", own_G12: "in-plane shear stiffness",
  own_nu12: "Poisson's ratio", own_F1t: "tensile strength along the fibres", own_F1c: "compressive strength along the fibres",
  own_F2t: "tensile strength across the fibres", own_F2c: "compressive strength across the fibres", own_F6: "in-plane shear strength",
};
/** The name a proposal's line goes by on the card: its row's label without the unit; a ply thickness per ply row says so. */
export function proposalLabel(p: { key: string; label: string; value: string }): string {
  const label = p.label.replace(/ \([^)]*\)$/, "");
  if (OWN_WORDS[p.key]) return `${label}, ${OWN_WORDS[p.key]}`;
  return p.key === "ply_thickness" && p.value.includes(",") ? `${label}, each ply row from the bottom` : label;
}

/** The rows a coupon message is offered: its choices, its numbers each in the unit of the coupon's system, the layup as a notation, and the
 * loading as a displacement or a force (each sets the loading type with the value). With `all` false (ADR-0089) the choices are the
 * enabled tests, standards and material kinds only, and the hidden tests' own rows are not offered: the API's guard then drops any
 * proposal outside them. Nor is a row no offered test's run takes (ADR-0144 amendment 44): its value would be shown and never used. */
export function couponOffer(form: StudioForm, all = true, plates = false): Pick<ProposalRequest, "rows" | "form"> {
  const labels = unitLabels(unitsOf(form));
  const rows: OfferedRow[] = [];
  const offered = (key: string) => isRowEnabled(key, all) && (all || testsTaking(key, form).length > 0);
  for (const key of COUPON_CHOICES) {
    const field = fieldByKey[key];
    if (!offered(key)) continue;
    if (!field) continue;
    // a plate is offered wherever the tree offers it (ADR-0089 amendment 8), so a plate stated in words is proposed as one (ADR-0088 amendment 9)
    const words = [...enabledWords(key, field.words, all), ...(key === "test" && plates && !enabledWords(key, field.words, all).includes(PLATE_TEST) ? [PLATE_TEST] : [])];
    if (!words.length) continue;
    rows.push({ key, label: field.label, kind: "choice", choices: words.map((w) => ({ value: w, label: key === "test" ? testTitle(w) : w })),
      ...(key === "test" && words.includes(PLATE_TEST) ? { takes: TEST_TAKES } : {}) });
  }
  rows.push({ key: "library", label: "Library material", kind: "choice", choices: libraryOptions.map((m) => ({ value: m.id, label: m.name })) });
  rows.push({ key: "layup", label: "Layup, in laminate notation, bottom ply first", kind: "notation", takes: LAYUP_TAKES });
  // each stated ply's angle, so "change ply 3 to 30 degrees" has a row to fill (ADR-0121 amendment 5); a symmetric layup's mirror follows
  const mirror = form.symmetric === "yes" ? ", its mirror with it" : "";
  pliesOf(form).forEach((_, i) => rows.push({ key: `ply_${i + 1}`, label: `Ply ${i + 1} angle, counted from the bottom${mirror}`, kind: "angle" }));
  for (const field of fields) {
    if (field.kind !== "number" || COUPON_NUMBERS_LEFT.has(field.key) || hidden(field.key) || !offered(field.key)) continue;
    if (field.key === "ply_thickness") { // one thickness, or one per ply row when the plies differ (ADR-0046 amendment 10, ADR-0088 amendment 4)
      rows.push({ key: field.key, label: `Ply thickness (${labels.length})`, kind: "numbers", unit: labels.length, takes: PLY_THICKNESS_TAKES, positive: true });
      continue;
    }
    if (field.unit === "length" || field.unit === "stress") rows.push({ key: field.key, label: field.labels?.[unitsOf(form)] ?? field.label, kind: "number", unit: labels[field.unit] });
    else if (field.unit === null) rows.push({ key: field.key, label: field.label, kind: "number" });
  }
  // the loading is an amount; the test sets its direction: the grip pulls, a compression coupon is pushed, a bending nose pushes down (ADR-0088 amendment 5)
  rows.push({ key: "displacement", label: `Displacement applied, the grip's or the nose's travel (${labels.length})`, kind: "number", unit: labels.length, positive: true });
  rows.push({ key: "force", label: `Force applied (${labels.force})`, kind: "number", unit: labels.force, positive: true, takes: FORCE_TAKES });
  const view: Record<string, string> = {};
  for (const [key, value] of Object.entries(form)) if (value.trim() && !hidden(key)) view[key] = value;
  const layup = layupNotation(form);
  if (layup) view.layup = layup;
  return { rows, form: view };
}

/** The rows the ticked proposals fill: a layup into the ply rows, a displacement or a force into the loading; and what could not be read. */
/** Whether a proposal would set only what the coupon already holds: read again on a plate, such a row is left off the card. */
export function alreadySet(form: StudioForm, p: Proposal): boolean {
  const { rows, notes } = couponRowsFrom([p]);
  const keys = Object.keys(rows);
  return !notes.length && keys.length > 0 && keys.every((key) => (form[key] ?? "") === rows[key]);
}

export function couponRowsFrom(accepted: Proposal[]): { rows: StudioForm; notes: string[] } {
  const rows: StudioForm = {};
  const notes: string[] = [];
  // a layup is applied last, so its own mirror wins over a Symmetric row ticked beside it: a stack listed whole is not mirrored again
  const layups = accepted.filter((p) => p.key === "layup");
  for (const p of [...accepted.filter((p) => p.key !== "layup"), ...layups]) {
    if (p.key === "layup") {
      // as written, brackets or none: "[0/90]2s", "0, 90, 90, 0" (ADR-0088 amendment 7), the API's own reading of what it kept
      const layup = parseWrittenLayup(p.value);
      if (layup) Object.assign(rows, layupRows(layup));
      else notes.push(`Layup ${p.value}: not a layup the page reads, or more plies than its ${PLY_KEYS.length} rows; write each ply's angle bottom first, such as 0, 90, 90, 0 or [0/90]s.`);
    } else if (p.key === "displacement" || p.key === "force") {
      rows.control = p.key;
      rows.value = p.value;
    } else rows[p.key] = p.value;
  }
  return { rows, notes };
}

// ----------------------------------------------------------------------------------------------- the plate

/** What a plate offers a message besides its rows (ADR-0101): its own regions, those of the clicked element (`here`), the units a force
 * and a pressure are stated in, and which regions are already held and loaded. A box the engineer drew and named is not offered. */
export function plateOffer(form: StudioForm, lists: PlateLists, here: string[]): PlateOffer {
  const labels = unitLabels(unitsOf(form));
  const regions = ownRegions(form);
  const own = (names: string[]) => [...new Set(names)].filter((name) => regions.some((r) => r.name === name));
  return { regions, here: own(here), force_unit: labels.force, stress_unit: labels.stress,
    held: own(lists.supports.map((s) => s.region)), loaded: own(lists.loads.map((l) => l.region)) };
}

/** Whether a refused proposal is a load on the plate, by the key the API gives it ("load on Edge-Right"): never folded away on the card. */
export const isPlateLoad = (key: string): boolean => /^load\b/.test(key);

/** One line of the card per support and load kept (the card's own shape): what it does in the plate's words, and the words it came from. */
export type PlateLine = { id: string; label: string; value: string; unit: string; note?: string; quote: string };
export function plateLines(answer: Pick<ProposalAnswer, "supports" | "loads">): PlateLine[] {
  const dof = (d: number) => DOF_WORDS[d] ?? `direction ${d}`;
  const written = (value: string, unit: string | null, taken: string, takenUnit: string) =>
    (unit && (unit !== takenUnit || value.replace(/^[-+]/, "") !== taken.replace(/^-/, "")) ? `written ${value} ${unit}` : null);
  return [
    ...answer.supports.map((s, i) => ({ id: `support:${i}`, label: `Hold ${s.region}`, value: s.dofs.map(dof).join(", "), unit: "", quote: s.quote })),
    ...answer.loads.map((l, i) => {
      const notes = [l.working ?? written(l.written_value, l.written_unit, l.value, l.unit),
        l.kind === "pressure" && l.distribution === "sine" ? `the value${SINE_WORDS.replace(/its/g, "the area's")}` : null,
        l.kind === "pressure" ? "positive presses down on the plate" : l.sense === "tension" ? "tension: pulling outward from the edge"
          : l.sense === "compression" ? "compression: pushing in at the edge" : null].filter((n): n is string => n !== null);
      return { id: `load:${i}`, label: l.kind === "pressure" ? `Pressure on ${l.region}` : `Force on ${l.region}`, value: l.value,
        unit: l.kind === "pressure" ? l.unit : `${l.unit} along ${dof(l.dof ?? 3)}`, quote: l.quote, ...(notes.length ? { note: notes.join("; ") } : {}) };
    }),
  ];
}

/** The plate's lists with the ticked supports and loads added, each as a row of the Boundary conditions and loads panel. */
export function plateWith(lists: PlateLists, answer: Pick<ProposalAnswer, "supports" | "loads">, ticked: Set<string>): PlateLists {
  const supports = answer.supports.filter((_, i) => ticked.has(`support:${i}`)).map((s) => ({ region: s.region, dofs: [...s.dofs], value: "" }));
  const loads = answer.loads.filter((_, i) => ticked.has(`load:${i}`)).map((l): PlateLoad => (l.kind === "pressure"
    ? { region: l.region, kind: "pressure", pressure: l.value, ...(l.distribution === "sine" ? { distribution: "sine" as const } : {}) }
    : { region: l.region, kind: "force", dof: l.dof ?? 3, total: l.value }));
  return { ...lists, supports: [...lists.supports, ...supports], loads: [...lists.loads, ...loads] };
}

// ----------------------------------------------------------------------------------------------- the laminate

const PRESSURE: Record<ConstantName, boolean> = { E1: true, E2: true, G12: true, nu12: false, F1t: true, F1c: true, F2t: true, F2c: true, F6: true };
const KIND_OF_KEY: Record<string, Kind> = {
  E1: "modulus", E2: "modulus", G12: "modulus", F1t: "stress", F1c: "stress", F2t: "stress", F2c: "stress", F6: "stress", ply_thickness: "length",
  Nx: "N", Ny: "N", Nxy: "N", Mx: "M", My: "M", Mxy: "M", delta_T: "delta_T", alpha1: "alpha", alpha2: "alpha",
};
const DIMENSION_OF_KIND: Record<Kind, string> = {
  modulus: "pressure", stress: "pressure", length: "length", N: "force_per_length", M: "moment_per_length", delta_T: "temperature_change", alpha: "expansion",
};

/** The rows a laminate message is offered, every number with the dimension of its units (each value keeps the unit written; the API's
 * engine converts, ADR-0060), the conditions that are off, and the problem so far with no name or source. */
export function laminateOffer(draft: LaminateDraft): Pick<ProposalRequest, "rows" | "conditions" | "form"> {
  const number = (key: string, label: string): OfferedRow => (KIND_OF_KEY[key]
    ? { key, label, kind: "number", dimension: DIMENSION_OF_KIND[KIND_OF_KEY[key]] } : { key, label, kind: "number" });
  const rows: OfferedRow[] = [
    { key: "system", label: "Units the problem is stated in", kind: "choice", choices: REPORT_SYSTEMS.map((s) => ({ value: s.id, label: `${s.title}: ${s.detail}` })) },
    { key: "library", label: "Library material", kind: "choice", choices: libraryOptions.map((m) => ({ value: m.id, label: m.name })) },
    ...CONSTANT_NAMES.map((name) => number(name, PRESSURE[name] ? `${name}, a material constant` : "nu12, the major Poisson's ratio")),
    { key: "layup", label: "Layup, in laminate notation, bottom ply first", kind: "notation" },
    number("ply_thickness", "Ply thickness"),
    ...LOAD_NAMES.map((name) => number(name, `${name}, a ${name.startsWith("N") ? "force" : "moment"} per unit width`)),
    number("f12_star", "Tsai-Wu interaction f12*"),
    number("delta_T", "Temperature change, uniform (a cooling is negative)"),
    number("alpha1", "alpha1, thermal expansion along the fibres"),
    number("alpha2", "alpha2, thermal expansion across the fibres"),
  ];
  const conditions = CONDITIONS.filter((c) => c.product === "laminate" && !hasCondition(draft, c.id)).map((c) => ({ id: c.id, title: c.title, detail: c.detail }));
  const form: Record<string, string> = {};
  const q = (x: Quantity | null | undefined) => (x && x.value.trim() ? `${x.value} ${x.unit}`.trim() : "");
  if (draft.system) form.system = draft.system;
  if (draft.material && "library" in draft.material) form.library = draft.material.library;
  if (draft.material && "own" in draft.material) {
    for (const name of CONSTANT_NAMES) {
      const value = draft.material.own[name];
      const written = typeof value === "string" ? value.trim() : q(value);
      if (written) form[name] = written;
    }
  }
  if (draft.layup) form.layup = draft.layup.notation;
  if (q(draft.thickness)) form.ply_thickness = q(draft.thickness);
  for (const name of LOAD_NAMES) if (draft.loads && q(draft.loads[name])) form[name] = q(draft.loads[name]);
  if (draft.f12_star.trim()) form.f12_star = draft.f12_star.trim();
  if (q(draft.delta_T)) form.delta_T = q(draft.delta_T);
  if (draft.alphas) { if (q(draft.alphas.alpha1)) form.alpha1 = q(draft.alphas.alpha1); if (q(draft.alphas.alpha2)) form.alpha2 = q(draft.alphas.alpha2); }
  if (draft.conditions?.length) form.conditions = draft.conditions.join(", ");
  return { rows, conditions, form };
}

/** Whether a laminate row's number carries a unit (a pure number such as nu12 does not). */
export const laminateUnitNeeded = (key: string): boolean => key in KIND_OF_KEY;

/** The unit a laminate proposal takes: the one written, or with none written the system's for its kind; null with neither (pick the units first). */
export function laminateUnit(p: Proposal, system: string): string | null {
  if (p.unit) return p.unit;
  const kind = KIND_OF_KEY[p.key];
  if (!kind) return null;
  return isReportUnits(system) ? systemUnit(system, kind) : null;
}

/** The draft with the ticked proposals and conditions in it, each value with its unit as `laminateUnit` gives it, and what could not go in.
 * A temperature change or an expansion turns the temperature condition on with it, as the chat's own reading does (ADR-0087). */
export function laminateDraftFrom(draft: LaminateDraft, accepted: Proposal[], conditionIds: string[]): { next: LaminateDraft; notes: string[] } {
  const next: LaminateDraft = { ...draft };
  const notes: string[] = [];
  const of = (key: string) => accepted.find((p) => p.key === key);
  const system = of("system")?.value;
  if (system && isReportUnits(system)) next.system = system;
  const quantity = (p: Proposal): Quantity | null => {
    const unit = laminateUnit(p, next.system);
    if (unit === null) { notes.push(`${p.label}: no unit written; pick the units the problem is stated in first.`); return null; }
    return { value: p.value, unit };
  };
  const library = of("library");
  if (library) next.material = { library: library.value };
  const constants = CONSTANT_NAMES.filter((name) => of(name));
  if (constants.length) {
    const own = next.material && "own" in next.material ? { ...next.material.own } : blankOwn();
    let put = 0;
    for (const name of constants) {
      const p = of(name)!;
      if (name === "nu12") { own.nu12 = p.value; put += 1; }
      else { const value = quantity(p); if (value) { own[name] = value; put += 1; } }
    }
    if (put) next.material = { own }; // a typed material replaces a library one only once a constant goes in
  }
  const layup = of("layup");
  if (layup) {
    const expanded = expandLayup(layup.value);
    if (expanded.layup) next.layup = { notation: layup.value.replace(/\s+/g, ""), angles: expanded.layup.angles, symmetric: expanded.layup.symmetric };
    else notes.push(`Layup ${layup.value}: ${expanded.error}`);
  }
  const thickness = of("ply_thickness");
  if (thickness) { const value = quantity(thickness); if (value) next.thickness = value; }
  const loads = LOAD_NAMES.filter((name) => of(name));
  if (loads.length) {
    const merged: Partial<Record<LoadName, Quantity>> = { ...(next.loads ?? {}) };
    for (const name of loads) { const value = quantity(of(name)!); if (value) merged[name] = value; }
    const blank = (name: LoadName): Quantity => ({ value: "", unit: isReportUnits(next.system) ? systemUnit(next.system, name.startsWith("N") ? "N" : "M") : "" });
    next.loads = Object.fromEntries(LOAD_NAMES.map((name) => [name, merged[name] ?? blank(name)])) as Record<LoadName, Quantity>;
  }
  const f12 = of("f12_star");
  if (f12) next.f12_star = f12.value;
  const conditions = new Set([...(next.conditions ?? []), ...conditionIds.filter((id) => conditionOf(id)?.product === "laminate")]);
  const deltaT = of("delta_T");
  if (deltaT) { const value = quantity(deltaT); if (value) { next.delta_T = value; conditions.add("temperature"); } }
  const alphas = (["alpha1", "alpha2"] as const).map((name) => { const p = of(name); return p ? quantity(p) : null; });
  if (alphas[0] || alphas[1]) {
    const blank = { value: "", unit: "1e-6/degC" };
    next.alphas = { alpha1: alphas[0] ?? next.alphas?.alpha1 ?? blank, alpha2: alphas[1] ?? next.alphas?.alpha2 ?? blank };
    conditions.add("temperature");
  }
  if (conditions.size) next.conditions = [...conditions];
  return { next, notes };
}
