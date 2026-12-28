/**
 * An own ply of the coupon that becomes another while it holds the strengths of the ply before, on the page (ADR-0144 amendment 45).
 *
 * A message that makes it another is held until the engineer says what the strengths are: `strengthsLeft`, `strengthsQuestion` and
 * `strengthsAnswer` are the API's `ply_strengths.py`, held to it by `tests/fixtures/setup-tools/ply-strengths.json`.
 * A setup changed before that was asked still holds the old strengths, so a warning stands on it (amendment 42). It is read from the
 * versions the project keeps, so it comes back with the project and leaves when the strength is stated, the engineer says that it still
 * holds, or the change is undone. A value typed in the form is not warned of: its strengths are in view beside it.
 * Pure, so `tests/ply-strengths.test.ts` holds it.
 */
import type { ModelVersion } from "./model-versions";
import { formatNumber } from "./number-format";
import { fieldByKey, mergeRows, unitLabels, unitsOf, type StudioForm } from "./studio-form";

/** What says which ply an own ply is. */
const PLY = ["own_name", "own_E1", "own_E2", "own_G12", "own_nu12"];
const STRENGTHS = ["own_F1t", "own_F1c", "own_F2t", "own_F2c", "own_F6"];
const text = (value: unknown): string => String(value ?? "").trim();
const same = (a: string, b: string): boolean => a === b || (a !== "" && b !== "" && Number(a) === Number(b));
const pick = (form: StudioForm, keys: string[]): StudioForm => Object.fromEntries(keys.map((key) => [key, text(form[key])]));
const short = (key: string): string => (fieldByKey[key]?.label ?? key).replace("Own material: ", "").replace(/ \([^)]*\)$/, "");

const listed = (parts: string[]) => (parts.length < 2 ? parts.join("") : `${parts.slice(0, -1).join(", ")} and ${parts[parts.length - 1]}`);

/** The strengths a setup still holds for the ply it had, where the rows `stated` make its own ply another: a constant or a name it held is
 * changed or left blank. One that was blank completes the ply. None with a library material, whose own strengths the run takes. */
export function strengthsLeft(before: StudioForm, after: StudioForm, stated: string[]): string[] {
  if (text(after.library) || !PLY.some((key) => stated.includes(key) && text(before[key]) && !same(text(before[key]), text(after[key])))) return [];
  return STRENGTHS.filter((key) => !stated.includes(key) && text(after[key]));
}
/** Whether a row speaks of the own ply itself, so that it waits with the rest of the ply while its strengths are asked for. */
export const ofThePly = (key: string): boolean => key.startsWith("own_");
export const isStrength = (key: string): boolean => STRENGTHS.includes(key);
export const strengthNames = (keys: string[]): string => listed(keys.map((key) => key.replace("own_", "")));

export function strengthsQuestion(keys: string[], form: StudioForm): string {
  const many = keys.length > 1, unit = unitLabels(unitsOf(form)).stress;
  return `Your own ply changes, and its ${listed(keys.map((key) => `${key.replace("own_", "")} of ${text(form[key])} ${unit}`))} ${many ? "were" : "was"} given for the ply before. What ${many ? "are they" : "is it"} now? `
    + `Answer "the same" if ${many ? "they still hold" : "it still holds"}, or "not known" to leave ${many ? "them" : "it"} out; then no failure load is given.`;
}

// An answer is read whole: "the same" with more after it is not one
const IT = "(?:(?:it|they|that|those)(?:'s| is| are|'re) )?";
const KEPT = new RegExp(`^(?:yes(?:\\W+(?:it is|they are))?|(?:yes\\W+)?(?:${IT}(?:all )?(?:still )?(?:right|correct|the same|same|unchanged|hold)|(?:they|it) (?:still )?holds?|`
  + "(?:leave|keep) (?:it|them|the strengths?)(?: as (?:it|they) (?:was|is|were|are))?|no change))$");
const GONE = new RegExp(`^(?:no|not|nope|no\\W+(?:it|they) (?:is not|isn't|are not|aren't|do not|don't)|(?:no\\W+)?(?:${IT}(?:not (?:still )?(?:right|known|correct)|no longer (?:known|right|correct)|unknown)`
  + "(?: any ?more)?|(?:i )?(?:do not|don't) (?:know|have)(?: it| them)?|(?:drop|skip) (?:it|them)|leave (?:it|them) out))$");
/** What an answer to the question says of the strengths held: that they still hold, that they are not known, or neither, such as new values. */
export function strengthsAnswer(said: string): "kept" | "gone" | null {
  const words = said.toLowerCase().replace(/’/g, "'").replace(/[−–]/g, "-").replace(/\s+/g, " ").replace(/^[ .!,;]+|[ .!,;]+$/g, "");
  return KEPT.test(words) ? "kept" : GONE.test(words) ? "gone" : null;
}
/** Whether a version was made with the engineer's word that the strengths still hold: the message it came from ends in that answer. */
const saidToHold = (why: string | null | undefined): boolean => {
  const parts = (why ?? "").trim().split(/[.?!;]\s+/);
  return parts.length > 1 && strengthsAnswer(parts[parts.length - 1]) === "kept";
};

/** A setup of the history, whether it was made in words (by the assistant) or by hand, and the message it came from. */
type Step = Pick<ModelVersion, "by" | "form"> & { why?: string | null };
/** The ply each strength was given for, by the strength's row. */
type GivenFor = Record<string, StudioForm>;

/** The strengths `form` holds for another ply than the one it now has, in the form's order. `history` ends before `form`, whose own change
 * is `by`: by hand, unless said, until the history holds it. A constant left blank then or now tells no two plies apart. */
export function strengthsKept(history: Step[], form: StudioForm, by: Step["by"] = "you"): string[] {
  let before: StudioForm = {}, given: GivenFor = {};
  const known = new Map<string, GivenFor>(); // a setup gone back to is judged as it was
  for (const step of [...history, { by, form }]) {
    const ply = pick(step.form, PLY), now = pick(step.form, STRENGTHS), key = JSON.stringify([ply, now]);
    const next: GivenFor = {};
    for (const row of STRENGTHS) {
      if (!now[row]) continue;
      const held = given[row] && same(now[row], text(before[row]));
      // typed by hand, or said to be the same, the strength is the engineer's own to judge; a constant that was blank belongs to the ply it completes
      next[row] = !held || ((step.by === "you" || saidToHold(step.why)) && !PLY.every((k) => same(ply[k], text(before[k])))) ? ply
        : Object.fromEntries(PLY.map((k) => [k, given[row][k] || ply[k]]));
    }
    given = known.get(key) ?? next;
    known.set(key, given);
    before = step.form;
  }
  if (text(form.library)) return []; // the run takes the library's own strengths
  return STRENGTHS.filter((row) => given[row] && PLY.some((k) => given[row][k] && text(form[k]) && !same(given[row][k], text(form[k]))));
}

/** The warning, for the setup on the page and for the one a waiting plan's rows would make; null where no strength is another ply's. */
export function strengthsKeptWarning(history: Step[], form: StudioForm, waiting: StudioForm = {}): string | null {
  const after = Object.keys(waiting).length ? mergeRows(form, waiting) : form;
  const kept = (after === form ? strengthsKept(history, form) : strengthsKept([...history, { by: "you", form }], after, "assistant")).filter((row) => !text(waiting[row]));
  if (!kept.length) return null;
  const unit = unitLabels(unitsOf(after)).stress;
  return `Your own ply changed, but the ${listed(kept.map((row) => `${short(row)} (${formatNumber(Number(text(after[row])), { zeros: false })} ${unit})`))} from before ${kept.length > 1 ? "are" : "is"
    } still used. If the ply is a new one, the failure loads given here may be wrong and too high. State the new ply's ${listed(kept.map(short))}.`;
}
