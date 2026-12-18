"""Hidden acceptance suite for T5 (turn_replay). Test names start with the spec clause id they check."""
import json
import pytest
from turn_replay import replay, report


def L(*evs):
    out = []
    for e in evs:
        out.append(e if isinstance(e, str) else json.dumps(e))
    return out


def vad(t, s): return {"t": t, "type": "vad", "speaking": s}
def stt(t, text, final=True): return {"t": t, "type": "stt", "text": text, "final": final}
def aud(t, p): return {"t": t, "type": "agent_audio", "playing": p}
def tool(t, name, phase): return {"t": t, "type": "tool", "name": name, "phase": phase}
def end(t): return {"t": t, "type": "end"}
def cfg(t, **kw): return dict({"t": t, "type": "config"}, **kw)


def R(x):
    return round(x, 6)


def brief(res):
    return [(tr["n"], tr["text"], R(tr["reply_at"])) for tr in res["turns"]]


def ints(res):
    return [(R(i["at"]), i["turn"]) for i in res["interrupts"]]


def basic_turn(t0=0.0, text="What time is it?"):
    return [vad(t0, True), stt(t0 + 1.0, text), vad(t0 + 1.2, False)]


# ---------------- P: reading the log ----------------

def test_P1_blank_and_comment_lines_skipped_but_counted():
    lines = ["", "   ", "# a comment", "  # indented comment", "{bad", json.dumps(end(1))]
    r = replay(lines)
    assert r["errors"] == [(5, "bad_json")]
    assert r["end"] == 1


def test_P1_trailing_newlines_ok():
    lines = [json.dumps(e) + "\n" for e in basic_turn()] + [json.dumps(end(5)) + "\n"]
    r = replay(lines)
    assert brief(r) == [(1, "What time is it?", 1.7)]
    assert r["errors"] == []


@pytest.mark.parametrize("line", ["not json", "[1, 2]", "42", '"text"', "null", "{'t': 1}"])
def test_P2_bad_json(line):
    r = replay([line])
    assert r["errors"] == [(1, "bad_json")]


@pytest.mark.parametrize("t", [True, False, "1.0", None, -0.5, [1]])
def test_P3_bad_t_values(t):
    r = replay([json.dumps({"t": t, "type": "end"})])
    assert r["errors"] == [(1, "bad_t")]
    assert r["end"] is None


def test_P3_missing_t():
    assert replay(['{"type": "end"}'])["errors"] == [(1, "bad_t")]


@pytest.mark.parametrize("lit", ["NaN", "Infinity", "-Infinity", "1e999"])
def test_P3_nonfinite_t(lit):
    assert replay(['{"t": %s, "type": "end"}' % lit])["errors"] == [(1, "bad_t")]


def test_P3_zero_and_int_t_ok():
    r = replay(L({"t": 0, "type": "vad", "speaking": True}, {"t": 2, "type": "end"}))
    assert r["errors"] == [] and r["end"] == 2


@pytest.mark.parametrize("ty", ["VAD", "speech", "", None, 3])
def test_P3_bad_type(ty):
    assert replay([json.dumps({"t": 1, "type": ty})])["errors"] == [(1, "bad_type")]


def test_P3_t_checked_before_type():
    assert replay([json.dumps({"t": "x", "type": "nope"})])["errors"] == [(1, "bad_t")]


@pytest.mark.parametrize("ev", [
    {"t": 1, "type": "vad"},
    {"t": 1, "type": "vad", "speaking": 1},
    {"t": 1, "type": "vad", "speaking": "true"},
    {"t": 1, "type": "stt", "text": "hi"},
    {"t": 1, "type": "stt", "final": True},
    {"t": 1, "type": "stt", "text": 5, "final": True},
    {"t": 1, "type": "stt", "text": "hi", "final": 0},
    {"t": 1, "type": "agent_audio", "playing": None},
    {"t": 1, "type": "tool", "name": "", "phase": "start"},
    {"t": 1, "type": "tool", "name": "lookup", "phase": "begin"},
    {"t": 1, "type": "tool", "name": 7, "phase": "start"},
    {"t": 1, "type": "tool", "phase": "end"},
])
def test_P4_bad_field(ev):
    assert replay([json.dumps(ev)])["errors"] == [(1, "bad_field")]


def test_P4_extra_keys_ignored():
    r = replay(L({"t": 0, "type": "vad", "speaking": True, "conf": 0.9},
                 {"t": 1, "type": "stt", "text": "Hi.", "final": True, "lang": "en"},
                 {"t": 1.2, "type": "vad", "speaking": False, "x": None}, end(3)))
    assert r["errors"] == []
    assert brief(r) == [(1, "Hi.", 1.7)]


def test_P5_out_of_order_skipped():
    r = replay(L(vad(0, True), stt(2, "Hello."), vad(1, False), vad(2.5, False), end(9)))
    assert r["errors"] == [(3, "out_of_order")]
    assert brief(r) == [(1, "Hello.", 3.0)]


def test_P5_equal_times_in_file_order():
    r = replay(L(vad(1, True), stt(1, "Yes."), vad(1, False), end(1.5)))
    assert r["errors"] == []
    assert brief(r) == [(1, "Yes.", 1.5)]


def test_P5_error_line_does_not_move_time():
    # line 2 has a bad field at t=5; line 3 at t=2 is still accepted
    r = replay(L(vad(0, True), {"t": 5, "type": "vad"}, stt(2, "Hi."), vad(2, False), end(3)))
    assert r["errors"] == [(2, "bad_field")]
    assert brief(r) == [(1, "Hi.", 2.5)]


def test_P6_after_end():
    r = replay(L(end(1), vad(2, True), "# fine", "", end(3)))
    assert r["errors"] == [(2, "after_end"), (5, "after_end")]
    assert r["end"] == 1


def test_P6_other_errors_win_after_end():
    r = replay(L(end(1), "oops", {"t": -1, "type": "vad", "speaking": True},
                 {"t": 2, "type": "x"}, {"t": 2, "type": "vad"}))
    assert r["errors"] == [(2, "bad_json"), (3, "bad_t"), (4, "bad_type"), (5, "bad_field")]


def test_P7_after_end_before_out_of_order():
    r = replay(L(end(5), vad(1, True)))
    assert r["errors"] == [(2, "after_end")]


def test_P7_error_line_fires_no_timers():
    lines = basic_turn() + ["garbage"]
    lines = L(*lines)
    lines[-1] = json.dumps({"t": 9, "type": "vad"})
    r = replay(lines)
    assert r["turns"] == []
    assert r["errors"] == [(4, "bad_field")]


def test_P7_errors_sorted_by_line():
    r = replay(L("x", vad(0, True), tool(1, "a", "start"), "y", end(2)))
    assert [e[0] for e in r["errors"]] == [1, 3, 4]
    assert r["errors"][1] == (3, "stray_tool")


def test_P7_error_tuples():
    r = replay(["{"])
    assert r["errors"] == [(1, "bad_json")]
    assert isinstance(r["errors"][0], tuple)


# ---------------- C: config ----------------

def test_C1_config_overrides_min_silence():
    r = replay(L(cfg(0, min_silence=1.0)) + L(*basic_turn(0.0)) + L(end(9)))
    assert brief(r) == [(1, "What time is it?", 2.2)]


def test_C1_config_overrides_kwargs():
    r = replay(L(cfg(0, slow_silence=0.25)) + L(vad(0, True), stt(1, "book a table"), vad(1, False), end(9)),
               slow_silence=5.0)
    assert brief(r) == [(1, "book a table", 1.25)]


def test_C1_config_not_first():
    r = replay(L(vad(0, True), cfg(0, min_silence=2.0), stt(1, "Hi."), vad(1, False), end(9)))
    assert r["errors"] == [(2, "bad_config")]
    assert brief(r) == [(1, "Hi.", 1.5)]


def test_C1_config_after_error_line_still_first():
    r = replay(L("junk", cfg(0, min_silence=2.0), vad(0, True), stt(1, "Hi."), vad(1, False), end(9)))
    assert r["errors"] == [(1, "bad_json")]
    assert brief(r) == [(1, "Hi.", 3.0)]


@pytest.mark.parametrize("kw", [{"min_silence": 0}, {"max_wait": -1}, {"interrupt_min": True},
                                {"slow_silence": "1"}, {"silence": 1.0}, {"min_silence": 1.0, "foo": 2}])
def test_C1_bad_config_values(kw):
    r = replay(L(cfg(0, **kw), vad(0, True), stt(1, "Hi."), vad(1, False), end(9)))
    assert r["errors"] == [(1, "bad_config")]
    assert brief(r) == [(1, "Hi.", 1.5)]


def test_C1_bad_config_no_partial_apply():
    r = replay(L(cfg(0, min_silence=2.0, max_wait=0), vad(0, True), stt(1, "Hi."), vad(1, False), end(9)))
    assert brief(r) == [(1, "Hi.", 1.5)]


def test_C1_second_config_rejected():
    r = replay(L(cfg(0, min_silence=2.0), cfg(0, min_silence=3.0), vad(0, True), stt(1, "Hi."), vad(1, False), end(9)))
    assert r["errors"] == [(2, "bad_config")]
    assert brief(r) == [(1, "Hi.", 3.0)]


def test_C1_empty_config_ok():
    r = replay(L(cfg(0), cfg(1)))
    assert r["errors"] == [(2, "bad_config")]


# ---------------- T: timers ----------------

def test_T1_timer_fires_at_due_inclusive():
    r = replay(L(*basic_turn(), end(1.7)))
    assert brief(r) == [(1, "What time is it?", 1.7)]


def test_T2_timer_after_last_event_never_fires():
    r = replay(L(*basic_turn(), vad(1.69, False)))
    assert r["turns"] == []


def test_T2_no_end_no_extrapolation():
    r = replay(L(*basic_turn()))
    assert r["turns"] == [] and r["end"] is None


def test_T1_reply_at_is_due_time_not_event_time():
    r = replay(L(*basic_turn(), aud(4.0, True), end(9)))
    assert brief(r) == [(1, "What time is it?", 1.7)]


def test_B3_backchannel_final_does_not_block_timer_interrupt():
    # playing; VAD on at 1.0 -> interrupt due 1.3. A reply from an earlier turn? Build equal due.
    lines = L(aud(0, True), vad(1.0, True), stt(1.05, "ok", True), end(5))
    r = replay(lines, interrupt_min=0.3)
    assert ints(r) == [(1.3, None)]


def test_B6_interrupt_after_reply_names_turn():
    # finals in buffer, VAD off at 1.0 (min 0.5 -> reply 1.5). Agent starts playing at 1.1,
    # VAD on at 1.2 cancels reply... so instead check equal due via interrupt timer and reply timer
    # in different states is impossible; check interrupts list order in a single run instead.
    lines = L(vad(0, True), stt(0.5, "Hi there."), vad(0.6, False), aud(2.0, True),
              vad(3.0, True), end(3.3))
    r = replay(lines)
    assert brief(r) == [(1, "Hi there.", 1.1)]
    assert ints(r) == [(3.3, 1)]


def test_T1_firing_reply_recomputes_timers():
    # Two timers chain: reply fires, then no further reply (buffer cleared).
    r = replay(L(*basic_turn(), end(20)))
    assert len(r["turns"]) == 1


def test_T1_timers_fire_before_event_is_handled():
    # reply due 1.7; a final at 2.0 must land in a new buffer, not the first reply
    r = replay(L(*basic_turn(), stt(2.0, "And the date?"), end(9)))
    assert brief(r) == [(1, "What time is it?", 1.7), (2, "And the date?", 2.0)]


# ---------------- W: words ----------------

@pytest.mark.parametrize("text,interrupts", [
    ("yeah okay", 0), ("uh-huh, right.", 0), ("Mm-hmm sure!", 0), ("OK. Yeah?", 0),
    ("wait stop", 1), ("yeah wait stop", 1), ("no, no", 1), ("... ,,,", 0), ("hold on", 1),
])
def test_W1_content_words_for_bargein(text, interrupts):
    r = replay(L(aud(0, True), stt(1.0, text, False), end(1.1)))
    assert len(r["interrupts"]) == interrupts


def test_W1_partial_of_only_punctuation_has_no_words():
    r = replay(L(vad(0, True), stt(0.5, " ?! ", False), vad(1, False), end(10)))
    assert r["turns"] == []


# ---------------- U / R: user turns ----------------

def test_U1_repeated_vad_off_does_not_move_vad_off():
    r = replay(L(vad(0, True), stt(1, "Hi."), vad(1.2, False), vad(1.5, False), end(9)))
    assert brief(r) == [(1, "Hi.", 1.7)]


def test_U1_repeated_vad_on_keeps_first_on_time():
    r = replay(L(aud(0, True), vad(1.0, True), vad(1.2, True), end(1.3)))
    assert ints(r) == [(1.3, None)]


def test_U1_initial_vad_off_is_zero():
    r = replay(L(stt(0.2, "Hi."), end(5)))
    assert brief(r) == [(1, "Hi.", 0.5)]
    assert r["turns"][0]["user_end"] == 0


def test_U2_join_and_strip_finals():
    r = replay(L(vad(0, True), stt(0.5, "  I want "), stt(0.9, "   "), stt(1.2, "two tacos.  "),
                 vad(1.5, False), end(9)))
    assert brief(r) == [(1, "I want two tacos.", 2.0)]


def test_U2_final_clears_partial():
    r = replay(L(vad(0, True), stt(0.5, "book a", False), stt(0.9, "   "), vad(1.0, False), end(9)))
    # final was empty: buffer empty, partial cleared -> no reply
    assert r["turns"] == []


def test_U2_latest_partial_wins():
    r = replay(L(vad(0, True), stt(0.5, "book", False), stt(0.8, " book a table ", False),
                 vad(1.0, False), end(9)))
    assert brief(r) == [(1, "book a table", 4.0)]


def test_R2_punctuation_min_silence():
    for p in ".?!":
        r = replay(L(vad(0, True), stt(1, "Go" + p), vad(1, False), end(9)))
        assert brief(r) == [(1, "Go" + p, 1.5)]


def test_R2_no_punctuation_slow_silence():
    r = replay(L(vad(0, True), stt(1, "Go,"), vad(1, False), end(9)))
    assert brief(r) == [(1, "Go,", 2.2)]


def test_R2_last_final_decides_silence():
    r = replay(L(vad(0, True), stt(0.5, "Hello."), stt(0.8, "I want"), vad(1, False), end(9)))
    assert brief(r) == [(1, "Hello. I want", 2.2)]


def test_R2_custom_params():
    r = replay(L(vad(0, True), stt(1, "Hi."), vad(1, False), end(9)), min_silence=0.25)
    assert brief(r) == [(1, "Hi.", 1.25)]


def test_R3_partial_only_reply_at_max_wait():
    r = replay(L(vad(0, True), stt(0.5, "  um so  ", False), vad(1, False), end(9)))
    assert brief(r) == [(1, "um so", 4.0)]
    assert r["turns"][0]["user_end"] == 1


def test_R3_backchannel_partial_still_counts():
    r = replay(L(vad(0, True), stt(0.5, "yeah", False), vad(1, False), end(9)))
    assert brief(r) == [(1, "yeah", 4.0)]


def test_R3_custom_max_wait():
    r = replay(L(vad(0, True), stt(0.5, "um", False), vad(1, False), end(9)), max_wait=1.0)
    assert brief(r) == [(1, "um", 2.0)]


def test_R4_late_final_fires_at_event_time():
    r = replay(L(vad(0, True), vad(1, False), stt(3, "Late."), end(9)))
    assert brief(r) == [(1, "Late.", 3.0)]
    assert r["turns"][0]["user_end"] == 1


def test_R4_late_final_slow_silence_boundary():
    r = replay(L(vad(0, True), vad(1, False), stt(2.2, "late"), end(9)))
    assert brief(r) == [(1, "late", 2.2)]


def test_R4_not_due_yet_waits():
    r = replay(L(vad(0, True), vad(1, False), stt(1.2, "late"), end(9)))
    assert brief(r) == [(1, "late", 2.2)]


def test_R4_partial_only_then_late_final():
    # partial timer due 4.0; final at 3.0 replaces it, slow due 2.2 <= 3.0 -> fires at 3.0
    r = replay(L(vad(0, True), stt(0.5, "um", False), vad(1, False), stt(3.0, "book it"), end(9)))
    assert brief(r) == [(1, "book it", 3.0)]


def test_R5_vad_on_cancels_and_rearms():
    r = replay(L(vad(0, True), stt(1, "Hi."), vad(1.2, False), vad(1.5, True), stt(2.0, "Bye."),
                 vad(3.0, False), end(9)))
    assert brief(r) == [(1, "Hi. Bye.", 3.5)]


def test_R5_vad_on_at_due_time_reply_fires_first():
    r = replay(L(*basic_turn(), vad(1.7, True), end(9)))
    assert brief(r) == [(1, "What time is it?", 1.7)]


def test_R6_buffer_cleared_after_reply():
    r = replay(L(*basic_turn(), vad(2, True), stt(2.5, "Thanks!"), vad(3, False), end(9)))
    assert brief(r) == [(1, "What time is it?", 1.7), (2, "Thanks!", 3.5)]
    assert r["turns"][1]["user_end"] == 3


def test_R6_partial_cleared_after_reply():
    r = replay(L(vad(0, True), stt(0.5, "Done.", True), stt(0.7, "and", False), vad(1, False),
                 end(20)))
    # final in buffer -> reply 1.5; partial "and" pending: it is cleared by the reply
    assert brief(r) == [(1, "Done.", 1.5)]


def test_R6_turn_dict_keys():
    r = replay(L(*basic_turn(), end(9)))
    assert set(r["turns"][0]) == {"n", "text", "reply_at", "user_end", "first_audio", "latency",
                                  "tools", "tool_time", "interrupted"}


# ---------------- G: turns and agent ----------------

def test_G2_first_audio_and_latency():
    r = replay(L(*basic_turn(), aud(2.112, True), aud(4, False), end(9)))
    tr = r["turns"][0]
    assert R(tr["first_audio"]) == 2.112
    assert R(tr["latency"]) == 0.912
    assert R(tr["user_end"]) == 1.2


def test_G2_no_audio_latency_none():
    r = replay(L(*basic_turn(), end(9)))
    assert r["turns"][0]["first_audio"] is None and r["turns"][0]["latency"] is None


def test_G2_audio_before_reply_not_counted():
    r = replay(L(*basic_turn(), aud(1.5, True), aud(2.5, False), aud(3.0, True), end(9)))
    assert R(r["turns"][0]["first_audio"]) == 3.0


def test_B3_short_transcripts_during_playback_make_no_turn():
    r = replay(L(aud(0, True), vad(0.1, True), vad(0.2, False), stt(0.3, "ok"), stt(0.4, "Hi."),
                 end(9)))
    # ok ignored (B3), "Hi." has one content word -> ignored too; nothing in buffer
    assert r["turns"] == []


def test_G2_audio_at_reply_time_counts():
    r = replay(L(*basic_turn(), aud(1.7, True), end(9)))
    assert R(r["turns"][0]["first_audio"]) == 1.7
    assert R(r["turns"][0]["latency"]) == 0.5


def test_G2_only_latest_turn_gets_audio():
    r = replay(L(*basic_turn(), stt(2, "More."), end(2.6), ))
    assert len(r["turns"]) == 2
    r = replay(L(*basic_turn(), stt(2, "More."), aud(3, True), end(9)))
    assert r["turns"][0]["first_audio"] is None
    assert R(r["turns"][1]["first_audio"]) == 3


def test_G2_late_final_latency_from_vad_off():
    r = replay(L(vad(0, True), vad(1, False), stt(3, "Late."), aud(3.5, True), end(9)))
    assert R(r["turns"][0]["latency"]) == 2.5


def test_G2_repeated_audio_true_ignored():
    r = replay(L(*basic_turn(), aud(2, True), aud(2.5, True), end(9)))
    assert R(r["turns"][0]["first_audio"]) == 2


def test_G3_tools_sum():
    r = replay(L(*basic_turn(), tool(1.8, "lookup", "start"), tool(2.0, "lookup", "end"),
                 tool(2.0, "weather", "start"), tool(2.05, "weather", "end"), aud(2.3, True), end(9)))
    tr = r["turns"][0]
    assert tr["tools"] == ["lookup", "weather"]
    assert R(tr["tool_time"]) == 0.25
    assert r["errors"] == []


def test_G3_parallel_tools_both_counted():
    r = replay(L(*basic_turn(), tool(1.8, "a", "start"), tool(1.9, "b", "start"),
                 tool(2.0, "a", "end"), tool(2.4, "b", "end"), aud(3, True), end(9)))
    assert R(r["turns"][0]["tool_time"]) == 0.7
    assert r["turns"][0]["tools"] == ["a", "b"]


def test_G3_same_tool_twice():
    r = replay(L(*basic_turn(), tool(1.8, "a", "start"), tool(1.9, "a", "end"),
                 tool(2.0, "a", "start"), tool(2.1, "a", "end"), aud(3, True), end(9)))
    assert r["turns"][0]["tools"] == ["a", "a"]
    assert R(r["turns"][0]["tool_time"]) == 0.2


def test_G3_stray_tool_before_any_turn():
    r = replay(L(tool(0.5, "a", "start"), end(1)))
    assert r["errors"] == [(1, "stray_tool")]


def test_G3_stray_tool_after_first_audio():
    r = replay(L(*basic_turn(), aud(2, True), tool(2.5, "a", "start"), end(9)))
    assert r["errors"] == [(5, "stray_tool")]
    assert r["turns"][0]["tools"] == []


def test_G3_bad_tool_double_start():
    r = replay(L(*basic_turn(), tool(1.8, "a", "start"), tool(1.9, "a", "start"),
                 tool(2.0, "a", "end"), aud(3, True), end(9)))
    assert r["errors"] == [(5, "bad_tool")]
    assert R(r["turns"][0]["tool_time"]) == 0.2
    assert r["turns"][0]["tools"] == ["a"]


def test_G3_bad_tool_end_not_open():
    r = replay(L(*basic_turn(), tool(1.8, "a", "end"), end(9)))
    assert r["errors"] == [(4, "bad_tool")]


def test_G3_tool_error_line_still_moves_time_and_fires():
    # stray tool at t=1.7 is an accepted event: the reply timer due 1.7 fires before it,
    # so it is not stray after all -> it belongs to turn 1
    r = replay(L(*basic_turn(), tool(1.7, "a", "start"), tool(1.8, "a", "end"), aud(2, True), end(9)))
    assert r["errors"] == []
    assert R(r["turns"][0]["tool_time"]) == 0.1


def test_G3_bad_tool_moves_time():
    r = replay(L(*basic_turn(), tool(1.8, "a", "end")))
    assert brief(r) == [(1, "What time is it?", 1.7)]


def test_G3_tools_dropped_on_new_turn():
    r = replay(L(*basic_turn(), tool(1.8, "a", "start"), stt(2.0, "Also."), tool(2.1, "a", "end"),
                 aud(3, True), end(9)))
    # turn 2 created at 2.0 (late final); "a" was open in turn 1 -> dropped; end is bad_tool
    assert r["errors"] == [(6, "bad_tool")]
    assert r["turns"][0]["tool_time"] == 0.0
    assert r["turns"][1]["tool_time"] == 0.0


def test_G4_open_tool_closed_at_first_audio():
    r = replay(L(*basic_turn(), tool(1.8, "a", "start"), aud(2.3, True), tool(2.5, "a", "end"), end(9)))
    assert R(r["turns"][0]["tool_time"]) == 0.5
    assert r["errors"] == [(6, "stray_tool")]


def test_G4_open_tool_at_end_adds_nothing():
    r = replay(L(*basic_turn(), tool(1.8, "a", "start"), end(9)))
    assert r["turns"][0]["tool_time"] == 0.0
    assert r["turns"][0]["tools"] == ["a"]


def test_G1_turn_numbers():
    lines = []
    for k in range(3):
        lines += basic_turn(k * 10.0, f"Q{k}?")
    r = replay(L(*lines, end(40)))
    assert [tr["n"] for tr in r["turns"]] == [1, 2, 3]
    assert [R(tr["reply_at"]) for tr in r["turns"]] == [1.7, 11.7, 21.7]


def test_G1_user_end_for_r2():
    r = replay(L(*basic_turn(), end(9)))
    assert R(r["turns"][0]["user_end"]) == 1.2


# ---------------- B: barge-in ----------------

def test_B1_interrupt_after_interrupt_min():
    r = replay(L(*basic_turn(), aud(2, True), vad(3, True), end(3.3)))
    assert ints(r) == [(3.3, 1)]
    assert r["turns"][0]["interrupted"] is True


def test_B1_vad_off_cancels():
    r = replay(L(*basic_turn(), aud(2, True), vad(3, True), vad(3.2, False), end(9)))
    assert r["interrupts"] == []
    assert r["turns"][0]["interrupted"] is False


def test_B1_playback_stop_cancels():
    r = replay(L(*basic_turn(), aud(2, True), vad(3, True), aud(3.1, False), end(9)))
    assert r["interrupts"] == []


def test_B1_not_yet_due_at_last_event():
    r = replay(L(*basic_turn(), aud(2, True), vad(3, True), vad(3.29, True)))
    assert r["interrupts"] == []


def test_B1_custom_interrupt_min():
    r = replay(L(*basic_turn(), aud(2, True), vad(3, True), end(9)), interrupt_min=1.0)
    assert ints(r) == [(4.0, 1)]


def test_B1_playback_starting_while_vad_on():
    r = replay(L(vad(0, True), aud(1.0, True), end(9)))
    assert ints(r) == [(1.3, None)]


def test_B2_two_content_words_interrupt_now():
    r = replay(L(*basic_turn(), aud(2, True), stt(2.5, "wait stop", False), end(9)))
    assert ints(r) == [(2.5, 1)]


def test_B2_transcript_then_handled_normally():
    r = replay(L(*basic_turn(), aud(2, True), stt(2.5, "No, cancel that."), end(9)))
    # interrupt at 2.5; VAD is off (vad_off 1.2) -> R4 fires reply at 2.5
    assert ints(r) == [(2.5, 1)]
    assert brief(r)[1] == (2, "No, cancel that.", 2.5)


def test_G5_new_turn_after_bargein_not_interrupted():
    r = replay(L(*basic_turn(), aud(2, True), stt(2.5, "No, cancel that."), aud(3, False), aud(3.2, True), end(9)))
    assert R(r["turns"][1]["first_audio"]) == 3.2
    assert r["turns"][1]["interrupted"] is False


def test_B2_timer_interrupt_first_if_earlier():
    r = replay(L(*basic_turn(), aud(2, True), vad(2.1, True), stt(2.6, "wait stop", False), end(9)))
    assert ints(r) == [(2.4, 1)]


def test_B3_short_transcript_ignored():
    r = replay(L(vad(0, True), stt(0.5, "Book it."), vad(0.6, False), aud(1.0, True),
                 stt(1.1, "okay sure"), stt(1.2, "thanks", False), end(9)))
    assert brief(r) == [(1, "Book it.", 1.1)] or brief(r) == [(1, "Book it.", 1.1)]
    assert len(r["turns"]) == 1
    assert r["interrupts"] == []


def test_B3_ignored_partial_does_not_replace_pending():
    r = replay(L(vad(0, True), stt(0.5, "um so", False), aud(0.6, True), stt(0.7, "yeah", False),
                 aud(0.8, False), vad(1, False), end(9)))
    # B1: vad on since 0, playback 0.6 -> interrupt due 0.9 but playback stopped 0.8: none
    assert r["interrupts"] == []
    assert brief(r) == [(1, "um so", 4.0)]


def test_B4_one_interrupt_per_playback():
    r = replay(L(*basic_turn(), aud(2, True), stt(2.5, "wait stop", False), stt(2.6, "hold on now", False),
                 vad(2.7, True), end(9)))
    assert ints(r) == [(2.5, 1)]


def test_B4_after_interrupt_short_transcripts_count():
    r = replay(L(*basic_turn(), aud(2, True), stt(2.5, "wait stop", False), stt(2.6, "ok"), end(9)))
    # after interrupt "ok" is a normal final; vad off since 1.2 -> slow due 2.4 <= 2.6 -> fires at 2.6
    assert brief(r)[1] == (2, "ok", 2.6)


def test_B4_new_playback_can_interrupt_again():
    r = replay(L(*basic_turn(), aud(2, True), stt(2.5, "wait stop", False), aud(3, False), aud(4, True),
                 vad(5, True), end(9)))
    assert ints(r) == [(2.5, 1), (5.3, None)]


def test_B0_repeated_audio_true_does_not_reset():
    r = replay(L(*basic_turn(), aud(2, True), stt(2.5, "wait stop", False), aud(2.7, True),
                 stt(2.8, "go away now", False), end(9)))
    assert len(r["interrupts"]) == 1


def test_B6_interrupt_turn_none_for_unrelated_playback():
    r = replay(L(aud(0, True), stt(0.5, "hello there", False), end(1)))
    assert ints(r) == [(0.5, None)]


def test_B6_interrupt_turn_marks_right_turn():
    lines = basic_turn() + [aud(2, True), aud(3, False)] + basic_turn(10.0, "Next?") + [aud(12, True), vad(13, True)]
    r = replay(L(*lines, end(20)))
    assert ints(r) == [(13.3, 2)]
    assert [tr["interrupted"] for tr in r["turns"]] == [False, True]


def test_B6_later_playback_in_same_turn_not_that_turn():
    r = replay(L(*basic_turn(), aud(2, True), aud(3, False), aud(4, True), vad(5, True), end(9)))
    assert ints(r) == [(5.3, None)]
    assert r["turns"][0]["interrupted"] is False


def test_R5_vad_on_cancels_reply_then_interrupt():
    # VAD on during playback at 1.0 (playback started 0.5): interrupt due 1.3.
    # Before that, nothing in buffer. Also a reply can't be due while VAD on. So equal-time
    # ordering shows up across the events list: interrupt fired by timer at 2.0 vs reply fired at 2.0.
    lines = L(vad(0, True), stt(0.2, "Hi."), vad(1.5, False), aud(1.6, True), vad(1.7, True), end(9))
    r = replay(lines, min_silence=0.5, interrupt_min=0.3)
    # reply due 2.0 cancelled by vad on at 1.7; interrupt due 2.0 fires
    assert ints(r) == [(2.0, None)]
    assert r["turns"] == []


# ---------------- E / O ----------------

def test_E1_end_fires_due_timers():
    r = replay(L(*basic_turn(), end(1.69)))
    assert r["turns"] == [] and r["end"] == 1.69
    r = replay(L(*basic_turn(), end(1.7)))
    assert len(r["turns"]) == 1


def test_E1_end_none_without_end():
    assert replay([])["end"] is None


def test_O1_result_keys_and_empty():
    r = replay([])
    assert r == {"turns": [], "interrupts": [], "errors": [], "end": None}


def test_O1_interrupt_dict_keys():
    r = replay(L(aud(0, True), stt(0.5, "hello there", False)))
    assert r["interrupts"] == [{"at": 0.5, "turn": None}]


SAMPLE = L(*basic_turn(), tool(1.8, "clock", "start"), tool(2.05, "clock", "end"),
           aud(2.112, True), vad(3.0, True), stt(3.1, "thanks"), vad(3.2, False), "{oops",
           aud(4.0, False), stt(5.0, "ok", True), end(6.5))


def test_O2_full_report():
    r = replay(SAMPLE)
    expected = (
        "TURN REPORT\n"
        "turns: 2  interrupts: 0  errors: 1\n"
        " #  reply_at  latency  tools  int  text\n"
        " 1     1.700    0.912  0.250  no   What time is it?\n"
        " 2     5.000        -  0.000  no   ok\n"
        "latency p50: 0.912  p90: 0.912  max: 0.912\n"
        "errors:\n"
        "  line 10: bad_json\n"
    )
    assert report(r) == expected


def test_O2_report_ends_with_newline():
    assert report(replay([])).endswith("\n")


def test_O3_counts_line():
    r = replay(L(aud(0, True), stt(0.5, "hello there", False), "x", "y"))
    assert report(r).splitlines()[1] == "turns: 0  interrupts: 1  errors: 2"


def test_O4_interrupted_yes_column():
    r = replay(L(*basic_turn(), aud(2, True), vad(3, True), end(3.3)))
    assert report(r).splitlines()[3] == " 1     1.700    0.800  0.000  yes  What time is it?"


def test_O4_truncation_at_30():
    t30 = "a" * 30
    t31 = "b" * 31
    r = replay(L(stt(0.1, t30 + "."), end(1)))
    row = report(r).splitlines()[3]
    assert row.endswith("no   " + "a" * 27 + "...")
    r = replay(L(stt(0.1, t30[:-1] + "."), end(1)))
    assert report(r).splitlines()[3].endswith("no   " + "a" * 29 + ".")
    r = replay(L(stt(0.1, t31), end(5)))
    assert report(r).splitlines()[3].endswith("b" * 27 + "...")


def test_O4_wide_numbers():
    r = replay(L(vad(100, True), stt(1000, "Hi."), vad(1234.5, False), aud(1300, True), end(2000)))
    row = report(r).splitlines()[3]
    assert row == " 1  1235.000   65.500  0.000  no   Hi."


def test_O4_two_digit_turn_numbers():
    lines = []
    for k in range(10):
        lines += [stt(k * 2.0 + 0.1, "Q.")]
    r = replay(L(*lines, end(30)))
    rows = report(r).splitlines()[3:13]
    assert rows[9].startswith("10    ")


def test_O5_percentiles_nearest_rank():
    lines = []
    lats = [0.5, 0.1, 0.9, 0.3, 0.7]
    for k, lat in enumerate(lats):
        base = k * 10.0
        lines += [vad(base, True), stt(base + 0.5, "Q?"), vad(base + 1, False), aud(base + 1 + lat, True),
                  aud(base + 5, False)]
    r = replay(L(*lines, end(60)), min_silence=0.05)
    assert report(r).splitlines()[-2] == "latency p50: 0.500  p90: 0.900  max: 0.900"


def test_O5_p90_with_ten():
    lines = []
    for k in range(10):
        base = k * 10.0
        lines += [vad(base, True), stt(base + 0.5, "Q?"), vad(base + 1, False),
                  aud(base + 1 + 0.1 * (k + 1), True), aud(base + 5, False)]
    r = replay(L(*lines, end(200)), min_silence=0.05)
    assert report(r).splitlines()[-2] == "latency p50: 0.500  p90: 0.900  max: 1.000"


def test_O5_skips_none_latencies():
    r = replay(L(*basic_turn(), aud(2.2, True), aud(3, False), stt(4, "Two."), end(9)))
    assert report(r).splitlines()[-2] == "latency p50: 1.000  p90: 1.000  max: 1.000"


def test_O5_no_latencies():
    r = replay(L(*basic_turn(), end(9)))
    assert "latency p50: -  p90: -  max: -\n" in report(r)


def test_O6_errors_none():
    assert report(replay([])).splitlines()[-1] == "errors: none"


def test_O6_multiple_errors_in_order():
    r = replay(["x", json.dumps(end(1)), json.dumps(vad(2, True))])
    assert report(r).splitlines()[-3:] == ["errors:", "  line 1: bad_json", "  line 3: after_end"]


def test_O7_no_turns_report():
    assert report(replay([])) == (
        "TURN REPORT\n"
        "turns: 0  interrupts: 0  errors: 0\n"
        " #  reply_at  latency  tools  int  text\n"
        "latency p50: -  p90: -  max: -\n"
        "errors: none\n"
    )


def test_O4_report_from_given_dict():
    res = {"turns": [{"n": 3, "text": "hi", "reply_at": 2.0, "user_end": 1.0, "first_audio": None,
                      "latency": None, "tools": [], "tool_time": 1.5, "interrupted": True}],
           "interrupts": [], "errors": [(7, "bad_t")], "end": None}
    assert report(res).splitlines()[3] == " 3     2.000        -  1.500  yes  hi"


def test_R4_late_partial_fires_at_due_time():
    r = replay(L(vad(0, True), vad(1, False), stt(5.0, "um so", False), end(9)))
    assert brief(r) == [(1, "um so", 4.0)]


def test_C1_config_after_tool_error_line_rejected():
    r = replay(L(tool(0, "a", "start"), cfg(0, min_silence=2.0)))
    assert r["errors"] == [(1, "stray_tool"), (2, "bad_config")]


def test_C1_config_after_end_is_after_end():
    r = replay(L(end(0), cfg(1, min_silence=2.0)))
    assert r["errors"] == [(2, "after_end")]


def test_C1_config_infinite_value():
    r = replay(['{"t": 0, "type": "config", "max_wait": 1e999}'])
    assert r["errors"] == [(1, "bad_config")]


def test_P2_duplicate_keys_last_wins():
    r = replay(['{"t": 0, "type": "vad", "type": "end"}'])
    assert r["errors"] == [] and r["end"] == 0
