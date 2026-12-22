/**
 * The axis a message counts its ply angles from (ADR-0088 amendment 9), as the page's axes name it: x across the width, y along the length,
 * the axis the page counts from (ADR-0065). The same reading as the API's `proposals.angle_reference`, so the page's own patterns and a
 * model's proposal turn the same words the same way: "0 along x" or "angles from the x axis" are turned by 90 degrees into the page's
 * count, "0 along the length" is the page's own, and a message that sets its own x and y and names neither is asked, never copied.
 */

const AXIS = String.raw`(x|y|length|width|load|loading direction|pull|span)`;
const THE = String.raw`(?:the\s+)?(?:direction\s+of\s+(?:the\s+)?)?(?:(?:applied|tensile|compressive|axial|in-plane)\s+)?`;
const REFERENCE = [
  new RegExp(String.raw`(?<![a-z0-9.])0\s*(?:°|º|deg(?:rees?)?)?\s+(?:is\s+|runs\s+|lies\s+|points\s+)?(?:along|parallel\s+to)\s+${THE}${AXIS}(?![a-z0-9])`, "g"),
  // the 0 degree plies or fibres said to run along an axis or the load, and 0 degrees "in the" load's or an axis's direction (amendment 22)
  new RegExp(String.raw`(?<![a-z0-9.])0\s*(?:°|º|deg(?:rees?)?)?\s+(?:plies|ply|fib(?:re|er)s?|layers?|tapes?)\s+(?:are\s+|is\s+)?`
    + String.raw`(?:run(?:s|ning)?\s+|l(?:ie|ies|ying)\s+|laid\s+|oriented\s+|point(?:s|ing)?\s+)?(?:along|parallel\s+to)\s+${THE}${AXIS}(?![a-z0-9])`, "g"),
  new RegExp(String.raw`(?<![a-z0-9.])0\s*(?:°|º|deg(?:rees?)?)\s+(?:is\s+|runs\s+|lies\s+|points\s+)?in\s+the\s+(?:direction\s+of\s+the\s+)?`
    + String.raw`(loading direction|load|pull|x|y)(?:[\s-]*(?:axis|direction))?(?![a-z0-9])`, "g"),
  new RegExp(String.raw`\b(?:angles?|plies|orientations?|fibre\s+angles?|fiber\s+angles?)\b[^.;:]{0,40}?\b(?:from|relative\s+to|with\s+respect\s+to)`
    + String.raw`\s+(?:the\s+)?${AXIS}(?:[\s-]*axis)?(?![a-z0-9])`, "g"),
];
const AXIS_OF: Record<string, "x" | "y"> = { x: "x", width: "x", y: "y", length: "y", span: "y" };
const LOAD_NAMES = ["load", "loading direction", "pull"];
/** A message whose x runs along the length or the load: its axes are the page's turned, so its x is the page's y. */
const X_ALONG_LENGTH = /(?<![a-z0-9])x(?:[\s-]*axis)?\s+(?:runs\s+|is\s+|lies\s+|points\s+)?(?:along|parallel\s+to)\s+(?:the\s+)?(length|load|loading direction|pull|span)\b/;
/** A message that sets its own x and y ("let x and y follow the sides", "the x axis along ..."). */
const OWN_AXES = /\b(?:take|let|choose|define|put|place)\s+(?:the\s+)?(?:axes\s+)?x\b|(?<![a-z0-9])x(?:\s+and\s+y)?(?:[\s-]*ax[ie]s)?\s+(?:runs?\s+|lies?\s+|is\s+|are\s+|points?\s+)?(?:along|parallel\s+to)\b|\bx[\s-]*axis\b/;

/** Text as the API's guard compares it: one kind of minus and quote mark, spaces collapsed, lower case. */
const plain = (text: string) => text.replace(/[−–]/g, "-").replace(/[“”]/g, '"').replace(/’/g, "'").replace(/\s+/g, " ").trim().toLowerCase();

/** The way an in-plane load runs (ADR-0088 amendment 22), as the API reads it (`proposals._load_axes`): along an axis or a side ("pull ...
 * with 2 kN along x"), or by the straight edge it acts on ("the right edge is pulled"), an edge's load being across the plate from it. */
const LOADS = String.raw`\b(?:pull(?:s|ed|ing)?|stretch(?:es|ed|ing)?|compress(?:es|ed|ing|ion)?|squeez(?:e|es|ed|ing)|push(?:es|ed|ing)?|tension|load(?:s|ed|ing)?|force)\b`;
const BETWEEN = String.raw`((?:[^.,;:]|[.,](?=\d)){0,60}?)`;
const EDGE = String.raw`(?:edge-(left|right|bottom|top)|(left|right|bottom|top|lower|upper)(?:[\s-]*hand)?\s+(?:edge|side|end)|edges?\s+(?:at\s+|where\s+)?([xy])\s*=)`;
const LOAD_WAY = new RegExp(String.raw`${LOADS}${BETWEEN}\b(?:(?:along|in|parallel\s+to)\s+(?:the\s+|its\s+)?[+-]?(x|y|width|length)(?![a-z0-9])(?!\s*=)|(width|length)wise\b)`, "g");
const LOAD_EDGE = [
  new RegExp(String.raw`${LOADS}${BETWEEN}${EDGE}(?!\s+(?:is\s+|are\s+)?(?:held|clamped|fixed|free|supported|restrained|pinned|gripped)\b)`, "g"),
  new RegExp(String.raw`()\b${EDGE}[^.,;:]{0,12}?\s+(?:is|are|gets|carries|takes)\s+(?:then\s+|being\s+|a\s+)?${LOADS}`, "g"),
  new RegExp(String.raw`()\band\s+(?:the\s+)?${EDGE}\s+(?:with|by)\s+(?=\d)`, "g"), // "... and the top edge with 1 kN"
];
const ZERO_BEFORE = /(?:(?<![a-z0-9.])0\s*(?:°|º|deg(?:rees?)?)?|\bfib(?:re|er)s?|\bpl(?:y|ies)|\bangles?)\s*(?:is|are|run(?:s|ning)?|lie(?:s)?|laid|counted)?\s*$/;
const HOLDS = /\b(?:hold|held|holding|clamp|fix|support|restrain|pin|grip)/;

const loadWays = (t: string): Set<string> =>
  new Set([...t.matchAll(LOAD_WAY)].filter((m) => !ZERO_BEFORE.test(m[1]) && !HOLDS.test(m[1])).map((m) => m[2] ?? m[3]));

/** The page's axes a plate's in-plane load runs along; `turned` whether the message's x is the page's y, null when its letters are
 * themselves named by the load, so only an edge or a side says which way it runs. */
function loadAxes(t: string, turned: boolean | null): Set<"x" | "y"> {
  const letter = (l: string): "x" | "y" => (turned ? (l === "x" ? "y" : "x") : (l as "x" | "y"));
  const axes = new Set<"x" | "y">();
  for (const way of loadWays(t)) {
    if (way === "width" || way === "length") axes.add(AXIS_OF[way]);
    else if (turned !== null) axes.add(letter(way));
  }
  if (axes.size) return axes;
  for (const pattern of LOAD_EDGE) {
    for (const m of t.matchAll(pattern)) {
      if (HOLDS.test(m[1])) continue;
      const side = m[2] ?? m[3];
      if (side) axes.add(side === "left" || side === "right" ? "x" : "y");
      else if (turned !== null) axes.add(letter(m[4]));
    }
  }
  return axes;
}

/** Whether the message's x is the page's y, the length: it says so, or its x runs along the load and the load along the length. A coupon's
 * load always does, so a coupon pulled along x has its x along the length; a plate's runs as the message says, else along the length. */
function xAlongLength(t: string, plate: boolean): boolean {
  const named = X_ALONG_LENGTH.exec(t)?.[1];
  if (named === "length" || named === "span") return true;
  if (!plate) {
    const ways = loadWays(t);
    return named !== undefined || (ways.has("x") && !ways.has("y"));
  }
  if (named === undefined) return false;
  const axes = loadAxes(t, null);
  return !(axes.size === 1 && axes.has("x"));
}

/** The page's axis the message counts its ply angles from: "x", "y", "both" where it names both, or null where it names neither. The load
 * runs along a coupon's length and, on a plate, the way the message says it does (amendment 22). */
export function angleReference(text: string, plate = true): "x" | "y" | "both" | null {
  const t = plain(text);
  const turned = xAlongLength(t, plate);
  const words = new Set(REFERENCE.flatMap((pattern) => [...t.matchAll(pattern)].map((m) => m[1])));
  const named = new Set<"x" | "y">();
  for (const word of words) {
    if (LOAD_NAMES.includes(word)) {
      const axes = plate ? loadAxes(t, LOAD_NAMES.includes(X_ALONG_LENGTH.exec(t)?.[1] ?? "") ? null : turned) : new Set<"x" | "y">();
      for (const axis of axes.size ? axes : ["y" as const]) named.add(axis);
    } else if (word === "x" || word === "y") named.add(turned ? (word === "x" ? "y" : "x") : word);
    else named.add(AXIS_OF[word]);
  }
  return named.size > 1 ? "both" : named.size === 1 ? [...named][0] : null;
}

/** Whether the message sets its own x and y, so a layup whose axis it does not name is asked about. */
export const setsOwnAxes = (text: string): boolean => OWN_AXES.test(plain(text));

/** A ply's angle counted from x as the page counts it, from y: less 90 degrees, brought into (-90, 90] since a fibre has no arrow. */
export function turnedFromX(angle: number): number {
  let turned = angle - 90;
  while (turned <= -90) turned += 180;
  while (turned > 90) turned -= 180;
  return turned === 0 ? 0 : turned; // never -0
}
