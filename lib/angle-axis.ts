/**
 * The axis a message counts its ply angles from (ADR-0088 amendment 9), as the page's axes name it: x across the width, y along the length,
 * the axis the page counts from (ADR-0065). The same reading as the API's `proposals.angle_reference`, so the page's own patterns and a
 * model's proposal turn the same words the same way: "0 along x" or "angles from the x axis" are turned by 90 degrees into the page's
 * count, "0 along the length" is the page's own, and a message that sets its own x and y and names neither is asked, never copied.
 */

const AXIS = String.raw`(x|y|length|width|load|loading direction|pull|span)`;
const REFERENCE = [
  new RegExp(String.raw`(?<![a-z0-9.])0\s*(?:°|º|deg(?:rees?)?)?\s+(?:is\s+|runs\s+|lies\s+|points\s+)?(?:along|parallel\s+to)\s+(?:the\s+)?${AXIS}(?![a-z0-9])`, "g"),
  new RegExp(String.raw`\b(?:angles?|plies|orientations?|fibre\s+angles?|fiber\s+angles?)\b[^.;:]{0,40}?\b(?:from|relative\s+to|with\s+respect\s+to)`
    + String.raw`\s+(?:the\s+)?${AXIS}(?:[\s-]*axis)?(?![a-z0-9])`, "g"),
];
const AXIS_OF: Record<string, "x" | "y"> = { x: "x", width: "x", y: "y", length: "y", load: "y", "loading direction": "y", pull: "y", span: "y" };
/** A message whose x runs along the length or the load: its axes are the page's turned, so its x is the page's y. */
const X_ALONG_LENGTH = /(?<![a-z0-9])x(?:[\s-]*axis)?\s+(?:runs\s+|is\s+|lies\s+|points\s+)?(?:along|parallel\s+to)\s+(?:the\s+)?(?:length|load|loading direction|pull|span)\b/;
/** A message that sets its own x and y ("take x and y along two edges", "the x axis along ..."). */
const OWN_AXES = /\b(?:take|let|choose|define|put|place)\s+(?:the\s+)?(?:axes\s+)?x\b|(?<![a-z0-9])x(?:\s+and\s+y)?(?:[\s-]*ax[ie]s)?\s+(?:runs?\s+|lies?\s+|is\s+|are\s+|points?\s+)?(?:along|parallel\s+to)\b|\bx[\s-]*axis\b/;

/** Text as the API's guard compares it: one kind of minus and quote mark, spaces collapsed, lower case. */
const plain = (text: string) => text.replace(/[−–]/g, "-").replace(/[“”]/g, '"').replace(/’/g, "'").replace(/\s+/g, " ").trim().toLowerCase();

/** The page's axis the message counts its ply angles from: "x", "y", "both" where it names both, or null where it names neither. */
export function angleReference(text: string): "x" | "y" | "both" | null {
  const t = plain(text);
  const named = new Set<"x" | "y">();
  for (const pattern of REFERENCE) for (const m of t.matchAll(pattern)) named.add(AXIS_OF[m[1]]);
  const axes = X_ALONG_LENGTH.test(t) ? [...named].map((a) => (a === "x" ? "y" : "x")) : [...named];
  return axes.length > 1 ? "both" : axes.length === 1 ? axes[0] : null;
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
