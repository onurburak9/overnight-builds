"""Visible tests for turn_replay. Clause ids C1..C24 as assigned in PLAN.md section 1."""
import ast
import json
import math
import pathlib
import sys

import pytest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import turn_replay  # noqa: E402
from turn_replay import replay, report  # noqa: E402


# ---------------------------------------------------------------- helpers
def ev(t, type_, **kw):
    d = {"t": t, "type": type_}
    d.update(kw)
    return json.dumps(d)


def V(t, b):
    return ev(t, "vad", speaking=b)


def S(t, x, f):
    return ev(t, "stt", text=x, final=f)


def A(t, b):
    return ev(t, "agent_audio", playing=b)


def T(t, n, p):
    return ev(t, "tool", name=n, phase=p)


def C(t, **kw):
    return ev(t, "config", **kw)


def E(t):
    return ev(t, "end")


B1 = [V(0, True), S(0.8, "What time is it?", True), V(1.0, False), A(1.9, True)]


def approx(x):
    return None if x is None else pytest.approx(x, abs=1e-6)


def errs(result):
    return [tuple(e) for e in result["errors"]]


def turn(result, i=0):
    return result["turns"][i]


# ---------------------------------------------------------------- C1-C4 API
def test_C1_module_uses_standard_library_only():
    src = pathlib.Path(turn_replay.__file__).read_text()
    tree = ast.parse(src)
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.add(node.module.split(".")[0])
    stdlib = getattr(sys, "stdlib_module_names", None)
    if stdlib is None:
        pytest.skip("no stdlib list on this Python")
    assert names <= set(stdlib) | {"__future__"}


def test_C2_replay_default_arguments():
    import inspect

    sig = inspect.signature(replay)
    params = sig.parameters
    assert params["min_silence"].default == 0.5
    assert params["slow_silence"].default == 1.2
    assert params["max_wait"].default == 3.0
    assert params["interrupt_min"].default == 0.3


def test_C2_min_silence_keyword_changes_reply():
    r = replay(B1 + [E(3)], min_silence=0.25)
    assert turn(r)["reply_at"] == approx(1.25)


def test_C2_slow_silence_keyword_changes_reply():
    r = replay([V(0, True), S(0.8, "I want to", True), V(1.0, False), E(5)], slow_silence=2.0)
    assert turn(r)["reply_at"] == approx(3.0)


def test_C2_max_wait_keyword_changes_reply():
    r = replay([V(0, True), S(0.8, "what time", False), V(1.0, False), E(5)], max_wait=1.5)
    assert turn(r)["reply_at"] == approx(2.5)


def test_C3_report_returns_string():
    assert isinstance(report(replay([])), str)


def test_C4_lines_is_list_of_strings():
    r = replay(B1 + [E(3)])
    assert len(r["turns"]) == 1


def test_C4_lines_with_trailing_newlines_parse():
    r = replay([l + "\n" for l in B1 + [E(3)]])
    assert errs(r) == []
    assert turn(r)["reply_at"] == approx(1.5)


# ---------------------------------------------------------------- C5-C11 events
def test_C5_int_timestamps_accepted():
    r = replay([V(1, True), V(1, False), E(9)])
    assert errs(r) == []
    assert turn(r)["user_end"] == approx(1.0)
    assert turn(r)["reply_at"] == approx(4.0)


def test_C6_repeated_vad_is_ignored():
    r = replay([V(0, True), V(0.2, True), S(0.3, "Hi.", True), V(0.5, False), V(0.6, False), E(5)])
    assert errs(r) == []
    assert len(r["turns"]) == 1
    assert turn(r)["user_end"] == approx(0.5)
    assert turn(r)["reply_at"] == approx(1.0)


def test_C7_stt_without_turn_is_ignored():
    r = replay([S(0, "hello", True), E(1)])
    assert r["turns"] == []
    assert errs(r) == []


def test_C8_first_audio_and_latency():
    r = replay(B1 + [E(3)])
    t = turn(r)
    assert t["first_audio"] == approx(1.9)
    assert t["latency"] == approx(0.9)


def test_C8_first_audio_belongs_to_latest_replied_turn():
    r = replay([V(0, True), S(0.4, "Hi.", True), V(0.5, False), V(1.2, True),
                S(1.3, "Bye.", True), V(1.4, False), A(2.0, True), E(9)])
    assert len(r["turns"]) == 2
    assert r["turns"][0]["reply_at"] == approx(1.0)
    assert r["turns"][0]["first_audio"] is None
    assert r["turns"][1]["reply_at"] == approx(1.9)
    assert r["turns"][1]["first_audio"] == approx(2.0)
    assert r["turns"][1]["latency"] == approx(0.6)


def test_C8_audio_while_next_turn_speaking_counts_for_replied_turn():
    r = replay([V(0, True), S(0.4, "Hi.", True), V(0.5, False), V(1.6, True),
                A(1.9, True), V(2.5, False), E(9)])
    t1 = r["turns"][0]
    assert t1["reply_at"] == approx(1.0)
    assert t1["first_audio"] == approx(1.9)
    assert t1["latency"] == approx(1.4)


def test_C9_tool_fields_recorded():
    lines = B1[:3] + [T(1.1, "clock", "start"), T(1.35, "clock", "end"), B1[3], E(3)]
    r = replay(lines)
    assert turn(r)["tools"] == ["clock"]
    assert turn(r)["tool_time"] == approx(0.25)


def test_C10_config_overrides_min_silence():
    r = replay([C(0, min_silence=0.2)] + B1 + [E(3)])
    assert errs(r) == []
    assert turn(r)["reply_at"] == approx(1.2)
    assert turn(r)["latency"] == approx(0.9)


def test_C10_config_applies_to_pending_silence():
    r = replay([V(0, True), S(0.4, "I want", True), V(0.5, False),
                C(1.0, min_silence=0.2, slow_silence=0.6), E(5)])
    assert turn(r)["reply_at"] == approx(1.1)


def test_C10_config_after_reply_does_not_change_it():
    r = replay([V(0, True), S(0.4, "I want", True), V(0.5, False), C(2.0, slow_silence=5), E(9)])
    assert turn(r)["reply_at"] == approx(1.7)


def test_C10_bad_config_values_rejected():
    lines = [C(0, min_silence=-1), C(0, foo=1), C(0, min_silence="a"), C(0, max_wait=True)]
    r = replay(lines + B1 + [E(3)])
    assert errs(r) == [(1, "bad_config"), (2, "bad_config"), (3, "bad_config"), (4, "bad_config")]
    assert turn(r)["reply_at"] == approx(1.5)


def test_C10_empty_config_is_valid():
    r = replay([C(0)] + B1 + [E(3)])
    assert errs(r) == []
    assert turn(r)["reply_at"] == approx(1.5)


def test_C11_end_time_reported():
    r = replay(B1 + [E(3)])
    assert r["end"] == approx(3.0)


def test_C11_no_end_gives_none():
    r = replay([V(0, True), S(0.4, "Hi.", True), V(0.5, False)])
    assert r["end"] is None
    assert turn(r)["reply_at"] is None


def test_C11_no_end_timer_before_last_event_fires():
    r = replay([V(0, True), S(0.4, "Hi.", True), V(0.5, False), A(2.0, True)])
    assert r["end"] is None
    t = turn(r)
    assert t["reply_at"] == approx(1.0)
    assert t["first_audio"] == approx(2.0)
    assert t["latency"] == approx(1.5)


def test_C11_lines_after_end_are_after_end():
    r = replay([E(1), "", "{bad", V(2, True), E(3)])
    assert errs(r) == [(3, "after_end"), (4, "after_end"), (5, "after_end")]
    assert r["end"] == approx(1.0)
    assert r["turns"] == []


def test_C11_log_ends_before_decision():
    r = replay([V(0, True), S(0.4, "Hi", True), V(0.5, False), E(1.0)])
    t = turn(r)
    assert t["reply_at"] is None
    assert t["user_end"] == approx(0.5)
    assert r["end"] == approx(1.0)


def test_C11_deadline_equal_to_end_fires():
    r = replay([V(0, True), S(0.4, "Hi.", True), V(0.5, False), E(1.0)])
    assert turn(r)["reply_at"] == approx(1.0)


# ---------------------------------------------------------------- C12-C14 timing
def test_C12_finished_final_uses_min_silence():
    r = replay(B1 + [E(3)])
    t = turn(r)
    assert t["n"] == 1
    assert t["text"] == "What time is it?"
    assert t["user_end"] == approx(1.0)
    assert t["reply_at"] == approx(1.5)


@pytest.mark.parametrize("text", ["Stop!", "Okay.", "Why?"])
def test_C12_each_finishing_mark(text):
    r = replay([V(0, True), S(0.8, text, True), V(1.0, False), E(5)])
    assert turn(r)["reply_at"] == approx(1.5)


def test_C12_final_arriving_during_silence():
    r = replay([V(0, True), S(0.5, "what", False), V(1.0, False), S(1.2, "What time?", True), E(5)])
    assert turn(r)["reply_at"] == approx(1.5)
    assert turn(r)["text"] == "What time?"


def test_C12_late_final_fires_at_its_arrival():
    r = replay([V(0, True), S(0.5, "what", False), V(1.0, False), S(2.0, "What time?", True), E(5)])
    assert turn(r)["reply_at"] == approx(2.0)


def test_C12_pause_before_reply_continues_turn():
    r = replay([V(0, True), S(0.4, "Hello", True), V(0.5, False), V(1.0, True),
                S(1.5, "there.", True), V(1.6, False), E(5)])
    assert len(r["turns"]) == 1
    t = turn(r)
    assert t["text"] == "Hello there."
    assert t["user_end"] == approx(1.6)
    assert t["reply_at"] == approx(2.1)


def test_C12_speech_at_deadline_starts_new_turn():
    r = replay([V(0, True), S(0.4, "Hi.", True), V(0.5, False), V(1.0, True), V(1.5, False), E(5)])
    assert len(r["turns"]) == 2
    assert r["turns"][0]["reply_at"] == approx(1.0)
    t2 = r["turns"][1]
    assert t2["n"] == 2
    assert t2["text"] == ""
    assert t2["user_end"] == approx(1.5)
    assert t2["reply_at"] == approx(4.5)


def test_C13_unfinished_final_uses_slow_silence():
    r = replay([V(0, True), S(0.8, "I want to", True), V(1.0, False), E(5)])
    t = turn(r)
    assert t["reply_at"] == approx(2.2)
    assert t["latency"] is None
    assert t["first_audio"] is None


def test_C14_partial_only_waits_max_wait():
    r = replay([V(0, True), S(0.8, "what time", False), V(1.0, False), E(5)])
    t = turn(r)
    assert t["reply_at"] == approx(4.0)
    assert t["text"] == "what time"


def test_C14_final_after_max_wait_is_ignored():
    r = replay([V(0, True), S(0.5, "what", False), V(1.0, False), S(4.5, "What?", True), E(6)])
    assert len(r["turns"]) == 1
    assert turn(r)["reply_at"] == approx(4.0)
    assert turn(r)["text"] == "what"
    assert errs(r) == []


def test_C14_no_transcript_waits_max_wait():
    r = replay([V(0, True), V(1, False), E(5)])
    t = turn(r)
    assert t["reply_at"] == approx(4.0)
    assert t["text"] == ""
    assert t["user_end"] == approx(1.0)


def test_C14_user_never_stopped():
    r = replay([V(0, True), S(0.4, "Hi.", True), E(2)])
    assert turn(r)["user_end"] is None
    assert turn(r)["reply_at"] is None


# ---------------------------------------------------------------- C15-C16 interrupts
def test_C15_long_overlap_counts_interrupt():
    r = replay(B1 + [V(2.5, True), V(3.0, False), A(3.1, False), E(10)])
    assert r["interrupts"] == [{"at": approx(2.8), "turn": 1}]
    assert r["turns"][0]["interrupted"] is True
    t2 = r["turns"][1]
    assert t2["text"] == ""
    assert t2["user_end"] == approx(3.0)
    assert t2["reply_at"] == approx(6.0)
    assert t2["interrupted"] is False


def test_C15_overlap_exactly_interrupt_min_counts():
    r = replay(B1 + [V(2.5, True), V(2.75, False), E(10)], interrupt_min=0.25)
    assert r["interrupts"] == [{"at": approx(2.75), "turn": 1}]


def test_C15_agent_stopping_first_is_no_interrupt():
    r = replay(B1 + [V(2.5, True), A(2.6, False), V(2.9, False), E(10)])
    assert r["interrupts"] == []
    assert r["turns"][0]["interrupted"] is False


def test_C15_short_overlap_is_no_interrupt():
    r = replay(B1 + [V(2.5, True), V(2.7, False), E(10)])
    assert r["interrupts"] == []


def test_C15_interrupt_over_greeting_has_no_turn():
    r = replay([A(0, True), V(1.0, True), V(1.5, False), A(2.0, False), E(10)])
    assert r["interrupts"] == [{"at": approx(1.3), "turn": None}]
    assert turn(r)["reply_at"] == approx(4.5)
    assert turn(r)["first_audio"] is None


def test_C16_backchannel_is_no_interrupt():
    r = replay(B1 + [V(2.5, True), S(2.6, "yeah", True), V(2.7, False), E(10)])
    assert r["interrupts"] == []
    t2 = r["turns"][1]
    assert t2["text"] == "yeah"
    assert t2["reply_at"] == approx(3.9)


def test_C16_backchannel_case_and_punctuation():
    r = replay(B1 + [V(2.5, True), S(2.6, "Ok!", True), V(2.7, False), E(10)])
    assert r["interrupts"] == []


def test_C16_real_words_count_interrupt():
    r = replay(B1 + [V(2.5, True), V(2.7, False), S(2.75, "wait stop", True), E(10)])
    assert r["interrupts"] == [{"at": approx(2.75), "turn": 1}]
    assert r["turns"][0]["interrupted"] is True
    assert r["turns"][1]["reply_at"] == approx(3.9)


def test_C16_only_one_interrupt_per_barge():
    r = replay(B1 + [V(2.5, True), S(2.6, "stop now", True), V(3.0, False), E(10)])
    assert r["interrupts"] == [{"at": approx(2.6), "turn": 1}]


# ---------------------------------------------------------------- C17 tools
def test_C17_parallel_tools_add():
    r = replay([V(0, True), T(0.1, "a", "start"), T(0.2, "b", "start"),
                T(0.3, "a", "end"), T(0.5, "b", "end"), E(1)])
    assert errs(r) == []
    assert turn(r)["tools"] == ["a", "b"]
    assert turn(r)["tool_time"] == approx(0.5)


def test_C17_no_tools_default():
    r = replay(B1 + [E(3)])
    assert turn(r)["tools"] == []
    assert turn(r)["tool_time"] == approx(0.0)


def test_C17_end_without_start_is_stray():
    r = replay([V(0, True), T(1, "x", "end"), E(2)])
    assert errs(r) == [(2, "stray_tool")]


def test_C17_tool_before_any_turn_is_stray():
    r = replay([T(0, "x", "start"), T(0.5, "x", "end"), V(1, True), E(2)])
    assert errs(r) == [(1, "stray_tool"), (2, "stray_tool")]
    assert turn(r)["tools"] == []


def test_C17_duplicate_start_is_bad_tool():
    r = replay([V(0, True), T(0.1, "a", "start"), T(0.2, "a", "start"), T(0.5, "a", "end"), E(1)])
    assert errs(r) == [(3, "bad_tool")]
    assert turn(r)["tools"] == ["a"]
    assert turn(r)["tool_time"] == approx(0.4)


def test_C17_unclosed_tool_is_stray_at_start_line():
    r = replay([V(0, True), T(0.1, "a", "start"), E(1)])
    assert errs(r) == [(2, "stray_tool")]
    assert turn(r)["tools"] == ["a"]
    assert turn(r)["tool_time"] == approx(0.0)


# ---------------------------------------------------------------- C18-C20 errors
GARBAGE = [
    "{not json", "[1,2]", "42", "null", '"str"', "{}", '{"t":1}', '{"type":"vad"}',
    '{"t":1e400,"type":"end"}', '{"t":1,"type":"vad"}', '{"t":1,"type":"stt","text":null,"final":1}',
    '{"t":1,"type":"tool"}', '{"t":1,"type":"config","min_silence":[1]}', "\x00\xff", "}{",
]


def test_C18_never_crashes_on_garbage():
    r = replay(GARBAGE + B1 + GARBAGE)
    assert isinstance(r, dict)
    assert isinstance(report(r), str)
    assert all(code in {"bad_json", "bad_t", "bad_type", "bad_field", "out_of_order",
                        "after_end", "bad_config", "stray_tool", "bad_tool"}
               for _, code in errs(r))


def test_C18_non_string_elements_are_bad_json():
    r = replay([None, 123, V(0, True)])
    assert errs(r) == [(1, "bad_json"), (2, "bad_json")]
    assert len(r["turns"]) == 1


def test_C19_bad_json():
    r = replay(["{not json", "[1,2]", "42", "null"])
    assert errs(r) == [(1, "bad_json"), (2, "bad_json"), (3, "bad_json"), (4, "bad_json")]


def test_C19_errors_are_tuples():
    r = replay(["{not json"])
    assert r["errors"] == [(1, "bad_json")]
    assert isinstance(r["errors"][0], tuple)


def test_C19_bad_t():
    lines = ['{"type":"end"}', '{"t":"1","type":"end"}', '{"t":true,"type":"end"}',
             '{"t":-1,"type":"end"}', '{"t":NaN,"type":"end"}']
    r = replay(lines)
    assert errs(r) == [(i, "bad_t") for i in range(1, 6)]
    assert r["end"] is None


def test_C19_config_without_t_is_bad_t():
    r = replay(['{"type":"config","min_silence":0.1}'])
    assert errs(r) == [(1, "bad_t")]


def test_C19_bad_type():
    r = replay(['{"t":1,"type":"foo"}', '{"t":1}', '{"t":1,"type":5}'])
    assert errs(r) == [(1, "bad_type"), (2, "bad_type"), (3, "bad_type")]


def test_C19_bad_field():
    lines = ['{"t":1,"type":"vad","speaking":"yes"}', '{"t":1,"type":"stt","text":"hi"}',
             '{"t":1,"type":"stt","text":5,"final":true}', '{"t":1,"type":"agent_audio","playing":1}',
             '{"t":1,"type":"tool","name":"x","phase":"begin"}',
             '{"t":1,"type":"tool","name":"","phase":"start"}']
    r = replay(lines)
    assert errs(r) == [(i, "bad_field") for i in range(1, 7)]


def test_C19_out_of_order():
    r = replay([V(1, True), V(0.5, False), E(2)])
    assert errs(r) == [(2, "out_of_order")]
    assert turn(r)["user_end"] is None
    assert turn(r)["reply_at"] is None


def test_C19_bad_line_does_not_move_clock():
    r = replay([V(0, True), '{"t":5,"type":"foo"}', V(1, False), E(9)])
    assert errs(r) == [(2, "bad_type")]
    assert turn(r)["reply_at"] == approx(4.0)


def test_C19_one_code_per_line_first_check_wins():
    r = replay(['{"t":"x","type":"foo"}', V(2, True), '{"t":1,"type":"vad","speaking":"x"}'])
    assert errs(r) == [(1, "bad_t"), (3, "bad_field")]


def test_C19_errors_sorted_by_line():
    r = replay([V(0, True), T(0.1, "a", "start"), "{bad", E(1)])
    assert errs(r) == [(2, "stray_tool"), (3, "bad_json")]


def test_C20_blank_and_comment_lines_skipped_but_counted():
    r = replay(["", "   ", "# comment", "  # indented", "{bad"])
    assert errs(r) == [(5, "bad_json")]


# ---------------------------------------------------------------- C21-C23 shapes
def test_C21_empty_log():
    assert replay([]) == {"turns": [], "interrupts": [], "errors": [], "end": None}


def test_C21_result_keys():
    r = replay(B1 + [E(3)])
    assert set(r) == {"turns", "interrupts", "errors", "end"}


def test_C22_turn_keys_and_values():
    r = replay(B1 + [E(3)])
    t = turn(r)
    assert set(t) == {"n", "text", "reply_at", "user_end", "first_audio", "latency",
                      "tools", "tool_time", "interrupted"}
    assert t["n"] == 1
    assert t["interrupted"] is False
    assert t["latency"] == approx(t["first_audio"] - t["user_end"])


def test_C22_empty_final_text():
    r = replay([V(0, True), S(0.3, "", True), V(0.5, False), E(5)])
    assert turn(r)["text"] == ""
    assert turn(r)["reply_at"] == approx(3.5)


def test_C23_interrupt_shape():
    r = replay(B1 + [V(2.5, True), V(3.0, False), E(10)])
    assert len(r["interrupts"]) == 1
    assert set(r["interrupts"][0]) == {"at", "turn"}


# ---------------------------------------------------------------- C24 report
BRIEF_RESULT = {
    "turns": [
        {"n": 1, "text": "What time is it?", "reply_at": 1.7, "user_end": 1.2, "first_audio": 2.112,
         "latency": 0.912, "tools": ["clock"], "tool_time": 0.25, "interrupted": True},
        {"n": 2, "text": "ok", "reply_at": 6.0, "user_end": 4.8, "first_audio": None,
         "latency": None, "tools": [], "tool_time": 0.0, "interrupted": False},
    ],
    "interrupts": [{"at": 2.5, "turn": 1}],
    "errors": [(3, "bad_json")],
    "end": 7.0,
}

BRIEF_REPORT = """TURN REPORT
turns: 2  interrupts: 1  errors: 1
 #  reply_at  latency  tools  int  text
 1     1.700    0.912  0.250  yes  What time is it?
 2     6.000        -  0.000  no   ok
latency p50: 0.912  p90: 0.912  max: 0.912
errors:
  line 3: bad_json"""


def test_C24_report_matches_brief_example():
    assert report(BRIEF_RESULT).rstrip("\n") == BRIEF_REPORT


def test_C24_report_empty():
    out = report(replay([]))
    assert out.rstrip("\n") == ("TURN REPORT\nturns: 0  interrupts: 0  errors: 0\n"
                                " #  reply_at  latency  tools  int  text\n"
                                "latency p50: -  p90: -  max: -")
    assert "errors:\n" not in out


def test_C24_report_percentiles_nearest_rank():
    turns = []
    for i, lat in enumerate([0.1, 0.2, 0.3, 0.4], start=1):
        turns.append({"n": i, "text": "x", "reply_at": float(i), "user_end": float(i) - 0.5,
                      "first_audio": float(i) - 0.5 + lat, "latency": lat, "tools": [],
                      "tool_time": 0.0, "interrupted": False})
    out = report({"turns": turns, "interrupts": [], "errors": [], "end": 9.0})
    assert "latency p50: 0.200  p90: 0.400  max: 0.400" in out.splitlines()


def test_C24_report_row_with_no_reply():
    r = replay([V(0, True), S(0.4, "Hi", True), V(0.5, False), E(1.0)])
    lines = report(r).splitlines()
    assert lines[3] == " 1         -        -  0.000  no   Hi"
    assert "errors:" not in lines


def test_C24_report_empty_text_row_rstripped():
    res = {"turns": [{"n": 1, "text": "", "reply_at": None, "user_end": None, "first_audio": None,
                      "latency": None, "tools": [], "tool_time": 0.0, "interrupted": False}],
           "interrupts": [], "errors": [], "end": None}
    lines = report(res).splitlines()
    assert lines[3] == " 1         -        -  0.000  no"


def test_C24_report_from_replay():
    lines = B1[:3] + [T(1.1, "clock", "start"), T(1.35, "clock", "end"), B1[3], "{oops", E(3)]
    out = report(replay(lines))
    assert out.splitlines() == [
        "TURN REPORT",
        "turns: 1  interrupts: 0  errors: 1",
        " #  reply_at  latency  tools  int  text",
        " 1     1.500    0.900  0.250  no   What time is it?",
        "latency p50: 0.900  p90: 0.900  max: 0.900",
        "errors:",
        "  line 7: bad_json",
    ]


# ---------------------------------------------------------------- fixer regressions
def test_fix_huge_int_t_is_bad_t():
    big = "1" + "0" * 400
    assert errs(replay(['{"t": %s, "type": "end"}' % big])) == [(1, "bad_t")]


def test_fix_huge_int_config_is_bad_config():
    big = "1" + "0" * 400
    r = replay(['{"t": 1, "type": "config", "max_wait": %s}' % big])
    assert errs(r) == [(1, "bad_config")]


def test_fix_huge_int_keyword_raises_value_error():
    with pytest.raises(ValueError):
        replay([], max_wait=10 ** 400)


def test_fix_report_tolerates_malformed_result():
    assert report(None).startswith("TURN REPORT")
    assert report({"turns": [None]}).startswith("TURN REPORT")


def test_fix_combined_backchannel_is_not_interrupt():
    r = replay(B1 + [V(2.5, True), S(2.6, "yeah, ok", True), V(2.7, False), E(10)])
    assert r["interrupts"] == []
