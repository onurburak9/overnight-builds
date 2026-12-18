"""Visible tests for turn_replay (Spec T5). Expected values worked out from SPEC.md by hand."""
import json

import pytest

from turn_replay import replay, report


# ---------------------------------------------------------------- helpers

def _j(**kw):
    return json.dumps(kw)


def vad(t, b):
    return _j(t=t, type="vad", speaking=b)


def fin(t, text):
    return _j(t=t, type="stt", text=text, final=True)


def par(t, text):
    return _j(t=t, type="stt", text=text, final=False)


def aud(t, b):
    return _j(t=t, type="agent_audio", playing=b)


def tool(t, name, phase):
    return _j(t=t, type="tool", name=name, phase=phase)


def cfg(t, **kw):
    d = {"t": t, "type": "config"}
    d.update(kw)
    return json.dumps(d)


def end(t):
    return _j(t=t, type="end")


def T(n, text, reply_at, user_end, first_audio, latency, tools, tool_time, interrupted):
    return {"n": n, "text": text, "reply_at": reply_at, "user_end": user_end,
            "first_audio": first_audio, "latency": latency, "tools": tools,
            "tool_time": tool_time, "interrupted": interrupted}


def I(at, turn):
    return {"at": at, "turn": turn}


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def same(actual, expected):
    """Compare turn / interrupt dicts (or lists of them) with float tolerance."""
    if isinstance(expected, list):
        assert isinstance(actual, list) and len(actual) == len(expected), (actual, expected)
        for a, e in zip(actual, expected):
            same(a, e)
        return
    if isinstance(expected, dict):
        assert isinstance(actual, dict) and set(actual) == set(expected), (actual, expected)
        for k in expected:
            a, e = actual[k], expected[k]
            if isinstance(e, bool):
                assert a is e, (k, actual, expected)
            elif _num(e):
                assert _num(a) and a == pytest.approx(e, abs=1e-9), (k, actual, expected)
            elif e is None:
                assert a is None, (k, actual, expected)
            else:
                assert a == e, (k, actual, expected)
        return
    assert actual == expected


def errs(result):
    return [tuple(e) for e in result["errors"]]


# ---------------------------------------------------------------- P1-P7

def test_P1_blank_and_comment_lines_skipped():
    r = replay(["", "   ", "# c", "  #x\n", end(0)])
    assert errs(r) == []
    assert r["end"] == 0
    assert r["turns"] == [] and r["interrupts"] == []


def test_P1_line_numbers_count_blank_lines():
    r = replay(["", "# note", "nope", end(1)])
    assert errs(r) == [(3, "bad_json")]


def test_P1_surrounding_whitespace_and_crlf():
    r = replay(['  {"t":0,"type":"end"}\r\n'])
    assert errs(r) == [] and r["end"] == 0


def test_P2_bad_json_variants():
    r = replay(['{"t":1,"type":"end"', '[1,2]', '"s"', 'null', '{"t":1,"type":"end"} x'])
    assert errs(r) == [(i, "bad_json") for i in range(1, 6)]
    assert r["end"] is None


def test_P2_duplicate_keys_last_wins():
    r = replay(['{"t":5,"t":1,"type":"end"}'])
    assert errs(r) == [] and r["end"] == 1


def test_P2_never_raises_on_deep_nesting():
    r = replay(["[" * 100000, end(0)])
    assert errs(r) == [(1, "bad_json")]
    assert r["end"] == 0


def test_P3_bad_t_variants():
    lines = ['{"type":"end"}', '{"t":true,"type":"end"}', '{"t":"1","type":"end"}',
             '{"t":-0.5,"type":"end"}', '{"t":NaN,"type":"end"}',
             '{"t":Infinity,"type":"end"}', '{"t":1e400,"type":"end"}',
             '{"t":null,"type":"end"}']
    r = replay(lines)
    assert errs(r) == [(i, "bad_t") for i in range(1, 9)]
    assert r["end"] is None


def test_P3_bad_type_and_t_checked_first():
    lines = ['{"t":1}', '{"t":1,"type":"foo"}', '{"t":1,"type":["vad"]}',
             '{"t":1,"type":{"a":1}}', '{"t":"x","type":"foo"}']
    r = replay(lines)
    assert errs(r) == [(1, "bad_type"), (2, "bad_type"), (3, "bad_type"),
                       (4, "bad_type"), (5, "bad_t")]


def test_P3_zero_and_int_t_accepted():
    r = replay(['{"t":0,"type":"vad","speaking":true}', '{"t":2.5,"type":"end"}'])
    assert errs(r) == [] and r["end"] == 2.5


def test_P4_bad_field_variants():
    lines = ['{"t":0,"type":"vad","speaking":1}',
             '{"t":0,"type":"vad"}',
             '{"t":0,"type":"stt","text":5,"final":true}',
             '{"t":0,"type":"stt","text":"a","final":"true"}',
             '{"t":0,"type":"stt","text":"a"}',
             '{"t":0,"type":"agent_audio","playing":0}',
             '{"t":0,"type":"tool","name":"","phase":"start"}',
             '{"t":0,"type":"tool","name":"x","phase":"stop"}',
             '{"t":0,"type":"tool","name":3,"phase":"start"}',
             '{"t":0,"type":"vad","speaking":false,"x":1}']
    r = replay(lines)
    assert errs(r) == [(i, "bad_field") for i in range(1, 10)]


def test_P4_bad_field_precedes_after_end():
    r = replay([end(1), '{"t":3,"type":"vad","speaking":"x"}'])
    assert errs(r) == [(2, "bad_field")]


def test_P5_out_of_order_and_equal_times():
    r = replay([vad(2, True), vad(1, False), vad(2, False), end(2)])
    assert errs(r) == [(2, "out_of_order")]
    assert r["end"] == 2 and r["turns"] == []


def test_P6_after_end_and_precedence():
    lines = [end(1), vad(2, True), vad(0, True), "bad", "", end(3),
             '{"t":3,"type":"vad","speaking":"x"}', cfg(4, min_silence=-1)]
    r = replay(lines)
    assert errs(r) == [(2, "after_end"), (3, "after_end"), (4, "bad_json"),
                       (6, "after_end"), (7, "bad_field"), (8, "after_end")]
    assert r["end"] == 1


def test_P7_error_line_moves_no_time():
    lines = [vad(0.5, True), vad(1.0, False), fin(1.125, "Hello."),
             '{"t":9,"type":"bogus"}', end(1.25)]
    r = replay(lines)
    assert errs(r) == [(4, "bad_type")]
    assert r["end"] == 1.25
    assert r["turns"] == []  # reply due 1.5 never fires; line 5 is not out_of_order


def test_P7_errors_in_line_order():
    r = replay(["x", vad(1, True), "{", vad(0, True), end(1)])
    assert errs(r) == [(1, "bad_json"), (3, "bad_json"), (4, "out_of_order")]


# ---------------------------------------------------------------- C1

def test_C1_config_overrides_arguments():
    r = replay([cfg(0, min_silence=0.25), vad(0.25, True), fin(0.5, "Yes."),
                vad(1.0, False), end(1.25)], min_silence=5)
    assert errs(r) == []
    same(r["turns"], [T(1, "Yes.", 1.25, 1.0, None, None, [], 0.0, False)])
    assert r["end"] == 1.25


def test_C1_bad_config_variants_then_valid():
    lines = [cfg(0, foo=1), cfg(0, min_silence=0), cfg(0, max_wait=True),
             cfg(0, slow_silence=2, min_silence=-1),
             '{"t":0,"type":"config","min_silence":NaN}',
             '{"t":0,"type":"config","interrupt_min":"1"}',
             cfg(0, slow_silence=2), cfg(0, min_silence=1),
             vad(0, True), fin(0.5, "hello"), vad(1.0, False), end(3.0)]
    r = replay(lines)
    assert errs(r) == [(i, "bad_config") for i in (1, 2, 3, 4, 5, 6, 8)]
    same(r["turns"], [T(1, "hello", 3.0, 1.0, None, None, [], 0.0, False)])
    assert r["end"] == 3.0


def test_C1_no_partial_apply():
    r = replay([cfg(0, slow_silence=2, min_silence=-1), vad(0, True), fin(0.5, "hello"),
                vad(1.0, False), end(2.5)])
    assert errs(r) == [(1, "bad_config")]
    same(r["turns"], [T(1, "hello", 2.2, 1.0, None, None, [], 0.0, False)])


def test_C1_not_first_and_out_of_order_precedes():
    r = replay([vad(1.0, True), cfg(0.5, min_silence=1), cfg(1.0, min_silence=1), end(1.0)])
    assert errs(r) == [(2, "out_of_order"), (3, "bad_config")]
    assert r["end"] == 1.0


def test_C1_stray_tool_counts_as_first_accepted():
    r = replay([tool(0, "x", "start"), cfg(0, min_silence=0.25), fin(0.5, "Hi."), end(1)])
    assert errs(r) == [(1, "stray_tool"), (2, "bad_config")]
    same(r["turns"], [T(1, "Hi.", 0.5, 0, None, None, [], 0.0, False)])
    assert r["end"] == 1


def test_C1_empty_config_is_valid_and_counts_as_first():
    r = replay([cfg(0), cfg(0, min_silence=1), end(0)])
    assert errs(r) == [(2, "bad_config")]


def test_C1_interrupt_min_from_config():
    r = replay([cfg(0, interrupt_min=0.5), aud(1.0, True), vad(1.0, True), end(2.0)])
    assert errs(r) == []
    same(r["interrupts"], [I(1.5, None)])


# ---------------------------------------------------------------- T1, T2

def test_T1_timer_fires_before_event():
    # reply due 1.0 fires before the tool event at 1.0 is handled, so the tool belongs to it
    r = replay([vad(0, True), fin(0.25, "ok."), vad(0.5, False),
                tool(1.0, "lookup", "start"), end(1.0)])
    assert errs(r) == []
    same(r["turns"], [T(1, "ok.", 1.0, 0.5, None, None, ["lookup"], 0.0, False)])


def test_T1_reply_fires_before_audio_start():
    r = replay([vad(1.0, True), fin(1.125, "What time is it?"), vad(1.25, False),
                aud(2.0, True), end(3.0)])
    same(r["turns"], [T(1, "What time is it?", 1.75, 1.25, 2.0, 0.75, [], 0.0, False)])
    assert r["end"] == 3.0


def test_T2_no_end_timers_never_fire():
    r = replay([vad(0, True), fin(0.25, "Hi."), vad(1.0, False)])
    assert r["turns"] == [] and r["end"] is None


def test_T2_not_due_before_end():
    r = replay([vad(0, True), fin(0.5, "hello there"), vad(1.0, False), end(2.0)],
               slow_silence=1.25)
    assert r["turns"] == [] and r["end"] == 2.0


def test_T2_due_exactly_at_end():
    r = replay([vad(0, True), fin(0.5, "hello there"), vad(1.0, False), end(2.25)],
               slow_silence=1.25)
    same(r["turns"], [T(1, "hello there", 2.25, 1.0, None, None, [], 0.0, False)])


# ---------------------------------------------------------------- W1

def test_W1_stripping_case_and_repeats():
    r = replay([aud(0, True), par(0.5, "Okay... WAIT!"), par(0.75, "Uh-huh, wait wait"), end(1)])
    same(r["interrupts"], [I(0.75, None)])
    assert r["turns"] == []


def test_W1_no_words_partial_gives_no_r3():
    r = replay([vad(0, True), par(0.25, "... ?"), vad(0.5, False), end(10)])
    assert r["turns"] == []


def test_W1_backchannels_are_not_content():
    r = replay([aud(0, True), par(0.25, "yeah uh-huh mm-hmm ok okay right sure"),
                fin(0.5, "Sure, OK."), end(1)])
    assert r["interrupts"] == [] and r["turns"] == []


# ---------------------------------------------------------------- U1, U2

def test_U1_duplicate_vad_ignored():
    r = replay([vad(0, True), fin(0.25, "x."), vad(1.0, False), vad(1.25, False), end(1.5)])
    same(r["turns"], [T(1, "x.", 1.5, 1.0, None, None, [], 0.0, False)])


def test_U1_initial_vad_off_zero():
    r = replay([fin(2, "Hi."), end(2)])
    same(r["turns"], [T(1, "Hi.", 2, 0, None, None, [], 0.0, False)])


def test_U2_empty_final_clears_partial():
    r = replay([vad(0, True), par(0.125, "hold on"), fin(0.25, "   "), vad(0.5, False), end(10)])
    assert r["turns"] == []


def test_U2_finals_stripped_and_partial_ignored_when_buffer():
    r = replay([vad(0, True), fin(0.125, "  hi  "), fin(0.25, "how are you?"),
                par(0.375, "extra"), vad(0.5, False), end(1.0)])
    same(r["turns"], [T(1, "hi how are you?", 1.0, 0.5, None, None, [], 0.0, False)])


# ---------------------------------------------------------------- R2-R6

def test_R2_min_silence_on_punctuation():
    r = replay([vad(1.0, True), fin(1.125, "Done!"), vad(1.25, False), end(2.0)])
    same(r["turns"], [T(1, "Done!", 1.75, 1.25, None, None, [], 0.0, False)])


def test_R2_last_final_decides_silence():
    base = [vad(0, True), fin(0.25, "Hi."), fin(0.5, "um"), vad(1.0, False)]
    assert replay(base + [end(1.5)])["turns"] == []
    same(replay(base + [end(2.25)])["turns"],
         [T(1, "Hi. um", 2.2, 1.0, None, None, [], 0.0, False)])


def test_R3_partial_timeout():
    r = replay([vad(0, True), par(0.25, "book a"), vad(0.5, False), end(3.5)])
    same(r["turns"], [T(1, "book a", 3.5, 0.5, None, None, [], 0.0, False)])


def test_R3_partial_text_stripped():
    r = replay([vad(0, True), par(0.25, "  book a  "), vad(0.5, False), end(4)])
    same(r["turns"], [T(1, "book a", 3.5, 0.5, None, None, [], 0.0, False)])


def test_R4_partial_past_due_fires_at_due_time():
    r = replay([par(5, "turn on lights"), end(5)])
    same(r["turns"], [T(1, "turn on lights", 3.0, 0, None, None, [], 0.0, False)])


def test_R4_final_punctuation_makes_reply_fire_now():
    r = replay([vad(0, True), fin(0.5, "hello"), vad(1.0, False), fin(1.75, "there."), end(2)])
    same(r["turns"], [T(1, "hello there.", 1.75, 1.0, None, None, [], 0.0, False)])


def test_R5_vad_on_cancels_and_recomputes():
    r = replay([vad(0, True), fin(0.25, "a b."), vad(0.5, False), vad(0.75, True),
                fin(0.875, "c"), vad(1.0, False), end(3.0)])
    same(r["turns"], [T(1, "a b. c", 2.2, 1.0, None, None, [], 0.0, False)])


def test_R6_reply_clears_buffer():
    r = replay([fin(1, "A."), fin(2, "B."), end(2)])
    same(r["turns"], [T(1, "A.", 1, 0, None, None, [], 0.0, False),
                      T(2, "B.", 2, 0, None, None, [], 0.0, False)])


# ---------------------------------------------------------------- G1-G5

def test_G1_turn_keys():
    r = replay([fin(1, "A."), end(1)])
    assert set(r["turns"][0]) == {"n", "text", "reply_at", "user_end", "first_audio",
                                  "latency", "tools", "tool_time", "interrupted"}
    assert r["turns"][0]["n"] == 1


def test_G2_only_latest_turn_and_duplicate_start():
    r = replay([fin(1.0, "A."), aud(1.5, True), aud(1.75, True), aud(2.0, False),
                fin(2.5, "B."), fin(3.0, "C."), aud(3.5, True), end(4)])
    same(r["turns"], [T(1, "A.", 1.0, 0, 1.5, 1.5, [], 0.0, False),
                      T(2, "B.", 2.5, 0, None, None, [], 0.0, False),
                      T(3, "C.", 3.0, 0, 3.5, 3.5, [], 0.0, False)])


def test_G2_running_playback_is_not_a_start():
    r = replay([aud(0.5, True), par(1.0, "stop it now"), par(1.5, "okay"),
                aud(3.5, False), aud(4.0, True), end(4.0)])
    same(r["interrupts"], [I(1.0, None)])
    same(r["turns"], [T(1, "okay", 3.0, 0, 4.0, 4.0, [], 0.0, False)])


def test_G3_G4_tool_accumulation_and_close_at_first_audio():
    r = replay([fin(1.0, "Hi."), tool(2.0, "search", "start"), tool(2.25, "search", "end"),
                tool(2.5, "search", "start"), tool(2.5, "db", "start"), aud(3.0, True), end(3.0)])
    assert errs(r) == []
    same(r["turns"], [T(1, "Hi.", 1.0, 0, 3.0, 3.0, ["search", "search", "db"], 1.25, False)])


def test_G3_errors_stray_and_bad_tool():
    r = replay([tool(0, "x", "start"), cfg(0, min_silence=0.25), fin(0.5, "Hi."),
                tool(0.75, "y", "end"), tool(1.0, "a", "start"), tool(1.25, "a", "start"),
                aud(2.0, True), tool(2.5, "b", "start"), end(3)])
    assert errs(r) == [(1, "stray_tool"), (2, "bad_config"), (4, "bad_tool"),
                       (6, "bad_tool"), (8, "stray_tool")]
    same(r["turns"], [T(1, "Hi.", 0.5, 0, 2.0, 2.0, ["a"], 1.0, False)])


def test_G3_open_tools_dropped_on_new_turn():
    r = replay([fin(1.0, "A."), tool(1.5, "s", "start"), fin(2.0, "B."),
                tool(2.5, "s", "end"), end(3.0)])
    same(r["turns"], [T(1, "A.", 1.0, 0, None, None, ["s"], 0.0, False),
                      T(2, "B.", 2.0, 0, None, None, [], 0.0, False)])
    assert errs(r) == [(4, "bad_tool")]


def test_G3_error_tool_line_still_moves_time():
    # stray tool at 2 is accepted: a later event at 1 is out_of_order
    r = replay([tool(2, "x", "start"), vad(1, True), end(2)])
    assert errs(r) == [(1, "stray_tool"), (2, "out_of_order")]


def test_G4_open_tools_at_log_end_add_nothing():
    r = replay([fin(1.0, "Hi."), tool(1.5, "s", "start"), end(5)])
    same(r["turns"], [T(1, "Hi.", 1.0, 0, None, None, ["s"], 0.0, False)])


def test_G5_interrupt_of_later_playback_not_turns():
    r = replay([fin(1.0, "A."), aud(1.5, True), aud(2.0, False), aud(2.5, True),
                par(3.0, "hey listen"), end(3)])
    same(r["interrupts"], [I(3.0, None)])
    same(r["turns"], [T(1, "A.", 1.0, 0, 1.5, 1.5, [], 0.0, False),
                      T(2, "hey listen", 3.0, 0, None, None, [], 0.0, False)])


# ---------------------------------------------------------------- B0-B6

def test_B0_duplicate_audio_stop_ignored():
    r = replay([aud(0, False), aud(1, False), end(1)])
    assert errs(r) == [] and r["interrupts"] == []


def test_B1_interrupt_by_vad():
    r = replay([vad(0.5, True), fin(0.625, "Hi."), vad(0.75, False), aud(1.5, True),
                vad(2.0, True), vad(2.5, False), aud(3.0, False), end(3.0)])
    same(r["turns"], [T(1, "Hi.", 1.25, 0.75, 1.5, 0.75, [], 0.0, True)])
    same(r["interrupts"], [I(2.3, 1)])


def test_B1_cancelled_by_vad_off():
    r = replay([vad(0.5, True), fin(0.625, "Hi."), vad(0.75, False), aud(1.5, True),
                vad(2.0, True), vad(2.25, False), aud(3.0, False), end(3.0)])
    same(r["turns"], [T(1, "Hi.", 1.25, 0.75, 1.5, 0.75, [], 0.0, False)])
    assert r["interrupts"] == []


def test_B1_boundary_vad_off_at_due():
    r = replay([aud(1.0, True), vad(2.0, True), vad(2.25, False), end(3)], interrupt_min=0.25)
    same(r["interrupts"], [I(2.25, None)])


def test_B1_boundary_playback_stop():
    r = replay([aud(1.0, True), vad(2.0, True), aud(2.25, False), end(3)], interrupt_min=0.25)
    same(r["interrupts"], [I(2.25, None)])
    r = replay([aud(1.0, True), vad(2.0, True), aud(2.0, False), end(3)], interrupt_min=0.25)
    assert r["interrupts"] == []


def test_B1_vad_on_before_playback():
    r = replay([vad(0.25, True), aud(1.0, True), end(2.0)], interrupt_min=0.25)
    same(r["interrupts"], [I(1.25, None)])


def test_B2_partial_interrupt_then_r3_from_old_vad_off():
    r = replay([vad(0.5, True), fin(0.75, "Hi."), vad(1.0, False), aud(2.0, True),
                par(2.5, "no, no"), end(4.0)])
    same(r["turns"], [T(1, "Hi.", 1.5, 1.0, 2.0, 1.0, [], 0.0, True),
                      T(2, "no, no", 4.0, 1.0, None, None, [], 0.0, False)])
    same(r["interrupts"], [I(2.5, 1)])


def test_B2_final_interrupt_then_r4():
    r = replay([fin(1.0, "Hi."), aud(2.0, True), fin(3.0, "No, stop that."), end(3.0)])
    same(r["turns"], [T(1, "Hi.", 1.0, 0, 2.0, 2.0, [], 0.0, True),
                      T(2, "No, stop that.", 3.0, 0, None, None, [], 0.0, False)])
    same(r["interrupts"], [I(3.0, 1)])


def test_B2_interrupt_then_past_due_r3():
    r = replay([aud(4.0, True), par(5.0, "turn on lights"), end(6.0)])
    same(r["interrupts"], [I(5.0, None)])
    same(r["turns"], [T(1, "turn on lights", 3.0, 0, None, None, [], 0.0, False)])


def test_B3_short_transcripts_ignored_during_playback():
    r = replay([vad(0.5, True), fin(0.75, "Hi."), vad(1.0, False), aud(2.0, True),
                par(2.5, "okay sure"), par(2.75, "yeah, I"), fin(3.0, "Uh-huh!"), end(4.0)])
    same(r["turns"], [T(1, "Hi.", 1.5, 1.0, 2.0, 1.0, [], 0.0, False)])
    assert r["interrupts"] == []


def test_B3_ignored_partial_does_not_replace_pending():
    # "book a table" pending before playback; "ok" during playback is ignored
    r = replay([vad(0, True), par(0.25, "book a table"), vad(0.5, False),
                aud(1.0, True), par(1.25, "ok"), end(3.5)])
    same(r["turns"], [T(1, "book a table", 3.5, 0.5, None, None, [], 0.0, False)])


def test_B4_one_interrupt_per_playback_and_new_playback():
    r = replay([aud(0, True), vad(0.25, True), vad(0.75, False), vad(1.0, True),
                aud(1.25, False), aud(1.5, True), end(2.0)], interrupt_min=0.25)
    same(r["interrupts"], [I(0.5, None), I(1.75, None)])


def test_B4_transcripts_normal_after_interrupt():
    r = replay([aud(0.5, True), par(1.0, "stop it now"), fin(1.5, "ok."), end(1.5)])
    same(r["interrupts"], [I(1.0, None)])
    same(r["turns"], [T(1, "ok.", 1.5, 0, None, None, [], 0.0, False)])


def test_B6_interrupt_turn_number():
    r = replay([fin(1.0, "A."), aud(1.5, True), vad(2.0, True), end(3.0)])
    same(r["interrupts"], [I(2.3, 1)])
    assert r["turns"][0]["interrupted"] is True


# ---------------------------------------------------------------- E1, O1

def test_E1_end_fires_timers_then_records():
    r = replay([vad(0, True), fin(0.25, "Hi."), vad(1.0, False), end(1.5), vad(2, True)])
    same(r["turns"], [T(1, "Hi.", 1.5, 1.0, None, None, [], 0.0, False)])
    assert r["end"] == 1.5
    assert errs(r) == [(5, "after_end")]


def test_E1_no_end_is_none():
    assert replay([vad(0, True)])["end"] is None


def test_O1_result_shape():
    r = replay([])
    assert set(r) == {"turns", "interrupts", "errors", "end"}
    assert r["turns"] == [] and r["interrupts"] == [] and r["errors"] == [] and r["end"] is None
    r = replay(["bad"])
    assert r["errors"] == [(1, "bad_json")]
    assert isinstance(r["errors"][0], tuple)


# ---------------------------------------------------------------- O2-O7

SPEC_EXAMPLE = (
    "TURN REPORT\n"
    "turns: 2  interrupts: 1  errors: 1\n"
    " #  reply_at  latency  tools  int  text\n"
    " 1     1.700    0.912  0.250  yes  What time is it?\n"
    " 2     6.000        -  0.000  no   ok\n"
    "latency p50: 0.912  p90: 0.912  max: 0.912\n"
    "errors:\n"
    "  line 3: bad_json\n"
)


def _spec_result():
    return {"turns": [T(1, "What time is it?", 1.7, 0.788, 1.7, 0.912, ["x"], 0.25, True),
                      T(2, "ok", 6.0, 5.0, None, None, [], 0.0, False)],
            "interrupts": [I(1.0, 1)], "errors": [(3, "bad_json")], "end": 7.0}


def _result_with(turns, errors=()):
    return {"turns": turns, "interrupts": [], "errors": list(errors), "end": None}


def test_O2_spec_example_exact():
    assert report(_spec_result()) == SPEC_EXAMPLE


def test_O2_every_line_ends_with_newline():
    for res in (_spec_result(), _result_with([])):
        out = report(res)
        assert out.endswith("\n") and not out.endswith("\n\n")


def test_O3_counts_line():
    res = {"turns": [], "interrupts": [I(1, None), I(2, None)],
           "errors": [(1, "bad_json"), (2, "bad_t"), (3, "bad_type")], "end": None}
    assert report(res).split("\n")[1] == "turns: 0  interrupts: 2  errors: 3"


def test_O4_row_from_replay():
    r = replay([vad(1.0, True), fin(1.125, "What time is it?"), vad(1.25, False),
                aud(2.0, True), end(3.0)])
    lines = report(r).split("\n")
    assert lines[3] == " 1     1.750    0.750  0.000  no   What time is it?"
    assert lines[4] == "latency p50: 0.750  p90: 0.750  max: 0.750"
    assert lines[5] == "errors: none"


def test_O4_text_truncation():
    t30 = "abcdefghijklmnopqrstuvwxyz1234"
    t31 = "abcdefghijklmnopqrstuvwxyz12345"
    res = _result_with([T(1, t30, 1.0, 0.0, None, None, [], 0.0, False),
                        T(2, t31, 2.0, 0.0, None, None, [], 0.0, False)])
    lines = report(res).split("\n")
    assert lines[3] == " 1     1.000        -  0.000  no   " + t30
    assert lines[4] == " 2     2.000        -  0.000  no   abcdefghijklmnopqrstuvwxyz1..."


def test_O4_wide_values():
    res = _result_with([T(10, "x", 12345.6789, 0.0, None, None, [], 12.5, True)])
    assert report(res).split("\n")[3] == "10  12345.679        -  12.500  yes  x"


def _lat_line(lats):
    turns = [T(i + 1, "t", 1.0, 0.0, None if l is None else l, l, [], 0.0, False)
             for i, l in enumerate(lats)]
    lines = report(_result_with(turns)).split("\n")
    return lines[3 + len(turns)]


def test_O5_percentiles():
    assert _lat_line([2.0, 0.5, 1.0, None]) == "latency p50: 1.000  p90: 2.000  max: 2.000"
    assert _lat_line([0.5, 1.0]) == "latency p50: 0.500  p90: 1.000  max: 1.000"
    assert _lat_line([float(i) for i in range(1, 11)]) == \
        "latency p50: 5.000  p90: 9.000  max: 10.000"


def test_O5_no_latencies():
    assert _lat_line([None, None]) == "latency p50: -  p90: -  max: -"


def test_O6_errors_listed_in_order():
    out = report(_result_with([], [(1, "bad_json"), (4, "stray_tool")]))
    assert out.endswith("errors:\n  line 1: bad_json\n  line 4: stray_tool\n")


def test_O6_errors_none():
    assert report(_result_with([])).endswith("errors: none\n")


def test_O7_empty_report():
    assert report(_result_with([])) == (
        "TURN REPORT\n"
        "turns: 0  interrupts: 0  errors: 0\n"
        " #  reply_at  latency  tools  int  text\n"
        "latency p50: -  p90: -  max: -\n"
        "errors: none\n"
    )


def test_huge_int_t_never_raises():
    big = 10 ** 400
    r = replay([vad(0, True), fin(1, "hi."), _j(t=big, type="vad", speaking=False),
                aud(big + 1, True), end(big + 2)])
    assert len(r["turns"]) == 1 and r["turns"][0]["latency"] == 1
    assert report(r).startswith("TURN REPORT\n")
    r = replay([vad(big, True), aud(big, True), end(big + 1)])
    assert len(r["interrupts"]) == 1
    r = replay([fin(big, "hi.")], min_silence=1)
    assert r["turns"][0]["reply_at"] == big  # R4: fires at the final's t
    assert f" {big}.000  " in report(r)
