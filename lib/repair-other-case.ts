/** The case a question of a repair names that is not the repair on the page ("what is the elastic limit with a bondline of 0.3 mm?"): the
 * reader every page shares (`lib/named-case.ts`, ADR-0099 amendment 18), given what this repair was worked with, and the line that says
 * under every answer which repair that was (`lib/solved-for.ts`, amendment 19). ADR-0136 amendment 13. Pure. */
import { parseLayup } from "./studio-chat";
import { LENGTH_MM, listed, namedCase, type HeldSize, type OtherCase } from "./named-case";
import { solvedForLine } from "./solved-for";
import { kindOf, layupText, REPAIR_MATERIALS, REPAIR_UNIT_LABELS, shown, stepLengths, unitsOf, valueAt, type RepairDescription } from "./repair";

const LBF_IN = 4.4482216152605 / 25.4, PSI = 6.894757293168361e-3;
const LENGTHS: Record<string, number> = { ...LENGTH_MM, millimeter: 1, millimetre: 1, centimeters: 10, centimetres: 10, mil: 0.0254, mils: 0.0254, thou: 0.0254, "µm": 1e-3, um: 1e-3, micron: 1e-3, microns: 1e-3 };
const LOADS: Record<string, number> = { "n/mm": 1, "n/m": 1e-3, "kn/m": 1, "kn/mm": 1e3, "lb/in": LBF_IN, "lbf/in": LBF_IN, "lbs/in": LBF_IN, pli: LBF_IN, "kip/in": LBF_IN * 1e3, "kips/in": LBF_IN * 1e3 };
const STRESSES: Record<string, number> = { mpa: 1, "n/mm2": 1, "n/mm²": 1, gpa: 1e3, kpa: 1e-3, psi: PSI, ksi: PSI * 1e3, msi: PSI * 1e6 };
const ENERGIES: Record<string, number> = { "kj/m2": 1, "kj/m²": 1, "j/m2": 1e-3, "j/m²": 1e-3, "n/mm": 1, "n/m": 1e-3, "lb/in": LBF_IN, "lbf/in": LBF_IN };

/** The phrases with a number that name no case of a repair: a place, a rule, a number the answer is compared with or said back. */
const PLAIN = [
  /\b(?:get|got|find|found|come\s+to|came\s+to|arrive\s+at|read|reads|say|says|behind|derive|show)\s+(?:the\s+|that\s+|a\s+)?[-+−]?\d[\d.,]*\s*(?:n\/mm|mpa|mm)?/gi,
  /\d[\d.]*\s*(?:mm|cm|in|inch(?:es)?)\s+(?:(?:away|out|along|in)\s+)?(?:from|off|past)\b/gi,
  /\b(?:step|ledge|ply|astm|d|mode)\s*(?:no\.?\s*|number\s+|#\s*)?\d+\b(?!\s*(?:mm|cm|in\b|%|°))/gi,
  /\b(?:above|over|more\s+than|greater\s+than|higher\s+than|exceed\w*|below|less\s+than|lower\s+than|at\s+least|at\s+most|reach(?:es)?)\s+[-+−]?\d[\d.,]*\s*(?:mm|in|[kmg]?pa|[km]si|%|k?n\/m{1,2}|lbf?\/in)?(?![\w/])/gi,
  /\bwith\s+(?:an?\s+)?(?:finer|coarser|finite|fe\b|followed)[\w\s]*\b(?:mesh|model|element|solve|bond)\b/gi,
];
/** A load named, or a multiple of one, where the answer is a load itself or compares the one named. */
const LEVELS = [
  /\b(?:if\s+)?(?:the\s+)?(?:applied\s+|stated\s+)?loads?\s+(?:(?:is|was|were|are)\s+)?(?:doubled|tripled|halved)\b/gi,
  /(?:\b\d[\d.]*\s*(?:times|x|×)|\b(?:one|two|three|four|five)\s+times|\b(?:twice|half|double|triple|one\s+and\s+a\s+half\s+times))\s+(?:the\s+|that\s+|its\s+|my\s+|this\s+)?(?:(?:applied|stated|limit|proof|ultimate|design)\s+)?loads?\b/gi,
  /\b(?:with\s+)?(?:an?\s+)?(?:safety\s+factor|factor\s+of\s+safety)\s*(?:of|=)?\s*\d[\d.]*/gi,
  /(?<![\w.])\d[\d.,]*\s*(?:k?n(?:\/m{1,2})?|lbf?s?(?:\/in(?:ch)?)?|kips?(?:\/in)?|pli)(?![\w/])/gi,
  /\b(?:at|carry|take|hold|under|for)\s+\d[\d.,]*(?=\s*[?.!]*\s*$)/gi,
];
/** A way the repair gives, which a question of its strength may name: no other repair, and the answer says what is not followed. */
const GIVES = /\b(?:if|when|once|after)\s+(?:(?:the|its|a|any|some|of)\s+)*(?:patch(?:'s)?\s+|laminate(?:'s)?\s+)?(?:pl(?:y|ies)|layers?|bond(?:line)?|adhesive|glue|patch)\s+(?:(?:starts?|begins?)\s+to\s+)?(?:splits?|parts?|separates?|delaminates?|cracks?|fails?|lets?\s+go|comes?\s+(?:off|apart|loose))\b(?:\s+from\s+each\s+other)?/gi;
/** A count of steps with the size of each ("3 steps of 20 mm", "3 steps of 1 ply and 20 mm"): two or three sizes of the repair, read one by one. */
const STEPS_OF = /(\b[\w]+\s+(?:steps|ledges))\s+of\s+(?:([\w]+\s+pl(?:y|ies))\s*(?:and|,|by|x|×)\s*)?(\d[\d.]*\s*(?:mm|cm|in(?:ch(?:es)?)?))(?![\w/])/gi;
const AIR = /\b(?:hot|cold|wet|humid(?:ity)?|moist(?:ure)?|soaked|cryogenic|frozen|freezing|aged)\b(?!\s*(?:spot|zone))|\b(?:elevated|service|sub-?zero|different)\s+temperatures?\b/i;
const ALIKE = /\ball\s+(?:the\s+)?(?:pl(?:ies|y)\s+)?(?:(?:at|are)\s+)?(?:zeros?|0s|nineties|90s|45s|forty-?fives)\b/i;

const materialOf = (repair: RepairDescription, table: "parent" | "patch" | "cover"): string | null => {
  const id = valueAt(repair, `${table}.library`), typed = valueAt(repair, `${table}.name`);
  return REPAIR_MATERIALS.find((m) => m.id === id)?.name ?? (typeof typed === "string" && typed ? typed : null);
};
const anglesOf = (repair: RepairDescription, table: "parent" | "patch" | "cover"): number[] => {
  const layup = valueAt(repair, `${table}.layup`);
  return Array.isArray(layup) && layup.every((a) => typeof a === "number") ? layup as number[] : [];
};
const at = (repair: RepairDescription, path: string): number | null => { const v = valueAt(repair, path); return typeof v === "number" ? v : null; };

/** How the words of a question are held against the repair: `compared` where its answer is a load itself, or compares the load named. */
export type RepairReading = { compared?: boolean; /** the question is whether the repair is strong enough, so it may name how a part of it gives */ strength?: boolean; /** the question asks for a compressive or a tensile stress, which the repair has as it is loaded */ sense?: boolean };

/** The case a question names that is not this repair, or null where it names none. */
export function repairOtherCase(text: string, repair: RepairDescription, { compared = false, strength = false, sense = false }: RepairReading = {}): OtherCase | null {
  const labels = REPAIR_UNIT_LABELS[unitsOf(repair)], load = at(repair, "applied.load");
  const size = (name: string, noun: string, after: string, values: (number | null)[], unit: string, table: Record<string, number>, more: Partial<HeldSize> = {}): HeldSize => {
    const has = values.filter((v): v is number => v !== null);
    return { name, noun, after, units: table, own: unit, now: has.map((v) => v * (table[unit.toLowerCase()] ?? 1)), ...(unit ? { bare: /^\D/ } : {}), words: has.length === 1 ? `${name} of ${shown(has[0])}${unit ? ` ${unit}` : ""}` : null, ...more };
  };
  const length = (name: string, noun: string, after: string, ...values: (number | null)[]) => size(name, noun, after, values, labels.length, LENGTHS);
  const lengths = stepLengths(repair), GLUE = String.raw`(?:bond|glue)\s*-?\s*(?:lines?|layer)`, HOLE = String.raw`(?:damaged?(?:\s+area)?|hole|(?:deepest\s+)?cut)`;
  const sizes: HeldSize[] = [
    size("plies in each step", String.raw`pl(?:y|ies)\s+(?:per|in\s+each|in\s+every|a)\s+(?:step|ledge)`, String.raw`pl(?:y|ies)\s+(?:per|in\s+each|in\s+every|a|to\s+a)\s+(?:step|ledge)`, [at(repair, "steps.plies") ?? 1], "", {}, { words: null }),
    // the count before the length, so "3 steps, 20 mm a step" gives its 3 to the count
    size("a step count", String.raw`number\s+of\s+(?:steps|ledges)|step\s+count`, String.raw`(?:steps?|ledges?)\b`, [at(repair, "steps.count")], "", {}),
    length("a step length", String.raw`(?:step|ledge)(?:'s)?\s+(?:lengths?|size|width)|length\s+of\s+(?:each\s+|the\s+|a\s+|every\s+)?(?:steps?|ledges?)|(?:each|every)\s+(?:step|ledge)|all\s+(?:the\s+)?(?:steps|ledges)|(?:steps|ledges)(?=\s+(?:of|are|is|were)\s+\d[\d.]*\s*(?:mm|cm|in))|overlap\s+(?:per|of\s+each|in\s+each)\s+step`,
      String.raw`(?:long\s+|wide\s+)?(?:steps?|ledges?|(?:a|per|each|every)\s+(?:step|ledge)|overlap\s+(?:per|of\s+each|in\s+each)\s+step)\b`, ...(Array.isArray(lengths) ? lengths : [lengths])),
    length("a bondline thickness", String.raw`(?:${GLUE}|adhesive(?:\s+(?:layer|film))?|film(?:\s+adhesive)?|glue)(?:'s)?(?:\s+thickness)?|thickness\s+of\s+the\s+(?:adhesive|bond\w*|glue)`, String.raw`(?:thick(?:ness)?\s+)?(?:of\s+)?(?:the\s+)?(?:${GLUE}|adhesive(?!'s|\s+(?:shear|peel|modulus|strength))|glue|film)\b`, at(repair, "adhesive.thickness")),
    length("a cut or hole diameter", String.raw`${HOLE}(?:'s)?(?:\s+(?:diameter|size|width))?|diameter(?:\s+of\s+the\s+${HOLE})?`, String.raw`(?:diameter\s+|round\s+|wide\s+|across\s+)?${HOLE}\b|(?:in\s+)?diameter`, at(repair, "damage.diameter")),
    length("an overlap", String.raw`(?:cover\s+|patch\s+)?overlap`, String.raw`(?:cover\s+|patch\s+)?overlap`, at(repair, "cover.overlap"), at(repair, "patch.overlap")),
    length("a panel width", String.raw`(?:panel|strip|specimen)(?:'s)?\s+width|width\s+of\s+the\s+(?:panel|strip|specimen)`, "wide", at(repair, "panel.width")),
    length("a panel length", String.raw`(?:panel|strip|specimen)(?:'s)?\s+length|length\s+of\s+the\s+(?:panel|strip|specimen)`, "long", at(repair, "panel.length")),
    length("a ply thickness", String.raw`ply\s+thickness|(?:plies|ply)(?=\s+(?:of|are|is)\s+\d[\d.]*\s*(?:mm|in|mil))`, String.raw`(?:thick\s+)?pl(?:y|ies)`, at(repair, "parent.ply_thickness"), at(repair, "patch.ply_thickness"), at(repair, "cover.ply_thickness")),
    size("an adhesive shear modulus", String.raw`(?:shear\s+)?modulus|\bG\b(?!\w)`, String.raw`(?:adhesive\s+)?(?:shear\s+)?modulus`, [at(repair, "adhesive.shear_modulus")], labels.stress, STRESSES),
    size("a fracture energy", String.raw`(?:fracture\s+)?(?:energy|toughness)(?:\s+(?:in|of|for)\s+(?:shear|peel|the\s+\w+))?|G\s?I{1,2}c`, String.raw`(?:fracture\s+)?(?:energy|toughness)`, [at(repair, "adhesive.peel_energy"), at(repair, "adhesive.shear_energy")], labels.energy, ENERGIES),
    size("a shear strength", String.raw`shear\s+strength`, String.raw`shear\s+strength`, [at(repair, "adhesive.shear_strength")], labels.stress, STRESSES),
    size("a peel strength", String.raw`peel\s+strength`, String.raw`peel\s+strength`, [at(repair, "adhesive.peel_strength")], labels.stress, STRESSES),
    ...(compared ? [] : [size("a load", String.raw`(?:applied\s+|stated\s+)?(?:load(?:ing)?|pull|tension)`, String.raw`(?:load|pull|tension)`, [load], labels.load, LOADS, { alone: true })]),
  ];
  const tables = ["parent", "patch", "cover"] as const, stacks = tables.map((t) => anglesOf(repair, t)).filter((a) => a.length);
  // the laminate a question names is held against the part it names, or against any the repair states where it names none
  const part = /\bpatch\b/i.test(text) && anglesOf(repair, "patch").length ? "patch" : /\bcover\b/i.test(text) ? "cover" : /\b(?:laminate|skin|panel|parent)\b/i.test(text) ? "parent" : null;
  const layups = part ? [anglesOf(repair, part)].filter((a) => a.length) : stacks;
  const angles = [...new Set(stacks.flat().map(Math.abs))], counts = [...new Set(stacks.map((s) => s.length))];
  const names = tables.map((t) => materialOf(repair, t)).filter((n): n is string => !!n), glue = valueAt(repair, "adhesive.name");
  const kind = kindOf(repair);
  return namedCase(text.replace(STEPS_OF, (_, steps: string, plies: string | undefined, each: string) => `${steps}, ${plies ? `${plies} a step, ` : ""}${each} a step`), {
    sizes, layups, layupWords: part && layups.length ? `the layup ${layupText(layups[0])}` : null,
    plies: (written) => { const stack = parseLayup(written); return stack && (stack.symmetric ? [...stack.plies, ...[...stack.plies].reverse()] : stack.plies); },
    material: () => null, materialWords: names.length && names.every((n) => n === names[0]) ? names[0] : null, loads: null, fails: false,
    also: (rest, put) => {
      const air = AIR.exec(rest);
      if (air) put(/temperature/i.test(air[0]) ? "another temperature" : "hot, cold or wet air", null, null);
      const run = ALIKE.exec(rest);
      if (run) put(`plies ${run[0].trim()}`, null, null);
      const push = /\b(?:in|under|with)\s+(?:a\s+)?compression\b|\bcompress(?:ed|ing)\b|\bcompressive\s+load|\bpush\w*\b|\bcrush\w*\b|(?<![\w\d.])[-−]\s*\d[\d.,]*\s*(?:k?n\/m|lbf?\/in|pli)/i.test(rest);
      if (push && !sense && load !== null && load > 0) put("a push", "a pull", null);
      if (/\bin\s+tension\b/i.test(rest) && load !== null && load < 0) put("a pull", "a push", null);
      if (kind === "flush" ? /\b(?:external|doubler)\b|\bpatch\s+(?:bonded\s+)?on\s+top\b/i.test(rest) : /\bflush\b|\bstepped\s+cut\b/i.test(rest)) put("the other kind of repair", kind === "flush" ? "a flush repair" : "a patch on top", null);
      if (/\bscarf(?:ed)?\b(?!\s+long)/i.test(rest)) put("a scarf", null, null);
    },
    strict: { materials: [...names, ...(typeof glue === "string" ? [glue] : []), ...(names.some((n) => /7781|glass/i.test(n)) ? ["glass"] : []), ...(names.some((n) => !/7781|glass/i.test(n)) ? ["carbon"] : [])],
      plain: [...PLAIN, ...(compared ? LEVELS : []), ...(strength ? [GIVES] : []), ...(angles.length ? [new RegExp(String.raw`(?<![\w.])[-+−±]?\s*(?:${angles.join("|")})\s*(?:°|deg(?:ree)?s?\b)?\s*-?\s*(?:plies|ply|layers?|direction|s\b)`, "gi")] : []),
        ...(counts.length ? [new RegExp(String.raw`(?<![\w.])(?:${counts.join("|")})[\s-]*(?:plies|ply|layers?)\b(?!\s+(?:per|in\s+each|a)\b)`, "gi")] : [])] },
  });
}

const num = (value: number | null, unit = ""): string | null => (value === null ? null : `${shown(value)}${unit ? ` ${unit}` : ""}`);

/** The repair a result was worked with, in one line of its own values: the kind, the cut, the steps, the bondline, the plies and the load. */
export function repairSolvedFor(repair: RepairDescription): string | null {
  const labels = REPAIR_UNIT_LABELS[unitsOf(repair)], unit = labels.length, lengths = stepLengths(repair), count = at(repair, "steps.count"), per = at(repair, "steps.plies");
  const each = Array.isArray(lengths) ? `${lengths.map((l) => shown(l)).join(", ")} ${unit}` : num(lengths, unit);
  const stack = (table: "parent" | "patch" | "cover") => { const layup = anglesOf(repair, table); return [layup.length ? layupText(layup) : null, materialOf(repair, table)].filter(Boolean).join(" "); };
  const laminate = stack("parent"), patch = stack("patch"), cover = stack("cover"), hole = num(at(repair, "damage.diameter"), unit), glue = num(at(repair, "adhesive.thickness"), unit), modulus = num(at(repair, "adhesive.shear_modulus"), labels.stress);
  const load = at(repair, "applied.load"), flush = kindOf(repair) === "flush";
  return solvedForLine([
    flush ? "a flush repair" : "a patch on top", hole && `${flush ? "deepest cut" : "hole"} ${hole}`,
    count !== null ? `${count} ${count === 1 ? "step" : "steps"}${per !== null && per > 1 ? ` of ${per} plies` : ""}${each ? ` ${Array.isArray(lengths) ? "of" : "each"} ${each}` : ""}` : null,
    laminate && `laminate ${laminate}`, patch && `patch ${patch}`, cover && `cover ${cover}`,
    glue && `bondline ${glue}`, modulus && `adhesive shear modulus ${modulus}`, load !== null ? `load ${shown(load)} ${labels.load}` : null,
  ]);
}

/** What the repair's chat says of a question of another case: which repair the result is for, and how to have the other one worked. */
export function repairOtherCaseLines(other: OtherCase, repair: RepairDescription): { heading: string; lines: string[] } {
  const named = other.named.filter((name) => name !== "another case"), heading = other.held.length === 1 ? `This result is for ${other.held[0]}` : "", line = repairSolvedFor(repair);
  return { heading: heading && heading.length <= 60 ? heading : "This result is for the repair as it was worked",
    lines: [named.length ? `Nothing here is worked for ${listed(named)}, so no number on the page answers that.` : "The question names another case, and no number on the page answers that.",
      ...(line ? [line.replace(/^Solved for/, "The repair worked")] : []), "To find out, ask for that change (“make each step 15 mm”) or make it in the steps, then ask again."] };
}
