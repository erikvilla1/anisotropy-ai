/**
 * What a coupon's setup holds that its run does not take, on the page (ADR-0144 amendment 44): the API's comparison
 * (`run_rows.not_used`, amendment 43), row by row, held to it by `tests/fixtures/setup-tools/run-rows.json`, which the API's tests write.
 * A message the page reads itself, with no planner, is held to it before a row is set: what a run would not take is not set, and is said
 * with why. Pure: it reads the form and the values, and converts nothing.
 */
import { ENABLED } from "./enabled-tests";
import { ofThePly, strengthNames, strengthsLeft, strengthsQuestion } from "./ply-strengths";
import { fieldByKey, formDefinition, libraryOptions, mergeRows, PLATE_TEST, unitLabels, unitsOf, type StudioForm, type StudioValues } from "./studio-form";
import type { PlateLists } from "./studio-plate";
import { workspaceValues } from "./tension-screen";

/** Rows that say who, when or where from, or name a thing in a model's file: no answer rests on them. */
const SAYS_ONLY = new Set(["filled_by", "date", "notes", "size_from", "team_model", "test_data", "material_code", "layup_code", "tab_material", "own_name", "own_source"]);
/** What a run takes where its values leave the row unsaid, beside the defaults that depend on the units. */
const UNSAID: Record<string, string> = { test: "unnotched tension", material_kind: "plies", criteria: "all", units: formDefinition.units };
const UNSAID_DEFAULTS = ["element_size", "overhang"];
const text = (value: unknown): string => String(value ?? "").trim();
const NUMBER = /^[+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?$/i;

function unsaid(key: string, form: StudioForm): string | null {
  if (UNSAID_DEFAULTS.includes(key)) { const f = fieldByKey[key]; return text(f?.defaults?.[unitsOf(form)] ?? f?.default) || null; }
  if (key === "standard" && text(form.test).endsWith("bending")) return "none"; // a bending coupon is run under no standard
  return UNSAID[key] ?? null;
}
const same = (held: string, taken: string): boolean => held === taken || (NUMBER.test(held) && NUMBER.test(taken) && Number(held) === Number(taken));

/** The rows of `keys` that the setup holds and a run of `values` does not take as held, in the order given. */
export function notUsed(form: StudioForm, values: StudioValues, keys: string[] = Object.keys(form)): string[] {
  return [...new Set(keys)].filter((key) => {
    const held = text(form[key]);
    if (!held || !fieldByKey[key] || SAYS_ONLY.has(key) || key.startsWith("name_")) return false;
    const taken = key in values ? text(values[key]) : unsaid(key, form);
    return taken === null || !same(held, taken);
  });
}

/** The coupon tests offered whose run takes a row the form's own test leaves out: the hole of an open-hole coupon, a bending one's span. */
export function testsTaking(key: string, form: StudioForm): string[] {
  // a value of the row's kind that is no default, since a default the page leaves unsaid reads as a row left out
  const probe = { ...form, [key]: fieldByKey[key]?.words[0] ?? "7", ...(key.startsWith("own_") ? { library: "" } : {}) };
  return ENABLED.tests.filter((test) => key in workspaceValues({ ...probe, test }, { supports: [], loads: [], regions: [] }, false));
}

/** Why a run does not take a row, for the engineer. */
export function whyNotUsed(key: string, form: StudioForm): string {
  const material = libraryOptions.find((m) => m.id === text(form.library))?.name;
  if (material && key.startsWith("own_"))
    return `the material is ${material} from the library, and a run uses the library's own values for it, so this would not be used. To use your own ply, give its E1, E2, G12 and nu12 together`;
  const tests = form.test === PLATE_TEST ? [] : testsTaking(key, form);
  return tests.length ? `a run of this coupon does not use it. One in ${tests.join(" or ")} does: name that test with it` : "a run of this coupon does not use it, so the change would be shown and never used";
}

const OWN_STIFFNESS = ["own_E1", "own_E2", "own_G12", "own_nu12"];
const OWN_STRENGTHS = ["own_F1t", "own_F1c", "own_F2t", "own_F2c", "own_F6"];
/** The rows left blank when a coupon is given a whole ply of the engineer's own, as the planner leaves them: the library material, whose
 * place it takes, and each strength held from a ply before that is not given with it. None for a part of a ply, for one that names a
 * library material too, for the ply the coupon already holds, or for a plate, whose check refuses the two together. */
export function ownPlyClears(form: StudioForm, rows: StudioForm): StudioForm {
  if ((rows.test ?? form.test) === PLATE_TEST || text(rows.library) || !OWN_STIFFNESS.every((key) => text(rows[key]))) return {};
  const library = text(form.library) !== "";
  if (!library && OWN_STIFFNESS.every((key) => same(text(form[key]), text(rows[key])))) return {};
  return { ...(library ? { library: "" } : {}), ...Object.fromEntries(OWN_STRENGTHS.filter((key) => text(form[key]) && !text(rows[key])).map((key) => [key, ""])) };
}

export type Stopped = { key: string; reason: string };
/** A ply the message makes another, held until the engineer says what its strengths are (ADR-0144 amendment 45): its rows and what to ask. */
export type HeldPly = { rows: StudioForm; question: string };
/** The rows read from a message as they may go in: with what a whole own ply clears, and a standard's own test on a coupon that names
 * none; without each row that a run of the setup they make would not take, given apart with why. An own ply that becomes another while
 * strengths of the one before would stay is taken out whole (`held`), unless `strengths` says what they are: "kept", or "gone", which
 * leaves blank (`blank`) those the rows do not give. `make` builds that setup. */
export function rowsThatRun(form: StudioForm, read: StudioForm, lists: PlateLists, allTests: boolean,
  make: (rows: StudioForm) => StudioForm = (rows) => mergeRows(form, rows), strengths: "kept" | "gone" | null = null):
  { rows: StudioForm; stopped: Stopped[]; held: HeldPly | null; blank: string[] } {
  const stopped: Stopped[] = [];
  let left = { ...read }, held: HeldPly | null = null;
  for (;;) {
    // the screen's two standards are the tension coupon's, and it writes the test with either
    const test: StudioForm = text(left.standard) && !text(left.test) && !text(form.test) ? { test: UNSAID.test } : {};
    const rows = { ...test, ...left, ...ownPlyClears(form, left) }, next = make(rows);
    const never = notUsed(next, workspaceValues(next, lists, allTests), Object.keys(left));
    let out = never.map((key) => ({ key, reason: whyNotUsed(key, next) }));
    if (!out.length) {
      const kept = strengthsLeft(form, next, Object.keys(rows));
      if (!kept.length || strengths) {
        const blank = strengths === "gone" ? kept : [];
        return { rows: { ...rows, ...Object.fromEntries(blank.map((key) => [key, ""])) }, stopped, held, blank };
      }
      // with another unit system every number of the message is in it, so the whole message waits
      const waits = Object.keys(left).filter((key) => ofThePly(key) || (left.units !== undefined && text(left.units) !== unitsOf(form)));
      held = { rows: Object.fromEntries(waits.map((key) => [key, left[key]])), question: strengthsQuestion(kept, next) };
      const reason = `not set yet: the ${strengthNames(kept)} your ply holds ${kept.length > 1 ? "were" : "was"} given for the ply before. Say what ${kept.length > 1 ? "they are" : "it is"} for the new one`;
      out = waits.map((key) => ({ key, reason }));
    }
    stopped.push(...out);
    left = Object.fromEntries(Object.entries(left).filter(([key]) => !out.some((s) => s.key === key)));
  }
}

/** The rows that change an answer and that a test, or a library material, can leave behind: the hole, the supports, the tabs, a ply of one's own. */
const LEFT_BEHIND = ["hole_diameter", "span", "overhang", "tab_length", ...OWN_STIFFNESS, ...OWN_STRENGTHS];
export type HeldRow = { keys: string[]; named: string; reason: string };
/** What the setup still holds and its run leaves out, each with its value and why, however it got there: a test changed after it was given,
 * the tree, a project from before (ADR-0144 amendment 47). A blank form's own default is no one's input and is not listed. Said at the
 * setup check and in the page's status, before a run: the numbers that come back are of a model without it. */
export function heldNotRun(form: StudioForm, values: StudioValues): HeldRow[] {
  const units = unitsOf(form);
  const kept = notUsed(form, values, LEFT_BEHIND).filter((key) => text(form[key]) !== text(fieldByKey[key]?.defaults?.[units] ?? fieldByKey[key]?.default) && !(key === "tab_length" && Number(form[key]) === 0));
  const label = (key: string) => (fieldByKey[key]?.label ?? key).replace(/ \([^)]*\)$/, "").replace(/^Own material: /, "");
  const own = kept.filter((key) => key.startsWith("own_")), rest = kept.filter((key) => !key.startsWith("own_"));
  const material = libraryOptions.find((m) => m.id === text(form.library))?.name;
  const why = (key: string) => {
    if (form.test === PLATE_TEST) return "a plate takes none";
    const tests = testsTaking(key, form);
    return `the ${text(form.test) || UNSAID.test} test takes none${tests.length ? `. The ${tests.join(" and ")} test${tests.length > 1 ? "s do" : " does"}` : ""}`;
  };
  return [...rest.map((key) => ({ keys: [key], named: `${label(key)}, ${text(form[key])} ${unitLabels(units).length}`, reason: why(key) })),
    ...(own.length ? [{ keys: own, named: `Your own ply’s ${own.map((key) => `${label(key)} ${text(form[key])}`).join(", ")}`,
      reason: material ? `the material is ${material} from the library, with the library’s own values` : "this run does not use it" }] : [])];
}
