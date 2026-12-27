/** Whether a question of a value supposes something of the part that its result does not hold: "the largest stress with weaker plies", "using
 * a tougher resin", "in a laminate with porosity" (register VR-774's sort; ADR-0099 amendment 26). What it puts after "with" is of the answer
 * ("with its sign", "with the ply it is in") or of the case solved ("with the current mesh"), and it is read by those words alone: any other
 * word there is a change the result was not solved with. No list of changes could hold them all. Pure: it reads words. */

const OF_LANGUAGE = "the|a|an|its|their|his|my|our|your|of|in|at|on|to|from|and|or|by|as|is|are|was|were|be|been|it|this|that|these|those|each|every|all|both|any|same|for|me|us|i|you|we|if|there|here|now|just|only|also|please|respect|regard|regards|reference|relation|compared|together|along|through|across|around|over|between|has|have|had|got|most|least|one|ones|being|than|then|so|not|too|still|again|other|per|vs";
const OF_AN_ANSWER = "increments?|adjacent|neighbou?ring|opposite|next|single|alone|separate|individual|report|sign|signs|units?|locations?|places?|positions?|coordinates?|co-?ordinates?|pl(?:y|ies)|layers?|laminas?|laminae|elements?|nodes?|numbers?|values?|names?|directions?|angles?|orientations?|components?|stress(?:es)?|strains?|displacements?|deflections?|reactions?|ind(?:ex|ices)|margins?|factors?|safety|tsai|wu|hill|hashin|puck|von|mises|max(?:imum)?|min(?:imum)?|highest|largest|lowest|smallest|biggest|greatest|worst|critical|first|last|top|bottom|middle|mid|cent(?:er|re)|outer|inner|upper|lower|edges?|surfaces?|faces?|sides?|criteri(?:on|a)|fail(?:s|ure|ed)?|modes?|tables?|plots?|pictures?|charts?|graphs?|contours?|colou?rs?|legend|scale|ax(?:is|es)|x|y|z|xx|yy|xy|xz|yz|depth|height|thickness|width|length|distance|decimals?|digits?|significant|figures?|precision|principal|shear|normal|longitudinal|transverse|fib(?:er|re)s?|matrix|peak|average|mean|absolute|magnitude|interfaces?|words?|sentences?|formulas?|equations?|working|steps?|reasons?|explanations?|sources?|bit|more|detail|details|help|answer|question|problem";
const OF_THE_CASE = "changes?|mov(?:es?|ed)|stretch(?:ed)?|compress(?:ed|ive)|bent|holds?|breaks?|carr(?:y|ies)|millimet(?:er|re)s?|newtons?|pounds?|full|fully|linear|non-?linear|behaviou?r|geometry|final|end|point(?:s|ing)?|lies?|loads?|loaded|loading|pull|pulled|pulling|forces?|tension|tensile|compression|bending|moment|applied|solved|run|ran|used|using|current|present|existing|actual|original|given|shown|stated|set|setup|mesh|meshes|model|test|coupons?|specimens?|strips?|laminates?|lay-?ups?|materials?|properties|grips?|tabs?|holes?|span|supports?|rollers?|nose|results?|page|epoxy|composite|prepreg|lamina|mm|cm|m|in|inch(?:es)?|kn|n|lbf?|mpa|gpa|pa|psi|ksi|msi|deg(?:rees?)?|percent";
const KNOWN = new RegExp(`^(?:${OF_LANGUAGE}|${OF_AN_ANSWER}|${OF_THE_CASE})$`, "i");
const PHRASE_END = /[,?;:()]|\.(?=\s|$)|\b(?:which|what|where|how|why|when|does|do|did|will|would|can|could|show|give|tell|list|plot)\b/i;
const SUPPOSES = /\bw\/(?=\s)|\bsay\s+(?=(?:the|that|its|it|we|i)\b)|\b(?:with|using|having|given|assuming|suppos(?:e|ing)|when|once|after|(?<!\b(?:me|us|see|know|check|ask|sure|wonder|wondering)\s+)if|whose|but)\b(?!\s+(?:me|us)\b)/gi;
/** "What is wrong with my repair?", "check it with a 3D model", "what are you using for the caps?", "search for better layups", "like for
 * like", "have I solved one with a slot before?": of the work, and nothing supposed of the part. */
const OF_THE_WORK = /\b(?:wrong|off|matter|problems?|issues?|happen(?:s|ed|ing)?|going\s+on|verif(?:y|ied)|validated?|check(?:ed)?|confirm(?:ed)?|agrees?|agreement|help|start|begin)\s+(?:(?:it|this|that|the|these|those|result|results|answer)\s+){0,3}with\b|\b(?:are|is|were|was)\s+(?:you|it|this|we)\s+using\b|\b(?:searc?h|look(?:ing)?|serch|ask(?:ing)?|find|hunt)\s+for\b|\blike[\s-]+for[\s-]+like\b|^\s*(?:have|has|had|did)\s+(?:i|we|you)\b|^\s*how\s+(?:has|have|was|were)\b/i;
const THINGS = String.raw`(?:pl(?:y|ies)|layers?|laminas?|laminae|laminates?|lay-?ups?|materials?|prepregs?|composites?|fib(?:er|re)s?|matri(?:x|ces)|resins?|epox(?:y|ies)|coupons?|specimens?|strips?|plates?|tabs?|grips?|stiffness|strength|modulus|moduli)`;
/** "For weaker plies", "in a cheaper material", "at reduced stiffness", "weaker plies:": a thing of the part that is not said to be its own. */
const OWN = String.raw`(?!(?:the|its|this|that|these|those|my|our|your|their|each|every|all|both|any|which|what|an?|some)\b)`;
const OF_ANOTHER = new RegExp(String.raw`\b(?:(?:for|in|on|of|at|and|to|from)\s+(?:an?\s+|some\s+)?|(?:do|does|would|will)\s+)${OWN}([a-z][a-z-]*)\s+${THINGS}\b|(?:^|[,;:.?])\s*${OWN}([a-z-]*(?:er|ed|en|y|less|ing))\s+${THINGS}\s*(?=[,;:?.]|$)`, "gi");

/** Words of the case solved put together into another one, behind "with", "after" or "once": "a failed ply", "only one ply", "lower E2",
 * "most of the load", "load on one face". */
const RECAST = new RegExp(String.raw`\bfailed\b|\b(?:after|once)\b.*\bfail|\b(?:lower|higher|less|more|only)\s+(?:one\s+|an?\s+)?(?:\d\S*\s+)?(?:${THINGS}|[eg]\s?\d+|loads?|pull|force)\b|\bone\s+(?:tab|grip|side|face|end|edge)\b`
  + String.raw`|\bother\s+(?:fib(?:er|re)s?|materials?|resins?|grips?|tabs?|laminates?|lay-?ups?|loads?)\b|\b(?:most|part|some|smallest|lowest|largest|highest)\s+(?:of\s+)?(?:the\s+)?(?:loads?|pull|force)\b`, "i");
/** A value asked of the part after something in it failed, which a question of failure's own answer does not judge. */
export const ONCE_FAILED = /\b(?:stress(?:es)?|strains?|displacements?|deflections?|reactions?)\b[^?]*\b(?:with|after|once|when|if)\b[^?]*\bfail(?:ed|ure)\b(?!\s+(?:ind|crit|mode|load|theor|plot|value))/i;
const IN_USE = /\bin\s+(?:service|flight|use|practice)\b/i;
/** Beside a thing not said to be its own, more or less of it is another one: "at lower stiffness". */
const MORE = /^(?:lower|higher|more|less|greater|smaller|larger|bigger|fewer)$/i;

/** `own`: the words of the result's own material, as its name has them. */
export function supposesAChange(text: string, own = ""): boolean {
  if (OF_THE_WORK.test(text)) return false;
  const mine = new Set(own.toLowerCase().split(/[^a-z]+/).filter(Boolean));
  const unknown = (words: string) => words.toLowerCase().replace(/\[[^\]]*\]\s*\d*\s*s?\b/g, " ").split(/[^a-z0-9-]+/).some((word) => /[a-z]/.test(word) && !/\d/.test(word) && !KNOWN.test(word) && !mine.has(word) && !word.split("-").every((part) => !part || KNOWN.test(part)));
  if (IN_USE.test(text)) return true;
  for (const said of text.matchAll(SUPPOSES)) {
    const put = text.slice(said.index + said[0].length).split(PHRASE_END)[0];
    if (unknown(put) || RECAST.test(`${said[0]} ${put}`)) return true;
  }
  for (const said of text.matchAll(OF_ANOTHER)) { const how = said[1] ?? said[2]; if (MORE.test(how) || unknown(how)) return true; }
  return false;
}
