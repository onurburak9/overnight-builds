import json
from turn_replay import replay, report

def J(**k): return json.dumps(k)

def sample():
    return [
        J(t=0.0, type="config", min_silence=0.5),
        J(t=0.2, type="vad", speaking=True),
        "{not json",
        J(t=1.0, type="stt", text="What time is it?", final=True),
        J(t=1.2, type="vad", speaking=False),
        J(t=1.8, type="tool", name="clock", phase="start"),
        J(t=2.05, type="tool", name="clock", phase="end"),
        J(t=2.112, type="agent_audio", playing=True),
        J(t=2.5, type="vad", speaking=True),
        J(t=2.6, type="stt", text="wait actually", final=False),
        J(t=2.7, type="agent_audio", playing=False),
        "",
        "# comment",
        J(t=3.0, type="stt", text="ok", final=True),
        J(t=4.8, type="vad", speaking=False),
        J(t=7.0, type="end"),
    ]

def test_sample_report():
    r = replay(sample())
    assert r["end"] == 7.0
    assert r["interrupts"] == [{"at": 2.6, "turn": 1}]
    rep = report(r)
    expected = """TURN REPORT
turns: 2  interrupts: 1  errors: 1
 #  reply_at  latency  tools  int  text
 1     1.700    0.912  0.250  yes  What time is it?
 2     6.000        -  0.000  no   ok
latency p50: 0.912  p90: 0.912  max: 0.912
errors:
  line 3: bad_json"""
    assert rep == expected, rep

def test_errors():
    lines = [J(t=1, type="vad", speaking=True), J(t=0.5, type="vad", speaking=False),
             J(t="x", type="vad"), J(t=1, type="nope"), J(t=1, type="vad"),
             J(t=1, type="config", max_wait="a"), J(t=1, type="tool", name="a", phase="end"),
             J(t=1, type="tool", name="a", phase="go"), J(t=2, type="end"), J(t=3, type="vad", speaking=True),
             "[1]", None]
    r = replay(lines)
    assert [c for _, c in r["errors"]] == ["out_of_order", "bad_t", "bad_type", "bad_field",
        "bad_config", "stray_tool", "bad_tool", "after_end", "bad_json", "bad_json"]

def test_partial_waits_max():
    r = replay([J(t=0, type="vad", speaking=True), J(t=0.5, type="stt", text="so I", final=False),
                J(t=1, type="vad", speaking=False), J(t=10, type="end")])
    assert r["turns"][0]["reply_at"] == 4.0

def test_backchannel_long_overlap():
    base = [J(t=0, type="stt", text="Hi.", final=True), J(t=1, type="agent_audio", playing=True),
            J(t=2, type="vad", speaking=True), J(t=2.1, type="stt", text="yeah", final=True),
            J(t=2.2, type="vad", speaking=False), J(t=5, type="end")]
    r = replay(base)
    assert r["interrupts"] == [] and len(r["turns"]) == 1
    base[4] = J(t=2.4, type="vad", speaking=False)
    r = replay(base)
    assert r["interrupts"] == [{"at": 2.3, "turn": 1}]

def test_garbage_never_crashes():
    import random
    rnd = random.Random(1)
    for _ in range(300):
        lines = []
        for _ in range(20):
            lines.append(rnd.choice([J(t=rnd.random()*5, type=rnd.choice(["vad","stt","agent_audio","tool","config","end","x"]),
                speaking=rnd.random()<.5, playing=rnd.random()<.5, text=rnd.choice(["ok","Hello.","so"]),
                final=rnd.random()<.5, name=rnd.choice(["a","b"]), phase=rnd.choice(["start","end"]), max_wait=rnd.random()),
                "{", "", "#", "3"]))
        report(replay(lines))


# ---- regression tests for REVIEW.md findings (fixer) ----

def _turns(r):
    return [(x["text"], x["reply_at"], x["first_audio"], x["latency"]) for x in r["turns"]]

def test_huge_ints_never_crash():
    assert replay(['{"t": 1' + '0' * 400 + ', "type": "end"}'])["errors"] == [(1, "bad_t")]
    big = '{"t":0,"type":"config","max_wait":1' + '0' * 400 + '}'
    assert replay([big])["errors"] == [(1, "bad_config")]
    assert replay([], max_wait=10 ** 400)["turns"] == []

def test_turn_started_over_agent_kept_when_real():
    r = replay([J(t=0, type="stt", text="Hi.", final=True), J(t=0.6, type="agent_audio", playing=True),
                J(t=1.0, type="vad", speaking=True), J(t=1.1, type="agent_audio", playing=False),
                J(t=2.0, type="stt", text="Actually cancel my order.", final=True),
                J(t=3.0, type="vad", speaking=False), J(t=5, type="end")])
    assert [t["text"] for t in r["turns"]] == ["Hi.", "Actually cancel my order."]
    assert r["turns"][1]["reply_at"] == 3.5

def test_reply_never_before_deciding_event():
    r = replay([J(t=0, type="vad", speaking=True), J(t=0.5, type="stt", text="what time", final=False),
                J(t=1, type="vad", speaking=False), J(t=2, type="stt", text="What time is it?", final=True),
                J(t=2.5, type="end")])
    assert r["turns"][0]["reply_at"] == 2.0
    r = replay([J(t=0, type="vad", speaking=True), J(t=1, type="vad", speaking=False),
                J(t=2, type="config", max_wait=0.5), J(t=3, type="end")])
    assert r["turns"][0]["reply_at"] == 2.0

def test_log_end_same_policy_with_or_without_end():
    lines = [J(t=0, type="stt", text="hm", final=False), J(t=0.1, type="vad", speaking=False)]
    a = replay(lines)
    b = replay(lines + [J(t=0.1, type="end")])
    assert _turns(a) == _turns(b) == [("hm", None, None, None)]
    lines = [J(t=0, type="stt", text="Hi.", final=True), J(t=0.6, type="tool", name="x", phase="start"),
             J(t=0.6, type="agent_audio", playing=True), J(t=1.0, type="vad", speaking=True)]
    a = replay(lines)
    b = replay(lines + [J(t=1.0, type="end")])
    assert a["interrupts"] == b["interrupts"] == []
    assert a["turns"][0]["tool_time"] == b["turns"][0]["tool_time"] == 0.4

def test_early_agent_audio_closes_turn():
    r = replay([J(t=0, type="vad", speaking=True), J(t=0.9, type="stt", text="Hi.", final=True),
                J(t=1, type="vad", speaking=False), J(t=1.2, type="agent_audio", playing=True),
                J(t=3, type="end")])
    assert _turns(r) == [("Hi.", 1.2, 1.2, 0.2)]

def test_empty_final_keeps_punctuation():
    r = replay([J(t=0, type="stt", text="Done.", final=True), J(t=0.1, type="stt", text="  ", final=True),
                J(t=5, type="end")])
    assert r["turns"][0]["reply_at"] == 0.5

def test_report_tolerates_odd_rows():
    out = report({"turns": [{"n": 1, "text": "a\nb", "tool_time": "x", "reply_at": None, "latency": "q"}]})
    assert " 1         -        -      -  no   a b" in out.splitlines()
