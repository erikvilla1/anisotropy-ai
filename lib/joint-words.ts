/** The words a question of a worked joint is made of, and the ones left when they are taken out (ADR-0184 amendment 56). There is no end to
 * the ways another joint can be described ("squeezed out", "end to end", "in a freezer"), but there is one to the ways the joint on the
 * page can be asked about. So the page holds the second list: a word it cannot place in a question of this joint is told to the reader,
 * never passed over. Pure: it reads words and computes no result. */

const words = (list: string): string[] => list.trim().split(/\s+/);

/** What joins a question up, and what people say around one. None of these can describe a joint. */
const PLAIN_WORDS = words(`
a an the this that these those it its it's itself they them their there theres here i im i'm i'd ill i've ive me my we were we'd we've us our you your u ur he she
is isn't isnt are arent aren't was wasn't be been being am do does doesn't doesnt did didn't done doing has hasn't have having had will won't wont would wouldn't can can't cant cannot could couldn't should shouldn't shall may might must
what whats what's which who where wheres where's when whens how hows how's why whether if and or but so then than as at by for from in into inside of on onto off_ out_ to too up with within without_ along across through over under before after until till while during between beyond per about around near toward towards
not no yes ok okay any all each every both either neither some none one ones only just still yet already also even ever again back now currently first last next second third final same itself such else whole entire full overall exactly exact precisely actually really simply roughly approximately approx about quite very
please pls thanks thank hi hello hey well right sorry great good cheers sir team engineer engineers boss manager customer client colleague colleagues tell show give gives given get gets got let lets let's say says said see seen look looking read reads find found know knowing want wanted wants like need needs needed ask asked asking asks answer answers answered explain describe remind recall remember repeat state stated summarise summarize summary report sentence word words short briefly quick quickly question check checked confirm compare compared list
write writes writing wrote written gave describes described mention mentioned enter entered type typed send sent discuss discussed quote quoted plain english detail details detailed brief case cases configuration setup situation problem example interested curious following first_ simple normal usual general particular specific certain sort kind type information data input inputs output outputs feel feels trust believe true false correct agree honest honestly sense start_ mean means meant think guess wonder wondering understand sure safe safely fine enough possible possibly maybe likely able happen happens happening tend
use used using uses useful calculate calculated calculation compute computed computes work worked works working out come comes came go goes going went take takes taken taking put make makes made call called based according result results value values number numbers figure figures amount shown page above below solved present actual current existing original design designed much many more most less least few fewer lot little far close closer closest near nearest nearly almost big bigger biggest large larger largest small smaller smallest high higher highest low lower lowest great greater greatest max maximum min minimum extreme top bottom worst best critical governing governs govern controls control controlling limits limiting equal equals equally different differ differs difference differently compare compares even uniform uniformly uneven constant vary varies varying change changes changed changing affect affects effect depend depends matter matters reason because cause causes caused due drives drive driven
applied other others own two run runs held hard harder hardest highly better help helps act acts passed gathered consider statement reads
unit units pound pounds newton newtons kilonewton kilonewtons inch inches millimetre millimetres millimeter millimeters metre metres meter meters megapascal megapascals percent percentage ratio share fraction times
n kn mm cm m in lb lbf lbs mpa gpa kpa pa psi ksi msi ppi pli x tau g e`);

/** The quantities the page answers with, and what a joint does under its load. */
const ASKED_WORDS = words(`
shear stress stresses stressed strain strains strained load loads loaded loading force forces pull pulls pulled pulling tension tensile push pushed pushing compression compressive compressed running
limit elastic elastically linear plastic plastically yield yields yielded yielding fail fails failed failing failure break breaks breaking broken crack cracks cracking hold holds holding carry carries carried carrying carrying bear bears bearing stand stands sustain sustains sustained tolerate tolerates tolerated withstand withstands survive survives support supports capacity resist resists strength strengths strong stronger weak weaker weakest allowable margin margins reserve safety factor factors utilisation utilization overload overloaded overstressed exceed exceeds exceeded exceeding pass passes past reach reaches reached reaching stay stays staying stayed remain remains remaining keep keeps keeping kept start starts starting begin begins ultimate
peak peaks peaked average mean total sum matrix row rows derive distribution distributed profile curve plot graph chart shape occur occurs occurring located location place places position point points spot spots happen located
transfer transfers transferred transferring move moves moved share shared sharing split splits
drop drops dropping fall falls rise rises rising grow grows increase increases decrease decreases reduce reduces lower raise improve
modulus stiffness equation equations formula formulas method theory model assumption assumptions assume assumed predict predicts predicted prediction expect expected expecting finite element
combined together governs separately`);

/** The parts and the places every worked joint has, and what is measured of them. */
const PART_WORDS = words(`
joint joints lap laps bond bonds bonded bondline bondlines line lines layer layers adhesive adhesives adhesive's glue glued glues overlap overlaps overlapping step steps adherend adherends plate plates sheet sheets skin skins laminate laminates part parts member members side sides end ends edge edges start middle mid midpoint centre center halfway land lands boundary boundaries outer inner plane meet meets poisson nx nxy midway station stations interface surface surfaces zone region area
length lengths width thickness thicknesses size sizes thick thin_ dimension dimensions material materials layup layups ply plies fibre fibres fiber fibers direction transverse composite`);

/** A word that only sizes something: it says how big the joint is asked to be, and belongs after "how" alone. */
const AFTER_HOW = /\bhow\s+(?:(?:much|far)\s+)?(?:long|wide|thick|thin|short|tall|deep|stiff|old)\b/gi;
/** More or less of a part, which is another joint: "more glue", "fewer steps". */
const MORE_OF = /\b(?:more|less|fewer|bigger|larger|smaller|higher|lower|greater|different)\s+(?:(?:shear|elastic|plate|adhesive|bond)\s+)?(?:adhesives?|glue|bond|bondline|overlap|laps?|steps|adherends?|plates?|sheets?|skins?|laminates?|parts?|materials?|layers?|plies|ply|lengths?|widths?|thickness(?:es)?|sizes?|area|modulus|stiffness|strength)\b(?!\s+(?:carr|tak|see|hold|has|have|is|are|fail|break|yield))/gi;

/** A part of another joint, said without "the": "for weaker adherends", "in strong glue", "of weaker joints", "with thin plates", or on its own
 * before the question, "weaker adherends: what is ..." (ADR-0184 amendment 62). The joint's own is "the weaker adherend", or "thin plate" in a
 * hurry, which are asked of this one; "typical of good joints" asks how this one compares. `parts`: those of another kind of joint. */
function ofAnother(parts?: string): RegExp {
  const many = parts ? `${parts.replace(/s\?/g, "s").replace(/\(\?:es\)\?/g, "es")}|` : "";
  const part = String.raw`(?:weak|strong|thick|thin|short|long|wide|narrow|poor|good|bad|old|new)(?:er)?\s+(?:(?:shear|plate|cover|splice|adhesive|bond)\s+)?(?:${many}adhesives?|glues?|bonds?|bondlines?|overlaps?|laps|joints|adherends|plates|sheets|skins|laminates|parts|materials?|layers|plies)\b(?!')`;
  return new RegExp(String.raw`(?<!\b(?:typical|signs?|normal|usual)\s+)\b(?:for|in|of|on|at|from|by|between|with)\s+(?:(?:an?|some|much|very|slightly|even|rather|quite|far)\s+)*${part}|(?:^|[.;?!]\s*)(?:(?:much|very|slightly)\s+)?${part}(?=\s*[:,;.?!])`, "gi");
}
const OF_ANOTHER = ofAnother();

/** Words of any question that describe a joint where they stand beside a part of one, in a phrase that sets a scene or after "a": "with only the
 * first step bonded", "of a small joint", "when there is no glue at one end". */
const SCENE = /(?<!^\s*)\b(?:with|if|when|once|while|using|unless|assum(?:e|ed|ing)|as)\b([^,?;.]*?)(?=[,?;.]|$|\b(?:what|which|where|how|does|do|will|would|can)\b)/gi;
const DESCRIBES = /\b(?:one|only|just|no|not|none|neither|hardly|nearly|almost|some|little|lot|few|fewer|less|more|much|quite|very|too|big(?:ger)?|large[r]?|small(?:er)?|high(?:er)?|low(?:er)?|great(?:er)?|good|bad|fine|thick|weak(?:er)?|strong(?:er)?|poor|different(?:ly)?|edge|edges|apart|without|uneven|close|closer|far|second|third|next|last|two|other|equal(?:ly)?|unequal|varying|transverse|direction|straight)\b/i;
const A_PART = /\b(?:joints?|laps?|bond(?:s|ed|line)?|glued?|adhesives?|layers?|overlap\w*|steps?|adherends?|plates?|sheets?|skins?|laminates?|parts?|members?|surfaces?|materials?|ply|plies|fib(?:er|re)s?|versions?|variants?|assembl(?:y|ies)|specimens?|connections?|loads?|loaded|pull(?:ed)?)\b/i;
/** What such a phrase says of the answer itself, at the joint's own limit: "when it is no longer elastic", "once the load is too high". */
const OF_THE_ANSWER = /\b(?:no\s+(?:longer|margin|problem|failure|reserve)|(?:not|too|very)\s+(?:much\s+)?(?:high|low|big|much|elastic|yield\w*|fail\w*|break\w*|broken|hold\w*|exceed\w*|safe|strong|weak)|(?:how|as|so)\s+(?:much|far|little)|more\s+than|less\s+than|one\s+of\s+the|just\s+(?:reach\w*|before|as|at|when|start\w*|begin\w*|yield\w*))\b/gi;
const A_SMALL = new RegExp(String.raw`\ban?\s+(?:(?:very|quite|much|really)\s+)*${DESCRIBES.source}\s+(?:\w+\s+)?${A_PART.source}`, "gi");

/** A shape named by its letter: "a T-joint", "an L section". */
const LETTERED = /\b[b-z][\s-](?:joints?|laps?|sections?|shaped?|pieces?)\b/gi;

/** What opens a phrase that can set a scene, by a sentence of its own ("when the glue is ...") or by a part ("with ...", "of ..."), and what ends
 * one: the question itself going on, which for a part is its verb ("which of the steps is ..."). */
const OPENS = /^(?:if|when|once|while|whilst|unless|suppos(?:e|ing)|assum(?:e|ed|ing)|imagin(?:e|ing)|given|as|after|because|since)$/;
const OPENS_PART = /^(?:with|within|without|using|for|of|in|inside|on|at|under|during|between|by|from|near|over|through|against|above|below)$/;
const BE = /^(?:is|are|was|were|has|have|had)$/;
const TURNS = /^(?:what|which|where|how|who|why|does|do|did|will|would|can|could|should|before|until|till)$/;
/** Where a sentence starts to ask. */
const ASKING = /\b(?:what|whats|what's|wats|which|where|wheres|where's|how|hows|why|is|are|does|do|will|would|can|could|should|has|have|tell|give|show|report|find|calculate|compute|work\s+out|state|summari[sz]e|explain|asks?|asking|need|needs|want|wants|max|maximum|peak|limit|elastic)\b/;
const PART = new RegExp(`^(?:${A_PART.source})$`, "i");

const KNOWN = new Set([...PLAIN_WORDS, ...ASKED_WORDS, ...PART_WORDS].filter((word) => !word.endsWith("_")));
const LONG = [...KNOWN].filter((word) => word.length >= 5);

/** A known word with a slip of the keyboard: a letter dropped, doubled or two swapped; one letter wrong only in a long word. */
function mistyped(word: string): boolean {
  if (word.length < 4) return false;
  return LONG.some((known) => {
    if (known.length === word.length + 1) return [...known].some((_, i) => known.slice(0, i) + known.slice(i + 1) === word);
    if (known.length + 1 === word.length) return [...word].some((letter, i) => i > 0 && letter === word[i - 1] && word.slice(0, i) + word.slice(i + 1) === known);
    if (known.length !== word.length) return false;
    const off = [...word].flatMap((letter, i) => (letter === known[i] ? [] : [i]));
    return (off.length === 2 && off[1] === off[0] + 1 && word[off[0]] === known[off[1]] && word[off[1]] === known[off[0]]) || (off.length === 1 && word.length >= 8);
  });
}

/** The three patterns that hold the parts of a joint, with those of another kind of joint added ("bolts?|rows?"). */
function patternsWith(parts: string): { more: RegExp; another: RegExp; part: RegExp; small: RegExp; only: RegExp } {
  const part = new RegExp(A_PART.source.replace("(?:", `(?:${parts}|`), "i"), small = new RegExp(String.raw`\ban?\s+(?:(?:very|quite|much|really)\s+)*${DESCRIBES.source}\s+(?:\w+\s+)?${part.source}`, "gi");
  return { more: new RegExp(MORE_OF.source.replace("(?:adhesives?|", `(?:${parts}|adhesives?|`), "gi"), another: ofAnother(parts), part, small, only: new RegExp(`^(?:${part.source})$`, "i") };
}

/** The words of a question that belong to no question of the joint worked, in the order they stand. `own`: the words the joint itself brings, its
 * materials' names and its kind. `parts`: the parts a joint of another kind has, as the alternatives of a pattern (ADR-0236 amendment 13). */
export function unreadWords(text: string, own: readonly string[], parts?: string): string[] {
  const { more, another, part, small, only } = parts ? patternsWith(parts) : { more: MORE_OF, another: OF_ANOTHER, part: A_PART, small: A_SMALL, only: PART };
  const mine = new Set(own.flatMap((name) => name.toLowerCase().match(/[a-z]+/g) ?? [])), found = [...text.matchAll(LETTERED)].map(([said]) => said.toLowerCase());
  const rest = text.replace(/[’‘]/g, "'").replace(more, (said) => { found.push(said.toLowerCase()); return " "; }).replace(another, (said) => { found.push(said.toLowerCase().replace(/^[.;?!\s]+/, "")); return " "; }).replace(AFTER_HOW, "how").replace(/\bfree\s+(?=(?:end|edge)s?\b)/gi, "");
  for (const clause of rest.toLowerCase().split(/(?<=[.?!;])\s+|[\n;]/)) {
    const asked = ASKING.exec(clause), opened = asked ? asked.index : clause.length; // a sentence that asks nothing, and what stands before the question, sets the scene
    let scene: "" | "sentence" | "part" = "", before = "";
    for (const m of clause.matchAll(/[,?:()]|(?<![a-z\d])[a-zà-ÿ]+(?:'[a-z]+)?/g)) {
      const said = m[0], word = said.replace(/'s$/, "");
      if (!/^[a-z]/i.test(said) || TURNS.test(said) || (scene === "part" && BE.test(said) && before !== "that")) scene = "";
      else if (OPENS.test(said) || (BE.test(said) && before === "that")) scene = "sentence";
      else if (!scene && OPENS_PART.test(said)) scene = "part";
      if (/^[a-zà-ÿ]/.test(said) && word.length > 1 && !KNOWN.has(said) && !KNOWN.has(word) && !mine.has(word) && !mistyped(word)) {
        const next = clause.slice(m.index + said.length).trimStart().split(/[^a-z]/)[0];
        const beside = /^an?$/.test(before) || (only.test(next) && !/^(?:loaded|pulled)$/.test(next)) || (/(?:ed|en)$/.test(word) && only.test(before));
        if (scene || beside || m.index < opened) found.push(word);
      }
      before = word;
    }
  }
  if (found.length) return [...new Set(found)];
  const scenes = [...rest.matchAll(SCENE)].filter(([, said]) => { const of = said.replace(OF_THE_ANSWER, " "); return DESCRIBES.test(of) && part.test(of); }).map(([said]) => said);
  return [...scenes, ...[...rest.matchAll(small)].map(([said]) => said)].slice(0, 1).map((said) => said.replace(/\s+/g, " ").trim().toLowerCase());
}
