/**
 * A part rebuilt from its own file as named sizes (ADR-0226), as the page names it. The API answers the rebuild with each size's
 * words (`/v1/part-matches`); a model reopened later holds the sizes by name alone, so the page says them from their names, in the
 * API's own words (`api/src/anisotropy_api/rebuilt_part.py`). Both are held to `tests/fixtures/rebuilt-size-words.json`.
 */

/** The id a model's `design` holds for a part rebuilt from its own file: no library design's. */
export const REBUILT_DESIGN = "rebuilt-from-your-file";
export const REBUILT_NAME = "Your part, rebuilt from its file";
/** How near the drawing at the rebuilt sizes lay to the engineer's file, in millimetres. */
export const REBUILT_WITHIN_MM = 0.01;

const UNITS: [string, string][] = [["_mm", "mm"], ["_degrees", "degrees"], ["_count", "count"]];
const OUTLINE: Record<string, string> = {
  width_mm: "the part's width, across it (x)", length_mm: "the part's length, along it (y)", diameter_mm: "the part's diameter",
};
const STEP = /^step_([xy])(\d+)_mm$/;
const CORNER = /^(inside_)?corner(?:_([a-z]))?_radius_mm$/;
const FEATURE = /^(hole|slot|cutout)(?:_([a-z]))?(?:_(\d+))?_(diameter_mm|length_mm|width_mm|height_mm|corner_radius_mm|x_mm|y_mm|count|pitch_mm|pitch_x_mm|pitch_y_mm|row_pitch_mm|row_pitch_x_mm|row_pitch_y_mm)$/;
const PLURAL: Record<string, string> = { hole: "holes", slot: "slots", cutout: "cutouts" };

/** A named size's unit, from its name's ending. */
export function sizeUnit(name: string): string {
  return UNITS.find(([ending]) => name.endsWith(ending))?.[1] ?? "mm";
}

const ordinal = (n: number): string => `${n}${n % 100 >= 10 && n % 100 <= 20 ? "th" : ({ 1: "st", 2: "nd", 3: "rd" } as Record<number, string>)[n % 10] ?? "th"}`;

/**
 * What a named size of a rebuilt part is, in words, from its name and the other names of the part. A family of holes is said as one
 * (`hole A`) unless the part names its count, then as each and the first of them. A name outside the grammar is said as its own words.
 */
export function sizeRole(name: string, names: Iterable<string> = []): string {
  if (name in OUTLINE) return OUTLINE[name];
  const step = STEP.exec(name);
  if (step) return `where the outline steps, ${step[1] === "x" ? "across the part (x)" : "along the part (y)"}: the ${ordinal(Number(step[2]))} step from the corner`;
  const corner = CORNER.exec(name);
  if (corner) {
    const corners = `the part's rounded ${corner[1] ? "inside " : ""}corners`;
    if (!corner[2]) return `the radius of ${corners}`;
    const nth = ordinal(corner[2].charCodeAt(0) - "a".charCodeAt(0) + 1);
    return `the radius of ${corners} ${corner[2].toUpperCase()}, the ${nth} radius met going round the outline from its corner nearest x = 0, y = 0`;
  }
  const feature = FEATURE.exec(name);
  if (!feature) {
    const ending = UNITS.find(([e]) => name.endsWith(e));
    return (ending ? name.slice(0, name.lastIndexOf("_")) : name).replace(/_/g, " ");
  }
  const [, word, letter, number, what] = feature;
  const label = (letter ?? "").toUpperCase() + (number ?? "");
  const family = name.slice(0, name.length - what.length); // `hole_b_2_`: the family's names begin so
  const several = new Set(names).has(`${family}count`);
  const one = (several ? `each ${word} ${label}` : label ? `${word} ${label}` : `the ${word}`).trim();
  const first = (several ? `the first ${word} ${label}` : label ? `${word} ${label}` : `the ${word}`).trim();
  const many = `${PLURAL[word]} ${label}`.trim();
  const words: Record<string, string> = {
    diameter_mm: `the diameter of ${one}`,
    length_mm: word === "slot" ? `the length of ${one}, tip to tip` : `the length of ${one}`,
    width_mm: `the width of ${one}` + (word === "slot" ? "" : ", across the part (x)"),
    height_mm: `the height of ${one}, along the part (y)`,
    corner_radius_mm: `the radius of the rounded corners of ${one}`,
    x_mm: `where ${first}'s centre is, across the part (x)`,
    y_mm: `where ${first}'s centre is, along the part (y)`,
    count: `how many ${many} in a row`,
    pitch_mm: `the spacing of the ${many}, centre to centre`,
    pitch_x_mm: `the spacing of the ${many}, centre to centre, across the part (x)`,
    pitch_y_mm: `the spacing of the ${many}, centre to centre, along the part (y)`,
    row_pitch_mm: `the spacing between the rows of ${many}`,
    row_pitch_x_mm: `the spacing between the rows of ${many}, across the part (x)`,
    row_pitch_y_mm: `the spacing between the rows of ${many}, along the part (y)`,
  };
  return words[what];
}
