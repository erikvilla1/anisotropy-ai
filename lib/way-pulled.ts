/** Whether the page understands the whole of a question of failure, so that it may say yes or no (ADR-0099 amendment 20). A page reads no
 * meaning. "When I pull it" is the case solved, and "when I pull it harder", "widthwise", "with a notch" or "for a year" is another one, and
 * no list holds every way to say that. So it is turned round: this file lists what names no other case, the part, the pull, the load solved,
 * a load or level the page judges, who set it, the rule it is judged by, the ply asked of and the margin. A word that is not on it is left
 * over, and beside one no yes and no no is said. A word missing here costs a yes, never a wrong one. Pure: it reads words. */
import { askedLevel, levelInFigures, namesLevel, quantitiesIn, unitsInFigures } from "./asked-level";
import { leavesOut } from "./other-loading";
import { SHARE_WORDS_SOURCE } from "./numbers";
import { spelled } from "./spelled";

/** How the result was loaded: its kinds in the names of `otherLoading`, and on a plate the axis of its one load, null where it has several, and
 * which way along it. A coupon has no axis here: it is loaded along its length, y as drawn. */
export type Way = { kinds: readonly string[]; axis?: "x" | "y" | "z" | null; sign?: 1 | -1 | 0 };

/** What stands in place of a load that was read. */
const READ = "¤", NUM = String.raw`[-+−±]?\d+(?:[.,]\d+)*`;
const LOADS = String.raw`(?:loads?|loading|forces?|pull|push|displacement|stretch)`;
const LAYERS = String.raw`(?:pl(?:y|ies)|layers?|laminas?|laminae)`, TURN = String.raw`(?:°|º|deg(?:ree)?s?\b)?`;
const PART = String.raw`(?:coupon|plate|laminate|specimen|part|model|panel|sample|strip|layup|lay-up|stack)`;
/** A multiple of the load, as `levelInFigures` leaves it, with the load it is of. */
const MULTIPLE = String.raw`(?:${NUM}\s*(?:%|per\s?cent\b|times\b|[x×](?![a-z]))|${NUM}(?=\s+(?:of\s+)?(?:(?:the|this|that|its)\s+)?(?:applied\s+)?load\b)|\b(?:twice|double|half|triple|thrice)\b|${SHARE_WORDS_SOURCE})(?:\s*(?:more|less|extra|higher|lower)\b)?(?:\s*(?:of\s+)?(?:(?:the|this|that|its)\s+)?(?:(?:applied|same|present|current|solved)\s+)?(?:${LOADS}|pressure|tension)\b|\s*(?:as\s+(?:much|high)(?:\s+as\s+(?:now|this|that))?|this\s+one|that|this|it)\b)?`;
const TURNED = String.raw`\b(?:doubled?|doubling|tripled?|halved?|doubles|triples)\b`;
/** A word of change said of the load, right before the level it is changed to or by. */
const RAISED = String.raw`\b(?:rais(?:e|ed)|increas(?:e|es|ed)|reduc(?:e|es|ed)|lower(?:ed)?|goes|go|went|gets?|rises|taken|brought|drops|dropped|falls|scaled?|multipl(?:y|ied)|set)\b\s*(?:(?:it|(?:the|this|that)\s+${LOADS})\b\s*)?(?:(?:up|down)\b\s*)?(?:(?:to|by|from)\b)?(?=\s*(?:${READ}|\d|twice\b|half\b|double\b))`;

/** A word that names another case though the words around it are plain: a crack or a break the part has, the load it breaks at, a load put
 * on one ply. These are looked for first. */
const NEVER = [
  String.raw`(?:an?|the|with|after|one|its|this|that)\s+(?:crack|break|fail)\b`,
  String.raw`(?:at|under|with|to|by|near|until)\s+(?:(?:the|its|a|this)\s+)?(?:failure|breaking|break)\s+(?:load|force|pull|point)\b`,
  String.raw`(?:at|after|until|past|to|with|under)\s+(?:the\s+)?first[\s-]*ply\b`,
  // a load on one ply, in another place, or one the page is not told
  String.raw`(?:load|force|pull)(?:ed|ing|s)?\s+(?:(?:is|it|applied|put|taken)\s+)*(?:in|on|by|to|at|into)?\s*(?:(?:the|an?|one|each|any|only)\s+)*(?:(?:[-+±]?\d+\s*${TURN}|top|bottom|outer|inner|middle|first)\s*-?\s*)?${LAYERS}\b`,
  String.raw`(?:(?:load|force|pull|stretch|appl)\w*\s+(?:(?:it|this|is|applied|on)\s+)*|${READ}\s*)(?:here|there|twice|thrice|once|enough|good|strong|close|near)\b(?!\s+(?:the|as|is)\b)`, String.raw`the\s+right\b`,
  String.raw`(?:worst|first|last|weakest|critical|strong|good|fine|safe|enough)\s+(?:load|force|pull)\b`,
  // the part after something in it has gone, or loaded before; not loaded; the part as something else, or beside another
  String.raw`(?:holds?|survives?|safe|ok|okay|fine|enough)\s+(?:if|when|once|after|while|with)\b(?:(?!\bor\b)[^,.?;])*?\b(?:fail\w*|br(?:ea|o)k\w*|crack\w*)`,
  String.raw`(?:load|force|pull|point)\s+(?:that|it|where|which|when|at\s+which)\s+[^,.?;]*?(?:fail\w*|br(?:ea|o)k\w*|crack\w*)`, String.raw`(?:i|we|you)\s+hold\b`,
  String.raw`before(?=\s*(?:[?.!,;]|$))`, String.raw`(?:i|we|you|it|load|pull|force)\s+[a-z]+n['’]t\b`,
  String.raw`an?\s+pressure\b(?!\s+of\s+(?:${READ}|\d))`,
  String.raw`as\s+an?\b`, String.raw`(?:with|by|and|in|into|through|under)\s+(?:an?|the|my|its|another)\s+(?!lay-?up|stack)${PART}\b(?!\s*[,;])`, String.raw`(?:hold|carr|support|bear|tak)[a-z]*\s+(?:the|an?|my|this)\s+${PART}\b`,
];

/** Asking, politeness and the words that join, on every page that reads a question so. */
export const ASKING = [
  String.raw`(?:yes\s+or\s+no|or\s+not|or\s+no|at\s+all|of\s+course|thank\s+you)\b`,
  String.raw`(?:please|thanks?|hi|hello|hey|ok|okay|yes|sorry|really|actually|basically|overall|so|then|also|too|now|still|here|just|only|well|right(?=\s*(?:[?.!,]|$)))\b`,
  String.raw`(?:(?:tell|show|give|let|remind)\s+(?:me|us)|(?:want|need|like)\s+to\s+(?:know|see|check|ask)|(?:do\s+you|i)\s+think|are\s+you\s+sure|(?:is|are|was)\s+there|to\s+(?:fly|use)|good\s+to\s+go|sign(?:ed)?\s+(?:it\s+)?off|airworth\w*|certif\w*)\b`,
  String.raw`(?:check(?:ed)?|verify|confirm|know|see|say|wonder(?:ing)?|judge|assess|evaluate|find\s+out|mean|if|whether|unsafe)\b`,
  String.raw`(?:what|which|where|when|why|how|who|that)\b(?:['’]s\b)?`, String.raw`(?:worst|weakest|first|last)\b`,
  String.raw`(?:does|do|did|is|are|was|were|be|being|been|am|will|would|can|could|should|shall|may|might|has|have|had|going\s+to|able\s+to)(?:n['’]t)?\b`,
  String.raw`(?:i|we|you|it|its|this|these|the|an?|my|our|your|to|of|with|under|at|and|or|but|once|while|whilst|as|after|before)\b(?:['’](?:s|m|ll|re|d|ve)\b)?`,
];

/** `verdict` says the question asks yes or no; one of which ply fails first, or of the margin, may speak of the load it fails at. */
function known(way: Way, level: boolean, multiple: boolean, held: boolean, verdict: boolean): string[] {
  const { kinds } = way, has = (kind: string): boolean => kinds.includes(kind), coupon = way.axis === undefined && kinds.length === 1;
  // a page that says no loading of its own cannot tell whether a pull is the way it was solved: only a level of its load is compared. One loaded
  // both ways cannot tell which is meant
  const presses = has("compression") || has("bending") || has("a load across it"), pulled = kinds.length ? has("tension") && !presses : level, pushed = presses && !has("tension");
  const along = (coupon || !!way.axis) && kinds.length > 0 && kinds.every((kind) => kind === "tension" || kind === "compression"), shear = has("shear") && kinds.length === 1;
  const verbs = [String.raw`load(?:s|ed|ing)?`, ...(pulled || shear ? [String.raw`(?:pull|stretch)(?:s|es|ed|ing)?`] : []), ...(pushed ? [String.raw`push(?:es|ed|ing)?`] : []),
    ...(has("compression") && pushed ? [String.raw`(?:compress|squeez)(?:e|es|ed|ing)?`] : []), ...(has("bending") && pushed ? [String.raw`bend(?:s|ing)?|bent`] : []), ...(shear ? [String.raw`shear(?:s|ed|ing)?`] : [])];
  const acts = `(?:${verbs.join("|")})`, own = kinds.filter((kind) => !/^an? /.test(kind)).join("|") || "(?!)";
  const nouns = ["loads?", "loading", "forces?", "displacement", ...(pulled || shear ? ["pull", "stretch"] : []), ...(pushed ? ["push"] : []), ...(has("a pressure") ? ["pressure"] : []), own].join("|");
  const kind = String.raw`(?:(?:pure|uniaxial|axial|simple|plain)\s+)?(?:${own})(?:\s+(?:and|or)\s+(?:${own}))*`, adjective = pulled && kinds.length ? "tensile" : "(?!)";
  const several = kinds.length > 0 && !coupon && !way.axis, axis = way.axis ?? (along ? "y" : null), sign = coupon ? (has("tension") ? 1 : 0) : way.sign ?? 0;
  const direction = axis ? String.raw`(?:along|in)\s+(?:the\s+)?${sign > 0 ? String.raw`\+?` : sign < 0 ? "[-−]?" : ""}${axis}\b(?:[\s-]+(?:direction|axis)\b)?` : "(?!)";
  const load = String.raw`(?:(?:total|applied|given|set|stated|solved|present|current|same|full|whole|entered|chosen|actual|own|${adjective}|${own}${along ? "|axial" : ""}${several ? "|all|both|these|the" : ""}${level ? "|limit|proof|ultimate" : ""})\s+)*(?:${nouns})\b`;
  const set = String.raw`(?:\s+(?:(?:that|which|as)\s+)?(?:i|we|you)(?:['’]ve)?\s+(?:(?:have|had|just)\s+)*(?:set|gave|given|entered|applied|apply|typed|chose|asked(?:\s+for)?|put\s+in|used|solved(?:\s+(?:it\s+)?(?:with|at|for))?|stated|defined|specified|put)\b(?:\s+(?:you|it|here|in|on\s+it|to\s+it)\b)*)?(?:\s+(?:it|that\s+it)\s+(?:has|is\s+at|(?:is|was)\s+solved\s+(?:at|with|for|under))\b(?:\s+now\b)?)?`;
  return [
    // the load: one that was read, a multiple, the one solved, and who set it
    ...(level ? [RAISED, String.raw`(?:${READ})+(?:\s*(?:of\s+)?(?:(?:the|total|applied|${adjective})\s+)*(?:${nouns})\b)?`,
      String.raw`(?:from|between|up\s+to|by|before|until|for|about|around|only|just|exactly|roughly|nearly|almost|at\s+least|at\s+most|total\s+of|given|put|need(?:ed|s)?|want(?:ed)?|requir(?:e|ed|es))(?=\s+(?:(?:an?|the|about|only|total)\s+)*(?:(?:${load}|total)\s+of\s+(?:about\s+)?)?(?:${READ}|\d|twice\b|half\b|double\b))`] : []),
    ...(multiple ? [MULTIPLE, TURNED, String.raw`${NUM}(?=\s*(?:to|and|or|-|–)\s*${NUM}\s*(?:times|x|×|%))`] : []),
    ...(level ? [String.raw`(?:the\s+)?(?:customer|client|standard|specification|spec|rule)\b(?=\s+(?:asks|wants|needs|requires|says)\b)`, String.raw`asks?\s+for\b`, String.raw`is\s+(?:required|needed|wanted)\b`] : []),
    ...(held ? [String.raw`(?:use|using|add|apply|take)(?=\s+(?:an?\s+)?(?:safety|factor|fos|sf)\b)`, String.raw`on\s+(?:the\s+|its\s+)?(?:applied\s+)?load\b`, String.raw`(?:(?:an?|the)\s+)?(?:(?:safety|design)\s+factor|factor\s+of\s+safety|fos|sf)(?:\s+(?:of|is|=|at\s+least))*(?:\s*${NUM})?`, String.raw`${NUM}\s+(?:safety\s+factor|factor\s+of\s+safety|fos)\b`, String.raw`(?:above|over|below|under|(?:more|greater|higher|less|lower)\s+than)\s+${NUM}\b`, String.raw`(?:need(?:ed|s)?|want(?:ed)?|requir(?:e|ed|es))\b`, String.raw`(?:meets?|met|ha(?:s|ve)|reach(?:es)?|achieves?|at\s+least)\b`] : []),
    String.raw`(?:for\s+(?:(?:the|this|that|an?)\s+)?|given\s+(?:the|this|that)\s+)?(?:${load})${set}(?:\s+(?:is|was)\s+(?:applied|on|put\s+on(?:\s+it)?)\b|\s+on(?=\s*(?:[?.!,;]|$)))?`,
    String.raw`(?:to|at)\s+this\s+level\b`, String.raw`(?:on|to)\s+(?:it|this|(?:the|this|my|our)\s+${PART})\b`,
    // the pull, as it was solved
    String.raw`(?:(?:is|are|was|were|being|be|get|gets)\s+)?(?:${acts}|appl(?:y|ied|ying))\b(?:\s+(?:(?:it|this|(?:the|this|my|our)\s+${PART})\b))?`,
    ...(along ? [String.raw`(?:(?:at|by|on|from)\s+)?both\s+(?:its\s+|the\s+)?(?:ends|grips|tabs)\b`, String.raw`(?:(?:at|by)\s+)?(?:the|its)\s+(?:ends|grips)\b`, String.raw`(?:by|in|with|at)\s+(?:the\s+|its\s+|these\s+)?(?:coupled\s+)?(?:grips|tabs)(?:\s+on)?\b`,
      String.raw`apart\b`, String.raw`(?:lengthwise|lengthways|axially)\b`, String.raw`along\s+(?:its|the)\s+(?:length|axis)\b`, String.raw`in\s+the\s+0\s*(?:°|º|deg(?:ree)?s?\b)?\s*-?\s*direction\b`] : []),
    ...(axis ? [direction, String.raw`(?:with\s+)?no\s+(?:load|pull|push|force)\s+(?:along|in)\s+(?:the\s+)?(?!${axis})[xyz]\b(?:[\s-]+direction\b)?`] : []), ...(has("a pressure") ? [String.raw`on\s+(?:its|the)\s+face\b`] : []),
    String.raw`(?:in|under|of|for)\s+${kind}\b`,
    // the way it fails, which `otherLoading` tells from the way it is loaded: "does it fail in tension or shear?"
    String.raw`(?:fail|break)s?\s+in\s+(?:either\s+)?(?:tension|compression|shear)(?:(?:\s*,)?\s*(?:(?:or|and)\s+)?(?:in\s+)?(?:tension|compression|shear))*\b`,
    // the part as it stands: `otherCase` has compared every size, layup and material with the result's own
    String.raw`(?:with\s+)?${NUM}\s*-?\s*(?:mm|cm|in(?:ch(?:es)?)?)\s*-?\s*(?:wide|long|thick|tabs?|width|length|thickness|hole|span)\b`, String.raw`(?:with\s+)?(?:an?\s+|the\s+)?(?:width|length|thickness|span)\s+(?:of|is)\s+${NUM}\s*(?:mm|cm|in(?:ch(?:es)?)?)\b`,
    String.raw`\[[^\]]*\]\s*\d*s?`, String.raw`(?:im|as|t)\d+[a-z]*(?:\s*\/\s*\d+(?:-\d+)?)?\b`,
    String.raw`(?:(?:the|this|that|my|our|your|an?)\s+)?${PART}\b${set}`, String.raw`(?:with|at|for|in|of)\s+(?:this|these)\s+(?:width|length|size|sizes|thickness|material|design)\b`,
    String.raw`(?:in|for|of)\s+(?:(?:this|our)\s+case\b|the\s+case(?=\s+(?:i|we|you)\s))${set}`, String.raw`if\s+(?:so|not)\b`, String.raw`anywhere\b(?<=\b(?:fail|break|crack)s?\s+anywhere)`,
    String.raw`as\s+(?:it\s+(?:is|stands)|is|(?:it\s+is\s+|i\s+|we\s+|you\s+)?(?:shown|drawn|solved|set(?:\s+(?:it\s+)?up|\s+it)?|given|stated|modell?ed|entered))\b`, String.raw`like\s+(?:this|that)\b`, String.raw`(?:the|this)\s+way(?=\s+(?:it|this|i)\s+(?:is|was|have|am)\b)`, String.raw`(?:this|that)\s+hard\b`, String.raw`fully(?=\s+loaded\b)`, String.raw`in\s+place\b`,
    // a ply, or which one
    String.raw`(?:(?:in|for|of|at)\s+)?(?:(?:the|each|every|any|all|which|what|both)\s+)*(?:(?:weakest|worst|first|critical|governing)\s+)?(?:[-+−±]?\d{1,2}\s*(?:°|º|deg(?:ree)?s?\b)?(?:\s*(?:,|and|or|\/)\s*(?=[-+−±]?\d))?\s*-?\s*)*${LAYERS}\b(?:\s*(?:no\.?|number|#)?\s*\d+\b)?(?:\s*(?:,|and|or)\s*(?:ply\s+)?\d+\b)*`,
    String.raw`any(?:thing|\s+(?:margin|reserve|failure|failures))\b`, String.raw`(?:something|nothing)\b`,
    // the rule it is judged by, and where the answer comes from
    String.raw`(?:(?:according\s+to|by|with|using|under|for|per|in|on)\s+)?(?:the\s+)?(?:tsai[\s-]*(?:wu|hill)|hashin|puck|hoffman|larc\w*|max(?:imum)?[\s-]*(?:stress|strain))(?:['’]s)?(?:\s+(?:failure\s+)?(?:criteri(?:on|a)|rule|theory))?\b`,
    String.raw`(?:(?:according\s+to|based\s+on|judging\s+by|by|from|in)\s+)(?:(?:the|this|these|that|your|my|our|its)\s+)?(?:results?|run|analysis|simulation|model|solve|solution|fea|numbers|criteri(?:on|a)|setup|test(?:ing)?(?:\s+machine)?|machine|calculation|page|answer)\b`,
    String.raw`(?:pass(?:es)?|survives?)\s+(?:the|this|its)\s+(?:test|pull)\b`, String.raw`at\s+the\s+end\s+of\s+the\s+(?:pull|load|run|test)\b`, String.raw`(?:at|near)\s+the\s+(?:holes?|edges?|corners?|middle|cent(?:re|er))(?=\s*(?:[?.!,;]|$))(?<=\b(?:holds?|fails?|breaks?|safe|ok|okay|fine|enough)\s+(?:at|near)\s+the\s+\w+)`, String.raw`in\s+(?:the\s+end|total|general|short)\b`,
    // the verdict
    String.raw`(?:hold(?:s|ing)?|survives?|surviv(?:ed|ing)|fail(?:s|ed|ing)?|break(?:s|ing)?|pass(?:es)?|safe(?:ly)?|ok(?:ay)?|fine|good|adequate|acceptable|strong|enough|all\s*right|alright|sufficient|carr(?:y|ies|ying)|tak(?:e|es|ing)|bears?|withstands?|handles?|resists?|copes?\s+with|supports?|endures?)\b(?:\s+(?:up|together|out)(?!\s+of)\b)?`,
    String.raw`stands?\s+(?:up\s+to\s+)?(?=${READ}|(?:the|this|that)\s+(?:applied\s+)?(?:load|pull|force)\b)`, String.raw`(?:make\s+it|give(?:s)?\s+(?:way|out)|go(?:es)?\s+first)\b`,
    String.raw`(?:(?:does|do|did|will|would|can|could)\s+(?:it|this|that)|it|pl(?:y|ies))\s+cracks?\b`, String.raw`(?:first[\s-]*ply\s+)failure\b`, String.raw`(?:before|without|no|any)\s+(?:(?:any|a|the|first)\s+)*(?:${LAYERS}\s+)?(?:failure|failing|breaking|cracking)\b`, String.raw`already\s+(?:failed|broken|cracked)\b`, String.raw`failure\s+(?:mode|index|criteri(?:on|a))\b`,
    // the margin, and how near it is
    String.raw`(?:(?:any|the|what|which|a|its|positive|negative|enough|some)\s+)*margins?(?:\s+(?:of\s+safety|to\s+failure|(?:is\s+)?left|of))?(?:\s+(?:is|be|stays?)\s+(?:still\s+)?(?:positive|negative|above\s+zero))?\b`, String.raw`(?:reserve|safety|load)\s+(?:factor|ratio|margin)\b`, String.raw`factors?\s+of\s+safety\b`, String.raw`(?:margin|reserve|ratio|index|factor|criteri(?:on|a)|mode|governs?|governing|critical|decid(?:es|ing))\b`,
    String.raw`(?:how\s+)?(?:close|near|far)\s+(?:(?:is|are|was)\s+(?:it|this|(?:the|this)\s+(?:${PART}|${LOADS}))\s+)?(?:to|from)\s+(?:failure|failing|breaking)\b`, String.raw`(?:by\s+)?how\s+(?:much|far|close|near|soon|many)(?:\s+(?:more|harder|further|higher|extra|over|under))?\b`, String.raw`how\s+hard\b`, String.raw`(?:at|by|with|to|under)\s+what\b`,
    ...(verdict ? [] : [String.raw`there\b`, String.raw`${NUM}\s*(?:mm|cm|in(?:ch(?:es)?)?)\b`, String.raw`(?:reach(?:es|ed)?|got|gets?|gives?|means?|for)\b`, String.raw`(?:the\s+)?[-+−±]?\d{1,2}(?:°|['’]?s\b)?(?!\s*[.,]?\d|\s*(?:%|mm\b|cm\b|in(?:ch(?:es)?)?\b|[kmg]?pa\b|k?n\b|lbf?\b|times\b|x\b))`, String.raw`(?:to|at|until|till|of|the|its|from|towards?|for|after)?\s*(?:failure|breakage)(?:\s+(?:load|force|point|stress|strain))?\b`, String.raw`(?:until|till)\b`, String.raw`(?:strength|stress(?:es)?|strains?|elements?|value|number|point|more|much|far|soon|early|earliest|order|location|place|largest|highest|lowest)\b`]),
    ...ASKING,
  ];
}

const built = new Map<string, RegExp>();
function reader(way: Way, level: boolean, multiple: boolean, held: boolean, verdict: boolean): RegExp {
  const key = [way.kinds.join("+"), way.axis, way.sign, level, multiple, held, verdict].join();
  let made = built.get(key);
  if (!made) built.set(key, made = new RegExp(String.raw`(?:${known(way, level, multiple, held, verdict).map((words) => `(?:${words})`).join("|")})(?![\p{L}\p{N}])`, "iyu"));
  return made;
}
const STOPS = new RegExp(String.raw`(?<![a-z0-9])(?:${NEVER.join("|")})`, "gi");

/** The words of a question of failure the page has not understood, as they stand in it; empty where nothing is left. `way` is how the
 * result was loaded; with no kinds the page does not say, and then a pull is no word it knows. */
export function leftUnread(message: string, way: Way, verdict = true): string[] {
  const typed = spelled(message), level = askedLevel(typed);
  // a multiple that cannot be read is asked for, with no verdict; "does it hold without the bending?" is the case solved where it bends nothing
  if (level.unread !== null || leavesOut(typed, way.kinds, true)) return [];
  const figures = unitsInFigures(levelInFigures(typed));
  let text = figures;
  for (const q of quantitiesIn(figures)) text = text.slice(0, q.at) + READ.repeat(q.end - q.at) + text.slice(q.end);
  const read = reader(way, namesLevel(level), level.words !== null && (level.safety === null || level.times !== level.safety), level.safety !== null, verdict);
  return wordsLeft(text, read, verdict ? STOPS : null);
}

/** The words of a text that `read`, a sticky pattern of the phrases a page knows, does not take, joined where they stand together. A place
 * `stops` finds names another case though its words are plain ones, and is never read over. */
export function wordsLeft(text: string, read: RegExp, stopping: RegExp | null): string[] {
  const left: { at: number; end: number }[] = [], leave = (at: number, end: number): void => {
    const last = left.at(-1);
    if (last && !/[a-z0-9.?!;:,]/i.test(text.slice(last.end, at))) last.end = end; else left.push({ at, end });
  };
  const stops = stopping ? [...text.matchAll(stopping)] : [];
  for (let at = 0; at < text.length;) {
    const stop = stops.find((m) => m.index === at);
    if (stop) { leave(at, at + stop[0].length); at += stop[0].length; continue; }
    read.lastIndex = at;
    const found = read.exec(text)?.[0].length ?? 0;
    const cut = stops.find((m) => m.index > at && m.index < at + found); // a word that names another case is never read over
    if (found) { at = cut ? cut.index : at + found; continue; }
    const word = /^(?:[\p{L}\p{N}%°]+(?:[.'’-][\p{L}\p{N}]+)*|¤+|[+>*])/u.exec(text.slice(at));
    if (word) leave(at, at + word[0].length);
    at += word?.[0].length ?? 1;
  }
  return left.map(({ at, end }) => text.slice(at, end).trim());
}
