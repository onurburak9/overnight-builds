import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from turn_replay import replay, report

def J(**k): return json.dumps(k)

EXAMPLE = [
    J(t=0.0, type="vad", speaking=True),
    J(t=0.9, type="stt", text="What time", final=False),
    "{not json",
    J(t=1.2, type="vad", speaking=False),
    J(t=1.25, type="stt", text="What time is it?", final=True),
    J(t=1.8, type="tool", name="clock", phase="start"),
    J(t=2.05, type="tool", name="clock", phase="end"),
    J(t=2.112, type="agent_audio", playing=True),
    J(t=2.5, type="vad", speaking=True),
    J(t=2.9, type="agent_audio", playing=False),
    J(t=2.95, type="stt", text="ok", final=False),
    J(t=3.0, type="vad", speaking=False),
    J(t=7.0, type="end"),
]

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
    assert r["end"] == 7.0

def test_silences():
    base = [J(t=0, type="vad", speaking=True), J(t=1, type="vad", speaking=False)]
    r = replay(base + [J(t=1.1, type="stt", text="hello there", final=True), J(t=9, type="end")])
    assert r["turns"][0]["reply_at"] == 2.2
    r = replay(base + [J(t=1.1, type="stt", text="hello", final=False), J(t=9, type="end")])
    assert r["turns"][0]["reply_at"] == 4.0
    r = replay(base + [J(t=1.1, type="stt", text="hi.", final=True), J(t=1.2, type="vad", speaking=True),
                       J(t=1.4, type="vad", speaking=False), J(t=9, type="end")])
    assert len(r["turns"]) == 1 and r["turns"][0]["reply_at"] == 1.9
    r = replay(base + [J(t=1.1, type="stt", text="hello", final=False), J(t=2, type="end")])
    assert r["turns"][0]["reply_at"] is None

def test_config_and_errors():
    lines = ["", "# c", J(t=0, type="config", min_silence=0.2),
             J(t=0, type="config", bogus=1), J(t=0, type="config", max_wait=-1),
             J(t=0, type="vad", speaking=True), J(t=-1, type="vad", speaking=False),
             J(t="x", type="vad"), J(t=0.1, type="nope"), J(t=0.5, type="vad"),
             J(t=1, type="vad", speaking=False), J(t=0.5, type="vad", speaking=True),
             J(t=1.0, type="stt", text="Hi!", final=True),
             J(t=1.0, type="tool", name="x", phase="end"),
             J(t=1.0, type="tool", phase="start"),
             J(t=2, type="end"), J(t=3, type="vad", speaking=True), "[1]", J(t=True, type="end")]
    r = replay(lines)
    assert r["turns"][0]["reply_at"] == 1.2
    assert r["errors"] == [(4, "bad_config"), (5, "bad_config"), (7, "bad_t"), (8, "bad_t"),
                           (9, "bad_type"), (10, "bad_field"), (12, "out_of_order"),
                           (14, "stray_tool"), (15, "bad_tool"), (17, "after_end"),
                           (18, "bad_json"), (19, "bad_t")]
    report(r)

def test_backchannel_no_interrupt_and_real_interrupt():
    head = [J(t=0, type="vad", speaking=True), J(t=0.5, type="stt", text="Tell me a story.", final=True),
            J(t=1, type="vad", speaking=False), J(t=1.6, type="agent_audio", playing=True)]
    r = replay(head + [J(t=2, type="vad", speaking=True), J(t=2.1, type="vad", speaking=False),
                       J(t=2.2, type="stt", text="Yeah.", final=True), J(t=9, type="end")])
    assert r["interrupts"] == [] and r["turns"][0]["interrupted"] is False
    r = replay(head + [J(t=2, type="vad", speaking=True), J(t=2.1, type="vad", speaking=False),
                       J(t=2.2, type="stt", text="Stop please", final=True), J(t=9, type="end")])
    assert r["interrupts"] == [{"at": 2, "turn": 1}]

def test_never_crashes():
    import random
    rnd = random.Random(1)
    vals = [None, True, 1, -1, "a", 0.5, [], {}, float("nan")]
    for _ in range(3000):
        lines = []
        for i in range(rnd.randint(0, 15)):
            ev = {"t": rnd.choice(vals + [i * 0.3] * 5), "type": rnd.choice(["vad", "stt", "agent_audio", "tool", "config", "end", "x"])}
            for k in ["speaking", "text", "final", "playing", "name", "phase", "min_silence"]:
                if rnd.random() < 0.5:
                    ev[k] = rnd.choice(vals + ["start", "end", "ok", "Hi."])
            try:
                lines.append(json.dumps(ev))
            except ValueError:
                pass
        report(replay(lines + [None, 5, "NaN"]))


# --- regression tests for REVIEW.md findings (fixer) ---

def test_huge_int_does_not_crash():
    big = "1" + "0" * 400
    r = replay(['{"t": %s, "type": "end"}' % big])
    assert r["errors"] == [(1, "bad_t")] and r["end"] is None
    r = replay(['{"t": 1, "type": "config", "max_wait": %s}' % big])
    assert r["errors"] == [(1, "bad_config")]

def test_second_long_overlap_same_turn_interrupts():
    lines = [J(t=0, type="agent_audio", playing=True),
             J(t=1.0, type="vad", speaking=True), J(t=1.2, type="vad", speaking=False),
             J(t=1.3, type="vad", speaking=True), J(t=2.0, type="vad", speaking=False),
             J(t=2.1, type="stt", text="yeah", final=True), J(t=5, type="end")]
    r = replay(lines)
    assert len(r["interrupts"]) == 1
    # two short overlaps stay below interrupt_min each: no interrupt
    short = [J(t=0, type="agent_audio", playing=True),
             J(t=1.0, type="vad", speaking=True), J(t=1.2, type="vad", speaking=False),
             J(t=1.3, type="vad", speaking=True), J(t=1.5, type="vad", speaking=False),
             J(t=1.6, type="stt", text="yeah", final=True), J(t=5, type="end")]
    assert replay(short)["interrupts"] == []

def test_trailing_partial_does_not_override_final():
    lines = [J(t=1, type="vad", speaking=True),
             J(t=1.5, type="stt", text="Hello there.", final=True),
             J(t=1.8, type="stt", text="and", final=False),
             J(t=2, type="vad", speaking=False), J(t=9, type="end")]
    assert replay(lines)["turns"][0]["reply_at"] == 2.5
    lines[1] = J(t=1.5, type="stt", text="Hello there", final=True)
    assert replay(lines)["turns"][0]["reply_at"] == 3.2
