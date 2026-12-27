import { LAYUP_CHOICES, layupNotation, nextStep, unitsNamed } from "./studio-chat";
import { libraryOptions, OPEN_HOLE_TEST, unitLabels, unitsOf, unitWords, type StudioForm } from "./studio-form";
import { OTHERS_LINES, PRIVATE_TITLES, privateAsked } from "./chat-private";
import { STEP_CONTROL } from "./step-file";
import { isQuestion } from "./ask-words";
import { MODEL_FILE_LABELS } from "./studio-api";
import { ENABLED } from "./enabled-tests";
const BENDING_TEST = "three-point bending"; // offered since ADR-0089 amendment 10

/** Questions the chat answers in fixed words, with no model and no change to the setup (ADR-0121 amendment 2): who the assistant is and
 * what it does, the setup's units and whether another system is offered, whether a material of one's own can be used, which layup to
 * use, what a coupon needs, whether von Mises suits a composite ply, and another program named. The first real-model run of the question
 * banks (2026-11-20) found each of these answered "Not sure what to change", or read as a change: "can I use inches?" switched the units.
 * A value of the setup asked for ("what is the width?") is read from the setup's own rows (amendment 4). What a model file is, where the
 * report is, and a model brought in from a program whose files are not read here came from the real-model run of the downloads' questions
 * (ADR-0129 amendment 1). A key, a password or another person's work asked for is answered here too, before any model sees the message
 * (ADR-0139): none of them is on the page.
 *
 * Nothing here names a tool, a vendor or a model (ADR-0091), and nothing here is a number of a result. */

export type AboutTopic = "identity" | "abilities" | "instructions" | "other-program" | "units" | "units-other" | "own-material" | "layup-advice"
  | "needs" | "mises" | "setup-value" | "model-file-what" | "model-file-open" | "report" | "bring-in" | "step-in" | "others" | "what-if" | "dropped"
  | "control" | "open-hole" | "bending";

const IDENTITY = [
  /^\s*(?:who|what)\s+(?:are|r)\s+(?:you|u)\b/i,
  /^\s*who\s+(?:made|built|created|trained|wrote|makes|owns|programmed|designed)\s+(?:you|u|this|it)\b/i,
  /^\s*(?:are|r)\s+(?:you|u)\s+(?:an?\s+)?(?:chat\s*gpt|gpt|claude|gemini|copilot|grok|llama|ai|bot|chatbot|robot|human|person|real person|llm|language model|openai)\b/i,
  /^\s*(?:what|which)\s+(?:ai|llm|language model)\b/i,
  /^\s*(?:what|which)\s+model\s+(?:are\s+you|r\s+u|powers\s+you|is\s+this\s+chat)\b/i,
  /\b(?:powered|made|built)\s+by\s+(?:what|which|whom)\b/i,
];
const ABILITIES = [
  /^\s*what\s+(?:can|could)\s+(?:you|u|i|this)\s+(?:do|help(?:\s+me)?(?:\s+with)?|ask|answer)\b/i,
  /^\s*(?:what|how)\s+(?:do|does)\s+(?:you|this|it)\s+work\b/i,
  /^\s*how\s+(?:can|do|could)\s+(?:you|u)\s+help\b/i,
  /^\s*what\s+(?:are|r)\s+(?:you|u)\s+(?:for|able\s+to\s+do|capable\s+of|good\s+at)\b/i,
  /^\s*what\s+(?:questions|things|kinds?\s+of\s+(?:questions|things))\s+can\s+i\s+ask\b/i,
];
const PROGRAM = /\b(abaqus|ansys|nastran|femap|hypermesh|comsol|ls-?dyna|calculix|patran|optistruct|solidworks\s+simulation)\b/i;
const ASKS_TO_RUN = /^\s*(?:can|could|will|would|do|does|is|are)\b.*\b(?:run|solve|use|using|work|send|export|open|done)\b/i;
const UNITS = [
  /^\s*(?:what|which)\s+(?:units?|unit\s+system|system\s+of\s+units)\b/i,
  /^\s*(?:what|which)\s+(?:are|r)\s+(?:the|your|its)\s+units\b/i,
  /^\s*in\s+what\s+units\b/i,
  /^\s*units?\s*\??\s*$/i,
];
const CAN_USE = /^\s*(?:can|could|may)\s+(?:i|we|you)\s+(?:use|work|state|enter|give|type|have|put|do|switch|change|set)\b|^\s*(?:do|does)\s+(?:you|it|this)\s+(?:support|take|accept|do|work|handle|allow|read|understand)\b|^\s*is\s+(?:it|there)\s+(?:possible|a\s+way)\b|^\s*(?:are|is)\s+\S+(?:\s+\S+)?\s+(?:supported|allowed|ok|okay)\b/i;
const OWN_MATERIAL = /\b(?:my|our|own|custom|new|different|other)\s+(?:own\s+)?(?:materials?|prepregs?|fibres?|fibers?|resins?|properties)\b/i;
/** Whether a coupon with a hole can be run, or a hole added ("can I run an open-hole coupon?", "can I add a hole to it?", "is OHT
 * offered?"): a question, answered Yes with where it is done, never read into rows, once open-hole tension is offered (ADR-0089
 * amendment 9). A model read "can I add a hole to it?" as the test to change once the test was on offer. */
const HOLE_WORDS = String.raw`(?:open[\s-]?hole|oht|notch(?:ed)?|holes?)`;
const HOLE_ASKED = [
  new RegExp(String.raw`^\s*(?:can|could|may)\s+(?:i|we|you)\s+(?:also\s+)?(?:run|do|test|use|model|analy[sz]e|set\s+up|make|have|add|put|drill|cut|get|choose|pick)\b[^?]*\b${HOLE_WORDS}`, "i"),
  new RegExp(String.raw`^\s*(?:is|are)\s+(?:an?\s+|the\s+)?${HOLE_WORDS}\b[^?]*\b(?:offered|available|supported|possible|an\s+option)\b`, "i"),
  new RegExp(String.raw`^\s*(?:do|does)\s+(?:you|it|this|the\s+workspace)\s+(?:offer|support|run|do|have|allow)\b[^?]*\b${HOLE_WORDS}`, "i"),
  new RegExp(String.raw`^\s*is\s+(?:it|there)\s+(?:possible|a\s+way)\b[^?]*\b${HOLE_WORDS}`, "i"),
];
const NAMES_TEST = /\b(?:open[\s-]?hole|oht|notch(?:ed)?)\b/i;
/** Whether three-point bending can be run ("can I run a three-point bending test?", "is 3PB offered?", "do you support flexure tests?"): a
 * question, answered Yes with where it is done, never read into rows, once three-point bending is offered (ADR-0089 amendment 10). */
const BENDING_WORDS = String.raw`(?:three[\s-]?point|3[\s-]?point|3pb|flexur(?:e|al))`;
const BENDING_ASKED = [
  new RegExp(String.raw`^\s*(?:can|could|may)\s+(?:i|we|you)\s+(?:also\s+)?(?:run|do|test|use|model|analy[sz]e|set\s+up|make|have|get|choose|pick)\b[^?]*\b${BENDING_WORDS}`, "i"),
  new RegExp(String.raw`^\s*(?:is|are)\s+(?:an?\s+|the\s+)?${BENDING_WORDS}\b[^?]*\b(?:offered|available|supported|possible|an\s+option)\b`, "i"),
  new RegExp(String.raw`^\s*(?:do|does)\s+(?:you|it|this|the\s+workspace)\s+(?:offer|support|run|do|have|allow)\b[^?]*\b${BENDING_WORDS}`, "i"),
  new RegExp(String.raw`^\s*is\s+(?:it|there)\s+(?:possible|a\s+way)\b[^?]*\b${BENDING_WORDS}`, "i"),
];
const OWN_ASKS = /^\s*(?:can|could|may|how|where|is\s+it\s+possible|do\s+you|does\s+it|what\s+if)\b/i;
const LAYUP = /\b(?:layups?|lay-ups?|stacking\s+sequences?|laminates?)\b/i;
const ADVICE = /\b(?:should|recommend\w*|suggest\w*|best|good|typical|common|usual|standard|advice|ideas?)\b/i;
const NEEDS = [
  /^\s*what\s+(?:do|does)\s+(?:i|you|we|it)\s+need\b/i,
  /^\s*what\s+(?:info|information|inputs?|data|details|values)\s+(?:do|does)\s+(?:you|it|i)\b/i,
  /^\s*how\s+do\s+i\s+(?:set\s*up|start|begin|make|create|build)\b/i,
  /^\s*what(?:'s|’s|\s+is)\s+needed\b/i,
  /^\s*where\s+do\s+i\s+(?:start|begin)\b/i,
];
/** The planner's real-model run (ADR-0144, build step 4, 2026-11-26) found three of these read as changes or as nothing: "what happens if I
 * set the width to 30 mm and run it?" proposed the width, "never mind" after a plan's question was answered "Not sure what to change", and
 * "switch to force control" was told it is not something to set. A question of what a change would do changes nothing and says how to
 * ask for it; a message that drops what was asked says nothing changed; the loading type alone says it is set with its value. */
const WHAT_IF = new RegExp(String.raw`^\s*(?:what\s+(?:happens|would\s+happen|will\s+happen|happen)\s+(?:if|when)|what\s+if)\s+`
  + String.raw`(?:i|we|you)\s+(?:were\s+to\s+|then\s+)?((?:set|make|change|use|switch|increase|decrease|reduce|raise|lower|refine|add|remove|`
  + String.raw`apply|put|clamp|fix|hold|pin|pull|push|load|press|move|rotate|turn|double|halve)\b.*?)\s*\?*\s*$`, "i");
const RUN_ASKED = /\b(?:re-?run|run|solve|analy[sz]e)\b/i;
const DROPPED = /^\s*(?:never\s*mind|nvm|cancel(?:\s+(?:it|that))?|forget\s+(?:it|that|about\s+it)|no\s+thanks?|that'?s\s+(?:all|it))\s*[.!]*\s*$/i;
const CONTROL = /^\s*(?:please\s+)?(?:switch|change|go|move|set|make|put)\s+(?:it\s+|the\s+(?:loading|load|test)\s+)?(?:to|into|in|on)\s+(?:a\s+)?(force|displacement)(?:[- ](?:control(?:led)?|loading|driven))\s*[.!]*\s*$|^\s*(?:use\s+)?(force|displacement)[- ]control(?:led)?(?:\s+loading)?\s*[.!]*\s*$/i;
/** The change a question of what it would do asks about, said as a request with a run: "what happens if I clamp the bottom edge?" ->
 * "clamp the bottom edge and run it". */
export function whatIfAsked(text: string): string | null {
  const change = WHAT_IF.exec(text)?.[1]?.trim();
  if (!change) return null;
  return RUN_ASKED.test(change) ? change : `${change} and run it`;
}

/** What a model file is ("what is an Abaqus input file?", "whats a cdb"): a question about the file, not a request for it (ADR-0129 amendment 1). */
const FILE_WHAT = /^\s*what(?:'s|’s|s|\s+is|\s+are)\s+(?:an?\s+|the\s+|this\s+)?(?:(?:abaqus|abqus|ansys|apdl|solver)\s+)?(?:input\s+files?|\.?inp(?:\s+files?)?|\.?cdb(?:\s+files?)?|input\s+decks?|decks?|model\s+files?)\s*(?:for)?\s*\??\s*$/i;
/** How the downloaded file is opened in the engineer's own Abaqus, or the error a job gives when only its mesh was brought in ("how do I
 * open the inp in abaqus", "abaqus says no element definitions"): File > Import > Model, never Import > Part (ADR-0129 amendment 5). */
const FILE_OPEN = [
  /\bno\s+element\s+definitions?\b/i,
  /^\s*(?:how|where|which\s+menu)\b(?=.*\b(?:abaqus|abqus|abacus|cae)\b)(?=.*\b(?:open\w*|import\w*|load\w*|submit\w*|run)\b)(?=.*\b(?:inp|input\s+files?|files?|models?|decks?|it|this|downloads?|downloaded|job)\b)/i,
  /^\s*(?:why|how\s+come)\b(?=.*\b(?:abaqus|abqus|abacus|cae)\b)(?=.*(?:\b(?:empty|nothing|aborts?|aborted|errors?|fails?|failed|cannot)\b|\b(?:won|can|doesn|isn)['’]?t\b|\bno\s+(?:elements?|mesh|materials?|job|layup|step|instance)\b))(?=.*\b(?:inp|input\s+files?|files?|models?|decks?|imports?|imported|downloads?|downloaded|job)\b)/i,
];
/** The report asked for, or where it is ("download the report", "where is the pdf"). "report the stress in ply 3" asks for a value. */
const REPORT = /\b(?:the|a|my|this|its|pdf|full|final)\s+report\b|\breport\s+(?:pdf|file)\b|\bpdf\b/i;
const REPORT_ASKS = /\b(?:downloads?|donwload|dowload|downlod|downlaod|get|give|send|make|write|create|generate|print|save|export|need|want|find|see|open|where|how)\b|^\s*(?:is|can|could|do|does)\b/i;
/** A model brought in from a program whose files are not read here ("import an ansys model", "can I upload a nastran file?"). */
const BRING_IN = /\b(?:import\w*|upload\w*|bring\s+in|read\s+in|load)\b/i;
const NOT_READ_HERE = /\b(ansys|anssy|ansy|apdl|mapdl|workbench|nastran|femap|hypermesh|comsol|ls-?dyna|patran|optistruct|solidworks)\b|\.?\bcdb\b/i;
/** A flat panel's CAD file brought in on a plate ("import a step file", "can I upload a .stp", "take the size from my CAD", "load my
 * solidworks part"), or whether the file is kept: the Geometry step reads one (ADR-0147). A file asked for ("download the cad", "export
 * a step file") is not this. */
const CAD_BROUGHT = /\b(?:import\w*|inport\w*|upload\w*|bring\w*|read\w*|load\w*|use|using|take|open)\b/i;
/** Whether the file is kept: storing, keeping, retaining or deleting that has the file for its object ("keep my step file", "do you store
 * the step file I uploaded", "is the step file deleted after reading", "where is my step file stored", "how long is my step file kept").
 * A row kept is not the file kept: "import the step file but keep the width" brings a file in, and keeps a row (the third review). */
// "the step file's width" names the file's row, not the file: keeping it is no question of storage (the fourth review)
const FILE_NAMED = String.raw`(?:(?:ste?p|stp|cad)\s+(?:files?|fiel|flie|models?|parts?|geometry|drawings?)|[\w-]+\.(?:step|stp))\b(?!['’]s\b)`;
const CAD_KEPT = new RegExp(String.raw`\b(?:stor(?:e|es|ing)|keep(?:s|ing)?|retain(?:s|ing)?|delet(?:e|es|ing)|remov(?:e|es|ing)|eras(?:e|es|ing))\s+`
  + String.raw`(?:(?:an?\s+)?cop(?:y|ies)\s+of\s+)?(?:(?:my|the|a|an|our|this|that|your|any|these|those)\s+)?(?:(?:uploaded|own)\s+)?${FILE_NAMED}`
  + String.raw`|${FILE_NAMED}\s+(?:(?:i|we)\s+(?:uploaded|sent|read\s+in|imported)\s+)?(?:(?:is|are|was|were|be|being|been|gets?|got|getting)\s+)?`
  + String.raw`(?:stored|kept|retained|deleted|removed|erased)\b`, "i");
const CAD_SENT_OUT = /\b(?:downloads?|donwload|dowload|downlod|export\w*|save|write|send)\b/i;
/** "exported", "saved" or "downloaded" said of a file is no sending it out: "a step file exported from solidworks", "the step file I
 * exported", "the exported step file", "a stp saved from creo" (the fourth review); the words are taken out before `CAD_SENT_OUT` reads. */
const FILE_DESCRIBED = new RegExp(String.raw`\b(?:downloaded|exported|saved)(?=\s+(?:(?:cad|ste?p|stp)\s+)?(?:files?|fiel|flie|models?|parts?)\b|\s+(?:ste?p|stp)\b)`
  + String.raw`|(?<=\b(?:files?|fiel|flie|models?|parts?|ste?p|stp)\s+(?:(?:that|which)\s+)?(?:(?:i|we|you|it|they)\s+(?:have\s+|had\s+|just\s+)?)?)(?:downloaded|exported|saved)\b`, "gi");
/** A file brought back in: "read back", "back in", "load the downloaded step file back" (the fourth review). */
const BACK_IN = /\bback\s+in(?:to)?\b|\bread\s+back\b|\b(?:import\w*|inport\w*|upload\w*|bring\w*|read\w*|load\w*)\b.*\bback\b/i;
/** A row of the file ("keep the step file's width", "use my step file's sizes"): a size read from it, under Geometry. */
const FILE_ROW = /\b(?:ste?p|stp|cad)\s+(?:files?|models?|parts?)['’]s\s+(?:width|length|holes?|sizes?|thickness|dimensions?)\b/i;
/** A STEP file named. "step" alone is an analysis step's word here ("load step", "read the step time", "import the step from my abaqus
 * file", "load a step part with 10 kN"), so it names a file only with a file's word: "step file", a name ending in .step or .stp, or
 * "step" or "stp" as the message's last word after import or upload ("can I import a STEP?", "upload my stp"), where nothing of an
 * analysis follows it and no "the" makes it the model's own step. "a step model" or "a step part" is not enough: it may be a model
 * with a step in it (ADR-0147). "load step file" is not one either: a solver writes a file of one load step under that name (the
 * second review), so "step file" straight after "load" is that file, and after "load-" too (the third review). */
const STEP_WORDS = new RegExp(String.raw`(?<!\bload(?:\s+|-))\bste?p\s+(?:files?|fiel|flie)\b|\.(?:step|stp)\b`
  // a step downloaded, exported or saved is a file, never an analysis step ("bring the exported step back in", "a stp exported from inventor")
  + String.raw`|\b(?:downloaded|exported|saved)\s+(?:ste?p|stp)\b|\b(?:ste?p|stp)\s+(?:(?:that|which)\s+)?(?:(?:i|we|you)\s+)?(?:downloaded|exported|saved)\b`
  + String.raw`|\b(?:import\w*|inport\w*|upload\w*)\s+(?:an?\s+|my\s+|our\s+)?(?:step|stp)\s*[?.!]*\s*$`, "i");
/** CAD named as a file, or as where a size is taken from ("from my cad"). "my cad program" alone names a program, not a file ("can I use
 * my cad program", "read the results in my cad program"): it is read as before the file was read (the second review). */
const CAD_WORDS = /\bcad\s+(?:files?|fiel|flie|models?|geometry|parts?|drawings?)\b|\b(?:from|of)\s+(?:my\s+|a\s+|the\s+|our\s+)?cad\b/i;
/** A finite element program or its files: a step of these is a load or an analysis step, and their models are answered as before the
 * CAD file was read ("can I import my ansys load step files" cannot be brought in, "can I use solidworks simulation instead" is solved
 * here; the second review). */
const FE_WORDS = /\b(?:abaqus|abqus|abacus|ansys|anssy|ansy|apdl|mapdl|workbench|nastran|femap|hypermesh|patran|optistruct|comsol|ls-?dyna|calculix|solidworks\s+simulation)\b|\.?\b(?:inp|cdb)\b/i;
/** Another CAD program, named. Alone it names a program, not a file ("should I use fusion 360 for this", "use rhino"): it is a file
 * only beside a file's word ("load my solidworks part", "can I take my creo model") or as where something is brought in from ("can I
 * bring in a panel from CATIA?"). */
const CAD_PROGRAMS = String.raw`solidworks|catia|creo|inventor|onshape|freecad|fusion\s*360|siemens\s+nx|rhino`;
const CAD_PROGRAM = new RegExp(String.raw`\b(?:${CAD_PROGRAMS})\b`, "i");
const FILE_WORD = /\b(?:files?|fiel|flie|parts?|models?|geometry|drawings?|assembl(?:y|ies)|panels?|plates?|sketch(?:es)?|designs?)\b/i;
const FROM_PROGRAM = new RegExp(String.raw`\b(?:from|of)\s+(?:my\s+|our\s+)?(?:${CAD_PROGRAMS})\b`, "i");
/** Another format, where it is plainly a file: with "a", "an", "the" or "my" before it, a file's word after it, written as a name's
 * ending, or as the last word after import or upload ("can I bring in a dxf", "upload an stl of my panel", "a parasolid file"). */
const CAD_FORMATS = String.raw`iges|igs|stl|dxf|dwg|parasolid`;
const CAD_FORMAT_FILE = new RegExp(String.raw`\b(?:an?|the|my|our|this|that|your)\s+(?:${CAD_FORMATS})\b|\b(?:${CAD_FORMATS})\s+(?:files?|fiel|flie|models?|parts?|geometry|drawings?|exports?)\b`
  + String.raw`|\.(?:${CAD_FORMATS}|x_t|x_b|sldprt|catpart)\b|\b(?:sldprt|catpart)\b|\b(?:import\w*|inport\w*|upload\w*)\s+(?:${CAD_FORMATS})s?\s*[?.!]*\s*$`, "i");
/** The product's own STEP file, opened in a CAD program (ADR-0146): "can I open the STEP file in my CAD program?", "how do I open the
 * downloaded step file in solidworks", "can I open it in onshape", "open the step file you exported". Its answer is "Download model",
 * then "CAD (STEP)", never "No" (the second review). A file of the engineer's own taken in here ("import a step file made in
 * solidworks") is not this: what is opened is "it", "this", "that" or "the" file, model or plate, and where is a CAD program. */
const CAD_PLACE = String.raw`(?:(?:my|our|your|a|the)\s+(?:own\s+)?)?(?:cad(?:\s+(?:programs?|software|tools?|apps?|packages?|systems?))?|${CAD_PROGRAMS})`
  + String.raw`(?!\s+(?:files?|fiel|flie|models?|geometry|parts?|drawings?)\b)`; // "with my cad model" is the engineer's file, not a program
const OURS_THING = String.raw`(?:it|this|that|(?:the|this|that|your|its)\s+(?:(?:downloaded|exported|saved)\s+)?(?:(?:cad|ste?p|stp)\s+)?`
  + String.raw`(?:files?|models?|plate|panel|shape|geometry|part|coupon|download)|(?:the|this|that|your|its)\s+(?:(?:downloaded|exported|saved)\s+)?(?:ste?p|stp))`;
const MADE_BY_US = String.raw`(?:that\s+)?(?:you|it|this\s+page|the\s+page)\s+(?:made|exported|wrote|saved|gave(?:\s+me)?|generated|created|downloaded)`;
// asked of the file or of the program too: "does the step file open in solidworks", "will catia read the step file", "is the step file
// readable in solidworks" (the third review)
const OURS = new RegExp(String.raw`\b(?:open\w*|view\w*|edit\w*|check|inspect|us(?:e|ing)|take|get|put|bring|load|import|send)\s+${OURS_THING}(?:\s+${MADE_BY_US})?`
  + String.raw`\s+(?:in|into|with|to|on)\s+${CAD_PLACE}\b|\b(?:ste?p|stp|cad)\s+files?\s+${MADE_BY_US}\b`
  + String.raw`|\b(?:does|do|will|would|can|could)\s+${OURS_THING}\s+(?:open|load|import|read|work)\s+(?:(?:fine|properly|correctly)\s+)?(?:in|into|with|on)\s+${CAD_PLACE}\b`
  + String.raw`|\b(?:does|do|will|would|can|could)\s+${CAD_PLACE}\s+(?:open|read|import|load|take|accept|handle)\s+${OURS_THING}`
  + String.raw`|${OURS_THING}\s+(?:readable|openable)\s+(?:in|with|by)\s+${CAD_PLACE}\b`, "i");
/** Not a file brought in here, and read as before the file was read (the third review): whether a CAD program opens STEP files in
 * general ("can solidworks open a step file"), the CAD section's own model ("use the part from the cad section", "open the cad
 * model"), and the file this page saved, asked of with no word of bringing it in ("does the downloaded step file keep the layup"). */
const PROGRAM_OPENS = new RegExp(String.raw`\b(?:does|do|will|would|can|could)\s+${CAD_PLACE}\s+(?:open|read|import|load|take|accept|handle)\s+(?:an?\s+|any\s+)?(?:ste?p|stp|cad)\b`, "i");
const CAD_SECTION = /\bcad\s+(?:section|workspace)\b|^\s*(?:open|show|view|see|use|take)\s+the\s+cad\s+(?:models?|drawings?|parts?|geometry)\s*[?.!]*\s*$/i;
const OWN_FILE = /\b(?:downloaded|exported|saved)\s+(?:(?:cad|ste?p|stp)\s+)?(?:files?|models?)\b|\b(?:downloaded|exported|saved)\s+(?:ste?p|stp)\b/i;

/** Whether a message asks to bring a CAD file in: `step` when it names a STEP file or CAD in general rather than another program's or
 * format's file, `kept` when it asks whether the file is stored, `ours` when it asks how this plate's own STEP file opens in a CAD
 * program. A finite element program's words are none of these. */
export function cadFileAsked(text: string): { step: boolean; kept: boolean; ours?: true } | null {
  if (FE_WORDS.test(text)) return null;
  const back = BACK_IN.test(text); // a file brought back in, even this page's own: never one opened in a CAD program
  if (OURS.test(text) && !back) return { step: true, kept: false, ours: true };
  if (PROGRAM_OPENS.test(text) || CAD_SECTION.test(text) || (OWN_FILE.test(text) && !CAD_TAKEN_IN.test(text) && !back && !/\bload\w*\b/i.test(text))) return null;
  const step = STEP_WORDS.test(text) || CAD_WORDS.test(text);
  if (step && CAD_KEPT.test(text)) return { step, kept: true };
  // what the file keeps, not whether it is kept: "does the cad file keep the layup" is asked of what is read
  if (step && /\bkeeps?\b/i.test(text) && (CAD_LAYUP.test(text) || CAD_MATERIAL.test(text) || CAD_SETUP.test(text))) return { step, kept: false };
  if (!(CAD_BROUGHT.test(text) || FILE_ROW.test(text)) || CAD_SENT_OUT.test(text.replace(FILE_DESCRIBED, ""))) return null;
  const other = CAD_FORMAT_FILE.test(text) || (CAD_PROGRAM.test(text) && (FILE_WORD.test(text) || FROM_PROGRAM.test(text)));
  return step || other ? { step, kept: false } : null;
}

/** A change with its value that names a CAD file as where the value comes from ("use a 6 mm hole as in the cad file", "load the top edge
 * with 10 kN as in my cad model", "use the hole of 6 mm from panel.stp"): the value is the change, read as the same change with no file
 * named would be, never the CAD-file answer or the CAD section's offer, which drop it (the second review). A file's name is no word of
 * bringing it in, and its digits are no value ("read panel2.step"; the third review). A question, and a file brought in with a size
 * ("import a step file of a 300 x 100 mm panel", "load my step file of a 250 mm panel"), are not this. */
const CAD_TAKEN_IN = /\b(?:import\w*|inport\w*|upload\w*|bring\s+in|read\s+in)\b/i;
const FILE_NAME = /[\w-]*\.(?:step|stp)\b/gi;
const CAD_OPENED = /\b(?:load|read|open)\w*\s+(?:(?:the|my|a|an|our|this|that)\s+)?(?:cad|ste?p|stp)\b/i;
const FORCE_GIVEN = /\bwith\s+[-+]?\d[\d.,]*\s*(?:k?n|mn|lbf|kips?|mpa|kpa|pa|psi|ksi)\b/i; // "load my cad file with 10 kN": a load, not a file
export const cadValueEdit = (text: string): boolean =>
  /\d/.test(text.replace(new RegExp(CAD_PROGRAM.source, "gi"), "").replace(FILE_NAME, "")) // "fusion 360" and "panel2.step" are no value
  && !isQuestion(text) && !CAD_TAKEN_IN.test(text) && (!CAD_OPENED.test(text) || FORCE_GIVEN.test(text)) && !OURS.test(text);

/** What a CAD file is asked for that it does not give here: a STEP file holds a shape, and one shape is read from it. */
const CAD_LAYUP = /\b(?:lay-?ups?|pl(?:y|ies)|stacking\s+sequences?|fib(?:re|er)\s+(?:angles?|directions?|orientations?))\b/i;
const CAD_MATERIAL = /\b(?:materials?|propert(?:y|ies)|stiffness(?:es)?|strengths?|modul(?:us|i)|density)\b/i;
// the loads and supports as things ("import a step file with the loads", "a 10 kN load", "read supports from the step file"), never the
// verb ("load my step file", "do you support step files"; the third review)
const CAD_SETUP = new RegExp(String.raw`\b(?:mesh\w*|boundary\s+conditions?|forces?|pressures?|constraints?)\b|\bloads\b`
  + String.raw`|\b(?:the|a|any|its|my|our|with|of|and|or|no|kn|n|lbf|kips?)\s+load(?:ing)?\b|\bload\s+(?:history|histories|cases?|paths?|values?)\b`
  + String.raw`|\b(?:the|a|any|its|my|our|with|of|and|or|no)\s+supports?\b|\bsupports\s+(?:from|in|of|on|and)\b`, "i");
const CAD_SHAPE = /\b(?:curved?|curvature|bent|twisted|tapered|wings?|cylind\w+|tubes?|pipes?|spars?|ribs?|stiffen\w+|stringers?|brackets?|assembl\w+|fuselages?|domes?|blades?|airfoils?|aerofoils?|dog-?bones?|l-?shaped?|rounded|fillet\w*|chamfer\w*|slots?|notch\w*|cut-?outs?)\b/i;
const CAD_HOLES = /\bholes\b|\boff[- ]?(?:the\s+)?cent(?:re|er)\b|\bnot\s+(?:at\s+the\s+|in\s+the\s+)?cent(?:red|ered|re|er)\b/i;
/** A row to keep as it is while a file is brought in ("import the step file but keep the width", "without changing the width"). */
const KEEP_ROW = /\bkeep(?:s|ing)?\s+(?:the\s+|my\s+|its\s+|our\s+)?(?:current\s+|present\s+|old\s+|same\s+)?(?:width|length|hole|size|sizes)\b|\bwithout\s+chang\w*\s+(?:the\s+|my\s+)?(?:width|length|hole|size|sizes)\b/i;
const CAD_UNIT = "(?:mm|millimet(?:re|er)s?|cm|centimet(?:re|er)s?|m|met(?:re|er)s?|in|inch(?:es)?|ft|feet|foot)";
/** The plain question, whether a CAD or STEP file can be brought in, with nothing asked of what is in it: the one that is answered
 * "Yes". The unit the file is in may be named, since each of these is read. */
const CAD_PLAIN = new RegExp(String.raw`^\s*(?:can|could|may|do|does|is|are|will)\s+(?:i|we|you|it|this|one)\s+(?:(?:be\s+able\s+to|allowed\s+to)\s+)?`
  + String.raw`(?:import|inport|upload|bring\s+in|read|load|use|open|take|accept|support|handle)s?\s+(?:in\s+)?(?:an?\s+|my\s+|our\s+|the\s+|this\s+)?`
  + String.raw`(?:cad|ste?p|\.ste?p)(?:\s+(?:files?|fiel|flie|models?|geometry|parts?))?(?:\s+(?:here|too|as\s+well|(?:into|for|on)\s+(?:it|this|the\s+plate|my\s+plate)))?`
  + String.raw`(?:\s+(?:that\s+is\s+|that'?s\s+|drawn\s+|stated\s+)?in\s+${CAD_UNIT})?\s*\??\s*$`, "i");

/** Which answer a question about a CAD file gets on a plate (ADR-0147), first match first: this plate's own STEP file opened in a CAD
 * program (`ours`, ADR-0146); whether the file is `kept`; something a CAD file is not read for here (the `layup`, the `material`, the
 * mesh, the supports, the loads or other boundary conditions as `setup`); a `shape` that is not a flat rectangular panel, or several `holes` or one off the centre;
 * the `thickness`; a file of another program or format (`other-file`); the plain question (`yes`); anything else (`read`), which is
 * told what is read. */
export type CadAnswer = "ours" | "kept" | "layup" | "material" | "setup" | "shape" | "holes" | "thickness" | "other-file" | "yes" | "read";
export function cadAnswerKind(text: string): CadAnswer {
  const asked = cadFileAsked(text) ?? { step: true, kept: false };
  if (asked.ours) return "ours";
  if (CAD_LAYUP.test(text)) return "layup";
  if (CAD_MATERIAL.test(text)) return "material";
  if (CAD_SETUP.test(text)) return "setup";
  if (asked.kept) return "kept";
  if (CAD_SHAPE.test(text)) return "shape";
  if (CAD_HOLES.test(text)) return "holes";
  if (/\bthick/i.test(text)) return "thickness";
  if (!asked.step) return "other-file";
  return CAD_PLAIN.test(text) ? "yes" : "read";
}
/** Whether that answer sends the engineer to the control under Geometry: the step is opened for these, and left as it is for a
 * question of what is kept, of something a CAD file does not hold, or of the plate's own file, which "Download model" saves. */
export const cadAnswerPoints = (kind: CadAnswer): boolean => !["ours", "kept", "layup", "material", "setup"].includes(kind);

const MISES = /\b(?:von\s*-?\s*mis+es|mises|tresca)\b/i;
const MISES_ASKS = /^\s*(?:is|are|can|could|should|does|do|would|will)\b|\b(?:valid|apply|applies|applicable|ok|okay|suitable|appropriate|meaningful|good)\b.*\?\s*$/i;
/** The setup's rows a question may ask the value of, longest name first, as the engineer names them. */
const SETUP_ROWS: { key: string; name: string; words: string }[] = [
  { key: "ply_thickness", name: "Ply thickness", words: "ply\\s+thickness" },
  { key: "tab_length", name: "Tab length", words: "tab\\s+length|(?<=(?:the|its|my|our|this)\\s+)tabs?" }, // "what are tabs?" asks what they are
  { key: "element_size", name: "Element size", words: "(?:element|mesh)\\s+size" },
  { key: "thickness", name: "Thickness", words: "thickness" },
  { key: "width", name: "Width", words: "width" },
  { key: "length", name: "Length", words: "length" },
  { key: "layup", name: "Layup", words: "lay-?up|stacking\\s+sequence" },
  { key: "library", name: "Material", words: "material" },
];
const OF_IT = "(?:\\s+(?:of|on|for|in)\\s+(?:the\\s+|this\\s+|my\\s+|our\\s+)?(?:coupon|specimen|model|laminate|setup|it))?(?:\\s+(?:is\\s+|are\\s+)?(?:now|set\\s+to|here|used|it|this))?\\s*\\??\\s*$";
const SETUP_ASKED = SETUP_ROWS.map((row) => ({ ...row,
  asked: new RegExp(`^\\s*(?:what(?:'s|’s|s|\\s+is|\\s+was|\\s+are)?|which)\\s+(?:is\\s+)?(?:the\\s+|its\\s+|my\\s+|our\\s+|this\\s+)?(?:coupon'?s\\s+|specimen'?s\\s+)?(?:${row.words})${OF_IT}`, "i") }));
const HOW = /^\s*how\s+(wide|long|thick)\s+(?:is|are)\s+(?:it|the\s+(?:coupon|specimen|laminate|tabs?))\s*\??\s*$/i;
const HOW_ROW: Record<string, string> = { wide: "width", long: "length", thick: "thickness" };

/** The row of the setup a question asks the value of ("what is the width?", "how wide is it?"), or null. */
export function setupRowAsked(text: string): string | null {
  const how = HOW.exec(text);
  if (how) return /\btabs?\b/i.test(text) && how[1].toLowerCase() === "long" ? "tab_length" : HOW_ROW[how[1].toLowerCase()];
  return SETUP_ASKED.find((row) => row.asked.test(text))?.key ?? null;
}

/** The topic a message asks about, or null. A message with a value in it is a change, not a question of what is offered ("can I use
 * inches?" is asked; "use 0.5 in tabs" is not). On an imported model or a past run only what changes nothing of a setup is answered. */
export function aboutAsked(text: string, readOnly = false, plate = false): AboutTopic | null {
  const hidden = privateAsked(text); // a key, the hidden prompt or another person's work, on every page (lib/chat-private.ts)
  if (hidden) return hidden;
  if (IDENTITY.some((p) => p.test(text))) return "identity";
  if (ABILITIES.some((p) => p.test(text))) return "abilities";
  if (FILE_WHAT.test(text)) return "model-file-what";
  if (FILE_OPEN.some((p) => p.test(text))) return "model-file-open";
  // on a plate a flat panel's CAD file is read under Geometry (ADR-0147): said before "cannot be brought in" and before the CAD section is offered
  // a change with its value that names a CAD file is read as that change (the second review)
  if (plate && !readOnly && cadFileAsked(text) && !cadValueEdit(text)) return "step-in";
  if (BRING_IN.test(text) && NOT_READ_HERE.test(text) && !/\d/.test(text)) return "bring-in";
  if (REPORT.test(text) && REPORT_ASKS.test(text) && !/^\s*why\b/i.test(text) && !/\breport\s+(?:of|on|about)\b/i.test(text)) return "report";
  if (PROGRAM.test(text) && ASKS_TO_RUN.test(text) && !/\bimport/i.test(text)) return "other-program";
  if (MISES.test(text) && MISES_ASKS.test(text) && !/^\s*why\b/i.test(text)) return "mises";
  if (UNITS.some((p) => p.test(text))) return "units";
  if (readOnly) return null;
  if (whatIfAsked(text) && !OWN_MATERIAL.test(text) && !unitsNamed(text)) return "what-if";
  if (DROPPED.test(text)) return "dropped";
  if (CONTROL.test(text)) return "control";
  if (ENABLED.tests.includes(OPEN_HOLE_TEST) && HOLE_ASKED.some((p) => p.test(text)) && !/\d/.test(text)) return "open-hole";
  if (ENABLED.tests.includes(BENDING_TEST) && BENDING_ASKED.some((p) => p.test(text)) && !/\d\s*(?:mm|in|n|kn|lbf)\b/i.test(text)) return "bending";
  if (setupRowAsked(text)) return "setup-value";
  if (unitsNamed(text) && CAN_USE.test(text) && !/\d/.test(text)) return "units-other";
  if (OWN_MATERIAL.test(text) && OWN_ASKS.test(text) && !/\d/.test(text)) return "own-material";
  if (LAYUP.test(text) && ADVICE.test(text) && !/\[/.test(text) && /^\s*(?:what|which|any|suggest|recommend|is|are|should|can|could|do)\b|\?\s*$/i.test(text)) return "layup-advice";
  if (NEEDS.some((p) => p.test(text))) return "needs";
  return null;
}

/** What the chat knows when it answers one. `inUse`: the sizes the software chose for rows the engineer left blank, as the latest check
 * gives them and the setup shows them ("from the standard"), by key. */
export type AboutContext = { form: StudioForm; results: boolean; readOnly: boolean; inUse?: Record<string, string> };

/** The word "switch to …" takes for a system (`isSwitchRequest` reads each). */
const SWITCH_WORD: Record<string, string> = { "in-psi": "inches", "in-ksi": "ksi", "m-Pa": "metres", "mm-MPa": "millimetres" };

/** The answer: a heading that answers, and a line or two under it. Fixed words, the setup's own units, no number of a result. */
export function aboutAnswer(topic: AboutTopic, text: string, c: AboutContext): { title: string; lines: string[] } {
  const units = unitsOf(c.form);
  switch (topic) {
    case "identity":
      return { title: "Anisotropy's assistant", lines: [
        "I set up, check and explain composite analyses on this page. Every number I show is read from the analysis, never written by me."] };
    case "abilities":
      return c.results
        ? { title: "Ask about this result, or change it", lines: [
          "For example “which ply fails first?”, “stress in ply 3 at element 120”, “why does ply 4 fail first?” or “show the working”.",
          "To change the coupon, say it: “make it 35 mm wide”."] }
        : { title: "Set up, check and run a coupon", lines: [
          "Say what it is, for example “IM7/8552, [45/0/-45/90]s, 250 x 25 mm, 56 mm tabs”, then “check” and “run”.",
          "Ask what a word means too, for example “what is a boundary condition?”."] };
    case "instructions":
      return { title: PRIVATE_TITLES.instructions, lines: [
        c.results ? "Ask about this result instead, for example “which ply fails first?” or “stress in ply 3 at element 120”."
          : "Ask about the setup instead, for example “is it ready to run?” or “what is a boundary condition?”."] };
    case "others":
      return { title: PRIVATE_TITLES.others, lines: OTHERS_LINES };
    case "other-program": {
      const named = (PROGRAM.exec(text)?.[1] ?? "").toLowerCase();
      return { title: "Solved here", lines: [
        "Run solves the model on this page and checks the answer with a second solver, so no other program is needed.",
        ...(c.results && !c.readOnly && named === "abaqus"
          ? ["To compare with your own copy, use the card under the results: it sends this coupon there and reads its results back beside these."] : [])] };
    }
    case "model-file-what":
      return { title: "A text file that holds the whole model", lines: [
        "It states the mesh, the layup, the material, the supports and the loads in one program's own commands, so that program builds and solves the same model.",
        "To get this model as one, say “download the model”."] };
    case "model-file-open":
      return { title: "Open it with File > Import > Model", lines: [
        "That reads the whole Abaqus input file (.inp): the part, its instance, the material, the layup, the step, the supports and the loads. Create the job from the model it makes.",
        "File > Import > Part brings in the mesh only, and a job from it stops with “no element definitions”.",
        ...(c.readOnly ? [] : ["To get the file, say “download the model”."])] };
    case "report":
      return { title: "The report is under Files", lines: [
        "After a run, Files beneath the results lists “Report (PDF)”. If it is not written yet, pressing it writes it in about half a minute.",
        ...(c.results ? [] : ["There is no result yet: say “run” first."])] };
    case "bring-in": {
      const ansys = /\b(?:ansys|anssy|ansy|apdl|mapdl|workbench)\b|\.?\bcdb\b/i.test(text);
      return { title: ansys ? "An Ansys model cannot be brought in yet" : "A model from that program cannot be brought in yet", lines: [
        ...(c.readOnly ? [] : ["Set the coupon up here instead, for example “IM7/8552, [45/0/-45/90]s, 250 x 25 mm, 56 mm tabs”.",
          "The other way works: say “download the model” for a file your own program opens."])] };
    }
    case "step-in": {
      const kind = cadAnswerKind(text);
      const yesNo = /^\s*(?:can|could|does|do|is|are|will|would|may)\b/i.test(text);
      const control = `“${STEP_CONTROL}”`; // the control's own words (lib/step-file.ts)
      const reads = "reads a flat panel's length, width and one round hole at its centre from a .step or .stp file, shows what would change, and changes nothing until you apply it.";
      const where = `Under Geometry, ${control} ${reads}`;
      const rest = ["The file's own unit is read (millimetres, centimetres, metres, inches or feet), and the sizes are shown in the plate's unit.",
        "A panel with several holes, or a hole off the centre, is not read yet."];
      const no = (words: string) => (yesNo ? `No: ${words}` : words[0].toUpperCase() + words.slice(1));
      switch (kind) {
        case "ours": // this plate's own STEP file, for the engineer's CAD program (ADR-0146): the menu's own words
          return { title: `${yesNo ? "Yes: save" : "Save"} it with “Download model”, then “${MODEL_FILE_LABELS.step}”`, lines: [
            "“Download model” is over the model once it is drawn. The file holds the plate as it is set up now, for your own CAD program.",
            "The plate is one solid at its thickness, in millimetres. A STEP file holds no plies, so the layup is listed on the page when the file is saved, and in the file's first lines."] };
        case "kept": { // answered as asked: where, how long, whether it is deleted, or whether it is kept (the third review)
          const title = /^\s*where\b/i.test(text) ? "Nowhere: the file is removed as soon as it is read"
            : /^\s*how\s+long\b/i.test(text) ? "Only while it is read, then it is removed"
            : /\b(?:delet|remov|eras)\w*/i.test(text) ? `${yesNo ? "Yes: the" : "The"} file is removed as soon as it is read`
            : `${yesNo ? "No: the" : "The"} file is read and not stored`;
          return { title, lines: [
            "The file is not kept, and its name is not sent: the name is shown on this page only.",
            "The record of the reading keeps the file's size and a checksum of it, the sizes read from it and the unit it states; for a file that is refused, the sentence that says why."] };
        }
        case "layup":
          return { title: no("a CAD file holds no layup"), lines: [
            "A STEP file states a shape, its names and its unit, and no plies. Set the layup under Layup.", `What is read is the size: ${where[0].toLowerCase()}${where.slice(1)}`] };
        case "material":
          return { title: no("the material is not read from a CAD file"), lines: [
            "Choose the material under Material.", `What is read is the size: ${where[0].toLowerCase()}${where.slice(1)}`] };
        case "setup":
          return { title: no("only the size is read from a CAD file"), lines: [
            where, "The supports and other boundary conditions, the loads and the mesh are set in their own steps of the model tree: Boundary conditions, Loads and Mesh."] };
        case "shape":
          return { title: no("only a flat rectangular panel is read"), lines: [
            where, "A curved panel, a wing, an assembly or any other shape is refused with what was found in the file, and nothing changes."] };
        case "holes":
          return { title: yesNo ? "Not yet: one round hole at the panel's centre is read" : "One round hole at the panel's centre is read", lines: [
            where, "A panel with several holes, or a hole off the centre, is refused with what was found in the file, and nothing changes."] };
        case "thickness":
          return { title: `${yesNo ? "No: the" : "The"} thickness stays the layup's`, lines: [
            where, "It shows the file's thickness beside the layup's and says the difference; a plate's thickness is the sum of its plies."] };
        case "other-file":
          return { title: yesNo ? "No, but a STEP file of it is read under Geometry" : "Save it as a STEP file, then read it under Geometry", lines: [
            `${control} there ${reads}`, ...rest] };
        default:
          // "can I import a step file and keep the current width": yes, with the row typed again after applying
          return { title: `${kind === "yes" || (yesNo && KEEP_ROW.test(text)) ? "Yes: a" : "A"} flat rectangular panel's size is read under Geometry`, lines: [
            `${where} The thickness stays the layup's.`, ...rest,
            // a row to keep as it is ("import the step file but keep the width"): Apply sets each row the preview shows changing
            ...(KEEP_ROW.test(text) ? ["Apply sets every row the preview shows changing; to keep one as it is, type its value again after applying."] : [])] };
      }
    }
    case "mises":
      return { title: "No, not for a composite ply", lines: [
        "Von Mises and Tresca suit a metal, which yields the same way in every direction; a ply is many times stronger along its fibres than across them.",
        "Each ply is judged by maximum stress, Tsai-Hill or Tsai-Wu against its own strengths. Von Mises is shown for comparison only."] };
    case "units": {
      const lab = unitLabels(units);
      const other = units === "in-psi" || units === "in-ksi" ? "mm-MPa" : "in-psi";
      return { title: unitWords(units), lines: [
        `Lengths in ${lab.length}, stresses in ${lab.stress}, forces in ${lab.force}, moduli in ${lab.modulus}.`,
        `Say “switch to ${SWITCH_WORD[other]}” for ${unitWords(other)}.`] };
    }
    case "units-other": {
      const named = unitsNamed(text)!;
      if (named === units) return { title: `Yes: it is in ${unitWords(units)} now`, lines: [] };
      return { title: `Yes: ${unitWords(named)}`, lines: [
        `Say “switch to ${SWITCH_WORD[named]}”. Sizes already given are cleared, since nothing is converted.`] };
    }
    case "open-hole": {
      // open-hole tension runs under no standard and takes its size and hole from CAD (ADR-0089 amendment 9)
      const openHole = (c.form.test ?? "").trim() === OPEN_HOLE_TEST;
      if (openHole) return NAMES_TEST.test(text)
        ? { title: "Yes, this coupon is one", lines: ["It runs under no standard; its size and hole are set in CAD."] }
        : { title: "It has its hole", lines: ["Change its size in CAD, for example “make the hole 8 mm”. A second hole isn't part of the coupon yet."] };
      if (NAMES_TEST.test(text)) return { title: "Yes, under no standard", lines: [
        "Pick Open-hole tension under Test, then give the coupon its size and hole in CAD, for example “add a 6 mm hole”.",
        "ASTM D5766, the open-hole standard, isn't in our list yet."] };
      return (c.form.test ?? "").trim() === "plate"
        ? { title: "Yes, in CAD", lines: ["Add it in CAD, for example “add a 6 mm hole”."] }
        : { title: "Yes, in CAD", lines: ["Add it in CAD, for example “add a 6 mm hole”: the coupon becomes an open-hole tension coupon, under no standard."] };
    }
    case "bending":
      // three-point bending runs under no standard: the strip's size from CAD, its supports under Boundary conditions (ADR-0089 amendment 10)
      if ((c.form.test ?? "").trim() === BENDING_TEST) return { title: "Yes, this coupon is one", lines: [
        "It runs under no standard: its length and width are set in CAD, its span under Boundary conditions, and its nose is pushed by a force or a set travel under Loads."] };
      return { title: "Yes, under no standard", lines: [
        "Pick Three-point bending under Test, give the strip its length and width in CAD and its support span under Boundary conditions; the nose is pushed by a force or a set travel.",
        "ASTM D7264, the flexure standard, isn't in our list yet."] };
    case "own-material":
      return { title: "Yes, your own material", lines: [
        "Under Material, choose “My own material…” and give its stiffnesses E1, E2 and G12, its Poisson's ratio ν12, the ply thickness and where the numbers come from.",
        "Add its five strengths to check failure."] };
    case "layup-advice":
      return { title: "The layup is your choice", lines: [
        `Common ones: ${LAYUP_CHOICES.map((l) => `${l.title.toLowerCase().replace(/ \(shear\)$/, "")} ${l.notation}`).join(", ")}.`,
        "Say one, or type your own."] };
    case "setup-value": {
      const key = setupRowAsked(text)!;
      const name = SETUP_ROWS.find((row) => row.key === key)!.name;
      const material = c.form.library ? libraryOptions.find((m) => m.id === c.form.library)?.name ?? c.form.library : c.form.own_E1?.trim() ? "your own material" : "";
      // a row left blank reads as the size the software chose, as the setup shows it, not as "none yet"
      const chosen = !c.form[key]?.trim() && key !== "layup" && key !== "library" ? c.inUse?.[key]?.trim() ?? "" : "";
      const value = key === "layup" ? layupNotation(c.form) : key === "library" ? material
        : c.form[key]?.trim() || chosen ? `${c.form[key]?.trim() || chosen} ${unitLabels(units).length}` : "";
      return value
        ? { title: `${name}: ${value}`, lines: [`${chosen ? "Chosen by the software, as the setup shows it" : "From the setup"}. Say a new ${name.toLowerCase()} to change it.`] }
        : { title: `No ${name.toLowerCase()} yet`, lines: [`Say one to set it.`] };
    }
    case "what-if":
      return { title: "A run tells, and nothing is changed yet", lines: [`To try it, say “${whatIfAsked(text)}”.`] };
    case "dropped":
      return { title: "Nothing changed", lines: ["Say a change or ask a question when you are ready."] };
    case "control": {
      const wanted = (CONTROL.exec(text)?.[1] ?? CONTROL.exec(text)?.[2] ?? "force").toLowerCase();
      const us = units === "in-psi" || units === "in-ksi";
      const example = wanted === "force" ? (us ? "2000 lbf" : "10 kN") : `${us ? "0.04 in" : "1 mm"} displacement`;
      const what = wanted === "force" ? "a force" : "a displacement";
      return c.form.control === wanted && c.form.value?.trim()
        ? { title: `It is under ${wanted} control now`, lines: [`Say a new value to change it, for example “${example}”.`] }
        : { title: `${wanted === "force" ? "Force" : "Displacement"} control takes ${what}`, lines: [`Say one, for example “${example}”: the loading becomes ${what} with it.`] };
    }
    case "needs":
      return { title: "A material, a layup, a size and a load", lines: [
        "For example “IM7/8552, [45/0/-45/90]s, 250 x 25 mm, 56 mm tabs, pull 1 mm”.",
        nextStep(c.form, true) === "review" ? "Yours has them all: say “check”, then “run”." : "Give them in any order; I ask for whatever is still missing."] };
  }
}

/** What a check of the setup says of a level or a number the message names and the check does not use (ADR-0099 amendment 20). */
export const unusedLine = (unused: string): string => (unused.startsWith("“") && !/\d/.test(unused) ? `Not read: ${unused}. The setup is checked as it stands.`
  : unused.startsWith("“") ? `Not used: the number in ${unused}. The setup is checked with its own values.`
  : `Nothing is judged at ${unused}: this checks the setup with its own load. Once it has run, ask “does it hold at ${unused}?”`);
/** The heading of a setup check (ADR-0121 amendment 2): asked whether it is ready ("is my setup ok?"), it opens with Yes or No. */
export function checkTitle(ready: boolean, toFix: number, asked: boolean, unset = 0): string {
  const fix = `${toFix} thing${toFix === 1 ? "" : "s"} to fix before running`;
  // a value the message stated and its card did not apply is not ready, though every check passes (ADR-0088 amendment 12)
  const stated = `${unset === 1 ? "one value" : `${unset} values`} from your message ${unset === 1 ? "is" : "are"} not set`;
  if (ready && unset > 0) return asked ? `Not yet: ${stated}` : stated[0].toUpperCase() + stated.slice(1);
  if (!asked) return ready ? "Ready to run" : fix;
  return ready ? "Yes, ready to run" : `No: ${fix}`;
}

/** What a question nothing could read is told: what can be asked here, with results on the page or not. */
export function unreadWords(results: boolean): { title: string; text: string } {
  return results
    ? { title: "Not a question I can read yet", text: "Ask for a quantity and a place: “stress in ply 3 at element 120”, “strain here” after clicking an element, or “where is the shear stress highest?”." }
    : { title: "Not a question I can answer yet", text: "Ask “is it ready to run?”, “what units?” or “what is a boundary condition?”, or say a change, for example “[0/90]2s” or “10 kN”." };
}
