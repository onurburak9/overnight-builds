import json
from turn_replay import replay, report

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

def test_example_report():
    lines = L(
        {"t": 0.2, "type": "vad", "speaking": True},
        {"t": 1.0, "type": "stt", "text": "What time", "final": False},
        "{not json",
        {"t": 1.2, "type": "vad", "speaking": False},
        {"t": 1.3, "type": "stt", "text": "What time is it?", "final": True},
        {"t": 1.75, "type": "tool", "name": "clock", "phase": "start"},
        {"t": 2.0, "type": "tool", "name": "clock", "phase": "end"},
        {"t": 2.112, "type": "agent_audio", "playing": True},
        {"t": 2.5, "type": "vad", "speaking": True},
        {"t": 2.6, "type": "stt", "text": "ok", "final": False},
        {"t": 2.9, "type": "agent_audio", "playing": False},
        {"t": 3.0, "type": "vad", "speaking": False},
        {"t": 3.1, "type": "stt", "text": "ok", "final": False},
        {"t": 7.0, "type": "end"},
    )
    r = replay(lines)
    assert r["end"] == 7.0
    assert r["interrupts"] == [{"at": 2.8, "turn": 1}]
    print(report(r))
    assert report(r) == """TURN REPORT
turns: 2  interrupts: 1  errors: 1
 #  reply_at  latency  tools  int  text
 1     1.700    0.912  0.250  yes  What time is it?
 2     6.000        -  0.000  no   ok
latency p50: 0.912  p90: 0.912  max: 0.912
errors:
  line 3: bad_json"""

def test_errors():
    lines = ["", "# c", "[1]", '{"t":"x","type":"vad"}', '{"t":1,"type":"foo"}',
             '{"t":1,"type":"vad"}', '{"t":2,"type":"config","max_wait":-1}',
             '{"t":2,"type":"tool","name":"a","phase":"end"}',
             '{"t":2,"type":"tool","name":"a","phase":"start"}',
             '{"t":2,"type":"tool","name":"a","phase":"start"}',
             '{"t":1,"type":"vad","speaking":true}',
             '{"t":3,"type":"end"}', '{"t":4,"type":"vad","speaking":true}', 5]
    r = replay(lines)
    assert r["errors"] == [(3, "bad_json"), (4, "bad_t"), (5, "bad_type"), (6, "bad_field"),
        (7, "bad_config"), (8, "stray_tool"), (10, "bad_tool"), (11, "out_of_order"),
        (13, "after_end"), (14, "bad_json")]
    assert r["turns"] == [] and r["end"] == 3

def test_slow_and_partial_and_real_interrupt():
    r = replay(L(
        {"t": 0, "type": "vad", "speaking": True},
        {"t": 1, "type": "stt", "text": "so I was", "final": True},
        {"t": 1, "type": "vad", "speaking": False},
        {"t": 1.5, "type": "vad", "speaking": True},
        {"t": 2, "type": "vad", "speaking": False},
        {"t": 2.1, "type": "stt", "text": "thinking.", "final": True},
        {"t": 3, "type": "agent_audio", "playing": True},
        {"t": 3.1, "type": "vad", "speaking": True},
        {"t": 3.2, "type": "stt", "text": "wait stop", "final": False},
        {"t": 3.25, "type": "vad", "speaking": False},
    ))
    t1 = r["turns"][0]
    assert t1["text"] == "so I was thinking." and t1["reply_at"] == 2.5 and t1["latency"] == 1.0
    assert r["interrupts"] == [{"at": 3.2, "turn": 1}]
    assert r["turns"][1]["reply_at"] == 6.25 and r["end"] is None

def test_backchannel_ignored():
    r = replay(L(
        {"t": 0, "type": "agent_audio", "playing": True},
        {"t": 1, "type": "vad", "speaking": True},
        {"t": 1.1, "type": "stt", "text": "yeah", "final": True},
        {"t": 1.2, "type": "vad", "speaking": False},
        {"t": 9, "type": "end"},
    ))
    assert r["turns"] == [] and r["interrupts"] == []
    assert "p50: -" in report(r)


# ---- regression tests for REVIEW.md findings ----

def V(t, s): return {"t": t, "type": "vad", "speaking": s}
def A(t, p): return {"t": t, "type": "agent_audio", "playing": p}
def S(t, x, f=True): return {"t": t, "type": "stt", "text": x, "final": f}
def E(t): return {"t": t, "type": "end"}

def test_f1_huge_ints_do_not_crash():
    big = "1" * 400
    r = replay(['{"t":%s,"type":"end"}' % big,
                '{"t":1,"type":"config","max_wait":%s}' % big,
                '{"t":%s,"type":"end"}' % ("9" * 5000)])
    assert r["errors"] == [(1, "bad_t"), (2, "bad_config"), (3, "bad_t")]

def test_f2_real_turn_after_brief_overlap():
    r = replay(L(A(0, True), V(0.9, True), A(1.0, False),
                 S(3.0, "Can you book a table for two tonight?"), V(3.5, False), E(10)))
    assert [t["text"] for t in r["turns"]] == ["Can you book a table for two tonight?"]
    assert r["turns"][0]["reply_at"] == 4.0
    r = replay(L(V(5, True), S(6, "What is the weather?"), A(6.9, True), V(7, False), E(10)))
    assert [t["text"] for t in r["turns"]] == ["What is the weather?"]
    assert r["interrupts"] == []

def test_f3_late_finals_do_not_leak():
    r = replay(L(A(1, True), V(2, True), V(2.2, False), S(2.4, "yeah"), A(5, False),
                 V(6, True), S(6.5, "What time is it?"), V(7, False), E(10)))
    assert [t["text"] for t in r["turns"]] == ["What time is it?"]
    r = replay(L(V(0, True), S(0.5, "hello", False), V(1, False), S(4.5, "hello there."),
                 V(6, True), S(6.5, "Next?"), V(7, False), E(10)))
    assert [t["text"] for t in r["turns"]] == ["hello", "Next?"]

def test_f4_late_real_words_interrupt():
    r = replay(L(A(1, True), V(2, True), V(2.2, False), S(2.4, "stop talking please"), E(10)))
    assert r["interrupts"] == [{"at": 2.4, "turn": None}]
    assert [t["text"] for t in r["turns"]] == ["stop talking please"]

def test_f6_audio_started_before_reply_counts():
    r = replay(L(V(0, True), S(0.5, "Hi."), V(1, False), A(1.2, True), E(5)))
    t = r["turns"][0]
    assert t["reply_at"] == 1.5 and t["first_audio"] == 1.2 and t["latency"] == 0.2

def test_f7_trailing_partial():
    r = replay(L(V(0, True), S(0.5, "Book it."), S(0.8, "and also", False), V(1, False), E(9)))
    t = r["turns"][0]
    assert t["text"] == "Book it. and also" and t["reply_at"] == 2.2

def test_f8_interrupt_at_config_time():
    r = replay(L(A(0, True), V(1, True), {"t": 1.25, "type": "config", "interrupt_min": 0.1},
                 V(1.27, False), E(5)))
    assert r["interrupts"] == [{"at": 1.25, "turn": None}]

def test_f10_finished_heuristic():
    def reply(text):
        return replay(L(V(0, True), S(0.5, text), V(1, False), E(9)))["turns"][0]["reply_at"]
    assert reply("Well...") == 2.2
    assert reply("Really?\"") == 1.5
    assert reply("Done.)") == 1.5
    assert reply("本当？") == 1.5
    assert reply("…") == 2.2

def test_f11_backchannels():
    for word in ("mm-hmm", "mhmm"):
        r = replay(L(A(0, True), V(1, True), S(1.1, word), V(1.2, False), E(9)))
        assert r["interrupts"] == [] and r["turns"] == []
    r = replay(L(A(0, True), V(1, True), S(1.1, "ye", False), V(1.2, False), E(9)))
    assert r["interrupts"] == []

def test_f12_config_error_precedence():
    r = replay(['{"t":1,"type":"end"}', '{"t":2,"type":"config","min_silence":5}',
                '{"t":2,"type":"config","min_silence":-1}'])
    assert r["errors"] == [(2, "bad_config"), (3, "bad_config")]

def test_f13_bom():
    r = replay(['\ufeff{"t":2,"type":"end"}'])
    assert r["errors"] == [] and r["end"] == 2.0

def test_f14_open_tools_closed_at_last_event():
    r = replay(L(V(0, True), S(0.5, "Hi."), V(1, False),
                 {"t": 2, "type": "tool", "name": "x", "phase": "start"}, A(3, True)))
    assert r["turns"][0]["tools"] == ["x"] and r["turns"][0]["tool_time"] == 1.0

def test_f15_report_edges():
    res = {"turns": [{"text": "a\nb", "reply_at": 12345.0, "latency": None,
                      "tool_time": 12.5, "interrupted": False}], "errors": []}
    out = report(res).splitlines()
    head, row = out[2], out[3]
    assert row.endswith("a b")
    assert head.index("tools") + 5 == row.index("12.500") + 6
    assert head.index("int") == row.index("no ")

def test_f16_times_are_floats():
    r = replay(L(V(0, True), S(1, "Hi."), V(7, False), E(10)))
    assert isinstance(r["end"], float) and isinstance(r["turns"][0]["user_end"], float)
