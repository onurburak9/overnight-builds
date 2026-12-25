import sys
from dataclasses import replace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from handoff.check import check, replay, violations  # noqa: E402
from handoff.machine import (FLAG_NAMES, HARDENED, HARDENED_RETRY, NAIVE, RINGING_TIMEOUT_S, RING_TICK_S,  # noqa: E402
                             enabled_events, start, step)


def run(p, events):
    return replay(p, events)[-1]


def test_start_dials_first_target():
    s = start(NAIVE)
    assert s.leg == "ringing" and s.dials == (1, 0) and s.rooms_open == 1 and s.hold_audio


def test_disabled_event_rejected():
    with pytest.raises(ValueError):
        step(start(NAIVE), "human_accept", NAIVE)


def test_happy_path_hardened_is_clean():
    s = run(HARDENED, ["answer_human", "human_accept", "bridge_complete"])
    assert s.outcome == "bridged" and violations(s) == []


def test_happy_path_naive_has_dead_air():
    s = run(NAIVE, ["answer_human", "human_accept", "bridge_complete"])
    assert s.outcome == "bridged" and "I2" in violations(s)


def test_naive_briefs_voicemail():
    s = replay(NAIVE, ["answer_machine"])[-1]
    assert s.leak and "I4" in violations(s)


def test_hardened_hangs_up_on_voicemail_without_detail():
    s = run(HARDENED, ["answer_machine"])
    assert not s.leak
    assert s.target == 1  # moved on to the second queue


def test_ringing_timeout_moves_on():
    n = RINGING_TIMEOUT_S // RING_TICK_S
    s = run(HARDENED, ["tick"] * n)
    assert s.target == 1 and s.leg == "ringing"


def test_hardened_both_targets_fail_gives_callback():
    s = run(HARDENED, ["busy", "reject"])
    assert s.outcome == "callback" and violations(s) == []


def test_naive_redials_after_decline():
    s = run(NAIVE, ["answer_human", "human_decline"])
    assert s.dials == (2, 0) and "I5" in violations(s)


def test_caller_hangup_during_consult_tells_human():
    s = run(HARDENED, ["answer_human", "caller_hangup"])
    assert s.human_told_left and s.outcome == "ticket" and violations(s) == []


def test_naive_connects_to_absent_caller():
    s = run(NAIVE, ["caller_hangup", "answer_human", "human_accept"])
    assert s.bridged_to_absent_caller and "I1" in violations(s) and "I6" not in violations(s)


def test_human_drops_mid_bridge():
    naive = run(NAIVE, ["answer_human", "human_accept", "human_drop", "bridge_complete"])
    assert naive.bridged_to_nobody and "I1" in violations(naive)
    hard = run(HARDENED, ["answer_human", "human_accept", "human_drop", "bridge_complete"])
    assert not hard.terminal and hard.target == 1


def test_caller_hangup_mid_bridge():
    s = run(HARDENED, ["answer_human", "human_accept", "caller_hangup"])
    assert not s.terminal                      # the move is in flight and can't be recalled
    s = step(s, "bridge_complete", HARDENED)
    assert s.outcome == "ticket" and s.human_told_left and violations(s) == []


def test_both_leave_during_move():
    s = run(HARDENED, ["answer_human", "human_accept", "caller_hangup", "human_drop", "bridge_complete"])
    assert s.outcome == "ticket" and violations(s) == []


def test_wtt_defaults_bridges_human_into_empty_room():
    from handoff.machine import WTT_DEFAULTS
    s = run(WTT_DEFAULTS, ["answer_human", "human_accept", "caller_hangup", "bridge_complete"])
    assert s.bridged_to_absent_caller and "I1" in violations(s)


def test_restart_without_journal_is_stuck():
    s = run(NAIVE, ["agent_restart"])
    assert s.outcome == "stuck" and {"I1", "I2", "I3"} <= set(violations(s))


def test_restart_with_journal_recovers():
    s = run(HARDENED, ["answer_human", "agent_restart"])
    assert s.outcome == "callback" and violations(s) == []


def test_caller_speaks_once_then_disabled():
    s = run(HARDENED, ["caller_speaks"])
    assert "caller_speaks" not in enabled_events(s)


def test_hardened_exhaustive_clean():
    r = check(HARDENED, depth=40)
    assert r.clean and r.terminals == r.paths and r.paths > 10_000


def test_naive_breaks_every_invariant():
    r = check(NAIVE, depth=40)
    assert set(r.violating_paths) == {"I1", "I2", "I3", "I4", "I5", "I6"}
    for inv, trace in r.first_trace.items():
        assert inv in violations(replay(NAIVE, trace)[-1])


@pytest.mark.parametrize("flag", [f for f in FLAG_NAMES
                                  if f not in ("second_queue", "check_caller_before_bridge", "retry_no_answer_once",
                                               "cleanup_on_caller_hangup", "answer_caller_on_hold",
                                                   "confirm_live_human", "details_after_accept",
                                                   "decision_timeout")])
def test_each_core_flag_is_needed(flag):
    r = check(replace(HARDENED, **{flag: False}), depth=40)
    assert r.violating_paths, flag


def test_caller_left_needs_one_of_two_defenses():
    p = replace(HARDENED, check_caller_before_bridge=False, cleanup_on_caller_hangup=False)
    r = check(p, depth=40)
    assert "I1" in r.violating_paths   # the human is moved into an empty room


def test_no_truncation_at_bound():
    assert check(NAIVE, depth=40).truncated == 0


def test_hardened_with_retry_is_clean():
    r = check(HARDENED_RETRY, depth=40)
    assert r.clean


def test_retry_never_redials_a_decline():
    s = run(HARDENED_RETRY, ["answer_human", "human_decline"])
    assert s.target == 1 and s.dials == (1, 1)


def test_retry_redials_after_no_answer():
    s = run(HARDENED_RETRY, ["busy"])
    assert s.target == 0 and s.dials == (2, 0)
    s = run(HARDENED_RETRY, ["busy", "busy"])
    assert s.target == 1


def test_restart_with_journal_still_has_dead_air_unless_audio_outside_worker():
    p = replace(HARDENED, hold_audio_outside_worker=False)
    s = run(p, ["agent_restart"])
    assert "I2" in violations(s) and "I1" not in violations(s) and "I3" not in violations(s)


def test_human_hanging_up_is_not_an_untold_human():
    s = run(NAIVE, ["answer_human", "caller_hangup", "human_drop"])
    assert "I6" not in violations(s)


def test_wtt_defaults_matches_docs():
    from handoff.machine import WTT_DEFAULTS
    s = run(WTT_DEFAULTS, ["answer_human", "caller_hangup"])
    assert s.human_told_left and s.outcome == "ticket"
    s = run(WTT_DEFAULTS, ["answer_machine"])
    assert s.leak                       # no live-human gate before the brief
    s = run(WTT_DEFAULTS, ["busy"])
    assert s.outcome == "callback"      # caller resumed / offered a next step


def test_shortest_traces_are_shortest_and_replay():
    from handoff.check import shortest_traces
    st = shortest_traces(NAIVE)
    assert st["I4"] == ("answer_machine",) and st["I1"] == ("agent_restart",)
    for inv, t in st.items():
        assert inv in violations(replay(NAIVE, t)[-1])


def test_unanswered_hello_on_hold():
    from handoff.machine import WTT_DEFAULTS
    assert run(WTT_DEFAULTS, ["caller_speaks"]).caller_unanswered
    assert not run(HARDENED, ["caller_speaks"]).caller_unanswered


def test_gate_alone_misses_an_ivr_details_after_accept_fixes_it():
    # The live-human check passes an IVR: with only the check, caller details reach the machine.
    s = run(replace(HARDENED, details_after_accept=False), ["answer_ivr"])
    assert "I4" in violations(s)
    s = run(HARDENED, ["answer_ivr", "ivr_ends"])
    assert violations(s) == [] and not s.leak and s.leg == "ringing" and s.target == 1   # second queue next


def test_leak_pair_either_one_covers_plain_voicemail_only_details_after_accept_covers_ivr():
    no_gate = check(replace(HARDENED, confirm_live_human=False), depth=40)
    assert not no_gate.violating_paths
    no_late = check(replace(HARDENED, details_after_accept=False), depth=40)
    assert set(no_late.violating_paths) == {"I4"}
    both_off = check(replace(HARDENED, confirm_live_human=False, details_after_accept=False), depth=40)
    assert "I4" in both_off.violating_paths


def test_journaled_restart_mid_move_waits_for_the_move():
    # Review 2 H3: the move can't be recalled, so the new worker waits for it to land.
    s = run(HARDENED, ["answer_human", "human_accept", "caller_hangup", "agent_restart", "bridge_complete"])
    assert s.outcome == "ticket" and s.human_told_left and violations(s) == []


def test_journaled_restart_tells_a_briefed_human_the_caller_left():
    s = run(HARDENED, ["answer_human", "caller_hangup"])
    assert s.terminal   # cleanup ends it at once; the restart path is covered by the checker
    p = replace(HARDENED, cleanup_on_caller_hangup=False, tell_human_caller_left=False)
    s = run(p, ["answer_human", "caller_hangup", "agent_restart"])
    assert "I6" in violations(s)


def test_an_ivr_that_says_yes_needs_a_keypress_accept():
    # Review 2 H1: a spoken accept lets a menu "accept" and get the details.
    p = replace(HARDENED, accept_by_keypress=False)
    s = run(p, ["answer_ivr", "human_accept"])
    assert "I4" in violations(s)
    s = run(HARDENED, ["answer_ivr", "human_accept"])
    assert violations(s) == [] and not s.leak


def test_rooms_never_go_negative():
    # Review 2 low: the old max(0, ...) clamps could hide a double close.
    from handoff.machine import WTT_DEFAULTS, enabled_events, start, step
    for p in (NAIVE, WTT_DEFAULTS, HARDENED, HARDENED_RETRY):
        seen, stack = set(), [start(p)]
        while stack:
            s = stack.pop()
            if s in seen:
                continue
            seen.add(s)
            assert s.rooms_open >= 0, (p.name, s)
            stack.extend(step(s, e, p) for e in enabled_events(s))
