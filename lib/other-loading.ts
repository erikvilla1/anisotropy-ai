/** Whether a question asked beside a coupon's result is asked of another kind of loading than the one it was solved in: "does it hold in
 * compression?" beside a pull. A result judges its own loading alone, so the chat answers none other from it (ADR-0099 amendment 20). A word
 * of loading that says how a ply fails ("does it fail in shear?"), which stress is meant ("the largest stress in compression") or what state
 * a ply is in ("which plies are in compression?") names no other loading, and neither does the result's own said back. Pure: it reads words. */

/** What is named, as it is said back, and the loadings of a result it is no other of. `mode`: a way a ply fails too. */
type Kind = { name: string; own: string[]; mode: boolean; said: RegExp };
const OF_A_STRESS = String.raw`(?!\s+(?:stress|strain|strength|modul|allowable|limit|side|face|half|surface|zone|region|pl(?:y|ies)\b|layer|fail|crack|mode|index|direction|component))`;
const KINDS: Kind[] = [
  { name: "compression", own: ["compression"], mode: true, said: new RegExp(String.raw`\b(?:compression|compressive)\b${OF_A_STRESS}|\bcompress(?:ed|ing)?\b|\bsque+z(?:ed?|ing)\b|\bsquash(?:ed|ing)?\b|\bcrush(?:ed|ing)?\b`, "i") },
  // the nose of a bending test is pushed; "push the load to 30 kN" and "push it to 30 kN" raise the load
  { name: "compression", own: ["compression", "bending"], mode: false, said: /\bpush(?:ed|es|ing)?\b(?!\s+(?:(?:the|that|its)\s+(?:load|force|pull|limit)|(?:it\s+)?(?:up\s+)?to\b))/i },
  { name: "tension", own: ["tension"], mode: true, said: new RegExp(String.raw`\b(?:tension|tensile)\b${OF_A_STRESS}`, "i") },
  { name: "tension", own: ["tension", "shear"], mode: false, said: /\bpull(?:ed|ing)\b|\b(?:pull|stretch)\s+(?:it|this|on\s+it|the\s+(?:coupon|specimen|ends?|strip|sample|laminate))\b|\bstretched\b/i },
  { name: "bending", own: ["bending"], mode: false, said: new RegExp(String.raw`\b(?:bending|flexure|flexural)\b${OF_A_STRESS}|\b(?:bent|flexed)\b|\b(?:bend|flex)\s+(?:it|this|the\s+\w+)\b`, "i") },
  { name: "shear", own: ["shear"], mode: true, said: new RegExp(String.raw`\bshear\b${OF_A_STRESS}(?!-)|\bsheared\b`, "i") },
  { name: "torsion", own: [], mode: false, said: /\btorsion(?:al)?\b|\btwist(?:ed|ing|s)?\b|\btorque\w*\b/i },
  { name: "an impact", own: [], mode: false, said: /\bimpact(?:s|ed)?\b|\b(?:is|gets?|it['’]s|was|a)\s+(?:hit|struck)\b|(?<!\b(?:loads?|force|stress)\s)\bdropped\s+(?:on|onto)\b|\bif\s+(?:i|we|you)\s+drop\s+(?:it|this|a|an|the\s+(?!load|force|pull))\b|\bshock\b/i },
  { name: "a repeated load", own: [], mode: false, said: /\bfatigue\b|\bcyclic\w*\b|\bcycl(?:es?|ed|ing)\b|\brepeated(?:ly)?\b|\bvibrat\w*\b/i },
  { name: "a pressure", own: [], mode: false, said: /\bpressur(?:e|es|ised|ized)\b/i },
  { name: "buckling", own: [], mode: false, said: /\bbuckl(?:es?|ed|ing)\b/i },
  { name: "a load across it", own: [], mode: false, said: /\bsideways\b|\bside\s+loads?\b|\b(?:pull|load|stretch|push|hold|surviv|strong)\w*\s+(?:it\s+)?(?:enough\s+)?(?:across(?!\s+(?:the\s+)?(?:top|bottom|left|right|upper|lower|(?:its\s+)?(?:whole|full))\b)|transverse(?:ly)?)\b|\b(?:hold|surviv|strong)\w*\s+(?:enough\s+)?in\s+the\s+transverse\s+direction\b|\btransverse\s+(?:load|pull|tension|compression)\b(?!\s+(?:stress|strain|strength|fail|crack))|\bout[\s-]of[\s-]plane\s+(?:load|force|pull)/i },
];
/** The loadings the coupon page has no run for. */
const NO_RUN = new Set(KINDS.filter((kind) => !kind.own.length).map((kind) => kind.name));

/** A question of whether the part bears it. */
const HOLDS = /\b(?:holds?|holding|held|surviv\w+|withst\w+|resists?|safe(?:ly)?|strong(?:er)?|ok(?:ay)?|fine|good|pass(?:es)?|cope|handle|stand|takes?|carr(?:y|ies)|bears?|support|enough|make\s+it)\b/i;
/** A question of one number of the whole part: how much it bears, or how stiff it is. */
const WHOLE = /\b(?:loads?|strength|force|modulus|stiffness|margins?|(?:safety|reserve|load)\s+factor|factor\s+of\s+safety|strength\s+ratio)\b/i;
const FAILS = /\b(?:fail\w*|break\w*|broke\w*|crack\w*|gives?\s+(?:out|way)|goes?\s+first)\b/i;
/** Of one ply, fibre or place, or of a stress: a word of loading there is its state or its part of the stress. */
const OF_A_PLACE = /\b(?:pl(?:y|ies)|layers?|laminas?|fib(?:re|er)s?|matrix|elements?|nodes?|where|surface|face)\b/i;
const ONE_PLY = /\bpl(?:y|ies)\s+\d|\bfib(?:re|er)s?\b|\bmatrix\b/i;
const OF_A_VALUE = /\b(?:stress(?:es)?|strains?|ind(?:ex|ices))\b/i;
/** The words of a setup or of a test, not of what this result bears. */
const OF_A_SETUP = /\b(?:to|and|i|we|you)\s+(?:run|solve|test|model|set\s+up)\b|\ba\s+(?:good|better|valid|suitable)\s+(?:test|check|choice|way)\b|\bsetup\b/i;

/** Ways a ply fails in its own plane named together: "does it fail in tension, compression or shear?" asks of each as "in shear" does. */
const PAIRED = /\bin\s+(?:either\s+)?(?:(?:tension|compression|shear)(?:\s*,\s*(?:or\s+)?|\s+or\s+))+$/i;
/** "What load does the bottom edge carry in x?", "does the support push in x?", "why does it carry load in x?": a reaction of the case solved. */
const OF_A_REACTION = /\b(?:edges?|clamps?|supports?|grips?|fixtures?|held\s+ends?)\s+(?:(?:also|still|then|to)\s+)?(?:carr(?:y|ies)|push(?:es)?|pulls?|press(?:es)?|takes?|reacts?)\b|\b(?:what|how\s+much)\s+(?:load|force)\s+(?:does|do|will)\s+the\s+(?:\w+\s+)?(?:edge|clamp|support|grip|fixture)s?\s+(?:hold|bear|resist)\b|^\s*why\s+(?:does|do)\s+(?:it|this|the\s+plate)\s+carry\b/i;
const CASE_NAMED = /\b(?:if|when|while|once|under|with|during|after)\b/i;
const ofAReaction = (text: string): boolean => OF_A_REACTION.test(text) && !CASE_NAMED.test(text);
/** "Does it hold without the bending?", "does it hold with bending excluded?": the case solved, where the result holds none of it. Read only
 * where it is the whole question, so that no other case beside it is lost; "without bending" may ask whether it bends, and is not read. */
const LEFT_OUT = /^\s*(?:(?:and|so|but|then)\s+)?(?:does|do|will|would|is|can|could)\s+(?:it|this|that|the\s+\w+)\s+(?:still\s+)?(?:hold|fail|break|survive|(?:be\s+)?(?:safe|ok|okay|fine|strong\s+enough))\s+(?:without\s+the\s+(bending|compression|tension)|with\s+(?:the\s+)?(bending|compression|tension)\s+(?:excluded|ignored|left\s+out|taken\s+out))\s*[?.!]*\s*$/i;
/** Whether a question is only of the loading solved, with one the result holds none of left out. */
export const leavesOut = (text: string, own: readonly string[], flat: boolean): boolean => { const said = LEFT_OUT.exec(text), name = (said?.[1] ?? said?.[2])?.toLowerCase(); return !!name && !own.includes(name) && outOfIt(name, own, flat); };
/** The loading a question names that the result was not solved in, or null: `own` are the result's: a coupon's one ("tension", "bending"),
 * or each a plate holds. `flat` says its laminate is symmetric, so that a pull or a push along it bends nothing. */
export function otherLoading(text: string, own: readonly string[], flat = false): string | null {
  if (ofAReaction(text) || OF_A_SETUP.test(text) || leavesOut(text, own, flat)) return null;
  for (const kind of KINDS) {
    const said = own.includes(kind.name) || kind.own.some((name) => own.includes(name)) ? null : kind.said.exec(text);
    if (!said) continue;
    const before = text.slice(0, said.index), under = /\b(?:under|if|when|while|once|with|during|after)\s+(?:[\w-]+\s+){0,3}$/i.test(before);
    if (kind.name === "buckling") return kind.name;
    // "does it fail in shear?" asks the way it fails, "does ply 3 hold in shear?" too; "at 16 kN in compression" says the load's own way
    const way = kind.mode && (/\bin\s+(?:pure\s+)?(?:[\w-]+\s+)?$/i.test(before) || PAIRED.test(before));
    if (way && (FAILS.test(text) || ONE_PLY.test(text)) && !/\d\s*[a-z]+\s+in\s+(?:pure\s+)?$/i.test(before) && !/\bfailure\s+(?:load|force)\b/i.test(text)) continue;
    if (HOLDS.test(text) || under && FAILS.test(text)) return kind.name;
    if (OF_A_VALUE.test(text) || OF_A_PLACE.test(text)) { if (kind.mode ? under && !OF_A_PLACE.test(text) : under || FAILS.test(text) || /\bin\s+(?:[\w-]+\s+)?$/i.test(before)) return kind.name; continue; }
    if (FAILS.test(text) || WHOLE.test(text) && /\b(?:in|under|as|for|with|to|if|when|of)\s+(?:[\w-]+\s+){0,3}$/i.test(before)) return kind.name;
  }
  return null;
}

/** A loading a pull or a push along a symmetric laminate holds nothing of: bending, and the other of the two. */
const outOfIt = (name: string, own: readonly string[], flat: boolean): boolean => flat && own.length === 1 && (own[0] === "tension" || own[0] === "compression") && (name === "bending" || name === "tension" || name === "compression");

/** The load turned round, or along another axis than the one load a plate was solved with: "does it hold if I pull it along x?" beside a pull
 * along y. A direction is the load's only where it stands right behind the pulling or the load: a support, a size, a movement or a reaction
 * "in x" names no load, and neither does "no load along x". */
const LOADED = String.raw`(?:\b(?:(?:pull|push|stretch|press|squeez|compress|carr)\w*|loaded|loading|load(?=\s+(?:it|this|the)\b))(?<!\b(?:no|not|nothing)\s+\w+)|\b(?:holds?|bears?)|\b(?:with|under|if|when|once|by|for|reverse|at|times|half|twice)\s+(?:(?:a|an|the|this|that|its|same)\s+)*(?:loads?|pull|force|pressure))`;
const BETWEEN = String.raw`(?:\s+(?:it|this|that|the\s+(?:plate|part|coupon|panel|laminate|model|load|force|pull)|is|was|were|goes|acts|acting|applied|carried|only|instead|with|to|at|by|of|a|load|force|pull|times|twice|half|\d[\d.,]*(?:\s*[kM]?N\b)?))*`;
const TURNED = new RegExp(String.raw`\b(?:load|loading|pull|push|force|pressure|it)\s+(?:is\s+|was\s+|were\s+|gets?\s+)?reversed\b|\brevers(?:e|ed|ing)\s+(?:(?:the|this|that|a)\s+)?(?:load|loading|pull|push|force|pressure|direction)\b|${LOADED}${BETWEEN}\s+(?:(?:in|from)\s+)?(?:the\s+)?(?:other\s+way|opposite\s+(?:way|direction|sense))\b`, "i");
const ALONG = new RegExp(String.raw`${LOADED}${BETWEEN}\s+(?:along|in)\s+(?:the\s+)?([-+−]?[xyz])\b(?!\s*=)((?:[\s-]+direction)?(?:\s*(?:,|and|or|then)\s*(?:(?:along|in)\s+)?(?:the\s+)?[-+−]?[xyz]\b)*)`, "gi");
export function otherDirection(text: string, axis: "x" | "y" | "z" | null, sign: 1 | -1 | 0 = 0): string | null {
  if (ofAReaction(text) || OF_A_SETUP.test(text) || OF_A_VALUE.test(text) || OF_A_PLACE.test(text) || !(HOLDS.test(text) || FAILS.test(text) || WHOLE.test(text))) return null;
  if (TURNED.test(text)) return "the load the other way";
  const said = [...text.matchAll(ALONG)].flatMap((found) => [found[1], ...(found[2].replace(/direction/gi, "").match(/[-+−]?\b[xyz]\b/gi) ?? [])]).map((written) => written.toLowerCase().replace("−", "-"));
  // the other axis, or its own with the other sign where one is written
  const other = axis && said.find((written) => !written.endsWith(axis) || (sign !== 0 && written.length > 1 && (written[0] === "-") !== (sign < 0)));
  return other ? `a load along ${other.replace("+", "")}` : null;
}

/** What is said of a loading named that no run of the page is of; null where each has one. A plate is loaded as the engineer sets it. */
const NO_PLATE_RUN = new Set(["torsion", "an impact", "a repeated load", "buckling"]);
export function noRunLine(named: readonly string[], plate = false): string | null {
  if (plate) {
    const none = named.filter((name) => NO_PLATE_RUN.has(name));
    return none.length ? `A plate is solved here once and slowly, for the supports and loads set on it: there is no run for ${none.join(" or ")}.` : null;
  }
  const none = named.filter((name) => NO_RUN.has(name));
  return none.length ? `The coupon page runs tension, compression, in-plane shear and bending, once and slowly: it has no run for ${none.join(" or ")}.` : null;
}
