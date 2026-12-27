/** Whether a question asked beside a result is asked of another case than the one solved: another size, load, layup or material ("what is
 * the failure load if the width is 15 mm?"). The result on the page answers nothing asked of it, so the chat says which case the result
 * is for and how to solve the one asked about, in fixed words (ADR-0099 amendment 18). A value stated back as the result has it is no
 * other case, and a load named in a question of failure is compared where that question is answered (ADR-0099 amendment 12). */
import { askedLevel, unitOf } from "./asked-level";
import { NUMBER_SOURCE, readNumber } from "./numbers";
import { asksFailure } from "./result-failure";
import { asksWhy } from "./result-why";
import { asksWorking } from "./result-working";
import type { Fields } from "./studio-api";
import { libraryOptions, unitLabels, unitsOf, type StudioForm } from "./studio-form";
import { parseLayup, readMessage } from "./studio-chat";

/** What the result on the page was solved with, as far as the page holds it: a size by its row in the coupon's own length unit, each ply's
 * angle, and the applied value and its reaction, in N or mm. What is not held is never taken as the same. */
export type SolvedCase = { sizes: Record<string, number>; angles: number[]; loads: { dimension: "force" | "length"; base: number }[] };
/** `named`: what the question names and the result does not have; `held`: the same of the result, where known; `ask`: the change as a
 * request with a run, where the page can word it. */
export type OtherCase = { named: string[]; held: string[]; ask: string | null };

/** What the result on the page was solved with: the sizes in use, as the setup check lists them, the plies of its own mesh, and its load
 * and reaction. Null with no result. */
export function solvedCase(fields: Fields | null, inUse: Record<string, string>): SolvedCase | null {
  if (!fields) return null;
  const sizes = Object.fromEntries(Object.entries(inUse).map(([key, value]) => [key, Number(value)]).filter(([, value]) => Number.isFinite(value)));
  const plies = fields.mesh.ply_thickness, { applied, reaction } = fields.summary;
  if (plies?.length) {
    sizes.thickness = plies.reduce((a, b) => a + b, 0);
    if (plies.every((t) => same(t, plies[0]))) sizes.ply_thickness = plies[0];
  }
  const loads = [[applied.value, applied.unit], [reaction.value, fields.labels.force ?? ""]].flatMap(([value, unit]) => {
    const read = unitOf(String(unit));
    return read && (read[1] === "force" || read[1] === "length") ? [{ dimension: read[1], base: Math.abs(Number(value)) * read[2] }] : [];
  });
  return { sizes, angles: fields.mesh.angles ?? [], loads };
}

const LENGTH_MM: Record<string, number> = { mm: 1, millimeters: 1, millimetres: 1, cm: 10, m: 1000, in: 25.4, inch: 25.4, inches: 25.4 };
const LENGTH = String.raw`(${NUMBER_SOURCE})\s*-?\s*(millimet(?:er|re)s|mm|cm|m|inch(?:es)?|in)?(?![\w/])`;
const IS = String.raw`(?:\s+(?:of|is|was|were|are|be|being|becomes?|equals?|to|about|only|just|exactly|at)|\s*[=:])*\s*`;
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
const same = (a: number, b: number): boolean => Math.abs(a - b) <= 0.005 * Math.max(Math.abs(a), Math.abs(b));

/** A comparison of the answer with a number ("is it above 10 kN?") names no load of its own. */
const COMPARED = /\b(?:above|over|more\s+than|greater\s+than|higher\s+than|exceed\w*|beyond|below|less\s+than|lower\s+than|reach\w*)\s+[-−]?\d/i;
/** "if" as "whether" ("tell me if it holds"), and a condition that is only the answer's own verdict ("if it fails, where?"). */
const WHETHER = /\b(?:tell\s+me|see|know|check|ask|wonder(?:ing)?|sure|say|show\s+me)\s+if\b/i;
const VERDICT = /^\s*(?:it|this|that|the\s+\w+|any\s+ply|ply\s+\d+|so|not|any|possible)?\s*(?:does(?:n't)?|will|is|was|not)*\s*(?:fails?|failed|failing|breaks?|holds?|cracks?|passes|safe|ok|so|not|any|possible)?\s*[,?.!]*\s*(?=$|[,;]|\b(?:which|what|where|when|how|why|at)\b)/i;
const CONDITION = /\b(?:if|suppos(?:e|ing)|assum(?:e|ing)|imagin(?:e|ing))\b(.*)$/i;
/** A size, a stiffness or a share changed in words, with no value to compare. */
const RESIZED = /\b(?:narrower|wider|longer|shorter|thicker|thinner|stiffer|(?:half|twice|double|triple)\s+(?:as\s+|the\s+|its\s+)?(?:wide|long|thick|width|length|thickness)|(?:width|length|thickness|hole|span)\s+(?:is\s+|was\s+|were\s+)?(?:halved|doubled|tripled))\b/i;
const OTHER_MATERIAL = /\b(?:made\s+(?:of|from|in|out\s+of)|with|in|for|of|from|were|was|using)\s+(?:an?\s+)?(alumini?um|steel|titanium|(?:[es]-?)?glass(?:\s*\/\s*epoxy)?|kevlar|aramid|flax|boron)\b/i;
const OTHER_TEST = /\b(?:in|under|as)\s+(?:pure\s+)?(compression|bending|shear|tension)\b/i;
const TEST_WORD: Record<string, RegExp> = { compression: /compress/i, bending: /bend/i, shear: /shear/i, tension: /tension/i };
/** The pull stated with the coupon between ("pull it 2 mm"), which the reader of levels leaves alone. */
const PULLED = new RegExp(String.raw`\b(?:pull|stretch|load|push)(?:ed|ing)?\s+(?:it|this|the\s+\w+)\s+(?:by\s+|to\s+|with\s+|at\s+)?(${NUMBER_SOURCE})\s*-?(mm|cm|in(?:ch(?:es)?)?|k?N|lbf?)\b`, "i");
/** Another case said with no value: something in another's place, or taken away, or the air it is in. */
const REPLACED = /\b(?:instead|rather\s+than|in\s+place\s+of)\b|\bwithout\s+(?:the\s+|any\s+|its\s+)?(?:tabs?|hole|notch|grips?|bevel)\b|\b(?:hot|cold|wet|humid)\b(?!\s*(?:spot|zone))/i;
const HOT = /(?:-|−)?\d+(?:\.\d+)?\s*(?:°\s*[CF]\b|degrees?\s+(?:C\b|F\b|celsius|fahrenheit)|℃|℉)/;

const expanded = (form: StudioForm): number[] => {
  const plies: number[] = [];
  for (let n = 1; form[`ply_${n}`] !== undefined; n++) if (form[`ply_${n}`].trim()) plies.push(Number(form[`ply_${n}`]));
  return form.symmetric === "yes" ? [...plies, ...[...plies].reverse()] : plies;
};
const alike = (a: number[], b: number[]): boolean => a.length === b.length && a.every((v, i) => ((v - b[i]) % 180 + 180) % 180 === 0);

/** The case a question names that is not the one solved, or null where it names none. */
export function otherCase(text: string, form: StudioForm, solved: SolvedCase | null = null): OtherCase | null {
  const unit = unitLabels(unitsOf(form)).length, own = LENGTH_MM[unit] ?? 1;
  const named: string[] = [], held: string[] = [], asks: (string | null)[] = [];
  let read = 0, rest = text; // how many values the question states, the same as the result's or not; the text with those taken out
  const put = (name: string, now: string | null, ask: string | null) => { named.push(name); if (now) held.push(now); asks.push(ask); };

  for (const size of SIZES) {
    const m = new RegExp(String.raw`\b(?:${size.noun})${IS}${LENGTH}`, "i").exec(rest) ?? new RegExp(String.raw`(?<![\w.])${LENGTH}[\s-]*(?:${size.after})`, "i").exec(rest);
    if (!m) continue;
    if (!m[2] && !/^\s*\S*(?:width|length|thickness|span|size|diameter)/i.test(m[0])) continue; // a bare number beside a noun is no size
    read++;
    rest = rest.replace(m[0], " ".repeat(m[0].length));
    const said = readNumber(m[1]) * (m[2] ? (LENGTH_MM[m[2].toLowerCase()] ?? own) / own : 1);
    const typed = Number(form[size.key]?.trim() || NaN), now = solved?.sizes[size.key] ?? typed;
    if (Number.isFinite(now) && same(now, said)) continue;
    const words = `${m[1].trim()} ${m[2]?.toLowerCase() ?? unit}`;
    put(`a ${size.name} of ${words}`, Number.isFinite(now) ? `a ${size.name} of ${Number(now.toPrecision(4))} ${unit}` : null, size.say?.replace("#", words) ?? null);
  }

  const layup = /\[[^\]]*\d[^\]]*\]\s*\d*\s*s?/i.exec(rest);
  const stack = layup && !/^\s*(?:pl(?:y|ies)|layers?)\b/i.test(rest.slice(layup.index + layup[0].length)) ? parseLayup(layup[0].trim()) : null;
  if (layup && stack) {
    read++;
    const asked = stack.symmetric ? [...stack.plies, ...[...stack.plies].reverse()] : stack.plies;
    const now = solved?.angles.length ? solved.angles : expanded(form);
    const words = layup[0].replace(/\s+/g, "");
    if (!alike(asked, now)) put(`the layup ${words}`, now.length ? `the layup [${now.join("/")}]` : null, `change the layup to ${words}`);
  } else if (/\b(?:cross-?\s?ply|quasi-?\s?isotropic|unidirectional|angle-?\s?ply)\b/i.test(rest)) put("another layup", null, null);

  const library = readMessage(text, unitsOf(form)).rows.library, other = OTHER_MATERIAL.exec(rest);
  const nameOf = (id: string) => libraryOptions.find((m) => m.id === id)?.name ?? id;
  if (library) {
    read++;
    if (library !== form.library) put(nameOf(library), form.library ? nameOf(form.library) : null, `change the material to ${nameOf(library)}`);
  } else if (other && !nameOf(form.library ?? "").toLowerCase().includes(other[1].toLowerCase())) put(other[1].toLowerCase(), form.library ? nameOf(form.library) : null, null);

  const fails = asksFailure(text), test = OTHER_TEST.exec(rest)?.[1].toLowerCase();
  if (test && fails && /\b(?:load|strength|carry|force)\b/i.test(rest) && !TEST_WORD[test].test(form.test ?? "")) put(test, form.test?.trim() || null, null);
  const hot = HOT.exec(rest);
  if (hot) put(hot[0].trim(), null, null);

  // the load: a question of failure, of why or of the working speaks of the result's own numbers, or compares the level itself
  const level = askedLevel(rest), times = level.times / (level.safety || 1);
  const loads = level.quantities.filter((q) => q.dimension === "force" || q.dimension === "length" || q.dimension === "running load");
  if (loads.length) read++;
  const pulled = loads.length ? null : PULLED.exec(rest), pull = pulled ? unitOf(pulled[2]) : undefined;
  if (pulled && pull) {
    read++;
    const base = readNumber(pulled[1]) * pull[2];
    if (!fails && !solved?.loads.some((l) => l.dimension === pull[1] && same(l.base, base))) put(`${pulled[1].trim()} ${pull[0]}`, null, pull[1] === "force" ? `pull it with ${pulled[1].trim()} ${pull[0]}` : null);
  }
  if (!fails && !asksWhy(text) && !asksWorking(text) && !COMPARED.test(rest)) {
    for (const q of loads) {
      if (solved?.loads.some((l) => l.dimension === q.dimension && same(l.base, q.base))) continue;
      put(q.words, null, q.dimension === "force" ? `pull it with ${q.words}` : null);
    }
    if (!same(times, 1)) put(`${Number(times.toPrecision(4))} × the load`, null, null);
  }

  if (!named.length && RESIZED.test(rest)) put("another size", null, null);
  if (!named.length && REPLACED.test(rest)) put("another case", null, null);
  const condition = CONDITION.exec(text);
  if (!named.length && !read && condition && !WHETHER.test(text) && !(fails && level.words) && condition[1].trim() && !VERDICT.test(condition[1])) put("another case", null, null);
  if (!named.length) return null;
  const known = held.length === named.length;
  return { named, held: known ? held : [], ask: asks.every((a) => a !== null) ? `${asks.join(" and ")} and run it` : null };
}

const listed = (parts: string[]): string => parts.length < 2 ? parts.join("") : `${parts.slice(0, -1).join(", ")} and ${parts.at(-1)}`;

/** What the chat says of a question asked of another case: what the result is for, and the change to say, where the setup can be changed. */
export function otherCaseLines(c: OtherCase, readOnly: boolean): { title: string; lines: string[] } {
  return { title: c.held.length ? `This result is for ${listed(c.held)}` : "This result is for the setup as it was solved",
    lines: [`Nothing here is solved for ${listed(c.named)}, so no number on the page answers that.`,
      readOnly ? "What is open is kept as it was solved. Set the case up as a new run, then ask again."
        : c.ask ? `To find out, say “${c.ask}”, then ask again.` : "To find out, change the setup and run it, then ask again."] };
}
