/** What may stand behind a layup's bracket: how often it repeats and the s of its mirror, on the line or below it ("2s", "_2s", "₂s", "_s"). */
const REPEATS = String.raw`\s*(?:_(?=[\d₀-₉sₛ]))?([₀-₉]+|\d*)\s*(?:_(?=[sₛ]))?([sₛ]?)`;
/** A mark behind the bracket that says more than is read ("²s", "^2", "_{2s}"). */
const MORE = String.raw`(?:_(?=[\w⁰¹²³⁴-⁹₀-₉ₛ{(])|[\^{⁰¹²³⁴-⁹₀-₉ₛ])`;

/** A layup in brackets as written: "[45/0/-45/90]s", "[0/90]2s", "[±45/0₄]_2s". One with a mark behind it that is not read is no match, so it
 * is never taken without its repeat or its mirror. The API's reader is the same (`anisotropy_engine/layup_text.py`). */
export const LAYUP_WRITTEN = new RegExp(String.raw`\[([^\]]+)\]${REPEATS}(?!\s*${MORE}|[a-z0-9])`, "gi");

/** The source of what stands behind a bracket, for a search that takes the layup's words out of a text and has them read elsewhere: a mark that
 * is not read comes along, and the reader then refuses the whole. */
export const LAYUP_ENDS = String.raw`${REPEATS.replace(/\((?!\?)/g, "(?:")}(?:\s*${MORE}\S*)?`;
