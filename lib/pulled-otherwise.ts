/** The way a question says a part is pulled or loaded (ADR-0099 amendment 20): "when I pull it" is the case solved, and "when I pull it harder",
 * "with a notch", "at 30 degrees to the fibres" or "off centre" is another one. A page reads no meaning, so whatever is left beside the words
 * of pulling, but the load or the level that was read and the words that say it as it was solved, makes it another case. */

/** A figure with its unit, "12 kN", a multiple of the load, "0.5 times", "20% more", or what stands in place of a level that was read. */
const READ = String.raw`[\s¤]|\d[\d.,]*\s*(?:(?:[kM]?N(?:\/mm)?|lbf?|kips?|mm|cm|in)\b(?!\/)|(?:times\b|x\b|×|%|per\s?cent\b)(?:\s*(?:more|less|harder|higher|lower|further|as\s+much)\b)?)|\b(?:twice|half|double|triple|doubled|halved|tripled)\b(?!\s+(?:the|its)\s+(?!load|force|pull))`;
/** The words that say the load as it was solved. `loading` is the result's own, "tension"; null where the page says none. */
function kept(loading: string | null): string {
  const own = loading && /^(?:tension|compression)$/i.test(loading) ? String.raw`|\b(?:in|of)\s+${loading}\b|\b(?:lengthwise|axially)\b|\balong\s+(?:its|the)\s+(?:length|axis)\b` : "";
  return String.raw`(?:${READ}|\b(?:it|this|that|up|to|at|with|by|on|of|under|the|a|an|its|coupon|plate|specimen|load|force|pull)\b${own})*`;
}
/** Where the clause ends: the end of the sentence, or the question after it. */
const CLAUSE = String.raw`(?:$|[?!]|\.(?!\d)|[,;:]?\s*(?:then\s+)?(?:do|does|did|will|would|can|could|is|are|what|which|where|why|how)\b)`;
const WHO = String.raw`(?:(?:i|we|you|it|it['’]?s|it\s+is|it\s+was|this\s+is|the\s+(?:nose|ends?|grips?|coupon|plate|specimen|strip)\s+(?:is|are|was|were))\s+)?`;

/** "If I pull it", "if it is loaded with a force of ¤": plain words where nothing else is left in the clause. */
export const pulling = (loading: string | null): RegExp => new RegExp(String.raw`\bif\s+${WHO}(?:pull(?:ed)?|load(?:ed)?|appl(?:y|ied)|stretch(?:ed)?|push(?:ed)?|(?:the\s+)?(?:applied\s+)?(?:load|pull|force)\s+(?:is|was|were|goes(?:\s+up)?|gets?|reaches|becomes|rises))\b(?=${kept(loading)}${CLAUSE})(?:\s+(?:it|this|up|to|at|with|by|on|a|the|load|force|pull|of|coupon)\b)*`, "gi");

const FORCE = String.raw`(?:¤[¤\s]*|\d[\d.,]*\s*(?:[kM]?N|lbf?|kips?)\b(?!\/))`, NEAR = String.raw`(?:(?:about|around|only|just|roughly|nearly|exactly|a|the)\s+)*`;
/** A load that was read takes its own words with it, "with a force of ¤", "if ¤ of force is applied", "if I put ¤ on it": plain where nothing else is left in the clause. */
export const carrying = (loading: string | null): RegExp => new RegExp(String.raw`(?:\bif\s+(?:(?:i|we|you)\s+(?:put|appl(?:y|ied)|used?|hang)\s+)?|\b(?:with|under|at|to|by)\s+)${NEAR}(?:(?:total\s+)?(?:applied\s+)?(?:force|load|pull|tension|total)\s+of\s+)?${NEAR}${FORCE}(?:\s*\b(?:of\s+)?(?:force|load|pull${loading ? `|${loading}` : ""})\b)?${loading ? String.raw`(?:\s*\bin\s+${loading}\b)?` : ""}(?:\s*\b(?:is|are|was|were)\s+(?:applied|put))?(?:\s*\b(?:applied|on|to|it|this)\b)*\s*(?=${CLAUSE})`, "gi");

/** A word of pulling said with no "if": "when I pull it", "once it is loaded", "pulled", "with the load". */
const WAY = new RegExp(String.raw`\b(?:when|once|while|whilst|after|as|until|and)\s+${WHO}(?:being\s+)?(?:pull(?:ed|ing)?|loaded|loading|load(?=\s+it\b)|stretch(?:ed|ing)?|push(?:ed|ing)?)\b|(?:^|[,;.?!]|\b(?:holds?|safe|okay|ok|fail|break|be|survive|strong\s+enough))\s*(?:pulled|loaded|stretched|pushed)\b|\b(?:with|under)\s+the\s+(?:applied\s+)?(?:load|pull|force)\b`, "gi");
/** A force named, and a way it is applied said right behind it: "12 kN sideways", "12 kN on one corner", "12 kN for a year". */
const HOW = /\b(?:sideways|side|corner|angle|off|transvers\w*|widthwise|crosswise|diagonal\w*|directions?|deg(?:ree)?s?|eccentric\w*|uneven\w*|repeated\w*|cycl\w*|times|hours?|days?|weeks?|months?|years?|reversed?|sudden\w*|per|each|other\s+way|bolts?|notch\w*|holes?)\b|°/i;
const LOADED = /\d[\d.,]*\s*(?:[kM]?N|lbf?|kips?)\b(?!\/)(?:\s+(?:is|are|was|were)\s+(?:applied|put)\b)?/gi;
/** What says no other way: how the result stands, how far it is loaded, and on a plate, which says no load of its own, where a load stands. */
const AS_SOLVED = /\b(?:applied|now|here|there|still|has|have|as\s+(?:it\s+is|is|shown|drawn|solved|set|given|stated)|shown|drawn|solved|set|given|stated|i\s+gave|like\s+this|this\s+way|to\s+failure|until\s+it\s+(?:fails|breaks)|only|just|first|in\s+the\s+test|applied\s+to\s+it|put)\b/gi;
const STANDS = /\b(?:at|on|from|across|along|top|bottom|left|right|upper|lower|both|other|one|ends?|edges?|side|corner|middle|hole)\b/gi;
/** Whether the part is said to be pulled or loaded another way than it was solved; `text` has its levels in figures. `verdict`
 * says the question is of failure, where the words behind a force are of how it is applied. */
export function pulledOtherwise(text: string, loading: string | null, verdict: boolean): boolean {
  for (const said of [...text.matchAll(WAY), ...(verdict ? text.matchAll(LOADED) : [])]) {
    const rest = text.slice(said.index + said[0].length), all = rest.replace(AS_SOLVED, " "), clause = all.slice(0, new RegExp(CLAUSE, "i").exec(all)?.index ?? all.length).split(/[,;:]\s*(?=(?:the|it|i|we|this|that|any|ply)\b)/i)[0];
    const left = (loading ? clause : clause.replace(STANDS, " ")).replace(new RegExp(kept(loading), "gi"), " ").replace(/[^a-z0-9]/gi, "");
    if (left && (said[0].search(/\d/) !== 0 || HOW.test(clause))) return true;
  }
  return false;
}
