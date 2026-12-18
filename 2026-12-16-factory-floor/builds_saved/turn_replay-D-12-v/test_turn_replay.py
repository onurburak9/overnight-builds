import json
from turn_replay import replay, report

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

def example():
    return L(
        {"t": 0.2, "type": "vad", "speaking": True},
        {"t": 1.2, "type": "vad", "speaking": False},
        "{not json",
        {"t": 1.3, "type": "stt", "text": "What time is it?", "final": True},
        {"t": 1.8, "type": "tool", "name": "clock", "phase": "start"},
        {"t": 2.05, "type": "tool", "name": "clock", "phase": "end"},
        {"t": 2.112, "type": "agent_audio", "playing": True},
        {"t": 2.5, "type": "vad", "speaking": True},
        {"t": 3.0, "type": "vad", "speaking": False},
        {"t": 3.0, "type": "agent_audio", "playing": False},
        {"t": 3.0, "type": "stt", "text": "ok", "final": False},
        {"t": 6.5, "type": "end"},
    )

def test_example_report():
    r = replay(example())
    assert report(r) == """TURN REPORT
turns: 2  interrupts: 1  errors: 1
 #  reply_at  latency  tools  int  text
 1     1.700    0.912  0.250  yes  What time is it?
 2     6.000        -  0.000  no   ok
latency p50: 0.912  p90: 0.912  max: 0.912
errors:
  line 3: bad_json"""
    assert r["interrupts"] == [{"at": 2.8, "turn": 1}]
    assert r["end"] == 6.5

def test_slow_silence_and_resume():
    r = replay(L(
        {"t": 0, "type": "vad", "speaking": True},
        {"t": 1, "type": "vad", "speaking": False},
        {"t": 1.1, "type": "stt", "text": "I want to", "final": True},
        {"t": 2.0, "type": "vad", "speaking": True},
        {"t": 3, "type": "vad", "speaking": False},
        {"t": 3.1, "type": "stt", "text": "book a table.", "final": True},
    ))
    assert len(r["turns"]) == 1
    t = r["turns"][0]
    assert t["text"] == "I want to book a table." and t["reply_at"] == 3.5

def test_backchannel_not_turn_and_real_interrupt():
    r = replay(L(
        {"t": 0, "type": "vad", "speaking": True},
        {"t": 1, "type": "vad", "speaking": False},
        {"t": 1.05, "type": "stt", "text": "Hi.", "final": True},
        {"t": 1.6, "type": "agent_audio", "playing": True},
        {"t": 2.0, "type": "vad", "speaking": True},
        {"t": 2.1, "type": "vad", "speaking": False},
        {"t": 2.2, "type": "stt", "text": "yeah", "final": True},
        {"t": 4.0, "type": "vad", "speaking": True},
        {"t": 4.1, "type": "stt", "text": "wait stop", "final": True},
        {"t": 4.2, "type": "vad", "speaking": False},
        {"t": 4.3, "type": "agent_audio", "playing": False},
    ))
    assert [t["text"] for t in r["turns"]] == ["Hi.", "wait stop"]
    assert r["interrupts"] == [{"at": 4.1, "turn": 1}]

def test_errors_never_crash():
    r = replay(L(
        "", "# c", "[1]", {"t": "x", "type": "vad"}, {"t": 1, "type": "zz"},
        {"t": 1, "type": "vad"}, {"t": 2, "type": "config", "max_wait": -1},
        {"t": 3, "type": "tool", "name": "a", "phase": "end"},
        {"t": 3, "type": "tool", "name": "", "phase": "start"},
        {"t": 4, "type": "config", "max_wait": 1}, {"t": 3.5, "type": "end"},
        {"t": 5, "type": "end"}, {"t": 6, "type": "vad", "speaking": True},
    ) + [None, 5])
    assert r["errors"] == [(3, "bad_json"), (4, "bad_t"), (5, "bad_type"), (6, "bad_field"),
        (7, "bad_config"), (8, "stray_tool"), (9, "bad_tool"), (11, "out_of_order"),
        (13, "after_end"), (14, "bad_json"), (15, "bad_json")]
    assert r["end"] == 5
    report(r)

def test_fuzz():
    import random
    rnd = random.Random(1)
    types = ["vad", "stt", "agent_audio", "tool", "config", "end", "x", None, 3]
    for _ in range(300):
        lines, t = [], 0.0
        for _ in range(rnd.randint(0, 40)):
            t += rnd.choice([0, 0.1, 0.5, 2, -1])
            ev = {"t": rnd.choice([t, t, t, "a", None, float("nan")]), "type": rnd.choice(types),
                  "speaking": rnd.choice([True, False, 1]), "playing": rnd.choice([True, False]),
                  "text": rnd.choice(["ok", "Hello.", "so", "", 5]), "final": rnd.choice([True, False]),
                  "name": rnd.choice(["a", "b", ""]), "phase": rnd.choice(["start", "end", "x"])}
            if rnd.random() < 0.3:
                ev = {"t": t, "type": "config", rnd.choice(["max_wait", "zz", "interrupt_min"]): rnd.choice([1, -1, "x"])}
            lines.append(rnd.choice([json.dumps(ev), json.dumps(ev), "{", "", "# x", "null"]))
        report(replay(lines))

def test_interrupt_before_first_turn_counted():
    r = replay(L(
        {"t": 0, "type": "agent_audio", "playing": True},
        {"t": 0.5, "type": "vad", "speaking": True},
        {"t": 2.0, "type": "stt", "text": "Stop talking please.", "final": True},
        {"t": 2.1, "type": "vad", "speaking": False},
        {"t": 3, "type": "agent_audio", "playing": False},
        {"t": 5, "type": "end"},
    ))
    assert len(r["interrupts"]) == 1 and r["interrupts"][0]["at"] == 0.8

def test_audio_before_replayed_reply_at_gives_latency():
    r = replay(L(
        {"t": 0, "type": "vad", "speaking": True},
        {"t": 0.9, "type": "stt", "text": "Hi.", "final": True},
        {"t": 1.0, "type": "vad", "speaking": False},
        {"t": 1.2, "type": "agent_audio", "playing": True},
        {"t": 3, "type": "agent_audio", "playing": False},
        {"t": 4, "type": "end"},
    ))
    t = r["turns"][0]
    assert t["reply_at"] == 1.5 and t["first_audio"] == 1.2 and t["latency"] == 0.2
