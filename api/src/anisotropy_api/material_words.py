"""Another material in an engineer's sentence, for every planner whose engine drops what the material before was given
(`anisotropy_engine.another_material`; ADR-0236).

The engine decides what is left behind, by comparing what a change states with what the part held. Here the engineer is asked once for the new
values, the answer is read, and what is not used is said. A sentence that names a new material in words the plan does not carry is caught too, by
what is left of it without the plain words of a load, a size, a count or a question (`_PLAIN`): no list of materials is complete, and a word that is no
plain one is asked about once.

Nothing here computes a result (ADR-0001)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from .bolted_words import written_in
from .fracture_energy import words_of_energies
from .joint_words import answer_text, told, told_all
from .message_text import REACH, ends_at, last_end, last_span, next_start, said_between

Left = list[tuple[str, str, str, Any]]  # for each value left behind: the part, the value in words, its path and the value in the table's units

# The words a change of load, size, count or layout is written in, and those of its questions. No word here names a material, a grade, a treatment or how one material
# compares with another ("softer", "cast", "grade", "stock"): any other word may, and the strengths given before are then no longer taken for granted.
_PLAIN = frozenset("""
a an the this that these those it its itself they them their there here we us our ours i i'm i've i'd i'll me my you your he she one ones ones' each every both all everything either neither any some none no not nor
and or but so if then than else as at by for from in into of off on onto out over per to under until till up upon with within without between across along through down back around about after again against before behind
below beneath beside beyond during above near next since toward towards via while where when which what what's whats who whose why how whether because although though unless is isn't are aren't am be been being was wasn't were
weren't has hasn't have haven't had having do does doesn't did didn't don't done doing can can't cannot could couldn't may might must shall should shouldn't will won't would wouldn't let let's lets it's that's there's
they're we're we've we'd you're you've ok okay please thanks thank hi hello yes yeah just only also too even still yet now already always never once twice today later soon instead maybe perhaps really very quite rather almost nearly
exactly approximately roughly
make makes made making set sets setting put puts putting change changes changed changing move moves moved moving keep keeps kept keeping leave leaves left leaving add adds added adding remove removes removed removing drop drops
dropped take takes took taken taking give gives gave given giving get gets got getting go goes going gone went come comes coming came use uses used using try tries tried trying have want wants wanted need needs needed like let see
show shows shown tell tells told ask asks asked know knows known think thought look looks looking find finds found work works worked working run runs running rerun redo recalculate recompute calculate calculated compute computed
check checks checked checking verify solve solved compare compared comparing report reports reported list state states stated explain describe read reads write start starts started stop stops end ends ended stay stays stayed remain remains
hold holds held holding carry carries carried carrying bear bears share shares shared sharing pull pulls pulled pulling push pushed apply applies applied applying increase increases increased raise raised lower lowered reduce reduced
decrease decreased double doubled halve halved cut cuts divide divided split splits spread widen widened narrow narrowed lengthen shorten shortened thicken thin thinned drill drills drilled redrill redrilled redrilling redrawn fit fits fitted fitting
fail fails failed failing failure fall falls break breaks breaking broke tear tears shear shears sheared slip yield yields yielding happen happens become becomes seem seems mean means matter matters depend depends affect affects improve improves
help helps suggest recommend choose pick allow allows allowed expect assume assumes assumed suppose consider considering include includes including exclude ignore ignoring follow follows meet meets satisfy pass passes correct corrected update updated fix
load loads loaded loading force forces tension tensile compression compressive bending moment pressure stress stresses strain strains strength strengths modulus moduli stiffness young's poisson's margin margins safety factor factors ratio ratios
allowable allowables capacity limit limits ultimate knockdown concentration net section gross area bypass bearing edge edges distance distances spacing spacings space spaced pitch width widths length lengths height thickness thicknesses thick thin thicker thinner thinnest thickest
wide wider widest narrower narrowest long longer longest short shorter shortest tall deep deeper big bigger biggest large larger largest small smaller smallest high higher highest low lowest great greater greatest less least more most much many few fewer enough
extra additional total overall whole entire full half third quarter part parts piece number numbers count amount size sizes sized dimension dimensions diameter diameters dia radius clearance gauge value values input inputs unit units metric imperial
row rows column columns line lines layout pattern position positions place places placed side sides end face faces top bottom upper left right front rear middle centre center central inner inside outer outside main first second third fourth fifth sixth last
zero one two three four five six seven eight nine ten eleven twelve dozen single pair couple triple
joint joints lap splice splices butt hole holes bolt bolts bolted bolting fastener fasteners screw screws pin pins rivet rivets riveted shank thread head nut nuts washer washers plate plates sheet sheets member members bar bars strap straps skin skins patch patches patched doubler doublers
cover covers panel panels strip strips structure repair design designs damage crack
case cases answer answers question questions result results method methods hand estimate model calculation calculations calc calcs rule rules reading step steps way ways thing things time times point points reason difference differences direction
same similar equal equally unchanged identical alike even evenly uneven unevenly current currently present previously originally actual real true false bad worse worst weakest critical safe unsafe
sure possible possibly likely certain easy simple different-sized apart together alone separately aligned staggered symmetric far close closer closest nearer straight parallel perpendicular transverse longitudinal axial normal
swap swaps swapped swapping exchange exchanged switch switched switching replace replaces replaced replacing substitute sit sits sitting open opens opened close closed closing join joins joined lie lies stand stands bring brings brought pass passes passed passing transfer transfers
transferred reach reaches reached reaching exceed exceeds exceeded govern governs governing control controls controlled result resulting cause causes caused act acts acting lose loses lost save saves saved spend order ordered send sent receive buy bought call called name named refer mark marked
mounted attach attached connect connected insert inserted locate located arrange arranged align shift shifted extend extends extended round rounded square flat plain bare main full-scale scale scaled spread evened bend bends bent buckle slide pack
measure measured measures test tests tested testing inspect inspected confirm confirmed note noted see seen notice realise realize remember forget forgot guess doubt wonder hope talk speak say says said word words sentence weight weights mass cost costs price money budget space room access reach shortened savings message number drawing drawings sketch picture figure table file folder email document
page chapter book spec specs specification requirement requirements customer client boss team colleague engineer engineers supervisor friend people person shop floor workshop office project job task programme program flight aircraft airplane plane wing tail fuselage vehicle machine rig fixture lab
week weeks day days month months year years hour hours minute minutes yesterday tomorrow tonight morning afternoon evening monday tuesday wednesday thursday friday saturday sunday past recent recently earlier late later early soon ago finally anyway anymore ever often usually sometimes generally typically mostly mainly
among amongst peak maximum minimum max min average mean nominal typical uniform constant variable level levels range ranges set-up setup option options choice choices version versions list summary detail details result effect effects influence reserve remaining rest balance account accounts share error errors mistake mistakes wrongly
analysis analyse analyze analyses finite element elements fe fea cad 3d 2d view views plot graph chart sweep optimise optimize optimised optimized optimisation optimization summarise summarize summarized formula formulas equation equations theory theories assumption assumptions shortcoming shortcomings boundary boundaries undo redo
elastic elastically linear nonlinear static tau sigma alpha beta
overlap overlaps gust gusts dynamic dynamically meant gripped preload preloads preloaded pretension apiece
new-line per-bolt half-way halfway midway mid quarter-point outermost innermost inward outward inwards outwards upward downward onwards forward forwards backward backwards sideways lengthwise crosswise around everywhere anywhere somewhere nowhere elsewhere nearby
big-end huge tiny little bit lot lots plenty couple several various certain particular specific individual respective respectively corresponding relevant related important necessary required needed available ready fine clear unclear obvious interesting strange odd weird funny surprising curious happy sorry worried afraid glad
able unable due according based regarding concerning except besides plus minus times equals sum total altogether per versus against twice thrice first-row
wich wher whch wat wot whta whne u ur pls plz thx tho thru cuz gonna wanna gotta dont doesnt cant wont isnt whats thats lets im ive hows wheres theres ad
oops insist corrosion corroded scratch scratches dent dents blend blended blending manufacturer manufacturers eats eat accept acceptable accident accomplish accurate accuracy achieve active activity actual address adequate adjust adjustment admit adopt advance advantage advice advise afford agree agreement ahead aim airport alert allocate
allowance alternative ambitious analyst announce annoying another's anybody anyone anything appear appendix applicable application appreciate approach appropriate approve approval architect argue article articles asap aside aspect
assemble assembly assess assessment assign assist assistant associate attempt attention audit author authority available avoid aware away awesome awful bad badly bank base basic basically basis batch beat beautiful beef begin
beginning behave behaviour behavior belief believe belong benefit beside bet block blow board body bold book bother bound box brief briefly broad broken browser brother build building builds built bump bunch business
busy button bye calendar camera campaign candidate capable capture careful carefully category catch caught centimetre ceremony certification certified certify chain chair challenge chance character charge chase chat cheer chief
choose chose chosen circle circumstance claim clarify clarification clever click climb clock cloud club coffee collect college comfortable command comment commit committee communicate community company comparison compete complain
complete completely complex complicated component components comply compromise computer concept concern conclude conclusion condition conditions conduct conference confidence confident configuration conflict confuse confused
confusing confusion connection consequence conservative considerable consistent constraint constraints construct consult contact contain content context continue continuous contract contractor contribute convenient conversation
convert convince cooperate coordinate copy corner correction corrections correctly country course court create created creates creating credit criteria criterion critic crowd cycle daily danger dangerous data database date dates
deadline deal dear death decade decide decided decides deciding decimal decision decisions define defined definitely definition delay delete deliver delivery demand demonstrate demonstration department derive derived deserve
desire desk despite destroy detailed determine determined develop developed development device diagram dictate differ differently difficult difficulty digit digits dinner direct directly director disagree disappear disaster
discover discuss discussed discussion dispute display distribute distribution disturb doable doctor document dominate door draft draw drawn dream drive driven driving dumb duration eager early earn ease easier easiest easily east
economy edit edited educational effective effectively efficiency efficient effort eliminate emergency emphasis employ empty enable encounter encourage engage engineering enjoy ensure enter entered entry environment equation
establish establishing estimated estimates evaluate evaluated evaluation event events eventually evidence exact example examples exception excess excessive excited execute executive exercise exist existing exists expectation
expected expecting experience experiment expert explained explains explanation explore export express extent external extreme extremely eye fact facts fair fairly faith fall familiar family famous fashion fast faster fastest fault
favor favour fear feature features feedback feel feels fellow fight fighting fill final finalise finalize finally finding findings finger finished firm firmly fixed fixes fixing flag fleet flight flights flip flow focus
followup following footprint forecast forever formal format former formerly fortunately frankly free freely frequent frequently friday friendly full fully fun function functions fundamental future gain game gap gaps gather
generate generated gentle genuine giant girl glance global goal goals gonna govt grab gradually graduate grateful group groups grow growing grows growth guarantee guidance guide guideline guidelines guy guys habit hall handle
handled handling handy hang happy hardly hate havent haha hazard headache heading health hear heard heart hello helpful hence hero hesitate hey hidden hide highly hint history hit hits home honest honestly hour house huge human
hundred hundreds hurry hurt hypothetical hypothetically idea ideal ideally ideas identify illustrate image imagine immediate immediately impact implement implication imply implies importance impossible impress impression
inadequate incident inclined incorrect incorrectly increment increments independent independently indicate indicates indicated indicator individual industry inform information initial initially initiative inquiry inspection
inspector install installation installed installing instance instant instruction instructions insufficient intend intended intent interest interested interface interfere internal internally internet interpret
interpretation interrupt interview introduce investigate investigation invite involve involved involving irrelevant issue issues item items iterate iteration iterations iterating joke journal jump jumped junior justify justified
keen key kick kid kill kindly knew knowing knowledge label lack laptop lastly latest latter laugh launch law lazy leader learn learned learning lecture legal lesson letter license lifetime likewise lined link linked listen
literally live lived living local location logic logical login lunch luck lucky mad mail maintain maintenance major majority manage managed management manager managers manner manual manually manufacturability map marginal market
massive master match matched matches matching math maths matrix maximise maximize meanwhile meeting memo memory mention mentioned mentions menu merely mess message messed met mind minds mine minimal minimise minimize minor missed
missing mission mistaken mistakenly mode modelled modelling modeled modeling modest modification modifications modify modifying moderate moderately monitor mood moral mostly motion motivation multiple multiply name namely names
naturally nature neat necessarily negative neglect network nice nicely nobody nominally nonetheless nonsense normal normally north notes nothing notice noticed notification nowadays objective obtain obtained obvious obviously
occasion occur occurs offer offered offers official officially onwards operate operating operation operational operator technician technicians mechanic mechanics inspector inspectors crew crews opinion opportunity opposed opposite optimal optimum optional orientation orient origin otherwise ought
ourselves outcome outcomes outline output outputs overlook overlooked overnight oversight owe own owned owner pace package page pages paid pair paragraph parameter parameters pardon partial partially participate particularly
partly partner passenger patience pause pay peer penalty perfect perfectly perform performance performed performing period permanent permission permit permitted person personal personally perspective phase phone phrase physical
physically pilot placement plan planned planning plans play player pleasant pleased pleasure plot policy polite poor popular portion pose positive possibility post potential potentially practical practically practice precise
precisely predict predicted prediction prefer preferable preferably preference preferred preliminary premise prepare prepared presence presentation preserve president pressing presumably pretend pretty prevent principal principle
prior prioritise prioritize priority private probable probably problem problems procedure proceed produce produced professional professor profile profit progress prohibited promise prompt promptly proof proper properly proportion
proportional proportionally proposal propose proposed prototype prove proven provide provided provides providing provisional public publish published punch purchase purchasing purely purpose purposes pursue push quantities
quantity quarter query quick quickly quiet quit quote quoted random rapid rapidly rarely rate rates react reaction realistic realistically reality realized reasonable reasonably reasons recall receive received recommendation
recommendations recommended recommends record recorded records recover rectangle rectangular redesign redesigned reducing redundant refer reference references referring refine refined reflect refresh refuse regard regards region
regular regularly regulation reject rejected relate related relation relationship relative relatively relax relaxed release released reliable relief relieve rely remark remind reminder removal repeat repeated reply reposition
represent representative represents request requested requesting requests require required requires research resemble reset reshape resize resized resizing resist resolve resolved resource respect respond response responsible
restart restore restrict restricted restriction resulted retain retained retry return returned returns reveal reverse reversed revert reverted review reviewed reviewer revise revised revision revisions rewrite rid ridiculous risk
risks risky road role roll room rough roughly route routine rush sake sample samples satisfied satisfying scan scenario scenarios scene schedule scheme school scope score screen script search searching season seat secondly section
sections secure seeing seek seeking seeks segment select selected selection sell senior sense sensible sensitive sensitivity separate separated separation september sequence series serious seriously serve service session sessions
settle settled settings seven severe severely shall shape shaped shave shaved shaving ship shipped shoot shot shots shouldnt shout shrink shrunk shut sick sign signal signed significant significantly silly similarly simplified
simplify simply simulate simulated simulation simulations simultaneous simultaneously sir site situation situations skip skipped slight slightly slow slowly smart social software sole solely solution solutions somebody somehow
someone something somewhat soon sooner sort sorted sorts sound sounds south span speaking specialist specific specifically specified specify speed spell spending spoke spoken staff stage stages standpoint starting startup
statement statements station status steadily steady stick still story straightforward strange strategy stream street stretch strict strictly strike string strongly structural structurally struggle stuck study studying
stupid style subject submit submitted subsequent subsequently substantial substantially succeed success successful successfully sudden suddenly sufficient sufficiently suggested suggestion suggestions suggests suit suitable suits
summer supplier suppliers supplies supply support supported supports supposed supposedly surely surface surprise surprised surrounding survey survive survives survived suspect symmetrical symmetry system systems tackle talked
talking target targets taught teach team teams technical technically technique technology telling temporarily temporary tend tends term terms terrible territory testing text theoretical theoretically theirs themselves therefore
thereby thesis thirty thorough thoroughly thoughts thousand thousands threshold threw throughout throw thumb tick tidy tight tighten tightened tighter tightly till timeline tiny tip tired title tolerance tolerances 
topic topics totally touch tour toward town track trade tradeoff trade-off traffic train training transition translate travel trend trial trials trick tricky trigger trim trimmed trimming trip trouble true truly trust truth turn
turned turning turns tweak tweaked tweaking tweaks twenty typed typing typo typos ugly ultimately uncertain uncertainty underlying understand understanding understood undertake unexpected unfortunate unfortunately unhappy uniform
unique unlikely unnecessary unreal unsure unusual upcoming update updating urgent useful useless user users utilisation utilization utilise utilize utterly valid validate validated validation validity valuable vary varied varying
varies vast vendor vendors verified verifying verification via viable video vision visit visual vital voice volume vote wait waiting walk wall want warn warning warrant waste watch wave wed weekend weekly welcome west whatever
whenever whereas wherever whichever whoever whole wholly wide wild willing win window winter wise wish wondering wonderful worry worrying worth worthwhile wow wrap writing written wrote yesterday yet yours yourself youre youve
zero zone zones
inch inches foot feet millimetre millimetres millimeter millimeters mm cm m in ft mil mils n kn mn lb lbs lbf pound pounds kip kips newton newtons psi ksi msi pa kpa mpa gpa kg g degree degrees deg percent
e e1 e2 e3 ex ey g g12 g13 g23 f nu nu12 xt xc yt yc s d w t p k x y z vs etc eg ie
""".split())
_TREATED = frozenset("plated plating rolled rolling bras high-strength low-strength high-tensile 3d-printed".split())  # made of plain words, and of a material
# Another strength asked for with no value: "a low strength fitting", whatever the part is called, "a fitting of lower strength", "the fitting has a lower strength now". A word after it that
# goes on about the strength itself ("the lower strength in bearing", "a low strength margin") says nothing of a part, and one with its value ("a lower strength of 300 MPa") is the plan's to
# read. What this misses is seen in the line under each answer, which names every strength used: so it stays short.
_LESS_OR_MORE = r"(?:high(?:er)?|low(?:er)?|ultra|less(?:er)?|more|greater|reduced)"
_ON_THE_STRENGTH = r"(?:of|in|for|than|and|or|to|at|on|as|by|from|with|if|now|also|still|is|are|was|be|do|does|will|would|could|can|may|has|have|that|which|needed|enough|helps?|holds?|gives?|matters?|counts?|governs?|values?|limits?|margins?|ratios?|loads?)"
_OF_THAT_STRENGTH = rf"\b{_LESS_OR_MORE}[\s-]+(?:strength|tensile)\s+(?!{_ON_THE_STRENGTH}\b)(?=[a-z])"
_WITH_THAT_STRENGTH = (rf"\b(?:(?:an?|another|some|new|the|our)\s+(?:[\w-]+\s+){{1,3}}?(?:of|with)|(?:has|have|gets?)(?![^.;!,]*\?))\s+(?:(?:an?|much|now|even|the)\s+)*{_LESS_OR_MORE}\s+"
                       r"(?:(?:tension|tensile|bearing|shear|yield|ultimate)\s+)?strengths?\b(?![^.;!?]*\d\s*(?:[kKMG]?Pa|psi|[kM]si|%|percent))")
_MADE = re.compile(rf"{_OF_THAT_STRENGTH}|{_WITH_THAT_STRENGTH}|\bmade\s+(?:out\s+)?(?:of|from|in|with)\b|\bwhat\b[^.;!?]*\bmade\s+of\b", re.I)  # says that a material follows, whatever the words are
_PLAIN_PHRASES = re.compile(r"\b(?:data\s*sheets?|(?:the|its|their|our)?\s*(?:same|present|current|existing)\s+materials?(?!\s+as\s+(?:the|our|that|those)\b)|materials?\s+(?:as\s+(?:before|they\s+are|it\s+is|is)|stays?|unchanged|the\s+same)|free\s+body|new\s+(?=(?:\d\S*\s+(?:mm\s+|in\s+)?)?(?:holes?|loads?|bolts?|fasteners?|rows?|pitch|spacing|width|length|thickness|size|diameter|layout|values?|number|force|distance))"
                            r"|how\s+(?:strong|hard)\b|strong\s+enough\b|plastic\s+(?:strain|zone|limit)|(?:better|best|good|original|previous|usual|common|wrong|right)\b(?!\s+(?:middle|outer|inner|\d\S*\s+(?:mm|in)|)\s*(?:plates?|straps?|sheets?|members?|bolts?|fasteners?|materials?|ones?)\b)|right\s+(?=plate|sheet|strap|member|bolt)"
                            r"|(?:another|different|new|other)\s+(?=(?:\d\S*|one|two|three|four|five|six)\b(?!\s+(?:plates?|straps?|sheets?)))|another\s+(?=(?:bolts?|fasteners?|rows?|holes?|columns?|case|loads?|time|look)\b)|different\s+(?=(?:holes?|loads?|rows?|pitch\w*|spacings?|widths?|lengths?|thickness\w*|sizes?|diameters?|layouts?|values?|numbers?|forces?|distances?|cases?)\b)"
                            r"|other\s+(?=(?:plates?|straps?|sheets?|members?|sides?|ones?|ends?|rows?|bolts?|fasteners?|holes?|way|face|half|values?|words|sizes?|dimensions?|things?|inputs?|loads?|parts?)\b)|the\s+other\b|anything\s+else|everything\s+else|(?:in|from)\s+turn"
                            r"|(?:joint|splice|it|this|that|which|what)(?:\s+(?:is|be|get|gets|becomes?))?\s+(?:any\s+)?(?:stronger|weaker)(?=[^.;!]*\?)|(?:how|what)\b[^.;!?]*\bstronger(?=[^.;!]*\?)|(?:the|any)\s+(?:stronger|weaker)\s+(?:one|joint|of)\b)", re.I)  # "what would make it stronger?"
# A cut in a plate, a taper, an offset, or a spacer beside it with a size of its own. "The slotted plate", "replace it with a spacer" and "the notched one" may be another plate, and are none of these.
_A_SHAPE = re.compile(r"\b(?:slots?|notch(?:es)?|grooves?)\b(?!\s+(?:plates?|straps?|sheets?|members?|ones?|materials?|metals?|alloys?|stock)\b)|\btapers?\s+(?=(?:to|from|down)\b)|\boffset\s+(?=by\b)"
                      r"|(?<=,\swith\sa\s)spacer(?:\s+plate)?(?=\s+\d[\d.]*\s*(?:mm|cm|in)\s+(?:wide|long|thick)\b)", re.I)
# Bolts laid out, and the bolt or the row nearest something. "Hand laid", "laid up" and "the nearest we have" may be another material.
_LAID_OUT = re.compile(r"\blaid\s+out\b|(?<!hand\s)(?<!hand-)(?<!wet\s)\blay(?:s|ing)?\b(?![\s-]*up\b)|\b(?:bolts?|fasteners?|rows?|columns?|holes?|ones?)\s+nearest\b(?!\s+(?:we|i|you|they)\b)"
                       r"|\bnearest\s+(?:to\s+)?(?:(?:the|its|each|that)\s+)?(?:(?:free|loaded|outer|inner|end|edge|middle|first|last)\s+)?(?:bolts?|fasteners?|rows?|columns?|holes?|edges?|ends?|sides?|load|middle|cent(?:re|er))\b", re.I)
_UNIT = r"(?:mm|cm|m|in(?!\s+(?:the|both|all|place|our|each|every|a|\d)\b)|inch(?:es)?|ft|feet|mils?|k?N|MN|newtons?|lbf?s?|pounds?|kips?|kg|[kKMG]?Pa|psi|[kM]si|%|percent|°\s?[CF]?|degrees?|deg|times|cycles|\"|″)(?:\s*(?:/|per)\s*\w+)*"
_SIZED = re.compile(rf"(?<![\w.-])(?!300M\b)(?!\d{{4}}\s+in\b)[+-]?(?:\d[\d,]*(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?(?:\s*/\s*\d+)?(?:\s*-\s*(?=mm|in))?\s*{_UNIT}(?![\w])|(?<![\w.-])\d{{1,2}}(?:\.\d+)?\s?D\b(?!-)|\bM\s?\d{{1,2}}(?:\s*x\s*[\d.]+)?\b(?!\d)", re.I)  # "4 mm", "200 N/mm", "3/8 in", "M10"
_SAME_UNIT = re.compile(r"(?:(?<=\bat )|(?<=\bfor )|(?<=\bunder )|(?<=\bbetween ))(?:\d+(?:\.\d+)?\s*,\s*)*\d+(?:\.\d+)?\s*,?\s*(?:and|or|to)\s+(?=\d[\d.]*\s*(?:k?N|MN|lbf?s?|pounds?|kips?)\b)", re.I)  # "for 200 and 300 N/mm"
_PLAIN_NUMBER = re.compile(r"[+-]?(?:\d{1,2}(?:\.\d+)?|\d{1,3}\.\d+|\.\d+|\d{1,3}(?:,\d{3})+)(?:/\d{1,3})*(?:x|d|st|nd|rd|th)?", re.I)
_CLASS = re.compile(r"(?:4\.6|4\.8|5\.6|5\.8|6\.8|8\.8|9\.8|10\.9|12\.9)")  # a bolt's class: a strength of its own
_OF_AN_AMOUNT = re.compile(r"\b(?:loads?|forces?|modul\w+|stiffness|strengths?|strains?|carr\w+|takes?|pull\w*|cycles?|stress\w*|tension|bearing|shear|cured?|curing|heated|cooled|service|temperatures?|pitch|spacing|width|length|thick\w*|diameter|distance|factor)"
                           r"(?:\s+(?:is|are|was|were|be|to|of|at|by|from|up|down|now|on|it|the|joint|about|only|or|and|between|allowable|allowed|n|x|y)|\s*[,=:]|\s+[\d.,]+(?:\s*[A-Za-z]+/?[A-Za-z]*)?(?=\s*(?:,|or\b|and\b|to\b)))*\s*$", re.I)  # "the load to", "loads of 200, 400 or"
# A message that is a load, where it comes in and a plain question, and nothing else: "And 25 kN from the lug too. Does it hold?" The part is no plain word, since anywhere else it may stand for
# another material: "a low strength lug", "the outer plates the same as the lug".
_PART_WORDS = r"(?:lugs?|clevis|flanges?|brackets?|ribs?|spars?|stringers?|frames?)"
_A_PART_OF_IT = re.compile(rf"{_PART_WORDS}(?:['’]s?)?", re.I)  # a plate called by what it is a part of, and nothing said of its material
_A_LOAD_AT = re.compile(r"\s*(?:(?:and|now|also|plus|then|with|another|it\s+(?:now\s+)?(?:sees|carries|takes)|(?:the|our)\s+load\s+is(?:\s+now)?)\s+)*\d[\d,]*(?:\.\d+)?\s*(?:k?N|MN|lbf?|lbs|kips?)(?:\s*/\s*(?:mm|m|in))?"
                        rf"\s+(?:from|at|on|with)\s+(?:an?|the)\s+{_PART_WORDS}(?:\s+(?:too|now|also|as\s+well))?\s*[.!]?"
                        r"(?:\s*(?:(?:does|do|will|would|is|it|the|joint|still|now|hold|ok|okay|safe|what|which|load|at|fails?|first|how|much|carry|take|survive|break|margin)\b[\s,]*)+\?)?\s*", re.I)
_SENTENCE = re.compile(r"[.?!](?=\s|$)|;")
# A material's code whose pieces are each plain when read apart: "A 36", "D 2", "M50", "17 4", "18/8", "Ti". Read only where the vocabulary says so (`codes`), and never where a unit makes
# the number a size, where the plan uses the number as a value, or where it counts something ("a 2 step joint").
_COUNTED = r"(?!\s*-?\s*(?:%|:|=|±|(?:steps?|stepped|ply|plies|layers?|laps?|parts?|points?|percent|degrees?|deg|times|fold|sided|way|kinds|joints?|cases|minutes?|hours?|days?)\b|(?:to|in|by|on|x)\s+\d))"
_LETTER_CODE = re.compile(rf"(?<![\w.'’=-])(?!(?-i:a)\s+\d[\d.]*\s+(?:and|or|to)\s+\d)[a-hj-mo-w][\s‐‑–]+([1-9]\d{{0,2}})(?![\w=/]|[.,]\d){_COUNTED}", re.I)
_M_CODE = re.compile(r"(?<![\w.-])M\s?(\d{1,2})\b(?!\s*(?:x|bolts?|fasteners?|screws?|pins?|studs?)\b)")
_PAIR_CODE = re.compile(rf"(?<![\w.,/=±+-])(?<!\d\s)(?:(\d{{1,2}})[\s‐‑]+(\d{{1,2}})|([1-9]\d?)/([1-9]\d?)(?!\s+of\b))(?![\w/=]|[.,]\d|\s*[-+/x*]?\s*\d){_COUNTED}", re.I)
_TI = re.compile(r"(?<![\w.'’=(/-])Ti\b(?!\s*(?:[=/)]|(?:is|of|at|and|or|to)\s+(?:\d|to\b)|\d[\d.]*\s*(?:mm|in)\b))", re.I)
_HAS_ITS_UNIT = re.compile(rf"\d\s*{_UNIT}(?:\s+(?:thick|thickness|long|length|wide|width|deep|now|each|instead|too))*\s*,?\s*$", re.I)  # "3 mm thick, 4130": the amount is told, and what follows is no part of it
_MEASURED = re.compile(r"\s*(?:wide|long|thick|deep|more|less|higher|lower|cycles|times|percent|on\s+each)\b", re.I)
# A bare number that is the value held now, told as what it was. Right after the new value: "250 N/mm, not 200", "(was 200)", "up from 200".
_AN = r"(?:(?:the|its|our|about|at|only|just)\s+)*"
_OLD_AFTER_NEW = re.compile(rf"\s*[.,;:(–—-]*\s*(?:(?:up|down|raised|increased|reduced|lowered|changed|and|but|it|now|this|that)\s+)*(?:from|not|rather\s+than|instead\s+of|in\s+place\s+of|was|ha[sd]\s+been|used\s+to\s+be|previously|originally|formerly|earlier|before|old)\b[,:(]?\s*{_AN}$", re.I)
# In a clause that names the very thing changed: "the load was 200", "raise the load from 200".
_IT_WAS = re.compile(rf"\b(?:from|not|than|instead\s+of|in\s+place\s+of|was|were|ha[sd]\s+been|used\s+to\s+be|previously|originally|formerly|earlier|before)\b[,:(]?\s*{_AN}$", re.I)
_WAS_IT = re.compile(r"\s*(?:(?:before|earlier|previously|until\s+now)\s*(?:$|[.,;:!?)])|(?:is|was)\s+(?:(?:the|our|an?)\s+)?(?:wrong|too\s+(?:low|high|small|large|much|little|short|long)|old\s+(?:one|value|load|number|figure)|before|mistake|error|what\s+(?:we|it|I)\s+(?:had|was|gave|said))\b)", re.I)
_CLAUSE = re.compile(r"[.,;!?(](?!\d)|\b(?:and|but|so|with|while|then|now|for|if|on\s+to)\b", re.I)
_STUFF = r"(?:plates?|sheets?|straps?|adherends?|laminates?|parts?|members?|metals?|alloys?|materials?|grades?|steels?|alumini?um|titanium|brass|adhesives?|glues?|doublers?|skins?|pl(?:y|ies)|bolts?|fasteners?|pieces?|coupons?|stock|bars?)"
_MADE_OF = re.compile(r"\b(?:ma[dk]e|making|build|built|cut|machin\w+|mill\w+|form(?:ed)?|roll\w*|bent|saw\w*|stamp\w*|shear\w*|suppose|imagine|wish|should|though)\b", re.I)
_CALLED = {"load": "line load|loads?|pull|force|tension", "length": "length|overlap|lap", "thickness": r"thickness|thick|gauge|bond\s*line", "modulus": "modulus|stiffness"}  # what a message calls it, by the last word of its key
_TO_NUMBER = re.compile(r"\s*(?:to|→|->)\s*(?:about\s+)?(\d[\d,]*(?:\.\d+)?|\.\d+)", re.I)
_ENDS_THERE = re.compile(r"\s*(?:$|[.,;:!?)]|(?:to|and|but|or|as|so|now|then|before|earlier|previously|today|until|it|is|was|up|down)\b|→|->)", re.I)
_OF_A_QUANTITY = re.compile(r"(?:\b(?:loads?|forces?|modulus|moduli|thickness(?:es)?|lengths?|overlaps?|temperatures?|widths?|stiffness|places?|positions?|distances?|stations?|at|steps?|cases?|joints?|options?|figures?|fig|tables?|pages?|parts?|ratio)\s*(?:of|is|are)?|[=(\[/])\s*$", re.I)
_FOR_IT = re.compile(r"\s*,?\s*(?:for|on|in)\s+(?:the\s+|our\s+|both\s+|all\s+)*", re.I)
_TOKEN = re.compile(r"\w(?:[\w.'’/-]*\w)?")
_THOUSANDS = re.compile(r"(?<![\w.,/-])\d{1,3}(?:,\d{3})+(?:\.\d+)?(?![\w/-]|[.,]\d)")
_WAS = re.compile(r"(?<!why )(?<!Why )\b(?:instead\s+of|in\s+place\s+of|rather\s+than|no\s+longer|not|isn['’]t|aren['’]t|replac\w+|swap\w*|exchang\w+)\s+(?:in\s+)?(?:an?\s+|the\s+|our\s+|of\s+|made\s+)*$", re.I)  # the one there was
_DENIED = re.compile(r"\b(?:instead|in\s+place|rather|no\s+longer|not|isn|aren)", re.I)
_FROM = re.compile(r"\bfrom\s+(?:an?\s+|the\s+)?$", re.I)
_SWAPPED = re.compile(r"\b(?:swap|exchang|replac|substitut)\w*\s+(?:out\s+)?(?:the|our|both|each|that|all)?\s*(?=\w)", re.I)
_WHICH = re.compile(r"\b(?:the|our|its|both|these|those|this|that|same)\s+$", re.I)
_TAKES = re.compile(r"\b(?:use|try|take|want|need|go\s+for|switch\w*\s+to|chang\w+\s+to|new|other)\s+(?:the\s+|our\s+)?$|\binstead\b", re.I)
# the parts a joint's plates and bolts are called by, in the order a word is read
_PARTS = ((re.compile(r"\b(?:bolts?|fasteners?|screws?|pins?|rivets?)\b", re.I), ("bolt",)),
          (re.compile(r"\b(?:outer|outside|side|cover|splice|patch|doubler|strap|cheek)\s+(?:plates?|sheets?|members?|bars?)|\b(?:straps?|cheeks?|covers?|patch(?:es)?|doublers?|outer|outside|splices)\b", re.I), ("outer",)),
          (re.compile(r"\b(?:middle|inner|inside|cent(?:re|er)|main|central)\s+(?:plates?|sheets?|members?|bars?|ones?)\b|\bplates?\s+in\s+the\s+middle\b|\b(?:skin|middle|inner)\b", re.I), ("inner",)),
          (re.compile(r"\b(?:plates?|sheets?|members?|bars?)\b", re.I), ("inner", "outer")))


Rows = tuple[tuple[re.Pattern[str], tuple[str, ...]], ...]

ONE = "one"  # said of one of several parts, which the words do not tell apart: "the upper plate" of a joint whose plates have no names


@dataclass(frozen=True)
class Vocabulary:
    """How the parts of one kind of joint are called, in the order a word is read; the words that are plain there and not elsewhere; the phrases that are;
    the kinds of a part, which are plain where they say which part is meant ("the film") and another material where they do not ("a film"); and
    what a part is called that is swapped for one the sentence does not name; and the parts that never share a material with the others, as an adhesive
    does not with the plates beside it."""

    parts: Rows
    plain: frozenset[str] = frozenset()
    phrases: tuple[re.Pattern[str], ...] = ()
    kinds: re.Pattern[str] | None = None
    swapped: tuple[tuple[re.Pattern[str], tuple[str, ...], str], ...] = ()
    apart: frozenset[str] = frozenset()
    codes: bool = False  # a code whose pieces are plain words and small numbers is read as a material's ("A 36", "17 4")

    @property
    def sure(self) -> Rows:
        """The words that say one part alone."""
        return tuple(row for row in self.parts if len(row[1]) == 1 and ONE not in row[1])


BOLTED = Vocabulary(_PARTS, phrases=(_A_SHAPE, _LAID_OUT), swapped=tuple((pattern, parts, "new plate") for pattern, parts in _PARTS[1:]))


_ASKED = re.compile(r"\bgiven for the material (?:it|they) had\b")
_IT = r"(?:(?:it|they|that|those)(?:'s| is| are|'re) )?"
_KEPT = re.compile(rf"(?:(?:yes|ok|okay)\W+)?(?:{_IT}(?:all )?(?:still )?(?:the )?same (?:as before|(?:values|numbers|strengths|ones)(?: as before)?)|(?:they|those|these|it|the (?:values|strengths)) (?:all )?(?:stay|stays|remain|remains)(?: (?:the same|unchanged|as (?:they|it) (?:are|is|were|was)))?|(?:they|those|these) are (?:still )?(?:fine|good|ok|okay|valid)|(?:as|like) before|use the (?:same|old) (?:ones|values|strengths))(?:\W+(?:thanks|thank you|please))?|yes(?:\W+(?:it is|they are))?|(?:yes\W+)?(?:{_IT}(?:all )?(?:still )?(?:right|correct|the same|same|unchanged|hold)|(?:they|it) (?:still )?holds?|(?:leave|keep) (?:it|them|the strengths?)(?: as (?:it|they) (?:was|is|were|are))?|no change)")
_GONE = re.compile(rf"no|not|nope|no\W+(?:it|they) (?:is not|isn't|are not|aren't|do not|don't)|(?:no\W+)?(?:{_IT}(?:not (?:still )?(?:right|known|correct)|no longer (?:known|right|correct)|unknown)(?: any ?more)?|(?:i )?(?:do not|don't) (?:know|have)(?: it| them)?|(?:drop|skip) (?:it|them)|leave (?:it|them) out)")


@dataclass(frozen=True)
class Doubt:
    """Why a plan waits for a material's values, the question that asks for them, and whether it is asked at once: not where the sentence speaks of
    a strength, which the model may have missed."""

    reason: str
    question: str
    at_once: bool


def _listed(words: list[str]) -> str:
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} and {words[-1]}"


def _many(left: Left) -> bool:
    return len({(part, words) for part, words, _, _ in left}) > 1  # two parts called alike that held the same are said once


def _by_part(left: Left) -> str:
    parts: dict[str, list[str]] = {}
    for part, words in dict.fromkeys((part, words) for part, words, _, _ in left):
        parts.setdefault(part, []).append(words)
    return _listed([f"{part}'{'' if part.endswith('s') else 's'} {_listed(words)}" for part, words in parts.items()])


_OF_A_MATERIAL = re.compile(r"(?:strength|modulus|strain|expansion|stiffness|concentration|energy|\.[EFG]\d+[tc]?|\.nu\d+)$")


def _written(answer: str, entries: list[dict[str, Any]]) -> bool:
    numbers = {float(number.replace(",", "")) for number in re.findall(r"(?<![\w.-])\d[\d,]*(?:\.\d+)?(?![\w]*-)", answer)}
    return any(isinstance(entry["value"], (int, float)) and entry["value"] in numbers and _OF_A_MATERIAL.search(entry["path"]) for entry in entries)


def of_a_material(path: str) -> bool:
    return _OF_A_MATERIAL.search(path) is not None


def answered(entries: list[dict[str, Any]]) -> str | None:
    """The answer to the question for a material's values: "kept", "gone", "given" where the plan states (`entries`) a value of a material that it writes, or
    "unread", as "it is 5052-H32" is; None where none was asked."""
    if not (answer := answer_text(told(_ASKED))):
        return None
    return "kept" if _KEPT.fullmatch(answer) else "gone" if _GONE.fullmatch(answer) else "given" if _written(answer, entries) else "unread"


def in_doubt(left: Left, sentence: str, entries: list[dict[str, Any]], words: str | None = None) -> Doubt | None:
    """The question for the values another material needs anew; None where nothing was left behind or the engineer has answered it. `words` are the
    sentence's own that may name it, where the plan does not say it."""
    if not left or answered(entries) in ("kept", "gone", "given"):
        return None
    many, said = _many(left), _by_part(left)
    return Doubt(f"{said} {'were' if many else 'was'} given for the material before: state the new {'ones' if many else 'one'} where the sentence writes {'them' if many else 'it'}",
                 f"{f'You wrote “{words}”, which may mean another material. ' if words else ''}{said[0].upper()}{said[1:]} {'were' if many else 'was'} given for the material it had. What {'are they' if many else 'is it'} now? Answer \"the same\" if {'they still hold' if many else 'it still holds'}, "
                 f"or \"not known\" to leave {'them' if many else 'it'} out.", not re.search(r"\bstrength|\bstrong|\bmodul", sentence, re.I))


# What an answer for a material's values says of the joint's width or its load when it holds no length and no force: "but the joint is narrower", "at half the load", "on each strip".
_OF_THE_JOINT = re.compile(r"\b(?:loads?|loaded|loading|forces?|widths?|wide|wider|narrow\w*|slim\w*|half(?!-hard)|halv\w+|twice|doubl(?:e[ds]?|ing)|strips?|bays?|(?:joint|lap|splice)\s+(?:is|are|was|will|should|gets?|has|now|carries|takes))\b"
                           r"|\b(?:but|except|though|however)\b(?![^.;,]*#)|(?<!/)\b(?:mm|millimet\w+|cm|centimet\w+|inch(?:es)?|(?-i:k?N)|(?:kilo)?newtons?|lbf?s?|pounds?|kips?)\b(?!\s*(?:/|per)\s*(?:mm|cm|m|in|#))"
                           r"|^[^#]*\b(?:on|per|over)\s+(?:(?:each|every|one|an?)\s+)?(?:straps?|bolts?|rows?|side)\b[^#]*$", re.I)


def _of_the_joint(answer: str) -> bool:
    """Whether an answer for a material's values says something of the joint's width or its load too: a length, a force, or a word of them."""
    left, at = "", 0
    for number in written_in(answer):
        in_tension = number.quantity == "length" and re.match(r"\s+(?:tension|tensile|bearing|shear)\b", answer[number.stop:], re.I)  # "400 in tension" is no length, and "4 kN shear" is a load
        if number.quantity in ("length", "force", "line", "diameters") and not in_tension:
            return True
        left, at = f"{left}{answer[at:number.start]}#", number.stop
    return _OF_THE_JOINT.search(re.sub(r"\bper\s+sq\w*\.?\s+\w+", "/#", left + answer[at:])) is not None  # "pounds per square inch" is no length


def without_answer(sentence: str) -> str:
    """The sentence without the engineer's answers to the question for a material's values ("The same.", "Titanium: 450 MPa in tension"), each place in it as it was: whatever its words, such
    an answer says nothing of the joint's width and its load, and the sentence is read for these as if it were not there. One that says something of them is left in (`_of_the_joint`)."""
    out, stop = sentence, len(sentence)
    for question, answer in reversed(told_all()):
        said = answer.strip()
        if not said or not sentence[:stop].rstrip().endswith(said):
            break
        start = len(sentence[:stop].rstrip()) - len(said)
        if _ASKED.search(question) and not _of_the_joint(said):
            out = out[:start] + " " * (stop - start) + out[stop:]
        stop = start
    return out.rstrip()


def answered_parts() -> str:
    """The engineer's answer to the question for a material's values, for the parts it names."""
    return told(_ASKED)


def kept(left: Left, told: bool = False) -> list[dict[str, Any]]:
    """The old values stated again, where the engineer, asked, has said that they still hold, or has `told` it unasked."""
    return [{"path": path, "value": value, "unit": None} for _, _, path, value in left] if told or answered([]) == "kept" else []


def said(left: Left, told: bool = False) -> str:
    """What the step's line says of the values of the material before."""
    return "" if not left else f". You said that {_by_part(left)} still {'hold' if _many(left) else 'holds'}" if told or answered([]) == "kept" else f". Not used, as given for the material before: {_by_part(left)}"


@dataclass(frozen=True)
class Named:
    """A material a sentence names: its words, the parts it is said of (none where no part is near), and whether the words only say which part is
    meant ("the steel plates"), which is no change where what that part is made of is not known."""

    name: str
    parts: tuple[str, ...]
    which: bool
    lost: bool = False  # what the parts are no longer


_JOINS = r"(?:,|&|\band\b|\bor\b|\bplus\b|\bas\s+well\s+as\b)"
_JOINED = re.compile(rf"\s*(?:{_JOINS}\s*)+(?:(?:the|our|its|both|all|also|a|an)\s+)*", re.I)


def _with_those_joined(sentence: str, start: int, stop: int, parts: tuple[str, ...], of: Vocabulary) -> tuple[str, ...]:
    """The parts of the words at `start` to `stop`, and of those joined to them on either side: "the middle and the outer plates" are both, and
    so are two that are each one of the plates."""
    found, rows = list(parts), tuple(row for row in of.parts if not of.apart & set(row[1]))
    if of.apart & set(parts):
        return parts
    while (joined := _JOINED.match(sentence, stop)) and (more := [(match.end(), one) for pattern, one in rows if (match := pattern.match(sentence, joined.end()))]):
        stop, one = max(more)
        found += one
    while joined := next((match for match in _JOINED.finditer(sentence, max(0, start - REACH), start) if match.end() == start), None):
        more = [(-match.start(), one) for pattern, one in rows for match in pattern.finditer(sentence, max(0, joined.start() - REACH), joined.start()) if match.end() == joined.start()]
        if not more:
            break
        start, one = -max(more)[0], max(more)[1]
        found += one
    if ONE in found and len(found) > 1:
        found = [part for _, one in rows if len(one) > 1 for part in one]
    return tuple(dict.fromkeys(found))


_NAME_ENDS = re.compile(r"[.?!](?=\s|$)|[;,]|\b(?:and|with|for|as)\b")
_RIGHT_AFTER = 12  # characters: a part's word this near after a name is its own


def _parts_near(sentence: str, start: int, stop: int, of: Vocabulary) -> tuple[tuple[str, ...], bool]:
    """The parts a name at `start` to `stop` is said of, and whether the part's own word comes right after it ("steel bolts")."""
    joined = lambda at, match, parts: _with_those_joined(sentence, at + match.start(), at + match.end(), parts, of)  # noqa: E731
    after = sentence[stop:next_start(_NAME_ENDS, sentence, stop)]
    right_after = any((match := pattern.search(after[:REACH // 2])) and match.start() <= _RIGHT_AFTER for pattern, _ in of.parts)
    found = [((match.start(), -match.end()), match, parts) for pattern, parts in of.parts if (match := pattern.search(after))] if right_after else []
    first = min((place for place, _, _ in found), default=(len(after), 0))
    begins = last_end(_SENTENCE, sentence, start)
    before = sentence[begins:start]
    if (its := _FOR_IT.match(sentence, stop)) and (found_there := [(match.end() - match.start(), joined(0, match, one)) for pattern, one in of.parts if (match := pattern.match(sentence, its.end()))]):
        return max(found_there)[1], False  # "use Delrin for the outer plates"
    if first[0] <= _RIGHT_AFTER and found:
        parts = min(joined(stop, match, parts) for place, match, parts in found if place == first)
        piece = re.split(r",|\band\b", before)[-1]
        own = [joined(start - len(piece), match, one) for pattern, one in of.sure if set(one) < set(parts) for match in pattern.finditer(piece)] if len(parts) > 1 or ONE in parts else []
        return (own[-1], False) if own else (parts, True)  # "the middle plate is a brass sheet now"
    nearest = [((-at[1], at[0] - at[1]), at, parts) for pattern, parts in of.parts if (at := last_span(pattern, sentence, begins, start))]
    if nearest:
        first = min(place for place, _, _ in nearest)
        return min(_with_those_joined(sentence, *at, parts, of) for place, at, parts in nearest if place == first), False
    ends = next_start(_SENTENCE, sentence, stop)
    clause = sentence[stop:ends]
    ahead = [((match.start(), -match.end()), match, parts) for pattern, parts in of.parts if said_between(pattern, sentence, stop, ends) and (match := pattern.search(clause))]
    if ahead:
        first = min(place for place, _, _ in ahead)
        return min(joined(stop, match, parts) for place, match, parts in ahead if place == first), False
    return (), False


@lru_cache(maxsize=4096)
def _plain(token: str, extra: frozenset[str] = frozenset()) -> bool:
    """Whether a word is one of the plain ones, whole or in each of its parts ("half-joint"), or a slip of the keys in a longer one."""
    word = token.lower().replace("’", "'")
    plain = _PLAIN | extra if extra else _PLAIN
    if word in _TREATED:
        return False
    if word in plain or word.removesuffix("'s") in plain or word.removesuffix("'") in plain:
        return True
    if len(word) > 5 and word.endswith("ly") and not word.startswith("poly") and not word.endswith("oly"):
        return True
    if any(len(stem) > 2 and stem in plain for end in ("s", "es", "ed", "ing") if word.endswith(end) for cut in (word[:-len(end)],)
           for stem in (cut, cut + "e", cut[:-1] if cut[-2:-1] == cut[-1:] else "")):
        return True
    parts = [part for part in re.split(r"[-/]", word) if part]
    if len(parts) > 1:
        return all(part in plain or _PLAIN_NUMBER.fullmatch(part) for part in parts) and not any(character.isdigit() for character in word) or "/" in word and all(part in plain for part in parts)
    if len(word) < 3 or not word.isalpha():
        return False
    turned = {word[:n] + word[n + 1] + word[n] + word[n + 2:] for n in range(len(word) - 1)}  # "teh", "thikcness"
    return any(each in plain for each in turned) or len(word) >= 5 and any(_one_letter_off(word, each) for each in plain if len(each) >= 6)


def _one_letter_off(word: str, right: str) -> bool:
    """Whether a word lacks one letter of the right one, or has one too many."""
    short, long = sorted((word, right), key=len)
    return len(long) == len(short) + 1 and any(long[:n] + long[n + 1:] == short for n in range(len(long)))


def _numbers(table: Any, path: tuple[Any, ...] = ()) -> dict[tuple[Any, ...], float]:
    """Every number of a joint's table by its place."""
    if isinstance(table, bool) or not isinstance(table, (dict, list, int, float)):
        return {}
    if isinstance(table, (int, float)):
        return {path: float(table)}
    return {place: number for key, value in (table.items() if isinstance(table, dict) else enumerate(table)) for place, number in _numbers(value, (*path, key)).items()}


def _told_as_old(sentence: str, start: int, stop: int, new_ones: set[float], called: str) -> bool:
    """Whether a number is told as the value of before: right after the new value, or in a clause that names the thing changed and no part or material the number could be of."""
    before = sentence[:start]
    amounts = list(re.finditer(rf"(?<![\w.,/-])(\d+(?:,\d{{3}})*(?:\.\d+)?|\.\d+)\s*{_UNIT}(?!\w)", before, re.I))
    since = before[amounts[-1].end():] if amounts else ""
    if amounts and float(amounts[-1][1].replace(",", "")) in new_ones and (_OLD_AFTER_NEW.fullmatch(since) or re.fullmatch(r"[\s.,;:(–—-]*", since) and _WAS_IT.match(sentence, stop)):
        return True
    clause = _CLAUSE.split(since if amounts else before)[-1]
    names = list(re.finditer(rf"\b(?:{_STUFF}\s+)?(?:{called})\b", clause, re.I))
    if not names or _MADE_OF.search(clause):
        return False
    of_it = re.sub(rf"\b(?:on|in)\s+(?:(?:the|each|both|our|a)\s+)?(?:\w+\s+)?{_STUFF}\s+(?=was\b)", "", clause[names[0].end():], flags=re.I)
    if re.search(rf"\b{_STUFF}\b", clause[:names[0].start()] + " " + of_it, re.I):
        return False
    return bool(_IT_WAS.search(clause) or _WAS_IT.match(sentence, stop))


def old_values(sentence: str, entries: list[dict[str, Any]], before: dict[str, Any], after: dict[str, Any]) -> frozenset[float]:
    """The bare numbers of a sentence that are what the change changes, as it was: "from 200 to 250 N/mm" of a load of 200. `before` and `after` are the joint without the change
    and with it, whatever kind of joint it is. Such a number is no material. It has to be the value held, for the very thing the plan changes, in the change's own unit or the
    table's, and be told as what it was wherever it stands bare: one that a new number follows ("from 7075 to 6061") only where that number is the change's own, any other one
    right after the new value or in a clause that names the thing changed ("the plates were 304" is a material, whatever the load was)."""
    was, now = _numbers(before), _numbers(after)
    pairs = [(place[-1], was[place], now[place]) for place in was if place in now and was[place] != now[place]]
    whole = [sum(number for place, number in held.items() if place[-1] == "length" and len(place) == 3) for held in (was, now)]
    pairs += [("length", *whole)] if whole[0] != whole[1] and all(whole) else []  # an overlap of several steps
    told: list[tuple[float, str]] = []
    new_ones: set[float] = set()
    for entry in entries:
        key, value = str(entry["path"]).split(".")[-1], entry["value"]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            continue
        called = _CALLED.get(key.split("_")[-1], re.escape(key.split("_")[-1]))
        for _, old, new in (pair for pair in pairs if pair[0] == key and pair[2]):
            told += [(old, called), (old * value / new, called)]
            new_ones |= {float(value), new}
    out = set()
    for match in re.finditer(r"(?<![\w.,/-])\d+(?:,\d{3})*(?:\.\d+)?(?![\w/%-]|[.,]\d)", sentence):
        number = float(match[0].replace(",", ""))
        called = "|".join(dict.fromkeys(words for old, words in told if abs(number - old) <= 1e-4 * abs(old)))
        if called and not re.match(rf"\s*{_UNIT}(?!\w)", sentence[match.end():], re.I):
            follows = _TO_NUMBER.match(sentence, match.end())
            sized = follows and (re.match(rf"\s*{_UNIT}(?!\w)", sentence[follows.end():], re.I) or re.search(rf"\b(?:{called})\b", _CLAUSE.split(sentence[:match.start()])[-1], re.I))
            is_old = bool(sized) and float(follows[1].replace(",", "")) in new_ones if follows else bool(_ENDS_THERE.match(sentence, match.end())) and _told_as_old(sentence, *match.span(), new_ones, called)
            out.add((number, is_old))
    return frozenset(number for number, is_old in out if is_old and (number, False) not in out)


def _codes(sentence: str, used: frozenset[float]) -> list[tuple[int, int]]:
    """Where a material's code stands whose pieces are each plain when read apart. A number of it that the plan uses as a value is that value, unless it is written again."""
    def value(text: str | None) -> bool:
        return text is not None and float(text) in used and len(re.findall(rf"(?<![\w.]){text}(?![\d.]*\d)", sentence)) == 1

    out = []
    for match in _LETTER_CODE.finditer(sentence):
        if not value(match[1]) and (match[0][0] in "Aa" or not ends_at(_OF_A_QUANTITY, sentence, match.start())):
            out.append(match.span())
    out += [match.span() for match in _M_CODE.finditer(sentence) if not value(match[1])]
    for match in _PAIR_CODE.finditer(sentence):
        first, second = (match[1], match[2]) if match[1] else (match[3], match[4])
        apart = match[1] is None  # "18/8": a fraction below one, or one over itself, is no code
        if not (apart and int(first) <= int(second)) and not (value(first) and value(second)) and not ends_at(_OF_A_QUANTITY, sentence, match.start()):
            out.append(match.span())
    if not re.search(r"\bt[io]\s*=", sentence, re.I):  # there it is the thickness of the inner part
        out += [match.span() for match in _TI.finditer(sentence)]
    return out


def _unplaced(sentence: str, used: frozenset[float], of: Vocabulary = BOLTED) -> list[tuple[int, int]]:
    """Where the words stand that are no plain word of a load, a size, a count or a question: each run of them together, with the numbers between.
    `used` are the numbers the plan reads as values."""
    hidden = [match.span() for pattern in (_PLAIN_PHRASES, _SIZED, _SAME_UNIT, *of.phrases) for match in pattern.finditer(sentence)]
    energies = words_of_energies(sentence)  # "GIc = 0.3 N/mm" says how a part cracks, and names no other material of it
    hidden += energies
    hidden += [match.span() for match in _THOUSANDS.finditer(sentence) if float(match[0].replace(",", "")) in used]  # "1,000" is one number where it is a value; "304,316" is two steels
    kinds = {match.start(1) for match in of.kinds.finditer(sentence)} if of.kinds else set()
    runs: list[tuple[int, int]] = []
    for match in _TOKEN.finditer(sentence):
        start, stop, token = *match.span(), match.group()
        if any(a <= start < b for a, b in hidden):
            continue
        joined = bool(runs) and re.fullmatch(r"[\s/(-]*", sentence[runs[-1][1]:start]) is not None
        if re.fullmatch(r"[\d.,/xX-]+(?:st|nd|rd|th)?", token):
            alone = _PLAIN_NUMBER.fullmatch(token) and not _CLASS.fullmatch(token)
            number = float(token.replace(",", "")) if re.fullmatch(r"\d[\d,]*(?:\.\d+)?", token) else None
            if joined and re.fullmatch(r"\d{3,4}(?:-\d+)?|\d{1,2}(?:[.-]\d+)?", token):  # "aluminium 7075", "grade 5"
                runs[-1] = (runs[-1][0], stop)
            elif not alone and number not in used and (not _OF_AN_AMOUNT.search(sentence, max(last_end(_SENTENCE, sentence, start), start - REACH), start) or of.codes and ends_at(_HAS_ITS_UNIT, sentence, start) and not _MEASURED.match(sentence, stop)):
                runs.append((start, stop))
            continue
        if start not in kinds and _plain(token, of.plain):
            continue
        if joined:
            runs[-1] = (runs[-1][0], stop)
        else:
            runs.append((start, stop))
    sized = [match.span() for match in _SIZED.finditer(sentence)] if of.codes else []
    for start, stop in _codes(sentence, used) if of.codes else ():  # one that runs on into words found already is one name with them: "17 4 PH"
        if any(a < stop <= b and start < a for a, b in sized) or any(a <= start < b for a, b in energies):  # "17 4 mm": the second is a size
            continue
        beside = [run for run in runs if run[0] < stop and start < run[1] or not sentence[min(run[1], stop):max(run[0], start)].strip(" -")]
        runs = [run for run in runs if run not in beside] + [(min(start, *(a for a, _ in beside)), max(stop, *(b for _, b in beside))) if beside else (start, stop)]
    made = [match.span() for match in _MADE.finditer(sentence)]
    for start, stop in made:  # "a lower strength lug": one name, so that a lug of that name before is not taken for it
        runs = [(start, end) if at == stop and re.match(rf"{_LESS_OR_MORE}\b", sentence[start:], re.I) else (at, end) for at, end in runs]
    return sorted([*runs, *(span for span in made if not any(start >= span[1] or start == span[0] for start, _ in runs))])


def names_one(words: str, of: Vocabulary = BOLTED) -> bool:
    """Whether words hold one that may be a material's: any that is not plain."""
    return bool(_unplaced(words, frozenset(), of))


def only_a_part(name: str, words: str) -> bool:
    """Whether a name is a word for what a plate is a part of ("ribs"), and `words`, where it stands, ask for no other strength or make."""
    return _A_PART_OF_IT.fullmatch(name) is not None and not _MADE.search(words)


_INSTEAD = re.compile(r"\binstead\b", re.I)


def takes(sentence: str, at: int) -> bool:
    """Whether the words before a place have a material taken there ("use the"), or anywhere before it one taken instead."""
    return ends_at(_TAKES, sentence, at) is not None or next_start(_INSTEAD, sentence, 0) < at


@lru_cache(maxsize=256)
def _named(sentence: str, held: tuple[object, ...], used: frozenset[float], of: Vocabulary) -> tuple[Named, ...]:
    return tuple(_names_of(sentence, held, used, of))


def named(sentence: str, held: tuple[object, ...] = (), used: frozenset[float] = frozenset(), of: Vocabulary = BOLTED) -> list[Named]:
    """Every material a sentence may name: each word of it that is not a plain one, but for the one it says something was before. A sentence that says only what
    something is no longer has that one. `held` are the names of the parts there are, whose own words only say which part is meant."""
    return list(_named(sentence, held, used, of))


def _names_of(sentence: str, held: tuple[object, ...], used: frozenset[float], of: Vocabulary) -> list[Named]:
    if _A_LOAD_AT.fullmatch(sentence):
        return []
    out, before, moved = [], [], []
    for start, stop in _unplaced(sentence, used, of):
        words = sentence[start:stop].strip()
        parts, attached = _parts_near(sentence, start, stop, of)
        which = attached and ends_at(_WHICH, sentence, start) is not None and not takes(sentence, start) and not re.search(r"\binstead\b(?!\s+of)", sentence)
        was = ends_at(_WAS, sentence, start) or ends_at(_FROM, sentence, start) and re.match(r"[^.;!?]*?\b(?:in)?to\b", sentence[stop:])
        (before if was else out).append(Named(words, parts, which))
        if was and not (was.re is _WAS and _DENIED.search(was.group())):
            moved.append(before[-1])
    if before and all(any(is_named(one.name, name) for name in held) for one in out):
        out += [Named(one.name, one.parts, False, one not in moved or None in held or not held or any(is_named(one.name, name) for name in held)) for one in before]  # "swap brass in", where nothing is of brass
    for match in _SWAPPED.finditer(sentence) if not out else ():  # "swap the middle plate for one with a bearing strength of 400 MPa"
        out += [Named(new, parts, False) for pattern, parts, new in of.swapped if pattern.match(sentence, match.end())][:1]
    return out


def stay(left: Left) -> str:
    """What the step's line says of the strengths that stay as they were."""
    return "" if not left else f". {(text := _by_part(left))[0].upper()}{text[1:]} {'stay' if _many(left) else 'stays'} as given before"


def parts_of(words: str, of: Vocabulary = BOLTED) -> set[str]:
    """The parts words speak of: "the middle plate" is that one, and "the plates" are all."""
    return set(_parts_of(words, of))


@lru_cache(maxsize=2048)
def _parts_of(words: str, of: Vocabulary) -> frozenset[str]:
    out: set[str] = set()
    for pattern, parts in of.parts:
        words, found = pattern.subn(" ", words)
        out |= set(parts) if found else set()
    return frozenset(out)


def is_named(new: str, held: object) -> bool:
    """Whether the name a part holds says that material: every word of the new one is in it."""
    plain = lambda words: set(re.findall(r"[a-z0-9]+", str(words or "").lower().replace("aluminum", "aluminium")))  # noqa: E731
    has, says = plain(held), plain(new)
    pieces = re.findall(r"[a-z]+|\d+", str(new or "").lower())
    if len(pieces) > 1 and len(pieces[0]) <= 2 and re.search(rf"(?<![a-z0-9]){r'[^a-z0-9]*'.join(pieces)}(?![0-9])", str(held or "").lower()):
        return True  # "A 36" is the "A36 steel" there is
    return bool(says) and (says <= has or bool(says & has) and says - {"alloy"} <= has)
