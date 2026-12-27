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
const PLAIN = /\bboth\s+(?:ends|sides|edges|directions)\b|\b(?:as|like)\s+before\b|\bwhile\s+in\s+\w+|\bmore\s+or\s+less\b|\bor\s+not\b|\band\s+(?:if\s+so[,]?\s+)?why\b|\bafter\s+(?:the|a)\s+(?:drop|cut|reduction|rise|change|gust)\b|\bthe\s+whole\s+(?:flight|time|span)\b|\bthough\s*\??$/gi;
/** A state of the repair named behind the thing asked of: "does it carry 1,164 N/mm undamaged?". */
const STATE = /\b(?:elastic\w*|plastic\w*|yield\w*|(?:non)?linear\w*|perman\w*|revers\w*|soften\w*|let(?:s|ting)?\s+go|fail\w*|(?:un)?br[eo]k\w*|(?:un)?crack\w*|split\w*|(?:un)?damag\w*|intact|whole|sound|safe\w*|hold(?:s|ing)?|surviv\w*|strain\w*|deform\w*|attached|(?:de|dis)-?bond\w*|peel\w*|strength|margin)\b/i;

/** The words that may stand behind what holds, lets go or breaks: the load, how it is put on, and where or when. Any other word may be a condition the
 * page doesn't judge, "does it hold 260 N/mm harmlessly?". Behind yielding or softening, the first things to happen, a condition changes nothing. */
const LOADING = new Set(("a an the our my this that its it is are be of at under with for up to in on down along across over from during per by as if when once about around roughly again also now then today please right actually "
  + "load loads loaded loading line pull pulled push tension compression applied put acts act acting stated given total whole flight both ends sides end side direction spanwise lengthwise chordwise static steady peak gross net design limit ultimate proof working service "
  + "times time twice double doubled half triple thrice x one two three four five ten second seconds minute minutes hour hours cycle cycles first last next same "
  + "added extra more less off raised raise raises lowered lower higher increased increases reduced reduces drops dropped drop rises goes go another further than top "
  + "span wing root tip skin fuselage hull tail frame rib spar machine test tests bench rig lab pull-test gust turn climb cruise landing take-off flight pressure cabin bending table report spec requirement case taken read model run mesh page here room temperature "
  + "factor safety and n mm m in kn lb lbf kip kips so why or not").split(" "));
const onlyLoading = (behind: string): boolean => (behind.toLowerCase().match(/[a-z][a-z-]*/g) ?? []).every((word) => LOADING.has(word));

/** What the question asks of, or null where it is in no form of the list, is turned round, or names a second thing. */
export function askedOf(question: string): AskedOf | null {
  if (TURNED.test(question) || NOT.test(question.replace(/\bor\s+not\b/gi, " "))) return null;
  for (const verb of question.matchAll(new RegExp(YES_NO, "gi"))) {
    const text = question.slice(verb.index + verb[0].length);
    if (STATED.test(text) && !READ.some(({ form }) => form.test(text))) continue;
    for (const { form, judged, happens } of READ) {
      const read = form.exec(text);
      if (!read) continue;
      const behind = text.slice(read[0].length).replace(NEXT, "").replace(PLAIN, " ");
      const early = happens && (judged.has("limit") || judged.has("onset"));
      return JOINS.test(behind) || STATE.test(behind) || (!early && !onlyLoading(behind)) ? null : { judged, happens };
    }
    return null;
  }
  return null;
}
