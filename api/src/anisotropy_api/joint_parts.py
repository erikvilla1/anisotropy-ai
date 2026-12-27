"""Which parts of a joint's problem a plan's steps give, beside the words each step quotes (ADR-0238 amendment 1).

A problem in lettered parts asks for one result in several places: the load each of two joints fails at in (a), the plot of the stress at that
load in (c), the ratio of the two in (d). One step that sets the joints side by side gives all of it, and its quote stands in one part. A plan
refused for the others is written again at twice the cost and with the same card three times, and one that stands says "not in this answer" of
what the answer holds. So a clause is given where a step of its own part draws or works it, or where one step works those joints as a whole.
It is never given where the words before it state a value no step works, which is another joint than the plan's."""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

from .planner import _span_of, only_set_out, part_starts
from .proposals import numbers_written

# What a result along a bond or of a joint is called, by what gives it.
_FAILS = r"\b(?:fail\w*|strengths?|carr(?:y|ies)|capacity|ultimate|break\w*|breaks?|weaker|stronger|el(?:astic)?\.?\s*limit)\b"
_SHEAR = r"\b(?:shear|stress\w*|strains?|peaks?|peeks?|plastic|yield\w*)\b|[τγ]"
_LOADS = r"\b(?:resultants?|forces?|loads?)\b"
_TOPICS = tuple((name, re.compile(words, re.I)) for name, words in (("fails", _FAILS), ("shear", _SHEAR), ("loads", _LOADS)))
_SIDE_BY_SIDE = re.compile(r"\b(?:ratio|compar\w+|versus|vs|together|both|each)\b", re.I)
# What asks for a drawing, and what a drawing is
_DRAWS = re.compile(r"(?:(?:re-?)?plot|draw|graph|sketch|show|indicate|label|mark)\b", re.I)
_DRAWING = re.compile(r"\b(?:plots?|graphs?|curves?|profiles?|diagrams?|envelopes?)\b", re.I)
# What no step of a hand answer in values gives by the way: another calculation, a choice, a formula or a reason is a step of its own or no step
_ITS_OWN = re.compile(r"\b(?:temperature\w*|thermal\w*|cur(?:e|ed|ing)|heat\w*|cool\w*|peel\w*|bend\w*|moments?|buckl\w*|weigh\w*|mass|heav\w*|light(?:er|est)|fatigue|cycl\w*|finite|elements?|fe[am]?|mesh\w*|solid|"
                      r"cost|optim\w*|best|recommend\w*|design|how\s+long|minimum|shortest|deriv\w*|formulas?|equations?|expressions?|explain|why|assum\w*|λ|lambda)\b", re.I)
# What says, with no number, that another joint than the plan's is meant: a part that begins "if the paste were twice as thick"
_ANOTHER = re.compile(r"\b(?:if|twice|doubled|doubling|halved?|halving|instead|thicker|thinner|longer|shorter|stiffer|softer|increas\w*|decreas\w*|reduc\w*|chang\w*|replac\w*|remov\w*|redesign\w*|another)\b", re.I)
# How a problem is to be solved, which asks nothing beside what is asked of it: "solve numerically", "analyze half of the joint by symmetry"
_HOW = re.compile(r"(?:solve|analy[sz]e|work|model|treat|consider|find)\b(?=.*\b(?:numerically|analytically|exactly|iterat\w*|by\s+hand|symmetr\w*|half|1/2|closed[\s-]form)(?!\w))", re.I | re.S)
_ANSWERED = re.compile(r"\b(?:ratio|compar\w+|plot|loads?|stress\w*|strains?|strengths?|values?|sizes?|lengths?)\b", re.I)
_PLACES = re.compile(r"\d*\.?\d+\s*[<≤]=?\s*x\s*[<≤]=?\s*\d*\.?\d+|(?<![\d.])1/2(?![\d.])", re.I)  # "0 < x < 80", "1/2 of the joint": no value of the joint's
_UNKNOWNS = re.compile(r"\bunknowns?\b", re.I)
_MODE = re.compile(r"\bmodes?\s+of\s+failure\b|\bfailure\s+modes?\b|\b(?:fails|breaks)\s+first\b", re.I)
# What asks of a joint what it comes to, and nothing in particular: "what would a fourth step give", "and what about Lap N"
_COMES_TO = re.compile(r"\b(?:giv(?:e|es|en)|do|does|bring|help|gain|buy|happens?|chang\w*|(?:how|what)\s+about|look\s+like)\b", re.I)
_AT_FAILURE = re.compile(r"\bfail|\bultimate\b|\bbreak", re.I)
_AT_LIMIT = re.compile(r"\belastic\s+limit|\byield", re.I)
_EXAMPLE = re.compile(r"\(\s*(?:e\.\s?g\.|i\.\s?e\.|for example|such as)[^)]*\)?", re.I)
_FACTOR = re.compile(r"(?<![\w.])\d+(?:\.\d+)?\s*(?=[τλγησα]|[clℓ]\b)", re.I)  # "2 τ l", "2c": no value of a joint's
# What each answer's card gives beside what it is asked for (`lib/joint-card.ts`): the shear stress along the bond, or the loads in the parts
_ANSWER_GIVES = {"limit": {"fails", "shear"}, "failure": {"fails", "shear"}, "breaks": {"fails", "shear"}, "yielded": {"shear"}, "design": {"fails", "shear"}, "peak": {"shear"},
                 "stations": {"shear"}, "transverse": {"fails", "shear"}, "forces": {"loads"}, "steps": {"loads"}, "equations": {"loads"}, "whole": {"fails", "shear", "loads"},
                 "combined": {"fails", "shear"}, "stress": {"loads"}, "average": {"shear"}}
# What a comparison at several values of one input does not show: how each of them runs along its bond, and how much of it has yielded
_ALONG = re.compile(r"\b(?:profiles?|distributions?)\b|\balong\s+(?:the\s+|its\s+|their\s+)?(?:bond\w*|overlaps?|joints?|laps?)\b|\b(?:vs\.?|versus|against)\s+x\b|\(\s*x\s*\)"
                    r"|\b(?:plastic|yielded|elastic)\s+(?:zones?|regions?|lengths?|parts?)\b", re.I)
# The most a bond carries however long, as a text's simplified solution has it: part of every answer on the load an adhesive fails at
_LONG = re.compile(r"\btanh\b|\b(?:simplif\w*|approximat\w*|long|infinite\w*)[\s-]+(?:\w+[\s-]+)?(?:solution|overlap|equation|formula|joint|bond)\b", re.I)


# What one derivation in letters gives of its joint, whichever lettered part asks for it (amendment 4): the equation, what holds at the ends, each formula, the largest
# stress and where, and the free-body diagram it starts from
_IN_LETTERS = re.compile(r"\b(?:deriv\w*|formulas?|equations?|expressions?|relation(?:ship)?s?|boundary|conditions?|ode|differential|governing|profile|maximum|largest|peak|where|free[\s-]*body|equilibrium)\b|max\b|[τγλ]", re.I)
_FREE_BODY = re.compile(r"\bfree[\s-]*body\b|\bfbds?\b", re.I)
# What a design's own card gives (amendment 4): the plies and their angles, the steps and their lengths, the size of the whole, how it is laid out, and the zones a rule sizes it by
_LAID_OUT = re.compile(r"\b(?:design\w*|pl(?:y|ies)|angles?|lay-?ups?|layers?|steps?|lengths?|widths?|sizes?|dimensions?|overlaps?|patch|sketch|drawing|materials?|recommend\w*|choos\w*|select\w*|specif\w*|minimi[sz]\w*|maximi[sz]\w*|mass|weight"
                       r"|(?:plastic|elastic)\s+(?:zones?|regions?)|transfer\s+lengths?)\b", re.I)
# How an improvement is to be shown, beside the question it answers: "explain", "demonstrate with some additional calculations"
_SHOWN_WHY = re.compile(r"(?:explain|demonstrate|show|discuss|comment|justify|support|give|provide)\b", re.I)
_THERMAL = re.compile(r"\b(?:temperature|thermal\w*)\b", re.I)
# What an answer is about, in the words a sentence may have for it beside the ones the step quotes: "how much it matters that the laminates shear through the
# thickness" is what an answer on the adherends' own shear says
_ABOUT = {"transverse": re.compile(r"\b(?:transverse|inter-?laminar|(?:through|across)\s+(?:the|their|its)\s+(?:own\s+)?thickness|(?:adherends?|laminates?|plates?|sheets?|parts?|members?)['’]?s?\s+(?:own\s+)?(?:shear\w*|deform\w*))\b", re.I),
          "temperature": re.compile(r"\b(?:temperature|thermal\w*|cool\w*|heat\w*|cur(?:e|ed|ing)|locked[\s-]+in|residual)\b", re.I),
          "combined": re.compile(r"\b(?:interaction|envelope|combined|together|both\s+loads|at\s+the\s+same\s+time|resultant)\b", re.I),
          "yielded": re.compile(r"\b(?:plastic|yield\w*|elastic)\b", re.I), "breaks": re.compile(r"\b(?:first|weakest|governs?|critical|mode)\b", re.I),
          "stress": re.compile(r"\b(?:average|normal|tensile|membrane|direct)\s+stress(?:es)?\b|\bstress(?:es)?\s+(?:in|of|at)\b", re.I),
          "average": re.compile(r"\b(?:average|mean|nominal|concentration)\b", re.I), "stiffness": re.compile(r"\b(?:stiff\w*|E\s*[·*x×]?\s*t|number\s+of\s+plies|how\s+many\s+plies)\b", re.I)}
# What sets results beside each other: their ratio and their difference in percent are on its card
_COMPARES = {"stiffness", "average", "transverse", "cases", "compare", "ranged", "combined", "breaks"}
_SETS_CASE = re.compile(r"(?:analy[sz]e|consider|take|treat|model|examine)\b", re.I)


_ASKING = frozenset("what which how does the and for are is of a an in on it its each give find write show work out calculate determine compute to do me us please tell report state".split())


def asked_in(clause: str, questions: list[str]) -> bool:
    """Whether a step's own question asks what these words do: every word of theirs that says what is wanted stands in it."""
    words = lambda text: {word.removesuffix("s") for word in re.findall(r"[a-z]+|\d[\d.]*", text.lower().replace("'s", "").replace("’s", ""))} - _ASKING  # noqa: E731
    wanted = words(clause)
    return bool(wanted) and any(wanted <= words(question) for question in questions)


def _entries(args: Any) -> list[dict[str, Any]]:
    """Every value a step of the raw plan states, its cases' among them."""
    if not isinstance(args, dict):
        return []
    rows = [args.get("stated"), *(case.get("stated") for case in args.get("cases") or [] if isinstance(case, dict))]
    return [entry for row in rows if isinstance(row, list) for entry in row if isinstance(entry, dict)]


class Parts:
    """The parts of a sentence, and where the steps of a raw plan stand in them."""

    def __init__(self, steps: list[Any], sentence: str) -> None:
        self.sentence, self.starts = sentence, part_starts(sentence)
        self.steps: list[tuple[str, str, int, tuple[int, int]]] = []  # (tool, "ranged" for cases over a range; asks; the part its quote begins in; its span)
        self.named: list[tuple[str, int]] = []  # each joint a step sets beside others, by its name in the sentence's words; the part that step's quote begins in
        self.numbers: set[Decimal] = set()  # every number a step works with
        self.yields = False  # whether the adhesive has a plastic strain, and so another curve at its failure than at its elastic limit
        self.questions: list[str] = []  # what each step asks, in its own words
        self.loaded = False  # whether a load is stated, which the curves are then drawn at
        for step in steps:
            if not isinstance(step, dict) or not isinstance(step.get("args"), dict):
                continue
            span = _span_of(step["quote"], sentence) if isinstance(step.get("quote"), str) and step["quote"].strip() else None
            self.yields = self.yields or any(str(entry.get("path")).endswith("plastic_strain") and any(numbers_written(str(entry.get("value") or ""))) for entry in _entries(step["args"]))
            self.loaded = self.loaded or any(str(entry.get("path")).startswith("applied.load") for entry in _entries(step["args"]))
            self.numbers |= {abs(value) for entry in _entries(step["args"]) for value in numbers_written(str(entry.get("value") or ""))}
            if step.get("tool") != "describe" and isinstance(step["args"].get("question"), str):
                self.questions.append(step["args"]["question"])
            if span and step.get("tool") != "describe":
                tool = "ranged" if step.get("tool") == "cases" and step["args"].get("stated") else str(step.get("tool"))  # joints over a range are drawn against it, not along the bond
                self.steps.append((tool, str(step["args"].get("asks") or ""), self.part(span[0]), span))
                self.named += [(str(case["name"]).strip(), self.part(span[0])) for case in step["args"].get("cases") or [] if isinstance(case, dict) and case.get("name")]

    def part(self, at: int) -> int:
        return sum(start <= at for start in self.starts) - 1

    def _new_value(self, start: int, stop: int) -> bool:
        """Whether the words from the last step's quote, or from the part's beginning, to the clause's end write a number no step works with."""
        begins = self.starts[self.part(start)]
        after = max([begins, *(end for *_, (at, end) in self.steps if begins <= at and end <= start)])
        said = _FACTOR.sub(" ", _PLACES.sub(" ", _EXAMPLE.sub(" ", self.sentence[after:stop])))
        said = re.sub(r"^\s*\(?\w[).]\s", " ", said) if after == begins else said  # the part's own mark
        return not {abs(value) for value in numbers_written(said)} <= self.numbers

    def _topic(self, clause: str) -> str | None:
        return next((name for name, words in _TOPICS if words.search(clause)), None)

    def _another(self, start: int, stop: int) -> bool:
        """Whether the part, up to the clause's end, means another joint than the plan's: a value no step works with, or words that change the joint and
        give no value ("a shorter overlap, 45 mm" gives it, and is the joint worked at 45 mm)."""
        begins = self.starts[self.part(start)]
        after = max([begins, *(end for *_, (at, end) in self.steps if begins <= at and end <= start)])
        said = self.sentence[after:stop]
        return self._new_value(start, stop) or any(not numbers_written(re.split(r"[.;?!]\s", said[found.end():])[0]) for found in _ANOTHER.finditer(said))

    def _beside(self, asks: str, clause: str) -> bool:
        """Whether joints set side by side show what the clause asks for. The table has every load of each and the ratios; the graph is drawn at one load:
        the one stated, or the elastic limit, or for an adhesive that yields first, asked what they fail at, the failure, where the parts' loads are not drawn."""
        if not (_DRAWS.match(clause) or _DRAWING.search(clause)):
            return True
        failed = asks in ("failure", "breaks") and self.yields
        if failed:
            return not _AT_LIMIT.search(clause) and not (re.search(_LOADS, clause, re.I) and not re.search(_SHEAR, clause, re.I) and not _AT_FAILURE.search(clause))
        return not ((self.yields or self.loaded) and _AT_FAILURE.search(clause)) and not (self.loaded and _AT_LIMIT.search(clause))

    def drawn(self, start: int, stop: int) -> bool:
        """Whether the clause asks for a drawing of what a step of its own part draws, or joints set side by side before it: the stress or the loads along
        the bond."""
        clause, part = self.sentence[start:stop], self.part(start)
        if not _DRAWS.match(clause) or _ITS_OWN.search(clause) or self._another(start, stop):
            return False
        wants = "shear" if re.search(_SHEAR, clause, re.I) else "loads" if re.search(_LOADS, clause, re.I) else None
        if wants is None and not _DRAWING.search(clause):
            return False
        for tool, asks, at, _ in self.steps:
            if tool == "cases" and at <= part and self._beside(asks, clause) or tool == "ranged" and at == part and not _ALONG.search(clause):
                return True
            if tool == "answer" and at == part and (gives := _ANSWER_GIVES.get(asks)) is not None and (wants is None or wants in gives):
                return True
        return False

    def given(self, start: int, stop: int) -> bool:
        """Whether a step of the plan gives what the clause asks for, though it quotes other words."""
        clause, part = self.sentence[start:stop], self.part(start)
        if only_set_out(clause, any({tool, asks} & _COMPARES for tool, asks, *_ in self.steps)) or asked_in(clause, self.questions):
            return True
        if self.drawn(start, stop) or self._about(start, stop) or self._told(start, stop) or self._named(start, stop) or self._whole(start, stop):
            return True
        topic = self._topic(clause)
        if _ITS_OWN.search(clause) or topic is None and not _SIDE_BY_SIDE.search(clause) or self._another(start, stop):
            return False
        for tool, asks, at, _ in self.steps:  # joints side by side give their loads, their stresses and the ratios of them
            if tool == "cases" and at <= part and self._beside(asks, clause) or tool == "ranged" and at == part and not _ALONG.search(clause):
                return True
        # the words before the first part say what the parts ask for
        return part == 0 and len(self.starts) > 1 and any(at > 0 and (tool in ("cases", "ranged", "compare") or tool == "answer" and topic in _ANSWER_GIVES.get(asks, ())) for tool, asks, at, _ in self.steps)

    def _about(self, start: int, stop: int) -> bool:
        """Whether the clause names the very subject one of the plan's answers is of, and no other joint or drawing."""
        clause = self.sentence[start:stop]
        if _DRAWS.match(clause) and not re.match(r"show", clause, re.I) or _DRAWING.search(clause) or self._another(start, stop):
            return False
        return any(tool == "answer" and asks in _ABOUT and _ABOUT[asks].search(clause) for tool, asks, *_ in self.steps)

    def _whole(self, start: int, stop: int) -> bool:
        """Whether a step that answers for its joint as a whole gives the clause, whichever part it is asked in (amendment 4): one derivation in letters, one answer on two loads together,
        one design; and in its own part, an input's ranking gives its reasons, and joints side by side the case the part only sets."""
        clause, part = self.sentence[start:stop], self.part(start)
        kinds = {tool for tool, *_ in self.steps}
        numbers = {abs(value) for value in numbers_written(clause)}
        if "derive" in kinds and not numbers and _IN_LETTERS.search(clause) and not _THERMAL.search(clause):
            return True
        if "design" in kinds and _LAID_OUT.search(clause):
            return True
        if any(tool == "answer" and asks == "combined" for tool, asks, *_ in self.steps) and (self._topic(clause) or re.search(r"\b(?:envelope|interaction)\b", clause, re.I)) and not _THERMAL.search(clause) and not self._new_value(start, stop):
            return True
        here = {tool for tool, _, at, _ in self.steps if at == part}
        return bool("improve" in here and _SHOWN_WHY.match(clause)) or bool(here and numbers and numbers <= self.numbers and _SETS_CASE.match(clause))

    def _named(self, start: int, stop: int) -> bool:
        """Whether the clause asks after a joint that a step of its own part sets beside the others, by the name that step gives it: "and what would a fourth
        step give". A drawing, or something else to be worked of that joint, is asked for by its own words."""
        clause, part = self.sentence[start:stop], self.part(start)
        if _DRAWS.match(clause) or _DRAWING.search(clause) or _ITS_OWN.search(clause) or self._another(start, stop):
            return False
        if not (self._topic(clause) or _SIDE_BY_SIDE.search(clause) or _COMES_TO.search(clause)):
            return False
        return any(at == part and len(name) > 1 and re.search(rf"(?<!\w){re.escape(name)}(?!\w)", clause, re.I) for name, at in self.named)

    def _told(self, start: int, stop: int) -> bool:
        """Whether an answer of the clause's own part gives it by the way: how the problem is to be solved, the unknown loads its equations are solved for, or
        which part fails first, beside the load each breaks at."""
        clause, part = self.sentence[start:stop], self.part(start)
        here = {asks for tool, asks, at, _ in self.steps if at == part}
        if not here or self._another(start, stop):
            return False
        return (bool(_HOW.match(clause)) and not _ANSWERED.search(clause) or bool(_UNKNOWNS.search(clause)) and bool(here & {"equations", "forces", "steps", "whole"})
                or bool(_MODE.search(clause)) and "breaks" in here)

    def met(self, quote: str) -> bool:
        """Whether words the plan lists as not read are in its answer all the same: a drawing its step draws, or the most a longer bond carries, beside
        the load the adhesive fails at."""
        span = _span_of(quote, self.sentence)
        if span is None:
            return False
        if self.drawn(*span) or _FREE_BODY.search(quote) and any(tool == "derive" for tool, *_ in self.steps):
            return True
        part = self.part(span[0])
        return bool(_LONG.search(quote)) and not _ITS_OWN.search(_LONG.sub(" ", quote)) and any(at == part and asks == "failure" for _, asks, at, _ in self.steps)

    def along(self, quote: str) -> bool:
        """Whether the part a step's quote stands in asks how something runs along the bond, or how much of it has yielded."""
        span = _span_of(quote, self.sentence)
        if span is None:
            return False
        part = self.part(span[0])
        return bool(_ALONG.search(self.sentence[self.starts[part]:self.starts[part + 1] if part + 1 < len(self.starts) else len(self.sentence)]))
