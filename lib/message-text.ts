/** What an engineer types or pastes, as it is sent (ADR-0144 amendment 48): a long run of spaces or of empty lines is shortened before any reader of the page,
 * as the server does it in api/src/anisotropy_api/message_text.py. The two are held to one list, tests/fixtures/message-gaps.json. No number, word or sign changes, but for a row of digits too long to be a number. */

/** A gap this wide or narrower stays as typed, so a pasted table keeps its columns, and one with an empty cell still shows it. */
export const WIDEST_GAP = 40;
const EMPTY_LINES = 2; // the most empty lines kept in a longer run
/** A longer row of digits is no number anyone means, and is cut to so many: still far past every value a page takes. */
export const MOST_DIGITS = 60;
const LONG_DIGITS = new RegExp(`[0-9]{${MOST_DIGITS + 1},}`, "g");
const LONG_RUN = new RegExp(String.raw`\s{${WIDEST_GAP + 1},}`, "g");

/** The message with each run of spaces, tabs and line ends longer than `WIDEST_GAP` shortened: a gap inside a line to that width, its tabs kept, and a run of
 * empty lines to two, with the next line's own indent. A row of more than
 * `MOST_DIGITS` digits is cut to that many. Any other message comes back as it is. */
export function gapsShortened(text: string): string {
  return text.replace(LONG_RUN, (run) => {
    const lines = run.replace(/\r\n?/g, "\n").split("\n"), last = lines.pop() as string;
    const kept = last.length <= WIDEST_GAP ? last : (last.replace(/[^\t]/g, "") || " ".repeat(WIDEST_GAP)).slice(0, WIDEST_GAP); // a table's tabs are its cells, and spaces beside them are not
    return "\n".repeat(Math.min(lines.length, EMPTY_LINES + 1)) + kept;
  }).replace(LONG_DIGITS, (digits) => digits.slice(0, MOST_DIGITS));
}

/** What the engineer sends: the text of the box, its gaps shortened, with nothing round it. */
export const typedMessage = (text: string): string => gapsShortened(text).trim();

/** A reader that one answer asks for the same text many times, kept for its last few long texts: a long table is read once for them all. A caller gets a copy of its own. */
export function readOnce<T extends object>(read: (text: string, flag: boolean) => T, copy: (found: T) => T): (text: string, flag?: boolean) => T {
  const last = new Map<string, T>();
  return (text, flag = false) => {
    if (text.length < 300) return read(text, flag);
    const key = `${flag}${text}`, found = last.get(key) ?? read(text, flag);
    if (!last.has(key) && last.size >= 8) last.delete(last.keys().next().value!);
    last.set(key, found);
    return copy(found);
  };
}
