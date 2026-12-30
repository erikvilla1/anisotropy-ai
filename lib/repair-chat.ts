/**
 * The repair's chat (ADR-0136): what the page reads in a message by its own patterns, and how it answers. A change is read into the
 * engine's form (`RepairChange`, `engine/src/anisotropy_engine/repair/changes.py`) and a sweep into `RepairSweep`
 * (`repair/sweeps.py`), every number taken from the engineer's words with the unit as written, which the engine converts; the API
 * previews the change, or runs the sweep, before anything on the page changes. A question about the result is answered from the
 * report, the solved slice, the followed bond (ADR-0140) and the repair carried with its plies damaging (ADR-0141) the page already
 * holds, every number as the engine or the solver gave it; a question of why, how or what a thing is from the reference pages the API's search finds. A question that asks for a verdict is told the page gives none,
 * with what it does give. Nothing here computes a result. Pure: no React, no browser, so `tests/repair-chat.test.ts` runs it.
 */
import { asksWhatItShouldBe } from "./compare-view";
import {
  ADHESIVE_FIELDS, answerWords, BENDING, bondWords, cardAlone, elasticLimit, CARRIES_IS_NOT_THE_STRENGTH, COVER_FIELDS, DAMAGE_FIELDS, EXTERNAL_PATCH_FIELDS, FIRST_WORDS, inSentence, kindOf, carriedData, givesOf, givesOtherwise, LET_GO_IS_NOT_THE_STRENGTH, middleBreakWords,
  NOT_THE_STRENGTH, PANEL_FIELDS, PANEL_HOLDS, peakPlace, pliesNeedsWords, pliesNotChecked, pliesWords, plyBefore, plyName, REPAIR_UNIT_LABELS, repairVerdict, shown, sliceWords, unitsOf, unitText, valueAt,
  type BondReport, type PliesPlace, type PliesReport, type RepairDescription, type RepairField, type RepairKind, type RepairReport, type SliceReport, type SolveNeed,
} from "./repair";
import { levelNamed, askForNumber, quantitiesIn } from "./asked-level";
import { amountOnLoad, LOAD_FIGURE } from "./load-multiple";
import { factorPhrases, spaced } from "./factor-words";
import { numbersLeft } from "./numbers-left";
import { askedAgain, askedBeforeFactor, askedWithoutFactor, bareNumber, factorInFigures, factorLine, NOT_ONE_FACTOR, recordOf, saidFactor, saysFactor, SENTENCES, TYPICAL, WHICH_FACTOR, whichFactor, withFactorLine, withoutFactor, withoutNone, withoutUnread, type FactorSaid } from "./repair-safety";
import { countedAnswer, type RepairSafety } from "./repair-factor";
import { TURNED, YES_NO } from "./asked-of";
import { energiesTold, loadsLeftOut, askedAt, atLevel, levelOf, PULL, PUSH, putIn, STAYS_ELASTIC, withoutLoadAsked, type LevelSaid, type RepairAt } from "./repair-level";
import { energyFigures, isEnergy } from "./fracture-energy";
import { askApart, CHANGES_IT, ELASTIC_AT, loadIn, loadsSpelled, mayStateFactor, MORE_BEHIND, notALoad, OTHER_UNIT, PUT_ON, saidAsLoad, saidAsSize, shareAfter, sharedBefore, SPEAKS_OF_FACTOR, unfinished, unitApart } from "./repair-load";
import { askedStep, askedStress, inPlies, pliesWords as pliesNamed, stressWords, type AskedStress } from "./asked-stress";
import { ANSWERS, clauses, isQuestion, toldAndAsked } from "./ask-words";
import { NUMBER_SOURCE, readNumber } from "./numbers";
import { asksChangeToTry } from "./wing-suggestion";
import { asksSearch } from "./design-search";
import { repairWorking, type ShownWorking } from "./model-working";
import type { RepairPart } from "./repair-model";
import { asksWorking } from "./result-working";
import { repairOtherCase, repairOtherCaseLines, repairSolvedFor } from "./repair-other-case";
import { CHANGED, listed } from "./named-case";

/** Every way the repair's chat answers a message; `repair-plan` is a change or a sweep and another step in one sentence, planned by the
 * API where a model reads (ADR-0144, step 5). */
export const REPAIR_ROUTES = ["repair-change", "repair-sweep", "repair-result", "repair-reference", "repair-command", "repair-unread", "repair-plan", "repair-suggest", "repair-search"] as const;
export type RepairRoute = (typeof REPAIR_ROUTES)[number];

/** What a change may set, by the engine's names. */
export type RepairQuantity = "step_length" | "bondline" | "load" | "damage" | "cover_overlap" | "patch_overlap";
/** What a sentence may state of a strip's test or a ply that the page's own patterns do not read (ADR-0219): how the panel is held, the
 * gauge a test reads its strain over, and how a ply's fibres run. The planner states each as a typed step; with no model the page says
 * where each is set, and never starts a run that leaves them out. */
export type RepairSetup = "held" | "gauge" | "weave";
const HELD_WORDS = /\bgrip(?:s|ped|ping)?\b|\b(?:held|clamped|fixed|mounted|hold|clamp|fix|mount)\b[^,;.]*\b(?:at|by) (?:its|the|both) (?:two )?ends\b|\btest(?:ing)? (?:machine|frame)\b|\bheld flat\b|\bflat on its back face\b/;
const GAUGE_WORDS = /\b(?:strain )?(?:gauge|gage)s?\b|\bextensometers?\b/;
const GAUGE_STATED = /\b(?:put|place|add|use|attach|mount|fit|stick|bond)\b|\bread(?:s|ing)? (?:the )?strains?\b|\bmeasur\w* (?:the )?strains?\b|\bon the (?:back|front) face\b/;
const GAUGE_LENGTH = /(?<![\w.])\d+(?:[.,]\d+)*\s*(?:mm|cm|in(?:ch(?:es)?)?|m)(?![\w/])/;
const WEAVE_WORDS = /\bwoven\b|\bweaves?\b|\bfabrics?\b|\b(?:plain|twill|satin)[- ]weave\b|\b(?:ud|uni-?directional) (?:tapes?|plies|ply)\b|\btapes?\b(?= plies\b|\s*$)/;

/** What a statement says of a strip's test or a ply's weave (`RepairSetup`); none for a question, which asks of them. */
export function setupOf(text: string): RepairSetup[] {
  if (isQuestion(text) || DEFINING.test(text) || ASKING.test(text)) return [];
  const found: RepairSetup[] = [];
  if (HELD_WORDS.test(text)) found.push("held");
  if (GAUGE_WORDS.test(text) && (GAUGE_LENGTH.test(text) || GAUGE_STATED.test(text))) found.push("gauge");
  if (WEAVE_WORDS.test(text)) found.push("weave");
  return found;
}

/** What a sweep may vary: `steps` is the same plies grouped in every number of steps that divides them. */
export type SweepQuantity = "step_length" | "bondline" | "cover_overlap" | "patch_overlap" | "steps";
/** A change as the engine's `RepairChange` takes it. `unit` is the engine's spelling of the unit the message writes, or the message's
 * own word when the engine has none, which it then refuses in words; left out, the value is in the file's unit. */
export type RepairChange =
  | { action: "set"; quantity: RepairQuantity; value: number; unit?: string }
  | { action: "add_steps" | "remove_steps" | "set_steps"; count: number; angles?: number[] }
  | { action: "regroup" | "regroup_steps"; count: number };
/** A sweep as the engine's `RepairSweep` takes it: the range and the load are the message's, each in its unit as written. */
export type RepairSweep = { quantity: SweepQuantity; start?: number; end?: number; values?: number[]; unit?: string; load?: number; load_unit?: string; factor?: number };
/** What a question of the result asks for. */
export type RepairTopic = "shear" | "limit" | "elastic" | "peel" | "ply" | "plystress" | "first" | "forces" | "size" | "steps" | "layup" | "stated" | "verdict" | "bond" | "carries"
  | "analysis" | "working";

export type RepairAsk = RepairRead & {
  /** The message as typed, which a question of another case than the repair worked is told by (ADR-0136 amendment 13). */
  text?: string;
  /** The question is of the repair as its own message made it (`readPlannedAsk`): a plan stated it in values, or changed it ("doubled"). */
  made?: "stated" | "changed";
};
type RepairRead =
  /** A change: read whole (`change`), or not (`problem`, in the page's words, and whether it asks back rather than declines). */
  | { route: "repair-change"; change: RepairChange | null; problem: string | null; asks: boolean; panel?: string }
  /** A sweep: read whole, or not; `assumed` says what the page took when the message named no quantity. */
  | { route: "repair-sweep"; sweep: RepairSweep | null; problem: string | null; asks: boolean; assumed?: boolean }
  /** `onset` says a question of the bond's failure asks where or when it starts, not when the bond lets go; `failed` that a question of
   * the load the repair carries asks what had failed by then, and `crack` that it asks, yes or no, whether fibres break or the matrix
   * cracks. `times` is the multiple of the load a question names, `past` a question whether the adhesive is past its limit. */
  | { route: "repair-result"; topic: RepairTopic; field?: RepairField; panel?: string; load?: { value: number; unit?: string }; onset?: boolean; plies?: "yes-no" | "which";
      failed?: boolean; crack?: "fibre" | "matrix"; times?: number; past?: true;
      /** The factor of safety the message states, which `times` holds too, or "named" where it is not read (amendment 14). */
      safety?: FactorSaid;
      /** The words the load or the multiple asked for is read from (amendment 15). */
      level?: LevelSaid;
      /** What to ask where the multiple named is not read as one number. */
      unread?: string;
      /** A question of the load the bond or the repair carries that asks it under a push: only a pull is followed (ADR-0141 amendment 11). */
      pushed?: true;
      /** The stress of the plies a question names, the part whose plies they are, and the step a shear is asked in (amendment 7). */
      stress?: AskedStress; of?: "patch" | "cover" | "parent"; step?: number;
      /** The changes the message holds beside its question, in the person's words: each is said to wait, and none is dropped (amendment 14). */
      waits?: readonly string[] }
  /** A question of why, how or what a thing is: the reference pages answer it, beside the repair's own number on what it names. */
  | { route: "repair-reference"; topic: RepairTopic | null; safety?: FactorSaid; level?: LevelSaid; waits?: readonly string[] }
  | { route: "repair-command"; command: "solve" | "bond" | "plies" | "report" | "shape" | "undo"; level?: LevelSaid }
  /** Not read; `safety` where it speaks of a factor of safety, so that the page asks which one (amendment 14). */
  | { route: "repair-unread"; states?: readonly RepairSetup[]; safety?: FactorSaid }
  /** A change or a sweep and, in the same sentence, a sweep, the solve, the bond or an answer: the API plans it (ADR-0144, step 5). */
  | { route: "repair-plan" }
  /** One change to try, asked for: the engine's rules offer it, worked by hand on a copy (ADR-0165 amendment 1). */
  | { route: "repair-suggest" }
  /** A search of many repairs, asked for: the engine's rules combined round after round, the best 3 offered (ADR-0209). */
  | { route: "repair-search" };

export const QUANTITY_WORDS: Record<RepairQuantity | "steps", string> = {
  step_length: "the step length", bondline: "the bondline's thickness", load: "the load", damage: "the damage's diameter",
  cover_overlap: "the cover plies' overlap", patch_overlap: "the patch's overlap", steps: "the number of steps",
};
const QUANTITY_PANEL: Record<RepairQuantity, string> = {
  step_length: "repair-damage", bondline: "repair-adhesive", load: "repair-loads", damage: "repair-damage", cover_overlap: "repair-cover", patch_overlap: "repair-patch",
};
const EXAMPLE_VALUE: Record<RepairQuantity, [string, string]> = { // a value to show in an example, in millimetres and in inches
  step_length: ["10 mm", "0.5 in"], bondline: ["0.15 mm", "0.006 in"], load: ["150 N/mm", "800 lb/in"], damage: ["30 mm", "1 in"],
  cover_overlap: ["15 mm", "0.5 in"], patch_overlap: ["20 mm", "0.75 in"],
};

/** A message as the patterns read it: lower case, one space, typographic signs made plain. */
function plain(text: string): string {
  return text.toLowerCase().replace(/[’‘]/g, "'").replace(/[“”]/g, '"').replace(/[−–—]/g, "-").replace(/º/g, "°").replace(/\s+/g, " ").trim();
}

// ---------------------------------------------------------------------------------------------------- numbers and their units

/** A unit as the engine spells it (engine units.py); a unit the engine has no name for goes to it as written and is refused there. */
const ENGINE_UNIT: Record<string, string> = {
  mm: "mm", millimeter: "mm", millimeters: "mm", millimetre: "mm", millimetres: "mm", cm: "cm", m: "m", in: "in", inch: "in", inches: "in", '"': "in",
  "n/mm": "N/mm", "n/m": "N/m", "kn/m": "kN/m", "kn/mm": "kN/mm", "lb/in": "lb/in", "lbf/in": "lb/in", "lbs/in": "lb/in", "lb/inch": "lb/in", "lbf/inch": "lb/in",
  "lbs/inch": "lb/in", pli: "lb/in", "kip/in": "kip/in", "kips/in": "kip/in", psi: "psi", ksi: "ksi", msi: "Msi", mpa: "MPa", gpa: "GPa",
  "n/mm²": "MPa", "n/mm2": "MPa", "n/mm^2": "MPa", // a force over an area, by its unit's own name
};
const LENGTH_UNITS = new Set(["mm", "cm", "m", "in"]);
const LOAD_UNITS = new Set(["N/mm", "N/m", "kN/m", "kN/mm", "lb/in", "kip/in"]);
const NUMBER = `(${NUMBER_SOURCE})`; // read whole, as every page reads it: "1,200", "1 000", "1 1/2" (ADR-0139 amendment 9)
const UNIT = String.raw`(n\/mm(?:²|\^?2\b)|kn\/mm|kn\/m|n\/mm|n\/m|lbf?s?\/in(?:ch)?\b|kips?\/in\b|pli\b|millimet(?:er|re)s?\b|mm\b|cm\b|inch(?:es)?\b|in\b|"|ft\b|feet\b|foot\b|mils?\b|thou\b|microns?\b|µm|um\b|psi\b|ksi\b|msi\b|mpa\b|gpa\b|m\b|%|percent\b)`;
const VALUE = new RegExp(String.raw`(?<![\w./-])${NUMBER}\s*${UNIT}?`, "g");

type Written = { value: number; unit?: string; kind: "length" | "load" | "relative" | "other" | null; at: number; end: number };

/** Every number a message writes, each with the unit that follows it and where it stands. */
function written(text: string): Written[] {
  const found: Written[] = [], energies = energyFigures(text);
  for (const m of text.matchAll(VALUE)) {
    const value = readNumber(m[1]);
    if (!Number.isFinite(value)) continue;
    const word = m[2];
    const unit = word === undefined ? undefined : ENGINE_UNIT[word] ?? word;
    const more = word !== undefined && LOAD_UNITS.has(unit!) && (MORE_BEHIND.test(text.slice((m.index ?? 0) + m[0].length)) || isEnergy(energies, m.index ?? 0)); // "2 kN/m2", "2 N/mm/mm", "a toughness of 0.3 N/mm": no load per width
    const kind = more ? "other" : unit === undefined ? null : unit === "%" || unit === "percent" ? "relative" : LENGTH_UNITS.has(unit) ? "length" : LOAD_UNITS.has(unit) ? "load" : "other";
    found.push({ value, ...(unit === undefined ? {} : { unit }), kind, at: m.index ?? 0, end: (m.index ?? 0) + m[0].length });
  }
  return found;
}

const COUNT_WORDS: Record<string, number> = {
  a: 1, an: 1, one: 1, another: 1, single: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10,
};
const COUNT = String.raw`(\d+|another|single|one|two|three|four|five|six|seven|eight|nine|ten|an|a)`;
const countOf = (word: string): number => COUNT_WORDS[word] ?? Number(word);

// ---------------------------------------------------------------------------------------------------- what a message names

const BONDLINE = /\bbond\s*-?\s*lines?\b|\bglue\s*-?\s*lines?\b|\badhesive(?:'s)? (?:layer )?thickness\b|\bthickness of the (?:adhesive|bond|glue)\b|\badhesive layer\b|\b(?:thicker|thinner) adhesive\b/;
const STEP_LENGTH = /\bstep(?:'s)? lengths?\b|\blength of (?:each |the |a |every )?steps?\b|\b(?:each|every) step\b|\bledges?\b|\bstep (?:width|size)s?\b|\bsteps? (?:longer|shorter)\b|\b(?:longer|shorter) steps?\b/;
const OVERLAP = /\boverlaps?\b/;
const DAMAGE = /\b(?:damage|hole|deepest cut)(?:'s)?(?: diameter| size)?\b|\bdiameter\b/;
const LOAD = /\bload\b|\bloading\b|\bpull\b|\btension\b/;

/** One step or ledge named by its number or its place: "step 2", "the second step", "the deepest ledge". */
const NUMBERED_STEP = /\b(?:step|ledge)\s*(?:no\.?\s*|number\s+|#\s*)?(\d+|one|two|three|four|five|six)\b|\b(?:steps|ledges)\s+(\d+)\s*(?:,|and|&)\s*\d+\b/;
const PLACED_STEP = /\b(?:first|second|third|fourth|fifth|sixth|\d+(?:st|nd|rd|th)|last|other|deepest|widest|top|bottom|lowest|uppermost|outer(?:most)?|inner(?:most)?|middle)\s+(?:steps?|ledges?)\b/;
const EVERY_STEP = /\b(?:each|every|all(?: of)?(?: the)?)\s+(?:steps?|ledges?)\b/;
const BUT_ONE = /\b(?:except|but|apart from|other than)\b/;

/** Whether a message about a step's length names one step: "each step 10 mm" is every step, and a number with its unit is a length ("step 2 mm"). */
function namesOneStep(text: string, values: Written[]): boolean {
  if (EVERY_STEP.test(text)) return BUT_ONE.test(text);
  if (!values.some((v) => v.kind === "length") && /\b(?:pl(?:y|ies)|deg(?:rees?)?|angles?)\b|°/.test(text)) return false; // its plies, not its length
  const length = values.some((v) => v.kind === "length") || /\b(?:longer|shorter)\b/.test(text), numbered = text.match(NUMBERED_STEP);
  if (numbered) {
    const digits = numbered[1] ?? numbered[2], at = (numbered.index ?? 0) + numbered[0].indexOf(digits);
    const written = values.find((v) => v.at <= at && at < v.end);
    if (written?.unit === undefined && (length || values.length > 1)) return true;
  }
  return PLACED_STEP.test(text) && (length || values.length > 0);
}

/** The quantity a message names, or null. "The overlap" is the cover plies' on a flush repair and the patch's on one bonded on top. */
function quantityOf(text: string, kind: RepairKind, values: Written[] = []): RepairQuantity | null {
  if (BONDLINE.test(text)) return "bondline";
  if (STEP_LENGTH.test(text)) return "step_length";
  if (/\bcover\b/.test(text) && OVERLAP.test(text)) return "cover_overlap";
  if (/\bpatch\b/.test(text) && OVERLAP.test(text)) return "patch_overlap";
  if (OVERLAP.test(text)) return kind === "external" ? "patch_overlap" : "cover_overlap";
  if (DAMAGE.test(text)) return "damage";
  if (/\bsteps?\b/.test(text) && values.some((v) => v.kind === "length")) return "step_length"; // "make the steps 10 mm"
  if (LOAD.test(text) || values.some((v) => v.kind === "load")) return "load";
  return namesOneStep(text, values) ? "step_length" : null; // "make step 2 longer"
}

const ASKING = /^(?:what|what's|whats|which|how|why|does|do|is|are|can (?:i|it|we|this|the)|should|where|when|will|would)\b/;
const WHAT_IF = /^(?:what if|what happens if|what would happen if|how about|what about|and if|suppose|say)\b/;
const SET = /\b(?:set|make|change|use|put|increase|decrease|reduce|raise|lower|bump|try|give|shorten|lengthen|thicken|widen|grow|shrink|go (?:back )?to|go with|switch|move|want|should be)\b/;
const ADD = /\b(?:add|ad|adding|another|one more|more|extra|additional)\b/; // "ad a step" is read as it was meant
const REMOVE = /\b(?:remove|removing|take (?:off|out|away)|delete|drop|fewer|less)\b/;
const RELATIVE = /\b(?:double|halve|half|twice|triple|increase|decrease|reduce|raise|lower|bump|shorten|lengthen|thicken|thin|widen|grow|shrink|longer|shorter|thicker|thinner|bigger|smaller|higher|more|less)\b/;
/** An amount to add or take away, never a value to set: "5 mm bigger", "make the hole 5 mm biger", "2 mm thinner", "add 5 mm to the step
 * length", "take 1 mm off". The chat sets a value it is given and works none out, so it asks for the value (ADR-0136 amendment 1). */
const BY_AN_AMOUNT = new RegExp(String.raw`(?<![\w./-])${NUMBER}\s*${UNIT}?\s*(?:bigg?er|larger|smaller|longer|shorter|wider|narrower|thicker|thinner|deeper|shallower|higher|lower|more|less)\b|\b(?:add|plus|minus)\s+${NUMBER}\s*${UNIT}?\s+(?:to|on|onto)\b|\btake\s+${NUMBER}\s*${UNIT}?\s+(?:off|away|from)\b`);

/** The ply angles a message gives a new step: "of 45/-45", "with a 0° ply", "[0, 90]". Every angle is one the message writes. */
function anglesOf(after: string): number[] | undefined {
  if (!/°|\bdeg|\bpl(?:y|ies)\b|\bangles?\b|\[|-?\d\s*\/\s*-?\d/.test(after)) return undefined;
  const angles = [...after.replace(/\b\d+\s*pl(?:y|ies)\b/g, " ").matchAll(/(?<![\w.])[+-]?\d+(?:\.\d+)?/g)].map((m) => Number(m[0]));
  return angles.length ? angles : undefined;
}

const change = (problem: string, asks = true, panel?: string): RepairAsk => ({ route: "repair-change", change: null, problem, asks, ...(panel ? { panel } : {}) });

/** A message read as a change of the steps, or null: steps added, removed, set to a number, or the same plies regrouped. */
function stepsChange(text: string, values: Written[]): RepairAsk | null {
  if (!/\bsteps?\b/.test(text)) return null;
  const read = (found: RepairChange): RepairAsk => ({ route: "repair-change", change: found, problem: null, asks: false });
  const per = text.match(new RegExp(String.raw`\b${COUNT}\s+pl(?:y|ies)\s+(?:per|a|each|in (?:each|every|a)|to (?:each|a|every))\s+step\b`))
    ?? (ADD.test(text) || REMOVE.test(text) ? null : text.match(new RegExp(String.raw`\bsteps of ${COUNT}\s+pl(?:y|ies)\b`)));
  if (per) return read({ action: "regroup", count: countOf(per[1]) });
  const same = /\bsame plies\b/.test(text) || /\b(?:regroup|group|split|divide)\b/.test(text) || /\bcut (?:it|them|the plies|the (?:same )?four plies)\b/.test(text);
  const stepped = text.match(new RegExp(String.raw`\b${COUNT}\s+(?:equal\s+)?steps?\b`));
  if (same && stepped) return read({ action: "regroup_steps", count: countOf(stepped[1]) });
  if (values.some((v) => v.kind === "length") || STEP_LENGTH.test(text)) return null; // a step's length, not the number of steps
  const after = text.slice(text.search(/\bsteps?\b/));
  if (REMOVE.test(text) && !/\badd\b/.test(text)) {
    const few = text.match(new RegExp(String.raw`\b${COUNT}\s+(?:fewer\s+|less\s+)?steps?\b`));
    return read({ action: "remove_steps", count: few ? countOf(few[1]) : 1 });
  }
  if (ADD.test(text)) {
    const more = text.match(new RegExp(String.raw`\b${COUNT}\s+(?:more\s+|extra\s+|additional\s+|new\s+)?steps?\b`));
    const angles = anglesOf(after);
    return read({ action: "add_steps", count: more ? countOf(more[1]) : 1, ...(angles ? { angles } : {}) });
  }
  const to = text.match(/\bsteps?\s*(?:to|=|:|at)\s*(\d+)\b/) ?? text.match(/\bnumber of steps\s*(?:to|=|:|at|of)?\s*(\d+)\b/);
  if (to) return read({ action: "set_steps", count: Number(to[1]) });
  if (stepped && /^\d+$|^(?:two|three|four|five|six|seven|eight|nine|ten|one)$/.test(stepped[1]) && (SET.test(text) || WHAT_IF.test(text) || /^\S+ steps?$/.test(text))) {
    const angles = anglesOf(after);
    return read({ action: "set_steps", count: countOf(stepped[1]), ...(angles ? { angles } : {}) });
  }
  return null;
}

const NOT_CHANGED_HERE = "The chat changes the step length, the number of steps, the bondline's thickness, the load, the damage's diameter and the overlaps. Plies, materials and the rest are changed in the model tree on the left.";
const ONE_STEP_HERE: Record<RepairKind, string> = {
  flush: "The chat sets one length for every step, so nothing was changed. To give one step its own length, type the step lengths as a list in the model tree on the left: one for each ledge, from the widest step inward.",
  external: "The chat sets one length for every step, so nothing was changed. To change them all, say for example “set the step length to 10 mm”.",
};
/** A fracture energy of the adhesive, by its names. */
const ENERGY = /\benerg(?:y|ies)\b|\btoughness\b|\bg\s?(?:1|2|i|ii)c\b/;

/** A message read as a change: whole, or with what is missing in the page's words. Null when the message is not a change. */
function changeOf(text: string, kind: RepairKind): RepairAsk | null {
  if (ASKING.test(text) && !WHAT_IF.test(text)) return null;
  const values = written(text);
  const steps = stepsChange(text, values);
  if (steps) return steps;
  const verb = SET.test(text) || ADD.test(text) || REMOVE.test(text) || WHAT_IF.test(text);
  if ((verb || /\b(?:use|swap|replace|switch)\b/.test(text))
    && /\b(?:cover pl(?:y|ies)|patch|pl(?:y|ies)|lay-?ups?|angles?|materials?|adhesive|laminate|shear modulus|shear strength|peel strength|poisson|kind of repair|panel)\b/.test(text)
    && !quantityOf(text.replace(/\bcover pl(?:y|ies)\b/, "cover"), kind, values)) {
    return change(NOT_CHANGED_HERE, false);
  }
  // a fracture energy is written in the load's unit: never read one as the load
  if (verb && ENERGY.test(text)) return change(NOT_CHANGED_HERE, false, "repair-adhesive");
  const quantity = quantityOf(text, kind, values);
  if (!quantity) return null;
  const example = `“set ${QUANTITY_WORDS[quantity]} to ${EXAMPLE_VALUE[quantity][0]}”`;
  // a message that states several values with their units gives the value it names: never asked back for it, but told to send one
  // change at a time ("half" or "twice" elsewhere in a problem stated whole is not a change by an amount)
  if (describesRepair(text)) return change(`One value at a time: send each change as its own message, for example ${example}.`);
  // one step's own length is a list of every ledge's, which the chat does not write: never set them all to it (ADR-0136 amendment 8)
  if (quantity === "step_length" && (verb || values.length) && namesOneStep(text, values)) return change(ONE_STEP_HERE[kind], false, "repair-damage");
  const relative = values.some((v) => v.kind === "relative") || /\bby\s+\d|\btimes\b|\b(?:double|halve|half|twice|triple)\b/.test(text) || BY_AN_AMOUNT.test(text) || (quantity === "load" && amountOnLoad(text) !== null);
  if (relative || (!values.length && (RELATIVE.test(text) || verb))) {
    return change(`To what value? The chat sets ${QUANTITY_WORDS[quantity]} to the value you give and does not work one out: for example ${example}.`, true, QUANTITY_PANEL[quantity]);
  }
  if (!values.length) return null;
  const bare = /(?:\bto\b|=|:|\bof\b|\bat\b|\bis\b)?\s*$/.test(text.slice(0, values[0].at)) && values.length === 1;
  if (!verb && !bare) return null;
  const wanted = quantity === "load" ? "load" : "length";
  const fitting = values.filter((v) => v.kind === wanted || v.kind === null || v.kind === "other");
  const picked = fitting.find((v) => v.kind === wanted) ?? fitting[0] ?? values[0];
  if (fitting.filter((v) => v.kind === picked.kind).length > 1) {
    return change(`One value at a time: send each change as its own message, for example ${example}.`);
  }
  return { route: "repair-change", change: { action: "set", quantity, value: picked.value, ...(picked.unit ? { unit: picked.unit } : {}) }, problem: null, asks: false };
}

const SWEEPING = /\bsweep\b|\bvary(?:ing)?\b|\brange\b|\bcompare\b|\btry\b.*\b(?:from|between|values|several|different)\b/;
const PICKING = /\bsmallest\b|\bfewest\b|\bminimum\b|\bminimal\b|\bleast\b|\bshortest\b|\bthinnest\b|\bnarrowest\b|\boptimi[sz]e\b|\bbest\b|\bhow (?:many|few) steps (?:do i need|are needed|would it take|does it take|would i need)\b|\bwhat (?:step length|bondline(?: thickness)?|overlap) (?:do i need|is needed|would i need|keeps)\b/;
const RANGE = new RegExp(String.raw`(?:\bfrom|\bbetween)\s+${NUMBER}\s*${UNIT}?\s*(?:to|and|up to|through|until|-)\s*${NUMBER}\s*${UNIT}?`);
const RANGE_BARE = new RegExp(String.raw`(?<![\w./-])${NUMBER}\s*${UNIT}?\s*(?:to|-)\s*${NUMBER}\s*${UNIT}`);

const BETTER = /\bwhich\b.*\bbetter\b|\bbetter\b.*\bor\b/;
/** The values a message lists, "8, 10 and 15 mm": two lengths or more with nothing but a comma or a joining word between them. */
function listOf(values: readonly Written[], text: string): Written[] {
  let run: Written[] = [], best: Written[] = [];
  for (const v of values) {
    const last = run[run.length - 1], joined = last && /^\s*(?:,|,?\s*(?:and|or|vs\.?|versus|against|with)\b)\s*$/.test(text.slice(last.end, v.at));
    run = v.kind !== null && v.kind !== "length" ? [] : joined ? [...run, v] : [v];
    if (run.length > best.length) best = run;
  }
  return best.length > 1 ? best : [];
}

/** A message read as a sweep: whole, or with what is missing. Null when the message asks for none. */
function sweepOf(text: string, kind: RepairKind): RepairAsk | null {
  const range = text.match(RANGE) ?? (SWEEPING.test(text) || PICKING.test(text) ? text.match(RANGE_BARE) : null);
  const should = asksWhatItShouldBe(text) && (STEP_LENGTH.test(text) || BONDLINE.test(text) || OVERLAP.test(text) || /\bsteps\b/.test(text)), list = range ? [] : listOf(written(text), text);
  const sweeping = SWEEPING.test(text) || (range !== null && !ASKING.test(text)) || should || (BETTER.test(text) && list.length > 0), picking = PICKING.test(text) && !should;
  if (!sweeping && !picking) return null;
  const sweep = (problem: string, asks = true): RepairAsk => ({ route: "repair-sweep", sweep: null, problem, asks });
  let quantity: SweepQuantity | null = null;
  if (/\bhow many (?:plies|steps)\b/.test(text) && should) quantity = "steps";
  else if (STEP_LENGTH.test(text)) quantity = "step_length";
  else if (BONDLINE.test(text)) quantity = "bondline";
  else if (OVERLAP.test(text)) quantity = /\bpatch\b/.test(text) || (kind === "external" && !/\bcover\b/.test(text)) ? "patch_overlap" : "cover_overlap";
  else if (/\bsteps\b|\bnumber of steps?\b/.test(text)) quantity = list.some((v) => v.kind === "length") || /\bhow long\b/.test(text) ? "step_length" : "steps";
  else if (sweeping && LOAD.test(text) && !picking) {
    return sweep("A sweep of the load would show nothing new: every stress grows in step with the load, and the load at the adhesive's elastic limit does not change with it. Sweep the step length, the number of steps, the bondline's thickness or an overlap.", false);
  } else if (sweeping && DAMAGE.test(text)) {
    return sweep("A sweep changes the step length, the number of steps, the bondline's thickness or an overlap. The damage's diameter is set by the damage: change it with “set the damage's diameter to 30 mm”.", false);
  }
  const assumed = quantity === null;
  const found: RepairSweep = { quantity: quantity ?? "step_length" };
  const values = written(text);
  let inRange: [number, number] = [-1, -1];
  if (range && found.quantity !== "steps") {
    const at = range.index ?? 0;
    inRange = [at, at + range[0].length];
    const [start, end] = [readNumber(range[1]), readNumber(range[3])];
    const units = [range[2], range[4]].filter((u) => u !== undefined).map((u) => ENGINE_UNIT[u] ?? u);
    if (units.length === 2 && units[0] !== units[1]) return sweep("One unit for the range: for example “sweep the step length from 3 to 25 mm”.");
    if (!(start < end)) return sweep("A range runs from its smaller value up to its larger one: for example “from 3 to 25 mm”.");
    found.start = start; found.end = end;
    if (units.length) found.unit = units[units.length - 1];
  }
  if (list.length && found.quantity !== "steps") { // the values named, each a row of its own (amendment 11)
    inRange = [list[0].at, list[list.length - 1].end];
    const units = new Set(list.flatMap((v) => (v.unit ? [v.unit] : [])));
    if (units.size > 1) return sweep("One unit for the values: for example “compare step lengths of 8, 10 and 15 mm”.");
    if (list.length > 12) return sweep("At most 12 values at once: for example “compare step lengths of 8, 10 and 15 mm”.");
    found.values = list.map((v) => v.value);
    if (units.size) found.unit = [...units][0];
  }
  const outside = values.filter((v) => v.at < inRange[0] || v.at >= inRange[1]);
  const stress = outside.find((v) => v.kind === "other" && /^(?:psi|ksi|Msi|MPa|GPa)$/.test(v.unit ?? ""));
  const withUnit = outside.find((v) => v.kind === "load");
  const named = withUnit ?? outside.find((v) => v.kind === null
    && /\b(?:at|for|under|to|of|carry|carries|carrying|take|takes|hold|holds|reach|reaches|restore|restores|back|elastic at|up to)\s*$/.test(text.slice(0, v.at))
    && !(found.quantity === "steps" && new RegExp(String.raw`^\s*(?:,|and\b|or\b|equal\b|steps?\b)`).test(text.slice(v.end))));
  // "that holds 40 N/mm more": a change of the load, never the load itself (amendment 15)
  if (named && amountOnLoad(text)) return sweep("At what load must it stay elastic? The chat does not work a load out from the one stated: give it as one number, for example “at 230 N/mm”.");
  if (named) { found.load = named.value; if (named.unit) found.load_unit = named.unit; }
  if (picking && found.load === undefined) {
    if (stress) return sweep("Name the load per unit width the adhesive is to stay elastic at, not a stress: for example “the smallest step length that stays elastic at 230 N/mm”.");
    if (/\bstrength\b|%|\bpercent\b/.test(text)) {
      return sweep("The page has no strength to bring back. Name a load per unit width, and the sweep finds the smallest repair whose adhesive is still elastic at it: for example “the smallest repair that stays elastic at 230 N/mm”.");
    }
    return sweep("Smallest for what load? Name the load per unit width the adhesive is to stay elastic at: for example “the smallest step length that stays elastic at 230 N/mm”.");
  }
  return { route: "repair-sweep", sweep: found, problem: null, asks: false, ...(assumed ? { assumed: true } : {}) };
}

// ---------------------------------------------------------------------------------------------------- questions

/** A value the description states, which a question may ask for: the field it sits in and the step that shows it. */
const STATED: [RegExp, (kind: RepairKind) => RepairField, string][] = [
  [/\b(?:adhesive(?:'s)? )?shear strength\b|\bstrength of the adhesive\b/, () => ADHESIVE_FIELDS[2], "repair-adhesive"],
  [/\bpeel strength\b/, () => ADHESIVE_FIELDS[4], "repair-adhesive"],
  [/\b(?:peel|mode (?:i|1|one)|opening)\b.*\b(?:fracture )?(?:energy|toughness)\b|\b(?:energy|toughness)\b.*\b(?:in peel|mode (?:i|1|one))\b|\bg\s?(?:1|i)c\b/, () => ADHESIVE_FIELDS[5], "repair-adhesive"],
  [/\b(?:shear|mode (?:ii|2|two)|sliding)\b.*\b(?:fracture )?(?:energy|toughness)\b|\b(?:energy|toughness)\b.*\b(?:in shear|mode (?:ii|2|two))\b|\bg\s?(?:2|ii)c\b/, () => ADHESIVE_FIELDS[6], "repair-adhesive"],
  [/\bshear modulus\b/, () => ADHESIVE_FIELDS[0], "repair-adhesive"],
  [BONDLINE, () => ADHESIVE_FIELDS[1], "repair-adhesive"],
  [/\bstep(?:'s)? lengths?\b|\bhow long (?:is|are) (?:each|the|a) steps?\b|\blength of (?:each |the |a )?steps?\b/, (kind) => DAMAGE_FIELDS[kind][2], "repair-damage"],
  [/\bcover\b.*\boverlap\b|\boverlap of the cover\b/, () => COVER_FIELDS[1], "repair-cover"],
  [OVERLAP, (kind) => (kind === "external" ? EXTERNAL_PATCH_FIELDS[1] : COVER_FIELDS[1]), "repair-patch"],
  [/\b(?:damage|hole)(?:'s)? (?:diameter|size)\b|\bdiameter of the (?:damage|hole)\b|\bhow (?:big|wide|large) is the (?:damage|hole)\b/, (kind) => DAMAGE_FIELDS[kind][0], "repair-damage"],
  [/\b(?:applied|stated) load\b|\bwhat(?:'s| is) the load$|\bwhat (?:is the )?load (?:is )?(?:applied|stated|on it)\b|\bwhat load (?:is|are) (?:it|we) (?:under|at)\b|\bload per unit width\b/, () => PANEL_FIELDS[2], "repair-loads"],
];

function statedOf(text: string, kind: RepairKind): { field: RepairField; panel: string } | null {
  for (const [pattern, field, panel] of STATED) {
    if (pattern.test(text)) return { field: field(kind), panel };
  }
  return null;
}

const VERDICT = /\bstrong enough\b|\bstrength\b|\bsafe\b|\bwill it (?:fail|hold|break|survive|work)\b|\bdoes it (?:pass|fail|hold|work)\b|\bis (?:it|this|the repair) (?:ok|okay|good|fine|acceptable|adequate|enough|sound)\b|\bmargins?\b|\bpass(?:es)?\b|\bfactor of safety\b|\bsafety factor\b|\bfailure load\b|\bultimate\b|\bcan (?:it|the repair|this) (?:carry|take|hold|survive)\b|\b(?:it|repair|this) carr(?:y|ies)\b|\bcarry (?:the|that|this|my) load\b|\brestor|\bgood enough\b|\bverdict\b|\bairworthy\b|\b(?:ok|okay|fine|acceptable|enough)$/;

/** The bond past its elastic limit (ADR-0140): softening, parting, letting go, the patch coming off. */
const BOND_FAILS = /\blets? go\b|\bletting go\b|\blet go\b|\bde-?bond|\bdis-?bond|\bunzip|\b(?:comes?|coming|came|pops?|peels?|peeling) off\b|\bdetach|\bseparat|\bprogressive (?:failure|damage)\b|\bdamage (?:initiation|onset)\b|\bcohesive\b|\bfracture\b|\b(?:bond|adhesive|bond\s*-?\s*line|glue)(?:'s)?\b.*\b(?:fails?|failed|failure|failing|breaks?|broken|parts?|parted|softens?|softened|softening|damaged?|cracks?|cracked|gives? (?:way|out)|capacity)\b|\b(?:fails?|failed|failure|breaks?|softens?|softening|damage|cracks?|parts|parted)\b.*\b(?:bond|adhesive|bond\s*-?\s*line|glue)\b|\bbond(?:'s)? strength\b|\bstrength of the bond\b/;
/** A question of the bond's failure that sets it against the plies': "does the bond fail before the plies?". */
const BOND_OR_PLIES = /\b(?:before|after|or|than|sooner|earlier|later)\b.*\b(?:pl(?:y|ies)|laminate|patch plies|fib(?:er|re)s?)\b|\b(?:pl(?:y|ies)|laminate|fib(?:er|re)s?)\b.*\b(?:before|after|first|or)\b/;
/** A question of the bond's failure that asks for its start: where or when it first softens. */
const BOND_STARTS = /\bsoftens?\b|\bsoftening\b|\bstarts?\b|\bbegins?\b|\binitiat|\bonset\b|\bfirst\b/;

/** The load the repair carries with its plies damaging (ADR-0141): asked for as a load, or as what breaks or cracks in the plies. */
const LARGEST_LOAD = /\b(?:largest|maximum|max|highest|biggest|most|ultimate|failure|collapse) load\b|\bload capacity\b/;
const PLIES_FAIL = /\b(?:pl(?:y|ies)|fib(?:er|re)s?|matrix)\b.*\b(?:damag\w*|breaks?|broken|breaking|cracks?|cracked|cracking|gives? (?:way|out))\b|\b(?:damag\w*|breaks?|broken|cracks?|cracked|cracking)\b.*\b(?:pl(?:y|ies)|fib(?:er|re)s?|matrix)\b|\bwhat (?:had|has) failed\b|\bwhat gives\b/;
const CARRIES = new RegExp(`${LARGEST_LOAD.source}|${PLIES_FAIL.source}|\\b(?:how much|what|which) load\\b.*\\b(?:carr(?:y|ies)|holds?|takes?|withstands?|fails?|breaks?)\\b`
  + "|\\bhow much (?:load )?(?:can|does|will|would) (?:it|the repair|this|the slice) (?:carry|hold|take)\\b|\\bwhen does (?:the repair|it|the slice) (?:fail|break|come apart)\\b"
  // whether that load has settled with the mesh, which three meshes say (ADR-0141 amendment 7)
  + "|\\bload\\b.*\\b(?:settled?|settles|converged?|converges)\\b|\\b(?:settled?|converged?)\\b.*\\bload\\b");
/** A part of the repair named as what carries: the force in the patch or the laminate under the stated load, not the largest load. */
const PART_CARRIES = /\b(?:patch|laminate|cover)\b.*\b(?:carr(?:y|ies)|takes?|picks? up|share)\b/;

/** Asked from the other side: "is it past its elastic limit at 200 N/mm?" is Yes when it is past it, not when it is elastic. */
const PAST = /\b(?:past|not (?:still )?elastic|no longer elastic)\b/;
const asksPast = (text: string): boolean => PAST.test(text) && (!STAYS_ELASTIC.test(text) || /\bnot still elastic\b/.test(text));

function topicOf(text: string): RepairTopic | null {
  // a strength or a fracture energy the adhesive states is a value of the file, not the bond's failure
  const change = amountOnLoad(text); // "if 40 N/mm comes off": the load's words, not the bond's
  if (BOND_FAILS.test(change ? text.replace(change.phrase, " ") : text) && !/\b(?:peel|shear) (?:stress|strength)\b/.test(text) && !ENERGY.test(text)) return "bond";
  if (/\bpeel/.test(text)) return "peel";
  if (/\bfirst ply\b|\bwhich ply\b|\bply (?:fails?|failure|stress(?:es)?)\b|\bplies fail\b/.test(text)) return "ply";
  if (/\b(?:what|which)\b.*\b(?:first|governs?)\b|\bfails? first\b|\bcomes? first\b|\blimit first\b|\bweakest\b|\bcritical\b|\bgovern/.test(text)) return "first";
  if (CARRIES.test(text) && !PART_CARRIES.test(text) && !/\belastic\b/.test(text)) return "carries";
  if (/\b(?:still|stays?|remains?|stay) elastic\b|\belastic at\b|\bpast (?:its|the) elastic limit\b/.test(text)) return "elastic";
  if (/\belastic limit\b|\blimit load\b|\byield/.test(text)) return "limit";
  // "whats the largest stress in the plies": a ply's stresses where it is nearest its strength, not the adhesive's shear
  if (/\b(?:max(?:imum)?|largest|highest|biggest|peak) stress(?:es)?\b[^?]*\b(?:plies|ply|laminate|patch plies)\b|\bstress(?:es)? in (?:the |a |each )?(?:plies|ply|laminate)\b/.test(text)) return "plystress";
  // a direction, a sign or a ply named is a ply's stress too, unless the adhesive is named ("the largest transverse stress")
  const ofPlies = /\bstress(?:es)?\b/.test(text) && !/\b(?:adhesive|bond\w*|glue|step)\b/.test(text) ? askedStress(text) : null;
  if (ofPlies && /\b(?:max(?:imum)?|largest|highest|biggest|peak|most)\b/.test(text) && (ofPlies.plies || ofPlies.angles || ofPlies.sense || ofPlies.component === "fibre" || ofPlies.component === "transverse")) return "plystress";
  if (/\bshe[ae]r\b|\bbond\s*-?\s*line stress\b|\badhesive stress\b|\bstress in the (?:adhesive|bond\s*-?\s*line|glue)\b|\bpeak\b|\b(?:max(?:imum)?|largest|highest|biggest) stress\b|\bworks hardest\b/.test(text)) return "shear";
  if (/\b(?:patch|laminate|cover)\b.*\b(?:carr(?:y|ies)|takes?|picks? up|force|share)\b|\bhow much (?:load|force)\b|\bload transfer\b|\bforce in the (?:patch|laminate)\b|\bload path\b/.test(text)) return "forces";
  if (/\bhow many steps\b|\bnumber of steps\b|\bhow many plies (?:per|in each|in a|a) step\b|\bplies per step\b/.test(text)) return "steps";
  if (/\blay-?ups?\b|\bstacking\b|\bply angles\b|\bwhat plies\b|\bwhich plies\b|\bplies (?:are )?in the (?:patch|laminate|cover)\b|\bpatch plies\b|\bhow many plies\b/.test(text)) return "layup";
  if (/\bhow (?:wide|big|large|deep|thick)\b|\b(?:width|diameter|size|depth|thickness)\b|\bacross\b|\bhow much (?:material|laminate) is (?:cut|removed)\b|\bplies (?:are )?(?:cut|removed|left)\b/.test(text)) return "size";
  return null;
}

/** The analysis as a whole, asked for (results plan, slice 5; ADR-0159): "give me the patch analysis", "summarize the repair", "what are
 * the results", "how does the repair look". */
const ANALYSIS = /\b(?:patch|repair|bond(?:ed)?|full|whole|complete)\s+analysis\b|^(?:(?:please\s+)?(?:give|show|tell)\s+me\s+)?(?:the\s+)?analysis$|\bsumm?ar(?:y|i[sz]e)\b|\boverview\b|^(?:(?:please\s+)?(?:give|show|tell)\s+me\s+)?(?:the|all the)\s+(?:results|numbers)$|^what are the (?:results|numbers)$|^how (?:does|did|is) (?:the repair|the patch|it) (?:do|doing|look|looking|perform|performing)$/;

/** "what is peel stress?", "what does the pick mean?", "explain shear lag": a definition, from the pages. "What is the peel stress?",
 * with its article, asks for this repair's value. */
const DEFINING = /^(?:what's|whats|what is|what are)\s+(?:a |an )?(?!the\b)[a-z]|\bwhat does (?:a |an |the )?[\w\s'-]+ mean\b|\bwhat(?:'s| is) the difference\b|\bdifference between\b|\bwhat (?:is|are) (?:the )?(?:[\w\s'-]+ )?for\b|^(?:explain|define|describe|tell me about)\b/;

/** How a message is answered on the repair's page: a change previewed, a sweep run, a question of the result answered from the report
 * and the solved slice, a question of why, how or what answered from the reference pages, a command, or "not read". */
/** A fragment that leans on the message before it, "and at 250?", "what about 300 N/mm", "now 0.2 mm": the question, the sweep or the
 * change before, with the value it names in place of the one before. Null when the message is not such a fragment, or nothing before
 * it took a value. */
function following(text: string, before: RepairAsk | undefined): RepairAsk | null {
  if (!before) return null;
  const rest = text.replace(/^(?:(?:and|now|then|ok|okay|so)\s+)+/, "").replace(/^(?:(?:what|how) about|what if|try)\s+/, "").replace(/^(?:at|for|with|to|under)\s+/, "").replace(/\s+(?:instead|then)$/, "");
  if (before.route === "repair-result" && before.topic === "bond" && /^where(?: is that| does (?:it|that) (?:start|begin|soften))?$|^when does (?:it|that) (?:start|begin|soften)$/.test(rest)) {
    return { route: "repair-result", topic: "bond", onset: true };
  }
  const values = written(rest);
  if (values.length !== 1 || values[0].at !== 0 || values[0].end !== rest.length) return null; // the value and nothing else
  const { value, unit, kind } = values[0];
  if (before.route === "repair-result" && (before.topic === "elastic" || before.topic === "verdict") && kind !== "length") {
    return { ...before, load: { value, ...(unit ? { unit } : {}) } };
  }
  if (before.route === "repair-sweep" && before.sweep && before.sweep.load !== undefined && kind !== "length") {
    const { load_unit: _, ...sweep } = before.sweep;
    return { ...before, sweep: { ...sweep, load: value, ...(unit ? { load_unit: unit } : {}) } };
  }
  if (before.route === "repair-change" && before.change?.action === "set" && (kind === null || (before.change.quantity === "load" ? kind === "load" : kind === "length"))) {
    const { unit: _, ...change } = before.change;
    return { ...before, change: { ...change, value, ...(unit ? { unit } : {}) } };
  }
  return null;
}

/** The routes that answer from the repair on the page, or work changes of it. */
const FROM_RESULT = new Set<RepairRoute>(["repair-result", "repair-reference", "repair-sweep", "repair-suggest", "repair-search"]);
/** The questions whose answer is a load itself, or is compared at the load named: a load in them names no other case. */
const AT_ANY_LOAD = new Set<RepairTopic>(["elastic", "verdict", "limit", "bond", "carries", "ply", "first"]);
/** The questions of what gives as the load grows, or at what load. */
const WHAT_GIVES = new Set<RepairTopic>(["limit", "bond", "carries", "ply", "first"]);
/** The questions a stress may be set beside. */
const OF_A_STRESS = new Set<RepairTopic>(["shear", "peel", "plystress", "verdict"]);
/** A value alone ("300 N/mm", "8 steps"), or a change said with none. */
const VALUE_ALONE = /^(?:another case|[-−]?[\d.,]+ (?!°|deg).*|(?:a|an|plies in each step) .*\d.*)$/;

/** What the reader says of a number it cannot place. */
const UNPLACED = /^(?:another case|[-−]?[\d.,]+ (?!°|deg).*)$/;

/** What is said of a question that names another case than the repair on the page, whatever reader took it; null where it names none. `atLoad`:
 * the page answers at the load the question names (`withoutItsLoad`), so that load is no other case. */
export function repairElsewhere(ask: RepairAsk, repair: RepairDescription, atLoad = false): RepairSaid | null {
  if (!ask.text || (ask.route === "repair-reference" && !ask.topic)) return null; // our pages alone, with nothing of this repair beside them
  const load = valueAt(repair, "applied.load");
  // asked under a push of a repair that is pulled: told that only a pull is followed, with no number of this repair
  if (ask.route === "repair-result" && ask.pushed && !(typeof load === "number" && load < 0)) return null;
  if (ask.route === "repair-result" && ask.unread) return null; // the page asks which load is meant
  const topic = ask.route === "repair-result" ? ask.topic : null, gives = topic !== null && WHAT_GIVES.has(topic);
  // "at 20 MPa": a number whose unit is no load per width, which the answer asks about (amendment 16); beside a property's name it is the property's
  const asksUnit = ask.route === "repair-result" && ask.load?.unit !== undefined && !LOAD_UNITS.has(ask.load.unit) && !/\b(?:modulus|stiffness|strength|allowable)\b/i.test(ask.text) ? `${ask.load.value} ${ask.load.unit}`.toLowerCase() : null;
  const read = repairOtherCase(ask.text, repair, { compared: atLoad || (ask.route === "repair-result" && AT_ANY_LOAD.has(ask.topic) && !ask.failed), strength: topic === "verdict" || (gives && topic !== "limit"), grows: gives || (topic === "verdict" && /^\s*(?:where|what|which|when|how)\b/i.test(ask.text)),
    stress: topic !== null && OF_A_STRESS.has(topic), shares: topic === "forces", sense: ask.route === "repair-result" && ask.topic === "plystress" && !/\bshe[ae]r/i.test(ask.text) });
  const found = read && { ...read, named: read.named.filter((name) => name.toLowerCase() !== asksUnit)
    .map((name) => name.replace(/\d+\.\d{5,}/g, (n) => String(Number(Number(n).toPrecision(4))))) }; // a load written in another unit, "20 lb/ft", has many digits
  // where every value the reader can place is this repair's own, one it cannot place is too, and so is a change in words that was made
  if (ask.made && found?.named.every((name) => UNPLACED.test(name)) && (ask.made === "changed" || !CHANGED.test(ask.text))) return null;
  // a sweep names the values it tries, and a question of why, of whether more is better or of a better repair may speak of more or less of something
  const asksValue = ask.route === "repair-reference" && !!ask.topic && /^\s*(?:(?:and|so|but)\s+)?what(?:'s|\s+is|\s+are|\s+was|\s+would|\s+will)\b/i.test(ask.text);
  const other = !found || ask.route === "repair-result" || asksValue ? found
    : { ...found, held: [], named: found.named.filter((name) => (ask.route === "repair-sweep" ? !VALUE_ALONE.test(name) : name !== "another case")) };
  if (!other?.named.length) return null;
  // a load to hold or a value no part of the repair has ("under 10 MPa") is a goal; a size of the repair is another repair, as anywhere else
  if ((ask.route === "repair-search" || ask.route === "repair-suggest") && other.named.every((name) => UNPLACED.test(name) || /^a load of /.test(name))) return said("other-case", "This search takes no goal of its own", [
    `Nothing was tried for ${listed(other.named)}: it works changes of the repair at the load stated and ranks what it finds.`, "Ask for a better repair or a change to try, or set the load first, then ask this of what it gives."], { named: other.named });
  const words = repairOtherCaseLines(other, repair);
  return ask.route === "repair-reference" ? said("reference", "Answered from our reference pages", [words.lines[0]], { topic: ask.topic })
    : said("other-case", words.heading, words.lines, { named: other.named });
}

/** A question a plan asks of the repair its own steps have left, or one asked again after a change: the change it speaks of is in that
 * repair already ("the largest shear after adding a step"), and a whole statement of the repair is the repair itself. `changed`: a step
 * before it stated or changed the repair, so a change said in words ("if the load is doubled") was read by the plan; a value the reader
 * places, and the repair does not have, is another case all the same. */
export function readPlannedAsk(question: string, kind: RepairKind = "flush", changed = false, talk?: readonly string[]): RepairAsk {
  const ask = readRepairAsk(question, kind, undefined, talk);
  if (!ask.text) return ask;
  const made = /\b(?:after|with|by|once|when|if|now\s+that)\s+(?:(?:the|you|we|i|it)\s+)?(?:(?:add|remov|chang|mak|sett|doubl)(?:e|es|ed|ing)?|added|made|set|extra|new)\b(?![^,;?.]*\d)[^,;?.]*\b(?:steps?|ledges?|change|bond\s*-?\s*line|overlap)\b/gi;
  const stated = (plain(question).match(VALUE_WITH_UNIT)?.length ?? 0) >= 3, how = changed ? "changed" : stated ? "stated" : null; // stated and asked in one sentence, which `describesRepair` calls a question
  return { ...ask, text: describesRepair(question) ? undefined : ask.text.replace(made, " "), ...(how ? { made: how } : {}) };
}

/** The number a reading takes as a load, or as a size it sets; null where it takes none. */
function numberTaken(ask: RepairRead): { value: number; unit?: string; load: boolean } | null {
  if (ask.route === "repair-change") return ask.change?.action === "set" ? { value: ask.change.value, unit: ask.change.unit, load: ask.change.quantity === "load" } : null;
  if (ask.route === "repair-result") return ask.load ? { ...ask.load, load: true } : null;
  return ask.route === "repair-sweep" && ask.sweep?.load !== undefined ? { value: ask.sweep.load, unit: ask.sweep.load_unit, load: true } : null;
}
const sentencesOf = (message: string): string[] => message.split(SENTENCES).map(plain).filter(Boolean);
/** Whether the number a reading takes is said to be what it takes it for: by its unit, or by the word beside it (lib/repair-load.ts). */
function isSaid(message: string, ask: RepairAsk): boolean {
  const taken = numberTaken(ask);
  // a load to set or to sweep at has a unit of a load per width; the load of a question keeps its own unit, and is compared with no other
  if (taken?.load && taken.unit !== undefined && ask.route !== "repair-result") return sentencesOf(message).some((s) => written(s).some((v) => v.value === taken.value && v.kind === "load"));
  if (!taken || (taken.unit !== undefined && !(taken.load && LENGTH_UNITS.has(taken.unit)))) return true;
  return sentencesOf(message).some((s) => written(s).some((v) => v.value === taken.value && v.kind === null && (taken.load ? saidAsLoad(s, v.at, v.end) : saidAsSize(s, v.at))));
}
/** The number as the message writes it, with the word after it where that is a unit ("2 kN"). */
function asWritten(message: string, value: number): string {
  const text = message.replace(/\s+/g, " "), v = written(text.toLowerCase()).find((w) => w.value === value);
  const after = v ? text.slice(v.end) : "", unit = OTHER_UNIT.test(after.toLowerCase()) || (v?.unit && MORE_BEHIND.test(after)) ? /^\s*\S*/.exec(after)![0].replace(/[.,;:?!)]+$/, "") : "";
  return v ? `${text.slice(v.at, v.end)}${unit}`.trim() : String(value);
}
/** A sentence without its factor, and without the verb that only stated it: "The plate is already cut, so use a factor of safety of 1.5". */
const besideFactor = (sentence: string): string => withoutFactor(sentence).replace(/\b(?:use|using|apply|take|assume|keep|with|want|need|have)\s*(?=[.,;?!]|$|\b(?:and|for|on|to)\b)/gi, " ").replace(/\s+/g, " ").trim();
/** The change a message asks for in a sentence of its own, whatever its other sentences say of a factor; null where none does. */
function changeSaid(message: string, kind: RepairKind): RepairAsk | null {
  for (const sentence of message.split(SENTENCES).filter(Boolean)) {
    const factored = SPEAKS_OF_FACTOR.test(sentence), text = plain(factored ? besideFactor(sentence) : sentence).replace(/[?!.]+$/, "").trim(), found = readAsk(text, kind); // never a sweep's words
    if (found.route === "repair-change" && isSaid(sentence, found) && (found.change || !factored || CHANGES_IT.test(text))) return found;
  }
  return null;
}
/** The question a message asks in a sentence of its own, with no number taken as a load that is not said to be one. */
function questionSaid(message: string, kind: RepairKind): RepairAsk | null {
  for (const sentence of message.split(SENTENCES).filter(Boolean).reverse()) {
    const ask = readAsk(SPEAKS_OF_FACTOR.test(sentence) ? besideFactor(sentence) : sentence, kind);
    if (ask.route !== "repair-result" && ask.route !== "repair-reference") continue;
    if (ask.route === "repair-reference" || isSaid(sentence, ask)) return ask;
    const { load: _, ...rest } = ask;
    return rest;
  }
  return null;
}
/** What a message asks whose factor of safety stands beside a number nothing reads ("Use a factor of safety of 2, for the bond 3. Is it still
 * elastic at 100 N/mm?"): its question, read sentence by sentence without the factor and without the numbers left, so that the page asks
 * which factor applies and takes no load of the question as a change. A change the message holds too waits, in the person's words. Null
 * where no sentence asks: a change alone stays one, and its preview names the number. */
function askedBesideNumbers(message: string, kind: RepairKind, ask: RepairAsk): RepairAsk | null {
  const parts = message.split(SENTENCES).filter(Boolean).map((sentence) => {
    const text = spaced(sentence), bare = numbersLeft(text, factorPhrases(text).filter((p) => p.value !== null)).reduceRight((all, run) => `${all.slice(0, run.start)} ${all.slice(run.end)}`, text);
    const left = plain(SPEAKS_OF_FACTOR.test(bare) ? besideFactor(bare) : bare).replace(/[?!.]+$/, "").trim(), read = readAsk(left, kind);
    // "1.5 each for heat and for the fitting as a factor of safety" speaks of the factor and asks nothing
    const states = SPEAKS_OF_FACTOR.test(left) && !/\?\s*$/.test(sentence);
    return { sentence, read: states && read.route !== "repair-change" ? null : read, changes: read.route === "repair-change" && (read.change !== null || CHANGES_IT.test(left)) };
  });
  const waits = parts.filter((p) => p.changes).map((p) => p.sentence.trim().replace(/[\s.,;]+$/, "")), held = waits.length ? { waits } : {};
  if (ask.route === "repair-result") return waits.length ? { ...ask, ...held } : null;
  const asks = (route: RepairAsk["route"]) => parts.findLast((p) => p.read?.route === route);
  if (ask.route === "repair-sweep" && (parts.some((p) => p.read?.route === "repair-sweep" && p.read.sweep) || !asks("repair-result"))) return null; // a sweep asks for the factor itself; "the bond wants at least 3" is none
  const found = asks("repair-result") ?? asks("repair-reference"), read = found?.read;
  if (read?.route === "repair-reference") return { ...read, safety: "named", ...held };
  if (!found || read?.route !== "repair-result") return null;
  const { load, ...rest } = read, said = isSaid(found.sentence, read);
  return { ...rest, ...(load && said ? { load } : load ? { unread: notALoad(asWritten(found.sentence, load.value)) } : {}), safety: "named", ...held };
}
const MINUS_LOAD = /(\b(?:to|of|at|is|load|pull|push|=)\s*)[-−](?=\d[\d.,]*\s*(?:k?N|lbf?|kips?)\s*\/)/i;
/** A change of the load with the sense it is said with: a push is a load below zero ("set the load to 150 N/mm in compression", "to −150 N/mm"),
 * as the engine holds one (ADR-0141 amendment 11), and never previewed as a pull. A number alone keeps the sense of the change it follows.
 * One said both ways is asked about. */
function withSense(message: string, ask: RepairAsk, before?: RepairAsk): RepairAsk {
  if (ask.route !== "repair-change" || ask.change?.action !== "set" || ask.change.quantity !== "load") return ask;
  const { change: set } = ask, below = MINUS_LOAD.test(message), push = PUSH.test(message), pull = PULL.test(message);
  if ((push || below) && pull) return change("Is the load a pull or a push? The message says both. Send it as one, for example “set the load to 150 N/mm in compression”.", true, "repair-loads");
  const follows = !push && !pull && before?.route === "repair-change" && before.change?.action === "set" && before.change.quantity === "load" && before.change.value < 0 && !LOAD_WORDS.test(message);
  return push || below || follows ? { ...ask, change: { ...set, value: -Math.abs(set.value) } } : ask;
}
const LOAD_WORDS = /\b(?:loads?|tension)\b/i;
const whole = (said: string) => { const plain = said.replace(/ \| /g, " ").trim(); return plain.includes("(") && !plain.includes(")") ? `${plain})` : plain; };
/** The load as the message writes it, "2 kN", "15 t", "50 N/mm per ply", where its unit is not one of a load per width or it is a share of the
 * load; null where it is a load per width, or where nothing but the end of a number stands behind it. */
function unitLost(message: string, { value, unit }: { value: number; unit?: string }): string | null {
  // a line's end or a tab ends a number, as a table's bar does; a unit may still stand in the next cell
  const text = message.trim().replace(/[ ]*[\n\r\t]\s*(?!\s|per\b(?!\s+\w+\s*[:=\d])|\/)/g, " | ").replace(/\s+/g, " "), low = text.toLowerCase();
  if (low.length !== text.length) return null;
  let unknown: string | null = null, bare: number | null = null; // a number with a word nobody listed behind it, and the same number finished elsewhere
  for (const v of written(low)) {
    if (v.value !== Math.abs(value) || v.unit !== unit) continue;
    if (/\d['’]$/.test(low.slice(0, v.at))) return text.slice(low.slice(0, v.at).search(/[\d'’]+$/), v.end).trim(); // the tail of "150'000 N/m"
    if (v.kind === "load") { const share = shareAfter(low.slice(v.end)); return share !== null ? whole(text.slice(v.at, v.end + share.length)) : sharedBefore(low.slice(0, v.at)) ? text.slice(low.slice(0, v.at).lastIndexOf("load"), v.end).trim() : null; }
    const other = v.kind === null ? OTHER_UNIT.exec(low.slice(v.end))?.[0] : ""; // a unit the reader has no name for, right after the number
    if (other !== undefined) return `${text.slice(v.at, v.end)}${/^\s*(?:\/\s*[\d.]+|[^\s,;:?!]*)/.exec(text.slice(v.end))![0].replace(/\.$/, "")}`.trim();
    const end = v.at + low.slice(v.at, v.end).replace(/\.?\s*$/, "").length, more = unfinished(low.slice(0, v.at), low.slice(end)); // a sentence's stop and the space are none of the number's
    if (more === null) bare ??= end;
    else if (more !== undefined) unknown ??= whole(text.slice(v.at, end + more.length).replace(/\.$/, ""));
  }
  if (bare === null) return unknown;
  const apart = unit === undefined ? unitApart(text, bare) : null; // "set the load to 150, units: kN"
  return apart !== null ? askApart(value, apart) : null;
}
/** A number a sweep or a question is asked at whose unit is no load per width, "at 2 N/mm/mm", which the reading left out; null where none is. */
function leftOut(message: string, ask: RepairRead): string | null {
  if (!(ask.route === "repair-sweep" && ask.sweep) && !(ask.route === "repair-result" && (ask.topic === "elastic" || ask.topic === "verdict") && !ask.times && !ask.unread)) return null;
  const low = message.replace(/\s+/g, " ").toLowerCase(), v = written(low).find((w) => (w.kind === "other" || w.kind === "relative" || (w.unit === "in" && OTHER_UNIT.test(low.slice(w.end)))) && /\b(?:at|under|carry|hold|take)\s*$/.test(low.slice(0, w.at)));
  return v ? unitLost(message, v) : null;
}
/** What a message asks of the repair's chat. `before` is what the message before it was read as, which a fragment leans on. A bare number is a
 * load only where the message says so (lib/repair-load.ts): else what the message asks beside it is answered, or the page asks what it is.
 * `talk` is the person's messages of the conversation, where the caller has them: with none that speaks of a factor, "elastic at 200" is a load. */
export function readRepairAsk(typed: string, kind: RepairKind = "flush", before?: RepairAsk, talk?: readonly string[]): RepairAsk {
  const said = (talk && (askedAgain(typed, talk) ?? askedAt(typed, talk))) ?? typed; // "with a factor of safety of 2?" and "and at 200 N/mm?" go on from the question before them
  const ask = readUnsigned(said, kind, before, talk);
  // "set the load to −150 N/mm": the sign is no part of a number the patterns read
  const read = ask.route === "repair-change" && !ask.change && MINUS_LOAD.test(said) ? readUnsigned(said.replace(MINUS_LOAD, "$1"), kind, before, talk) : ask;
  const whole = withSense(said, read.route === "repair-change" && read.change ? read : ask, before);
  if (!FROM_RESULT.has(whole.route)) return whole;
  // the words held to the repair on the page (amendment 13): the factor's own name no case; a fragment that leans on the message before it
  // ("and at 400 N/mm?") asks of the case that message named
  const waits = "waits" in whole ? whole.waits ?? [] : []; // a change the message holds is said to wait, and is not what is asked about
  const text = askedWithoutFactor(withoutNone(loadsSpelled(withoutUnread(waits.reduce((all, change) => all.replace(change, " "), said))))), leans = before?.text && following(plain(text).replace(/[?!.]+$/, "").trim(), before);
  return { ...whole, text: leans ? `${before.text} ${text}` : text };
}
/** What a message asks with the load's unit held: a load per width is read in any unit, and one whose unit is another is asked for, never read
 * without it (ADR-0136 amendment 16). */
function readUnsigned(said: string, kind: RepairKind, before?: RepairAsk, talk?: readonly string[]): RepairRead {
  const message = loadsSpelled(said), ask = readCounted(said, message, kind, before, talk), taken = numberTaken(ask), load = taken?.load ? taken : null;
  // a question's load keeps its own unit, "2 kN", which the answer asks about; a load per width said as a share of the load is asked about here
  const own = ask.route === "repair-result" && load?.unit !== undefined && !LOAD_UNITS.has(load.unit);
  const lost = load && !own ? unitLost(message, load) : load ? null : leftOut(message, ask);
  if (lost === null) return ask;
  if (ask.route === "repair-change") return change(notALoad(lost), true, "repair-loads");
  if (ask.route === "repair-sweep") return { route: "repair-sweep", sweep: null, problem: notALoad(lost), asks: true };
  const { load: _load, times: _times, ...rest } = ask as Extract<RepairRead, { route: "repair-result" }>;
  return { ...rest, unread: notALoad(lost) };
}
/** What a message asks, with the factor of safety in it: `message` is `said` with its loads in units the engine has. */
function readCounted(said: string, message: string, kind: RepairKind, before?: RepairAsk, talk?: readonly string[]): RepairRead {
  const ask = readWithFactor(message, kind, before), taken = numberTaken(ask);
  if (saidFactor(message) === "named" && ["repair-change", "repair-result", "repair-reference", "repair-sweep"].includes(ask.route)) {
    const asked = askedBesideNumbers(message, kind, ask);
    if (asked && (ask.route !== "repair-result" || isSaid(message, asked))) return asked;
  }
  if (elasticAtBare(message, ask, talk)) return ask;
  // a load set beside another value is never dropped for it: "set the load to 2 kN and the step length to 10 mm"
  if (ask.route === "repair-change" && ask.change && !taken?.load && LOAD_SET.test(plain(message))) return change("One value at a time: send each change as its own message, for example “set the load to 150 N/mm”.", true, "repair-loads");
  // "and at 250?" after a load goes by the load before it; a number that may as well be a factor does not
  if (before && following(plain(message).replace(/[?!.]+$/, "").trim(), before)) {
    if (!taken?.load || taken.unit !== undefined || !bareNumber(message)?.value) return ask;
  } else if (ask.route === "repair-result" && !taken && saidFactor(message) === undefined && PUT_ON.test(plain(message))) {
    return change(notALoad(PUT_ON.exec(plain(message))![1]), true, "repair-loads");
  } else if (isSaid(message, ask) && !(ask.route === "repair-change" && !ask.change && ask.asks && SPEAKS_OF_FACTOR.test(message))) return ask;
  const changed = changeSaid(message, kind);
  if (changed) return isSaid(message, ask) ? ask : changed;
  const safety = saidFactor(message);
  // a number beside a factor that is read, and that is not that factor, is asked about: "set the load to 120 with a factor of safety of 1.5"
  if (safety === undefined || (typeof safety === "number" && taken !== null && taken.value !== safety)) {
    const line = taken ? notALoad(asWritten(said, taken.value)) : null;
    if (line === null) return ask;
    if (ask.route === "repair-result") { const { load: _, times: __, ...rest } = ask; return { ...rest, unread: line, ...(safety === undefined ? {} : { safety }) }; }
    return ask.route === "repair-sweep" ? { route: "repair-sweep", sweep: null, problem: line, asks: true } : change(line, true, "repair-loads");
  }
  if (ask.route === "repair-sweep") return { route: "repair-sweep", sweep: null, problem: SWEEP_FACTOR, asks: true };
  const asked = questionSaid(message, kind) ?? { route: "repair-result", topic: "verdict" };
  if (asked.route !== "repair-result") return { ...asked, safety } as RepairRead;
  const judged = asked.topic === "verdict" || asked.topic === "elastic", times = (asked.times ?? 1) * (judged && typeof safety === "number" ? safety : 1), { times: _, ...rest } = asked;
  return { ...rest, ...(times !== 1 && !asked.unread ? { times } : {}), safety };
}
const LOAD_SET = /\b(?:load|loading|pull|tension)\s*(?:to|=)\s*-?\d/;
/** Whether a reading's bare number is the load an elastic question or sweep is judged at, in a conversation where no factor has been spoken of:
 * "is it still elastic at 200?" is answered at 200 in the repair's own unit, which the answer names. Up to 20 it may be a multiple, so it is asked about. */
function elasticAtBare(message: string, ask: RepairRead, talk: readonly string[] | undefined): boolean {
  const taken = numberTaken(ask);
  if (!talk || !taken?.load || taken.unit !== undefined || taken.value <= 20 || !(ask.route === "repair-sweep" || (ask.route === "repair-result" && ask.topic === "elastic"))) return false;
  return ![message, ...talk].some(mayStateFactor) && ELASTIC_AT.test(plain(message)) && written(plain(message)).filter((v) => v.kind === null).length === 1;
}
function readWithFactor(message: string, kind: RepairKind, before?: RepairAsk): RepairRead {
  const safety = saidFactor(message), read = readAsk(factorInFigures(message), kind, before);
  if (safety === undefined) return read.route === "repair-result" && read.topic === "verdict" ? readAsk(withoutNone(message), kind, before) : read;
  // a change takes its value from what is left: "at what load does it yield with a factor of safety of 2" sets no load of 2
  const whole = read.route === "repair-change" ? readAsk(askedWithoutFactor(message), kind, before) : read, asked = readAsk(askedBeforeFactor(message), kind);
  // the words before the factor ask something whole: what is said of the factor after them is no change and no other question
  const ask = asked.route === "repair-result" && (whole.route === "repair-change" || (whole.route === "repair-result" && whole.topic !== asked.topic)) ? asked : whole;
  if (ask.route === "repair-reference") return { ...ask, safety };
  if (ask.route === "repair-result") {
    // "the largest shear stress with a factor of safety of 2" asks for the stress: the factor's own words are not what is asked
    const bare = ask.topic === "verdict" && ask !== asked ? readAsk(askedWithoutFactor(message), kind, before) : ask;
    if (bare.route === "repair-result" && !["verdict", "elastic"].includes(bare.topic)) return { ...bare, safety };
    if (!["verdict", "elastic"].includes(ask.topic)) return { ...ask, safety };
    // the load judged is read without the factor's words, so that none of them is ever a multiple or a load; a factor that is not read is not in it
    const left = askedWithoutFactor(message), alone = readAsk(left, kind, before), level = levelNamed(left), times = level.times * (typeof safety === "number" ? safety : 1);
    // a multiple of the load that is not read is asked for, and then no load is judged with the factor alone
    const { times: _, unread: __, load: loose, ...plain } = ask, load = alone.route === "repair-result" && alone.topic === ask.topic ? alone.load : loose, unread = level.unread !== null ? askForNumber(level) : null;
    return { ...plain, ...(load ? { load } : {}), ...(unread ? { unread } : times !== 1 ? { times } : {}), safety };
  }
  if (ask.route === "repair-unread" && !ask.states) return { ...ask, safety };
  if (ask.route !== "repair-sweep") return ask;
  // the engine holds the rows to the load named times the factor; the load is read without the factor's own words, whose figure is no load
  const alone = readAsk(askedWithoutFactor(message), kind, before);
  if (typeof safety === "number" && alone.route === "repair-sweep") return alone.sweep ? { ...alone, sweep: { ...alone.sweep, factor: safety } } : alone;
  // "at what load does it yield with a factor of safety between 1.5 and 2": only the factor's range read as a sweep, so the question is what is left
  if (alone.route === "repair-result") return { ...alone, safety };
  return ask.sweep ? { route: "repair-sweep", sweep: null, problem: SWEEP_FACTOR, asks: true } : ask;
}
/** A sweep that waited for its factor of safety, with the one the person then stated; null where what is left of it is no sweep read whole. */
export function sweepTold(message: string, kind: RepairKind, factor: number): RepairAsk | null {
  const left = askedWithoutFactor(loadsSpelled(message)), alone = saidFactor(left) === undefined ? readAsk(left, kind) : null;
  return alone?.route === "repair-sweep" && alone.sweep ? { ...alone, sweep: { ...alone.sweep, factor } } : null;
}
const SWEEP_FACTOR = `${WHICH_FACTOR} ${NOT_ONE_FACTOR} State one, as a number: for example “the smallest repair that stays elastic at 100 N/mm with a factor of safety of 2”.`;

function readAsk(message: string, kind: RepairKind, before?: RepairAsk): RepairRead {
  const text = plain(message).replace(/[?!.]+$/, "").trim();
  const follows = following(text, before);
  if (follows) return follows;
  if (/^(?:undo|revert|go back|put it back|change it back)(?: that| it| the last change| the change| please)*$/.test(text)) return { route: "repair-command", command: "undo" };
  // grips, a gauge or a weave stated (ADR-0219): the planner reads them where a model reads; here the page says where they are set, and
  // never starts a run or makes a change that leaves them out
  const states = setupOf(text);
  if (states.length) return { route: "repair-unread", states };
  if (asksSearch(message)) return { route: "repair-search" }; // "find me a better repair", "optimise it" (ADR-0209)
  if (asksChangeToTry(message)) return { route: "repair-suggest" }; // "what should I change?", "how can I make the repair stronger?" (ADR-0165 amendment 1)
  // "show me the working", "how was the elastic limit calculated?" (results plan, slice 6; ADR-0160); "what are the steps?" is the patch's
  if (asksWorking(text) && (!/\bsteps?\b/.test(text) || /\bstep[- ]by[- ]step\b|\b(?:formula|working|proof|derivation|calculat|equation|math)/.test(text))) {
    return { route: "repair-result", topic: "working" };
  }
  // "give me the patch analysis" (the founder's words, 2026-12-01): the analysis as it stands, not a change, though it opens with "give"
  if (ANALYSIS.test(text) && !/\b(?:progressive|damage|hashin|failure|sweep|run|start|follow|carry|solve|report|pdf|step file|cad)\b/.test(text)) return { route: "repair-result", topic: "analysis" };
  // "what is the maximum load it carries" asks for a load of this repair; "maximum" alone would read as a sweep's pick
  if (LARGEST_LOAD.test(text) && !BOND_FAILS.test(text) && !/\bsweep\b|\bstays? elastic\b/.test(text) && !SET.test(text)) return { route: "repair-result", topic: "carries", ...(PUSHED_ASKED.test(text) ? { pushed: true } : {}) };
  const sweep = sweepOf(text, kind);
  if (sweep) return sweep;
  const changed = changeOf(text, kind);
  if (changed) return changed;
  if (/\b(?:follow|run|start|do|trace|take|load)\b.*\b(?:bond|de-?bond(?:ing)?|dis-?bond(?:ing)?|progressive (?:failure|damage)|to failure|until it (?:lets go|fails|comes off))\b|^progressive (?:failure|damage)(?: analysis)?$/.test(text)
    && !ASKING.test(text) && !BONDLINE.test(text)) return { route: "repair-command", command: "bond" };
  if (/^(?:please\s+)?carry (?:it|the repair|this|the slice)\b|\b(?:run|start|do|follow|carry)\b.*\b(?:ply damage|pl(?:y|ies)'? damag\w*|damage in the plies|plies (?:crack|break|fail)\w*|hashin(?: damage)?)\b|\buntil it (?:cannot|can't|can not|no longer) (?:hold|carry|carries|holds)\b/.test(text)
    && !ASKING.test(text)) return { route: "repair-command", command: "plies" };
  if (/^(?:please\s+)?(?:re-?)?solve\b|\b(?:run|start|do)\s+(?:the\s+)?(?:slice|solve|finite element|fe|fea)\b|\bsolve (?:the |this |a )?(?:slice|repair|section|model)\b/.test(text)
    && !/^(?:what|why|how|does|is)\b/.test(text)) return { route: "repair-command", command: "solve" };
  if (/\b(?:step file|\.step|\.stp|cad|solids?)\b/.test(text) && /\b(?:export|download|save|get|give|make|send|build|open)\b/.test(text)) return { route: "repair-command", command: "shape" };
  if ((/\b(?:report|pdf)\b/.test(text) && /\b(?:open|show|print|make|get|give|save|export|download|generate|create|write)\b/.test(text)) || /^(?:the )?report$/.test(text)) return { route: "repair-command", command: "report" };
  const topic = topicOf(text);
  if (DEFINING.test(text)) return { route: "repair-reference", topic };
  if (/\bwhy\b|\bhow come\b|\bhow (?:does|do|is|are|can|should|would)\b|\bshould i\b|\bexplain\b|\bdoes (?:a|an|adding|making|using)\b|\brules?(?: of thumb)?\b|\bguidelines?\b/.test(text)) {
    return { route: "repair-reference", topic: topic ?? (VERDICT.test(text) ? "verdict" : null) };
  }
  const stated = statedOf(text, kind);
  // a fracture energy is a value the adhesive states, whatever else the words "peel" and "shear" name
  if (stated && (!topic || stated.field.unit === "energy")) return { route: "repair-result", topic: "stated", ...stated };
  // "What is the peel strength" asks for the value the adhesive states, not for the peel stress of the solved slice.
  if (stated && /\b(?:shear|peel) strength\b/.test(text) && !/\b(?:reach|reaches|reached|exceed|exceeds|pass|passes|above|below|over|under|when|where|at what|enough|safe|ok|okay|adequate|restor\w*)\b/.test(text)) {
    return { route: "repair-result", topic: "stated", ...stated };
  }
  // the load a question names, or the multiple of the load stated ("at three times the load"), is the one it is judged at (ADR-0136
  // amendment 5); a load of another kind ("at 2 kN") keeps its unit, so it is never compared as a load per width
  const level = levelNamed(text), loadNamed = level.quantities.find((q) => q.dimension !== "length");
  const named = loadNamed ? { value: loadNamed.value, unit: loadNamed.unit.replace("lbf/in", "lb/in") }
    : level.words !== null ? undefined : written(text).find((v) => v.kind === "load" || (v.kind === null && (/\b(?:at|carry|take|hold|under|for)\s*$/.test(text.slice(0, v.at)) || saidAsLoad(text, v.at, v.end))));
  const load = named ? { load: { value: named.value, ...(named.unit ? { unit: named.unit } : {}) } } : {};
  const times = level.unread !== null ? { unread: askForNumber(level)! } : level.times !== 1 ? { times: level.times } : {};
  if (topic === "elastic") return { route: "repair-result", topic, ...load, ...times, ...(asksPast(text) ? { past: true } : {}) };
  if ((topic === "bond" || topic === "carries") && PUSHED_ASKED.test(text)) return { route: "repair-result", topic, pushed: true };
  if (topic === "bond") {
    if (BOND_OR_PLIES.test(text)) return { route: "repair-result", topic, plies: /^(?:does|do|is|are|will|would|can)\b/.test(text) ? "yes-no" : "which" };
    return { route: "repair-result", topic, ...(BOND_STARTS.test(text) ? { onset: true } : {}) };
  }
  if ((topic === "forces" && /\b(?:patch|laminate|cover)\b/.test(text)) || topic === "ply" || topic === "first" || topic === "peel") return { route: "repair-result", topic };
  if (topic === "plystress") {
    const asked = askedStress(text), of = /\bpatch\b/.test(text) ? "patch" as const : /\bcover\b/.test(text) ? "cover" as const : /\b(?:laminate|parent)\b/.test(text) ? "parent" as const : null;
    return { route: "repair-result", topic, ...(asked ? { stress: asked } : {}), ...(of ? { of } : {}) };
  }
  if (topic === "carries") {
    if (!PLIES_FAIL.test(text)) return { route: "repair-result", topic };
    const crack = /\bfib(?:er|re)s?\b/.test(text) ? "fibre" : /\bmatrix\b|\bcrack(?:s|ed|ing)?\b/.test(text) ? "matrix" : null;
    return { route: "repair-result", topic, failed: true, ...(crack && /^(?:does|do|did|is|are|will|would|has|have|can)\b/.test(text) ? { crack } : {}) };
  }
  if (VERDICT.test(text) && !(stated && /\b(?:shear|peel) strength\b/.test(text))) return { route: "repair-result", topic: "verdict", ...load, ...times, ...(PUSHED_ASKED.test(text) ? { pushed: true } : {}) };
  // "the peak shear stress in the bondline" asks for the bondline's stress, not for the thickness the word "bondline" also names: a
  // stress is a result, and the bondline's thickness is asked for by a word of thickness
  const stressAsked = topic === "shear" && (/\bstress(?:es)?\b/.test(text) || (stated?.field.path === "adhesive.thickness" && !/\bthick\w*|\bthin\w*/.test(text)));
  if (stated && !stressAsked && (topic === null || topic === "size" || topic === "shear")) return { route: "repair-result", topic: "stated", ...stated };
  const step = topic === "shear" ? askedStep(text, -1) : null; // -1 is the last, whose number the repair has
  if (topic) return { route: "repair-result", topic, ...(step !== null ? { step } : {}) };
  if (PUSHED_ASKED.test(text) && CARRIED_ASKED.test(text)) return { route: "repair-result", topic: "carries", pushed: true };
  if (/\?$/.test(plain(message)) || ASKING.test(text)) return { route: "repair-reference", topic: null };
  return { route: "repair-unread" };
}

/** The verbs that open the second half of a planned request on a repair: a sweep, the solve, the bond, an answer, the pick used, or a change. */
const REPAIR_STEP_VERBS = String.raw`re-?solve|solve|follow|run|sweep|find|use|apply|take|keep|tell|show|give|let|see|check|report|set|make|change|add|remove|increase|reduce|regroup|cut|pick|choose|carry`;
const SOLVES = /^(?:please\s+)?(?:re-?)?solve\b|\bsolve (?:it|that|this|the (?:slice|pick|repair|result))\b|\b(?:run|do) (?:the )?(?:slice|solve)\b/;
const BONDS = /\bfollow (?:the |its )?bond\b|\b(?:until|till|where|when) (?:it|the bond) lets? go\b|\bde-?bond|\bbond (?:to failure|until)\b/;
/** The repair carried until its plies and its bond cannot hold the load (ADR-0141), as a plan's step (ADR-0144 amendment 8). */
const CARRIED = /^(?:please\s+)?carry (?:it|the repair|this|the slice)\b|\buntil it (?:cannot|can't|can not|no longer) (?:hold|carry|carries|holds)\b|\b(?:ply damage|pl(?:y|ies)'? damag\w*|damage in the plies)\b/;
/** The sweep's pick taken as the repair: "use it", "apply the pick". */
const USES = /^(?:please\s+)?(?:use|apply|take|keep)(?: it| that| this| the pick| its pick| that one)?$/;

/** A value written with its unit ("0.2 mm", "20 GPa", "4,500 psi", "300 N/mm"), and the words of a material's constants. */
const VALUE_WITH_UNIT = /(?<![\w.])\d+(?:[.,]\d+)*\s*(?:mm|cm|in(?:ch(?:es)?)?|m|gpa|mpa|kpa|msi|ksi|psi|n\/mm|kn\/m|n\/m|lbf?s?\/in(?:ch)?|pli)(?![\w/])/g;
const MATERIAL_CONSTANTS = /\b(?:poisson'?s?(?: ratio)?|(?:young'?s|shear|elastic) modulus|moduli|isotropic|ply thickness|e1|e2|g12|nu12)\b/;

/** Whether a sentence describes the repair in values (ADR-0136 amendment 2): a material's constants with a number, or three values or
 * more each with its unit ("glass-epoxy plies 0.2 mm thick, E 20 GPa, three steps of 10 mm"). The planner states it in one step, the
 * values it leaves out kept; a question is no description, and a problem that states its values and then asks is one by the sentences
 * that state them (ADR-0144 amendment 35). */
export function describesRepair(message: string): boolean {
  const text = plain(toldAndAsked(message).told);
  return (text.match(VALUE_WITH_UNIT)?.length ?? 0) >= 3 || (MATERIAL_CONSTANTS.test(text) && /\d/.test(text));
}

/** Whether a sentence asks for a change or a sweep and, in the same breath, another step: the sweep's pick used, the solve of the slice,
 * the bond followed until it lets go, the repair carried until it cannot hold the load, or an answer ("find the smallest repair that
 * stays elastic at 300 N/mm, then solve it", "add a step and follow the bond", "add a step and carry it until it cannot hold the
 * load"), or describes the repair in values (`describesRepair`). The API plans it where a model reads (ADR-0144, step 5). A single change, a sweep alone and a command alone stay with the page's patterns, and a question alone is never a plan. */
export function asksRepairPlan(message: string, kind: RepairKind = "flush"): boolean {
  if (describesRepair(message)) return true;
  const { told, asked } = toldAndAsked(message);
  const text = plain(told).replace(/[?!.]+$/, "").trim();
  if (!text) return false;
  if (setupOf(text).length) return true; // grips, a gauge, a weave (ADR-0219)
  const asks = new Set(clauses(text, REPAIR_STEP_VERBS).map((part) => {
    if (USES.test(part)) return "use";
    if (sweepOf(part, kind)) return "sweep";
    if (SOLVES.test(part)) return "solve";
    if (BONDS.test(part)) return "bond";
    if (CARRIED.test(part)) return "plies";
    if (ANSWERS.test(part)) return "answer";
    const changed = changeOf(part, kind);
    return changed?.route === "repair-change" && (changed.change !== null || changed.asks) ? "change" : null;
  }));
  if (asked) asks.add("answer"); // "set the load to 300 N/mm. Does it hold?" (amendment 35)
  const runs = asks.has("solve") || asks.has("bond") || asks.has("plies") || asks.has("answer");
  return ((asks.has("change") || asks.has("use")) && (asks.has("sweep") || runs)) || (asks.has("sweep") && runs);
}

/** A value with its unit: two of them in one message state something of a repair, whatever its question's words ("how does the shear run …"). */
const VALUES = /\d\s*(?:mm|cm|m|in(?:ch(?:es)?)?|mils?|MPa|GPa|psi|ksi|Msi|kN|N|lbf?|kips?|°|deg(?:rees)?)(?![A-Za-z])/g;

/** Who answers a message on the repair's page: the planner first, for a change or a sweep and another step in one sentence, where a
 * model reads (`planner`); then the page's own patterns (`readRepairAsk`), a fragment leaning on the message before. With no repair stated yet
 * (`empty`, amendment 10) a sentence that states something of one is planned; a question of the result or a command, with no value in it,
 * is told that none is stated. */
export function routeRepairAsk(message: string, kind: RepairKind, before: RepairAsk | undefined, planner: boolean, empty = false, talk?: readonly string[]): RepairAsk {
  if (planner && empty) {
    const read = readRepairAsk(message, kind, before, talk), states = (message.match(VALUES) ?? []).length > 1 || read.route === "repair-unread" || read.route === "repair-change" || (/\d/.test(message) && read.route !== "repair-reference");
    return states || describesRepair(message) ? { route: "repair-plan" } : read;
  }
  return planner && asksRepairPlan(message, kind) ? { route: "repair-plan" } : readRepairAsk(message, kind, before, talk);
}

// ---------------------------------------------------------------------------------------------------- the page's answers

/** Where grips, a gauge and a ply's weave are set, where no model reads them into a plan (ADR-0219): nothing is started without them. */
function setupAnswer(states: readonly RepairSetup[]): RepairSaid {
  const panel = states.includes("held") || states.includes("gauge");
  const lines = [
    ...(panel ? [`Under Load, set “How the panel is held” to “${PANEL_HOLDS.find((h) => h.id === "ends")?.label}” (a strip only); its gauge's length and face show once it is gripped.`] : []),
    ...(states.includes("weave") ? ["A typed material's “How its fibres run” is set in its own step (Laminate, Patch or Cover plies); a library material's record says its own."] : []),
    "Nothing was changed or started from this message.",
  ];
  const what = [...(states.includes("held") ? ["grips"] : []), ...(states.includes("gauge") ? ["a gauge"] : []), ...(states.includes("weave") ? ["a ply's weave"] : [])];
  const listed = what.length === 1 ? what[0] : `${what.slice(0, -1).join(", ")} and ${what[what.length - 1]}`;
  return said("redirect", `${capital(listed)} ${what.length === 1 && what[0] !== "grips" ? "is" : "are"} set in the steps`, lines, { states },
    panel ? "repair-loads" : "repair-laminate");
}

/** What the chat says: its kind, the answer as the heading, the lines under it (the basis first), what it read, the step it points to
 * and what the engineer may start from it. */
export type RepairOffer = "solve" | "report" | "bond" | "plies";
/** Where an answer points on the 3D repair (results plan, slice 5; ADR-0159): the largest shear or peel stress of the bond, as the solved
 * slice or the hand calculation puts it; the stage finds its part and point (`peakPart` in `lib/repair-model.ts`). */
/** Where an answer points on the 3D repair: the peak of the bondline's shear or peel, or a ply at a distance from the middle, with the
 * words of its label (ADR-0136 amendment). */
export type RepairMark = { peak: "shear" | "peel" } | { ply: Pick<PliesPlace, "kind" | "ply" | "r">; words: string };
/** One next step an answer offers (ADR-0159): a message the chat sends when it is tapped, read and previewed as any message. */
export type RepairSuggest = { label: string; message: string };
export type RepairSaid = {
  kind: string; heading: string; lines: string[]; data: Record<string, unknown>; panel?: string; offer?: RepairOffer;
  steps?: string[]; mark?: RepairMark; suggest?: RepairSuggest;
  /** the working behind its limits, from the report (results plan, slice 6; ADR-0160) */
  working?: ShownWorking;
  /** the repair the answer was read from, said under it by code (ADR-0099 amendment 19) */
  solvedFor?: string;
};

const said = (kind: string, heading: string, lines: string[] = [], data: Record<string, unknown> = {}, panel?: string, offer?: RepairOffer): RepairSaid =>
  ({ kind, heading, lines, data, ...(panel ? { panel } : {}), ...(offer ? { offer } : {}) });

const capital = (text: string): string => text.charAt(0).toUpperCase() + text.slice(1);
const numbered = (n: number, one: string, many: string): string => `${n} ${n === 1 ? one : many}`;

/** What the page holds when a message is answered: the description, the hand calculation's report, the solved slice when it belongs to
 * the repair as it stands, whether an older solve is kept, and what a solve still needs; and the same of the bond followed until it
 * lets go (ADR-0140), `bondNeeds` null where the analysis service follows no bonds; and the same of the repair carried with its plies
 * damaging (ADR-0141), with its second run on a finer mesh when there is one, and `pliesRunning` what a run under way is doing. */
export type RepairHeld = { /** what a factor of safety stated allows of the loads held, as the engine worked it (amendment 14) */ safety?: RepairSafety; repair: RepairDescription; /** the one the page's steps state now, where that is another than `repair`, the one the results were worked from, and is not worked */ steps?: RepairDescription | null; report: RepairReport | null; slice: SliceReport | null; sliceStale: boolean; needs: readonly SolveNeed[];
  bond?: BondReport | null; bondStale?: boolean; bondNeeds?: readonly SolveNeed[] | null;
  plies?: PliesReport | null; pliesFiner?: PliesReport | null; pliesSettle?: PliesReport | null; pliesStale?: boolean; pliesNeeds?: readonly SolveNeed[] | null; pliesRunning?: string | null };

/** A change as the page read it, before the engine words it: what the engineer checks the reading by. */
export function changeLine(found: RepairChange): string {
  if (found.action === "set") return `${capital(QUANTITY_WORDS[found.quantity])} set to ${shown(found.value)}${found.unit ? ` ${found.unit}` : " in the repair's own unit"}.`;
  const angles = "angles" in found && found.angles ? `, of plies at ${found.angles.map((a) => `${shown(a)}°`).join(", ")}` : "";
  if (found.action === "add_steps") return `${capital(numbered(found.count, "step", "steps"))} added${angles}.`;
  if (found.action === "remove_steps") return `${capital(numbered(found.count, "step", "steps"))} removed.`;
  if (found.action === "set_steps") return `The number of steps set to ${found.count}${angles}.`;
  return found.action === "regroup" ? `The same plies in steps of ${numbered(found.count, "ply", "plies")}.` : `The same plies cut in ${numbered(found.count, "step", "steps")}.`;
}

/** A sweep as the page read it. */
export function sweepLine(found: RepairSweep, assumed = false): string {
  const what = found.quantity === "steps" ? "The same plies in every number of steps that divides them"
    : `${capital(QUANTITY_WORDS[found.quantity])}${found.start !== undefined && found.end !== undefined ? ` from ${shown(found.start)} to ${shown(found.end)}${found.unit ? ` ${found.unit}` : ""}` : found.values ? ` at ${found.values.map((v) => shown(v)).join(", ")}${found.unit ? ` ${found.unit}` : ""}` : ", from a fifth of its value to twice it"}`;
  const load = found.load === undefined ? "" : `, for the smallest repair whose adhesive is still elastic at ${shown(found.load)}${found.load_unit ? ` ${found.load_unit}` : " in the repair's own unit"}`;
  return `${what}${load}.${assumed ? " No quantity was named, so the step length is swept: name the number of steps, the bondline or the overlap to sweep another." : ""}`;
}

/** What comes first in a solved slice, as a heading. */
const FIRST_SHORT: Record<"adhesive" | "peel" | "ply", string> = { adhesive: "The adhesive's elastic limit in shear", peel: "The bondline's peel strength", ply: "A ply's strength" };
const SOLVE_FIRST = "Solve the slice to get it: a few seconds.";
const staleLine = (held: RepairHeld): string => (held.sliceStale ? "The slice was solved for the repair as it was: solve it again for the repair as it stands." : SOLVE_FIRST);

/** The step that states what following the bond still needs: the adhesive's own numbers, or the rest of what a solve needs. */
const bondPanel = (needs: readonly SolveNeed[]): string => (needs.some((n) => n.path.startsWith("adhesive.")) ? "repair-adhesive" : "repair-solve");
const FOLLOW_FIRST = "Follow the bond to get it: about ten seconds.";

/** A question of the bond past its elastic limit (ADR-0140): the load at which the followed bond lets go in this model, or where and
 * when it first softens, as the solver gave them; without a run, what a run needs or the offer to start one. Never a strength. */
function bondAnswer(ask: Extract<RepairAsk, { route: "repair-result" }>, held: RepairHeld): RepairSaid {
  const bond = held.bond ?? null, needs = held.bondNeeds ?? null;
  if (ask.plies && held.plies) { // the run with the plies damaging answers it whether or not the bond alone was followed
    const carried = carriedBondOrPlies(ask.plies, held.plies, held.pliesFiner ?? null);
    if (carried) return carried;
  }
  if (!bond) {
    const heading = "The bond is not followed yet";
    if (needs === null) return said("none", heading, ["This page works the bondline by hand and as a solved slice, both elastic: neither says when the bond lets go."], {}, "repair-solve");
    if (needs.length) return said("none", heading, [`To follow it until it lets go, the repair still needs ${needs.map((n) => n.words).join("; ")}.`], {}, bondPanel(needs));
    return said("none", heading, [held.bondStale ? "The bond was followed for the repair as it was: follow it again for the repair as it stands." : FOLLOW_FIRST], {}, "repair-solve", "bond");
  }
  const words = bondWords(bond), u = bond.units, force = unitText(u.force), length = unitText(u.length);
  const data = { onset: bond.onset.load, let_go: bond.let_go?.load ?? null };
  if (ask.onset) {
    // "Bond", not "The bond": with a four-figure load the heading keeps to the 60 characters a heading is given (ADR-0121)
    return said("result", `Bond first softens at ${shown(bond.onset.load)} ${force}, ${shown(bond.onset.r)} ${length} from the middle`, [
      `In ${inSentence(bond.onset.part)}: ${words.onsetStress}`,
      bond.let_go ? `${words.headline}. ${LET_GO_IS_NOT_THE_STRENGTH}` : words.short,
    ], data, "repair-solve");
  }
  if (ask.plies) return (held.plies ? carriedBondOrPlies(ask.plies, held.plies, held.pliesFiner ?? null) : null) ?? bondOrPlies(ask.plies, bond, held, data);
  const before = plyBefore(bond, held.slice);
  return said("result", words.headline, [words.softens, ...(words.extent ? [words.extent] : [words.short]), ...(before ? [before] : []), ...(bond.let_go ? [LET_GO_IS_NOT_THE_STRENGTH] : [])],
    data, "repair-solve");
}

/** The step that states what carrying the repair still needs: a ply material's strengths and energies, or what following the bond needs. */
const pliesPanel = (needs: readonly SolveNeed[]): string => (needs.some((n) => n.path.startsWith("patch.")) ? "repair-patch"
  : needs.some((n) => n.path.startsWith("parent.")) ? "repair-laminate" : bondPanel(needs));
/** What a slice's first limit leaves out, after the sentence that gives it (`pliesNotChecked`). */
const notChecked = (slice: SliceReport): string => (pliesNotChecked(slice) ? ` ${pliesNotChecked(slice)}` : "");
const CARRY_FIRST = "Carry the repair until it cannot hold the load to get it: a few minutes.";

/** What had failed at the largest load a carried repair held, as a heading short enough to be one: which of the bond and the plies
 * has begun to fail, the counts being the lines under it. A question of yes or no (`crack`: do fibres break, does the matrix crack)
 * opens with the yes or the no and its count. */
function failedHeading(plies: PliesReport, crack?: "fibre" | "matrix"): string {
  // the counts are the stated run's at the load it held, so a repair with a low and a high says which run that is (ADR-0141 amendment 14)
  const at = plies.at_held, at_load = `at ${shown(plies.load.held)} ${unitText(plies.units.force)}${plies.range ? ", with its values as stated," : ""}`;
  const begun = at.plies.filter((row) => !BENDING.includes(row.crack)), split = (at.delamination?.parted ?? 0) > 0; // a ply that yields in shear has not failed
  if (crack) {
    const count = begun.filter((row) => (row.crack === "matrix" || row.crack === "shear") === (crack === "matrix")).reduce((sum, row) => sum + row.elements, 0);
    const what = crack === "matrix" ? "the matrix is cracked" : "fibres are broken";
    return count ? `Yes: ${what} in ${count.toLocaleString("en-US")} ${count === 1 ? "element" : "elements"} ${at_load}` : `No: ${crack === "matrix" ? "no matrix is cracked" : "no fibres are broken"} ${at_load}`;
  }
  const parted = Math.abs(at.bond.parted) > 1e-9 * at.bond.length, softening = Math.abs(at.bond.softening) > 1e-9 * at.bond.length;
  if (begun.length || split) {
    if (parted) return `${capital(at_load)} the bond and the plies have begun to fail`;
    return `${capital(at_load)} ${split ? "the patch's plies have parted" : "plies have cracked"} and ${givesOf(plies) === "unsettled" ? "the bond is softening" : "no bond has parted"}`;
  }
  if (parted) return `${capital(at_load)} bond has parted and no ply has failed`;
  return softening ? `${capital(at_load)} the bond is softening and nothing has parted` : `Nothing had failed ${at_load}, the largest load held`;
}

/** The words of a push in a question of the load a repair carries. */
const PUSHED_ASKED = /\b(?:compress\w*|push\w*|crush\w*)\b/;
const CARRIED_ASKED = /\bloads?\b[^?]*\b(?:carr(?:y|ies)|take|hold|withstand|fail\w*|break\w*)\b|\b(?:strength|capacity)\b/;
/** Asked what a repair carries under a push: the runs that follow it to its end raise a pull, and a pull's load is not a push's answer. */
const pullAlone = (): RepairSaid => said("none", "Not worked under a push", [
  "The repair is followed to its end under a pull alone. Pushed, its plies can crush and its panel can buckle first, so the pull's load is not its answer.",
  "State the load as a push, below zero, and its stresses and first limit are worked for it."], {}, "repair-loads");

/** A question of the load the repair carries with its plies damaging (ADR-0141), or of what had failed by then: from the run the page
 * holds, as the solver gave it; without one, what a run needs, that one is under way, or the offer to start one. Never a strength.
 * Null where the analysis service makes no such run, so the page's plain answer on verdicts stands. */
function carriesAnswer(ask: Extract<RepairAsk, { route: "repair-result" }>, held: RepairHeld): RepairSaid | null {
  const plies = held.plies ?? null, needs = held.pliesNeeds ?? null;
  if (!plies) {
    if (needs === null) return null;
    const heading = "The repair is not carried to that load yet";
    if (held.pliesRunning) return said("none", "The repair is being carried now", [held.pliesRunning, "Ask again when it is done: the Solve step shows it."], {}, "repair-solve");
    if (needs.length) return said("none", heading, [pliesNeedsWords(needs)], {}, pliesPanel(needs));
    return said("none", heading, [held.pliesStale ? "It was carried as it was: carry it again for the repair as it stands." : CARRY_FIRST], {}, "repair-solve", "plies");
  }
  const words = pliesWords(plies, held.pliesFiner ?? null, held.pliesSettle ?? null);
  const data = carriedData(plies);
  if (ask.failed) return said("result", failedHeading(plies, ask.crack), [...words.failed, ...(words.gives ? [words.gives] : []), `${words.headline}.${words.warned} ${words.range ? `${words.range} ` : ""}${CARRIES_IS_NOT_THE_STRENGTH}`], data, "repair-solve");
  return said("result", words.headline, [...(words.range ? [words.range] : []), words.bracket, words.softens, ...(words.gives ? [words.gives] : []), ...(held.pliesFiner ? [words.mesh] : []), ...(words.unsettled ? [words.unsettled] : []), CARRIES_IS_NOT_THE_STRENGTH],
    data, "repair-solve");
}

/** "Does the bond fail before the plies?" where the repair was carried with its plies damaging: what had failed at the largest load
 * held says which gives. Null when neither had begun to fail there, and the elastic runs answer as before. */
function carriedBondOrPlies(asked: "yes-no" | "which", plies: PliesReport, finer: PliesReport | null): RepairSaid | null {
  const words = pliesWords(plies, finer), gives = givesOf(plies), yes = asked === "yes-no";
  if (gives === null) return null;
  const heading = gives === "plies" ? `${yes ? "No: the" : "The"} plies give first in this model; no bond has parted`
    : gives === "bond" ? `${yes ? "Yes: the" : "The"} bond gives first in this model; no ply has failed`
    : gives === "unsettled" ? "This run does not settle which gives first"
    : gives === "panel" ? `${yes ? "Neither: the" : "The"} whole panel gives first, across its width` : "The bond and the plies have both begun to fail";
  const otherwise = givesOtherwise(plies); // the bond gives in one run and the plies in another: which comes first rests on the values
  return said("result", otherwise && gives !== "unsettled" ? "Which gives first rests on values not measured" : heading, [...(otherwise || gives === "unsettled" ? [words.gives] : []), `${words.headline}. ${words.bracket}`, ...(words.range ? [words.range] : []), words.softens, ...words.failed, ...(words.unsettled ? [words.unsettled] : []), CARRIES_IS_NOT_THE_STRENGTH],
    carriedData(plies), "repair-solve");
}

/** "Does the bond fail before the plies?": the load at which the followed bond lets go beside the load at which the solved slice's
 * first ply reaches a strength, the earlier named first. The two are separate elastic-ply models, which the answer says. */
function bondOrPlies(asked: "yes-no" | "which", bond: BondReport, held: RepairHeld, data: Record<string, unknown>): RepairSaid {
  const words = bondWords(bond), force = unitText(bond.units.force), fell = bond.let_go;
  const slice = held.slice, ply = slice && slice.units.force === bond.units.force ? slice.first_ply : null;
  if (!fell) return said("result", words.headline, [words.short], data, "repair-solve");
  if (!ply) {
    return said("none", `${words.headline}; the plies' loads are not worked here`,
      [slice ? "The solved slice checks no ply: the materials state no strengths." : staleLine(held), LET_GO_IS_NOT_THE_STRENGTH], data, "repair-solve", slice ? undefined : "solve");
  }
  const pliesFirst = ply.load < fell.load, yes = asked === "yes-no", open = pliesNotChecked(slice!);
  const plyLoad = `${shown(ply.load)} ${force}`, bondLoad = `${shown(fell.load)} ${force}`;
  const softens = `The bond first softens at ${shown(bond.onset.load)} ${force} and goes on carrying load while it softens.`;
  if (pliesFirst) {
    return said("result", `${yes ? "No: a" : "A"} ply reaches a strength first, at ${plyLoad}`, [
      `${capital(inSentence(ply.name))}, in the solved slice. The bond lets go later in this model, at ${bondLoad}, with every ply kept elastic.`,
      ...(open ? [open] : []),
      softens,
      "From the ply's load on, the plies' damage, which neither run follows, would change both answers.",
    ], { ...data, first_ply: ply.load }, "repair-solve");
  }
  if (open) { // a ply held to no strength may go before the bond, so neither is said to come first
    return said("result", "Which comes first is not known: not every ply was checked", [
      open, `In this model the bond lets go at ${bondLoad}. In the solved slice the first ply that was checked, ${inSentence(ply.name)}, reaches a strength at ${plyLoad}.`, softens, LET_GO_IS_NOT_THE_STRENGTH,
    ], { ...data, first_ply: ply.load }, "repair-solve");
  }
  return said("result", `${yes ? "Yes: the" : "The"} bond lets go first in this model, at ${bondLoad}`, [
    `In the solved slice the first ply, ${inSentence(ply.name)}, reaches a strength at ${plyLoad}.`, softens, LET_GO_IS_NOT_THE_STRENGTH,
  ], { ...data, first_ply: ply.load }, "repair-solve");
}

/** The load an answer is judged at, and the load it is the factor of safety times. */
const judgedAt = (ask: Extract<RepairAsk, { route: "repair-result" }>, at: number, load: number, force: string): string => {
  const { counts } = recordOf(ask.safety);
  return counts !== undefined && ask.times === counts ? `${shown(at)} ${force} (${counts} times ${shown(load)} ${force})` : `${shown(at)} ${force}`;
};
/** The load a question names, in the report's own unit: undefined where it names none, null where its unit is no load per width. */
const loadNamed = (ask: Extract<RepairAsk, { route: "repair-result" }>, force: string): number | null | undefined =>
  ask.load && (ask.load.unit ? loadIn(ask.load.value, ask.load.unit, force) : ask.load.value);

function resultAnswer(ask: Extract<RepairAsk, { route: "repair-result" }>, held: RepairHeld, report: RepairReport): RepairSaid {
  const u = report.units, stress = unitText(u.stress), force = unitText(u.force), length = unitText(u.length);
  const lap = report.lap, answer = lap.answer, slice = held.slice, sizes = report.sizes;
  const kind = report.kind;
  const limitLoad = elasticLimit(report); // the load the adhesive takes to its elastic limit, which needs its strength and no load
  const noLoad = () => said("none", "No load stated yet", ["State a load per unit width, under Panel and load, to work the bondline.",
    ...(limitLoad === null ? [] : [`The adhesive reaches its elastic limit at ${shown(limitLoad)} ${force}, by hand.`])], {}, "repair-loads");
  const noSlice = (heading: string) => (held.needs.length
    ? said("none", heading, [`The solve of the slice still needs ${held.needs.map((n) => n.words).join("; ")}.`], {}, "repair-solve")
    : said("none", heading, [staleLine(held)], {}, "repair-solve", "solve"));
  switch (ask.topic) {
    case "analysis": return analysisAnswer(held, report);
    case "working": {
      if (!answer || lap.load === undefined) return noLoad();
      const working = workingOf(held);
      if (!working) return said("none", "No working to show yet", ["The working is of the load at the adhesive's elastic limit: state the adhesive's shear strength under Adhesive."], { topic: "working" }, "repair-adhesive");
      return { ...said("working", `${working.title}: the working`, [working.where, ...working.words], { topic: "working", source: slice ? "slice" : "hand" }),
        working, steps: [`Read the hand calculation${slice ? " and the solved slice" : ""}`, "Wrote out each limit from the report", "Marked the largest shear on the cut along the load"],
        mark: { peak: "shear" } };
    }
    case "bond": return ask.pushed ? pullAlone() : bondAnswer(ask, held);
    case "carries": {
      if (ask.pushed) return pullAlone();
      const carried = carriesAnswer(ask, held);
      if (carried) return carried;
      return resultAnswer({ route: "repair-result", topic: "verdict" }, held, report);
    }
    case "stated": {
      const field = ask.field!;
      const value = valueAt(held.repair, field.path);
      const unit = field.unit && field.unit !== "deg" ? REPAIR_UNIT_LABELS[unitsOf(held.repair)][field.unit] : "";
      const panel = ask.panel;
      if (value === undefined) return said("none", `${field.label}: not stated`, [field.hint ?? "The repair states no value for it."], { path: field.path }, panel);
      return said("result", `${field.label}: ${typeof value === "number" ? shown(value) : String(value)}${unit ? ` ${unit}` : ""}`, ["As the repair states it."], { path: field.path, value }, panel);
    }
    case "size": {
      const cut = kind === "external"
        ? `A ${report.patch_layup.length}-ply patch bonded on top, ${shown(sizes.patch_thickness)} ${length} thick, over a hole through the laminate.`
        : `${capital(numbered(sizes.plies_removed, "ply", "plies"))} cut ${shown(sizes.depth)} ${length} deep${sizes.through ? ", through every ply" : `; ${numbered(sizes.plies_left, "ply is", "plies are")} left under the patch`}.`;
      return said("result", `${shown(sizes.repair_diameter)} ${length} across`, [cut, `The laminate is ${shown(sizes.thickness)} ${length} thick.`],
        { repair_diameter: sizes.repair_diameter }, "repair-damage");
    }
    case "steps": {
      const steps = Number(valueAt(held.repair, "steps.count")), per = Number(valueAt(held.repair, "steps.plies") ?? 1);
      return said("result", `${capital(numbered(steps, "step", "steps"))} of ${numbered(per, "ply", "plies")} each`,
        [`Each step is ${shown(Number(valueAt(held.repair, "steps.length")))} ${length} long; the repair is ${shown(sizes.repair_diameter)} ${length} across.`], { steps, plies_per_step: per }, "repair-damage");
    }
    case "layup": {
      const list = (angles: unknown): string => `[${(Array.isArray(angles) ? angles : []).map((a) => String(a).replace("-", "−")).join("/")}]`;
      const cover = valueAt(held.repair, "cover.layup");
      return said("result", `Patch ${list(report.patch_layup)}, ${kind === "external" ? "from the laminate upward" : "deepest ply first"}`, [
        `Laminate ${list(valueAt(held.repair, "parent.layup"))}, bottom ply first.`,
        ...(kind === "external" ? [] : [valueAt(held.repair, "patch.layup") === undefined ? "The patch repeats the angles of the plies removed." : "The patch's plies are listed on the Patch step."]),
        ...(cover !== undefined ? [`Cover plies ${list(cover)}.`] : []),
      ], { patch: report.patch_layup }, "repair-patch");
    }
    case "shear": {
      if (!answer || lap.load === undefined) return noLoad();
      if (ask.step !== undefined) return stepShear(ask.step, held, report);
      const peak = Math.abs(answer.peak_shear.value);
      return { ...said("result", `${shown(peak)} ${stress} by hand, ${peakPlace(report)}`, [
        `The largest shear stress in the adhesive under ${shown(lap.load)} ${force}.`,
        slice ? `Solved as a slice: ${shown(Math.abs(slice.bond.peak_shear.value))} ${stress}, ${shown(slice.bond.peak_shear.r)} ${length} from the middle (${inSentence(slice.bond.peak_shear.part)}).`
          : held.sliceStale ? "The slice was solved for the repair as it was: solve it again to compare." : "The solved slice gives it too, with the peel stress.",
      ], { peak_shear: peak, slice: slice ? Math.abs(slice.bond.peak_shear.value) : null }, "repair-solve"), mark: { peak: "shear" } };
    }
    case "limit": {
      if (limitLoad === null) {
        if (!answer) return noLoad();
        return said("none", "No elastic limit load: the adhesive states no shear strength", ["State it on the Adhesive step: the stress at the adhesive's elastic limit."], {}, "repair-adhesive");
      }
      return said("result", `${shown(limitLoad)} ${force} by hand`, [
        `The load at which the adhesive reaches its elastic limit in shear${answer ? `, ${peakPlace(report)}` : ""}.`,
        ...(slice && slice.elastic_limit_load !== null ? [`Solved as a slice: ${shown(slice.elastic_limit_load)} ${force}.`] : []),
        NOT_THE_STRENGTH,
      ], { elastic_limit_load: limitLoad, slice: slice?.elastic_limit_load ?? null }, "repair-solve");
    }
    case "elastic": {
      if ((!answer || lap.load === undefined) && (limitLoad === null || !ask.load)) return noLoad();
      const limit = limitLoad;
      if (limit === null) return said("none", "No elastic limit load: the adhesive states no shear strength", ["State it on the Adhesive step: the stress at the adhesive's elastic limit."], {}, "repair-adhesive");
      const reaches = `The adhesive reaches its elastic limit in shear at ${shown(limit)} ${force}${answer ? `, ${peakPlace(report)}` : ""}.`;
      const named = loadNamed(ask, u.force);
      if (named === null) {
        return said("result", `The adhesive reaches its elastic limit at ${shown(limit)} ${force} by hand`, [notALoad(`${ask.load!.value} ${ask.load!.unit}`), NOT_THE_STRENGTH], { elastic_limit_load: limit }, "repair-solve");
      }
      if (ask.unread) return said("result", `The adhesive reaches its elastic limit at ${shown(limit)} ${force} by hand`, [ask.unread, NOT_THE_STRENGTH], { elastic_limit_load: limit }, "repair-solve");
      const at = (named ?? lap.load ?? 0) * (ask.times ?? 1), elastic = Math.abs(at) <= limit; // a push is below zero, a limit a size
      const word = TURNED.test(ask.level?.question ?? "") ? "By hand" : `${elastic === !ask.past ? "Yes" : "No"}, by hand`; // "does it cease to be elastic?" is told the fact
      return said("result", `${word}: ${elastic ? "still elastic" : "past its elastic limit"} at ${shown(at)} ${force}`, [
        reaches,
        ...(slice?.first ? [`In the solved slice, ${FIRST_WORDS[slice.first.what]} first, at ${shown(slice.first.load)} ${force}.${notChecked(slice)}`] : []),
        NOT_THE_STRENGTH, ...(ask.load === undefined || ask.load === null ? report.not_checked ?? [] : []),
      ], { elastic, at, elastic_limit_load: limit, ...(ask.safety !== undefined ? { judged: judgedAt(ask, at, named ?? lap.load ?? 0, force) } : {}) }, "repair-solve");
    }
    case "peel": {
      if (!slice) return noSlice("The hand calculation has no peel stress");
      const peel = slice.bond.peak_peel;
      return { ...said("result", `${shown(peel.value)} ${stress} in the solved slice`, [
        `The largest peel stress, ${shown(peel.r)} ${length} from the middle (${inSentence(peel.part)}).`,
        slice.peel_limit_load !== null ? `It reaches the peel strength at ${shown(slice.peel_limit_load)} ${force}.` : "Not judged: the adhesive states no peel strength.",
        "The hand calculation has no peel stress.",
      ], { peak_peel: peel.value }, "repair-solve"), mark: { peak: "peel" } };
    }
    case "ply": {
      if (held.plies && !held.pliesStale) return carriedFirst(held.plies, slice);
      if (!slice) return noSlice("The plies are checked in the solved slice");
      const first = slice.first_ply;
      const out = said("result", first ? `${capital(inSentence(first.name))} at ${shown(first.load)} ${force}` : "No ply is checked", [sliceWords(slice).ply, ...(slice.first ? [sliceWords(slice).first] : [])],
        { first_ply: first?.name ?? null }, "repair-solve");
      const mark = first ? plyMark(first, `First ply: ${inSentence(first.name).replace(/^the /, "")}, ${shown(first.load)} ${force}`) : null;
      return mark ? { ...out, mark } : out;
    }
    case "plystress": return plyStressAnswer(slice, ask.stress, ask.of) ?? noSlice("The plies' stresses are found in the solved slice");
    case "first": {
      if (!slice) {
        if (!answer || answer.elastic_limit_load === undefined) return noSlice("What comes first is found in the solved slice");
        return said("none", "By hand, only the adhesive's shear is worked", [
          `It reaches its elastic limit at ${shown(answer.elastic_limit_load)} ${force}. ${NOT_THE_STRENGTH}`, "The solved slice adds the peel stress and each ply, and says which comes first.",
        ], {}, "repair-solve", held.needs.length ? undefined : "solve");
      }
      if (!slice.first) return said("none", "Nothing is judged in the slice", ["The repair states no strength of the adhesive or of the plies to hold the stresses to."], {}, "repair-adhesive");
      const words = sliceWords(slice);
      const out = said("result", `${FIRST_SHORT[slice.first.what]}, at ${shown(slice.first.load)} ${force}`,
        [`In the solved slice, as the load grows, ${FIRST_WORDS[slice.first.what]} first.`, slice.first.what === "ply" ? words.ply : `${NOT_THE_STRENGTH}${notChecked(slice)}`],
        { first: slice.first }, "repair-solve");
      // marked where it is (ADR-0136 amendment): the bondline's peak shear or peel, or the first ply
      const mark: RepairMark | null = slice.first.what === "adhesive" ? { peak: "shear" } : slice.first.what === "peel" ? { peak: "peel" }
        : slice.first_ply ? plyMark(slice.first_ply, `First ply: ${inSentence(slice.first_ply.name).replace(/^the /, "")}`) : null;
      return mark ? { ...out, mark } : out;
    }
    case "forces": {
      if (!answer || lap.load === undefined) return noLoad();
      const forces = answer.boundary_forces, last = forces[forces.length - 1];
      // "carries" is the force in the patch under the load stated, by hand: where the laminate ends, all of it
      return said("result", `The patch carries ${shown(last)} of the ${shown(lap.load)} ${force} at ${lap.ends_at_the_middle ? "the middle" : "the hole"}`, [
        lap.ends_at_the_middle ? "At the repair's middle the plies left under the patch carry the rest." : "At the edge of the hole the laminate ends, so the patch carries all of it.",
        `By hand, at the inner end of each step: ${lap.steps.map((step, i) => `${inSentence(step.name).replace(/^the /, "")} ${shown(forces[i + 1])}`).join(", ")} ${force}.`,
      ], { boundary_forces: forces }, "repair-solve");
    }
    default: { // a verdict: the page gives none, and says what it does give
      if (ask.pushed && !(lap.load !== undefined && lap.load < 0)) return pullAlone(); // the runs and the load held are a pull's
      if (!answer || lap.load === undefined) return said("verdict", "This page gives no strength or verdict", [limitLoad === null
        ? "It gives the adhesive's largest shear stress and the load at its elastic limit, once a load is stated."
        : `By hand, the adhesive reaches its elastic limit in shear at ${shown(limitLoad)} ${force}. State a load for the stress it makes.`], { elastic_limit_load: limitLoad }, "repair-loads");
      const limit = answer.elastic_limit_load;
      const lines: string[] = ask.unread ? [ask.unread] : [];
      let judged: string | null = null;
      if (limit === undefined) lines.push(`By hand, the largest bondline shear is ${shown(Math.abs(answer.peak_shear.value))} ${stress} under ${shown(lap.load)} ${force}. The adhesive states no shear strength, so no elastic limit load is given.`);
      else {
        const named = loadNamed(ask, u.force), at = (named ?? lap.load) * (ask.times ?? 1);
        if (named === null) lines.push(notALoad(`${ask.load!.value} ${ask.load!.unit}`));
        if (named !== null && (ask.load || ask.times) && ask.safety !== undefined) judged = judgedAt(ask, at, named ?? lap.load, force);
        lines.push(named !== null && (ask.load || ask.times)
          ? `By hand, the adhesive is ${Math.abs(at) <= Math.abs(limit) ? "still elastic" : "past its elastic limit"} at ${shown(at)} ${force}: it reaches that limit at ${shown(limit)} ${force}.`
          : `By hand, the adhesive reaches its elastic limit in shear at ${shown(limit)} ${force}; the load stated is ${shown(lap.load)} ${force}.`);
      }
      lines.push(slice?.first ? `In the solved slice, ${FIRST_WORDS[slice.first.what]} first, at ${shown(slice.first.load)} ${force}.${notChecked(slice)}` : "The solved slice adds the peel stress and each ply, and says which comes first.");
      const fell = held.bond?.let_go ?? null, carried = held.plies ?? null;
      if (fell && held.bond) lines.push(`With the bond followed, it lets go at ${shown(fell.load)} ${unitText(held.bond.units.force)} in this model.`);
      if (carried) {
        lines.push(`With the plies damaging as well, ${cardAlone(pliesWords(carried).card)}`);
        lines.push("None of these is the repair's strength: plies parting from each other are not followed, and what the analysis leaves out is listed under the results.");
      } else if (fell) lines.push("None of these is the repair's strength: the plies are not checked for damage, and what the analysis leaves out is listed under the results.");
      else lines.push("Neither is a failure load: the adhesive yields before it fails, and what the analysis leaves out is listed under the results.");
      return said("verdict", "This page gives no strength or verdict", lines, { elastic_limit_load: limit ?? null, let_go: fell?.load ?? null, carries: carried ? carriedData(carried).held : null, ...(judged ? { judged } : {}) }, "repair-solve",
        slice || held.needs.length ? undefined : "solve");
    }
  }
}

/** The patch analysis as it stands (results plan, slice 5; ADR-0159): the card's verdict as the heading (`repairVerdict`, ADR-0161), then
 * one line each for the adhesive's elastic limit, the bond's largest shear and peel, the first ply, the bond followed and the plies
 * damaging, as far as each has been run for the repair as it is; what the page did to answer, the largest shear marked on the model, and
 * one next step: solve the slice when only the hand calculation is held, else one more step previewed. Every number is the engine's or
 * the solver's, worded as the page's other answers word it. */
function analysisAnswer(held: RepairHeld, report: RepairReport): RepairSaid {
  const answer = report.lap.answer, slice = held.slice, bond = held.bond ?? null, plies = held.plies ?? null;
  if (!answer || report.lap.load === undefined) {
    const alone = elasticLimit(report);
    return alone === null ? said("none", "No load stated yet", ["State a load per unit width, under Panel and load, to work the bondline."], {}, "repair-loads")
      : said("analysis", `Adhesive limit ${shown(alone)} ${unitText(report.units.force)} by hand; no load stated`, ["The load at which the adhesive reaches its elastic limit in shear.", NOT_THE_STRENGTH], { source: "hand" }, "repair-loads");
  }
  const v = repairVerdict(report, { slice, bond, plies, repair: held.repair ?? null });
  // the card's verdict, short enough for a heading (criterion 8): the load stated and the first limit's load; the card's own sentence
  // follows, unless the slice's limit line below says the same (the adhesive first, on the slice alone)
  const load = `${shown(report.lap.load)} ${unitText(report.units.force)}`, whole = !!(plies || bond || slice?.first);
  const heading = v.value === null ? v.lead.replace(/\.$/, "")
    : whole ? (v.tone === "past" ? `Past its first limit, ${v.value}, at ${load}` : `Elastic at ${load}; first limit at ${v.value}`)
    : (v.tone === "past" ? `Adhesive past its limit, ${v.value} by hand, at ${load}` : `Adhesive elastic at ${load}; limit ${v.value} by hand`);
  const lines: string[] = slice && !bond && !plies && slice.first?.what === "adhesive" ? [] : [`${v.text}${v.value ?? ""}${v.after}`];
  if (slice) {
    const words = sliceWords(slice);
    lines.push(words.limit.replace(` ${NOT_THE_STRENGTH}`, ""), words.shear, sentenceOf(words.peel), sentenceOf(words.ply));
  } else {
    const hand = answerWords(report);
    lines.push(`${hand.headline}, by hand, ${peakPlace(report)}.`,
      held.needs.length ? `The solved slice adds the peel stress and each ply; it still needs ${held.needs.map((n) => n.words).join("; ")}.` : "The solved slice adds the peel stress and each ply: a few seconds.");
  }
  if (bond) lines.push(`With the bond followed, it first softens at ${shown(bond.onset.load)} ${unitText(bond.units.force)}${bond.let_go ? ` and lets go at ${shown(bond.let_go.load)} ${unitText(bond.units.force)}` : ""} in this model.`);
  if (plies) lines.push(`With the plies damaging as well, ${cardAlone(pliesWords(plies).card)}`);
  lines.push(bond || plies ? "None of these is the repair's strength: what the analysis leaves out is listed under the results." : NOT_THE_STRENGTH);
  const read = ["the hand calculation", ...(slice ? ["the solved slice"] : []), ...(bond ? ["the bond followed"] : []), ...(plies ? ["the plies damaging"] : [])];
  const steps = [`Read ${read.length > 1 ? `${read.slice(0, -1).join(", ")} and ${read[read.length - 1]}` : read[0]}`,
    slice ? "Checked the adhesive, the plies and the bond" : "Checked the adhesive's shear along the lap", "Marked the largest shear on the cut along the load"];
  return {
    ...said("analysis", heading, lines, { source: slice ? "slice" : "hand", first: v.value }, "repair-solve", slice || held.needs.length ? undefined : "solve"),
    steps, mark: { peak: "shear" },
    ...(slice ? { suggest: { label: "Preview one more step", message: "add a step" } } : {}),
  };
}

/** A ply of the slice or of a carried run as a mark on the 3D repair: its part, its number and its distance from the middle; null
 * without a distance. */
function plyMark(ply: { kind: PliesPlace["kind"]; name?: string; ply?: number; r: number | null }, words: string): RepairMark | null {
  const number = ply.ply ?? Number(/\bply (\d+)/.exec(ply.name ?? "")?.[1]);
  return ply.r === null || !Number.isFinite(number) ? null : { ply: { kind: ply.kind, ply: number, r: ply.r }, words };
}

/** Which stress of a ply a failure mode reads, and its words. */
const MODE_STRESS: Record<string, { index: 0 | 1 | 2; words: string }> = {
  "longitudinal tension": { index: 0, words: "tension along the fibres" }, "longitudinal compression": { index: 0, words: "compression along the fibres" },
  "transverse tension": { index: 1, words: "tension across the fibres" }, "transverse compression": { index: 1, words: "compression across the fibres" },
  "in-plane shear": { index: 2, words: "in-plane shear" },
};

/** The stress a question names, of the plies it names (amendment 7): the largest of the values the slice keeps, each ply's where it is
 * nearest its strength, which is said, since a ply may hold more elsewhere. A stress no such ply has is said to be none. */
function namedPlyStress(slice: SliceReport, asked: AskedStress, of?: "patch" | "cover" | "parent"): RepairSaid {
  const stress = unitText(slice.units.stress), force = unitText(slice.units.force), length = unitText(slice.units.length);
  const PART = { patch: "patch", cover: "cover", parent: "laminate" };
  const plies = pliesNamed(asked), where = [plies, of && `the ${PART[of]}`].filter(Boolean).join(" of ") || "the plies";
  if (asked.component === "through") {
    return said("none", "The plies' shear through the thickness is not read", ["The slice keeps each ply's three in-plane stresses, and the adhesive's shear and peel stress."], { topic: "plystress" }, "repair-solve");
  }
  const checked = slice.plies.filter((p) => p.stress && (!of || p.kind === of) && inPlies(asked, Number(/ply (\d+)/.exec(p.name)?.[1] ?? NaN), p.angle));
  if (!checked.length) return said("none", `No ply is kept for ${where}`, [slice.plies.some((p) => p.stress) ? `The slice's plies are: ${slice.plies.map((p) => inSentence(p.name)).join(", ")}.` : "The materials state no strengths, so the slice keeps no ply's stresses."], { topic: "plystress" }, "repair-solve");
  const index = asked.component === "fibre" ? [0] : asked.component === "transverse" ? [1] : asked.component === "shear" ? [2] : asked.sense ? [0, 1] : null;
  const candidates = checked.flatMap((ply) => (index ?? [ply.mode ? MODE_STRESS[ply.mode]?.index ?? 0 : 0]).map((i) => ({ ply, i, value: ply.stress![i] })))
    .filter((c) => c.i === 2 || !asked.sense || (asked.sense === "tension" ? c.value > 0 : c.value < 0));
  const kept = "The slice keeps each ply's stresses where it is nearest its strength; a ply may hold a larger one elsewhere.";
  if (!candidates.length) return said("none", `No ${stressWords(asked)} in ${where} where kept`, [kept], { topic: "plystress" }, "repair-solve");
  // with no direction or sign named, the ply nearest its strength leads, as the page's own answer does
  const lead = index ? candidates.reduce((a, b) => (Math.abs(b.value) > Math.abs(a.value) ? b : a))
    : candidates.reduce((a, b) => ((b.ply.strength_ratio ?? Infinity) < (a.ply.strength_ratio ?? Infinity) ? b : a));
  const { ply, i, value } = lead, name = inSentence(ply.name).replace(/^the /, "");
  const words = i === 2 ? "in-plane shear" : `${value < 0 ? "compression" : "tension"} ${i === 0 ? "along" : "across"} the fibres`;
  const most = Math.max(...ply.stress!.map(Math.abs)), s = ply.stress!.map((v) => (Math.abs(v) < most * 1e-9 ? 0 : v)); // the solver's residue reads 0
  const answer = said("result", `${shown(Math.abs(value))} ${stress} ${words}, ${name}`, [
    `${ply.r !== null ? `${capital(`${shown(ply.r)} ${length} from the middle`)}, ` : ""}${ply.r !== null ? "the" : "The"} ${index ? "largest" : "stress nearest a strength"} of ${where}, under ${shown(slice.load)} ${force} in the solved slice.`,
    `Its three stresses: ${shown(s[0])} along the fibres, ${shown(s[1])} across them and ${shown(s[2])} in-plane shear, in ${stress}; negative is compression.`,
    ...(ply.strength_ratio !== null ? [`Strength ratio ${shown(ply.strength_ratio)}.`] : []), kept,
  ], { topic: "plystress", value: Math.abs(value), ply: ply.name }, "repair-solve");
  const mark = plyMark(ply, `${shown(Math.abs(value))} ${stress}, ${name}`);
  return mark ? { ...answer, mark } : answer;
}

/** The adhesive's largest shear stress in the step a question names (amendment 7), by hand: a step's largest is at one of its ends. */
function stepShear(asked: number, held: RepairHeld, report: RepairReport): RepairSaid {
  const lap = report.lap, answer = lap.answer!, stress = unitText(report.units.stress), force = unitText(report.units.force);
  const count = Number(valueAt(held.repair, "steps.count")), step = asked === -1 ? count : asked;
  const at = lap.steps.findIndex((s) => s.name === `Ledge of step ${step}` || (step === count && /^(?:Floor|The whole patch)$/.test(s.name)));
  if (at < 0) return said("none", `There is no step ${step}`, [`The repair has ${numbered(count, "step", "steps")}, counted from the outside in.`], {}, "repair-damage");
  const [outer, inner] = answer.shear_at_ends[at].map(Math.abs), value = Math.max(outer, inner);
  const peak = Math.abs(answer.peak_shear.value);
  return said("result", `${shown(value)} ${stress} by hand, in step ${step}`, [
    `At the ${outer >= inner ? "outer" : "inner"} end of ${inSentence(lap.steps[at].name)}: the largest shear stress in that step's adhesive under ${shown(lap.load!)} ${force}.`,
    `The largest of the whole bond is ${shown(peak)} ${stress}, ${peakPlace(report)}.`,
  ], { step, shear: value, peak_shear: peak }, "repair-solve");
}

/** "Whats the largest stress in the plies" (ADR-0136 amendment): the stress of the ply nearest its strength in the solved slice, as the
 * slice keeps it (each ply's stresses where it is nearest its strength), with its three stresses, its strength ratio and the load it
 * reaches its strength at, marked on the 3D repair. Null without a solved slice. Every number is the slice's. */
function plyStressAnswer(slice: SliceReport | null, asked?: AskedStress, of?: "patch" | "cover" | "parent"): RepairSaid | null {
  if (!slice) return null;
  if (asked || of) return namedPlyStress(slice, asked ?? { component: null, sense: null, plies: null, angles: null }, of);
  const stress = unitText(slice.units.stress), force = unitText(slice.units.force), length = unitText(slice.units.length);
  const first = slice.first_ply;
  const ply = first ?? null, mode = ply?.mode ? MODE_STRESS[ply.mode] : undefined;
  if (!ply || !ply.stress || !mode) return said("none", "No ply is checked", ["The materials state no strengths, so the slice keeps no ply's stresses."], {}, "repair-solve");
  const value = Math.abs(ply.stress[mode.index]);
  const name = inSentence(ply.name).replace(/^the /, "");
  const lines = [
    `${ply.r !== null ? `${capital(`${shown(ply.r)} ${length} from the middle`)}, the` : "The"} stress nearest a strength of any ply, under ${shown(slice.load)} ${force} in the solved slice.`,
    `Its three stresses: ${shown(ply.stress[0])} along the fibres, ${shown(ply.stress[1])} across them and ${shown(ply.stress[2])} in-plane shear, in ${stress}; negative is compression.`,
    `${ply.strength_ratio !== null ? `Strength ratio ${shown(ply.strength_ratio)}: it` : "It"} reaches its strength at ${shown(ply.load)} ${force}.`,
    "The slice keeps each ply's stresses where it is nearest its strength; the adhesive's shear is asked as the bondline's stress.",
  ];
  const answer = said("result", `${shown(value)} ${stress} ${mode.words}, ${name}`, lines, { topic: "plystress", value, ply: ply.name }, "repair-solve");
  const mark = plyMark(ply, `${shown(value)} ${stress}, ${name}`);
  return mark ? { ...answer, mark } : answer;
}

/** A ply's damage as a noun, for "the worst ... is in ply 4". */
const DAMAGE_NOUN: Record<PliesReport["at_held"]["plies"][number]["crack"], string> = {
  fibre_tension: "break across the fibres", fibre_compression: "crushing along the fibres", matrix: "crack along the fibres",
  weft_tension: "break across the weft", weft_compression: "crushing along the weft", shear: "crack in shear",
  shear_yield: "yielding in shear", shear_softening: "softening in shear",
};

/** What a ply does first, by the run's first softening (a woven ply's weft and its crack in shear, ADR-0197; its shear yielding, ADR-0203). */
const FIRST_GIVES = {
  fibre: "breaks across the fibres", matrix: "cracks along the fibres", weft: "breaks across the weft", shear: "cracks in shear",
  shear_yield: "yields in shear", shear_softening: "softens in shear",
} as const;

/** "Where does the repair fail first, and in which ply?" on a repair carried until it cannot hold the load (ADR-0136 amendment): what
 * softens first as the load grows in that run, the loads the plies first crack between, and the worst of each kind of ply damage at the
 * largest load held; beside it the elastic slice's first ply, which follows no damage. Marked at the ply that first cracks, else at the
 * worst-damaged ply. Every number is the run's or the slice's. */
function carriedFirst(plies: PliesReport, slice: SliceReport | null): RepairSaid {
  const force = unitText(plies.units.force), length = unitText(plies.units.length);
  const o = plies.onset;
  const cracked = o.crack && o.crack !== "bond" && o.crack !== "delamination" ? o.place ?? null : null;
  const own = plies.range ? " with its values as stated" : "", early = carriedData(plies).onset; // the ply that starts is the stated run's
  const heading = cracked ? `${capital(inSentence(plyName(cracked)))} ${FIRST_GIVES[o.crack as keyof typeof FIRST_GIVES]} first${own}, at ${shown(o.load)} ${force}`
    : o.crack === "delamination" ? `The patch plies first part from each other${own}, at ${shown(o.load)} ${force}`
    : `The bond softens first${own}, at ${shown(o.load)} ${force}`;
  const k = plies.levels.findIndex((l) => l.matrix_cracked > 0 || l.fibre_broken > 0);
  const worst = plies.at_held.plies;
  const lines = [
    "As the load grows, in the run carried until the slice cannot hold it.",
    ...(plies.range && early !== null && early < o.load ? [`Over the low and the high stated, the earliest it starts to soften is at ${shown(early)} ${force}.`] : []),
    ...(cracked ? [] : k < 0 ? ["No ply cracks before the largest load held."]
      : [`The plies first crack ${k === 0 ? `by ${shown(plies.levels[0].load)}` : `between ${shown(plies.levels[k - 1].load)} and ${shown(plies.levels[k].load)}`} ${force}; the run does not keep which ply cracks first.`]),
    ...(worst.length ? [`At the most it carries${own}, ${shown(plies.load.held)} ${force}, ${worst.map((row) => `the worst ${DAMAGE_NOUN[row.crack]} is in ${inSentence(plyName(row.worst))}, ${shown(row.worst.r)} ${length} from the middle`).join("; ")}.${middleBreakWords(plies).replace(/^(?=.)/, " ")}`] : []),
    ...(slice?.first_ply ? [`The elastic slice, which follows no damage, has ${inSentence(slice.first_ply.name)} reach a strength first, at ${shown(slice.first_ply.load)} ${force}.`] : []),
    CARRIES_IS_NOT_THE_STRENGTH,
  ];
  const most = worst.reduce<(typeof worst)[number] | null>((a, b) => (!a || b.elements > a.elements ? b : a), null);
  const place = cracked ?? most?.worst ?? null;
  const mark = place ? plyMark(place, cracked ? `First crack: ${plyName(place)}, ${shown(o.load)} ${force}` : `Worst crack at ${shown(plies.load.held)} ${force}: ${plyName(place)}`) : null;
  const answer = said("result", heading, lines, { topic: "ply", onset: o.load, held: carriedData(plies).held }, "repair-solve");
  return mark ? { ...answer, mark } : answer;
}

/** The working of the repair as the page holds it (ADR-0160): its limits from the report, the solved slice when it is the repair's as it stands. */
export function workingOf(held: RepairHeld): ShownWorking | null {
  if (!held.report) return null;
  const strength = (path: string) => { const v = valueAt(held.repair, path); return typeof v === "number" ? v : null; };
  return repairWorking({ report: held.report, slice: held.slice, shearStrength: strength("adhesive.shear_strength"), peelStrength: strength("adhesive.peel_strength"),
    runs: { bond: !!held.bond, plies: !!held.plies } });
}

/** The answers whose number the working shows: the analysis, the elastic limit, the largest shear and peel, the first ply and what comes first. */
const WORKED: ReadonlySet<RepairTopic> = new Set(["analysis", "limit", "elastic", "verdict", "shear", "peel", "ply", "first"]);
function withWorking(ask: RepairAsk, answer: RepairSaid, held: RepairHeld): RepairSaid {
  if (ask.route !== "repair-result" || !WORKED.has(ask.topic) || answer.kind === "none" || answer.working) return answer;
  const working = workingOf(held);
  return working ? { ...answer, working } : answer;
}

/** What an answer worked with the library's typical values says of them (ADR-0240): whose they are, that they are typical, and where they are published. */
export function typicalLine(report: RepairReport): string | null {
  const from = report.from_library ?? [];
  if (!from.length) return null;
  const each = from.map((f) => `${f.name} for ${f.of}${f.values.length ? `, ${f.values.map((v) => `${v.is} ${shown(v.value)} ${v.unit}`).join(", ")}` : ""} (${f.citation}, p. ${f.page})`);
  return `${TYPICAL}${each.join("; ")}.`;
}

function withTypical(ask: RepairAsk, answer: RepairSaid, report: RepairReport): RepairSaid {
  const line = ask.route === "repair-result" && WORKED.has(ask.topic) && answer.kind !== "none" ? typicalLine(report) : null;
  return line ? { ...answer, lines: [...answer.lines, line] } : answer;
}

const sentenceOf = (text: string): string => (/[.!?]$/.test(text.trim()) ? text.trim() : `${text.trim()}.`);

/** A part picked on the 3D repair that the chat is about until it is cleared (results plan, slice 5; ADR-0159): its key, its words as the
 * model gives them (`partWords` in `lib/repair-model.ts`) and the part itself. */
export type RepairSubject = { key: string; title: string; lines: string[]; part: RepairPart };

/** A part's words with the line on the factor of safety under them, once, where they give the load at which it reaches a strength (amendment 14). */
export function partSaid<P extends { lines: string[] }>(part: P, factor?: FactorSaid): P {
  const lines = part.lines.filter((line) => !saysFactor(line));
  return lines.some((line) => /\breaches a strength\b.* at -?\d/.test(line)) ? { ...part, lines: withFactorLine(lines, factor === undefined ? null : factorLine(factor)) } : part;
}
/** The chat's answer about the part picked: its title and its own values, as the model's words give them. */
export function subjectAnswer(subject: RepairSubject, factor?: FactorSaid, held?: RepairHeld, level?: LevelSaid): RepairSaid {
  const own = said("part", subject.title, partSaid(subject, factor).lines, { part: subject.key });
  if (!held || !level) return own;
  const ask: RepairAsk = { route: "repair-reference", topic: null, level }; // its values are of the load solved, which it says where another is named (amendment 15)
  return atLevel(ask, own, held, levelOf(ask, held));
}

/** The repair's own number on what a question of why or how names, to stand beside the pages' words. */
function whyFacts(topic: RepairTopic, held: RepairHeld): string[] {
  if (topic === "bond") {
    const bond = held.bond ?? null, force = bond ? unitText(bond.units.force) : "";
    return bond?.let_go ? [`Here: the bond first softens at ${shown(bond.onset.load)} ${force} and lets go at ${shown(bond.let_go.load)} ${force} in this model.`] : [];
  }
  if (topic === "carries") {
    const plies = held.plies ?? null;
    return plies ? [`Here, with the plies damaging: ${cardAlone(pliesWords(plies).card)}`] : [];
  }
  const report = held.report;
  const answer = report?.lap.answer;
  if (!report || !answer) return [];
  const stress = unitText(report.units.stress), force = unitText(report.units.force);
  if (topic === "shear") return [`Here: ${shown(Math.abs(answer.peak_shear.value))} ${stress} by hand, ${peakPlace(report)}.`];
  if (topic === "limit" || topic === "verdict" || topic === "elastic") return answer.elastic_limit_load === undefined ? [] : [`Here: the adhesive reaches its elastic limit at ${shown(answer.elastic_limit_load)} ${force} by hand.`];
  if (topic === "peel") return held.slice ? [`Here: ${shown(held.slice.bond.peak_peel.value)} ${stress} in the solved slice (${inSentence(held.slice.bond.peak_peel.part)}).`] : [];
  if (topic === "first") return held.slice?.first ? [`Here: ${FIRST_WORDS[held.slice.first.what]} first, at ${shown(held.slice.first.load)} ${force}, in the solved slice.${notChecked(held.slice)}`] : [];
  return [];
}

export const REPAIR_EXAMPLES = "Ask “what is the largest shear?”, “add a step”, “make each step 0.5 in”, “when does the bond let go?” or “sweep the step length for the smallest repair that stays elastic at 230 N/mm”.";

/** The answers that judge or lead with a load the repair reaches: while a factor named is not read, the page asks for it instead. */
const LOADS: ReadonlySet<RepairTopic> = new Set(["limit", "elastic", "verdict", "first", "bond", "carries", "analysis", "ply"]);
/** The answers that give a load the repair reaches: each says which factor of safety is counted, or that none is (amendment 14). */
const REACHES: ReadonlySet<RepairTopic> = new Set(["limit", "elastic", "verdict", "first", "bond", "carries", "analysis", "ply", "peel", "working"]);
function withFactor(ask: RepairAsk, answer: RepairSaid, held: RepairHeld): RepairSaid {
  if (ask.route !== "repair-result" && ask.route !== "repair-reference") return answer;
  const text = [answer.heading, ...answer.lines], load = text.some((line) => /\bat -?\d/.test(line) || (ask.route === "repair-reference" && /\d (?:k?N|lbf|kips?)\/(?:mm|m|in)\b/.test(line)));
  const gives = ask.route === "repair-reference" || answer.kind === "none" || ask.topic === "peel" ? load && ask.topic !== null && REACHES.has(ask.topic) : REACHES.has(ask.topic);
  const stated = ask.safety !== undefined && answer.kind !== "none" && ask.route === "repair-result";
  const stress = ask.route === "repair-result" && ask.topic === "shear" && answer.kind === "result"; // a stress at the load stated is held against a strength too
  if (!gives && !stated && !stress) return answer;
  if (ask.safety === undefined) return { ...answer, lines: withFactorLine(answer.lines, null) };
  // nor is a load asked for judged, of whatever it is asked: "does the peel reach its strength at 600 N/mm"
  if (recordOf(ask.safety).unread && (typeof answer.data.judged === "string" || (gives && ask.route === "repair-result" && LOADS.has(ask.topic)))) return said("ask", WHICH_FACTOR, whichFactor(ask.safety), { factor: null });
  const judged = typeof answer.data.judged === "string" && recordOf(ask.safety).counts !== undefined ? answer.data.judged : null;
  if (judged) { // a warning of the load carried stays first
    const warned = answer.data.doubt ? answer.lines.slice(0, 1) : [];
    return { ...answer, lines: [...warned, ...withFactorLine(answer.lines.slice(warned.length), factorLine(ask.safety, judged))] };
  }
  const counted = countedAnswer(ask, answer, held);
  if (counted) return { ...answer, heading: counted.heading, lines: withFactorLine([...(counted.reached ? [counted.reached] : []), ...answer.lines], counted.line), ...(counted.reached ? { data: { ...answer.data, counted: true } } : {}) };
  const topic = ask.route === "repair-result" ? ask.topic : null;
  return { ...answer, lines: withFactorLine(answer.lines, factorLine(ask.safety, null, topic && ["stated", "size", "steps", "layup"].includes(topic) ? "stated" : topic && !REACHES.has(topic) ? "stress" : undefined)) };
}

/** What the chat says to a message as read, from what the page holds. A change and a sweep are then worked by the API. */
const LOAD_AT = new RegExp(String.raw`(?:\b(?:at|with|of|to|by|under)\s+)?${LOAD_FIGURE}`, "gi");
/** Whether the page answers at the load a question names (amendments 14 and 15): judged there, or asking which load is meant with no Yes and no
 * No. Its load, a push, a multiple of the load, a change of it and what the page quotes as not read name no other case then: the question is
 * returned without them, with whether that load is the answer's own. Null where it is not so answered. */
function withoutItsLoad(ask: RepairAsk, at: RepairAt | null, held: RepairHeld): { text: string; atLoad: boolean } | null {
  if (ask.route !== "repair-result" || !ask.text || at?.stated) return null;
  // a value of a stress is of the load solved; only whether a limit or a strength is reached is judged at another
  const atLoad = AT_ANY_LOAD.has(ask.topic) || ((ask.topic === "peel" || ask.topic === "shear") && YES_NO.test(ask.level?.question ?? ask.text) && !/^\W*(?:what|where|how|which|when|why)\b/i.test(ask.text) && !quantitiesIn(ask.text).some((q) => q.dimension === "pressure"));
  // "at twice the load", "with 40 N/mm less": the load it comes to is named, and no number is given for it
  if (!atLoad && !ask.made && at?.plain != null && (at.times !== 1 || at.sum !== undefined)) return { text: `${withoutLoadAsked(ask.text, []).replace(LOAD_AT, "").replace(/[\s?.!]+$/, "")} at a load of ${shown(at.plain)} ${unitText(held.report!.units.force)}?`, atLoad };
  if (!atLoad && !at?.problem && !ask.unread) return null;
  const quoted = [...`${at?.problem ?? ""} ${ask.unread ?? ""}`.matchAll(/“([^”]+)”/g)].map((m) => m[1]);
  return { text: withoutLoadAsked(ask.text, quoted, atLoad), atLoad };
}

export function repairAnswer(ask: RepairAsk, held: RepairHeld): RepairSaid {
  const ofResult = ask.route === "repair-result" || ask.route === "repair-reference";
  const at = levelOf(ask, held), put = putIn(ask, at, held); // the load or the multiple the question or the talk names (amendment 15)
  const answer = withFactor(put, atLevel(put, answerOf(put, held), held, at), held), waits = ask.route === "repair-result" || ask.route === "repair-reference" ? ask.waits ?? [] : [];
  // a question of another repair is not answered from the one worked; a sweep, a search and a change to try start from the steps as they stand.
  // Which factor is meant is asked first: nothing of a load is said there
  const bare = withoutItsLoad(put, at, held), asked = bare && put.route === "repair-result" ? { ...put, text: bare.text, unread: undefined } : put;
  const elsewhere = (held.report || ask.route !== "repair-result") && !(ofResult && answer.kind === "ask" && answer.data.factor === null) ? repairElsewhere(asked, ofResult ? held.repair : held.steps ?? held.repair, bare?.atLoad) : null;
  // which load is meant is asked in its place, where the question's other case is a load that may be one of two (amendment 17)
  if (elsewhere && ofResult && at?.problem) elsewhere.lines = elsewhere.lines.map((line) => (line.startsWith("The question names another case,") ? at.problem! : line));
  if (elsewhere) return ofResult && held.steps ? { ...elsewhere, lines: [...elsewhere.lines.filter((line) => !line.startsWith("To find out")), STEPS_NOT_WORKED] } : elsewhere;
  // a run asked for here is of the steps as they stand, and its numbers are read from the run the page keeps: the page says there what it was solved for
  const read = ask.route === "repair-result" || (ask.route === "repair-reference" && answer.lines.length > 0), solvedFor = read && answer.kind !== "none" && answer.kind !== "ask" ? repairSolvedFor(held.repair) : null;
  const judges = /\b(?:elastic|Yes|No)\b/.test(answer.heading) || at !== null, energies = judges && !(ask.route === "repair-result" && ask.topic === "stated") ? energiesTold(ask) : null; // a figure left out of the load is said, never silent (amendment 18)
  const passed = judges || /\b(?:lets?\s+go|carr(?:y|ies)|holds?|fails?|breaks?|limit|reached)\b/i.test(answer.heading) ? loadsLeftOut(ask, held, at, answer.lines) : null;
  const lines = [...(solvedFor && held.steps ? [STEPS_NOT_WORKED] : []), ...answer.lines, ...(passed ? [passed] : []), ...(energies ? [energies] : []), ...(waits.length ? [notMade(waits)] : [])];
  return { ...answer, lines, ...(solvedFor ? { solvedFor } : {}) };
}
/** The line on a change a message holds beside its question: it is not made, in the person's words. */
export const NOT_MADE = "Not made yet: ";
const notMade = (waits: readonly string[]): string => `${NOT_MADE}${waits.map((w) => `“${w}”`).join("; ")}. Send ${waits.length > 1 ? "each" : "it"} as its own message.`;
/** Said of an answer read from a repair the steps no longer state (ADR-0136 amendment 13). */
export const STEPS_NOT_WORKED = "The steps have changed since, and the repair they state now is not worked: this is for the repair before that change.";

function answerOf(ask: RepairAsk, held: RepairHeld): RepairSaid {
  switch (ask.route) {
    case "repair-change":
      if (!ask.change) return said(ask.asks ? "ask" : "refused", ask.asks ? "One question" : "Not a change the chat makes", [ask.problem ?? ""], {}, ask.panel);
      return said("preview", "Preview of a change", [changeLine(ask.change)], { change: ask.change });
    case "repair-sweep":
      if (!ask.sweep && ask.problem === SWEEP_FACTOR) return said("ask", WHICH_FACTOR, [SWEEP_FACTOR.slice(WHICH_FACTOR.length + 1)], { factor: null });
      if (!ask.sweep) return said(ask.asks ? "ask" : "refused", ask.asks ? "One question" : "Not a sweep the chat runs", [ask.problem ?? ""]);
      return said("sweep", `Sweep of ${QUANTITY_WORDS[ask.sweep.quantity]}`, [sweepLine(ask.sweep, ask.assumed)], { sweep: ask.sweep, assumed: !!ask.assumed });
    case "repair-command":
      if (ask.command === "solve") {
        return held.needs.length
          ? said("none", "The slice cannot be solved yet", [`It still needs ${held.needs.map((n) => n.words).join("; ")}.`], { command: "solve" }, "repair-solve")
          : said("solve", "Solving the slice", ["It takes a few seconds. The drawings and the Solve step show it too."], { command: "solve" }, "repair-solve");
      }
      if (ask.command === "bond") {
        const needs = held.bondNeeds ?? null;
        if (needs === null) return said("none", "The bond cannot be followed here", ["This page works the bondline by hand and as a solved slice."], { command: "bond" }, "repair-solve");
        return needs.length
          ? said("none", "The bond cannot be followed yet", [`It still needs ${needs.map((n) => n.words).join("; ")}.`], { command: "bond" }, bondPanel(needs))
          : said("bond", "Following the bond until it lets go", ["About ten seconds. Details and the Solve step show it too."], { command: "bond" }, "repair-solve");
      }
      if (ask.command === "plies") {
        const needs = held.pliesNeeds ?? null;
        if (needs === null) return said("none", "The repair cannot be carried to that load here", ["This page works the bondline by hand and as a solved slice."], { command: "plies" }, "repair-solve");
        if (held.pliesRunning) return said("none", "The repair is being carried already", [held.pliesRunning, "The Solve step shows it when it is done."], { command: "plies" }, "repair-solve");
        return needs.length
          ? said("none", "The repair cannot be carried yet", [pliesNeedsWords(needs)], { command: "plies" }, pliesPanel(needs))
          : said("plies", "Carrying the repair until it cannot hold the load", ["A few minutes, nine at most; it goes on if you leave the page. Details and the Solve step show it when it is done."],
            { command: "plies" }, "repair-solve");
      }
      if (ask.command === "undo") return said("undo", "Undo", [], { command: "undo" });
      return ask.command === "report"
        ? said("said", "The report opens from Report and shape", ["It lays this repair out for paper: print it, or save it as a PDF from there."], { command: "report" }, "repair-report", "report")
        : said("said", "The STEP file is built in Report and shape", ["Every ply and the adhesive as a named solid, in millimetres."], { command: "shape" }, "repair-report");
    case "repair-reference":
      return said("reference", "Answered from our reference pages", ask.topic ? whyFacts(ask.topic, held) : [], { topic: ask.topic });
    case "repair-unread": // a factor said alone and not read answers no question before it, so the reply only settles it
      if (recordOf(ask.safety).unread) return said("ask", WHICH_FACTOR, whichFactor(ask.safety), { factor: null, questions: [] });
      return ask.states?.length ? setupAnswer(ask.states) : said("redirect", "Not a message I can read yet", [REPAIR_EXAMPLES]);
    case "repair-search": // the page asks the API, which searches within its bounds (ADR-0209); these are its first words
      return held.report ? said("search", "Searching for better repairs…", [])
        : said("search", "No result to search from yet", ["A search starts from the repair's result: fill in the steps until the repair is worked, then ask again."]);
    case "repair-suggest": // the page asks the API, which works each change on a copy (ADR-0165 amendment 1); these are its first words
      return held.report ? said("suggestion", "Finding one change to try…", [])
        : said("suggestion", "No result to suggest from yet", ["A change is suggested from the repair's result: fill in the steps until the repair is worked, then ask again."]);
    case "repair-plan":
      return said("plan", "A plan to approve", ["Nothing changes until you approve it."]);
    default:
      if (!held.report) return said("none", "The repair is being worked", ["Ask again once its answer is shown."]);
      return withWorking(ask, withTypical(ask, resultAnswer(ask, held, held.report), held.report), held);
  }
}

// ---------------------------------------------------------------------------------------------------- what the API answers

/** What a change is judged by (`summary` of the engine's `repair/changes.py`), in the report's units. */
export type RepairSummary = {
  kind: RepairKind; steps: number; plies_per_step: number; plies_removed: number; plies_left: number; patch_plies: number; patch_diameter: number;
  repair_diameter: number; load: number | null; peak_shear: { value: number; name: string; end: "start" | "end" } | null; elastic_limit_load: number | null;
};
/** A change previewed (`POST /v1/repairs/changes`): the engine's sentence, the repair file it gives and both summaries. */
export type RepairChangePreview = {
  run_id: string | null; engine_version: string; change: Record<string, unknown>; words: string; repair: RepairDescription;
  /** null where nothing of the repair was stated before (amendment 10) */
  before: RepairSummary | null; after: RepairSummary; units: RepairReport["units"];
};
export type SweepRow = {
  value: number; current: boolean; refused: string | null; repair_diameter?: number; steps?: number; plies_per_step?: number;
  peak_shear?: { value: number; name: string; end: "start" | "end" } | null; elastic_limit_load?: number | null; allows?: number; elastic: boolean | null;
};
/** What a solved slice says of a sweep's pick (`pick_check` of the engine's `repair/sweeps.py`), or why it was not solved. */
export type SweepCheck = { state: "solved" | "needs" | "refused" | "failed"; holds: boolean | null; close?: boolean; words: string[] };
/** A sweep's answer (`POST /v1/repairs/sweeps`): the engine's rows, pick and sentences, and the pick's check. */
export type RepairSweepAnswer = {
  run_id: string | null; engine_version: string; sweep: Record<string, unknown>; quantity: { name: SweepQuantity; words: string; unit: string };
  units: RepairReport["units"]; load: number | null; target: number | null; rows: SweepRow[]; pick: number | null; picked: RepairDescription | null;
  flat_from: { value: number; elastic_limit_load: number; every_row: boolean } | null; most: { value: number; elastic_limit_load: number } | null;
  words: string[]; answer: string[]; cautions: string[]; check: SweepCheck | null;
};

/** A row of the preview's table: a quantity as it is and as changed; `better` says which way it moved (null: unchanged or no way). */
export type PreviewRow = { label: string; before: string; after: string; better: boolean | null };

const placeOf = (peak: RepairSummary["peak_shear"]): string => (peak ? `${peak.end === "start" ? "outer" : "inner"} end of ${inSentence(peak.name)}` : "–");

function moved(before: number | null | undefined, after: number | null | undefined, good: 1 | -1): boolean | null {
  // a value that prints the same before and after has not moved, as far as the page says: no mark on two equal numbers
  if (before === null || before === undefined || after === null || after === undefined || shown(before) === shown(after)) return null;
  return (after - before) * good > 0;
}

/** The preview's table: the steps, the repair's width, the largest bondline shear and where, and the load at the adhesive's elastic
 * limit, as it is and as changed, each as the engine gave it. A lower shear and a higher limit load are marked as the better way; the
 * width is not judged. */
export function previewRows(p: RepairChangePreview): PreviewRow[] {
  const u = p.units, a = p.before, b = p.after;
  const steps = (s: RepairSummary | null) => (s ? `${s.steps} of ${numbered(s.plies_per_step, "ply", "plies")}` : "–");
  const rows: PreviewRow[] = [
    { label: "Steps", before: steps(a), after: steps(b), better: null },
    { label: `Repair width (${unitText(u.length)})`, before: shown(a?.repair_diameter), after: shown(b.repair_diameter), better: null },
  ];
  if ((a?.load ?? null) !== null || b.load !== null) rows.push({ label: `Load (${unitText(u.force)})`, before: shown(a?.load), after: shown(b.load), better: null });
  if (a?.peak_shear || b.peak_shear) {
    rows.push({ label: `Largest shear (${unitText(u.stress)})`, before: shown(a?.peak_shear?.value), after: shown(b.peak_shear?.value), better: moved(a?.peak_shear?.value, b.peak_shear?.value, -1) });
  }
  if ((a?.elastic_limit_load ?? null) !== null || b.elastic_limit_load !== null) {
    rows.push({ label: `Elastic limit load (${unitText(u.force)})`, before: shown(a?.elastic_limit_load), after: shown(b.elastic_limit_load), better: moved(a?.elastic_limit_load, b.elastic_limit_load, 1) });
  }
  return rows;
}

/** Where the largest shear is, as it is and as changed, in a sentence under the preview's table: a place is words, not a number, and
 * two of them side by side are wider than the chat. */
export function previewPlace(p: RepairChangePreview): string | null {
  const a = p.before?.peak_shear, b = p.after.peak_shear;
  if (!b) return null;
  if (!a) return `The largest shear is at the ${placeOf(b)}.`;
  return placeOf(a) === placeOf(b) ? `The largest shear stays at the ${placeOf(b)}.` : `The largest shear moves from the ${placeOf(a)} to the ${placeOf(b)}.`;
}

/** A swept quantity as a column's head and an answer's first words. */
const SWEPT: Record<SweepQuantity, string> = { step_length: "Step length", bondline: "Bondline thickness", cover_overlap: "Cover overlap", patch_overlap: "Patch overlap", steps: "Steps" };

/** A sweep's table as the page lists it: a row for every value, with the pick and the repair as it stands marked. */
export type SweepTable = { head: string[]; rows: { cells: string[]; refused: string | null; pick: boolean; current: boolean; elastic: boolean | null }[] };

/** The factor of safety a sweep counts, in the engine: null where it was given none. */
export const sweepFactor = (a: RepairSweepAnswer): number | null => (typeof a.sweep.factor === "number" ? a.sweep.factor : null);

export function sweepTable(a: RepairSweepAnswer): SweepTable {
  const u = a.units, steps = a.quantity.name === "steps";
  const head = [steps ? "Steps" : `${SWEPT[a.quantity.name]} (${unitText(a.quantity.unit)})`, `Width (${unitText(u.length)})`,
    `Largest shear (${unitText(u.stress)})`, `Elastic limit load (${unitText(u.force)})`];
  const factor = sweepFactor(a);
  if (factor !== null) head.push(`Allowed at a factor of ${shown(factor)} (${unitText(u.force)})`);
  if (a.target !== null) head.push(`Elastic at ${shown(a.target)} ${unitText(u.force)}`);
  const rows = a.rows.map((row, i) => {
    const value = steps && row.steps !== undefined ? `${row.steps} of ${numbered(row.plies_per_step ?? 1, "ply", "plies")}` : shown(row.value);
    const cells = row.refused !== null ? [value] : [value, shown(row.repair_diameter), shown(row.peak_shear?.value), shown(row.elastic_limit_load),
      ...(factor !== null ? [shown(row.allows)] : []), ...(a.target !== null ? [row.elastic === null ? "–" : row.elastic ? "Yes" : "No"] : [])];
    return { cells, refused: row.refused, pick: a.pick === i, current: row.current, elastic: row.elastic };
  });
  return { head, rows };
}

/** A sweep's answer as a heading: the pick, that there is none, or what was swept. */
export function sweepHeading(a: RepairSweepAnswer): string {
  const force = unitText(a.units.force);
  if (a.target === null) return `${a.rows.filter((row) => row.refused === null).length} values of ${a.quantity.words} worked by hand`;
  if (a.pick === null) return `None of these stays elastic at ${shown(a.target)} ${force}`;
  const row = a.rows[a.pick];
  const value = a.quantity.name === "steps" ? `${numbered(row.steps ?? row.value, "step", "steps")} of ${numbered(row.plies_per_step ?? 1, "ply", "plies")}`
    : `${SWEPT[a.quantity.name]} ${shown(row.value)} ${unitText(a.quantity.unit)}`;
  // The pick is the hand calculation's. Where its solved slice does not hold it, or is too close to say, the heading says so.
  if (a.check?.holds === false) return `${value} by hand; the slice says no`;
  if (a.check?.close) return `${value} by hand; too close in the slice`;
  return `${value}: still elastic at ${shown(a.target)} ${force}`;
}
