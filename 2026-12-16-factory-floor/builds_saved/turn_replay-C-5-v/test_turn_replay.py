import json
from turn_replay import replay, report

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

EXAMPLE = L(
    {"t": 0.0, "type": "vad", "speaking": True},
    {"t": 0.5, "type": "stt", "text": "what time", "final": False},
    "{oops",
    {"t": 1.2, "type": "vad", "speaking": False},
    {"t": 1.5, "type": "stt", "text": "What time is it?", "final": True},
    {"t": 1.8, "type": "tool", "name": "clock", "phase": "start"},
    {"t": 2.05, "type": "tool", "name": "clock", "phase": "end"},
    {"t": 2.112, "type": "agent_audio", "playing": True},
    {"t": 2.5, "type": "vad", "speaking": True},
    {"t": 2.9, "type": "agent_audio", "playing": False},
    {"t": 3.0, "type": "stt", "text": "ok", "final": True},
    {"t": 4.8, "type": "vad", "speaking": False},
    {"t": 7.0, "type": "end"},
)

def test_example():
    r = replay(EXAMPLE)
    assert r["errors"] == [(3, "bad_json")]
    assert r["interrupts"] == [{"at": 2.8, "turn": 1}]
    t1, t2 = r["turns"]
    assert t1["reply_at"] == 1.7 and t1["latency"] == 0.912 and t1["tool_time"] == 0.25
    assert t1["tools"] == ["clock"] and t1["interrupted"]
    assert t2["text"] == "ok" and t2["reply_at"] == 6.0 and t2["latency"] is None
    expected = """TURN REPORT
turns: 2  interrupts: 1  errors: 1
 #  reply_at  latency  tools  int  text
 1     1.700    0.912  0.250  yes  What time is it?
 2     6.000        -  0.000  no   ok
latency p50: 0.912  p90: 0.912  max: 0.912
errors:
  line 3: bad_json"""
    assert report(r) == expected

def test_errors():
    r = replay(L(
        "", "# c", {"t": "x", "type": "vad"}, {"t": 1, "type": "zz"},
        {"t": 2, "type": "vad"}, {"t": 1, "type": "vad", "speaking": True},
        {"t": 3, "type": "config", "max_wait": -1}, {"t": 3, "type": "tool", "name": "a", "phase": "end"},
        {"t": 3, "type": "tool", "name": "a", "phase": "mid"}, {"t": 4, "type": "end"},
        {"t": 5, "type": "vad", "speaking": True}, "[1]", {"t": True, "type": "end"},
        {"t": 3.5, "type": "tool", "name": "b", "phase": "start"}))
    assert r["end"] == 4
    assert r["errors"] == [(3, "bad_t"), (4, "bad_type"), (5, "bad_field"),
        (7, "bad_config"), (8, "stray_tool"), (9, "bad_tool"), (11, "after_end"),
        (12, "bad_json"), (13, "bad_t"), (14, "after_end")]

def test_out_of_order_and_slow():
    r = replay(L({"t": 2, "type": "vad", "speaking": True}, {"t": 1, "type": "vad", "speaking": False},
        {"t": 2.5, "type": "stt", "text": "well I think", "final": True},
        {"t": 3, "type": "vad", "speaking": False}, {"t": 10, "type": "end"}))
    assert r["errors"] == [(2, "out_of_order")]
    assert r["turns"][0]["reply_at"] == 4.2

def test_partial_max_wait_and_resume():
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
        {"t": 0.5, "type": "stt", "text": "so", "final": False},
        {"t": 1, "type": "vad", "speaking": False},
        {"t": 2, "type": "vad", "speaking": True},
        {"t": 2.5, "type": "stt", "text": "So yes.", "final": True},
        {"t": 3, "type": "vad", "speaking": False},
        {"t": 3.2, "type": "config", "min_silence": 0.2},
        {"t": 9, "type": "end"}))
    assert len(r["turns"]) == 1 and r["turns"][0]["reply_at"] == 3.5
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
        {"t": 1, "type": "vad", "speaking": False}, {"t": 5, "type": "end"}))
    assert r["turns"][0]["reply_at"] == 4.0

def test_real_words_interrupt_and_backchannel():
    base = [{"t": 0, "type": "vad", "speaking": True},
        {"t": 0.5, "type": "stt", "text": "Hi.", "final": True},
        {"t": 1, "type": "vad", "speaking": False},
        {"t": 2, "type": "agent_audio", "playing": True},
        {"t": 3, "type": "vad", "speaking": True}]
    r = replay(L(*base, {"t": 3.1, "type": "stt", "text": "yeah", "final": True},
        {"t": 3.15, "type": "vad", "speaking": False},
        {"t": 4, "type": "agent_audio", "playing": False}, {"t": 9, "type": "end"}))
    assert r["interrupts"] == [] and len(r["turns"]) == 1
    r = replay(L(*base, {"t": 3.1, "type": "vad", "speaking": False},
        {"t": 3.2, "type": "stt", "text": "stop please", "final": True}, {"t": 9, "type": "end"}))
    assert r["interrupts"] == [{"at": 3.2, "turn": 1}]
    assert r["turns"][1]["text"] == "stop please" and r["turns"][1]["user_end"] == 3.1

def test_never_crash():
    for junk in [None, 5, [None, 3, b'{"t":1,"type":"end"}'], "garbage\n{}"]:
        r = replay(junk); report(r)
    assert "errors: none" in report(replay([]))


# --- regression tests for REVIEW.md findings fixed by the fixer ---

def J(**k):
    return json.dumps(k)

def test_huge_int_no_crash():
    r = replay(['{"t": 1' + '0' * 400 + ', "type": "end"}'])
    assert r["errors"] == [(1, "bad_t")]
    r = replay([J(t=0, type="config", min_silence=10**400)])
    assert r["errors"] == [(1, "bad_config")]

def test_backchannel_does_not_leak():
    head = [J(t=0, type="agent_audio", playing=True), J(t=1, type="vad", speaking=True),
            J(t=1.1, type="stt", text="yeah", final=True), J(t=1.2, type="vad", speaking=False),
            J(t=5, type="agent_audio", playing=False), J(t=6, type="vad", speaking=True),
            J(t=7, type="vad", speaking=False)]
    r = replay(head + [J(t=7.2, type="stt", text="What time is it?", final=True), J(t=20, type="end")])
    assert [t["text"] for t in r["turns"]] == ["What time is it?"]
    r = replay(head + [J(t=20, type="end")])
    assert r["turns"][0]["text"] == "" and r["turns"][0]["reply_at"] == 10.0

def test_backchannel_restores_pending_wait():
    r = replay([J(t=0, type="vad", speaking=True), J(t=0.5, type="stt", text="Hi there", final=True),
                J(t=1, type="vad", speaking=False), J(t=1.5, type="agent_audio", playing=True),
                J(t=1.6, type="vad", speaking=True), J(t=1.7, type="vad", speaking=False),
                J(t=9, type="end")])
    assert len(r["turns"]) == 1 and r["turns"][0]["reply_at"] == 2.2
    assert r["turns"][0]["text"] == "Hi there" and r["turns"][0]["first_audio"] == 1.5

def test_pending_turn_flushed_at_end():
    r = replay([J(t=0, type="vad", speaking=True), J(t=1, type="vad", speaking=False),
                J(t=1.1, type="stt", text="Hi.", final=True), J(t=1.2, type="end")])
    assert len(r["turns"]) == 1 and r["turns"][0]["reply_at"] == 1.5
    r = replay([J(t=0, type="vad", speaking=True), J(t=1, type="vad", speaking=False)])
    assert r["turns"][0]["reply_at"] == 4.0 and r["end"] is None

def test_audio_during_wait_is_first_audio():
    r = replay([J(t=0, type="vad", speaking=True), J(t=0.5, type="stt", text="Hi.", final=True),
                J(t=1, type="vad", speaking=False), J(t=1.35, type="agent_audio", playing=True),
                J(t=5, type="end")])
    t = r["turns"][0]
    assert t["reply_at"] == 1.5 and t["first_audio"] == 1.35 and t["latency"] == 0.35

def test_tool_before_first_turn_counted():
    r = replay([J(t=0, type="tool", name="x", phase="start"), J(t=0.1, type="vad", speaking=True),
                J(t=1, type="vad", speaking=False), J(t=1.5, type="stt", text="hi", final=True),
                J(t=1.6, type="tool", name="x", phase="end"), J(t=9, type="end")])
    assert r["turns"][0]["tools"] == ["x"] and r["turns"][0]["tool_time"] == 1.6
    assert r["errors"] == []

def test_bom_curly_quotes_and_newline_text():
    r = replay(["\ufeff" + J(t=0, type="end")])
    assert r["errors"] == [] and r["end"] == 0
    r = replay([J(t=0, type="vad", speaking=True), J(t=0.5, type="stt", text="Hi.", final=True),
                J(t=1, type="vad", speaking=False), J(t=2, type="agent_audio", playing=True),
                J(t=3, type="vad", speaking=True), J(t=3.05, type="stt", text="ok\u2019", final=True),
                J(t=3.1, type="vad", speaking=False), J(t=9, type="end")])
    assert r["interrupts"] == []
    res = {"turns": [{"n": 1, "text": "a\nb", "reply_at": 1.0, "latency": None,
                      "tool_time": 0.0, "interrupted": False}]}
    assert " 1     1.000        -  0.000  no   a b" in report(res).splitlines()
