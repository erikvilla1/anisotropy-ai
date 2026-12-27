/** The factor of safety under a repair's loads (ADR-0136 amendment 14): which one an answer counts, or that it counts none. Every load the
 * repair's page gives is the load itself, so each stands beside `NO_FACTOR` until a factor is counted, and a wording not read here is still
 * seen. Pure: it reads words and says them, and computes nothing. */
import { factorPhrases, readable, runsOf, SAFETY_NAME } from "./factor-words";

export const NO_FACTOR = "No factor of safety is applied.";
/** The factor a message states, as a number; "named" where it names one, or more than one, that is not read; undefined where it names none. */
export type SaidFactor = number | "named" | undefined;

const NAME = SAFETY_NAME;
const NAMED = new RegExp(String.raw`\b${NAME}|\bmargins?\b|\bsafety\s+margins?\b|\b(?:reserve|design|load|knock-?down)\s+factors?\b|\bfactors?\s+(?:of\s+)?(?:\d|one|two|three|four|five)|\bfactored\b`, "i");
/** "with no safety factor", "without a factor of safety": none, said. */
const NONE = new RegExp(String.raw`\b(?:no|without(?:\s+(?:a|any|the))?)\s+(?:${NAME}|safety\s+margin|margin(?:\s+of\s+safety)?)(?!\s*(?:of|=|is|:)?\s*\d)`, "gi");
/** "what is the factor of safety?" asks for one and states none. */
const ASKED = new RegExp(String.raw`\b(?:what(?:'s|s)?|which|how\s+(?:much|big|large|high))\s+(?:(?:is|are|the|its|our|my|a|of)\s+)*(?:${NAME}|(?:safety\s+)?margins?(?:\s+of\s+safety)?|reserve\s+factor)`, "gi");
const counted = (text: string) => factorPhrases(text).filter((phrase) => phrase.value !== null);
/** The message with the factor of safety it counts in figures ("a safety factor of at least two and a half" as "a safety factor of 2.5"). */
export function factorInFigures(message: string): string {
  let text = readable(message);
  for (const { start, end, name, value, before } of counted(text).reverse()) text = `${text.slice(0, start)}${before ? `${value} ${name}` : `${name} of ${value}`}${text.slice(end)}`;
  return text;
}

/** The factor a message states (`factorPhrases` holds the rule): named, and not counted, where it names more than one factor or margin. */
export function saidFactor(message: string): SaidFactor {
  const text = readable(message).replace(NONE, " ").replace(ASKED, " ");
  if (!NAMED.test(text)) return undefined;
  const [own, ...more] = counted(text);
  if (!own || more.length) return "named";
  const beside = `${text.slice(0, own.start)} ${text.slice(own.end)}`;
  if (NAMED.test(beside) || /\b(?:factors?|knock-?downs?)\b/i.test(beside)) return "named";
  return beside.split(SENTENCES).some((sentence) => bareNumber(sentence) !== null) ? "named" : own.value!; // "a factor of safety of 2... I mean 3"
}

const LEAD = new RegExp(String.raw`(?:,\s*)?(?:\b(?:with|using|at|for|and|under|including|given)\s+)?(?:\b(?:an?|the|my|our)\s+)?$`, "i");
/** The message without its factors and margins, so that no figure or word of theirs is read as a load, a size, a count or a multiple. */
export function withoutFactor(message: string): string {
  let text = readable(message);
  for (const { start, end } of factorPhrases(text).reverse()) text = `${text.slice(0, start).replace(LEAD, " ")} ${text.slice(end)}`;
  return tidy(text);
}
const tidy = (text: string): string => text.replace(/\s+([?.!,;])/g, "$1").replace(/\s{2,}/g, " ").replace(/^[\s.,;]+(?![0-9])/, "").trim();

/** The words beside a factor in a sentence that states it and nothing else, as `_ONLY` in the API's `safety_words.py` lists them. */
const ONLY = new Set(("a all always and any apply applied assume be count every everything for have hold i in include it its keep kept load loads must need on please should take the "
  + "there throughout to us use used using want we with").split(" "));
const SENTENCES = /(?<=[.?!;])(?<!\bo\.s\.)(?<!\bos\.)\s+|\n+/i;
/** The message as it asks for something: a sentence that only states the factor is no request ("Use a factor of safety of 2."), so it is left
 * out whole, and the factor's words are taken out of the others. */
export function askedWithoutFactor(text: string): string {
  const asks = text.split(SENTENCES).filter((sentence) => {
    if (typeof saidFactor(sentence) !== "number") return true;
    const left = withoutFactor(sentence).toLowerCase();
    return /[0-9]/.test(left) || !(left.match(/\w+/g) ?? []).every((word) => ONLY.has(word));
  });
  return withoutFactor(asks.length ? asks.join(" ") : text);
}

/** A message, or a sentence, that is a number with no unit and nothing that says what it numbers: "make it 3", "and with 3?", "no, two and a
 * half", "the factor should be 3". After a factor of safety it may be another factor, or a load: the page asks. A number above 20 is no factor. */
const BARE = new RegExp(String.raw`^\W*(?:(?:and|or|but|no|not|now|then|so|ok|okay|yes|sorry|actually|oh|wait|hm+|maybe|perhaps|better|rather|please|also|i\s+(?:mean|meant|want|need)|let['’]?s|(?:what|how)\s+about|what\s+if|try|use|using|take|make|keep|set|change|put|go|raise|lower|increase|decrease|reduce|bump|`
  + String.raw`it|that|this|them|the|a|an|our|my|factors?|value|number|one|with|for|to|at|of|by|up|down|from|is|was|are|be|should|must|shall|would|could|can|say|only|just|about|least|same|again|instead|=|:|,|;|-|–|\.)(?!\w)\s*)*§\s*(?:(?:instead|then|now|please|rather|is|for|it|this|time|again|though|or\s+(?:more|so)|ok|okay|thanks)\b\s*|not\s+§\s*|[.,;:!?)"”]\s*)*$`, "i");
export function bareNumber(message: string): { text: string; value: number | null } | null {
  let text = readable(message).trim().replace(/§/g, "~");
  const runs = runsOf(text).filter((run) => !/^one$/i.test(run.text));
  for (const { start, end } of [...runs].reverse()) text = `${text.slice(0, start)}§${text.slice(end)}`; // each number as one sign, so that a long one is never tried in parts
  const [run] = runs;
  return !run || !BARE.test(text) || (run.value !== null && (run.value > 20 || run.value < 1)) ? null : { text: run.text.trim(), value: run.value };
}
/** Whether `message`, after the messages of `talk`, may change the factor they state: the number, and the factor that counts until it is told. */
export function factorUnsure(message: string, talk: readonly string[]): { text: string; value: number | null; counts: number } | null {
  const { counts } = recordOf(statedFactors("", talk)), bare = counts === undefined ? null : bareNumber(message);
  return bare && bare.value !== counts ? { ...bare, counts: counts! } : null;
}
const YES = /^\W*(?:yes|yeah|yep|yup|correct|right|exactly|it is|that(?:'s|’s| is) (?:right|it|the factor))\b[\w\s,]*[.!]*$/i;
/** The talk with a "yes" to "is 3 the factor of safety?" said in full. */
export const agreed = (talk: readonly string[]): string[] => talk.map((message, i) => {
  const asked = i > 0 && YES.test(message) && message.length < 40 && !/[0-9]/.test(message) ? factorUnsure(talk[i - 1], talk.slice(0, i - 1)) : null;
  return asked && asked.value !== null ? `a factor of safety of ${asked.value}` : message;
});

const NONE_SAID = new RegExp(String.raw`(?:,\s*)?(?:\b(?:with|and|but)\s+)?${NONE.source}`, "gi");
/** The message without its words that no factor applies, so that "safety" in them is not read as a verdict asked for. */
export const withoutNone = (text: string): string => text.replace(NONE_SAID, " ").replace(/\s+([?.!,;])/g, "$1").replace(/ {2,}/g, " ").trim();

/** The plain record of the factors of safety a person stated (amendment 14): the one an answer `counts`, and every `other` one, or margin
 * "named" and not read, which its line names as not in the load. Whether a load already had a factor put in it is never worked out from the
 * numbers: what was stated is listed, and what was counted is said. */
export type FactorRecord = { counts?: number; others: readonly (number | "named")[] };
export type FactorSaid = SaidFactor | FactorRecord;
export const recordOf = (factor: FactorSaid): FactorRecord =>
  typeof factor === "object" ? factor : typeof factor === "number" ? { counts: factor, others: [] } : { others: factor === "named" ? ["named"] : [] };

/** Every factor or margin a message states, sentence by sentence, in its order: one stated twice is there twice. */
function factorsIn(message: string): (number | "named")[] {
  const each = message.split(SENTENCES).map(saidFactor).filter((f): f is number | "named" => f !== undefined);
  const whole = saidFactor(message);
  return each.length || whole === undefined ? each : [whole];
}
/** The one factor a message states, said once or more; null where it states none, or more than one. */
function factorOf(message: string): number | null {
  const whole = saidFactor(message), each = factorsIn(message);
  return typeof whole === "number" ? whole : whole === "named" && typeof each[0] === "number" && each.every((f) => f === each[0]) ? each[0] : null;
}
/** The record of what the person stated: `talk`, their messages up to this answer's, oldest first, and `own`, the question answered. The
 * question's own factor counts, unless a message after the one that stated it states another: a question answered again after a change goes by
 * the newest. Else the last one stated counts, unless a later message says that none applies. */
export function statedFactors(own: string, talk: readonly string[]): FactorSaid {
  const messages = talk.length ? agreed(talk) : [own], all = messages.flatMap(factorsIn);
  let counts = factorOf(own);
  const from = counts === null ? 0 : messages.findLastIndex((message) => factorsIn(message).includes(counts!)) + 1 || messages.length;
  if (counts !== null || own.search(NONE) < 0) for (const message of messages.slice(from)) counts = factorOf(message) ?? (message.search(NONE) < 0 ? counts : null);
  const at = counts === null ? -1 : all.lastIndexOf(counts), others = all.filter((_, i) => i !== at);
  return counts === null && !others.length ? undefined : counts === null ? { others } : { counts, others };
}

const print = (value: number): string => String(Number(value.toPrecision(6)));
const NOT_READ = "You name a factor or a margin that is not counted here: state it as “a factor of safety of 2”.";
/** The sentences on what was stated and is not counted, or counted once; empty where there is nothing of it. */
function othersSaid({ counts, others }: FactorRecord): string {
  const apart = [...new Set(others.filter((f): f is number => typeof f === "number" && f !== counts))].map(print);
  return [...(others.some((f) => f === counts) ? [`It is counted once: ${print(counts!)} is stated more than once.`] : []),
    ...(apart.length ? [`The ${apart.length > 1 ? "factors" : "factor"} of safety of ${apart.length > 1 ? `${apart.slice(0, -1).join(", ")} and ` : ""}${apart.at(-1)} also stated ${apart.length > 1 ? "are" : "is"} not in it.`] : []),
    ...(others.includes("named") ? [NOT_READ] : [])].map((line) => ` ${line}`).join("");
}
/** The line on a factor counted, `said`, with what else was stated. */
export const countedLine = (said: string, factor: FactorSaid): string => said + othersSaid(recordOf(factor));

/** The line under a repair's loads: that none is counted, or what the one stated did. `judged` is the load an answer judged with the factor
 * in it; `plain` words an answer that gives no load the repair reaches: the repair "as stated", or its stresses "at the load". */
export function factorLine(factor: FactorSaid, judged?: string | null, plain?: "stated" | "stress"): string {
  const { counts } = recordOf(factor);
  if (counts === undefined) return countedLine(NO_FACTOR, factor);
  const name = `The factor of safety of ${print(counts)}`;
  return countedLine(judged ? `${name} is in the ${judged} judged here. The loads the repair reaches are given without it.`
    : plain === "stated" ? `${name} is not in this: it is the repair as stated.`
    : plain === "stress" ? `${name} is not counted: every load and stress here is given without it.`
    : `${name} is not counted: these are the loads the repair reaches, not the loads it allows.`, factor);
}

/** Whether a line is the one on a factor the message states: a card keeps it whatever else it sets anew. */
export const saysStated = (line: string): boolean => line.startsWith(`${NO_FACTOR} `) || /^The factor of safety of \d/.test(line);

/** A sentence that ends with `NO_FACTOR`, for a message that states a factor: what became of that one in its place. */
export const withFactorSaid = (sentence: string, factor: FactorSaid): string => sentence.split(NO_FACTOR).join(factorLine(factor));

/** The line under a sweep, or a change picked, for the message it was asked with. `counted` is the factor the engine counted in it: its pick is
 * held to the load named times that one, and `target` is that product. Without it the pick is held to the load itself, and a factor is not in it. */
export function pickFactorLine(factor: FactorSaid, target?: string | null, counted?: number | null): string {
  const said = recordOf(factor);
  if (typeof counted === "number") return countedLine(`The factor of safety of ${print(counted)} is counted: ${target ? `the pick is held to ${target}, the load named times the factor` : "each allowed load is the elastic limit load over the factor"}. The elastic limit loads are given without it.`,
    { counts: counted, others: said.counts === undefined || said.counts === counted ? said.others.filter((f) => f !== "named") : [...said.others, said.counts] });
  return said.counts !== undefined && target ? countedLine(`The factor of safety of ${print(said.counts)} is not counted: the pick is held to ${target} itself.`, factor) : factorLine(factor);
}

/** An answer's lines with one line on the factor: `line` first where the message states one, in place of each `NO_FACTOR`; else `NO_FACTOR`
 * once, last. */
export function withFactorLine(lines: readonly string[], line: string | null): string[] {
  const without = (text: string) => text.split(NO_FACTOR).join("").replace(/ {2,}/g, " ").trim();
  if (line !== null) return [line, ...lines.map(without).filter((text) => text !== "")];
  const last = lines.findLastIndex((text) => text.includes(NO_FACTOR));
  return last < 0 ? [...lines, NO_FACTOR] : lines.map((text, i) => (i === last ? text : without(text))).filter((text) => text !== "");
}
