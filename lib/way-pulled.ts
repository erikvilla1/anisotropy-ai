/** Whether the page understands the whole of a question of failure, so that it may say yes or no (ADR-0099 amendment 20). A page reads no
 * meaning. "When I pull it" is the case solved, and "when I pull it harder", "widthwise", "with a notch" or "for a year" is another one, and
 * no list holds every way to say that. So it is turned round: this file lists what names no other case, the part, the pull, the load solved,
 * a load or level the page judges, who set it, the rule it is judged by, the ply asked of and the margin. A word that is not on it is left
 * over, and beside one no yes and no no is said. A word missing here costs a yes, never a wrong one. Words that are each known can still make
 * another case together ("if I strip a ply"), so a clause that sets a condition is read whole, by one short grammar. Pure: it reads words. */
import { askedLevel, levelInFigures, namesLevel, quantitiesIn, unitsInFigures } from "./asked-level";
import { leavesOut } from "./other-loading";
import { SHARE_WORDS_SOURCE } from "./numbers";
import { spelled } from "./spelled";

/** How the result was loaded: its kinds in the names of `otherLoading`, and on a plate the axis of its one load, null where it has several, and
 * which way along it. A coupon has no axis here: it is loaded along its length, y as drawn. `hole` is whether it was solved with an open hole at
 * its middle, null where the result does not say. */
export type Way = { kinds: readonly string[]; axis?: "x" | "y" | "z" | null; sign?: 1 | -1 | 0; hole?: boolean | null };

/** What stands in place of a load that was read. */
const READ = "¤", NUM = String.raw`[-+−±]?\d+(?:[.,]\d+)*`;
const LOADS = String.raw`(?:loads?|loading|forces?|pull|push|displacement|stretch)`;
const LAYERS = String.raw`(?:pl(?:y|ies)|layers?|laminas?|laminae)`, TURN = String.raw`(?:°|º|deg(?:ree)?s?\b)?`;
/** One of a row of angles or places before "plies", with the space or dash behind it, "0/90", "45° -": each sign of the row has one way to be read, so that a long row of numbers
 * that ends in no "plies" is given up at once and not tried in every split. */
export const IN_A_ROW = (words: string): string => String.raw`(?:(?:${NUM}(?!\d)(?:\s*${TURN.slice(0, -1)})?|${words})(?:\s*-(?!\d)\s*|\s*))`;
/** The part, under the names that are only a thing; and with "the" or "my" before it also under those that are something done to it too. */
const PART = String.raw`(?:coupon|plate|laminate|specimen|part|panel|component|lay-?up|test\s+(?:piece|article)|(?<=\b(?:the|this|that|my|our|your|whole|entire|same|a)\s+)(?:model|sample|strip|stack|design|dogbone|workpiece|sheet|piece|material|carbon(?:\s+fib(?:re|er))?))`;
/** The words of a condition: what follows one of these is read whole. */
const OPENS = String.raw`(?:if|when|whenever|once|while|whilst|after|until|till|unless|provided|as\s+(?:long|soon)\s+as)`;
const AUX = String.raw`(?:does|do|did|will|would|can|could|is|are|was|were|has|have|should|shall|may|might)`;
/** Where a condition ends: at a stop, or where the question itself begins. */
const ENDS = String.raw`(?=\s*(?:$|[?!,;:]|\.(?!\d)|(?<![a-z0-9])(?:(?:and|but|or|then)\s+)*(?:${AUX}(?:n['’]t)?\s|(?:what|which|where|why|how|by\s+(?:how|what)|or\s+not)\b)|(?<![a-z0-9])(?:and|but|or)\s+(?:${OPENS}|with|at|under|also)\s))`;
/** A multiple with nothing behind it, "twice", "half", "a third of", "50%". */
export const TIMES = String.raw`(?:${NUM}\s*(?:%|per\s?cent\b|times\b|[x×](?![a-z]))|\b(?:twice|double|half|triple|thrice)\b|${SHARE_WORDS_SOURCE})`;
/** A multiple that counts something else than the load: the part or what it is made of ("half the plies", "twice as much resin"), or another
 * multiple ("three times half the load"). It is no level of the load, and the case is another one. `things` is what the page calls its part, `place` what a share of is a place on it. */
export const countsElse = (things: string, place = "(?!)"): string => String.raw`${TIMES}(?:\s*(?:more|less|extra|higher|lower)\b)?(?:\s*-?\s*(?:(?:of|the|its|an?|my|our|your|each|every|all|this|that|these|those|as|many|much|more|fewer|less|extra)\s+)*(?:(?:${things})(?![a-z])(?!\s+(?:${LOADS}|limit|ultimate)\b)|${TIMES}(?![a-z])(?![\s-]*${place}))|\s+(?:of|the|its|an?|my|our|your|each|every|all|these|those)\b(?!\s+(?:(?:of|the|its|an?|this|that|my|our|total|applied|given|set|stated|solved|present|current|same|full|whole|entire|entered|chosen|actual|static|tensile|axial|limit|proof|ultimate|test|design)\s+)*(?:${LOADS}|pressure|tension|compression|shear|bending|limit|ultimate|proof|this|that|it|${place})\b))`;
const THINGS = String.raw`${LAYERS}|${PART}|model|sample|strip|stack|design|dogbone|workpiece|sheet|piece|materials?|carbon|glass|matrix|resin|epoxy|fib(?:re|er)s?|holes?|tabs?|grips?|width|length|thickness|size|span`;
/** A multiple of the load, as `levelInFigures` leaves it, with the load it is of. */
const MULTIPLE = String.raw`(?:${TIMES}|${NUM}(?=\s+(?:of\s+)?(?:(?:the|this|that|its)\s+)?(?:applied\s+)?load\b))(?:\s*(?:more|less|extra|higher|lower)\b)?(?:\s*(?:of\s+)?(?:(?:the|this|that|its)\s+)?(?:(?:applied|same|present|current|solved)\s+)?(?:${LOADS}|pressure|tension)\b|\s*(?:as\s+(?:much|high)(?:\s+as\s+(?:now|this|that))?|this\s+one|that|this|it)\b)?`;
const TURNED = String.raw`(?:(?<=\b${LOADS}\s+(?:(?:is|are|was|were|be|gets?|got|being)\s+)?)(?:doubled|tripled|halved|doubles|triples|halves)|(?:doubl|tripl|halv)(?:e|ed|ing)(?=\s+(?:the|this|that|its|my)\s+(?:applied\s+)?(?:${LOADS})\b))\b`;
/** A word of change said of the load, right before the level it is changed to or by. */
const RAISED = String.raw`\b(?:rais(?:e|ed)|increas(?:e|es|ed)|reduc(?:e|es|ed)|lower(?:ed)?|goes|go|went|gets?|rises|taken|brought|drops|dropped|falls|scaled?|multipl(?:y|ied)|set)\b\s*(?:(?:it|(?:the|this|that)\s+${LOADS})\b\s*)?(?:(?:up|down)\b\s*)?(?:(?:to|by|from)\b)?(?=\s*(?:${READ}|\d|twice\b|half\b|double\b))`;

/** A word that names another case though the words around it are plain: a crack or a break the part has, the load it breaks at, a load put
 * on one ply. These are looked for first. */
const NEVER = [
  // a multiple of something that is no load, or two of them on one load
  countsElse(THINGS),
  String.raw`${TIMES}\s+(?:(?:of|the|this|that|its|applied|present|current|same)\s+)*${LOADS}\s*,?\s*(?:(?:and|then|is|but)\s+)*(?:doubled|tripled|halved|doubling|halving)\b`,
  // a load at the hole, or a hole that is loaded: a pin's
  String.raw`(?:${LOADS}|${READ})\s+(?:(?:is|it|applied|put|on)\s+)*(?:at|near|around|through|by|in|on|into|from)\s+(?:(?:the|its|an?|edge|of|${NUM}\s*(?:mm|cm|in))\s+)*hole\b`,
  String.raw`holes?\s+(?:at|with|under|by|and)\s[^.?!;]*?\b(?:on|in|to|through|into)\s+(?:it|(?:the|its)\s+hole)\b`,
  String.raw`holes?\s+(?:(?:is|are|was|were|being|gets?|itself)\s+)*(?:(?:load|pull|push|stretch|compress|shear|press)(?:e?d|ing)\b|bent\b|(?:in|under)\s+(?:tension|compression|shear|bending|pressure)\b)`,
  String.raw`(?:an?|the|with|after|one|its|this|that)\s+(?:crack|break|fail)\b`,
  String.raw`(?:at|under|with|to|by|near|until)\s+(?:(?:the|its|a|this)\s+)?(?:failure|breaking|break)\s+(?:load|force|pull|point)\b`,
  String.raw`(?:at|after|until|past|to|with|under)\s+(?:the\s+)?first[\s-]*ply\b`,
  // a load on one ply, in another place, or one the page is not told
  String.raw`(?:load|force|pull)(?:ed|ing|s)?\s+(?:(?:is|it|applied|put|taken)\s+)*(?:in|on|by|to|at|into)?\s*(?:(?:the|an?|one|each|any|only)\s+)*(?:(?:[-+±]?\d+\s*${TURN}|top|bottom|outer|inner|middle|first)\s*-?\s*)?${LAYERS}\b`,
  String.raw`(?:(?:load|force|pull|stretch|appl)\w*\s+(?:(?:it|this|is|applied|on)\s+)*|${READ}\s*)(?:here|there|twice|thrice|once|enough|good|strong|close|near)\b(?!\s+(?:the|as|is)\b)`, String.raw`the\s+right\b`,
  String.raw`(?:worst|first|last|weakest|critical|strong|good|fine|safe|enough)\s+(?:load|force|pull)\b`,
  // the part after something in it has gone, or loaded before; not loaded; the part as something else, or beside another
  String.raw`(?:holds?|survives?|safe|ok|okay|fine|enough)\s+(?:if|when|once|after|while|with)\b(?:(?!\bor\b)[^,.?;])*?\b(?:fail\w*|br(?:ea|o)k\w*|crack\w*)`,
  String.raw`(?:load|force|pull|point)\s+(?:it|(?:that|where|which|when|at\s+which)(?:\s+(?!or\b|and\b|${AUX}\b)\S+){0,3}?)\s+(?:fail\w*|br(?:ea|o)k\w*|crack\w*)`, String.raw`(?:i|we|you)\s+hold\b`,
  // a load that stays on is one held over time
  String.raw`(?:stays?|staying|remains?|remaining|kept|keeps?|left|leave)\s+(?:(?:it|(?:the|this)\s+${LOADS})\s+)?(?:on|there|applied|loaded|pulled|put|in\s+place)\b`, String.raw`(?:while|whilst|as\s+long\s+as)\s+(?:(?:the|this|that|my)\s+)?${LOADS}\s+(?:is|stays?|remains?)\s*(?:on|there|applied)?(?=\s*(?:[?.!,;]|$))`,
  String.raw`before(?=\s*(?:[?.!,;]|$))`, String.raw`(?:i|we|you|it|load|pull|force)\s+[a-z]+n['’]t\b`,
  String.raw`an?\s+pressure\b(?!\s+of\s+(?:${READ}|\d))`,
  // a break that is there already, told before the question
  String.raw`(?<=(?:^|[.!;,:]|\b(?:and|but|as|since|because|though|although|that|say|suppose))\s*)(?:(?:the|a|an|one|two|three|some|my|our|this|that|its|first|all|top|bottom|outer|inner|middle|coupon['’]s)\s+)*(?:[-+±]?\d+\s*${TURN}\s*-?\s*)?(?:${PART}|${LAYERS}(?:\s+\d+)?|it|matrix|fib(?:re|er)s?)(?:['’]s)?\s+(?:(?:has|have|had|is|are|was|were|already|just|been|now|then|got)\s+)*(?:failed|broken|broke|cracked|split)\b(?!\s*\?)`,
  // plies as something the part has or does not, or a load on them; what is put on it, or beside it
  String.raw`(?:with|on|by|under|to|from|without|using)\s+(?:(?:only|just|all|both|each|any|every|the|an?|one|its|of|no|more|fewer)\s+)*${IN_A_ROW("top|bottom|outer|inner|middle|first|last")}*${LAYERS}\b(?!\s+(?:fail|break|crack))`, String.raw`${LAYERS}\s+(?:first|last|only)\b(?=\s*(?:[?.!,;]|$|and\b))(?<=\bwith\b[^,.?;]*)`,
  String.raw`(?:with|on|by|under|to|for)\s+(?:some|any|every)thing\b`, String.raw`and\s+(?:(?:will|would|does|can)\s+it\s+)?last\b`, String.raw`(?:${LOADS}|${READ})\s+and\s+(?:(?:the|that|this|an?|another|one)\s+)*(?:${LOADS}|${READ})(?!\s*(?:apart|times))\b`,
  String.raw`in\s+(?:any|every|all|another|(?:a|some)\s+(?:other|different))\s+(?:other\s+)?(?:ways?|modes?|respects?)\b`, String.raw`(?:any|every|all|other|another)\s+(?:other\s+)?(?:failure\s+)?(?:modes?|ways?|failures)\b`,
  String.raw`as\s+(?:an?|part)\b`, String.raw`(?:holds?|survives?|fails?|breaks?|safe|ok|okay|fine|enough)\s+(?:where|how|whichever|whatever|wherever|however)\b(?!\s+(?:much|close|far|near|soon|many|${AUX})\b)`, String.raw`(?:with|by|and|in|into|through|under|to)\s+(?:an?|the|my|its|another)\s+(?!lay-?up|stack)${PART}\b(?!\s*[,;])`, String.raw`(?:hold|carr|support|bear|tak)[a-z]*\s+(?:the|an?|my|this)\s+${PART}\b`,
];

/** Asking, politeness and the words that join, on every page that reads a question so. */
export const ASKING = [
  String.raw`(?:yes\s+or\s+no|or\s+not|or\s+no|at\s+all|of\s+course|thank\s+you|right\s+now)\b`,
  String.raw`(?:please|thanks?|hi|hello|hey|ok|okay|yes|no(?=\s*[,?.!])|sorry|really|actually|basically|overall|so|then|also|too|now|still|here|just|only|well|quick|right(?=\s*(?:[?.!,]|$)))\b`,
  String.raw`(?:(?:tell|show|give|let|remind)\s+(?:me|us)|(?:want|need|like)\s+to\s+(?:know|see|check|ask|be\s+sure)|(?:do\s+you|i)\s+(?:think|believe)|(?:is|are|was)\s+there|to\s+(?:fly|use)|good\s+to\s+go|sign(?:ed)?\s+(?:it\s+)?off|airworth\w*|certif\w*)\b`,
  String.raw`(?:check(?:ed)?|verify|confirm|know|see|tell|says?|wonder(?:ing)?|judge|assess|evaluate|find\s+out|mean|if|whether|unsafe|question|sure|certain|expect(?:ed)?|likely|worr(?:y|ied)|concerned|trust|(?:in\s+(?:your|my)\s+)?opinion|(?:(?:any|a|the|no)\s+)?(?:risk|chance|danger)(?:\s+(?:of|that))?)\b`,
  String.raw`(?:what|which|where|when|why|how|who|that)\b(?:['’]s\b)?`, String.raw`(?:worst|weakest|first|last)\b`,
  String.raw`(?:does|do|did|is|are|was|were|be|being|been|am|will|would|can|could|should|shall|may|might|has|have|had|going\s+to|able\s+to)(?:n['’]t)?\b`,
  String.raw`(?:i|we|you|it|its|this|these|the|an?|my|our|your|of|and|or|but|as)\b(?:['’](?:s|m|ll|re|d|ve)\b)?`,
  String.raw`to\s+(?:sign\s+(?:it\s+)?off|go(?=\s*(?:[?.!,]|$))|proceed|say|use|fly|assume)\b`, String.raw`about\s+to(?=\s+(?:fail|break|crack)\b)`, String.raw`to(?=\s+(?:apply|put|hold|fail|break|crack|carry|take|survive|pass|be|have|bear|withstand|support|load|pull|stretch|push)\b)`,
];

/** `verdict` says the question asks yes or no; one of which ply fails first, or of the margin, may speak of the load it fails at. */
function known(way: Way, level: boolean, multiple: boolean, held: boolean, verdict: boolean): Phrases {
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
  const load = String.raw`(?:(?:total|applied|given|set|stated|solved|present|current|same|full|whole|entered|chosen|actual|static|quasi-static|${adjective}|${own}${along ? "|axial" : ""}${several ? "|all|both|these|the" : ""}${level ? "|limit|proof|ultimate" : ""})\s+)*(?:${nouns})\b`;
  const set = String.raw`(?:\s+(?:(?:that|which|as)\s+)?(?:i|we|you)(?:['’]ve)?\s+(?:(?:have|had|just)\s+)*(?:set|gave|given|entered|applied|apply|typed|chose|asked(?:\s+for)?|put\s+in|used|solved(?:\s+(?:it\s+)?(?:with|at|for))?|stated|defined|specified|put)\b(?:\s+(?:you|it|here|in|on\s+it|to\s+it)\b)*)?(?:\s+(?:it|that\s+it)\s+(?:has|is\s+at|(?:is|was)\s+solved\s+(?:at|with|for|under))\b(?:\s+now\b)?)?`;
  // a level as it is written in a condition, and what may stand behind the pull there
  const some = String.raw`(?:(?:about|around|only|just|exactly|roughly|nearly|almost|at\s+least|at\s+most|the|this|that|these|those|my|our|an?|its|total)\s+)*`, factor = String.raw`(?:(?:an?|the)\s+)?(?:(?:safety|design)\s+factor|factor\s+of\s+safety|factor|fos|sf)(?:\s+(?:of|is|=|at\s+least))*\s*${NUM}`;
  const levels = [...([String.raw`${some}(?:${load}\s+of\s+)?${some}(?:${READ})+(?:\s*(?:of\s+)?${some}(?:${adjective}\s+)?(?:${nouns})\b)?`]), ...(multiple ? [String.raw`${some}(?:${load}\s+of\s+)?${MULTIPLE}`] : [])].join("|") || "(?!)";
  const rule = String.raw`(?:the\s+)?(?:tsai[\s-]*(?:wu|hill)|hashin|puck|hoffman|larc\w*|max(?:imum)?[\s-]*(?:stress|strain))(?:\s+(?:failure\s+)?(?:criteri(?:on|a)|rule|theory))?`;
  const it = String.raw`(?:it|this|that|(?:(?:the|this|that|my|our)\s+)?${PART})\b`, who = String.raw`(?:i|we|you|one)\b(?:['’](?:m|re|ll|d|ve)\b)?(?:\s+(?:am|are|will|would|(?:want|need|have|were)\s+to|can|could|just|only)\b)*`, be = String.raw`(?:is|are|was|were|gets?|being|be|['’]s)`;
  // the hole the result has is the case solved, said plainly and with nothing more told of it; so is having none where it has none. A load at the
  // hole, or a hole that is loaded, is a pin's
  const asks = String.raw`(?:(?:and|or|but|so|then)\s+)?(?:${AUX}|what|which|where|how|why)\b`, solvedHole = String.raw`(?:open\s+)?hole(?:(?:['’]s)?\s+edge)?`;
  const plainly = String.raw`(?=\s*(?:$|[?.!,;:]+\s*(?:$|${asks}|by\s+how\b)|${asks}|first\b|(?:at|with|to)\s+(?:(?:about|only|just|the|an?|its|total|applied|same|full|solved)\s+)*(?:${READ}|[-+]?\d|${LOADS}\b|(?:twice|double|half|triple|thrice)\b|\w+[\s-]+(?:thirds?|quarters?|times)\b)))`;
  const holes = way.hole === true ? [String.raw`with\s+(?:the|its|this|an?)\s+(?:open\s+)?hole(?:\s+in\s+(?:it|(?:the|its)\s+(?:middle|cent(?:re|er))|(?:the|this|my|our)\s+${PART}))?${plainly}`,
    String.raw`(?<=\b(?:fail|break|crack|hold|failure|strong|enough|safe|ok|okay|fine|good|margin|first|positive)(?:s|ed|ing)?\s+)(?:right\s+)?(?:at|near|around|beside|next\s+to|close\s+to|from|because\s+of)\s+(?:the\s+edge\s+of\s+)?(?:the|its)\s+${solvedHole}${plainly}`,
    String.raw`(?<=(?:^|[.?!])\s*)(?:at|near|around|beside)\s+(?:the\s+edge\s+of\s+)?the\s+${solvedHole}\s*(?=,?\s*${AUX}\b)`, String.raw`with\s+(?:the|its|this|an?)\s+(?:open\s+)?hole\s+of\s+${NUM}\s*(?:mm|cm|in(?:ch(?:es)?)?)${plainly}`, String.raw`the\s+hole\s+is\s+open(?=\s*(?:[.?!]|$))`]
    : way.hole === false ? [String.raw`(?:(?:with|has|having)\s+no|without\s+(?:an?|any|the))\s+holes?(?:\s+in\s+it)?\b`] : [];
  const how = String.raw`(?:\s*(?:${[direction, String.raw`(?:(?:by|to|at|with|under|until|for)\s+)?(?:up\s+to\s+)?(?:${levels})`, String.raw`in\s+the\s+(?:test(?:\s+machine)?|machine)\b`, String.raw`(?:to|at)\s+this\s+level\b`, String.raw`(?:by|with|under|according\s+to|using)\s+${rule}\b`, ...(held ? [String.raw`(?:with|at|to|by)\s+${factor}`] : []), ...(verdict ? [] : [String.raw`to\s+(?:failure|breaking)\b`]), String.raw`(?:by|to|at|with|up\s+to|under)\s+${some}(?:${load})${set}`, String.raw`(?:on|to)\s+${it}`, String.raw`(?:in|under)\s+${kind}\b`,
    ...(along ? [String.raw`(?:(?:by|in|with|at|on|from)\s+)(?:both\s+)?(?:the\s+|its\s+)?(?:ends|grips|tabs)\b`, String.raw`(?:lengthwise|lengthways|axially)\b`, String.raw`along\s+(?:its|the)\s+(?:length|axis)\b`, String.raw`in\s+the\s+0\s*${TURN}\s*-?\s*direction\b`] : []), ...(has("a pressure") ? [String.raw`on\s+(?:its|the)\s+face\b`] : []),
    String.raw`as\s+(?:it\s+is|solved|shown|drawn|given|stated|set(?:\s+up)?)\b`, String.raw`like\s+(?:this|that)\b`, String.raw`(?:this|that)\s+(?:hard|much|way)\b`, String.raw`now\b`].join("|")}))*`;
  const ends = along ? String.raw`(?:(?:both|the|its)\s+)+(?:ends|grips)\b` : "(?!)";
  const raise = String.raw`(?:rais(?:e|ed)|increas(?:e|es|ed)|reduc(?:e|es|ed)|lower(?:ed)?|drops?|scaled?|bring|take|taken|brought|goes|go|gets?|rises|grows|reach(?:es)?|is|was|were|becomes)`;
  const break_ = String.raw`(?:(?:(?:it|this|(?:(?:the|any|a)\s+)?(?:first\s+)?${LAYERS}|(?:the\s+)?${PART})\s+)?(?:fail(?:s|ing|ure)?|break(?:s|ing|age)?|crack(?:s|ing)?)|(?:(?:any|the|first(?:[\s-]*ply)?)\s+)+failure)\b`;
  const clause = [
    String.raw`before\s+(?:${break_}|${levels})`, String.raw`(?:until|till)\s+(?:${verdict ? "(?!)" : break_}|${levels})`, ...(verdict ? [] : [String.raw`(?:when|once|after|if)\s+${break_}`, String.raw`(?:when|once|if)\s+(?:it\s+)?(?:reach\w*|gets?)\s+(?:${levels}|${NUM}\s*(?:mm|cm|in(?:ch(?:es)?)?)\b)`]),
    String.raw`(?:if|when|whenever|once|while|whilst|provided(?:\s+that)?|as\s+(?:long|soon)\s+as)\s+(?:${[
      String.raw`(?:so|not|possible|needed|any)\b`, ...(way.hole === false ? [String.raw`(?:there\s+is|${it}\s+has)\s+no\s+hole\b`] : []),
      ...(pulled && along ? [String.raw`(?:${ends}|(?:the|one|an?|its)\s+(?:(?:free|moving|top|loaded)\s+)?(?:end|grip))\s+(?:moves?|moved|travels?)\s+(?:(?:out|away|apart)\s+)?(?:by\s+)?(?:${levels})${how}`] : []),
      String.raw`${who}\s+(?:${acts}|(?:appl(?:y|ied|ying)|have\s+applied))\b(?:\s+(?:(?:on\s+)?${it}|${some}(?:${load})${set}|${ends}(?:\s+apart\b)?))?${how}`, String.raw`${ends}\s+(?:${be}\s+)?${acts}(?:\s+(?:${it}|apart))?${how}`, String.raw`${who}\s+(?:put|use|set|reach|go(?:\s+up)?|choose|give\s+it)\s+(?:to\s+)?(?:${levels}|${load})${how}`,
      String.raw`(?:${it}\s*)?(?:${be}\s*)*(?:fully\s+)?${acts}\b${how}`, String.raw`(?:${it}\s*)?(?:${be}\s*)*(?:(?:under|at)\s+${load}${set}|(?:in|under)\s+${kind}\b|(?:tested|solved|run|shown|drawn)\b|in\s+the\s+test\b)${how}`, String.raw`${who}\s+(?:test|run|solve)\w*(?:\s+${it})?${how}`,
String.raw`${some}(?:${load})${set}(?:\s+${direction})?(?:\s+${be}(?:\s+(?:applied|on|put\s+on|there))?|\s+(?:applied|on))(?:\s+(?:on|to)\s+${it})?${how}`,
      String.raw`${some}(?:${load})${set}(?:\s+${direction})?(?:\s*(?:${be}|${raise}|up|down)\b)+(?:\s*(?:(?:to|by|at)\s+)?(?:${levels})|\s+(?:${multiple ? "doubled|tripled|halved" : "(?!)"})\b)${how}`, ...(multiple ? [String.raw`${some}(?:${load})(?:\s+${direction})?\s+(?:doubles|triples|halves)\b`] : []),
      String.raw`${who}\s+${raise}\s+(?:it|${some}(?:${load}))(?:\s+(?:up|down))?\s+(?:(?:to|by)\s+)?(?:${levels})${how}`, ...(multiple ? [String.raw`${who}\s+(?:double|triple|halve)d?\s+${some}(?:${load})`] : []),
      String.raw`(?:${levels})(?:\s*(?:${be}|are)\b)?(?:\s+(?:applied|put|on|used|reached|needed|required))*${how}`,
      ...(held ? [String.raw`(?:${who}\s+(?:use|want|need|apply|take|add|have)\s+|(?:the\s+)?(?:customer|client|standard|specification|spec|rule)\s+(?:asks\s+for|wants|needs|requires|says)\s+)?${factor}(?:\s+(?:is|are)\s+(?:required|needed|wanted))?(?:\s+on\s+${some}(?:${load}))?`] : []),
      ...(level ? [String.raw`(?:the\s+)?(?:customer|client|standard|specification|spec|rule)\s+(?:asks\s+for|wants|needs|requires|says)\s+(?:${levels})`] : []),
    ].join("|")})`,
  ].map((form) => `(?:${form})`).join("|");
  return { clause, runsOn: !verdict, phrases: [
    ...holes,
    // the load: one that was read, a multiple, the one solved, and who set it
    ...(level ? [RAISED, String.raw`(?:${READ})+(?:\s*(?:of\s+)?(?:(?:the|total|applied|${adjective})\s+)*(?:${nouns})\b)?`,
      String.raw`(?:from|between|up\s+to|by|before|until|for|about|around|only|just|exactly|roughly|nearly|almost|at\s+least|at\s+most|total\s+of|given|put|need(?:ed|s)?|want(?:ed)?|requir(?:e|ed|es))(?=\s+(?:(?:an?|the|about|only|total)\s+)*(?:(?:${load}|total)\s+of\s+(?:about\s+)?)?(?:${READ}|\d|twice\b|half\b|double\b))`] : []),
    ...(multiple ? [`${MULTIPLE}${set}`, TURNED, String.raw`(?:to|at|from|between|with)(?=\s+${NUM}\s*(?:(?:to|and|or|-|–)\s*${NUM}\s*)?(?:times|x|×|%))`, String.raw`${NUM}(?=\s*(?:to|and|or|-|–)\s*${NUM}\s*(?:times|x|×|%))`] : []),
    ...(level ? [String.raw`(?:the\s+)?(?:customer|client|standard|specification|spec|rule)\b(?=\s+(?:asks|wants|needs|requires|says)\b)`, String.raw`asks?\s+for\b`, String.raw`is\s+(?:required|needed|wanted)\b`] : []),
    ...(held ? [String.raw`(?:use|using|add|apply|take)(?=\s+(?:an?\s+)?(?:safety|factor|fos|sf)\b)`, String.raw`on\s+(?:the\s+|its\s+)?(?:applied\s+)?load\b`, String.raw`(?:(?:an?|the)\s+)?(?:(?:safety|design)\s+factor|factor\s+of\s+safety|fos|sf)(?:\s+(?:of|is|=|at\s+least))*(?:\s*${NUM})?`, String.raw`${NUM}\s+(?:safety\s+factor|factor\s+of\s+safety|fos)\b`, String.raw`(?:above|over|below|under|(?:more|greater|higher|less|lower)\s+than)\s+${NUM}\b`, String.raw`(?:need(?:ed|s)?|want(?:ed)?|requir(?:e|ed|es))\b`, String.raw`(?:meets?|met|ha(?:s|ve)|reach(?:es)?|achieves?|at\s+least)\b`] : []),
    String.raw`(?:for\s+(?:(?:the|this|that|an?)\s+)?|given\s+(?:the|this|that)\s+)?(?:${load})${set}(?:\s+(?:is|was)\s+(?:applied|on|put\s+on(?:\s+it)?)\b|\s+on(?=\s*(?:[?.!,;]|$)))?`,
    String.raw`(?:with|under|at|to|by|for|up\s+to|on)(?=\s+${some}(?:(?:${load})|(?:${levels})|${factor}|margins?\b|${NUM}\s*(?:mm|cm|in(?:ch(?:es)?)?)\b))`,
    String.raw`to\s+go(?:\s+up)?(?=\s+to\s+${some}(?:${levels}))`, String.raw`(?:to|at)\s+this\s+level\b`, String.raw`(?:on|to)\s+(?:it|this|(?:the|this|my|our)\s+${PART})\b(?<=(?:${LOADS}|${READ}|appl(?:y|ied)|put(?:\s+on)?|pull(?:ed|ing)?|act(?:s|ing)?|on)\s+(?:on|to)\s+(?:it|this|\w+\s+[\w\s-]+))`, String.raw`for\s+(?:this|that|it|me|us)(?=\s*(?:[?.!,;]|$))`, String.raw`too\s+much(?:\s+for\s+(?:it|this))?\b`,
    // the pull, as it was solved
    String.raw`(?:(?:is|are|was|were|being|be|get|gets)\s+)?(?:${acts}|appl(?:y|ied|ying))\b(?:\s+(?:(?:it|this|(?:the|this|my|our)\s+${PART})\b))?`,
    ...(along ? [String.raw`(?:(?:at|by|on|from)\s+)?both\s+(?:its\s+|the\s+)?(?:ends|grips|tabs)\b`, String.raw`(?:at|by)\s+(?:the|its)\s+(?:ends|grips)\b(?!\s+of\b)`, String.raw`(?:by|in|with|at)\s+(?:the\s+|its\s+|these\s+)?(?:coupled\s+)?(?:grips|tabs)(?:\s+on)?\b`,
      String.raw`(?:lengthwise|lengthways|axially)\b`, String.raw`along\s+(?:its|the)\s+(?:length|axis)\b`, String.raw`in\s+the\s+0\s*(?:°|º|deg(?:ree)?s?\b)?\s*-?\s*direction\b`] : []),
    ...(axis ? [direction, String.raw`(?:with\s+)?no\s+(?:load|pull|push|force)\s+(?:along|in)\s+(?:the\s+)?(?!${axis})[xyz]\b(?:[\s-]+direction\b)?`] : []), ...(has("a pressure") ? [String.raw`on\s+(?:its|the)\s+face\b`] : []),
    String.raw`(?:in|under|of|for)\s+${kind}\b`,
    // the way it fails, which `otherLoading` tells from the way it is loaded: "does it fail in tension or shear?"
    String.raw`(?:fail|break)s?\s+in\s+(?:either\s+)?(?:tension|compression|shear)(?:(?:\s*,)?\s*(?:(?:or|and)\s+)?(?:in\s+)?(?:tension|compression|shear))*\b`,
    // the ways of failing a ply is checked for, in its fibres and in its matrix
    String.raw`(?:(?:in|by|from|through|of|due\s+to|against|a|an|the|is|it|happen)\s+)*(?:(?:in-plane|intralaminar|longitudinal|transverse|matrix|resin|fib(?:re|er))[\s-]+)+(?:tension|compression|shear(?:ing)?|crack(?:s|ing)?|failures?|breakage|rupture|fracture|splitting|dominated|controlled)(?:\s+failure)?\b`, String.raw`(?:by\s+shear(?:ing)?|(?:(?:in|by|an?|the)\s+)*(?:shear|compressi(?:on|ve)|tensi(?:on|le)|net[\s-]section)\s+failure|(?:(?:type|kind|sort|mode)\s+of\s+failure))\b`,
    String.raw`(?:in|along|across)\s+(?:the\s+)?(?:(?:fib(?:re|er)|matrix|transverse|longitudinal)\s+direction|fib(?:re|er)s?)\b(?<=\b(?:fail|break|crack|tear)(?:s|ed|ing)?\s+(?:in|along|across)\s+[\w\s]+)`,
    String.raw`(?:near|close(?:st)?\s+to|far\s+from|from|against|to|about|by|below|above)\s+(?:(?:the|any|a|first(?:[\s-]*ply)?)\s+)*(?:failure|failing|breaking|breakage|cracking|cracks)(?:\s+(?:load|strength))?\b`,
    // why it would, in the words of a strength check: the load, the stress, the strength, the part's own thickness and layup
    String.raw`(?:due\s+to|because\s+of|because|from|against)\s+(?:(?:the|its|a|an|this|too)\s+)*(?:(?:high|excess(?:ive)?|large|low|insufficient|poor|bad|transverse|longitudinal|applied|much|little|small)\s+)*(?:stress(?:es)?|strains?|strength|thickness|lay-?up|material|design|stacking(?:\s+(?:order|sequence))?|load|pull|overload|${kind}|(?:[-+±]?\d+\s*${TURN}\s*-?\s*)?${LAYERS})\b`, String.raw`(?:because\s+it\s+is|from\s+being)\s+too\s+(?:thin|weak)\b`, String.raw`too\s+(?:thin|weak)\b`, String.raw`(?:thick|good|big|large|wide)\s+enough\b`,
    String.raw`by\s+(?:(?:an?|the)\s+)?(?:(?:good|wide|small|comfortable|healthy|large|big|narrow|thin|whole|little|long)\s+)*(?:margin|amount|lot|bit|hair|whisker|much|far)\b`,
    // where along it, said of the failure and not of the load
    String.raw`(?:in|at|across|near)\s+(?:the\s+)?(?:middle|cent(?:re|er)|gauge(?:\s+(?:section|length))?|(?:test|reduced|net|narrow(?:est)?|smallest|necked)\s+(?:section|part)|waist)\b(?<=\b(?:fail|break|crack|hold|failure)(?:s|ed|ing)?\s+(?:in|at|across|near)\s+[\w\s]+)`,
    String.raw`(?:in\s+)?(?:(?<=\bthe\s+)|the\s+)(?:zeros|ones|nineties|\d{1,2}s)\b`, String.raw`in\s+(?:the|this|my|our)\s+${PART}\b(?<=\b(?:fail|break|crack|first)s?\s+in\s+[\w\s-]+)`, String.raw`any\s+of(?=\s+the\s+${LAYERS})`, String.raw`(?:an?\s+)?(?:safe|good|strong)\s+(?:design|lay-?up|laminate)\b`, String.raw`for\s+sure\b`, String.raw`governed\s+by\b`, String.raw`any\s+(?:(?:early|premature|fib(?:re|er)|matrix|first-ply)\s+)+failures?\b`,
    String.raw`(?<=\b(?:does|do|did|will|is|has)\s+)anything(?=\s+(?:fail|break|crack|go(?:es|ing)?\s+wrong)\w*)`,
    String.raw`(?:(?:in|of|by)\s+)?(?:the\s+)?(?:matrix|resin|fib(?:re|er)s?)\b(?!\s+(?:pull|interface|let|come|slide))`,
    // the part as it stands: `otherCase` has compared every size, layup and material with the result's own
    String.raw`(?:with\s+)?${NUM}\s*-?\s*(?:mm|cm|in(?:ch(?:es)?)?)\s*-?\s*(?:wide|long|thick|tabs?|width|length|thickness|hole|span)\b`, String.raw`(?:with\s+)?(?:an?\s+|the\s+)?(?:width|length|thickness|span)\s+(?:of|is)\s+${NUM}\s*(?:mm|cm|in(?:ch(?:es)?)?)\b`,
    String.raw`\[[^\]]*\]\s*\d*s?`, String.raw`(?:im|as|t)\d+[a-z]*(?:\s*\/\s*\d+(?:-\d+)?)?\b`,
    String.raw`(?:(?:the|this|that|my|our|your|an?)\s+)?${PART}\b${set}`, String.raw`(?:with|at|for|in|of)\s+(?:this|these)\s+(?:width|length|size|sizes|thickness|material|design|lay-?up|set-?up|configuration|condition|scenario|situation|(?:load\s+)?case)\b(?!\s+(?:halved|doubled|tripled))`, String.raw`with\s+(?:(?:this|the)\s+(?:lay-?up|stack|material)|these\s+(?:plies|layers))\b${set}`, String.raw`(?:with|for|in|of)\s+the\s+(?:current|present|same)\s+(?:lay-?up|set-?up|configuration|size|sizes|material|design)\b`,
    String.raw`(?:in|for|of)\s+(?:(?:this|our)\s+case\b|the\s+case(?=\s+(?:i|we|you)\s))${set}`, String.raw`if\s+(?:so|not)\b`, String.raw`(?:anywhere|everywhere|throughout)\b`,
    String.raw`as\s+(?:it\s+(?:is|stands)|is|(?:it\s+is\s+|i\s+|we\s+|you\s+)?(?:shown|drawn|solved|set(?:\s+(?:it\s+)?up|\s+it)?|given|stated|modell?ed|entered))\b`, String.raw`like\s+(?:this|that)\b`, String.raw`(?:the|this)\s+way(?=\s+(?:it|this|i)\s+(?:is|was|have|am)\b)`, String.raw`(?:this|that)\s+hard\b`, String.raw`fully(?=\s+loaded\b)`, String.raw`in\s+place\b`,
    // a ply, or which one
    String.raw`(?:(?:in|for|of|at)\s+)?(?:(?:the|each|every|any|all|which|what|both)\s+)*(?:(?:weakest|worst|first|second|third|fourth|fifth|sixth|seventh|eighth|\d+(?:st|nd|rd|th)|critical|governing|top|bottom|outer(?:most)?|inner(?:most)?|middle|central|zero|ninety|forty-five|off-axis|angle|cross|axial)\s+)*(?:[-+−±]?\d+(?!\d)(?:\s*(?:°|º|deg(?:ree)?s?\b))?(?:\s*(?:,|and|or|\/)\s*(?=[-+−±]?\d)|\s*-(?!\d)\s*|\s*))*${LAYERS}\b(?:\s*(?:no\.?|number|#)?\s*\d+\b)?(?:\s*(?:,|and|or)\s*(?:ply\s+)?\d+\b)*`,
    String.raw`any\s+(?:margin|reserve|failure)\b`,
    // the rule it is judged by, and where the answer comes from
    String.raw`(?:(?:according\s+to|by|with|using|under|for|per|in|on)\s+)?(?:the\s+)?(?:azzi[\s-]*)?(?:tsai[\s-]*(?:wu|hill)|hashin(?:[\s-]*rotem)?|puck|hoffman|larc\w*|max(?:imum)?[\s-]*(?:stress|strain))(?:['’]s)?(?:\s+(?:failure\s+)?(?:criteri(?:on|a)|rule|theory))?\b`, String.raw`(?:(?:by|in|with|under)\s+)?(?:(?:all|both|any|every|the|this|your)\s+)*(?:(?:quadratic|interactive|non-interactive|failure|chosen)\s+)*criteri(?:on|a)\b`,
    String.raw`(?:(?:according\s+to|based\s+on|judging\s+by|by|from|in)\s+)(?:(?:the|this|these|that|your|my|our|its)\s+)?(?:results?|run|analysis|simulation|model|solve|solution|fea|numbers|criteri(?:on|a)|setup|calculation|page|answer)\b`, String.raw`(?:(?:given|looking\s+at)\s+)?(?:(?:with|in|by|from)\s+)?(?:the|these|this|your|my)\s+(?:(?:latest|last|fine|converged|current)\s+)?(?:results?|run|analysis|simulation|solution|fea|mesh|numbers|calculation)\b`, String.raw`(?:shows?|predicts?|finds?)\b`,
    ...(pulled && along ? [String.raw`(?:(?:in|during|at|for|under|through)\s+)?(?:the|an?|this)\s+(?:(?:tensile|tension|pull|coupon|static)\s+)*test(?:ing)?(?:\s+machine)?\b`, String.raw`(?:survives?|for|in|during)\s+testing\b`] : []),
    String.raw`(?:pass(?:es)?|survives?)\s+(?:the|this|its)\s+(?:test|pull)\b`, String.raw`at\s+the\s+end\s+of\s+the\s+(?:pull|load|run|test)\b`, String.raw`(?:at|near)\s+the\s+(?:middle|cent(?:re|er))(?=\s*(?:[?.!,;]|$))(?<=\b(?:holds?|fails?|breaks?|safe|ok|okay|fine|enough)\s+(?:at|near)\s+the\s+\w+)`, String.raw`in\s+(?:the\s+end|total|short)\b`,
    // the verdict
    String.raw`(?:hold(?:s|ing)?|survives?|surviv(?:ed|ing)|fail(?:s|ed|ing)?|break(?:s|ing)?|pass(?:es)?|safe(?:ly)?|ok(?:ay)?|fine|good|adequate|acceptable|strong|enough|all\s*right|alright|sufficient|overloaded|overstressed|carr(?:y|ies|ying)|tak(?:e|es|ing)|bears?|withstands?|handles?|resists?|copes?\s+with|supports?|endures?)\b(?:\s+(?:up|out)(?!\s+(?:of|to|over)\b)\b)?`,
    String.raw`stands?\s+(?:up\s+to\s+)?(?=${READ}|(?:the|this|that)\s+(?:applied\s+)?(?:load|pull|force)\b)`, String.raw`(?:make\s+it|give(?:s)?\s+(?:way|out)|go(?:es)?\s+first)\b`,
    String.raw`(?:(?:does|do|did|will|would|can|could)\s+(?:it|this|that)|it|pl(?:y|ies))\s+cracks?\b`, String.raw`(?:first[\s-]*ply\s+)failure\b`, String.raw`(?:before|without|no|any)\s+(?:(?:any|a|the|first)\s+)*(?:${LAYERS}\s+)?(?:failure|failing|breaking|cracking)\b`, String.raw`already\s+(?:failed|broken|cracked)\b`, String.raw`failure\s+(?:mode|index|criteri(?:on|a))\b`,
    // the margin, and how near it is
    String.raw`(?:(?:any|the|what|which|a|its|positive|negative|enough|some)\s+)*margins?(?:\s+(?:of\s+safety|to\s+failure|(?:is\s+)?left|of))?(?:\s+(?:is|be|stays?)\s+(?:still\s+)?(?:positive|negative|above\s+zero))?\b`, String.raw`(?:left|positive|negative|big|small|low|(?:above|below|over|under)\s+(?:zero|one|0|1)(?![.,]?\d))(?<=\b(?:margins?|reserve|index|factor|ratio)\b[^.?!;]*)`, String.raw`(?:the\s+)?(?:lowest|smallest)\s+margin\b`, String.raw`on(?=\s+(?:ply|layer)\b)(?<=\bmargins?\s+on)`, String.raw`(?:reserve|safety|load)\s+(?:factor|ratio|margin)\b`, String.raw`factors?\s+of\s+safety\b`, String.raw`(?:margin|reserve|ratio|index|factor|criteri(?:on|a)|mode|governs?|governing|critical|decid(?:es|ing))\b`,
    String.raw`(?:how\s+)?(?:close|near|far)\s+(?:(?:is|are|was)\s+(?:it|this|(?:the|this)\s+(?:${PART}|${LOADS}))\s+)?(?:to|from)\s+(?:failure|failing|breaking)\b`, String.raw`(?:by\s+)?how\s+(?:much|far|close|near|soon|many)(?:\s+(?:more|harder|further|higher|extra|over|under))?\b`, String.raw`how\s+hard\b`, String.raw`(?:at|by|with|to|under)\s+what\b`,
    ...(verdict ? [] : [String.raw`(?:at|under|with)(?=\s*(?:[?.!,]|$|(?:with|if|when)\b))(?<=^[^.?!]*\b(?:what|which)\b[^.?!]*)`, String.raw`there\b`, String.raw`${NUM}\s*(?:mm|cm|in(?:ch(?:es)?)?)\b`, String.raw`(?:reach(?:es|ed)?|got|gets?|gives?|means?|for)\b`, String.raw`(?:the\s+)?[-+−±]?\d{1,2}(?:°|['’]?s\b)?(?!\s*[.,]?\d|\s*(?:%|mm\b|cm\b|in(?:ch(?:es)?)?\b|[kmg]?pa\b|k?n\b|lbf?\b|times\b|x\b))`, String.raw`(?:to|at|until|till|of|the|its|from|towards?|for|after)?\s*(?:failure|breakage)(?:\s+(?:load|force|point|stress|strain))?\b`, String.raw`(?:until|till)\b`, String.raw`(?:strength|stress(?:es)?|strains?|elements?|value|number|point|more|much|far|soon|early|earliest|order|location|place|largest|highest|lowest)\b`]),
    ...ASKING,
  ] };
}

const built = new Map<string, Reader>();
/** What a page knows: its phrases, read one after the other, and the conditions it reads whole. */
export type Reader = { phrase: RegExp; clause: RegExp };
/** The same, as patterns; `runsOn` lets a statement go on behind a condition with no stop ("once it reaches 1 mm it got 16 kN"). */
export type Phrases = { phrases: string[]; clause: string; runsOn?: boolean };
export const readerOfWords = ({ phrases, clause, runsOn = false }: Phrases): Reader => ({
  phrase: new RegExp(String.raw`(?:${phrases.map((words) => `(?:${words})`).join("|")})(?![\p{L}\p{N}])`, "iyu"), clause: new RegExp(String.raw`(?:${clause})(?![\p{L}\p{N}])(?:${ENDS}${runsOn ? String.raw`|(?=\s+it\s+(?:got|gets?|has|had|carries|carried|gives?|gave)\b)` : ""})`, "iyu") });
function reader(way: Way, level: boolean, multiple: boolean, held: boolean, verdict: boolean): Reader {
  const key = [way.kinds.join("+"), way.axis, way.sign, way.hole, level, multiple, held, verdict].join();
  let made = built.get(key);
  if (!made) built.set(key, made = readerOfWords(known(way, level, multiple, held, verdict)));
  return made;
}
/** "When does it fail?" asks, and "tell me if it holds" is no condition. */
const CONDITION = new RegExp(String.raw`(?<![\p{L}\p{N}'’-])(?<!\b(?:check|verify|confirm|know|see|says?|tell|me|us|sure|wonder(?:ing)?|judge|ask(?:ing)?|determine|decide|evaluate|find\s+out|question\s+is|risk|chance)\s+)(?:${OPENS}|before)\b(?!\s+${AUX}\b)`, "iyu");
const STOPS = new RegExp(String.raw`(?<![a-z0-9])(?:${NEVER.join("|")})`, "gi");

/** The words of a question of failure the page has not understood, as they stand in it; empty where nothing is left. `way` is how the
 * result was loaded; with no kinds the page does not say, and then a pull is no word it knows. */
export function leftUnread(message: string, way: Way, verdict = true): string[] {
  const typed = spelled(message), level = askedLevel(typed);
  // a multiple that cannot be read is asked for, with no verdict; "does it hold without the bending?" is the case solved where it bends nothing
  if (level.change) return [level.unread!];
  if (level.unread !== null || leavesOut(typed, way.kinds, true)) return [];
  const figures = unitsInFigures(levelInFigures(typed));
  let text = figures;
  for (const q of quantitiesIn(figures)) text = text.slice(0, q.at) + READ.repeat(q.end - q.at) + text.slice(q.end);
  const read = reader({ ...way, hole: /\bhole/i.test(typed) ? way.hole : null }, namesLevel(level), level.words !== null && (level.safety === null || level.times !== level.safety), level.safety !== null, verdict);
  return wordsLeft(text, read, verdict ? STOPS : null, figures);
}

/** The words of a text that a page's phrases do not take, joined where they stand together. A place `stopping` finds names another case though
 * its words are plain ones, and is never read over; a condition its grammar does not take is left over whole. `shown` is the text as it is told
 * back, as long as the one read. */
export function wordsLeft(text: string, { phrase, clause }: Reader, stopping: RegExp | null, shown = text): string[] {
  const left: { at: number; end: number }[] = [], leave = (at: number, end: number): void => {
    const last = left.at(-1);
    if (last && !/[a-z0-9.?!;:,]/i.test(text.slice(last.end, at))) last.end = end; else left.push({ at, end });
  };
  const stops = stopping ? [...text.matchAll(stopping)] : [], ends = new RegExp(ENDS, "iu");
  for (let at = 0; at < text.length;) {
    const stop = stops.find((m) => m.index === at);
    if (stop) { leave(at, at + stop[0].length); at += stop[0].length; continue; }
    CONDITION.lastIndex = clause.lastIndex = phrase.lastIndex = at;
    if (CONDITION.test(text)) {
      const whole = clause.exec(text)?.[0].length ?? 0;
      if (whole && !stops.some((m) => m.index >= at && m.index < at + whole)) { at += whole; continue; }
      const opened = /^\S+/.exec(text.slice(at))![0].length, end = at + opened + (ends.exec(text.slice(at + opened))?.index ?? text.length - at - opened);
      leave(at, end); at = end; continue;
    }
    const found = phrase.exec(text)?.[0].length ?? 0;
    const cut = stops.find((m) => m.index > at && m.index < at + found); // a word that names another case is never read over
    if (found) { at = cut ? cut.index : at + found; continue; }
    const word = /^(?:[\p{L}\p{N}%°]+(?:[.'’-][\p{L}\p{N}]+)*|¤+|[+>*])/u.exec(text.slice(at));
    if (word) leave(at, at + word[0].length);
    at += word?.[0].length ?? 1;
  }
  return left.map(({ at, end }) => shown.slice(at, end).replace(/\s+/g, " ").trim());
}
