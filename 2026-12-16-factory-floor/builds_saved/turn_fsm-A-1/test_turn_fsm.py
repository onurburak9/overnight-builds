import pytest
from turn_fsm import TurnManager, words

def test_words():
    assert words(" Hello, World!  ... ok? ") == ["hello", "world", "ok"]

def test_time_backwards():
    m = TurnManager()
    m.tick(1.0)
    with pytest.raises(ValueError):
        m.on_vad(0.5, True)
    assert m.on_vad(0.5 + 0.5, True) == []  # equal t ok, state unchanged before

def test_basic_reply_min_silence():
    m = TurnManager()
    m.on_vad(0.0, True)
    m.on_transcript(0.5, "Hello there.", True)
    assert m.on_vad(1.0, False) == []
    assert m.tick(1.49) == []
    assert m.tick(1.5) == [("reply", "Hello there.", 1.5)]
    assert m.tick(10) == []

def test_slow_silence_and_late_timer():
    m = TurnManager()
    m.on_vad(0.0, True)
    m.on_transcript(0.5, "  hello  ", True)
    m.on_transcript(0.6, "world", True)
    m.on_vad(1.0, False)
    assert m.tick(5.0) == [("reply", "hello world", 2.2)]

def test_r4_final_late():
    m = TurnManager()
    m.on_vad(0.0, True); m.on_vad(1.0, False)
    assert m.on_transcript(3.0, "done.", True) == [("reply", "done.", 3.0)]

def test_final_shortens_timer():
    m = TurnManager()
    m.on_vad(0.0, True); m.on_transcript(0.5, "hi", True); m.on_vad(1.0, False)
    assert m.on_transcript(1.3, "there?", True) == []
    assert m.tick(1.5) == [("reply", "hi there?", 1.5)]

def test_partial_max_wait_and_vad_cancel():
    m = TurnManager()
    m.on_vad(0.0, True); m.on_transcript(0.5, " um so ", False); m.on_vad(1.0, False)
    assert m.on_vad(2.0, True) == []
    m.on_vad(2.5, False)
    assert m.tick(5.5) == [("reply", "um so", 5.5)]

def test_partial_no_words():
    m = TurnManager()
    m.on_vad(0.0, True); m.on_transcript(0.5, " ... ", False); m.on_vad(1.0, False)
    assert m.tick(100) == []

def test_inclusive_before_event():
    m = TurnManager()
    m.on_vad(0.0, True); m.on_transcript(0.5, "a.", True); m.on_vad(1.0, False)
    assert m.on_vad(1.5, True) == [("reply", "a.", 1.5)]

def test_interrupt_timer():
    m = TurnManager()
    m.on_agent_audio(0.0, True)
    m.on_vad(1.0, True)
    assert m.tick(1.29) == []
    assert m.tick(1.3) == [("interrupt", 1.3)]
    m.on_vad(1.4, False); m.on_vad(1.5, True)
    assert m.tick(5) == []

def test_interrupt_cancel():
    m = TurnManager()
    m.on_agent_audio(0.0, True); m.on_vad(1.0, True)
    assert m.on_vad(1.2, False) == []
    assert m.tick(5) == []

def test_b5():
    m = TurnManager()
    m.on_vad(0.0, True)
    m.on_agent_audio(2.0, True)
    assert m.tick(2.3) == [("interrupt", 2.3)]

def test_backchannel_ignored_and_content_interrupts():
    m = TurnManager()
    m.on_agent_audio(0.0, True)
    assert m.on_transcript(1.0, "yeah okay sure", True) == []
    assert m.on_transcript(1.1, "wait stop.", True) == [("interrupt", 1.1), ("reply", "wait stop.", 1.1)]
    # after interrupt, transcripts normal
    m.on_vad(2.0, True)
    m.on_transcript(2.1, "yeah", True)
    m.on_vad(2.2, False)
    assert m.tick(4) == [("reply", "yeah", pytest.approx(3.4))]

def test_new_playback_again():
    m = TurnManager()
    m.on_agent_audio(0.0, True)
    m.on_vad(0.1, True)
    assert m.tick(0.4) == [("interrupt", 0.4)]
    m.on_agent_audio(0.5, False)
    assert m.on_agent_audio(0.6, True) == []
    assert m.tick(0.9) == [("interrupt", pytest.approx(0.9))]

def test_order_tie():
    m = TurnManager(interrupt_min=0.5)
    m.on_vad(0.0, True); m.on_transcript(0.2, "hi.", True); m.on_vad(0.5, False)
    m.on_agent_audio(0.6, True); m.on_vad(0.6, True)   # reply cancelled
    m.on_vad(0.7, False)  # reply due 1.2
    m.on_vad(0.7, True)   # hmm cancels again
    m2 = TurnManager(min_silence=0.5, interrupt_min=0.5)
    m2.on_vad(0.0, True); m2.on_transcript(0.1, "a b.", True); m2.on_vad(0.5, False)  # reply 1.0
    m2.on_agent_audio(0.5, True)
    # interrupt needs vad on; vad on would cancel reply -> construct with partial content
    assert m2.tick(1.0) == [("reply", "a b.", 1.0)]

def test_tie_sorting_in_one_tick():
    m = TurnManager(slow_silence=1.0, interrupt_min=1.0)
    m.on_vad(0.0, True); m.on_transcript(0.1, "hello", True); m.on_vad(0.5, False)  # reply 1.5
    m.on_agent_audio(0.5, True)
    m.on_vad(0.5, True)  # cancels reply
    m.on_vad(0.5, False)  # reply 1.5 again; interrupt cancelled
    assert m.tick(2) == [("reply", "hello", 1.5)]

def test_transcript_before_vad():
    m = TurnManager()
    assert m.on_transcript(0.1, "hi.", True) == []
    assert m.tick(0.5) == [("reply", "hi.", 0.5)]

def test_vad_same_ignored():
    m = TurnManager()
    m.on_vad(0.0, True); m.on_transcript(0.1, "x.", True); m.on_vad(1.0, False)
    m.on_vad(1.2, False)
    assert m.tick(1.5) == [("reply", "x.", 1.5)]

def test_empty_final_no_reply():
    m = TurnManager()
    m.on_vad(0.0, True); m.on_transcript(0.1, "   ", True); m.on_vad(1.0, False)
    assert m.tick(10) == []
