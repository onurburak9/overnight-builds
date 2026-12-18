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


# --- regression tests for REVIEW.md findings ---

def test_reply_not_before_deciding_final():  # review 1
    r = replay([J(t=0, type="vad", speaking=True), J(t=0.9, type="stt", text="hi", final=False),
                J(t=1, type="vad", speaking=False), J(t=2, type="stt", text="Hi.", final=True),
                J(t=3, type="end")])
    assert r["turns"][0]["reply_at"] == 2.0

HEAD = [J(t=0, type="vad", speaking=True), J(t=0.5, type="stt", text="Hello.", final=True),
        J(t=1, type="vad", speaking=False), J(t=1.6, type="agent_audio", playing=True)]

def test_second_overlap_same_turn():  # review 2
    r = replay(HEAD + [J(t=2.0, type="vad", speaking=True), J(t=2.1, type="vad", speaking=False),
                       J(t=2.3, type="vad", speaking=True), J(t=2.9, type="vad", speaking=False),
                       J(t=3.0, type="stt", text="yeah", final=True), J(t=9, type="end")])
    assert r["interrupts"] == [{"at": 2.3, "turn": 1}]

def test_one_interrupt_per_user_turn():
    r = replay(HEAD + [J(t=2.0, type="vad", speaking=True), J(t=2.5, type="vad", speaking=False),
                       J(t=2.6, type="vad", speaking=True), J(t=3.2, type="vad", speaking=False),
                       J(t=3.3, type="stt", text="Wait, stop", final=True), J(t=9, type="end")])
    assert r["interrupts"] == [{"at": 2.0, "turn": 1}]

def test_audio_starts_while_user_speaking():  # review 3
    r = replay(HEAD + [J(t=1.7, type="agent_audio", playing=False), J(t=3.0, type="vad", speaking=True),
                       J(t=3.1, type="agent_audio", playing=True), J(t=4, type="vad", speaking=False),
                       J(t=9, type="end")])
    assert r["interrupts"] == [{"at": 3.1, "turn": 1}]

def test_real_speech_in_partial_only_turn():  # review 4
    r = replay(HEAD + [J(t=2.0, type="vad", speaking=True), J(t=2.1, type="stt", text="stop talking", final=False),
                       J(t=2.2, type="vad", speaking=False), J(t=9, type="end")])
    assert r["interrupts"] == [{"at": 2.0, "turn": 1}]
    r = replay(HEAD + [J(t=2.0, type="vad", speaking=True), J(t=2.1, type="stt", text="ok", final=False),
                       J(t=2.2, type="vad", speaking=False), J(t=9, type="end")])
    assert r["interrupts"] == []

def test_tool_goes_to_turn_awaiting_reply():  # review 7
    r = replay(HEAD + [J(t=1.7, type="agent_audio", playing=False),
                       J(t=5, type="vad", speaking=True), J(t=5.2, type="stt", text="Weather?", final=True),
                       J(t=5.5, type="vad", speaking=False), J(t=5.6, type="tool", name="w", phase="start"),
                       J(t=5.8, type="tool", name="w", phase="end"), J(t=9, type="end")])
    t1, t2 = r["turns"]
    assert t1["tools"] == [] and t2["tools"] == ["w"] and t2["tool_time"] == 0.2

def test_final_then_partial_uses_final():  # review 8
    r = replay([J(t=0, type="vad", speaking=True), J(t=0.5, type="stt", text="What time is it?", final=True),
                J(t=0.8, type="stt", text="um", final=False), J(t=1, type="vad", speaking=False),
                J(t=9, type="end")])
    assert r["turns"][0]["reply_at"] == 1.5

def test_backchannel_phrases():  # review 13
    from turn_replay import _is_backchannel
    assert _is_backchannel("Got it.") and _is_backchannel("ok yeah")
    assert not _is_backchannel("it") and not _is_backchannel("got milk")

def test_odd_inputs_and_newline_text():  # review 14, 15
    assert replay(None)["turns"] == []
    one = J(t=0, type="end")
    assert replay(one) == {"turns": [], "interrupts": [], "errors": [], "end": 0}
    r = replay([J(t=0, type="vad", speaking=True), J(t=0.5, type="stt", text="a\nb.", final=True),
                J(t=1, type="vad", speaking=False), J(t=9, type="end")])
    assert report(r).splitlines()[3].endswith("a b.")
