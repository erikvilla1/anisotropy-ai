/** The factor of safety under a repair's loads (ADR-0136 amendment 14): which one an answer counts, or that it counts none. Every load the
 * repair's page gives is the load itself, so each stands beside `NO_FACTOR` until a factor is counted, and a wording not read here is still
 * seen. Pure: it reads words and says them, and computes nothing. */
import { factorPhrases, readable, runsOf, SAFETY_NAME, spaced, TAKEN } from "./factor-words";
import { multiplesOfLoad } from "./load-multiple";
import { namesFactor, numbersLeft, saidWithoutFigure } from "./numbers-left";

export const NO_FACTOR = "No factor of safety is applied.";
/** How the line on the library's typical values opens (`typicalLine`, ADR-0240). */
export const TYPICAL = "Worked with typical published values, not design values: ";
/** The factor a message states, as a number; "named" where it names one, or more than one, that is not read; undefined where it names none. */
export type SaidFactor = number | "named" | undefined;

const NAME = SAFETY_NAME;
const NAMED = new RegExp(String.raw`\b${NAME}|\bmargins?\b|\bsafety\s+margins?\b|\b(?:reserve|design|load|knock-?down)\s+factors?\b|\bfactors?\s+(?:of\s+)?(?:\d|one|two|three|four|five)|\bfactors?\s+(?:is|are|=|:)\s*\d|\bfactored\b|\bknock-?downs?\b[^.;?!]*\d|\d\s*%?\s+knock-?downs?\b`, "i");
/** "with no safety factor", "without a factor of safety": none, said. */
const NONE = new RegExp(String.raw`\b(?:no|without(?:\s+(?:a|any|the))?)\s+(?:${NAME}|safety\s+margin|margin(?:\s+of\s+safety)?)(?!\s*(?:of|=|is|:)?\s*\d)`, "gi");
/** "what is the factor of safety?" asks for one and states none. */
const ASKED = new RegExp(String.raw`\b(?:what(?:'s|s)?|which|how\s+(?:much|big|large|high))\s+(?:(?:is|are|the|its|our|my|a|of)\s+)*(?:${NAME}|(?:safety\s+)?margins?(?:\s+of\s+safety)?|reserve\s+factor)`, "gi");
/** The sentence that settles which factor counts, whatever the message names before it, as `_SETTLED` in the API's `safety_words.py`: a reply of
 * "2" put behind "2 on the adhesive and 1.5 on the plies" would be one more number that is not read. */
const SETTLED = /\bcount\s+(?:a\s+factor\s+of\s+safety\s+of\s+([0-9]+(?:\.[0-9]+)?)\s+and\s+no\s+other|no\s+factor\s+of\s+safety)\b(?!\.?[0-9])\.?/gi;
/** The factor the last settling sentence of a readable text says is counted, `null` where it says none is; undefined without one. */
function settledIn(text: string): number | null | undefined {
  const last = [...text.matchAll(SETTLED)].at(-1);
  return !last || (last[1] !== undefined && Number(last[1]) < 1) ? undefined : last[1] === undefined ? null : Number(last[1]);
}
const counted = (text: string) => factorPhrases(text).filter((phrase) => phrase.value !== null);
/** The message with the factor of safety it counts in figures ("a safety factor of at least two and a half" as "a safety factor of 2.5"). */
export function factorInFigures(message: string): string {
  let text = readable(message);
  for (const { start, end, name, value, before } of counted(text).reverse()) text = `${text.slice(0, start)}${before ? `${value} ${name}` : `${name} of ${value}`}${text.slice(end)}`;
  return text;
}

/** The factor a message states (`factorPhrases` holds the rule): named, and not counted, where it names more than one factor or margin. */
export function saidFactor(message: string): SaidFactor {
  const read = namedIn(message);
  return typeof read === "number" && settledIn(readable(message)) === undefined && leftIn([message], read).length ? "named" : read;
}
/** The factor a message names in its own words, before the numbers beside it are accounted for (`leftIn`). */
function namedIn(message: string): SaidFactor {
  const settled = settledIn(readable(message));
  if (settled !== undefined) return settled ?? undefined;
  const text = readable(message).replace(NONE, " ").replace(ASKED, " ~ "); // a mark, so that no number before what is asked joins one behind it
  if (!NAMED.test(text)) return undefined;
  const [own, ...more] = counted(text);
  if (!own || more.length) return "named";
  const beside = `${text.slice(0, own.start)} ${text.slice(own.end)}`;
  if (NAMED.test(beside) || beside.split(SENTENCES).some(namesFactor)) return "named";
  return beside.split(SENTENCES).some((sentence) => bareNumber(sentence) !== null) ? "named" : own.value!; // "a factor of safety of 2... I mean 3"
}

/** Words beside a number that is the factor's own again, which put it on once more or change it. */
const AGAIN = /\b(?:multipl\w+|times|again|another|also|too|each|more|extra|plus|add|both|top|well|then)\b|[x×*+]/i;
/** A sentence of the load, whose multiple or percentage is the load's and not the factor's. */
const OF_LOAD = /\b(?:loads?|pull|tension)\b/i;
/** Every number, and every word that scales, that nothing reads from the sentence that states the factor `counts` to the end of `messages`, in
 * the person's own words: that sentence, or the part of it that holds the number where it states the factor or is long. A sentence that
 * settles the factor, or a message that states it and nothing else, ends what stands before it. */
function leftIn(messages: readonly string[], counts: number): string[] {
  const settles = (message: string) => settledIn(readable(message)) !== undefined, alone = (message: string) => /[0-9]/.test(message) && stated(message).length > 0 && !askedWords(message);
  const from = Math.max(0, messages.findLastIndex((message) => settles(message) || alone(message))), found: string[] = [];
  let counting = false;
  for (const message of messages.slice(from)) {
    if (settles(message)) { counting = true; continue; }
    // a factor or a reduction named with no figure before the one counted is none of the message's other numbers: it is looked for from its start
    const countsHere = spaced(message).split(SENTENCES).some((sentence) => factorPhrases(sentence).some((phrase) => phrase.value === counts));
    for (const sentence of spaced(message).split(SENTENCES)) {
      const phrases = factorPhrases(sentence).filter((phrase) => phrase.value !== null);
      counting ||= phrases.some((phrase) => phrase.value === counts);
      if (!counting && !countsHere) continue;
      for (const run of numbersLeft(sentence, [...phrases, ...multiplesOfLoad(sentence)]).filter((r) => counting || saidWithoutFigure(r) || (!OF_LOAD.test(sentence) && (/%|per\s?cent/i.test(r.text) || (r.value === null && !/[0-9]/.test(r.text)))))) {
        if (run.value === counts && !AGAIN.test(phrases.reduceRight((text, p) => `${text.slice(0, p.start)} ${text.slice(p.end)}`, sentence))) continue; // the factor itself, said again
        const starts = [0, ...[...sentence.slice(0, run.start).matchAll(/[,;]\s|\s[-–—]\s/g)].map((m) => m.index + m[0].length), ...phrases.filter((p) => p.end <= run.start).map((p) => p.end)];
        const ends = [sentence.length, ...[...sentence.slice(run.end).matchAll(/[,;](?=\s)|\s[-–—]\s/g)].map((m) => run.end + m.index), ...phrases.filter((p) => p.start >= run.end).map((p) => p.start)];
        const end = Math.min(...ends), part = sentence.slice(Math.max(...starts), end), words = phrases.length || sentence.length > QUOTED ? (phrases.some((p) => p.start === end) ? part.replace(LEAD, "") : part) : sentence;
        found.push(words.split(TAKEN).join("").replace(/^[\s.,;:!?]+|[\s.,;:?!]+$/g, ""));
      }
    }
  }
  return [...new Set(found.map((said) => (said.length <= QUOTED ? said : `${said.slice(0, QUOTED).replace(/\s+\S*$/, "")}…`)))];
}
/** The words that start what the page is asked to do, and a short reply: no statement of the loads. */
const DOES = /^\W*(?:(?:yes|no|ok(?:ay)?|thanks?|thank\s+you|hello|hi|good|great|perfect|fine)(?:\s+(?:so\s+much|a\s+lot|very\s+much|that\s+(?:is|will\s+do)|then|now))?\W*$|(?:please\s+)?(?:(?:undo|redo|stop|start|show|open|compare|sketch|draw|plot|print|export|save|solve|run|carry|sweep|try)(?:\s+(?:it|that|this|me|again|now)\b|\W*$|\s+(?:the|an?|every|each|all)\s+(?:[a-z]+\s+){0,3}(?:repair|changes?|slice|analysis|model|mesh|picture|sketch|drawing|report|layup|working|stress(?:es)?|results?|sweep|steps?|search|numbers|table)\b)))/i;
/** What the numbers of a repair's own statement are: its sizes and counts, angles, temperatures and materials by name. */
const ITS_SIZES = /(?:(?<![0-9.,])|(?<=\b(?:step|ply|case|hole|section|figure|table)\s+[0-9]+)(?=[.,]))[0-9.,]+\s*(?:(?:to|and|or|x|×|-|–|(?<![0-9.,]),|(?<=[0-9.,]),(?![0-9.,]))\s*[0-9.,]+\s*)*-?\s*(?:mm|cm|m|in|inch(?:es)?|ft|mils?|µm|um)\b(?![/·])|\b[0-9]+[\s-]+(?:[a-z]+\s+)?(?:steps?|pl(?:y|ies)|holes?|bolts?|sides?|ends?)\b|[±+-]*\b[0-9.]+\s*(?:°|deg\w*|%|per\s?cent)(?:\s*[CF]\b)?|\b(?:step|ply|case|hole|section|figure|table)\s+[0-9]+\b/gi;
/** A load per width said as the load is no factor: "the load is 90 N/mm", "it must take 300 N/mm". */
const STATES_LOAD = /\b(?:loads?|loading|set|change|elastic|carr(?:y|ies)|takes?|sees?|holds?)\b.*[0-9]\s*(?:k?n|lbf?|kips?)\s*(?:\/|per\b)/i;
const OF_A_CHANGE = new RegExp(`[0-9.]+${TAKEN}`, "g"); // a number a carried-out change took
/** Whether a statement has a number that is none of the repair's own sizes nor its load: "3 g manoeuvre", "keep 10 N/mm in hand". */
const numbersElse = (part: string): boolean => !STATES_LOAD.test(part) && /[0-9]/.test(part.replace(OF_A_CHANGE, " ").replace(/\b[A-Z]{1,5}[\s-]?[0-9]{2,}[\w/-]*/g, " ").replace(ITS_SIZES, " "));
/** A question or a request written with no question mark, closely: "do it to ultimate" and "give the glue less credit" are statements beside a factor. */
const ASKS_FOR = /^\W*(?:(?:and|so|then|but|ok(?:ay)?|now|please)\W+)*(?:what|which|how|(?:at|under)\s+(?:what|which)|(?:is|are|can|could|would|should|will|does|did|has|have|had)\s+(?:it|the|this|that|these|those|we|i|you|they|my|our|any|an?|there)|do\s+(?:we|i|you|they)|(?:give|show|tell)\s+(?:me|us)|find\s+(?:me|the|an?|out)|compute|calculate|work\s+out|(?:check|judge|see)\s+(?:if|whether)|estimate|search)\b/i;
/** Every statement from the message that states the factor `counts` on that nothing reads: no question, no number, no factor and nothing the page
 * is asked to do. A second factor can be said in words no reader knows ("knock the bond down for heat"), and no list of words ends that, so
 * each is quoted as it stands and left to the person: one that says nothing of a load is quoted too. */
function besideIt(messages: readonly string[], counts: number): string[] {
  const from = Math.max(0, messages.findLastIndex((message) => settledIn(readable(message)) !== undefined || (stated(message).length > 0 && !askedWords(message)))), found: string[] = [];
  let counting = false;
  for (const message of messages.slice(from)) {
    counting ||= counted(readable(message)).some((phrase) => phrase.value === counts);
    if (!counting) continue;
    for (const sentence of message.split(SENTENCES).map((s) => s.trim())) {
      const phrases = factorPhrases(readable(sentence)), asks = /\?$/.test(sentence) || ASKS_FOR.test(sentence);
      // of a sentence that states a factor, or asks with one, only the parts behind a comma say anything more
      const parts = asks && !phrases.length ? [] : phrases.length ? sentence.split(/[,:]\s+|\s[-–—]\s/).slice(asks ? 1 : 0) : [sentence];
      for (const part of parts) {
        const words = part.toLowerCase().match(/[a-z]+/g) ?? [];
        if ((/[0-9]/.test(part) && !numbersElse(part) && !numbersLeft(spaced(part), multiplesOfLoad(spaced(part))).length) || /\bfactors?\b/i.test(part) || saysNotFactor(part) || factorPhrases(readable(part)).length || part.search(NONE) >= 0 || DOES.test(part) || ASKS_FOR.test(part) || words.every((word) => ONLY.has(word))) continue;
        const said = part.replace(/^[\s.,;:!?]+|[\s.,;:?!]+$/g, "");
        found.push(said.length <= QUOTED ? said : `${said.slice(0, QUOTED).replace(/\s+\S*$/, "")}…`);
      }
    }
  }
  return [...new Set(found)];
}
/** The factors a message states with their number, and whether it says anything beside them. */
const stated = (message: string) => counted(readable(message));
const askedWords = (message: string): boolean => /[0-9]/.test(withoutFactor(message)) || !(withoutFactor(message).toLowerCase().match(/\w+/g) ?? []).every((word) => ONLY.has(word));

const LEAD = new RegExp(String.raw`(?:,\s*)?(?:\b(?:with|using|at|for|and|under|including|given)\s+)?(?:\b(?:an?|the|my|our)\s+)?$`, "i");
/** The message without its factors and margins, so that no figure or word of theirs is read as a load, a size, a count or a multiple. */
export function withoutFactor(message: string): string {
  let text = readable(message).replace(SETTLED, " ");
  for (const { start, end } of factorPhrases(text).reverse()) text = `${text.slice(0, start).replace(LEAD, " ")} ${text.slice(end)}`;
  return tidy(text);
}
const tidy = (text: string): string => text.replace(/\s+([?.!,;])/g, "$1").replace(/\s{2,}/g, " ").replace(/^[\s.,;]+(?![0-9])/, "").trim();

/** The words of a message before the first factor or margin it names: where they ask something whole, that is what is asked, whatever is said of
 * the factor after it ("at what load does it yield with a factor of safety of 2 on the adhesive and 1.5 on the plies"). */
export function askedBeforeFactor(message: string): string {
  const text = readable(message), at = Math.min(factorPhrases(text)[0]?.start ?? text.length, text.match(NAMED)?.index ?? text.length);
  return tidy(text.slice(0, at).replace(LEAD, " ").replace(/(?:,\s*)?(?:\b(?:with|so|and|please)\s+)*\b(?:use|using|take|apply|assume|keep)\s*$/i, " "));
}

/** The words beside a factor in a sentence that states it and nothing else, as `_ONLY` in the API's `safety_words.py` lists them. */
const ONLY = new Set(("a all always and any apply applied assume be count every everything for have hold i in include it its keep kept load loads must need on please should take the "
  + "there throughout to us use used using want we with").split(" "));
export const SENTENCES = /(?<=[.?!;])(?<!\bo\.s\.)(?<!\bos\.)(?<!\b[fs]\.[fs]\.)\s+|\n+/i;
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

const FOLLOWS = new Set("a about adhesive again also an and another apply at be bond but can could do does for glue how i if instead is it just keep let me my now of ok okay on our please repair same say set should so still suppose take the then there this that to under use used using was we well were what when with would you".split(" "));
/** A message that states or changes the load, which ends the question asked at another one before it. */
const OF_A_LOAD = /\b(?:loads?|loaded|loading|pull\w*|push\w*|tension|force|gusts?)\b|\b(?:[km]?n|lbs?|lbf|kips?)\s*(?:\/|per\b)/i;
const OPENS_A_QUESTION = /^\W*(?:(?:and|so|then|but|ok(?:ay)?|now|please|so\s+then)\W+)*(?:what|which|how|does|do|did|is|are|will|would|can|could|has|have|had|should|at\s+(?:what|which)|under\s+(?:what|which)|find|give|show|tell|compute|calculate|work\s+out|check|judge|estimate|see\s+(?:if|whether)|search)\b/i;
/** The question a message goes on from, where it says nothing but the factor of safety, or repeats that question with it: "With a factor of safety of
 * 2?" after "Is it still elastic at 120 N/mm?" asks that again with the factor in it, at the 120 N/mm asked at and never at the load stated.
 * Null where it says more, or where no question stands before it: other factors said alone, and words with no number and no question, stand
 * between them, and so do changes of anything but the load; a load or another question ends the search. `talk` is the person's messages, with or without this one as the last. */
export function askedAgain(message: string, talk: readonly string[]): string | null {
  const factor = saidFactor(message), none = factor === undefined && message.search(NONE) >= 0;
  if (typeof factor !== "number" && !none) return null;
  const wordsOf = (text: string) => text.toLowerCase().match(/[a-z]+/g) ?? [], bare = (text: string) => withoutFactor(withoutNone(text));
  const asks = (text: string) => /\?\s*$/.test(text) || OPENS_A_QUESTION.test(text);
  const only = (text: string) => (typeof saidFactor(text) === "number" || text.search(NONE) >= 0) && !/[0-9]/.test(bare(text)) && wordsOf(bare(text)).every((word) => FOLLOWS.has(word) || ONLY.has(word));
  const said = talk.at(-1) === message ? talk.slice(0, -1) : talk, before = said.findLast((text) => !only(text) && ((/[0-9]/.test(bare(text)) && OF_A_LOAD.test(text)) || readable(text).split(SENTENCES).some((s) => asks(s.trim()))));
  const asked = before === undefined ? undefined : readable(before).split(SENTENCES).map((s) => s.trim()).filter(Boolean).at(-1);
  if (asked === undefined || !asks(asked)) return null;
  const question = bare(asked).replace(/[\s?.!,;]+$/, ""), known = new Set(wordsOf(question)), rest = bare(message);
  if (!question || /[0-9]/.test(rest) || !wordsOf(rest).every((word) => FOLLOWS.has(word) || ONLY.has(word) || known.has(word))) return null;
  return none ? `${question} with no factor of safety?` : `Use a factor of safety of ${print(factor as number)}. ${question}?`;
}

/** A message, or a sentence, that is a number with no unit and nothing that says what it numbers: "make it 3", "and with 3?", "no, two and a
 * half", "the factor should be 3". After a factor of safety it may be another factor, or a load: the page asks. A number above 20 is no factor. */
const BARE = new RegExp(String.raw`^(?:\W*(?=\w)(?:(?:and|or|but|no|not|now|then|so|ok|okay|yes|sorry|actually|oh|wait|hm+|maybe|perhaps|better|rather|please|also|i\s+(?:mean|meant|want|need)|let['’]?s|(?:what|how)\s+about|what\s+if|try|use|using|take|make|keep|set|change|put|go|raise|lower|increase|decrease|reduce|bump|`
  + String.raw`it|that|this|them|the|a|an|our|my|factors?|value|number|one|with|for|to|at|of|by|up|down|from|is|was|are|be|should|must|shall|would|could|can|say|only|just|about|least|same|again|instead|=|:|,|;|-|–|\.)(?!\w)\s*)*§|\W*§)\s*(?:(?:instead|then|now|please|rather|is|for|it|this|time|again|though|or\s+(?:more|so)|ok|okay|thanks)\b\s*|not\s+§\s*|[.,;:!?)"”]\s*)*$`, "i");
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
  if (bare || counts === undefined) return bare && bare.value !== counts ? { ...bare, counts: counts! } : null;
  // "For the bond 3.", "Double it for the bond.": a few words with such a number and nothing that says a size or a load
  const text = readable(message).trim(), left = numbersLeft(text);
  if (!left.length || /[?\n]/.test(text) || text.split(/\s+/).length > SHORT || SAYS_A_SIZE.test(text) || namedIn(text) !== undefined || left.some((run) => run.value !== null && (run.value > 20 || run.value < 1))) return null;
  return { text: text.replace(/[\s.,;:!]+$/, ""), value: null, counts };
}
const SHORT = 12;
const SAYS_A_SIZE = /\b(?:steps?|ledges?|lengths?|long|wid(?:e|th|er)|thick\w*|thin\w*|deep|depth|overlaps?|bond\s?-?lines?|diameters?|radius|sizes?|holes?|damage|loads?|pull|tension|strengths?|modulus|stiffness|pressure|temperature|layups?|covers?)\b/i;
/** The page's question after such a number: whether it is the factor of safety, or which one where it is not read ("double it"). */
export function askUnsure({ text, value, counts }: { text: string; value: number | null; counts: number }): { heading: string; lines: string[] } {
  const until = `Until you say, no load is judged with the factor of safety of ${print(counts)} you stated.`;
  return value === null ? { heading: WHICH_FACTOR, lines: [`“${text}” is not read as a factor of safety or as a load. State the factor as one number, “a factor of safety of 2”, or a load or a size with its unit. ${until}`] }
    : { heading: `Is ${print(value)} the factor of safety?`, lines: [`Say yes, or write “a factor of safety of ${print(value)}”. If it is a load or a size, write it with its unit. ${until}`] };
}
const YES = /^\W*(?:yes|yeah|yep|yup|correct|right|exactly|it is|that(?:'s|’s| is) (?:right|it|the factor))\b(?:[\s,]+(?:yes|it|is|that|the|a|factor|of|safety|please|thanks|right|correct|use|that['’]s))*[.!]*$/i;
const SAYS_NONE = /^\W*(?:(?:there\s+is|use|apply|just|please)\s+)*(?:none|no\s+factors?|without(?:\s+(?:a|any|one))?(?:\s+factors?)?)(?:\s+(?:applies|at\s+all|please))*[.!]*$/i;
/** Whether a reply to "Is 3 the factor of safety?" says that it is not, and states no other: "no", "no, a load", "it's a size". */
export const saysNotFactor = (reply: string): boolean => /^\W*(?:(?:no|nope)(?:[\s,]+(?:it|that|this|it['’]s|that['’]s|is|was|not|isn['’]t|thanks|the|a|factor|load|size))*|(?:it|that|this)(?:['’]s|\s+is|\s+was)\s+(?:a|the)\s+(?:load|size))[.!]*$/i.test(reply);
/** Whether a message states one factor of safety, or that none applies, and nothing else. */
export function onlyFactor(message: string): boolean {
  const left = withoutFactor(withoutNone(message)).toLowerCase();
  return (typeof saidFactor(message) === "number" || message.search(NONE) >= 0) && !/[0-9]/.test(left) && (left.match(/\w+/g) ?? []).every((word) => ONLY.has(word));
}
/** A reply to the page's question of the factor, said in full: "2" to "Which factor of safety?" (`value` null), "yes" or "no, 2.5" to "Is 3 the
 * factor of safety?". Null where the message is no reply to it, and is read as any other. */
export function factorReply(value: number | null, reply: string): string | null {
  if (onlyFactor(reply)) return reply;
  if (SAYS_NONE.test(reply)) return "no factor of safety";
  if (value !== null && !/[0-9]/.test(reply) && YES.test(reply)) return `a factor of safety of ${value}`;
  const bare = bareNumber(reply)?.value ?? null;
  return bare === null ? null : `a factor of safety of ${bare}`;
}

/** The sentence a plan's question of the factor belongs to, with the reply that settles it (`SETTLED`), so that the planner never reads the
 * reply as one more number beside those it could not read; null where the reply says no factor. */
export function settledAsk(ask: string, reply: string): string | null {
  const said = factorReply(null, reply), factor = said === null ? undefined : saidFactor(said);
  if (said === null || factor === "named") return null;
  return `${ask.replace(/[.\s]+$/, "")}. Count ${factor === undefined ? "no factor of safety" : `a factor of safety of ${print(factor)} and no other`}.`;
}

const NONE_SAID = new RegExp(String.raw`(?:,\s*)?(?:\b(?:with|and|but)\s+)?${NONE.source}`, "gi");
/** The message without its words that no factor applies, so that "safety" in them is not read as a verdict asked for. */
export const withoutNone = (text: string): string => text.replace(NONE_SAID, " ").replace(/\s+([?.!,;])/g, "$1").replace(/ {2,}/g, " ").trim();

/** The plain record of the factors of safety a person stated (amendment 14): the one an answer `counts`, and every `other` one, or margin
 * "named" and not read, which its line names as not in the load. Whether a load already had a factor put in it is never worked out from the
 * numbers: what was stated is listed, and what was counted is said. */
export type FactorRecord = { counts?: number; others: readonly (number | "named")[]; /** each one "named" and not read, in the person's own words, so that the line names it */ words?: readonly string[];
  /** statements beside the one counted that nothing reads as a factor, in the person's own words: the line quotes them, whatever they mean */ beside?: readonly string[];
  /** the factor that would count is not read: no load is judged or given until it is (`WHICH_FACTOR`) */ unread?: true };
export type FactorSaid = SaidFactor | FactorRecord;
export const recordOf = (factor: FactorSaid): FactorRecord =>
  typeof factor === "object" ? factor : typeof factor === "number" ? { counts: factor, others: [] } : factor === "named" ? { others: ["named"], unread: true } : { others: [] };

/** Every factor or margin a message states, sentence by sentence, in its order: one stated twice is there twice. */
function factorsIn(message: string): (number | "named")[] {
  const each = message.split(SENTENCES).map(saidFactor).filter((f): f is number | "named" => f !== undefined);
  const whole = saidFactor(message);
  return each.length || whole === undefined ? each : [whole];
}
/** The most of the person's own words that a line repeats of a factor not read. */
const QUOTED = 90;
/** The clause of a sentence a number stands in, in no more than `QUOTED` signs and always with the number. */
function clauseOf(sentence: string, run: { start: number; end: number }): { start: number; end: number } {
  const start = Math.max(0, ...[...sentence.slice(0, run.start).matchAll(/[,;]\s/g)].map((m) => m.index + m[0].length)), stop = sentence.slice(run.end).search(/[,;]\s/), end = stop < 0 ? sentence.length : run.end + stop;
  return run.end - start > QUOTED ? { start: run.start, end: Math.min(end, run.start + QUOTED) } : { start, end };
}
/** Every factor or margin a message names that is not read, in its own words: from its number or its name to the end of the sentence, and from
 * the clause of a number before them that nothing reads ("elastic at 100 N/mm times 3 with a factor of safety of 2"). */
export function unreadWords(message: string): string[] {
  if (settledIn(readable(message)) !== undefined) return [];
  const sentences = readable(message).split(SENTENCES), each = sentences.filter((s) => namedIn(s) === "named"), cut = (said: string) => (said.length <= QUOTED ? said : `${said.slice(0, QUOTED).replace(/\s+\S*$/, "")}…`);
  return (sentences.some((s) => namedIn(s) !== undefined) || namedIn(message) !== "named" ? each : [readable(message)]).flatMap((sentence) => {
    const text = sentence.replace(ASKED, (all) => " ".repeat(all.length)), names = [text.search(NAMED), text.search(/\b(?:factors?|knock-?downs?)\b/i), ...factorPhrases(text).map((p) => p.start)].filter((at) => at >= 0);
    const left = numbersLeft(text, factorPhrases(text)), first = left.length && left[0].start < Math.min(...names) ? clauseOf(sentence, left[0]).start : sentence.length;
    const from = Math.min(sentence.length, first, ...names), said = cut(sentence.slice(from).replace(/[\s.,;:?!]+$/, "")), shown = from + (said.endsWith("…") ? said.length - 1 : sentence.length);
    return [said, ...left.filter((run) => run.end > shown).map((run) => { const { start, end } = clauseOf(sentence, run); return cut(sentence.slice(start, end).replace(/[\s.,;:?!]+$/, "")); })]; // a number past the end of a long sentence's quote
  }).concat(stated(message).length ? leftIn([message], stated(message)[0].value!) : []).filter((said, i, all) => said !== "" && !all.some((other, j) => j !== i && other.includes(said) && (other !== said || j < i)));
}
/** A message without the words of a factor that is not read, which the page asks about by themselves: "and 3 against failure" names no other
 * repair. A load or a size among them stays. */
export const withoutUnread = (message: string): string => unreadWords(message).filter((words) => !LOAD_GIVEN.test(words) && !new RegExp(ITS_SIZES.source, "i").test(words)).reduce((text, words) => text.replace(words, " "), message);
const LOAD_GIVEN = /[0-9]\s*(?:k?n|lbf?|kips?)\s*(?:\/|per\b)/i;
/** The one factor a message states, said once or more; null where it states none, or more than one. */
function factorOf(message: string): number | null {
  const whole = saidFactor(message), each = factorsIn(message);
  // a sentence that is a bare number may change it: "a factor of safety of 2. No, 3."; so may a number beside no factor of its own: "of 2; for the bond 3"
  return typeof whole === "number" ? whole : whole === "named" && typeof each[0] === "number" && each.every((f) => f === each[0]) && !message.split(SENTENCES).some((s) => bareNumber(s)) && !leftIn([message], each[0]).length ? each[0] : null;
}
/** What a message says of the factor that counts: one, "named" where it is not read, null where none applies, undefined where it says nothing. */
function saysOf(message: string): number | "named" | null | undefined {
  if (settledIn(readable(message)) === null) return null;
  const factor = factorOf(message);
  return factor !== null ? factor : factorsIn(message).length ? "named" : message.search(NONE) < 0 ? undefined : null;
}
/** The record of what the person stated: `talk`, their messages up to this answer's, oldest first, and `own`, the question answered. The
 * question's own factor counts, unless a message after the one that stated it says another: a question answered again after a change goes by
 * the newest. Else the last message that speaks of a factor decides: the one it states, none where it says that none applies, and none until
 * the person says which where it is not read, never an earlier one in its place. */
export function statedFactors(own: string, talk: readonly string[]): FactorSaid {
  const messages = talk.length ? talk : [own], all = messages.flatMap(factorsIn);
  let last = saysOf(own);
  const states = (message: string) => (typeof last === "number" ? factorsIn(message).includes(last) : saysOf(message) === last);
  const from = last === undefined ? 0 : messages.findLastIndex(states) + 1 || messages.length;
  for (const message of messages.slice(from)) { const says = saysOf(message); if (says !== undefined) last = says; }
  const words = [...new Set(messages.flatMap(unreadWords))], quoted = words.length ? { words } : {};
  if (last === "named") return { others: all.includes("named") ? all : [...all, "named"], ...quoted, unread: true }; // so that every line names it
  const left = typeof last === "number" ? leftIn(messages, last) : [];
  if (left.length) return { others: all.includes("named") ? all : [...all, "named"], words: [...new Set([...words, ...left])], unread: true };
  if (typeof last === "number") { const at = all.lastIndexOf(last); const beside = besideIt(messages, last); return { counts: last, others: all.filter((_, i) => i !== at), ...quoted, ...(beside.length ? { beside } : {}) }; }
  return all.length ? { others: all, ...quoted } : undefined;
}

const print = (value: number): string => String(Number(value.toPrecision(6)));
/** How many statements beside the factor its line quotes, the newest ones. */
const SHOWN = 3;
export const NOT_READ = "You name a factor or a margin that is not counted here", NAMED_TOO = "Another factor or margin you name is not in it";
const STATE_ONE = "State one as “a factor of safety of 2”.";
/** The end of every line on a factor stated: a wording the reader does not know is never listed, so the line never says that there is no other. It
 * says that only the one is counted, and that the person has to look for another. */
export const ONLY_ONE = "Only this one factor is counted. Check your message for any other factor, margin or reduction: it is not in these loads.";
/** The same where the factor stated is not in the loads given. */
export const NOR_ANY = "Check your message for any other factor, margin or reduction: it is not in these loads either.";
/** The question in place of an answer that would judge or give a load while the factor named is not read, a sweep's in the same words. */
export const WHICH_FACTOR = "Which factor of safety?";
export const NOT_ONE_FACTOR = "The factor or the margin you name is not read as one factor of safety.";
/** A factor's own words with its one number, which need no quoting beside the ones that are not read. */
const COUNTS_ALONE = new RegExp(String.raw`^${NAME}\s*(?:of|is|=|:)?\s*[0-9]+(?:\.[0-9]+)?$`, "i");
export function whichFactor(factor: FactorSaid): string[] {
  const words = (recordOf(factor).words ?? []).filter((w) => !COUNTS_ALONE.test(w)), read = [...new Set(recordOf(factor).others.filter((f): f is number => typeof f === "number"))].map(print);
  return [`${NOT_ONE_FACTOR} State it as one number, “a factor of safety of 2”, or write “no factor of safety”.`,
    ...(words.length ? [`Stated and not counted: ${words.map((w) => `“${w}”`).join("; ")}.`] : []),
    ...(read.length ? [`You also stated ${read.length > 1 ? `${read.slice(0, -1).join(", ")} and ` : ""}${read.at(-1)}, which ${read.length > 1 ? "are" : "is"} not counted until you say.`] : [])];
}
/** The sentences on what was stated and is not counted, or counted once; empty where there is nothing of it. */
function othersSaid({ counts, others, words = [], beside = [] }: FactorRecord, counted: boolean): string {
  const apart = [...new Set(others.filter((f): f is number => typeof f === "number" && f !== counts))].map(print);
  return [...(counted && others.some((f) => f === counts) ? [`It is counted once: ${print(counts!)} is stated more than once.`] : []),
    ...(apart.length ? [`The ${apart.length > 1 ? "factors" : "factor"} of safety of ${apart.length > 1 ? `${apart.slice(0, -1).join(", ")} and ` : ""}${apart.at(-1)} also stated ${apart.length > 1 ? "are" : "is"} not in it.`] : []),
    ...(!others.includes("named") ? [] : [words.length ? `Stated and not counted: ${words.map((w) => `“${w}”`).join("; ")}.` : `${counts === undefined ? NOT_READ : NAMED_TOO}.`, ...(counts === undefined ? [STATE_ONE] : [])]),
    ...(beside.length ? [`Not read as a factor: ${beside.slice(-SHOWN).map((w) => `“${w}”`).join("; ")}${beside.length > SHOWN ? `, and ${beside.length - SHOWN} before` : ""}.`] : []),
    ...(counts === undefined ? [] : [counted ? ONLY_ONE : NOR_ANY])].map((line) => ` ${line}`).join("");
}
/** The one way a line on the factor of safety leaves (amendment 14): `said`, what became of the factor counted, then each other factor stated
 * by its number, or in the person's own words where it is not read, and that any other has to be looked for. Every line below ends here. */
export const countedLine = (said: string, factor: FactorSaid): string => said + othersSaid(recordOf(factor), !/^The factor of safety of \S+ is not (?:counted|in this)\b/.test(said));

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

/** Whether a line says what became of a factor of safety, or that none is applied. */
export const saysFactor = (line: string): boolean => line.includes(NO_FACTOR) || saysStated(line);

/** Words the page says beside no question, as a run's card or the results band, for a person who states a factor: what became of that one, once,
 * in place of each `NO_FACTOR`. Words of `lib/repair.ts` that give a load carry `NO_FACTOR`, and leave for the page here. */
export function withFactorSaid(words: string, factor: FactorSaid): string {
  const last = words.lastIndexOf(NO_FACTOR);
  if (last < 0) return words;
  const without = (text: string) => text.split(` ${NO_FACTOR}`).join("").split(NO_FACTOR).join("");
  return `${without(words.slice(0, last))}${factorLine(factor)}${words.slice(last + NO_FACTOR.length)}`;
}
/** The words without their line on the factor, where the same card or band says it once under them. */
export const factorUnder = (words: string): string => words.split(` ${NO_FACTOR}`).join("");

/** The line under a sweep, or a change picked, for the message it was asked with. `counted` is the factor the engine counted in it: its pick is
 * held to the load named times that one, and `target` is that product. Without it the pick is held to the load itself, and a factor is not in it. */
export function pickFactorLine(factor: FactorSaid, target?: string | null, counted?: number | null): string {
  const said = recordOf(factor);
  if (typeof counted === "number") return countedLine(`The factor of safety of ${print(counted)} is counted: ${target ? `the pick is held to ${target}, the load named times the factor` : "each allowed load is the elastic limit load over the factor"}. The elastic limit loads are given without it.`,
    { ...said, counts: counted, others: said.counts === undefined || said.counts === counted ? said.others : [...said.others, said.counts] });
  return said.counts !== undefined && target ? countedLine(`The factor of safety of ${print(said.counts)} is not counted: the pick is held to ${target} itself.`, factor) : factorLine(factor);
}

/** An answer's lines with one line on the factor: `line` first where the message states one, in place of each `NO_FACTOR`; else `NO_FACTOR`
 * once, last, or before the line on typical values, which stays the last one. */
export function withFactorLine(lines: readonly string[], line: string | null): string[] {
  const without = (text: string) => text.split(NO_FACTOR).join("").replace(/ {2,}/g, " ").trim();
  if (line !== null) return [line, ...lines.map(without).filter((text) => text !== "")];
  const last = lines.findLastIndex((text) => text.includes(NO_FACTOR));
  const typical = lines.findIndex((text) => text.startsWith(TYPICAL)), end = typical < 0 ? lines.length : typical;
  return last < 0 ? [...lines.slice(0, end), NO_FACTOR, ...lines.slice(end)] : lines.map((text, i) => (i === last ? text : without(text))).filter((text) => text !== "");
}
