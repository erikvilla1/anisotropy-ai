/** The long messages every reader of the page is timed on (tests/long-messages.test.ts), as api/tests/test_long_messages.py times the server's: what a table, a list or a slip of
 * the hand brings, repeated to the longest message. */
const LONGEST = 5900;
/** Short first: a pattern that tries every split of a row never ends on the short one either. One that takes less than `QUICK` ms there takes less than a second on the longest, unless its
 * time grows faster than the square of the length, and then it is slow on the middle one already. */
export const SIZES = [300, 1200, LONGEST];
export const QUICK = 8;
const REPEATED = ["1 ", "1", "a", "the ", "load ", "-", "- ", ", ", "1,", "1.", "45, ", "1/2 ", "10 to ", "1-2-", "1.5 in ", "140 N/mm ", ". ", `${" ".repeat(40)}45`];
/** A table whose numbers all differ. */
const table = (between) => Array.from({ length: 1400 }, (_, i) => (1 + i * 0.37).toFixed(2)).join(between).slice(0, LONGEST);
export const TEXTS = Object.fromEntries([
  ...REPEATED.map((part) => [JSON.stringify(part), part.repeat(Math.ceil(LONGEST / part.length)).slice(0, LONGEST)]),
  ["a row of numbers", table(" ")], ["a table with tabs", table("\t")],
]);
