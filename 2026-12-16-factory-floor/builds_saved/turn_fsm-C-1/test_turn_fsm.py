import pytest
from turn_fsm import TurnManager, words


def test_words():
    assert words("  Yeah, OK...  uh-huh! ") == ["yeah", "ok", "uh-huh"]


def test_backwards_time():
    m = TurnManager()
    m.tick(2.0)
    with pytest.raises(ValueError):
        m.tick(1.0)
    assert m.tick(2.0) == []


def test_basic_reply_fast_and_slow():
    m = TurnManager()
    m.on_vad(0.0, True)
    m.on_transcript(1.0, "hello there.", True)
    assert m.on_vad(1.2, False) == []
    assert m.tick(1.69) == []
    assert m.tick(1.7) == [("reply", "hello there.", 1.7)]
    m.on_vad(2.0, True)
    m.on_transcript(2.5, " so um ", True)
    m.on_vad(3.0, False)
    assert m.tick(4.2) == [("reply", "so um", pytest.approx(4.2))]


def test_vad_on_cancels_and_join():
    m = TurnManager()
    m.on_vad(0, True)
    m.on_transcript(0.5, "a", True)
    m.on_vad(1, False)
    m.on_vad(1.5, True)  # cancels 2.2
    m.on_transcript(1.6, "", True)
    m.on_transcript(1.7, "b?", True)
    m.on_vad(2.0, False)
    assert m.tick(3) == [("reply", "a b?", 2.5)]


def test_partial_max_wait_and_r4():
    m = TurnManager()
    m.on_vad(0, True)
    m.on_transcript(0.5, " maybe ", False)
    m.on_vad(1, False)
    assert m.tick(4) == [("reply", "maybe", 4.0)]
    # final arriving late fires at t
    assert m.on_transcript(10, "late.", True) == [("reply", "late.", 10)]


def test_barge_in_timer_and_one_per_playback():
    m = TurnManager()
    m.on_agent_audio(0, True)
    m.on_vad(1, True)
    assert m.tick(1.3) == [("interrupt", 1.3)]
    m.on_vad(1.5, False)
    m.on_vad(1.6, True)
    assert m.tick(5) == []
    m.on_agent_audio(5, False)
    m.on_agent_audio(6, True)  # B5: vad still on
    assert m.tick(6.3) == [("interrupt", 6.3)]


def test_backchannel_ignored_and_content_interrupts():
    m = TurnManager()
    m.on_agent_audio(0, True)
    assert m.on_transcript(0.1, "yeah okay", True) == []
    assert m.on_transcript(0.2, "wait stop.", True) == [("interrupt", 0.2)]
    assert m.tick(0.5) == [("reply", "wait stop.", 0.5)]


def test_interrupt_before_reply_same_at():
    m = TurnManager(min_silence=0.3, interrupt_min=0.3)
    m.on_vad(0, True)
    m.on_transcript(0.1, "hi.", True)
    m.on_vad(0.2, False)
    m.on_agent_audio(0.4, True)
    m.on_vad(0.4, True)  # reply at 0.5 not yet due -> cancelled
    assert m.tick(0.7) == [("interrupt", pytest.approx(0.7))]


# ---- regression tests added by the fixer (REVIEW.md findings 1, 5, 6) ----

def test_float_noise_due_time_is_inclusive():
    # 0.1 + 0.2 == 0.30000000000000004 in binary float; spec says due at 0.3.
    m = TurnManager(min_silence=0.2)
    m.on_transcript(0, "hi.", True)
    m.on_vad(0.1, True)
    m.on_vad(0.1, False)
    assert m.tick(0.3) == [("reply", "hi.", 0.3)]


def test_float_noise_interrupt_is_inclusive():
    m = TurnManager(interrupt_min=0.2)
    m.on_agent_audio(0.1, True)
    m.on_vad(0.1, True)
    assert m.tick(0.3) == [("interrupt", 0.3)]


def test_nan_time_rejected_and_state_kept():
    m = TurnManager()
    m.tick(1)
    with pytest.raises(ValueError):
        m.tick(float("nan"))
    with pytest.raises(ValueError):
        m.tick(0)


def test_bad_text_changes_nothing():
    m = TurnManager()
    m.on_vad(0, True)
    m.on_transcript(0.1, "hi.", True)
    m.on_vad(0.2, False)  # reply due 0.7
    with pytest.raises(TypeError):
        m.on_transcript(1.0, 5, True)
    # time did not advance and the due reply was not consumed
    assert m.tick(0.8) == [("reply", "hi.", 0.7)]
