"""The longest message a chat page takes is read at once, whatever it holds (ADR-0144 amendment 48): every reader that is given the engineer's message is timed on
long repeated text, words, numbers, dashes and tables, in a real call of it, which one of its own tests makes. tests/long-messages.test.ts does the same for the page."""

import functools
import importlib
import inspect
import pkgutil
import re
import sys
import time

import pytest

import anisotropy_api
from anisotropy_api.message_text import gaps_shortened
from anisotropy_api.schemas import MAX_MESSAGE

TYPED = ("sentence", "statement", "message", "question")  # what a reader calls the engineer's own words
# Each reader, and a test of its own that calls it. The one of its calls that takes the longest is the one timed.
READERS = {
    "bolted_planner.check_bolted_plan": "test_load_part.test_a_later_message_keeps_the_load_and_its_plan_no_longer_says_what_it_stands_on",
    "draft.check_draft": "test_draft.test_a_problem_stated_whole_is_seen_and_drafted_whole",
    "general_answers.general_guard": "test_general_answers.test_an_answer_with_no_number_of_its_own_stands_with_the_sections_it_names",
    "joint_factor.settled_by_answer": "test_load_part.test_a_factor_of_safety_of_two_stands_beside_a_load_on_each_strap_or_shear_plane",
    "joint_load_kind.settled": "test_joint_load_kind.test_another_pull_beside_an_equal_one_asks_for_the_whole_load",
    "joint_materials.settled": "test_joint_planner.test_an_adherend_is_stated_by_its_plies_and_asked_which_fails_first",
    "joint_planner.check_joint_plan": "test_joint_alike.test_a_designs_option_of_the_other_adherends_material_is_chosen_with_its_values",
    "orchestrator.check_carried": "test_orchestrator.test_a_stage_that_quotes_each_value_of_a_list_alone_carries_the_runs_of_the_sentence_that_hold_them",
    "orchestrator.check_next": "test_orchestrator.test_the_next_stage_is_refused_words_of_the_models_own_and_skips_or_stops_only_on_a_quoted_fact",
    "orchestrator.check_stages": "test_orchestrator.test_a_question_back_that_asks_a_second_thing_keeps_the_first_and_one_that_goes_on_with_or_is_kept_whole",
    "part_clicks.settled": "test_part_clicks.test_a_message_is_written_out_by_its_reader",
    "part_planner.check_part_plan": "test_part_planner.test_a_layups_thickness_in_its_own_words_is_no_adhesives_and_a_bond_with_no_layer_is_tied_directly",
    "part_start.check_resize": "test_part_start.test_sizes_are_set_grown_and_shrunk_as_the_sentence_writes_them_and_the_sum_is_done_by_code",
    "part_start.check_start": "test_part_start.test_a_question_the_model_asks_stands_alone_and_writes_no_number_of_its_own",
    "past_jobs.asks_about_past_jobs": "test_past_jobs.test_no_question_of_another_bank_is_taken_for_one_about_past_jobs",
    "planner.check_plan": "test_planner_attacks.test_more_than_twenty_four_steps_are_refused_before_any_change_is_worked_out",
    "planner_kinds.check_repair_plan": "test_repair_first.test_a_question_back_may_name_the_engines_own_number_from_the_refusal_and_never_one_the_model_made_up",
    "planner_kinds.check_wing_plan": "test_planner_kinds.test_a_ply_step_goes_the_way_its_words_say_and_both_signs_of_an_angle_are_planned",
    "plate_proposals.plate_guard": "test_plate_loads.test_a_pressure_in_any_unit_is_that_pressure_and_a_capital_tells_milli_from_mega",
    "proposals.source_guard": "test_proposals.test_a_laminate_value_keeps_the_unit_written_and_a_cooling_reads_negative",
    "repair_reader.check": "test_repair_reader.test_a_whole_message_is_read_once_and_a_refused_reading_gets_one_more_try",
    "repair_reader.judge": "test_repair_reader.test_the_card_holds_every_value_with_its_words_and_asks_for_what_is_missing_in_one_go",
    "result_answers.answer_guard": "test_result_answers.test_an_answer_whose_numbers_are_the_results_or_the_questions_stands_with_the_sections_it_names",
    "result_questions.question_guard": "test_result_questions.test_a_plates_value_at_its_centre_or_a_point_and_a_height_through_the_thickness_is_kept_in_the_fea_packages_words",
    "scarf_planner.check_scarf_plan": "test_units_in_plans.test_a_scarfs_load_ply_and_modulus_keep_their_units",
    "size_study.check_study": "test_size_study.test_what_the_engineer_lets_change_holds_a_fixed_size_and_a_range",
    "statement_reader.check": "test_practice_run_card.test_what_is_missing_is_said_with_the_problems_reply_and_counts_as_a_question_asked",
    "statement_reader.judge": "test_practice_run_card.test_a_reply_the_card_did_not_settle_is_still_there_for_the_agents",
    "theory.find_for_chat": "test_general_answers.test_the_chat_is_shown_the_right_section_for_most_questions_and_never_loses_one_its_pages_found",
    "verification.check_targets": "test_verification.test_a_reading_is_kept_only_when_each_number_is_the_sentences_and_is_what_its_value_can_be",
}
LONG = MAX_MESSAGE - 10
REPEATED = ("1 ", "1", "the ", "a", "in addition ", "shear ", "1.5 in ", "45, ", "0/90 ", "10 to ", "- ", "10 mm, ", "it carries 12 kN and ", ". ", " " * 40 + "x ")
TABLES = {
    "a row of numbers": " ".join(str(n) for n in range(11, 1500)),
    "a table with tabs": "\n".join(f"P{n}\t{n * 0.01:.2f}\t{n * 3.7:.1f}" for n in range(1, 900)),
    "a list of lengths": ", ".join(f"{n * 0.13:.2f} mm" for n in range(1, 900)),
}
TEXTS = {**{repr(part): part * (LONG // len(part) + 1) for part in REPEATED}, **TABLES}
# Seconds of the processor for the longest message: about 1 at most on the machine this was written on, and most take under 0.3. A slower machine has room; a reader whose
# time grows with the square of the length or faster has none (the bonded joint's took 21 s for 1,500 characters).
SECONDS = 3.0


def _readers():
    """Every checker of the package that is given the engineer's words, by name."""
    for part in pkgutil.iter_modules(anisotropy_api.__path__):
        module = importlib.import_module(f"anisotropy_api.{part.name}")
        for name, made in vars(module).items():
            if inspect.isfunction(made) and made.__module__ == module.__name__ and re.match(r"check(?:_|$)|\w+_guard$|judge$|settled|find_for_chat$|asks_about", name) and set(TYPED) & set(inspect.signature(made).parameters):
                yield f"{part.name}.{name}"


def test_every_reader_of_a_message_is_timed():
    assert sorted(_readers()) == sorted(READERS), "a new reader is named in READERS, with a test of its own that calls it"


def _calls(reader, test, monkeypatch):
    """The calls of a reader that a test makes, each as its message and a way to make it again with another."""
    module, name = reader.split(".")
    read, (file, function) = getattr(importlib.import_module(f"anisotropy_api.{module}"), name), test.split(".")
    tests, takes, calls = importlib.import_module(file), inspect.signature(read), []
    typed = next(word for word in takes.parameters if word in TYPED)

    @functools.wraps(read)
    def kept(*given, **named):
        bound = takes.bind(*given, **named)
        if isinstance(bound.arguments[typed], str):
            began = time.thread_time()
            result = read(*given, **named)
            calls.append((time.thread_time() - began, bound.arguments[typed], bound))
            return result
        return read(*given, **named)

    for held in [part for part_name, part in sys.modules.items() if part_name.startswith("anisotropy_api")] + [tests]:
        for key, value in list(vars(held).items()):
            if value is read:
                monkeypatch.setattr(held, key, kept)
    getattr(tests, function)()
    monkeypatch.undo()
    assert calls, f"{test} does not call {reader}"
    _, message, bound = max((call for call in calls if len(call[1]) < LONG // 2), key=lambda call: call[0])

    def again(text):
        bound.arguments[typed] = text
        read(*bound.args, **bound.kwargs)

    return message, again


def _seconds(again, text):
    began = time.thread_time()
    again(text)
    return time.thread_time() - began


@pytest.mark.parametrize("reader", READERS)
def test_the_longest_message_is_read_at_once(reader, monkeypatch):
    message, again = _calls(reader, READERS[reader], monkeypatch)
    alone, slow = _seconds(again, message), []  # what the call takes with its own short message: a draft works its wing out, which is no reading
    for what, long in TEXTS.items():
        for size in (1000, LONG):  # the short one first: a reader that would take minutes is found in seconds
            text = gaps_shortened(f"{message} {long}"[:max(size, len(message) + 200)])
            if (took := _seconds(again, text) - alone) > SECONDS and (took := _seconds(again, text) - alone) > SECONDS:
                slow.append(f"{took:.1f} s for {len(text)} characters with {what}")
                break
    assert not slow, f"{reader} takes too long: " + "; ".join(slow)
