"""Hidden suite for call_flow (full spec specs/call_flow.md). Builders never see this file."""
import json

import pytest

from call_flow import run_call, summary


def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]


def ev(t, type, **kw):
    d = {"t": t, "type": type}
    d.update(kw)
    return d


def run(*evs, **kw):
    return run_call(L(*evs), **kw)


CON = ev(0, "connect")
HUM = ev(0.5, "amd", result="human")      # greet_verify 0.5-2.5, no-input deadline 7.5
PIN = ev(3.0, "user", text="1 2 3 4")      # menu 3.0-5.0, no-input deadline 10.0
MENU = [CON, HUM, PIN]


def says(r):
    return [a["prompt"] for a in r["actions"] if a["do"] == "say"]


def acts(r):
    return [(a["t"], a["do"], a.get("prompt") or a.get("to")) for a in r["actions"]]


# ---------------------------------------------------------------- A: API
def test_A1_keys():
    r = run(CON, HUM)
    assert set(r) == {"outcome", "ended_at", "hung_up_by", "amd", "verified", "transferred_to",
                      "steps", "actions", "interrupts", "retries", "errors"}


def test_A1_empty_log():
    r = run_call([])
    assert r["outcome"] == "no_answer" and r["ended_at"] is None and r["hung_up_by"] is None
    assert r["actions"] == [] and r["errors"] == [] and r["steps"] == []


def test_A1_defaults_types():
    r = run(CON)
    assert r["verified"] is False and r["retries"] == 0 and r["amd"] is None
    assert r["interrupts"] == [] and r["transferred_to"] is None


@pytest.mark.parametrize("lines", [
    ["{", "[]", "null", "1", '"x"', "{}", '{"t": "a"}'],
    ['{"t": 1e999, "type": "connect"}', '{"t": NaN, "type": "connect"}'],
    ["[" * 5000 + "]" * 5000],
    ['{"t": 0, "type": "connect"}', '{"t": 1, "type": "user", "text": null}',
     '{"t": 2, "type": "dtmf", "digit": 5}', '{"t": 3, "type": "amd"}'],
    ['{"t": 0, "type": "connect"}', '{"t": 0.1, "type": "user", "text": "\\u0000\\ud83d"}'],
    ['{"t": 100000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000, "type": "connect"}'],
])
def test_A3_never_raises(lines):
    r = run_call(lines)
    assert isinstance(r, dict) and "outcome" in r


def test_A3_never_raises_big_session():
    lines = L(CON, HUM, *[ev(1 + i * 0.3, "dtmf", digit=d) for i, d in enumerate("*#0123456789" * 3)])
    assert isinstance(run_call(lines), dict)


# ---------------------------------------------------------------- L: log lines
def test_L1_blank_and_comments_skipped():
    r = run_call(["", "   ", "# note", "  # indented", json.dumps(CON), json.dumps(HUM)])
    assert r["errors"] == [] and r["steps"] == ["detect", "verify"]


def test_L1_line_numbers_count_skipped_lines():
    r = run_call(["# c", "", json.dumps(CON), "oops"])
    assert r["errors"] == [(4, "bad_json")]


def test_L2_errors_are_tuples():
    r = run_call(["oops"])
    assert r["errors"] == [(1, "bad_json")] and isinstance(r["errors"][0], tuple)


@pytest.mark.parametrize("line", ["{", "[1, 2]", "null", "3", '"connect"'])
def test_L2_bad_json(line):
    assert run_call([line])["errors"] == [(1, "bad_json")]


@pytest.mark.parametrize("line", [
    '{"type": "connect"}', '{"t": "1", "type": "connect"}', '{"t": true, "type": "connect"}',
    '{"t": -0.5, "type": "connect"}', '{"t": NaN, "type": "connect"}', '{"t": Infinity, "type": "connect"}',
    '{"t": null, "type": "connect"}'])
def test_L2_bad_t(line):
    assert run_call([line])["errors"] == [(1, "bad_t")]


def test_L2_bad_t_huge_int():
    assert run_call(['{"t": ' + "9" * 400 + ', "type": "connect"}'])["errors"] == [(1, "bad_t")]


@pytest.mark.parametrize("line", ['{"t": 0}', '{"t": 0, "type": "dial"}', '{"t": 0, "type": 3}',
                                  '{"t": 0, "type": "Connect"}'])
def test_L2_bad_type(line):
    assert run_call([line])["errors"] == [(1, "bad_type")]


def test_L2_bad_t_before_bad_type():
    assert run_call(['{"t": "x", "type": "nope"}'])["errors"] == [(1, "bad_t")]


@pytest.mark.parametrize("e", [
    ev(1, "amd"), ev(1, "amd", result="robot"), ev(1, "user"), ev(1, "user", text=5),
    ev(1, "user", text="hi", conf=1.5), ev(1, "user", text="hi", conf=-0.1), ev(1, "user", text="hi", conf="high"),
    ev(1, "user", text="hi", conf=True), ev(1, "dtmf"), ev(1, "dtmf", digit="12"), ev(1, "dtmf", digit="A"),
    ev(1, "dtmf", digit=1), ev(1, "transfer"), ev(1, "transfer", status="ringing")])
def test_L2_bad_field(e):
    r = run(CON, e)
    assert r["errors"] == [(2, "bad_field")]


def test_L2_conf_bounds_ok():
    r = run(CON, ev(0.2, "user", text="hi", conf=0), ev(0.3, "user", text="hi", conf=1))
    assert r["errors"] == []


def test_L2_out_of_order():
    r = run(CON, ev(1, "amd", result="human"), ev(0.5, "beep"))
    assert r["errors"] == [(3, "out_of_order")]
    assert r["amd"] == "human" and r["steps"] == ["detect", "verify"]


def test_L2_equal_times_fine():
    r = run(CON, ev(0, "amd", result="human"))
    assert r["errors"] == [] and r["amd"] == "human"


def test_L2_rejected_event_does_not_move_clock():
    # line 2 is rejected (bad_field) and must not count as the last time
    r = run(CON, ev(5, "amd", result="x"), ev(1, "amd", result="human"))
    assert r["errors"] == [(2, "bad_field")] and r["amd"] == "human"


def test_L2_out_of_order_uses_last_accepted_time():
    r = run(CON, ev(2, "amd", result="human"), ev(1, "dtmf", digit="1"), ev(1.5, "dtmf", digit="1"))
    assert r["errors"] == [(3, "out_of_order"), (4, "out_of_order")]


def test_L2_after_end_beats_bad_json():
    r = run_call(L(CON, ev(1, "end")) + ["{oops"])
    assert r["errors"] == [(3, "after_end")]


def test_L2_after_hangup_any_line():
    r = run_call(L(CON, ev(1, "hangup"), ev(2, "amd", result="human")) + ["oops", "", "# x"])
    assert r["errors"] == [(3, "after_end"), (4, "after_end")]


def test_L3_extra_fields_ignored():
    r = run(ev(0, "connect", foo=1), ev(0.5, "amd", result="human", score=0.9))
    assert r["errors"] == [] and r["amd"] == "human"


def test_L3_conf_defaults_to_one():
    r = run(CON, HUM, ev(3, "user", text="1234"), min_conf=0.99)
    assert r["verified"] is True


# ---------------------------------------------------------------- K: clock and timers
def test_K3_timer_fires_before_later_event():
    # no-input fires at 7.5 (retry_verify 7.5-9.5); the PIN at 8.0 barges in on it
    r = run(CON, HUM, ev(8, "user", text="1234"))
    assert acts(r)[:3] == [(0.5, "say", "greet_verify"), (7.5, "say", "retry_verify"), (8, "say", "menu")]
    assert r["interrupts"] == [{"t": 8, "prompt": "retry_verify"}]
    assert r["retries"] == 1


def test_K3_event_at_deadline_wins():
    r = run(CON, HUM, ev(7.5, "user", text="1234"))
    assert says(r) == ["greet_verify", "menu"] and r["retries"] == 0


def test_K3_chain_of_timers():
    # amd timeout 3.0 -> greet 3.0-5.0 -> no-input 10.0 retry -> 17.0 retry -> 24.0 escalate
    r = run(CON, ev(30, "end"))
    assert acts(r) == [(3.0, "say", "greet_verify"), (10.0, "say", "retry_verify"), (17.0, "say", "retry_verify"),
                       (24.0, "say", "transfer_notice"), (26.0, "transfer", "front_desk")]
    assert r["retries"] == 3 and r["amd"] == "unknown" and r["outcome"] == "incomplete"


def test_K4_end_fires_timer_at_exact_time():
    r = run(CON, HUM, ev(7.5, "end"))
    assert says(r) == ["greet_verify", "retry_verify"] and r["retries"] == 1


def test_K4_end_does_not_fire_later_timer():
    r = run(CON, HUM, ev(7.4, "end"))
    assert says(r) == ["greet_verify"] and r["retries"] == 0


def test_K4_no_end_no_timer():
    r = run(CON, HUM)
    assert says(r) == ["greet_verify"] and r["outcome"] == "incomplete"


def test_K5_rounding():
    r = run(CON, ev(0.1, "amd", result="human"), ev(0.2, "user", text="1234"), prompt_len=0.7)
    assert r["actions"][0]["t"] == 0.1
    r2 = run(*MENU, ev(3.1, "user", text="billing"), ev(3.3, "hangup"), prompt_len=0.7)
    assert r2["actions"][-1] == {"t": 3.8, "do": "transfer", "to": "billing"}


# ---------------------------------------------------------------- B: before connect
def test_B1_hangup_before_connect():
    r = run(ev(4, "hangup"))
    assert (r["outcome"], r["ended_at"], r["hung_up_by"]) == ("no_answer", 4, "caller")


def test_B1_end_before_connect():
    r = run(ev(4, "end"))
    assert (r["outcome"], r["ended_at"], r["hung_up_by"]) == ("no_answer", None, None)


def test_B1_events_before_connect():
    r = run(ev(0, "amd", result="human"), ev(0.1, "user", text="hi"), ev(0.2, "transfer", status="busy"),
            ev(0.3, "connect"))
    assert r["errors"] == [(1, "before_connect"), (2, "before_connect"), (3, "before_connect")]
    assert r["steps"] == ["detect"] and r["amd"] is None


def test_B1_before_connect_still_ordered():
    r = run(ev(5, "beep"), ev(1, "connect"))
    assert r["errors"] == [(1, "before_connect"), (2, "out_of_order")]
    assert r["outcome"] == "no_answer"


def test_B2_dup_connect():
    r = run(CON, ev(0.2, "connect"), HUM)
    assert r["errors"] == [(2, "dup_connect")] and r["steps"] == ["detect", "verify"]


def test_B2_dup_connect_does_not_reset_amd_timer():
    r = run(CON, ev(2, "connect"), ev(4, "end"))
    assert r["actions"][0] == {"t": 3.0, "do": "say", "prompt": "greet_verify"}


# ---------------------------------------------------------------- D: detection
def test_D1_connect_enters_detect():
    r = run(CON)
    assert r["steps"] == ["detect"] and r["actions"] == []


def test_D2_human():
    r = run(CON, HUM)
    assert r["amd"] == "human" and r["actions"] == [{"t": 0.5, "do": "say", "prompt": "greet_verify"}]
    assert r["steps"] == ["detect", "verify"]


def test_D2_unknown():
    r = run(CON, ev(1, "amd", result="unknown"))
    assert r["amd"] == "unknown" and acts(r) == [(1, "say", "greet_verify")]


def test_D3_machine_waits_for_beep():
    r = run(CON, ev(1, "amd", result="machine"))
    assert r["amd"] == "machine" and r["steps"] == ["detect", "vm"] and r["actions"] == []


def test_D4_amd_timeout():
    r = run(CON, ev(3.5, "end"))
    assert r["amd"] == "unknown" and acts(r) == [(3.0, "say", "greet_verify")]


def test_D4_amd_timeout_setting():
    r = run(ev(1, "connect"), ev(10, "end"), amd_timeout=1.5)
    assert acts(r)[0] == (2.5, "say", "greet_verify")


def test_D5_beep_in_detect_leaves_message_now():
    r = run(CON, ev(1.2, "beep"))
    assert r["amd"] == "machine" and acts(r) == [(1.2, "say", "voicemail"), (13.2, "hangup", None)]
    assert r["outcome"] == "voicemail_left"


def test_D6_early_speech_is_human():
    r = run(CON, ev(0.8, "user", text="hello?"))
    assert r["amd"] == "human" and acts(r) == [(0.8, "say", "greet_verify")]
    assert r["retries"] == 0 and r["interrupts"] == []


def test_D6_early_digits_not_used():
    r = run(CON, ev(0.8, "user", text="1234"))
    assert r["verified"] is False and says(r) == ["greet_verify"]


def test_D6_filler_counts_as_human():
    r = run(CON, ev(0.8, "user", text="uh"))
    assert r["amd"] == "human"


def test_D6_dtmf_is_human():
    r = run(CON, ev(0.8, "dtmf", digit="5"))
    assert r["amd"] == "human" and acts(r) == [(0.8, "say", "greet_verify")]


def test_D6_low_conf_ignored_in_detect():
    r = run(CON, ev(0.8, "user", text="hello", conf=0.3), ev(3.5, "end"))
    assert r["amd"] == "unknown" and acts(r) == [(3.0, "say", "greet_verify")]


def test_D6_speech_cancels_amd_timer():
    r = run(CON, ev(0.8, "user", text="hello"), ev(3.5, "end"))
    assert says(r) == ["greet_verify"] and r["amd"] == "human"


def test_D7_late_amd_ignored():
    r = run(CON, HUM, ev(1, "amd", result="machine"))
    assert r["amd"] == "human" and r["errors"] == [] and r["steps"] == ["detect", "verify"]


# ---------------------------------------------------------------- V: voicemail
def test_V1_skip_voicemail():
    r = run(CON, ev(1, "amd", result="machine"), leave_voicemail=False)
    assert acts(r) == [(1, "hangup", None)]
    assert (r["outcome"], r["ended_at"], r["hung_up_by"]) == ("voicemail_skipped", 1, "agent")


def test_V1_skip_voicemail_on_beep_in_detect():
    r = run(CON, ev(1, "beep"), leave_voicemail=False)
    assert r["outcome"] == "voicemail_skipped" and r["amd"] == "machine" and acts(r) == [(1, "hangup", None)]


def test_V2_message_after_beep():
    r = run(CON, ev(1, "amd", result="machine"), ev(2.5, "beep"))
    assert acts(r) == [(2.5, "say", "voicemail"), (14.5, "hangup", None)]
    assert (r["outcome"], r["ended_at"], r["hung_up_by"]) == ("voicemail_left", 14.5, "agent")


def test_V2_vm_len_setting():
    r = run(CON, ev(1, "amd", result="machine"), ev(2, "beep"), vm_len=4)
    assert r["ended_at"] == 6


def test_V2_over_from_message_start():
    r = run(CON, ev(1, "amd", result="machine"), ev(2, "beep"), ev(3, "hangup"))
    assert r["errors"] == [(4, "after_end")] and r["outcome"] == "voicemail_left" and r["hung_up_by"] == "agent"


def test_V3_beep_timeout():
    r = run(CON, ev(1, "amd", result="machine"), ev(20, "end"))
    assert acts(r) == [(6.0, "say", "voicemail"), (18.0, "hangup", None)]
    assert r["outcome"] == "voicemail_left"


def test_V3_beep_timeout_setting():
    r = run(CON, ev(1, "amd", result="machine"), ev(30, "end"), beep_timeout=2)
    assert acts(r)[0] == (3, "say", "voicemail")


def test_V3_input_ignored_in_vm():
    r = run(CON, ev(1, "amd", result="machine"), ev(2, "user", text="hello agent"), ev(2.2, "dtmf", digit="0"),
            ev(3, "beep"))
    assert r["errors"] == [] and acts(r)[0] == (3, "say", "voicemail") and r["interrupts"] == []


def test_V3_hangup_in_vm():
    r = run(CON, ev(1, "amd", result="machine"), ev(2, "hangup"))
    assert (r["outcome"], r["ended_at"], r["hung_up_by"]) == ("voicemail_skipped", 2, "caller")
    assert r["actions"] == []


def test_V4_late_beep():
    r = run(CON, ev(1, "amd", result="unknown"), ev(2, "beep"))
    assert r["amd"] == "machine" and acts(r) == [(1, "say", "greet_verify"), (2, "say", "voicemail"), (14, "hangup", None)]
    assert r["interrupts"] == [] and r["outcome"] == "voicemail_left"


def test_V4_late_beep_after_amd_timeout():
    r = run(CON, ev(4, "beep"))
    assert r["outcome"] == "voicemail_left" and acts(r)[1] == (4, "say", "voicemail")


def test_V4_late_beep_skip():
    r = run(CON, ev(1, "amd", result="unknown"), ev(2, "beep"), leave_voicemail=False)
    assert r["outcome"] == "voicemail_skipped" and acts(r)[-1] == (2, "hangup", None)


def test_V4_no_late_beep_for_human():
    r = run(CON, HUM, ev(2, "beep"))
    assert r["outcome"] == "incomplete" and r["amd"] == "human" and says(r) == ["greet_verify"]


def test_V4_no_late_beep_after_input():
    r = run(CON, ev(1, "amd", result="unknown"), ev(3.5, "user", text="what"), ev(4, "beep"))
    assert r["outcome"] == "incomplete" and says(r) == ["greet_verify", "retry_verify"]


def test_V4_ignored_filler_does_not_block_late_beep():
    r = run(CON, ev(1, "amd", result="unknown"), ev(1.5, "user", text="uh"), ev(2, "beep"))
    assert r["outcome"] == "voicemail_left"


def test_V4_beep_in_menu_ignored():
    r = run(*MENU, ev(4, "beep"))
    assert r["outcome"] == "incomplete" and r["steps"][-1] == "menu" and r["errors"] == []


# ---------------------------------------------------------------- S: speech and barge-in
def test_S2_end_of_prompt_is_not_speaking():
    r = run(CON, HUM, ev(2.5, "user", text="1234"))
    assert r["interrupts"] == []


def test_S3_filler_during_prompt_ignored():
    r = run(CON, HUM, ev(1, "user", text="Uh, okay."), ev(2, "user", text="yeah"))
    assert r["interrupts"] == [] and r["retries"] == 0 and says(r) == ["greet_verify"]


def test_S3_filler_ignored_keeps_timer():
    r = run(CON, HUM, ev(1, "user", text="mhm"), ev(8, "end"))
    assert acts(r)[1] == (7.5, "say", "retry_verify")


def test_S3_low_conf_during_prompt_ignored():
    r = run(CON, HUM, ev(1, "user", text="one two three four", conf=0.4))
    assert r["interrupts"] == [] and r["verified"] is False and says(r) == ["greet_verify"]


def test_S3_empty_text_during_prompt_ignored():
    r = run(CON, HUM, ev(1, "user", text=" ... "))
    assert r["interrupts"] == [] and r["retries"] == 0


def test_S3_min_conf_setting():
    r = run(CON, HUM, ev(1, "user", text="1234", conf=0.7), min_conf=0.8)
    assert r["verified"] is False and r["interrupts"] == []


def test_S4_barge_in_with_pin():
    r = run(CON, HUM, ev(1.5, "user", text="it's 1 2 3 4"))
    assert r["interrupts"] == [{"t": 1.5, "prompt": "greet_verify"}]
    assert acts(r)[-1] == (1.5, "say", "menu") and r["verified"] is True


def test_S4_non_filler_barge_in_miss():
    r = run(CON, HUM, ev(1, "user", text="who is this"))
    assert r["interrupts"] == [{"t": 1, "prompt": "greet_verify"}]
    assert acts(r)[-1] == (1, "say", "retry_verify") and r["retries"] == 1


def test_S4_filler_plus_word_is_not_filler():
    r = run(CON, HUM, ev(1, "user", text="uh wait"))
    assert len(r["interrupts"]) == 1


def test_S4_dtmf_barges_in():
    r = run(CON, HUM, ev(1, "dtmf", digit="1"))
    assert r["interrupts"] == [{"t": 1, "prompt": "greet_verify"}]


def test_S4_barge_in_on_menu():
    r = run(*MENU, ev(4, "user", text="billing please"))
    assert r["interrupts"][-1] == {"t": 4, "prompt": "menu"}


def test_S4_one_interrupt_per_prompt_cut():
    r = run(CON, HUM, ev(1, "dtmf", digit="1"), ev(1.2, "dtmf", digit="2"))
    # the second key comes after the prompt was cut: not speaking any more
    assert len(r["interrupts"]) == 1


def test_S4_no_barge_in_during_transfer_notice():
    r = run(*MENU, ev(4, "user", text="billing"), ev(4.5, "user", text="agent please"), ev(4.7, "dtmf", digit="0"))
    assert r["interrupts"] == [{"t": 4, "prompt": "menu"}] and r["steps"][-1] == "transfer"
    assert acts(r)[-1] == (6, "transfer", "billing")


def test_S5_filler_outside_speech_is_miss():
    r = run(CON, HUM, ev(3, "user", text="ok"))
    assert r["retries"] == 1 and says(r) == ["greet_verify", "retry_verify"] and r["interrupts"] == []


def test_S5_low_conf_outside_speech_is_miss():
    r = run(CON, HUM, ev(3, "user", text="1234", conf=0.2))
    assert r["retries"] == 1 and r["verified"] is False and says(r)[-1] == "retry_verify"


# ---------------------------------------------------------------- N: no-input and retries
def test_N1_no_input_after_prompt_end():
    r = run(CON, HUM, ev(7.4, "end"))
    assert r["retries"] == 0
    r = run(CON, HUM, ev(7.6, "end"))
    assert r["retries"] == 1 and acts(r)[-1] == (7.5, "say", "retry_verify")


def test_N1_no_input_setting():
    r = run(CON, HUM, ev(5, "end"), no_input=2)
    assert acts(r)[-1] == (4.5, "say", "retry_verify")


def test_N1_prompt_len_setting():
    r = run(CON, HUM, ev(20, "end"), prompt_len=4)
    assert acts(r)[1] == (9.5, "say", "retry_verify")


def test_N2_escalate_after_max_retries():
    r = run(CON, HUM, ev(3, "user", text="what"), ev(6, "user", text="huh"), ev(9, "user", text="no idea"))
    assert says(r) == ["greet_verify", "retry_verify", "retry_verify", "transfer_notice"]
    assert acts(r)[-1] == (11, "transfer", "front_desk") and r["retries"] == 3
    assert r["steps"] == ["detect", "verify", "transfer"]


def test_N2_max_retries_zero():
    r = run(CON, HUM, ev(3, "user", text="what"), max_retries=0)
    assert says(r) == ["greet_verify", "transfer_notice"] and r["retries"] == 1


def test_N2_menu_escalation():
    r = run(*MENU, ev(6, "user", text="pizza"), ev(9, "dtmf", digit="9"), ev(12, "user", text="weather"))
    assert says(r)[-3:] == ["retry_menu", "retry_menu", "transfer_notice"]
    assert acts(r)[-1] == (14, "transfer", "front_desk") and r["retries"] == 3


def test_N2_mixed_misses_count():
    # silence (10.0), then no match, then low conf -> escalate
    r = run(*MENU, ev(13, "user", text="pizza"), ev(16, "user", text="billing", conf=0.1))
    assert says(r)[-3:] == ["retry_menu", "retry_menu", "transfer_notice"] and r["retries"] == 3


def test_N3_miss_count_resets_on_step_change():
    r = run(CON, HUM, ev(3, "user", text="what"), ev(6, "user", text="huh"), ev(9, "user", text="1234"),
            ev(12, "user", text="pizza"), ev(15, "user", text="pasta"))
    assert says(r)[-3:] == ["menu", "retry_menu", "retry_menu"] and r["retries"] == 4
    assert r["steps"][-1] == "menu"


def test_N3_wrong_pin_resets_miss_count():
    r = run(CON, HUM, ev(3, "user", text="what"), ev(6, "user", text="huh"), ev(9, "user", text="1111"),
            ev(12, "user", text="what"), ev(15, "user", text="huh"))
    assert says(r) == ["greet_verify", "retry_verify", "retry_verify", "retry_verify", "retry_verify", "retry_verify"]
    assert r["steps"][-1] == "verify" and r["retries"] == 4


def test_N3_retries_total_counts_across_steps():
    r = run(CON, HUM, ev(3, "user", text="what"), ev(6, "user", text="1234"), ev(9, "user", text="pizza"))
    assert r["retries"] == 2


def test_N4_silence_in_anything_else_says_goodbye():
    r = run(*MENU, ev(6, "user", text="what are your hours"), ev(20, "end"))
    # hours 6.0-8.0, no-input at 13.0 -> goodbye, hangup 15.0
    assert acts(r)[-3:] == [(6, "say", "hours"), (13, "say", "goodbye"), (15, "hangup", None)]
    assert r["outcome"] == "completed" and r["retries"] == 0 and r["ended_at"] == 15


def test_N4_no_match_in_anything_else_is_miss():
    r = run(*MENU, ev(6, "user", text="hours"), ev(9, "user", text="pizza"))
    assert says(r)[-1] == "retry_menu" and r["retries"] == 1 and r["steps"][-1] == "anything_else"


# ---------------------------------------------------------------- P: verification
def test_P1_greet():
    r = run(CON, HUM)
    assert r["steps"][-1] == "verify" and says(r) == ["greet_verify"]


@pytest.mark.parametrize("text", ["1234", "1 2 3 4", "one two three four", "One, Two, 3, FOUR", "my pin is 12 34",
                                  "uh 1-2-3-4"])
def test_P2_spoken_pin(text):
    r = run(CON, HUM, ev(3, "user", text=text))
    assert r["verified"] is True and r["steps"][-1] == "menu"


@pytest.mark.parametrize("text", ["123", "12345", "twelve thirty four", "one two three", "1 2 3 4 5"])
def test_P2_not_four_digits_is_miss(text):
    r = run(CON, HUM, ev(3, "user", text=text))
    assert r["verified"] is False and r["retries"] == 1 and says(r)[-1] == "retry_verify"


def test_P2_number_word_boundaries():
    # "someone" and "tone" contain number words but are not number words
    r = run(CON, HUM, ev(3, "user", text="someone tone 1234"))
    assert r["verified"] is True


def test_P2_utterance_clears_dtmf_buffer():
    r = run(CON, HUM, ev(3, "dtmf", digit="1"), ev(3.2, "dtmf", digit="2"), ev(3.5, "user", text="hello"),
            ev(4, "dtmf", digit="3"), ev(4.2, "dtmf", digit="4"))
    assert r["verified"] is False and r["retries"] == 1


def test_P3_dtmf_pin():
    r = run(CON, HUM, *[ev(3 + i * 0.2, "dtmf", digit=d) for i, d in enumerate("1234")])
    assert r["verified"] is True and acts(r)[-1] == (3.6, "say", "menu")


def test_P3_zero_is_a_digit_in_verify():
    r = run(CON, HUM, *[ev(3 + i * 0.2, "dtmf", digit=d) for i, d in enumerate("0042")], pin="0042")
    assert r["verified"] is True and "transfer" not in r["steps"]


def test_P3_inter_digit_timeout():
    # key at 3.0; then nothing: no-input at 8.0 with buffer "1" -> wrong attempt, not a miss
    r = run(CON, HUM, ev(3, "dtmf", digit="1"), ev(9, "end"))
    assert acts(r)[-1] == (8, "say", "retry_verify") and r["retries"] == 0


def test_P3_inter_digit_timer_restarts_each_key():
    r = run(CON, HUM, ev(3, "dtmf", digit="1"), ev(7, "dtmf", digit="2"), ev(11, "dtmf", digit="3"),
            ev(15, "dtmf", digit="4"))
    assert r["verified"] is True


def test_P3_hash_submits_partial():
    r = run(CON, HUM, ev(3, "dtmf", digit="1"), ev(3.2, "dtmf", digit="#"))
    assert acts(r)[-1] == (3.2, "say", "retry_verify") and r["retries"] == 0 and r["verified"] is False


def test_P3_hash_empty_is_wrong_attempt():
    r = run(CON, HUM, ev(3, "dtmf", digit="#"), ev(4, "dtmf", digit="#"), ev(5, "dtmf", digit="#"))
    assert r["outcome"] == "verify_failed" and r["retries"] == 0


def test_P4_correct_pin_setting():
    r = run(CON, HUM, ev(3, "user", text="9876"), pin="9876")
    assert r["verified"] is True


def test_P4_three_wrong_pins():
    r = run(CON, HUM, ev(3, "user", text="1111"), ev(6, "user", text="2222"), ev(9, "user", text="3333"))
    assert says(r) == ["greet_verify", "retry_verify", "retry_verify", "goodbye"]
    assert acts(r)[-1] == (11, "hangup", None)
    assert (r["outcome"], r["ended_at"], r["hung_up_by"], r["verified"]) == ("verify_failed", 11, "agent", False)


def test_P4_wrong_pins_count_across_dtmf_and_speech():
    r = run(CON, HUM, ev(3, "user", text="1111"), *[ev(4 + i * 0.1, "dtmf", digit="9") for i in range(4)],
            ev(6, "dtmf", digit="#"))
    assert r["outcome"] == "verify_failed"


def test_P4_second_try_ok():
    r = run(CON, HUM, ev(3, "user", text="1111"), ev(6, "user", text="1234"))
    assert r["verified"] is True and says(r) == ["greet_verify", "retry_verify", "menu"]


def test_P4_wrong_attempts_not_reset_by_misses():
    r = run(CON, HUM, ev(3, "user", text="1111"), ev(6, "user", text="what"), ev(9, "user", text="2222"),
            ev(12, "user", text="3333"))
    assert r["outcome"] == "verify_failed"


def test_P5_pin_attempts_reset_misses_no_escalation():
    r = run(CON, HUM, ev(3, "user", text="what"), ev(6, "user", text="what"), ev(9, "user", text="5555"),
            ev(12, "user", text="what"))
    assert "transfer" not in r["steps"] and r["retries"] == 3


def test_P6_timeout_partial_counts_as_wrong():
    r = run(CON, HUM, ev(3, "dtmf", digit="1"), ev(8.5, "dtmf", digit="2"), ev(13.5, "dtmf", digit="3"), ev(20, "end"))
    # 8.0: buffer "1" times out -> wrong attempt 1 (retry_verify 8.0-10.0); "2" at 8.5 barges in, timer 13.5;
    # "3" at exactly 13.5 wins the tie -> buffer "23", timer 18.5; end at 20 fires it -> wrong attempt 2
    assert r["outcome"] == "incomplete" and r["retries"] == 0
    assert acts(r) == [(0.5, "say", "greet_verify"), (8, "say", "retry_verify"), (18.5, "say", "retry_verify")]
    assert r["interrupts"] == [{"t": 8.5, "prompt": "retry_verify"}]


def test_P7_star_repeats_prompt():
    r = run(CON, HUM, ev(3, "dtmf", digit="*"))
    assert acts(r)[-1] == (3, "say", "greet_verify") and r["retries"] == 0


def test_P7_star_restarts_timer():
    r = run(CON, HUM, ev(7, "dtmf", digit="*"), ev(13, "end"))
    # repeat 7.0-9.0 -> no-input at 14.0, not yet
    assert says(r) == ["greet_verify", "greet_verify"] and r["retries"] == 0


def test_P7_star_keeps_buffer():
    r = run(CON, HUM, ev(3, "dtmf", digit="1"), ev(3.2, "dtmf", digit="2"), ev(3.4, "dtmf", digit="*"),
            ev(3.6, "dtmf", digit="3"), ev(3.8, "dtmf", digit="4"))
    assert r["verified"] is True


def test_P7_star_repeats_retry_prompt():
    r = run(CON, HUM, ev(3, "user", text="what"), ev(4, "dtmf", digit="*"))
    assert says(r) == ["greet_verify", "retry_verify", "retry_verify"] and r["retries"] == 1


def test_P7_star_in_menu_and_hours():
    r = run(*MENU, ev(6, "dtmf", digit="*"), ev(9, "user", text="hours"), ev(12, "dtmf", digit="*"))
    assert says(r)[-4:] == ["menu", "menu", "hours", "hours"]


def test_P7_star_not_recognized_input():
    r = run(CON, HUM, ev(3, "user", text="what"), ev(6, "user", text="what"), ev(7, "dtmf", digit="*"),
            ev(10, "user", text="what"))
    assert r["steps"][-1] == "transfer"


# ---------------------------------------------------------------- M: menu
@pytest.mark.parametrize("text,queue", [
    ("I want a human", "front_desk"), ("Representative!", "front_desk"), ("operator", "front_desk"),
    ("talk to a person", "front_desk"), ("agent", "front_desk"),
    ("cancel my plan", "retention"), ("please close my account", "retention"), ("I quit", "retention"),
    ("my bill", "billing"), ("Billing.", "billing"), ("a strange charge", "billing"), ("make a payment", "billing"),
    ("invoice", "billing")])
def test_M1_intent_queues(text, queue):
    r = run(*MENU, ev(6, "user", text=text))
    assert acts(r)[-1] == (8, "transfer", queue) and r["steps"][-1] == "transfer"


@pytest.mark.parametrize("text,queue", [
    ("cancel my billing", "retention"), ("a person about my bill", "front_desk"),
    ("cancel and talk to an agent", "front_desk"), ("close my account billing", "retention"),
    ("no I need billing", "billing")])
def test_M1_priority(text, queue):
    r = run(*MENU, ev(6, "user", text=text))
    assert acts(r)[-1] == (8, "transfer", queue)


@pytest.mark.parametrize("text", ["are you open", "what are your hours", "when do you close"])
def test_M1_hours(text):
    r = run(*MENU, ev(6, "user", text=text))
    assert says(r)[-1] == "hours" and r["steps"][-1] == "anything_else"


@pytest.mark.parametrize("text", ["no", "bye", "Goodbye!", "that's all", "nothing thanks"])
def test_M1_done(text):
    r = run(*MENU, ev(6, "user", text=text))
    assert r["outcome"] == "completed" and acts(r)[-2:] == [(6, "say", "goodbye"), (8, "hangup", None)]


def test_M1_yes_in_menu_is_miss():
    r = run(*MENU, ev(6, "user", text="yes"))
    assert says(r)[-1] == "retry_menu" and r["retries"] == 1


@pytest.mark.parametrize("text", ["bills", "agents", "cancelled", "billings", "hourly"])
def test_M2_whole_words_only(text):
    r = run(*MENU, ev(6, "user", text=text))
    assert says(r)[-1] == "retry_menu"


def test_M2_punctuation_splits_words():
    r = run(*MENU, ev(6, "user", text="billing/payment?"))
    assert acts(r)[-1] == (8, "transfer", "billing")


def test_M2_apostrophe_kept():
    r = run(*MENU, ev(6, "user", text="That's ALL, thanks"))
    assert r["outcome"] == "completed"


def test_M2_close_my_account_phrase_needs_whole_phrase():
    r = run(*MENU, ev(6, "user", text="close account"))
    assert says(r)[-1] == "hours"


def test_M3_no_match():
    r = run(*MENU, ev(6, "user", text="pizza"))
    assert says(r)[-1] == "retry_menu" and r["retries"] == 1 and r["steps"][-1] == "menu"


@pytest.mark.parametrize("digit,queue", [("1", "billing"), ("2", "retention"), ("0", "front_desk")])
def test_M4_dtmf_queues(digit, queue):
    r = run(*MENU, ev(6, "dtmf", digit=digit))
    assert acts(r)[-1] == (8, "transfer", queue)


def test_M4_dtmf_hours():
    r = run(*MENU, ev(6, "dtmf", digit="3"))
    assert says(r)[-1] == "hours" and r["steps"][-1] == "anything_else"


@pytest.mark.parametrize("digit", ["4", "9", "#"])
def test_M4_dtmf_other_is_miss(digit):
    r = run(*MENU, ev(6, "dtmf", digit=digit))
    assert says(r)[-1] == "retry_menu" and r["retries"] == 1


def test_M5_transfer_actions():
    r = run(*MENU, ev(6, "user", text="billing"))
    assert acts(r)[-2:] == [(6, "say", "transfer_notice"), (8, "transfer", "billing")]


def test_M6_hours_twice_stays():
    r = run(*MENU, ev(6, "user", text="hours"), ev(9, "user", text="hours again"))
    assert r["steps"] == ["detect", "verify", "menu", "anything_else"] and says(r)[-2:] == ["hours", "hours"]


def test_M6_anything_else_billing():
    r = run(*MENU, ev(6, "user", text="hours"), ev(9, "user", text="billing"))
    assert acts(r)[-1] == (11, "transfer", "billing")


def test_M7_done_from_anything_else():
    r = run(*MENU, ev(6, "user", text="hours"), ev(9, "user", text="no thanks"))
    assert r["outcome"] == "completed" and r["ended_at"] == 11 and r["hung_up_by"] == "agent"


def test_M7_after_goodbye_lines_after_end():
    r = run(*MENU, ev(6, "user", text="bye"), ev(7, "hangup"))
    assert r["errors"] == [(5, "after_end")] and r["hung_up_by"] == "agent" and r["ended_at"] == 8


def test_M8_yes_back_to_menu():
    r = run(*MENU, ev(6, "user", text="hours"), ev(9, "user", text="yes please"))
    assert says(r)[-1] == "menu" and r["steps"][-1] == "menu"
    assert r["steps"] == ["detect", "verify", "menu", "anything_else", "menu"]


def test_M8_yes_with_keyword_uses_keyword():
    r = run(*MENU, ev(6, "user", text="hours"), ev(9, "user", text="yes, billing"))
    assert acts(r)[-1] == (11, "transfer", "billing")


def test_M8_anything_else_hours_barge():
    r = run(*MENU, ev(6, "user", text="hours"), ev(7, "user", text="yes"))
    assert r["interrupts"][-1] == {"t": 7, "prompt": "hours"} and says(r)[-1] == "menu"


# ---------------------------------------------------------------- T: transfer
def test_T1_transfer_timer():
    r = run(*MENU, ev(6, "user", text="billing"), ev(50, "end"))
    # billing transfer at 8.0, timeout 28.0 -> fallback front_desk at 28.0, timeout 48.0 -> failed
    assert acts(r)[-4:] == [(8, "transfer", "billing"), (28, "transfer", "front_desk"),
                            (48, "say", "transfer_failed"), (50, "hangup", None)]
    assert r["outcome"] == "transfer_failed" and r["ended_at"] == 50


def test_T1_transfer_timeout_setting():
    r = run(*MENU, ev(6, "user", text="agent"), ev(30, "end"), transfer_timeout=5)
    assert acts(r)[-2:] == [(13, "say", "transfer_failed"), (15, "hangup", None)]


def test_T2_input_ignored_during_transfer():
    r = run(*MENU, ev(6, "user", text="billing"), ev(9, "user", text="hello?"), ev(10, "dtmf", digit="*"), ev(11, "beep"))
    assert r["errors"] == [] and r["retries"] == 0 and acts(r)[-1] == (8, "transfer", "billing")


def test_T3_stray_transfer_before_any():
    r = run(*MENU, ev(4, "transfer", status="answered"))
    assert r["errors"] == [(4, "stray_transfer")] and r["outcome"] == "incomplete"


def test_T3_stray_during_notice():
    r = run(*MENU, ev(6, "user", text="billing"), ev(7, "transfer", status="answered"), ev(8, "transfer", status="answered"))
    assert r["errors"] == [(5, "stray_transfer")] and r["outcome"] == "transferred" and r["ended_at"] == 8


def test_T3_stray_in_detect():
    r = run(CON, ev(1, "transfer", status="busy"))
    assert r["errors"] == [(2, "stray_transfer")]


def test_T4_answered():
    r = run(*MENU, ev(6, "user", text="cancel"), ev(9, "transfer", status="answered"))
    assert (r["outcome"], r["transferred_to"], r["ended_at"], r["hung_up_by"]) == ("transferred", "retention", 9, None)


def test_T5_fallback_then_answered():
    r = run(*MENU, ev(6, "user", text="billing"), ev(9, "transfer", status="busy"), ev(12, "transfer", status="answered"))
    assert acts(r)[-2:] == [(8, "transfer", "billing"), (9, "transfer", "front_desk")]
    assert r["transferred_to"] == "front_desk" and r["outcome"] == "transferred"


def test_T5_fallback_fails():
    r = run(*MENU, ev(6, "user", text="billing"), ev(9, "transfer", status="no_answer"), ev(12, "transfer", status="failed"))
    assert acts(r)[-2:] == [(12, "say", "transfer_failed"), (14, "hangup", None)]
    assert (r["outcome"], r["transferred_to"], r["hung_up_by"]) == ("transfer_failed", None, "agent")


def test_T5_front_desk_has_no_fallback():
    r = run(*MENU, ev(6, "user", text="agent"), ev(9, "transfer", status="busy"))
    assert acts(r)[-2:] == [(9, "say", "transfer_failed"), (11, "hangup", None)]


def test_T5_fallback_timer():
    r = run(*MENU, ev(6, "user", text="billing"), ev(9, "transfer", status="busy"), ev(40, "end"))
    assert acts(r)[-2:] == [(29, "say", "transfer_failed"), (31, "hangup", None)]


def test_T5_escalation_transfer_fails_without_fallback():
    r = run(CON, HUM, ev(3, "user", text="what"), ev(6, "user", text="what"), ev(9, "user", text="what"),
            ev(12, "transfer", status="failed"))
    assert r["outcome"] == "transfer_failed"


def test_T5_after_failed_lines_after_end():
    r = run(*MENU, ev(6, "user", text="agent"), ev(9, "transfer", status="busy"), ev(10, "hangup"))
    assert r["errors"] == [(6, "after_end")] and r["outcome"] == "transfer_failed"


def test_T5_timer_ends_call_before_later_event():
    r = run(*MENU, ev(6, "user", text="agent"), ev(40, "transfer", status="answered"))
    assert r["outcome"] == "transfer_failed" and r["errors"] == [(5, "after_end")]


# ---------------------------------------------------------------- H: hang-ups and end
def test_H1_goodbye_then_hangup_time():
    r = run(*MENU, ev(6, "user", text="bye"), prompt_len=1.5)
    assert acts(r)[-2:] == [(6, "say", "goodbye"), (7.5, "hangup", None)] and r["ended_at"] == 7.5


@pytest.mark.parametrize("extra", [[], [ev(6, "user", text="hours")], [ev(6, "user", text="billing")]])
def test_H2_abandoned(extra):
    last = 7.5 if extra else 4.0
    r = run(*MENU, *extra, ev(last, "hangup"))
    assert (r["outcome"], r["ended_at"], r["hung_up_by"]) == ("abandoned", last, "caller")


def test_H2_abandoned_in_detect():
    r = run(CON, ev(1, "hangup"))
    assert r["outcome"] == "abandoned" and r["amd"] is None


def test_H2_timer_fires_before_hangup():
    r = run(CON, HUM, ev(9, "hangup"))
    assert says(r) == ["greet_verify", "retry_verify"] and r["outcome"] == "abandoned"


def test_H3_incomplete():
    r = run(*MENU, ev(6, "end"))
    assert (r["outcome"], r["ended_at"], r["hung_up_by"]) == ("incomplete", None, None)


def test_H3_lines_after_end():
    r = run(*MENU, ev(6, "end"), ev(7, "hangup"))
    assert r["errors"] == [(5, "after_end")] and r["outcome"] == "incomplete"


def test_H3_end_inside_transfer():
    r = run(*MENU, ev(6, "user", text="billing"), ev(9, "end"))
    assert r["outcome"] == "incomplete" and r["transferred_to"] is None


def test_H4_over_at_decision():
    # goodbye decided at 6.0, hangup at 8.0: a caller hangup at 7.0 is after_end
    r = run(*MENU, ev(6, "user", text="no"), ev(7, "hangup"))
    assert r["hung_up_by"] == "agent" and r["errors"] == [(5, "after_end")]


# ---------------------------------------------------------------- R: result
def test_R1_steps_full_flow():
    r = run(*MENU, ev(6, "user", text="hours"), ev(9, "user", text="yes"), ev(12, "user", text="billing"))
    assert r["steps"] == ["detect", "verify", "menu", "anything_else", "menu", "transfer"]


def test_R1_actions_order_and_shape():
    r = run(*MENU, ev(6, "user", text="bye"))
    assert r["actions"] == [{"t": 0.5, "do": "say", "prompt": "greet_verify"}, {"t": 3, "do": "say", "prompt": "menu"},
                            {"t": 6, "do": "say", "prompt": "goodbye"}, {"t": 8, "do": "hangup"}]


def test_R1_interrupt_shape():
    r = run(CON, HUM, ev(1, "user", text="1234"))
    assert r["interrupts"] == [{"t": 1, "prompt": "greet_verify"}]


def test_R2_full_happy_path():
    r = run(CON, HUM, ev(1.8, "user", text="one two three four"), ev(2.6, "user", text="uh"),
            ev(3.0, "user", text="what are your hours?"), ev(4.0, "user", text="no, that's all"))
    assert r["outcome"] == "completed" and r["verified"] is True
    assert [i["prompt"] for i in r["interrupts"]] == ["greet_verify", "menu", "hours"]
    assert r["retries"] == 0


# ---------------------------------------------------------------- O: summary
def test_O1_example_layout():
    lines = L(CON, HUM, ev(2.5, "user", text="1234")) + ["oops"] + L(
        ev(3.5, "user", text="my bill"), ev(6, "transfer", status="busy"), ev(9, "transfer", status="answered"))
    r = run_call(lines)
    assert summary(r) == "\n".join([
        "CALL SUMMARY",
        "outcome: transferred -> front_desk",
        "amd: human  verified: yes  retries: 0  interrupts: 1  errors: 1",
        "ended: 9.000  by: -",
        "     t  action    detail",
        " 0.500  say       greet_verify",
        " 2.500  say       menu",
        " 3.500  say       transfer_notice",
        " 5.500  transfer  billing",
        " 6.000  transfer  front_desk",
        "errors:",
        "  line 4: bad_json"])


def test_O1_hangup_line_has_no_trailing_space():
    r = run(*MENU, ev(6, "user", text="bye"))
    s = summary(r)
    assert s.splitlines()[-1] == " 8.000  hangup" and not s.endswith("\n")
    assert all(l == l.rstrip() for l in s.splitlines())


def test_O1_no_errors_section_when_clean():
    r = run(*MENU, ev(6, "user", text="bye"))
    assert "errors:" not in summary(r).splitlines()


def test_O1_header_dashes():
    r = run_call([])
    assert summary(r).splitlines()[:5] == [
        "CALL SUMMARY", "outcome: no_answer",
        "amd: -  verified: no  retries: 0  interrupts: 0  errors: 0",
        "ended: -  by: -", "     t  action    detail"]


def test_O1_caller_hangup_header():
    r = run(*MENU, ev(4, "hangup"))
    assert summary(r).splitlines()[3] == "ended: 4.000  by: caller"


def test_O1_wide_times():
    r = run(*MENU, ev(6, "user", text="billing"), ev(150, "end"))
    lines = summary(r).splitlines()
    assert " 8.000  transfer  billing" in lines and "28.000  transfer  front_desk" in lines


def test_O1_summary_of_voicemail():
    r = run(CON, ev(1, "amd", result="machine"), ev(2, "beep"))
    assert summary(r).splitlines()[1:4] == [
        "outcome: voicemail_left", "amd: machine  verified: no  retries: 0  interrupts: 0  errors: 0",
        "ended: 14.000  by: agent"]
