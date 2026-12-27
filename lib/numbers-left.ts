/** The one rule that no number is dropped without a word (ADR-0136 amendments 14 and 15): given a text and the places in it that were read, every
 * other number of it, and every word that scales, that is not plainly another thing's. Whoever reads a factor of safety or a load from a text
 * gives an answer only where none is left, and names what is. What makes a number another thing's depends on what was read (`Beside`):
 * - beside a factor of safety, strict: a unit behind it, a thing it counts, a value it names, the load judged, or a change that took it. The API
 *   reads this setting alike (`numbers_left.py`);
 * - beside a load, kinder to names and labels ("step 2", "3 patch plies", "a third of the bond"), which are the place or the part asked of, and
 *   stricter to a second load ("100 N/mm plus 200") and to cycles, which change what is judged.
 * Pure, so `tests/numbers-left.test.ts` holds it. */
import { NUMBER_SOURCE, WORDED_SOURCE } from "./numbers";
import { at, LABEL, NEAR, readRun, runsOf, SMALL, spaced, TAKEN, WORD, type Run } from "./factor-words";

export type Span = { start: number; end: number };
export type Beside = "factor" | "load";

const SIZED = String.raw`(?:lengths?|widths?|thickness(?:es)?|overlaps?|spacing|diameters?|radius|size|bond\s?lines?|number)\b`;
const COUNTS = String.raw`(?:pl(?:y|ies)|steps?|layers?|holes?|bolts?|fasteners?|rows?|patch(?:es)?|elements?|mesh(?:es)?|cycles?|coupons?|specimens?|sheets?|adhesives|materials|repairs|sides|ways|ends)\b`;
const LENGTHS = String.raw`(?:mm|cm|m|µm|um|in(?=\s*(?:$|[.,;:?!)x×]|(?:thick|wide|long|deep|steps?|overlaps?|pl(?:y|ies)|patch|hole|and|or|by|to|each|per|for|with|bond\s?line|instead|then|now|is|at|past|beyond|apart|away|above|below|square|of\s+(?:taper|scarf|overlap)|taper|diameter|from\s+the\s+(?:widest|edge|end|hole|middle|cent(?:re|er)))\b))|inch(?:es)?|ft|feet|mils?|thou)(?![a-z0-9µ])|["”](?=\s|[.,;?!)]|$)`;
const FORCES = String.raw`(?:k?n|mn|newtons?|kilonewtons?|lbf|lbs?|kips?|pounds?|kgf|pli)(?![a-zµ])`;
const OTHERS = String.raw`(?:[kmg]?pa|[pkm]si|deg\w*|°\s?[cfk]?|º|k?j|kg|gsm|g|hours?|hrs?|minutes?|days?)(?![a-z])`;
const ANGLES = new Set(["0", "15", "22.5", "30", "45", "60", "67.5", "75", "90"]);
/** What may stand before the first number of a list whose last one has the unit; after "for the bond" the first may be a factor. */
const HEAD = String.raw`(?:^|[(=:]|\b(?:of|is|are|from|between|at|to|with|and|be|use|using|try|sweep|compare|either|(?:better|best)\s*[,:]?|ledges?|load|loads|lengths?|widths?|thickness(?:es)?|steps?|overlaps?|spacing|diameters?|pull|under))\s*$`;
/** Words that change a factor with no figure of their own, and a factor put on beside it with none. */
const SCALES = String.raw`\bdoubl(?:e|es|ed|ing)\b|\b(?:tripl|trebl|quadrupl)(?:e|es|ed|ing)\b|\b(?:twice|thrice|[a-z]+fold)\b|\bhal(?:f|ve|ves|ved|ving)\b|\b(?:third|quarter|fourth|fifth|tenth)s?\s+(?:as\s+much|more|extra|again|higher|lower|less|over|on\s+top)\b`
  + String.raw`|\b(?:another|by\s+an?|plus\s+an?|an?\s+extra|add\s+an?)\s+(?:third|quarter|fourth|fifth|tenth)\b|\b(?:same|once|half|as\s+much)\s+(?:again|more|over)\b|\bon\s+top\s+of\s+(?:that|it|this|the\s+factor)\b|\banother\s+(?:one\s+)?(?:for|on)\b|\bone\s+more\s+(?:for|on)\b`
  + String.raw`|\bknock(?:ed|s|ing)?[\s-]*downs?\b|\bderat(?:e|ed|es|ing)\b|\b(?:margins?|allowances?|contingency|uplift|surcharge)\b|\b(?:extra|more|something|additional|higher)\s+(?:for|on)\s+(?:the\s+)?[a-z]+`;
/** After a word of `SCALES`: it is a kind of joint, a half of the model, or changes a size. */
const NO_SCALE = String.raw`[\s-]*(?:(?:lap|strap|shear|sided?|scarf|vacuum|curved|bag)s?\b|(?:model|symmetry|section|circle)\b|(?:(?:of|the|its|our|my|this|that|each|every|step|patch|ply|hole)\s+)*${SIZED})`;
const MULTIPLE = String.raw`\s*(?:times|x|×|%\s*of|per\s?cent\s+of)?\s*(?:of\s+)?(?:(?:the|this|that|its|our|my|stated|applied|design)\s+)+(?:load|pull|tension)\b`;
/** Half the load is less than all of it: a share that drops out leaves the load judged too high, never too low. */
const LESS_LOAD = String.raw`\s+(?:of\s+)?(?:the|this|our|its)\s+(?:[a-z]+(?:['’]s)?\s+)?(?:load|pull)\b`;
const YES_NO = String.raw`\b(?:is|does|do|will|can|could|would)\s+(?:it|the|this|that|we|our|my)\b`;

/** Whether a number has a reader: a unit behind it or behind its list, a thing it counts, the name of the value it gives, a layup, a trade
 * name, the load judged, or a change or a plan that took it. A label ("case 3") is none, and neither is being large. */
function hasReader(run: Run, text: string): boolean {
  const before = text.slice(Math.max(0, run.start - NEAR), run.start), after = text.slice(run.end, run.end + NEAR), word = run.text.trim();
  if (after.startsWith(TAKEN)) return true;
  if (/^one$/i.test(word) || (!/[0-9]/.test(word) && !new RegExp(`${WORD}|hundred|thousand|zero|nought|dozen|couple`, "i").test(word))) return true; // words of a share alone: `SCALES`
  if (/^[²³]$/.test(word) && /[a-z]$/i.test(before)) return true; // "N/mm²"
  const range = /^([0-9.]+)\s*(?:to|-|–|[x×])\s*([0-9.]+)(?:\s*[x×]\s*[0-9.]+)?$/i.exec(word), whole = run.value !== null || (!/[0-9]/.test(word) && !/\b(?:times|x|to)\b/i.test(word));
  const percent = /(?:%|per\s?cent)$/i.test(word), behind = (rest: string): "length" | "force" | "other" | "count" | null =>
    at(String.raw`\s*-?\s*(?:of\s+)?(?:(?:more|extra|additional|equal|further|new|bonded|bolted|cover|patch|outer|inner|overlap|cut|broken|damaged|(?:carbon|glass)(?:[-/ ]epoxy)?|unidirectional|woven|fabric|equal)\s+){0,2}${COUNTS}`, rest) ? "count"
      : at(String.raw`\s*-?\s*${LENGTHS}`, rest) ? "length" : at(String.raw`\s*-?\s*${FORCES}`, rest) ? "force" : at(String.raw`\s*-?\s*${OTHERS}`, rest) || /^\s?[CFK]\b/.test(rest) ? "other" : null;
  if (percent) return !!at(String.raw`\s*(?:rh|relative|humidity|strain|elongation|moisture|fib(?:re|er))\b`, after) || (!!at(MULTIPLE, `% ${after}`) && new RegExp(YES_NO, "i").test(text));
  const unit = behind(after);
  if (unit && whole) return true;
  if (unit && range) return unit !== "force" || (!/[x×]/i.test(word) && Number(range[1]) > 20);
  if (/^(?:st|nd|rd|th|d)\b/i.test(after)) return true; // "3rd", "2D"
  if (whole && new RegExp(HEAD, "i").test(before)) { // "15, 20 and 25 mm": the unit at the end of its list; two numbers parted by a comma alone are no list
    const rest = at(String.raw`(?:\s*,\s*[0-9.]+)*\s*,?\s*(?:and|or|to|by)\s*[0-9.]+|(?:\s*,\s*[0-9.]+){2,}`, after), end = rest ? behind(after.slice(rest[0].length)) : null;
    if (end) return end !== "force" || (run.value ?? 0) > 20;
  }
  const listed = /^([^]*[^0-9.,\s])\s*,?\s*(?:[0-9.]+\s*,\s*)+[0-9.]*\s*$/.exec(before); // a middle number of such a list
  if (whole && listed && new RegExp(HEAD, "i").test(listed[1])) {
    const rest = at(String.raw`(?:\s*,\s*[0-9.]+)*\s*,?\s*(?:(?:and|or|to)\s*)?[0-9.]+`, after), end = rest ? behind(after.slice(rest[0].length)) : null;
    if (end) return end !== "force" || (run.value ?? 0) > 20;
  }
  const angles = word.split(/\s*[/,]\s*/).map((a) => a.replace(/^[±+-]/, ""));
  if (angles.every((a) => ANGLES.has(a)) && (angles.length > 1 || /±\s*$/.test(before))) return true; // "0/90", "±45"
  if (/^\s*-?t[0-9]/i.test(after) || /\b(?:FM|EA|AF|IM|AS|HTS|MTM|RTM|Hysol|Redux|Araldite|Toray|Hexply|Cytec|Metlbond|AC|CR|TM|AR)[\s-]?$/.test(before) && Number(/^[0-9]+/.exec(word)?.[0]) > 20) return true;
  if (/(?:\bpoisson(?:['’]?s)?(?:\s+ratios?)?|\bnu(?:12|21|23)?|ν\w*|\bv(?:12|21|23)|\b[EG](?:1|2|3|x|y|12|13|23|xy)?|\bmodulus|\bmoduli)(?:\s*(?:of|is|=|:|about|to))*\s*$/.test(before.replace(/\bPoisson/g, "poisson"))) return true;
  if (/\b(?:in|at|of|on|from|under|over)\s+(?:step|ply|layer)\s+$/i.test(before) && /^[0-9]+$/.test(word)) return true; // the place asked of, "the shear in step 3"
  if (/\b(?:number|count)\s+of\s+(?:steps|plies|layers|holes)\s*(?:(?:is|of|to|=|:|from)\s*)?$/i.test(before) || (range && /\b(?:steps|plies|layers)\s+from\s+$/i.test(before))) return true;
  if ((run.value ?? 0) > 20 && /\b(?:load|pull|tension)(?:\s+(?:of|is|at|to|applied|stated|level))*\s*[=:]?\s*$/i.test(before)) return true;
  if ((run.value ?? 0) > 20 && /^\W*(?:(?:and|now|then|so|try|(?:what|how)\s+about)\s+)*(?:at|under)\s+$/i.test(before) && /^\s*(?:[?.!,]|$|with\b)/i.test(after)) return true; // "and at 250?"
  if ((run.value ?? 0) > 20 && /\b(?:elastic|holds?|carr(?:y|ies)|survives?|withstands?|safe)\s+(?:(?:at|under)\s+)?$/i.test(before) && /^\s*(?:[?.!,]|$|with\b)/i.test(after)) return true; // "is it elastic at 250?"
  return !!at(String.raw`\s*(?:times|x|×)?${MULTIPLE}`, after) && new RegExp(YES_NO, "i").test(text); // "does it hold 1.5 times the load": the load judged
}

// Beside a load: the numbers, each figure by itself ("3 * 100 N/mm" is two), and what makes one another thing's.
const MANY = String.raw`(?:twice|thrice|half|doubl(?:e|ed|es|ing)|tripl(?:e|ed|es|ing)|trebl(?:e|ed|es|ing)|quadrupl(?:e|ed|es|ing)|halv(?:e|ed|es|ing)|[a-z]+fold)`;
const SHARE = String.raw`(?:an?|one|two|three)[\s-]+(?:thirds?|quarters?|fifths?|sixths?|eighths?|tenths?)`;
/** A figure stands apart from the word or the figure before it, except behind the sign that joins it to a load: "N/mm x3", "N/mm/3", "+3". */
const APART = String.raw`(?:(?<![\w.,^#/±-])|(?<=(?:^|[\s(])[x×*/+−-])|(?<=\d[x×*])|(?<=/(?:mm|cm|m|in|ft)[x×*/+−-]))${NUMBER_SOURCE}`;
const ANY = new RegExp(String.raw`${APART}|\b${SHARE}\b|${WORDED_SOURCE}|\b(?:dozens?|${MANY})\b`, "gi");
/** Letters straight behind a figure that leave it a number: "3x", "100N". Any other is a name's or an order's: "3D", "2nd". */
const STILL_A_NUMBER = /^(?:x(?![a-z])|(?:k?n|lbf?s?|kips?)(?![a-z]))/i;

const LOAD_UNIT = String.raw`(?:mm|cm|m|µm|um|in(?=\s*(?:[?.,;:)]|$)|\s+(?:thick|wide|long|deep|steps?|ply|plies))|inch(?:es)?|ft|feet|mils?|deg\w*|[°º]|[kmg]?pa|psi|ksi|msi|(?:k?n|lbf?)\s*\/\s*(?:mm|m|in)\s*(?:\^?\s*2|²)|k?j\/m\w*|kg|grams?|elements?)(?![a-z/])`;
const THING = String.raw`(?:pl(?:y|ies)|steps?|layers?|holes?|bolts?|fasteners?|cases?|repairs?|patch(?:es)?|elements?|nodes?|sides?|stages?|points?|plates?|parts?|ends?|edges?|runs?|models?|mesh(?:es)?|ledges?|adherends?|laminates?|materials?|metals?|adhesives?|questions?|directions?|digits?|decimals?)\b`;
/** At most one word of its kind may stand between a count and what is counted: "3 patch plies", never "3 on the plies". */
const COUNTED = String.raw`(?:(?!(?:times|x|on|for|and|or|of|the|with|in|at|to|per|if|is|by|over|more|as|on|from)\b)[a-z]+[\s-]+)?${THING}`;
const ANOTHERS = new RegExp(String.raw`^\s*-?\s*(?:${LOAD_UNIT}|${COUNTED})`, "i");
const LOAD_LABEL = new RegExp(String.raw`(?:\b(?:cases?|repairs?|pl(?:y|ies)|steps?|layers?|holes?|figures?|fig\.?|tables?|sections?|parts?|options?|versions?|items?|numbers?|no\.?|pages?|chapters?|examples?|problems?|tests?|runs?|elements?|nodes?|stages?|questions?|type|grade|class|patch|laminate|model|mesh)\s*#?|[#§])\s*(?:\d+\s*(?:,|and|or|to|-|–)\s*)*$`, "i");
/** A material by its name, and a property by its symbol: "FM 300", "EA 9394", "nu12 = 0.3". */
const NAMED = /(?:\b(?:FM|EA|AF|IM|AS|HTS|HM|T|M|AL|Al|Ti|SS)[\s-]?|\b(?:nu|v|E|G|S|X|Y|Vf|rho|alpha|cte)\w{0,3}\s*=\s*|ν\w*\s*=?\s*|[Pp]oisson\S*(?:\s+ratio)?\s*(?:of|is|=)?\s*)$/;
/** "Double" and "half" of a thing that is no load: "a double lap", "half the bond", "each half". */
const DOUBLE_THING = /^[\s-]*(?:lap|strap|sided|shear|check|stepped|scarf|sweep)\b/i;
const HALF_THING = /^(?:\s+of)?(?:\s+(?:the|its|this|that|an?|my|our|each))*\s+(?!(?:loads?|loading|force|pull|push|tension|compression|that|this|it|as|of|applied|stated|present|design|limit|ultimate|again|more|times)\b)[a-z]/i;

/** Whether a number beside a load is plainly another thing's. */
function anothers(text: string, start: number, end: number): boolean {
  const word = text.slice(start, end), before = text.slice(Math.max(0, start - 60), start), after = text.slice(end, end + 60);
  if (/^doubl/i.test(word) && DOUBLE_THING.test(after)) return true;
  if (/^half$/i.test(word) && (HALF_THING.test(after) || /\b(?:lower|upper|other|each|one|left|right|first|second|top|bottom)\s+$/i.test(before))) return true;
  if (/^(?:an?|one|two|three)\b/i.test(word) && /\s|-/.test(word)) return HALF_THING.test(after); // "a third of the bond"
  if (new RegExp(`^${MANY}$`, "i").test(word)) return false;
  if (/^one$/i.test(word) || (/^[a-z_]/i.test(after) && !STILL_A_NUMBER.test(after))) return true; // "this one", "2nd"
  return ANOTHERS.test(after) || LOAD_LABEL.test(before) || NAMED.test(before);
}

/** Every number of a text, in figures and in words. One glued to a word is one ("x3", "bond3"); one glued to a short name in capitals is not ("T300"). */
function figuresOf(text: string): Run[] {
  const open = text.replace(/\[[^\]]*\]/g, (all) => "~".repeat(all.length)), found = runsOf(text);
  for (const m of open.matchAll(/(?<![A-Za-z0-9])([A-Za-z]+)-?([0-9]+(?:\.[0-9]+)?)(?![0-9/])/g)) {
    const start = m.index + m[0].length - m[2].length, name = m[1], end = start + m[2].length;
    if (found.some((r) => r.start < end && r.end > start)) continue;
    if (/^x$/i.test(name) || /^(?:at|of|by|to|is|on|for|and)$/i.test(name) || (name.length > 2 && !/^[A-Z]{3,5}$/.test(name) && !/^(?:nu|tau|sig|sigma|eps)$/i.test(name))) found.push({ start, end, text: m[0], value: Number(m[2]) });
  }
  for (const m of open.matchAll(new RegExp(String.raw`(?<![A-Za-z0-9])x(?=(?:${SMALL.join("|")})\b)[a-z]+`, "gi"))) found.push({ start: m.index + 1, end: m.index + m[0].length, text: m[0].slice(1), value: readRun(m[0].slice(1)) }); // "xthree"
  return found;
}
/** The text with the sign of a number taken (`TAKEN`) behind each number of it that nothing reads and that `took` says yes to. */
export function markTaken(text: string, took: (run: Run) => boolean): string {
  const plain = spaced(text);
  return numbersLeft(plain).filter(took).reduceRight((all, run) => { const end = run.start + run.text.trimEnd().length; return `${all.slice(0, end)}${TAKEN}${all.slice(end)}`; }, plain);
}
/** The numbers and the words that scale ("double it for the bond", "a knock-down for heat") that lie in none of the places `used` and that are
 * not plainly another thing's beside what was read, in their order. */
export function numbersLeft(text: string, used: readonly Span[] = [], beside: Beside = "factor"): Run[] {
  const free = (r: Span) => !used.some((u) => r.start < u.end && r.end > u.start);
  if (beside === "load") {
    const open = text.replace(/\[[^\]]*\]\s?\w{0,3}/g, (all) => "~".repeat(all.length)); // a layup, with its count behind it
    return [...open.matchAll(ANY)].map((m) => ({ start: m.index, end: m.index + m[0].length, text: m[0].trim(), value: readRun(m[0].trim()) })).filter((run) => free(run) && !anothers(open, run.start, run.end));
  }
  const found = figuresOf(text);
  const left = found.filter((run) => free(run) && !hasReader(run, text));
  const figures = found.filter((run) => /[0-9]/.test(run.text) || new RegExp(WORD, "i").test(run.text));
  for (const m of text.matchAll(new RegExp(SCALES, "gi"))) {
    const run = { start: m.index, end: m.index + m[0].length, text: m[0], value: null }, after = text.slice(run.end, run.end + NEAR), before = text.slice(Math.max(0, run.start - NEAR), run.start);
    if (!free(run) || after.startsWith(TAKEN) || [...left, ...figures].some((r) => r.start < run.end && r.end > run.start) || at(NO_SCALE, after) || (/^half$/i.test(m[0]) && at(LESS_LOAD, after))) continue;
    if (/^(?:twice|half|double|triple)$/i.test(m[0]) && at(MULTIPLE, after) && new RegExp(YES_NO, "i").test(text)) continue; // the load judged
    if (/^(?:margin|allowance)/i.test(m[0]) && /\b(?:what|which|how\s+(?:much|big|large))\b[^,.;]*$/i.test(before)) continue; // asked for, and none stated
    if (/^more/i.test(m[0]) && /\b(?:tell|say|know|see|learn|read)\b[^,.;]*$/i.test(before)) continue;
    left.push(run);
  }
  return left.sort((a, b) => a.start - b.start);
}
