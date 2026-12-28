/** Whether a question asked beside a result is asked of another case than the one solved: another size, load, layup or material ("what is
 * the failure load if the width is 15 mm?"). The result on the page answers nothing asked of it, so the chat says which case the result
 * is for and how to solve the one asked about, in fixed words (ADR-0099 amendment 18). A value stated back as the result has it is no
 * other case, and a load named in a question of failure is compared where that question is answered (ADR-0099 amendment 12). */
import { ONCE_FAILED, changeSupposed } from "./changed-part";
import { askedLevel, levelInFigures, namesLevel, unitOf, unitsInFigures, withoutFactors, withoutLevel } from "./asked-level";
import { alike, asksOfNow, LENGTH_MM, listed, namedCase, same, type HeldSize, type OtherCase } from "./named-case";
import { ownLoading, type OwnLoading } from "./plate-loading";
import { leavesOut, noRunLine, otherDirection, otherLoading } from "./other-loading";
import { asksAtLevel, asksFailure, asksVerdict, holeOf, loadingOf } from "./result-failure";
import { answerOf } from "./studio-answer";
import { asksWhy } from "./result-why";
import { asksWorking } from "./result-working";
import { IMPORTED_KIND, type Fields } from "./studio-api";
import { libraryOptions, unitLabels, unitsOf, type StudioForm } from "./studio-form";
import { parseLayup, readMessage } from "./studio-chat";
import { leftUnread } from "./way-pulled";

/** What the result on the page was solved with, as far as the result itself says it: a size by its row in `unit` (the coupon's own length unit
 * where none is given), each ply's angle, the material as the result names it (null where it names none), and the applied value and its
 * reaction, in N or mm. What it does not say is never taken as the same, and the setup on the page never stands in for it: it may have
 * been changed since, and the change not run (ADR-0099 amendment 25). */
export type SolvedCase = { sizes: Record<string, number>; angles: number[]; loads: { dimension: "force" | "length"; base: number }[]; unit?: string; material?: string | null;
  /** Whether elements of a size, in `unit`, are the ones it was solved with, as its own mesh tells. */ meshedAt?: (size: number) => boolean;
  /** How its title says the grips hold it ("coupled"). */ grips?: string;
  /** The result says it has no hole, so a question of one is of another case. */ noHole?: boolean;
  /** What the setup on the page now says that this result was not solved with (`notRun`), so "does it hold now?" asks of that. */ notRun?: string[];
  /** What a message stated since and the setup did not take (`stillUnset`), by its rows' names: "now" asks of that too. */ refused?: string[];
  /** The kind of loading the result was solved in, by its own test; null for a plate or an imported model, whose loads are its own. */ loading?: string | null;
  /** What a plate or an imported model was loaded with; null for a coupon, or where its result does not say. */ own?: OwnLoading | null;
  /** The load and the reaction at the first ply failure, which a question of why says back; none where the result holds no answer of it. */ failsAt?: { dimension: "force" | "length"; base: number }[] };
export type { OtherCase };

/** What the result on the page was solved with, read from the result alone: the width and length of its own mesh and its element size, the
 * plies, the material, tabs, span and hole its title names, its load and reaction. Null with no result. */
export function solvedCase(fields: Fields | null): SolvedCase | null {
  if (!fields) return null;
  const sizes: Record<string, number> = {};
  const { mesh, coupon } = fields, plies = mesh.ply_thickness, { applied, reaction } = fields.summary;
  if (plies?.length) {
    sizes.thickness = plies.reduce((a, b) => a + b, 0);
    if (plies.every((t) => same(t, plies[0]))) sizes.ply_thickness = plies[0];
  }
  // the title's words are the fea package's own; an imported file's heading is its author's, and states no size, material or hole of its mesh
  const title = coupon?.kind === IMPORTED_KIND ? null : /^[^:]*:\s+(.+)$/.exec(coupon?.title ?? "")?.[1] ?? null, box = extent(mesh.nodes);
  if (box) [sizes.width, sizes.length] = box; // a coupon lies along y, as every model of this page is drawn
  for (const [key, words] of [["tab_length", "tabs"], ["span", "span"], ["hole_diameter", "hole"]]) {
    const read = new RegExp(String.raw`(\d[\d.]*)\s*(?:mm|in)\s+${words}\b`).exec(title ?? "");
    if (read) sizes[key] = Number(read[1]);
  }
  const grips = /\b([a-z]+) grips\b/.exec(title ?? "")?.[1];
  const noHole = holeOf(fields) === false, meshed = elementsOf(fields, !noHole);
  if (meshed) sizes.element_size = meshed.size;
  const inBase = (stated: [unknown, unknown][]) => stated.flatMap(([value, unit]): SolvedCase["loads"] => {
    const read = unitOf(String(unit));
    return read && (read[1] === "force" || read[1] === "length") ? [{ dimension: read[1], base: Math.abs(Number(value)) * read[2] }] : [];
  });
  const answer = answerOf(fields), first = answer?.earliest;
  const loads = inBase([[applied.value, applied.unit], [reaction.value, fields.labels.force ?? ""]]);
  const failsAt = answer && first && first.applied !== null ? inBase([[first.applied, answer.appliedUnit], ...(first.reaction !== null ? [[first.reaction, answer.forceUnit] as [unknown, unknown]] : [])]) : [];
  return { sizes, failsAt, angles: mesh.angles ?? [], loads, unit: fields.labels.length ?? undefined, material: title ? /^(.*?)\s*(?:\[|\d[\d.]*\s*(?:mm|in)\s+thick\b)/.exec(title)?.[1] || null : null,
    meshedAt: meshed?.fits, noHole, loading: loadingOf(fields), own: ownLoading(fields), ...(grips ? { grips } : {}) };
}

/** The size of a flat mesh across and along; null for none, or one bent in space. */
function extent(nodes: readonly number[][]): [number, number] | null {
  if (!nodes.length || nodes.some((n) => n.length > 2 && n[2] !== nodes[0][2])) return null;
  const across = (axis: number): number => { let low = Infinity, high = -Infinity; for (const n of nodes) { low = Math.min(low, n[axis]); high = Math.max(high, n[axis]); } return high - low; };
  return [across(0), across(1)];
}

/** The element size a flat mesh was built at, from its node rows along two edges: the package cuts each stretch between two lines into a whole
 * number of elements, so a size asked is the one solved where it gives each stretch the count it has. `size` is the spacing of the
 * longest stretch. Beside a hole the rows follow the hole, so only the stretches at the ends are read. */
function elementsOf(fields: Fields, holed: boolean): { size: number; fits: (size: number) => boolean } | null {
  const { nodes, quads } = fields.mesh, box = extent(nodes);
  if (!box || !quads.length || !box[0] || !box[1]) return null;
  const corners = [...new Set(quads.flatMap((quad) => quad.slice(0, 4)))].map((i) => nodes[i]), near = 1e-6 * Math.max(...box);
  const stretches = [0, 1].flatMap((axis) => {
    const edge = corners.reduce((low, n) => Math.min(low, n[1 - axis]), Infinity);
    const at = corners.filter((n) => n[1 - axis] - edge < near).map((n) => n[axis]).sort((a, b) => a - b), runs: { step: number; count: number }[] = [];
    for (let i = 1; i < at.length; i++) {
      const step = at[i] - at[i - 1], last = runs.at(-1);
      if (last && Math.abs(last.step - step) < 1e-4 * step) last.count++; else runs.push({ step, count: 1 });
    }
    return holed && runs.length > 2 ? [runs[0], runs[runs.length - 1]] : runs;
  });
  if (!stretches.length) return null;
  // a plate's stretch is cut at the nearest whole number; a coupon's may have one row more, for a row at its middle or round its hole
  const more = fields.coupon.kind === "plate" && !holed ? 0.5 : 1, long = stretches.reduce((a, b) => b.step * b.count > a.step * a.count ? b : a);
  return { size: long.step, fits: (size) => size > 0 && stretches.every(({ step, count }) => { const asked = step * count / size; return asked >= count - more - 1e-3 && asked <= count + 0.5 + 1e-3; }) };
}

/** `say`: the size as a change every reader of the setup reads, "#" for the value. */
const SIZES: { key: string; name: string; say: string | null; noun: string; after: string }[] = [
  { key: "ply_thickness", name: "ply thickness", say: "use # plies", noun: String.raw`ply\s+thickness|plies\s+(?:of|are|were)|each\s+ply\s+(?:is|was|were)`, after: String.raw`(?:thick\s+)?pl(?:y|ies)\b(?!\s*\d)` },
  { key: "thickness", name: "thickness", say: null, noun: String.raw`(?<!ply\s)(?<!tab\s)thickness`, after: "thick(?!\\s+pl)" },
  { key: "tab_length", name: "tab length", say: "use # tabs", noun: String.raw`tab\s+length|tabs\s+(?:of|are|were)`, after: String.raw`(?:long\s+)?tabs?\b` },
  { key: "element_size", name: "element size", say: "use # elements", noun: String.raw`(?:element|mesh)\s+size|elements\s+(?:of|are|were)`, after: String.raw`(?:elements?|mesh)\b` },
  { key: "hole_diameter", name: "hole diameter", say: "use a # hole", noun: String.raw`hole(?:'s)?\s+(?:diameter|size)|hole\s+(?:of|is|was|were)`, after: String.raw`(?:diameter\s+|wide\s+)?hole\b` },
  { key: "span", name: "span", say: "use a # span", noun: "(?<!load\\s)span", after: "span" },
  { key: "width", name: "width", say: "make it # wide", noun: "width", after: "wide(?!\\s+hole)|width" },
  { key: "length", name: "length", say: "make it # long", noun: "(?<!tab\\s)length(?!\\s+at)", after: "long(?!\\s+tab)" },
];

const OTHER_TEST = /\b(?:in|under|as)\s+(?:pure\s+)?(compression|bending|shear|tension)\b/i;
const TEST_WORD: Record<string, RegExp> = { compression: /compress/i, bending: /bend/i, shear: /shear/i, tension: /tension/i };
const expanded = (form: StudioForm): number[] => {
  const plies: number[] = [];
  for (let n = 1; form[`ply_${n}`] !== undefined; n++) if (form[`ply_${n}`].trim()) plies.push(Number(form[`ply_${n}`]));
  return form.symmetric === "yes" ? [...plies, ...[...plies].reverse()] : plies;
};

/** A bare number is a size only beside a word of a size. */
const SIZED = /^\s*\S*(?:width|length|thickness|span|size|diameter)/i;

// ------------------------------------------------------- the phrases with a number, or a word of change, that name no case of a coupon

/** A number; `N` is one that begins there and not inside another, so that a row of them is tried once. */
const DIGITS = String.raw`(?:\d{1,3}(?:\s\d{3})+|\d+)(?:[.,]\d+)*`, N = String.raw`[-+−±]?(?:(?<!\d)(?<!\d[.,])|(?=\d{1,3}\s\d{3}))${DIGITS}`, LIST = String.raw`${N}(?:\s*(?:(?<=\d),(?=\D|\d{1,3}\s\d{3})|(?<!\d),|and|or|&)\s*(?:and\s+)?[-+−±]?${DIGITS})*`, LEN = String.raw`(?:mm|cm|m|millimet(?:er|re)s?|in|inch(?:es)?)\b`;
/** The units an answer is given in: a stress, a strain, a force, a length, a share. */
const ANSWER_UNIT = String.raw`(?:[kmg]?pa|[km]?si|k?n(?:\/mm(?:²|\^?2)?)?|lbf?s?|kips?|mm|cm|in(?:ch(?:es)?)?|%|percent|per\s+cent|microstrain|µε|με)(?![\w/])`;
const SIZE_WORD = String.raw`(?:width|length|long|wide|thick(?:ness)?|diameter|span|hole|tabs?|size)`;
const PLAIN = [
  // a ply, an element, a node, a direction or a component by its number
  /\b(?:pl(?:y|ies)|layers?|laminas?|laminae|elements?|elems?|els?|nodes?|interfaces?)\s*(?:no\.?|numbers?|#)?\s*\d+(?!\.\d|\s*(?:mm|cm|inch|%)(?!\w))(?:\s*(?:,|and|or|to|through|vs\.?|versus|&|[-–])\s*(?:and\s+|or\s+)?(?:ply\s+|element\s+|node\s+)?\d+(?!\.\d|\s*(?:mm|cm|inch|%)(?!\w)))*/gi,
  /#\s*\d+/g,
  /\b(?:sigma|epsilon|tau|gamma|stress|strain|direction|axis|mode|principal|step|increment|frame|figure|table|page)[\s-]*[1-3]{1,2}\b(?!\s*(?:[.,]\d|%|mm\b|[kmg]?pa\b|k?n\b))/gi, /[στεγ]\s*[1-3₁₂₃]{1,2}/gi,
  /\b(?:astm\s+)?d\s?\d{4}\b/gi, /\b[1-3](?:\s*-\s*[1-3])?[\s-]+(?:directions?|axis|axes|plane)\b/gi,
  /\b1\s+(?:ply|layer|element)\b(?!\s+(?:thick|laminate|coupon))/gi,
  // how the answer is given
  /\b(?:the\s+)?(?:top|first|last|worst|largest|highest|lowest|biggest|smallest|next|other|bottom|outer|inner|middle)\s+\d+\b(?!\s*(?:mm|cm|in|%|[kmg]pa|k?n)\b)/gi,
  /\b(?:the\s+)?\d+\s+(?:largest|highest|lowest|biggest|smallest|worst|most|decimals?|decimal\s+places|digits?|significant|sig\s*figs?|sentences?|lines?|words?|numbers?|values?)\b/gi,
  // a place
  new RegExp(String.raw`${N}\s*${LEN}\s+(?:(?:away|out|along|in|up|down|across|inside|outside|left|right|further|above|below)\s+)?(?:from|off|away|above|below|along|across|into|up|down|past|beyond|inside|outside|left|right|before|after|to\s+the|in\s+from)\b`, "gi"),
  new RegExp(String.raw`\b[xyz]\s*(?:=|of|is|at)?\s*${N}\s*(?:${LEN})?`, "gi"),
  new RegExp(String.raw`\(\s*${N}\s*(?:${LEN})?\s*[,;]\s*${N}\s*(?:${LEN})?\s*\)`, "gi"),
  /\b\d+\s*o['’]?\s?clock\b/gi, new RegExp(String.raw`${LIST}\s*(?:radii|radius|diameters?)\b`, "gi"), new RegExp(String.raw`${LIST}\s*(?:°|deg(?:ree)?s?)\s+(?:from|to|off|round|around)\b`, "gi"),
  new RegExp(String.raw`(?<=\b(?:around|round|edge|rim)\b[^?;]*\bat\s+)${LIST}\s*(?:°|deg(?:ree)?s?\b)`, "gi"), new RegExp(String.raw`(?<=\b(?:line|path|across|along)\b[^?;]*\bat\s+)${LIST}\s*${LEN}`, "gi"),
  // a number the answer is compared with, never one of a size or of a load applied
  new RegExp(String.raw`(?<!${SIZE_WORD}\s+(?:(?:of|is|was|were|goes)\s+)?|\b(?:for|at|with|under|if)\s+(?:(?:a|the|any)\s+)?(?:loads?|pulls?|forces?)\s+(?:(?:is|of|goes|was)\s+)?)\b(?:above|over|more\s+than|greater\s+than|higher\s+than|bigger\s+than|larger\s+than|exceed\w*|beyond|below|less\s+than|lower\s+than|smaller\s+than|at\s+least|at\s+most|up\s+to|reach(?:es)?|near(?:ly)?|close\s+to|within)\s+(?:the\s+)?${N}\s*(?:${ANSWER_UNIT})?(?!\s*(?:${SIZE_WORD}|pl(?:y|ies)|pull|load))(?![\w/])`, "gi"),
  new RegExp(String.raw`(?<=\b(?:reaction|force)\s+(?:\w+\s+){0,2}?)under\s+${N}\s*(?:${ANSWER_UNIT})?(?![\w/])`, "gi"),
  new RegExp(String.raw`\bunder\s+${N}\s*(?:[kmg]?pa|[km]?si|%|percent)(?![\w/])`, "gi"),
  new RegExp(String.raw`(?<=^\s*(?:is|are)\b[^?]{0,30}\bpl(?:y|ies)\s+at\s+|(?:^|[,.;?]|\bso)\s*(?:is|are|was)\s+)${N}\s*(?:[kmg]?pa|[km]?si|%)(?![\w/])`, "gi"),
  new RegExp(String.raw`${N}\s*(?:${ANSWER_UNIT})\s+means?\b`, "gi"),
  // a number of the answer said back: "is it 1200 MPa?", "why is the reaction 16 kN?", "how did you get 0.83?", "the 16.2 kN reaction"
  new RegExp(String.raw`(?<=(?:^|[,.;:?!]|\b(?:so|and|but|why|how|then|ok|okay))\s*(?:is|was|are|were|isn['’]?t|does|did|how\s+(?:did|do|does|is|was)|where\s+(?:did|do|does))\s+(?:(?!(?:with|for|at|under|if|using|of|by|on|when|from|${SIZE_WORD})\b)[a-z'’-]+\s+){1,6}(?:of\s+)?(?:about\s+|around\s+|only\s+|as\s+(?:high|low|large|small|much)\s+as\s+)?)${N}\s*(?:${ANSWER_UNIT})?(?!\s*(?:${SIZE_WORD}|pl(?:y|ies)|pull|load|coupon))(?![\w/])`, "gi"),
  new RegExp(String.raw`(?<=(?<!\b(?:if|when|once|where|until|after|with)\b[^,?]{0,60})\b(?:stress(?:es)?|strain|index|margin|answer|value|result)\b(?:(?!\b(?:if|when|once|where|until|after|with|for)\b)[^,?]){0,40}\b(?:is|was)\s+(?:about\s+|only\s+)?)${N}\s*(?:${ANSWER_UNIT})?(?![\w/])`, "gi"),
  new RegExp(String.raw`\b(?:the|that|this|your|those)\s+${N}\s*(?:${ANSWER_UNIT})?\s+(?:stress|strain|index|margin|figure|value|number|result|reaction|deflection|modulus|stiffness|answer)\b`, "gi"),
  /\b(?:how\s+(?:did|do)\s+(?:you|we)\s+(?:get|find|reach|work\s+out)|where\s+(?:does|did|do))\s+(?:the\s+|that\s+)?[-+−]?\d[\d.,]*\s*(?:[kmg]?pa|[km]?si|k?n|lbf?|mm|in|%)?(?![\w/])/gi,
  // words of change that change nothing: what a ply carries, what a stress does, another place of the same result
  /\b(?:the\s+)?(?:upper|lower)\s+(?:pl(?:y|ies)|layers?|surface|half|face|side)\b/gi,
  /\b(?:carr(?:y|ies|ying)|tak(?:e|es|ing)|bears?|sees?|gets?)\s+(?:the\s+|much\s+|a\s+lot\s+)?(?:more|less|higher|lower|greater)\s+load\b/gi,
  /\bhow\s+much\s+(?:more|extra|additional|higher|greater)(?:\s+(?:load|force|pull|tension))?\b/gi,
  /\bdifferent\s+(?=(?:in|from|for|between|at|on|than|to|across|through|when|and|there|here)\b)|\b(?:another|(?:the\s+|a\s+)?different)\s+(?:pl(?:y|ies)|layers?|elements?|nodes?|values?|components?|spots?|points?|locations?|criteri(?:on|a)|theor(?:y|ies)|directions?|angles?|stress(?:es)?|numbers?|units?|ways?)\b/gi,
  /\b(?:is|are|does|do|keeps?|starts?|stress(?:es)?|strains?)\s+(?:\w+\s+){0,3}?(?:increasing|reducing|moving|lowering|raising)\b/gi,
  /\b(?:is|are|was)\b[^?,;]{0,60}\b(?:twice|half|double)\s+(?:as\s+\w+\s+as|(?:the|that)\s+(?:stress|strain|value|one|of|in))\b/gi,
  /\bwith\s+an?\s+(?:number|value|unit|plot|table|picture|sentence|words?|formula|line|yes|simple|short|star|stress|strain|tsai|hashin|max\w*)\b/gi,
];
/** A place said as a share of a size; in a question of a load or a stiffness, which has no place, it is the size itself changed. */
const SHARED_PLACE = /\b(?:half|a\s+quarter|a\s+third)\s+(?:of\s+)?(?:the|its)\s+(?:length|width|height|gauge(?:\s+length)?|thickness|way)\b/gi;
const NO_PLACE = /\b(?:loads?|reaction|modulus|stiffness|strength|carry|hold)\b/i;
/** A load named in a question of failure, which that question's answer compares with the load solved (ADR-0099 amendment 12). */
const LEVELS = [
  /\b(?:loads?|pull|force)\s+(?:\w+\s+){0,3}?(?:up|down|more|less|higher|lower|increased|raised|reduced|decreased|cut)\s+by\s+\d[\d.]*\s*(?:%|percent|per\s+cent)/gi,
  /\b(?:if\s+)?(?:the\s+|that\s+)?(?:limit\s+|proof\s+|ultimate\s+)?(?:loads?|pull|force)\s+(?:(?:is|was|were|are|gets?)\s+)?(?:doubled|tripled|halved|doubles|triples)\b/gi,
  /\bif\s+(?:(?:i|we|you|it|this)\s+)?(?:double|triple|halve|doubled|tripled|halved)\s+(?:the|that|its)\s+(?:load|pull|force)\b/gi,
  /\b(?:if\s+|when\s+)?(?:the\s+)?(?:loads?|pull|force)\s+\d[\d.]*\s+times\s+the\s+load\b/gi, // "the load goes up by half", as `levelInFigures` writes it
  /(?:\b\d[\d.]*\s*(?:times|x|×)|\b(?:one|two|three|four|five|ten)\s+times|\b(?:twice|half|double|triple|(?:one\s+and\s+a\s+half|a\s+half)\s+times)|\b\d[\d.]*\s*(?:%|percent|per\s+cent)(?:\s+of)?)\s+(?:the\s+|that\s+|this\s+|its\s+|as\s+)?(?:(?:limit|proof|ultimate|design|applied|present|current|same)\s+)?(?:loads?|limit|ultimate|pull|force|tension|much|more|less|higher|lower)(?:\s+(?:load|pull|force))?\b/gi,
  /\b(?:with\s+|and\s+)?(?:an?\s+)?(?:safety\s+factor|factor\s+of\s+safety|factor\s+of(?=\s*\d)|fos|sf)\s*(?:of|=|is)?\s*\d[\d.]*/gi, /\b\d[\d.]*\s+(?:safety\s+factor|factor\s+of\s+safety)\b/gi,
];

/** "If I pull it", "if it is loaded to ¤": the case solved, where nothing is left after it but the load or the level that was read. "If I pull
 * it harder", "with a notch", "off centre" is another case, and so is any word left there that this page does not know. */
const PULLING = /\bif\s+(?:(?:i|we|you|it|it['’]?s|it\s+is|it\s+was|this\s+is|the\s+(?:nose|ends?|grips?|coupon|specimen|strip)\s+(?:is|are|was|were))\s+)?(?:pull(?:ed)?|load(?:ed)?|appl(?:y|ied)|stretch(?:ed)?|push(?:ed)?|(?:the\s+)?(?:applied\s+)?(?:load|pull|force)\s+(?:is|was|were|goes(?:\s+up)?|gets?|reaches|becomes|rises))(?:\s+(?:it|this|up|to|at|with|by|on|the\s+coupon|the\s+load))*(?=(?:[\s¤]|\d[\d.,]*\s*(?:[kM]?N|lbf?|kips?|mm|cm|in)\b(?!\/))*(?:$|[?.!]|[,;:]?\s*(?:then\s+)?(?:do|does|did|will|would|can|could|is|are|what|which|where|why|how)\b))/gi;
/** Beside a plate of one load, or one moved edge, with its own axis too, and its own sign where one is written: "if I pull it along y". */
const ownAxis = (own: OwnLoading): string => String.raw`(?:along|in)\s+(?:the\s+)?${own.sign < 0 ? "[-−]" : String.raw`\+`}?${own.axis}\b(?:[\s-]+direction\b)?`;
const pullingAlong = (own: OwnLoading): RegExp => new RegExp(PULLING.source.replace(String.raw`(?=(?:[\s¤]|`, () => String.raw`(?:\s+${ownAxis(own)})?(?=(?:[\s¤]|`), "gi");
/** "With a load along y" beside a plate loaded along y, and "with no load along x": the case solved, where nothing is left behind it. */
const withOwnAxis = (own: OwnLoading): RegExp => {
  const load = String.raw`(?:load|force${own.kinds.includes("tension") ? "|pull" : ""})`, is = String.raw`(?:an?\s+${load}\s+${ownAxis(own)}|no\s+(?:load|pull|force)\s+(?:along|in)\s+(?:the\s+)?(?!${own.axis})[xyz]\b(?:[\s-]+direction\b)?)`;
  return new RegExp(String.raw`\b(?:with|under)\s+${is}(?:\s*,?\s*(?:and|but)\s+(?:with\s+)?${is})*(?=\s*(?:$|[?.!]|[,;:]?\s*(?:then\s+)?(?:do|does|did|will|would|can|could|is|are|what|which|where|why|how)\b))`, "gi");
};

/** A length beside a word of movement is the pull itself, before it ("the end moves 1 mm") or after it ("for 1 mm of pull"). */
const MOVES = String.raw`(?:pull(?:ed)?|stretch(?:ed)?|displacement|displaced|extension|extended|elongation|elongated|applied|(?:ends?|grips?|jaws?|crosshead)\s+(?:is\s+|are\s+)?mov(?:es?|ed|ing)|(?:force|load|reaction)\s+(?:gives?|causes?|produces?|(?:to|does\s+it\s+take\s+to)\s+(?:give|get|reach)))(?:\s+(?:it|this))?(?:\s+by)?`;
const MOVED = String.raw`(?:of\s+)?(?:(?:applied\s+)?(?:pull|stretch|displacement|extension|elongation|travel)|applied)\b`;
/** A share in words: of the load it is a level; one the reader of levels does not read is still no word to pass over. */
const SHARE_LEFT = /\b(?:an?|one|two|three|four|five|six|seven|eight|nine|ten|\d+)[\s-]+(?:half|third|quarter|fifth|sixth|seventh|eighth|ninth|tenth|twelfth)s?\b/i;

/** A share of what the part bears, said with no word of load: "nine tenths of what it carries now". */
export const SHARE_OF_IT = new RegExp(String.raw`(?:${SHARE_LEFT.source}|\bhalf)\s+(?:of\s+)?(?:what|that|this|it|now)\b`, "i");
/** A load written with a letter, "0.75P": the result holds no P, so the page works out nothing at it and says so in the engineer's words. */
export const LETTERED = /(?<![\w./,^-])\d+(?:[./]\d+)?\s?[x×*·]?\s?P(?![\w/-])(?!\s*(?:bend|=))/;
/** The text with a laminate written without its brackets put in them, and two or three sizes written as one ("25 x 250 mm") said apart. */
function toldApart(text: string, now: number[]): string {
  const bracketed = (stack: string): string => {
    const turned = /s$/i.test(stack), written = `[${stack.replace(/\s*s$/i, "").replace(/\s+/g, "")}]`, read = parseLayup(written);
    // half of a symmetric laminate names the whole of it: "the 45/0/-45/90 coupon"
    return read ? `${written}${turned || (read.plies.length > 2 && alike([...read.plies, ...[...read.plies].reverse()], now)) ? "s" : ""}` : stack;
  };
  return text
    .replace(/\b(im\d\w?|as4c?|t\d{3,4}\w{0,2})\s?-\s?(\d{4})\b/gi, "$1/$2")
    .replace(/\b(?:lay-?up|stack(?:ing(?:\s+sequence)?)?|laminate|material)\s+(?:is|was|were|of|being|=|:)\s*(?=\[|\w*\d)/gi, "")
    .replace(/(?<![\w/.[+±−-])[-+−±]?\d{1,2}(?:\s*\/\s*(?:±|\+\/-|[-+−])?\d{1,2}(?!\d))+(?:\s*s\b)?(?!\s*(?:deg\w*|°)?\s*-?\s*(?:pl(?:y|ies)|layers?|interfaces?)\b)(?![\w/.\]])/gi, bracketed)
    .replace(/(?<![\w.])(\d[\d.]*)\s*(mm|cm|in)?\s*(?:x|×|by)\s*(\d[\d.]*)\s*(mm|cm|in)?(?:\s*(?:x|×|by)\s*(\d[\d.]*)\s*(mm|cm|in)?)?(?![\w.])/gi, (whole, a: string, ua, b: string, ub, c: string | undefined, uc) => {
      const unit = uc ?? ub ?? ua ?? "", [wide, long] = Number(a) <= Number(b) ? [a, b] : [b, a];
      return whole.trim() && `width ${wide} ${unit} length ${long} ${unit}${c ? ` thickness ${c} ${unit}` : ""} `;
    });
}

/** The case a question names that is not the one solved, or null where it names none. Every number and every change in words counts, save
 * the phrases above: a value the result was not solved with is never answered from it (ADR-0099 amendment 20). */
export function otherCase(typed: string, form: StudioForm, solved: SolvedCase | null = null): OtherCase | null {
  // beside a result the setup on the page stands in for nothing the result does not say: it may hold a change that was not run
  const now = solved ? solved.angles : expanded(form), text = toldApart(unitsInFigures(levelInFigures(typed)), now);
  // "the largest stress with a safety factor of 3" asks of a stress: the factor's own name makes it no question of failure
  const unit = solved?.unit ?? unitLabels(unitsOf(form)).length, own = LENGTH_MM[unit] ?? 1, fails = asksFailure(text) && (asksFailure(withoutFactors(text)) || asksAtLevel(text)), about = asksWhy(text) || asksWorking(text);
  const nameOf = (id: string) => libraryOptions.find((m) => m.id === id)?.name ?? id;
  const material = solved ? solved.material ?? null : form.library ? nameOf(form.library) : null, loads = solved?.loads ?? [];
  const level = askedLevel(text), compared = fails && level.quantities.length > 0;
  const pulls = loads.filter((l) => l.dimension === "length").map((l) => l.base);
  const sizes: HeldSize[] = SIZES.map((size) => {
    const has = solved ? solved.sizes[size.key] ?? NaN : Number(form[size.key]?.trim() || NaN), known = Number.isFinite(has), mesh = size.key === "element_size";
    return { name: `${mesh ? "an" : "a"} ${size.name}`, noun: size.noun, after: size.after, units: LENGTH_MM, own: unit, bare: SIZED,
      // a coupon pulled with no hole takes one only as an open-hole test: said alone, the hole would be left out of the run
      say: size.key === "hole_diameter" && solved?.noHole && solved.loading === "tension" ? "make it an open-hole tension test with a # hole" : size.say,
      now: known ? [has * own] : [], words: known ? mesh ? `elements of about ${Number(has.toPrecision(3))} ${unit}` : `a ${size.name} of ${Number(has.toPrecision(4))} ${unit}` : size.key === "hole_diameter" && solved?.noHole ? NONE : null,
      ...(mesh && solved?.meshedAt ? { fits: (value: number) => solved.meshedAt!(value / own) } : {}) };
  });
  const across = sizes.filter((size) => size.name === "a width" || size.name === "a length").flatMap((size) => size.now);
  if (!compared) sizes.push({ name: "a pull", noun: MOVES, after: MOVED,
    say: null, units: LENGTH_MM, own: unit, bare: /(?!)/, now: pulls, words: pulls.length ? `a pull of ${Number((pulls[0] / own).toPrecision(4))} ${unit}` : null });
  sizes.push({ name: "a size", noun: "(?!)", after: String.raw`(?:coupon|specimen|strip|sample|laminate|plate)\b`, say: null, units: LENGTH_MM, own: unit, bare: /(?!)/, now: across, words: null });
  const angles = [...new Set(now.map(Math.abs))], counts = Array.from({ length: now.length }, (_, i) => i + 1).join("|"), angle = String.raw`[-+−±]?(?:\+\/-)?\s*(?:${angles.join("|")})\s*(?:°|deg(?:ree)?s?\b)?`;
  // a factor of safety in a question of failure is judged, or asked again, where that question is answered (amendment 22): its number names no case
  const loading = solved ? solved.loading ?? null : /\b(tension|compression|bending|shear)$/i.exec(form.test ?? "")?.[1] ?? null;
  const plate = loading ? null : solved?.own ?? null, kinds = loading ? [loading.toLowerCase()] : plate?.kinds ?? [];
  const flat = now.length > 0 && now.every((a, i) => a === now[now.length - 1 - i]); // symmetric: a pull along it bends nothing
  // a page that says no loading of its own cannot tell whether "if I pull it" or "if I push it" is the way it was solved: only a level there is compared
  const way = kinds.length > 0 || namesLevel(level) || !/\b(?:pull|push|stretch)/i.test(text);
  // "half the pressure" of a coupon that is pulled is half its load: a multiple of the load as it stands names no other loading
  const said = level.words !== null && !level.quantities.length ? text.replace(/\b(the|this|that|its)\s+pressure\b/gi, "$1 load") : text;
  // and the words of the one level it was read at are that answer's too, so only what the reader left is looked through for another case
  const compare = (): OtherCase | null => namedCase(fails ? withoutLevel(withoutFactors(text)) : text, {
    sizes, layups: [now], layupWords: now.length ? `the layup [${now.join("/")}]` : null, layupAsk: (words) => `change the layup to ${words}`,
    plies: (written) => {
      const stack = parseLayup(written);
      return stack && (stack.symmetric ? [...stack.plies, ...[...stack.plies].reverse()] : stack.plies);
    },
    material: () => {
      const library = readMessage(text, unitsOf(form)).rows.library;
      return library ? { name: nameOf(library), same: material !== null && plainName(nameOf(library)) === plainName(material), ask: `change the material to ${nameOf(library)}` } : null;
    },
    materialWords: material,
    also: (rest, put) => {
      const asked = said.replace(/,?\s*\bnot\s+(?:in|under)\s+(?:bending|tension|compression|shear|torsion)\b/gi, ""); // "in tension, not in bending"
      const other = kinds.length ? otherLoading(asked, kinds, flat) ?? (plate ? otherDirection(said, plate.axis, plate.sign) : null) : null;
      if (other) put(other, loading ?? plate?.words ?? null, null);
      const test = other || kinds.length ? null : OTHER_TEST.exec(rest)?.[1].toLowerCase(); // a result that says no loading of its own
      if (solved?.noHole && CUT.test(text.replace(new RegExp(NO_HOLE.source, "gi"), "")) && !SIZED_HOLE.test(text)) put("a hole", NONE, null);
      if (solved?.sizes.hole_diameter !== undefined && (ANOTHER_HOLE.test(text) || MORE_HOLES.test(text))) put("another hole, one somewhere else, or one filled, patched or loaded", `an open hole of ${solved.sizes.hole_diameter} ${unit} at the centre`, null);
      if (solved?.sizes.hole_diameter !== undefined && NO_HOLE.test(text)) put(NONE, `a hole of ${solved.sizes.hole_diameter} ${unit}`, null);
      if (test && (/\b(?:modulus|stiffness)\b/i.test(rest) || (fails && /\b(?:load|strength|carry|force)\b/i.test(rest))) && (solved || !TEST_WORD[test].test(form.test ?? ""))) put(test, solved ? null : form.test?.trim() || null, null);
      if (/¤\s+per\s+(?!cent\b)[a-z]/i.test(rest)) put("a load per something the result does not hold", null, null); // "2 kN per ply": never the 2 kN alone
      if (!namesLevel(level) && ((fails && SHARE_LEFT.test(rest)) || SHARE_OF_IT.test(rest))) put("another load", null, null);
      const lettered = LETTERED.exec(typed);
      if (lettered) put(`a load of ${lettered[0]}`, null, null);
      if (/\b(?:extra|additional|fewer)\s*(?:¤|\d|pl(?:y|ies)\b|layers?\b)/i.test(rest)) put("another layup", null, null);
    },
    loads,
    // a question of why or of the working says the result's own load as it was read off the page, rounded; another one is another
    // case. One of why it fails may say the load its first ply fails at
    fails, own: about && level.quantities.every((q) => [...loads, ...(/\b(?:fail|break|broke)/i.test(text) ? solved?.failsAt ?? [] : [])].some((l) => l.dimension === q.dimension && Math.abs(l.base - q.base) <= 0.03 * l.base)),
    strict: { gap: "¤", materials: [material ?? "", ...(material ? [/7781|glass/i.test(material) ? "glass" : "carbon"] : [])],
      // the level first, then what stands around it, before any other plain word is taken out and could hide what was left
      plain: [...(solved?.noHole ? [new RegExp(NO_HOLE.source, "gi")] : solved?.sizes.hole_diameter !== undefined && plainlyAHole(text) ? [THE_HOLE] : []), ...(fails || about ? [...(namesLevel(level) ? LEVELS : []), ...(way ? [plate?.axis ? pullingAlong(plate) : PULLING] : [])] : []), ...(plate?.axis ? [withOwnAxis(plate)] : []), ...PLAIN, ...(leavesOut(text, kinds, flat) ? [/\bwithout\s+the\s+\w+/gi] : []), ...(fails || NO_PLACE.test(text) ? [] : [SHARED_PLACE]),
        ...(angles.length ? [new RegExp(String.raw`(?<![\w./])${angle}(?:\s*(?:,|\/|and|or|vs\.?|&)\s*(?:(?:[-+−±](?:\+\/-)?|\+\/-)\s*)?(?:${angles.join("|")})(?:\s*(?:°|deg(?:ree)?s?\b))?)*\s*-?\s*(?:pl(?:y|ies)|layers?|laminas?|laminae|directions?|fib(?:er|re)s?|orientations?|ones)\b`, "gi"),
          new RegExp(String.raw`(?<![\w./])[-+−±]?(?:${angles.join("|")})\s*(?:°|deg(?:ree)?s?\b|['’]?s\b)(?!\s*[cf]\b)`, "gi"),
          new RegExp(String.raw`\b(?:the|a|which|worst|every|each|any|all)\s+[-+−±]?(?:${angles.join("|")})(?=\s*(?:[?.,;]|$|and\b|or\b|is\b|are\b|fails?\b|cracks?\b|at\b|near\b))`, "gi")] : []),
        ...(counts ? [new RegExp(String.raw`\b(?:the|these|those|which|all|both|in|of|its)\s+(?:${counts})\s+(?:pl(?:y|ies)|layers?)\b`, "gi"), new RegExp(String.raw`\b${now.length}[\s-]*(?:pl(?:y|ies)|layers?)\b`, "gi")] : [])] },
  });
  const unread = (): OtherCase | null => { const words = solved && (!fails || ONCE_FAILED.test(text)) ? changeSupposed(typed, `${material ?? ""} ${solved.grips ?? ""}`) : null; return words && { named: ["another case"], held: [], ask: null, unread: words }; };
  // a change said in words the page knows, "with a force of 12 kN", "if 12 kN is put on it", is the load it judges and no other case; on a page
  // that says no loading of its own a pull with a load is left to the answer, which compares it or says it cannot tell
  const apart = compare(), unsure = apart !== null && (fails || asksVerdict(text)) && /^(?:another case|[\d.,]+ (?:x|×|times))$/i.test(apart.named.join());
  const read = apart === null ? unread() : unsure && !leftUnread(typed, { ...(kinds.length ? { kinds, axis: plate?.axis, sign: plate?.sign } : { kinds: namesLevel(level) ? ["tension"] : [] }), hole: solved?.noHole ? false : solved?.sizes.hole_diameter === undefined ? null : true }).length ? null : apart;
  // "does it hold now?" after a change that was not run asks of the change, whatever else it leaves unsaid
  const vague = !read || read.named.every((name) => name === "another case" || name === "another size" || name === "another layup" || name === "another load");
  const waiting = solved?.notRun?.length ? solved.notRun : undefined;
  const refused = solved?.refused?.length ? solved.refused : undefined, asks = vague && asksOfNow(text) ? waiting ?? refused : undefined;
  const other = asks ? { named: asks, held: [], ask: null, waiting, refused } : read && (waiting || refused) ? { ...read, waiting, refused } : read;
  return other && plate ? { ...other, plate: true } : other;
}
const CUT = /\b(?:hole[sd]?|notch(?:es|ed)?|cut-?\s?outs?|slots?|slotted|openings?)\b/i;
const NONE = "a model with no hole";
const MORE_HOLES = /\b(?:two|three|four|five|six|several|many|multiple|more|second|another|extra|[2-9])\s+(?:[\d.]+\s*(?:mm|cm|in)\s+)?(?:more\s+)?holes?\b/i;
/** "with a hole" of a result that has one. It is the case solved only where the rest of the message is a plain question in these words, so
 * nothing else can be said of the hole, in its own clause or in a sentence after it ("with a hole? It is near the edge", "when it is
 * filled"): with any other word the message is another case. */
const THE_HOLE = /\bwith\s+an?\s+hole\b/gi;
const PLAINLY_ASKED = new RegExp(String.raw`^(?:\s|[?.,!']|\b(?:(?:does|will|would|can|is|do)\s+(?:it|the\s+coupon|this|this\s+coupon)|(?:what|how\s+much|which)\s+(?:is\s+the\s+)?(?:failure\s+|breaking\s+|largest\s+|highest\s+|peak\s+)*(?:loads?|force|stress(?:es)?|strain|strength|pl(?:y|ies)|displacement|factor\s+of\s+safety|reaction)`
  + String.raw`|(?:does|will|can|would)|it|the\s+coupon|and|hold|holds|fails?|break|breaks|carry|take|first|at|still|safe|ok|strong\s+enough)\b)*$`, "i");
const plainlyAHole = (text: string): boolean => { const rest = text.replace(THE_HOLE, " "); return rest !== text && PLAINLY_ASKED.test(rest) && !/[?.!;]\s*\S/.test(rest.trim()); };
/** The hole of the result supposed somewhere else, or with something done to it or put in it: "with the hole near the grip", "with a 6 mm
 * hole 3 mm from the edge", "when the hole is patched". The hole worked is an open one at the coupon's centre. */
const ANOTHER_HOLE = new RegExp(String.raw`\b(?:with|if|when|once|having|for)\s+(?:the\s+|its\s+|an?\s+|this\s+|that\s+)?(?:\S+\s+){0,3}?holes?\b(?:\s+of\s+[\d.]+\s*(?:mm|cm|in(?:ch(?:es)?)?)?)?,?\s*(?:(?:that|which)\s+)?(?:(?:is|was|were|are|gets?|being|has\s+been)\s+)?`
  + String.raw`(?:(?:then|now|also|moved|placed|put|drilled|made)\s+)*(?:(?:filled|plugged|patched|repaired|bonded|bushed|sleeved|bolted|pinned|riveted|loaded|reinforced|countersunk|moved|shifted|elongated|oval|square|slotted)\b|off[\s-]?cent(?:er|re)|`
  + String.raw`(?:and|with|holding|carrying)\s+(?:an?|the|its)\s+(?:bolt|pin|rivet|fastener|bush(?:ing)?|plug|patch|insert|crack|second|other)\b|(?:near(?:er)?(?:\s+to)?|by|beside|close(?:r)?\s+to|next\s+to|up\s+against|towards?|at|in|under|on)\s+(?:the\s+|an?\s+|one\s+|each\s+|either\s+|both\s+)(?:\w+\s+)?(?:edges?|grips?|tabs?|corners?|ends?|sides?)\b(?!\s+of\s+(?:(?:the|a|its|each|every|that|this)\s+)?(?:\S+\s+){0,2}?(?:hole|pl(?:y|ies)|layers?)\b)|not\s+(?:in|at|on)\s+the\s+(?:middle|cent(?:er|re))|\d[\d.]*\s*(?:mm|cm|in|inch(?:es)?)\s+(?:from|off|away|nearer|closer))`, "i");
/** A hole whose size is said, which is compared as the size it is. */
const SIZED_HOLE = new RegExp(String.raw`\d\s*-?\s*(?:mm|cm|in(?:ch(?:es)?)?|millimet(?:er|re)s?)?[\s-]*(?:diameter\s+|wide\s+)?hole\b|\bhole(?:'s)?\s+(?:diameter\s+|size\s+)?(?:of|is|was|were)?\s*\d`, "i");
/** The coupon said to have no hole. */
const NO_HOLE = /\b(?:without|with\s+no|has\s+no|had\s+no|no)\s+(?:the\s+|a\s+|any\s+)?(?:hole|notch|cut-?\s?out|slot|opening)\b/i;
const plainName = (name: string): string => name.toLowerCase().replace(/[^a-z0-9]/g, "");

/** One line for under an answer read from the result shown, of what the setup says that it was not solved with; null where there is none. */
export const notRunLine = (words: string[]): string | null => (words.length ? `The setup on the page now says ${listed(words)}. That has not been run.` : null);
/** One line of what a message stated and the setup did not take, so an answer is not read as holding for it. */
export const refusedLine = (names: string[]): string | null => (names.length ? `Your message also stated ${listed(names.map((name) => `the ${name}`))}, which was not applied. No answer here is for it.` : null);

/** What the chat says of a question asked of another case: what the result is for, and the change to say, where the setup can be changed. */
export function otherCaseLines(c: OtherCase, readOnly: boolean): { title: string; lines: string[] } {
  if (c.waiting && c.named === c.waiting) return { title: "The change has not been run", lines: [`The result on the page was solved before the setup said ${listed(c.waiting)}, so no number on the page answers that.`, "Run the setup, then ask again.", ...(c.refused ? [refusedLine(c.refused)!] : [])] };
  if (c.refused && c.named === c.refused) return { title: "The change was not applied", lines: [`Your message stated ${listed(c.refused.map((name) => `the ${name}`))}, which the setup did not take, so no number on the page answers that.`, "The chat above says why. To ask of the case solved, leave the change out of the question."] };
  if (c.unread) return { title: "Is this about the case solved?", lines: [`${listed(c.unread.slice(0, 3).map((words) => `“${words}”`))} could not be read as part of a question about the case solved, so no number is given: it may describe another one.`,
    `If you mean the case solved, ask again without those words. For another one, ${readOnly ? "set it up as a new run" : "change the setup and run it"}, then ask again.`, ...(c.waiting ? [notRunLine(c.waiting)!] : []), ...(c.refused ? [refusedLine(c.refused)!] : [])] };
  const none = noRunLine(c.named, c.plate);
  return { title: c.held.length ? `This result is for ${listed(c.held)}` : "This result is for the setup as it was solved",
    lines: [`Nothing here is solved for ${listed(c.named)}, so no number on the page answers that.`,
      none ?? (readOnly ? "What is open is kept as it was solved. Set the case up as a new run, then ask again."
        : c.ask ? `To find out, say “${c.ask}”, then ask again.` : "To find out, change the setup and run it, then ask again."),
      ...(c.waiting ? [notRunLine(c.waiting)!] : []), ...(c.refused ? [refusedLine(c.refused)!] : [])] };
}
