/** Which ways of failing, loads and parts a question names that the result beside it does not check (ADR-0099 amendment 24): "does it fail in
 * peel?", "will the plies come apart?", "does the hinge hold?". One fixed list, of what is known not to be checked. It says "not checked" only
 * of what is on it and is missing from the checks read from the result, never of a word it does not know. Whether a question may get a yes or
 * a no is not decided here: what the page has understood of a question decides that. Pure: it reads words. */

/** What a page's result checks: a coupon's, a plate's or an imported model's plies, by the modes its criteria are worked in, or a wing. */
export type WaysHeld = { of: "plies"; modes: readonly string[] } | { of: "wing" };
/** A way named: as it is said back, whether that is several things, and, of a wing, which part of its finite element check works it. */
export type Way = { name: string; many?: boolean; by?: "rib" | "flutter" };
/** The ways named that are not checked, and the message with their words taken out, in which another case may still be named. */
export type WayAsked = { ways: Way[]; rest: string };

type Known = Way & { said: RegExp; /** The entry is a list of parts: the one named is said back. */ part?: boolean; /** Where these words are of something the result does check, or of no failing. */ but?: RegExp; wingBut?: RegExp; onWing?: string; only?: WaysHeld["of"] };
const PLIES_OF = String.raw`(?:pl(?:y|ies)|layers?|laminas?|laminae|lamina?tes?)`;
const KNOWN: Known[] = [
  { name: "delamination", said: new RegExp([String.raw`\bde[\s-]?lam\w*`, String.raw`\b${PLIES_OF}\b[^,.;?]{0,30}\b(?:separat\w*|part(?:ing)?\b(?!\s+of)|(?:com|break|pull|split|fall|peel|pop)\w*\s+(?:apart|loose|off|away|free)|unstick|unstuck|open(?:s|ing)?(?:\s+up)?\b)`,
    String.raw`\bunzip\w*`, String.raw`\bseparat\w*\s+(?:of|between)\s+(?:the\s+)?${PLIES_OF}\b`, String.raw`\bbetween\s+(?:the\s+|its\s+|any\s+|two\s+)?${PLIES_OF}\b`, String.raw`\binter[\s-]?pl(?:y|ies)\b`, String.raw`\binterfaces?\b`,
    String.raw`\b(?:will|does|do|did|could|can|might|may|going\s+to|it|has|have)\s+(?:\w+\s+){0,2}?(?:separate[sd]?\b(?!\s+from\s+(?:the\s+|its\s+)?(?:\w+\s+)?(?:spars?|ribs?|skins?|webs?|cores?|caps?|stringers?)\b)|com(?:e|es|ing)\s+apart)\b`, String.raw`\bfree[\s-]edge\s+(?:stress(?:es)?|effects?|fail\w*|crack\w*)`].join("|"), "i") },
  { name: "peel", said: /\bpeel\w*|\bcleav\w+/i },
  { name: "interlaminar shear", said: /\binter[\s-]?laminar\s+shear\b|\bilss\b|\bshort[\s-]beam\b|\bthrough[\s-](?:the[\s-])?thickness\s+shear\b/i },
  { name: "failure through the thickness", said: /\binter[\s-]?laminar\b(?!\s+shear)|(?<!\b(?:all|every|each|any)\s+(?:of\s+)?(?:the\s+)?(?:pl(?:y|ies)|layers?)\s+)\bthrough[\s-](?:the[\s-])?thickness\b(?!\s+shear)|\bflat[\s-]?wise\b|\b(?:z|thickness)[\s-]direction\b|\bout[\s-]of[\s-]plane\s+(?:stress(?:es)?|strength|tension|fail\w*|shear)/i },
  // a wing's skins are checked in compression and its spar webs in shear; no other part and no other way of buckling is
  { name: "buckling", onWing: "that way of buckling", said: /\b(?:micro[\s-]?)?buckl\w*|\binstabilit\w*|\bsnap[\s-]through\b|\b(?:it|part|coupon|plate|laminate|panel)(?:\s+(?:stay|remain)s?)?\s+(?:un)?stable\b|\b(?:los\w+|elastic)\s+stability\b|\bcrumpl\w*/i, but: /\bmicro[\s-]?buckl|\bfib(?:er|re)s?\s+buckl|\bbuckl\w*\s+of\s+(?:the\s+)?fib/i,
    // the skins' and the webs' own buckling is worked, in compression and in shear, wherever on them it is asked of; so is "does it buckle?"
    wingBut: new RegExp([String.raw`^(?!.*\b(?:ribs?|caps?|flanges?|cores?|stringers?|stiffeners?|columns?|cells?|faces?|global(?:ly)?|overall|euler|micro)[\s-]+(?:(?!skins?|webs?)\w+\s+){0,2}?buckl)`,
      String.raw`(?!.*\bbuckl\w*\s+(?:of|in)\s+(?:the\s+|a\s+|its\s+)?(?:\w+\s+)?(?:ribs?|caps?|flanges?|cores?|stringers?|stiffeners?|columns?|cells?|faces?)\b)`,
      String.raw`(?!.*\bskins?\b.*\bbuckl\w*\s+(?:in|under|by|from)\s+shear)(?!.*\bshear\s+buckl\w*\s+of\s+(?:the\s+)?(?:\w+\s+)?skins?\b)(?!.*\bskins?\s+shear\s+buckl)`,
      String.raw`(?!.*\bwebs?\b.*\bbuckl\w*\s+(?:in|under|by|from)\s+(?:compress|bend))`].join(""), "i") },
  { name: "wrinkling", said: /\bwrinkl\w*|\bcrimp\w*/i },
  { name: "dimpling", said: /\bdimpl\w*/i },
  { name: "fibre pull-out", said: /\bfib(?:er|re)s?[\s-]+(?:pull\w*|com\w+|slip\w*)[\s-]+out\b/i },
  { name: "crippling", said: /\bcripp?l\w*/i },
  { name: "bearing", said: /(?<!\b(?:load|it|part|coupon|plate|laminate|wing|pl(?:y|ies)|skins?|webs?)[\s-])\bbearing\b(?!\s+(?:capacity|load\s+capacity|in\s+mind|up|the\s+(?:load|weight|force|pull)|this|that|\d))|\b(?:tear|shear|pull)\w*[\s-]?(?:out|through)\b(?!\s+(?:the\s+|a\s+|any\s+)?(?:[-+±]?\d+\S*\s+)?(?:pl(?:y|ies)|layers?|laminate)\b)/i, but: /\bfib(?:er|re)s?[\s-]+pull/i },
  { name: "a bond letting go", said: /\b(?:de|dis|un)[\s-]?bond\w*|\bunglu\w*|\bbonds?\b|\bbond[\s-]?lines?\b|\badhesives?\b|\bglued?\b|\bepoxy\s+joints?\b|\bcom(?:e|es|ing)\s+(?:unstuck|undone|unglued)\b|\b(?:com|peel|pull|pop|fall|lift|separat)\w*\s+(?:off|away\s+from|from|free\s+of)\s+(?:of\s+)?(?:the\s+|its\s+|their\s+)?(?:upper\s+|lower\s+|front\s+|rear\s+)?(?:spars?|ribs?|skins?|webs?|cores?|caps?|stringers?)\b/i },
  { name: "the bolts", many: true, said: /(?<!\bthrough\s+(?:an?|the)\s+)\bbolt\w*|\bfasteners?\b|\brivet\w*|\bscrews?\b/i },
  { name: "the core crushing", said: /\bcrush\w*[^,.;?]*\bcores?\b|\bcores?\b[^,.;?]*\bcrush\w*/i },
  { name: "the core in shear", only: "plies", said: /\bcores?\b[^,.;?]*\bshear\w*|\bshear\w*[^,.;?]*\bcores?\b/i },
  { name: "crushing", said: /\bcrush\w*/i, but: /\bcores?\b/i },
  { name: "fatigue", said: /\bfatigue\w*|\bcycl(?:es?|ic\w*|ing)\b|\bwear(?:s|ing)?\s+(?:out|down|away)\b|\blife[\s-]?(?:time|span)\b|\bservice\s+life\b|\bendurance\b|\brepeated(?:ly)?\s+(?:load\w*|use|flights?|pulls?|stress\w*)|\b(?:many|repeated|thousands?\s+of|hundreds?\s+of|\d[\d,]*|a\s+(?:thousand|hundred|million))\s+(?:flights|landings|uses|loadings|load\s+cycles|pulls)\b|\bagain\s+and\s+again\b|\bover\s+and\s+over\b|\bhow\s+long\s+(?:will|would|does|can|could)\s+(?:it|this|the\s+\w+)\s+last\b/i },
  { name: "creep", said: /\bcreep\w*|\bstress[\s-]relax\w*|\bstress[\s-]rupture\b|\b(?:sustained|constant|permanent|long[\s-]lasting)\s+load\w*/i },
  { name: "failure over time", said: /\bover\s+(?:time|the\s+years|its\s+life)\b|\bdurab\w*|\blong[\s-]term\b|\bit\s+last\b(?!\s+(?:time|run|week|night))|\bag(?:e?ing|es)\b|\bforever\b|\bfor\s+(?:good|ever|decades|years|life)\b|\b(?:in|over)\s+the\s+long\s+(?:run|term)\b|\b(?:after|for|over|in|within)\s+(?:\w+\s+){0,2}?(?:years?|decades?|months?)\b/i },
  { name: "damage tolerance", said: /\bdamage[\s-]toleran\w*|\bresidual\s+strength\b/i },
  { name: "the effect of voids", said: /\bvoids?\b(?!\s+(?:content|fraction|volume))|\bporos\w*|\bblister\w*/i },
  { name: "impact", said: /\b(?:on|from|after|under|against|for|to|of|by|survive\w*|withstand\w*|resist\w*|take|low[\s-]velocity)\s+(?:an?\s+|any\s+|the\s+)?impacts?\b(?!\s+(?:of|on)\b)|\bimpact\s+(?:damage|loads?|resist\w*|strength|energy|fail\w*|test\w*)|\bimpacted\b|(?<!\b(?:ha(?:s|ve)|had|makes?|made|big|main)\s(?:an?\s)?)\bimpact\b(?=\s*(?:$|[?,;.]|(?:and|or)\b))|\bbird[\s-]?strikes?\b|\bhail\w*\b|\bballistic\w*|\bbullets?\b|\btool\s+drops?\b|\bdropped\s+(?:tool|on|onto)\b|\b(?:is|gets?|got|being|was|were|it['’]s)\s+(?:hit|struck)\b|\bcrash(?:es|worth\w*)?\b|\bbvid\b|\b(?:a|any|hard|sharp|some)\s+(?:blows?|knocks?|jolts?|kicks?)\b|\bshock\s+load\w*|\bblasts?\b|\bexplosions?\b|\b(?:high\s+strain[\s-]rates?|rough\s+handling)\b/i },
  { name: "a lightning strike", said: /\b(?:struck|hit)\s+by\s+lightning\b|\blightning(?:[\s-]+strikes?)?\b/i, but: /\blightning\s+holes?\b/i },
  { name: "wear", said: /\babras\w*|\b(?:by|from|against|to)\s+wear\b|\bfrett\w*|\bscuff\w*|\bchaf(?:e|ing)\b/i },
  { name: "corrosion", said: /\bcorro\w*|\brust\w*|\bgalvanic\w*|\berosion\b|\berod\w*/i },
  { name: "yielding", said: /\bplastic(?:ally|ity)\b|\bplastic\s+(?:deform|strain|collapse)\w*|\bnecking\b|\byield(?:s|ing|ed)?\b(?!\s+(?:strength|stress|point|criteri\w*|an?\s+(?:value|result|number|answer|load|margin|factor|failure)|the\s+(?:same|value|result|answer)|\d|twice\b|double\b|half\b|triple\b|(?:two|three|four)\s+times\b|linear\b|proportional\b|an?\s+(?!lot|bit|little)))/i },
  { name: "crack growth", said: /\bcracks?\s+(?:to\s+)?(?:grow\w*|propagat\w*|spread\w*|extend\w*|extension|run(?:s|ning)?|open\w*)|\b(?:growth|propagation)\s+of\s+(?:a\s+|the\s+)?cracks?|\bfracture\s+(?:toughness|mechanics|energy)|\bopening\s+mode\b|\benergy\s+release\b|\bstress\s+intensity\b|\bg[\s_]?i{1,2}c\b|\bk[\s_]?1?i?c\b|\bmode[\s-](?:ii?i?|[123])\b(?!\s+(?:should|want|need|have|am|see|read))/i },
  { name: "splitting", said: /\bsplit(?:s|ting)?\b(?!\s+(?:between|into|evenly|equally|the))/i, but: /\bmatrix\b|\b(?:along|parallel\s+to)\s+(?:the\s+)?fib|\blongitudinal/i },
  { name: "heat, cold or moisture", said: /\bmoist\w*|\bhumid\w*|\b(?:hot|warm)[\s/-]*wet\b|\b(?:water|sea\s?water|salt|sun(?:light)?|uv|rain|fire|flames?|chemicals?)\b(?!\s?jet)|\b(?:in|to|by|against)\s+(?:jet\s+)?fuel\b|\bmelt\w*|\bburn(?:s|t|ing)?\b|\bthermal(?:ly)?\b|\b(?:heat|heated|freez\w*|cryogenic\w*)\b|\bthe\s+cold\b|\bdesert\b|\barctic\b|\bweather\w*|(?<!\broom[\s-])\btemperatures?\b|\bresidual\s+stress(?:es)?|\bcur(?:e|ing)\s+stress(?:es)?/i },
  { name: "net-section failure", said: /\b(?:by|in|of|from|against)\s+(?:the\s+)?net[\s-]section\b|\bnet[\s-]section\s+(?:fail\w*|break\w*|rupture|tension|strength|margin)|\bthe\s+net[\s-]section\s+(?:hold|surviv|pass)\w*/i },
  { name: "punching through", said: /\bpunch\w*|\bpunctur\w*/i },
  { name: "the tabs or grips", many: true, said: /\b(?:do|does|did|will|would|can|could|are|is)\s+(?:the|its|my|our)\s+(?:end\s+)?(?:tabs?|grips?)\b|\b(?:tabs?|grips?)\s+(?:slip\w*|slid\w*|hold\w*|fail\w*|com\w+\s+(?:off|loose))\b/i },
  { name: "a side load", only: "wing", said: /\bside(?:ways)?[\s-]loads?\b/i },
  { name: "the skin outside the spars", only: "wing", said: /(?<!\bfrom\s+the\s)\b(?:leading|trailing)[\s-]edges?\b|\bnose\b|\bskins?\s+(?:ahead|forward|in\s+front|aft|behind)\b/i },
  { name: "a hole or a notch", only: "wing", said: /\b(?:at|from|near|around|by|in|of)\s+(?:the|a|any|its)\s+(?:\w+\s+)?(?:holes?|notch(?:es)?|cut[\s-]?outs?)\b/i },
  { name: "a part not modelled", part: true, said: /\b(lugs?|hinges?|(?:(?!(?:the|an?|do|does|did|will|would|can|could|is|are|its|my|our|your|this|that|these|those|any|all|both|each|every|and|or|but|in|at|of|on|to|if|when|with|by|from|for|should|may|might|has|have)\b)\w+\s+)?fittings?|(?:(?!(?:the|an?|do|does|did|will|would|can|could|is|are|its|my|our|your|this|that|these|those|any|all|both|each|every|and|or|but|in|at|of|on|to|if|when|with|by|from|for|should|may|might|has|have)\b)\w+\s+)?inserts?|seams?|potting|brackets?|attachments?|(?<!\bwith\s+(?:(?:the|full|max(?:imum)?)\s+)?)ailerons?|fuselage|(?:pins?|splices?|coating|paint)|(?:fuselage|root|wing|glued|bonded|bolted)\s+joints?|joints?|welds?)\b(?!\s+(?:up|down|stowed|extended|value|the\s+value))/i, but: /\bjoint\s+(?:load|effect)|\binsert\s+(?:a|an|the|it|one|two|\d)\b/i },
  { name: "any other way of failing", but: /\bthe\s+other\s+way\b|\ball\s+the\s+way\b|\b(?:pull|push|load|turn|bend|press|twist)\w*\b.{0,30}\bother\s+(?:way|direction)\b/i, said: /\b(?:other|different|another)\s+(?:failure\s+)?(?:ways?|modes?|manners?|mechanisms?|kinds?\s+of\s+failure|failures?)\b|\b(?:every|all|each|any)\s+(?:the\s+|of\s+the\s+)?(?:possible\s+|known\s+|other\s+)?(?:failure\s+)?(?:ways?|modes?|mechanisms?)\b|\b(?:against|from)\s+(?:anything|everything|whatever)\b|\bfail(?:s|ing)?\s+(?:otherwise|differently)\b|\b(?:anything|something|nothing|what)\s+else\b|\ball\s+(?:possible\s+)?failures\b|\bno\s+way\s+(?:it|this|that|the\s+\w+)\s+(?:can|could|will)\b|\bin\s+(?:all\s+respects|every\s+respect)\b/i },
  { name: "warping", said: /\bwarp(?:s|ed|ing|age)?\b/i, but: /\bwarp\s+(?:direction|yarns?|tows?|fib\w+|and\s+(?:weft|fill))\b/i },
  { name: "leaking", said: /\bleak\w*/i },
  { name: "flutter", only: "wing", by: "flutter", said: /\bflutter\w*/i },
  { name: "altitude", only: "plies", said: /\baltitudes?\b/i },
  { name: "flutter", only: "plies", said: /\bflutter\w*/i },
  { name: "vibration", only: "plies", said: /\bacoustic\w*|\bvibrat\w*|\bresonan\w*/i },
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

/** What a list entry's words are of here: null where the result checks it, or the words say something else. */
function nameOf(way: Known, clause: string, held: WaysHeld): string | null {
  if ((way.only && way.only !== held.of) || !way.said.test(clause) || way.but?.test(clause)) return null;
  if (held.of === "wing" && way.wingBut?.test(clause.replace(AT_A_PART, " "))) return null;
  if (held.of === "plies" && held.modes.some((mode) => mode.includes(way.name) || way.name.includes(mode))) return null; // a run that checks it
  return way.part ? `the ${way.said.exec(clause)![1].toLowerCase()}` : (held.of === "wing" && way.onWing) || way.name;
}
/** A part named as a place: "the skin between the ribs", "at the first rib". */
const AT_A_PART = /\b(?:between|near|at|beside|by|from|to|over|above|below|under|along|outboard\s+of|inboard\s+of|next\s+to)\s+(?:(?:the|a|an|any|each|every|two|its|both|adjacent|first|second|third|fourth|last|next|and|front|rear|main|root|tip)\s+)*(?:ribs?|spars?|stringers?|caps?|webs?)\b/gi;

/** The unchecked ways a message asks this part about, or null. `judges`: whether the page would answer it with its verdict. What
 * the page has not understood is the gate's to say (`leftUnread`, lib/way-pulled.ts); here only a way of the list is named. `rest` is the
 * question with those ways out of it. */
export function wayAsked(message: string, held: WaysHeld, judges: boolean): WayAsked | null {
  const text = message.replace(LEFT_ASIDE, " "), ways: Way[] = [];
  let rest = text;
  for (const clause of text.split(/(?<=[.?!;])\s+/)) {
    if (!(judges && !EXPLAINS.test(clause)) && !asksOfPart(clause)) continue;
    const before = ways.length;
    let kept = clause;
    for (const way of KNOWN) {
      const name = nameOf(way, clause, held), all = new RegExp(way.said.source, "gi");
      if (name === null) continue;
      ways.push({ name, ...(way.many || (way.part && /[^s]s$/.test(name)) ? { many: true } : {}), ...(way.by ? { by: way.by } : {}) });
      kept = kept.replace(all, " ");
    }
    if (held.of === "wing" && RIB_FAILS.test(clause) && !/\bbuckl/i.test(clause)) ways.push({ name: "a rib breaking", by: "rib" });
    if (ways.length > before) rest = rest.replace(clause, tidied(JUDGES.test(kept) ? kept : tidied(kept).replace(/\s*([?.!;]*)\s*$/, " fail$1"))); // "at twice the load does it peel?" asks at twice the load
  }
  return ways.length ? { ways: ways.filter((way, i) => ways.findIndex((w) => w.name === way.name) === i), rest } : null;
}
/** A rib is asked about only where the rib is what is to hold: "does the root rib hold?". One that says where on the skin, the web or the wing
 * ("the skin at the first rib", "in the rib bay") is a place, and its strength never answers for another part. */
const RIB_FAILS = new RegExp([String.raw`(?:^|[,;:]\s*|\b(?:do|does|did|don['’]?t|doesn['’]?t|is|are|isn['’]?t|aren['’]?t|will|would|can|could|if|whether|that|so)\s+)(?:(?:(?:any|all|each|both|either|one|some)\s+of|the|a|an|any|all|each|every|both|its|my|our|this|wing(?:['’]?s)?|first|second|third|last|root|tip|end|inner|outer|middle|inboard|outboard|also)\s+)*ribs?(?:\s+(?:\d+|and|or|to))*(?:\s+(?:is|are))?(?:\s+(?!(?:do|does|is|are|will|would|can|could|at|near|in|on|of|by|spacing|bays?|stations?|panels?|pitch)\b)[\w'’-]+){0,3}?\s+(?:fail\w*|break\w*|broke\w*|crack\w*|crush\w*|hold\w*|surviv\w*|pass\w*|safe\w*|strong|strength|ok|okay|fine|margins?)\b`,
  String.raw`\b(?:margins?|strength)\s+(?:of|in|for)\s+(?:the\s+|a\s+)?ribs?\b(?!\s+(?:bays?|spacing|stations?|panels?|regions?|areas?|zones?|vicinity))`, String.raw`\b(?:fail|break|crack)\w*\s+(?:in|of)\s+(?:the\s+|a\s+|any\s+)?ribs?\b(?!\s+(?:bays?|spacing|stations?|panels?|regions?|areas?|zones?|vicinity))`].join("|"), "i");
/** What is left of a question once the ways are out of it: "does it fail in or shear?" asks "does it fail in shear?". */
const tidied = (text: string): string => text.replace(/\b(in|by|from|against)\s+(?:(?:and|or|nor)\s+)+/gi, "$1 ").replace(/\s+(?:and|or|nor)\s+(?=[?.!,;]|$)/gi, " ").replace(/(?:\s+(?:in|by|from|against|to|for|of|due|because|under|with|without))+\s*(?=[?.!,;]|$|\s(?:at|under|when|if|with|for|on|near)\b)/gi, "").replace(/\s{2,}/g, " ");

const capital = (text: string): string => text.charAt(0).toUpperCase() + text.slice(1);
const listed = (words: readonly string[], last = "and"): string => (words.length > 1 ? `${words.slice(0, -1).join(", ")} ${last} ${words[words.length - 1]}` : words[0] ?? "");

/** The heading and the first line of the answer: what is not checked, and that this is neither a yes nor a no. `noun`: "coupon", "wing". */
export function wayWords(ways: readonly Way[], noun: string, where: string): { heading: string; line: string } {
  const names = ways.map((way) => way.name), many = names.length > 1 || !!ways[0]?.many;
  const whole = `${capital(listed(names))} ${many ? "are" : "is"} not checked ${where}`;
  return { heading: whole.length <= 70 ? whole : `${capital(names[0])} and ${names.length - 1} more are not checked`,
    line: `${whole.length <= 70 ? "" : `Not checked: ${listed(names)}. `}Nothing here says whether the ${noun} fails that way: this is not a yes and not a no.` };
}
