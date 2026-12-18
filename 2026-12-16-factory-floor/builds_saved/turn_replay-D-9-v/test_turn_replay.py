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


def test_partial_after_finished_final_uses_last_final():
    # REVIEW finding 1: the last final "Hello." looks finished -> min_silence
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 0.8, "type": "stt", "text": "Hello.", "final": True},
                 {"t": 0.9, "type": "stt", "text": "and", "final": False},
                 {"t": 1.0, "type": "vad", "speaking": False},
                 {"t": 10, "type": "end"}))
    assert r["turns"][0]["reply_at"] == 1.5


def test_real_words_transcript_after_agent_stops_is_interrupt():
    # REVIEW finding 2: STT lands after agent audio stopped
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 0.5, "type": "stt", "text": "Hi there.", "final": True},
                 {"t": 1, "type": "vad", "speaking": False},
                 {"t": 2, "type": "agent_audio", "playing": True},
                 {"t": 3, "type": "vad", "speaking": True},
                 {"t": 3.1, "type": "vad", "speaking": False},
                 {"t": 3.2, "type": "agent_audio", "playing": False},
                 {"t": 3.4, "type": "stt", "text": "stop please", "final": True},
                 {"t": 10, "type": "end"}))
    assert r["interrupts"] == [{"at": 3.4, "turn": 1}]
    assert r["turns"][0]["interrupted"] is True
    assert r["turns"][1]["text"] == "stop please"
