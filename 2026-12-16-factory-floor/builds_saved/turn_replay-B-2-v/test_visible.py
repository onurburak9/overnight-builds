"""Visible tests for turn_replay (clause ids B1..B27 as assigned in PLAN.md)."""
import ast
import importlib
import inspect
import json
import os
import random
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)


def tr():
    return importlib.import_module("turn_replay")


def replay(lines, **kw):
    return tr().replay(lines, **kw)


def report(result):
    return tr().report(result)


# ---- event builders -------------------------------------------------------
def V(t, b):
    return json.dumps({"t": t, "type": "vad", "speaking": b})


def S(t, text, final):
    return json.dumps({"t": t, "type": "stt", "text": text, "final": final})


def A(t, b):
    return json.dumps({"t": t, "type": "agent_audio", "playing": b})


def T(t, name, phase):
    return json.dumps({"t": t, "type": "tool", "name": name, "phase": phase})


def C(t, settings):
    d = {"t": t, "type": "config"}
    d.update(settings)
    return json.dumps(d)


def E(t):
    return json.dumps({"t": t, "type": "end"})


approx = pytest.approx

TURN_KEYS = {"n", "text", "reply_at", "user_end", "first_audio", "latency",
             "tools", "tool_time", "interrupted"}

# The full example log from the brief (line 3 is bad JSON).
EXAMPLE = [
    V(0.0, True),
    S(1.0, "What time is it?", True),
    "{oops",
    V(1.2, False),
    T(1.8, "clock", "start"),
    T(2.05, "clock", "end"),
    A(2.112, True),
    V(2.5, True),
    S(2.6, "ok", True),
    A(3.0, False),
    V(4.8, False),
    E(7.0),
]

EXAMPLE_REPORT = (
    "TURN REPORT\n"
    "turns: 2  interrupts: 1  errors: 1\n"
    " #  reply_at  latency  tools  int  text\n"
    " 1     1.700    0.912  0.250  yes  What time is it?\n"
    " 2     6.000        -  0.000  no   ok\n"
    "latency p50: 0.912  p90: 0.912  max: 0.912\n"
    "errors:\n"
    "  line 3: bad_json\n"
)

# A simple replied turn: finished final, user_end 1, reply_at 1.5.
HI = [V(0, True), S(0.6, "Hi.", True), V(1, False)]
# Interrupt base: reply 1.7, first_audio 2.0.
BASE = [V(0, True), S(1, "Tell me a story.", True), V(1.2, False), A(2.0, True)]


# ---- B1 module ------------------------------------------------------------
def test_B1_module_imports_and_uses_stdlib_only():
    mod = tr()
    with open(mod.__file__, encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    std = set(getattr(sys, "stdlib_module_names", ()))
    for node in ast.walk(tree):
        names = []
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names = [node.module]
        for name in names:
            top = name.split(".")[0]
            if std:
                assert top in std or top == "__future__", top


# ---- B2 / B3 signatures ---------------------------------------------------
def test_B2_replay_signature_defaults():
    sig = inspect.signature(tr().replay)
    params = sig.parameters
    assert list(params)[0] == "lines"
    assert params["min_silence"].default == 0.5
    assert params["slow_silence"].default == 1.2
    assert params["max_wait"].default == 3.0
    assert params["interrupt_min"].default == 0.3


def test_B2_function_argument_min_silence():
    r = replay([V(0, True), S(0.5, "Hi.", True), V(1, False), E(5)], min_silence=0.25)
    assert r["turns"][0]["reply_at"] == approx(1.25)


def test_B2_function_argument_slow_silence_and_max_wait():
    r = replay([V(0, True), S(0.5, "so", True), V(1, False), E(9)], slow_silence=2.0)
    assert r["turns"][0]["reply_at"] == approx(3.0)
    r = replay([V(0, True), S(0.5, "so", False), V(1, False), E(9)], max_wait=1.5)
    assert r["turns"][0]["reply_at"] == approx(2.5)


def test_B3_report_returns_str():
    out = report(replay(EXAMPLE))
    assert isinstance(out, str)


# ---- B4 / B5 / B18-B20 parsing and errors --------------------------------
def test_B4_empty_log():
    assert replay([]) == {"turns": [], "interrupts": [], "errors": [], "end": None}


def test_B20_blank_and_comment_lines_skipped():
    r = replay(["", "   ", "# c", "   # c2"])
    assert r == {"turns": [], "interrupts": [], "errors": [], "end": None}


def test_B19_bad_json():
    assert replay(["{oops"])["errors"] == [(1, "bad_json")]


def test_B19_non_object_json_and_non_string_elements_are_bad_json():
    r = replay(["[1, 2]", "3", 42])
    assert r["errors"] == [(1, "bad_json"), (2, "bad_json"), (3, "bad_json")]


def test_B5_bad_t():
    lines = ['{"type":"end"}', '{"t":"1","type":"end"}', '{"t":true,"type":"end"}',
             '{"t":-1,"type":"end"}', '{"t":NaN,"type":"end"}']
    r = replay(lines)
    assert r["errors"] == [(i, "bad_t") for i in range(1, 6)]
    assert r["end"] is None


def test_B5_bad_type():
    r = replay(['{"t":1,"type":"foo"}', '{"t":1}', '{"t":1,"type":5}'])
    assert r["errors"] == [(1, "bad_type"), (2, "bad_type"), (3, "bad_type")]


def test_B19_out_of_order_equal_t_ok():
    r = replay([V(2, True), V(1, False), V(2, False)])
    assert r["errors"] == [(2, "out_of_order")]
    assert len(r["turns"]) == 1
    assert r["turns"][0]["user_end"] == 2


def test_B11_after_end():
    r = replay([E(5), V(6, True), E(7), '{"t":8,"type":"zzz"}',
                '{"t":4,"type":"vad","speaking":true}'])
    assert r["end"] == 5
    assert r["errors"] == [(2, "after_end"), (3, "after_end"), (4, "bad_type"),
                           (5, "after_end")]
    assert r["turns"] == []


def test_B6_B7_B8_B9_bad_field():
    lines = [
        '{"t":0,"type":"vad","speaking":"yes"}',
        '{"t":0,"type":"stt","text":"hi"}',
        '{"t":0,"type":"stt","text":5,"final":true}',
        '{"t":0,"type":"agent_audio","playing":1}',
        '{"t":0,"type":"tool","phase":"start"}',
        '{"t":0,"type":"tool","name":"x","phase":5}',
        '{"t":0,"type":"tool","name":"","phase":"start"}',
    ]
    assert replay(lines)["errors"] == [(i, "bad_field") for i in range(1, 8)]


def test_B19_line_numbers_count_skipped_lines():
    r = replay(["", "# x", "{bad", V(0, True)])
    assert r["errors"] == [(3, "bad_json")]
    assert len(r["turns"]) == 1


def test_B18_rejected_line_does_not_advance_clock():
    r = replay([V(0, True), '{"t":5,"type":"vad","speaking":"x"}', V(3, False), E(10)])
    assert r["errors"] == [(2, "bad_field")]
    assert r["turns"][0]["user_end"] == 3
    assert r["turns"][0]["reply_at"] == approx(6.0)


def test_B19_error_entries_are_tuples():
    r = replay(["{bad"])
    assert isinstance(r["errors"][0], tuple)


# ---- B10 config -----------------------------------------------------------
def test_B10_bad_config():
    lines = [C(0, {"foo": 1}), C(0, {"min_silence": -1}), C(0, {"max_wait": "2"}),
             C(0, {"min_silence": True}), C(0, {"interrupt_min": 0}),
             C(0, {"slow_silence": 0.4})]
    assert replay(lines)["errors"] == [(i, "bad_config") for i in range(1, 7)]


def test_B10_empty_config_is_noop():
    r = replay([C(0, {})] + [V(0, True), S(0.5, "Hi.", True), V(1.0, False), E(5)])
    assert r["errors"] == []
    assert r["turns"][0]["reply_at"] == approx(1.5)


def test_B10_config_overrides_min_silence():
    r = replay([C(0, {"min_silence": 0.2}), V(0, True), S(0.5, "Hi.", True),
                V(1.0, False), E(5)])
    assert r["errors"] == []
    assert r["turns"][0]["reply_at"] == approx(1.2)


def test_B10_bad_config_is_atomic():
    r = replay([C(0, {"min_silence": 0.2, "bogus": 1}), V(0, True), S(0.5, "Hi.", True),
                V(1.0, False), E(5)])
    assert r["errors"] == [(1, "bad_config")]
    assert r["turns"][0]["reply_at"] == approx(1.5)


def test_B10_config_mid_wait_is_floored_at_its_time():
    r = replay([V(0, True), S(0.5, "Hi.", True), V(1.0, False),
                C(1.2, {"min_silence": 0.1}), E(2)])
    assert r["turns"][0]["reply_at"] == approx(1.2)


def test_B10_config_interrupt_min():
    r = replay([C(0, {"interrupt_min": 1.0})] + BASE + [V(2.5, True), V(3.0, False), E(10)])
    assert r["interrupts"] == []


# ---- B12-B14 reply decision -----------------------------------------------
def test_B12_finished_final_basic_turn():
    r = replay([V(0, True), S(1.0, "What time is it?", True), V(1.2, False),
                A(2.112, True), E(5)])
    t = r["turns"][0]
    assert t["n"] == 1
    assert t["text"] == "What time is it?"
    assert t["user_end"] == approx(1.2)
    assert t["reply_at"] == approx(1.7)
    assert t["first_audio"] == approx(2.112)
    assert t["latency"] == approx(0.912)
    assert t["tools"] == []
    assert t["tool_time"] == approx(0.0)
    assert t["interrupted"] is False
    assert r["end"] == 5


@pytest.mark.parametrize("text", ["Done.", "Really?", "Yes!", "Done.  ", "wait..."])
def test_B12_finished_punctuation(text):
    r = replay([V(0, True), S(0.5, text, True), V(1.0, False), E(10)])
    assert r["turns"][0]["reply_at"] == approx(1.5)


def test_B13_unfinished_final_uses_slow_silence():
    r = replay([V(0, True), S(1, "I want to", True), V(2.0, False), E(10)])
    assert r["turns"][0]["reply_at"] == approx(3.2)
    assert r["turns"][0]["text"] == "I want to"


def test_B14_partial_only_waits_max_wait():
    r = replay([V(0, True), S(1, "what", False), V(2.0, False), E(10)])
    assert r["turns"][0]["reply_at"] == approx(5.0)
    assert r["turns"][0]["text"] == "what"


def test_B14_final_arriving_early_cuts_wait():
    r = replay([V(0, True), S(1.5, "hello", False), V(2.0, False),
                S(2.3, "Hello.", True), E(10)])
    assert r["turns"][0]["reply_at"] == approx(2.5)
    assert r["turns"][0]["text"] == "Hello."


def test_B14_final_arriving_after_min_replies_at_arrival():
    r = replay([V(0, True), S(1.5, "hello", False), V(2.0, False),
                S(3.0, "Hello.", True), E(10)])
    assert r["turns"][0]["reply_at"] == approx(3.0)


def test_B14_final_after_max_wait_is_too_late():
    r = replay([V(0, True), S(1, "what", False), V(2.0, False),
                S(5.5, "What now?", True), E(10)])
    assert r["turns"][0]["reply_at"] == approx(5.0)
    assert r["turns"][0]["text"] == "what"
    assert r["errors"] == []


def test_B14_no_stt_waits_max_wait():
    r = replay([V(0, True), V(1, False), E(10)])
    assert r["turns"][0]["text"] == ""
    assert r["turns"][0]["reply_at"] == approx(4.0)


def test_B12_resume_before_deadline_same_turn():
    r = replay([V(0, True), S(0.5, "Hi", True), V(1.0, False), V(1.5, True),
                S(2.0, "there.", True), V(2.5, False), E(10)])
    assert len(r["turns"]) == 1
    t = r["turns"][0]
    assert t["text"] == "Hi there."
    assert t["user_end"] == approx(2.5)
    assert t["reply_at"] == approx(3.0)


def test_B12_resume_at_deadline_is_new_turn():
    r = replay([V(0, True), S(0.5, "Hi.", True), V(1.0, False), V(1.5, True),
                V(2.0, False), E(2.0)])
    assert len(r["turns"]) == 2
    assert r["turns"][0]["reply_at"] == approx(1.5)
    t2 = r["turns"][1]
    assert t2["n"] == 2
    assert t2["text"] == ""
    assert t2["user_end"] == approx(2.0)
    assert t2["reply_at"] is None


def test_B22_end_while_speaking():
    r = replay([V(0, True), E(1)])
    t = r["turns"][0]
    assert t["user_end"] is None
    assert t["reply_at"] is None
    assert t["latency"] is None
    assert r["end"] == 1


def test_B12_deadline_never_reached_without_end():
    r = replay([V(0, True), S(0.5, "Hi.", True), V(1.0, False)])
    assert r["turns"][0]["reply_at"] is None
    assert r["end"] is None


def test_B13_blank_final_is_not_finished():
    r = replay([V(0, True), S(0.5, "", True), V(1.0, False), E(10)])
    assert r["turns"][0]["reply_at"] == approx(2.2)
    assert r["turns"][0]["text"] == ""


def test_B7_stt_before_speech_ignored():
    r = replay([S(0, "hello.", True), V(1, True), V(2, False), E(10)])
    assert r["turns"][0]["text"] == ""
    assert r["turns"][0]["reply_at"] == approx(5.0)
    assert r["errors"] == []


def test_B6_repeated_vad_ignored():
    r = replay([V(0, True), V(0.5, True), S(0.6, "Hi.", True), V(1, False),
                V(1.2, False), E(5)])
    assert len(r["turns"]) == 1
    assert r["turns"][0]["user_end"] == 1
    assert r["turns"][0]["reply_at"] == approx(1.5)
    assert r["errors"] == []


def test_B22_integer_times():
    r = replay([V(0, True), S(1, "Yes!", True), V(2, False), A(3, True), E(4)])
    t = r["turns"][0]
    assert t["user_end"] == 2
    assert t["reply_at"] == approx(2.5)
    assert t["first_audio"] == 3
    assert t["latency"] == approx(1)


# ---- B8 agent audio -------------------------------------------------------
def test_B8_first_audio_is_first_playback_only():
    r = replay(HI + [A(2, True), A(2.5, True), A(3, False), A(3.5, True), E(5)])
    t = r["turns"][0]
    assert t["first_audio"] == 2
    assert t["latency"] == approx(1.0)


def test_B8_audio_before_reply_has_no_owner():
    r = replay([A(0, True), A(0.5, False), V(1, True), S(1.2, "Hi.", True),
                V(1.5, False), E(5)])
    t = r["turns"][0]
    assert t["first_audio"] is None
    assert t["latency"] is None
    assert t["reply_at"] == approx(2.0)


# ---- B9 / B17 tools -------------------------------------------------------
def test_B17_tool_time_and_latency():
    r = replay([V(0, True), S(1, "Hi.", True), V(1.2, False), T(1.8, "search", "start"),
                T(2.05, "search", "end"), A(2.112, True), E(5)])
    t = r["turns"][0]
    assert t["tools"] == ["search"]
    assert t["tool_time"] == approx(0.25)
    assert t["latency"] == approx(0.912)


def test_B17_same_tool_twice():
    r = replay(HI + [T(2, "a", "start"), T(2.5, "a", "end"), T(3, "a", "start"),
                     T(3.25, "a", "end"), E(5)])
    assert r["turns"][0]["tools"] == ["a", "a"]
    assert r["turns"][0]["tool_time"] == approx(0.75)


def test_B19_stray_tool():
    assert replay([T(0, "x", "end")])["errors"] == [(1, "stray_tool")]
    assert replay([V(0, True), T(0.5, "x", "start")])["errors"] == [(2, "stray_tool")]


def test_B19_bad_tool_phase():
    r = replay(HI + [T(2, "x", "middle")])
    assert r["errors"] == [(4, "bad_tool")]


def test_B19_bad_tool_duplicate_start():
    r = replay(HI + [T(2, "x", "start"), T(2.1, "x", "start"), E(3)])
    assert r["errors"] == [(5, "bad_tool")]
    assert r["turns"][0]["tools"] == ["x"]


def test_B17_unfinished_tool_counted_to_end():
    r = replay(HI + [T(2.0, "x", "start"), E(3.5)])
    assert r["turns"][0]["tool_time"] == approx(1.5)


def test_B17_unfinished_tool_counted_to_last_line_without_end():
    r = replay(HI + [T(2.0, "x", "start"), A(3.0, True)])
    assert r["turns"][0]["tool_time"] == approx(1.0)


def test_B17_tool_spanning_next_turn_stays_with_start_turn():
    r = replay(HI + [T(2, "x", "start"), V(3, True), V(4, False), T(4.2, "x", "end"), E(10)])
    assert r["turns"][0]["tool_time"] == approx(2.2)
    assert r["turns"][0]["tools"] == ["x"]
    assert r["turns"][1]["tool_time"] == approx(0.0)
    assert r["turns"][1]["tools"] == []


def test_B19_stray_tool_line_does_not_advance_clock():
    # Fixer: a rejected tool line, like any rejected line, changes no state.
    r = replay([V(0, True), S(0.5, "Hi.", True), V(1.0, False), T(1.6, "x", "end"),
                V(1.55, True)])
    assert r["errors"] == [(4, "stray_tool")]
    assert r["turns"][0]["reply_at"] == approx(1.5)
    assert len(r["turns"]) == 2


def test_B19_far_future_stray_tool_does_not_swallow_log():
    r = replay([V(0, True), T(100, "x", "start"), V(1, False), E(5)])
    assert r["errors"] == [(2, "stray_tool")]
    assert r["turns"][0]["reply_at"] == approx(4.0)
    assert r["end"] == 5


def test_B17_tool_start_at_reply_deadline_is_not_stray():
    r = replay(HI + [T(1.6, "x", "start"), T(2.0, "x", "end"), E(5)])
    assert r["errors"] == []
    assert r["turns"][0]["tools"] == ["x"]
    assert r["turns"][0]["tool_time"] == approx(0.4)


def test_B18_bad_keyword_settings_fall_back_to_defaults():
    r = replay([V(0, True), V(1, False), E(5)], max_wait="x")
    assert r["turns"][0]["reply_at"] == approx(4.0)
    r = replay([V(0, True), S(0.5, "Hi.", True), V(1, False), E(5)], min_silence=None)
    assert r["turns"][0]["reply_at"] == approx(1.5)


def test_B12_float_noise_at_deadline_still_new_turn():
    r = replay([V(0, True), S(0.05, "Hi.", True), V(0.1, False), V(0.3, True), E(5)],
               min_silence=0.2)
    assert len(r["turns"]) == 2
    assert r["turns"][0]["reply_at"] == approx(0.3)


def test_B12_closing_quote_after_period_is_finished():
    r = replay([V(0, True), S(0.5, "Done.\u201d", True), V(1, False), E(5)])
    assert r["turns"][0]["reply_at"] == approx(1.5)


def test_B20_byte_order_mark_is_ignored():
    assert replay(["\ufeff" + E(0)])["errors"] == []


def test_B16_two_word_filler_is_backchannel():
    r = replay(BASE + [V(2.5, True), S(2.6, "uh huh", True), V(2.7, False), E(10)])
    assert r["interrupts"] == []


# ---- B15 / B16 / B23 interrupts -------------------------------------------
def _interrupts(r):
    return [(i["at"], i["turn"]) for i in r["interrupts"]]


def test_B15_long_overlap_interrupts():
    r = replay(BASE + [V(2.5, True), V(3.0, False), E(10)])
    assert len(r["interrupts"]) == 1
    assert r["interrupts"][0]["at"] == approx(2.8)
    assert r["interrupts"][0]["turn"] == 1
    assert r["turns"][0]["interrupted"] is True
    assert r["turns"][1]["user_end"] == approx(3.0)
    assert r["turns"][1]["reply_at"] == approx(6.0)
    assert r["turns"][1]["interrupted"] is False


def test_B15_short_overlap_no_interrupt():
    r = replay(BASE + [V(2.5, True), V(2.7, False), E(10)])
    assert r["interrupts"] == []
    assert r["turns"][0]["interrupted"] is False


@pytest.mark.parametrize("text", ["Yeah!", "Ok, ok.", "yeah", "OK"])
def test_B16_backchannel_no_interrupt(text):
    r = replay(BASE + [V(2.5, True), S(2.6, text, True), V(2.7, False), E(10)])
    assert r["interrupts"] == []


def test_B16_real_words_interrupt():
    r = replay(BASE + [V(2.5, True), S(2.6, "wait stop", True), V(2.7, False), E(10)])
    assert len(r["interrupts"]) == 1
    assert r["interrupts"][0]["at"] == approx(2.6)
    assert r["interrupts"][0]["turn"] == 1
    assert r["turns"][0]["interrupted"] is True


def test_B16_partial_words_do_not_interrupt():
    r = replay(BASE + [V(2.5, True), S(2.6, "wait", False), V(2.7, False), E(10)])
    assert r["interrupts"] == []


def test_B15_one_interrupt_per_episode():
    r = replay(BASE + [V(2.5, True), S(2.6, "stop", True), V(3.0, False), E(10)])
    assert len(r["interrupts"]) == 1
    assert r["interrupts"][0]["at"] == approx(2.6)


def test_B15_new_episode_can_interrupt_again():
    r = replay(BASE + [V(2.5, True), S(2.6, "stop", True), V(3.0, False),
                       A(3.2, False), A(3.5, True), V(4, True), V(4.5, False), E(10)])
    got = _interrupts(r)
    assert len(got) == 2
    assert got[0][0] == approx(2.6) and got[0][1] == 1
    assert got[1][0] == approx(4.3) and got[1][1] == 1


def test_B15_agent_starts_while_user_speaks():
    r = replay([V(0, True), S(1, "Hi.", True), V(1.2, False), V(3.0, True),
                A(3.1, True), V(3.5, False), E(10)])
    t1 = r["turns"][0]
    assert t1["first_audio"] == approx(3.1)
    assert t1["latency"] == approx(1.9)
    assert len(r["interrupts"]) == 1
    assert r["interrupts"][0]["at"] == approx(3.4)
    assert r["interrupts"][0]["turn"] == 1


def test_B15_audio_stops_before_threshold():
    r = replay(BASE + [V(2.5, True), A(2.7, False), V(3.0, False), E(10)])
    assert r["interrupts"] == []


def test_B23_greeting_interrupt_has_no_turn():
    r = replay([A(0, True), V(0.1, True), V(0.6, False), E(5)])
    assert len(r["interrupts"]) == 1
    assert r["interrupts"][0]["at"] == approx(0.4)
    assert r["interrupts"][0]["turn"] is None
    assert r["turns"][0]["interrupted"] is False


def test_B23_interrupt_shape():
    r = replay(BASE + [V(2.5, True), V(3.0, False), E(10)])
    assert set(r["interrupts"][0]) == {"at", "turn"}


# ---- B21 / B22 result shape -----------------------------------------------
def test_B21_result_keys_and_example_replay():
    r = replay(EXAMPLE)
    assert set(r) == {"turns", "interrupts", "errors", "end"}
    assert r["end"] == approx(7.0)
    assert r["errors"] == [(3, "bad_json")]
    assert len(r["turns"]) == 2
    assert len(r["interrupts"]) == 1
    assert r["interrupts"][0]["at"] == approx(2.8)
    assert r["interrupts"][0]["turn"] == 1


def test_B22_turn_fields_example():
    r = replay(EXAMPLE)
    t1, t2 = r["turns"]
    assert set(t1) == TURN_KEYS and set(t2) == TURN_KEYS
    assert t1["n"] == 1 and t2["n"] == 2
    assert t1["text"] == "What time is it?"
    assert t1["reply_at"] == approx(1.7)
    assert t1["user_end"] == approx(1.2)
    assert t1["first_audio"] == approx(2.112)
    assert t1["latency"] == approx(0.912)
    assert t1["tools"] == ["clock"]
    assert t1["tool_time"] == approx(0.25)
    assert t1["interrupted"] is True
    assert t2["text"] == "ok"
    assert t2["user_end"] == approx(4.8)
    assert t2["reply_at"] == approx(6.0)
    assert t2["first_audio"] is None
    assert t2["latency"] is None
    assert t2["tools"] == []
    assert t2["tool_time"] == approx(0.0)
    assert t2["interrupted"] is False


def test_B22_latency_is_first_audio_minus_user_end():
    r = replay([V(0, True), S(0.4, "Go.", True), V(0.7, False), A(1.95, True), E(3)])
    t = r["turns"][0]
    assert t["latency"] == approx(t["first_audio"] - t["user_end"])
    assert t["latency"] == approx(1.25)


# ---- B24-B27 report -------------------------------------------------------
def _turn(n, reply_at=None, latency=None, tool_time=0.0, interrupted=False, text=""):
    return {"n": n, "text": text, "reply_at": reply_at, "user_end": None,
            "first_audio": None, "latency": latency, "tools": [],
            "tool_time": tool_time, "interrupted": interrupted}


def _result(turns, interrupts=(), errors=()):
    return {"turns": list(turns), "interrupts": list(interrupts),
            "errors": list(errors), "end": None}


def test_B24_B25_B26_B27_example_report_exact():
    assert report(replay(EXAMPLE)) == EXAMPLE_REPORT


def test_B24_header_and_counts():
    lines = report(replay(EXAMPLE)).splitlines()
    assert lines[0] == "TURN REPORT"
    assert lines[1] == "turns: 2  interrupts: 1  errors: 1"


def test_B25_table_header_and_rows():
    lines = report(replay(EXAMPLE)).splitlines()
    assert lines[2] == " #  reply_at  latency  tools  int  text"
    assert lines[3] == " 1     1.700    0.912  0.250  yes  What time is it?"
    assert lines[4] == " 2     6.000        -  0.000  no   ok"


def test_B24_empty_report():
    assert report(replay([])) == (
        "TURN REPORT\n"
        "turns: 0  interrupts: 0  errors: 0\n"
        " #  reply_at  latency  tools  int  text\n"
        "latency p50: -  p90: -  max: -\n"
    )


def test_B25_row_with_unknowns():
    out = report(_result([_turn(1)]))
    assert out.splitlines()[3] == " 1         -        -  0.000  no"


def test_B25_wide_values():
    out = report(_result([_turn(12, reply_at=15.25, latency=2.0, tool_time=12.5,
                                 interrupted=True, text="Hi")]))
    assert out.splitlines()[3] == "12    15.250    2.000  12.500  yes  Hi"


def test_B26_percentiles_ten_values():
    turns = [_turn(i + 1, reply_at=float(i), latency=round((i + 1) / 10, 1))
             for i in range(10)]
    turns.append(_turn(11))
    out = report(_result(turns))
    assert "latency p50: 0.500  p90: 0.900  max: 1.000" in out.splitlines()


def test_B26_percentiles_two_values():
    out = report(_result([_turn(1, latency=0.2), _turn(2, latency=0.4)]))
    assert "latency p50: 0.200  p90: 0.400  max: 0.400" in out.splitlines()


def test_B27_errors_section():
    out = report(_result([], errors=[(2, "bad_t"), (7, "stray_tool")]))
    lines = out.splitlines()
    assert lines[1] == "turns: 0  interrupts: 0  errors: 2"
    i = lines.index("errors:")
    assert lines[i + 1:i + 3] == ["  line 2: bad_t", "  line 7: stray_tool"]


def test_B27_no_errors_section_when_none():
    out = report(_result([_turn(1)]))
    assert "errors:" not in out.splitlines()


def test_B25_newline_in_text_printed_as_space():
    out = report(_result([_turn(1, text="a\nb")]))
    assert out.splitlines()[3].endswith("a b")


# ---- B18 robustness -------------------------------------------------------
def _random_line(rng):
    kind = rng.random()
    if kind < 0.15:
        return "".join(rng.choice('{}[]":,tx 01.-#\n') for _ in range(rng.randint(0, 20)))
    if kind < 0.2:
        return rng.choice([None, 5, 1.5, [], {}, True])
    values = [None, True, False, 0, 1, -1, 0.3, 2.5, 1e309, "x", "start", "end",
              "", "Hi.", "yeah", [], {}, "middle"]
    d = {}
    if rng.random() < 0.9:
        d["t"] = rng.choice([rng.uniform(0, 20), rng.randint(0, 20), "1", None, -2, True])
    if rng.random() < 0.95:
        d["type"] = rng.choice(["vad", "stt", "agent_audio", "tool", "config", "end",
                                "bogus", 3])
    for key in ["speaking", "text", "final", "playing", "name", "phase",
                "min_silence", "slow_silence", "max_wait", "interrupt_min", "zz"]:
        if rng.random() < 0.3:
            d[key] = rng.choice(values + [rng.uniform(0, 3)])
    try:
        return json.dumps(d)
    except ValueError:
        return "{}"


def test_B18_fuzz_never_crashes():
    rng = random.Random(12345)
    for _ in range(200):
        lines = [_random_line(rng) for _ in range(rng.randint(0, 40))]
        r = replay(lines)
        assert set(r) == {"turns", "interrupts", "errors", "end"}
        assert isinstance(report(r), str)


def test_B18_sorted_fuzz_never_crashes():
    rng = random.Random(777)
    for _ in range(200):
        evs = []
        t = 0.0
        for _ in range(rng.randint(0, 40)):
            t += rng.choice([0, 0.1, 0.2, 0.5, 1.0, 3.0])
            typ = rng.choice(["vad", "stt", "agent_audio", "tool", "config"])
            if typ == "vad":
                evs.append(V(t, rng.random() < 0.5))
            elif typ == "stt":
                evs.append(S(t, rng.choice(["Hi.", "yeah", "so", "wait stop", ""]),
                             rng.random() < 0.5))
            elif typ == "agent_audio":
                evs.append(A(t, rng.random() < 0.5))
            elif typ == "tool":
                evs.append(T(t, rng.choice(["a", "b"]), rng.choice(["start", "end"])))
            else:
                evs.append(C(t, {rng.choice(["min_silence", "interrupt_min"]):
                                 rng.choice([0.1, 0.4, 1.0])}))
        if rng.random() < 0.5:
            evs.append(E(t + 1))
        r = replay(evs)
        assert isinstance(report(r), str)
