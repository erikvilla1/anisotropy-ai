/** Whether a question asked beside a result is asked of another case than the one solved: another size, load, layup or material ("what is
 * the failure load if the width is 15 mm?"). The result on the page answers nothing asked of it, so the chat says which case the result
 * is for and how to solve the one asked about, in fixed words (ADR-0099 amendment 18). A value stated back as the result has it is no
 * other case, and a load named in a question of failure is compared where that question is answered (ADR-0099 amendment 12). */
import { unitOf, withoutFactors } from "./asked-level";
import { LENGTH_MM, listed, namedCase, same, type OtherCase } from "./named-case";
import { asksAtLevel, asksFailure } from "./result-failure";
import { asksWhy } from "./result-why";
import { asksWorking } from "./result-working";
import type { Fields } from "./studio-api";
import { libraryOptions, unitLabels, unitsOf, type StudioForm } from "./studio-form";
import { parseLayup, readMessage } from "./studio-chat";

/** What the result on the page was solved with, as far as the page holds it: a size by its row in the coupon's own length unit, each ply's
 * angle, and the applied value and its reaction, in N or mm. What is not held is never taken as the same. */
export type SolvedCase = { sizes: Record<string, number>; angles: number[]; loads: { dimension: "force" | "length"; base: number }[] };
export type { OtherCase };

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

/** The case a question names that is not the one solved, or null where it names none. */
export function otherCase(text: string, form: StudioForm, solved: SolvedCase | null = null): OtherCase | null {
  const unit = unitLabels(unitsOf(form)).length, own = LENGTH_MM[unit] ?? 1;
  // "the largest stress with a safety factor of 3" asks of a stress: the factor's own name makes it no question of failure
  const fails = asksFailure(text) && (asksFailure(withoutFactors(text)) || asksAtLevel(text));
  const nameOf = (id: string) => libraryOptions.find((m) => m.id === id)?.name ?? id;
  const now = solved?.angles.length ? solved.angles : expanded(form);
  return namedCase(text, {
    sizes: SIZES.map((size) => {
      const has = solved?.sizes[size.key] ?? Number(form[size.key]?.trim() || NaN), known = Number.isFinite(has);
      return { name: `a ${size.name}`, noun: size.noun, after: size.after, say: size.say, units: LENGTH_MM, own: unit, bare: SIZED,
        now: known ? [has * own] : [], words: known ? `a ${size.name} of ${Number(has.toPrecision(4))} ${unit}` : null };
    }),
    layups: [now], layupWords: now.length ? `the layup [${now.join("/")}]` : null, layupAsk: (words) => `change the layup to ${words}`,
    plies: (written) => {
      const stack = parseLayup(written);
      return stack && (stack.symmetric ? [...stack.plies, ...[...stack.plies].reverse()] : stack.plies);
    },
    material: () => {
      const library = readMessage(text, unitsOf(form)).rows.library;
      return library ? { name: nameOf(library), same: library === form.library, ask: `change the material to ${nameOf(library)}` } : null;
    },
    materialWords: form.library ? nameOf(form.library) : null,
    also: (rest, put) => {
      const test = OTHER_TEST.exec(rest)?.[1].toLowerCase();
      if (test && fails && /\b(?:load|strength|carry|force)\b/i.test(rest) && !TEST_WORD[test].test(form.test ?? "")) put(test, form.test?.trim() || null, null);
    },
    loads: solved?.loads ?? [],
    // a question of why or of the working speaks of the result's own numbers, as one of failure does
    fails, own: asksWhy(text) || asksWorking(text),
  });
}

/** What the chat says of a question asked of another case: what the result is for, and the change to say, where the setup can be changed. */
export function otherCaseLines(c: OtherCase, readOnly: boolean): { title: string; lines: string[] } {
  return { title: c.held.length ? `This result is for ${listed(c.held)}` : "This result is for the setup as it was solved",
    lines: [`Nothing here is solved for ${listed(c.named)}, so no number on the page answers that.`,
      readOnly ? "What is open is kept as it was solved. Set the case up as a new run, then ask again."
        : c.ask ? `To find out, say “${c.ask}”, then ask again.` : "To find out, change the setup and run it, then ask again."] };
}
