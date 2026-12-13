"""Values derived from the statement's words by a fixed relation, computed by code and shown as a line (ADR-0207). Every statement here
is made up for the test."""

from __future__ import annotations

import random
from decimal import Decimal, localcontext

import pytest

from anisotropy_api.derived import PRECISION, NotDerived, derive


def test_a_ratio_and_the_size_on_its_top_give_the_size_on_its_bottom():
    sentence = "A square plate, a = 250 mm, thin enough that a/h = 25, simply supported on all four edges."
    got = derive("ratio", {"ratio": "a/h = 25", "size": "a = 250 mm"}, sentence)
    assert (got.name, got.value, got.unit, got.text, got.exact) == ("h", Decimal(10), "mm", "10", True)
    assert got.line == "h = 250 mm / 25 = 10 mm"
    assert got.quotes == ("a/h = 25", "a = 250 mm")


def test_the_size_on_the_bottom_gives_the_size_on_the_top():
    sentence = "The laminate is h = 3 mm thick and the plate is sized by a/h = 40."
    got = derive("ratio", {"ratio": "a/h = 40", "size": "h = 3 mm"}, sentence)
    assert (got.name, got.text, got.line) == ("a", "120", "a = 40 × 3 mm = 120 mm")


def test_a_ratio_in_words_names_its_top_and_bottom():
    sentence = "A beam with a span-to-depth ratio of 16 and a span of 480 mm, loaded at its centre."
    got = derive("ratio", {"ratio": "span-to-depth ratio of 16", "size": "a span of 480 mm"}, sentence)
    assert got.line == "depth = 480 mm / 16 = 30 mm"
    other = "The ratio of length to width of 3, with width = 40 mm."
    assert derive("ratio", {"ratio": "ratio of length to width of 3", "size": "width = 40 mm"}, other).line == (
        "length = 3 × 40 mm = 120 mm")


def test_a_ratio_written_as_a_pair_and_a_size_named_after_its_unit():
    sentence = "Take a 600 mm span with a span to depth ratio 20:1."
    got = derive("ratio", {"ratio": "span to depth ratio 20:1", "size": "a 600 mm span"}, sentence)
    assert (got.text, got.line) == ("30", "depth = 600 mm / (20/1) = 30 mm")


def test_a_ratio_that_names_no_direction_is_asked_never_guessed():
    sentence = "A rectangular panel with an aspect ratio of 2 and a short side of 150 mm."
    with pytest.raises(NotDerived) as asked:
        derive("ratio", {"ratio": "aspect ratio of 2", "size": "short side of 150 mm"}, sentence)
    assert asked.value.ask and "does not say which size it divides by which" in asked.value.why


def test_a_size_that_is_neither_side_of_the_ratio_is_asked():
    sentence = "Plate b = 100 mm, with a/h = 10."
    with pytest.raises(NotDerived) as asked:
        derive("ratio", {"ratio": "a/h = 10", "size": "b = 100 mm"}, sentence)
    assert asked.value.ask
    assert asked.value.why == "the words do not say whether 100 mm is a or h of a/h = 10: say which"
    wide = "A plate 250 mm wide with a/h = 10."
    with pytest.raises(NotDerived) as also:
        derive("ratio", {"ratio": "a/h = 10", "size": "250 mm wide"}, wide)
    assert also.value.ask


def test_a_letters_case_is_its_name():
    sentence = "A/h = 10 and a = 100 mm."
    with pytest.raises(NotDerived) as asked:
        derive("ratio", {"ratio": "A/h = 10", "size": "a = 100 mm"}, sentence)
    assert asked.value.ask
    words = "A Span-to-Depth ratio of 10 and a span of 200 mm."
    assert derive("ratio", {"ratio": "Span-to-Depth ratio of 10", "size": "span of 200 mm"}, words).text == "20"


def test_a_size_with_no_unit_is_asked():
    sentence = "a = 100 and a/h = 20, all in the same units."
    with pytest.raises(NotDerived) as asked:
        derive("ratio", {"ratio": "a/h = 20", "size": "a = 100"}, sentence)
    assert asked.value.ask and "no unit" in asked.value.why


def test_inputs_named_wrong_are_the_models_to_fix():
    sentence = "a = 100 mm and a/h = 20."
    cases = [
        ({"ratio": "a/h = 20", "size": "a = 120 mm"}, "the size's quote is not words of the sentence"),
        ({"ratio": "a/h = 20", "size": "a = 100 mm and a/h = 20"}, "the size's quote writes 2 numbers"),
        ({"ratio": "a = 100 mm", "size": "a = 100 mm"}, "a ratio of two sizes has no unit"),
        ({"ratio": "a/h = 20"}, "missing size"),
        ({"ratio": "a/h = 20", "size": "a = 100 mm", "value": "5"}, "not taken value"),
        ({"ratio": "", "size": "a = 100 mm"}, "the ratio quotes no words of the sentence"),
    ]
    for inputs, why in cases:
        with pytest.raises(NotDerived) as refused:
            derive("ratio", inputs, sentence)
        assert why in refused.value.why and not refused.value.ask, inputs
    with pytest.raises(NotDerived) as unknown:
        derive("product", {}, sentence)
    assert "the relations are ratio" in unknown.value.why


def test_a_value_that_does_not_end_keeps_twelve_digits_and_the_line_says_about():
    sentence = "a = 100 mm, a/h = 3."
    got = derive("ratio", {"ratio": "a/h = 3", "size": "a = 100 mm"}, sentence)
    assert (got.text, got.exact) == ("33.3333333333", False)
    assert got.line == "h = 100 mm / 3 ≈ 33.3333 mm"
    with localcontext() as ctx:
        ctx.prec = PRECISION
        assert got.value == Decimal(100) / Decimal(3)


def test_inches_stay_inches():
    sentence = 'A panel a = 10 in square with a/t = 80.'
    assert derive("ratio", {"ratio": "a/t = 80", "size": "a = 10 in"}, sentence).line == "t = 10 in / 80 = 0.125 in"


def test_a_total_over_a_count():
    sentence = "A 16-ply laminate 2.4 mm thick, every ply the same."
    got = derive("share", {"total": "2.4 mm thick", "count": "16-ply"}, sentence, name="Ply thickness")
    assert (got.text, got.unit, got.line) == ("0.15", "mm", "Ply thickness = 2.4 mm / 16 = 0.15 mm")
    words = "Twelve plies make up a total thickness of 1.5 mm."
    assert derive("share", {"total": "total thickness of 1.5 mm", "count": "Twelve plies"}, words,
                  name="Ply thickness").line == "Ply thickness = 1.5 mm / Twelve = 0.125 mm"


def test_a_count_is_whole_and_has_no_unit():
    sentence = "2.5 plies over 2 mm, or 16 mm in all."
    for count, why in (("2.5 plies", "not a whole count"), ("16 mm", "is a size, not a count")):
        with pytest.raises(NotDerived) as refused:
            derive("share", {"total": "2 mm", "count": count}, sentence, name="Ply thickness")
        assert why in refused.value.why
    with pytest.raises(NotDerived) as unnamed:
        derive("share", {"total": "2 mm", "count": "16 mm"}, sentence)
    assert "names what the value is" in unnamed.value.why


def test_a_percentage_of_a_value():
    sentence = "Preload the joint to 15 % of the 8 kN service load."
    got = derive("percent", {"percent": "15 %", "value": "8 kN"}, sentence, name="Preload")
    assert (got.text, got.unit, got.line) == ("1.2", "kN", "Preload = 15 % of 8 kN = 1.2 kN")
    with pytest.raises(NotDerived) as refused:
        derive("percent", {"percent": "8 kN", "value": "8 kN"}, sentence, name="Preload")
    assert "no % after it" in refused.value.why


def test_a_derived_value_feeds_another_only_once_shown_as_its_own_line():
    sentence = "A plate a = 200 mm with a/h = 20, made of eight plies of one material."
    h = derive("ratio", {"ratio": "a/h = 20", "size": "a = 200 mm"}, sentence)
    got = derive("share", {"total": "@h", "count": "eight plies"}, sentence, name="Ply thickness", known={"h": h})
    assert got.line == "Ply thickness = 10 mm / eight = 1.25 mm"
    with pytest.raises(NotDerived) as refused:
        derive("share", {"total": "@h", "count": "eight plies"}, sentence, name="Ply thickness")
    assert "no line of that name is shown before it" in refused.value.why


def test_the_value_is_the_exact_quotient_whatever_the_numbers():
    rng = random.Random(207)
    for _ in range(300):
        a = rng.choice([rng.randint(1, 2000), round(rng.uniform(0.1, 500.0), rng.randint(1, 4))])
        r = rng.choice([rng.randint(1, 200), round(rng.uniform(0.5, 100.0), rng.randint(1, 3))])
        sentence = f"Side a = {a} mm and a/h = {r}."
        got = derive("ratio", {"ratio": f"a/h = {r}", "size": f"a = {a} mm"}, sentence)
        with localcontext() as ctx:
            ctx.prec = PRECISION
            assert got.value == Decimal(str(a)) / Decimal(str(r))
        assert got.line.startswith(f"h = {a} mm / {r} ")
        assert Decimal(got.text) == got.value if got.exact else abs(Decimal(got.text) - got.value) <= abs(got.value) * Decimal("1e-11")
        back = derive("ratio", {"ratio": f"a/h = {r}", "size": f"a = {a} mm"}, sentence, quoted=lambda q, s: q in s)
        assert back == got


# ------------------------------------------------------------------ amendment 1: a multiple, a count's whole, plies counted in a layup
def test_a_ratio_written_as_a_multiple_is_the_size_before_the_number_over_the_size_after_times():
    sentence = "A strip whose length is 40 times its thickness, with a thickness of 2 mm."
    got = derive("ratio", {"ratio": "length is 40 times its thickness", "size": "a thickness of 2 mm"}, sentence)
    assert (got.name, got.text, got.line) == ("length", "80", "length = 40 × 2 mm = 80 mm")
    other = "Take span = 20 × the depth, with depth = 12 mm."
    assert derive("ratio", {"ratio": "span = 20 × the depth", "size": "depth = 12 mm"}, other).line == "span = 20 × 12 mm = 240 mm"
    back = "A length of 300 mm, 15 times that of the width."
    with pytest.raises(NotDerived) as asked:  # "that" names no size: which is 15 times the width is the engineer's to say
        derive("ratio", {"ratio": "15 times that of the width", "size": "A length of 300 mm"}, back)
    assert asked.value.ask and "does not say which size is 15 times the width" in asked.value.why
    words = "A strip 40 times as long as it is thick, 1.5 mm thick, and a web twice as deep."
    assert derive("ratio", {"ratio": "40 times as long as it is thick", "size": "1.5 mm thick"}, words).line == (
        "length = 40 × 1.5 mm = 60 mm"), "each size named by its word: long is a length, thick a thickness"
    plain = "A plate 300 × 200 mm, 50 mm wide."
    with pytest.raises(NotDerived) as two:  # a "×" between two sizes is no multiple
        derive("ratio", {"ratio": "300 × 200 mm", "size": "50 mm wide"}, plain)
    assert not two.value.ask and "writes 2 numbers" in two.value.why


def test_a_count_of_equal_parts_and_the_size_of_each_give_their_whole():
    sentence = "Sixteen plies, each 0.125 mm, make the laminate; four bays of 150 mm make the span."
    got = derive("whole", {"count": "Sixteen plies", "each": "each 0.125 mm"}, sentence, name="thickness")
    assert (got.name, got.value, got.unit, got.text, got.line) == ("thickness", Decimal(2), "mm", "2", "thickness = Sixteen × 0.125 mm = 2 mm")
    assert derive("whole", {"count": "four bays", "each": "150 mm"}, sentence, name="span").line == "span = four × 150 mm = 600 mm"
    with pytest.raises(NotDerived) as wrong:
        derive("whole", {"count": "0.125 mm", "each": "each 0.125 mm"}, sentence, name="thickness")
    assert "is a size, not a count" in wrong.value.why


def test_a_count_of_plies_is_read_from_the_layup_as_written_with_its_mirror_counted():
    sentence = "Plies from the top: 0, 45, -45, 90, 90, -45, 45, 0, each 0.2 mm. A 2 mm laminate [0/90]2s."
    got = derive("whole", {"count": "0, 45, -45, 90, 90, -45, 45, 0", "each": "each 0.2 mm"}, sentence, name="thickness")
    assert (got.text, got.line) == ("1.6", "thickness = 8 × 0.2 mm = 1.6 mm, 8 plies counted in 0, 45, -45, 90, 90, -45, 45, 0")
    shared = derive("share", {"total": "A 2 mm laminate", "count": "[0/90]2s"}, sentence, name="ply thickness")
    assert shared.line == "ply thickness = 2 mm / 8 = 0.25 mm, 8 plies counted in [0/90]2s"
    one = "Plies [90], each 0.2 mm, and 16 plies of 0.2 mm."
    assert derive("whole", {"count": "[90]", "each": "each 0.2 mm"}, one, name="thickness").text == "0.2", "a bracket makes one ply a layup"
    assert derive("whole", {"count": "16 plies", "each": "0.2 mm"}, one, name="thickness").text == "3.2", "a number alone is a count, never a ply at 16"


def test_a_value_named_in_several_words_is_named_by_its_last_word_too():
    sentence = "Twelve plies, each 0.25 mm thick; the strip is 30 times the thickness long, so its length is 30 times its thickness."
    first = derive("whole", {"count": "Twelve plies", "each": "each 0.25 mm"}, sentence, name="laminate thickness")
    got = derive("ratio", {"ratio": "its length is 30 times its thickness", "size": "@laminate thickness"}, sentence,
                 known={"laminate thickness": first})
    assert got.line == "length = 30 × 3 mm = 90 mm"
