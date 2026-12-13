/** A value a message stated that the setup did not take (ADR-0088 amendment 12): a row the reader proposed from the message and the guard
 * refused, with why, kept beside the setup until that row changes. While one stands the page does not say the setup is ready to run: a
 * run would use the setup's own value for that row, which the engineer never chose. A load stated per unit of width, in words the reader
 * did not know, once ran at the default travel of the nose under "Ready to run". */
import type { ProposalAnswer } from "./studio-api";
import { fieldByKey, PLY_KEYS, type StudioForm } from "./studio-form";

export type StatedUnset = {
  /** The row the reader offered: a form row, or "force", "displacement" or "layup", which set several. */
  key: string;
  /** Why it was not applied, as the guard or the page said it. */
  reason: string;
  /** The rows it would have set, as they stood when it was not: it stands until one of them changes. */
  was: StudioForm;
};

/** Reasons that say the message never stated the row: one the page did not offer, one proposed twice (the first stands), or words that do
 * not say what the model read into them. */
const NOT_STATED = /^(?:not a row on offer|proposed twice|the quoted words do not say)/;

/** The form rows an offered row sets: a force or a travel sets the loading's kind and amount, a layup every ply row and the mirror. */
export function rowsOf(key: string): string[] {
  if (key === "force" || key === "displacement") return ["control", "value"];
  if (key === "layup") return ["symmetric", ...PLY_KEYS];
  return [key];
}

const isRow = (key: string) => key === "force" || key === "displacement" || key === "layup" || key in fieldByKey;

/** What a card's apply left unset of what its message stated: each refused row of the setup that the applied rows do not set, and a
 * layup the page could not read (`layupNote`, from `couponRowsFrom`). `form` is the setup after the apply. */
export function statedUnset(dropped: ProposalAnswer["dropped"], applied: StudioForm, form: StudioForm, layupNote: string | null = null): StatedUnset[] {
  const out: StatedUnset[] = [];
  const add = (key: string, reason: string) => {
    const sets = key === "layup" ? PLY_KEYS : rowsOf(key); // a mirror ticked alone is no layup
    if (out.some((u) => u.key === key) || sets.some((row) => row in applied)) return;
    out.push({ key, reason, was: Object.fromEntries(rowsOf(key).map((row) => [row, form[row] ?? ""])) });
  };
  for (const d of dropped) if (isRow(d.key) && !NOT_STATED.test(d.reason)) add(d.key, d.reason);
  if (layupNote) add("layup", "not a layup the page reads");
  return out;
}

/** Those still unset: one whose rows changed since, in the model tree or by a later message, is the engineer's now. */
export const stillUnset = (unset: readonly StatedUnset[], form: StudioForm): StatedUnset[] =>
  unset.filter((u) => Object.entries(u.was).every(([row, value]) => (form[row] ?? "") === value));

/** The name the chat gives a row left unset: "Load" for a force or a travel, "Layup", else the row's own label as `label` gives it. */
export function unsetName(key: string, label: (key: string) => string): string {
  if (key === "force" || key === "displacement") return "Load";
  if (key === "layup") return "Layup";
  return label(key).replace(/ \([^)]*\)$/, "");
}
