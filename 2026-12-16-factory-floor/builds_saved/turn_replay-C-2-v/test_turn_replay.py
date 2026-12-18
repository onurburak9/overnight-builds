import json
from turn_replay import replay, report

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

def test_example_layout():
    lines = L(
        {"t": 0.0, "type": "vad", "speaking": True},
        {"t": 1.2, "type": "vad", "speaking": False},
        "{not json",
        {"t": 1.3, "type": "stt", "text": "What time is it?", "final": True},
        {"t": 1.75, "type": "tool", "name": "clock", "phase": "start"},
        {"t": 2.0, "type": "tool", "name": "clock", "phase": "end"},
        {"t": 2.112, "type": "agent_audio", "playing": True},
        {"t": 2.5, "type": "vad", "speaking": True},
        {"t": 2.6, "type": "stt", "text": "ok", "final": False},
        {"t": 3.0, "type": "vad", "speaking": False},
        {"t": 3.1, "type": "agent_audio", "playing": False},
        {"t": 7.0, "type": "end"},
    )
    r = replay(lines)
    assert r["errors"] == [(3, "bad_json")]
    t1, t2 = r["turns"]
    assert t1["reply_at"] == 1.7 and t1["latency"] == 0.912 and t1["tool_time"] == 0.25
    assert t1["interrupted"] and r["interrupts"] == [{"at": 2.8, "turn": 1}]
    assert t2["reply_at"] == 6.0 and t2["text"] == "ok"
    assert report(r) == """TURN REPORT
turns: 2  interrupts: 1  errors: 1
 #  reply_at  latency  tools  int  text
 1     1.700    0.912  0.250  yes  What time is it?
 2     6.000        -  0.000  no   ok
latency p50: 0.912  p90: 0.912  max: 0.912
errors:
  line 3: bad_json"""

def test_slow_and_partial():
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 0.5, "type": "stt", "text": "so I was", "final": True},
                 {"t": 1, "type": "vad", "speaking": False},
                 {"t": 5, "type": "vad", "speaking": True},
                 {"t": 5.5, "type": "stt", "text": "hm", "final": False},
                 {"t": 6, "type": "vad", "speaking": False},
                 {"t": 20, "type": "end"}))
    assert [t["reply_at"] for t in r["turns"]] == [2.2, 9.0]

def test_real_speech_interrupt_and_errors():
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 0.5, "type": "stt", "text": "Hi.", "final": True},
                 {"t": 1, "type": "vad", "speaking": False},
                 {"t": 2, "type": "agent_audio", "playing": True},
                 {"t": 2.1, "type": "vad", "speaking": True},
                 {"t": 2.2, "type": "stt", "text": "wait stop", "final": False},
                 {"t": 1.0, "type": "vad", "speaking": False},
                 {"type": "vad", "t": "x"},
                 {"t": 3, "type": "nope"},
                 {"t": 3, "type": "vad"},
                 {"t": 3, "type": "config", "bogus": 1},
                 {"t": 3, "type": "tool", "name": "x", "phase": "end"},
                 {"t": 3, "type": "tool", "name": "y", "phase": "start"},
                 {"t": 3, "type": "tool", "name": "y", "phase": "start"},
                 "", "# c", "[1]", None,
                 {"t": 4, "type": "end"},
                 {"t": 5, "type": "vad", "speaking": True}))
    assert r["interrupts"] == [{"at": 2.2, "turn": 1}]
    assert [c for _, c in r["errors"]] == ["out_of_order", "bad_t", "bad_type", "bad_field",
        "bad_config", "stray_tool", "bad_tool", "bad_json", "bad_json", "after_end"]
    assert r["end"] == 4
    report(r)

def test_garbage_never_crashes():
    for junk in [None, [], [123, "{}", '{"t": 1e400}', '{"t": NaN, "type": "end"}', "[[[[" * 50000]]:
        replay(junk)
    report({}); report(None)


# --- regression tests for REVIEW.md findings (fixer) ---
V = lambda t, s: {"t": t, "type": "vad", "speaking": s}
S = lambda t, x, f: {"t": t, "type": "stt", "text": x, "final": f}
A = lambda t, p: {"t": t, "type": "agent_audio", "playing": p}
E = lambda t: {"t": t, "type": "end"}

def test_late_real_word_interrupt():  # 1
    r = replay(L(V(0, True), S(0.5, "Hi.", True), V(1, False), A(2, True),
                 V(3, True), V(3.2, False), S(3.4, "stop", True), E(10)))
    assert r["interrupts"] == [{"at": 3.4, "turn": 1}] and r["turns"][0]["interrupted"]

def test_last_final_beats_trailing_partial():  # 2
    r = replay(L(V(0, True), S(0.5, "Hi.", True), S(0.9, "and", False), V(1, False), E(10)))
    assert r["turns"][0]["reply_at"] == 1.5

def test_late_final_updates_text():  # 5
    r = replay(L(V(0, True), S(0.8, "what time", False), V(1, False),
                 S(4.5, "What time is it?", True), E(10)))
    assert r["turns"][0]["text"] == "What time is it?" and r["turns"][0]["reply_at"] == 4.0

def test_pending_reply_not_decided_past_log():  # 6
    assert replay(L(V(0, True), V(1, False)))["turns"][0]["reply_at"] is None
    assert replay(L(V(0, True), V(1, False), E(1.1)))["turns"][0]["reply_at"] is None

def test_float_tolerance_and_config_clamp():  # 7, 8
    assert replay(L(V(0, True), V(0.1, False), E(0.3)), max_wait=0.2)["turns"][0]["reply_at"] == 0.3
    r = replay(L(V(0, True), V(1, False), {"t": 2, "type": "config", "max_wait": 0.1}, E(10)))
    assert r["turns"][0]["reply_at"] == 2.0

def test_each_barge_in_counts():  # 9
    r = replay(L(V(0, True), S(0.5, "Hi.", True), V(1, False), A(2, True),
                 V(3, True), V(3.5, False), V(4, True), V(4.5, False), E(10)))
    assert r["interrupts"] == [{"at": 3.3, "turn": 1}, {"at": 4.3, "turn": 1}]

def test_tool_codes_and_input_shapes():  # 11, 12
    r = replay(L(V(0, True), {"t": .1, "type": "tool", "name": "x", "phase": "pause"},
                 {"t": .2, "type": "tool", "name": "", "phase": "start"},
                 {"t": .3, "type": "tool", "phase": "start"}, E(1)))
    assert r["errors"] == [(2, "bad_tool"), (3, "bad_tool"), (4, "bad_field")]
    assert replay(5)["turns"] == []
    assert replay('{"t": 0, "type": "end"}')["end"] == 0

def test_backchannels_and_finished_text():  # 14, 16
    from turn_replay import _is_real_speech, _looks_finished
    assert not _is_real_speech("uh huh") and not _is_real_speech("got it")
    assert _is_real_speech("I got it") and _is_real_speech("i see it")
    assert _looks_finished('He said "stop."') and _looks_finished("(ok?)")

def test_report_robust():  # 15
    out = report({"turns": [{"n": 1, "latency": "x", "text": "a\nb"}, 3], "errors": [5]})
    assert " 1         -        -  0.000  no   a b" in out
