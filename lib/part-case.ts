import type { CaseRecord } from "./studio-api";

/** The longest reason a withdrawal takes, as the service takes it. */
export const WHY_MOST = 400;

/** A day as the page writes it, from the service's time; empty when it does not read. */
export function caseDay(at: string | null): string {
  const day = at ? new Date(at) : null;
  return !day || Number.isNaN(day.getTime()) ? "" : day.toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
}
const on = (at: string | null): string => (caseDay(at) ? ` on ${caseDay(at)}` : "");

/** The job's state beside the model, in a word or two, with the rest when pointed at: null while the job is open, which is every
 * job until an engineer closes it as verified. */
export function caseBadge(record: CaseRecord): { state: "closed" | "changed" | "withdrawn" | "pulled-back"; words: string; title: string } | null {
  if (record.status === "open") return null;
  if (record.status === "withdrawn") {
    return { state: "withdrawn", words: "Withdrawn", title: `Closed as verified${on(record.closed_at)}, then withdrawn${on(record.withdrawn_at)}${record.withdrawn_why ? `: ${record.withdrawn_why}` : "."}` };
  }
  if (record.pulled_back.length) {
    return { state: "pulled-back", words: "Closed as verified · pulled back", title: `Closed as verified${on(record.closed_at)}. A fault in the solver was fixed after this job was solved, so it is not used as a past job until it is solved and closed again.` };
  }
  if (record.changed_since) {
    return { state: "changed", words: "Closed as verified · changed since", title: `Closed as verified${on(record.closed_at)}. The model has changed since: the job remembered is the one that was closed.` };
  }
  return { state: "closed", words: "Closed as verified", title: `Closed as verified${on(record.closed_at)}. This job is remembered as a past job.` };
}

/** Who closed or withdrew the job and when, for a sign-in that may close jobs: null while the job is open. */
export function caseLine(record: CaseRecord): string | null {
  if (record.status === "open") return null;
  const by = (who: string | null): string => (who ? ` by ${who}` : "");
  if (record.status === "withdrawn") return `Withdrawn${by(record.withdrawn_by)}${on(record.withdrawn_at)}${record.withdrawn_why ? `: ${record.withdrawn_why}` : "."}`;
  return `Closed as verified${by(record.closed_by)}${on(record.closed_at)}.`;
}

/** Why a closed job is pulled back, and the two ways out, for a sign-in that may close jobs: null when it is not pulled back. */
export function casePulledBack(record: CaseRecord): string | null {
  if (record.status !== "closed" || !record.pulled_back.length) return null;
  return `A fault in the solver was fixed after this job was solved: ${record.pulled_back.map((f) => f.what).join(" ")} It is not used as a past job until the model is solved again and closed again, or the job is withdrawn.`;
}
