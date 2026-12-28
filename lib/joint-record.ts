/** The record of the factors of safety stated in a bonded joint's conversation (ADR-0184 amendment 50): the lines under every reply that gives a load or a stress. It
 * names what is counted, which is the engine's own factor and nothing else, and what was stated and is not, in the engineer's own words. It keeps the messages, not only
 * the factors read in them: one that gave no answer stays on it whatever its words are. It never says that all is counted, and never that a load has a factor in it
 * already. Pure: it reads what was said and computes no load. */
import { factorPhrases, readable, runsOf, SAFETY_NAME } from "./factor-words";
import { NO_FACTOR } from "./joint";
import { factorNotIn } from "./joint-design";
import { standsOn, type StandsOn } from "./joint-stands";
import { shown } from "./repair";
import type { Uncounted } from "./safety-factor";
import { viewAsked } from "./work-view";

/** The conversation as the record reads it, in its order. */
export type Turn =
  /** a message as typed */
  | { kind: "said"; text: string }
  /** the engineer's word that what this message states does not count */
  | { kind: "leftOut"; text: string }
  /** a message answered by the page itself, which reads no factor: what the message names is not counted */
  | { kind: "answered"; text: string }
  /** a plan worked: the words it was asked with, whether it stated a new joint, the factor held before it and after it, and the one it states. `ended`: every part of it */
  | { kind: "worked"; asks: string; whole: boolean; before: number | null; left: number | null; stated: number | null; ended: boolean; /** factors it states for joints beside this one */ beside?: number[];
    /** its last message answers "Which factor of safety?", asked of the messages it was sent with */ answers?: boolean };

/** Something stated and not counted. `open`: no yes is given beside it, as nothing after it settled what the factor is. */
type Item = { /** the message it is of, whole */ message: string; words: string; value: number | null; open: boolean; why: "other" | "unread" | "shared" | "again" | "unanswered" | "settled" | "within" | "replaced" };
export type FactorRecord = Item[];

const NAMES = /\bfactors?\b|\bmargins?\b|\bsafety\b|\bf\.?o\.?s\b|\b(?:fs|sf|rf)\b|\breserves?\b|\bknock-?downs?\b|\b(?:multipl\w+|doubled?|tripled?|twice|thrice)\b|\btimes\b|%|\bper\s?cent\b/i;
const UNIT_AFTER = /^\s*-?\s*(?:[kmg]?n(?:ewtons?)?|lbf?s?|kips?|mm|cm|m|µm|um|in|inch(?:es)?|ft|mils?|[kmg]?pa|psi|[km]si|pli|deg\w*|°|º)(?![a-z])/i;
/** Whether a message may hold a factor: it names one, or writes a number with no unit. */
const mayHold = (text: string): boolean => NAMES.test(text) || runsOf(readable(text)).some((run) => !UNIT_AFTER.test(readable(text).slice(run.end)));

const THING = String.raw`(?:adherends?|plates?|parts?|sheets?|skins?|members?|laminates?|steps?|sides?|ends?|layers?|overlaps?|joints?|bonds?|adhesives?|straps?|doublers?|loads?|case|of\s+the)`;
/** Words after a factor, or just before it, that repeat it or share it out: how often it counts is then not known. */
const SHARED_AFTER = new RegExp(String.raw`\b(?:each|both)\b(?!\s+${THING}\b)|\b(?:ditto|likewise|squared|cubed|twice|the\s+same|as\s+well|and\s+(?:another|again|one\s+more))\b|[²³]|\btoo\b|\bon\s+top\b|\bfor\b[^.;?!]*\band\s+(?:also\s+)?for\b|\bon\b[^.;?!]*\band\s+(?:also\s+)?on\b`, "i");
const SHARED_BEFORE = /\b(?:each|both)\s+(?:needs?|gets?|takes?|has|have|with|at|to|must|should|are|is|carr(?:y|ies))\b[^.;?!]{0,30}$|\b(?:another|second|further|extra|additional|also|again)\s+(?:an?\s+)?$/i;
const SENTENCE = /(?<=[.?!;])(?<!\b[fos]\.)\s+(?=\S)|\n+/i;
const clip = (text: string): string => { const words = text.replace(/\s+/g, " ").trim(); return words.length <= 160 ? words : `${words.slice(0, 160).replace(/\s+\S*$/, "")}…`; };

type Stated = { words: string; value: number | null; shared: boolean; /** it lowers a strength, and is no factor of safety: which factor holds does not settle it */ lowers?: boolean; /** said to be in a load or a strength already */ within?: boolean };
/** A factor said to be in a value already ("80 N/mm with the factor of safety of 1.5 already in it"): the engine puts the factor on top, and the page says so. */
const WITHIN = /\b(?:already|includ\w+|incorporat\w+|contain\w*|built[\s-]in(?:to)?|factored|baked|allow(?:s|ed)\s+for)\b|\b(?:in|on)\s+it\b/i, NOT_WITHIN = /\b(?:not|no|without|before|excluding|exclud\w+|yet)\b|n['’]t\b/i;
const LOWERS = /\bknock-?\s?downs?\b|\b(?:derat\w+|reduction|degradation)\s+factors?\b/i;
/** Every factor or margin a message states with a number, in its order, each with the sentence it stands in. */
export function statedIn(text: string): Stated[] {
  return readable(text).split(SENTENCE).flatMap((sentence) => {
    const within = WITHIN.test(sentence) && !NOT_WITHIN.test(sentence) ? { within: true } : {};
    const found = factorPhrases(sentence).filter((f) => f.value !== null || !UNIT_AFTER.test(sentence.slice(f.end))) // "the margin of safety at 50 N/mm" states none
      .map((f) => ({ words: clip(sentence), value: f.value, shared: SHARED_AFTER.test(sentence.slice(f.end)) || SHARED_BEFORE.test(sentence.slice(0, f.start)), lowers: LOWERS.test(`${(/\w+\s+$/.exec(sentence.slice(0, f.start)) ?? [""])[0]}${sentence.slice(f.start, f.end)}`), ...within }));
    if (found.length || !new RegExp(SAFETY_NAME, "i").test(sentence)) return found;
    // named, with a bare number further off: "the factor of safety is already fixed at 1.5"
    const bare = runsOf(sentence).filter((run) => !UNIT_AFTER.test(sentence.slice(run.end)) && /^\s*(?:$|[.,;:!?)]|(?:on|for|in|and|or|to|at|against|throughout)\b)/i.test(sentence.slice(run.end)));
    return bare.length ? [{ words: clip(sentence), value: bare.length === 1 ? bare[0].value : null, shared: false, lowers: false, ...within }] : [];
  });
}
/** Whether a sentence adds its factor to one held before, so that both may be meant. */
const ADDS = /\b(?:add(?:s|ed|ing)?|another|on\s+top|also|too|again|second|further|extra|additional(?:ly)?|plus|as\s+well|besides|multipl\w+|both)\b/i;

const plain = (text: string): string => text.toLowerCase().replace(/[^\p{L}\p{N}%½¼¾⅓⅔⅛⅜⅝⅞.]+/gu, " ").replace(/[.\s]+$/, "").trim();
const alike = (a: number | null, b: number | null): boolean => a !== null && b !== null && Math.abs(a - b) < 1e-9 * Math.max(1, Math.abs(a));

/** What was stated in the conversation up to an answer and is not counted in it. `counted` is the factor the engine worked that answer with. */
export function recordOf(turns: readonly Turn[], counted: number | null): FactorRecord {
  let items: Item[] = [], waiting: Extract<Turn, { kind: "said" }>[] = [], left: number | null = null;
  for (const turn of turns) {
    if (turn.kind === "said") { waiting.push(turn); continue; }
    if (turn.kind === "leftOut") { waiting = waiting.filter((m) => m.text !== turn.text); items = items.filter((item) => item.message !== turn.text); continue; }
    if (turn.kind === "answered") {
      const at = waiting.findLastIndex((m) => m.text === turn.text), last = waiting[at];
      if (!last) continue;
      waiting = waiting.filter((_, k) => k !== at);
      const stated = statedIn(last.text), named = NAMES.test(last.text) && mayHold(last.text) && runsOf(readable(last.text)).some((run) => !UNIT_AFTER.test(readable(last.text).slice(run.end)));
      items.push(...stated.map((s): Item => ({ message: last.text, words: s.words, value: s.value, open: !alike(s.value, left) || s.shared, why: s.value === null ? "unread" : s.shared ? "shared" : "other" })));
      if (!stated.length && named) items.push({ message: last.text, words: clip(last.text), value: null, open: true, why: "unread" });
      continue;
    }
    const asked = plain(turn.asks), own = waiting.filter((m) => plain(m.text) !== "" && asked.includes(plain(m.text)));
    if (turn.whole) { items = []; waiting = turn.ended ? [] : own; } else if (turn.ended) waiting = waiting.filter((m) => !own.includes(m));
    left = turn.left;
    if (turn.before !== null && turn.left === null && !turn.whole) items = items.filter((item) => item.why === "unanswered"); // the factor is taken off: that is the engineer's word on what was stated before
    // the planner takes one number for the whole load as the answer, or none, and works no plan that states another: what was asked about is settled by it
    const settled = turn.answers && own.length > 1 ? own.slice(0, -1) : [];
    const answer = turn.left === null ? "no factor of safety" : shown(turn.left);
    items = items.filter((item) => !settled.some((m) => m.text === item.message));
    items.push(...settled.flatMap((m) => statedIn(m.text).filter((s) => !s.lowers).map((s): Item => ({ message: m.text, words: `${answer}: “${s.words}”`, value: null, open: false, why: "settled" }))));
    const stated = (own.length ? own.slice(settled.length).map((m) => m.text) : [turn.asks]).flatMap((text) => statedIn(text).map((s) => ({ ...s, message: text })));
    const adds = stated.some((s) => s.shared || ADDS.test(s.words));
    // a factor stated later and by itself answers what was open before it: what was stated is still named, and may be left out
    if (turn.stated !== null) items = items.map((item) => ({ ...item, open: adds }));
    // one factor in the place of another is said, wherever the first came from: it may have been stated in the page's own field, and stand in no message
    if (!turn.whole && turn.before !== null && turn.left !== null && !alike(turn.before, turn.left))
      items = [...items.filter((item) => item.why !== "replaced"), { message: turn.asks, words: `The factor of safety of ${shown(turn.left)} took the place of ${shown(turn.before)}.`, value: null, open: false, why: "replaced" }];
    items.push(...settled.flatMap((m) => statedIn(m.text).filter((s) => s.lowers).map((s): Item => ({ message: m.text, words: s.words, value: s.value, open: true, why: "unread" }))));
    let times = 0;
    for (const s of stated) {
      if (!s.shared && turn.beside?.some((v) => alike(v, s.value))) continue;
      const same = alike(s.value, turn.left), again = same && times > 0;
      if (same) times += 1;
      items.push({ message: s.message, words: s.words, value: s.value, open: !same || s.shared, why: s.value === null ? "unread" : s.shared ? "shared" : same && s.within ? "within" : again ? "again" : "other" });
    }
    if (turn.before !== null && turn.left !== null && !alike(turn.before, turn.left)) items = items.map((item) => (alike(item.value, turn.before) && item.why === "other" ? { ...item, open: adds } : item));
  }
  const onPage = !alike(counted, left) && counted !== null; // stated in the page's own field since: it answers what was open, as one stated in words does
  const kept = items.filter((item) => !(alike(item.value, counted) && item.why === "other") && !(item.why === "replaced" && !alike(counted, left))).map((item) => (onPage ? { ...item, open: false } : item));
  const lost = waiting.map((m): Item => { const [only, ...more] = statedIn(m.text); return { message: m.text, words: clip(m.text), value: only && !more.length ? only.value : null, open: mayHold(m.text) && !onPage, why: "unanswered" }; });
  const all = [...kept, ...lost];
  return all.filter((item, k) => all.findIndex((other) => other.why === item.why && other.words === item.words && other.value === item.value) === k);
}

/** What the answers beside the record are told of it: a factor is open, so none of them gives a yes. */
export const recordOpen = (record: FactorRecord, left: Uncounted = false): Uncounted => (!record.some((item) => item.open) ? left : left === "value" || left === "both" ? "both" : "factor");

/** One line of the record: `message` is the one it is of, for "Leave it out", or null. */
export type RecordLine = { text: string; message: string | null };
const said = (item: Item): string => {
  if (item.why === "replaced") return item.words;
  if (item.why === "settled") return `Asked which one holds, you answered ${item.words}`;
  const words = `“${item.words}”`, number = item.value === null ? "" : `${shown(item.value)}, `;
  return item.why === "unanswered" ? `This message was not worked, so a factor of safety in it is not counted: ${words}`
    : item.why === "within" ? `You wrote that a value has it in already, and it is counted on top of that value: ${number}${words}`
    : item.why === "again" ? `Stated more than once and counted once: ${number}${words}`
    : item.why === "shared" ? `Not known how often it counts, and counted once at most: ${number}${words}`
    : item.why === "unread" ? `Stated and not counted, as its number was not read as one factor: ${words}`
    : `Stated and not counted: ${number}${words}`;
};
/** What is stated and not counted, in words, for the page beside the talk. */
export const recordSaid = (record: FactorRecord): string[] => record.map(said);
/** The lines under a reply, and the one way its numbers leave the page: what they stand on is said last, always. `words` is all that the reply says: the factor counted is named here only where no word of it does. */
export function recordLines(record: FactorRecord, counted: number | null, words: string, on: StandsOn): RecordLine[] {
  // "The factor of safety of 1.5 is not in these loads" names the factor and counts it nowhere: it is no word that a line counts it, and it need not be said again
  const rest = counted === null ? words : words.replaceAll(factorNotIn(counted), ""), denied = rest !== words;
  const named = counted === null ? /\bno factor of safety\b/i.test(words) : rest.includes(`factor of safety of ${shown(counted)}`) || rest.includes(`own factor of safety`);
  return [...(named || denied ? [] : [{ text: counted === null ? NO_FACTOR : `The factor of safety of ${shown(counted)} is not in these numbers: they are at the load as stated.`, message: null }]),
    ...record.map((item) => ({ text: said(item), message: item.why === "again" || item.why === "settled" || item.why === "replaced" || item.why === "within" ? null : item.message })),
    ...(record.some((item) => item.open) ? [{ text: "If one factor covers them, state it as “a factor of safety of 3” with your own number.", message: null }] : []),
    { text: standsOn(on, counted, counted !== null && named), message: null }];
}

/** What the record reads of a plan's flow and of an entry of the talk. */
type FlowRead = { stage: string; left: string | null; before?: { safety?: { factor?: number } } | null; plan: { ask: string; state?: string; question?: string | null; steps: readonly { tool: string; change?: unknown }[] } };
export type EntryRead = { role: string; text?: string; said?: unknown; flow?: FlowRead; flows?: Record<number, FlowRead>; request?: { ask: string; state: string }; answers?: readonly { question: string }[]; kept?: { role: string; said: readonly object[] } };

/** Every factor of safety a step's values hold, wherever they stand: a case's own, or the ones a comparison tries. */
function factorsAt(value: unknown, within = false): number[] {
  if (typeof value === "number") return within ? [value] : [];
  if (Array.isArray(value)) return value.flatMap((v) => factorsAt(v, within));
  if (typeof value !== "object" || value === null) return [];
  const { path, ...rest } = value as { path?: unknown }, here = path === undefined ? within : path === "safety.factor";
  return Object.values(rest).flatMap((v) => factorsAt(v, here));
}
/** The planner's question of which factor holds (api joint_factor.py, FACTOR_ASKED). */
export const FACTOR_ASKED = "Which factor of safety? Write one number for the whole load.";
/** Whether a plan was asked with the answer to that question, in the message just before it: the sentence it was asked of heads its own. */
const answersIt = (flow: FlowRead, before: readonly EntryRead[]): boolean => {
  const last = before.at(-2), asked = [last?.flow, ...Object.values(last?.flows ?? {})].find((f) => f?.plan.state === "question" && f.plan.question?.trim() === FACTOR_ASKED);
  return before.at(-1)?.role === "user" && asked !== undefined && plain(flow.plan.ask).startsWith(plain(asked.plan.ask));
};
function workedTurn(flow: FlowRead, asks: string, ended: boolean, answers: boolean): Turn[] {
  if (flow.stage !== "approved") return [];
  const change = flow.plan.steps.find((s) => s.tool === "describe")?.change as { whole?: unknown; stated?: { path?: unknown; value?: unknown }[] } | undefined, before = flow.before?.safety?.factor ?? null;
  const stated = change?.stated?.find((e) => e.path === "safety.factor")?.value;
  let left = before;
  if (flow.left) try { left = (JSON.parse(flow.left) as { safety?: { factor?: number } }).safety?.factor ?? null; } catch { /* as it was */ }
  return [{ kind: "worked", asks: `${flow.plan.ask}\n${asks}`, whole: change?.whole === true, before, left, stated: stated === undefined ? null : Number(stated), ended, answers, beside: flow.plan.steps.filter((s) => s.tool !== "describe").flatMap((s) => factorsAt(s.change)) }];
}
/** The talk's entries, up to the one an answer stands in, as the record reads them. */
export const turnsOf = (entries: readonly EntryRead[]): Turn[] => entries.flatMap((e, k): Turn[] => {
  const last = entries[k - 1], asked = last?.role === "user" ? last.text ?? "" : null;
  switch (e.role) {
    case "user": return !e.text || viewAsked(e.text) || entries[k + 1]?.role === "ask" ? [] : [{ kind: "said", text: e.text }];
    case "leftout": return e.text ? [{ kind: "leftOut", text: e.text }] : [];
    case "kept": { const text = e.kept?.role === "user" ? e.kept.said.map((b) => ("text" in b && typeof b.text === "string" ? b.text : "")).join("\n").trim() : ""; return text ? [{ kind: "said", text }, { kind: "answered", text }] : []; }
    case "assistant": return asked !== null && ["answer", "opened"].includes((e.said as { kind?: string } | undefined)?.kind ?? "") ? [{ kind: "answered", text: asked }] : [];
    case "compared": case "cased": return asked !== null ? [{ kind: "answered", text: asked }] : [];
    case "card": return [...new Set(e.answers?.map((a) => a.question))].filter(Boolean).map((text) => ({ kind: "answered", text }));
    case "plan": return e.flow ? workedTurn(e.flow, typeof e.said === "string" ? e.said : "", true, answersIt(e.flow, entries.slice(0, k))) : [];
    case "request": return Object.values(e.flows ?? {}).flatMap((flow) => workedTurn(flow, `${e.request?.ask ?? ""}\n${typeof e.said === "string" ? e.said : ""}`, e.request?.state === "done", answersIt(flow, entries.slice(0, k))));
    default: return [];
  }
});
