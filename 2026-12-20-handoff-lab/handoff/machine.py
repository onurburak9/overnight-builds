"""Warm transfer state machine for a voice agent, with a pluggable agent policy.

Three parties, as in LiveKit's agent-assisted transfer: the caller (caller room), the agent, and a
human reached on a consult leg (a second room, dialed over SIP). The caller room and the consult room
run as two separate sessions, so an event on one side does not reach the other unless the agent
passes it on. The environment (caller, phone network, human, worker host) sends events in any order;
after each event the agent policy reacts. Time is coarse: some events take seconds, which is how
caller silence on hold is measured.

Everything is frozen plain data so the checker can hash and enumerate states.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, replace, asdict

RING_TICK_S = 5          # one "tick" event while ringing
RINGING_TIMEOUT_S = 30   # LiveKit's warm transfer example uses 30 s
BRIEF_S = 15             # seconds to speak a brief to the human
CONFIRM_S = 4            # seconds for a live-human check ("say yes to take a transfer")
RESTART_GAP_S = 10       # seconds a crashed worker leaves the caller before anything happens
MAX_SILENCE_S = 3        # invariant I2
MAX_DIALS = 3            # a looping naive agent gives up after this many dials of one target

# Time model for the decision and the bridge (Review 2, M5). Off by default so the headline numbers
# keep their meaning; scripts/timed_check.py turns it on. With it on, the human's decision takes
# DECISION_TICK_S steps, the move takes BRIDGE_S, and an agent with decision_timeout gives up on a
# silent leg after DECISION_TIMEOUT_S. Without that guard the agent waits up to DECISION_CAP_S
# (after which only a decision, a drop or the caller hanging up can end the wait).
TIMED = False
DECISION_TICK_S = 5
DECISION_TIMEOUT_S = 20
DECISION_CAP_S = 60
BRIDGE_S = 2
# Invariant I7 (review 3 H2), time model only: after a human answers, the caller never waits more
# than MAX_DECISION_WAIT_S for that leg's accept or decline. A real silent leg never ends by itself,
# so an agent with no accept window waits forever; the model stands for "forever" with
# DECISION_CAP_S, which is above this limit.
MAX_DECISION_WAIT_S = 45


@contextmanager
def model(*, timed: bool = True, timeout_s: int | None = None):
    """Review 3 L1 (partial): switch the time model on for a block and always restore it, so an
    exception can't leave TIMED or DECISION_TIMEOUT_S changed for the rest of the process. The
    globals stay (a full Model object passed through step/simulate is the cleaner fix); this is
    still not safe across threads or pytest-xdist workers sharing one process."""
    global TIMED, DECISION_TIMEOUT_S
    old = (TIMED, DECISION_TIMEOUT_S)
    TIMED = timed
    if timeout_s is not None:
        DECISION_TIMEOUT_S = timeout_s
    try:
        yield
    finally:
        TIMED, DECISION_TIMEOUT_S = old


@dataclass(frozen=True)
class Policy:
    """Each flag is one hardening step. All False is a quick, naive integration."""
    name: str = "custom"
    hold_audio_until_bridge: bool = False   # keep hold audio on while the agent briefs the human
    confirm_live_human: bool = False        # confirm a live human before speaking any caller detail
    tell_human_caller_left: bool = False    # say "the caller hung up" before closing the consult leg
    no_redial_same_target: bool = False     # never redial a target that failed or declined
    check_caller_before_bridge: bool = False  # caller still there before move_participant
    check_human_before_bridge: bool = False   # human still there when the bridge completes
    cleanup_on_caller_hangup: bool = False  # caller hangup reaches the consult side: hang up the leg
    close_room_on_failure: bool = False     # close the consult room when a dial fails
    journal_on_restart: bool = False        # persist transfer state; reconcile after a worker restart
    fallback_next_step: bool = False        # on any failure, offer a callback, never just end
    second_queue: bool = False              # one try at a second queue after the first fails
    retry_no_answer_once: bool = False      # one redial after no answer or busy (never after a decline)
    hold_audio_outside_worker: bool = False  # hold audio served by something that outlives the worker
    answer_caller_on_hold: bool = False     # keep listening on hold; answer "hello?" with a short line
    accept_by_keypress: bool = False        # the human accepts by pressing 1, which a recording or menu
                                            # can't do; a spoken "yes" is not enough
    details_after_accept: bool = False      # before accept, say only "a transfer about billing, say yes to
                                            # take it"; give the caller's details once the human accepts
    decision_timeout: bool = False          # give up on a leg that hasn't accepted or declined after
                                            # DECISION_TIMEOUT_S (only matters with the time model on)

    def flags(self) -> dict:
        d = asdict(self)
        d.pop("name")
        return d

    def with_flags(self, name: str, **kw) -> "Policy":
        return replace(self, name=name, **kw)


FLAG_NAMES = tuple(Policy().flags())
NAIVE = Policy(name="naive")
HARDENED = Policy(name="hardened", **{k: True for k in FLAG_NAMES if k != "retry_no_answer_once"})
# What LiveKit's WarmTransferTask gives by default, as its docs describe it: hold audio in the caller
# room, a separate consult room, the human told if the caller hangs up, the caller resumed on a
# failed transfer. Not described: a live-human gate before the brief, crash recovery, a check that the
# human is still there when the move lands, retries or a second queue.
WTT_DEFAULTS = Policy(name="WarmTransferTask defaults", hold_audio_until_bridge=True,
                      tell_human_caller_left=True, no_redial_same_target=True,
                      cleanup_on_caller_hangup=True, close_room_on_failure=True,
                      fallback_next_step=True)
HARDENED_RETRY = Policy(name="hardened + one retry", **{k: True for k in FLAG_NAMES})


@dataclass(frozen=True)
class State:
    phase: str = "ringing"    # ringing, briefing, awaiting_decision, bridging, done
    caller_on: bool = True
    target: int = 0           # 0 = first human, 1 = second queue
    leg: str = "none"         # none, ringing, human, machine
    hold_audio: bool = True
    rooms_open: int = 0
    ring_s: int = 0
    silence_s: int = 0
    max_silence_s: int = 0
    dials: tuple = (0, 0)
    refused: tuple = (False, False)   # target declined, or its line went to a machine
    redialed_refused: bool = False    # I5 breach: dialed a target that had refused
    leak: bool = False                 # caller detail spoken to a machine / voicemail
    human_knows: bool = False          # the human on the leg has heard the brief
    human_told_left: bool = False
    human_left_untold: bool = False    # I6 breach
    restarted: bool = False
    caller_pings: int = 0              # times the caller said "hello?" on hold
    caller_unanswered: bool = False    # the caller asked "hello?" and nobody answered
    decision_s: int = 0                # seconds the current leg has been deciding (time model)
    max_decision_s: int = 0            # longest such wait in this call (I7)
    outcome: str = ""                  # bridged, callback, ticket, dead_end, stuck
    bridged_to_nobody: bool = False
    bridged_to_absent_caller: bool = False
    terminal: bool = False


ENV_EVENTS = (
    "caller_hangup", "caller_speaks", "answer_human", "answer_machine", "busy", "reject",
    "unavailable", "tick", "answer_ivr", "ivr_ends", "human_accept", "human_decline", "human_drop", "bridge_complete",
    "agent_restart", "decision_tick",
)

EVENT_SECONDS = {"tick": RING_TICK_S, "decision_tick": DECISION_TICK_S}


def enabled_events(s: State) -> list[str]:
    if s.terminal:
        return []
    ev = []
    if s.caller_on:
        ev.append("caller_hangup")
        # Review 3 L2: with time in the model the caller may say "hello?" once more for each 10 s
        # spent waiting on the current leg (the call-wide count is capped at 1 + 3 = 4); without
        # time, once per call. Repeats don't raise the sim's hangup rate further.
        if (s.caller_pings < (1 + min(s.decision_s, 30) // 10 if TIMED else 1)
                and s.phase != "bridging"):
            ev.append("caller_speaks")
    if s.leg == "ringing":
        ev += ["answer_human", "answer_machine", "answer_ivr", "busy", "reject", "unavailable", "tick"]
    if s.leg in ("ivr", "ivr_yes"):
        ev.append("ivr_ends")      # the menu or recording times out and hangs up
        if s.leg == "ivr" and s.phase == "awaiting_decision":
            ev.append("human_accept")   # the menu's own prompt or a "yes" in a greeting matches
    if s.leg == "human":
        ev.append("human_drop")
        if s.phase == "awaiting_decision":
            ev += ["human_accept", "human_decline"]
    if s.phase == "bridging":
        ev.append("bridge_complete")
    if (TIMED and s.phase == "awaiting_decision" and s.leg in ("human", "ivr", "ivr_yes")
            and s.decision_s < DECISION_CAP_S):
        ev.append("decision_tick")
    if not s.restarted:
        ev.append("agent_restart")
    return ev


# ---------------------------------------------------------------- helpers

def _pass_time(s: State, secs: int) -> State:
    if not secs:
        return s
    if s.caller_on and not s.hold_audio:
        sil = s.silence_s + secs
        return replace(s, silence_s=sil, max_silence_s=max(s.max_silence_s, sil))
    return replace(s, silence_s=0)


def _finish(s: State, outcome: str) -> State:
    return replace(s, outcome=outcome, terminal=True, phase="done")


def _dial(s: State, target: int) -> State:
    d = list(s.dials)
    d[target] += 1
    if s.refused[target]:
        s = replace(s, redialed_refused=True)
    return replace(s, target=target, leg="ringing", ring_s=0, rooms_open=s.rooms_open + 1,
                   phase="ringing", dials=tuple(d), human_knows=False, decision_s=0)


def start(p: Policy) -> State:
    """The caller asked for a human. The agent puts them on hold and dials the first target."""
    return _dial(State(), 0)


def _drop_leg(s: State, p: Policy, *, close_room: bool, by_agent: bool = True) -> State:
    """The agent hangs up the consult leg (or it ended). Tell a briefed human if the caller left."""
    if by_agent and s.leg == "human" and s.human_knows and not s.caller_on and not s.human_told_left:
        if p.tell_human_caller_left:
            s = replace(s, human_told_left=True)
        else:
            s = replace(s, human_left_untold=True)
    rooms = s.rooms_open - 1 if close_room and s.rooms_open else s.rooms_open
    return replace(s, leg="none", rooms_open=rooms, human_knows=False)


def _end_caller_gone(s: State, p: Policy) -> State:
    s = replace(s, hold_audio=False)
    return _finish(s, "ticket" if p.fallback_next_step else "dead_end")


def _after_failure(s: State, p: Policy, *, refused: bool = False, by_agent: bool = True) -> State:
    """The current target did not work out: no answer, busy, reject, decline, machine or drop.
    refused=True when the target said no or the line is a machine: never redial those."""
    if refused:
        s = replace(s, refused=tuple(True if i == s.target else x for i, x in enumerate(s.refused)))
    s = _drop_leg(s, p, close_room=p.close_room_on_failure, by_agent=by_agent)
    if not s.caller_on:
        return _end_caller_gone(s, p)
    if (p.retry_no_answer_once and not s.refused[s.target] and s.dials[s.target] < 2):
        return _dial(s, s.target)
    if p.second_queue and s.target == 0 and s.dials[1] == 0:
        return _dial(s, 1)
    if not p.no_redial_same_target and s.dials[s.target] < MAX_DIALS:
        return _dial(s, s.target)     # "let me try them again"
    s = replace(s, hold_audio=False)  # the agent comes back on the line
    return _finish(s, "callback" if p.fallback_next_step else "dead_end")


# ---------------------------------------------------------------- the step function

def step(s: State, event: str, p: Policy) -> State:
    """Apply one environment event, then the agent's reaction. Returns the new state."""
    if s.terminal:
        raise ValueError("terminal state")
    if event not in enabled_events(s):
        raise ValueError(f"{event} not enabled in {s.phase}")
    s = _pass_time(s, EVENT_SECONDS.get(event, 0))

    if event == "agent_restart":
        s = replace(s, restarted=True)
        # A new worker takes RESTART_GAP_S to pick the job up either way. Hold audio published by
        # the dead worker stops, unless it is served from outside the worker.
        if not p.hold_audio_outside_worker:
            s = replace(s, hold_audio=False)
        s = _pass_time(s, RESTART_GAP_S)
        if p.journal_on_restart:
            if s.phase == "bridging":
                # move_participant is already in flight and can't be recalled: the new worker reads
                # the journal and waits for the move to land, then reconciles as usual.
                return s
            # The new worker reads the journal, hangs up the consult leg (telling a briefed human
            # if the caller already left), closes its room and takes the caller back (or files a
            # ticket if they already left).
            if s.leg != "none":
                s = _drop_leg(s, p, close_room=False)
            s = replace(s, leg="none", rooms_open=0, hold_audio=False)
            if s.caller_on:
                return _finish(s, "callback" if p.fallback_next_step else "dead_end")
            return _finish(s, "ticket" if p.fallback_next_step else "dead_end")
        # No journal: the worker forgets the transfer. The consult leg and its room are orphaned;
        # the caller waits until they give up.
        s = replace(s, hold_audio=False)
        s = _pass_time(s, RESTART_GAP_S)
        return _finish(s, "stuck")

    if event == "caller_hangup":
        s = replace(s, caller_on=False, hold_audio=False)
        if s.phase == "bridging":
            # move_participant is in flight and can't be recalled: the human will land in the
            # caller's room whatever the agent does. What happens next is decided when it lands.
            return s
        if p.cleanup_on_caller_hangup:
            s = _drop_leg(s, p, close_room=True)
            return _end_caller_gone(s, p)
        if s.leg == "none":
            return _end_caller_gone(s, p)
        # Naive: the caller room closes but the consult session goes on by itself.
        return s

    if event == "caller_speaks":
        # "hello?" on hold. WarmTransferTask disables the caller's input during the transfer, so
        # nobody hears it unless the agent keeps listening.
        return replace(s, caller_pings=s.caller_pings + 1,
                       caller_unanswered=not p.answer_caller_on_hold)

    if event == "decision_tick":
        s = replace(s, decision_s=s.decision_s + DECISION_TICK_S,
                    max_decision_s=max(s.max_decision_s, s.decision_s + DECISION_TICK_S))
        if p.decision_timeout and s.decision_s >= DECISION_TIMEOUT_S:
            # The accept window ran out. One rule for every leg (review 3 L3): a leg that said
            # "yes" but never pressed 1 counts as a refusal (most likely a machine, never redial);
            # a leg that said nothing is not a refusal, so a retry is allowed.
            return _after_failure(s, p, refused=(s.leg == "ivr_yes"))
        return s

    if event == "tick":
        s = replace(s, ring_s=s.ring_s + RING_TICK_S)
        if s.ring_s >= RINGING_TIMEOUT_S:
            return _after_failure(s, p)
        return s

    if event in ("reject", "unavailable"):
        return _after_failure(s, p, refused=True)
    if event == "busy":
        return _after_failure(s, p)

    if event == "answer_ivr":
        # An IVR menu or an unconfirmed pickup that the live-human check takes for a person (it says
        # "yes" or plays a greeting). The agent can't tell it from a human, so it briefs and waits.
        s = replace(s, leg="ivr")
        if not p.hold_audio_until_bridge:
            s = replace(s, hold_audio=False)
        if p.confirm_live_human:
            s = _pass_time(s, CONFIRM_S)
        s = _pass_time(replace(s, phase="briefing"), BRIEF_S)
        if not p.details_after_accept:
            s = replace(s, leak=True)
        return replace(s, phase="awaiting_decision")

    if event == "ivr_ends":
        return _after_failure(s, p, refused=True, by_agent=False)

    if event in ("answer_human", "answer_machine"):
        who = "human" if event == "answer_human" else "machine"
        s = replace(s, leg=who)
        if not p.hold_audio_until_bridge:
            # The agent's one audio track moves to the consult leg; the caller hears nothing.
            s = replace(s, hold_audio=False)
        if p.confirm_live_human:
            s = _pass_time(s, CONFIRM_S)
            if who == "machine":
                return _after_failure(s, p, refused=True)   # hang up without saying anything about the caller
        s = _pass_time(replace(s, phase="briefing"), BRIEF_S)
        if who == "machine":
            # The brief went into voicemail; nobody will ever decide.
            return _after_failure(replace(s, leak=not p.details_after_accept), p, refused=True)
        return replace(s, phase="awaiting_decision", human_knows=True)

    if event == "human_decline":
        return _after_failure(s, p, refused=True)

    if event == "human_drop":
        if s.phase == "bridging":
            return replace(s, leg="gone_mid_bridge")   # learned only when the move lands
        return _after_failure(s, p, by_agent=False)

    if event == "human_accept" and s.leg == "ivr":
        if p.accept_by_keypress:
            # A spoken "yes" is not enough: the agent waits for the keypress, which never comes.
            # Time model: the leg stays open until the accept window runs out (decision_tick, the
            # same expiry path as a silent human) or the menu hangs up. Untimed: the window's
            # expiry is instant, with the same refusal rule (said yes, no key = refusal).
            if TIMED:
                return replace(s, leg="ivr_yes")
            return _after_failure(s, p, refused=True)
        # The agent takes the menu's "yes" for an accept: details now go to the machine, and the
        # caller is moved into a room with a recording.
        s = replace(s, leak=True)
        if not s.caller_on and p.check_caller_before_bridge:
            s = _drop_leg(s, p, close_room=True)
            return _end_caller_gone(s, p)
        return replace(s, phase="bridging", leg="ivr_bridging")

    if event == "human_accept":
        if not s.caller_on:
            if p.check_caller_before_bridge:
                s = _drop_leg(s, p, close_room=True)
                return _end_caller_gone(s, p)
            # connect_to_caller after the caller left
            s = replace(s, bridged_to_absent_caller=True, leg="none",
                        rooms_open=s.rooms_open - 1)
            return _finish(s, "bridged")
        return replace(s, phase="bridging")   # move_participant issued

    if event == "bridge_complete":
        # The move landed. Reconcile: who is actually in the caller's room now?
        human_there = s.leg == "human"
        if TIMED:
            s = _pass_time(s, BRIDGE_S)
        s = replace(s, rooms_open=s.rooms_open - 1)
        if not s.caller_on and not human_there:
            return _finish(replace(s, hold_audio=False, leg="none"),
                           "ticket" if p.fallback_next_step else "dead_end")
        if not s.caller_on:
            if p.check_caller_before_bridge:
                # The human is alone in the caller's room: tell them, file a ticket.
                s = replace(s, human_told_left=True, leg="none")
                return _finish(s, "ticket" if p.fallback_next_step else "dead_end")
            return _finish(replace(s, bridged_to_absent_caller=True, leg="none"), "bridged")
        if not human_there:
            if p.check_human_before_bridge:
                # The caller is alone: the agent comes back and moves on (next target or callback).
                return _after_failure(replace(s, leg="none", phase="ringing"), p, by_agent=False)
            return _finish(replace(s, bridged_to_nobody=True, hold_audio=False, leg="none"), "bridged")
        return _finish(replace(s, hold_audio=False, leg="none"), "bridged")

    raise ValueError(event)
