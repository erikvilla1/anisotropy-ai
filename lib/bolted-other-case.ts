/** The case a question of a bolted joint names that is not the joint on the page ("what load does it fail at with steel straps?"), where the
 * plan only answers and so would answer it from the joint worked (ADR-0236 amendment 13). Every number of the question is set beside the
 * quantity it is said of; one the joint has is taken out, and the words left go to the readers every page shares (`lib/named-case.ts`,
 * `lib/joint-words.ts`). What cannot be placed is another joint, never this one. Pure: it reads words and computes no result. */
import { type BoltedAsks, type BoltedReport, type BoltedSide, type BoltedTable } from "./bolted";
import { unreadWords } from "./joint-words";
import { LAYUP_ENDS } from "./layup-notation";
import { listed, namedCase, same, type OtherCase } from "./named-case";
import { NUMBER_SOURCE, readNumber } from "./numbers";
import { REPAIR_UNIT_LABELS, shown, type RepairUnits } from "./repair";
import type { UnreadPart } from "./studio-api";
import { LBF, UNIT_SOURCE, unitRead, withoutUnitsAsked, type Dimension } from "./bolted-units";

export type BoltedOtherCase = OtherCase & { unread?: string[] };
/** `told`: the messages the joint was stated and changed with, in order: the table holds "metal", and which one is in them. */
export type BoltedReading = { report?: BoltedReport; asks?: readonly BoltedAsks[]; told?: readonly string[] };

// ----------------------------------------------------------------------------------------------- the parts, and what is said of them

const BOLT = "(?:bolts?|fasteners?|rivets?|pins?|screws?|studs?)";
const PLATE = "(?:plates?|sheets?|bars?|laminates?|members?|adherends?|panels?|skins?|cheeks?|straps?|patch(?:es)?|doublers?|splices?|covers?|laps?|parts?|strips?|lugs?|flanges?)";
const OUTER = /\b(?:straps?|covers?|splices?|splice|outer|outside|patch(?:es)?|doublers?|cheeks?|side)\b/i, INNER = /\b(?:middle|main|cent(?:er|re|ral)|inner|inside|skins?|base)\b/i;
/** A part of the joint: one of the two members, both ("every"), one that is not told apart ("either"), or the bolts. */
type Part = BoltedSide | "every" | "either" | "bolt";
const JOINT_PARTS = "bolts?|fasteners?|rivets?|pins?|screws?|holes?|rows?|straps?|patch(?:es)?|splices?|covers?|doublers?|bars?|cheeks?|spacing|pitch|clearance|(?:edge|end|side)\\s+distances?";
const OWN_WORDS = `bolt bolts bolted fastener fasteners fastened rivet rivets riveted pin pins pinned screw screws hole holes row rows strap straps splice splices spliced patch patches doubler doublers cover covers bar bars cheek cheeks
  bearing net gross section tear tears tearing tearout out pull through shearout bypass diameter diameters pitch spacing spaced apart distance distances line lines pattern layout rule rules check checks kt kte group
  held clamp clamps clamped sandwiched lapped sits sit joined joins join connect connects connecting butt over single-row carries evenly equally unevenly heaviest hardest loaded busiest worst load-carrying mode modes governs strongest covered way ways mechanism mechanisms ranked ranking rank table list listed listing lists breakdown rundown overview bullet bullets everything name tabulate enumerate various spell shank shanks sitting drilled overhang strip strips centres centers stack grip`;

/** A stated value of the joint, or none. */
const at = (table: BoltedTable, path: string): unknown => path.split(".").reduce<unknown>((held, key) => (held && typeof held === "object" ? (held as Record<string, unknown>)[key] : undefined), table);
const numbers = (...values: unknown[]): number[] => values.filter((v): v is number => typeof v === "number" && Number.isFinite(v));
const SIDES: readonly BoltedSide[] = ["inner", "outer"];
const NO_NAME = /\b(?:comes\s+in|leaves|other\s+plate)\b/i;

/** What the joint holds, in mm, MPa, N/mm and N. */
function heldBy(table: BoltedTable, report: BoltedReport | undefined) {
  const units = REPAIR_UNIT_LABELS[(["SI", "US", "psi"].includes(String(table.units)) ? table.units : "mm-MPa") as RepairUnits], scale = (label: string) => unitRead(label.replace(/·/g, ""))?.[1] ?? 1;
  const mm = scale(units.length), stress = scale(units.stress), modulus = scale(units.modulus), running = scale(units.load), force = units.length === "in" ? LBF : 1;
  const all = (paths: string[], by: number) => numbers(...paths.map((p) => at(table, p))).map((v) => v * by);
  const rows = Array.isArray(table.rows) ? table.rows as Record<string, unknown>[] : [], names = Object.fromEntries(SIDES.map((side) => {
    const name = String(at(table, `members.${side}.name`) ?? report?.names[side] ?? "").replace(/^the\s+/i, "");
    return [side, NO_NAME.test(name) || /^plate$/i.test(name) && at(table, `members.${side}.name`) === undefined ? "" : name.toLowerCase()];
  })) as Record<BoltedSide, string>;
  const bolt = all(["bolt.diameter"], mm)[0], width = all(["layout.width"], mm)[0], across = numbers(...rows.map((r) => r.bolts)), strip = numbers(report?.strip.width).map((v) => v * scale(report!.units.length));
  // the bolts' spacing across the load: the one stated, or with none what the width gives several bolts across it; one bolt across has none, so the width is not it
  const stated = all(["layout.pitch"], mm), pitch = stated.length || !width ? stated : across.filter((n) => n > 1).map((n) => width / n), count = rows.length;
  const member = (key: string, by: number): Record<BoltedSide, number[]> => ({ inner: all([`members.inner.${key}`], by), outer: all([`members.outer.${key}`], by) });
  const each = across.length ? across : count ? [1] : [], total = across.length ? across.reduce((sum, n) => sum + n, 0) * (across.length === 1 && count > 1 ? count : 1) : count;
  return { units, names, mm, stress, modulus, running, force, bolt, count, each, total, shear: table.shear ?? report?.shear, patch: table.kind === "patch", raw: { length: mm, stress, running, force },
    hole: [...all(["bolt.hole_diameter"], mm), ...(at(table, "bolt.hole_diameter") === undefined && bolt ? [bolt] : [])], covered: all(["patch.hole_diameter"], mm), pitch, spacing: numbers(...rows.map((r) => r.spacing)).map((v) => v * mm),
    width: [...(width ? [width] : []), ...strip, ...(width ? [] : pitch.flatMap((p) => each.map((n) => p * n)))], side: all(["layout.side_distance"], mm), edge: all(["layout.edge_distance", "members.inner.edge_distance", "members.outer.edge_distance"], mm),
    edges: member("edge_distance", mm), thickness: member("thickness", mm), modulusOf: { ...member("modulus", modulus), bolt: all(["bolt.modulus"], modulus) }, tension: member("tension_strength", stress),
    bearing: member("bearing_strength", stress), shearOf: { ...member("shear_strength", stress), bolt: all(["bolt.shear_strength"], stress) }, concentration: member("concentration", 1), relief: all(["concentration.relief"], 1), factor: all(["safety.factor"], 1),
    long: numbers(report?.patch?.length).map((v) => v * mm) };
}
type Held = ReturnType<typeof heldBy>;

/** Which part a few words name: "splice plates", "the middle one", "bolts". `plural` words of plates no name tells apart are both. */
function partOf(phrase: string, held: Held): Part | null {
  const said = phrase.toLowerCase();
  if (new RegExp(`\\b${BOLT}\\b(?!\\s+holes?)`).test(said)) return "bolt";
  if (!new RegExp(`\\b${PLATE}\\b`).test(said) && !OUTER.test(said) && !INNER.test(said)) return null;
  if (/\b(?:both|all|every|each)\b/.test(said) && !OUTER.test(said) && !INNER.test(said)) return "every";
  const words = said.match(/[a-z]+/g) ?? [], stem = (w: string) => w.replace(/(?<=ch|sh)es$|(?<!s)s$/, ""), own = Object.fromEntries(SIDES.map((s) => [s, new Set((held.names[s].match(/[a-z]+/g) ?? []).filter((w) => !STUFF_WORD.test(w)).map(stem))])) as Record<BoltedSide, Set<string>>;
  const only = (side: BoltedSide, other: BoltedSide) => words.some((w) => own[side].has(stem(w)) && !own[other].has(stem(w)));
  const outer = only("outer", "inner"), inner = only("inner", "outer");
  if (OUTER.test(said) || (outer && !inner)) return "outer";
  if (INNER.test(said) || (inner && !outer && !/\b(?:plates|sheets|bars|members|parts)\b/.test(said))) return "inner";
  return /\b(?:plates|sheets|bars|members|adherends|panels|parts|laminates)\b/.test(said) ? "every" : "either";
}

// ----------------------------------------------------------------------------------------------- materials

const STUFF = String.raw`(?:(?:stainless|mild|high[- ]strength|high[- ]tensile|tool|alloy)\s+steel|steel|stainless|alumini?um|titanium|magnesium|inconel|monel|brass|bronze|copper|nickel|invar|nylon|plastic|(?:plywood|wood(?:en)?)|(?:cfrp|gfrp|grp|carbon|graphite|(?:[es]-?)?glass|fib(?:er|re)glass|kevlar|aramid|boron|flax|basalt)(?:[\s-]*(?:\/|and|fib(?:er|re))?[\s-]*(?:epoxy|peek|bmi|bismaleimide|polyester|vinyl\s?ester|resin))?(?:\s+fib(?:er|re))?(?:\s+(?:epoxy|composite))?|composite|metal(?:lic)?)`;
const STUFF_WORD = new RegExp(`^(?:${STUFF}|epoxy|fib(?:er|re)|alloy)$`, "i");
const GRADE = String.raw`(?:\d{4}-T\d{1,4}\w*|(?:AA|AL|EN\s?AW)[\s-]?\d{4}(?:-T\d+\w*)?|[2567]\d{3}(?=\s+(?:alumin|alloy|plate|sheet|strap|bar))|Ti[\s-]?6(?:Al)?[\s/-]?4V?|(?:T|M|AS|IM|IMS|HTS)\d{1,4}[A-Z]?\s*\/\s*[\w-]*\d[\w-]*|(?:T[3678]00|AS4[A-Z]?|IM[678])(?![\w.])|17-4\s?(?:PH)?|A-?286|(?:grade|class|property\s+class)\s+\d+(?:\.\d+)?|Kevlar\s?\d+)`;
const MATERIAL = new RegExp(String.raw`(?<![\w.])(?:${GRADE}|${STUFF})(?:\s+alloys?)?(?![\w])`, "gi");
const kindOf = (said: string): string => {
  const s = said.toLowerCase().replace(/\s+/g, " ");
  const kind = /stainless/.test(s) ? "stainless steel" : /mild|strength|tensile|tool/.test(s) && /steel/.test(s) ? s : /carbon|graphite|cfrp/.test(s) ? "carbon" : /glass|gfrp|grp/.test(s) ? "glass" : /kevlar|aramid/.test(s) ? "aramid" : /alumin/.test(s) ? "aluminium" : /steel/.test(s) ? "steel"
    : /composite/.test(s) ? "composite" : /metal/.test(s) ? "metal" : s.replace(/\s*alloys?$/, "");
  return /\d/.test(s) ? s.replace(/[^a-z0-9]/g, "") : kind;
};
const COMPOSITES = ["carbon", "glass", "aramid", "boron", "flax", "basalt", "composite"];
const isKind = (asked: string, held: string): boolean => asked === held || (asked === "steel" && /steel/.test(held)) || (asked === "composite" && COMPOSITES.includes(held)) || (asked === "metal" && !COMPOSITES.includes(held)) || (/\d/.test(asked) && /\d/.test(held) && (held.includes(asked) || asked.includes(held)));
type Material = { said: string; kind: string; part: Part | "all" | null; from: number; to: number; the: boolean };
const BETWEEN = String.raw`(?:[\s,-]+(?!(?:and|or|is|are|was|were|with|by|to|in|of|on|at|has|have|held|hold|holds|clamps?|joined|join|sits?|from|for|than|instead|like|too|between|over|under|which|what|how|does|do|the)\b)[\w./"¤-]+){0,4}?`;
/** Each material a text names, with the part it is said of: "steel 8 mm bolts", "the straps are steel", "plates of titanium", "all steel". */
function materialsIn(text: string, held: Held): Material[] {
  return [...text.matchAll(MATERIAL)].map((m) => {
    const from = m.index, to = from + m[0].length, before = text.slice(Math.max(0, from - 70), from).split(/[.;?!](?:\s|$)/).at(-1)!, after = text.slice(to, to + 70);
    const next = new RegExp(`^${BETWEEN}[\\s-]+(${BOLT}|(?:(?:splice|cover|middle|inner|outer|centre|center|main|side)\\s+)?${PLATE})\\b`, "i").exec(after);
    const adjective = /\b(\w+)\s*$/.exec(before)?.[1] ?? "";
    const back = new RegExp(`((?:\\w+\\s+){0,2}?(?:${BOLT}|${PLATE}))(?:\\s+(?:is|are|was|were|be|being|become|became|made|now|all|both|also|out|of|in|from|a|an|the|to|just|either|kept|and))*\\s*$`, "i").exec(before);
    const all = /\b(?:all|everything|entirely|throughout|(?:it|they|parts|joint)(?:'s|'re|\s+is|\s+are|\s+were|\s+was)?(?:\s+(?:all|made|of|out|in))*)\s*$/i.test(before) || /^\s+(?:throughout|all\s+(?:through|round|over))\b/i.test(after);
    const part = next ? partOf(`${adjective} ${next[1]}`, held) : back ? partOf(back[1], held) : null;
    const sized = part || all ? null : new RegExp(String.raw`\d\s*-?\s*(${UNIT_SOURCE})(?:\s+(?:thick|of))?\s+$`, "i").exec(before), by = sized ? unitRead(sized[1])?.[0] : null;
    return { said: m[0].trim(), kind: kindOf(m[0]), part: part ?? (all ? "all" : by === "length" ? "either" : null), from, to, the: by === "stress" || !next && (/\bthe\s*$/i.test(before) || /^\s+(?:is|are|has|takes?|holds?|at|:|=)\s+(?:E\s+)?(?:of\s+)?\d/i.test(after)) };
  });
}
/** What each part is made of, as far as the messages the joint was stated with, its names and its table say. A later message wins for its part. */
function madeOf(held: Held, table: BoltedTable, told: readonly string[]): Record<BoltedSide | "bolt" | "loose", Set<string>> {
  const made = { inner: new Set<string>(), outer: new Set<string>(), bolt: new Set<string>(), loose: new Set<string>() };
  for (const text of told) {
    const now = { inner: new Set<string>(), outer: new Set<string>(), bolt: new Set<string>() };
    for (const { kind, part } of materialsIn(plain(text), held)) {
      const sides = part === "all" ? (["inner", "outer", "bolt"] as const) : part === "every" ? SIDES : part === "inner" || part === "outer" || part === "bolt" ? [part] : [];
      sides.forEach((side) => now[side].add(kind));
      if (!sides.length) made.loose.add(kind);
    }
    for (const side of ["inner", "outer", "bolt"] as const) if (now[side].size) made[side] = now[side];
  }
  for (const side of SIDES) {
    for (const [word] of held.names[side].matchAll(MATERIAL)) if (!made[side].size) made[side].add(kindOf(word));
    const kind = at(table, `members.${side}.material`);
    if (!made[side].size && !made.loose.size && typeof kind === "string") made[side].add(kind.toLowerCase());
  }
  return made;
}

// ----------------------------------------------------------------------------------------------- the message, made plain

const COUNT_WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen", "twenty"];
const TENS: Record<string, number> = { twenty: 20, thirty: 30, forty: 40, fifty: 50, sixty: 60, seventy: 70, eighty: 80, ninety: 90 };
const PARTS_OF: Record<string, number> = { half: 2, quarter: 4, eighth: 8, eighths: 8, quarters: 4, sixteenth: 16, sixteenths: 16, thirtysecond: 32, thirtyseconds: 32 };
const ONES = COUNT_WORDS.slice(1).join("|");
/** Numbers written as words or by a trade size, in digits: "M8" is 8 mm, "quarter-inch" 1/4 in, "four rows" 4 rows. "One" stays a word: it is seldom a count. */
function plain(text: string): string {
  return text.replace(/\b2\s?t\s*=\s*/gi, "").replace(/\bteh\b/gi, "the").replace(/\b(?:wich|whcih|whihc|wihch)\b/gi, "which").replace(/\b(?:waht|wath|wat)\b/gi, "what").replace(/[’‘]/g, "'").replace(/[–—]/g, "-").replace(/\bkilo\s+newtons?\b/gi, "kN")
    .replace(/(\d)\s*(?:"|″|''|”)/g, "$1 in").replace(/(\d)\s*(?:ths?)\s+(?=in)/gi, "$1 ")
    .replace(new RegExp(String.raw`(?<![\w/])M-?(\d{1,2}(?:\.\d)?)(s)?(?![\w./])(?!\s*(?:Pa|N)\b)(\s+(?:[a-z]+\s+)?${BOLT})?`, "g"), (_, size: string, __, noun?: string) => `${size} mm${noun ?? " bolts"}`)
    .replace(new RegExp(String.raw`\b(?:(an?|one|${ONES})[\s-]+)?(half|quarters?|eighths?|sixteenths?|thirty[\s-]?seconds?)(?:[\s-]+(?:of\s+)?(?:an?\s+)?)(inch(?:es)?)\b`, "gi"), (_, n: string | undefined, d: string) => `${Math.max(1, COUNT_WORDS.indexOf((n ?? "").toLowerCase()))}/${PARTS_OF[d.toLowerCase().replace(/[\s-]/g, "")] ?? 2} in`)
    .replace(new RegExp(String.raw`\b(${ONES})[\s-]+(quarters?|eighths?|sixteenths?|thirty[\s-]?seconds?)(?=\s+${BOLT}\b)`, "gi"), (_, n: string, d: string) => `${COUNT_WORDS.indexOf(n.toLowerCase())}/${PARTS_OF[d.toLowerCase().replace(/[\s-]/g, "")]} in`)
    .replace(/\bhalf(?:\s+a|-a)?[\s-]+dozen\b(?:\s+of(?=\s+[a-z]))?/gi, "6").replace(/\b(?:an?|one)\s+dozen\b(?:\s+of(?=\s+[a-z]))?/gi, "12").replace(/\b(the|these|those|our|its|all)\s+dozen\b/gi, "$1 12")
    .replace(new RegExp(String.raw`\b(rows?|lines?|${BOLT})\s+one\b(?!\s+(?:row|line|by|behind|after|at))`, "gi"), "$1 1")
    .replace(new RegExp(String.raw`\b(${Object.keys(TENS).join("|")})(?:[\s-]+(${COUNT_WORDS.slice(1, 10).join("|")}))?(?![a-z])`, "gi"), (_, ten: string, one?: string) => String(TENS[ten.toLowerCase()] + (one ? COUNT_WORDS.indexOf(one.toLowerCase()) : 0)))
    .replace(new RegExp(String.raw`\b(?:an?|one)\s+hundred\b`, "gi"), "100").replace(new RegExp(String.raw`\b(${COUNT_WORDS.slice(2).join("|")})(?:\s+(hundred|thousand))?\b(?=[\s-]+[a-z(]|\s*[?.,;]|\s*$)`, "gi"), (_, word: string, by?: string) => String(COUNT_WORDS.indexOf(word.toLowerCase()) * (by ? (/h/i.test(by) && !/thousand/i.test(by) ? 100 : 1000) : 1)))
    .replace(/\bone\s+(?=(?:mm|millimet|inch|kn\b|kilonewton|newton|mpa|ksi)\w*)/gi, "1 ")
    .replace(/(\d)\s*(?:times|x|×)\s+(?:the\s+)?(?:(?:bolt|hole|fastener|rivet)(?:'s|s')?\s+)?diameters?\b/gi, "$1 D").replace(/\b(?:twice|double)\s+the\s+(?:(?:bolt|hole|fastener|rivet)(?:'s|s')?\s+)?diameter\b/gi, "2 D")
    .replace(/(\d)[\s-]*(?:bolt|fastener|rivet|hole)\s+diameters\b/gi, "$1 D");
}

const N = String.raw`\d+(?:\s*(?:,|and|or|&|to|-)\s*\d+)*`, NO_UNIT = String.raw`(?!\d|[.,]\d)(?!\s*-?\s*${UNIT_SOURCE}(?![\w/]))`;
const ORDINALS = ["first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth"];
/** A joint with fewer of something: "with only one row", "with a single bolt", "as a single row". */
const JUST_ONE = new RegExp(String.raw`\b(?:with|only|just|has|had|have|by|using|as|if\s+there\s+(?:is|was|were)|down\s+to|leaves?|use)\s+(?:(?:only|just|a|the)\s+)*(?:one|single)[\s-]+(row|line|${BOLT})\b`, "gi");
const GONE = new RegExp(String.raw`\b(?:${BOLT}|rows?|straps?|plates?|patch)\b[^,;?.]{0,24}?\b(?:gone|missing|lost|removed|left\s+out|taken\s+(?:out|away)|falls?\s+out|fell\s+out|comes?\s+(?:out|loose)|loose|omitted)\b|\b(?:missing|broken|failed|loose|sheared|lost)\s+(?:end\s+|first\s+|last\s+|middle\s+)?${BOLT}\b|\b(?:with|after|once|without)\b[^,;?.]{0,24}\b(?:${BOLT}|rows?)\b[^,;?.]{0,12}\b(?:broken|failed|fails|sheared|broke|breaks|let\s+go)\b|\blos(?:e|es|ing)\s+(?:a|one|the|an)\b`, "i");
/** How many bolts or rows, said against the ones there are: "one bolt fewer", "half as many", "all but one", "without a row". No joint is named by its own count so. */
const SET = String.raw`(?:(?:(?:rows?|lines?|columns?|sets?|pairs?)\s+of\s+)?(?:(?!(?:the|a|an|of|and|in|to|is|are|does|do|with|load|carry|between)\b)[\w¤.-]+\s+){0,2}?(?:${BOLT}|bolt\s+holes?|rows?|lines?|columns?)(?!['’]))`;
const HOW_MANY = String.raw`(?:number|count|quantity|amount)`, SOME = String.raw`(?:an?|one|\d+|some|several|half|(?:a\s+)?(?:couple|few)(?:\s+of)?)`;
const RELATIVE = [
  String.raw`${SOME}\s+${SET}\s+(?:more|fewer|less|extra|short|shy|down|light|missing|added|too\s+(?:many|few))\b(?!\s+(?:loaded|heavily|highly|stressed|critical|likely|load|stress|of\b|the\b|than\s+(?:the\s+)?(?:others?|first|second|third|last|next|end|rest|average|another|middle)\b))`,
  String.raw`(?:more|fewer|extra|additional|further|added|spare)\s+${SET}(?!\s+(?:load|shear|stress))|\bless\s+(?:rows|bolts|fasteners|rivets|pins|screws|lines)`,
  String.raw`(?:half|(?:an?|one|\d)\s+(?:third|quarter|fifth)s?|\d+\s*(?:%|per\s?cent|times)|double|twice|thrice|triple|treble|quadruple)\s+(?:again\s+)?(?:(?:as\s+many|the|of|that|those|these|our|its|more|fewer|less)\s+){1,2}(?:${HOW_MANY}\s+of\s+)?(?:the\s+)?(?:(?:rows|lines|columns)\s+of\s+)?(?:rows|lines|columns|bolts|fasteners|rivets|pins|screws|studs|bolt\s+holes|(?:bolt|fastener|rivet|row)\s+${HOW_MANY})\b(?!['’])`,
  String.raw`(?:an?|one|\d+|some|(?:a\s+)?(?:few|couple))\s+(?:more|fewer|less|extra|too\s+(?:many|few))(?=\s*(?:[,.?;:]|$|(?:in|on|at|than|would|do|does|will)\b))`,
  String.raw`(?:${BOLT}|rows?|them|holes?)\s+in\s+(?:twos|threes|fours|fives|sixes|pairs)`,
  String.raw`(?:with|has|have|had|having|using|there\s+(?:is|are|was|were))\s+no\s+${SET}|\bno\s+${SET}(?=\s*(?:[,.?;:]|$|at\s+all))`,
  String.raw`(?:bigger|larger|smaller|different|other|another|higher|lower|greater|reduced|increased|odd|even|new|changed)\s+(?:${HOW_MANY}\s+of\s+${SET}|(?:bolt|fastener|rivet|row)\s+${HOW_MANY})`,
  String.raw`(?:${HOW_MANY}\s+of\s+(?:the\s+)?${SET}|(?:bolt|fastener|rivet|row)\s+${HOW_MANY})\s+(?:(?:is|was|were|are|being|gets?|got|goes|went|has\s+been)\s+)?(?:doubled|halved|tripled|trebled|raised|increased|reduced|cut|lowered|changed|up|down)`,
  String.raw`all\s+(?:but|except|bar|save)(?:\s+for)?\s+(?:the\s+)?(?:an?|one|\d+|first|last|end|middle)\b[^,;?.]{0,16}?${SET}`,
  String.raw`(?:second|another|extra|further|additional|2)\s+(?:sets?|lots?|batch(?:es)?|groups?|banks?)\s+of\s+(?:the\s+|these\s+)?${SET}`,
  String.raw`(?:only|just|with|using|have|had|has)\s+(?:(?:only|just)\s+)?(?:some|most|part|a\s+few|a\s+couple|a\s+handful|1|one|half)\s+of\s+(?:the|these|those|its|our)\s+(?:\d+\s+)?${SET}`,
  String.raw`as\s+many\s+(?:${SET}\s+)?(?:over\s+)?again|\bsame\s+${SET}\s+(?:over\s+)?again|\btwice\s+over\b`,
  String.raw`(?<!\b(?:how|that|this|so|as|the|too)\s)(?:many|numerous|lots\s+of|plenty\s+of|loads\s+of|a\s+handful\s+of|a\s+bunch\s+of)\s+${SET}`,
  String.raw`(?:add(?:s|ing|ed)?|drop(?:ping|ped)?|remov(?:e|ing|ed)|tak(?:e|ing|en)\s+(?:out|away|off)|leav(?:e|ing)\s+(?:out|off)|left\s+(?:out|off)|skip(?:ping|ped)?|omit(?:ting|ted)?|delet(?:e|ing|ed)|los(?:e|es|ing|t)|get(?:ting)?\s+rid\s+of|do(?:ing)?\s+(?:away\s+with|without)|give\s+up|minus|without|less)\s+(?:(?:an?|one|the|another|\d+|some|half|every|all|more|few|extra|first|last|end|middle|outer|other|second|third|of|those|these|its)\s+){1,4}${SET}(?!\s+(?:fail|break|yield|shear|carry|tak|see|go|let))`,
  String.raw`(?:tak(?:e|ing)|leav(?:e|ing)|knock(?:ing)?|strip(?:ping)?|pull(?:ing)?)\s+(?:(?:an?|one|the|\d+|some|half|every|all|first|last|end|middle|outer|other|second|third|of)\s+){1,4}${SET}\s+(?:out|away|off)\b`,
  String.raw`${SET}\s+(?:weren't|wasn't|isn't|aren't|(?:were|was|is|are)\s+(?:not|never))\s+(?:there|fitted|in|present|working|used|installed)`,
  String.raw`every\s+(?:other|second|third)\s+${SET}`,
].map((source) => new RegExp(String.raw`\b(?:${source})`, "i"));
const FOLD: Record<string, number> = { single: 1, singly: 1, double: 2, doubly: 2, twin: 2, triple: 3, treble: 3, quadruple: 4, quad: 4 };
/** Another number of bolts or rows than the joint has, said without a count that stands alone, or null. */
function otherCount(text: string, held: Held, failing: boolean): string | null {
  for (const source of RELATIVE) { const said = source.exec(text); if (said) return said[0].trim().replace(/^(?:with|using|has|have|had|having|is|are|was|were)\s+/i, ""); }
  const n = held.count, has = (k: number) => k === n || k === held.total || held.each.includes(k), each = (source: string) => [...text.matchAll(new RegExp(source, "gi"))];
  for (const m of each(String.raw`\bboth\s+(?:of\s+)?(?:the\s+)?(?:(rows|lines)|${BOLT})\b`)) if (m[1] ? n !== 2 : !has(2)) return m[0];
  for (const m of each(String.raw`\b(${Object.keys(FOLD).join("|")})[\s-]+(?:rows?|lines?|(?:bolt|rivet|fasten)(?:ed|s|ing)|bolts?)\b`)) if (FOLD[m[1].toLowerCase()] !== 1 && FOLD[m[1].toLowerCase()] !== n) return m[0];
  for (const m of each(String.raw`\b(?:${BOLT}|rows?|lines?)\s+(?:(?:is|are|was|were|being|gets?|got|goes|go|went)\s+)?(?:cut|down|up|reduced|dropped|increased|raised|lowered|brought|taken|changed)\s+(?:(?:down|up|back)\s+)?to\s+(?:only\s+|just\s+)?(\d+|one)${NO_UNIT}`)) if (!has(/one/i.test(m[1]) ? 1 : Number(m[1]))) return m[0];
  for (const m of each(String.raw`\b(\d+|one)[\s-]+(deep|abreast|in\s+(?:a\s+)?line|behind\s+(?:one\s+another|each\s+other))\b`)) { const k = /one/i.test(m[1]) ? 1 : Number(m[1]); if (/abreast/i.test(m[2]) ? !held.each.includes(k) : k !== n) return m[0]; }
  if (n > 1 || held.total > 1) for (const m of each(String.raw`(?:^|[.;:]\s*|\b(?:and|have|has|had|got|there\s+(?:is|was|were|are)|it\s+(?:is|was|were)|put\s+in|with|use${failing ? "|for|in|on" : ""})\s+)((?:(?:just|only|a|the)\s+)*(?:one|single|lone|solitary)[\s-]+(row|line|${BOLT})(?:\s+of\s+${BOLT}|\s+joint|\s+version)?)(?=\s*(?:[?.,;:]|$|(?:only|alone|across|on\s+its\s+own|by\s+itself|what|how|which)\b))`)) if (/^(?:row|line)$/i.test(m[2]) ? n !== 1 : held.total !== 1) return m[1];
  return null;
}
const PUSH = /\b(?:in|under|with|for)\s+(?:a\s+)?(?:pure\s+)?compression\b|\bcompress(?:ed|ing|es)?\b|\bcompressive\s+(?:load|force)|\bpush(?:ed|es|ing)?\b|\bbuckl\w*/i;
const OTHER_LOAD = /\b(?:fatigue|cycles?|cyclic|bending|bent|torsion|twist\w*|impact|vibrat\w*|sideways|pressure|out[\s-]of[\s-]plane|prying)\b/i;
const AIR = /\b(?:hot|cold|wet|dry|humid(?:ity)?|moist(?:ure)?|soaked|cryogenic|frozen|freezing|aged|corro\w+)\b(?!\s*(?:spot|zone))|\b(?:elevated|service|sub-?zero|different|high|low|higher|lower|room)\s+temperatures?\b/i;
const GLUED = /\b(?:glue[ds]?|gluing|adhesives?|bonded|bonding|weld(?:ed|s|ing)?|epoxied)\b/i;
const TWO_FACES = /\b(?:on|to)\s+(?:both|each|either)\s+(?:sides?|faces?)\b(?!\s+of\s+(?:the\s+)?(?:hole|butt|joint|cut|gap))|\bdouble[\s-]+(?:lap|strap|shear|sided)\b/i;
const ONE_FACE = /\bsingle[\s-]+(?:lap|strap|shear|sided)\b|\bone[\s-]sided\b|\b(?:with|only|just|has|had|using)\s+(?:(?:only|just|a|the)\s+)*(?:one|single)\s+(?:(?:cover|splice|outer|side)\s+)?(?:straps?|plate|cover|cheek)\b|\bon\s+(?:only\s+|just\s+)?one\s+(?:side|face)\b/i;

/** The quantity a number is said of. */
type Quantity = "strip" | "stack" | "bolts at" | "holes at" | "thickness" | "bolt" | "hole" | "covered" | "diameter" | "pitch" | "spacing" | "apart" | "edge" | "side" | "width" | "long" | "modulus" | "tension" | "bearing" | "shear" | "strength" | "concentration" | "relief" | "factor" | "load" | "unknown";
const NAMES: Record<Quantity, string> = { strip: "a strip", stack: "a stack", "bolts at": "bolts at", "holes at": "holes at", thickness: "a thickness", bolt: "a bolt diameter", hole: "a hole", covered: "a hole", diameter: "a diameter", pitch: "a bolt spacing", spacing: "a row spacing", apart: "a spacing", edge: "an end distance", side: "a side distance", width: "a width",
  long: "a length", modulus: "a modulus", tension: "a tension strength", bearing: "a bearing strength", shear: "a shear strength", strength: "a strength", concentration: "a stress concentration", relief: "a relief", factor: "a factor of safety", load: "a load", unknown: "" };
const ADJ = String.raw`(?:[\s-]*(?:¤|thick|diameter|dia\.?|wide|long|cover|splice|middle|cent(?:er|re)|inner|outer|main|side|end|clearance|bolt|new|thin|solid|countersunk|protruding|hex))*[\s-]*`;
const has = (source: string, text: string): RegExpExecArray | null => new RegExp(source, "i").exec(text);

/** What the words right after a length say it is, and what the nearest ones before it say. */
function lengthOf(left: string, right: string): Quantity | null {
  const rowsNear = /\b(?:rows?|lines?)\b/i;
  if (has(String.raw`^[\s-]*(?:in\s+)?(?:thick(?:ness)?|gauge|think)\b`, right)) return "thickness";
  if (has(String.raw`^[\s-]*(?:in\s+)?(?:wide|width)\b|^\s*of\s+width\b`, right)) return "width";
  if (has(String.raw`^[\s-]*strips?\b`, right)) return "strip";
  if (has(String.raw`^[\s-]*(?:stack|grip|sandwich|pack)\b`, right) || /\b(?:grip|stack|sandwich)\b(?:\s+(?:length|height|thickness|of|is|=|at))*\s*$/i.test(left)) return "stack";
  if (has(String.raw`^${ADJ}(?:spacing|pitch)\s+(?:along|lengthwise|in\s+(?:the\s+)?line|between\s+rows|from\s+row)`, right) || has(String.raw`^\s*(?:from\s+)?row\s+to\s+row\b`, right)) return "spacing";
  if (has(String.raw`^\s*cent(?:er|re)s?(?:\s+to\s+cent(?:er|re)s?)?\b(?!\s+(?:${PLATE}|one)\b)`, right)) return "apart";
  if (has(String.raw`^\s*(?:(?:of\s+(?:\w+\s+)?)?(?:left\s+)?(?:behind|beyond|past)|left\s+(?:at|to)|of\s+(?:overhang|margin|end)|overhang)\b`, right)) return "edge";
  if (new RegExp(String.raw`\b(?:${BOLT}|holes?)\s+(?:[a-z]+\s+){0,2}?(?:at|every|back|by|sitting|placed|put)\s*$`, "i").test(left) && !/\bdrilled\b/i.test(left) || new RegExp(String.raw`\b(?:${BOLT}|holes?)\s+(?:(?:is|are|sit|sits|set|sitting)\s+)?$`, "i").test(left) && has(String.raw`^\s*(?:in(?:board|wards?)?(?:\s+from\b|\s*$)|side\s+to\s+side|back\b)`, right)) return /\bholes?\b/i.test(left) ? "holes at" : "bolts at";
  if (has(String.raw`^${ADJ}(?:(?:row)\s+(?:spacing|pitch)|between\s+(?:the\s+|its\s+)?rows)`, right) || has(String.raw`^\s*(?:apart\s+)?(?:along|in\s+(?:the\s+)?line|lengthwise)\b`, right)) return "spacing";
  if (has(String.raw`^${ADJ}(?:(?:bolt|fastener|rivet|hole)\s+)?(?:spacing|pitch|cent(?:er|re)s)\b`, right)) return rowsNear.test(left) && !/\bpitch\b/i.test(right) ? "apart" : /\bpitch\b/i.test(right) ? "pitch" : "apart";
  if (has(String.raw`^\s*(?:apart\s+)?(?:across|between\s+(?:the\s+)?(?:${BOLT}|holes?))`, right)) return "pitch";
  if (has(String.raw`^\s*(?:apart|spaced|between|on\s+cent(?:er|re)s?)\b`, right)) return /\b(?:rows?|lines?)\b(?:\s+(?:(?:is|are|were|was|spaced|set|placed|stay|kept|at|to|only|just|be|being))?)*\s*$/i.test(left) && !/\b(?:of|by)\s+$/.test(left) ? "spacing" : "apart";
  if (has(String.raw`^${ADJ}(?:edge|end)\s+(?:distances?|margins?)`, right) || has(String.raw`^\s*(?:away\s+)?(?:from|to|off|past|beyond|short\s+of)\s+(?:(?!side)[\w'¤-]+\s+){0,6}?(?:ends?|edges?|${BOLT}|holes?)\b`, right)) return "edge";
  if (has(String.raw`^\s*(?:away\s+)?(?:from|to)\s+(?:[\w'¤-]+\s+){0,3}?sides?\b|^${ADJ}side\s+(?:distances?|margins?|edge)`, right)) return "side";
  if (has(String.raw`^${ADJ}(?:(?:bolt|clearance)\s+)?holes?\b`, right)) return "hole";
  if (has(String.raw`^${ADJ}${BOLT}\b`, right)) return "bolt";
  if (has(String.raw`^[\s-]*(?:in\s+)?(?:diameter|dia\b|diam)`, right)) { const of = has(String.raw`^[\s-]*(?:in\s+)?(?:diameter|dia\.?|diam\.?)\s+(${BOLT}|holes?)`, right)?.[1] ?? [...left.matchAll(new RegExp(`${BOLT}|holes?`, "gi"))].at(-1)?.[0]; return !of ? "diameter" : /hole/i.test(of) ? "hole" : "bolt"; }
  if (has(String.raw`^[\s-]*(?:long|length|overlap)\b`, right)) return "long";
  if (has(String.raw`^${ADJ}(?:(?:gauge\s+)?${PLATE}|ones?)\b`, right)) return "thickness";
  const words = [...left.matchAll(new RegExp(String.raw`thick(?:ness)?|gauge|hole\s+(?:diameter|size)|(?:edge|end)\s+(?:distances?|margins?)|side\s+(?:distances?|margins?)|(?:row\s+)?(?:spacing|spaced)|pitch(?:ed)?|gap|width|wide|diameter|holes?|${BOLT}|rows?|ends?|edges?|${PLATE}|overlap|length`, "gi"))].at(-1)?.[0].toLowerCase();
  if (!words) return null;
  if (/thick|gauge/.test(words)) return "thickness";
  if (/^side/.test(words)) return "side";
  if (/distance|margin|^ends?$|^edges?$/.test(words)) return "edge";
  if (/hole/.test(words)) return "hole";
  if (/^row/.test(words)) return "spacing";
  if (/spac/.test(words)) return rowsNear.test(left) ? "spacing" : "apart";
  if (/pitch/.test(words)) return "pitch";
  if (/gap|overlap|length/.test(words)) return "long";
  if (/wid/.test(words)) return "width";
  if (/diameter/.test(words)) return /hole/i.test(left) ? "hole" : "diameter";
  return new RegExp(`^${BOLT}$`).test(words) ? "bolt" : "thickness";
}
function stressOf(left: string, right: string, unit: string): Quantity | null {
  const after = has(String.raw`^${ADJ}(?:in\s+|of\s+|ultimate\s+|for\s+)*(tension|tensile|bearing|shear|modulus|stiffness|stiff)`, right)?.[1]?.toLowerCase();
  const before = [...left.matchAll(/tension|tensile|bearing|shear|modulus|stiffness|\bE\b|strengths?|strong/gi)].map((m) => m[0].toLowerCase()), last = before.at(-1);
  const read = (word: string | undefined): Quantity | null => (!word ? null : /ten/.test(word) && !/strength/.test(word) ? "tension" : /bear/.test(word) ? "bearing" : /shear/.test(word) ? "shear" : /strength|strong/.test(word) ? "strength" : "modulus");
  if (after) return read(after);
  if (/^(?:g|m)/i.test(unit) && !/^m(?:pa|ega)/i.test(unit)) return "modulus"; // GPa and Msi
  if (/strength/.test(last ?? "") && before.length > 1 && /ten|bear|shear/.test(before.at(-2)!)) return read(before.at(-2));
  return read(last) ?? (/^\s*(?:strengths?|strong)/i.test(right) ? "strength" : null);
}

type Token = { from: number; to: number; words: string; value: number; dimension: Dimension | "count" | null; scale: number; unit: string; list: boolean; left: string; right: string; follows: string };
/** The question itself before the phrase a number stands in: "How do the bolts share it" of "... with 20 mm to the end". Its parts are not what the number is said of. */
const QUESTION_BEFORE = /^(?:(?!\b(?:with|if|for|using|given|having|when|where|assuming)\b).)*\b(?:how|what|which|does|do|is|are|will|would|can)\b(?:(?!\b(?:with|if|for|using|given|having|when|where|assuming)\b).)*(\b(?:with|if|using|given|having|when|where|assuming|over)\b(?!.*\b(?:with|if|using|given|having|when|where|assuming)\b).*)$/i;
const TOKEN = new RegExp(String.raw`(?<![\w.])(?<!\d[,/])[-+±−]?\s*(${NUMBER_SOURCE})(?!\d)(?:\s*-?\s*(${UNIT_SOURCE}))?(?![\w/²])`, "gi");
function tokensOf(text: string): Token[] {
  const found = [...text.matchAll(TOKEN)].filter((m) => !/^\s*(?:°|degrees?\b|deg\b|℃|℉|[CF]\b)/i.test(text.slice(m.index + m[0].length)));
  const made = found.map((m): Token => { const [dimension, scale] = (m[2] && unitRead(m[2])) || [null, 1]; return { from: m.index, to: m.index + m[0].length, words: m[0].trim().replace(/\s+/g, " "), value: readNumber(m[1]), dimension, scale, unit: m[2] ?? "", list: false, left: "", right: "", follows: "" }; });
  const cut = (s: string) => s.split(/[;?!:]|\.(?=\s|$)/);
  made.forEach((t, k) => {
    t.left = cut(text.slice(k ? made[k - 1].to : 0, t.from)).at(-1)!.replace(QUESTION_BEFORE, "$1");
    t.follows = cut(text.slice(t.to, made[k + 1]?.from ?? text.length))[0];
    t.right = t.follows.split(/[,(]/)[0];
  });
  for (let k = made.length - 2; k >= 0; k -= 1) { // "10 or 14 mm bolts", "610, 1050 and 350 MPa": one unit and one noun for all
    const t = made[k], next = made[k + 1];
    if (!t.unit && /^\s*(?:,|and|or|&|to|,\s*(?:and|or))\s*$/i.test(text.slice(t.to, next.from))) { Object.assign(t, { dimension: next.dimension, scale: next.scale, unit: next.unit, right: next.right, follows: next.follows, list: true }); next.list = true; }
  }
  for (let k = made.length - 2; k >= 0; k -= 1) if (made[k].dimension === "length" && made[k].unit && made[k + 1].dimension === "length" && /^\s*(?:and|or|&|,|\/|on)\s*$/i.test(text.slice(made[k].to, made[k + 1].from)))
    { Object.assign(made[k], { right: made[k + 1].right, follows: made[k + 1].follows, list: true }); made[k + 1].list = true; if (!made[k + 1].left.replace(/and|or|on|[^a-z]/gi, "")) made[k + 1].left = made[k].left; } // "7 mm and 4 mm plates"
  for (let k = 1; k < made.length; k += 1) if (made[k].list && made[k - 1].list && made[k].unit === made[k - 1].unit && /^[\s,]*(?:and|or|&|to)?\s*$/i.test(made[k].left)) made[k].left = made[k - 1].left;
  return made;
}

const MEASURE = new Set(`the a an is are was were be being and of its it it's we our my this that these those they their each both all every at in on by with across along total applied stated given same still as have has had whole joint load loads loaded pull pulled force tension bearing shear strength strengths modulus stiffness
  thick thickness wide width diameter diameters dia apart pitch spacing spaced edge end ends edges distance distances from to between row rows hole holes size sized factor safety current present existing here made either stress concentration allowable allowables ultimate rated good centres centers strip strips stack grip left behind past beyond back set sitting placed drilled clearance overhang margin side sides per pair which for lines line you if when with given assuming since as under using where`.split(/\s+/));
const PHRASE = /\b(?:if|when|with|for|given|assuming|since|as|at|under|on|of|in|by|having|using|where|and|between)\b((?:(?!\b(?:if|when|with|given|assuming|having|using)\b)[^,;?.¤])*¤[^,;?.]*?)(?=[,;?.]|\s*$|\s+(?:what|which|where|how|does|do|will|would|can|could|who|is|should|carry|carries|take|takes|hold|holds|fail|fails|see|sees|get|gets)\b)/gi;

/** The case a question names that is not this joint, or null where it names none and every word of it was read. */
export function boltedOtherCase(text: string, table: BoltedTable, { report, asks = [], told = [] }: BoltedReading = {}): BoltedOtherCase | null {
  if (told.length === 1 && told[0].trim() === text.trim()) return null; // the very message the joint was stated with
  const held = heldBy(table, report), made = madeOf(held, table, told), named: string[] = [], put = (name: string) => { named.push(name); };
  const failing = !asks.length || asks.some((a) => a === "failure" || a === "modes" || a === "whole"), sharing = asks.some((a) => a === "bolts" || a === "stress" || a === "movement");
  let rest = plain(withoutUnitsAsked(text)).replace(/\bdouble[\s-]*check\w*/gi, "check");

  // the layup, which no bolted joint here holds
  const layup = new RegExp(String.raw`\[[^\]]*\d[^\]]*\]${LAYUP_ENDS}`, "i").exec(rest);
  if (layup) { if (!told.some((t) => t.replace(/\s/g, "").includes(layup[0].replace(/\s/g, "")))) put(`the layup ${layup[0].trim()}`); rest = rest.replace(layup[0], " ¤ "); }

  // materials, each by the part it is said of
  for (const { said, kind, part, from, to, the } of materialsIn(rest, held).reverse()) {
    const sides = part === "all" ? (["inner", "outer", "bolt"] as const) : part === "every" ? SIDES : part === "inner" || part === "outer" || part === "bolt" ? [part] : null;
    const is = (side: BoltedSide | "bolt") => [...made[side]].some((k) => isKind(kind, k)) || (!made[side].size && made.loose.size === 1 && isKind(kind, [...made.loose][0])), loose = [...made.loose].some((k) => isKind(kind, k));
    const own = sides ? sides.every(is) : part === "either" ? SIDES.some(is) || loose : the ? (["inner", "outer", "bolt"] as const).some(is) || loose : (["inner", "outer"] as const).every(is) && (is("bolt") || !made.bolt.size);
    if (!own) put(sides && part !== "all" ? `${said} ${part === "bolt" ? "bolts" : part === "every" ? "plates" : part === "outer" ? held.names.outer.replace(MATERIAL, "").trim() || "outer plate" : held.names.inner.replace(MATERIAL, "").trim() || "inner plate"}` : said);
    rest = `${rest.slice(0, from)}¤${rest.slice(to)}`;
  }

  // which way the bolts are sheared, and what else is another joint in words alone
  const single = held.shear === "single", counts = held.patch ? [held.count] : [held.count];
  if (single && (TWO_FACES.test(rest) || /\b2\s+(?:¤\s+)?(?:(?:cover|splice|outer)\s+)?(?:straps|doublers|patches|covers)\b/i.test(rest))) put("double shear");
  if (held.shear === "double" && ONE_FACE.test(rest)) put("single shear");
  if (PUSH.test(rest)) put("a push");
  if (OTHER_LOAD.test(rest) && !asks.includes("outside")) put("another kind of load");
  if (AIR.test(rest)) put(/temperature/i.test(AIR.exec(rest)![0]) ? "another temperature" : "hot, cold or wet air");
  if (GLUED.test(rest) && !asks.includes("outside")) put("a glued or welded joint");
  if (/\b(?:goes?|going|went|gone|turned|taken)\s+(?:up|down)\b|\b(?:up|down|more|less|higher|lower)\s+by\s+(?:a\s+|an\s+)?(?:half|third|quarter|fifth|tenth)\b/i.test(rest)) put("a change by a share");
  if (GONE.test(rest)) put("a joint with a part missing");
  const count = otherCount(rest, held, failing && !sharing);
  if (count) put(count);
  if (sharing && !failing && report?.at?.what === "applied" && /\b(?:at|just\s+before|right\s+before|up\s+to)\s+(?:the\s+)?(?:failure|failing|breaking|ultimate)\b|\b(?:when|as|before|by\s+the\s+time)\s+(?:it|the\s+(?:joint|bolts?|plates?|straps?))\s+(?:finally\s+|first\s+)?(?:fails?|breaks?|lets?\s+go)\b/i.test(rest)) put("the load it fails at");
  if (named.length) return { named: [...new Set(named)], held: [], ask: null };
  rest = rest.replace(held.shear === "double" ? /\bdouble[\s-]+(?:lap|strap|shear|sided)\b/gi : /\bsingle[\s-]+(?:lap|strap|shear|sided)\b|\bon\s+(?:only\s+|just\s+)?one\s+(?:side|face)\b(?!\s+of)|\bone[\s-]sided\b/gi, "¤").replace(new RegExp(String.raw`\b(?:between|under|by)\s+(?:a\s+pair\s+of|two)\b`, "gi"), "between");

  // the ways of failing, listed, ranked or set out: words of the answer and not of a joint
  rest = rest.replace(/\b(?:one\s+(?:by|after)\s+(?:one|another|the\s+other)|in\s+(?:turn|order)(?:\s+of\s+(?:load|strength|size))?|in\s+(?:ascending|descending|increasing|decreasing)\s+order)\b/gi, " ")
    .replace(/\b(?:break|write|set|lay|list|go|run|walk|talk|take|spell|put|note)(?:ing|s)?\s+(?:me\s+|us\s+|it\s+|them\s+)?(?:down|out|through|over)\b(?=\s+(?:\w+\s+){0,6}?(?:ways?|modes?|mechanisms?|failures?|loads?|checks?|list|how)\b)/gi, "list")
    .replace(/^\s*(?:order|rank|sort|name|tabulate|enumerate|itemi[sz]e)\b/i, "list").replace(/(\b(?:ways?|modes?|mechanisms?|checks?)\b[^?.;]{0,24}?)\b(?:all\s+)?\d+\s+of\s+them\b/gi, "$1")
    .replace(/\b(?:other|different|various|possible|every\s+single|each\s+single)\s+(?=(?:\w+\s+)?(?:ways?|modes?|mechanisms?|failures?)\b)/gi, "");
  if (held.count > 1) rest = rest.replace(/\bone\s+(?:behind|after|in\s+front\s+of)\s+(?:the\s+other|another)\b|\bbehind\s+(?:one\s+another|each\s+other)\b/gi, " ");

  const folds = Object.keys(FOLD).filter((word) => FOLD[word] === held.count).join("|");
  if (folds) rest = rest.replace(new RegExp(String.raw`\b(?:${folds})[\s-]+(?=(?:rows?|lines?|(?:bolt|rivet|fasten)(?:ed|ing))\b)`, "gi"), "");
  rest = rest.replace(new RegExp(String.raw`(?<!\b(?:with|only|just|if|using|had|has|leaves?)\s+(?:(?:only|just|the)\s+)*)\b(first|last|end|middle|inner|outer)\s+(\d+)\s+(rows|${BOLT}|lines)\b`, "gi"), (said, _, n: string, noun: string) => { if (Number(n) > Math.max(held.count, held.total)) put(said.trim()); return noun; });

  // the stack of plates written as one: "4/7/4 mm", "4 mm + 7 mm + 4 mm", "6 on 9 mm"
  const inches = String.raw`\s*(mm|in(?:ch(?:es)?)?)?`, plates = { inner: held.thickness.inner[0], outer: held.thickness.outer[0] };
  rest = rest.replace(new RegExp(String.raw`(?<![\w./-])(\d+(?:\.\d+)?)${inches}(?:\s*([/+-])\s*(\d+(?:\.\d+)?)${inches}\s*\3\s*(\d+(?:\.\d+)?)|\s+on\s+(\d+(?:\.\d+)?))${inches}(?![\w./])(?:\s+(?:stack|sandwich|lay-?up))?`, "gi"), (said, a: string, u1: string | undefined, _join, b: string | undefined, u2: string | undefined, c: string | undefined, d: string | undefined, u3: string | undefined) => {
    const by = u3 ?? u2 ?? u1, scale = by ? (/^mm$/i.test(by) ? 1 : 25.4) : held.mm, [x, y, z] = [a, b ?? d!, c].map((v) => (v === undefined ? NaN : Number(v) * scale)), { inner, outer } = plates;
    if (inner === undefined || outer === undefined) return said;
    if (!(c === undefined ? held.shear === "single" && ((same(x, inner) && same(y, outer)) || (same(x, outer) && same(y, inner))) : held.shear === "double" && same(x, outer) && same(y, inner) && same(z, outer))) put(`plates of ${said.trim()}`);
    return " ¤ ";
  });
  // "a pair of 4 mm straps", where there are two
  if (held.shear === "double") rest = rest.replace(new RegExp(String.raw`\b(?:2|two|both|(?:a|the)\s+pair\s+of|twin)\s+(?=(?:${NUMBER_SOURCE}\s*-?\s*(?:${UNIT_SOURCE})\s+|¤\s+)+(?:straps?|covers?|splices?|doublers?|cheeks?|outer|side)\b)`, "gi"), "");
  rest = rest.replace(new RegExp(String.raw`\b(?:past|beyond|behind|after)\s+the\s+(?:last|end|outer|outermost)\s+(?=(?:${BOLT}|holes?|rows?)\b)`, "gi"), "past the ");

  // a row, a bolt or a line by its number, and parts of all of them
  const past = (n: number, noun: string): boolean => n > (/^(?:rows?|lines?)$/i.test(noun) ? held.count : Math.max(held.count, held.total)) || n < 1;
  rest = rest.replace(new RegExp(String.raw`\b(rows?|${BOLT}|lines?)\s*(?:no\.?|number|#)?\s*(${N})${NO_UNIT}(?!\s*(?:${BOLT}|rows?|lines?|holes?)\b)`, "gi"), (said, noun: string, list: string) => {
    if ((list.match(/\d+/g) ?? []).some((n) => past(Number(n), noun))) put(said.trim());
    return noun;
  });
  rest = rest.replace(new RegExp(String.raw`\b(${ORDINALS.join("|")}|\d+(?:st|nd|rd|th))\s+((?:end\s+|loaded\s+)?)(rows?|${BOLT}|lines?|1)\b`, "gi"), (said, nth: string, _, noun: string) => {
    const n = ORDINALS.indexOf(nth.toLowerCase()) + 1 || parseInt(nth, 10);
    if (past(n, noun)) put(said.trim());
    return noun;
  });
  rest = rest.replace(JUST_ONE, (said, noun: string) => {
    const now = /^(?:row|line)$/i.test(noun) ? held.count === 1 || !held.count : held.total === 1;
    if (!now) put(`one ${noun}`);
    return "with ¤";
  }).replace(new RegExp(String.raw`\b(?:one|single)[\s-]+(?=(?:rows?|lines?|${BOLT})\b)`, "gi"), "").replace(/\bone\s+of\s+the\b/gi, "the");
  rest = rest.replace(new RegExp(String.raw`(?<!\b(?:with|only|just|if|using|had|has|leaves?)\s+(?:(?:only|just|the)\s+)*)\b(?:(which|the|its|those|these)\s+)?(?:(?:first|last|end|middle|inner|outer|outermost|heaviest|worst)\s+)?(\d+)\s+(?:(?:first|last|end|middle|inner|outer|outermost|heaviest|worst|most\s+loaded)\s+(rows|${BOLT}|lines|1s)|of\s+(?:the|its|these|those|our)\s+(?:\d+\s+)?(rows|${BOLT}|lines))\b`, "gi"),
    (said, _which, n: string, a?: string, b?: string) => { const noun = a ?? b ?? "rows"; if (past(Number(n), noun)) put(said.trim()); return `the ${noun}`; });
  // numbers that name nothing of a joint: said back, how the answer is to be given, a limit the answer is held against
  rest = rest.replace(new RegExp(String.raw`\b(?:you|it|card|answer|page|report)\s+(?:said|says?|gave|gives?|showed|shows?|told\s+me|put|wrote)\s+(?:it\s+(?:is|was)\s+)?(?:about\s+)?${NUMBER_SOURCE}(?:\s*-?\s*${UNIT_SOURCE}(?![\w/]))?`, "gi"), "you said")
    .replace(/\b\d+\s+(?:short\s+|separate\s+|quick\s+|other\s+|more\s+)?(?:questions?|things?|sentences?|words?|lines?\s+of\s+text|decimals?(?:\s+places)?|significant\s+(?:figures|digits)|ways?|modes?|numbers?|values?|reasons?|checks?)\b/gi, "some of them")
    .replace(/\(?\b(?:part|question|q|step|case|figure|fig\.?|table)\s*\d+\)?|^\s*\d\s*[).]\s/gi, " ");
  const LIMIT = String.raw`(?:above|over|under|below|more\s+than|less\s+than|greater\s+than|higher\s+than|lower\s+than|at\s+least|at\s+most|beyond|past)`;
  rest = rest.replace(new RegExp(String.raw`\b((?:(?:failure|failing|breaking)\s+load|strength|margin|stress|(?:first|last|second|third|end|middle|worst)\s+(?:${BOLT}|row)(?:'s)?(?:\s+load)?)(?:\s+(?!with\b|if\b|for\b|at\b|of\b)[a-z]+){0,3}\s+)${LIMIT}\s+${NUMBER_SOURCE}(?:\s*-?\s*${UNIT_SOURCE}(?![\w/]))?`, "gi"), "$1");
  if (asks.includes("rules")) rest = rest.replace(new RegExp(String.raw`(?:\b(?:${LIMIT}|min(?:imum)?(?:\s+of)?|the\s+(?:usual|standard|normal)|rule\s+of|needs?|recommended|required)\s+)(\d+(?:\.\d+)?)\s*(?:D|x|times)\b`, "gi"), "the rule");
  if (sharing) rest = rest.replace(/\b(?:take|takes|carry|carries|get|gets|see|sees)\s+(?:(?:more|less)\s+than\s+|about\s+|over\s+|exactly\s+)?(?:a\s+)?(?:half|quarter|third)\s+(?:of\s+)?(?:the|its)\s+(?:whole\s+|total\s+|applied\s+)?load\b/gi, "carry the load");
  if (sharing) rest = rest.replace(/\b(load|force|pull)\s+(?:(?:that\s+)?(?:is|stays)\s+)?left(?=\s*(?:[?.,;]|$)|\s+(?:in|for|after|behind|past)\b)/gi, "$1"); // the load past a bolt
  if (held.shear === "double") rest = rest.replace(/\b(?:on|for|of|in|by)\s+(?:the\s+|one\s+|each\s+)?half(?:\s+(?:of\s+)?(?:the\s+|this\s+)?joint)?\b|\bhalf[\s-]joint\b/gi, " the joint ");
  if (!held.factor.length) rest = rest.replace(/\b(?:with(?:out)?|and)\s+(?:no|any|a)\s+(?:safety\s+factor|factor\s+of\s+safety)\b|\bwithout\s+(?:safety\s+factor|factor\s+of\s+safety)\b/gi, (said) => (/\bno\b|without/i.test(said) ? " " : said));
  const peaks = [...held.concentration.inner, ...held.concentration.outer];
  if (peaks.length && peaks.every((k) => k === 1)) rest = rest.replace(/\b(?:with\s+no|without\s+(?:a\s+|any\s+)?)\s*stress\s+concentrations?\b/gi, " ");
  if ([...held.thickness.inner, ...held.thickness.outer].length === 2 && !same(held.thickness.inner[0], held.thickness.outer[0])) rest = rest.replace(new RegExp(String.raw`\bthe\s+(?:thick(?:er)?|thinn?(?:er)?)\s+(?=${PLATE}\b|one\b)`, "gi"), "the ");

  // ratios of the layout, which have no unit
  const D = held.bolt, ratio = (of: number[], by: number[]) => of.flatMap((a) => by.map((b) => a / b)), t = [...held.thickness.inner, ...held.thickness.outer];
  for (const [source, own] of [[String.raw`(?:w|p|s|pitch|width|spacing)\s*(?:\/|over|to)\s*d(?:iameter)?`, D ? ratio([...held.pitch, ...held.spacing], [D]) : []], [String.raw`(?:e|edge(?:\s+distance)?|end)\s*(?:\/|over|to)\s*d(?:iameter)?`, D ? ratio(held.edge, [D]) : []], [String.raw`d\s*\/\s*t`, D ? ratio([D], t) : []]] as [string, number[]][])
    rest = rest.replace(new RegExp(String.raw`\b${source}\b(?:\s+ratio)?\s*(?:of|=|is|:|at)?\s*(${NUMBER_SOURCE})(?![\w/])`, "gi"), (said, n: string) => { if (!own.some((v) => same(v, readNumber(n)))) put(said.trim()); return "¤"; });

  // every number left, by the quantity it is said of
  const reported = report?.at || report?.failure ? loadsOf(held, table, report, rest, failing) : loadsOf(held, table, undefined, rest, failing);
  let last: Part | null = null, end = 0, out = "";
  for (const token of tokensOf(rest)) {
    const { left, right, value, scale, list, words } = token, base = value * scale;
    if (/[.;?!]\s/.test(rest.slice(end, token.from))) last = null;
    out += rest.slice(end, token.from); end = token.to;
    const own = ownNumber(token);
    if (own === true) { out += "¤"; continue; }
    put(own || words); out += "¤";

    /** True where the joint has it, else how it is named. */
    function ownNumber(tok: Token): true | string {
      const one = (all: number[], by = base): boolean => all.some((v) => same(v, by)), name = (q: Quantity) => (NAMES[q] ? `${NAMES[q]}${/ at$/.test(q) ? "" : " of"} ${words}` : words);
      const kind = tok.dimension, noun = has(String.raw`^(?:[\s-]+(?:equal|equally|¤|identical|separate|complete|more|or\s+so|spaced|staggered|parallel|cover|splice|steel|strap|outer|side|full|(?:bolt|rivet|fastener)(?=\s+(?:rows?|lines?))))*[\s-]+(rows?|lines?|${BOLT}|holes?|${PLATE}|ply|plies|layers?)\b`, tok.right)?.[1];
      if (kind === null && noun && Number.isInteger(value)) return countIs(value, noun, tok) || `${words} ${noun}`;
      if (kind === "percent") return (report?.rows.some((r) => Math.abs(r.share * 100 - value) < 0.6) && sharing) || words;
      if (kind === "times") return words;
      if (kind === "running" || kind === "force") return one(kind === "running" ? reported.running : reported.force) || name("load");
      if (kind === "diameters") { if (!D) return words; const q = lengthOf(left, tok.right) ?? "unknown"; return one(lengths(q === "bolt" || q === "thickness" ? "unknown" : q, null), value * D) || name(q); }
      if (kind === "length") { const q = lengthOf(left, tok.right), part = q === "thickness" || q === "edge" ? thePart(tok) : null; return isHeld(q, part, (side) => (q === "edge" ? held.edges[side] : held.thickness[side]), q === "thickness" ? [] : lengths(q ?? "unknown", part)) || name(q ?? "unknown"); }
      if (kind === "stress") {
        const q = stressOf(left, tok.right, tok.unit), part = thePart(tok) ?? last;
        last = part;
        const of = (side: BoltedSide | "bolt"): number[] => (q === "modulus" ? held.modulusOf[side] : q === "shear" ? held.shearOf[side] : side === "bolt" ? (q === "tension" || q === "bearing" ? [] : [...held.shearOf.bolt, ...(q === null ? held.modulusOf.bolt : [])])
          : q === "tension" ? held.tension[side] : q === "bearing" ? [...held.bearing[side], ...(held.bearing[side].length ? [] : held.tension[side])] : [...held.tension[side], ...held.bearing[side], ...held.shearOf[side], ...(q === null ? held.modulusOf[side] : [])]);
        const anywhere = [...of("inner"), ...of("outer"), ...of("bolt")];
        if (q === null && !part && report) anywhere.push(...report.rows.flatMap((r) => numbers(r.bolt_shear, r.inner?.bearing, r.inner?.average, r.inner?.peak, r.outer?.bearing, r.outer?.average, r.outer?.peak)).map((v) => v * held.stress));
        return isHeld(q, part, of, anywhere) || name(q ?? "strength");
      }
      // a number with no unit: beside a name that has none, or in the joint's own units
      const before = (source: string) => has(String.raw`\b(?:${source})\b['\w\s]*?(?:\s+(?:of|is|was|were|are|at|to|be|being|with)|\s*[=:])*\s*$`, left);
      if (before("k_?te?|stress\\s+concentrations?(?:\\s+factors?)?|concentrations?") || has(String.raw`^\s*stress\s+concentration`, tok.right)) return one([...held.concentration.inner, ...held.concentration.outer], value) || name("concentration");
      if (before("c|relief")) return one(held.relief, value) || name("relief");
      if (before("safety\\s+factors?|factors?\\s+of\\s+safety|f\\.?o\\.?s\\.?|sf|factor") || has(String.raw`^\s*(?:safety\s+factor|factor\s+of\s+safety)`, tok.right)) return one(held.factor, value) || name("factor");
      if (value < 1 && D && held.units.length === "in" && has(String.raw`^${ADJ}${BOLT}\b`, tok.right) || /[/]/.test(words) && has(String.raw`^${ADJ}${BOLT}\b`, tok.right)) return one([D], value * 25.4) || name("bolt");
      if (has(String.raw`^\s*of\s+(?:them|these|those)\b`, tok.right) && Number.isInteger(value)) return value === held.count || value === held.total || held.each.includes(value) || `${words} of them`;
      const since = left.slice(Math.max(...["load", "force", "pull", "tension"].map((w) => left.toLowerCase().lastIndexOf(w)), 0));
      if (before("loads?|force|pull|tension") && !new RegExp(String.raw`\b(?:${BOLT}|${PLATE}|holes?|rows?|pitch|spacing|width|wide|thick\w*|ends?|edges?|distance|diameter)\b`, "i").test(since)) return one([...reported.running.map((v) => v / held.running), ...reported.force.map((v) => v / held.force)], value) || name("load");
      const q = lengthOf(left, tok.right);
      if (q) return one(lengths(q, thePart(tok)), value * held.mm) || name(q);
      return one([...reported.running.map((v) => v / held.running), ...reported.force.map((v) => v / held.force)], value) || "";
    }
    /** Whether the value is what the part has: both of two plates that are named together, one of them where no word tells which. */
    function isHeld(q: Quantity | null, part: Part | null, of: (side: BoltedSide) => number[], anywhere: number[]): boolean {
      const side = (s: BoltedSide | "bolt") => (s === "bolt" ? (q === "modulus" ? held.modulusOf.bolt : q === "shear" || q === "strength" ? held.shearOf.bolt : q === null ? [...held.modulusOf.bolt, ...held.shearOf.bolt] : []) : of(s)).some((v) => same(v, base));
      if (q === "thickness" || (q === "edge" && (held.edges.inner.length || held.edges.outer.length)) || token.dimension === "stress") {
        if (part === "inner" || part === "outer") return side(part) || (q === "edge" && !of(part).length && held.edge.some((v) => same(v, base)));
        if (part === "bolt" && token.dimension === "stress") return side("bolt");
        if (part === "every" && !list) { const stated = SIDES.filter((s) => of(s).length); return stated.length > 0 && stated.every(side); }
        return q === "thickness" || q === "edge" ? SIDES.some(side) : anywhere.some((v) => same(v, base));
      }
      return anywhere.some((v) => same(v, base));
    }
  }
  rest = out + rest.slice(end);
  if (named.length) return { named: [...new Set(named.filter(Boolean))].length ? [...new Set(named.filter(Boolean))] : ["another case"], held: [], ask: null };

  /** The part a number is said of: by the noun right after it, by "for the bolts", or by the nearest one before. */
  function thePart({ left, right }: Token): Part | null {
    const after = has(String.raw`^(${ADJ}(?:${BOLT}|${PLATE}))\b(?!'?\s+(?:ends?|edges?|holes?)\b)`, right) ?? has(String.raw`^[\w\s-]{0,24}?\b(?:for|in|of)\s+((?:the|both|all|each|every)\s+(?:\w+\s+)?(?:${BOLT}|${PLATE}))\b`, right);
    if (after) return partOf(`${/\b(\w+)\s+$/.exec(left)?.[1] ?? ""} ${after[1]}`, held);
    const before = [...left.matchAll(new RegExp(String.raw`(?:\b(?!(?:and|with|if|when|the|by|to|of|what|does|do|how|is|are)\b)[\w'¤]+\s+){0,2}\b(?:${BOLT}|${PLATE})\b`, "gi"))].at(-1);
    return before ? partOf(before[0], held) : null;
  }
  function lengths(q: Quantity, part: Part | null): number[] {
    const thick = part === "inner" || part === "outer" ? held.thickness[part] : [...held.thickness.inner, ...held.thickness.outer], bolt = D ? [D] : [];
    switch (q) {
      case "strip": return [...held.width, ...thick]; case "stack": { const { inner, outer } = held.thickness; return inner.length && outer.length ? [inner[0] + outer[0] * (held.shear === "double" ? 2 : 1)] : []; }
      case "bolts at": return [...bolt, ...held.pitch, ...held.spacing, ...held.edge, ...held.side]; case "holes at": return [...held.hole, ...held.pitch, ...held.spacing, ...held.edge, ...held.side];
      case "thickness": return thick; case "bolt": return bolt; case "hole": case "covered": return [...held.hole, ...held.covered]; case "diameter": return [...bolt, ...held.hole, ...held.covered];
      case "pitch": return held.pitch; case "spacing": return held.spacing; case "apart": return [...held.pitch, ...held.spacing]; case "edge": return held.edge; case "side": return held.side; case "width": return held.width; case "long": return held.long;
      default: return [...thick, ...bolt, ...held.hole, ...held.covered, ...held.pitch, ...held.spacing, ...held.edge, ...held.side, ...held.width];
    }
  }
  function countIs(n: number, noun: string, { left, right, list }: Token): boolean {
    const inAll = /\b(?:in\s+all|total|altogether|overall|all\s+told)\b/i.test(`${left} ${right}`), aRow = /\b(?:per|each|every|a|one)\s+(?:row|line)\b|\bin\s+(?:each|a|every|the)\s+row\b|\bacross\b|\brow\s+(?:has|have|with)\b/i.test(`${left} ${right}`.replace(/\ba\s+line\s+of\b/i, "")) || /\brows?\s+of\s*$/i.test(left);
    if (/^(?:rows?|lines?)$/i.test(noun)) return counts.includes(n) || (inAll && n === 2 * held.count);
    if (new RegExp(`^(?:${BOLT}|holes?)$`, "i").test(noun)) return aRow ? held.each.includes(n) : inAll ? n === held.total || (held.patch && n === 2 * held.total) : /\bin\s+(?:a\s+)?line\b/i.test(right) ? n === held.count : n === held.total || held.each.includes(n) && held.count === 1 || (list && held.each.includes(n));
    if (/^(?:ply|plies|layers?)$/i.test(noun)) return false;
    if (/^(?:straps?|covers?|splices?|doublers?|patch(?:es)?|cheeks?)$/i.test(noun) || /\b(?:cover|splice|strap|outer|side)\b/i.test(right)) return n === (held.shear === "double" ? 2 : 1);
    return n === 2 || (n === 3 && held.shear === "double");
  }

  // a phrase that says only what the joint has is no condition: "if the plate is 7 mm thick", "with the 8 mm bolts"
  const nouns = new RegExp(`^(?:${BOLT}|${PLATE}|middle|cover|splice|outer|inner|cent(?:er|re)|main|side)$`, "i");
  rest = rest.replace(/¤[\s-]*(?:in\s+)?(?:thick(?:ness)?|wide|width|apart|diameter|dia\b)/gi, "¤");
  for (let was = ""; was !== rest;) { was = rest; rest = rest.replace(PHRASE, (said, of: string) => ((of.match(/[a-z']+/gi) ?? []).every((w) => MEASURE.has(w.toLowerCase()) || nouns.test(w.replace(/'s?$/, ""))) ? " " : said)); }

  let words = "";
  const other = namedCase(rest, { sizes: [], layups: [], layupWords: null, plies: () => null, material: () => null, materialWords: null, loads: null, fails: false, also: (left) => { words = left; }, strict: { plain: PLAIN, materials: [] } });
  if (other) return other;
  const ownNames = [held.names.inner, held.names.outer, OWN_WORDS, held.shear === "double" ? "double outers outsides" : "single", held.covered.length ? "cutout opening damage damaged" : "", held.bolt && held.hole.some((h) => !same(h, held.bolt)) ? "clearance" : ""];
  const unread = unreadWords(words.replace(/¤/g, " ¤ "), ownNames, JOINT_PARTS);
  return unread.length ? { named: ["another case"], held: [], ask: null, unread } : null;
}

/** Phrases with a word of change that name no other joint: the answer's own verdict, and which of the parts goes first. */
const PLAIN = [
  /\bhow\s+much\s+(?:more|less|extra)\s+(?:load|stress)\b/gi,
  /\bhow\s+(?:could|can|do|would|should|might)\b[^?.;]*?\b(?:lower(?:ed)?|reduced?|raised?|improved?|evened)\b/gi, // what would help, which the answer itself says
  /\bwithout\s+(?:it\s+|anything\s+|(?:the|any|either|its|an?)\s+(?:joint|bolts?|plates?|straps?|patch|skin|holes?)\s+)?(?:yield|fail|break|crack|exceed|go|pass|reach|shear|tear|let|com)\w*/gi,
  /\b(?:if|when|once|before|as|until)\s+(?:it|this|that|(?:the|each|either|an?)\s+(?:joint|bolts?|plates?|straps?|patch|skin|load|rows?))\s+(?:does\s+|has\s+|is\s+|finally\s+|starts?\s+(?:to\s+)?)?(?:yield|fail|break|crack|tear|shear|gives?\b|goes\b|let)\w*(?:\s+(?:first|way|go))?/gi,
  /\b(?:carr(?:y|ies)|takes?|holds?|bears?|gets?|sees?|has)\s+(?:the\s+)?(?:more|less|higher|lower|greater|larger|smaller|highest|lowest)\s+(?:load|share|stress|part)s?\b/gi,
];

/** The loads that are the joint's own: the one stated, the one the values are at, the one on each bolt, and where the question is of failure the load it fails at. */
function loadsOf(held: Held, table: BoltedTable, report: BoltedReport | undefined, text: string, failing: boolean): { running: number[]; force: number[] } {
  const running = numbers(at(table, "applied.load"), report?.at?.load, ...(failing ? [report?.failure?.load, report?.safety?.allows, ...(report?.checks.map((c) => c.load) ?? [])] : [])).map((v) => Math.abs(v) * held.running);
  const total = numbers(at(table, "applied.force"), at(table, "applied.strip"), report?.at?.force, (report?.at as { strip_force?: number } | null | undefined)?.strip_force, ...(Array.isArray(table.rows) ? table.rows.map((r: { bolt_load?: number }) => r.bolt_load) : []), ...(report?.rows.map((r) => r.bolt_load) ?? [])).map((v) => Math.abs(v) * held.force);
  const widths = held.width, force = [...total, ...running.flatMap((v) => widths.map((w) => v * w))], along = [...running, ...numbers(at(table, "applied.force")).flatMap((v) => widths.map((w) => (v * held.force) / w))];
  const halves = held.shear === "double" && /\bhalf\b/i.test(text), whole = report?.half && /\b(?:whole|full|both\s+halves)\b/i.test(text), more = (all: number[]) => [...all, ...(halves ? all.map((v) => v / 2) : []), ...(whole ? all.map((v) => v * 2) : [])];
  return { running: more(along), force: more(force) };
}

// ----------------------------------------------------------------------------------------------- what the chat says

/** The joint an answer is for, in a few of its own values. Each length is one the joint holds, under what it is there: the spacing across the load, the plate's width and the rows'
 * spacing along the load are told apart, and none is worked out from another. */
export function boltedWorkedWords(table: BoltedTable, report?: BoltedReport): string {
  const held = heldBy(table, report), { length } = held.units, of = (v: number) => `${shown(v / held.mm, 4)} ${length}`, load = numbers(at(table, "applied.load"))[0], force = numbers(at(table, "applied.force"))[0], plates = SIDES.flatMap((s) => (held.thickness[s].length ? [`${held.names[s] || (s === "inner" ? "one plate" : "the other")} ${of(held.thickness[s][0])}`] : []));
  const rows = Array.isArray(table.rows) ? table.rows as { bolts?: unknown; spacing?: unknown }[] : [], bolts = numbers(...rows.map((r) => r.bolts)), counted = bolts.length > 0 && bolts.length === rows.length, alike = counted && bolts.every((n) => n === bolts[0]);
  const many = !counted ? null : alike ? `${bolts[0]} bolt${bolts[0] === 1 ? "" : "s"}` : `${listed(bolts.map(String))} bolts`;
  const pitch = numbers(at(table, "layout.pitch")).map((v) => v * held.mm)[0], width = report && report.strip.width === null ? undefined : numbers(at(table, "layout.width")).map((v) => v * held.mm)[0]; // a width the solver had no use for is not said
  const gaps = numbers(...rows.slice(0, -1).map((r) => r.spacing)).map((v) => v * held.mm), apart = [...new Set(gaps)]; // the last row's own spacing leads to no other row
  return [held.patch ? "a bolted patch" : held.shear === "double" ? "double shear" : held.shear === "single" ? "single shear" : null, ...plates, held.count ? `${held.count} row${held.count === 1 ? "" : "s"}${held.patch ? " each side" : ""}${held.bolt ? ` of ${many ? `${many} of ${of(held.bolt)}` : `${of(held.bolt)} bolts`}` : ""}` : held.bolt ? `${of(held.bolt)} bolts` : null,
    pitch === undefined ? null : alike && bolts[0] === 1 ? (width === undefined ? `${of(pitch)} of width to each bolt` : null) : `${of(pitch)} apart across the load`, width === undefined ? null : `${of(width)} wide`,
    gaps.length && gaps.length === rows.length - 1 ? `rows ${apart.length > 3 ? `${of(Math.min(...apart))} to ${of(Math.max(...apart))}` : listed(apart.map(of))} apart` : null,
    load !== undefined ? `load ${shown(load)} ${held.units.load}` : force !== undefined ? `load ${shown(force)} ${length === "in" ? "lb" : "N"}` : null].filter(Boolean).join(", ");
}
/** The line beside an answer's number that says which joint it was worked for: written from the joint worked and never from the message, so a question of
 * another joint that the reader above misses is still told from the one the number is for. */
export const boltedSolvedLine = (table: BoltedTable, report: BoltedReport): string => `Solved for: ${boltedWorkedWords(table, report)}.`;
/** A change as it can be typed, at a value the joint does not have. */
function exampleChange(table: BoltedTable): string {
  const held = heldBy(table, undefined), { length } = held.units;
  return held.bolt ? `make the bolts ${shown(held.bolt / held.mm + (length === "in" ? 1 / 16 : 2), 4)} ${length}` : "make the bolts bigger, with their size";
}
/** What the chat says of a question of another joint: which joint the result is for, and how to have the other one worked. */
export function boltedOtherCaseLines(other: BoltedOtherCase, table: BoltedTable, report?: BoltedReport): { heading: string; lines: string[] } {
  const worked = `The joint worked: ${boltedWorkedWords(table, report)}.`, example = exampleChange(table);
  if (other.unread?.length) return { heading: "Is this about the joint as it was worked?", lines: [`${listed(other.unread.slice(0, 3).map((word) => `“${word}”`))} could not be read as part of a question about the joint worked, so no number is given: it may describe another joint.`, worked,
    `If you mean this joint, ask again without ${other.unread.length === 1 && !/\s/.test(other.unread[0]) ? "that word" : "those words"}. For another one, ask for the change with its value (“${example}”), then ask again.`] };
  const named = [...new Set(other.named.filter((name) => name !== "another case"))];
  return { heading: "This result is for the joint as it was worked", lines: [named.length ? `Nothing here is worked for ${listed(named)}, so no number on the page answers that.` : "The question names another case, and no number on the page answers that.", worked,
    `To find out, ask for that change with its value (“${example}”), then ask again.`] };
}

/** Words of a factor of safety, a margin, or a strength made lower. */
const LEFT_OFF = /\b(?:factors?|margins?|safety|reserve|reduc\w*|lower\w*|knock\w*|derat\w*|less|half|halv\w*|percent|weak\w*|fos|sf)\b|%/i;
const ofANumber = (part: UnreadPart): boolean => part.reason === "not_used" || part.reason === "held_already" || part.reason === "no_factor";
/** The numbers a question only says back, which are no part of it left unused: the notes on them are dropped once the question is found to name this joint.
 * A factor, a margin or a strength made lower is never among them. */
export const saidBack = (part: UnreadPart): boolean => ofANumber(part) && /\d|\b(?:one|two|three|four|five|six|seven|eight|nine|ten|twelve)\b/i.test(part.quote) && part.settled_by !== "factor"
  && !LEFT_OFF.test(part.quote);
/** What of a message held back stays not counted in the answers after it: a factor of safety, a margin or a lowered strength, never another size or material. */
export const stillOpen = (part: UnreadPart): boolean => ofANumber(part) && LEFT_OFF.test(part.quote);
