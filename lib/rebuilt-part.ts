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

const UNITS: [string, string][] = [["_mm", "mm"], ["_degrees", "degrees"], ["_count", "count"], ["_percent", "percent"]];
const OUTLINE: Record<string, string> = {
  width_mm: "the part's width, across it (x)", length_mm: "the part's length, along it (y)", diameter_mm: "the part's diameter",
  chord_mm: "the chord of the part's airfoil outline, from its nose to its trailing edge (x)",
  // a NACA four-digit airfoil's digits as the three numbers they stand for (ADR-0226 amendment 14)
  camber_percent: "the largest camber of the part's NACA four-digit airfoil, in percent of its chord (its first digit)",
  camber_position_percent: "where along the chord the airfoil's camber is largest, in percent of the chord from its nose (its second digit, in tenths)",
  thickness_percent: "the airfoil's largest thickness, in percent of its chord (its last two digits)",
};
const AXES: [string, string] = ["across the part (x)", "along the part (y)"];
/** A part whose outline is a NACA airfoil (ADR-0226 amendment 3): x runs along its chord from the nose, y toward its upper surface. */
const CHORDWISE: [string, string] = ["along the chord (x)", "across the chord (y)"];
const CHORD_PLACES: [string, string] = ["along the chord from the nose (x)", "from the chord line toward the upper surface (y)"];
const STEP = /^step_([xyz])(\d+)_mm$/;
const CORNER = /^(inside_)?corner(?:_([a-z]))?_radius_mm$/;
/** Flanges standing on the base wall's straight sides (ADR-0226 amendment 4): one, or several of one height and angle, by letter; a tab
 * along part of a side by its length and where its middle is (amendment 7). */
const FLANGE = /^(flanges?)(?:_([a-z]))?_(height_mm|angle_degrees|length_mm|along(?:_(\d+))?_mm)$/;
/** A bent flange's bend radius at the middle of the wall's thickness (ADR-0226 amendment 5): one radius, or several by letter. */
const BEND = /^bend(?:_([a-z]))?_radius_mm$/;
/** A tab set in from its sheet's edge, and its bend reliefs, as a CAD program draws a tab (ADR-0226 amendment 12): one, or several by letter. */
const INSET = /^tab_inset(?:_([a-z]))?_mm$/;
const RELIEF = /^relief(?:_([a-z]))?_(width|depth)_mm$/;
const BASE: Record<string, string> = { width_mm: "the base wall's width, across it (x)", length_mm: "the base wall's length, along it (y)" };
/** A part of one section swept along its length, its walls standing on each other (ADR-0226 amendment 15): its sizes name `height_mm`. */
const SECTION: Record<string, string> = {
  width_mm: "the width of the part's section, across it (x)",
  height_mm: "the height of the part's section (z), from its bottom to its top: z points from the wall most of its walls stand on toward them, or square to a closed box's widest side",
  length_mm: "the part's length, along it (y), end to end",
};
const SECTION_STEPS: Record<string, [string, string, string]> = {
  x: ["across it (x)", "its side where x is least", "in from its other side"],
  z: ["up it (z)", "its bottom", "down from its top"],
};
const isSection = (held: Set<string>): boolean => held.has("height_mm") && ![...held].some((other) => FLANGE.test(other));
/** A family of holes, slots, cutouts or notches (cut into an airfoil's surface, ADR-0226 amendment 23); those in a flange are placed
 * along it and up it (amendment 6), those in a wall of a section along the part and across their wall (amendment 16). */
// a depth is a notch's alone (ADR-0226 amendment 23)
const FEATURE = /^(?!(?:hole|slot|cutout)_.*depth_mm$)(hole|slot|cutout|notch)(?:_([a-z]))?(?:_(\d+))?_(diameter_mm|length_mm|width_mm|height_mm|depth_mm|corner_radius_mm|x_mm|y_mm|along_mm|up_mm|across_mm|count|pitch_mm|pitch_x_mm|pitch_y_mm|pitch_along_mm|pitch_up_mm|pitch_across_mm|row_pitch_mm|row_pitch_x_mm|row_pitch_y_mm|row_pitch_along_mm|row_pitch_up_mm|row_pitch_across_mm)$/;
const PLURAL: Record<string, string> = { hole: "holes", slot: "slots", cutout: "cutouts", notch: "notches" };

/** The axes a rebuilt part is drawn in, said in words: along and across it, or along its chord from the nose where its outline is a NACA
 * airfoil (its sizes name its chord, ADR-0226 amendment 3). */
export function rebuiltAxes(names: Iterable<string>): string {
  const held = [...names];
  if (held.includes("chord_mm")) return "x along its chord from the nose, y toward its upper surface";
  if (isSection(new Set(held))) return "x across its section, y along it, z up its section";
  return held.some((name) => FLANGE.test(name)) ? "x across its base wall, y along it, z square to it" : "x across it, y along it";
}

/** A named size's unit, from its name's ending. */
export function sizeUnit(name: string): string {
  return UNITS.find(([ending]) => name.endsWith(ending))?.[1] ?? "mm";
}

const ordinal = (n: number): string => `${n}${n % 100 >= 10 && n % 100 <= 20 ? "th" : ({ 1: "st", 2: "nd", 3: "rd" } as Record<number, string>)[n % 10] ?? "th"}`;

/**
 * What a named size of a rebuilt part is, in words, from its name and the other names of the part. A family of holes is said as one
 * (`hole A`) unless the part names its count, then as each and the first of them; x and y are said along and across the chord where
 * the part is an airfoil. A name outside the grammar is said as its own words.
 */
export function sizeRole(name: string, names: Iterable<string> = []): string {
  const held = new Set(names);
  if (isSection(held)) {
    if (name in SECTION) return SECTION[name];
    const step = STEP.exec(name);
    if (step && step[1] === "y") {  // where a wall starts or ends short of the part's ends (ADR-0226 amendment 21)
      return `where a wall of the section starts or ends along the part (y), short of its ends (a stiffener running out): the ${ordinal(Number(step[2]))} such place from its end where y is least (a place as far in from its other end moves with it)`;
    }
    if (step && step[1] in SECTION_STEPS) {
      const [way, start, mirror] = SECTION_STEPS[step[1]];
      return `where a wall of the section stands or turns, ${way}: the ${ordinal(Number(step[2]))} such place from ${start} (a place as far ${mirror} moves with it)`;
    }
  }
  const [x, y] = held.has("chord_mm") ? CHORDWISE : AXES;
  const [atX, atY] = held.has("chord_mm") ? CHORD_PLACES : AXES;
  if (name in BASE && [...held].some((other) => FLANGE.test(other))) return BASE[name];
  if (name in OUTLINE) return OUTLINE[name];
  const flange = FLANGE.exec(name);
  if (flange) {
    const [, word, letter, what, number] = flange;
    const label = letter ? ` ${letter.toUpperCase()}` : "";
    const one = label ? `flange${label}` : "the flange";
    if (what === "length_mm") {
      return word === "flanges" ? `the length of each of the flanges${label} along the side each stands on (a tab, along part of it)`
        : `the length of ${one} along the side it stands on (a tab, along part of it)`;
    }
    if (what.startsWith("along")) {
      if (word !== "flanges") return `where the middle of ${one} is along the side it stands on, from the end of that side`;
      return `where the middle of a flange${label} is along the side it stands on, from the end of that side` + (number ? ` (the ${ordinal(Number(number))} such place)` : "");
    }
    if (what === "height_mm") {
      return word === "flanges" ? `the height of each of the flanges${label}, from the side each stands on` : `the height of ${one}, from the side it stands on`;
    }
    return word === "flanges" ? `the angle each of the flanges${label} is bent from the wall it stands on (90 stands square)`
      : `the angle ${one} is bent from the wall it stands on (90 stands square)`;
  }
  const bend = BEND.exec(name);
  if (bend) {
    if (!bend[1]) return "the radius of the bends, at the middle of the wall's thickness (half the thickness more than inside each bend)";
    const nth = ordinal(bend[1].charCodeAt(0) - "a".charCodeAt(0) + 1);
    return `the radius of bends ${bend[1].toUpperCase()}, at the middle of the wall's thickness (half the thickness more than inside each bend): the ${nth} radius met building the flanges out from the base wall`;
  }
  const inset = INSET.exec(name);
  if (inset) {
    if (!inset[1]) return "how far a tab stands in from the edge of the sheet beside it, where the walls meet drawn sharp (half the thickness where its outside face is flush with that edge)";
    const nth = ordinal(inset[1].charCodeAt(0) - "a".charCodeAt(0) + 1);
    return `how far tabs ${inset[1].toUpperCase()} stand in from the edge of the sheet beside them, where the walls meet drawn sharp: the ${nth} inset met building the flanges out from the base wall`;
  }
  const relief = RELIEF.exec(name);
  if (relief) {
    const said = (reliefs: string) => relief[2] === "width" ? `the width of ${reliefs} beside a tab's ends, along the side it stands on`
      : `the depth of ${reliefs} beside a tab's ends, into the sheet from where the walls meet drawn sharp to their deepest point`;
    if (!relief[1]) return said("the bend reliefs");
    const nth = ordinal(relief[1].charCodeAt(0) - "a".charCodeAt(0) + 1);
    return `${said(`bend reliefs ${relief[1].toUpperCase()}`)}: the ${nth} relief met building the flanges out from the base wall`;
  }
  const step = STEP.exec(name);
  if (step) return `where the outline steps, ${step[1] === "x" ? x : step[1] === "y" ? y : "up the part (z)"}: the ${ordinal(Number(step[2]))} step from the corner`;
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
  const several = held.has(`${family}count`);
  const one = (several ? `each ${word} ${label}` : label ? `${word} ${label}` : `the ${word}`).trim();
  const first = (several ? `the first ${word} ${label}` : label ? `${word} ${label}` : `the ${word}`).trim();
  const many = `${PLURAL[word]} ${label}`.trim();
  const flanged = [...held].some((other) => FLANGE.test(other)); // a cutout may be in a flange, whose own axes its sides then follow
  if (isSection(held)) { // in a wall of a section swept along the part, placed in its own axes (ADR-0226 amendment 16)
    const section: Record<string, string> = {
      width_mm: `the width of ${one}, along the part (y)`,
      height_mm: `the height of ${one}, across its wall of the section`,
      along_mm: `where ${first}'s centre is along the part (y), from its end where y is least`,
      across_mm: `where ${first}'s centre is across its wall of the section, from the wall's lower edge (from its edge where x is least, where the wall lies flat)`,
      pitch_along_mm: `the spacing of the ${many}, centre to centre, along the part (y)`,
      pitch_across_mm: `the spacing of the ${many}, centre to centre, across their wall`,
      row_pitch_along_mm: `the spacing between the rows of ${many}, along the part (y)`,
      row_pitch_across_mm: `the spacing between the rows of ${many}, across their wall`,
    };
    if (what in section && (word !== "slot" || (what !== "width_mm" && what !== "height_mm"))) return section[what];
  }
  const words: Record<string, string> = {
    diameter_mm: `the diameter of ${one}`,
    length_mm: word === "slot" ? `the length of ${one}, tip to tip` : `the length of ${one}`,
    width_mm: `the width of ${one}` + (word === "slot" ? "" : flanged ? ": across the base wall (x), or along the edge in a flange" : `, ${x}`),
    height_mm: `the height of ${one}` + (flanged ? ": along the base wall (y), or up from the edge in a flange" : `, ${y}`),
    corner_radius_mm: `the radius of the rounded corners of ${one}`,
    // a notch cut into an airfoil's surface (ADR-0226 amendment 23): how far in from the surface, at its middle
    depth_mm: `the depth of ${one}, in from the airfoil's surface at its middle`,
    x_mm: `where ${first}'s centre is, ${atX}`,
    y_mm: `where ${first}'s centre is, ${atY}`,
    along_mm: `where ${first}'s centre is along its flange, from the end of the edge the flange stands on`,
    up_mm: `where ${first}'s centre is up its flange, from the edge the flange stands on`,
    across_mm: `where ${first}'s centre is across its wall`,
    count: `how many ${many} in a row`,
    pitch_mm: `the spacing of the ${many}, centre to centre`,
    pitch_x_mm: `the spacing of the ${many}, centre to centre, ${x}`,
    pitch_y_mm: `the spacing of the ${many}, centre to centre, ${y}`,
    pitch_along_mm: `the spacing of the ${many}, centre to centre, along their flange's edge`,
    pitch_up_mm: `the spacing of the ${many}, centre to centre, up their flange`,
    pitch_across_mm: `the spacing of the ${many}, centre to centre, across their wall`,
    row_pitch_mm: `the spacing between the rows of ${many}`,
    row_pitch_x_mm: `the spacing between the rows of ${many}, ${x}`,
    row_pitch_y_mm: `the spacing between the rows of ${many}, ${y}`,
    row_pitch_along_mm: `the spacing between the rows of ${many}, along their flange's edge`,
    row_pitch_up_mm: `the spacing between the rows of ${many}, up their flange`,
    row_pitch_across_mm: `the spacing between the rows of ${many}, across their wall`,
  };
  return words[what];
}
