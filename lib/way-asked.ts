/** Whether a question names a way of failing that the result beside it does not check (ADR-0099 amendment 24): "does it fail in peel?",
 * "will the plies come apart?", "is it safe against corrosion?". Such a question gets no yes and no no, whatever the checks that were run
 * found. Two readers. The first knows the common ways by their words, wherever they stand. The second knows none: in a question the page
 * would answer with its verdict, what stands after "fails in", "safe against" or "due to", or what is asked to hold, is a way or a part the
 * result does not check unless every word of it is one the result does speak of, so a way nobody listed is not answered as if it were
 * checked. Pure: it reads words. */

/** What a page's result checks: a coupon's, a plate's or an imported model's plies, by the modes its criteria are worked in, or a wing. */
export type WaysHeld = { of: "plies"; modes: readonly string[] } | { of: "wing" };
/** A way named: as it is said back, whether that is several things, and, of a wing, which part of its finite element check works it. */
export type Way = { name: string; many?: boolean; by?: "rib" | "flutter" };
/** The ways named that are not checked, and the message with their words taken out, in which another case may still be named. */
export type WayAsked = { ways: Way[]; rest: string; /** Told by the rule, not by the list: another case the message names is said first. */ told?: boolean };

type Known = Way & { said: RegExp; /** Where these words are of something the result does check, or of no failing. */ but?: RegExp; wingBut?: RegExp; onWing?: string; only?: WaysHeld["of"] };
const PLIES_OF = String.raw`(?:pl(?:y|ies)|layers?|laminas?|laminae|lamina?tes?)`;
const KNOWN: Known[] = [
  { name: "delamination", said: new RegExp([String.raw`\bde[\s-]?lam\w*`, String.raw`\b${PLIES_OF}\b[^,.;?]{0,30}\b(?:separat\w*|part(?:ing)?\b(?!\s+of)|(?:com|break|pull|split|fall|peel|pop)\w*\s+(?:apart|loose|off|away|free)|unstick|unstuck|open(?:s|ing)?(?:\s+up)?\b)`,
    String.raw`\bunzip\w*`, String.raw`\bseparat\w*\s+(?:of|between)\s+(?:the\s+)?${PLIES_OF}\b`, String.raw`\bbetween\s+(?:the\s+|its\s+|any\s+|two\s+)?${PLIES_OF}\b`, String.raw`\binter[\s-]?pl(?:y|ies)\b`, String.raw`\binterfaces?\b`,
    String.raw`\b(?:will|does|do|did|could|can|might|may|going\s+to|it|has|have)\s+(?:\w+\s+){0,2}?(?:separate[sd]?\b(?!\s+from\s+(?:the\s+|its\s+)?(?:\w+\s+)?(?:spars?|ribs?|skins?|webs?|cores?|caps?|stringers?)\b)|com(?:e|es|ing)\s+apart)\b`, String.raw`\bfree[\s-]edge\s+(?:stress(?:es)?|effects?|fail\w*|crack\w*)`].join("|"), "i") },
  { name: "peel", said: /\bpeel\w*|\bcleav\w+/i },
  { name: "interlaminar shear", said: /\binter[\s-]?laminar\s+shear\b|\bilss\b|\bshort[\s-]beam\b|\bthrough[\s-](?:the[\s-])?thickness\s+shear\b/i },
  { name: "failure through the thickness", said: /\binter[\s-]?laminar\b(?!\s+shear)|\bthrough[\s-](?:the[\s-])?thickness\b(?!\s+shear)|\bflat[\s-]?wise\b|\b(?:z|thickness)[\s-]direction\b|\bout[\s-]of[\s-]plane\s+(?:stress(?:es)?|strength|tension|fail\w*|shear)/i },
  // a wing's skins are checked in compression and its spar webs in shear; no other part and no other way of buckling is
  { name: "buckling", onWing: "that way of buckling", said: /\b(?:micro[\s-]?)?buckl\w*|\binstabilit\w*|\bsnap[\s-]through\b|\b(?:it|part|coupon|plate|laminate|panel)(?:\s+(?:stay|remain)s?)?\s+(?:un)?stable\b|\b(?:los\w+|elastic)\s+stability\b|\bcrumpl\w*/i,
    wingBut: new RegExp([String.raw`^(?!.*\b(?:ribs?|caps?|flanges?|cores?|stringers?|stiffeners?|columns?|cells?|faces?|global(?:ly)?|overall|euler|micro)[\s-]+(?:(?!skins?|webs?|between)\w+\s+){0,2}?buckl)`,
      String.raw`(?!.*\bbuckl\w*\s+(?:of|in|at)\s+(?:the\s+|a\s+|its\s+)?(?:\w+\s+)?(?:ribs?|caps?|flanges?|cores?|stringers?|stiffeners?|columns?|cells?|faces?)\b)`,
      String.raw`(?!.*\bskins?\b.*\bbuckl\w*\s+(?:in|under|by|from)\s+shear)(?!.*\bshear\s+buckl\w*\s+of\s+(?:the\s+)?(?:\w+\s+)?skins?\b)(?!.*\bskins?\s+shear\s+buckl)`,
      String.raw`(?!.*\bwebs?\b.*\bbuckl\w*\s+(?:in|under|by|from)\s+(?:compress|bend))`].join(""), "i") },
  { name: "wrinkling", said: /\bwrinkl\w*|\bdimpl\w*|\bcrimp\w*/i },
  { name: "crippling", said: /\bcripp?l\w*/i },
  { name: "bearing", said: /(?<!\b(?:load|it|part|coupon|plate|laminate|wing|pl(?:y|ies)|skins?|webs?)[\s-])\bbearing\b(?!\s+(?:capacity|load\s+capacity|in\s+mind|up|the\s+(?:load|weight|force|pull)|this|that|\d))|\b(?:tear|shear|pull)\w*[\s-]?(?:out|through)\b/i },
  { name: "a bond letting go", said: /\b(?:de|dis|un)[\s-]?bond\w*|\bunglu\w*|\bbonds?\b|\bbond[\s-]?lines?\b|\badhesives?\b|\bglued?\b|\bepoxy\s+joints?\b|\bcom(?:e|es|ing)\s+(?:unstuck|undone|unglued)\b|\b(?:com|peel|pull|pop|fall|lift|separat)\w*\s+(?:off|away\s+from|from|free\s+of)\s+(?:of\s+)?(?:the\s+|its\s+|their\s+)?(?:upper\s+|lower\s+|front\s+|rear\s+)?(?:spars?|ribs?|skins?|webs?|cores?|caps?|stringers?)\b/i },
  { name: "the bolts", many: true, said: /(?<!\bthrough\s+(?:an?|the)\s+)\bbolt\w*|\bfasteners?\b|\brivet\w*|\bscrews?\b/i },
  { name: "the core crushing", said: /\bcrush\w*[^,.;?]*\bcores?\b|\bcores?\b[^,.;?]*\bcrush\w*/i },
  { name: "the core in shear", only: "plies", said: /\bcores?\b[^,.;?]*\bshear\w*|\bshear\w*[^,.;?]*\bcores?\b/i },
  { name: "crushing", said: /\bcrush\w*/i, but: /\bcores?\b/i },
  { name: "fatigue", said: /\bfatigue\w*|\bcycl(?:es?|ic\w*|ing)\b|\bwear(?:s|ing)?\s+(?:out|down|away)\b|\blife[\s-]?(?:time|span)\b|\bservice\s+life\b|\bendurance\b|\brepeated(?:ly)?\s+(?:load\w*|use|flights?|pulls?|stress\w*)|\bhow\s+long\s+(?:will|would|does|can|could)\s+(?:it|this|the\s+\w+)\s+last\b/i },
  { name: "creep", said: /\bcreep\w*|\bstress[\s-]relax\w*|\bstress[\s-]rupture\b/i },
  { name: "failure over time", said: /\bover\s+(?:time|the\s+years|its\s+life)\b|\bdurab\w*|\blong[\s-]term\b|\bit\s+last\b(?!\s+(?:time|run|week|night))|\bag(?:e?ing|es)\b/i },
  { name: "damage tolerance", said: /\bdamage[\s-]toleran\w*|\bresidual\s+strength\b/i },
  { name: "the effect of voids", said: /\bvoids?\b(?!\s+(?:content|fraction|volume))|\bporos\w*|\bblister\w*/i },
  { name: "impact", said: /\b(?:on|from|after|under|against|for|to|of|by|survive\w*|withstand\w*|resist\w*|take|low[\s-]velocity)\s+(?:an?\s+|any\s+|the\s+)?impacts?\b(?!\s+(?:of|on)\b)|\bimpact\s+(?:damage|loads?|resist\w*|strength|energy|fail\w*|test\w*)|\bimpacted\b|(?<!\b(?:ha(?:s|ve)|had|makes?|made|big|main)\s(?:an?\s)?)\bimpact\b(?=\s*(?:$|[?,;.]|(?:and|or)\b))|\bbird[\s-]?strikes?\b|\bhail\w*\b|\bballistic\w*|\bbullets?\b|\btool\s+drops?\b|\bdropped\s+(?:tool|on|onto)\b|\b(?:is|gets?|got|being|was|were|it['’]s)\s+(?:hit|struck)\b|\blightning\b|\bcrash(?:es|worth\w*)?\b|\bbvid\b/i },
  { name: "corrosion", said: /\bcorro\w*|\brust\w*|\bgalvanic\w*|\berosion\b|\berod\w*/i },
  { name: "yielding", said: /\byield(?:s|ing|ed)?\b(?!\s+(?:strength|stress|point|criteri\w*|an?\s+(?:value|result|number|answer|load|margin|factor)|the\s+(?:same|value|result|answer)|\d))/i },
  { name: "crack growth", said: /\bcracks?\s+(?:to\s+)?(?:grow\w*|propagat\w*|spread\w*|extend\w*|extension|run(?:s|ning)?|open\w*)|\b(?:growth|propagation)\s+of\s+(?:a\s+|the\s+)?cracks?|\bfracture\s+(?:toughness|mechanics|energy)|\bopening\s+mode\b|\benergy\s+release\b|\bstress\s+intensity\b|\bg[\s_]?i{1,2}c\b|\bk[\s_]?1?i?c\b|\bmode[\s-](?:ii?i?|[123])\b(?!\s+(?:should|want|need|have|am|see|read))/i },
  { name: "splitting", said: /\bsplit(?:s|ting)?\b(?!\s+(?:between|into|evenly|equally|the))/i },
  { name: "heat, cold or moisture", said: /\bmoist\w*|\bhumid\w*|\b(?:hot|warm)[\s/-]*wet\b|\b(?:water|sea\s?water|salt|sun(?:light)?|uv|rain|fire|flames?|chemicals?)\b(?!\s?jet)|\b(?:in|to|by|against)\s+(?:jet\s+)?fuel\b|\bmelt\w*|\bburn(?:s|t|ing)?\b|\bthermal(?:ly)?\b|\b(?:heat|heated|freez\w*|cryogenic\w*)\b|\bthe\s+cold\b|\bdesert\b|\barctic\b|\bweather\w*|(?<!\broom[\s-])\btemperatures?\b|\bresidual\s+stress(?:es)?|\bcur(?:e|ing)\s+stress(?:es)?/i },
  { name: "net-section failure", said: /\b(?:by|in|of|from|against)\s+(?:the\s+)?net[\s-]section\b|\bnet[\s-]section\s+(?:fail\w*|break\w*|rupture|tension|strength|margin)|\bthe\s+net[\s-]section\s+(?:hold|surviv|pass)\w*/i },
  { name: "the tabs or grips", many: true, said: /\b(?:do|does|did|will|would|can|could|are|is)\s+(?:the|its|my|our)\s+(?:end\s+)?(?:tabs?|grips?)\b|\b(?:tabs?|grips?)\s+(?:slip\w*|slid\w*|hold\w*|fail\w*|com\w+\s+(?:off|loose))\b/i },
  { name: "a side load", only: "wing", said: /\bside(?:ways)?[\s-]loads?\b/i },
  { name: "the skin outside the spars", only: "wing", said: /(?<!\bfrom\s+the\s)\b(?:leading|trailing)[\s-]edges?\b|\bnose\b|\bskins?\s+(?:ahead|forward|in\s+front|aft|behind)\b/i },
  { name: "a hole or a notch", only: "wing", said: /\b(?:at|from|near|around|by|in|of)\s+(?:the|a|any|its)\s+(?:\w+\s+)?(?:holes?|notch(?:es)?|cut[\s-]?outs?)\b/i },
  { name: "warping", said: /\bwarp(?:s|ed|ing|age)?\b/i, but: /\bwarp\s+(?:direction|yarns?|tows?|fib\w+|and\s+(?:weft|fill))\b/i },
  { name: "leaking", said: /\bleak\w*/i },
  { name: "flutter", only: "wing", by: "flutter", said: /\bflutter\w*/i },
  { name: "altitude", only: "plies", said: /\baltitudes?\b/i },
  { name: "flutter", only: "plies", said: /\bflutter\w*/i },
  { name: "vibration", only: "plies", said: /\bvibrat\w*|\bresonan\w*/i },
];
/** Said to be left aside: "ignoring delamination, does it hold?" asks of the ways that are left. */
const LEFT_ASIDE = /\b(?:ignor(?:e|ing)|neglect(?:ing)?|disregard(?:ing)?|exclud(?:e|ing)|leav(?:e|ing)\s+(?:out|aside)|(?:apart|aside)\s+from|besides|other\s+than|except(?:\s+for)?|not\s+(?:counting|considering|including)|without\s+(?:counting|considering|including)|forget(?:ting)?(?:\s+about)?|never\s+mind)\s+(?:the\s+|any\s+)?[^,.;:?!]*/gi;

/** A question of what a way is, why or how it comes about, or what to do about it, and a request to set something up: none asks whether this
 * part has it. A margin, a chance or a load of it does. */
const LEAD = String.raw`^\s*(?:(?:and|so|but|then|ok|okay|also|please|now|hi|hey|hello|well)\b[\s,]*)*(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?)?`;
const EXPLAINS = new RegExp(String.raw`${LEAD}(?:explain|define|describe|why|teach|what\s+(?:causes|happens|kind|type|sort|do(?:es)?\b.*\bmean)|how\s+(?:do|can|could|should|would|to|might)\s+(?:i|we|you|one|to)?\b|how\s+(?:is|are|was|were)\b.*\b(?:calculat|work|comput|measur|test|defin|found|model|check)\w*|(?:tell\s+me\s+)?(?:more\s+)?about\s+(?:the\s+)?theory)\b`, "i");
const IS_WHAT = new RegExp(String.raw`${LEAD}(?:tell\s+me\s+)?what(?:['’]?s|\s+(?:is|are|was|were))\b`, "i");
const OF_BEARING_IT = /\b(?:margins?|(?:safety|reserve)\s+factor|factor\s+of\s+safety|fos|reserve|risk|chances?|danger|likelihood|probability|odds|loads?|force|pull|cycles|life|verdict|status|happening|wrong)\b/i;
const SETS = new RegExp(String.raw`${LEAD}(?:make|set|change|use|apply|add|put|remove|drop|switch|pick|choose|select|run|solve|model|simulate|include|turn|create|start|open|export|download|plot|draw|increase|decrease|raise|reduce|lower|thicken|give(?!\s+(?:me|us)\b))\b`, "i");
const OF_A_REMEDY = /\b(?:reduc|prevent|stop|avoid|help|improv|lower|delay|mitigat|suppress|cause|affect|increase|influenc)\w*\b|\b(?:same\s+(?:as|thing)|kind\s+of|type\s+of|differen\w+|common|in\s+general|generally|usually|typical\w*|composites\b)/i;
const OF_A_NUMBER = /\b(?:highest|largest|max(?:imum)?|biggest|peak|lowest|smallest|value|distribution|plot|where)\b/i;
const JUDGES = /\b(?:ok|okay|fine|good|safe\w*|exceed\w*|above|below|fail\w*|hold\w*|break\w*|margins?|problem|concern|critical|enough|too)\b/i;
/** The forms a question of whether the part has it, or bears it, takes. */
const YES_NO = /(?:^|[,;:]\s*|\b(?:and|so|but|then|if|whether|that|sure|confirm|verify|tell\s+me|know)\s+)(?:not\s+|no\s+|any\s+|it\s+|there\s+|won['’]?t\s+|(?:do|does|did|is|are|was|will|would|can|could|might|may|has|have|should|must|shall)(?:n['’]?t)?\s)/i;
const OF_IT = /\b(?:at\s+what|what\s+(?:load|force|pull)|when|where|which|how\s+(?:close|near|far|long|many|likely|safe|well|much|strong|soon|bad|does\s+it|is\s+it|about)|what\s+about|check(?:ed|ing)?|verif\w+|confirm\w*|assess\w*|worr\w+|concern\w*|afraid|risk|safe|ok|margins?|factor\s+of\s+safety|fail\w*|hold\w*|surviv\w*)\b|\?\s*$/i;

/** Whether a sentence asks if the part has, or bears, what it names. */
export function asksOfPart(clause: string): boolean {
  if (EXPLAINS.test(clause) || SETS.test(clause)) return false;
  if (IS_WHAT.test(clause) && !OF_BEARING_IT.test(clause)) return false;
  if (OF_A_REMEDY.test(clause) && !/\b(?:what|which)\s+(?:load|force|pull)\b/i.test(clause)) return false;
  if (OF_A_NUMBER.test(clause) && /\b(?:stress(?:es)?|strains?|shear)\b/i.test(clause) && !JUDGES.test(clause)) return false;
  if (/\bstress(?:es)?\b/i.test(clause) && /^\s*(?:show|give|list|get)\b/i.test(clause)) return false;
  return YES_NO.test(clause) || OF_IT.test(clause) || clause.trim().split(/\s+/).length <= 3;
}

const FAILS = String.raw`(?:fail\w*|break\w*|broke\w*|crack\w*|snap\w*|collaps\w*|hold\w*|held|surviv\w*|pass\w*|(?:un)?safe\w*|strong|weak|ok|okay|fine|good|enough|adequate|sound|secure|protected|proof|critical|govern\w*|margins?|factor\s+of\s+safety|safety\s+factor|reserve|risk|danger|chances?|resist(?:s|ant|ance)?|prone|susceptible|vulnerable|immune|exposed)`;
/** What a verdict is asked of: after "in" stands a way or a place, after the others what would make it fail. */
const AFTER = new RegExp(String.raw`\b${FAILS}\s+(?:(?!(?:in|by|from|against|of|to|if|when|at|under|with|for)\b)[\w'’-]+\s+){0,3}?(in|by|from|against|due\s+to|because\s+of|owing\s+to|through|via|as\s+a\s+result\s+of|of|to)\s+([^,.;:?!]+)`, "gi");
const OF_ONLY = /\b(?:risk|danger|chances?)\b/i, TO_ONLY = /\b(?:resist\w*|prone|susceptible|vulnerable|immune|exposed)\b/i;
/** A check, a margin or an index is "for" a way; what a part is safe or good for is its use. */
const CHECKED_FOR = /\b(?:checks?|checked|margins?|index|ratio|factor(?:\s+of\s+safety)?|pass(?:es)?|verified|assessed|judged|tested)\s+for\s+([^,.;:?!]+)/gi;
const BEARS = /\b(?:surviv(?:e|es|ing)|withstand\w*|resists?|endure\w*|tolerate\w*|suffers?(?:\s+from)?|stands?\s+up\s+to)\s+([^,.;:?!]+)/gi;
/** "Does the fitting hold?", "will the tabs fail?": what is asked to hold is the part, a ply or another thing of the result, or it was not checked. */
const SUBJECT = new RegExp(String.raw`\b(?:do|does|did|will|would|can|could|is|are|was|were)\s+((?:the|its|this|that|these|those|all|both)\s+(?:[\w'’-]+\s+){0,2}?[\w'’-]+)\s+(?:(?:not|still|ever|also|really|actually|even|going\s+to|be|likely\s+to|about\s+to)\s+)*(?:fail|break|crack|snap|collapse|hold|survive|pass|safe|strong|ok|okay|fine|good|critical|give\s+(?:out|way)|give)\b`, "gi");
/** "Any creep failure?": the word before "failure" is a way, or says which failure. */
const OF_FAILURE = /\b(?:any|a|an|no|of|is|for|by|to|the|in|from)\s+((?:[a-z][\w-]*\s+){1,2})failures?\b(?!\s+(?:criteri\w*|index|ind\w*|load|mode|theor\w*|ply))/gi;
const ENDS = /\s+(?:(?:if|when|while|once|before|after|at|with|without|but|because|that|which|than|as|given|under|for|during|until|unless|on)\b|or\s+(?:does|do|is|will|not)\b|and\s+(?:does|do|is|will|at|what|which|how|where|by\s+how)\b).*$/i;

/** The words of the parts, places, loads, directions, criteria and amounts a verdict of the page does speak of; anything else is not checked. */
const WORDS = new Set((`a an the its it this that these those any all both each every some no one two three four five same other own my our your their
 is are be was were has have been not only just still even more most less much many lot little bit about around almost nearly really actually likely ever
 of in on at to by from and or nor with for as i we you they so far now yet here there then first second third last next earliest anything something nothing everything everywhere anywhere somewhere where what which who how
 coupon coupons plate panel part parts piece component specimen sample strip laminate laminates layup stack model design structure composite material carbon glass thing section gauge gage length width middle centre center mid midspan end ends edge edges side sides corner corners hole holes notch rim boundary grip grips tab tabs region regions area zone place places point points spot element elements node nodes face faces surface surfaces top bottom upper lower inner outer inside outside left right front back rear half whole entire net full
 ply plies layer layers lamina laminas laminae fiber fibers fibre fibres filament matrix resin degree degrees deg plus minus angle angles off axis on-axis off-axis cross
 wing wings skin skins web webs spar spars cap caps box root tip span chord station bay bays core leading trailing
 tension tensile compression compressive shear bending flexure flexural pulling pull pulled pushing push stretching stretch in-plane plane inplane transverse transversely longitudinal longitudinally axial axially lateral direction directions x y z sense principal interaction interactive combined kinking kink
 load loads loading loadings force forces applied reaction displacement deflection movement travel weight stress stresses strain strains case cases limit ultimate proof design working current present given level levels amount
 fail fails failed failing failure failures break breaks breaking breakage crack cracks cracking fracture rupture ruptures snap snapping damage hold holding survive pass safe safety strength strengths margin margins factor factors reserve ratio index mode modes way ways manner
 criterion criteria theory theories tsai hill wu hashin puck larc max maximum min minimum stress strain von mises tresca hoffman azzi chang christensen by-hand hand calculation
 order terms general total overall principle theory practice reality fact real life use service operation flight flying test tests testing lab question short long run runs analysis result results time times moment while beginning start end once second seconds minute minutes static statically slow slowly
 percent per cent mm cm m n kn lbf mpa gpa ksi psi kg in inch inches g gs unit units number numbers value values
 low high lower higher lowest highest small smaller large larger big bigger worst weakest best critical governing certain different particular single multiple several specific normal usual ordinary simple sudden suddenly early late premature prematurely final initial local locally global catastrophic complete possible potential structural mechanical
 collapse collapsing collapses concentration concentrations overload overloading brittle ductile thin thick thinner thicker being too weak weakness bad poor beam bar tube stacking sequence stroke book number answer answers conclusion assumption assumptions linear mesh meshing
 opinion view eyes machine machines fixture rig bench lab laboratory zeros nineties epoxy resins across along step steps increment picture photo image drawing plot graph chart figure table list summary shown above below here clean neat quasi isotropic rest remainder majority world room
 against risk risks chance chances danger sign signs kind type form result fea fem fe finite simulation simulated solver software calculated computed report page screen check checks checked change changes make makes improvement
 because due does do will would can could should me us him her them something else someone anyone people user engineer customer
`).split(/\s+/).filter(Boolean));
/** The parts, loads and cases a wing is worked for too (`wing/loads.py`). */
const WING_WORDS = new Set(`torsion torsional twist twisting torque lift lifting cruise cruising dive diving gust gusts gusting up down upward downward maneuver maneuvers manoeuvre manoeuvres pull-up pull-ups stall stalls stalling flaps stowed extended
 positive negative attack roll rolling level turn turns turning speed speeds altitude envelope`.split(/\s+/));
/** One slip of the hand from a word: a letter left out, put in, changed or swapped with the next. */
function slipOf(typed: string, word: string): boolean {
  if (Math.abs(typed.length - word.length) > 1 || typed[0] !== word[0]) return false;
  let i = 0; while (i < typed.length && typed[i] === word[i]) i += 1;
  const a = typed.slice(i), b = word.slice(i);
  return a.slice(1) === b.slice(1) || a.slice(1) === b || a === b.slice(1) || (a[0] === b[1] && a[1] === b[0] && a.slice(2) === b.slice(2));
}
/** Words a letter away from one of the list that are no slip of it. */
const OWN_WORD = new Set(["suction", "lateral", "shock"]);
const LONG = [...WORDS].filter((word) => word.length >= 5);
const listedWord = (word: string, wing: boolean): boolean => WORDS.has(word) || (wing && WING_WORDS.has(word)) || (word.length >= 5 && !OWN_WORD.has(word) && LONG.some((known) => slipOf(word, known)));
const unlisted = (word: string, wing: boolean): boolean => /[a-z]{2}/i.test(word) && !/\d/.test(word) && !listedWord(word.replace(/['’]s?$/, ""), wing)
  && !word.split("-").every((half) => WORDS.has(half) || (wing && WING_WORDS.has(half)) || /^\d*$/.test(half));
const ARTICLES = /^(?:(?:a|an|the|its|any|some|this|that|these|those|all|both|of|in|by|from)\s+)+/i;

/** What a phrase names that the result does not speak of, each said back in the engineer's own words. */
function unlistedIn(phrase: string, wing: boolean): string[] {
  return phrase.replace(ENDS, "").split(/\s+(?:and|or|nor)\s+|\s*\/\s*/i).map((part) => part.replace(ARTICLES, "").trim())
    .filter((part) => part && part.split(/\s+/).length <= 5 && part.toLowerCase().split(/\s+/).some((word) => unlisted(word, wing)));
}

/** The things a question of the page's verdict names that no check of the result is of, read by no list of ways. */
function byRule(clause: string, judges: boolean, wing: boolean): string[] {
  const out: string[] = [];
  for (const m of clause.matchAll(BEARS)) out.push(...unlistedIn(m[1], wing));
  if (!judges) return out;
  for (const m of clause.matchAll(AFTER)) {
    const prep = m[1].toLowerCase(), said = m[0].slice(0, m[0].length - m[2].length);
    if ((prep === "of" && !OF_ONLY.test(said)) || (prep === "to" && !TO_ONLY.test(said))) continue;
    out.push(...unlistedIn(m[2], wing));
  }
  for (const m of clause.matchAll(CHECKED_FOR)) out.push(...unlistedIn(m[1], wing));
  for (const m of clause.matchAll(SUBJECT)) out.push(...unlistedIn(m[1], wing).map((part) => (/^(?:the|its|these|those|both|all)\s/i.test(m[1]) ? `the ${part}` : part)));
  for (const m of clause.matchAll(OF_FAILURE)) out.push(...unlistedIn(m[1].trim(), wing));
  return [...new Set(out)];
}

/** The ways of failing a message asks this part about that its result does not check, or null. `judges`: whether the page would answer it
 * with its verdict; `rule`: whether what no list knows is told by the rule too, of another question only from what the part is asked to bear. */
export function wayAsked(message: string, held: WaysHeld, judges: boolean, rule = true): WayAsked | null {
  const text = message.replace(LEFT_ASIDE, " "), ways: Way[] = [];
  let rest = text, told = false;
  for (const clause of text.split(/(?<=[.?!;])\s+/)) {
    if (!(judges && !EXPLAINS.test(clause)) && !asksOfPart(clause)) continue;
    let left = clause;
    for (const way of KNOWN) {
      if ((way.only && way.only !== held.of) || !way.said.test(clause) || way.but?.test(clause) || (held.of === "wing" && way.wingBut?.test(clause))) continue;
      if (held.of === "plies" && held.modes.some((mode) => mode.includes(way.name) || way.name.includes(mode))) continue; // a run that checks it
      ways.push({ name: (held.of === "wing" && way.onWing) || way.name, ...(way.many ? { many: true } : {}), ...(way.by ? { by: way.by } : {}) });
      left = left.replace(new RegExp(way.said.source, "gi"), " ");
    }
    if (held.of === "wing" && (judges || asksOfPart(clause)) && RIB_FAILS.test(clause) && !/\bbuckl/i.test(clause)) ways.push({ name: "a rib breaking", by: "rib" });
    if (rule && !ways.length && !SETS.test(clause)) for (const name of byRule(clause, judges, held.of === "wing")) told = !!ways.push({ name: /^the\s/.test(name) ? name : `“${name}”`, ...(/^the\s.*[^s]s$/.test(name) ? { many: true } : {}) });
    rest = rest.replace(clause, tidied(left));
  }
  return ways.length ? { ways: ways.filter((way, i) => ways.findIndex((w) => w.name === way.name) === i), rest, ...(told ? { told } : {}) } : null;
}
const RIB_FAILS = /\bribs?\b(?:\s+(?!(?:do|does|is|are|will|would|can|could)\b)[\w'’-]+){0,3}?\s+(?:fail\w*|break\w*|broke\w*|crack\w*|crush\w*|hold\w*|surviv\w*|pass\w*|safe\w*|strong|strength|ok|okay|fine|margins?)\b|\b(?:margins?|strength)\s+(?:of|in|for)\s+(?:the\s+|a\s+)?ribs?\b|\b(?:fail|break|crack)\w*\s+(?:in|of)\s+(?:the\s+|a\s+|any\s+)?ribs?\b/i;
/** What is left of a question once the ways are out of it: "does it fail in or shear?" asks "does it fail in shear?". */
const tidied = (text: string): string => text.replace(/\b(in|by|from|against)\s+(?:(?:and|or|nor)\s+)+/gi, "$1 ").replace(/\s+(?:and|or|nor)\s+(?=[?.!,;]|$)/gi, " ").replace(/\s{2,}/g, " ");

const capital = (text: string): string => text.charAt(0).toUpperCase() + text.slice(1);
const listed = (words: readonly string[], last = "and"): string => (words.length > 1 ? `${words.slice(0, -1).join(", ")} ${last} ${words[words.length - 1]}` : words[0] ?? "");

/** The heading and the first line of the answer: what is not checked, and that this is neither a yes nor a no. `noun`: "coupon", "wing". */
export function wayWords(ways: readonly Way[], noun: string, where: string): { heading: string; line: string } {
  const names = ways.map((way) => way.name), many = names.length > 1 || !!ways[0]?.many;
  const whole = `${capital(listed(names))} ${many ? "are" : "is"} not checked ${where}`;
  return { heading: whole.length <= 70 ? whole : `${capital(names[0])} and ${names.length - 1} more are not checked`,
    line: `${whole.length <= 70 ? "" : `Not checked: ${listed(names)}. `}Nothing here says whether the ${noun} fails that way: this is not a yes and not a no.` };
}
