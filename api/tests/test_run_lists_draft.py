"""What a first draft's card says beside its steps (ADR-0251): the sizes the template gave and the sentence did not, and what the sentence
says that is in no size and in none of the words FEA is given. Scripted drafts, checked by the server's own check; nothing calls a model."""

import copy

from anisotropy_api import draft
from anisotropy_api.planner import Planned
from anisotropy_api.setup_tools import REPO

from test_draft import COUPON, COUPON_GOOD, OFFERED, REPAIR, REPAIR_GOOD, WING, WING_GOOD, check, drafted, step


def lists(ask, raw):
    out = check(raw, ask)
    assert out.ok and out.steps, (out.reasons, out.question)
    before = copy.deepcopy(out.steps)
    made = draft.with_draft_lists(Planned("proposed", steps=out.steps, unread=out.unread), ask, OFFERED, every=True)
    assert made.steps == before  # nothing of the draft changes
    return [entry["says"] for entry in made.also_uses], made.not_used, {entry["how"] for entry in made.also_uses}


def test_a_repairs_draft_says_the_examples_damage_step_length_panel_and_cover():
    uses, unused, how = lists("a flush repair with 5 steps, then follow the bond at 300 N/mm",
                              drafted("repair", step("set_steps", "with 5 steps", count="5"), fea=["follow the bond at 300 N/mm"]))
    said = "\n".join(uses)
    for words in ("damage 25 mm across", "each step 12.5 mm long", "300 mm long, 200 mm wide", "reaching 12.5 mm past the widest cut", "bondline 0.1 mm", "100 N/mm"):
        assert words in said
    assert "steps," not in uses[0] and how == {"example", "library"} and unused == []  # the count is the sentence's


def test_a_size_the_sentence_gives_is_not_listed_even_where_the_template_has_it_already():
    uses, _, _ = lists(REPAIR, REPAIR_GOOD)
    assert "damage" not in uses[0]
    held, unused, _ = lists("a flush repair of 25 mm damage, solve it", drafted("repair", step("set", "25 mm damage", size="damage", value="25", unit="mm"), fea=["solve it"]))
    assert "damage" not in held[0] and unused == []


def test_a_wings_draft_gives_every_size_left_and_only_those():
    uses, unused, _ = lists(WING, WING_GOOD)
    assert uses[0] == "The wing's shape: chord 0.45 m, NACA 2412, spars at 25 % and 65 % of the chord, ribs every 0.5 m, the example's"
    assert any("2700 N" in u for u in uses) and all(u.endswith("until set in FEA") for u in uses[1:] if u.endswith("FEA")) and unused == []
    assert any("Ultimate factor 1.5" in u for u in uses) and any("E1 158.5 GPa" in u for u in uses)  # no value is named without its number
    front, _, _ = lists("a wing with its front spar at 20 % of the chord and no ribs", drafted("wing", step("set", "front spar at 20 % of the chord", size="front_spar", value="20", unit="%"),
                                                                                               step("feature", "no ribs", feature="ribs", on=False)))
    assert "half span 2 m" in front[0] and "rear spar at 65 % of the chord" in front[0] and "25 %" not in front[0] and "ribs" not in front[0]


def test_a_blank_coupon_holds_nothing_unsaid():
    assert lists(COUPON, COUPON_GOOD) == ([], [], set())


def test_a_named_choice_neither_the_shape_nor_fea_takes_is_said_and_words_alone_are_not():
    ask = "a wet tapered 5 m wing with winglets, carbon skin, check it at 4 g"
    assert lists(ask, drafted("wing", step("set", "tapered 5 m wing", size="span", value="5", unit="m"), fea=["carbon skin", "check it at 4 g"]))[1] == ["wet"]
    ask = "Patch a 25 mm hole on top, overlap 20 mm, both sides of the panel, does it hold 100 N/mm?"
    raw = drafted("repair_on_top", step("set", "a 25 mm hole", size="damage", value="25", unit="mm"), step("set", "overlap 20 mm", size="patch_overlap", value="20", unit="mm"),
                  fea=["does it hold 100 N/mm?"])
    uses, unused, _ = lists(ask, raw)
    assert unused == [] and any(u.startswith("The patch: ") and "plies [0/45/−45/0/0/90]" in u and u.endswith("the example's") for u in uses)
    ask = "a conditioned coupon with bonded tabs 250 mm long, pull it 1 mm"
    assert lists(ask, drafted("coupon", step("set", "250 mm long", size="length", value="250", unit="mm"), fea=["pull it 1 mm"]))[1] == []


def test_a_share_or_a_multiple_the_draft_takes_is_not_listed():
    longer = drafted("wing", step("scale", "20 % longer", size="half_span", percent="20", grow=True))
    assert lists("the example wing but 20 % longer", longer)[1] == []
    assert lists("a wing with twice the chord", drafted("wing", step("scale", "twice the chord", size="chord", times="twice")))[1] == []
    assert lists("a swept wing 20 % longer", longer)[1] == []
    assert lists("a flush repair with steps 10% shorter", drafted("repair", step("scale", "steps 10% shorter", size="step_length", percent="10", grow=False)))[1] == []


def test_words_given_to_fea_are_not_listed():
    ask = "a 5 m wing, at 70 °C with a safety factor of 1.5, check it"
    assert lists(ask, drafted("wing", step("set", "a 5 m wing", size="span", value="5", unit="m"), fea=["at 70 °C with a safety factor of 1.5, check it"]))[1] == []


def test_the_words_the_browser_test_plays_are_the_apis_own():
    ask = "a wet wing with a 500 mm chord, carbon skin, check it at 4 g"
    uses, unused, _ = lists(ask, drafted("wing", step("set", "a 500 mm chord", size="chord", value="500", unit="mm"), fea=["carbon skin", "check it at 4 g"]))
    played = (REPO / "tests" / "browser" / "draft.spec.ts").read_text(encoding="utf-8")
    assert unused == ["wet"] and all(f'"{says}"' in played for says in uses)
