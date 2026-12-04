/**
 * A value at a place named in words (ADR-0180 amendment 1): whether a result has a hole to ask about, whether a question names a place
 * (so the page asks the model to read it as one), and the answer the chat shows from the API's reader, the fea package's own
 * (`anisotropy_fea.places`). Nothing here computes a value: every number is the reader's, printed as the page prints a result. Pure, so
 * `tests/place-answer.test.ts` holds the words.
 */
import type { Fields, PlaceAnswer, PlaceReading } from "./studio-api";
import { printed } from "./studio-colors";
import { customerText } from "./studio-copy";

/** Whether the result has one hole, as the reader finds it: one node set whose name starts with "hole". */
export function hasHole(fields: Pick<Fields, "mesh">): boolean {
  return Object.keys(fields.mesh.node_sets ?? {}).filter((name) => name.toLowerCase().startsWith("hole")).length === 1;
}

/** The words that name a place: a hole, its edge or a concentration factor, a point by its coordinates, a line, radii, angles. A message
 * with none of them is read as before; one with them is offered to the model as a place first. */
const PLACE_WORDS = /\bholes?\b|\bedge\b|\bconcentration\b|\bk\s?t\b|\bradi(?:i|us|uses)\b|\bat\s*\(|\bx\s*=|\by\s*=|\balong (?:a|the) line\b|\bline (?:from|through|across)\b|\bdeg(?:rees?)?\b(?!\s*(?:plies|ply|layers?)\b)|°(?!\s*(?:plies|ply|layers?)\b)|\bhoop\b|\btangential\b|\bcircumferential\b|\bnet section\b/i;
/** What a value at a place is asked of: a stress, a strain, a displacement, a concentration factor. A command on an edge ("fix the left
 * edge") names none, and is the setup's. */
const OF_VALUE = /\b(?:stress(?:es)?|stres|strains?|sigma|tau|displacements?|move[sd]?|deflect\w*|k\s?t|concentration|hoop|tangential|[se](?:11|22|12)|values?)\b|[στ]/i;
export const asksPlace = (text: string): boolean => PLACE_WORDS.test(text) && OF_VALUE.test(text);

/** What the chat shows for a reading at a place: the value as the heading with its place when there is one, the values in the place's
 * order when there are several, how they were read, and the frame x and y are in; or the reader's reason in its words. */
export type PlaceShown =
  | { kind: "values"; heading: string; rows: { place: string; value: string }[]; basis: string; details: string[] }
  | { kind: "refused"; heading: string; text: string };

const capital = (text: string) => (text ? text[0].toUpperCase() + text.slice(1) : text);
const valueOf = (a: PlaceAnswer): string => {
  if (a.value === null) return "two values, one each side of the interface (under Details)";
  return a.unit ? `${printed(a.value)} ${a.unit}` : printed(a.value);
};

export function placeShown(reading: PlaceReading): PlaceShown {
  const [first] = reading.answers;
  if (reading.refused || !first) {
    return { kind: "refused", heading: "Not read at that place", text: customerText(reading.refused) ?? "This result cannot be read at that place." };
  }
  const rows = reading.answers.map((a) => ({ place: a.place, value: valueOf(a) }));
  const kt = first.quantity === "Kt";
  const heading = kt ? `The stress concentration factor is ${valueOf(first)}`
    : rows.length === 1 ? `${capital(first.words)}: ${rows[0].value}`
    : `${capital(first.words)}, at ${rows.length} places`;
  const through = first.ply ? `in ${first.ply}` : /mean through the thickness/.test(first.words) ? "" : null;
  const basis = [kt ? `On ${first.place}` : rows.length === 1 ? `At ${first.place}` : null, through, first.axes ? `in ${first.axes}` : null,
    "read from the run's stored result"].filter((part): part is string => !!part).join(", ");
  const details = [first.method, ...(first.off ? [`The point is ${printed(first.off)} from the model's nearest element.`] : []), first.frame]
    .map((line) => customerText(line)).filter((line): line is string => !!line);
  return { kind: "values", heading, rows: rows.length > 1 ? rows : [], basis: `${capital(basis)}.`, details };
}

/** A reading at a place as a plan's answer step shows it (ADR-0144): the heading, then each place and its value and the basis under
 * Details, and how it was read as the note; a refusal is an answer not given, with its reason. */
export function placeStepAnswer(said: PlaceShown): { state: "done" | "failed"; heading: string; more: string[]; note: string | null } {
  if (said.kind === "refused") return { state: "failed", heading: said.heading, more: [said.text], note: null };
  return { state: "done", heading: said.heading, more: [...said.rows.map((r) => `${r.place}: ${r.value}`), said.basis], note: said.details.join(" ") || null };
}
