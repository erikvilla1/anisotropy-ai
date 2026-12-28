import type { Fields } from "./studio-api";
import { FOLLOWED_WORDS, followsShape, PLATE_TEST, type StudioForm } from "./studio-form";

/** The Analysis step's switch by talking (ADR-0142): "turn on nonlinear geometry", "nlgeom off", "make it linear", "is nonlinear geometry
 * on?", "should I use large deflection?". The page's own patterns read it, so the switch is set at once, with no model to wait for, and
 * a question of it changes nothing. Every number in an answer is read from the result on the page. */

/** What a message asks of the switch: to set it, whether it is set, or whether it should be. */
export type FollowedAsk = "on" | "off" | "is-on" | "is-linear" | "advice" | "scales" | "level";

const NOT = String.raw`non[-\s]?lin(?:ea|ae|e|a)r`; // "nonlinear", "non-linear", "non linear", and the ways it is mistyped
/** What ends a message after the word that matters: "make it linear again, please." */
const ENDS = String.raw`(?=\s*,?\s*(?:(?:again|only|please|instead|now)\s*,?\s*){0,2}[.!?]*\s*$)`;
/** Every way the switch is named: ours, another program's keyword, and the textbook's words for what it does. "Nonlinear" alone names
 * it only before a word for the solve or at the end ("make it nonlinear"), so "the nonlinear answer" names a result, not the switch. */
const NAME = String.raw`(?:${NOT}\s+geom(?:etry|etri|tery|erty|trey)|geometric(?:al)?\s+${NOT}ity|geometrically\s+${NOT}|nl[-\s]?geom|large[-\s](?:displacement|deflection|deformation|rotation)s?(?:\s+(?:theory|effects?|analysis))?|${NOT}(?:\s+(?:analysis|solve|solution|step|run|statics?)\b|${ENDS}))`;
/** A linear solve named, never the "linear" inside "nonlinear", nor a linear anything else ("linear elastic", "linear elements"). */
const LINEAR = String.raw`(?<!non[-\s]?)\blinear(?:\s+(?:analysis|solve|solution|step|run|statics?|geometry|one)\b|${ENDS})`;
const THE = String.raw`(?:the\s+|a\s+|an\s+)?`;
const IT = String.raw`(?:it|this|that|the\s+(?:plate|model|analysis|step|solve|run))`;
const TURN = String.raw`(?:t(?:ur|ru)n|sw(?:it|ti|i)ch|put|take)`;
const any = (...patterns: string[]) => new RegExp(patterns.map((p) => `(?:${p})`).join("|"), "i");

const OFF = any(
  String.raw`\b${TURN}\s+(?:off\s+${THE}${NAME}|${THE}${NAME}\s+(?:back\s+)?off)`,
  String.raw`\b(?:disable|deactivate|remove|drop|skip|ignore|without|no|stop\s+using)\s+${THE}${NAME}`,
  String.raw`\b(?:do\s+not|don['’]?t|never|not)\s+(?:\w+\s+){0,2}${THE}${NAME}`,
  String.raw`\b${NAME}\s*(?:[:=]\s*|\s+(?:to\s+|is\s+)?)(?:off|no|false|disabled)\b`,
  String.raw`\b(?:make|run|solve|keep|do)\s+${IT}\s+(?:as\s+)?${THE}${LINEAR}`,
  String.raw`\b(?:back|return|switch|change|go)\s+(?:back\s+|it\s+)?to\s+${THE}${LINEAR}`,
  String.raw`\b(?:use|want|run|do)\s+${THE}${LINEAR}`,
  String.raw`^\s*${LINEAR}`,
);
const ON = any(
  String.raw`\b${TURN}\s+(?:on\s+${THE}${NAME}|${THE}${NAME}\s+(?:back\s+)?on)`,
  String.raw`\b(?:enable|activate|use|include|add|apply|allow|consider|want|need|account\s+for|try)\s+${THE}${NAME}`,
  String.raw`\b${NAME}\s*(?:[:=]\s*|\s+(?:to\s+|is\s+)?)(?:on|yes|true|enabled|active)\b`,
  String.raw`\b(?:make|run|solve|do)\s+${IT}\s+(?:as\s+|with\s+)?${THE}${NAME}`,
  String.raw`\b(?:run|solve|rerun|re-run|repeat|redo)\s+(?:\w+\s+){0,2}with\s+${THE}${NAME}`,
  String.raw`^\s*(?:and\s+|now\s+|again\s+)?with\s+${THE}${NAME}`,
  String.raw`\bfollow\s+(?:the\s+|its\s+)?(?:plate['’]?s\s+)?(?:deformed\s+)?shape\b`,
  String.raw`^\s*${NAME}\s*(?:please)?\s*[.!]*\s*$`,
);
const NAMED = new RegExp(String.raw`\b${NAME}`, "i");
const LINEAR_NAMED = new RegExp(LINEAR, "i");
const ADVICE = /^\s*(?:should|shall|would|when|do\s+(?:i|we|you)\s+(?:need|have|want)|does\s+(?:it|this|the\s+\w+)\s+need|is\s+it\s+worth|is\s+there\s+(?:a|any)\s+(?:need|point|reason)|will\s+it\s+(?:matter|change|help))\b/i;
const STATE = /^\s*(?:is|are|was|were|does|did|do|has|have|will)\b/i;

/** Whether the answer scales with the load: "if I double the pressure does the stress double?", "does it scale with the load?". */
const LOAD = String.raw`(?:the\s+|my\s+)?(?:applied\s+)?(?:load(?:ing|s)?|pressure|force|displacement|travel)`;
const SCALES = any(
  String.raw`\b(?:doubl\w*|twice|tripl\w*|halv\w*)\s+${LOAD}\b`, String.raw`\b${LOAD}\s+(?:is\s+|were\s+|was\s+)?(?:doubled|halved|tripled)\b`,
  String.raw`\bscal\w*\s+(?:linearly\s+)?with\s+${LOAD}\b`, String.raw`\bproportional\s+to\s+${LOAD}\b`,
);
/** A question of whether it holds or fails at another load is the verdict's, not a question of scaling: "does it hold at twice the load?"
 * is never answered with a Yes that the answer scales (ADR-0099 amendment 12). */
const VERDICT = /\b(?:hold(?:s|ing)?|fail(?:s|ed|ure|ing)?|break(?:s|ing)?|crack(?:s|ed)?|surviv\w*|safe(?:ly)?|pass(?:es)?|strong\s+enough|margins?|ok(?:ay)?|good|fine|enough|adequate|acceptable|alright|all\s+right|take|carry|bear|support|handle|withstand\w*|cope\w*)\b/i;
/** What scales, or is asked of as if it did: a verdict asked in any verb ("does it make it to twice the load?") names none of these. */
const SCALING = /\b(?:scal\w*|bend(?:s|ing)?|proportional|linear\w*|stress\w*|strain\w*|deflect\w*|displacements?|mov\w*|sag\w*|stretch\w*|reactions?|failure\s+ind(?:ex|ices)|results?|answers?|numbers?|values?|everything|all|chang\w*|increas\w*|grow\w*|go(?:es)?\s+up|ris(?:e|es|ing)|same|happens?|mean|too|also|(?:doubl|halv|tripl)\w*\b[^]*\b(?:doubl|halv|tripl|twice|half)\w*|matters?|differences?|worse)\b/i;
/** A multiple of the load that gives a multiple of something is scaling, whatever the verb: "does twice the load bend it twice as far?". The second
 * is no level or margin of its own, "at twice the load with double to breaking". */
const GIVES_A_MULTIPLE = new RegExp(String.raw`(?<!(?<!\bout\s)\b(?:with|at|to|by|and|or|under|for|of|leaving|least|a|an)\s+)(?<![\d.,])\b(?:twice|half|halv\w*|doubl\w*|tripl\w*|(?:\d+(?:\.\d+)?|two|three|four)\s*(?:times|x|×)(?![\w]))(?!\s*(?:(?:of|the|this|that|its|my)\s+)*(?:applied\s+)?(?:load|pressure))`, "i");
/** Whether the part gives in, or makes it, in any other word: a question of holding, which the solve's being linear is no answer to. "Yield" with
 * what it gives behind it ("yield twice the stress") is to give. */
const GIVES_IN = /\b(?:give(?:s|n)?\s+(?:way|out|in)|mak(?:e|es)\s+it(?!\s+(?:bend|move|sag|stretch|deflect|worse|grow|twice|double|half|\d))|last(?:s|ed)?|resist\w*|endur\w*|toler\w*|sustain\w*|snap\w*|ruptur\w*|crush\w*|shatter\w*|splinter\w*|split\w*|tear\w*|collaps\w*|buckl\w*|delaminat\w*|damag\w*|destroy\w*|ruin\w*|kill\w*|yield(?:s|ed|ing)?(?!\s+(?:twice|double|half|triple|\d|(?:two|three|four)\s+times|linear|proportional|the\s+same|an?\s+(?!lot|bit|little)))|too\s+much|overload\w*|allowed|permitted|stand(?:s)?(?:\s+up)?|up\s+to\s+(?=twice|double)|separat\w*|(?:leav|keep|hav)\w*\b[^]*\bstrength|in\s+hand|(?:to\s+)?spare)\b/i;
/** What scales, by name: scaling itself, or a value of the result. A question that names one is of scaling, and the words above are then of that
 * value ("does the stress split evenly at twice the load?"), unless the part itself is what gives in. */
const NAMES_SCALING = /\b(?:scal(?:e[ds]?|ing)|proportional\w*|linear\w*|stress\w*|strain\w*|deflect\w*|displacements?|reactions?|ind(?:ex|ices)|ratios?|results?|answers?|numbers?|values?|patterns?|strength\s+(?:stay|remain|chang|the\s+same)\w*)\b/i;
const PART_GIVES_IN = /\b(?:it|(?:the|this|my|our)\s+(?:part|coupon|plate|specimen|laminate|strip|wing|skin|spar)|(?:a|the|any|every)\s+pl(?:y|ies)|load)\s+(?:(?:still|ever|just|then|really|simply)\s+)?(?:give(?:s)?\s+(?:way|out|in)|make(?:s)?\s+it|snap|ruptur|crush|shatter|splinter|split|tear|collaps|buckl|delaminat|destroy|ruin|kill|separat)/i;
const scaling = (text: string): boolean => {
  const said = text.replace(/\b(?:the\s+)?applied\s+displacement\b/gi, "the load"), named = NAMES_SCALING.test(said.replace(SCALES, " "));
  return !(named ? PART_GIVES_IN : GIVES_IN).test(said) && (SCALING.test(said) || GIVES_A_MULTIPLE.test(said.replace(SCALES, " the load ")));
};
/** A value asked for at another load ("what is the largest stress with double the load?") is not a question of scaling either, unless it asks
 * what happens or how much a value goes up (ADR-0099 amendment 22). */
const VALUE_ASKED = /\b(?:what(?!\s+(?:happens?|if|about|would\s+happen|changes?)\b)|which|where|how\s+(?:much|big|large|high|far))\b/i;
const GROWS = /\b(?:go(?:es)?\s+up|increas\w*|chang\w*|grow\w*|scal\w*|ris(?:e|es|ing)|proportional)\b/i;
/** A share of the load a followed plate's deflection is asked at: "at half the load", "at 50 % of the load", "at 30%". */
const OF_LOAD = String.raw`\s+(?:of\s+)?(?:the\s+)?(?:applied\s+)?(?:load(?:ing)?|pressure|force)\b`;
const LEVEL = new RegExp(String.raw`\b(?:at|for|under)\s+(?:(half)${OF_LOAD}|(a\s+quarter)${OF_LOAD}|(\d+(?:\.\d+)?)\s*(?:%|percent|per\s+cent)(?:${OF_LOAD})?)`, "i");
const MOVES = /\b(?:deflection|displacement|deflect\w*|moves?|sag\w*)\b/i;

/** The share of the load a message names, or null. */
export function levelAsked(text: string): number | null {
  const found = LEVEL.exec(text);
  if (!found || !MOVES.test(text)) return null;
  return found[1] ? 0.5 : found[2] ? 0.25 : Number(found[3]) / 100;
}

/** What a message asks of the switch, or null. `question` says the message asks rather than tells (`isQuestion` of the chat's routes):
 * a question never sets the switch. `followed` says the result on the page is a followed one, whose deflection at a share of the load
 * can be read. "What is nonlinear geometry?" is the glossary's, read before this. */
export function followedAsked(text: string, question: boolean, followed = false): FollowedAsk | null {
  const named = NAMED.test(text);
  if (question) {
    if (SCALES.test(text) && scaling(text) && !VERDICT.test(text) && !(VALUE_ASKED.test(text) && !GROWS.test(text))) return "scales";
    if (followed && levelAsked(text) !== null) return "level";
    if (!named && !LINEAR_NAMED.test(text)) return null;
    if (ADVICE.test(text)) return named ? "advice" : null;
    if (STATE.test(text)) return named ? "is-on" : "is-linear";
    return null;
  }
  if (OFF.test(text)) return "off";
  if (ON.test(text)) return "on";
  return null;
}

/** Whether a question of a load changed asks for just what a linear solve decides. A page that says "Yes: the solve is linear" to "is the strain too much
 * at twice the load?" says yes to the strain being too much, so a yes or a no is said only where the whole question is one of the forms here,
 * and any other question is told that the solve is linear with neither. "exact" asks whether a value goes as the load does, "grows" only
 * whether it moves the way the load does, which is so of a followed shape too. */
const MANY = String.raw`(?:twice|double|half|triple|\d+(?:\.\d+)?\s*(?:times|x|×)|(?:two|three|four|five|ten)\s+times)`, CHANGES_IT = String.raw`(?:doubl|halv|tripl)(?:e[sd]?|ing)`;
const ITS_LOAD = String.raw`(?:${LOAD}|(?:the\s+)?pull)`, A_VALUE = String.raw`(?:(?:the|its|every|each|all|my|largest|highest|biggest|peak|maximum|max|ply|total|tip|end|grip|tsai-hill|other)\s+)*(?:it|everything|stress(?:es)?|strains?|deflections?|displacements?|movements?|reactions?(?:\s+force)?|force|peak|failure\s+ind(?:ex|ices)|index|results?|answers?|values?|numbers?)(?:\s+(?:in\s+(?:the\s+|each\s+|every\s+)?(?:pl(?:y|ies)(?:\s+\d+)?|coupon|plate|fib(?:re|er)s?|matrix)|and\s+(?:the\s+)?(?:strains?|stress(?:es)?|displacements?|deflections?)))*`;
const LOAD_CHANGED = String.raw`(?:(?:(?:i|we|you)\s+)?(?:(?:use|apply|pull\s+with|put|have)\s+(?:on\s+)?)?${MANY}\s+${ITS_LOAD}|(?:i|we|you)\s+${CHANGES_IT}\s+${ITS_LOAD}|${ITS_LOAD}\s+(?:is\s+|were\s+|was\s+|gets\s+)?${CHANGES_IT}|${CHANGES_IT}\s+${ITS_LOAD})`;
const TAIL = String.raw`(?:\s+(?:too|as\s+well|also|linearly|exactly|then|please|with\s+it|accordingly|by\s+the\s+same(?:\s+(?:factor|amount|ratio))?|in\s+the\s+same\s+(?:way|ratio|proportion)))*`;
const WHEN = String.raw`(?:if|when|at|with|under|for|by|up\s+to|once)\s+`, ASKS = String.raw`(?:(?:and|so|then|now|ok|okay|please)\s+)*(?:does|do|did|will|would|is|are|should|can|could)\s+`;
const EXACT = String.raw`(?:(?:be\s+)?${CHANGES_IT}|(?:be\s+)?${MANY}(?:\s+(?:as\s+(?:much|high|large|big|far)|the\s+(?:size|value)))?|scale(?:s|d)?(?:\s+(?:up|down|linearly))*(?:\s+to(?=\s+${MANY}))?(?:\s+with\s+${ITS_LOAD})?|(?:be\s+)?(?:(?:directly|linearly)\s+)?proportional(?:\s+to\s+${ITS_LOAD})?|(?:be\s+|still\s+)?linear(?:\s+(?:in|with)\s+${ITS_LOAD})?)`;
const GROWS_TOO = String.raw`(?:go(?:es)?\s+up|increases?|rises?|grows?|get\s+(?:bigger|larger|higher)|be\s+(?:bigger|larger|higher)|change|make\s+(?:a|any)\s+difference)`, FALLS_TOO = String.raw`(?:go(?:es)?\s+down|decreases?|falls?|drops?|get\s+(?:smaller|lower)|be\s+(?:smaller|lower)|change|make\s+(?:a|any)\s+difference)`;
const GIVES = String.raw`(?:gives?|means?|causes?|makes?|produces?|yields?|comes?\s+out\s+at|leads?\s+to|brings?)\s+${MANY}(?:\s+(?:as\s+(?:much|high|large|big)|${A_VALUE}))?|${CHANGES_IT}\s+${A_VALUE}|(?:bend|move|stretch|strain|stress|deflect)s?\s+(?:it|the\s+(?:coupon|plate|strip|part))\s+${MANY}\s+as\s+(?:much|far)`;
const forms = (asks: string): RegExp => new RegExp(String.raw`^\s*(?:${ASKS}${A_VALUE}\s+${asks}${TAIL}(?:\s*,?\s*(?:${WHEN})?${LOAD_CHANGED})?|(?:${WHEN})?${LOAD_CHANGED}\s*,?\s*${ASKS}${A_VALUE}\s+${asks}${TAIL})\s*(?:,?\s*(?:please|then|too))?\s*[?.!]*\s*$`, "i");
const EXACT_ASKED = forms(EXACT), GROWS_ASKED = forms(GROWS_TOO), FALLS_ASKED = forms(FALLS_TOO), MATTERS = new RegExp(String.raw`^\s*${ASKS}it\s+matter\s+(?:${WHEN})?${LOAD_CHANGED}\s*[?.!]*\s*$`, "i"), BENDS_MORE = new RegExp(String.raw`^\s*${ASKS}${LOAD_CHANGED}\s+(?:make\s+(?:it|the\s+(?:coupon|plate|strip|part))\s+)?(?:bend|move|stretch|strain|stress|deflect)s?\s+(?:it\s+)?more${TAIL}\s*[?.!]*\s*$`, "i"), GIVES_ASKED = new RegExp(String.raw`^\s*${ASKS}${LOAD_CHANGED}\s+(?:${GIVES})${TAIL}\s*[?.!]*\s*$`, "i");
/** By how much each multiple a question names changes a value, in the order they stand. */
const multiples = (text: string): number[] => [...text.matchAll(/\b(twice|doubl\w*|half|halv\w*|tripl\w*|(\d+(?:\.\d+)?|two|three|four|five|ten)\s*(?:times|x|×))/gi)].map(([, said, count]) => (
  count ? { two: 2, three: 3, four: 4, five: 5, ten: 10 }[count.toLowerCase()] ?? Number(count) : /^(?:twice|doubl)/i.test(said) ? 2 : /^hal/i.test(said) ? 0.5 : 3));
export function scalingAsked(text: string): "exact" | "grows" | null {
  const named = multiples(text), same = named.every((value) => value === named[0]);
  if (!same) return null; // "does the stress triple if I double the load?"
  if (EXACT_ASKED.test(text) || GIVES_ASKED.test(text)) return "exact";
  if (MATTERS.test(text)) return "grows";
  const by = named[0] ?? 1;
  return (by > 1 && (GROWS_ASKED.test(text) || BENDS_MORE.test(text))) || (by < 1 && FALLS_ASKED.test(text)) ? "grows" : null;
}

/** What the chat answers, and what the switch becomes (null when the message changes nothing). */
export type FollowedAnswer = { title: string; lines: string[]; set: boolean | null; problem?: boolean };

/** A share of the thickness, in two figures: "3.2 times" or "0.12 of". */
const share = (ratio: number): string => (ratio >= 1 ? `${Number(ratio.toPrecision(2))} times` : `${Number(ratio.toPrecision(2))} of`);
const HOW = "Say “turn on nonlinear geometry”, or tick it in the Analysis step.";

export function followedAnswer(ask: FollowedAsk, form: StudioForm, fields: Fields | null, print: (value: number) => string, text = ""): FollowedAnswer {
  const plate = form.test === PLATE_TEST, on = followsShape(form);
  if (ask === "scales") { // whether the answer scales with the load: yes for a linear solve, no once the shape is followed
    const asked = scalingAsked(text), another = asked === null && !/^\s*how\b/i.test(text) ? ["This says nothing of whether the part holds there. For that, ask whether it holds at that load."] : [];
    return plate && on ? { title: asked === "exact" ? "No: with nonlinear geometry it does not scale" : "With nonlinear geometry it does not scale", set: null,
      lines: ["The plate stiffens as it deflects, so doubling the load does not double a displacement or a stress. Change the load and run again for its answer."] }
      : { title: asked === null ? "The solve is linear" : "Yes: the solve is linear", lines: ["Every displacement and stress scales with the load, and the failure index with it.", ...another], set: null };
  }
  if (ask === "level") {
    const curve = fields?.summary.followed, asked = levelAsked(text);
    if (!fields || !curve || asked === null) return { title: "No load levels in this result", lines: ["A run with nonlinear geometry keeps the deflection at every load level."], set: null };
    const unit = curve.curve.unit, node = curve.curve.label.split(".").pop();
    const at = curve.fractions.findIndex((f) => Math.abs(f - asked) < 1e-9);
    const percent = (f: number) => `${Number((100 * f).toPrecision(3))} %`;
    if (at >= 0) return { title: `${print(Math.abs(curve.curve.values[at]))} ${unit} at ${percent(asked)} of the load`, set: null,
      lines: [`The displacement at node ${node}, where it is largest at the full load, with nonlinear geometry. A linear solve gives ${print(Math.abs(curve.curve.linear[at]))} ${unit} there.`] };
    const near = curve.fractions.map((f, i) => ({ f, i })).sort((a, b) => Math.abs(a.f - asked) - Math.abs(b.f - asked)).slice(0, 2).sort((a, b) => a.f - b.f);
    return { title: `No load level at ${percent(asked)}`, set: null,
      lines: [`The load rose in ${curve.fractions.length} levels. The nearest are ${near.map(({ f, i }) => `${percent(f)} (${print(Math.abs(curve.curve.values[i]))} ${unit})`).join(" and ")}, at node ${node}.`] };
  }
  if (!plate) { // a coupon pulled along its length has no switch, said in one line with why
    if (ask === "on" || ask === "advice") return { title: ask === "on" ? "Not applied" : "No: not on a coupon", lines: [FOLLOWED_WORDS.coupon], set: null, problem: ask === "on" };
    if (ask === "off") return { title: "The solve is already linear", lines: [FOLLOWED_WORDS.off], set: null };
    return { title: ask === "is-on" ? "No, the solve is linear" : "Yes, the solve is linear", lines: [FOLLOWED_WORDS.off, FOLLOWED_WORDS.coupon], set: null };
  }
  switch (ask) {
    case "on": return on ? { title: "Nonlinear geometry is already on", lines: [FOLLOWED_WORDS.on], set: null }
      : { title: "Nonlinear geometry is on", lines: [FOLLOWED_WORDS.on], set: true };
    case "off": return on ? { title: "Nonlinear geometry is off", lines: [FOLLOWED_WORDS.off], set: false }
      : { title: "The solve is already linear", lines: [FOLLOWED_WORDS.off], set: null };
    case "is-on": return { title: on ? "Yes, nonlinear geometry is on" : "No, the solve is linear", lines: [on ? FOLLOWED_WORDS.on : FOLLOWED_WORDS.off, ...(on ? [] : [HOW])], set: null };
    case "is-linear": return { title: on ? "No, nonlinear geometry is on" : "Yes, the solve is linear", lines: [on ? FOLLOWED_WORDS.on : FOLLOWED_WORDS.off], set: null };
    case "advice": {
      const unit = fields?.labels.length ?? "";
      const followed = fields?.summary.followed ?? null;
      if (fields && followed) { // the result on the page is a followed one: what following the shape changed
        const linear = followed.linear;
        const changed = linear.change_percent !== null && linear.change ? `${print(linear.change_percent)} % ${linear.change} than` : "the same as";
        return { title: "It is on, and this result has it", set: null,
          lines: [`Largest displacement ${print(fields.summary.max_displacement.value)} ${unit}, ${changed} the ${print(Math.abs(linear.largest))} ${unit} of a linear solve of the same plate.`] };
      }
      const deflection = fields?.summary.deflection ?? null;
      if (deflection) { // a linear result on the page: how far it leaves its plane against its thickness, both the package's
        const yes = deflection.past_linear;
        return { title: `${yes ? "Yes" : "No"}: it deflects ${share(deflection.ratio)} its thickness`, set: null,
          lines: [`Largest displacement out of its plane ${print(deflection.value)} ${unit}, thickness ${print(deflection.thickness)} ${unit}, in the linear result on the page.`,
            yes ? "Past about half the thickness the stretch of the plate's middle carries part of the load, and a linear solve overstates the deflection."
              : "Below about half the thickness a linear solve holds.",
            ...(yes && !on ? [HOW] : [])] };
      }
      return { title: "When it deflects more than about half its thickness", set: null,
        lines: ["The stretch of the plate's middle then carries part of the load, and a linear solve overstates the deflection.",
          on ? "It is on now." : "It is off now: run the analysis, then ask again, and the deflection is compared with the thickness."] };
    }
  }
}
