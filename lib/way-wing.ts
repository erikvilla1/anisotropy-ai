/** Whether the wing's page understands the whole of a question of whether it holds, so that it may say yes or no (ADR-0099 amendment 20; the
 * coupon's and the plate's reading is `lib/way-pulled.ts`). The wing is worked under its own cases, and "in a storm", "with a hole", "when it
 * is loaded at 45 degrees" is none of them. This file lists what names no other case: the wing and the part asked of, its own loads, a load
 * level the page judges, the cases run, the strengths and the rule it is judged by, the margin. A word that is not on it is left over, and
 * beside one no yes and no no is said; a condition ("if the ribs are cut") is read whole. A word missing here costs a yes, never a wrong one.
 * Pure: it reads words. */
import { askedLevel, levelInFigures, namesLevel } from "./asked-level";
import { spelled } from "./spelled";
import { ASKING, countsElse, readerOfWords, TIMES, wordsLeft, type Phrases, type Reader } from "./way-pulled";

/** What the answer is about: the whole wing, its skins or its spar webs; whether it was found to hold, which is then so in every case run
 * and at every place, while one that fails is known to fail in one case, at one place, in one wall (`member`) alone; and whether the wing has
 * spar caps, which the skins' own check takes in. */
export type WingWay = { of: "wing" | "skin" | "web"; holds: boolean; member: string | null; caps: boolean };
/** One place that fails answers "does it hold everywhere?" and "does it fail anywhere?", never "does it fail everywhere?". */
const ASKS_FAILS = /\b(?:fail|br(?:ea|o)k|crack|buckl|give\s+(?:way|out))/i;

const NUM = String.raw`[-+−±]?\d+(?:[.,]\d+)*`, IT = String.raw`(?:(?:the|this|that|my|our|your|its|an?|both|all)\s+)*`, SPEED = String.raw`${NUM}\s*(?:m\/s|km\/h|kph|mph|kts?|knots?|ft\/s)`;
const LOAD = String.raw`(?:(?:(?:all|the|these|those|its|their|this|that|my|our)\s+)*(?:(?:applied|design|flight|air|given|set|stated|current|present|same|full|limit|proof|ultimate)\s+)*(?:loads?|loading)\b)(?!\s*(?:factor|paths?|cases?))`;
const SET = String.raw`(?:\s+(?:(?:that|which|as)\s+)?(?:i|we|you)(?:['’]ve)?\s+(?:(?:have|had|just)\s+)*(?:set|gave|given|entered|applied|typed|chose|put\s+in|used|stated|defined|specified)\b|\s+(?:given|stated|set|entered)\b)?`;
const CASES = String.raw`(?:(?:load|flight|gust|level|maneuver|manoeuvre|roll)\s+)*cases?`, SAME_MATERIAL = String.raw`(?:strengths?|values|allowables?)`;
const PLIES = String.raw`(?:pl(?:y|ies)|layers?)`, TURN = String.raw`(?:°|deg(?:ree)?s?\b)?`;
/** The parts by what they are called; the skins and the webs are told apart by the answer's own subject. */
const SKIN = String.raw`(?:skins?|covers?)(?:\s+panels?)?`, WEB = String.raw`(?:(?:shear\s+)?(?:spars?(?:[\s-]*webs?)?|webs?))(?![\s-]*caps?)`, CAP = String.raw`(?:spar[\s-]*)?caps?`;
const SIDES = String.raw`(?:upper|lower|front|rear|top|bottom|main|aft|forward|outer|inner|middle|compression|tension)`, PARTS = String.raw`(?:${SKIN}|${WEB}|${CAP}|ribs?|wing|core|box)`;
const FAILS = String.raw`(?:fail\w*|br(?:ea|o)k\w*|crack\w*|buckl\w*)`;

/** Plain words that make another case together, looked for first: a part loaded by or beside another, a load put at one place or on one part,
 * something that has failed already, a gust with a figure the page does not compare. */
const NEVER = [
  "(?!half[\\s-]+(?:wing|model)\\b)" + countsElse(String.raw`${PARTS}|${PLIES}|structure|design|airframe|materials?|resin|matrix|fib(?:re|er)s?|thickness`, String.raw`(?:(?:wing|half|semi)[\s-]*)*(?:span|chord)`),
  String.raw`(?:an?|the|with|after|one|its|this|that)\s+(?:crack|break|fail|buckle)\b`,
  String.raw`(?:at|under|with|to|by|until)\s+(?:(?:the|its|a|this)\s+)?(?:failure|breaking|break|buckling)\s+(?:load|force|point)\b`,
  String.raw`(?:at|after|until|past|to|with|under)\s+(?:the\s+)?first[\s-]*ply\b`,
  String.raw`load(?:ed|ing|s)?\s+(?:(?:is|are|it|applied|put|taken|all|only)\s+)*(?:in|on|by|to|at|into|near|from|along|between|across|over|through)\s+(?:(?:the|an?|one|each|any|only|its)\s+)*(?:${SIDES}\s+)?(?:${NUM}\s*${TURN}\s*-?\s*)?(?:root|tip|mid|middle|span|chord|edges?|ends?|side|${PLIES}|${PARTS})\b`,
  String.raw`load(?:ed|ing|s)?\s+(?:(?:it|this|is|are|applied|on)\s+)*(?:here|there|twice|thrice|once|enough|good|strong|close|near)\b(?!\s+(?:the|as|is)\b)`,
  String.raw`load\s+(?:it|(?:that|where|which|when|at\s+which)(?:\s+(?!or\b|and\b)\S+){0,3}?)\s+${FAILS}`,
  String.raw`(?:any|every|another|other|no|more|extra)\s+load(?:s|ing)?\b(?!\s+cases?)`, String.raw`(?:tip|root|worst|first|last|weakest|critical|strong|good|fine|safe|enough)\s+(?:load|force)\b(?!\s+cases?)`,
  String.raw`(?<=(?:^|[.!;,:]|\b(?:and|but|as|since|because|though|although|that|say|suppose))\s*)(?:(?:the|a|an|one|two|some|my|our|this|that|its|first|all|${SIDES})\s+)*(?:[-+±]?\d+\s*${TURN}\s*-?\s*)?(?:${PARTS}|${PLIES}(?:\s+\d+)?|it|part|structure)\s+(?:(?:has|have|had|is|are|was|were|already|just|been|now|then|got)\s+)*(?:failed|broken|broke|cracked|split|buckled)\b(?!\s*\?)`,
  String.raw`(?:stays?|staying|remains?|remaining|kept|keeps?|left|leave)\s+(?:(?:it|(?:the|these|those)\s+loads?)\s+)?(?:on|there|applied|loaded|in\s+place)\b`, String.raw`(?:while|whilst|as\s+long\s+as)\s+(?:(?:the|this|that|these|those|my)\s+)?loads?\s+(?:is|are|stays?|remains?)\s*(?:on|there|applied)?(?=\s*(?:[?.!,;]|$))`,
  String.raw`(?:holds?|safe|ok|okay|fine|enough|pass(?:es)?)\s+(?:up\s+)?(?:here|there)\b`, String.raw`to\s+be\s+an?\b`, String.raw`(?:hold|carr|support|bear|tak)[a-z]*\s+(?:the|an?|my)\s+(?:part|structure|design)\b`, String.raw`(?:i|we|you)\s+hold\b`, String.raw`(?:i|we|you|it|loads?)\s+[a-z]+n['’]t\b`, String.raw`as\s+(?:an?|part)\b`, String.raw`and\s+(?:(?:will|would|does|can)\s+it\s+)?last\b`,
  String.raw`(?:holds?|survives?|fails?|breaks?|safe|ok|okay|fine|enough)\s+(?:how|whichever|whatever|wherever|however)\b(?!\s+(?:much|close|far|near|soon|many)\b)`,
  String.raw`(?:with|on|by|under|to|from|without|using)\s+(?:(?:only|just|all|both|each|any|every|the|an?|one|its|no|more|fewer)\s+)*(?:(?:${NUM}\s*${TURN}|outer|inner|middle|first|last)\s*-?\s*)*${PLIES}\b`,
  String.raw`(?:with|by|into|through|under|on|against|to)\s+(?:(?:an?|the|my|its|another|one|both|only)\s+)*(?:${SIDES}\s+)?${PARTS}\b(?!['’]s|\s+(?:buckling|failure|failing))`,
  String.raw`(?:hold|carr|support|bear|tak|resist)[a-z]*\s+(?:up\s+)?(?:the|an?|my|this|its)\s+(?:${SIDES}\s+)?${PARTS}\b`,
  String.raw`(?:in|by)\s+(?:any|every|all|another|(?:a|some)\s+(?:other|different))\s+(?:other\s+)?(?:ways?|modes?|respects?)\b`, String.raw`(?:any|every|all|other|another)\s+(?:other\s+)?(?:failure\s+)?(?:modes?|ways?|failures)\b`,
  String.raw`gusts?\s+(?:cases?\s+)?(?:(?:speeds?|of|at|is|up\s+to)\s+)+${NUM}`,
];

function known({ of, holds, member, caps }: WingWay, level: boolean, multiple: boolean, held: boolean, fails: boolean): Phrases {
  const upper = String.raw`upper|top|compression`, front = String.raw`front|forward`, rear = String.raw`rear|aft`;
  const side = holds ? [SIDES] : /^upper\b/.test(member ?? "") ? [upper] : /^lower\b/.test(member ?? "") ? ["lower|bottom|tension"] : /^front\b/.test(member ?? "") ? [front] : /^rear\b/.test(member ?? "") ? [rear] : ["(?!)"];
  const which = String.raw`(?:(?:${side[0]})\s+)?`, asked = of === "skin" ? SKIN : of === "web" ? WEB : "(?!)";
  const wing = String.raw`(?:(?:airplane|aircraft|plane)(?:['’]s)?\s+)?(?:(?:half\s+|port\s+|starboard\s+)?wing(?:['’]s)?(?:\s*box)?|semi-?span|torsion\s+box|box|structure|airframe|(?:safe\s+|good\s+|strong\s+)?design|part)`, it = String.raw`(?:it|this|that|${IT}${wing})\b`;
  const some = String.raw`(?:(?:about|around|only|just|exactly|roughly|nearly|almost|at\s+least|the|this|that|its|an?)\s+)*`, who = String.raw`(?:i|we|you|one)\b(?:\s+(?:am|are|will|would|(?:want|need|have)\s+to|can|just|only)\b)*`, be = String.raw`(?:is|are|was|were|gets?|being|be|['’]s)`;
  const levels = [...(multiple ? [String.raw`${some}${TIMES}\s*(?:more\b\s*)?(?:(?:of\s+)?${LOAD}|(?:of\s+)?(?:the\s+)?(?:limit|ultimate|proof)\b(?!\s+(?:load\s+)?(?:factor|speed))|(?:as\s+(?:much|high)|that|this)\b)?`] : []), ...(level ? [String.raw`(?:the\s+)?(?:limit|ultimate|proof)\b(?!\s+(?:load\s+)?(?:factor|speed))(?:\s+load\b)?`] : [])].join("|") || "(?!)";
  const factor = String.raw`(?:(?:an?|the)\s+)?(?:(?:safety|design|ultimate)\s+factors?|factors?\s+of\s+safety|factor|fos|sf)(?:\s+(?:of|is|=|at\s+least))*(?:\s*${NUM})?`;
  // what holds in every case run holds in each of them, and at every place along the wing; one that fails is not said to fail in the one named
  const flight = [
    String.raw`(?:at|up\s+to)\s+(?:(?:the|its|a)\s+)?(?:(?:cruise|dive|stall(?:ing)?|flutter|maneuver|manoeuvre|maneuvering|design)\s+)?speeds?(?:\s+of\s+${SPEED})?`, String.raw`(?:at|up\s+to)\s+${SPEED}`, String.raw`(?:at|in)\s+(?:a\s+)?(?:cruise|stall)\b`, String.raw`at\s+v[acd]\b`,
    String.raw`in\s+(?:level|normal|straight\s+and\s+level|cruise)\s+flight\b`, String.raw`(?:in|under|with|against|for)\s+(?:an?\s+|the\s+)?(?:(?:up|down|vertical|upward|downward)\s+)?gusts?(?:\s+cases?)?(?:\s+at\s+(?:the\s+)?(?:cruise|dive)(?:\s+speed)?)?\b`, String.raw`in\s+a\s+(?:dive|roll|pull-?up)\b`,
    String.raw`with\s+(?:the\s+)?(?:aileron|ailerons)(?:\s+(?:up|down|deflected))?\b`, String.raw`(?:at|to)\s+(?:(?:the|an?|its)\s+)?(?:(?:positive|negative|limit|maximum|max)\s+)*load\s+factors?(?:\s+of\s+${NUM}(?:\s*g\b)?)?`, String.raw`at\s+(?:an?\s+|the\s+)?gross\s+weight(?:\s+of\s+${NUM}\s*(?:n|kn|kg|lbf?|lbs?))?`, String.raw`at\s+sea\s+level\b`,
  ].join("|");
  const sees = of === "web" ? "shear" : of === "skin" ? "compression|tension|shear|bending" : "bending|torsion|shear";
  const clause = [
    String.raw`before\s+(?:(?:it\s+)?(?:fails|breaks|buckles)|failing|breaking|buckling|failure)\b`, String.raw`(?:until|till|before)\s+(?:${levels})`,
    String.raw`(?:if|when|whenever|once|while|whilst|provided(?:\s+that)?|as\s+(?:long|soon)\s+as)\s+(?:${[
      String.raw`(?:so|not|possible|needed|any)\b`,
      String.raw`(?:${it}\s*)?(?:${be}\s*)*(?:fully\s+)?loaded\b(?:\s*(?:(?:to|at|by|with|under)\s+)?(?:${levels})|\s+(?:by|to|at|with|under)\s+${LOAD}${SET}|\s+as\s+(?:it\s+is|set|given|worked|stated)\b|\s+like\s+this\b)?`,
      String.raw`${who}\s+(?:load|apply|put)\s+(?:(?:on\s+)?${it}|${LOAD}${SET})(?:\s+(?:on|to)\s+${it})?(?:\s*(?:(?:to|at|by|with)\s+)?(?:${levels}))?`,
      String.raw`${LOAD}${SET}\s+${be}(?:\s+(?:applied|on|there))?(?:\s*(?:(?:to|at)\s+)?(?:${levels}))?`, String.raw`(?:${it}\s*)?(?:${be}\s*)*(?:under|at)\s+(?:${LOAD}${SET}|${levels})`,
      String.raw`${LOAD}\s+(?:(?:is|are|gets?|goes|rises|reach(?:es)?|raised|increased|reduced|lowered|up|down)\s+)+(?:(?:to|by|at)\s+)?(?:${levels})`, String.raw`${who}\s+(?:raise|increase|reduce|lower|bring|take)\s+${LOAD}\s+(?:(?:up|down)\s+)?(?:to|by)\s+(?:${levels})`,
      ...(multiple ? [String.raw`${LOAD}\s+(?:${be}\s+)?(?:doubled|tripled|halved|doubles|triples|halves)\b`, String.raw`${who}\s+(?:double|triple|halve)\s+${LOAD}`] : []), ...(holds ? [String.raw`(?:${it}\s*)?(?:(?:${be}|flies|flying|flown|fly)\s*)*(?:${flight})`] : []),
      ...(held ? [String.raw`(?:${who}\s+(?:use|want|need|apply|take|add|have)\s+)?${factor}(?:\s+(?:is|are)\s+(?:required|needed|wanted))?`] : []),
    ].join("|")})`,
  ].map((form) => `(?:${form})`).join("|");
  return { clause, phrases: [
    // the wing, and the part asked of
    String.raw`(?:(?:in|of|for)\s+)?${IT}${wing}(?:\s+(?:${asked}))?\b(?:['’]s\b)?`, String.raw`(?:(?:in|of|for)\s+)?${IT}${which}(?:wing\s+)?(?:${asked})\b(?:['’]s\b)?`,
    ...(of === "wing" ? [String.raw`(?:any|every|each|a)\s+(?:part|member)\b`, String.raw`(?:the|this|our|my)\s+(?:whole|entire)\s+(?:wing|structure|design)\b`, String.raw`(?:(?<=\bthere\s+)a\s+(?:load\s+)?cases?)\b`, String.raw`(?:all\s+)?(?:the\s+)?parts\b`, String.raw`(?:(?<=\b(?:does|do|did|will|is|has)\s+)(?:anything|something)(?=\s+(?:fail|break|buckle)\w*)|everything(?=\s+(?:hold|pass)\w*))`] : []),
    ...(caps && holds && of !== "web" ? [String.raw`(?:(?:in|of|for)\s+)?${IT}${which}${CAP}\b`] : []),
    String.raw`(?:(?:in|of)\s+)?(?:(?:the|its|any|all|every|which|what)\s+)*(?:of\s+the\s+)?(?:(?:first|second|third|fourth|fifth|zero(?:\s+degree)?|outer(?:most)?|inner(?:most)?|off-axis|angle|weakest|worst${holds ? "|top|bottom" : ""})\s+)*(?:[-+±]?\d{1,2}\s*${TURN}\s*-?\s*)?${PLIES}\b`, String.raw`(?:(?:in|of|by)\s+)?${IT}laminates?\b`,
    // its loads, a level of them, and who set them
    String.raw`(?:with|under|at|to|by|for|up\s+to|and|or)(?=\s+(?:${levels}|${some}${LOAD}|${factor}|margins?\b))`, levels,
    ...(multiple || held ? [String.raw`(?:need(?:ed|s)?|want(?:ed|s)?|requir(?:e|ed|es)|asks?\s+for)\b(?=\s+(?:${levels}|${factor}))`, String.raw`(?:the\s+)?(?:customer|client|standard|specification|spec|rule)\b(?=\s+(?:asks|wants|needs|requires)\b)`] : []),
    ...(multiple ? [String.raw`(?:to|at|from|between|with)(?=\s+${NUM}\s*(?:(?:to|and|or|-|–)\s*${NUM}\s*)?(?:times|x|×|%))`, String.raw`${NUM}(?=\s*(?:to|and|or|-|–)\s*${NUM}\s*(?:times|x|×|%))`] : []),
    ...(held ? [factor, String.raw`${NUM}\s+(?:safety\s+factor|factor\s+of\s+safety|fos)\b`, String.raw`(?:use|using|add|apply|take)(?=\s+(?:an?\s+)?(?:safety|factor|fos|sf)\b)`, String.raw`(?:need(?:ed|s)?|want(?:ed)?|requir(?:e|ed|es)|meets?|has|have|reach(?:es)?|at\s+least)\b`] : []),
    String.raw`(?:for\s+)?${LOAD}${SET}`, String.raw`(?:fully\s+)?loaded\b(?=\s*(?:[?.!,;]|$|to\s+(?:${levels})))`,
    // the whole of it, in flight, along the span, in both skins: no one case or place, so known of a wing that fails too, where one place answers it
    String.raw`in\s+flight\b`, String.raw`(?:(?:in|for|under|at)\s+)?(?:which|what)\s+(?:of\s+the\s+)?${CASES}\b`,
    ...(holds || !fails ? [String.raw`everywhere\b(?!\s+(?:else|but|except)\b)`, String.raw`(?:along|over|across)\s+(?:(?:the|its)\s+)?(?:(?:whole|entire|full)\s+)?(?:span|length\s+of\s+the\s+(?:wing|span))\b`, String.raw`(?:from\s+)?(?:the\s+)?root\s+to\s+(?:the\s+)?tip\b`, String.raw`at\s+(?:both|all|every)\s+(?:of\s+)?(?:the\s+)?altitudes?\b`] : []),
    ...(holds || fails ? [String.raw`anywhere\b(?!\s+(?:else|but|except)\b)(?:\s+(?:along|over|on|in)\s+(?:the|its)\s+(?:span|wing))?`, String.raw`(?:in\s+)?either\s+(?:of\s+)?(?:the\s+|its\s+)?(?:two\s+)?${of === "web" ? WEB : of === "skin" ? SKIN : "(?!)"}\b`, String.raw`at\s+(?:either|any)\s+altitude\b`] : []),
    // the cases run
    String.raw`(?:(?:in|for|under|at)\s+)?(?:(?:all|every|each|any)\s+)+(?:of\s+)?(?:(?:the|its)\s+)?(?:\d+\s+)?${CASES}(?:\s+(?:run|worked|set|here))?\b`, String.raw`(?:(?:in|for|under|at)\s+)?(?:the|its|these|this)\s+(?:(?:\d+|worst|critical|governing)\s+)*${CASES}(?:\s+(?:run|worked|set|here))?\b`,
    ...(holds ? [flight,
      // the loading each part is under in every case: the lift bends and twists the box, its walls carry shear, a skin is pushed or pulled along the span
      String.raw`(?:under|with|from)\s+(?:the\s+|its\s+)?(?:(?:maximum|full|max)\s+)?lift\b`, String.raw`(?:in|under)\s+(?:${sees})\b(?:\s+(?:and|or)\s+(?:in\s+)?(?:${sees})\b)*`,
      String.raw`(?:(?:in|by|from|of|against|a|an|the)\s+)*(?:(?:in-plane|longitudinal|transverse|matrix|fib(?:re|er))[\s-]+)+(?:tension|compression|shear|crack(?:s|ing)?|failures?|breakage|rupture)\b`,
      // anywhere along it
      String.raw`(?:(?:at|in|near|to|from)\s+)?(?:the|its)\s+(?:wing\s+)?(?:root|tip|mid[\s-]?span)\b`, String.raw`at\s+mid[\s-]?span\b`, String.raw`(?:(?:in|of|by)\s+)?(?:the\s+)?(?:matrix|fib(?:re|er)s?)\b(?!\s+(?:pull|interface|let|come|slide|direction))`, String.raw`crack(?:s|ed)?\b(?<=\b(?:does|do|will|would|can)\s+[\w\s]+)`, String.raw`(?:outboard|inboard)\b(?!\s+of\b)`, String.raw`(?:near|next\s+to|at)\s+(?:the\s+)?(?:(?:first|root|last|second)\s+)?ribs?\b`,
      String.raw`in\s+the\s+(?:outboard|inboard|outer|inner)\s+(?:bays?|sections?|half)\b`, String.raw`at\s+${NUM}\s*(?:%|per\s?cent)\s*(?:of\s+)?(?:the\s+)?(?:half\s+)?-?\s*span\b`,
    ] : []),
    String.raw`(?:(?:in|of)\s+)?(?:the\s+)?(?:(?:panels?|bays?)\s+)?between\s+(?:the\s+)?(?:first\s+and\s+second\s+)?(?:ribs?|spars)\b`,
    // the wing as it stands: `wingOtherCase` has compared every size, layup and material with its own
    String.raw`as\s+(?:it\s+(?:is|stands)|is|(?:it\s+is\s+|i\s+|we\s+|you\s+)?(?:shown|drawn|worked|set(?:\s+(?:it\s+)?up|\s+it)?|given|stated|entered))\b`, String.raw`like\s+(?:this|that)\b`,
    String.raw`\[[^\]]*\]\s*\d*s?`, String.raw`(?:(?:in|of|with)\s+)?(?:im|as|t)\d+[a-z]*(?:\s*\/\s*\d+(?:-\d+)?)?\b`, String.raw`(?:(?:with|for|in|of)\s+)?(?:this|these|the\s+(?:current|present|same))\s+(?:material|lay-?up|design|thickness|size|span|chord|set-?up|configuration|${SAME_MATERIAL})\b(?!\s+(?:halved|doubled|tripled))`,
    String.raw`(?:with\s+|for\s+)?(?:an?\s+|the\s+)?(?:half[\s-]*span|chord|rib\s+spacing|core\s+thickness)\s+of\s+${NUM}\s*(?:mm|cm|m|in|ft)\b`, String.raw`(?:thick|big|large)\s+enough\b`, String.raw`too\s+(?:thin|weak)\b`,
    // the check it is judged by
    String.raw`(?:(?:by|with|using|under|for|per|in|on|from|according\s+to|based\s+on|given)\s+)?(?:(?:the|a|your|this|these)\s+)?(?:hand\s+calculations?|calculations?|results?|analysis|report|answer|page|numbers)\b`, String.raw`by\s+hand\b`,
    String.raw`(?:(?:by|in|with)\s+)?(?:the\s+)?finite[\s-]+element(?:\s+(?:check|model|analysis|run))?\b`, String.raw`(?:(?:all|any|every|each|both|its|the|your)\s+)*checks\b`, String.raw`(?:every|each|any|the|this)\s+check\b`,
    String.raw`(?:with|on|by|for)\s+(?:the\s+)?(?:b-?\s?basis|a-?\s?basis|typical)?\s*${SAME_MATERIAL}\b`, String.raw`(?:(?:by|with|using|under|per)\s+)?(?:the\s+)?(?:tsai[\s-]*(?:wu|hill)|max(?:imum)?[\s-]*(?:stress|strain))(?:\s+(?:failure\s+)?(?:criteri(?:on|a)|rule|theory))?\b`,
    // the verdict
    String.raw`good\s+to\s+go\b(?!\s+to\b)`, String.raw`(?:hold(?:s|ing)?|survives?|surviv(?:ed|ing)|fail(?:s|ed|ing)?|break(?:s|ing)?|pass(?:es|ed)?|safe(?:ly)?|ok(?:ay)?|fine|good|adequate|acceptable|strong|enough|all\s*right|alright|sufficient|carr(?:y|ies|ying)|tak(?:e|es|ing)|bears?|withstands?|handles?|resists?|copes?\s+with|supports?|endures?|overloaded|overstressed)\b(?:\s+(?:up|out)(?!\s+(?:of|to|over)\b)\b)?`,
    String.raw`stands?\s+up\s+to\b`, String.raw`(?:give(?:s)?\s+(?:way|out)|go(?:es)?\s+first)\b`, String.raw`(?:first[\s-]*ply\s+)failure\b`, String.raw`(?:without|no|any)\s+(?:(?:any|a|the|first)\s+)*(?:failure|failing|breaking|cracking|buckling)\b`,
    // buckling is worked for the skins and the webs alone; of the whole wing it is said only where both hold
    ...(of !== "wing" || holds ? [String.raw`(?:(?:by|in|against|from|to|of|for)\s+)?(?:(?:the|its)\s+)?(?:(?:${of === "web" ? `shear|${WEB}` : of === "skin" ? `compression|panel|${SKIN}` : `skin|web|panel|shear|compression`})\s+)?buckl(?:e|es|ed|ing)\b(?:\s+(?:check|margin|load))?`] : []),
    String.raw`(?:near|close(?:st)?\s+to|far\s+from|from|against|to|about|of|below|above)\s+(?:(?:the|any|a|first(?:[\s-]*ply)?)\s+)*(?:failure|failing|breaking|cracking)\b`,
    // the margin
    String.raw`(?:(?:any|the|what|which|a|its|all|every|lowest|smallest|positive|negative|enough|some|strength|buckling)\s+)*margins?(?:\s+(?:of\s+safety|to\s+failure|to\s+buckling|(?:is\s+)?left|of|in))?(?:\s+(?:is|be|stays?|are)\s+(?:still\s+)?(?:all\s+)?(?:positive|negative|(?:above|below|over|under)\s+(?:zero|0)))?\b`,
    String.raw`(?:left|big|small|low|positive|negative|(?:above|below|over|under)\s+(?:zero|0))\b(?<=\bmargins?\b[^.?!;]*)`, String.raw`by\s+(?:(?:an?|the)\s+)?(?:(?:good|wide|small|comfortable|healthy|large|big|narrow|thin|whole|little|long)\s+)*(?:margin|amount|lot|bit|hair|whisker|much|far)\b`, String.raw`(?:governs?|governing|critical|weakest|worst|lowest|first)\b(?:\s+(?:part|member|one|check))?`,
    String.raw`(?:how\s+)?(?:close|near|far)\s+(?:(?:is|are|was)\s+(?:it|this|(?:the|this|my)\s+(?:wing|${asked}))\s+)?(?:to|from)\s+(?:failure|failing|breaking|buckling)\b`, String.raw`(?:by\s+)?how\s+(?:much|far|close|near)(?:\s+more)?\b`, String.raw`(?:at|by|with|to|under)\s+what\b`,
    ...ASKING,
  ] };
}

const built = new Map<string, Reader>();
const STOPS = new RegExp(String.raw`(?<![a-z0-9])(?:${NEVER.join("|")})`, "gi");

/** The words of a question of the wing the page has not understood, as they stand in it; empty where nothing is left, or where a level that
 * cannot be read is asked for instead. */
export function leftOfWing(message: string, way: WingWay): string[] {
  const typed = spelled(message).replace(/[’‘]/g, "'"), level = askedLevel(typed);
  if (level.change) return [level.unread!];
  if (level.unread !== null) return [];
  const multiple = level.words !== null && (level.safety === null || level.times !== level.safety), held = level.safety !== null;
  const fails = ASKS_FAILS.test(typed), key = [way.of, fails, way.holds, way.member, way.caps, namesLevel(level), multiple, held].join();
  let read = built.get(key);
  if (!read) built.set(key, read = readerOfWords(known(way, namesLevel(level), multiple, held, fails)));
  return wordsLeft(levelInFigures(typed), read, STOPS);
}
