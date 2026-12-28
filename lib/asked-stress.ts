/** Which stress a question names: its direction in the ply, its sign, the plies by number or by angle. One reader for every page whose own
 * patterns answer a question of a stress, so a shear, a compression or a ply asked for is never answered with another (ADR-0099
 * amendment 14). It holds no value of a result. */

/** The stress a question names; each part null where it names none. */
export type AskedStress = {
  component: "fibre" | "transverse" | "shear" | "through" | null;
  sense: "tension" | "compression" | null;
  /** Plies by number, in the page's own count. */
  plies: number[] | null;
  /** Plies by angle in degrees ("the 90 degree plies"); an unsigned 45 is both +45 and -45. */
  angles: number[] | null;
};

const THROUGH = /\b(?:transverse|interlaminar|inter-laminar|out[- ]of[- ]plane)\s+shear\b|\binterlaminar\b|\bshear\s+(?:stress(?:es)?\s+)?through\s+(?:the\s+)?thickness\b|\bthrough[- ](?:the[- ])?thickness\s+(?:shear|stress)/;
const SHEAR = /\bshear(?:ing)?\b|\btau(?:12)?\b|τ/;
const ALONG = /\balong\s+(?:the\s+|its\s+)?fib(?:re|er)s?\b|\bin\s+the\s+fib(?:re|er)s?\b(?!\s+ply)|\bfib(?:re|er)[\s-]?(?:direction|stress(?:es)?)\b|\blongitudinal\b/;
const ACROSS = /\bacross\s+(?:the\s+|its\s+)?fib(?:re|er)s?\b|\bperpendicular\s+to\s+(?:the\s+)?fib(?:re|er)s?\b|\btransverse\b|\bmatrix\s+stress(?:es)?\b/;
// the sign of the stress asked for, never of the load: "under the tension load" and "in the compression test" name none
const COMPRESSION = /\bcompressive\b(?!\s+(?:load|force|test|coupon|case))|\bcompression\s+(?:stress(?:es)?|strains?|along|across)\b|\b(?:stress(?:es)?|strains?)\s+in\s+compression\b|\bmost\s+negative\b/;
const TENSION = /\btensile\b(?!\s+(?:load|force|test|coupon|case))|\btension\s+(?:stress(?:es)?|strains?|along|across)\b|\b(?:stress(?:es)?|strains?)\s+in\s+tension\b|\bmost\s+positive\b/;

const PLY_WORD = "(?:pl(?:y|ies)|layers?|lamina[es]?)";
const LISTED = "(?:\\s*(?:,\\s*and|,|and|&|or)\\s*#?\\d{1,3})*";
/** "ply 3", "plies 2 and 3", "plies 2 to 4": the numbers of plies named, never a count ("8 plies") or an angle ("ply 45°"). */
const NUMBERED = new RegExp(`\\b${PLY_WORD}\\b\\.?\\s*(?:#|no\\.?|numbers?)?\\s*(\\d{1,3}(?:\\s*(?:to|through|-|–)\\s*\\d{1,3}(?!\\s*(?:°|deg))|${LISTED}))(?!\\d|\\.\\d|\\s*(?:°|deg)|\\s*${PLY_WORD})`, "g");
const SIGN = "(?:±|\\+/-|\\+-|[-+−])?";
const DEGREES = "(?:\\s*(?:°|º|-?\\s*deg(?:ree)?s?\\b\\.?))";
const ONE = `${SIGN}\\d{1,2}(?:\\.\\d+)?`;
/** "the 90 degree plies", "the 0° ply", "the ±45 plies", "the 0s and the 90s", "plies at 45°". A bare number is an angle only where
 * engineers write one so: 0, 30, 45, 60 or 90. */
const NAMES_PLIES = new RegExp(PLY_WORD);
const ANGLED = new RegExp(`(?<![\\w.])((?:${ONE}${DEGREES}?\\s*(?:/|,|and|or|&)\\s*)*${ONE})(${DEGREES})?\\s*-?\\s*(?:\\w+\\s+)?${PLY_WORD}\\b`, "g");
const PLIES_AT = new RegExp(`\\b${PLY_WORD}\\s+(?:(?:at|of|with(?:\\s+fib(?:re|er)s\\s+at)?)\\s+)?(${ONE})${DEGREES}`, "g");
const PLURAL = /(?<![\w.])(0|45|90)'?s\b/g;
const BARE = new Set([0, 30, 45, 60, 90]);
const WORDED: [RegExp, string][] = [[/\bzero(?=[- ]deg)/g, "0"], [/\bninety(?=[- ]deg)/g, "90"], [/\bforty[- ]?five(?=[- ]deg)/g, "45"]];

/** An angle written, as the angles it names: "±45" and a plain "45" are both signs, "-45" and "+45" one. */
function anglesOf(written: string): number[] {
  const size = Number(/\d+(?:\.\d+)?/.exec(written)![0]);
  if (size === 0 || size === 90) return [size];
  return /^\s*[-−]/.test(written) ? [-size] : /^\s*\+(?![/-])/.test(written) ? [size] : [size, -size];
}

function anglesIn(text: string): number[] {
  const found: number[] = [];
  if (NAMES_PLIES.test(text)) for (const m of text.matchAll(ANGLED)) { // looked for first: a long list of numbers is read again from each of them
    const each = m[1].match(new RegExp(ONE, "g")) ?? [];
    const degrees = !!m[2] || /[°º]|deg|[±]|[-+−]\d|\//.test(m[1]);
    if (degrees || each.every((one) => BARE.has(Number(one)))) found.push(...each.flatMap(anglesOf));
  }
  for (const m of text.matchAll(PLIES_AT)) found.push(...anglesOf(m[1]));
  for (const m of text.matchAll(PLURAL)) found.push(...anglesOf(m[1]));
  return [...new Set(found)];
}

function pliesIn(text: string): number[] {
  return [...new Set([...text.matchAll(NUMBERED)].flatMap((m) => {
    const range = /^(\d+)\s*(?:to|through|-|–)\s*(\d+)$/.exec(m[1]);
    if (!range) return (m[1].match(/\d+/g) ?? []).map(Number);
    const [from, to] = [Number(range[1]), Number(range[2])];
    return to >= from && to - from < 400 ? Array.from({ length: to - from + 1 }, (_, i) => from + i) : [from, to];
  }))];
}

/** The stress a question names, or null where it names none of its parts ("what is the largest stress?"). */
export function askedStress(question: string): AskedStress | null {
  const text = WORDED.reduce((t, [word, digits]) => t.replace(word, digits), question.toLowerCase());
  const through = THROUGH.test(text);
  const component = through ? "through" : SHEAR.test(text) ? "shear" : ALONG.test(text) ? "fibre" : ACROSS.test(text) ? "transverse" : null;
  const [compression, tension] = [COMPRESSION.test(text), TENSION.test(text)];
  const sense = compression === tension ? null : compression ? "compression" : "tension";
  const angles = anglesIn(text), plies = pliesIn(text);
  if (!component && !sense && !angles.length && !plies.length) return null;
  return { component, sense, plies: plies.length ? plies : null, angles: angles.length ? angles : null };
}

/** Whether two angles are the same direction of fibres: 90 and -90 are. */
export const sameAngle = (a: number, b: number): boolean => Math.abs((((a - b) % 180) + 180) % 180) < 0.01 || Math.abs((((a - b) % 180) + 180) % 180 - 180) < 0.01;

/** Whether a ply is one the question names: every ply is, where it names none. */
export const inPlies = (asked: Pick<AskedStress, "plies" | "angles">, ply: number | null, angle: number | null): boolean =>
  (!asked.plies || (ply !== null && asked.plies.includes(ply))) && (!asked.angles || (angle !== null && asked.angles.some((a) => sameAngle(a, angle))));

/** The plies a question names, in words: "the 90° plies", "ply 3", "plies 2 and 3"; empty where it names none. */
export function pliesWords(asked: Pick<AskedStress, "plies" | "angles">): string {
  const list = (all: string[]) => (all.length > 1 ? `${all.slice(0, -1).join(", ")} and ${all[all.length - 1]}` : all[0]);
  if (asked.plies) return asked.plies.length > 1 ? `plies ${list(asked.plies.map(String))}` : `ply ${asked.plies[0]}`;
  if (!asked.angles) return "";
  const said = asked.angles.filter((a) => a >= 0 || !asked.angles!.includes(-a)).map((a) => `${a > 0 && asked.angles!.includes(-a) ? "±" : ""}${String(a).replace("-", "−")}°`);
  return `the ${list(said)} plies`;
}

/** The stress a question names, in words: "in-plane shear", "compression across the fibres", "stress along the fibres", "tension". */
export function stressWords(asked: Pick<AskedStress, "component" | "sense">): string {
  if (asked.component === "through") return "shear through the thickness";
  if (asked.component === "shear") return "in-plane shear";
  const where = asked.component === "fibre" ? " along the fibres" : asked.component === "transverse" ? " across the fibres" : "";
  return `${asked.sense ?? "stress"}${where}`;
}

/** A step a question names ("in step 2", "at the last step"), of a joint's or a repair's `steps`; null where it names none. */
export function askedStep(question: string, steps: number): number | null {
  const text = question.toLowerCase();
  const numbered = /\bstep\s*(?:#|no\.?|number)?\s*(\d{1,2})\b(?!\.\d)/.exec(text) ?? /\b(\d{1,2})(?:st|nd|rd|th)\s+step\b/.exec(text);
  if (numbered) return Number(numbered[1]);
  const worded = /\b(first|second|third|fourth|fifth|last|final)\s+step\b/.exec(text)?.[1];
  return !worded ? null : worded === "last" || worded === "final" ? steps : ["first", "second", "third", "fourth", "fifth"].indexOf(worded) + 1;
}
