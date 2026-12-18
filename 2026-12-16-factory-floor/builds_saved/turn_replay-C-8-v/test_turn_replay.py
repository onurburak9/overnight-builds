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
    {"t": 1.8, "type": "tool", "name": "clock", "phase": "start"},
    {"t": 2.05, "type": "tool", "name": "clock", "phase": "end"},
    {"t": 2.112, "type": "agent_audio", "playing": True},
    {"t": 2.5, "type": "vad", "speaking": True},
    {"t": 2.9, "type": "agent_audio", "playing": False},
    {"t": 3.0, "type": "vad", "speaking": False},
    {"t": 3.1, "type": "stt", "text": "ok", "final": False},
    {"t": 6.0, "type": "end"},
)

def test_example_report():
    r = replay(EXAMPLE)
    assert report(r) == """TURN REPORT
turns: 2  interrupts: 1  errors: 1
 #  reply_at  latency  tools  int  text
 1     1.700    0.912  0.250  yes  What time is it?
 2     6.000        -  0.000  no   ok
latency p50: 0.912  p90: 0.912  max: 0.912
errors:
  line 3: bad_json"""
    assert r["interrupts"] == [{"at": 2.5, "turn": 1}]
    assert r["end"] == 6.0
    t1 = r["turns"][0]
    assert t1["user_end"] == 1.2 and t1["first_audio"] == 2.112 and t1["tools"] == ["clock"]

def test_errors_and_skips():
    r = replay(L(
        "", "# c",
        {"t": "x", "type": "vad", "speaking": True},
        {"t": 1, "type": "nope"},
        {"t": 1, "type": "vad"},
        {"t": 2, "type": "vad", "speaking": True},
        {"t": 1, "type": "vad", "speaking": False},
        {"t": 3, "type": "config", "min_silence": -1},
        {"t": 3, "type": "tool", "name": "a", "phase": "end"},
        {"t": 3, "type": "tool", "name": "a", "phase": "start"},
        {"t": 3, "type": "tool", "name": "a", "phase": "start"},
        {"t": 4, "type": "end"},
        {"t": 5, "type": "vad", "speaking": False},
        "[1]", None,
    ))
    assert r["errors"] == [(3, "bad_t"), (4, "bad_type"), (5, "bad_field"), (7, "out_of_order"),
                           (8, "bad_config"), (9, "stray_tool"), (11, "bad_tool"),
                           (13, "after_end"), (14, "bad_json"), (15, "bad_json")]
    assert r["turns"][0]["tool_time"] == 1.0
    assert r["turns"][0]["reply_at"] is None

def test_waits():
    base = lambda txt, final: L(
        {"t": 0, "type": "vad", "speaking": True},
        {"t": 1, "type": "vad", "speaking": False},
        {"t": 1, "type": "stt", "text": txt, "final": final},
        {"t": 10, "type": "end"})
    assert replay(base("Hi.", True))["turns"][0]["reply_at"] == 1.5
    assert replay(base("so", True))["turns"][0]["reply_at"] == 2.2
    assert replay(base("so", False))["turns"][0]["reply_at"] == 4.0
    r = replay(base("Hi.", True), min_silence=0.2)
    assert r["turns"][0]["reply_at"] == 1.2

def test_resume_same_turn_and_config():
    r = replay(L(
        {"t": 0, "type": "config", "min_silence": 1.0},
        {"t": 0, "type": "vad", "speaking": True},
        {"t": 1, "type": "stt", "text": "Well.", "final": True},
        {"t": 1, "type": "vad", "speaking": False},
        {"t": 1.5, "type": "vad", "speaking": True},
        {"t": 2, "type": "vad", "speaking": False},
        {"t": 2, "type": "stt", "text": "Yes.", "final": True},
        {"t": 5, "type": "end"}))
    assert len(r["turns"]) == 1
    assert r["turns"][0]["text"] == "Well. Yes." and r["turns"][0]["reply_at"] == 3.0

def test_backchannel_short_overlap_no_interrupt_but_real_text_does():
    def mk(txt):
        return L(
            {"t": 0, "type": "vad", "speaking": True},
            {"t": 1, "type": "stt", "text": "Hello.", "final": True},
            {"t": 1, "type": "vad", "speaking": False},
            {"t": 2, "type": "agent_audio", "playing": True},
            {"t": 3, "type": "vad", "speaking": True},
            {"t": 3.1, "type": "vad", "speaking": False},
            {"t": 3.2, "type": "stt", "text": txt, "final": True},
            {"t": 9, "type": "end"})
    assert replay(mk("yeah ok"))["interrupts"] == []
    assert replay(mk("wait stop"))["interrupts"] == [{"at": 3, "turn": 1}]

def test_never_crash_on_garbage():
    replay(None); replay(5); replay("not\njson"); replay([b"\xff", 3, {"t": 1}])
    report({})


# --- regression tests for REVIEW.md findings (fixer) ---
import pytest

def test_f1_huge_int_no_crash():
    big = "1" + "0" * 400
    r = replay(['{"t": %s, "type": "end"}' % big,
                '{"t": 0, "type": "config", "max_wait": %s}' % big])
    assert r["errors"] == [(1, "bad_t"), (2, "bad_config")]

def test_f2_deadline_float_tolerance():
    r = replay(L(
        {"t": 0, "type": "vad", "speaking": True},
        {"t": 2.0, "type": "stt", "text": "so I was", "final": True},
        {"t": 2.2, "type": "vad", "speaking": False},
        {"t": 3.4, "type": "agent_audio", "playing": True},
        {"t": 5, "type": "end"}))
    t = r["turns"][0]
    assert t["reply_at"] == 3.4 and t["first_audio"] == 3.4 and t["latency"] == 1.2

def test_f3_late_transcript_kept():
    r = replay(L(
        {"t": 0, "type": "vad", "speaking": True},
        {"t": 1, "type": "vad", "speaking": False},
        {"t": 4.5, "type": "stt", "text": "Book a table.", "final": True},
        {"t": 5, "type": "end"}))
    assert r["turns"][0]["text"] == "Book a table." and r["turns"][0]["reply_at"] == 4.0
    assert r["errors"] == []

def test_f4_first_audio_while_already_playing():
    r = replay(L(
        {"t": 0, "type": "agent_audio", "playing": True},
        {"t": 1.0, "type": "vad", "speaking": True},
        {"t": 1.1, "type": "stt", "text": "Hi.", "final": True},
        {"t": 1.2, "type": "vad", "speaking": False},
        {"t": 1.8, "type": "agent_audio", "playing": True},
        {"t": 3, "type": "end"}))
    assert r["turns"][0]["first_audio"] == 1.8
    r = replay(L(
        {"t": 0, "type": "vad", "speaking": True},
        {"t": 1.0, "type": "stt", "text": "Hi.", "final": True},
        {"t": 1.0, "type": "vad", "speaking": False},
        {"t": 1.2, "type": "agent_audio", "playing": True},
        {"t": 1.6, "type": "agent_audio", "playing": True},
        {"t": 3, "type": "end"}))
    assert r["turns"][0]["first_audio"] == 1.6

def test_f5_report_wide_values_stay_aligned():
    res = {"turns": [{"n": 1, "reply_at": None, "latency": None, "tool_time": 12.5,
                      "interrupted": False, "text": "a\nb."},
                     {"n": 2, "reply_at": 1.0, "latency": 0.5, "tool_time": 0.0,
                      "interrupted": True, "text": "x"}],
           "interrupts": [], "errors": []}
    lines = report(res).split("\n")
    assert len(lines) == 6
    head, r1, r2 = lines[2], lines[3], lines[4]
    assert head.index("int") == r1.index("no") == r2.index("yes")
    assert r1.endswith("a b.")

def test_f7_stt_without_vad_makes_turn():
    r = replay(L({"t": 0, "type": "stt", "text": "Hello there.", "final": True},
                 {"t": 1, "type": "end"}))
    assert len(r["turns"]) == 1 and r["turns"][0]["text"] == "Hello there."

def test_f13_open_tool_without_end_counted():
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 1, "type": "tool", "name": "x", "phase": "start"},
                 {"t": 2.5, "type": "vad", "speaking": False}))
    assert r["turns"][0]["tool_time"] == 1.5

def test_f14_config_order_not_enforced():
    r = replay(L({"t": 0, "type": "config", "slow_silence": 0.4},
                 {"t": 0, "type": "config", "min_silence": 0.2}))
    assert r["errors"] == []

def test_f15_bad_args_value_error():
    with pytest.raises(ValueError):
        replay([], max_wait=None)

def test_f16_line_splitting_and_bom():
    log = '{"t": 0, "type": "stt", "text": "a\u2028b", "final": false}\n\ufeff{"t": 1, "type": "end"}\n{x'
    r = replay(log)
    assert r["end"] == 1 and r["errors"] == [(3, "bad_json")]
