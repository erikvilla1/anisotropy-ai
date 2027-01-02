/** What a number apart from the bracket counts when it is no repeat: a size or a load ("[0/90] 2 mm thick"). */
const MEASURES = String.raw`(?:mm|cm|m|µm|um|in|inch(?:es)?|ft|mils?|n|kn|lbs?|lbf|kips?|mpa|gpa|ksi|psi|deg(?:rees?)?|(?:x|by)(?=\s*\d))(?![a-z])`;
/** What makes an s apart from the bracket the start of a name or a value: "S-2 glass", "S/epoxy", "S = 80". A hyphen or a
 * slash with a blank beside it, or before a size, only parts the layup from what follows: "s - 0.125 mm plies", "s/0.125 mm". */
const NAMED = String.raw`(?:[-‐‑–−/](?!\d*\.\d|\d+\s*(?:mm|cm|µm)(?![a-z]))\w|[-‐‑–−\s]+(?:\d[-‐‑–−\s]*)?glass|[^\S\r\n]*=)`;
/** How often the plies repeat, on the line or below it ("2", "_2", "₂"). A number apart from the bracket is one only on its line and where an s
 * or nothing more of the phrase follows it: "[0/90] 2s". */
const REPEAT = String.raw`(?:[^\S\r\n]*(?:_(?=[\d₀-₉])|(?<=\])|(?=[₀-₉]|\d+(?:_?[sₛ](?![a-z0-9])|[^\S\r\n]*[sₛ](?![a-z0-9]|${NAMED})|[^\S\r\n]*$|[^\S\r\n]*[\r\n]|[^\S\r\n]*[,;?!](?!\d)|[^\S\r\n]*[.:)][^\S\r\n]*(?:$|[\r\n]))))([₀-₉]+|\d+)(?![\d₀-₉]|\.\d))?`;
/** The s of the mirror, on the line or below it. An s that starts a word ("[0/90] skin"),
 * names a material or a shape ("[0/90] S-2 glass", "[0/90] S/epoxy") or a value ("S = 80") is none. */
const MIRROR = String.raw`(?:[^\S\r\n]*(?:_(?=[sₛ]))?([sₛ])(?![a-z0-9]|(?<=\s[sₛ])${NAMED}))?`;
/** What is behind a layup that is not read, so that the layup is not read without it: another mark ("²s", "^2", "_{2s}"), a letter on the
 * bracket, a number apart from it that may be a repeat or not ("[0/90] 2 panels", "[0] 8 plies"). */
const UNREAD = String.raw`(?![^\S\r\n]*(?:_(?=[\w⁰¹²³⁴-⁹₀-₉ₛ{(])|[\^{⁰¹²³⁴-⁹₀-₉ₛ])|[a-z0-9]|(?<=\])[^\S\r\n]+\d+(?:[^\S\r\n]+(?!${MEASURES})[a-z0-9]|[.:)][^\S\r\n]+\w|[:)]\w))`;

/** A layup in brackets as written: "[45/0/-45/90]s", "[0/90]2s", "[±45/0₄]_2s". The API's reader is the same
 * (`anisotropy_engine/layup_text.py`). */
export const LAYUP_WRITTEN = new RegExp(String.raw`\[([^\]]+)\]${REPEAT}${MIRROR}${UNREAD}`, "gi");

/** The first bracket with a number in it that a text writes as a layup, in its words with what belongs to it behind the bracket, and whether it can be
 * read. One that cannot is never to be read from `words`, which may have lost what made it so. */
export function firstLayup(text: string): { words: string; index: number; readable: boolean } | null {
  const bracket = /\[[^\]]*\d[^\]]*\]/.exec(text);
  if (!bracket) return null;
  const whole = new RegExp(LAYUP_WRITTEN.source, "iy");
  whole.lastIndex = bracket.index;
  const found = whole.exec(text);
  return { words: found?.[0] ?? /^\[[^\]]*\]\S*/.exec(text.slice(bracket.index))![0], index: bracket.index, readable: found !== null };
}

/** Whether the words behind a layup written without an s call it symmetric: "[45/-45] symmetric", "[45/-45], sym.". */
export const calledSymmetric = (behind: string): boolean => /^\s*,?\s*\(?\s*(?:sym(?:m(?:etric(?:al(?:ly)?)?)?)?|mirrored)(?![a-z])/i.test(behind);
/** What a layup called symmetric whose plies are not is answered with: they may be half of it, or the word may be about something else. */
export const writeTheMirror = (notation: string): string => `write ${notation}s if the plies listed are half of a symmetric stack, or list every ply`;
