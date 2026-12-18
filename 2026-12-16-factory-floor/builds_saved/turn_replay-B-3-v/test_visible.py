"""Visible tests for turn_replay. Clause ids B1..B25 are those assigned in PLAN.md
(the brief itself has none). Expected values are worked out by hand from SPEC.md,
with PLAN.md decisions used only where the brief is silent."""

import ast
import inspect
import json
import os
import random
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import turn_replay  # noqa: E402
from turn_replay import replay, report  # noqa: E402

A = lambda x: pytest.approx(x, abs=1e-6)  # noqa: E731


def ev(t, typ, **kw):
    d = {"t": t, "type": typ}
    d.update(kw)
    return json.dumps(d)


def vad(t, on):
    return ev(t, "vad", speaking=on)


def stt(t, text, final=True):
    return ev(t, "stt", text=text, final=final)


def audio(t, on):
    return ev(t, "agent_audio", playing=on)


def tool(t, name, phase):
    return ev(t, "tool", name=name, phase=phase)


def end(t):
    return ev(t, "end")


def cfg(t, **kw):
    return ev(t, "config", **kw)


def errs(res):
    return [tuple(e) for e in res["errors"]]


# The basic turn from the sample: "What time is it?" finished at 1.2, audio at 2.112.
BASIC = [vad(0.0, True), stt(1.0, "What time is it?"), vad(1.2, False),
         audio(2.112, True), end(3.0)]

# Base log P for interrupts: turn 1 decided at 1.5, agent starts at 2.0.
P = [vad(0.0, True), stt(0.9, "Hi."), vad(1.0, False), audio(2.0, True)]

SAMPLE = [
    '{"t":0.0,"type":"vad","speaking":true}',
    '{"t":1.0,"type":"stt","text":"What time is it?","final":true}',
    '{bad',
    '{"t":1.2,"type":"vad","speaking":false}',
    '{"t":1.7,"type":"tool","name":"clock","phase":"start"}',
    '{"t":1.95,"type":"tool","name":"clock","phase":"end"}',
    '{"t":2.112,"type":"agent_audio","playing":true}',
    '{"t":3.0,"type":"vad","speaking":true}',
    '{"t":3.4,"type":"stt","text":"ok","final":true}',
    '{"t":4.8,"type":"vad","speaking":false}',
    '{"t":7.0,"type":"end"}',
]

SAMPLE_REPORT = """TURN REPORT
turns: 2  interrupts: 1  errors: 1
 #  reply_at  latency  tools  int  text
 1     1.700    0.912  0.250  yes  What time is it?
 2     6.000        -  0.000  no   ok
latency p50: 0.912  p90: 0.912  max: 0.912
errors:
  line 3: bad_json"""


# ---------------------------------------------------------------- B1 module

def test_B1_stdlib_only_imports():
    path = os.path.join(HERE, "turn_replay.py")
    with open(path) as f:
        tree = ast.parse(f.read())
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.add(node.module.split(".")[0])
    std = getattr(sys, "stdlib_module_names", None)
    if std is None:
        pytest.skip("no stdlib list on this Python")
    assert names <= set(std) | {"__future__"}, names - set(std)


# ---------------------------------------------------------------- B2/B3 API

def test_B2_replay_signature_defaults():
    sig = inspect.signature(replay)
    params = sig.parameters
    assert list(params)[0] == "lines"
    assert params["min_silence"].default == 0.5
    assert params["slow_silence"].default == 1.2
    assert params["max_wait"].default == 3.0
    assert params["interrupt_min"].default == 0.3


def test_B2_kwarg_min_silence_used():
    res = replay(BASIC, min_silence=0.3)
    assert res["turns"][0]["reply_at"] == A(1.5)


def test_B2_kwarg_slow_silence_used():
    lines = [vad(0, True), stt(0.5, "I want to"), vad(1.0, False), end(5)]
    assert replay(lines, slow_silence=2.0)["turns"][0]["reply_at"] == A(3.0)


def test_B2_kwarg_max_wait_used():
    lines = [vad(0, True), vad(1.0, False), end(5)]
    assert replay(lines, max_wait=2.0)["turns"][0]["reply_at"] == A(3.0)


def test_B2_kwarg_interrupt_min_used():
    lines = P + [vad(2.5, True), vad(2.9, False), end(8)]
    assert replay(lines, interrupt_min=1.0)["interrupts"] == []


def test_B3_report_returns_str():
    out = report(replay(SAMPLE))
    assert isinstance(out, str)


# ---------------------------------------------------------------- B4 lines

def test_B4_empty_list():
    assert replay([]) == {"turns": [], "interrupts": [], "errors": [], "end": None}


def test_B4_line_numbers_are_one_based_and_count_blanks():
    res = replay(["", "# c", "{bad"])
    assert errs(res) == [(3, "bad_json")]


def test_B4_non_string_items_do_not_crash():
    res = replay([None, 7])
    assert errs(res) == [(1, "bad_json"), (2, "bad_json")]


# ---------------------------------------------------------------- B5 t / type

def test_B5_bad_t_cases():
    lines = ['{"type":"end"}', '{"t":"1","type":"end"}', '{"t":true,"type":"end"}',
             '{"t":-1,"type":"end"}', '{"t":NaN,"type":"end"}',
             '{"t":Infinity,"type":"end"}']
    res = replay(lines)
    assert errs(res) == [(i, "bad_t") for i in range(1, 7)]
    assert res["end"] is None


def test_B5_bad_type_cases():
    res = replay(['{"t":1}', '{"t":1,"type":"foo"}', '{"t":1,"type":5}'])
    assert errs(res) == [(1, "bad_type"), (2, "bad_type"), (3, "bad_type")]


def test_B5_t_checked_before_type():
    assert errs(replay(['{"type":"foo"}'])) == [(1, "bad_t")]


def test_B5_integer_t_accepted():
    res = replay(['{"t":0,"type":"vad","speaking":true}',
                  '{"t":1,"type":"vad","speaking":false}', '{"t":5,"type":"end"}'])
    assert res["errors"] == []
    assert res["turns"][0]["user_end"] == 1
    assert res["end"] == 5


# ---------------------------------------------------------------- B6-B9 fields

def test_B6_vad_missing_or_wrong_speaking_is_bad_field():
    res = replay(['{"t":1,"type":"vad"}', '{"t":1,"type":"vad","speaking":"yes"}'])
    assert errs(res) == [(1, "bad_field"), (2, "bad_field")]
    assert res["turns"] == []


def test_B7_stt_bad_fields():
    res = replay(['{"t":1,"type":"stt","text":"hi"}',
                  '{"t":1,"type":"stt","text":3,"final":true}'])
    assert errs(res) == [(1, "bad_field"), (2, "bad_field")]


def test_B8_agent_audio_non_bool_is_bad_field():
    assert errs(replay(['{"t":1,"type":"agent_audio","playing":1}'])) == [(1, "bad_field")]


def test_B9_tool_bad_phase_and_empty_name():
    res = replay(['{"t":1,"type":"tool","name":"x","phase":"mid"}',
                  '{"t":1,"type":"tool","name":"","phase":"start"}'])
    assert errs(res) == [(1, "bad_tool"), (2, "bad_tool")]


def test_B9_tool_wrong_field_types_bad_field():
    res = replay(['{"t":1,"type":"tool","phase":"start"}',
                  '{"t":1,"type":"tool","name":"x","phase":1}'])
    assert errs(res) == [(1, "bad_field"), (2, "bad_field")]


# ---------------------------------------------------------------- B10 config

def test_B10_config_overrides_min_silence():
    res = replay([cfg(0, min_silence=0.2)] + BASIC)
    assert res["errors"] == []
    assert res["turns"][0]["reply_at"] == A(1.4)


@pytest.mark.parametrize("line", [
    '{"t":0,"type":"config","foo":1}',
    '{"t":0,"type":"config","min_silence":-1}',
    '{"t":0,"type":"config","max_wait":"3"}',
    '{"t":0,"type":"config","max_wait":true}',
    '{"t":0,"type":"config","slow_silence":0.4}',
    '{"t":0,"type":"config","min_silence":0.1,"bogus":2}',
])
def test_B10_bad_config_rejected_atomically(line):
    res = replay([line] + BASIC)
    assert errs(res) == [(1, "bad_config")]
    assert res["turns"][0]["reply_at"] == A(1.7)


def test_B10_empty_config_is_noop():
    res = replay([cfg(0)] + BASIC)
    assert res["errors"] == []
    assert res["turns"][0]["reply_at"] == A(1.7)


def test_B10_config_not_retroactive_on_pending_deadline():
    lines = [vad(0, True), stt(0.9, "Hi."), vad(1.0, False), cfg(1.1, min_silence=0.1), end(3)]
    res = replay(lines)
    assert res["errors"] == []
    assert res["turns"][0]["reply_at"] == A(1.5)


def test_B10_rejected_config_still_advances_clock():
    lines = [vad(0, True), stt(0.9, "Hi."), vad(1.0, False), cfg(2.0, foo=1)]
    res = replay(lines)
    assert errs(res) == [(4, "bad_config")]
    assert res["turns"][0]["reply_at"] == A(1.5)


def test_B10_config_interrupt_min():
    lines = [cfg(0, interrupt_min=1.0)] + P + [vad(2.5, True), vad(2.9, False), end(8)]
    assert replay(lines)["interrupts"] == []


# ---------------------------------------------------------------- B11 end

def test_B11_end_sets_end_time():
    assert replay(BASIC)["end"] == 3.0


def test_B11_events_after_end():
    lines = [end(5), vad(6, True), end(7), vad(1, True), "{bad"]
    res = replay(lines)
    assert errs(res) == [(2, "after_end"), (3, "after_end"), (4, "after_end"), (5, "bad_json")]
    assert res["end"] == 5
    assert res["turns"] == []


def test_B11_malformed_after_end_keeps_parse_code():
    res = replay([end(5), '{"t":6,"type":"vad"}'])
    assert errs(res) == [(2, "bad_field")]


def test_B11_no_end_means_none():
    res = replay([vad(0, True), stt(0.5, "Hi."), vad(1.0, False)])
    assert res["end"] is None
    assert res["turns"][0]["reply_at"] is None


def test_B11_no_end_horizon_is_last_event():
    res = replay([vad(0, True), stt(0.5, "Hi."), vad(1.0, False), audio(1.6, False)])
    assert res["turns"][0]["reply_at"] == A(1.5)


# ---------------------------------------------------------------- B12-B14 timing

def test_B12_finished_final_short_silence():
    t = replay(BASIC)["turns"][0]
    assert t["n"] == 1
    assert t["text"] == "What time is it?"
    assert t["user_end"] == A(1.2)
    assert t["reply_at"] == A(1.7)
    assert t["first_audio"] == A(2.112)
    assert t["latency"] == A(0.912)


@pytest.mark.parametrize("text", ["Really?", "Stop!", "Done. "])
def test_B12_question_bang_and_trailing_space(text):
    lines = [vad(0, True), stt(0.5, text), vad(1.0, False), end(5)]
    assert replay(lines)["turns"][0]["reply_at"] == A(1.5)


def test_B12_late_final_shortens_wait():
    lines = [vad(0, True), vad(1.0, False), stt(1.2, "Hi."), end(5)]
    assert replay(lines)["turns"][0]["reply_at"] == A(1.5)


def test_B12_late_final_after_silence_elapsed():
    lines = [vad(0, True), vad(1.0, False), stt(2.0, "Hi."), end(5)]
    assert replay(lines)["turns"][0]["reply_at"] == A(2.0)


def test_B12_pause_and_resume_same_turn():
    lines = [vad(0, True), stt(0.9, "Hello."), vad(1.0, False), vad(1.3, True),
             stt(1.8, "Bye."), vad(2.0, False), end(4)]
    res = replay(lines)
    assert len(res["turns"]) == 1
    t = res["turns"][0]
    assert t["text"] == "Hello. Bye."
    assert t["user_end"] == A(2.0)
    assert t["reply_at"] == A(2.5)


def test_B12_resume_at_deadline_starts_new_turn():
    lines = [vad(0, True), stt(0.9, "Hi."), vad(1.0, False), vad(1.5, True),
             vad(2.0, False), end(6)]
    res = replay(lines)
    assert len(res["turns"]) == 2
    assert res["turns"][0]["reply_at"] == A(1.5)
    assert res["turns"][1]["n"] == 2
    assert res["turns"][1]["user_end"] == A(2.0)
    assert res["turns"][1]["reply_at"] == A(5.0)


def test_B13_unfinished_final_slow_silence():
    lines = [vad(0, True), stt(0.5, "I want to"), vad(1.0, False), end(5)]
    t = replay(lines)["turns"][0]
    assert t["reply_at"] == A(2.2)
    assert t["text"] == "I want to"


def test_B13_late_unfinished_final():
    lines = [vad(0, True), vad(1.0, False), stt(1.1, "so"), end(5)]
    assert replay(lines)["turns"][0]["reply_at"] == A(2.2)


def test_B13_silence_capped_at_max_wait():
    lines = [cfg(0, slow_silence=5.0), vad(0, True), stt(0.5, "so"), vad(1.0, False), end(9)]
    res = replay(lines)
    assert res["errors"] == []
    assert res["turns"][0]["reply_at"] == A(4.0)


def test_B14_partial_only_waits_max_wait():
    lines = [vad(0, True), stt(0.5, "what time", final=False), vad(1.0, False), end(5)]
    t = replay(lines)["turns"][0]
    assert t["reply_at"] == A(4.0)
    assert t["text"] == "what time"


def test_B14_no_transcript_waits_max_wait():
    lines = [vad(0, True), vad(1.0, False), end(5)]
    t = replay(lines)["turns"][0]
    assert t["reply_at"] == A(4.0)
    assert t["text"] == ""


def test_B14_end_before_deadline_undecided():
    res = replay([vad(0, True), vad(1.0, False), end(2.0)])
    t = res["turns"][0]
    assert t["reply_at"] is None
    assert t["latency"] is None
    assert res["end"] == 2.0


def test_B14_still_speaking_at_end():
    t = replay([vad(0, True), end(2)])["turns"][0]
    assert t["user_end"] is None
    assert t["reply_at"] is None


def test_B14_duplicate_vad_events_noop():
    lines = [vad(0, True), vad(0.2, True), vad(1.0, False), vad(1.1, False), end(5)]
    res = replay(lines)
    assert len(res["turns"]) == 1
    assert res["turns"][0]["user_end"] == A(1.0)
    assert res["errors"] == []


def test_B14_stt_before_any_vad_ignored():
    res = replay([stt(0, "hello."), end(1)])
    assert res["turns"] == []
    assert res["errors"] == []


# ---------------------------------------------------------------- B15/B16 interrupts

def test_B15_long_overlap_counts():
    res = replay(P + [vad(2.5, True), vad(2.9, False), end(8)])
    assert res["interrupts"] == [{"at": 2.5, "turn": 1}]
    assert res["turns"][0]["interrupted"] is True
    assert res["turns"][1]["n"] == 2
    assert res["turns"][1]["user_end"] == A(2.9)
    assert res["turns"][1]["interrupted"] is False


def test_B15_exactly_interrupt_min_counts():
    res = replay(P + [vad(2.5, True), vad(2.8, False), end(8)])
    assert res["interrupts"] == [{"at": 2.5, "turn": 1}]


def test_B15_agent_stops_first_short_overlap():
    res = replay(P + [vad(2.5, True), audio(2.6, False), vad(3.0, False), end(8)])
    assert res["interrupts"] == []
    assert res["turns"][0]["interrupted"] is False


def test_B16_lagging_real_final_after_agent_stops_counts():
    res = replay(P + [vad(2.5, True), audio(2.6, False), vad(3.0, False),
                      stt(3.1, "stop please"), end(8)])
    assert res["interrupts"] == [{"at": 2.5, "turn": 1}]
    assert res["turns"][0]["interrupted"] is True


def test_B16_lagging_backchannel_final_does_not_count():
    res = replay(P + [vad(2.5, True), audio(2.6, False), vad(3.0, False),
                      stt(3.1, "yeah"), end(8)])
    assert res["interrupts"] == []


def test_B2_invalid_kwargs_rejected():
    for kw in ({"min_silence": "x"}, {"max_wait": -1}, {"interrupt_min": 0},
               {"min_silence": 2, "slow_silence": 1}):
        with pytest.raises(ValueError):
            replay(BASIC, **kw)


def test_B22_reply_audio_after_new_turn_starts():
    lines = [vad(0, True), stt(0.5, "Hi."), vad(1, False), vad(1.6, True),
             audio(1.8, True), vad(2, False), end(9)]
    t1, t2 = replay(lines)["turns"]
    assert t1["first_audio"] == A(1.8) and t1["latency"] == A(0.8)
    assert t2["first_audio"] is None


def test_B14_late_final_replaces_partial_text():
    lines = [vad(0, True), stt(0.5, "wha", final=False), vad(1, False),
             stt(4.5, "What time is it?"), end(5)]
    t = replay(lines)["turns"][0]
    assert t["text"] == "What time is it?"
    assert t["reply_at"] == A(4.0)


def test_B25_multiline_text_kept_on_one_row():
    out = report({"turns": [_turn(1, 1.0, None, text="a\nb")]})
    assert "  a b" in out.splitlines()[3]


def test_B15_overlap_open_at_end_counts():
    res = replay(P + [vad(2.5, True), end(3.0)])
    assert res["interrupts"] == [{"at": 2.5, "turn": 1}]


def test_B15_greeting_overlap_has_no_turn():
    res = replay([audio(0, True), vad(0.5, True), vad(1.0, False), end(5)])
    assert res["interrupts"] == [{"at": 0.5, "turn": None}]
    assert res["turns"][0]["interrupted"] is False


def test_B16_short_backchannel_no_interrupt():
    res = replay(P + [vad(2.5, True), vad(2.6, False), stt(2.7, "yeah"), end(8)])
    assert res["interrupts"] == []


def test_B16_short_but_real_counts():
    res = replay(P + [vad(2.5, True), vad(2.6, False), stt(2.7, "stop please"), end(8)])
    assert res["interrupts"] == [{"at": 2.5, "turn": 1}]
    assert res["turns"][0]["interrupted"] is True


@pytest.mark.parametrize("text,count", [
    ("Uh huh.", 0), ("ok, yeah", 0), ("Okay!", 0), ("yeah but no", 1)])
def test_B16_backchannel_phrases(text, count):
    res = replay(P + [vad(2.5, True), vad(2.6, False), stt(2.7, text), end(8)])
    assert len(res["interrupts"]) == count


def test_B16_one_interrupt_per_episode():
    res = replay(P + [vad(2.5, True), stt(2.7, "wait wait"), vad(3.0, False), end(8)])
    assert res["interrupts"] == [{"at": 2.5, "turn": 1}]


# ---------------------------------------------------------------- B17 tools

def test_B17_tool_time_in_turn():
    lines = BASIC[:3] + [tool(1.7, "clock", "start"), tool(1.95, "clock", "end")] + BASIC[3:]
    res = replay(lines)
    assert res["errors"] == []
    t = res["turns"][0]
    assert t["tools"] == ["clock"]
    assert t["tool_time"] == A(0.25)


def test_B17_stray_end_before_turn():
    assert errs(replay([tool(0, "x", "end")])) == [(1, "stray_tool")]


def test_B17_stray_start_before_turn():
    assert errs(replay([tool(0, "x", "start")])) == [(1, "stray_tool")]


def test_B17_stray_end_without_start():
    res = replay([vad(0, True), tool(0.5, "y", "end"), end(1)])
    assert errs(res) == [(2, "stray_tool")]


def test_B17_duplicate_start_bad_tool():
    lines = [vad(0, True), tool(1, "x", "start"), tool(1.5, "x", "start"),
             tool(2, "x", "end"), end(3)]
    res = replay(lines)
    assert errs(res) == [(3, "bad_tool")]
    assert res["turns"][0]["tools"] == ["x"]
    assert res["turns"][0]["tool_time"] == A(1.0)


def test_B17_unclosed_tool_closes_at_end():
    res = replay([vad(0, True), tool(2, "x", "start"), end(3.5)])
    assert res["turns"][0]["tool_time"] == A(1.5)


def test_B17_tool_attributed_to_start_turn():
    lines = [vad(0, True), stt(0.9, "Hi."), vad(1.0, False), tool(2, "x", "start"),
             vad(3, True), tool(4, "x", "end"), end(5)]
    res = replay(lines)
    assert res["turns"][0]["tools"] == ["x"]
    assert res["turns"][0]["tool_time"] == A(2.0)
    assert res["turns"][1]["tools"] == []
    assert res["turns"][1]["tool_time"] == A(0.0)


def test_B17_overlapping_tools_both_counted():
    lines = [vad(0, True), tool(1.0, "a", "start"), tool(1.5, "b", "start"),
             tool(2.0, "a", "end"), tool(2.5, "b", "end"), end(3)]
    t = replay(lines)["turns"][0]
    assert t["tools"] == ["a", "b"]
    assert t["tool_time"] == A(2.0)


# ---------------------------------------------------------------- B18 never crash

def test_B18_fuzz_never_crashes():
    rng = random.Random(1234)
    types = ["vad", "stt", "agent_audio", "tool", "config", "end", "zzz", 3, None]
    vals = [True, False, None, 0, -1, 1.5, "x", "", [], {}, "start", "end",
            "Hi.", float("nan")]
    keys = ["speaking", "text", "final", "playing", "name", "phase",
            "min_silence", "slow_silence", "max_wait", "interrupt_min", "foo"]
    for _ in range(300):
        lines = []
        for _ in range(rng.randint(0, 25)):
            r = rng.random()
            if r < 0.1:
                lines.append("".join(rng.choice('{}[]",:tx 1') for _ in range(rng.randint(0, 12))))
            elif r < 0.15:
                lines.append(rng.choice([None, 5, [], ""]))
            else:
                d = {}
                if rng.random() < 0.9:
                    d["t"] = rng.choice([rng.uniform(-1, 10), rng.randint(0, 10), "1", None])
                if rng.random() < 0.95:
                    d["type"] = rng.choice(types)
                for k in rng.sample(keys, rng.randint(0, 4)):
                    d[k] = rng.choice(vals)
                lines.append(json.dumps(d))
        res = replay(lines)
        report(res)


def test_B18_valid_events_after_bad_line_processed():
    res = replay(["{bad"] + BASIC)
    assert errs(res) == [(1, "bad_json")]
    t = res["turns"][0]
    assert t["reply_at"] == A(1.7)
    assert t["latency"] == A(0.912)


# ---------------------------------------------------------------- B19 errors

def test_B19_bad_json_cases():
    res = replay(['{"t": 1', '[1,2]', '5', 'null'])
    assert errs(res) == [(1, "bad_json"), (2, "bad_json"), (3, "bad_json"), (4, "bad_json")]


def test_B19_out_of_order():
    res = replay([vad(2, True), vad(1, False), vad(2, False)])
    assert errs(res) == [(2, "out_of_order")]
    assert len(res["turns"]) == 1
    assert res["turns"][0]["user_end"] == A(2)


def test_B19_rejected_line_does_not_move_clock():
    res = replay([vad(1, True), '{"t":9,"type":"vad"}', vad(2, False)])
    assert errs(res) == [(2, "bad_field")]
    assert res["turns"][0]["user_end"] == A(2)


def test_B19_errors_are_tuples_in_line_order():
    res = replay(["{bad", '{"t":1}', vad(0, True), tool(0.5, "q", "end")])
    assert res["errors"] == [(1, "bad_json"), (2, "bad_type"), (4, "stray_tool")]
    assert all(isinstance(e, tuple) for e in res["errors"])


# ---------------------------------------------------------------- B20 skip

def test_B20_blank_and_comment_lines_skipped():
    res = replay(["", "   ", "# note", "   # indented"])
    assert res == {"turns": [], "interrupts": [], "errors": [], "end": None}


# ---------------------------------------------------------------- B21-B24 shapes

def test_B21_result_keys():
    res = replay(BASIC)
    assert set(res) == {"turns", "interrupts", "errors", "end"}


def test_B22_turn_keys():
    t = replay(BASIC)["turns"][0]
    assert set(t) == {"n", "text", "reply_at", "user_end", "first_audio", "latency",
                      "tools", "tool_time", "interrupted"}
    assert t["tools"] == []
    assert t["tool_time"] == A(0.0)
    assert t["interrupted"] is False


def test_B22_audio_before_reply_ignored():
    lines = [vad(0, True), stt(0.9, "Hi."), vad(1.0, False), audio(1.2, True),
             audio(1.3, False), audio(1.8, True), end(3)]
    t = replay(lines)["turns"][0]
    assert t["first_audio"] == A(1.8)
    assert t["latency"] == A(0.8)


def test_B23_no_audio_no_latency():
    lines = [vad(0, True), stt(0.5, "I want to"), vad(1.0, False), end(5)]
    t = replay(lines)["turns"][0]
    assert t["first_audio"] is None
    assert t["latency"] is None


def test_B23_latency_is_first_audio_minus_user_end():
    t = replay(BASIC)["turns"][0]
    assert t["latency"] == A(t["first_audio"] - t["user_end"])


def test_B24_sample_replay_dict():
    res = replay(SAMPLE)
    assert res["interrupts"] == [{"at": 3.0, "turn": 1}]
    assert errs(res) == [(3, "bad_json")]
    assert res["end"] == 7.0
    t1, t2 = res["turns"]
    assert t1["tools"] == ["clock"] and t1["tool_time"] == A(0.25)
    assert t1["interrupted"] is True
    assert t2["n"] == 2 and t2["text"] == "ok"
    assert t2["reply_at"] == A(6.0)
    assert t2["user_end"] == A(4.8)
    assert t2["first_audio"] is None and t2["latency"] is None


# ---------------------------------------------------------------- B25 report

def _turn(n, reply_at, latency, tool_time=0.0, interrupted=False, text=""):
    return {"n": n, "text": text, "reply_at": reply_at, "user_end": None,
            "first_audio": None, "latency": latency, "tools": [],
            "tool_time": tool_time, "interrupted": interrupted}


def _result(turns, interrupts=(), errors=()):
    return {"turns": list(turns), "interrupts": list(interrupts),
            "errors": list(errors), "end": None}


def test_B25_sample_report_exact():
    assert report(replay(SAMPLE)).rstrip("\n") == SAMPLE_REPORT


def test_B25_empty_report():
    assert report(replay([])).rstrip("\n") == (
        "TURN REPORT\nturns: 0  interrupts: 0  errors: 0\n"
        " #  reply_at  latency  tools  int  text\nlatency p50: -  p90: -  max: -")


def test_B25_percentiles_ten():
    res = _result(_turn(i, 1.0 * i, i / 10.0) for i in range(1, 11))
    lines = report(res).splitlines()
    assert "latency p50: 0.500  p90: 0.900  max: 1.000" in lines


def test_B25_percentiles_unsorted_three():
    res = _result([_turn(1, 1.0, 0.3), _turn(2, 2.0, 0.1), _turn(3, 3.0, 0.2)])
    lines = report(res).splitlines()
    assert "latency p50: 0.200  p90: 0.300  max: 0.300" in lines


def test_B25_undecided_row_dashes():
    lines = report(_result([_turn(1, None, None)])).splitlines()
    assert " 1         -        -  0.000  no" in lines


def test_B25_wide_values_widen():
    lines = report(_result([_turn(12, 123.4567, 0.5, text="hi")])).splitlines()
    assert any(l.startswith("12   123.457") for l in lines)


def test_B25_no_errors_block_when_empty():
    out = report(replay(BASIC))
    assert "errors:\n" not in out + "\n"
    assert out.splitlines()[1] == "turns: 1  interrupts: 0  errors: 0"
