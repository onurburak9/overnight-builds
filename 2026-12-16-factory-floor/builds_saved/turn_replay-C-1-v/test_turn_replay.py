import json
from turn_replay import replay, report

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

def test_example():
    lines = L(
        {"t": 0.0, "type": "vad", "speaking": True},
        {"t": 0.8, "type": "stt", "text": "What time", "final": False},
        "{not json",
        {"t": 1.2, "type": "vad", "speaking": False},
        {"t": 1.3, "type": "stt", "text": "What time is it?", "final": True},
        {"t": 1.75, "type": "tool", "name": "clock", "phase": "start"},
        {"t": 2.0, "type": "tool", "name": "clock", "phase": "end"},
        {"t": 2.112, "type": "agent_audio", "playing": True},
        {"t": 2.3, "type": "vad", "speaking": True},
        {"t": 2.7, "type": "stt", "text": "ok", "final": True},
        {"t": 4.8, "type": "vad", "speaking": False},
        {"t": 5.0, "type": "agent_audio", "playing": False},
        {"t": 7.0, "type": "end"},
    )
    r = replay(lines)
    t1, t2 = r["turns"]
    assert t1["reply_at"] == 1.7 and t1["latency"] == 0.912 and t1["tool_time"] == 0.25
    assert t1["tools"] == ["clock"] and t1["interrupted"]
    assert r["interrupts"] == [{"at": 2.6, "turn": 1}]
    assert t2["text"] == "ok" and t2["reply_at"] == 6.0 and t2["latency"] is None
    assert r["errors"] == [(3, "bad_json")] and r["end"] == 7.0
    assert report(r) == """TURN REPORT
turns: 2  interrupts: 1  errors: 1
 #  reply_at  latency  tools  int  text
 1     1.700    0.912  0.250  yes  What time is it?
 2     6.000        -  0.000  no   ok
latency p50: 0.912  p90: 0.912  max: 0.912
errors:
  line 3: bad_json"""

def test_errors():
    lines = L(
        "", "  # c", "[1]", {"t": "x", "type": "vad"}, {"t": 1, "type": "zz"},
        {"t": 1, "type": "vad"}, {"t": 2, "type": "config", "max_wait": -1},
        {"t": 3, "type": "tool", "name": "a", "phase": "start"},
        {"t": 1, "type": "vad", "speaking": True},
        {"t": 4, "type": "tool", "name": "a", "phase": "end"},
        {"t": 5, "type": "end"}, {"t": 6, "type": "vad", "speaking": True}, 42,
    )
    r = replay(lines)
    assert [c for _, c in r["errors"]] == ["bad_json", "bad_t", "bad_type", "bad_field",
        "bad_config", "bad_tool", "out_of_order", "stray_tool", "after_end", "bad_json"]
    report(r)

def test_partial_and_slow_and_config():
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 0.5, "type": "stt", "text": "hmm so", "final": False},
                 {"t": 1, "type": "vad", "speaking": False},
                 {"t": 2, "type": "config", "max_wait": 2.5},
                 {"t": 9, "type": "end"}))
    assert r["turns"][0]["reply_at"] == 3.5
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 1, "type": "vad", "speaking": False},
                 {"t": 1.1, "type": "stt", "text": "and then", "final": True},
                 {"t": 1.5, "type": "vad", "speaking": True},
                 {"t": 2, "type": "vad", "speaking": False}))
    assert r["turns"][0]["reply_at"] == 3.2 and r["end"] is None

def test_resume_before_deadline_merges():
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 1, "type": "stt", "text": "Hi.", "final": True},
                 {"t": 1, "type": "vad", "speaking": False},
                 {"t": 1.3, "type": "vad", "speaking": True},
                 {"t": 1.9, "type": "stt", "text": "Book it.", "final": True},
                 {"t": 2, "type": "vad", "speaking": False},
                 {"t": 3, "type": "end"}))
    assert len(r["turns"]) == 1 and r["turns"][0]["text"] == "Hi. Book it."
    assert r["turns"][0]["reply_at"] == 2.5


BASE = [{"t": 0, "type": "vad", "speaking": True},
        {"t": 1, "type": "vad", "speaking": False}]

def test_tool_before_endpoint_goes_to_pending_turn():
    r = replay(L(*BASE,
                 {"t": 1.1, "type": "stt", "text": "What time is it?", "final": True},
                 {"t": 1.2, "type": "tool", "name": "clock", "phase": "start"},
                 {"t": 1.4, "type": "tool", "name": "clock", "phase": "end"},
                 {"t": 2, "type": "agent_audio", "playing": True}))
    t = r["turns"][0]
    assert r["errors"] == [] and t["tools"] == ["clock"] and t["tool_time"] == 0.2
    assert t["first_audio"] == 2.0 and t["latency"] == 1.0
    assert list(t) == ["n", "text", "reply_at", "user_end", "first_audio", "latency",
                       "tools", "tool_time", "interrupted"]

def test_tool_before_endpoint_not_charged_to_previous_turn():
    r = replay(L(*BASE, {"t": 1, "type": "stt", "text": "One.", "final": True},
                 {"t": 3, "type": "vad", "speaking": True},
                 {"t": 4, "type": "vad", "speaking": False},
                 {"t": 4.1, "type": "stt", "text": "Two.", "final": True},
                 {"t": 4.2, "type": "tool", "name": "x", "phase": "start"},
                 {"t": 4.3, "type": "tool", "name": "x", "phase": "end"},
                 {"t": 9, "type": "end"}))
    assert r["turns"][0]["tools"] == [] and r["turns"][1]["tools"] == ["x"]

def test_pending_turn_at_end_commits():
    r = replay(L(*BASE, {"t": 1.1, "type": "stt", "text": "Hello", "final": True},
                 {"t": 1.5, "type": "end"}))
    assert [x["reply_at"] for x in r["turns"]] == [2.2] and r["end"] == 1.5

def test_cut_off_log_does_not_fire_interrupt():
    r = replay(L(*BASE, {"t": 1, "type": "stt", "text": "Hi.", "final": True},
                 {"t": 2, "type": "agent_audio", "playing": True},
                 {"t": 2.1, "type": "vad", "speaking": True}))
    assert r["interrupts"] == [] and not r["turns"][0]["interrupted"]

def test_real_speech_without_vad_interrupts():
    r = replay(L(*BASE, {"t": 1, "type": "stt", "text": "Hi.", "final": True},
                 {"t": 2, "type": "agent_audio", "playing": True},
                 {"t": 2.5, "type": "stt", "text": "stop", "final": True}))
    assert r["interrupts"] == [{"at": 2.5, "turn": 1}]

def test_audio_before_reply_at_sets_first_audio():
    r = replay(L(*BASE, {"t": 1.1, "type": "stt", "text": "Hi", "final": True},
                 {"t": 1.5, "type": "agent_audio", "playing": True},
                 {"t": 5, "type": "end"}))
    t = r["turns"][0]
    assert t["reply_at"] == 2.2 and t["first_audio"] == 1.5 and t["latency"] == 0.5
    assert r["interrupts"] == []

def test_unclosed_tool_is_bad_tool():
    r = replay(L(*BASE, {"t": 1, "type": "stt", "text": "Hi.", "final": True},
                 {"t": 2, "type": "tool", "name": "a", "phase": "start"},
                 "{bad",
                 {"t": 3, "type": "end"}))
    assert r["errors"] == [(4, "bad_tool"), (5, "bad_json")]
    assert r["turns"][0]["tools"] == ["a"] and r["turns"][0]["tool_time"] == 0.0
