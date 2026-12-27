/** Whether the wing's page understands the whole of a question of whether it holds, so that it may say yes or no (ADR-0099 amendment 20; the
 * coupon's and the plate's reading is `lib/way-pulled.ts`). The wing is worked under its own cases, and "in a storm", "with a hole", "when it
 * is loaded at 45 degrees" is none of them. This file lists what names no other case: the wing and the part asked of, its own loads, a load
 * level the page judges, the cases run, the strengths and the rule it is judged by, the margin. A word that is not on it is left over, and
 * beside one no yes and no no is said. A word missing here costs a yes, never a wrong one. Pure: it reads words. */
import { askedLevel, levelInFigures, namesLevel } from "./asked-level";
import { SHARE_WORDS_SOURCE } from "./numbers";
import { spelled } from "./spelled";
import { ASKING, wordsLeft } from "./way-pulled";

/** What the answer is about: the whole wing, its skins or its spar webs; whether it was found to hold, which is then so in every case run
 * and at every place, while one that fails is known to fail in one case, at one place, in one wall (`member`) alone; and whether the wing has
 * spar caps, which the skins' own check takes in. */
export type WingWay = { of: "wing" | "skin" | "web"; holds: boolean; member: string | null; caps: boolean };

const NUM = String.raw`[-+−±]?\d+(?:[.,]\d+)*`, IT = String.raw`(?:(?:the|this|that|my|our|your|its|an?)\s+)?`;
const LOAD = String.raw`(?:(?:(?:all|the|these|those|its|their|this|that|my|our)\s+)*(?:(?:applied|design|flight|air|given|set|stated|current|present|same|own|full|expected|required|limit|proof|ultimate)\s+)*(?:loads?|loading)\b)`;
const SET = String.raw`(?:\s+(?:(?:that|which|as)\s+)?(?:i|we|you)(?:['’]ve)?\s+(?:(?:have|had|just)\s+)*(?:set|gave|given|entered|applied|typed|chose|put\s+in|used|stated|defined|specified)\b)?`;
const TIMES = String.raw`(?:${NUM}\s*(?:%|per\s?cent\b|times\b|[x×](?![a-z]))|\b(?:twice|double|half|triple|thrice)\b|${SHARE_WORDS_SOURCE})`;
const CASES = String.raw`(?:(?:load|flight|gust|level|maneuver|manoeuvre|roll)\s+)*cases?`;
const PLIES = String.raw`(?:pl(?:y|ies)|layers?)`;
/** The parts by what they are called; the skins and the webs are told apart by the answer's own subject. */
const SKIN = String.raw`skins?`, WEB = String.raw`(?:spars?(?:[\s-]*webs?)?|webs?)(?![\s-]*caps?)`, CAP = String.raw`(?:spar[\s-]*)?caps?`;
const PARTS = String.raw`(?:${SKIN}|${WEB}|${CAP}|ribs?|wing|core|box)`;

/** Plain words that make another case together, looked for first: a part loaded by or beside another, a load put at one place or on one part,
 * something after it has failed, a gust or a dive with a figure the page does not compare. */
const NEVER = [
  String.raw`(?:an?|the|with|after|one|its|this|that)\s+(?:crack|break|fail|buckle)\b`,
  String.raw`(?:at|under|with|to|by|near|until)\s+(?:(?:the|its|a|this)\s+)?(?:failure|breaking|break|buckling)\s+(?:load|force|point)\b`,
  String.raw`(?:at|after|until|past|to|with|under)\s+(?:the\s+)?first[\s-]*ply\b`,
  String.raw`load(?:ed|ing|s)?\s+(?:(?:is|are|it|applied|put|taken|all|only)\s+)*(?:in|on|by|to|at|into|near|from|along|between)\s+(?:(?:the|an?|one|each|any|only|its)\s+)*(?:(?:upper|lower|front|rear|top|bottom|outer|inner|middle)\s+)?(?:root|tip|mid|middle|span|edge|${PLIES}|${PARTS})\b`,
  String.raw`load(?:ed|ing|s)?\s+(?:(?:it|this|is|are|applied|on)\s+)*(?:here|there|twice|thrice|once|enough|good|strong|close|near)\b(?!\s+(?:the|as|is)\b)`,
  String.raw`(?:tip|root|worst|first|last|weakest|critical|strong|good|fine|safe|enough)\s+(?:load|force)\b`,
  String.raw`(?:holds?|survives?|pass(?:es)?|safe|ok|okay|fine|enough)\s+(?:if|when|once|after|while|with)\b(?:(?!\bor\b)[^,.?;])*?\b(?:fail\w*|br(?:ea|o)k\w*|crack\w*|buckl\w*)`,
  String.raw`(?:buckles?|fails?|breaks?)\s+(?:if|when|once|after|while)\b(?:(?!\bor\b)[^,.?;])*?\b(?:fail\w*|br(?:ea|o)k\w*|crack\w*|buckl\w*)`,
  String.raw`(?:i|we|you)\s+hold\b`, String.raw`before(?=\s*(?:[?.!,;]|$))`, String.raw`(?:i|we|you|it|loads?)\s+[a-z]+n['’]t\b`, String.raw`as\s+an?\b`,
  String.raw`(?:with|by|into|through|under|on|against|to)\s+(?:(?:an?|the|my|its|another|one|both)\s+)?(?:(?:upper|lower|front|rear)\s+)?${PARTS}\b(?!['’]s)`,
  String.raw`(?:hold|carr|support|bear|tak|resist)[a-z]*\s+(?:up\s+)?(?:the|an?|my|this|its)\s+(?:(?:upper|lower|front|rear)\s+)?${PARTS}\b`,
  String.raw`gusts?\s+(?:cases?\s+)?(?:(?:speeds?|of|at|is|up\s+to)\s+)+${NUM}`,
];

function known({ of, holds, member, caps }: WingWay, level: boolean, multiple: boolean, held: boolean): string[] {
  const side = [...(holds ? ["upper", "lower", "top", "bottom", "front", "rear"] : /^upper\b/.test(member ?? "") ? ["upper", "top"] : member ? [member.split(" ")[0]] : [])];
  const which = String.raw`(?:(?:${[...side, ...(holds ? ["both", "all"] : []), "(?!)"].join("|")})\s+)?`;
  const asked = of === "skin" ? SKIN : of === "web" ? WEB : "(?!)";
  const wing = String.raw`(?:(?:airplane|aircraft|plane)(?:['’]s)?\s+)?(?:wing(?:['’]s)?(?:\s*box)?|torsion\s+box|box|structure|design|part)`;
  return [
    // the wing, and the part asked of
    String.raw`(?:(?:in|of|for)\s+)?${IT}${wing}(?:\s+(?:${asked}))?\b(?:['’]s\b)?`, String.raw`(?:(?:in|of|for)\s+)?${IT}${which}(?:wing\s+)?(?:${asked})\b(?:['’]s\b)?`,
    ...(of === "wing" ? [String.raw`(?:any|every|each|a)\s+(?:part|member)\b`, String.raw`(?:all\s+)?(?:the\s+)?parts\b`, ...(holds ? [String.raw`any(?:thing|\s+${PLIES})\b`, String.raw`(?:something|everything)\b`] : ["(?:anything|something|everything)\\b"])] : []),
    ...(caps && holds && of !== "web" ? [String.raw`(?:(?:in|of|for)\s+)?${IT}${which}${CAP}\b`] : []),
    String.raw`(?:(?:in|of)\s+)?(?:(?:the|its|any|all|every|which|what)\s+)*${PLIES}\b`,
    // its loads, a level of them, and who set them
    ...(multiple ? [String.raw`${TIMES}\s*(?:more\b\s*)?(?:(?:of\s+)?${LOAD}|(?:of\s+)?(?:the\s+)?(?:limit|ultimate|proof)\b|(?:as\s+(?:much|high)|that|this)\b)?`,
      String.raw`(?:doubled|tripled|halved)\b`, String.raw`(?:rais(?:e|ed)|increas(?:e|es|ed)|reduc(?:e|es|ed)|goes|go|went|rises)\s+(?:(?:up|down)\s+)?(?:to|by)(?=\s+${TIMES})`] : []),
    ...(held ? [String.raw`(?:(?:an?|the)\s+)?(?:(?:safety|design|ultimate)\s+factors?|factors?\s+of\s+safety|factor|fos|sf)(?:\s+(?:of|is|=|at\s+least))*(?:\s*${NUM})?`, String.raw`${NUM}\s+(?:safety\s+factor|factor\s+of\s+safety|fos)\b`,
      String.raw`(?:use|using|add|apply|take)(?=\s+(?:an?\s+)?(?:safety|factor|fos|sf)\b)`, String.raw`(?:need(?:ed|s)?|want(?:ed)?|requir(?:e|ed|es)|meets?|has|have|reach(?:es)?|at\s+least)\b`] : []),
    ...(level ? [String.raw`(?:the\s+)?(?:limit|ultimate|proof)\b(?!\s+(?:load\s+)?(?:factor|speed))`] : []),
    String.raw`(?:for\s+)?${LOAD}${SET}(?!\s*(?:factor|paths?|case|on\b))`, String.raw`(?:(?:is|are|when|while)\s+)?loaded\b(?=\s*(?:[?.!,;]|$|to\s+(?:${TIMES}|(?:the\s+)?(?:limit|ultimate|proof))))`,
    // the cases run: what holds in all of them holds in each; one that fails is not said to fail in the one named
    String.raw`(?:(?:in|for|under|at)\s+)?(?:(?:all|every|each|any)\s+)+(?:of\s+)?(?:(?:the|its)\s+)?(?:\d+\s+)?${CASES}(?:\s+(?:run|worked|set|here))?\b`, String.raw`(?:(?:in|for|under|at)\s+)?(?:the|its|these|this)\s+(?:\d+\s+)?${CASES}(?:\s+(?:run|worked|set|here))?\b`,
    ...(holds ? [
      String.raw`(?:at|up\s+to)\s+(?:(?:the|its|a)\s+)?(?:(?:cruise|dive|stall(?:ing)?|flutter|maneuver|manoeuvre|maneuvering|design)\s+)?speeds?(?:\s+of\s+${NUM}\s*(?:m\/s|km\/h|kph|mph|kts?|knots?|ft\/s))?`, String.raw`(?:at|up\s+to)\s+${NUM}\s*(?:m\/s|km\/h|kph|mph|kts?|knots?|ft\/s)`, String.raw`(?:at|in)\s+(?:cruise|stall)\b`,
      String.raw`in\s+(?:(?:level|normal|straight\s+and\s+level|cruise)\s+)?flight\b`, String.raw`(?:in|under|with|against|for)\s+(?:an?\s+|the\s+)?(?:up\s+|down\s+)?gusts?(?:\s+cases?)?(?:\s+at\s+(?:the\s+)?(?:cruise|dive)(?:\s+speed)?)?\b`, String.raw`in\s+a\s+(?:dive|roll|pull-?up)\b`,
      String.raw`with\s+(?:the\s+)?(?:aileron|ailerons)(?:\s+(?:up|down|deflected))?\b`, String.raw`(?:at|to)\s+(?:the\s+)?(?:(?:positive|negative|limit|maximum|max)\s+)*load\s+factors?(?:\s+of\s+${NUM}(?:\s*g\b)?)?`, String.raw`at\s+(?:an?\s+|the\s+)?gross\s+weight(?:\s+of\s+${NUM}\s*(?:n|kn|kg|lbf?|lbs?))?`, String.raw`at\s+sea\s+level\b`,
      // the loading each part is under in every case: the lift bends and twists the box, its walls carry shear, a skin is pushed or pulled along the span
      String.raw`(?:under|with|from)\s+(?:the\s+|its\s+)?lift\b`, String.raw`(?:in|under)\s+(?:${of === "web" ? "shear" : of === "skin" ? "compression|tension|shear" : "bending|torsion|shear"})\b(?:\s+(?:and|or)\s+(?:in\s+)?(?:${of === "web" ? "shear" : of === "skin" ? "compression|tension|shear" : "bending|torsion|shear"})\b)*`,
      // anywhere along it
      String.raw`(?:(?:at|near|to|from)\s+)?(?:the|its)\s+(?:root|tip|mid-?span)\b`, String.raw`at\s+mid-?span\b`, String.raw`(?:along|over|across)\s+(?:the\s+)?(?:(?:whole|entire|full)\s+)?span\b`, String.raw`anywhere\b`, String.raw`everywhere\b`, String.raw`between\s+(?:the\s+)?(?:ribs|spars)\b`,
      String.raw`at\s+${NUM}\s*(?:%|per\s?cent)\s*(?:of\s+)?(?:the\s+)?(?:half\s+)?-?\s*span\b`,
    ] : []),
    // the wing as it stands: `wingOtherCase` has compared every size, layup and material with its own
    String.raw`as\s+(?:it\s+(?:is|stands)|is|(?:it\s+is\s+|i\s+|we\s+|you\s+)?(?:shown|drawn|worked|set(?:\s+(?:it\s+)?up|\s+it)?|given|stated|entered))\b`, String.raw`like\s+(?:this|that)\b`,
    String.raw`\[[^\]]*\]\s*\d*s?`, String.raw`(?:(?:in|of|with)\s+)?(?:im|as|t)\d+[a-z]*(?:\s*\/\s*\d+(?:-\d+)?)?\b`, String.raw`(?:with|for|in|of)\s+(?:this|these|the\s+(?:current|present|same))\s+(?:material|layup|lay-up|design|thickness|size|span|chord|strengths?)\b`,
    String.raw`(?:with\s+|for\s+)?(?:an?\s+|the\s+)?(?:half[\s-]*span|chord|rib\s+spacing|core\s+thickness)\s+of\s+${NUM}\s*(?:mm|cm|m|in|ft)\b`, String.raw`(?:thick|stiff)\s+enough\b(?<=\bthick\s+enough)`, String.raw`too\s+(?:thin|weak)\b`,
    // the check it is judged by
    String.raw`(?:(?:by|with|using|under|for|per|in|on|from|according\s+to)\s+)?(?:(?:the|a|your)\s+)?(?:hand\s+calculations?|calculations?|results?|analysis|report|answer|page)\b`, String.raw`by\s+hand\b`,
    String.raw`(?:(?:by|in|with)\s+)?(?:the\s+)?finite[\s-]+element(?:\s+(?:check|model|analysis|run))?\b`, String.raw`(?:(?:all|any|every|each|both|its|the|your)\s+)*checks\b`, String.raw`(?:every|each|any|the|this)\s+check\b`,
    String.raw`(?:with|on|by|for)\s+(?:the\s+)?(?:b-?\s?basis|a-?\s?basis|typical)?\s*(?:strengths?|values|allowables?)\b`, String.raw`(?:(?:by|with|using|under|per)\s+)?(?:the\s+)?(?:tsai[\s-]*(?:wu|hill)|max(?:imum)?[\s-]*(?:stress|strain))(?:\s+(?:failure\s+)?(?:criteri(?:on|a)|rule|theory))?\b`,
    // the verdict
    String.raw`(?:hold(?:s|ing)?|survives?|surviv(?:ed|ing)|fail(?:s|ed|ing)?|break(?:s|ing)?|pass(?:es|ed)?|safe(?:ly)?|ok(?:ay)?|fine|good|adequate|acceptable|strong|enough|all\s*right|alright|sufficient|carr(?:y|ies|ying)|tak(?:e|es|ing)|bears?|withstands?|handles?|resists?|copes?\s+with|supports?|endures?|overloaded)\b(?:\s+(?:up|together|out)(?!\s+of)\b)?`,
    String.raw`stands?\s+up\s+to\b`, String.raw`(?:give(?:s)?\s+(?:way|out)|go(?:es)?\s+first)\b`, String.raw`(?:first[\s-]*ply\s+)failure\b`, String.raw`(?:before|without|no|any)\s+(?:(?:any|a|the|first)\s+)*(?:failure|failing|breaking|cracking|buckling)\b`,
    String.raw`buckl(?:e|es|ed|ing)\b(?:\s+(?:check|margin|load))?`, String.raw`(?:crack|crush|collapse|rupture|snap|crippl|wrinkl)(?:s|es|ed|e)?\b(?<=\b(?:does|do|will|would|can|is|are)\s+(?:(?:the|my|our|this|any|it|upper|lower|front|rear|wing|skins?|webs?|spars?)\s*)+(?:crack|crush|collapse|rupture|snap)(?:s|es|ed)?)`,
    // the margin
    String.raw`(?:(?:any|the|what|which|a|its|all|every|lowest|smallest|positive|negative|enough|some|strength|buckling)\s+)*margins?(?:\s+(?:of\s+safety|to\s+failure|to\s+buckling|(?:is\s+)?left|of|in))?(?:\s+(?:is|be|stays?|are)\s+(?:still\s+)?(?:all\s+)?(?:positive|negative|(?:above|below|over|under)\s+(?:zero|0)))?\b`,
    String.raw`(?:positive|negative|(?:above|below|over|under)\s+(?:zero|0))\b(?<=\bmargins?\b[^.?!;]*)`, String.raw`(?:governs?|governing|critical|weakest|worst|lowest|first)\b(?:\s+(?:part|member|one|check))?`,
    String.raw`(?:how\s+)?(?:close|near|far)\s+(?:(?:is|are|was)\s+(?:it|this|(?:the|this|my)\s+(?:wing|${asked}))\s+)?(?:to|from)\s+(?:failure|failing|breaking|buckling)\b`, String.raw`(?:by\s+)?how\s+(?:much|far|close|near)(?:\s+more)?\b`, String.raw`(?:at|by|with|to|under)\s+what\b`,
    ...ASKING,
  ];
}

const built = new Map<string, RegExp>();
const STOPS = new RegExp(String.raw`(?<![a-z0-9])(?:${NEVER.join("|")})`, "gi");

/** The words of a question of the wing the page has not understood, as they stand in it; empty where nothing is left, or where a level that
 * cannot be read is asked for instead. */
export function leftOfWing(message: string, way: WingWay): string[] {
  const typed = spelled(message).replace(/[’‘]/g, "'"), level = askedLevel(typed);
  if (level.unread !== null) return [];
  const multiple = level.words !== null && (level.safety === null || level.times !== level.safety), held = level.safety !== null;
  const key = [way.of, way.holds, way.member, way.caps, namesLevel(level), multiple, held].join();
  let read = built.get(key);
  if (!read) built.set(key, read = new RegExp(String.raw`(?:${known(way, namesLevel(level), multiple, held).map((words) => `(?:${words})`).join("|")})(?![\p{L}\p{N}])`, "iyu"));
  return wordsLeft(levelInFigures(typed), read, STOPS);
}
