/** The start of a part from words (ADR-0206 amendment 2). A whole problem typed in the start box with no file, which states the sizes of
 * its part and which no template's first draft takes, is sent to the API's start of a part (`/v1/workspace/part-starts`): a model reads
 * the shape, the server checks every number and makes the drawn part's description. The start box shows the plan's lines; on the
 * engineer's word the description is drawn as a STEP file (`/v1/part-drawings`) and left, with the whole statement, for the part's page,
 * which opens the file as it opens one brought in and gives the statement to the part's agents. No kind of project is picked. With no
 * model, past the day's planned requests, or a statement that is no part that can be drawn, the start box answers as before.
 * Pure: `tests/part-start.test.ts` runs it in Node. */

import type { PartMatch, Plan } from "./studio-api";
import type { Sources } from "./one-tree";
import { draftsPlate, type WorkspaceAsk } from "./draft";
import { isQuestion } from "./ask-words";
import { nameAt, readBolted, readJoint, readRepair, readScarf, saysNoWord } from "./work-intent";

const NUMBER = String.raw`\d+(?:[.,]\d+)?`;
const UNIT = String.raw`\s*(?:mm|cm|m|in|inch|inches|millimet(?:er|re)s?|centimet(?:er|re)s?|met(?:er|re)s?)\b(?!\s*\/)`;
/** A length written with its unit: "300 mm", "1.2 m", "4 in", "12 inches", "30cm". */
const LENGTH = new RegExp(String.raw`(?<![\w.])${NUMBER}${UNIT}`, "gi");
/** Sizes written together before one unit: "500 x 350 mm", "18 by 12 in", "300x220mm", "300 × 220 × 3 mm". Each number is a length. */
const SIZES = new RegExp(String.raw`(?<![\w.])${NUMBER}(?:\s*(?:x|×|by)\s*${NUMBER})+${UNIT}`, "gi");

/** How many lengths a statement writes with a unit: each number of sizes written together, and each other length. */
export const lengthsIn = (text: string): number =>
  (text.match(SIZES) ?? []).reduce((n, sizes) => n + (sizes.match(/\d+(?:[.,]\d+)?/g)?.length ?? 0), 0)
  + (text.replace(SIZES, " ").match(LENGTH)?.length ?? 0);

/** Whether a statement says enough of a part to be read for its shape: two lengths written with a unit, the least a flat part has.
 * It is no reading of the part, only whether the model is asked at all. */
export const statesSizes = (text: string): boolean => lengthsIn(text) >= 2;

/** Whether the start of a part is tried in place of what the start box would do with a statement (`ask`, from `routeWorkspace`): it
 * states sizes, and today it would be offered the three sections or opened on the FEA page with no kind of its own. A repair, a
 * bonded joint, a coupon, a wing and a laminate keep the pages that read them. */
export function startsAPart(text: string, ask: WorkspaceAsk): boolean {
  if (!statesSizes(text)) return false;
  if (ask.route === "workspace-pick") return true;
  return ask.route === "workspace-open" && ask.target === "fea" && !readRepair(text) && !readJoint(text) && !readBolted(text) && !readScarf(text);
}

/** Whether a statement that names a design of the library starts as a part (ADR-0215): `named` is the name the library's find says
 * the words call a design by ("wing rib"), and the statement is that part when the name comes before any word of another kind of
 * work: "a wing rib with a 450 mm chord" and "a flat rib for a NACA 2412 wing" are a rib; "a 2 m wing with ribs every 200 mm" is a
 * wing, and "repair the C-channel" a repair. `route` reads the words before the name as the start box reads a whole statement. A name
 * the statement does not spell as the library does changes nothing. */
export function namedDesignStarts(text: string, named: string | null, route: (words: string) => WorkspaceAsk): boolean {
  const at = nameAt(text, named);
  if (at < 0) return false;
  const before = text.slice(0, at);
  // a bonded joint names the two parts it joins before it says how they are joined ("a lug bonded to a boom along a stepped lap"):
  // its words anywhere in the statement make it a joint, not the part named first (ADR-0184 amendment 13)
  if (readRepair(before) || readJoint(text) || readBolted(text) || readScarf(text)) return false;
  const ask = route(before);
  return ask.route === "workspace-pick" || (ask.route === "workspace-open" && (ask.target === "fea" || ask.target === "cad"));
}

/** Whether a plate stated in the start box starts as a part on the one model, in place of a first draft on the plate's own page
 * (ADR-0206 amendment 16): the deployment says so (`plates_on_model`, which needs stages), the sentence would be drafted as a flat
 * plate, and it states the two sizes a panel is drawn from. A coupon of a test keeps its page. */
export function plateStartsOnModel(text: string, ask: WorkspaceAsk, opts: { platesOnModel: boolean; plates: boolean }): boolean {
  return opts.platesOnModel && ask.route === "draft" && ask.page === "coupon" && statesSizes(text) && draftsPlate(text, opts.plates);
}

/** Where a statement that names no section goes (`ask.route` is "workspace-pick"), where the deployment says the start has no pick
 * (`start_on_model`, which needs stages; ADR-0206 amendment 33): a statement of something to make or check goes whole to the one model
 * ("model"), where the orchestrator's stages work it or ask about it; a question, or a message with no word to read, goes to the FEA
 * assistant ("fea"), which answers a question and asks back about a stray letter. With the switch off, or for a statement the start
 * box places itself, "pick": nothing changes. */
export function unplacedGoesTo(text: string, ask: WorkspaceAsk, opts: { startOnModel: boolean }): "model" | "fea" | "pick" {
  if (!opts.startOnModel || ask.route !== "workspace-pick") return "pick";
  return saysNoWord(text) || isQuestion(text.trim()) ? "fea" : "model";
}

// The start box reads a pull to failure by the rules the server reads it by (`api/src/anisotropy_api/pull_words.py`), from what a statement
// gives and asks; both are held to `tests/fixtures/pulled-to-failure.json` (ADR-0206 amendment 40).
/** The plies' toughness, by name or by the unit of an energy over an area. */
const TOUGHNESS = /\bfracture\s+(?:energy|energies|toughness(?:es)?|work)\b|\benergy\s+release\s+rates?\b|\bkj\s*\/\s*m|(?<![a-z])j\s*\/\s*m(?:m)?\s*(?:²|\^?2)|\btoughness(?:es)?\b(?=[^;]{0,60}\d)/i;
/** What comes after the first crack, or the damage followed on by name. */
const ONWARD = /\bprogressive(?:ly)?\b[^.;]{0,40}\b(?:damag\w*|fail\w*)|\b(?:damag\w*|fail\w*)\b[^.;]{0,40}\bprogressive(?:ly)?\b|\b(?:past|beyond|after)\s+(?:the\s+|its\s+)?(?:first|initial)[\s-]+(?:ply|cracks?|cracking|damage|failure|matrix)\b|\bdamage\s+(?:evolution|progress\w*|growth)\b|\bply[\s-]by[\s-]ply\s+fail\w*|\b(?:follow|carry|carries|track|trace|run|take|keep|continue|damag\w*|crack\w*)\b[^.;]{0,60}\b(?:to|until|till|through)\b[^.;]{0,40}\b(?:separat(?:es?|ed|ion)|ruptur(?:es?|ed)|part(?:s|ed)(?=\s*(?:$|[.,;:?!)]|and\b|or\b|in\s+two\b|company\b))|collaps(?:es?|ed)|(?:break|breaks|broke|broken|snap|snaps|snapped|come|comes|tear|tears|torn|pull|pulls|pulled)\s+(?:apart|in\s+(?:two|half))|let(?:s|ting)?\s+go|snap(?:s|ped)?|breaks?|broken|breakage|fails?\s+(?:completely|fully|altogether)|two\s+pieces|(?:final|total|complete|ultimate|full|last[- ]ply)\s+(?:failure|fracture|break)|no\s+longer\s+carr(?:y|ies)|nothing\s+left)/i;
/** The force against the move of an end, asked as a curve or a slope. */
const CURVE = /\b(?:load|force|reaction)s?[\s-]*(?:-|–|\/|against|versus|vs\.?)?[\s-]*(?:the\s+|its\s+|grip\s+|end\s+|crosshead\s+)?(?:displacements?|deflections?|extensions?|elongations?|movements?|moves?|strokes?|travel|stretch)\b/i;
/** An end that is moved by a length, said either way round, or a machine run by its stroke. */
const MOVED = /\b(?:mov(?:es?|ed|ing|ements?)|displac\w*|pull(?:s|ed|ing)?|stretch\w*|elongat\w*|exten(?:d|s)\w*|draw(?:s|n|ing)?|travel\w*|separated|driv(?:es?|en|ing)|strokes?|shift(?:s|ed)?|ris(?:es?|ing)|raised|ramp\w*|opened|motion|imposed|haul(?:s|ed)?|yank(?:s|ed)?|creeps?|go(?:es|ing)?\s+(?:up|out|outward|away))\b[^.;]{0,40}?(?<![\w.])\d+(?:[.,]\d+)?\s*(?:mm|cm|m|in|inch|inches|millimet(?:er|re)s?|thou)\b(?!\s*\/)|(?<![\w.])\d+(?:[.,]\d+)?\s*(?:mm|cm|m|in|inch|inches|millimet(?:er|re)s?|thou)\b(?!\s*\/)\s+(?:of\s+)?(?:\w+\s+){0,2}?(?:mov(?:es?|ed|ing|ements?)|displac\w*|pull(?:s|ed|ing)?|stretch\w*|elongat\w*|exten(?:d|s)\w*|draw(?:s|n|ing)?|travel\w*|separated|driv(?:es?|en|ing)|strokes?|shift(?:s|ed)?|ris(?:es?|ing)|raised|ramp\w*|opened|motion|imposed|haul(?:s|ed)?|yank(?:s|ed)?|creeps?|go(?:es|ing)?\s+(?:up|out|outward|away))\b|\b(?:stroke|displacement|position|cross-?head)[\s-]+control/i;
/** Any word of breaking, or of the largest force a part carries. */
const ENDS = /(?:\b(?:peak|max(?:imum)?|ultimate|largest|highest|greatest|breaking|failure|collapse)\s+(?:load|force|pull|reaction)s?\b|\bultimate\b|\b(?:load|force)\s+(?:peaks|tops\s+out|maximum)\b|\bmost\s+(?:load|force)\b)|\b(?:separat(?:es?|ed|ion)|ruptur(?:es?|ed)|part(?:s|ed)(?=\s*(?:$|[.,;:?!)]|and\b|or\b|in\s+two\b|company\b))|collaps(?:es?|ed)|(?:break|breaks|broke|broken|snap|snaps|snapped|come|comes|tear|tears|torn|pull|pulls|pulled)\s+(?:apart|in\s+(?:two|half))|let(?:s|ting)?\s+go|snap(?:s|ped)?|breaks?|broken|breakage|fails?\s+(?:completely|fully|altogether)|two\s+pieces|(?:final|total|complete|ultimate|full|last[- ]ply)\s+(?:failure|fracture|break)|no\s+longer\s+carr(?:y|ies)|nothing\s+left)|\bto\s+failure\b|\b(?:to|until|past|after)\s+(?:the\s+|its\s+)?peak\b|\b(?:fail|break|crack|damag|fractur|ruptur|collaps|degrad|separat)\w*|\b(?:broke|broken|torn|apart)\b|\bcapacity\b|\bthe\s+peak\b(?!\s+(?:stress|strain|deflection))|\bgiv(?:e|es|ing)\s+(?:out|way)\b|\bfinish(?:es)?\s+(?:it\s+)?off\b|\b(?:load|force)\s+(?:falls|drops)\b|\bloss\s+of\s+load\b|\bstrength\s+of\b|\bhow\s+strong\b|\bcarry\b|\bdrops?\s+(?:off|in\s+(?:load|force))\b|\btops?\s+out\b/i;
/** A question of the first ply failure alone, which the coupon's page and the plate's page answer. */
const FIRST_ONLY = /\bfirst[\s-]+ply(?:[\s-]+(?:to\s+)?(?:fail\w*|cracks?|damage))?\b(?:\s+fails?\b)?|\b(?:which|what)\s+ply\s+(?:fails?|cracks?|breaks?)\s+first\b|\bfirst\s+(?:failure|crack|damage)\b|\bfailure\s+(?:ind(?:ex|ices)|criteri(?:on|a))\b/gi;
const BENT_TEST = /\b(?:three|four|3|4)[\s-]?(?:point|pt)\b|\bbend(?:ing|s)?\b|\bflex(?:ure|ural)\b|\bshort[\s-]+beam\b|\brollers?\b/i;

/** Whether a statement asks for a specimen, a strip or a bar to be followed past its first ply failure to the load it finally carries,
 * whatever it is called and however that is said: its plies' toughness, its damage followed to where it comes apart, or the force against
 * the move of an end with any word of breaking. A part's page solves a pull that stops before failure too, so one sent there needlessly
 * is still answered. The coupon's page and the plate's page stop at the first ply; a part is pulled to failure
 * (ADR-0206 amendments 39 and 40). A repair, a joint and a bending test keep the pages that read them. */
export function pulledToFailure(text: string): boolean {
  if (!statesSizes(text) || BENT_TEST.test(text) || readRepair(text) || readJoint(text) || readBolted(text) || readScarf(text)) return false;
  return TOUGHNESS.test(text) || ONWARD.test(text) || ((CURVE.test(text) || MOVED.test(text)) && ENDS.test(text.replace(FIRST_ONLY, " ")));
}

/** What the deployment says of the start (the API's `/v1/assistant`): a model reads (`proposes`), the agents work in stages, plates and
 * every unplaced statement start on the one model; and whether the plate's page is offered. */
export type StartSays = { modelReads: boolean; staged: boolean; platesOnModel: boolean; startOnModel: boolean; plates: boolean };

/** The first way the start box takes with a statement (`ask`, from `routeWorkspace`), once it names no design of the library: the
 * part's page, falling back to a template's first draft ("part-or-draft", a plate that starts on the one model) or to where the words
 * place it ("part"); a template's first draft ("draft"); the section the words name ("open"); or, naming none, the one model, the FEA
 * assistant or the pick of a section. The start box (`components/workspace/use-start.tsx`) does what this says, and the rewording bank
 * (`tests/rewordings.test.ts`) holds its many phrasings of each test to it, so the words decide one place in code. */
export function startWay(text: string, ask: WorkspaceAsk, says: StartSays): "part-or-draft" | "draft" | "part" | "open" | "model" | "fea" | "pick" {
  // a strip or a coupon to be followed past its first ply failure is a part, which the page its other words name cannot follow so far
  if (says.staged && says.modelReads && pulledToFailure(text)) return ask.route === "draft" ? "part-or-draft" : "part";
  // a plate with its sizes starts on the one model where the deployment says so, drawn and set up by the stages (ADR-0206 amendment 16),
  // and a plate held or loaded at a point or a corner starts there on every deployment: the plate's page cannot state that place (amendment 27)
  // and a flat panel that is only drawn, or stated with its damage, starts where damage and a patch can be set (ADR-0237 amendment 6)
  if (says.staged && says.modelReads && damagedPanel(text)) return ask.route === "draft" ? "part-or-draft" : "part";
  const onModel = drawsAPanel(text, ask, { plates: says.plates })
    || plateStartsOnModel(text, ask, { platesOnModel: says.platesOnModel, plates: says.plates })
    || (says.modelReads && plateNeedsAPart(text, ask, { plates: says.plates }));
  if (says.staged && onModel) return "part-or-draft";
  if (ask.route === "draft") return "draft";
  if (says.modelReads && startsAPart(text, ask)) return "part";
  if (ask.route === "workspace-open") return "open";
  // a statement that names no section: where the deployment says so it is worked on the one model, or answered by the FEA assistant
  // when it is a question, and no pick of a section is shown (ADR-0206 amendment 33)
  return unplacedGoesTo(text, ask, { startOnModel: says.staged && says.startOnModel });
}

const PANEL = /\b(?:panels?|plates?|sheets?|skins?|laminates?)\b/i;
/** Two sizes of a panel's face: "24 x 40 in", or one said wide (or tall) and one said long. */
const FACE = new RegExp(String.raw`(?<![\w.])${NUMBER}(?:${UNIT})?\s*(?:x|×|by)\s*${NUMBER}${UNIT}`, "i");
const WIDE = /\b(?:wide|width|tall|high|height)\b/i;
const LONG = /\b(?:long|length)\b/i;
const statesFace = (text: string): boolean => FACE.test(text) || (statesSizes(text) && WIDE.test(text) && LONG.test(text));

/** A part asked to be made: "draw a", "can you sketch me a", "I need a". "Make the panel 400 mm long" changes one that is there. */
const DRAWS = /^\s*(?:please\s+|(?:can|could|would|will)\s+you\s+(?:please\s+)?)?(?:draw|sketch|model|make|create|build|give\s+me|(?:i|we)(?:'d|’d|\s+would)?\s+(?:need|want|like))\s+(?:(?:me|us|up)\s+)*an?\b/i;
/** Work beyond the drawing: a load, a support, a layup, a strength, a study, a run, a test, or a part no flat panel is. */
const MORE_THAN_DRAWN = new RegExp([
  /\b(?:load\w*|forces?|pressure|press\w*|pull\w*|push\w*|bend\w*|shear\w*|twist\w*|torque|clamp\w*|support\w*|held|hold\w*|fixed|pinned|carr(?:y|ies|ied)|tak(?:es?|ing)\s+\d)\b/.source,
  /\b(?:pl(?:y|ies)|lay-?ups?|stacking|quasi\w*|cross-?ply|angle-?ply)\b|\[[-+±\d]/.source,
  /\b(?:stress\w*|strain\w*|strength|strong\w*|fail\w*|break\w*|buckl\w*|deflect\w*|stiff\w*|modulus|margin|safe\w*|weigh\w*|light\w*|frequenc\w*|vibrat\w*)\b/.source,
  /\b(?:optimi[sz]\w*|design\w*|stud(?:y|ies)|sweep|compare\w*|analy[sz]\w*|check\w*|solve\w*|run|mesh\w*|fea|report|test\w*|coupons?|specimens?|astm)\b/.source,
  /\b(?:sandwich|honeycomb|foam|cores?|ribs?|ribbed|stiffen\w*|stringers?|flanges?|webs?|spars?|wings?|tubes?|curv\w*|patch\w*|repair\w*|bond\w*|bolt\w*|joints?)\b/.source,
  /\b\d+(?:\.\d+)?\s*(?:k?N|lbf?|lbs|kips?|[kMG]?Pa|[kM]?psi|kg)\b/.source,
].join("|"), "i");

/** Whether a sentence only draws a flat panel: it asks for one to be made, states the two sizes of its face, and says nothing of what the
 * panel is for (ADR-0237 amendment 6). A panel with nothing said of its work may be given any, damage and a patch among it, so it is
 * drawn on the part's page; the plate's page takes neither. Words of other work leave a sentence where it went. */
export function drawsAPanel(text: string, ask: WorkspaceAsk, opts: { plates: boolean }): boolean {
  return ask.route === "draft" && ask.page === "coupon" && draftsPlate(text, opts.plates) && DRAWS.test(text) && statesFace(text) && !MORE_THAN_DRAWN.test(text);
}

/** A part said to be damaged already. Damage that is asked after ("where does damage start", "progressive damage") is a failure to find,
 * and plies that came apart, or a blow to be simulated, are nothing a part is solved with. */
const DAMAGED = /\bdamag(?:ed?|es|ing)\b|\bpunctur\w*|\bgouge[ds]?\b|\bdropped\s+tool\b|\b(?:took|taken|takes)\s+a\s+hit\b|\bburn(?:t|ed|s)?\b/i;
const DAMAGE_TO_FIND = /\bprogressive\w*|\b(?:initiat|onset|evol(?:v|ut)|propagat|toleran|criteri|delaminat|simulat|first|start|begin|mechanics)\w*(?:\s+\w+){0,3}\s+damag\w*|\bdamag\w*(?:\s+\w+){0,3}\s+(?:initiat|onset|evol(?:v|ut)|propagat|toleran|criteri|first|start|begin|mechanics|model)\w*|\bdelaminat\w*/i;
/** What a part with a hole in it is left with: "how much load does it still carry". */
const LEFT = /\b(?:still|now)\s+(?:carry|carries|take|takes|hold|holds)\b|\bload\s+(?:is|has)\s+(?:it\s+)?left\b|\bresidual\s+strength\b/i;
const HOLED = /\b(?:holes?|cracks?|cut)\b/i;
/** A bond or a patch worked by hand from its own values, which the repair's page reads. */
const BOND_STATED = /\b(?:adhesives?|glues?|bond(?:ed)?[\s-]?lines?|films?|pastes?|shear\s+modulus)\b|\b\d+(?:\.\d+)?\s*(?:kN|N|lbf?|lbs?)\s*\/\s*(?:mm|m|in)\b/i;

/** Whether a statement gives a flat panel by the two sizes of its face and says it is damaged, or asks what it still carries with a hole
 * in it (ADR-0237 amendment 6), with a third size beside the two, the damage's own: the part's page solves that panel undamaged, damaged and patched, which neither the plate's page nor
 * the repair's does. A coupon, a wing, a bolted patch, a bonded joint, a flush scarf and a repair stated by its bond's values keep their pages. */
export function damagedPanel(text: string): boolean {
  if (!PANEL.test(text) || !statesFace(text) || lengthsIn(text) < 3 || DAMAGE_TO_FIND.test(text) || !(DAMAGED.test(text) || (HOLED.test(text) && LEFT.test(text)))) return false;
  if (BOND_STATED.test(text) || readBolted(text) || readJoint(text) || readScarf(text) || /\b(?:coupons?|specimens?|astm|wings?|sandwich|honeycomb|tubes?|curved)\b/i.test(text)) return false;
  return !isQuestion(text.trim().split(/(?<=[.!?])\s+/)[0]) || LEFT.test(text);
}

const HELD_OR_LOADED = /\b(loads?|loaded|forces?|mass(es)?|weights?|pull(s|ed)?|push(es|ed)?|press(es|ed)?|h[ua]ng(s|ing)?|carr(y|ies|ying)|held|fixed|pinned|clamped|bolted|supported|rest(s|ing)?)\b|\d\s*(k?N|lbf?|kgf?|kg)\b/i;
const AT_A_POINT = /\b(at|on|from|to|off|under|near|by)\s+(?:(?:a|an|one|two|three|four|the|each|its|every|all|both)\s+)?(?:[a-z-]+\s+){0,2}?(corners?|point|points)\b/i;
const POINT_LOAD = /\b(point|concentrated|lumped)\s+(loads?|forces?|mass(es)?|weights?|supports?)\b/i;
const ASKS_A_RESULT = /\b(deflect\w*|displace\w*|stress\w*|strain\w*|tell|report|how\s+(much|far)|what)\b/i;

/** Whether a statement holds or loads its part at a point or a corner: a place a part names and the plate's page does not, whose
 * supports and loads go on an edge, the face, a hole or a tab (ADR-0206 amendment 27). It is read a piece of the sentence at a time: "a
 * 2 kg mass hung from one corner" and "resting on its four corners" are such places, a "point load" is one wherever it is put, and
 * "tell me the deflection at the free corner" is a place a result is read at, which every page takes. */
export function holdsOrLoadsAtAPoint(text: string): boolean {
  return text.split(/[,;:]\s|\.\s|\s(?:and|then|with)\s/i).some((piece) =>
    POINT_LOAD.test(piece) || (AT_A_POINT.test(piece) && HELD_OR_LOADED.test(piece) && !ASKS_A_RESULT.test(piece)));
}

/** Whether a plate the start box would draft onto the plate's page starts as a part instead, whatever the deployment says of plates
 * (ADR-0206 amendment 27): it states the two sizes a panel is drawn from, and it holds or loads the plate at a point or a corner, which
 * the plate's page cannot state and a part can. */
export function plateNeedsAPart(text: string, ask: WorkspaceAsk, opts: { plates: boolean }): boolean {
  return ask.route === "draft" && ask.page === "coupon" && statesSizes(text) && draftsPlate(text, opts.plates) && holdsOrLoadsAtAPoint(text);
}

/** The step that states a part as a design of the library at the statement's sizes (ADR-0215), in place of a panel and its holes. */
export const DESIGN_STEP = "use_design";

/** A library design a drawn part was stated as: the design with its sizes as drawn, and where each size came from (the engineer's
 * words with their quote, or the design's own value, the agent's to state). */
export type StatedDesign = { design: PartMatch; sources: Sources };

const isRecord = (value: unknown): value is Record<string, unknown> => typeof value === "object" && value !== null && !Array.isArray(value);

/** The design a plan's shape was stated as, read from its `use_design` step as the server kept it; null when the shape was stated by
 * its own sizes, or when the step does not read (the part is then a drawn part with no design named). */
export function statedDesign(plan: Pick<Plan, "steps"> | null | undefined): StatedDesign | null {
  const change = plan?.steps.find((s) => s.tool === DESIGN_STEP)?.change;
  if (!change || !isRecord(change.description) || !isRecord(change.design) || !isRecord(change.shown) || !isRecord(change.sources)) return null;
  const { id, sizes: values } = change.design;
  const { name, sizes: about } = change.shown;
  if (typeof id !== "string" || typeof name !== "string" || !isRecord(values) || !Array.isArray(about)) return null;
  const sizes: PartMatch["sizes"] = [];
  const sources: Sources = {};
  for (const size of about) {
    if (!isRecord(size) || typeof size.name !== "string" || typeof size.role !== "string" || typeof size.unit !== "string") return null;
    const value = values[size.name];
    const from = change.sources[size.name];
    if (typeof value !== "number" || !Number.isFinite(value) || !isRecord(from)) return null;
    const said = from.source === "said" && typeof from.quote === "string";
    sizes.push({ name: size.name, role: size.role, unit: size.unit, value, measured: false });
    sources[size.name] = said ? { source: "said", quote: from.quote as string } : { source: "agent", quote: null };
  }
  return { design: { design: id, name, kind: "", sizes, drawn: change.description }, sources };
}

/** A part's start as the start box shows it: the plan's lines, the description to draw and the statement that goes on whole. */
export type PartStart = { id: string; lines: string[]; description: Record<string, unknown>; statement: string };

/** What the start box does with the API's answer: show the plan, say the question asked back under the box, or answer as before
 * (refused, no model, the day's planned requests used, or an answer the page cannot read). */
export type StartOutcome =
  | { show: "plan"; start: PartStart }
  | { show: "question"; heading: string; words: string }
  | { show: "as-before" };

const isObject = (value: unknown): value is Record<string, unknown> => typeof value === "object" && value !== null && !Array.isArray(value);

export function startOutcome(plan: Plan): StartOutcome {
  if (plan.state === "question" && plan.question) return { show: "question", heading: "One question first", words: plan.question };
  if (plan.state !== "proposed") return { show: "as-before" };
  const description = plan.steps.find((s) => s.tool === "panel" || s.tool === DESIGN_STEP)?.change?.description;
  const words = plan.steps.find((s) => s.tool === "carry")?.change?.words;
  if (!isObject(description) || typeof words !== "string" || !words.trim()) return { show: "as-before" };
  return { show: "plan", start: { id: plan.id, lines: plan.steps.map((s) => s.line), description, statement: words } };
}

/** Where a drawn part waits for the part's page: this tab's session storage, read once. */
export const PART_START_KEY = "anisotropy-part-start";
/** One left longer than this is not opened: the engineer has moved on. */
const PART_START_MS = 10 * 60 * 1000;
/** The name the drawn file carries on the page; it is sent nowhere. */
export const DRAWN_FILE_NAME = "part-from-your-words.step";

/** A part's start as it is handed to the part's page: the statement, whole, and the STEP file it was drawn as, in base64. With no
 * file (`null`, ADR-0206 amendment 9) the statement alone goes on: the part's page asks the agents, whose first stage states the shape
 * and draws it on the engineer's word. */
export type DrawnStart = { statement: string; file_base64: string | null };

type SessionLike = { getItem(key: string): string | null; setItem(key: string, value: string): void; removeItem(key: string): void };

export function putPartStart(storage: SessionLike | null | undefined, drawn: DrawnStart, now = Date.now()): boolean {
  try { storage?.setItem(PART_START_KEY, JSON.stringify({ at: now, drawn })); return Boolean(storage); } catch { return false; }
}

/** The drawn part left for the part's page, once: read and removed. Null when none was left, it is older than ten minutes, or storage
 * is blocked. */
export function takePartStart(storage: SessionLike | null | undefined, now = Date.now()): DrawnStart | null {
  try {
    const stored = storage?.getItem(PART_START_KEY);
    if (!stored) return null;
    storage?.removeItem(PART_START_KEY);
    const payload = JSON.parse(stored) as { at?: unknown; drawn?: Partial<DrawnStart> };
    const drawn = payload.drawn;
    if (!drawn || typeof payload.at !== "number" || now - payload.at > PART_START_MS) return null;
    if (typeof drawn.statement !== "string" || !drawn.statement.trim()) return null;
    if (drawn.file_base64 === null) return { statement: drawn.statement, file_base64: null };
    if (typeof drawn.file_base64 !== "string" || !drawn.file_base64) return null;
    return { statement: drawn.statement, file_base64: drawn.file_base64 };
  } catch {
    return null;
  }
}

/** A base64 text as its bytes, or null when it is not base64. */
export function bytesOf(base64: string): Uint8Array | null {
  try {
    const text = atob(base64);
    const bytes = new Uint8Array(text.length);
    for (let i = 0; i < text.length; i += 1) bytes[i] = text.charCodeAt(i);
    return bytes;
  } catch {
    return null;
  }
}
