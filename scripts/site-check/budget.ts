/** What a run of the site check may spend, and what the month has spent (ADR-0138). The founder's cap, 2026-11-24: one dollar a run, a
 * full run every four days; twenty dollars a month stays as the ceiling. Lowered 2026-12-07 ("massively reduce how much is
 * being spent", ADR-0138 amendment 6): half a dollar a run, five dollars a month; a full run once a week since amendment 8. A question the site reads with a model is asked only while its
 * likely cost, with the judge's share kept back, fits what is left. */

/** The spend of one run, as the ledger keeps it. */
export type Entry = { at: string; mode: string; site: number; judge: number; models?: number };

export const RUN_CAP = 0.5;
export const MONTH_CAP = 5;
/** What one question the site reads with a model is reckoned to cost before any has been measured, on the high side: the site's model
 * (`claude-opus-5-6`) reads a question in about 3,000 tokens and writes a few hundred, near $0.02, and a question of the setup that
 * reads nothing is sent twice. */
export const FIRST_GUESS = 0.04;
/** What the judge is reckoned to cost for each answer it has not graded before (`claude-haiku-5-5`, about 4,000 tokens in). */
export const JUDGE_EACH = 0.001;

/** What an answer's `X-Anisotropy-Model-Cost` header says its calls cost: "<dollars>; calls=<n>; unpriced=<n>" (api/main.py). An unpriced
 * call, or a call with no header (a site from before the header), is counted at the first guess. */
export function headerCost(header: string | undefined | null, calls: number): { dollars: number; calls: number } {
  if (!header) return { dollars: calls * FIRST_GUESS, calls };
  const m = /^\s*([\d.]+)\s*;\s*calls=(\d+)\s*;\s*unpriced=(\d+)/.exec(header);
  if (!m) return { dollars: Math.max(1, calls) * FIRST_GUESS, calls: Math.max(1, calls) };
  return { dollars: Number(m[1]) + Number(m[3]) * FIRST_GUESS, calls: Number(m[2]) };
}

/** The dollars the month of `now` has spent, from the ledger. */
export function monthSpent(ledger: readonly Entry[], now: Date): number {
  const month = now.toISOString().slice(0, 7);
  return ledger.filter((e) => e.at.slice(0, 7) === month).reduce((sum, e) => sum + e.site + e.judge, 0);
}

/** What an answer of the site says it spent, by any route: its cost header, or nothing when it has none (the API writes one whenever a
 * request with no signed-in email called the model, api/main.py). A reader's route that answers without one is counted at the first guess. */
export function answerCost(header: string | undefined | null, reader: boolean): { dollars: number; calls: number } {
  return header || reader ? headerCost(header, 1) : { dollars: 0, calls: 0 };
}

/** What the site says our own checks may still spend on its model this month (`X-Anisotropy-Model-Left`, ADR-0138 amendment 7), or null
 * when it does not say (a site with no limit set). A header that cannot be read leaves nothing. */
export function modelLeft(header: string | undefined | null): number | null {
  if (header === undefined || header === null) return null;
  return /^\s*\d+(\.\d+)?\s*$/.test(header) ? Number(header) : 0;
}

/** Why a run asks the site's model nothing at all, or null: a site that says our own testing has no key of its own there would spend what
 * the customers' questions use (`X-Anisotropy-Model-Key`, ADR-0138 amendment 8). A site that says nothing (a local one, with no sign-in
 * in front of it) is asked as before. */
export function noTestingKey(header: string | undefined | null): string | null {
  return header?.trim() === "site"
    ? "the site has no testing key (ANTHROPIC_API_KEY_TESTING), so its model is asked nothing: it would spend what customers' questions use"
    : null;
}

/** A run's spending: what the site's model has cost so far, measured from every answer of the site, whatever asked for it, against the
 * run's cap. */
export class Budget {
  site = 0;
  questions = 0;
  private over = false;

  /** `cap`: the most this run may spend, the month's ceiling taken into account; `judging`: the answers the judge may have to grade. */
  constructor(readonly cap: number, private readonly judging: number) {}

  /** What the next question the site reads with a model is likely to cost: the mean so far, or the first guess. */
  get next(): number {
    return this.questions ? Math.max(this.site / this.questions, 0.005) : FIRST_GUESS;
  }

  /** Whether one more question the site reads with a model fits, with the judge's share kept back. */
  fits(): boolean {
    return !this.over && this.site + this.next + this.judging * JUDGE_EACH <= this.cap;
  }

  /** The site's model is asked nothing more in this run: the site says our testing may spend no more. */
  close(): void {
    this.over = true;
  }

  /** What an answer of the site cost, as it comes: a question's, a page's being set up, or one that came late. */
  spend(dollars: number): void {
    this.site += dollars;
  }

  /** One more question the site's model was asked for. */
  asked(): void {
    this.questions += 1;
  }

  /** What is left, for the site's model and the judge. */
  get left(): number {
    return this.over ? 0 : Math.max(0, this.cap - this.site);
  }
}

/** The cap of a run: the cap asked for, no more than what the month has left. */
export function runCap(asked: number, ledger: readonly Entry[], now: Date, month = MONTH_CAP): number {
  return Math.max(0, Math.min(asked, month - monthSpent(ledger, now)));
}

/** How many questions the site reads with a model fit a run's cap: at the mean the ledger measured over the last runs that asked any, or
 * the first guess, with a tenth of the cap kept back for the judge. */
export function modelSlots(cap: number, ledger: readonly Entry[]): number {
  const measured = ledger.filter((e) => (e.models ?? 0) > 0).slice(-5);
  const count = measured.reduce((n, e) => n + (e.models ?? 0), 0);
  const each = count ? Math.max(measured.reduce((d, e) => d + e.site, 0) / count, 0.005) : FIRST_GUESS;
  return Math.max(0, Math.floor((cap * 0.9) / each));
}
