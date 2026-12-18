import json, pytest
from turn_replay import replay, report

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

EXAMPLE = L(
    {"t": 0.0, "type": "vad", "speaking": True},
    {"t": 1.0, "type": "stt", "text": "What time", "final": False},
    "{bad",
    {"t": 1.2, "type": "vad", "speaking": False},
    {"t": 1.3, "type": "stt", "text": "What time is it?", "final": True},
    {"t": 1.75, "type": "tool", "name": "clock", "phase": "start"},
    {"t": 2.0, "type": "tool", "name": "clock", "phase": "end"},
    {"t": 2.112, "type": "agent_audio", "playing": True},
    {"t": 3.0, "type": "vad", "speaking": True},
    {"t": 3.5, "type": "agent_audio", "playing": False},
    {"t": 3.6, "type": "vad", "speaking": False},
    {"t": 4.0, "type": "stt", "text": "ok", "final": False},
    {"t": 9.0, "type": "end"},
)

def test_example_report():
    r = replay(EXAMPLE)
    assert report(r) == """TURN REPORT
turns: 2  interrupts: 1  errors: 1
 #  reply_at  latency  tools  int  text
 1     1.700    0.912  0.250  yes  What time is it?
 2     6.600        -  0.000  no   ok
latency p50: 0.912  p90: 0.912  max: 0.912
errors:
  line 3: bad_json"""
    assert r["interrupts"] == [{"at": 3.0, "turn": 1}]
    assert r["end"] == 9.0

def test_slow_and_real_speech_interrupt():
    r = replay(L(
        {"t": 0, "type": "vad", "speaking": True},
        {"t": 1, "type": "vad", "speaking": False},
        {"t": 1.1, "type": "stt", "text": "so I was thinking", "final": True},
        {"t": 2.5, "type": "agent_audio", "playing": True},
        {"t": 3.0, "type": "vad", "speaking": True},
        {"t": 3.1, "type": "vad", "speaking": False},
        {"t": 3.2, "type": "stt", "text": "wait stop", "final": True},
    ))
    assert r["turns"][0]["reply_at"] == 2.2
    assert r["interrupts"] == [{"at": 3.0, "turn": 1}]

def test_backchannel_short_no_interrupt():
    r = replay(L(
        {"t": 0, "type": "stt", "text": "Hi.", "final": True},
        {"t": 1, "type": "agent_audio", "playing": True},
        {"t": 2, "type": "vad", "speaking": True},
        {"t": 2.1, "type": "vad", "speaking": False},
        {"t": 2.2, "type": "stt", "text": "yeah", "final": True},
        {"t": 2.3, "type": "end"},
    ))
    assert r["interrupts"] == []
    assert len(r["turns"]) == 1

def test_errors():
    r = replay(L(
        "", "# c", "[1]", {"t": "x", "type": "vad"}, {"t": 1, "type": "nope"},
        {"t": 2, "type": "vad"}, {"t": 2, "type": "config", "max_wait": -1},
        {"t": 2, "type": "tool", "name": "a", "phase": "end"},
        {"t": 1, "type": "vad", "speaking": True},
        {"t": 3, "type": "end"}, {"t": 4, "type": "vad", "speaking": True},
    ))
    assert r["errors"] == [(3, "bad_json"), (4, "bad_t"), (5, "bad_type"),
        (6, "bad_field"), (7, "bad_config"), (8, "stray_tool"),
        (9, "out_of_order"), (11, "after_end")]
    report(r)

def test_config_and_garbage():
    r = replay(L({"t": 0, "type": "config", "min_silence": 0.1},
                 {"t": 0, "type": "vad", "speaking": True},
                 {"t": 1, "type": "stt", "text": "Yes!", "final": True},
                 {"t": 1, "type": "vad", "speaking": False}) + [None, 5])
    assert r["turns"][0]["reply_at"] == 1.1
    assert report(replay([])).endswith("latency p50: -  p90: -  max: -")


# ---- regression tests for REVIEW.md findings ----
V = lambda t, b: {"t": t, "type": "vad", "speaking": b}
S = lambda t, x, f: {"t": t, "type": "stt", "text": x, "final": f}
A = lambda t, b: {"t": t, "type": "agent_audio", "playing": b}
E = lambda t: {"t": t, "type": "end"}
BASE = [V(0, True), V(1, False), S(1, "Hi.", True)]


def test_r1_speech_in_progress_when_audio_starts():
    r = replay(L(*BASE, V(2, True), A(2.1, True), V(3, False), E(3.5)))
    assert r["interrupts"] == [{"at": 2.1, "turn": 1}]


def test_r2_real_transcript_for_speech_begun_before_audio():
    r = replay(L(*BASE, V(1.8, True), A(2, True), V(2.1, False),
                 S(2.2, "stop talking", True), E(3.5)))
    assert r["interrupts"] == [{"at": 2, "turn": 1}]
    # a late transcript of speech that ended before playback is no interrupt
    r = replay(L(*BASE, A(2, True), S(2.2, "stop talking", True), E(3.5)))
    assert r["interrupts"] == []


def test_r2_stt_only_log_counts_during_playback():
    r = replay(L(S(0, "Hi.", True), A(1, True), S(1.5, "no wait", True), E(9)))
    assert r["interrupts"] == [{"at": 1.5, "turn": 1}]


def test_r3_late_transcript_no_phantom_turn():
    r = replay(L(*BASE, S(1.6, "Hi there.", True), E(5)))
    assert [(t["n"], t["text"], t["reply_at"]) for t in r["turns"]] == \
        [(1, "Hi. Hi there.", 1.5)]


def test_r3_late_final_replaces_partial():
    r = replay(L(V(0, True), V(1, False), S(1.2, "what ti", False),
                 S(4.5, "What time is it?", True), E(9)))
    assert [(t["text"], t["reply_at"]) for t in r["turns"]] == \
        [("What time is it?", 4.0)]


def test_r4_no_retroactive_decisions():
    r = replay(L(V(0, True), V(1, False), S(1, "hi", True),
                 {"t": 2, "type": "config", "slow_silence": 0.5}, E(3)))
    assert r["turns"][0]["reply_at"] == 2.0
    r = replay(L(V(0, True), V(1, False), S(1, "hi", True),
                 {"t": 2, "type": "config", "slow_silence": 0.1}, E(3)))
    assert r["turns"][0]["reply_at"] == 2.0


def test_r5_speech_without_transcript_waits_max_wait():
    r = replay(L(V(0, True), V(1, False), S(5, "hel", False), E(9)))
    assert [(t["text"], t["reply_at"]) for t in r["turns"]] == [("hel", 4.0)]


def test_r7_huge_ints():
    big = "9" * 400
    r = replay(['{"t":%s,"type":"end"}' % big,
                '{"t":0,"type":"config","min_silence":%s}' % big])
    assert r["errors"] == [(1, "bad_t"), (2, "bad_config")]


def test_r8_backchannel():
    def ints(txt):
        return replay(L(*BASE, A(2, True), V(2.1, True), V(2.2, False),
                        S(2.3, txt, True), E(9)))["interrupts"]
    assert ints("I see it, right") == [{"at": 2.1, "turn": 1}]
    assert ints("\u505c") == [{"at": 2.1, "turn": 1}]
    assert ints("got it, I see") == []
    assert ints("ok yeah") == []


def test_r10_bad_tool_values():
    r = replay(L(*BASE, {"t": 2, "type": "tool", "name": "x", "phase": "pause"},
                 {"t": 2, "type": "tool", "name": " ", "phase": "start"},
                 {"t": 2, "type": "tool", "phase": "start"}))
    assert r["errors"] == [(4, "bad_tool"), (5, "bad_tool"), (6, "bad_field")]


def test_r11_times_are_floats():
    r = replay(L(V(0, True), V(1, False), S(5, "Hi.", True), A(6, True), E(9)))
    t = r["turns"][0]
    assert all(isinstance(t[k], float) for k in
               ("reply_at", "user_end", "first_audio", "latency"))
    assert isinstance(r["end"], float)


def test_never_crashes_on_junk():
    junk = [None, 5, b"\xff", "[]", "{}", '{"t":1e400}', '{"t":NaN}',
            '{"t":1,"type":"stt","text":"x"}', '{"t":true,"type":"end"}',
            '{"t":1,"type":"config"}', "[" * 100000]
    r = replay(junk)
    assert len(r["errors"]) == len(junk)
    report(r)
