/** A change of the load said in words: an amount with its unit that is a difference from the load held, "raise the load by 5 kN", "take 40 N/mm
 * off the load", "200 N/mm more", "a drop of 40 N/mm", and never the load itself (ADR-0099 amendment 20, ADR-0136 amendment 15). One rule for
 * every page that reads a load: the page works from the load it holds, or gives no Yes and no No. Pure: it reads words, and imports nothing. */

/** What was said: the amount as written, whether it adds (1) or takes away (-1), and where it stands in the text; `phrase` is the whole that says so. `from` is "other" where the
 * amount is measured from something else than the load held, "40 N/mm below the elastic limit", "200 N/mm more than 300 N/mm": no load is known. */
export interface LoadChange { words: string; sign: 1 | -1; from: "load" | "other"; start: number; end: number; phrase: string }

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
const MORE = String.raw`(?:another|(?:an?\s+|the\s+|some\s+)?(?:extra|additional|added|further|second|more))`;
const HELD = String.raw`(?:(?:(?:the|its|our|my|this|that)\s+)?(?:(?:stated|applied|present|current|existing|given|original|same|held|worked)\s+)*(?:load(?:ing)?|pull|push|tension|value|one|figure)(?:\s+(?:stated|applied|held|given|here|now))?(?!\s+(?:at|of|that|where|when|to|it)\b)|(?:that|this|it)(?!\s+(?!(?:is|was|has|now|today|does|will|would|and|or|then|stay\w*|hold\w*)\b)[a-z])|here|now|today|before|what\s+(?:it\s+is|we\s+have|is\s+(?:stated|applied|there|on\s+it))(?:\s+now)?|(?:it|is)\s+(?:is|was|stated|now)|is\s+stated|stated|usual|at\s+present|currently)\b`;
/** What an amount is measured from where it is neither the load held nor a place: a limit, a strength, another load. */
const LIMIT = String.raw`(?:(?:\d|what\b|it\b|yield)|(?:(?:the|its|our|my|an?|any|that|this)\s+)?(?:(?!(?:and|or|but|with|if|when|is|does|will|at|in|on|of|for|to|from|by)\b)[a-z]+\s+){0,3}?(?:limit|loads?|strength|capacity|yield\w*|allowable|maximum|figure|one)\b(?!\s+(?:tables?|cases?|reports?|sheets?|paths?|cells?|frames?|spectrum|factors?|calc\w*|analysis|models?|spec\w*|documents?|books?|points?|rig|lines?)\b))`;
const THAN = String.raw`\s+(?:than|from|off|of|on|onto|to|above|over|below|under|beyond|past|compared\s+(?:with|to)|against)\s+(?:top\s+of\s+)?`;
/** The clause ends here, or goes on with something else than what the word before may belong to ("lower skin load", "down the span"). */
const CLOSED = String.raw`^\s*(?:$|[^\sa-z]|(?:and|or(?!\s+(?:less|more)\b)|but|with|without|if|when|while|where|whether|as|before|after|until|since|so|which|how|does|do|did|is|are|was|were|will|would|can|could|should|has|have|had|now|then|here|there|today|instead|still|please|again|anyway|only|overall|altogether|on\s+(?:it|this|that|the\s+(?:load|repair|panel|joint))|to\s+(?:it|that))\b)`;
/** A load is at, to or of its amount: it is then the load itself, whatever stands behind it but "more" and "less". */
export const FRAMED = new RegExp(String.raw`\b(?:at|to|under|onto|until|(?<!(?:rise|increase|growth|gain|jump|raise|climb|step|increment|addition|overload|bump|surcharge|surplus|margin|saving|spare|reserve|share|part|drop|fall|decrease|reduction|cut|decline|loss|relief|cutback|dip|discount|lowering)\s+)of)\s+${BEFORE}(?:(?:load|pull|push|force|tension)\s+of\s+)?$`, "i");
/** Between the word of change and "by": no other clause, and no other thing done. */
const GAP = String.raw`(?:(?!\b(?:and|or|then|but|to|loaded|pulled|pushed|stretched|driven|carried|applied)\b)[^.?!;,\d]){0,48}?`;
const JOINED = String.raw`(?:\s+(?:is|are|was|were|gets?|got|goes|comes?|came|been|be|being|has|have|had|then|to\s+be))*`;

const COMPARED = /(?:^|[,.;:?!])\W*(?:(?:and|so|but|then|ok(?:ay)?)\W+)*(?:is|are|was|would|will|does)\s+(?:(?:a|an|the)\s+)?(?:(?:load|pull|push|force)\s+of\s+)?$/i;
const OF_IT = new RegExp(String.raw`^\s+(?:to|from|off|of|on|onto|than|above|below|over|under)\s+${ITS}\b`, "i");
/** A reader of changes of the load for the amounts given: the source of a pattern for a number with its unit, without a capturing group. */
export function changesOfLoad(figure: string): (text: string) => LoadChange | null {
  const AMOUNT = `${BEFORE}(?<amount>(?:(?:load|push|pull|force)\\s+of\\s+)?${figure})`;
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
  const read = [...adds.map((p) => [new RegExp(p, "i"), 1] as const), ...takes.map((p) => [new RegExp(p, "i"), -1] as const)];
  return (text) => {
    const found = read.flatMap(([pattern, sign]) => {
      const m = pattern.exec(text);
      if (!m) return [];
      const words = m.groups!.amount.trim(), start = m.index + m[0].indexOf(words), end = start + words.length, rest = text.slice(m.index + m[0].length);
      const word = m.groups!.than?.trim().replace(/\s+/g, " ").toLowerCase(), led = /[a-z]/i.test(text.slice(m.index, start).replace(new RegExp(`^${BEFORE}$`, "i"), ""));
      const read = word === undefined ? measured(rest) : behind(word, rest, !led && FRAMED.test(text.slice(0, start)), led);
      const from = read === "load" && !led && word !== undefined && LOAD_OF.test(text.slice(0, end)) ? "other" : read; // "a load of 240 N/mm less than usual" may be either
      if (from === null || (from === "other" && COMPARED.test(text.slice(0, start)))) return []; // "is 5 kN more than it can take?": the load, held against another
      return [{ words, sign, from, start, end, phrase: m[0] + (OF_IT.exec(rest)?.[0] ?? "") } as LoadChange];
    }).sort((a, b) => a.start - b.start || b.phrase.length - a.phrase.length); // the longest of one amount's readings holds its verb too
    // "lower the load to 40 N/mm more than ...": two readings of one amount that do not agree give no load
    return found.length ? { ...found[0], from: found.some((f) => f.start === found[0].start && f.sign !== found[0].sign && !found[0].phrase.includes(f.phrase.trim())) ? "other" : found.filter((f) => f.start === found[0].start).some((f) => f.from === "other") ? "other" : "load" } : null;
  };
}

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
  if (/^(?:over and above|above|over|beyond|past|in excess of|below|beneath|under|out of|from|(?:short|shy) of)$/.test(word)) return HELD_NEXT.test(rest) ? "load" : LIMIT_NEXT.test(rest) ? "other" : null;
  const closed = CLOSED_NEXT.test(rest), than = THAN_NEXT.exec(rest), next = than ? rest.slice(than[0].length) : "";
  if (word === "off" && /^\s+of\b/i.test(rest)) rest = rest.replace(/^\s+of\b/i, "");
  if (word === "off") return HELD_NEXT.test(rest) ? "load" : framed ? null : LIMIT_NEXT.test(rest) ? "other" : closed ? "load" : led ? "other" : null;
  if (/^(?:more|less|extra|fewer|(?:to spare )?on top|further|additional|added|higher|lower|greater|larger|bigger|heavier|harder|stronger|lighter|smaller|softer|gentler)$/.test(word)) {
    if (/^\s+than\s+(?:an?|one|half\s+an?|\d[\d.]*)\s*(?:m|mm|cm|ft|in|met(?:re|er)s?|f(?:oo|ee)t|inch(?:es)?|yards?|seconds?|minutes?|hours?|days?)\b/i.test(rest)) return null; // "less than a metre from the root"
    if (/^\s+(?:than|compared)\b/i.test(rest)) return HELD_NEXT.test(next) || !/^(?:the|its|our|my|an?|any|what|when|where|that|this|it|\d)/i.test(next) ? "load" : "other";
    if (closed || (than && HELD_NEXT.test(next)) || /^\s+(?:of\s+(?:the\s+)?)?(?:load|pull|push|tension|force)\b(?!\s+[a-z]+\s+load)/i.test(rest)) return "load";
    if (/^(?:more|less|extra|fewer|added)$/.test(word)) return /^\s+(?:on|in|at|for|to|of|by|from)\b/i.test(rest) ? "load" : framed ? null : "other";
    return !framed && /^\s+(?:on|in|at|for|by)\b/i.test(rest) && word !== "on top" ? "other" : null;
  }
  if (framed) return null;
  if (closed || (than && HELD_NEXT.test(next))) return word === "taken" ? null : "load";
  return /^(?:removed|subtracted|deducted|shed|gone|lost|dropped)$/.test(word) ? "other" : null;
}

const AT = changesOfLoad("¤");
/** Whether the amount written from `at` to `end` in the text is added to a load (1) or taken off one (-1); null where it is a load itself. */
export function changeOfLoad(text: string, at: number, end: number): 1 | -1 | null {
  return AT(`${text.slice(Math.max(0, at - 120), at)}¤${text.slice(end, end + 60)}`)?.sign ?? null;
}
