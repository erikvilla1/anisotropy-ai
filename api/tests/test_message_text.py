"""The gaps a message arrives with are shortened, and the helpers that read a long message in a time that grows no faster than it does find what the
plain searches they stand for find (ADR-0144 amendment 48)."""

import json
import random
import re
from pathlib import Path
from typing import Annotated

import pytest
from pydantic import BaseModel, TypeAdapter

from anisotropy_api import schemas
from anisotropy_api.message_text import Taken, ends_at, found_in, gaps_shortened, last_end, last_span, next_start, said_between, span_at

CASES = json.loads((Path(__file__).parents[2] / "tests/fixtures/message-gaps.json").read_text(encoding="utf-8"))["cases"]


def _whole(parts):
    return "".join(part * times for part, times in parts)


@pytest.mark.parametrize("case", CASES, ids=[case["name"] for case in CASES])
def test_the_gaps_are_shortened_as_the_page_shortens_them(case):
    assert gaps_shortened(_whole(case["text"])) == _whole(case["kept"])
    assert gaps_shortened(_whole(case["kept"])) == _whole(case["kept"])


def test_no_word_number_or_sign_of_a_message_changes():
    draw = random.Random(48)
    for _ in range(300):
        text = "".join(draw.choice(["12 kN", "1.5", "\t", "\n", " " * 50, " ", "\r\n", "ply", "±45°", " \n" * 30]) for _ in range(12))
        assert gaps_shortened(text).split() == text.split()
        assert not re.search(r"\s{44}", gaps_shortened(text))


# A field that holds what an engineer typed, by the names the requests give it. One added with a plain `str` is not shortened, and fails here.
TYPED = {"message", "sentence", "question", "statement", "ask", "words"}


def test_every_request_shortens_what_the_engineer_typed():
    long, seen = "What load" + " " * 900 + "does it carry?", 0
    for model in vars(schemas).values():
        if not (isinstance(model, type) and issubclass(model, BaseModel) and model.__name__.endswith("Request")):
            continue
        for name, field in model.model_fields.items():
            if name in TYPED and "str" in str(field.annotation):
                seen += 1
                kept = TypeAdapter(Annotated[field.annotation, *field.metadata] if field.metadata else field.annotation).validate_python(long)
                assert kept == "What load" + " " * 40 + "does it carry?", f"{model.__name__}.{name} takes a message whose gaps are not shortened: give it the type `Message`"
    assert seen >= 12


COMMA, WORDS, NUMBER = re.compile(r"[,;]|\band\b"), re.compile(r"\b(?:the\s+load|wide|bolt)\b", re.I), re.compile(r"\d+(?:\.\d+)?")
BEFORE = re.compile(r"\b(?:load|width)\s+(?:of\s+|is\s+)*$", re.I)


@pytest.fixture(scope="module")
def texts():
    draw = random.Random(7)
    pieces = ["the load ", "is ", "of ", "12.5 ", "3, ", "and ", "wide", " bolt ", "width ", "; ", "sand ", "\t", "x", "7"]
    return ["".join(draw.choice(pieces) for _ in range(draw.choice([5, 40, 300]))) for _ in range(40)]


def test_the_helpers_find_what_the_plain_searches_find(texts):
    draw = random.Random(9)
    for text in texts:
        for _ in range(60):
            begin, at = sorted((draw.randrange(len(text) + 1), draw.randrange(len(text) + 1)))
            plain = BEFORE.search(text[:at])
            found = ends_at(BEFORE, text, at)
            assert (found and found.span()) == (plain and plain.span())
            stands = [m.span() for m in NUMBER.finditer(text) if m.start() <= at < m.end()]
            assert span_at(NUMBER, text, at) == (stands[0] if stands else None)
            later = COMMA.search(text, at)
            assert next_start(COMMA, text, at) == (later.start() if later else len(text))
            if not (0 < at < len(text) and text[at - 1].isalnum() and text[at].isalnum()):  # the place of a number is never inside a word
                assert last_end(COMMA, text, at) == max((m.end() for m in COMMA.finditer(text, 0, at)), default=0)
                spans = [m.span() for m in WORDS.finditer(text, begin, at)]
                assert last_span(WORDS, text, begin, at) == (spans[-1] if spans else None)
            assert said_between(WORDS, text, begin, at) == (WORDS.search(text[begin:at]) is not None)
        assert found_in(WORDS, text) == WORDS.search(text) or found_in(WORDS, text).span() == WORDS.search(text).span()


def test_a_stretch_is_free_until_it_is_taken():
    taken = Taken("0123456789", [(2, 4)])
    taken.add(8, 10)
    assert [taken.free(*span) for span in ((0, 2), (0, 3), (3, 5), (4, 8), (7, 9), (4, 4))] == [True, False, False, True, False, True]
