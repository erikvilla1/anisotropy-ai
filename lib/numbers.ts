/** One reader of a number as an engineer types it, for every page that reads one with patterns: "1,200", "1 200", "1.2e3", "1.2 x 10^3",
 * "1 1/2", "1-1/2", "3/4", "1½" and a decimal comma ("12,5"). A number is read whole or not at all: "1,200" is never 1 or 200. */

const VULGAR: Record<string, number> = { "½": 1 / 2, "¼": 1 / 4, "¾": 3 / 4, "⅓": 1 / 3, "⅔": 2 / 3, "⅛": 1 / 8, "⅜": 3 / 8, "⅝": 5 / 8, "⅞": 7 / 8 };
const GAP = "[ \\u00a0\\u2009\\u202f]";
// a space inside a number groups its thousands ("1 200"), unless the figure before it numbers a thing: "step 2 150 mm" is step 2, 150 mm, and
// "step 2 1/2 in" is step 2, half an inch, where "each step 1 1/2 in" is one length
const NUMBERED = "(?<!(?<!\\b(?:each|every|per|all|the|of)\\s+)\\b(?:steps?|pl(?:y|ies)|layers?|cases?|elements?|holes?|walls?|regions?|nodes?|stations?|modes?|parts?|no\\.?|#)\\s*)";
const GROUPED = `\\d{1,3}(?:,\\d{3})+(?![\\d,])(?:\\.\\d+)?|${NUMBERED}[1-9]\\d{0,2}(?:${GAP}\\d{3})+(?!${GAP}?\\d|/)(?:\\.\\d+)?`;
const MIXED = `${NUMBERED}\\d+(?:${GAP}+|-)\\d+\\s*\\/\\s*\\d+(?![\\d/])|\\d+${GAP}?[½¼¾⅓⅔⅛⅜⅝⅞]|[½¼¾⅓⅔⅛⅜⅝⅞]`;
const FRACTION = "\\d+\\s*\\/\\s*\\d+(?![\\d/])";
const PLAIN = "(?:\\d+,\\d+(?![\\d,])|\\d*\\.\\d+|\\d+\\.?(?!\\d))";
const POWER = "(?:e[+-]?\\d+\\b|\\s*[x×*·]\\s*10\\s*(?:\\^\\s*[-−+]?\\d+|\\*\\*\\s*[-−+]?\\d+|[⁻⁺]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+))?";

/** The source of a pattern for one unsigned number, without a capturing group, to be read by `readNumber`. */
export const NUMBER_SOURCE = `(?:${MIXED}|${GROUPED}|${FRACTION}|${PLAIN}${POWER})`;

const RAISED = "⁰¹²³⁴⁵⁶⁷⁸⁹";

/** The value of a number matched by `NUMBER_SOURCE`; NaN where it is not one. */
export function readNumber(written: string): number {
  let text = written.trim().toLowerCase().replace(/[−–]/g, "-").replace(/[\u00a0\u2009\u202f]/g, " ");
  let scale = 1;
  const power = /\s*[x×*·]\s*10\s*(?:(?:\^|\*\*)\s*([-+]?\d+)|([⁻⁺]?)([⁰¹²³⁴⁵⁶⁷⁸⁹]+))$/.exec(text);
  if (power) {
    const raised = power[1] ?? `${power[2] === "⁻" ? "-" : ""}${[...power[3]].map((c) => RAISED.indexOf(c)).join("")}`;
    scale = 10 ** Number(raised);
    text = text.slice(0, power.index);
  }
  const vulgar = /^(\d*)\s?([½¼¾⅓⅔⅛⅜⅝⅞])$/.exec(text);
  if (vulgar) return Number(vulgar[1] || 0) + VULGAR[vulgar[2]];
  const part = /^(?:(\d+)[\s-]+)?(\d+)\s*\/\s*(\d+)$/.exec(text);
  if (part) return Number(part[1] ?? 0) + Number(part[2]) / Number(part[3]);
  if (/^\d{1,3}(?:[, ]\d{3})+(?:\.\d+)?$/.test(text) && !/^0,/.test(text)) return Number(text.replace(/[, ]/g, "")) * scale;
  if (/^\d+,\d+(?:e[+-]?\d+)?$/.test(text)) text = text.replace(",", "."); // a decimal comma: thousands are three figures each
  return /^(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?$/.test(text) ? Number(text) * scale : NaN;
}

const ONES: Record<string, number> = Object.fromEntries(["one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen", "fourteen",
  "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"].map((word, i) => [word, i + 1]));
const TENS: Record<string, number> = Object.fromEntries(["twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"].map((word, i) => [word, 10 * i + 20]));
const SCALES: Record<string, number> = { hundred: 100, thousand: 1e3, million: 1e6 };
const PARTS: Record<string, number> = { half: 2, third: 3, quarter: 4, fourth: 4, fifth: 5, sixth: 6, seventh: 7, eighth: 8, ninth: 9, tenth: 10 };
const DIGIT = "(?:zero|oh|one|two|three|four|five|six|seven|eight|nine)";
const UNDER_HUNDRED = `(?:(?:${Object.keys(TENS).join("|")})(?:[\\s-]+(?:${Object.keys(ONES).slice(0, 9).join("|")}))?|${Object.keys(ONES).sort((a, b) => b.length - a.length).join("|")})`;
const WHOLE = `(?:(?:an?|${Object.keys(ONES).slice(0, 9).join("|")})\\s+hundred\\s+(?:and\\s+)?${UNDER_HUNDRED}|${UNDER_HUNDRED}|an?(?=\\s+(?:hundred|thousand|million)\\b))`;
const PART = `(?:(?:an?|one)[\\s-]+half|half(?!\\s+(?:the|of|its)\\b)|(?:an?|one)[\\s-]+(?:third|quarter|fourth|fifth|sixth|eighth|tenth)|(?:two|three|four|five|seven|nine)[\\s-]+(?:thirds|quarters|fourths|fifths|sixths|eighths|tenths)|\\d\\s*\\/\\s*\\d+|[½¼¾⅓⅔⅛⅜⅝⅞])`;
// never the end of a longer number ("a hundred and fifty", "1.5 and a half") nor the figure of a thing numbered ("ply 2 and half ...")
const OPENS = "(?<![\\w./,^-])(?<!\\b(?:hundred|thousand|million|point)\\s+(?:and\\s+)?)(?<!\\b(?:steps?|pl(?:y|ies)|layers?|cases?|elements?|holes?|walls?|nodes?|no\\.?|#)\\s*)";
const SCALE = "(?:\\s+(?:hundred|thousand|million))?(?![\\w/])(?!\\s+(?:hundred|thousand|million)\\b)";

/** The source of a pattern for a whole number and its part, said in words or half in figures: "two and a half", "2 and 3/4", "one-and-a-half". */
export const MIXED_WORDS_SOURCE = `${OPENS}(?:${WHOLE}|\\d{1,3})(?:\\s*-\\s*and\\s*-\\s*|\\s+and\\s+|\\s*&\\s*)${PART}${SCALE}`;
/** The source of a pattern for any number said in words: `MIXED_WORDS_SOURCE`, "two point five", "two", "fifty thousand". */
export const WORDED_SOURCE = `(?:${MIXED_WORDS_SOURCE}|${OPENS}(?:(?:zero|${WHOLE}|\\d+)\\s+)?point\\s+${DIGIT}(?:[\\s-]+${DIGIT})*${SCALE}|${OPENS}${WHOLE}${SCALE})`;
/** The source of a pattern for a share said in words alone: "three quarters", "a third", "half". */
export const SHARE_WORDS_SOURCE = `(?<![\\w./-])(?:(?:an?|one|two|three|four|five|six|seven|eight|nine)[\\s-]+(?:${Object.keys(PARTS).join("|")})s?|half)(?![\\w/])`;
const SHARE_ALONE = new RegExp(`^(?:(\\w+)[\\s-]+)?(${Object.keys(PARTS).join("|")})s?$`);

/** The value of a number matched by `MIXED_WORDS_SOURCE`, `WORDED_SOURCE` or `SHARE_WORDS_SOURCE`; NaN where it is not one. */
export function readWorded(written: string): number {
  let text = written.trim().toLowerCase(), scale = 1;
  const share = SHARE_ALONE.exec(text);
  if (share) return (share[1] && !/^an?$/.test(share[1]) ? ONES[share[1]] ?? NaN : 1) / PARTS[share[2]];
  const scaled = /\s+(hundred|thousand|million)$/.exec(text);
  if (scaled) { scale = SCALES[scaled[1]]; text = text.slice(0, scaled.index); }
  const whole = (words: string): number => {
    const said = words.trim();
    if (/^\d+$/.test(said)) return Number(said);
    if (/^an?$/.test(said)) return 1;
    const hundreds = /^(\w+)\s+hundred\s+(?:and\s+)?(.+)$/.exec(said);
    if (hundreds) return 100 * whole(hundreds[1]) + whole(hundreds[2]);
    const [first, second] = said.split(/[\s-]+/);
    return first in TENS ? TENS[first] + (second ? ONES[second] : 0) : ONES[first] ?? NaN;
  };
  const point = /^(?:(.+?)\s+)?point\s+(.+)$/.exec(text);
  if (point) {
    const digits = point[2].split(/[\s-]+/).map((d) => (d === "zero" || d === "oh" ? 0 : ONES[d])).join("");
    return Number(`${!point[1] || point[1] === "zero" ? 0 : whole(point[1])}.${digits}`) * scale;
  }
  const mixed = new RegExp(`^(.+)(?:\\s*-\\s*and\\s*-\\s*|\\s+and\\s+|\\s*&\\s*)(${PART})$`).exec(text);
  if (!mixed) return whole(text) * scale;
  const part = /^(?:([a-z]+)[\s-]+)?([a-z]+?)s?$/.exec(mixed[2]);
  return (whole(mixed[1]) + (part ? (part[1] && !/^an?$/.test(part[1]) ? ONES[part[1]] : 1) / PARTS[part[2]] : readNumber(mixed[2]))) * scale;
}
