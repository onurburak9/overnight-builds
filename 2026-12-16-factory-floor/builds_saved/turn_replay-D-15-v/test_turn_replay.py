import json
from turn_replay import replay, report

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

EXAMPLE = L(
    {"t": 0.2, "type": "vad", "speaking": True},
    {"t": 1.0, "type": "stt", "text": "What time", "final": False},
    "{not json",
    {"t": 1.2, "type": "vad", "speaking": False},
    {"t": 1.25, "type": "stt", "text": "What time is it?", "final": True},
    {"t": 1.75, "type": "tool", "name": "clock", "phase": "start"},
    {"t": 2.0, "type": "tool", "name": "clock", "phase": "end"},
    {"t": 2.112, "type": "agent_audio", "playing": True},
    {"t": 2.5, "type": "vad", "speaking": True},
    {"t": 2.9, "type": "agent_audio", "playing": False},
    {"t": 4.8, "type": "vad", "speaking": False},
    {"t": 4.85, "type": "stt", "text": "ok", "final": True},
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
  line 3: bad_json"""
    assert r["interrupts"] == [{"at": 2.8, "turn": 1}]
    assert r["end"] == 7.0

def test_partial_only_waits_max():
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 0.5, "type": "stt", "text": "hmm so", "final": False},
                 {"t": 1, "type": "vad", "speaking": False},
                 {"t": 10, "type": "end"}))
    assert r["turns"][0]["reply_at"] == 4.0

def test_resume_cancels():
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 1, "type": "vad", "speaking": False},
                 {"t": 1.1, "type": "stt", "text": "I want", "final": True},
                 {"t": 1.5, "type": "vad", "speaking": True},
                 {"t": 2, "type": "vad", "speaking": False},
                 {"t": 2.1, "type": "stt", "text": "pizza.", "final": True},
                 {"t": 5, "type": "end"}))
    assert len(r["turns"]) == 1
    assert r["turns"][0]["text"] == "I want pizza."
    assert r["turns"][0]["reply_at"] == 2.5

def test_errors():
    r = replay(["", "# c", '{"t": -1, "type": "vad"}', '{"t": 1, "type": "x"}',
                '{"t": 1, "type": "vad"}', '{"t": 2, "type": "config", "min_silence": "a"}',
                '{"t": 2, "type": "config", "bogus": 1}',
                '{"t": 3, "type": "tool", "name": "a", "phase": "end"}',
                '{"t": 3, "type": "tool", "name": "a", "phase": "start"}',
                '{"t": 4, "type": "vad", "speaking": true}',
                '{"t": 3, "type": "vad", "speaking": false}',
                '{"t": 5, "type": "end"}', '{"t": 6, "type": "vad", "speaking": false}',
                '[1]', 5, '{"t": true, "type": "end"}'])
    assert r["errors"] == [(3, "bad_t"), (4, "bad_type"), (5, "bad_field"), (6, "bad_config"),
                           (7, "bad_config"), (8, "stray_tool"), (9, "stray_tool"),
                           (11, "out_of_order"), (13, "after_end"), (14, "bad_json"),
                           (15, "bad_json"), (16, "bad_t")]

def test_backchannel_no_interrupt_and_real_interrupt():
    base = [{"t": 0, "type": "stt", "text": "Hi.", "final": True},
            {"t": 1, "type": "agent_audio", "playing": True},
            {"t": 2, "type": "vad", "speaking": True}]
    r = replay(L(*base, {"t": 2.1, "type": "stt", "text": "yeah", "final": True},
                 {"t": 2.2, "type": "vad", "speaking": False}, {"t": 9, "type": "end"}))
    assert r["interrupts"] == [] and len(r["turns"]) == 1
    r = replay(L(*base, {"t": 2.1, "type": "stt", "text": "stop please", "final": True},
                 {"t": 2.2, "type": "vad", "speaking": False}, {"t": 9, "type": "end"}))
    assert r["interrupts"] == [{"at": 2.1, "turn": 1}] and r["turns"][0]["interrupted"]
    assert r["turns"][1]["text"] == "stop please"

def test_config_override():
    r = replay(L({"t": 0, "type": "config", "min_silence": 0.2},
                 {"t": 0.1, "type": "vad", "speaking": True},
                 {"t": 1, "type": "vad", "speaking": False},
                 {"t": 1.05, "type": "stt", "text": "Yes.", "final": True}))
    assert r["turns"][0]["reply_at"] is None  # log ends at 1.05 before deadline 1.2
    assert r["end"] is None

def test_never_crash():
    for junk in [None, [], ["{}"], ['{"t": 1e999, "type": "end"}'], ['{"t": 1, "type": "tool"}']]:
        report(replay(junk or []))

def test_huge_int_no_crash():
    r = replay(['{"t": 1' + '0' * 400 + ', "type": "end"}'])
    assert r["errors"] == [(1, "bad_t")]
    r = replay(['{"t": 1, "type": "config", "max_wait": 1' + '0' * 400 + '}'])
    assert r["errors"] == [(1, "bad_config")]

def test_finished_final_then_partial_uses_short_silence():
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 1, "type": "stt", "text": "Hi there.", "final": True},
                 {"t": 1.1, "type": "stt", "text": "and", "final": False},
                 {"t": 1.2, "type": "vad", "speaking": False},
                 {"t": 10, "type": "end"}))
    assert r["turns"][0]["reply_at"] == 1.7
