/** What a message asks to work on (ADR-0124): a section of the workspace (FEA, CAD, Laminate) or a kind of FEA work (a coupon test, a
 * wing), and whether it asks to start it or only asks about it. Fixed words, no model, so the same message is read the same way on the
 * start screen and in every section's chat. "What is a coupon test?" names a coupon but starts nothing; "I want to test some coupons",
 * "coupon testing", "ABD of [0/90]s" or "Laminate" start one: a statement that names the work asks for it. Pure, so `tests/work-intent.test.ts` runs it in Node. */

import { privateAsked, type PrivateTopic } from "./chat-private";

export type WorkTarget = "coupon" | "wing" | "fea" | "laminate" | "cad";
export type Intent = { target: WorkTarget; start: boolean };

/** The words of each target, the most specific first: a coupon's or a wing's words win over FEA's, and the laminate's are the words of
 * a laminate problem, not "laminate" alone, which every coupon's layup is. */
const WORDS: readonly [WorkTarget, RegExp][] = [
  ["coupon", /\b(coupons?|dog-?bones?|open[- ]hole|unnotched|(tension|tensile|compression|shear|bending) (tests?|testing|specimens?)|(three|four|3|4)[- ]point bend(ing)?|bend[- ]?test(s|ed|ing)?|flexur(e|al) tests?|d3039|d5766|d6641|d3518|d7264|d638)\b/i],
  ["wing", /\b(wings?|spar caps?|wing box|airfoils?|aerofoils?)\b/i],
  // a bending coupon said by how it is held and loaded (ADR-0124 amendment 2): after the wing's words, so a spar on two supports stays a wing's
  ["coupon", /\b((on|over|across|between) (two|2) (rollers|supports)|loading[- ]nose)\b/i],
  ["laminate", /\b(laminate (response|problem|theory|section|workspace|calculator|tool)|abd( matri(x|ces))?|classical lamination|clt|hand calc(ulation)?s?|homework)\b/i],
  ["cad", /\b(cad|solidworks|step file|draw (a|the) (part|shape|geometry))\b/i], // not "sketch": the coupon has one on the page
  ["fea", /\b(fea|finite elements?|calculix|abaqus|ansys)\b/i],
];

const GRIPPED = /\b(?:(?:between|in) (?:the |its |their )?(?:grips|end tabs|tabs)|gau?ge[- ](?:length|section))\b/i;

/** A strip told by its layup and its pull alone ("a 36 mm wide laminate, [45/0/-45/90]2s, pulled with 10 kN"), or the tension modulus of
 * one (ADR-0124 amendment 6). A plate, a panel or a beam, one held at its edges, bent, sheared or under a load per unit width, is not one. */
const LAID_UP = /\[[-+±]?\d[^\[\]]*\/[^\[\]]*\]|\[[-+±]?\d+\]\s*_?\d/;
const PULLED = /\b(?:pull(?:s|ed|ing)?|tension|tensile|stretch(?:es|ed|ing)?|tugged|first[- ]ply|first crack)\b/i;
const HELD_OTHERWISE = /\b(?:plates?|panels?|skins?|sheets?|shells?|tubes?|beams?|edges?|walls?|holes|cl(?:amp|map)\w*|fix(?:ed|es)?|held|hold|ends?|left|right|damage\w*|snaps?|breaks? (?:apart|in two)|cantilever\w*|(?:simply[- ])?supported|sticks? out|pressure|bend(?:ing|s)?|bent|twist\w*|moments?|torque|shear(?:ed)?|buckl\w*|compress\w*|heated|cooled|temperature|N[xy]{1,2}|bond\w*|impact)\b|\b(?:N|kN|lbf?|kips?)\s*\/\s*(?:mm|m|in)\b/i;
export const pulledStrip = (said: string): boolean => LAID_UP.test(said) && PULLED.test(said) && !HELD_OTHERWISE.test(said.replace(/\b(?:in-plane\s+)?shear\s+(?:modulus|strength|stiffness)\b|\b(?:the\s+)?(?:hole['’]s\s+edges?|edges?\s+of\s+(?:the|its|a)\s+hole)\b|\b(?:beside|by|at)\s+the\s+hole\b/gi, " "));

/** A section's or a kind's own name, said alone or nearly so ("Laminate", "CAD please", "coupon testing"): a pick. */
const NAMES: readonly [WorkTarget, RegExp][] = [
  ["laminate", /\blaminates?\b/i],
  ["coupon", /\bcoupons?\b/i],
  ["wing", /\bwings?\b/i],
  ["cad", /\bcad\b/i],
  ["fea", /\bfea\b/i],
];

/** A message that opens as a question, or ends as one. */
const QUESTION = /^\s*(what|why|how|when|where|which|who|whose|is|are|was|were|does|do|did|should|would|could|will|explain|define|describe|tell me about|difference)\b|\?\s*$/i;
/** Words that ask for the work itself, inside a question: "can you set up a coupon?" starts one, "what is a coupon?" does not. */
const ASKS_FOR = /\b(can you|could you|can we|can i|please|help me|set (it )?up|setup|start|begin|switch|go to|move to|open|take me)\b/i;

const words = (text: string): number => text.trim().split(/\s+/).filter(Boolean).length;

/** A problem stated with its numbers (ADR-0124 amendment 2): two or more values written with a unit of length, force, stress or
 * stiffness. At the start, where nothing is set up yet, such a message asks for the work it names though it ends by asking what to
 * expect: "a strip 80 mm long on supports 60 mm apart, pushed with 50 N: how far does it deflect?" is a problem to set up, not a question
 * about bending. A section's own chat keeps `readIntent`'s rule, so a question there with numbers in it opens nothing. */
const STATED_VALUE = /\d(?:[\d.,]*\d)?\s*(?:mm|cm|m|in|inch(?:es)?|"|n|kn|lbf?|kip|kpa|mpa|gpa|pa|psi|ksi|msi)\b/gi;
export const statesValues = (text: string): boolean => (text.match(STATED_VALUE) ?? []).length >= 2;

/** A stepped patch repair's own words (ADR-0135): a patch, bonded, scarf or step-lap repair, a repair patch, a stepped or scarf patch,
 * a scarf joint. Read at the FEA start and on the start screen only: the repair has a page and no chat yet, so the other sections' chats
 * and the model are not taught the word until its chat is built. A step-lap joint is a bonded joint's since ADR-0184 amendment 3, unless
 * what it mends is said (`LAP` beside `MENDS`). */
const REPAIR = /\b((patch|bonded|scarf|flush|external|step(ped)?([- ]lap)?) repairs?|repair patch(es)?|(bonded|stepped|step|scarf|external) patch(es)?|scarf joints?)\b/i;
/** A lap's or a scarf's words, and the words of something mended: said together they are a repair ("a stepped lap over the damage",
 * "a step-lap patch"), whatever the lap joins (ADR-0184 amendment 3). */
const LAP = /\b(step(ped)?[- ]?lap|scarf(ed)?)\b/i;
const MENDS = /\b(repair(s|ed|ing)?|patch(es|ed)?|damage[ds]?)\b/i;

/** A bolted joint's or a bolted patch's own words (ADR-0236): something bolted or riveted named a joint, a patch, a repair or a splice;
 * plates bolted to or through one another; rows of bolts; or bolts said with what they do in a joint. A bracket's, a wing's or a coupon's
 * bolts are read so only by the first: they are a part's holes or its supports. */
const BOLTED = /\b(?:bolted|riveted|mechanically[- ]fastened)\b(?:[\s-]+[\w/-]+){0,3}?[\s-]+(?:j(?:oi|io)nts?|patch(?:es)?|repairs?|connections?|splices?|laps?|doublers?)\b/i;
const FASTENERS = /\b(?:bolts?|rivets?|fasteners?|lockbolts?|hi-?loks?|machine screws?)\b(?![- ]holes?\b)/i;
const BOLTED_TO = /\b(?:bolted|riveted|fastened)\s+(?:together|to|onto|on|between|through|over|across)\b/i;
const PLATES = /\b(?:plates?|straps?|skins?|sheets?|patch(?:es)?|laminates?|panels?|doublers?|splices?|laps?|joints?)\b/i;
const BOLT_ROWS = /\brows? of\b(?:\s+\S+){0,5}?\s+(?:bolts?|rivets?|fasteners?)\b/i;
const BOLT_WORK = /\b(?:bearing|shear[- ]?out|tear[- ]?out|net[- ]section|bypass|edge distance|rows?|(?:each|per|every) (?:bolt|rivet|fastener)|shar(?:e|es|ed|ing)|(?:single|double) shear|F_?[bs]r?u|(?:end|edge) distance)\b/i;
/** One pin, bolt or screw in a plate or a lug, its bearing, net section or shear-out asked for: the checks of a bolted joint, whatever the part is called. */
const PINNED = /\b(?:pins?|bolts?|rivets?|fasteners?|screws?)\b/i;
const HOLE_CHECK = /\b(?:bearing (?:stress|strength|load|failure|yield)|in bearing|net[- ]section|shear[- ]?out|tear[- ]?out|bearing[- ]bypass|(?:bears?|good for)\s+\d[\d.,]*\s*(?:MPa|ksi|psi)|how (?:many|thick|close|far apart)\b[^.?]*\b(?:pins?|bolts?|rivets?|fasteners?|screws?)|shear (?:stress|load|force)? ?(?:per|in|on|of) (?:(?:a|an|the|each|every|one) )?(?:pin|bolt|rivet|fastener|screw))\b/i;
const HOLED = /\b(?:plates?|straps?|skins?|sheets?|laminates?|panels?|lugs?|eyes?|strips?|bars?|tangs?|tabs?|cheeks?|clevis|webs?|cleats?)\b/i;
const pinChecked = (said: string): boolean => PINNED.test(said) && HOLE_CHECK.test(said) && HOLED.test(said) && !/\b(?:brackets?|wings?|coupons?)\b/i.test(said);
const OTHER_PART = /\b(?:wings?|brackets?|coupons?|spars?|flanges?)\b/i;
/** A bolted joint is stated by how many bolts it has as much as by its sizes. */
const BOLT_COUNT = /\b(?:\d+|two|three|four|five|six|seven|eight|nine|ten|twelve)\s+(?:[\w./-]+\s+){0,5}?(?:bolts|rivets|fasteners|lockbolts|hi-?loks|machine screws)\b/i;
/** What joins the parts decides the page, not where else a fastener is named (ADR-0240). Cut or separate parts said to be joined or spliced, with the
 * fasteners named, are a bolted joint whatever part was cut ("the cut channel flange is joined by two plates, six bolts a side"); so is a
 * patch, strap, doubler or splice said with how many fasteners hold it. A bracket held by its bolts joins nothing here. */
const SPLICED = /\b(?:splic(?:e|es|ed|ing)|butt[- ]?join(?:t|ts|ed)|join(?:s|ed|ing)?\s+(?:together|by|with|end to end|across|through|over|using))\b/i;
const HELD_ON = /\b(?:patch(?:es)?|straps?|doublers?|splices?|splice plates?)\b/i;
/** A bond stated by its own words: a part bonded to another, or the adhesive between them. Beside one, a rivet or a bolt that is only a place ("clear
 * of the bolts at the edge") does not make the bond a bolted joint; fasteners said to hold the parts, or counted, still do. */
const BOND_SAID = /\b(?:bonded|glued|cemented|adhered|co-?cured)\b/i;
/** How many fasteners there are, and not a size written before their name: "25 mm from a line of bolts" counts none. */
const BOLTS_COUNTED = /\b(?:\d+(?!\.\d)(?!\s*(?:mm|cm|m|in|inch(?:es)?|"|%|k?N|lbf?|kips?|MPa|GPa|k?psi|Msi)\b)|two|three|four|five|six|seven|eight|nine|ten|twelve)\s+(?:(?!from\b|of\b|to\b|at\b|with\b|by\b)[\w./-]+\s+){0,5}?(?:bolts|rivets|fasteners|lockbolts|hi-?loks|machine screws)\b/i;
const boltsHold = (said: string): boolean => BOLTED_TO.test(said) && PLATES.test(said) || BOLTS_COUNTED.test(said)
  || /\b(?:each|per|every)\s+(?:bolt|rivet|fastener)\b|\bbolt bearing\b|\b(?:and|also|then)\s+(?:bolted|riveted)\b/i.test(said);
export const saysBolted = (said: string): boolean => {
  if (BOLTED.test(said)) return true;
  if (BOND_SAID.test(said) && !boltsHold(said)) return false;
  if (FASTENERS.test(said) && (SPLICED.test(said) && (PLATES.test(said) || /\b(?:spars?|caps?|flanges?|webs?|stringers?|stiffeners?|channels?|angles?)\b/i.test(said)) && !/\bwings?\b/i.test(said)
    || HELD_ON.test(said) && BOLTS_COUNTED.test(said) && !/\b(?:brackets?|wings?)\b/i.test(said))) return true;
  if (pinChecked(said) && statesValues(said)) return true;
  return !OTHER_PART.test(said) && (BOLT_ROWS.test(said) || BOLTED_TO.test(said) && PLATES.test(said) || FASTENERS.test(said) && BOLT_WORK.test(said));
};

const statesBolts = (text: string): boolean => statesValues(text) || BOLT_COUNT.test(text) && (text.match(STATED_VALUE) ?? []).length === 1;

/** Whether a message asks to work on a bolted joint or patch ("start"), only asks about one ("about"), or names none (null), by
 * `readRepair`'s rule. Its words win over a repair's and a bonded joint's: a bolted patch repair is worked as bolts (ADR-0236). */
export function readBolted(text: string): "start" | "about" | null {
  const said = text.trim();
  if (!said || !saysBolted(said)) return null;
  return !QUESTION.test(said) || ASKS_FOR.test(said) ? "start" : "about";
}

/** A flush scarf's own words (ADR-0243 amendment 3): a scarf, in any usual spelling, or a repair said with its taper or its slope as so much to 1. A
 * stepped one, told by its steps or ledges, is the patch repair's or the bonded joint's, which draw and solve steps; so is a patch on the outside. */
const SCARF = /\bs[ck](?:ar|ra)(?:f|ph)(?:s|ed|ing)?\b/i;
const SLOPED = /\btaper(?:s|ed|ing|[- ]sanded)?\b|\b(?:1\s*(?::|in|\/)\s*(?:[1-9]\d)|[1-9]\d\s*(?::|to)\s*1)\b(?!\s*(?:mm|in\b|scale))/i;
const STEPPED = /\b(?:steps?|stepped|ledges?|step[- ]?lap)\b/i;
const OUTSIDE = /\b(?:external(?:ly)?|doublers?|on top of|(?:one|single|two|both|double)[- ]sided?)\b/i;
export const saysScarf = (said: string): boolean => !saysBolted(said) && !STEPPED.test(said) && !OUTSIDE.test(said)
  && (SCARF.test(said) || /\b(?:repairs?|repaired|patch(?:es|ed)?)\b/i.test(said) && /\bflush\b/i.test(said) && SLOPED.test(said));

/** Whether a message asks to work on a flush scarf ("start"), only asks about one ("about"), or names none (null), by `readRepair`'s rule. Its words
 * win over a repair's and a bonded joint's, which hold no slope. */
export function readScarf(text: string): "start" | "about" | null {
  const said = text.trim();
  if (!said || !saysScarf(said)) return null;
  return !QUESTION.test(said) || ASKS_FOR.test(said) ? "start" : "about";
}

/** The sentences of a statement: a point inside a number ("0.5 mm") ends none. */
const sentences = (said: string): string[] => said.split(/(?<!\d)[.?!]+(?!\d)|\n+/);

/** The calculation of one bond asked for by its name, or by the name of its two parts, with its numbers (ADR-0238 amendment 1): "work this stepped patch by
 * the shear lag model, skin E 24 GPa ..." states a bonded joint though it mends something, and there is no shape in it to draw. */
const BOND_BY_NAME = /\b(?:shear[- ]?lag|volkersen|hart[- ]smith|adherends?)\b/i;
/** A patch bonded onto the outside of a part and asked to be designed, its adhesive given by its own shear (ADR-0238 amendment 4): its plies and
 * the lengths they end at are worked as a bond in steps. A patch let into the part, scarfed or flush, is the repair page's to design. */
const DESIGNS = /\b(?:design|size|dimension)\s+(?:me\s+)?(?:a|an|the|this|its|our|one)\b(?!\s+(?:load|limit|strain|is|was))/i;
const ON_TOP = /\b(?:external(?:ly)?|(?:one|single|two|both|double)[- ]sided?|on top of|ply[- ]?drops?|(?:each|every|a|one) ply (?:drop|ends?|dropped))\b/i;
const LET_IN = /\b(?:scarf(?:ed)?|flush|sanded|recess(?:ed)?|inlaid|machined (?:in|out))\b/i;
const ADHESIVE_SHEAR = /\b(?:G_?a?|Ga|τ\w*|tau\w*|shear (?:modulus|strength|stress))\b|\d\s*(?:MPa|psi|ksi) in shear\b/i;
const designsBond = (said: string): boolean => DESIGNS.test(said) && ON_TOP.test(said) && !LET_IN.test(said) && BOND_WORD.test(said)
  && sentences(said).some((part) => BOND_NAMED.test(part)) && ADHESIVE_SHEAR.test(said);
const BOND_WORD = /\bbond(?:ed|ing|s)?\b/i;
const statesBond = (said: string): boolean => statesValues(said) && (saysJoint(said) || saysRepair(said)) && (BOND_BY_NAME.test(said) || designsBond(said)) || givesABond(said);
/** A bond told by what is given of it and not by its name (ADR-0184 amendment 43): the layer between two parts with its own shear or stiffness, or a
 * lap or a splice held by an adhesive, or the equation of a bond asked for. No other work of the site is stated by an adhesive's shear, so the wording
 * is free: "two sheets glued over 25 mm", "a strap over the butt", "a seam", "a strip on each face". Where the statement mends something it is the bond's
 * unless it names a flush repair's shape, gives no modulus, or gives the layup of both the part and the patch: the repair's page works those from their plies. */
const LAYER = /\b(?:adhesives?|resin (?:line|layer|film)|glues?|glued|glue[- ]?lines?|pastes?|bond[- ]?(?:lines?|layers?)|films?|bond(?:ed|s)?|epoxy(?!\s*(?:laminates?|plies|ply|prepregs?|coupons?|plates?|panels?|skins?|strips?|tape|fabric|cloth|composite)))\b/i;
const LAYER_SHEAR = /\bG_?a?\b.{0,12}?\d[\d.,e]*\s*(?:MPa|GPa|psi|ksi|Msi)\b|\bshear (?:modulus|strength|stiffness)\b|\b(?:MPa|psi|ksi)\s+(?:in|of) shear\b|\bPoisson/i;
const LAYER_STIFF = /\b(?:adhesives?|resin (?:line|layer|film)|glues?|glue[- ]?lines?|pastes?|bond[- ]?(?:lines?|layers?))\b(?:[^.;]|\.\d){0,40}?\d\s*(?:MPa|GPa|psi|ksi|Msi)\b/i;
const LAPPED = /\b(?:laps?|lapped|overlaps?|splices?|straps?|seams?)\b/i;
const ADHESIVE = /\b(?:adhesives?|glues?|glued|pastes?)\b/i;
const EQUATION = /\b(?:deriv(?:e|ation)|governing|differential|free[- ]body|set up the (?:equations?|load))\b/i;
const ANOTHER_WORK = /\b(?:sandwich (?:panels?|beams?|plates?|structures?|cores?)|honeycomb|foam|cores?|coupons?|dog-?bones?|open[- ]hole|tabs|wings?(?! (?:skins?|panels?|spars?|ribs?|roots?)\b)|delaminat\w+|cohesive|G_?I{1,2}c)\b/i;
const givesABond = (said: string): boolean => {
  if (ANOTHER_WORK.test(said) || !LAYER.test(said)) return false;
  const values = (said.match(STATED_VALUE) ?? []).length;
  // in symbols: the equation of a bond, or a long statement that gives an adhesive's modulus and no number
  if (values < 2 && ADHESIVE.test(said) && (EQUATION.test(said) || words(said) > 25 && /\b(?:modulus|moduli)\b/i.test(said))) return true;
  if (LET_IN.test(said) || MENDS.test(said) && /\b(?:depth|deep)\b/i.test(said) || (said.match(/\[[^\]]*\d\s*\/[^\]]*\]/g) ?? []).length > 1) return false;
  const stiff = (said.match(/\d\s*(?:GPa|Msi)\b/gi) ?? []).length; // a repair whose skin or adhesive has no modulus given is the repair page's to complete
  if ((REPAIR.test(said) || /\brepairs?\b/i.test(said)) && !(stiff && (LAYER_STIFF.test(said) || /\bG_?a?\b|\bshear modulus\b/.test(said)))) return false;
  return values >= 4 && (LAYER_SHEAR.test(said) || LAYER_STIFF.test(said) || LAPPED.test(said) && ADHESIVE.test(said));
};
/** A doubler or a strap bonded on, in one sentence: a joint of its own, or a repair where the statement says what it mends (ADR-0240). */
const BONDED_DOUBLER = /\b(?:doublers?|straps?|splice plates?|cover plates?)\b/i;
const doublerBonded = (said: string): boolean => sentences(said).some((part) => BOND_SAID.test(part) && BONDED_DOUBLER.test(part));
const saysRepair = (said: string): boolean => REPAIR.test(said) || ((LAP.test(said) || doublerBonded(said)) && MENDS.test(said));

/** Whether a message asks to work on a patch repair ("start"), only asks about one ("about"), or names none (null): the same rule as
 * `readIntent`'s, a statement naming the work asks for it and a question does not unless it asks for the work itself. "Repair" said
 * alone or nearly so is a pick. */
export function readRepair(text: string): "start" | "about" | null {
  const said = text.trim();
  if (!said || saysBolted(said) || saysScarf(said) || statesBond(said)) return null;
  if (words(said) <= 3 && /\brepairs?\b/i.test(said) && !/\?\s*$/.test(said)) return "start";
  if (!saysRepair(said)) return null;
  return !QUESTION.test(said) || ASKS_FOR.test(said) ? "start" : "about";
}

/** A bonded joint's own words (ADR-0184 amendment 3): two parts bonded along a lap, a bonded or adhesive joint, a lap joint or splice,
 * single, double or stepped, a bonded stepped joint or a stepped joint, a strap joint, an adherend; "jiont" too. */
const JOINT = /\b(bonded ((step(ped)?|lap(ped)?) )?(j(oi|io)nts?|splices?|laps?|connections?)|step(ped)? j(oi|io)nts?|adhesive(ly bonded)? j(oi|io)nts?|(single|double|step(ped)?)[- ]?lap(ped)?( (j(oi|io)nts?|splices?))?|lap[- ](j(oi|io)nts?|splices?)|(butt )?strap j(oi|io)nts?|adherends?)\b/i;

/** A bonded joint said without its name: one part bonded to, into or onto another over steps or a lap, in a statement that also names
 * the adhesive, the glue, its line or layer, or the shear-lag calculation of one ("a lug bonded into a skin over three steps,
 * glue line 0.2 mm"), the joining said as bonded, glued, cemented, stuck, spliced, lapped, or stepped onto or into the other. The two halves keep a coupon's bonded tabs, or a load put on in steps, from reading as a joint. */
// "stepped" joins only onto or into a part: a load stepped up to a value, or stepped through its levels, joins nothing
const BONDED_TO = /\b(?:(?:bonded|glued|cemented|adhered|stuck|spliced|lapped)\s+(?:(?:in|on)?to|together|along|across|over|through|by|with)|stepped\s+(?:in|on)\s?to)\b/i;
const OVER_STEPS = /\b(?:steps?|stepped|laps?|overlaps?)\b/i;
const bondedOver = (said: string): boolean => sentences(said).some((part) => BONDED_TO.test(part) && OVER_STEPS.test(part));
const BOND_NAMED = /\b(?:adhesives?|epoxy (?:film|paste)s?|glues?|glue[- ]?lines?|bond[- ]?(?:lines?|layers?)|shear[- ]lag)\b/i;
const saysJoint = (said: string): boolean => JOINT.test(said) || ((bondedOver(said) || doublerBonded(said)) && BOND_NAMED.test(said));

/** Whether a message asks to work on a bonded joint ("start"), only asks about one ("about"), or names none (null), by `readRepair`'s
 * rule. A repair's words win: a stepped or scarf repair is a repair, whatever it joins, and so is a lap said with what it mends, unless its bond is
 * what the message states to be worked (`statesBond`). "Joint" said alone is a pick. */
export function readJoint(text: string): "start" | "about" | null {
  const said = text.trim();
  if (!said || saysBolted(said) || saysScarf(said)) return null;
  if (!statesBond(said)) {
    if (readRepair(said) || MENDS.test(said)) return null;
    if (/^(a |the )?j(oi|io)nts?[.!]?$/i.test(said)) return "start";
    if (!saysJoint(said)) return null;
  }
  return !QUESTION.test(said) || ASKS_FOR.test(said) ? "start" : "about";
}

/** What a page offered under an answer is opened with (ADR-0124 amendment 3): the message that was asked, when it says a number, so
 * the page's assistant reads the problem and the engineer does not type it twice; the page's own title otherwise, as a pick of it. */
export function offerCarries(title: string, asked: string): string {
  return /\d/.test(asked) ? asked.trim() : title;
}

/** Whether a message asks for work rather than only about it: a statement does, and a question that asks for the work itself. */
export function asksToStart(text: string): boolean {
  return !QUESTION.test(text.trim()) || ASKS_FOR.test(text);
}

/** What a message asks to work on, or null when it names no section and no kind of work. */
export function readIntent(text: string): Intent | null {
  const said = text.trim();
  if (!said) return null;
  if (words(said) <= 3) { // a name said alone is a pick, whatever it opens with
    const named = NAMES.find(([, re]) => re.test(said));
    if (named && !/\?\s*$/.test(said)) return { target: named[0], start: true };
  }
  // a specimen told by its grips or its gauge length, stated with its numbers, is a coupon under any name: "pull a strip, 130 mm between the grips"
  const found = WORDS.find(([, re]) => re.test(said)) ?? (statesValues(said) && (GRIPPED.test(said) || pulledStrip(said)) ? (["coupon", GRIPPED] as const) : undefined);
  if (!found) return null;
  // a statement naming the work asks for it; a question starts nothing unless it asks for the work itself
  return { target: found[0], start: !QUESTION.test(said) || ASKS_FOR.test(said) };
}

/** A laminate stated in values, with a question that laminate theory answers by hand (ADR-0247): its layup, or a ply at an angle; at least two of the
 * ply's own values; and its stiffness, its strain, its plies' stress, its first ply's failure or its average stress asked for. */
const LAYUP_SAID = /\[[^\][]{0,80}\d[^\][]{0,80}\]|\b(?:cross|angle)[- ]?ply\b|\bquasi-?\s?isotropic\b|±\s*\d|\b(?:unidirectional|UD|off-axis|on-axis)\b[^.;?]{0,60}\b(?:ply|lamina|laminate|coupon|specimen|strip|composite|layer)\b|\b(?:ply|lamina|layer|fib(?:re|er)s?|laminate)\b[^.;?]{0,60}\d+(?:\.\d+)?\s*(?:°|deg)/i;
const PLY_VALUE = /\b(?:E_?\{?(?:11|22|1|2|L|T)|G_?\{?(?:12|LT)|(?:nu|ν|v)_?\{?(?:12|LT)|[XY]_?\{?[tcTC]|F_?\{?(?:1t|1c|2t|2c|6|12))\}?(?=\s*(?:\/|,|=|is\b|of\b|:|≈|~|\d|-?\d))/g;
const MODULUS_VALUE = /\d\s*(?:GPa|Msi|[x×*]\s*10\s*\^?\s*(?:6|9))\b/gi;
const LAMINATE_BY_HAND = /\bclassical\s+(?:laminat\w+|plate)\s*(?:plate\s+)?theory\b|\blaminat(?:e|ion)\s+(?:plate\s+)?theory\b|\bCLP?T\b|\bply[- ]discount\b|\bby hand\b|\bhand[- ]calc\w*/i;
const LAMINATE_ASKED = /\bpl(?:y|ies)\b|\blamina(?:e|s)?\b|\blayers?\b|\bfib(?:re|er)s?\b|\btsai\b|\bmax(?:imum)?[- ](?:stress|strain)\b|\bstrength ratio\b|\b(?:margin|factor) of safety\b|\breserve factor\b|\bfailure (?:index|criteri\w+|load|stress)\b|\bmodul(?:us|i)\b|\bstiff\w*\b|\bE_?\{?(?:xx?|yy?)\b|\bG_?\{?xy\b|\b(?:engineering|elastic) constants\b|\bpoisson|\bmatri(?:x|ces)\b|\bABD\b|\bstrain\w*\b|\bmicrostrain\b|\bstretch\w*\b|\belongat\w*\b|\bextension\b|\bgau?ge\b|\bstress(?:es)?\b|\bσ|\bsigma|\btau|\bcurvatures?\b|\bwarp\w*\b|\bload\b|\bforce\b|\bfail\w*\b|\bcrack\w*\b|\bcarry\b|\bhold\b/i;
const ASKS_A_VALUE = /\?|\b(?:what|which|how|find|calculate|compute|determine|evaluate|obtain|predict|estimate|report|give|tell|show|list|need|want|work out|check|does|will|compare)\b/i;
// what laminate theory does not answer, once the words that rule a thing out ("ignore curing stresses", "no buckling") are taken away
const RULED_OUT = /\b(?:ignor\w*|neglect\w*|disregard\w*|exclud\w*|omit\w*|without|no|not|forget|leave out|leaving out)\b[^.,;:?)]*/gi;
const NOT_BY_HAND = /\bmesh\w*|\bfinite[- ]elements?\b|\b(?:FEA|FEM|abaqus|ansys|calculix)\b|\bsimulat\w*|\b(?:run|solve) (?:it|this|the (?:test|model))\b|\bdelaminat\w*|\bbuckl\w*|\binterlaminar\b|\bfree[- ]edges?\b|\b(?:three|four|3|4)[- ]?(?:point|pt)\b|\bflex(?:ure|ural)\b|\bbend(?:ing)? (?:test|bar|beam|specimen)\b|\bbeams?\b|\bcantilever\w*|\bdeflect\w*|\bsimply[- ]supported\b|\bclamp\w*|\bsupport(?:s|ed)\b|\bbuilt[- ]in\b|\bpressure\b|\bpress(?:ed|es)?\b|\b(?:draw|sketch|CAD)\b|\bprogressive\w*|\btoughness\b|\bfracture energ\w*|\bwings?\b|\bspars?\b|\btub(?:e|es|ular)\b|\bpipes?\b|\bvessels?\b|\bcylind\w*|\bsandwich\b|\bhoneycomb\b|\bcore\b|\bstiffen(?:er|ers|ed)\b|\bstringers?\b|\bflanges?\b|\bimpact\b|\bfatigue\b|\bvibrat\w*|\bfrequenc\w*|\bwalls?\b|\bfixed\b|\bto keep\b/i;
const PAST_THE_FIRST = /\b(?:past|beyond|after)\b[^.;?]{0,20}\bfirst\b|\bcomes? apart\b|\b(?:largest|peak|maximum|final|ultimate) load\b/i;
const HOLE_SAID = /\b(?:holes?|notch\w*|cut-?outs?)\b/i, HOLE_PEAK = /\bconcentration\b|\bpeak\b|\b(?:beside|around|next to|near) the hole\b|\b(?:edge|rim)\b|\bK_?t\b|\bSCF\b/i;
const AVERAGED = /\b(?:net|gross|far|away|remote|average|mean|overall)\b/i, HOLE_FORMULA = /\blekhnitskii\b|\binfinite\b|\bformula\b|\bclosed[- ]form\b|\borthotropic\b/i;
const FOOTPRINT = /((?:\d+)?\.?\d+)\s*(?:mm|cm|m|in|inch(?:es)?|")?\s*(?:x|×|by)\s*((?:\d+)?\.?\d+)\s*(?:mm|cm|m|in|inch(?:es)?|")/i, SPECIMEN = /\b(?:coupons?|specimens?|strips?|bars?|tapes?|straps?)\b/i;

/** Whether a message states a laminate to be worked by hand ("start"): the page of laminate theory answers it, and asks for no length or tabs. Null for
 * every other, one that states a panel by its two sizes included: that is a plate, which FEA works. */
export function readPlies(text: string): "start" | null {
  const said = text.normalize("NFKC").trim();
  if (/\blaminates?\s+by\s+hand\b/i.test(said) && kindOnly(said)) return "start"; // the start screen's own words
  if (!said || saysBolted(said) || saysScarf(said) || readRepair(said) || readJoint(said) || !LAYUP_SAID.test(said)) return null;
  const values = new Set((said.match(PLY_VALUE) ?? []).map((v) => v.replace(/[_{}]/g, "").toUpperCase())).size;
  if (values < 2 && (said.match(MODULUS_VALUE)?.length ?? 0) < 3) return null;
  const left = said.replace(RULED_OUT, " "), named = LAMINATE_BY_HAND.test(said);
  if (NOT_BY_HAND.test(left) || (PAST_THE_FIRST.test(left) && !named)) return null;
  if (HOLE_SAID.test(left) && (HOLE_PEAK.test(left) ? !HOLE_FORMULA.test(left) : !AVERAGED.test(said))) return null; // the stress beside a hole is FEA's
  const [, a, b] = FOOTPRINT.exec(said) ?? [], panel = a && b ? Math.min(+a, +b) / Math.max(+a, +b) > 0.125 : /\blong\b/i.test(said) && /\b(?:wide|width)\b/i.test(said) && !SPECIMEN.test(said);
  if (panel && !named) return null;
  return named || sentences(said).some((s, k) => (ASKS_A_VALUE.test(s) || said[said.indexOf(s) + s.length] === "?" || k === 0) && LAMINATE_ASKED.test(s)) ? "start" : null;
}

/** Every way the FEA assistant of a blank project answers a message (ADR-0124), in the order `routeStart` tries them. The question banks
 * ask at least one question that takes each (ADR-0121, `tests/assistant-questions/sections.json`, page "start"). */
export const START_ROUTES = ["private", "set-up", "library-part", "not-here", "open", "general"] as const;
export type StartRoute =
  | { route: "private"; topic: PrivateTopic } // a key, the hidden prompt or another person's work: answered in fixed words, never sent to a model (ADR-0139)
  | { route: "set-up"; kind: "coupon" | "wing" | "repair" | "joint" | "bolted" | "scarf" | "plies" } // a kind of FEA work: a coupon set up in place, a wing, a patch repair, a bonded or a bolted joint, a laminate worked by hand opened on its own page (ADR-0118 amendment 1, ADR-0135, ADR-0184)
  | { route: "library-part" } // a statement the words would set up or open elsewhere that names a design of the library first: that part, on the part's page with the statement (ADR-0215 amendment 5)
  | { route: "not-here"; target: "fea" } // FEA itself, where the engineer already is
  | { route: "open"; target: "laminate" | "cad" } // another section, opened at once with the message: a blank project holds no work
  | { route: "general"; named: WorkTarget | null }; // anything else, answered in words from the theory pages (`/v1/workspace/questions`)

/** Whether a message holds no word to read: no three letters together and no digit, as a stray "o", "ok" or "??" is. Such a message is
 * asked back about in fixed words and never sent to a model, which can only say the theory pages do not cover it. "S4" and "E1?" are
 * questions; so is any word of three letters. */
export function saysNoWord(text: string): boolean {
  return !/\p{L}{3}|\d/u.test(text);
}

/** Where a message says the name the library's find calls a design by ("wing rib", the find's `named`), spelled as the library spells
 * it with a space or a hyphen between its words: the place it starts, or -1 when it is not said or there is no name. */
export function nameAt(text: string, named: string | null | undefined): number {
  const name = named?.trim().toLowerCase();
  if (!name) return -1;
  const escaped = name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&").replace(/\s+/g, "[\\s-]+");
  return text.toLowerCase().search(new RegExp(`(?<![a-z0-9])${escaped}`));
}

/** Whether a message names a part of the design library before any word of another kind of work (ADR-0215 amendment 5), as the
 * workspace's start box reads it (`namedDesignStarts`): it says the design's name, and the words before the name name no section and no
 * kind of work but FEA. "Create a composite UAV wing rib with a 450 mm chord" is a rib; "a 2 m wing with ribs every 200 mm" is a wing,
 * and "I have a step file of a bracket" asks for CAD. */
export function namesALibraryPart(text: string, named: string | null | undefined): boolean {
  const at = nameAt(text, named);
  if (at < 0) return false;
  const before = readIntent(text.slice(0, at));
  return !before || before.target === "fea";
}

/** Who answers a message in the FEA assistant of a blank project: `components/workspace/fea-start.tsx` answers by the route this returns.
 * `named` is the name the library's find calls its closest design by in the message (`designNamed`), or null where none is or the
 * find was not asked. */
export function routeStart(text: string, named: string | null = null): StartRoute {
  const hidden = privateAsked(text);
  if (hidden) return { route: "private", topic: hidden };
  // a repair's words first: "a bonded repair over an open hole" is a repair, though an open hole is a coupon's word too
  // A repair or a joint stated with its numbers is a problem to set up though it opens or ends by asking what to expect, as a coupon
  // stated so is (ADR-0124 amendment 2, extended to both by amendment 3): "a bonded joint, three steps of 12 mm, carrying 200 N/mm:
  // is the adhesive still elastic?" is a joint to work, not a question about joints.
  const stated = statesValues(text);
  const bolted = readBolted(text); // its words are read before a repair's: a bolted patch repair is worked as bolts
  if (bolted === "start" || (bolted === "about" && statesBolts(text))) return { route: "set-up", kind: "bolted" };
  const scarf = readScarf(text);
  if (scarf === "start" || (scarf === "about" && stated)) return { route: "set-up", kind: "scarf" };
  const repair = readRepair(text);
  if (repair === "start" || (repair === "about" && stated)) return { route: "set-up", kind: "repair" };
  // then a bonded joint's: "a step-lap joint between a titanium strap and a carbon panel" is a joint, though a panel is a plate's word
  const joint = readJoint(text);
  if (joint === "start" || (joint === "about" && stated)) return { route: "set-up", kind: "joint" };
  if (readPlies(text)) return { route: "set-up", kind: "plies" }; // a laminate stated in values, which laminate theory answers (ADR-0247)
  if (saysNoWord(text)) return { route: "not-here", target: "fea" }; // nothing to read: asked what to analyse, in fixed words
  const intent = readIntent(text);
  if (intent && (intent.start || statesValues(text))) {
    // a statement the words would set up or open elsewhere, which names a design of the library first, is that part: "a wing rib with
    // a 450 mm chord" is a rib, not a wing (ADR-0215 amendment 5). What is answered here stays: a search of the library or of past jobs
    if (intent.target !== "fea" && namesALibraryPart(text, named)) return { route: "library-part" };
    if (intent.target === "coupon" || intent.target === "wing") return { route: "set-up", kind: intent.target };
    if (intent.target === "fea") return { route: "not-here", target: "fea" };
    return { route: "open", target: intent.target };
  }
  return { route: "general", named: intent?.target ?? null };
}

/** The section a target is worked in. */
export function sectionOf(target: WorkTarget): "fea" | "cad" | "laminate" {
  return target === "coupon" || target === "wing" || target === "fea" ? "fea" : target;
}

/** Whether a message says more than the kind of work it asks for, so it is worth carrying to the section's assistant: a number, a layup
 * in brackets, or rows the receiving chat reads (`reads`, the coupon chat's own patterns). "I want to test some coupons" is not carried;
 * "test an IM7/8552 open-hole coupon" is. */
export function saysMore(text: string, reads: (text: string) => boolean = () => false): boolean {
  return /\d|\[/.test(text) || reads(text);
}

/** The words that only ask for a kind of work: who asks, the asking, and the kind's and the sections' own names. */
const ASKING_ONLY = new Set(("i we d m s ll re ve want wants would like need needs to let lets us me can could you please help set setting up setup open start begin "
  + "make design do create new go take show a an the some my our this that it of for on in at with and now here there analyse analyze analysing analyzing "
  + "analysis run check test testing work section page workspace fea cad laminate wing wings coupon coupons repair repairs patch patches step stepped steps "
  + "lap joint joints scarf bonded flush external bolted bolt bolts by hand").split(" "));

/** Whether a message says nothing besides asking for a kind of work ("I want to design a patch repair", "Set up a wing analysis"): what
 * is left once the asking and the kind's names are taken out is nothing. "A titanium patch over a carbon skin" says more. */
export function kindOnly(text: string): boolean {
  return text.toLowerCase().split(/[^\p{L}\p{N}]+/u).filter(Boolean).every((word) => ASKING_ONLY.has(word));
}

/** The pages a message can open, each with an assistant that reads what is left for it. */
export type CarryTarget = WorkTarget | "repair" | "joint" | "bolted" | "scarf" | "plies";

/** What a message that opens a page leaves for that page's assistant (ADR-0124 amendment 1): every word goes with it. FEA's own assistant
 * and CAD's read it whole (`prompt`); the chat of a kind of work shows it at the head of its talk (`setUp`) and reads it too when it says
 * more than the kind: a coupon's rows its own patterns read (`reads`), a laminate's numbers, a wing's, a repair's or a bonded joint's
 * anything besides its name. The start box and the FEA start both carry by this, so no route of theirs opens a page without the words. */
export function carriedTo(target: CarryTarget, text: string, reads?: (text: string) => boolean): { setUp: string; prompt: string } {
  const said = text.trim();
  if (target === "fea" || target === "cad") return { setUp: "", prompt: said };
  const more = target === "wing" || target === "repair" || target === "joint" || target === "bolted" || target === "scarf" || target === "plies" ? (t: string) => !kindOnly(t) || (reads?.(t) ?? false) : reads;
  return { setUp: said, prompt: saysMore(said, more) ? said : "" };
}

/** The words that ask to take the part to FEA ("send it to FEA", "open the wing in FEA", "analyse it in fea, please"). */
const TO_FEA = /\b(?:please\s+)?(?:send|take|move|open|put|bring|carry|pass|hand|go|switch|analy[sz]e|run|solve|check|test|load)(?:\s+(?:it|this|that|them|the\s+(?:part|wing|repair|coupon|model|plate|patch)))?(?:\s+(?:over|across|back|straight))?\s+(?:to|in|into|with|on|through)\s+(?:the\s+)?(?:fea|finite[- ]elements?)\b(?:\s+(?:section|page|analysis))?(?:\s+please)?/gi;

/** What a message says to FEA's assistant once the CAD page has taken the part there (ADR-0163): the message without the words that
 * asked to go, and without the "and" or "then" that joined them, so "send it to FEA and check its margins" carries "check its margins"
 * and "send it to FEA" carries nothing. A message that asks to go in other words is left whole. */
export function besidesFea(text: string): string {
  return text.replace(TO_FEA, " ").replace(/\s+/g, " ")
    .replace(/^[\s,;:.!-]*(?:(?:and|then|and then|also|so|to)\b[\s,;:]*)*/i, "")
    .replace(/[\s,;:-]*(?:\b(?:and|then|and then)\b)?[\s,;:-]*$/i, "").trim();
}

/** Each target's name as the page says it: on a button, a question and a card. */
export const TARGET_TITLES: Record<WorkTarget, string> = { coupon: "Coupon test", wing: "Wing analysis", fea: "FEA", laminate: "Laminate", cad: "CAD" };
