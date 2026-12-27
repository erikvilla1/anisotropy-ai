/** The case a question of a repair names that is not the repair on the page ("what is the elastic limit with a bondline of 0.3 mm?"): the
 * reader every page shares (`lib/named-case.ts`, ADR-0099 amendment 18), given what this repair was worked with, and the line that says
 * under every answer which repair that was (`lib/solved-for.ts`, amendment 19). ADR-0136 amendment 13. Pure. */
import { parseLayup } from "./studio-chat";
import { askedLevel, withoutFactors, withoutLevel } from "./asked-level";
import { LENGTH_MM, listed, namedCase, same, type HeldSize, type OtherCase } from "./named-case";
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
/** What a question asks the answer to come with, the repair left as it is, and a way of failing that is not to happen: no change of the repair. */
const NO_CHANGE = [
  /\bwith\s+(?:an?|the)\s+(?:(?:short|quick|brief|simple|clear|small|little|full)\s+)?(?:plot|graph|chart|curve|figure|picture|drawing|diagram|sketch|image|table|list|number|value|sentence|explanation|reason|summary|formula|equation|working|unit|report)s?\b/gi,
  /\bwith\s+an?\s+(?:\w+\s+){1,2}like\s+(?:this|that)(?:\s+one)?\b/gi,
  /\b(?:without|with\s+no)\s+(?:any\s+|a\s+)?(?:(?:other|further|more)\s+)?chang(?:es?|ing\s+(?:anything|it))\b|\b(?:if|when)\s+nothing\s+(?:is\s+)?chang(?:es|ed)\b|\bif\s+(?:i|we|you)\s+(?:leave|keep)\s+(?:it|this|that|everything|the\s+repair)(?:\s+(?:as\s+it\s+(?:is|stands)|as\s+is|like\s+this|the\s+same|alone|unchanged))?(?=\s*(?:[,?.!;]|$))/gi,
  /\bwithout\s+(?:running|solving|working|repeating|doing|asking|having\s+to\s+(?:run|solve))\b[^,?.;]*/gi,
  /\b(?:without|assuming\s+no)\s+(?:(?:the|its|any|a)\s+)?(?:(?:adhesive|glue|bond(?:line)?|patch|laminate|cover|pl(?:y|ies)|repair|it)\s+)?(?:yielding|failing|breaking|cracking|softening|letting\s+go|coming\s+off|parting|failure|damage)\b/gi,
];
/** The words that only name a load, or load the repair to it: beside the load itself they are one phrase with it ("with a load of", "if I pull
 * it to", "once the load goes up to"). None of them says anything else of a repair. */
const LOADS_IT = new Set(("someone somebody anyone if when once even suppose with under at to up by for of a an the its it that this i we you they load loads loaded loading pull pulls pulled pulling tension force applied stated "
  + "design limit proof ultimate working service is are was were be been goes go went rises rise from raise raises raised lower lowers lowered reduce reduces reduced decrease decreases decreased drop drops dropped fall falls fell grow grows grew change changes changed increase increases increased take takes taken took put puts apply applies "
  + "reaches reach gets get becomes became repair panel strip just only about around now comes come came down settles").split(" "));
const AFTER_LOAD = /^(?:\s+(?:of\s+)?(?:(?:the|its|that|this)\s+)?(?:applied\s+|stated\s+)?(?:loads?|pull|tension|force)\b|\s+(?:is\s+)?(?:on|to)\s+(?:it|the\s+(?:repair|panel|strip))\b|\s+applied\b|\s+instead\b)+/i;
/** What is joined to a load in the same condition: "if the load is 200 N/mm and there is no cover ply" states two things, and the load is
 * only the first. A question asked next ("and what is the peel?") is no part of it, nor is a word that nothing else changes. */
const JOINED = /^\s*,?\s*(?:and|but|while|plus|or)\s+(?:also\s+)?(?!(?:so|thereabouts|if|when|with|what|where|why|(?:by\s+)?how|which|is|are|does|do|will|would|can|could|has|have|show|tell|give|explain)\b|nothing\s+(?:else\s+)?(?:is\s+)?chang|(?:[a-z]+\s+){1,4}(?:stays?|remains?|(?:is|are)\s+(?:kept|left))\s+(?:the\s+same|as\s+(?:it|they)\s+(?:is|are)|unchanged)\b|(?:hold|keep|leave)\s+it(?:\s+there)?\s*(?:[,?.!;]|$)|stays?\s+there\b(?!\s+for\b)|(?:(?:i|we|you)\s+)?leave\s+everything\s+else\b(?!(?:\s+\w+){0,3}\s+(?:but|except|save)\b)|(?:not?|nothing)\s+(?:more|further|higher)\b)/i;
/** The text without the load it names, where the answer is given at that load or is one itself: the load, or the multiple of it, with the
 * whole phrase that names it. What else stands there is still read. */
function withoutLoad(text: string): string {
  // a stress and a length are no load of a repair, whose load is one per width: kept from the reader of loads, which takes any
  let out = withoutLevel(withoutFactors(text).replace(/(\d\s*-?\s*)([gmk]pa|[mk]?psi|[mk]si|mm|cm|inch(?:es)?|mils?|µm)\b/gi, "$1stress$2")).replace(/(\d\s*-?\s*)stress(?=[gmk]pa|[mk]?psi|[mk]si|mm|cm|inch|mil|µm)/gi, "$1");
  for (const found of [...out.matchAll(/¤+/g)].reverse()) {
    let at = found.index, end = at + found[0].length;
    const cut = /\b(?:load|pull|tension|force)\s+(?:(?:is|was|gets|got)\s+)?cut\s+(?:down\s+)?to\s*$/i.exec(out.slice(0, at)); // a load cut, never the cut of the repair
    if (cut) at = cut.index;
    const names = (): void => { for (let word = /([a-z]+)\s*$/i.exec(out.slice(0, at)); word && LOADS_IT.has(word[1].toLowerCase()); word = /([a-z]+)\s*$/i.exec(out.slice(0, at))) at = word.index; };
    names();
    const was = /\bfrom\s+\d[\d.,]*\s*$/i.exec(out.slice(0, at)); // "lower the load from 300 to 200 N/mm": the load it was
    if (was) { at = was.index; names(); }
    end += AFTER_LOAD.exec(out.slice(end))?.[0].length ?? 0;
    const opens = /^\s*(?:if|when|once|with|suppose)\b/i.exec(out.slice(at, end))?.[0].trim(), joined = opens ? JOINED.exec(out.slice(end)) : null;
    const left = out.slice(end + (joined?.[0].length ?? 0));
    out = `${out.slice(0, at)}${"¤".repeat(end - at)}${joined ? `, ${/^with/i.test(opens ?? "") ? "with" : "if"} ` : ""}${left}`; // the condition still holds what is joined to the load
  }
  return out.replace(/\b(?:at|carry|take|hold|under|for)\s+\d[\d.,]*(?=\s*[?.!]*\s*$)/gi, (words) => "¤".repeat(words.length));
}
/** The load that grows until the repair gives, which is the run itself where the question is what gives, or when. A clause of its own, so
 * that a word beside it ("sideways", "harder") is still read. */
const UNTIL = String.raw`(?:\s+(?:slowly|gradually|steadily|further|up|on|more))?(?:\s+(?:until|till|to)\s+(?:(?:it|the\s+(?:repair|bond))\s+)?(?:breaks?|fails?|failure|breaking|gives?(?:\s+way)?|lets?\s+go|comes?\s+apart))?`;
const GROWS = new RegExp(String.raw`\b(?:if|when|as|once)\s+(?:(?:i|we|you)\s+(?:(?:keep|go\s+on|carry\s+on|continue)\s+(?:on\s+)?(?:pulling|loading|increasing\s+the\s+(?:load|pull))(?:\s+(?:on\s+)?it)?|(?:overload|pull|load|increase\s+the\s+load\s+on)\s+(?:it|the\s+repair))|(?:it|the\s+repair)\s+(?:is|gets)\s+(?:overloaded|loaded|pulled)|the\s+(?:load|pull)\s+(?:keeps?\s+(?:on\s+)?(?:rising|growing|increasing|going\s+up)|(?:is\s+)?(?:increased|raised|increases|rises|grows|goes\s+up)))${UNTIL}(?=\s*(?:[,?.!;]|$))`, "gi");

const SHARE_OF_LOAD = /\b(?:(?:more|less|greater|higher|lower)\s+than|over|under|above|below|about|at\s+least|at\s+most|nearly|only)\s+(?:half|(?:a|one|two|three)\s+(?:third|quarter)s?(?:\s+of)?|\d[\d.]*\s*(?:%|percent|per\s+cent)(?:\s+of)?)\s+(?:of\s+)?(?:the\s+|its\s+)?(?:(?:applied|stated)\s+)?(?:load|pull|force)\b/gi;
const STRESS_SAID = /(?<![\w./])\d[\d.,]*\s*-?\s*(?:mpa|kpa|psi|ksi|n\/mm(?:2|²))(?![\w/])/gi;
/** The last property of a material named before a stress, with what is said between the two and no stress of the repair there: "the modulus
 * goes to", "a modulus nearer", "the strength drops to". */
const OF_PROPERTY = /\b(modulus|stiffness|strength|allowable|e\d*|g\d*)\b((?:(?!\b(?:modulus|stiffness|strength|allowable|shear|peel|stress(?:es)?|and|but)\b)[^,;?.])*)$/i;
const MOVES = /\b(?:to|from|by|becom\w*|became|be|is|was|were|goes|went|ris\w*|rose|fall\w*|fell|drop\w*|reduc\w*|rais\w*|lower\w*|increas\w*|decreas\w*|chang\w*|set)\b/i;
/** A stress in a question of a stress is what the answer is held against ("under 30 MPa", "close to 30 MPa"), unless it is named as a property
 * of a material, as a load or a pressure, or in a condition of its own. */
function withoutLimits(text: string): string {
  const yesNo = /^\s*(?:and\s+|so\s+|but\s+)?(?:is|are|does|do|did|will|would|can|could|has|have)\b/i.test(text);
  const share = /\b(?:half|twice|double|triple|(?:a\s+)?(?:third|quarter)\s+of|\d[\d.]*\s*(?:%|percent|times)(?:\s+of)?)\s+(?:the|its|that)\s+(?:(?:adhesive|glue|bond)(?:'s)?\s+)?(?:(?:shear|peel)\s+)?(?:strength|allowable|stress)\b/gi;
  const conditioned = (before: string): boolean => /\b(?:if|when|once|with|using|for|suppose|at|of|has|had)\b[^,;?.]*$/i.test(before);
  const out = yesNo ? text.replace(share, (words, at: number) => (conditioned(text.slice(0, at)) ? words : "¤".repeat(words.length))) : text;
  return out.replace(STRESS_SAID, (words, at: number) => {
    const before = out.slice(0, at), after = out.slice(at + words.length);
    if (/\b(?:modulus|strength|stiffness|allowable|pressure|preload|g|e\d*|g\d+)\s*(?:(?:of|is|was|were|at|to|equals?|about|=|:)\s*)*$/i.test(before)) return words;
    const property = OF_PROPERTY.exec(before);
    if (property && (/^(?:modulus|stiffness|e\d*|g\d*)$/i.test(property[1]) || MOVES.test(property[2]))) return words; // what a property is, or moves to, is no limit
    if (/^\s*as\s+(?:the|an?|its)\s+(?:\w+\s+)?(?:allowable|strength|limit)\b/i.test(after)) return words;
    if (/^\s*-?\s*(?:stiff|strong|adhesive|glue|film|resin|epoxy|(?:\w+\s+)?(?:modulus|strength|stiffness)|(?:of\s+)?(?:pressure|preload|tension|pull|load))\b/i.test(after)) return words;
    const held = /\b(?:close|closer|near|nearer|nearly|far|from|margin|reserve|short|below|above|over|within|than|exceed\w*|compared?|against|reach\w*|pass(?:es|ed)?|past|versus|vs)\b[^,;?.]*$/i.test(before);
    return (held || yesNo) && !conditioned(before) ? "¤".repeat(words.length) : words;
  });
}
/** A way the repair gives, which a question of its strength or of what gives may name: no other repair. */
const GIVES = /\b(?:if|when|once|after)\s+(?:(?:the|its|a|any|some|of)\s+)*(?:patch(?:'s)?\s+|laminate(?:'s)?\s+)?(?:pl(?:y|ies)|layers?|bond(?:line)?|adhesive|glue|patch)\s+(?:(?:starts?|begins?)\s+to\s+)?(?:splits?|parts?|separates?|delaminates?|cracks?|fails?|yields?|softens?|lets?\s+go|comes?\s+(?:off|apart|loose))\b(?:\s+from\s+each\s+other)?/gi;
/** A count of steps with the size of each ("3 steps of 20 mm", "3 steps of 1 ply and 20 mm"): two or three sizes of the repair, read one by one. */
const STEPS_OF = /(\b[\w]+\s+(?:steps|ledges))\s+of\s+(?:([\w]+\s+pl(?:y|ies))\s*(?:and|,|by|x|×)\s*)?(\d[\d.]*\s*(?:mm|cm|in(?:ch(?:es)?)?))(?![\w/])/gi;
/** A layup with no brackets round it ("the 90/-45/0/45 patch"). */
const BARE_LAYUP = /(?<![\w[/.])((?:[-+−±]?\d{1,2}\/){2,}[-+−±]?\d{1,2})(s?)(?![\w\]/])/g;
/** The word that says how a size lies, after the size of a thing already named ("the steps are 12.5 mm long"): the thing says it. */
const LIES = /\b((?:steps?(?:\s+\d+)?|ledges?|damage|hole|cut|glue|adhesive|film|bond\s?line|pl(?:y|ies)|overlap)\s+(?:is|are|was|were|of|=)\s+(?:only\s+|just\s+|about\s+)?\d[\d.]*\s*(?:mm|cm|in(?:ch(?:es)?)?|mils?))\s+(?:long|across|thick|deep|wide|each|in\s+diameter)\b/gi;
const AIR = /\b(?:hot|cold|wet|humid(?:ity)?|moist(?:ure)?|soaked|cryogenic|frozen|freezing|aged)\b(?!\s*(?:spot|zone))|\b(?:elevated|service|sub-?zero|different)\s+temperatures?\b/i;
/** A part or a property of the repair said to change, with no value: "with the overlap reduced", "when the modulus drops"; not one
 * that changes from place to place, "as the thickness drops off". */
const PART_CHANGES = /\b(?:if|when|as|once|with|after)\s+(?:(?:the|its|a|each|every|all|adhesive|glue|bond|patch|laminate|shear)\s+)*(?:overlaps?|steps?|ledges?|step\s+lengths?|(?:bond|glue)\s?lines?|cover(?:\s+pl(?:y|ies))?|pl(?:y|ies)|patch|laminate|modulus|stiffness|strength|thickness|width|diameter|hole|damage)\s+(?:(?:is|are|was|were|gets?|got|being|been)\s+)*(?:reduced?|lowered|increased?s?|raised|shorten(?:s|ed)|lengthen(?:s|ed)|thinn(?:s|ed)|thicken(?:s|ed)|halve[sd]|double[sd]|trimmed|drops?|dropped|falls?|fallen|rises?|risen|grows?|grown|shrinks?|shrunk|widen(?:s|ed)|enlarge[sd]?|left\s+(?:off|out)|removed|changes?|changed)\b(?!\s+(?:to\s+\d|along\b|across\b|through\b|over\s+the\b|off\b))/i;
/** A part of the repair left out in a clause of its own: "at 200 N/mm, no cover ply"; not a word more of the question, "no bond failure". */
const LEFT_OUT = /(?:[,;]\s*(?:but\s+)?no|\bminus)\s+(?:(?:the|a|one)\s+)?(?:cover(?:\s+pl(?:y|ies))?|adhesive|glue|bond|steps?|patch)(?=\s*(?:[,?.!;]|$))/i;
/** A fault or a shape the repair worked does not have. */
const FAULTY = /\b(?:missing|unbonded|dis-?bonded|misaligned|tapered|sideways|upside\s+down)\b/i;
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
export type RepairReading = { compared?: boolean; /** the question is whether the repair is strong enough, or what of it gives, so it may name how a part of it gives */ strength?: boolean; /** the question is what gives, or when: the load that grows until then is the run itself */ grows?: boolean; /** the question asks for a stress, so a stress in it is what the answer is held against */ stress?: boolean; /** the question asks what part of the load a part carries, so a share of it is what the answer is held against */ shares?: boolean; /** the question asks for a compressive or a tensile stress, which the repair has as it is loaded */ sense?: boolean };

/** The case a question names that is not this repair, or null where it names none. */
export function repairOtherCase(text: string, repair: RepairDescription, { compared = false, strength = false, sense = false, grows = false, stress = false, shares = false }: RepairReading = {}): OtherCase | null {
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
    length("a step length", String.raw`(?:step|ledge)(?:'s)?\s+(?:lengths?|size|width)|(?:step|ledge)(?=\s+of\s+\d[\d.]*\s*(?:mm|cm|in|mil))|length\s+of\s+(?:each\s+|the\s+|a\s+|every\s+)?(?:steps?|ledges?)|(?:each|every)\s+(?:step|ledge)|all\s+(?:the\s+)?(?:steps|ledges)|(?:steps|ledges)(?=\s+(?:of|are|is|were)\s+\d[\d.]*\s*(?:mm|cm|in))|overlap\s+(?:per|of\s+each|in\s+each)\s+step`,
      String.raw`(?:long\s+|wide\s+)?(?:steps?|ledges?|(?:a|per|each|every)\s+(?:step|ledge)|overlap\s+(?:per|of\s+each|in\s+each)\s+step)\b`, ...(Array.isArray(lengths) ? lengths : [lengths])),
    length("a bondline thickness", String.raw`(?:${GLUE}|adhesive(?:\s+(?:layer|film))?|film(?:\s+adhesive)?|glue)(?:'s)?(?:\s+thickness)?|thickness\s+of\s+the\s+(?:adhesive|bond\w*|glue)`, String.raw`(?:thick(?:ness)?\s+)?(?:of\s+)?(?:the\s+)?(?:${GLUE}|adhesive(?!'s|\s+(?:shear|peel|modulus|strength))|glue|film)\b`, at(repair, "adhesive.thickness")),
    length("a cut or hole diameter", String.raw`${HOLE}(?:'s)?(?:\s+(?:diameter|size|width))?|diameter(?:\s+of\s+the\s+${HOLE})?`, String.raw`(?:diameter\s+|round\s+|wide\s+|across\s+)?${HOLE}\b|(?:in\s+)?diameter`, at(repair, "damage.diameter")),
    length("an overlap", String.raw`(?:cover\s+|patch\s+)?overlap`, String.raw`(?:cover\s+|patch\s+)?overlap`, at(repair, "cover.overlap"), at(repair, "patch.overlap")),
    length("a panel width", String.raw`(?:panel|strip|specimen)(?:'s)?\s+width|width\s+of\s+the\s+(?:panel|strip|specimen)`, "wide", at(repair, "panel.width")),
    length("a panel length", String.raw`(?:panel|strip|specimen)(?:'s)?\s+length|length\s+of\s+the\s+(?:panel|strip|specimen)`, "long", at(repair, "panel.length")),
    length("a ply thickness", String.raw`ply\s+thickness|(?:plies|ply)(?=\s+(?:of|are|is)\s+\d[\d.]*\s*(?:mm|in|mil))`, String.raw`(?:thick\s+)?pl(?:y|ies)`, at(repair, "parent.ply_thickness"), at(repair, "patch.ply_thickness"), at(repair, "cover.ply_thickness")),
    size("an adhesive shear modulus", String.raw`(?:(?:adhesive|glue|film|bond)(?:'s)?\s+)?(?:shear\s+)?modulus|\bG\b(?!\w)|(?:adhesive|glue|film)(?=\s+(?:of|at)\s+\d[\d.,]*\s*(?:[gmk]pa|[mk]?psi|[mk]si)\b)`, String.raw`(?:adhesive\s+)?(?:shear\s+)?modulus|(?:adhesive|glue|film)\b(?!'s|\s+(?:shear|peel|strength|allowable))`, [at(repair, "adhesive.shear_modulus")], labels.stress, STRESSES),
    size("a fracture energy", String.raw`(?:fracture\s+)?(?:energy|toughness)(?:\s+(?:in|of|for)\s+(?:shear|peel|the\s+\w+))?|G\s?I{1,2}c`, String.raw`(?:fracture\s+)?(?:energy|toughness)`, [at(repair, "adhesive.peel_energy"), at(repair, "adhesive.shear_energy")], labels.energy, ENERGIES),
    size("a shear strength", String.raw`(?:(?:adhesive|glue|film|bond)(?:'s)?\s+)?shear\s+strength`, String.raw`(?:(?:adhesive|glue|film|bond)(?:'s)?\s+)?shear\s+strength`, [at(repair, "adhesive.shear_strength")], labels.stress, STRESSES),
    size("a peel strength", String.raw`(?:(?:adhesive|glue|film|bond)(?:'s)?\s+)?peel\s+strength`, String.raw`(?:(?:adhesive|glue|film|bond)(?:'s)?\s+)?peel\s+strength`, [at(repair, "adhesive.peel_strength")], labels.stress, STRESSES),
    size("a strength", String.raw`(?:(?:adhesive|glue|film|bond)(?:'s)?\s+)?strength`, String.raw`(?:(?:adhesive|glue|film|bond)(?:'s)?\s+)?strength`, [at(repair, "adhesive.shear_strength"), at(repair, "adhesive.peel_strength")], labels.stress, STRESSES),
    ...(compared ? [] : [size("a load", String.raw`(?:applied\s+|stated\s+)?(?:load(?:ing)?|pull|tension)`, String.raw`(?:load|pull|tension)`, [load], labels.load, LOADS, { alone: true })]),
  ];
  const kind = kindOf(repair), laminate = anglesOf(repair, "parent"), cut = kind === "flush" ? (at(repair, "steps.count") ?? 0) * (at(repair, "steps.plies") ?? 1) : 0;
  const stackOf = (t: "parent" | "patch" | "cover"): number[] => { const own = anglesOf(repair, t); return own.length || t !== "patch" || !cut ? own : laminate.slice(-cut); }; // a flush patch repeats the plies cut out
  const tables = ["parent", "patch", "cover"] as const, stacks = tables.map(stackOf).filter((a) => a.length);
  // the layup a question names is held against the part it stands on, or the one part named, or against any the repair states
  const partOf = (word: string): "parent" | "patch" | "cover" => (/^patch|^cover/i.test(word) ? word.toLowerCase() as "patch" | "cover" : "parent");
  const stands = /\]\s*\d*\s*s?\s+(?:[\w/.-]+\s+){0,2}?(patch|cover|laminate|skin|panel|parent)\b/i.exec(text) ?? /\b(patch|cover|laminate|skin|panel|parent)\s+(?:(?:of|is|was|as|with|in|being|layup|laid|up)\s+)+(?:an?\s+)?\[/i.exec(text);
  const said = [...new Set([...text.matchAll(/\b(patch|cover|laminate|skin|panel|parent)\b/gi)].map((m) => partOf(m[1])))];
  const part = stands ? partOf(stands[1]) : said.length === 1 && stackOf(said[0]).length ? said[0] : null;
  const layups = part ? [stackOf(part)].filter((a) => a.length) : stacks;
  const angles = [...new Set(stacks.flat().map(Math.abs))], counts = [...new Set(tables.map((t) => anglesOf(repair, t).length).filter(Boolean))];
  const names = tables.map((t) => materialOf(repair, t)).filter((n): n is string => !!n), glue = valueAt(repair, "adhesive.name");
  // the parts and the kind this repair has: with one of them is no change
  const parts = [kind === "flush" ? String.raw`(?:flush\s+|stepped\s+)*patch` : String.raw`(?:external\s+|bonded\s+)*(?:patch(?:\s+on\s+top)?|doubler)`, "bondline", "bond", "adhesive", "glue", ...(anglesOf(repair, "cover").length === 1 ? [String.raw`cover(?:\s+(?:ply|layer))?`] : [])];
  const PARTS = new RegExp(String.raw`\bwith\s+an?\s+(?:${parts.join("|")})\b(?=\s*(?:[,?.!;]|$))`, "gi");
  const left = laminate.length - cut, plies = (n: number, words: string) => (n > 0 ? [new RegExp(String.raw`(?<![\w.])${n}[\s-]*pl(?:y|ies)\s+(?:(?:are|is|that\s+are)\s+)?(?:${words})\b`, "gi")] : []);
  const level = askedLevel(text), own = !compared && load !== null && level.words === null && level.quantities.length === 1
    && level.quantities.every((q) => same(q.value * (LOADS[q.unit.toLowerCase()] ?? NaN), Math.abs(load) * LOADS[labels.load.toLowerCase()])); // its own load said back
  const asked = (stress ? withoutLimits(text) : shares ? text.replace(SHARE_OF_LOAD, (words) => "¤".repeat(words.length)) : text).replace(LIES, "$1"), read = (compared || own ? withoutLoad(asked) : asked).replace(BARE_LAYUP, "[$1]$2");
  return namedCase(read.replace(STEPS_OF, (_, steps: string, plies: string | undefined, each: string) => `${steps}, ${plies ? `${plies} a step, ` : ""}${each} a step`), {
    sizes, layups, layupWords: part && layups.length ? `the layup ${layupText(layups[0])}` : null,
    plies: (written) => { const stack = parseLayup(written); return stack && (stack.symmetric ? [...stack.plies, ...[...stack.plies].reverse()] : stack.plies); },
    material: () => null, materialWords: names.length && names.every((n) => n === names[0]) ? names[0] : null, loads: null, fails: false, // the load is the reader's of the page where the answer is given at one, and a size of this repair where it is not
    also: (rest, put) => {
      const air = AIR.exec(rest);
      if (air) put(/temperature/i.test(air[0]) ? "another temperature" : "hot, cold or wet air", null, null);
      const covers = /\b(two|three|four|second|third|another|extra|more|[2-9])\s+cover\b/i.exec(rest);
      if (FAULTY.test(rest) || PART_CHANGES.test(text) || LEFT_OUT.test(text) || covers) put("another case", null, null);
      const run = ALIKE.exec(rest);
      if (run) put(`plies ${run[0].trim()}`, null, null);
      const push = /\b(?:in|under|with)\s+(?:a\s+)?compression\b|\bcompress(?:ed|ing)\b|\bcompressive\s+load|\bpush\w*\b|\bcrush\w*\b|(?<![\w\d.])[-−]\s*\d[\d.,]*\s*(?:k?n\/m|lbf?\/in|pli)/i.test(rest);
      if (push && !sense && load !== null && load > 0) put("a push", "a pull", null);
      if (/\bin\s+tension\b/i.test(rest) && load !== null && load < 0) put("a pull", "a push", null);
      if (kind === "flush" ? /\b(?:external|doubler)\b|\bpatch\s+(?:bonded\s+)?on\s+top\b/i.test(rest) : /\bflush\b|\bstepped\s+cut\b/i.test(rest)) put("the other kind of repair", kind === "flush" ? "a flush repair" : "a patch on top", null);
      if (/\bscarf(?:ed)?\b(?!\s+long)/i.test(rest)) put("a scarf", null, null);
    },
    strict: { gap: "¤", materials: [...names, ...(typeof glue === "string" ? [glue] : []), ...(names.some((n) => /7781|glass/i.test(n)) ? ["glass"] : []), ...(names.some((n) => !/7781|glass/i.test(n)) ? ["carbon"] : [])],
      plain: [...PLAIN, ...NO_CHANGE, PARTS, ...(strength ? [GIVES] : []), ...(grows ? [GROWS] : []), ...plies(cut, String.raw`cut(?:\s+(?:out|away))?|removed|taken\s+out|ground\s+(?:out|away)|gone|in\s+the\s+patch`), ...plies(left, "left|remaining|uncut|not\\s+cut"), ...(angles.length ? [new RegExp(String.raw`(?<![\w.])[-+−±]?\s*(?:${angles.join("|")})\s*(?:°|deg(?:ree)?s?\b)?\s*-?\s*(?:cover\s+)?(?:plies|ply|layers?|direction|s\b)`, "gi")] : []),
        ...(counts.length ? [new RegExp(String.raw`\bout\s+of\s+(?:the\s+)?(?:${counts.join("|")})\b(?!\s*[a-z/.\d])`, "gi"), new RegExp(String.raw`(?<![\w.])(?:${counts.join("|")})[\s-]*(?:plies|ply|layers?)\b(?!\s+(?:per|in\s+each|a)\b)`, "gi")] : [])] },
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
