import json
from turn_replay import replay, report

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

EXAMPLE = L(
    {"t": 0.2, "type": "vad", "speaking": True},
    {"t": 1.0, "type": "stt", "text": "What time", "final": False},
    "{oops",
    {"t": 1.2, "type": "vad", "speaking": False},
    {"t": 1.25, "type": "stt", "text": "What time is it?", "final": True},
    {"t": 1.75, "type": "tool", "name": "clock", "phase": "start"},
    {"t": 2.0, "type": "tool", "name": "clock", "phase": "end"},
    {"t": 2.112, "type": "agent_audio", "playing": True},
    {"t": 4.4, "type": "vad", "speaking": True},
    {"t": 4.6, "type": "stt", "text": "ok", "final": True},
    {"t": 4.8, "type": "vad", "speaking": False},
    {"t": 4.9, "type": "agent_audio", "playing": False},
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
    assert report(r) == EXPECTED
    assert r["interrupts"] == [{"at": 4.7, "turn": 1}]
    assert r["end"] == 7.0
    t1 = r["turns"][0]
    assert t1["user_end"] == 1.2 and t1["first_audio"] == 2.112 and t1["tools"] == ["clock"]

def test_silences():
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 1, "type": "vad", "speaking": False},
                 {"t": 10, "type": "end"}))
    assert r["turns"][0]["reply_at"] == 4.0
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 0.5, "type": "stt", "text": "hello", "final": True},
                 {"t": 1, "type": "vad", "speaking": False},
                 {"t": 3.0, "type": "stt", "text": "there.", "final": True},
                 {"t": 10, "type": "end"}))
    assert r["turns"][0]["reply_at"] == 2.2

def test_resume_and_late_stt():
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 1, "type": "vad", "speaking": False},
                 {"t": 1.1, "type": "stt", "text": "Hi", "final": True},
                 {"t": 1.5, "type": "vad", "speaking": True},
                 {"t": 2, "type": "stt", "text": "there!", "final": True},
                 {"t": 2.0, "type": "vad", "speaking": False},
                 {"t": 5, "type": "end"}))
    assert len(r["turns"]) == 1
    assert r["turns"][0]["text"] == "Hi there!" and r["turns"][0]["reply_at"] == 2.5

def test_unfired_deadline():
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 1, "type": "vad", "speaking": False}))
    assert r["turns"][0]["reply_at"] is None and r["end"] is None

def test_errors():
    lines = ["", "# c", "[1]", '{"t": "x", "type": "vad"}', '{"t": 1, "type": "zz"}',
             '{"t": 1, "type": "vad"}', '{"t": 2, "type": "config", "foo": 1}',
             '{"t": 2, "type": "config", "min_silence": -1}',
             '{"t": 2, "type": "tool", "name": "a", "phase": "end"}',
             '{"t": 2, "type": "tool", "name": "a", "phase": "mid"}',
             '{"t": 2, "type": "tool", "name": "a", "phase": "start"}',
             '{"t": 2, "type": "tool", "name": "a", "phase": "start"}',
             '{"t": 1, "type": "vad", "speaking": true}',
             '{"t": 3, "type": "end"}', '{"t": 4, "type": "vad", "speaking": true}',
             None, '{"t": true, "type": "end"}', '{"t": NaN, "type": "end"}']
    r = replay(lines)
    assert r["errors"] == [(3, "bad_json"), (4, "bad_t"), (5, "bad_type"), (6, "bad_field"),
                           (7, "bad_config"), (8, "bad_config"), (9, "stray_tool"),
                           (10, "bad_tool"), (12, "bad_tool"), (13, "out_of_order"),
                           (15, "after_end"), (16, "bad_json"), (17, "bad_t"), (18, "bad_t")]
    report(r)

def test_config_and_real_interrupt():
    r = replay(L({"t": 0, "type": "config", "min_silence": 0.2},
                 {"t": 0, "type": "vad", "speaking": True},
                 {"t": 0.4, "type": "stt", "text": "Hey.", "final": True},
                 {"t": 1, "type": "vad", "speaking": False},
                 {"t": 1.5, "type": "agent_audio", "playing": True},
                 {"t": 2, "type": "vad", "speaking": True},
                 {"t": 2.1, "type": "stt", "text": "wait no", "final": False},
                 {"t": 2.15, "type": "vad", "speaking": False},
                 {"t": 9, "type": "end"}))
    assert r["turns"][0]["reply_at"] == 1.2
    assert r["interrupts"] == [{"at": 2.1, "turn": 1}]

def test_backchannel_short_no_interrupt():
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 1, "type": "vad", "speaking": False},
                 {"t": 4.5, "type": "agent_audio", "playing": True},
                 {"t": 5, "type": "vad", "speaking": True},
                 {"t": 5.1, "type": "stt", "text": "Yeah, ok.", "final": True},
                 {"t": 5.2, "type": "vad", "speaking": False}))
    assert r["interrupts"] == [] and r["turns"][0]["latency"] == 3.5

def test_garbage_never_crashes():
    for x in [None, 5, "abc", ["{}", 3, b"x", '{"t":1e999,"type":"end"}', "[" * 5000]]:
        replay(x)
    report({}); report(None); report({"turns": [{"n": 1, "latency": "x"}], "errors": [1]})


# ---- fixer: regression tests for review findings ----
import pytest

V = lambda t, on: {"t": t, "type": "vad", "speaking": on}
S = lambda t, x, f=True: {"t": t, "type": "stt", "text": x, "final": f}
A = lambda t, on: {"t": t, "type": "agent_audio", "playing": on}
E = lambda t: {"t": t, "type": "end"}

def test_f1_late_real_transcript_interrupts():
    r = replay(L(V(0, True), V(1, False), S(1, "Hi."), A(1.6, True),
                 V(2.0, True), V(2.1, False), S(2.3, "stop please"), E(5)))
    assert r["interrupts"] == [{"at": 2.3, "turn": 1}]

def test_f1_late_backchannel_no_interrupt():
    r = replay(L(V(0, True), V(1, False), S(1, "Hi."), A(1.6, True),
                 V(2.0, True), V(2.1, False), S(2.3, "yeah"), E(5)))
    assert r["interrupts"] == []

def test_f2_audio_starts_while_speaking():
    r = replay(L(V(0, True), S(1, "Hi."), V(1, False), V(1.4, True), A(1.6, True),
                 V(3.0, False), E(5)))
    assert r["interrupts"] == [{"at": 1.9, "turn": None}]

def test_f3_huge_int_t():
    r = replay(['{"t": 1%s, "type": "end"}' % ("0" * 400)])
    assert r["errors"] == [(1, "bad_t")]

def test_f4_bad_kwargs_raise():
    with pytest.raises(ValueError):
        replay(L(V(0, True), V(1, False)), max_wait="x")
    with pytest.raises(ValueError):
        replay([], min_silence=-1)

def test_f5_no_ordering_rule():
    r = replay(L({"t": 0, "type": "config", "max_wait": 1.0}, V(0, True), V(1, False), E(5)))
    assert r["errors"] == [] and r["turns"][0]["reply_at"] == 2.0
    r = replay(L({"t": 0, "type": "config", "interrupt_min": 0.2}), max_wait=1.0)
    assert r["errors"] == []

def test_f7_late_final_joins_text():
    r = replay(L(V(0, True), S(0.5, "what ti", False), V(1, False),
                 S(4.5, "What time is it?"), E(5)))
    t = r["turns"][0]
    assert t["text"] == "What time is it?" and t["reply_at"] == 4.0

def test_f8_config_updates_pending_deadline():
    r = replay(L(V(0, True), V(1, False),
                 {"t": 1.1, "type": "config", "max_wait": 5, "slow_silence": 4}, E(6.5)))
    assert r["turns"][0]["reply_at"] == 6.0

def test_f9_tool_running_at_end():
    r = replay(L(V(0, True), {"t": 0.5, "type": "tool", "name": "x", "phase": "start"}, E(2)))
    assert r["turns"][0]["tool_time"] == 1.5

def test_f15_small_outputs():
    r = replay(L(V(0, True), S(0.1, "hello", False), S(0.2, ""), V(1, False),
                 {"t": 0.1 + 0.2 + 5, "type": "end"}))
    assert r["end"] == 5.3 and r["turns"][0]["text"] == "hello"
    assert replay(['\ufeff{"t": 1, "type": "end"}'])["errors"] == []
