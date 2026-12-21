import json
from turn_replay import replay, report

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

EXAMPLE = L(
    {"t": 0.0, "type": "vad", "speaking": True},
    {"t": 0.9, "type": "stt", "text": "What time", "final": False},
    "{oops",
    {"t": 1.2, "type": "vad", "speaking": False},
    {"t": 1.3, "type": "stt", "text": "What time is it?", "final": True},
    {"t": 1.75, "type": "tool", "name": "clock", "phase": "start"},
    {"t": 2.0, "type": "tool", "name": "clock", "phase": "end"},
    {"t": 2.112, "type": "agent_audio", "playing": True},
    {"t": 2.5, "type": "vad", "speaking": True},
    {"t": 3.0, "type": "vad", "speaking": False},
    {"t": 3.0, "type": "agent_audio", "playing": False},
    {"t": 3.1, "type": "stt", "text": "ok", "final": False},
    {"t": 7.0, "type": "end"},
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
  line 3: bad_json
"""
    assert r["interrupts"] == [{"at": 2.5, "turn": 1}]
    assert r["end"] == 7.0

def test_slow_and_errors():
    r = replay(L("", "# c", {"t": 0, "type": "vad", "speaking": True},
                 {"t": 1, "type": "stt", "text": "so um", "final": True},
                 {"t": 1, "type": "vad", "speaking": False},
                 {"t": 0.5, "type": "vad", "speaking": True},
                 {"t": "x", "type": "vad"}, {"t": 1, "type": "zz"},
                 {"t": 1, "type": "vad"}, {"t": 1, "type": "config", "max_wait": -1},
                 {"t": 1, "type": "tool", "name": "x", "phase": "end"},
                 {"t": 1, "type": "tool", "name": "x", "phase": "mid"},
                 {"t": 9, "type": "end"}, {"t": 10, "type": "end"}, [1, 2], None))
    assert r["turns"][0]["reply_at"] == 2.2
    assert [c for _, c in r["errors"]] == ["out_of_order", "bad_t", "bad_type", "bad_field",
        "bad_config", "stray_tool", "bad_tool", "after_end", "bad_json", "bad_json"]

def test_backchannel_short_no_interrupt():
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 1, "type": "stt", "text": "Hi.", "final": True},
                 {"t": 1, "type": "vad", "speaking": False},
                 {"t": 2, "type": "agent_audio", "playing": True},
                 {"t": 3, "type": "vad", "speaking": True},
                 {"t": 3.1, "type": "vad", "speaking": False},
                 {"t": 3.2, "type": "stt", "text": "yeah", "final": True},
                 {"t": 5, "type": "vad", "speaking": True},
                 {"t": 5.1, "type": "vad", "speaking": False},
                 {"t": 5.2, "type": "stt", "text": "wait stop", "final": True}))
    assert r["interrupts"] == [{"at": 5, "turn": 1}]
    assert r["turns"][0]["reply_at"] == 1.5 and r["turns"][0]["latency"] == 1.0
    report(r)

def test_garbage():
    report(replay(["\x00", "1", '{"t":1e999,"type":"end"}', '{"t":true,"type":"end"}']))
    report(replay([]))


# --- regression tests for REVIEW.md findings ---

def V(t, s): return {"t": t, "type": "vad", "speaking": s}
def S(t, x, f=True): return {"t": t, "type": "stt", "text": x, "final": f}
def A(t, p): return {"t": t, "type": "agent_audio", "playing": p}
HI = [V(0, True), S(0.2, "Hi."), V(0.3, False)]   # turn 1 decided at 0.8

def test_r1_short_overlap_is_not_interrupt():
    r = replay(L(*HI, A(0.9, True), V(1.0, True), A(1.05, False), V(1.5, False), S(1.5, "yeah")))
    assert r["interrupts"] == [] and not r["turns"][0]["interrupted"]

def test_r2_agent_starts_while_user_speaking():
    r = replay(L(*HI, V(0.9, True), A(1.0, True), V(3.0, False), {"t": 9, "type": "end"}))
    assert r["interrupts"] == [{"at": 1.0, "turn": 1}]

def test_r3_words_after_agent_stopped_not_interrupt():
    r = replay(L(*HI, A(0.9, True), V(1.0, True), V(1.1, False), A(1.2, False),
                 V(1.4, True), S(1.9, "Tell me more."), V(2.0, False)))
    assert r["interrupts"] == []

def test_r4_non_latin_and_digits_are_real():
    for word in ("停下", "42"):
        r = replay(L(*HI, A(0.9, True), V(1.0, True), V(1.1, False), S(1.2, word)))
        assert r["interrupts"] == [{"at": 1.0, "turn": 1}], word

def test_r5_float_tie():
    r = replay(L(V(0, True), S(0.1, "hi."), V(0.1, False), V(0.3, True)), min_silence=0.2)
    assert r["turns"][0]["reply_at"] == 0.3 and len(r["turns"]) == 2

def test_r6_deadline_wins_tie_with_event():
    r = replay(L(V(0, True), V(1, False), S(1.5, "so"), {"t": 9, "type": "end"}), max_wait=0.5)
    assert r["turns"][0]["reply_at"] == 1.5 and r["turns"][0]["text"] == "so"

def test_r7_no_reply_past_end_of_log_either_way():
    assert replay(L(V(0, True), V(1, False)))["turns"][0]["reply_at"] is None
    assert replay(L(V(0, True), V(1, False), {"t": 2, "type": "end"}))["turns"][0]["reply_at"] is None
    assert replay(L(V(0, True), V(1, False), {"t": 4, "type": "end"}))["turns"][0]["reply_at"] == 4.0

def test_r9_trailing_partial_kept_in_text():
    r = replay(L(V(0, True), S(0.5, "Hi."), S(0.6, "and", False), V(1, False),
                 {"t": 9, "type": "end"}))
    assert r["turns"][0]["reply_at"] == 4.0 and r["turns"][0]["text"] == "Hi. and"

def test_r10_non_list_input():
    assert replay(5)["turns"] == []
    r = replay('{"t":0,"type":"vad","speaking":true}\n{"t":1,"type":"end"}')
    assert r["errors"] == [] and r["end"] == 1 and len(r["turns"]) == 1

def test_r11_huge_int_t_and_bad_kwargs():
    assert replay(['{"t": %s, "type": "end"}' % ("9" * 400)])["errors"] == [(1, "bad_t")]
    r = replay(L(V(0, True), S(0.1, "so"), V(1, False), {"t": 9, "type": "end"}), slow_silence="x")
    assert r["errors"] == [(0, "bad_config")] and r["turns"][0]["reply_at"] == 2.2

def test_r13_zero_setting_allowed():
    r = replay(L(V(0, True), S(0.1, "Hi."), V(1, False), {"t": 1, "type": "config", "min_silence": 0},
                 {"t": 2, "type": "end"}))
    assert r["errors"] == []

def test_r17_newline_in_text_stays_on_one_row():
    out = report(replay(L(V(0, True), S(0.1, "a\nb."), V(1, False), {"t": 9, "type": "end"})))
    assert " 1     1.500        -  0.000  no   a b." in out.splitlines()
