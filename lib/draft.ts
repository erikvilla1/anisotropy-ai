/** A first draft of a part from one sentence (ADR-0163). The start box sends a sentence that names a part a CAD template makes, and says
 * more than its name, to the API's draft (`/v1/workspace/drafts`), with a model reading as on the hosted site: the model picks the
 * template and writes the sentence's sizes as typed shape changes, and the server checks every number, makes the changes on the template
 * and keeps FEA's words. The template's CAD page then shows the part with the changes over it: Apply is the first approval. FEA gets the
 * part and the words, and plans the plies, supports, loads and the run, which the engineer approves a second time. With no model, or past
 * the day's planned requests, the start box opens the work as before (ADR-0124). Pure: `tests/draft.test.ts` runs it in Node. */

import { runCard, type RunCardShown } from "./plan-steps";
import type { Plan } from "./studio-api";
import { asksToStart, readIntent, readBolted, readJoint, readRepair, readScarf, sectionOf, statesValues, type WorkTarget, pulledStrip } from "./work-intent";

/** The templates a draft starts from, as the API names them, and the CAD page each is made on. */
export const DRAFT_TEMPLATES = ["coupon", "plate", "wing", "repair", "repair_on_top"] as const;
export type DraftTemplate = (typeof DRAFT_TEMPLATES)[number];
export type DraftPage = "coupon" | "wing" | "repair";
export const PAGE_OF: Record<DraftTemplate, DraftPage> = { coupon: "coupon", plate: "coupon", wing: "wing", repair: "repair", repair_on_top: "repair" };

/** A draft as a CAD page takes it: the sentence, the template, its typed changes in order (the shape changes of the page's own kind), every
 * line of the plan as the API wrote it, the words FEA is given once the part is applied (empty when the sentence gives FEA none), and the
 * unit system a blank coupon or plate starts in when its sizes are written in inches (empty for the template's own, ADR-0163 amendment 1).
 * `held`: what the part still holds of its template, its loads and ply open (ADR-0251 amendment 3); null where the API says none. */
export type Draft = { id: string; ask: string; template: DraftTemplate; page: DraftPage; changes: Record<string, unknown>[]; lines: string[]; words: string;
  units: string; held: Pick<RunCardShown, "workedAt" | "rest"> | null };
export const STILL_THE_TEMPLATES = "Still the template's, until you set it in FEA";

/** The draft a proposed plan holds, or null when it is no draft the page can make: no template step, or a template it does not know. */
export function draftOf(plan: Plan): Draft | null {
  if (plan.kind !== "draft" || plan.state !== "proposed") return null;
  const first = plan.steps.find((s) => s.tool === "template");
  const template = first?.change?.template;
  if (!(DRAFT_TEMPLATES as readonly unknown[]).includes(template)) return null;
  const known = template as DraftTemplate;
  const changes = plan.steps.filter((s) => s.tool !== "template" && s.tool !== "fea" && s.change).map((s) => s.change as Record<string, unknown>);
  const fea = plan.steps.find((s) => s.tool === "fea")?.change?.words;
  const units = first?.change?.units;
  return { id: plan.id, ask: plan.ask, template: known, page: PAGE_OF[known], changes, lines: plan.steps.map((s) => s.line),
    words: typeof fea === "string" ? fea.trim() : "", units: typeof units === "string" ? units : "", held: heldOf(plan) };
}

function heldOf(plan: Plan): Draft["held"] {
  const card = runCard(plan);
  return card && { workedAt: card.workedAt, rest: card.rest && { ...card.rest, summary: card.rest.summary.replace("this run uses", "the part holds") } };
}

/** What the start box does with the API's answer: open the draft on its CAD page, say the question asked back or why there is no draft
 * under the box, or open the work as before (no model, the day's planned requests used, or an answer the page cannot read). */
export type DraftOutcome =
  | { show: "open"; draft: Draft }
  | { show: "question"; heading: string; words: string }
  | { show: "refused"; heading: string; words: string }
  | { show: "as-before" };

export function draftOutcome(plan: Plan): DraftOutcome {
  if (plan.state === "proposed") { const draft = draftOf(plan); return draft ? { show: "open", draft } : { show: "as-before" }; }
  if (plan.state === "question" && plan.question) return { show: "question", heading: "One question first", words: plan.question };
  if (plan.state === "refused") {
    return { show: "refused", heading: "No first draft for that", words: plan.reason?.trim() || "It could not be made from the templates on offer." };
  }
  return { show: "as-before" };
}

/** Where a sentence goes when no template drafts it (ADR-0163, ADR-0240): one that states sizes is read for the shape of its part ("part"), and any other is
 * opened as before. A repair stated by its own words is opened as before too, sizes or not: that is the repair's page, which works it, where a part's
 * agents hold no patch and would set up the coupon it was tested as. */
export function withoutDraft(sentence: string, sizes: boolean): "part" | "as-before" {
  return sizes && !readRepair(sentence) && !readScarf(sentence) ? "part" : "as-before";
}

/** A question asked back is answered in the same box: the answer goes with the sentence it answers, as a plan's does (coupon-chat.tsx). */
export const withAnswer = (sentence: string, answer: string): string => `${sentence.trim().replace(/[.\s]+$/, "")}. ${answer.trim()}`;

/** Another coupon test than the unnotched tension coupon the template makes: FEA sets those up (ADR-0118). */
const OTHER_TEST = /\b(open[- ]hole|notch(ed)?|filled[- ]hole|compression|compressive|shear|bend(ing)?|flex(ure|ural)|(three|four|3|4)[- ]point|rollers?|loading[- ]nose|(two|2) supports|d5766|d6484|d6641|d3518|d7264|d7078|d638)\b/i;
// a plate by its own name, or a skin, sheet or laminate said to be flat, rectangular or square (ADR-0163 amendment 7)
const NAMED_PLATE = /\b(flat )?(plates?|panels?)\b|\b(?:flat|rectangular|square)\s+(?:[a-z/-]+\s+){0,2}?(?:skins?|sheets?|laminates?)\b/i;
// any other part said in one sentence to be two of flat, rectangular (or square) and so long by so wide, and made of plies: its shape is the plate
// template's whatever its use calls it (ADR-0163 amendment 8), unless it names what the template does not draw or a test's specimen
const TWO_SIZES = /\d(?:\.\d+)?\s*(?:mm|cm|m|in|inch(?:es)?|ft)?\s*(?:x|×|by)\s*\d/i;
const OF_PLIES = /\b(?:layers?|pl(?:y|ies)|laminate[ds]?|lay-?up|laminae?)\b|\[[-+±\d/ ]+\]/i;
const MORE_THAN_FLAT = /\b(?:ribs?|ribbed|stiffen\w*|stringers?|flanges?|webs?|spars?|bends?|bent|curv\w*|radius|radii|fillets?|cut-?outs?|holes|joggles?|taper\w*|sandwich|honeycomb|ducts?|tubes?|tubular|cylind\w*|box(?:es)?|channels?|brackets?|bosses|boss|beams?|strips?|coupons?|specimens?)\b/i;
const isPlate = (said: string): boolean => NAMED_PLATE.test(said) || (OF_PLIES.test(said) && !MORE_THAN_FLAT.test(said)
  && said.split(/(?<=[.!?;])\s+|\n/).some((piece) => [/\bflat\b/i, /\b(?:rectang(?:le|ular)|square)\b/i, TWO_SIZES].filter((sign) => sign.test(piece)).length >= 2));
// a plate held at its edges or pressed on its face bends, which FEA works: a hand calculation it is checked against, homework or the word "laminate"
// does not make it a laminate's page (ADR-0163 amendment 9). Laminate theory asked for by name still does.
const BENDS = /\b(?:pressure|suction|deflect\w*|simply[- ]supported|supports?|supported|clamped|built[- ]in)\b/i;
const LAMINATE_NAMED = /\b(?:laminate (?:response|theory|section|workspace|calculator|tool)|abd(?: matri(?:x|ces))?|classical lamination|clt)\b/i;
const isFeaPlate = (said: string): boolean => {
  const target = readIntent(said)?.target;
  return isPlate(said) && (!target || target === "fea" || (target === "laminate" && BENDS.test(said) && !LAMINATE_NAMED.test(said)));
};
const REPAIR_WORDS = /\b(patch(es)?|repairs?)\b/i;
/** More than the part's name: a number, a layup, or words of what to analyse. "I want to test some coupons" opens the section as before. */
const SAYS_MORE = /\d|\[|\b(check|analy[sz]e|analysis|run|solve|pull(ed)?|push(ed)?|load(ed|s)?|stress(es)?|strain|fail(s|ure)?|holds?|carbon|glass|im7|as4|t300|layup|plies|skin|bond(ed)?)\b/i;

/** The CAD page a sentence's part is drafted on, or null when the sentence is no part a template makes, or only names one: a patch repair,
 * a wing, the unnotched tension coupon, or a flat plate where plates are offered, said as a request with more than the part's name. A
 * bonded joint is no template's: its panel is not a plate to draft. */
export function draftPart(text: string, plates: boolean): DraftPage | null {
  const said = text.trim();
  if (!said || !SAYS_MORE.test(said)) return null;
  // a flat plate stated with its numbers is a plate to draft though the statement ends by asking what to expect or whether to trust the
  // answer, as the start box reads a problem stated so (ADR-0124 amendment 2; ADR-0163 amendment 6): "a 250 x 500 mm panel, ..., what
  // is its deflection?" is drafted, "what is a plate?" is not. A coupon, a wing or a repair asked about keeps the start box's own way.
  if (!asksToStart(said)) return plates && isFeaPlate(said) && statesValues(said) && !readRepair(said) && !REPAIR_WORDS.test(said)
    && !readJoint(said) && !readBolted(said) && !readScarf(said) ? "coupon" : null;
  if (readBolted(said)) return null; // a bolted joint has no CAD template: its own page reads the sentence (ADR-0236)
  if (readScarf(said)) return null; // nor a scarf (ADR-0243)
  if (readJoint(said)) return null; // a bonded joint has no CAD template: its own page reads the sentence (ADR-0184 amendment 3)
  if (readRepair(said) === "start" || REPAIR_WORDS.test(said)) return "repair"; // "a patch bonded on top over a hole" too, which FEA does not read as a repair yet
  const intent = readIntent(said);
  if (intent?.target === "wing") return "wing";
  // a strip told by its layup and its pull is a test to solve on the coupon's page, not a shape to draw (ADR-0124 amendment 6)
  if (intent?.target === "coupon") return OTHER_TEST.test(said) || (pulledStrip(said) && !/\bcoupons?\b/i.test(said)) ? null : "coupon";
  if (plates && isFeaPlate(said)) return "coupon";
  return null;
}

/** Whether the part a sentence would be drafted as is a flat plate, not a coupon of a test (`draftPart`'s last rule). */
export function draftsPlate(text: string, plates: boolean): boolean {
  return draftPart(text, plates) === "coupon" && readIntent(text.trim())?.target !== "coupon";
}

/** Every way the start box answers (ADR-0124, ADR-0163), in the order `routeWorkspace` tries them. The question banks ask at least one
 * question that takes each (`tests/assistant-questions/draft.json`, page "workspace"). */
export const WORKSPACE_ROUTES = ["draft", "workspace-open", "workspace-pick"] as const;
export type WorkspaceAsk =
  | { route: "draft"; page: DraftPage } // a part and more, with a model reading: sent for a first draft, opened on its CAD page
  | { route: "workspace-open"; target: WorkTarget } // a section or a kind of work, opened with the message (a patch repair is FEA's)
  | { route: "workspace-pick" }; // it names no section: the three are offered

/** Who takes a sentence typed in the start box: `components/workspace/use-start.tsx` answers by the route this returns. */
export function routeWorkspace(text: string, opts: { modelReads: boolean; plates: boolean }): WorkspaceAsk {
  const page = opts.modelReads ? draftPart(text, opts.plates) : null;
  if (page) return { route: "draft", page };
  if (readBolted(text)) return { route: "workspace-open", target: "fea" }; // the FEA assistant opens the bolted joint's page, or answers about it (ADR-0236)
  if (readScarf(text)) return { route: "workspace-open", target: "fea" }; // and the scarf's (ADR-0243)
  if (readRepair(text)) return { route: "workspace-open", target: "fea" }; // the FEA assistant opens the repair's page, or answers about it (ADR-0135)
  if (readJoint(text)) return { route: "workspace-open", target: "fea" }; // and the bonded joint's, with the sentence (ADR-0184 amendment 3)
  const intent = readIntent(text);
  if (intent && (intent.start || statesValues(text))) return { route: "workspace-open", target: intent.target }; // a problem stated with its numbers too
  if (intent && sectionOf(intent.target) === "fea") return { route: "workspace-open", target: "fea" };
  return { route: "workspace-pick" };
}

/** Where a draft waits for its CAD page: this tab's session storage, read once by the page it was made for. */
export const DRAFT_KEY = "anisotropy-first-draft";
/** A draft left longer than this is not shown: the engineer has moved on. */
const DRAFT_MS = 10 * 60 * 1000;

type SessionLike = { getItem(key: string): string | null; setItem(key: string, value: string): void; removeItem(key: string): void };

export function putDraft(storage: SessionLike | null | undefined, draft: Draft, now = Date.now()): boolean {
  try { storage?.setItem(DRAFT_KEY, JSON.stringify({ at: now, draft })); return Boolean(storage); } catch { return false; }
}

/** Whether a first draft waits for a page; it is left where it is. */
export function draftWaits(storage: SessionLike | null | undefined, page: DraftPage): boolean {
  try { return (JSON.parse(storage?.getItem(DRAFT_KEY) ?? "null") as { draft?: Partial<Draft> } | null)?.draft?.page === page; } catch { return false; }
}

/** What the part holds of its template as this tab kept it, or null when a row of it cannot be read: a card is whole or not shown. */
function heldKept(held: unknown): Draft["held"] {
  const rows = (given: unknown) => Array.isArray(given) && given.every((r) => typeof r?.what === "string" && typeof r?.value === "string");
  const kept = held as Draft["held"] | undefined;
  return kept && rows(kept.workedAt) && (kept.rest === null || (typeof kept.rest?.summary === "string" && rows(kept.rest.rows))) ? kept : null;
}

/** The draft left for this page, once: read and removed. Null when none was left for it, it is older than ten minutes, or storage is
 * blocked; a draft left for another page stays for that page. */
export function takeDraft(storage: SessionLike | null | undefined, page: DraftPage, now = Date.now()): Draft | null {
  try {
    const stored = storage?.getItem(DRAFT_KEY);
    if (!stored) return null;
    const payload = JSON.parse(stored) as { at?: unknown; draft?: Partial<Draft> };
    const draft = payload.draft;
    if (!draft || draft.page !== page) return null;
    storage?.removeItem(DRAFT_KEY);
    if (typeof payload.at !== "number" || now - payload.at > DRAFT_MS) return null;
    if (typeof draft.ask !== "string" || !(DRAFT_TEMPLATES as readonly unknown[]).includes(draft.template) || !Array.isArray(draft.changes)
      || !Array.isArray(draft.lines)) return null;
    return { id: String(draft.id ?? ""), ask: draft.ask, template: draft.template as DraftTemplate, page, changes: draft.changes, lines: draft.lines.map(String),
      words: typeof draft.words === "string" ? draft.words : "", units: typeof draft.units === "string" ? draft.units : "", held: heldKept(draft.held) };
  } catch {
    return null;
  }
}
