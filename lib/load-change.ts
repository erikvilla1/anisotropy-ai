/** A change of the load said in words: an amount with its unit that is a difference from the load held, "raise the load by 5 kN", "take 40 N/mm
 * off the load", "200 N/mm more", "a drop of 40 N/mm", and never the load itself (ADR-0099 amendment 20, ADR-0136 amendment 15). One rule for
 * every page that reads a load: the page works from the load it holds, or gives no Yes and no No. Pure: it reads words, and imports nothing. */

/** What was said: the amount as written, whether it adds (1) or takes away (-1), and where it stands in the text; `phrase` is the whole that says so. `from` is "other" where the
 * amount is measured from something else than the load held, "40 N/mm below the elastic limit", "200 N/mm more than 300 N/mm": no load is known.
 * `sure` is false where the words are none of the whole forms that can only be a change ("by 40", "40 off the load", "40 less than now",
 * "a drop of 40"): the amount may as well be the load itself, and a page that works a changed load asks which is meant instead. */
export interface LoadChange { words: string; sign: 1 | -1; from: "load" | "other"; sure: boolean; start: number; end: number; phrase: string }

const LOADED = String.raw`(?:(?:line|running)\s+load|loads?|loading|pull|push|tension|compression|force|pressure|displacement|stretch|extension|moment|it|that|this|things)`;
/** The load a change is of, between the verb and the amount: "raise the applied load by". */
const ITS = String.raw`(?:(?:the|its|our|my|this|that|an?)\s+)?(?:(?:applied|stated|present|current|design|total|limit|ultimate|allowable|safe|pulling|pushing)\s+)*${LOADED}`;
/** "At the lower 240 N/mm", "the lower skin is pulled by 240 N/mm": which load or which skin, and no change. */
const ITS_OWN = String.raw`\b(?:the|an?|its|our|my|this|that|at|of|with|on|in|under)\s+`;
const UP = String.raw`(?<!${ITS_OWN})(?:ris(?:es?|ing|en)|rose|(?:go(?:es|ing|ne)?|went|com(?:es?|ing)|came|turn(?:s|ed|ing)?|step(?:s|ped|ping)?|bump(?:s|ed|ing)?|push(?:es|ed|ing)?|move[sd]?|bring|brought|take[sn]?|crank(?:s|ed)?|is|was|were|be)\s+up|(?<!\b(?:holds?|holding|held|stands?|keeps?|props?|makes?)\s+)up(?:ped|ping|s)?|increas(?:e|es|ed|ing)|gr(?:ows?|ew|own|owing)|climb(?:s|ed|ing)?|jump(?:s|ed|ing)?|rais(?:e|es|ed|ing)|lift(?:s|ed|ing)?|bump(?:s|ed|ing)?|boost(?:s|ed|ing)?|step(?:s|ped)?|exceed(?:s|ed|ing)?(?=[^.?!;]{0,48}?\sby\s)|gain(?:s|ed|ing)?|increment(?:s|ed)?|higher|greater|larger|bigger|heavier|more|over(?:load(?:s|ed)?|shoots?|shot))`;
const DOWN = String.raw`(?<!${ITS_OWN})(?:drop(?:s|ped|ping)?|fall(?:s|en|ing)?|fell|(?:go(?:es|ing|ne)?|went|com(?:es?|ing)|came|turn(?:s|ed|ing)?|step(?:s|ped|ping)?|move[sd]?|bring|brought|take[sn]?|is|was|were|be)\s+down|(?<=\b(?:${LOADED}|loaded|is|are|was|were|be|been|goes|go)\s+)down|decreas(?:e|es|ed|ing)|reduc(?:e|es|ed|ing)|lower(?:s|ed|ing)?|cut(?:s|ting)?|trim(?:s|med|ming)?|shav(?:e|es|ed|ing)|eas(?:e|es|ed|ing)(?:\s+off)?|back(?:s|ed|ing)?\s+off|let\s+off|slacken(?:s|ed)?|reliev(?:e|es|ed|ing)|relax(?:es|ed|ing)?|unload(?:s|ed|ing)?|diminish(?:es|ed|ing)?|shrink(?:s|ing)?|shrank|shrunk|declin(?:e|es|ed|ing)|los(?:e|es|ing)|lost|smaller|less|lighter|under(?:shoots?|shot)|short|dial(?:s|led|ed|ling|ing)?(?:\s+(?:it|the\s+load))?\s+(?:down|back)|(?:back|let|eas|knock|tak)\w*\s+(?:it|the\s+load)\s+(?:off|back|down))`;
const PUTS = String.raw`(?:add(?:s|ed|ing)?|put(?:s|ting)?|pil(?:e|es|ed|ing)|appl(?:y|ies|ied|ying)|hang(?:s|ing)?|hung|stack(?:s|ed|ing)?|throw(?:s|n|ing)?|threw|give[sn]?|gave|have|has|had|with|get|gets|got|carr(?:y|ies|ied|ying))`;
const TAKES = String.raw`(?:tak(?:e|es|en|ing)|took|knock(?:s|ed|ing)?|shav(?:e|es|ed|ing)|cut(?:s|ting)?|trim(?:s|med|ming)?|remov(?:e|es|ed|ing)|subtract(?:s|ed|ing)?|deduct(?:s|ed|ing)?|drop(?:s|ped|ping)?|shed(?:s|ding)?|strip(?:s|ped|ping)?|lift(?:s|ed|ing)?|let|bleed(?:s|ing)?|bled|chop(?:s|ped)?|slic(?:e|es|ed)|discount(?:s|ed)?|reliev(?:e|es|ed|ing)|unload(?:s|ed|ing)?|get|gets|got|lose[sn]?|lost|bring|brought)`;
const BEFORE = String.raw`(?:(?:a|an|the|about|around|roughly|some|just|only|say|maybe|another|extra|additional|added|further|exactly|nearly|almost|as\s+much\s+as|at\s+least|at\s+most|(?<=\bby\s+)up\s+to)\s+)*`;
/** No amount begins behind 20 digits in a row: a long run of digits was read again from each of them. */
const NOT_FAR_IN = String.raw`(?<!\d{20})`;
const MORE = String.raw`(?:another|(?:an?\s+|the\s+|some\s+)?(?:extra|additional|added|further|second|more))`;
const HELD = String.raw`(?:(?:(?:the|its|our|my|this|that)\s+)?(?:(?:stated|applied|present|current|existing|given|original|same|held|worked)\s+)*(?:load(?:ing)?|pull|push|tension|value|one|figure)(?:\s+(?:stated|applied|held|given|here|now))?(?!\s+(?:at|of|that|where|when|to|it)\b)|(?:that|this|it)(?!\s+(?!(?:is|was|has|now|today|does|will|would|and|or|then|stay\w*|hold\w*)\b)[a-z])|here|now|today|before|what\s+(?:it\s+is|we\s+have|is\s+(?:stated|applied|there|on\s+it))(?:\s+now)?|(?:it|is)\s+(?:is|was|stated|now)|is\s+stated|stated|usual|at\s+present|currently)\b`;
/** What an amount is measured from where it is neither the load held nor a place: a limit, a strength, another load. */
const LIMIT = String.raw`(?:(?:\d|what\b|it\b|yield)|(?:(?:the|its|our|my|an?|any|that|this)\s+)?(?:(?!(?:and|or|but|with|if|when|is|does|will|at|in|on|of|for|to|from|by)\b)[a-z]+\s+){0,3}?(?:limit|loads?|strength|capacity|yield\w*|allowable|maximum|figure|one)\b(?!\s+(?:tables?|cases?|reports?|sheets?|paths?|cells?|frames?|spectrum|factors?|calc\w*|analysis|models?|spec\w*|documents?|books?|points?|rig|lines?)\b))`;
const THAN = String.raw`\s+(?:than|from|off|of|on|onto|to|above|over|below|under|beyond|past|compared\s+(?:with|to)|against)\s+(?:top\s+of\s+)?`;
/** The clause ends here, or goes on with something else than what the word before may belong to ("lower skin load", "down the span"). */
const CLOSED = String.raw`^\s*(?:$|(?![-‐-–][a-z])[^\sa-z]|(?:and(?!\s+(?:on|off|upper|lower|higher|outer|inner)\b)|or(?!\s+(?:less|more)\b)|but|with|without|if|when|while|where|whether|as|before|after|until|since|so|which|how|does|do|did|is|are|was|were|will|would|can|could|should|has|have|had|now|then|here|there|today|instead|still|please|again|anyway|only|overall|altogether|on\s+(?:it|this|that|the\s+(?:load|repair|panel|joint))|to\s+(?:it|that))\b)`;
/** A load is at, to or of its amount: it is then the load itself, whatever stands behind it but "more" and "less". */
const NOT_OF_CHANGE = String.raw`(?<!(?:rise|increase|growth|gain|jump|raise|climb|step|increment|addition|overload|bump|surcharge|surplus|margin|saving|spare|reserve|share|part|drop|fall|decrease|reduction|cut|decline|loss|relief|cutback|dip|discount|lowering)\s+(?:in\s+(?:the\s+)?(?:[a-z]+\s+)?(?:load|pull|push|tension)\s+)?)`;
export const FRAMED = new RegExp(String.raw`\b(?:at|to|under|onto|until|(?<!(?:rise|increase|growth|gain|jump|raise|climb|step|increment|addition|overload|bump|surcharge|surplus|margin|saving|spare|reserve|share|part|drop|fall|decrease|reduction|cut|decline|loss|relief|cutback|dip|discount|lowering)\s+)of)\s+${BEFORE}(?:(?:load|pull|push|force|tension)\s+of\s+)?$`, "i");
/** Between the word of change and "by": no other clause, and no other thing done. */
const GAP = String.raw`(?:(?!\b(?:and|or|then|but|to|loaded|pulled|pushed|stretched|driven|carried|applied)\b)[^.?!;,\d]){0,48}?`;
const JOINED = String.raw`(?:\s+(?:is|are|was|were|gets?|got|goes|comes?|came|been|be|being|has|have|had|then|to\s+be))*`;

const COMPARED = /(?:^|[,.;:?!])\W*(?:(?:and|so|but|then|ok(?:ay)?)\W+)*(?:is|are|was|would|will|does)\s+(?:(?:a|an|the)\s+)?(?:(?:load|pull|push|force)\s+of\s+)?$/i;
const OF_IT = new RegExp(String.raw`^\s+(?:to|from|off|of|on|onto|than|above|below|over|under)\s+${ITS}\b`, "i");
/** What says that an amount is how far a load may be off, "the load ± 5 kN", "off by 5 kN", "if it changes by 5 kN": no load, and neither more nor less.
 * It stands before the amount or behind it ("5 kN either way", "with a 5 kN tolerance"). "10 % in each direction" is a rule of the plies. */
const SPREAD = String.raw`(?:toleranc\w*|errors?|scatter|spread|uncertaint\w*|variations?|variability|deviations?|swings?|band|leeway|inaccurac\w*|fluctuations?)`;
const SIGNS = String.raw`(?:±|\+\s*/?\s*[-−–]|\+\s*or\s*[-−–]?|[-−–]\s*(?:/|or)\s*\+|\bplus\s*(?:or|and|/|-)?\s*minus\b|\bminus\s*(?:or|and|/|-)?\s*plus\b|\bgive\s+or\s+take\b|\b(?:up|more|over|above|higher|either|any|both)\s+(?:or|and|way|ways|directions?|sides?)(?:\s+(?:down|less|under|below|lower))?\s+by\b)`;
const OFF_WORDS = String.raw`(?:\b(?:(?:to\s+)?within|${SPREAD}\s+(?:is|of|in\s+it\s+of)(?:\s+up\s+to)?|(?:off|out|wrong|chang\w*|drift\w*|differ\w*|deviat\w*|var(?:y|ies|ied|ying)|fluctuat\w*|swing\w*|wander\w*|alter\w*|uncertain|unsure|unknown|inexact|inaccurate)\s+by(?:\s+up\s+to)?|(?:known|accurate|measured)\s+to|(?<=\b(?:load|pull|push|force)\b[^.;:?!]{0,24}\b)(?<!\bholds?\s+)(?:good|exact|right|correct|true|read|sure|certain)\s+to|(?:var(?:y|ies|ied|ying)|fluctuat\w*)(?=\s+(?:[a-z]+\s+)?\d))|(?<=\b(?:load|pull|push|force)\s+(?:[a-z]+\s+)?)(?:mov(?:es?|ed|ing)|shift\w*)(?:\s+by)?)`;
const OFF_BEHIND = String.raw`\s*,?\s*(?:(?:in\s+|on\s+|to\s+)?(?:either|any)\s+(?:way|direction|side)\b|(?:in\s+)?one\s+way\s+or\s+(?:the\s+other|another)\b|here\s+or\s+there\b|(?:±|\+\s*/\s*[-−–])(?!\s*\d)|give\s+or\s+take\b|(?:up|over|above|higher|plus)\s*(?:or|and|/)\s*(?:down|under|below|lower|minus)\b|(?:down|less|under|below|lower|minus)\s*(?:or|and|/)\s*(?:up|more|over|above|higher|plus)\b|(?:of\s+|for\s+)?(?:(?:the|an?)\s+)?(?:load\s+|possible\s+)?${SPREAD}\b|of\s+(?!(?:the\s+|its\s+)?(?:applied\s+|stated\s+|design\s+)?(?:load|pull|push|tension|force|compression)\b)[a-z]+\s+(?:in|on|of|around|about)\s+(?:the|its)\s+(?:load|pull|push|force)\b(?!\s+(?:cells?|path|line|case|step|frame|pins?|introduction|direction)\b))`;
/** "At the load, 40 N/mm each way": how far off. "With 40 N/mm each way" is a load in two directions. */
const A_LOAD = String.raw`\b(?:load|pull|push|force)\b(?!\s+of\b)`, BOTH_WAYS = String.raw`\s*,?\s*(?:each\s+way|(?:in\s+)?both\s+(?:ways|directions))\b`;
const SAYS_BOTH_WAYS = new RegExp(BOTH_WAYS, "i");
const IS_OFF = [String.raw`\b(?:is|are|was|were|be|been|being|gets?|turns\s+out|maybe|perhaps|possibly)\s+`, String.raw`\s+(?:off|out|wrong|different)\b(?!\s+(?:of|the)\b)`];

/** Where a text gives an amount as how far a load may be off; `figure` as in `changesOfLoad`. `sure` where no other reading is left: "back the load
 * off by 5 kN" is a load made less. */
export function loadOffBy(figure: string): (text: string) => { words: string; start: number; end: number; phrase: string; sure: boolean } | null {
  const AMOUNT = `${BEFORE}${NOT_FAR_IN}(?<amount>${figure})`;
  const forms = [[`${SIGNS}\\s*${AMOUNT}`, true], [`${AMOUNT}${OFF_BEHIND}`, true], [IS_OFF[0] + AMOUNT + IS_OFF[1], true], [`(?:\\bby\\s+|${A_LOAD}[^.;:?!]*?)${AMOUNT}${BOTH_WAYS}`, true], [String.raw`${AMOUNT}\s+(?:more|higher|up|over|above)\s+(?:or|and)\s+${figure}\s+(?:less|lower|down|under|below)\b`, true], [`${OFF_WORDS}\\s*${AMOUNT}`, false]] as const;
  const read = forms.map(([form, sure]) => [new RegExp(form, "i"), sure, form.endsWith(BOTH_WAYS)] as const);
  return (text) => {
    const bothWays = SAYS_BOTH_WAYS.test(text);
    for (const [pattern, sure, ways] of read) {
      if (ways && !bothWays) continue; // looked for first: the form reads on from each "load" to the end of its clause
      const m = pattern.exec(text);
      if (!m) continue;
      const words = m.groups!.amount.trim(), start = m.index + m[0].lastIndexOf(words);
      return { words, start, end: start + words.length, phrase: m[0].trim(), sure };
    }
    return null;
  };
}
/** "At the load with 40 N/mm precision", "a 40 N/mm window around the load": the load is named, and the amount beside it is something more about it. No
 * list of the words for an error holds them all, so what ties the amount is read. "The load we expect, 200 N/mm" and "the load reaches 200 N/mm" say
 * what the load is. */
const THE_LOAD = String.raw`\b(?:the|its|this|that|my|our)\s+(?:(?:applied|stated|present|design|total|real|actual|whole)\s+)?(?:load|pull|push|tension|force)\b`;
function apartFromTheLoad(figure: string): (text: string) => { start: number; end: number; words: string; phrase: string } | null {
  const before = new RegExp(String.raw`${THE_LOAD}(?<between>[^.;:?!]*?)(?<said>${BEFORE}${NOT_FAR_IN}(?<amount>${figure}))`, "i"), behind = new RegExp(String.raw`${NOT_FAR_IN}(?<amount>${figure})(?:\s+(?!(?:on|in|of|at|to|by|and|or|instead|under)\b)[a-z]+){1,3}\s+(?:in|of|around|about)\s+${THE_LOAD}(?!\s+(?:cells?|path|line|case|step|frame|pins?|introduction|direction)\b)`, "i");
  return (text) => {
    const m = before.exec(text), between = m?.groups?.between ?? "", named = /\b(?:with(?:\s+up\s+to)?|allowing(?:\s+for)?|including)\s*$/i.test(between), at = named ? m : behind.exec(text);
    if (!at?.groups) return null;
    const words = at.groups.amount.trim(), start = at.index + at[0].lastIndexOf(words);
    return { words, start, end: start + words.length, phrase: (named ? `${/[a-z]+\s*$/i.exec(between)?.[0] ?? ""}${at.groups.said}` : at[0]).trim() };
  };
}
/** The same of a share of the load: "± 10%", "within 10% of the load", "with a 10% tolerance". */
export const shareOffBy = loadOffBy(String.raw`[0-9]+(?:\.[0-9]+)?\s*(?:%|per\s?cent\b)`);
/** A reader of changes of the load for the amounts given: the source of a pattern for a number with its unit, without a capturing group. */
export function changesOfLoad(figure: string, onlyTied = false): (text: string) => LoadChange | null {
  const AMOUNT = `${BEFORE}${NOT_FAR_IN}(?<amount>(?:(?:load|push|pull|force)\\s+of\\s+)?${figure})`;
  // "is a lower load of 5 kN fine", "at the lower 5 kN load": the load
  const ALONE = String.raw`(?!${BEFORE}(?:load|push|pull|force)\s+of\b)(?!${BEFORE}${figure}\s+(?:load|push|pull|force)\b)`;
  const adds = [
    String.raw`\b${UP}\s+(?:${ITS}\s+)?(?:(?:up\s+)?by\s+)?${ALONE}${AMOUNT}`, String.raw`\b${UP}\b${GAP}\s(?:up\s+)?by\s+${AMOUNT}`, String.raw`(?<!\b(?:holds?|holding|held|stands?|keeps?|props?|makes?)\s+)\bup\s+(?:by\s+)?${AMOUNT}`,
    String.raw`\b(?:rise|increase|growth|gain|jump|raise|climb|step|increment|addition|overload|bump|surcharge)\s+(?:in\s+(?:the\s+)?(?:\w+\s+)?(?:load|pull|push|tension)\s+)?of\s+${AMOUNT}`,
    String.raw`${AMOUNT}\s+(?:load\s+)?(?:increase|rise|jump|growth|overload|addition|increment|raise|step\s+up)\b`,
    String.raw`\b(?:plus|add(?:s|ed|ing)?(?:\s+(?:on|in))?|and\s+then|on\s+top\s+of\s+(?:that|this|it)\s*,?)\s+${AMOUNT}`, String.raw`\b${MORE}\s+(?:of\s+)?${AMOUNT}`, String.raw`\b(?:loads?|pull|push|tension|that|it|this)\s*\+\s*${AMOUNT}`,
    String.raw`\b(?:with|under|at|has|have|take|carry|hold)\s+(?:both\s+)?(?:the|its|this|that)\s+(?:(?:stated|applied|present|current)\s+)?(?:load|pull|tension)\s+(?:and|with|together\s+with|as\s+well\s+as)\s+${AMOUNT}`,
    String.raw`\b${PUTS}\s+${AMOUNT}(?:\s+of\s+(?:load|pull|tension))?\s+(?:on\s+top|(?:on\s+to|onto|on)\s+(?:(?:the|its|that|this)\s+)(?:\w+\s+)?load)\b`,
    String.raw`(?<!\bor\s+)${AMOUNT}(?:\s+of\s+(?:load|pull|push|force|tension|it|that))?${JOINED}\s+(?:of\s+)?(?<than>more|extra|higher|greater|larger|bigger|heavier|harder|stronger|further|additional|added|(?:to\s+spare\s+)?on\s+top|up|over\s+and\s+above|above|over|beyond|past|in\s+excess\s+of)\b`,
  ], takes = [
    String.raw`\b${DOWN}\s+(?:${ITS}\s+)?(?:(?:down\s+)?by\s+)?${ALONE}${AMOUNT}`, String.raw`\b${DOWN}\b${GAP}\s(?:down\s+)?by\s+${AMOUNT}`, String.raw`\bdown\s+(?:by\s+)?${AMOUNT}`,
    String.raw`\b(?:drop|fall|decrease|reduction|cut|decline|loss|relief|cutback|dip|discount|lowering)\s+(?:in\s+(?:the\s+)?(?:\w+\s+)?(?:load|pull|push|tension)\s+)?of\s+${AMOUNT}`,
    String.raw`${AMOUNT}\s+(?:load\s+)?(?:decrease|reduction|drop|cut|fall|cutback|dip|step\s+down)\b`,
    String.raw`\b(?:minus|less|without|remov(?:e|es|ed|ing)|subtract(?:s|ed|ing)?|deduct(?:s|ed|ing)?|shed(?:s|ding)?|(?:tak(?:e|es|en|ing)|took|knock(?:s|ed|ing)?|cut(?:s|ting)?|trim(?:s|med|ming)?|shav(?:e|es|ed|ing)|com(?:e|es|ing)|eas(?:e|es|ed|ing)|back(?:s|ed|ing)?|let)\s+(?:off|away|out|down))\s+(?:by\s+)?${AMOUNT}`,
    String.raw`\b(?:loads?|pull|push|tension|that|it|this)\s+[-−–]\s+${AMOUNT}`,
    String.raw`(?<!\bor\s+)${AMOUNT}${JOINED}\s+(?:of\s+(?:(?:(?:the|its|that)\s+)?(?:applied\s+|stated\s+)?(?:load|pull|push|tension|force)\b\s*|it\s+|that\s+)?)?${JOINED}\s*(?:(?:taken|knocked|removed|shaved|cut|trimmed|dropped|subtracted|deducted|shed|lifted|relieved|unloaded|gone|lost|goes|comes)\s*)?(?<than>off|away|out\s+of|less(?!\s+(?:the|its|a)\s+(?:cover|ply|patch|step|adhesive|glue))|lower|lighter|smaller|softer|gentler|down|below|beneath|under|short(?:\s+of)?|shy(?:\s+of)?|fewer|removed|subtracted|deducted|taken|dropped|shed|gone|lost)\b`,
    String.raw`\b${TAKES}\s+${AMOUNT}(?:\s+(?:of\s+(?:load|pull|tension|it|that)))?(?<than>\s+(?:from|off|away|out(?:\s+of)?))\b`,
  ];
  const offBy = loadOffBy(figure), apart = onlyTied ? apartFromTheLoad(figure) : () => null;
  const read = [...adds.map((p) => [new RegExp(p, "i"), 1] as const), ...takes.map((p) => [new RegExp(p, "i"), -1] as const)];
  const amount = new RegExp(figure, "i");
  return (text) => {
    if (!amount.test(text)) return null; // every form below holds the amount, so a text of none is read once and not once for each
    const found = read.flatMap(([pattern, sign]) => {
      const m = pattern.exec(text);
      if (!m) return [];
      const words = m.groups!.amount.trim(), start = m.index + m[0].indexOf(words), end = start + words.length, rest = text.slice(m.index + m[0].length);
      const cue = text.slice(m.index, start);
      if (!m.groups!.than && !/\bo(?:n|nto)\b/i.test(m[0].slice(m[0].indexOf(words) + words.length)) && ITSELF.test(text.slice(0, start)) && !(A_NOUN.test(text.slice(0, start)) && (CLOSED_NEXT.test(rest) || IN_THE_LOAD.test(rest)))) return []; // "at the new lower 240 N/mm", "at 240 N/mm drop-test load"
      const word = m.groups!.than?.trim().replace(/\s+/g, " ").toLowerCase(), led = /[a-z]/i.test(text.slice(m.index, start).replace(new RegExp(`^${BEFORE}$`, "i"), ""));
      const read = word === undefined ? measured(rest) : behind(word, rest, !led && FRAMED.test(text.slice(0, start)), led);
      const from = read === "load" && !led && word !== undefined && LOAD_OF.test(text.slice(0, end)) ? "other" : read; // "a load of 240 N/mm less than usual" may be either
      if (from === null || (from === "other" && COMPARED.test(text.slice(0, start)))) return []; // "is 5 kN more than it can take?": the load, held against another
      return [{ words, sign, from, sure: from === "load" && whole(text.slice(0, m.index), cue, m[0].slice(m[0].indexOf(words) + words.length), rest, word), start, end, phrase: m[0] + (OF_IT.exec(rest)?.[0] ?? "") } as LoadChange];
    }).sort((a, b) => a.start - b.start || b.phrase.length - a.phrase.length); // the longest of one amount's readings holds its verb too
    const off = offBy(text);
    if (off && (off.sure || !found.length)) return { words: off.words, sign: 1, from: "load", sure: false, start: off.start, end: off.end, phrase: off.phrase };
    const loose = found.length ? null : apart(text);
    if (loose) return { ...loose, sign: 1, from: "load", sure: false };
    // "lower the load to 40 N/mm more than ...": two readings of one amount that do not agree give no load
    return found.length ? { ...found[0], sure: found.some((f) => f.start === found[0].start && f.sure), from: found.some((f) => f.start === found[0].start && f.sign !== found[0].sign && !found[0].phrase.includes(f.phrase.trim())) ? "other" : found.filter((f) => f.start === found[0].start).some((f) => f.from === "other") ? "other" : "load" } : null;
  };
}

/** The amount is the load itself, with only words that describe it between: "at the new lower 240 N/mm", "with a much reduced load 240 N/mm". */
const ITSELF = new RegExp(String.raw`\b(?:(?:at|under|onto|until|for|with|${NOT_OF_CHANGE}of)\s+|(?<!\bby\s+up\s+)to\s+(?=(?:the|an?|its|our|my|this|that|about|around|only|just|some|roughly)\s|$)|(?:is|was|are|were|be|sees?|takes?|carr(?:y|ies)|holds?|gets?|feels?)\s+(?=(?:the|an?|its|our|my|this|that)\s))(?:(?!(?:loads?|loading|pull|push|tension|force|it|we|i|you|they|by|and|or|if|with|when|while|is|are|was|were|be|been|has|have|had|plus|minus|less|more|add[a-z]*|extra|another|further|present(?=\s+(?:we|the))|(?:rise|increase|growth|gain|jump|raise|climb|step|increment|overload|bump|surcharge|drop|fall|decrease|reduction|decline|loss|relief|cutback|dip|discount)|[a-z]+ing|of),?\s)[a-z'’-]+,?\s+){0,5}(?:(?:load|pull|push|tension|force)(?:\s+case)?\s+(?:of\s+)?|(?:plus|minus)\s+)?$`, "i");
/** "For a 40 N/mm reduction": the article is of the change behind the amount. */
const IN_THE_LOAD = /^\s+(?:in|of|on|to|from)\s+(?:the\s+|its\s+)?(?:applied\s+|stated\s+)?(?:load|pull|tension)\b/i;
const A_NOUN = /\ban?\s+(?:further\s+|extra\s+|sudden\s+|small\s+)?$/i;
const OF_LOAD = new RegExp(String.raw`^\s*(?:${ITS}\s*)?(?:(?:is|are|was|were|been|be|has|have|goes|go|up|down|back|off|further|again)\s+)*$`, "i");
/** Whether the words are one of the whole forms that can only be a change of the load held. */
function whole(before: string, cue: string, tail: string, rest: string, word: string | undefined): boolean {
  if (word === "dropped" || word === "short" || word === "shy") return HELD_NEXT.test(rest.replace(THAN_NEXT, " ")) || /\b(?:the|its)\s+load\b/i.test(tail);
  if (word === "off" && !HELD_NEXT.test(rest)) return ENDS.test(rest);
  if (word !== undefined) return !/^(?:up|down|added|additional|further|gone|lost|shed)$/.test(word) || CLOSED_NEXT.test(rest) || HELD_NEXT.test(rest.replace(THAN_NEXT, " ")); // a comparison, "off" or a place, held to the load by `behind`
  const by = /^([a-z]+(?:\s+(?:up|down|back|off))?)\b([^]*?)\bby\s+[^]*$/i.exec(cue);
  if (by) return OF_LOAD.test(by[2]);
  if (/^(?:loads?|pull|push|tension|that|it|this)\s+[-−–]/i.test(cue)) return false; // a minus or a pause
  if (/\bo(?:n|nto)\b/i.test(tail)) return true; // "put 40 N/mm on the load"
  // "at a load step of 240 N/mm", "at an overload of 240 N/mm": the load, or what it goes up by
  if (/^(?:step|increment|overload)\b/i.test(cue) || (/^[a-z]+\s+(?:in\b[^]*)?of\s/i.test(cue) && /\b(?:at|under)\s+(?:[a-z]+\s+){0,4}$/i.test(before))) return false;
  if (/[a-z]/i.test(tail) && !/[a-z]{3}/i.test(cue)) return CLOSED_NEXT.test(rest) || IN_THE_LOAD.test(rest); // "a 40 N/mm reduction"
  if (/^[a-z]+\s+(?:in\b[^]*)?of\s/i.test(cue)) return true; // "a drop of 40 N/mm"
  const ends = ENDS.test(rest) || IN_THE_LOAD.test(rest);
  if (/\s(?:and|with|as)\s+(?:an?\s+|the\s+)?$/i.test(cue)) return true; // "with the load and 200 N/mm"
  if (/\b(?:plus|add(?:s|ed|ing)?|extra|additional|another|further|more|\+)\s*(?:on\s+|in\s+)?(?:(?:an?|the|about|around|some|only|just)\s+)*$/i.test(cue)) return ends || /^\s+(?:from|to|on|in|for|of|at|across|over)\b/i.test(rest);
  const stops = /^\s*(?:$|[,.;:?!)])/.test(rest) || IN_THE_LOAD.test(rest);
  if (/^(?:minus|less)\b/i.test(cue)) return stops && new RegExp(String.raw`\b${LOADED}\s+$`, "i").test(before); // "the load minus 40 N/mm"
  if (/^(?:subtract|deduct)/i.test(cue)) return stops;
  // a verb and an amount with no "by" are none of these, whatever stands between: "now that we lowered the load 240 N/mm is the limit" only lacks a comma
  return false;
}
/** The clause ends behind the amount, or a question follows it. */
const ENDS = /^\s*(?:$|[,.;:?!)]|(?:and|or|but|with|if|when|while|so|does|do|did|will|would|can|could|now|then|instead|as\s+well|is\s+(?:it|this|the\s+(?:adhesive|bond|glue|repair)))\b)/i;
const LOAD_OF = new RegExp(String.raw`\b(?:load|pull|push|force|tension)\s+of\s+${BEFORE}[^a-z]*[a-z/]*$`, "i");
const HELD_NEXT = new RegExp(String.raw`^\s*${HELD}(?!-)(?!\s+(?:tables?|cases?|reports?|sheets?|paths?|cells?|frames?|spectrum|factors?|calc\w*|analysis|models?|spec\w*|documents?|books?|points?|rig|lines?)\b)`, "i"), LIMIT_NEXT = new RegExp(String.raw`^\s*${LIMIT}`, "i"), THAN_NEXT = new RegExp(`^${THAN}`, "i"), CLOSED_NEXT = new RegExp(CLOSED, "i");
type From = LoadChange["from"];
/** What an amount behind a verb of change is measured from: the load held, unless a limit or another load is named. */
function measured(rest: string): From {
  const than = THAN_NEXT.exec(rest), next = than && rest.slice(than[0].length);
  return next && !HELD_NEXT.test(next) && LIMIT_NEXT.test(next) ? "other" : "load";
}
/** What the word behind an amount makes of it: a change of the load held, one of something else, or null where the amount is the load itself and the
 * word belongs to what follows: "240 N/mm down the span", "240 N/mm lower skin load", "240 N/mm from cabin pressure". `framed`: "at 240 N/mm". */
function behind(word: string, rest: string, framed: boolean, led: boolean): From | null {
  if (word === "under" && !/^\s+(?:the|its|our|my|what|that|it|now|\d)/i.test(rest)) return null; // "5 kN under tension"
  if (/^(?:over and above|above|over|beyond|past|in excess of|below|beneath|under|out of|from|(?:short|shy) of)$/.test(word)) return HELD_NEXT.test(rest) ? "load" : LIMIT_NEXT.test(rest) || (!framed && /^\s*(?:$|[?.!,;])/.test(rest)) ? "other" : null; // "if it goes 200 N/mm over"
  const closed = CLOSED_NEXT.test(rest), than = THAN_NEXT.exec(rest), next = than ? rest.slice(than[0].length) : "";
  if (word === "off" && /^\s+of\b/i.test(rest)) rest = rest.replace(/^\s+of\b/i, "");
  if (word === "off") return HELD_NEXT.test(rest) ? "load" : framed ? null : LIMIT_NEXT.test(rest) ? "other" : closed ? "load" : led ? "other" : null;
  if (/^(?:more|less|extra|fewer|(?:to spare )?on top|further|additional|added|higher|lower|greater|larger|bigger|heavier|harder|stronger|lighter|smaller|softer|gentler)$/.test(word)) {
    if (/^\s+than\s+(?:an?|one|half\s+an?|\d[\d.]*)\s*(?:m|mm|cm|ft|in|met(?:re|er)s?|f(?:oo|ee)t|inch(?:es)?|yards?|seconds?|minutes?|hours?|days?)\b/i.test(rest)) return null; // "less than a metre from the root"
    if (/^\s+(?:than|compared)\b/i.test(rest)) return HELD_NEXT.test(next) ? "load" : "other"; // "less than once a year" is measured from nothing the page holds
    if (closed || (than && HELD_NEXT.test(next)) || /^\s+(?:of\s+(?:the\s+)?)?(?:load|pull|push|tension|force)\b(?!\s+[a-z]+\s+load)/i.test(rest)) return "load";
    if (/^(?:more|less|extra|fewer|added)$/.test(word)) return /^\s+(?:on|in|at|for|to|of|by|from)\b/i.test(rest) ? "load" : framed ? null : "other";
    return !framed && /^\s+(?:on|in|at|for|by)\b/i.test(rest) && word !== "on top" ? "other" : null;
  }
  if (framed) return null;
  if (closed && /^\s+on\b/i.test(rest)) return null; // "if 240 N/mm is dropped on it"
  if (closed || (than && HELD_NEXT.test(next))) return word === "taken" ? null : "load";
  return /^(?:removed|subtracted|deducted|shed|gone|lost|dropped)$/.test(word) ? "other" : null;
}

const AT = changesOfLoad("¤");
/** Whether the amount written from `at` to `end` in the text is added to a load (1) or taken off one (-1); null where it is a load itself. */
export function changeOfLoad(text: string, at: number, end: number): 1 | -1 | null {
  return AT(`${text.slice(Math.max(0, at - 120), at)}¤${text.slice(end, end + 60)}`)?.sign ?? null;
}
