import json
from turn_replay import replay, report

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

EXAMPLE = L(
    {"t": 0.2, "type": "vad", "speaking": True},
    {"t": 1.0, "type": "stt", "text": "What time", "final": False},
    "{oops",
    {"t": 1.2, "type": "vad", "speaking": False},
    {"t": 1.3, "type": "stt", "text": "What time is it?", "final": True},
    {"t": 1.75, "type": "tool", "name": "clock", "phase": "start"},
    {"t": 2.0, "type": "tool", "name": "clock", "phase": "end"},
    {"t": 2.112, "type": "agent_audio", "playing": True},
    {"t": 2.5, "type": "vad", "speaking": True},
    {"t": 2.9, "type": "vad", "speaking": False},
    {"t": 3.0, "type": "stt", "text": "ok", "final": True},
    {"t": 3.5, "type": "agent_audio", "playing": False},
    {"t": 7.0, "type": "end"},
)

def test_example_report():
    r = replay(EXAMPLE)
    print(report(r))
    assert report(r) == """TURN REPORT
turns: 2  interrupts: 1  errors: 1
 #  reply_at  latency  tools  int  text
 1     1.700    0.912  0.250  yes  What time is it?
 2     4.100        -  0.000  no   ok
latency p50: 0.912  p90: 0.912  max: 0.912
errors:
  line 3: bad_json"""
    assert r["interrupts"] == [{"at": 2.8, "turn": 1}]
    assert r["end"] == 7.0

def test_silences():
    base = [{"t": 0, "type": "vad", "speaking": True}]
    r = replay(L(*base, {"t": 1, "type": "stt", "text": "hi there", "final": True},
                 {"t": 1, "type": "vad", "speaking": False}))
    assert r["turns"][0]["reply_at"] == 2.2
    r = replay(L(*base, {"t": 1, "type": "vad", "speaking": False}))
    assert r["turns"][0]["reply_at"] == 4.0
    r = replay(L(*base, {"t": 1, "type": "vad", "speaking": False},
                 {"t": 3.0, "type": "stt", "text": "done.", "final": True}))
    assert r["turns"][0]["reply_at"] == 3.0
    # resume before deadline keeps same turn
    r = replay(L(*base, {"t": 1, "type": "stt", "text": "so", "final": True},
                 {"t": 1, "type": "vad", "speaking": False},
                 {"t": 1.5, "type": "vad", "speaking": True},
                 {"t": 2, "type": "stt", "text": "yes.", "final": True},
                 {"t": 2, "type": "vad", "speaking": False}))
    assert len(r["turns"]) == 1 and r["turns"][0]["text"] == "so yes."
    assert r["turns"][0]["reply_at"] == 2.5
    # end before deadline -> no reply
    r = replay(L(*base, {"t": 1, "type": "vad", "speaking": False}, {"t": 2, "type": "end"}))
    assert r["turns"][0]["reply_at"] is None

def test_errors_never_crash():
    lines = ["", "  # c", "[1]", '{"t": "x", "type": "vad"}', '{"t": 1, "type": "zz"}',
             '{"t": 1, "type": "vad"}', '{"t": 1, "type": "config", "max_wait": -1}',
             '{"t": 1, "type": "tool", "name": "a", "phase": "end"}',
             '{"t": 2, "type": "vad", "speaking": true}',
             '{"t": 1.5, "type": "vad", "speaking": false}',
             '{"t": 2.1, "type": "tool", "name": "a", "phase": "start"}',
             '{"t": 2.2, "type": "tool", "name": "a", "phase": "start"}',
             '{"t": 3, "type": "end"}', '{"t": 4, "type": "vad", "speaking": true}',
             None, '{"t": NaN, "type": "end"}']
    r = replay(lines)
    assert r["errors"] == [(3, "bad_json"), (4, "bad_t"), (5, "bad_type"), (6, "bad_field"),
                           (7, "bad_config"), (8, "stray_tool"), (10, "out_of_order"),
                           (11, "bad_tool"), (12, "bad_tool"), (14, "after_end"),
                           (15, "bad_json"), (16, "bad_t")]
    report(r)

def test_config_and_real_interrupt():
    r = replay(L({"t": 0, "type": "config", "min_silence": 0.2},
                 {"t": 0, "type": "vad", "speaking": True},
                 {"t": 1, "type": "stt", "text": "Hi.", "final": True},
                 {"t": 1, "type": "vad", "speaking": False},
                 {"t": 1.5, "type": "agent_audio", "playing": True},
                 {"t": 2.0, "type": "vad", "speaking": True},
                 {"t": 2.1, "type": "vad", "speaking": False},
                 {"t": 2.2, "type": "stt", "text": "wait stop", "final": True}))
    assert r["turns"][0]["reply_at"] == 1.2
    assert r["interrupts"] == [{"at": 2.2, "turn": 1}]
    assert r["end"] is None


# --- regression tests for REVIEW.md findings ---

def test_huge_ints_do_not_crash():
    big = "1" + "0" * 400
    r = replay(['{"t": %s, "type": "end"}' % big,
                '{"t": 0, "type": "config", "max_wait": %s}' % big,
                '{"t": 1e400, "type": "end"}'])
    assert r["errors"] == [(1, "bad_t"), (2, "bad_config"), (3, "bad_t")]
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 1, "type": "vad", "speaking": False}), max_wait="x")
    assert r["turns"][0]["reply_at"] == 4.0


def test_config_cannot_move_reply_into_past():
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 1, "type": "vad", "speaking": False},
                 {"t": 2, "type": "config", "max_wait": 0.5},
                 {"t": 3, "type": "end"}))
    assert r["turns"][0]["reply_at"] == 2.0


def test_audio_credited_to_turn_it_answers():
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 1, "type": "vad", "speaking": False},
                 {"t": 1.1, "type": "stt", "text": "Hi.", "final": True},
                 {"t": 3, "type": "vad", "speaking": True},
                 {"t": 4, "type": "vad", "speaking": False},
                 {"t": 4.1, "type": "stt", "text": "Bye.", "final": True},
                 {"t": 4.3, "type": "agent_audio", "playing": True},
                 {"t": 9, "type": "end"}))
    t1, t2 = r["turns"]
    assert t1["first_audio"] is None and t2["first_audio"] == 4.3
    assert t2["latency"] == 0.3


def test_no_interrupt_beyond_log():
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 1, "type": "vad", "speaking": False},
                 {"t": 1.5, "type": "stt", "text": "Hi.", "final": True},
                 {"t": 2, "type": "agent_audio", "playing": True},
                 {"t": 2.1, "type": "vad", "speaking": True}))
    assert r["interrupts"] == []


def test_agent_starting_over_user_and_no_null_turn():
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 0.2, "type": "agent_audio", "playing": True},
                 {"t": 1.5, "type": "stt", "text": "tell me about the weather", "final": True},
                 {"t": 2, "type": "end"}))
    assert r["interrupts"] == [{"at": 0.5, "turn": 1}]
    r = replay(L({"t": 0, "type": "agent_audio", "playing": True},
                 {"t": 0.1, "type": "vad", "speaking": True},
                 {"t": 1, "type": "stt", "text": "wait stop", "final": True},
                 {"t": 2, "type": "end"}))
    assert r["interrupts"] == [{"at": 0.4, "turn": 1}]
    assert r["turns"][0]["interrupted"] is True


def test_empty_final_is_not_finished():
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 0.5, "type": "stt", "text": "Hello.", "final": True},
                 {"t": 0.6, "type": "stt", "text": "and", "final": False},
                 {"t": 0.7, "type": "stt", "text": "", "final": True},
                 {"t": 1, "type": "vad", "speaking": False},
                 {"t": 9, "type": "end"}))
    assert r["turns"][0]["reply_at"] == 2.2


def test_report_newline_in_text():
    out = report({"turns": [{"n": 1, "text": "a\nb", "reply_at": 1.0, "latency": None,
                             "tool_time": 0.0, "interrupted": False}]})
    assert " 1     1.000        -  0.000  no   a b" in out.splitlines()
