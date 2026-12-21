import pytest
from turn_fsm import TurnManager, words, content_words

def test_words():
    assert words("  Hello, World!  ok? ...") == ["hello", "world", "ok"]
    assert content_words("yeah okay sure thing") == ["thing"]

def test_time_backwards():
    m = TurnManager()
    m.tick(1.0)
    with pytest.raises(ValueError):
        m.on_vad(0.5, True)
    assert m.on_vad(1.0, True) == []

def test_basic_reply_punct():
    m = TurnManager()
    m.on_vad(1.0, True)
    m.on_transcript(1.5, " hello there. ", True)
    assert m.on_vad(2.0, False) == []
    assert m.tick(2.49) == []
    assert m.tick(3.0) == [("reply", "hello there.", 2.5)]
    assert m.tick(10) == []

def test_slow_silence_and_join():
    m = TurnManager()
    m.on_vad(0, True)
    m.on_transcript(0.5, "hi", True)
    m.on_transcript(0.6, "", True)
    m.on_transcript(0.7, " there ", True)
    m.on_vad(1.0, False)
    assert m.tick(2.19) == []
    assert m.tick(2.2) == [("reply", "hi there", 2.2)]

def test_vad_on_cancels_and_recomputes():
    m = TurnManager()
    m.on_vad(0, True); m.on_transcript(0.5, "a.", True); m.on_vad(1, False)
    m.on_vad(1.4, True)
    assert m.tick(5) == []
    assert m.on_vad(5, False) == []
    assert m.tick(5.5) == [("reply", "a.", 5.5)]

def test_partial_max_wait():
    m = TurnManager()
    m.on_vad(0, True); m.on_transcript(0.5, " so um ", False); m.on_vad(1, False)
    assert m.tick(3.9) == []
    assert m.tick(4.5) == [("reply", "so um", 4.0)]

def test_late_final_r4():
    m = TurnManager()
    m.on_vad(0, True); m.on_vad(1, False)
    assert m.on_transcript(2.0, "done.", True) == [("reply", "done.", 2.0)]

def test_final_upgrades_silence():
    m = TurnManager()
    m.on_vad(0, True); m.on_transcript(0.5, "hmm", True); m.on_vad(1, False)
    assert m.on_transcript(1.6, "yes.", True) == [("reply", "hmm yes.", 1.6)]

def test_interrupt_timer():
    m = TurnManager()
    m.on_agent_audio(0, True)
    m.on_vad(1.0, True)
    assert m.tick(1.29) == []
    assert m.tick(2) == [("interrupt", 1.3)]
    m.on_vad(2.1, False); m.on_vad(2.2, True)
    assert m.tick(5) == []

def test_interrupt_cancel_and_b5():
    m = TurnManager()
    m.on_vad(0, True)
    m.on_agent_audio(1.0, True)
    assert m.on_agent_audio(1.2, False) == []
    m.on_agent_audio(2.0, True)
    assert m.tick(2.3) == [("interrupt", 2.3)]

def test_b2_b3():
    m = TurnManager()
    m.on_agent_audio(0, True)
    assert m.on_transcript(0.1, "yeah okay", True) == []
    assert m.on_transcript(0.2, "wait stop.", True) == [("interrupt", 0.2)]
    assert m.tick(0.5) == [("reply", "wait stop.", 0.5)]
    # after interrupt, short transcripts handled normally
    m.on_vad(1, True)
    assert m.on_transcript(1.1, "ok", True) == []
    m.on_vad(2, False)
    assert m.tick(3.2) == [("reply", "ok", 3.2)]

def test_backwards_changes_nothing():
    m = TurnManager()
    m.on_vad(1, True)
    with pytest.raises(ValueError):
        m.on_vad(0.5, False)
    assert m.on_vad(1, False) == []


# --- fixer additions -------------------------------------------------------

def test_pre_vad_transcript_waits_from_session_start():
    m = TurnManager()
    assert m.on_transcript(100, "hello", True) == []
    assert m.tick(101.19) == []
    assert m.tick(101.2) == [("reply", "hello", 101.2)]
    m = TurnManager()
    m.tick(0)
    assert m.on_transcript(0.2, "hello.", True) == []
    assert m.tick(0.5) == [("reply", "hello.", 0.5)]

def test_pre_vad_late_final_r4():
    m = TurnManager()
    m.tick(0)
    assert m.on_transcript(2.0, "hi", True) == [("reply", "hi", 2.0)]

def test_exact_decimal_boundaries():
    m = TurnManager()
    m.on_agent_audio(0, True); m.on_vad(0.6, True)
    assert m.tick(0.9) == [("interrupt", 0.9)]
    m = TurnManager(min_silence=0.2)
    m.on_transcript(0, "Hi.", True); m.on_vad(0.05, True); m.on_vad(0.1, False)
    assert m.tick(0.3) == [("reply", "Hi.", 0.3)]

def test_nan_rejected():
    m = TurnManager()
    m.tick(1)
    with pytest.raises(ValueError):
        m.tick(float("nan"))
    with pytest.raises(ValueError):
        m.tick(0.5)

def test_partial_past_due_fires_at_t():
    m = TurnManager()
    m.tick(0)
    assert m.on_transcript(5, "hi there", False) == [("reply", "hi there", 5)]

def test_sort_interrupt_before_reply_same_at():
    m = TurnManager(min_silence=0.3)
    m.on_vad(0, True); m.on_transcript(0.1, "a.", True); m.on_vad(1, False)
    m.on_agent_audio(1.0, True); m.on_vad(1.0, True)   # interrupt due 1.3, reply cancelled
    m.on_vad(1.3, False)
    out = m.tick(5)
    assert out == [("reply", "a.", 1.6)]
