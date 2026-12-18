import json
from turn_replay import replay, report

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

EXAMPLE = L(
    {"t": 0.0, "type": "vad", "speaking": True},
    {"t": 1.0, "type": "stt", "text": "What time", "final": False},
    "{not json",
    {"t": 1.2, "type": "vad", "speaking": False},
    {"t": 1.3, "type": "stt", "text": "What time is it?", "final": True},
    {"t": 1.75, "type": "tool", "name": "clock", "phase": "start"},
    {"t": 2.0, "type": "tool", "name": "clock", "phase": "end"},
    {"t": 2.112, "type": "agent_audio", "playing": True},
    {"t": 2.5, "type": "vad", "speaking": True},
    {"t": 3.0, "type": "agent_audio", "playing": False},
    {"t": 3.1, "type": "stt", "text": "ok", "final": True},
    {"t": 4.8, "type": "vad", "speaking": False},
    {"t": 7.0, "type": "end"},
)

EXPECTED = """TURN REPORT
turns: 2  interrupts: 1  errors: 1
 #  reply_at  latency  tools  int  text
 1     1.700    0.912  0.250  yes  What time is it?
 2     6.000        -  0.000  no   ok
latency p50: 0.912  p90: 0.912  max: 0.912
errors:
  line 3: bad_json"""

def test_example():
    r = replay(EXAMPLE)
    assert report(r) == EXPECTED, report(r)
    assert r["interrupts"] == [{"at": 2.8, "turn": 1}]
    assert r["end"] == 7.0
    t1 = r["turns"][0]
    assert t1["user_end"] == 1.2 and t1["first_audio"] == 2.112 and t1["tools"] == ["clock"]

def test_errors():
    r = replay(L("", "# c", {"t": "x", "type": "vad"}, {"t": 1, "type": "zzz"},
                 {"t": 2, "type": "vad"}, {"t": 1, "type": "vad", "speaking": True},
                 {"t": 3, "type": "config", "foo": 1}, {"t": 3, "type": "tool", "name": "a", "phase": "end"},
                 {"t": 3, "type": "tool", "name": "a", "phase": "go"}, [1], {"t": 4, "type": "end"},
                 {"t": 5, "type": "vad", "speaking": True}, None, 5))
    assert r["errors"] == [(3, "bad_t"), (4, "bad_type"), (5, "bad_field"),
                           (7, "bad_config"), (8, "stray_tool"), (9, "bad_tool"), (10, "bad_json"),
                           (12, "after_end"), (13, "bad_json"), (14, "bad_json")]
    report(r)

def test_slow_and_partial_and_config():
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 1, "type": "stt", "text": "hmm so", "final": True},
                 {"t": 1, "type": "vad", "speaking": False},
                 {"t": 5, "type": "config", "max_wait": 2.0},
                 {"t": 5, "type": "vad", "speaking": True},
                 {"t": 5.5, "type": "stt", "text": "and", "final": False},
                 {"t": 6, "type": "vad", "speaking": False}))
    assert [t["reply_at"] for t in r["turns"]] == [2.2, 8.0]
    assert r["end"] is None

def test_backchannel_not_interrupt():
    r = replay(L({"t": 0, "type": "agent_audio", "playing": True},
                 {"t": 1, "type": "vad", "speaking": True},
                 {"t": 1.1, "type": "stt", "text": "yeah", "final": True},
                 {"t": 1.2, "type": "vad", "speaking": False},
                 {"t": 5, "type": "end"}))
    assert r["interrupts"] == [] and r["turns"] == []

def test_real_words_interrupt():
    r = replay(L({"t": 0, "type": "agent_audio", "playing": True},
                 {"t": 1, "type": "vad", "speaking": True},
                 {"t": 1.1, "type": "stt", "text": "stop", "final": True},
                 {"t": 1.2, "type": "vad", "speaking": False},
                 {"t": 5, "type": "end"}))
    assert r["interrupts"] == [{"at": 1.1, "turn": None}]
    assert r["turns"][0]["text"] == "stop"

def test_out_of_order_and_tools_open_at_end():
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 0.5, "type": "stt", "text": "Hi.", "final": True},
                 {"t": 1, "type": "vad", "speaking": False},
                 {"t": 0.2, "type": "vad", "speaking": True},
                 {"t": 2, "type": "tool", "name": "x", "phase": "start"},
                 {"t": 2, "type": "tool", "name": "x", "phase": "start"},
                 {"t": 3, "type": "end"}))
    assert r["errors"] == [(4, "out_of_order"), (6, "bad_tool")]
    assert r["turns"][0]["reply_at"] == 1.5 and r["turns"][0]["tool_time"] == 1.0


# ---- regression tests for review findings (fixer) ----

def _turns(r):
    return [(t["text"], t["reply_at"]) for t in r["turns"]]

def test_real_speech_after_short_overlap_is_a_turn():
    r = replay(L({"t": 1.0, "type": "agent_audio", "playing": True},
                 {"t": 1.9, "type": "vad", "speaking": True},
                 {"t": 2.0, "type": "agent_audio", "playing": False},
                 {"t": 3.0, "type": "stt", "text": "Actually cancel that order.", "final": True},
                 {"t": 3.2, "type": "vad", "speaking": False}, {"t": 5, "type": "end"}))
    assert _turns(r) == [("Actually cancel that order.", 3.7)]
    assert r["interrupts"] == [{"at": 3.0, "turn": None}]

def test_trailing_partial_does_not_force_max_wait():
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 0.5, "type": "stt", "text": "What time is it?", "final": True},
                 {"t": 0.8, "type": "stt", "text": "uh", "final": False},
                 {"t": 1.0, "type": "vad", "speaking": False}, {"t": 9, "type": "end"}))
    assert _turns(r) == [("What time is it?", 1.5)]

def test_non_ascii_real_words_interrupt():
    r = replay(L({"t": 0, "type": "agent_audio", "playing": True},
                 {"t": 1, "type": "vad", "speaking": True},
                 {"t": 1.1, "type": "stt", "text": "不要", "final": True},
                 {"t": 1.15, "type": "vad", "speaking": False}, {"t": 5, "type": "end"}))
    assert r["interrupts"] == [{"at": 1.1, "turn": None}] and r["turns"][0]["text"] == "不要"

def test_meaningful_short_answer_is_not_backchannel():
    r = replay(L({"t": 0, "type": "agent_audio", "playing": True},
                 {"t": 1, "type": "vad", "speaking": True},
                 {"t": 1.1, "type": "stt", "text": "I see it.", "final": True},
                 {"t": 1.2, "type": "vad", "speaking": False}, {"t": 5, "type": "end"}))
    assert len(r["interrupts"]) == 1 and _turns(r) == [("I see it.", 1.7)]

def test_late_final_and_no_vad_log():
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 0.5, "type": "stt", "text": "what ti", "final": False},
                 {"t": 1.0, "type": "vad", "speaking": False},
                 {"t": 4.5, "type": "stt", "text": "What time is it?", "final": True},
                 {"t": 9, "type": "end"}))
    assert _turns(r) == [("What time is it?", 4.0)]
    r = replay(L({"t": 0, "type": "stt", "text": "Hello there.", "final": True}, {"t": 5, "type": "end"}))
    assert _turns(r) == [("Hello there.", 0.5)]

def test_config_not_retroactive_and_zero_allowed():
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 0.5, "type": "stt", "text": "Hi.", "final": True},
                 {"t": 1.0, "type": "vad", "speaking": False},
                 {"t": 1.2, "type": "config", "min_silence": 0.1, "interrupt_min": 0},
                 {"t": 9, "type": "end"}))
    assert _turns(r) == [("Hi.", 1.2)] and r["errors"] == []

def test_error_codes_by_meaning():
    r = replay(['{"t":1,"type":"tool","name":"a","phase":1}',
                '{"t":' + "9" * 400 + ',"type":"vad","speaking":true}'])
    assert r["errors"] == [(1, "bad_tool"), (2, "bad_t")]

def test_speech_resuming_at_deadline_continues_turn():
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 0.5, "type": "stt", "text": "Hi.", "final": True},
                 {"t": 1.0, "type": "vad", "speaking": False},
                 {"t": 1.5, "type": "vad", "speaking": True},
                 {"t": 1.6, "type": "stt", "text": "and bye.", "final": True},
                 {"t": 2.0, "type": "vad", "speaking": False}, {"t": 9, "type": "end"}))
    assert _turns(r) == [("Hi. and bye.", 2.5)]

def test_finished_sentence_punctuation():
    def at(text):
        return replay(L({"t": 0, "type": "vad", "speaking": True},
                        {"t": 0.5, "type": "stt", "text": text, "final": True},
                        {"t": 1.0, "type": "vad", "speaking": False},
                        {"t": 9, "type": "end"}))["turns"][0]["reply_at"]
    assert at("So...") == 2.2 and at('He said "stop."') == 1.5 and at("Wait?)") == 1.5

def test_cumulative_finals_not_duplicated():
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 0.5, "type": "stt", "text": "What", "final": True},
                 {"t": 0.8, "type": "stt", "text": "What time is it?", "final": True},
                 {"t": 1.0, "type": "vad", "speaking": False}, {"t": 9, "type": "end"}))
    assert _turns(r) == [("What time is it?", 1.5)]

def test_audio_started_during_silence_is_first_audio():
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 0.5, "type": "stt", "text": "Hi.", "final": True},
                 {"t": 1.0, "type": "vad", "speaking": False},
                 {"t": 1.3, "type": "agent_audio", "playing": True}, {"t": 9, "type": "end"}))
    assert r["turns"][0]["first_audio"] == 1.3 and r["turns"][0]["latency"] == 0.3

def test_overlapping_tools_counted_once():
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 0.5, "type": "stt", "text": "Hi.", "final": True},
                 {"t": 1.0, "type": "vad", "speaking": False},
                 {"t": 2, "type": "tool", "name": "b", "phase": "start"},
                 {"t": 2, "type": "tool", "name": "c", "phase": "start"},
                 {"t": 3, "type": "tool", "name": "b", "phase": "end"},
                 {"t": 3, "type": "tool", "name": "c", "phase": "end"}, {"t": 9, "type": "end"}))
    assert r["turns"][0]["tool_time"] == 1.0 and r["turns"][0]["tools"] == ["b", "c"]

def test_bad_kwargs_raise_and_report_tolerates_junk():
    import pytest
    with pytest.raises(ValueError):
        replay([], min_silence="x")
    out = report({"turns": [None, {"n": 1, "text": "a\nb", "latency": "x"}], "errors": [(1,)]})
    assert " 1         -        -  0.000  no   a b" in out
    report(None)
