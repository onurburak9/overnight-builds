"""Visible tests for turn_fsm (Spec T2). Expected values worked out by hand from SPEC.md.

Where the spec leaves something open (vad_off before any VAD event; whether a timer made due
by the event itself fires in the same call or the next one), tests are written so that every
reasonable reading passes.
"""
import pytest

R = "reply"
I = "interrupt"


def make(**kw):
    from turn_fsm import TurnManager
    return TurnManager(**kw)


def norm(actions):
    """Check shape and return a comparable list with rounded times."""
    assert isinstance(actions, list)
    out = []
    for a in actions:
        assert isinstance(a, tuple)
        if a[0] == R:
            assert len(a) == 3
            out.append((R, a[1], round(a[2], 9)))
        elif a[0] == I:
            assert len(a) == 2
            out.append((I, round(a[1], 9)))
        else:
            raise AssertionError("unknown action %r" % (a,))
    return out


def eq(actions, expected):
    assert norm(actions) == norm(expected)


def rep(text, at):
    return (R, text, at)


def intr(at):
    return (I, at)


# ---------------------------------------------------------------- E1


def test_E1_smaller_t_raises_equal_ok():
    m = make()
    eq(m.tick(5), [])
    with pytest.raises(ValueError):
        m.tick(4)
    eq(m.tick(5), [])


def test_E1_rejected_call_changes_nothing_vad():
    m = make()
    m.on_vad(0, True)
    m.on_transcript(0.5, "hi.", True)
    eq(m.on_vad(2, False), [])
    with pytest.raises(ValueError):
        m.on_vad(1.5, True)
    # the rejected VAD-on did not cancel the reply
    eq(m.tick(2.5), [rep("hi.", 2.5)])


def test_E1_every_method_checks_time():
    m = make()
    m.tick(3)
    with pytest.raises(ValueError):
        m.on_vad(2, True)
    with pytest.raises(ValueError):
        m.on_transcript(2, "hello there.", True)
    with pytest.raises(ValueError):
        m.on_agent_audio(2, True)
    eq(m.tick(100), [])


def test_E1_rejected_transcript_not_buffered():
    m = make()
    m.on_vad(0, True)
    m.on_vad(1, False)
    eq(m.tick(5), [])
    with pytest.raises(ValueError):
        m.on_transcript(4, "hello.", True)
    eq(m.tick(10), [])


def test_E1_rejected_call_fires_no_timers():
    m = make()
    m.on_vad(0, True)
    m.on_transcript(0.5, "hi.", True)
    m.on_vad(1, False)
    eq(m.tick(1.2), [])
    with pytest.raises(ValueError):
        m.tick(1.0)
    eq(m.tick(1.5), [rep("hi.", 1.5)])


# ---------------------------------------------------------------- A1 / A2


def test_A2_empty_ticks():
    m = make()
    eq(m.tick(0), [])
    eq(m.tick(0), [])


def test_A2_late_tick_at_is_due_time():
    m = make()
    m.on_vad(0, True)
    m.on_transcript(0.5, "hello.", True)
    m.on_vad(1, False)
    eq(m.tick(10), [rep("hello.", 1.5)])
    eq(m.tick(20), [])


def test_A2_timer_fires_on_ignored_event_call():
    m = make()
    m.on_vad(0, True)
    m.on_transcript(0.5, "hello.", True)
    m.on_vad(1, False)
    eq(m.on_vad(5, False), [rep("hello.", 1.5)])


def test_A2_timer_fires_before_vad_on_event():
    m = make()
    m.on_vad(0, True)
    m.on_transcript(0.5, "hi.", True)
    m.on_vad(1, False)
    eq(m.on_vad(1.5, True), [rep("hi.", 1.5)])


def test_A2_timer_fires_on_transcript_call():
    m = make()
    m.on_vad(0, True)
    m.on_transcript(0.5, "hi.", True)
    m.on_vad(1, False)
    eq(m.on_transcript(3, "and", False), [rep("hi.", 1.5)])


def test_A1_interrupt_before_reply_same_at():
    m = make()
    m.on_vad(0, True)
    m.on_vad(1, False)
    m.on_agent_audio(1.5, True)
    eq(m.on_transcript(2, "please stop now.", True),
       [intr(2), rep("please stop now.", 2)])


def test_A1_sorted_by_at_across_phases():
    m = make()
    m.on_vad(0, True)
    m.on_transcript(0.2, "hi.", True)
    m.on_vad(1, False)
    eq(m.on_agent_audio(1.1, True), [])
    eq(m.on_transcript(2, "hold on", False), [rep("hi.", 1.5), intr(2)])
    # partial handled normally: R3 from vad_off=1
    eq(m.tick(3.99), [])
    eq(m.tick(4), [rep("hold on", 4.0)])


def test_A1_return_types():
    m = make()
    m.on_agent_audio(0, True)
    m.on_vad(1, True)
    res = m.tick(2)
    assert isinstance(res, list)
    assert res == [("interrupt", pytest.approx(1.3))]
    assert isinstance(m.on_vad(2.5, False), list)
    assert isinstance(m.on_transcript(2.6, "x", False), list)
    assert isinstance(m.on_agent_audio(2.7, False), list)


# ---------------------------------------------------------------- E2


def test_E2_repeated_vad_ignored():
    m = make()
    m.on_vad(0, True)
    eq(m.on_vad(0.4, True), [])
    m.on_transcript(0.5, "hi.", True)
    m.on_vad(1, False)
    eq(m.on_vad(1.2, False), [])  # vad_off stays 1
    eq(m.tick(1.49), [])
    eq(m.tick(1.5), [rep("hi.", 1.5)])


def test_E2_vad_starts_off():
    m = make()
    eq(m.on_vad(0, False), [])  # same as initial state: ignored
    eq(m.on_vad(1, True), [])
    m.on_transcript(1.5, "hi.", True)
    eq(m.on_vad(2, False), [])
    eq(m.tick(2.49), [])
    eq(m.tick(2.5), [rep("hi.", 2.5)])


def test_E2_repeated_vad_on_does_not_restart_interrupt_timer():
    m = make()
    m.on_agent_audio(0, True)
    m.on_vad(1, True)
    eq(m.on_vad(1.2, True), [])
    eq(m.tick(1.3), [intr(1.3)])


def test_E2_agent_audio_starts_not_playing():
    m = make()
    # not playing: a short backchannel is not ignored, it becomes a reply
    m.on_vad(0, True)
    m.on_transcript(0.5, "yeah", True)
    m.on_vad(1, False)
    eq(m.tick(2.2), [rep("yeah", 2.2)])


def test_E2_audio_off_when_not_playing_is_noop():
    m = make()
    eq(m.on_agent_audio(0, False), [])
    m.on_vad(1, True)
    eq(m.tick(5), [])


# ---------------------------------------------------------------- W1 / W2


def test_W1_punctuation_only_partial_has_no_words():
    m = make()
    m.on_vad(0, True)
    m.on_transcript(0.5, " , ? ", False)
    m.on_vad(1, False)
    eq(m.tick(10), [])


def test_W1_strip_and_lowercase_backchannel():
    m = make()
    m.on_vad(0, True)
    m.on_vad(0.1, False)
    m.on_agent_audio(0.2, True)
    eq(m.on_transcript(1, "Okay!! ...right?", True), [])
    eq(m.on_transcript(1.5, "Mm-hmm, OK.", False), [])
    eq(m.on_transcript(2, "No, no.", False), [intr(2)])


def test_W1_only_listed_chars_stripped():
    m = make()
    m.on_vad(0, True)
    m.on_vad(0.1, False)
    m.on_agent_audio(0.2, True)
    eq(m.on_transcript(1, "uh,huh yeah", False), [])  # one content word
    eq(m.on_transcript(2, "'okay' 'sure'", False), [intr(2)])  # quotes kept


def test_W1_inner_punctuation_kept():
    m = make()
    m.on_vad(0, True)
    m.on_vad(0.1, False)
    m.on_agent_audio(0.2, True)
    # "o.k" is not "ok" -> content word; "yeah" backchannel -> 1 content word
    eq(m.on_transcript(1, "o.k yeah", False), [])


@pytest.mark.parametrize("word", ["yeah", "uh-huh", "mm-hmm", "ok", "okay", "right", "sure"])
def test_W2_each_backchannel_word(word):
    m = make()
    m.on_vad(0, True)
    m.on_vad(0.1, False)
    m.on_agent_audio(0.2, True)
    eq(m.on_transcript(1, word + " " + word.upper() + "!", True), [])
    eq(m.on_transcript(1.5, "hello " + word, False), [])
    m.on_agent_audio(2, False)
    eq(m.tick(10), [])


def test_W2_two_content_words_interrupt():
    m = make()
    m.on_vad(0, True)
    m.on_vad(0.1, False)
    m.on_agent_audio(0.2, True)
    eq(m.on_transcript(1, "yeah no wait", False), [intr(1)])


# ---------------------------------------------------------------- R1


def test_R1_join_strip_and_empty_final():
    m = make()
    m.on_vad(0, True)
    m.on_transcript(0.2, "  Hello there ", True)
    m.on_transcript(0.3, "", True)
    m.on_transcript(0.4, "how are you?", True)
    m.on_vad(2, False)
    eq(m.tick(2.49), [])
    eq(m.tick(2.5), [rep("Hello there how are you?", 2.5)])


def test_R1_final_clears_partial():
    m = make()
    m.on_vad(0, True)
    m.on_transcript(0.2, "turn", False)
    m.on_transcript(0.4, "turn left.", True)
    m.on_vad(1, False)
    eq(m.tick(1.5), [rep("turn left.", 1.5)])
    eq(m.tick(10), [])


def test_R1_latest_partial_wins_stripped():
    m = make()
    m.on_vad(0, True)
    m.on_transcript(0.2, "turn", False)
    m.on_transcript(0.4, "  turn right  ", False)
    m.on_vad(1, False)
    eq(m.tick(3.99), [])
    eq(m.tick(4.0), [rep("turn right", 4.0)])


def test_R1_partial_not_in_buffer_reply():
    m = make()
    m.on_vad(0, True)
    m.on_transcript(0.2, "hello.", True)
    m.on_transcript(0.4, "and", False)
    m.on_vad(1, False)
    eq(m.tick(1.5), [rep("hello.", 1.5)])
    eq(m.tick(10), [])


def test_R1_punctuation_only_final_is_text():
    m = make()
    m.on_vad(0, True)
    m.on_transcript(0.5, "?", True)
    m.on_vad(1, False)
    eq(m.tick(1.5), [rep("?", 1.5)])


# ---------------------------------------------------------------- R2


def test_R2_min_silence_question():
    m = make()
    m.on_vad(0, True)
    eq(m.on_transcript(0.5, "What time is it?", True), [])
    eq(m.on_vad(1, False), [])
    eq(m.tick(1.49), [])
    eq(m.tick(1.5), [rep("What time is it?", 1.5)])


def test_R2_min_silence_exclamation():
    m = make()
    m.on_vad(0, True)
    m.on_transcript(0.5, "Great!", True)
    m.on_vad(1, False)
    eq(m.tick(1.5), [rep("Great!", 1.5)])


def test_R2_slow_silence():
    m = make()
    m.on_vad(0, True)
    m.on_transcript(0.5, "so I was thinking", True)
    m.on_vad(1, False)
    eq(m.tick(1.5), [])
    eq(m.tick(2.19), [])
    eq(m.tick(2.2), [rep("so I was thinking", 2.2)])


def test_R2_comma_is_slow():
    m = make()
    m.on_vad(0, True)
    m.on_transcript(0.5, "well,", True)
    m.on_vad(1, False)
    eq(m.tick(1.5), [])
    eq(m.tick(2.2), [rep("well,", 2.2)])


def test_R2_last_final_decides():
    m = make()
    m.on_vad(0, True)
    m.on_transcript(0.2, "I think.", True)
    m.on_transcript(0.4, "maybe", True)
    m.on_vad(1, False)
    eq(m.tick(1.5), [])
    eq(m.tick(2.2), [rep("I think. maybe", 2.2)])


def test_R2_trailing_whitespace_stripped_before_check():
    m = make()
    m.on_vad(0, True)
    m.on_transcript(0.5, "ok?  ", True)
    m.on_vad(1, False)
    eq(m.tick(1.5), [rep("ok?", 1.5)])


def test_R2_buffer_wins_over_partial():
    m = make()
    m.on_vad(0, True)
    m.on_transcript(0.5, "so", True)
    m.on_transcript(0.7, "and then", False)
    m.on_vad(1, False)
    eq(m.tick(4), [rep("so", 2.2)])
    eq(m.tick(10), [])


def test_R2_custom_params():
    m = make(min_silence=0.25, slow_silence=0.75, max_wait=2.0)
    m.on_vad(0, True)
    m.on_transcript(0.5, "yes.", True)
    m.on_vad(1, False)
    eq(m.tick(1.24), [])
    eq(m.tick(1.25), [rep("yes.", 1.25)])
    m.on_vad(2, True)
    m.on_transcript(2.5, "um", True)
    m.on_vad(3, False)
    eq(m.tick(3.74), [])
    eq(m.tick(3.75), [rep("um", 3.75)])
    m.on_vad(4, True)
    m.on_transcript(4.5, "go", False)
    m.on_vad(5, False)
    eq(m.tick(6.99), [])
    eq(m.tick(7), [rep("go", 7.0)])


def test_R2_final_while_vad_on_never_replies():
    m = make()
    m.on_vad(0, True)
    m.on_transcript(0.5, "hi.", True)
    eq(m.tick(10), [])


def test_R2_zero_min_silence():
    m = make(min_silence=0)
    m.on_vad(0, True)
    m.on_transcript(0.5, "hi.", True)
    res = norm(m.on_vad(1, False)) + norm(m.tick(1))
    assert res == norm([rep("hi.", 1)])


# ---------------------------------------------------------------- R3


def test_R3_partial_only():
    m = make()
    m.on_vad(0, True)
    m.on_transcript(0.5, "turn left", False)
    m.on_vad(1, False)
    eq(m.tick(3.99), [])
    eq(m.tick(4.0), [rep("turn left", 4.0)])
    eq(m.tick(10), [])


def test_R3_backchannel_partial_counts_when_not_playing():
    m = make()
    m.on_vad(0, True)
    m.on_transcript(0.5, "yeah", False)
    m.on_vad(1, False)
    eq(m.tick(4.0), [rep("yeah", 4.0)])


def test_R3_empty_partial_replaces_and_never_replies():
    m = make()
    m.on_vad(0, True)
    m.on_transcript(0.5, "turn left", False)
    m.on_transcript(0.6, "  ", False)
    m.on_vad(1, False)
    eq(m.tick(10), [])


def test_R3_late_partial_fires():
    m = make()
    m.on_vad(0, True)
    m.on_vad(1, False)
    res = norm(m.on_transcript(5, "hello there", False)) + norm(m.tick(5))
    assert len(res) == 1
    assert res[0][0] == R and res[0][1] == "hello there"
    assert 4.0 <= res[0][2] <= 5.0


# ---------------------------------------------------------------- R4


def test_R4_late_final_fires_at_t():
    m = make()
    m.on_vad(0, True)
    m.on_vad(1, False)
    eq(m.on_transcript(2, "ok then.", True), [rep("ok then.", 2)])


def test_R4_boundary_equal():
    m = make()
    m.on_vad(0, True)
    m.on_vad(1, False)
    eq(m.on_transcript(1.5, "hi.", True), [rep("hi.", 1.5)])


def test_R4_not_yet_due_slow():
    m = make()
    m.on_vad(0, True)
    m.on_vad(1, False)
    eq(m.on_transcript(2, "hmm", True), [])
    eq(m.tick(2.19), [])
    eq(m.tick(2.2), [rep("hmm", 2.2)])


def test_R4_new_final_shortens_wait():
    m = make()
    m.on_vad(0, True)
    m.on_transcript(0.5, "well", True)
    m.on_vad(1, False)
    eq(m.on_transcript(1.8, "bye.", True), [rep("well bye.", 1.8)])
    eq(m.tick(10), [])


def test_R4_after_reply_uses_last_vad_off():
    m = make()
    m.on_vad(0, True)
    m.on_transcript(0.5, "a.", True)
    m.on_vad(1, False)
    eq(m.tick(1.5), [rep("a.", 1.5)])
    eq(m.tick(100), [])
    eq(m.on_transcript(101, "b.", True), [rep("b.", 101)])


# ---------------------------------------------------------------- R5


def test_R5_vad_on_cancels_and_recomputes():
    m = make()
    m.on_vad(0, True)
    m.on_transcript(0.5, "hi.", True)
    m.on_vad(1, False)
    eq(m.on_vad(1.4, True), [])
    eq(m.tick(5), [])
    eq(m.on_vad(5, False), [])
    eq(m.tick(5.49), [])
    eq(m.tick(5.5), [rep("hi.", 5.5)])


def test_R5_buffer_kept_and_extended():
    m = make()
    m.on_vad(0, True)
    m.on_transcript(0.5, "hi.", True)
    m.on_vad(1, False)
    m.on_vad(1.2, True)
    m.on_transcript(1.6, "I need help", True)
    m.on_vad(2, False)
    eq(m.tick(2.5), [])
    eq(m.tick(3.2), [rep("hi. I need help", 3.2)])


def test_R5_partial_kept():
    m = make()
    m.on_vad(0, True)
    m.on_transcript(0.5, "book a", False)
    m.on_vad(1, False)
    m.on_vad(2, True)
    eq(m.tick(4), [])
    m.on_vad(5, False)
    eq(m.tick(7.99), [])
    eq(m.tick(8), [rep("book a", 8.0)])


# ---------------------------------------------------------------- R6


def test_R6_cleared_after_reply():
    m = make()
    m.on_vad(0, True)
    m.on_transcript(0.5, "one.", True)
    m.on_vad(1, False)
    eq(m.tick(1.5), [rep("one.", 1.5)])
    m.on_vad(2, True)
    m.on_transcript(2.5, "two.", True)
    m.on_vad(3, False)
    eq(m.tick(3.5), [rep("two.", 3.5)])


def test_R6_empty_finals_never_reply():
    m = make()
    m.on_vad(0, True)
    m.on_transcript(0.5, "", True)
    m.on_transcript(0.6, "   ", True)
    m.on_vad(1, False)
    eq(m.tick(10), [])


def test_R6_transcript_before_first_vad():
    m = make()
    eq(m.on_transcript(0.2, "hello.", True), [])
    res = norm(m.tick(10))
    assert len(res) == 1
    assert res[0][0] == R and res[0][1] == "hello."
    assert res[0][2] <= 10
    eq(m.tick(20), [])


def test_R6_partial_before_first_vad():
    m = make()
    m.on_transcript(0.2, "hello there", False)
    res = norm(m.tick(50))
    assert len(res) == 1
    assert res[0][0] == R and res[0][1] == "hello there"


# ---------------------------------------------------------------- B1


def test_B1_basic_interrupt():
    m = make()
    m.on_agent_audio(0, True)
    eq(m.on_vad(1, True), [])
    eq(m.tick(1.29), [])
    eq(m.tick(1.3), [intr(1.3)])


def test_B1_late_tick_at_is_due():
    m = make()
    m.on_agent_audio(0, True)
    m.on_vad(1, True)
    eq(m.tick(5), [intr(1.3)])


def test_B1_cancelled_by_vad_off():
    m = make()
    m.on_agent_audio(0, True)
    m.on_vad(1, True)
    eq(m.on_vad(1.2, False), [])
    eq(m.tick(5), [])


def test_B1_cancelled_by_playback_stop():
    m = make()
    m.on_agent_audio(0, True)
    m.on_vad(1, True)
    eq(m.on_agent_audio(1.1, False), [])
    eq(m.tick(5), [])


def test_B1_due_fires_before_vad_off():
    m = make()
    m.on_agent_audio(0, True)
    m.on_vad(1, True)
    eq(m.on_vad(1.3, False), [intr(1.3)])


def test_B1_due_fires_before_playback_stop():
    m = make()
    m.on_agent_audio(0, True)
    m.on_vad(1, True)
    eq(m.on_agent_audio(1.3, False), [intr(1.3)])


def test_B1_restart_on_new_vad_on():
    m = make()
    m.on_agent_audio(0, True)
    m.on_vad(1, True)
    m.on_vad(1.1, False)
    eq(m.on_vad(2, True), [])
    eq(m.tick(2.29), [])
    eq(m.tick(2.3), [intr(2.3)])


def test_B1_no_interrupt_when_not_playing():
    m = make()
    m.on_vad(1, True)
    eq(m.tick(10), [])


def test_B1_zero_interrupt_min():
    m = make(interrupt_min=0)
    m.on_agent_audio(0, True)
    res = norm(m.on_vad(1, True)) + norm(m.tick(1))
    assert res == norm([intr(1)])


# ---------------------------------------------------------------- B2


def test_B2_partial_interrupts_then_handled_normally():
    m = make()
    m.on_vad(0, True)
    m.on_vad(0.5, False)
    m.on_agent_audio(0.6, True)
    eq(m.on_transcript(1, "wait stop", False), [intr(1)])
    eq(m.tick(3.49), [])
    eq(m.tick(3.5), [rep("wait stop", 3.5)])


def test_B2_final_interrupts_then_buffered():
    m = make()
    m.on_agent_audio(0, True)
    m.on_vad(0.1, True)
    m.on_vad(0.2, False)
    eq(m.on_transcript(0.3, "hold on", True), [intr(0.3)])
    eq(m.tick(1.39), [])
    eq(m.tick(1.4), [rep("hold on", 1.4)])


def test_B2_earlier_b1_wins():
    m = make()
    m.on_agent_audio(0, True)
    m.on_vad(0.8, True)  # B1 due 1.1
    eq(m.on_transcript(1.0, "hold on", False), [intr(1.0)])
    eq(m.tick(1.1), [])
    eq(m.tick(5), [])


def test_B2_b1_already_due_fires_once():
    m = make()
    m.on_agent_audio(0, True)
    m.on_vad(1, True)  # B1 due 1.3
    # timer fires first (at 1.3); transcript then does not interrupt again
    eq(m.on_transcript(2, "hold on please", True), [intr(1.3)])
    m.on_vad(3, False)
    eq(m.tick(4.2), [rep("hold on please", 4.2)])


def test_B2_with_vad_on_does_not_reply_yet():
    m = make()
    m.on_agent_audio(0, True)
    m.on_vad(1, True)
    eq(m.on_transcript(1.1, "stop talking", False), [intr(1.1)])
    eq(m.tick(10), [])


# ---------------------------------------------------------------- B3


def test_B3_backchannel_ignored_final_and_partial():
    m = make()
    m.on_agent_audio(0, True)
    m.on_vad(0.5, True)
    eq(m.on_transcript(0.6, "yeah okay", True), [])
    eq(m.on_transcript(0.7, "uh-huh, right?", False), [])
    eq(m.on_vad(0.75, False), [])
    eq(m.on_agent_audio(1, False), [])
    eq(m.tick(10), [])


def test_B3_one_content_word_ignored():
    m = make()
    m.on_vad(0, True)
    m.on_vad(0.1, False)
    m.on_agent_audio(0.2, True)
    eq(m.on_transcript(1, "yeah sure thing", True), [])
    m.on_agent_audio(2, False)
    eq(m.tick(10), [])


def test_B3_does_not_replace_partial():
    m = make()
    m.on_vad(0, True)
    m.on_transcript(0.5, "book a", False)
    m.on_agent_audio(0.6, True)
    eq(m.on_transcript(0.7, "ok", False), [])
    eq(m.on_vad(0.8, False), [])
    eq(m.on_agent_audio(1, False), [])
    eq(m.tick(3.79), [])
    eq(m.tick(3.8), [rep("book a", 3.8)])


def test_B3_ignored_final_does_not_clear_partial():
    m = make()
    m.on_vad(0, True)
    m.on_transcript(0.5, "book a", False)
    m.on_agent_audio(0.6, True)
    eq(m.on_transcript(0.7, "sure", True), [])
    m.on_vad(0.8, False)
    m.on_agent_audio(1, False)
    eq(m.tick(3.8), [rep("book a", 3.8)])


# ---------------------------------------------------------------- B4


def test_B4_once_per_playback():
    m = make()
    m.on_agent_audio(0, True)
    m.on_vad(1, True)
    eq(m.tick(1.3), [intr(1.3)])
    m.on_vad(2, False)
    m.on_vad(3, True)
    eq(m.tick(10), [])


def test_B4_new_playback_can_interrupt_again():
    m = make()
    m.on_agent_audio(0, True)
    m.on_vad(1, True)
    eq(m.tick(1.3), [intr(1.3)])
    m.on_vad(2, False)
    m.on_vad(3, True)
    eq(m.tick(10), [])
    eq(m.on_agent_audio(10, False), [])
    eq(m.on_agent_audio(11, True), [])  # VAD on since 3 -> B5 from 11
    eq(m.tick(11.29), [])
    eq(m.tick(11.3), [intr(11.3)])


def test_B4_after_interrupt_transcripts_normal():
    m = make()
    m.on_agent_audio(0, True)
    m.on_vad(0, True)
    eq(m.tick(0.3), [intr(0.3)])
    eq(m.on_transcript(0.5, "yeah", True), [])
    eq(m.on_vad(1, False), [])
    eq(m.tick(2.19), [])
    eq(m.tick(2.2), [rep("yeah", 2.2)])


def test_B4_after_interrupt_no_second_b2():
    m = make()
    m.on_vad(0, True)
    m.on_vad(0.1, False)
    m.on_agent_audio(0.2, True)
    eq(m.on_transcript(1, "stop that", False), [intr(1)])
    eq(m.on_transcript(1.5, "stop that now", False), [])


def test_B4_repeated_audio_true_not_new_playback():
    m = make()
    m.on_agent_audio(0, True)
    m.on_vad(1, True)
    eq(m.on_agent_audio(1.2, True), [])
    eq(m.tick(1.3), [intr(1.3)])
    eq(m.on_agent_audio(1.5, True), [])
    eq(m.tick(10), [])


def test_B4_after_playback_stops_short_transcript_normal():
    m = make()
    m.on_vad(0, True)
    m.on_vad(0.1, False)
    m.on_agent_audio(0.2, True)
    m.on_agent_audio(0.5, False)
    m.on_vad(1, True)
    eq(m.on_transcript(1.2, "ok", True), [])
    m.on_vad(2, False)
    eq(m.tick(3.2), [rep("ok", 3.2)])


# ---------------------------------------------------------------- B5


def test_B5_playback_starts_while_vad_on():
    m = make()
    m.on_vad(0, True)
    eq(m.on_agent_audio(2, True), [])
    eq(m.tick(2.29), [])
    eq(m.tick(2.3), [intr(2.3)])


def test_B5_reply_and_interrupt_independent():
    m = make()
    m.on_agent_audio(0, True)
    eq(m.on_vad(1, True), [])
    eq(m.tick(1.3), [intr(1.3)])
    eq(m.on_transcript(1.4, "tell me more.", True), [])
    eq(m.on_vad(2, False), [])
    eq(m.tick(2.49), [])
    eq(m.tick(2.5), [rep("tell me more.", 2.5)])


# ---------------------------------------------------------------- fixer additions


def test_A2_float_sum_boundary_is_inclusive():
    m = make()
    m.on_agent_audio(0, True)
    m.on_vad(1.1, True)
    assert m.tick(1.4) == [("interrupt", 1.4)]


def test_E1_nan_rejected():
    m = make()
    with pytest.raises(ValueError):
        m.tick(float("nan"))
    m.tick(5)
    with pytest.raises(ValueError):
        m.tick(4)
