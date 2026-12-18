from turn_replay import replay
from test_turn_replay import L

BASE = L({"t": 0, "type": "vad", "speaking": True},
         {"t": 0.5, "type": "stt", "text": "Hi.", "final": True},
         {"t": 1.0, "type": "vad", "speaking": False})

def test_f1_speech_in_progress_when_agent_starts():
    r = replay(BASE + L({"t": 2.0, "type": "vad", "speaking": True},
                        {"t": 2.1, "type": "agent_audio", "playing": True},
                        {"t": 5.0, "type": "vad", "speaking": False},
                        {"t": 6, "type": "end"}))
    assert r["interrupts"] == [{"at": 2.1, "turn": 1}]
    assert r["turns"][0]["interrupted"] is True

def test_f1_short_in_progress_overlap_not_counted():
    r = replay(BASE + L({"t": 2.0, "type": "vad", "speaking": True},
                        {"t": 2.1, "type": "agent_audio", "playing": True},
                        {"t": 2.2, "type": "vad", "speaking": False},
                        {"t": 2.3, "type": "stt", "text": "ok", "final": True},
                        {"t": 6, "type": "end"}))
    assert r["interrupts"] == []

def test_f2_real_transcript_after_playback_stops():
    r = replay(BASE + L({"t": 1.8, "type": "agent_audio", "playing": True},
                        {"t": 2.0, "type": "vad", "speaking": True},
                        {"t": 2.2, "type": "vad", "speaking": False},
                        {"t": 2.3, "type": "agent_audio", "playing": False},
                        {"t": 2.5, "type": "stt", "text": "wait what about tomorrow", "final": True},
                        {"t": 9, "type": "end"}))
    assert r["interrupts"] == [{"at": 2.0, "turn": 1}]

def test_f2_later_speech_not_over_agent_not_counted():
    r = replay(BASE + L({"t": 1.8, "type": "agent_audio", "playing": True},
                        {"t": 2.0, "type": "vad", "speaking": True},
                        {"t": 2.1, "type": "vad", "speaking": False},
                        {"t": 2.15, "type": "stt", "text": "yeah", "final": True},
                        {"t": 2.3, "type": "agent_audio", "playing": False},
                        {"t": 4.0, "type": "vad", "speaking": True},
                        {"t": 4.5, "type": "vad", "speaking": False},
                        {"t": 4.6, "type": "stt", "text": "tell me more", "final": True},
                        {"t": 9, "type": "end"}))
    assert r["interrupts"] == []

def test_f3_final_then_partial_uses_min_silence():
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 1.0, "type": "stt", "text": "What time is it?", "final": True},
                 {"t": 1.1, "type": "stt", "text": "um", "final": False},
                 {"t": 1.2, "type": "vad", "speaking": False}))
    assert r["turns"][0]["reply_at"] == 1.7
