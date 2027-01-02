/**
 * The part's chat (ADR-0172): which messages it answers from our reference pages and which it plans with the API. A sentence that asks
 * for a change, a solve, a design, a repair or an answer from the result is planned, as every message was (ADR-0171); a question of why
 * or how, of what a thing is or means, or of what the check models, includes or leaves out is answered from the sections of the part's
 * theory, the page "Thin-walled parts" and the wing's and the repair's reference pages that its words find (ADR-0127 amendment 1), shown
 * as the wing's and the repair's chats show theirs. Nothing here computes or answers a number. Pure, so `tests/part-chat.test.ts` and the
 * question banks (`tests/assistant-questions/harness.ts`) hold the page's own choice.
 */
import { clauses, isQuestion } from "./ask-words";
import { shownSections, withSection } from "./plan-kinds";
import { sectionProse } from "./studio-copy";
import { MAX_MESSAGE, type ReferenceSection } from "./studio-api";
import { NO_STANDARD } from "./studio-form";

/** The part chat's own route: a message answered from our pages. Every other message is planned (`plan`, the coupon chat's name for it). */
export const PART_ROUTES = ["part-reference"] as const;
export type PartAsk = { route: "plan" } | { route: "part-reference" };

/** The verbs that ask for something to be done to the part, at the start of a sentence or of a part of one: a change of its setup, the
 * solve, a design, a repair, or an answer from the result ("tell me which wall has the lowest strength ratio"). */
const DOING = String.raw`put|lay(?:\s+up)?|layup|use|give|make|set|change|add|remove|take|apply|clamp|pin|hold|fix|encastre|free|release|load|push|pull|press|unload|`
  + String.raw`solve|re-?solve|run|re-?run|check|design|size|optimi[sz]e|repair|patch|tell|show|let|find|report|try`;
const ASKS_DONE = new RegExp(String.raw`^(?:please\s+)?(?:${DOING})\b`, "i");
/** A question of why or how, of what a thing is or means, or of a difference: "why are plus and minus 45 plies on the outside", "what
 * does a strength ratio of 1.5 mean", "what is a shell model". "What is the lowest strength ratio?", with its article, asks for this
 * part's value from its result, and is planned. */
const EXPLAINS = /\bwhy\b|\bhow come\b|\bhow (?:does|do|is|are|should|can|would)\b|\bwhat does (?:a |an |the )?[\w\s'.,%-]+ mean\b|^(?:what's|whats|what is|what are)\s+(?:a |an )|\bdifference between\b|^(?:explain|define|describe)\b/i;
/** What the check models, assumes, includes or leaves out, and the rules: "is the joint between the spar and the skin modelled", "are the
 * rib and the skin glued together in the model", "does the check include buckling", "should I clamp the root or pin it", "is the strength
 * ratio the same thing as a margin of safety". */
const MODELS = new RegExp([
  /\bmodell?(?:ed|ing)\b|\bin the model\b|\bthe same (?:thing )?as\b|\binclud(?:e|es|ed|ing)\b|\baccount(?:s|ed)? for\b|\btakes? into account\b|\bconsider(?:s|ed)?\b|\bassum(?:e|es|ed|ptions?)\b/.source,
  /\bleaves? out\b|\bleft out\b|\brules? of thumb\b|\bdesign rules?\b|\bguidelines?\b|\bgood practice\b|\bshould (?:i|we|my)\b/.source,
  /\bbuckl\w*|\bfatigue\b|\bimpact\b|\bshell (?:model|elements?)\b|\bmid-?surface\b|\binterlaminar\b|\bdelaminat\w*/.source,
].join("|"), "i");
/** A part's buckling asked as a number of this part (ADR-0171 amendment 11): its buckling load or factor, the load or factor it buckles
 * at, or the factors found; planned, as a solve with its buckling. Whether the check includes buckling, or why a skin buckles, is still
 * answered from our pages. */
const BUCKLING_ASKED = /\bbuckl\w*\s+(?:loads?|factors?|modes?|shapes?|pressures?|forces?|eigen\w*|multipliers?)\b|\b(?:loads?|factors?|force|pressure|compression)\b[^?.]*\bbuckl\w*|\b(?:at what|how much|when)\b[^?.]*\bbuckl\w*|\bcrippl\w*/i;

/** Damage stated on this part by its size, or the load this part carries asked for (ADR-0237): "an impact damaged a round area 30 mm across",
 * "a 3.5 in hole in the middle", "how much load can it still carry", "what load does it take with a step patch". Planned, though it says
 * impact, delamination or buckling. Whether the check includes such damage, and what a step patch is, are still answered from our pages. */
const DAMAGED = /\b(?:damag\w*|impact\w*|dent\w*|delaminat\w*|disbond\w*|debond\w*|gouge\w*|puncture\w*|crack\w*|hole)\b/i;
const SIZED = /\d\s*(?:mm|cm|in|inch|inches|["”]|pl(?:y|ies))(?![a-z])/i;
const CARRIES_ASKED = /\bhow (?:much|many|large an?|big an?|high an?)\b[^?.]*\b(?:carry|carries|hold|holds|take|takes|bear|bears|withstand|withstands|support|supports|stand)\b|\bwhat (?:max\w* |largest |highest )?(?:load|force|pressure|pull|tension|compression|moment)s?\b[^?.]*\b(?:carry|carries|hold|holds|take|takes|bear|bears|withstand|withstands|support|supports)\b|\bresidual strength\b/i;
const statesDamage = (text: string): boolean => (DAMAGED.test(text) && SIZED.test(text)) || CARRIES_ASKED.test(text);

/** How the part's chat answers a message: from our pages, or planned by the API. `asking` is true when the plan before asked a question
 * back, which this message answers: it is planned again with the sentence it answers, whatever it says. `damaged` is true while the page holds a
 * damage it worked: a statement about damage is then about that one and is planned ("the impact is nearer the free edge than I said"),
 * and a question of rules or theory is still answered from our pages (ADR-0237 amendment 9). */
export function readPartAsk(message: string, asking = false, damaged = false): PartAsk {
  const text = message.toLowerCase().replace(/[’‘]/g, "'").trim();
  if (asking || !text) return { route: "plan" };
  if (clauses(text, DOING).some((part) => ASKS_DONE.test(part))) return { route: "plan" }; // a change, a run or an answer asked for
  if (BUCKLING_ASKED.test(text) && !EXPLAINS.test(text) && !/\binclud|\bmodell?(?:ed|ing)\b|\bleaves? out\b|\baccount/.test(text)) return { route: "plan" };
  if (statesDamage(text) && !/^(?:why|does|do|is|are|explain|define|describe)\b|\bdoes the (?:check|model|solve|answer)\b|\bmodell?(?:ed|ing)\b|\binclud|\baccount|\bwhat does\b[^?.]*\bmean\b/.test(text)) return { route: "plan" };
  if (damaged && DAMAGED.test(text) && !EXPLAINS.test(text) && !isQuestion(text)) return { route: "plan" };
  return EXPLAINS.test(text) || MODELS.test(text) ? { route: "part-reference" } : { route: "plan" };
}

/** What the chat shows for a question answered from our pages: the first section fit to show as the heading with its first paragraph, as
 * every chat does (`withSection`); the rest of it, the page and the section it is from, and the others found, under Details. */
export type PartReferenceAnswer = { heading: string; lead: string | null; from: string | null; details: string[]; also: string[]; hint: string | null };

/** What can be asked when the pages do not cover a question. */
export const PART_REFERENCE_HINT = "Ask what the check models or leaves out, for example “is the joint between the spar and the skin modelled?” or “does the check include buckling?”.";

/** The answer from the sections found, best first; `null` while they are being found. */
export function partReferenceAnswer(sections: ReferenceSection[] | null): PartReferenceAnswer {
  if (sections === null) return { heading: "Looking in our reference pages…", lead: null, from: null, details: [], also: [], hint: null };
  const given = withSection({ state: "done", heading: null, more: [], note: null }, "reference", sections);
  const [first, ...rest] = shownSections(sections);
  if (given.state === "failed" || !first) return { heading: given.heading ?? "Our pages do not cover that yet", lead: null, from: null, details: [], also: [], hint: PART_REFERENCE_HINT };
  return { heading: given.heading ?? first.title, lead: given.more[0] ?? null, from: given.note, details: sectionProse(first.text).slice(1),
    also: rest.map((s) => `See also: ${s.document}, ${s.title}`), hint: null };
}

/** A size the server gave in millimetres, as a form row writes it: up to six significant figures, no trailing zeros; empty unless above 0. */
const mmRow = (value: unknown): string => (typeof value === "number" && Number.isFinite(value) && value > 0 ? String(Number(value.toPrecision(6))) : "");

/** What the part's chat carries to the coupon's chat when a plan opens the part as the open-hole coupon (ADR-0171 amendment 6, ADR-0172
 * amendment 7): the coupon in the server's words (the sizes the part map gives), then the engineer's own messages on this part, in their
 * order, so nothing they said stays behind. It is also what set the coupon up, so the coupon's chat shows it once, as the message its assistant reads.
 * Past the length of one message (`MAX_MESSAGE`) the earliest messages are left out whole, never the last one's end. Null when the step
 * carries no coupon. The coupon's test and sizes also go as rows, in millimetres, so the coupon page takes them as the server read them from
 * the part, whoever reads the words (ADR-0172 amendment 10): the test, no standard, no tabs, the length along the pull, the width and the
 * hole's diameter; none when a size is missing. */
export function couponHandoff(step: { change: Record<string, unknown> | null }, said: string[]): { setUp: string; prompt: string; rows: Record<string, string> } | null {
  const says = step.change?.action === "coupon" && typeof step.change.says === "string" ? step.change.says.trim() : "";
  if (!says) return null;
  const parts = [`${says.replace(/[.\s]+$/, "")}.`, ...said.map((s) => s.trim()).filter(Boolean)];
  while (parts.length > 2 && parts.join("\n\n").length > MAX_MESSAGE) parts.splice(1, 1); // the earliest message out first
  const prompt = parts.join("\n\n").slice(0, MAX_MESSAGE);
  const change = step.change ?? {};
  const [length, width, hole] = [mmRow(change.length_mm), mmRow(change.width_mm), mmRow(change.hole_diameter_mm)];
  const test = typeof change.test === "string" ? change.test.trim() : "";
  const rows: Record<string, string> = test && length && width && hole
    ? { units: "mm-MPa", test, standard: NO_STANDARD, length, width, tab_length: "0", hole_diameter: hole } : {};
  return { setUp: prompt, prompt, rows };
}

/** Whether a plan was refused because the file draws the part as a solid (`part_solve.surface_walls`' sentence): a part is solved on
 * surfaces at its walls' mid-thickness, and the sizes rebuilt from a solid file draw it so (ADR-0226). */
export const drawnAsSolid = (reason: string | null | undefined): boolean => /^This part is drawn as solids\b/.test(reason ?? "");
/** What the chat says then, where those sizes are on offer: the drawing's axes are its own, so a place the message names may move. */
export const SOLID_FIRST = "The named sizes read from your file draw the part at its walls' mid-thickness, which can be solved. That drawing has its own axes, "
  + "x across the part and y along it, so check any x or y in your message on the model before you send it again.";
