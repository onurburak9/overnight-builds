import json
from turn_replay import replay, report

def vad(t, s): return json.dumps({"t": t, "type": "vad", "speaking": s})
def stt(t, x, f): return json.dumps({"t": t, "type": "stt", "text": x, "final": f})
def audio(t, p): return json.dumps({"t": t, "type": "agent_audio", "playing": p})
def end(t): return json.dumps({"t": t, "type": "end"})

def test_f1_final_then_partial_uses_last_final():
    r = replay([vad(0, True), stt(0.8, "What time is it?", True), stt(0.9, "uh", False),
                vad(1.0, False), end(10)])
    assert r["turns"][0]["reply_at"] == 1.5

def test_f1_only_partial_still_max_wait():
    r = replay([vad(0, True), stt(0.8, "What time", False), vad(1.0, False), end(10)])
    assert r["turns"][0]["reply_at"] == 4.0

def test_f2_tiny_overlap_backchannel_no_interrupt():
    r = replay([vad(0, True), stt(0.5, "Hi.", True), vad(1, False), audio(2, True),
                vad(2.5, True), audio(2.51, False), vad(3.5, False), stt(3.6, "yeah", True),
                end(10)])
    assert r["interrupts"] == []

def test_f3_user_started_before_agent():
    r = replay([vad(0, True), stt(0.5, "Hi.", True), vad(1, False), vad(1.9, True),
                audio(2, True), vad(4, False), stt(4.1, "Hello there", True), end(10)])
    assert r["interrupts"] == [{"at": 2, "turn": 1}]
    assert r["turns"][0]["interrupted"] is True

def test_f3_long_overlap_alone():
    r = replay([vad(0, True), stt(0.5, "Hi.", True), vad(1, False), vad(1.9, True),
                audio(2, True), vad(2.4, False), stt(2.5, "mm", True), end(10)])
    assert r["interrupts"] == [{"at": 2, "turn": 1}]

def test_f4_real_words_after_overlap_not_interrupt():
    r = replay([vad(0, True), stt(0.5, "Hi.", True), vad(1, False), audio(2, True),
                vad(2.1, True), vad(2.2, False), audio(2.3, False), stt(2.4, "yeah", True),
                vad(2.6, True), vad(3.5, False), stt(3.6, "Book a table.", True), end(10)])
    assert r["interrupts"] == []

def test_f5_late_final_real_words_over_agent():
    r = replay([vad(0, True), stt(0.5, "Hi.", True), vad(1, False), audio(2, True),
                vad(2.1, True), vad(2.2, False), stt(2.25, "Yeah.", True),
                stt(3.0, "Cancel my order", True), end(10)])
    assert r["turns"][1]["text"] == "Yeah. Cancel my order"
    assert r["interrupts"] == [{"at": 2.1, "turn": 1}]
    report(r)

def test_fuzz_never_crashes():
    import random
    rnd = random.Random(1)
    kinds = [lambda t: vad(t, rnd.random() < .5), lambda t: stt(t, rnd.choice(["ok", "Go.", "x"]), rnd.random() < .5),
             lambda t: audio(t, rnd.random() < .5),
             lambda t: json.dumps({"t": t, "type": "tool", "name": rnd.choice("ab"), "phase": rnd.choice(["start", "end"])}),
             lambda t: json.dumps({"t": t, "type": "config", "interrupt_min": rnd.random()}), lambda t: "{bad"]
    for _ in range(300):
        t, lines = 0.0, []
        for _ in range(40):
            t += rnd.random() * (1 if rnd.random() < .9 else -1)
            lines.append(rnd.choice(kinds)(round(t, 3)))
        r = replay(lines)
        assert not any(c == "bad_field" for _, c in r["errors"])  # no internal exceptions
        report(r)
