/**
 * A warning that stands on the coupon's page until the fault behind it is gone: the engineer's own ply given another stiffness or name in
 * words while a strength given for the ply before stays, so the failure load rests on the old ply's strength (the fault and the warning of
 * ADR-0144 amendment 42, on the coupon). It is read from the versions the project keeps, so it comes back with the project and leaves when
 * the strength is stated or the change is undone. A value typed in the form is not warned of: its strengths are in view beside it.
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

/** A setup of the history, and whether it was made in words (by the assistant) or by hand. */
type Step = Pick<ModelVersion, "by" | "form">;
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
      // typed by hand the ply is the engineer's own to judge; a constant that was blank belongs to the ply it completes
      next[row] = !held || (step.by === "you" && !PLY.every((k) => same(ply[k], text(before[k])))) ? ply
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
  const listed = (parts: string[]) => (parts.length < 2 ? parts.join("") : `${parts.slice(0, -1).join(", ")} and ${parts[parts.length - 1]}`);
  const unit = unitLabels(unitsOf(after)).stress;
  return `Your own ply changed, but the ${listed(kept.map((row) => `${short(row)} (${formatNumber(Number(text(after[row])), { zeros: false })} ${unit})`))} from before ${kept.length > 1 ? "are" : "is"
    } still used. If the ply is a new one, the failure loads given here may be wrong and too high. State the new ply's ${listed(kept.map(short))}.`;
}
