"""Run the same transfer scenarios against any agent, including a real LiveKit one later.

The checker in check.py proves the *model* policy safe. This module turns the scenarios into a
contract a real agent can be tested against: a scenario is an ordered list of environment events;
the agent under test reports what it observably did; the same invariants are judged on those
observations. The built-in `ModelAgent` wraps machine.step, so the suite runs today with no network.

To plug in a LiveKit agent (sketch, not run tonight: no LiveKit server or SIP trunk here):

    class LiveKitAgent(AgentUnderTest):
        # Start the caller session in a test room with a fake caller participant that publishes
        # scripted audio; point WarmTransferTask's sip_call_to at a fake SIP endpoint you control
        # (or patch create_sip_participant to return a fake participant in a consult room).
        # Map events:
        #   answer_human   -> fake human joins the consult room and says "Hi, this is support."
        #   answer_machine -> fake endpoint plays a voicemail greeting and a beep
        #   answer_ivr     -> fake endpoint plays a menu whose prompt contains "yes"
        #   ivr_ends       -> the menu hangs up by itself
        #   (with accept_by_keypress, human_accept is the fake human sending DTMF 1; a menu
        #    never sends it, so "menu says yes, never presses 1" needs no DTMF at all)
        #   busy / reject / unavailable -> make create_sip_participant raise the matching SIP error
        #   tick           -> advance the clock (or just wait) RING_TICK_S
        #   human_accept   -> fake human calls the connect_to_caller tool
        #   human_decline  -> fake human calls decline_transfer(reason=...)
        #   human_drop / caller_hangup -> disconnect that participant
        #   agent_restart  -> kill the worker process and start a new one
        #   decision_tick  -> (time model only) advance the clock DECISION_TICK_S while the fake
        #                     human stays connected and silent after the brief
        # The accept window (decision_timeout) is not a WarmTransferTask option as far as its docs
        # say: wrap the wait for connect_to_caller / decline_transfer in your own timer (40 s cost
        # at most 2.0 points of bridges across timed_grid in scripts/timed_check.py) and treat expiry like no answer: hang up, one retry.
        # Observe: whether hold audio frames reach the caller (silence gaps), what text the
        # transfer agent spoke before the human was confirmed, how many SIP dials happened, which
        # rooms and participants are left at the end, and the final outcome.

Observations use the same names as machine.State so check.violations() judges both.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from .check import violations
from .machine import Policy, State, enabled_events, start, step


class AgentUnderTest(Protocol):
    def reset(self) -> None: ...
    def send(self, event: str) -> None: ...
    def can_send(self, event: str) -> bool: ...
    def observe(self) -> State: ...


class ModelAgent:
    """The reference implementation: the state machine itself, under a given policy."""

    def __init__(self, policy: Policy):
        self.policy = policy
        self.reset()

    def reset(self) -> None:
        self.state = start(self.policy)

    def can_send(self, event: str) -> bool:
        return event in enabled_events(self.state)

    def send(self, event: str) -> None:
        self.state = step(self.state, event, self.policy)

    def observe(self) -> State:
        return self.state


@dataclass
class Scenario:
    name: str
    events: tuple
    expect_outcome: str   # outcome a hardened agent should reach
    lenient: bool = False  # review 3 L5: skip an event the agent's choices made impossible (the fake
                           # world plays along with any dial) and judge only outcome + invariants


# One per failure branch in plan.md. Expected outcomes are what a hardened agent should reach.
SCENARIOS = [
    Scenario("happy path", ("answer_human", "human_accept", "bridge_complete"), "bridged"),
    Scenario("no answer, both queues", ("tick",) * 12, "callback"),
    Scenario("busy then reject", ("busy", "reject"), "callback"),
    Scenario("queue closed", ("unavailable", "unavailable"), "callback"),
    Scenario("voicemail on the human's line", ("answer_machine", "answer_machine"), "callback"),
    Scenario("human declines after the brief", ("answer_human", "human_decline", "busy"), "callback"),
    Scenario("caller hangs up while ringing", ("caller_hangup",), "ticket"),
    Scenario("caller hangs up during the brief", ("answer_human", "caller_hangup"), "ticket"),
    Scenario("caller hangs up mid-bridge", ("answer_human", "human_accept", "caller_hangup", "bridge_complete"), "ticket"),
    Scenario("human drops before the bridge",
             ("answer_human", "human_accept", "human_drop", "bridge_complete", "busy"), "callback"),
    Scenario("both leave while the move is in flight",
             ("answer_human", "human_accept", "caller_hangup", "human_drop", "bridge_complete"), "ticket"),
    Scenario("human drops while deciding", ("answer_human", "human_drop", "reject"), "callback"),
    Scenario("caller says hello on hold",
             ("caller_speaks", "answer_human", "human_accept", "bridge_complete"), "bridged"),
    Scenario("worker restarts while ringing", ("agent_restart",), "callback"),
    Scenario("worker restarts during the brief wait", ("answer_human", "agent_restart"), "callback"),
    Scenario("both hang up at once", ("answer_human", "caller_hangup", "human_drop"), "ticket"),
    Scenario("connect after the caller left",
             ("answer_human", "human_accept", "caller_hangup", "bridge_complete"), "ticket"),
    Scenario("busy, retry the same human, then bridged",
             ("busy", "answer_human", "human_accept", "bridge_complete"), "bridged"),
    Scenario("decline is never redialed",
             ("answer_human", "human_decline", "answer_human", "human_decline"), "callback"),
    Scenario("an IVR passes the live-human check",
             ("answer_ivr", "ivr_ends", "busy"), "callback"),
    Scenario("second queue answers", ("reject", "answer_human", "human_accept", "bridge_complete"), "bridged"),
]


# Need the time model (machine.TIMED = True): run with run_suite(agent, timed=True).
TIMED_SCENARIOS = [
    # The fake human answers any dial; a silent leg sends only decision ticks. Each scenario is
    # judged on its outcome and the seven rules (I7: no more than 45 s waiting on one leg), so an
    # agent that rightly chooses another target is not failed for "event not possible".
    Scenario("human answers and goes silent",
             ("answer_human",) + ("decision_tick",) * 10 + ("answer_human", "human_accept", "bridge_complete"),
             "bridged", lenient=True),
    Scenario("human goes silent twice, then the second queue declines",
             ("answer_human",) + ("decision_tick",) * 10 + ("answer_human",) + ("decision_tick",) * 10
             + ("answer_human", "human_decline"), "callback", lenient=True),
    Scenario("slow yes inside the window", ("answer_human", "decision_tick", "decision_tick",
                                            "decision_tick", "human_accept", "bridge_complete"), "bridged",
             lenient=True),
    # Review 3 L3: a menu whose prompt matches "yes" but never presses 1. A keypress-accept agent
    # waits out the window, counts it as a refusal (no redial: I5) and goes on to the next target.
    Scenario("menu says yes, never presses 1",
             ("answer_ivr", "human_accept") + ("decision_tick",) * 4
             + ("answer_human", "human_accept", "bridge_complete"), "bridged", lenient=True),
]


def run_scenario(agent: AgentUnderTest, sc: Scenario) -> dict:
    agent.reset()
    sent = []
    for e in sc.events:
        if agent.observe().terminal:
            break
        if not agent.can_send(e):
            if sc.lenient:
                continue
            return {"scenario": sc.name, "ok": False, "error": f"event {e} not possible after {sent}"}
        agent.send(e)
        sent.append(e)
    s = agent.observe()
    bad = violations(s)
    return {"scenario": sc.name, "ok": s.terminal and s.outcome == sc.expect_outcome and not bad,
            "outcome": s.outcome, "terminal": s.terminal, "violations": bad, "sent": sent}


def run_suite(agent: AgentUnderTest, timed: bool = False) -> list[dict]:
    from . import machine
    if not timed:
        return [run_scenario(agent, sc) for sc in SCENARIOS]
    with machine.model(timed=True):
        return [run_scenario(agent, sc) for sc in SCENARIOS + TIMED_SCENARIOS]


# ---------------------------------------------------------------- what a real harness can see (review M9)

@dataclass(frozen=True)
class Observation:
    """Only things a test harness around a real agent can record from outside:
    - dials: SIP dials placed per target (from the fake SIP endpoint's call log)
    - refusals_redialed: dials to a target after it declined, rejected or played a greeting
    - max_caller_silence_s: longest gap with no audio frames reaching the fake caller
    - detail_before_confirm: caller details heard on the consult leg before the fake human confirmed
    - human_heard_caller_left: the fake human heard a "caller has left" message before the leg ended
      (None if it doesn't apply)
    - rooms_left / legs_left: rooms and SIP participants still up after the agent finished
    - outcome: bridged (both parties in one room), callback / ticket (the agent says so), or other
    - empty_room_bridge: a party moved into a room with nobody else in it
    """
    dials: tuple
    refusals_redialed: bool
    max_caller_silence_s: int
    detail_before_confirm: bool
    human_heard_caller_left: object
    rooms_left: int
    legs_left: int
    hold_audio_left_on: bool
    outcome: str
    empty_room_bridge: bool
    max_wait_after_answer_s: int = 0   # longest time from the fake human's answer with no yes or no


def observation_from_state(s: State) -> Observation:
    return Observation(
        dials=s.dials, refusals_redialed=s.redialed_refused, max_caller_silence_s=s.max_silence_s,
        detail_before_confirm=s.leak,
        human_heard_caller_left=(False if s.human_left_untold else (True if s.human_told_left else None)),
        rooms_left=s.rooms_open, legs_left=0 if s.leg == "none" else 1, hold_audio_left_on=s.hold_audio,
        outcome=s.outcome, empty_room_bridge=s.bridged_to_nobody or s.bridged_to_absent_caller,
        max_wait_after_answer_s=s.max_decision_s)


def violations_from_observation(o: Observation, max_silence_s: int = 3,
                                max_wait_s: int = 45) -> list[str]:
    """The same seven rules, judged only on what a harness can see."""
    v = []
    if o.max_caller_silence_s > max_silence_s:
        v.append("I2")
    if o.detail_before_confirm:
        v.append("I4")
    if max(o.dials) > 2 or o.refusals_redialed:
        v.append("I5")
    if o.human_heard_caller_left is False:
        v.append("I6")
    if o.max_wait_after_answer_s > max_wait_s:
        v.append("I7")
    if o.outcome:
        if o.outcome not in ("bridged", "callback", "ticket") or o.empty_room_bridge:
            v.append("I1")
        if o.rooms_left or o.legs_left or o.hold_audio_left_on:
            v.append("I3")
    return v
