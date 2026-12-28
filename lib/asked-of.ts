/** What a yes or no question of a repair at a load asks of, read whole from a closed list of forms (ADR-0136 amendment 15): "does the adhesive
 * yield", "will the bond hold", "do the fibres break". A Yes or a No is given only where the thing judged is this one, so a question in any other
 * words, one that turns the thing round ("does it avoid yielding?") or one that joins a second thing to it is told the facts without the word.
 * Add a form here only where its Yes and its No are plain at every load. Pure, so `tests/repair-level.test.ts` holds it. */

/** Where a yes or no question starts: its verb, at the start of a sentence or a clause, or behind a load. */
export const YES_NO = /(?:^|[,.;:?!]\s*|\b(?:so|then|and|but|load|loads|n\/mm|lb\/in)\s+)(?:does|do|did|is|are|was|will|would|can|could|has|have|had|should|won't|doesn't|isn't|didn't)\b/i;

/** What a question asks of: what the page judges that is the same thing, and whether a Yes says that it happens. */
export type AskedOf = { judged: ReadonlySet<string>; happens: boolean };

const OWN = "(?:(?:the|this|our|my|its|that)\\s+)?";
const BOND = `${OWN}(?:adhesive|glue|bond)(?:\\s*-?line)?`, REPAIR = `(?:${OWN}(?:(?:stepped|bonded|composite|whole)\\s+)*(?:repair|joint|panel)|it)`, PATCH = `${OWN}patch`;
const LIMIT = "(?:(?:its|the)\\s+)?(?:adhesive'?s?\\s+)?(?:shear\\s+)?elastic\\s+limit", RANGE = "(?:(?:its|the)\\s+)?elastic\\s+(?:limit|range|region)";
const PAST = "(?:past|beyond|over|above|outside)", UNDER = "(?:within|inside|below|under|in)";
const PASSES = "(?:reach|pass|exceed)(?:s|es|ed|ing)?", STAYS = "(?:(?:stay|remain)(?:s|ed|ing)?\\s+)?";
const LOAD = "(?:a\\s+(?:line\\s+)?load\\s+of\\s+|the\\s+)?[\\d][\\d,.]*\\s*(?:k?N|lbf?|kips?)\\s*\\/\\s*(?:mm|m|in)";
const CARRIES = "(?:hold|carr(?:y|ie)|tak(?:e)?|surviv(?:e)?|withstand|support)(?:s|d|ed|ing)?";
/** The words that may stand between the thing asked of and what it does. None of them changes a Yes: "nearly", "just" and "partly" are not here. */
const BETWEEN = "(?:(?:be|been|have|has|is|still|already|now|then|actually|really|also)\\s+)*";

const ELASTIC = ["limit", "shear"], BONDED = ["bond"];
/** The thing asked of, what it does, what the page judges that is the same, and whether it is a thing that happens. */
const FORMS: readonly (readonly [string, string, readonly string[], boolean])[] = [
  [`(?:${BOND}|${REPAIR})`, `(?:(?:begin|began|begun|start(?:s|ed)?)\\s+to\\s+)?yield(?:s|ed|ing)?|(?:(?:go|goes|going|gone|turn(?:s|ed)?|becom(?:e|es|ing))\\s+)?plastic|(?:(?:go|goes|gone|get|gets)\\s+)?${PAST}\\s+${RANGE}|${PASSES}\\s+${LIMIT}`, ELASTIC, true],
  [`(?:${BOND}|${REPAIR})`, `${STAYS}(?:(?:fully|entirely)\\s+)?elastic|${STAYS}${UNDER}\\s+${RANGE}`, ELASTIC, false],
  [`(?:${BOND}'?s?\\s+)?${OWN}(?:adhesive\\s+)?shear(?:\\s+(?:stress|strain))?(?:\\s+in\\s+${BOND})?`, `(?:${PAST}\\s+${LIMIT}|${PASSES}\\s+${LIMIT})`, ELASTIC, true],
  [LIMIT, "(?:reached|passed|exceeded)", ELASTIC, true],
  [LOAD, `${PAST}\\s+${LIMIT}`, ELASTIC, true],
  [LOAD, `(?:within|below|under)\\s+${LIMIT}`, ELASTIC, false],
  ["(?:any|the\\s+first|a)\\s+limit", "(?:reached|passed|exceeded)", ["first"], true],
  [BOND, "(?:(?:begin|began|begun|start(?:s|ed)?)\\s+to\\s+)?soften(?:s|ed|ing)?", ["onset"], true],
  [`(?:${BOND}|${PATCH}|${REPAIR})`, "let(?:s|ting)?\\s+(?:go|loose)|(?:com(?:e|es|ing)|came|peel(?:s|ed|ing)?|fall(?:s|en|ing)?)\\s+(?:off|apart|loose)|(?:de|dis)-?bond(?:s|ed|ing)?", BONDED, true],
  [BOND, "(?:fail|break)(?:s|ed|ing)?|broken?", BONDED, true],
  [`(?:${BOND}|${PATCH})`, `${CARRIES}(?:\\s+(?:on|up))?|stay(?:s|ed|ing)?\\s+(?:on|attached|bonded)`, BONDED, false],
  [REPAIR, "(?:fail|break)(?:s|ed|ing)?|broken?", ["carries"], true],
  [REPAIR, `${CARRIES}(?:\\s+up)?`, ["carries"], false],
  ["(?:(?:the|any|a|its|the\\s+first|any\\s+of\\s+the)\\s+)?(?:pl(?:y|ies))", "crack(?:s|ed|ing)?|fail(?:s|ed|ing)?", ["ply", "failed", "matrix"], true],
  ["(?:(?:the|any|its|any\\s+of\\s+the)\\s+)?fib(?:er|re)s?", "(?:fail|break)(?:s|ed|ing)?|broken?", ["fibre"], true],
  ["(?:(?:the|any|its)\\s+)?matrix", "(?:crack|fail)(?:s|ed|ing)?", ["matrix"], true],
  ["(?:the\\s+)?peel(?:\\s+stress)?", `${PASSES}\\s+(?:its|the)\\s+(?:peel\\s+)?strength`, ["peel"], true],
  ["(?:the\\s+)?peel\\s+strength", "(?:reached|passed|exceeded)", ["peel"], true],
];
const READ = FORMS.map(([of, does, judged, happens]) => ({ form: new RegExp(`^\\s+${of}\\s+${BETWEEN}(?:${does})(?=\\s|[,.;:?!]|$)`, "i"), judged: new Set(judged), happens }));

/** The load stated ahead of the question: "the load is 240 N/mm, does the bond let go?". */
const STATED = /^\s+(?:(?:now|about|at|set\s+(?:to|at)|raised\s+to|lowered\s+to)\s+)*\d/i;
/** Words that turn a question round: "does it cease to be elastic?". */
export const TURNED = /\b(?:avoid\w*|free|escap\w*|ceas\w*|stop\w*|prevent\w*|(?:kept|keeps?|far|safe)\s+from|hardly|barely|anything\s+but)\b/i;
const NOT = /\b(?:not|never|without|no|nor|neither)\b|n't\b/i;
/** Words that join another thing to the question, which a Yes or a No would seem to be of too. */
const JOINS = /\b(?:and|but|while|whil?st|before|after|until|till|though|although|because|unless|yet|both|or)\b/i;
/** Another question behind the first, which is asked for a value and not for a Yes. */
const NEXT = /\?\s+(?:and\s+)?(?:what|how|where|which|when|why)\b[\s\S]*$/i;
/** Words behind the load that hold one of those and join nothing. */
const PLAIN = /\b(?:per\s+unit|of)\s+(?:the\s+)?(?:(?:plate|strip|panel|repair|unit)\s+)?width\b(?!\s+direction)|\bboth\s+(?:ends|sides|edges|corners)\b|\b(?:as|like)\s+before\b|\bwhile\s+in\s+\w+|\bmore\s+or\s+less\b|\bor\s+not\b|\band\s+(?:if\s+so[,]?\s+)?why\b|\bafter\s+(?:the|a)\s+(?:drop|cut|reduction|rise|change|gust)\b|\bthe\s+whole\s+(?:flight|time|span)\b|\bonce(?=\s*(?:[?.!,]|$))|\b(?:from|down|on)\s+each\s+side\b|\b(?:along|parallel\s+to)\s+the\s+(?:0\s+)?(?:pl(?:y|ies)|fib(?:re|er)s?)\b|\b0\s+degree\s+direction\b|\bthough\s*\??$/gi;
/** A state of the repair named behind the thing asked of: "does it carry 1,164 N/mm undamaged?". */
const STATE = /\b(?:elastic\w*|plastic\w*|yield\w*|(?:non)?linear\w*|perman\w*|revers\w*|soften\w*|let(?:s|ting)?\s+go|fail\w*|(?:un)?br[eo]k\w*|(?:un)?crack\w*|split\w*|(?:un)?damag\w*|intact|whole|sound|safe\w*|hold(?:s|ing)?|surviv\w*|strain\w*|deform\w*|attached|(?:de|dis)-?bond\w*|peel\w*|strength|margin)\b/i;

/** The words that may stand behind the load: how much it is, where it comes from, and where or when it acts. Any other word may be a condition or a way of
 * loading that the page doesn't judge, "does it hold 260 N/mm with fasteners?", so it takes the Yes and the No away and is named. */
const LOADING = new Set(("a an the our my this that its it is are be of at under with for up to in on down along over from during per by as if when once about around roughly again also now then today please pls right actually speaking use "
  + "load loads loaded loading line pull pulled pulling tension tensile push pushed compression applied put acts act acting sees see gets stated given total whole flight both ends end direction spanwise lengthwise lengthways longitudinally static quasi-static steady peak gross net design limit ultimate proof working "
  + "times time twice double doubled half triple thrice x one two three four five ten second seconds minute minutes hour hours first last next same "
  + "added extra more less off raised raise raises lowered lower higher increased increases reduced reduces drops dropped drop rises goes go another further than top remain remains would will can could does has have were being held told instead all since after we you i they my your boss asks said asked given which only even itself anyway really honestly wonder check thank mate guys sure "
  + "add adds additional increase greater grows climbs jumps comes come coming bring brings brought plus minus above beyond past below beneath subtract reduce reduction decrease decreases decreased cut cuts smaller slightly somewhat much far relief shed falls fall trimmed relaxed eases backed modest new present old removed out away back stepped harder overshoot becomes gone zero tare take takes carries left settle settles feels puts pulls "
  + "span wing root tip skin fuselage hull tail frame rib spar panel floor machine test tests testing bench rig lab gust turn climb cruise dive landing take-off takeoff touchdown lift ground manoeuvre maneuver pull-up rough turbulence weight engine pylon flap door window lug grip grips clamps actuator jack cell track tank valve middle centre upper cover sheet office customer stress calculation numbers based due caused fe abaqus unit length gusts overload dll term short membrane straight pure uniaxial maximum in-plane patch repair joint stringers carry must settled inboard outboard further metre metres knock knocked rise sign measured throughout table report spec requirement case taken read model run mesh page here "
  + "factor safety and n mm m kn lb lbf kip kips so why or not").split(" "));
/** The load put on more than once, which is also read as a multiple of it: "does it carry 240 N/mm twice?". */
const AGAIN = new RegExp(`${LOAD}\\s+(?:twice|thrice|\\w+\\s+times)\\b`, "i");
/** A load that comes from bending or from pressure is still the pull stated, "240 N/mm from wing bending". */
const FROM = /\b(?:from|due\s+to|caused\s+by)\s+(?:the\s+)?(?:[a-z]+\s+)?(?:bending|pressure)\b/gi;
/** Another way of loading, wherever the question names it. The adhesive's own shear and peel are no load. */
const OTHER_LOADING = /(?:\b(?:in|under|of|on|with|by|a|an)\s+(?:(?:a|an|the|pure|in-plane|out-of-plane|cabin|internal|wing|combined)\s+)*)?(?:\b(?:bending|bent|torsion\w*|twist\w*|fatigue|cyclic|pressuri[sz]\w*|(?:over-?)?pressure\s+loads?|(?<=\b(?:in|under|of|with|by)\s+(?:(?:the|cabin|internal|air|a)\s+)*)pressure(?!\s+(?:off|down|up|drops?|test)\b)|bi-?axial\w*|buckl\w*|impact|sideways|crosswise|chordwise|width-?wise|transverse\w*|shear\s+(?:flow|loads?)|peel\s+loads?|(?:in|out)-(?:of-)?plane\s+shear)\b|\b(?<=\b(?:in|under|of)\s+(?:(?:a|pure|in-plane)\s+)?)(?:shear|peel)\b)(?:\s+(?:loads?|flow|tension|moment|hull|cabin|cycles?))?/i;
/** A direction that is not the strip's own length, "in the width direction", "in both directions", "at right angles": another way of pulling. */
const OTHER_WAY = /\b(?:in|along)\s+(?:(?:the|its|a)\s+)?(?!(?:the|its|an?|any|this|that|same|length|long|longitudinal|lengthwise|axial|span|spanwise|0|zero|pull|pulling|load|loading|strip|fib(?:re|er)s?|main|stated|first|x)\b)[\w-]+°?(?:\s*(?:degrees?|deg))?\s+directions?\b|\b(?:in\s+the\s+direction\s+of|along)\s+(?:the|its)\s+width\b|\bat\s+(?:a\s+)?right\s+angles?\b/i;
const words = (text: string): string[] => text.toLowerCase().match(/[a-z][a-z-]*/g) ?? [];
/** What follows the last load named, to the end of its sentence: there "with", "if" and "when" lead to a condition, "with the rib off", and a part
 * of the repair is a place it is asked of. */
const LEADS = /^(?:with|if|when|once|patch|repair|joint|stringers|carry|must)$/;
const SAME = /\bwith\s+(?:this|the\s+(?:same|present|current)|our|my)\s+(?:layup|laminate|adhesive|glue|mesh|repair|model)\b|\bwith\s+(?:a|the|no)?\s*(?:factor\s+of\s+)?safety\b/gi;
function behindLoad(text: string): string {
  const load = [...text.matchAll(new RegExp(`${LOAD}|\\bloads?\\b`, "gi"))].at(-1);
  return load ? text.slice(load.index + load[0].length).replace(SAME, " ").split(/[?!;]|\.(?=\s|$)/)[0] : "";
}
const known = (word: string): boolean => LOADING.has(word) && !LEADS.test(word);
const onlyLoading = (behind: string): boolean => words(behind.replace(SAME, " ")).every((word) => LOADING.has(word)) && words(behindLoad(behind)).every(known);
const read = (question: string): string => question.replace(/\blimit\s+in\s+shear\b/gi, "limit").replace(FROM, " ");
/** What a question may name behind the load that the page answers in its own words, so it is no condition left out. */
const NAMED = /^(?:the|its|any|no|every|ever|yet|still|has|have|had|does|do|did|can|could|adhesive|glue|bond|bondline|line|pl(?:y|ies)|fib(?:er|re)s?|matrix|patch|repair|joint|range|anything|nothing|something|begins?|begun|starts?|started|come|comes|came|gives?|way|being|been|be|even|already|just|only|well|far|but|same)$/;

/** Another way of loading the question names, in its words; null where it names none. */
export const otherLoading = (question: string): string | null => (OTHER_LOADING.exec(read(question)) ?? OTHER_WAY.exec(question))?.[0].trim() ?? null;
/** What the question names that is not judged: another way of loading, or a condition behind the load that is not in the list; null where there is none. */
export function notJudged(question: string): string | null {
  const loading = otherLoading(question);
  if (loading) return loading;
  const verb = YES_NO.exec(question);
  if (!verb) return null;
  const behind = behindLoad(read(question.slice(verb.index + verb[0].length)).replace(NEXT, "").replace(PLAIN, " ")), parts = [...behind.matchAll(/[A-Za-z][A-Za-z-]*/g)];
  const first = parts.findIndex(([word]) => !known(word.toLowerCase()) && !NAMED.test(word.toLowerCase()) && !STATE.test(word) && !JOINS.test(word) && !NOT.test(word));
  if (first < 0) return null;
  let from = first; // from the word that leads to it: "with fasteners", "near an edge"
  while (from > 0 && !/^(?:in|on|with|under|at|for|if|when|over|after|before|of|and)$/i.test(parts[from][0]) && first - from < 4) from -= 1;
  return behind.slice(parts[from].index).trim().replace(/[\s,.:]+$/, "").slice(0, 60);
}

/** What the question asks of, or null where it is in no form of the list, is turned round, or names a second thing. */
export function askedOf(question: string): AskedOf | null {
  if (TURNED.test(question) || NOT.test(question.replace(/\bor\s+not\b/gi, " "))) return null;
  if (otherLoading(question)) return null;
  for (const verb of question.matchAll(new RegExp(YES_NO, "gi"))) {
    const text = read(question.slice(verb.index + verb[0].length));
    if (STATED.test(text) && !READ.some(({ form }) => form.test(text))) continue;
    for (const { form, judged, happens } of READ) {
      const found = form.exec(text);
      if (!found) continue;
      const behind = text.slice(found[0].length).replace(NEXT, "").replace(PLAIN, " ");
      return AGAIN.test(behind) || JOINS.test(behind) || STATE.test(behind) || !onlyLoading(behind) ? null : { judged, happens };
    }
    return null;
  }
  return null;
}
