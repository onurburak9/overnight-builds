"""Hidden acceptance suite for T2. Test names start with the spec clause id they check."""
import pytest
from turn_fsm import TurnManager


def norm(acts):
    out = []
    for a in acts:
        if a[0] == "reply":
            out.append(("reply", a[1], round(a[2], 6)))
        else:
            out.append(("interrupt", round(a[1], 6)))
    return out


@pytest.fixture
def m():
    return TurnManager()


def test_R2_punctuated_reply_at_min_silence(m):
    m.on_vad(0.0, True)
    m.on_transcript(1.0, "What time is it?", True)
    assert m.on_vad(1.2, False) == []
    assert m.tick(1.6) == []
    assert norm(m.tick(1.7)) == [("reply", "What time is it?", 1.7)]


def test_R2_unpunctuated_uses_slow_silence(m):
    m.on_vad(0.0, True)
    m.on_transcript(1.0, "book me a table for", True)
    m.on_vad(1.0, False)
    assert m.tick(1.5) == []
    assert m.tick(2.19) == []
    assert norm(m.tick(5.0)) == [("reply", "book me a table for", 2.2)]


def test_A2_inclusive_timer(m):
    m.on_vad(0.0, True)
    m.on_transcript(0.5, "hi.", True)
    m.on_vad(1.0, False)
    assert norm(m.tick(1.5)) == [("reply", "hi.", 1.5)]


def test_A1_at_is_due_time_not_call_time(m):
    m.on_vad(0.0, True)
    m.on_transcript(0.5, "hello.", True)
    m.on_vad(1.0, False)
    assert norm(m.on_transcript(9.0, "", False)) == [("reply", "hello.", 1.5)]


def test_R1_join_finals(m):
    m.on_vad(0.0, True)
    m.on_transcript(0.5, "  I want ", True)
    m.on_transcript(0.9, "", True)
    m.on_transcript(1.2, "two tacos.  ", True)
    m.on_vad(1.5, False)
    assert norm(m.tick(3.0)) == [("reply", "I want two tacos.", 2.0)]


def test_R2_last_final_decides_silence(m):
    m.on_vad(0.0, True)
    m.on_transcript(0.5, "Hi.", True)
    m.on_transcript(0.8, "so about the order", True)
    m.on_vad(1.0, False)
    assert m.tick(1.6) == []
    assert norm(m.tick(2.2)) == [("reply", "Hi. so about the order", 2.2)]


def test_R4_late_final_fires_at_t(m):
    m.on_vad(0.0, True)
    m.on_vad(1.0, False)
    assert m.tick(2.0) == []
    assert norm(m.on_transcript(2.5, "Cancel it.", True)) == [("reply", "Cancel it.", 2.5)]


def test_R4_late_final_not_yet_due(m):
    m.on_vad(0.0, True)
    m.on_vad(1.0, False)
    assert m.on_transcript(1.2, "Cancel it.", True) == []
    assert norm(m.tick(1.5)) == [("reply", "Cancel it.", 1.5)]


def test_R5_speech_resumes_cancels(m):
    m.on_vad(0.0, True)
    m.on_transcript(0.5, "I need", True)
    m.on_vad(1.0, False)
    m.on_vad(1.5, True)
    assert m.tick(3.0) == []
    m.on_transcript(3.1, "a refund.", True)
    m.on_vad(3.2, False)
    assert norm(m.tick(10)) == [("reply", "I need a refund.", 3.7)]


def test_R3_partial_only_waits_max_wait(m):
    m.on_vad(0.0, True)
    m.on_transcript(0.4, "hello there", False)
    m.on_vad(1.0, False)
    assert m.tick(3.9) == []
    assert norm(m.tick(4.5)) == [("reply", "hello there", 4.0)]


def test_R3_latest_partial_wins(m):
    m.on_vad(0.0, True)
    m.on_transcript(0.4, "hel", False)
    m.on_transcript(0.6, " hello world ", False)
    m.on_vad(1.0, False)
    assert norm(m.tick(4.0)) == [("reply", "hello world", 4.0)]


def test_R1_final_clears_partial(m):
    m.on_vad(0.0, True)
    m.on_transcript(0.4, "something", False)
    m.on_transcript(0.5, "", True)
    m.on_vad(1.0, False)
    assert m.tick(10.0) == []


def test_R3_partial_without_words_no_reply(m):
    m.on_vad(0.0, True)
    m.on_transcript(0.4, " ... ", False)
    m.on_vad(1.0, False)
    assert m.tick(10.0) == []


def test_R6_cleared_after_reply(m):
    m.on_vad(0.0, True)
    m.on_transcript(0.5, "One.", True)
    m.on_vad(1.0, False)
    assert len(m.tick(2.0)) == 1
    assert m.tick(20.0) == []
    m.on_vad(21.0, True)
    m.on_transcript(21.5, "Two.", True)
    m.on_vad(22.0, False)
    assert norm(m.tick(23.0)) == [("reply", "Two.", 22.5)]


def test_R6_no_vad_events(m):
    assert norm(m.on_transcript(2.0, "Hi there!", True)) == [("reply", "Hi there!", 2.0)]


def test_R6_no_vad_unpunctuated(m):
    assert m.on_transcript(0.5, "hi there", True) == []
    assert norm(m.tick(1.3)) == [("reply", "hi there", 1.2)]


def test_E1_time_backwards(m):
    m.tick(5.0)
    with pytest.raises(ValueError):
        m.on_vad(4.0, True)
    with pytest.raises(ValueError):
        m.on_transcript(4.9, "x", True)
    # the failed calls changed nothing
    assert norm(m.on_transcript(5.0, "ok go.", True)) == [("reply", "ok go.", 5.0)]
    assert m.tick(5.0) == []


def test_E1_equal_time_ok(m):
    m.tick(1.0)
    m.on_vad(1.0, True)
    m.on_vad(1.0, False)


def test_E2_repeated_vad_ignored(m):
    m.on_vad(0.0, True)
    m.on_transcript(0.5, "Hi.", True)
    m.on_vad(1.0, False)
    m.on_vad(1.3, False)  # ignored: vad_off stays 1.0
    assert norm(m.tick(1.5)) == [("reply", "Hi.", 1.5)]


def test_E2_repeated_vad_on_keeps_start(m):
    m.on_agent_audio(0.0, True)
    m.on_vad(1.0, True)
    m.on_vad(1.2, True)
    assert norm(m.tick(1.3)) == [("interrupt", 1.3)]


def test_B1_vad_barge_in(m):
    m.on_agent_audio(0.0, True)
    m.on_vad(2.0, True)
    assert m.tick(2.29) == []
    assert norm(m.tick(2.4)) == [("interrupt", 2.3)]


def test_B1_short_blip_no_interrupt(m):
    m.on_agent_audio(0.0, True)
    m.on_vad(2.0, True)
    assert m.on_vad(2.2, False) == []
    assert m.tick(5.0) == []


def test_B1_playback_stop_cancels(m):
    m.on_agent_audio(0.0, True)
    m.on_vad(2.0, True)
    assert m.on_agent_audio(2.1, False) == []
    assert m.tick(5.0) == []


def test_B5_vad_already_on_when_playback_starts(m):
    m.on_vad(0.0, True)
    m.on_agent_audio(1.0, True)
    assert m.tick(1.29) == []
    assert norm(m.tick(1.3)) == [("interrupt", 1.3)]


def test_B2_words_interrupt_immediately(m):
    m.on_agent_audio(0.0, True)
    m.on_vad(1.0, True)
    assert norm(m.on_transcript(1.1, "wait stop", False)) == [("interrupt", 1.1)]
    assert m.tick(2.0) == []  # one interrupt per playback


def test_B2_transcript_then_counts_as_turn(m):
    m.on_agent_audio(0.0, True)
    m.on_vad(1.0, True)
    m.on_transcript(1.1, "No, the other one.", True)
    m.on_vad(1.5, False)
    m.on_agent_audio(1.6, False)
    assert norm(m.tick(3.0)) == [("reply", "No, the other one.", 2.0)]


def test_B3_backchannel_ignored(m):
    m.on_agent_audio(0.0, True)
    m.on_vad(1.0, True)
    assert m.on_transcript(1.1, "yeah, okay", True) == []
    assert m.on_vad(1.2, False) == []
    m.on_agent_audio(3.0, False)
    assert m.tick(10.0) == []


def test_B3_one_content_word_ignored(m):
    m.on_agent_audio(0.0, True)
    m.on_transcript(1.0, "Right, cool.", True)
    m.on_agent_audio(2.0, False)
    assert m.tick(10.0) == []


def test_W2_backchannel_mixed_counts_content(m):
    m.on_agent_audio(0.0, True)
    assert norm(m.on_transcript(1.0, "uh-huh mm-hmm sure wait what", False)) == [("interrupt", 1.0)]


def test_W1_punctuation_only_not_words(m):
    m.on_agent_audio(0.0, True)
    assert m.on_transcript(1.0, "hey ... !", False) == []


def test_B4_after_interrupt_transcripts_normal(m):
    m.on_agent_audio(0.0, True)
    m.on_vad(1.0, True)
    m.tick(1.3)
    assert m.on_transcript(1.4, "yeah", True) == []
    m.on_vad(1.6, False)
    assert norm(m.tick(3.0)) == [("reply", "yeah", 2.8)]


def test_B4_new_playback_can_interrupt_again(m):
    m.on_agent_audio(0.0, True)
    m.on_vad(1.0, True)
    assert len(m.tick(1.5)) == 1
    m.on_vad(1.6, False)
    m.on_agent_audio(1.7, False)
    m.on_agent_audio(5.0, True)
    m.on_vad(6.0, True)
    assert norm(m.tick(7.0)) == [("interrupt", 6.3)]


def test_A1_ignored_transcript_then_vad_interrupt():
    m2 = TurnManager(min_silence=0.5, interrupt_min=0.5)
    m2.on_agent_audio(0.0, True)
    m2.on_vad(0.0, True)
    m2.on_transcript(0.1, "a", True)  # ignored (1 content word)
    assert norm(m2.tick(0.6)) == [("interrupt", 0.5)]


def test_A2_timer_fires_before_event_at_same_time(m):
    m.on_vad(0.0, True)
    m.on_transcript(0.2, "Hi.", True)
    m.on_vad(1.0, False)
    assert norm(m.on_vad(1.5, True)) == [("reply", "Hi.", 1.5)]


def test_A1_interrupt_before_reply_same_at():
    m = TurnManager()
    m.on_vad(0.0, True)
    m.on_vad(1.0, False)
    m.on_agent_audio(2.0, True)
    # VAD is off, so the final's due time (1.0 + 0.5) has passed: reply at t; the 2 content
    # words also interrupt the playback at t. Interrupt comes first.
    assert norm(m.on_transcript(3.0, "Stop please.", True)) == [("interrupt", 3.0), ("reply", "Stop please.", 3.0)]


def test_A1_both_due_sorted():
    m = TurnManager(min_silence=0.5, interrupt_min=0.3)
    m.on_vad(0.0, True)
    m.on_transcript(0.1, "Book it.", True)
    m.on_vad(0.2, False)          # reply due 0.7
    m.on_agent_audio(0.3, True)
    m.on_vad(0.35, True)          # cancels reply, interrupt due 0.65
    m.on_vad(0.66, False)         # interrupt fired at 0.65 (inclusive, before vad off)
    acts = m.tick(5.0)            # reply due 0.66 + 0.5 = 1.16
    assert norm(acts) == [("reply", "Book it.", 1.16)]


def test_custom_params():
    m = TurnManager(min_silence=0.2, slow_silence=0.4, max_wait=1.0, interrupt_min=0.1)
    m.on_vad(0.0, True)
    m.on_transcript(0.1, "go", True)
    m.on_vad(0.2, False)
    assert norm(m.tick(1.0)) == [("reply", "go", 0.6)]
