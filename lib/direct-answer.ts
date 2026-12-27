/** A joint's question answered by the solvers with nothing to approve (ADR-0248). Its words are the server's: this file only finds the
 * things asked and their results in them, so that the card can set them apart. It changes and leaves out none. */

/** What the API answers; `asks`, what is still needed where a value is missing; the table the next question goes on from, or null. */
export type DirectAnswer = { text: string; working: string[]; assumptions: string[]; asks: string[]; joint: Record<string, unknown> | null; bolted: Record<string, unknown> | null };
/** A result's line: what it is and its value; a line with no value is `name` alone. */
export type DirectLine = { name: string; value: string | null };
/** `used` marks the list of the values the answer was worked with, which are no results. */
export type DirectBlock = { asked: string | null; lines: DirectLine[]; used?: true };

const VALUES = "Values used";  // the server's own line above that list, the last of the answer
const WORDS = /^(?:Still needed: |This is not calculated here\.)/;

/** The blocks of an answer in order: one for each thing asked, headed by the message's words, and the plain lines before and after them. */
export function directBlocks(text: string): DirectBlock[] {
  const out: DirectBlock[] = [];
  // the message's own words may hold a blank line, so a heading is read to its closing mark
  for (const [whole, asked] of text.matchAll(/\*\*([\s\S]+?)\*\*(?=\n)|[^\n]+/g)) {
    if (asked !== undefined) { out.push({ asked: asked.replace(/\s+/g, " "), lines: [] }); continue; }
    if (whole === VALUES) { out.push({ asked: whole, lines: [], used: true }); continue; }
    const last = out.at(-1);
    const own = last !== undefined && last.asked !== null && !/^(?:(?:[A-Z]\. )?Assumed here, as your message does not say|Not checked|In your message and not used here|Taken for granted): /.test(whole);
    const at = own && !WORDS.test(whole) ? whole.lastIndexOf(": ") : -1;
    const line: DirectLine = at > 0 ? { name: whole.slice(0, at), value: whole.slice(at + 2) } : { name: whole, value: null };
    if (own) last.lines.push(line);
    else out.push({ asked: null, lines: [line] });
  }
  return out;
}

/** The solver's working as the reader sees it: the statement's line is said as what was read. */
export const directWorking = (lines: string[]): string[] => lines.map((line) => line.replace(/^State the joint: /, "The joint as read: "));
