"""Visible test suite for turn_fsm (spec T2). Expected values worked out from SPEC.md by hand.

Defaults: min_silence=0.5, slow_silence=1.2, max_wait=3.0, interrupt_min=0.3.
Tests avoid relying on unspecified behaviour (e.g. vad_off time before any VAD event).
"""
import pytest

from turn_fsm import TurnManager


def R(text, at):
    return ("reply", text, at)


def I(at):
    return ("interrupt", at)


def check(got, expected):
    assert isinstance(got, list)
    assert len(got) == len(expected), f"got {got!r}, expected {expected!r}"
    for g, e in zip(got, expected):
        assert isinstance(g, tuple), f"action {g!r} is not a tuple"
        assert len(g) == len(e), f"got {got!r}, expected {expected!r}"
        assert g[0] == e[0], f"got {got!r}, expected {expected!r}"
        if e[0] == "reply":
            assert g[1] == e[1], f"got {got!r}, expected {expected!r}"
        assert g[-1] == pytest.approx(e[-1]), f"got {got!r}, expected {expected!r}"


# ---------------------------------------------------------------- E1

def test_E1_decreasing_t_raises_equal_allowed():
    m = TurnManager()
    check(m.tick(2.0), [])
    with pytest.raises(ValueError):
        m.tick(1.0)
    check(m.tick(2.0), [])


def test_E1_rejected_final_not_buffered():
    m = TurnManager()
    check(m.on_vad(1.0, True), [])
    check(m.on_vad(2.0, False), [])
    check(m.on_transcript(2.1, "hi.", True), [])
    with pytest.raises(ValueError):
        m.on_transcript(1.5, "bye.", True)
    check(m.tick(2.5), [R("hi.", 2.5)])


def test_E1_rejected_vad_changes_nothing():
    m = TurnManager()
    m.on_agent_audio(0.0, True)
    m.on_vad(1.0, True)
    with pytest.raises(ValueError):
        m.on_vad(0.5, False)
    check(m.tick(1.3), [I(1.3)])


def test_E1_rejected_audio_changes_nothing():
    m = TurnManager()
    m.on_vad(1.0, True)
    with pytest.raises(ValueError):
        m.on_agent_audio(0.9, True)
    check(m.tick(5.0), [])


def test_E1_rejected_call_fires_no_timers():
    m = TurnManager()
    m.on_vad(0.0, True)
    m.on_transcript(0.2, "hi.", True)
    m.on_vad(1.0, False)
    m.tick(1.2)
    with pytest.raises(ValueError):
        m.tick(1.1)
    check(m.tick(1.5), [R("hi.", 1.5)])


# ---------------------------------------------------------------- A1

def test_A1_returns_lists_of_tuples():
    m = TurnManager()
    for res in (m.on_vad(0.0, True), m.on_transcript(0.1, "x", False),
                m.on_agent_audio(0.2, False), m.tick(0.3)):
        assert isinstance(res, list)
        assert res == []


def test_A1_tie_interrupt_before_reply():
    m = TurnManager()
    m.on_vad(0.0, True)
    m.on_vad(1.0, False)
    check(m.on_agent_audio(1.2, True), [])
    check(m.on_transcript(3.0, "please stop talking.", True),
          [I(3.0), R("please stop talking.", 3.0)])


def test_A1_sorted_by_at_reply_then_interrupt():
    m = TurnManager()
    m.on_vad(0.0, True)
    m.on_transcript(0.5, "hi.", True)
    m.on_vad(1.0, False)
    check(m.on_agent_audio(1.2, True), [])
    check(m.on_transcript(2.0, "hey listen", False), [R("hi.", 1.5), I(2.0)])


def test_A1_two_replies_in_time_order():
    m = TurnManager()
    m.on_vad(0.0, True)
    m.on_vad(1.0, False)
    check(m.on_transcript(1.2, "hi.", True), [])
    check(m.on_transcript(2.0, "there.", True), [R("hi.", 1.5), R("there.", 2.0)])


# ---------------------------------------------------------------- A2

def test_A2_tick_fires_inclusive():
    m = TurnManager()
    m.on_vad(0.0, True)
    m.on_transcript(0.5, "hello.", True)
    m.on_vad(1.0, False)
    check(m.tick(1.49), [])
    check(m.tick(1.5), [R("hello.", 1.5)])
    check(m.tick(2.0), [])


def test_A2_late_tick_reports_due_time():
    m = TurnManager()
    m.on_vad(0.0, True)
    m.on_vad(1.0, False)
    m.on_transcript(1.2, "hi.", True)
    check(m.tick(5.0), [R("hi.", 1.5)])


def test_A2_timer_fires_on_other_method():
    m = TurnManager()
    m.on_vad(0.0, True)
    m.on_transcript(0.5, "hi.", True)
    m.on_vad(1.0, False)
    check(m.on_agent_audio(1.8, True), [R("hi.", 1.5)])


def test_A2_timer_fires_before_event_vad_on():
    m = TurnManager()
    m.on_vad(0.0, True)
    m.on_transcript(0.5, "hi.", True)
    m.on_vad(1.0, False)
    check(m.on_vad(1.5, True), [R("hi.", 1.5)])


def test_A2_interrupt_fires_before_vad_off_at_due():
    m = TurnManager()
    m.on_agent_audio(0.0, True)
    m.on_vad(1.0, True)
    check(m.on_vad(1.3, False), [I(1.3)])


def test_A2_interrupt_fires_before_audio_stop_at_due():
    m = TurnManager()
    m.on_agent_audio(0.0, True)
    m.on_vad(1.0, True)
    check(m.on_agent_audio(1.3, False), [I(1.3)])


# ---------------------------------------------------------------- E2

def test_E2_repeated_vad_off_ignored():
    m = TurnManager()
    m.on_vad(0.0, True)
    m.on_vad(1.0, False)
    check(m.on_transcript(1.1, "hello.", True), [])
    check(m.on_vad(1.2, False), [])
    check(m.tick(1.5), [R("hello.", 1.5)])


def test_E2_repeated_vad_on_ignored():
    m = TurnManager()
    m.on_agent_audio(0.0, True)
    check(m.on_vad(1.0, True), [])
    check(m.on_vad(1.2, True), [])
    check(m.tick(1.29), [])
    check(m.tick(1.3), [I(1.3)])


def test_E2_initial_vad_off_first_off_ignored():
    # VAD starts off: an initial on_vad(False) is ignored; first True starts speech.
    m = TurnManager()
    check(m.on_vad(0.0, False), [])
    m.on_vad(1.0, True)
    m.on_transcript(1.5, "hi.", True)
    check(m.tick(5.0), [])  # still speaking
    m.on_vad(6.0, False)
    check(m.tick(6.5), [R("hi.", 6.5)])


def test_E2_initial_agent_not_playing():
    m = TurnManager()
    m.on_vad(1.0, True)
    check(m.tick(10.0), [])
    m.on_vad(11.0, False)
    m.on_vad(12.0, True)
    check(m.on_transcript(12.1, "stop talking now", False), [])


# ---------------------------------------------------------------- W1 / W2

def test_W1_case_and_punctuation_stripped_backchannel():
    m = TurnManager()
    m.on_agent_audio(0.0, True)
    check(m.on_transcript(0.1, "OK... right?!", False), [])
    check(m.on_transcript(0.2, "Uh-huh, SURE.", False), [])
    check(m.on_transcript(0.3, "  Mm-Hmm!  Okay?  ", False), [])
    check(m.tick(10.0), [])


def test_W1_other_punctuation_kept():
    m = TurnManager()
    m.on_agent_audio(0.0, True)
    # "yeah;" is not stripped -> content word; "right" backchannel -> 1 content word
    check(m.on_transcript(0.5, "yeah; right", False), [])
    check(m.on_transcript(0.6, "yeah, stop it", False), [I(0.6)])


def test_W1_repeated_content_words_count():
    m = TurnManager()
    m.on_agent_audio(0.0, True)
    check(m.on_transcript(0.5, "no, no!", False), [I(0.5)])


def test_W1_punctuation_only_pieces_dropped():
    m = TurnManager()
    m.on_agent_audio(0.0, True)
    check(m.on_transcript(0.5, "stop ... !! ,", False), [])


def test_W2_backchannel_plus_one_content_not_enough():
    m = TurnManager()
    m.on_agent_audio(0.0, True)
    check(m.on_transcript(0.3, "yeah okay stop", False), [])
    check(m.on_transcript(0.4, "yeah ok sure right uh-huh mm-hmm okay", True), [])
    check(m.tick(10.0), [])


def test_W2_two_content_words_interrupt():
    m = TurnManager()
    m.on_agent_audio(0.0, True)
    check(m.on_transcript(0.5, "yeah wait stop", False), [I(0.5)])


# ---------------------------------------------------------------- R1

def test_R1_finals_joined_stripped_empty_skipped():
    m = TurnManager()
    m.on_vad(0.0, True)
    check(m.on_transcript(0.5, "  Hello  ", True), [])
    check(m.on_transcript(0.6, "", True), [])
    check(m.on_transcript(0.7, "   ", True), [])
    check(m.on_transcript(0.8, "world.", True), [])
    check(m.on_vad(1.0, False), [])
    check(m.tick(1.5), [R("Hello world.", 1.5)])


def test_R1_empty_final_not_last_final():
    m = TurnManager()
    m.on_vad(0.0, True)
    m.on_transcript(0.5, "Hi.", True)
    m.on_transcript(0.6, "  ", True)
    m.on_vad(1.0, False)
    check(m.tick(1.5), [R("Hi.", 1.5)])


def test_R1_internal_whitespace_kept():
    m = TurnManager()
    m.on_vad(0.0, True)
    m.on_transcript(0.5, "a  b.", True)
    m.on_vad(1.0, False)
    check(m.tick(1.5), [R("a  b.", 1.5)])


def test_R1_final_clears_partial():
    m = TurnManager()
    m.on_vad(0.0, True)
    m.on_transcript(0.5, "abc", False)
    m.on_transcript(0.6, "", True)
    m.on_vad(1.0, False)
    check(m.tick(100.0), [])


def test_R1_reply_text_is_finals_only():
    m = TurnManager()
    m.on_vad(0.0, True)
    m.on_transcript(0.5, "Hello.", True)
    m.on_transcript(0.8, "and", False)
    m.on_vad(1.0, False)
    check(m.tick(1.5), [R("Hello.", 1.5)])
    check(m.tick(100.0), [])


def test_R1_latest_partial_wins():
    m = TurnManager()
    m.on_vad(0.0, True)
    m.on_transcript(0.5, "hello th", False)
    m.on_transcript(0.8, " hello there ", False)
    m.on_vad(1.0, False)
    check(m.tick(4.0), [R("hello there", 4.0)])


# ---------------------------------------------------------------- R2

def test_R2_slow_silence_no_punctuation():
    m = TurnManager()
    m.on_vad(0.0, True)
    m.on_transcript(0.5, "so I was thinking", True)
    m.on_vad(1.0, False)
    check(m.tick(2.1), [])
    check(m.tick(2.2), [R("so I was thinking", 2.2)])


def test_R2_question_mark_trailing_space_fast():
    m = TurnManager()
    m.on_vad(0.0, True)
    m.on_transcript(0.5, "what?  ", True)
    m.on_vad(1.0, False)
    check(m.tick(1.5), [R("what?", 1.5)])


def test_R2_exclamation_fast():
    m = TurnManager()
    m.on_vad(0.0, True)
    m.on_transcript(0.5, "wow!", True)
    m.on_vad(1.0, False)
    check(m.tick(1.5), [R("wow!", 1.5)])


def test_R2_comma_slow():
    m = TurnManager()
    m.on_vad(0.0, True)
    m.on_transcript(0.5, "well,", True)
    m.on_vad(1.0, False)
    check(m.tick(2.1), [])
    check(m.tick(2.2), [R("well,", 2.2)])


def test_R2_quote_after_period_slow():
    m = TurnManager()
    m.on_vad(0.0, True)
    m.on_transcript(0.5, 'he said "no."', True)
    m.on_vad(1.0, False)
    check(m.tick(1.5), [])
    check(m.tick(2.2), [R('he said "no."', 2.2)])


def test_R2_last_final_decides():
    m = TurnManager()
    m.on_vad(0.0, True)
    m.on_transcript(0.3, "Hello.", True)
    m.on_transcript(0.6, "and then", True)
    m.on_vad(1.0, False)
    check(m.tick(1.5), [])
    check(m.tick(2.2), [R("Hello. and then", 2.2)])


def test_R2_custom_params():
    m = TurnManager(min_silence=0.2, slow_silence=0.4, max_wait=1.0, interrupt_min=0.1)
    m.on_vad(4.0, True)
    m.on_transcript(4.5, "ok", True)
    m.on_vad(5.0, False)
    check(m.tick(5.3), [])
    check(m.tick(5.4), [R("ok", 5.4)])


def test_R2_final_after_vad_off_uses_vad_off_time():
    m = TurnManager()
    m.on_vad(0.0, True)
    m.on_vad(1.0, False)
    check(m.on_transcript(1.2, "hi.", True), [])
    check(m.tick(1.49), [])
    check(m.tick(1.5), [R("hi.", 1.5)])


# ---------------------------------------------------------------- R3

def test_R3_partial_only_reply_after_max_wait():
    m = TurnManager()
    m.on_vad(0.0, True)
    m.on_transcript(0.5, "hello th", False)
    m.on_vad(1.0, False)
    check(m.tick(3.9), [])
    check(m.tick(4.0), [R("hello th", 4.0)])


def test_R3_partial_without_words_no_reply():
    m = TurnManager()
    m.on_vad(0.0, True)
    m.on_transcript(0.5, "hello", False)
    m.on_transcript(0.6, "...", False)
    m.on_vad(1.0, False)
    check(m.tick(100.0), [])


def test_R3_custom_max_wait():
    m = TurnManager(min_silence=0.2, slow_silence=0.4, max_wait=1.0, interrupt_min=0.1)
    m.on_vad(0.0, True)
    m.on_transcript(0.5, "um", False)
    m.on_vad(1.0, False)
    check(m.tick(1.9), [])
    check(m.tick(2.0), [R("um", 2.0)])


# ---------------------------------------------------------------- R4

def test_R4_late_final_fires_at_t():
    m = TurnManager()
    m.on_vad(0.0, True)
    m.on_vad(1.0, False)
    check(m.on_transcript(2.0, "hello.", True), [R("hello.", 2.0)])


def test_R4_due_exactly_t():
    m = TurnManager()
    m.on_vad(0.0, True)
    m.on_vad(1.0, False)
    check(m.on_transcript(1.5, "hello.", True), [R("hello.", 1.5)])


def test_R4_not_yet_due():
    m = TurnManager()
    m.on_vad(0.0, True)
    m.on_vad(1.0, False)
    check(m.on_transcript(1.4, "hello.", True), [])
    check(m.tick(1.5), [R("hello.", 1.5)])


def test_R4_slow_to_fast_switch_fires_now():
    m = TurnManager()
    m.on_vad(0.0, True)
    m.on_vad(1.0, False)
    check(m.on_transcript(1.2, "so", True), [])
    check(m.on_transcript(1.8, "yes.", True), [R("so yes.", 1.8)])


def test_R4_custom_params():
    m = TurnManager(min_silence=0.2, slow_silence=0.4, max_wait=1.0, interrupt_min=0.1)
    m.on_vad(4.0, True)
    m.on_vad(5.0, False)
    check(m.on_transcript(5.5, "done.", True), [R("done.", 5.5)])


# ---------------------------------------------------------------- R5

def test_R5_vad_on_cancels_and_restarts():
    m = TurnManager()
    m.on_vad(0.0, True)
    m.on_transcript(0.5, "hi.", True)
    m.on_vad(1.0, False)
    check(m.on_vad(1.3, True), [])
    check(m.tick(1.5), [])
    check(m.on_vad(2.0, False), [])
    check(m.tick(2.4), [])
    check(m.tick(2.5), [R("hi.", 2.5)])


def test_R5_buffer_kept_and_extended():
    m = TurnManager()
    m.on_vad(0.0, True)
    m.on_transcript(0.5, "hi.", True)
    m.on_vad(1.0, False)
    m.on_vad(1.3, True)
    m.on_transcript(1.6, "how are you", True)
    m.on_vad(2.0, False)
    check(m.tick(2.5), [])
    check(m.tick(3.2), [R("hi. how are you", 3.2)])


def test_R5_partial_kept_across_vad_on():
    m = TurnManager()
    m.on_vad(0.0, True)
    m.on_transcript(0.5, "um so", False)
    m.on_vad(1.0, False)
    m.on_vad(2.0, True)
    m.on_vad(2.5, False)
    check(m.tick(5.4), [])
    check(m.tick(5.5), [R("um so", 5.5)])


# ---------------------------------------------------------------- R6

def test_R6_cleared_after_reply():
    m = TurnManager()
    m.on_vad(0.0, True)
    m.on_vad(1.0, False)
    check(m.on_transcript(2.0, "hello.", True), [R("hello.", 2.0)])
    check(m.tick(100.0), [])
    m.on_vad(101.0, True)
    m.on_transcript(101.5, "next.", True)
    m.on_vad(102.0, False)
    check(m.tick(102.5), [R("next.", 102.5)])


def test_R6_partial_cleared_after_reply():
    m = TurnManager()
    m.on_vad(0.0, True)
    m.on_transcript(0.5, "Hello.", True)
    m.on_transcript(0.7, "and also", False)
    m.on_vad(1.0, False)
    check(m.tick(1.5), [R("Hello.", 1.5)])
    m.on_vad(2.0, True)
    m.on_vad(3.0, False)
    check(m.tick(100.0), [])


def test_R6_no_empty_reply():
    m = TurnManager()
    m.on_vad(0.0, True)
    m.on_transcript(0.5, "", True)
    m.on_transcript(0.6, "   ", True)
    m.on_vad(1.0, False)
    check(m.tick(100.0), [])


def test_R6_transcript_before_any_vad_counts():
    m = TurnManager()
    check(m.on_transcript(0.5, "hello.", True), [])
    m.on_vad(1.0, True)
    m.on_vad(2.0, False)
    check(m.tick(2.49), [])
    check(m.tick(2.5), [R("hello.", 2.5)])


def test_R6_partial_before_any_vad_counts():
    m = TurnManager()
    check(m.on_transcript(0.5, "hello", False), [])
    m.on_vad(1.0, True)
    m.on_vad(2.0, False)
    check(m.tick(4.99), [])
    check(m.tick(5.0), [R("hello", 5.0)])


# ---------------------------------------------------------------- B1

def test_B1_interrupt_after_interrupt_min():
    m = TurnManager()
    m.on_agent_audio(0.0, True)
    check(m.on_vad(1.0, True), [])
    check(m.tick(1.29), [])
    check(m.tick(1.3), [I(1.3)])
    check(m.tick(5.0), [])


def test_B1_cancel_by_vad_off():
    m = TurnManager()
    m.on_agent_audio(0.0, True)
    m.on_vad(1.0, True)
    check(m.on_vad(1.2, False), [])
    check(m.tick(5.0), [])


def test_B1_cancel_by_playback_stop():
    m = TurnManager()
    m.on_agent_audio(0.0, True)
    m.on_vad(1.0, True)
    check(m.on_agent_audio(1.2, False), [])
    check(m.tick(5.0), [])


def test_B1_restart_after_cancel():
    m = TurnManager()
    m.on_agent_audio(0.0, True)
    m.on_vad(1.0, True)
    m.on_vad(1.2, False)
    m.on_vad(2.0, True)
    check(m.tick(2.29), [])
    check(m.tick(2.3), [I(2.3)])


def test_B1_no_playback_no_interrupt():
    m = TurnManager()
    m.on_vad(1.0, True)
    check(m.tick(10.0), [])


def test_B1_custom_interrupt_min():
    m = TurnManager(min_silence=0.2, slow_silence=0.4, max_wait=1.0, interrupt_min=0.1)
    m.on_agent_audio(6.0, True)
    m.on_vad(6.5, True)
    check(m.tick(6.59), [])
    check(m.tick(6.6), [I(6.6)])


# ---------------------------------------------------------------- B5

def test_B5_audio_start_while_vad_on():
    m = TurnManager()
    m.on_vad(1.0, True)
    check(m.on_agent_audio(2.0, True), [])
    check(m.tick(2.29), [])
    check(m.tick(2.3), [I(2.3)])


# ---------------------------------------------------------------- B2

def test_B2_partial_interrupts_then_handled_normally():
    m = TurnManager()
    m.on_vad(0.0, True)
    m.on_vad(0.5, False)
    m.on_agent_audio(0.8, True)
    check(m.on_transcript(1.0, "wait stop", False), [I(1.0)])
    # partial remembered: due 0.5 + 3.0 = 3.5
    check(m.tick(3.49), [])
    check(m.tick(3.5), [R("wait stop", 3.5)])


def test_B2_earlier_than_timer():
    m = TurnManager()
    m.on_agent_audio(0.0, True)
    m.on_vad(1.0, True)
    check(m.on_transcript(1.1, "hold on", False), [I(1.1)])
    check(m.tick(1.3), [])
    check(m.tick(5.0), [])


def test_B2_timer_already_due():
    m = TurnManager()
    m.on_agent_audio(0.0, True)
    m.on_vad(1.0, True)
    check(m.on_transcript(1.5, "hold on", False), [I(1.3)])


def test_B2_final_interrupt_and_buffered():
    m = TurnManager()
    m.on_agent_audio(0.0, True)
    m.on_vad(0.1, True)
    check(m.on_transcript(0.2, "stop please.", True), [I(0.2)])
    m.on_vad(1.0, False)
    check(m.tick(1.5), [R("stop please.", 1.5)])


# ---------------------------------------------------------------- B3

def test_B3_backchannel_final_ignored():
    m = TurnManager()
    m.on_agent_audio(0.0, True)
    m.on_vad(1.0, True)
    check(m.on_transcript(1.1, "yeah.", True), [])
    check(m.on_vad(1.2, False), [])
    check(m.tick(10.0), [])


def test_B3_does_not_replace_partial():
    m = TurnManager()
    m.on_vad(0.0, True)
    m.on_transcript(0.5, "can you help", False)
    m.on_vad(0.6, False)
    m.on_agent_audio(1.0, True)
    check(m.on_transcript(1.5, "mm-hmm", False), [])
    check(m.tick(3.6), [R("can you help", 3.6)])


def test_B3_single_content_word_ignored():
    m = TurnManager()
    m.on_agent_audio(0.0, True)
    m.on_vad(0.1, True)
    check(m.on_transcript(0.2, "stop", True), [])
    m.on_vad(0.3, False)
    check(m.tick(10.0), [])


def test_B3_empty_final_does_not_clear_partial():
    m = TurnManager()
    m.on_vad(0.0, True)
    m.on_transcript(0.5, "tell me", False)
    m.on_vad(0.6, False)
    m.on_agent_audio(1.0, True)
    check(m.on_transcript(1.5, "", True), [])
    check(m.tick(3.6), [R("tell me", 3.6)])


def test_B3_ignored_final_does_not_trigger_reply():
    m = TurnManager()
    m.on_vad(0.0, True)
    m.on_vad(1.0, False)
    m.on_agent_audio(1.5, True)
    check(m.on_transcript(5.0, "okay.", True), [])
    check(m.tick(10.0), [])


# ---------------------------------------------------------------- B4

def test_B4_after_interrupt_single_word_handled():
    m = TurnManager()
    m.on_agent_audio(0.0, True)
    m.on_vad(0.1, True)
    check(m.on_transcript(0.2, "hold on", False), [I(0.2)])
    check(m.on_transcript(0.3, "ok.", True), [])
    check(m.on_vad(0.4, False), [])
    check(m.tick(0.9), [R("ok.", 0.9)])


def test_B4_one_interrupt_per_playback():
    m = TurnManager()
    m.on_agent_audio(0.0, True)
    m.on_vad(0.1, True)
    check(m.tick(0.4), [I(0.4)])
    m.on_vad(0.5, False)
    m.on_vad(0.6, True)
    check(m.on_transcript(0.7, "stop right now", False), [])
    check(m.tick(5.0), [])


def test_B4_new_playback_rearms_timer():
    m = TurnManager()
    m.on_agent_audio(0.0, True)
    m.on_vad(0.1, True)
    check(m.tick(0.4), [I(0.4)])
    check(m.on_agent_audio(1.0, False), [])
    check(m.on_agent_audio(2.0, True), [])
    check(m.tick(2.29), [])
    check(m.tick(2.3), [I(2.3)])


def test_B4_new_playback_rearms_transcript():
    m = TurnManager()
    m.on_agent_audio(0.0, True)
    check(m.on_transcript(0.5, "wait stop", False), [I(0.5)])
    m.on_agent_audio(1.0, False)
    m.on_agent_audio(2.0, True)
    check(m.on_transcript(2.5, "hang on", False), [I(2.5)])


def test_B4_after_playback_stops_transcripts_normal():
    m = TurnManager()
    m.on_vad(0.0, True)
    m.on_vad(0.1, False)
    m.on_agent_audio(0.2, True)
    m.on_agent_audio(0.5, False)
    check(m.on_transcript(1.0, "yeah.", True), [R("yeah.", 1.0)])
